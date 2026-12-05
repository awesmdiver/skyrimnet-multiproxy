"""Why is it quiet? (5.0, 2026-12-04; design/mockup-skyrimnet-api-voice-features.html, Revision 4). One line under the voice, on the Voice tab and on a voice's Speeds
page, saying what MultiProxy is waiting for during a pause. Only what MultiProxy really knows, worked out when asked:

  * ``making``    - a game voice line is being made (or waits for its turn at the voice): "Making voice for Gisli" (the name only when SkyrimNet's log or the mod gives it);
  * ``ai``        - a talking request (routing.is_talking: Dialogue, Combat) that SkyrimNet sent through MultiProxy is still being answered: "Waiting on the AI";
  * ``skyrimnet`` - a talking reply finished in the last SKYRIMNET_WINDOW_S and no voice line has come since: SkyrimNet has the words and hasn't asked for the voice yet:
                    "Waiting on SkyrimNet";
  * ``None``      - nothing to wait for: the line is empty (it keeps its height, so nothing moves).

"Speaking queued lines (N)" is left out: SkyrimNet's speech queue count is in its Papyrus API, not in the C++ API our mod uses.

A state shows only once something has been going on for SHOW_AFTER_S (a quick line doesn't flicker); moving from one state to another while busy shows at once. The words
themselves are the page's (quiet_line_ui.py); this module gives the state and the name. Nothing is saved, and no words of a line are kept beyond the voice's own job.
"""
import threading
import time
from typing import Callable, Iterable, Optional

from fastapi import FastAPI

import routing

SHOW_AFTER_S = 1.0             # a pause shorter than this shows nothing
SKYRIMNET_WINDOW_S = 10.0      # after a talking reply, "Waiting on SkyrimNet" for at most this long (until a voice line comes)
STALE_S = 30 * 60.0            # a request that never said it finished is forgotten after this (as quick_stats.InFlight does)


class QuietWatch:
    """The talking requests in flight and when the last one finished. `started(key, rec)` when SkyrimNet's request begins (its record is read later, once its job is
    known), `left(key)` when it is answered or given up. Thread-safe (the in-flight counter it rides on is)."""

    def __init__(self, clock: Callable[[], float] = time.time):
        self.clock = clock
        self._reqs: dict = {}                 # key -> (record, started at)
        self._lock = threading.Lock()
        self.last_talk_end: Optional[float] = None
        self._busy_since: Optional[float] = None
        self._was: Optional[str] = None

    def started(self, key: str, rec) -> None:
        now = self.clock()
        with self._lock:
            for k in [k for k, (_r, t) in self._reqs.items() if now - t > STALE_S]:
                del self._reqs[k]
            self._reqs[key] = (rec, now)

    def left(self, key: str) -> None:
        with self._lock:
            got = self._reqs.pop(key, None)
        if got is not None and _talking(got[0]):
            self.last_talk_end = self.clock()

    def talking_since(self) -> Optional[float]:
        """When the oldest talking request still in flight began; None when there is none."""
        with self._lock:
            starts = [t for r, t in self._reqs.values() if _talking(r)]
        return min(starts) if starts else None

    def raw(self, lines: Iterable[tuple], last_line_at: Optional[float]) -> tuple:
        """(state, who, since) right now, before the one-second rule. `lines`: the game voice lines in progress as (arrived, who or None); `last_line_at`: when the
        last game voice line arrived."""
        now = self.clock()
        lines = sorted(lines, key=lambda x: x[0])
        if lines:
            who = next((w for _a, w in lines if w), None)
            return "making", who, lines[0][0]
        since = self.talking_since()
        if since is not None:
            return "ai", None, since
        end = self.last_talk_end
        if end is not None and now - end < SKYRIMNET_WINDOW_S and (last_line_at is None or last_line_at < end):
            return "skyrimnet", None, end
        return None, None, None

    def state(self, lines: Iterable[tuple], last_line_at: Optional[float]) -> dict:
        """What the line says now: {"state": making | ai | skyrimnet | None, "who": name or None}. Shown once the busy spell is SHOW_AFTER_S old."""
        st, who, since = self.raw(lines, last_line_at)
        now = self.clock()
        if st is None:
            self._busy_since, self._was = None, None
            return {"state": None, "who": None}
        if self._was is None or self._busy_since is None:
            self._busy_since = since if since is not None else now          # (from when it really began, not from when the page asked)
        self._was = st
        if now - self._busy_since < SHOW_AFTER_S:
            return {"state": None, "who": None}
        return {"state": st, "who": who if st == "making" else None}


def _talking(rec) -> bool:
    """A request's record is a talking one: its task keys (or its job key) name a talking job. Read when asked: the job is set a moment after the request begins."""
    if rec is None:
        return False
    keys = getattr(rec, "queue_keys", None) or getattr(rec, "job_key", None)
    return routing.is_talking(keys)


def voice_lines(service) -> tuple:
    """(lines in progress as (arrived, who), when the last game line arrived) from the voice service; ((), None) when there is none or it can't be read."""
    if service is None:
        return (), None
    try:
        now_lines = list((getattr(service, "game_lines", None) or {}).values())
        out = []
        for arrived, words in now_lines:
            who = None
            try:
                who = service.speaker_of(words, arrived)
            except Exception:
                pass
            out.append((arrived, who))
        return tuple(out), getattr(service, "last_line_at", None)
    except Exception:
        return (), None


def setup(app: FastAPI, watch: QuietWatch, service_fn: Callable[[], object]) -> None:
    """GET /config/voice/quiet -> {"state", "who"}: the quiet line's state (the page polls it about once a second while the line is on screen)."""

    @app.get("/config/voice/quiet")
    async def voice_quiet():
        lines, last = voice_lines(service_fn())
        return watch.state(lines, last)
