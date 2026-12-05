"""Opening the dashboard exactly once, and only when the page will load (2026-11-23).

After an upgrade two things used to open it: the installer's last-page step (before the server was answering: a blank "127.0.0.1" tab) and MultiProxy itself.
The rule now: MultiProxy opens it when "open the dashboard on start" is on, and only once its address answers. The installer's step opens it only when MultiProxy
will not, and it too waits for the address to answer first."""
import time
import urllib.request
import webbrowser
from typing import Callable, Optional

WAIT_SECONDS = 20.0
POLL_SECONDS = 0.5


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
                    sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic) -> bool:
    """Opens the dashboard once the address answers; never opens a page that will not load (False when it never answered)."""
    if not wait_until_answers(url, seconds, probe, sleep, clock):
        return False
    (opener or webbrowser.open)(url)
    return True
