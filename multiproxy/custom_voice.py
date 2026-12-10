"""Custom voice (5.1): write the details for ONE NPC, listen to takes, keep one. The second job under Voice, after Automatic voices; the design is `design/mockup-npc-voices-r4.html`
(the Custom voice tab and the "Custom voice: the details you write" dialog), SkyrimNet's own "Design a Voice" with Breeze as the designer.

What the person does: finds an NPC (by name, or Near you), optionally starts from the NPC's bio (Write from bio), edits the description and the line for the takes, picks an accent and
how many takes (1 to 3), listens, and keeps one. Keeping one writes it into SkyrimNet through the swap built in "Unique NPC voices, part 1" (`npc_voice_swap.py`): the take becomes the
NPC's custom recording with the line as its words, replacing the recording that is there. Because the person chose it, an existing custom voice may be replaced; a copy of the old
recording is saved first (backup + journal) and the bin puts it back.

Rules kept here:
  * Takes follow the card's **Make voices** switch (`place()`, voice_places.py): the voice engine on this device or on the other device the voice runs on, or the cloud designer
    Automatic voices uses (`cloud()`). There is no falling back from one to another. A cloud take's trouble is a code on the take ("credits" | "net" | "key") and the page has the words.
  * Takes are made ONE AT A TIME, and never while a line is being made or waiting (speech first). They are started by the person, so they do not
    wait for quiet moments the way background work does (`background_gate.BackgroundGate`), but they set its pace (`gate.started()`).
  * A take's clip is kept in `<settings>/npc-voices/custom-takes/` for one hour, then deleted.
  * Nothing is invented: Write from bio reads what Automatic voices reads (the written profile and the biography, `automatic_voices.default_profile`), shortened. With neither, it says so and
    leaves the description as it is.

Routes (under /config/, so the page's own write guard applies: local_guard.py):
  GET  /config/custom-voice/search?q=            characters SkyrimNet knows whose name contains q -> {rows}
  GET  /config/custom-voice/near                 the nearby list -> {rows}
  GET  /config/custom-voice/npc?uuid=            one NPC's record: voice now, starting description and line, why not (blocked)
  POST /config/custom-voice/bio     {uuid}       Write from bio -> {description, hasBio}
  POST /config/custom-voice/draft   {uuid, what: description|line, description}   Draft with AI / Rewrite line (voice_draft.py) -> {text, reason}: one of the two is ""
  POST /config/custom-voice/takes   {uuid, description, line, accent, takes, filled, filledFrom} -> {job}
  GET  /config/custom-voice/job?id=              progress per take -> {state, takes: [{id, state, detail, trouble}]}
  GET  /config/custom-voice/take?id=             a take's sound
  POST /config/custom-voice/keep    {uuid, take}
  POST /config/custom-voice/remove  {opId, anyway}
"""
import asyncio
import dataclasses
import json
import os
import random
import re
import time
from pathlib import Path
from typing import Callable, Optional

import automatic_voices
import cloud_voice
import npc_voice_design as nvd
import npc_voice_swap as nvs
import voice_draft
from skyrimnet_dashboard import DEFAULT_BASE, Dashboard, DashboardError, Npc, game_id

DESCRIPTION_MAX = 500
LINE_RECOMMENDED = (250, 350)          # advice only: another length is never refused
LINE_MAX = 1000                        # a safety cap on what is sent to the engine
TAKES_MAX = 3
JOBS_WAITING_MAX = 2                   # sets of takes that may be waiting or running at once; a third is answered "busy"
JOBS_REMEMBERED = 50                   # sets of takes remembered, so a closed pop-up shows its NPC's takes again
TAKE_KEEP_S = 3600.0                   # a take's clip is kept this long
TURN_WAIT_S = 300.0                    # a take waits at most this long for MultiProxy's voice to be free
NEAR_MAX = 40
SEARCH_MAX = 12
SEARCH_MIN_CHARS = 2
FOLDER = "custom-takes"
_ID = re.compile(r"^t\d{6,}-\d{1,10}$")

ACCENTS = {          # the accent choices; added to the description as words (the engine only reads the description)
    "Default": "",
    "en-US": "an American English accent",
    "en-GB": "a British English accent",
    "en-AU": "an Australian English accent",
    "en-IE": "an Irish English accent",
}

# On-screen words, quoted in the handoff (the Gemini words pass comes later). The reasons from #635 (npc_voice_swap.WORDS, skyrimnet_dashboard.WORDS) are used as they are.
WORDS = {
    "game": "Game voice {voice}",
    "ours": "Designed by MultiProxy",
    "theirs": "Custom voice in SkyrimNet",
    "excluded": "Excluded",
    "not_near": "Move closer to {who} · Stand near `{who}` in-game to give them a new voice.",
    "no_take": "Take expired · That take is gone. Make new takes again.",
    "too_long": "Description too long · Keep the description to {n} characters or fewer.",
    "no_description": "Description needed · Write what the voice is like first.",
    "no_character": "Character needed · Pick an NPC first.",
    "take_failed": "Couldn't make takes · The voice couldn't create the takes.",
    "voice_busy": "Voice busy · Voice was busy with a line. Try again.",
    "wrong_npc": "Take is for someone else · Made for a different NPC.",
    "queue_full": "Takes already queued · Two sets are waiting. Try again later.",
    "no_bio": "SkyrimNet has no bio for {who} yet.",
}


def default_line(name: str) -> str:
    """The words of the takes when the person writes none: a fixed line made from the NPC's name, in our own words (250 to 350 characters)."""
    who = " ".join(str(name or "").split()) or "a traveller"
    return (f"My name is {who}. I have walked this road for thirty years, and I have never seen the sky look quite like this. "
            f"If you are looking for something, ask me, and I will tell you what I know. If you are only passing through, then keep your head up, "
            f"watch the weather, and mind where you step.")


def with_accent(description: str, accent: str) -> str:
    words = ACCENTS.get(accent or "Default", "")
    return f"{description.rstrip()} With {words}." if words else description


def clean(text, limit: int) -> str:
    return re.sub(r"[ \t]+", " ", str(text or "").replace("\r", "")).strip()[:limit]


class EngineDesigner:
    """The designer that runs on this PC: Breeze through the voice engine's `design_clip`. The cloud one is `cloud_voice.AutoDesigner`, with the same `design`."""

    def __init__(self, engine):
        self.engine = engine

    async def design(self, description: str, line: str, seed: int) -> bytes:
        return await self.engine.design_clip(description, line, seed)


class CustomVoice:
    """`dashboard()` gives the SkyrimNet dashboard client. `designer.design(description, line, seed)` makes a take. `register(title, wav, words)` keeps the clip as a voice in MultiProxy and
    returns its id. `idle()` says MultiProxy's voice has no line being made or waiting. `gate` is background_gate.BackgroundGate (it only sets the pace here). `warm(voice_id)` (async) makes the
    new voice ready at once. `place()` -> (the designer where the voice runs, or None for `designer`; why it can't make one now, or ""). `cloud()` gives the cloud designer when **Cloud voice** is chosen and set up, else None."""

    def __init__(self, folder, dashboard: Callable[[], Dashboard], designer, register: Callable, idle: Optional[Callable[[], bool]] = None, gate=None,
                 warm: Optional[Callable] = None, place: Callable[[], tuple] = lambda: (None, ""), wait_idle_s: float = 10.0, clock: Callable[[], float] = time.time,
                 rng: Optional[random.Random] = None, log: Callable[[str], None] = lambda m: None, cloud: Callable[[], object] = lambda: None):
        self.folder, self.dashboard, self.designer, self.register, self.idle = Path(folder), dashboard, designer, register, idle
        self.gate, self.warm, self.place, self.wait_idle_s, self.clock, self.rng, self.log = gate, warm, place, wait_idle_s, clock, rng or random.Random(), log
        self.cloud = cloud
        self.ask: Optional[Callable] = None                    # async (request, system, user) -> the Dialogue model's reply; raises voice_draft.DraftTrouble
        self.ai_ready: Optional[Callable] = None               # async () -> a Dialogue model is set up and can be used now
        self.takes_dir = self.folder / FOLDER
        self._journal: Optional[nvs.Journal] = None
        self.jobs: dict = {}
        self._lock: Optional[asyncio.Lock] = None
        self.state_of: Callable = lambda uuid: {}              # Voices made's {"excluded", "locked", "form_id"} for a character (automatic_voices.state_of)
        self.on_changed: Callable = lambda uuid: None          # told after a voice was kept (the character's uuid) or put back (None): Ready voices checks again

    @property
    def journal(self) -> nvs.Journal:
        if self._journal is None:
            self._journal = nvs.Journal(self.folder)
        return self._journal

    def swapper(self, dash: Dashboard) -> nvs.NpcVoiceSwapper:
        return nvs.NpcVoiceSwapper(dash, self.folder, None, self.register, idle=self.idle, wait_idle_s=self.wait_idle_s, clock=self.clock)

    # ---- finding an NPC ----
    def _latest_done(self, key: str) -> Optional[dict]:
        best = None
        for op in self.journal.load()["ops"].values():
            if op.get("key") == key and op.get("state") == "done" and (best is None or op.get("started", 0) >= best.get("started", 0)):
                best = op
        return best

    def voice_now(self, dash: Dashboard, npc: Npc) -> dict:
        """{kind, label, opId, locked?}: who set this NPC's voice. kind: game | ours | theirs | excluded | cant | unknown. `opId` (kind ours): there is something to put back."""
        state = self.state_of(npc.uuid) or {}
        if state.get("excluded"):
            return {"kind": "excluded", "label": WORDS["excluded"], "opId": None}
        try:
            key = dash.canonical_key(npc)
            ours = self.journal.ours_for(key) if key else None
            v = nvs.check_eligibility(dash, npc, ours)
        except DashboardError as e:
            return {"kind": "unknown", "label": "", "opId": None, "note": e.message}
        if v.eligible:
            return {"kind": "game", "label": WORDS["game"].format(voice=npc.voice) if npc.voice else "", "opId": None}
        if v.code == "ours":
            op = self._latest_done(key)
            return {"kind": "ours", "label": WORDS["ours"], "opId": op.get("id") if op else None, "locked": bool(state.get("locked"))}
        if v.code in ("voice", "recording"):
            return {"kind": "theirs", "label": WORDS["theirs"], "opId": None}
        if v.code in ("no-answer", "no-character"):
            return {"kind": "unknown", "label": "", "opId": None, "note": v.reason}
        return {"kind": "cant", "label": "", "opId": None, "note": v.reason}

    def _row(self, dash: Dashboard, npc: Npc) -> dict:
        v = self.voice_now(dash, npc)
        return {"uuid": npc.uuid, "name": npc.name, "form_id": game_id(npc.form_id) or (self.state_of(npc.uuid) or {}).get("form_id") or "", "voice": v}

    def search(self, q: str) -> dict:
        q = " ".join(str(q or "").split()).casefold()
        if len(q) < SEARCH_MIN_CHARS:
            return {"rows": []}
        dash = self.dashboard()
        hits = [n for n in dash.characters() if q in n.name.casefold() or q in game_id(n.form_id).casefold()]          # (by name or game ID)
        hits.sort(key=lambda n: (not n.name.casefold().startswith(q), n.name.casefold()))
        try:
            near = {n.uuid: n for n in dash.nearby()}          # (someone who is near is known better: their game voice, race and sex)
        except DashboardError:
            near = {}
        known = [dataclasses.replace(near[n.uuid], form_id=near[n.uuid].form_id or n.form_id) if n.uuid in near else n for n in hits[:SEARCH_MAX]]
        return {"rows": [self._row(dash, n) for n in known], "more": max(0, len(hits) - SEARCH_MAX)}

    def near(self) -> dict:
        dash = self.dashboard()
        npcs = sorted(dash.nearby(), key=lambda n: (n.distance is None, n.distance or 0.0, n.name.casefold()))[:NEAR_MAX]
        return {"rows": [self._row(dash, n) for n in npcs]}

    def _find(self, dash: Dashboard, uuid: str) -> Optional[Npc]:
        """The NPC with this id: from the nearby list when they are near (it knows race, sex and class), else from the characters list."""
        uuid = str(uuid or "")
        if not uuid:
            return None
        npc = next((n for n in dash.nearby() if n.uuid == uuid), None)
        return npc or next((n for n in dash.characters() if n.uuid == uuid), None)

    def _home(self, dash: Dashboard, npc: Npc, key: Optional[str], text: Optional[str]) -> "nvd.Homeland":
        """Where this NPC is from (npc_voice_design.homeland). SkyrimNet not saying their factions only means no hold."""
        try:
            info = dash.actor_info(key) if key else None
        except Exception:
            info = None
        return nvd.homeland(npc.race or (info.race if info else None), info.factions if info else (), text)

    def record(self, uuid: str) -> dict:
        """The dialog's starting point for one NPC. `blocked` is the one warning line (empty when a voice can be made)."""
        out = {"uuid": uuid, "name": "", "form_id": "", "locked": False, "voice": {"kind": "unknown", "label": "", "opId": None}, "description": "", "line": "", "accent": "Default", "accents": list(ACCENTS),
               "takes": TAKES_MAX, "cloud": self.cloud() is not None, "descriptionMax": DESCRIPTION_MAX, "lineRecommended": list(LINE_RECOMMENDED), "hasClip": False, "blocked": "", "last": self.last_takes(uuid)}
        if not out["cloud"]:
            why = self.place()[1]
            if why:
                out["blocked"] = why
                return out
        try:
            dash = self.dashboard()
            dash.forget()          # (opened by the player: a profile written a moment ago counts)
            npc = self._find(dash, uuid)
            if npc is None:
                out["blocked"] = WORDS["no_character"]
                return out
            out["name"], out["line"] = npc.name, default_line(npc.name)
            state = self.state_of(npc.uuid) or {}
            out["form_id"], out["locked"] = game_id(npc.form_id) or state.get("form_id") or "", bool(state.get("locked"))
            out["voice"] = self.voice_now(dash, npc)
            v = nvs.check_replaceable(dash, npc)
            out["hasClip"] = bool(v.slot and v.slot.exists)          # (a clip is in SkyrimNet now: saving a take replaces it, and a copy is kept)
            if not v.eligible:
                out["blocked"] = v.reason
            if v.key:
                dash.forget(v.key)
            text = automatic_voices.default_profile(dash, npc, v.key)[0] if v.key else None          # (only to find a written birthplace)
            out["description"] = nvd.describe(v.key or npc.name, npc.race, npc.gender, npc.klass, None, home=self._home(dash, npc, v.key, text), limit=DESCRIPTION_MAX)
            out["descriptionFrom"] = "job" if npc.klass else "race_sex"
        except DashboardError as e:
            out["blocked"] = e.message
        return out

    def write_from_bio(self, uuid: str) -> dict:
        """Fill the description from the NPC's written profile and biography (with race, sex and class): never invented. {description, hasBio, detail, from (what was written)};
        with neither, only the detail."""
        try:
            dash = self.dashboard()
            dash.forget()          # (a button the player pressed reads fresh, never what a loop remembered)
            npc = self._find(dash, uuid)
            if npc is None:
                return {"description": "", "hasBio": False, "detail": WORDS["no_character"]}
            key = dash.canonical_key(npc)
            if key:
                dash.forget(key)
            text, kind = automatic_voices.default_profile(dash, npc, key, strict=True)
            if not text:
                return {"description": "", "hasBio": False, "detail": WORDS["no_bio"].format(who=npc.name)}
            d = nvd.describe(key or npc.name, npc.race, npc.gender, npc.klass, text, home=self._home(dash, npc, key, text), limit=DESCRIPTION_MAX)
            return {"description": d, "hasBio": True, "detail": "", "from": kind}
        except DashboardError as e:
            return {"description": "", "hasBio": False, "detail": e.message}

    # ---- Draft with AI / Rewrite line ----
    def _draft_prompt(self, uuid: str, what: str, typed: str) -> tuple:
        """(name, system, user) for the model, with the profile and bio read fresh, as Write from bio reads them. Raises voice_draft.DraftTrouble."""
        try:
            dash = self.dashboard()
            dash.forget()
            npc = self._find(dash, uuid)
            if npc is None:
                raise voice_draft.DraftTrouble(voice_draft.NO_CHARACTER)
            key = dash.canonical_key(npc)
            if key:
                dash.forget(key)
            writing = automatic_voices.default_profile(dash, npc, key, strict=True)[0]
        except DashboardError as e:
            raise voice_draft.DraftTrouble(voice_draft.SKYRIMNET_DOWN if e.code == "unreachable" else voice_draft.SKYRIMNET_QUIET)
        try:
            info = dash.actor_info(key) if key else None
        except Exception:
            info = None
        race = npc.race or (info.race if info else None)
        gender = npc.gender or (info.gender if info else None)
        factions = info.factions if info else ()
        trade = npc.klass or nvd.job_hint(npc.name, factions)
        if what == "line":
            return (npc.name, *voice_draft.line_prompt(npc.name, race, gender, factions, trade, writing, typed))
        return (npc.name, *voice_draft.description_prompt(npc.name, race, gender, key or npc.name, factions, trade, writing, typed, limit=DESCRIPTION_MAX))

    async def draft(self, request, uuid: str, what: str, typed) -> dict:
        """{text, reason}: the Dialogue model's description or sample line, cleaned and cut to the box's limit; or why there is none. Only ever on the player's press."""
        what = "line" if what == "line" else "description"
        try:
            if self.ask is None:
                raise voice_draft.DraftTrouble(voice_draft.NO_MODEL)
            name, system, user = await asyncio.to_thread(self._draft_prompt, str(uuid or ""), what, clean(typed, DESCRIPTION_MAX))
            reply = await self.ask(request, system, user)
            text = voice_draft.clean_reply(reply, LINE_MAX if what == "line" else DESCRIPTION_MAX, name, spoken=what == "line")
            if not text:
                raise voice_draft.DraftTrouble(voice_draft.NOTHING_BACK)
        except voice_draft.DraftTrouble as e:
            self.log(f"Custom voice: no {what} draft ({e.reason})")
            return {"text": "", "reason": e.reason}
        except Exception as e:
            self.log(f"Custom voice: no {what} draft ({e.__class__.__name__})")
            return {"text": "", "reason": voice_draft.NO_ANSWER}
        return {"text": text, "reason": ""}

    async def can_draft(self) -> bool:
        try:
            return self.ai_ready is not None and bool(await self.ai_ready())
        except Exception:
            return False

    # ---- takes ----
    def _path(self, tid: str, ext: str) -> Path:
        return self.takes_dir / f"{tid}{ext}"

    def prune(self) -> None:
        """Delete the takes older than an hour: the clip goes with its note. A clip whose note is missing (it was never finished) goes once it is a minute old."""
        now = self.clock()
        try:
            names = list(self.takes_dir.iterdir())
        except OSError:
            return
        notes = {p.stem for p in names if p.suffix == ".json"}
        for p in names:
            try:
                if p.suffix == ".json":
                    if now - float(json.loads(p.read_text(encoding="utf-8")).get("at", 0)) > TAKE_KEEP_S:
                        p.unlink()
                        self._path(p.stem, ".wav").unlink(missing_ok=True)
                elif p.suffix in (".wav", ".tmp") and (p.suffix == ".tmp" or p.stem not in notes) and time.time() - p.stat().st_mtime > 60:
                    p.unlink()
            except (OSError, ValueError):
                pass

    def _save_take(self, tid: str, wav: bytes, meta: dict) -> None:
        self.takes_dir.mkdir(parents=True, exist_ok=True)
        for ext, data in ((".wav", wav), (".json", json.dumps(meta).encode("utf-8"))):
            tmp = self.takes_dir / f"{tid}{ext}.tmp"
            tmp.write_bytes(data)
            os.replace(tmp, self._path(tid, ext))

    def _load_take(self, tid: str) -> Optional[tuple]:
        if not _ID.match(str(tid or "")):
            return None
        self.prune()
        try:
            meta = json.loads(self._path(tid, ".json").read_text(encoding="utf-8"))
            wav = self._path(tid, ".wav").read_bytes()
        except (OSError, ValueError):
            return None
        return meta, wav

    def take_audio(self, tid: str) -> Optional[bytes]:
        got = self._load_take(tid)
        return got[1] if got else None

    def check_inputs(self, uuid: str, description, line, accent, takes, filled=None, filled_from=None) -> tuple:
        """(clean values, problem): `problem` is the warning line, empty when the details are fine. The line may be any length (up to a safety cap); the description is limited."""
        if not str(uuid or "").strip():
            return None, WORDS["no_character"]
        description = clean(description, 100000)
        if not description:
            return None, WORDS["no_description"]
        if len(description) > DESCRIPTION_MAX:
            return None, WORDS["too_long"].format(n=DESCRIPTION_MAX)
        accent = accent if accent in ACCENTS else "Default"
        try:
            n = max(1, min(TAKES_MAX, int(takes)))
        except (TypeError, ValueError):
            n = TAKES_MAX
        filled = clean(filled, LINE_MAX) if isinstance(filled, str) else None
        filled_from = filled_from if filled_from in nvd.FILLED_FROM else None
        return {"uuid": str(uuid), "description": description, "line": clean(line, LINE_MAX), "accent": accent, "takes": n, "filled": filled, "filledFrom": filled_from,
                "based_on": nvd.prompt_source(description, filled, filled_from)}, ""

    async def start_takes(self, uuid: str, description, line, accent, takes, filled=None, filled_from=None) -> dict:
        """Start making the takes in the background: {job} (or {detail} when the details are not right). Poll `job(id)`.
        `filled` and `filled_from`: what MultiProxy had put in the description box, and from what, so the saved voice can say whose words it was made from."""
        cloud = self.cloud()
        designer, why = (None, "") if cloud is not None else self.place()
        if why:
            return {"detail": why}
        vals, problem = self.check_inputs(uuid, description, line, accent, takes, filled, filled_from)
        if problem:
            return {"detail": problem}
        if sum(1 for j in self.jobs.values() if j["state"] == "running") >= JOBS_WAITING_MAX:
            return {"detail": WORDS["queue_full"]}
        self.prune()
        seeds: set = set()
        while len(seeds) < vals["takes"]:
            seeds.add(self.rng.randrange(1, 2_000_000_000))          # a different seed for every take
        now_ms = int(self.clock() * 1000)
        rows = [{"id": f"t{now_ms + i}-{seed}", "seed": seed, "state": "waiting", "detail": ""} for i, seed in enumerate(sorted(seeds))]
        jid = f"j{now_ms}-{self.rng.randrange(1, 10**6)}"
        job = {"id": jid, "state": "running", "takes": rows, "values": vals, "cloud": cloud, "designer": designer}          # (the maker chosen when the button was pressed)
        self.jobs[jid] = job
        for old in sorted(self.jobs)[:-JOBS_REMEMBERED]:
            self.jobs.pop(old, None)
        job["task"] = asyncio.ensure_future(self._run(job))
        return {"job": jid}

    def last_takes(self, uuid: str) -> Optional[dict]:
        """The newest takes made (or being made) for this NPC, so the pop-up shows them again after Close: {job, description, line, accent, nTakes, takes}. None when there are
        none, or they are past their hour."""
        for j in reversed(list(self.jobs.values())):
            v = j["values"]
            if v["uuid"] != str(uuid or ""):
                continue
            if j["state"] != "running" and self.clock() - j.get("ended", 0) > TAKE_KEEP_S:
                return None
            takes = self.job(j["id"])["takes"]
            if all(t["state"] == "expired" for t in takes):
                return None
            return {"job": j["id"], "description": v["description"], "line": v["line"], "accent": v["accent"], "nTakes": v["takes"], "takes": takes, "filled": v["filled"], "filledFrom": v["filledFrom"]}
        return None

    def job(self, jid: str) -> Optional[dict]:
        j = self.jobs.get(str(jid or ""))
        if not j:
            return None
        self.prune()
        gone = {r["id"] for r in j["takes"] if r["state"] == "ready" and not self._path(r["id"], ".wav").exists()}
        return {"state": j["state"], "takes": [{"id": r["id"], "state": "expired" if r["id"] in gone else r["state"], "detail": r["detail"], "trouble": r.get("trouble", "")} for r in j["takes"]]}

    async def _turn(self) -> bool:
        """One at a time, and speech first: wait until MultiProxy's voice has no line being made or waiting. False when it stayed busy too long."""
        end = time.monotonic() + TURN_WAIT_S
        while self.idle is not None and not self.idle():
            if time.monotonic() > end:
                return False
            await asyncio.sleep(0.2)
        return True

    async def _run(self, job: dict) -> None:
        if self._lock is None:
            self._lock = asyncio.Lock()
        v = job["values"]
        line = v["line"] or ""
        cloud = job["cloud"]
        description = v["description"]
        if cloud is not None:          # (the cloud takes DESCRIPTION_MAX in all: the accent, added at the end, must not be what is cut)
            description = nvd.fit(description, DESCRIPTION_MAX - len(with_accent("", v["accent"])))
        words = with_accent(description, v["accent"])
        designer = cloud or job["designer"] or self.designer
        if not line:
            line = getattr(designer, "sentence", nvd.SENTENCE)          # (a design needs words to say; the cloud's are short)
        try:
            async with self._lock:          # (one take at a time, also across two jobs)
                failed, trouble = "", ""
                for row in job["takes"]:
                    if failed or trouble:
                        row["state"], row["detail"], row["trouble"] = "failed", failed, trouble
                        continue
                    row["state"] = "making"
                    if not await self._turn():
                        failed = WORDS["voice_busy"]
                        row["state"], row["detail"] = "failed", failed
                        continue
                    if self.gate is not None and cloud is None:
                        try:
                            self.gate.started()
                        except Exception:
                            pass
                    try:
                        wav = await designer.design(words, line, row["seed"])
                        if not wav:
                            raise ValueError("empty clip")
                        self._save_take(row["id"], wav, {"uuid": v["uuid"], "description": words, "line": line, "accent": v["accent"], "seed": row["seed"], "at": self.clock(), "cloud": cloud is not None, "based_on": v["based_on"]})
                        row["state"] = "ready"
                    except cloud_voice.CloudTrouble as e:
                        trouble = "net" if e.code == "busy" else e.code          # ("busy" has no words of its own)
                        self.log(f"Custom voice: Cloud voice trouble ({e.code})")
                        row["state"], row["trouble"] = "failed", trouble
                    except Exception as e:
                        failed = getattr(e, "message", None) or WORDS["take_failed"]
                        self.log(f"Custom voice: a take failed ({automatic_voices.why_failed(e)})")
                        row["state"], row["detail"] = "failed", failed
        finally:
            job["state"], job["ended"] = "done", self.clock()
            try:
                asyncio.get_running_loop().call_later(TAKE_KEEP_S + 5, self.prune)          # the takes go after their hour even if nobody opens the card again
            except RuntimeError:
                pass

    # ---- keep and put back ----
    async def keep(self, uuid: str, tid: str) -> dict:
        """Keep one take: it becomes the NPC's custom recording (the line as its words), replacing what is there; a copy of the old one is saved first. Warm it afterwards with `warmed()`.
        {ok, state, detail, opId, voiceId}."""
        got = self._load_take(tid)
        if got is None:
            return {"ok": False, "state": "kept", "detail": WORDS["no_take"]}
        meta, wav = got
        if meta.get("uuid") != str(uuid or ""):
            return {"ok": False, "state": "kept", "detail": WORDS["wrong_npc"]}
        try:
            dash = self.dashboard()
            npc = self._find(dash, uuid)
        except DashboardError as e:
            return {"ok": False, "state": "failed", "detail": e.message}
        if npc is None:
            return {"ok": False, "state": "kept", "detail": WORDS["no_character"]}
        note = {"who": npc.name, "source": "custom-voice", "seed": meta.get("seed"), "playthrough": None, "based_on": meta.get("based_on")}
        res = await self.swapper(dash).swap(npc, clip=(wav, meta.get("line") or "", meta.get("description") or ""), note=note, replace=True)
        try:
            self.on_changed(npc.uuid)
        except Exception:
            pass
        if res.ok:
            return {"ok": True, "state": res.state, "detail": "", "opId": res.op_id, "voiceId": res.voice_id, "notes": res.notes}
        return {"ok": False, "state": res.state, "detail": res.reason, "opId": res.op_id}

    async def warmed(self, voice_id: Optional[str]) -> bool:
        """Make the kept voice ready at once (on the voice engine's own loop). False when it could not be done: it is then readied the usual way."""
        if not voice_id or self.warm is None:
            return False
        try:
            return bool(await self.warm(voice_id))
        except Exception:
            return False

    async def remove(self, op_id: str, anyway: bool = False) -> dict:
        """Put the old voice and recording back. {state, detail}: state needs-answer when it was changed after MultiProxy set it (detail is the question). Redo is making new takes."""
        try:
            dash = self.dashboard()
        except DashboardError as e:
            return {"state": "partial", "detail": e.message}
        r = await self.swapper(dash).restore(str(op_id or ""), ask=lambda m: bool(anyway))
        try:
            self.on_changed(None)
        except Exception:
            pass
        return {"state": r.state, "detail": " ".join(r.notes)}


def run_in_thread(coro_fn):
    """The swap and the restore talk to SkyrimNet with plain blocking calls: they run on a worker thread with their own loop, so the page never waits on them."""
    return asyncio.to_thread(lambda: asyncio.run(coro_fn()))


def setup(app, fv, handles, ready_voices, settings_dir: Callable[[], str], logger, place: Callable[[], tuple] = lambda: (None, ""), base_url: str = DEFAULT_BASE,
          where: Callable[[], str] = lambda: "pc") -> CustomVoice:
    """The routes. `fv`: fix_voice.FixVoice (its register, idle and journal are reused: one journal, one way into SkyrimNet). `ready_voices`: ready_voices.ReadyVoices (its gate, and the
    side that makes a new voice ready). `where()`: the Make voices choice, "pc", "device" or "cloud". `place()`: see CustomVoice."""
    from fastapi import Request
    from fastapi.responses import JSONResponse, Response

    async def warm(voice_id: str) -> bool:
        return await ready_voices.side.prepare(voice_id)

    def cloud():
        return cloud_voice.auto_designer() if where() == "cloud" else None          # (no cloud maker ready: the card shows where the voice runs, and so does this)

    cv = CustomVoice(Path(settings_dir()) / "npc-voices", lambda: Dashboard(base_url), EngineDesigner(handles.engine), fv.register, idle=fv.idle,
                     gate=getattr(ready_voices, "gate", None), warm=warm, place=place, log=lambda m: logger.info(m), cloud=cloud)
    cv.on_changed = lambda uuid: fv.on_changed(uuid)          # (read when called: Ready voices is wired to fix_voice after this)
    cv.prune()

    def bad(detail: str, status: int = 409):
        return JSONResponse({"detail": detail}, status_code=status)

    async def body(request: Request) -> dict:
        try:
            d = await request.json()
            return d if isinstance(d, dict) else {}
        except Exception:
            return {}

    async def guarded(fn, *a):
        try:
            return await asyncio.to_thread(fn, *a)
        except DashboardError as e:
            return JSONResponse({"detail": e.message, "code": e.code}, status_code=409)          # (the code lets the page tell "can't reach SkyrimNet" apart)

    @app.get("/config/custom-voice/search")
    async def custom_search(q: str = ""):
        return await guarded(cv.search, q)

    @app.get("/config/custom-voice/near")
    async def custom_near():
        return await guarded(cv.near)

    @app.get("/config/custom-voice/npc")
    async def custom_npc(uuid: str = ""):
        record, ready = await asyncio.gather(guarded(cv.record, uuid), cv.can_draft())
        if isinstance(record, dict):
            record["ai"] = ready
        return record

    @app.post("/config/custom-voice/bio")
    async def custom_bio(request: Request):
        return await guarded(cv.write_from_bio, str((await body(request)).get("uuid") or ""))

    @app.post("/config/custom-voice/draft")
    async def custom_draft(request: Request):
        d = await body(request)
        return await cv.draft(request, str(d.get("uuid") or ""), str(d.get("what") or ""), d.get("description"))

    @app.post("/config/custom-voice/takes")
    async def custom_takes(request: Request):
        d = await body(request)
        out = await cv.start_takes(d.get("uuid"), d.get("description"), d.get("line"), d.get("accent"), d.get("takes"), d.get("filled"), d.get("filledFrom"))
        return bad(out["detail"]) if out.get("detail") else out

    @app.get("/config/custom-voice/job")
    async def custom_job(id: str = ""):
        j = cv.job(id)
        return j if j is not None else bad(WORDS["no_take"], 404)

    @app.get("/config/custom-voice/take")
    async def custom_take(id: str = ""):
        wav = await asyncio.to_thread(cv.take_audio, id)
        if not wav:
            return bad(WORDS["no_take"], 404)
        return Response(content=wav, media_type="audio/wav", headers={"Cache-Control": "no-store"})

    @app.post("/config/custom-voice/keep")
    async def custom_keep(request: Request):
        d = await body(request)
        out = await run_in_thread(lambda: cv.keep(str(d.get("uuid") or ""), str(d.get("take") or "")))
        if out.get("ok"):
            out["warm"] = await cv.warmed(out.get("voiceId"))          # (on the page's own loop: that is where the voice engine lives)
        logger.info(f"Custom voice: keep -> {out.get('state')}")
        return out

    @app.post("/config/custom-voice/remove")
    async def custom_remove(request: Request):
        d = await body(request)
        out = await run_in_thread(lambda: cv.remove(str(d.get("opId") or ""), bool(d.get("anyway"))))
        logger.info(f"Custom voice: put back -> {out.get('state')}")
        return out

    return cv
