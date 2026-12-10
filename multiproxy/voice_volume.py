"""Voice volume: an evened copy of a voice sample, so the voices made from it come out at a steadier loudness.

Research (docs/plans/2026-12-08-quiet-voices.md): a made line is as loud as the sample it copies, and samples differ by up to about 19 dB. So the copy that goes to the engine is
brought to one speech level; the stored sample, its hash and its words are never touched. The finished line is never changed (a whisper stays quieter than the same voice's plain line).
Standard library only (the program ships no numpy, and Python 3.14 has no audioop). Pure: no files, no network.

A step is 1 to 10; STEP_DEFAULT (5) is the research's starting target. Used by `voice_engine.VoiceEngine._speech_body` (the one place a sample reaches an engine: audio.cpp and the
second Breeze engine both take it from there); never by Inworld, whose copies are keyed by the sample's hash."""
from __future__ import annotations

import array
import contextvars
import hashlib
import io
import math
import sys
import wave
from collections import OrderedDict
from struct import error as struct_error
from typing import Any, Optional

STEP_MIN, STEP_MAX, STEP_DEFAULT = 1, 10, 5
TARGET_AT_DEFAULT_DB = -21.0          # speech level (dBFS) at step 5: about -22 LUFS
STEP_DB = 1.5                         # each step BELOW 5 moves the target this much (1 is 6 dB under step 5)
STEP_DB_UP = 0.8                      # ...and each step ABOVE 5 this much (10 is 4 dB over): measured 2026-12-09, at 1.5 a line's own peaks reached 0 dBFS and clipped at step 10
CEILING_DB = -1.0                     # peaks are held here by the limiter
MAX_BOOST_DB, MAX_CUT_DB = 18.0, 12.0
SILENT_DB = -60.0                     # a clip whose loudest 30 ms is below this has no speech to measure: sent as it is
FRAME_SECONDS, RELEASE_SECONDS = 0.030, 0.080

# What a line made here uses, sent with the line by the main device (`volume` in a Courier speech request) or set by the voice service for the speaker:
# {"on": bool, "step": 1 to 10}. Unset: this device's own general setting.
LINE_VOLUME: contextvars.ContextVar = contextvars.ContextVar("multiproxy_line_volume", default=None)


def clean_step(v: Any) -> int:
    """A saved or sent step as a whole number 1 to 10; anything that is not a number is STEP_DEFAULT."""
    if isinstance(v, bool):
        return STEP_DEFAULT
    try:
        n = int(round(float(v)))
    except (TypeError, ValueError, OverflowError):
        return STEP_DEFAULT
    return max(STEP_MIN, min(STEP_MAX, n))


def clean_step_or_none(v: Any) -> Optional[int]:
    """A step 1 to 10, else None (the "Same as the other voices" choice)."""
    if v is None or isinstance(v, bool):
        return None
    try:
        n = int(v)
    except (TypeError, ValueError):
        return None
    return n if STEP_MIN <= n <= STEP_MAX else None


def clean_setting(v: Any) -> Optional[dict]:
    """A volume sent with a line: {"on": bool, "step": int}, or None when it is not one."""
    if not isinstance(v, dict):
        return None
    return {"on": v.get("on") is not False, "step": clean_step(v.get("step", STEP_DEFAULT))}


def target_db(step: int) -> float:
    n = clean_step(step) - STEP_DEFAULT
    return TARGET_AT_DEFAULT_DB + n * (STEP_DB if n < 0 else STEP_DB_UP)


def _read_wav(data: bytes):
    """(samples as 16-bit ints, channels, rate), or None for anything that is not a plain 16-bit PCM wav."""
    try:
        with wave.open(io.BytesIO(data), "rb") as w:
            if w.getsampwidth() != 2 or w.getcomptype() != "NONE" or w.getnchannels() not in (1, 2):
                return None
            ch, rate, frames = w.getnchannels(), w.getframerate(), w.readframes(w.getnframes())
    except (wave.Error, EOFError, OSError, ValueError, struct_error):
        return None
    if not frames or rate < 8000:
        return None
    a = array.array("h")
    a.frombytes(frames[: len(frames) // 2 * 2])
    if sys.byteorder == "big":
        a.byteswap()
    return a, ch, rate


def speech_level_db(a: "array.array", ch: int, rate: int) -> Optional[float]:
    """dBFS of the speech: RMS over the 30 ms frames within 30 dB of the loudest frame. None when the clip is silent."""
    n = max(1, int(rate * FRAME_SECONDS)) * ch
    frames = [math.sumprod(s := a[i:i + n], s) / len(s) for i in range(0, len(a), n)]
    top = max(frames)
    if top <= 0 or 10 * math.log10(top) - 20 * math.log10(32768) < SILENT_DB:
        return None
    active = [x for x in frames if x > top / 1000]
    return 10 * math.log10(sum(active) / len(active)) - 20 * math.log10(32768)


def _apply(a: "array.array", gain_db: float, ch: int, rate: int) -> "array.array":
    """The gain, then a limiter that holds peaks at CEILING_DB: it turns down at once and recovers over RELEASE_SECONDS, so the level is not lowered to fit one click."""
    g, top = 10 ** (gain_db / 20), 32768 * 10 ** (CEILING_DB / 20)
    if max(max(a), -min(a)) * g <= top:
        return array.array("h", (int(s * g) for s in a))
    out = array.array("h", a)
    r, release = 1.0, 1.0 / (rate * ch * RELEASE_SECONDS)
    for i, s in enumerate(a):
        v = s * g
        if abs(v) * r > top:
            r = top / abs(v)
        elif r < 1.0:
            r = min(1.0, r + release)
        out[i] = int(v * r)
    return out


def even_out(data: bytes, step: int) -> bytes:
    """A copy of the sample at the step's speech level (the same bytes when it cannot be read, has no speech, or already sits there)."""
    got = _read_wav(data)
    if got is None:
        return data
    a, ch, rate = got
    level = speech_level_db(a, ch, rate)
    if level is None:
        return data
    gain = max(-MAX_CUT_DB, min(MAX_BOOST_DB, target_db(step) - level))
    if abs(gain) < 0.05:
        return data
    out = _apply(a, gain, ch, rate)
    if sys.byteorder == "big":
        out.byteswap()
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(ch)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(out.tobytes())
    return b.getvalue()


_CACHE: "OrderedDict[tuple, bytes]" = OrderedDict()
_CACHE_MAX = 48


def evened(data: bytes, step: int) -> bytes:
    """`even_out`, made once per sample and step: kept by the sample's SHA-256 and the step (the target)."""
    key = (hashlib.sha256(data).hexdigest(), clean_step(step))
    hit = _CACHE.get(key)
    if hit is not None:
        _CACHE.move_to_end(key)
        return hit
    try:
        out = even_out(data, key[1])
    except Exception:                   # a sample that cannot be worked on goes through as it is: a line is never lost to this
        out = data
    _CACHE[key] = out
    while len(_CACHE) > _CACHE_MAX:
        _CACHE.popitem(last=False)
    return out
