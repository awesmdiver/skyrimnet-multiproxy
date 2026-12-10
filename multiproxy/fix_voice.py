"""Fix this voice (2026-12-04, mockup Revision 4 of `design/mockup-skyrimnet-api-voice-features.html`, final words `design/gemini-voice-features-words-rev4.md`).

From one voice line on the voice's Speeds page, the player gives THAT character a new voice: describe one (Breeze makes two takes from the description) or pick one of their own
voice clips, hear it beside the current voice, and keep it. SkyrimNet already lets players set an NPC's voice, so this is the only place MultiProxy offers it.

The write into SkyrimNet is the one built in "Unique NPC voices, part 1" (#635, `npc_voice_swap.py`), and its rules stand: check before writing, keep a voice the player chose (any
voice or recording SkyrimNet already has for the character), back up and journal every write, restore exactly, stop on any reply it does not know, never swap while a line is being
made. This file only finds the character a voice line names, makes the takes, and hands the picked clip to the swap.

Kept per playthrough: not yet. The playthrough module ("MultiProxy keeps each playthrough apart and knows where you are") is not on main, so every change is kept in the swap's
journal (`<settings>/npc-voices/journal.json`), with who the line named and the voice it had.

Routes (all under /config/, so the page's own write guard applies: local_guard.py):
  GET  /config/fix-voice/open?who=&voice=&uuid=   (uuid: Make voice, from Ready voices' Around you, one exact character) who the line names, how many others share the voice, a description to start from, and why it cannot be changed (when it cannot)
  POST /config/fix-voice/now   {voice}      a short sample in the current voice (the sound)
  POST /config/fix-voice/takes {description}  two takes from the description -> {takes: [{id, description}]}
  GET  /config/fix-voice/take?id=           a take's sound
  POST /config/fix-voice/use   {who, voice, uuid, pick: {kind: "take", id} | {kind: "clip", voice}}
  POST /config/fix-voice/restore {opId, anyway}
"""
import asyncio
import random
import re
import time
from contextlib import closing
from pathlib import Path
from typing import Callable, Optional

import automatic_voices
import npc_voice_design as nvd
import npc_voice_swap as nvs
from skyrimnet_dashboard import DEFAULT_BASE, Dashboard, DashboardError, Incompatible
from voice_engine import VoiceEngineError

TAKES = 2                     # takes made for one press of Make takes
TAKES_KEPT = 12               # takes kept in memory (the newest), so ▶ Play works on the last few presses
SKIP_WHO = {"", "you", "narrator", "-", "–", "—"}

# On-screen words, quoted in the handoff (the Gemini word pass comes later). The reasons from #635 (npc_voice_swap.WORDS, skyrimnet_dashboard.WORDS) are used as they are.
WORDS = {
    "not_near": "Move closer to {who} · Stand near `{who}` in-game to give them a new voice.",
    "two_near": "Multiple matches nearby · More than one `{who}` is near you, so MultiProxy can't tell which one to change.",
    "no_take": "Take expired · That take is gone. Make new takes again.",
    "no_clip": "Clip unavailable · That clip can't be used. Pick another one.",
    "kept": "{who} {reason}, so MultiProxy kept it.",
}
# The three "already has a voice someone chose" reasons, each its own line (Gemini, 2026-12-04); keyed by npc_voice_swap.WORDS' own reason, so they follow its words.
KEPT_LINES = {
    "recording": "Custom recording kept · `{who}` already has a custom recording, so MultiProxy kept it.",
    "voice": "Chosen voice kept · `{who}` already has a chosen voice, so MultiProxy kept it.",
    "ours": "Made voice kept · `{who}` has a voice MultiProxy made (can be redone or put back), so MultiProxy kept it.",
}
KEEP_REASONS = (nvs.WORDS["recording"], nvs.WORDS["voice"], nvs.WORDS["ours"])          # the reasons that read "<who> has ...": the character already has a voice someone chose


def can_fix(who) -> bool:
    """A voice line gets a Fix voice button only when it names a character: not the player, not the narrator, not unknown."""
    return isinstance(who, str) and who.strip().lower() not in SKIP_WHO


def others_sharing(db: str, voice: Optional[str], who: Optional[str]) -> Optional[int]:
    """How many other characters MultiProxy has heard speak with this voice (its own voice lines; the player and the narrator left out). None when it can't be read."""
    if not voice:
        return None
    try:
        import speed_store
        with closing(speed_store.reader(db)) as conn:
            have = {r[1] for r in conn.execute("PRAGMA table_info(voice_log)")}
            if not {"who", "voice"} <= have:
                return None
            names = {str(r[0]).strip().lower() for r in conn.execute("SELECT DISTINCT who FROM voice_log WHERE voice = ? AND who IS NOT NULL", (voice,))}
    except Exception:
        return None
    return len({n for n in names if can_fix(n)} - {str(who or "").strip().lower()})


def kept_words(who: str, reason: str) -> str:
    for key in KEPT_LINES:
        if reason == nvs.WORDS[key]:
            return KEPT_LINES[key].format(who=who)
    if reason in KEEP_REASONS:
        return WORDS["kept"].format(who=who, reason=reason)
    r = (reason or "").strip()
    return (r[:1].upper() + r[1:]).rstrip(".") + "." if r else ""


def latest_ops(journal: nvs.Journal) -> dict:
    """lower-cased name -> the newest op of that character that is still in place (state done): the voice MultiProxy set, which can be put back."""
    best: dict = {}
    for op in journal.load()["ops"].values():
        name = str(op.get("who") or op.get("name") or "").strip().lower()
        if not name:
            continue
        if name not in best or op.get("started", 0) >= best[name].get("started", 0):
            best[name] = op
    return {n: op for n, op in best.items() if op.get("state") == "done"}


def annotate(rows: list, journal: Optional[nvs.Journal]) -> list:
    """Each voice line gets `fix`: "undo" (with `fixOp`) when MultiProxy set this character's voice and it can be put back, "fix" when it names a character, else None."""
    ops = latest_ops(journal) if journal is not None else {}
    for r in rows:
        who = r.get("who")
        op = ops.get(str(who or "").strip().lower()) if can_fix(who) else None
        r["fix"] = "undo" if op else ("fix" if can_fix(who) else None)
        r["fixOp"] = op.get("id") if op else None
    return rows


class FixVoice:
    """`dashboard()` gives the SkyrimNet dashboard client. `engine` makes takes (`design_clip`). `register(title, wav, words)` keeps the clip as a voice in MultiProxy and returns its
    id. `idle()` says MultiProxy's voice has no line being made or waiting. `clip_of(voice)` -> (wav, words) of one of the player's clips, or None. `sample(voice)` -> a short line in
    that voice (the sound). `place()` -> (designer, why it can't make a voice now or "") for the card's Make voices choice (voice_places.py); by default `engine`."""

    def __init__(self, folder, dashboard: Callable[[], Dashboard], engine, register: Callable, idle: Optional[Callable[[], bool]] = None,
                 clip_of: Callable = lambda v: None, sample: Optional[Callable] = None, place: Optional[Callable[[], tuple]] = None, db: Optional[str] = None,
                 wait_idle_s: float = 10.0, rng: Optional[random.Random] = None):
        self.folder, self.dashboard, self.engine, self.register, self.idle = Path(folder), dashboard, engine, register, idle
        self.clip_of, self.sample, self.db, self.wait_idle_s = clip_of, sample, db, wait_idle_s
        self.place = place or (lambda: (automatic_voices.PcDesigner(self.engine), ""))
        self.rng = rng or random.Random()
        self.takes: dict = {}                 # id -> {"wav", "description", "at"}
        self._journal: Optional[nvs.Journal] = None
        self.on_changed: Callable = lambda uuid: None          # told after a voice was given (the character's uuid) or put back (None): Ready voices checks again

    @property
    def journal(self) -> nvs.Journal:
        if self._journal is None:
            self._journal = nvs.Journal(self.folder)
        return self._journal

    def swapper(self, dash: Dashboard) -> nvs.NpcVoiceSwapper:
        return nvs.NpcVoiceSwapper(dash, self.folder, self.engine, self.register, idle=self.idle, wait_idle_s=self.wait_idle_s)

    # ---- who the line names ----
    def find(self, dash: Dashboard, who: str, uuid: str = ""):
        """(npc, key, problem): the one nearby character with this name. The name alone is a label, so two different characters with it near the player is a stop.
        With `uuid` (Make voice, from Ready voices' Around you: SkyrimNet's own id from the nearby answer), exactly that character."""
        if uuid:
            npc = next((n for n in dash.nearby() if n.uuid == uuid), None)
            if npc is None:
                return None, None, WORDS["not_near"].format(who=who)
            return npc, dash.canonical_key(npc), ""
        same = [n for n in dash.nearby() if n.name.strip().lower() == who.strip().lower()]
        if not same:
            return None, None, WORDS["not_near"].format(who=who)
        keys = {dash.canonical_key(n) for n in same}
        if len(same) > 1 and len(keys) > 1:
            return None, None, WORDS["two_near"].format(who=who)
        return same[0], next(iter(keys)), ""

    def owner(self, dash: Dashboard, npc) -> Optional[dict]:
        """Who set this character's voice, by the same check Fix this voice makes before it writes (npc_voice_swap.check_eligibility), for Ready voices' Around you:
        {"kind": "none"} no custom voice; "skyrimnet" a voice or recording the player set in SkyrimNet (never replaced); "ours" the voice MultiProxy made ("voice": its id);
        "cant" SkyrimNet has them in a way MultiProxy can't change. None when SkyrimNet did not answer or has no character for them yet (asked again later)."""
        key = dash.canonical_key(npc)
        ours = self.journal.ours_for(key) if key else None
        v = nvs.check_eligibility(dash, npc, ours)
        if v.eligible:
            return {"kind": "none"}
        if v.code in ("voice", "recording"):
            return {"kind": "skyrimnet"}
        if v.code == "ours":
            return {"kind": "ours", "voice": ours}
        if v.code in ("no-answer", "no-character"):
            return None
        return {"kind": "cant"}

    def open(self, who: str, voice: Optional[str], uuid: str = "") -> dict:
        """What the dialog starts with. `blocked` is the one warning line (empty when the character can be changed). `uuid`: Make voice (one exact character)."""
        out = {"who": who, "voice": voice or "", "others": others_sharing(self.db, voice, who) if self.db else None, "description": nvd.describe(who, None, None), "blocked": ""}
        if not can_fix(who):
            out["blocked"] = WORDS["not_near"].format(who=who or "them")
            return out
        try:
            dash = self.dashboard()
            npc, key, problem = self.find(dash, who, uuid)
            if problem:
                out["blocked"] = problem
                return out
            out["description"] = nvd.describe(key or who, npc.race, npc.gender, npc.klass, None)          # race, sex and class only when SkyrimNet gave them: never invented
            ours = self.journal.ours_for(key) if key else None
            v = nvs.check_eligibility(dash, npc, ours)
            if not v.eligible:
                out["blocked"] = kept_words(who, v.reason)
        except DashboardError as e:
            out["blocked"] = e.message
        return out

    # ---- takes ----
    async def make_takes(self, description: str) -> list:
        description = nvd.fit(description, 600)
        designer, why = self.place()
        if why:
            raise VoiceEngineError(409, why)
        sentence = getattr(designer, "sentence", nvd.SENTENCE)
        out = []
        for _ in range(TAKES):
            seed = self.rng.randrange(1, 2_000_000_000)
            wav = await designer.design(description, sentence, seed)
            tid = f"t{int(time.time() * 1000)}-{seed}"
            self.takes[tid] = {"wav": wav, "description": description, "sentence": sentence, "seed": seed, "at": time.time()}
            out.append({"id": tid, "description": description})
        for old in sorted(self.takes, key=lambda k: self.takes[k]["at"])[:-TAKES_KEPT]:
            self.takes.pop(old, None)
        return out

    def take_audio(self, tid: str) -> Optional[bytes]:
        t = self.takes.get(str(tid or ""))
        return t["wav"] if t else None

    # ---- use and put back ----
    async def _picked(self, pick: dict) -> tuple:
        """(wav, words, description, source) of the pick, or raises ValueError with the warning line."""
        kind = (pick or {}).get("kind")
        if kind == "take":
            t = self.takes.get(str(pick.get("id") or ""))
            if not t:
                raise ValueError(WORDS["no_take"])
            return t["wav"], t["sentence"], t["description"], {"source": "take", "seed": t["seed"]}
        if kind == "clip":
            got = await nvs._maybe(self.clip_of(str(pick.get("voice") or "")))
            if not got or not got[0]:
                raise ValueError(WORDS["no_clip"])
            return got[0], got[1] or "", "", {"source": "clip", "clip": str(pick.get("voice") or "")}
        raise ValueError(WORDS["no_clip"])

    async def use(self, who: str, voice: Optional[str], pick: dict, uuid: str = "") -> dict:
        """Give the character the picked voice. {ok, state, detail, opId}: `detail` is the warning line when it did not happen."""
        if not can_fix(who):
            return {"ok": False, "state": "kept", "detail": WORDS["not_near"].format(who=who or "them")}
        try:
            wav, words, description, source = await self._picked(pick)
        except ValueError as e:
            return {"ok": False, "state": "kept", "detail": str(e)}
        try:
            dash = self.dashboard()
            npc, key, problem = self.find(dash, who, uuid)
        except DashboardError as e:
            return {"ok": False, "state": "failed", "detail": e.message}
        if problem:
            return {"ok": False, "state": "kept", "detail": problem}
        ours = self.journal.ours_for(key) if key else None
        v = nvs.check_eligibility(dash, npc, ours)
        if not v.eligible:
            return {"ok": False, "state": "kept", "detail": kept_words(who, v.reason)}
        res = await self.swapper(dash).swap(npc, clip=(wav, words, description), note={"who": who, "voiceWas": voice or None, "playthrough": None, **source})
        try:
            self.on_changed(npc.uuid)         # (Ready voices checks this character again)
        except Exception:
            pass
        if res.ok:
            return {"ok": True, "state": res.state, "detail": "", "opId": res.op_id, "notes": res.notes}
        detail = kept_words(who, res.reason) if res.state == "kept" else res.reason
        return {"ok": False, "state": res.state, "detail": detail, "opId": res.op_id}

    async def restore(self, op_id: str, anyway: bool = False) -> dict:
        """Put the old voice back. {state, detail}: state needs-answer when the voice was changed after MultiProxy set it (detail is the question)."""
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


def setup(app, handles, settings_dir: Callable[[], str], db: str, logger, location: Callable[[], str] = lambda: "this", base_url: str = DEFAULT_BASE,
          place: Optional[Callable[[], tuple]] = None) -> FixVoice:
    """The routes. `handles`: voice_wiring.VoiceHandles (the local engine, the voice service, the way to the other devices). `location()`: "this" or the device the voice runs on."""
    from fastapi import Request
    from fastapi.responses import JSONResponse, Response
    from voice_clips import voice_key

    engine, service = handles.engine, handles.service

    def elsewhere() -> str:
        """The other device the voice runs on, or "" (this one)."""
        pc = str(location() or "this")
        return "" if pc == "this" or getattr(handles, "remote", None) is None else pc

    async def register(title: str, wav: bytes, words: str) -> str:
        key = voice_key(title)
        pc = elsewhere()
        if pc:          # the clip goes to the device that speaks it first: if it can't, nothing has changed anywhere
            files = getattr(getattr(handles, "backups", None), "files", None)
            if files is not None:
                await files.registering(pc, key)          # (an older delete of this name must not land after it)
            try:
                await handles.remote.clips_add(pc, key, wav, "yours", words)
            except Exception as e:
                raise nvs.NotKept(getattr(e, "message", None) or f"Can't reach `{pc}` · `{pc}` didn't answer.")
        engine.clips.add(title, wav, words)
        try:
            service.clip_changed(key)
        except Exception:
            pass
        return key

    async def clip_of(voice: str):
        pc = elsewhere()
        try:
            listing = await handles.remote.clips_list(pc, fresh=True) if pc else engine.clips.listing()          # (the player's clips live where the voice runs)
            rows = [r for r in listing if r.get("voice") == voice_key(voice) and r.get("source") == "yours" and r.get("supported")]
            if not rows:
                return None
            data = await handles.remote.clips_audio(pc, voice, "yours") if pc else engine.clips.audio(voice, "yours")
        except VoiceEngineError:
            return None
        return data, rows[0].get("words") or ""

    async def sample(voice: str) -> bytes:
        return await service.speak_test(nvd.SENTENCE, voice)

    fv = FixVoice(Path(settings_dir()) / "npc-voices", lambda: Dashboard(base_url), engine, register, idle=lambda: service.queue.idle,
                  clip_of=clip_of, sample=sample, place=place, db=db)

    def bad(detail: str, status: int = 409):
        return JSONResponse({"detail": detail}, status_code=status)

    async def body(request: Request) -> dict:
        try:
            d = await request.json()
            return d if isinstance(d, dict) else {}
        except Exception:
            return {}

    @app.get("/config/fix-voice/open")
    async def fix_voice_open(who: str = "", voice: str = "", uuid: str = ""):
        return await asyncio.to_thread(fv.open, who, voice, uuid)

    @app.post("/config/fix-voice/now")
    async def fix_voice_now(request: Request):
        d = await body(request)
        try:
            wav = await fv.sample(str(d.get("voice") or ""))
        except VoiceEngineError as e:
            return bad(e.message, e.status if isinstance(e.status, int) and 400 <= e.status < 600 else 502)
        except Exception as e:
            logger.warning(f"Fix voice: the sample of the current voice failed ({e.__class__.__name__})")
            return bad("Sample line failed · The voice couldn't say the sample line.", 502)
        return Response(content=wav, media_type="audio/wav", headers={"Cache-Control": "no-store"})

    @app.post("/config/fix-voice/takes")
    async def fix_voice_takes(request: Request):
        d = await body(request)
        try:
            return {"takes": await fv.make_takes(str(d.get("description") or ""))}
        except VoiceEngineError as e:
            return bad(e.message, e.status if isinstance(e.status, int) and 400 <= e.status < 600 else 502)
        except Exception as e:
            logger.warning(f"Fix voice: making takes failed ({automatic_voices.why_failed(e)})")
            return bad("Couldn't make takes · The voice couldn't create the takes.", 502)

    @app.get("/config/fix-voice/take")
    async def fix_voice_take(id: str = ""):
        wav = fv.take_audio(id)
        if not wav:
            return bad(WORDS["no_take"], 404)
        return Response(content=wav, media_type="audio/wav", headers={"Cache-Control": "no-store"})

    @app.post("/config/fix-voice/use")
    async def fix_voice_use(request: Request):
        d = await body(request)
        out = await run_in_thread(lambda: fv.use(str(d.get("who") or ""), str(d.get("voice") or "") or None, d.get("pick") if isinstance(d.get("pick"), dict) else {},
                                                    str(d.get("uuid") or "")))
        logger.info(f"Fix voice: {d.get('who')!s:.40} -> {out.get('state')}")
        return out

    @app.post("/config/fix-voice/restore")
    async def fix_voice_restore(request: Request):
        d = await body(request)
        out = await run_in_thread(lambda: fv.restore(str(d.get("opId") or ""), bool(d.get("anyway"))))
        logger.info(f"Fix voice: put back -> {out.get('state')}")
        return out

    return fv
