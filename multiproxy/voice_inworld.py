"""The Inworld-style door for Breeze (streaming voice, part 1; design/streaming-voice-plan.md).

SkyrimNet's **Inworld** voice engine already streams. This module answers the calls it makes, exactly as recorded in `design/inworld-capture-2026-11-23.txt`, and relays Breeze's
streamed audio through them, so a line starts to be heard while it is still being made. The existing OpenAI-style door (`voice_service.py`) is untouched.

  GET    /voices/v1/voices             `{"voices": [...]}`: every clip voice on the device that runs the voice as one of the provider's own (`source` SYSTEM, voiceId = its
                                       name, e.g. `vp_11_allison`), and the clones (`source` IVC). SkyrimNet asks it before it uses a voice it treats as the provider's own.
  GET    /voices/v1/voices/<id>        200 with the voice, or 404 (SkyrimNet asks before it clones)
  DELETE /voices/v1/voices/<id>        forgets a voice
  POST   /voices/v1/voices:clone       registers a voice: the existing registration plus the existing transcription of the clip (so Breeze has the words); id `23__<name>`
  POST   /tts/v1/voice                 one whole answer: `{"audioContent": <base64 WAV>, "usage": {...}}`
  POST   /tts/v1/voice:stream          newline-delimited JSON, one `{"result": {...}}` per chunk, a WAV header in every chunk (what Inworld's own LINEAR16 stream does)

What these routes require: the request is from this device (`local_guard.py` checks Host and Origin first; no `Access-Control-*` header is ever sent) and carries an `Authorization`
header with ANY text (SkyrimNet sends `authorization: <its Inworld key>`; the capture tool masks the value, so the scheme is not recorded). Off by default: the door answers only
when `engine.inworld_door` is on (part 2 adds the Voice tab choice), only for Breeze, and only when the voice runs on this device (a Courier relay is part 3).

Lines: one at a time, in the order they arrived (the service's own `LineQueue`), at most `MAX_WAITING` standing in the line, a line that waited past the service's stale limit gets a
clean error instead of being played late, a hang-up stops its generation (and the engine's turn goes to the next line at once). Nothing is ever retried once a line has started to
speak: it would say the dialogue twice. Never logs a line's text, a key or a sample.
"""
import asyncio
import collections
import contextlib
import base64
import binascii
import io
import json
import struct
import time
import wave
from array import array
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

from lipsync_estimate import MouthShaper
from voice_clips import voice_key
from voice_engine import (LINE_FAILED, NEEDS_WORDS, SRC_RATE, STREAMING_VOICES, WORDS_HEADER, WORDS_NOTE, EngineBusy, NeedsWords, VoiceEngineError,
                          engine_pieces, stream_rate_of)
from voice_service import ENROLL_MAX_BYTES, GAME_SOUND_MAX_BYTES, STALE, Job, convert_for, count_words, has_words, line_reason, voice_line_row
import voice_backups
import voice_inworld_cloud

DEFAULT_RATE = 48000              # when a request names no rate
VOICE_PREFIX = "23__"             # SkyrimNet asks for `23__<name>` after it cloned `<name>`
MODEL_ID = "inworld-tts-2"        # echoed back, as Inworld does
MAX_WAITING = 8                   # lines standing in the line for the engine (SkyrimNet keeps up to 4 buffers per actor in flight: config/Inworld.yaml `max_buffers_per_actor`); more get a clean "too many" at once instead of waiting to go stale
CLONE_MAX_BODY = ENROLL_MAX_BYTES * 2          # the clip is base64 inside JSON
WORDS_WAIT_SECONDS = 60.0         # the longest a clone waits for the words of its clip
SLICE_SECONDS = 0.25              # the most sound in one line of the stream
CONSUMER_STALL_SECONDS = 20.0     # a line whose reader stopped reading is given up on after this long
ENGINE_TIMEOUT_SECONDS = 120.0    # the longest one line may take in all
RESTART_GAP_SECONDS = 60.0        # a dead engine is started again at most this often
# The start cushion (2026-12-03, "Streaming voice never runs dry mid-line"): the first sound of a streamed line is held back until enough is ready that playback won't run out
# before the next piece arrives, at the rate this line is coming in. See StartCushion.
CUSHION_FIRST_SECONDS = 0.75      # with only one piece in, the rate isn't known yet: a first piece at least this long goes out at once, a shorter one waits for the second
CUSHION_MARGIN_SECONDS = 0.1      # added to the longest wait between two pieces seen so far (network and engine jitter)
CUSHION_MAX_SECONDS = 1.5         # the first sound goes with the first piece that arrives this long (or more) after the first piece
CHARS_PER_SPEECH_SECOND = 14.0    # a rough length of the line from its characters (test30 lines: 14 to 24 characters a second; the low end gives the longer, safer guess)
NAMES_FRESH_SECONDS = 30.0        # the voice list (clip names) is asked again after this long (SkyrimNet asks for it once per voice it looks up)
NAMES_WAIT_SECONDS = 5.0          # the longest the list waits for the device that runs the voice
TELL_GAP_SECONDS = 60.0           # a repeated refusal is logged once a minute at most
DRAIN_WAIT_SECONDS = 5.0          # a finished line's log waits this long at most for the stream's reader to send what is left (the gap count ends there)
HEARD_GAP_SECONDS = 0.15        # a gap counts only from this long (2026-12-04): the director heard none of the ~0.1 s gaps the old 10 ms threshold counted on most streamed lines
LIPSYNC_MODE = "estimated"        # ONE place to change the mouth data: "estimated" (shaped from the words and the sound, lipsync_estimate.py), "flat" (one silence span per chunk), "empty" or "none" (see lipsync_for)

# What a person can be told (quoted in the handoff; the design side sends them through a Gemini pass).
NO_KEY = "SkyrimNet key needed · SkyrimNet sent no key. Enter any text in its API key box for the Inworld engine."
DOOR_OFF = "Streaming voice off · Streaming voice isn't turned on in MultiProxy."
NOT_BREEZE = "Works with Breeze and Fish Audio only · Choose **Breeze** or **Fish Audio** in the Voice tab."
ELSEWHERE = "Can't reach Breeze PC · MultiProxy can't reach the PC running Breeze. Check it's on, or use SkyrimNet's OpenAI-Compatible engine."
OLD_COURIER = "Courier can't stream yet · Courier on the Breeze PC is older and can't stream yet. Update it, or use OpenAI-Compatible in SkyrimNet."
NOT_RUNNING = "Breeze not running · Press Start in MultiProxy."
RESTARTING = "Breeze restarting · Breeze stopped and MultiProxy is starting it again. Try the line again in a moment."
STARTING = "Voice still starting · Try again."
TOO_MANY = "Voice queue full · Too many lines are waiting for the voice, so this one was dropped."
NO_WORDS = "Clip words missing · Couldn't read words in `{voice}`'s clip for Breeze. Add a clear clip or type its words on the **Voice** page."
NO_VOICE = "Voice not registered · That voice isn't registered yet—SkyrimNet will clone it first."
BAD_REQUEST = "Couldn't read request · MultiProxy couldn't read that request."
NO_CLIP = "Voice sample missing · The clone request included no voice sample."


# ---------------------------------------------------------------------------------------------------------------------------------
# Sound helpers (pure Python: no new download)
# ---------------------------------------------------------------------------------------------------------------------------------
def wav_chunk(pcm: bytes, rate: int) -> bytes:
    """A complete mono 16-bit WAV (header and all) around `pcm`: Inworld's LINEAR16 stream carries a header in every chunk."""
    return b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16) + b"data" + struct.pack("<I", len(pcm)) + pcm


class Resampler:
    """Linear interpolation from one rate to another, continuous across chunks: the position and the samples not yet used are carried, so no click and no drift at a chunk edge."""

    def __init__(self, src: int = SRC_RATE, dst: int = DEFAULT_RATE):
        self.step = src / dst
        self.pos = 0.0                        # next output position, in input samples counted from the first one still in `buf`
        self.buf = array("h")

    def feed(self, pcm: bytes) -> bytes:
        if self.step == 1.0:
            return pcm
        new = array("h")
        new.frombytes(pcm[: len(pcm) // 2 * 2])
        if struct.pack("=H", 1) != struct.pack("<H", 1):
            new.byteswap()
        buf, pos, step = self.buf, self.pos, self.step
        buf.extend(new)
        limit = len(buf) - 1
        out = array("h")
        add = out.append
        while pos < limit:
            i = int(pos)
            a = buf[i]
            add(int(a + (buf[i + 1] - a) * (pos - i) + 0.5) if a <= buf[i + 1] else int(a + (buf[i + 1] - a) * (pos - i) - 0.5))
            pos += step
        drop = int(pos)
        del buf[:drop]
        self.pos = pos - drop
        if struct.pack("=H", 1) != struct.pack("<H", 1):
            out.byteswap()
        return out.tobytes()


def lipsync_for(start_s: float, dur_s: float, pcm: bytes = b"", rate: int = DEFAULT_RATE, shaper: Optional[MouthShaper] = None) -> Optional[dict]:
    """The mouth data for one chunk (`timestampInfo`), in the one place to change: `estimated` shapes it from the line's words and this chunk's sound (lipsync_estimate.py), `flat` is
    one silence span (`sil`) covering the chunk, `empty` an empty list. None means "send no timestampInfo"."""
    if LIPSYNC_MODE == "none":
        return None
    if LIPSYNC_MODE == "empty":
        return {"lipsyncAlignment": {"visemes": [], "visemeStartTimeSeconds": [], "visemeEndTimeSeconds": []}}
    if LIPSYNC_MODE == "estimated" and shaper is not None and pcm:
        try:
            return {"lipsyncAlignment": shaper.chunk(pcm, rate, start_s)}
        except Exception:                                    # mouths are never worth a lost line: fall back to the flat data
            pass
    return {"lipsyncAlignment": {"visemes": ["sil"], "visemeStartTimeSeconds": [round(start_s, 4)], "visemeEndTimeSeconds": [round(start_s + dur_s, 4)]}}


class DryWatch:
    """Would the listener's sound have run out? Playback is taken to start when the first piece leaves MultiProxy (after the start cushion) and to play every piece straight after
    the one before; a piece that leaves after the sound sent so far has finished playing is a short gap. Times are the moments the pieces are handed to SkyrimNet's connection
    (the stream's reader, `Line.left_now`), lengths their seconds of sound."""

    def __init__(self):
        self.play_end: Optional[float] = None
        self.times = 0
        self.seconds = 0.0

    def sent(self, at: float, dur: float) -> None:
        if self.play_end is None:
            self.play_end = at
        elif at - self.play_end >= HEARD_GAP_SECONDS - 1e-9:          # (the tiny margin: a gap of exactly 0.15 s computed from sums is counted)
            self.times += 1
            self.seconds += at - self.play_end
        self.play_end = max(self.play_end, at) + dur

    def note(self) -> str:
        """For the voice line: "with 2 short gaps, 0.3 s in all"; "" when there were none."""
        if not self.times:
            return ""
        return f"with {self.times} short gap{'s' if self.times != 1 else ''}, {self.seconds:.1f} s in all"


class StartCushion:
    """When to let a streamed line's first sound go (`arrived` for every engine piece, True = let everything held go now, and every piece after it at once).

    Before the second piece the rate is unknown: a first piece of at least CUSHION_FIRST_SECONDS goes at once, a shorter one waits. After that the sound held must cover the longest
    wait between two pieces seen so far (plus a margin) and, when the engine makes sound slower than it plays, the shortfall over the rest of the line (its length guessed from its
    characters). Not held past the first piece that arrives CUSHION_MAX_SECONDS or more after the first one."""

    def __init__(self, chars: int):
        self.expected = chars / CHARS_PER_SPEECH_SECOND
        self.first_at: Optional[float] = None
        self.last_at: Optional[float] = None
        self.first_dur = 0.0
        self.got = 0.0
        self.pieces = 0
        self.longest_gap = 0.0
        self.released = False

    def need(self, now: float) -> float:
        """Seconds of sound to hold before the first sound goes."""
        if self.pieces < 2:
            return CUSHION_FIRST_SECONDS
        made = self.got - self.first_dur
        took = max(1e-3, now - self.first_at)
        rate = made / took                                   # seconds of sound made per second, after the first piece
        need = self.longest_gap + CUSHION_MARGIN_SECONDS
        if rate < 1.0:
            left = max(0.0, self.expected - self.got)
            need += left * (1.0 - rate) / max(rate, 0.05)
        return need

    def arrived(self, now: float, dur: float) -> bool:
        if self.first_at is None:
            self.first_at, self.first_dur = now, dur
        else:
            self.longest_gap = max(self.longest_gap, now - self.last_at)
        self.last_at = now
        self.got += dur
        self.pieces += 1
        if not self.released and (self.got >= self.need(now) or now - self.first_at >= CUSHION_MAX_SECONDS):
            self.released = True
        return self.released


def error_body(message: str, code: int = 13) -> dict:
    return {"code": code, "message": message, "details": []}


def error_response(message: str, status: int, code: int = 13) -> JSONResponse:
    return JSONResponse(error_body(message, code), status_code=status)


# ---------------------------------------------------------------------------------------------------------------------------------
# One line
# ---------------------------------------------------------------------------------------------------------------------------------
class Line:
    """A line being made: a task that waits its turn, asks the engine, and puts finished NDJSON pieces on a small queue. Items: ("audio", bytes), ("end", None) or ("error", (status, message))."""

    def __init__(self, door: "InworldDoor", text: str, key: str, rate: int, wants_lip: bool, stream: bool = True):
        self.door, self.text, self.key, self.rate, self.wants_lip = door, text, key, rate, wants_lip
        self.stream = stream                   # False: the whole-answer route (/tts/v1/voice), made the same way but handed over in one piece
        self.arrived = time.time()
        self.q: asyncio.Queue = asyncio.Queue(maxsize=4)
        self.task: Optional[asyncio.Task] = None
        self.first_audio: Optional[float] = None
        self.waited: Optional[float] = None          # seconds in the voice queue before its turn (None: never got it)
        self.turn_at: Optional[float] = None
        self.words_note = ""                   # what the words-of-the-clip step did ("remembered", "worked out in N s"), from the device that made the line
        self.sent_seconds = 0.0
        self.spoke = False                     # something was already handed on: from here on nothing is retried
        self.error = ""
        self.hung_up = False
        self.slice_bytes = max(2, int(rate * SLICE_SECONDS) * 2)
        self.shaper = MouthShaper(text) if wants_lip and LIPSYNC_MODE == "estimated" else None
        self.cushion = StartCushion(len(text)) if stream else None          # the whole-answer route hands everything over at the end anyway
        self.held = bytearray()                # sound made but held back by the start cushion
        self.dry = DryWatch()
        self.to_leave: collections.deque = collections.deque()          # seconds of sound of each piece put on the queue and not yet handed to SkyrimNet's connection
        self.left = asyncio.Event()                                     # the stream's reader is done (sent everything, or stopped)
        self.words = count_words(text)          # (for the line's record: the number only, never the words)
        self.reason = ""                       # why it was not made (voice_service.LINE_REASONS)
        self.new_voice: Optional[bool] = None
        self.heard = text                      # the words as SkyrimNet sent them (set by the door), for Quick Test's Recent lines
        self.spoken_by = ""                    # with voice backups: the place that made it, and why the first one did not
        self.spoken_why = ""
        self.cloud = door.cloud()              # Inworld's own cloud voice, when it is the voice as the line arrives (a line never switches once it is being made)
        self.kept = bytearray() if getattr(door.service, "on_game_sound", None) is not None else None          # the line's sound for Recent lines (memory only, capped)

    def start(self) -> None:
        self.task = asyncio.ensure_future(self._run())

    def cancel(self) -> None:
        if self.task is not None and not self.task.done():
            self.task.cancel()

    async def _put(self, item) -> None:
        try:
            await asyncio.wait_for(self.q.put(item), CONSUMER_STALL_SECONDS)
        except asyncio.TimeoutError:
            raise asyncio.CancelledError()          # nobody is reading this line any more

    def _line_piece(self, pcm: bytes, first: bool) -> bytes:
        dur = len(pcm) / 2 / self.rate
        result = {"audioContent": base64.b64encode(wav_chunk(pcm, self.rate)).decode("ascii"),
                  "usage": {"processedCharactersCount": len(self.text) if first else 0, "modelId": MODEL_ID}}
        if self.wants_lip:
            info = lipsync_for(self.sent_seconds, dur, pcm, self.rate, self.shaper)
            if info is not None:
                result["timestampInfo"] = info
        self.sent_seconds += dur
        return (json.dumps({"result": result}) + "\n").encode("utf-8")

    async def _run(self) -> None:
        door, service = self.door, self.door.service
        got_turn = False
        job = Job(event_id="inworld", text="", arrived=self.arrived)
        getattr(service, "on_talk", lambda: None)()
        began = getattr(service, "line_began", None)
        if began is not None:
            began(id(self), self.arrived, self.text)          # "Why is it quiet?": a game line is in progress (quiet_line.py)
        try:
            try:
                await service._wait_for_words(job, self.key)             # a voice whose words are being worked out waits for them; one that has none is refused at once
                service.sync_slots()
                await service.queue.turn(service.stale_after, self.arrived + job.pause)
                got_turn = True
                self.turn_at = time.time()
                self.waited = max(0.0, self.turn_at - self.arrived - job.pause)
                self.new_voice = service.is_new_voice(self.key) if hasattr(service, "is_new_voice") else None
                left = service.stale_after - (time.time() - self.arrived - job.pause)
                if self.cloud.says_nothing(self.text) if self.cloud is not None else not has_words(self.text):
                    await self._silence()
                    return
                service.note_game_voice(self.key)
                strength = service.strength_of(self.text, self.arrived) if hasattr(service, "strength_of") else None          # the speaker's own emotion strength, else Everyone's
                if getattr(service, "covered", lambda: False)():
                    await self._speak_covered(strength, left)
                else:
                    await self._speak_stream(strength, left)
                if self.cloud is None and getattr(service, "prep", None) is not None: service.prep.note_spoken(self.key, None)          # (the engine prepared this voice's clip: the same clip and words as a standard line, so the same prepared voice)
                await self._put(("end", None))
            except asyncio.CancelledError:
                self.hung_up = True
                raise
            except EngineBusy as e:
                self.reason = line_reason(e.message, e)
                await self._fail(503, STALE)
            except VoiceEngineError as e:
                self.reason = line_reason(e.message, e)
                if isinstance(e, NeedsWords) or e.message == NEEDS_WORDS:                   # the words of this voice's clip were never found: a clear message, never a line in a wrong voice
                    await self._fail(400, NO_WORDS.format(voice=self.key))
                    return
                if self.cloud is None:
                    door.maybe_restart(e)
                await self._fail(e.status if 400 <= e.status < 600 else 502, RESTARTING if door.restarting and self.cloud is None else (e.message or LINE_FAILED))
            except Exception as e:                              # never let a line vanish without its caller hearing why
                service.log(f"Streaming voice line failed: {e.__class__.__name__}")
                self.reason = "other"
                await self._fail(502, LINE_FAILED)
        finally:
            if got_turn:
                service.queue.release()
            getattr(service, "on_talk", lambda: None)()          # (quiet is counted from the end of the line)
            ended = getattr(service, "line_ended", None)
            if ended is not None:
                ended(id(self))
            door.lines.discard(self)
            if not self.hung_up and hasattr(service, "tell_spoken"):
                service.tell_spoken(self.spoken_by, self.spoken_why, time.time() - self.arrived, self.waited, self.error)
            if self.stream and self.spoke and not self.hung_up:          # the gap count ends when the last piece has really left: wait for the reader (never for long)
                try:
                    await asyncio.wait_for(self.left.wait(), DRAIN_WAIT_SECONDS)
                except (asyncio.TimeoutError, asyncio.CancelledError):
                    pass
            self._log_end()
            self._record()
            if not self.error and not self.hung_up and self.spoke and hasattr(service, "game_sound"):
                service.game_sound(self.heard, self.key, wav_chunk(bytes(self.kept), self.rate) if self.kept else None, getattr(self, "who", None))

    async def _speak_stream(self, strength, left: float) -> None:
        """The line from the first place's voice (a device's engine, or Inworld's cloud), handed on as it is made."""
        if self.cloud is not None:
            async with contextlib.aclosing(self.cloud.stream(self.text, voice=self.key, timeout=ENGINE_TIMEOUT_SECONDS)) as pieces:
                await self._hand_on(pieces)
            return
        async with self.door.runner.open_speech(self.text, None, voice=self.key, busy_timeout_ms=int(max(1, left) * 1000), timeout=ENGINE_TIMEOUT_SECONDS, stream=True,
                                                **({"guidance_scale": strength} if strength is not None else {})) as r:
            try:
                self.words_note = (getattr(r, "headers", None) or {}).get(WORDS_HEADER) or WORDS_NOTE.get()          # (relayed: the Courier's header; this device: set in this task)
            except Exception:
                pass
            await self._hand_on(engine_pieces(r, stream_rate_of(self.door.service.engine.status().get("model"))))          # (the engine does not say its pieces' rate: Fish's are 44.1 kHz, Breeze's 24)

    async def _hand_on(self, pieces) -> None:
        """(PCM, rate) pieces as they are made -> SkyrimNet's rate, through the start cushion."""
        resampler: Optional[Resampler] = None
        async for pcm, rate in pieces:
            if resampler is None:
                resampler = Resampler(rate, self.rate)
            out = await asyncio.to_thread(resampler.feed, pcm) if len(pcm) > 9600 else resampler.feed(pcm)
            if not out:
                continue
            self.held += out
            if self.cushion is None or self.cushion.arrived(time.time(), len(out) / 2 / self.rate):
                await self._flush()
        await self._flush()                                            # a line that ended inside the cushion: all of it now

    async def _speak_covered(self, strength, left: float) -> None:
        """With voice backups: stream from the first place while it can; when it can't start the line, a backup makes it whole. Once a line is playing it never switches."""
        service = self.door.service
        backups = service.backups
        first = backups.chain()[0]
        tried: tuple = ()
        if (first == voice_backups.CLOUD) == (self.cloud is not None) and backups.pick() == first and self.door.first_refusal() is None:
            self.spoken_by = first
            stream = asyncio.ensure_future(self._speak_stream(strength, left))
            try:
                limit = voice_backups.LINE_DEADLINE - voice_backups.RESERVE_SECONDS - (time.time() - self.arrived)
                done, _ = await asyncio.wait({stream}, timeout=max(voice_backups.MIN_ATTEMPT, limit))
                if not done and not self.spoke and not self.held:
                    free = getattr(self.door.runner, "free_after_timeout", None) if self.cloud is None else None
                    if free is not None:
                        free(self.key)
                    backups.failed(first, "took too long")
                    if self.cloud is not None:          # a paid line is never asked of Inworld twice
                        tried = (first,)
                        if backups.pick(tried) is None:
                            raise VoiceEngineError(503, voice_inworld_cloud.TIMED_OUT)
                else:
                    try:
                        await stream
                        backups.worked(first)
                        self.spoken_by = first
                        return
                    except VoiceEngineError as e:
                        if self.spoke or self.held or not voice_backups.place_failure(e):
                            raise
                        backups.failed(first, str(e.message).split(" · ")[0].replace("`", "").lower())
                        if self.cloud is not None:
                            tried = (first,)
                            if backups.pick(tried) is None:
                                raise
            finally:
                if not stream.done():
                    stream.cancel()
                    await asyncio.gather(stream, return_exceptions=True)
        def asking(place, why):          # kept as each place is asked, so a failed line names the right one
            self.spoken_by, self.spoken_why = place or "", why
        res, _spoken, self.spoken_by, self.spoken_why = await service.speak_covered(self.heard, self.text, None, None, None, None, self.key, self.arrived, strength, asking, **({"tried": tried} if tried else {}))
        if res.path:
            try:
                wav = await asyncio.to_thread(Path(res.path).read_bytes)
            finally:
                Path(res.path).unlink(missing_ok=True)
        else:
            wav = res.wav
        with wave.open(io.BytesIO(wav), "rb") as w:
            rate, pcm = w.getframerate(), w.readframes(w.getnframes())
        self.held += await asyncio.to_thread(Resampler(rate, self.rate).feed, pcm)
        await self._flush()

    def _record(self) -> None:
        """Save the line's small row (mode `stream`, with the time to the first sound), as a standard line is saved. A line the caller hung up on is not saved, like a standard one. Never touches the line."""
        service = self.door.service
        if getattr(service, "on_voice_line", None) is not None:          # the full record (voice_service.voice_line_row), a line SkyrimNet hung up on too
            made = None if self.turn_at is None else time.time() - self.turn_at
            service.record_line(voice_line_row(arrived=self.arrived, mode="stream", voice=self.key, words=self.words, waited=self.waited, made=made,
                                               audio=self.sent_seconds or None, chars=len(self.text), first_sound=self.first_audio, error=self.error,
                                               reason="partway" if self.error and self.spoke else (self.reason or line_reason(self.error)), skipped=self.hung_up and not self.error,
                                               new_voice=self.new_voice, dry=self.dry.times if self.stream else None, who=getattr(self, "who", None)))
            return
        cb = getattr(service, "on_stream_line", None)
        if cb is None or self.hung_up:
            return
        try:
            now = time.time()
            spoke = None if self.turn_at is None or self.error and not self.spoke else now - self.turn_at
            cb(now - self.arrived, not self.error, self.waited, spoke, self.sent_seconds or None, len(self.text), self.first_audio)
        except Exception:
            pass

    def left_now(self, at: float) -> None:
        """The stream's reader is handing the next audio piece to SkyrimNet's connection now: that is when the piece really leaves, so the gap count is taken here."""
        if self.to_leave:
            self.dry.sent(at, self.to_leave.popleft())

    async def _silence(self) -> None:
        """A line left with no words (only sound effects the voice can't make): half a second of silence, the engine is not called."""
        await self._put(("audio", self._line_piece(bytes(self.rate), True)))
        await self._put(("end", None))

    async def _flush(self) -> None:
        """Hand on all the sound held so far, in small pieces: no single line of the stream is huge."""
        out, self.held = bytes(self.held), bytearray()
        for at in range(0, len(out), self.slice_bytes):
            first = not self.spoke
            pcm = out[at: at + self.slice_bytes]
            if self.kept is not None:
                if len(self.kept) + len(pcm) <= GAME_SOUND_MAX_BYTES:
                    self.kept += pcm
                else:
                    self.kept = None          # (too long to keep: Recent lines gets the words only)
            self.to_leave.append(len(pcm) / 2 / self.rate)
            await self._put(("audio", self._line_piece(pcm, first)))
            if first:
                self.spoke = True
                self.first_audio = time.time() - self.arrived

    async def _fail(self, status: int, message: str) -> None:
        if self.held:                                          # sound already made but still inside the cushion: it is heard, then the line ends as a halfway failure does
            await self._flush()
        self.error = message
        if self.spoke:                                         # halfway through: end the stream cleanly, never retry (it would say the dialogue twice)
            await self._put(("end", None))
        else:
            await self._put(("error", (status, message)))

    def _log_end(self) -> None:
        """The service's one voice line (`VoiceService.log_line`, the same shape as a Standard line), mode Streaming, with the time to the first sound. Never the text."""
        total = time.time() - self.arrived
        details = f"{len(self.text)} characters" + (f", waited {self.waited:.1f} s in line" if self.waited is not None else "") \
            + (f", words of the clip: {self.words_note}" if self.words_note else "")
        mode = "Streaming" if self.stream else "Streaming, sent whole"
        service = self.door.service
        self.who = service.speaker_of(self.text, self.arrived) if hasattr(service, "speaker_of") else None          # (who said it, from SkyrimNet's log: saved with the line too, never the words)
        if self.error or self.hung_up:
            why = f"stopped after {self.sent_seconds:.1f} s of speech: {self.error}" if self.error and self.spoke else self.error or "SkyrimNet hung up"
            service.log_line("Inworld", self.key, None, total, why, None, mode=mode, details=details, who=self.who, place=self.spoken_by, why=self.spoken_why)
        else:
            service.log_line("Inworld", self.key, None, total, "", self.sent_seconds, mode=mode, first_sound=self.first_audio, details=details,
                             outcome=self.dry.note() if self.stream else "", who=self.who, place=self.spoken_by, why=self.spoken_why)


# ---------------------------------------------------------------------------------------------------------------------------------
# The door
# ---------------------------------------------------------------------------------------------------------------------------------
class InworldDoor:
    def __init__(self, service):
        self.service = service
        self.lines: set = set()
        self.restarting = False
        self._last_restart = 0.0
        self._names: Optional[list] = None          # the voices a line can be spoken in (clip names on the device that runs the voice), last asked
        self._names_at = 0.0
        self._told: dict = {}                       # what -> when it was last written to the log (a refusal is logged once a minute at most)

    # ---- the voice list (GET /voices/v1/voices) ----
    async def voice_names(self) -> list:
        """The voices a line can be spoken in: every clip (the player's or SkyrimNet's kept one) on the device that runs the voice, the same clips a Standard line uses.
        Asked again after NAMES_FRESH_SECONDS; when the device can't be asked, the last list is used (empty before the first answer)."""
        now = time.monotonic()
        if self._names is not None and now - self._names_at < NAMES_FRESH_SECONDS:
            return self._names
        rem = self._remote()
        try:
            if rem is not None:
                rows = await asyncio.wait_for(rem.clip_rows(), NAMES_WAIT_SECONDS)
            else:
                import clips_cache
                rows = await asyncio.to_thread(clips_cache.local_rows, self.local, False)
            self._names = sorted({voice_key(str(r.get("voice") or "")) for r in rows if isinstance(r, dict) and r.get("supported", True)} - {""})
            self._names_at = now
        except Exception as e:
            self.tell("names", f"Streaming voice: the list of voices couldn't be read from {getattr(rem, 'pc', 'this PC')} "
                               f"({getattr(e, 'message', '') or e.__class__.__name__}); SkyrimNet gets the last list MultiProxy had.")
        return self._names or []

    async def voice_list(self) -> dict:
        """Inworld's list-voices answer: `{"voices": [...]}`, each voice as Inworld describes one. A clip voice is listed as one of the provider's own voices (`source` SYSTEM,
        voiceId = the voice's name, e.g. `vp_11_allison`), so SkyrimNet's lookup of that name finds it and the line asks for it by name; the clones SkyrimNet made are listed
        as clones (`source` IVC, the id the clone call gave)."""
        enrolled = self.service.enrolled()
        voices = [{"voiceId": n, "displayName": n, "langCode": "EN_US", "description": "", "tags": [], "name": n, "source": "SYSTEM"} for n in await self.voice_names()]
        voices += [{"voiceId": VOICE_PREFIX + k, "displayName": k, "langCode": "EN_US", "description": (enrolled[k] or {}).get("note") or "", "tags": [], "name": k, "source": "IVC"}
                   for k in sorted(enrolled)]
        return {"voices": voices}

    def tell(self, what: str, message: str) -> None:
        """A log line that would repeat for every line of a busy scene is written once a minute at most."""
        now = time.monotonic()
        if now - self._told.get(what, -1e9) >= TELL_GAP_SECONDS:
            self._told[what] = now
            self.service.log(message)

    # ---- what the engine is ----
    @property
    def local(self):
        return getattr(self.service.engine, "local", self.service.engine)

    def cloud(self):
        """Inworld's cloud voice while it is the player's voice, else None."""
        eng = self.service.engine
        return eng.cloud if getattr(eng, "cloud_on", lambda: False)() else None

    def _remote(self):
        """The engine on another PC when Breeze runs there, else None (also while Inworld is the voice: no device speaks then)."""
        eng = self.service.engine
        if self.cloud() is not None:
            return None
        return getattr(eng, "remote", None) if getattr(eng, "location", "this") != "this" else None

    @property
    def runner(self):
        """The engine that makes the sound: this PC's, or the Courier PC's (its answer is relayed as it is made)."""
        return self._remote() or self.local

    def _remote_refusal(self, rem) -> Optional[tuple]:
        st = rem.status()
        if st.get("state") == "unreachable":
            return 503, ELSEWHERE
        if not rem.can_relay_stream():
            return 503, OLD_COURIER
        if st.get("model") not in STREAMING_VOICES:
            return 503, NOT_BREEZE
        if not st.get("ready"):
            return 503, (STARTING if st.get("state") in ("starting", "getting_ready") else NOT_RUNNING)
        if not (rem.inworld_door and rem.streaming_entry):          # that Courier was not told yet, or Breeze there has not restarted as a streaming voice yet: tell it now, in the background, and ask SkyrimNet to try again
            self._sync_remote(rem)
            return 503, RESTARTING
        return None

    def _sync_remote(self, rem) -> None:
        now = time.time()
        if self.restarting or now - self._last_restart < RESTART_GAP_SECONDS:
            return
        self._last_restart = now
        self.restarting = True
        self.service.log("The voice on the other PC was not set up for streaming; telling it now.")

        async def go():
            try:
                await rem.set_streaming(True)
            except Exception as e:
                self.service.log(f"Setting up streaming on the other PC failed: {getattr(e, 'message', e.__class__.__name__)}")
            finally:
                self.restarting = False
        try:
            asyncio.get_running_loop().create_task(go())
        except RuntimeError:
            self.restarting = False

    def refusal(self) -> Optional[tuple]:
        """(status, message) when the door can't answer now, else None. With voice backups a usable one answers for a first place that can't."""
        if not getattr(self.local, "inworld_door", False):
            return 503, DOOR_OFF
        no = self.first_refusal()
        if no and getattr(self.service, "covered", lambda: False)() and self.service.backups.pick() is not None:
            return None
        return no

    def first_refusal(self) -> Optional[tuple]:
        """Why the first place can't stream a line now, else None."""
        eng = self.service.engine
        if self.cloud() is not None:
            return None if eng.status().get("ready") else (503, eng.not_ready_message() or NOT_RUNNING)
        if getattr(eng, "location", "this") != "this":
            rem = self._remote()
            return self._remote_refusal(rem) if rem is not None else (503, ELSEWHERE)
        st = eng.status()
        if st.get("model") not in STREAMING_VOICES:
            return 503, NOT_BREEZE
        if not st.get("ready"):
            if getattr(self.local, "state", "") == "died":
                self.restart()
                return 503, RESTARTING
            return 503, (STARTING if st.get("state") in ("starting", "getting_ready") else NOT_RUNNING)
        return None

    def maybe_restart(self, e: VoiceEngineError) -> None:
        if self._remote() is None and getattr(self.local, "state", "") == "died":
            self.restart()

    def restart(self) -> None:
        """A dead engine is started again (once a minute at most, in the background); the call that found it dead fails with a clear message and does not wait for it."""
        now = time.time()
        second = getattr(self.local, "second", None)
        if second is not None and second.wants():              # the second Breeze engine restarts itself (limited), never twice
            return
        if self.restarting or now - self._last_restart < RESTART_GAP_SECONDS:
            return
        self._last_restart = now
        self.restarting = True
        self.service.log("The voice engine had stopped; starting it again for the streaming door.")

        async def go():
            try:
                await self.local.start()
            except Exception as e:
                self.service.log(f"Starting the voice again failed: {e.__class__.__name__}")
            finally:
                self.restarting = False
        try:
            asyncio.get_running_loop().create_task(go())
        except RuntimeError:
            self.restarting = False

    # ---- the routes' work ----
    async def speak(self, request: Request, body: dict, stream: bool):
        text = body.get("text")
        vid = body.get("voiceId")
        if not isinstance(text, str) or not text.strip() or not isinstance(vid, str) or not vid.strip():
            return error_response(BAD_REQUEST, 400, 3)
        no = self.refusal()
        if no:
            starting = self.service.still_starting() if hasattr(self.service, "still_starting") else None
            if starting:
                self.service.turned_away(starting)          # (one grouped log line: "N voice lines turned away: the voice on MSI is still starting")
            return error_response(no[1], no[0])
        key = key_of(vid)
        if not key:
            return error_response(BAD_REQUEST, 400, 3)
        if key not in self.service.enrolled() and key not in await self.voice_names() and self.local.clips.resolve(key, None) is None:
            self.service.log_line("Inworld", key, None, 0.0, f"no clip for {key} here or where the voice runs, and SkyrimNet hasn't cloned it, so this line has no voice",
                                  None, mode="Streaming" if stream else "Streaming, sent whole")          # ("NPC had no voice" shows in the log, naming the voice)
            return error_response(NO_VOICE, 404, 5)
        cfg = body.get("audioConfig") if isinstance(body.get("audioConfig"), dict) else {}
        rate = cfg.get("sampleRateHertz")
        rate = int(rate) if isinstance(rate, (int, float)) and not isinstance(rate, bool) and 8000 <= rate <= 96000 else DEFAULT_RATE
        if self.service.queue.waiting >= MAX_WAITING:
            self.service.log(f"Streaming voice: {self.service.queue.waiting} lines are already waiting, so this one was dropped.")
            return error_response(TOO_MANY, 429, 8)
        heard = text
        text, _dropped = convert_for(self.service.engine.status().get("model"), text)
        line = Line(self, text, key, rate, wants_lip=stream and "lipsyncConfig" in body, stream=stream)
        line.heard = heard
        self.lines.add(line)
        line.start()
        first = None
        try:
            first = await self._first(request, line)
        finally:
            if first is None:                                    # the caller hung up before anything came: stop it
                line.cancel()
        if first is None:
            return JSONResponse({}, status_code=499)
        kind, value = first
        if kind == "error":
            return error_response(value[1], value[0])
        if not stream:
            pieces = [value] if kind == "audio" else []
            while kind != "end":
                kind, value = await line.q.get()
                if kind == "audio":
                    pieces.append(value)
                elif kind == "error":
                    return error_response(value[1], value[0])
            pcm = b"".join(wav_data(p) for p in pieces)
            return JSONResponse({"audioContent": base64.b64encode(wav_chunk(pcm, rate)).decode("ascii"),
                                 "usage": {"processedCharactersCount": len(text), "modelId": MODEL_ID}})

        async def gen():
            ended = False
            try:
                item = first
                while True:
                    kind, value = item
                    if kind != "audio":
                        ended = True
                        break
                    line.left_now(time.time())                  # (the moment this piece leaves: the gap count)
                    yield value
                    item = await line.q.get()
            finally:
                line.left.set()
                if not ended:
                    line.cancel()                               # a hang-up: nothing keeps running for a line nobody listens to
        return StreamingResponse(gen(), media_type="application/x-ndjson")

    async def _first(self, request: Request, line: Line):
        """The first thing the line produces; None when the caller hung up first."""
        getter = asyncio.ensure_future(line.q.get())
        try:
            while True:
                done, _ = await asyncio.wait({getter}, timeout=0.5)
                if done:
                    return getter.result()
                try:
                    if await request.is_disconnected():
                        return None
                except Exception:
                    pass
        finally:
            if not getter.done():
                getter.cancel()

    async def clone(self, request: Request):
        declared = request.headers.get("content-length")
        try:
            if declared and int(declared) > CLONE_MAX_BODY:
                return error_response("Clip too large · That voice clip is too big. A short clip is plenty.", 413, 3)
        except ValueError:
            pass
        if (bad := not_json(request)) is not None:
            return bad
        raw = bytearray()
        async for piece in request.stream():                         # read piece by piece and stop at the limit: a body sent without a size is never held whole (security review 5.0.0)
            raw += piece
            if len(raw) > CLONE_MAX_BODY:
                return error_response("Clip too large · That voice clip is too big. A short clip is plenty.", 413, 3)
        try:
            body = json.loads(bytes(raw))
        except ValueError:
            body = None
        if not isinstance(body, dict):
            return error_response(BAD_REQUEST, 400, 3)
        name = next((body[k] for k in ("name", "displayName") if isinstance(body.get(k), str) and body[k].strip()), "")
        key = voice_key(name)
        samples = [s for s in (body.get("voiceSamples") or []) if isinstance(s, dict) and isinstance(s.get("audioData"), str)]
        if not key:
            return error_response(BAD_REQUEST, 400, 3)
        if not samples:
            return error_response(NO_CLIP, 400, 3)
        try:
            wav = base64.b64decode(samples[0]["audioData"], validate=False)
        except (binascii.Error, ValueError):
            return error_response(BAD_REQUEST, 400, 3)
        if not getattr(self.local, "inworld_door", False):
            return error_response(DOOR_OFF, 503)
        if self.cloud() is None and getattr(self.service.engine, "location", "this") != "this":
            rem = self._remote()
            if rem is None or rem.status().get("state") == "unreachable":
                return error_response(ELSEWHERE, 503)
            if not rem.can_relay_stream():
                return error_response(OLD_COURIER, 503)
        try:
            note = body.get("description") if isinstance(body.get("description"), str) else ""
            await self.service.enroll(name, wav, "", note=note)              # the existing registration; the sample is kept nowhere new
        except VoiceEngineError as e:
            return error_response(e.message, e.status if 400 <= e.status < 600 else 400, 3)
        self._names_at = 0.0                                                 # (the next question about voices reads the list again)
        await self._words(key)
        voice = {"voiceId": VOICE_PREFIX + key, "langCode": body.get("langCode") or "EN_US", "displayName": body.get("displayName") or name, "name": key,
                 "description": body.get("description") or "", "source": "IVC", "owned": True}
        return JSONResponse({"audioSamplesValidated": [], "voice": voice})

    async def _words(self, key: str) -> None:
        """The words of a new clip, worked out now (the existing transcription), so a poor sample is said so at once and not at the first line. Never fails the clone: the voice stays
        registered, the log says plainly what is missing and the lines for it get the clear message until words are found (or typed on the Voice page)."""
        service = self.service
        try:
            if not service._needs_words() or key in service.words_kept or self.local.clips.words_for(key):
                return
            service.start_words(key)
            task = service.words_tasks.get(key)
            if task is not None:
                await asyncio.wait_for(asyncio.shield(task), WORDS_WAIT_SECONDS)
        except Exception:
            pass
        if key in service.words_failed:
            service.log(f"Streaming voice: no words could be found in the clip SkyrimNet cloned for {key}. Breeze needs the words spoken in a clip to copy it, so lines for this voice "
                        f"are refused with a clear message until a clip with clear speech is added (or its words are typed) on MultiProxy's Voice page.")


def not_json(request: Request) -> Optional[JSONResponse]:
    """These routes take JSON only (SkyrimNet always sends `application/json`): anything else is refused, so a form a web page could send is never read as a request."""
    ctype = (request.headers.get("content-type") or "").strip().lower()
    if ctype == "application/json" or ctype.startswith(("application/json;", "application/json ")):
        return None
    return error_response(BAD_REQUEST, 415, 3)


def key_of(voice_id: str) -> str:
    """`23__player_en_us` -> the registered voice key (whatever comes before the first double underscore is the prefix SkyrimNet adds)."""
    vid = voice_id.strip()
    return voice_key(vid.split("__", 1)[1] if "__" in vid else vid)


def wav_data(chunk_line: bytes) -> bytes:
    """The PCM inside one NDJSON piece (used to join a whole answer)."""
    try:
        wav = base64.b64decode(json.loads(chunk_line)["result"]["audioContent"])
    except (ValueError, KeyError, TypeError):
        return b""
    return wav[44:]


# ---------------------------------------------------------------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------------------------------------------------------------
def build_router(service) -> APIRouter:
    r = APIRouter()
    door = InworldDoor(service)
    r.door = door                                               # (tests and the Voice tab reach it here)

    def unkeyed(request: Request) -> Optional[JSONResponse]:
        if not (request.headers.get("authorization") or "").strip():
            return error_response(NO_KEY, 401, 16)
        return None

    async def json_body(request: Request):
        if not_json(request) is not None:
            return None
        try:
            b = await request.json()
        except Exception:
            return None
        return b if isinstance(b, dict) else None

    @r.get("/voices/v1/voices")
    async def voice_list(request: Request):
        """Inworld's list voices (SkyrimNet asks it before it uses a voice it treats as the provider's own, e.g. `vp_11_allison`). Query fields (languages, pageSize,
        pageToken) are not needed: every voice comes in one page."""
        if (bad := unkeyed(request)) is not None:
            door.tell("list-key", "Streaming voice: SkyrimNet asked for the list of voices without a key, so it was refused. " + NO_KEY)
            return bad
        if not getattr(door.local, "inworld_door", False):
            door.tell("list-off", "Streaming voice: SkyrimNet asked for the list of voices, but " + DOOR_OFF[0].lower() + DOOR_OFF[1:])
            return error_response(DOOR_OFF, 503)
        return await door.voice_list()

    @r.get("/voices/v1/voices/{voice_id}")
    async def voice_get(voice_id: str, request: Request):
        if (bad := unkeyed(request)) is not None:
            return bad
        key = key_of(voice_id)
        if key and key in service.enrolled():
            # SkyrimNet writes which sample a clone came from into `description` and replaces a clone that does not say (its log: "made from a different sample").
            # Said only while the device that speaks still has the clip, so a lost one is sent again.
            note = service.enrolled()[key].get("note") if key in await door.voice_names() else None
            return {"voiceId": VOICE_PREFIX + key, "name": key, "displayName": key, "langCode": "EN_US", "source": "IVC", "owned": True, **({"description": note} if note else {})}
        return error_response(NO_VOICE, 404, 5)

    @r.delete("/voices/v1/voices/{voice_id}")
    async def voice_delete(voice_id: str, request: Request):
        if (bad := unkeyed(request)) is not None:
            return bad
        key = key_of(voice_id)
        if key:
            await service.learn_words(key)          # (before its words file goes with the clip)
            service.forget(key)
            door._names_at = 0.0
        return {}

    @r.post("/voices/v1/voices:clone")
    async def voice_clone(request: Request):
        if (bad := unkeyed(request)) is not None:
            return bad
        return await door.clone(request)

    @r.post("/tts/v1/voice")
    async def voice_whole(request: Request):
        if (bad := unkeyed(request)) is not None:
            return bad
        body = await json_body(request)
        return await door.speak(request, body or {}, stream=False)

    @r.post("/tts/v1/voice:stream")
    async def voice_stream(request: Request):
        if (bad := unkeyed(request)) is not None:
            return bad
        body = await json_body(request)
        return await door.speak(request, body or {}, stream=True)

    return r


def mount(app: FastAPI, service) -> InworldDoor:
    router = build_router(service)
    app.include_router(router)
    app.include_router(router, prefix="/voice")
    return router.door
