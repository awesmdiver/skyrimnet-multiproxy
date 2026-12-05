"""How MultiProxy lays out the settings and saved-choices `.json` files it writes (2026-12-01): so they read properly in a text editor.

Two spaces a level, one value per line, letters outside English kept as they are, UTF-8 (every reader opens these files as UTF-8). Save any new settings or saved-choices
file through here (`tests/test_readable_json.py` fails on a `json.dump` to a file anywhere else in MultiProxy's own files).

Not part of the Courier: the files in `courier/courier-files.json` keep their own writers, because changing one needs a new signed Courier build.
"""
import json
import os
import time
from pathlib import Path


def text(data, sort_keys: bool = False) -> str:
    """`data` as the text of a readable JSON file. A string that can't be written as UTF-8 (half of a surrogate pair, from a damaged name) is the one case where every
    non-English letter is written as a `\\u` code instead, so the save still works and reads back the same."""
    out = json.dumps(data, indent=2, ensure_ascii=False, sort_keys=sort_keys) + "\n"
    try:
        out.encode("utf-8")
    except UnicodeEncodeError:
        out = json.dumps(data, indent=2, sort_keys=sort_keys) + "\n"
    return out


def dump(data, f) -> None:
    """Write `data` into the open file `f` (opened with `encoding="utf-8"`). The whole text is made first, so data that can't be saved leaves nothing half written."""
    f.write(text(data))


def write_private(path, data) -> None:
    """The readable form of `safe_paths.write_private_json`, with the same safety: all-or-nothing (a temporary file in the same folder, flushed to disk, then swapped in
    one step) and for its owner only where the system has file permissions. Used for the files that can hold keys. (It is here, not a switch in `safe_paths`, because
    that file is also the Courier's.)"""
    body = text(data)
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f"{target.name}.{os.getpid()}.tmp")
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0)
    fd = os.open(str(tmp), flags, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(body)
            f.flush()
            os.fsync(f.fileno())
        for attempt in range(6):                                   # (Windows refuses to replace a file that a reader has open at that very moment: try again a moment later)
            try:
                os.replace(tmp, target)
                break
            except PermissionError:
                if attempt == 5:
                    raise
                time.sleep(0.05 * (attempt + 1))
    except BaseException:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise
