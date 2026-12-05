"""Speech-to-text through Inworld (2026-11-23): SkyrimNet's voice clips turned into text by `inworld/inworld-stt-1`. Off unless the player chooses it.

It is a sibling of `stt_xai.py` and shares its whole front half (the one address SkyrimNet is given, the size, length, per-minute and at-once limits, no redirect, no retry, a short total
timeout, nothing kept): only the request to the service and the reading of its answer are Inworld's own.

Public docs (docs.inworld.ai/stt, read 2026-11-23): `POST https://api.inworld.ai/stt/v1/transcribe`, `Authorization: Basic <key>` (the key exactly as the Portal shows it), JSON body
`{"transcribeConfig": {"modelId": "inworld/inworld-stt-1", "audioEncoding": ..., "sampleRateHertz": ..., "numberOfChannels": ..., "language": ...}, "audioData": {"content": <base64>}}`,
answer `{"transcription": {"transcript": ..., "isFinal": ...}, "usage": {"transcribedAudioMs": ...}}`. 16 MiB a request; 16 kHz, 16-bit, mono is what it prefers, so a clip that is
plain 16-bit-or-wider PCM is turned into exactly that (mono, 16 kHz, `LINEAR16`) and anything else (MP3, Ogg, FLAC...) is sent as it is with `AUTO_DETECT`. Word timestamps are not asked for.

What is never kept: the sound and the text are held in memory for the length of the request only; the one log line says how many seconds of sound and how long Inworld took, or the
reason code of a failure. The key is only ever put in the `Authorization` header of the call to Inworld.
"""
import asyncio
import base64
import io
import json
import struct
import time
import wave
from typing import Optional

import aiohttp
from fastapi.responses import JSONResponse

import https_only
import voice_clips
from stt_xai import XaiStt, _LANGUAGE

INWORLD_URL = "https://api.inworld.ai/stt/v1/transcribe"
CONFIG_KEY = "stt_inworld"                     # in config.json: true when the player chose Inworld for speech to text
MODEL_ID = "inworld/inworld-stt-1"
TARGET_RATE = 16000
TIMEOUT_S = 20
MAX_REQUEST_BYTES = 15 * 1024 * 1024           # the service takes 16 MiB: the base64 body must stay under it

NO_KEY = "Inworld key needed · No Inworld key is saved. Add it in the Providers tab."
KEY_REFUSED = "Key not accepted · Inworld didn't accept the key. Check it in the Providers tab."
NO_CREDITS = "No Inworld credits left · Inworld says there are no credits left."
TIMED_OUT = "No reply in time · Inworld didn't answer in time. Try again."
BUSY = "Inworld is busy · Inworld is busy right now. Try again in a moment."
UNREACHABLE = "Can't reach Inworld · Check your internet connection and try again."
NOT_UNDERSTOOD = "Unexpected Inworld reply · Inworld sent back something MultiProxy couldn't read."
NOT_ACCEPTED = "Couldn't read recording · Inworld couldn't read that recording."
TOO_BIG_FOR_IT = "Recording too large · That recording is too big for Inworld."


def to_linear16(sound: bytes) -> Optional[tuple]:
    """(raw 16-bit mono PCM, rate) for a plain WAV, converted to 16 kHz mono; None when it isn't a WAV MultiProxy can read the samples of (the file is then sent as it is)."""
    try:
        with wave.open(io.BytesIO(sound), "rb") as w:
            ch, width, rate, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
            if not (width in (1, 2, 3, 4) and ch >= 1 and rate >= 1 and n > 0):
                return None
            parts = (ch, width * 8, rate, False, w.readframes(n))
    except (wave.Error, EOFError, RuntimeError, ValueError):
        parts = voice_clips._riff_parts(sound)
        if parts is None:
            return None
    ch, bits, rate, is_float, raw = parts
    if rate < 4000:
        return None
    samples = voice_clips._resample(voice_clips._to_mono_16(ch, bits, is_float, raw), rate, TARGET_RATE)
    if not samples:
        return None
    return struct.pack(f"<{len(samples)}h", *[max(-32768, min(32767, v)) for v in samples]), TARGET_RATE


def request_body(sound: bytes, language: str, length: Optional[float]) -> dict:
    """The JSON body for one clip."""
    config = {"modelId": MODEL_ID}
    pcm = to_linear16(sound) if length is not None else None
    if pcm is not None:
        config.update({"audioEncoding": "LINEAR16", "sampleRateHertz": pcm[1], "numberOfChannels": 1})
        content = base64.b64encode(pcm[0]).decode("ascii")
    else:
        config["audioEncoding"] = "AUTO_DETECT"
        content = base64.b64encode(sound).decode("ascii")
    if _LANGUAGE.match(language or ""):
        config["language"] = language
    return {"transcribeConfig": config, "audioData": {"content": content}}


class InworldStt(XaiStt):
    NAME = "Inworld"
    NO_KEY_MESSAGE = NO_KEY

    def __init__(self, load_cfg, key, log, url: str = INWORLD_URL, session_factory=None, clock=time.time):
        super().__init__(load_cfg, key, log, url=url, session_factory=session_factory or https_only.session, clock=clock)

    def enabled(self) -> bool:
        return self.load_cfg().get(CONFIG_KEY) is True

    async def _send(self, sound: bytes, filename, ctype: str, length: Optional[float], parts: dict, key: str, started: float) -> JSONResponse:
        lang = parts.get("language", (None, "", b""))[2].decode("utf-8", "replace").strip()
        body = await asyncio.to_thread(lambda: json.dumps(request_body(sound, lang, length)).encode("utf-8"))
        del sound
        if len(body) > MAX_REQUEST_BYTES:
            return self._fail("too_big_for_it", started, TOO_BIG_FOR_IT, 413, "request_too_large")
        try:
            async with self._session(timeout=aiohttp.ClientTimeout(total=TIMEOUT_S)) as s:
                async with s.post(self.url, data=body, headers={"Authorization": f"Basic {key}", "Content-Type": "application/json"}, allow_redirects=False) as resp:
                    status = resp.status
                    raw = bytearray()
                    async for piece in resp.content.iter_chunked(65536):
                        raw += piece
                        if len(raw) > 2 * 1024 * 1024:
                            return self._fail("reply_too_big", started, NOT_UNDERSTOOD, 502, "bad_gateway")
        except asyncio.TimeoutError:
            return self._fail("timeout", started, TIMED_OUT, 504, "timeout")
        except aiohttp.ClientError as e:
            return self._fail(type(e).__name__, started, UNREACHABLE, 502, "bad_gateway")
        finally:
            del body
        if status in (401, 403):
            return self._fail(f"key_refused_{status}", started, KEY_REFUSED, 401, "invalid_api_key")
        if status == 402:
            return self._fail("no_credits", started, NO_CREDITS, 402, "insufficient_quota")
        if status == 429 or status >= 500:
            return self._fail(f"busy_{status}", started, BUSY, 503, "service_unavailable")
        if status != 200:
            return self._fail(f"refused_{status}", started, NOT_ACCEPTED, 502, "bad_gateway")
        try:
            reply = json.loads(bytes(raw))
            text = reply["transcription"]["transcript"]
            if not isinstance(text, str):
                raise ValueError
        except (ValueError, KeyError, TypeError, RecursionError):
            return self._fail("bad_reply", started, NOT_UNDERSTOOD, 502, "bad_gateway")
        took = time.monotonic() - started
        ms = (reply.get("usage") or {}).get("transcribedAudioMs") if isinstance(reply.get("usage"), dict) else None
        heard = ms / 1000 if isinstance(ms, (int, float)) and not isinstance(ms, bool) else length
        self.last = {"at": self.clock(), "took": round(took, 1), "ok": True}
        self.log(f"Speech to text via {self.NAME}: {f'{heard:.1f} s of sound' if heard is not None else 'a recording'}, answered in {took:.1f} s.")
        return JSONResponse({"text": text})
