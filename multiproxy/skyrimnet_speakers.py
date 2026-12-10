"""Who is talking: the speaker of a voice line, from SkyrimNet's own log (2026-12-04, director: "I really wish we could figure out who is talking").

SkyrimNet does not send the speaker's name with a voice line, but just before it asks for the voice its log names it, with the exact words:
    [2026-12-04 01:09:40.729] [56248] [debug] [TtsEnginePool.cpp:295] TtsEnginePool::Generate for Gisli: I won't pretend otherwise, Velariel. (narrator: false)
`SpeakerLog.who(words, arrived)` reads only the NEW lines at the end of that log (it keeps its place; the first look reads only the last part of the file), keeps the recent
"Generate for" lines in memory for a short while, and gives back the name whose words are the same as the line's (after the same cleanup on both sides: sound tags, stars and
punctuation dropped, case ignored) and whose time is within a few seconds of the line's arrival. A narrator line is "Narrator". No match (SkyrimNet's debug logging off, an
older SkyrimNet, Quick Test) is None: never a guess. The words are compared in memory only and never saved; only the name is.

The log is found the way SkyrimNet writes it: `<Documents>\\My Games\\<Skyrim folder>\\SKSE\\SkyrimNet.log`, Documents being Windows' own Documents folder (which may be moved,
e.g. into OneDrive). A log that is replaced or rotated (SkyrimNet starts a new one at game start) is noticed by its identity or by being shorter than the place kept, and read
from its start. Read only: nothing is ever written there.

The Skyrim mod's word comes first (2026-12-04, director: "remove the log dependency"). Our SKSE plugin listens to SkyrimNet's public `dialogue` / `player_thoughts` /
`direct_narration` / `dialogue_player_*` events and posts each one to `/local/skyrim/spoke` (local_channel.py), which calls `heard(speaker, words, narration)`. Those go into
the same kind of short-lived memory (cleaned words and the name, at most MOD_KEEP_SECONDS, never saved), and `who` looks there first; the log stays the backup (an older
mod, or no mod). `names_note` says nothing while the mod is naming lines.
"""
import os
import re
import time
from collections import deque
from typing import Callable, Iterable, Optional

LOG_NAME = "SkyrimNet.log"
GAME_FOLDERS = ("Skyrim Special Edition", "Skyrim Special Edition GOG", "Skyrim VR")
NARRATOR = "Narrator"
FIRST_LOOK_BYTES = 256 * 1024          # the first look at a log already there reads only its last part (never the whole file: it grows to tens of MB)
MAX_READ_BYTES = 4 * 1024 * 1024       # more new text than this since the last look: only its last part is read (the older lines are too old to match anyway)
BEFORE_SECONDS = 30.0                  # a "Generate for" line counts for a voice line that arrived up to this long after it ...
AFTER_SECONDS = 5.0                    # ... or this long before it (clocks and log writes are not exact)
KEEP_SECONDS = 120.0                   # lines older than this (by the log's own time) are forgotten
KEEP_LINES = 500
MIN_PART = 12                          # a line's words found inside a longer logged line count only when at least this long (never a match on "Yes.")
FIND_AGAIN_SECONDS = 60.0              # the log's place is looked up again this often (a game started after MultiProxy writes it first then)
RECENT_LINES = 3                       # why names are missing (`names_note`) is judged on the last few game lines asked about ...
MOD_KEEP_SECONDS = 120.0               # a line the Skyrim mod announced counts for a voice line up to this long before or after it, then is forgotten
MOD_KEEP_LINES = 500
NOTE_MIN_LINES = 2                   # ... and only once at least this many came in (one line can arrive before SkyrimNet's log is written out)

# Why the Who column is empty (`names_note`; the page draws the words, speeds_kinds_ui.py):
NOTE_NO_LOG = "no_log"                 # SkyrimNet's log can't be found
NOTE_LOGGING_OFF = "logging_off"      # voice lines came in, but SkyrimNet's log has no "Generate for" line in that time: its Log Level is above debug

_GENERATE = re.compile(r"^\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)(?:\.(\d+))?\].*?TtsEnginePool::Generate for (.+?): (.*) \(narrator: (true|false)\)\s*$")


_ACTED = re.compile(r"\*([^*]+)\*")    # the parts of a line between stars: actions, which SkyrimNet's Narrator speaks


def _within(key: str, part: str) -> bool:
    """These cleaned words are this part, or inside it (a long enough piece only, like the matching itself)."""
    return bool(part) and (key == part or (len(key) >= MIN_PART and key in part))


def clean_words(text: str) -> str:
    """The words as both sides are compared: sound and control tags (`[laughs]`, `<break>`), stars and punctuation dropped, case and spacing ignored."""
    t = re.sub(r"\[[^\]]*\]|<[^>]*>", " ", str(text or ""))
    return " ".join(re.sub(r"[\W_]+", " ", t.lower()).split())


def _documents() -> list:
    """Windows' own Documents folder (wherever the player moved it), then the usual places."""
    out = []
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            class GUID(ctypes.Structure):
                _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]
            fid = GUID(0xFDD39AD0, 0x238F, 0x46AF, (ctypes.c_ubyte * 8)(0xAD, 0xB4, 0x6C, 0x85, 0x48, 0x03, 0x69, 0xC7))          # FOLDERID_Documents
            p = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(fid), 0, None, ctypes.byref(p)) == 0:
                out.append(p.value)
                ctypes.windll.ole32.CoTaskMemFree(p)
        except Exception:
            pass
    home = os.path.expanduser("~")
    out += [os.path.join(home, "Documents"), os.path.join(home, "OneDrive", "Documents")]
    return list(dict.fromkeys(x for x in out if x))


def find_log(documents: Optional[Iterable[str]] = None) -> Optional[str]:
    """SkyrimNet's log: the most recently written one of the places it can be, or None."""
    best, best_t = None, -1.0
    for doc in (documents if documents is not None else _documents()):
        for game in GAME_FOLDERS:
            p = os.path.join(doc, "My Games", game, "SKSE", LOG_NAME)
            try:
                t = os.path.getmtime(p)
            except OSError:
                continue
            if t > best_t:
                best, best_t = p, t
    return best


def _log_time(stamp: str, frac: Optional[str]) -> Optional[float]:
    try:
        return time.mktime(time.strptime(stamp, "%Y-%m-%d %H:%M:%S")) + (float("0." + frac) if frac else 0.0)
    except (ValueError, OverflowError):
        return None


class SpeakerLog:
    def __init__(self, path_fn: Callable[[], Optional[str]] = find_log, clock: Callable[[], float] = time.time):
        self.path_fn, self.clock = path_fn, clock
        self.path: Optional[str] = None
        self._found_at = -FIND_AGAIN_SECONDS
        self._ident = None                  # (device, file id) of the file the place belongs to
        self._pos = 0
        self._rest = b""                    # a line not finished yet at the end of the last read
        self.lines: deque = deque(maxlen=KEEP_LINES)          # (log time, cleaned words, name): in memory only, for a couple of minutes
        self.asked: deque = deque(maxlen=RECENT_LINES)         # when the last game lines asked for a name arrived (for `names_note`)
        self.last_generate: Optional[float] = None             # the log time of the newest "Generate for" line read, matched or not
        self.mod_lines: deque = deque(maxlen=MOD_KEEP_LINES)   # (when it came, cleaned words, name) from the Skyrim mod: in memory only, for a couple of minutes
        self.last_mod: Optional[float] = None                  # when the Skyrim mod last said who is talking

    # ---- the Skyrim mod's word ----
    def heard(self, speaker: str, words: str, narration: bool = False, at: Optional[float] = None) -> bool:
        """The Skyrim mod says `speaker` just said `words` (SkyrimNet's own event). Kept in memory for MOD_KEEP_SECONDS; False when there is nothing to keep."""
        name = NARRATOR if narration else str(speaker or "").strip()
        key = clean_words(words)
        if not name or not key:
            return False
        now = self.clock() if at is None else at
        self.last_mod = now
        acted = () if narration else tuple(k for k in (clean_words(m) for m in _ACTED.findall(str(words or ""))) if k)
        spoken = clean_words(_ACTED.sub(" ", str(words or ""))) if acted else key
        self.mod_lines.append((now, key, name, spoken, acted))
        while self.mod_lines and self.mod_lines[0][0] < now - MOD_KEEP_SECONDS:
            self.mod_lines.popleft()
        return True

    def _from_mod(self, key: str, arrived: float) -> Optional[str]:
        """The name for these words. A part of a character's line between stars (`*Nelina rolls her shoulder*`) is spoken by SkyrimNet's Narrator, with the Narrator's
        voice, as its own voice line: that line is the Narrator's, not the character's (2026-12-04, test36: the Narrator's voice was being recorded as Nelina's and
        Velariel's, so Ready voices showed it for them)."""
        best, best_gap = None, None
        for at, said, name, spoken, acted in self.mod_lines:
            if abs(arrived - at) > MOD_KEEP_SECONDS:
                continue
            if said != key and not (len(key) >= MIN_PART and key in said) and not (len(said) >= MIN_PART and said in key):
                continue
            if acted and not _within(key, spoken) and any(_within(key, a) for a in acted):
                name = NARRATOR
            gap = abs(arrived - at)
            if best_gap is None or gap < best_gap:
                best, best_gap = name, gap
        return best

    # ---- reading the new lines ----
    def _locate(self) -> Optional[str]:
        now = self.clock()
        if self.path is None or now - self._found_at >= FIND_AGAIN_SECONDS:
            self._found_at = now
            try:
                got = self.path_fn()
            except Exception:
                got = None
            if got != self.path:
                self.path, self._ident, self._pos, self._rest = got, None, 0, b""
        return self.path

    def poll(self) -> None:
        """Read whatever SkyrimNet added to its log since the last look."""
        path = self._locate()
        if not path:
            return
        try:
            st = os.stat(path)
        except OSError:
            return
        ident = (st.st_dev, st.st_ino)
        if self._ident is None:                                        # the first look at this file: only its last part
            self._pos, self._rest = max(0, st.st_size - FIRST_LOOK_BYTES), b""
            skip_first = self._pos > 0
        elif ident != self._ident or st.st_size < self._pos:          # replaced or rotated (a new game started a new log): from its start
            self._pos, self._rest, skip_first = 0, b"", False
        else:
            skip_first = False
        self._ident = ident
        if st.st_size - self._pos > MAX_READ_BYTES:
            self._pos, self._rest, skip_first = st.st_size - MAX_READ_BYTES, b"", True
        if st.st_size == self._pos:
            return
        try:
            with open(path, "rb") as f:
                f.seek(self._pos)
                data = f.read(st.st_size - self._pos)
        except OSError:
            return
        self._pos += len(data)
        data = self._rest + data
        parts = data.split(b"\n")
        self._rest = parts.pop()
        if skip_first and parts:
            parts.pop(0)                                               # (a line cut in half by where the read began)
        for raw in parts:
            if b"TtsEnginePool::Generate for" in raw:
                self._take(raw.decode("utf-8", errors="replace"))
        self._forget()

    def _take(self, line: str) -> None:
        m = _GENERATE.match(line.rstrip("\r"))
        if not m:
            return
        at = _log_time(m.group(1), m.group(2))
        if at is None:
            return
        self.last_generate = at if self.last_generate is None else max(self.last_generate, at)
        name = NARRATOR if m.group(5) == "true" else m.group(3).strip()
        words = clean_words(m.group(4))
        if name and words:
            self.lines.append((at, words, name))

    def _forget(self) -> None:
        if not self.lines:
            return
        newest = max(x[0] for x in self.lines)
        while self.lines and self.lines[0][0] < newest - KEEP_SECONDS:
            self.lines.popleft()

    # ---- the answer ----
    def who(self, words: str, arrived: float) -> Optional[str]:
        """The name the Skyrim mod gave for these words around `arrived` (first), else the one SkyrimNet logged; "Narrator" for a narrator line; None when nothing matches."""
        key = clean_words(words)
        if not key:
            return None
        self.asked.append(arrived)
        named = self._from_mod(key, arrived)
        if named:
            return named
        try:
            self.poll()
        except Exception:
            return None
        best, best_gap = None, None
        for at, said, name in self.lines:
            if not (arrived - BEFORE_SECONDS <= at <= arrived + AFTER_SECONDS):
                continue
            if said != key and not (len(key) >= MIN_PART and key in said):
                continue
            gap = abs(arrived - at)
            if best_gap is None or gap < best_gap:
                best, best_gap = name, gap
        return best

    def recent_names(self, limit: int = 30) -> list:
        """The names heard most recently (the mod's first, then the log's), newest first, each once whatever its case. In memory only: for the Voice tab's name suggestions."""
        out, seen = [], set()
        for row in list(reversed(self.mod_lines)) + list(reversed(self.lines)):
            name = row[2]
            if name and name.casefold() not in seen:
                seen.add(name.casefold())
                out.append(name)
                if len(out) >= limit:
                    break
        return out

    def names_note(self) -> str:
        """Why the names are missing, when MultiProxy can tell: NOTE_NO_LOG (SkyrimNet's log can't be found), NOTE_LOGGING_OFF (game lines came in but the log has no
        "Generate for" line at all since a little before the oldest of the last few: SkyrimNet's Log Level is above debug), or "" (names are coming in, too few lines yet,
        or only a few lines without a match among named ones, or the Skyrim mod has been saying who is talking around those lines)."""
        if len(self.asked) < NOTE_MIN_LINES:
            return ""
        if self.last_mod is not None and self.last_mod >= min(self.asked) - MOD_KEEP_SECONDS:
            return ""                                                  # the Skyrim mod is naming lines: the log doesn't matter
        try:
            self.poll()
        except Exception:
            pass
        if not self.path:
            return NOTE_NO_LOG
        since = min(self.asked) - BEFORE_SECONDS
        if self.last_generate is None or self.last_generate < since:
            return NOTE_LOGGING_OFF
        return ""
