"""How each local voice model is asked to invent a NEW voice from a written description, and how the made clip is checked before it is kept.

What works was measured first (docs/experiments/2026-12-09-npc-voice-design.md). A voice model's `design` says which way it takes the words (voice_engine.VoiceModel):

  "instruct"  Breeze (and any voice that takes directions): the description in `instruct`.
  "bracket"   Fish Audio: a SHORT form in `[square brackets]` before the line. A long one is read aloud (207 characters and up were; 148 to 158 and the short form were not).
  "paren"     VoxCPM2: the description in `(round brackets)` before the line. Its men and women overlap in pitch, so each clip's pitch is checked.
  "second"    Qwen3-TTS: a second model file (VoiceDesign) that takes `instruct`; the speaking file can't. Run by voice_engine in its own short-lived engine program.

Where the words travel inside the line ("bracket", "paren"), the clip is checked before it is kept: longer than the line can be, or heard to say much more than the line, means the
description was read aloud. This file also runs on a Courier: standard library only.
"""
import array
import io
import re
import wave
from operator import mul
from typing import Optional

IN_THE_LINE = ("bracket", "paren")          # the description is part of the text sent: the clip must be checked

SHORT_MAX = 100          # Fish: the tested short form was 79 to 98 characters
PAREN_MAX = 250          # VoxCPM2: the tested descriptions were up to 242 characters
TRIES = 4                # clips made for one voice before giving up
SEED_STEP = 1_000_003    # each new try's seed (the same NPC and seed give the same tries again)

MAN_MAX_HZ = 190.0       # a "man" whose middle pitch is above this is made again
WOMAN_MIN_HZ = 150.0     # a "woman" below this is made again

WRONG_CLIP = "Voice didn't come out right · None of the tries sounded right. Try again, or choose another voice."

_DESCRIBED = re.compile(r"^(A man's voice|A woman's voice|A voice): (?P<note>[^.]+)\. (?P<pitch>[^,.]+), (?P<texture>[^,.]+?) texture, (?P<pace>[^,.]+), ")
_ACCENT = re.compile(r" ?With an? ([A-Za-z]+) English accent\.$")
_SEX = re.compile(r"\b(woman|women|female|girl|lady|man|men|male|boy|gentleman)(?:'s)?\b", re.IGNORECASE)


def _plain(text: str) -> str:
    """One line with no brackets of any kind, so nothing in it can end the description early or start a tag."""
    return " ".join(re.sub(r"[\[\]()<>{}|]+", " ", str(text or "")).split())


def _cut(text: str, limit: int) -> str:
    """At most `limit` characters, ending at a sentence, else a comma, else a whole word."""
    if len(text) <= limit:
        return text.rstrip(" .,;:")
    head = text[:limit + 1]
    for mark in (". ", ", ", " "):
        at = head.rfind(mark)
        if at >= limit // 3 or (mark == " " and at > 0):
            return head[:at].rstrip(" .,;:")
    return text[:limit]


def short_form(description: str) -> str:
    """The few words Fish gets. MultiProxy's own description (npc_voice_design.describe) becomes the tested form: sex, pitch, texture, pace and the race's manner.
    Anything else (the player's own words) is cut to the same length. A chosen accent (Make a voice adds it at the end) is kept."""
    text = " ".join(str(description or "").split())
    tail = _ACCENT.search(text)
    accent = f", {tail.group(1)} accent" if tail else ""
    if tail:
        text = text[:tail.start()].rstrip()
    room = SHORT_MAX - len(accent)
    m = _DESCRIBED.match(text)
    if not m:
        return _cut(_plain(text), room) + accent
    sex = {"A man's voice": "man's voice", "A woman's voice": "woman's voice"}.get(m.group(1), "voice")
    note = m.group("note")
    manner = note.split(", ", 1)[1] if ", " in note else note
    manner = re.sub(r"^with an? ", "", manner)
    return _cut(_plain(f"{sex}, {m.group('pitch').lower()}, {m.group('texture')}, {m.group('pace')}, {manner}"), room) + accent


def words_for(way: str, description: str, sentence: str) -> dict:
    """The parts of the speech request that carry the description and the line."""
    if way == "bracket":
        return {"input": f"[{short_form(description)}] {sentence}"}
    if way == "paren":
        return {"input": f"({_cut(_plain(description), PAREN_MAX)}){sentence}"}
    return {"input": sentence, "instruct": str(description or "").strip()}


def sex_of(description: str) -> str:
    """"man" | "woman" | "" (the words don't say): the first word about it."""
    m = _SEX.search(str(description or ""))
    if not m:
        return ""
    return "woman" if m.group(1).lower() in ("woman", "women", "female", "girl", "lady") else "man"


def _samples(wav: bytes):
    """(mono 16-bit samples, rate), or None for anything that is not a plain 16-bit PCM wav."""
    try:
        with wave.open(io.BytesIO(wav), "rb") as w:
            if w.getsampwidth() != 2 or w.getcomptype() != "NONE" or w.getnchannels() not in (1, 2):
                return None
            ch, rate, frames = w.getnchannels(), w.getframerate(), w.readframes(w.getnframes())
    except Exception:
        return None
    a = array.array("h")
    a.frombytes(frames[: len(frames) // 2 * 2])          # (a PC is little-endian, as the file is)
    if ch == 2:
        a = a[0::2]
    return (a, rate) if a and rate >= 8000 else None


def seconds(wav: bytes) -> Optional[float]:
    got = _samples(wav)
    return len(got[0]) / got[1] if got else None


def most_seconds(sentence: str) -> float:
    """The longest a clip of this line should be. The test sentence (19 words) spoke for 4.6 to 9.0 s; with the description read aloud, 12.5 s and more."""
    text = str(sentence or "")
    if sum(c.isascii() for c in text) < len(text) / 2:          # (a script without spaces between words: counted by letters)
        return 3.0 + 0.35 * len(text)
    return max(6.0, 2.0 + 0.5 * len(text.split()))


def middle_pitch(wav: bytes) -> Optional[float]:
    """The middle (median) pitch of the voiced parts in Hz, by autocorrelation on a roughly 8 kHz copy. None when it can't be told."""
    got = _samples(wav)
    if not got:
        return None
    a, rate = got
    step = max(1, rate // 8000)
    low = [sum(a[i:i + step]) / step for i in range(0, len(a) - step + 1, step)]
    sr = rate / step
    size, hop = int(sr * 0.040), int(sr * 0.030)
    shortest, longest = int(sr / 450), int(sr / 60)
    if len(low) < size + longest:
        return None
    frames = []
    for start in range(0, len(low) - size - longest, hop):
        seg = low[start:start + size]
        frames.append((sum(map(mul, seg, seg)), start))
    if not frames:
        return None
    loud = max(e for e, _ in frames)
    found = []
    for energy, start in frames:
        if energy <= 0 or energy < loud * 0.05:
            continue
        seg = low[start:start + size]
        scores = []
        for lag in range(shortest, longest + 1):
            other = low[start + lag:start + lag + size]
            norm = (energy * sum(map(mul, other, other))) ** 0.5
            scores.append(sum(map(mul, seg, other)) / norm if norm else 0.0)
        best = max(scores)
        if best < 0.6:          # (not a voiced stretch)
            continue
        for i, s in enumerate(scores):          # the first clear peak, so that twice the period is not taken for it
            if s >= best * 0.9 and (i == 0 or scores[i - 1] <= s) and (i == len(scores) - 1 or scores[i + 1] <= s):
                found.append(sr / (shortest + i))
                break
    if len(found) < 10:
        return None
    found.sort()
    return found[len(found) // 2]


def too_long(wav: bytes, sentence: str) -> bool:
    s = seconds(wav)
    return s is not None and s > most_seconds(sentence)


def wrong_sex(wav: bytes, description: str) -> bool:
    """A clip whose pitch is clearly the other sex's. Not told, or the words don't say which: not wrong."""
    sex = sex_of(description)
    if not sex:
        return False
    hz = middle_pitch(wav)
    return hz is not None and (hz > MAN_MAX_HZ if sex == "man" else hz < WOMAN_MIN_HZ)


def says_more(heard: str, sentence: str) -> bool:
    """The speech to text heard clearly more words than the line has (the tested good clips were within 2 of 19 words wrong)."""
    return len(re.findall(r"[\w']+", str(heard or ""))) > len(re.findall(r"[\w']+", str(sentence or ""))) + 3
