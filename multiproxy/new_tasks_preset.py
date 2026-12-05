"""New tasks: make a SkyrimNet preset that adds them (director, 2026-11-29; design/mockup-new-tasks-preset.html). The rules behind the card's "Make a preset"; the screens are
new_tasks_ui.py and the file itself is built by `skyrimnet_import.build_task_preset`.

Step 1, `review`: for each new task, what SkyrimNet uses now, the name it will send, and what will REALLY answer that name once saved. Step 2, `save`: the preset file in
MultiProxy's own folder (only the ticked tasks differ from the player's setup) and, only then, MultiProxy's own choices for those tasks, as one Quick Switch Undo entry.
Nothing is ever written into SkyrimNet's folders; SkyrimNet's `config\\model_presets` is only listed, so a new preset never takes the name of one already imported.

What answers `multiproxy/<task>` (the rules of multiproxy._routing_plan):
  * the task's own saved choice; else
  * Everything else; else
  * with Quick Switch never set up (no saved choice at all), the usual order for a request that names no model (`classic`, the built-in default); else nothing.
A task SkyrimNet answers through Dialogue's name is answered as Dialogue today, whatever is saved under the task itself. A choice saved for the task itself is the player's own: it
is kept as it is (backups, order, slow limit, task settings) and takes effect with the import, so the review also says what answers it today (`today`). Only a task with no choice of
its own starts as a copy of Dialogue: its choice (or none, when Dialogue has none), its per-task settings and its Set in Routing mark (`_start_as_dialogue`). Nothing saved under a
task is ever removed. A task already Set in Routing itself keeps its own setup.

So the first choice ever saved changes what happens to every other `multiproxy` name that has no choice of its own. When SkyrimNet already sends such a name, the save also makes
Everything else the model that was answering it, so nothing that works today stops working.
"""
import copy
import hashlib
import json
import os
import re
from typing import Callable, Optional

import preset_flag
import routing
import routing_store
import routing_view
import skyrimnet_import as si
from task_choices import EVERYTHING_ELSE, Refused

MAX_NAME = 60
FIRST_NUMBER = 2
_BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f\x7f]')
_RESERVED_NAMES = re.compile(r"^(con|prn|aux|nul|com[0-9¹²³]|lpt[0-9¹²³])\s*(\..*)?$", re.I)
_OURS = re.compile(r"^(multiproxy|before[ \-_]multiproxy.*)$", re.I)          # the first-time setup writes (and replaces) these names

# Drafts, quoted in the handoff (the design side runs them through a Gemini pass).
WORDS = {
    "nameEmpty": "Name needed · Type a name for the preset.",          # Gemini's words (2026-12-04), "Lead-in · details" (steps_ui.py mpWarn)
    "nameChars": "Invalid characters in name · Names can't use < > : \" / \\ | ? *.",
    "nameWindows": "Name reserved by Windows · Windows can't use that name. Type a different one.",
    "nameLong": "Name too long · Use 60 characters or fewer.",
    "nameUsed": "Name already in use · That name is already used. Type a different one.",
    "stale": si.WORDS["stale"],
    "nothing": "No tasks selected · Tick at least one task.",
    "noImport": "Nothing to import · This SkyrimNet version has no preset **Import** button. Your setup wasn't changed.",
    "undo": "New tasks preset “{name}”",
    "undoAll": "SkyrimNet preset “{name}”",
}


# ---- names -----------------------------------------------------------------------------------------------------------------------------------------------------

def _stem_id(stem: str) -> str:
    """The id SkyrimNet gives an imported file of this name: two names with one id would replace each other there."""
    return preset_flag.preset_id(stem + ".yaml").lower()


def used_ids(preset_dir: str, skyrimnet_dir: Optional[str]) -> set:
    """The ids already taken: every preset file in MultiProxy's own folder, and every preset SkyrimNet has imported (listed only, never opened)."""
    out = set()
    for folder in [preset_dir] + ([os.path.join(skyrimnet_dir, "config", "model_presets")] if skyrimnet_dir else []):
        try:
            names = os.listdir(folder)
        except OSError:
            continue
        out |= {_stem_id(os.path.splitext(n)[0]) for n in names if n.lower().endswith((".yaml", ".yml"))}
    return out


def next_name(preset_dir: str, skyrimnet_dir: Optional[str]) -> str:
    taken = used_ids(preset_dir, skyrimnet_dir)
    n = FIRST_NUMBER
    while _stem_id(f"{si.NAME_MAIN} {n}") in taken:
        n += 1
    return f"{si.NAME_MAIN} {n}"


def check_name(raw, preset_dir: str, skyrimnet_dir: Optional[str]) -> str:
    """The name as it will be used (outer spaces taken off), or Refused("bad-name") with the one line to show."""
    name = str(raw or "").strip()
    word = None
    if not name:
        word = "nameEmpty"
    elif len(name) > MAX_NAME:
        word = "nameLong"
    elif _BAD_CHARS.search(name):
        word = "nameChars"
    elif _RESERVED_NAMES.match(name) or name.endswith(".") or name.startswith(".") or any(0xD800 <= ord(c) <= 0xDFFF for c in name):
        word = "nameWindows"
    elif _OURS.match(name) or _stem_id(name) in used_ids(preset_dir, skyrimnet_dir):
        word = "nameUsed"
    if word:
        raise Refused("bad-name", WORDS[word])
    return name


# ---- which tasks, and which providers -------------------------------------------------------------------------------------------------------------------------

def preset_keys(setup: "si.Setup", first: list, unnamed: list) -> list:
    """Every task the preset gives its own name (director, 2026-12-03: "every task gets its own name; only Dialogue is Dialogue"): `first` (the new-task card's, in its order), then
    every task with no name of its own (`unnamed`: add-on tasks too, which SkyrimNet would give Dialogue's model), then every other task SkyrimNet lists that has a MultiProxy entry
    still to rename. A task the player sends somewhere else (no MultiProxy entry) is only in `first` when it is new; else it stays as it is (`elsewhere`)."""
    out = list(dict.fromkeys(list(first) + list(unnamed)))
    for t in setup.tasks[1:]:
        if t["key"] not in out and si.own_name_edit(t) not in (None, "whole"):
            out.append(t["key"])
    return out


def elsewhere(setup: "si.Setup", keys: list, mod_of: Callable[[str], Optional[str]]) -> list:
    """The tasks SkyrimNet sends to another provider, which the preset leaves as they are: [{"key", "name", "providers": [their names]}]."""
    out = []
    for t in setup.tasks[1:]:
        if t["key"] in keys or not t["models"] or any(m["onMultiProxy"] for m in t["models"]):
            continue
        out.append({"key": t["key"], "name": t["key"], "providers": list(dict.fromkeys(m["providerName"] or "?" for m in t["models"]))})
    return out


def providers_review(setup: "si.Setup", found: dict) -> dict:
    """What the review says about the providers the preset names: {"providers": {kind: {"name", "how"} or None}, "ask": {kind: [{"id", "name"}] or None}, "decisions"}. `ask` is set
    for a provider the preset needs and could not find (or the player picked: the list stays, to change the pick), when SkyrimNet has one that could be it.
    `decisions`: decisions_plan."""
    dec = (found.get("decisions") or {}).get("id")
    plan = si.decisions_plan(setup, dec)
    picked = lambda k: (found.get(k) or {}).get("how") == "picked"
    ask = {"chat": (found.get("choices") or {}).get("chat") if not found.get("chat") or picked("chat") else None,
           "decisions": (found.get("choices") or {}).get("decisions") if plan == "needs" or (plan == "edit" and picked("decisions")) else None}
    return {"providers": {k: ({"id": v["id"], "name": v["name"], "how": v["how"]} if v else None) for k, v in ((k, found.get(k)) for k in ("chat", "decisions"))},
            "ask": ask, "decisions": plan}


# ---- the review ----------------------------------------------------------------------------------------------------------------------------------------------

def _task_for(setup: "si.Setup", key: str) -> Optional[dict]:
    """SkyrimNet's entry for one new task. A task only a mod declares (SkyrimNet's settings do not list it yet) has no list of its own: it follows the default's."""
    for t in setup.tasks[1:]:
        if t["key"] == key:
            return t
    if not setup.default:
        return None
    return {**setup.default, "key": key, "rawKey": key, "inherits": True, "alreadyMultiproxy": False, "isNew": True}


def _answer(ports: "si.Ports", route: Optional[dict], tag: bool = False) -> Optional[dict]:
    """What a saved choice answers with, as the review shows it. `warn`: why none of its models can answer right now (the program's own words), else None."""
    ais = routing_view.route_ais(route)
    if not ais:
        return None
    model, service = ports.tc.p.name_of(ais[0])
    reasons = [ports.can_answer(a) for a in ais]
    return {"ai": ais[0], "ais": ais, "model": model, "service": service, "backups": len(ais) - 1, "how": (route or {}).get("how", "order"),
            "warn": reasons[0] if all(reasons) else None, "everythingElse": tag}


def review(setup: "si.Setup", keys: list, ports: "si.Ports", *, classic: str, mod_of: Callable[[str], Optional[str]], providers: Optional[dict] = None) -> dict:
    """`keys`: the new tasks on the card, in its order. -> {"rows", "inUse", "restIdle", "restSaved", "stamp", "keepAnswering"}.
    A row: {"key", "name", "mod", "uses", "will", "edit", "mpEntries", "lost", "own", "save", "setInRouting", "viaDialogue", "today", "ownSaved"}. `own` is the answer from the task's own choice
    (kept, or the one the save would make: `save` true); with `own` null the answer is `restSaved` when any ticked row has `save`, else `restIdle`. For a task SkyrimNet answers
    through Dialogue's name (`viaDialogue`), `today` is Dialogue's answer; null there means today's is `restIdle`. `ownSaved`: a choice saved under the task itself (not a look-alike's)."""
    tc = ports.tc
    block = tc.p.load_block()
    groups = tc.p.groups()
    rows = []
    for key in keys:
        t = _task_for(setup, key)
        if t is None:
            continue
        edit = si.own_name_edit(t)
        via = si.answered_as_dialogue(t)
        names = [m["name"] for m in t["models"]]
        mine = si._own_name_idxs(t) if edit == "partial" else []
        ours = routing.quick_switch_name(key)
        will = None
        if edit:
            will = [{"name": ours if i in mine else n, "ours": i in mine} for i, n in enumerate(names)] if edit == "partial" else [{"name": ours, "ours": True}]
        # (a task answered as Dialogue is on its own today: only its own mark counts, never a look-alike's)
        locked = key in routing_store.locked_keys(block) if via else tc.locked(key, block)
        today = _answer(ports, (block.get("routes") or {}).get("dialogue")) if via else None
        own, save = _answer(ports, (block.get("routes") or {}).get(key)), False          # a choice the player made for this very task is kept
        own_saved = own is not None
        as_dialogue = via and not locked and own is None          # no choice of its own: it starts with Dialogue's
        if as_dialogue:
            own = today
            save, alone = own is not None, own is None
        else:
            if own is None and not locked and edit:
                res = si._resolve_task(t, ports)          # else its current model, by the same matching the first-time setup uses
                if res.get("ok"):
                    own, save = _answer(ports, {"ais": res["ais"], "how": res["how"]}), True
            # A task that never came through MultiProxy (no MultiProxy entry) starts with nothing but Everything else: the save stops the look-alike copy below for it. One that already
            # came through MultiProxy, or is Set in Routing with a look-alike, goes on being answered as it was: it starts with that choice once asked for by name (_copy_split_routes).
            alone = own is None and edit == "whole" and not locked
            if own is None and not alone:
                own = _answer(ports, tc._route_of(key, block, groups))
        rows.append({"key": key, "name": key, "mod": mod_of(key), "uses": {"models": names, "rotation": t["rotation"]}, "will": will, "edit": edit,
                     "mpEntries": [names[i] for i in mine] if len(mine) > 1 else [], "lost": (t.get("lostSettings") or []) if edit in ("combine", "whole") else [],
                     "own": own, "save": save, "alone": alone, "setInRouting": locked, "asDialogue": as_dialogue, "viaDialogue": via, "today": today, "ownSaved": own_saved})
    in_use = routing.quick_switch_in_use(block)
    everything = block.get(EVERYTHING_ELSE)
    relying = [t["key"] for t in setup.tasks if any(routing.is_reserved(m["name"]) for m in t["models"]) and not tc._route_of(t["key"], block, groups)]
    relying = relying or [r["key"] for r in rows if r["asDialogue"] and r["alone"]]
    keep = bool(not in_use and not everything and relying and classic)          # these are answered by the usual order today, and would be refused after the first saved choice
    fallback = {"ais": [classic], "how": "order"} if classic else None
    rest_idle = _answer(ports, everything, True) or (None if in_use else _answer(ports, fallback))
    rest_saved = _answer(ports, everything, True) or (_answer(ports, fallback, True) if keep else None)
    seen = [setup.fingerprint, [[r["key"], r["will"], r["uses"], (r["own"] or {}).get("ais"), (r["own"] or {}).get("how"), r["save"], r["setInRouting"],
                                 (r["today"] or {}).get("ais"), (r["today"] or {}).get("how")] for r in rows],
            [(a or {}).get("ais") for a in (rest_idle, rest_saved)], keep, [((providers or {}).get(k) or {}).get("id") for k in ("chat", "decisions")]]
    stamp = hashlib.sha1(json.dumps(seen, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]
    return {"rows": rows, "inUse": in_use, "restIdle": rest_idle, "restSaved": rest_saved, "keepAnswering": keep, "stamp": stamp}


# ---- saving --------------------------------------------------------------------------------------------------------------------------------------------------

def _start_as_dialogue(block: dict, key: str, routed: bool) -> None:
    """For a task with no choice of its own: Dialogue's per-task settings, and its Set in Routing mark when it was given Dialogue's route (`routed`). A task that has per-task
    settings of its own keeps them and takes none of Dialogue's (the three kinds go together: one kind of Dialogue's could hide another of the task's). Changes `block`."""
    parts = ("task_settings", "overrides", "tested")
    mine = any((block.get(p) or {}).get(key) for p in parts)
    if not mine:
        for part in parts:
            if "dialogue" in (block.get(part) or {}):
                block[part] = {**block[part], key: copy.deepcopy(block[part]["dialogue"])}
    if routed:
        block["set_in_routing"] = list(block.get("set_in_routing") or [])
        if not mine:
            routing_store.carry_to_split_task(block, "dialogue", key)
        elif "dialogue" in block["set_in_routing"]:
            block["set_in_routing"].append(key)


async def save(setup: "si.Setup", keys: list, ticked: list, name, stamp: str, ports: "si.Ports", out_root: str, *, classic: str, mod_of: Callable[[str], Optional[str]],
               undo_words: str = "undo", providers: Optional[dict] = None) -> dict:
    """Make the preset and save MultiProxy's own choices for the ticked tasks, or nothing at all. The caller holds the one-change-at-a-time lock and has just read `setup` afresh.
    Refused: stale | nothing | bad-name | not-connected | format | no-import. -> {"ok", "folder", "file", "listed", "saved": [the tasks given a choice]}."""
    got = review(setup, keys, ports, classic=classic, mod_of=mod_of, providers=providers)
    if not stamp or stamp != got["stamp"]:
        raise Refused("stale", WORDS["stale"])
    if setup.import_button is False:
        raise Refused("no-import", WORDS["noImport"])
    wanted = set(ticked or [])
    rows = [r for r in got["rows"] if r["key"] in wanted and r["edit"]]
    if not rows:
        raise Refused("nothing", WORDS["nothing"])
    preset_dir = os.path.join(out_root, si.PRESET_FOLDER)
    clean = check_name(name, preset_dir, setup.folder)
    before = ports.tc.picture()          # (taken before anything is written: a change made meanwhile is refused as stale by apply_picture)
    try:
        made = si.build_task_preset(setup, [_task_for(setup, r["key"]) for r in rows], clean, out_root, providers=providers)
    except si.NameTaken:
        raise Refused("bad-name", WORDS["nameUsed"])
    saved = [r["key"] for r in rows if r["save"]]
    as_dialogue = [r for r in rows if r["asDialogue"]]
    if saved:
        routes = json.loads(json.dumps(before["routes"]))
        for r in rows:
            if r["save"]:          # (Dialogue's whole route, its slow limit too)
                routes[r["key"]] = copy.deepcopy(before["routes"]["dialogue"]) if r["asDialogue"] else {"ais": r["own"]["ais"], "how": r["own"]["how"], "slow_limit_s": None}
        picture = {**before, "routes": routes}
        if got["keepAnswering"]:
            picture[EVERYTHING_ELSE] = {"ais": [classic], "how": "order", "slow_limit_s": None}
        try:
            await ports.tc.apply_picture(picture, stamp=ports.tc.stamp_of(before), what=WORDS[undo_words].format(name=clean))
        except Exception:
            os.unlink(os.path.join(made["folder"], made["file"]))          # the file this call has just made: the choices did not save, so nothing is saved
            raise
    # "a task that has just left its group starts with the group's route" is already done for these: with nothing (Everything else answers them), with Dialogue's, or with their own
    started = [r["key"] for r in rows if r["alone"] or r["viaDialogue"]]
    if started:
        block = ports.tc.p.load_block()
        for r in as_dialogue:
            _start_as_dialogue(block, r["key"], r["save"])
        ports.tc.p.save_block({**block, "split_copied": list(dict.fromkeys(list(block.get("split_copied") or []) + started))})
    return {"ok": True, "folder": made["folder"], "file": made["file"], "listed": preset_flag.preset_id(made["file"]), "saved": saved, "fixedProviderIds": made.get("fixedProviderIds", 0), "decisions": made.get("decisions")}
