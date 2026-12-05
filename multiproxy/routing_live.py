"""What the new Routing page reads (Routing 5.0 step 2, design/routing-5-0-spec.md sections 1, 6 and 6a): the state words for the task list, what the flow map needs to know
about a flow, and the other choices SkyrimNet lists for a task. Pure: multiproxy.py gathers what is true now and hands it in. Nothing here is drawn yet.
"""
import re
from typing import Callable, Optional

# The task list's words (spec 1).
WORD_NO_REQUESTS = "no requests yet"
WORD_BACKUP = "Backup covering"
WORD_EVERYTHING_ELSE = "uses Everything else"
WORD_NO_MODEL = "No model picked"
WORD_ALL_DOWN = "All models down"
RED, AMBER, GREY, GREEN = "red", "amber", "grey", "green"

# A model's state. The first three of these cannot answer now; "unknown" is a device that did not say, and is not counted against anything.
STOPPED, OFFLINE, UNAVAILABLE, READY, LOADING, UNKNOWN = "stopped", "offline", "unavailable", "ready", "loading", "unknown"
DOWN = (STOPPED, OFFLINE, UNAVAILABLE)


def flow_state(how: str, models: list) -> dict:
    """What the map says about a flow. `models`: [{"state", "resting": None or {...}}] in saved order.
    standingIn: with ordered backups, the place (0 = first) of the model answering for one ahead of it that is resting or can't answer. skippingResting: with Take turns or Fastest right now, how
    many resting models are being skipped. allResting: every model that could answer is resting (they are still tried). nothingCanAnswer: no model, or every one is down."""
    up = [m for m in models if m["state"] not in DOWN]
    resting = [m for m in models if m.get("resting")]
    all_resting = bool(up) and all(m.get("resting") for m in up)
    standing = None
    if how == "order" and resting and not all_resting:
        for i, m in enumerate(models):
            if not m.get("resting") and m["state"] not in DOWN:
                standing = i if i else None
                break
    return {"standingIn": standing, "skippingResting": len(resting) if how != "order" and not all_resting else 0, "allResting": all_resting, "nothingCanAnswer": not up}


def dot_and_word(*, models: list, state: dict, backup_used: bool, seen: bool) -> tuple:
    """(dot, word) for a task that has a flow. Red only when nothing can answer; amber when something is wrong but covered; grey until a request has come."""
    if state["nothingCanAnswer"]:
        return RED, WORD_ALL_DOWN if models else WORD_NO_MODEL
    wrong = any(m.get("resting") or m["state"] in DOWN for m in models)
    if backup_used:
        return AMBER, WORD_BACKUP
    word = "" if seen else WORD_NO_REQUESTS
    return (AMBER if wrong else GREEN if seen else GREY), word


# A name that is really an address or carries a key is never passed on, whatever box of SkyrimNet's it was typed into.
_UNSAFE = re.compile(r"://|\bsk-[A-Za-z0-9_\-]{8,}|\bAIza[A-Za-z0-9_\-]{10,}|\bBearer\s|\b[A-Fa-f0-9]{32,}\b|[?&](key|token)=", re.I)
HIDDEN = "(hidden)"


def _safe(text) -> str:
    text = str(text or "")
    return HIDDEN if _UNSAFE.search(text) else text[:200]


# ---- a model on another device (a Courier's own report) ------------------------------------------------------------------------------------------------------
# What each program really does with a model that is not loaded (courier_adapters.py, and LM Studio's own documentation):
#   Ollama     the Courier loads it when a request arrives, as long as Ollama is running. Not running: the Courier refuses and never starts it for a request.
#   LM Studio  the request is passed on, and LM Studio loads it when its "load on demand" setting is on (its default for new installs), as long as its server is running.
#              With that setting off the request fails, and the model then rests like any model that fails. Not running: refused, as above.
#   llama.cpp  the Courier starts a stopped model when a request arrives (whether or not anything of llama.cpp is running there).
#   Claude, Copilot   listed only while signed in there.
ON_DEMAND_WHILE_RUNNING = ("ollama", "lmstudio")


def courier_state(listed: Optional[str], program: Optional[str], running: dict, listed_any: bool) -> str:
    """A model's state on a Courier device. `listed`: its state in the device's report ("running", "starting", "available" = not loaded, "stopped", "unloaded", "error"),
    None when the report does not list it. `program`: the program that has it. `running`: {program: whether it answers right now} for the installed ones."""
    if listed is None:
        servers = [running[p] for p in ON_DEMAND_WHILE_RUNNING if p in running]
        if servers and not any(servers):          # every program that could have it is off, so none lists it: it is stopped, not gone
            return STOPPED
        return UNAVAILABLE if listed_any else UNKNOWN
    if listed == "running":
        return READY
    if listed == "starting":
        return LOADING
    if listed == "error":
        return UNAVAILABLE
    if listed == "available":
        if program in ON_DEMAND_WHILE_RUNNING:
            return READY if running.get(program, True) else STOPPED
        return READY if program == "llamacpp" else UNKNOWN
    return STOPPED if listed in ("stopped", "unloaded") else UNKNOWN


def skyrimnet_choices(tasks: list, keys, label_of: Callable[[str], str]) -> list:
    """SkyrimNet's own list for each task of an entry that has something besides MultiProxy in it: [{"key", "label", "count", "lines": [{"multiproxy", "provider", "model"}]}],
    the lines in SkyrimNet's order, MultiProxy wherever it stands (spec 6a). `tasks`: skyrimnet_import's task entries (its default one as "dialogue"). Names only: never an
    address or a key. A task whose list is only MultiProxy, or that SkyrimNet does not have, is left out."""
    by_key = {t.get("key"): t for t in tasks or []}
    out = []
    for k in keys:
        models = (by_key.get(k) or {}).get("models") or []
        if not models or all(m.get("onMultiProxy") for m in models):
            continue
        lines = [{"multiproxy": True, "provider": "", "model": ""} if m.get("onMultiProxy") else
                 {"multiproxy": False, "provider": _safe(m.get("providerName")), "model": _safe(m.get("name"))} for m in models]
        out.append({"key": k, "label": label_of(k), "count": len(lines), "lines": lines})
    return out
