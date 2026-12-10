"""Back the settings up before the first start of a new version (2026-11-23).

The first time a different version starts (before anything reads or writes the settings), the small settings files are copied into
`<settings folder>\\backups\\<version they came from>-<date and time>\\`, so going back to the earlier version is always possible.

  * Which version last ran: a one-line note, `version_seen`, in the settings folder (a folder from before this note existed falls back to the
    `version` that `endpoint.json` has always carried). The same version again copies nothing.
  * What is copied: every small settings file at the top of the settings folder (`.json`, `.ini`, `.txt`, `.yaml`, `.yml`, `.toml`, `.cfg`, up to
    `SMALL_FILE_BYTES` each), the speed history (`speed_history.db`, only up to `HISTORY_MAX_BYTES`, copied the safe way so a running copy can't tear it),
    and the words files that sit beside the voice clips (`voice\\clips\\*.txt`, `voice\\clips\\from-skyrimnet\\*.txt`; the clip audio itself is never copied).
  * What is not: models, the voice engine, downloaded voice files, clip audio, logs, caches, other programs' folders, anything that is only a
    running copy's own bookkeeping (`endpoint.json`, `local_models_pids.json`, pid and lock files) and the `backups` folder itself.
  * Never pruned (no automatic deleting, ever): one folder per version change. The Help says how to delete them by hand.
  * Never fails a start: every error is caught; what could not be copied comes back as `failed` and the Overview shows one amber line. A key file
    (`config.json`) is only ever copied byte for byte, never opened or logged.
"""
import json
import os
import re
import shutil
import sqlite3
import time
from pathlib import Path
from typing import Callable, Optional

BACKUPS_DIRNAME = "backups"
VERSION_NOTE = "version_seen"                      # one line: the version that last started
SMALL_FILE_BYTES = 5 * 1024 * 1024                 # a settings file bigger than this is not a settings file (it is data); it is left out and listed as skipped
HISTORY_MAX_BYTES = 200 * 1024 * 1024              # the speed history is copied when it is under this size; over it, it is skipped and the log says so
HISTORY_NAME = "speed_history.db"
SETTINGS_SUFFIXES = {".json", ".ini", ".txt", ".yaml", ".yml", ".toml", ".cfg"}
RUNNING_ONLY = {"endpoint.json", "local_models_pids.json", VERSION_NOTE}      # where this copy answers right now / which models it started: no use in a backup
RUNNING_ONLY_SUFFIXES = (".pid", ".lock", ".tmp")


def _safe(text: str) -> str:
    """A version or time as a folder name: letters, digits, dots and dashes only."""
    return re.sub(r"[^A-Za-z0-9._-]+", "_", str(text or "").strip())[:60] or "unknown"


def _read_one_line(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip().splitlines()[0].strip()[:80]
    except (OSError, IndexError):
        return ""


def version_last_run(sett: Path) -> str:
    """The version that last started in this settings folder: the `version_seen` note, else the `version` in `endpoint.json`, else ''."""
    v = _read_one_line(sett / VERSION_NOTE)
    if v:
        return v
    try:
        d = json.loads((sett / "endpoint.json").read_text(encoding="utf-8"))
        return str(d.get("version") or "").strip()[:80] if isinstance(d, dict) else ""
    except (OSError, ValueError):
        return ""


def note_written(settings_dir, version: str) -> None:
    """Called after this version saves `config.json`: remembers the file's new saved time, so a later start can tell that an OLDER version (which does not know this
    note) rewrote the settings in between. Never raises."""
    try:
        sett = Path(settings_dir)
        if version_last_run(sett) == str(version or "").strip():
            _note_seen(sett, str(version).strip())
    except Exception:
        pass


def restamp(sett: Path) -> None:
    """After the one writer saved `config.json` over what this version had last left: remember the new saved time (the tray app's saves too). Never raises."""
    v = _read_one_line(sett / VERSION_NOTE)
    if v:
        _note_seen(sett, v)


def changed_by_another_version(sett: Path) -> bool:
    """True when the note carries a saved time for `config.json` and the file's saved time is not that one: the settings were rewritten while this version was not running.
    A note with no saved time (written before this check existed) or a settings folder without `config.json` says nothing, so no extra backup."""
    try:
        lines = (sett / VERSION_NOTE).read_text(encoding="utf-8").splitlines()
    except OSError:
        return False
    recorded = next((l.strip()[len("config="):] for l in lines[1:] if l.strip().startswith("config=")), "")
    now = _config_stamp(sett)
    return bool(recorded and now and recorded != now)


def settings_files(sett: Path) -> tuple:
    """(files to copy, names left out for being too big): the small settings files at the top of the settings folder, in name order."""
    keep, big = [], []
    try:
        entries = sorted(sett.iterdir(), key=lambda p: p.name.lower())
    except OSError:
        return keep, big
    for p in entries:
        n = p.name
        try:
            if not p.is_file() or p.is_symlink():
                continue
            if n.startswith(".") or n in RUNNING_ONLY or n.lower().endswith(RUNNING_ONLY_SUFFIXES) or p.suffix.lower() not in SETTINGS_SUFFIXES:
                continue
            if p.stat().st_size > SMALL_FILE_BYTES:
                big.append(n)
                continue
        except OSError:
            continue
        keep.append(p)
    return keep, big


def voice_folder_of(sett: Path) -> Path:
    """Where the voice engine's folder is (the same choice voice_wiring makes): `voice_folder` in config.json, else `<Local models folder>\\voice` for a new install, else `<settings>\\voice`.
    Only those two values are read from config.json, and nothing from it is ever shown."""
    old = sett / "voice"
    try:
        cfg = json.loads((sett / "config.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return old
    if not isinstance(cfg, dict):
        return old
    chosen = cfg.get("voice_folder")
    if isinstance(chosen, str) and chosen.strip():
        return Path(chosen)
    models = (cfg.get("local_models") or {}).get("folder") if isinstance(cfg.get("local_models"), dict) else None
    if isinstance(models, str) and models.strip() and not (old / "voice-state.json").is_file():
        return Path(models) / "voice"
    return old


def clip_words_files(sett: Path) -> list:
    """[(path, name inside the backup)]: the small `.txt` files that hold the words a clip says (the audio next to them is not copied)."""
    out = []
    clips = voice_folder_of(sett) / "clips"
    for sub, rel in ((clips, "voice-clip-words"), (clips / "from-skyrimnet", "voice-clip-words/from-skyrimnet")):
        try:
            for p in sorted(sub.iterdir(), key=lambda q: q.name.lower()):
                if p.is_file() and not p.is_symlink() and p.suffix.lower() == ".txt" and p.stat().st_size <= SMALL_FILE_BYTES:
                    out.append((p, f"{rel}/{p.name}"))
        except OSError:
            continue
    return out


def _copy_history(src: Path, dst: Path) -> None:
    """The speed history, copied through SQLite's own backup (a consistent copy even when something else has it open); a plain copy if SQLite can't."""
    try:
        a = sqlite3.connect(f"file:{src.as_posix()}?mode=ro", uri=True, timeout=5)
        try:
            b = sqlite3.connect(str(dst))
            try:
                a.backup(b)
            finally:
                b.close()
        finally:
            a.close()
    except (sqlite3.Error, OSError):
        try:
            os.unlink(dst)
        except OSError:
            pass
        shutil.copy2(src, dst)


def _make_folder(parent: Path, name: str) -> Optional[Path]:
    """A new, empty folder `parent\\name` (a `-2`, `-3` ... ending when that one exists). Only the owner can open it on a system that has such permissions."""
    try:
        parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        return None
    for i in range(1, 50):
        d = parent / (name if i == 1 else f"{name}-{i}")
        try:
            d.mkdir(mode=0o700)
            return d
        except FileExistsError:
            continue
        except OSError:
            return None
    return None


def _config_stamp(sett: Path) -> str:
    """The saved time of `config.json` as a short text ('' when there is none): what this version last left behind."""
    try:
        return str((sett / "config.json").stat().st_mtime_ns)
    except OSError:
        return ""


def _note_seen(sett: Path, version: str) -> None:
    """Line 1: the version that last started. Line 2: `config=<saved time>` of `config.json` as this version last left it."""
    try:
        tmp = sett / (VERSION_NOTE + ".tmp")
        stamp = _config_stamp(sett)
        tmp.write_text(version + "\n" + (f"config={stamp}\n" if stamp else ""), encoding="utf-8")
        os.replace(tmp, sett / VERSION_NOTE)
    except OSError:
        pass


def line_for(result: dict) -> str:
    """The one amber line for the Overview when something was not copied ('' when all is well)."""
    failed = result.get("failed") or []
    if not failed:
        return ""
    names = [f"`{n}`" for n in failed[:3]]
    shown = ", ".join(names) + (f" and {len(failed) - 3} more" if len(failed) > 3 else "")
    return f"Partial settings backup · Couldn't copy {shown} before updating (MultiProxy still works as normal)."          # (Gemini, 2026-12-04; one mpWarn line, each name a chip)


def run(settings_dir, version: str, log: Callable[[str], None] = lambda m: None, now: Optional[float] = None) -> dict:
    """Back up when `version` is not the one that last ran here, or when this version's settings were rewritten by another (older) version since. Returns {"state": "same"|"fresh"|"copied"|"failed", "folder", "from", "copied": [names], "failed": [names],
    "skipped": [names], "line": amber line or ""}. Never raises."""
    result = {"state": "same", "folder": "", "from": "", "copied": [], "failed": [], "skipped": [], "line": ""}
    try:
        sett = Path(settings_dir)
        version = str(version or "").strip()
        if not version or not sett.is_dir():
            return result
        last = version_last_run(sett)
        if last == version and not changed_by_another_version(sett):
            if not (sett / VERSION_NOTE).is_file():
                _note_seen(sett, version)
            return result
        result["rewritten_by_older"] = last == version
        files, big = settings_files(sett)
        words = clip_words_files(sett)
        hist = sett / HISTORY_NAME
        has_hist = hist.is_file()
        result["from"] = last
        if not files and not words and not has_hist:                      # a first-ever start: nothing to keep, so no folder
            result["state"] = "fresh"
            _note_seen(sett, version)
            return result
        stamp = time.strftime("%Y-%m-%d_%H%M%S", time.localtime(now if now is not None else time.time()))
        dest = _make_folder(sett / BACKUPS_DIRNAME, f"{_safe(last or 'unknown')}-{stamp}")
        if dest is None:
            result.update(state="failed", failed=[p.name for p in files] or ["settings"], line="")
            log("Settings backup: could not make the backup folder; will try again at the next start.")
            result["line"] = line_for(result)
            return result                                                  # no note written: the next start tries again
        result["folder"] = str(dest)
        for p in files:
            try:
                shutil.copy2(p, dest / p.name)
                result["copied"].append(p.name)
            except OSError:
                result["failed"].append(p.name)
        for p, rel in words:
            try:
                (dest / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, dest / rel)
                result["copied"].append(rel)
            except OSError:
                result["failed"].append(rel)
        if has_hist:
            try:
                if hist.stat().st_size > HISTORY_MAX_BYTES:
                    result["skipped"].append(HISTORY_NAME + " (over the size limit)")
                else:
                    _copy_history(hist, dest / HISTORY_NAME)
                    result["copied"].append(HISTORY_NAME)
            except (OSError, sqlite3.Error):
                result["failed"].append(HISTORY_NAME)
        result["skipped"] += [f"{n} (too big for a settings file)" for n in big]
        result["state"] = "failed" if result["failed"] else "copied"
        result["line"] = line_for(result)
        log(f"Settings backup: {len(result['copied'])} file(s) from version {last or 'unknown'} copied to {dest}"
            + (f"; not copied: {', '.join(result['failed'])}" if result["failed"] else "") + (f"; left out: {', '.join(result['skipped'])}" if result["skipped"] else "") + ".")
        if result["copied"] or not result["failed"]:
            _note_seen(sett, version)
        return result
    except Exception as e:                                                  # a backup must never stop a start
        result.update(state="failed", failed=result.get("failed") or ["settings"])
        result["line"] = line_for(result)
        try:
            log(f"Settings backup: stopped early ({e.__class__.__name__}).")
        except Exception:
            pass
        return result


def version_is_older(new: str, installed: str) -> bool:
    """True when `new` is an older version than `installed` (the same rule as CompareVersions in installer/multiproxy.iss): numbers first (5.0.0 < 5.0.1 < 5.1),
    then a finished version beats its own `-test` build, and `-test2` is older than `-test10`. An empty `installed` is never newer."""
    def split(v):
        m = re.match(r"\s*(\d+)(?:\.(\d+))?(?:\.(\d+))?(.*)$", str(v or ""))
        if not m:
            return (0, 0, 0), "", 0
        nums = tuple(int(x or 0) for x in m.groups()[:3])
        rest = m.group(4).lstrip("-. ")
        n = re.search(r"\d+", rest)
        return nums, rest, int(n.group()) if n else 0
    if not str(installed or "").strip():
        return False
    (na, ra, ta), (nb, rb, tb) = split(new), split(installed)
    if na != nb:
        return na < nb
    if not ra:
        return False                       # a finished version is never older than a test build of itself, and the same version is not older
    if not rb:
        return True
    return ta < tb
