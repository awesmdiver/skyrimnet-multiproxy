"""Quick switch presets (2026-11-22, part 3): save the whole "what answers each task" picture under a name, and put it back in one step.

A preset is exactly `TaskChoices.picture()` (task_choices.py): for every task its first choice, backups and way of choosing, Everything else, and the Decisions and Voice choices.
Nothing else is ever saved: no key, no token, not the "Start ... models myself" switches, no readiness or running state. It lives in `task-presets.json` in the settings folder, on
this PC only. Models are named the way a route names them (a model id, `<device id>/<model>`), never by a display name alone.

Applying is checked first (`check`): what the preset needs that is not there now (a model not installed, a device offline, a key gone) and what would stay in use instead.
`apply` puts the whole preset in together (one save, so a request never sees half of it) and leaves one Undo entry. It never starts a model: with "Start this PC's models myself" on
the row says Off with its Start button, and with it off the model starts the way it always does, when a request needs it.
"""
import json
import os
import re
import threading
import time
import uuid
from typing import Callable, Optional

import one_settings
import readable_json
import routing
import routing_view
import task_choices
from task_choices import Refused

NAME_MAX = 40
CURRENT_CHANGED = "changed"
CURRENT_PARTIAL = "missing some models"
# Gemini's words (2026-12-04). Messages are "Lead-in · details" (steps_ui.py mpWarn); the three results are short words in the missing-choices table.
WORDS = {
    "duplicate": "Name already in use · A preset called {name} already exists.",
    "needName": "Name needed · Type a name for the preset.",
    "unknown": "Preset not found · That preset isn't there anymore.",
    "missing": "Some choices unavailable · Some of this preset’s choices aren't available right now.",
    "stays": "Stays on {name}",
    "dropped": "Left out of backups",
    "noRoute": "No choice yet",
}


def clean_name(name) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f]", " ", str(name or ""))).strip()[:NAME_MAX]


class PresetBook:
    """The saved presets and which one the card last applied or saved (with the picture it had then, so "changed" can be said)."""

    def __init__(self, path: Optional[str] = None, clock: Callable[[], float] = time.time):
        self.path, self.clock, self._lock = path, clock, threading.RLock()
        self._mem: dict = {"presets": [], "current": None}

    def _load(self) -> dict:
        if not self.path:
            return self._mem
        try:
            raw = one_settings.load(self.path)
        except (OSError, ValueError):
            return {"presets": [], "current": None}
        if not isinstance(raw, dict):
            return {"presets": [], "current": None}
        presets = [p for p in raw.get("presets") or [] if isinstance(p, dict) and isinstance(p.get("picture"), dict) and p.get("id") and clean_name(p.get("name"))]
        cur = raw.get("current") if isinstance(raw.get("current"), dict) else None
        return {"presets": presets, "current": cur if cur and any(p["id"] == cur.get("id") for p in presets) else None}

    def _save(self, data: dict) -> None:
        if not self.path:
            self._mem = data
            return
        if one_settings.save(self.path, data):
            return
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            readable_json.dump(data, f)
        os.replace(tmp, self.path)

    def list(self) -> list:
        with self._lock:
            return list(self._load()["presets"])

    def get(self, pid: str) -> Optional[dict]:
        return next((p for p in self.list() if p["id"] == pid), None)

    def by_name(self, name: str) -> Optional[dict]:
        low = clean_name(name).lower()
        return next((p for p in self.list() if p["name"].lower() == low), None)

    def current(self) -> Optional[dict]:
        with self._lock:
            return self._load()["current"]

    def add(self, name: str, picture: dict, labels: dict) -> dict:
        with self._lock:
            d = self._load()
            p = {"id": uuid.uuid4().hex[:12], "name": clean_name(name), "saved": self.clock(), "picture": picture, "labels": labels}
            d["presets"].append(p)
            self._save(d)
            return p

    def put(self, pid: str, **fields) -> Optional[dict]:
        with self._lock:
            d = self._load()
            p = next((x for x in d["presets"] if x["id"] == pid), None)
            if p is None:
                return None
            p.update(fields)
            self._save(d)
            return p

    def remove(self, pid: str) -> None:
        with self._lock:
            d = self._load()
            d["presets"] = [p for p in d["presets"] if p["id"] != pid]
            if d["current"] and d["current"].get("id") == pid:
                d["current"] = None
            self._save(d)

    def set_current(self, pid: Optional[str], baseline: Optional[dict] = None, partial: bool = False) -> None:
        with self._lock:
            d = self._load()
            d["current"] = {"id": pid, "baseline": baseline, "partial": bool(partial)} if pid else None
            self._save(d)


def _flat(route) -> list:
    return routing_view.route_ais(route)


class TaskPresets:
    """Save, update, rename, delete, check and apply. `avail(ai)` -> None when a model can be used, else {"kind", "words"} (the program works that out from what it can see now)."""

    def __init__(self, tc: "task_choices.TaskChoices", book: PresetBook, avail: Callable[[str], Optional[dict]]):
        self.tc, self.book, self.avail = tc, book, avail

    # ---- the list and the line on the card ------------------------------------------------------------------------------------------------------------
    def state(self) -> dict:
        cur = self.book.current()
        line = None
        if cur:
            p = self.book.get(cur["id"])
            if p:
                changed = cur.get("baseline") != self._picture()
                line = {"id": p["id"], "name": p["name"], "changed": changed, "partial": bool(cur.get("partial")) and not changed,
                        "label": p["name"] + (", " + CURRENT_CHANGED if changed else ", " + CURRENT_PARTIAL if cur.get("partial") else "")}
        return {"presets": [{"id": p["id"], "name": p["name"]} for p in sorted(self.book.list(), key=lambda x: x["name"].lower())], "current": line}

    def _picture(self) -> dict:
        return json.loads(json.dumps(self.tc.picture()))

    def _labels(self, picture: dict) -> dict:
        out = {}
        for r in list((picture.get("routes") or {}).values()) + [picture.get("everything_else")]:
            for a in _flat(r):
                short, service = self.tc.p.name_of(a)
                out[a] = f"{short} ({service})"
        return out

    # ---- saving ----------------------------------------------------------------------------------------------------------------------------------------
    def _free_name(self, name: str, keep: Optional[str] = None, replace: bool = False) -> str:
        name = clean_name(name)
        if not name:
            raise Refused("need-name", WORDS["needName"])
        other = self.book.by_name(name)
        if other and other["id"] != keep:
            if not replace:
                raise Refused("duplicate", WORDS["duplicate"].format(name=other["name"]), existing=other["id"])
            self.book.remove(other["id"])
        return name

    def save(self, name: str, replace: bool = False) -> dict:
        name = self._free_name(name, replace=replace)
        pic = self._picture()
        p = self.book.add(name, pic, self._labels(pic))
        self.book.set_current(p["id"], pic, False)
        return self.state()

    def update(self, pid: str) -> dict:
        if not self.book.get(pid):
            raise Refused("unknown", WORDS["unknown"])
        pic = self._picture()
        self.book.put(pid, picture=pic, labels=self._labels(pic), saved=self.book.clock())
        self.book.set_current(pid, pic, False)
        return self.state()

    def rename(self, pid: str, name: str, replace: bool = False) -> dict:
        if not self.book.get(pid):
            raise Refused("unknown", WORDS["unknown"])
        self.book.put(pid, name=self._free_name(name, keep=pid, replace=replace))
        return self.state()

    def delete(self, pid: str) -> dict:
        self.book.remove(pid)
        return self.state()

    # ---- checking and applying ---------------------------------------------------------------------------------------------------------------------------
    def _plan(self, preset: dict, replacements: Optional[dict], rest: bool) -> dict:
        pic = preset["picture"]
        cur = self.tc.picture()
        labels = preset.get("labels") or {}
        repl = {k: v for k, v in (replacements or {}).items() if isinstance(v, str) and v.strip()}
        routes_in = dict(pic.get("routes") or {})
        if pic.get("everything_else"):
            routes_in[task_choices.EVERYTHING_ELSE] = pic["everything_else"]
        new, missing = {}, []

        def name_of(a):
            return labels.get(a) or self.tc.p.name_of(a)[0]

        for task, route in routes_in.items():
            if self.tc.locked(task):          # set in Routing: the preset passes it by (apply_picture keeps it), so nothing about it is missing or asked
                new[task] = route
                continue
            ais = _flat(route)
            if task in repl:
                ais = [repl[task]] + ais[1:]
            bad = {a: self.avail(a) for a in ais if self.avail(a)}
            mine = cur.get("everything_else") if task == task_choices.EVERYTHING_ELSE else (cur.get("routes") or {}).get(task)
            now_first = (_flat(mine) or [None])[0]
            label = self.tc._label(task)
            if not bad:
                new[task] = {**route, "ais": ais}
                continue
            if ais[0] in bad:
                missing.append({"task": task, "label": label, "ai": ais[0], "name": name_of(ais[0]), "kind": bad[ais[0]]["kind"], "words": bad[ais[0]]["words"], "backup": False,
                                "stays": self.tc.p.name_of(now_first)[0] if now_first else None, "result": WORDS["stays"].format(name=self.tc.p.name_of(now_first)[0]) if now_first else WORDS["noRoute"]})
                if mine:
                    new[task] = mine
                continue
            keep = [a for a in ais if a not in bad]
            for a in ais:
                if a in bad:
                    missing.append({"task": task, "label": label, "ai": a, "name": name_of(a), "kind": bad[a]["kind"], "words": bad[a]["words"], "backup": True, "stays": None, "result": WORDS["dropped"]})
            new[task] = {**route, "ais": keep}
        ee = new.pop(task_choices.EVERYTHING_ELSE, None)
        return {"picture": {"routes": new, "everything_else": ee, "decisions": pic.get("decisions"), "voice": pic.get("voice")}, "missing": missing}

    def check(self, pid: str, replacements: Optional[dict] = None) -> dict:
        """What applying would do: what is missing and what stays instead."""
        preset = self.book.get(pid)
        if not preset:
            raise Refused("unknown", WORDS["unknown"])
        plan = self._plan(preset, replacements, True)
        return {"id": pid, "name": preset["name"], "missing": plan["missing"], "complete": not plan["missing"]}

    async def apply(self, pid: str, *, stamp: Optional[str], rest: bool = False, replacements: Optional[dict] = None) -> dict:
        preset = self.book.get(pid)
        if not preset:
            raise Refused("unknown", WORDS["unknown"])
        plan = self._plan(preset, replacements, rest)
        if plan["missing"] and not rest:
            raise Refused("missing", WORDS["missing"], missing=plan["missing"])
        partial = bool(plan["missing"])
        got = await self.tc.apply_picture(plan["picture"], stamp=stamp, what=f"Preset {preset['name']}")
        self.book.set_current(pid, self._picture(), partial)
        out = self.tc.read()
        out.update({k: got[k] for k in ("note", "leftAlone") if k in got})          # which tasks set in Routing were left alone
        out["presets"] = self.state()
        return out
