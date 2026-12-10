"""Routing presets (Routing 5.0 step 6, design/routing-5-0-spec.md section 9): every task set in Routing saved under a name, and put back in one step.

A preset holds, per task: its models, rule, slow limit and task settings. Never a service limit, a service's waiting order or the resting rule. It lives in
`routing-presets.json` (routing_store.RoutingPresetBook), apart from Quick Switch presets. There is no preset editor and no ready-made preset.

Using one is checked first (`plan`): a model that is not there now is named, and nothing ever takes its place. With "primary, then backups" a task whose first model is
missing stays as it is, and a missing backup is left out (the Quick Switch preset pattern). With "take turns" and "fastest right now" no model comes first, so a missing one
is left out. A task with nothing left stays as it is. A saved comma-list line that holds a missing model is written out as its remaining models.

Pure apart from the book: multiproxy.py does the one save (through _routing_page_write, so a request sees all of a preset or none of it) and the one Undo.
"""
from typing import Callable, Optional

import routing
import routing_store
from routing_store import EE, Refused
from task_presets import clean_name

STAYS = "this task stays as it is"
LEFT_OUT = "left out of this task"
CURRENT_CHANGED = "changed"
CURRENT_PARTIAL = "missing some models"
COPY_WORD = "copy"
WORDS = {
    "duplicate": "Name already in use · A preset called `{name}` already exists.",          # (Gemini, 2026-12-04; Replace it and Choose another name follow as links)
    "needName": "Name needed · Give the preset a name.",
    "unknown": "Preset not found · That preset isn't there anymore.",
    "nothingSet": "No tasks in Routing · Set a task in **Routing** first—presets save tasks that are Set in Routing.",
    "missing": "Some models unavailable · Some of this preset's models aren't available right now.",
    "nothingToUse": "No models available · Nothing in this preset can be used right now, so nothing changed.",
    "notSaved": "Couldn't save · Couldn't save the presets file, so nothing changed.",
}


def snapshot(block: dict) -> dict:
    """{task key: {"ais", "how", "slow_limit_s", "task_settings"}} for every task set in Routing (Everything else among them when it is), and every custom route that has
    models (custom_names gives their names)."""
    out = {}
    for k in sorted(routing_store.locked_keys(block) | {c["key"] for c in block.get("custom") or []}):
        route = routing_store.route_of(block, k)
        task = routing_store.clean_preset_task({**route, "task_settings": (block.get("task_settings") or {}).get(k) or {}}) if route else None
        if task:
            out[k] = task
    return out


def custom_names(block: dict, tasks: dict) -> dict:
    """{custom key: its name} for the custom routes among a preset's tasks."""
    names = {c["key"]: c["name"] for c in block.get("custom") or []}
    return {k: names[k] for k in tasks if routing.is_custom(k) and k in names}


# ---- the book: save, update, rename, copy, delete -------------------------------------------------------------------------------------------------------------

def find(data: dict, pid: str) -> dict:
    p = next((x for x in data["presets"] if x["id"] == pid), None)
    if p is None:
        raise Refused("unknown", WORDS["unknown"])
    return p


def _free_name(data: dict, name, keep: Optional[str] = None, replace: bool = False) -> str:
    """The cleaned name, once no other preset has it. With `replace` the other one is removed (in `data`)."""
    name = clean_name(name)
    if not name:
        raise Refused("need-name", WORDS["needName"])
    other = next((p for p in data["presets"] if p["name"].lower() == name.lower() and p["id"] != keep), None)
    if other:
        if not replace:
            raise Refused("duplicate", WORDS["duplicate"].format(name=other["name"]), existing=other["id"])
        data["presets"] = [p for p in data["presets"] if p["id"] != other["id"]]
    return name


def _write(book, data: dict) -> None:
    try:
        book.save(data)
    except OSError as e:
        raise Refused("failed", WORDS["notSaved"]) from e


def current_of(pid: str, block: dict, partial: bool = False) -> dict:
    """What is kept for the preset in use: the tasks set in Routing as they are in `block` (the bar's "changed" and its Undo go by them), and the names of their custom routes."""
    tasks = snapshot(block)
    return {"id": pid, "baseline": tasks, "custom": custom_names(block, tasks), "partial": bool(partial)}


def save_new(book, name, block: dict, replace: bool, new_id: str, now: float) -> None:
    """Every task set in Routing, under a new name; it is then the one in use."""
    with book.lock:
        tasks = snapshot(block)
        if not tasks:
            raise Refused("nothing-set", WORDS["nothingSet"])
        data = book.load()
        name = _free_name(data, name, replace=replace)
        data["presets"].append({"id": new_id, "name": name, "saved": now, "tasks": tasks, "custom": custom_names(block, tasks)})
        data["current"] = current_of(new_id, block)
        _write(book, data)


def update(book, pid: str, block: dict, now: float) -> None:
    """"Update this preset": it holds the tasks set in Routing as they are now."""
    with book.lock:
        data = book.load()
        p = find(data, pid)
        tasks = snapshot(block)
        if not tasks:
            raise Refused("nothing-set", WORDS["nothingSet"])
        p.update(tasks=tasks, saved=now, custom=custom_names(block, tasks))
        data["current"] = current_of(pid, block)
        _write(book, data)


def rename(book, pid: str, name, replace: bool) -> None:
    with book.lock:
        data = book.load()
        find(data, pid)
        name = _free_name(data, name, keep=pid, replace=replace)
        find(data, pid)["name"] = name
        _write(book, data)


def copy_name(taken, name: str) -> str:
    """"<name> copy", then "<name> copy 2" and on; never longer than a preset name may be, never one already used."""
    low = {n.lower() for n in taken}
    n = 1
    while True:
        end = " " + COPY_WORD + ("" if n == 1 else f" {n}")
        out = clean_name(name[: 40 - len(end)].rstrip() + end)
        if out.lower() not in low:
            return out
        n += 1


def copy(book, pid: str, new_id: str, now: float) -> None:
    """A second preset with the same tasks. What is in use does not change."""
    with book.lock:
        data = book.load()
        p = find(data, pid)
        data["presets"].append({"id": new_id, "name": copy_name([x["name"] for x in data["presets"]], p["name"]), "saved": now, "tasks": p["tasks"], "custom": dict(p.get("custom") or {})})
        _write(book, data)


def delete(book, pid: str) -> None:
    with book.lock:
        data = book.load()
        data["presets"] = [p for p in data["presets"] if p["id"] != pid]
        _write(book, data)


def set_current(book, current: Optional[dict]) -> None:
    with book.lock:
        data = book.load()
        data["current"] = current if current and any(p["id"] == current.get("id") for p in data["presets"]) else None
        book.save(data)


def bar(book, block: dict) -> dict:
    """What the Routing preset bar shows: the presets by name, the one in use ("<name>, changed" once the tasks set in Routing differ from what they were when it was saved,
    updated or used), and whether there is anything a preset could save."""
    data = book.load()
    live = snapshot(block)
    line = None
    cur = data["current"]
    if cur:
        p = next(x for x in data["presets"] if x["id"] == cur["id"])
        changed = cur.get("baseline") != live
        partial = bool(cur.get("partial")) and not changed
        line = {"id": p["id"], "name": p["name"], "changed": changed, "partial": partial,
                "label": p["name"] + (", " + CURRENT_CHANGED if changed else ", " + CURRENT_PARTIAL if partial else "")}
    return {"presets": [{"id": p["id"], "name": p["name"], "saved": p["saved"]} for p in sorted(data["presets"], key=lambda x: x["name"].lower())],
            "current": line, "canSave": bool(live)}


# ---- using one ---------------------------------------------------------------------------------------------------------------------------------------------

def plan(preset: dict, block: dict, groups, avail: Callable[[str], Optional[dict]], expand=routing_store._expand_default) -> dict:
    """What using `preset` would do now. {"entries": [{"keys", "setup"}] to write, "kept": [keys] of tasks that stay as they are, "missing": [{"keys", "ai", "kind",
    "words", "stays"}], "version": what the use must carry back, so it only happens as the player was told}. Tasks that cannot be told apart are one entry."""
    entries, kept, missing, done, seen = [], [], [], set(), []
    here, add = list(block.get("custom") or []), []
    for key in preset["tasks"]:
        if key in done:
            continue
        keys = routing_store.keys_for(key, groups)
        done.update(keys)
        setup = preset["tasks"][next(k for k in keys if k in preset["tasks"])]
        if routing.is_custom(key):          # a custom route goes to the one with its name here; one not here is made (with the preset's key unless that is taken)
            name = (preset.get("custom") or {}).get(key)
            if not name:
                continue
            mine = routing.custom_key_of(name, here)
            if not mine:
                mine = key if all(c["key"] != key for c in here) else routing.new_custom_key({c["key"] for c in here})
                here.append({"key": mine, "name": name, "auto": False})
                add.append({"key": mine, "name": name, "auto": False})
            keys = [mine]
        seen.append([keys, routing_store.setup_version(block, keys)])
        models = routing_store.expanded(setup["ais"], expand)
        bad = {a: why for a in dict.fromkeys(models) for why in [avail(a)] if why}
        ais = []
        for line in setup["ais"]:
            parts = routing_store.expanded([line], expand)
            ais += [line] if not any(a in bad for a in parts) else [a for a in parts if a not in bad]
        stays = bool(bad) and (not ais or (setup["how"] == "order" and models[0] in bad))
        missing += [{"keys": keys, "ai": a, "kind": why["kind"], "words": why["words"], "stays": stays} for a, why in bad.items()]
        if stays:
            kept.append(keys)
        else:
            entries.append({"keys": keys, "setup": {**setup, "ais": ais}})
    version = routing_store._hash([preset["tasks"], seen, [[m["keys"], m["ai"], m["stays"]] for m in missing]])
    return {"entries": entries, "kept": kept, "missing": missing, "version": version, "addCustom": add}


def apply_plan(block: dict, entries: list, add_custom=()) -> tuple:
    """(the block with every entry set as the preset has it and set in Routing, the keys that really changed). Every other task is left as it is (a custom route the preset
    doesn't have stays in the list as it is). A task's settings are exactly the preset's, and its older one-for-all settings end, as with any save in Routing. `add_custom`:
    the preset's custom routes that aren't here (plan's "addCustom"), added to the Custom list."""
    out = routing.clean_settings(block)
    out["custom"] = list(out.get("custom") or []) + [dict(c) for c in add_custom]
    for e in entries:
        s = e["setup"]
        for k in e["keys"]:
            route = {"ais": list(s["ais"]), "how": s["how"], "slow_limit_s": s["slow_limit_s"]}
            routing_store.put_task(out, k, [route, None, None, s["task_settings"] or None, True])
    out = routing.clean_settings(out)
    keys = [k for e in entries for k in e["keys"]]
    return out, [k for k in keys if routing_store.take_task(block, k) != routing_store.take_task(out, k)]


# ---- Undo on the bar: the preset in use, back as it was saved, updated or used --------------------------------------------------------------------------------

def revert_plan(data: dict, pid: str, block: dict, groups, avail: Callable[[str], Optional[dict]], expand=routing_store._expand_default) -> dict:
    """What the bar's Undo would do now: `plan` for the tasks that differ from what was kept (so a missing model is handled as when a preset is used), and "back": [keys] of
    the tasks set in Routing since, which go back to Quick Switch. A task that has not changed is left alone."""
    cur = data["current"]
    if not cur or cur.get("id") != pid or not isinstance(cur.get("baseline"), dict):
        raise Refused("stale", routing_store.STALE_WORDS)
    base, live = cur["baseline"], snapshot(block)
    names = {**(find(data, pid).get("custom") or {}), **(cur.get("custom") or {}), **{c["key"]: c["name"] for c in block.get("custom") or []}}
    out = plan({"tasks": {k: v for k, v in base.items() if live.get(k) != v}, "custom": names}, block, groups, avail, expand)
    done = {k for e in out["entries"] for k in e["keys"]} | {k for keys in out["kept"] for k in keys}
    back = []
    for key in live:
        keys = routing_store.keys_for(key, groups)
        if key not in done and not any(k in base for k in keys):
            done.update(keys)
            back.append(keys)
    out["back"] = back
    out["version"] = routing_store._hash([out["version"], [[keys, routing_store.setup_version(block, keys)] for keys in back]])
    return out


def apply_revert(block: dict, planned: dict, expand=routing_store._expand_default) -> tuple:
    """(the block as `revert_plan` said, the keys that really changed). A custom route given models since has no Quick Switch to go back to: it stays in the list with none."""
    out, changed = apply_plan(block, planned["entries"], planned.get("addCustom") or ())
    for keys in planned["back"]:
        if routing.is_custom(keys[0]):
            for k in keys:
                routing_store.put_task(out, k, [None, None, None, None, False])
        else:
            out = routing_store.switch_back(out, keys, expand)
    out = routing.clean_settings(out)
    return out, changed + [k for keys in planned["back"] for k in keys if routing_store.take_task(block, k) != routing_store.take_task(out, k)]
