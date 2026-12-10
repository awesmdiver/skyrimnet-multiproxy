"""The Courier log's lines for the things that run on this device: the voice, the decision model and speech to text (courier.py, voice_wiring.py, decision_wiring.py).

One line per change of state, with a time (the log adds it) and the name of the thing, so a missing voice can be explained from `courier.log` alone: it started, how long it took,
it is ready, it stopped (and who asked), it failed to start (and the short reason), it stopped by itself, it was restarted. The main device can also say why it did NOT start
something by itself when the device came online (`note`): the words come from the table here, never from the network.

Never written: keys, the words of a prompt, a reply or a line, or a path of the player's own (`clean_reason` takes paths out; names of models and engines only).
The loop reads each thing's state once a second and writes only when it CHANGED, so a request never writes a line, and the same failure after the same failure is written once.
"""
from __future__ import annotations

import asyncio
import contextvars
import re
import time
from typing import Any, Callable, Optional

ASKED_HEADER = "X-MultiProxy-Asked"          # sent by the main device with a start: why it asked (one of WHO's keys); no header means a button press
ASKED: contextvars.ContextVar = contextvars.ContextVar("multiproxy_asked", default="")      # set on the main device around a start it sends by itself

WHO = {
    "button": "asked by the main device",
    "autostart": "started by itself when the device came online",
    "update": "started again after a Courier update",
    "moved": "started because it moved to this device",
}
SELF_START = "started by this device itself"

SKIPPED = {          # why the main device did not start something by itself (the words the Courier log gets)
    "off_for_device": "starting by itself is switched off for this device",
    "elsewhere": "it is set to run on another device",
    "not_installed": "it is not installed on this device",
    "no_licence": "its licence has not been accepted on this device",
    "stopped_by_hand": "it was stopped by hand, so it stays off until it is started",
    "running": "it is already running",
    "manual_start": "the setting Start other devices' models myself is switched on",
    "updating": "this device's Courier is updating, and it starts again afterwards",
    "cloud_only": "the decision model is not in use (cloud only is on)",
    "installing": "it is still being installed",
}


async def tell_skipped(logger, r, thing: str, code: str, name: str) -> None:
    """The main device did not start `name` on device `r` by itself: one line in its own log, and the same reason in the device's Courier log (an older Courier ignores it)."""
    if code not in SKIPPED:
        return
    logger.info(f"Not starting {name} on {r.label} by itself: {SKIPPED[code]}.")
    try:
        await r.client.events_note(thing, code)
    except Exception:
        pass


async def note_only(r, thing: str, code: str) -> None:
    """Only the device's own log (the main log already said it)."""
    try:
        await r.client.events_note(thing, code)
    except Exception:
        pass


async def asked_as(why: str, awaitable):
    """Await a start request with the reason the main device sends along, so the Courier log says who asked (WHO's keys)."""
    token = ASKED.set(why)
    try:
        return await awaitable
    finally:
        ASKED.reset(token)

_PATH = re.compile(r"[A-Za-z]:[\\/][^\s\"'“”]*|(?:/[\w.\-]+){2,}/?")
_KEYISH = re.compile(r"\b(?:sk|key|tok|pk)[-_][A-Za-z0-9_\-]{8,}\b|\b[A-Za-z0-9]{32,}\b")


def clean_reason(text: Any, limit: int = 160) -> str:
    """A short reason for the log: one line, no paths, nothing that looks like a key, the title part of "Title · message" kept with its message."""
    s = " ".join(str(text or "").replace("`", "").split())
    s = _KEYISH.sub("(removed)", _PATH.sub("(a file)", s))
    return (s[: limit - 1] + "…") if len(s) > limit else s


def _norm(state: str) -> str:
    s = str(state or "").lower()
    if s in ("starting", "getting_ready", "loading"):
        return "starting"
    if s in ("ready", "running", "too_slow"):
        return "ready"
    if s == "died":
        return "died"
    if s in ("error", "failed"):
        return "error"
    return "stopped"          # stopped, not installed, installing, off


LET_GO_SECONDS = 30.0          # a stop this soon after the program let go of a voice itself is that stop


class CourierEvents:
    """`things`: {key: fn() -> {"label": "The voice (Higgs)", "state": str, "detail": str, "exit": int|None}}. The label is the name of the thing; fn must never raise."""

    def __init__(self, log, things: dict, clock: Callable[[], float] = time.time, own: bool = False):
        """`own`: the main PC's log for ITS OWN voice and decision model (nobody tells it who pressed what, so it says only what happened)."""
        self.log, self.things, self.clock, self.own = log, things, clock, own
        self._seen: dict = {}          # key -> (normalised state, since)
        self._asks: dict = {}          # key -> (action, who, when): the last start/stop/restart request that arrived here
        self._fail: dict = {}          # key -> the reason of the last failure logged with no "ready" since (never written twice in a row)
        self._skip: dict = {}          # key -> the last "did not start by itself" reason logged, cleared when the thing starts

    # ---- what the routes tell it -----------------------------------------------------------------------------------------------------
    def asked(self, key: str, action: str, header: str = "") -> None:
        """A start, stop or restart request reached this device (`header` is the main device's own reason, if it sent one)."""
        who = header if header in WHO else "button"
        self._asks[key] = (action, who, self.clock())

    def note(self, key: str, code: str) -> bool:
        """The main device says it did not start this by itself, and why. Written once per reason (until the thing starts). False when the key or reason is not known."""
        if key not in self.things or code not in SKIPPED:
            return False
        if self._skip.get(key) == code:
            return True
        self._skip[key] = code
        self.log.info(f"{self._info(key)['label']} was not started by itself: {SKIPPED[code]}.")
        return True

    # ---- the loop --------------------------------------------------------------------------------------------------------------------
    def _info(self, key: str) -> dict:
        try:
            d = self.things[key]() or {}
        except Exception:
            d = {}
        return {"label": str(d.get("label") or key), "state": d.get("state") or "", "detail": d.get("detail") or "", "exit": d.get("exit"), "letGo": str(d.get("letGo") or "")}

    def _ask_for(self, key: str, actions: tuple) -> Optional[tuple]:
        a = self._asks.get(key)
        if a and a[0] in actions and self.clock() - a[2] < 900:
            return a
        return None

    def poll(self) -> None:
        """One pass: a line for each thing whose state changed since the last pass. The first pass only remembers (no line for what was already so)."""
        for key in list(self.things):
            d = self._info(key)
            now = _norm(d["state"])
            old = self._seen.get(key)
            if old is None:
                self._seen[key] = (now, self.clock())
                continue
            if old[0] == now:
                continue
            try:
                self._changed(key, d, old[0], now, old[1])
            except Exception:
                pass          # (a line that cannot be written never stops the loop)
            self._seen[key] = (now, self.clock())

    def _changed(self, key: str, d: dict, old: str, now: str, since: float) -> None:
        label, why = d["label"], clean_reason(d["detail"])
        if now == "starting":
            ask = self._ask_for(key, ("start", "restart"))
            how = (("restart " if ask[0] == "restart" else "") + WHO[ask[1]]) if ask else ("on this PC" if self.own else SELF_START)
            self._skip.pop(key, None)
            if self._fail.get(key):
                return          # (the same failure again after a start: nothing new to say until it works or fails differently)
            self.log.info(f"{label} is starting ({how}).")
        elif now == "ready":
            self._fail.pop(key, None)
            self.log.info(f"{label} is ready" + (f" (took {max(0.0, self.clock() - since):.0f} s)." if old == "starting" else "."))
        elif now == "stopped":
            ask = self._ask_for(key, ("stop", "restart"))
            if old not in ("ready", "starting"):
                return
            if self.own:
                self.log.info(f"{label} stopped.")
            elif ask and ask[0] == "restart":
                self.log.info(f"{label} is restarting ({WHO[ask[1]]}).")
            elif ask:
                self.log.info(f"{label} stopped ({WHO[ask[1]]}).")
            elif d["letGo"]:          # (the program stopped it itself, for a reason it knows)
                self.log.info(f"{label} stopped {d['letGo']}.")
            else:
                self.log.info(f"{label} stopped without being asked to.")
            self._fail.pop(key, None)
        else:          # died or error
            code = d.get("exit")
            tail = f", exit code {code}" if isinstance(code, int) else ""
            sig = why or now
            if self._fail.get(key) == sig:
                return          # (written once; again only when the reason changes or it worked in between)
            self._fail[key] = sig
            if old == "ready":
                self.log.warning(f"{label} stopped by itself (it crashed{tail}): {why or 'no reason was given'}.")
            elif old == "starting":
                self.log.warning(f"{label} failed to start{tail}: {why or 'no reason was given'}.")
            else:
                self.log.warning(f"{label} reported a problem{tail}: {why or 'no reason was given'}.")

    async def run(self) -> None:
        while True:
            await asyncio.sleep(1.0)
            self.poll()
