"""What the dashboard tells the log about its own loading (2026-11-20).

A player on a slow PC watched the Voice, Decision and Help pages sit on "Looking at your devices..." and the log said nothing, because a page that is waiting writes nothing
by itself. The page (slow_page_ui.py) now sends three small facts, and this turns each into one plain English line:

- `slow`    a tab's data took 3 s or more to arrive
- `left`    the person left a tab while its data was still on the way (and had been for 1 s or more)
- `gaveup`  a page's own refresh was dropped after 45 s without an answer and asked again

Only the tab's name (one of a fixed list) and the seconds are accepted: nothing the person typed, no address, no key, no file name can reach the log through here.
"""
import re
from typing import Optional

import slow_page_ui

NAMES = {name for _prefix, name in slow_page_ui.PARTS} | set(slow_page_ui.TABS.values())


def line(data) -> Optional[str]:
    """The log line for what the page sent, or None when it is not one of the three facts (a wrong event, an unknown tab, a number that is not a number)."""
    if not isinstance(data, dict):
        return None
    event, part = data.get("event"), data.get("part")
    if event not in ("slow", "left", "gaveup") or not isinstance(part, str) or part not in NAMES:
        return None
    try:
        seconds = float(data.get("seconds"))
    except (TypeError, ValueError):
        return None
    if not 0 <= seconds < 100000:
        return None
    if event == "slow":
        return f"The {part}'s data took {seconds:.1f} s to arrive"
    if event == "left":
        return f"Left the {part} after {seconds:.1f} s while its data was still loading"
    return f"Gave up waiting for the {part}'s data after {seconds:.0f} s and asked again"


# ---------------------------------------------------------------------------------- the page's own errors (page_errors_ui.py)
_URL = re.compile(r"[a-zA-Z][a-zA-Z0-9+.-]*://\S+")
_PATH = re.compile(r"(?:[A-Za-z]:[\\/]|\\\\|/(?:home|Users|mnt|media|var|tmp|etc|opt|root|srv)/)[^\s\"')]*")
_TOKEN = re.compile(r"[A-Za-z0-9_+=/.-]{24,}")
MESSAGE_MAX = 200
ERRORS_MAX = 20


def clean_message(text) -> str:
    """The page's error text with anything that could be the person's own taken out: addresses (and their queries), folder paths, long key-like runs. Cut at 200 characters."""
    t = str(text if text is not None else "")
    t = _URL.sub("<address>", t)
    t = _PATH.sub("<path>", t)
    t = _TOKEN.sub("<long text>", t)
    t = " ".join(t.split())
    return t[:MESSAGE_MAX]


def script_name(script) -> str:
    """Our own script's file name, no folders and no query; a page that is not a file (the dashboard itself) is just `page`."""
    name = str(script or "").split("?")[0].split("#")[0].rstrip("/").rsplit("/", 1)[-1]
    return name if re.fullmatch(r"[\w.-]{1,60}", name) and "." in name else "page"


def browser_of(ua) -> str:
    """`Microsoft Edge 131 on Windows` from the browser's own identification: the name, the major version and the system, nothing else."""
    u = str(ua or "")
    for key, name in (("Edg/", "Microsoft Edge"), ("OPR/", "Opera"), ("Firefox/", "Firefox"), ("Chrome/", "Chrome"), ("CriOS/", "Chrome"), ("Version/", "Safari")):
        m = re.search(re.escape(key) + r"(\d{1,3})", u)
        if m:
            browser = f"{name} {m.group(1)}"
            break
    else:
        browser = "an unknown browser"
    system = next((n for k, n in (("Windows", "Windows"), ("Android", "Android"), ("iPhone", "iOS"), ("iPad", "iOS"), ("Macintosh", "Mac"), ("Mac OS X", "Mac"), ("Linux", "Linux"), ("X11", "Linux")) if k in u), "an unknown system")
    return f"{browser} on {system}"


class PageErrors:
    """What the server keeps of the page's reports for this start: the browser once, each different error once, 20 lines at most."""

    def __init__(self):
        self.seen = set()
        self.written = 0
        self.browser_said = False

    def lines(self, data) -> list:
        if not isinstance(data, dict):
            return []
        out = []
        ua = data.get("ua")
        if isinstance(ua, str) and ua and not self.browser_said:
            self.browser_said = True
            out.append(f"The dashboard is open in {browser_of(ua)}")
        kind = data.get("kind")
        if kind not in ("error", "draw"):
            return out
        tab = slow_page_ui.TABS.get(str(data.get("tab") or "").lower())
        message = clean_message(data.get("message")) or "no message"
        try:
            n = int(data.get("line") or 0)
        except (TypeError, ValueError):
            n = 0
        n = n if 0 < n < 10_000_000 else 0
        script = script_name(data.get("script")) if (data.get("script") or n) else ""
        key = (kind, tab, message, script, n)
        if key in self.seen or self.written >= ERRORS_MAX:
            return out
        self.seen.add(key)
        self.written += 1
        if kind == "error":
            where = f" ({script}:{n})" if n else (f" ({script})" if script else "")
            out.append(f"The dashboard page hit an error on {'the ' + tab if tab else 'an unknown tab'}: {message}{where}")
        else:
            out.append(f"{'The ' + tab if tab else 'The page'} could not draw: {message}")
        return out
