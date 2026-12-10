"""Game voices: which standard Skyrim NPCs use each of the game's own voices (`femalecommoner`, `malenord`...), for the NPC voices card's "By game voice" choice (5.1).

Where it comes from (a read-only look at a real SkyrimNet, 2026-12-05; `docs/roadmap/ideas-from-breeze-voice-designer.md`): SkyrimNet gives it.
  * `GET /characters?api=list` names every character SkyrimNet has a profile for, with the actor's form id (`actorFormId`) and `actorFound` (in the game now);
  * `GET /characters?api=actor&character=K` says one actor's voice (`voiceID`), also for an NPC who is not near the player.
  * **Standard Skyrim** is told by the first byte of the form id (the load-order index): the five official files always load first, `00` Skyrim, `01` Update, `02` Dawnguard,
    `03` Hearth Fires, `04` Dragonborn. A light plugin (`FE`), Creation Club and mods (`05` and up) are left out. The voice type's own plugin does not tell this (patch mods add voice
    types to vanilla NPCs).

The read is one `actor` call per NPC, one at a time, about 30 ms apart, on a worker thread (read-only; never more than one run; it can be cancelled); the answer is kept for the session
and read again only when asked. Nothing here writes anywhere.

Routes (under /config/, so the page's own guard applies):
  GET  /config/game-voices          -> {state, done, total, skipped, error, code, voices: [{voice, group, count, npcs: [{uuid, name, form_id, race, gender, location, status, locked}]}]}
        state: "idle" (never read) | "reading" | "done" | "stopped" | "failed"; voices are biggest first, NPCs by name; status: "game" | "ours" | "excluded"
  POST /config/game-voices/read     -> starts a read (when none is running; a second call while reading changes nothing) and answers like GET
  POST /config/game-voices/cancel   -> stops the read; what was read so far is kept
"""
import asyncio
import threading
import time
from typing import Callable, Optional

from skyrimnet_dashboard import Dashboard, DashboardError, game_id

OFFICIAL_INDEXES = (0, 1, 2, 3, 4)          # Skyrim, Update, Dawnguard, Hearth Fires, Dragonborn
PACE_SECONDS = 0.03
NPC_NAME_MAX = 120


def load_order_index(form_id: Optional[str]) -> Optional[int]:
    """The first byte of a form id given as hex text (`98005902` -> 0x98; `87750` -> 0), or None when it is not a form id."""
    try:
        v = int(str(form_id), 16)
    except (TypeError, ValueError):
        return None
    return v >> 24 if 0 <= v <= 0xFFFFFFFF else None


def is_standard(form_id: Optional[str]) -> bool:
    return load_order_index(form_id) in OFFICIAL_INDEXES


def group_of(voice: str) -> str:
    v = voice.lower()
    return "Female" if v.startswith("female") else "Male" if v.startswith("male") else "Other"


class GameVoices:
    """`dashboard()` gives the SkyrimNet client. `ours_keys()` gives the character keys whose voice MultiProxy designed (from the journal): their rows read "ours"."""

    def __init__(self, dashboard: Callable[[], Dashboard], ours_keys: Callable[[], set] = lambda: set(), pace: float = PACE_SECONDS,
                 log: Callable[[str], None] = lambda m: None, clock: Callable[[], float] = time.time):
        self.dashboard, self.ours_keys, self.pace, self.log, self.clock = dashboard, ours_keys, pace, log, clock
        self.state_of: Callable = lambda uuid: {}          # Voices made's {"excluded", "locked"} for a character
        self.state, self.done, self.total, self.skipped, self.error = "idle", 0, 0, 0, ""
        self.code = ""
        self.rows: list = []
        self._cancel = threading.Event()
        self._task: Optional[asyncio.Future] = None

    # ---- what the screen shows ----
    def view(self) -> dict:
        by: dict = {}
        try:
            mine = set(self.ours_keys() or ())
        except Exception:
            mine = set()
        for r in self.rows:
            by.setdefault(r["voice"], []).append(r)
        voices = []
        for voice, npcs in by.items():
            npcs = sorted(npcs, key=lambda r: (r["name"].casefold(), r["uuid"]))
            out = []
            for r in npcs:
                state = self.state_of(r["uuid"]) or {}
                out.append({"uuid": r["uuid"], "name": r["name"], "form_id": r.get("form_id", ""), "race": r["race"], "gender": r["gender"], "location": r["location"],
                            "status": "excluded" if state.get("excluded") else "ours" if r["key"] in mine else "game", "locked": bool(state.get("locked"))})
            voices.append({"voice": voice, "group": group_of(voice), "count": len(npcs), "npcs": out})
        voices.sort(key=lambda v: (-v["count"], v["voice"]))
        return {"state": self.state, "done": self.done, "total": self.total, "skipped": self.skipped, "error": self.error, "code": self.code, "voices": voices}

    # ---- the read ----
    def _scan(self) -> None:
        """On a worker thread: the list, then one actor read per standard NPC."""
        try:
            dash = self.dashboard()
            chars = dash.characters()
            todo = [c for c in chars if c.found is not False and c.key and is_standard(c.form_id)]
            self.total = len(todo)
            seen_uuid: set = set()
            for c in todo:
                if self._cancel.is_set():
                    self.state = "stopped"
                    return
                self.done += 1
                if c.uuid in seen_uuid:
                    continue
                seen_uuid.add(c.uuid)
                try:
                    info = dash.actor_info(c.key, fresh=True)
                except DashboardError as e:
                    if e.code in ("unreachable", "incompatible", "not-local"):
                        raise
                    self.skipped += 1
                    continue
                if not info.voice_type:
                    self.skipped += 1
                    continue
                self.rows.append({"uuid": c.uuid, "key": c.key, "form_id": game_id(c.form_id), "name": c.name[:NPC_NAME_MAX], "voice": info.voice_type.lower(), "race": info.race or "", "gender": info.gender or "",
                                  "location": info.location or ""})
                time.sleep(self.pace)
            self.state = "done"
        except DashboardError as e:
            self.state, self.error, self.code = "failed", e.message, e.code
        except Exception as e:                      # (anything odd ends the read with a plain line; it never reaches the page as a crash)
            self.log(f"Game voices: the read failed ({e.__class__.__name__}).")
            self.state, self.error = "failed", "Can't read voices · Couldn't read game voices from SkyrimNet."

    async def _run(self) -> None:
        await asyncio.to_thread(self._scan)

    def start(self) -> dict:
        if self.state == "reading" and self._task is not None and not self._task.done():
            return self.view()
        self._cancel.clear()
        self.rows, self.done, self.total, self.skipped, self.error, self.code, self.state = [], 0, 0, 0, "", "", "reading"
        self._task = asyncio.ensure_future(self._run())
        return self.view()

    def cancel(self) -> dict:
        if self.state == "reading":
            self._cancel.set()
        return self.view()


def setup(app, gv: GameVoices) -> GameVoices:
    @app.get("/config/game-voices")
    async def game_voices_view():
        return gv.view()

    @app.post("/config/game-voices/read")
    async def game_voices_read():
        return gv.start()

    @app.post("/config/game-voices/cancel")
    async def game_voices_cancel():
        return gv.cancel()

    return gv
