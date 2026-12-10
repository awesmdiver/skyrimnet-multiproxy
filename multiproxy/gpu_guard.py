"""The graphics memory guard (2026-10-26): stops the built-in chat model before Skyrim runs out of graphics memory and crashes.

The old memory check only runs when a model STARTS. The game's own use then grows (a heavy area, a new cell, weather) and nothing was watching. This watches, while Skyrim is running:

  * It sleeps until the Skyrim mod says "started" (local_channel) and goes back to sleep when the game is closed (the "closed" notice, or the game's process gone, which is
    what a crash looks like: no notice ever comes). While the game is closed it reads nothing at all, and neither does it while no built-in model is running.
  * Every READ_SECONDS it reads the free memory of the card each running built-in chat model uses (gpu_monitor.GpuMonitor.card_memory: the driver's own library in this
    process on Windows, so no program is started and no console window can flash up).
  * When a card has had less free memory than the reserve (the larger of RESERVE_PERCENT of the card and RESERVE_FLOOR_MB) for TRIP_SECONDS in a row, it stops the built-in
    chat models on that card with the very call the Stop button makes (LocalModels.stop). Nothing else is MultiProxy's to stop here: not the quick-decisions model, not the
    voice, not Ollama or LM Studio, not anything on a Courier.
  * It starts the model again by itself only once there is room (the reserve + the model's size + headroom free for RESUME_HOLD_SECONDS), never sooner than RESUME_MIN_SECONDS
    after the stop, and not at all after REPEAT_STOPS stops within REPEAT_WINDOW_SECONDS (then the player presses Start). A request never starts a model.
    LocalModels.guard_stops remembers the stop so the Overview and the Local models tab can say so and offer Start; the note ends when
    the model starts (by this guard or the player's Start) or when the game has closed.

Every number below is an estimate, not a measurement; change them here. Nothing in this module imports MultiProxy.
"""
import asyncio
import datetime
import json
import os
import re
import threading
import time
from typing import Callable, Optional


READ_SECONDS = 2.0               # how often the free memory is read while the game is running
TRIP_SECONDS = 5.0               # free memory must stay below the reserve this long, in a row: one dip while the game loads a cell must not trip it
RESERVE_PERCENT = 5.0            # estimate: a card with less than this share of its memory free is nearly full ...
RESERVE_FLOOR_MB = 1536          # ... and so is any card with less than this free (1.5 GB: on a 24 GB or 16 GB card 5 percent is less than this)
PROCESS_CHECK_EVERY = 5          # reads between "is the game's program still there?" (that is how a crash with no "closed" notice is noticed)
EVENTS_FILE = "graphics-guard-events.jsonl"      # one line per stop, kept for good: never pruned
# Starting the model again (2026-11-19). The guard waits for room instead of leaving the model off for good, but never in a loop. All estimates, change them here.
RESUME_MIN_SECONDS = 60.0        # never start a stopped model sooner than this after its stop, however many requests arrive (a request never starts a model)
RESUME_HOLD_SECONDS = 10.0       # the free memory must stay enough this long, in a row, before the model starts
RESUME_HEADROOM_MB = 1024        # the room needed is the reserve above + the model's file size + this much for its working memory
REPEAT_STOPS = 3                 # this many guard stops of one model within REPEAT_WINDOW_SECONDS: it stops starting itself and the Overview says so
REPEAT_WINDOW_SECONDS = 600.0
# Not loading what cannot fit (2026-12-09). A model bigger than the card runs partly in system memory, so it never needs more free than this share of the card.
BIG_MODEL_SHARE = 0.75
# Too many models (2026-12-09, `OverloadWatch`): protecting the PC and MultiProxy itself, game or no game. All estimates, change them here.
RECENT_SECONDS = 120.0           # a model that finished loading this recently still counts as "loading did this"
OVERLOAD_FREE_MB = 768           # with no game: less free graphics memory than this (below the 1 GB the engine itself leaves) while two or more models are on it
RAM_FLOOR_MB = 1024              # system memory: less available than this ...
RAM_PERCENT = 4.0                # ... or than this share of it, is where Windows starts to swap everything and the PC stops responding
RAM_TRIP_SECONDS = 10.0          # for this long, in a row
BUSY_SECONDS = 15.0              # MultiProxy's own loop has not answered for this long while two or more models are loading or loaded

# Every word the player sees from this feature. Kept here so the design side's wording pass has one place to read and change.
WORDS = {
    # The model row's warning line is notice + " " + wait, or repeatNotice + " " + repeat after repeated stops ("Lead-in · details", `values` as chips, **buttons** bold:
    # Gemini's words, 2026-12-04; local_models_ui.py draws it with steps_ui.py's mpWarn, the Overview shows it without the marks).
    "notice": "Paused for Skyrim memory · Stopped `{model}` while Skyrim's graphics memory was nearly full.",
    "wait": "It restarts on its own when there's room.",
    "repeatNotice": "Stopped for Skyrim memory · Stopped `{model}` three times recently while Skyrim's graphics memory was nearly full.",
    "repeat": "Press **Start** when ready.",
    # A model MultiProxy did not load because there was no room for it (it waits like a stopped one).
    "noRoomGame": "Paused for Skyrim memory · Not enough free graphics memory to load `{model}` while Skyrim is running.",
    "noRoom": "Paused for graphics memory · Not enough free graphics memory to load `{model}`.",
    "noRoomWait": "It starts on its own when there's room.",
    "noRoomAnswer": "Your local model is waiting for free graphics memory. It will start when there is room.",
    "answer": "Your local model was stopped to protect Skyrim's graphics memory. It will start again when there is room.",
    "switchTitle": "Protect Skyrim's graphics memory",
    "switchHint": "On: Stops the local chat model if Skyrim runs low on graphics memory.<br>Off: Doesn't stop a model for Skyrim. Too many models still get stopped.",
    "unreadable": "Memory guard inactive · Guard can't read this card, so it isn't protecting your graphics memory.",
}


def can_read(gpu, cards=()) -> bool:
    """Can the guard read this PC's card? It reads NVIDIA cards only, so it can't when the main card is another make and there is no NVIDIA card at all. A card not looked at yet
    (None) is not claimed to be unreadable."""
    if gpu is None or getattr(gpu, "vendor", "nvidia") == "nvidia":
        return True
    return any(getattr(c, "vendor", "") == "nvidia" for c in cards)


def notice(model_name: str, repeated: bool = False, no_room: bool = False, game: bool = False) -> str:
    key = "repeatNotice" if repeated else ("noRoomGame" if game else "noRoom") if no_room else "notice"
    return WORDS[key].format(model=model_name)


def plain(line: str) -> str:
    """A warning line without its marks and lead-in ("Lead-in · details" -> the details, no `chips` or **bold**): for a place that names the problem itself (the Overview)."""
    return re.sub(r"\*\*([^*]+)\*\*", r"\1", re.sub(r"`([^`]*)`", r"\1", line.split(" · ", 1)[-1]))


def threshold_mb(total_mb: float) -> float:
    """Free memory below this is "nearly full" on a card of `total_mb`."""
    return max(total_mb * RESERVE_PERCENT / 100.0, float(RESERVE_FLOOR_MB))


def append_event(path: str, event: dict) -> None:
    """Add one line to the events file. Blocking (run it in a thread). Lines are only ever added."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(event, ensure_ascii=False) + "\n")


class GraphicsGuard:
    """`local` is LocalModels (servers, stop, guard_stops, installed); `monitor` is GpuMonitor (card_memory, skyrim_alive, sample, last_skyrim_mb).
    `game_running()` says whether the mod's "started" notice is in force; `enabled()` is the Settings switch; `cards_fn()` lists the cards (only asked when a model has a card chosen).
    `clock` / `wall` / `sleep` are for tests."""

    def __init__(self, local, monitor, *, game_running: Callable[[], bool], enabled: Callable[[], bool], events_path: str, log,
                 cards_fn: Optional[Callable[[], list]] = None, clock: Callable[[], float] = time.monotonic,
                 wall: Callable[[], datetime.datetime] = datetime.datetime.now, sleep=asyncio.sleep):
        self.local, self.monitor, self.log = local, monitor, log
        self._game_running, self._enabled, self.events_path = game_running, enabled, events_path
        self._cards_fn = cards_fn or (lambda: [])
        self.clock, self.wall, self.sleep = clock, wall, sleep
        self._low_since: dict = {}                    # card index -> when its free memory first went below the reserve (this run of low readings)
        self._wake = asyncio.Event()
        self._gone = False                            # the game's program disappeared with no "closed" notice (a crash)
        self._assume = False                          # MultiProxy started after the game: the program was there at the start
        self._ticks = 0
        self._task: Optional[asyncio.Task] = None
        self.reads = 0                                # how many times memory was read (tests: none while the game is closed or the switch is off)
        self._history: dict = {}                      # model id -> clock times of its guard stops (kept while the game runs: the repeat count and the minimum wait)
        self._room_since: dict = {}                   # model id -> when the free memory first was enough to start it again (this run of readings)
        self.starts: list = []                        # model ids this guard started again, in order (tests, and the log has the same)
        self.services: dict = {}                      # key -> {"name", "needMb", "start", "wanted", "game"}: the voice, speech to text or decision model waiting for room
        self.overload: Optional["OverloadWatch"] = None          # too many models: it stops them all for good instead of this guard's pause (multiproxy.py)
        if not hasattr(local, "guard_repeat"):
            local.guard_repeat = set()                # models stopped REPEAT_STOPS times lately: they no longer start by themselves

    # ---- the game ------------------------------------------------------------------------------------------
    def notify_started(self) -> None:
        """The mod said "started"."""
        self._gone = False
        self._wake.set()

    def game_up(self) -> bool:
        return (bool(self._game_running()) or self._assume) and not self._gone

    def _game_closed(self) -> None:
        self._assume = False
        self._low_since.clear()
        for mid in [m for m in self._room_since if not self.local.guard_stops.get(m, {}).get("noRoom") and m not in self.services]:
            del self._room_since[mid]
        self._history.clear()
        self.local.guard_repeat.clear()
        for mid, stop in list(self.local.guard_stops.items()):
            if stop.get("noRoom"):
                stop["game"] = False                  # never loaded for lack of room: still waiting, game or no game
            else:
                del self.local.guard_stops[mid]       # the note is only for while the game runs: afterwards the model is just stopped

    # ---- before anything loads by itself ----------------------------------------------------------------------
    async def _game_now(self) -> bool:
        if self.game_up():
            return True
        try:
            return (await asyncio.to_thread(self.monitor.skyrim_alive)) is True
        except Exception:
            return False

    def _model_need_mb(self, model_id: str, total_mb: float) -> float:
        return min(self._room_needed_mb(model_id, total_mb), total_mb * BIG_MODEL_SHARE)

    async def hold_if_no_room(self, model_id: str) -> bool:
        """LocalModels.room_gate: True when this model cannot fit in the free graphics memory right now (the game included). It is then marked as waiting, the guard's
        loop starts it when there is room, and nothing is loaded only to be stopped. A card that can't be read (not NVIDIA) holds nothing back."""
        cfg = getattr(self.local, "_cfg", None)
        if cfg is not None and (cfg().get("engine") or {}).get("kind") == "cpu":
            return False
        readings = await asyncio.to_thread(self.monitor.card_memory)
        idx = await self._card_of(model_id, readings) if readings and any(readings) else None
        if idx is None:
            return False
        used, total = readings[idx]
        need = self._model_need_mb(model_id, total)
        if total - used >= need:
            return False
        name = next((m.name for m in self.local.installed() if m.id == model_id), model_id)
        self.local.guard_stops[model_id] = {"at": self.wall().isoformat(timespec="seconds"), "name": name, "noRoom": True, "game": await self._game_now()}
        self.log.info(f"{name} was not loaded: it needs about {int(need)} MB of graphics memory and {int(total - used)} MB is free. It starts when there is room")
        self._wake.set()
        return True

    async def hold_service(self, key: str, name: str, need_mb: float, start: Callable, wanted: Callable[[], bool]) -> bool:
        """The same for the voice, speech to text and the decision model when MultiProxy starts them: True when `need_mb` does not fit; `start()` runs once it does, if
        `wanted()` still says so (not shut down or started by hand meanwhile)."""
        readings = await asyncio.to_thread(self.monitor.card_memory)
        cards = [r for r in readings or [] if r]
        if not cards or need_mb <= 0:
            return False
        used, total = max(cards, key=lambda r: r[1])
        game = await self._game_now()
        need = min(need_mb + (threshold_mb(total) if game else 0), total * BIG_MODEL_SHARE)
        if total - used >= need:
            return False
        self.services[key] = {"name": name, "needMb": need, "start": start, "wanted": wanted, "game": game}
        self.log.info(f"{name} was not loaded: it needs about {int(need)} MB of graphics memory and {int(total - used)} MB is free. It starts when there is room")
        self._wake.set()
        return True

    def waiting_services(self) -> list:
        """[{"key", "line"}] for the Overview: what still waits for room."""
        return [{"key": k, "line": f'{notice(s["name"], no_room=True, game=s["game"])} {WORDS["noRoomWait"]}'} for k, s in self.services.items() if s["wanted"]()]

    def _waiting(self) -> bool:
        return bool(self.services) or any(s.get("noRoom") for s in self.local.guard_stops.values())

    async def _resume_services(self) -> None:
        for key in [k for k, s in self.services.items() if not s["wanted"]()]:
            del self.services[key]
        if not self.services:
            return
        readings = await asyncio.to_thread(self.monitor.card_memory)
        cards = [r for r in readings or [] if r]
        if not cards:
            return
        used, total = max(cards, key=lambda r: r[1])
        now = self.clock()
        for key, s in list(self.services.items()):
            if total - used < s["needMb"]:
                self._room_since.pop(key, None)
                continue
            if now - self._room_since.setdefault(key, now) < RESUME_HOLD_SECONDS:
                continue
            self._room_since.pop(key, None)
            del self.services[key]
            self.log.info(f'Starting {s["name"]}: there is room now')
            asyncio.ensure_future(s["start"]())
            return                                    # one at a time: the next one is judged with this one loaded

    # ---- one look ------------------------------------------------------------------------------------------
    def _running_models(self) -> list:
        return [mid for mid, s in self.local.servers.items() if s.state in ("starting", "running") and s.proc is not None and s.proc.returncode is None]

    async def _card_of(self, model_id: str, readings: list) -> Optional[int]:
        """Which reading is the card this model's engine uses: the one the player chose (counted among the NVIDIA cards, in the driver's own order), else the biggest card."""
        choice = self.local._choice_for(model_id)
        if choice:
            try:
                cards = await asyncio.to_thread(self._cards_fn)
            except Exception:
                cards = []
            nvidia = [c for c in cards if getattr(c, "vendor", "") == "nvidia"]
            idx = next((i for i, c in enumerate(nvidia) if c.id == choice["id"]), None)
            if idx is not None and idx < len(readings) and readings[idx]:
                return idx
        best = [(r[1], i) for i, r in enumerate(readings) if r]
        return max(best)[1] if best else None

    async def tick(self) -> list:
        """One read and its decision -> the ids of the models stopped by it."""
        running = self._running_models()
        if self.local.guard_stops:
            await self._resume(running)
            running = self._running_models()
        if not running:
            self._low_since.clear()
            return []
        self.reads += 1
        readings = await asyncio.to_thread(self.monitor.card_memory)
        if not readings or not any(readings):
            self._low_since.clear()                    # no reading is no news: a gap must not add up to "5 seconds in a row"
            return []
        by_card: dict = {}
        for mid in running:
            idx = await self._card_of(mid, readings)
            if idx is not None:
                by_card.setdefault(idx, []).append(mid)
        now = self.clock()
        for idx in [i for i in self._low_since if i not in by_card]:
            del self._low_since[idx]
        stopped = []
        for idx, mids in by_card.items():
            used, total = readings[idx]
            free = total - used
            if free >= threshold_mb(total):
                self._low_since.pop(idx, None)
                continue
            since = self._low_since.setdefault(idx, now)
            if now - since >= TRIP_SECONDS:
                self._low_since.pop(idx, None)
                stopped += await self._trip(mids, free, total)
        return stopped

    async def _trip(self, model_ids: list, free_mb: float, total_mb: float) -> list:
        if self.overload is not None and self.overload.too_many():          # not the game needing room: models were loaded on top of each other
            await self.overload.trip("the graphics memory is full while more models load")
            return []
        names = {m.id: m.name for m in self.local.installed()}
        done = []
        for mid in model_ids:
            name = names.get(mid, mid)
            try:
                await self.local.stop(mid)
            except Exception:
                self.log.exception(f"Graphics memory guard could not stop {name}")
                continue
            self.local.guard_stops[mid] = {"at": self.wall().isoformat(timespec="seconds"), "name": name}
            self._note_stop(mid)
            done.append(mid)
            skyrim_mb = await self._skyrim_use()
            event = {"time": self.wall().isoformat(timespec="seconds"), "model": name, "modelId": mid, "freeMb": int(free_mb), "totalMb": int(total_mb),
                     "reserveMb": int(threshold_mb(total_mb)), "skyrimMb": skyrim_mb}
            self.log.warning(f"Graphics memory guard stopped {name}: {int(free_mb)} MB remaining out of {int(total_mb)} MB total (Skyrim last measured at {skyrim_mb if skyrim_mb is not None else 'unknown'} MB)")
            try:
                await asyncio.to_thread(append_event, self.events_path, event)
            except OSError:
                self.log.exception("Graphics memory guard could not save its event")
        return done

    # ---- starting again ------------------------------------------------------------------------------------
    def _recent_stops(self, model_id: str) -> int:
        now = self.clock()
        return len([t for t in self._history.get(model_id, []) if now - t <= REPEAT_WINDOW_SECONDS])

    def _note_stop(self, model_id: str) -> None:
        self._history.setdefault(model_id, []).append(self.clock())
        self._room_since.pop(model_id, None)
        if self._recent_stops(model_id) >= REPEAT_STOPS:
            self.local.guard_repeat.add(model_id)

    def _room_needed_mb(self, model_id: str, total_mb: float) -> float:
        inst = next((m for m in self.local.installed() if m.id == model_id), None)
        size_mb = (getattr(inst, "size", 0) or 0) / (1024 * 1024)
        return threshold_mb(total_mb) + size_mb + RESUME_HEADROOM_MB

    async def _resume(self, running: list, no_room_only: bool = False) -> list:
        """The models the guard stopped wait for room, then start again (once per model per RESUME_MIN_SECONDS, and not at all after REPEAT_STOPS stops in REPEAT_WINDOW_SECONDS:
        that model and Skyrim do not fit together, so the player decides). Requests never start a model; only this does, and the player's Start button."""
        now = self.clock()
        for mid in [m for m in self.local.guard_repeat if self._recent_stops(m) < REPEAT_STOPS]:
            self.local.guard_repeat.discard(mid)            # the stops are old enough now: it may start itself again
        waiting = [mid for mid in self.local.guard_stops if mid not in running and mid not in self.local.guard_repeat]
        for mid in [m for m in self._room_since if m not in waiting and m not in self.services]:
            del self._room_since[mid]
        stops = self.local.guard_stops
        if no_room_only:
            waiting = [mid for mid in waiting if stops[mid].get("noRoom")]
        due = [mid for mid in waiting if (stops[mid].get("noRoom") and not self._history.get(mid)) or now - (self._history.get(mid) or [now])[-1] >= RESUME_MIN_SECONDS]
        if not due:
            return []
        self.reads += 1
        readings = await asyncio.to_thread(self.monitor.card_memory)
        started = []
        for mid in due:
            idx = await self._card_of(mid, readings) if readings and any(readings) else None
            if idx is None:
                self._room_since.pop(mid, None)             # no reading is no news
                continue
            used, total = readings[idx]
            need = self._model_need_mb(mid, total) if self.local.guard_stops[mid].get("noRoom") else self._room_needed_mb(mid, total)
            if total - used < need:
                self._room_since.pop(mid, None)
                continue
            since = self._room_since.setdefault(mid, now)
            if now - since < RESUME_HOLD_SECONDS:
                continue
            self._room_since.pop(mid, None)
            try:
                await self.local.start(mid)                 # (this also ends the "stopped to protect Skyrim" note)
            except Exception:
                self.log.exception(f"Graphics memory guard could not start {mid} again")
                continue
            if (self.local.guard_stops.get(mid) or {}).get("noRoom"):                # no room after all: it waits again
                continue
            self.starts.append(mid)
            started.append(mid)
            self.log.info(f"Graphics memory guard started {mid} again: {int(total - used)} MB free out of {int(total)} MB")
        return started

    async def _skyrim_use(self) -> Optional[int]:
        """The game's graphics memory, from a fresh reading when there is one, else the last one seen."""
        try:
            s = await asyncio.wait_for(self.monitor.sample(force=True), timeout=5)
            if s and s.skyrim_mb:
                return int(s.skyrim_mb)
        except Exception:
            pass
        return getattr(self.monitor, "last_skyrim_mb", None)

    # ---- the loop ------------------------------------------------------------------------------------------
    async def step(self) -> None:
        """One turn of the loop (a test drives this directly)."""
        if not self.game_up():
            self._game_closed()
            if not self._waiting():
                return await self._wait_for_game()
            await self._resume(self._running_models(), no_room_only=True)          # (closing the game is what frees the room)
            await self._resume_services()
            return await self.sleep(READ_SECONDS)
        self._ticks += 1
        if self._ticks % PROCESS_CHECK_EVERY == 0:
            alive = await asyncio.to_thread(self.monitor.skyrim_alive)
            if alive is False:
                self._gone = True
                return
        for stop in self.local.guard_stops.values():
            if stop.get("noRoom"):
                stop["game"] = True
        if self._enabled():
            await self.tick()
        else:
            await self._resume(self._running_models(), no_room_only=True)          # (the switch is about stopping a model; one that never loaded still waits for room)
        await self._resume_services()
        await self.sleep(READ_SECONDS)

    async def _wait_for_game(self) -> None:
        await self._wake.wait()
        self._wake.clear()

    async def run(self) -> None:
        try:
            self._assume = (await asyncio.to_thread(self.monitor.skyrim_alive)) is True      # MultiProxy started after the game: one look, then the mod's notices decide
        except Exception:
            self._assume = False
        while True:
            try:
                await self.step()
            except asyncio.CancelledError:
                raise
            except Exception:
                self.log.exception("Graphics memory guard failed")
                await self.sleep(READ_SECONDS)

    def start(self) -> None:
        if self._task and not self._task.done():
            return
        self._task = asyncio.create_task(self.run())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
            self._task = None


class OverloadWatch:
    """Too many local models for this PC (2026-12-09): stop every one of them, load no more by itself, and have the dashboard say so (LocalModels.overload_stop). Runs on
    this PC and on a Courier, with or without Skyrim, whatever the "Protect Skyrim's graphics memory" switch says. It only reads what can be measured:

      * graphics memory (NVIDIA, the driver's figure): nearly full while two or more of our models are on the card and one is loading or has just loaded;
      * system memory (Windows / Linux): nearly none available while one of ours is loading or has just loaded;
      * MultiProxy itself: its event loop has not answered for BUSY_SECONDS while two or more models are up and one is loading. A thread sees this (the loop cannot), ends
        the engines' programs at once and does the bookkeeping when the loop is back.

    `cannot_fit` is the same judgement made before a person's own Start (LocalModels.fit_gate)."""

    def __init__(self, local, card_memory: Callable[[], list], ram: Callable[[], Optional[dict]], log, *, game_running: Callable[[], bool] = lambda: False,
                 changed: Callable[[], None] = lambda: None, kill: Optional[Callable[[int], None]] = None, clock: Callable[[], float] = time.monotonic):
        self.local, self.card_memory, self.ram, self.log = local, card_memory, ram, log
        self.game_running, self.changed, self.clock, self._kill = game_running, changed, clock, kill
        self._since: dict = {}                    # "graphics" / "ram" -> when it first read overloaded (this run of readings)
        self._busy = threading.Event()            # set by the thread after it ended the engines: the loop does the rest
        self._task: Optional[asyncio.Task] = None
        self._thread: Optional[threading.Thread] = None
        self._stop_thread = threading.Event()
        self._beat, self._asked = clock(), False

    # ---- what is loaded ------------------------------------------------------------------------------------
    def _active(self) -> list:
        return [(mid, s) for mid, s in list(self.local.servers.items()) if s.state in ("starting", "running")]

    def _fresh(self, active: list) -> bool:
        now = self.clock()
        return any(s.state == "starting" or now - getattr(s, "loaded_at", 0.0) < RECENT_SECONDS for _, s in active)

    def too_many(self) -> bool:
        """Two or more models up and one of them loading or just loaded: a full card is then the models' doing, not the game asking for room."""
        active = self._active()
        return len(active) >= 2 and self._fresh(active)

    def _held_long_enough(self, key: str, bad: bool, seconds: float) -> bool:
        if not bad:
            self._since.pop(key, None)
            return False
        return self.clock() - self._since.setdefault(key, self.clock()) >= seconds

    # ---- one look ------------------------------------------------------------------------------------------
    def check(self) -> str:
        """What is overloaded right now ("" for nothing). Blocking (reads the driver and the system); run it in a thread."""
        active = self._active()
        if not active or not self._fresh(active):
            self._since.clear()
            return ""
        mem = self.ram() or {}
        total, used = mem.get("total_mb"), mem.get("used_mb")
        low_ram = bool(total) and used is not None and total - used < max(RAM_FLOOR_MB, total * RAM_PERCENT / 100.0)
        if self._held_long_enough("ram", low_ram, RAM_TRIP_SECONDS):
            return f"only {int(total - used)} MB of system memory is left"
        full = False
        if self.too_many():
            limit = None
            for r in [r for r in self.card_memory() or [] if r]:
                card_used, card_total = r
                limit = threshold_mb(card_total) if self.game_running() else OVERLOAD_FREE_MB
                full = full or card_total - card_used < limit
        if self._held_long_enough("graphics", full, TRIP_SECONDS):
            return "the graphics memory is full while more models load"
        return ""

    async def trip(self, why: str) -> list:
        """Stop everything -> the names stopped."""
        self._since.clear()
        if not self._active():
            return []
        self.log.warning(f"Too many local models: {why}. Stopping them all; nothing loads again until you press Start")
        names = await self.local.overload_stop()
        self.changed()
        return names

    # ---- before a person's Start ---------------------------------------------------------------------------
    def _size_mb(self, model_id: str) -> float:
        inst = next((m for m in self.local.installed() if m.id == model_id), None)
        return (getattr(inst, "size", 0) or 0) / (1024 * 1024)

    async def cannot_fit(self, model_id: str) -> bool:
        """True when loading this model now would overload the PC: it does not fit in the free graphics memory (what is still loading counted), or, with no card to use,
        in the free system memory. A figure that cannot be read refuses nothing."""
        size = self._size_mb(model_id)
        mem = await asyncio.to_thread(self.ram) or {}
        spare_ram = mem["total_mb"] - mem["used_mb"] if mem.get("total_mb") and mem.get("used_mb") is not None else None
        cfg = getattr(self.local, "_cfg", None)
        if cfg is not None and (cfg().get("engine") or {}).get("kind") == "cpu":
            return spare_ram is not None and size + RESUME_HEADROOM_MB > spare_ram
        cards = [r for r in await asyncio.to_thread(self.card_memory) or [] if r]
        if not cards:
            return False
        used, total = max(cards, key=lambda r: r[1])
        loading = sum(self._size_mb(mid) + RESUME_HEADROOM_MB for mid, s in self._active() if s.state == "starting" and mid != model_id)
        free = total - used - loading
        need = min(size + RESUME_HEADROOM_MB + (threshold_mb(total) if self.game_running() else 0), total * BIG_MODEL_SHARE)
        return free < need or (spare_ram is not None and size > max(free, 0) + spare_ram)

    # ---- MultiProxy too busy to answer ---------------------------------------------------------------------
    def busy_check(self, silent_seconds: float) -> bool:
        """The thread's judgement: the loop has been silent this long. True = it ended the engines' programs."""
        active = self._active()
        if silent_seconds < BUSY_SECONDS or self._busy.is_set() or len(active) < 2 or not any(s.state == "starting" for _, s in active):
            return False
        self._busy.set()
        self.local.hold_now = True
        for _, s in active:
            proc = s.proc
            s.stopping = True
            if proc is not None and proc.returncode is None and self._kill is not None:
                self._kill(proc.pid)
        self.log.warning(f"MultiProxy has not been able to answer for {int(silent_seconds)} s while local models load: ending their engines")
        return True

    def _watch_loop(self, loop) -> None:
        def answered() -> None:
            self._beat, self._asked = self.clock(), False
        while not self._stop_thread.wait(1.0):
            try:
                if self._asked:
                    self.busy_check(self.clock() - self._beat)
                else:
                    self._beat, self._asked = self.clock(), True
                    loop.call_soon_threadsafe(answered)
            except RuntimeError:                  # the loop is closed
                return
            except Exception:
                self.log.warning("The overload watch could not look at MultiProxy")

    # ---- the loop ------------------------------------------------------------------------------------------
    async def step(self) -> None:
        if self._busy.is_set():
            await self.trip("MultiProxy could not answer while they loaded")
            self._busy.clear()
            return
        why = await asyncio.to_thread(self.check)
        if why:
            await self.trip(why)

    async def run(self) -> None:
        while True:
            try:
                await self.step()
            except asyncio.CancelledError:
                raise
            except Exception:
                self.log.warning("The overload watch failed once; it carries on")
            await asyncio.sleep(READ_SECONDS)

    def start(self) -> None:
        if self._task and not self._task.done():
            return
        self._stop_thread.clear()
        self._thread = threading.Thread(target=self._watch_loop, args=(asyncio.get_running_loop(),), name="overload-watch", daemon=True)
        self._thread.start()
        self._task = asyncio.create_task(self.run())

    async def stop(self) -> None:
        self._stop_thread.set()
        if self._task:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
            self._task = None
