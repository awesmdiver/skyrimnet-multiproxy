"""Quick switch, part 1 (2026-11-22): "what answers each task", one shared setting.

One place that reads and changes the first choice of every task, on top of the Routing engine and its saved data (`routing.py`, `routing_view.py`, the Decisions and Voice
settings). It keeps no copy of any setting: a route is still `settings["routes"][task]`, the Decisions and Voice choices are still written by their own code (handed in as
`ports.decisions` and `ports.voice`). This module imports the Routing engine; the Routing engine never imports this one.

What is here:
  * `TaskChoices.read()`        every task SkyrimNet has, with its first choice, backups, how it chooses, what it costs, its state, plus Decisions, Voice, Everything else,
                                and a version stamp of the whole picture.
  * `write_task` / `write_many` change a task's FIRST choice only (backups and the way of choosing stay); all-or-nothing; the stamp must match.
  * `undo_last`                 puts back the previous routing picture (the last 20 changes are kept, in the settings folder, never a key).
  * `note_request`              what name each task sends (the card says "Managed here" only for the reserved name `multiproxy`; see routing.RESERVED_MODEL).
"""
import hashlib
import inspect
import json
import os
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

import job_names
import readable_json
import routing
import routing_view

UNDO_KEEP = 20
DECISIONS, VOICE, EVERYTHING_ELSE = "decisions", "voice", routing.EVERYTHING_ELSE
SPECIAL = (DECISIONS, VOICE, EVERYTHING_ELSE)

# Card states a task can be in (what MultiProxy has actually seen it send).
MANAGED, SKYRIMNET, ROUTED_NAME, NOT_SEEN = "managed", "skyrimnet", "routed-name", "not-seen"
# The words are drafts: the design side runs them through a Gemini pass (quoted in the handoff).
MANAGED_WORDS = "Managed here"
ROUTED_NAME_WORDS = "Routed here · SkyrimNet sends {name}"
ROUTED_NAME_HINT = "SkyrimNet sends {name}. Set it to {own} so this is clear."
NOT_SEEN_WORDS = "Not seen yet"
MANAGE_BUTTON = "Let MultiProxy manage"
NO_ROUTE_WORDS = "No route yet"
OWN_PC_WORDS = "Free: your own PC"          # a decision model that runs on a PC the player owns
PAYMENT_WORDS = {"subscription": "Included in your subscription", "balance": "", "unknown": "Cost unknown", "free": "Free"}          # "balance": nothing is shown (director, 2026-11-29)
STATE_WORDS = {"running": "Running", "off": "Off", "loading": "Loading", "unreachable": "Not reachable", "no-route": NO_ROUTE_WORDS}
HOW_WORDS = {"order": "Primary, then backups", "turns": "Takes turns", "fastest": "Chooses fastest"}
# Gemini's words (2026-12-04), "Lead-in · details" (steps_ui.py mpWarn / mpWarnSoft)
STALE_WORDS = "Choices changed elsewhere · The list updated to match. Try again."
FIRST_DEFAULT_WORDS = "Everything else now uses {service}, {model}. Change it any time in Quick Switch."
UNDO_NOTE ="Undo puts your choices back. It does not take back answers already delivered or any charges."
NO_UNDO_WORDS = "Nothing to undo · There aren't any changes to undo."
LIST_TWICE_WORDS = "Model already listed · That model is already in the list."
NO_ROUTE_FAILURE = "Choose a model for this task in Quick Switch."
LOCKED_WORDS = "Set in Routing · {task} is Set in Routing. Change it on the **Routing** page."
ALL_LOCKED_WORDS = "Tasks set in Routing · Nothing changed because these tasks are Set in Routing: {names}."
# Two SkyrimNet tasks sending one MultiProxy name (director, 2026-12-03): drafts, for a Gemini pass.
CLASH_SAME = "Tasks share a name · {tasks} {sends} `{name}`."
CLASH_OWNED = "Task name clash · {tasks} {sends} `{name}`, which is {owner}'s name."
CLASH_FIX = "In SkyrimNet, open **AI > Models** and give {fixes}."
CLASH_FIX_EACH = "In SkyrimNet, open **AI > Models** and give each its own name. **Settings** lists every name."          # (the second half of a line: the lead-in is the first half's)
CLASH_SHORT = "Task name clash · {tasks} all send `{name}`, so MultiProxy can't tell them apart. Give each its own name in SkyrimNet (**AI > Models**)."
CLASH_FIX_OTHERS = "In SkyrimNet, open **AI > Models** and give every task but {owner} its own name. **Settings** lists every name."
CLASH_LIST_MAX = 3                      # more tasks to rename than this: "give each of them its own name" instead of a long list


def left_alone_words(updated: int, left: int) -> str:
    """What a bulk change says when it passed by tasks set in Routing."""
    return (f"Some tasks skipped · Updated {updated} {'task' if updated == 1 else 'tasks'}. "
            f"{left} {'is Set in Routing and was' if left == 1 else 'are Set in Routing and were'} left alone.")


def task_names(table: dict, seen_how: dict, routes: dict) -> list:
    """[{"key", "label", "name"}]: every task and the exact Quick Switch name that is typed in SkyrimNet to manage it (`multiproxy/<task>`), in the Routing tab's order.
    Decisions and Voice are not here (they have their own addresses)."""
    keys = list(routing.JOB_ORDER) + [k for k in list(table or {}) + list(seen_how or {}) + list(routes or {}) + job_names.NAMES.known_keys() if k not in routing.JOB_ORDER]
    out = []
    for k in dict.fromkeys(keys):
        if not isinstance(k, str) or k in (DECISIONS, routing.OTHER, EVERYTHING_ELSE) or "/" in k:
            continue
        if k in (table or {}) or k in (seen_how or {}) or k in (routes or {}):
            out.append({"key": k, "label": routing.label(k), "name": routing.quick_switch_name(k)})
    return out


def _sends(table: dict) -> dict:
    """{task key: the MultiProxy names (lower case) SkyrimNet's settings give it}: its own list's reserved names, or, for a task with no list of its own, Dialogue's (SkyrimNet
    then uses Dialogue's model for it). Decisions only counts with a list of its own; a task whose key can't make a name is left out."""
    table = table or {}
    dialogue = [m.strip().lower() for m in (table.get("dialogue") or {}).get("models") or [] if isinstance(m, str) and routing.is_reserved(m)]
    out = {}
    for k, v in table.items():
        if not isinstance(k, str) or not isinstance(v, dict) or k in (routing.OTHER, EVERYTHING_ELSE, "default") or "/" in k:
            continue
        if routing.quick_switch_name(k) == routing.RESERVED_MODEL:
            continue
        models = [m for m in v.get("models") or [] if isinstance(m, str)]
        if not models and k == DECISIONS:
            continue
        names = [m.strip().lower() for m in models if routing.is_reserved(m)] if models else list(dialogue)
        if names:
            out[k] = list(dict.fromkeys(names))
    return out


def name_clashes(table: dict) -> list:
    """Every MultiProxy name SkyrimNet's settings give to more than one task, or to a task it does not belong to (director, 2026-12-03): MultiProxy can't tell such tasks
    apart, so one would silently get the other's model. -> [{"name", "keys", "owner", "fix" (the keys to rename), "line", "short"}], in the Routing tab's order.
    A task's own name (new or old form) is fine; `owner` is the task the name belongs to (None for plain `multiproxy` or a name no task has)."""
    table = table or {}
    by: dict = {}
    for k, names in _sends(table).items():
        for n in names:
            by.setdefault(n, []).append(k)
    known = tuple(table)
    out = []
    for name, keys in by.items():
        keys = sorted(set(keys), key=lambda k: (routing.order_of(k), k))
        owner = routing.job_from_name(name, known) if name != routing.RESERVED_MODEL else None
        if len(keys) < 2 and (owner is None or owner in keys):
            continue
        fix = [k for k in keys if k != owner]
        shown = ([owner] if owner in keys else []) + fix
        sends = "both send" if len(shown) == 2 else "all send" if len(shown) > 2 else "sends"
        tasks = routing.label_of(shown)
        said = (CLASH_OWNED.format(tasks=tasks, sends=sends, name=name, owner=routing.label(owner)) if owner and owner not in keys
                else CLASH_SAME.format(tasks=tasks, sends=sends, name=name))
        if len(fix) > CLASH_LIST_MAX:
            todo = CLASH_FIX_OTHERS.format(owner=routing.label(owner)) if owner in keys else CLASH_FIX_EACH
        else:
            parts = [f"{routing.label(k)} the name `{routing.quick_switch_name(k)}`" for k in fix]
            todo = CLASH_FIX.format(fixes=parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1])
        short = CLASH_SHORT.format(tasks=routing.label_of(shown), name=name) if len(keys) > 1 else said
        out.append({"name": name, "keys": keys, "owner": owner, "fix": fix, "line": said + " " + todo, "short": short})
    return sorted(out, key=lambda c: (routing.order_of(c["keys"][0]), c["name"]))


class Refused(Exception):
    """A change that was not made, with the plain reason a screen can show as it is. `code` is for the caller (stale | needs-use-first | unknown-task | bad-choice | nothing-to-undo | failed)."""

    def __init__(self, code: str, words: str, **extra):
        super().__init__(words)
        self.code, self.words, self.extra = code, words, extra


# ---- what each task has been seen to send ------------------------------------------------------------------------------------------------------------------

class SeenBook:
    """{task key: {"model": the name its latest request sent, "at": when}}: the model NAME only, never a prompt or a key. Kept in a small file so a restart does not forget."""

    def __init__(self, path: Optional[str] = None, clock: Callable[[], float] = time.time):
        self.path, self.clock, self._lock = path, clock, threading.Lock()
        self._by: dict = {}
        self._loaded = False

    def attach(self, path: Optional[str]) -> None:
        self.path, self._loaded = path, False

    def _load(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        try:
            with open(self.path, encoding="utf-8") as f:
                raw = json.load(f)
            self._by = {k: {"model": str(v.get("model") or ""), "at": float(v.get("at") or 0)} for k, v in raw.items() if isinstance(k, str) and isinstance(v, dict)} if isinstance(raw, dict) else {}
        except (OSError, ValueError, TypeError, AttributeError):
            self._by = {}

    def note(self, keys, model: str) -> None:
        model = (model or "").strip()[:200]
        if not model:
            return
        with self._lock:
            if self.path:
                self._load()
            changed = False
            for k in keys:
                if not k or k == routing.OTHER or k == "decisions":
                    continue
                if (self._by.get(k) or {}).get("model") != model:
                    changed = True
                self._by[k] = {"model": model, "at": self.clock()}
            if changed and self.path:
                try:
                    tmp = self.path + ".tmp"
                    with open(tmp, "w", encoding="utf-8") as f:
                        readable_json.dump(self._by, f)
                    os.replace(tmp, self.path)
                except OSError:
                    pass

    def get(self, key: str) -> Optional[dict]:
        with self._lock:
            if self.path:
                self._load()
            return dict(self._by[key]) if key in self._by else None

    def keys(self) -> list:
        with self._lock:
            if self.path:
                self._load()
            return list(self._by)


SEEN = SeenBook()


def note_request(job_key: Optional[str], model: str) -> None:
    """Called for every chat request once its task is worked out (`job_key` may be 'a/b' when two tasks cannot be told apart)."""
    if job_key:
        SEEN.note(str(job_key).split("/"), model)


# ---- the ports (everything this module needs from the program, handed in) -----------------------------------------------------------------------------------

@dataclass
class Ports:
    load_block: Callable[[], dict]                       # the cleaned `routing` settings (routing.clean_settings)
    save_block: Callable[[dict], None]                   # saves them back (the rest of config.json stays as it is)
    table: Callable[[], dict]                            # SkyrimNet's own task table (routing.settings_table), {} when it is not linked
    name_of: Callable[[str], tuple]                      # ai id -> (model as a person reads it, service label)
    classify: Callable[[str], tuple]                     # ai id -> (routing.CLASS_*, kind)
    payment_of: Callable[[str], str]                     # ai id -> "subscription" | "balance" | "free" | "unknown"
    state_of: Callable[[str], str]                       # ai id -> "running" | "off" | "loading" | "unreachable"
    groups: Callable[[], list] = lambda: []              # tasks that cannot be told apart (they share one route)
    named: Callable[[], set] = lambda: set()
    plain_note: Callable[[str], Optional[dict]] = lambda key: None          # the line for a task SkyrimNet sends as plain `multiproxy` that can't be told apart
    seen_how: Callable[[], dict] = lambda: {}            # {task key: how it was last known} from the Speeds history
    decisions: Any = None                                # get() -> {"first", "backups", "how", "state"}; snapshot(); restore(snap); async-or-not set(service, model)
    voice: Any = None
    undo_path: Optional[str] = None
    seen: SeenBook = field(default_factory=lambda: SEEN)
    clock: Callable[[], float] = time.time


async def _maybe(v):
    return await v if inspect.isawaitable(v) else v


def _flat(route: Optional[dict]) -> list:
    return routing_view.route_ais(route)


class TaskChoices:
    def __init__(self, ports: Ports):
        self.p = ports
        self._lock = threading.RLock()

    # ---- reading ---------------------------------------------------------------------------------------------------------------------------------------

    def _ai(self, a: str) -> dict:
        short, service = self.p.name_of(a)
        pay = self.p.payment_of(a)
        return {"ai": a, "model": short, "service": service, "payment": pay, "paymentWords": PAYMENT_WORDS.get(pay, PAYMENT_WORDS["unknown"]), "state": self.p.state_of(a)}

    def task_keys(self, block: Optional[dict] = None) -> list:
        """Every task SkyrimNet has (its own list), then any seen asking or holding a route, in the Routing tab's order. Decisions is its own row, never here."""
        block = block or self.p.load_block()
        table = self.p.table() or {}
        seen_how = self.p.seen_how() or {}
        keys = list(routing.JOB_ORDER) + [k for k in list(table) + list(seen_how) + list(block["routes"]) + job_names.NAMES.known_keys() if k not in routing.JOB_ORDER]
        out = []
        for k in dict.fromkeys(keys):
            if k == DECISIONS or k == routing.OTHER or "/" in k or routing.is_custom(k):          # (a custom route is its own row: custom_routes)
                continue
            if k in table or k in seen_how or k in block["routes"] or self.p.seen.get(k):
                out.append(k)
        return out

    def _route_of(self, key: str, block: dict, groups: list) -> Optional[dict]:
        route = block["routes"].get(key)
        if not route:
            grp = next((g for g in groups if key in g), None)
            if grp:
                route = routing.route_for(block, grp)[0]
        return route

    def _skyrimnet_using(self, key: str, sent: str) -> dict:
        """The provider and model SkyrimNet is using for a task it manages itself: the model name it sent, and the provider SkyrimNet's own list gives that model (None when it cannot be read)."""
        info = (self.p.table() or {}).get(key) or {}
        models, provs = list(info.get("models") or []), list(info.get("providers") or [])
        pid = None
        low = [m.lower() for m in models]
        if sent.lower() in low and len(provs) == len(models):
            pid = provs[low.index(sent.lower())]
        elif len(set(p for p in provs if p)) == 1:
            pid = next(p for p in provs if p)
        return {"model": sent, "service": (routing.elsewhere_name(pid) or pid) if pid else None}

    def _entry(self, key: str, route: Optional[dict], block: dict) -> dict:
        ais = _flat(route)
        seen = self.p.seen.get(key)
        sent = (seen or {}).get("model") or ""
        info = job_names.NAMES.info(key)
        if not seen:
            card, using, words = NOT_SEEN, None, NOT_SEEN_WORDS
        elif routing.is_reserved(sent) or sent.lower().startswith(routing.EXPLICIT_PREFIX):
            card, using, words = MANAGED, None, MANAGED_WORDS
        elif route:
            card, using, words = ROUTED_NAME, None, ROUTED_NAME_WORDS.format(name=sent)
        else:
            card, using, words = SKYRIMNET, self._skyrimnet_using(key, sent), ""
        first = self._ai(ais[0]) if ais else None
        how = (route or {}).get("how", "order")
        e = {"key": key, "label": info["name"], "about": info["about"], "mod": info["mod"],
             "first": first, "backups": [self._ai(a) for a in ais[1:]], "backupCount": max(0, len(ais) - 1),
             "how": how, "howWords": HOW_WORDS.get(how, HOW_WORDS["order"]), "hasRoute": bool(ais),
             "payment": first["payment"] if first else None, "paymentWords": first["paymentWords"] if first else "",
             "state": (first["state"] if first else "no-route"), "stateWords": STATE_WORDS.get(first["state"] if first else "no-route", ""),
             "addon": bool(info["puzzle"]),          # a task without a name of its own (a mod adds it): "Add-on tasks" in Set several at once
             "family": job_names.NAMES.family(key),          # tasks of one family fold into one row while they match (quick_switch_ui.py)
             "card": card, "cardWords": words, "sentModel": sent or None, "skyrimnetUsing": using, "setInRouting": self.locked(key, block),
             "quickName": routing.quick_switch_name(key),          # what is typed in SkyrimNet to hand this task over
             "plainName": None if key == EVERYTHING_ELSE else self.p.plain_note(key),
             "hint": ROUTED_NAME_HINT.format(name=sent, own=routing.quick_switch_name(key)) if card == ROUTED_NAME else "", "button": MANAGE_BUTTON if card == SKYRIMNET else ""}
        if card == SKYRIMNET:                                   # the row shows what SkyrimNet is using as plain text; the pickers are replaced by the button
            e["state"], e["stateWords"] = "skyrimnet", MANAGE_BUTTON
        return e

    def _side(self, which: str, label: str) -> dict:
        port = self.p.decisions if which == DECISIONS else self.p.voice
        got = (port.get() if port is not None else None) or {}
        first = got.get("first")
        seen = self.p.seen.get(which) if which == VOICE else None
        managed_words = MANAGED_WORDS if seen and routing.is_reserved(seen.get("model")) else ""          # Voice: "Managed here" once SkyrimNet has sent multiproxy for speech
        return {"key": which, "label": label, "first": first, "backups": got.get("backups") or [], "backupCount": len(got.get("backups") or []), "how": got.get("how") or "order",
                "howWords": HOW_WORDS.get(got.get("how") or "order", HOW_WORDS["order"]), "hasRoute": bool(first), "payment": (first or {}).get("payment"),
                "paymentWords": (first or {}).get("paymentWords", ""), "state": got.get("state") or (first or {}).get("state") or ("running" if first else "no-route"),
                "stateWords": STATE_WORDS.get(got.get("state") or (first or {}).get("state") or "", ""), "card": MANAGED, "cardWords": managed_words, "sentModel": None, "skyrimnetUsing": None, "hint": "", "button": "",
                "available": port is not None}

    def picture(self, block: Optional[dict] = None) -> dict:
        """The whole routing picture the stamp and undo are about: first choices, backups and modes (the routes), Everything else, Decisions and Voice."""
        block = block or self.p.load_block()
        return {"routes": json.loads(json.dumps(block["routes"])), "everything_else": block.get("everything_else"),
                DECISIONS: self.p.decisions.snapshot() if self.p.decisions is not None else None, VOICE: self.p.voice.snapshot() if self.p.voice is not None else None}

    @staticmethod
    def stamp_of(picture: dict) -> str:
        return hashlib.sha1(json.dumps(picture, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")).hexdigest()[:16]

    def read(self) -> dict:
        with self._lock:
            block = self.p.load_block()
            groups = self.p.groups()
            tasks = [self._entry(k, self._route_of(k, block, groups), block) for k in self.task_keys(block)]
            ee = self._entry(EVERYTHING_ELSE, block.get("everything_else"), block)
            ee.update(label="Everything else", card=MANAGED, cardWords="", button="", hint="", sentModel=None, skyrimnetUsing=None)
            log = self._log()
            return {"stamp": self.stamp_of(self.picture(block)), "tasks": tasks, DECISIONS: self._side(DECISIONS, "Decisions"), VOICE: self._side(VOICE, "Voice"), "everythingElse": ee,
                    "customRoutes": self.custom_routes(block),
                    "reservedModel": routing.RESERVED_MODEL, "nameClashes": name_clashes(self.p.table() or {}), "undo": {"available": bool(log), "what": log[-1]["what"] if log else "", "note": UNDO_NOTE}}

    def custom_routes(self, block: dict) -> list:
        """[{"key", "name", "models"}] for each custom route, in Routing's order: shown on Quick Switch, never changed there (they are made and changed only in Routing)."""
        return [{"key": c["key"], "name": c["name"], "models": [self._ai(a)["model"] for a in _flat(block["routes"].get(c["key"]))]} for c in block.get("custom") or []]

    # ---- set in Routing (spec 8): nothing here writes such a task ---------------------------------------------------------------------------------------

    def _members(self, task: str) -> list:
        """The tasks one row stands for: those that cannot be told apart move together."""
        if task == EVERYTHING_ELSE:
            return [task]
        return list(next((g for g in self.p.groups() if task in g), None) or [task])

    def locked(self, task: str, block: Optional[dict] = None) -> bool:
        marked = (block or self.p.load_block()).get("set_in_routing") or []
        return any(k in marked for k in self._members(task))

    def _keep_locked(self, current: dict, block: dict, replace=()) -> list:
        """Put every task set in Routing back into `block` as `current` has it, except those in `replace` (the player chose to replace them: they stop being set in Routing).
        Returns the rows, one per entry, that `block` would have changed."""
        left = []
        for k in current.get("set_in_routing") or []:
            now = current.get(EVERYTHING_ELSE) if k == EVERYTHING_ELSE else (current.get("routes") or {}).get(k)
            want = block.get(EVERYTHING_ELSE) if k == EVERYTHING_ELSE else (block.get("routes") or {}).get(k)
            if k in replace:
                continue
            if _flat(now) != _flat(want) or (now or {}).get("how") != (want or {}).get("how") or (now or {}).get("slow_limit_s") != (want or {}).get("slow_limit_s"):
                if not any(m in left for m in self._members(k)):
                    left.append(k)
            if k == EVERYTHING_ELSE:
                block[EVERYTHING_ELSE] = now
            else:
                block["routes"][k] = now
        if replace:
            block["set_in_routing"] = [k for k in block.get("set_in_routing") or [] if k not in replace]
            block["task_settings"] = {k: v for k, v in (block.get("task_settings") or {}).items() if k not in replace}
        return left

    def _changed_rows(self, current: dict, block: dict) -> int:
        """How many rows (tasks that cannot be told apart as one) have another route in `block`."""
        rows = set()
        for k in set(current.get("routes") or {}) | set(block.get("routes") or {}):
            if (current.get("routes") or {}).get(k) != (block.get("routes") or {}).get(k):
                rows.add(self._members(k)[0])
        return len(rows) + (current.get(EVERYTHING_ELSE) != block.get(EVERYTHING_ELSE))

    # ---- changing --------------------------------------------------------------------------------------------------------------------------------------

    def _check_stamp(self, stamp: Optional[str]) -> None:
        if not stamp or stamp != self.stamp_of(self.picture()):
            raise Refused("stale", STALE_WORDS)

    def _label(self, task: str) -> str:
        return {DECISIONS: "Decisions", VOICE: "Voice", EVERYTHING_ELSE: "Everything else"}.get(task) or job_names.NAMES.name(task)

    def _valid_ai(self, task: str, service: Optional[str], model: str) -> str:
        model = (model or "").strip()
        if not model or model.lower().startswith(routing.EXPLICIT_PREFIX) or routing.is_reserved(model) or "," in model:
            raise Refused("bad-choice", "Choose a model from the list.")
        if service and self.p.name_of(model)[1] != service:
            raise Refused("bad-choice", "That model is not from that service.")
        return model

    def _first_in(self, route: Optional[dict], ai: str, use_first: bool, label: str) -> dict:
        """The route with `ai` as its first choice: the backups and the way of choosing stay as they are. A route that does not go by order is only changed when asked ('the swap icon')."""
        how = (route or {}).get("how", "order")
        if route and how != "order" and not use_first:
            raise Refused("needs-use-first", f"Multiple models active · {label} {HOW_WORDS[how].lower()}. Press **Change** on it to edit its models or how it chooses.", task=label, how=how)
        if route and use_first and ai in _flat(route):            # a model already in the list goes first and the others stay in their order (a swap, or the first one picked)
            return {"ais": [ai] + [a for a in _flat(route) if a != ai], "how": how, "slow_limit_s": route.get("slow_limit_s")}
        rest = [a for a in _flat(route)[1:] if a != ai]           # the old first choice is replaced, the backups stay
        new = {"ais": [ai] + (rest if route else []), "how": how if route else "order", "slow_limit_s": (route or {}).get("slow_limit_s")}
        return new

    def _apply(self, block: dict, task: str, service: Optional[str], model: str, use_first: bool) -> list:
        """Change `block` in place for one task; returns the task keys written (a group of tasks that cannot be told apart is written together). Raises Refused."""
        ai = self._valid_ai(task, service, model)
        label = self._label(task)
        if task == EVERYTHING_ELSE:
            block[EVERYTHING_ELSE] = self._first_in(block.get(EVERYTHING_ELSE), ai, use_first, label)
            return [task]
        if task not in self.task_keys(block):
            raise Refused("unknown-task", "SkyrimNet does not have that task.")
        group = next((g for g in self.p.groups() if task in g), None)
        members = list(group) if group else [task]
        source = self._route_of(task, block, self.p.groups())
        new = self._first_in(source, ai, use_first, label)
        for m in members:
            block["routes"][m] = dict(new)
        return members

    async def write_task(self, task: str, service: Optional[str], model: str, *, stamp: Optional[str], use_first: bool = False) -> dict:
        return await self.write_many([task], service, model, stamp=stamp, use_first=use_first)

    async def write_many(self, tasks: list, service: Optional[str], model: str, *, stamp: Optional[str], use_first: bool = False) -> dict:
        """Set the first choice of every task in `tasks` to `model`, or none of them. Nothing but first choices change."""
        if not tasks:
            raise Refused("unknown-task", "Choose at least one task.")
        with self._lock:
            self._check_stamp(stamp)
            before = self.picture()
            block = self.p.load_block()
            block = {**block, "routes": {k: dict(v) for k, v in block["routes"].items()}}
            wanted = list(dict.fromkeys(tasks))
            left = [t for t in wanted if t not in (DECISIONS, VOICE) and self.locked(t, block)]
            if left and len(left) == len(wanted):
                raise Refused("locked", LOCKED_WORDS.format(task=self._label(left[0])) if len(left) == 1 else ALL_LOCKED_WORDS.format(names=", ".join(map(self._label, left))), leftAlone=left)
            tasks = [t for t in wanted if t not in left]
            side_tasks = [t for t in tasks if t in (DECISIONS, VOICE)]
            for t in dict.fromkeys(tasks):
                if t not in (DECISIONS, VOICE):
                    self._apply(block, t, service, model, use_first)
            for t in side_tasks:
                port = self.p.decisions if t == DECISIONS else self.p.voice
                if port is None:
                    raise Refused("unknown-task", f"{self._label(t)} cannot be changed here.")
            done: list = []
            try:
                for t in side_tasks:
                    port = self.p.decisions if t == DECISIONS else self.p.voice
                    snap = port.snapshot()
                    await _maybe(port.set(service, model))
                    done.append((port, snap))
                self.p.save_block(block)
            except Refused:
                await self._rollback(done)
                raise
            except Exception as e:
                await self._rollback(done)
                raise Refused("failed", getattr(e, "words", None) or "Change not saved · That change couldn't be made, so nothing changed.") from e
            self._record(before, self._what(tasks, service, model))
            out = self.read()
            if left:
                out.update(note=left_alone_words(len(tasks), len(left)), leftAlone=left)
            return out

    async def write_list(self, task: str, ais, how: str, *, stamp: Optional[str]) -> dict:
        """The Quick Switch card's editor for a task with more than one model: its whole list and how the models are used ("turns" or "order"; the way it already had stays allowed), in one
        change with one Undo entry. One model left means a normal row ("order"). Backups and Decisions / Voice are not touched by this."""
        if task in (DECISIONS, VOICE):
            raise Refused("unknown-task", f"{self._label(task)} cannot be changed here.")
        if not isinstance(ais, list) or not ais or not all(isinstance(a, str) for a in ais):
            raise Refused("bad-choice", "Choose a model from the list.")
        with self._lock:
            self._check_stamp(stamp)
            before = self.picture()
            block = self.p.load_block()
            block = {**block, "routes": {k: dict(v) for k, v in block["routes"].items()}}
            if task != EVERYTHING_ELSE and task not in self.task_keys(block):
                raise Refused("unknown-task", "SkyrimNet does not have that task.")
            if self.locked(task, block):
                raise Refused("locked", LOCKED_WORDS.format(task=self._label(task)), leftAlone=[task])
            group = next((g for g in self.p.groups() if task in g), None) if task != EVERYTHING_ELSE else None
            source = block.get(EVERYTHING_ELSE) if task == EVERYTHING_ELSE else self._route_of(task, block, self.p.groups())
            clean = [self._valid_ai(task, None, a) for a in ais]
            if len(set(clean)) != len(clean):
                raise Refused("bad-choice", LIST_TWICE_WORDS)
            if len(clean) > max(routing.MAX_AIS, len(_flat(source))):          # nothing is added past the limit; a longer saved list can still be changed
                raise Refused("bad-choice", "Choose a model from the list.")
            have = (source or {}).get("how", "order")
            if len(clean) == 1:
                how = "order"
            elif how not in ("order", "turns", have):
                raise Refused("bad-choice", "Choose how they are used.")
            new = {"ais": clean, "how": how, "slow_limit_s": (source or {}).get("slow_limit_s")}
            if task == EVERYTHING_ELSE:
                block[EVERYTHING_ELSE] = new
            else:
                for m in (list(group) if group else [task]):
                    block["routes"][m] = dict(new)
            self.p.save_block(block)
            self._record(before, f"{self._label(task)}: its models changed")
            return self.read()

    async def default_everything_else(self, ai: str) -> str:
        """Set-up just gave the person an AI: when Everything else has no choice yet, make `ai` its first choice (one stamped, undoable change, like any other). Returns the line to say
        ("Everything else now uses ..."), or "" when nothing was changed (it was already set, or the model is not one that can be chosen). Never overwrites a choice."""
        if not ai or _flat(self.p.load_block().get(EVERYTHING_ELSE)):
            return ""
        try:
            await self.write_many([EVERYTHING_ELSE], None, ai, stamp=self.stamp_of(self.picture()))
        except Refused:
            return ""
        model, service = self.p.name_of(ai)
        return FIRST_DEFAULT_WORDS.format(service=service, model=model)

    async def _rollback(self, done: list) -> None:
        for port, snap in reversed(done):
            try:
                await _maybe(port.restore(snap))
            except Exception:
                pass

    def _what(self, tasks: list, service, model: str) -> str:
        names = ", ".join(self._label(t) for t in dict.fromkeys(tasks))
        short = "Inworld" if model == "inworld" else self.p.name_of(model)[0]          # (the cloud voice: the one choice that is not a model's id)
        return f"{names}: now {short}"

    async def apply_picture(self, picture: dict, *, stamp: Optional[str], what: str, replace=()) -> dict:
        """Put a whole picture in at once (a preset): every route, Everything else, Decisions and Voice together, one save, one Undo entry. All or nothing. A task set in Routing is
        left as it is (the answer's `note` says so) unless it is in `replace`; one Undo then brings it back as set in Routing."""
        with self._lock:
            self._check_stamp(stamp)
            before = self.picture()
            block = self.p.load_block()
            current = json.loads(json.dumps(block))
            block = {**block, "routes": json.loads(json.dumps(picture.get("routes") or {})), EVERYTHING_ELSE: picture.get(EVERYTHING_ELSE)}
            replace = set(replace) & set(current.get("set_in_routing") or [])
            unlocked = {k: {"route": current.get(EVERYTHING_ELSE) if k == EVERYTHING_ELSE else current["routes"].get(k), "settings": (current.get("task_settings") or {}).get(k)} for k in replace}
            left = self._keep_locked(current, block, replace)
            updated = self._changed_rows(current, block)
            done: list = []
            try:
                for which in (DECISIONS, VOICE):
                    port = self.p.decisions if which == DECISIONS else self.p.voice
                    want = picture.get(which)
                    if port is not None and want is not None and want != before.get(which):
                        done.append((port, before.get(which)))
                        await _maybe(port.restore(want))
                self.p.save_block(block)
            except Exception as e:
                await self._rollback(done)
                raise Refused("failed", "Change not saved · That change couldn't be made, so nothing changed.") from e
            self._record(before, what, unlocked)
            out = self.read()
            if left:
                out.update(note=left_alone_words(updated, len(left)), leftAlone=left)
            return out

    # ---- undo -------------------------------------------------------------------------------------------------------------------------------------------

    def _log(self) -> list:
        if not self.p.undo_path:
            return getattr(self, "_mem_log", [])
        try:
            with open(self.p.undo_path, encoding="utf-8") as f:
                raw = json.load(f)
            return [e for e in raw if isinstance(e, dict) and isinstance(e.get("before"), dict)] if isinstance(raw, list) else []
        except (OSError, ValueError):
            return []

    def _save_log(self, log: list) -> None:
        log = log[-UNDO_KEEP:]
        if not self.p.undo_path:
            self._mem_log = log
            return
        try:
            tmp = self.p.undo_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                readable_json.dump(log, f)
            os.replace(tmp, self.p.undo_path)
        except OSError:
            pass

    def _record(self, before: dict, what: str, unlocked: Optional[dict] = None) -> None:
        """Every write (one task, several, a preset later) leaves what the picture was, so `undo_last` can put it back."""
        entry = {"at": self.p.clock(), "what": what, "before": before}
        if unlocked:                                    # tasks that were set in Routing until this change replaced them
            entry["unlocked"] = unlocked
        self._save_log(self._log() + [entry])

    def after_routing_change(self, keys, block: dict) -> None:
        """A save, copy, switch back or undo on the Routing pages changed these tasks (`block`: as saved now). Every older Undo entry is brought up to date for them, so Quick
        Switch's Undo never takes back something done in Routing since, and never sets a task in Routing again that Routing has let go."""
        with self._lock:
            log = self._log()
            if not log:
                return
            routes = block.get("routes") or {}
            for entry in log:
                before = entry["before"]
                for k in keys:
                    if k == EVERYTHING_ELSE:
                        before[EVERYTHING_ELSE] = json.loads(json.dumps(block.get(EVERYTHING_ELSE)))
                    elif routes.get(k):
                        before.setdefault("routes", {})[k] = json.loads(json.dumps(routes[k]))
                    else:
                        (before.get("routes") or {}).pop(k, None)
                    (entry.get("unlocked") or {}).pop(k, None)
            self._save_log(log)

    def record_change(self, before: dict, what: str) -> None:
        """For writers that are not in this module (presets, part 3): they hand in `picture()` taken before the change."""
        with self._lock:
            self._record(before, what)

    async def undo_last(self, *, stamp: Optional[str]) -> dict:
        with self._lock:
            self._check_stamp(stamp)
            log = self._log()
            if not log:
                raise Refused("nothing-to-undo", NO_UNDO_WORDS)
            entry = log[-1]
            before = entry["before"]
            now = self.picture()
            block = self.p.load_block()
            current = json.loads(json.dumps(block))
            block = {**block, "routes": json.loads(json.dumps(before.get("routes") or {})), EVERYTHING_ELSE: before.get(EVERYTHING_ELSE)}
            left = self._keep_locked(current, block)          # Quick Switch's Undo never changes a task set in Routing
            for k, was in (entry.get("unlocked") or {}).items():
                if k in (current.get("set_in_routing") or []) or not was.get("route"):
                    continue
                if k == EVERYTHING_ELSE:
                    block[EVERYTHING_ELSE] = was["route"]
                else:
                    block["routes"][k] = was["route"]
                block["set_in_routing"] = list(block.get("set_in_routing") or []) + [k]
                if was.get("settings"):
                    block["task_settings"] = {**(block.get("task_settings") or {}), k: was["settings"]}
                for old in ("overrides", "tested"):
                    block[old] = {key: v for key, v in (block.get(old) or {}).items() if key != k}
            updated = self._changed_rows(current, block)
            done: list = []
            try:
                for which in (DECISIONS, VOICE):
                    port = self.p.decisions if which == DECISIONS else self.p.voice
                    if port is not None and before.get(which) is not None and before.get(which) != now.get(which):
                        done.append((port, now.get(which)))
                        await _maybe(port.restore(before[which]))
                self.p.save_block(block)
            except Exception as e:
                await self._rollback(done)
                raise Refused("failed", "Couldn't undo · That couldn't be undone, so nothing changed.") from e
            self._save_log(log[:-1])
            out = self.read()
            out["undone"] = entry["what"]
            if left:
                out.update(note=left_alone_words(updated, len(left)), leftAlone=left)
            return out
