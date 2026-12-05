"""Inworld as a cloud voice for the Voice tab (2026-11-23): lines made by Inworld's text to speech, with the voice SkyrimNet registered cloned once.

NOT `voice_inworld.py` (that is the door SkyrimNet's own Inworld engine talks to, with Breeze behind it, and it is untouched). This one is the other direction: MultiProxy is the
client and Inworld makes the sound. It looks like the other engines to `voice_service.VoiceService` (`status()`, `synthesize()`, `line_slots()`, `waiting_fn`,
`not_ready_message()`), so the line queue, the clip store (`voice_clips.py`), Quick Test and the Voice tab's test work as they do for a local voice. It needs no local engine and
no graphics memory.

Public docs (docs.inworld.ai, read 2026-11-23): `POST /tts/v1/voice` (`text` up to 2,000 UTF-16 units, `voiceId`, `modelId` `inworld-tts-2` or `inworld-tts-2-flash`, `audioConfig`
`LINEAR16` = a WAV with its header, answer `{"audioContent": <base64>}`), `GET /voices/v1/voices` (read access), `POST /voices/v1/voices:clone` (`displayName`, `languageCode`,
`voiceSamples: [{audioData, transcription?}]`, 10 to 30 s works best, WRITE access else HTTP 403 code 7, answer `voice.voiceId` = `<workspace>__<name>`), `DELETE
/voices/v1/voices/{voiceId}` (write access). Authorization is `Basic <key>` with the key exactly as the Portal shows it.

A voice is cloned once per sample: the clone's id is kept in `inworld_voices.json` in the settings folder (voice name -> checksum of the clip, id). A changed clip is cloned again
and the old clone is deleted (best effort). The 2,000-unit limit is met by splitting a long line at sentence ends. The streaming form (`voice:stream`) is not used: a line is
whole before SkyrimNet gets it, as for every other voice, and a stream would not start playing sooner.

Never logged: the key, the text of a line, the sample, anything Inworld says back (its message can repeat a line); only statuses and plain reasons.
"""
import asyncio
import base64
import hashlib
import io
import json
import re
import time
import wave
from pathlib import Path
from typing import Callable, Optional

import aiohttp

import https_only
from voice_clips import voice_key
from voice_engine import SpeechResult, VoiceEngineError
import readable_json

BASE = "https://api.inworld.ai"
MODEL_KEY = "inworld"                           # the `model` the status reports (the line queue and the language checks look it up: it is not a local voice model)
DEFAULT_VOICE = "Ashley"                        # a voice of Inworld's own, for a line that comes with no sample (the name the docs use in their example)
DEFAULT_TTS_MODEL = "inworld-tts-2"
RATE = 24000
LIMIT_UNITS = 2000                              # UTF-16 code units a request takes
CHUNK_UNITS = 1900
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


def utf16_units(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def split_text(text: str, limit: int = CHUNK_UNITS) -> list:
    """The text in pieces of at most `limit` UTF-16 units, cut at sentence ends (then at spaces, then anywhere for a word that long)."""
    text = (text or "").strip()
    if utf16_units(text) <= limit:
        return [text] if text else []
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
    return [p for p in pieces if p]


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


def _code_of(body: bytes) -> Optional[int]:
    """The gRPC-style `code` in an Inworld error body ({"code": 7, "message": ...}), or None."""
    try:
        d = json.loads(body)
    except (ValueError, RecursionError):
        return None
    c = d.get("code") if isinstance(d, dict) else None
    return c if isinstance(c, int) and not isinstance(c, bool) else None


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
        return {"state": "ready", "label": label, "detail": self.problem, "ready": True, "installed": True, "model": MODEL_KEY, "modelName": "Inworld voice",
                "linesWaiting": waiting, "pc": None, "cloud": "inworld"}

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
        else:
            d.pop(voice_key(voice or ""), None)
        self._save(d)

    def has_copy(self, voice: Optional[str], clip: bytes) -> bool:
        """Inworld already has a copy of exactly this sample for this voice, so a line in it makes no new one."""
        row = self._load().get(voice_key(voice or "") or "unnamed")
        return isinstance(row, dict) and row.get("sha") == hashlib.sha256(clip).hexdigest() and isinstance(row.get("voiceId"), str)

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
                        self.log(f"Inworld {what}: HTTP {resp.status} after {time.monotonic() - started:.1f} s" + (f", code {_code_of(bytes(body))}" if _code_of(bytes(body)) is not None else "") + ".")
                        self._raise_for(resp.status, bytes(body), what)
                    return bytes(body)
        except asyncio.TimeoutError:
            raise VoiceEngineError(503, TIMED_OUT)
        except aiohttp.ClientError as e:
            self.log(f"Inworld {what}: couldn't reach it ({type(e).__name__}).")
            raise VoiceEngineError(503, UNREACHABLE)

    async def _clone(self, key: str, clip: bytes, words: str) -> str:
        secs = sample_seconds(clip)
        if secs is not None and secs < CLONE_MIN_SECONDS:
            raise VoiceEngineError(400, SAMPLE_TOO_SHORT)
        sample = {"audioData": base64.b64encode(trim_sample(clip)).decode("ascii")}
        if words:
            sample["transcription"] = words
        digest = hashlib.sha256(clip).hexdigest()[:8]
        body = await self._call("POST", "/voices/v1/voices:clone", "clone", {"displayName": f"multiproxy_{key}_{digest}"[:80], "languageCode": "auto", "voiceSamples": [sample]})
        try:
            voice_id = json.loads(body)["voice"]["voiceId"]
            if not isinstance(voice_id, str) or not voice_id:
                raise ValueError
        except (ValueError, KeyError, TypeError, RecursionError):
            raise VoiceEngineError(502, NOT_UNDERSTOOD)
        return voice_id

    async def voice_for(self, voice: Optional[str], clip: Optional[bytes], words: str = "") -> str:
        """The Inworld voice id for this line: the clone of the sample (made once per sample), else Inworld's own default voice."""
        if not clip:
            return DEFAULT_VOICE
        key = voice_key(voice or "") or "unnamed"
        digest = hashlib.sha256(clip).hexdigest()
        lock = self._locks.setdefault(key, asyncio.Lock())
        async with lock:
            saved = self._load()
            row = saved.get(key)
            if isinstance(row, dict) and row.get("sha") == digest and isinstance(row.get("voiceId"), str):
                return row["voiceId"]
            voice_id = await self._clone(key, clip, words)
            old = row.get("voiceId") if isinstance(row, dict) else None
            saved[key] = {"sha": digest, "voiceId": voice_id}
            self._save(saved)
            self.log(f"Made an Inworld voice from the sample for {key}.")
        if old and old != voice_id:
            try:
                await self._call("DELETE", "/voices/v1/voices/" + old.replace("/", ""), "forget", timeout=20)          # (the clip changed: the old copy is not needed any more; a failure is not a problem)
            except VoiceEngineError:
                pass
        return voice_id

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

    async def synthesize(self, text: str, ref_wav: Optional[bytes] = None, *, temperature=None, seed=None, top_p=None, busy_timeout_ms=None, timeout: float = 60,
                         voice: Optional[str] = None, guidance_scale=None, exact: Optional[dict] = None, test: bool = False) -> SpeechResult:
        if not (self.key() or "").strip():
            raise VoiceEngineError(503, NO_KEY)
        began = time.monotonic()
        clips = self.clips()
        clip = clips.resolve(voice, ref_wav) if clips is not None else ref_wav          # the player's own clip for that voice, else the first one SkyrimNet sent (voice_clips.py)
        words = ""
        if clips is not None and clip:
            try:
                words = clips.words_for(voice) or ""
            except Exception:
                words = ""
        if exact is not None:
            text = str(exact.get("words") or "")
        if test and clip and not self.has_copy(voice, clip):          # a Quick Test line never copies a voice into the account
            raise VoiceEngineError(409, NOT_COPIED)
        try:
            pieces = split_text(text)
            if not pieces:
                raise VoiceEngineError(400, "Nothing to speak · There's nothing to say in that line.")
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
        names = [str(r.get("displayName") or r.get("voiceId")) for r in rows if isinstance(r, dict)]
        return {"ok": True, "count": len(names), "names": names[:12], "error": ""}
