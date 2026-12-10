"""The two Settings switches "Start this PC's models myself" and "Start other devices' models myself". They sit under "When MultiProxy starts": with one on, MultiProxy never
starts by itself a model or engine there that was NOT running.

What WAS running and was stopped by an update or an interruption comes back by itself, switch on or off (2026-12-07): everything that ran on a device when its Courier was
updated (courier_restarts.py), the local decision model after a crash, and a model the graphics-memory guard stopped (the voice's own restarts after a crash or a stuck line
never looked at the switches). Their limits on retries are the same either way. What the person stopped themselves never comes back.

Which switch applies follows where the thing RUNS, never where the request came from. Both are off by default and read live at every automatic start, so no restart is needed;
turning one on stops nothing already running. A person's Start, Restart, test or benchmark is never held back. Every word of the switches lives here, in one place.

* This PC (`start_models_myself`) holds back: the models that start when MultiProxy opens, a request to a stopped model, the keep-warm of a local Ollama model, and the
  quick-decision / voice / speech-to-text engines starting on their own.
* Other devices (`start_other_models_myself`) holds back: the voice and the decision model starting when a device comes online or the voice moves there, a request to a model
  that is not loaded in a Courier's built-in llama.cpp, and speech to text starting with the Courier.

What loads by itself at all is only what was started (2026-12-09): local chat models keep a "started" list (local_models.LocalModels.started), and a voice or decision model
a person shut down is written down below (`SHUT_DOWN_KEY`) so it stays off after a restart.

Before 5.1.0 there was one switch for both. Until a person changes one, the other-devices switch has no value of its own and reads the saved one (`other_is_on`); the first
change of either switch writes it down (`keep_apart`), and from then on the two are separate.
"""

KEY = "start_models_myself"
OTHER_KEY = "start_other_models_myself"          # saved as true or false; absent = not separated yet (it reads KEY)

TITLE = "Start this PC's models myself"
OTHER_TITLE = "Start other devices' models myself"
HINT = "Won't start until you press Start."

WORDS = {
    "title": TITLE,
    "hint": HINT,
    "otherTitle": OTHER_TITLE,
    "otherHint": HINT,
    # (no formatting marks: these also go to SkyrimNet as the error text)
    "refused": f"Model not started. Press Start in Models, or turn off {TITLE}.",
    "refusedOther": f"Model not started. Press Start in Models, or turn off {OTHER_TITLE}.",
    # Quick Test, on hover over "Voice not running" when a switch is what holds the voice back
    "heldHere": f"Settings: {TITLE} is on.",
    "heldOther": f"Settings: {OTHER_TITLE} is on.",
}


def is_on(cfg: dict) -> bool:
    """This PC's switch."""
    return bool((cfg or {}).get(KEY))


def other_is_on(cfg: dict) -> bool:
    """The other devices' switch."""
    cfg = cfg or {}
    return bool(cfg[OTHER_KEY]) if OTHER_KEY in cfg else is_on(cfg)


SHUT_DOWN_KEY = "services_shut_down"          # ["voice:this", "decisions:<device id>", ...]


def shut_down(cfg: dict, kind: str) -> set:
    """Where a person shut this service down ("this" and device ids): MultiProxy does not start it there by itself until they start it."""
    return {str(x).split(":", 1)[1] for x in (cfg or {}).get(SHUT_DOWN_KEY) or [] if str(x).startswith(kind + ":")}


def note_shut_down(load_cfg, save_cfg, kind: str, place: str, on: bool) -> None:
    """The person's own Shut down (on) or Start (off). Nothing else writes this: closing, a crash, a move or an update is not a Shut down."""
    cfg = load_cfg()
    have = [str(x) for x in cfg.get(SHUT_DOWN_KEY) or []]
    item = f"{kind}:{place}"
    if not place or (item in have) == on:
        return
    have = have + [item] if on else [x for x in have if x != item]
    if have:
        cfg[SHUT_DOWN_KEY] = have
    else:
        cfg.pop(SHUT_DOWN_KEY, None)
    save_cfg(cfg)


def keep_apart(cfg: dict) -> None:
    """Write the other devices' switch down as it reads now. Call it before changing either switch, so a change to one never moves the other."""
    cfg[OTHER_KEY] = other_is_on(cfg)
