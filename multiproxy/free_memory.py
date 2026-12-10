"""Free memory while you play (experimental, 2026-12-06): the player ticks apps; MultiProxy asks them to close when Skyrim starts and starts them again when it ends.

The plan: docs/plans/2026-12-06-free-memory-while-you-play.md. What this engine holds to:
  * a polite close only (what the window's X does). There is no force close and nothing here can end a process;
  * a save prompt, a hung window or an app that stays in the tray is left alone, never clicked or retried; each app is asked at most once per game;
  * only what MultiProxy closed is started again, only while "Open them again when I quit" is ticked, and a failure to start says nothing on screen;
  * a closed list left over from a run that stopped mid-game is OFFERED (Reopen all), never started on its own;
  * Windows only, and off while MultiProxy itself runs as administrator.

The saved file (`free-memory.json` in the settings folder) is written whole: a temporary file, then a swap.
"""
from __future__ import annotations

import glob
import json
import ntpath
import os
import sys
import threading
import time
from typing import Callable, Iterable, Optional

import free_memory_rules as rules
import one_settings

CLOSE_WAIT_SECONDS = 30.0          # how long an asked app has to go before it reads "Still open"
POLL_SECONDS = 5.0                 # how often the game's process is looked for (only while there is something to do)
FILE_NAME = "free-memory.json"


def _default_system():
    """The real Windows reader, or None elsewhere. Tests replace this so no test can ever read or touch this PC's programs by accident."""
    if sys.platform != "win32":
        return None
    from free_memory_windows import WindowsSystem
    return WindowsSystem()


_system_factory: Callable = _default_system


class FreeMemory:
    def __init__(self, path_fn: Callable[[], str], *, system=None, own_dirs_fn: Callable[[], Iterable[str]] = lambda: (),
                 game_names_fn: Callable[[], Iterable[str]] = lambda: ("SkyrimSE.exe", "SkyrimVR.exe"), log: Callable[[str], None] = lambda m: None,
                 clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] = time.sleep, close_wait: float = CLOSE_WAIT_SECONDS,
                 own_pid: Optional[int] = None):
        self._path_fn, self._own_dirs_fn, self._game_names_fn, self._log = path_fn, own_dirs_fn, game_names_fn, log
        self._clock, self._sleep, self._close_wait = clock, sleep, close_wait
        self._own_pid = own_pid or os.getpid()
        self._system = system
        self._system_tried = system is not None
        self._lock = threading.RLock()          # the saved state and the row states
        self._busy = threading.Lock()           # one close or reopen at a time
        self._state: Optional[dict] = None
        self._mine: set = set()                 # app ids closed by THIS run: only these are started again by themselves
        self._row: dict = {}                    # app id -> {"status": "closing" | "reopening" | "still_open", "why": ...}
        self._known: dict = {}                  # app id -> what the last listing said: the only ids the page may name
        self._playing = False
        self._due = False                       # the game ended and the reopening is not finished: an exit waits for it
        self._game_pids: set = set()            # the game processes the watcher has seen
        self._old_game_pids: set = set()        # still exiting after the mod said "closed": not a new game
        self._abort = threading.Event()         # the game ended while apps were still closing
        self._stop = threading.Event()
        self._watcher: Optional[threading.Thread] = None
        self._descriptions: dict = {}

    # ---- the system and whether this is allowed at all ----------------------------------------------------------------------------------------------------
    @property
    def system(self):
        if not self._system_tried:
            self._system_tried = True
            try:
                self._system = _system_factory()
            except Exception as e:
                self._log(f"Free memory: Windows could not be read ({type(e).__name__})")
                self._system = None
        return self._system

    def unavailable(self) -> Optional[str]:
        """None when it works here, else "windows" (not Windows) or "admin" (MultiProxy runs as administrator)."""
        if self.system is None:
            return "windows"
        try:
            return "admin" if self.system.we_are_elevated() else None
        except Exception:
            return "admin"

    # ---- the saved state ------------------------------------------------------------------------------------------------------------------------------------
    def _load(self) -> dict:
        if self._state is None:
            path = self._path_fn()
            d = self._read(path)
            if one_settings.redirected(path):          # the choices are in the settings file; what was closed is running state, beside it
                running = self._read(self._running_path(path))
                d = {**d, "closed": running.get("closed"), "asked": running.get("asked")}

            def table(name):
                t = d.get(name)
                return {k: v for k, v in t.items() if isinstance(v, dict) and isinstance(v.get("key"), str)} if isinstance(t, dict) else {}

            self._state = {"on": d.get("on") is not False, "reopen": d.get("reopen") is not False, "ticked": table("ticked"), "closed": table("closed"), "hidden": table("hidden"),
                           "asked": [a for a in d.get("asked") or [] if isinstance(a, str)] if isinstance(d.get("asked"), list) else []}
        return self._state

    @staticmethod
    def _read(path: str) -> dict:
        try:
            d = one_settings.load(path)
        except (OSError, ValueError):
            d = {}
        return d if isinstance(d, dict) else {}

    @staticmethod
    def _running_path(path: str) -> str:
        return os.path.join(os.path.dirname(path), one_settings.FREE_MEMORY_RUNNING)

    def _save(self) -> None:
        path = self._path_fn()
        state = self._load()
        try:
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            if one_settings.save(path, {k: state[k] for k in ("on", "reopen", "ticked", "hidden")}):
                path, state = self._running_path(path), {k: state[k] for k in ("closed", "asked")}
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(state, f, indent=2)
            os.replace(tmp, path)
        except OSError as e:
            self._log(f"Free memory: the list could not be saved ({type(e).__name__})")

    # ---- reading --------------------------------------------------------------------------------------------------------------------------------------------
    def _apps(self) -> dict:
        s = self.system
        return rules.group(s.processes(), own_pid=self._own_pid, own_session=s.session(), own_dirs=list(self._own_dirs_fn()),
                           windows_dir=s.windows_dir, game_names=list(self._game_names_fn()))

    def _name(self, app: "rules.App") -> str:
        if app.exe is None or app.exe_name in rules.BROWSERS or app.name != ntpath.splitext(ntpath.basename(app.exe))[0]:
            return app.name
        if app.exe not in self._descriptions:
            d = self.system.description(app.exe)
            self._descriptions[app.exe] = d if d and len(d) <= 40 else app.name
        return self._descriptions[app.exe]

    def view(self, this_page: Optional[str] = None) -> dict:
        """The card's data. `this_page`: the program file of the browser asking ("chrome.exe"), marked so the card can say closing it closes the page."""
        why_not = self.unavailable()
        if why_not:
            return {"supported": False, "why": why_not}
        apps = self._apps()
        gpu = self.system.graphics_mb()
        with self._lock:
            st = self._load()
            changed = False
            for aid, rec in list(st["closed"].items()):          # opened again by the player (or anything else): no longer ours to start
                if aid in apps and apps[aid].closable and aid not in self._row:
                    del st["closed"][aid]
                    self._mine.discard(aid)
                    changed = True
            for aid, row in list(self._row.items()):
                if row["status"] == "still_open" and aid not in apps:
                    del self._row[aid]
            if changed:
                self._save()
            rows = []
            has_window = {w.pid for w in self.system.windows()}
            for aid in sorted(set(apps) | set(st["ticked"]) | set(st["closed"])):
                app, ticked, closed = apps.get(aid), st["ticked"].get(aid), st["closed"].get(aid)
                sys_mb = int(sum(p.system_bytes for p in app.procs) / (1024 * 1024)) if app else None
                gpu_mb = None if app is None or gpu is None else int(sum(gpu.get(p.pid, 0) for p in app.procs))
                big = app is not None and (sys_mb > rules.LIST_OVER_MB or (gpu_mb or 0) > rules.LIST_OVER_MB)
                if aid in st["hidden"] or (app and app.locked == "windows") or not (big or ticked or closed or aid in self._row):          # (hidden by the player; Windows' own parts)
                    continue
                locked = app.locked if app else None
                category = rules.category_of(ticked["exe_name"]) if app is None and ticked else (app.category if app else None)
                if app and not locked and not category and not ticked and not closed:
                    if not has_window.intersection(p.pid for p in app.closable):
                        category = "nowindow"
                name = self._name(app) if app else (ticked or closed).get("name", "")
                row = self._row.get(aid)
                status = row["status"] if row else ("closed" if closed and not (app and app.closable) else "running" if app else "not_running")
                self._known[aid] = {"key": app.key if app else (ticked or closed)["key"], "name": name,
                                    "exe_name": app.exe_name if app else (ticked or closed).get("exe_name", ""), "locked": locked}
                rows.append({"id": aid, "name": name, "ticked": bool(ticked), "canTick": not locked,
                             "group": "locked" if locked else "suggested" if category else "apps",
                             "why": locked or category, "whyText": rules.LOCKED[locked] if locked else rules.SUGGESTED.get(category, ""),
                             "status": status, "stillOpenWhy": row.get("why") if row else None, "systemMb": sys_mb, "graphicsMb": gpu_mb,
                             "thisPage": bool(this_page and app and app.exe_name == this_page)})
            rows.sort(key=lambda r: (-(r["systemMb"] or -1), r["name"].lower()))
            freed = {"systemMb": sum(r.get("systemMb") or 0 for r in st["closed"].values()),
                     "graphicsMb": sum(r.get("graphicsMb") or 0 for r in st["closed"].values())}
            return {"supported": True, "on": st["on"], "reopen": st["reopen"], "playing": self._playing, "overMb": rules.LIST_OVER_MB, "apps": rows,
                    "freed": freed, "canReopen": bool(st["reopen"] and st["closed"]), "memory": self.system.totals(),
                    "hidden": sorted(({"id": a, "name": r.get("name", "")} for a, r in st["hidden"].items()), key=lambda r: r["name"].lower())}

    # ---- the player's choices -------------------------------------------------------------------------------------------------------------------------------
    def set_options(self, on: Optional[bool] = None, reopen: Optional[bool] = None) -> None:
        with self._lock:
            st = self._load()
            if on is not None:
                st["on"] = bool(on)
            if reopen is not None:
                st["reopen"] = bool(reopen)
            self._save()

    def tick(self, aid: str, ticked: bool) -> Optional[str]:
        """None when done, else "unknown" (not an id this list gave out), "locked" or "playing" (ticks are fixed while Skyrim runs)."""
        with self._lock:
            st = self._load()
            if self._playing:
                return "playing"
            if not ticked:
                if st["ticked"].pop(aid, None) is not None:
                    self._row.pop(aid, None)
                    self._save()
                    return None
                return None if aid in self._known else "unknown"
            known = self._known.get(aid)
            if known is None or aid in st["hidden"]:
                return "unknown"
            if known["locked"]:
                return "locked"
            st["ticked"][aid] = {"key": known["key"], "name": known["name"], "exe_name": known["exe_name"]}
            self._save()
            return None

    def hide(self, aid: str, hidden: bool) -> Optional[str]:
        """"Don't show this app" and "Show again". A hidden app is unticked and forgotten: never listed, closed or started again by this feature.
        None when done, else "unknown" (not an id this list gave out)."""
        with self._lock:
            st = self._load()
            if not hidden:
                if st["hidden"].pop(aid, None) is not None:
                    self._save()
                    return None
                return None if aid in self._known else "unknown"
            if aid in st["hidden"]:
                return None
            known = self._known.get(aid)
            if known is None:
                return "unknown"
            st["hidden"][aid] = {"key": known["key"], "name": known["name"], "exe_name": known["exe_name"]}
            st["ticked"].pop(aid, None)
            st["closed"].pop(aid, None)
            st["asked"] = [a for a in st["asked"] if a != aid]
            self._mine.discard(aid)
            self._row.pop(aid, None)
            self._save()
            return None

    # ---- closing --------------------------------------------------------------------------------------------------------------------------------------------
    def close_now(self) -> bool:
        """The Close them now button: ask every ticked app that is open. Works with the switch off. Returns at once; the work is in the background."""
        if self.unavailable():
            return False
        apps = self._apps()
        with self._lock:
            for aid in self._load()["ticked"]:
                if aid in apps and apps[aid].closable:
                    self._row[aid] = {"status": "closing"}
        self._background(lambda: self.close_ticked(automatic=False), "free-memory-close")
        return True

    def close_ticked(self, automatic: bool) -> None:
        if self.unavailable():
            return
        with self._busy:
            self._abort.clear()
            if automatic and not self._playing:
                return
            apps = self._apps()
            windows = self.system.windows()
            gpu = self.system.graphics_mb() or {}
            waiting: dict = {}
            for aid in list(self._load()["ticked"]):
                app = apps.get(aid)
                with self._lock:
                    st = self._load()
                    if app is None or not app.closable or aid in st["hidden"] or aid not in st["ticked"]:
                        if self._row.get(aid, {}).get("status") == "closing":
                            del self._row[aid]
                        continue
                    if automatic and aid in st["asked"]:
                        continue
                    if self._playing and aid not in st["asked"]:
                        st["asked"].append(aid)
                    pids = {p.pid for p in app.closable}
                    mine = [w for w in windows if w.pid in pids]
                    why = ("tray" if not mine else
                           "windows" if app.browser and len(mine) > 1 else          # (closing a browser's windows one by one can lose tabs)
                           "blocked" if any(w.hung or not w.enabled for w in mine) else None)
                    if why:
                        self._row[aid] = {"status": "still_open", "why": why}
                        self._log(f"Free memory: left {app.name} open ({why})")
                        self._save()
                        continue
                    exe = app.exe if app.exe else None
                    store = next((s for s in (self.system.store_app_id(p.pid) for p in app.closable if p.path == app.exe) if s), None)
                    st["closed"][aid] = {"key": app.key, "name": self._name(app), "exe": exe, "exe_name": app.exe_name, "store": store, "state": "closing",
                                         "systemMb": int(sum(p.system_bytes for p in app.procs) / (1024 * 1024)),
                                         "graphicsMb": int(sum(gpu.get(p.pid, 0) for p in app.procs))}
                    self._row[aid] = {"status": "closing"}
                    self._save()          # saved BEFORE asking: a stop right now still knows what to offer back
                for w in mine:
                    self.system.ask_close(w)
                waiting[aid] = {(p.pid, p.started) for p in app.closable}
            self._wait_for(waiting)

    def _wait_for(self, waiting: dict) -> None:
        deadline = self._clock() + self._close_wait
        while waiting:
            apps = self._apps()
            alive = {(p.pid, p.started) for a in apps.values() for p in a.procs}
            for aid in list(waiting):
                if not (waiting[aid] & alive) and not (aid in apps and apps[aid].closable):
                    del waiting[aid]
                    with self._lock:
                        rec = self._load()["closed"].get(aid)
                        if rec:
                            rec["state"] = "closed"
                            self._mine.add(aid)
                            self._log(f"Free memory: closed {rec.get('name')}")
                        self._row.pop(aid, None)
                        self._save()
            if not waiting or self._clock() >= deadline or self._abort.is_set() or self._stop.is_set():
                break
            self._sleep(0.5)
        with self._lock:
            for aid in waiting:          # still there: not closed by us, so never started by us
                rec = self._load()["closed"].pop(aid, None)
                if aid in self._load()["hidden"]:
                    continue
                self._row[aid] = {"status": "still_open", "why": "tray"}
                self._log(f"Free memory: {rec.get('name') if rec else 'an app'} stayed open")
            if waiting:
                self._save()

    # ---- starting again -------------------------------------------------------------------------------------------------------------------------------------
    def reopen(self, only_mine: bool = False) -> None:
        """Start again what was closed, when the option is on. `only_mine`: by itself (the game ended); without it: the player pressed Reopen all."""
        if self.unavailable():
            return
        with self._busy:
            with self._lock:
                st = self._load()
                wanted = [a for a in st["closed"] if not only_mine or a in self._mine]
                if not st["reopen"]:
                    if only_mine:          # the game is over and nothing is to be reopened: the closed list is done with
                        for aid in wanted:
                            del st["closed"][aid]
                        self._mine.clear()
                        self._save()
                    return
            if not wanted:
                return
            apps = self._apps()
            for aid in wanted:
                with self._lock:
                    rec = self._load()["closed"].pop(aid, None)
                    self._mine.discard(aid)
                    self._save()          # forgotten first: one try, whatever happens
                    if rec is None or (aid in apps and apps[aid].closable):          # (already open again)
                        continue
                    self._row[aid] = {"status": "reopening"}
                try:
                    self._start(rec)
                    self._log(f"Free memory: reopened {rec.get('name')}")
                except Exception as e:
                    self._log(f"Free memory: {rec.get('name')} did not open again ({type(e).__name__})")
                finally:
                    with self._lock:
                        self._row.pop(aid, None)

    def _start(self, rec: dict) -> None:
        if rec.get("store"):
            self.system.start_store_app(rec["store"])
            return
        exe = current_exe(rec.get("exe"))
        if exe is None:
            raise FileNotFoundError("the program file is gone")
        self.system.start(exe, rules.reopen_args(ntpath.basename(exe)))

    # ---- the game -------------------------------------------------------------------------------------------------------------------------------------------
    def _background(self, fn: Callable[[], None], name: str) -> None:
        def run():
            try:
                fn()
            except Exception as e:
                self._log(f"Free memory: {name} failed ({type(e).__name__}: {e})")
        threading.Thread(target=run, daemon=True, name=name).start()

    def game_started(self) -> None:
        """From the Skyrim mod's "started" or from seeing the game's process, whichever comes first."""
        with self._lock:
            if self._playing:
                return
            self._playing = True
            st = self._load()
            wanted = st["on"] and bool(st["ticked"])
        if wanted:
            self._background(lambda: self.close_ticked(automatic=True), "free-memory-close")

    def game_ended(self, wait: bool = False) -> None:
        """From the mod's "closed" or the game's process going. `wait`: do the reopening before returning (MultiProxy is about to exit)."""
        with self._lock:
            was = self._playing
            self._playing = False
            self._old_game_pids |= self._game_pids
            self._game_pids = set()
            st = self._load()
            if st["asked"]:
                st["asked"] = []
                self._save()
            self._row = {a: r for a, r in self._row.items() if r["status"] != "still_open"}
            nothing = not st["closed"]
        if nothing and not was:
            return
        self._due = True
        self._abort.set()
        if wait:
            self._finish()
        else:
            self._background(self._finish, "free-memory-reopen")

    def _finish(self) -> None:
        self.reopen(only_mine=True)          # (waits its turn; whoever comes second finds nothing left)
        self._due = False

    def mod_said_started(self) -> None:
        self.game_started()

    def mod_said_closed(self) -> None:
        s = self.system
        if s is not None and (self._playing or self._mine):
            try:
                self._game_pids |= self._running_game()
            except Exception:
                pass
        self.game_ended()

    def _running_game(self) -> set:
        """The process numbers of the game (not its loaders)."""
        wanted = {n.lower() for n in self._game_names_fn()}
        return {pid for name, pid in self.system.names() if name.lower() in wanted}

    def look(self) -> None:
        """One look for the game's process (the watcher's step). Nothing is read while there is nothing to do."""
        with self._lock:
            st = self._load()
            if not (self._playing or self._mine or (st["on"] and st["ticked"])):
                return
        if self.unavailable():
            return
        running = self._running_game()
        self._old_game_pids &= running
        running -= self._old_game_pids
        if running:
            self._game_pids = running
            self.game_started()
        elif self._game_pids:          # only a game the watcher saw itself can be seen to end (a differently named one is the mod's to report)
            self.game_ended()

    def before_exit(self) -> None:
        """MultiProxy is about to exit. If the game has ended, finish starting things again first; if it is still running, leave the list for next time."""
        try:
            if self._state is None or self.system is None:          # nothing was ever looked at: nothing to finish
                return
            if self._playing and self._game_pids and not self._game_pids & self._running_game():
                self.game_ended(wait=True)
            elif self._due:
                self._finish()
        except Exception as e:
            self._log(f"Free memory: closing down ({type(e).__name__})")

    def start(self) -> None:
        """Begin watching for the game (the server's start). A closed list from an earlier run stays, to be offered."""
        if self.system is None or (self._watcher and self._watcher.is_alive()):
            return
        self._stop.clear()

        def run():
            first = True
            while not self._stop.is_set():
                try:
                    if first:
                        first = False
                        with self._lock:
                            st = self._load()
                            if st["asked"] and not self._running_game():
                                st["asked"] = []
                                self._save()
                    self.look()
                except Exception as e:
                    self._log(f"Free memory: the game could not be looked for ({type(e).__name__})")
                self._stop.wait(POLL_SECONDS)

        self._watcher = threading.Thread(target=run, daemon=True, name="free-memory-watch")
        self._watcher.start()

    def stop(self) -> None:
        self._stop.set()


def current_exe(path: Optional[str]) -> Optional[str]:
    """The program file to start: the saved one, or after an update the newest version folder's copy (Discord and other apps that install side by side)."""
    if not path or not os.path.isabs(path) or not path.lower().endswith(".exe"):
        return None
    if os.path.isfile(path):
        return path
    folder, name = os.path.split(path)
    parent, version = os.path.split(folder)
    if not version.lower().startswith("app-"):
        return None
    found = glob.glob(os.path.join(glob.escape(parent), "app-*", glob.escape(name)))

    def number(p):
        return [int(x) if x.isdigit() else 0 for x in os.path.basename(os.path.dirname(p))[4:].split(".")]

    return max(found, key=number) if found else None
