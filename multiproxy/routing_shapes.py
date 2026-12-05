"""The saved shapes Routing 5.0 adds to the `routing` block of the settings (design/routing-5-0-spec.md), and how each is made safe when read. Pure: nothing from MultiProxy or
routing.py is imported, so routing.clean_settings can use it. The calls that read and save them are in routing_store.py; the move from 4.x is routing_move.py.

New fields, next to the 4.x ones (`routes`, `everything_else`, `overrides`, `tested`, `priority`, ...):

    "format": 5                                  the shape's version; present once the 4.x settings were moved (or the block was new)
    "set_in_routing": ["memory", "everything_else"]   tasks saved on the Routing pages or by a Routing preset (only those with a route)
    "task_settings": {task: {service: {temperature, max_tokens, thinking, top_p, top_k, frequency_penalty, presence_penalty, "tested": {switch: bool}, "keep_loaded": bool}}}
    "service_order": {service: [task, ...]}      a service's own waiting order; a service with none follows `priority` (or the default)
    "rules_notice": [task, ...]                  tasks to name in the one-time "Free ones first / Cheapest first are gone" notice, until the player closes it

A `service` is what routing_store.Facts.service says: a provider id ("glm", "ollama", "local", ...) or "pc:<device>" for a model on another device.
"""
import re
from typing import Any

import fine_tune
import tested_settings

FORMAT = 5
EVERYTHING_ELSE = "everything_else"
REMOVED_HOWS = ("free", "cheapest")           # "Free ones first" and "Cheapest first": both become "order" with the list as it is
SERVER_FIELDS = ("format", "set_in_routing", "task_settings", "service_order", "rules_notice")      # only MultiProxy writes these: a page that sends the whole block never does
_KEY = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")
_SERVICE = re.compile(r"^[^\x00-\x1f]{1,128}$")


def clean_keys(raw: Any) -> list:
    """The task keys in a list, each once, in order."""
    return list(dict.fromkeys(k for k in (raw if isinstance(raw, list) else []) if isinstance(k, str) and _KEY.match(k)))


def clean_entry(raw: Any) -> dict:
    """One service's saved settings for one task, with only known settings and sensible values; {} when it holds none."""
    if not isinstance(raw, dict):
        return {}
    out = dict(fine_tune.clean_overrides({"x": raw}).get("x") or {})
    tested = tested_settings.clean_switches({"x": raw.get("tested")}).get("x")
    if tested:
        out["tested"] = tested
    if isinstance(raw.get("keep_loaded"), bool):
        out["keep_loaded"] = raw["keep_loaded"]
    return out


def clean_task_settings(raw: Any) -> dict:
    out: dict = {}
    for key, per in (raw.items() if isinstance(raw, dict) else []):
        if not isinstance(key, str) or not _KEY.match(key) or not isinstance(per, dict):
            continue
        kept = {s: clean_entry(v) for s, v in per.items() if isinstance(s, str) and _SERVICE.match(s)}
        kept = {s: v for s, v in kept.items() if v}
        if kept:
            out[key] = kept
    return out


def clean_service_order(raw: Any) -> dict:
    out: dict = {}
    for service, order in (raw.items() if isinstance(raw, dict) else []):
        if isinstance(service, str) and _SERVICE.match(service):
            keys = clean_keys(order)
            if keys:
                out[service] = keys
    return out


def removed_rule_keys(raw: Any) -> list:
    """The tasks of a saved block (or of a preset's picture) whose rule is one that is gone."""
    if not isinstance(raw, dict):
        return []
    routes = raw.get("routes") if isinstance(raw.get("routes"), dict) else {}
    pairs = list(routes.items()) + [(EVERYTHING_ELSE, raw.get(EVERYTHING_ELSE))]
    return clean_keys([k for k, r in pairs if isinstance(r, dict) and r.get("how") in REMOVED_HOWS and r.get("ais")])


def clean_new_fields(raw: Any, routed: set) -> dict:
    """The new fields of the saved block `raw`; `routed` names the tasks that have a route once cleaned. A rule that is gone is added to the notice here, the one place every
    saved block goes through (settings, presets, Undo, a loaded setup file), so no way of bringing one back can lose it silently. A brand-new block is already the new shape;
    a 4.x block gets `format` only from the move (routing_move.py), so a move that failed is tried again."""
    raw = raw if isinstance(raw, dict) else {}
    out = {
        "set_in_routing": [k for k in clean_keys(raw.get("set_in_routing")) if k in routed],
        "task_settings": clean_task_settings(raw.get("task_settings")),
        "service_order": clean_service_order(raw.get("service_order")),
        "rules_notice": clean_keys(clean_keys(raw.get("rules_notice")) + removed_rule_keys(raw)),
    }
    version = raw.get("format")
    if not raw or (isinstance(version, int) and not isinstance(version, bool) and version >= FORMAT):
        out["format"] = version if raw else FORMAT
    return out
