"""SkyrimNet's voice blocklist (SkyrimNet 1.3.1 on), as the main device follows it.

SkyrimNet stops cloning a voice whose actor asked, and sends another voice instead. MultiProxy keeps the first clip SkyrimNet sent for a voice, so a clip kept before a block
would still be copied. Only the list's `revision` number is read (never written, and the packs beside it are never opened): when it is new to this install, everything made from
SkyrimNet's clips is set aside and each voice is learned again from what SkyrimNet sends now. MultiProxy does not decide which voices are blocked, so all of them are.

The clips themselves are moved by `voice_clips.ClipStore.apply_blocklist` (which the Courier uses too). Nothing here ever raises into a line.
"""
import asyncio
import json
import threading
import time
from pathlib import Path
from typing import Callable, Optional

LIST_FILE = ("voice_blocklist", "index.json")          # under SkyrimNet's own `SKSE\Plugins\SkyrimNet` folder
LOOK_EVERY = 5.0                                       # seconds: SkyrimNet can bring a new list at any game start
TELL_SECONDS = 15.0
RETRY_SECONDS = 60.0                                   # a device that couldn't be told (an older Courier) is asked again after this, not at every line


def read_revision(skyrimnet_dir: Optional[str]) -> str:
    """The list's revision, or "" when there is no list or it can't be read."""
    if not skyrimnet_dir:
        return ""
    try:
        with open(Path(skyrimnet_dir).joinpath(*LIST_FILE), "r", encoding="utf-8-sig") as f:
            rev = json.loads(f.read(4_000_000)).get("revision")
    except (OSError, ValueError, AttributeError, RecursionError):
        return ""
    return str(rev)[:64] if isinstance(rev, (int, str)) and not isinstance(rev, bool) else ""


class Watch:
    """`check()` is cheap and is called before a kept clip or SkyrimNet's registrations are used. It does nothing until `folder_fn` says where SkyrimNet is
    (multiproxy.py sets it)."""

    def __init__(self, clips_fn: Callable[[], object], log: Callable[[str], None] = lambda m: None, clock: Callable[[], float] = time.monotonic):
        self.clips_fn, self.log, self.clock = clips_fn, log, clock
        self.folder_fn: Optional[Callable[[], Optional[str]]] = None
        self.after: list = []          # (voices set aside) -> None: everything else that was made from those clips
        self._lock = threading.RLock()
        self._looking = False
        self._next = 0.0
        self._trouble = ""

    def check(self, now: bool = False) -> None:
        if self.folder_fn is None or (not now and self.clock() < self._next):
            return
        with self._lock:
            if self._looking:          # (what is being set aside is read through the same doors)
                return
            self._looking = True
            try:
                self._next = self.clock() + LOOK_EVERY
                self._apply()
                self._trouble = ""
            except Exception as e:          # never in the way of a line
                if self._trouble != e.__class__.__name__:
                    self._trouble = e.__class__.__name__
                    self.log(f"SkyrimNet's voice blocklist couldn't be followed ({self._trouble}); it is tried again.")
            finally:
                self._looking = False

    def _apply(self) -> None:
        try:
            folder = self.folder_fn()
        except Exception:
            folder = None
        voices = self.clips_fn().apply_blocklist(read_revision(folder))
        if voices is None:
            return
        self.log(f"SkyrimNet's voice blocklist changed (or this is the first look): {len(voices)} kept SkyrimNet voice clip(s) set aside, to be learned again.")
        for fn in list(self.after):
            try:
                fn(voices)
            except Exception as e:
                self.log(f"SkyrimNet's voice blocklist: something made from the old clips couldn't be set aside ({e.__class__.__name__}).")

    def current(self) -> Optional[str]:
        """The revision other devices are to be told ("" = the list couldn't be read), or None while there is nothing to tell."""
        self.check()
        if self.folder_fn is None:
            return None
        state = self.clips_fn().blocklist_state()
        return state["current"] if state else getattr(self.clips_fn(), "_revision", None)


class Devices:
    """Each Courier device is told the revision once per MultiProxy run (and again when it changes), before its next line; one that was off is told when it is back."""

    def __init__(self, remotes, current_fn: Callable[[], Optional[str]], log: Callable[[str], None] = lambda m: None, clock: Callable[[], float] = time.monotonic):
        self.remotes, self.current_fn, self.log, self.clock = remotes, current_fn, log, clock
        self.told: dict = {}
        self.after_tell: Callable[[str], None] = lambda pc: None
        self._failed: dict = {}          # pc -> (revision, ask again from)

    async def tell(self, pc: str) -> bool:
        """True when that device is up to date. Never raises."""
        current = self.current_fn()
        if current is None:
            return True
        key = str(pc).lower()
        if self.told.get(key) == current:
            return True
        failed = self._failed.get(key)
        if failed is not None and failed[0] == current and self.clock() < failed[1]:
            return False
        try:
            r = self.remotes._courier(pc)
            if r.client is None or r.online is False:
                return False
            await asyncio.wait_for(r.client.voice_post("clips/blocklist", {"revision": current}, timeout=TELL_SECONDS), TELL_SECONDS)
        except Exception as e:
            if failed is None or failed[0] != current:
                self.log(f"{pc} couldn't be told about SkyrimNet's voice blocklist ({getattr(e, 'message', None) or e.__class__.__name__}). "
                         "Update the Courier there; until then it may speak with an older clip.")
            self._failed[key] = (current, self.clock() + RETRY_SECONDS)
            return False
        self.told[key] = current
        self._failed.pop(key, None)
        self.after_tell(pc)
        return True
