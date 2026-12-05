"""A time limit for the slow parts of a dashboard answer (2026-11-20): a drive scan, a folder that is not there, a path that does not answer.

A page request that has to look at a disk used to do it on the event loop itself: one drive that did not answer held up the whole dashboard until it did (or for ever). Now the
looking is done on a worker thread and the answer waits only `limit` seconds for it: past that the page gets what it can have without it, plus a plain line saying what
could not be read. A worker still stuck on the dead drive cannot be killed, so only one look per name runs at a time: while it is stuck, the next ask gets the same plain
answer at once instead of starting another worker (a page that asks every few seconds could otherwise pile up hundreds of stuck threads).
"""
import asyncio
import threading
from typing import Any, Callable, Optional, Tuple

LIMIT_S = 5.0
_busy: set = set()                  # the names whose look is running right now (the worker takes its own name out when it ends, so it holds whatever loop is or is not running)
_lock = threading.Lock()


async def within(name: str, fn: Callable[[], Any], limit: Optional[float] = None) -> Tuple[bool, Any]:
    """(True, what fn returned) when it finished in time, else (False, None). An error inside fn is raised as it would have been on the loop."""
    with _lock:
        if name in _busy:
            return False, None                      # the last look is still stuck: do not start a second one
        _busy.add(name)

    def look():
        try:
            return fn()
        finally:
            with _lock:
                _busy.discard(name)
    fut = asyncio.ensure_future(asyncio.to_thread(look))
    try:
        return True, await asyncio.wait_for(asyncio.shield(fut), timeout=LIMIT_S if limit is None else limit)
    except asyncio.TimeoutError:
        fut.add_done_callback(lambda f: f.cancelled() or f.exception())       # (an error from the late finish is nobody's now)
        return False, None
