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
from fastapi.responses import FileResponse, JSONResponse

import voice_clips
from courier_client import CourierTooOld
from voice_engine import EMOTION_STRENGTH_DEFAULT, EMOTION_STRENGTH_MAX, VoiceEngine, VoiceEngineError, clean_strength

REFERENCES = Path(__file__).resolve().parent / "voice-samples" / "references"
EMOTIONS = (("Angry", "emotion:anger"), ("Amused", "emotion:amusement"), ("Afraid", "emotion:fear"), ("Sad", "emotion:sadness"), ("Whispering", "style:whispering"))   # the directions MultiProxy already sends (voice_engine.DIRECTIONS)
NUMBERS = (1, 2, 3, 5, 7, 10)
VOICES = ("man", "woman")
TOTAL = len(EMOTIONS) * len(NUMBERS)
DEFAULT_SENTENCE = "I never expected to find you here, not after everything that happened."
MIN_WORDS, MAX_WORDS = 10, 40
SAMPLE_SEED = 2026            # the same seed for every sample, so the numbers are the only thing that differs between two of them
FOLDER_NAME = "voice-emotion-samples"
DEVICES_DIR = "devices"         # inside FOLDER_NAME: one sub-folder per device, so one device's set is never mixed with another's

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
    "one": "1 (how it sounds now)",
    "waiting": "waiting", "creating": "Creating", "play": "Play",
    "failed": "Couldn't make this one",
    "update": "Courier needs update · Update Courier on `{device}` to hear emotions.",
    "countDevice": "Creating samples on {device}: {n} of 30 ready",
    "average": "Average time",
    "close": "Close",
}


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

    async def _make(self, tag: str, sentence: str, ref: bytes, words: str, number: int) -> bytes:
        """One sample's sound, from this PC's own Breeze."""
        res = await self.engine.speak_sample(f"<|{tag}|> {sentence}", ref, words, number, seed=SAMPLE_SEED)
        wav = res.wav
        if not wav and res.path:
            wav = Path(res.path).read_bytes()
        return wav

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

    async def _make(self, tag: str, sentence: str, ref: bytes, words: str, number: int) -> bytes:
        body = {"text": sentence, "tag": tag, "strength": number, "seed": SAMPLE_SEED, "ref_b64": base64.b64encode(ref).decode("ascii"), "words": words}
        wav, _headers = await self.remote.sample(self.pc, body)
        return wav


def setup(app: FastAPI, engine: VoiceEngine, settings_dir: Callable[[], str], remote=None) -> Samples:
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


PANE_HTML = """<div id="heModal" class="op-modal" style="display:none" onclick="if (event.target === this) heClose()"></div>"""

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
"""

JS = r"""// ---------------- Hear emotions (Breeze emotion strength) ----------------
let hePc = 'this', heData = null, heVoice = 'man', heText = null, heErr = '', heAudio = null, hePlaying = '', heTimer = null, heFrom = null, heStarting = false;
function heWarnText() {
  const n = (heText || '').trim().split(/\s+/).filter(Boolean).length;
  return n < HE_WORDS.minWords ? HE_WORDS.tooShort : n > HE_WORDS.maxWords ? HE_WORDS.tooLong : '';
}
function heStrengthBlock(k, i) {
  if (!i || i.activeModel !== 'breeze' || !i.installed || typeof vcOv === 'undefined' || !vcOv) return '';
  const cur = vcOv.emotionStrength || 1, W = HE_WORDS;
  let h = '<div class="vc-sub vc-takes"><div class="vc-lab">' + esc(W.setting) + '</div><div class="vc-inline he-strength"><span class="he-cap">' + esc(W.low) + '</span><div class="he-pick" role="radiogroup" aria-label="' + esc(W.setting) + '">';
  for (let n = 1; n <= 10; n++) h += '<button role="radio" aria-checked="' + (n === cur) + '" class="' + (n === cur ? 'on' : '') + '" onclick="heSetStrength(' + n + ')">' + n + '</button>';
  h += '</div><span class="he-cap">' + esc(W.high) + '</span>' + (k === 'this' || i.online !== false && i.state !== 'unreachable' ? '<button class="ghost he-prev" onclick="heOpen(\'' + jsq(k) + '\')">&#9654; ' + esc(W.open) + '</button>' : '') + '</div><p class="lm-muted" style="margin:8px 0 0">' + esc(W.hint) + '</p></div>';
  return h;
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
  try { await (hePc === 'this' ? lmPost('/config/voice/start') : lmPost('/config/voice/pc/start', { id: hePc })); } catch (e) { heErr = e.message || ''; }
  heStarting = false;
  await heRefresh();
}
document.addEventListener('keydown', e => {
  const m = document.getElementById('heModal');
  if (!m || m.style.display === 'none') return;
  if (e.key === 'Escape') { e.preventDefault(); heClose(); }
});
"""

JS = ("const HE_WORDS = " + json.dumps({**WORDS, "minWords": MIN_WORDS, "maxWords": MAX_WORDS}) + ";\nconst HE_NUMBERS = " + json.dumps(list(NUMBERS)) + ";\n" + JS)
