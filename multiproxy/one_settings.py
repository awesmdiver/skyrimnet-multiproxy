"""One settings file (director, 2026-12-07): the one safe writer of config.json, and the one-time move of the other settings files into it.

THE WRITER. The server, the tray app and the installer's helper all write config.json, and so do background threads. Every write goes through here:
  * one lock for all of them (a thread lock, and a lock on `config.json.lock` between programs), and an all-or-nothing swap (readable_json.write_private);
  * a whole-file save of what `loaded()` gave out only applies what the caller CHANGED to the file as it is now, so it never undoes somebody else's change;
  * the moved settings (`OWNED`) are only ever written one section at a time (`update`, `save`), so a whole-file save can't take them back or drop them;
  * a config.json that is there but is not readable JSON is never written over without a copy of it first (`backups/config.damaged-<time>.json`).

THE MOVE (`move`, at every start, before anything reads a setting). Each file in `SOURCES` is read once and put under its own key; `settings_moved` in config.json names the
ones dealt with, so none is read again. config.json is copied into `backups/before-one-settings-file-<time>/` first. The old files are never changed or removed. A damaged
one is skipped and logged; one that can't be opened right now is left for the next start. A value already in config.json wins.

THE STORES keep naming their old file's path. Once `move` has taken a file, `load` and `save` of that path go to config.json instead; until then (and in tests, which never
call `move`) they use the file as before.

Not part of the Courier.
"""
import configparser
import contextlib
import json
import locale
import os
import shutil
import threading
import time
from pathlib import Path
from typing import Callable, Optional

import poll_cache
import readable_json
import settings_backup

CONFIG_NAME = "config.json"
MARKER = "settings_moved"                                   # in config.json: the old files that have been dealt with
INI = "multiproxy.ini"
FREE_MEMORY = "free-memory.json"
FREE_MEMORY_RUNNING = "free-memory-closed.json"             # what Free memory closed this session: running state, so it stays out of the settings file
AUTOMATIC = "npc-voices/automatic-voices.json"
TESTER = "tester.json"
SOURCES = {                                                 # old file (inside the settings folder) -> its key in config.json
    INI: "program_options",
    "task-presets.json": "task_presets",
    "routing-presets.json": "routing_presets",
    FREE_MEMORY: "free_memory",
    "new-tasks.json": "new_tasks",
    "npc-voices/npc-voices-card.json": "npc_voices_card",
    AUTOMATIC: "automatic_voices",
    "benchmarks/setup.json": "benchmarks_setup",
    "benchmarks/remote-instance.json": "benchmarks_instance",
    TESTER: "tester",
}
OWNED = frozenset(SOURCES.values()) | {MARKER}              # written one section at a time, never by a whole-file save
BOOL_OPTIONS = ("AutoCloseWithSkyrim", "EnableLogging", "OpenBrowserOnStart", "CapturePrompts", "EnableSpeedTracking", "FixNpcTags", "FixBrokenReplies",
                "FixHiggsVoiceTags", "LogFullReplies", "ReplaceFancyDashes", "DropStrayLetters")
_BOOLS = {n.lower() for n in BOOL_OPTIONS}
BACKUP_PREFIX = "before-one-settings-file"
DONE_NOTE = "moved.txt"                                     # inside a move's backup folder once the move was saved
LOCK_SECONDS = 15.0

_thread_lock = threading.RLock()
_depth = 0
_reader = poll_cache.ConfigReader()
_redirect: dict = {}                                        # normalised old path -> (config.json path, key)


# ---- the lock ----

def _lock_file(handle) -> None:
    deadline = time.monotonic() + LOCK_SECONDS
    while True:
        try:
            if os.name == "nt":
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except OSError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.02)


def _unlock_file(handle) -> None:
    try:
        if os.name == "nt":
            import msvcrt
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
    except OSError:
        pass


@contextlib.contextmanager
def locked(config_path):
    """Nobody else (thread or program) writes config.json while this is open. May be nested in one thread."""
    global _depth
    with _thread_lock:
        if _depth:
            yield
            return
        Path(config_path).parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(config_path) + ".lock", os.O_RDWR | os.O_CREAT, 0o600)
        with os.fdopen(fd, "r+b") as handle:
            _lock_file(handle)
            _depth = 1
            try:
                yield
            finally:
                _depth = 0
                _unlock_file(handle)


# ---- reading ----

def read(config_path) -> tuple:
    """(settings, text) now on disk. No file: ({}, "{}"). Not a JSON object: (None, text or ""). A file that can't be opened raises OSError."""
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            text = f.read()
    except FileNotFoundError:
        return {}, "{}"
    except UnicodeDecodeError:
        return None, ""
    try:
        data = json.loads(text)
    except ValueError:
        return None, text
    return (data, text) if isinstance(data, dict) else (None, text)


class Loaded(dict):
    """The settings as read, remembering the text they came from: `save_whole` then applies only what was changed since."""
    base_text = "{}"


def loaded(reader: "poll_cache.ConfigReader", config_path) -> dict:
    """What the server's `_load_config` gives out: the settings, or {} when the file is missing or isn't valid JSON."""
    try:
        text = reader.text(config_path)
    except FileNotFoundError:
        return Loaded()
    try:
        data = json.loads(text)
    except ValueError:
        return {}
    if not isinstance(data, dict):
        return data
    out = Loaded(data)
    out.base_text = text
    return out


# ---- writing ----

def _moved_before(sett: Path) -> bool:
    try:
        return any(sett.joinpath("backups").glob(f"{BACKUP_PREFIX}-*/{DONE_NOTE}"))
    except OSError:
        return False


def _set_aside(config_path: Path, log: Callable[[str], None]) -> None:
    """Keep a copy of a damaged settings file before anything replaces it (OSError, so no write, when the copy can't be made)."""
    folder = config_path.parent / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    body = config_path.read_bytes()
    if any(p.read_bytes() == body for p in folder.glob("config.damaged-*.json")):
        return
    stamp = time.strftime("%Y-%m-%d_%H%M%S")
    for i in range(1, 100):
        dest = folder / (f"config.damaged-{stamp}" + ("" if i == 1 else f"-{i}") + ".json")
        if not dest.exists():
            break
    shutil.copy2(config_path, dest)
    log(f"The settings file {config_path.name} couldn't be read. A copy of it was kept as backups/{dest.name} before it was written again.")


def _write(config_path: Path, data: dict) -> None:
    sett = config_path.parent
    ours = not settings_backup.changed_by_another_version(sett)
    readable_json.write_private(config_path, data)
    if ours:
        settings_backup.restamp(sett)


def update(config_path, change: Callable[[dict], None], *, over_damaged: bool = True, log: Callable[[str], None] = lambda m: None) -> bool:
    """Read the settings now on disk, let `change` edit them, save. False (nothing written) when the file is damaged and `over_damaged` is off."""
    path = Path(config_path)
    with locked(path):
        data, _ = read(path)
        if data is None:
            if not over_damaged:
                return False
            _set_aside(path, log)
            data = {MARKER: list(SOURCES)} if _moved_before(path.parent) else {}
        before = json.dumps(data, sort_keys=True)
        change(data)
        if json.dumps(data, sort_keys=True) != before or not path.exists():
            _write(path, data)
    return True


def _merge(base: dict, mine: dict, theirs: dict) -> dict:
    """`theirs` (the file now) with what `mine` changed from `base` (the file when it was read)."""
    out = dict(theirs)
    for key in set(base) | set(mine):
        if key not in mine:
            out.pop(key, None)
        elif key not in base or mine[key] != base[key]:
            if all(isinstance(d.get(key), dict) for d in (base, mine, theirs)):
                out[key] = _merge(base[key], mine[key], theirs[key])
            else:
                out[key] = mine[key]
    return out


def save_whole(config_path, data: dict, log: Callable[[str], None] = lambda m: None) -> None:
    """The server's `_save_config`."""
    path = Path(config_path)
    with locked(path):
        current, text = read(path)
        if current is None:
            _set_aside(path, log)
            out = dict(data)
            if _moved_before(path.parent):
                out.setdefault(MARKER, list(SOURCES))
        else:
            base = getattr(data, "base_text", None)
            out = _merge(json.loads(base), data, current) if base is not None and base != text else dict(data)
            out.update({k: current[k] for k in OWNED if k in current})
        _write(path, out)
    if isinstance(data, Loaded):
        data.base_text = json.dumps(data)


# ---- the old paths the stores still name ----

def _norm(path) -> str:
    return os.path.normcase(os.path.abspath(str(path)))


def old_path(settings_dir, name: str) -> str:
    folder, _, leaf = name.rpartition("/")
    if folder == "benchmarks":
        env = os.environ.get("MULTIPROXY_BENCHMARKS_DIR", "").strip()          # (benchmarks_store.benchmark_dir)
        if env:
            return os.path.join(env, leaf)
    return os.path.join(str(settings_dir), *name.split("/"))


def attach(settings_dir, names) -> None:
    """From now on these old files of `settings_dir` are read from and written to its config.json."""
    config = os.path.join(str(settings_dir), CONFIG_NAME)
    for name in names:
        _redirect[_norm(old_path(settings_dir, name))] = (config, SOURCES[name])


def detach() -> None:
    """Tests."""
    _redirect.clear()
    _reader.forget()


def redirected(path) -> bool:
    return bool(_redirect) and path is not None and _norm(path) in _redirect


def load(path):
    """The saved JSON the old file `path` held. Raises like reading the file would: FileNotFoundError, OSError or ValueError."""
    if not redirected(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    config, key = _redirect[_norm(path)]
    data = json.loads(_reader.text(config))
    if not isinstance(data, dict) or key not in data:
        raise FileNotFoundError(key)
    return data[key]


def save(path, value) -> bool:
    """True when `path` has moved into config.json and `value` was saved there; False when the caller writes its own file as before."""
    if not redirected(path):
        return False
    config, key = _redirect[_norm(path)]
    update(config, lambda cfg: cfg.__setitem__(key, json.loads(json.dumps(value))))
    _reader.forget()
    return True


# ---- the program's options (were multiproxy.ini) ----

def _typed(section: str, key: str, value: str):
    """An option as JSON: true/false for the switches, a number for a request line; anything else as the text it was."""
    text = str(value).strip()
    if key.lower() in _BOOLS and text.lower() in configparser.ConfigParser.BOOLEAN_STATES:
        return configparser.ConfigParser.BOOLEAN_STATES[text.lower()]
    if section == "Concurrency" and text.isdigit():
        return int(text)
    return str(value)


def _put_option(options: dict, section: str, key: str, value, keep: bool = False) -> None:
    values = options.get(section)
    if not isinstance(values, dict):
        values = options[section] = {}
    have = next((k for k in values if k.lower() == key.lower()), None)
    if have is None or not keep:
        values[have or key] = value


def parser_from(block) -> configparser.ConfigParser:
    """The options as the ConfigParser the program reads. A switch that is neither on nor off (a hand edit) is left out, so its normal value applies."""
    cp = configparser.ConfigParser()
    for section, values in (block.items() if isinstance(block, dict) else []):
        if section == cp.default_section or not isinstance(values, dict):
            continue
        if not cp.has_section(section):
            cp.add_section(section)
        for key, value in values.items():
            if key.lower() in _BOOLS and str(value).strip().lower() not in cp.BOOLEAN_STATES:
                continue
            cp.set(section, key, str(value).replace("%", "%%"))
    return cp


def options(ini_path) -> configparser.ConfigParser:
    if redirected(ini_path):
        try:
            return parser_from(load(ini_path))
        except (OSError, ValueError):
            return configparser.ConfigParser()
    cp = configparser.ConfigParser()
    cp.read(ini_path)
    return cp


def set_option(ini_path, section: str, key: str, value: str) -> None:
    """The server's change of one option."""
    if not redirected(ini_path):
        import settings_files
        settings_files.ini_set(ini_path, section, key, value)
        return
    config, name = _redirect[_norm(ini_path)]
    _set_in_config(config, name, section, key, value)


def _set_in_config(config: str, name: str, section: str, key: str, value: str) -> None:
    def change(cfg):
        block = cfg.get(name) if isinstance(cfg.get(name), dict) else {}
        _put_option(block, section, key, _typed(section, key, value))
        cfg[name] = block
    update(config, change)
    _reader.forget()


def _ini_has_moved(ini_path) -> Optional[dict]:
    """For a program that never runs the move (the tray app): the settings when the ini has moved into them, else None."""
    sett = Path(ini_path).parent
    try:
        data, _ = read(sett / CONFIG_NAME)
    except OSError:
        data = None
    if data is None:
        return {} if _moved_before(sett) else None
    return data if INI in (data.get(MARKER) or []) else None


def ini_moved(ini_path) -> bool:
    return _ini_has_moved(ini_path) is not None


def tray_option_bool(ini_path, section: str, key: str, default: bool = False) -> bool:
    cfg = _ini_has_moved(ini_path)
    if cfg is None:
        import settings_files
        return settings_files.ini_get_bool(str(ini_path), section, key, default)
    try:
        return parser_from(cfg.get(SOURCES[INI])).getboolean(section, key, fallback=default)
    except (configparser.Error, ValueError):
        return default


def tray_set_option(ini_path, section: str, key: str, value: str) -> None:
    if _ini_has_moved(ini_path) is None:
        import settings_files
        settings_files.ini_set(str(ini_path), section, key, value)
        return
    _set_in_config(str(Path(ini_path).parent / CONFIG_NAME), SOURCES[INI], section, key, value)


# ---- the move ----

def _read_ini(path: str) -> dict:
    body = Path(path).read_bytes()
    try:
        text = body.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = body.decode(locale.getpreferredencoding(False), errors="replace")
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    cp.optionxform = str
    try:
        cp.read_string(text)
    except configparser.Error as e:
        raise ValueError(e.__class__.__name__)
    out: dict = {}
    for section in cp.sections():
        for key, value in cp.items(section):
            if value is not None:
                _put_option(out, section, key, _typed(section, key, value))
    return out


def _read_source(name: str, path: str) -> dict:
    if name == INI:
        return _read_ini(path)
    with open(path, "r", encoding="utf-8-sig") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError("not a settings file")
    if name == TESTER:
        import tester_status
        data = tester_status.tidy(data)
        if data is None:
            raise ValueError("no usable id")
    return data


def _part(data: dict, keys: tuple) -> dict:
    return {k: data[k] for k in keys if k in data}


def move(settings_dir, log: Callable[[str], None] = lambda m: None, now: Optional[float] = None) -> set:
    """Do the move (what is left of it), then `attach` what has moved. Returns those names. Never raises."""
    sett = Path(settings_dir)
    config = sett / CONFIG_NAME
    done: set = set()
    try:
        if not sett.is_dir():
            return done
        with locked(config):
            cfg, _ = read(config)
            if cfg is None:
                done = set(SOURCES) if _moved_before(sett) else set()
                log("The settings file config.json couldn't be read, so no settings were moved into it.")
            else:
                done = {n for n in cfg.get(MARKER) or [] if n in SOURCES}
                if len(done) < len(SOURCES):
                    done = _move_rest(sett, config, cfg, done, log, now)
    except Exception as e:                                                  # a move must never stop a start
        log(f"The other settings files could not be moved into config.json ({e.__class__.__name__}). They are used as before; the next start tries again.")
        if not done and _moved_before(sett):
            done = set(SOURCES)
    attach(sett, done)
    return done


def _move_rest(sett: Path, config: Path, cfg: dict, done: set, log: Callable[[str], None], now: Optional[float]) -> set:
    backup = None
    if config.exists():                                                     # the copy comes before anything is merged; no copy, no move
        stamp = time.strftime("%Y-%m-%d_%H%M%S", time.localtime(now if now is not None else time.time()))
        backup = settings_backup._make_folder(sett / "backups", f"{BACKUP_PREFIX}-{stamp}")
        if backup is None:
            raise OSError("no backup folder")
        shutil.copy2(config, backup / CONFIG_NAME)
    handled, moved = set(done), []
    for name, key in SOURCES.items():
        if name in done:
            continue
        path = old_path(sett, name)
        try:
            value = _read_source(name, path)
        except FileNotFoundError:
            handled.add(name)
            continue
        except OSError as e:
            log(f"Settings move: {name} can't be opened right now ({e.__class__.__name__}); the next start tries again.")
            continue
        except (ValueError, RecursionError):
            log(f"Settings move: {name} is damaged, so it was skipped. The file is left as it is.")
            handled.add(name)
            continue
        if name == INI:
            block = cfg.get(key) if isinstance(cfg.get(key), dict) else {}
            for section, values in value.items():
                for k, v in values.items():
                    _put_option(block, section, k, v, keep=True)
            value = block
            cfg.pop(key, None)
        elif name == FREE_MEMORY:
            running = Path(old_path(sett, FREE_MEMORY_RUNNING))
            if not running.exists():
                readable_json.write_private(running, _part(value, ("closed", "asked")))
            value = _part(value, ("on", "reopen", "ticked", "hidden"))
        elif name == AUTOMATIC:
            value = _part(value, ("enabled", "where"))
        cfg.setdefault(key, value)
        handled.add(name)
        moved.append(name)
    if handled == done:
        return done
    cfg[MARKER] = [n for n in SOURCES if n in handled]
    _write(config, cfg)
    if backup is not None:
        try:
            (backup / DONE_NOTE).write_text("The settings were moved into config.json.\n", encoding="utf-8")
        except OSError:
            pass
    if moved:
        log(f"Settings moved into config.json: {', '.join(moved)}. The old files are left as they were."
            + (f" config.json from before is in backups/{backup.name}." if backup is not None else ""))
    return handled
