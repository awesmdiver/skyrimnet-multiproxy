"""Whether this install belongs to a beta tester (2026-12-06; design: the board project's design/mockup-tester-recognition.html).

Kept in the one settings file (config.json, key `tester`; director, 2026-12-07: a small file of its own is too easy to delete or mishandle): a random install id (not
secret), whether "Become a beta tester" was ever clicked, and the last known status and first name. This module never opens that file: multiproxy.py hands in how it is
read and saved. A `tester.json` from an earlier build is moved in once by one_settings.move, which leaves the file where it is. Only after that click does MultiProxy read the tester page's public data.json (https only, 5 s, no cookies, nothing sent but the
request itself), at most once every 10 minutes. A failure, or an id that is not on the list, keeps the last known state. The file is written by strangers: the first name
is only ever shown as escaped text, capped and stripped of control characters.
Settings > Beta testing can opt out (`out` in the block): no header link and no request; the id and the last status are kept.
The same read also gives the newest test build (`latestBuild`, `downloadUrl`), kept in memory only, for an approved tester's new-version notice.
"""
import asyncio
import json
import re
import secrets
import string
import time
import unicodedata
from urllib.parse import urlsplit, urlunsplit

import aiohttp

import https_only

CONFIG_KEY = "tester"
OLD_FILE_NAME = "tester.json"
# Set by multiproxy.py; None keeps everything in memory (tests).
load_settings = None                # () -> the settings, or None when the file is there but can't be read
save_settings = None                # (block) -> True once the settings file holds it
old_file = None                     # an earlier build's tester.json, set only while the move hasn't taken it: it is used, and nothing is saved over it
CHECK_EVERY_SECONDS = 600
WAKE_SECONDS = 30                   # how often the loop looks whether a check is due (so the first one follows the click soon)
TIMEOUT_SECONDS = 5
MAX_BYTES = 2_000_000
NAME_MAX = 40
STATUSES = ("pending", "approved")
_ID = re.compile(r"[A-Za-z0-9]{8,12}\Z")
# What is taken from the public file for the new-version notice: a test build's number, and a page of our own releases (no "..", "%" or "\" that could lead elsewhere).
_BUILD = re.compile(r"[0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4}-test[0-9]{1,4}")
_BUILD_PAGE = re.compile(r"https://github\.com/awesmdiver/skyrimnet-multiproxy/releases/(?!.*\.\.)[A-Za-z0-9._/-]{1,100}")

_build = None                       # (number, download page) of the newest test build, from the last list read
_state = None
_unsaved = False                    # a save failed: what is in memory is newer than the file
_last_check = None


def clean_name(value) -> str:
    """A first name from the public file: text only, no control or invisible characters, at most 40."""
    if not isinstance(value, str):
        return ""
    return "".join(c for c in value[:400] if not unicodedata.category(c).startswith("C")).strip()[:NAME_MAX].strip()


def _new_id() -> str:
    return "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(10))


def tidy(saved):
    """A saved block with only sensible values, or None when it has no usable id."""
    ident = saved.get("id") if isinstance(saved, dict) else None
    if not (isinstance(ident, str) and _ID.match(ident)):
        return None
    status = saved.get("status")
    block = {"id": ident, "asked": saved.get("asked") is True, "status": status if status in STATUSES else "", "name": clean_name(saved.get("name"))}
    if saved.get("out") is True:
        block["out"] = True
    return block


def _read_old():
    if not old_file:
        return None
    try:
        with open(old_file, encoding="utf-8") as f:
            return tidy(json.load(f))
    except (OSError, ValueError):
        return None


def _save() -> None:
    global _unsaved
    if save_settings is None or old_file:
        return
    _unsaved = not save_settings(dict(_state))


def state() -> dict:
    """{"id", "asked", "status": ""|"pending"|"approved", "name"}, plus "out": True when opted out; the id is made and saved the first time."""
    global _state
    if _unsaved:
        _save()
        return _state
    settings = load_settings() if load_settings else None
    block = tidy(settings.get(CONFIG_KEY)) if settings else None
    if block:
        _state = block
        return _state
    _state = _read_old() or _state or {"id": _new_id(), "asked": False, "status": "", "name": ""}
    _save()
    return _state


def forget() -> None:
    """Tests: drop what is in memory."""
    global _state, _unsaved, _last_check, _build
    _state = _last_check = _build = None
    _unsaved = False


def mark_asked() -> None:
    s = state()
    if not s["asked"]:
        s["asked"] = True
        _save()


def set_taking_part(on: bool) -> None:
    """The Beta testing switch. Only `out` changes, so switching back on finds everything as it was."""
    s = state()
    if bool(on) == (not s.get("out")):
        return
    if on:
        del s["out"]
    else:
        s["out"] = True
    _save()


def data_url(page: str) -> str:
    """data.json beside the tester page, or "" when the page has no https address."""
    p = urlsplit((page or "").strip())
    if p.scheme.lower() != "https" or not p.netloc:
        return ""
    return urlunsplit((p.scheme, p.netloc, p.path.rstrip("/") + "/data.json", "", ""))


def find(data, ident: str):
    """This install's entry in data.json's `testers`, as (status, name), or None."""
    testers = data.get("testers") if isinstance(data, dict) else None
    for e in testers if isinstance(testers, list) else []:
        if isinstance(e, dict) and isinstance(e.get("id"), str) and isinstance(e.get("status"), str) and e["id"] == ident and e["status"] in STATUSES:
            return e["status"], clean_name(e.get("name"))
    return None


def find_build(data):
    """data.json's newest test build as (number, download page), or None unless both look right."""
    number, page = (data.get("latestBuild"), data.get("downloadUrl")) if isinstance(data, dict) else (None, None)
    if isinstance(number, str) and isinstance(page, str) and _BUILD.fullmatch(number) and _BUILD_PAGE.fullmatch(page):
        return number, page
    return None


def newest_build():
    """(number, download page) for an approved tester who has not opted out, else None. Whether it is newer than this copy is the caller's question."""
    if _build is None:
        return None
    s = state()
    return _build if s["status"] == "approved" and not s.get("out") else None


async def fetch(url: str):
    timeout = aiohttp.ClientTimeout(total=TIMEOUT_SECONDS)
    async with aiohttp.ClientSession(timeout=timeout, cookie_jar=aiohttp.DummyCookieJar()) as session:
        async with https_only.get(session, url) as resp:
            if resp.status != 200:
                return None
            body = bytearray()
            async for chunk in resp.content.iter_chunked(65536):
                body += chunk
                if len(body) > MAX_BYTES:
                    return None
            return json.loads(bytes(body).decode("utf-8-sig"))


async def check_if_due(page: str, get=None, now=None) -> bool:
    """One look at the list when the click has happened and 10 minutes have passed (or none yet this run). True when a request was made."""
    global _last_check, _build
    s = state()
    url = data_url(page)
    now = time.monotonic() if now is None else now
    if s.get("out") or not s["asked"] or not url or (_last_check is not None and now - _last_check < CHECK_EVERY_SECONDS):
        return False
    _last_check = now
    try:
        data = await (get or fetch)(url)
        found = find(data, s["id"])
    except Exception:
        return True                 # silent: the last known state stays
    if isinstance(data, dict):
        _build = find_build(data)
    s = state()                     # as it is now, after the wait
    if found and not s.get("out") and (s["status"], s["name"]) != found:
        s["status"], s["name"] = found
        _save()
    return True


async def check_now(page: str, get=None) -> bool:
    """Settings' Check now: an approved tester who has not opted out gets a fresh read at once. Nobody else causes a request."""
    global _last_check
    s = state()
    if s.get("out") or s["status"] != "approved":
        return False
    _last_check = None
    return await check_if_due(page, get=get)


async def loop(page) -> None:
    """The background task: `page` is a function giving the tester page's address."""
    while True:
        try:
            await check_if_due(page())
        except Exception:
            pass
        await asyncio.sleep(WAKE_SECONDS)
