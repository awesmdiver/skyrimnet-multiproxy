"""Custom routes: make, rename and delete one (2026-12-04, design/mockup-your-own-names-in-routing.html Revision 2). Pure changes of the saved routing block; the routes in
multiproxy.py (`/config/routing/custom/*`) run them through the one Routing write (`_routing_page_write`). Keys, names and the request side: routing.py ("custom routes").

  * make: a new name (cleaned: a leading `job/` dropped, lower case, spaces as dashes) and, by choice, a copy of a task's models ("Start with"; Dialogue's by default) or none.
  * rename: only the name changes; the key stays, so the models, task settings and history stay with it.
  * delete: the name and everything saved under its key go. A character that still asks for `job/<name>` is answered like Dialogue (and the name comes back by itself,
    with no models, the next time SkyrimNet sends it).
"""
import copy
from typing import Optional

import routing
import routing_store

EMPTY = "empty"          # "Start with: Empty (no models yet)"


class Refused(Exception):
    """A change that can't be made; `code` is the reason ("empty", "chars", "builtin", "taken", "unknown", "full", "start")."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def check(block: dict, typed: str, known=(), keep_key: Optional[str] = None) -> tuple:
    """(the cleaned name, its problem or "")."""
    name = routing.clean_custom_name(typed)
    return name, routing.custom_name_problem(name, block.get("custom") or [], known, keep_key)


def make(block: dict, typed: str, start: Optional[str], known=(), groups=()) -> tuple:
    """(new block, the new key). `start`: a task's id whose models are copied, EMPTY for none, None for Dialogue's."""
    name, problem = check(block, typed, known)
    if problem:
        raise Refused(problem)
    custom = list(block.get("custom") or [])
    if len(custom) >= routing.MAX_CUSTOM:
        raise Refused("full")
    new = copy.deepcopy(block)
    key = routing.new_custom_key({c["key"] for c in custom} | set(new.get("routes") or {}))
    new["custom"] = custom + [{"key": key, "name": name, "auto": False}]
    if start != EMPTY:
        task = start or "dialogue"
        if not isinstance(task, str) or not routing_store.is_task_key(task) and task != routing.EVERYTHING_ELSE:
            raise Refused("start")
        route = routing_store.entry_route(new, routing_store.keys_for(task, groups))
        if route:
            new.setdefault("routes", {})[key] = copy.deepcopy(route)
    return new, key


def rename(block: dict, key: str, typed: str, known=()) -> dict:
    custom = list(block.get("custom") or [])
    if not any(c["key"] == key for c in custom):
        raise Refused("unknown")
    name, problem = check(block, typed, known, keep_key=key)
    if problem:
        raise Refused(problem)
    new = copy.deepcopy(block)
    new["custom"] = [{**c, "name": name, "auto": False} if c["key"] == key else c for c in custom]
    return new


def delete(block: dict, key: str) -> dict:
    custom = list(block.get("custom") or [])
    if not any(c["key"] == key for c in custom):
        raise Refused("unknown")
    new = copy.deepcopy(block)
    new["custom"] = [c for c in custom if c["key"] != key]
    routing_store.put_task(new, key, [None, None, None, None, False])
    new["priority"] = [k for k in new.get("priority") or [] if k != key]
    return new
