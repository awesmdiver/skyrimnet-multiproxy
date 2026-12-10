"""The local channel between the Skyrim mod (an SKSE plugin) and MultiProxy (2026-10-02). This device only.

The mod never kills processes and never starts a server itself. It reads a small pointer file the tray app writes, and talks to the running MultiProxy:

  POINTER FILE   %APPDATA%\\SkyrimNet MultiProxy\\install-info.json   (Linux: ~/.config/skyrimnet-multiproxy/install-info.json)
                 {"version": 1, "port": 8000, "token": "<random>", "tray": {"command": ["<pythonw.exe>", "<...>\\multiproxy_tray.py"],
                  "workingDirectory": "<program folder>", "fromSkyrimArg": "--from-skyrim"}, "programFolder": "...", "settingsFolder": "...",
                  "updated": "<ISO time>"}
  Every request carries   Authorization: Bearer <token>   and must come from this device (anything else is refused).

  GET  /local/ping                  -> 200 {"ok": true, "version": "<MultiProxy version>", "port": 8000}   (is MultiProxy up? 401 wrong token, 404 channel off)
  POST /local/skyrim/started        {"folder": "<Skyrim's folder>", "modVersion": "<the mod's version>", "pid": <Skyrim's process number>}    -> 200 {"ok": true}
                                    (`pid`, also accepted as `processId`, is what the tray app watches so it notices Skyrim ending hard, without the mod's "closed"; optional)
  POST /local/skyrim/closed         {}                                                                      -> 200 {"ok": true}
  POST /local/skyrim/spoke          {"speaker": "Gisli", "words": "<the line as SkyrimNet announced it>", "kind": "<SkyrimNet's event type>", "narration": false}
                                    -> 200 {"ok": true}   (who is talking, from SkyrimNet's public dialogue events; 400 when speaker or words is missing or empty;
                                    more than SPOKE_PER_SECOND a second: the rest are dropped quietly, one log line a minute at most; see skyrimnet_speakers.heard)
  POST /local/skyrim/session        {"saveId": "<SkyrimNet's save unique id>", "vr": false}   -> 200 {"ok": true}   (after a save loads or a new game starts; 400 without a saveId)
  POST /local/skyrim/place          {"location": "Whiterun, The Bannered Mare"}               -> 200 {"ok": true}   (the player's place changed; "" = no named place; 400 when not text)
  POST /local/skyrim/companions     {"actors": [{"name": "Lydia", "uuid": "...", "score": 12.5}]} -> 200 {"ok": true}   (the player's most engaged actors, at most 10 kept;
                                    400 when actors is not a list)
  POST /local/skyrim/followers      {"actors": [{"name": "Lydia", "uuid": "...", "kind": "companion"}], "source": "severactions"} -> 200 {"ok": true}   (the player's
                                    REAL followers now, the whole list, empty = none; today from SeverActions; "kind": "companion" (its roster) or "following"
                                    (following you without being a companion), missing = "companion" (an older mod); 400 when actors is not a list)
                                    These go to playthroughs.Playthroughs; one log line the first time each kind arrives after a
                                    start, one when the playthrough changes; never a name or a place in the log.
  POST /local/skyrim/activity       {"session": "<hex, one per run of the game>", "seq": 12, "typing": false, "mic": true, "combat": false}   -> 200 {"ok": true}
                                    The whole state from the optional second plugin (skyrim-activity/; game_activity.py), on connect, on every change and repeated while
                                    anything is on. JSON only (415), 413 over ACTIVITY_MAX_BYTES, 400 for anything else; more than STATE_PER_SECOND a second: 429, and the
                                    plugin sends the latest again. A `seq` not above the last one is ignored. No words, names or key presses.
                                    In a TEST BUILD it also takes the timing probe's signal, {"kind": "combat", "on": true, "name", "who", "id", "n", "age"}
                                    (timing_notes.py keeps only those fields; more than ACTIVITY_PER_SECOND a second are dropped quietly).
  (the tray app also uses  GET /local/tray-status  -> what the dot, the menu and the quit-with-Skyrim rule need, and
   POST /local/shutdown  -> a clean stop: the server stops its local AI engines, then exits)

What the mod does at game start: read the pointer file (not there: stay quiet, one line in the mod's own log); ping; if nothing answers, start
`tray.command` + `fromSkyrimArg` OUTSIDE Mod Organizer 2's job (CREATE_BREAKAWAY_FROM_JOB; if the job forbids it, ask the shell or a scheduled task
to start it) and ping until it answers (allow up to 60 s: the server loads models and checks its AIs); then POST "started". At game exit it POSTs
"closed" and does nothing else: whether MultiProxy quits is the tray app's decision ("Start and stop with Skyrim" on, and the tray app was started
by the mod rather than by the player).

The pointer file only exists once the tray app has run on this device, and the token is only ever in that file: a plain run of `multiproxy.py` in a
terminal (a developer, the current release) has no pointer file, so this whole channel answers 404 and nothing changes for it.
"""
import hmac
import inspect
import json
import os
import secrets
import time
from collections import deque
from pathlib import Path
from typing import Callable, Optional

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

import game_activity
import timing_notes

POINTER_VERSION = 1
FROM_SKYRIM_ARG = "--from-skyrim"
SPOKE_PER_SECOND = 20                 # more "spoke" messages than this in one second: the rest are dropped
SPOKE_DROP_LOG_SECONDS = 60.0         # ... with one log line this often at most
ACTIVITY_PER_SECOND = 50              # more probe signals than this in one second: the rest are dropped
ACTIVITY_MAX_BYTES = 2048             # one signal is small; a larger body is refused
STATE_PER_SECOND = 10                 # the plugin sends at most 4 a second; more than this in one second are refused
SPOKE_FIRST_LINE = "The Skyrim mod is telling MultiProxy who is talking"
SESSION_FIRST_LINE = "The Skyrim mod is telling MultiProxy which playthrough is loaded"
PLACE_FIRST_LINE = "The Skyrim mod is telling MultiProxy where you are"
COMPANIONS_FIRST_LINE = "The Skyrim mod is telling MultiProxy who you spend time with"
FOLLOWERS_FIRST_LINE = "The Skyrim mod is telling MultiProxy who your companions are"
PLAYTHROUGH_CHANGED_LINE = "A different playthrough is loaded"


def info_path() -> Path:
    """Where the pointer file lives. `MULTIPROXY_INSTALL_INFO` overrides it (tests, and anyone who needs it elsewhere)."""
    env = os.environ.get("MULTIPROXY_INSTALL_INFO")
    if env:
        return Path(env)
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
        return base / "SkyrimNet MultiProxy" / "install-info.json"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "skyrimnet-multiproxy" / "install-info.json"


def read_info(path: Optional[Path] = None) -> dict:
    try:
        with open(path or info_path(), "r", encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def write_info(*, port: int, command: list, program_folder: str, settings_folder: str, path: Optional[Path] = None) -> dict:
    """(Re)write the pointer file. The token is made once and kept, so the mod's copy of it never goes stale."""
    p = path or info_path()
    old = read_info(p)
    info = {"version": POINTER_VERSION, "port": int(port), "token": old.get("token") or secrets.token_urlsafe(24),
            "tray": {"command": command, "workingDirectory": program_folder, "fromSkyrimArg": FROM_SKYRIM_ARG},
            "programFolder": program_folder, "settingsFolder": settings_folder, "updated": time.strftime("%Y-%m-%dT%H:%M:%S")}
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    # The token in this file lets whoever holds it stop the server and say "Skyrim closed": the person's own account only (a no-op on Windows, whose
    # profile folder is already private).
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(info, f, indent=2)
    os.replace(tmp, p)
    if os.name != "nt":
        for target, mode in ((p, 0o600),) + (((p.parent, 0o700),) if p.parent.name == "skyrimnet-multiproxy" else ()):
            try:
                os.chmod(target, mode)
            except OSError:
                pass
    return info


class SkyrimState:
    """What the mod has told us. `closed_seq` goes up on every "closed", so the tray app can tell a new one from one it already acted on."""

    def __init__(self):
        self.running = False
        self.folder = ""
        self.mod_version = ""
        self.started_seq = 0
        self.closed_seq = 0
        self.pid: Optional[int] = None                  # Skyrim's process number from the last "started" (None: the mod did not send one)

    def to_json(self) -> dict:
        return {"running": self.running, "folder": self.folder, "modVersion": self.mod_version, "startedSeq": self.started_seq, "closedSeq": self.closed_seq, "pid": self.pid}


def build_router(state: SkyrimState, version_fn: Callable[[], str], port_fn: Callable[[], int], on_started: Callable[[str, str], None],
                 status_fn: Callable[[], dict], on_shutdown: Callable[[], None] = lambda: None,
                 log: Callable[[str], None] = lambda m: None,
                 on_spoke: Callable[[str, str, bool], None] = lambda speaker, words, narration: None,
                 clock: Callable[[], float] = time.monotonic, playthroughs=None,
                 on_spoke_kind: Optional[Callable[[str, str, bool, str], None]] = None,
                 on_session: Optional[Callable[[], None]] = None,
                 on_closed: Optional[Callable[[], None]] = None,
                 notes=None, activity=None) -> APIRouter:
    """`playthroughs`: a playthroughs.Playthroughs for /session, /place and /companions (None: those three answer {"ok": true} and keep nothing).
    `on_spoke_kind`: also told of each accepted "spoke", with SkyrimNet's event type (the Characters page: characters.CharacterCounts.spoke).
    `notes`: timing_notes.TimingNotes in a test build, else None. With it, the mod's reports are noted and the timing probe's signals are taken.
    `activity`: game_activity.GameActivity, told the game's state. POST /local/skyrim/activity exists when either is given."""
    r = APIRouter()
    spoke = {"first": True, "window": deque(), "dropped_log": None}
    first_seen: set = set()                 # which of session / place / companions have arrived since this start (one log line each)

    def refuse(request: Request) -> Optional[JSONResponse]:
        host = request.client.host if request.client else ""
        if host not in ("127.0.0.1", "::1", "localhost", "testclient"):
            return JSONResponse({"detail": "This device only."}, status_code=403)
        token = read_info().get("token")
        if not token:
            return JSONResponse({"detail": "Not enabled."}, status_code=404)
        given = request.headers.get("authorization", "")
        given = given[7:] if given.lower().startswith("bearer ") else request.headers.get("x-multiproxy-token", "")
        if not hmac.compare_digest(str(given), str(token)):
            return JSONResponse({"detail": "Wrong token."}, status_code=401)
        if notes is not None:
            path = request.url.path
            if path.startswith("/local/skyrim/") and path not in ("/local/skyrim/activity", "/local/skyrim/spoke"):          # (those two note themselves, with more)
                notes.mod(path.rsplit("/", 1)[-1])
        return None

    @r.get("/local/ping")
    async def ping(request: Request):
        return refuse(request) or {"ok": True, "version": version_fn(), "port": port_fn()}

    @r.post("/local/skyrim/started")
    async def started(request: Request):
        bad = refuse(request)
        if bad:
            return bad
        try:
            body = await request.json()
        except Exception:
            body = {}
        folder = str((body or {}).get("folder") or "")[:600]
        mod_version = str((body or {}).get("modVersion") or "")[:40]
        raw_pid = (body or {}).get("pid", (body or {}).get("processId"))
        state.pid = raw_pid if isinstance(raw_pid, int) and not isinstance(raw_pid, bool) and 0 < raw_pid < 2 ** 31 else None
        state.running, state.folder, state.mod_version = True, folder, mod_version
        state.started_seq += 1
        log(f"Skyrim started{' (' + folder + ')' if folder else ''}")
        on_started(folder, mod_version)
        return {"ok": True}

    @r.post("/local/skyrim/closed")
    async def closed(request: Request):
        bad = refuse(request)
        if bad:
            return bad
        state.running = False
        state.closed_seq += 1
        log("Skyrim closed")
        if on_closed is not None:
            try:
                on_closed()
            except Exception:
                pass
        return {"ok": True}

    @r.post("/local/skyrim/spoke")
    async def spoke_line(request: Request):
        """Who just spoke, from SkyrimNet's own dialogue events (the Skyrim mod passes them on). Only the name is kept with the voice line; the words are matched in memory
        and never saved or logged."""
        bad = refuse(request)
        if bad:
            return bad
        try:
            body = await request.json()
        except Exception:
            body = None
        body = body if isinstance(body, dict) else {}
        speaker, words = body.get("speaker"), body.get("words")
        if not isinstance(speaker, str) or not speaker.strip() or not isinstance(words, str) or not words.strip():
            return JSONResponse({"detail": "speaker and words are needed."}, status_code=400)
        now = clock()
        window = spoke["window"]
        while window and window[0] <= now - 1.0:
            window.popleft()
        if len(window) >= SPOKE_PER_SECOND:
            if spoke["dropped_log"] is None or now - spoke["dropped_log"] >= SPOKE_DROP_LOG_SECONDS:
                spoke["dropped_log"] = now
                log(f"The Skyrim mod sent more than {SPOKE_PER_SECOND} 'who is talking' messages in a second; the extra ones were dropped")
            return {"ok": True}
        window.append(now)
        if spoke["first"]:
            spoke["first"] = False
            log(SPOKE_FIRST_LINE)
        narration = body.get("narration") is True or body.get("kind") == "direct_narration"
        kind = str(body.get("kind") or "")[:60]
        if notes is not None:
            notes.mod("spoke", kind, speaker.strip()[:64])          # (the name and SkyrimNet's event type, never the words)
        for fn, args in ((on_spoke, (speaker.strip()[:200], words[:4000], narration)), (on_spoke_kind, (speaker.strip()[:200], words[:4000], narration, kind))):
            if fn is None:
                continue
            try:
                fn(*args)
            except Exception:
                pass
        return {"ok": True}

    async def body_of(request: Request) -> dict:
        try:
            body = await request.json()
        except Exception:
            body = None
        return body if isinstance(body, dict) else {}

    def first(kind: str, line: str) -> None:
        if kind not in first_seen:
            first_seen.add(kind)
            log(line)

    @r.post("/local/skyrim/session")
    async def session(request: Request):
        """Which playthrough is loaded (SkyrimNet's save unique id), after a load or a new game."""
        bad = refuse(request)
        if bad:
            return bad
        body = await body_of(request)
        save_id, vr = body.get("saveId"), body.get("vr", False)
        if not isinstance(save_id, str) or not save_id.strip() or not isinstance(vr, bool):
            return JSONResponse({"detail": "saveId is needed (and vr, when sent, is true or false)."}, status_code=400)
        first("session", SESSION_FIRST_LINE)
        if on_session is not None:
            try:
                on_session()          # (a game was loaded: e.g. read SkyrimNet's character models again)
            except Exception:
                pass
        if playthroughs is not None:
            try:
                if playthroughs.set_session(save_id.strip(), vr):
                    log(PLAYTHROUGH_CHANGED_LINE)
            except Exception:
                pass
        return {"ok": True}

    @r.post("/local/skyrim/place")
    async def place(request: Request):
        """Where the player is now (sent when it changes). Kept in memory only and stamped on each voice line."""
        bad = refuse(request)
        if bad:
            return bad
        location = (await body_of(request)).get("location")
        if not isinstance(location, str):
            return JSONResponse({"detail": "location is needed."}, status_code=400)
        first("place", PLACE_FIRST_LINE)
        if playthroughs is not None:
            try:
                playthroughs.set_place(location)
            except Exception:
                pass
        return {"ok": True}

    @r.post("/local/skyrim/companions")
    async def companions(request: Request):
        """The player's most engaged actors (every 2 minutes and after a load). The latest list is kept per playthrough."""
        bad = refuse(request)
        if bad:
            return bad
        actors = (await body_of(request)).get("actors")
        if not isinstance(actors, list) or any(not isinstance(a, dict) for a in actors):
            return JSONResponse({"detail": "actors is needed: a list of {name, uuid, score}."}, status_code=400)
        first("companions", COMPANIONS_FIRST_LINE)
        if playthroughs is not None:
            try:
                playthroughs.set_companions(actors)
            except Exception:
                pass
        return {"ok": True}

    @r.post("/local/skyrim/followers")
    async def followers(request: Request):
        """The player's real followers right now (the whole list; empty = none), on the same 2-minute timer. Today only when SeverActions is installed."""
        bad = refuse(request)
        if bad:
            return bad
        body = await body_of(request)
        actors = body.get("actors")
        if not isinstance(actors, list) or any(not isinstance(a, dict) for a in actors):
            return JSONResponse({"detail": "actors is needed: a list of {name, uuid}."}, status_code=400)
        first("followers", FOLLOWERS_FIRST_LINE)
        if playthroughs is not None:
            try:
                playthroughs.set_followers(actors, body.get("source") if isinstance(body.get("source"), str) else "")
            except Exception:
                pass
        return {"ok": True}

    if notes is not None or activity is not None:
        probe_window: deque = deque()
        state_window: deque = deque()

        def room(window: deque, most: int) -> bool:
            now = clock()
            while window and window[0] <= now - 1.0:
                window.popleft()
            if len(window) >= most:
                return False
            window.append(now)
            return True

        @r.post("/local/skyrim/activity")
        async def activity_route(request: Request):
            """What the game is doing now (or, in a test build, one of the timing probe's signals)."""
            bad = refuse(request)
            if bad:
                return bad
            if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
                return JSONResponse({"detail": "JSON only."}, status_code=415)
            raw = b""
            async for chunk in request.stream():
                raw += chunk
                if len(raw) > ACTIVITY_MAX_BYTES:
                    return JSONResponse({"detail": "Too big."}, status_code=413)
            try:
                body = json.loads(raw)
            except (ValueError, RecursionError):
                body = None
            state = game_activity.clean_state(body) if activity is not None else None
            if state is not None:
                if not room(state_window, STATE_PER_SECOND):
                    return JSONResponse({"detail": "Too many."}, status_code=429)
                activity.apply(state)
                return {"ok": True}
            signal = timing_notes.clean_signal(body) if notes is not None else None
            if signal is None:
                return JSONResponse({"detail": "Not an activity message."}, status_code=400)
            if room(probe_window, ACTIVITY_PER_SECOND):
                notes.probe(signal)
            return {"ok": True}

    @r.post("/local/shutdown")
    async def shutdown(request: Request):
        bad = refuse(request)
        if bad:
            return bad
        log("Shutdown asked for by the tray app")
        on_shutdown()
        return {"ok": True}

    @r.get("/local/tray-status")
    async def tray_status(request: Request):
        bad = refuse(request)
        if bad:
            return bad
        res = status_fn()
        if inspect.isawaitable(res):
            res = await res
        return {**res, "skyrim": state.to_json()}

    return r
