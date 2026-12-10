"""What the game says it is doing, so background voice work gets out of the way (2026-12-07).

The optional second plugin (skyrim-activity/) posts the whole state to POST /local/skyrim/activity (local_channel.py): {"session", "seq", "typing", "mic", "combat"}, on connect,
on every change and again every few seconds while any of the three is on. No words, names or key presses. It is fed into `quiet_moment.QuietMoment` (the one pause mechanism):

  * typing and combat are holds that lapse EXPIRY_SECONDS after the last message, so a crashed game never leaves voice work paused;
  * mic on pauses nothing by itself (open mic stays on for hours). While it is on, and only then, the NEW lines at the end of SkyrimNet's log are read for the line it writes
    when it starts hearing speech (UTTERANCE_MARKS); each one is its own hold that clears by itself, and the real speech and chat requests take over when they arrive.

The log is read, never written; it is opened for each look and shared for reading, writing and deleting, so SkyrimNet can replace it at any time.
"""
import asyncio
import os
import re
import time
from typing import Callable, Optional

import skyrimnet_speakers

EXPIRY_SECONDS = 10.0          # a state not repeated for this long is forgotten (the plugin repeats it every 3 seconds while anything is on)
UTTERANCE_SECONDS = 15.0       # one "someone is talking" line holds this long unless a real request has taken over by then
READ_EVERY_S = 0.2
FIND_AGAIN_S = 5.0             # the log's place is looked up again this often
MAX_READ_BYTES = 256 * 1024    # more new text than this since the last look: only its last part is read
BACK_SECONDS = 3.0             # in a log that was replaced, a line written this long before the mic came on still counts; older ones never do
# SkyrimNet's own words (1.3.1) when it starts hearing speech: with open mic, and with push-to-talk while open mic is on (the second: read from its program, not yet seen in a log).
UTTERANCE_MARKS = ("Open Mic: Created new trace for utterance", "PTT with Open Mic: Created new trace")
SIGNALS = ("typing", "mic", "combat")
FIRST_LINE = "The Skyrim mod is telling MultiProxy when you type, use the mic or fight"
NO_MATCH_LINE = "Speech arrived with the mic on, but SkyrimNet's log never said someone started talking: background voice work only waits once the sound arrives."
_SESSION = re.compile(r"^[0-9a-f]{1,32}$")
_STAMP = re.compile(r"^\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)(?:\.(\d+))?\]")


def clean_state(body) -> Optional[dict]:
    """The plugin's message with only the fields we use, or None when it is not one."""
    if not isinstance(body, dict):
        return None
    session, seq = body.get("session"), body.get("seq")
    if not isinstance(session, str) or not _SESSION.match(session):
        return None
    if not isinstance(seq, int) or isinstance(seq, bool) or not 0 <= seq < 2 ** 53:
        return None
    if any(not isinstance(body.get(k), bool) for k in SIGNALS):
        return None
    return {"session": session, "seq": seq, **{k: body[k] for k in SIGNALS}}


def open_shared(path: str):
    """Open for reading while letting the writer go on writing, renaming and deleting (Python's own open() on Windows blocks deleting)."""
    if os.name != "nt":
        return open(path, "rb")
    import ctypes
    import msvcrt
    from ctypes import wintypes
    create = ctypes.WinDLL("kernel32", use_last_error=True).CreateFileW
    create.restype = wintypes.HANDLE
    create.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    handle = create(path, 0x80000000, 0x1 | 0x2 | 0x4, None, 3, 0x80, None)          # GENERIC_READ, share read/write/delete, OPEN_EXISTING
    if handle is None or handle == ctypes.c_void_p(-1).value:
        raise OSError(ctypes.get_last_error(), "couldn't open the log")
    return os.fdopen(msvcrt.open_osfhandle(handle, os.O_RDONLY), "rb")


class LogTail:
    """The new "someone started talking" lines in SkyrimNet's log, from the moment this is made. Old lines are never replayed."""

    def __init__(self, path_fn: Callable[[], Optional[str]] = skyrimnet_speakers.find_log, clock: Callable[[], float] = time.time):
        self.path_fn, self.clock = path_fn, clock
        self.since = clock()
        self.path: Optional[str] = None
        self._found_at = -1e9
        self._ident = None
        self._pos = 0
        self._rest = b""
        self._skip_first = False
        self._locate()
        try:
            st = os.stat(self.path) if self.path else None
        except OSError:
            st = None
        if st is not None:          # start at the end
            self._ident, self._pos = (st.st_dev, st.st_ino), st.st_size
            self._skip_first = False

    def _locate(self) -> None:
        now = self.clock()
        if now - self._found_at < FIND_AGAIN_S:
            return
        self._found_at = now
        try:
            got = self.path_fn()
        except Exception:
            got = None
        if got and got != self.path:
            self.path, self._ident, self._pos, self._rest = got, None, 0, b""

    def read(self) -> int:
        """How many new utterance lines there are since the last look. Never raises; a missing or busy file is looked at again next time."""
        try:
            self._locate()
            if not self.path:
                return 0
            with open_shared(self.path) as f:
                st = os.fstat(f.fileno())
                ident = (st.st_dev, st.st_ino)
                if ident != self._ident or st.st_size < self._pos:          # replaced or shrunk (a new game): from its start
                    self._ident, self._pos, self._rest, self._skip_first = ident, 0, b"", False
                if st.st_size - self._pos > MAX_READ_BYTES:
                    self._pos, self._rest, self._skip_first = st.st_size - MAX_READ_BYTES, b"", True
                f.seek(self._pos)
                data = f.read(MAX_READ_BYTES)
            self._pos += len(data)
            parts = (self._rest + data).split(b"\n")
            self._rest = parts.pop()[-4096:]          # (a line not finished yet)
            if self._skip_first and parts:
                parts.pop(0)
                self._skip_first = False
            return sum(1 for raw in parts if self._counts(raw))
        except Exception:
            return 0

    def _counts(self, raw: bytes) -> bool:
        if not any(mark.encode() in raw for mark in UTTERANCE_MARKS):
            return False
        m = _STAMP.match(raw.decode("utf-8", errors="replace"))
        at = skyrimnet_speakers._log_time(m.group(1), m.group(2)) if m else None
        return at is not None and at >= self.since - BACK_SECONDS


class GameActivity:
    """The latest state from the game. `quiet`: the QuietMoment it feeds. `note(kind, **fields)`: the timing notes in a test build, else nothing."""

    def __init__(self, quiet, log: Callable[[str], None] = lambda m: None, note: Callable = lambda kind, **f: None,
                 tail_fn: Callable[[], LogTail] = LogTail, clock: Callable[[], float] = time.monotonic):
        self.quiet, self.log, self.note, self.tail_fn, self.clock = quiet, log, note, tail_fn, clock
        self.session: Optional[str] = None
        self.seq = -1
        self.on = dict.fromkeys(SIGNALS, False)
        self.tail: Optional[LogTail] = None
        self._expires = 0.0
        self._utterances = 0
        self._matched = 0              # utterance lines seen since the mic came on
        self._said_first = False
        self._said_no_match = False
        self._why: Optional[str] = None
        self._task = None

    def apply(self, state: dict) -> bool:
        """One cleaned message (`clean_state`). False for one that arrived out of order."""
        if state["session"] != self.session:          # another run of the game: nothing the last one said still holds
            self.reset()
            self.session = state["session"]
        if state["seq"] <= self.seq:
            return False
        self.seq = state["seq"]
        if not self._said_first:
            self._said_first = True
            self.log(FIRST_LINE)
        if any(state[k] != self.on[k] for k in SIGNALS):
            self.note("signal", **{k: state[k] for k in SIGNALS})
        self.quiet.hold("typing", state["typing"], EXPIRY_SECONDS)
        self.quiet.hold("fight", state["combat"], EXPIRY_SECONDS, "combat")
        if state["mic"] and self.tail is None:
            self.tail, self._matched = self.tail_fn(), 0
        elif not state["mic"]:
            self.tail = None
        self.on = {k: state[k] for k in SIGNALS}
        self._expires = self.clock() + EXPIRY_SECONDS
        self._edge()
        self._start()
        return True

    def speech(self) -> None:
        """The player's speech reached MultiProxy. With the mic on and no line ever matched, say so once (SkyrimNet's wording or log level changed, or push-to-talk alone)."""
        if self.on["mic"] and not self._matched and not self._said_no_match:
            self._said_no_match = True
            self.log(NO_MATCH_LINE)

    def reset(self) -> None:
        """The game closed (or a new run of it): forget everything at once."""
        self.session, self.seq, self.tail = None, -1, None
        self.on = dict.fromkeys(SIGNALS, False)
        self.quiet.drop_game()
        self._edge()

    def tick(self, utterances: int = 0) -> bool:
        """One look. `utterances`: new lines the log reading found. True while there is still something to watch."""
        if any(self.on.values()) and self.clock() >= self._expires:
            lost = ", ".join(k for k in SIGNALS if self.on[k])
            self.log(f"The game stopped saying what it is doing (it last said: {lost}). Background voice work carries on.")
            self.note("lost", signals=lost)
            self.on = dict.fromkeys(SIGNALS, False)
            self.tail = None          # (the holds lapse by themselves)
        for _ in range(utterances):
            self._utterances += 1
            self._matched += 1
            self.quiet.hold(f"utterance-{self._utterances}", True, UTTERANCE_SECONDS)
            self.note("utterance")
        self._edge()
        return any(self.on.values()) or self._why is not None

    def _edge(self) -> None:
        why = self.quiet.game_reason()
        if why != self._why:
            self._why = why
            self.note("pause" if why else "resume", why=why)

    def _start(self) -> None:
        if self._task is None or self._task.done():
            try:
                self._task = asyncio.get_running_loop().create_task(self._run())
            except RuntimeError:
                pass          # (no loop: a test drives `tick` itself)

    async def _run(self) -> None:
        while True:
            tail = self.tail
            found = await asyncio.to_thread(tail.read) if tail is not None else 0
            if not self.tick(found if tail is self.tail else 0):
                return
            await asyncio.sleep(READ_EVERY_S)
