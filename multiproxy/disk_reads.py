"""What the status pages read from the model and voice folders never holds the server.

Seen 2026-12-09: while a drive was busy loading 26 and 31 GB models, reading a 5 KB `index.json` on it took over 10 seconds, on the event loop, and every request waited.

A method marked `@remembered` behaves exactly as before, EXCEPT inside a status read (`@for_status` or `with status():`): there it is read on a worker thread, and the caller
waits at most WAIT_S for it, then gets what was read last time while the worker finishes. A read that was slow is not waited for again until it is quick again. Anything that
acts (install, uninstall, start) is outside a status read and always reads the disk itself. Only the very first read of something is waited for in full: the answer has to be true.
"""
import copy
import functools
import threading
import time
import weakref
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

WAIT_S = 0.25
_pool = ThreadPoolExecutor(max_workers=16, thread_name_prefix="disk-read")
_here = threading.local()
_lock = threading.Lock()
_reads: "weakref.WeakKeyDictionary" = weakref.WeakKeyDictionary()          # owner -> {(method, args): _Read}
_path_locks: dict = {}


class _Read:
    value = None
    have = False
    slow = False
    running = None


def path_lock(path) -> threading.RLock:
    """One lock per file that is written while a worker may be reading it (Windows cannot replace a file that is open)."""
    with _lock:
        return _path_locks.setdefault(str(path), threading.RLock())


@contextmanager
def status():
    """Reads inside this block are for showing. No `await` inside it."""
    _here.depth = getattr(_here, "depth", 0) + 1
    try:
        yield
    finally:
        _here.depth -= 1


def for_status(fn):
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        with status():
            return fn(*args, **kwargs)
    return wrapper


def remembered(method):
    @functools.wraps(method)
    def wrapper(self, *args):
        if not getattr(_here, "depth", 0):
            return method(self, *args)
        return copy.deepcopy(_get(self, (method.__name__, args), functools.partial(method, self, *args)))
    return wrapper


def _work(r: _Read, read):
    began = time.monotonic()
    try:
        r.value = read()
        r.have = True
        return r.value
    finally:
        r.slow = time.monotonic() - began > WAIT_S


def _get(owner, key, read):
    with _lock:
        r = _reads.setdefault(owner, {}).setdefault(key, _Read())
        new = r.running is None or r.running.done()
        if new:
            r.running = _pool.submit(_work, r, read)
        running = r.running
    if not r.have:
        return running.result()
    if not new or r.slow:
        return r.value
    try:
        return running.result(timeout=WAIT_S)
    except TimeoutError:
        return r.value
