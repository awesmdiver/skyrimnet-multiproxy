"""Routing (step 1, 2026-10-02): which job a request is, which AIs may answer it, in which order, and what happens when one doesn't.

Nothing from MultiProxy is imported here (so it is tested on its own); multiproxy.py hands in what it knows (how to name an AI, what class it is, the clock).

A player who never sets a route sees no change: a request with no route for its job is answered exactly as before, by the model name it asked for.

Parts:
  1. The job of a request: the author's hint (one named place, empty until SkyrimNet defines it), an explicit `job/<name>` model, or our own recognition from the
     request's structure plus SkyrimNet's own per-job settings (max tokens, temperature), with the first words of the prompt only to split a tie. Measured in
     docs/plans/2026-10-02-routing-measurements.md.
  2. Routes: per job an ordered list of AIs and a way of choosing (Primary, then backups; Take turns; Fastest right now). The saved shapes 5.0 adds beside them are in
     routing_shapes.py and the calls that save them in routing_store.py.
  3. Hand-over: a failure, "busy" or an empty reply passes the line to the next AI; an AI that keeps failing rests for a while (never all of them: the last
     one standing is always tried). No hand-over for slowness unless the player turns it on. A model on this device that is only loading is passed over without
     being counted (multiproxy.py marks the error while its load check runs).
"""
import asyncio
import json
import os
import re
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Optional

import fine_tune
import job_names
import routing_shapes
import tested_settings
from routing_openings import OPENINGS
import readable_json

# ---- jobs -------------------------------------------------------------------------------------------------------------------------------------------------

OTHER = "other"
# The jobs MultiProxy knows by key, in the order they are listed (the `variants` keys of SkyrimNet's settings file; "dialogue" is the provider's own model name).
# Their NAMES and DESCRIPTIONS are not here: they come from SkyrimNet itself (job_names.py), so a player sees what SkyrimNet shows. A job from another mod, or one
# SkyrimNet adds later, is found from SkyrimNet's files and its settings and needs nothing added here.
JOB_ORDER = (
    "dialogue", "AgentDefault", "CharacterProfileGeneration", "DiaryGeneration", "UniversalTranslator", "action_evaluation", "agencyengine_impulse",
    "agencyengine_resolve", "combat", "decisions", "gamemaster_evaluation", "intel_story_dm", "memory", "meta", "narrative_engine_composer",
    "narrative_engine_director", "sever_background", "snrom_background", "vision", "vision_quality",
)
JOB_KEY = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")             # what a job key may look like (any job a mod adds)
# What MultiProxy called some jobs before it read their names from SkyrimNet (the labels it made up, and the spaced-out title it made from a key). Rows stored under
# these in the Speeds history are shown under the job's current name; nothing stored is ever rewritten.
LEGACY_LABELS = {
    "Companion Impulses": "agencyengine_impulse", "Event Sorting": "agencyengine_resolve", "Social and Story Events": "intel_story_dm", "Narrative Composer": "narrative_engine_composer",
    "Narrative Director": "narrative_engine_director", "Companion Relationships": "sever_background", "Relationship Changes": "snrom_background",
    **{" ".join(re.sub(r"(?<!^)(?=[A-Z])", " ", k.replace("_", " ")).split()).title(): k for k in JOB_ORDER if "_" in k and k not in ("action_evaluation", "gamemaster_evaluation")},
}
STREAMED_JOBS = ("dialogue", "combat")             # the two jobs SkyrimNet streams
IMAGE_JOBS = ("vision", "vision_quality")          # Vision - Quality (SkyrimNet, 2026-12-04): the player's own captures, with pictures like Vision
DIALOGUE_GROUP = ("dialogue", "combat")
HOW_HINT, HOW_NAME, HOW_RECOGNISED = "hint", "name", "recognised"

# The author's routing hint (agreed with SkyrimNet's author, names not defined yet): when he defines the header, put its name here and `job_from_hint` answers.
HINT_HEADERS: tuple = ()

EXPLICIT_PREFIX = "job/"
# The one reserved model name (director, 2026-11-22): a request that carries it is managed here (Quick switch). Anything else is SkyrimNet's own choice.
RESERVED_MODEL = "multiproxy"
EVERYTHING_ELSE = "everything_else"                   # the job name a request answered by the "Everything else" route is recorded under


QS_PREFIX = RESERVED_MODEL + "/"                      # `multiproxy/<task>` (2026-11-23): the same reserved name, saying which task it is for (the preset names each task this way)


def is_reserved(model) -> bool:
    """The Quick Switch name: plain `multiproxy`, or `multiproxy/<task>` (any task, even an unknown or empty one). A name that merely starts with it (`multiproxy-x/y`) is not."""
    m = str(model or "").strip().lower()
    return m == RESERVED_MODEL or m.startswith(QS_PREFIX)


def task_slug(text) -> str:
    """A task's name as a model name (director, 2026-12-03: "the model should be the same as the task name"): all lower case, spaces and underscores become hyphens, any
    character other than a letter, digit or hyphen is dropped, repeated hyphens collapse. 'Character Profiles' -> 'character-profiles', 'GameMaster' -> 'gamemaster',
    'narrative_engine_director' -> 'narrative-engine-director' (an add-on task SkyrimNet shows under its raw key)."""
    s = re.sub(r"[\s_]+", "-", str(text or "").strip().lower())
    s = re.sub(r"[^a-z0-9-]", "", s)
    return re.sub(r"-{2,}", "-", s).strip("-")


def quick_switch_name(key) -> str:
    """The one name a task is given (shown, copied and written into SkyrimNet): `multiproxy/<the task's name as SkyrimNet shows it, as task_slug>`, e.g. `multiproxy/gamemaster` for the
    job `gamemaster_evaluation`. A task with no usable key (or a name with nothing left) keeps plain `multiproxy`. The job key itself never changes (Routing, Speeds, Quick Switch).
    The old names (`multiproxy/<job key>`, any case) are still read as their task: job_from_name."""
    k = str(key or "").strip()
    if not JOB_KEY.match(k):
        return RESERVED_MODEL
    s = task_slug(real_label(k)) or task_slug(k)
    if not s:
        return RESERVED_MODEL
    # Since underscores became hyphens (#818) a mod's raw key can come out as another task's name: a mod's `ai_assistant` and SkyrimNet's AI Assistant would both be
    # `multiproxy/ai-assistant`, and one of the two could never be picked. That task keeps its own key as its name (`multiproxy/ai_assistant`), which job_from_name reads first.
    if any(o != k and task_slug(real_label(o)) == s for o in dict.fromkeys(list(JOB_ORDER) + list(job_names.NAMES.known_keys()))):
        return QS_PREFIX + k
    return QS_PREFIX + s


def quick_switch_in_use(settings) -> bool:
    """Whether Quick Switch is set up: any task has a saved choice, or "Everything else" does. Never set up = Classic use (the reserved name then answers like an unknown name)."""
    s = settings or {}
    return bool(s.get("routes")) or s.get("everything_else") is not None


# ---- custom routes (2026-12-04, design/mockup-your-own-names-in-routing.html Revision 2) ----
# A player makes up a name (`companion`) in Routing and gives it models like a task; in SkyrimNet a character's Overrides > Dialogue Model asks MultiProxy for `job/companion`.
# Each custom route has a fixed key, `custom.<8 hex>`, that never changes (a rename only changes its name, so its models, settings and history stay with it); its name is
# kept in the routing block's `custom` list ({"key", "name", "auto"}; `auto`: SkyrimNet sent it before the player made it). Names: lower-case letters, digits and dashes.
CUSTOM_PREFIX = "custom."
CUSTOM_NAME = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
CUSTOM_NAME_MAX = 40
MAX_CUSTOM = 100
CUSTOM_NAMES: dict = {}                 # custom key -> its name, as last read (label() uses it); filled by clean_settings


def is_custom(key) -> bool:
    return isinstance(key, str) and key.startswith(CUSTOM_PREFIX)


def new_custom_key(taken=()) -> str:
    while True:
        k = CUSTOM_PREFIX + os.urandom(4).hex()
        if k not in taken:
            return k


def clean_custom_name(text) -> str:
    """What the player typed, the way the name is kept: a leading `job/` dropped (any case), lower case, spaces become dashes. Not checked here (custom_name_problem)."""
    s = str(text or "").strip()
    if s.lower().startswith(EXPLICIT_PREFIX):
        s = s[len(EXPLICIT_PREFIX):]
    return re.sub(r"\s+", "-", s.strip().lower())


def is_builtin_name(name: str, known=()) -> bool:
    """True when `job/<name>` already means one of SkyrimNet's tasks (by key or by the name SkyrimNet shows): such a name can never be a custom route."""
    return bool(name) and job_from_name(EXPLICIT_PREFIX + name, known) is not None


def custom_name_problem(name: str, custom: list, known=(), keep_key: Optional[str] = None) -> str:
    """"" when `name` (already cleaned) can be a custom route's name; else "empty", "chars" (letters, digits and dashes only), "builtin" (a task's name) or "taken" (another
    custom route has it; `keep_key`: the route being renamed, which may keep its own name)."""
    if not name:
        return "empty"
    if len(name) > CUSTOM_NAME_MAX or not CUSTOM_NAME.match(name):
        return "chars"
    if is_builtin_name(name, known):
        return "builtin"
    if any(c["name"] == name and c["key"] != keep_key for c in custom or []):
        return "taken"
    return ""


def custom_key_of(name: str, custom: list) -> Optional[str]:
    n = str(name or "").strip().lower()
    return next((c["key"] for c in custom or [] if c["name"] == n), None)


def custom_name_of(key: str, custom: Optional[list] = None) -> str:
    if custom is not None:
        hit = next((c["name"] for c in custom if c["key"] == key), None)
        if hit:
            return hit
    return CUSTOM_NAMES.get(key) or "custom route"


def clean_custom(raw) -> list:
    """The routing block's `custom` list made safe: [{"key", "name", "auto"}], each key and name once, at most MAX_CUSTOM."""
    out, keys, names = [], set(), set()
    for c in raw if isinstance(raw, list) else []:
        if not isinstance(c, dict):
            continue
        key, name = c.get("key"), clean_custom_name(c.get("name"))
        if not is_custom(key) or not JOB_KEY.match(key) or key in keys or not name or name in names or len(name) > CUSTOM_NAME_MAX or not CUSTOM_NAME.match(name):
            continue
        keys.add(key)
        names.add(name)
        out.append({"key": key, "name": name, "auto": c.get("auto") is True})
        if len(out) >= MAX_CUSTOM:
            break
    return out


def label(key: str) -> str:
    """The name a page shows for this job (SkyrimNet's own; a job another mod adds: a readable form of its raw name); a custom route's own name."""
    if is_custom(key):
        return custom_name_of(key)
    return "Other" if key == OTHER else job_names.NAMES.name(key)


def real_label(key: str) -> str:
    """The same, with a mod's job under its raw name: what model names are made from and matched against."""
    if is_custom(key) or key == OTHER:
        return label(key)
    return job_names.NAMES.real_name(key)


def about(key: str) -> str:
    return "" if key == OTHER else job_names.NAMES.info(key)["about"]


def order_of(key: str) -> int:
    return JOB_ORDER.index(key) if key in JOB_ORDER else len(JOB_ORDER)


def current_role_label(lbl: str) -> str:
    """A label stored in the Speeds history before names came from SkyrimNet, shown under the job's current name."""
    key = LEGACY_LABELS.get(lbl)
    return label(key) if key else lbl


def label_of(keys) -> str:
    """'Dialogue', or 'Dialogue and Combat' when several jobs can't be told apart (each by the name SkyrimNet shows)."""
    names = [label(k) for k in keys]
    if len(names) <= 2:
        return " and ".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def job_from_hint(headers) -> Optional[str]:
    """The job the author's hint names, or None (always None until HINT_HEADERS is filled in)."""
    if not HINT_HEADERS:
        return None
    try:
        lowered = {str(k).lower(): v for k, v in headers.items()}
    except Exception:
        return None
    for name in HINT_HEADERS:
        value = str(lowered.get(name.lower()) or "").strip()
        if JOB_KEY.match(value):
            return value
    return None


def job_from_name(model: str, known=(), custom=None) -> Optional[str]:
    """`job/memory` or `multiproxy/memory` (a job's key or the name SkyrimNet shows, any case) -> 'memory'; anything else None (plain `multiproxy`, an unknown task, an empty one).
    `known` adds the job keys SkyrimNet's settings have. A job's own key always wins over another job's shown name (a mod's `narrative_director` is not the task SkyrimNet
    shows as "Narrative Director").
    `custom` (the routing block's custom list; None: not looked at): a `job/<name>` that is no task is a custom route: its key when the list has the name, else
    "custom:<name>" (a name SkyrimNet sent before the player made it; the caller adds it). Built-in tasks always win; `multiproxy/<name>` is never a custom route."""
    m = (model or "").strip()
    low = m.lower()
    prefix = EXPLICIT_PREFIX if low.startswith(EXPLICIT_PREFIX) else QS_PREFIX if low.startswith(QS_PREFIX) else None
    if prefix is None:
        return None
    builtin = _builtin_from_name(m, prefix, known)
    if builtin or custom is None or prefix != EXPLICIT_PREFIX:
        return builtin
    name = clean_custom_name(m)
    if not name or len(name) > CUSTOM_NAME_MAX or not CUSTOM_NAME.match(name):
        return None
    return custom_key_of(name, custom) or "custom:" + name


def _builtin_from_name(m: str, prefix: str, known=()) -> Optional[str]:
    rest = m[len(prefix):].strip()
    name = rest.lower().replace(" ", "_")
    glued = lambda t: task_slug(t).replace("-", "")
    keys = list(dict.fromkeys(list(JOB_ORDER) + list(job_names.NAMES.known_keys()) + list(known)))
    exact = next((key for key in keys if name == key.lower()), None)          # the old names (`multiproxy/gamemaster_evaluation`) and `job/<key>`
    if exact:
        return exact
    slug = task_slug(rest)
    return next((key for key in keys if name == real_label(key).lower().replace(" ", "_")), None) or (
        next((key for key in keys if task_slug(real_label(key)) == slug), None) or          # the task's own name: `multiproxy/character-profiles`
        next((key for key in keys if task_slug(key) == slug), None) or          # one made while SkyrimNet showed a mod's task under its raw key
        next((key for key in keys if glued(real_label(key)) == glued(rest) or glued(key) == glued(rest)), None) if slug else None)          # the first form, underscores dropped (`narrativeenginedirector`)


# ---- what SkyrimNet's own settings say about each job ---------------------------------------------------------------------------------------------------------

def settings_table(doc: Optional[dict]) -> dict:
    """{job key: {"max_tokens", "temperature", "timeout", "models"}} from the provider block of SkyrimNet's settings file: variants' `default_params` over the
    provider's own. Only these numbers are ever read from it (never a key)."""
    out: dict = {}
    if not isinstance(doc, dict):
        return out
    base = doc.get("default_params") if isinstance(doc.get("default_params"), dict) else {}

    def num(v):
        return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None

    names = _names(doc.get("model_name"))
    out["dialogue"] = {"max_tokens": num(base.get("max_tokens")), "temperature": num(base.get("temperature")), "timeout": num(doc.get("timeout")), "models": names,
                       "providers": _provider_ids(doc.get("model_params"), names)}
    variants = doc.get("variants") if isinstance(doc.get("variants"), dict) else {}
    for key, v in variants.items():
        if not isinstance(v, dict):
            continue
        dp = {**base, **(v.get("default_params") if isinstance(v.get("default_params"), dict) else {})}
        names = _names(v.get("model_name"))
        out[str(key)] = {"max_tokens": num(dp.get("max_tokens")), "temperature": num(dp.get("temperature")), "timeout": num(v.get("timeout")), "models": names,
                         "providers": _provider_ids(v.get("model_params"), names)}
    return out


def _provider_ids(params, names: list) -> list:
    """The provider id SkyrimNet gives each model of a job (`model_params[].provider_id`, in the same order as the model names; one id covers them all). None where it is not said.
    Only the id is read, never anything else from that list (no key)."""
    ids = [(p.get("provider_id") if isinstance(p, dict) else None) for p in params] if isinstance(params, list) else []
    ids = [str(i).strip() if isinstance(i, str) and i.strip() else None for i in ids]
    if len(ids) == len(names):
        return ids
    if len(ids) == 1:
        return ids * len(names)
    return [None] * len(names)


# Providers SkyrimNet can send a job to straight from itself that MultiProxy does not carry. Named only when the provider id says so (the ids are the player's own names for
# SkyrimNet's providers, so anything else is left alone rather than guessed). OpenRouter was removed from MultiProxy on SkyrimNet's author's request (2026-09-30).
ELSEWHERE_PROVIDERS = {"openrouter": "OpenRouter", "fateless": "Fateless"}          # (Fateless: SkyrimNet's own hosted service; its Action Evaluation default is `fateless/actions` with provider id `fateless`)


def elsewhere_name(provider_id) -> Optional[str]:
    """"OpenRouter" when this provider id is one MultiProxy does not carry, else None."""
    low = str(provider_id or "").lower()
    return next((name for key, name in ELSEWHERE_PROVIDERS.items() if key in low), None)


def _names(v) -> list:
    if v is None:
        return []
    if isinstance(v, list):
        return [str(x).strip() for x in v if str(x).strip()]
    return [s.strip() for s in str(v).split(",") if s.strip()]


# ---- recognising the job ---------------------------------------------------------------------------------------------------------------------------------

_PERSONA = re.compile(r"^You are [^,\n]{1,40}, an? (?:Fe)?[Mm]ale [A-Za-z ]{2,20} in Skyrim")
_ACTION = re.compile(r"^You select the single most appropriate action for \S+")
_JUDGE = re.compile(r"^You judge how much a conversation actually changed how \S+")


OPENING_CHARS = 70                 # only this much of a prompt is ever looked at (and none of it kept)


def opening_key(text: str, words: int = 7) -> str:
    """The first words of a prompt, with an NPC's name taken out (SkyrimNet writes the same prompt for every NPC)."""
    s = " ".join((text or "")[:OPENING_CHARS * 2].split())[:OPENING_CHARS]
    if _PERSONA.match(s):
        return "PERSONA"
    if _ACTION.match(s):
        return "You select the single most appropriate action"
    if _JUDGE.match(s):
        return "You judge how much a conversation actually changed how"
    return " ".join(s.split()[:words])


@dataclass
class Features:
    """What a request shows of itself (nothing is kept: the prompt's text is cut to its opening)."""
    stream: bool = False
    images: int = 0
    questions: bool = False
    messages: int = 0
    max_tokens: Optional[float] = None
    temperature: Optional[float] = None
    opening: str = ""                  # opening_key of the system prompt, or of the first user message when there is no system prompt


def make_features(*, stream: bool, images: int, questions: bool, messages: int, max_tokens, temperature, system_text: str = "", first_user_text: str = "") -> Features:
    """Everything recognition looks at, from the parts of a request (the prompt's text is reduced to its opening here and nowhere kept)."""
    num = lambda v: float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None
    return Features(stream=bool(stream), images=int(images), questions=bool(questions), messages=int(messages), max_tokens=num(max_tokens), temperature=num(temperature),
                    opening=opening_key(system_text) if (system_text or "").strip() else opening_key(first_user_text, 4))


@dataclass
class Recognition:
    keys: tuple                        # one job, or several that can't be told apart; (OTHER,) when unknown
    how: str                           # hint | name | recognised
    certain: bool = True               # False when it is a guess (shown as "Looks like ...")

    @property
    def key(self) -> str:
        return self.keys[0]

    @property
    def label(self) -> str:
        return label_of(self.keys)

    @property
    def known(self) -> bool:
        return self.keys != (OTHER,)


def _same(a, b) -> bool:
    return a is not None and b is not None and abs(float(a) - float(b)) < 1e-9


def recognise(f: Features, table: dict, openings: Optional[dict] = None) -> Recognition:
    """Structure first, SkyrimNet's own numbers next, the prompt's opening only to split a tie. A job never seen (or a request that fits nothing) is OTHER."""
    openings = OPENINGS if openings is None else openings
    if f.questions:
        return Recognition(("decisions",), HOW_RECOGNISED, True)
    known = [k for k in (table or {}) if k != "decisions"]
    pool = set(known) | {"dialogue"}
    if not table:                                          # SkyrimNet not linked: shape is all there is
        if f.images:
            return Recognition(("vision",), HOW_RECOGNISED, True)
        if f.stream and f.messages > 10:
            return Recognition(DIALOGUE_GROUP, HOW_RECOGNISED, False)
        return Recognition((OTHER,), HOW_RECOGNISED, False)
    shaped = {j for j in pool if (j in IMAGE_JOBS) == (f.images > 0) and (j in STREAMED_JOBS) == f.stream}
    if f.images:
        shaped = {j for j in pool if j in IMAGE_JOBS} or {"vision"}
    by_numbers = {j for j in shaped if (table.get(j, {}).get("max_tokens") is None or f.max_tokens is None or _same(table[j]["max_tokens"], f.max_tokens))
                  and (table.get(j, {}).get("temperature") is None or f.temperature is None or _same(table[j]["temperature"], f.temperature))}
    cands = by_numbers
    certain = True
    if len(cands) != 1:
        certain = False
        said = openings.get(f.opening)
        if said:
            narrowed = {j for j in (cands or shaped) if j in said}
            if narrowed:
                cands = narrowed
        if not cands:                                      # SkyrimNet was set differently from what it sent: let the shape and the opening speak
            cands = {j for j in shaped if j in (openings.get(f.opening) or ())}
    if not cands:
        return Recognition((OTHER,), HOW_RECOGNISED, False)
    keys = tuple(sorted(cands, key=order_of))
    return Recognition(keys, HOW_RECOGNISED, certain and len(keys) == 1)


def indistinguishable_groups(table: dict) -> list:
    """Jobs whose shape and numbers are identical, so the prompt's opening is all that tells them apart (for the status: 'Dialogue and Combat')."""
    groups: dict = defaultdict(list)
    for k, v in (table or {}).items():
        if k == "decisions":
            continue
        groups[((k in IMAGE_JOBS), (k in STREAMED_JOBS), v.get("max_tokens"), v.get("temperature"))].append(k)
    return [sorted(g) for g in groups.values() if len(g) > 1]


def exactly_named(table: dict, seen: Optional[dict] = None, also=()) -> set:
    """The jobs SkyrimNet names exactly (2026-10-24): its settings give the job the model `job/<key>`, or MultiProxy has seen it asked for by that name (or by the hint
    header; `seen` is {job key: how it was last known}). Such a job is told apart by its name, so it leaves any group; `also` adds the ones seen in this run."""
    named = {k for k in also if isinstance(k, str)}
    for k, v in (table or {}).items():
        if k != "decisions" and any(job_from_name(m, (k,)) == k for m in (v.get("models") or []) if isinstance(m, str)):
            named.add(k)
    for k, how in (seen or {}).items():
        if isinstance(k, str) and "/" not in k and k != "decisions" and how in (HOW_NAME, HOW_HINT):
            named.add(k)
    return named


def without_named(table: dict, named=()) -> dict:
    """The job table with the exactly-named jobs taken out: what recognising a request by its shape, and grouping the rest, should look at."""
    return {k: v for k, v in (table or {}).items() if k not in named} if named else table


def hard_groups(table: dict, openings: Optional[dict] = None, named=()) -> list:
    """Jobs MultiProxy can't tell apart even with the prompt's opening: same shape and numbers, and openings that overlap (or one we have never seen), so they
    have to move together. Fewer than `indistinguishable_groups`, which only looks at shape and numbers. A job in `named` (see `exactly_named`) is never in one."""
    openings = OPENINGS if openings is None else openings
    table = without_named(table, named)
    seen: dict = defaultdict(set)
    for key, jobs in openings.items():
        for j in jobs:
            seen[j].add(key)
    out = []
    for group in indistinguishable_groups(table):
        parent = {j: j for j in group}

        def find(x):
            while parent[x] != x:
                x = parent[x]
            return x
        for i, a in enumerate(group):
            for b in group[i + 1:]:
                if not seen[a] or not seen[b] or (seen[a] & seen[b]):
                    parent[find(a)] = find(b)
        comps: dict = defaultdict(list)
        for j in group:
            comps[find(j)].append(j)
        out += [sorted(c, key=order_of) for c in comps.values() if len(c) > 1]
    return out


# ---- routes (settings) -----------------------------------------------------------------------------------------------------------------------------------

HOWS = ("order", "turns", "fastest")                   # ("free" and "cheapest" are gone, 2026-11: they read as "order" with the same list, and are named in a notice once)
HOW_LABELS = {"order": "Primary, then backups", "turns": "Take turns", "fastest": "Fastest right now"}
DEFAULT_REST = {"failures": 3, "within_s": 60.0, "for_s": 120.0}
DEFAULT_SLOW = {"enabled": False, "streamed_dialogue": False}
SLOW_MIN_S, SLOW_MAX_S, SLOW_FACTOR, SLOW_NEEDS = 5.0, 10.0, 2.5, 8
# What goes first when an AI is at its limit (spec part 3): one ordered list of jobs, saved in settings. The default puts the jobs a player notices in the game ahead
# of the background ones. A waiting request moves up one place in the order for every AGING_S seconds it has waited, so nothing waits forever.
DEFAULT_PRIORITY = ("dialogue", "combat", "decisions", "vision", "vision_quality")
DEFAULT_AGING_S = 5.0
AGING_RANGE_S = (1.0, 120.0)
# Voice goes first (5.0, 2026-12-04): in every waiting line MultiProxy holds, a request for a TALKING job is let in before any waiting background request, whatever the
# order above says (the order still decides among the talking jobs, and among the background ones). Talking = what SkyrimNet streams as spoken lines: Dialogue and
# Combat (the jobs `recognise` finds from a streamed request), by the task keys MultiProxy already gives a request; never from its text. Everything else (Memory,
# Diary, summaries, Decisions, Vision, a mod's job, a request we didn't recognise) is background. A background request is never dropped: once it has waited
# VOICE_FIRST_LIMIT_S it goes before the talking ones, and while it is being held back for them its line's own timeout is extended by that much.
TALKING_JOBS = frozenset({"dialogue", "combat"})
VOICE_FIRST_LIMIT_S = 30.0


def is_talking(keys) -> bool:
    """True when a request's task keys (a tuple, or one key; "dialogue/combat" for tasks that can't be told apart) name a talking job. No keys: not talking."""
    if not keys:
        return False
    if isinstance(keys, str):
        keys = (keys,)
    return any(part in TALKING_JOBS for k in keys for part in str(k or "").split("/"))
EXPLICIT_MIN_S = 2.5               # a limit the player sets for a job is never shorter than SkyrimNet's own floor
MAX_AIS = 12                       # the most models the older controls (Quick Switch) will ADD to a task. A saved list is never cut to it, or to anything.


def _clean_route(r: Any) -> Optional[dict]:
    if not isinstance(r, dict):
        return None
    ais = [str(a).strip() for a in (r.get("ais") or []) if str(a).strip()]
    how = r.get("how") if r.get("how") in HOWS else "order"
    slow = r.get("slow_limit_s")
    slow = float(slow) if isinstance(slow, (int, float)) and not isinstance(slow, bool) and slow > 0 else None
    if not ais:
        return None
    return {"ais": ais, "how": how, "slow_limit_s": slow}


def clean_settings(raw: Any) -> dict:
    """Whatever is in config.json under `routing`, made safe: only known jobs, known ways, numbers in range. An empty answer means "no routing"."""
    raw = raw if isinstance(raw, dict) else {}
    routes = {}
    for key, r in (raw.get("routes") or {}).items() if isinstance(raw.get("routes"), dict) else []:
        if isinstance(key, str) and JOB_KEY.match(key):
            c = _clean_route(r)
            if c:
                routes[key] = c
    rest = dict(DEFAULT_REST)
    if isinstance(raw.get("rest"), dict):
        for k, lo, hi in (("failures", 1, 20), ("within_s", 5, 3600), ("for_s", 10, 3600)):
            v = raw["rest"].get(k)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                rest[k] = min(hi, max(lo, v))
        rest["failures"] = int(rest["failures"])
    slow = dict(DEFAULT_SLOW)
    if isinstance(raw.get("slow_handover"), dict):
        slow["enabled"] = bool(raw["slow_handover"].get("enabled"))
        slow["streamed_dialogue"] = bool(raw["slow_handover"].get("streamed_dialogue"))
    aging = DEFAULT_AGING_S
    v = raw.get("aging_s")
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        aging = min(AGING_RANGE_S[1], max(AGING_RANGE_S[0], float(v)))
    priority = []
    for k in raw.get("priority") if isinstance(raw.get("priority"), list) else []:
        if isinstance(k, str) and JOB_KEY.match(k) and k not in priority:
            priority.append(k)
    off = [x.strip() for x in (raw.get("keep_loaded_off") if isinstance(raw.get("keep_loaded_off"), list) else []) if isinstance(x, str) and x.strip()]
    split = [k for k in (raw.get("split_copied") if isinstance(raw.get("split_copied"), list) else []) if isinstance(k, str) and JOB_KEY.match(k)]
    everything_else = _clean_route(raw.get("everything_else"))
    routed = set(routes) | ({EVERYTHING_ELSE} if everything_else else set())
    custom = clean_custom(raw.get("custom"))
    CUSTOM_NAMES.update({c["key"]: c["name"] for c in custom})
    return {"custom": custom, "split_copied": list(dict.fromkeys(split))[:128], "routes": routes, "everything_else": everything_else, "rest": rest, "slow_handover": slow, "priority": priority[:128], "aging_s": aging, "overrides": fine_tune.clean_overrides(raw.get("overrides")), "tested": tested_settings.clean_switches(raw.get("tested")),
            "keep_loaded_off": list(dict.fromkeys(off))[:64], **routing_shapes.clean_new_fields(raw, routed)}


def priority_order(settings: dict, shown=()) -> list:
    """The one ordered list of jobs for what goes first: the player's saved order, else the default (Dialogue, Combat, Decisions, Vision, then the background jobs);
    any job in `shown` that isn't in it yet (a job a mod added, say) goes at the end."""
    saved = list(settings.get("priority") or [])
    order = saved if saved else list(DEFAULT_PRIORITY) + [k for k in JOB_ORDER if k not in DEFAULT_PRIORITY]
    order += [k for k in shown if k not in order]
    return order


def priority_rank(settings: dict, job_key: Optional[str]) -> int:
    """Where a request's job stands in the order, 0 = first. Jobs that can't be told apart (a/b) rank as the best of them; a job not in the list, or one we didn't
    recognise, ranks after every listed job (all equal: they keep first come first served among themselves)."""
    order = priority_order(settings)
    ranks = [order.index(k) for k in str(job_key or "").split("/") if k in order]
    return min(ranks) if ranks else len(order)


QUICK_TEST_HEADER = "X-MultiProxy-Quick-Test"     # the dashboard's Quick Test sends this: it always goes to the model it names, never through a route


def is_quick_test(headers) -> bool:
    try:
        return any(str(k).lower() == QUICK_TEST_HEADER.lower() for k in headers.keys())
    except Exception:
        return False


# ---- tasks a plain request left open ---------------------------------------------------------------------------------------------------------------------------

class UnsureBook:
    """The sets of tasks a plain `multiproxy` request could not be told apart between, as really seen (SkyrimNet's settings file does not always say what it sends, so the
    groups worked out from the file can miss one). Task keys only, never a prompt. Kept in a small file so a restart does not forget. A set goes when one of its tasks
    arrives by its own name."""

    def __init__(self, path: Optional[str] = None):
        self.path, self._lock = path, threading.Lock()
        self._sets: set = set()
        self._loaded = False

    def attach(self, path: Optional[str]) -> None:
        self.path, self._loaded, self._sets = path, False, set()

    def _load(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        if not self.path:
            return
        try:
            with open(self.path, encoding="utf-8") as f:
                raw = json.load(f)
            self._sets = {frozenset(s) for s in raw if isinstance(s, list) and len(s) > 1 and all(isinstance(k, str) and JOB_KEY.match(k) for k in s)}
        except (OSError, ValueError, TypeError):
            self._sets = set()

    def _save(self) -> None:
        if not self.path:
            return
        try:
            with open(self.path + ".tmp", "w", encoding="utf-8") as f:
                readable_json.dump(sorted(sorted(s) for s in self._sets), f)
            os.replace(self.path + ".tmp", self.path)
        except OSError:
            pass

    def note(self, keys) -> None:
        got = frozenset(keys)
        with self._lock:
            self._load()
            if len(got) > 1 and got not in self._sets:
                self._sets.add(got)
                self._save()

    def forget(self, key: str) -> None:
        with self._lock:
            self._load()
            keep = {s for s in self._sets if key not in s}
            if keep != self._sets:
                self._sets = keep
                self._save()

    def sets(self) -> list:
        with self._lock:
            self._load()
            return sorted(self._sets, key=sorted)


def tied_to_one_job(found: "Recognition", table: dict, openings: Optional[dict] = None, named=()) -> bool:
    """True when a request can safely be routed: exactly one job, or several the player can only move together (a hard group, which share one route by design).
    False for a guess across several jobs (or all of them): that request goes to the model it asked for."""
    if not found.known:
        return False
    if len(found.keys) == 1:
        return True
    keys = set(found.keys)
    return any(keys <= set(g) for g in hard_groups(table, openings, named))
def named_without_route(settings: dict, name: str, table: dict) -> tuple:
    """(route or None, where it came from: "group" | "model" | None) for a job asked for as `job/<name>` that has no route of its own. It is answered the way it was before the
    player named it: by the route of the jobs it could not be told apart from, else by the model names SkyrimNet sends for it (never a `job/` name, which is no model)."""
    group = next((g for g in hard_groups(table) if name in g), [name])
    route, _ = route_for(settings, group)
    if route:
        return route, "group"
    models = [m for m in (table.get(name) or {}).get("models", []) if m and not str(m).lower().startswith(EXPLICIT_PREFIX) and not is_reserved(m)]
    if models:
        return _clean_route({"ais": models}), "model"
    return None, None


def route_for(settings: dict, keys) -> tuple:
    """(route or None, job key it came from). Jobs that can't be told apart share one route: the first of them that has one is used."""
    for k in keys:
        r = settings.get("routes", {}).get(k)
        if r:
            return r, k
    return None, None


# ---- what we remember about each AI ------------------------------------------------------------------------------------------------------------------------

RECENT_S = 1800.0                  # first-word times older than half an hour are not used for "fastest right now"
EWMA_ALPHA = 0.35                  # the newest of the (up to 20) recent times counts 35%, the one before 23%, and so on
IN_FLIGHT_PENALTY_S = 0.75         # every request an AI is working on right now counts as this many seconds slower
FIRST_TRIES = 3                    # an AI with fewer measured first words than this is tried first (a fair first try); the penalty still spreads those


class FirstWordBook:
    def __init__(self, clock: Callable[[], float] = time.time):
        self.clock = clock
        self._by: dict = defaultdict(lambda: deque(maxlen=60))

    def add(self, ai: str, seconds: Optional[float], when: Optional[float] = None) -> None:
        if isinstance(seconds, (int, float)) and seconds > 0:
            self._by[ai].append((self.clock() if when is None else when, float(seconds)))

    def recent(self, ai: str) -> list:
        now = self.clock()
        return [s for t, s in list(self._by.get(ai, ())) if now - t <= RECENT_S][-20:]

    def ewma(self, ai: str) -> tuple:
        """(moving average of the recent first-word times, how many), recent ones weighing most; (None, 0) with no data."""
        xs = self.recent(ai)
        if not xs:
            return None, 0
        v = xs[0]
        for x in xs[1:]:
            v = EWMA_ALPHA * x + (1 - EWMA_ALPHA) * v
        return v, len(xs)

    def median(self, ai: str, minimum: int = SLOW_NEEDS) -> Optional[float]:
        xs = sorted(s for _, s in list(self._by.get(ai, ()))[-30:])
        return xs[len(xs) // 2] if len(xs) >= minimum else None


class LoadBook:
    def __init__(self):
        self.n: dict = defaultdict(int)

    def start(self, ai: str) -> None:
        self.n[ai] += 1

    def finish(self, ai: str) -> None:
        self.n[ai] = max(0, self.n[ai] - 1)


class RestBook:
    """Three failures in a row within a minute rest an AI for two minutes (settings). One blip never does; a success clears the count."""

    def __init__(self, clock: Callable[[], float] = time.time):
        self.clock = clock
        self._fails: dict = defaultdict(list)
        self._until: dict = {}
        self._why: dict = {}
        self._trial: dict = {}                  # an AI whose rest was ended early ("Try now"): {ai: True while one request is trying it}

    def end_early(self, ai: str) -> bool:
        """"Try now": end this AI's rest. It is then on trial: one request at a time tries it (the others pass it by, as while it rested) until one of them gets an answer, which
        brings it back for everyone; a failure puts it straight back to rest. So ending a rest never sends every waiting request at a model that is still broken. False when
        it was not resting."""
        if not self.until(ai):
            return False
        for book in (self._until, self._why, self._fails):
            book.pop(ai, None)
        self._trial[ai] = False
        return True

    def on_trial(self, ai: str) -> bool:
        return ai in self._trial

    def trial_taken(self, ai: str) -> bool:
        return self._trial.get(ai) is True

    def claim(self, ai: str) -> bool:
        """Take the one place of an AI on trial. True when this request now holds it (and must `give_back` when it ends, however it ends)."""
        if self._trial.get(ai) is False:
            self._trial[ai] = True
            return True
        return False

    def give_back(self, ai: str) -> None:
        if ai in self._trial:                   # still undecided (the request was cancelled, found the line full, was too slow ...): the next one may try
            self._trial[ai] = False

    def fail(self, ai: str, why: str, rest: dict) -> bool:
        now = self.clock()
        if self._trial.pop(ai, None) is not None:               # it failed its trial: straight back to rest
            self._until[ai] = now + rest["for_s"]
            self._why[ai] = why
            self._fails.pop(ai, None)
            return True
        xs = [t for t in self._fails[ai] if now - t <= rest["within_s"]] + [now]
        self._fails[ai] = xs
        if len(xs) >= rest["failures"]:
            self._until[ai] = now + rest["for_s"]
            self._why[ai] = why
            self._fails[ai] = []
            return True
        return False

    def ok(self, ai: str) -> None:
        self._trial.pop(ai, None)
        self._fails.pop(ai, None)
        self._until.pop(ai, None)
        self._why.pop(ai, None)

    def until(self, ai: str) -> Optional[float]:
        t = self._until.get(ai)
        if t is None:
            return None
        if t <= self.clock():
            self._until.pop(ai, None)
            self._why.pop(ai, None)
            return None
        return t

    def resting(self) -> list:
        return [{"ai": ai, "until": self.until(ai), "why": self._why.get(ai)} for ai in list(self._until) if self.until(ai)]


class CostBook:
    """Recent real cost per request, by job and AI (only what the AI reported, or what its own price list works out to)."""

    def __init__(self):
        self._by: dict = defaultdict(lambda: deque(maxlen=30))

    def add(self, job: str, ai: str, cost: Optional[float]) -> None:
        if isinstance(cost, (int, float)):
            self._by[(job, ai)].append(float(cost))

    def average(self, job: str, ai: str) -> Optional[float]:
        xs = self._by.get((job, ai))
        return sum(xs) / len(xs) if xs else None


# ---- choosing --------------------------------------------------------------------------------------------------------------------------------------------

CLASS_FREE, CLASS_INCLUDED, CLASS_PAID = "free", "included", "paid"


@dataclass
class Candidate:
    ai: str
    note: str = ""                     # why it stands where it does ("no cost reported yet"), for the status
    resting_until: Optional[float] = None
    pos: int = 0                       # its place in the order the rule gave, before resting models were moved to the end


class Engine:
    """All the state and the choosing. `classify(ai)` -> (CLASS_*, kind) and `key(ai)` -> the name the Speeds data uses for that AI are handed in."""

    def __init__(self, classify: Callable[[str], tuple], key: Callable[[str], str] = lambda a: a, clock: Callable[[], float] = time.time):
        self.classify, self.key, self.clock = classify, key, clock
        self.first_words = FirstWordBook(clock)
        self.load = LoadBook()
        self.rest = RestBook(clock)
        self.costs = CostBook()
        self._turn: dict = defaultdict(int)
        self._turn_lock = threading.Lock()
        self.checks = {"agreed": 0, "disagreed": 0}          # SkyrimNet's own log against our recognition (status only)

    def next_turn(self, job: str, n: int, advance: bool = True) -> int:
        """Whose turn it is among `n` models, and move on. One step at a time however many requests arrive together; always inside the list, also after it was edited.
        `advance=False` (a test) only looks."""
        with self._turn_lock:
            turn = self._turn[job]
            if advance:
                self._turn[job] = turn + 1
        return turn % n

    def order(self, job: str, route: dict, settings: dict, expand: Callable[[str], list] = lambda a: [a], *, advance: bool = True) -> list:
        ais = flow_of(route, expand)
        how = route.get("how", "order")
        notes: dict = {}
        if how == "turns" and ais:
            i = self.next_turn(job, len(ais), advance)
            ais = ais[i:] + ais[:i]
        elif how == "fastest":
            def score(a):
                v, n = self.first_words.ewma(self.key(a))
                pen = IN_FLIGHT_PENALTY_S * self.load.n[self.key(a)]
                if n < FIRST_TRIES:
                    notes[a] = "no first-word data yet: a fair first try" if n == 0 else "little first-word data yet"
                    return (0 if n == 0 else (v or 0) * 0.8) + pen
                return v + pen
            ais = sorted(ais, key=score)
        cands = [Candidate(a, notes.get(a, ""), pos=i) for i, a in enumerate(ais)]
        awake = [c for c in cands if not self.rest.until(self.key(c.ai))]
        asleep = sorted((c for c in cands if self.rest.until(self.key(c.ai))), key=lambda c: self.rest.until(self.key(c.ai)))
        for c in asleep:
            c.resting_until = self.rest.until(self.key(c.ai))
        return awake + asleep                              # the last one standing is always tried: a resting AI is only a last resort

    def slow_limit(self, cand: Candidate, route: dict, settings: dict, *, streamed: bool, job_keys: tuple) -> Optional[float]:
        """Seconds to wait for a first word (or a whole reply when not streamed) before passing on, or None: no limit. Off unless the player turned it on
        (or set one for the job); learned per AI from its own recent first words; never under 5 s; never for a local model; streamed dialogue only when allowed."""
        if self.classify(cand.ai)[1] == "local":
            return None
        explicit = route.get("slow_limit_s")
        if not explicit and not settings["slow_handover"]["enabled"]:
            return None
        if streamed and any(k in DIALOGUE_GROUP for k in job_keys) and not settings["slow_handover"]["streamed_dialogue"] and not explicit:
            return None
        if explicit:
            return max(EXPLICIT_MIN_S, float(explicit))
        m = self.first_words.median(self.key(cand.ai))
        if m is None:
            return None
        return min(SLOW_MAX_S, max(SLOW_MIN_S, SLOW_FACTOR * m))

    def status(self, settings: dict) -> dict:
        return {"resting": self.rest.resting(), "checks": dict(self.checks)}


def flow_of(route: Optional[dict], expand: Callable[[str], list] = lambda a: [a]) -> list:
    """A route's models in their saved order: comma lists opened, a model named twice kept once."""
    out: list = []
    for entry in (route or {}).get("ais", []):
        for a in expand(entry):
            if a and a not in out:
                out.append(a)
    return out


# ---- hand-over -------------------------------------------------------------------------------------------------------------------------------------------

REQUEST_ERRORS = (400, 413, 422)         # the request itself is wrong: another AI would say the same, so it is never a reason to switch


def failure_kind(status: Optional[int], detail: str = "") -> str:
    """'request' (never hand over), 'busy' (our own line was full: hand over, but it says nothing about the AI), or 'failed' (hand over, counts toward resting)."""
    if status in REQUEST_ERRORS:
        return "request"
    if status == 429 and any(w in (detail or "").lower() for w in ("line", "stayed full")):          # ("stayed full": MultiProxy's own full line, multiproxy._acquire_request_slot)
        return "busy"
    return "failed"


def is_empty_reply(response: Any) -> bool:
    """A non-streamed answer with no text (and no tool call) in it."""
    try:
        choices = response.get("choices") if isinstance(response, dict) else None
        if not choices:
            return False
        msg = choices[0].get("message") or {}
        return not (msg.get("content") or "").strip() and not msg.get("tool_calls")
    except Exception:
        return False


@dataclass
class Outcome:
    ai: str
    skipped: list = field(default_factory=list)       # [(ai, why)]
    response: Any = None


@dataclass
class Trace:
    """What really happened to one routed request, for the history (routing_log.py). Filled in as it goes, so it is complete however the request ends."""
    attempted: list = field(default_factory=list)     # the models asked, in the order they were asked
    moves: list = field(default_factory=list)         # [(from, to, why)]: every real move from one model to the next
    rested: list = field(default_factory=list)        # models passed by because they were resting, ahead of the one that answered
    slow: list = field(default_factory=list)          # [(ai, seconds)]: attempts cancelled by the "no first word after" limit
    answered: Optional[str] = None


def _passed_by(cands: list, resting: set, attempted: list, answered: Optional["Candidate"]) -> list:
    return [c.ai for c in sorted(cands, key=lambda c: c.pos) if c.ai in resting and c.ai not in attempted and (answered is None or c.pos < answered.pos)]


async def run_route(engine: Engine, job: str, cands: list, settings: dict, call: Callable[[str], Awaitable[Any]], *, streamed: bool, job_keys: tuple, route: dict,
                    skipped: Optional[list] = None, passthrough: tuple = (), error_status: Callable[[BaseException], tuple] = lambda e: (getattr(e, "status_code", None), str(getattr(e, "detail", e))),
                    trace: Optional[Trace] = None, test: bool = False) -> Outcome:
    """Try the candidates in order. `call(ai)` returns the finished answer (a stream already opened and its first event read) or raises. Anything in `passthrough`
    (the client hanging up) goes straight out. The last candidate's failure is the one raised.

    Resting is looked at again at each attempt: a model that started resting since the request arrived, or that another request is trying after "Try now", goes to the end of
    the line (it is still tried, last). A `test` changes nothing: it never rests a model or brings one back, and is not counted as work a model is busy with."""
    skipped = [] if skipped is None else skipped        # the caller may hand in the record's own list, so the log line sees it as it grows
    trace = Trace() if trace is None else trace
    queue = list(cands)
    resting = {c.ai for c in cands if c.resting_until}
    deferred: set = set()
    left: Optional[tuple] = None                        # (the model just given up on, why)
    answered = None
    try:
        while queue:
            c = queue.pop(0)
            k = engine.key(c.ai)
            if queue and c.ai not in deferred and (engine.rest.until(k) or engine.rest.trial_taken(k)):
                deferred.add(c.ai)
                resting.add(c.ai)
                queue.append(c)
                continue
            last = not queue
            claimed = False if test else engine.rest.claim(k)
            if left is not None:
                trace.moves.append((left[0], c.ai, left[1]))
            trace.attempted.append(c.ai)
            limit = None if last else engine.slow_limit(c, route, settings, streamed=streamed, job_keys=job_keys)
            if not test:
                engine.load.start(k)
            t0 = time.monotonic()
            done = False

            def say(why: str) -> None:
                nonlocal left
                skipped.append((c.ai, why))
                left = (c.ai, why)

            try:
                coro = call(c.ai)
                resp = await (asyncio.wait_for(coro, limit) if limit else coro)
                if is_empty_reply(resp) and not last:
                    say("empty reply")
                    continue
                answered, trace.answered = c, c.ai
                if test:
                    return Outcome(c.ai, skipped, resp)
                engine.rest.ok(k)
                done = True
                return Outcome(c.ai, skipped, _release_with(resp, engine.load, k))
            except passthrough:
                raise
            except asyncio.TimeoutError as e:
                if not (limit and time.monotonic() - t0 >= limit * 0.95):   # a timeout from inside the AI's own call is a failure, not our limit
                    status, detail = error_status(e)
                    if not test:
                        engine.rest.fail(k, "timed out", settings["rest"])
                    say("failed (timed out)")
                    if last:
                        raise
                    continue
                trace.slow.append((c.ai, round(time.monotonic() - t0, 2)))
                say("too slow")             # slowness is never a failure: it does not count toward resting
                continue
            except Exception as e:
                status, detail = error_status(e)
                kind = failure_kind(status, detail)
                if kind == "request":
                    raise
                if kind == "failed" and not test and not getattr(e, "still_loading", False):      # still loading, with a load check running: passed on, not counted
                    engine.rest.fail(k, f"error {status}" if status else "dropped", settings["rest"])
                say("busy" if kind == "busy" else "empty reply" if getattr(e, "empty", False) else f"failed ({status})" if status else "failed")
                if last:
                    raise
            finally:
                if claimed:
                    engine.rest.give_back(k)        # (does nothing when the trial was settled by ok or fail above)
                if not done and not test:
                    engine.load.finish(k)
        raise RuntimeError("no AI to try")                    # not reachable: a route always has at least one candidate
    finally:
        trace.rested = _passed_by(cands, resting, trace.attempted, answered)


def _release_with(resp: Any, load: LoadBook, k: str) -> Any:
    """A stream keeps counting as 'working on' until its last byte is sent; anything else is finished already."""
    body = getattr(resp, "body_iterator", None)
    if body is None:
        load.finish(k)
        return resp

    async def counted():
        try:
            async for chunk in body:
                yield chunk
        finally:
            load.finish(k)
    resp.body_iterator = counted()
    return resp


# ---- checking ourselves against SkyrimNet's own log ---------------------------------------------------------------------------------------------------------

_LOG_HEAD = re.compile(r"^\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)(?:\.\d+)?\] \[([^\]]*)\] (\w+) request \[[^\]]+\]:\s*$")
_LOG_MODEL = re.compile(r'^  "model": "([^"]*)"')


def parse_request_log(text: str) -> list:
    """SkyrimNet's own request log (openrouter_input.log) tags every request with its job. -> [(local time 'YYYY-MM-DD HH:MM:SS', job key, model)], untagged streamed
    requests being dialogue. Only the head line and the top-level model line of each entry are read; the prompts are never kept."""
    out: list = []
    cur: Optional[list] = None
    for line in text.splitlines():
        m = _LOG_HEAD.match(line)
        if m:
            if cur is not None:
                out.append(tuple(cur))
            tag, verb = m.group(2), m.group(3)
            key = tag if tag else ("dialogue" if verb == "GenerateStreaming" else "")
            cur = [m.group(1), key, ""]
            continue
        if cur is not None and not cur[2]:
            mm = _LOG_MODEL.match(line)
            if mm:
                cur[2] = mm.group(1)
    if cur is not None:
        out.append(tuple(cur))
    return [e for e in out if e[1]]


class LogChecker:
    """Counts how often our recognition agrees with SkyrimNet's own tag. Never routes anything: it only says how well the recogniser is doing.
    A log entry counts when exactly one recent request of ours has the same model and started within 1.5 s of it."""

    def __init__(self):
        self.agreed = 0
        self.disagreed = 0
        self._seen: deque = deque(maxlen=400)              # (epoch, model tail, keys)

    def note_request(self, when: float, model: str, keys: tuple) -> None:
        self._seen.append((when, (model or "").split("/")[-1], tuple(keys)))

    def feed(self, entries: list, to_epoch: Callable[[str], float]) -> None:
        for ts, key, model in entries:
            try:
                t = to_epoch(ts)
            except Exception:
                continue
            tail = (model or "").split("/")[-1]
            hits = [s for s in self._seen if abs(s[0] - t) <= 1.5 and s[1] == tail and s[2] != (OTHER,)]
            if len(hits) == 1:
                if key in hits[0][2]:
                    self.agreed += 1
                else:
                    self.disagreed += 1
