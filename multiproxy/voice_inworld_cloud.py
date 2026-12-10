"""Inworld as a cloud voice for the Voice tab (2026-11-23): lines made by Inworld's text to speech, with the voice SkyrimNet registered cloned once.

NOT `voice_inworld.py` (that is the door SkyrimNet's own Inworld engine talks to, with Breeze behind it, and it is untouched). This one is the other direction: MultiProxy is the
client and Inworld makes the sound. It looks like the other engines to `voice_service.VoiceService` (`status()`, `synthesize()`, `line_slots()`, `waiting_fn`,
`not_ready_message()`), so the line queue, the clip store (`voice_clips.py`), Quick Test and the Voice tab's test work as they do for a local voice. It needs no local engine and
no graphics memory.

Public docs (docs.inworld.ai, read 2026-11-23): `POST /tts/v1/voice` (`text` up to 2,000 UTF-16 units, `voiceId`, `modelId` `inworld-tts-2` or `inworld-tts-2-flash`, `audioConfig`
`LINEAR16` = a WAV with its header, answer `{"audioContent": <base64>}`), `GET /voices/v1/voices` (read access), `POST /voices/v1/voices:clone` (`displayName`, `languageCode`,
`voiceSamples: [{audioData, transcription?}]`, 10 to 30 s works best, WRITE access else HTTP 403 code 7, answer `voice.voiceId` = `<workspace>__<name>`), `DELETE
/voices/v1/voices/{voiceId}` (write access). Authorization is `Basic <key>` with the key exactly as the Portal shows it.

Voice tags (docs.inworld.ai/tts/capabilities/steering, read 2026-12-08): `inworld-tts-2` acts on free-form instructions in square brackets, `inworld-tts-2-flash` ignores them; both
make sounds such as `[laugh]` and `[sigh]`. An instruction lasts until the next one and the last of a run wins, so a line's moods and custom tags are joined into ONE instruction in
front of it (and in front of every piece of a split line), and no `<|...|>` code is ever sent (`inworld_parts`).
SkyrimNet's sound tags become Inworld's sounds where it has one (`INWORLD_SFX`, in `voice_service.convert_tags`), and its pause tags become Inworld's own `<break time="..." />`
(docs.inworld.ai/tts/capabilities/pause-controls: at most 10 s each, 20 a request).

A voice is cloned once per sample: the clone's id is kept in `inworld_voices.json` in the settings folder (voice name -> checksum of the clip, id). A changed clip is cloned again
and the old clone is deleted (best effort). Only clones MultiProxy made are ever in that file, so no other voice is ever deleted. A custom voice already in the account whose
display name is exactly the voice's name is used as it is. The 2,000-unit limit is met by splitting a long line at sentence ends.

Streaming (`stream`, 2026-12-08; docs.inworld.ai's synthesize-speech-stream page): `POST /tts/v1/voice:stream` takes the same body and answers with newline-delimited JSON, one
`{"result": {"audioContent": <base64>}}` a line, and with `LINEAR16` every piece is a WAV with its own header. HTTP 200 can still end in a line `{"error": {"code", "message"}}`
(gRPC codes). There is no end marker: a stream that closes cleanly is the whole line. The full text is billed once the first piece is out, so a request is never made again.
It is what the streaming door (`voice_inworld.py`) and Quick Test use while the player has Streaming chosen; the Standard way still takes a line whole.

A line is never silent for lack of a copy (2026-12-08): when the voice can't be copied (the account is full, cloning is rate limited, the sample is refused or too short, the key
can't create voices) it is spoken in one of Inworld's own stock voices. Cloning is then left alone: after a 429 until Retry-After (else a minute), while full until
`GET /voices/v1/voices:customVoiceCapacity` shows room (looked at no more than every ten minutes), a refused sample until it changes.

Never logged: the key, the text of a line, the sample. Inworld's own error message is logged with a refused call, with anything of the key or of the words sent taken out.
"""
import asyncio
import base64
import contextlib
import hashlib
import io
import json
import re
import time
import wave
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import quote

import aiohttp

import https_only
from voice_clips import voice_key
from voice_engine import FREE_TAG, SpeechResult, VoiceEngineError, direction_words, free_words, is_free_tag, is_sound
import readable_json

BASE = "https://api.inworld.ai"
MODEL_KEY = "inworld"                           # the `model` the status reports (the line queue and the language checks look it up: it is not a local voice model)
DEFAULT_VOICE = "Ashley"                        # a voice of Inworld's own, for a line that comes with no sample (the name the docs use in their example)
DEFAULT_TTS_MODEL = "inworld-tts-2"
RATE = 24000
LIMIT_UNITS = 2000                              # UTF-16 code units a request takes
CHUNK_UNITS = 1900
INSTRUCTION_MAX = 400                           # characters of one instruction (the player's own words for many moods could be long)
CLONE_SECONDS = 30                              # Inworld cuts a longer sample at 30 s
CLONE_MIN_SECONDS = 3                           # the shortest it says it can work from
CALL_TIMEOUT = 60
DEFAULT_SLOTS = 4                               # lines at once (a plan allows 5 requests at once on the free tier, then 10, 50...); the [Concurrency] line "Inworld" changes it

NO_KEY = "Inworld key needed · No Inworld key is saved. Add it in the Providers tab."
KEY_REFUSED = "Key not accepted · Inworld didn't accept the key. Check it in the Providers tab."
NO_CREDITS = "No Inworld credits left · Inworld says there are no credits left on this account."
READ_ONLY = "Key can't create voices · Make a key with voice write access in the Inworld Portal and paste it in Providers."
NO_PERMISSION = "Key permission missing · Your Inworld key isn't allowed to do that. Check its permissions in the Inworld Portal."
BUSY = "Inworld is busy · Too many lines are going at once. Try again in a moment."
UNREACHABLE = "Can't reach Inworld · Check your internet connection and try again."
TIMED_OUT = "Inworld didn't answer · Inworld didn't answer in time."
NOT_UNDERSTOOD = "Unexpected Inworld reply · Inworld sent back a reply MultiProxy couldn't read."
SAMPLE_TOO_SHORT = "Sample too short · That voice sample is too short for Inworld to copy. Use a slightly longer clip of clear speech, about 3 seconds or more."
SAMPLE_REFUSED = "Couldn't copy sample · Inworld couldn't make a voice from that sample."
VOICE_MISSING = "Voice not found · Inworld doesn't recognize the voice MultiProxy asked for."
NOTHING_BACK = "No audio returned · Inworld sent back no sound for that line."
NOT_COPIED = "Voice not copied yet · Inworld doesn't have a copy of this voice yet. Pick a voice the game already used."          # Gemini's words (2026-12-04)
COPIES_FULL = "Inworld voice copies are full · New NPCs speak in a stock voice."          # the Standard | Streaming switch's status dot

# Inworld's own voices (docs.inworld.ai's list-voices examples, read 2026-12-08), for a line whose voice has no copy. DEFAULT_VOICE when male or female isn't known.
STOCK_VOICES = {"female": ("Ashley",), "male": ("Dennis", "Alex")}
LIST_EVERY = 600.0                              # the account's own voices are read at most this often
CAPACITY_EVERY = 600.0                          # "is there room for another copy?" is asked at most this often
RETRY_SECONDS = 60.0                            # after a 429 with no Retry-After, and after a clone or list that failed for a passing reason
AHEAD_EVERY = 60.0                              # copying ahead: at most one clone a minute, counted from any clone (a free account allows about two)
CLONE_TIMEOUT = 15.0                            # a line waits this long for its copy, then speaks in a stock voice


def utf16_units(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def split_text(text: str, limit: int = CHUNK_UNITS) -> list:
    """The text in pieces of at most `limit` UTF-16 units, cut at sentence ends (then at spaces, then anywhere for a word that long). Never inside a [tag] or a pause."""
    text = _hold((text or "").strip())
    if utf16_units(text) <= limit:
        return [_let_go(text)] if text else []
    pieces, cur = [], ""
    for sentence in re.split(r"(?<=[.!?…。])\s+", text):
        while utf16_units(sentence) > limit:                  # a sentence that is itself too long: at a space, else at the limit
            cut = sentence[:limit]
            at = cut.rfind(" ")
            at = at if at > limit // 3 else len(cut)
            while utf16_units(sentence[:at]) > limit:
                at -= 1
            head, sentence = sentence[:at].strip(), sentence[at:].strip()
            if cur:
                pieces.append(cur)
                cur = ""
            if head:
                pieces.append(head)
        if not sentence:
            continue
        joined = f"{cur} {sentence}".strip()
        if utf16_units(joined) <= limit:
            cur = joined
        else:
            pieces.append(cur)
            cur = sentence
    if cur:
        pieces.append(cur)
    return [_let_go(p) for p in pieces if p]


_PIPE_TAG = re.compile(r"<\|[^|>]*\|>")
# SkyrimNet's sound tags that Inworld has a sound for. Screaming and humming are not here: Inworld reads those words as instructions.
INWORLD_SFX = {"cough": "cough", "laughter": "laugh", "crying": "cry", "burping": "burp", "sigh": "sigh", "sniff": "sniff", "sneeze": "sneeze"}
# SkyrimNet writes the sound out right after its tag ("[sfx-sigh]Haah,"): where Inworld makes the sound, the written one goes, or both would be heard.
_SFX_TAG = re.compile(r"<\|sfx:(" + "|".join(INWORLD_SFX) + r")\|>"
                      r"(?:(?:h+a+h*(?:a+h*)*|h+e+h+(?:e+h*)*|h+m+|m{2,}h*|u+h+|u+g+h+|a+h+|a+h+e+m+|a+c+h+o+o+|s+n+i+f+|b+u+r+p+|s+o+b+|w+a+h+)(?![\w'])[,.!?…~\-—]*)?", re.I)
# Every sound the steering page lists (read 2026-12-08): in brackets, one of these is a sound and never an instruction.
_LISTED_SOUNDS = frozenset((
    "breathe", "sigh", "gasp", "pant", "huff", "grunt", "groan", "moan", "laugh", "chuckle", "giggle", "cackle", "snort", "scoff", "cry", "sob", "wail", "whimper", "whine",
    "sniffle", "sniff", "shriek", "squeal", "howl", "clear throat", "cough", "sneeze", "hiccup", "yawn", "burp", "snore", "choke", "gag", "swallow", "gulp", "spit",
    "tongue click", "mouth click", "mouth sound", "lip smack", "kiss", "shush", "raspberry", "whistle", "bleh", "chew", "slurp", "babble", "beatbox", "growl"))
PAUSES = {"pause": '<break time="700ms" />', "long_pause": '<break time="1500ms" />'}          # (the lengths MultiProxy already allows for them)
_PAUSE_TAG = re.compile(r"<\|prosody:(pause|long_pause)\|>")
_BREAK = re.compile(r"<break\b[^<>]*>", re.I)
_BRACKET = re.compile(r"\[([^\[\]\n]*)\]")
_UNIT = re.compile(_BRACKET.pattern + "|" + _BREAK.pattern, re.I)
_NOT_SOUNDS = frozenset(("scream", "screams", "hum", "hums"))          # Inworld reads these as instructions, not sounds


def _tidy(text: str) -> str:
    return re.sub(r"[ \t]+(?=[,.;:!?])", "", re.sub(r"[ \t]{2,}", " ", text)).strip()


def _hold(text: str) -> str:
    """The spaces inside a [tag] or a pause marked, so that no cut falls there (`_let_go` puts them back)."""
    return _UNIT.sub(lambda m: m.group(0).replace(" ", "\x01"), text)


def _let_go(text: str) -> str:
    return text.replace("\x01", " ")


def _is_sound(words: str) -> bool:
    w = words.lower()
    return w not in _NOT_SOUNDS and (w in _LISTED_SOUNDS or is_sound(words))


def inworld_sounds(text: str) -> str:
    """A converted line with each sound tag Inworld has a sound for turned into that sound, where it stood. The others are left for the tag removal."""
    def put(m: "re.Match") -> str:
        before, after = m.string[:m.start()][-1:], m.string[m.end():][:1]
        return (" " if before and not before.isspace() else "") + f"[{INWORLD_SFX[m.group(1).lower()]}]" + (" " if after.isalnum() else "")
    return _SFX_TAG.sub(put, text)


def has_speech(line: str) -> bool:
    """Is there anything to hear? A pause alone is not."""
    return re.search(r"[^\W_]", _BREAK.sub("", line or "")) is not None


def _instruction_in(bracket: str) -> bool:
    return is_free_tag(bracket) and not _is_sound(free_words(bracket))


def carry_instruction(pieces: list) -> list:
    """Pieces of one text, each sent on its own: the instruction in force goes in front of every piece that does not start with one. A piece that is only an instruction is
    not sent, it goes with what follows."""
    out, now = [], ""
    for p in pieces:
        first = _BRACKET.match(p)
        found = [m for m in _BRACKET.finditer(p) if _instruction_in(m.group(1))]
        if has_speech(_BRACKET.sub(lambda m: "" if _instruction_in(m.group(1)) else m.group(0), p)):
            out.append(p if not now or (first and _instruction_in(first.group(1))) else f"{now} {p}")
        if found:
            now = "" if free_words(found[-1].group(1)).lower() == "reset" else found[-1].group(0)
    return out


def exact_pieces(words: str, split: Callable[[str], list]) -> list:
    """Quick Test's "Speak changes": the words as the box shows them, cut by `split`, each piece with its instruction."""
    return carry_instruction([_let_go(p) for p in split(_hold(words or ""))])


def inworld_parts(text: str, moods: Optional[dict] = None) -> tuple:
    """(the one instruction as "[...]" or "", the line without its moods and custom tags) for a line that went through the tag conversion. The words are the ones Breeze is told
    (the player's own mood words included); a custom tag is its words, a sound such as "[laughs]" stays where it is, and so does a pause."""
    mine, custom = direction_words(text, moods)
    custom = [w for w in custom if not _is_sound(w)]
    for m in FREE_TAG.finditer(text or ""):                  # "[screams]" and "[hums]" are left out of Breeze's direction as sounds
        words = free_words(m.group(1))
        if words.lower() in _NOT_SOUNDS and words not in custom:
            custom.append(words)
    said = ", ".join((["speak " + ", ".join(mine)] if mine else []) + custom)
    said = " ".join(re.sub(r"[\[\]<>|]", " ", said).split())[:INSTRUCTION_MAX].strip(" ,")          # (the player's mood words must not close the bracket)

    def keep(m: "re.Match") -> str:
        if not is_free_tag(m.group(1)):
            return m.group(0)
        words = free_words(m.group(1))
        return f"[{words}]" if _is_sound(words) else ""

    line = FREE_TAG.sub(keep, text or "")
    line = inworld_sounds(_PAUSE_TAG.sub(lambda m: f" {PAUSES[m.group(1)]} ", line))          # (a line converted for another voice still has its sound tags)
    line = _PIPE_TAG.sub("", line)
    return (f"[{said}]" if said else ""), _tidy(line)


def inworld_pieces(text: str, moods: Optional[dict] = None) -> list:
    """The texts to send for a line, each with the line's instruction in front, each inside the request limit. [] when there is nothing to say."""
    instruction, line = inworld_parts(text, moods)
    if not has_speech(line):
        return []
    if not instruction:
        return split_text(line)
    return [f"{instruction} {p}" for p in split_text(line, CHUNK_UNITS - utf16_units(instruction) - 1)]


def trim_sample(wav: bytes) -> bytes:
    """A sample of at most CLONE_SECONDS (the engine's own prepared clips already are: this only guards a clip that came some other way). Not a WAV: as it is."""
    try:
        with wave.open(io.BytesIO(wav), "rb") as w:
            rate, ch, width, n = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()
            if n <= rate * CLONE_SECONDS:
                return wav
            frames = w.readframes(rate * CLONE_SECONDS)
    except (wave.Error, EOFError, RuntimeError):
        return wav
    buf = io.BytesIO()
    with wave.open(buf, "wb") as out:
        out.setnchannels(ch)
        out.setsampwidth(width)
        out.setframerate(rate)
        out.writeframes(frames)
    return buf.getvalue()


def sample_seconds(wav: bytes) -> Optional[float]:
    try:
        with wave.open(io.BytesIO(wav), "rb") as w:
            return w.getnframes() / float(w.getframerate())
    except (wave.Error, EOFError, ZeroDivisionError, RuntimeError):
        return None


def join_wavs(parts: list) -> bytes:
    """One WAV out of several (same format, as one request gives them). One part is returned as it is."""
    if len(parts) == 1:
        return parts[0]
    frames, params = [], None
    for p in parts:
        with wave.open(io.BytesIO(p), "rb") as w:
            params = params or (w.getnchannels(), w.getsampwidth(), w.getframerate())
            frames.append(w.readframes(w.getnframes()))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as out:
        out.setnchannels(params[0])
        out.setsampwidth(params[1])
        out.setframerate(params[2])
        out.writeframes(b"".join(frames))
    return buf.getvalue()


def _retry_after(value) -> float:
    """The seconds a Retry-After header asks for, else RETRY_SECONDS (an hour at most)."""
    try:
        secs = float(value)
    except (TypeError, ValueError):
        return RETRY_SECONDS
    return min(3600.0, secs) if secs > 0 else RETRY_SECONDS


def _code_of(body: bytes) -> Optional[int]:
    """The gRPC-style `code` in an Inworld error body ({"code": 7, "message": ...}), or None."""
    try:
        d = json.loads(body)
    except (ValueError, RecursionError):
        return None
    c = d.get("code") if isinstance(d, dict) else None
    return c if isinstance(c, int) and not isinstance(c, bool) else None


def message_of(body: bytes, key: str = "", sent: str = "") -> str:
    """Inworld's own error message, safe for the log: one short line, without the key, long encoded runs (a sample) or any three words in a row of what was sent
    (`sent`: the line, or the words of the sample)."""
    try:
        d = json.loads(body)
        text = str(d.get("message") or "") if isinstance(d, dict) else ""
    except (ValueError, RecursionError):
        text = body[:400].decode("utf-8", "replace")
        if text.lstrip().startswith("<"):
            return ""
    text = " ".join("".join(c if c.isprintable() else " " for c in text[:2000]).split())
    if key:
        text = text.replace(key, "[key]")
    text = re.sub(r"[A-Za-z0-9+/=_-]{32,}", "[…]", text)
    said = [w.lower() for w in re.findall(r"\w+", sent)]
    if said:
        found = list(re.finditer(r"\w+", text))
        n = min(3, len(said))
        grams = {tuple(said[i:i + n]) for i in range(len(said) - n + 1)}
        hide = set()
        for i in range(len(found) - n + 1):
            if tuple(m.group().lower() for m in found[i:i + n]) in grams:
                hide.update(range(i, i + n))
        for i in sorted(hide, reverse=True):
            text = text[:found[i].start()] + "…" + text[found[i].end():]
        text = re.sub(r"…(\W*…)+", "…", text)
    return text[:200].rstrip(". ")


def stock_voice(voice: str, gender: Optional[str] = None) -> str:
    """One of Inworld's own voices for `voice`, always the same one for the same name. The name says male or female (`femalenord`), else `gender`; neither: DEFAULT_VOICE."""
    name = (voice or "").lower()
    gender = "female" if "female" in name else "male" if "male" in name else gender
    choices = STOCK_VOICES.get(gender or "")
    if not choices:
        return DEFAULT_VOICE
    return choices[int(hashlib.sha256(name.encode("utf-8")).hexdigest()[:8], 16) % len(choices)]


class InworldVoice:
    """The Inworld cloud voice, with the face the voice service expects of an engine."""

    def __init__(self, key: Callable[[], Optional[str]], clips: Callable[[], object], store_path: Callable[[], Path], log: Callable[[str], None],
                 slots: Callable[[], int] = lambda: DEFAULT_SLOTS, model: Callable[[], str] = lambda: DEFAULT_TTS_MODEL, base: str = BASE,
                 session_factory: Optional[Callable] = None, clock: Callable[[], float] = time.time):
        self.key, self.clips, self.store_path, self.log, self.slots, self.model, self.base, self.clock = key, clips, store_path, log, slots, model, base, clock
        self._session = session_factory or https_only.session
        self.waiting_fn: Callable[[], int] = lambda: 0
        self._locks: dict = {}                       # voice name -> a lock, so two lines of a new voice make one clone
        self.problem = ""                            # the last plain trouble (a key that was refused...), shown on the card; cleared by the next line that works
        self.last_line = None                        # {"at", "took", "ok"}
        self.gender_fn: Callable[[str], Optional[str]] = lambda voice: None          # "male" | "female" | None, for a voice whose name does not say (set by multiproxy)
        self.moods_fn: Callable[[], dict] = dict          # the player's own words for some moods (set by voice_wiring)
        self._look_lock = asyncio.Lock()
        self._reset_account()

    def _reset_account(self) -> None:
        """What is known about the account (all of it belongs to one key)."""
        self._account: dict = {}                     # display name -> voice id, of the account's own custom voices
        self._account_next = 0.0                     # read again from this time
        self._account_ok = False
        self._capacity_next = 0.0
        self._used: Optional[int] = None
        self._max: Optional[int] = None
        self._capacity_ok = False
        self.full = False                            # no room for another copy
        self.copy_problem = ""                       # the key can't create voices (kept while it can't: the card says so)
        self._clone_after = 0.0                      # no clone before this time (rate limited, or a passing trouble)
        self._cloned_at = -AHEAD_EVERY               # when a clone was last asked for
        self._said: set = set()                      # (voice, why) already logged: one line each, not one per line spoken
        self._lines = 0                              # lines being made right now (copying ahead waits)

    # ---- the face the service uses ----
    def line_slots(self) -> int:
        try:
            return max(1, int(self.slots()))
        except (TypeError, ValueError):
            return DEFAULT_SLOTS

    def not_ready_message(self) -> Optional[str]:
        return None if (self.key() or "").strip() else NO_KEY

    def status(self) -> dict:
        waiting = self.waiting_fn()
        if not (self.key() or "").strip():
            return {"state": "no_key", "label": "Not ready", "detail": NO_KEY, "ready": False, "installed": True, "model": MODEL_KEY, "modelName": "Inworld voice",
                    "linesWaiting": waiting, "pc": None, "cloud": "inworld"}
        label = f"Busy ({waiting} line{'s' if waiting != 1 else ''} waiting)" if waiting else "Ready"
        return {"state": "ready", "label": label, "detail": self.problem or self.copy_problem, "ready": True, "installed": True, "model": MODEL_KEY, "modelName": "Inworld voice",
                "linesWaiting": waiting, "pc": None, "cloud": "inworld"}

    def has_copy(self, voice: Optional[str], clip: bytes) -> bool:
        """Inworld has a voice a line in this sample can use without making one: MultiProxy's copy of it, or the account's own voice of that name (as last read)."""
        name = voice_key(voice or "")
        return bool(self._copy_of(name or "unnamed", hashlib.sha256(clip).hexdigest()) or self._account.get(name))

    async def look(self) -> None:
        """Read the account's own voices, when it is time to (nothing is made or changed)."""
        if (self.key() or "").strip():
            await self._look_account()

    def hears(self, text: str, moods: Optional[dict] = None) -> str:
        """What Inworld is sent for a converted line (Quick Test's "What the voice hears")."""
        instruction, line = inworld_parts(text, self.moods_fn() if moods is None else moods)
        return f"{instruction} {line}".strip() if has_speech(line) else ""

    # ---- the saved voices ----
    def _load(self) -> dict:
        try:
            d = json.loads(self.store_path().read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save(self, d: dict) -> None:
        p = self.store_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(readable_json.text(d), encoding="utf-8")
        tmp.replace(p)

    def forget(self, voice: Optional[str] = None) -> None:
        """Forget the saved clone ids (all, or one voice's): the next line clones again. Called when the key changes (a clone belongs to the account that made it)."""
        d = self._load()
        if voice is None:
            d = {}
            self._reset_account()
        else:
            d.pop(voice_key(voice or ""), None)
            self._account_next = 0.0                  # (the voice that went missing may have been one of the account's own)
        self._save(d)

    def set_aside(self, own_sha: Callable[[str], Optional[str]]) -> int:
        """SkyrimNet's voice blocklist changed: no copy made from a clip of SkyrimNet's is spoken with again. The id stays in the file, so the next copy of that voice
        removes the old one from the account (as a changed clip always has). `own_sha`: the checksum of the player's own clip for a voice, whose copy stays."""
        d, n = self._load(), 0
        for key, row in list(d.items()):
            if not isinstance(row, dict) or row.get("setAside") or (row.get("sha") and row.get("sha") == own_sha(key)):
                continue
            d[key] = {"voiceId": row.get("voiceId"), "setAside": True} if row.get("voiceId") else {}
            n += 1
        if n:
            self._save(d)
        return n

    def _row(self, key: str) -> dict:
        row = self._load().get(key)
        return row if isinstance(row, dict) else {}

    def _put(self, key: str, row: dict) -> None:
        d = self._load()                              # (read again: another voice may have been saved while this one was being made)
        d[key] = row
        self._save(d)

    def _copy_of(self, key: str, digest: str) -> Optional[str]:
        """MultiProxy's own copy of exactly this sample, else None."""
        row = self._row(key)
        return row["voiceId"] if row.get("sha") == digest and isinstance(row.get("voiceId"), str) else None

    # ---- calls ----
    def _headers(self) -> dict:
        return {"Authorization": f"Basic {(self.key() or '').strip()}", "Content-Type": "application/json"}

    def _raise_for(self, status: int, body: bytes, what: str) -> None:
        """A plain VoiceEngineError for a refused call. `what` is "clone", "voice" or "line"."""
        code = _code_of(body)
        if status == 402:
            self.problem = NO_CREDITS
            raise VoiceEngineError(503, NO_CREDITS)
        if status == 401 or (status == 403 and what != "clone" and code != 7):
            self.problem = KEY_REFUSED
            raise VoiceEngineError(503, KEY_REFUSED)
        if status == 403:
            msg = READ_ONLY if what == "clone" else NO_PERMISSION
            if what == "clone":
                self.copy_problem = msg
            else:
                self.problem = msg
            raise VoiceEngineError(503, msg)
        if status == 429:
            raise VoiceEngineError(503, BUSY)
        if status == 404 and what == "line":
            raise VoiceEngineError(503, VOICE_MISSING)
        if what == "clone" and status in (400, 422):
            raise VoiceEngineError(400, SAMPLE_REFUSED)
        raise VoiceEngineError(502 if status >= 500 else 503, f"Inworld line failed · Inworld couldn't make that line (error `{status}`).")

    async def _call(self, method: str, path: str, what: str, payload: Optional[dict] = None, timeout: float = CALL_TIMEOUT) -> bytes:
        started = time.monotonic()
        try:
            async with self._session(timeout=aiohttp.ClientTimeout(total=timeout)) as s:
                async with s.request(method, self.base + path, data=json.dumps(payload) if payload is not None else None, headers=self._headers(), allow_redirects=False) as resp:
                    body = bytearray()
                    async for piece in resp.content.iter_chunked(65536):
                        body += piece
                        if len(body) > 40 * 1024 * 1024:
                            raise VoiceEngineError(502, NOT_UNDERSTOOD)
                    if resp.status != 200:
                        sent = str((payload or {}).get("text") or "") or " ".join(str(x.get("transcription") or "") for x in (payload or {}).get("voiceSamples") or [])
                        code, said = _code_of(bytes(body)), message_of(bytes(body), (self.key() or "").strip(), sent)
                        self.log(f"Inworld {what}: HTTP {resp.status} after {time.monotonic() - started:.1f} s" + (f", code {code}" if code is not None else "") + (f": {said}" if said else "") + ".")
                        if what == "clone" and resp.status == 429:
                            self._clone_after = self.clock() + _retry_after(resp.headers.get("Retry-After"))
                        self._raise_for(resp.status, bytes(body), what)
                    return bytes(body)
        except asyncio.TimeoutError:
            raise VoiceEngineError(503, TIMED_OUT)
        except aiohttp.ClientError as e:
            self.log(f"Inworld {what}: couldn't reach it ({type(e).__name__}).")
            raise VoiceEngineError(503, UNREACHABLE)

    # ---- what the account has ----
    async def _look_account(self) -> None:
        """The account's own custom voices, by display name. Read at most every LIST_EVERY; a failed read keeps what was known and is tried again in a minute."""
        async with self._look_lock:
            if self.clock() < self._account_next:
                return
            found, token = {}, ""
            try:
                for _ in range(10):
                    body = await self._call("GET", "/voices/v1/voices?pageSize=200" + (f"&pageToken={quote(token, safe='')}" if token else ""), "voices", timeout=10)
                    d = json.loads(body)
                    for r in d.get("voices") or []:
                        vid, name = (r.get("voiceId"), r.get("displayName")) if isinstance(r, dict) else (None, None)
                        if isinstance(vid, str) and "__" in vid and isinstance(name, str) and r.get("source") != "SYSTEM":
                            found.setdefault(name, vid)
                    token = str(d.get("nextPageToken") or "")
                    if not token:
                        break
            except (VoiceEngineError, ValueError, TypeError, AttributeError, RecursionError):
                self._account_next = self.clock() + RETRY_SECONDS
                self._account_ok = False
                return
            self._account, self._account_ok, self._account_next = found, True, self.clock() + LIST_EVERY

    async def _account_voice(self, key: str) -> Optional[str]:
        if not key:
            return None
        await self._look_account()
        return self._account.get(key)

    async def _look_capacity(self, now: bool = False) -> None:
        """Is there room for another copy? Asked at most every CAPACITY_EVERY unless `now` (a clone was just refused)."""
        if not now and self.clock() < self._capacity_next:
            return
        self._capacity_next = self.clock() + CAPACITY_EVERY
        try:
            d = json.loads(await self._call("GET", "/voices/v1/voices:customVoiceCapacity", "capacity", timeout=10))
            used = int(d.get("usedCustomVoices") or 0)
            most = int(d["maxCustomVoices"]) if d.get("maxCustomVoices") is not None else None          # (absent: no limit)
        except (VoiceEngineError, ValueError, TypeError, AttributeError, RecursionError):
            self._capacity_ok = False
            self._capacity_next = self.clock() + RETRY_SECONDS
            return
        self._used, self._max, self._capacity_ok = used, most, True
        self._set_full(most is not None and used >= most)

    def _set_full(self, full: bool) -> None:
        if full != self.full:
            self.log("Inworld's voice copies are full: new voices speak in a stock voice until there is room." if full else "Inworld has room for voice copies again.")
            self._said.clear()
        self.full = full

    # ---- copies ----
    async def _clone(self, key: str, clip: bytes, words: str) -> str:
        sample = {"audioData": base64.b64encode(trim_sample(clip)).decode("ascii")}
        if words:
            sample["transcription"] = words
        digest = hashlib.sha256(clip).hexdigest()[:8]
        self._cloned_at = self.clock()
        body = await self._call("POST", "/voices/v1/voices:clone", "clone", {"displayName": f"multiproxy_{key}_{digest}"[:80], "languageCode": "auto", "voiceSamples": [sample]},
                                timeout=CLONE_TIMEOUT)
        try:
            voice_id = json.loads(body)["voice"]["voiceId"]
            if not isinstance(voice_id, str) or not voice_id:
                raise ValueError
        except (ValueError, KeyError, TypeError, RecursionError):
            raise VoiceEngineError(502, NOT_UNDERSTOOD)
        return voice_id

    async def _make_copy(self, key: str, clip: bytes, words: str) -> tuple:
        """(voice id, "") for a new copy of this sample, else (None, why not). Raises only for a key Inworld refuses or an account with no credits (no voice would work)."""
        digest = hashlib.sha256(clip).hexdigest()
        row = self._row(key)
        if row.get("refused") == digest:
            return None, "Inworld refused its sample"
        secs = sample_seconds(clip)
        if secs is not None and secs < CLONE_MIN_SECONDS:
            return None, "its sample is too short to copy"
        if not self.full and self.clock() < self._clone_after:
            return None, "Inworld asked for a wait before another copy"
        await self._look_capacity()
        if self.full:
            return None, "the account's voice copies are full"
        try:
            voice_id = await self._clone(key, clip, words)
        except VoiceEngineError as e:
            if e.message in (NO_CREDITS, KEY_REFUSED):
                raise
            if e.message == SAMPLE_REFUSED:
                await self._look_capacity(now=True)          # a full account answers with the same 400 as a bad sample
                if self.full:
                    return None, "the account's voice copies are full"
                self._put(key, {**row, "refused": digest})
                return None, "Inworld refused its sample (Couldn't copy sample)"
            if e.message == BUSY:
                return None, "Inworld asked for a wait before another copy"
            self._clone_after = max(self._clone_after, self.clock() + (CAPACITY_EVERY if e.message == READ_ONLY else RETRY_SECONDS))
            return None, e.message.partition(" · ")[0].lower()
        old = row.get("voiceId")          # (only MultiProxy's own copies are ever in the saved file)
        self._put(key, {"sha": digest, "voiceId": voice_id})
        self.copy_problem = ""
        if self._used is not None:
            self._used += 1
        self.log(f"Made an Inworld voice from the sample for {key}.")
        if old and old != voice_id:
            try:
                await self._call("DELETE", "/voices/v1/voices/" + old.replace("/", ""), "forget", timeout=20)          # (the clip changed: the old copy is not needed any more; a failure is not a problem)
                if self._used is not None:
                    self._used -= 1
            except VoiceEngineError:
                pass
        if self._max is not None and self._used is not None and self._used >= self._max:
            self._set_full(True)
        return voice_id, ""

    def _stock(self, key: str) -> str:
        try:
            gender = self.gender_fn(key)
        except Exception:                          # what MultiProxy knows of the speaker is never a reason to fail a line
            gender = None
        return stock_voice(key, gender)

    async def voice_for(self, voice: Optional[str], clip: Optional[bytes], words: str = "") -> str:
        """The Inworld voice id for this line: MultiProxy's copy of the sample, the account's own voice of that name, a new copy, and failing all of those an older copy or
        one of Inworld's stock voices."""
        name = voice_key(voice or "")
        if not clip:
            return await self._account_voice(name) or self._stock(name)
        key = name or "unnamed"
        digest = hashlib.sha256(clip).hexdigest()
        lock = self._locks.setdefault(key, asyncio.Lock())
        async with lock:
            have = self._copy_of(key, digest) or await self._account_voice(name)
            if have:
                return have
            row = self._row(key)
            older = None if row.get("setAside") else row.get("voiceId")
            voice_id, why = await self._make_copy(key, clip, words)
        if voice_id:
            return voice_id
        instead = older or self._stock(name)
        if (key, why) not in self._said:
            self._said.add((key, why))
            self.log(f"No new Inworld copy for {key} ({why}): speaking with " + ("its older copy." if older else f"Inworld's stock voice {instead}."))
        return instead

    async def copy_ahead(self, voices: list, busy: Callable[[], bool] = lambda: False) -> Optional[str]:
        """Copy the first of `voices` (in order) that has a sample and no voice in the account yet: one a minute at most, only while there is room, never while a line is being
        made. Nothing is ever deleted to make room. The voice copied, else None."""
        if not (self.key() or "").strip() or self._lines or busy():
            return None
        now = self.clock()
        if now < self._clone_after or now - self._cloned_at < AHEAD_EVERY or (self.full and now < self._capacity_next):
            return None
        clips = self.clips()
        for voice in voices:
            key = voice_key(voice or "")
            clip = clips.resolve(key, None) if clips is not None and key else None
            if not clip:
                continue
            digest, secs = hashlib.sha256(clip).hexdigest(), sample_seconds(clip)
            if self._copy_of(key, digest) or self._row(key).get("refused") == digest or (secs is not None and secs < CLONE_MIN_SECONDS):
                continue
            await self._look_account()
            if not self._account_ok:
                return None                     # (what the account already has is not known: no copy that might double one of its own)
            if key in self._account:
                continue
            await self._look_capacity()
            if not self._capacity_ok or self.full:
                return None
            async with self._locks.setdefault(key, asyncio.Lock()):
                if self._copy_of(key, digest) or self._lines or busy():
                    return None
                try:
                    words = clips.words_for(key) or ""
                except Exception:
                    words = ""
                try:
                    voice_id, _why = await self._make_copy(key, clip, words)
                except VoiceEngineError:
                    self._clone_after = self.clock() + CAPACITY_EVERY          # (a refused key or no credits: not asked again every minute)
                    return None
            return key if voice_id else None
        return None

    async def _speak_one(self, text: str, voice_id: str) -> bytes:
        body = await self._call("POST", "/tts/v1/voice", "line", {"text": text, "voiceId": voice_id, "modelId": self.model() or DEFAULT_TTS_MODEL,
                                                                "audioConfig": {"audioEncoding": "LINEAR16", "sampleRateHertz": RATE}})
        try:
            audio = base64.b64decode(json.loads(body)["audioContent"], validate=False)
            with wave.open(io.BytesIO(audio), "rb") as w:
                if w.getnframes() <= 0:
                    raise ValueError
        except (ValueError, KeyError, TypeError, RecursionError, wave.Error, EOFError):
            raise VoiceEngineError(502, NOTHING_BACK)
        return audio

    def _clip(self, voice: Optional[str], ref_wav: Optional[bytes]) -> tuple:
        """(the sample a line in `voice` is copied from, the words said in it)."""
        clips = self.clips()
        clip = clips.resolve(voice, ref_wav) if clips is not None else ref_wav          # the player's own clip for that voice, else the first one SkyrimNet sent (voice_clips.py)
        words = ""
        if clips is not None and clip:
            try:
                words = clips.words_for(voice) or ""
            except Exception:
                words = ""
        return clip, words

    async def _need_copy(self, voice: Optional[str], clip: Optional[bytes]) -> None:
        """A Quick Test line never copies a voice into the account."""
        if not clip:
            return
        name = voice_key(voice or "")
        if not (self._copy_of(name or "unnamed", hashlib.sha256(clip).hexdigest()) or await self._account_voice(name)):
            raise VoiceEngineError(409, NOT_COPIED)

    def _pieces(self, text: str, exact: Optional[dict]) -> list:
        """The texts to send for a line. VoiceEngineError when there is nothing to say."""
        if exact is not None:
            text = _tidy(_PIPE_TAG.sub("", str(exact.get("words") or "")))          # (already what Inworld is sent: only a code typed by hand goes)
            pieces = carry_instruction(split_text(text, CHUNK_UNITS - INSTRUCTION_MAX - 3))
        else:
            pieces = inworld_pieces(text, self.moods_fn())
        if not pieces:
            raise VoiceEngineError(400, "Nothing to speak · There's nothing to say in that line.")
        return pieces

    def says_nothing(self, text: str) -> bool:
        """A converted line with nothing for Inworld to say or sound."""
        return not inworld_pieces(text, self.moods_fn())

    def _stream_error(self, error, text: str) -> None:
        """The `{"error": ...}` line a stream can end in: the same plain words as a refused call."""
        error = error if isinstance(error, dict) else {}
        code = error.get("code") if isinstance(error.get("code"), int) and not isinstance(error.get("code"), bool) else None
        body = json.dumps({"code": code, "message": str(error.get("message") or "")}).encode("utf-8")
        said = message_of(body, (self.key() or "").strip(), text)
        self.log("Inworld line: the stream ended in an error" + (f", code {code}" if code is not None else "") + (f": {said}" if said else "") + ".")
        status = {5: 404, 7: 403, 8: 429, 16: 401}.get(code)          # (gRPC: not found, permission denied, resource exhausted, unauthenticated)
        if status is not None:
            self._raise_for(status, body, "line")
        raise VoiceEngineError(502, "Inworld line failed · Inworld couldn't make that line" + (f" (error `{code}`)." if code is not None else "."))

    def _stream_piece(self, line: bytes, text: str) -> Optional[tuple]:
        """(PCM, sample rate) from one line of the stream; None for a line with no sound in it."""
        try:
            d = json.loads(line)
            if not isinstance(d, dict):
                raise ValueError
            if "error" not in d:
                audio = base64.b64decode((d.get("result") or {}).get("audioContent") or "", validate=False)
                if not audio:
                    return None
                with wave.open(io.BytesIO(audio), "rb") as w:
                    if w.getsampwidth() != 2 or w.getnchannels() != 1:
                        raise ValueError
                    pcm, rate = w.readframes(w.getnframes()), w.getframerate()
                return (pcm, rate) if pcm else None
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError, wave.Error, EOFError):
            raise VoiceEngineError(502, NOT_UNDERSTOOD)
        self._stream_error(d["error"], text)

    async def _stream_one(self, text: str, voice_id: str, timeout: float):
        """One request to `voice:stream`: (PCM, rate) as each piece arrives. Refusals and troubles are `_call`'s; nothing is followed to another address or asked again."""
        payload = {"text": text, "voiceId": voice_id, "modelId": self.model() or DEFAULT_TTS_MODEL, "audioConfig": {"audioEncoding": "LINEAR16", "sampleRateHertz": RATE}}
        started = time.monotonic()
        got = False
        try:
            async with self._session(timeout=aiohttp.ClientTimeout(total=timeout * 3, sock_connect=15, sock_read=timeout)) as s:
                async with s.request("POST", self.base + "/tts/v1/voice:stream", data=json.dumps(payload), headers=self._headers(), allow_redirects=False) as resp:
                    if resp.status != 200:
                        body = bytes(await resp.content.read(65536))
                        inner = body
                        try:
                            d = json.loads(body)
                            if isinstance(d, dict) and isinstance(d.get("error"), dict):          # (the stream endpoint wraps its refusal in "error")
                                inner = json.dumps(d["error"]).encode("utf-8")
                        except (ValueError, RecursionError):
                            pass
                        code, said = _code_of(inner), message_of(inner, (self.key() or "").strip(), text)
                        self.log(f"Inworld line: HTTP {resp.status} after {time.monotonic() - started:.1f} s" + (f", code {code}" if code is not None else "") + (f": {said}" if said else "") + ".")
                        self._raise_for(resp.status, inner, "line")
                    buf, total = bytearray(), 0
                    async for chunk in resp.content.iter_any():          # (split by hand: one line of sound is longer than the reader's own line limit)
                        total += len(chunk)
                        if total > 40 * 1024 * 1024:
                            raise VoiceEngineError(502, NOT_UNDERSTOOD)
                        buf += chunk
                        while (at := buf.find(b"\n")) >= 0:
                            line, buf = bytes(buf[:at]).strip(), buf[at + 1:]
                            piece = self._stream_piece(line, text) if line else None
                            if piece:
                                got = True
                                yield piece
                    piece = self._stream_piece(bytes(buf).strip(), text) if buf.strip() else None
                    if piece:
                        got = True
                        yield piece
        except asyncio.TimeoutError:
            raise VoiceEngineError(503, TIMED_OUT)
        except aiohttp.ClientError as e:
            self.log(f"Inworld line: couldn't reach it ({type(e).__name__}).")
            raise VoiceEngineError(503, UNREACHABLE)
        if not got:
            raise VoiceEngineError(502, NOTHING_BACK)

    async def stream(self, text: str, *, voice: Optional[str] = None, exact: Optional[dict] = None, test: bool = False, timeout: float = CALL_TIMEOUT):
        """A line as Inworld makes it: (PCM, rate) pieces. The same voice copies, moods, tags and troubles as `synthesize`. A long line's parts are asked for one after
        another. Closing the generator early (a hang-up) ends the request."""
        if not (self.key() or "").strip():
            raise VoiceEngineError(503, NO_KEY)
        began = time.monotonic()

        def note(ok: bool) -> None:
            if ok:
                self.problem = ""
            if not test:
                self.last_line = {"at": self.clock(), "took": round(time.monotonic() - began, 1), "ok": ok}

        clip, words = self._clip(voice, None)
        if test:
            await self._need_copy(voice, clip)
        self._lines += 1
        try:
            pieces = self._pieces(text, exact)
            voice_id = await self.voice_for(voice, clip, words)
            recopied = False
            sound = False
            for piece in pieces:
                while True:
                    try:
                        async with contextlib.aclosing(self._stream_one(piece, voice_id, timeout)) as parts:
                            async for part in parts:
                                sound = True
                                yield part
                        break
                    except VoiceEngineError as e:
                        if e.message != VOICE_MISSING or not clip or test or sound or recopied:
                            raise
                        recopied = True
                        self.forget(voice)                       # (a clone that was removed in the Portal: made again, once; Inworld made no sound for it)
                        voice_id = await self.voice_for(voice, clip, words)
        except VoiceEngineError:
            note(False)
            raise
        else:
            note(True)
        finally:
            self._lines = max(0, self._lines - 1)

    async def synthesize(self, text: str, ref_wav: Optional[bytes] = None, *, temperature=None, seed=None, top_p=None, busy_timeout_ms=None, timeout: float = 60,
                         voice: Optional[str] = None, guidance_scale=None, exact: Optional[dict] = None, test: bool = False) -> SpeechResult:
        if not (self.key() or "").strip():
            raise VoiceEngineError(503, NO_KEY)
        began = time.monotonic()
        clip, words = self._clip(voice, ref_wav)
        if test:
            await self._need_copy(voice, clip)
        self._lines += 1
        try:
            pieces = self._pieces(text, exact)
            voice_id = await self.voice_for(voice, clip, words)
            try:
                parts = [await self._speak_one(p, voice_id) for p in pieces]
            except VoiceEngineError as e:
                if e.message != VOICE_MISSING or not clip or test:
                    raise
                self.forget(voice)                       # (a clone that was removed in the Portal: made again, once)
                voice_id = await self.voice_for(voice, clip, words)
                parts = [await self._speak_one(p, voice_id) for p in pieces]
        except VoiceEngineError:
            if not test:
                self.last_line = {"at": self.clock(), "took": round(time.monotonic() - began, 1), "ok": False}
            raise
        finally:
            self._lines = max(0, self._lines - 1)
        wav = await asyncio.to_thread(join_wavs, parts)
        took = (time.monotonic() - began) * 1000
        self.problem = ""
        if not test:
            self.last_line = {"at": self.clock(), "took": round(took / 1000, 1), "ok": True}
        audio_ms = None
        secs = sample_seconds(wav)
        if secs is not None:
            audio_ms = secs * 1000
        return SpeechResult(wav=wav, wall_ms=took, audio_ms=audio_ms, rtf=(took / audio_ms) if audio_ms else None)

    # ---- the card ----
    async def voices(self) -> dict:
        """What the key can see: {"ok": bool, "count": n, "names": [first few], "error": plain reason}. One read, nothing is made or changed."""
        if not (self.key() or "").strip():
            return {"ok": False, "count": 0, "names": [], "error": NO_KEY}
        try:
            body = await self._call("GET", "/voices/v1/voices?pageSize=200", "voices", timeout=15)
            rows = json.loads(body).get("voices") or []
        except VoiceEngineError as e:
            return {"ok": False, "count": 0, "names": [], "error": e.message}
        except (ValueError, AttributeError, RecursionError):
            return {"ok": False, "count": 0, "names": [], "error": NOT_UNDERSTOOD}
        await self._look_capacity(now=True)          # (free, and the card then says whether there is room)
        names = [str(r.get("displayName") or r.get("voiceId")) for r in rows if isinstance(r, dict)]
        return {"ok": True, "count": len(names), "names": names[:12], "error": ""}
