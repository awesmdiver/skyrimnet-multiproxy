"""Breeze "Emotion strength" and its "Hear emotions" pop-up on the Voice tab (2026-11-20), built to design/mockup-breeze-emotion-strength.html (section 6 holds the approved words).

The setting itself lives in `voice_engine.py` (`emotion_strength`, saved in the voice's state file; the request option `guidance_scale` goes out only with a line that carries a
direction, and only above 1). This file is the pop-up: it makes 30 sample lines (5 emotions x 6 numbers) on THIS PC, one after another, with the person's own Breeze and one of two made-up
voices (voice-samples/references/), and keeps them in a scratch folder under the settings folder.

Nothing is made until Make samples is pressed. The engine returns each sample whole, so there is no real progress to show: only the true count ("8 of 30 ready") and a "Creating..." mark on
the sample being made. Every sample is timed (seconds from sending the request to the sound coming back); when all 30 are ready the page adds an Average time row per number.
"""
import asyncio
import base64
import hashlib
import json
import re
import shutil
import time
from pathlib import Path
from typing import Callable, Optional

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response

import voice_clips
from courier_client import CourierTooOld
from voice_engine import (DIRECTIONS, EMOTION_STRENGTH_DEFAULT, EMOTION_STRENGTH_MAX, LINE_MOODS, MOOD_WORDS_MAX, VoiceEngine, VoiceEngineError, clean_mood_words, clean_moods,
                          clean_strength)

REFERENCES = Path(__file__).resolve().parent / "voice-samples" / "references"
EMOTIONS = (("Angry", "emotion:anger"), ("Amused", "emotion:amusement"), ("Afraid", "emotion:fear"), ("Sad", "emotion:sadness"), ("Whispering", "style:whispering"))   # the directions MultiProxy already sends (voice_engine.DIRECTIONS)
NUMBERS = (1, 2, 3, 4, 7, 10)          # 4 is EMOTION_STRENGTH_DEFAULT, so the untouched setting can be heard
VOICES = ("man", "woman")
TOTAL = len(EMOTIONS) * len(NUMBERS)
DEFAULT_SENTENCE = "I never expected to find you here, not after everything that happened."
MIN_WORDS, MAX_WORDS = 10, 40
SAMPLE_SEED = 2026            # the same seed for every sample, so the numbers are the only thing that differs between two of them
FOLDER_NAME = "voice-emotion-samples"
DEVICES_DIR = "devices"         # inside FOLDER_NAME: one sub-folder per device, so one device's set is never mixed with another's
# "Hear it" on a mood row (5.1, design/mockup-moods-fold-and-more.html): one short line, in the first of the two made-up voices, at Everyone's strength; nothing is kept.
MOOD_SAMPLE_SENTENCE = "I never expected to find you here, not after everything that happened."
MOOD_SAMPLE_VOICE = "man"

# The words, in one place (the director approved these on 2026-11-20; the page script gets them as data).
WORDS = {
    "setting": "Emotion strength",
    "hint": "Adds deeper feeling to emotional lines but takes a little longer to say; every PC is different, so try a few numbers.",
    "low": "Subtle", "high": "Dramatic",
    "open": "Preview",
    "title": "Preview",
    "intro": "Listen to the same line at different strengths to find the number you like best.",
    "make": "Make samples",
    "voice": "Voice", "man": "Man", "woman": "Woman",
    "sentence": "The line you will hear; feel free to type your own (10 to 40 words):",
    "tooShort": "Line too short · Add a few more words so the feeling is easier to hear.",
    "tooLong": "Line too long · Keep your line to 40 words or fewer.",
    "count": "Creating samples on your PC: {n} of 30 ready",
    "notRunning": "Breeze not running · Breeze isn't running right now—would you like to start it?",
    "start": "Start Breeze",
    "emotions": [e[0] for e in EMOTIONS],
    "numbers": [str(n) for n in NUMBERS],
    "one": "1",
    "waiting": "waiting", "creating": "Creating", "play": "Play",
    "failed": "Couldn't make this one",
    "update": "Courier needs update · Update Courier on `{device}` to hear emotions.",
    "countDevice": "Creating samples on {device}: {n} of 30 ready",
    "average": "Average time",
    "close": "Close",
    # Emotion strength per person and the player's own mood words (2026-12-05, design/mockup-quick-test-redesign-for-review.html, last section). Placeholders for a Gemini pass.
    "everyone": "Everyone",
    "peopleNote": "People with their own strength. Everyone else uses the number above. Set with **+ Add a person** or in Quick Test.",
    "addPerson": "+ Add a person",
    "name": "Name",
    "reset": "Reset",
    "cancel": "Cancel",
    "moodsTitle": "How each mood sounds",
    "resetAll": "Reset all",
    "moodsNote": "SkyrimNet gives each line a mood; these are the words the voice gets for it. Type to change one, then press \u25b6 to hear it.",
    # 5.1: the list folds, and each mood can be heard (placeholders for a Gemini pass)
    "moodsCount": "{n} moods", "moodsChanged": "{n} moods · {c} changed",
    "hearIt": "Hear it", "tryIt": "Try it in Quick Test", "playing": "Playing", "startToHear": "Start the voice to hear it",
    "hearFailed": "Couldn't play · {why}",
    "default": "Default",
}

# The moods in the order the Voice tab lists them: the 21 emotions, then whispering, shouting and singing, then the speeds and pitches (voice_engine.DIRECTIONS).
MOOD_ORDER = ([k for k in DIRECTIONS if k.startswith("emotion:")] + ["style:whispering", "style:shouting", "style:singing"] + [k for k in DIRECTIONS if k.startswith("prosody:")])


def mood_name(key: str) -> str:
    """What the table calls a mood: "anger", "whispering", "speed very slow"."""
    return key.split(":", 1)[1].replace("_", " ")


def people_and_moods(engine: VoiceEngine, speakers_fn: Callable[[], object] = lambda: None) -> dict:
    """GET /config/voice/emotion-people: Everyone's strength, the people with their own, every mood with its words, and the names heard recently (suggestions for a new person)."""
    names: list = []
    try:
        sp = speakers_fn()
        names = list(sp.recent_names()) if sp is not None else []
    except Exception:
        names = []
    mine = engine.mood_words
    return {"everyone": engine.emotion_strength,
            "people": [{"name": n, "strength": v} for n, v in engine.emotion_people.items()],
            "moods": [{"key": k, "name": mood_name(k), "words": mine.get(k) or DIRECTIONS[k], "builtIn": DIRECTIONS[k], "changed": k in mine} for k in MOOD_ORDER],
            "recentNames": names}


def word_count(text: str) -> int:
    """Words, not characters: runs of letters separated by spaces."""
    return len(str(text or "").split())


def sentence_problem(text: str) -> str:
    """"" when the line is fine to make samples from (10 to 40 words), else the plain sentence that says what is wrong."""
    n = word_count(text)
    if n < MIN_WORDS:
        return WORDS["tooShort"]
    if n > MAX_WORDS:
        return WORDS["tooLong"]
    return ""


def reference_for(voice: str) -> tuple:
    """(the clip as a WAV the engine takes, the words it says) for "man" or "woman": the two made-up voices that ship with MultiProxy."""
    if voice not in VOICES:
        raise ValueError("unknown voice")
    info = json.loads((REFERENCES / "references.json").read_text(encoding="utf-8"))["voices"][voice]
    return voice_clips.prepare_reference((REFERENCES / info["file"]).read_bytes()), str(info["words"])


class SampleSet:
    """One voice's 30 samples: where each one is (waiting, creating, ready, failed or idle) and how long it took."""

    def __init__(self, voice: str, sentence: str):
        self.voice, self.sentence = voice, sentence
        self.cells = [[{"state": "waiting", "seconds": None} for _ in NUMBERS] for _ in EMOTIONS]
        self.first_done: Optional[tuple] = None          # the very first sample made (the engine's warm-up is in its time): left out of the averages

    def ready_count(self) -> int:
        return sum(1 for row in self.cells for c in row if c["state"] == "ready")

    def all_ready(self) -> bool:
        return self.ready_count() == TOTAL

    def averages(self) -> Optional[list]:
        """Per number, the average seconds over the five emotions (one decimal, "0.9 s"); only once all 30 are ready. The first sample made is left out."""
        if not self.all_ready():
            return None
        out = []
        for ni in range(len(NUMBERS)):
            xs = [self.cells[ei][ni]["seconds"] for ei in range(len(EMOTIONS)) if (ei, ni) != self.first_done]
            out.append(f"{sum(xs) / len(xs):.1f} s" if xs else "")
        return out

    def to_json(self) -> dict:
        return {"sentence": self.sentence, "ready": self.ready_count(), "total": TOTAL, "averages": self.averages(),
                "cells": [[c["state"] for c in row] for row in self.cells]}


class Samples:
    """The samples on this PC: one set per voice (a second voice keeps the first), one being made at a time."""

    def __init__(self, engine: VoiceEngine, folder_fn: Callable[[], Path], clock: Callable[[], float] = time.monotonic):
        self.engine, self.folder_fn, self.clock = engine, folder_fn, clock
        self.sets: dict = {}
        self.task: Optional[asyncio.Task] = None
        self.stopping = False
        self.sentence_used: Optional[str] = None
        self._wipe()                                                  # anything left from an earlier run is stale

    is_this = True
    pc = "this"
    update_needed = False

    def _wipe(self) -> None:
        """Remove this PC's samples (a device's own are in its own folder under `devices` and are left alone, except at start-up, when all of them are stale)."""
        for v in VOICES:
            shutil.rmtree(Path(self.folder_fn()) / v, ignore_errors=True)

    def busy(self) -> bool:
        return self.task is not None and not self.task.done()

    def path(self, voice: str, ei: int, ni: int) -> Path:
        return Path(self.folder_fn()) / voice / f"e{ei}-n{NUMBERS[ni]}.wav"

    def saved_sentence(self) -> str:
        s = str(self.engine._read_state().get("sampleSentence") or "")
        return s if s and not sentence_problem(s) else DEFAULT_SENTENCE

    def breeze_ready(self) -> bool:
        return self.engine.model_key == "breeze" and self.engine.state == "ready"

    def device_name(self) -> str:
        return ""

    async def _make(self, tag: str, sentence: str, ref: bytes, words: str, number: int, moods: Optional[dict] = None) -> bytes:
        """One sample's sound, from this PC's own Breeze. `moods`: the mood words to say it with (Hear it on a mood row: what is typed, not yet saved); None: the saved ones."""
        token = LINE_MOODS.set(moods) if moods is not None else None
        try:
            res = await self.engine.speak_sample(f"<|{tag}|> {sentence}", ref, words, number, seed=SAMPLE_SEED)
        finally:
            if token is not None:
                LINE_MOODS.reset(token)
        wav = res.wav
        if not wav and res.path:
            wav = Path(res.path).read_bytes()
        return wav

    async def hear_mood(self, key: str, words) -> bytes:
        """Hear it (5.1): one short line said with `words` for the mood `key` (what is typed on the Voice tab, before it saves; empty means the built-in words), on this
        player's own Breeze at Everyone's strength. The sound comes back whole and nothing is kept: no file, no Speeds row. Raises ValueError for an unknown mood and
        VoiceEngineError when Breeze isn't running."""
        if key not in DIRECTIONS:
            raise ValueError("Unknown mood · That mood isn't one MultiProxy knows.")
        if not self.breeze_ready():
            raise VoiceEngineError(503, WORDS["notRunning"])
        moods = dict(self.engine.mood_words)
        mine = clean_mood_words(words)
        if mine and mine != DIRECTIONS[key]:
            moods[key] = mine
        else:
            moods.pop(key, None)
        ref, ref_words = reference_for(MOOD_SAMPLE_VOICE)
        return await self._make(key, MOOD_SAMPLE_SENTENCE, ref, ref_words, self.engine.emotion_strength, moods=clean_moods(moods))

    def state(self) -> dict:
        return {"pc": self.pc, "device": self.device_name(), "updateNeeded": bool(self.update_needed), "strength": self.engine.emotion_strength, "sentence": self.saved_sentence(), "defaultSentence": DEFAULT_SENTENCE, "minWords": MIN_WORDS, "maxWords": MAX_WORDS,
                "breezeReady": self.breeze_ready(), "busy": self.busy(), "sets": {v: s.to_json() for v, s in self.sets.items()}}

    def start(self, voice: str, sentence: str) -> dict:
        """Begin the 30 samples for `voice` with `sentence`. Raises ValueError (a plain sentence) when the line, the voice or the moment is wrong."""
        sentence = " ".join(str(sentence or "").split())
        if voice not in VOICES:
            raise ValueError("Voice type needed · Pick Man or Woman first.")
        problem = sentence_problem(sentence)
        if problem:
            raise ValueError(problem)
        if self.busy():
            raise RuntimeError("Samples are being made right now.")
        if not self.breeze_ready():
            raise VoiceEngineError(503, WORDS["notRunning"])
        if self.sentence_used is not None and sentence != self.sentence_used:
            self._wipe()                                                  # a new line: the old sets no longer say what the person typed
            self.sets.clear()
        self.sentence_used = sentence
        self.update_needed = False
        self.engine._write_state(sampleSentence=sentence)
        shutil.rmtree(Path(self.folder_fn()) / voice, ignore_errors=True)
        Path(self.folder_fn(), voice).mkdir(parents=True, exist_ok=True)
        sset = SampleSet(voice, sentence)
        self.sets[voice] = sset
        self.stopping = False
        self.task = asyncio.ensure_future(self._run(sset))
        return self.state()

    def stop(self) -> None:
        """The pop-up was closed: no new sample is started (one already being made may finish)."""
        self.stopping = True

    async def _run(self, sset: SampleSet) -> None:
        try:
            ref, words = reference_for(sset.voice)
        except (OSError, ValueError, KeyError, voice_clips.ClipFormatError):
            for row in sset.cells:
                for c in row:
                    c["state"] = "failed"
            return
        for ei, (_label, tag) in enumerate(EMOTIONS):
            for ni, number in enumerate(NUMBERS):
                cell = sset.cells[ei][ni]
                if self.stopping:
                    cell["state"] = "idle"
                    continue
                cell["state"] = "creating"
                t0 = self.clock()
                try:
                    wav = await self._make(tag, sset.sentence, ref, words, number)
                    seconds = self.clock() - t0
                    dest = self.path(sset.voice, ei, ni)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(wav)
                except asyncio.CancelledError:
                    cell["state"] = "idle"
                    raise
                except CourierTooOld:                          # that device's Courier doesn't know the request: say so once, make nothing more
                    self.update_needed = True
                    for row in sset.cells:
                        for c in row:
                            if c["state"] in ("waiting", "creating"):
                                c["state"] = "idle"
                    return
                except Exception as e:
                    self.engine.log(f"A Hear emotions sample ({_label}, {number}) wasn't made: {e.__class__.__name__}")
                    cell["state"] = "failed"
                    continue
                cell["seconds"] = seconds
                cell["state"] = "ready"
                if sset.first_done is None:
                    sset.first_done = (ei, ni)


def device_folder_name(pc: str) -> str:
    """A folder name for a device: its name made safe for a path, plus a short fingerprint so two names that clean up the same never share a folder."""
    clean = re.sub(r"[^A-Za-z0-9_-]", "_", str(pc))[:40] or "device"
    return f"{clean}-{hashlib.sha1(str(pc).encode('utf-8')).hexdigest()[:6]}"


class DeviceSamples(Samples):
    """The same page's samples, made on a Courier device (where Breeze runs). Each one is requested from that Courier (the clip and its words go with the request) and the sound
    comes back here, into this device's own sub-folder. The time shown is request sent to sound back, as this PC sees it."""
    is_this = False

    def __init__(self, engine: VoiceEngine, folder_fn: Callable[[], Path], pc: str, remote, clock: Callable[[], float] = time.monotonic):
        self.pc, self.remote = pc, remote
        super().__init__(engine, lambda: Path(folder_fn()) / DEVICES_DIR / device_folder_name(pc), clock)

    def _wipe(self) -> None:
        shutil.rmtree(Path(self.folder_fn()), ignore_errors=True)

    def _info(self) -> dict:
        try:
            return self.remote.device_voice(self.pc)
        except Exception:
            return {"label": self.pc, "reachable": False, "voice": {}}

    def device_name(self) -> str:
        return str(self._info().get("label") or self.pc)

    def breeze_ready(self) -> bool:
        i = self._info()
        v = i.get("voice") or {}
        return bool(i.get("reachable")) and v.get("model") == "breeze" and v.get("state") == "ready"

    async def _make(self, tag: str, sentence: str, ref: bytes, words: str, number: int, moods: Optional[dict] = None) -> bytes:
        body = {"text": sentence, "tag": tag, "strength": number, "seed": SAMPLE_SEED, "ref_b64": base64.b64encode(ref).decode("ascii"), "words": words}
        if moods is not None:
            body["moods"] = moods          # (a Courier that reads `moods` on a sample uses them; today's sample route doesn't yet, and says the line with that device's own words)
        wav, _headers = await self.remote.sample(self.pc, body)
        return wav


def setup(app: FastAPI, engine: VoiceEngine, settings_dir: Callable[[], str], remote=None, speakers_fn: Callable[[], object] = lambda: None) -> Samples:
    samples = Samples(engine, lambda: Path(settings_dir()) / FOLDER_NAME)
    shutil.rmtree(Path(settings_dir()) / FOLDER_NAME / DEVICES_DIR, ignore_errors=True)          # a device's samples from an earlier run are stale too
    devices: dict = {}

    def pick(pc: str):
        """The samples of this PC (pc "this" or empty) or of a Courier device; None when there is no such device."""
        pc = str(pc or "this")
        if pc == "this":
            return samples
        if remote is None:
            return None
        try:
            remote.device_voice(pc)
        except Exception:
            return None
        if pc not in devices:
            devices[pc] = DeviceSamples(engine, lambda: Path(settings_dir()) / FOLDER_NAME, pc, remote)
        return devices[pc]

    def no_device():
        return JSONResponse({"detail": "Device not found · That device isn't in your list."}, status_code=404)

    @app.post("/config/voice/emotion-strength")
    async def voice_emotion_strength(request: Request):
        """{"strength": 1 to 10}: how strongly Breeze shows the feeling of a line that carries an emotion. Anything else is brought into 1 to 10."""
        try:
            data = await request.json()
        except Exception:
            data = {}
        n = engine.set_emotion_strength((data or {}).get("strength") if isinstance(data, dict) else None)
        return {"strength": n}

    async def body_of(request: Request) -> dict:
        try:
            data = await request.json()
        except Exception:
            data = {}
        return data if isinstance(data, dict) else {}

    @app.get("/config/voice/emotion-people")
    async def voice_emotion_people():
        return people_and_moods(engine, speakers_fn)

    @app.post("/config/voice/emotion-people")
    async def voice_emotion_person(request: Request):
        """{"name", "strength": 1 to 10}: that person's own emotion strength (names match whatever their case; the first spelling is kept). {"name", "strength": null}: theirs is
        removed and they use Everyone's again. Answers with the whole list (GET's shape)."""
        data = await body_of(request)
        try:
            engine.set_person_strength(data.get("name"), data.get("strength"))
        except ValueError as e:
            return JSONResponse({"detail": str(e)}, status_code=400)
        return people_and_moods(engine, speakers_fn)

    @app.post("/config/voice/mood-words")
    async def voice_mood_words(request: Request):
        """{"key": a DIRECTIONS key, "words"}: the player's own words for one mood. Empty, null or the built-in words put the built-in words back (Reset)."""
        data = await body_of(request)
        try:
            engine.set_mood_words(str(data.get("key") or ""), data.get("words"))
        except ValueError as e:
            return JSONResponse({"detail": str(e)}, status_code=400)
        return people_and_moods(engine, speakers_fn)

    @app.post("/config/voice/mood-words/reset-all")
    async def voice_mood_words_reset_all():
        engine.reset_moods()
        return people_and_moods(engine, speakers_fn)

    @app.post("/config/voice/mood-sample")
    async def voice_mood_sample(request: Request):
        """Hear it on a mood row (5.1): {"key", "words", "pc"} -> the sound of one short line said with those words (audio/wav). Nothing is saved."""
        data = await body_of(request)
        target = pick(str(data.get("pc") or "this"))
        if target is None:
            return no_device()
        try:
            wav = await target.hear_mood(str(data.get("key") or ""), data.get("words"))
        except ValueError as e:
            return JSONResponse({"detail": str(e)}, status_code=400)
        except CourierTooOld:
            return JSONResponse({"detail": WORDS["update"].replace("{device}", target.device_name())}, status_code=409)
        except VoiceEngineError as e:
            return JSONResponse({"detail": e.message}, status_code=e.status)
        except Exception as e:
            engine.log(f"A mood sample wasn't made: {e.__class__.__name__}")
            return JSONResponse({"detail": "Couldn't make it · The voice couldn't say the sample line."}, status_code=502)
        if not wav:
            return JSONResponse({"detail": "Couldn't make it · The voice couldn't say the sample line."}, status_code=502)
        return Response(content=wav, media_type="audio/wav", headers={"Cache-Control": "no-store"})

    @app.get("/config/voice/emotion-samples")
    async def voice_emotion_state(pc: str = "this"):
        s = pick(pc)
        return s.state() if s is not None else no_device()

    @app.post("/config/voice/emotion-samples/make")
    async def voice_emotion_make(request: Request):
        try:
            data = await request.json()
        except Exception:
            data = {}
        data = data if isinstance(data, dict) else {}
        target = pick(str(data.get("pc") or "this"))
        if target is None:
            return no_device()
        try:
            return target.start(str(data.get("voice") or ""), str(data.get("sentence") or ""))
        except ValueError as e:
            return JSONResponse({"detail": str(e)}, status_code=400)
        except RuntimeError as e:
            return JSONResponse({"detail": str(e)}, status_code=409)
        except VoiceEngineError as e:
            return JSONResponse({"detail": e.message}, status_code=e.status)

    @app.post("/config/voice/emotion-samples/stop")
    async def voice_emotion_stop(request: Request):
        try:
            data = await request.json()
        except Exception:
            data = {}
        target = pick(str((data or {}).get("pc") or "this") if isinstance(data, dict) else "this")
        if target is None:
            return no_device()
        target.stop()
        return target.state()

    @app.get("/config/voice/emotion-samples/audio")
    async def voice_emotion_audio(voice: str = "", emotion: int = -1, number: int = -1, pc: str = "this"):
        """One finished sample, for its Play button. Only the files this page made, picked by voice, emotion number and strength number (never a path)."""
        target = pick(pc)
        sset = target.sets.get(voice) if target is not None else None
        if sset is None or not 0 <= emotion < len(EMOTIONS) or number not in NUMBERS:
            return JSONResponse({"detail": "That sample isn't here."}, status_code=404)
        ni = NUMBERS.index(number)
        p = target.path(voice, emotion, ni)
        if sset.cells[emotion][ni]["state"] != "ready" or not p.is_file():
            return JSONResponse({"detail": "That sample isn't here."}, status_code=404)
        return FileResponse(p, media_type="audio/wav", headers={"Cache-Control": "no-store"})

    return samples


PANE_HTML = """<div id="heModal" class="op-modal" data-stay style="display:none" onclick="if (event.target === this && !heData) heClose()"></div>"""

CSS = r"""
  /* Hear emotions (2026-11-20) -- he-* classes */
  .he-box { box-sizing:border-box; width:min(980px, 96vw); max-height:calc(100vh - 40px); padding:20px 24px 18px; gap:0; overflow:auto }
  .he-box h3 { margin:0 0 4px; font-size:1.15rem }
  .he-box .he-intro { margin:0 0 14px; color:var(--muted); font-size:0.9rem }
  .he-row { display:flex; align-items:center; gap:14px; margin:0 0 12px; flex-wrap:wrap }
  .he-row label { color:var(--muted); font-size:0.88rem }
  .he-seg { display:inline-flex; border:1px solid var(--line); border-radius:6px; overflow:hidden }
  .he-seg button { border:0; border-radius:0; background:var(--bg); color:var(--muted); padding:7px 16px; cursor:pointer; font-size:0.85rem }
  .he-seg button + button { border-left:1px solid var(--line) }
  .he-seg button.on { background:var(--accent); color:var(--on-accent); font-weight:600 }
  .he-line { display:flex; gap:10px; align-items:center; margin:0 0 6px }
  .he-line input { flex:1; min-width:0 }
  .he-status { min-height:1.4em; margin:0 0 6px; font-size:0.88rem }          /* ONE line under the text box, always its height: the warning or the count, never an extra gap, never a jump */
  .he-status.he-bad { color:var(--warn) }
  .he-wrap { overflow-x:auto }          /* a narrow window scrolls the table inside the pop-up; it never reflows */
  .he-tbl { width:100%; min-width:46rem; table-layout:fixed; border-collapse:collapse; font-size:0.88rem; margin-top:6px }          /* the first column 9rem, the six strength columns share the rest equally and are each wide enough for "Creating..." */
  .he-tbl th { color:var(--muted); font-weight:600; font-size:0.78rem; padding:6px 8px; border-bottom:1px solid var(--line); white-space:nowrap }
  .he-tbl td { white-space:nowrap }
  .he-dash { color:var(--muted) }
  .he-tbl td { padding:7px 8px; border-bottom:1px solid var(--line); height:2.4rem }
  .he-tbl th, .he-tbl td { text-align:center }
  .he-tbl th:first-child, .he-tbl td:first-child { text-align:left }
  .he-tbl button { padding:3px 12px; font-size:0.8rem }
  .he-tbl button.on { border-color:var(--accent) }
  .he-wait { color:var(--muted) }
  .he-busy { color:var(--accent) }
  .he-busy .he-d { animation:heDot 1.2s infinite; opacity:0.15 }
  .he-busy .he-d:nth-child(2) { animation-delay:0.2s } .he-busy .he-d:nth-child(3) { animation-delay:0.4s } .he-busy .he-d:nth-child(4) { animation-delay:0.6s }
  @keyframes heDot { 0%,100% { opacity:0.15 } 40% { opacity:1 } }
  .he-foot { display:flex; justify-content:flex-end; border-top:1px solid var(--line); padding-top:12px; margin-top:12px }
  .he-cap { color:var(--muted); font-size:0.8rem }
  .he-pick { display:inline-flex; border:1px solid var(--line); border-radius:6px; overflow:hidden; flex-wrap:wrap }
  .he-pick button { border:0; border-radius:0; background:var(--bg); color:var(--muted); padding:7px 12px; cursor:pointer; font-size:0.85rem; min-width:2.2rem }
  .he-pick button + button { border-left:1px solid var(--line) }
  .he-pick button.on { background:var(--accent); color:var(--on-accent); font-weight:600 }
  .he-strength { display:flex; align-items:center; flex-wrap:wrap; gap:8px 10px }
  /* the Preview button: at the right end of the row, a real outlined button in the accent colour (a soft fill on hover, a visible focus ring) */
  .he-strength .he-prev { margin-left:auto; padding:5px 14px; font-size:0.85rem; background:transparent; color:var(--accent-text); border:1px solid var(--accent); border-radius:6px; cursor:pointer }
  .he-strength .he-prev:hover { background:color-mix(in srgb, var(--accent) 14%, transparent) }
  .he-strength .he-prev:focus-visible { outline:2px solid var(--accent); outline-offset:2px }
  /* Emotion strength per person and the player's own mood words (2026-12-05) */
  .he-tab { width:100%; border-collapse:collapse; font-size:0.88rem; margin-top:10px }
  .he-tab td { padding:7px 8px; border-bottom:1px solid var(--line); vertical-align:middle }
  .he-tab td.he-n { color:var(--muted); white-space:nowrap; width:150px; overflow:hidden; text-overflow:ellipsis; max-width:150px }
  .he-tab td.he-r { width:80px; text-align:right; white-space:nowrap }
  .he-sl { display:flex; align-items:center; gap:10px }
  .he-sl input[type=range] { flex:1; max-width:260px; accent-color:var(--accent) }
  .he-val { min-width:1.5em; text-align:right; font-weight:600 }
  .he-lnk { color:var(--accent-text); font-size:0.85rem; cursor:pointer }
  .he-def { color:var(--muted); font-size:0.85rem }
  .he-tab input.he-in { width:100%; box-sizing:border-box; font-family:Consolas, monospace; font-size:0.88rem }
  .he-tab input.he-in.he-ch { border-color:var(--accent) }
  .he-moodhd { display:flex; justify-content:space-between; align-items:center; margin-bottom:8px }
  .he-moods { border-top:1px solid var(--line); padding-top:16px; margin-top:18px }
  .he-who { min-width:120px }
  /* 5.1: the moods list folds; each row's ▶ and → (the small icon buttons); the right cell has a fixed width, so Playing or a warning never moves the row */
  .he-fold { display:inline-flex; align-items:baseline; gap:8px; background:transparent; border:0; padding:2px 0; color:inherit; font:inherit; cursor:pointer }
  .he-fold:focus-visible { outline:2px solid var(--accent); outline-offset:2px; border-radius:4px }
  .he-arrow { color:var(--muted); width:0.9em }
  .he-count { color:var(--muted); font-size:0.85rem }
  .he-mtab td.he-ico { width:64px; white-space:nowrap; text-align:right }
  .he-mtab td.he-ico .key-ico + .key-ico { margin-left:4px }
  .he-mtab td.he-mr { width:8.5rem; max-width:8.5rem; overflow:hidden; text-overflow:ellipsis }
  .he-mtab .he-herr { display:block; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; text-align:left }
  .key-ico:disabled { opacity:0.45; cursor:default; color:var(--muted); border-color:var(--line) }
"""

JS = r"""// ---------------- Hear emotions (Breeze emotion strength) ----------------
let hePc = 'this', heData = null, heVoice = 'man', heText = null, heErr = '', heAudio = null, hePlaying = '', heTimer = null, heFrom = null, heStarting = false;
function heWarnText() {
  const n = (heText || '').trim().split(/\s+/).filter(Boolean).length;
  return n < HE_WORDS.minWords ? HE_WORDS.tooShort : n > HE_WORDS.maxWords ? HE_WORDS.tooLong : '';
}
function heStrengthBlock(k, i) {
  if (!i || i.activeModel !== 'breeze' || !i.installed || typeof vcOv === 'undefined' || !vcOv) return '';
  const cur = vcOv.emotionStrength || HE_DEFAULT, W = HE_WORDS;
  let h = '<div class="vc-sub vc-takes"><div class="vc-lab">' + esc(W.setting) + '</div><div class="vc-inline he-strength"><span class="he-who">' + esc(W.everyone) + '</span><span class="he-cap">' + esc(W.low) + '</span><div class="he-pick" role="radiogroup" aria-label="' + esc(W.setting) + '">';
  for (let n = 1; n <= 10; n++) h += '<button role="radio" aria-checked="' + (n === cur) + '" class="' + (n === cur ? 'on' : '') + '" onclick="heSetStrength(' + n + ')">' + n + '</button>';
  h += '</div><span class="he-cap">' + esc(W.high) + '</span>' + (k === 'this' || i.online !== false && i.state !== 'unreachable' ? '<button class="ghost he-prev" onclick="heOpen(\'' + jsq(k) + '\')">&#9654; ' + esc(W.open) + '</button>' : '') + '</div><p class="lm-muted" style="margin:8px 0 0">' + esc(W.hint) + '</p>' +
    hePeopleBlock() + heMoodsBlock(k, i) + '</div>';
  return h;
}
// ---- Emotion strength per person, and the words each mood becomes (2026-12-05) ----
// The lists come with the Voice tab's data (vcOv.emotionPeople, vcOv.moodWords, vcOv.recentNames); every change is saved at once (no Save button, no note).
let heAdding = false, heMoodTimers = {};
function heBold(s) { return esc(s).replace(/\*\*(.+?)\*\*/g, '<b>$1</b>'); }
function heSlider(v, attrs) { return '<div class="he-sl"><input type="range" min="1" max="' + HE_MAX + '" step="1" value="' + v + '" ' + attrs + ' oninput="this.nextElementSibling.textContent = this.value"><span class="he-val">' + v + '</span></div>'; }
function hePeopleBlock() {
  const W = HE_WORDS, ppl = (vcOv && vcOv.emotionPeople) || [];
  let h = '';
  if (ppl.length || heAdding) {
    h += '<table class="he-tab"><tbody>' + ppl.map((p, n) => '<tr><td class="he-n" title="' + esc(p.name) + '">' + esc(p.name) + '</td><td>' + heSlider(p.strength, 'aria-label="' + esc(W.setting + ' · ' + p.name) + '" onchange="hePersonAt(' + n + ', this.value)"') +
      '</td><td class="he-r"><a class="he-lnk" onclick="hePersonAt(' + n + ', null)">' + esc(W.reset) + '</a></td></tr>').join('');
    if (heAdding) h += '<tr><td class="he-n"><input type="text" id="heAddName" list="heNames" placeholder="' + esc(W.name) + '" maxlength="80" onkeydown="if (event.key === \'Enter\') heAddSave()"><datalist id="heNames">' +
      ((vcOv && vcOv.recentNames) || []).map(n => '<option value="' + esc(n) + '">').join('') + '</datalist></td><td>' + heSlider((vcOv && vcOv.emotionStrength) || HE_DEFAULT, 'id="heAddStrength" aria-label="' + esc(W.setting) + '" onchange="heAddSave()"') +
      '</td><td class="he-r"><a class="he-lnk" onclick="heAddCancel()">' + esc(W.cancel) + '</a></td></tr>';
    h += '</tbody></table>';
  }
  h += '<p class="lm-muted" style="margin:6px 0 0">' + heBold(W.peopleNote) + '</p><div style="margin-top:8px"><button class="ghost" onclick="heAddOpen()"' + (heAdding ? ' disabled' : '') + '>' + esc(W.addPerson) + '</button></div>';
  return h;
}
// How each mood sounds (5.1, design/mockup-moods-fold-and-more.html): folded by default with its count (the shared fold rule: the person's own click wins); opened, Reset all at the
// right of the heading, the line, then the rows. Each row: the words, ▶ Hear it (one short line said with what is typed, on this card's Breeze; ■ stops it), → Try it in Quick Test,
// then Default / Reset, or "Playing" while its sample is made and played, or the amber reason it failed (the same cell, so nothing moves).
const HE_MOODS_FOLD = 'voice-moods';
let heHear = { n: -1, ctl: null, audio: null, url: '' }, heHearErr = {}, heMoodPc = 'this', heMoodCan = false;
function heMoodsCount() {
  const mine = (vcOv && vcOv.moodWords) || {}, c = HE_MOODS.filter(m => mine[m.key]).length, W = HE_WORDS;
  return (c ? W.moodsChanged.replace('{c}', c) : W.moodsCount).replace('{n}', HE_MOODS.length);
}
function heMoodsOpen() { return typeof mpFoldOpen === 'function' ? mpFoldOpen(HE_MOODS_FOLD, false) : false; }          // (the shared fold rule, steps_ui.py)
function heMoodsToggle() { if (typeof mpFoldSet === 'function') mpFoldSet(HE_MOODS_FOLD, !heMoodsOpen()); heRedraw(); }
function heMoodsBlock(k, i) {
  const W = HE_WORDS, mine = (vcOv && vcOv.moodWords) || {}, open = heMoodsOpen();
  heMoodPc = k || 'this';
  heMoodCan = !!(i && i.activeModel === 'breeze' && i.state === 'ready' && i.online !== false);
  let h = '<div class="he-moods"><div class="he-moodhd"><button type="button" class="he-fold" aria-expanded="' + open + '" onclick="heMoodsToggle()"><span class="he-arrow">' + (open ? '&#9662;' : '&#9656;') + '</span>' +
    '<span class="vc-lab" style="margin:0">' + esc(W.moodsTitle) + '</span><span class="he-count" id="heMoodsCount">' + esc(heMoodsCount()) + '</span></button>' +
    (open ? '<button class="ghost" onclick="heMoodsResetAll()">' + esc(W.resetAll) + '</button>' : '') + '</div>';
  if (!open) return h + '</div>';
  h += '<p class="lm-muted" style="margin:0 0 8px">' + esc(W.moodsNote) + '</p><table class="he-tab he-mtab"><tbody>';
  HE_MOODS.forEach((m, n) => {
    const ch = !!mine[m.key];
    h += '<tr><td class="he-n">' + esc(m.name) + '</td><td><input type="text" class="he-in' + (ch ? ' he-ch' : '') + '" id="heMood' + n + '" maxlength="' + HE_MOOD_MAX + '" aria-label="' + esc(m.name) + '" value="' + esc(mine[m.key] || m.words) +
      '" oninput="heMoodTyped(' + n + ')" onblur="heMoodSave(' + n + ', true)"></td><td class="he-ico">' + heHearBtn(n) +
      '<button type="button" class="key-ico" title="' + esc(W.tryIt) + '" aria-label="' + esc(W.tryIt) + '" onclick="heTryMood(' + n + ')">&#8594;</button></td><td class="he-r he-mr" id="heMoodR' + n + '">' + heMoodRight(n, ch) + '</td></tr>';
  });
  return h + '</tbody></table></div>';
}
function heHearBtn(n) {
  const W = HE_WORDS, on = heHear.n === n, t = heMoodCan ? W.hearIt : W.startToHear;
  return '<button type="button" class="key-ico he-hear" id="heMoodP' + n + '" title="' + esc(t) + '" aria-label="' + esc(on ? W.playing : W.hearIt) + '"' + (heMoodCan || on ? '' : ' disabled') + ' onclick="heHearMood(' + n + ')">' + (on ? '&#9632;' : '&#9654;') + '</button>';
}
function heMoodRight(n, ch) {
  if (heHear.n === n) return '<span class="he-def">' + esc(HE_WORDS.playing) + '</span>';
  if (heHearErr[n]) return mpWarn(heHearErr[n], { tag: 'span', cls: 'he-herr' });
  return ch ? '<a class="he-lnk" onclick="heMoodReset(' + n + ')">' + esc(HE_WORDS.reset) + '</a>' : '<span class="he-def">' + esc(HE_WORDS.default) + '</span>';
}
function heMoodChanged(n) { const el = document.getElementById('heMood' + n), m = HE_MOODS[n], v = el ? el.value.trim().replace(/\s+/g, ' ') : ''; return !!v && !!m && v !== m.words; }
function heHearShow(n) {
  const b = document.getElementById('heMoodP' + n); if (b) b.outerHTML = heHearBtn(n);
  const r = document.getElementById('heMoodR' + n); if (r) r.innerHTML = heMoodRight(n, heMoodChanged(n));
}
function heHearStop() {
  const was = heHear.n;
  if (heHear.ctl) { try { heHear.ctl.abort(); } catch (e) {} }
  if (heHear.audio) { try { heHear.audio.pause(); } catch (e) {} }
  if (heHear.url) { try { URL.revokeObjectURL(heHear.url); } catch (e) {} }
  heHear = { n: -1, ctl: null, audio: null, url: '' };
  if (was >= 0) heHearShow(was);
}
// ▶: one short line with this row's words as typed (even before they save). One at a time: pressing another stops the first; pressing ■ stops this one.
async function heHearMood(n) {
  if (heHear.n === n) { heHearStop(); return; }
  heHearStop();
  const el = document.getElementById('heMood' + n), m = HE_MOODS[n];
  if (!m || !heMoodCan) return;
  const ctl = new AbortController(), me = { n: n, ctl: ctl, audio: null, url: '' };
  heHear = me; delete heHearErr[n]; heHearShow(n);
  let why = '';
  try {
    const r = await fetch('/config/voice/mood-sample', { method: 'POST', headers: { 'Content-Type': 'application/json' }, signal: ctl.signal,
                                                         body: JSON.stringify({ key: m.key, words: el ? el.value : '', pc: heMoodPc }) });
    if (!r.ok) { let d = {}; try { d = await r.json(); } catch (e) {} why = String(d.detail || ('Something went wrong (' + r.status + ')')); }
    else {
      const blob = await r.blob();
      if (heHear !== me) return;
      me.url = URL.createObjectURL(blob); me.audio = new Audio(me.url);
      const done = () => { if (heHear === me) heHearStop(); };
      me.audio.onended = done; me.audio.onerror = done;
      const p = me.audio.play(); if (p && p.catch) p.catch(done);
      return;
    }
  } catch (e) {
    if (heHear !== me) return;          // (stopped, or another one pressed)
    why = String((e && e.message) || '');
  }
  if (heHear !== me) return;
  heHearErr[n] = HE_WORDS.hearFailed.replace('{why}', why.indexOf(' · ') > 0 ? why.split(' · ').slice(1).join(' · ').replace(/[.\s]+$/, '') : why.replace(/[.\s]+$/, ''));
  heHear = { n: -1, ctl: null, audio: null, url: '' };
  heHearShow(n);
}
// →: Quick Test, Try a provider, with this mood turned on in the voice box (picked once a reply is there).
function heTryMood(n) {
  const m = HE_MOODS[n];
  if (!m) return;
  heHearStop();
  showMainTab('quick');
  if (typeof qsShow === 'function') qsShow('provider');
  if (typeof qtWantMood === 'function') qtWantMood(m.key);
}
function heTook(j) {
  if (!j || !vcOv) return;
  vcOv.emotionPeople = j.people || [];
  vcOv.moodWords = {}; (j.moods || []).forEach(m => { if (m.changed) vcOv.moodWords[m.key] = m.words; });
  if (j.recentNames) vcOv.recentNames = j.recentNames;
}
function heRedraw() { const ae = document.activeElement; if (ae && ae.blur) ae.blur(); vcRender(); }
async function hePersonAt(n, v) {
  const p = ((vcOv && vcOv.emotionPeople) || [])[n];
  if (!p) return;
  try { heTook(await lmPost('/config/voice/emotion-people', { name: p.name, strength: v === null ? null : Number(v) })); } catch (e) {}
  heRedraw();
}
function heAddOpen() { heAdding = true; heRedraw(); const el = document.getElementById('heAddName'); if (el) el.focus(); }
function heAddCancel() { heAdding = false; heRedraw(); }
async function heAddSave() {
  const el = document.getElementById('heAddName'), sl = document.getElementById('heAddStrength'), name = el ? el.value.trim() : '';
  if (!name) return;
  try { heTook(await lmPost('/config/voice/emotion-people', { name: name, strength: Number(sl ? sl.value : HE_DEFAULT) })); heAdding = false; } catch (e) {}
  heRedraw();
}
function heMoodShow(n) {
  const el = document.getElementById('heMood' + n), m = HE_MOODS[n];
  if (!el || !m) return;
  const v = el.value.trim().replace(/\s+/g, ' '), ch = !!v && v !== m.words;
  el.classList.toggle('he-ch', ch);
  const r = document.getElementById('heMoodR' + n); if (r) r.innerHTML = heMoodRight(n, ch);
}
function heMoodTyped(n) { if (heHearErr[n]) { delete heHearErr[n]; } heMoodShow(n); clearTimeout(heMoodTimers[n]); heMoodTimers[n] = setTimeout(() => heMoodSave(n, false), 700); }
async function heMoodSave(n, left) {
  clearTimeout(heMoodTimers[n]);
  const el = document.getElementById('heMood' + n), m = HE_MOODS[n];
  if (!el || !m) return;
  const v = el.value.trim().replace(/\s+/g, ' ');
  if (left && !v) { el.value = m.words; heMoodShow(n); }          // an empty entry is not allowed: the built-in words come back
  if ((v || m.words) === (((vcOv && vcOv.moodWords) || {})[m.key] || m.words)) return;          // nothing new to save
  try { heTook(await lmPost('/config/voice/mood-words', { key: m.key, words: v })); } catch (e) {}
  const c = document.getElementById('heMoodsCount'); if (c) c.textContent = heMoodsCount();
}
async function heMoodReset(n) {
  const m = HE_MOODS[n];
  if (!m) return;
  try { heTook(await lmPost('/config/voice/mood-words', { key: m.key, words: null })); } catch (e) {}
  heRedraw();
}
async function heMoodsResetAll() {
  try { heTook(await lmPost('/config/voice/mood-words/reset-all')); } catch (e) {}
  heRedraw();
}
async function heSetStrength(n) {
  if (vcOv) vcOv.emotionStrength = n;
  vcRender();
  try { await lmPost('/config/voice/emotion-strength', { strength: n }); } catch (e) {}
}
function heStop() { if (heAudio) { try { heAudio.pause(); } catch (e) {} heAudio = null; } hePlaying = ''; }
function hePlay(ei, n) {
  const key = heVoice + ':' + ei + ':' + n;
  if (hePlaying === key) { heStop(); heDraw(); return; }
  heStop();
  hePlaying = key;
  const a = new Audio('/config/voice/emotion-samples/audio?voice=' + heVoice + '&emotion=' + ei + '&number=' + n + '&pc=' + encodeURIComponent(hePc));
  heAudio = a;
  a.onended = a.onerror = () => { if (heAudio === a) { heStop(); heDraw(); } };
  const p = a.play(); if (p && p.catch) p.catch(() => { if (heAudio === a) { heStop(); heDraw(); } });
  heDraw();
}
function heCell(s, ei, ni) {
  const st = s ? s.cells[ei][ni] : '', n = HE_NUMBERS[ni], W = HE_WORDS;
  if (st === 'ready') return '<button class="ghost' + (hePlaying === heVoice + ':' + ei + ':' + n ? ' on' : '') + '" onclick="hePlay(' + ei + ', ' + n + ')">' + esc(W.play) + '</button>';
  if (st === 'creating') return '<span class="he-busy">' + esc(W.creating) + '<span class="he-d">.</span><span class="he-d">.</span><span class="he-d">.</span></span>';
  if (st === 'waiting') return '<span class="he-wait">' + esc(W.waiting) + '</span>';
  if (st === 'failed') return '<span style="color:var(--warn)">' + esc(W.failed) + '</span>';
  return '';
}
function heDraw() {
  const m = document.getElementById('heModal');
  if (!m || m.style.display === 'none' || !heData) return;
  const W = HE_WORDS, d = heData, s = d.sets[heVoice] || null, busy = d.busy;
  if (heText === null) heText = d.sentence;
  const bad = heWarnText();
  const ae = document.activeElement, keep = ae && ae.id === 'heSentence' ? ae.selectionStart : null;
  let h = '<div class="op-modal-box he-box" role="dialog" aria-modal="true" aria-labelledby="heTitle" tabindex="-1" id="heBox"><h3 id="heTitle">' + esc(W.title) + '</h3><p class="he-intro">' + esc(W.intro) + '</p>';
  if (!d.breezeReady) {
    h += '<div class="he-row">' + mpWarn(W.notRunning, { tag: 'span' }) + '<button class="primary"' + (heStarting ? ' disabled' : '') + ' onclick="heStart()">' + esc(W.start) + '</button></div>';
  }
  h += '<div class="he-row"><label>' + esc(W.voice) + '</label><div class="he-seg" role="radiogroup" aria-label="' + esc(W.voice) + '">' +
    ['man', 'woman'].map(v => '<button role="radio" aria-checked="' + (heVoice === v) + '" class="' + (heVoice === v ? 'on' : '') + '" onclick="heSetVoice(\'' + v + '\')">' + esc(W[v]) + '</button>').join('') + '</div></div>';
  h += '<div class="he-row" style="margin-bottom:6px"><label for="heSentence">' + esc(W.sentence) + '</label></div>' +
    '<div class="he-line"><input type="text" id="heSentence" value="' + esc(heText) + '" oninput="heText = this.value; heDraw()" onkeydown="if (event.key === \'Enter\') heMake()"><button class="primary" id="heMakeBtn"' + (busy || bad || !d.breezeReady ? ' disabled' : '') + ' onclick="heMake()">' + esc(W.make) + '</button></div>' +
    '<div class="he-status' + ((bad || heErr || d.updateNeeded) ? ' he-bad' : '') + '">' + ((bad || heErr || d.updateNeeded ? mpWarn(bad || heErr || W.update.replace('{device}', d.device || hePc), { tag: 'span' }) : '') || (busy ? esc((hePc === 'this' ? W.count : W.countDevice.replace('{device}', d.device || hePc)).replace('{n}', (d.sets[heVoice] || { ready: 0 }).ready)) : '')) + '</div>';
  h += '<div class="he-wrap"><table class="he-tbl"><colgroup><col style="width:9rem">' + HE_NUMBERS.map(() => '<col>').join('') + '</colgroup><thead><tr><th></th>' + HE_NUMBERS.map((n, ni) => '<th>' + esc(ni === 0 ? W.one : String(n)) + '</th>').join('') + '</tr></thead><tbody>' +
    W.emotions.map((e, ei) => '<tr><td>' + esc(e) + '</td>' + HE_NUMBERS.map((n, ni) => '<td>' + heCell(s, ei, ni) + '</td>').join('') + '</tr>').join('');
  h += '<tr class="he-avg"><td><b>' + esc(W.average) + '</b></td>' + HE_NUMBERS.map((n, ni) => '<td>' + (s && s.averages && s.averages[ni] ? '<b>' + esc(s.averages[ni]) + '</b>' : '<span class="he-dash">&ndash;</span>') + '</td>').join('') + '</tr>';          // (there from the first paint, dashes until the column has its figure)
  h += '</tbody></table></div><div class="he-foot"><button class="primary" onclick="heClose()">' + esc(W.close) + '</button></div></div>';
  m.innerHTML = h;
  if (keep !== null) { const el = document.getElementById('heSentence'); if (el) { el.focus(); try { el.setSelectionRange(keep, keep); } catch (e) {} } }
}
async function heRefresh() {
  const m = document.getElementById('heModal');
  if (!m || m.style.display === 'none') return;
  try { const j = await (await fetch('/config/voice/emotion-samples?pc=' + encodeURIComponent(hePc))).json(); if (j && j.sets && j.pc === hePc) heData = j; } catch (e) {}
  if (heData && heData.breezeReady) heStarting = false;
  heDraw();
  clearTimeout(heTimer);
  if (heData && (heData.busy || !heData.breezeReady)) heTimer = setTimeout(heRefresh, heData.busy ? 1000 : 2000);
}
async function heOpen(pc) {
  const m = document.getElementById('heModal');
  if (!m) return;
  hePc = pc || 'this'; heData = null;
  heFrom = document.activeElement; heErr = ''; heText = null;
  m.style.display = 'flex';
  const box = document.getElementById('heBox'); if (box && box.focus) box.focus();
  await heRefresh();
}
function heClose() {
  const m = document.getElementById('heModal');
  if (!m || m.style.display === 'none') return;
  heStop(); clearTimeout(heTimer);
  fetch('/config/voice/emotion-samples/stop', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-MultiProxy': '1' }, body: JSON.stringify({ pc: hePc }) }).catch(() => {});
  m.style.display = 'none'; m.innerHTML = '';
  if (heFrom && document.body.contains(heFrom) && heFrom.focus) heFrom.focus();
  heFrom = null;
}
function heSetVoice(v) { heVoice = v; heStop(); heDraw(); }
async function heMake() {
  if (heWarnText() || (heData && heData.busy)) return;
  heErr = ''; heStop();
  try { await lmPost('/config/voice/emotion-samples/make', { pc: hePc, voice: heVoice, sentence: heText }); }
  catch (e) { heErr = e.message || ''; }
  await heRefresh();
}
async function heStart() {
  heStarting = true; heErr = ''; heDraw();
  try { await (hePc === 'this' ? lmPost('/config/voice/start') : lmPost('/config/voice/pc/start', { id: hePc, wait: true })); } catch (e) { heErr = e.message || ''; }
  heStarting = false;
  await heRefresh();
}
document.addEventListener('keydown', e => {
  const m = document.getElementById('heModal');
  if (!m || m.style.display === 'none') return;
  if (e.key === 'Escape' && !heData) { e.preventDefault(); heClose(); }          // (only while nothing has been drawn yet, so a failed first read is never stuck)
});
"""

JS = ("const HE_WORDS = " + json.dumps({**WORDS, "minWords": MIN_WORDS, "maxWords": MAX_WORDS}) + ";\nconst HE_NUMBERS = " + json.dumps(list(NUMBERS)) + ";\n" +
      "const HE_MOODS = " + json.dumps([{"key": k, "name": mood_name(k), "words": DIRECTIONS[k]} for k in MOOD_ORDER]) + ";\nconst HE_MAX = " + str(EMOTION_STRENGTH_MAX) + ";\nconst HE_DEFAULT = " + str(EMOTION_STRENGTH_DEFAULT) + ";\n" +
      "const HE_MOOD_MAX = " + str(MOOD_WORDS_MAX) + ";\n" + JS)
