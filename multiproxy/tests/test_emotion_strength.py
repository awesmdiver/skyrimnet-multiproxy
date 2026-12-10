"""Breeze "Emotion strength" and the Hear emotions samples (2026-11-20)."""
import asyncio
import json
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import steps_ui
import voice_emotions as em
import voice_engine as ve
import voice_remote
from tests.test_voice_models import fake_models  # noqa: F401
from tests.voice_helpers import make_engine

ROOT = Path(__file__).resolve().parent.parent


# ---- the setting and the request ------------------------------------------------------------------------------------------------------------
def test_the_default_is_four_and_numbers_are_brought_into_one_to_ten():
    assert (ve.EMOTION_STRENGTH_MIN, ve.EMOTION_STRENGTH_DEFAULT, ve.EMOTION_STRENGTH_MAX) == (1, 4, 10)
    for raw, want in ((None, 4), ("x", 4), (0, 1), (-4, 1), (1, 1), (3, 3), ("7", 7), (10, 10), (11, 10), (99, 10), (2.6, 3), (float("nan"), 4)):
        assert ve.clean_strength(raw) == want, raw


@pytest.mark.asyncio
async def test_the_setting_is_saved_and_read_back_by_a_new_engine(tmp_path):
    engine, src, _ = make_engine(tmp_path)
    assert engine.emotion_strength == 4 and engine.status()["emotionStrength"] == 4
    assert engine.set_emotion_strength(4) == 4 and engine.set_emotion_strength(40) == 10 and engine.set_emotion_strength("junk") == 4
    engine.set_emotion_strength(6)
    again, _, _ = make_engine(tmp_path)
    assert again.emotion_strength == 6
    again.set_emotion_strength(1)
    third, _, _ = make_engine(tmp_path)
    assert third.emotion_strength == 1, "a picked 1 is kept"
    await third.close()
    await engine.close()
    await again.close()


@pytest.mark.asyncio
async def test_the_body_carries_guidance_scale_only_with_a_direction_and_a_setting_above_one(tmp_path):
    engine, src, _ = make_engine(tmp_path)
    fake_models(engine, src)
    await engine.select_model("breeze")
    words, tagged, plain = "Some words.", "<|emotion:fear|>Stay close.", "Stay close."
    assert engine._speech_body(tagged, b"x", None, None, None, None, words)["guidance_scale"] == 4.0, "untouched: 4 reaches the engine"
    engine.set_emotion_strength(1)
    assert "guidance_scale" not in engine._speech_body(tagged, b"x", None, None, None, None, words)
    engine.set_emotion_strength(5)
    b = engine._speech_body(tagged, b"x", None, None, None, None, words)
    assert b["guidance_scale"] == 5.0 and isinstance(b["guidance_scale"], float) and "instruct" in b
    assert "guidance_scale" not in engine._speech_body(plain, b"x", None, None, None, None, words), "no direction, no cost"
    assert "guidance_scale" not in engine._speech_body("<|sfx:sigh|>Ahem.", b"x", None, None, None, None, words)
    # a number sent with the line (from the main device) wins over this device's own; 1 sends nothing
    assert engine._speech_body(tagged, b"x", None, None, None, None, words, 3)["guidance_scale"] == 3.0
    assert "guidance_scale" not in engine._speech_body(tagged, b"x", None, None, None, None, words, 1)
    await engine.select_model("qwen3tts")
    assert "guidance_scale" not in engine._speech_body(tagged, b"x", None, None, None, None, words), "only Breeze takes directions"
    await engine.close()


class _Client:
    def __init__(self):
        self.bodies = []

    async def voice_speak(self, body, dest, timeout=60):
        self.bodies.append(body)
        Path(dest).write_bytes(b"RIFF")
        return {}


@pytest.mark.asyncio
async def test_a_line_for_another_device_carries_the_setting(tmp_path):
    client = _Client()
    remote = type("R", (), {"client": client, "online": True, "report": {"voice": {"ready": True, "state": "ready"}}})()
    strength = [1]
    eng = voice_remote.RemoteVoiceEngine(type("Rs", (), {"_courier": lambda self, pc: remote})(), lambda: "pc2", lambda: tmp_path, strength_fn=lambda: strength[0])
    await eng.synthesize("<|emotion:fear|>Run.", None)
    assert client.bodies[-1]["guidance_scale"] == 1, "1 is sent, or that device would use its own 4"
    strength[0] = 4
    await eng.synthesize("<|emotion:fear|>Run.", None)
    assert client.bodies[-1]["guidance_scale"] == 4


def test_the_courier_hands_the_number_on_to_its_engine():
    src = (ROOT / "voice_courier.py").read_text(encoding="utf-8")
    assert 'guidance_scale=body.get("guidance_scale")' in src


# ---- the sentence ---------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("n,ok", [(9, False), (10, True), (25, True), (40, True), (41, False), (0, False)])
def test_sentence_limits_count_words_not_characters(n, ok):
    text = " ".join(["word"] * n)
    assert (em.sentence_problem(text) == "") is ok
    if not ok and n:
        assert em.sentence_problem(text) == (em.WORDS["tooShort"] if n < 10 else em.WORDS["tooLong"])


def test_the_starting_sentence_is_twelve_words_and_fine():
    assert em.word_count(em.DEFAULT_SENTENCE) == 12 and em.sentence_problem(em.DEFAULT_SENTENCE) == ""
    assert em.sentence_problem("a" * 400) == em.WORDS["tooShort"], "one very long word is still one word"


def test_the_words_are_the_approved_ones():
    w = em.WORDS
    assert (w["setting"], w["open"], w["title"], w["make"]) == ("Emotion strength", "Preview", "Preview", "Make samples")
    assert w["hint"] == "Adds deeper feeling to emotional lines but takes a little longer to say; every PC is different, so try a few numbers."
    assert w["intro"] == "Listen to the same line at different strengths to find the number you like best."
    assert w["sentence"] == "The line you will hear; feel free to type your own (10 to 40 words):"
    assert w["tooShort"] == "Line too short · Add a few more words so the feeling is easier to hear." and w["tooLong"] == "Line too long · Keep your line to 40 words or fewer."
    assert w["count"].format(n=8) == "Creating samples on your PC: 8 of 30 ready"
    assert w["notRunning"] == "Breeze not running · Breeze isn't running right now—would you like to start it?" and w["start"] == "Start Breeze"
    assert w["one"] == "1" and (w["waiting"], w["creating"], w["play"]) == ("waiting", "Creating", "Play")
    assert w["average"] == "Average time" and (w["voice"], w["man"], w["woman"]) == ("Voice", "Man", "Woman")


# ---- the samples ----------------------------------------------------------------------------------------------------------------------------
class FakeEngine:
    def __init__(self, tmp_path, ready=True):
        self.model_key, self.state, self.emotion_strength = "breeze", "ready" if ready else "stopped", 1
        self._state = {}
        self.calls = []
        self.logs = []
        self.clock = [0.0]
        self.fail_at = set()

    def _read_state(self):
        return dict(self._state)

    def _write_state(self, **c):
        self._state.update(c)

    def log(self, m):
        self.logs.append(m)

    def set_emotion_strength(self, v):
        self.emotion_strength = ve.clean_strength(v)
        return self.emotion_strength

    async def speak_sample(self, text, ref, words, strength, *, seed=None, timeout=90):
        self.calls.append((text, strength, words, len(ref), seed))
        if len(self.calls) in self.fail_at:
            raise ve.VoiceEngineError(502, "no")
        await asyncio.sleep(0)
        self.clock[0] += 0.5 + 0.1 * len(self.calls) if len(self.calls) > 1 else 5.0       # the first one is slow: the engine is warming up
        return ve.SpeechResult(wav=b"RIFF" + bytes([len(self.calls)]))


def rig(tmp_path, ready=True):
    eng = FakeEngine(tmp_path, ready)
    app = FastAPI()
    samples = em.setup(app, eng, lambda: str(tmp_path / "settings"))
    samples.clock = lambda: eng.clock[0]
    return eng, samples, app


async def finish(samples):
    await asyncio.wait_for(samples.task, 10)


@pytest.mark.asyncio
async def test_thirty_samples_in_row_order_each_with_its_direction_and_number(tmp_path):
    eng, samples, _ = rig(tmp_path)
    st = samples.start("man", em.DEFAULT_SENTENCE)
    assert st["busy"] and st["sets"]["man"]["total"] == 30
    await finish(samples)
    assert len(eng.calls) == 30
    order = [(c[0].split("|>")[0] + "|>", c[1]) for c in eng.calls]
    tags = ["<|emotion:anger|>", "<|emotion:amusement|>", "<|emotion:fear|>", "<|emotion:sadness|>", "<|style:whispering|>"]
    assert order == [(t, n) for t in tags for n in (1, 2, 3, 4, 7, 10)], "row by row, numbers left to right"
    assert all(c[0].endswith(em.DEFAULT_SENTENCE) and c[4] == em.SAMPLE_SEED for c in eng.calls)
    assert "I never expected" in eng.calls[0][2] or eng.calls[0][2], "the words the clip says go with it"
    s = samples.state()["sets"]["man"]
    assert s["ready"] == 30 and not samples.busy() and all(x == "ready" for row in s["cells"] for x in row)
    assert (tmp_path / "settings" / em.FOLDER_NAME / "man" / "e0-n1.wav").is_file()


@pytest.mark.asyncio
async def test_the_count_is_real_and_cells_move_from_waiting_to_creating_to_ready(tmp_path):
    eng, samples, _ = rig(tmp_path)
    gate = asyncio.Event()
    real = eng.speak_sample

    async def slow(*a, **k):
        if len(eng.calls) == 2:
            await gate.wait()
        return await real(*a, **k)
    eng.speak_sample = slow
    samples.start("woman", em.DEFAULT_SENTENCE)
    for _ in range(50):
        await asyncio.sleep(0.01)
        if len(eng.calls) == 3:
            break
    s = samples.state()["sets"]["woman"]
    assert s["ready"] == 2 and s["cells"][0][:4] == ["ready", "ready", "creating", "waiting"] and s["cells"][4][5] == "waiting" and s["averages"] is None
    gate.set()
    await finish(samples)


@pytest.mark.asyncio
async def test_the_average_row_comes_only_when_all_thirty_are_ready_and_leaves_the_first_sample_out(tmp_path):
    eng, samples, _ = rig(tmp_path)
    samples.start("man", em.DEFAULT_SENTENCE)
    await finish(samples)
    s = samples.sets["man"]
    avg = s.averages()
    assert len(avg) == 6 and all(a.endswith(" s") and "." in a for a in avg)
    first = s.cells[0][0]["seconds"]
    assert first == 5.0
    # column 1 averages the other four emotions only: the 5 s warm-up sample is not in it
    col = [s.cells[e][0]["seconds"] for e in range(1, 5)]
    assert avg[0] == f"{sum(col) / 4:.1f} s"
    s.cells[2][3]["state"] = "failed"
    assert s.averages() is None


@pytest.mark.asyncio
async def test_a_second_voice_keeps_the_first_set_and_only_one_runs_at_a_time(tmp_path):
    eng, samples, _ = rig(tmp_path)
    samples.start("man", em.DEFAULT_SENTENCE)
    with pytest.raises(RuntimeError):
        samples.start("woman", em.DEFAULT_SENTENCE)
    await finish(samples)
    samples.start("woman", em.DEFAULT_SENTENCE)
    await finish(samples)
    st = samples.state()["sets"]
    assert st["man"]["ready"] == 30 and st["woman"]["ready"] == 30
    assert (tmp_path / "settings" / em.FOLDER_NAME / "man" / "e4-n10.wav").is_file() and (tmp_path / "settings" / em.FOLDER_NAME / "woman" / "e4-n10.wav").is_file()


@pytest.mark.asyncio
async def test_a_new_sentence_clears_the_old_sets_and_is_remembered(tmp_path):
    eng, samples, _ = rig(tmp_path)
    samples.start("man", em.DEFAULT_SENTENCE)
    await finish(samples)
    mine = "Well now, look who finally decided to turn up after all this time away from home."
    samples.start("woman", mine)
    assert list(samples.sets) == ["woman"] and not (tmp_path / "settings" / em.FOLDER_NAME / "man").exists()
    await finish(samples)
    assert samples.saved_sentence() == mine and eng._state["sampleSentence"] == mine
    samples.start("woman", mine)          # the same line again re-creates the set
    await finish(samples)
    assert samples.sets["woman"].ready_count() == 30


@pytest.mark.asyncio
async def test_bad_sentences_and_a_stopped_engine_are_refused_with_plain_sentences(tmp_path):
    eng, samples, _ = rig(tmp_path)
    with pytest.raises(ValueError, match="a few more words"):
        samples.start("man", "too short")
    with pytest.raises(ValueError, match="40 words or fewer"):
        samples.start("man", " ".join(["w"] * 41))
    with pytest.raises(ValueError):
        samples.start("child", em.DEFAULT_SENTENCE)
    assert eng.calls == [] and not samples.busy()
    eng2, samples2, _ = rig(tmp_path, ready=False)
    with pytest.raises(ve.VoiceEngineError) as e:
        samples2.start("man", em.DEFAULT_SENTENCE)
    assert e.value.message == em.WORDS["notRunning"] and e.value.status == 503
    assert samples2.state()["breezeReady"] is False


@pytest.mark.asyncio
async def test_closing_the_pop_up_stops_the_queue_and_a_failed_sample_does_not_stop_the_rest(tmp_path):
    eng, samples, _ = rig(tmp_path)
    eng.fail_at = {3}
    samples.start("man", em.DEFAULT_SENTENCE)
    for _ in range(100):
        await asyncio.sleep(0.005)
        if len(eng.calls) >= 5:
            break
    samples.stop()
    await finish(samples)
    cells = samples.state()["sets"]["man"]["cells"]
    assert cells[0][2] == "failed" and cells[0][3] == "ready"
    assert "idle" in cells[4] and len(eng.calls) < 30


def test_the_routes(tmp_path):
    import time
    eng, samples, app = rig(tmp_path)
    with TestClient(app) as c:          # (one event loop for every request, so the samples task keeps running between them)
        assert c.post("/config/voice/emotion-strength", json={"strength": 12}).json() == {"strength": 10} and eng.emotion_strength == 10
        assert c.post("/config/voice/emotion-strength", json={"strength": "x"}).json() == {"strength": 4}
        st = c.get("/config/voice/emotion-samples").json()
        assert st["sentence"] == em.DEFAULT_SENTENCE and st["breezeReady"] and not st["busy"] and (st["minWords"], st["maxWords"]) == (10, 40)
        assert c.post("/config/voice/emotion-samples/make", json={"voice": "man", "sentence": "short"}).status_code == 400
        assert c.post("/config/voice/emotion-samples/make", json={"voice": "man", "sentence": em.DEFAULT_SENTENCE}).status_code == 200
        for _ in range(500):
            if not c.get("/config/voice/emotion-samples").json()["busy"]:
                break
            time.sleep(0.01)
        assert c.get("/config/voice/emotion-samples").json()["sets"]["man"]["ready"] == 30
        a = c.get("/config/voice/emotion-samples/audio", params={"voice": "man", "emotion": 0, "number": 1})
        assert a.status_code == 200 and a.content.startswith(b"RIFF")
        for bad in ({"voice": "man", "emotion": 9, "number": 1}, {"voice": "man", "emotion": 0, "number": 5}, {"voice": "../x", "emotion": 0, "number": 1}, {"voice": "woman", "emotion": 0, "number": 1}):
            assert c.get("/config/voice/emotion-samples/audio", params=bad).status_code == 404, bad
        eng.state = "stopped"
        r = c.post("/config/voice/emotion-samples/make", json={"voice": "woman", "sentence": em.DEFAULT_SENTENCE})
        assert r.status_code == 503 and r.json()["detail"] == em.WORDS["notRunning"]
        assert c.post("/config/voice/emotion-samples/stop").status_code == 200


def test_the_two_made_up_voices_ship_as_plain_wavs_with_their_words():
    for who in ("man", "woman"):
        wav, words = em.reference_for(who)
        assert wav[:4] == b"RIFF" and len(words.split()) > 20
    with pytest.raises(ValueError):
        em.reference_for("child")


def test_the_references_are_in_the_installer_and_the_page_is_wired():
    import importlib.util
    spec = importlib.util.spec_from_file_location("installer_build_es", ROOT / "installer" / "build.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    data = mod.voice_sample_data()
    for k in ("voice-samples/references/reference__man.wav", "voice-samples/references/reference__woman.wav", "voice-samples/references/references.json"):
        assert k in data
    page = (ROOT / "multiproxy.py").read_text(encoding="utf-8")
    assert "{voice_emotions.CSS}" in page and "{voice_emotions.PANE_HTML}" in page and "{voice_emotions.JS}" in page
    assert "heStrengthBlock(k, i)" in (ROOT / "voice_ui.py").read_text(encoding="utf-8")
    assert json.loads(em.JS.split("const HE_WORDS = ")[1].split(";\n")[0])["minWords"] == 10


# ---- the pop-up's script, run in node with a small stand-in page ----------------------------------------------------------------------------
import shutil as _sh
import subprocess
import tempfile

NODE = _sh.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node isn't installed")

_STUB = r"""
const els = { heModal: { style: { display: 'flex' }, innerHTML: '' }, heBox: { focus() {} } };
const document = { getElementById: id => els[id] || null, activeElement: null, body: { contains: () => true }, addEventListener() {} };
const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
const jsq = s => String(s);
const posts = [];
async function lmPost(url, body) { posts.push([url, body]); return {}; }
let vcOv = { emotionStrength: 3 }; let vcRendered = 0; function vcRender() { vcRendered++; }
const fetch = async () => ({ json: async () => ({}) });
function setTimeout() {} function clearTimeout() {}
"""


def _node(tail):
    src = _STUB + steps_ui.JS + em.JS + "\n" + tail
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(src)
        path = f.name
    try:
        out = subprocess.run([NODE, path], capture_output=True, timeout=30)
    finally:
        import os
        os.unlink(path)
    assert out.returncode == 0, out.stderr.decode("utf-8", "replace")
    return json.loads(out.stdout.decode("utf-8"))


def _data(**kw):
    d = {"strength": 1, "sentence": em.DEFAULT_SENTENCE, "defaultSentence": em.DEFAULT_SENTENCE, "minWords": 10, "maxWords": 40, "breezeReady": True, "busy": False, "sets": {}}
    d.update(kw)
    return d


def _set(states, avg=None):
    return {"sentence": em.DEFAULT_SENTENCE, "ready": sum(1 for r in states for c in r if c == "ready"), "total": 30, "averages": avg, "cells": states}


@needs_node
def test_the_picker_shows_one_to_ten_on_the_chosen_number_and_the_button_on_every_card_that_answers():
    r = _node("console.log(JSON.stringify({ a: heStrengthBlock('this', { activeModel: 'breeze', installed: true }), b: heStrengthBlock('pc2', { activeModel: 'breeze', installed: true }), c: heStrengthBlock('this', { activeModel: 'higgs', installed: true }) }));")
    a = r["a"]
    assert "Emotion strength" in a and a.count('role="radio"') == 10 and 'class="on" onclick="heSetStrength(3)"' in a.replace('aria-checked="true" ', "")
    assert "Preview" in a and "Subtle" in a and "Dramatic" in a and "&#9654; Preview" in a and "Adds deeper feeling to emotional lines" in a
    assert "Preview" in r["b"] and "heOpen('pc2')" in r["b"] and "heSetStrength(10)" in r["b"]          # (a device's card has the button too: its samples are made there)
    assert r["c"] == "", "only Breeze sees the setting"


@needs_node
def test_a_setting_press_is_posted_and_remembered_at_once():
    r = _node("heSetStrength(7).then(() => console.log(JSON.stringify({ posts, now: vcOv.emotionStrength })));")
    assert r["posts"] == [["/config/voice/emotion-strength", {"strength": 7}]] and r["now"] == 7


@needs_node
def test_the_table_while_samples_are_made_and_centered_numbers_and_one_play_button_per_cell():
    cells = [["ready", "ready", "creating", "waiting", "waiting", "waiting"]] + [["waiting"] * 6 for _ in range(4)]
    r = _node("heData = " + json.dumps(_data(busy=True, sets={"man": _set(cells)})) + "; heDraw(); console.log(JSON.stringify({ h: els.heModal.innerHTML }));")
    h = r["h"]
    assert "Creating samples on your PC: 2 of 30 ready" in h
    assert h.count("Play</button>") == 2 and h.count("waiting</span>") == 27 and "Creating<span" in h
    assert "<th>1</th>" in h and "<th>10</th>" in h and "Average time" in h and "<b>" not in h.split("Average time")[1].split("</tr>")[0], "the Average time row is there from the start, dashes only"
    assert h.index(">Angry<") < h.index(">Amused<") < h.index(">Afraid<") < h.index(">Sad<") < h.index(">Whispering<")
    assert 'id="heMakeBtn" disabled' in h, "Make samples is off while a set is being made"
    assert "heSetVoice('man')" in h and "heSetVoice('woman')" in h and "Voice" in h


@needs_node
def test_all_thirty_ready_adds_the_average_row_and_a_voice_switch_shows_the_other_set():
    done = [["ready"] * 6 for _ in range(5)]
    avg = ["0.9 s", "1.1 s", "1.1 s", "1.2 s", "1.2 s", "1.3 s"]
    tail = "heData = " + json.dumps(_data(sets={"man": _set(done, avg)})) + "; heDraw(); const a = els.heModal.innerHTML; heSetVoice('woman'); console.log(JSON.stringify({ a, b: els.heModal.innerHTML }));"
    r = _node(tail)
    assert r["a"].count("Play</button>") == 30 and "Average time" in r["a"] and "<b>0.9 s</b>" in r["a"] and "<b>1.3 s</b>" in r["a"]
    assert "Creating samples" not in r["a"]
    assert "<b>0.9 s</b>" not in r["b"] and r["b"].count("Play</button>") == 0, "the other voice has no set yet (its Average time row shows dashes)"


@needs_node
def test_not_running_says_so_with_a_start_button_and_a_short_line_shows_the_warning():
    r = _node("heData = " + json.dumps(_data(breezeReady=False)) + "; heText = 'too short'; heDraw(); console.log(JSON.stringify({ h: els.heModal.innerHTML }));")
    h = r["h"]
    assert '<b class="mp-wl-lead">Breeze not running</b>' in h and "Breeze isn't running right now—would you like to start it?" in h and "Start Breeze" in h
    assert "Line too short" in h and "Add a few more words so the feeling is easier to hear." in h and 'id="heMakeBtn" disabled' in h
    r = _node("heData = " + json.dumps(_data()) + "; heText = Array(45).fill('w').join(' '); heDraw(); console.log(JSON.stringify({ h: els.heModal.innerHTML }));")
    assert "Keep your line to 40 words or fewer." in r["h"] and "Start Breeze" not in r["h"]
    r = _node("heData = " + json.dumps(_data()) + "; heDraw(); console.log(JSON.stringify({ h: els.heModal.innerHTML }));")
    assert 'id="heMakeBtn" onclick' in r["h"] and em.DEFAULT_SENTENCE in r["h"].replace("&#39;", "'")


@needs_node
def test_make_posts_the_voice_and_the_typed_line_and_start_posts_the_normal_start():
    r = _node("heData = " + json.dumps(_data()) + "; heVoice = 'woman'; heText = " + json.dumps(em.DEFAULT_SENTENCE) + "; heMake().then(() => heStart()).then(() => console.log(JSON.stringify({ posts })));")
    assert r["posts"][0] == ["/config/voice/emotion-samples/make", {"pc": "this", "voice": "woman", "sentence": em.DEFAULT_SENTENCE}] and r["posts"][1][0] == "/config/voice/start"
