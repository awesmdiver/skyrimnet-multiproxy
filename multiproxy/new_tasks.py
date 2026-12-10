"""A new SkyrimNet task appears: detect it and tell the player once (Welcome 3, 2026-11-22).

A mod (or a SkyrimNet update) can add a task after the player set MultiProxy up. MultiProxy compares SkyrimNet's own task list (read only, `skyrimnet_import.read_setup`, plus the tasks
SkyrimNet's files declare) with what it already knows, and **checks before it says anything**: a new task that already sends `multiproxy` (so it is answered through its own route or
Everything else) is simply learned, silently. Only a new task that SkyrimNet answers some other way needs the player's decision: MultiProxy makes a SkyrimNet preset that adds it
(new_tasks_preset.py), the player types its name in by hand, or leaves it. **Nothing is ever written into SkyrimNet's folders**: the player imports the preset.

What is remembered, per SkyrimNet setup (the folder it was read from), in `new-tasks.json` in MultiProxy's own settings folder:
A task whose only MultiProxy name is a **borrowed** one (plain `multiproxy`, Dialogue's name, or no list of its own while the default is on MultiProxy: SkyrimNet fills a task a
preset does not name this way) has no name of its own. It is never learned as "already set up", whatever it was seen to send, and `unnamed` lists every such task for the Quick Switch
button, with the ones on the card and the ones left.

  - `known`: the task keys MultiProxy has looked at. The first time a setup is looked at, everything it lists is taken as known (the welcome step covers the tasks that were already
    there; this is about tasks that APPEAR later), so a first look never produces a notice;
  - `asked`: the tasks on the card. One stays there until SkyrimNet sends it MultiProxy's name, or the player leaves it, whatever else MultiProxy learns about it meanwhile (a
    preset saves MultiProxy's choice before the player imports it, and the game may ask for the task under its old model);
  - `preset`: the tasks a preset saved a choice for. MultiProxy treats them as named exactly from then on (`preset_keys`), so that choice never answers another task that looks
    like them while SkyrimNet is still sending the old model;
  - `left`: tasks the player chose to leave as they are. They are never asked about again, and the Quick switch row says so and offers "Ask me again" (the choice can be reconsidered);
  - `v`: MEMORY_VERSION. An entry without it may hold borrowed-name tasks in `known` that an older MultiProxy learned as set up. It did not record which of them had appeared later, so
    all of them (but the built-in JOB_ORDER ones, and those left) go back on the card, once.
Several new tasks at once are one review ("N new tasks"), not N notices. Nothing here is a pop-up: the Quick switch tab shows one quiet notice, and the task's row a small "New task" word.

Strings are drafts, in WORDS; the design side runs them through a Gemini pass.
"""
import hashlib
import json
import os
import threading
from typing import Callable, Optional

import job_names
import one_settings
import readable_json
import routing
import skyrimnet_import as si

WORDS = {
    "eyebrow": "New SkyrimNet tasks",
    "one": "SkyrimNet has a new task that can be imported into MultiProxy: {name}",
    "many": "SkyrimNet has {n} new tasks that can be imported into MultiProxy.",
    "offer": "MultiProxy can create a new SkyrimNet preset with this task added. It copies your existing SkyrimNet model settings and adds only the new task—everything else stays as-is, and your earlier presets are not changed.",
    "offerMany": "MultiProxy can create a new SkyrimNet preset with these tasks added. It copies your existing SkyrimNet model settings and adds only the new tasks—everything else stays as-is, and your earlier presets are not changed.",
    "fix": "In SkyrimNet, open **AI > Models**, find this task, pick **{provider}** and type its name below as the model:",
    "fixMany": "In SkyrimNet, open **AI > Models**, find the task, pick **{provider}** and type its name below as the model:",
    "make": "Make a preset",
    "manual": "Type them yourself",
    "hide": "Hide the names",
    "other": "Other tasks",
    "leave": "Leave it as it is",
    "leaveMany": "Leave them as they are",
    "rowNew": "New task",
    "left": "You left this task as it is.",
    "again": "Ask me again",
    "presetButton": "Make a SkyrimNet preset",
}
MEMORY_VERSION = 2

_SKIP = ("default", "decisions", routing.OTHER, routing.EVERYTHING_ELSE)


def setup_id(folder: str) -> str:
    return hashlib.sha1(os.path.normcase(os.path.normpath(folder or "")).encode("utf-8")).hexdigest()[:12]


class NewTasks:
    """The memory (`path`: new-tasks.json) and the review. `now_known` is every key MultiProxy already has a reason to know (its own task list, a route, a request seen)."""

    def __init__(self, path: Optional[str] = None):
        self.path = path
        self._lock = threading.RLock()
        self._preset: Optional[tuple] = None          # (path, the preset keys): asked on every request, so read from disk once

    def attach(self, path: Optional[str]) -> None:
        self.path = path

    def preset_keys(self) -> set:
        """Every task a preset has saved a choice for, in any setup."""
        got = self._preset
        if got is None or got[0] != self.path:
            with self._lock:
                setups = (self._load().get("setups") or {}) if self.path else {}
                got = self._preset = (self.path, frozenset(k for e in setups.values() if isinstance(e, dict) for k in e.get("preset") or [] if isinstance(k, str)))
        return set(got[1])

    def remember_preset(self, folder: str, keys: list) -> None:
        with self._lock:
            data = self._load()
            e = self._entry(data, setup_id(folder))
            if e is None:
                return
            e["preset"] = sorted(set(e.get("preset") or []) | set(keys))
            self._save(data)

    def provider_picks(self, folder: str, have: set) -> dict:
        """{kind: provider id} the player picked in "Make a preset" for this setup ("chat": MultiProxy, "decisions": MultiProxy Decisions). A pick whose provider SkyrimNet no
        longer has (`have`: its ids now) is dropped, and forgotten."""
        with self._lock:
            data = self._load()
            e = self._entry(data, setup_id(folder))
            picks = dict((e or {}).get("providers") or {})
            keep = {k: v for k, v in picks.items() if k in ("chat", "decisions") and isinstance(v, str) and v in have}
            if e is not None and keep != picks:
                e["providers"] = keep
                self._save(data)
            return keep

    def remember_providers(self, folder: str, picks: dict) -> None:
        """Keep the providers the player picked (by id) for the next preset."""
        picks = {k: v for k, v in (picks or {}).items() if k in ("chat", "decisions") and isinstance(v, str) and v}
        if not picks:
            return
        with self._lock:
            data = self._load()
            e = self._entry(data, setup_id(folder))          # (the review has made the entry: a setup never looked at has nothing to keep it in)
            if e is None:
                return
            e["providers"] = {**(e.get("providers") or {}), **picks}
            self._save(data)

    def _load(self) -> dict:
        try:
            raw = one_settings.load(self.path)
            return raw if isinstance(raw, dict) else {}
        except (OSError, ValueError, TypeError):
            return {}

    def _save(self, data: dict) -> None:
        if not self.path:
            return
        try:
            if not one_settings.save(self.path, data):
                tmp = self.path + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    readable_json.dump(data, f)
                os.replace(tmp, self.path)
        except OSError:
            pass
        self._preset = None

    @staticmethod
    def _entry(data: dict, sid: str) -> Optional[dict]:
        e = (data.get("setups") or {}).get(sid)
        return e if isinstance(e, dict) else None

    def review(self, folder: str, listed: list, now_known, seen: Callable[[str], Optional[dict]], remember: bool = True) -> dict:
        """`listed`: [{"key", "alreadyMultiproxy", "models", "borrowed"}] SkyrimNet's tasks (Decisions and the default are left out by the caller); `seen(key)`: what MultiProxy saw the task send
        ({"model", "at"} or None). -> {"pending": [...], "left": [...], "unnamed": [keys]}: the tasks that need a decision, the ones the player left, and every task a preset can
        give a name of its own (borrowed, on the card or left). `remember=False` only looks."""
        sid = setup_id(folder)
        by_key = {t["key"]: t for t in listed if t.get("key") and t["key"] not in _SKIP and "/" not in t["key"]}
        with self._lock:
            data = self._load()
            setups = data.setdefault("setups", {})
            e = self._entry(data, sid)
            if e is None:                                              # the first look at this setup: what is there now is known; only tasks that APPEAR later are new
                setups[sid] = {"folder": folder, "known": sorted(set(by_key) | set(now_known) | set(routing.JOB_ORDER)), "left": [], "v": MEMORY_VERSION}
                if remember:
                    self._save(data)
                return {"pending": [], "left": [], "unnamed": [k for k, t in by_key.items() if t.get("borrowed")]}
            known = set(e.get("known") or []) | set(routing.JOB_ORDER) | set(now_known)
            left = [k for k in e.get("left") or [] if k in by_key]
            asked = set(e.get("asked") or [])
            was_asked = set(asked)
            changed = False
            if e.get("v") != MEMORY_VERSION:          # an older memory: borrowed-name tasks it learned as set up are asked about again, once
                asked |= {k for k, t in by_key.items() if t.get("borrowed") and k in (e.get("known") or []) and k not in left and k not in routing.JOB_ORDER}
                e["v"] = MEMORY_VERSION
                changed = True
            pending = []
            for k, t in by_key.items():
                if k in known and k not in left and k not in asked:
                    continue
                s = seen(k)
                own = routing.quick_switch_name(k).lower()
                imported = k in asked and own != routing.RESERVED_MODEL and any(routing.is_reserved(m.get("name")) and routing.job_from_name(str(m.get("name") or ""), (k,)) == k
                                                                               for m in t.get("models") or [])          # (a mixed list keeps its other names; the old name counts too)
                sent = (s or {}).get("model") or ""
                # SkyrimNet's list decides for a borrowed name: what was seen may be older than the list. A borrowed name seen never counts either.
                if not t.get("borrowed") and (t.get("alreadyMultiproxy") or imported or (routing.is_reserved(sent) and not si.is_borrowed_name(sent))):
                    known.add(k)                                       # it already sends multiproxy: managed here, nothing to say
                    asked.discard(k)
                    if k in left:
                        left.remove(k)
                    changed = True
                elif k not in left:
                    asked.add(k)
                    first = (t.get("models") or [{}])[0].get("name") if t.get("models") else None
                    pending.append({"key": k, "name": k, "label": job_names.NAMES.name(k), "sends": (s or {}).get("model") or first or None})
            if (changed or asked != was_asked) and remember:
                if changed:
                    e["known"] = sorted(known)
                    e["left"] = left
                e["asked"] = sorted(asked)
                self._save(data)
            waiting = {p["key"] for p in pending} | set(left)
            return {"pending": pending, "left": [{"key": k, "name": k} for k in left], "unnamed": [k for k, t in by_key.items() if t.get("borrowed") or k in waiting]}

    def leave(self, folder: str, keys: list) -> None:
        sid = setup_id(folder)
        with self._lock:
            data = self._load()
            e = self._entry(data, sid)
            if e is None:
                return
            left = list(e.get("left") or [])
            asked = set(e.get("asked") or [])
            for k in keys:
                if isinstance(k, str) and k not in left and (k in asked or k not in (e.get("known") or [])):
                    left.append(k)
                    asked.discard(k)
            e["left"] = left
            e["asked"] = sorted(asked)
            self._save(data)

    def reconsider(self, folder: str, key: str) -> None:
        sid = setup_id(folder)
        with self._lock:
            data = self._load()
            e = self._entry(data, sid)
            if e is None:
                return
            if key in (e.get("left") or []):
                e["asked"] = sorted(set(e.get("asked") or []) | {key})
            e["left"] = [k for k in e.get("left") or [] if k != key]
            self._save(data)


def groups_of(pending: list) -> list:
    """The card's groups: the tasks of each mod that declares them, in the order they come; the tasks with no mod last, under "Other tasks"."""
    by: dict = {}
    for p in pending:
        by.setdefault(job_names.NAMES.info(p["key"])["mod"] or None, []).append(p)
    return [{"mod": mod or WORDS["other"], "tasks": [{"key": p["key"], "task": p.get("label") or p["name"], "name": routing.quick_switch_name(p["key"])} for p in by[mod]]}
            for mod in sorted(by, key=lambda m: m is None)]


def public(review: dict, status: str, provider: Optional[str] = None) -> dict:
    """What the page gets: the tasks and the words (the notice's own sentence is made here so the page never retypes it). `notice.groups`: each task with the exact name to type
    for it (routing.quick_switch_name), which is what makes MultiProxy know the task from its first request. `fix` marks bold words **like this**."""
    pending = review.get("pending") or []
    n = len(pending)
    who = (provider or "").strip() or "MultiProxy"          # the name the player gave their own MultiProxy provider in SkyrimNet; plain MultiProxy when there is none
    if not n:
        notice = None
    else:
        one = n == 1
        notice = {"eyebrow": WORDS["eyebrow"], "count": n, "head": WORDS["one"].format(name=pending[0]["name"]) if one else WORDS["many"].format(n=n),
                  "offer": WORDS["offer" if one else "offerMany"], "fix": WORDS["fix" if one else "fixMany"].format(provider=who), "provider": who, "groups": groups_of(pending),
                  "make": WORDS["make"], "manual": WORDS["manual"], "hide": WORDS["hide"], "leave": WORDS["leave" if one else "leaveMany"]}
    return {"status": status, "pending": pending, "left": review.get("left") or [], "notice": notice,
            "preset": {"button": WORDS["presetButton"], "count": len(review.get("unnamed") or [])},
            "row": {"new": WORDS["rowNew"], "left": WORDS["left"], "again": WORDS["again"]}}
