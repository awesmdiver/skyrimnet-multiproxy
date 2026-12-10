"""Breeze's hosted voice service ("Cloud voice", 2026-12-05): a small client, the saved key's check, and the one question the NPC voices card asks, `breeze_cloud_ready()`.

What this is for: designing an NPC's voice from a written description on Breeze's servers instead of on this PC. It is a provider you set up once in the Providers tab (the key) and check
(`verify`); until that check has passed, the card keeps its **Cloud voice** choice off. Speaking game lines through it is NOT here (the Voice tab, a later item).

Facts, all from Breeze's public docs (docs.breezeblue.ai, read 2026-12-05; the routes below are the exact ones in its OpenAPI pages):
  * base `https://api.breeze.blue`, key in the `xi-api-key` header (`brz_...`);
  * `GET /v1/api-keys/current` -> `{"api_key": {id, name, prefix, status: active|expiring, credit_limit, credit_used, credit_reserved, credit_remaining}}`; 401 for a key that is not right;
  * `GET /v1/entitlements` -> `{plan_code (free, starter, creator, pro), saved_voice_limit, max_concurrent_generations, commercial_use_allowed, ...}`;
  * `GET /v1/balance` -> `{balance, balance_millicredits, settlement_pending, topups}` (the docs' path is `/v1/balance`, not `/v1/account/balance`);
  * `POST /v1/voice-previews/design` `{voice_description 3..500, text 3..500, guidance_scale 1..10, preview_count 1..3}` -> `{previews: [{generated_voice_id, audio_base_64, media_type,
    duration_secs}], text, usage}`. A preview is temporary: **nothing here ever calls `/save`**, so no voice slot of the account is used;
  * errors: `{ok:false, code, detail, error}`; 402 `BILLING_INSUFFICIENT_CREDITS` (the account is out) or `API_KEY_CREDIT_LIMIT_EXCEEDED` (the key's own budget is used up); 429 `RATE_LIMITED`
    or `GENERATION_CONCURRENCY_EXCEEDED` (the plan's one-at-a-time limit; free plan: 1) with an optional `Retry-After` (0..3600 s: wait at least that long and add jitter) and 429/503
    `GENERATION_CAPACITY_EXCEEDED` (shared capacity: not retried by us).

Safety, all of it enforced here and pinned by tests/test_breeze_cloud.py: only `https://api.breeze.blue` is ever asked (a test copy may point it at `http://127.0.0.1:PORT`, nothing else);
a redirect is never followed; the key is only ever a header (never in a URL, a log line, an error's words or this module's repr).
"""
import asyncio
import base64
import binascii
import json
import random
import time
from dataclasses import dataclass
from typing import Optional
from urllib.parse import urlsplit

import aiohttp

from npc_voice_design import fit

BASE ="https://api.breeze.blue"
KEY_START = "brz_"
CONSOLE = "breezeblue.ai"                       # where a key is made (named in "didn't accept this key"): https://breezeblue.ai/app/developer/api-keys
CHECK_TIMEOUT = 15.0
DESIGN_TIMEOUT = 90.0
MAX_ANSWER = 24 * 1024 * 1024                    # a design preview is a few hundred kilobytes; this only stops a runaway answer
MAX_WAIT = 30.0                                  # a Retry-After longer than this is not waited for (the caller is told instead)
RETRIES = 2                                      # a plan's busy answer is retried this many times, honouring Retry-After plus jitter
DESCRIPTION_MAX = 500
TEXT_MAX = 500
_sleep = asyncio.sleep                           # (a test swaps this to see the waits without waiting)


class BreezeError(Exception):
    """Base of what this module raises. The words never carry the key."""


class BadKey(BreezeError):
    """401: Breeze does not accept this key (wrong, deleted, disabled)."""


class OutOfCredits(BreezeError):
    """402: the account is out of credits (`BILLING_INSUFFICIENT_CREDITS`) or the key's own budget is used up (`API_KEY_CREDIT_LIMIT_EXCEEDED`, `key_budget` True)."""

    def __init__(self, code: str = "BILLING_INSUFFICIENT_CREDITS"):
        super().__init__(code)
        self.code = code
        self.key_budget = code == "API_KEY_CREDIT_LIMIT_EXCEEDED"


class RateLimited(BreezeError):
    """429 (or a 503 for shared capacity). `retry_after` is Breeze's own hint in seconds (or None); `capacity` is True for shared capacity (not worth an automatic retry)."""

    def __init__(self, retry_after: Optional[float] = None, code: str = "RATE_LIMITED", capacity: bool = False):
        super().__init__(code)
        self.retry_after, self.code, self.capacity = retry_after, code, capacity


class Unreachable(BreezeError):
    """No usable answer: nothing answered, a redirect (refused), an unexpected status or an answer in an unexpected shape."""


@dataclass(frozen=True)
class KeyInfo:
    status: str                       # "active" or "expiring"
    credit_limit: Optional[float]     # the key's own budget (None: no cap)
    credit_remaining: Optional[float]


@dataclass(frozen=True)
class Entitlements:
    plan_code: str                    # free, starter, creator, pro (as Breeze says it)
    saved_voice_limit: Optional[int]
    max_concurrent_generations: Optional[int]
    commercial_use_allowed: Optional[bool]


@dataclass(frozen=True)
class Balance:
    balance: float
    settlement_pending: bool


@dataclass(frozen=True)
class DesignPreview:
    audio: bytes                      # the sound as Breeze made it (MP3 unless asked otherwise); turning it into a WAV is the caller's job
    media_type: str
    duration_secs: Optional[float]


def base_allowed(base: str) -> bool:
    """Only Breeze's own address, or this PC (a stand-in for tests). Anything else is refused before a key is attached to a request."""
    p = urlsplit(str(base or ""))
    if p.username or p.password or p.query or p.fragment or p.path not in ("", "/"):
        return False
    if p.scheme == "https":
        return p.hostname == "api.breeze.blue" and p.port in (None, 443)
    return p.scheme == "http" and p.hostname == "127.0.0.1"


def _num(v) -> Optional[float]:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _int(v) -> Optional[int]:
    return int(v) if isinstance(v, int) and not isinstance(v, bool) else None


def _retry_after(headers, body) -> Optional[float]:
    raw = headers.get("Retry-After")
    if raw is None and isinstance(body, dict) and isinstance(body.get("meta"), dict):
        raw = body["meta"].get("retry_after_seconds")
    try:
        n = float(raw)
    except (TypeError, ValueError):
        return None
    return n if 0 <= n <= 3600 else None


class BreezeCloud:
    """One key's calls. Every method raises one of the errors above and nothing else (a wrong shape is `Unreachable`)."""

    def __init__(self, key: str, base: Optional[str] = None):
        base = base or BASE
        if not base_allowed(base):
            raise ValueError("Breeze cloud only talks to api.breeze.blue")
        self._key = str(key or "").strip()
        self._base = str(base).rstrip("/")

    def __repr__(self) -> str:
        return f"BreezeCloud({self._base})"

    async def _call(self, method: str, path: str, *, body: Optional[dict] = None, query: Optional[dict] = None, timeout: float = CHECK_TIMEOUT):
        if not self._key or any(c in self._key for c in "\r\n\0 "):
            raise BadKey("no usable key")
        headers = {"xi-api-key": self._key, "Accept": "application/json"}
        status, answer_headers, raw = 0, {}, b""
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=timeout)) as session:
                async with session.request(method, self._base + path, json=body, params=query, headers=headers, allow_redirects=False) as r:
                    status, answer_headers = r.status, r.headers
                    buf = bytearray()
                    async for chunk in r.content.iter_chunked(65536):
                        buf += chunk
                        if len(buf) > MAX_ANSWER:
                            raise Unreachable("the answer was too big")
                    raw = bytes(buf)
        except BreezeError:
            raise
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
            raise Unreachable("nothing answered") from None
        if 300 <= status < 400:
            raise Unreachable("the service sent us somewhere else (not followed)")
        try:
            data = json.loads(raw.decode("utf-8")) if raw else None
        except (ValueError, UnicodeDecodeError):
            data = None
        if 200 <= status < 300:
            if not isinstance(data, dict):
                raise Unreachable("the answer was not what we expected")
            return data
        code = str(data.get("code") or "") if isinstance(data, dict) else ""
        if status == 401:
            raise BadKey("not accepted")
        if status == 402:
            raise OutOfCredits(code if code in ("BILLING_INSUFFICIENT_CREDITS", "API_KEY_CREDIT_LIMIT_EXCEEDED") else "BILLING_INSUFFICIENT_CREDITS")
        if status == 429 or (status == 503 and code == "GENERATION_CAPACITY_EXCEEDED"):
            raise RateLimited(_retry_after(answer_headers, data), code or "RATE_LIMITED", capacity=code == "GENERATION_CAPACITY_EXCEEDED")
        raise Unreachable(f"answered {status}")

    async def verify(self) -> KeyInfo:
        """`GET /v1/api-keys/current`: 200 means the key works. A key that is not active (or expiring) is a bad key; no credits are reserved by this call."""
        data = await self._call("GET", "/v1/api-keys/current")
        k = data.get("api_key")
        if not isinstance(k, dict):
            raise Unreachable("the answer was not what we expected")
        status = str(k.get("status") or "")
        if status not in ("active", "expiring"):
            raise BadKey("the key is not active")
        return KeyInfo(status, _num(k.get("credit_limit")), _num(k.get("credit_remaining")))

    async def entitlements(self) -> Entitlements:
        data = await self._call("GET", "/v1/entitlements")
        plan = data.get("plan_code")
        if not isinstance(plan, str) or not plan.strip():
            raise Unreachable("the answer was not what we expected")
        return Entitlements(plan.strip(), _int(data.get("saved_voice_limit")), _int(data.get("max_concurrent_generations")),
                            data["commercial_use_allowed"] if isinstance(data.get("commercial_use_allowed"), bool) else None)

    async def balance(self) -> Balance:
        data = await self._call("GET", "/v1/balance")
        b = _num(data.get("balance"))
        if b is None:
            raise Unreachable("the answer was not what we expected")
        return Balance(b, bool(data.get("settlement_pending")))

    async def design_preview(self, description: str, text: str, guidance_scale: float = 4, output_format: str = "mp3") -> DesignPreview:
        """One temporary voice preview from a written description: `POST /v1/voice-previews/design` with `preview_count` 1. Nothing is saved to the account (`/save` is never called).
        A busy answer (the plan's one-at-a-time limit) is waited out up to RETRIES times, honouring `Retry-After` plus jitter; shared capacity and long waits are raised to the caller."""
        description = fit(description, DESCRIPTION_MAX)
        text = " ".join(str(text or "").split())[:TEXT_MAX]
        if len(description) < 3 or len(text) < 3:
            raise ValueError("a voice needs a description and a sample sentence of at least 3 characters")
        body = {"voice_description": description, "text": text, "guidance_scale": min(10.0, max(1.0, float(guidance_scale))), "preview_count": 1}
        for attempt in range(RETRIES + 1):
            try:
                data = await self._call("POST", "/v1/voice-previews/design", body=body, query={"output_format": output_format}, timeout=DESIGN_TIMEOUT)
                break
            except RateLimited as e:
                wait = e.retry_after if e.retry_after is not None else 1.0
                if attempt >= RETRIES or e.capacity or wait > MAX_WAIT:
                    raise
                await _sleep(wait + random.uniform(0, 0.5))
        previews = data.get("previews")
        first = previews[0] if isinstance(previews, list) and previews and isinstance(previews[0], dict) else None
        if not first or not isinstance(first.get("audio_base_64"), str):
            raise Unreachable("the answer had no sound in it")
        try:
            audio = base64.b64decode(first["audio_base_64"], validate=True)
        except (binascii.Error, ValueError):
            raise Unreachable("the sound could not be read") from None
        if not audio:
            raise Unreachable("the answer had no sound in it")
        return DesignPreview(audio, str(first.get("media_type") or "audio/mpeg"), _num(first.get("duration_secs")))


# ---- the saved key and the last check: what the NPC voices card reads -----------------------------------------------------------------------------------------
WORDS = {          # placeholder copy: the design side runs these through a Gemini pass
    "off": "No key yet",
    "unchecked": "Not checked yet · Press Check key.",
    "works": "Works · {plan} plan",
    "works_noplan": "Works",
    "refused": "Key not accepted · Make a new one at " + CONSOLE + " and paste it here.",
    "unreachable": "Can't reach Breeze · Key saved, but MultiProxy couldn't reach Breeze.",
    "credits": "Out of credits · Try again when they come back.",
    "budget": "Key budget used up · Spending limit reached.",
}


class _State:
    key: Optional[str] = None
    base: str = BASE
    ok: bool = False
    plan: str = ""
    problem: str = ""                 # "", "refused", "unreachable", "credits", "budget"
    checked_at: float = 0.0


_state = _State()


def set_key(key: Optional[str], base: Optional[str] = None) -> None:
    """A new (or removed) key: the old check no longer counts. The next check (at start, or when the key is saved) decides again."""
    k, base = str(key or "").strip() or None, base or BASE
    if k == _state.key and base == _state.base:
        return
    _state.key, _state.base = k, base
    _state.ok, _state.plan, _state.problem, _state.checked_at = False, "", "", 0.0


def has_key() -> bool:
    return bool(_state.key)


async def check() -> dict:
    """Ask Breeze if the saved key works and which plan it is on (the two cheap, free calls), and remember the answer. Never raises."""
    key, base = _state.key, _state.base
    if not key:
        return status_view()
    ok, plan, problem = False, "", ""
    try:
        client = BreezeCloud(key, base)
        await client.verify()
        ok = True
        try:
            plan = (await client.entitlements()).plan_code
        except BreezeError:
            plan = ""             # the key works; the plan is simply not shown (never guessed)
    except BadKey:
        problem = "refused"
    except OutOfCredits as e:
        problem = "budget" if e.key_budget else "credits"
        ok = False
    except (BreezeError, ValueError):
        problem = "unreachable"
    if key == _state.key and base == _state.base:          # (the key was changed while we were asking: this answer is about the old one)
        _state.ok, _state.plan, _state.problem, _state.checked_at = ok, plan, problem, time.time()
    return status_view()


def mark_bad_key() -> None:
    """A design said the key is not accepted: the check no longer counts, so Cloud voice goes back to disabled (Providers shows why) until the key is checked again."""
    _state.ok, _state.problem, _state.checked_at = False, "refused", time.time()


def breeze_cloud_ready() -> bool:
    """A key is saved AND the last check passed (the check is done at start and again whenever the key changes)."""
    return bool(_state.key) and _state.ok


def status_view() -> dict:
    """{state, status} for the Providers card: green when it works, amber with the reason when it does not, grey with no key."""
    if not _state.key:
        return {"state": "off", "status": WORDS["off"]}
    if _state.ok:
        return {"state": "ok", "status": WORDS["works"].format(plan=_state.plan.capitalize()) if _state.plan else WORDS["works_noplan"]}
    if not _state.checked_at:
        return {"state": "warn", "status": WORDS["unchecked"]}
    return {"state": "warn", "status": WORDS.get(_state.problem) or WORDS["unreachable"]}


def designer() -> Optional[BreezeCloud]:
    """The client for the saved key, or None when no key is saved or the last check did not pass."""
    return BreezeCloud(_state.key, _state.base) if breeze_cloud_ready() else None
