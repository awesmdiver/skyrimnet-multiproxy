"""The move of 4.x saved Routing data to the 5.0 shape (design/routing-5-0-spec.md, section 10). Runs at every start, before anything saves; it does nothing once moved.

What it changes, in these files only (each is edited in place: everything it does not name stays exactly as it was):
  * `config.json`, the `routing` block: adds `format`, copies each task's own settings to every service in its flow (`task_settings`), turns "Free ones first" and
    "Cheapest first" into "order" with the same list, and notes which tasks to name in the one-time notice. Nothing is marked "set in Routing". The 4.x fields stay.
  * Quick Switch presets (`task-presets.json`), their Undo list (`task-choices-undo.json`) and the welcome restore point (`welcome-restore.json`): the two rules only.
  * The copy kept before the last setup file was loaded (`backups/config.before-last-load.json`): its `routing` block, like the live one.
A setup file saved by 4.x is converted when it is loaded (setup_file.py).

Safe: first every file that will change is copied into `backups/before-routing-5.0-<time>/`; then each new file is written beside the old one; only then are they swapped.
If anything fails, the files are left (or put back) as they were, one plain line says so, and the next start tries again. A file that is not readable JSON is left alone.
Nothing from MultiProxy is imported here, and no file's contents are ever logged (config.json holds keys).
"""
import json
import os
import shutil
import time
from pathlib import Path
from typing import Callable, Optional

import readable_json
import routing
import routing_shapes
import routing_store

BACKUP_PREFIX = "before-routing-5.0"
TMP_SUFFIX = ".routing5.tmp"
FAILED_LINE = "Routing settings not updated · Your saved files weren't changed, and MultiProxy will try again next time you start it."          # (Gemini, 2026-12-04; one mpWarn line)
FAILED_PARTLY_LINE = ("Routing update incomplete · Copies of your old files are in your settings backups folder; "
                      "MultiProxy will try again next time you start it.")          # (Gemini, 2026-12-04; one mpWarn line)


def _read(path: Optional[str]):
    """The file's JSON, or None when there is no file or it is not JSON (MultiProxy reads such a file as empty today: it is left as it is). Any other trouble reading raises."""
    if not path:
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return None
    except ValueError:
        return None


def _convert_rules(picture) -> list:
    """Turn a rule that is gone into "order" (the list stays as it is) in a saved block or picture, in place. Returns the tasks changed."""
    keys = routing_shapes.removed_rule_keys(picture)
    for k in keys:
        route = picture.get(k) if k == routing_shapes.EVERYTHING_ELSE else picture["routes"][k]
        route["how"] = "order"
    return keys


def move_block(raw: dict, facts, expand, groups) -> tuple:
    """(the `routing` block `raw` moved to the 5.0 shape, the tasks whose rule was converted). `raw` itself is not changed. A block already moved only has rules converted."""
    out = json.loads(json.dumps(raw))
    converted = _convert_rules(out)
    if "format" not in out:
        clean = routing.clean_settings(out)
        copies = dict(clean["task_settings"])
        for key in dict.fromkeys(list(clean["overrides"]) + list(clean["tested"])):
            if routing_store.is_set_in_routing(clean, [key]):
                continue
            got = routing_store.copied_settings(clean, key, facts, expand, groups)
            if got:
                copies[key] = got
        if copies:
            out["task_settings"] = copies
        out["format"] = routing_shapes.FORMAT
    return out, converted


def _with_notice(block: dict, keys: list) -> dict:
    if keys:
        block["rules_notice"] = routing_shapes.clean_keys(list(block.get("rules_notice") or []) + keys)
    return block


def _convert_presets(book) -> list:
    """The saved Quick Switch presets (each picture, and the current one's baseline), in place. Returns the tasks changed."""
    if not isinstance(book, dict):
        return []
    hit = []
    for p in book.get("presets") or []:
        if isinstance(p, dict):
            hit += _convert_rules(p.get("picture"))
    current = book.get("current")
    if isinstance(current, dict):
        hit += _convert_rules(current.get("baseline"))
    return hit


def plan(paths: dict, facts, expand, groups) -> dict:
    """What the move would write: {path: new JSON}, in the order to be swapped in (config.json first). `paths`: config, presets, undo, restore, load_backup."""
    changes: dict = {}
    named: list = []                                    # every task that used a rule that is gone, in any of the files

    presets = _read(paths.get("presets"))
    hit = _convert_presets(presets)
    if hit:
        changes[paths["presets"]], named = presets, named + hit

    undo = _read(paths.get("undo"))
    if isinstance(undo, list):
        hit = [k for e in undo if isinstance(e, dict) for k in _convert_rules(e.get("before"))]
        if hit:
            changes[paths["undo"]], named = undo, named + hit

    restore = _read(paths.get("restore"))
    if isinstance(restore, dict):
        hit = _convert_rules(restore.get("picture"))
        if hit:
            changes[paths["restore"]], named = restore, named + hit

    kept = _read(paths.get("load_backup"))
    if isinstance(kept, dict) and isinstance(kept.get("routing"), dict) and kept["routing"]:
        new, hit = move_block(kept["routing"], facts, expand, groups)
        if new != kept["routing"]:
            kept["routing"] = _with_notice(new, hit)            # (undoing that load brings its tasks back, so the notice comes with them)
            changes[paths["load_backup"]] = kept

    config = _read(paths.get("config"))
    if isinstance(config, dict):
        moved_in = _convert_presets(config.get("task_presets"))          # (the presets, once they live in the settings file)
        named += moved_in
        old = config.get("routing") if isinstance(config.get("routing"), dict) else {}
        new, hit = move_block(old, facts, expand, groups) if old else ({}, [])
        everyone = routing_shapes.clean_keys(hit + named)
        if everyone and not new:
            new = {"format": routing_shapes.FORMAT}
        new = _with_notice(new, everyone)
        if (new and new != old) or moved_in:
            if new:
                config["routing"] = new
            changes = {paths["config"]: config, **changes}      # first: if the PC stops between two swaps, the notice is already saved
    return changes


def _new_folder(settings_dir: str, stamp: str) -> Path:
    parent = Path(settings_dir) / "backups"
    parent.mkdir(parents=True, exist_ok=True)
    for i in range(1, 50):
        d = parent / (f"{BACKUP_PREFIX}-{stamp}" + ("" if i == 1 else f"-{i}"))
        try:
            d.mkdir(mode=0o700)
            return d
        except FileExistsError:
            continue
    raise OSError("no free backup folder name")


def _write_beside(path: str, data) -> str:
    tmp = path + TMP_SUFFIX
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        readable_json.dump(data, f)
        f.flush()
        os.fsync(f.fileno())
    return tmp


def _swap(tmp: str, path: str) -> None:
    for attempt in range(6):                    # (Windows refuses to replace a file a reader has open at that very moment)
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt == 5:
                raise
            time.sleep(0.05 * (attempt + 1))


def run(paths: dict, settings_dir: str, *, facts, expand, groups=(), log: Callable[[str], None] = lambda m: None, now: Optional[float] = None) -> dict:
    """Do the move. -> {"state": "none" | "moved" | "failed", "folder", "changed": [file names], "line": the plain line to show when it failed}. Never raises."""
    result = {"state": "none", "folder": "", "changed": [], "line": ""}
    temps: dict = {}
    swapped: list = []
    copies: dict = {}
    try:
        changes = plan(paths, facts, expand, groups)
        if not changes:
            return result
        folder = _new_folder(settings_dir, time.strftime("%Y-%m-%d_%H%M%S", time.localtime(now if now is not None else time.time())))
        result["folder"] = str(folder)
        for path in changes:
            copies[path] = folder / os.path.basename(path)
            shutil.copy2(path, copies[path])                    # every copy exists before anything changes
        for path, data in changes.items():
            temps[path] = path + TMP_SUFFIX
            _write_beside(path, data)
        for path in changes:
            _swap(temps[path], path)
            swapped.append(path)
        result.update(state="moved", changed=[os.path.basename(p) for p in changes])
        log(f"Routing settings moved to the new version: {', '.join(result['changed'])}. The files from before are in {folder}.")
    except Exception as e:                                      # a move must never stop a start
        partly = False
        for path in swapped:
            try:
                shutil.copy2(copies[path], path + TMP_SUFFIX)
                _swap(path + TMP_SUFFIX, path)
            except OSError:
                partly = True
        result.update(state="failed", line=FAILED_PARTLY_LINE if partly else FAILED_LINE)
        try:
            log(f"Routing settings could not be moved to the new version ({e.__class__.__name__})."
                + (" Not every file could be put back; the copies are in the backups folder." if partly else " Nothing was changed."))
        except Exception:
            pass
    finally:
        for tmp in list(temps.values()) + [p + TMP_SUFFIX for p in swapped]:
            try:
                os.unlink(tmp)
            except OSError:
                pass
    return result
