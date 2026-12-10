"""Opening the dashboard exactly once, and only when the page will load (2026-11-23).

After an upgrade two things used to open it: the installer's last-page step (before the server was answering: a blank "127.0.0.1" tab) and MultiProxy itself.
The rule now: MultiProxy opens it when "open the dashboard on start" is on, and only once its address answers. The installer's step opens it only when MultiProxy
will not, and it too waits for the address to answer first.

A restart with the dashboard still open (2026-12-05): the open page reconnects by itself, so MultiProxy's own opening on start first gives any open page a moment to
check in (every page asks /alive every 3 seconds, and at once while its "MultiProxy isn't running" box shows: steps_ui mpBeat). One that does means no second window.
The tray's Open dashboard and the installer's step are not changed: they open a window when asked."""
import time
import urllib.request
import webbrowser
from typing import Callable, Optional

WAIT_SECONDS = 20.0
POLL_SECONDS = 0.5
CHECK_IN_SECONDS = 4.0          # how long an already-open page has to check in once the address answers
OPENED = "opened the dashboard"
ALREADY_OPEN = "a dashboard page was already open; not opening another"

_page_seen_at: Optional[float] = None          # (time.monotonic) when a dashboard page last asked /alive

# An update (2026-12-06, "An update opens a second dashboard window again"): the memory above dies with the program, and a tab in the background (or a hidden one, whose
# timer the browser slows to about once a minute) does not check in within CHECK_IN_SECONDS. So the last time a page was seen is also kept in a small file in the settings
# folder, which the next program and the installer's step both read: a page seen lately means a tab is open, and it gets longer to reconnect before anything opens.
MEMORY_FILE_NAME = "last-dashboard-page.txt"
RECENT_SECONDS = 300.0          # a page seen this long ago (wall clock) counts as "a dashboard tab is open"
HIDDEN_CHECK_IN_SECONDS = 70.0  # the longest a program waits for such a tab (a hidden tab's timer fires about once a minute)
SAVE_EVERY_SECONDS = 10.0
memory_file: Optional[str] = None          # set by MultiProxy at start: the full path of the file above
_saved_at = 0.0


def page_seen(clock: Callable[[], float] = time.monotonic, wall: Callable[[], float] = time.time) -> None:
    """A dashboard page checked in (multiproxy's /alive)."""
    global _page_seen_at, _saved_at
    _page_seen_at = clock()
    if memory_file and wall() - _saved_at >= SAVE_EVERY_SECONDS:
        _saved_at = wall()
        try:
            with open(memory_file, "w", encoding="utf-8") as f:
                f.write(repr(_saved_at))
        except OSError:
            pass


def page_open_recently(path: Optional[str], within: float = RECENT_SECONDS, wall: Callable[[], float] = time.time) -> bool:
    """True when the file at `path` says a dashboard page checked in within the last `within` seconds (by an earlier program or this one). Never raises."""
    if not path:
        return False
    try:
        with open(path, "r", encoding="utf-8") as f:
            then = float(f.read().strip())
    except (OSError, ValueError):
        return False
    return 0 <= wall() - then <= within


def page_checked_in_since(t: float) -> bool:
    return _page_seen_at is not None and _page_seen_at >= t


def choose_opener(open_on_start: bool, started_by_setup: bool) -> str:
    """Who opens the dashboard: "program" (MultiProxy itself, when "open on start" is on, whether or not Setup started it), "setup" (the installer's own step, for a
    program that will not open it: only worth offering when Setup started the program), or "nobody"."""
    if open_on_start:
        return "program"
    return "setup" if started_by_setup else "nobody"


def answers(url: str, timeout: float = 1.5) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout):       # (any HTTP answer, even an error page, means the server is listening)
            return True
    except urllib.error.HTTPError:
        return True
    except Exception:
        return False


def wait_until_answers(url: str, seconds: float = WAIT_SECONDS, probe: Optional[Callable[[str], bool]] = None, sleep: Callable[[float], None] = time.sleep,
                       clock: Callable[[], float] = time.monotonic) -> bool:
    """Polls the address for up to `seconds`; True as soon as it answers."""
    probe = probe or answers
    end = clock() + seconds
    while True:
        if probe(url):
            return True
        if clock() >= end:
            return False
        sleep(POLL_SECONDS)


def open_when_ready(url: str, seconds: float = WAIT_SECONDS, probe: Optional[Callable[[str], bool]] = None, opener: Optional[Callable[[str], object]] = None,
                    sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic, check_in: float = 0.0,
                    log: Optional[Callable[[str], object]] = None, recent_file: Optional[str] = None, skip_if_recent: bool = False,
                    wall: Callable[[], float] = time.time) -> bool:
    """Opens the dashboard once the address answers; never opens a page that will not load (False when it never answered). With `check_in` (MultiProxy's own
    opening on start), it first waits up to that long for an already-open page to check in (page_seen), and opens nothing if one does (False).
    `recent_file` (the page-seen file): when it says a tab was open lately, the program waits up to HIDDEN_CHECK_IN_SECONDS for it, and the installer's step
    (`skip_if_recent`) opens nothing, since that tab reloads itself onto the new version."""
    recent = page_open_recently(recent_file, wall=wall)
    if recent and skip_if_recent:
        if log:
            log(ALREADY_OPEN)
        return False
    if not wait_until_answers(url, seconds, probe, sleep, clock):
        return False
    if recent and check_in > 0:
        check_in = max(check_in, HIDDEN_CHECK_IN_SECONDS)
    if check_in > 0:
        since = clock()
        while clock() - since < check_in:
            if page_checked_in_since(since):
                if log:
                    log(ALREADY_OPEN)
                return False
            sleep(POLL_SECONDS)
        if page_checked_in_since(since):
            if log:
                log(ALREADY_OPEN)
            return False
    (opener or webbrowser.open)(url)
    if log:
        log(OPENED)
    return True
