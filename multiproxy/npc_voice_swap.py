"""Give ONE NPC a designed voice in SkyrimNet, and put everything back (unique NPC voices, part 1, 2026-11-23). A spike: one chosen NPC, no automatic mode, no screen.

What is written into SkyrimNet, and nothing else:
  * ONE field of the NPC's override, `Entity.yaml` > `voice_id` (the rest of the override is read first and written back unchanged; an NPC with no override gets a new one holding only
    that field). The override belongs to one character;
  * the recording (the designed clip and its words), ONLY when no other character would use it. SkyrimNet files a recording under the character's NAME (`voices/<name>.wav`), so two
    characters of one name share it: those get the override alone.
What is written is read back; any failure rolls it all back.

The rules (from the two design reviews, `design/unique-npc-voices-plan.md`):
  * **Doubt means keep.** An NPC is changed only when SkyrimNet shows it has no custom recording and no voice chosen, every read answered, and the answers look as expected. The check is
    done again just before the first write.
  * **Record before you write.** The journal (`<folder>/journal.json`) gets an intent line before each write, and the exact prior state is saved first (`<folder>/backups/<op>.json`:
    whether an override existed at all, its whole prior data, the prior voice id, the recording slots as they were). A run that was killed in the middle is rolled back by `recover()`.
  * **Restore puts it exactly back** (the field, or no override at all; the recording removed) and **never overwrites a later edit by the player without asking**: it compares what is
    there now with what it wrote, and asks first when they differ.
  * **Never swap an NPC who is speaking.** SkyrimNet's dashboard has no route we know of that says an NPC is speaking, so the swap waits for MultiProxy's own voice service to be idle
    and says plainly that this does not prove SkyrimNet is idle.
"""
import asyncio
import copy
import hashlib
import inspect
import json
import logging
import os
import re
import threading
import time
import uuid as _uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

import npc_type
import npc_voice_design as nvd
from skyrimnet_dashboard import Dashboard, DashboardError, Incompatible, Npc, Slot
import readable_json

FIELD = ("Entity.yaml", "voice_id")          # an override is filed under the config file's name (SkyrimNet's own page saves a character's voice there)
ENGINE_FIELD = ("SkyrimNet.yaml", "tts", "engine")          # a character given its own voice engine is the player's own setup
JOURNAL = "journal.json"
BACKUPS = "backups"
CHOSEN_SLOT = "npcVoice"          # SkyrimNet's own name for the recording that belongs to one character (its dashboard treats it as the per-character slot)

# Plain texts (quoted in the handoff for the design side's words pass).
WORDS = {
    "recording": "has a custom recording",
    "voice": "has a voice chosen",
    "no_answer": "Can't reach SkyrimNet · SkyrimNet didn't answer.",
    "odd": "Unexpected SkyrimNet reply · SkyrimNet answered in a way MultiProxy doesn't recognize.",
    "no_character": "Character not in SkyrimNet · SkyrimNet doesn't have a character for this person yet.",
    "slot_unclear": "Recording can't be matched · MultiProxy can't tell which recording belongs to this person alone.",
    "ours": "has a voice MultiProxy made (it can be redone or put back)",
    "busy": "Voice still speaking · Nothing changed while MultiProxy was speaking. Try again in a moment.",
    "idle_note": "MultiProxy had no line waiting. That does not show that SkyrimNet is not speaking.",
    "changed_by_you": "This voice was changed after MultiProxy set it. Put the earlier voice back anyway?",
    "rolled_back": "Changes rolled back · Something failed, so everything was put back as it was.",
    "partial": "Part of it could not be put back. Nothing else was touched.",
    "done": "Done",
    "changed_since": "Voice changed in SkyrimNet · Voice was changed after MultiProxy set it.",
    "old_unreadable": "Current recording can't be saved · Couldn't copy the current recording.",
}


_JOURNAL_LOCK = threading.RLock()          # Automatic voices (the page's loop) and Custom voice's Keep (a worker thread) both write the one journal file: read-change-write is done one at a time
_SWAPPING: set = set()                      # the NPCs (their uuid) being swapped right now, by anyone in this program
_SWAPPING_LOCK = threading.Lock()


def _journal_error(msg):
    return DashboardError(msg, "journal")


@dataclass
class Verdict:
    eligible: bool
    code: str = ""
    reason: str = ""
    key: Optional[str] = None
    slot: Optional[Slot] = None
    upload: Optional[str] = None          # the name the recording is uploaded under; None: the file is shared by others of this name, so only the override is written


@dataclass
class SwapResult:
    ok: bool
    state: str                       # done | kept | deferred | failed | rolled-back
    reason: str = ""
    op_id: Optional[str] = None
    voice_id: Optional[str] = None
    notes: list = field(default_factory=list)


@dataclass
class RestoreResult:
    state: str                       # restored | needs-answer | partial | nothing
    notes: list = field(default_factory=list)


def _get(d: dict, path: tuple):
    for p in path:
        if not isinstance(d, dict) or p not in d:
            return None
        d = d[p]
    return d


def upload_name(key: str) -> str:
    """The name SkyrimNet files this character's recording under: the key without its last part (`melina_cassel_9F1` -> `melina_cassel`), as its own page does it."""
    return key.rsplit("_", 1)[0] if key.rfind("_") > 0 else key


def file_names(name: str) -> set:
    """The file names SkyrimNet may give a recording filed under `name`: every other character becomes "_" (`dufbash_gra-khazor_[mage]` -> `dufbash_gra_khazor__mage_.wav`)."""
    low = name.lower()
    return {re.sub(r"[^a-z0-9]", "_", low) + ".wav", re.sub(r"\W", "_", low) + ".wav"}


def choose_slot(slots: list, key: str) -> Optional[Slot]:
    """This character's recording slot (SkyrimNet's `npcVoice`, or the only slot there is), or None when its file is not named the way this character's would be."""
    own = [s for s in slots if s.voice_type == CHOSEN_SLOT] or (list(slots) if len(slots) == 1 else [])
    if len(own) != 1:
        return None
    s = own[0]
    if not s.file_name or s.file_name.lower() not in file_names(upload_name(key)):
        return None
    return s


def owns_recording(dash: Dashboard, npc: Npc, key: str) -> bool:
    """Is this character the only one who would use a recording filed under its name? Only when the game says it is unique, no other profile SkyrimNet holds has the name and nobody
    else near the player does. Anything less: no, and the shared file is never written. (A `_generic` profile is SkyrimNet's template, not somebody in the game.)"""
    if dash.actor_info(key).unique is not True:
        return False
    mine = file_names(upload_name(key))
    if any(k != key and not k.endswith("_generic") and mine & file_names(upload_name(k)) for k in dash.character_keys()):
        return False
    return not any(n.uuid != npc.uuid and n.name.strip().casefold() == npc.name.strip().casefold() for n in dash.nearby(radius=10000))


def check_eligibility(dash: Dashboard, npc: Npc, ours: Optional[str] = None) -> Verdict:
    """May this NPC be given a designed voice? Only when every read answered and it has no custom recording and no voice chosen. Anything else, including any doubt, is "keep".
    `ours` is the voice id MultiProxy itself last wrote for this NPC (so its own voice is reported as ours, not as the player's)."""
    try:
        key = dash.canonical_key(npc)
        if key is None:
            return Verdict(False, "no-character", WORDS["no_character"])
        ov = dash.get_override(key)
        if ov.exists:
            ent = ov.data.get(FIELD[0])
            if ent is not None and not isinstance(ent, dict):
                return Verdict(False, "odd", WORDS["odd"], key)
            vid = _get(ov.data, FIELD)
            if vid is not None and not isinstance(vid, str):
                return Verdict(False, "odd", WORDS["odd"], key)
            if vid:
                return Verdict(False, "ours" if ours and vid == ours else "voice", WORDS["ours"] if ours and vid == ours else WORDS["voice"], key)
            if _get(ov.data, ENGINE_FIELD):
                return Verdict(False, "voice", WORDS["voice"], key)
        slots = dash.recording_slots(key)
        if any(s.exists or s.designer for s in slots):
            return Verdict(False, "recording", WORDS["recording"], key)
        slot = choose_slot(slots, key)
        if slot is None or key.endswith("_generic"):          # a generic profile stands for many people: an override on it would change them all
            return Verdict(False, "slot", WORDS["slot_unclear"], key)
        upload = upload_name(key) if owns_recording(dash, npc, key) else None
    except Incompatible:
        return Verdict(False, "odd", WORDS["odd"])
    except DashboardError:
        return Verdict(False, "no-answer", WORDS["no_answer"])
    return Verdict(True, "", "", key, slot, upload)


def check_replaceable(dash: Dashboard, npc: Npc) -> Verdict:
    """Custom voice (5.1): the person chose this character and a voice for it, so a recording or voice that is already there is allowed to be replaced. Everything else still holds: every
    read must answer as expected, SkyrimNet must have the character, and a recording is only replaced when it is this character's alone (SkyrimNet plays a recording ahead of the
    override, so a shared one that is there means the voice cannot be changed safely). If an existing recording cannot be read (so it could not be put back), the answer is "no"."""
    try:
        key = dash.canonical_key(npc)
        if key is None:
            return Verdict(False, "no-character", WORDS["no_character"])
        ov = dash.get_override(key)
        if ov.exists:
            ent = ov.data.get(FIELD[0])
            vid = _get(ov.data, FIELD)
            if (ent is not None and not isinstance(ent, dict)) or (vid is not None and not isinstance(vid, str)):
                return Verdict(False, "odd", WORDS["odd"], key)
        slots = dash.recording_slots(key)
        slot = choose_slot(slots, key)
        if slot is None or key.endswith("_generic"):
            return Verdict(False, "slot", WORDS["slot_unclear"], key)
        upload = upload_name(key) if owns_recording(dash, npc, key) else None
        if slot.exists:
            if upload is None:
                return Verdict(False, "slot", WORDS["slot_unclear"], key)
            if dash.read_recording(slot) is None:
                return Verdict(False, "unreadable", WORDS["old_unreadable"], key)
    except Incompatible:
        return Verdict(False, "odd", WORDS["odd"])
    except DashboardError:
        return Verdict(False, "no-answer", WORDS["no_answer"])
    return Verdict(True, "", "", key, slot, upload)


class Journal:
    """The record of what is being done and what was done, kept before each write. One small JSON file, replaced atomically."""

    def __init__(self, folder):
        self.folder = Path(folder)
        self.path = self.folder / JOURNAL
        (self.folder / BACKUPS).mkdir(parents=True, exist_ok=True)

    def load(self) -> dict:
        """The journal. A file that is there but can't be read as a journal is kept aside (renamed with the time, never deleted) before a fresh one is ever started, and the log says so
        (security review S2, 2026-12-05). A file that is simply missing is an empty journal."""
        with _JOURNAL_LOCK:
            try:
                text = self.path.read_text(encoding="utf-8")
            except OSError:
                return {"ops": {}}
            try:
                d = json.loads(text)
                if isinstance(d, dict) and isinstance(d.get("ops"), dict):
                    return d
            except ValueError:
                pass
            aside = self.path.with_name(f"journal.damaged-{time.strftime('%Y%m%d-%H%M%S')}-{_uuid.uuid4().hex[:4]}.json")
            try:
                os.replace(self.path, aside)
            except OSError:
                raise _journal_error("Undo record can't be read · MultiProxy's record of the voice changes is damaged and could not be set aside, so nothing was changed.")
            logging.getLogger("proxy").warning("NPC voices: the journal was damaged; it was kept aside and a fresh one started.")
            return {"ops": {}}

    def _save(self, d: dict) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(readable_json.text(d), encoding="utf-8")
        os.replace(tmp, self.path)

    def update(self, op_id: str, **fields) -> dict:
        with _JOURNAL_LOCK:
            d = self.load()
            op = d["ops"].setdefault(op_id, {"id": op_id})
            op.update(fields)
            self._save(d)
            return op

    def intent(self, op_id: str, step: str, **plan) -> None:
        """Written BEFORE the write it names."""
        with _JOURNAL_LOCK:
            d = self.load()
            op = d["ops"].setdefault(op_id, {"id": op_id})
            op["intent"] = {"step": step, "at": time.time(), **plan}
            self._save(d)

    def completed(self, op_id: str, step: str) -> None:
        with _JOURNAL_LOCK:
            d = self.load()
            op = d["ops"][op_id]
            op.setdefault("done", []).append(step)
            op["intent"] = None
            self._save(d)

    def get(self, op_id: str) -> Optional[dict]:
        return self.load()["ops"].get(op_id)

    def ours_for(self, key: str) -> Optional[str]:
        """The voice id of the newest finished swap for this character key."""
        best = None
        for op in self.load()["ops"].values():
            if op.get("key") == key and op.get("state") == "done" and (best is None or op.get("started", 0) >= best.get("started", 0)):
                best = op
        return (best or {}).get("wrote", {}).get("voice_id") if best else None

    def write_backup(self, op_id: str, data: dict) -> str:
        p = self.folder / BACKUPS / f"{op_id}.json"
        tmp = p.with_suffix(".tmp")
        tmp.write_text(readable_json.text(data), encoding="utf-8")
        os.replace(tmp, p)
        return p.name

    def write_clip(self, op_id: str, wav: bytes) -> str:
        p = self.folder / BACKUPS / f"{op_id}.prior.wav"
        tmp = p.with_suffix(".tmp")
        tmp.write_bytes(wav)
        os.replace(tmp, p)
        return p.name

    def read_clip(self, name: str) -> Optional[bytes]:
        try:
            return (self.folder / BACKUPS / Path(name).name).read_bytes()
        except OSError:
            return None

    def read_backup(self, op_id: str) -> Optional[dict]:
        try:
            return json.loads((self.folder / BACKUPS / f"{op_id}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None


class NotKept(Exception):
    """`register` could not get the clip to the device that speaks it. Nothing was written into SkyrimNet: the swap ends as "unreached", to be tried again."""


async def _maybe(v):
    return await v if inspect.isawaitable(v) else v


class NpcVoiceSwapper:
    """`register(title, wav, words)` (sync or async) registers the clip as a voice in MultiProxy and returns its id (the same call SkyrimNet's own voice registration makes).
    `idle()` says whether MultiProxy's voice service has no line being made or waiting. `engine.design_clip(...)` makes the clip (Breeze)."""

    def __init__(self, dash: Dashboard, folder, engine, register: Callable, idle: Optional[Callable[[], bool]] = None, wait_idle_s: float = 10.0, clock=time.time):
        self.dash, self.folder, self.engine, self.register, self.idle, self.wait_idle_s, self.clock = dash, Path(folder), engine, register, idle, wait_idle_s, clock
        self.journal = Journal(self.folder)
        self.store = nvd.VoiceStore(self.folder)

    # ---- the swap ----
    async def _wait_idle(self) -> bool:
        if self.idle is None:
            return True
        end = time.time() + self.wait_idle_s
        while time.time() < end:
            if self.idle():
                return True
            await asyncio.sleep(0.1)
        return self.idle()

    async def swap(self, npc: Npc, seed: int = 0, redo: bool = False, clip: Optional[tuple] = None, note: Optional[dict] = None, replace: bool = False,
                   wanted: Callable[[], bool] = lambda: True) -> SwapResult:
        """`wanted()` is asked just before the first write into SkyrimNet: False (turned off, or the NPC was excluded meanwhile) ends it as "cancelled", nothing written.
        One swap per NPC at a time, whoever asks (Automatic voices, Custom voice's Keep, Fix this voice): a second one for the same NPC is refused as "busy", nothing touched."""
        with _SWAPPING_LOCK:
            if npc.uuid in _SWAPPING:
                return SwapResult(False, "deferred", WORDS["busy"])
            _SWAPPING.add(npc.uuid)
        try:
            return await self._swap(npc, seed, redo, clip, note, replace, wanted)
        finally:
            with _SWAPPING_LOCK:
                _SWAPPING.discard(npc.uuid)

    async def _swap(self, npc: Npc, seed: int, redo: bool, clip: Optional[tuple], note: Optional[dict], replace: bool, wanted: Callable[[], bool]) -> SwapResult:
        """`clip`: (wav, words, description) the player picked (Fix this voice, 2026-12-04: a take or one of their clips) instead of the stable designed voice; it is kept on disk the
        same way. `note`: more fields kept with the op in the journal (who the line named, the voice it had, where the clip came from).
        `replace` (Custom voice): the person chose this character and clip, so an existing recording or voice may be replaced; a copy of the old recording is kept first and restore puts it back."""
        try:
            self.dash.check_compatible()
        except DashboardError as e:
            return SwapResult(False, "failed", e.message)
        ours_id = None
        verdict = check_replaceable(self.dash, npc) if replace else check_eligibility(self.dash, npc)
        if verdict.key and not replace:
            ours_id = self.journal.ours_for(verdict.key)
            if ours_id:
                verdict = check_eligibility(self.dash, npc, ours_id)
        if not verdict.eligible:
            return SwapResult(False, "kept", verdict.reason)
        key, slot, upload = verdict.key, verdict.slot, verdict.upload
        op_id = _uuid.uuid4().hex[:12]
        kind = npc_type.type_of(self.dash, npc, key)          # what the game flags them as, kept with the voice (the game only answers for loaded characters; "" = not said)
        self.journal.update(op_id, key=key, uuid=npc.uuid, name=npc.name, state="running", started=self.clock(), slot=slot.voice_type, **({"type": kind} if kind else {}), **(note or {}))
        try:
            if clip is not None:
                wav, words, description = clip
                voice = nvd.DesignedVoice(key, npc.name, npc.uuid, description or "", seed, nvd.SENTENCE, words or "", None, hashlib.sha256(wav).hexdigest(), self.clock())
                self.store.save(voice, wav)
            else:
                voice, wav = await nvd.design(self.store, self.engine, npc, key, seed, self.clock, redo)          # stage first: nothing in SkyrimNet is touched yet
            title = "npc_" + nvd.safe_name(key)
            self.journal.intent(op_id, "register", title=title)
            voice_id = str(await _maybe(self.register(title, wav, voice.words)))
            self.store.set_registered(key, voice_id)
            self.journal.completed(op_id, "register")
            self.journal.update(op_id, words=voice.words, wrote={"voice_id": voice_id, "voice_type": slot.voice_type, "clip_sha256": voice.clip_sha256})
            if not await self._wait_idle():
                self._forget(op_id, voice_id)
                self.journal.update(op_id, state="deferred")
                return SwapResult(False, "deferred", WORDS["busy"], op_id)
            again = (check_replaceable if replace else check_eligibility)(self.dash, npc)          # just before the first write: everything is looked at again
            if not again.eligible or again.key != key:
                self._forget(op_id, voice_id)
                self.journal.update(op_id, state="kept")
                return SwapResult(False, "kept", again.reason or WORDS["odd"], op_id)
            slot, upload = again.slot, again.upload
            if not wanted():
                self._forget(op_id, voice_id)
                self.journal.update(op_id, state="cancelled")
                return SwapResult(False, "cancelled", "", op_id)
            ov = self.dash.get_override(key)
            backup = {"opId": op_id, "key": key, "uuid": npc.uuid, "name": npc.name, "overrideExisted": ov.exists, "priorOverride": copy.deepcopy(ov.data),
                      "priorEntityExisted": isinstance(ov.data.get(FIELD[0]), dict), "priorVoiceId": _get(ov.data, FIELD), "priorSlots": [vars(s) for s in self.dash.recording_slots(key)],
                      "slot": slot.voice_type, "uploadName": upload, "at": self.clock()}
            prior = next((s for s in self.dash.recording_slots(key) if s.voice_type == slot.voice_type), None)
            if upload and replace and prior is not None and prior.exists:          # the recording that is there now: a copy first, so restore can put it back
                old = self.dash.read_recording(prior)
                if old is None:
                    raise Incompatible("recording: the current one can't be read")
                backup["priorClip"] = self.journal.write_clip(op_id, old)
                backup["priorWords"] = prior.transcript or ""
            self.journal.update(op_id, backup=self.journal.write_backup(op_id, backup))
            new = copy.deepcopy(ov.data)
            new.setdefault(FIELD[0], {})
            if not isinstance(new[FIELD[0]], dict):
                raise Incompatible("override: Entity is not an object")
            new[FIELD[0]][FIELD[1]] = voice_id
            self.journal.intent(op_id, "override", voice_id=voice_id)
            self.dash.write_override(key, new)
            check = self.dash.get_override(key)
            if not check.exists or check.data != new:
                raise Incompatible("override: what was read back is not what was written")
            self.journal.completed(op_id, "override")
            if upload:          # a recording nobody else uses; a shared name gets the override alone
                self.journal.intent(op_id, "upload", voice_type=upload)
                self.dash.upload_recording(upload, wav, voice.words)
                after = next((s for s in self.dash.recording_slots(key) if s.voice_type == slot.voice_type), None)
                if after is None or not after.exists:
                    raise Incompatible("recording: the upload is not there when read back")
                self.journal.completed(op_id, "upload")
            self.journal.update(op_id, state="done", finished=self.clock())
            return SwapResult(True, "done", WORDS["done"], op_id, voice_id, [WORDS["idle_note"]] if self.idle is not None else [])
        except NotKept as e:                         # (register comes before the first write: there is nothing to put back)
            self.journal.update(op_id, state="deferred", error=str(e))
            return SwapResult(False, "unreached", str(e), op_id)
        except Exception as e:                       # (a kill, KeyboardInterrupt or SystemExit passes through and leaves the journal as it is: `recover()` finishes the job)
            try:
                notes = await self._undo(op_id, ask=lambda m: True, rolled_back=True)
                state = "rolled-back"
            except DashboardError as e2:                 # (SkyrimNet went away while it was being put back: `recover()` / Put back finishes it later)
                notes, state = [e2.message, WORDS["partial"]], "restore-pending"
            msg = e.message if isinstance(e, DashboardError) else WORDS["rolled_back"]
            self.journal.update(op_id, state=state, error=msg)
            line = msg + " " + WORDS["rolled_back"].split(" · ", 1)[1] if isinstance(e, DashboardError) else msg          # one line: SkyrimNet's own reason (its lead-in), then that it was all put back
            return SwapResult(False, "rolled-back", line, op_id, notes=notes)

    def _forget(self, op_id: str, voice_id: str) -> None:
        """Nothing was written into SkyrimNet: the staged voice stays on disk (it is MultiProxy's own) and the op just ends."""
        self.journal.update(op_id, staged_only=True)

    # ---- putting it back ----
    async def _undo(self, op_id: str, ask: Callable[[str], bool], rolled_back: bool = False) -> list:
        """Reverse whatever of this op reached SkyrimNet, in reverse order. Returns the notes. Raises `_NeedsAnswer` when the player changed something since and said no (or did not say)."""
        op = self.journal.get(op_id) or {}
        backup = self.journal.read_backup(op_id)
        notes: list = []
        if not backup:
            return notes                                  # nothing had been written yet (the backup is made before the first write)
        key = op["key"]
        name = backup.get("uploadName") or backup["slot"]
        wrote = (op.get("wrote") or {})
        intent = (op.get("intent") or {}).get("step")
        done = list(op.get("done") or [])
        # the recording first (it was written last)
        if "upload" in done or intent == "upload":
            slots = self.dash.recording_slots(key)
            now = next((s for s in slots if s.voice_type == backup["slot"]), None)
            prior = next((s for s in backup["priorSlots"] if s["voice_type"] == backup["slot"]), None)
            if now is not None and now.exists and not (prior and prior.get("exists")):
                if now.designer and not rolled_back and not ask(WORDS["changed_by_you"]):
                    raise _NeedsAnswer()
                self.dash.delete_recording(name)
                if any(s.voice_type == backup["slot"] and s.exists for s in self.dash.recording_slots(key)):
                    notes.append("The recording could not be removed from SkyrimNet.")
            elif backup.get("priorClip") and now is not None:          # Custom voice replaced a recording: put the old one back
                old = self.journal.read_clip(backup["priorClip"])
                if old is None:
                    notes.append("The earlier recording could not be put back (the copy is missing).")
                else:
                    if (not rolled_back and now.exists and now.transcript is not None and now.transcript != (op.get("words") or now.transcript)
                            and not ask(WORDS["changed_by_you"])):
                        raise _NeedsAnswer()
                    self.dash.upload_recording(name, old, backup.get("priorWords") or "")
                    if not any(s.voice_type == backup["slot"] and s.exists for s in self.dash.recording_slots(key)):
                        notes.append("The earlier recording could not be put back in SkyrimNet.")
        # then the override
        if "override" in done or intent == "override":
            cur = self.dash.get_override(key)
            cur_vid = _get(cur.data, FIELD) if cur.exists else None
            if cur_vid == wrote.get("voice_id"):
                if backup["overrideExisted"]:
                    data = copy.deepcopy(cur.data)
                    if backup["priorVoiceId"] is None:
                        data.get(FIELD[0], {}).pop(FIELD[1], None)
                        if not backup["priorEntityExisted"] and data.get(FIELD[0]) == {}:
                            data.pop(FIELD[0], None)
                    else:
                        data.setdefault(FIELD[0], {})[FIELD[1]] = backup["priorVoiceId"]
                    self.dash.write_override(key, data)
                else:
                    self.dash.delete_override(key)
            elif cur_vid != backup["priorVoiceId"] or (cur.exists != backup["overrideExisted"] and cur_vid is not None):
                if not ask(WORDS["changed_by_you"]):
                    raise _NeedsAnswer()
                if backup["overrideExisted"]:
                    data = copy.deepcopy(cur.data)
                    if backup["priorVoiceId"] is None:
                        data.get(FIELD[0], {}).pop(FIELD[1], None)
                    else:
                        data.setdefault(FIELD[0], {})[FIELD[1]] = backup["priorVoiceId"]
                    self.dash.write_override(key, data)
                else:
                    self.dash.delete_override(key)
            after = self.dash.get_override(key)
            if after.exists != backup["overrideExisted"] or (after.exists and after.data != backup["priorOverride"]):
                notes.append("The override is not exactly as it was before.")
        return notes

    async def restore(self, op_id: str, ask: Callable[[str], bool] = lambda m: False) -> RestoreResult:
        """Put one NPC exactly back. `ask(message)` is called only when the voice was changed after MultiProxy set it; it must return True to go on (the default says no)."""
        op = self.journal.get(op_id)
        if not op or op.get("state") not in ("done", "restore-pending", "restore-partial", "running"):
            return RestoreResult("nothing")
        try:
            notes = await self._undo(op_id, ask)
        except _NeedsAnswer:
            self.journal.update(op_id, state="restore-pending")
            return RestoreResult("needs-answer", [WORDS["changed_by_you"]])
        except DashboardError as e:
            self.journal.update(op_id, state="restore-pending", error=e.message)
            return RestoreResult("partial", [e.message, WORDS["partial"]])
        self.journal.update(op_id, state="restored" if not notes else "restore-partial")
        return RestoreResult("restored" if not notes else "partial", notes)

    async def restore_all(self, key: str, ask: Callable[[str], bool] = lambda m: False) -> tuple:
        """Put the ORIGINAL back: a voice that replaced an earlier one of ours (Custom voice on top of Automatic voices) is undone newest first, down to what was there before
        MultiProxy. (RestoreResult, the op it stopped at or None)."""
        mine = sorted((o for o in self.journal.load()["ops"].values() if o.get("key") == key), key=lambda o: o.get("started", 0), reverse=True)
        todo = [o for i, o in enumerate(mine) if o.get("state") in ("done", "restore-pending", "running") or (i == 0 and o.get("state") == "restore-partial")]
        for op in todo:
            res = await self.restore(op["id"], ask)
            if res.state not in ("restored", "nothing"):
                return res, op["id"]
        return RestoreResult("restored" if todo else "nothing"), None

    # ---- another sound for a voice that is in place ----
    async def replace_clip(self, op_id: str, wav: bytes, words: str, description: str, seed: int) -> SwapResult:
        """A remake: the same voice gets a new sound (and the recording given to SkyrimNet, when there is one). The op and its backup of the original stay, so Put back still
        goes to the original. Anything failing puts the sound that was there back: a remake never leaves the NPC without it."""
        op = self.journal.get(op_id)
        backup = self.journal.read_backup(op_id)
        if not op or op.get("state") != "done" or not backup:
            return SwapResult(False, "failed", WORDS["changed_since"], op_id)
        key, wrote = op["key"], op.get("wrote") or {}
        old = self.store.load(key)
        if old is None:
            return SwapResult(False, "failed", WORDS["old_unreadable"], op_id)
        with _SWAPPING_LOCK:
            if op.get("uuid") in _SWAPPING:
                return SwapResult(False, "deferred", WORDS["busy"], op_id)
            _SWAPPING.add(op.get("uuid"))
        try:
            self.dash.check_compatible()
            now = self.dash.get_override(key)
            if not now.exists or _get(now.data, FIELD) != wrote.get("voice_id"):
                return SwapResult(False, "kept", WORDS["changed_since"], op_id)
            upload = backup.get("uploadName") if "upload" in (op.get("done") or []) else None
            if upload:          # a recording the player (or SkyrimNet's designer) made since is not written over
                slot = next((x for x in self.dash.recording_slots(key) if x.voice_type == backup["slot"]), None)
                if slot is not None and slot.exists and (slot.designer or (slot.transcript is not None and slot.transcript != (op.get("words") or slot.transcript))):
                    return SwapResult(False, "kept", WORDS["changed_since"], op_id)
            if not await self._wait_idle():
                return SwapResult(False, "deferred", WORDS["busy"], op_id)
            title = "npc_" + nvd.safe_name(key)
            was, was_wav = old
            try:
                voice_id = str(await _maybe(self.register(title, wav, words)))
                if upload:
                    self.dash.upload_recording(upload, wav, words)
                if voice_id != wrote.get("voice_id"):
                    new = copy.deepcopy(now.data)
                    new[FIELD[0]][FIELD[1]] = voice_id
                    self.dash.write_override(key, new)
                voice = nvd.DesignedVoice(key, was.name, was.uuid, description or "", seed, nvd.SENTENCE, words or "", voice_id, hashlib.sha256(wav).hexdigest(), self.clock())
                self.store.save(voice, wav)
                self.journal.update(op_id, words=words, wrote={**wrote, "voice_id": voice_id, "clip_sha256": voice.clip_sha256})
                return SwapResult(True, "done", WORDS["done"], op_id, voice_id)
            except NotKept as e:          # (the new sound never reached the speaking device: what was there is untouched)
                return SwapResult(False, "unreached", str(e), op_id)
            except Exception as e:
                try:
                    await _maybe(self.register(title, was_wav, was.words))
                    if upload:
                        self.dash.upload_recording(upload, was_wav, was.words)
                    self.dash.write_override(key, now.data)
                    self.store.save(was, was_wav)
                except Exception:
                    logging.getLogger("proxy").warning("NPC voices: a failed remake could not be fully undone.")
                return SwapResult(False, "rolled-back", e.message if isinstance(e, DashboardError) else WORDS["rolled_back"], op_id)
        except DashboardError as e:
            return SwapResult(False, "failed", e.message, op_id)
        finally:
            with _SWAPPING_LOCK:
                _SWAPPING.discard(op.get("uuid"))

    async def recover(self) -> list:
        """After a run that was killed in the middle: every op still `running` is rolled back (what its journal says reached SkyrimNet). Returns [(op id, state)]."""
        out = []
        for op_id, op in list(self.journal.load()["ops"].items()):
            if op.get("state") == "running":
                try:
                    notes = await self._undo(op_id, ask=lambda m: True, rolled_back=True)
                    self.journal.update(op_id, state="rolled-back" if not notes else "restore-partial", error="interrupted")
                    out.append((op_id, "rolled-back" if not notes else "partial"))
                except DashboardError as e:
                    self.journal.update(op_id, state="restore-pending", error=e.message)
                    out.append((op_id, "partial"))
        return out


class _NeedsAnswer(Exception):
    pass
