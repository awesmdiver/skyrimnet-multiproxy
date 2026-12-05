"""The voice clips list, kept between refreshes of the Voice tab and the Quick Test tab (the main device, and since Courier 35 the Courier too: voice_courier.clips_listing).

Why: making the list reads every clip and its words file (voice_clips.ClipStore.listing), and its cost grows much faster than the number of clips: on a device with
a few hundred SkyrimNet voices it took 8 to 11 s per refresh (5.0.0-test28, voice on another device), and both tabs, and Quick Test before every spoken line, waited
for it. The list barely changes between two refreshes, so:

- Another device (`RemoteClips`): the last list is answered at once, and a fresh one is asked for in the background when it is older than FRESH_SECONDS. A clip
  added, removed or given words from here forgets that device's list (the next refresh waits for the new one); a clip the device kept by itself during play shows on
  the refresh after the background one lands. Two refreshes at the same time share one question. A failed background question forgets the list, so the next refresh
  asks again and shows the device's own error.
- This device (`local_rows`): the list is made again only when a file in the clips folders changed (name, time or size), the voice changed, or LOCAL_MAX_AGE passed.
"""
from __future__ import annotations

import asyncio
import os
import time
from typing import Awaitable, Callable, Optional

FRESH_SECONDS = 3.0          # a list this young is answered without asking again (the two tabs and a spoken line ask at nearly the same moment)
LOCAL_MAX_AGE = 60.0         # this device's list is made again at least this often (a clip whose words failed is retried after a while, which no file shows)


class RemoteClips:
    """The clips list of each other device, answered from memory and brought up to date in the background."""

    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self._clock = clock
        self._rows: dict = {}          # key -> (rows, when it arrived)
        self._asking: dict = {}        # key -> (generation, task) for the question in progress
        self._gen: dict = {}           # key -> generation; forget() raises it, so an answer asked for before a change is never kept

    async def get(self, key, fetch: Callable[[], Awaitable[list]]) -> list:
        have = self._rows.get(key)
        if have is not None:
            if self._clock() - have[1] >= FRESH_SECONDS:
                self._ask(key, fetch)          # (in the background: this refresh gets the list it already has)
            return have[0]
        return await asyncio.shield(self._ask(key, fetch))

    def forget(self, pc: Optional[str] = None) -> None:
        """A clip changed on that device (or on every device, `None`): the next refresh waits for a fresh list."""
        for key in [k for k in set(self._rows) | set(self._asking) | set(self._gen) if pc is None or _pc_of(k) == str(pc).lower()]:
            self._rows.pop(key, None)
            self._asking.pop(key, None)
            self._gen[key] = self._gen.get(key, 0) + 1

    def _ask(self, key, fetch) -> asyncio.Task:
        gen = self._gen.get(key, 0)
        now = self._asking.get(key)
        if now is not None and now[0] == gen and not now[1].done():
            return now[1]

        async def run():
            try:
                rows = await fetch()
            except BaseException:
                if self._gen.get(key, 0) == gen:
                    self._rows.pop(key, None)          # (the next refresh asks again and shows the device's own error)
                raise
            finally:
                if self._asking.get(key, (None, None))[1] is task:
                    self._asking.pop(key, None)
            if self._gen.get(key, 0) == gen:
                self._rows[key] = (rows, self._clock())
            return rows

        task = asyncio.ensure_future(run())
        task.add_done_callback(_quiet)
        self._asking[key] = (gen, task)
        return task


def _pc_of(key) -> str:
    return str(key[0] if isinstance(key, tuple) else key).lower()


def _quiet(task: asyncio.Task) -> None:
    if not task.cancelled():
        task.exception()          # (a background question that failed is not an error of its own: the next refresh asks again)


# ---- this device ------------------------------------------------------------------------------------------------------------------------------------------------------
_LOCAL: dict = {}          # id(clip store), with_transcribe -> (signature, rows, when made)


def _folder_sig(folder) -> tuple:
    try:
        with os.scandir(folder) as it:
            return tuple(sorted((e.name, e.stat().st_mtime_ns, e.stat().st_size) for e in it if e.is_file()))
    except OSError:
        return ()


def local_rows(engine, with_transcribe: bool = True, clock: Callable[[], float] = time.monotonic) -> list:
    """This device's clips list (`engine.clips_rows()`, or `engine.clips.listing()` without the canTranscribe field), made again only when something it reads changed."""
    clips = engine.clips
    can = engine.can_transcribe() if with_transcribe else None
    sig = (str(clips.folder), _folder_sig(clips.folder), _folder_sig(clips.kept_folder), getattr(engine, "model_key", None), can, len(getattr(clips, "_failed", ()) or ()))
    key = (id(clips), with_transcribe)
    have = _LOCAL.get(key)
    if have is not None and have[0] == sig and clock() - have[2] < LOCAL_MAX_AGE:
        return have[1]
    rows = clips.listing()
    if with_transcribe:
        rows = [{**r, "canTranscribe": can} for r in rows]
    _LOCAL[key] = (sig, rows, clock())
    return rows


def forget_local() -> None:
    _LOCAL.clear()
