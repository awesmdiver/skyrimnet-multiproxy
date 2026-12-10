"""The piece that speaks SkyrimNet's voice language (2026-10-02).

SkyrimNet's Higgs setting talks to one **Endpoint** as if it were a Gradio app. What it does is written in its own log (observed, not copied
from anyone's code), one line at a time:

  1. POST   <endpoint>/gradio_api/upload                    multipart, the voice sample (a 24 kHz mono WAV it made itself) -> a list of server paths
  2. HEAD   <endpoint>/gradio_api/file=<path>               "does that sample still exist there?" (200 = yes, so it isn't uploaded again)
  3. POST   <endpoint>/gradio_api/call/generate_audio       JSON {"data": [...]}  -> {"event_id": "..."}
  4. GET    <endpoint>/gradio_api/call/generate_audio/<id>  waits, then a server-sent event: `event: complete` + `data: [{path, url, ...}]`
  5. GET    the `url` in that answer                        the finished WAV

This module answers exactly that, and passes each line to the engine manager. The order of the values inside "data" is learned from the capture
(`scripts/voice_capture_standin.py`); until then the values are recognised by their kind (the text is the one real string that isn't a file, the
voice sample is the file reference, the temperature is the number), so a reordering by SkyrimNet doesn't break it. A request it can't make sense of
gets the plain log line below and a clean error.

The same routes are served at the main address and under `/voice`, so SkyrimNet's Endpoint can be `http://127.0.0.1:<port>` (no second
port needed) or `http://127.0.0.1:<port>/voice`.

What these routes require (2026-10-06): **nothing but being asked from this device** (`local_guard.py` checks Host and Origin before any route sees a request). No key,
no `Authorization`, no custom header: a key that is sent is never looked at, so it can't be refused. A voice sample may be a WAV at any rate from 4 kHz up (SkyrimNet's
16 kHz, 22.05, 24, 44.1, 48 kHz), mono or more channels, 8/16/24/32-bit or floating-point; it is brought to the 24 kHz mono 16-bit the engine takes (`voice_clips.prepare_reference`).
A sample that can't be read at all no longer ends the line: it is spoken without it. Extra fields in a request are ignored. The OpenAI-Compatible engine of SkyrimNet (Beta 26) is answered too (observed in MultiProxy's own log, 2026-10-06): `POST /v1/audio/voices` registers a voice (multipart `title`, `ref_audio`, `ref_text`: the clip is kept as the voice's SkyrimNet clip with its words beside it, so no transcription step is needed; the same title and sound again changes nothing), `GET /v1/audio/voices` lists them, `DELETE /v1/audio/voices/<id>` forgets one, and `POST /v1/audio/speech` (`model`, `input`, `voice` = the id or the title, `response_format`) speaks with it. `model` has to be the running voice's key or name (or `higgs`, the old alias); another of our voices' names is refused plainly. Set `MULTIPROXY_VOICE_FIELDS=1` to have one line per voice request written to the log with the field NAMES only (never the sound, a key or the text).
"""
import asyncio
import base64
import hashlib
import json
import re
import secrets
import struct
import time
import wave
import io
import array
import inspect
import os
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from email import message_from_bytes
from email.policy import HTTP
from pathlib import Path
from typing import Callable, Optional

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse, Response

import field_log
import stt_capture
import voice_backups
from voice_clips import BAD_CLIP, REFERENCE_MAX_SECONDS, ClipFormatError, clip_facts, prepare_reference, voice_key  # noqa: F401  (moved there: the Courier needs it too)
from voice_engine import BREEZE_VOICE_SLOTS, EngineBusy, EngineRefusedBusy, EngineTokenLimit, NEEDS_WORDS, REFERENCE_MAX_BYTES, VOICE_MODELS, NeedsWords, VoiceEngine, VoiceEngineError
from voice_engine import FREE_TAG, drop_free_tags, free_tags_of, free_words, is_free_tag, is_sound
from voice_inworld_cloud import inworld_sounds
import readable_json

# ---------------------------------------------------------------------------------------------------------------------------------
# What SkyrimNet is allowed to say, and the plain wording of every refusal
# ---------------------------------------------------------------------------------------------------------------------------------
UNRECOGNISED = "Unknown voice request · SkyrimNet sent a voice request MultiProxy doesn't recognize. Check for a MultiProxy update."
NOT_RUNNING = "Voice not running · Higgs voice isn't running. Press **Start** in MultiProxy."
STALE = "Voice is busy · Higgs voice was too busy to speak this line in time."
COULD_NOT_FINISH = "Voice couldn't finish · Higgs voice couldn't finish this line. Try again."
GIVEN_UP = "SkyrimNet hung up · SkyrimNet hung up before this line was ready."
UNREADABLE_SAMPLE = "Voice clip unreadable · SkyrimNet sent a voice clip MultiProxy couldn't read, so the line was spoken without it."

# A runaway line (a repetition loop) is cut. The rule, from SkyrimNet's real evening of play (494 lines, 0.6 to 14 s each; the log of the
# director's laptop): speech came out at a median of 0.40 s per word (10th to 90th percentile 0.30 to 0.56; the worst were one-word shouts and
# laughs at up to ~1 s). So the expected length is 0.40 s per spoken word (the tags aren't words), a little longer with slow-speech tags and
# for pauses and sound effects; the cap is twice that plus 3 s, never below 4 s. Measured against all 494 real lines no normal line came near
# it (the closest, a one-word laugh, was under 3 s against a 4 s floor), while the one 72.8 s loop (a 17-word line, expected ~6.8 s) is cut to ~16 s.
SECONDS_PER_WORD = 0.40
CAP_FACTOR, CAP_EXTRA_SECONDS, CAP_MIN_SECONDS = 2.0, 3.0, 4.0
FADE_SECONDS = 0.12
PING_CLIP_SECONDS = 0.5
RANDOM_SEED = 4294967295                # SkyrimNet's "random" (0xFFFFFFFF): not a seed to pass on

# The engine takes lines one at a time and nothing runs in parallel: N lines at once take N times one line (measured: 4 at once on CUDA 1.72 s,
# 16 short lines 6.9 s for the last). So one at a time is the number that the measurements support; more would only make each one slower.
ENGINE_PARALLELISM = 1

# A line that has waited longer than this for the engine's turn gets an immediate clean error instead of arriving late (SkyrimNet would be
# playing it after the moment has passed, and its own Voice Fallback can take over at once). SkyrimNet's Request Timeout is 30 s (Higgs.yaml
# `timeout: 30`), and it retries once. The longest line measured took 1.4 s on a top-end card (about 12 s of speech); a slower card, a long
# line and the time to send the audio back need room, so: 30 s minus ~10 s for the line itself on a slow card and the return trip = 20 s.
STALE_AFTER_SECONDS = 20.0

# The voice program can answer "busy" at once, before it tried (it was still finishing the line before). That is not the end of a line: it is tried again after a short
# pause, inside the same waiting time as above, holding its place in the queue (so lines stay in order). Only when the whole time is used up does SkyrimNet hear "busy".
BUSY_RETRY_SECONDS = 0.25

# Lines that fail one after another for the same reason (SkyrimNet speaks to several people at once) are one line in the log: "6 voice lines refused in 2 s: <reason>".
# A line that fails alone is written as it always was, once the group is over (this many seconds after the last one).
FAILURE_GROUP_SECONDS = 1.5

# Uploaded voice samples and finished lines are kept just long enough for SkyrimNet to use them (it re-checks a sample with a HEAD request
# before reusing it, so samples stay a good while); old ones are tidied away.
HANGUP_POLL_SECONDS = 0.5            # how often a waiting voice request checks that SkyrimNet is still there
UPLOAD_KEEP = 300
RESULT_KEEP = 40
UPLOAD_MAX_BYTES = 24 * 1024 * 1024
ENROLL_MAX_BYTES = 8 * 1024 * 1024         # a voice clip SkyrimNet registers is a few hundred kilobytes; the engine itself takes at most 5 MiB of one
ENROLL_TOO_BIG = "Clip too large · That voice clip is too big. A short clip is plenty."
ENROLL_NO_CLIP = "Missing voice clip · SkyrimNet registered a custom voice without a voice clip to copy."
# The languages each voice's own documentation says it speaks (2026-11-05). Higgs is not here: its model card says it reaches usable quality in 102 languages and works
# the language out from the text itself, so no line is ever refused for a language. Qwen3-TTS: its model card (Qwen/Qwen3-TTS-12Hz-1.7B-Base), 10 languages.
# Chatterbox: the engine's own tts.md ("--language", default en), 19 codes; the original model is English only, so a line in any other language is refused, not spoken wrongly.
VOICE_LANGUAGES = {
    "qwen3tts": ("zh", "en", "ja", "ko", "de", "fr", "ru", "pt", "es", "it"),
    "breeze": ("en",),       # the model also speaks Chinese; only English is offered (and was tried)
    "chatterbox": ("ar", "da", "de", "el", "en", "es", "fi", "fr", "hi", "it", "ko", "ms", "nl", "no", "pl", "pt", "sv", "sw", "tr"),
}
LANGUAGE_NAMES = {"ar": "Arabic", "da": "Danish", "de": "German", "el": "Greek", "en": "English", "es": "Spanish", "fi": "Finnish", "fr": "French", "he": "Hebrew",
                  "hi": "Hindi", "it": "Italian", "ja": "Japanese", "ko": "Korean", "ms": "Malay", "nl": "Dutch", "no": "Norwegian", "pl": "Polish", "pt": "Portuguese",
                  "ru": "Russian", "sv": "Swedish", "sw": "Swahili", "tr": "Turkish", "zh": "Chinese"}
WRONG_LANGUAGE_ONE = "Language not supported · `{voice}` only speaks {speaks}. Pick another voice on the Voice page or change the character's language."          # a voice that speaks one language (Breeze): worded by the Gemini pass of 2026-11-16, no language name from the line
WRONG_LANGUAGE = "Language not supported · `{voice}` can't speak {language} (speaks {speaks}). Pick another voice on Voice or change the character's language."
NO_VOICE_CHOSEN = "Voice needed · Choose a voice for this in Quick Switch."          # SkyrimNet's Model is the reserved name multiproxy, but no voice model has been chosen or set up yet
WRONG_VOICE = "Voice mismatch · `{asked}` isn't the running voice (`{running}`). Set SkyrimNet's Model to `{key}`, or choose that voice in MultiProxy."

# The model's own 43 control tokens (from its model card; also the exact list in SkyrimNet's Higgs.yaml `allowed_audio_tags`).
EMOTIONS = ("affection", "amusement", "anger", "arousal", "awe", "bitterness", "confusion", "contemplation", "contentment", "determination", "disgust",
            "elation", "enthusiasm", "fear", "helplessness", "longing", "pride", "relief", "sadness", "shame", "surprise")
STYLES = ("singing", "shouting", "whispering")
PROSODY = ("speed_very_slow", "speed_slow", "speed_fast", "speed_very_fast", "pitch_low", "pitch_high", "expressive_high", "expressive_low", "pause", "long_pause")
# Each sound-effect tag needs its written sound right after it, or the model reads the tag badly (measured/model card).
SFX = {"cough": "Ahem", "laughter": "Haha", "crying": "Hmm", "screaming": "Ah", "burping": "Burp", "humming": "Hmm", "sigh": "Uh", "sniff": "Sniff", "sneeze": "Achoo"}
ALLOWED_TAGS = {f"{kind}:{name}" for kind, names in (("emotion", EMOTIONS), ("style", STYLES), ("prosody", PROSODY), ("sfx", tuple(SFX))) for name in names}

_NATIVE_TAG = re.compile(r"<\|\s*([a-z]+)\s*:\s*([a-z_]+)\s*\|>", re.I)      # what SkyrimNet sends today: <|emotion:fear|>
_BRACKET_TAG = re.compile(r"\[\s*(emotion|prosody|style|sfx)\s*-\s*([a-z_]+)\s*\]", re.I)        # SkyrimNet's own spelling before it converts: [emotion-fear]
_ANY_PIPE_TAG = re.compile(r"<\|[^|>]*\|>")
# Anything shaped like a voice tag: lowercase words joined by hyphens in square brackets, maybe with a stray "!" or ":" (2026-12-05: a small model garbled them, "[makeup-excitement]",
# "[emotion-emotion-affection!emotion-awe]", "[style-a-a-a-shock]"). Not on the allowed list and not something a tag can be read from, it would be read out loud, so it goes. Real words
# in brackets ("[Lydia smiles]", "[sighs]") have no such shape: they are free-form tags (voice_engine.is_free_tag), as is a hyphenated one with no stray mark. The page's own copy is quicktest_voice_ui.py's QT_BROKEN_TAG; MultiProxy's reply fixer uses this one.
TAG_SHAPED = re.compile(r"\[([a-z][a-z_!:]*-[a-z_!:\-]*)\]")
_TAG_KINDS = ("emotion", "prosody", "style", "sfx")


def mapped_tag(inner: str) -> Optional[str]:
    """The allowed tag ("prosody:speed_slow") a tag-shaped token's inside means ("prosody-speed-slow"), or None when it means none."""
    parts = [p for p in re.split(r"[-!:]+", inner.lower()) if p]
    if len(parts) >= 2 and parts[0] in _TAG_KINDS:
        key = f"{parts[0]}:{'_'.join(parts[1:])}"
        if key in ALLOWED_TAGS:
            return key
    return None


_SFX_RUN = re.compile(r"(?:\s*<\|sfx:[a-z]+\|>\s*)+")
_PUNCT = ",.;:!?"


def drop_sound_tags(text: str) -> str:
    """For a voice that cannot make the sound: every sound-effect tag goes and NO written sound is left (no "Haha", no "Ahem"). The text around it is tidied: one space between
    words, none before a comma or a full stop, no doubled comma or full stop, so "Well, <|sfx:sigh|> I suppose." is "Well, I suppose." A run of tags in a row goes as one.
    Emotion, style and prosody tags are left exactly as they are (the voice's direction comes from them)."""
    out, i = "", 0
    for m in _SFX_RUN.finditer(text):
        out += text[i:m.start()]
        i = m.end()                                       # (the run already holds the spaces around the tags)
        left, right = out[-1:], text[i:i + 1]
        if not left or not right:
            joiner = ""
        elif right in _PUNCT + ")":
            if left == right or (left == "," and right in _PUNCT):
                out = out[:-1]                            # "Wait, <tag>, fine" keeps one comma
            joiner = ""
        else:
            joiner = " "
        out += joiner
    out += text[i:]
    return out.strip()


def voice_uses_tags(model_key) -> bool:
    """True when the running voice understands the model's own tags (Higgs). An unknown voice counts as one that does, so nothing changes where nothing is known."""
    if str(model_key or "") == "inworld":
        return False                                          # Inworld's cloud voice (voice_inworld_cloud.py): it does not know Higgs's tags
    vm = VOICE_MODELS.get(str(model_key or ""))
    return True if vm is None else bool(vm.uses_tags)


def free_tags_for(model_key) -> str:
    """voice_engine.free_tags_of for a voice by its key; "instruct" for Inworld's cloud voice, which takes the words in brackets (voice_inworld_cloud.inworld_parts)."""
    key = str(model_key or "")
    return "instruct" if key == "inworld" else free_tags_of(VOICE_MODELS.get(key))


def voice_sounds(model_key):
    """What convert_tags does with a sound tag for this voice: True writes the sound after the tag (Higgs), "keep" leaves the tag for the voice to word itself (Fish Audio's brackets), False removes it."""
    vm = VOICE_MODELS.get(str(model_key or ""))
    if vm is not None and vm.brackets:
        return "keep"
    return voice_uses_tags(model_key)


def convert_for(model_key, text: str) -> tuple:
    """convert_tags as the voice `model_key` needs it: (text for the engine, tags removed)."""
    return convert_tags(text, sounds=voice_sounds(model_key), free=free_tags_for(model_key))


def nothing_to_say(model_key, converted: str, dropped: list) -> bool:
    """A converted line left with no words (only sounds or tags), to be answered with silence."""
    if str(model_key or "") == "inworld":          # a custom tag is an instruction there, not words; a sound such as "[laughs]" is made
        converted = FREE_TAG.sub(lambda m: m.group(0) if is_sound(free_words(m.group(1))) else "", converted)
    if has_words(converted):
        return False
    return not voice_uses_tags(model_key) or bool(dropped and not _ANY_PIPE_TAG.search(converted))


_WORD = re.compile(r"[^\W_]+(?:['’][^\W_]+)*")


def count_words(text: str) -> int:
    """How many spoken words a line has (tags left out). Counted when the line arrives, for the voice's Speeds page: only the number is kept, never the words."""
    return len(_WORD.findall(_ANY_PIPE_TAG.sub(" ", re.sub(r"\[[^\]]*\]", " ", text or ""))))


# Why a voice line was not made (2026-12-03, the voice's Speeds page): a short key saved with the line, from what really happened (the error the line got). Never guessed:
# an error that fits none of these is saved as "other" with its own message. The words the page shows for each are speed_record.VOICE_LINE_REASONS.
LINE_REASONS = ("stuck", "queue", "timeout", "stopped", "unreachable", "unfinished", "no_words", "partway")


def line_reason(error: str, exc: Optional[BaseException] = None) -> str:
    """The LINE_REASONS key for a line that failed with `error` (the player-readable message it got) and, when known, the exception that carried it."""
    msg = str(error or "").lower()
    status = getattr(exc, "status", None)
    if error == STALE:
        return "queue"
    if isinstance(exc, (asyncio.TimeoutError, TimeoutError)) or status == 504 or "too long" in msg or "timed out" in msg:
        return "timeout"
    if isinstance(exc, (EngineBusy, EngineRefusedBusy)) or "busy" in msg:
        return "stuck"
    if "words" in msg or isinstance(exc, NeedsWords) or error == NEEDS_WORDS:
        return "no_words"
    if "stopped answering" in msg or "didn't answer" in msg or "can't reach" in msg or "turned on" in msg:
        return "unreachable"
    if "isn't running" in msg or "isn't ready" in msg or "starting it again" in msg or "stopped" in msg or "not running" in msg:
        return "stopped"
    if "couldn't finish" in msg or "ran out" in msg or "out of memory" in msg:
        return "unfinished"
    return "other"


def has_words(text: str) -> bool:
    return re.search(r"[A-Za-z0-9\u00C0-\uFFFF]", _ANY_PIPE_TAG.sub("", text or "")) is not None


def convert_tags(text: str, sounds: bool = True, free: str = "keep") -> tuple:
    """(text for the engine, tags removed). Only the 43 tags the model knows pass: an unknown one would be read out loud, so it is removed. A
    sound-effect tag gets its written sound straight after it (`sounds` False, for a voice that cannot make the sound: the tag goes and nothing is written, see
    drop_sound_tags). SkyrimNet's bracket spelling is turned into the engine's spelling.
    `free`: what the voice does with a free-form tag (free_tags_for): "keep" leaves words in brackets as they came, "remove" takes them out, "direct" hands each one on as
    <|say:words|> for the engine's device to turn into a direction (sounds like "[laughs]" stay in the line), "instruct" leaves them all, hyphenated ones too, for Inworld, and turns a sound tag into Inworld's sound."""
    dropped: list = []

    def keep(m: "re.Match") -> str:
        key = f"{m.group(1).lower()}:{m.group(2).lower()}"
        if key in ALLOWED_TAGS:
            return f"<|{key}|>"
        dropped.append(m.group(0))
        return ""

    text = _NATIVE_TAG.sub(keep, text)
    text = _BRACKET_TAG.sub(keep, text)

    def shaped(m: "re.Match") -> str:              # a garbled tag: kept when a real tag can be read from it ("[prosody-speed-slow]"), else removed
        key = mapped_tag(m.group(1))
        if key:
            return f"<|{key}|>"
        if free != "keep" and is_free_tag(m.group(1)):          # "[half-whispering]": dealt with below, with the other free-form tags
            return m.group(0)
        dropped.append(m.group(0))
        return ""

    text = TAG_SHAPED.sub(shaped, text)

    def leftover(m: "re.Match") -> str:             # anything else shaped like a tag (odd spelling, no colon) isn't the model's, so it isn't spoken
        if m.group(0)[2:-2] in ALLOWED_TAGS:
            return m.group(0)
        dropped.append(m.group(0))
        return ""

    text = _ANY_PIPE_TAG.sub(leftover, text)
    if free == "direct":
        def say(m: "re.Match") -> str:
            words = free_words(m.group(1)) if is_free_tag(m.group(1)) else ""
            return f"<|say:{words}|>" if words and not is_sound(words) else m.group(0)
        text = FREE_TAG.sub(say, text)
    if free in ("direct", "remove"):
        text = drop_free_tags(text, keep_sounds=free == "direct", dropped=dropped)
    if free == "instruct":
        text = inworld_sounds(text)                              # (a sound Inworld has no tag for is removed below)
    if sounds == "keep":                           # the sound tags stay as they are (Fish Audio words them itself: voice_engine.bracket_line)
        return re.sub(r"[ \t]{2,}", " ", text).strip(), dropped
    if not sounds:
        return re.sub(r"[ \t]{2,}", " ", drop_sound_tags(text)).strip(), dropped
    out, i = [], 0
    for m in re.finditer(r"<\|sfx:([a-z]+)\|>", text):
        out.append(text[i:m.end()])
        i = m.end()
        if not text[i:i + 1].isalnum():            # no written sound follows at once: add it (dropping spaces between the tag and the next word)
            rest = text[i:]
            stripped = rest.lstrip(" ")
            out.append(SFX[m.group(1)])
            if stripped[:1].isalnum():
                out.append(" ")
            i += len(rest) - len(stripped)
    out.append(text[i:])
    return re.sub(r"[ \t]{2,}", " ", "".join(out)).strip(), dropped


def expected_seconds(text: str) -> float:
    """About how long a line should take to say, from its words (the model's tags aren't words)."""
    tags = [(m.group(1).lower(), m.group(2).lower()) for m in _NATIVE_TAG.finditer(text)]
    plain = _ANY_PIPE_TAG.sub(" ", text)
    seconds = SECONDS_PER_WORD * len(re.findall(r"[A-Za-z0-9']+", plain))
    if ("prosody", "speed_very_slow") in tags:
        seconds *= 1.6
    elif ("prosody", "speed_slow") in tags:
        seconds *= 1.3
    return seconds + 0.7 * tags.count(("prosody", "pause")) + 1.5 * tags.count(("prosody", "long_pause")) + 0.6 * sum(1 for k, _ in tags if k == "sfx")


def cap_seconds(text: str) -> float:
    return max(CAP_MIN_SECONDS, CAP_FACTOR * expected_seconds(text) + CAP_EXTRA_SECONDS)


def wav_seconds(data: bytes) -> Optional[float]:
    try:
        with wave.open(io.BytesIO(data), "rb") as w:
            return w.getnframes() / float(w.getframerate())
    except (wave.Error, EOFError, ZeroDivisionError, RuntimeError):
        return None


def cut_wav(data: bytes, seconds: float, fade: float = FADE_SECONDS) -> bytes:
    """The first `seconds` of a 16-bit WAV, with a short fade-out so the cut doesn't click."""
    with wave.open(io.BytesIO(data), "rb") as w:
        ch, width, rate = w.getnchannels(), w.getsampwidth(), w.getframerate()
        frames = w.readframes(int(seconds * rate))
    return _pack_cut(ch, width, rate, frames, fade)


def wav_file_seconds(path) -> Optional[float]:
    try:
        with wave.open(str(path), "rb") as w:
            return w.getnframes() / float(w.getframerate())
    except (wave.Error, EOFError, ZeroDivisionError, OSError, RuntimeError):
        return None


def cut_wav_file(path, seconds: float, fade: float = FADE_SECONDS) -> None:
    """`cut_wav` for a file on disk (a line relayed from another device): only the part that is kept is ever read into memory."""
    with wave.open(str(path), "rb") as w:
        ch, width, rate = w.getnchannels(), w.getsampwidth(), w.getframerate()
        frames = w.readframes(int(seconds * rate))
    out = _pack_cut(ch, width, rate, frames, fade)
    tmp = Path(str(path) + ".cut")
    tmp.write_bytes(out)
    os.replace(tmp, path)


def _pack_cut(ch: int, width: int, rate: int, frames: bytes, fade: float) -> bytes:
    if width == 2:
        n = len(frames) // 2
        samples = list(struct.unpack(f"<{n}h", frames[: n * 2]))
        fade_n = min(n // ch, int(fade * rate)) * ch
        for i in range(fade_n):
            k = n - fade_n + i
            samples[k] = int(samples[k] * (1 - i / max(1, fade_n)))
        frames = struct.pack(f"<{n}h", *samples)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as out:
        out.setnchannels(ch)
        out.setsampwidth(width)
        out.setframerate(rate)
        out.writeframes(frames)
    return buf.getvalue()


def quiet_wav(seconds: float = PING_CLIP_SECONDS, rate: int = 24000) -> bytes:
    """A short valid clip of silence (the answer to SkyrimNet's health check: no engine involved)."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * int(rate * seconds))
    return buf.getvalue()


def strip_control_tags(text: str) -> str:
    return re.sub(r"[ \t]{2,}", " ", _ANY_PIPE_TAG.sub("", text)).strip()


def _fixed_seed(value) -> Optional[int]:
    """A seed to pass on, or None for "random" (SkyrimNet sends 4294967295 for that)."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 0 or value >= RANDOM_SEED:
        return None
    return value


def is_health_check(parsed: dict) -> bool:
    """SkyrimNet's health check: the text `ping.` with a voice-sample entry that has no file (an empty path)."""
    return re.fullmatch(r"\s*ping\s*[.!]?\s*", parsed.get("text") or "", re.I) is not None and not parsed.get("ref")


# ---------------------------------------------------------------------------------------------------------------------------------
# Voice samples: SkyrimNet already uploads 24 kHz mono 16-bit WAV (it converts the game's files itself); anything else is brought to that or refused
# ---------------------------------------------------------------------------------------------------------------------------------
# ---------------------------------------------------------------------------------------------------------------------------------
# The queue: arrival order, one at a time, nothing dropped silently, a stale line gets an immediate clean error
# ---------------------------------------------------------------------------------------------------------------------------------
class LineQueue:
    """First come, first served (asyncio's semaphore wakes waiters in order). `waiting` is how many lines are in the line for the engine."""

    def __init__(self, parallelism: int = ENGINE_PARALLELISM):
        self._sem = asyncio.Semaphore(parallelism)
        self.waiting = 0
        self.parallelism = parallelism
        self.active = 0                    # lines holding a turn now
        self.last_real_end: Optional[float] = None   # time.monotonic() when a real line last finished (not a preparation): background voice work leaves a short gap after it
        self._debt = 0                     # turns to swallow when they are given back (after the number of lines at once went down)

    def resize(self, n: int) -> None:
        """The engine's own number of lines at once changed (the second Breeze engine makes several): more room opens at once; fewer takes effect as running lines finish."""
        n = max(1, int(n))
        delta, self.parallelism = n - self.parallelism, n
        if delta > 0:
            pay = min(self._debt, delta)
            self._debt -= pay
            for _ in range(delta - pay):
                self._sem.release()
        elif delta < 0:
            self._debt += -delta

    async def turn(self, stale_after: float, arrived: float) -> float:
        """Wait for this line's turn. Returns the seconds it waited, or raises EngineBusy (STALE) if it waited past `stale_after`."""
        self.waiting += 1
        try:
            remaining = stale_after - (time.time() - arrived)
            if remaining <= 0:
                raise EngineBusy(STALE)
            try:
                await asyncio.wait_for(self._sem.acquire(), timeout=remaining)
            except asyncio.TimeoutError:
                raise EngineBusy(STALE)
        finally:
            self.waiting -= 1
        self.active += 1
        return time.time() - arrived

    def release(self, real: bool = True) -> None:
        self.active = max(0, self.active - 1)
        if real:
            self.last_real_end = time.monotonic()
        if self._debt:
            self._debt -= 1
            return
        self._sem.release()

    @property
    def idle(self) -> bool:
        """True when no line is being made and none is waiting."""
        return self.active == 0 and self.waiting == 0


# ---------------------------------------------------------------------------------------------------------------------------------
# Breeze and Qwen3-TTS: the first line of each voice pays for its clip (the engine prepares a clip the first time it sees it). One tiny line per clip, spoken in the background
# while nothing else is waiting, makes that first real line as fast as the rest. The sound is thrown away. Higgs and Chatterbox are left as they are.
# ---------------------------------------------------------------------------------------------------------------------------------
PREPARE_WORD = "Hm."
PREPARE_MODELS = {"breeze": ("Hm.", BREEZE_VOICE_SLOTS, 0.0), "qwen3tts": ("Hm.", 128, 300.0), "fish": ("Hm.", 128, 0.0)}       # {model key: (the word spoken, the clips the engine keeps prepared (voice_engine.py: the cache slots of that row), keep seconds)}
# Keep seconds: with this few slots a new voice's preparation pushes the oldest prepared clip out of the engine. When every slot is taken, a voice that is not prepared yet is left to
# its first real line unless the oldest prepared clip has not been used for this long (a scene's characters talk within it), so a 5th character never pushes out the 4 of the scene in progress.
PREPARE_SLOTS = BREEZE_VOICE_SLOTS  # the most clips any model keeps prepared (Breeze); `slots()` gives the number for the model running now
OLD_COURIER_SLOTS = {"breeze": 128, "qwen3tts": 4, "fish": 4}          # what a Courier that doesn't say (`voiceSlots`) really keeps
PREPARE_RETRY_SECONDS = 2.0        # when a real line is being made: look again in this long
PREPARE_TRIES = 15                 # ...this many times, then leave that voice to its first real line
PREPARE_SECONDS = 20.0             # the longest one preparation may take
PREPARE_START_DELAY = 3.0          # after a start: the first real line goes first


# A voice SkyrimNet registers has a clip and never its words. For the voices that need them (Qwen3-TTS, Breeze) the words are worked out at registration, in the background
# (a throw-away short line makes the engine on the device that runs the voice do it, here or on a Courier device); a line that arrives meanwhile waits for them.
WORDS_WAIT_SECONDS = 30.0          # the longest a line waits for its voice's words
WORDS_STEP_SECONDS = 90.0          # the longest the words step itself may take (the engine's own limits are 60 s to load the model and 60 s to read the clip)
WORDS_REFUSE_SECONDS = 30.0        # after the words could not be worked out: lines for that voice are refused from memory for this long, without bothering the engine


WORDS_MEMORY_KEEP = 3000           # sounds whose words are remembered (the oldest are forgotten first)
WORDS_ASK_SECONDS = 3.0            # the longest SkyrimNet's delete waits for another device to say a voice's words


class WordsMemory:
    """`words-by-sound.json` beside the registry: the words of every clip SkyrimNet registered, by the sound's own fingerprint (sha-256 of the bytes it sent), so the same
    sound never needs them worked out again, even after SkyrimNet deletes the voice (its words file goes with the clip) and registers it once more."""

    def __init__(self, path_fn: Callable[[], Path]):
        self.path_fn = path_fn

    def _all(self) -> dict:
        try:
            d = json.loads(Path(self.path_fn()).read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save(self, d: dict) -> None:
        try:
            path = Path(self.path_fn())
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(path.name + ".part")
            tmp.write_text(readable_json.text(d), encoding="utf-8")
            os.replace(tmp, path)
        except OSError:
            pass

    def get(self, sha: str) -> Optional[dict]:
        """{"words", "typed", "voice"} for that sound, or None."""
        row = self._all().get(sha or "")
        return row if isinstance(row, dict) and isinstance(row.get("words"), str) and row["words"] else None

    def put(self, sha: str, voice: str, words: str, typed: bool = False) -> None:
        """Remember a sound's words; no words forgets it."""
        if not sha:
            return
        d = self._all()
        d.pop(sha, None)
        if words:
            d[sha] = {"voice": voice, "words": words, "typed": bool(typed)}
        while len(d) > WORDS_MEMORY_KEEP:
            d.pop(next(iter(d)))
        self._save(d)

    def had_another_sound(self, voice: str, sha: str) -> bool:
        """Words are remembered for this voice's name, but none for this sound."""
        d = self._all()
        return sha not in d and any(isinstance(r, dict) and r.get("voice") == voice for r in d.values())


class ClipPreparer:
    def __init__(self, service: "VoiceService"):
        self.service = service
        self.done: dict = {}               # {voice key: fingerprint of the clip and words prepared}; oldest first, at most the model's slots
        self.used: dict = {}               # {voice key: when it was last prepared or spoken}
        self.pending: dict = {}            # {voice key: [voice, ref, tries]}; newest last, at most the model's slots
        self._proc = None                  # the engine process `done` belongs to (a restart empties it)
        self._task = None
        self._not_before = 0.0
        self.hold_fn: Callable[[], Optional[str]] = lambda: None          # the game says it is talking or fighting: clips wait (quiet_moment.game_reason)
        self.turn_fn: Callable[[str], str] = lambda key: "go"             # pinned voices first (ready_voices.ReadyVoices.turn_for): "go", "wait" or "skip"
        self.kept_fn: Callable[[str], bool] = lambda key: False           # is this voice pinned (or the player's own)
        self.spoken_listeners: list = []                                  # (key) -> None: a real line was made with this voice, wherever it runs

    def _local(self):
        eng = self.service.engine
        if getattr(eng, "location", "this") != "this":
            return None
        return getattr(eng, "local", eng)

    def _model(self) -> str:
        try:
            return str(self.service.engine.status().get("model") or "")
        except Exception:
            return ""

    def slots(self) -> int:
        """How many prepared clips the engine running now keeps: never queue or remember more than that, or the first ones are pushed out before they are used."""
        return PREPARE_MODELS.get(self._model(), (PREPARE_WORD, PREPARE_SLOTS, 0.0))[1]

    def word(self) -> str:
        return PREPARE_MODELS.get(self._model(), (PREPARE_WORD, PREPARE_SLOTS, 0.0))[0]

    def _would_push_out_a_live_clip(self, key: str) -> bool:
        """True when preparing `key` now would push out a clip prepared or used within the keep time (every slot taken, `key` not one of them)."""
        keep = PREPARE_MODELS.get(self._model(), (PREPARE_WORD, PREPARE_SLOTS, 0.0))[2]
        if keep <= 0 or key in self.done or len(self.done) < self.slots() or self.kept_fn(key):          # (a pinned voice always goes back in)
            return False
        oldest = min((self.used.get(k, 0.0) for k in self.done), default=0.0)
        return time.time() - oldest < keep

    def applies(self) -> bool:
        try:
            st = self.service.engine.status()
            return self._local() is not None and st.get("model") in PREPARE_MODELS and bool(st.get("ready"))
        except Exception:
            return False

    def _sync(self) -> None:
        proc = getattr(self._local(), "proc", None)
        if proc is not self._proc:
            self._proc = proc
            self.done.clear()
            self.used.clear()

    def _fingerprint(self, key: str, ref: Optional[bytes]) -> str:
        clips = getattr(self._local(), "clips", None)
        clip = (clips.current_clip(key) if clips is not None else None) or ref or b""
        words = clips.words_for(key) if clips is not None else ""
        return hashlib.sha256(clip).hexdigest()[:16] + "|" + (words or "")

    def forget(self, key: str) -> None:
        """The voice's clip or words changed: what was prepared with the old ones no longer counts (Ready voices then sees it as not ready, and it is prepared again)."""
        self.done.pop(key, None)
        self.used.pop(key, None)

    def _remember(self, key: str, ref: Optional[bytes]) -> None:
        """This clip is prepared in the engine now (newest last); the oldest beyond the engine's slots is forgotten, as the engine forgets it."""
        self.done.pop(key, None)
        self.done[key] = self._fingerprint(key, ref)
        self.used[key] = time.time()
        while len(self.done) > self.slots():
            self.done.pop(next(iter(self.done)))

    def note_spoken(self, voice: Optional[str], ref: Optional[bytes]) -> None:
        """A real line was made with this voice's clip, so the engine has prepared it."""
        key = voice_key(voice or "")
        if not key:
            return
        for fn in list(self.spoken_listeners):
            try:
                fn(key)
            except Exception:
                pass
        if not self.applies():
            return
        self._sync()
        self.pending.pop(key, None)
        self._remember(key, ref)

    def request(self, voice: Optional[str], ref: Optional[bytes] = None, delay: float = 0.0) -> None:
        """A clip became known for `voice` (`ref`: the sample SkyrimNet sent, when that is where it came from): prepare it in the background, once."""
        try:
            key = voice_key(voice or "")
            if not key or not self.applies():
                return
            loop = asyncio.get_running_loop()
            self._sync()
            if ref is not None:
                try:
                    ref = prepare_reference(ref)
                except Exception:
                    return
            if self.done.get(key) == self._fingerprint(key, ref):
                return
            self.pending.pop(key, None)
            self.pending[key] = [voice, ref, 0]
            while len(self.pending) > self.slots():
                self.pending.pop(next(iter(self.pending)))
            self._not_before = max(self._not_before, time.time() + delay)
            if self._task is None or self._task.done():
                self._task = loop.create_task(self._work())
        except Exception:
            return

    def prepare_saved(self) -> None:
        """The voice has started: prepare the clips already saved here, the newest first, one at a time."""
        try:
            local = self._local()
            clips = getattr(local, "clips", None)
            if clips is None or not self.applies():
                return
            theirs = set(getattr(local, "recent_voices", lambda: [])() or [])        # the last-used voices: the engine makes those ready again itself, newest first (VoiceEngine._rewarm)
            stamp = {}
            for src in (clips._yours(), clips._kept()):
                for key, path in src.items():
                    try:
                        stamp[key] = max(stamp.get(key, 0.0), path.stat().st_mtime)
                    except OSError:
                        stamp.setdefault(key, 0.0)
            room = max(0, self.slots() - len(theirs))
            for key in sorted((k for k in stamp if k not in theirs), key=stamp.get)[-room:] if room else []:
                self.request(key, None, PREPARE_START_DELAY)
        except Exception:
            return

    async def _work(self) -> None:
        try:
            while self.pending:
                wait = self._not_before - time.time()
                if wait > 0:
                    await asyncio.sleep(wait)
                if not self.applies():
                    self.pending.clear()
                    return
                if self.hold_fn():                       # (not one of the tries: it can be a long fight)
                    await asyncio.sleep(PREPARE_RETRY_SECONDS)
                    continue
                self._sync()
                key = next(reversed(self.pending))
                item = self.pending[key]
                turn = self.turn_fn(key)
                if turn == "skip":                       # (the pinned voices take every place: this one's first real line does its own work)
                    self.pending.pop(key, None)
                    continue
                if turn == "wait":
                    await asyncio.sleep(PREPARE_RETRY_SECONDS)
                    continue
                if not self.service.queue.idle:
                    item[2] += 1
                    if item[2] >= PREPARE_TRIES:
                        self.pending.pop(key, None)
                    else:
                        await asyncio.sleep(PREPARE_RETRY_SECONDS)
                    continue
                self.pending.pop(key, None)
                if self._would_push_out_a_live_clip(key):
                    continue                             # (every slot is in use by a scene in progress: this voice's first real line does its own work, as before)
                await self._one(key, item[0], item[1])
        except asyncio.CancelledError:
            raise
        except Exception:
            self.pending.clear()

    async def _one(self, key: str, voice: Optional[str], ref: Optional[bytes]) -> bool:
        svc = self.service
        try:
            await svc.queue.turn(1.0, time.time())
        except EngineBusy:
            return False
        again = key in self.done                     # (spoken again to stay among the newest: nothing to say in the log)
        began = time.time()
        try:
            try:
                await asyncio.wait_for(svc.engine.synthesize(self.word(), ref, busy_timeout_ms=1, timeout=PREPARE_SECONDS, voice=voice), PREPARE_SECONDS)
            finally:
                svc.queue.release(real=False)
        except Exception:
            return False                             # quietly: the first real line then does the work, as before
        if not self.applies():
            return False
        self._sync()
        self._remember(key, ref)
        if not again:
            svc.log(f"Prepared the voice clip for {key} in {time.time() - began:.1f} s.")
        return True


class ReadySide:
    """Ready voices' face on the voice (ready_voices.ReadyVoices.side). On this PC it goes through the ClipPreparer (the same one-word preparation, the same record of what the
    engine holds); on a Courier PC the word is sent by voice name and the Courier speaks it with its own clip (no Courier change: the line is an ordinary one, thrown away).
    `copies` (ready_voices.PreparedCopies) keeps each prepared clip and its words on disk."""

    def __init__(self, service: "VoiceService", copies=None, log=lambda m: None):
        self.service, self.copies = service, copies
        import background_gate
        self.gate = background_gate.BackgroundGate(self.card_load, lambda: self.service.queue.last_real_end, log=log)    # background voice work waits for a quiet card
        self._remote_done: dict = {}       # on a Courier PC: {voice key: (when made ready, checksum of the SkyrimNet clip registered for it then)} (oldest first, at most its slots)
        self._remote_who = None            # (pc, model) the record above belongs to
        service.replaced_listeners.append(lambda key: self._remote_done.pop(key, None))          # a new sound or words for a voice: made ready again
        getattr(service.prep, "spoken_listeners", []).append(self._note_remote_line)

    def _note_remote_line(self, key: str) -> None:
        """A real line on another device: its engine holds this voice as the newest now, and may have let the oldest go."""
        model = self._remote_model()
        if model:
            self._remember_remote(key, model)

    def _remember_remote(self, key: str, model: str) -> None:
        self._remote_done.pop(key, None)
        self._remote_done[key] = (time.time(), self._enrolled_sha(key))
        while len(self._remote_done) > self._remote_slots(model):
            self._remote_done.pop(next(iter(self._remote_done)))

    def _remote_slots(self, model: str) -> int:
        """The places the voice on the other device really has: it says (`voiceSlots`); an older Courier does not."""
        try:
            said = self.service.engine.status().get("voiceSlots")
        except Exception:
            said = None
        return said if isinstance(said, int) and not isinstance(said, bool) and said > 0 else OLD_COURIER_SLOTS.get(model, 4)

    def _enrolled_sha(self, key: str):
        """The checksum of the clip SkyrimNet registered for that voice (None for one it didn't): a voice made ready with another sound under the same name is not ready."""
        return (self.service.enrolled().get(key) or {}).get("sha")

    def _remote_model(self) -> str:
        eng = self.service.engine
        if getattr(eng, "location", "this") == "this":
            return ""
        try:
            st = eng.status()
        except Exception:
            return ""
        model = str(st.get("model") or "")
        if not st.get("ready") or model not in PREPARE_MODELS:
            if st.get("state") not in (None, "ready"):
                self._remote_who = None          # (it stopped or is starting again: what it held is gone)
            return ""
        who = (st.get("pc"), model)
        if who != self._remote_who:
            self._remote_who, self._remote_done = who, {}
        return model

    def applies(self) -> bool:
        return self.service.prep.applies() or bool(self._remote_model())

    def ready(self) -> bool:
        return self.applies()

    def slots(self) -> int:
        model = self._remote_model()
        if model:
            return self._remote_slots(model)
        return self.service.prep.slots() if self.service.prep.applies() else 0

    def in_memory(self) -> list:
        if self._remote_model():
            if not self._remote_done:
                return []
            reg = self.service.enrolled()
            return [k for k, (_, sha) in self._remote_done.items() if sha == (reg.get(k) or {}).get("sha")]
        prep = self.service.prep
        if not prep.applies():
            return []
        prep._sync()
        return list(prep.done)

    def busy(self) -> bool:
        return not self.service.queue.idle

    def card_load(self):
        """The card that runs the voice: {"busy", "free_mb"} or None (can't be measured). This PC: the NVML reader; a Courier device: the card figures it already reports."""
        import background_gate
        eng = self.service.engine
        if getattr(eng, "location", "this") == "this":
            return background_gate.read_local_card()
        try:
            return background_gate.card_from_report(eng.remote._remote().report)
        except Exception:
            return None

    def _clips(self):
        return getattr(self.service.prep._local(), "clips", None)

    def forget_ready(self) -> None:
        """The game has started: what another device was holding is asked for again (its voice may have restarted since). This PC's record follows its own engine."""
        self._remote_done.clear()

    def registered(self) -> list:
        """Every voice there is a registration or a kept copy for (Ready voices finds the player's own among them)."""
        names = set(self.service.enrolled())
        if self.copies is not None:
            names.update(self.copies.keys())
        return sorted(names)

    def has_clip(self, key: str) -> bool:
        if self._remote_model():
            return True                    # (the Courier PC has its own clips: a voice it has no clip for fails once and is tried again later)
        clips = self._clips()
        return clips is not None and (clips.current_clip(key) is not None or (self.copies is not None and self.copies.has(key)))

    async def prepare(self, key: str) -> bool:
        model = self._remote_model()
        if model:
            return await self._prepare_remote(key, model)
        prep, clips = self.service.prep, self._clips()
        if clips is None or not prep.applies() or prep._would_push_out_a_live_clip(key):
            return False
        clip = clips.current_clip(key)
        copy = self.copies.load(key) if self.copies is not None else None
        if clip is None and copy is not None and clips.keep_skyrimnet(key, copy[0]):          # not sent this session and no clip here: the copy kept in ready-voices/
            if copy[1]:
                clips.save_auto_words(key, copy[0], copy[1])
            clip = clips.current_clip(key)
        if clip is None:
            return False
        if await prep._one(key, key, clip) is False or key not in prep.done:
            return False
        if self.copies is not None and (copy is None or copy[0] != clip):
            await asyncio.to_thread(self.copies.save, key, clip, clips.words_for(key) or "")
        return True

    async def _prepare_remote(self, key: str, model: str) -> bool:
        svc = self.service
        try:
            await svc.queue.turn(1.0, time.time())
        except EngineBusy:
            return False
        try:
            try:
                res = await asyncio.wait_for(svc.engine.synthesize(PREPARE_MODELS[model][0], None, busy_timeout_ms=1, timeout=PREPARE_SECONDS, voice=key), PREPARE_SECONDS + 5)
            finally:
                svc.queue.release(real=False)
        except Exception:
            return False
        path = getattr(res, "path", None)
        if path:
            try:
                Path(path).unlink(missing_ok=True)
            except OSError:
                pass
        if self._remote_model() != model:
            return False
        self._remember_remote(key, model)
        return True


def _line_args(fn) -> int:
    """How many arguments the `on_line` callback takes: 2 (seconds, worked), 4 (and the waiting and speaking times) or 6 (and the seconds of sound and the characters)."""
    try:
        n = len(inspect.signature(fn).parameters)
    except (TypeError, ValueError):
        return 2
    return 6 if n >= 6 else 4 if n >= 4 else 2


@dataclass
class Job:
    event_id: str
    text: str
    arrived: float
    done: asyncio.Event = field(default_factory=asyncio.Event)
    result_path: Optional[str] = None
    error: str = ""
    size: int = 0
    route: str = ""                  # which of SkyrimNet's engines asked (for the log line)
    asked: Optional[str] = None      # the Model name SkyrimNet asked for (OpenAI-Compatible only)
    voice: Optional[str] = None
    task: Optional[asyncio.Task] = field(default=None, repr=False)      # the line being made (stopped when SkyrimNet hangs up on it)
    given_up: bool = False           # SkyrimNet hung up before it was ready: stopped, and not a fault of the voice
    waited: Optional[float] = None   # seconds the line stood in the queue before the engine took it (None: it never got its turn)
    spoke: Optional[float] = None    # seconds the engine spent on it (None: it never started, or failed before finishing)
    audio: Optional[float] = None    # seconds of sound the engine made for it (the engine's own figure, else the length of the file)
    chars: Optional[int] = None      # characters of the line it was given to speak
    pause: float = 0.0               # seconds the line waited for its voice's words to be worked out (not counted against it going stale)
    clip_facts: str = ""             # what the clip that came with this request says about itself (format, channels, rate, bits, length), for the log of a refused line
    words: Optional[int] = None      # how many words the line has (counted when it arrived; the words themselves are never kept)
    reason: str = ""                 # why it was not made (a LINE_REASONS key, or "other"), from the error it got
    new_voice: Optional[bool] = None  # the first line of its voice since the engine started (known only for an engine on this PC)
    started: Optional[float] = None  # when the engine took it (None: it never got its turn)
    heard: str = field(default="", repr=False)          # the words as SkyrimNet sent them, ONLY to find who said them in SkyrimNet's log (skyrimnet_speakers.py); never saved
    spoken_by: str = ""              # with voice backups: the place that made it ("this", a device's id or "inworld"), and
    spoken_why: str = ""             # why the first place did not, when a later one did


GAME_SOUND_MAX_BYTES = 6 * 1024 * 1024          # a game line's sound handed to Quick Test's Recent lines at most (recent_lines.AUDIO_MAX_BYTES caps the whole line)


def voice_line_row(*, arrived: float, mode: str, voice: Optional[str], words: Optional[int], waited: Optional[float], made: Optional[float], audio: Optional[float],
                   chars: Optional[int], first_sound: Optional[float], error: str, reason: str, skipped: bool, new_voice: Optional[bool], dry: Optional[int],
                   who: Optional[str] = None, place: Optional[str] = None) -> dict:
    """THE one saved record of a voice line (2026-12-03, the voice's Speeds page), the same for Standard and Streaming, local and through a Courier: names, numbers and times
    only, never the words. `result` is played, skipped (SkyrimNet hung up) or not_made (with `reason` and the message the line got in `said`)."""
    result = "skipped" if skipped else ("not_made" if error else "played")
    return {"seconds": max(0.0, time.time() - arrived), "ok": result == "played", "waited": waited, "spoke": made, "audio": audio if result == "played" else None, "chars": chars,
            "mode": mode, "first_chunk": first_sound, "voice": voice_key(voice or "") or None, "words": words, "result": result,
            "reason": (reason or "other") if result == "not_made" else None, "said": (str(error)[:300] if result == "not_made" else None),
            "new_voice": new_voice, "dry": dry if result == "played" else None, "who": who or None, "place": place or None}          # (who: the speaker's name from SkyrimNet's log, never the words; place: where the player was, from the Skyrim mod)


# ---------------------------------------------------------------------------------------------------------------------------------
# The service
# ---------------------------------------------------------------------------------------------------------------------------------
_FILE_WORDS = (".wav", ".mp3", ".flac", ".ogg", ".m4a")


def _looks_like_file_ref(v) -> Optional[str]:
    """The path inside a Gradio file reference (a bare string path, or {"path": ...}), else None."""
    if isinstance(v, dict) and isinstance(v.get("path"), str):
        return v["path"]
    if isinstance(v, str) and (v.lower().endswith(_FILE_WORDS) or "gradio_api/file=" in v):
        return v
    return None


# The order SkyrimNet 0.26.0 really sends (confirmed by a capture, 2026-10-02): a list of 30 slots, most of them empty (null). Used slots: 1 the text,
# 2 the language ("en-us"), 3 the voice sample (a file reference), 19 a decimal (4.5) and 27 a very large whole number that mean nothing here and are
# ignored, 20 top_p (0.8), 23 the temperature (0.800000011920929, a 32-bit 0.8), 26 the seed (-1 = random; the same as the 4294967295 a real
# session's log showed once it had been through a 32-bit field), 28 false. The real session's logged temperature and top_p are the values in
# slots 23 and 20; slot 19 is NOT the temperature, though it is the first decimal.
WIRE_MIN_SLOTS = 24
WIRE_TEXT, WIRE_LANGUAGE, WIRE_SAMPLE, WIRE_TOP_P, WIRE_TEMPERATURE, WIRE_SEED = 1, 2, 3, 20, 23, 26


def _slot(data, i):
    return data[i] if i < len(data) else None


def _parse_wire_layout(data: list) -> dict:
    ref = _looks_like_file_ref(data[WIRE_SAMPLE])
    t, p, lang, seed = _slot(data, WIRE_TEMPERATURE), _slot(data, WIRE_TOP_P), _slot(data, WIRE_LANGUAGE), _slot(data, WIRE_SEED)
    isnum = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    return {"text": data[WIRE_TEXT], "ref": ref, "temperature": float(t) if isnum(t) and 0 < t <= 2 else None,
            "top_p": float(p) if isnum(p) and 0 < p <= 1 else None, "seed": seed if isinstance(seed, int) and not isinstance(seed, bool) else None,
            "language": lang if isinstance(lang, str) and lang.strip() else None}


def parse_generate_data(data) -> dict:
    """Tell the values in SkyrimNet's "data" list apart by kind (a real session logged: text, the voice sample, language 'en-us', temperature 0.8,
    top_p 0.8, seed 4294967295). Returns {text, ref, temperature, top_p, seed, language}, or {} when there's no text to speak. The two decimals are
    told apart by their order (temperature first); a whole number is the seed; a short language code after the text is the language (read, not used)."""
    if not isinstance(data, list):
        return {}
    if len(data) >= WIRE_MIN_SLOTS and isinstance(data[WIRE_TEXT], str) and data[WIRE_TEXT].strip():
        return _parse_wire_layout(data)
    text, ref, temperature, top_p, seed, language = None, None, None, None, None, None
    for v in data:
        path = _looks_like_file_ref(v)
        if path is not None and ref is None:
            ref = path
        elif isinstance(v, str) and text is None and v.strip():
            text = v
        elif isinstance(v, str) and text is not None and language is None and re.fullmatch(r"[a-z]{2,3}([-_][a-z0-9]{2,8})?", v.strip(), re.I):
            language = v.strip()
        elif isinstance(v, float) and not isinstance(v, bool):
            if temperature is None and 0 < v <= 2:
                temperature = v
            elif top_p is None and 0 < v <= 1:
                top_p = v
        elif isinstance(v, int) and not isinstance(v, bool) and seed is None:
            seed = v
    return {"text": text, "ref": ref, "temperature": temperature, "top_p": top_p, "seed": seed, "language": language} if text else {}


_SPEECH_TEXT = ("input", "text", "prompt")
_SPEECH_REF = ("voice_ref", "reference_audio", "ref_audio", "speaker_audio", "voice_sample", "reference")
_SPEECH_VOICE = ("voice", "voice_id", "voice_name", "speaker")


def _bytes_of_sample(v) -> Optional[bytes]:
    """The sound in a request's reference field: {"type": "base64", "data": ...}, a base64 string or a `data:audio/...;base64,` address. Anything else: None."""
    if isinstance(v, dict):
        v = v.get("data") or v.get("audio") or v.get("base64")
    if not isinstance(v, str) or len(v) < 64:
        return None
    if v.startswith("data:") and "," in v:
        v = v.split(",", 1)[1]
    try:
        return base64.b64decode(v, validate=False) or None
    except Exception:
        return None


def language_code(value) -> Optional[str]:
    """'en-us' / 'zh_CN' / 'fr' -> 'en' / 'zh' / 'fr' (the first part, lower case); None for anything that is not a language code."""
    if not isinstance(value, str):
        return None
    m = re.fullmatch(r"([A-Za-z]{2,3})(?:[-_][A-Za-z0-9]{2,8})*", value.strip())
    return m.group(1).lower() if m else None


def language_problem(model_key: Optional[str], language, voice_name: str = "") -> Optional[str]:
    """A plain sentence when the running voice's own documentation says it cannot speak this language; None when it can, or when nothing is known (never a guess)."""
    code, speaks = language_code(language), VOICE_LANGUAGES.get(model_key or "")
    if not code or not speaks or code in speaks:
        return None
    names = [LANGUAGE_NAMES.get(c, c) for c in speaks]
    listed = ", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else names[0]
    if len(names) == 1:
        return WRONG_LANGUAGE_ONE.format(voice=voice_name or "This voice", speaks=listed)
    return WRONG_LANGUAGE.format(voice=voice_name or "This voice", language=LANGUAGE_NAMES.get(code, f"the language '{code}'"), speaks=listed)


# Classic use (Quick Switch never set up): the running voice answers the reserved name; only a Quick Switch user is told to choose a voice. multiproxy.py sets this to
# its own check; until it does (tests, a bare service) the strict answer holds.
quick_switch_in_use: Callable[[], bool] = lambda: True


def parse_speech_body(body: dict) -> tuple:
    """(parsed line, reference sound or None, voice name or None) out of an OpenAI-style speech request. Every field is optional but the text; unknown ones are ignored."""
    text = next((body[k] for k in _SPEECH_TEXT if isinstance(body.get(k), str) and body[k].strip()), None)
    if text is None:
        return {}, None, None
    isnum = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    t, p, seed = body.get("temperature"), body.get("top_p"), body.get("seed")
    ref = next((b for b in (_bytes_of_sample(body.get(k)) for k in _SPEECH_REF) if b), None)
    voice = next((body[k] for k in _SPEECH_VOICE if isinstance(body.get(k), str) and body[k].strip()), None)
    parsed = {"text": text, "ref": None, "temperature": float(t) if isnum(t) and 0 < t <= 2 else None, "top_p": float(p) if isnum(p) and 0 < p <= 1 else None,
              "seed": seed if isinstance(seed, int) and not isinstance(seed, bool) else None, "language": language_code(body.get("language"))}
    return parsed, ref, voice


# Quick Test and the game's prepared voices (quicktest_voice.py). Some voice programs keep the worked-out form of only so many voice clips (the numbers are the engine
# settings in voice_engine.py). While the game is talking, a Quick Test line in a voice that isn't one of those is only made when fewer than half the places are taken,
# so it can't push a game voice out.
CLIP_PLACES = {"breeze": BREEZE_VOICE_SLOTS, "qwen3tts": 128, "chatterbox": 4, "fish": 128}
GAME_TALKING_SECONDS = 600.0       # the game counts as talking this long after its last line
QUICK_POLL_SECONDS = 0.05
QUICK_PLACES_FULL = "All voice slots busy · The game is using all ready voices. Pick one the game already used, or try again later."          # Gemini's words (2026-12-04)


def route_label(route: str) -> str:
    """The way a line came in, as the log says it. "Inworld" is SkyrimNet's own engine style, not Inworld's cloud voice."""
    return "SkyrimNet's Inworld engine" if route == "Inworld" else route


SKYRIMNET_ENGINES = ("OpenAI-Compatible", "Inworld")          # the routes a real SkyrimNet line comes in on (Standard voice, Streaming voice)


TURNED_AWAY_GROUP_SECONDS = 10.0          # voice lines turned away while the voice is still starting: counted, and written as one line this long after the first


class VoiceService:
    def __init__(self, engine: VoiceEngine, work_dir_fn: Callable[[], Path], log: Callable[[str], None] = lambda m: None,
                 stale_after: float = STALE_AFTER_SECONDS):
        self.engine = engine
        self._work_dir_fn = work_dir_fn
        self.log = log
        self.stale_after = stale_after
        self.queue = LineQueue()
        self.prep = ClipPreparer(self)
        self._away: dict = {}                # {why: how many voice lines were turned away for it since the last grouped log line}
        self._away_handle = None
        self.words_tasks: dict = {}          # {voice key: the words step running for it}
        self.words_failed: dict = {}         # {voice key: when its words could not be worked out}
        self.words_memory = WordsMemory(lambda: Path(self._work_dir_fn()) / "words-by-sound.json")
        self.words_kept: set = set()         # voices whose registration got its words back from that memory
        self.jobs: dict = {}
        self.engine.waiting_fn = lambda: self.queue.waiting
        self.on_stream_line: Optional[Callable[..., None]] = None          # told about every streamed line (voice_inworld): seconds, worked, waited, spoke, audio, chars, first chunk
        self.on_line: Optional[Callable[[float, bool], None]] = None      # told (seconds from arrival to finished, worked or not) for every real line (never a health check)
        self.on_voice_line: Optional[Callable[[dict], None]] = None      # when set, told every game line's record (voice_line_row), skipped ones too, INSTEAD of on_line / on_stream_line
        self.on_talk: Callable[[], None] = lambda: None          # a game line (or the player's speech) is here: Automatic voices waits for quiet (quiet_moment.py)
        self.on_speech: Callable[[], None] = lambda: None        # the player's speech alone (game_activity.speech)
        self.on_game_sound: Optional[Callable[[str, Optional[str], Optional[bytes], Optional[str]], None]] = None          # Quick Test's Recent lines (recent_lines.py): a game line that played, (words as SkyrimNet sent them, voice, its WAV or None, who). Memory only
        self.game_voices: dict = {}      # {voice key: when a game line last used it}, oldest first (Quick Test lines are never put here)
        self.game_line_at = 0.0          # when the last game line was made (0: none since the start)
        self.game_lines: dict = {}       # {id: (arrived, the words as SkyrimNet sent them)}: game lines in progress right now (waiting for their turn or being made), for "Why is it quiet?" (quiet_line.py)
        self.last_line_at: Optional[float] = None          # when the last game line arrived (quiet_line.py: "Waiting on SkyrimNet" ends when one comes)
        self.unrecognised = 0
        self.place_fn = None                 # where the player is now, from the Skyrim mod (playthroughs.Playthroughs.current_place; set by multiproxy.py; None: no place)
        self.speakers = None                 # SkyrimNet's log, to say who is talking (skyrimnet_speakers.SpeakerLog; set by multiproxy.py; None: nobody is named)
        self.strength_for: Optional[Callable[[Optional[str]], int]] = None          # a speaker's name (or None) -> the line's emotion strength (VoiceEngine.strength_for; set by voice_wiring)
        self.engine_seen: Optional[tuple] = None          # (SkyrimNet's voice engine a real line last came through: "OpenAI-Compatible" or "Inworld", when): the Voice tab's Standard/Streaming check (voice_streaming.py)
        self.health_checks = 0
        self.runaway_cuts = 0
        self._failed: Optional[dict] = None             # lines that failed together, waiting to be written as one log line (see _note_failed)
        self._failed_timer = None
        self.asked_other: Optional[dict] = None        # {asked, answered}: SkyrimNet's Model name was not the running voice (the voice row says so)
        self.look_fn: Callable[[], None] = lambda: None  # SkyrimNet's voice blocklist is looked at before its registrations are read (voice_blocklist.py)
        self.enroll_hook: Optional[Callable] = None     # async (key, wav, words): keeps an enrolled clip where the voice runs when that is another device (voice_wiring.py)
        self.deleted_listeners: list = []              # (key) -> None: SkyrimNet deleted this voice (the other devices drop it too)
        self.replaced_listeners: list = []              # (key) -> None: a voice's clip or words changed, so what was made with the old ones goes (ReadySide)
        self.backups = None                             # the ordered list of voice places (voice_backups.Backups; set by voice_wiring; None or one place: as ever)
        self.on_spoken: Optional[Callable[[dict], None]] = None          # told about every game line: which place made it and why the first did not (never the words)

    # ---- voice backups (voice_backups.py) ----
    def covered(self) -> bool:
        return self.backups is not None and self.backups.has()

    def speaking_engine(self):
        """The engine the next line goes to: with backups, the first usable place's (None when no place can speak)."""
        if not self.covered():
            return self.engine
        place = self.backups.pick()
        return self.backups.engine_of(place) if place else None

    def tell_spoken(self, place: str, why: str, seconds: float, waited: Optional[float], error: str) -> None:
        if self.on_spoken is None:
            return
        try:
            self.on_spoken({"place": place or (self.backups.chain()[0] if self.backups is not None else ""), "why": why, "seconds": seconds, "waited": waited, "error": error})
        except Exception:                    # the view of it must never touch the line
            pass

    async def speak_covered(self, heard: str, text: str, ref, temperature, top_p, seed, voice, arrived: float, strength=None, asking=lambda place, why: None, tried: tuple = ()) -> tuple:
        """One line through the list of places, inside one deadline. (result, the words it was made from, place, why the first place did not)."""
        backups = self.backups

        async def attempt(place, engine, limit):
            say = convert_for(backups.model_key(place), heard)[0] if heard else text          # each place gets the tags its own voice model knows
            return await self._speak_with_retries(say if has_words(say) else text, ref, temperature, top_p, seed, int(limit * 1000), voice,
                                                  guidance_scale=strength, engine=engine, timeout=limit)
        (res, spoken), place, why = await backups.speak(arrived + voice_backups.LINE_DEADLINE, voice, attempt, asking, **({"tried": tried} if tried else {}))
        return res, spoken, place, why

    # ---- the voices SkyrimNet's OpenAI-Compatible engine registers ----
    @property
    def _enrolled_file(self) -> Path:
        return Path(self._work_dir_fn()) / "enrolled.json"

    def enrolled(self) -> dict:
        """{voice id: {title, sha, words}} (the registry kept beside the work files; never holds the sound itself)."""
        self.look_fn()
        try:
            d = json.loads(self._enrolled_file.read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save_enrolled(self, d: dict) -> None:
        self._enrolled_file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._enrolled_file.with_name("enrolled.json.part")
        tmp.write_text(readable_json.text(d), encoding="utf-8")
        os.replace(tmp, self._enrolled_file)

    async def enroll(self, title: str, data: bytes, words: str, note: str = "") -> str:
        """Register a voice: the clip is kept under the voice made from `title`, with its words. The same title with the same sound and words changes nothing; another
        sound for the same title replaces the old. `note`: what the streaming engine wrote about the sample (its `description`), handed back when it asks about the voice.
        Returns the voice id (what SkyrimNet then asks speech with). Raises VoiceEngineError with a plain sentence."""
        key = voice_key(title)
        if not key:
            raise VoiceEngineError(400, "Voice name missing · SkyrimNet registered a voice without a name.")
        if not data:
            raise VoiceEngineError(400, ENROLL_NO_CLIP)
        if len(data) > ENROLL_MAX_BYTES:
            raise VoiceEngineError(413, ENROLL_TOO_BIG)
        prepare_reference(data)                                    # raises ClipFormatError (BAD_CLIP) for a sound the engine can't use
        words = " ".join((words or "").split())[: 600]
        sha = hashlib.sha256(data).hexdigest()
        reg = self.enrolled()
        old = reg.get(key) or {}
        note = str(note or "")[:600]
        if old.get("sha") == sha and old.get("words", "") == words:
            if note and old.get("note") != note:
                reg[key] = {**old, "note": note}
                self._save_enrolled(reg)
            return key
        other_sound = not words and self.words_memory.had_another_sound(key, sha)
        if self.enroll_hook is not None:
            restored = await self.enroll_hook(key, data, words)
        else:
            restored = False
            clips = getattr(getattr(self.engine, "local", self.engine), "clips", None)
            if clips is not None:
                clips.enroll(key, data, words)
                restored = not words and self.restore_words(clips, key, data)
        reg = self.enrolled()
        reg[key] = {"title": title[:120], "sha": sha, "words": words, **({"note": note} if note else {})}
        self._save_enrolled(reg)
        self.log(f"SkyrimNet registered the voice {key}" + (" (with its words)." if words else " (without its words; the ones kept for this sound are used)." if restored else " (without its words)."))
        if other_sound:
            self.log(f"The sound SkyrimNet sent for {key} is not the one it sent before, so its words are worked out again.")
        self._voice_replaced(key)
        if restored:
            self.words_kept.add(key)
        if not words and not restored and self._needs_words():
            self.start_words(key)
        else:
            self.prep.request(key)
        return key

    # ---- the words of a registered voice's clip ----
    def restore_words(self, clips, key: str, data: bytes) -> bool:
        """This PC: write the remembered words of this very sound beside it. Not when the player has a clip of their own for the voice (those words are that clip's)."""
        known = self.words_memory.get(hashlib.sha256(data).hexdigest())
        if known is None or key in clips._yours():
            return False
        try:
            if known.get("typed"):
                clips.set_words(key, known["words"])
                return True
            return clips.save_auto_words(key, data, known["words"])
        except OSError:
            return False

    async def restore_remote_words(self, remote, pc: str, key: str, data: bytes) -> bool:
        """Another device that has just been given this sound: send the remembered words (the Courier keeps them as typed ones), unless the player has a clip of their own there."""
        known = self.words_memory.get(hashlib.sha256(data).hexdigest())
        if known is None:
            return False
        try:
            if await remote.clips_audio(pc, key, "yours") is not None:
                return False
            await remote.clips_words(pc, key, known["words"])
            return True
        except Exception:
            return False                     # (the device works them out itself, as before)

    async def learn_words(self, key: str) -> None:
        """Remember the words of the sound registered for `key`, wherever the voice keeps them (this PC, or the device that runs it). Never raises."""
        try:
            row = self.enrolled().get(key) or {}
            sha = row.get("sha")
            if not sha or row.get("words") or self.words_memory.get(sha) is not None:
                return
            if getattr(self.engine, "location", "this") == "this":
                clips = getattr(getattr(self.engine, "local", self.engine), "clips", None)
                if clips is None or key in clips._yours():
                    return
                kept = clips.audio(key, "skyrimnet")
                if kept is None or hashlib.sha256(kept).hexdigest() != sha:
                    return
                words, how = clips.words_info(key)
            else:
                rows = await asyncio.wait_for(self.engine.remote.clip_rows(), WORDS_ASK_SECONDS)
                there = next((r for r in rows if r.get("voice") == key), None)
                if there is None or there.get("source") != "skyrimnet":
                    return
                words, how = there.get("words") or "", there.get("wordsFrom")
            self.words_memory.put(sha, key, words, typed=how == "typed")
        except Exception:
            return

    def words_typed(self, voice: str, row: Optional[dict]) -> None:
        """The player typed (or cleared) words on the Voice tab. `row`: that voice's line in the clips list; only words for SkyrimNet's own sound are remembered by it."""
        key = voice_key(voice or "")
        sha = (self.enrolled().get(key) or {}).get("sha")
        if sha and isinstance(row, dict) and row.get("source") == "skyrimnet":
            self.words_memory.put(sha, key, row.get("words") if row.get("wordsFrom") == "typed" else "", typed=True)

    def _needs_words(self) -> bool:
        """True when the voice that runs now cannot speak a clip without the words said in it (Qwen3-TTS, Breeze)."""
        try:
            st = self.engine.status()
            from voice_engine import VOICE_MODELS
            vm = VOICE_MODELS.get(st.get("model") or "")
            return bool(vm and vm.needs_words and st.get("ready"))
        except Exception:
            return False

    def clip_changed(self, voice: str) -> None:
        """A clip or its words were set, changed or removed by the player: an earlier "couldn't work out the words" no longer holds, and the clip is prepared again."""
        self._voice_replaced(voice_key(voice or ""))
        self.prep.request(voice)

    def _voice_replaced(self, key: str) -> None:
        """Everything kept here by the voice's NAME for its old clip goes: a "couldn't work out the words", a words job still running for the old sound (so the new
        sound's words are worked out, not taken from it), the prepared mark, and Ready voices' record (2026-12-04: a voice SkyrimNet redid kept its old sound)."""
        if not key:
            return
        self.words_failed.pop(key, None)
        self.words_tasks.pop(key, None)          # (not cancelled: a line may be waiting on it; it ends by itself, and the new sound gets a job of its own)
        self.words_kept.discard(key)
        self.prep.forget(key)
        for fn in list(self.replaced_listeners):
            try:
                fn(key)
            except Exception:
                pass

    def start_words(self, key: str) -> None:
        """Work out the words of voice `key`'s clip now, in the background, once at a time per voice."""
        task = self.words_tasks.get(key)
        if task is not None and not task.done():
            return
        try:
            self.words_tasks[key] = asyncio.get_running_loop().create_task(self._work_words(key))
        except RuntimeError:
            return

    async def _work_words(self, key: str) -> None:
        began = time.time()
        reason = ""
        try:
            try:
                await asyncio.wait_for(self.engine.synthesize(PREPARE_WORD, None, busy_timeout_ms=1, timeout=WORDS_STEP_SECONDS, voice=key), WORDS_STEP_SECONDS)
            except (EngineBusy, EngineRefusedBusy):
                pass                                          # the engine was busy with a line, but the words are made before it is asked to speak
        except asyncio.CancelledError:
            raise
        except asyncio.TimeoutError:
            reason = "it took too long"
        except VoiceEngineError as e:
            reason = "" if e.message == NEEDS_WORDS else e.message.rstrip(". ")
        except Exception as e:
            reason = e.__class__.__name__
        else:
            self.log(f"Worked out the words for {key} in {time.time() - began:.1f} s.")
            self.prep.note_spoken(key, None)
            await self.learn_words(key)
            return
        self.words_failed[key] = time.time()
        self.log(f"Couldn't work out the words for {key}" + (f" ({reason})" if reason else "") + "; they have to be typed.")

    async def _wait_for_words(self, job: "Job", voice: Optional[str]) -> None:
        """A line for a voice whose words are being worked out waits for them (up to WORDS_WAIT_SECONDS, counted as waiting for its turn). A voice whose words could not be
        made gets the one plain refusal at once, from memory, for a while."""
        key = voice_key(voice or "")
        if not key:
            return
        task = self.words_tasks.get(key)
        if task is not None and not task.done():
            self.queue.waiting += 1
            began = time.time()
            try:
                await asyncio.wait_for(asyncio.shield(task), WORDS_WAIT_SECONDS)
            except Exception:
                pass
            finally:
                self.queue.waiting -= 1
                job.pause = time.time() - began
        failed = self.words_failed.get(key)
        if failed is not None and time.time() - failed < WORDS_REFUSE_SECONDS:
            raise VoiceEngineError(503, NEEDS_WORDS)

    def set_aside_registrations(self, voices: set) -> None:
        """SkyrimNet's voice blocklist changed: no voice counts as registered any more, so SkyrimNet sends each one again, and what was made with the old sound goes."""
        old = set(self.enrolled())
        if old:
            self._save_enrolled({})
        for key in sorted(old | set(voices)):
            self._voice_replaced(key)

    def forget(self, voice: str) -> bool:
        key = voice_key(voice)
        reg = self.enrolled()
        found = reg.pop(key, None) is not None
        if found:
            self._save_enrolled(reg)
        if key:
            clips = getattr(getattr(self.engine, "local", self.engine), "clips", None)
            if clips is not None:
                clips.forget_enrolled(key)          # (a copy that came from another device is not in the list above)
            for fn in list(self.deleted_listeners):
                fn(key)
        return found

    def voice_chosen(self) -> bool:
        """A voice model was chosen on this device (installing or choosing one writes it down). The reserved name `multiproxy` is answered only then; the voice it means is that one."""
        try:
            from voice_engine import VOICE_MODELS
            if getattr(self.engine, "cloud_on", lambda: False)():
                return True                                           # Inworld's cloud voice answers (it is the choice, and needs nothing installed)
            if getattr(self.engine, "location", "this") != "this":          # the voice runs on another device: ITS model is the one that answers
                st = self.engine.status()
                if st.get("state") == "unreachable":
                    return True                                           # not answering is said by the line itself (not_ready_message), not as "choose a voice"
                return (bool(st.get("installed")) or bool(st.get("ready"))) and st.get("model") in VOICE_MODELS          # (a voice that is answering is chosen, whatever its saved file says)
            eng = getattr(self.engine, "local", self.engine)
            return eng._read_state().get("active") in VOICE_MODELS
        except Exception:
            return True                                           # an engine that cannot say: never refuse a request over it

    def wrong_voice(self, model) -> Optional[str]:
        """A plain sentence when a speech request's `model` names another of MultiProxy's voices than the one running; None when it fits (the running voice's key or name,
        `higgs` as the old alias, nothing at all, or a name that isn't one of ours: those are accepted, the running voice answers)."""
        if not isinstance(model, str) or not model.strip():
            return None
        from voice_engine import VOICE_MODELS
        norm = lambda t: re.sub(r"[^a-z0-9]", "", t.lower())
        st = self.engine.status()
        running = st.get("model") or "higgs"
        if running == "inworld":
            return None                                               # Inworld's cloud voice answers whatever name SkyrimNet asks for
        asked = norm(model)
        if asked in ("higgs", norm(running), norm(str(st.get("modelName") or ""))):
            return None
        for k, vm in VOICE_MODELS.items():
            if asked in (norm(k), norm(vm.name), norm(vm.label)) and k != running:
                return WRONG_VOICE.format(asked=vm.name, running=VOICE_MODELS.get(running, vm).name, key=running)
        return None

    # ---- files ----
    @property
    def uploads(self) -> Path:
        p = Path(self._work_dir_fn()) / "uploads"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def results(self) -> Path:
        p = Path(self._work_dir_fn()) / "results"
        p.mkdir(parents=True, exist_ok=True)
        return p

    def _tidy(self, folder: Path, keep: int) -> None:
        try:
            files = sorted((p for p in folder.rglob("*") if p.is_file()), key=lambda p: p.stat().st_mtime)
            for p in files[:-keep] if len(files) > keep else []:
                p.unlink(missing_ok=True)
        except OSError:
            pass

    def save_upload(self, filename: str, data: bytes) -> str:
        """Keep an uploaded voice sample; returns the server-side path SkyrimNet will quote back to us."""
        safe = re.sub(r"[^A-Za-z0-9._-]", "_", Path(filename or "voice.wav").name)[:80] or "voice.wav"
        digest = hashlib.sha256(data).hexdigest()[:16]
        dest = self.uploads / digest / safe
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        self._tidy(self.uploads, UPLOAD_KEEP)
        self.prep.request(safe, data)
        return f"{digest}/{safe}"

    def resolve(self, ref: str) -> Optional[Path]:
        """A path quoted back to us -> the file, only ever inside our own uploads/results folders (never an arbitrary path on disk)."""
        ref = ref.split("gradio_api/file=")[-1].replace("\\", "/")
        for base in (self.uploads, self.results):
            cand = (base / ref).resolve()
            if cand.is_file() and cand.is_relative_to(base.resolve()):
                return cand
        return None

    # ---- one line ----
    # ---- one plain log line for every line of speech (never the text, the sound, the words or a key) ----
    @staticmethod
    def _clean_name(text) -> str:
        return re.sub(r"[^A-Za-z0-9._ :/-]", "", str(text or ""))[:40].strip()

    def _answering(self) -> str:
        st = self.engine.status()
        name = st.get("modelName") or "Higgs voice"
        return f"{name} on {st['pc']}" if st.get("pc") else name

    def _running_names(self) -> set:
        from voice_engine import VOICE_MODELS
        norm = lambda t: re.sub(r"[^a-z0-9]", "", str(t).lower())
        st = self.engine.status()
        running = st.get("model") or "higgs"
        names = {"higgs", norm(running), norm(st.get("modelName") or "")}
        vm = VOICE_MODELS.get(running)
        if vm is not None:
            names |= {norm(vm.key), norm(vm.name), norm(vm.label)}
        return names

    def note_asked(self, model) -> None:
        """What the voice row shows (once, quiet) when SkyrimNet's Model name is not the running voice: remembered until a request that fits comes."""
        asked = self._clean_name(model) if isinstance(model, str) else ""
        if asked and re.sub(r"[^a-z0-9]", "", asked.lower()) not in self._running_names():
            self.asked_other = {"asked": asked, "answered": self.engine.status().get("modelName") or "Higgs voice"}
        else:
            self.asked_other = None

    def _place_name(self, place: str) -> str:
        """A voice backup's place as the log names it."""
        if place == voice_backups.CLOUD:
            return "Inworld's cloud voice"
        return f"{self.backups.model_name(place)} on {self.backups.where_name(place)}"

    def _passed(self, place: str, why: str) -> str:
        """For a line the first voice did not take: who was really asked, and why the first one was passed over. "" for every other line."""
        if not why or self.backups is None:
            return ""
        first = self.backups.chain()[0]
        why = {voice_backups.OFFLINE: "offline", voice_backups.OFF: "off", voice_backups.SETUP: "not set up", voice_backups.COPYING: "still copying voices"}.get(why, why)
        return (self._place_name(place) if place else "no voice") + f" (backup; {self._place_name(first)} passed over: {why})"

    def _line_note(self, route: str, voice: Optional[str], asked: Optional[str], sent_ref: bool, place: str = "") -> str:
        """The middle of the log line: who was asked for what, with which clip and which words."""
        parts = []
        if asked:
            fits = bool(place) or re.sub(r"[^a-z0-9]", "", self._clean_name(asked).lower()) in self._running_names()
            parts.append(f"SkyrimNet asked for model {self._clean_name(asked)}" + ("" if fits else " (accepted as the running voice)"))
        clips = self._clips_for(place)
        if clips is not None:
            parts.append("clip: " + clips.describe(voice))
            info = clips.words_info(voice)[1]
            need = not place and getattr(getattr(getattr(self.engine, "local", self.engine), "vmodel", None), "needs_words", False)
            parts.append("words: " + {"typed": "typed or given by SkyrimNet", "auto": "worked out by the voice"}.get(info, "none" if need else "not needed"))
        else:
            where = (self.backups.where_name(place) if place else self.engine.status().get("pc")) or "the other device"
            parts.append(f"clip and words: chosen on {where}" + (" (SkyrimNet's clip was sent along)" if sent_ref else ""))
        return "; ".join(parts)

    def _clips_for(self, place: str):
        """The clip store a line used: this device's for a backup here or in the cloud, none for a backup on another device; no `place`: as the first voice's."""
        if not place:
            return self._clips_here()
        if place in (voice_backups.THIS, voice_backups.CLOUD):
            return getattr(getattr(self.engine, "local", self.engine), "clips", None)
        return None

    def _voice_note(self, voice: Optional[str], sent_facts: str, place: str = "") -> str:
        """For a failed line: which voice it was for and what its clip says about itself ("voice skeleton, kept from SkyrimNet: PCM, 1 channel, ..."). Never the speech text."""
        key = voice_key(voice or "")
        facts = ""
        clips = self._clips_for(place)
        if clips is not None and key:
            facts = clips.facts(voice)
        if not facts and sent_facts:
            facts = f"sent with this request: {sent_facts}"
        return (f"voice {key}" if key else "no named voice") + (f", {facts}" if facts else "")

    def log_line(self, route: str, voice: Optional[str], asked: Optional[str], seconds: float, error: str, audio_seconds: Optional[float], sent_ref: bool = False,
                 sent_facts: str = "", mode: str = "Standard", first_sound: Optional[float] = None, details: str = "", outcome: str = "", who: Optional[str] = None,
                 place: str = "", why: str = "") -> None:
        """THE one line for every line of speech, whichever way it came (Standard, Streaming, Quick Test, Test button), so Standard and Streaming can be compared in the log:
        `Voice line (<route>)[ for <who>]: <voice> on <device> answered; <clip and words>[; <details>]; <mode>, [first sound after X s, ]Y s in all, Z s of speech[, <outcome>].`
        (`who`: the speaker SkyrimNet's log names for the line, when known.) A line that worked is INFO; a failed one is WARNING (the service's plain `log`).
        A line the first voice did not take (`why`) names the backup really asked (`place`) and why the first was passed over."""
        self.note_engine(route)
        try:
            passed = self._passed(place, why)
            backup = place if passed else ""
            note = self._line_note(route, voice, asked, sent_ref, backup)
            if details:
                note += "; " + details
            if error:
                note += "; " + self._voice_note(voice, sent_facts, backup)
                end = f"{mode}, failed after {seconds:.1f} s: {str(error).rstrip('. ')}"
                head = f"{passed or self._answering()} was asked"
            else:
                parts = ([f"first sound after {first_sound:.1f} s"] if first_sound is not None else []) + [f"{seconds:.1f} s in all"]
                parts += [f"{audio_seconds:.1f} s of speech"] if audio_seconds is not None else []
                parts += [outcome] if outcome else []
                end = mode + ", " + ", ".join(parts)
                head = f"{passed or self._answering()} answered"
            message = f"Voice line ({route_label(route)}){' for ' + who if who else ''}: {head}; {note}; {end}."
            if error:
                self.log(message)
            else:
                self.log_info(message)
        except Exception:                                    # the log line is never a reason to fail a line
            pass

    def log_info(self, message: str) -> None:
        """A line that is not a problem: INFO when the log given to the service has an `info` (voice_wiring's ServiceLog), else the plain log (tests, stand-ins)."""
        info = getattr(self.log, "info", None)
        (info if callable(info) else self.log)(message)

    def _note_failed(self, route: str, voice: Optional[str], asked: Optional[str], seconds: float, error: str, sent_ref: bool, sent_facts: str = "",
                     place: str = "", why_passed: str = "") -> None:
        """A line that failed. Several in a row for the same reason become one log line when the run is over (FAILURE_GROUP_SECONDS after the last one)."""
        if FAILURE_GROUP_SECONDS <= 0:
            self.log_line(route, voice, asked, seconds, error, None, sent_ref, sent_facts, place=place, why=why_passed)
            return
        now = time.time()
        g = self._failed
        who = voice_key(voice or "")
        passed = self._passed(place, why_passed)
        if g is not None and (g["error"] != error or g["voice"] != who or g["passed"] != passed):
            self._flush_failed()
            g = None
        if g is None:
            g = self._failed = {"error": error, "voice": who, "passed": passed, "count": 0, "first": now, "last": now,
                                "args": (route, voice, asked, seconds, error, None, sent_ref, sent_facts), "where": {"place": place, "why": why_passed}}
        g["count"] += 1
        g["last"] = now
        try:
            if self._failed_timer is not None:
                self._failed_timer.cancel()
            self._failed_timer = asyncio.get_running_loop().call_later(FAILURE_GROUP_SECONDS, self._flush_failed)
        except RuntimeError:                                 # no running loop: write it now
            self._flush_failed()

    def _flush_failed(self) -> None:
        g, self._failed = self._failed, None
        if self._failed_timer is not None:
            self._failed_timer.cancel()
            self._failed_timer = None
        if not g:
            return
        if g["count"] == 1:
            self.log_line(*g["args"], **g["where"])
            return
        span = max(1, round(g["last"] - g["first"]))
        self.log(f"{g['count']} voice lines refused in {span} s" + (f" for voice {g['voice']}" if g["voice"] else "") + (f", asked: {g['passed']}" if g["passed"] else "") + f": {str(g['error']).rstrip('. ')}.")

    def note_engine(self, route: str) -> None:
        """A real line came in through one of SkyrimNet's voice engines (Quick Test and the Test button are not SkyrimNet, so they are never noted)."""
        if route in SKYRIMNET_ENGINES:
            self.engine_seen = (route, time.time())

    def log_refused(self, route: str, asked: Optional[str], message: str) -> None:
        self.note_engine(route)
        extra = f"; SkyrimNet asked for model {self._clean_name(asked)}" if asked else ""
        self.log(f"Voice line ({route_label(route)}) refused{extra}: {str(message).rstrip('. ')}.")

    def _clips_here(self):
        eng = self.engine
        if getattr(eng, "location", "this") != "this":
            return None
        return getattr(getattr(eng, "local", eng), "clips", None)

    async def start_line(self, data) -> Job:
        parsed = parse_generate_data(data)
        if not parsed:
            self.unrecognised += 1
            self.log(UNRECOGNISED)
            raise VoiceEngineError(400, UNRECOGNISED)
        return await self.start_parsed(parsed)

    # ---- voice lines turned away while the voice is still starting: one grouped log line, not only bare 503s (2026-12-04) ----
    def still_starting(self) -> Optional[str]:
        """"the voice on MSI is still starting" (or "on this PC") while the voice that would make the lines is starting; None otherwise."""
        try:
            st = self.engine.status()
        except Exception:
            return None
        if st.get("state") not in ("starting", "getting_ready"):
            return None
        if getattr(self.engine, "location", "this") == "this":
            return "the voice on this PC is still starting"
        pc = st.get("pc") or getattr(self.engine, "location", "")
        try:
            r = self.engine.remote._remote()
            pc = r.label if r is not None else pc
        except Exception:
            pass
        return f"the voice on {pc} is still starting"

    def turned_away(self, why: str) -> None:
        """A voice line was turned away (`why`, in a few words). The first starts a short wait; every one in it is counted and written as one line."""
        self._away[why] = self._away.get(why, 0) + 1
        if self._away_handle is not None:
            return
        try:
            self._away_handle = asyncio.get_running_loop().call_later(TURNED_AWAY_GROUP_SECONDS, self._write_away)
        except RuntimeError:
            self._write_away()

    def _write_away(self) -> None:
        away, self._away, self._away_handle = self._away, {}, None
        for why, n in away.items():
            self.log(f"{n} voice line{'s' if n != 1 else ''} turned away: {why}")

    async def start_parsed(self, parsed: dict, ref_bytes: Optional[bytes] = None, voice: Optional[str] = None, route: str = "Higgs", asked: Optional[str] = None) -> Job:
        """A line already understood: {text, ref (a path we hold) or `ref_bytes` (a sample that came with the request), temperature, top_p, seed}."""
        speaker = self.speaking_engine()
        if speaker is None or not speaker.status()["ready"]:
            starting = self.still_starting()
            if starting:
                self.turned_away(starting)
            why = getattr(self.engine, "not_ready_message", lambda: None)()
            raise VoiceEngineError(503, why or NOT_RUNNING)          # (for another device: which device, and why)
        if is_health_check(parsed):
            return self._answer_health_check()
        st = speaker.status()
        bad = language_problem(st.get("model"), parsed.get("language"), str(st.get("modelName") or ""))
        if bad:
            raise VoiceEngineError(400, bad)
        if parsed.get("ref"):
            f = self.resolve(parsed["ref"])
            if f is None:
                raise VoiceEngineError(400, "Voice clip missing · SkyrimNet's voice clip for this line is missing. Try the line again.")
            voice = f.name                      # the voice is named by the file SkyrimNet uploaded: the player's own clip for it (voice_clips.py) replaces this one
            ref_bytes = f.read_bytes()
        facts = clip_facts(ref_bytes) if ref_bytes is not None else ""
        if ref_bytes is not None:
            try:
                ref_bytes = prepare_reference(ref_bytes)
            except ClipFormatError as e:        # a sample that can't be read doesn't stop the line: it is spoken without it (the player's own clip, or the voice's default)
                self.log(UNREADABLE_SAMPLE)
                self.log(f"The clip for voice {voice_key(voice or '') or '(no name)'} is in a format MultiProxy cannot read ({getattr(e, 'kind', '') or 'unknown'}): {clip_facts(ref_bytes)}.")
                ref_bytes = None
        text, dropped = convert_for(st.get("model"), parsed["text"])          # only Higgs makes the sounds; any other voice gets the tag removed and no written sound left behind
        if dropped:
            self.log(f"Removed {len(dropped)} tag(s) the voice model doesn't know: {', '.join(sorted(set(dropped)))}")
        if nothing_to_say(st.get("model"), text, dropped):
            self.log("A line with nothing to say but sound effects was answered with a moment of silence.")
            return self._answer_silence(text or parsed["text"])
        job = Job(event_id=secrets.token_hex(16), text=text, arrived=time.time(), route=route, asked=asked, voice=voice, clip_facts=facts, words=count_words(parsed["text"]), heard=str(parsed["text"] or ""))          # (the words as SkyrimNet sent them, before any written sound is added for a tag)
        self.jobs[job.event_id] = job
        if len(self.jobs) > 500:
            for k in list(self.jobs)[:100]:
                self.jobs.pop(k, None)
        job.task = asyncio.ensure_future(self._run(job, ref_bytes, parsed["temperature"], parsed.get("top_p"), _fixed_seed(parsed.get("seed")), voice))
        return job

    def sync_slots(self) -> None:
        """Take the engine's own number of lines at once (1 for audio.cpp; the second Breeze engine works it out from the free graphics memory)."""
        fn = getattr(self.speaking_engine(), "line_slots", None)
        try:
            n = int(fn()) if fn else 1
        except Exception:
            n = 1
        if n != self.queue.parallelism:
            self.queue.resize(n)

    def give_up(self, job: Job) -> bool:
        """SkyrimNet hung up on this line (Beta 28 cancels lines it no longer needs): stop making it, so the engine's turn goes to the next line at once. False when the line
        had already finished."""
        if job.done.is_set() or job.task is None or job.task.done():
            return False
        job.given_up = True
        job.task.cancel()
        return True

    async def wait_for_line(self, request, job: Job) -> bool:
        """Wait until `job` finishes. True when it did; False when the caller hung up first (the line is then stopped, see give_up)."""
        waiter = asyncio.ensure_future(job.done.wait())
        try:
            while True:
                done, _ = await asyncio.wait({waiter}, timeout=HANGUP_POLL_SECONDS)
                if done:
                    return True
                try:
                    gone = await request.is_disconnected()
                except Exception:
                    gone = False
                if gone:
                    self.give_up(job)
                    return False
        finally:
            waiter.cancel()

    def _answer_silence(self, text: str) -> Job:
        """A line left with no words (only sound effects, for a voice that cannot make them): a short valid clip of silence at once, the engine is not called and nothing errors."""
        job = Job(event_id=secrets.token_hex(16), text=text, arrived=time.time())
        rel = f"{secrets.token_hex(8)}/tmp{secrets.token_hex(4)}.wav"
        dest = self.results / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        clip = quiet_wav()
        dest.write_bytes(clip)
        job.result_path, job.size = rel, len(clip)
        job.done.set()
        self.jobs[job.event_id] = job
        return job

    def _answer_health_check(self) -> Job:
        """SkyrimNet's `ping.` (no voice-sample file): a short valid clip at once, the engine is not called. It is only answered while Higgs is
        ready (checked just before), so SkyrimNet's idea of whether Higgs is up stays true: a stopped Higgs gets the clean not-running error instead."""
        job = Job(event_id=secrets.token_hex(16), text="ping.", arrived=time.time())
        rel = f"{secrets.token_hex(8)}/tmp{secrets.token_hex(4)}.wav"
        dest = self.results / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        clip = quiet_wav()
        dest.write_bytes(clip)
        job.result_path, job.size = rel, len(clip)
        job.done.set()
        self.jobs[job.event_id] = job
        self.health_checks += 1
        return job

    def is_new_voice(self, voice: Optional[str]) -> Optional[bool]:
        """True for the first line of `voice` since the engine on this PC started (it prepares the voice's clip first); None when that isn't known here (a voice on another PC)."""
        eng = self.engine
        if getattr(eng, "location", "this") != "this":
            return None
        seen = getattr(getattr(eng, "local", eng), "_voices_seen", None)
        if not isinstance(seen, set):
            return None
        from voice_engine import voice_key_of
        return voice_key_of(voice) not in seen

    def line_began(self, key, arrived: float, words: str) -> None:
        """A game line (Standard or Streaming) is in progress from now until `line_ended`: "Why is it quiet?" says "Making voice" meanwhile (quiet_line.py)."""
        self.game_lines[key] = (arrived, words or "")
        self.last_line_at = arrived if self.last_line_at is None else max(self.last_line_at, arrived)

    def line_ended(self, key) -> None:
        self.game_lines.pop(key, None)

    def strength_of(self, words: str, arrived: float) -> Optional[int]:
        """The emotion strength for a game line: its speaker's own number, or Everyone's (`strength_for`, the voice engine's). None when nothing is wired (the engine's own is used)."""
        if self.strength_for is None:
            return None
        try:
            return self.strength_for(self.speaker_of(words, arrived))
        except Exception:
            return None

    def speaker_of(self, words: str, arrived: float) -> Optional[str]:
        """Who said these words, from SkyrimNet's own log (\"Gisli\", \"Narrator\"), or None when it can't be told. Never a reason to fail a line."""
        if self.speakers is None or not words:
            return None
        try:
            return self.speakers.who(words, arrived)
        except Exception:
            return None

    def game_sound(self, words: str, voice: Optional[str], wav: Optional[bytes], who: Optional[str]) -> None:
        """Hand a game line that played to `on_game_sound` (Quick Test's Recent lines, memory only). A WAV over GAME_SOUND_MAX_BYTES goes as None. Never touches the line."""
        if self.on_game_sound is None:
            return
        try:
            self.on_game_sound(words, voice, wav if wav and len(wav) <= GAME_SOUND_MAX_BYTES else None, who)
        except Exception:
            pass

    def record_line(self, row: dict) -> None:
        """Hand one line's record to `on_voice_line`, stamped with where the player is (`place`, beside `who`). Never touches the line."""
        if self.on_voice_line is None:
            return
        if not row.get("place") and self.place_fn is not None:
            try:
                row = {**row, "place": self.place_fn() or None}
            except Exception:
                pass
        try:
            self.on_voice_line(row)
        except Exception:
            pass

    def note_game_voice(self, voice: Optional[str]) -> None:
        """A game line was made (any of SkyrimNet's doors)."""
        self.game_line_at = time.time()
        key = voice_key(voice or "")
        if key:
            self.game_voices.pop(key, None)
            self.game_voices[key] = self.game_line_at
            while len(self.game_voices) > PREPARE_SLOTS:
                self.game_voices.pop(next(iter(self.game_voices)))

    def quick_places_problem(self, voice: Optional[str]) -> str:
        """"" when a Quick Test line in `voice` can't push a game voice out of the voice program's prepared places, else the sentence that says why it isn't made."""
        key = voice_key(voice or "")
        st = self.engine.status()
        places = CLIP_PLACES.get(str(st.get("model") or ""))
        if places and getattr(self.engine, "location", "this") != "this":
            places = st.get("voiceSlots") or OLD_COURIER_SLOTS.get(str(st.get("model")), places)
        if not key or not places or time.time() - self.game_line_at > GAME_TALKING_SECONDS:
            return ""
        held = set(list(self.game_voices)[-places:]) | set(self.prep.done)
        return "" if key in held or len(held) < places // 2 else QUICK_PLACES_FULL

    def _game_line_waiting(self) -> bool:
        return self.queue.waiting > 0 or any(j.waited is None and not j.done.is_set() for j in self.jobs.values())

    @asynccontextmanager
    async def quick_turn(self):
        """A turn for a Quick Test line: it is taken only when no game line is waiting for one and the voice has room, so it never goes ahead of the game. It doesn't stand in
        the line itself (it isn't counted in "lines waiting"); a game line that comes while it is being made is next. Waits as long as any line may, then says the voice is busy."""
        arrived = time.time()
        self.sync_slots()
        while self._game_line_waiting() or self.queue.active >= self.queue.parallelism:
            if time.time() - arrived >= self.stale_after:
                raise EngineBusy(STALE)
            await asyncio.sleep(QUICK_POLL_SECONDS)
        await self.queue.turn(self.stale_after, arrived)
        try:
            yield
        finally:
            self.queue.release()

    async def quick_line(self, text: str, voice: Optional[str], exact: Optional[dict] = None, guidance_scale: Optional[int] = None) -> tuple:
        """One Quick Test line, whole, through the same retries and the same cut for a line that runs far too long. `text` has been through the tag conversion; `exact`
        ({"words", "how"}) is spoken as written instead. (wav, the text it was really made from, was it cut). The caller holds `quick_turn`. Nothing is recorded:
        no speed row, no game figure, no prepared voice."""
        started = time.time()
        res, spoken = await self._speak_with_retries(text, None, None, None, None, int(self.stale_after * 1000), voice, exact=exact, test=True,
                                                     guidance_scale=guidance_scale)          # (the speaker's emotion strength, or the test's own: quicktest_voice.py)
        if res.path:
            try:
                wav = await asyncio.to_thread(Path(res.path).read_bytes)
            finally:
                try:
                    os.remove(res.path)
                except OSError:
                    pass
        else:
            wav = res.wav
        cap = cap_seconds(spoken)
        length = wav_seconds(wav)
        cut = length is not None and length > cap
        if cut:
            wav = cut_wav(wav, cap)
        self.log_line("Quick Test", voice, None, time.time() - started, "", wav_seconds(wav))
        return wav, spoken, cut

    async def _speak_with_retries(self, text: str, ref: Optional[bytes], temperature, top_p, seed, left_ms: int, voice: Optional[str] = None, exact: Optional[dict] = None,
                                  test: bool = False, guidance_scale: Optional[int] = None, engine=None, timeout: float = 60):
        """One line through the engine. If the engine reports it ran out of room before the end of the line: once more with a fresh random seed,
        then once more without the control tags, then a clean error. Each retry is logged once, plainly."""
        began = time.time()

        async def go(t, s):
            while True:
                left = left_ms / 1000.0 - (time.time() - began)
                try:
                    quick = {**({"exact": exact} if exact is not None else {}), **({"test": True} if test else {}),
                             **({"guidance_scale": guidance_scale} if guidance_scale is not None else {})}          # (a game line's speaker's own emotion strength)
                    return await (engine or self.engine).synthesize(t, ref, temperature=temperature, top_p=top_p, seed=s, busy_timeout_ms=int(max(1, left * 1000)), timeout=timeout, voice=voice, **quick)
                except EngineRefusedBusy as e:
                    if left <= BUSY_RETRY_SECONDS:
                        raise VoiceEngineError(503, f"Voice is busy · Voice was busy for {time.time() - began:.0f} s and couldn't play this line. {e.message.partition(' · ')[2] or e.message}")
                    await asyncio.sleep(BUSY_RETRY_SECONDS)
        try:
            return await go(text, seed), text
        except EngineTokenLimit:
            self.log("Higgs voice ran out of room before finishing a line; trying again with a different random start.")
        try:
            return await go(text, secrets.randbelow(2 ** 31)), text
        except EngineTokenLimit:
            stripped = strip_control_tags(text)
            if exact is not None or not stripped or stripped == text:          # (text to be spoken as written is never changed behind the player's back)
                raise VoiceEngineError(502, COULD_NOT_FINISH)
            self.log("Higgs voice ran out of room again; trying once more without the style tags.")
        try:
            return await go(stripped, secrets.randbelow(2 ** 31)), stripped
        except EngineTokenLimit:
            self.log("Higgs voice couldn't finish a line even without its style tags.")
            raise VoiceEngineError(502, COULD_NOT_FINISH)

    async def _run(self, job: Job, ref: Optional[bytes], temperature: Optional[float], top_p: Optional[float] = None, seed: Optional[int] = None,
                   voice: Optional[str] = None) -> None:
        length = None
        sound: Optional[bytes] = None          # the line's sound, for Quick Test's Recent lines (memory only)
        self.line_began(job.event_id, job.arrived, job.heard)
        self.on_talk()
        try:
            await self._wait_for_words(job, voice)
            self.sync_slots()
            job.waited = await self.queue.turn(self.stale_after, job.arrived + job.pause)
            started = job.started = time.time()
            job.new_voice = self.is_new_voice(voice)
            try:
                left = self.stale_after - (time.time() - job.arrived - job.pause)
                if self.covered():
                    def asking(place, why, job=job):          # kept as each place is asked, so a failed or given-up line names the right one
                        job.spoken_by, job.spoken_why = place or "", why
                    res, spoken, job.spoken_by, job.spoken_why = await self.speak_covered(job.heard, job.text, ref, temperature, top_p, seed, voice, job.arrived,
                                                                                          self.strength_of(job.heard, job.arrived), asking)
                else:
                    res, spoken = await self._speak_with_retries(job.text, ref, temperature, top_p, seed, int(max(1, left) * 1000), voice,
                                                                 guidance_scale=self.strength_of(job.heard, job.arrived))
                job.spoke = time.time() - started
                self.prep.note_spoken(voice, ref)
                self.note_game_voice(voice)
            finally:
                self.queue.release()
                self.on_talk()          # (quiet is counted from the end of the line)
            cap = cap_seconds(spoken)
            length = wav_file_seconds(res.path) if res.path else wav_seconds(res.wav)
            job.audio = (res.audio_ms / 1000.0) if getattr(res, "audio_ms", None) else length
            job.chars = len(spoken or job.text or "")
            if length is not None and length > cap:
                self.log(f"A voice line ran far too long ({length:.0f} s for a line expected to take about {expected_seconds(spoken):.0f} s) and was cut at {cap:.0f} s.")
                self.runaway_cuts += 1
                length = cap
                if res.path:
                    await asyncio.to_thread(cut_wav_file, res.path, cap)
                else:
                    res.wav = cut_wav(res.wav, cap)
            if res.path:                                  # relayed from another device: already on disk, moved into place (never held whole in memory)
                rel = f"{secrets.token_hex(8)}/tmp{secrets.token_hex(4)}.wav"
                dest = self.results / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                os.replace(res.path, dest)
                job.result_path, job.size = rel, dest.stat().st_size
                if self.on_game_sound is not None and job.size <= GAME_SOUND_MAX_BYTES:
                    sound = await asyncio.to_thread(dest.read_bytes)
                self._tidy(self.results, RESULT_KEEP)
                return
            name = f"tmp{secrets.token_hex(4)}.wav"
            rel = f"{secrets.token_hex(8)}/{name}"
            dest = self.results / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(res.wav)
            sound = res.wav
            job.result_path, job.size = rel, len(res.wav)
            self._tidy(self.results, RESULT_KEEP)
        except EngineBusy as e:
            job.error, job.reason = e.message, line_reason(e.message, e)
        except VoiceEngineError as e:
            job.error, job.reason = e.message, line_reason(e.message, e)
        except asyncio.CancelledError:               # SkyrimNet hung up (give_up): nothing half-made is kept, and the voice is not blamed
            job.error = GIVEN_UP
            if job.result_path:
                (self.results / job.result_path).unlink(missing_ok=True)
                job.result_path = None
            raise
        except Exception as e:                       # never let a job vanish without its waiting request hearing why
            job.error = "Voice line not made · Higgs voice couldn't make this line."
            job.reason = line_reason("", e)
            self.log(f"Voice line failed: {e.__class__.__name__}")
        finally:
            self.line_ended(job.event_id)
            made = job.spoke if job.spoke is not None else ((time.time() - job.started) if job.started is not None else None)          # (a line that didn't finish: how long the engine had it)
            who = self.speaker_of(job.heard, job.arrived)
            self.record_line(voice_line_row(arrived=job.arrived, mode="standard", voice=job.voice, words=job.words, waited=job.waited, made=made, audio=job.audio,
                                            chars=job.chars if job.chars is not None else len(job.text or ""), first_sound=None, error=job.error, reason=job.reason,
                                            skipped=job.given_up, new_voice=job.new_voice, dry=None, who=who))
            if not job.given_up:
                self.tell_spoken(job.spoken_by, job.spoken_why, time.time() - job.arrived, job.waited, job.error)
            if job.given_up:
                passed = self._passed(job.spoken_by, job.spoken_why)
                self.log(f"Voice line ({route_label(job.route or 'Higgs')}){': ' + passed + ' was asked' if passed else ''}: SkyrimNet hung up after {time.time() - job.arrived:.1f} s, so the line was given up on and stopped.")
            elif job.error:
                self._note_failed(job.route or "Higgs", job.voice, job.asked, time.time() - job.arrived, job.error, ref is not None, job.clip_facts, job.spoken_by, job.spoken_why)
            else:
                self.log_line(job.route or "Higgs", job.voice, job.asked, time.time() - job.arrived, job.error, length, ref is not None, who=who, place=job.spoken_by, why=job.spoken_why)
                self.game_sound(job.heard, job.voice, sound, who)
            if self.on_line is not None and self.on_voice_line is None and not job.given_up:
                try:
                    total, ok = time.time() - job.arrived, not job.error
                    n_args = _line_args(self.on_line)
                    if n_args == 6:
                        self.on_line(total, ok, job.waited, job.spoke, job.audio, job.chars)       # (waiting, speaking, sound made, characters): None when the line never got that far
                    elif n_args == 4:
                        self.on_line(total, ok, job.waited, job.spoke)
                    else:
                        self.on_line(total, ok)
                except Exception:                    # saving a figure must never touch the line itself
                    pass
            job.done.set()

    async def speak_test(self, text: str, voice: str, engine=None) -> bytes:
        """One line for the Voice tab's Test button, made exactly the way a line from SkyrimNet is (the same queue, the same retries and the same cut for a line that runs far too
        long), with the clip of `voice` (on the device the voice runs on). The sound, as a WAV; the engine's own errors go up as they are.
        `engine`: a device that is not speaking; its line does not wait in the game's queue."""
        arrived = time.time()
        try:
            return await self._speak_test(text, voice, arrived, engine)
        except Exception as e:
            self.log_line("Test button", voice, None, time.time() - arrived, getattr(e, "message", None) or "the line couldn't be made", None)
            raise

    async def _speak_test(self, text: str, voice: str, arrived: float, engine=None) -> bytes:
        if engine is None:
            await self.queue.turn(self.stale_after, arrived)
        try:
            left = self.stale_after - (time.time() - arrived)
            res, spoken = await self._speak_with_retries(text, None, None, None, None, int(max(1, left) * 1000), voice, engine=engine)
        finally:
            if engine is None:
                self.queue.release()
        if res.path:                                         # relayed from another device: streamed to a file, read once and removed
            try:
                wav = await asyncio.to_thread(Path(res.path).read_bytes)
            finally:
                try:
                    os.remove(res.path)
                except OSError:
                    pass
        else:
            wav = res.wav
        cap = cap_seconds(spoken)
        length = wav_seconds(wav)
        out = cut_wav(wav, cap) if length is not None and length > cap else wav
        self.log_line("Test button", voice, None, time.time() - arrived, "", wav_seconds(out))
        return out

    def status(self) -> dict:
        s = self.engine.status()
        s["linesWaiting"] = self.queue.waiting
        s["askedModel"] = self.asked_other
        s["unrecognisedRequests"] = self.unrecognised
        s["healthChecksAnswered"] = self.health_checks
        s["runawayLinesCut"] = self.runaway_cuts
        return s


# ---------------------------------------------------------------------------------------------------------------------------------
# The routes (served at the main address and under /voice)
# ---------------------------------------------------------------------------------------------------------------------------------
def _parse_multipart(content_type: str, body: bytes) -> list:
    """[(filename, bytes)] from a multipart/form-data body, with the standard library (no extra install)."""
    msg = message_from_bytes(b"Content-Type: " + content_type.encode("latin-1") + b"\r\nMIME-Version: 1.0\r\n\r\n" + body, policy=HTTP)
    out = []
    if msg.is_multipart():
        for part in msg.iter_parts():
            fn = part.get_filename()
            if fn is None and (part.get_content_type().startswith("audio/") or part.get_content_type() == "application/octet-stream"
                               or (part.get_param("name", header="content-disposition") or "") in ("files", "file", "audio", "sample", "speaker_audio")):
                fn = "voice.wav"                  # a sample sent without a file name is still a sample
            if fn is not None:
                out.append((fn, part.get_payload(decode=True) or b""))
    return out


def _parse_form(content_type: str, body: bytes) -> dict:
    """{field name: (file name or None, bytes)} from a multipart/form-data body (the standard library only)."""
    msg = message_from_bytes(b"Content-Type: " + content_type.encode("latin-1") + b"\r\nMIME-Version: 1.0\r\n\r\n" + body, policy=HTTP)
    out = {}
    if msg.is_multipart():
        for part in msg.iter_parts():
            name = part.get_param("name", header="content-disposition")
            if name:
                out[name] = (part.get_filename(), part.get_payload(decode=True) or b"")
    return out


FIELDS_SWITCH = "MULTIPROXY_VOICE_FIELDS"
_KEY_HEADERS = ("authorization", "x-api-key", "api-key", "x-goog-api-key")


def describe_request(method: str, path: str, headers: dict, content_type: str, body: bytes) -> str:
    """One log line that says what a voice request was made of, by NAME only: the path, the header names that are not the usual ones (and whether a key was sent: yes/no),
    the body's field names (JSON: top-level names and the kind of each value; a "data" list: the kind of each slot; multipart: part names, file or not, size),
    never a value, never the sound, never a key."""
    usual = {"host", "user-agent", "accept", "accept-encoding", "connection", "content-length", "content-type"}
    names = sorted({k.lower() for k in headers} - usual - set(_KEY_HEADERS))
    key = "yes" if any(k.lower() in _KEY_HEADERS for k in headers) else "no"
    shape = ""
    kind = lambda v: "null" if v is None else "bool" if isinstance(v, bool) else "int" if isinstance(v, int) else "number" if isinstance(v, float) else \
        "text" if isinstance(v, str) else "list" if isinstance(v, list) else "object" if isinstance(v, dict) else type(v).__name__
    if "json" in (content_type or "").lower() or body[:1] in (b"{", b"["):
        try:
            parsed = json.loads(body)
        except ValueError:
            parsed = None
        if isinstance(parsed, dict):
            shape = "json fields: " + ", ".join(f"{k}={kind(v)}" for k, v in parsed.items())
            if isinstance(parsed.get("data"), list):
                shape += " | data slots: " + ", ".join(f"{i}={kind(v)}" for i, v in enumerate(parsed["data"]) if v is not None)
        elif isinstance(parsed, list):
            shape = "json list slots: " + ", ".join(f"{i}={kind(v)}" for i, v in enumerate(parsed) if v is not None)
    elif "multipart" in (content_type or "").lower():
        try:
            msg = message_from_bytes(b"Content-Type: " + content_type.encode("latin-1") + b"\r\nMIME-Version: 1.0\r\n\r\n" + body, policy=HTTP)
            shape = "multipart parts: " + ", ".join(f"{p.get_param('name', header='content-disposition') or '?'}({'file' if p.get_filename() is not None else 'field'}, "
                                                    f"{len(p.get_payload(decode=True) or b'')} bytes)" for p in msg.iter_parts())
        except Exception:
            shape = "multipart (unreadable)"
    return f"Voice request {method} {path}: key sent {key}; other headers: {', '.join(names) or 'none'}; {shape or 'no body fields'}"


def _sse(event: str, payload) -> str:
    return f"event: {event}\ndata: {json.dumps(payload)}\n\n"


def build_router(service: VoiceService) -> APIRouter:
    r = APIRouter()

    async def note_fields(request: Request, body: bytes) -> None:
        if field_log.wanted(FIELDS_SWITCH):
            service.log(describe_request(request.method, request.url.path, dict(request.headers), request.headers.get("content-type", ""), body))

    @r.post("/gradio_api/upload")
    async def upload(request: Request):
        body = await request.body()
        if len(body) > UPLOAD_MAX_BYTES:
            return JSONResponse({"detail": "That voice clip is too big."}, status_code=413)
        await note_fields(request, body)
        try:
            files = _parse_multipart(request.headers.get("content-type", ""), body)
        except Exception:
            files = []
        if not files:
            service.log(UNRECOGNISED)
            return JSONResponse({"detail": UNRECOGNISED}, status_code=400)
        return [service.save_upload(fn, data) for fn, data in files]

    @r.api_route("/gradio_api/file={path:path}", methods=["GET", "HEAD"])
    async def file(path: str):
        f = service.resolve(path)
        if f is None:
            return JSONResponse({"detail": "That file is missing."}, status_code=404)
        return Response(f.read_bytes(), media_type="audio/wav" if f.suffix.lower() == ".wav" else "application/octet-stream")

    @r.post("/gradio_api/call/generate_audio")
    async def call(request: Request):
        raw = await request.body()
        await note_fields(request, raw)
        try:
            body = json.loads(raw)
        except Exception:
            body = None
        data = body.get("data") if isinstance(body, dict) else body if isinstance(body, list) else None
        service.note_asked(None)
        try:
            job = await service.start_line(data)
        except VoiceEngineError as e:
            if e.message != UNRECOGNISED:
                service.log_refused("Higgs", None, e.message)
            return JSONResponse({"detail": e.message, "error": e.message}, status_code=e.status)
        return {"event_id": job.event_id}

    @r.get("/gradio_api/call/generate_audio/{event_id}")
    async def result(event_id: str, request: Request):
        job = service.jobs.get(event_id)
        if job is None:
            return JSONResponse({"detail": "That line is missing."}, status_code=404)
        if not await service.wait_for_line(request, job):
            return Response(status_code=499)
        if job.error:
            return Response(_sse("error", job.error), media_type="text/event-stream")
        prefix = request.url.path.split("/gradio_api/")[0]
        base = f"{request.url.scheme}://{request.headers.get('host') or request.url.netloc}{prefix}"
        name = job.result_path.rsplit("/", 1)[-1]
        item = {"path": job.result_path, "url": f"{base}/gradio_api/file={job.result_path}", "size": job.size, "orig_name": name,
                "mime_type": None, "is_stream": False, "meta": {"_type": "gradio.FileData"}}
        return Response(_sse("complete", [item]), media_type="text/event-stream")

    @r.post("/v1/audio/voices")
    async def enroll(request: Request):
        """SkyrimNet's OpenAI-Compatible engine registers a voice before it speaks with it: multipart `title` (the character's id), `ref_audio` (a WAV) and `ref_text`
        (the words said in it). The clip is kept with its words; the answer carries the voice's id."""
        try:
            declared = int(request.headers.get("content-length") or 0)
        except ValueError:
            declared = 0
        if declared > ENROLL_MAX_BYTES + 65536:
            return JSONResponse({"error": {"message": ENROLL_TOO_BIG}}, status_code=413)
        body = await request.body()
        if len(body) > ENROLL_MAX_BYTES + 65536:
            return JSONResponse({"error": {"message": ENROLL_TOO_BIG}}, status_code=413)
        await note_fields(request, body)
        try:
            form = _parse_form(request.headers.get("content-type", ""), body)
        except Exception:
            form = {}
        text = lambda k: form[k][1].decode("utf-8", errors="replace").strip() if k in form else ""
        title = text("title") or text("name") or text("voice") or text("id")
        clip = next((form[k][1] for k in ("ref_audio", "audio", "file", "reference_audio") if k in form and form[k][1]), b"")
        try:
            key = await service.enroll(title, clip, text("ref_text") or text("reference_text"))
        except ClipFormatError as e:
            return JSONResponse({"error": {"message": e.message}}, status_code=400)
        except VoiceEngineError as e:
            return JSONResponse({"error": {"message": e.message}}, status_code=e.status)
        return {"id": key, "voice_id": key, "voice": key, "name": key, "title": title, "object": "voice"}

    @r.get("/v1/audio/voices")
    async def voices_list():
        return {"voices": sorted(service.enrolled())}

    @r.delete("/v1/audio/voices/{voice_id}")
    async def voice_delete(voice_id: str):
        await service.learn_words(voice_key(voice_id))          # (before its words file goes with the clip)
        return {"id": voice_key(voice_id), "deleted": service.forget(voice_id)}

    @r.post("/v1/audio/speech")
    async def speech(request: Request):
        """An OpenAI-style speech request, answered with the finished WAV. Best guess at the shape (the engine's own server takes `input` and `voice_ref`): unknown fields are ignored,
        no key is looked at, whatever format is asked for the answer is a WAV."""
        raw = await request.body()
        await note_fields(request, raw)
        try:
            body = json.loads(raw)
        except Exception:
            body = None
        if not isinstance(body, dict):
            service.unrecognised += 1
            service.log(UNRECOGNISED)
            return JSONResponse({"error": {"message": UNRECOGNISED}}, status_code=400)
        parsed, ref_bytes, voice = parse_speech_body(body)
        if not parsed:
            service.unrecognised += 1
            service.log(UNRECOGNISED)
            return JSONResponse({"error": {"message": UNRECOGNISED}}, status_code=400)
        asked = body.get("model") if isinstance(body.get("model"), str) else None
        if asked:
            try:
                import task_choices
                task_choices.SEEN.note(["voice"], asked)          # what the Quick Switch Voice row says ("Managed here" once SkyrimNet sends multiproxy)
            except Exception:
                pass
        if asked and (asked.strip().lower() == "multiproxy" or asked.strip().lower().startswith("multiproxy/")):        # the reserved name (plain or multiproxy/<task>): the voice chosen in Quick Switch answers (the running voice IS that choice)
            if not service.voice_chosen() and quick_switch_in_use():
                service.log_refused("OpenAI-Compatible", asked, NO_VOICE_CHOSEN)
                return JSONResponse({"error": {"message": NO_VOICE_CHOSEN}}, status_code=400)
            asked = None
        wrong = service.wrong_voice(asked)
        if wrong:
            service.log_refused("OpenAI-Compatible", asked, wrong)
            return JSONResponse({"error": {"message": wrong}}, status_code=400)
        service.note_asked(asked)
        try:
            job = await service.start_parsed(parsed, ref_bytes, voice, "OpenAI-Compatible", asked)
        except VoiceEngineError as e:
            service.log_refused("OpenAI-Compatible", asked, e.message)
            return JSONResponse({"error": {"message": e.message}}, status_code=e.status)
        if not await service.wait_for_line(request, job):
            return Response(status_code=499)
        if job.error:
            return JSONResponse({"error": {"message": job.error}}, status_code=503)
        f = service.resolve(job.result_path)
        if f is None:
            return JSONResponse({"error": {"message": COULD_NOT_FINISH}}, status_code=502)
        wav = f.read_bytes()
        if str(body.get("response_format") or "").lower() == "json":          # the engine's own server answers {"data": <base64 WAV>} for this
            return {"data": base64.b64encode(wav).decode("ascii")}
        return Response(wav, media_type="audio/wav")

    @r.api_route("/gradio_api/{rest:path}", methods=["GET", "POST", "PUT", "DELETE", "HEAD"])
    async def other(rest: str):
        service.unrecognised += 1
        service.log(f"{UNRECOGNISED} ({rest[:60]})")
        return JSONResponse({"detail": UNRECOGNISED}, status_code=404)

    return r


def mount(app: FastAPI, service: VoiceService, xai_stt=None) -> None:
    """The voice routes at the main address (`/gradio_api/...`) and under `/voice`, plus a bare status route."""
    router = build_router(service)
    app.include_router(router)
    app.include_router(router, prefix="/voice")
    stt = stt_capture.build_router(service.log, xai_stt, talk=lambda: (service.on_talk(), service.on_speech()))             # speech to text: off = records the shape of a request, answers 501; on = stt_xai answers
    app.include_router(stt)
    app.include_router(stt, prefix="/voice")
    import voice_inworld                                                # (the Inworld-style streaming door, off until switched on: voice_inworld.py)
    voice_inworld.mount(app, service)

    @app.get("/voice/status")
    async def voice_status():
        return service.status()

    @app.get("/voice/health")
    @app.get("/voice/healthz")
    async def voice_health():
        """SkyrimNet's voice warm-up (its OpenAI-Compatible engine) asks GET <address>/health before the first line and counts anything but 200 as a failed warm-up
        (2026-12-03: it got 405 here). Always 200: MultiProxy is answering; whether the voice is ready is in the body (a line that can't be made says why itself)."""
        try:
            s = service.engine.status()
        except Exception:
            s = {}
        return {"status": "ok", "voice": s.get("state") or "unknown", "ready": bool(s.get("ready"))}
