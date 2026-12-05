"""What Routing's Advanced pages show (Routing 5.0 step 5, design/routing-5-0-spec.md section 7): the Task settings columns, which tasks have changed settings, and the "When a
service is full" boxes with each service's own order. Pure: multiproxy.py hands in what is true now. Nothing here draws or saves.
"""
from typing import Callable, Optional

import fine_tune
import routing
import routing_store

MORE_FIELDS = ("top_p", "top_k", "frequency_penalty", "presence_penalty")          # under "More settings"; the rest of fine_tune.FIELDS are shown first


def field_specs() -> list:
    return [{"name": n, "plain": plain, "kind": kind, "min": lo, "max": hi, "more": n in MORE_FIELDS} for n, plain, kind, lo, hi in fine_tune.FIELDS]


def bad_value_words(name: str) -> str:
    """What is said when a typed value is not one the setting can take."""
    spec = next(s for s in field_specs() if s["name"] == name)
    if spec["kind"] == "onoff":
        return f"Invalid setting value · Choose **On** or **Off** for `{spec['plain']}`."
    lo, hi = (f"{v:g}" for v in (spec["min"], spec["max"]))
    return f"Number out of range · `{spec['plain']}` needs a number from {lo} to {hi}."


def bad_setting(task_settings) -> Optional[str]:
    """The words for the first value in {service: {setting: value}} that would be silently dropped when saved, or None."""
    if not isinstance(task_settings, dict):
        return None
    for entry in task_settings.values():
        for name, value in (entry.items() if isinstance(entry, dict) else []):
            if name in fine_tune.FIELD_NAMES and fine_tune.clean_value(name, value) is None:
                return bad_value_words(name)
    return None


def columns(block: dict, keys, ais, facts: Callable, expand: Callable) -> list:
    """One column per service in the flow, in the flow's order: {"service", "positions" (places in the flow, from 0), "ais", "fields" it takes, "keeps" (Keep loaded means
    something there), "tested_there" (tested settings can exist), "values" (what is saved and applies to it now; {} is SkyrimNet's setting everywhere)}."""
    out = []
    for service, row in routing_store.flow_services(ais, facts, expand).items():
        f = row["facts"]
        out.append({"service": service, "positions": [p - 1 for p in row["positions"]], "ais": row["ais"], "fields": [n for n in fine_tune.FIELD_NAMES if n in f.fields],
                    "keeps": f.keeps, "tested_there": f.tested, "values": routing_store.effective_settings(block, keys, f)})
    return out


def old_settings(block: dict, keys) -> dict:
    """The one-for-all settings of a task as 4.x saved them ({} when it has none)."""
    return routing_store._old_settings(block, keys)


def changed(block: dict, keys, facts: Callable, expand: Callable) -> bool:
    """Whether a task has any task setting of its own that is not SkyrimNet's (the dot beside it in the task list)."""
    route = routing_store.entry_route(block, keys)
    if not route:
        return bool(old_settings(block, keys))
    return any(c["values"] for c in columns(block, keys, route.get("ais"), facts, expand))


def keep_default(block: dict, flow: list, name: str, is_this: Callable) -> bool:
    """What "Keep loaded" says for a task that has saved no choice: today's rule. The task's first model is kept loaded unless the player switched that model off; its other
    models are not kept by this task. `name`: the Ollama model's full name; `is_this(ai)`: whether a model of the flow is it."""
    off = {x if ":" in x else x + ":latest" for x in block.get("keep_loaded_off") or []}
    return bool(flow) and is_this(flow[0]) and name not in off


# ---- When a service is full -------------------------------------------------------------------------------------------------------------------------------------

def service_rows(block: dict, service: str, users: list) -> list:
    """The rows of one service's box, first in line first. `users`: [{"id", "keys", "name", "positions" (places in its flow where it uses the service, from 0), "via": "own",
    "everything_else" or "skyrimnet"}]. The order is the service's own, else the one every service started from; a task not in it joins at the end in the default order."""
    shown = [k for u in users for k in u["keys"]]
    order = routing_store.order_for_service(block, service, shown)
    where = {k: i for i, k in enumerate(order)}
    return sorted(users, key=lambda u: (min((where[k] for k in u["keys"] if k in where), default=len(order)), u["name"].lower()))


def reordered(block: dict, service: str, task_keys: list) -> list:
    """The service's whole order after the rows of its box were put in the order `task_keys` (each row's keys together). Tasks that are in the order but not in the box now
    keep their places: only the places the shown tasks held are filled again, in the new order."""
    new = list(dict.fromkeys(task_keys))
    base = routing_store.order_for_service(block, service, new)
    base = base + [k for k in new if k not in base]
    moving = iter(new)
    return [next(moving) if k in set(new) else k for k in base]


def put_service_order(block: dict, service: str, order: Optional[list], version) -> dict:
    """Set one service's own order to exactly `order`, or (None) remove it, so the service follows the shared starting order again. Raises task_choices.Refused ("stale")."""
    if order is None:
        if not version or version != routing_store.order_version(block, service):
            raise routing_store.Refused("stale", routing_store.STALE_WORDS)
        out = {**block, "service_order": {s: v for s, v in (block.get("service_order") or {}).items() if s != service}}
        return routing.clean_settings(out)
    cleared = {**block, "service_order": {**(block.get("service_order") or {}), service: []}}
    if not version or version != routing_store.order_version(block, service):
        raise routing_store.Refused("stale", routing_store.STALE_WORDS)
    return routing_store.save_service_order(cleared, service, order, version=routing_store.order_version(cleared, service))
