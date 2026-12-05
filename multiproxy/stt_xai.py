"""Speech-to-text through xAI (4.0, 2026-10-24): SkyrimNet's voice clips turned into text by `grok-voice-transcribe-2.0`. Off by default.

SkyrimNet's External Whisper posts an OpenAI-style `multipart/form-data` request (`file`, `model`, `language`, `prompt`; no key). When the player has turned the setting on, the
clip is passed on to `POST https://api.x.ai/v1/stt` and SkyrimNet is answered `{"text": ...}`. The player's voice leaves the PC, which is why the setting is off until they say so.

What is never kept: the sound is held in memory only for the length of the request, and neither it nor the text that comes back is written anywhere (no log line, no history).
The one log line says how many seconds of sound and how long xAI took, or the reason code of a failure. The key is only ever put in the `Authorization` header of the call to xAI.
No automatic retry: the player is waiting, and a second try would double the wait.

Vendor page (docs.x.ai, read 2026-10-24): the `file` part must be the LAST part; `language` is a code like `en`; `format=true` writes numbers as numbers ("twenty one" -> 21)
and needs `language` (it only has an effect for some languages, harmless for the rest).
"""
import asyncio
import base64
import json
import re
import struct
import time
from collections import deque
from email import message_from_bytes
from email.policy import HTTP
from typing import Callable, Optional

import aiohttp
from fastapi import Request
from fastapi.responses import JSONResponse

import https_only

XAI_URL = "https://api.x.ai/v1/stt"
CONFIG_KEY = "stt_xai"                         # in config.json: true when the player turned it on
MAX_BYTES = 12 * 1024 * 1024                   # a push-to-talk line is well under 1 MB; 60 s of 44.1 kHz mono 16-bit is 5.3 MB
MAX_AT_ONCE = 2                                # clips being received or sent on at the same moment; a third is refused
UPLOAD_S = 20                                  # the whole upload from SkyrimNet must arrive within this
MAX_BYTE_RATE = 384000                         # 96 kHz mono 32-bit; a WAV header claiming more is not believed
TRAILING_SLACK = 64 * 1024                     # bytes allowed after the sound chunk (a LIST tag and the like)
MAX_SECONDS = 60
TIMEOUT_S = 15
PER_MINUTE = 30
MAX_REPLY = 2 * 1024 * 1024

TURNED_OFF = "Speech to text off · Turn it on in MultiProxy in the Voice tab."
TOO_BIG = "Recording too large · That recording is too big."
TOO_LONG = f"That recording is longer than {MAX_SECONDS} seconds."
NO_FILE = "Recording missing · No recording came with that request."
NO_KEY = "xAI key needed · No xAI key is saved. Add it in the Providers tab."
KEY_REFUSED = "Key not accepted · xAI didn't accept the key. Check it in the Providers tab."
TIMED_OUT = "No reply in time · xAI didn't answer in time. Try again."
BUSY = "xAI is busy · xAI is busy right now. Try again in a moment."
UNREACHABLE = "Can't reach xAI · Check your internet connection and try again."
NOT_UNDERSTOOD = "Unexpected xAI reply · xAI sent back something MultiProxy couldn't read."
NOT_ACCEPTED = "Couldn't read recording · xAI couldn't read that recording."
TOO_MANY = "Rate limit reached · Too many recordings in a minute. Wait a moment and try again."
TOO_MANY_AT_ONCE = "Too many requests · Too many recordings at once. Wait a moment and try again."
SLOW_UPLOAD = "Recording upload timed out · That recording took too long to arrive. Try again."
NOT_A_SOUND = "Invalid audio file · That recording isn't a valid sound file."

_LANGUAGE = re.compile(r"^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})?$")


def error(message: str, status: int, kind: str) -> JSONResponse:
    return JSONResponse({"error": {"message": message, "type": kind}}, status_code=status)


def _json_of(content_type: str, body: bytes):
    """The JSON object in a request body (content type application/json, or a body that starts with `{`), or None."""
    if "json" not in content_type.lower() and not body.lstrip()[:1] == b"{":
        return None
    try:
        data = json.loads(body)
    except (ValueError, RecursionError):
        return None
    return data if isinstance(data, dict) else None


def _unbase64(text: str) -> Optional[tuple]:
    """(bytes, mime or "") of base64 text (a `data:audio/...;base64,` prefix allowed), or None when it is not base64 or is empty."""
    mime = ""
    m = re.match(r"\s*data:([^;,]*)(?:;[^,]*)?,", text)
    if m:
        mime, text = m.group(1).strip().lower(), text[m.end():]
    text = re.sub(r"\s+", "", text)
    if len(text) < 16:
        return None
    try:
        raw = base64.b64decode(text + "=" * (-len(text) % 4), validate=True) if "-" not in text and "_" not in text else base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except (ValueError, TypeError):
        return None
    return (raw, mime) if raw else None


def _sound_in_json(data: dict) -> Optional[tuple]:
    """(filename None, content type, bytes) of the sound a JSON request carries as base64 text, or None. Known shapes first (OpenRouter's `input_audio`, then `audio`, `file`, `data`,
    `input`, each a string or an object holding `data`), then the largest string anywhere that decodes to something that starts like a sound file."""
    def make(text, fmt="", known=False):
        got = _unbase64(text) if isinstance(text, str) else None
        if got is None or (not known and not _sounds_like_audio(got[0])):
            return None
        raw, mime = got
        fmt = str(fmt or "").strip().lower() if isinstance(fmt, str) else ""
        kind = mime if mime.startswith("audio/") else (f"audio/{re.sub(r'[^a-z0-9.+-]', '', fmt)}" if fmt else "application/octet-stream")
        return (None, kind, raw)
    ia = data.get("input_audio")
    if isinstance(ia, dict):
        found = make(ia.get("data"), ia.get("format"), True)
        if found:
            return found
    for key in ("audio", "file", "data", "input", "input_audio"):
        v = data.get(key)
        if isinstance(v, dict):
            found = make(v.get("data"), v.get("format"), True)
        else:
            found = make(v, data.get("format"), True)
        if found:
            return found
    strings, stack = [], [(data, 0)]
    while stack:
        node, depth = stack.pop()
        if depth > 8:
            continue
        for v in (node.values() if isinstance(node, dict) else node):
            if isinstance(v, str) and len(v) >= 64:
                strings.append(v)
            elif isinstance(v, (dict, list)):
                stack.append((v, depth + 1))
    for text in sorted(strings, key=len, reverse=True):
        found = make(text)
        if found:
            return found
    return None


def parse_form(content_type: str, body: bytes) -> dict:
    """name -> (filename or None, content type, bytes) for each part of a multipart body; {} when it can't be read.
    A JSON body gives the same shape: `file` (the sound, when found), `language` and `prompt` (when they are text)."""
    data = _json_of(content_type, body) if "multipart" not in content_type.lower() else None
    if data is not None:
        out = {}
        sound = _sound_in_json(data)
        if sound:
            out["file"] = sound
        for k in ("language", "prompt"):
            if isinstance(data.get(k), str):
                out[k] = (None, "text/plain", data[k].encode("utf-8"))
        return out
    if "multipart" not in content_type.lower():
        return {}
    try:
        msg = message_from_bytes(b"Content-Type: " + content_type.encode("latin-1") + b"\r\nMIME-Version: 1.0\r\n\r\n" + body, policy=HTTP)
        out = {}
        for i, p in enumerate(msg.iter_parts()):
            name = p.get_param("name", header="content-disposition") or f"#{i + 1}"          # (a part with no name can still hold the sound)
            if name not in out:
                out[str(name)] = (p.get_filename(), p.get_content_type(), p.get_payload(decode=True) or b"")
        return out
    except Exception:
        return {}


_AUDIO_EXTENSIONS = (".wav", ".wave", ".mp3", ".ogg", ".oga", ".opus", ".flac", ".m4a", ".mp4", ".webm", ".aac", ".mka", ".raw", ".pcm")
_TEXT_FIELDS = ("model", "language", "prompt", "response_format", "temperature", "timestamp_granularities", "timestamp_granularities[]")
NO_SOUND = "the request had no sound in it"


def _sounds_like_audio(data: bytes) -> bool:
    """The start of a file that is a sound in a known container (the same list stt_capture.container_of knows)."""
    return (data[:4] == b"RIFF" and data[8:12] == b"WAVE") or data[:4] in (b"OggS", b"fLaC", b"\x1a\x45\xdf\xa3") or data[:3] == b"ID3" or data[4:8] == b"ftyp" or data[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2")


def _is_text(data: bytes) -> bool:
    try:
        data.decode("utf-8")
        return True
    except UnicodeDecodeError:
        return False


def find_sound(content_type: str, body: bytes, parts: dict) -> Optional[tuple]:
    """(filename or None, content type, bytes) of the sound in a speech request, or None when there is none. SkyrimNet's External Whisper names it `file`; when a request does not,
    the first part that is audio is taken (an audio filename or an `audio/*` type, then the one binary part), and a body that is itself audio is taken whole."""
    sent = parts.get("file")
    if sent and sent[2]:
        return sent
    full = [v for v in parts.values() if v[2]]
    for v in full:
        if v[1].startswith("audio/") or (v[0] or "").lower().endswith(_AUDIO_EXTENSIONS):
            return v
    named = [(k, v) for k, v in parts.items() if v[2] and k not in _TEXT_FIELDS]
    binary = [v for k, v in named if v[1] == "application/octet-stream" or v[0] is not None or not _is_text(v[2]) or _sounds_like_audio(v[2])]
    if len(binary) == 1:
        return binary[0]
    if not parts and body:
        kind = content_type.split(";")[0].strip().lower()
        if kind.startswith("audio/") or kind == "application/octet-stream" or _sounds_like_audio(body):
            return (None, kind or "application/octet-stream", body)
        if _json_of(content_type, body) is None:                # a raw base64 body that is not JSON
            got = _unbase64(body.decode("ascii", "ignore")) if len(body) < 40 * 1024 * 1024 else None
            if got and _sounds_like_audio(got[0]):
                return (None, got[1] if got[1].startswith("audio/") else "application/octet-stream", got[0])
    return None


def _plain(text) -> str:
    return re.sub(r"[\x00-\x1f\x7f]", "?", str(text))[:40]


def no_sound_words(path: str, content_type: str, body: bytes, parts: dict) -> str:
    """The one log line for a speech request with no sound in it: what was missing, in plain words, then what did arrive: the path, the content type, the size and each part's name,
    filename, type and size (or "raw body of N bytes"). Never the sound, never a part's text, never a key."""
    kind = _plain(content_type.split(";")[0].strip() or "none")
    data = _json_of(content_type, body) if "multipart" not in content_type.lower() else None
    if data is not None:
        def what(v):
            if isinstance(v, str):
                return f"text of {len(v)} characters"
            if isinstance(v, dict):
                return "object with " + (", ".join(_plain(k) for k in list(v)[:12]) or "no keys")
            if isinstance(v, list):
                return f"list of {len(v)}"
            return "true/false" if isinstance(v, bool) else "empty" if v is None else "number"
        seen = "; ".join(f"{_plain(k)} ({what(v)})" for k, v in list(data.items())[:20])
        shape = f"JSON with keys: {seen or 'none'}"
    elif parts:
        seen = "; ".join(f"{_plain(k)} ({_plain(v[0]) + ', ' if v[0] is not None else ''}{_plain(v[1])}, {len(v[2])} bytes)" for k, v in list(parts.items())[:12])
        shape = f"parts: {seen}"
    else:
        shape = f"raw body of {len(body)} bytes"
    return f"{NO_SOUND} (POST {_plain(path)}, content type {kind}, {len(body)} bytes, {shape})"


def wav_seconds(data: bytes) -> Optional[float]:
    """The length of a WAV from its header, or None when it isn't a WAV (or the header can't say).
    Raises ValueError when the header and the real size disagree (a forged length) or the byte rate is not believable."""
    if len(data) < 12 or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        return None
    pos, byte_rate, size = 12, 0, None
    while pos + 8 <= len(data):
        cid, n = data[pos:pos + 4], struct.unpack("<I", data[pos + 4:pos + 8])[0]
        if cid == b"fmt " and pos + 8 + 16 <= len(data):
            byte_rate = struct.unpack("<I", data[pos + 16:pos + 20])[0]
            if byte_rate > MAX_BYTE_RATE:
                raise ValueError("byte rate")
        elif cid == b"data":
            real = len(data) - (pos + 8)
            if n in (0, 0xFFFFFFFF) or n > real:
                size = real                                    # (a streamed WAV: the real size is the length)
            elif real - n > TRAILING_SLACK:
                raise ValueError("declared length is far shorter than the file")
            else:
                size = n
            break
        pos += 8 + n + (n & 1)
    return size / byte_rate if size is not None and byte_rate else None


class XaiStt:
    NAME = "xAI"                          # what the log and the player's lines call it (Inworld's reader is a subclass: stt_inworld.py)
    NO_KEY_MESSAGE = NO_KEY

    def __init__(self, load_cfg: Callable[[], dict], key: Callable[[], Optional[str]], log: Callable[[str], None], url: str = XAI_URL,
                 session_factory: Optional[Callable] = None, clock: Callable[[], float] = time.time):
        self.load_cfg, self.key, self.log, self.url, self.clock = load_cfg, key, log, url, clock
        self._session = session_factory or https_only.session
        self._recent = deque()
        self._active = 0
        self.last = None                     # {"at": epoch seconds, "took": seconds, "ok": bool}

    def enabled(self) -> bool:
        return self.load_cfg().get(CONFIG_KEY) is True

    def status(self) -> dict:
        last = {"ago": max(0.0, self.clock() - self.last["at"]), "took": self.last["took"], "ok": self.last["ok"]} if self.last else None
        return {"on": self.enabled(), "hasKey": bool(self.key()), "last": last}

    def _allowed_now(self) -> bool:
        now = self.clock()
        while self._recent and now - self._recent[0] >= 60:
            self._recent.popleft()
        if len(self._recent) >= PER_MINUTE:
            return False
        self._recent.append(now)
        return True

    def _fail(self, code: str, started: float, message: str, status: int, kind: str) -> JSONResponse:
        self.last = {"at": self.clock(), "took": round(time.monotonic() - started, 1), "ok": False}
        self.log(f"Speech to text via {self.NAME} failed: {code}.")
        return error(message, status, kind)

    async def _receive(self, request: Request, started: float):
        """The whole body, or the JSONResponse to answer with when it is too big or arrives too slowly."""
        chunks, total = [], 0

        async def read():
            nonlocal total
            async for chunk in request.stream():
                total += len(chunk)
                if total > MAX_BYTES:
                    return False
                chunks.append(chunk)
            return True
        try:
            ok = await asyncio.wait_for(read(), UPLOAD_S)
        except asyncio.TimeoutError:
            return self._fail("slow_upload", started, SLOW_UPLOAD, 408, "timeout")
        if not ok:
            return self._fail("too_big", started, TOO_BIG, 413, "request_too_large")
        return chunks

    async def transcribe(self, request: Request) -> JSONResponse:
        started = time.monotonic()
        if self._active >= MAX_AT_ONCE:
            self.log(f"Speech to text via {self.NAME} failed: too_many_at_once.")
            return error(TOO_MANY_AT_ONCE, 429, "rate_limit_exceeded")
        self._active += 1
        try:
            return await self._transcribe(request, started)
        finally:
            self._active -= 1

    async def _transcribe(self, request: Request, started: float) -> JSONResponse:
        if not self._allowed_now():
            self.log(f"Speech to text via {self.NAME} failed: rate_limit.")
            return error(TOO_MANY, 429, "rate_limit_exceeded")
        key = (self.key() or "").strip()
        if not key:
            return self._fail("no_key", started, self.NO_KEY_MESSAGE, 401, "invalid_api_key")
        try:
            if int(request.headers.get("content-length", "0") or 0) > MAX_BYTES:
                return self._fail("too_big", started, TOO_BIG, 413, "request_too_large")
        except ValueError:
            pass
        chunks = await self._receive(request, started)
        if isinstance(chunks, JSONResponse):
            return chunks
        ctype_in = request.headers.get("content-type", "")
        body = b"".join(chunks)
        chunks.clear()

        def read():
            parts = parse_form(ctype_in, body)
            return parts, find_sound(ctype_in, body, parts)
        parts, sent = await asyncio.to_thread(read)      # (off the main loop: a big clip must not stall other requests)
        if sent is None:
            return self._fail(no_sound_words(request.url.path, ctype_in, body, parts), started, NO_FILE, 400, "invalid_request_error")
        filename, ctype, sound = sent
        del body
        try:
            length = await asyncio.to_thread(wav_seconds, sound)
        except ValueError:
            return self._fail("bad_wav", started, NOT_A_SOUND, 400, "invalid_request_error")
        if length is not None and length > MAX_SECONDS:
            return self._fail("too_long", started, TOO_LONG, 413, "request_too_large")
        return await self._send(sound, filename, ctype, length, parts, key, started)

    async def _send(self, sound: bytes, filename, ctype: str, length: Optional[float], parts: dict, key: str, started: float) -> JSONResponse:
        """The clip is received and checked: ask the service and answer SkyrimNet. (The part that is xAI's own.)"""
        lang = parts.get("language", (None, "", b""))[2].decode("utf-8", "replace").strip()
        form = aiohttp.FormData()
        if _LANGUAGE.match(lang):
            form.add_field("language", lang)
            form.add_field("format", "true")                      # (the vendor page: it needs `language`)
        form.add_field("file", sound, filename="audio.wav" if length is not None else (re.sub(r"[^A-Za-z0-9._-]", "_", filename or "") or "audio"),
                       content_type=ctype if ctype.startswith("audio/") else "application/octet-stream")          # (last: the vendor says so)
        try:
            async with self._session(timeout=aiohttp.ClientTimeout(total=TIMEOUT_S)) as s:
                async with s.post(self.url, data=form, headers={"Authorization": f"Bearer {key}"}, allow_redirects=False) as resp:
                    status = resp.status
                    raw = bytearray()
                    async for piece in resp.content.iter_chunked(65536):
                        raw += piece
                        if len(raw) > MAX_REPLY:
                            return self._fail("reply_too_big", started, NOT_UNDERSTOOD, 502, "bad_gateway")
        except asyncio.TimeoutError:
            return self._fail("timeout", started, TIMED_OUT, 504, "timeout")
        except aiohttp.ClientError as e:
            return self._fail(type(e).__name__, started, UNREACHABLE, 502, "bad_gateway")
        finally:
            del sound, form
        if status in (401, 403):
            return self._fail(f"key_refused_{status}", started, KEY_REFUSED, 401, "invalid_api_key")
        if status == 429 or status >= 500:
            return self._fail(f"busy_{status}", started, BUSY, 503, "service_unavailable")
        if status != 200:
            return self._fail(f"refused_{status}", started, NOT_ACCEPTED, 502, "bad_gateway")
        try:
            reply = json.loads(bytes(raw))
            text = reply["text"]
            if not isinstance(text, str):
                raise ValueError
        except (ValueError, KeyError, TypeError, RecursionError):
            return self._fail("bad_reply", started, NOT_UNDERSTOOD, 502, "bad_gateway")
        took = time.monotonic() - started
        heard = reply.get("duration") if isinstance(reply.get("duration"), (int, float)) and not isinstance(reply.get("duration"), bool) else length
        self.last = {"at": self.clock(), "took": round(took, 1), "ok": True}
        self.log(f"Speech to text via {self.NAME}: {f'{heard:.1f} s of sound' if heard is not None else 'a recording'}, answered in {took:.1f} s.")
        return JSONResponse({"text": text})
