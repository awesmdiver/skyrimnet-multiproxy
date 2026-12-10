"""Higgs voice engine manager (2026-10-02): fit check, install, run, stop, uninstall, status. One module, written so the Courier can reuse it.

It knows nothing about MultiProxy's web app or SkyrimNet: give it a folder, a `DownloadStore` and (optionally) a log redactor, and it
installs and runs the engine ("audio.cpp", ShugoAI, Apache-2.0) with the voice model ("Higgs TTS 3", Boson AI) on this device. Nothing is
bundled or re-hosted: the engine build and the model are fetched from their own sources by the player's device (`voice_downloads.py` keeps them).

Numbers here come from `docs/plans/2026-10-01-higgs-measurements.md` (RTX 5090 test device; every limit is a constant with the reason beside it).
"""
import asyncio
import base64
import binascii
import contextvars
import io
from contextlib import asynccontextmanager, contextmanager
import json
import os
import random
import re
import secrets
import shutil
import struct
import sys
import threading
from collections import deque
import time
import wave
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Callable, Optional

import aiohttp

import download_meter
import disk_reads
import gpu_choice
import hidden_process
import math
import program_uninstall
import voice_design
import voice_own
import voice_volume
import voice_profile
import safe_paths
import subprocess
from local_models import GpuInfo, LocalModelError, clean_text, detect_gpu, kill_tree_sync, old_driver_notice, unpack_archive, _free_port
from voice_downloads import DownloadStore, FileSpec, InternetSource, Source, link_or_copy

# ---------------------------------------------------------------------------------------------------------------------------------
# What is installed, and where it comes from
# ---------------------------------------------------------------------------------------------------------------------------------
ENGINE_VERSION = "v0.9.8"          # pinned: tested with this release (published 2026-12-08; was v0.9.7 until 2026-12-09, v0.9.6 until 2026-11-30, v0.9.5 until 2026-11-23, v0.9.0, git 795c45fb, before 2026-11-16); upstream releases fast, so a newer one is only ever offered after it's been tested
_RELEASE = "https://github.com/0xShug0/audio.cpp/releases/download/" + ENGINE_VERSION + "/"

MODEL_NAME = "higgs-audio-v3-tts-4b-q8_0.gguf"
MODEL = FileSpec(
    name=MODEL_NAME,
    # By the repository commit of 2026-10-05, like every other voice below, NEVER "main": the publisher re-uploaded this file on `main` after v0.9.2 (2026-10-19, "Refresh embedded GGUF specs";
    # 5,095,359,136 bytes, SHA-256 cfa5cc01...) and every new install that followed `main` was refused with "downloaded at the wrong size". This commit still serves the pinned file.
    url="https://huggingface.co/audio-cpp/audio.cpp-gguf/resolve/e36610ac69b5262e914a52635324050bee8f1ad2/Higgs-Audio-v3-TTS-4B-GGUF/" + MODEL_NAME,
    size=5_095_354_048,            # 4.75 GiB: the model sits in a subfolder on Hugging Face (the spec's "about 4.7 GB" was low)
    sha256="79746822045b5bf8f9ab2bda87b16cd3f8ea3d9e319cbcf887a87aa1b537a74a",   # Hugging Face's own LFS hash
)


# ---------------------------------------------------------------------------------------------------------------------------------
# Which voices the engine can speak with (the download is the same kind of thing for every one: a fixed HTTPS address, a pinned size and SHA-256)
# ---------------------------------------------------------------------------------------------------------------------------------
# The engine's own README at the v0.9.0 tag lists `qwen3_tts` and `chatterbox` as supported model families (tasks "TTS, Clone"; read 2026-10-06), and the model files below were all
# uploaded to the engine's Hugging Face repository before this engine build (v0.9.0, 2026-09-30) was cut. The address names the repository's commit of 2026-10-05,
# so it can never move under us; the SHA-256 is Hugging Face's own LFS hash for the file.
_HF_VOICES = "https://huggingface.co/audio-cpp/audio.cpp-gguf/resolve/e36610ac69b5262e914a52635324050bee8f1ad2/"


# The model that works out the words spoken in a Qwen3-TTS reference clip (the engine's own `qwen3_asr` family, task `asr`; Apache-2.0, the Qwen team). Installed with the
# Qwen3-TTS voice, from the same repository commit. The 16-bit file (not the 8-bit one) because the engine's own notes say 8-bit can make the language guess less reliable and
# the player's clips are in any language; it is a 0.6B model, so the extra size costs little speed. Size and SHA-256 are Hugging Face's own listing for the file.
ASR_ID = "qwen3asr"
ASR_FILE = FileSpec(name="qwen3-asr-0.6b-f16.gguf", url=_HF_VOICES + "Qwen3-ASR-0.6B-GGUF/qwen3-asr-0.6b-f16.gguf",
                    size=1_880_642_016, sha256="5472337d26df8e58fdfabc3ae58a149fbb200578c576b4c660f2985c07da1736")
ASR_LOAD_SECONDS = 60             # waiting for the transcription program to load its model (a 1.9 GB file)
ASR_RUN_SECONDS = 60              # one clip's transcription (a clip is at most 30 s of sound)

# Breeze TTS 2 (BreezeBlue; the engine's own `breeze_tts` family): the Q8_0 file, the license and the notice that sit next to it in the engine's Hugging Face directory `Breeze-TTS-2-GGUF`.
# Pinned by the repository commit of 2026-11-15 (never `main`: the publisher re-uploads files there); size and SHA-256 are Hugging Face's listing for that commit, and the model file
# and both text files were downloaded and hashed again here (2026-11-16): equal. The model is under the BreezeBlue Research and Non-Commercial License: MultiProxy never bundles or
# hosts it, the person downloads it after accepting the license on the voice card, and the license text and notice are kept beside it (as that license asks of anyone who hands the files on).
_HF_BREEZE = "https://huggingface.co/audio-cpp/audio.cpp-gguf/resolve/7a103b33f04120535bdfe97b5f65b79d3c90d708/Breeze-TTS-2-GGUF/"
BREEZE_MODEL = FileSpec(name="breeze-tts-2-q8_0.gguf", url=_HF_BREEZE + "breeze-tts-2-q8_0.gguf", size=5_079_670_336,
                        sha256="b17b89b1c21107c44e8d556ab0a856d7acd06bdd0c914e68e0e57f6e33f555a3")
# The two other files Breeze's "How it should sound" choice can run (2026-11-19), from the SAME pinned commit as the Q8_0 file above (the repository's head was still that commit on 2026-11-19);
# size and SHA-256 are Hugging Face's listing for it, and the copies used for the speed trial were hashed again here: equal. Q4_K is a finished smaller file; bf16 is the full-quality
# file that the engine converts when the voice starts (its own `weight_type` setting: q8_0 or f16).
BREEZE_Q4K = FileSpec(name="breeze-tts-2-q4_k.gguf", url=_HF_BREEZE + "breeze-tts-2-q4_k.gguf", size=4_459_531_840,
                      sha256="6d6cd66dc487c6843f8797e1e569ad0e3a2dc341e03e4be69330aae5c81920bd")
BREEZE_BF16 = FileSpec(name="breeze-tts-2-bf16.gguf", url=_HF_BREEZE + "breeze-tts-2-bf16.gguf", size=7_342_918_784,
                       sha256="5620623371e2011e9bb22389f12252d3969061adad139b3cdda6b1473a82a0d5")
BREEZE_LICENSE_FILES = (
    FileSpec(name="breeze-tts-2-LICENSE.txt", url=_HF_BREEZE + "LICENSE", size=18_718, sha256="44c5d53ee309bc36b5ea3ec2144abc6f3996ce431dedbe262f302a85956bc94b"),
    FileSpec(name="breeze-tts-2-NOTICE.txt", url=_HF_BREEZE + "NOTICE", size=146, sha256="c03e2ed6cde7844a6b4336f548b362a7bd28fa1d72b9d8f4ce886e9f0a72d8d5"),
)
# The license page on Hugging Face (the same commit): what the card's "license" link opens.
BREEZE_LICENSE_URL = "https://huggingface.co/audio-cpp/audio.cpp-gguf/blob/7a103b33f04120535bdfe97b5f65b79d3c90d708/Breeze-TTS-2-GGUF/LICENSE"

# Fish Audio S2 Pro (Fish Audio / 39 AI, INC.; the engine's own `fish_audio` family), added 2026-12-09 (docs/experiments/fish-audio.md): the Q8_0 file from the engine's Hugging Face directory
# `Fish-Audio-S2-Pro-GGUF`, pinned by the repository commit used for the listening test (never `main`); size and SHA-256 are Hugging Face's listing and the copy used for the test was
# hashed again (equal). The engine's repository has only Q8_0 and BF16 for it (no smaller build), so only Q8_0 is offered. The directory has no licence file of its own: the licence is the
# model page's `LICENSE.md` (fishaudio/s2-pro, pinned by that repository's commit of 2026-03-11; size and SHA-256 hashed again here), and its Notice is the one line the licence asks to be kept
# with the files (FISH_NOTICE, written beside the model by the install). The model is under the Fish Audio Research License (personal, non-commercial use; commercial use needs Fish's own
# licence): MultiProxy never bundles or hosts it, the person downloads it after accepting the licence on the voice card, and the interface and Help show "Built with Fish Audio".
_HF_FISH = "https://huggingface.co/audio-cpp/audio.cpp-gguf/resolve/445cb2157d72040b54cff1809424bd072fa9707b/Fish-Audio-S2-Pro-GGUF/"
FISH_MODEL = FileSpec(name="fish-audio-s2-pro-q8_0.gguf", url=_HF_FISH + "fish-audio-s2-pro-q8_0.gguf", size=6_317_915_552,
                      sha256="4f051347079cfb61f9ef2996f67057229e486fefce31374721b5690940dfc34a")
_FISH_LICENSE_COMMIT = "1de9996b6be38b745688de084d87a5633f714e4e"
FISH_LICENSE_FILES = (
    FileSpec(name="fish-audio-s2-pro-LICENSE.md", url=f"https://huggingface.co/fishaudio/s2-pro/resolve/{_FISH_LICENSE_COMMIT}/LICENSE.md", size=10_360,
             sha256="aa7d9206e9d710590987a3636934f643529c00cd490323594e6206aaa0c32d80"),
)
FISH_LICENSE_URL = f"https://huggingface.co/fishaudio/s2-pro/blob/{_FISH_LICENSE_COMMIT}/LICENSE.md"
FISH_NOTICE = ("fish-audio-s2-pro-NOTICE.txt", "This model is licensed under the Fish Audio Research License, Copyright \u00a9 39 AI, INC. All Rights Reserved.\n")
FISH_STREAM_RATE = 44100          # Fish's streamed pieces carry no sample rate and are 44.1 kHz (found 2026-12-08: read as 24 kHz they play 1.84 times too slow)

# "Emotion strength" (Breeze only): the engine's own `guidance_scale` request option (a float; 1 is the engine's own default and costs nothing, anything else doubles the work per step).
# The player picks a whole number 1 to 10 on the Voice tab. A line that carries a direction (an emotion or style tag) is sent with it when the number is above the lowest (1); any other line
# is sent without it. A player who has picked no number gets EMOTION_STRENGTH_DEFAULT (at 1, moods barely come through). Measured on an RTX 5090: about +0.15 to 0.35 s per line and +0.25 GB of graphics memory at any value above 1. It changes how the line is DELIVERED, and how loud it is: measured 2026-12-08 (docs/plans/2026-12-08-quiet-voices.md), on Breeze a whisper comes out about 7 dB under the same voice's plain line at strength 4 and about 10 dB (up to 19) at 10, a shout 10 dB over at 4 and 16 dB over at 10. Voice volume (voice_volume.py) never levels the finished line, so these stay.
EMOTION_STRENGTH_MIN = 1          # sends nothing to the engine
EMOTION_STRENGTH_DEFAULT = 4      # what an untouched setting is
EMOTION_STRENGTH_MAX = 10


def clean_strength(v: Any) -> int:
    """A saved or sent emotion strength as a whole number from EMOTION_STRENGTH_MIN to EMOTION_STRENGTH_MAX; anything that is not a number is the default."""
    try:
        n = int(round(float(v)))
    except (TypeError, ValueError, OverflowError):
        return EMOTION_STRENGTH_DEFAULT
    return max(EMOTION_STRENGTH_MIN, min(EMOTION_STRENGTH_MAX, n))


# What each Higgs-style tag means as a spoken direction, for a voice that takes a free-text `instruct` (Breeze). A tag that has no entry here (pauses, sound effects, "expressive")
# is dropped. Measured 2026-11-16: on audio.cpp v0.9.5 a direction changes the audio (a "slowly and sadly" line was 60 % longer); v0.9.0 ignored it.
DIRECTIONS = {
    "emotion:affection": "warmly and tenderly", "emotion:amusement": "amused, with a smile in the voice", "emotion:anger": "angrily", "emotion:arousal": "in a low, breathy, intimate voice",
    "emotion:awe": "in awe, hushed and amazed", "emotion:bitterness": "bitterly", "emotion:confusion": "confused and unsure", "emotion:contemplation": "thoughtfully and slowly",
    "emotion:contentment": "calm and content", "emotion:determination": "firmly, with determination", "emotion:disgust": "with disgust", "emotion:elation": "joyfully and excited",
    "emotion:enthusiasm": "enthusiastically", "emotion:fear": "fearfully, with a shaky voice", "emotion:helplessness": "helpless and defeated", "emotion:longing": "wistfully, with longing",
    "emotion:pride": "proudly", "emotion:relief": "with relief, as if letting out a breath", "emotion:sadness": "sadly", "emotion:shame": "ashamed and quiet", "emotion:surprise": "with surprise",
    "style:singing": "in a singing voice", "style:shouting": "shouting loudly", "style:whispering": "in a whisper",
    "prosody:speed_very_slow": "very slowly", "prosody:speed_slow": "slowly", "prosody:speed_fast": "quickly", "prosody:speed_very_fast": "very quickly",
    "prosody:pitch_low": "in a low pitch", "prosody:pitch_high": "in a high pitch",
}
_NATIVE_PIPE_TAG = re.compile(r"<\|\s*([a-z]+)\s*:\s*([a-z_]+)\s*\|>", re.I)


_WEAKER_SPEED = {"prosody:speed_slow": "prosody:speed_very_slow", "prosody:speed_fast": "prosody:speed_very_fast"}      # a speed that a stronger one in the same line replaces
_FILLER = {"a", "an", "and", "as", "if", "in", "of", "the", "with"}


MOOD_WORDS_MAX = 120          # the most characters the player's own words for one mood may have (Voice tab, "How each mood sounds")
PERSON_NAME_MAX = 80          # the longest name a person's own emotion strength is kept under
PEOPLE_MAX = 200              # the most people with their own emotion strength
# The player's own words for the moods, sent with a line by the main device (`moods` in a Courier speech or preview request) while that line is made here. Unset: this device's own.
LINE_MOODS: contextvars.ContextVar = contextvars.ContextVar("multiproxy_line_moods", default=None)


def clean_mood_words(v: Any) -> str:
    """The player's words for one mood as they are kept: one line, spaces tidied, at most MOOD_WORDS_MAX characters. "" (empty or not text) means the built-in words."""
    if not isinstance(v, str):
        return ""
    return " ".join(v.split())[:MOOD_WORDS_MAX].strip()


def clean_moods(d: Any) -> dict:
    """{mood key: words} with only the keys DIRECTIONS knows and words that are not empty and not the built-in ones. Anything else is dropped (never an error)."""
    out = {}
    if isinstance(d, dict):
        for k, v in d.items():
            words = clean_mood_words(v)
            if k in DIRECTIONS and words and words != DIRECTIONS[k]:
                out[k] = words
    return out


def clean_person_name(v: Any) -> str:
    """A person's name as it is kept (as first typed, spaces tidied); "" when it is not a name."""
    return " ".join(str(v).split())[:PERSON_NAME_MAX].strip() if isinstance(v, str) else ""


def clean_people(d: Any) -> dict:
    """{name: 1 to 10}: names tidied, one entry per name whatever its case (the first kept), numbers cleaned, at most PEOPLE_MAX."""
    out: dict = {}
    seen: set = set()
    if isinstance(d, dict):
        for k, v in d.items():
            name = clean_person_name(k)
            if name and name.casefold() not in seen and len(out) < PEOPLE_MAX:
                seen.add(name.casefold())
                out[name] = clean_strength(v)
    return out


# Free-form tags (SkyrimNet 1.4.2, "Allow Freeform Audio Tags"): words in square brackets that are not one of the 43 ("[half whispering]", "[half-whispering]"). Tried on Breeze
# 2026-12-08 (docs/experiments/2026-12-08-breeze-custom-tags.md). They come from an AI, so they are data: only letters, digits, commas, apostrophes and hyphens are kept, and the
# length is capped before they become a direction.
FREE_TAG = re.compile(r"\[+([^\[\]\n]*)\]+")
FREE_WORDS_MAX = 60           # the most characters one free-form tag may add to a direction
FREE_ALL_MAX = 120            # the most for all of a line's free-form tags together
_SAY_TAG = re.compile(r"<\|say:([^|<>]*)\|>")
_SAY_OR_BRACKET = re.compile(_SAY_TAG.pattern + "|" + FREE_TAG.pattern)          # <|say:...|>: how the main device hands a free-form tag to the engine's device (an older Courier removes it)
_KIND_PREFIX = re.compile(r"(?:emotion|prosody|style|sfx)\s*-", re.I)
# A sound is not a way of speaking: it is never made into a direction. A voice that takes directions keeps it in the line.
_SOUND_VERBS = frozenset(("laughs", "chuckles", "giggles", "sighs", "gasps", "coughs", "sniffs", "sneezes", "groans", "yawns", "snorts", "sobs", "cries", "screams", "burps", "hums",
                          "gulps", "whimpers", "pants", "clears"))
_SOUND_NAMES = frozenset(("laugh", "laughter", "chuckle", "giggle", "sigh", "gasp", "cough", "sniff", "sneeze", "groan", "yawn", "snort", "sob", "cry", "scream", "burp", "hum",
                          "gulp", "whimper", "clear throat", "clears throat"))


def is_free_tag(inner: str) -> bool:
    """Is what stands between square brackets a free-form tag? It has a letter and is not one of the model's own tags or a garbled one ("[emotion-zzz]", "[style-a!b]")."""
    s = (inner or "").strip()
    if not any(c.isalpha() for c in s) or _KIND_PREFIX.match(s):
        return False
    return not (" " not in s and "-" in s and ("!" in s or ":" in s))


def free_words(inner: str) -> str:
    """A free-form tag's words as they may be said to a voice: one tidy line, at most FREE_WORDS_MAX characters, cut between words. "[half-whispering]" is "half whispering"."""
    s = (inner or "").strip().replace("\u2019", "'")
    if " " not in s:
        s = s.replace("-", " ")
    s = " ".join("".join(c if c.isalnum() or c in ",'-" else " " for c in s).split())
    if len(s) > FREE_WORDS_MAX:
        cut = s[:FREE_WORDS_MAX + 1]
        s = cut.rsplit(" ", 1)[0] if " " in cut else cut[:FREE_WORDS_MAX]
    return s.strip(" ,'-")


def is_sound(words: str) -> bool:
    w = (words or "").lower().split()
    return bool(w) and (" ".join(w) in _SOUND_NAMES or (len(w) <= 3 and w[0] in _SOUND_VERBS))


# Fish Audio takes a direction as a word in square brackets inside the line (docs/experiments/data/fish-audio/measure-tags.json, 2026-12-08: none of 58 tagged lines read its bracket aloud, every
# word right). The one-word spellings below are the ones measured for 12 moods and 5 sounds; the rest follow the same pattern and were not heard (a listener's call). Speeds and pitches are kept
# although the length did not change for slow and fast in that test. Anything not here is dropped, never read aloud.
BRACKET_WORDS = {
    "emotion:affection": "warm", "emotion:amusement": "amused", "emotion:anger": "angry", "emotion:arousal": "breathy", "emotion:awe": "awed", "emotion:bitterness": "bitter",
    "emotion:confusion": "confused", "emotion:contemplation": "thoughtful", "emotion:contentment": "content", "emotion:determination": "determined", "emotion:disgust": "disgusted",
    "emotion:elation": "joyful", "emotion:enthusiasm": "excited", "emotion:fear": "scared", "emotion:helplessness": "helpless", "emotion:longing": "wistful", "emotion:pride": "proud",
    "emotion:relief": "relieved", "emotion:sadness": "sad", "emotion:shame": "ashamed", "emotion:surprise": "surprised",
    "style:singing": "singing", "style:shouting": "shouting", "style:whispering": "whispering",
    "prosody:speed_very_slow": "very slow", "prosody:speed_slow": "slow", "prosody:speed_fast": "fast", "prosody:speed_very_fast": "very fast",
    "prosody:pitch_low": "low voice", "prosody:pitch_high": "high voice", "prosody:pause": "pause", "prosody:long_pause": "pause",
    "sfx:laughter": "laughing", "sfx:sigh": "sigh", "sfx:cough": "clears throat", "sfx:crying": "crying", "sfx:screaming": "screaming",
}
BRACKET_FREE_MAX = 120        # the most characters all of a line's free-form tags may add (the same cap as a Breeze direction)


def bracket_line(text: str) -> str:
    """A line for a voice that takes its directions as words in square brackets (Fish Audio): each of SkyrimNet's <|kind:name|> tags becomes its one word in brackets (BRACKET_WORDS; one
    bracket per tag, a tag with no word is removed), a free-form tag (an AI's own words) stays as a bracket of tidy words, and no <|...|> tag is left (Fish reads them aloud)."""
    used = 0

    def pipe(m: "re.Match") -> str:
        word = BRACKET_WORDS.get(f"{m.group(1).lower()}:{m.group(2).lower()}")
        return f"\x01{word}\x02" if word else "\x00"

    def free(m: "re.Match") -> str:
        nonlocal used
        inner = m.group(1)
        if not is_free_tag(inner):
            return m.group(0)
        words = free_words(inner)
        if not words or used + len(words) > BRACKET_FREE_MAX:
            return "\x00"
        used += len(words)
        return f"\x01{words}\x02"

    marked = (text or "").replace("\x00", "").replace("\x01", "").replace("\x02", "")
    marked = FREE_TAG.sub(free, marked)                            # (the AI's own words first, while the line still holds only the brackets it sent)
    marked = _NATIVE_PIPE_TAG.sub(pipe, marked)
    marked = _SAY_TAG.sub("\x00", marked)
    marked = _ANY_TAG.sub("\x00", marked)                         # any other <|...|> shape: never read aloud
    marked = _drop_marks(marked) if "\x00" in marked else marked
    marked = re.sub(r"(?<=[^\s\x01\x02])\x01", " \x01", marked)             # a space before a bracket, and one after it (the way the tags were measured: "[scared] I did not expect ...")
    marked = re.sub(r"\x02(?=[^\s.,;:!?])", "\x02 ", marked)
    return marked.replace("\x01", "[").replace("\x02", "]").strip()


def free_tags_of(vm) -> str:
    """What a voice does with a free-form tag: "keep" (the player's own voice with Mood tags set to Keep, or a voice we know nothing about: left as it came), "direct" (it takes
    directions: the words become one) or "remove"."""
    if vm is None or (vm.custom and vm.uses_tags):
        return "keep"
    if vm.brackets:
        return "bracket"          # Fish Audio: the words stay as brackets (bracket_line tidies them)
    return "direct" if vm.directions else "remove"


def drop_free_tags(text: str, keep_sounds: bool = False, dropped: Optional[list] = None) -> str:
    """The line without its free-form tags (with `keep_sounds`, "[laughs]" and the like stay). The text around each is tidied as `remove_tags` does. `dropped` collects what went."""
    def mark(m: "re.Match") -> str:
        if not is_free_tag(m.group(1)) or (keep_sounds and is_sound(free_words(m.group(1)))):
            return m.group(0)
        if dropped is not None:
            dropped.append(m.group(0))
        return "\x00"
    marked = FREE_TAG.sub(mark, text.replace("\x00", ""))
    return _drop_marks(marked) if "\x00" in marked else text


def _drop_marks(marked: str) -> str:
    """`marked` without its \\x00 marks (where a tag stood), keeping one comma of "Wait, <tag>, fine"."""
    return _cut_out(_FREE_MARK, re.sub(r",(?:\s*\x00)+(?=[,.;:!?])", "", marked)).strip()


def direction_words(text: str, moods: Optional[dict] = None) -> tuple:
    """(the built-in moods' words, the free-form tags' words) of a line, in the order the tags came (see direction_from_tags)."""
    keys = [f"{kind.lower()}:{name.lower()}" for kind, name in _NATIVE_PIPE_TAG.findall(text or "")]
    mine = moods or {}                                          # the player's own words for some moods (clean_moods); the rest are the built-in ones
    parts: list = []
    said: set = set()
    for key in keys:
        words = (mine.get(key) or DIRECTIONS.get(key)) if key in DIRECTIONS else None
        if not words or _WEAKER_SPEED.get(key) in keys:
            continue
        new = set(re.findall(r"[a-z]+", words.lower())) - _FILLER
        if new <= said:
            continue
        parts.append(words)
        said |= new
    custom: list = []
    for m in _SAY_OR_BRACKET.finditer(text or ""):
        inner = m.group(1) if m.group(1) is not None else m.group(2)
        words = free_words(inner) if is_free_tag(inner) else ""
        new = set(re.findall(r"[^\W_]+", words.lower())) - _FILLER
        if not words or is_sound(words) or new <= said or len(", ".join(custom + [words])) > FREE_ALL_MAX:
            continue
        custom.append(words)
        said |= new
    return parts, custom


def direction_from_tags(text: str, moods: Optional[dict] = None) -> str:
    """The spoken direction the tags in a line stand for ("Speak fearfully, with a shaky voice."), or "" when none of them has one, in the order the tags came. A wording is left out
    when its words are already said ("slowly" after "thoughtfully and slowly"), and of two speeds the same way only the stronger is kept ("very slowly" over "slowly"), so a line with
    many tags never reads "slowly, slowly, very slowly" (2026-12-05). Free-form tags follow in their own sentence ("Say it out of breath."), after the built-in moods."""
    parts, custom = direction_words(text, moods)
    return " ".join(lead + ", ".join(group) + "." for lead, group in (("Speak ", parts), ("Say it ", custom)) if group)


def spoken_parts(vm, text: str, moods: Optional[dict] = None) -> tuple:
    """(what the engine is given to speak, the spoken direction or "") for a line that already went through the tag conversion. THE one place this is decided: every real line
    goes through it (`_speech_body`, on this device and on a Courier), and so does Quick Test's "What the voice hears", so the preview can't say something other than what is spoken.
    `moods`: the player's own words for some moods (Voice tab, "How each mood sounds")."""
    if vm.brackets:
        return bracket_line(text), ""                           # Fish Audio: the directions are words in the line; it takes no `instruct`
    direction = direction_from_tags(text, moods) if vm.directions else ""
    free = free_tags_of(vm)
    said = free == "direct" and "<|say:" in text
    if said:
        text = _drop_marks(_SAY_TAG.sub("\x00", text))          # (already read into the direction above)
    if not vm.uses_tags:
        text = remove_tags(text)                                # only Higgs knows the <|emotion:fear|> tags: anywhere else they would be read out loud
    if free != "keep":
        text = drop_free_tags(text, keep_sounds=free == "direct")          # a free-form tag is never read aloud
    if said:
        text = text.strip()
    return text, direction


TASKS = ("vad", "asr", "diar", "sep", "gen", "tts", "clon", "vc", "s2s", "align", "vdes", "spk", "svc", "midi")   # the task names the real engine (audio.cpp v0.9.0) accepts in server.json


@dataclass(frozen=True)
class Take:
    """One way a voice model can run ("How it should sound", Breeze only): which file, the engine settings that go with it, the graphics memory the check uses, and the words the card
    shows. The speed is a WORD from the order the four ways measured in (docs/plans/2026-11-18-breeze-speed.md, taken on one fast card): never a number of seconds, because the
    seconds are that card's, not the player's (standing order, 2026-11-21). The player's own time comes from their own lines: see VoiceEngine.note_own_time."""
    key: str
    label: str                # the card's name for it
    one_line: str             # how it sounds, in plain words
    file: FileSpec
    options: tuple            # the engine settings for this take (same shape as VoiceModel.options; it replaces them)
    vram_bytes: int           # what the memory check uses: the measured figure plus a little room
    vram_vulkan_bytes: int
    speed: str                # a speed word compared with the other ways: Quickest, Quick, A little slower or Slowest (SPEED_WORDS)
    memory_text: str
    converts: bool = False    # the engine converts the file when the voice starts (about 20 s on the trial card): the start is allowed longer


@dataclass(frozen=True)
class VoiceModel:
    key: str
    name: str                 # how a sentence names it: "Higgs voice"
    label: str                # the picker's short name
    one_line: str             # the picker's plain line
    file: FileSpec
    family: str               # the engine's own family name (server.json)
    task: str                 # the engine's task in server.json: "tts" for Higgs and Qwen3-TTS (a request's `voice_ref` makes them copy a voice); "clon" for Chatterbox, which the engine refuses to load as "tts" (its loader: "Chatterbox supports VoiceCloning and VoiceConversion"). The real v0.9.0 engine's own list is exactly TASKS below; it spells the task "clon", and refuses "clone"
    engine_id: str            # the model id in server.json and in every speech request
    vram_bytes: int           # graphics memory it takes (a warning, never a refusal)
    vram_vulkan_bytes: int
    ram_bytes: int
    license_version: str      # bump when the license text changes: every PC is asked again for that model
    license_who: str          # whose license the player accepts
    license_url: str
    license_note: str = ""    # one plain extra line shown with the license (empty: none)
    uses_tags: bool = False   # only Higgs understands <|emotion:fear|> style tags; for the others they are removed before the line is spoken
    needs_words: bool = False # Qwen3-TTS: its voice-copy mode refuses a clip without the words spoken in it (the engine: "voice clone ICL mode requires reference text")
    needs_clip: bool = False  # the two that always speak in a sample's voice: a line with no voice clip is refused
    options: tuple = ()       # extra settings the engine wants for this model: (("load_options", {...}), ("session_options", {...})); none are known to be needed
    companion: Optional[FileSpec] = None   # a second model installed WITH this voice and shown as part of it (Qwen3-TTS: the one that works out a clip's words)
    licence_files: tuple = ()  # the license text and notice kept beside the model file (Breeze: its license asks for them to go with the files); small, pinned like any file
    directions: bool = False   # takes a free-text `instruct` ("Speak slowly and sadly."): the line's tags are turned into one (DIRECTIONS) instead of just being removed
    takes: tuple = ()          # the ways it can run (Take); empty for a voice with only one. The row's own `file`, `options` and `vram_*` are the default take's (nothing changes for anyone who never chooses)
    default_take: str = ""
    new: bool = False          # shown with a "New" tag on the card's voice list for one release
    retired: bool = False      # no longer offered to a device that does not have it already (it keeps working where it is installed); `warning` is its one line on the card
    warning: str = ""
    extra_body: tuple = ()     # extra request settings this voice always wants, as (name, value) pairs (MOSS: how long a line may be)
    custom: bool = False       # the player's own model of a kind that is not on the list (voice_profile.py): nothing about it is known beyond the engine's description
    clones: bool = True        # False (custom only): no voice clip is sent
    sends_words: bool = True   # False (custom only): the clip's transcript is never sent
    brackets: bool = False     # takes a direction as words in square brackets inside the line ("[whispering] ...", Fish Audio): the tags are turned into those words (BRACKET_WORDS); `instruct`, guidance and speed are ignored by it
    stream_rate: int = 24000   # the sample rate of this voice's streamed pieces (the engine does not say): Breeze 24 kHz, Fish Audio 44.1 kHz
    notice: tuple = ()         # (file name, text) of a notice written beside the model by the install, when the licence asks for one that the publisher has no file for (Fish Audio)
    built_with: str = ""       # "Built with ..." shown where the voice is shown and in Help, when its licence asks for it
    design: str = ""           # how it invents a new voice from a description (voice_design.py): "bracket" | "paren" | "second"; a voice with `directions` uses "instruct"; "" otherwise: it can't
    design_file: Optional[FileSpec] = None   # "second" only: the extra model that invents (downloaded when the player asks, never with the voice)

    def take(self, key: Optional[str]) -> Optional[Take]:
        return next((t for t in self.takes if t.key == key), None)

    def with_take(self, key: Optional[str]) -> "VoiceModel":
        """This row as it is when run the way `key` says (its file, settings and memory figure); the row itself for the default take, for no takes and for a key it doesn't know."""
        t = self.take(key)
        if t is None or key == self.default_take:
            return self
        return replace(self, file=t.file, options=t.options, vram_bytes=t.vram_bytes, vram_vulkan_bytes=t.vram_vulkan_bytes)

    def model_files(self) -> tuple:
        """Every model file of this voice (its own, then each take's), without repeats: what "installed", "remove" and the Courier's file list have to know."""
        out, seen = [], set()
        for f in (self.file,) + tuple(t.file for t in self.takes):
            if f.name not in seen:
                seen.add(f.name)
                out.append(f)
        return tuple(out)

    def paper_names(self) -> list:
        """The names of the licence text and notice kept beside the model (what the Models tab lists as its papers)."""
        return [f.name for f in self.licence_files] + ([self.notice[0]] if self.notice else [])

    def design_files(self) -> tuple:
        """The extra file(s) only needed to invent new voices (Qwen3-TTS). Never installed with the voice: the player asks for them (choose_design_file)."""
        return (self.design_file,) if self.design_file is not None else ()

    def extra_files(self) -> tuple:
        """Every file that is installed WITH this voice besides its model: the companion model, then the license files."""
        return ((self.companion,) if self.companion is not None else ()) + tuple(self.licence_files)


SPEED_WORDS = ("Fastest", "Fast", "Moderate", "Slowest")      # the only speed claims the cards make: an order, never seconds (2026-11-23 words; the order is the measured one: Quickest, More natural, Standard, Most natural)
OWN_SHORT_LINE_MS = (1000, 4000)   # a line that speaks for 1 to 4 seconds is "a short line" when the player's own time is worked out (under 1 s is MultiProxy's own "Hm." that prepares a voice clip)
OWN_TIMES_KEPT = 10            # how many of the player's own short-line times are kept per way of running (the card shows their middle one)
GIB = 1024**3
# How many voices Breeze keeps prepared (audio.cpp's `breeze_tts.reference_cache_slots`, default 1, minimum 0, no upper limit in its model_specs/breeze_tts.json). The same
# for every "How it should sound" row, and for voice_service's CLIP_PLACES / PREPARE_MODELS. Measured 2026-12-03 (engine v0.9.7, CUDA 13.3, Q8_0, RTX 5090, 8 to 128 voices of
# 10, 20 and 30 s): the server's own graphics memory stayed within 20 MB from 8 to 128 prepared voices (4,566 to 4,588 MB, the Windows per-process counter) and its system
# memory moved the same with 16 slots as with 128, so a prepared voice costs well under 1 MB and nothing is added to the memory figures. A remembered voice: 0.5 to 0.6 s for
# a 5-word line; one worked out again: 1.2 s. So a busy scene (a tavern, a court) of up to 128 speakers keeps every voice ready. TECHNICAL.md, "Breeze keeps 128 voices ready".
BREEZE_VOICE_SLOTS = 128

CUSTOM_MODELS: dict = {}          # the players' own voices this program knows of (this device's, and the ones other devices report): key -> VoiceModel
PROFILE_PREFIX = "myown-"


class _Models(dict):
    """The listed voices. Looking ONE up also finds a player's own voice; going through them all (the lists, the downloads) only ever gives the listed ones."""

    def __missing__(self, key):
        return CUSTOM_MODELS[key]

    def __contains__(self, key):
        return dict.__contains__(self, key) or key in CUSTOM_MODELS

    def get(self, key, default=None):
        return self[key] if key in self else default


# The Qwen3-TTS VoiceDesign model (Apache-2.0): the speaking (Base) file refuses to speak without a clip, this one invents a voice from a description and cannot copy one.
# The file that was tried on 2026-12-09, by size and SHA-256 (the older repository commit has a different file of the same name).
QWEN_DESIGN_FILE = FileSpec(name="qwen3-tts-12hz-1.7b-voicedesign-q8_0.gguf",
                            url="https://huggingface.co/audio-cpp/audio.cpp-gguf/resolve/445cb2157d72040b54cff1809424bd072fa9707b/Qwen3-TTS-12Hz-1.7B-VoiceDesign-GGUF/qwen3-tts-12hz-1.7b-voicedesign-q8_0.gguf",
                            size=2_817_000_064, sha256="b86e03d1d2077bbaed157ab7a7fc646c3e309e69afa52c5e1c86b622b4715057")


VOICE_MODELS = {
    "higgs": VoiceModel(
        "higgs", "Higgs voice", "Higgs", "Expressive voices with emotions. Needs a recent graphics card with about 6 GB of memory.", MODEL, "higgs_audio_tts", "tts", "higgs",
        int(5.5 * GIB), int(6.1 * GIB), 6 * GIB, "higgs-audio-v3-2026-10", "Boson AI", "https://huggingface.co/bosonai/higgs-tts-3-4b/blob/main/LICENSE",
        "Higgs is for personal, non-commercial use. MultiProxy downloads the voice model for you.",
        uses_tags=True),
    # Measured by the engine's own report (CUDA, Q8): 6.4 GiB for Qwen3-TTS, 4.3 GiB for Chatterbox; the Vulkan figures and the ordinary-memory figures are estimates.
    "qwen3tts": VoiceModel(
        "qwen3tts", "Qwen3-TTS voice", "Qwen3-TTS", "Clear voices that copy a short clip. Many languages. Needs about 7 GB of graphics memory.",
        FileSpec(name="qwen3-tts-12hz-1.7b-base-q8_0_v2.gguf", url=_HF_VOICES + "Qwen3-TTS-12Hz-1.7B-Base-GGUF/qwen3-tts-12hz-1.7b-base-q8_0_v2.gguf",
                 size=2_695_175_104, sha256="b55e06c7890d43c208d15aed8b4ed3f18215f295e47d5960e061b15bff338ab0"),
        "qwen3_tts", "tts", "qwen3tts", int(6.4 * GIB), int(7.0 * GIB), 6 * GIB, "qwen3-tts-apache-2026-10", "Qwen team (Alibaba)",
        "https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-Base", needs_clip=True, needs_words=True, companion=ASR_FILE,
        # The engine keeps the prepared form of ONE voice clip by default, so characters taking turns paid the clip's work on every line (measured 2026-11-19, RTX 5090: 3.2 to 4.1 s for a short line
        # with 10 s clips, 6 to 8 s with 20 s, 8.5 to 9.8 s with 30 s). 4 slots is the smallest number that makes every later line of up to four characters as fast as a repeat (0.6 s, 0.7 s, 1.0 s):
        # 2 slots changed nothing with four voices (they push each other out), 8 and 16 were no faster. No graphics memory cost showed (peak over what was in use with four 30 s clips: 5.0 GiB with
        # 4 slots, 5.5 GiB without; the figure above, 6.4 GiB, already covers it). The option works only WITH the family prefix (the bare name is accepted and does nothing).
        # 128 since 2026-12-09 (pinned voices): memory stayed flat up to 256 prepared voices (docs/experiments/2026-12-09-prepared-voice-slots.md); 128 is the most for any voice (director).
        options=(("session_options", {"qwen3_tts.voice_prompt_cache_slots": 128}),),
        design="second", design_file=QWEN_DESIGN_FILE),
    # VoxCPM2 and MOSS-TTS Nano (2026-11-21): from the same repository commit as Qwen3-TTS, by size and SHA-256 (Hugging Face's listing, and the copies used for the listening test were hashed again: equal).
    # Both are Apache-2.0 (VoxCPM2: OpenBMB's model card; MOSS-TTS Nano: the OpenMOSS repository's LICENSE file, Apache License 2.0). Measured on the RTX 5090 (CUDA, Q8_0, engine v0.9.5) as the whole card's
    # increase: VoxCPM2 +3.2 GB loaded and +4.0 GB speaking, MOSS +0.7 GB and +1.0 to 1.6 GB; the figures here are the peak plus about half a GB of room. The Vulkan and ordinary-memory figures are estimates.
    # Neither needs a clip (a line with none is spoken in the model's own voice), neither needs the words of a clip, and neither takes a direction: `instruct` is accepted and ignored by both.
    "voxcpm2": VoiceModel(
        "voxcpm2", "VoxCPM2 voice", "VoxCPM2", "Copies a voice from a short clip.",
        FileSpec(name="voxcpm2-q8_0.gguf", url=_HF_VOICES + "VoxCPM2-GGUF/voxcpm2-q8_0.gguf",
                 size=2_955_000_480, sha256="c8e01ab4416011e12a28f24ede298a1aa5ce64b43f8e8aaad53b1e2fe7c96432"),
        "voxcpm2", "tts", "voxcpm2", int(4.5 * GIB), int(5.0 * GIB), 4 * GIB, "voxcpm2-apache-2026-11", "OpenBMB",
        "https://huggingface.co/openbmb/VoxCPM2", new=True, design="paren"),
    "mossnano": VoiceModel(
        "mossnano", "MOSS-TTS Nano voice", "MOSS-TTS Nano", "For PCs that are short on graphics memory.",
        FileSpec(name="moss-tts-nano-100m-q8_0.gguf", url=_HF_VOICES + "MOSS-TTS-Nano-100M-GGUF/moss-tts-nano-100m-q8_0.gguf",
                 size=193_337_984, sha256="3b9c138ce4093514b6493b77abaf3e62f4d2ac58412616d2f7ee89cca28be388"),
        "moss_tts_nano", "tts", "moss", int(2.0 * GIB), int(2.2 * GIB), 2 * GIB, "moss-tts-nano-apache-2026-11", "OpenMOSS",
        "https://github.com/OpenMOSS/MOSS-TTS-Nano/blob/main/LICENSE", new=True),
    "chatterbox": VoiceModel(
        "chatterbox", "Chatterbox voice", "Chatterbox", "Natural voices that copy a short clip. Needs about 5 GB of graphics memory.",
        FileSpec(name="chatterbox-q8_0.gguf", url=_HF_VOICES + "Chatterbox-GGUF/chatterbox-q8_0.gguf",
                 size=2_088_393_668, sha256="d586dd1aa59613cab8046176fb7ca5ba191c02a9b10ffa5b0d892ed22b470656"),
        "chatterbox", "clon", "chatterbox", int(4.3 * GIB), int(4.9 * GIB), 5 * GIB, "chatterbox-mit-2026-10", "Resemble AI",
        "https://github.com/resemble-ai/chatterbox/blob/master/LICENSE", needs_clip=True,
        retired=True, warning="No longer supported · This voice is no longer supported. Try `VoxCPM2` instead.",
        # Same finding (2026-11-19, RTX 5090): a line of a voice that is not the one just heard cost 2.7 s (10 s clip), 3.8 s (20 s), 4.5 s (30 s); with 4 slots 1.7 to 1.8 s whatever the clip (1 to 2.8 s saved
        # a turn). 2 slots did nothing with four voices, 8 was no faster. 4 slots cost no graphics memory (4.0 GiB peak over what was in use, as without; the figure above is 4.3). The BARE spelling is used:
        # every run with it finished. (The family-prefixed spelling was not shown to be better or worse: the one run that tried it crashed with ggml's "GGML_ASSERT(ctx->mem_buffer != NULL)", but so did every
        # run of either spelling once Skyrim was running on the same PC, so the crash was the PC's memory, not the spelling.)
        options=(("session_options", {"conditionals_cache_slots": 4}),)),
    # Measured on the RTX 5090 (CUDA, Q8_0, engine v0.9.5): 4.7 to 5.1 GiB over what was already in use for a normal line, 6.7 GiB for one of 1,264 characters; the figure here sits
    # between them. The Vulkan and ordinary-memory figures are estimates (Vulkan, Linux and a Courier PC were not run).
    "breeze": VoiceModel(
        "breeze", "Breeze", "Breeze", "Natural voices that copy a short clip and take directions on how to speak. English only. Needs about 6 GB of graphics memory.",
        BREEZE_MODEL, "breeze_tts", "tts", "breeze", int(6.0 * GIB), int(6.6 * GIB), 6 * GIB, "breeze-tts-2-license-1.1-2026-09", "BreezeBlue", BREEZE_LICENSE_URL,
        "Breeze is for personal, non-commercial use only, and you need permission to copy anyone's voice. MultiProxy will download the files for you.",
        needs_clip=True, needs_words=True, companion=ASR_FILE, licence_files=BREEZE_LICENSE_FILES, directions=True,
        # The engine keeps the worked-out voice clip of ONE voice by default, so a game where two characters take turns redoes the clip's work on every line (measured 2026-11-18:
        # +0.4 s for a 10 s clip, +1.2 s for 20 s, +1.5 s for 30 s on a RTX 5090). BREEZE_VOICE_SLOTS (128) keeps that many voices ready: same audio, no memory to add (below).
        options=(("session_options", {"breeze_tts.reference_cache_slots": BREEZE_VOICE_SLOTS}),),
        # "How it should sound" (2026-11-19). The row above is Standard: nothing changes for anyone who never chooses. Memory: the measured peak over what was already in use, plus half a GB of
        # room for a normal line (Standard keeps its older, roomier 6 GB); the Vulkan figure is a tenth more, like the others (not measured). Words and numbers: design/mockup-breeze-sound-choice.html.
        takes=(
            Take("quickest", "Quickest", "A smaller, lighter version. Easier on graphics memory.", BREEZE_Q4K,
                 (("session_options", {"breeze_tts.reference_cache_slots": BREEZE_VOICE_SLOTS}),), int(5.0 * GIB), int(5.5 * GIB), SPEED_WORDS[0], "4.3 GB"),
            Take("standard", "Standard", "A good balance of speed and sound.", BREEZE_MODEL,
                 (("session_options", {"breeze_tts.reference_cache_slots": BREEZE_VOICE_SLOTS}),), int(6.0 * GIB), int(6.6 * GIB), SPEED_WORDS[2], "5 GB"),
            Take("more", "More natural", "Sounds more natural. It takes a little longer to warm up the first time they speak.", BREEZE_BF16,
                 (("session_options", {"breeze_tts.reference_cache_slots": BREEZE_VOICE_SLOTS, "weight_type": "q8_0"}),), int(5.5 * GIB), int(6.0 * GIB), SPEED_WORDS[1], "5 GB", converts=True),
            Take("most", "Most natural", "The full-quality model at higher detail. A bit slower on long lines and needs much more graphics memory.", BREEZE_BF16,
                 (("session_options", {"breeze_tts.reference_cache_slots": BREEZE_VOICE_SLOTS, "weight_type": "f16"}),), int(8.0 * GIB), int(8.8 * GIB), SPEED_WORDS[3], "8 GB", converts=True),
        ), default_take="standard"),
    # Fish Audio S2 Pro (2026-12-09). Measured on the RTX 5090 (CUDA, Q8_0, engine v0.9.8, one process): 5.8 GiB loaded, 7.5 GiB at its highest over ten lines, 8.2 GiB for an 800 character line
    # (6.9 GiB with `codec_window_frames` 32, which is therefore set); the figure here is the peak plus half a GB of room, the Vulkan and ordinary-memory ones are estimates. It copies a clip
    # and needs the clip's words (without them the engine answers HTTP 500), the same helper model as Breeze finds them. It ignores `instruct`, `guidance_scale`, `speed` and `language`: a mood
    # goes in the line as a word in square brackets (BRACKET_WORDS), and every <|...|> tag is removed (otherwise it is read aloud). 128 clips are kept ready (`reference_cache_slots`; memory flat up to 512, docs/experiments/2026-12-09-prepared-voice-slots.md).
    "fish": VoiceModel(
        "fish", "Fish Audio", "Fish Audio", "Natural voices that copy a short clip. Moods are written into the line. Needs 8 GB of graphics memory.",
        FISH_MODEL, "fish_audio", "tts", "fish", int(8.0 * GIB), int(8.8 * GIB), 8 * GIB, "fish-audio-research-2026-03", "Fish Audio", FISH_LICENSE_URL,
        "Fish Audio is for personal, non-commercial use only. Commercial use needs Fish Audio's own licence.",
        needs_clip=True, needs_words=True, companion=ASR_FILE, licence_files=FISH_LICENSE_FILES, notice=FISH_NOTICE, brackets=True, stream_rate=FISH_STREAM_RATE,
        built_with="Built with Fish Audio", new=True, design="bracket",
        options=(("session_options", {"fish_audio.reference_cache_slots": 128, "fish_audio.codec_window_frames": 32}),)),
}
VOICE_MODELS = _Models(VOICE_MODELS)
DEFAULT_VOICE_MODEL = "higgs"


def custom_model(row: dict, options: tuple = (), extra_body: tuple = (), task: str = "tts") -> VoiceModel:
    """A player's own voice as a row like the listed ones. `row`: what is kept about it (or what another device reports). No memory figure, license or file address."""
    key, name = str(row.get("key") or ""), voice_profile.plain_text(row.get("name")) or "My voice"
    clone, words = bool(row.get("clone")), bool(row.get("clone") and row.get("transcript"))
    return VoiceModel(key, name, name, "", FileSpec(name=str(row.get("file") or ""), url="", size=int(row.get("size") or 0), sha256=""), str(row.get("family") or ""), task, key,
                      0, 0, 0, "", "", "", options=options, extra_body=extra_body, uses_tags=row.get("moods") == "keep", needs_clip=clone and bool(row.get("needsClip")),
                      needs_words=words, companion=ASR_FILE if words else None, custom=True, clones=clone, sends_words=words)


def learn_profiles(rows) -> None:
    """Remember the players' own voices another device says it has, so a line for one is treated by its own rules."""
    for row in rows if isinstance(rows, list) else []:
        if isinstance(row, dict) and str(row.get("key") or "").startswith(PROFILE_PREFIX):
            CUSTOM_MODELS[str(row["key"])] = custom_model(row)


TRIAL_LINE: contextvars.ContextVar = contextvars.ContextVar("voice_trial_line", default=False)          # set while the test line of a new profile is made
PROFILE_TEST_LINE = "The road north is dangerous, so stay close."
TESTING_NOW = "Testing a voice · Wait for test to finish."
NO_ENGINE = "Voice not installed · Install a voice on this device first."
NEEDS_CLIP_TO_TEST = "Clip needed to test · Add a voice clip below to test it."
NO_TRANSCRIBER = "Speech to text missing · The speech to text tool isn't installed."
FILE_GONE = "Voice file missing · `{file}` isn't where it was."
FILE_CHANGED = "Voice file changed · `{file}` has changed since you added it. Press **Edit** and test it again."


def _asset(name: str, size: int, sha: str) -> FileSpec:
    return FileSpec(name=name, url=_RELEASE + name, size=size, sha256=sha)


@dataclass(frozen=True)
class Build:
    key: str
    label: str                       # plain words for the player
    backend: str                     # the engine's own --backend name
    files: tuple                     # FileSpec to fetch; every archive is unpacked into the same folder (the CUDA build is the zip plus the runtime zip)
    unpacked_bytes: int              # about how much room they take once unpacked
    system: str = "windows"
    needs_speed_check: bool = False  # Vulkan is only kept if a timed line is fast enough on THIS card (measured only on a top-end card)
    min_glibc: tuple = ()            # Linux builds: the oldest C library they run on, measured from the program's own symbol versions (e.g. (2, 38))


# THE SWITCH for voices an engine build can't run (director, 2026-12-09: "if a user is using Vulkan on AMD or Intel we don't show that model as an option until it's fixed").
# (engine build, engine version) -> voice keys left out. v0.9.8 Windows Vulkan crashes loading Qwen3-TTS on a processor without AVX-512 (exit 0xc000001d, 4 of 4 starts;
# docs/experiments/2026-12-08-audiocpp-v0-9-8.md); remove the line when the engine fixes it. The version is in the key so a later pin never inherits it by accident.
VOICES_NOT_ON = {("win-vulkan", "v0.9.8"): ("qwen3tts",)}
NOT_ON_BUILD = "Voice not available here · `{name}` doesn't run on AMD or Intel graphics cards. Pick another voice."


def voice_not_on(build_key: Optional[str], voice_key: str, engine_version: str = "") -> bool:
    """True when this engine build (at this engine version; default: the pinned one) can't run that voice: VOICES_NOT_ON above."""
    return voice_key in VOICES_NOT_ON.get((build_key, engine_version or ENGINE_VERSION), ())


BUILDS = {
    "win-cuda13.3": Build("win-cuda13.3", "NVIDIA graphics card (recent driver)", "cuda", (
        _asset("audio-v0.9.8-bin-windows-x64-cuda13.3.zip", 286_834_632, "2cc9080481dc3387dfec1ab61993b80b7ba322e90e4818969512fb7b7dbd7003"),
        _asset("audio-v0.9.8-cudart-windows-x64-cuda13.3.zip", 575_457_454, "fafd520e0c8b8183fe7fe7788cda21f4ae0afe011f0f939b2a846f8dd190c09d")),
        1_150_000_000),                                                  # measured: 1.13 GB unpacked from the v0.9.8 archives (1.12 GB in v0.9.7)
    # Same publisher, checksums from the release page; its release notes say it adds older (Pascal) cards. We have no older card or driver: it was only run on an RTX 5090 (v0.9.8).
    "win-cuda12.4": Build("win-cuda12.4", "NVIDIA graphics card (older driver)", "cuda", (
        _asset("audio-v0.9.8-bin-windows-x64-cuda12.4.zip", 475_886_833, "5236e4919ea3f1f567a85ae1732ce0ec591edc8805c014bec6ee413131cf2801"),
        _asset("audio-v0.9.8-cudart-windows-x64-cuda12.4.zip", 607_273_675, "b40bf8279d8bcbe2547eafa8eb0c8acbb9b4d281c002e0a6abbf3daadeeaf08e")),
        2_150_000_000),                                                  # the archives' own listing: 2.11 GB unpacked (v0.9.8; run only on an RTX 5090, never on an older card or driver)
    "win-vulkan": Build("win-vulkan", "other graphics card (AMD, Intel)", "vulkan", (
        _asset("audio-v0.9.8-bin-windows-x64-vulkan.zip", 90_758_647, "e070fedd88dd7c109d2782aa0e74f8f4b186034cf9528c1aed712f0a833a5624"),),
        270_000_000, needs_speed_check=True),                            # the archive's own listing: 267 MB unpacked (v0.9.8; 261 MB in v0.9.7, 258 MB in v0.9.6, 170 MB in v0.9.0)
}

# The Linux builds (2026-10-05). Same publisher and release; size and SHA-256 are the values GitHub shows for the release's own files (the Windows
# ones above match that listing exactly, so it is the publisher's own value). Each tarball holds one program (`audiocpp_server`) and no executable bits
# (`_install` sets them). The NVIDIA one is the publisher's only Linux CUDA build, named "cuda12.8-colab": its GPU code is for compute 7.5 to 9.0
# (T4 and RTX 20-series through H100 and RTX 40-series), and it needs NVIDIA's CUDA 12 runtime libraries on the device (it bundles none).
# "Leave it enabled only where measured" (the director, 2026-10-02): the NVIDIA Linux build was run and timed (see TECHNICAL.md); the Vulkan one was run too, but
# the only Linux machine here has no Vulkan device (WSL2 passes the NVIDIA card through for CUDA only), so it never made a line. Flip this when it has, on a real card.
LINUX_VULKAN_MEASURED = False
LINUX_CUDA_LIBS = ("libcudart.so.12", "libcublas.so.12", "libcufft.so.11", "libnccl.so.2")      # the program's own list of needed libraries
BUILDS["linux-cuda12.8"] = Build("linux-cuda12.8", "NVIDIA graphics card", "cuda", (
    _asset("audio-v0.9.8-bin-ubuntu-x64-cuda12.8-colab.tar.gz", 236_328_304, "412fd386ad79e722378edd07d6227682bcff096834e11aefa9227c11c75fac6d"),),
    310_000_000, system="linux", min_glibc=(2, 35))                                 # unpacked size measured: 305 MB (v0.9.8; 299 MB in v0.9.7, 296 MB in v0.9.6); the program still asks for C library 2.35 at most
# The Vulkan one is the publisher's "portable" build, not the plain one: the plain build died with an illegal instruction ("signal 4") 33 s after
# starting on the test device's processor (Core Ultra 9 285K, no AVX-512), the same crash the plain Windows CPU build has on it; the portable build loads
# the processor code that fits the machine (`libggml-cpu-*.so` next to the program), so it can't hit that.
BUILDS["linux-vulkan"] = Build("linux-vulkan", "graphics card (Vulkan)", "vulkan", (
    _asset("audio-v0.9.8-bin-ubuntu-x64-vulkan-portable.tar.gz", 91_554_076, "0c37d0bb525408def9835421974c522d40f0e89c3f19f664e030391b8680d735"),),
    250_000_000, system="linux", needs_speed_check=True, min_glibc=(2, 38))         # unpacked size measured: 240 MB (v0.9.8; 230 MB in v0.9.7, 247 MB in v0.9.6). v0.9.7's and v0.9.8's program asks for C library 2.38 (v0.9.5 and v0.9.6 asked 2.43), measured from its own symbol versions: Ubuntu 24.04 has it again

# Which NVIDIA build by driver version. NVIDIA's own documentation (CUDA compatibility, looked up 2026-10-02): CUDA 13.x runs on drivers
# 580 or newer; CUDA 12.x runs on 528.33 or newer on Windows (minor-version compatibility), and 12.4 itself shipped with 551.61.
# Older than 528.33 can't run either build.
DRIVER_MIN_CUDA13 = 580.0
DRIVER_MIN_CUDA12 = 528.33
DRIVER_MIN_CUDA12_LINUX = 525.60      # NVIDIA's CUDA compatibility table: a CUDA 12.x program runs on Linux drivers 525.60.13 or newer

# What it takes. Measured on the RTX 5090 test device: +4.9 GB after load and +5.5 GB peak of graphics memory (Vulkan 6.1 GB peak), 5.2-5.9 GB of
# ordinary memory in use, 6.2 GB of disk on the CUDA path (the model alone is 5.1 GB). Memory figures are warnings, never refusals: graphics
# memory reports are fuzzy and a tight fit sometimes works.
VRAM_NEEDED_BYTES = int(5.5 * 1024**3)
VRAM_NEEDED_VULKAN_BYTES = int(6.1 * 1024**3)
RAM_NEEDED_BYTES = 6 * 1024**3
DISK_MARGIN_BYTES = 256 * 1024 * 1024
# The license the player accepts for the voice model before it is put on a device (the step comes with the Voice tab; the version is part of the saved
# record "which device, when, which version"). Bump it when the license text changes: every device then has to be asked again.
LICENSE_VERSION = "higgs-audio-v3-2026-10"

# After the warm-up, a Vulkan device times one real line. If making a line takes longer than this share of its spoken length the card is too slow
# for live talk. (The builder's suggestion in the measurements, accepted as the starting value: ONE constant.) Measured: CUDA 0.12, Vulkan
# 0.15-0.18 on the 5090.
SPEED_LIMIT_RTF = 0.5

# Waiting for the engine. The port doesn't listen until the model is loaded (9-10 s on a fast card; a cold disk takes longer), and the very first
# line on a device builds shaders/caches (measured 11.5 s CUDA, 22.9 s Vulkan, once). 40 s leaves room above the measured 23 s; 120 s for the load.
LOAD_TIMEOUT_SECONDS = 120
LOAD_TIMEOUT_CONVERT_SECONDS = 300      # a take whose file the engine converts at start (More natural, Most natural): 19 to 21 s measured on a fast card with the file in the disk cache; a slow disk reads 7.3 GB first
WARMUP_FIRST_RUN_SECONDS = 40
WARMUP_SECONDS = 20
DIED_AT_ONCE_SECONDS = 20          # an engine that is gone this soon after starting was most likely stopped by security software
PORT_RANGE = (18950, 18999)        # engine ports (loopback only), apart from every other port MultiProxy uses

IS_WINDOWS = os.name == "nt"
ENGINE_EXE = "audiocpp_server.exe" if IS_WINDOWS else "audiocpp_server"
REFERENCE_MAX_BYTES = 5 * 1024 * 1024        # the engine's own limit on a decoded reference clip
_ANY_TAG = re.compile(r"\s*<\|[^|>]*\|>")
_FREE_MARK = re.compile(r"\s*\x00")          # where drop_free_tags took a tag out


def remove_tags(text: str) -> str:
    """The line without its <|...|> tags. Where a tag sat between two words or sentences with no space after it ("current. <|emotion:awe|>Draconic"), one space is left, so the
    words never run together ("current.Draconic", 2026-12-05); before a comma or a full stop, or at either end, nothing is."""
    return _cut_out(_ANY_TAG, text)


def _cut_out(pattern: "re.Pattern", text: str) -> str:
    def gap(m: "re.Match") -> str:
        before, after = text[m.start() - 1:m.start()], text[m.end():m.end() + 1]
        return " " if before and not before.isspace() and after and (after.isalnum() or after in "\"'(*\u201c\u2018") else ""
    return pattern.sub(gap, text)


class VoiceEngineError(Exception):
    """A plain, player-readable reason, with an HTTP status."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


LINE_FAILED = "Voice line not made · Breeze couldn't make this line."
SRC_RATE = 24000                  # what Breeze makes (mono, signed 16-bit little-endian)


async def engine_pieces(r, rate: int = SRC_RATE):
    """The PCM pieces of an engine answer, as they arrive: (pcm bytes, their sample rate). A streamed answer (SSE events with base64 `audio`) comes piece by piece; an engine that was
    started without a streaming entry answers with one whole WAV instead, which is handed on as a single piece (the line then arrives all at once, but it still arrives).
    `rate`: the sample rate of a streamed piece, which the engine does not say (VoiceModel.stream_rate: 24 kHz for Breeze, 44.1 kHz for Fish Audio)."""
    if r.headers.get("X-Sample-Rate"):                                   # the second Breeze engine: raw 16-bit PCM, whole samples (voice_breezecpp.PcmBody)
        header_rate = int(r.headers["X-Sample-Rate"])
        async for piece in r.content.iter_any():
            yield piece, header_rate
        return
    if "event-stream" not in (r.headers.get("Content-Type") or ""):
        data = await r.read()
        try:
            with wave.open(io.BytesIO(data)) as w:
                yield w.readframes(w.getnframes()), w.getframerate()
        except (wave.Error, EOFError):
            raise VoiceEngineError(502, LINE_FAILED)
        return
    buf = b""
    async for chunk in r.content.iter_any():
        buf += chunk
        while b"\n\n" in buf:
            event, buf = buf.split(b"\n\n", 1)
            for line in event.split(b"\n"):
                if not line.startswith(b"data:"):
                    continue
                try:
                    j = json.loads(line[5:])
                except ValueError:
                    continue
                if not isinstance(j, dict):
                    continue
                if j.get("type") == "error" or j.get("error"):
                    raise VoiceEngineError(502, LINE_FAILED)
                a = j.get("audio")
                if a:
                    try:
                        yield base64.b64decode(a), rate
                    except (binascii.Error, ValueError):
                        continue


def stream_rate_of(model_key) -> int:
    """The sample rate of a voice's streamed pieces (VoiceModel.stream_rate); 24 kHz for a voice not known here (a custom one, the cloud's)."""
    vm = VOICE_MODELS.get(str(model_key or ""))
    return vm.stream_rate if vm is not None else SRC_RATE


NEEDS_WORDS = "Clip words needed · Type the exact words spoken in the voice clip."
STREAMING_VOICES = ("breeze", "fish")          # the voices the engine can stream (audio.cpp v0.9.5 or newer; `"mode": "streaming"` in server.json)
WARMUP_WORDS = "Hello there. This is a short test of the voice."        # said to be what the warm-up's stand-in clip says (it is a tone; the engine only needs some text)
DESIGN_WAIT_STEP = 0.2          # a voice design waiting for lines to pass looks this often

# ---- the last-used voices, made ready again after a start (2026-12-03) ----
# The voices that keep a prepared copy of their clip in the engine (Breeze, Qwen3-TTS and Fish Audio 128, Chatterbox 4: their *cache_slots option) lose it when the engine stops. The voices whose real
# lines were made are remembered, newest first, per voice model, in RECENT_VOICES_FILE beside the engine (the voice's name only: its clip and words are the ones already kept on this device,
# never the text of a line). After a start and its warm-up, each is prepared again with one thrown-away word (the engine has no prepare-only call), newest first, in the background.
RECENT_VOICES_FILE = "recent-voices.json"
REWARM_WORD = "Hm."                     # the same one word the main device's clip preparer speaks (voice_service.PREPARE_WORD)
REWARM_SECONDS = 20.0                   # the longest one voice may take to get ready
REWARM_PAUSE_SECONDS = 0.5              # while a real line is waiting or being made: look again this often
REWARM_BUSY_TRIES = 60                  # the engine said busy (something else is in it, like the main device's own clip preparer): try that voice again this many times, then leave it to its first line
REWARM_YIELD_TRIES = 10                 # let go for a real line this many times on one voice, then leave it to its first real line


def prepared_voice_slots(vm: "VoiceModel", take: Optional["Take"] = None) -> int:
    """How many voices this voice model keeps prepared in the engine (its `*cache_slots` session option); 0 when it keeps none (Higgs, VoxCPM2, MOSS)."""
    for kind, opts in (take.options if take is not None and take.options else vm.options):
        if kind == "session_options":
            for k, v in dict(opts).items():
                if str(k).endswith("cache_slots"):
                    try:
                        return max(0, int(v))
                    except (TypeError, ValueError):
                        return 0
    return 0


class RecentVoices:
    """The voices whose real lines were made here, newest first, per voice model: {"models": {"breeze": ["femalenord", ...]}}. Written whole to a side file and moved into place, so a
    crash leaves the old list or the new one, never half of one. A list that can't be read is an empty list."""

    def __init__(self, path_fn: Callable[[], Path]):
        self._path_fn = path_fn

    def _read(self) -> dict:
        try:
            with open(self._path_fn(), "r", encoding="utf-8") as f:
                data = json.load(f)
            models = data.get("models") if isinstance(data, dict) else None
            return {str(m): [str(k) for k in v if isinstance(k, str) and k] for m, v in models.items() if isinstance(v, list)} if isinstance(models, dict) else {}
        except (OSError, ValueError, AttributeError):
            return {}

    def _write(self, models: dict) -> None:
        path = self._path_fn()
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "models": models}, f, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)

    def load(self, model: str) -> list:
        return list(self._read().get(model) or [])

    def note(self, model: str, key: str, keep: int) -> None:
        models = self._read()
        mine = models.get(model) or []
        if mine[:1] == [key] and len(mine) <= keep:
            return                                  # (already the newest: nothing to write)
        models[model] = ([key] + [k for k in mine if k != key])[:max(1, keep)]
        self._write(models)

    def drop(self, model: str, key: str) -> None:
        models = self._read()
        if key in (models.get(model) or []):
            models[model] = [k for k in models[model] if k != key]
            self._write(models)


_ASR_TAG = re.compile(r"<[^>\n]{1,40}>")


def clean_transcript(text: str) -> str:
    """What the transcription model said, as plain words. It may lead with `language English<asr_text>`; markup is dropped; "" for an empty or obviously empty result."""
    t = text or ""
    if "<asr_text>" in t:
        t = t.split("<asr_text>", 1)[1]
    t = " ".join(_ASR_TAG.sub(" ", t).split())
    if len(re.findall(r"\w", t)) < 2 or re.fullmatch(r"language\s+\w+", t, re.IGNORECASE):
        return ""
    return t


class NeedsWords(VoiceEngineError):
    def __init__(self):
        super().__init__(400, NEEDS_WORDS)


class EngineTokenLimit(VoiceEngineError):
    """The engine stopped at its token limit before the end of the line ("generation reached max_tokens ... before EOC": its own error, HTTP 500)."""

    def __init__(self):
        super().__init__(502, "The voice ran out of memory before finishing.")


DESIGN_ID = "voice-design"
DESIGN_HELPER_BYTES = 4 * 1024**3          # about 3.5 GiB measured for the design model beside the speaking one (docs/experiments/2026-12-09-npc-voice-design.md), with a little to spare
DESIGN_LOAD_SECONDS = 90
CANT_DESIGN = "{name} can't make new voices. Choose **Breeze**, **Fish Audio**, **VoxCPM2** or **Qwen3-TTS**, or use **In cloud**."
DESIGN_FILE_MISSING = "One more file needed · `{name}` needs one more download to make new voices."
NO_ROOM_TO_DESIGN = "Not enough graphics memory · Making a voice with **Qwen3-TTS** needs about 4 GB of graphics memory free beside the voice."


def design_way(vm) -> str:
    """How this voice model invents a new voice ("" when it can't): voice_design.py."""
    return getattr(vm, "design", "") or ("instruct" if getattr(vm, "directions", False) else "")


class EngineBusy(VoiceEngineError):
    """The engine refused a line because it waited too long for its turn (the engine's own `busy_timeout_ms`)."""

    def __init__(self, message: str = "Voice is busy · The voice is busy right now."):
        super().__init__(503, message)


TOOK_TOO_LONG = "Voice timed out · The voice took too long to speak that line."
BEING_FREED = "Resetting stuck line · The voice is busy clearing a line that got stuck."


class LineTimedOut(VoiceEngineError):
    """A line ran past its time limit inside the engine (2026-12-03). The engine may still be working on it after the connection is closed (audio.cpp does not always stop a
    line it was asked for), so the engine manager frees the voice after this (`VoiceEngine.free_stuck`)."""

    def __init__(self):
        super().__init__(504, TOOK_TOO_LONG)


# ---- a stuck line, and what each line did, in this device's voice log (2026-12-03: a line hung on another PC for 60 s and every line after it was refused as busy) ----
LINE_WATCH_SECONDS = 15           # a line still running past this gets a "still running" log line every 15 s, with the card's memory in use and free
STUCK_PROBE_BUSY_MS = 5000        # after a stuck line is let go: how long a short test line may wait for the engine to take it
STUCK_PROBE_SECONDS = 30          # ... and how long it may take once taken
STUCK_CANCEL_AGE = 30             # lines of ours this long in the engine when the voice is freed are let go too (they wait behind the stuck one)
STUCK_BUSY_SECONDS = 10           # the engine says "busy" this long while none of MultiProxy's lines is in it: it is stuck on a line nobody is waiting for, so it is freed
STUCK_RESULT_SECONDS = 30         # a second request to free the voice within this time (the main device, after this device already did it) gets the same answer
BUSY_LOG_SECONDS = 10             # busy refusals are written to the log at most once every 10 s (with how many there were)
LOG_ROLL_BYTES = 1_000_000        # the voice log rolls over at about 1 MB ...
LOG_ROLL_KEEP = 2                 # ... keeping two older copies (voice-engine.log.1 and .2), so it can never fill the disk


def gpu_memory_text() -> str:
    """The graphics card's memory in use and free, as the log writes it ("14,702 MB in use, 1,290 MB free"), from nvidia-smi. Other cards: "not known"."""
    row = _nvidia_query("memory.used,memory.free")
    try:
        used, free = int(float(row[0])), int(float(row[1]))
    except (TypeError, ValueError, IndexError):
        return "graphics memory not known"
    return f"graphics memory {used:,} MB in use, {free:,} MB free"


def roll_log(path: Path) -> None:
    """An engine's log rolls over at about 1 MB, keeping two older copies (`.1`, `.2`), so a long evening of lines can never fill the disk."""
    try:
        if path.stat().st_size < LOG_ROLL_BYTES:
            return
    except OSError:
        return
    for i in range(LOG_ROLL_KEEP, 0, -1):
        src = path if i == 1 else path.with_name(f"{path.name}.{i - 1}")
        try:
            os.replace(src, path.with_name(f"{path.name}.{i}"))
        except OSError:
            pass


def last_output_lines(text: Optional[str], n: int = 4, width: int = 400) -> str:
    """The last few lines a program printed, as one short log line (empty lines and the engine's own progress dots left out)."""
    lines = [x.strip() for x in str(text or "").splitlines() if x.strip() and x.strip().strip(".") != ""]
    out = " | ".join(lines[-n:])
    return out[-width:]


def voice_key_of(voice: Optional[str]) -> str:
    """The voice's name as the log writes it (lower case, letters and digits), or "no name"."""
    from voice_clips import voice_key
    return voice_key(str(voice or "")) or "(no name)"


class EngineRefusedBusy(VoiceEngineError):
    """The engine said no to a line at once because it was still busy with another (its own answer was not the "server_busy" one, but its words or status say busy).
    The line is not lost: the caller tries again until the line's waiting time is used up (voice_service._speak_with_retries)."""

    def __init__(self, message: str, status: int = 503):
        super().__init__(status, message)


_BUSY_WORDS = ("busy", "in use", "already running", "already processing", "another request", "concurrent", "too many", "queue is full", "try again")
_MEMORY_WORDS = ("out of memory", "failed to allocate", "cudamalloc", "vram", "not enough memory")
_NOT_LOADED_WORDS = ("not loaded", "no model", "model not found", "unknown model", "not ready", "still loading")
_CLIP_WORDS = ("voice_ref", "reference", "clip", "decode")
REFUSAL_WORDS_MAX = 160


def explain_refusal(status: int, txt: str, line_text: str = "") -> tuple[str, str]:
    """(kind, one plain sentence) for an engine answer that said no to a line. kind: "busy" | "memory" | "not_loaded" | "clip" | "other" | "unreadable".
    The sentence says what the engine answered (its status and its own words, cut short, one line) and which of those it was. The line of speech itself is never in it:
    if the engine echoed it back, it is cut out."""
    words = ""
    try:
        data = json.loads(txt)
        err = data.get("error", data) if isinstance(data, dict) else data
        words = err.get("message") or err.get("detail") or "" if isinstance(err, dict) else err if isinstance(err, str) else ""
        if not isinstance(words, str):
            words = ""
    except (ValueError, TypeError, AttributeError):
        words = txt if isinstance(txt, str) else ""
    words = " ".join(str(words).split())
    if line_text and len(line_text.strip()) >= 4:
        words = words.replace(line_text.strip(), "…")
    if len(words) > REFUSAL_WORDS_MAX:
        words = words[:REFUSAL_WORDS_MAX].rstrip() + "…"
    low = f"{words} {txt[:300] if isinstance(txt, str) else ''}".lower()
    if status == 429 or any(w in low for w in _BUSY_WORDS):
        kind, lead = "busy", "Voice busy with line"
    elif any(w in low for w in _MEMORY_WORDS):
        kind, lead = "memory", "Voice out of memory"
    elif any(w in low for w in _NOT_LOADED_WORDS):
        kind, lead = "not_loaded", "Voice not loaded yet"
    elif any(w in low for w in _CLIP_WORDS):
        kind, lead = "clip", "Voice clip refused"
    elif not words:
        return "unreadable", f"Line refused · Voice refused that line (`{status}`), and its reply couldn't be read."
    else:
        kind, lead = "other", "Line refused"
    if not words:
        return kind, (f"{lead} · Voice refused that line (`{status}`) without giving a reason." if kind == "other" else f"{lead} · Voice answered `{status}` without giving a reason.")
    return kind, f"{lead} · Voice answered `{status}`: {words}" + ("" if words.endswith((".", "…", "!", "?")) else ".")


# ---------------------------------------------------------------------------------------------------------------------------------
# Hardware and the fit check
# ---------------------------------------------------------------------------------------------------------------------------------
@dataclass
class Hardware:
    system: str                          # "windows" | "linux" | "mac"
    gpu: Optional[GpuInfo] = None
    driver: Optional[float] = None       # NVIDIA driver version, e.g. 617.14
    free_vram_bytes: Optional[int] = None
    free_ram_bytes: Optional[int] = None
    free_disk_bytes: Optional[int] = None
    glibc: Optional[tuple] = None        # Linux: this device's C library version, e.g. (2, 39)
    cuda_missing: Optional[list] = None  # Linux NVIDIA: the CUDA 12 libraries this device lacks ([] = all there, None = couldn't tell)
    driver_notice: Optional[dict] = None # Windows NVIDIA whose driver reports a CUDA older than the engines need (local_models.old_driver_notice), else None


@dataclass
class Fit:
    verdict: str                         # "ok" | "warn" | "refuse"
    build: Optional[str] = None          # BUILDS key, when one fits
    reasons: list = field(default_factory=list)      # why it can't be installed (refuse)
    warnings: list = field(default_factory=list)     # install anyway, with the consequence spelled out
    need_disk_bytes: int = 0
    speed_check: bool = False
    flags: list = field(default_factory=list)        # what the warnings are about: "vram" | "ram" | "speed" (so the Voice tab can word a tight card its own way)
    need_vram_bytes: Optional[int] = None            # the graphics memory the voice (the way it runs) needs, and what is free now: for the card's own words
    free_vram_bytes: Optional[int] = None

    def to_json(self) -> dict:
        return {"verdict": self.verdict, "build": self.build, "reasons": self.reasons, "warnings": self.warnings,
                "needDiskBytes": self.need_disk_bytes, "speedCheck": self.speed_check, "flags": self.flags,
                "needVramBytes": self.need_vram_bytes, "freeVramBytes": self.free_vram_bytes}


def gb(n: float) -> str:
    return f"{n / 1024**3:.1f} GB"


def gb_plain(n: float) -> str:
    """Gigabytes the way a sentence says them: a whole number without the ".0" ("8 GB"), else one decimal ("7.5 GB")."""
    v = round(n / 1024**3, 1)
    return f"{int(v)} GB" if v == int(v) else f"{v} GB"


def _system() -> str:
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform.startswith("linux"):
        return "linux"
    return "mac"


def free_ram_bytes() -> Optional[int]:
    try:
        if os.name == "nt":
            import ctypes

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong),
                            ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong), ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]
            st = MEMORYSTATUSEX()
            st.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st))
            return int(st.ullAvailPhys)
        with open("/proc/meminfo", "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) * 1024
    except Exception:
        return None
    return None


def linux_glibc() -> Optional[tuple]:
    """This Linux's C library version, e.g. (2, 39); None when it can't be read (or this isn't glibc)."""
    try:
        m = re.search(r"(\d+)\.(\d+)", os.confstr("CS_GNU_LIBC_VERSION"))
        return (int(m.group(1)), int(m.group(2))) if m else None
    except (AttributeError, ValueError, OSError):
        return None


def linux_cuda_missing(run: Callable[..., Any] = hidden_process.run) -> Optional[list]:
    """Which of the NVIDIA program's CUDA 12 libraries aren't on this device, looked for where the program itself looks: the system's library list
    (`ldconfig -p`), /usr/local/cuda*/lib64 (the path built into it) and LD_LIBRARY_PATH. None when it can't tell (no `ldconfig` and no folder to read)."""
    listed = None
    try:
        r = run(["ldconfig", "-p"], capture_output=True, text=True, timeout=10)
        if r.returncode == 0:
            listed = r.stdout
    except Exception:
        pass
    dirs = [Path("/usr/local/cuda/lib64")] + sorted(Path("/usr/local").glob("cuda-12*/lib64")) + [Path(d) for d in os.environ.get("LD_LIBRARY_PATH", "").split(os.pathsep) if d]
    readable = listed is not None or any(d.is_dir() for d in dirs)
    if not readable:
        return None
    return [lib for lib in LINUX_CUDA_LIBS if not ((listed and lib in listed) or any((d / lib).exists() for d in dirs))]


def _nvidia_query(fields: str) -> Optional[list]:
    try:
        r = hidden_process.run(["nvidia-smi", f"--query-gpu={fields}", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10)
        if r.returncode == 0 and r.stdout.strip():
            return [p.strip() for p in r.stdout.strip().splitlines()[0].split(",")]
    except Exception:
        pass
    return None


def detect_hardware(folder: Path) -> Hardware:
    hw = Hardware(system=_system())
    hw.gpu = detect_gpu()
    if hw.gpu and hw.gpu.vendor == "nvidia":
        row = _nvidia_query("driver_version,memory.free")
        if row and len(row) >= 2:
            try:
                hw.driver = float(row[0])
            except ValueError:
                pass
            try:
                hw.free_vram_bytes = int(float(row[1])) * 1024 * 1024
            except ValueError:
                pass
    hw.free_ram_bytes = free_ram_bytes()
    hw.driver_notice = old_driver_notice(hw.gpu) if hw.system == "windows" else None
    if hw.system == "linux":
        hw.glibc = linux_glibc()
        if hw.gpu and hw.gpu.vendor == "nvidia":
            hw.cuda_missing = linux_cuda_missing()
    probe = folder
    while not probe.exists() and probe.parent != probe:
        probe = probe.parent
    try:
        hw.free_disk_bytes = shutil.disk_usage(probe).free
    except OSError:
        pass
    return hw


def choose_build(hw: Hardware, name: str = "Higgs voice") -> tuple:
    """(build key, reasons it can't be) for this device. CPU is never offered: measured at over two minutes a line on Windows."""
    if hw.system not in ("windows", "linux"):
        return None, [f"Device not supported · `{name}` works on Windows and Linux devices with a graphics card."]
    if not hw.gpu:
        return None, [f"Graphics card needed · `{name}` needs a suitable graphics card, and none was found on this device."]
    if hw.system == "linux":
        return _choose_linux_build(hw, name)
    if hw.gpu.vendor == "nvidia":
        if hw.driver is None:
            return "win-cuda13.3", []        # driver unreadable: take the newer build and let the warm-up say if it can't run
        if hw.driver >= DRIVER_MIN_CUDA13:
            return "win-cuda13.3", []
        if hw.driver >= DRIVER_MIN_CUDA12:
            return "win-cuda12.4", []
        return None, [f"NVIDIA driver too old · Driver `{hw.driver:g}` is too old. Update to `{DRIVER_MIN_CUDA12:g}` or newer, then try again."]
    return "win-vulkan", []


def _choose_linux_build(hw: Hardware, name: str = "Higgs voice") -> tuple:
    """NVIDIA cards use the CUDA build when this device has NVIDIA's CUDA 12 libraries (the program bundles none). Vulkan is pinned but only offered once it has been
    measured on a Linux graphics card (`LINUX_VULKAN_MEASURED`): until then an AMD or Intel card, or an NVIDIA card without the libraries, gets a plain reason."""
    if hw.gpu.vendor == "nvidia":
        if hw.driver is not None and hw.driver < DRIVER_MIN_CUDA12_LINUX:
            return None, [f"NVIDIA driver too old · Driver `{hw.driver:g}` is too old. Update to `{DRIVER_MIN_CUDA12_LINUX:g}` or newer, then try again."]
        if not hw.cuda_missing:               # nothing missing, or couldn't tell (the warm-up says if it can't run)
            return "linux-cuda12.8", []
        if not LINUX_VULKAN_MEASURED:
            return None, [f"CUDA 12 libraries missing · `{name}` needs `" + ", ".join(hw.cuda_missing) + "`. "
                          "Install your distribution's CUDA 12 runtime (`cuBLAS`, `cuFFT`, `NCCL`), then try again."]
    elif not LINUX_VULKAN_MEASURED:
        return None, [f"NVIDIA card required on Linux · `{name}` works with NVIDIA cards on Linux today; AMD and Intel aren't tested yet."]
    return "linux-vulkan", []


def assess(hw: Hardware, vm: Optional[VoiceModel] = None, kept_fn: Optional[Callable[[list], int]] = None) -> Fit:
    vm = vm or VOICE_MODELS[DEFAULT_VOICE_MODEL]
    build, reasons = choose_build(hw, vm.name)
    fit = Fit(verdict="ok", build=build, reasons=list(reasons))
    if not build:
        fit.verdict = "refuse"
        if hw.driver_notice and any("too old" in r for r in reasons):          # the driver's own number says it is too old: say it the one plain way every page does
            fit.reasons, fit.flags = [hw.driver_notice["sentence"]], ["driver"]
        return fit
    b = BUILDS[build]
    if voice_not_on(build, vm.key):
        fit.reasons.append(NOT_ON_BUILD.format(name=vm.name))
        fit.verdict = "refuse"
        return fit
    if b.min_glibc and hw.glibc is not None and hw.glibc < b.min_glibc:
        fit.reasons.append(f"Linux version too old · System libraries are `{hw.glibc[0]}.{hw.glibc[1]}`, but Higgs voice needs `{b.min_glibc[0]}.{b.min_glibc[1]}` or newer "
                           "(Ubuntu 24.04 or newer works).")
        fit.verdict = "refuse"
        return fit
    fit.speed_check = b.needs_speed_check
    fit.need_disk_bytes = vm.file.size + sum(f.size for f in vm.extra_files()) + sum(f.size for f in b.files) + b.unpacked_bytes + DISK_MARGIN_BYTES
    if kept_fn is not None:               # a file already in the kept downloads is already there: only what is still missing needs room
        fit.need_disk_bytes -= kept_fn([vm.file] + list(vm.extra_files()) + list(b.files))
    # (downloads are kept, so the first install needs room for the downloads AND the unpacked engine; the model is linked, not copied)
    if hw.free_disk_bytes is not None and hw.free_disk_bytes < fit.need_disk_bytes:
        fit.reasons.append(f"Not enough disk space · `{vm.name}` needs about {gb(fit.need_disk_bytes)} free, and only {gb(hw.free_disk_bytes)} is available on that drive.")
        fit.verdict = "refuse"
        return fit
    if hw.driver_notice and b.backend == "cuda":          # the driver is new enough on paper to start the CUDA 12.4 build, but reports a CUDA older than it was made for: never run on one, so it is said, not hidden
        fit.warnings.append(hw.driver_notice["sentence"])
        fit.flags.append("driver")
    need_vram = vm.vram_vulkan_bytes if b.backend == "vulkan" else vm.vram_bytes
    if hw.free_vram_bytes is not None and hw.free_vram_bytes < need_vram:
        fit.warnings.append(f"Low graphics memory · Only {gb(hw.free_vram_bytes)} of graphics memory is free, and it needs {gb(need_vram)}. Closing Skyrim or local models helps it run.")
        fit.flags.append("vram")
    if hw.free_ram_bytes is not None and hw.free_ram_bytes < vm.ram_bytes:
        fit.warnings.append(f"Low system memory · Only {gb(hw.free_ram_bytes)} of system memory is free. Close other programs if it won't start.")
        fit.flags.append("ram")
    if hw.system == "linux" and hw.gpu and hw.gpu.vendor == "nvidia" and hw.cuda_missing and b.backend == "vulkan":
        fit.warnings.append("Using slower Vulkan mode · Missing CUDA 12 (`" + ", ".join(hw.cuda_missing) + "`). "
                            "Install `cuBLAS`, `cuFFT`, and `NCCL`, then reinstall Higgs voice for quicker replies.")
        fit.flags.append("cuda-libs")
    if b.needs_speed_check:
        fit.warnings.append("Test line after install · This device will test one spoken line after installing to make sure it keeps up.")
        fit.flags.append("speed")
    fit.verdict = "warn" if fit.warnings else "ok"
    return fit


# ---------------------------------------------------------------------------------------------------------------------------------
# One log line per graphics card (2026-11-19): what support needs to see in ONE file to tell an old driver from anything else
# ---------------------------------------------------------------------------------------------------------------------------------
def _build_word(key: Optional[str]) -> str:
    """The engine build in the words the log uses: `cuda13.3`, `cuda12.4`, `cuda12.8`, `vulkan`, or `processor` when no graphics build can be used."""
    if not key:
        return "processor"
    return key.split("-", 1)[1] if "-" in key else key


def graphics_card_lines(cards: list, driver: Optional[str], cuda: Optional[str], system: str, device: str = "") -> list:
    """One short line per card: `Graphics card 1: NVIDIA GeForce RTX 5090, 32 GB, driver 581.xx, CUDA 13.5, Windows; engine build cuda13.3`, with `; driver too old for CUDA` when the
    old-driver notice applies. `cards` are dicts with `name`, `memory_mb` (or None) and `vendor`; `driver` and `cuda` are the texts the driver reported (None = unknown, said as `unknown`).
    `device` is a Courier device's name (the line then starts `[MSI] `). Only the name, memory, driver, CUDA and system are written: no serial number, id, user name, folder or address."""
    # Everything below may come from another device's report: no control characters (so no line break can start a second log line) and a short length for every part (security review 4.3.0, S3).
    device = clean_text(device, 40)
    driver = clean_text(driver, 24) or None
    cuda = clean_text(cuda, 12) or None
    system = clean_text(system, 16)
    tag = f"[{device}] " if device else ""
    os_word = {"windows": "Windows", "linux": "Linux"}.get(system.lower(), system.capitalize() or "unknown")
    if not cards:
        return [f"{tag}Graphics card: none found ({os_word})"]
    lines = []
    for n, c in enumerate(list(cards)[:8], 1):
        c = c if isinstance(c, dict) else {}
        name = clean_text(c.get("name") or "unknown", 80) or "unknown"
        mem = c.get("memory_mb")
        mem_text = ((f"{round(mem / 1024):d} GB" if mem >= 4096 else f"{mem / 1024:.1f} GB") if isinstance(mem, (int, float)) and mem > 0 else "memory unknown")
        vendor = clean_text(c.get("vendor"), 16)
        cuda_t = None
        try:
            cuda_t = tuple(int(x) for x in str(cuda).split(".")[:2]) if cuda else None
            driver_f = float(driver) if driver else None
        except ValueError:
            driver_f = None
        gpu = GpuInfo(name, mem if isinstance(mem, int) else None, vendor, cuda=cuda_t if vendor == "nvidia" else None)
        hw = Hardware(system=str(system or "").lower(), gpu=gpu, driver=driver_f if vendor == "nvidia" else None)
        try:
            build, _ = choose_build(hw)
        except Exception:
            build = None
        too_old = bool(vendor == "nvidia" and hw.system == "windows" and old_driver_notice(gpu))
        if vendor == "nvidia":
            facts = f"driver {driver or 'unknown'}, CUDA {cuda or 'unknown'}, {os_word}"
        else:
            facts = f"{os_word}"
        lines.append(f"{tag}Graphics card {n}: {name}, {mem_text}, {facts}; engine build {_build_word(build)}" + ("; driver too old for CUDA" if too_old else ""))
    return lines


def _cuda_text(t) -> Optional[str]:
    return "%d.%d" % (t[0], t[1]) if t else None


def log_this_pc_graphics(log, folder: Optional[Path] = None) -> list:
    """At start: write the line(s) for this device's cards to `log` (a logging.Logger or any `.info`) and return them. Never raises: a card or value that can't be read says `unknown`."""
    try:
        hw = detect_hardware(Path(folder) if folder else Path("."))
        cards = []
        try:
            cards = [{"name": c.name, "memory_mb": c.memory_mb, "vendor": c.vendor} for c in gpu_choice.cached_cards()]
        except Exception:
            cards = []
        if not cards and hw.gpu:
            cards = [{"name": hw.gpu.name, "memory_mb": hw.gpu.memory_mb, "vendor": hw.gpu.vendor}]
        row = _nvidia_query("driver_version,memory.free")          # (the same query the hardware read makes; the driver's own text, "581.80", not a number)
        driver = row[0] if row else None
        lines = graphics_card_lines(cards, driver, _cuda_text(hw.gpu.cuda) if hw.gpu else None, hw.system)
    except Exception as e:
        lines = [f"Graphics card: could not be read ({e.__class__.__name__})"]
    for line in lines:
        log.info(line)
    return lines


class DeviceGraphicsLog:
    """One line per card for each Courier device, written when the device first reports and again only if what it reports about its cards changed (never on every poll)."""

    def __init__(self, log):
        self.log = log
        self._last: dict = {}

    def on_report(self, remote) -> list:
        try:
            rep = remote.report or {}
            courier = rep.get("courier") if isinstance(rep.get("courier"), dict) else {}
            listed = rep.get("gpus")
            if listed and (not isinstance(listed, list) or not all(isinstance(g, dict) for g in listed)):
                raise ValueError("the card list is not a list of cards")          # (said as "could not be read", never as "none found")
            rows = (listed or [])[:8]
            first = rows[0] if rows else {}
            cards = [{"name": g.get("name"), "memory_mb": g.get("memory_total_mb"), "vendor": g.get("vendor") or gpu_choice.vendor_of(str(g.get("name") or ""))} for g in rows]
            system = {"win32": "windows", "linux": "linux"}.get(str(courier.get("platform") or ""), clean_text(courier.get("platform"), 16))
            lines = graphics_card_lines(cards, first.get("driver"), first.get("cuda"), system, device=str(remote.label or remote.id))
        except Exception as e:
            lines = [f"[{clean_text(getattr(remote, 'label', None) or getattr(remote, 'id', '?'), 40)}] Graphics card: could not be read ({e.__class__.__name__})"]
        key = getattr(remote, "id", "")
        if self._last.get(key) == lines:
            return []
        self._last[key] = lines
        for line in lines:
            self.log.info(line)
        return lines


# ---------------------------------------------------------------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------------------------------------------------------------
def plain_install_reason(e: BaseException) -> str:
    """An install that failed for a reason nobody planned for, as one short plain clause for the screen ("" when it can't be told). Never raw error text, paths or codes."""
    import errno
    import zipfile
    if isinstance(e, zipfile.BadZipFile):
        return "a downloaded file was damaged."
    if isinstance(e, PermissionError) or getattr(e, "winerror", None) in (5, 32):
        return "a file the voice needs was still in use by another program."
    if isinstance(e, OSError) and e.errno == errno.ENOSPC:
        return "there wasn't enough free space on the drive."
    if isinstance(e, OSError):
        return "a file couldn't be written."
    return ""


def damaged_file(error: str) -> str:
    """The file named in a failed safety check: the first `value` in the words (voice_downloads), else what comes before " didn't pass" (older words)."""
    m = re.search(r"`([^`]+)`", error or "")
    return m.group(1) if m else (error or "").split(" didn't pass")[0]


STILL_RUNNING = "Old voice still running · It hasn't let go of its files. Try again."
ENGINE_HELPERS_FILE = "engine-helpers.json"          # the other programs started from the engine folder (clip words, speech to text), by their ids
STOP_WAIT_SECONDS = 10.0
NOISY_LINE = b"CUDA graph warmup complete"          # the engine prints this hundreds of times; it buries the real lines


def process_image(pid: int) -> str:
    """The program name running under this id right now ("" when nothing runs there). Used to be sure a recorded id still belongs to the engine we started."""
    try:
        if os.name == "nt":
            out = hidden_process.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"], capture_output=True, text=True, timeout=10).stdout.strip()
            return out.split('","')[0].lstrip('"').lower() if out.startswith('"') else ""
        out = (hidden_process.run(["ps", "-p", str(pid), "-o", "stat=", "-o", "comm="], capture_output=True, text=True, timeout=10).stdout or "").strip()
        state, _, name = out.partition(" ")
        return "" if state.startswith("Z") else name.strip().lower()          # a program that has ended but not been collected yet (Z) is gone
    except Exception:
        return ""


def same_image(running: str, recorded: str) -> bool:
    return bool(running) and bool(recorded) and running[:15] == recorded.lower()[:15]


OUTPUT_LINES_MAX = 5000          # the live "Engine output" window keeps this many lines in memory (the oldest go first)
OUTPUT_LINE_CHARS = 2000         # one printed line is cut here (a runaway line must not fill the memory)


class OutputBuffer:
    """The last lines the voice engine printed (what a terminal would show) and the lines MultiProxy wrote about it, numbered, for the Engine output window
    (2026-10-23). Memory only, never written anywhere: the window asks "everything after line N" about once a second while it is open and nothing runs while it is closed."""

    def __init__(self, cap: int = OUTPUT_LINES_MAX):
        self.cap = cap
        self._lines: deque = deque(maxlen=cap)
        self._seq = 0
        self._lock = threading.Lock()

    def add(self, source: str, text: str) -> None:
        text = (text or "").rstrip("\r\n")
        if not text.strip():
            return
        with self._lock:
            self._seq += 1
            self._lines.append((self._seq, time.time(), source, text[:OUTPUT_LINE_CHARS]))

    def since(self, since: int = 0, limit: int = 200) -> dict:
        limit = max(1, min(int(limit or 200), self.cap))
        with self._lock:
            items, last = list(self._lines), self._seq
        reset = since > last                       # the engine host started again: its numbers began again, so the window starts over
        if since <= 0 or reset:
            items = items[-limit:]
        else:
            items = [i for i in items if i[0] > since][-limit:]
        return {"lines": [{"n": n, "t": round(t, 1), "src": s, "text": x} for n, t, s, x in items], "next": last, "reset": reset, "capacity": self.cap}


def pump_engine_output(pipe, path: Path, sink: Optional[Callable[[str], None]] = None) -> None:
    """Copy the engine's printed lines into `path`, leaving out the one line it repeats hundreds of times (counted, and said once at the end).
    `sink` also gets each kept line the moment it is read (the live Engine output window)."""
    skipped = 0
    try:
        with open(path, "wb") as out:
            for line in iter(pipe.readline, b""):
                if NOISY_LINE in line:
                    skipped += 1
                    if skipped > 1:
                        continue
                out.write(line)
                out.flush()
                if sink is not None:
                    try:
                        sink(line.decode("utf-8", errors="replace"))
                    except Exception:
                        pass
            if skipped > 1:
                out.write(f"(the line above was printed {skipped} times; the repeats are left out)\n".encode("utf-8"))
    except (OSError, ValueError):
        pass
    finally:
        try:
            pipe.close()
        except OSError:
            pass


def make_silence_wav(seconds: float = 1.0, rate: int = 24000) -> bytes:
    """A quiet, gently moving test tone as a mono 16-bit WAV: the reference clip for the warm-up line (no real voice needed)."""
    n = int(rate * seconds)
    frames = b"".join(struct.pack("<h", int(2000 * math.sin(2 * math.pi * 220 * i / rate))) for i in range(n))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(frames)
    return buf.getvalue()


_ENGINE_ERROR_LINE = re.compile(r"^\s*(?:(?:audiocpp_server|audio\.cpp)\s+failed:|(?:error|fatal)\b[:\s]|terminate called|what\(\):|.*\bfailed:)\s*(.*)$", re.IGNORECASE)


def engine_own_error(stdout_text: str) -> str:
    """The engine's own last error line from what it printed ("audiocpp_server failed: ..."), the reason only; "" when it printed none."""
    found = ""
    for line in (stdout_text or "").splitlines():
        m = _ENGINE_ERROR_LINE.match(line)
        if m:
            found = (m.group(1) or line).strip()
    return found


def _plain_reason(reason: str) -> str:
    """The engine's reason as one short sentence when it reads plainly (no paths, codes or long text), else ""."""
    r = (reason or "").strip().rstrip(".")
    if not r or len(r) > 100 or not r.isascii() or any(c in r for c in "\\/<>{}[]=@") or re.search(r"0x[0-9a-f]+", r, re.IGNORECASE):
        return ""
    return r[0].upper() + r[1:] + "."


def _known_cause(reason: str) -> str:
    """Which known cause the engine's own error names ("task", "reference" or "file"; explain_death words it), else ""."""
    low = (reason or "").lower()
    if "unsupported task" in low:
        return "task"
    if "reference" in low and any(h in low for h in ("missing", "not found", "no such", "cannot open", "failed to open", "failed to read")):
        return "reference"
    if any(h in low for h in ("no such file", "not found", "cannot open", "failed to open", "does not exist")):
        return "file"
    return ""


def explain_death(log_tail: str, exit_code: Optional[int], seconds_alive: float, name: str = "Higgs voice", engine_printed: Optional[str] = None, folder: str = "") -> str:
    """One plain sentence for why the engine stopped, and what to try. `engine_printed` is what the engine itself wrote (its output file): when it said what
    went wrong, that is the cause shown; the antivirus advice is only for an engine that printed nothing at all (None: not known)."""
    low = (log_tail or "").lower()
    if any(h in low for h in ("out of memory", "cudamalloc failed", "failed to allocate", "vk_error_out_of_device_memory")):
        return "Out of graphics memory · The voice ran out of graphics memory. Close other programs and start it again."
    if not IS_WINDOWS:
        m = re.search(r"error while loading shared libraries: (\S+?):", low)
        if m:
            return f"Missing system file · Higgs voice needs `{m.group(1)}`. Install your distribution's package for it, then start the voice again."
        if any(h in low for h in ("libvulkan.so", "vk_error_incompatible_driver", "no vulkan", "ggml_vulkan: no devices found", "registry 'vulkan' has no device")):
            return "No Vulkan driver support · Install or update this device's graphics driver, then start the voice again."
        if exit_code in (-4, 132):
            return "Processor not supported · This device's processor can't run this voice engine."
    if exit_code in (3221225501, -1073741795):
        return "Processor not supported · This device's processor can't run this voice engine."
    if exit_code in (3221225781, -1073741515):
        return "Missing Windows file · Uninstall the voice and install it again."
    own = engine_own_error(engine_printed or "")
    if own:
        known = _known_cause(own)
        if known:
            return {"task": f"Unknown setup task · `{name}` couldn't start: engine doesn't recognize this task name. Open **Log** to see why.",
                    "reference": f"Reference clip missing · `{name}` couldn't start because its reference clip is missing. Open **Log** to see why.",
                    "file": f"Required file missing · `{name}` couldn't start because a needed file is missing. Open **Log** to see why."}[known]
        why = _plain_reason(own)
        return f"Voice couldn't start · `{name}` couldn't start with this setup." + (f" Engine said: {why}" if why else " Open **Log** to see why.")
    if engine_printed is not None and engine_printed.strip():
        return "Voice stopped right away · The voice engine stopped as soon as it started. Open **Log** to see why."
    if seconds_alive < DIED_AT_ONCE_SECONDS:
        if not IS_WINDOWS:
            return f"Voice stopped right away · `{name}` stopped immediately—usually a graphics driver issue. Check its log via **Open folder**."
        where = f"allow `{folder}`, then start again." if folder else "allow the engine folder (**Open folder**), then start again."
        return f"Voice may be blocked · `{name}` stopped silently. Antivirus or Smart App Control may block it—" + where
    return "Stopped unexpectedly · The voice stopped unexpectedly. Check its details."


# What the words-of-the-clip step did for the line being made in this task: "remembered", "worked out in N s", or "" (none needed or none found). The Courier sends it back with a
# relayed line (WORDS_HEADER) so the main device's log entry can say it.
WORDS_NOTE: contextvars.ContextVar = contextvars.ContextVar("multiproxy_words_note", default="")
WORDS_HEADER = "X-MultiProxy-Clip-Words"


@dataclass
class SpeechResult:
    wav: bytes
    wall_ms: Optional[float] = None
    audio_ms: Optional[float] = None
    rtf: Optional[float] = None
    path: Optional[Path] = None          # a line relayed from another device is streamed straight to this file (`wav` is then empty): never held whole in memory


@dataclass
class InstallJob:
    state: str = "running"               # running | done | error | cancelled
    step: str = "engine"                 # engine | model | warmup
    done: int = 0
    total: int = 0
    error: str = ""
    bad_file: str = ""                   # the file that failed its checksum (the Voice tab then offers "Download it again")
    reason: str = ""                     # why an unexpected failure happened, as one short plain clause ("" when unknown); the screen puts it under the red line
    take: str = ""                       # step "take" only: which way of running (Take.key) the file being fetched is for
    fetching: bool = False               # a file is being fetched now: a failure then belongs to the Download step, any other to Install
    task: Optional[asyncio.Task] = field(default=None, repr=False)
    meter: Any = field(default_factory=download_meter.Meter, repr=False)      # the speed really measured: the time left comes from it

    def to_json(self) -> dict:
        return {"state": self.state, "step": self.step, "done": self.done, "total": self.total, "error": self.error, "badFile": self.bad_file, "reason": self.reason, "take": self.take,
                "failedIn": ("download" if self.fetching else "install") if self.state == "error" else "",
                "percent": int(self.done * 100 / self.total) if self.total else 0,
                "left": self.meter.text(self.done, self.total) if self.state == "running" and self.step != "warmup" else ""}


STEP_LABELS = {"engine": "Voice engine", "model": "Voice model", "warmup": "First warm-up", "take": "Voice model", "design": "Voice model"}


# ---------------------------------------------------------------------------------------------------------------------------------
# Which graphics card (Routing, step 8). The engine's own `--list-devices` prints `Vulkan:1 "Intel(R) Graphics" [IGPU]` (no memory size, no permanent id; checked against
# the shipped v0.9.0 builds 2026-10-02) and takes `device` (that index, per backend) in server.json. The CUDA builds list only the NVIDIA cards and honour CUDA_VISIBLE_DEVICES.
# ---------------------------------------------------------------------------------------------------------------------------------
VOICE_SAME_NAME = "Matching graphics card names · Two cards are named `{name}`, so Higgs voice can't tell them apart and uses **Automatic**."


def parse_voice_devices(text: str, backend: str) -> list:
    """`audiocpp_server --list-devices` -> [(index, name)] of this backend's own devices (the processor row and other backends are left out)."""
    out = []
    for line in (text or "").splitlines():
        m = re.match(r'^\s*([A-Za-z]+):(\d+)\s+"(.*)"\s+\[(\w+)\]\s*$', line)
        if m and m.group(1).lower() == backend.lower() and m.group(4).upper() in ("GPU", "IGPU"):
            out.append((int(m.group(2)), m.group(3)))
    return out


def list_voice_devices(exe, backend: str, run: Callable[..., Any] = hidden_process.run) -> list:
    try:
        r = run([str(exe), "--list-devices"], capture_output=True, text=True, timeout=30, cwd=os.path.dirname(str(exe)))
        return parse_voice_devices((r.stdout or "") + "\n" + (r.stderr or ""), backend)
    except Exception:
        return []


def voice_plan(choice: Optional[dict], cards: list, backend: str, exe, devices_fn: Callable[..., list] = list_voice_devices, voice_name: str = "Higgs voice") -> tuple:
    """(gpu_choice.Plan, the `device` number for server.json). No choice, or a processor-only build: Automatic, device 0, nothing said."""
    if not choice or not choice.get("id") or backend not in ("cuda", "vulkan"):
        return gpu_choice.Plan(), 0
    if backend == "cuda":
        return gpu_choice.plan_for(choice, cards, "cuda"), 0           # the chosen card is the only one the engine can see, so it is device 0
    name = str(choice.get("name") or "that card")
    card = next((c for c in cards if c.id == choice["id"]), None)
    if card is None:
        return gpu_choice.Plan(note=gpu_choice.CARD_GONE.format(name=name)), 0
    want = [d for d in devices_fn(exe, "vulkan") if gpu_choice._same_card(d[1], card.name)]
    if not want:
        return gpu_choice.Plan(note=gpu_choice.CARD_NOT_LISTED.format(name=card.name)), 0
    if len(want) > 1:
        return gpu_choice.Plan(note=VOICE_SAME_NAME.format(name=card.name).replace("Higgs voice", voice_name)), 0
    return gpu_choice.Plan(card=card, automatic=False), want[0][0]


# ---------------------------------------------------------------------------------------------------------------------------------
# The manager
# ---------------------------------------------------------------------------------------------------------------------------------
class _NoSecondEngine:
    """Stands in where the second Breeze engine's module is not present: never chosen, never running."""
    detail = ""

    def active(self) -> bool:
        return False

    def wants(self) -> bool:
        return False

    def slots(self) -> int:
        return 1

    def status(self) -> dict:
        return {"state": "off", "installed": False, "use": False}

    async def stop(self) -> None:
        return None

    async def close(self) -> None:
        return None


class _LineWatch:
    """One real line through this device's engine, in the voice log: what it was (voice, characters, a new voice or not), a "still running" line every 15 s while it runs
    long (with the card's memory), and how it ended (time, first sound, or the error). Never the words of the line."""

    def __init__(self, engine: "VoiceEngine", voice: Optional[str], text: str, test: bool):
        self.engine, self.voice, self.t0, self.first, self.test = engine, voice_key_of(voice), time.time(), None, test
        new = self.voice not in engine._voices_seen
        what = "Test line" if test else "Line"
        engine.log(f"{what} started: voice {self.voice}, {len(text or '')} characters" + (", a new voice (its clip is prepared first)" if new else ""))
        self._task = asyncio.ensure_future(self._tick())

    async def _tick(self) -> None:
        try:
            while True:
                await asyncio.sleep(LINE_WATCH_SECONDS)
                mem = await asyncio.to_thread(gpu_memory_text)
                self.engine.log(f"Line still running after {time.time() - self.t0:.0f} s (voice {self.voice}): {mem}")
        except asyncio.CancelledError:
            pass

    def first_sound(self) -> None:
        if self.first is None:
            self.first = time.time()

    def drop(self) -> None:
        """No end line for this one (a busy refusal: those are counted and written a few at a time)."""
        if self._task is not None:
            self._task.cancel()
            self._task = None

    def end(self, error: str = "") -> None:
        if self._task is None:
            return
        self._task.cancel()
        self._task = None
        took = time.time() - self.t0
        if error:
            self.engine.log(f"Line failed after {took:.1f} s (voice {self.voice}): {error}")
            return
        self.engine._voices_seen.add(self.voice)
        if not self.test:
            self.engine._note_recent(self.voice)          # (remembered on disk: made ready again after the next start)
        first = f", first sound after {self.first - self.t0:.1f} s" if self.first is not None else ""
        self.engine.log(f"Line finished in {took:.1f} s (voice {self.voice}{first})")


class VoiceEngine:
    def __init__(self, folder_fn: Callable[[], Path], store: DownloadStore, redact: Callable[[str], str] = lambda s: s,
                 builds: Optional[dict] = None, model: FileSpec = MODEL, launcher: Optional[Callable[[Path, Path, Path], list]] = None,
                 hardware_fn: Optional[Callable[[Path], Hardware]] = None, port_range: tuple = PORT_RANGE,
                 gpu_choice_fn: Callable[[], Optional[dict]] = lambda: None, cards_fn: Callable[[], list] = gpu_choice.cached_cards,
                 devices_fn: Callable[..., list] = list_voice_devices):
        self._folder_fn = folder_fn
        self.store = store
        self.redact = redact
        self.builds = builds if builds is not None else BUILDS
        self.model = model
        self._launcher = launcher or self._default_launcher
        self._hardware_fn = hardware_fn or detect_hardware
        self._port_range = port_range
        self._gpu_choice_fn = gpu_choice_fn     # the remembered card choice for this AI (None = Automatic)
        self._cards_fn = cards_fn
        self._devices_fn = devices_fn
        self._own_vram_fn: Optional[Callable[[], Optional[int]]] = None    # tests: the bytes the running voice holds (None = read it from the device)
        self.gpu_note = ""                      # why Automatic was used at the last start ("" = nothing to say)
        self.gpu_card: Optional[str] = None     # name of the card the last start was kept on (None = Automatic)
        self.job: Optional[InstallJob] = None
        self.state = "not_installed"
        self.detail = ""
        self.port: Optional[int] = None
        self.proc = None
        self.swapping = 0                       # engine files are being replaced or removed: nothing new is started from the engine folder
        self.swaps = 0                          # how many times that has happened (a clip's words cut short by one are not remembered as failed)
        self.engine_users: list = []            # others that run the engine program from this folder (speech to text): release_engine_files / resume_engine_files
        self.let_go_at = 0.0                    # when MultiProxy itself last stopped the voice to change or remove it (courier_events.py)
        self.started_at = 0.0
        self.last_line_ms: Optional[float] = None
        self.last_rtf: Optional[float] = None
        self.lines_done = 0
        self._own_skip_next = True              # the first real line after a start is not counted: it carries the voice's warm-up
        self.speed_check: Optional[dict] = None
        self.waiting_fn: Callable[[], int] = lambda: 0
        self.hold_fn: Callable[[], Optional[str]] = lambda: None          # the game says it is talking or fighting: getting recent voices ready waits (main device only)
        self.turn_fn: Callable[[str], str] = lambda key: "go"             # pinned voices first (ready_voices.ReadyVoices.turn_for): "go", "wait" or "skip" (main device only)
        self._vram_baseline: Optional[int] = None
        self._session: Optional[aiohttp.ClientSession] = None
        self._lock = asyncio.Lock()
        self._clips = None
        self._asr_lock = asyncio.Lock()          # one transcription at a time (and a clip that waits behind another finds its words already there)
        self._asr_launch: tuple = (0, None)      # (card index, environment) the voice was last started with
        self.catalog = dict(VOICE_MODELS)
        self.catalog[DEFAULT_VOICE_MODEL] = replace(VOICE_MODELS[DEFAULT_VOICE_MODEL], file=model)       # (tests and other builds hand in their own Higgs file)
        self.trial: Optional[dict] = None        # the test of a new profile: {"state": testing|ok|failed, "key", "name", "previous", "wasRunning", "back", "details"}
        self.trial_audio: bytes = b""
        self._trial_task: Optional[asyncio.Task] = None
        self._trial_resume = False
        self.profile: Optional[dict] = None      # the player's own voice that is chosen now; None: a listed voice
        self._load_profiles()
        self.model_key = DEFAULT_VOICE_MODEL
        self.model = model
        self.own: Optional[dict] = None          # the player's own file the chosen voice runs now (voice_own.py); None: MultiProxy's file (`self.model`)
        self.own_failed: Optional[dict] = None   # {"voice", "file", "message"}: an own file that would not load (the voice went back to what worked)
        self.after_take_start: Optional[Callable[[], None]] = None       # called once the voice is running again after a change of "How it should sound" (the main device uses it to prepare the saved clips again: a restart forgets them)
        self.take_key = ""                       # how the chosen voice runs ("How it should sound"; Breeze only: quickest | standard | more | most); "" for a voice with only one way
        self.streaming_entry = False             # the running engine was started with a streaming entry (see _write_server_config)
        self.second = _NoSecondEngine()          # the OPTIONAL second Breeze engine is attached by voice_wiring.setup on the main device (voice_breezecpp.py); this file also runs on a Courier, which has none
        self.emotion_strength = clean_strength(self._read_state().get("emotionStrength"))        # Breeze's "Emotion strength" (see EMOTION_STRENGTH_DEFAULT); kept in the state file
        self.emotion_people = clean_people(self._read_state().get("emotionPeople"))              # {name: 1 to 10}: people with their own strength; everyone else uses emotion_strength
        self.volume_on = self._read_state().get("volumeOn") is not False                                  # Voice volume: samples are evened before the engine gets them (On unless the player turned it Off)
        self.volume_for: Optional[Callable[[str], Optional[int]]] = None                                   # a voice's key -> its own Custom step, or None (set by the main device from the voices' own settings)
        self.volume_step = voice_volume.clean_step(self._read_state().get("volumeStep"))                  # 1 to 10; 5 is the research's starting level
        self.mood_words = clean_moods(self._read_state().get("moodWords"))                       # {DIRECTIONS key: the player's own words}; the rest use the built-in words
        active = self._read_state().get("active")
        if active in self.catalog:
            self._apply_model(active)
        self._pump = None
        self._reaping = None
        self._offer = ([], -1e9, False)          # (the voices left out of this device's lists, when it was read, whether a read is under way)
        self.output = OutputBuffer()
        self._voices_seen: set = set()           # voices this engine has spoken a line for since it started (the log says "a new voice" for the others)
        self._in_engine: dict = {}               # every request of ours that is in the engine now: its task -> the time it was sent (a stuck one is let go by its task)
        self._freeing: Optional[asyncio.Future] = None       # the voice being freed after a stuck line (free_stuck): lines wait for it instead of being refused at once
        self._freed: Optional[tuple] = None      # (when, what was done) for the last time the voice was freed
        self._restarted_since_ok = False         # freeing restarted the voice and no line has worked since: it is not restarted again by itself
        self._busy_alone_since: Optional[float] = None       # "busy" answers while none of our lines is in the engine, since...
        self._busy_logged = (0.0, 0)             # (when the last busy refusal was logged, how many since)
        self.recent = RecentVoices(lambda: self.folder / RECENT_VOICES_FILE)        # the last-used voices, made ready again after a start (_rewarm)
        self.on_voice_ready: Optional[Callable[[str], None]] = None         # told each voice _rewarm made ready (the main device's clip preparer then leaves it alone)
        self._real_lines = 0                     # real lines (not a voice being prepared) between their arrival here and their end: getting voices ready waits while any is
        self._rewarm_task: Optional[asyncio.Future] = None
        self._design_reqs: set = set()           # voice designs in the engine that end when we hang up (design_clip): let go the moment a real line arrives
        self._prep_req: Optional[asyncio.Future] = None      # the one preparing request in the engine now (let go the moment a real line arrives)
        self._refresh_state()

    # ---- which voice model ----
    @property
    def vmodel(self) -> VoiceModel:
        """The chosen voice model (its pinned file is `self.model`, which tests may swap)."""
        vm = self.catalog[self.model_key]
        if vm.takes and self.take_key != vm.default_take:
            vm = vm.with_take(self.take_key)            # the settings and memory figure of the way it runs now (the default way is the row itself)
        return replace(vm, file=self.model)

    @property
    def voice_name(self) -> str:
        return self.vmodel.name

    def _apply_model(self, key: str, row: Optional[dict] = None) -> None:
        self.model_key = key
        vm = self.catalog[key]
        self.profile = (row or self.profiles().get(key)) if vm.custom else None
        self.take_key = self._saved_take(vm)
        t = vm.take(self.take_key)
        self.model = t.file if t is not None and self.take_key != vm.default_take else vm.file
        chosen = (self._read_state().get("ownChosen") or {}).get(key)
        self.own = self._own_entry(chosen, key) if chosen else None
        if self.own is not None:          # (`self.model` stays MultiProxy's file of the way it ran before: what it goes back to, and what "installed" means)
            self.take_key = voice_own.PREFIX + self.own["name"]

    # ---- the player's own voices of a kind that is not on the list (voice_profile.py) ----
    def profiles(self) -> dict:
        rows = self._read_state().get("profiles")
        return {k: v for k, v in rows.items() if isinstance(v, dict) and k.startswith(PROFILE_PREFIX)} if isinstance(rows, dict) else {}

    def _profile_model(self, row: dict) -> VoiceModel:
        try:
            desc = voice_profile.describe(self.engine_dir, row.get("family"))
            parsed = voice_profile.parse_settings(row.get("settings"), desc)
            files = {d["id"]: d["path"] for d in row.get("deps") or []}
            return custom_model(row, voice_profile.engine_options(row["family"], parsed, desc["needs"], files), voice_profile.request_extras(parsed),
                                voice_profile.task_for(desc, bool(row.get("clone"))))
        except (voice_profile.ProfileError, KeyError):          # (an engine that no longer knows the kind: the voice stays listed and says why when it is started)
            return custom_model(row)

    def _put_profile(self, row: dict) -> None:
        self.catalog[row["key"]] = CUSTOM_MODELS[row["key"]] = self._profile_model(row)

    def _load_profiles(self) -> None:
        for key in [k for k, vm in self.catalog.items() if vm.custom]:
            self.catalog.pop(key)
        for row in self.profiles().values():
            self._put_profile(row)

    def profile_rows(self) -> list:
        """The player's own voices on this device, for the screen and for the main device. A path is only given for a file that stays where the player keeps it."""
        out = []
        for key, r in self.profiles().items():
            out.append({**{k: r.get(k) for k in ("key", "name", "file", "family", "model", "clone", "transcript", "moods", "settings", "needsClip", "size")},
                        "path": "" if r.get("copy") else r.get("path", ""),
                        "deps": [{"id": d["id"], "file": Path(d["path"]).name, "path": "" if r.get("copy") else d["path"]} for d in r.get("deps") or []]})
        return out

    def testing(self) -> bool:
        return bool(self.trial and self.trial.get("state") == "testing")

    def _not_while_testing(self) -> None:
        if self.testing():
            raise VoiceEngineError(409, TESTING_NOW)

    def engine_ready_for_profiles(self) -> None:
        if not (self._read_state().get("installed") and self.find_exe() is not None):
            raise VoiceEngineError(409, NO_ENGINE)

    def describe_kind(self, family: str) -> dict:
        self.engine_ready_for_profiles()
        try:
            return {**voice_profile.describe(self.engine_dir, family), "canTranscribe": self.has_transcriber()}
        except voice_profile.ProfileError as e:
            raise VoiceEngineError(e.status, e.message)

    def has_transcriber(self) -> bool:
        """The speech to text model is here. It only comes with some of the listed voices."""
        return (self.models_dir / ASR_FILE.name).is_file()

    def _profile_file(self, path: str) -> dict:
        p = Path(str(path or "").strip().strip('"'))
        if not str(path or "").strip() or p.suffix.lower() != ".gguf":
            raise VoiceEngineError(400, voice_own.NOT_VOICE)
        if not p.is_file():
            raise VoiceEngineError(400, voice_own.NOT_FOUND)
        st = p.stat()
        return {"path": str(p.resolve()), "size": st.st_size, "mtime": st.st_mtime_ns}

    def build_profile(self, asked: dict, copy: bool = False) -> dict:
        """Check everything the form asked for and give back the row to keep. `asked`: {"key"?, "name", "path", "deps": {id: path}, "clone", "transcript", "moods", "settings"}.
        Nothing is started or saved here."""
        self._not_while_testing()
        model = self._profile_file(asked.get("path"))
        family = voice_own.family_of(model["path"])
        if family is None:
            raise VoiceEngineError(400, voice_own.NOT_VOICE)
        listed = next((vm.label for vm in self.catalog.values() if not vm.custom and vm.family == family), "")
        if listed:
            raise VoiceEngineError(400, voice_own.wrong_kind(family, self.vmodel.label, self.catalog))
        desc = self.describe_kind(family)
        try:
            voice_profile.parse_settings(asked.get("settings"), desc)
        except voice_profile.ProfileError as e:
            raise VoiceEngineError(e.status, e.message)
        deps, sent = [], asked.get("deps") if isinstance(asked.get("deps"), dict) else {}
        for need in desc["needs"]:
            deps.append({"id": need["id"], **self._profile_file(sent.get(need["id"]))})
        old = self.profiles().get(str(asked.get("key") or ""))
        key = old["key"] if old else PROFILE_PREFIX + secrets.token_hex(4)
        taken = [vm.label for k, vm in self.catalog.items() if k != key]
        file = voice_own.clean_name(Path(model["path"]).name)
        name = voice_profile.unique_name(asked.get("name"), taken) if voice_profile.plain_text(asked.get("name")) else voice_profile.suggest_name(desc["model"], file, taken)
        clone = desc["canClone"] and (desc["onlyClones"] or asked.get("clone") is not False)
        return {"key": key, "name": name, "family": family, "model": desc["model"], "file": file, **model, "copy": bool(copy), "deps": deps,
                "clone": clone, "transcript": clone and desc["takesTranscript"] and asked.get("transcript") is not False,
                "needsClip": clone and (desc["onlyClones"] or desc["needsTranscript"]), "moods": "keep" if asked.get("moods") == "keep" else "remove",
                "settings": str(asked.get("settings") or "").strip()}

    def _test_clip(self, row: dict) -> Optional[str]:
        """The voice whose clip the test line copies: one of the player's own first, else one the game sent. None when cloning is off."""
        if not row["clone"]:
            return None
        usable = [r for r in self.clips.listing() if r.get("supported")]
        pick = next((r for r in usable if r.get("source") == "yours"), None) or (usable[0] if usable else None)
        if pick is None:
            raise VoiceEngineError(409, NEEDS_CLIP_TO_TEST)
        voice = str(pick.get("voice") or "")
        if row["transcript"] and not self.clips.words_for(voice) and not self.has_transcriber():
            raise VoiceEngineError(409, NO_TRANSCRIBER)
        return voice

    def start_trial(self, row: dict) -> dict:
        """Pause the voice, speak one line with the new profile, then put the voice back. The profile is only kept when the line was really made."""
        self._not_while_testing()
        if self.job and self.job.state == "running":
            raise VoiceEngineError(409, f"Install in progress · `{self.voice_name}` is installing right now. Wait for it to finish first.")
        clip = self._test_clip(row)
        was_running = bool(self.proc and self.proc.poll() is None and self.state in ("starting", "getting_ready", "ready", "too_slow"))
        self.trial = {"state": "testing", "key": row["key"], "name": row["name"], "previousKey": self.model_key, "previous": self.vmodel.label,
                      "wasRunning": was_running, "back": False, "details": ""}
        self.trial_audio = b""
        self._trial_resume = was_running
        self._trial_task = asyncio.ensure_future(self._run_trial(row, clip))
        return self.trial

    async def _run_trial(self, row: dict, clip: Optional[str]) -> None:
        trial, previous, key = self.trial, self.model_key, row["key"]
        passed, details, token = False, "", TRIAL_LINE.set(True)
        try:
            async with self._lock:
                await self._stop_quietly(keep_state=True)
                if self._recorded() is not None:
                    raise VoiceEngineError(409, STILL_RUNNING)
                self._put_profile(row)
                self._apply_model(key, row)
                self.state, self.detail, self.speed_check = "stopped", "", None
            await self._start(False)
            if self.state not in ("ready", "too_slow"):
                raise VoiceEngineError(502, self.detail)
            self.state = "ready"
            res = await self.synthesize(PROFILE_TEST_LINE, None, voice=clip, test=True, timeout=180)
            if not res.wav or len(res.wav) <= 44:          # (a WAV header and no sound is not a line)
                raise VoiceEngineError(502, LINE_FAILED)
            self.trial_audio, passed = res.wav, True
        except VoiceEngineError as e:
            printed = ""
            try:
                printed = (self.folder / "engine-stdout.log").read_text(encoding="utf-8", errors="replace")[-20000:]
            except OSError:
                pass
            details = "\n".join(x for x in (e.message, last_output_lines(self.redact(printed))) if x)
        except Exception as e:
            details = f"{e.__class__.__name__}: {self.redact(str(e))[:300]}"
        finally:
            TRIAL_LINE.reset(token)
            try:
                async with self._lock:
                    await self._stop_quietly()
                    if passed:
                        saved = self.profiles()
                        saved[key] = row
                        self._write_state(profiles=saved)
                    CUSTOM_MODELS.pop(key, None)
                    self._load_profiles()
                    self._apply_model(previous if previous in self.catalog else DEFAULT_VOICE_MODEL)
                    self.state, self.detail, self.speed_check = ("stopped" if self.installed() else "not_installed"), "", None
                if self._trial_resume:
                    await self._start(False)
            except VoiceEngineError as e:
                self.log(e.message)
            finally:
                trial.update(state="ok" if passed else "failed", back=self._trial_resume and self.state in ("ready", "too_slow"), details=details[:1500])
                self.log(f"{row['name']}: the test line {'was made' if passed else 'failed'}")

    async def use_profile(self, key: str) -> None:
        if key not in self.profiles():
            raise VoiceEngineError(400, "Unknown voice · MultiProxy doesn't recognize that voice.")
        await self.select_model(key)
        self.dismiss_trial()
        await self.start()

    def dismiss_trial(self) -> None:
        if not self.testing():
            self.trial, self.trial_audio = None, b""

    def _drop_profile_copies(self, row: dict) -> None:
        """Delete the files this device was SENT for a profile (inside models/own/kinds), never one another profile uses and never a file the player keeps."""
        if not row.get("copy"):
            return
        root = (self.models_dir / voice_own.FOLDER / voice_own.KINDS_FOLDER).resolve()
        used = {x["path"] for r in self.profiles().values() if r["key"] != row["key"] for x in [r] + list(r.get("deps") or [])}
        for f in [row] + list(row.get("deps") or []):
            p = Path(f["path"])
            try:
                if f["path"] not in used and p.parent.parent.resolve() == root and p.is_file() and not p.is_symlink():
                    p.unlink()
                    p.parent.rmdir()
            except OSError:
                pass

    async def remove_profile(self, key: str) -> None:
        """Forget a player's own voice and delete the copies this device was sent. A voice in use is stopped and another installed one is chosen."""
        self._not_while_testing()
        row = self.profiles().get(key)
        if row is None:
            return
        async with self._lock:
            if key == self.model_key:
                await self._stop_quietly(keep_state=True)
                others = [k for k in self.installed_models() if k != key]
                other = others[0] if others else DEFAULT_VOICE_MODEL
                self._apply_model(other)
                self._write_state(active=other)
                self.state, self.detail, self.speed_check = ("stopped" if self.installed() else "not_installed"), "", None
            self._drop_profile_copies(row)
            saved = self.profiles()
            saved.pop(key, None)
            self._write_state(profiles=saved)
            self.catalog.pop(key, None)
            CUSTOM_MODELS.pop(key, None)
        self.dismiss_trial()
        self.log(f"Removed your own voice {row.get('name')}")

    def profile_problem(self, row: dict) -> str:
        """Why a profile's files can't be used now: one gone, or one changed since it was tested. "" when they are as they were."""
        for f in [row] + list(row.get("deps") or []):
            p = Path(f["path"])
            try:
                st = p.stat()
            except OSError:
                return FILE_GONE.format(file=p.name)
            if st.st_size != f.get("size") or (not row.get("copy") and f.get("mtime") and st.st_mtime_ns != f["mtime"]):
                return FILE_CHANGED.format(file=p.name)
        return ""

    # ---- the player's own voice files (voice_own.py) ----
    def own_files(self, key: Optional[str] = None) -> list:
        """The files the player added for a voice on this device: [{"name", "path", "size", "sha256", "copy"}]. `copy`: sent from the main device into this folder."""
        rows = (self._read_state().get("own") or {}).get(key or self.model_key)
        return [r for r in rows or [] if isinstance(r, dict) and r.get("name") and r.get("path")]

    def own_names(self) -> list:
        own = self._read_state().get("own") or {}
        return [r["name"] for k in self.catalog for r in own.get(k) or [] if isinstance(r, dict) and r.get("name") and r.get("path")]

    def _own_entry(self, name: Optional[str], key: Optional[str] = None) -> Optional[dict]:
        return next((r for r in self.own_files(key) if r["name"] == name), None)

    @property
    def model_path(self) -> Path:
        """The model file the voice is started with."""
        if self.profile is not None:
            return Path(self.profile["path"])
        return Path(self.own["path"]) if self.own is not None else self.models_dir / self.model.name

    def add_own(self, path: str, voice: str = "", copy: bool = False, sha256: str = "") -> dict:
        """Add the player's own file for a voice installed on this device. Nothing is copied or changed: it only joins the list under "How it should sound"."""
        key = voice or self.model_key
        if key not in self.catalog:
            raise VoiceEngineError(400, "Unknown voice · MultiProxy doesn't recognize that voice.")
        if key not in self.installed_models():
            raise VoiceEngineError(409, f"Voice not installed · `{self.catalog[key].name}` isn't installed yet.")
        try:
            p = voice_own.check_file(path, key, self.catalog)
        except voice_own.OwnFileError as e:
            raise VoiceEngineError(e.status, e.message)
        name = voice_own.clean_name(p.name)
        if name.lower() in {n.lower() for n in self.own_names()} | voice_own.pinned_names(self.catalog):
            raise VoiceEngineError(409, voice_own.SAME_NAME.format(device="This device"))
        entry = {"name": name, "path": str(p.resolve()), "size": p.stat().st_size, "sha256": sha256, "copy": bool(copy)}
        own = dict(self._read_state().get("own") or {})
        own[key] = self.own_files(key) + [entry]
        self._write_state(own=own)
        self.own_failed = None
        self.log(f"Added your own file for {self.catalog[key].name}: {name}")
        return entry

    def _drop_own_copy(self, entry: dict) -> None:
        """Delete a file only when it is the copy this device was sent (in its own `models/own` folder). The player's own original is never deleted."""
        if not entry.get("copy"):
            return
        p = Path(entry["path"])
        try:
            if p.parent.resolve() == (self.models_dir / voice_own.FOLDER).resolve() and p.is_file() and not p.is_symlink():
                p.unlink()
        except OSError:
            self.log(f"{p.name} is still in use and was left behind")

    def _forget_own(self, key: str, name: str) -> None:
        st = self._read_state()
        own, chosen, good = dict(st.get("own") or {}), dict(st.get("ownChosen") or {}), dict(st.get("lastGood") or {})
        own[key] = [r for r in self.own_files(key) if r["name"] != name]
        for d in (chosen, good):
            if d.get(key) == name:
                d.pop(key)
        self._write_state(own=own, ownChosen=chosen, lastGood=good)

    async def remove_own(self, name: str) -> None:
        """Take an added file off the list. A voice running on it goes back to MultiProxy's file first."""
        key = next((k for k in self.catalog if self._own_entry(name, k) is not None), None)
        if key is None:
            return
        if self.job and self.job.state == "running":
            raise VoiceEngineError(409, f"Install in progress · `{self.voice_name}` is installing right now. Wait for it to finish first.")
        entry = self._own_entry(name, key)
        if key == self.model_key and self.own is not None and self.own["name"] == name:
            await self._switch_own(None)
        self._forget_own(key, name)
        self._drop_own_copy(entry)
        self.own_failed = None
        self.log(f"Removed your own file {name}")

    def _set_own(self, entry: Optional[dict]) -> None:
        """Make an added file (None: MultiProxy's own) the one the chosen voice runs."""
        chosen = dict(self._read_state().get("ownChosen") or {})
        if entry is None:
            chosen.pop(self.model_key, None)
        else:
            chosen[self.model_key] = entry["name"]
        self._write_state(ownChosen=chosen)
        self._apply_model(self.model_key)

    async def _switch_own(self, entry: Optional[dict]) -> None:
        was_running = bool(self.proc and self.proc.poll() is None and self.state in ("starting", "getting_ready", "ready", "too_slow"))
        async with self._lock:
            await self._stop_quietly(keep_state=True)
            if self._recorded() is not None:
                self.log(STILL_RUNNING)
                raise VoiceEngineError(409, STILL_RUNNING)
            self._set_own(entry)
            self.state, self.detail, self.speed_check = ("stopped" if self.installed() else "not_installed"), "", None
        self.log(f"{self.voice_name} now uses {entry['name'] if entry else 'the file MultiProxy downloaded'}")
        if was_running:
            await self.start()
            if self.state == "ready" and self.after_take_start is not None:
                try:
                    self.after_take_start()
                except Exception:
                    pass

    def _used_label(self) -> str:
        if self.own is not None:
            return self.own["name"]
        t = self.catalog[self.model_key].take(self.take_key)
        return t.label if t is not None else "MultiProxy's file"

    async def _own_fallback(self, name: str, why: str) -> bool:
        """The own file `name` would not load: go back to what last worked (another added file, else MultiProxy's own) and remember why. False: something else changed meanwhile."""
        async with self._lock:
            if self.own is None or self.own["name"] != name:
                return False
            await self._stop_quietly(keep_state=True)
            if self._recorded() is not None:
                return False
            good = (self._read_state().get("lastGood") or {}).get(self.model_key)
            entry = self._own_entry(good) if good and good != name else None
            self._set_own(entry if entry is not None and Path(entry["path"]).is_file() else None)
            self.state, self.detail, self.speed_check = ("stopped" if self.installed() else "not_installed"), "", None
            reason = why.split(" · ", 1)[-1].strip().rstrip(".")
            self.own_failed = {"voice": self.model_key, "file": name,
                               "message": f"Your file didn't load · `{name}` didn't load" + (f" ({reason})" if reason else "") + f". Back on `{self._used_label()}`."}
            self.log(self.own_failed["message"])
        return True

    async def start(self, _previous: bool = False) -> None:
        """Start the voice. A player's own file that is gone or will not load never leaves the device silent: the voice goes back to what worked and starts on that."""
        if self.testing():
            return          # (the test puts the voice back itself)
        if self.own is not None and self.installed() and not Path(self.own["path"]).is_file():
            await self._own_fallback(self.own["name"], "the file isn't where it was")
        tried = self.own["name"] if self.own is not None else None
        await self._start(_previous)
        if tried is not None and self.state in ("died", "error") and await self._own_fallback(tried, self.detail):
            await self._start(_previous)
        if self.state in ("ready", "too_slow"):
            good = dict(self._read_state().get("lastGood") or {})
            now = self.own["name"] if self.own is not None else ""
            if good.get(self.model_key, "") != now:
                good[self.model_key] = now
                self._write_state(lastGood=good)

    def _saved_take(self, vm: VoiceModel) -> str:
        """The way this device runs that voice (kept per device in the state file); the default way when nothing was chosen or the saved word is not one MultiProxy knows."""
        if not vm.takes:
            return ""
        saved = (self._read_state().get("takes") or {}).get(vm.key)
        return saved if vm.take(saved) is not None else vm.default_take

    @disk_reads.remembered
    def installed_models(self) -> list:
        """Keys of the voice models whose file is on this PC with the engine (more than one can be installed; one is chosen)."""
        d = self._read_state()
        if not (d.get("installed") and self.find_exe() is not None):
            return []
        mine = self.profiles()
        return [k for k, vm in list(self.catalog.items()) if (k in mine if vm.custom else any((self.models_dir / f.name).is_file() for f in (vm.model_files() + ((self.model,) if k == self.model_key else ()))))]

    async def select_model(self, key: str) -> None:
        """Choose which installed (or still to be installed) voice model this PC uses. A running voice is stopped first."""
        if key not in self.catalog:
            raise VoiceEngineError(400, "Unknown voice · MultiProxy doesn't recognize that voice.")
        self._not_while_testing()
        if key == self.model_key:
            return
        if self.job and self.job.state == "running":
            raise VoiceEngineError(409, f"Install in progress · `{self.voice_name}` is installing right now. Wait for it to finish first.")
        async with self._lock:
            self.let_go_at = time.time()
            await self._stop_quietly(keep_state=True)
            if self._recorded() is not None:
                self.log(STILL_RUNNING)
                raise VoiceEngineError(409, STILL_RUNNING)
            self._apply_model(key)
            self._write_state(active=key)
            self.state, self.detail, self.speed_check, self.job = ("stopped" if self.installed() else "not_installed"), "", None, None
        self.log(f"Voice model chosen: {self.vmodel.name}")

    # ---- places ----
    @property
    def folder(self) -> Path:
        return Path(self._folder_fn())

    @property
    def engine_dir(self) -> Path:
        return self.folder / "engine"

    @property
    def models_dir(self) -> Path:
        return self.folder / "models"

    @property
    def clips_dir(self) -> Path:
        return self.folder / "clips"

    @property
    def clips(self):
        """The player's own voice clips on this device (voice_clips.py; imported here, not at the top, because that file imports this one)."""
        if self._clips is None:
            from voice_clips import ClipStore
            self._clips = ClipStore(lambda: self.clips_dir, self.log)
        return self._clips

    @property
    def state_file(self) -> Path:
        return self.folder / "voice-state.json"

    @property
    def log_file(self) -> Path:
        return self.folder / "voice-engine.log"

    @disk_reads.remembered
    def _read_state(self) -> dict:
        try:
            with disk_reads.path_lock(self.state_file), open(self.state_file, "r", encoding="utf-8") as f:
                d = json.load(f)
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def _write_state(self, **changes) -> None:
        d = self._read_state()
        d.update(changes)
        self.folder.mkdir(parents=True, exist_ok=True)
        tmp = self.state_file.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=1)
        with disk_reads.path_lock(self.state_file):          # (never half-written for a status read on another thread)
            os.replace(tmp, self.state_file)

    def set_emotion_strength(self, value: Any) -> int:
        """Choose Breeze's emotion strength (1 to 10; a number outside is clamped, anything else becomes the default) and keep it. Returns the number now in use."""
        n = clean_strength(value)
        self._write_state(emotionStrength=n)
        self.emotion_strength = n
        return n

    # ---- voice volume (2026-12-09): a steadier loudness, from an evened copy of the sample ----
    def set_volume(self, on: Any = None, step: Any = None) -> dict:
        """Choose Voice volume's On/Off and/or its 1 to 10 step (what is left out stays as it was) and keep it. Returns the setting now in use."""
        if on is not None:
            self.volume_on = bool(on)
            self._write_state(volumeOn=self.volume_on)
        if step is not None:
            self.volume_step = voice_volume.clean_step(step)
            self._write_state(volumeStep=self.volume_step)
        return self.volume_setting()

    def volume_setting(self) -> dict:
        return {"on": self.volume_on, "step": self.volume_step}

    def line_volume_for(self, voice: Optional[str]) -> dict:
        """The volume setting for a line said by the voice `voice`: the general setting, with that voice's own step when it has Custom (`volume_for`, set by the main device)."""
        mine = None
        if self.volume_for is not None and voice and self.volume_on:
            try:
                mine = voice_volume.clean_step_or_none(self.volume_for(voice))
            except Exception:
                mine = None
        return {"on": self.volume_on, "step": mine if mine is not None else self.volume_step}

    @contextmanager
    def volume_scope(self, voice: Optional[str]):
        """While a line for `voice` is made here, its volume is that voice's (unless the main device already sent one with the line)."""
        if voice_volume.LINE_VOLUME.get() is not None:
            yield
            return
        token = voice_volume.LINE_VOLUME.set(self.line_volume_for(voice))
        try:
            yield
        finally:
            try:
                voice_volume.LINE_VOLUME.reset(token)
            except ValueError:
                pass

    def line_volume(self) -> dict:
        """The volume a line made here uses: what was sent with it (LINE_VOLUME: the main device's choice for that voice), else this device's own general setting."""
        return voice_volume.LINE_VOLUME.get() or self.volume_setting()

    # ---- emotion strength per person, and the player's own mood words (2026-12-05) ----
    def strength_for(self, name: Optional[str]) -> int:
        """The emotion strength for a line said by `name` (voice_service.speaker_of): that person's own number when they have one (any case), else Everyone's (`emotion_strength`)."""
        key = clean_person_name(name).casefold() if name else ""
        if key:
            for n, v in self.emotion_people.items():
                if n.casefold() == key:
                    return v
        return self.emotion_strength

    def set_person_strength(self, name: Any, value: Any) -> dict:
        """Give `name` their own strength (1 to 10), or remove theirs with `value` None. A name already on the list keeps the spelling it was first typed with. Returns the list."""
        name = clean_person_name(name)
        if not name:
            raise ValueError("No name · Type the person's name first.")
        people = dict(self.emotion_people)
        same = next((n for n in people if n.casefold() == name.casefold()), None)
        if value is None:
            people.pop(same or name, None)
        else:
            if same is None and len(people) >= PEOPLE_MAX:
                raise ValueError(f"List full · Up to {PEOPLE_MAX} people can have their own strength.")
            people[same or name] = clean_strength(value)
        self.emotion_people = clean_people(people)
        self._write_state(emotionPeople=self.emotion_people)
        return self.emotion_people

    def set_mood_words(self, key: str, words: Any) -> dict:
        """The player's own words for one mood; empty (or None, or the built-in words) puts the built-in words back. Returns the changed moods."""
        if key not in DIRECTIONS:
            raise ValueError("Unknown mood · That mood isn't one MultiProxy knows.")
        moods = dict(self.mood_words)
        moods[key] = clean_mood_words(words)
        self.mood_words = clean_moods(moods)
        self._write_state(moodWords=self.mood_words)
        return self.mood_words

    def reset_moods(self) -> dict:
        """Every mood back to the built-in words."""
        self.mood_words = {}
        self._write_state(moodWords={})
        return self.mood_words

    def line_moods(self) -> dict:
        """The mood words a line made here uses: the ones the main device sent with it (LINE_MOODS), else this device's own."""
        sent = LINE_MOODS.get()
        return self.mood_words if sent is None else sent

    @property
    def inworld_door(self) -> bool:
        """The Inworld-style door (streaming voice, voice_inworld.py) is switched on: Breeze is then written with a streaming entry. Off unless the state file says so (part 2 adds the Voice tab choice)."""
        return bool(self._read_state().get("inworldDoor"))

    def set_inworld_door(self, on: bool) -> bool:
        """Switch the door on or off (kept in the state file). The engine entry changes at the NEXT start of the voice; True when a restart is needed for it to apply."""
        self._write_state(inworldDoor=bool(on))
        return bool(on) != bool(self.streaming_entry) and self.state in ("ready", "starting", "getting_ready")

    @disk_reads.remembered
    def installed(self) -> bool:
        d = self._read_state()
        return bool(d.get("installed")) and self.find_exe() is not None and (self.profile is not None or (self.models_dir / self.model.name).is_file())

    @disk_reads.remembered
    def find_exe(self) -> Optional[Path]:
        if not self.engine_dir.is_dir() or not safe_paths.is_local_fixed(self.engine_dir):
            return None                                   # (never a program that sits on a network share: it could be changed by anyone there)
        for p in self.engine_dir.rglob(ENGINE_EXE):
            return p
        return None

    def _refresh_state(self) -> None:
        if self.state in ("starting", "getting_ready", "ready", "too_slow", "installing", "died", "error"):
            return        # (a problem stays on show until the player starts, stops or uninstalls)
        self.state = "stopped" if self.installed() else "not_installed"
        if self.state == "not_installed":
            self.detail = ""

    # ---- log ----
    def log(self, message: str) -> None:
        line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {self.redact(message.replace('**', ''))}"   # the stars are for the screen only
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            self._roll_log()
            with open(self.log_file, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except OSError:
            pass
        self.output.add("multiproxy", line[20:])           # (the same words without the time: the window shows its own)

    def _roll_log(self) -> None:
        roll_log(self.log_file)

    def output_since(self, since: int = 0, limit: int = 200) -> dict:
        """What the Engine output window shows: the lines after number `since` (the last `limit` when `since` is 0), which voice model is loaded and the engine's state."""
        d = self.output.since(since, limit)
        d["lines"] = [{**x, "text": self.redact(x["text"])} for x in d["lines"]]          # (masked again as it is read, whatever the masking was when the line was printed)
        return {**d, "model": self.model_key, "modelName": self.voice_name, "state": self.state}

    def log_tail(self, lines: int = 80) -> str:
        out = []
        for p in (self.log_file, self.folder / "engine-trace.log", self.folder / "engine-stdout.log"):      # (the engine's own errors, like a missing library, are only in the last)
            try:
                with open(p, "r", encoding="utf-8", errors="replace") as f:
                    tail = f.read()[-20000:].splitlines()[-lines:]
                out.append(f"--- {p.name} ---\n" + "\n".join(self.redact(x) for x in tail))
            except OSError:
                continue
        return "\n".join(out)

    # ---- the fit check ----
    def _choice(self) -> Optional[dict]:
        try:
            c = self._gpu_choice_fn()
        except Exception:
            return None
        return c if isinstance(c, dict) and c.get("id") else None

    def chosen_card(self):
        """The card remembered for this AI if this device still has it, else None (Automatic). No choice stored: no card is read at all."""
        choice = self._choice()
        if not choice:
            return None
        try:
            return next((c for c in self._cards_fn() if c.id == choice["id"]), None)
        except Exception:
            return None

    def not_offered(self) -> list:
        """The voices this device's lists leave out (VOICES_NOT_ON): the ones the engine build it would get (or has) can't run. Read from the cards at most once a minute, on a
        worker thread (the status is asked for all the time): the first answer is empty, and the lists fix themselves a moment later."""
        now = time.monotonic()
        keys, at, busy = self._offer
        if not busy and now - at > 60:
            self._offer = (keys, at, True)

            def look() -> None:
                try:
                    build, _ = choose_build(self.hardware())
                    found = [k for k in self.catalog if voice_not_on(build, k)]
                except Exception:
                    found = []
                self._offer = (found, time.monotonic(), False)

            threading.Thread(target=look, daemon=True).start()
        return list(keys)

    def hardware(self) -> Hardware:
        hw = self._hardware_fn(self.folder)
        card = self.chosen_card() if self._choice() else None
        return gpu_choice.apply_card(hw, card) if card is not None else hw

    def _own_vram_bytes(self) -> int:
        """The graphics memory this device's own running voice program holds right now; 0 when it is not running or the figure cannot be read (never a made-up number)."""
        try:
            if self._own_vram_fn is not None:
                return max(0, int(self._own_vram_fn() or 0))
            proc = self.proc
            if not proc or proc.poll() is not None or self.state not in ("starting", "getting_ready", "ready", "too_slow"):
                return 0
            if sys.platform == "win32":
                import gpu_counters
                mb = (gpu_counters.read_pid(proc.pid) or {}).get("own_mb")
            else:
                import gpu_monitor
                out = gpu_monitor._run(["nvidia-smi", "--query-compute-apps=pid,used_memory", "--format=csv,noheader,nounits"])
                mb = gpu_monitor.parse_nvidia_compute_apps(out).get(proc.pid) if out else None
            return int(mb) * 1024 * 1024 if mb else 0
        except Exception:
            return 0

    def on_card(self) -> list:
        """The voice's programs that hold graphics memory (the second Breeze engine too), for LocalModels.others_on_card (the chat engine cannot see them)."""
        procs = [(self.proc, self.state), (getattr(self.second, "proc", None), getattr(self.second, "state", ""))]
        alive = [(p, state) for p, state in procs if p is not None and p.poll() is None]
        if not alive:
            return []
        build = self.builds.get(self._read_state().get("build")) or next(iter(self.builds.values()), None)
        if build is not None and build.backend == "cpu":
            return []

        def estimate() -> int:
            if self.own is not None or self.profile is not None:
                return ((self.own or self.profile).get("size") or 0) // (1024 * 1024)          # all that is known of an added file
            vm = self.catalog[self.model_key]
            row = vm.with_take(self.take_key) if vm.take(self.take_key) is not None else vm
            return (row.vram_vulkan_bytes if build is not None and build.backend == "vulkan" else row.vram_bytes) // (1024 * 1024)

        card = (self._choice() or {}).get("id")
        return [{"name": "voice", "pid": p.pid, "loading": state in ("starting", "getting_ready"), "card": card, "estimate": estimate} for p, state in alive]

    def model_for(self, key: Optional[str] = None) -> VoiceModel:
        """A voice model by key (None: the chosen one). Raises a plain 400 for a key MultiProxy doesn't know."""
        if key in (None, "", self.model_key):
            return self.vmodel
        if key not in self.catalog:
            raise VoiceEngineError(400, "Unknown voice · MultiProxy doesn't recognize that voice.")
        return self.catalog[key]

    def fit_check(self, key: Optional[str] = None, take: Optional[str] = None) -> Fit:
        vm = self.model_for(key)
        if take:
            base = self.catalog[vm.key]
            if base.take(take) is None:
                raise VoiceEngineError(400, "Unknown choice · MultiProxy doesn't recognize that choice.")
            vm = base.with_take(take)                 # the voice run that way: its file, its memory figure
        fit = assess(self.hardware(), vm, lambda specs: sum(s.size for s in specs if self.store.has(s)))
        if fit.build and fit.build not in self.builds:
            fit.build = next(iter(self.builds), None)
        return fit

    # ---- how it should sound (Breeze: Quickest, Standard, More natural, Most natural) ----
    def _take_or_400(self, key: str) -> tuple:
        vm = self.catalog[self.model_key]
        t = vm.take(key)
        if t is None:
            raise VoiceEngineError(400, "Unknown choice · MultiProxy doesn't recognize that choice.")
        return vm, t

    @disk_reads.remembered
    def takes_info(self) -> list:
        """The choices for the card: what each is, how it reads, what it still needs to download (0 when its file is already on this device), and which one is in use. [] for a voice with one way."""
        vm = self.catalog[self.model_key]
        out = []
        for t in vm.takes:
            f = vm.with_take(t.key).file
            on_disk = (self.models_dir / f.name).is_file()
            out.append({"key": t.key, "label": t.label, "oneLine": t.one_line, "speed": t.speed, "ownSeconds": self.own_seconds(t.key), "memory": t.memory_text,
                        "downloadBytes": f.size, "needsDownloadBytes": 0 if on_disk else f.size, "onDisk": on_disk, "converts": t.converts, "chosen": t.key == self.take_key})
        mine = self.own_files()
        if mine and not vm.takes:          # a voice with one way: MultiProxy's file is listed too, so there is something to go back to
            out.append({"key": voice_own.PINNED, "label": "MultiProxy's file", "oneLine": "The file MultiProxy downloaded.", "speed": "", "memory": "",
                        "downloadBytes": self.model.size, "needsDownloadBytes": 0, "onDisk": True, "converts": False, "chosen": self.own is None})
        for r in mine:
            key = voice_own.PREFIX + r["name"]
            out.append({"key": key, "label": r["name"], "oneLine": "Your own file.", "speed": "", "memory": "", "downloadBytes": r.get("size") or 0, "needsDownloadBytes": 0,
                        "onDisk": Path(r["path"]).is_file(), "converts": False, "chosen": key == self.take_key, "own": True})
        return out

    def take_fit(self, key: str) -> Fit:
        """Can this device run the voice the way `key` says, right now: the graphics memory against that way's own figure (a warning, never a refusal) and the room for its file if it
        still has to be downloaded (a refusal)."""
        if key == voice_own.PINNED:
            return Fit(verdict="ok")
        if key.startswith(voice_own.PREFIX):          # an added file: all that is known is its size against the card's memory (a warning, never a refusal)
            entry = self._own_entry(key[len(voice_own.PREFIX):])
            if entry is None:
                raise VoiceEngineError(400, "Unknown choice · MultiProxy doesn't recognize that choice.")
            fit = Fit(verdict="ok")
            gpu, size = self.hardware().gpu, entry.get("size") or 0
            total = gpu.memory_mb * 1024 * 1024 if gpu is not None and gpu.memory_mb else 0
            if total and size > total:
                fit.warnings.append(f"File may not fit · This file is {gb_plain(size)} and the graphics card has {gb_plain(total)} of memory.")
                fit.flags.append("vram")
                fit.verdict = "warn"
            return fit
        vm, t = self._take_or_400(key)
        row = vm.with_take(key)
        hw = self.hardware()
        held = self._own_vram_bytes()
        if held and hw.free_vram_bytes is not None:
            hw.free_vram_bytes += held          # this voice's own memory is free again once it is stopped for the switch, so it counts as room
        fit = Fit(verdict="ok")
        on_disk = (self.models_dir / row.file.name).is_file()
        need = 0 if on_disk or self.store.has(row.file) else row.file.size
        fit.need_disk_bytes = need + (DISK_MARGIN_BYTES if need else 0)
        if need and hw.free_disk_bytes is not None and hw.free_disk_bytes < fit.need_disk_bytes:
            fit.reasons.append(f"Not enough disk space · `{vm.name}` needs about {gb(fit.need_disk_bytes)} free, and only {gb(hw.free_disk_bytes)} is available on that drive.")
            fit.verdict = "refuse"
            return fit
        build = self.builds.get(self._read_state().get("build"))
        figure = row.vram_vulkan_bytes if build is not None and build.backend == "vulkan" else row.vram_bytes
        fit.need_vram_bytes, fit.free_vram_bytes = figure, hw.free_vram_bytes
        if hw.free_vram_bytes is not None and hw.free_vram_bytes < figure:
            fit.warnings.append(f"Low graphics memory · `{vm.name}` needs about {gb_plain(figure)}, with only {gb_plain(hw.free_vram_bytes)} of graphics memory free. Pick another option or close other programs.")
            fit.flags.append("vram")
            fit.verdict = "warn"
        return fit

    def _set_take(self, t: Take) -> None:
        vm = self.catalog[self.model_key]
        saved = dict(self._read_state().get("takes") or {})
        saved[vm.key] = t.key
        chosen = dict(self._read_state().get("ownChosen") or {})
        chosen.pop(vm.key, None)
        self._write_state(takes=saved, ownChosen=chosen)
        self.own = None
        self.take_key = t.key
        self.model = vm.with_take(t.key).file

    async def choose_take(self, key: str, source: Optional[Source] = None) -> None:
        """Choose how the chosen voice runs. A file that is already here is switched to at once (a running voice is stopped and started again); one that is not is downloaded first, with the
        voice still running as it is, and the switch (and the one restart) happens when the file is in place. A download that fails changes nothing: the old way stays chosen."""
        self._not_while_testing()
        self.own_failed = None
        if key == voice_own.PINNED or key.startswith(voice_own.PREFIX):
            entry = None if key == voice_own.PINNED else self._own_entry(key[len(voice_own.PREFIX):])
            if key != voice_own.PINNED and entry is None:
                raise VoiceEngineError(400, "Unknown choice · MultiProxy doesn't recognize that choice.")
            if entry is not None and not Path(entry["path"]).is_file():
                raise VoiceEngineError(409, voice_own.NOT_FOUND)
            if (entry or {}).get("name") == (self.own or {}).get("name"):
                return
            if self.job and self.job.state == "running":
                raise VoiceEngineError(409, f"Install in progress · `{self.voice_name}` is installing right now. Wait for it to finish first.")
            await self._switch_own(entry)
            return
        vm, t = self._take_or_400(key)
        if key == self.take_key:
            return
        if self.job and self.job.state == "running":
            raise VoiceEngineError(409, f"Install in progress · `{self.voice_name}` is installing right now. Wait for it to finish first.")
        if not self.installed():                                   # nothing to switch yet: remember the choice, the install fetches that file
            async with self._lock:
                self._set_take(t)
                self.state, self.detail, self.speed_check, self.job = ("stopped" if self.installed() else "not_installed"), "", None, None
            self.log(f"{vm.name} will run as {t.label}")
            return
        f = vm.with_take(key).file
        if (self.models_dir / f.name).is_file():
            await self._switch_take(t)
            return
        fit = self.take_fit(key)
        if fit.verdict == "refuse":
            raise VoiceEngineError(507, " ".join(fit.reasons))
        job = InstallJob(total=f.size, step="take", take=key)
        self.job = job
        job.task = asyncio.ensure_future(self._fetch_take(job, t, f, source or InternetSource()))

    async def _switch_take(self, t: Take) -> None:
        vm = self.catalog[self.model_key]
        was_running = bool(self.proc and self.proc.poll() is None and self.state in ("starting", "getting_ready", "ready", "too_slow"))
        async with self._lock:
            await self._stop_quietly(keep_state=True)
            if self._recorded() is not None:
                self.log(STILL_RUNNING)
                raise VoiceEngineError(409, STILL_RUNNING)
            self._set_take(t)
            self.state, self.detail, self.speed_check = ("stopped" if self.installed() else "not_installed"), "", None
        self.log(f"{vm.name} now runs as {t.label}")
        if was_running:
            await self.start()
            if self.state == "ready" and self.after_take_start is not None:
                try:
                    self.after_take_start()
                except Exception:
                    pass

    async def _fetch_take(self, job: InstallJob, t: Take, f: FileSpec, source: Source) -> None:
        def on_bytes(n: int) -> None:
            job.meter.note(n)
            job.done = max(0, job.done + n)

        try:
            self.log(f"Downloading the file for {t.label}: {f.name} ({gb(f.size)})")
            kept = await self.store.get(f, source, on_bytes)
            how = await asyncio.to_thread(link_or_copy, kept, self.models_dir / f.name)
            self.log(f"{t.label} file in place ({how})")
            job.state = "done"
            await self._switch_take(t)
        except asyncio.CancelledError:
            job.state = "cancelled"
            self.log("Download cancelled (what was downloaded is kept, so it carries on from there)")
            raise
        except LocalModelError as e:
            job.state, job.error = "error", (e.message if hasattr(e, "message") else str(e)).replace("Hit Download", "Hit Install")
            if "safety check" in job.error:
                job.bad_file = damaged_file(job.error)
            self.log(f"Download failed: {job.error}")
        except VoiceEngineError as e:
            job.state, job.error = "error", e.message
            self.log(f"Switching to {t.label} failed: {e.message}")
        except Exception as e:
            job.state, job.error = "error", f"Take download failed · Couldn't download the file for `{t.label}`. Check the log for details."
            job.reason = plain_install_reason(e)
            self.log(f"Download failed: {e.__class__.__name__}: {e}")

    # ---- install ----
    def start_install(self, source: Optional[Source] = None) -> InstallJob:
        if self.job and self.job.state == "running":
            raise VoiceEngineError(409, f"{self.voice_name} is already installing.")
        self._not_while_testing()
        fit = self.fit_check()
        if fit.verdict == "refuse":
            raise VoiceEngineError(400, " ".join(fit.reasons))
        build = self.builds[fit.build]
        job = InstallJob(total=sum(f.size for f in build.files) + self.model.size + self._companion_size())
        self.job = job
        self.state, self.detail = "installing", ""
        job.task = asyncio.ensure_future(self._install(job, build, source or InternetSource()))
        return job

    async def _install(self, job: InstallJob, build: Build, source: Source) -> None:
        base = {"engine": 0, "model": 0}

        def on_bytes(n: int) -> None:
            job.meter.note(n)
            job.done = max(0, job.done + n)

        try:
            self.log(f"Install started (build {build.key}, engine {ENGINE_VERSION})")
            self.let_go_at = time.time()
            await self._stop_quietly()
            if self._recorded() is not None:                       # the old engine would not exit: nothing under it is touched
                raise LocalModelError(409, STILL_RUNNING)
            job.step, job.fetching = "engine", True
            archives = []
            for spec in build.files:
                archives.append(await self.store.get(spec, source, on_bytes))
            job.fetching = False
            target = self.engine_dir
            async with self._lock, self.engine_files_free() as free:
                if not free:
                    raise LocalModelError(409, STILL_RUNNING)
                if target.exists():
                    await self._clear_engine_folder(target)
                for a in archives:
                    await asyncio.to_thread(unpack_archive, a, target)
                exe = self.find_exe()
                if not exe:
                    raise LocalModelError(502, "Download failed · Press **Try again**.")
                if os.name != "nt":
                    os.chmod(exe, 0o755)           # the Linux tarballs have no executable permission set (measured)
            job.step, job.fetching = "model", True
            kept = await self.store.get(self.model, source, on_bytes)
            how = await asyncio.to_thread(link_or_copy, kept, self.models_dir / self.model.name)
            self.log(f"Voice model in place ({how})")
            comp = self.vmodel.companion
            if comp is not None:                       # (it comes with the voice, in the same step: the screen counts it as part of the voice model)
                kept_asr = await self.store.get(comp, source, on_bytes)
                how = await asyncio.to_thread(link_or_copy, kept_asr, self.models_dir / comp.name)
                self.log(f"Model that works out a clip's words in place ({how})")
            for lic in self.vmodel.licence_files:          # the license text and notice go beside the model file
                kept_lic = await self.store.get(lic, source, on_bytes)
                await asyncio.to_thread(link_or_copy, kept_lic, self.models_dir / lic.name)
            job.fetching = False
            if self.vmodel.notice:                         # a notice the licence asks to keep with the files, for a publisher that has no file of its own (Fish Audio)
                await asyncio.to_thread((self.models_dir / self.vmodel.notice[0]).write_text, self.vmodel.notice[1], "utf-8")
            self._write_state(installed=True, build=build.key, engine=ENGINE_VERSION, installed_at=int(time.time()), first_run_done=False, active=self.model_key)
            self.clips_dir.mkdir(parents=True, exist_ok=True)
            job.step = "warmup"
            await self.start()
            if self.state in ("ready", "too_slow"):
                job.state = "done"
            else:
                job.state, job.error = "error", self.detail or f"Voice didn't start · `{self.voice_name}` didn't start after installing."
        except asyncio.CancelledError:
            job.state = "cancelled"
            self.state = "stopped" if self.installed() else "not_installed"
            self.log("Install cancelled (you pressed Cancel; downloads so far are kept, so it carries on from there)" if getattr(job, "cancel_asked", False) else
                     "Install stopped (MultiProxy was closing or restarting; downloads so far are kept, so it carries on from there)")
            raise
        except LocalModelError as e:
            job.state, job.error = "error", (e.message if hasattr(e, "message") else str(e)).replace("Hit Download", "Hit Install")
            if "safety check" in job.error:
                job.bad_file = damaged_file(job.error)
            self.state = "stopped" if self.installed() else "not_installed"
            self.log(f"Install failed: {job.error}")
        except Exception as e:
            if isinstance(e, PermissionError) or getattr(e, "winerror", None) in (5, 32):
                job.state, job.error = "error", STILL_RUNNING
            else:
                job.state, job.error = "error", f"Install failed · Something went wrong installing `{self.voice_name}`. Check its log for details."
            job.reason = plain_install_reason(e)
            self.state = "stopped" if self.installed() else "not_installed"
            self.log(f"Install failed: {e.__class__.__name__}: {e}")

    async def _clear_engine_folder(self, target: Path) -> None:
        """Remove the old engine before the new one is unpacked (everything this program started from it was stopped first: engine_files_free). A file still held after a
        few tries ends the install with one plain sentence instead of dying half-way through unpacking."""
        _, left = await asyncio.to_thread(program_uninstall.remove_tree, target, 8, 0.5)
        if left:
            self.log(f"{len(left)} old engine file(s) are still in use. {STILL_RUNNING}")
            raise LocalModelError(409, STILL_RUNNING)

    def cancel_install(self) -> bool:
        if self.job and self.job.state == "running" and self.job.task:
            job = self.job
            job.cancel_asked = True
            job.task.cancel()
            # (a task cancelled before it ever ran never reaches its own "cancelled" line: say it here, or the job would stay "running" and block every later action)
            job.task.add_done_callback(lambda _t: setattr(job, "state", "cancelled") if job.state == "running" else None)
            return True
        return False

    def _companion_size(self) -> int:
        return sum(f.size for f in self.vmodel.extra_files())          # the companion model and the license files: everything installed with the voice besides its model

    # ---- run ----
    def _default_launcher(self, exe: Path, config: Path, trace: Path) -> list:
        return [str(exe), "--config", str(config), "--log", "--log-file", str(trace)]

    def _write_server_config(self, port: int, backend: str, device: int = 0) -> Path:
        vm = self.vmodel
        self.streaming_entry = bool(vm.key in STREAMING_VOICES and self.inworld_door)          # ONE entry, never two: a second loaded copy cost about 3 GB more (measured 2026-11-23), and a streaming entry answers a plain call too
        entry = {"id": vm.engine_id, "family": vm.family, "path": str(self.model_path).replace("\\", "/"), "task": vm.task,
                 "mode": "streaming" if self.streaming_entry else "offline"}
        for opt_key, opt in vm.options:
            entry[opt_key] = dict(opt)
        cfg = {"host": "127.0.0.1", "port": port, "backend": backend, "device": device, "threads": 1, "lazy_load": False, "models": [entry]}
        p = self.folder / "server.json"
        with open(p, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=1)
        return p

    def _gpu_used_mb(self) -> Optional[int]:
        row = _nvidia_query("memory.used")
        try:
            return int(float(row[0])) if row else None
        except ValueError:
            return None

    async def _http(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=None, sock_connect=3))
        return self._session

    async def _start(self, _previous: bool = False) -> None:
        async with self._lock:
            if self.second.active():
                return
            if not _previous and self.second.wants():               # the second Breeze engine, only when chosen: it must pass every check before it is called ready
                self.state, self.detail = "starting", "Loading the voice…"
                if await self.second.start():
                    await self._stop_quietly(keep_state=True, second=False)       # (never both engines loaded together)
                    self.state, self.detail = "ready", ""
                    return
                self.log(self.second.detail or "The second Breeze engine didn't start.")
                self.state, self.detail = ("ready", "") if self.proc and self.proc.poll() is None else ("stopped", "")      # the previous engine, if it was running, keeps going
            if self.state in ("ready", "too_slow") and self.proc and self.proc.poll() is None:
                return
            if not self.installed():
                raise VoiceEngineError(409, f"Voice not installed · `{self.voice_name}` isn't installed yet.")
            await self._stop_quietly(keep_state=True)
            problem = self.profile_problem(self.profile) if self.profile is not None else ""
            if self.profile is not None and not problem:
                try:          # read again at every start: the engine (and its descriptions) may have been installed or updated since
                    voice_profile.describe(self.engine_dir, self.profile.get("family"))
                    self._put_profile(self.profile)
                except voice_profile.ProfileError as e:
                    problem = e.message
            if problem:
                self.state, self.detail = "error", problem
                self.log(problem)
                return
            st = self._read_state()
            build = self.builds.get(st.get("build")) or next(iter(self.builds.values()))
            if voice_not_on(st.get("build"), self.model_key, st.get("engine") or ""):          # the engine that is installed can't load this voice: it is not started (it would crash), and the usual backup speaks
                self.state, self.detail = "error", NOT_ON_BUILD.format(name=self.voice_name)
                self.log(self.detail)
                return
            exe = self.find_exe()
            self.port = _free_port(*self._port_range)
            plan, device = gpu_choice.Plan(), 0
            if self._choice():
                try:
                    plan, device = await asyncio.to_thread(voice_plan, self._choice(), self._cards_fn(), build.backend, exe, self._devices_fn, self.voice_name)
                except Exception:
                    plan, device = gpu_choice.Plan(), 0
            self.gpu_note, self.gpu_card = plan.note, (plan.card.name if plan.card else None)
            if plan.note:
                self.log(plan.note)
            cfg = self._write_server_config(self.port, build.backend, device)
            trace = self.folder / "engine-trace.log"
            first = not st.get("first_run_done")
            self.state, self.detail = "starting", "Loading the voice…"
            self.speed_check = None
            self._vram_baseline = self._gpu_used_mb()
            self.log(f"Starting the engine on port {self.port} ({build.backend})")
            try:
                env = gpu_choice.merge_env(None, plan)
                self._asr_launch = (device, env)         # the transcription program is started on the same card, the same way
                extra = {"env": env} if env is not None else {}
                if os.name != "nt":
                    extra["start_new_session"] = True         # its own group: stopping it must never signal this program's group
                self.proc = hidden_process.popen(self._launcher(exe, cfg, trace), cwd=str(exe.parent), stdin=subprocess.DEVNULL,
                                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **extra)
            except OSError as e:
                self._died(None, f"Voice couldn't start · Couldn't start `{self.voice_name}` ({e}).")
                return
            self._pump = threading.Thread(target=pump_engine_output, args=(self.proc.stdout, self.folder / "engine-stdout.log", lambda t: self.output.add("engine", self.redact(t))), daemon=True)
            self._pump.start()
            self._record_pid(self.proc.pid, Path(self._launcher(exe, cfg, trace)[0]).name)
            hidden_process.tie_to_this_process(self.proc)          # (on a Courier: the engine ends when the Courier does, even if it is killed: no copy is left running behind it)
            self._own_pid = self.proc.pid
            self.started_at = time.time()
            self._voices_seen = set()
            ok = await self._wait_healthy()
            if not ok:
                return
            if self.profile is not None:          # nothing is known about it, so there is no warm-up line to expect: its test line was made when it was added
                self.state, self.detail, self._own_skip_next = "ready", "", True
                self.log(f"Ready after {time.time() - self.started_at:.1f} s")
                return
            self.state = "getting_ready"
            self.detail = "Getting ready for the first time…" if first else "Warming up…"
            try:
                res = await self._speak("Ready.", make_silence_wav(self._warmup_clip_seconds()), timeout=WARMUP_FIRST_RUN_SECONDS if first else WARMUP_SECONDS, reference_text=WARMUP_WORDS)
            except VoiceEngineError as e:
                if self.proc.poll() is not None:
                    self._died(self.proc.returncode)
                else:
                    self.state, self.detail = "error", f"Voice test failed · `{self.voice_name}` started, but its test line failed" + (f" ({e.message.split(' · ', 1)[0]}): {e.message.split(' · ', 1)[1]}" if " · " in e.message else f": {e.message}")
                    self.log(self.detail)
                return
            self._write_state(first_run_done=True)
            self.state, self.detail = "ready", ""
            self._own_skip_next = True
            if build.needs_speed_check:
                await self._speed_check()
            self.log(f"Ready after {time.time() - self.started_at:.1f} s")
            if self.state == "ready":
                self._begin_rewarm()

    def _warmup_clip_seconds(self) -> float:
        """The warm-up's stand-in voice sample. The two voices that always copy a sample (Qwen3-TTS, Chatterbox) get a longer one than Higgs's 1 s: a few seconds is what they are
        built for (not yet tried on the real engine: see the handoff)."""
        return 3.0 if self.vmodel.needs_clip else 1.0

    async def _wait_healthy(self) -> bool:
        session = await self._http()
        vm = self.catalog[self.model_key]
        t = vm.take(self.take_key)
        deadline = time.time() + (LOAD_TIMEOUT_CONVERT_SECONDS if self.profile is not None or self.own is not None or (t is not None and t.converts) else LOAD_TIMEOUT_SECONDS)
        while time.time() < deadline:
            if self.proc.poll() is not None:
                self._died(self.proc.returncode)
                return False
            try:
                async with session.get(f"http://127.0.0.1:{self.port}/health", timeout=aiohttp.ClientTimeout(total=3)) as r:
                    if r.status == 200:
                        return True
            except (aiohttp.ClientError, asyncio.TimeoutError):
                pass
            await asyncio.sleep(0.25)
        self.state, self.detail = "error", "Voice timed out loading · Took too long to load. Close other programs and try again."
        self.log(self.detail)
        kill_tree_sync(self.proc.pid)
        return False

    def _died(self, exit_code: Optional[int], because: str = "") -> None:
        alive = time.time() - self.started_at if self.started_at else 0.0
        tail = ""
        try:
            tail = self.log_tail(30)
        except Exception:
            pass
        self.state = "died"
        self.last_exit = exit_code          # (for the Courier log: courier_events.py)
        pump = getattr(self, "_pump", None)
        if pump is not None:
            pump.join(1.5)                      # (the last lines the engine printed are the cause)
        printed = None
        try:
            with open(self.folder / "engine-stdout.log", "r", encoding="utf-8", errors="replace") as f:
                printed = f.read()[-20000:]
        except OSError:
            pass
        self.detail = explain_death(tail, exit_code, alive, self.voice_name, printed, str(self.engine_dir)) if not because else because
        last = last_output_lines(self.redact(printed or ""))
        self.log(f"Engine stopped (exit code {exit_code}, {alive:.1f} s after start): {self.detail}" + (f" Its last output: {last}" if last else ""))

    async def _speed_check(self) -> None:
        """Vulkan only: one timed real line. Too slow for live talk -> say so and stop pretending it's usable."""
        try:
            res = await self._speak("The road north is dangerous, so stay close.", make_silence_wav(self._warmup_clip_seconds()), timeout=30, reference_text=WARMUP_WORDS)
        except VoiceEngineError:
            return
        rtf = res.rtf if res.rtf is not None else ((res.wall_ms / res.audio_ms) if res.wall_ms and res.audio_ms else None)
        ok = rtf is None or rtf <= SPEED_LIMIT_RTF
        self.speed_check = {"rtf": rtf, "limit": SPEED_LIMIT_RTF, "ok": ok}
        self.log(f"Speed check: {rtf if rtf is None else round(rtf, 2)} (limit {SPEED_LIMIT_RTF})")
        if not ok:
            self.state = "too_slow"
            self.detail = f"Too slow for live talk · This graphics card can't keep up with live conversation. Try another device, or uninstall `{self.voice_name}`."

    def spoken_parts(self, text: str) -> tuple:
        """`spoken_parts` for the voice this device runs now, with the player's own mood words."""
        return spoken_parts(self.vmodel, text, self.line_moods())

    async def synthesize(self, text: str, ref_wav: Optional[bytes] = None, *, temperature: Optional[float] = None, seed: Optional[int] = None,
                         top_p: Optional[float] = None, busy_timeout_ms: Optional[int] = None, timeout: float = 60, voice: Optional[str] = None,
                         guidance_scale: Optional[int] = None, exact: Optional[dict] = None, test: bool = False, _direct: bool = False) -> SpeechResult:
        """One line through the engine. Raises VoiceEngineError (503) at once when the engine isn't ready, EngineBusy when the engine
        itself says the line waited too long."""
        if not _direct and self.second.active():
            return await self.second.synthesize(text, ref_wav, temperature=temperature, seed=seed, top_p=top_p, busy_timeout_ms=busy_timeout_ms, timeout=timeout, voice=voice,
                                                guidance_scale=guidance_scale, **({"exact": exact} if exact is not None else {}))
        real = self._real_line_in(busy_timeout_ms)
        try:
            with self.volume_scope(voice):
                return await self._synthesize(text, ref_wav, temperature=temperature, seed=seed, top_p=top_p, busy_timeout_ms=busy_timeout_ms, timeout=timeout, voice=voice,
                                              guidance_scale=guidance_scale, exact=exact, test=test)
        finally:
            self._real_line_out(real)

    async def _synthesize(self, text: str, ref_wav: Optional[bytes], *, temperature, seed, top_p, busy_timeout_ms, timeout, voice, guidance_scale, exact, test) -> SpeechResult:
        await self._wait_while_freed(busy_timeout_ms)
        if self.testing() and not TRIAL_LINE.get():
            raise VoiceEngineError(503, "Voice not running · The voice isn't running right now.")
        if self.state != "ready" or not self.proc or self.proc.poll() is not None:
            if self.proc and self.proc.poll() is not None and self.state in ("ready", "getting_ready", "starting"):
                self._died(self.proc.returncode)
            raise VoiceEngineError(503, "Voice not running · The voice isn't running right now.")
        sent = ref_wav
        watch = self._watch(voice, text, test, busy_timeout_ms)
        try:
            for attempt in (0, 1):
                ref_wav = self.clips.resolve(voice, sent)          # the player's own clip for that voice, else the first one SkyrimNet sent (voice_clips.py)
                words = await self._line_words(voice, ref_wav)
                try:
                    res = await self._speak(text, ref_wav, temperature=temperature, seed=seed, top_p=top_p, busy_timeout_ms=busy_timeout_ms, timeout=timeout,
                                            reference_text=words, guidance_scale=guidance_scale, exact=exact, quiet=test)
                    if not test:                      # (a Quick Test line is never one of the player's own game times)
                        self.note_own_time(res.wall_ms, res.audio_ms)
                    self._line_worked(watch)
                    return res
                except VoiceEngineError as e:
                    if attempt or not self._retry_after_bad_clip(e, voice):
                        raise
        except VoiceEngineError as e:
            self._line_failed(watch, e, voice, busy_timeout_ms)
            raise
        except BaseException:
            if watch:
                watch.end("stopped before it finished (the line was given up on)")
            raise

    async def speak_sample(self, text: str, ref_wav: bytes, reference_text: str, strength: int, *, seed: Optional[int] = None, timeout: float = 90) -> SpeechResult:
        """One sample line for the Hear emotions page: made with the clip and the words it says handed in (not looked up by voice name), at exactly `strength` (1 sends nothing
        extra, whatever number is chosen for real lines). Raises VoiceEngineError when the engine isn't ready."""
        if self.state != "ready" or not self.proc or self.proc.poll() is not None:
            raise VoiceEngineError(503, "Voice not running · The voice isn't running right now.")
        return await self._speak(text, ref_wav, seed=seed, timeout=timeout, reference_text=reference_text, guidance_scale=clean_strength(strength))

    # ---- the words of a clip, worked out by the voice itself (Qwen3-ASR) ----
    def can_transcribe(self) -> bool:
        """True when the chosen voice needs a clip's words and the model that works them out is installed here."""
        vm = self.vmodel
        return bool(vm.needs_words and vm.companion is not None and (self.models_dir / vm.companion.name).is_file() and self.find_exe() is not None)

    def clips_rows(self) -> list:
        """The clips list for the screen: each row also says whether this device can work out a clip's words by itself."""
        can = self.can_transcribe()
        return [{**r, "canTranscribe": can} for r in self.clips.listing()]

    async def _line_words(self, voice: Optional[str], ref_wav: Optional[bytes]) -> str:
        """The words spoken in the clip a line is made with: the typed or already-worked-out ones, else (Qwen3-TTS only) worked out now, once, and kept beside the clip.
        "" when there are none and none can be had: the line is then refused with the plain sentence, as before this existed."""
        WORDS_NOTE.set("")
        words = self.clips.words_for(voice)
        vm = self.vmodel
        if words or ref_wav is None or not vm.needs_words or vm.companion is None:
            if words and vm.needs_words:
                WORDS_NOTE.set("remembered")
            return words
        from voice_clips import voice_key
        key = voice_key(voice or "")
        if not key or not self.can_transcribe() or self.clips.words_failed(key, ref_wav):      # (no model here: nothing to try, and nothing to remember as a failure)
            return ""
        t_lock = time.time()
        async with self._asr_lock:
            swaps = self.swaps
            words = self.clips.words_for(voice)               # (another line of the same new voice may just have finished it)
            if words:
                WORDS_NOTE.set(f"remembered (waited {time.time() - t_lock:.1f} s for another line working them out)" if time.time() - t_lock >= 0.1 else "remembered")
                return words
            t0 = time.time()
            try:
                text = await self.transcribe(ref_wav)
            except VoiceEngineError as e:
                if self.swapping or self.swaps != swaps:          # (stopped to replace the engine: not the clip's fault, so it is tried again)
                    return ""
                self.clips.note_words_failed(key, ref_wav)
                self.log(f"Couldn't work out the words of the clip for {key} ({e.message}); the words have to be typed.")
                return ""
            self.clips.save_auto_words(key, ref_wav, text)
            self.log(f"Worked out the words of the clip for {key} in {time.time() - t0:.1f} s ({len(text)} letters, language found by the model)")
            WORDS_NOTE.set(f"worked out in {time.time() - t0:.1f} s")
            return text

    async def transcribe(self, wav: bytes, any_voice: bool = False) -> str:
        """The words spoken in a clip, worked out by the Qwen3-ASR model that came with the Qwen3-TTS voice. Runs the engine's own program a second time with only that
        model, on this voice's card (the processor if the card has no room), and stops it again straight after, so the voice keeps its graphics memory. The model finds
        the language itself. Raises VoiceEngineError (a plain sentence for the log) when it can't; returns the cleaned words otherwise."""
        from voice_clips import ClipFormatError, asr_clip
        comp = ASR_FILE if any_voice else self.vmodel.companion          # (any_voice: checking a made clip, whatever voice made it)
        path = self.models_dir / comp.name if comp is not None else None
        exe = self.find_exe()
        if path is None or not path.is_file() or exe is None:
            raise VoiceEngineError(409, "Speech to text missing · The speech to text tool isn't installed.")
        try:
            body = await asyncio.to_thread(asr_clip, wav)
        except ClipFormatError:
            raise VoiceEngineError(400, "Couldn't read clip · MultiProxy couldn't read that voice clip.")
        build = self.builds.get(self._read_state().get("build")) or next(iter(self.builds.values()))
        device, env = self._asr_launch
        last: Optional[VoiceEngineError] = None
        for backend, dev in ((build.backend, device), ("cpu", 0)) if build.backend != "cpu" else (("cpu", 0),):
            try:
                return await self._transcribe_with(exe, path, body, backend, dev, env)
            except VoiceEngineError as e:
                last = e
                self.log(f"Transcription on {backend} failed: {e.message}")
        raise last or VoiceEngineError(502, "Couldn't hear clear words · Couldn't make out the words in that clip.")

    async def _transcribe_with(self, exe: Path, model_path: Path, wav16: bytes, backend: str, device: int, env) -> str:
        port = _free_port(*self._port_range)
        cfg_path = self.folder / "asr-server.json"
        cfg = {"host": "127.0.0.1", "port": port, "backend": backend, "device": device, "threads": 4 if backend == "cpu" else 1, "lazy_load": False,
               "models": [{"id": ASR_ID, "family": "qwen3_asr", "path": str(model_path).replace("\\", "/"), "task": "asr", "mode": "offline"}]}
        self.folder.mkdir(parents=True, exist_ok=True)
        with open(cfg_path, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=1)
        out = open(self.folder / "engine-asr-stdout.log", "wb")
        proc = None
        try:
            try:
                extra = {"env": env} if env is not None else {}
                if os.name != "nt":
                    extra["start_new_session"] = True         # its own group: stopping it must never signal this program's group
                if self.swapping:
                    raise VoiceEngineError(503, "Voice not running · The voice isn't running right now.")
                proc = hidden_process.popen(self._launcher(exe, cfg_path, self.folder / "engine-asr-trace.log"), cwd=str(exe.parent), stdin=subprocess.DEVNULL,
                                            stdout=out, stderr=subprocess.STDOUT, **extra)
            except OSError as e:
                raise VoiceEngineError(502, f"Speech to text failed · Couldn't start speech to text ({e.__class__.__name__}).")
            hidden_process.tie_to_this_process(proc)
            self.note_helper(proc.pid, Path(self._launcher(exe, cfg_path, cfg_path)[0]).name, "words")
            self.log(f"Working out the words of a new voice's clip: the speech-to-text helper started on {backend} (process ID {proc.pid})")
            session = await self._http()
            deadline = time.time() + ASR_LOAD_SECONDS
            while True:
                if proc.poll() is not None:
                    raise VoiceEngineError(502, "Speech to text crashed · Speech to text crashed while starting.")
                try:
                    async with session.get(f"http://127.0.0.1:{port}/health", timeout=aiohttp.ClientTimeout(total=3)) as r:
                        if r.status == 200:
                            break
                except (aiohttp.ClientError, asyncio.TimeoutError):
                    pass
                if time.time() > deadline:
                    raise VoiceEngineError(504, "Speech to text timed out · Speech to text took too long to load.")
                await asyncio.sleep(0.2)
            form = aiohttp.FormData()
            form.add_field("file", wav16, filename="clip.wav", content_type="audio/wav")
            form.add_field("model", ASR_ID)
            try:
                async with session.post(f"http://127.0.0.1:{port}/v1/audio/transcriptions", data=form, timeout=aiohttp.ClientTimeout(total=ASR_RUN_SECONDS)) as r:
                    txt = await r.text()
                    if r.status != 200:
                        raise VoiceEngineError(502, f"Clip rejected · Speech to text rejected the clip (`{r.status}`): {self.redact(txt[:200])}")
            except asyncio.TimeoutError:
                raise VoiceEngineError(504, "Reading words timed out · Reading the words from the clip took too long.")
            except aiohttp.ClientError as e:
                raise VoiceEngineError(503, f"Can't reach speech to text · Couldn't reach the speech to text tool ({e.__class__.__name__}).")
            try:
                raw = json.loads(txt).get("text", "")
            except (ValueError, AttributeError):
                raw = txt
            words = clean_transcript(raw if isinstance(raw, str) else "")
            if not words:
                raise VoiceEngineError(502, "No words found · No speech was detected in that clip.")
            return words
        finally:
            if proc is not None and proc.poll() is None:
                kill_tree_sync(proc.pid)                       # only the program started just now, by its own id
            if proc is not None:
                self.forget_ended_helper(proc)
            try:
                out.close()
            except OSError:
                pass

    def _retry_after_bad_clip(self, e: VoiceEngineError, voice: Optional[str]) -> bool:
        """The engine said it couldn't read the WAV it was sent. True (and said in the log) when this voice has a clip here that is now worked out afresh, so the line is
        tried once more; False when there is nothing to clean (the line then fails with the engine's own words)."""
        if "failed to read wav" not in str(e.message).lower() or not self.clips.reclean(voice):
            return False
        self.log(f"The voice program couldn't read the clip for voice {voice_key_of(voice)}. The clip was worked out again as a plain WAV and the line is being tried once more.")
        return True

    def _refusal(self, status: int, txt: str, line_text: str = "") -> VoiceEngineError:
        """The engine said no to a line: one plain sentence that says why (its status, its own words cut short, and whether it was busy, out of memory, not loaded or
        refused the clip). It is the error the line ends with, so it is what the log and SkyrimNet both get. A busy answer is an EngineRefusedBusy: the line is tried again."""
        if "reference text" in txt.lower():
            self.log(f"The engine refused a line ({status}): needs the words spoken in the voice clip.")
            return NeedsWords()
        kind, sentence = explain_refusal(status, self.redact(txt[:400]), line_text)
        if kind == "busy":
            return EngineRefusedBusy(sentence)
        e = VoiceEngineError(502, sentence)
        e.kind = kind
        return e

    def _speech_body(self, text: str, ref_wav: Optional[bytes], temperature, seed, top_p, busy_timeout_ms, reference_text: str = "", guidance_scale=None, stream: bool = False,
                     exact: Optional[dict] = None) -> dict:
        if ref_wav is not None and len(ref_wav) > REFERENCE_MAX_BYTES:
            raise VoiceEngineError(400, "Clip too large · That voice clip is too big for the voice engine.")
        vm = self.vmodel
        if not vm.clones:
            ref_wav = None
        if not vm.sends_words:
            reference_text = ""
        if ref_wav is None and vm.needs_clip:
            raise VoiceEngineError(400, f"Voice clip required · `{vm.name}` needs a voice clip for every voice.")
        if ref_wav is not None and vm.needs_words and not reference_text.strip():
            raise NeedsWords()
        if exact is not None:                                       # Quick Test's "Speak changes": the player's own words (and direction), as written
            text, direction = str(exact.get("words") or ""), str(exact.get("how") or "").strip() if vm.directions else ""
        else:
            text, direction = spoken_parts(vm, text, self.line_moods())
        body: dict[str, Any] = {"model": vm.engine_id, "input": text}
        if direction:
            body["instruct"] = direction                       # Breeze: the tags turned into a spoken direction (engine v0.9.5 or newer; v0.9.0 ignored it)
            strength = self.emotion_strength if guidance_scale is None else clean_strength(guidance_scale)       # (a number sent with the line, from the main device, wins over this device's own)
            if strength > EMOTION_STRENGTH_MIN:
                body["guidance_scale"] = float(strength)       # only a line with a direction, and only above 1: every other line is sent as before (and costs no more)
        if ref_wav is not None:
            v = self.line_volume()
            if v.get("on"):
                ref_wav = voice_volume.evened(ref_wav, v.get("step"))          # a copy at the chosen level; the stored sample, its hash and its words are not touched
            body["voice_ref"] = {"type": "base64", "data": base64.b64encode(ref_wav).decode("ascii")}
        if ref_wav is not None and reference_text.strip():
            body["reference_text"] = reference_text.strip()
        if temperature is not None:
            body["temperature"] = temperature
        if top_p is not None:
            body["top_p"] = top_p
        if seed is not None:
            body["seed"] = seed
        if busy_timeout_ms is not None:
            body["busy_timeout_ms"] = max(1, int(busy_timeout_ms))
        for k, v in vm.extra_body:
            body.setdefault(k, v)
        if stream:
            body.update({"response_format": "pcm", "stream": True, "stream_format": "sse"})          # the engine's own streamed answer: SSE events with base64 24 kHz mono 16-bit PCM
        return body

    @asynccontextmanager
    async def open_speech(self, text: str, ref_wav: Optional[bytes] = None, *, temperature: Optional[float] = None, seed: Optional[int] = None,
                          top_p: Optional[float] = None, busy_timeout_ms: Optional[int] = None, timeout: float = 60, voice: Optional[str] = None,
                          guidance_scale: Optional[int] = None, stream: bool = False, exact: Optional[dict] = None, _direct: bool = False):
        """Post one line to the engine and hand back its (successful) answer to be read in pieces: `async with engine.open_speech(...) as r:`.
        Every way the engine can refuse is turned into our plain errors here (busy, ran out of room, not ready...), before any audio is read."""
        if not _direct and self.second.active():
            async with self.second.open_speech(text, ref_wav, temperature=temperature, seed=seed, top_p=top_p, busy_timeout_ms=busy_timeout_ms, timeout=timeout, voice=voice,
                                               guidance_scale=guidance_scale, **({"exact": exact} if exact is not None else {})) as r:
                yield r
            return
        real = self._real_line_in(busy_timeout_ms)
        try:
            with self.volume_scope(voice):
                async with self._open_speech(text, ref_wav, temperature=temperature, seed=seed, top_p=top_p, busy_timeout_ms=busy_timeout_ms, timeout=timeout, voice=voice,
                                             guidance_scale=guidance_scale, stream=stream, exact=exact) as r:
                    yield r
        finally:
            self._real_line_out(real)

    @asynccontextmanager
    async def _open_speech(self, text: str, ref_wav: Optional[bytes], *, temperature, seed, top_p, busy_timeout_ms, timeout, voice, guidance_scale, stream, exact):
        await self._wait_while_freed(busy_timeout_ms)
        if self.testing():
            raise VoiceEngineError(503, "Voice not running · The voice isn't running right now.")
        if self.state != "ready" or not self.proc or self.proc.poll() is not None:
            if self.proc and self.proc.poll() is not None and self.state in ("ready", "getting_ready", "starting"):
                self._died(self.proc.returncode)
            raise VoiceEngineError(503, "Voice not running · The voice isn't running right now.")
        sent = ref_wav
        session = await self._http()
        yielded = False
        watch = self._watch(voice, text, False, busy_timeout_ms)
        me = asyncio.current_task()
        try:
            for attempt in (0, 1):
                ref_wav = self.clips.resolve(voice, sent)
                body = self._speech_body(text, ref_wav, temperature, seed, top_p, busy_timeout_ms, await self._line_words(voice, ref_wav), guidance_scale, stream, exact=exact)
                try:
                    self._in_engine[me] = time.time()
                    async with session.post(f"http://127.0.0.1:{self.port}/v1/audio/speech", json=body, timeout=aiohttp.ClientTimeout(total=timeout)) as r:
                        if r.status == 503:
                            try:
                                err = await r.json(content_type=None)
                            except Exception:
                                err = {}
                            if (err.get("error") or {}).get("type") == "server_busy":
                                raise EngineBusy()
                            raise VoiceEngineError(503, "Voice not ready · The voice isn't ready right now.")
                        if r.status != 200:
                            txt = (await r.text())[:400]
                            if "max_tokens" in txt and "before EOC" in txt:          # the engine's own words for "ran out of room before the end of the line"
                                raise EngineTokenLimit()
                            raise self._refusal(r.status, txt, text)
                        yielded = True
                        if watch:
                            watch.first_sound()                     # (the engine has accepted the line and its sound starts arriving)
                        yield r
                        self._line_worked(watch)
                        return
                except asyncio.TimeoutError:
                    raise LineTimedOut()
                except aiohttp.ClientError as e:
                    self._check_alive()
                    raise VoiceEngineError(503, f"Can't reach voice · Couldn't reach the voice ({e.__class__.__name__}).")
                except VoiceEngineError as e:
                    if yielded or attempt or not self._retry_after_bad_clip(e, voice):
                        raise
                finally:
                    self._in_engine.pop(me, None)
        except VoiceEngineError as e:
            self._line_failed(watch, e, voice, busy_timeout_ms)
            raise
        except BaseException:
            if watch:
                watch.end("stopped before it finished (the line was given up on)")
            raise

    # ---- each line in the log, and a stuck line freed (2026-12-03) ----
    def _watch(self, voice: Optional[str], text: str, test: bool, busy_timeout_ms: Optional[int]) -> Optional[_LineWatch]:
        """The log record of one line. None for a voice being prepared (a one-word line that only goes in when the engine is free: busy_timeout_ms 1), which would only fill the log."""
        if busy_timeout_ms is not None and int(busy_timeout_ms) <= 1:
            return None
        try:
            return _LineWatch(self, voice, text, test)
        except RuntimeError:                       # (no running loop: never in real use)
            return None

    def _check_alive(self) -> None:
        """The engine stopped answering: if its program has exited, say so (exit code and its last output) now, not at the next status report."""
        if self.proc is not None and self.proc.poll() is not None and self.state in ("ready", "getting_ready", "starting"):
            self._died(self.proc.returncode)

    def _line_worked(self, watch: Optional[_LineWatch]) -> None:
        if watch:
            watch.end()
        self._busy_alone_since = None
        self._restarted_since_ok = False

    def _line_failed(self, watch: Optional[_LineWatch], e: VoiceEngineError, voice: Optional[str], busy_timeout_ms: Optional[int]) -> None:
        """A line ended with an error: the log says it (with the engine's own words, which the error carries); a time-out frees the voice; a "busy" answer while none of our
        lines is in the engine, for more than a short while, frees it too."""
        if isinstance(e, (EngineBusy, EngineRefusedBusy)):
            if busy_timeout_ms is not None and int(busy_timeout_ms) <= 1:
                return                                                    # (a voice being prepared only goes in when the engine is free: no news)
            self._note_busy(watch, voice, e)
            return
        if watch:
            watch.end(e.message)
        if isinstance(e, LineTimedOut):
            self._start_freeing(f"a line for voice {voice_key_of(voice)} took too long and was let go")

    def _note_busy(self, watch: Optional[_LineWatch], voice: Optional[str], e: VoiceEngineError) -> None:
        now = time.time()
        ours = [t for t in self._in_engine.values()]
        if self._prep_req is not None and not self._prep_req.done():
            ours.append(getattr(self, "_prep_since", now))           # (a voice being made ready again is in it: not "nothing of ours", so never a reason to free the voice)
        last, count = self._busy_logged
        count += 1
        if watch:
            watch.drop()                                                  # (refusals are written below, a few at a time, not one line each)
        if now - last >= BUSY_LOG_SECONDS:
            held = f"still working on a line of ours it started {now - min(ours):.0f} s ago" if ours else "working on something none of MultiProxy's lines is waiting for"
            self.log(f"{count} line{'s' if count != 1 else ''} refused as busy (last: voice {voice_key_of(voice)}): the engine is {held}. {e.message}")
            self._busy_logged = (now, 0)
        else:
            self._busy_logged = (last, count)
        if ours:
            self._busy_alone_since = None
            return
        if self._busy_alone_since is None:
            self._busy_alone_since = now
        elif now - self._busy_alone_since >= STUCK_BUSY_SECONDS:
            self._start_freeing(f"the engine has said it is busy for {now - self._busy_alone_since:.0f} s while none of MultiProxy's lines is in it")

    def _start_freeing(self, why: str) -> None:
        """Free the voice in the background (lines that come meanwhile wait for it: _wait_while_freed)."""
        if self._freeing is not None and not self._freeing.done():
            return
        try:
            self._freeing = asyncio.ensure_future(self._free_stuck(why))
        except RuntimeError:
            pass

    async def _wait_while_freed(self, busy_timeout_ms: Optional[int]) -> None:
        """A line that comes while the voice is being freed waits for that (up to the time it may wait for its turn), and is only then refused as busy."""
        f = self._freeing
        if f is None or f.done() or asyncio.current_task() is f:
            return
        wait = 120.0 if busy_timeout_ms is None else max(0.0, min(120.0, int(busy_timeout_ms) / 1000.0))
        done, _ = await asyncio.wait({f}, timeout=wait)
        if not done:
            raise EngineBusy(BEING_FREED)

    async def free_stuck(self, why: str = "") -> dict:
        """Free the voice after a line that got stuck: the lines of ours still in the engine are let go, a short test line checks the engine takes work again, and if it
        doesn't the voice is restarted (once: not again until a line has worked). Returns {"done": "cancelled" | "restarted" | "failed" | "nothing", "detail"}. A second ask
        while it runs, or just after, gets the same answer (the main device asks after this device has already started it by itself)."""
        f = self._freeing
        if f is None or f.done():
            if self._freed and time.time() - self._freed[0] < STUCK_RESULT_SECONDS:
                return self._freed[1]
            self._start_freeing(why or "the main device says a line took too long")
            f = self._freeing
        if f is None:
            return {"done": "nothing", "detail": ""}
        return await asyncio.shield(f)

    def _cancel_old_lines(self) -> int:
        me, now, n = asyncio.current_task(), time.time(), 0
        for task, t0 in list(self._in_engine.items()):
            if task is not me and now - t0 >= STUCK_CANCEL_AGE and not task.done():
                task.cancel()
                n += 1
        return n

    async def _free_stuck(self, why: str) -> dict:
        self.log(f"Freeing the voice: {why}. {await asyncio.to_thread(gpu_memory_text)}")
        let_go = self._cancel_old_lines()
        if let_go:
            self.log(f"Let go of {let_go} line{'s' if let_go != 1 else ''} that had been in the engine for {STUCK_CANCEL_AGE} s or more")
        if self.second.active():
            out = {"done": "nothing", "detail": "The second Breeze engine makes the lines here; it was left as it is."}
        elif self.state != "ready" or not self.proc or self.proc.poll() is not None:
            self._check_alive()
            out = {"done": "nothing", "detail": f"Voice not running · `{self.voice_name}` isn't running right now."}
        else:
            try:
                await self._speak("Ready.", make_silence_wav(self._warmup_clip_seconds()), busy_timeout_ms=STUCK_PROBE_BUSY_MS, timeout=STUCK_PROBE_SECONDS,
                                  reference_text=WARMUP_WORDS, quiet=True)
                self.log("The voice took a test line after the stuck one was let go: it is free again")
                out = {"done": "cancelled", "detail": ""}
                self._busy_alone_since = None
            except VoiceEngineError as e:
                if self._restarted_since_ok:
                    self.log(f"The voice still won't take a line ({e.message}), even after it was restarted. It is not restarted again by itself: press Restart for it.")
                    out = {"done": "failed", "detail": e.message}
                else:
                    self.log(f"The voice still won't take a line after the stuck one was let go ({e.message}), so it is being restarted, once, by itself")
                    self._restarted_since_ok = True
                    try:
                        await self.restart()
                    except VoiceEngineError as e2:
                        self.log(f"The restart didn't work: {e2.message}")
                    if self.state == "ready":
                        self.log("Restarted by itself after a stuck line: the voice is ready again")
                        out = {"done": "restarted", "detail": ""}
                        self._busy_alone_since = None
                        if self.after_take_start is not None:
                            try:
                                self.after_take_start()          # (a restart forgets the voices it had ready: the main device prepares its saved clips again)
                            except Exception:
                                pass
                    else:
                        out = {"done": "failed", "detail": self.detail or f"Voice didn't restart · `{self.voice_name}` didn't start again."}
                        self.log(f"The voice couldn't be restarted: {out['detail']}")
        self._freed = (time.time(), out)
        return out

    def note_line_done(self, wall_ms: Optional[float], rtf: Optional[float]) -> None:
        self.last_line_ms, self.last_rtf = wall_ms, rtf
        self.lines_done += 1
        self.note_own_time(wall_ms, (wall_ms / rtf) if wall_ms and rtf else None)

    # ---- the player's own time for a short line, per way of running (Breeze): their own real lines, never anything sent anywhere ----
    def note_own_time(self, wall_ms: Optional[float], audio_ms: Optional[float]) -> None:
        """Keep how long one of THIS player's real lines took, for the way of running now (only a voice with ways to choose from). The first short line after a start is dropped (it carries
        the warm-up); only a short line counts (its speech is 1 to 4 seconds long, OWN_SHORT_LINE_MS), so the number the card shows is "a short line" and nothing else. Never raises."""
        try:
            vm = self.catalog[self.model_key]
            if not vm.takes or not wall_ms:
                return
            if not audio_ms or not (OWN_SHORT_LINE_MS[0] <= audio_ms <= OWN_SHORT_LINE_MS[1]):
                return
            if self._own_skip_next:
                self._own_skip_next = False
                return
            key = self.take_key or vm.default_take
            times = dict(self._read_state().get("own_times") or {})
            mine = list(times.get(f"{self.model_key}/{key}") or [])
            mine.append(round(float(wall_ms)))
            times[f"{self.model_key}/{key}"] = mine[-OWN_TIMES_KEPT:]
            self._write_state(own_times=times)
        except Exception:
            pass

    def own_seconds(self, take_key: str) -> Optional[float]:
        """The middle of this player's own short-line times for that way of running, in seconds (one decimal); None until a second real line has been spoken."""
        try:
            mine = sorted(float(x) for x in ((self._read_state().get("own_times") or {}).get(f"{self.model_key}/{take_key}") or []))
        except (TypeError, ValueError, AttributeError):
            return None
        return round(mine[len(mine) // 2] / 1000.0, 1) if mine else None

    async def _speak(self, text: str, ref_wav: Optional[bytes], *, temperature: Optional[float] = None, seed: Optional[int] = None,
                     top_p: Optional[float] = None, busy_timeout_ms: Optional[int] = None, timeout: float = 60, reference_text: str = "",
                     guidance_scale: Optional[int] = None, body_override: Optional[dict] = None, exact: Optional[dict] = None, quiet: bool = False, prep: bool = False) -> SpeechResult:
        body = body_override if body_override is not None else self._speech_body(text, ref_wav, temperature, seed, top_p, busy_timeout_ms, reference_text, guidance_scale, exact=exact)
        session = await self._http()
        t0 = time.time()
        me = asyncio.current_task()
        if not prep:                       # (a voice being made ready again is never one of "our lines in the engine": never let go as stuck, never a reason to free the voice)
            self._in_engine[me] = t0
        try:
            async with session.post(f"http://127.0.0.1:{self.port}/v1/audio/speech", json=body, timeout=aiohttp.ClientTimeout(total=timeout)) as r:
                if r.status == 503:
                    try:
                        err = await r.json(content_type=None)
                    except Exception:
                        err = {}
                    if (err.get("error") or {}).get("type") == "server_busy":
                        raise EngineBusy()
                    raise VoiceEngineError(503, "Voice not ready · The voice isn't ready right now.")
                if r.status != 200:
                    txt = (await r.text())[:400]
                    if "max_tokens" in txt and "before EOC" in txt:          # the engine's own words for "ran out of room before the end of the line"
                        raise EngineTokenLimit()
                    raise self._refusal(r.status, txt, text)
                if body.get("stream"):                     # (a voice design: the same sound, in pieces, so that hanging up ends it)
                    wav = await self._whole_wav(r, self.vmodel.stream_rate)
                else:
                    wav = await r.read()
                h = r.headers
        except asyncio.TimeoutError:
            raise LineTimedOut()
        except aiohttp.ClientError as e:
            self._check_alive()
            raise VoiceEngineError(503, f"Can't reach voice · Couldn't reach the voice ({e.__class__.__name__}).")
        finally:
            if self._in_engine.get(me) == t0:
                self._in_engine.pop(me, None)

        def num(k):
            try:
                return float(h.get(k)) if h.get(k) is not None else None
            except ValueError:
                return None
        res = SpeechResult(wav=wav, wall_ms=num("X-AudioCPP-Wall-Ms") or (time.time() - t0) * 1000, audio_ms=num("X-AudioCPP-Audio-Duration-Ms"), rtf=num("X-AudioCPP-RTF"))
        if not quiet:                      # (a Quick Test line changes none of the figures the card shows)
            self.last_line_ms = res.wall_ms
            self.last_rtf = res.rtf
            self.lines_done += 1
        return res

    @staticmethod
    async def _whole_wav(r, stream_rate: int = SRC_RATE) -> bytes:
        """A streamed answer put back together as one WAV (its pieces are at `stream_rate`)."""
        pcm, rate = bytearray(), stream_rate
        async for piece, rate in engine_pieces(r, stream_rate):
            pcm += piece
        if not pcm:
            raise VoiceEngineError(502, LINE_FAILED)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(bytes(pcm))
        return buf.getvalue()

    @property
    def design_can_stop(self) -> bool:
        """A design in the engine ends when we hang up: only a streamed request does, and only a streaming entry takes one (audio.cpp 0.9.7, measured 2026-12-07)."""
        return bool(self.streaming_entry)

    async def design_clip(self, description: str, sentence: str, seed: int, timeout: float = 90) -> bytes:
        """A short clip of a NEW voice made from a written description and a sample sentence, with no reference clip (unique NPC voices). Each voice model takes the words its
        own way (voice_design.py); the same seed and description give the same voice. Returns the WAV.
        Where the description travels inside the line, the clip is checked and made again with another seed; after voice_design.TRIES wrong ones it is given up.
        A line goes first: nothing starts while one is near, and where `design_can_stop` an arriving line ends the design, which is then made again from the start. Lines that
        keep coming for `timeout` seconds end it as busy."""
        way = design_way(self.vmodel)
        if not way:
            raise VoiceEngineError(400, CANT_DESIGN.format(name=getattr(self.vmodel, "label", "This voice")))
        if self.state != "ready" or not self.proc or self.proc.poll() is not None:
            raise VoiceEngineError(503, "Voice not running · The voice isn't running right now.")
        if way == "second" and not self.has_design_file():
            raise VoiceEngineError(409, DESIGN_FILE_MISSING.format(name=self.vmodel.label))
        line = remove_tags(sentence)
        end = time.monotonic() + timeout
        if way not in voice_design.IN_THE_LINE:
            return await self._design_once(way, description, line, int(seed), end, timeout)
        for attempt in range(voice_design.TRIES):
            wav = await self._design_once(way, description, line, (int(seed) + attempt * voice_design.SEED_STEP) % 2**31, end, timeout)
            wrong = await self._wrong_with_design(way, wav, description, line)
            if not wrong:
                return wav
            self.log(f"A new voice was made again: {wrong} (try {attempt + 1} of {voice_design.TRIES}).")
            end = max(end, time.monotonic() + timeout / 2)          # (a wrong clip is not time lost to lines)
        raise VoiceEngineError(502, voice_design.WRONG_CLIP)

    async def _design_once(self, way: str, description: str, line: str, seed: int, end: float, timeout: float) -> bytes:
        """One clip. Waits while a line is near; a design that can be stopped is let go for an arriving line and made again from the start."""
        body = {"model": DESIGN_ID if way == "second" else self.vmodel.engine_id, **voice_design.words_for(way, description, line), "seed": seed}
        stop = way == "second" or self.design_can_stop
        if stop and way != "second":
            body.update({"response_format": "pcm", "stream": True, "stream_format": "sse"})
        while True:
            while self._real_line_near():
                if time.monotonic() >= end:
                    raise EngineBusy()
                await asyncio.sleep(DESIGN_WAIT_STEP)
            if not stop:
                return (await self._speak(line, None, timeout=timeout, body_override=body)).wav
            if way == "second":
                req = asyncio.ensure_future(self._design_with_helper(body, timeout))
            else:
                req = asyncio.ensure_future(self._speak(line, None, timeout=timeout, body_override=body))
            self._design_reqs.add(req)
            try:
                await asyncio.wait({req})          # (not `await req`: whether WE were stopped and whether the request was let go must stay apart)
            finally:
                self._design_reqs.discard(req)
                req.cancel()                       # (nothing to do when it has finished)
            if not req.cancelled():
                got = req.result()
                return got if isinstance(got, bytes) else got.wav
            if time.monotonic() >= end:
                raise EngineBusy()

    async def _wrong_with_design(self, way: str, wav: bytes, description: str, line: str) -> str:
        """Why this clip is not kept ("" when it is): too long for the line, the other sex by its pitch (VoxCPM2), or heard to say more than the line."""
        if voice_design.too_long(wav, line):
            return "it was too long for the line, so the description was probably read aloud"
        if way == "paren" and await asyncio.to_thread(voice_design.wrong_sex, wav, description):
            return "its pitch didn't fit a man or a woman as described"
        if self.has_words_model():
            while self._real_line_near():
                await asyncio.sleep(DESIGN_WAIT_STEP)
            try:
                heard = await self.transcribe(wav, any_voice=True)
            except VoiceEngineError:
                return ""          # (nothing could be heard to compare with: the checks above stand)
            if voice_design.says_more(heard, line):
                return "it said more than the line"
        return ""

    def has_words_model(self) -> bool:
        """The speech-to-text model is on this device (it comes with Fish Audio and Qwen3-TTS)."""
        return (self.models_dir / ASR_FILE.name).is_file() and self.find_exe() is not None

    # ---- Qwen3-TTS invents with a second model file, in its own short-lived engine program ----
    def has_design_file(self) -> bool:
        spec = getattr(self.vmodel, "design_file", None)
        return spec is not None and (self.models_dir / spec.name).is_file()

    def design_file_info(self) -> Optional[dict]:
        """For the card: the extra file the chosen voice needs to invent voices (None when it needs none), whether it is here, and a running or failed download of it."""
        vm = self.vmodel
        spec = getattr(vm, "design_file", None)
        if spec is None:
            return None
        job = self.job if self.job is not None and getattr(self.job, "step", "") == "design" else None
        running = job is not None and job.state == "running"
        return {"here": self.has_design_file(), "bytes": spec.size, "licenceUrl": vm.license_url, "licenceWho": vm.license_who,
                "downloading": running, "done": job.done if running else 0, "total": job.total if running else spec.size,
                "error": job.error if job is not None and job.state == "error" else ""}

    def start_design_download(self, source: Optional[Source] = None) -> Optional[InstallJob]:
        """The player asked for the extra file. The voice keeps running. Never called by anything but that click."""
        vm = self.vmodel
        spec = getattr(vm, "design_file", None)
        if spec is None or not self.installed():
            raise VoiceEngineError(409, "Voice needed · Install **Qwen3-TTS** first.")
        self._not_while_testing()
        if self.has_design_file():
            return None
        if self.job and self.job.state == "running":
            if getattr(self.job, "step", "") == "design":
                return self.job
            raise VoiceEngineError(409, f"Install in progress · `{self.voice_name}` is installing right now. Wait for it to finish first.")
        hw = self.hardware()
        need = 0 if self.store.has(spec) else spec.size + DISK_MARGIN_BYTES
        if need and hw.free_disk_bytes is not None and hw.free_disk_bytes < need:
            raise VoiceEngineError(507, f"Not enough disk space · This file needs about {gb(need)} free, and only {gb(hw.free_disk_bytes)} is available on that drive.")
        job = InstallJob(total=spec.size, step="design")
        self.job = job
        job.task = asyncio.ensure_future(self._fetch_design_file(job, spec, source or InternetSource()))
        return job

    async def _fetch_design_file(self, job: InstallJob, spec: FileSpec, source: Source) -> None:
        def on_bytes(n: int) -> None:
            job.meter.note(n)
            job.done = max(0, job.done + n)

        try:
            self.log(f"Downloading the file for making new voices: {spec.name} ({gb(spec.size)})")
            kept = await self.store.get(spec, source, on_bytes)
            how = await asyncio.to_thread(link_or_copy, kept, self.models_dir / spec.name)
            self.log(f"File for making new voices in place ({how})")
            job.state = "done"
        except asyncio.CancelledError:
            job.state = "cancelled"
            self.log("Download cancelled (what was downloaded is kept, so it carries on from there)")
            raise
        except LocalModelError as e:
            job.state, job.error = "error", (e.message if hasattr(e, "message") else str(e)).replace("Hit Download", "Press Download")
            self.log(f"Download failed: {job.error}")
        except Exception as e:
            job.state, job.error = "error", "Download failed · Press **Download** to try again."
            job.reason = plain_install_reason(e)
            self.log(f"Download failed: {e.__class__.__name__}: {e}")

    async def _design_with_helper(self, body: dict, timeout: float) -> bytes:
        """One design by the VoiceDesign file, in the engine program started a second time beside the speaking voice, on its card. The speaking voice is never stopped. The
        helper is closed straight after (and at once when a line arrives), so its graphics memory is only taken while a voice is being made. Not started when the card
        doesn't have room for it."""
        exe = self.find_exe()
        path = self.models_dir / self.vmodel.design_file.name
        build = self.builds.get(self._read_state().get("build")) or next(iter(self.builds.values()))
        device, env = self._asr_launch
        if build.backend != "cpu":
            free = (await asyncio.to_thread(self.hardware)).free_vram_bytes
            if free is not None and free < DESIGN_HELPER_BYTES:
                raise VoiceEngineError(503, NO_ROOM_TO_DESIGN)
        async with self._asr_lock:          # (one helper at a time on the card)
            port = _free_port(*self._port_range)
            cfg_path = self.folder / "design-server.json"
            cfg = {"host": "127.0.0.1", "port": port, "backend": build.backend, "device": device, "threads": 4 if build.backend == "cpu" else 1, "lazy_load": False,
                   "models": [{"id": DESIGN_ID, "family": "qwen3_tts", "path": str(path).replace("\\", "/"), "task": "vdes", "mode": "offline"}]}
            self.folder.mkdir(parents=True, exist_ok=True)
            with open(cfg_path, "w", encoding="utf-8") as f:
                json.dump(cfg, f, indent=1)
            out = open(self.folder / "engine-design-stdout.log", "wb")
            proc = None
            try:
                try:
                    extra = {"env": env} if env is not None else {}
                    if os.name != "nt":
                        extra["start_new_session"] = True
                    if self.swapping:
                        raise VoiceEngineError(503, "Voice not running · The voice isn't running right now.")
                    proc = hidden_process.popen(self._launcher(exe, cfg_path, self.folder / "engine-design-trace.log"), cwd=str(exe.parent), stdin=subprocess.DEVNULL,
                                                stdout=out, stderr=subprocess.STDOUT, **extra)
                except OSError as e:
                    raise VoiceEngineError(502, f"Couldn't make the voice · The helper didn't start ({e.__class__.__name__}).")
                hidden_process.tie_to_this_process(proc)
                self.note_helper(proc.pid, Path(self._launcher(exe, cfg_path, cfg_path)[0]).name, "design")
                self.log(f"Making a new voice: the voice-design helper started (process ID {proc.pid})")
                session = await self._http()
                deadline = time.time() + DESIGN_LOAD_SECONDS
                while True:
                    if proc.poll() is not None:
                        raise VoiceEngineError(502, "Couldn't make the voice · The helper stopped while loading.")
                    try:
                        async with session.get(f"http://127.0.0.1:{port}/health", timeout=aiohttp.ClientTimeout(total=3)) as r:
                            if r.status == 200:
                                break
                    except (aiohttp.ClientError, asyncio.TimeoutError):
                        pass
                    if time.time() > deadline:
                        raise VoiceEngineError(504, "Couldn't make the voice · The helper didn't load.")
                    await asyncio.sleep(0.2)
                try:
                    async with session.post(f"http://127.0.0.1:{port}/v1/audio/speech", json=body, timeout=aiohttp.ClientTimeout(total=timeout)) as r:
                        if r.status != 200:
                            self.log(f"The voice-design helper refused ({r.status}): {self.redact((await r.text())[:200])}")
                            raise VoiceEngineError(502, "Couldn't make the voice · The helper couldn't make it.")
                        return await r.read()
                except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                    raise VoiceEngineError(502, f"Couldn't make the voice · The helper didn't answer ({e.__class__.__name__}).")
            finally:
                if proc is not None and proc.poll() is None:
                    kill_tree_sync(proc.pid)                       # only the program started just now, by its own id
                if proc is not None:
                    self.forget_ended_helper(proc)
                try:
                    out.close()
                except OSError:
                    pass

    # ---- the last-used voices, made ready again after a start (2026-12-03) ----
    def _real_line_in(self, busy_timeout_ms: Optional[int]) -> bool:
        """A real line has arrived (not a voice being prepared: those only go in when the engine is free, busy_timeout_ms 1). Getting voices ready pauses, and the one being made
        ready now is let go, so the real line never waits for it. A voice design that can be stopped is let go too (`design_clip` makes it again)."""
        if busy_timeout_ms is not None and int(busy_timeout_ms) <= 1:
            return False
        self._real_lines += 1
        if self._prep_req is not None and not self._prep_req.done():
            self._prep_req.cancel()
        for req in self._design_reqs:
            req.cancel()
        return True

    def _real_line_out(self, real: bool) -> None:
        if real:
            self._real_lines = max(0, self._real_lines - 1)

    def _note_recent(self, key: str) -> None:
        """A real line was made with this voice: it goes to the front of the list kept on disk (never raises)."""
        try:
            if not key or key == voice_key_of(None) or self.second.active():
                return
            keep = prepared_voice_slots(self.vmodel, self.vmodel.take(self.take_key))
            if keep > 0:
                self.recent.note(self.model_key, key, keep)
        except Exception:
            pass

    def recent_voices(self) -> list:
        """The voices this engine makes ready again after a start, newest first (for the voice running now)."""
        try:
            keep = prepared_voice_slots(self.vmodel, self.vmodel.take(self.take_key))
            return self.recent.load(self.model_key)[:keep] if keep > 0 else []
        except Exception:
            return []

    def _cancel_rewarm(self) -> None:
        task = self._rewarm_task
        self._rewarm_task = None
        if task is not None and not task.done() and task is not asyncio.current_task():
            task.cancel()

    def _begin_rewarm(self) -> None:
        self._cancel_rewarm()
        keys = self.recent_voices()
        if not keys or self.second.active():
            return
        places = prepared_voice_slots(self.vmodel, self.vmodel.take(self.take_key))
        keys = keys[:places - places // 4]          # (a quarter stays free: pinned voices, asked for by the main device while this runs, are not pushed out)
        try:
            self._rewarm_task = asyncio.ensure_future(self._rewarm(self.proc, keys))
        except RuntimeError:
            pass

    def _rewarm_live(self, proc) -> bool:
        return self.proc is proc and proc is not None and proc.poll() is None and self.state == "ready" and not self.second.active()

    def _real_line_near(self) -> bool:
        try:
            waiting = int(self.waiting_fn() or 0)
        except Exception:
            waiting = 0
        return self._real_lines > 0 or waiting > 0 or (self._freeing is not None and not self._freeing.done())

    async def _rewarm(self, proc, keys: list) -> None:
        """Make the last-used voices ready again, newest first, one at a time, each with one thrown-away word. A real line always goes first: while one is waiting or being made
        this waits, and one arriving lets go of the voice being made ready (it is tried again after). A voice whose clip is gone is dropped from the list; any other failure is
        logged and that voice left to its first real line, never a reason to free or restart the voice. Ends when the voice stops or restarts."""
        model, n, t0 = self.model_key, len(keys), time.time()
        ready, failed, dropped, done = 0, 0, 0, 0
        self.log(f"Getting {n} recent voice{'s' if n != 1 else ''} ready again")
        try:
            for key in keys:
                busy, yielded = 0, 0
                while True:
                    if not self._rewarm_live(proc):
                        self.log(f"Stopped getting recent voices ready ({done} of {n} done): the voice stopped or restarted")
                        return
                    turn = self.turn_fn(key)
                    if turn == "skip":                          # (the pinned voices take every place)
                        break
                    if self._real_line_near() or self.hold_fn() or turn == "wait":
                        await asyncio.sleep(REWARM_PAUSE_SECONDS)
                        continue
                    clip = self.clips.current_clip(key)
                    if clip is None:
                        self.recent.drop(model, key)
                        dropped += 1
                        self.log(f"Voice {key} was left out: its clip isn't here any more")
                        break
                    words = self.clips.words_for(key)
                    if self.vmodel.needs_words and not words:
                        failed += 1
                        self.log(f"Voice {key} was left out: the words of its clip aren't saved yet (its first line works them out, as before)")
                        break
                    self._prep_since = time.time()
                    with self.volume_scope(key):          # (the task copies this context: the voice is made ready at the level its lines use)
                        self._prep_req = asyncio.ensure_future(self._speak(REWARM_WORD, clip, busy_timeout_ms=1, timeout=REWARM_SECONDS, reference_text=words, quiet=True, prep=True))
                    try:
                        await self._prep_req
                        ready += 1
                        if self.on_voice_ready is not None:
                            try:
                                self.on_voice_ready(key)
                            except Exception:
                                pass
                        break
                    except asyncio.CancelledError:
                        if asyncio.current_task().cancelling():
                            raise
                        yielded += 1                         # (a real line arrived: it went first; this voice is tried again once it is done)
                        if yielded >= REWARM_YIELD_TRIES:
                            failed += 1
                            self.log(f"Voice {key} was left to its first line: real lines kept coming")
                            break
                    except (EngineBusy, EngineRefusedBusy):
                        busy += 1
                        if busy >= REWARM_BUSY_TRIES:
                            failed += 1
                            self.log(f"Voice {key} was left to its first line: the engine stayed busy")
                            break
                        await asyncio.sleep(REWARM_PAUSE_SECONDS)
                    except VoiceEngineError as e:
                        failed += 1
                        self.log(f"Couldn't get voice {key} ready again: {e.message}")
                        self._check_alive()
                        break
                    finally:
                        self._prep_req = None
                done += 1
            extra = "".join([f", {failed} left to their first line" if failed else "", f", {dropped} dropped (clip gone)" if dropped else ""])
            self.log(f"Got {ready} of {n} recent voice{'s' if n != 1 else ''} ready again in {time.time() - t0:.1f} s{extra}")
        except asyncio.CancelledError:
            self.log(f"Stopped getting recent voices ready ({done} of {n} done): the voice stopped or restarted")
            raise
        except Exception as e:                       # (never takes the voice down with it)
            self.log(f"Stopped getting recent voices ready: {e.__class__.__name__}")

    def line_slots(self) -> int:
        """How many lines may be made at once: one for audio.cpp, the second engine's own count (from the free graphics memory) when that one is running."""
        return self.second.slots()

    async def _stop_quietly(self, keep_state: bool = False, second: bool = True) -> None:
        self._cancel_rewarm()
        if second:
            await self.second.stop()
        proc = self.proc
        if proc is not None and proc.poll() is None:
            await asyncio.to_thread(kill_tree_sync, proc.pid)          # (off the page's loop, so the other engines stop at the same time)
            for _ in range(40):
                if proc.poll() is not None:
                    break
                await asyncio.sleep(0.1)
        self.proc = None
        await self.stop_recorded()                  # an engine an earlier run of this manager left behind (by the id it wrote down)
        pump = getattr(self, "_pump", None)
        if pump is not None:
            await asyncio.to_thread(pump.join, 1.5)
            self._pump = None
        if not keep_state:
            self._refresh_state_after_stop()

    # ---- the other programs started from the engine folder, by their written-down ids ----
    def _helpers(self) -> dict:
        try:
            d = json.loads((self.folder / ENGINE_HELPERS_FILE).read_text(encoding="utf-8"))
            return {int(k): v for k, v in d.items() if isinstance(v, dict)}
        except (OSError, ValueError, AttributeError):
            return {}

    def _write_helpers(self, rows: dict) -> None:
        try:
            if rows:
                self.folder.mkdir(parents=True, exist_ok=True)
                (self.folder / ENGINE_HELPERS_FILE).write_text(json.dumps(rows), encoding="utf-8")
            else:
                (self.folder / ENGINE_HELPERS_FILE).unlink(missing_ok=True)
        except OSError:
            pass

    def note_helper(self, pid: int, image: str, kind: str) -> None:
        self._write_helpers({**self._helpers(), pid: {"image": image, "kind": kind}})

    def forget_helper(self, pid: int) -> None:
        rows = self._helpers()
        if rows.pop(pid, None) is not None:
            self._write_helpers(rows)

    def forget_ended_helper(self, proc) -> None:
        """A helper that was just stopped is forgotten once it has really ended (one still ending stays written down, so a swap waits for it)."""
        try:
            proc.wait(timeout=3)
        except Exception:
            return
        self.forget_helper(proc.pid)

    async def stop_helpers(self, kind: Optional[str] = None) -> bool:
        """Stop the helpers written down (all, or one kind), each only while its id still belongs to the same program, and wait for them to end. False when one would not."""
        gone = True
        for pid, row in self._helpers().items():
            if kind is not None and row.get("kind") != kind:
                continue
            image = str(row.get("image") or "")
            if same_image(await asyncio.to_thread(process_image, pid), image):
                await asyncio.to_thread(kill_tree_sync, pid)
                deadline = time.time() + STOP_WAIT_SECONDS
                while same_image(await asyncio.to_thread(process_image, pid), image):
                    if time.time() >= deadline:
                        self.log(f"A helper program (id {pid}) did not exit within {STOP_WAIT_SECONDS:g} s")
                        gone = False
                        break
                    await asyncio.sleep(0.25)
                else:
                    self.forget_helper(pid)
            else:
                self.forget_helper(pid)
        return gone

    @asynccontextmanager
    async def engine_files_free(self):
        """Hold the engine folder while its files are replaced or removed: every program this one started from it is stopped (by its written-down id) and waited for, and no
        new one starts until the block ends. Gives False when one would not end: nothing under it may be touched then."""
        self.swapping += 1
        self.swaps += 1
        try:
            self.let_go_at = time.time()
            await self._stop_quietly(keep_state=True)
            gone = await self.stop_helpers()
            for user in list(self.engine_users):
                await user.release_engine_files()
            yield gone and self._recorded() is None
        finally:
            self.swapping -= 1
            if not self.swapping:
                for user in list(self.engine_users):
                    user.resume_engine_files()

    # ---- the engine this manager started, by its written-down id ----
    @property
    def pid_file(self) -> Path:
        return self.folder / "engine.pid"

    def _record_pid(self, pid: int, image: str) -> None:
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            self.pid_file.write_text(json.dumps({"pid": pid, "image": image}), encoding="utf-8")
        except OSError:
            pass

    def _recorded(self) -> Optional[tuple]:
        try:
            d = json.loads(self.pid_file.read_text(encoding="utf-8"))
            return int(d["pid"]), str(d.get("image") or "")
        except (OSError, ValueError, KeyError, TypeError):
            return None

    async def stop_recorded(self, wait: Optional[float] = None) -> bool:
        """Stop the engine written down in the pid file, if that id still belongs to the same program, and wait for it to exit. Never touches any other program.
        True when nothing of ours is left running; False when it would not exit within `wait` seconds (the file stays, so nothing is removed under it)."""
        rec = self._recorded()
        if rec is None:
            return True
        pid, image = rec
        wait = STOP_WAIT_SECONDS if wait is None else wait
        if not same_image(await asyncio.to_thread(process_image, pid), image):
            self.pid_file.unlink(missing_ok=True)            # gone already, or the id now belongs to something else: leave that alone
            return True
        if pid != getattr(self, "_own_pid", None):          # (not the one this manager started and is stopping now)
            self.log(f"Stopped a copy of the voice engine left running from before (process ID {pid}), so it never runs twice")
        await asyncio.to_thread(kill_tree_sync, pid)
        deadline = time.time() + wait
        while time.time() < deadline:
            if not same_image(await asyncio.to_thread(process_image, pid), image):
                self.pid_file.unlink(missing_ok=True)
                return True
            await asyncio.sleep(0.25)
        self.log(f"The engine (id {pid}) did not exit within {wait:g} s")
        return False

    async def reap_if_not_installed(self) -> None:
        """An engine that is still alive with no voice installed is stopped (by its recorded id)."""
        try:
            if self.pid_file.exists() and not self.installed():
                await self.stop_recorded()
        finally:
            self._reaping = None

    def _refresh_state_after_stop(self) -> None:
        self.state = "stopped" if self.installed() else "not_installed"
        self.detail = ""

    async def stop(self) -> None:
        if self.testing() and self._trial_task is not None:
            self._trial_resume = False          # shut down means shut down: the test ends and nothing is started again
            self._trial_task.cancel()
            try:
                await self._trial_task
            except asyncio.CancelledError:
                pass
        async with self._lock:
            await self._stop_quietly()
            self.log("Stopped")

    async def restart(self) -> None:
        await self.stop()
        await self.start()

    def _remove_own_folder(self, d: Path) -> None:
        """Delete one of this engine's own folders (engine, models, clips), and only when it really is inside the voice folder and is not a link (a folder the player
        pointed somewhere else is left alone); links inside are removed, never followed."""
        try:
            program_uninstall.confine(self.folder, d)
        except program_uninstall.UninstallError:
            self.log("Left a folder alone: it isn't inside the voice folder")
            return
        _, left = program_uninstall.remove_tree(d, 8, 0.5)
        if left:
            self.log(f"{len(left)} file(s) in {d.name} are still in use and were left behind. {STILL_RUNNING}")

    async def uninstall(self, keep_clips: bool = True, model_key: Optional[str] = None) -> int:
        """Stop and delete the engine and the model (not the kept downloads: clear those separately; not the player's clips unless asked).
        Returns the bytes freed. With `model_key` and another voice model installed beside it, only that model's file goes: the engine, the other voice and the
        clips stay, and the other voice becomes the chosen one."""
        self._not_while_testing()
        if model_key is not None:
            if model_key not in self.catalog:
                raise VoiceEngineError(400, "Unknown voice · MultiProxy doesn't recognize that voice.")
            if self.catalog[model_key].custom:
                await self.remove_profile(model_key)          # (only the copies this device was sent are deleted)
                return 0
            others = [k for k in self.installed_models() if k != model_key]
            if others and model_key in self.installed_models():
                return await self._uninstall_one(model_key, others)
            if model_key not in self.installed_models():         # not installed here: nothing to remove
                return 0
        async with self._lock, self.engine_files_free() as free:
            if not free:                                  # something would not exit: remove nothing under it
                if self._recorded() is None:
                    self._refresh_state_after_stop()
                self.log(STILL_RUNNING)
                raise VoiceEngineError(409, STILL_RUNNING)
            freed = 0
            for d in (self.engine_dir, self.models_dir) + (() if keep_clips else (self.clips_dir,)):
                if d.is_dir():
                    for p in d.rglob("*"):
                        try:
                            if p.is_file() and not p.is_symlink() and (p.stat().st_nlink <= 1 or d != self.models_dir):
                                freed += p.stat().st_size
                        except OSError:
                            pass
                    await asyncio.to_thread(self._remove_own_folder, d)
            for f in (self.state_file, self.folder / "server.json"):
                f.unlink(missing_ok=True)
            self.own, self.own_failed = None, None          # (the list went with the state file; the player's own originals are where they were)
            for key in [k for k, vm in self.catalog.items() if vm.custom]:
                self.catalog.pop(key)
                CUSTOM_MODELS.pop(key, None)
            self.profile, self.trial, self.trial_audio = None, None, b""
            if self.model_key not in self.catalog:
                self._apply_model(DEFAULT_VOICE_MODEL)
            if self.model_key != DEFAULT_VOICE_MODEL:
                self._write_state(active=self.model_key)             # the chosen voice is remembered even with nothing installed
            if self.catalog[self.model_key].takes:
                self._apply_model(self.model_key)                    # (everything was removed, so the way it runs goes back to the default one)
            self.state, self.detail, self.job = "not_installed", "", None
            self.log("Uninstalled")
            return freed

    async def _uninstall_one(self, key: str, others: list) -> int:
        """Remove one voice model's file and nothing else (only called while another voice model is installed beside it)."""
        vm = self.catalog[key]
        async with self._lock:
            if key == self.model_key:
                self.let_go_at = time.time()
                await self._stop_quietly()
            await self.stop_helpers("words")          # (a clip's words being worked out holds a model file open)
            await self.stop_helpers("design")
            freed = 0
            still = {f.name for k in others for f in self.catalog[k].extra_files()}          # a file another installed voice also uses (the words model) stays
            for spec in vm.model_files() + vm.design_files() + tuple(f for f in vm.extra_files() if f.name not in still):
                path = self.models_dir / spec.name
                try:
                    if path.is_file() and not path.is_symlink():
                        if path.stat().st_nlink <= 1:
                            freed += path.stat().st_size
                        path.unlink()
                except OSError:
                    pass
            if vm.notice:                                  # the notice written beside the model (Fish Audio) goes with it
                try:
                    (self.models_dir / vm.notice[0]).unlink(missing_ok=True)
                except OSError:
                    pass
            for r in self.own_files(key):          # the voice's added files leave its list too (a sent copy is deleted, the player's original never)
                self._forget_own(key, r["name"])
                self._drop_own_copy(r)
            if key == self.model_key:
                self._apply_model(others[0])
                self._write_state(active=others[0], first_run_done=False)
                self.state, self.detail, self.speed_check, self.job = "stopped", "", None, None
        self.log(f"Uninstalled the {vm.name} model (the {self.vmodel.name} model stays)")
        return freed

    async def close(self) -> None:
        await self._stop_quietly()
        await self.second.close()
        if self._session and not self._session.closed:
            await self._session.close()

    # ---- status ----
    @disk_reads.for_status
    def status(self) -> dict:
        self._refresh_state()
        if self.state == "not_installed" and self.proc is None and not self._reaping and self.pid_file.exists():
            try:
                self._reaping = asyncio.get_running_loop().create_task(self.reap_if_not_installed())      # (an engine still alive with no voice installed is stopped, by its own id)
            except RuntimeError:
                pass
        if self.proc is not None and self.proc.poll() is not None and self.state in ("ready", "too_slow", "getting_ready", "starting"):
            self._died(self.proc.returncode)
        st = self._read_state()
        vram = None
        if self.state in ("ready", "getting_ready", "too_slow") and self._vram_baseline is not None:
            used = self._gpu_used_mb()
            if used is not None:
                vram = max(0, used - self._vram_baseline)
        label = {"not_installed": "Not installed", "installing": "Installing", "stopped": "Stopped", "starting": "Starting", "getting_ready": "Getting ready",
                 "ready": "Running", "too_slow": "Too slow for live talk", "died": "Stopped unexpectedly", "error": "Problem"}.get(self.state, self.state)
        waiting = self.waiting_fn()
        if self.state == "ready" and waiting:
            label = f"Busy ({waiting} line{'s' if waiting != 1 else ''} waiting)"
        out = {
            "profiles": self.profile_rows(), "trial": self.trial,
            "state": self.state, "label": label, "detail": self.detail, "ready": self.state == "ready",
            "installed": self.installed(), "build": st.get("build"), "engineVersion": st.get("engine"), "unavailableModels": self.not_offered(),
            "model": self.model_key, "designFile": self.design_file_info(), "modelName": self.vmodel.name, "installedModels": self.installed_models(), "take": self.take_key or None, "takes": self.takes_info(), "ownNames": self.own_names(),
            "ownFailed": self.own_failed if self.own_failed and self.own_failed.get("voice") == self.model_key else None, "emotionStrength": self.emotion_strength, "volume": self.volume_setting(),
            "gpuMemoryMb": vram, "lastLineMs": round(self.last_line_ms) if self.last_line_ms else None,
            "lastLineRtf": round(self.last_rtf, 2) if self.last_rtf else None, "linesDone": self.lines_done, "linesWaiting": waiting,
            "speedCheck": self.speed_check, "gpuNote": self.gpu_note, "gpuCard": self.gpu_card, "install": self.job.to_json() if self.job else None,
            "installStep": STEP_LABELS.get(self.job.step) if self.job and self.job.state == "running" else None,
            "downloads": self.store.listing(),
            "engine": "breeze-cpp" if self.second.active() else "audio.cpp", "secondEngine": self.second.status(),
            "voiceSlots": 0 if self.second.active() else prepared_voice_slots(self.vmodel, self.vmodel.take(self.take_key)),          # how many voices this engine keeps prepared (the main device counts by it)
        }
        if self.testing():          # the voice is paused for the test: it is still the chosen one, and it is not ready
            previous = self.catalog.get(self.trial["previousKey"])
            out.update(state="starting", label="Starting", ready=False, detail="", model=self.trial["previousKey"],
                       modelName=previous.name if previous else self.trial["previous"], take=None, takes=[])
        return out
