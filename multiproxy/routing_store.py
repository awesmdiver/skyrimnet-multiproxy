"""Routing 5.0's saved setups (design/routing-5-0-spec.md, step 1): task identity, a task's setup and its save, task settings per task and service, each service's waiting order,
and where Routing presets are kept. Saved data only: nothing here chooses a model or changes how a request is answered. The shapes are described in routing_shapes.py.

Every call takes a cleaned `routing` block (routing.clean_settings) and the ones that change it return a new block; the caller saves it in one write, so a save is all of it
or none of it. MultiProxy's side (what a service is, which settings it takes) is handed in as `facts(ai) -> Facts`.
"""
import copy
import hashlib
import json
import os
import threading
import time
import uuid
from collections import Counter
from dataclasses import dataclass
from typing import Callable, Optional

import fine_tune
import one_settings
import readable_json
import routing
import routing_shapes
import tested_settings
from task_choices import LIST_TWICE_WORDS, STALE_WORDS, Refused

EE = routing_shapes.EVERYTHING_ELSE
MAX_ADD = 5                       # the most models a task may have when one is added; a longer saved list is never cut
TOO_MANY_WORDS = "Model limit reached · A task can have up to 5 models. Remove one before adding another."          # (Gemini, 2026-12-04)
NO_MODEL_WORDS = "Model needed · Choose at least one model."
BAD_MODEL_WORDS = "Model needed · Choose a model from the list."
BAD_RULE_WORDS = "Usage mode needed · Choose how the models are used."


@dataclass(frozen=True)
class Facts:
    """What MultiProxy knows about one model's service."""
    service: str                          # "glm", "ollama", "local", ..., or "pc:<device>"
    fields: frozenset = frozenset()       # the fine-tune settings it takes (fine_tune.FIELD_NAMES)
    tested: bool = False                  # tested settings can exist there
    keeps: bool = False                   # "Keep loaded" means something there (this PC's Ollama)


def _hash(value) -> str:
    return hashlib.sha1(json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")).hexdigest()[:16]


def _expand_default(entry: str) -> list:
    return [m.strip() for m in entry.split(",") if m.strip()]


def expanded(ais, expand: Callable[[str], list] = _expand_default) -> list:
    """The models of a saved list after its comma lists are opened (a model named twice stays twice)."""
    return [a for entry in ais or [] for a in (expand(entry) if "," in entry else [entry])]


# ---- which tasks ------------------------------------------------------------------------------------------------------------------------------------------

def is_task_key(key) -> bool:
    """A task Routing handles: not Decisions (its own tab), not "other", not a pair of tasks that could not be told apart in one request."""
    return isinstance(key, str) and bool(routing.JOB_KEY.match(key)) and key not in ("decisions", routing.OTHER, "voice")


def keys_for(task: str, groups) -> list:
    """The keys one entry stands for: the tasks that cannot be told apart from `task`, else just `task`. The keys are the stable identity; what is saved is saved under each."""
    if task == EE:
        return [EE]
    return list(next((g for g in groups if task in g), None) or [task])


def one_setup(block: dict, keys) -> bool:
    """Whether these tasks can be one entry: those with anything saved (models, rule, slow limit, task settings) all saved the same."""
    found = [d for d in (_task_data(block, k)[:4] for k in keys) if any(d)]
    return all(d == found[0] for d in found)


def with_unsure(groups: list, unsure: list, block: dict, named=()) -> list:
    """`groups` (worked out from SkyrimNet's settings) with Dialogue and Combat joined into one entry when a plain request really arrived that could be either, unless one of
    them has arrived by its own name, or their saved setups differ (then they stay two entries and such a request is answered as one with no task of its own). Only this
    pair is ever joined: any other doubt comes from one prompt's wording, which is no reason to join tasks."""
    pair = set(routing.DIALOGUE_GROUP)
    if frozenset(pair) not in unsure or pair & set(named):
        return groups
    touching = [g for g in groups if pair & set(g)]
    joined = pair.union(*touching)
    if any(pair <= set(g) for g in groups) or not one_setup(block, joined):
        return groups
    return [g for g in groups if g not in touching] + [sorted(joined, key=routing.order_of)]


def saved_keys(block: dict) -> list:
    """Every task that has something saved: a route, task settings, or 4.x per-task settings."""
    keys = list(block.get("routes") or {}) + list(block.get("task_settings") or {}) + list(block.get("overrides") or {}) + list(block.get("tested") or {})
    return [k for k in dict.fromkeys(keys) if k != EE and is_task_key(k)]


def task_entries(active, block: dict, groups) -> list:
    """[{"id", "keys", "away"}]: every task once (tasks that cannot be told apart as one entry naming them all), then Everything else. `active`: the tasks there now (SkyrimNet's
    own list and those seen asking); empty means that cannot be told. A task with a saved setup that is not among them is `away`: its setup is kept, it is just not active."""
    active = [k for k in dict.fromkeys(active) if is_task_key(k)]
    keys = active + [k for k in saved_keys(block) if k not in active]
    order = {k: i for i, k in enumerate(keys)}
    out, done = [], set()
    for k in sorted(keys, key=lambda k: (routing.order_of(k), order[k])):
        if k in done:
            continue
        members = [m for m in keys_for(k, groups) if m in order or any(m in g for g in groups)]
        done.update(members)
        out.append({"id": members[0], "keys": members, "away": bool(active) and not any(m in active for m in members)})
    return out + [{"id": EE, "keys": [EE], "away": False}]


# ---- a task's setup -----------------------------------------------------------------------------------------------------------------------------------------

def route_of(block: dict, key: str) -> Optional[dict]:
    return block.get(EE) if key == EE else (block.get("routes") or {}).get(key)


# ---- the Quick Switch lock (spec 8) ------------------------------------------------------------------------------------------------------------------------

def locked_keys(block: dict) -> set:
    """The tasks set in Routing ("everything_else" among them when it is)."""
    return set(block.get("set_in_routing") or [])


def _task_data(block: dict, key: str) -> list:
    return [route_of(block, key), (block.get("overrides") or {}).get(key), (block.get("tested") or {}).get(key), (block.get("task_settings") or {}).get(key), key in locked_keys(block)]


def put_task(block: dict, key: str, data: list) -> None:
    """Put one task's saved setup (as `take_task` gave it) into `block`, in place."""
    route, overrides, tested, settings, marked = copy.deepcopy(data)
    if key == EE:
        block[EE] = route
    elif route:
        block.setdefault("routes", {})[key] = route
    else:
        (block.get("routes") or {}).pop(key, None)
    for name, value in (("overrides", overrides), ("tested", tested), ("task_settings", settings)):
        if value:
            block.setdefault(name, {})[key] = value
        else:
            (block.get(name) or {}).pop(key, None)
    marks = [k for k in block.get("set_in_routing") or [] if k != key]
    block["set_in_routing"] = marks + ([key] if marked and route else [])


def take_task(block: dict, key: str) -> list:
    return copy.deepcopy(_task_data(block, key))


def keep_locked(current: dict, new: dict) -> tuple:
    """(`new` with every task that is set in Routing left exactly as `current` has it, the tasks `new` would have changed). What every other way of writing the saved settings goes
    through: only a save on the Routing pages (save_setup) or a Routing preset changes such a task. `new` is not changed."""
    out = copy.deepcopy(new)
    touched = []
    for k in sorted(locked_keys(current)):
        now, want = _task_data(current, k), _task_data(new, k)
        if now[:3] != want[:3]:                   # its route or its 4.x per-task settings would change
            touched.append(k)
        put_task(out, k, now)
    return out, touched


def unlock(block: dict, keys) -> dict:
    """`block` with these tasks no longer set in Routing and their per-service settings removed: used when the player chose to replace them (a loaded setup file, Import from
    SkyrimNet). Their routes stay until the caller writes the new ones."""
    out = copy.deepcopy(block)
    out["set_in_routing"] = [k for k in out.get("set_in_routing") or [] if k not in set(keys)]
    for k in keys:
        (out.get("task_settings") or {}).pop(k, None)
    return out


# ---- Keep loaded: a model is kept loaded if any task ticks it (spec 7) ---------------------------------------------------------------------------------------

def keep_loaded(block: dict, name_of_ollama: Callable[[str], Optional[str]], expand=_expand_default) -> tuple:
    """(the Ollama models to look after, those among them nobody ticks). `name_of_ollama(ai)`: the engine's name of a local Ollama model, None for any other model.

    A task set in Routing that saved a "Keep loaded" choice for its Ollama column ticks, or does not tick, every Ollama model in its flow. Every other task keeps the 4.x rule:
    it ticks its first choice unless the player switched that model off (`keep_loaded_off`); Everything else had no part in that rule. With no choice saved anywhere this is
    exactly the 4.x rule."""
    def full(n: str) -> str:
        return n if ":" in n else n + ":latest"
    off_list = {full(x) for x in block.get("keep_loaded_off") or []}
    seen: dict = {}                      # model -> ticked by any task
    pairs = list((block.get("routes") or {}).items()) + [(EE, block.get(EE))]
    for key, route in pairs:
        if not route:
            continue
        flow = routing.flow_of(route, lambda e: expand(e) if "," in e else [e])
        choice = None
        if is_set_in_routing(block, [key]):
            choice = (((block.get("task_settings") or {}).get(key) or {}).get("ollama") or {}).get("keep_loaded")
        if choice is not None:
            for ai in flow:
                n = name_of_ollama(ai)
                if n:
                    seen[full(n)] = seen.get(full(n), False) or choice
        elif key != EE and flow:
            n = name_of_ollama(flow[0])
            if n:
                seen[full(n)] = seen.get(full(n), False) or full(n) not in off_list
    return list(seen), {m for m, ticked in seen.items() if not ticked}


def entry_route(block: dict, keys) -> Optional[dict]:
    """The route of an entry: the first of its keys that has one (the rule the engine uses)."""
    return next((r for r in (route_of(block, k) for k in keys) if r), None)


def is_set_in_routing(block: dict, keys) -> bool:
    return any(k in (block.get("set_in_routing") or []) for k in keys)


def _stored(block: dict, keys) -> dict:
    """{service: entry} saved for an entry: its first key that has any."""
    return next((copy.deepcopy(per) for per in ((block.get("task_settings") or {}).get(k) for k in keys) if per), {})


def setup_version(block: dict, keys) -> str:
    """The version of one entry's saved setup. It is made from what is saved, so every way of changing it moves it on (another tab, Quick Switch, a preset, an import)."""
    return _hash([[k, route_of(block, k), k in (block.get("set_in_routing") or []), (block.get("task_settings") or {}).get(k),
                   (block.get("overrides") or {}).get(k), (block.get("tested") or {}).get(k)] for k in keys])


def setup_of(block: dict, keys) -> dict:
    """One entry's saved setup, with the version a save of it must carry."""
    r = entry_route(block, keys)
    return {"keys": list(keys), "hasRoute": bool(r), "ais": list((r or {}).get("ais") or []), "how": (r or {}).get("how", "order"), "slow_limit_s": (r or {}).get("slow_limit_s"),
            "setInRouting": is_set_in_routing(block, keys), "taskSettings": _stored(block, keys), "version": setup_version(block, keys)}


def flow_services(ais, facts: Callable[[str], Facts], expand: Callable[[str], list] = _expand_default) -> dict:
    """The services of a flow, in order: {service: {"facts": Facts, "positions": [1, 3], "ais": [...]}}. Two models on one service share one column."""
    out: dict = {}
    for i, ai in enumerate(expanded(ais, expand)):
        f = facts(ai)
        row = out.get(f.service)
        if row is None:
            out[f.service] = {"facts": f, "positions": [i + 1], "ais": [ai]}
        else:
            old = row["facts"]
            row["facts"] = Facts(f.service, old.fields | f.fields, old.tested or f.tested, old.keeps or f.keeps)
            row["positions"].append(i + 1)
            row["ais"].append(ai)
    return out


def _only_taken(entry: dict, f: Facts) -> dict:
    """The part of a service's entry that the service takes."""
    out = {n: v for n, v in entry.items() if n in fine_tune.FIELD_NAMES and n in f.fields}
    if f.tested and entry.get("tested"):
        out["tested"] = dict(entry["tested"])
    if f.keeps and "keep_loaded" in entry:
        out["keep_loaded"] = entry["keep_loaded"]
    return out


def _old_settings(block: dict, keys) -> dict:
    """The 4.x per-task settings of an entry, as one service entry (the first of the keys that has any, as the engine reads them)."""
    out = fine_tune.overrides_for(block, keys)
    switches = tested_settings.switches_for(block, keys)
    if switches:
        out["tested"] = switches
    return out


def effective_settings(block: dict, keys, f: Facts) -> dict:
    """What applies for one task on one service. Set in Routing: the service's own saved settings, nothing else ({} = SkyrimNet's setting everywhere). Not set in Routing: the
    4.x per-task settings still apply to any service that has none of its own, so changing a model in Quick Switch never drops them (a "keep_loaded" key that is absent keeps
    today's rule). A task that is not set in Routing has settings of its own per service only as copies of the 4.x ones, or from a loaded setup file that carried them (in which
    case it has no 4.x ones)."""
    if is_set_in_routing(block, keys):
        return _only_taken(_stored(block, keys).get(f.service) or {}, f)
    old = _old_settings(block, keys)
    if old:
        return _only_taken(old, f)
    return _only_taken(_stored(block, keys).get(f.service) or {}, f)


def copied_settings(block: dict, key: str, facts: Callable[[str], Facts], expand=_expand_default, groups=()) -> dict:
    """A task's own 4.x settings copied to every service in its flow that takes them: {service: entry}."""
    route = entry_route(block, [key]) or entry_route(block, keys_for(key, groups))
    old = _old_settings(block, [key])
    if not route or not old:
        return {}
    out = {s: _only_taken(old, row["facts"]) for s, row in flow_services(route["ais"], facts, expand).items()}
    return {s: v for s, v in out.items() if v}


def follow_old_settings(before: dict, after: dict, facts: Callable[[str], Facts], expand=_expand_default, groups=(), brought=()) -> dict:
    """After an older control changed 4.x per-task settings (the current Routing page, a loaded setup file): the copies of every task that is not set in Routing follow them,
    so what is saved per service never says something the task no longer does. `brought`: tasks whose settings per service came with a loaded setup file: left as loaded.
    `after` is changed and returned."""
    for k in dict.fromkeys(list(before.get("overrides") or {}) + list(before.get("tested") or {}) + list(after.get("overrides") or {}) + list(after.get("tested") or {})):
        if k in brought or is_set_in_routing(after, [k]) or all((before.get(s) or {}).get(k) == (after.get(s) or {}).get(k) for s in ("overrides", "tested")):
            continue
        copies = copied_settings(after, k, facts, expand, groups)
        if copies:
            after.setdefault("task_settings", {})[k] = copies
        else:
            (after.get("task_settings") or {}).pop(k, None)
    return after


def check_models(old_ais, new_ais, expand=_expand_default, resolve: Callable[[str], str] = lambda a: a) -> None:
    """The adding rules, on the models after names and comma lists are resolved: the same model cannot be added twice, and nothing is added past five. A list saved before these
    rules (longer, or with a model twice) can still be saved, reordered and shortened. Raises Refused."""
    old = Counter(resolve(a) for a in expanded(old_ais, expand))
    new = [resolve(a) for a in expanded(new_ais, expand)]
    added = {m: n for m, n in Counter(new).items() if n > old[m]}
    if any(n > 1 for n in added.values()):
        raise Refused("duplicate", LIST_TWICE_WORDS)
    if added and len(new) > MAX_ADD:
        raise Refused("too-many", TOO_MANY_WORDS)


def save_setup(block: dict, keys, *, version: Optional[str], ais, how: str, slow_limit_s=None, task_settings: Optional[dict] = None, facts: Callable[[str], Facts],
               expand=_expand_default, resolve: Callable[[str], str] = lambda a: a, copied: bool = False) -> dict:
    """A save on the new Routing pages: the models, the rule, the slow limit, the task settings and the "set in Routing" mark of one entry, together or (raising Refused) not at all.

    `keys`: every task of the entry (keys_for). `version`: what setup_of gave when the draft began; a saved setup that moved on since is refused ("stale").
    `task_settings`: {service: entry} for the services the draft shows; an empty entry means SkyrimNet's setting. A service left out keeps what applies to it now. A service no
    longer in the flow keeps its saved values, so adding it back restores them. The first save ends the 4.x per-task settings of these tasks. `copied`: the list is one that is
    already saved for another task (Copy flow), so it is taken whole: the adding rules are not about it."""
    keys = list(keys)
    if not version or version != setup_version(block, keys):
        raise Refused("stale", STALE_WORDS)
    if not isinstance(ais, list) or not all(isinstance(a, str) for a in ais):
        raise Refused("bad-choice", BAD_MODEL_WORDS)
    ais = [a.strip() for a in ais if a.strip()]
    if not ais:
        raise Refused("no-model", NO_MODEL_WORDS)
    if how not in routing.HOWS:
        raise Refused("bad-choice", BAD_RULE_WORDS)
    had = (entry_route(block, keys) or {}).get("ais") or []
    for a in expanded(ais, expand):
        if not copied and a not in expanded(had, expand) and (routing.is_reserved(a) or a.lower().startswith(routing.EXPLICIT_PREFIX)):
            raise Refused("bad-choice", BAD_MODEL_WORDS)
    if not copied:
        check_models(had, ais, expand, resolve)
    slow = float(slow_limit_s) if isinstance(slow_limit_s, (int, float)) and not isinstance(slow_limit_s, bool) and slow_limit_s > 0 else None
    given = task_settings if isinstance(task_settings, dict) else {}
    settings = _stored(block, keys)
    for service, row in flow_services(ais, facts, expand).items():
        entry = _only_taken(routing_shapes.clean_entry(given[service]), row["facts"]) if service in given else effective_settings(block, keys, row["facts"])
        if entry:
            settings[service] = entry
        else:
            settings.pop(service, None)
    out = copy.deepcopy(block)
    for k in keys:
        route = {"ais": list(ais), "how": how, "slow_limit_s": slow}
        if k == EE:
            out[EE] = route
        else:
            out.setdefault("routes", {})[k] = route
        if settings:
            out.setdefault("task_settings", {})[k] = copy.deepcopy(settings)
        else:
            (out.get("task_settings") or {}).pop(k, None)
        for old in ("overrides", "tested"):
            (out.get(old) or {}).pop(k, None)
    out["set_in_routing"] = list(out.get("set_in_routing") or []) + keys
    return routing.clean_settings(out)


# ---- Copy flow to other tasks, Switch back to Quick Switch, and their one-step Undo (spec 5 and 8) --------------------------------------------------------------

NOTHING_TO_COPY_WORDS = "No models to copy · This task has no saved models to copy."
NOT_LOCKED_WORDS = "Not Set in Routing · This task isn't Set in Routing."


def copy_flow(block: dict, source_keys, targets: list, *, facts: Callable[[str], Facts], expand=_expand_default, resolve: Callable[[str], str] = lambda a: a) -> dict:
    """The saved models, rule and slow limit of one entry, saved for every entry in `targets` ([keys]), all or nothing. Each target becomes set in Routing; its task settings stay
    what applies to it now on the services it keeps. The source's own task settings are not copied (spec 5)."""
    route = entry_route(block, source_keys)
    if not route:
        raise Refused("no-model", NOTHING_TO_COPY_WORDS)
    out = block
    for keys in targets:
        out = save_setup(out, keys, version=setup_version(out, keys), ais=list(route["ais"]), how=route.get("how", "order"), slow_limit_s=route.get("slow_limit_s"),
                         facts=facts, expand=expand, resolve=resolve, copied=True)
    return out


def switch_back(block: dict, keys, expand=_expand_default) -> dict:
    """An entry set in Routing goes back to Quick Switch: it keeps its first model with the plain order; the backups, the slow limit and the task settings are removed."""
    route = entry_route(block, keys)
    if not is_set_in_routing(block, keys) or not route:
        raise Refused("not-locked", NOT_LOCKED_WORDS)
    first = expanded(route.get("ais"), expand)[:1]
    out = unlock(block, keys)
    for k in keys:
        kept = {"ais": first, "how": "order", "slow_limit_s": None}
        if k == EE:
            out[EE] = kept
        else:
            out.setdefault("routes", {})[k] = kept
        for old in ("overrides", "tested"):
            (out.get(old) or {}).pop(k, None)
    return routing.clean_settings(out)


class UndoStep:
    """The one step of Undo for Switch back, Switch all back, Copy flow and a Routing preset, kept in a small file in the settings folder so a reload of the page does not lose it. It holds what
    each task had before, and the version each had right after: once any of them has been changed since, the step is no longer offered (undoing it would take that change back)."""

    def __init__(self, path: str):
        self.path = path

    def load(self) -> Optional[dict]:
        try:
            with open(self.path, encoding="utf-8") as f:
                raw = json.load(f)
        except (OSError, ValueError):
            return None
        ok = isinstance(raw, dict) and raw.get("id") and isinstance(raw.get("before"), dict) and isinstance(raw.get("after"), dict) and raw.get("before")
        return raw if ok else None

    def save(self, kind: str, tasks: list, before: dict, block: dict, extra: Optional[dict] = None) -> dict:
        """`before`: the saved block as it was; `block`: as it is now; `tasks`: the keys the step changed; `extra`: anything else the step keeps."""
        step = {**(extra or {}), "id": uuid.uuid4().hex[:12], "kind": kind, "keys": list(tasks), "before": {k: take_task(before, k) for k in tasks},
                "after": {k: setup_version(block, [k]) for k in tasks}}
        readable_json.write_private(self.path, step)
        return step

    def clear(self) -> None:
        try:
            os.remove(self.path)
        except OSError:
            pass

    def offered(self, block: dict) -> Optional[dict]:
        """The step, while every task it changed is still exactly as it left it."""
        step = self.load()
        if not step or any(setup_version(block, [k]) != v for k, v in step["after"].items()):
            return None
        return step

    def undo(self, block: dict, step_id: str) -> tuple:
        """(the block with every task of the step put back as it was, its keys). Raises Refused when there is nothing to undo or something changed since."""
        step = self.offered(block)
        if not step or step["id"] != step_id:
            raise Refused("stale", STALE_WORDS)
        out = copy.deepcopy(block)
        for k, data in step["before"].items():
            put_task(out, k, data)
        return routing.clean_settings(out), list(step["before"])


def carry_to_split_task(block: dict, source: str, key: str) -> None:
    """A task that left its group starts with the group's route (multiproxy._copy_split_routes); its mark and task settings are part of that setup. Changes `block`."""
    if source in (block.get("set_in_routing") or []):
        block.setdefault("set_in_routing", []).append(key)
    per = (block.get("task_settings") or {}).get(source)
    if per:
        block.setdefault("task_settings", {})[key] = copy.deepcopy(per)


# ---- each service's waiting order --------------------------------------------------------------------------------------------------------------------------

def order_for_service(block: dict, service: str, shown=()) -> list:
    """What goes first on one service. Its own saved order, with newcomers (`shown` tasks not in it) at the end in the default order; a service with none starts from the
    player's 4.x order, or the default when there never was one."""
    own = (block.get("service_order") or {}).get(service)
    if not own:
        return routing.priority_order(block, shown)
    return list(own) + [k for k in routing.priority_order({}, shown) if k in shown and k not in own]


def order_version(block: dict, service: str) -> str:
    own = (block.get("service_order") or {}).get(service)
    return _hash(["own", own] if own else ["shared", block.get("priority") or []])


def save_service_order(block: dict, service: str, order, *, version: Optional[str]) -> dict:
    """Save one service's order (only that service changes). Tasks saved in it before that `order` does not name keep a place at its end."""
    if not version or version != order_version(block, service):
        raise Refused("stale", STALE_WORDS)
    new = routing_shapes.clean_keys(order)
    if not new:
        raise Refused("bad-choice", BAD_RULE_WORDS)
    out = copy.deepcopy(block)
    out.setdefault("service_order", {})[service] = new + [k for k in (block.get("service_order") or {}).get(service, []) if k not in new]
    return routing.clean_settings(out)


def close_rules_notice(block: dict, keys) -> dict:
    """The player closed the notice that named `keys` (a task added to it since stays)."""
    out = copy.deepcopy(block)
    out["rules_notice"] = [k for k in out.get("rules_notice") or [] if k not in set(keys)]
    return out


# ---- Routing presets: their file (what is done with them is routing_presets.py) -------------------------------------------------------------------------------

PRESETS_FORMAT = 1


def clean_preset_task(raw) -> Optional[dict]:
    """One task in a Routing preset: {"ais", "how", "slow_limit_s", "task_settings"}. The list is never cut."""
    route = routing._clean_route(raw)
    if route is None:
        return None
    per = routing_shapes.clean_task_settings({"x": raw.get("task_settings")}).get("x") or {}
    return {**route, "task_settings": per}


def clean_preset(raw) -> Optional[dict]:
    if not isinstance(raw, dict) or not raw.get("id") or not str(raw.get("name") or "").strip() or not isinstance(raw.get("tasks"), dict):
        return None
    tasks = {k: clean_preset_task(v) for k, v in raw["tasks"].items() if k == EE or is_task_key(k)}
    tasks = {k: v for k, v in tasks.items() if v}
    names = {c["key"]: c["name"] for c in routing.clean_custom([{"key": k, "name": n} for k, n in (raw.get("custom") or {}).items()] if isinstance(raw.get("custom"), dict) else [])}
    tasks = {k: v for k, v in tasks.items() if not routing.is_custom(k) or k in names}          # (a custom route saved without its name can't be put back)
    out = {"id": str(raw["id"]), "name": str(raw["name"]).strip()[:40], "saved": raw.get("saved") or 0, "tasks": tasks}
    if any(routing.is_custom(k) for k in tasks):
        out["custom"] = {k: names[k] for k in tasks if routing.is_custom(k)}
    return out


class RoutingPresetBook:
    """`routing-presets.json` in the settings folder, kept apart from Quick Switch presets: {"format": 1, "presets": [...], "current": null or {"id": ...}}."""

    def __init__(self, path: str):
        self.path, self.lock = path, threading.RLock()

    def load(self) -> dict:
        try:
            raw = one_settings.load(self.path)
        except (OSError, ValueError):
            raw = None
        raw = raw if isinstance(raw, dict) else {}
        presets = [p for p in (clean_preset(x) for x in raw.get("presets") or []) if p]
        current = raw.get("current") if isinstance(raw.get("current"), dict) else None
        return {"format": PRESETS_FORMAT, "presets": presets, "current": current if current and any(p["id"] == current.get("id") for p in presets) else None}

    def save(self, data: dict) -> None:
        with self.lock:
            book = {"format": PRESETS_FORMAT, "presets": [p for p in (clean_preset(x) for x in data.get("presets") or []) if p], "current": data.get("current")}
            if not one_settings.save(self.path, book):
                readable_json.write_private(self.path, book)

    def add(self, name: str, tasks: dict, clock: Callable[[], float] = time.time) -> Optional[dict]:
        with self.lock:
            preset = clean_preset({"id": uuid.uuid4().hex[:12], "name": name, "saved": clock(), "tasks": tasks})
            if preset:
                data = self.load()
                data["presets"].append(preset)
                self.save(data)
            return preset
