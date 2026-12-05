"""Give ONE NPC a designed voice in SkyrimNet, and put everything back (unique NPC voices, part 1, 2026-11-23). A spike: one chosen NPC, no automatic mode, no screen.

What is written into SkyrimNet, and nothing else:
  * ONE field of the NPC's override, `Entity.voice_id` (the rest of the override is read first and written back unchanged; an NPC with no override gets a new one holding only that field);
  * the NPC's own recording slot (the designed clip and its words).
Both are read back after the write; any failure rolls both back.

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
import os
import re
import time
import uuid as _uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

import npc_voice_design as nvd
from skyrimnet_dashboard import Dashboard, DashboardError, Incompatible, Npc, Slot
import readable_json

FIELD = ("Entity", "voice_id")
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
}


def _journal_error(msg):
    return DashboardError(msg, "journal")


@dataclass
class Verdict:
    eligible: bool
    code: str = ""
    reason: str = ""
    key: Optional[str] = None
    slot: Optional[Slot] = None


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


def _normal(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def choose_slot(slots: list, key: str) -> Optional[Slot]:
    """The recording slot that belongs to this NPC alone, or None when that cannot be told. The per-character slot is SkyrimNet's `npcVoice` (or the only slot there is); its file name must
    carry the character's key, or the slot might be shared with others and writing to it could change other NPCs."""
    own = [s for s in slots if s.voice_type == CHOSEN_SLOT] or (list(slots) if len(slots) == 1 else [])
    if len(own) != 1:
        return None
    s = own[0]
    if not s.file_name or _normal(key) not in _normal(s.file_name):
        return None
    return s


def check_eligibility(dash: Dashboard, npc: Npc, ours: Optional[str] = None) -> Verdict:
    """May this NPC be given a designed voice? Only when every read answered and it has no custom recording and no voice chosen. Anything else, including any doubt, is "keep".
    `ours` is the voice id MultiProxy itself last wrote for this NPC (so its own voice is reported as ours, not as the player's)."""
    try:
        key = dash.canonical_key(npc)
        if key is None:
            return Verdict(False, "no-character", WORDS["no_character"])
        ov = dash.get_override(key)
        if ov.exists:
            ent = ov.data.get("Entity")
            if ent is not None and not isinstance(ent, dict):
                return Verdict(False, "odd", WORDS["odd"], key)
            vid = _get(ov.data, FIELD)
            if vid is not None and not isinstance(vid, str):
                return Verdict(False, "odd", WORDS["odd"], key)
            if vid:
                return Verdict(False, "ours" if ours and vid == ours else "voice", WORDS["ours"] if ours and vid == ours else WORDS["voice"], key)
        slots = dash.recording_slots(key)
    except Incompatible:
        return Verdict(False, "odd", WORDS["odd"])
    except DashboardError:
        return Verdict(False, "no-answer", WORDS["no_answer"])
    if any(s.exists or s.designer for s in slots):
        return Verdict(False, "recording", WORDS["recording"], key)
    slot = choose_slot(slots, key)
    if slot is None:
        return Verdict(False, "slot", WORDS["slot_unclear"], key)
    return Verdict(True, "", "", key, slot)


class Journal:
    """The record of what is being done and what was done, kept before each write. One small JSON file, replaced atomically."""

    def __init__(self, folder):
        self.folder = Path(folder)
        self.path = self.folder / JOURNAL
        (self.folder / BACKUPS).mkdir(parents=True, exist_ok=True)

    def load(self) -> dict:
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
            return d if isinstance(d, dict) and isinstance(d.get("ops"), dict) else {"ops": {}}
        except (OSError, ValueError):
            return {"ops": {}}

    def _save(self, d: dict) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(readable_json.text(d), encoding="utf-8")
        os.replace(tmp, self.path)

    def update(self, op_id: str, **fields) -> dict:
        d = self.load()
        op = d["ops"].setdefault(op_id, {"id": op_id})
        op.update(fields)
        self._save(d)
        return op

    def intent(self, op_id: str, step: str, **plan) -> None:
        """Written BEFORE the write it names."""
        d = self.load()
        op = d["ops"].setdefault(op_id, {"id": op_id})
        op["intent"] = {"step": step, "at": time.time(), **plan}
        self._save(d)

    def completed(self, op_id: str, step: str) -> None:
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

    def read_backup(self, op_id: str) -> Optional[dict]:
        try:
            return json.loads((self.folder / BACKUPS / f"{op_id}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None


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

    async def swap(self, npc: Npc, seed: int = 0, redo: bool = False, clip: Optional[tuple] = None, note: Optional[dict] = None) -> SwapResult:
        """`clip`: (wav, words, description) the player picked (Fix this voice, 2026-12-04: a take or one of their clips) instead of the stable designed voice; it is kept on disk the
        same way. `note`: more fields kept with the op in the journal (who the line named, the voice it had, where the clip came from)."""
        try:
            self.dash.check_compatible()
        except DashboardError as e:
            return SwapResult(False, "failed", e.message)
        ours_id = None
        verdict = check_eligibility(self.dash, npc)
        if verdict.key:
            ours_id = self.journal.ours_for(verdict.key)
            if ours_id:
                verdict = check_eligibility(self.dash, npc, ours_id)
        if not verdict.eligible:
            return SwapResult(False, "kept", verdict.reason)
        key, slot = verdict.key, verdict.slot
        op_id = _uuid.uuid4().hex[:12]
        self.journal.update(op_id, key=key, uuid=npc.uuid, name=npc.name, state="running", started=self.clock(), slot=slot.voice_type, **(note or {}))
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
            self.journal.update(op_id, wrote={"voice_id": voice_id, "voice_type": slot.voice_type, "clip_sha256": voice.clip_sha256})
            if not await self._wait_idle():
                self._forget(op_id, voice_id)
                self.journal.update(op_id, state="deferred")
                return SwapResult(False, "deferred", WORDS["busy"], op_id)
            again = check_eligibility(self.dash, npc)          # just before the first write: everything is looked at again
            if not again.eligible or again.key != key:
                self._forget(op_id, voice_id)
                self.journal.update(op_id, state="kept")
                return SwapResult(False, "kept", again.reason or WORDS["odd"], op_id)
            ov = self.dash.get_override(key)
            backup = {"opId": op_id, "key": key, "uuid": npc.uuid, "name": npc.name, "overrideExisted": ov.exists, "priorOverride": copy.deepcopy(ov.data),
                      "priorEntityExisted": isinstance(ov.data.get("Entity"), dict), "priorVoiceId": _get(ov.data, FIELD), "priorSlots": [vars(s) for s in self.dash.recording_slots(key)],
                      "slot": slot.voice_type, "at": self.clock()}
            self.journal.update(op_id, backup=self.journal.write_backup(op_id, backup))
            new = copy.deepcopy(ov.data)
            new.setdefault("Entity", {})
            if not isinstance(new["Entity"], dict):
                raise Incompatible("override: Entity is not an object")
            new["Entity"]["voice_id"] = voice_id
            self.journal.intent(op_id, "override", voice_id=voice_id)
            self.dash.write_override(key, new)
            check = self.dash.get_override(key)
            if not check.exists or check.data != new:
                raise Incompatible("override: what was read back is not what was written")
            self.journal.completed(op_id, "override")
            self.journal.intent(op_id, "upload", voice_type=slot.voice_type)
            self.dash.recording_slots(key)          # (the upload route names only the recording slot, so SkyrimNet is asked about THIS character just before)
            self.dash.upload_recording(slot.voice_type, wav, voice.words)
            after = next((s for s in self.dash.recording_slots(key) if s.voice_type == slot.voice_type), None)
            if after is None or not after.exists:
                raise Incompatible("recording: the upload is not there when read back")
            self.journal.completed(op_id, "upload")
            self.journal.update(op_id, state="done", finished=self.clock())
            return SwapResult(True, "done", WORDS["done"], op_id, voice_id, [WORDS["idle_note"]] if self.idle is not None else [])
        except Exception as e:                       # (a kill, KeyboardInterrupt or SystemExit passes through and leaves the journal as it is: `recover()` finishes the job)
            notes = await self._undo(op_id, ask=lambda m: True, rolled_back=True)
            msg = e.message if isinstance(e, DashboardError) else WORDS["rolled_back"]
            self.journal.update(op_id, state="rolled-back", error=msg)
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
                self.dash.delete_recording(backup["slot"])
                if any(s.voice_type == backup["slot"] and s.exists for s in self.dash.recording_slots(key)):
                    notes.append("The recording could not be removed from SkyrimNet.")
        # then the override
        if "override" in done or intent == "override":
            cur = self.dash.get_override(key)
            cur_vid = _get(cur.data, FIELD) if cur.exists else None
            if cur_vid == wrote.get("voice_id"):
                if backup["overrideExisted"]:
                    data = copy.deepcopy(cur.data)
                    if backup["priorVoiceId"] is None:
                        data.get("Entity", {}).pop("voice_id", None)
                        if not backup["priorEntityExisted"] and data.get("Entity") == {}:
                            data.pop("Entity", None)
                    else:
                        data.setdefault("Entity", {})["voice_id"] = backup["priorVoiceId"]
                    self.dash.write_override(key, data)
                else:
                    self.dash.delete_override(key)
            elif cur_vid != backup["priorVoiceId"] or (cur.exists != backup["overrideExisted"] and cur_vid is not None):
                if not ask(WORDS["changed_by_you"]):
                    raise _NeedsAnswer()
                if backup["overrideExisted"]:
                    data = copy.deepcopy(cur.data)
                    if backup["priorVoiceId"] is None:
                        data.get("Entity", {}).pop("voice_id", None)
                    else:
                        data.setdefault("Entity", {})["voice_id"] = backup["priorVoiceId"]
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
        if not op or op.get("state") not in ("done", "restore-pending", "running"):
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
