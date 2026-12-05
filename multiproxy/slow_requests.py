"""Says in the log when a dashboard page request takes too long or never answers (2026-11-20).

Why: a player's dashboard stuck on "loading" until MultiProxy was restarted, and the log had no line about it. A request that never finishes writes nothing by itself, and
when the cause is a slow disk or drive the whole server waits, so a timer on the event loop could not report it either. So this keeps a small list of the dashboard requests
that are running right now, and a plain thread (it keeps running when the loop is stuck) looks at it once a second:

- a dashboard request still running after `LIMIT_S` seconds: one line, `Dashboard request /config/local-models is still running after 10 s`;
- when it finally ends: one line, `Dashboard request /config/local-models took 14.2 s`;
- the whole server not answering for `LIMIT_S` seconds (nothing running is to blame): one line with where the server was stuck, taken from the loop's own thread.

Only the route is written: no query, no body, no keys. Streams and the proxy's own traffic are not dashboard requests and are skipped (`counts`).
"""
import asyncio
import sys
import threading
import time
from typing import Callable, Optional

import loop_lag

LIMIT_S = 10.0
_PREFIXES = ("/config/", "/stats/", "/quicktest/", "/help/", "/routing/", "/live/")
_SKIP = ("/live/stream",)                                  # a feed that stays open on purpose


def counts(method: str, path: str) -> bool:
    """Is this one of the page's own data requests (a GET the dashboard makes while it draws)? The proxy's chat and voice traffic and open feeds are not."""
    if method != "GET":
        return False
    if path == "/":
        return True
    return path.startswith(_PREFIXES) and not path.startswith(_SKIP)


class SlowRequestWatch:
    def __init__(self, log: Callable[[str], None], limit_s: float = LIMIT_S, tick_s: float = 1.0, clock: Callable[[], float] = time.monotonic):
        self.log, self.limit, self.tick, self.clock = log, limit_s, tick_s, clock
        self._lock = threading.Lock()
        self._running: dict = {}                           # id -> [route, started, reported]
        self._next = 0
        self._beat = clock()
        self._beat_asked = False
        self._stall_reported = False
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._loop_thread_id: Optional[int] = None
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        """Called from inside the running loop (the first dashboard request does it): remembers the loop and starts the looking thread."""
        if self._thread is not None:
            return
        self._loop = asyncio.get_running_loop()
        self._loop_thread_id = threading.get_ident()
        self._beat = self.clock()
        self._thread = threading.Thread(target=self._watch, name="slow-dashboard-requests", daemon=True)
        self._thread.start()

    def begin(self, route: str) -> int:
        with self._lock:
            self._next += 1
            self._running[self._next] = [route, self.clock(), False]
            return self._next

    def end(self, rid: int) -> None:
        with self._lock:
            item = self._running.pop(rid, None)
        if item and self.clock() - item[1] >= self.limit:
            self._say(f"Dashboard request {item[0]} took {self.clock() - item[1]:.1f} s")

    def check(self) -> None:
        """One look (the thread does this every tick; the tests call it directly)."""
        now = self.clock()
        late = []
        with self._lock:
            for item in self._running.values():
                if not item[2] and now - item[1] >= self.limit:
                    item[2] = True
                    late.append(item[0])
        for route in late:
            self._say(f"Dashboard request {route} is still running after {self.limit:g} s")
        # the server itself: ask the loop to answer; no answer for a whole limit means it is stuck (and the thread can see where)
        if self._loop is not None:
            if self._beat_asked and now - self._beat >= self.limit and not self._stall_reported:
                self._stall_reported = True
                frame = sys._current_frames().get(self._loop_thread_id)
                where = loop_lag._where(frame) if frame is not None else "(unknown)"
                self._say(f"The dashboard has not answered for {now - self._beat:.0f} s; the server is busy in: {where}")
            if not self._beat_asked:
                self._beat_asked = True
                try:
                    self._loop.call_soon_threadsafe(self._answered)
                except RuntimeError:                         # the loop is closed: nothing to watch
                    self._stop.set()

    def _answered(self) -> None:
        self._beat = self.clock()
        self._beat_asked = False
        self._stall_reported = False

    def _watch(self) -> None:
        while not self._stop.wait(self.tick):
            try:
                self.check()
            except Exception:
                pass

    def _say(self, line: str) -> None:
        try:
            self.log(line)
        except Exception:
            pass

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)


class SlowRequestLog:
    """A plain ASGI middleware (like the error-log one: it does not wrap the request in anything that could hide a client hang-up)."""

    def __init__(self, app, watch: SlowRequestWatch):
        self.app = app
        self.watch = watch

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not counts(scope.get("method", ""), scope.get("path", "")):
            await self.app(scope, receive, send)
            return
        self.watch.start()
        rid = self.watch.begin(scope["path"])
        try:
            await self.app(scope, receive, send)
        finally:
            self.watch.end(rid)
