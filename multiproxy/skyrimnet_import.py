"""Welcome 1 (2026-11-22): read SkyrimNet's own task setup, work out what MultiProxy can take over, and build the two SkyrimNet presets. No screens.

MultiProxy NEVER writes into SkyrimNet's folders: everything here reads `config\\OpenRouter.yaml` and `config\\Providers.yaml` (read only) and writes only into MultiProxy's own
data folder: the `SkyrimNet Preset` folder (two files the player imports in SkyrimNet by hand) and the restore point.

What SkyrimNet does with a preset (established from its own dashboard code and files, 2026-11-22; see docs/roadmap/ideas-from-skyrimnet.md):
  * a preset file is `# SkyrimNet user preset / # Name: / # Created:` comment lines, then `variants:` with `default:` (model_name, model_params, default_params, reasoning_effort,
    rotation_mode) and one entry per task; Import stores the text as it is under the file name (letters, digits, `_` and `-`; anything else becomes `-`) and a same-named file replaces it;
  * applying a preset REPLACES each task that exists in the player's setup with the preset's entry, copies the default's model onto any task the preset does not list (except Decisions
    and vision_quality), takes only model_name, model_params, default_params, reasoning_effort and rotation_mode from `default` (timeouts and the rest stay), and ignores tasks the player
    does not have. So both files list EVERY task explicitly.
  * a comma list in `model_name` is a rotation; `model_params` pairs with it by position; `rotation_mode` is `sequential` ("takes turns down the list") or `random`; anything else
    reads as sequential. Failover follows the list order.
Nothing from SkyrimNet's code is copied; only these facts.

What the preset may change in a task's list (director, 2026-11-28; `_list_edit` and `preview`):
  * a mixed list (MultiProxy and others): only MultiProxy's own entries get the reserved name; every other entry, the order, the rotation and the per-entry settings stay
    (an entry's own `name` in model_params follows that entry);
  * a list of only MultiProxy entries: one entry (the review says so first, and names settings of later entries that will not carry over);
  * a list with no MultiProxy entry: left as it is unless the player ticks it, and then the WHOLE list becomes one MultiProxy entry (the review says so first);
  * a plain `multiproxy` entry on MultiProxy's provider gets the task's full name `multiproxy/<task>`, wherever it sits (2026-12-01); a `multiproxy/<something>` name is never
    renamed. A list of only reserved names is renamed entry by entry, so nothing is combined or lost. A plain entry names no model, so renaming it saves no choice in MultiProxy.
    Kept plain: in a task with no list of its own, and in the default's list when renaming it is the only change and a task with no list of its own would then send its name.
A task with no list of its own follows the default task: its lines are only written when it is ticked itself (it then gets its own copy of that list, changed by the rules above).

The backup: the first `Before MultiProxy.yaml` is never overwritten or deleted. A later, different setup of the player's own gets an added dated copy. A setup that already carries
`multiproxy/<task>` names is the preset's result and is never saved as a backup. The build deletes nothing from the folder.

Keys: Providers.yaml holds API keys. They are never kept: the file is parsed and only a provider's id, name, endpoint and API style are read from it. Nothing here logs file contents.
"""
import copy
import datetime
import hashlib
import json
import os
import re
import sqlite3
import threading
from dataclasses import dataclass, field
from typing import Any, Callable, Optional
from urllib.parse import urlparse

import job_names
import readable_json
import routing
import routing_view
import skyrimnet_finder
import task_choices
from task_choices import Refused

PRESET_FOLDER = "SkyrimNet Preset"
FILE_MAIN, FILE_BEFORE = "MultiProxy.yaml", "Before MultiProxy.yaml"
NAME_MAIN, NAME_BEFORE = "MultiProxy", "Before MultiProxy"
_DATED_BEFORE = re.compile(r"^Before MultiProxy (\d{4}-\d{2}-\d{2})(?: (\d+))?\.yaml$")
STATE_FILE = "skyrimnet-preset.json"          # in MultiProxy's own data folder (not in the folder the player sees): which backup goes with the last build
RESTORE_NAME = "Before welcome setup"
GN = ("model_name", "model_params", "default_params", "timeout", "connect_timeout", "reasoning_effort", "rotation_mode")        # the fields SkyrimNet itself puts in a preset
SECRET_KEYS = re.compile(r"^(api[_-]?key|apikey|secret|client[_-]?secret|password|authorization|access[_-]?token|auth[_-]?token|token|bearer)$", re.I)          # (max_tokens is not a secret)
# Drafts, quoted in the handoff (the design side runs them through a Gemini pass).
WORDS = {
    "format": "Unsupported setup format · This SkyrimNet setup uses a format MultiProxy can't safely copy yet. Nothing changed.",
    "notConnected": "MultiProxy provider missing · SkyrimNet doesn't have MultiProxy as a provider yet.",
    "notFound": "SkyrimNet not found · MultiProxy couldn't find SkyrimNet.",
    "several": "Multiple folders found · More than one SkyrimNet folder was found. Choose the one you play with.",
    "stale": "SkyrimNet list updated · SkyrimNet changed since you looked, so here is the new list.",          # Gemini's words (2026-12-04), "Lead-in · details"
    "random": "Random selection unsupported · SkyrimNet picks one at random each time, and MultiProxy has no matching choice mode.",
    "mixed": "Sent to another provider · SkyrimNet sends this task to {who}.",
    "already": "SkyrimNet already sends this task to MultiProxy as multiproxy.",
    "keep": "You already chose this in MultiProxy.",
    "takeSkyrimnet": "MultiProxy has no choice for this task yet, so it takes the models SkyrimNet uses.",
    "moveAsked": "You asked for SkyrimNet’s models here.",
    "decisions": "Decisions use their own provider and are set in the Decisions tab.",
    "unknownProvider": "Unknown provider · MultiProxy doesn't recognize provider `{who}`.",
    "pickProvider": "Pick MultiProxy provider · Choose which SkyrimNet provider is MultiProxy first.",
    "pickDecisions": "Pick Decisions provider · Choose which SkyrimNet provider is MultiProxy Decisions first.",
    "blankProvider": "Preset not saved · Some tasks would have no SkyrimNet provider, so no preset was saved. Nothing changed.",
}


# ---- finding SkyrimNet's folder --------------------------------------------------------------------------------------------------------------------------

def candidates(skyrim_path: str = "", pick: str = "") -> list:
    """Every SkyrimNet folder that could be the one in use: [{"folder", "hasSetup"}] (hasSetup: it has `config\\OpenRouter.yaml`). The finder's own choice comes first. Never guessed between."""
    out: list = []

    def add(folder):
        if folder and os.path.isdir(folder):
            folder = os.path.normpath(folder)
            if not any(os.path.normcase(c["folder"]) == os.path.normcase(folder) for c in out):
                out.append({"folder": folder, "hasSetup": os.path.isfile(os.path.join(folder, "config", "OpenRouter.yaml"))})
    add(skyrimnet_finder.resolve(skyrim_path, pick))
    bases = []
    if skyrim_path:
        bases.append(os.path.dirname(os.path.normpath(skyrim_path)))
        add(os.path.join(skyrim_path, "Data", "SKSE", "Plugins", "SkyrimNet"))
    if pick and os.path.isdir(pick):
        bases.append(os.path.normpath(pick))
    for base in bases:
        for sub in ("mods", ""):
            d = os.path.join(base, sub) if sub else base
            try:
                names = os.listdir(d) if sub else ["overwrite"]
            except OSError:
                continue
            for n in names:
                c = skyrimnet_finder._in_mod(os.path.join(d, n))
                if c:
                    add(c)
    return out


# ---- reading the setup ----------------------------------------------------------------------------------------------------------------------------------

def _yaml(path: str):
    import yaml
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def _names(v) -> list:
    if isinstance(v, list):
        return [str(x).strip() for x in v if str(x).strip()]
    return [s.strip() for s in str(v or "").split(",") if s.strip()]


def read_providers(config_dir: str) -> list:
    """[{"id", "name", "endpoint", "api_style"}] from Providers.yaml. Everything else in a provider (its key above all) is dropped here."""
    try:
        doc = _yaml(os.path.join(config_dir, "Providers.yaml"))
    except Exception:
        return []
    out = []
    for p in (doc or {}).get("providers") or [] if isinstance(doc, dict) else []:
        if isinstance(p, dict) and p.get("id"):
            out.append({"id": str(p.get("id")), "name": str(p.get("name") or p.get("id")), "endpoint": str(p.get("endpoint") or ""), "api_style": str(p.get("api_style") or "chat")})
    return out


def _host_port(endpoint: str) -> tuple:
    try:
        u = urlparse(endpoint)
        return (u.hostname or "").lower(), u.port or (443 if u.scheme == "https" else 80), u.path or ""
    except ValueError:
        return "", 0, ""


CHAT_PATH, DEC_PATH = "/v1/chat/completions", "/v1/systemone"
CHAT_STYLE_WORDS, DEC_STYLE_WORDS = "Chat Completions", "System One (TypeSafe)"


def _norm(s) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s or "").lower())


def _near_provider(providers: list, port: int, hosts: set, want: str, taken: set) -> Optional[dict]:
    """A provider the player made for MultiProxy whose fields are not right: named like MultiProxy, or on this PC at MultiProxy's port (so a wrong path or style is still seen).
    `want` is "chat" or "decisions". The first one is used."""
    for p in providers:
        if p["id"] in taken:
            continue
        host, prt, path = _host_port(p["endpoint"])
        label = _norm(p["name"]) + "|" + _norm(p["id"])
        dec = "decision" in label or path.rstrip("/").endswith(DEC_PATH) or p["api_style"] in ("systemone", "decisions")
        if (want == "decisions") != dec:
            continue
        if "multiproxy" in label or (host in hosts and prt == port):
            return p
    return None


def _field_fixes(p: dict, port: int, hosts: set, want: str) -> list:
    """What differs in `p` from what MultiProxy needs: [{"field", "value"}] (SkyrimNet's own names for the boxes). Nothing is ever written: the player changes it in SkyrimNet."""
    host, prt, path = _host_port(p["endpoint"])
    want_path = CHAT_PATH if want == "chat" else DEC_PATH
    out = []
    if not (host in hosts and prt == port and path.rstrip("/").endswith(want_path)):
        out.append({"field": "API Endpoint", "value": f"http://127.0.0.1:{port}{want_path}"})
    ok_style = p["api_style"] == "chat" if want == "chat" else p["api_style"] in ("systemone", "decisions")
    if not ok_style:
        out.append({"field": "API Style", "value": CHAT_STYLE_WORDS if want == "chat" else DEC_STYLE_WORDS})
    return out


def is_connected(providers: list, port: int, own_hosts=("127.0.0.1", "localhost", "::1", "0.0.0.0")) -> dict:
    """Whether SkyrimNet's Providers.yaml already has MultiProxy: found by the ENDPOINT ADDRESS (this PC and MultiProxy's port), not by the id or name the player chose.
    -> {"chat": {"found", "id", "ids", "name", "near", "fields"}, "decisions": {...}, "missing": [plain lines saying what to change or create first]}
    `ids`: EVERY provider that points at this MultiProxy (an entry on any of them is MultiProxy's own); `id` and `name` are the first one's, the one a replaced list is given.
    `near`: no entry has the right address, but the player made one for MultiProxy: `id` and `name` are that entry's and `fields` says what to change in SkyrimNet. If several entries
    point at MultiProxy, the first is used."""
    hosts = {h.lower() for h in own_hosts}
    blank = lambda: {"found": False, "id": None, "ids": [], "name": None, "near": False, "fields": []}
    res = {"chat": blank(), "decisions": blank(), "missing": []}
    for p in providers:
        host, prt, path = _host_port(p["endpoint"])
        if host in hosts and prt == port:
            for key, want_path, styles in (("chat", CHAT_PATH, ("chat",)), ("decisions", DEC_PATH, ("systemone", "decisions"))):
                if path.rstrip("/").endswith(want_path) and p["api_style"] in styles:
                    if not res[key]["found"]:
                        res[key] = {**blank(), "found": True, "id": p["id"], "name": p["name"]}
                    res[key]["ids"].append(p["id"])
    taken = {res[k]["id"] for k in ("chat", "decisions") if res[k]["found"]}
    for key, want in (("chat", "chat"), ("decisions", "decisions")):
        if res[key]["found"]:
            continue
        near = _near_provider(providers, port, hosts, want, taken)
        if near:
            taken.add(near["id"])
            fields = _field_fixes(near, port, hosts, want)
            res[key] = {**blank(), "id": near["id"], "name": near["name"], "near": True, "fields": fields}
            res["missing"].extend(f"In SkyrimNet, open AI > Providers, open {near['name']} and set {f['field']} to {f['value']}." for f in fields)
    if not res["chat"]["found"] and not res["chat"]["near"]:
        res["missing"].append(f"Add chat provider in SkyrimNet · In SkyrimNet, add a provider at http://127.0.0.1:{port}{CHAT_PATH} with API style `chat` and any name.")
    if not res["decisions"]["found"] and not res["decisions"]["near"]:
        res["missing"].append(f"Add Decisions provider in SkyrimNet · For Decisions, add a provider at http://127.0.0.1:{port}{DEC_PATH} with API style **System One (TypeSafe)** and any name.")
    return res


# SkyrimNet's own providers (its page code's list, 2026-12-03): none of them can be MultiProxy, so a pick list leaves them out.
BUILT_IN_PROVIDERS = frozenset(("openrouter", "nanogpt", "nvidia", "chutes", "openrouter_decisions"))
OUR_PROVIDER_NAMES = {"chat": "MultiProxy", "decisions": "MultiProxy Decisions"}          # the names the setup steps tell the player to type


def provider_id_for(name) -> str:
    """The id SkyrimNet gives a provider it saves under this name (its page code: lower case, every run of other characters one hyphen). So "+ Add Custom Provider" saves `custom`,
    and typing "MultiProxy" into Name afterwards makes it `multiproxy`: a preset made in between still names `custom`, which is then gone, and SkyrimNet shows the provider blank."""
    return re.sub(r"[^a-z0-9]+", "-", str(name or "").lower()).strip("-") or "provider"


def _fits(p: dict, kind: str) -> bool:
    return p["api_style"] == "chat" if kind == "chat" else p["api_style"] in ("systemone", "decisions")


def _could_be_ours(p: dict, kind: str) -> bool:
    """A provider a pick list offers: not one of SkyrimNet's built-in ones, the right API style, and a plain `http://` address (MultiProxy never answers on `https`, a cloud does)."""
    return p["id"] not in BUILT_IN_PROVIDERS and _fits(p, kind) and str(p["endpoint"]).lower().startswith("http://")


def preset_providers(setup: "Setup", picks: Optional[dict] = None) -> dict:
    """Which of SkyrimNet's providers a preset names for MultiProxy (`chat`) and for MultiProxy Decisions (`decisions`): found by MultiProxy's address, else the player's own pick
    (`picks`: {kind: provider id}, ignored when that provider is gone), else by the name the setup steps use. -> {"chat": {"id", "name", "how"} or None, "decisions": ...,
    "choices": {kind: [{"id", "name"}] or None}}. `choices` (for a kind not found): SkyrimNet's providers that could be it (not its own built-in ones, the right API style); None
    when there are none, and then the setup steps (`connected["missing"]`) still say what to add (_could_be_ours). Names only: nothing else of a provider is ever passed on."""
    byid = {p["id"]: p for p in setup.providers}
    conn = setup.connected or {}
    out: dict = {"chat": None, "decisions": None, "choices": {"chat": None, "decisions": None}}
    taken: set = set()
    for kind in ("chat", "decisions"):
        c = conn.get(kind) or {}
        if c.get("found") and c.get("id") in byid:
            out[kind] = {"id": c["id"], "name": byid[c["id"]]["name"], "how": "address"}
            taken.add(c["id"])
    for kind in ("chat", "decisions"):
        if out[kind]:
            continue
        pid = str((picks or {}).get(kind) or "")
        if pid in byid and pid not in taken and _could_be_ours(byid[pid], kind):
            out[kind] = {"id": pid, "name": byid[pid]["name"], "how": "picked"}
        else:
            named = [p for p in setup.providers if p["id"] not in taken and _norm(p["name"]) == _norm(OUR_PROVIDER_NAMES[kind])]
            if named:
                out[kind] = {"id": named[0]["id"], "name": named[0]["name"], "how": "name"}
        if out[kind]:
            taken.add(out[kind]["id"])
    for kind in ("chat", "decisions"):          # (a picked one keeps its list, so the pick can be changed)
        if not out[kind] or out[kind]["how"] == "picked":
            mine = {out[kind]["id"]} if out[kind] else set()
            out["choices"][kind] = [{"id": p["id"], "name": p["name"]} for p in setup.providers
                                    if (p["id"] not in taken or p["id"] in mine) and _could_be_ours(p, kind)] or None
    return out


def decisions_plan(setup: "Setup", dec_id: Optional[str]) -> Optional[str]:
    """What a preset does with the Decisions task: "edit" (it gets `multiproxy/decisions` on MultiProxy Decisions), "stays" (the player sends it to another provider), "needs" (it is
    MultiProxy's or has no working provider, but MultiProxy Decisions was not found) or None (SkyrimNet lists no Decisions task)."""
    t = setup.decisions
    if t is None:
        return None
    valid = {p["id"] for p in setup.providers}
    ids = [m["providerId"] for m in t["models"]]
    ours = not ids or t.get("inherits") or all(not i or i not in valid or i == dec_id for i in ids)
    if not ours:
        return "stays"
    return "edit" if dec_id else "needs"


def with_providers(setup: "Setup", found: dict) -> "Setup":
    """`setup` with its tasks read again as if the providers `found` (preset_providers) were MultiProxy's: needed when one was picked or matched by name, not by address. A provider
    id SkyrimNet no longer has counts as MultiProxy's too: the preset gives such an entry MultiProxy's id (_with_real_provider_ids)."""
    import yaml
    if setup.status != "found":
        return setup
    conn = setup.connected or {}
    chat = (found.get("chat") or {}).get("id")
    dec = (found.get("decisions") or {}).get("id")
    mp = set((conn.get("chat") or {}).get("ids") or []) | ({chat} if chat else set())
    dec_ids = set((conn.get("decisions") or {}).get("ids") or []) | ({dec} if dec else set())
    try:
        node = yaml.safe_load(setup.source_text)["openrouter"]
    except Exception:
        return setup
    valid = {p["id"] for p in setup.providers}
    gone = {str(pp.get("provider_id")) for t in [node] + list((node.get("variants") or {}).values()) if isinstance(t, dict)
            for pp in (t.get("model_params") if isinstance(t.get("model_params"), list) else []) if isinstance(pp, dict) and pp.get("provider_id")} - valid
    tasks, decisions = _tasks_of(node, {p["id"]: p for p in setup.providers}, (mp | gone) if chat else mp, dec_ids)
    return Setup(setup.status, setup.folder, setup.candidates, tasks, tasks[0], decisions, setup.providers, setup.connected, setup.fingerprint, setup.import_button, setup.source_text)


def read_own_provider(skyrim_path: str = "", pick: str = "", port: int = 8000) -> dict:
    """The player's own MultiProxy provider as SkyrimNet has it right now, read fresh from `config\\Providers.yaml` (never kept). -> {"found", "name", "id", "fields", "fix"}:
    `name` is the name the player gave it (None when there is none); `fix` says what to change in SkyrimNet when its fields are not right."""
    out = {"found": False, "name": None, "id": None, "fields": [], "fix": []}
    try:
        with_setup = [c for c in candidates(skyrim_path, pick) if os.path.isdir(os.path.join(c["folder"], "config"))]
        if len(with_setup) != 1:
            return out
        providers = read_providers(os.path.join(with_setup[0]["folder"], "config"))
        chat = is_connected(providers, port)["chat"]
    except Exception:
        return out
    if chat["found"] or chat["near"]:
        out.update(found=chat["found"], name=chat["name"], id=chat["id"], fields=chat["fields"],
                   fix=[f"In SkyrimNet, open AI > Providers, open {chat['name']} and set {f['field']} to {f['value']}." for f in chat["fields"]])
    return out


@dataclass
class Setup:
    status: str                                   # found | not-found | several | unreadable
    folder: Optional[str] = None
    candidates: list = field(default_factory=list)
    tasks: list = field(default_factory=list)     # [{key, rawKey, label, models, rotation, isNew, onMultiProxy, timeout}]
    default: Optional[dict] = None
    decisions: Optional[dict] = None
    providers: list = field(default_factory=list)
    connected: Optional[dict] = None
    fingerprint: str = ""
    import_button: Optional[bool] = None            # SkyrimNet's dashboard has an Import button for presets (None: its page code was not found, so not known)
    source_text: str = field(default="", repr=False)

    def public(self) -> dict:
        d = {k: v for k, v in self.__dict__.items() if k != "source_text"}
        return d


def _lost_settings(params: list, names: list) -> list:
    """The later entries whose own settings differ from the first one's (only the first entry's settings stay when a list becomes one entry): [{"name", "settings": [setting names]}].
    Names only, never a value."""
    if len(params) < 2 or not isinstance(params[0], dict):
        return []
    first, none, out = params[0], object(), []
    for i, item in enumerate(params[1:len(names)] if names else [], start=1):
        keys = [str(k) for k, v in item.items() if k not in ("provider_id", "name") and first.get(k, none) != v] if isinstance(item, dict) else []
        if keys:
            out.append({"name": names[i], "settings": keys})
    return out


def _task_entry(raw_key: str, entry: dict, defaults: dict, providers: dict, mp_ids: set, is_default: bool = False) -> dict:
    src = entry if isinstance(entry, dict) else {}
    names = _names(src.get("model_name") if "model_name" in src else defaults.get("model_name"))
    params = src.get("model_params") if "model_params" in src else defaults.get("model_params")
    params = params if isinstance(params, list) else []
    ids = [(p.get("provider_id") if isinstance(p, dict) else None) for p in params]
    if len(ids) == 1:
        ids = ids * len(names)
    ids = (ids + [None] * len(names))[:len(names)] if len(ids) != len(names) else ids
    models = []
    for n, pid in zip(names, ids):
        pid = str(pid) if pid else None
        prov = providers.get(pid) if pid else None
        models.append({"name": n, "providerId": pid, "providerName": (prov or {}).get("name") or pid, "endpoint": (prov or {}).get("endpoint"),
                       "apiStyle": (prov or {}).get("api_style"), "onMultiProxy": bool(pid and pid in mp_ids)})
    inherits = not is_default and "model_name" not in src          # no list of its own: SkyrimNet uses the default task's
    mode = src.get("rotation_mode") if "rotation_mode" in src else (defaults.get("rotation_mode") if inherits else None)
    rotation = None
    if len(names) > 1:
        rotation = "random" if mode == "random" else "sequential"            # anything but "random" reads as sequential (SkyrimNet's own display rule)
    key = "dialogue" if is_default else raw_key
    return {"key": key, "rawKey": "default" if is_default else raw_key, "label": job_names.NAMES.name(key) if key != "dialogue" else job_names.NAMES.name("dialogue"), "models": models, "rotation": rotation,
            "isNew": False, "onMultiProxy": bool(models) and all(m["onMultiProxy"] for m in models),
            "alreadyMultiproxy": bool(models) and all(routing.is_reserved(m["name"]) for m in models), "timeout": src.get("timeout"),
            "inherits": inherits, "lostSettings": _lost_settings(params, names)}


def _fingerprint(openrouter: dict, providers: list) -> str:
    """A hash of what the preview depends on (the tasks and the providers' addresses), never a key."""
    keep = {"default": {k: openrouter.get(k) for k in GN}, "variants": openrouter.get("variants"), "providers": [[p["id"], p["endpoint"], p["api_style"]] for p in providers]}
    return hashlib.sha1(json.dumps(keep, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]


def read_setup(folder: Optional[str] = None, *, skyrim_path: str = "", pick: str = "", port: int = 8000, own_hosts=("127.0.0.1", "localhost", "::1", "0.0.0.0")) -> Setup:
    """Read SkyrimNet's task setup. `folder` (a candidate the player chose) wins; otherwise the candidates are looked for: none is "not-found", more than one with a setup is "several"
    (the list comes back, nothing is guessed), one is read. Read only."""
    cands = candidates(skyrim_path, pick)
    if folder is None:
        with_setup = [c for c in cands if c["hasSetup"]]
        if not with_setup:
            return Setup("not-found", None, cands)
        if len(with_setup) > 1:
            return Setup("several", None, with_setup)
        folder = with_setup[0]["folder"]
    config_dir = os.path.join(folder, "config")
    path = os.path.join(config_dir, "OpenRouter.yaml")
    try:
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
        doc = _yaml(path)
        node = doc.get("openrouter") if isinstance(doc, dict) else None
        if not isinstance(node, dict):
            return Setup("unreadable", folder, cands)
    except Exception:
        return Setup("unreadable" if os.path.isfile(path) else "not-found", folder, cands)
    providers = read_providers(config_dir)
    conn = is_connected(providers, port, own_hosts)
    tasks, decisions = _tasks_of(node, {p["id"]: p for p in providers}, set(conn["chat"]["ids"]), set(conn["decisions"]["ids"]))
    st = Setup("found", folder, cands, tasks, tasks[0], decisions, providers, conn, _fingerprint(node, providers), has_import_button(folder), text)
    return st


def _tasks_of(node: dict, byid: dict, mp: set, dec_ids: set) -> tuple:
    """(tasks, the Decisions task or None) from SkyrimNet's `openrouter` node; `mp`/`dec_ids`: the provider ids that are MultiProxy's / MultiProxy Decisions'."""
    variants = node.get("variants") if isinstance(node.get("variants"), dict) else {}
    tasks = [_task_entry("default", node, {}, byid, mp, True)]
    default_task = tasks[0]
    decisions = None
    for k, v in variants.items():
        if str(k) == "decisions":
            t = _task_entry("decisions", v, node, byid, dec_ids or mp)
            t["onMultiProxy"] = bool(t["models"]) and all(m["providerId"] in dec_ids for m in t["models"])
            decisions = t
            continue
        tasks.append(_task_entry(str(k), v, node, byid, mp))
    if any(t["inherits"] for t in tasks[1:]):          # they send whatever the default's list says: it is not rewritten for its plain names alone
        default_task["keepPlain"] = True
        if _list_edit(default_task):
            del default_task["keepPlain"]
    return tasks, decisions


def has_import_button(folder: str) -> Optional[bool]:
    """Whether this SkyrimNet's dashboard has the preset Import button (its text table has `llm.import_preset`). None when its page code cannot be found or read."""
    import glob
    seen_any = False
    for sub in ("web-new", "web"):
        for path in glob.glob(os.path.join(folder, "assets", sub, "main.*.js")):
            try:
                with open(path, "r", encoding="utf-8", errors="replace") as f:
                    txt = f.read()
            except OSError:
                continue
            seen_any = True
            if "llm.import_preset" in txt:
                return True
    return False if seen_any else None


# ---- the preview ------------------------------------------------------------------------------------------------------------------------------------------

@dataclass
class Ports:
    tc: "task_choices.TaskChoices"
    can_answer: Callable[[str], Optional[str]] = lambda ai: None          # None when MultiProxy can answer with this model now, else the plain reason
    ai_for: Optional[Callable[[dict], Optional[str]]] = None               # a SkyrimNet model entry -> MultiProxy's id for it, or None
    data_dir: str = ""
    clock: Callable[[], float] = None


_HOST_PREFIX = {"nano-gpt.com": "nano/", "api.deepseek.com": "deepseek/"}


def default_ai_for(m: dict) -> Optional[str]:
    """The MultiProxy model id for a SkyrimNet model entry. A model sent to MultiProxy already is a MultiProxy id. A few direct providers map by their address; any other is not guessed."""
    name = m["name"]
    if m["onMultiProxy"]:
        return None if routing.is_reserved(name) else name
    host = _host_port(m.get("endpoint") or "")[0]
    for h, prefix in _HOST_PREFIX.items():
        if host.endswith(h):
            return name if name.startswith(prefix) else prefix + name
    return None


def _service_of(ports: Ports, ai: str) -> str:
    try:
        return ports.tc.p.name_of(ai)[1]
    except Exception:
        return ""


def _mp_idxs(t: dict) -> list:
    """Where MultiProxy's own provider sits in a task's list with a name to change: a real model name, or plain `multiproxy` (it gets the task's full name). A `multiproxy/<task>`
    name is left alone. Plain stays plain in a task with no list of its own, in a default marked `keepPlain`, and where the task's key can't be part of a name."""
    plain = not t.get("inherits") and not t.get("keepPlain") and _qs_name(t["rawKey"]) != routing.RESERVED_MODEL
    return [i for i, m in enumerate(t["models"]) if m["onMultiProxy"] and (not routing.is_reserved(m["name"]) or (plain and m["name"].lower() == routing.RESERVED_MODEL))]


def _is_mixed(t: dict) -> bool:
    """A task whose rotation holds MultiProxy's provider AND another provider MultiProxy cannot answer for (Action Evaluation: Fateless first, MultiProxy second)."""
    ms = t["models"]
    return bool(ms) and any(m["onMultiProxy"] for m in ms) and not all(m["onMultiProxy"] for m in ms)


def _list_edit(t: dict) -> Optional[str]:
    """What the preset would do to SkyrimNet's list for this task if it is ticked: None (nothing to change), "partial" (only MultiProxy's own entries), "rename" (its one MultiProxy
    entry gets the reserved name), "combine" (several entries, all MultiProxy's, become one) or "whole" (no MultiProxy entry: the whole list is replaced)."""
    models = t["models"]
    if not models:
        return None
    if t["alreadyMultiproxy"]:          # nothing but reserved names: only plain ones on MultiProxy's provider change, each where it is
        if t.get("inherits") or not _mp_idxs(t):
            return None
        return "rename" if len(models) == 1 else "partial"
    if _is_mixed(t):
        return "partial" if _mp_idxs(t) else None
    if all(m["onMultiProxy"] for m in models):
        return "combine" if len(models) > 1 else "rename"
    return "whole"


def _our_idxs(models: list) -> list:
    """Where MultiProxy's own entries sit in a list: on its provider, or already one of its names."""
    return [i for i, m in enumerate(models) if m.get("onMultiProxy") or routing.is_reserved(m["name"])]


def _is_dialogue_name(name: str) -> bool:
    return routing.is_reserved(name) and routing.job_from_name(name) == "dialogue"


def is_borrowed_name(name) -> bool:
    """A name that says nothing about which task is asking: plain `multiproxy`, or Dialogue's (`multiproxy/dialogue`)."""
    return str(name or "").strip().lower() == routing.RESERVED_MODEL or _is_dialogue_name(str(name or ""))


def borrowed_name(t: Optional[dict]) -> bool:
    """A task with no MultiProxy name of its own: its MultiProxy entries are only plain `multiproxy` or Dialogue's name, or it has no list and the default's is on MultiProxy.
    Dialogue and Decisions are never this, and neither is a task whose key cannot make a name."""
    if not t or t["key"] in ("dialogue", "default", "decisions") or routing.quick_switch_name(t["key"]) == routing.RESERVED_MODEL:
        return False
    mine = [t["models"][i]["name"] for i in _our_idxs(t["models"])]
    return bool(mine) and (bool(t.get("inherits")) or all(is_borrowed_name(n) for n in mine))


def answered_as_dialogue(t: Optional[dict]) -> bool:
    """A borrowed name that is Dialogue's: MultiProxy reads such a request as Dialogue's own, so Dialogue's choice and settings answer it."""
    return borrowed_name(t) and any(_is_dialogue_name(t["models"][i]["name"]) for i in _our_idxs(t["models"]))


def own_name_edit(t: dict) -> Optional[str]:
    """`_list_edit` for a preset that gives tasks their own names: a borrowed name is changed too (the first-time setup leaves it as it is)."""
    if not borrowed_name(t):
        return _list_edit(t)
    mine = _our_idxs(t["models"])
    if len(mine) < len(t["models"]) or (len(mine) > 1 and t["alreadyMultiproxy"] and not t.get("inherits")):          # only reserved names: entry by entry
        return "partial"
    return "combine" if len(mine) > 1 else "rename"


def _own_name_idxs(t: dict) -> list:
    return _our_idxs(t["models"]) if borrowed_name(t) else _mp_idxs(t)


def _resolve_task(t: dict, ports: Ports, picked: Optional[str] = None) -> dict:
    """What SkyrimNet's setup for one task would be in MultiProxy: {"ok", "ais", "how", "reason", "who"}; ok False means it stays as it is in SkyrimNet.
    `picked`: the model the player chose here ("Choose a service here..."); it answers MultiProxy's entries, and in a mixed list still only those change."""
    if t["alreadyMultiproxy"]:
        return {"ok": False, "already": True, "ais": [], "how": "order", "reason": WORDS["already"], "who": "MultiProxy"}
    models = t["models"]
    if not models:
        return {"ok": False, "ais": [], "how": "order", "reason": "No model for task · SkyrimNet has no model for this task.", "who": ""}
    mixed = _is_mixed(t)
    idxs = _mp_idxs(t) if mixed else []
    if mixed and not idxs:
        return {"ok": False, "already": True, "ais": [], "how": "order", "reason": WORDS["already"], "who": "MultiProxy"}
    extra = {"partial": [i + 1 for i in idxs], "of": len(models)} if mixed else {}
    if picked:
        why = ports.can_answer(picked)
        return {"ok": not why, "ais": [picked], "how": "order", "reason": why or "", "who": "", **extra}
    if mixed:          # the other entries stay exactly as they are; every entry on MultiProxy's provider gets `multiproxy`, and MultiProxy answers with what those entries name today
        ais = []
        for i in idxs:
            ai = models[i]["name"]
            if routing.is_reserved(ai):          # plain `multiproxy` names no model
                continue
            why = ports.can_answer(ai)
            if why:
                return {"ok": False, "ais": [], "how": "order", "reason": why, "who": models[i]["providerName"] or "", "model": ai}
            if ai not in ais:
                ais.append(ai)
        if not ais:
            return {"ok": False, "already": True, "ais": [], "how": "order", "reason": WORDS["already"], "who": "MultiProxy"}
        return {"ok": True, "ais": ais, "how": "order", "reason": "", "who": "", **extra}
    if t["rotation"] == "random":
        return {"ok": False, "ais": [], "how": "order", "reason": WORDS["random"], "who": models[0]["providerName"] or ""}
    ais = []
    for m in models:
        if m["onMultiProxy"] and routing.is_reserved(m["name"]):          # an entry that already is MultiProxy's name says nothing about which model answers
            continue
        ai = (ports.ai_for or default_ai_for)(m)
        who = m["providerName"] or m["providerId"] or "an unknown provider"
        if ai is None:
            why = WORDS["unknownProvider"].format(who=who) if not m["onMultiProxy"] else WORDS["already"]
        else:
            why = ports.can_answer(ai)
        if why:
            return {"ok": False, "ais": [], "how": "order", "reason": why if ai else WORDS["mixed"].format(who=who), "who": who, "model": m["name"]}
        if ai not in ais:
            ais.append(ai)
    if not ais:          # nothing but names that already are MultiProxy's, on a provider that is not: there is no model to take
        return {"ok": False, "already": True, "ais": [], "how": "order", "reason": WORDS["already"], "who": "MultiProxy"}
    return {"ok": True, "ais": ais, "how": "turns" if t["rotation"] == "sequential" and len(ais) > 1 else "order", "reason": "", "who": ""}


def kinds_of(choices: Optional[dict]) -> dict:
    """Which kinds the player ticked on "What should MultiProxy switch for you?" ({"tasks", "decisions", "voice", "stt"}); a request that says nothing means what it always meant: tasks and decisions.
    Voice and Speech to text are only steps the page shows at the end: nothing here reads or writes them."""
    k = (choices or {}).get("kinds")
    if not isinstance(k, dict):
        return {"tasks": True, "decisions": True, "voice": False, "stt": False}
    return {n: k.get(n) is True for n in ("tasks", "decisions", "voice", "stt")}


def preview(setup: Setup, choices: Optional[dict], ports: Ports) -> dict:
    """Per task: SkyrimNet now, MultiProxy now, after, and why. Defaults keep every MultiProxy choice already made; a task MultiProxy has no choice for takes SkyrimNet's;
    one in `choices["move"]` has MultiProxy's choice replaced by SkyrimNet's. A task MultiProxy cannot answer goes to `stays`.
    Each row also says what the preset would do to SkyrimNet's own list (`edit`, see `_list_edit`) and whether it is ticked (`approved`). A list with no MultiProxy entry starts
    unticked; `choices["tick"]` (or "move", or a model picked here) ticks it, `choices["leave"]` unticks any row."""
    choices = choices or {}
    kinds = kinds_of(choices)
    move, leave = set(choices.get("move") or []), set(choices.get("leave") or [])
    tick = set(choices.get("tick") or [])
    only_first = set(choices.get("onlyFirst") or [])          # take-turns lists the player chose to import as one model ("Use only the first")
    now = ports.tc.read()
    by_key = {t["key"]: t for t in now["tasks"]}
    rows, stays = [], []
    for t in (setup.tasks if kinds["tasks"] else []):          # a kind left off is not looked at, not reviewed and not in the preset
        cur = by_key.get(t["key"])
        picked = (choices.get("pick") or {}).get(t["key"]) if isinstance(choices.get("pick"), dict) else None
        edit = _list_edit(t)
        res = _resolve_task(t, ports, picked)          # ("Choose a service here...": the player picked a model MultiProxy will answer this task with)
        turns = None          # a take-turns list MultiProxy can keep whole: the player may keep it (the default) or take only the first
        if not picked and res.get("ok") and not res.get("partial") and t["rotation"] == "sequential" and len(res["ais"]) > 1:
            turns = {"count": len(res["ais"]), "only": t["key"] in only_first}
            if turns["only"]:
                res = {**res, "ais": res["ais"][:1], "how": "order"}
        names = [m["name"] for m in t["models"]]
        sn = {"models": names, "provider": ", ".join(dict.fromkeys(m["providerName"] or "?" for m in t["models"])), "rotation": t["rotation"]}
        mp_now = None
        if cur and cur["hasRoute"]:
            mp_now = {"service": cur["first"]["service"], "model": cur["first"]["model"], "backups": cur["backupCount"], "how": cur["how"]}
        ticked = False if t["key"] in leave else True if (t["key"] in tick or t["key"] in move or picked) else edit != "whole"
        mine = [names[i] for i in _mp_idxs(t)] if edit == "partial" else []
        row = {"key": t["key"], "label": t["label"], "isNew": t["isNew"], "skyrimnet": sn, "multiproxyNow": mp_now, "after": None, "action": "keep", "reason": "", "approved": False, "turns": turns,
               "setInRouting": bool(cur and cur.get("setInRouting")), "edit": edit, "mpEntries": mine, "lost": t.get("lostSettings") or [] if edit in ("combine", "whole") else [],
               "followsDefault": False, "followers": []}
        if mp_now and t["key"] not in move and not picked:          # MultiProxy's own choice stays; what changes (if anything) is SkyrimNet's list, by the same rules
            row.update(action="keep", reason=WORDS["keep"], approved=ticked if edit else True, partial=[i + 1 for i in _mp_idxs(t)] if edit == "partial" else None)
        elif res.get("already") and edit:          # only plain `multiproxy` to rename: the preset changes, MultiProxy saves no choice
            row.update(action="name", sends=_qs_name(t["rawKey"]), approved=ticked, partial=[i + 1 for i in _mp_idxs(t)] if edit == "partial" else None)
        elif res.get("already"):
            row.update(action="already", reason=res["reason"], approved=True, edit=None)
        elif not res["ok"]:
            row.update(action="stays", reason=res["reason"], edit=None, mpEntries=[], lost=[])
            stays.append({"key": t["key"], "label": t["label"], "provider": res.get("who") or sn["provider"], "reason": res["reason"]})
        else:
            row.update(action="move" if ticked else "leave", approved=ticked, after={"ais": res["ais"], "how": res["how"], "first": ports.tc.p.name_of(res["ais"][0])[0], "service": _service_of(ports, res["ais"][0]),
                                                                                    "backups": len(res["ais"]) - 1, **({"partial": res["partial"], "of": res["of"]} if res.get("partial") else {})},
                       reason=("You chose to leave this one." if t["key"] in leave else "You chose this model here." if picked else WORDS["moveAsked"] if mp_now else WORDS["takeSkyrimnet"]))
        rows.append(row)
    edits = {r["key"]: r["edit"] for r in rows if r["approved"] and r["edit"]}
    _mark_followers(setup, rows, stays, edits)
    ee = _everything_else(setup, now, ports, choices) if kinds["tasks"] else {"now": None, "after": None, "action": "keep", "reason": ""}
    dec = None
    if setup.decisions and kinds["decisions"]:
        dec = {"label": "Decisions", "provider": ", ".join(dict.fromkeys(m["providerName"] or "?" for m in setup.decisions["models"])), "onMultiProxy": setup.decisions["onMultiProxy"], "reason": WORDS["decisions"]}
    partial = {r["key"]: (r["after"] or {}).get("partial") or r.get("partial") for r in rows if r["approved"] and ((r["after"] or {}).get("partial") or r.get("partial"))}
    return {"edits": edits, "rows": rows, "stays": stays, "everythingElse": ee, "decisions": dec, "approved": [r["key"] for r in rows if r["approved"]], "partial": partial, "fingerprint": setup.fingerprint, "kinds": kinds,
            "counts": {"move": sum(1 for r in rows if r["action"] == "move"), "keep": sum(1 for r in rows if r["action"] in ("keep", "already", "name")), "stays": len(stays)}}


def _mark_followers(setup: Setup, rows: list, stays: list, edits: dict) -> None:
    """A task with no list of its own uses the default task's, so it changes with the default whether it is ticked or not: the default's row names those tasks (`followers`) and each
    one's row says so (`followsDefault`)."""
    if "dialogue" not in edits:
        return
    inheriting = {t["key"] for t in setup.tasks if t.get("inherits") and t["key"] not in edits}
    following = [r for r in rows if r["key"] in inheriting]
    for r in following:
        r["followsDefault"] = True
    for s in stays:
        if s["key"] in inheriting:
            s["followsDefault"] = True
    for r in rows:
        if r["key"] == "dialogue":
            r["followers"] = [f["label"] for f in following]


def _everything_else(setup: Setup, now: dict, ports: Ports, choices: dict) -> dict:
    """Everything else from SkyrimNet's default model: only when the player has not set one (a set one is shown and kept unless `choices["everythingElse"]` asks)."""
    cur = now["everythingElse"]
    res = _resolve_task(setup.default, ports) if setup.default else {"ok": False}
    out = {"now": ({"service": cur["first"]["service"], "model": cur["first"]["model"]} if cur["hasRoute"] else None), "after": None, "action": "keep", "reason": ""}
    if not res.get("ok"):
        return out
    first = res["ais"][0]
    if not cur["hasRoute"]:
        out.update(action="move", after={"ais": [first], "first": ports.tc.p.name_of(first)[0], "service": _service_of(ports, first)}, reason="SkyrimNet’s default model answers anything without its own choice.")
    elif choices.get("everythingElse"):
        out.update(action="move", after={"ais": [first], "first": ports.tc.p.name_of(first)[0], "service": _service_of(ports, first)}, reason=WORDS["moveAsked"])
    else:
        out["reason"] = WORDS["keep"]
    return out


# ---- applying, with a named restore point -----------------------------------------------------------------------------------------------------------------

LOCKED_ASK_WORDS = "Tasks set in Routing · This would change tasks that are **Set in Routing**: {names}. Keep them as they are, or replace them?"


class Restore:
    """The named restore point "Before welcome setup": the whole MultiProxy picture as it was, kept in MultiProxy's own data folder."""

    def __init__(self, path: str):
        self.path = path

    def save(self, picture: dict, when: float) -> None:
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            readable_json.dump({"name": RESTORE_NAME, "at": when, "picture": picture}, f)
        os.replace(tmp, self.path)

    def load(self) -> Optional[dict]:
        try:
            with open(self.path, encoding="utf-8") as f:
                d = json.load(f)
            return d if isinstance(d, dict) and isinstance(d.get("picture"), dict) else None
        except (OSError, ValueError):
            return None


def _picture_after(setup: Setup, prev: dict, ports: Ports, selection: dict) -> tuple:
    pre = preview(setup, selection, ports)
    cur = ports.tc.picture()
    routes = json.loads(json.dumps(cur["routes"]))
    for r in pre["rows"]:
        if r["action"] == "move":
            routes[r["key"]] = {"ais": r["after"]["ais"], "how": r["after"]["how"], "slow_limit_s": (routes.get(r["key"]) or {}).get("slow_limit_s")}
    ee = cur.get("everything_else")
    if pre["everythingElse"]["action"] == "move":
        ee = {"ais": pre["everythingElse"]["after"]["ais"], "how": "order", "slow_limit_s": None}
    return {**cur, "routes": routes, "everything_else": ee}, pre


async def apply(setup: Setup, selection: Optional[dict], ports: Ports, *, stamp: Optional[str], reread: Callable[[], Setup], restore: Restore) -> dict:
    """Write the chosen tasks' routes (and Everything else) together: one save, one Undo entry named "Before welcome setup", and the named restore point. SkyrimNet is read AGAIN first:
    if what the preview depends on changed, nothing is written and a fresh preview comes back."""
    fresh = reread()
    if fresh.status != "found" or fresh.fingerprint != setup.fingerprint:
        return {"ok": False, "stale": True, "words": WORDS["stale"], "setup": fresh.public(), "preview": preview(fresh, selection, ports) if fresh.status == "found" else None}
    picture, pre = _picture_after(fresh, None, ports, selection or {})
    before = ports.tc.picture()
    if not kinds_of(selection)["tasks"]:          # the tasks were left off: nothing of MultiProxy's routes changes, so nothing is written and no restore point is made
        return {"ok": True, "preview": pre, "read": ports.tc.read()}
    # A task set in Routing is only replaced when the player says so: "keep" leaves them (the setup still repairs everything else), "replace" takes SkyrimNet's.
    held = [r["key"] for r in pre["rows"] if r["action"] == "move" and r.get("setInRouting")]
    if pre["everythingElse"]["action"] == "move" and ports.tc.locked("everything_else"):
        held.append("everything_else")
    choice = (selection or {}).get("locked")
    if held and choice not in ("keep", "replace"):
        names = [ports.tc._label(k) for k in held]
        raise Refused("locked", LOCKED_ASK_WORDS.format(names=", ".join(names)), tasks=names, keys=held)
    replace = {m for k in held for m in ports.tc._members(k)} if choice == "replace" else set()
    got = await ports.tc.apply_picture(picture, stamp=stamp, what=RESTORE_NAME, replace=replace)
    restore.save(before, ports.clock() if ports.clock else 0)
    return {"ok": True, "preview": pre, "read": ports.tc.read(), **({"note": got["note"]} if got.get("note") else {})}


def restore_preview(restore: Restore, ports: Ports) -> Optional[dict]:
    """What putting the restore point back would change (per task: now, then), shown before restoring. None when there is no restore point."""
    r = restore.load()
    if not r:
        return None
    now, then = ports.tc.picture(), r["picture"]
    rows = []
    for key in sorted(set(now["routes"]) | set(then.get("routes") or {})):
        a, b = now["routes"].get(key), (then.get("routes") or {}).get(key)
        if a != b:
            rows.append({"key": key, "label": job_names.NAMES.name(key), "now": routing_view.route_ais(a), "then": routing_view.route_ais(b)})
    ee = now.get("everything_else") != then.get("everything_else")
    return {"name": r["name"], "at": r["at"], "rows": rows, "everythingElse": ee, "decisions": now.get("decisions") != then.get("decisions"), "voice": now.get("voice") != then.get("voice")}


async def restore_now(restore: Restore, ports: Ports, *, stamp: Optional[str]) -> dict:
    r = restore.load()
    if not r:
        raise Refused("nothing-to-restore", "No restore point · There's no restore point.")
    await ports.tc.apply_picture(r["picture"], stamp=stamp, what="Restore: " + RESTORE_NAME)
    return ports.tc.read()


# ---- the two preset files ---------------------------------------------------------------------------------------------------------------------------------

class FormatError(Exception):
    pass


def _ind(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _is_blank_or_comment(line: str) -> bool:
    s = line.strip()
    return not s or s.startswith("#")


_KEY = re.compile(r"^(\s*)([A-Za-z0-9_.\-]+):(?:\s|$)")


def _children(lines: list, indent: int) -> list:
    """The `key:` entries at exactly `indent`, each with its lines (comments and blank lines go with the entry above). [(key, [lines])]; leading comments are returned under key None."""
    out: list = []
    for ln in lines:
        m = _KEY.match(ln) if not _is_blank_or_comment(ln) else None
        if m and _ind(ln) == indent:
            out.append((m.group(2), [ln]))
        elif out:
            out[-1][1].append(ln)
        else:
            out.append((None, [ln]))
    return out


def _section(text_lines: list, key: str, indent: int = 0) -> tuple:
    """(start, end) line numbers of the block under `key:` at `indent` (the key line excluded), or raise."""
    start = None
    for i, ln in enumerate(text_lines):
        m = _KEY.match(ln)
        if m and m.group(2) == key and _ind(ln) == indent and start is None:
            start = i
            continue
        if start is not None and not _is_blank_or_comment(ln) and _ind(ln) <= indent:
            return start + 1, i
    if start is None:
        raise FormatError(f"no {key}")
    return start + 1, len(text_lines)


def _shift(lines: list, by: int) -> list:
    out = []
    for ln in lines:
        if not ln.strip():
            out.append("")
        elif by >= 0:
            out.append(" " * by + ln)
        else:
            if _ind(ln) < -by:
                raise FormatError("indent")
            out.append(ln[-by:])
    return out


def _task_fields(block_lines: list, indent: int) -> list:
    """The fields of one task block at the field indent: [(key, lines)] (comment lines in front of the first field are dropped: they belong to the source file, not the preset)."""
    return [(k, ls) for k, ls in _children(block_lines, indent) if k is not None]


def _field_indent(lines: list) -> int:
    for ln in lines:
        if not _is_blank_or_comment(ln):
            return _ind(ln)
    raise FormatError("empty")


def _qs_name(raw_key: str) -> str:
    """The model name the preset gives one task: `multiproxy/<task>` (the Dialogue task is SkyrimNet's `default` and is named `multiproxy/dialogue`); a task with no usable key keeps plain `multiproxy`."""
    return routing.quick_switch_name("dialogue" if raw_key == "default" else raw_key)


def _edit_model(fields: list, finder_indent: int, pid: str, name: str = routing.RESERVED_MODEL) -> list:
    """Point one task's fields at MultiProxy: model_name becomes multiproxy; model_params keeps only its first entry, with the MultiProxy provider id (and its model name, when it has one).
    Everything else, comments included, is left as it was."""
    ind = finder_indent
    out, have_name, have_params = [], False, False
    for key, ls in fields:
        if key == "model_name":
            if len(ls) != 1 or not re.match(r"^\s*model_name:\s*[^|>\s#&*!][^#]*?(\s+#.*)?$", ls[0]):
                raise FormatError("model_name")
            out.append((key, [" " * ind + f"model_name: {name}"]))
            have_name = True
        elif key == "model_params":
            have_params = True
            out.append((key, _edit_params(ls, ind, pid, name)))
        else:
            out.append((key, ls))
    if not have_name:
        out.insert(0, ("model_name", [" " * ind + f"model_name: {name}"]))
    if not have_params:
        out.append(("model_params", [" " * ind + "model_params:", " " * (ind + 2) + f"- provider_id: {pid}"]))
    return out


def _swap_names(value: str, idxs: list, name: str = routing.RESERVED_MODEL) -> str:
    """A comma list of model names with the entries at `idxs` (0-based) replaced by `multiproxy`; every other name and the spacing around it stay as they were."""
    parts = value.split(",")
    for i in idxs:
        if i < len(parts):
            p = parts[i]
            lead, tail = p[:len(p) - len(p.lstrip())], p[len(p.rstrip()):]
            parts[i] = lead + name + tail
    return ",".join(parts)


def _rename_param_names(ls: list, idxs: list, name: str) -> list:
    """In a `model_params` block, the entries at `idxs` that carry their own `name` get the new one. Only that value changes."""
    out, item, dash, column = [], -1, None, None
    for ln in ls:
        m = re.match(r"^(\s*)-\s+", ln) if not _is_blank_or_comment(ln) else None
        if m and (dash is None or len(m.group(1)) == dash):
            item, dash, column = item + 1, len(m.group(1)), m.end()
        key = re.match(r"""^(\s*(?:-\s+)?name:\s*)(?:"[^"]*"|'[^']*'|[^#]*?)(\s+#.*)?$""", ln)
        if key and item in idxs and ln.find("name:") == column:
            ln = key.group(1) + name + (key.group(2) or "")
        out.append(ln)
    return out


def _edit_partial(fields: list, ind: int, idxs: list, name: str = routing.RESERVED_MODEL) -> list:
    """A rotation where only some entries are MultiProxy's: the model names at `idxs` become `multiproxy`, and so does each of those entries' own `name` in model_params; the other
    names, the order and every other field stay."""
    out, done = [], False
    for key, ls in fields:
        if key == "model_name":
            m = re.match(r"^(\s*model_name:\s*)([^|>\s#&*!][^#]*?)(\s+#.*)?$", ls[0]) if len(ls) == 1 else None
            if not m:
                raise FormatError("model_name")
            out.append((key, [m.group(1) + _swap_names(m.group(2), idxs, name) + (m.group(3) or "")]))
            done = True
        elif key == "model_params":
            out.append((key, _rename_param_names(ls, idxs, name)))
        else:
            out.append((key, ls))
    if not done:
        raise FormatError("model_name missing")
    return out


def _edit_params(ls: list, ind: int, pid: str, name: str = routing.RESERVED_MODEL) -> list:
    head = ls[0]
    if not re.match(r"^\s*model_params:\s*(#.*)?$", head):
        raise FormatError("model_params")
    body = [ln for ln in ls[1:]]
    dash_ind = None
    for ln in body:
        if not _is_blank_or_comment(ln):
            dash_ind = _ind(ln)
            break
    if dash_ind is None or not body[[i for i, ln in enumerate(body) if not _is_blank_or_comment(ln)][0]].lstrip().startswith("- "):
        raise FormatError("model_params list")
    items, cur = [], None
    for ln in body:
        if not _is_blank_or_comment(ln) and _ind(ln) == dash_ind and ln.lstrip().startswith("- "):
            cur = [ln]
            items.append(cur)
        elif cur is not None:
            cur.append(ln)
        else:
            raise FormatError("model_params item")
    first = [ln for ln in items[0]]
    while first and _is_blank_or_comment(first[-1]):
        first.pop()
    done_pid = False
    for i, ln in enumerate(first):
        m = re.match(r"^(\s*(?:- )?)provider_id:\s*.*$", ln)
        if m:
            first[i] = f"{m.group(1)}provider_id: {pid}"
            done_pid = True
        m = re.match(r"^(\s*(?:- )?)name:\s*.*$", ln)
        if m and (_ind(ln) == dash_ind + 2 or ln.lstrip().startswith("- ")):
            first[i] = f"{m.group(1)}name: {name}"
    if not done_pid:
        first.append(" " * (dash_ind + 2) + f"provider_id: {pid}")
    return [head] + first


def _expected_partial(src_task: dict, idxs: list, name: str = routing.RESERVED_MODEL) -> dict:
    new = copy.deepcopy(src_task)
    new["model_name"] = _swap_names(str(src_task["model_name"]), idxs, name)
    params = new.get("model_params")
    if isinstance(params, list):
        for i in idxs:
            if i < len(params) and isinstance(params[i], dict) and "name" in params[i]:
                params[i] = {**params[i], "name": name}
    return new


def _expected(src_task: dict, pid: str, name: str = routing.RESERVED_MODEL) -> dict:
    new = copy.deepcopy(src_task)
    new["model_name"] = name
    mp = new.get("model_params")
    if isinstance(mp, list) and mp and isinstance(mp[0], dict):
        first = dict(mp[0])
        first["provider_id"] = pid
        if "name" in first:
            first["name"] = name
        new["model_params"] = [first]
    else:
        new["model_params"] = [{"provider_id": pid}]
    return new


def _own_list_fields(fields: list, defaults: list, ind: int, default_ind: int, partial: bool) -> list:
    """A task with no list of its own that is being changed: first it gets a copy of the default task's list lines (the names; the per-entry settings when it has none of its own;
    how the list is picked when only some entries change), then the usual edit is made on them."""
    have = {k for k, _ in fields}
    want = ["model_name", "model_params"] + (["rotation_mode"] if partial else [])
    out = []
    for key, ls in defaults:
        if key in want and key not in have:
            ls = list(ls)
            while ls and _is_blank_or_comment(ls[-1]):
                ls.pop()
            out.append((key, _shift([ln for ln in ls if not ln.lstrip().startswith("#")], ind - default_ind)))
    return out + fields


def _own_list_values(task: dict, defaults: dict, partial: bool) -> dict:
    """`_own_list_fields` for the parsed structure."""
    new = copy.deepcopy(task)
    for k in ["model_name", "model_params"] + (["rotation_mode"] if partial else []):
        if k not in new and k in defaults:
            new[k] = copy.deepcopy(defaults[k])
    return new


def _preset_text(name: str, created: str, source_lines: list, approved: set, pids: dict, setup: Setup, partial: Optional[dict] = None) -> tuple:
    """(the preset's text, the structure it should parse to). Built from the player's own lines: only the model name and provider id of approved tasks change.
    `pids`: the MultiProxy provider id each approved task's entry gets."""
    s, e = _section(source_lines, "openrouter")
    sect = source_lines[s:e]
    f = _field_indent(sect)
    top = _children(sect, f)
    topmap = {k: ls for k, ls in top if k}
    if "variants" not in topmap:
        raise FormatError("no variants")
    out = [f"# SkyrimNet user preset", f"# Name: {name}", f"# Created: {created}", "", "variants:"]
    # default
    default_fields = [(k, ls) for k, ls in top if k in GN]
    partial = partial or {}
    if "default" in approved:
        default_fields = _edit_partial(default_fields, f, partial["default"], _qs_name("default")) if "default" in partial else _edit_model(default_fields, f, pids["default"], _qs_name("default"))
    source_defaults = [(k, ls) for k, ls in top if k in GN]
    out.append("  default:")
    for k, ls in default_fields:
        while ls and not ls[-1].strip():
            ls = ls[:-1]
        out.extend(_shift(ls, 4 - f))
    # tasks
    vlines = topmap["variants"][1:]
    if not any(not _is_blank_or_comment(x) for x in vlines):
        raise FormatError("empty variants")
    v = _field_indent(vlines)
    for k, ls in _children(vlines, v):
        if k is None:
            continue
        inner = ls[1:]
        empty = not any(not _is_blank_or_comment(x) for x in inner)
        if empty and k not in approved:
            out.append(" " * 2 + f"{k}: {{}}")
            continue
        fi = v + 2 if empty else _field_indent(inner)
        fields = [] if empty else _task_fields(inner, fi)
        if k in approved:
            if not any(fk == "model_name" for fk, _ in fields):
                fields = _own_list_fields(fields, source_defaults, fi, f, k in partial)
            fields = _edit_partial(fields, fi, partial[k], _qs_name(k)) if k in partial else _edit_model(fields, fi, pids[k], _qs_name(k))
        out.append("  " + f"{k}:")
        for fk, fls in fields:
            while fls and not fls[-1].strip():
                fls = fls[:-1]
            out.extend(_shift(fls, 2 + 2 - fi))                         # the task's fields sit 2 deeper than its key
    return "\n".join(out) + "\n"


def _src_structure(openrouter: dict, approved: set, pids: dict, partial: Optional[dict] = None) -> dict:
    """The structure a preset built from this source should parse to."""
    variants = openrouter.get("variants") or {}
    default = {k: copy.deepcopy(openrouter[k]) for k in GN if k in openrouter}
    partial = partial or {}
    exp = lambda k, v: _expected_partial(v, partial[k], _qs_name(k)) if k in partial else _expected(v, pids[k], _qs_name(k))
    out = {"default": exp("default", default) if "default" in approved else default}
    for k, v in variants.items():
        v = v if isinstance(v, dict) else {}
        out[str(k)] = exp(str(k), v if "model_name" in v else _own_list_values(v, default, str(k) in partial)) if str(k) in approved else copy.deepcopy(v)
    return {"variants": out}


def _no_secrets(node) -> bool:
    if isinstance(node, dict):
        return all(not SECRET_KEYS.search(str(k)) and _no_secrets(v) for k, v in node.items())
    if isinstance(node, list):
        return all(_no_secrets(x) for x in node)
    return True


def backup_files(folder: str) -> list:
    """The backups in the preset folder, oldest first: the first one saved, then the dated copies."""
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    dated = sorted(((m.group(1), int(m.group(2) or 1), n) for n in names for m in [_DATED_BEFORE.match(n)] if m))
    return ([FILE_BEFORE] if FILE_BEFORE in names else []) + [n for _d, _i, n in dated]


def current_backup(out_root: str) -> Optional[str]:
    """The backup that goes with the last build (the one the going-back steps name); without that record, the newest one. None when there is none."""
    files = backup_files(os.path.join(out_root, PRESET_FOLDER))
    try:
        with open(os.path.join(out_root, STATE_FILE), encoding="utf-8") as f:
            name = json.load(f).get("backup")
    except (OSError, ValueError, AttributeError):
        name = None
    return name if name in files else (files[-1] if files else None)


def _carries_preset(openrouter: dict) -> bool:
    """SkyrimNet's setup has a `multiproxy/<task>` name somewhere: the names MultiProxy's preset writes, so this is not the player's setup from before it."""
    variants = openrouter.get("variants") or {}
    return any(str(n).lower().startswith(routing.QS_PREFIX) for node in [openrouter, *variants.values()] if isinstance(node, dict) for n in _names(node.get("model_name")))


def _same_backup(path: str, expected: dict) -> bool:
    try:
        return _yaml(path) == expected
    except Exception:
        return False


def _new_backup_name(folder: str, day: str) -> str:
    if not os.path.exists(os.path.join(folder, FILE_BEFORE)):
        return FILE_BEFORE
    n = 1
    while True:
        name = f"{NAME_BEFORE} {day}.yaml" if n == 1 else f"{NAME_BEFORE} {day} {n}.yaml"
        if not os.path.exists(os.path.join(folder, name)):
            return name
        n += 1


def _backup_plan(openrouter: dict, original: dict, folder: str, out_root: str, day: str) -> tuple:
    """The backup rule, for every build: (the backup that goes with this build or None, the file to ADD now or None, whether it is the setup as it is now). A saved copy of this very
    setup is used again; a setup that already carries the preset's own names is never saved as the player's; otherwise a new file is added."""
    have = backup_files(folder)
    backup = next((n for n in have if _same_backup(os.path.join(folder, n), original)), None)
    current, added = backup is not None, None
    if backup is None and _carries_preset(openrouter):          # the preset's own result is never saved as if it were the player's setup
        backup = current_backup(out_root)
    elif backup is None:
        backup = added = _new_backup_name(folder, day)
        current = True
    return backup, added, current


def _note_backup(out_root: str, backup: str) -> None:
    tmp = os.path.join(out_root, STATE_FILE + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        readable_json.dump({"backup": backup}, f)
    os.replace(tmp, os.path.join(out_root, STATE_FILE))


class NameTaken(Exception):
    """A file of that name is already there: nothing is ever replaced."""


def _add_missing_entries(lines: list, keys: list) -> list:
    """`lines` with an empty entry (`key: {}`) at the end of `variants` for each task SkyrimNet's settings do not list yet (a mod declares it): it then gets the default's list."""
    s, e = _section(lines, "openrouter")
    sect = lines[s:e]
    vs, ve = _section(sect, "variants", _field_indent(sect))
    indent = _field_indent(sect[vs:ve])
    at = s + ve
    while at > s + vs and not lines[at - 1].strip():
        at -= 1
    return lines[:at] + [" " * indent + f"{k}: {{}}" for k in keys] + lines[at:]


_PID_LINE = re.compile(r"""^(\s*(?:-\s+)?provider_id:\s*)("[^"]*"|'[^']*'|[^\s#]+)(\s+#.*)?$""")


def _fix_provider_ids(text: str, valid: set, pid: str) -> tuple:
    """`text` with every `provider_id` that is not one of this SkyrimNet's saved providers (`valid`) set to `pid`, the provider that points at MultiProxy. A copied or carried-over
    preset keeps the ids of the setup it came from, and SkyrimNet then shows "Select provider...". Ids that exist here are left alone. -> (text, how many lines changed)."""
    out, n = [], 0
    for ln in text.split("\n"):
        m = _PID_LINE.match(ln)
        if m and m.group(2).strip("\"'") not in valid:
            ln = m.group(1) + (pid if re.fullmatch(r"[\w.\-]+", pid) else json.dumps(pid)) + (m.group(3) or "")
            n += 1
        out.append(ln)
    return "\n".join(out), n


def _remap_provider_ids(node, valid: set, pid: str):
    if isinstance(node, dict):
        return {k: (pid if k == "provider_id" and isinstance(v, str) and v not in valid else _remap_provider_ids(v, valid, pid)) for k, v in node.items()}
    if isinstance(node, list):
        return [_remap_provider_ids(x, valid, pid) for x in node]
    return node


def _dangling_ids(node, valid: set) -> bool:
    if isinstance(node, dict):
        return any((k == "provider_id" and isinstance(v, str) and v not in valid) or _dangling_ids(v, valid) for k, v in node.items())
    if isinstance(node, list):
        return any(_dangling_ids(x, valid) for x in node)
    return False


def _with_real_provider_ids(text: str, expected: dict, original: dict, setup: "Setup", pid: str) -> tuple:
    """(text, expected structure, source structure, lines changed) with the ids that are not this SkyrimNet's rewritten everywhere, or all three unchanged when nothing needs it or
    the file writes an id in a way that cannot be rewritten line by line (then it stays as it was)."""
    import yaml
    valid = {p["id"] for p in setup.providers}
    fixed, n = _fix_provider_ids(text, valid, pid)
    if not n or _dangling_ids(yaml.safe_load(fixed), valid):
        return text, expected, original, 0
    return fixed, _remap_provider_ids(expected, valid, pid), _remap_provider_ids(original, valid, pid), n


class _BlankProvider(Exception):
    """A task in the finished preset names a provider SkyrimNet does not have: SkyrimNet would show it blank."""


def build_task_preset(setup: Setup, tasks: list, name: str, out_root: str, *, today: Optional[str] = None, providers: Optional[dict] = None) -> dict:
    """Write `SkyrimNet Preset\\<name>.yaml`: the player's SkyrimNet setup as it is now, with ONLY `tasks` (setup task entries) pointed at MultiProxy under their own names, and the
    Decisions task on MultiProxy Decisions under `multiproxy/decisions` when it is MultiProxy's (decisions_plan). None of build_presets' first-time rules runs for any other task,
    and that is checked on the parsed file, task by task, before and after writing. `name` has been checked by the caller. `providers`: preset_providers' answer (found by
    address, picked or by name); without it, the ones found without a pick. Every provider id in the file must be one SkyrimNet has, or nothing is written.
    Never replaces or deletes a file (NameTaken when one is there). A backup is added by the same rule as ever. -> {"ok", "folder", "file", "backup"}."""
    import yaml
    if setup.status != "found":
        raise Refused("not-found", WORDS["notFound"])
    found = providers if providers is not None else preset_providers(setup)
    pid = (found.get("chat") or {}).get("id")
    dec = (found.get("decisions") or {}).get("id")
    valid = {p["id"] for p in setup.providers}
    if not pid or pid not in valid:
        if (found.get("choices") or {}).get("chat"):
            raise Refused("pick-provider", WORDS["pickProvider"])
        raise Refused("not-connected", WORDS["notConnected"], missing=(setup.connected or {}).get("missing"))
    plan = decisions_plan(setup, dec if dec in valid else None)
    if plan == "needs":
        if (found.get("choices") or {}).get("decisions"):
            raise Refused("pick-provider", WORDS["pickDecisions"])
        raise Refused("not-connected", WORDS["notConnected"], missing=(setup.connected or {}).get("missing"))
    approved, pids, partial = set(), {}, {}
    if plan == "edit":
        approved.add("decisions")
        pids["decisions"] = dec
    for task in tasks:
        key = task["key"]
        approved.add(key)
        first = task["models"][0] if task["models"] else None
        pids[key] = first["providerId"] if first and first["onMultiProxy"] and first["providerId"] in valid else pid
        if own_name_edit(task) == "partial":
            partial[key] = _own_name_idxs(task)
    folder = os.path.abspath(os.path.join(out_root, PRESET_FOLDER))
    day = today or datetime.date.today().isoformat()
    created = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    try:
        openrouter = yaml.safe_load(setup.source_text)["openrouter"]
        if not isinstance(openrouter, dict) or not isinstance(openrouter.get("variants"), dict) or not _no_secrets(openrouter.get("variants")):
            raise FormatError("shape")
        lines = setup.source_text.replace("\r\n", "\n").split("\n")
        original = _src_structure(openrouter, set(), {})
        backup, added, _current = _backup_plan(openrouter, original, folder, out_root, day)
        before_text = _preset_text(os.path.splitext(added)[0], created, lines, set(), {}, setup) if added else None
        missing = sorted(k for k in approved if k not in openrouter["variants"])
        if missing:
            lines = _add_missing_entries(lines, missing)
            openrouter = {**openrouter, "variants": {**openrouter["variants"], **{k: {} for k in missing}}}
        text = _preset_text(name, created, lines, approved, pids, setup, partial)
        expected = _src_structure(openrouter, approved, pids, partial)
        text, expected, same_as, fixed_ids = _with_real_provider_ids(text, expected, original, setup, pid)
        if _dangling_ids(yaml.safe_load(text), valid):          # never a task SkyrimNet would show with no provider
            raise _BlankProvider()

        def check(got):
            if got != expected or not _no_secrets(got):
                raise FormatError("compare")
            others = set(got["variants"]) - approved
            if others != set(same_as["variants"]) - approved or any(got["variants"][k] != same_as["variants"][k] for k in others):
                raise FormatError("an unticked task differs")
        check(yaml.safe_load(text))
        if added and yaml.safe_load(before_text) != original:
            raise FormatError("compare backup")
        os.makedirs(folder, exist_ok=True)
        if added:          # the backup first, and only ever as a new file ("x" refuses to replace one)
            with open(os.path.join(folder, added), "x", encoding="utf-8", newline="\n") as f:
                f.write(before_text)
        target = os.path.join(folder, name + ".yaml")
        try:
            out = open(target, "x", encoding="utf-8", newline="\n")
        except FileExistsError:
            raise NameTaken(name)
        try:
            with out:
                out.write(text)
            with open(target, "r", encoding="utf-8") as f:          # check what is on disk, not what was meant
                check(yaml.safe_load(f.read()))
        except BaseException:
            os.unlink(target)          # the file this call has just made, and no other
            raise
        if backup:
            _note_backup(out_root, backup)
    except _BlankProvider:
        raise Refused("blank-provider", WORDS["blankProvider"])
    except (FormatError, KeyError, TypeError, AttributeError, OSError, yaml.YAMLError):
        raise Refused("format", WORDS["format"])
    return {"ok": True, "folder": folder, "file": name + ".yaml", "backup": backup, "fixedProviderIds": fixed_ids, "decisions": plan}


def build_presets(setup: Setup, selection: Optional[dict], ports: Ports, out_root: str, *, today: Optional[str] = None) -> dict:
    """Write `SkyrimNet Preset\\MultiProxy.yaml` and, when it is needed, a backup of the player's own setup under `out_root` (MultiProxy's own folder).
    -> {"ok", "folder" (the full real path), "files", "approved", "backup" (the file to go back with, or None), "backupIsCurrent" (it is the setup as it is now),
        "original" (the first backup, when `backup` is a later one)}.
    Both are copied from the player's own file; only the model name and provider id of the ticked tasks differ in MultiProxy.yaml. Anything else stops it and creates nothing.
    A backup is only ever ADDED, never replaced, and nothing in the folder is deleted."""
    import yaml
    if setup.status != "found":
        raise Refused("not-found", WORDS["notFound"])
    chat = (setup.connected or {}).get("chat", {})
    pid = chat.get("id") if chat.get("found") else None          # the player's own provider, whatever its id; one whose fields are still wrong is not used
    if not pid:
        raise Refused("not-connected", WORDS["notConnected"], missing=(setup.connected or {}).get("missing"))
    pre = preview(setup, selection, ports)
    by_key = {t["key"]: t for t in setup.tasks}
    approved, pids, partial = set(), {}, {}
    for key, edit in pre["edits"].items():
        t = by_key[key]
        raw = "default" if key == "dialogue" else key
        approved.add(raw)
        first = t["models"][0]
        pids[raw] = first["providerId"] if first["onMultiProxy"] else pid          # a task already on one of MultiProxy's providers stays on that one
        if edit == "partial":
            partial[raw] = _mp_idxs(t)
    folder = os.path.abspath(os.path.join(out_root, PRESET_FOLDER))
    day = today or datetime.date.today().isoformat()
    try:
        src_doc = yaml.safe_load(setup.source_text)
        openrouter = src_doc["openrouter"]
        if not isinstance(openrouter, dict) or not isinstance(openrouter.get("variants"), dict) or not _no_secrets(openrouter.get("variants")):
            raise FormatError("shape")
        lines = setup.source_text.replace("\r\n", "\n").split("\n")
        created = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        original = _src_structure(openrouter, set(), {})
        backup, added, current = _backup_plan(openrouter, original, folder, out_root, day)
        main_text, _o, _s, fixed_ids = _with_real_provider_ids(_preset_text(NAME_MAIN, created, lines, approved, pids, setup, partial), _src_structure(openrouter, approved, pids, partial), original, setup, pid)
        texts = {FILE_MAIN: (main_text, _o)}
        if added:
            texts[added] = (_preset_text(os.path.splitext(added)[0], created, lines, set(), {}, setup), original)          # the name inside matches the file's
        for fname, (text, expected) in texts.items():
            got = yaml.safe_load(text)
            if got != expected or not _no_secrets(got):
                raise FormatError("compare " + fname)
    except (FormatError, KeyError, TypeError, AttributeError, yaml.YAMLError):
        raise Refused("format", WORDS["format"])
    staging = folder + ".staging"
    os.makedirs(staging, exist_ok=True)
    try:
        for fname, (text, _e) in texts.items():
            with open(os.path.join(staging, fname), "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
        for fname, (_t, expected) in texts.items():                       # validate what is on disk, not what was meant
            with open(os.path.join(staging, fname), "r", encoding="utf-8") as f:
                if yaml.safe_load(f.read()) != expected:
                    raise FormatError("disk " + fname)
        os.makedirs(folder, exist_ok=True)
        if added:          # the backup first, and only ever as a new file ("x" refuses to replace one)
            with open(os.path.join(folder, added), "x", encoding="utf-8", newline="\n") as f:
                f.write(texts[added][0])
        os.replace(os.path.join(staging, FILE_MAIN), os.path.join(folder, FILE_MAIN))
        if backup:
            _note_backup(out_root, backup)
    except (FormatError, OSError):
        raise Refused("format", WORDS["format"])
    finally:
        for n in os.listdir(staging) if os.path.isdir(staging) else []:
            try:
                os.unlink(os.path.join(staging, n))
            except OSError:
                pass
        try:
            os.rmdir(staging)
        except OSError:
            pass
    return {"ok": True, "folder": folder, "files": [FILE_MAIN] + ([backup] if backup else []), "approved": sorted("dialogue" if k == "default" else k for k in approved),
            "backup": backup, "backupIsCurrent": current, "fixedProviderIds": fixed_ids, "original": FILE_BEFORE if backup != FILE_BEFORE and os.path.isfile(os.path.join(folder, FILE_BEFORE)) else None}


# ---- the check data for the verification step -------------------------------------------------------------------------------------------------------------

def task_checks(db_path: str, seen: "task_choices.SeenBook", keys: list, since: float = 0.0) -> dict:
    """Per task: the name its last request arrived under (multiproxy or another), and whether a request of that task completed with an answer, by which model. Arrival comes from the
    seen book the server keeps while the page is closed; completion from the request history it already keeps (one row per attempt: `success`, `model`, `provider`).
    -> {key: {"name": the exact name to type for it, "arrival", "arrivedAt", "isMultiproxy", "answered": bool|None (None: no history), "answeredBy", "answeredAt"}}"""
    out = {k: {"name": routing.quick_switch_name(k), "arrival": None, "arrivedAt": None, "isMultiproxy": False, "answered": None, "answeredBy": None, "answeredAt": None} for k in keys}
    for k in keys:
        s = seen.get(k)
        if s and s["at"] >= since:
            out[k].update(arrival=s["model"], arrivedAt=s["at"], isMultiproxy=routing.is_reserved(s["model"]))
    try:
        with sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=2.0) as conn:
            rows = conn.execute("SELECT job, model, provider, ts FROM speed_history WHERE success = 1 AND job IS NOT NULL AND ts >= ? ORDER BY ts", (since,)).fetchall()
    except sqlite3.Error:
        rows = None
    if rows is not None:
        for k in keys:
            out[k]["answered"] = False
        for job, model, provider, ts in rows:
            for k in str(job).split("/"):
                if k in out:
                    out[k].update(answered=True, answeredBy=model, answeredAt=ts)
    return out
