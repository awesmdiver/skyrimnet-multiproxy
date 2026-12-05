"""A character's own model in SkyrimNet wins (5.0, 2026-12-04).

SkyrimNet lets a player give one character (or a group of characters) their own model: Characters > (a character) > Overrides > Dialogue Model, with provider MultiProxy and a
model such as `geminicli/gemini-4-carbon-low` (or a rotation of several). SkyrimNet then sends that character's lines to MultiProxy asking for that model. When the job has a
route in MultiProxy's Routing tab, the route used to answer instead; now the character's own model is asked first and the route is its fallback (multiproxy._answer_by_route).

Where the names come from:
  * **SkyrimNet's dashboard** (read only, skyrimnet_dashboard.Dashboard: `list-overrides`, then `get-override` for each character and group). Every `model_name` found anywhere in
    an override's data counts (today the Dialogue Model section, `openrouter.model_name`; any other section SkyrimNet adds later is covered the same way). Read on start, after a
    game load, and every REFRESH_S, in a thread, never on a request's path.
  * **SkyrimNet's request log** (`openrouter_input.log`), only while the dashboard can't be read: an entry tagged `override: <character id>` names its model. This is a backup
    for when SkyrimNet's page isn't answering; on its own it is never the only way once the dashboard answers.

Never: the reserved name `multiproxy`, `job/<task>` and `multiproxy/<task>` names (they are MultiProxy's own), and a name SkyrimNet's own settings also use for that job (then
the route is what the player set for it: a character's request can't be told apart from anyone else's). Nothing is ever written to SkyrimNet. Names only; nothing else kept.
"""
import re
import threading
import time
from typing import Callable, Iterable, Optional

REFRESH_S = 300.0           # read SkyrimNet's overrides again after this long
RETRY_S = 60.0              # after a failed read, try again after this long
MAX_OVERRIDES = 2000        # the most overrides read in one refresh (a huge list is cut, never a reason to keep reading for minutes)

_LOG_TAG = re.compile(r"(?:^|[\s\[(,])override:\s*([A-Za-z0-9_.\-]+)", re.I)
_LOG_HEAD = re.compile(r"^\[\d{4}-\d\d-\d\d \d\d:\d\d:\d\d")
_LOG_MODEL = re.compile(r'^\s*"model":\s*"([^"]*)"')


def split_names(value) -> list:
    """The model names of a `model_name` value: one name, or a comma list (a rotation)."""
    if not isinstance(value, str):
        return []
    return [p.strip() for p in value.split(",") if p.strip()]


def names_in(data) -> list:
    """Every model name set anywhere in one override's data (each `model_name` value, at any depth)."""
    out: list = []

    def walk(v, depth=0):
        if depth > 8:
            return
        if isinstance(v, dict):
            for k, x in v.items():
                if k == "model_name":
                    out.extend(split_names(x))
                else:
                    walk(x, depth + 1)
        elif isinstance(v, list):
            for x in v:
                walk(x, depth + 1)
    walk(data)
    return out


def is_own_name(name: str) -> bool:
    """MultiProxy's own names, never a character's model: `multiproxy`, `multiproxy/<task>`, `job/<task>`."""
    low = (name or "").strip().lower()
    return low == "multiproxy" or low.startswith("multiproxy/") or low.startswith("job/")


def job_name(name: str) -> str:
    """`job/Companion` -> 'companion' (spaces become dashes); "" for anything that is not a `job/` name."""
    low = (name or "").strip().lower()
    if not low.startswith("job/"):
        return ""
    return "-".join(low[4:].split())


def names_from_log(text: str) -> set:
    """Model names of SkyrimNet log entries tagged `override: <id>` (an entry: from one `[time] ...` head line to the next). Only the tag and the top `"model"` line are read."""
    found: set = set()
    tagged, model = False, ""
    for line in text.splitlines():
        if _LOG_HEAD.match(line):
            if tagged and model:
                found.update(split_names(model))
            tagged, model = bool(_LOG_TAG.search(line)), ""
            continue
        if not model:
            m = _LOG_MODEL.match(line)
            if m:
                model = m.group(1)
                continue
            if not tagged and _LOG_TAG.search(line) and len(line) < 120:          # (a short tag line near the top; never a prompt's text)
                tagged = True
    if tagged and model:
        found.update(split_names(model))
    return {n for n in found if not is_own_name(n)}


class CharacterModels:
    """The model names SkyrimNet's characters (and groups) have set as their own. `names()` is cheap and never reads anything; `refresh_if_due()` starts one read in a thread
    when it is time. `dashboard_fn()` gives a skyrimnet_dashboard.Dashboard; `log_text_fn()` the new part of SkyrimNet's request log (or "")."""

    def __init__(self, dashboard_fn: Callable[[], object], log: Callable[[str], None], clock: Callable[[], float] = time.time,
                 log_text_fn: Optional[Callable[[], str]] = None):
        self.dashboard_fn, self.log, self.clock, self.log_text_fn = dashboard_fn, log, clock, log_text_fn
        self._from_dashboard: Optional[frozenset] = None          # None: not read (or can't be read right now)
        self.on_jobs: Optional[Callable[[dict], None]] = None
        self._jobs: Optional[dict] = None          # {"companion": ["Serana", ...]}: who asks for each `job/<name>` (custom routes); the last good read is kept when a read fails
        self._from_log: set = set()
        self._next_at = 0.0
        self._busy = threading.Lock()
        self._unreadable_logged = False
        self.readable: Optional[bool] = None

    def names(self) -> frozenset:
        """The names now, lower case: the dashboard's when it was read, else what SkyrimNet's log tagged as a character's own."""
        if self._from_dashboard is not None:
            return self._from_dashboard
        return frozenset(self._from_log)

    def job_users(self) -> Optional[dict]:
        """{name after `job/`, lower case: [the characters and groups whose override asks for it]} from the last good read; None when SkyrimNet was never read."""
        return None if self._jobs is None else {k: list(v) for k, v in self._jobs.items()}

    def is_character_model(self, name: str) -> bool:
        return bool(name) and not is_own_name(name) and name.strip().lower() in self.names()

    def soon(self) -> None:
        """Read again at the next chance (a game was just loaded)."""
        self._next_at = 0.0

    def refresh_if_due(self, background: bool = True) -> None:
        if self.clock() < self._next_at or self._busy.locked():
            return
        if background:
            threading.Thread(target=self.refresh, name="character-models", daemon=True).start()
        else:
            self.refresh()

    def refresh(self) -> None:
        if not self._busy.acquire(blocking=False):
            return
        try:
            self._next_at = self.clock() + REFRESH_S
            try:
                d = self.dashboard_fn()
                found: set = set()
                jobs: dict = {}
                for e in d.list_overrides()[:MAX_OVERRIDES]:
                    o = d.get_override(e["key"], e["type"])
                    if o.exists:
                        names = names_in(o.data)
                        found.update(n.lower() for n in names if not is_own_name(n))
                        for n in names:
                            job = job_name(n)
                            who = e.get("name") or e["key"]          # (the character's name as SkyrimNet shows it, else the override's file key)
                            if job and who not in jobs.setdefault(job, []):
                                jobs[job].append(who)
                self._jobs = jobs
                if self.on_jobs is not None:
                    self.on_jobs(dict(jobs))          # (custom routes: names SkyrimNet uses join Routing's Custom list)
                if found != set(self._from_dashboard or ()):
                    self.log(f"routing: {len(found)} model(s) set as a character's own in SkyrimNet" if found else "routing: no character has their own model in SkyrimNet")
                self._from_dashboard, self.readable, self._unreadable_logged = frozenset(found), True, False
            except Exception as e:
                self._next_at = self.clock() + RETRY_S
                self._from_dashboard, self.readable = None, False
                if not self._unreadable_logged:
                    self._unreadable_logged = True
                    self.log(f"routing: couldn't read SkyrimNet's character settings ({e.__class__.__name__}); a character's own model is only known from SkyrimNet's log until it can")
                self._read_log()
        finally:
            self._busy.release()

    def _read_log(self) -> None:
        if self.log_text_fn is None:
            return
        try:
            self._from_log |= {n.lower() for n in names_from_log(self.log_text_fn() or "")}
        except Exception:
            pass


def first_choices(sent: str, own: Iterable[str], expand: Callable[[str], list], base_names: Iterable[str]) -> list:
    """The models to ask first for a request that asked for `sent`: its names when they are a character's own model (`own`, lower case), else []. A name SkyrimNet's own
    settings also use for this job (`base_names`) is not a character's: then the route answers, as before."""
    if not sent or is_own_name(sent):
        return []
    names = expand(sent.strip())
    base = {str(b).strip().lower() for b in base_names}
    own = set(own)
    if not any(n.lower() in own and n.lower() not in base for n in names):
        return []
    return [n for n in names if not is_own_name(n)]
