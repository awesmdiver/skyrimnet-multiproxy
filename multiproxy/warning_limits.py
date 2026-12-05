"""Warning limits with three scopes (2026-11-21): what counts as quick or slow, for one model, for one kind of service, or for all.

The limits used to be ONE set per kind of task (dialogue, gamemaster, vision, background): two numbers each ("good under", "slow over") for the full reply and for the wait before the first
word. A player can now also keep a limit just for one model, or for every model of one kind (Text, Voice, Decisions, any later kind). `resolve` is the ONE place that says which limit is
in force for a service, in this order:

    1. this model's own limit            (scope "model")
    2. its kind's limit                  (scope "kind")
    3. the per-task-kind set the player already had, or its built-in default   (scope "all")

An override holds either or both of `full` (the whole reply) and `starts` (the wait for the first word); one that is missing falls through to the next level on its own. Overrides are saved
in config.json under `speed_limit_overrides`; a file from before this has none and reads exactly as it did. Nothing from MultiProxy is imported here (tests use it on its own).
"""
import copy
import math
from typing import Optional

CATEGORIES = ("dialogue", "gamemaster", "vision", "background")
SCOPES = ("model", "kind", "all")
MAX_SECONDS = 86400.0          # a day: any bigger number is a typing slip, not a limit
MAX_KEY_LENGTH = 200
MAX_ENTRIES = 500            # per level (models, kinds)
_LABEL_CATEGORY = {"Dialogue": "dialogue", "GameMaster": "gamemaster", "Game Master": "gamemaster", "Vision": "vision"}


def category_for(job_labels) -> Optional[str]:
    """The task kind a service mainly works for, from the role labels saved with its replies (None when it has none)."""
    labels = list(job_labels or [])
    for want in ("dialogue", "gamemaster", "vision"):
        if any(_LABEL_CATEGORY.get(label) == want for label in labels):
            return want
    return "background" if labels else None


def empty() -> dict:
    return {"models": {}, "kinds": {}}


def clean_bounds(value, label: str = "") -> Optional[dict]:
    """{"good", "slow"} as floats, None for nothing, or ValueError saying what is wrong."""
    if value is None:
        return None
    try:
        good, slow = float(value["good"]), float(value["slow"])
    except (KeyError, TypeError, ValueError):
        raise ValueError(f"Check threshold limits · Check the {label}limits.")
    if not (math.isfinite(good) and math.isfinite(slow)) or good < 0 or slow < 0 or slow < good or slow > MAX_SECONDS:
        raise ValueError(f"Invalid threshold order · {label.capitalize()}slow must be at least as high as good, and both must be 0 or higher.")
    return {"good": good, "slow": slow}


def normalise(raw) -> dict:
    """The saved overrides, made safe to read: anything not in the shape is dropped (an old or hand-edited file never breaks a page)."""
    out = empty()
    if not isinstance(raw, dict):
        return out
    for level in ("models", "kinds"):
        for key, entry in (raw.get(level) or {}).items() if isinstance(raw.get(level), dict) else []:
            if not isinstance(entry, dict) or len(str(key)) > MAX_KEY_LENGTH or len(out[level]) >= MAX_ENTRIES:
                continue                 # (a saved bad value is ignored, so the editor still loads and the default applies)
            kept = {}
            for part in ("full", "starts"):
                try:
                    b = clean_bounds(entry.get(part))
                except ValueError:
                    b = None
                if b:
                    kept[part] = b
            if kept:
                out[level][str(key)] = kept
    return out


def resolve(overrides: dict, task_full: dict, task_starts: dict, entry_id: str, kind: str, category: Optional[str]) -> dict:
    """The limits in force for one service: {"full": {good, slow} or None, "starts": ..., "scope": "model" | "kind" | "all", "fullScope", "startsScope"}. `scope` is the broadest-first
    answer a person cares about: "model" if the service has its own limit (either part), else "kind" if its kind has one, else "all"."""
    ov = normalise(overrides)
    levels = (("model", ov["models"].get(entry_id) or {}), ("kind", ov["kinds"].get(str(kind or "").lower()) or {}))
    out: dict = {}
    for part, sets in (("full", task_full), ("starts", task_starts)):
        found, scope = None, "all"
        for name, entry in levels:
            if entry.get(part):
                found, scope = dict(entry[part]), name
                break
        if found is None:
            found = dict((sets or {}).get(category)) if category and (sets or {}).get(category) else None
        out[part] = found
        out[part + "Scope"] = scope
    out["scope"] = "model" if "model" in (out["fullScope"], out["startsScope"]) else ("kind" if "kind" in (out["fullScope"], out["startsScope"]) else "all")
    return out


def is_slow(limits: dict, typical_full: Optional[float]) -> bool:
    """Is a typical whole-reply time past this service's "slow" limit? (No limit, or no figure: not slow.)"""
    full = (limits or {}).get("full")
    return bool(full) and typical_full is not None and typical_full > full["slow"]


def set_override(overrides: dict, scope: str, key: str, full, starts) -> dict:
    """A new overrides dict with this scope's limits set; both parts empty removes the override (the broader limit applies again). Raises ValueError for bad numbers or scope."""
    if scope not in ("model", "kind"):
        raise ValueError("Invalid scope · Scope must be `model` or `kind`.")
    if not key or len(key) > MAX_KEY_LENGTH:
        raise ValueError("Selection needed")
    new = copy.deepcopy(normalise(overrides))
    level = "models" if scope == "model" else "kinds"
    key = str(key) if scope == "model" else str(key).lower()
    entry = {}
    for part, v in (("full", full), ("starts", starts)):
        b = clean_bounds(v, "'whole reply' " if part == "full" else "'wait for response' ")
        if b:
            entry[part] = b
    if entry:
        if key not in new[level] and len(new[level]) >= MAX_ENTRIES:
            raise ValueError("Too many saved limits · Remove one saved limit before adding another.")
        new[level][key] = entry
    else:
        new[level].pop(key, None)
    return new
