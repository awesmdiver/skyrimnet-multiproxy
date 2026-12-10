"""Why a request failed, in plain words, from what the request history keeps (2026-11-22; rewritten 2026-11-29 so a row says what is really known).

One mapping, shared by every place that names a failure: `describe(row)` turns a saved row (the category, the HTTP status when it really was the service's, the service's own short
message, a local engine's note, and the small `fail` facts in `facts_json`) into one short plain reason, with the code. `clean_message(...)` makes the service's own words safe to
keep: one line, at most 300 characters, no keys, tokens, authorization text, or web-address query parts. Nothing else of a request is ever kept (no prompt, no reply, no headers):
see TECHNICAL.md.

Two rules. A cause is never guessed: when nothing says why, the words are "No reason was given". A caller that stopped waiting is never called the service's failure or error.
"""
import json
import re
from typing import Optional

MAX_MESSAGE = 300

# ---- the saved categories (speed_history.fail_reason) for a caller that left before an answer ----
GAVE_UP = "gave up"            # the caller (SkyrimNet) stopped waiting
TEST_LEFT = "test left"        # the same for the dashboard's Quick Test, kept apart so a line that only counts never says SkyrimNet for it
LEFT = (GAVE_UP, TEST_LEFT)
SKYRIMNET, QUICK_TEST = "skyrimnet", "quick-test"
CALLERS = {SKYRIMNET: "SkyrimNet", QUICK_TEST: "Quick Test"}

# ---- what MultiProxy itself knows about a failure (facts_json {"fail": {"why": ...}}); a row with one of these has no status of the service's own ----
LINE_FULL, OUR_LIMIT, NO_CONNECT, DROPPED, NO_ANSWER, NO_KEY, OURS, STREAM_ERROR = "line-full", "our-limit", "connect", "dropped", "no-answer", "no-key", "ours", "stream-error"
PARTWAY = "partway"            # (a fact of its own, beside any of those: the reply had started)

NO_REASON = "No reason was given"
_WHY_WORDS = {
    LINE_FULL: "Request queue full · MultiProxy's line for this service stayed full.",          # (Gemini, 2026-12-04: "Lead-in · details", or a lead-in alone)
    OUR_LIMIT: "Stopped waiting for reply · MultiProxy stopped waiting for an answer.",
    NO_CONNECT: "Could not connect",
    DROPPED: "Connection dropped",
    NO_ANSWER: "No answer in time",
    NO_KEY: "Key needed · No key is saved for this service.",
    OURS: "Something went wrong · Something went wrong in MultiProxy.",
    STREAM_ERROR: "Server error · The service sent an error.",
}
SHOWS_WAIT = (OUR_LIMIT, NO_ANSWER)          # the reasons that say how long was waited
PARTWAY_WORDS = "Reply cut off · Stopped partway through the reply."
EMPTY_WORDS = "Empty reply · It answered with nothing."
THOUGHT_WORDS = "Only thought, no reply · It only thought and wrote nothing."
BLOCKED_WORDS = "Blocked by content filter · Answered with nothing—blocked by the service's content filter."
BROKEN_WORDS = "Broken reply"
SERVER_WORDS = "Server error · The service had a server error."
CHECK_FOUND = "A later check found this model "          # (Gemini's details; shown under Details, so no lead-in)          # ... + a local engine's note, on a row whose caller had already left

# Command-line services: MultiProxy makes up the status of their errors, so no code is shown for them.
CLI_SERVICES = ("Codex", "Antigravity", "Grok")

_BEARER = re.compile(r"(?i)\b(bearer|basic)\s+\S+")
# a name that announces a secret: after ":" or "=" whatever follows is hidden; after only a space, only what looks like one (it has a digit, or is long), so "API key not valid" stays readable
_LABELLED = re.compile(r"(?i)\b(api[_ -]?key|x-api-key|authorization|token|secret|password)\b(\s*[:=]\s*(?=[^\s,;\"'])|\s+(?=[^\s,;\"']{20,}|(?=[^\s,;\"']*\d)[^\s,;\"']{6,}))[^\s,;\"']+")
_PREFIXED = re.compile(r"\b(sk|pk|rk|AIza|ghp|gho|xox[a-z]|nvapi|gsk|glm|or)[-_][A-Za-z0-9_\-]{8,}|\bAIza[A-Za-z0-9_\-]{20,}")
_LONG = re.compile(r"\b[A-Za-z0-9_\-]{32,}\b")
_QUERY = re.compile(r"(https?://[^\s?#]+)\?[^\s]*")

_CREDITS = re.compile(r"credits?\b.{0,30}(deplet|exhaust|run out|ran out|insufficient|low)|insufficient.{0,12}(quota|balance|funds|credit)|prepayment|out of credit|payment required", re.S)
# Does the service's answer CLEARLY say the account has no credits left (the Overview's "Out of credits", 2026-12-07)? Stricter than the reason words above: never on "quota" alone
# (OpenAI, Gemini and Qwen use "You exceeded your current quota" for limits too), nor on a spending limit, a plan's usage window or a missing subscription.
_NO_CREDITS = re.compile(r"credit balance is (too low|exhausted)|(no|insufficient) (available [\w ]{0,20})?credits?\b(?! card)|no credits remaining|(out of|run out of|ran out of) (usage )?credits"
                         r"|insufficient balance|insufficient_balance|balance (is |has been )?(too low|empty|exhausted|depleted)|credits? (are |is |have been )?(depleted|exhausted)|billing_wallet_depleted", re.I)
_NOT_CREDITS = re.compile(r"subscription to access|need a subscription to|subscription_required|spending limit|monthly quota|no quota|daily free allocation|session limit|weekly limit", re.I)
_402_IS_NOT_CREDITS = ("Claude", "Copilot", "Continuum")          # their 402 is a payment problem, a plan's allowance or a missing plan

_SIGNED_OUT = re.compile(r"signed out|sign(ed)? in again|not signed in|log(ged)? out|token (has )?(been )?revoked|login (expired|required)|session (expired|has expired)")
_KEY = re.compile(r"invalid.{0,20}(key|credential)|incorrect.{0,12}key|(api )?key.{0,30}(missing|invalid|not valid|wrong|incorrect|expired)|unauthori[sz]ed|authentication|no api key")
_REFUSED = re.compile(r"content[ _-]?(policy|filter)|safety|blocked|moderation|prohibited")
_TIMEOUT = re.compile(r"time[ds]? ?out|(answer|reply|respond)\w* in time|deadline")
_NO_REACH = re.compile(r"connect(ion)? (error|refused|reset|failed)|could not (reach|connect)|couldn't (reach|connect)|unreachable|name or service not known|getaddrinfo|network is|no route to host")
_NO_KEY = re.compile(r"^no .{1,40} key found")
_OUR_EMPTY = ("It answered with nothing.", "It spent the whole time thinking and wrote nothing.")          # MultiProxy's own sentences on older rows (engine_trouble.py)
_RETURNED = re.compile(r" returned (\d{3})$")          # a decision request's saved category: "TypeSafe returned 429"
_OUR_SENTENCES = (("something went wrong in multiproxy", "Something went wrong · Something went wrong in MultiProxy."),
                  ("a reply type multiproxy doesn't understand", "Unexpected reply format · Sent a kind of reply MultiProxy doesn't understand."))
_BLOCKED = re.compile(r"content[ _-]?filter|safety|blocked|prohibited|recitation|blocklist|spii")


def clean_message(text, secrets=()) -> Optional[str]:
    """The service's own error words, safe to keep: one line, at most 300 characters, anything that looks like a key or token replaced (and every one of `secrets`, the saved keys,
    whatever it looks like). None when nothing is left."""
    if text is None:
        return None
    if isinstance(text, dict):
        text = text.get("message") or text.get("error") or ""
        if isinstance(text, dict):
            text = text.get("message") or ""
    s = " ".join(str(text).split())
    for secret in secrets:
        if secret and len(secret) >= 8:
            s = s.replace(secret, "[removed]")
    s = _QUERY.sub(r"\1", s)
    s = _BEARER.sub(r"\1 [removed]", s)
    s = _LABELLED.sub(lambda m: m.group(1) + m.group(2) + "[removed]", s)
    s = _PREFIXED.sub("[removed]", s)
    s = _LONG.sub("[removed]", s)
    if len(s) > MAX_MESSAGE:
        s = s[:MAX_MESSAGE - 1].rstrip() + "…"
    return s or None


def fail_facts_of(row: dict) -> dict:
    """The `fail` part of a row's facts_json ({} for a row without it: every older row)."""
    try:
        got = json.loads(row.get("facts_json") or "{}").get("fail")
    except (ValueError, TypeError, AttributeError):
        return {}
    return got if isinstance(got, dict) else {}


def details_of(words: str) -> str:
    """The words after a lead-in ("Lead-in · details"), without the full stop; a lead-in alone is returned as it is."""
    return words.split(" · ", 1)[-1].rstrip(".")


def _coded(words: str, code: Optional[int]) -> str:
    """The reason with the service's own code as a chip: "Service error · <reason> (`429`)" (Gemini), or inside a reason that has its own lead-in."""
    if not code:
        return words
    if " · " in words:
        return f"{words.rstrip('.')} (`{code}`)."
    return f"Service error · {words} (`{code}`)."


def status_words(status: Optional[int], message: str = "") -> Optional[str]:
    """The plain words for the service's own HTTP status and error text, without the code; None when neither says why."""
    text = (message or "").lower()
    if status == 402 or (text and _CREDITS.search(text)):
        return "Out of credits"
    if text and _SIGNED_OUT.search(text):
        return "Signed out"
    if status == 401 or (text and _KEY.search(text) and status in (None, 400, 403)):
        return "Didn't accept the key"
    if status == 403:
        return "Didn't allow the request"
    if status == 404:
        return "Model not found" if "model" in text else "Not found"
    if status == 429:
        return "Too many requests"
    if status in (408, 504):
        return "No reply in time · It took too long to answer."
    if status == 413:
        return "Request too large · The request was too big."
    if status in (400, 422, 451) and text and _REFUSED.search(text):
        return "Refused the content"
    if status in (400, 422):
        return "Didn't accept the request"
    if status in (503, 529):
        return "Busy or overloaded"
    if status is not None and status >= 500:
        return SERVER_WORDS
    if status is None and text:
        if _NO_REACH.search(text):
            return "Could not connect"
        if _REFUSED.search(text):
            return "Refused the content"
        if _TIMEOUT.search(text):
            return "No answer in time"
    return None


def out_of_credits(row) -> bool:
    """Does this failed row's own answer clearly say the account has no credits? `row` holds speed_history's columns by name."""
    row = dict(row)
    if fail_facts_of(row).get("why") not in (None, STREAM_ERROR):          # a failure MultiProxy itself knows about, not the service's answer
        return False
    message = clean_message(row.get("fail_message")) or ""
    if _NOT_CREDITS.search(message):
        return False
    if _NO_CREDITS.search(message):
        return True
    return row.get("fail_status") == 402 and row.get("provider") not in CLI_SERVICES + _402_IS_NOT_CREDITS


_OLD_CATEGORY = {"busy": "Too busy", "timeout": "No answer in time", "auth": "It refused the login", "server": SERVER_WORDS, "empty": EMPTY_WORDS,
                 "broken reply": BROKEN_WORDS}


def _caller(row: dict, left: dict) -> Optional[str]:
    """Who stopped waiting. A newer row says; an older one is known to be SkyrimNet's only when it has a task (Quick Test never has one)."""
    if row.get("fail_reason") == TEST_LEFT:
        return QUICK_TEST
    return left.get("caller") or (SKYRIMNET if row.get("job") else None)


def left_words(caller: Optional[str], during: bool = False) -> str:
    who = CALLERS.get(caller or "")
    if not who:
        return "Stopped waiting mid-reply · Stopped waiting during the reply." if during else "Stopped waiting early · Stopped waiting before an answer."
    return f"Stopped waiting mid-reply · {who} stopped waiting during the reply." if during else f"Stopped waiting early · {who} stopped waiting before the first word."


def describe(row: dict) -> dict:
    """{"reason": the plain reason (the same words for every failure of its kind, so rows can be grouped), "after": seconds waited when the reason says it, else None,
    "said": what the service itself said (cleaned) or None, "left": True when the caller stopped waiting, "caller"}. `row` holds speed_history's columns by name."""
    out = _describe(row)
    if fail_facts_of(row).get(PARTWAY) and not out["left"]:
        other = details_of(out["reason"])
        out["reason"] = PARTWAY_WORDS if out["reason"] == NO_REASON else f"{PARTWAY_WORDS.rstrip('.')}: {other[:1].lower()}{other[1:]}."
    return out


def _describe(row: dict) -> dict:
    cause = row.get("fail_reason")
    facts = fail_facts_of(row)
    note = row.get("fail_note")
    message = clean_message(row.get("fail_message"))
    waited = (row.get("elapsed") or 0.0) + (row.get("queue_wait") or 0.0)
    out = {"reason": NO_REASON, "after": None, "said": None, "left": False, "caller": None}
    if cause in LEFT:
        left = facts.get("left") if isinstance(facts.get("left"), dict) else {}
        caller = _caller(row, left)
        out.update(reason=left_words(caller, bool(left.get("words"))), left=True, caller=caller, after=left.get("after") or waited or None,
                   said=CHECK_FOUND + note if note else None)
        return out
    why = facts.get("why")
    status = row.get("fail_status")
    returned = _RETURNED.search(cause or "") if status is None else None
    if returned:
        status = int(returned.group(1))
    code = None if row.get("provider") in CLI_SERVICES or why else status
    if why in _WHY_WORDS:
        out.update(reason=_WHY_WORDS[why], said=message if why in (NO_CONNECT, DROPPED, STREAM_ERROR) else None)
        if why in SHOWS_WAIT:
            out["after"] = row.get("elapsed") or None
        return out
    text = (message or "").lower()
    ours = next((words for part, words in _OUR_SENTENCES if part in text), None)
    if ours:
        out["reason"] = ours
    elif note:                                                          # a local engine's own plain clause (engine_trouble.py), an empty reply included
        theirs = None if message in _OUR_EMPTY else message
        if note == "answered with nothing":
            out.update(reason=BLOCKED_WORDS if _BLOCKED.search((theirs or "").lower()) else EMPTY_WORDS, said=theirs)
        elif note.startswith("wrote nothing"):
            out.update(reason=THOUGHT_WORDS, said=theirs)
        elif note.startswith("took too long"):
            out.update(reason=_WHY_WORDS[OUR_LIMIT], after=row.get("elapsed") or None)
        else:
            out["reason"] = note[:1].upper() + note[1:]
    elif cause == "empty":
        out["reason"] = EMPTY_WORDS
    elif cause == "broken reply":
        out["reason"] = BROKEN_WORDS
    elif text.startswith(("couldn't reach", "could not reach")):
        out.update(reason=_WHY_WORDS[NO_CONNECT], said=message)
    elif _NO_KEY.search(text.split(": ")[-1]):
        out["reason"] = _WHY_WORDS[NO_KEY]
    else:
        words = status_words(status, message or "")
        if words is None and cause == "busy" and status is None and not message:
            words = _OLD_CATEGORY["busy"]
        words = words or (_OLD_CATEGORY.get(cause or "") if status is None else None) or NO_REASON
        shown = None if message == "Timed out" else message
        out.update(reason=_coded(words, code), said=shown, after=(row.get("elapsed") or None) if cause == "timeout" else None)
    return out


def seconds(value: float) -> str:
    return f"{value:.0f} s" if value >= 10 else f"{value:.1f} s"


def with_wait(reason: str, waits) -> str:
    """The reason with what was really waited: "(after 4.1 s)", or "(after 3.1 to 4.1 s)" for several rows shown as one."""
    got = sorted(w for w in waits if w)
    if not got:
        return reason
    low, high = seconds(got[0]), seconds(got[-1])
    after = f"(after {high})" if low == high else f"(after {low[:-2]} to {high})"
    return f"{reason[:-1]} {after}." if reason.endswith(".") else f"{reason} {after}"


def full_words(row: dict) -> str:
    """One line: the reason and, where the reason says it, how long was waited."""
    d = describe(row)
    return with_wait(d["reason"], [d["after"]])


# ---- "What stepped in" --------------------------------------------------------------------------------------------------------------------------------------

STEP_ANSWERED = "{who} answered instead"
STEP_NONE = "Failed for good · Nothing stepped in—it failed for good."          # (Gemini, 2026-12-04)
STEP_NEXT_FAILED = "Backup also failed · Tried another model next, and it didn't answer either."
STEP_NEXT_LEFT = "Stopped waiting on backup · Tried another model next; {who} stopped waiting for it."
STEP_SENT_ON = "Broken reply sent on · Nothing stepped in—the broken reply went through as is."


def left_step(caller: Optional[str], others_tried: bool) -> str:
    """What the column says for a caller that left: no backup is tried after that."""
    start = "Nothing more was tried" if others_tried else "No backup tried"
    who = CALLERS.get(caller or "")
    if not who:
        return f"{start} · Nothing was waiting for a reply anymore."
    return f"{start} · {who} had already stopped waiting." + (" It may try again itself." if caller == SKYRIMNET else "")


def skipped_words(why: str) -> str:
    """The reason for a model MultiProxy's own route passed over without saving a row for it (routing.run_route's words)."""
    w = (why or "").lower()
    if w == "too slow":
        return "Too slow to start · Took too long to start, so MultiProxy moved on."
    if w == "busy":
        return "Too busy"
    if w == "empty reply":
        return EMPTY_WORDS
    if w == "failed (timed out)":
        return "No answer in time"
    m = re.fullmatch(r"failed \((\d{3})\)", w)
    return (status_words(int(m.group(1))) or NO_REASON) if m else NO_REASON
