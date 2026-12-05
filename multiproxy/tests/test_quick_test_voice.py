"""Quick Test's "Show and speak" (quicktest_voice.py, quicktest_voice_ui.py): what the voice hears, "as written", the mood instruction, the routes with a stand-in engine,
a Courier on 127.0.0.1, a stand-in Inworld, and above all that a test line never gets in the game's way: it never goes ahead of a waiting game line, is never recorded,
and never pushes a game voice out of the voice program's prepared places. Nothing real is called."""
import asyncio
import base64
import io
import json
import shutil
import subprocess
import tempfile
import time
import wave
from contextlib import asynccontextmanager

import httpx
import pytest
import pytest_asyncio
from fastapi import FastAPI

import quicktest_ui
import quicktest_voice as qv
import quicktest_voice_ui as qvu
import voice_engine as ve
import voice_service as vs
import voice_wiring
from tests.test_inworld_voice import KEY, fake  # noqa: F401
from tests.test_voice_courier import PC, installed_rig, move_to, rig, until  # noqa: F401
from tests.test_voice_service import wav
from tests.test_voice_stream_relay import stand_in, tone24
from tests.voice_helpers import make_engine
from voice_downloads import FolderSource

NODE = shutil.which("node")
TAGS = [t.replace(":", "-") for t in sorted(vs.ALLOWED_TAGS)]
LINE = "[emotion-determination]By the Nine, dragons are a danger to all. [sfx-sigh] I will stand at your side."


# ---- one place decides what the engine is given -------------------------------------------------------------------------------------
@pytest.mark.parametrize("model", list(ve.VOICE_MODELS))
def test_what_the_voice_hears_is_what_the_speech_path_sends(model, tmp_path):
    engine, _, _ = make_engine(tmp_path)
    engine.model_key = model
    vm = ve.VOICE_MODELS[model]
    engine.catalog = {**engine.catalog, model: vm}
    converted = vs.convert_tags(LINE, sounds=vs.voice_uses_tags(model))[0]
    words, how = engine.spoken_parts(converted)
    body = engine._speech_body(converted, wav(), None, None, None, None, "the words")
    assert (body["input"], body.get("instruct", "")) == (words, how)
    assert ("<|" in words) == vm.uses_tags and bool(how) == vm.directions


def test_words_sent_as_written_are_not_converted_again(tmp_path):
    engine, _, _ = make_engine(tmp_path)
    for model in ("higgs", "breeze", "voxcpm2"):
        engine.model_key = model
        engine.catalog = {**engine.catalog, model: ve.VOICE_MODELS[model]}
        body = engine._speech_body("ignored", wav(), None, None, None, None, "w", exact={"words": "<|emotion:grumpy|> [sigh] Hm.", "how": "Speak like a goat."})
        assert body["input"] == "<|emotion:grumpy|> [sigh] Hm."
        assert body.get("instruct", "") == ("Speak like a goat." if model == "breeze" else "")


# ---- the mood instruction -----------------------------------------------------------------------------------------------------------
def test_the_mood_instruction_only_names_tags_the_program_can_act_on():
    higgs, breeze = qv.mood_prompt("higgs", TAGS), qv.mood_prompt("breeze", TAGS)
    assert "[emotion-fear]" in higgs and "[sfx-sigh]" in higgs and "[sfx-sigh]Haah" in higgs and "[prosody-pause]" in higgs
    assert "[emotion-fear]" in breeze and "[prosody-speed_slow]" in breeze and "[style-whispering]" in breeze
    assert "sfx" not in breeze and "prosody-pause" not in breeze and "expressive" not in breeze
    for ignores in ("qwen3tts", "voxcpm2", "mossnano", "chatterbox", "inworld", ""):
        assert qv.mood_prompt(ignores, TAGS) == ""


def test_the_instruction_keeps_to_the_players_own_list_and_drops_unknown_tags():
    text = qv.mood_prompt("higgs", ["emotion-fear", "emotion-grumpy", "mood-happy"])
    assert "[emotion-fear]" in text and "grumpy" not in text and "happy" not in text and "Sounds:" not in text
    assert qv.mood_prompt("higgs", ["emotion-grumpy"]) == ""


def test_every_tag_asked_for_survives_the_conversion_and_means_something():
    for tag in TAGS:
        if f"[{tag}]" in qv.mood_prompt("breeze", TAGS):
            assert ve.direction_from_tags(vs.convert_tags(f"[{tag}]Hm.", sounds=False)[0]), tag


def test_the_moods_of_a_line():
    assert qv.moods_in(vs.convert_tags("[emotion-fear]A. [emotion-anger]B. [prosody-speed_fast]C. [emotion-fear]D. [style-whispering]E.")[0]) == ["fear", "anger", "whispering"]
    assert qv.moods_in("plain") == []


def test_the_players_list_comes_from_skyrimnets_file_else_the_whole_catalog(proxy_module, monkeypatch):
    monkeypatch.setattr(proxy_module, "_read_higgs_yaml", lambda path: {"enabled": False, "tags": ["emotion-fear"]})
    assert proxy_module._quick_test_voice_tags() == ["emotion-fear"]
    for answer in (None, {"enabled": True, "tags": []}):
        monkeypatch.setattr(proxy_module, "_read_higgs_yaml", lambda path, a=answer: a)
        assert proxy_module._quick_test_voice_tags() == list(proxy_module._HIGGS_CATALOG)


def test_a_failed_quick_test_request_never_writes_the_words_to_the_log(proxy_module):
    shown = proxy_module._request_body_for_log({"path": "/quicktest/voice/speak", "method": "POST", "headers": [(b"content-type", b"application/json")]},
                                               [json.dumps({"text": "a very secret line"}).encode()])
    assert "secret" not in shown


# ---- the game comes first ------------------------------------------------------------------------------------------------------------
class Recorder:
    """A voice engine that notes what it was asked, in order, and takes a moment over each line."""

    def __init__(self, model="higgs", slow=0.02):
        self.model, self.slow, self.asked, self.kwargs = model, slow, [], []
        self.waiting_fn = lambda: 0

    def status(self):
        return {"ready": True, "state": "ready", "model": self.model, "modelName": "stand-in"}

    async def synthesize(self, text, ref=None, **kw):
        self.asked.append(text)
        self.kwargs.append(kw)
        await asyncio.sleep(self.slow)
        return ve.SpeechResult(wav=wav(), audio_ms=500)


def service_with(tmp_path, engine=None):
    svc = vs.VoiceService(engine or Recorder(), lambda: tmp_path / "work")
    svc.recorded = []
    svc.on_line = lambda *a: svc.recorded.append(a)
    svc.on_stream_line = lambda *a: svc.recorded.append(a)
    return svc


async def game(svc, text, voice=None):
    job = await svc.start_parsed({"text": text, "ref": None, "temperature": None}, None, voice)
    await job.done.wait()
    assert not job.error, job.error


async def quick(svc, text, voice=None):
    async with svc.quick_turn():
        return await svc.quick_line(text, voice)


@pytest.mark.asyncio
async def test_a_test_line_waits_for_every_waiting_game_line_even_ones_that_come_later(tmp_path):
    svc = service_with(tmp_path)
    first = [asyncio.ensure_future(game(svc, f"game {i}")) for i in range(8)]
    await asyncio.sleep(0.01)
    tests = [asyncio.ensure_future(quick(svc, f"test {i}")) for i in range(2)]
    await asyncio.sleep(0.01)
    later = [asyncio.ensure_future(game(svc, f"later {i}")) for i in range(6)]
    await asyncio.gather(*first, *tests, *later)
    asked = svc.engine.asked
    assert max(i for i, t in enumerate(asked) if not t.startswith("test")) < min(i for i, t in enumerate(asked) if t.startswith("test")), asked


@pytest.mark.asyncio
async def test_a_test_line_asked_for_in_the_same_instant_as_a_game_line_still_goes_after_it(tmp_path):
    svc = service_with(tmp_path)
    job = await svc.start_parsed({"text": "game", "ref": None, "temperature": None})          # (its task hasn't run yet: nothing is "waiting" in the line)
    await quick(svc, "test")
    await job.done.wait()
    assert svc.engine.asked == ["game", "test"]


@pytest.mark.asyncio
async def test_a_game_line_that_comes_while_the_test_line_is_made_is_next_and_the_test_line_is_never_counted_as_waiting(tmp_path):
    svc = service_with(tmp_path, Recorder(slow=0.2))
    t = asyncio.ensure_future(quick(svc, "test"))
    await asyncio.sleep(0.05)
    assert svc.queue.waiting == 0
    await game(svc, "game")
    await t
    assert svc.engine.asked == ["test", "game"]


@pytest.mark.asyncio
async def test_a_test_line_gives_up_with_the_plain_busy_sentence_when_the_game_never_lets_go(tmp_path):
    svc = service_with(tmp_path)
    svc.stale_after = 0.3
    await svc.queue.turn(10, time.time())          # (the voice is held)
    with pytest.raises(ve.EngineBusy) as e:
        await quick(svc, "test")
    assert e.value.message == vs.STALE and svc.engine.asked == []
    svc.queue.release()
    assert svc.queue.idle


@pytest.mark.asyncio
async def test_many_game_lines_with_test_lines_mixed_in_record_only_the_game_and_keep_its_places(tmp_path):
    svc = service_with(tmp_path, Recorder("breeze", slow=0.005))
    svc.prep.done = {"lydia": "x"}
    jobs = []
    for i in range(30):
        jobs.append(asyncio.ensure_future(game(svc, f"game {i}", f"npc{i % 3}")))
        if i % 10 == 5:
            jobs.append(asyncio.ensure_future(quick(svc, f"test {i}", "tester")))
        await asyncio.sleep(0.001)
    await asyncio.gather(*jobs)
    assert len(svc.recorded) == 30, "one speed row per game line, none for a test line"
    assert set(svc.prep.done) == {"lydia", "npc0", "npc1", "npc2"}, "only the game's voices hold places; the one prepared before is still there"
    assert set(svc.game_voices) == {"npc0", "npc1", "npc2"} and "tester" not in svc.prep.used
    flagged = [kw.get("test", False) for kw in svc.engine.kwargs]
    assert flagged.count(True) == 3 and all(kw.get("test") for t, kw in zip(svc.engine.asked, svc.engine.kwargs) if t.startswith("test"))
    assert not any(kw.get("test") for t, kw in zip(svc.engine.asked, svc.engine.kwargs) if t.startswith("game"))


@pytest.mark.asyncio
async def test_a_test_line_changes_none_of_the_engines_figures(tmp_path):
    engine, src, _ = make_engine(tmp_path)
    await engine.start_install(FolderSource(src)).task
    try:
        before = (engine.lines_done, engine.last_line_ms, engine.last_rtf, engine._read_state().get("own_times"))
        await engine.synthesize("Hello there.", None, test=True)
        assert (engine.lines_done, engine.last_line_ms, engine.last_rtf, engine._read_state().get("own_times")) == before
        await engine.synthesize("Hello there.", None)
        assert engine.lines_done == before[0] + 1
    finally:
        await engine.close()


@pytest.mark.parametrize("model,places", [("qwen3tts", 4), ("chatterbox", 4), ("breeze", 128)])
def test_while_the_game_talks_a_test_line_never_takes_the_places_it_needs(tmp_path, model, places):
    svc = service_with(tmp_path, Recorder(model))
    assert svc.quick_places_problem("newcomer") == "", "no game line yet: nothing to push out"
    for i in range(places // 2 - 1):
        svc.note_game_voice(f"npc{i}")
    assert svc.quick_places_problem("newcomer") == "", "under half the places are the game's"
    svc.note_game_voice("one more")
    assert svc.quick_places_problem("newcomer") == vs.QUICK_PLACES_FULL
    assert svc.quick_places_problem("npc0") == "", "a voice the program already holds takes no new place"
    assert svc.quick_places_problem(None) == "", "no clip, no place"
    svc.game_line_at = time.time() - vs.GAME_TALKING_SECONDS - 1
    assert svc.quick_places_problem("newcomer") == "", "the game has gone quiet"


def test_the_voices_prepared_at_start_count_as_the_games_and_a_program_without_places_has_no_limit(tmp_path):
    svc = service_with(tmp_path, Recorder("qwen3tts"))
    svc.note_game_voice(None)
    svc.prep.done = {"a": "1", "b": "2", "c": "3", "d": "4"}
    assert svc.quick_places_problem("newcomer") == vs.QUICK_PLACES_FULL and svc.quick_places_problem("a") == ""
    higgs = service_with(tmp_path, Recorder("higgs"))
    for i in range(40):
        higgs.note_game_voice(f"npc{i}")
    assert higgs.quick_places_problem("newcomer") == ""


class OutOfRoom(Recorder):
    async def synthesize(self, text, ref=None, **kw):
        self.asked.append(text)
        if "<|" in text or kw.get("exact"):
            raise ve.EngineTokenLimit()
        return ve.SpeechResult(wav=wav())


@pytest.mark.asyncio
async def test_the_retry_that_drops_the_tags_is_told_and_never_happens_to_text_sent_as_written(tmp_path):
    svc = service_with(tmp_path, OutOfRoom())
    _, spoken, cut = await quick(svc, "<|emotion:fear|>Stay close.")
    assert spoken == "Stay close." and not cut
    svc.engine.asked.clear()
    with pytest.raises(ve.VoiceEngineError):
        async with svc.quick_turn():
            await svc.quick_line("<|emotion:fear|>Stay.", None, exact={"words": "<|emotion:fear|>Stay.", "how": ""})
    assert svc.engine.asked == ["<|emotion:fear|>Stay."] * 2 and svc.queue.idle


# ---- the routes, with the stand-in engine behind them --------------------------------------------------------------------------------
class App:
    pass


@pytest_asyncio.fixture
async def app_here(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_LOG", str(tmp_path / "engine-requests.jsonl"))
    engine, src, _ = make_engine(tmp_path)
    cfg: dict = {}
    app = FastAPI()
    a = App()
    a.handles = voice_wiring.setup(app, lambda: json.loads(json.dumps(cfg)), lambda d: (cfg.clear(), cfg.update(d)), lambda: str(tmp_path / "settings"), lambda s: s,
                                   __import__("logging").getLogger("qt"), this_pc=lambda: "gaming-pc", engine=engine, source_factory=lambda: FolderSource(src))
    qv.setup(app, a.handles, lambda: TAGS)
    a.engine, a.src, a.cfg, a.tmp = engine, src, cfg, tmp_path
    a.recorded = []
    a.handles.service.on_line = lambda *x: a.recorded.append(x)
    a.requests = lambda: [json.loads(x) for x in (tmp_path / "engine-requests.jsonl").read_text(encoding="utf-8").splitlines()] if (tmp_path / "engine-requests.jsonl").exists() else []
    a.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8000", timeout=60)
    yield a
    await a.client.aclose()
    await engine.close()


async def install(a):
    await a.engine.start_install(FolderSource(a.src)).task
    await until(lambda: a.engine.state == "ready")


async def options(a):
    return (await a.client.get("/quicktest/voice/options")).json()


async def speak(a, **body):
    return await a.client.post("/quicktest/voice/speak", json={"voice": "", **body})


@pytest.mark.asyncio
async def test_no_voice_installed_means_the_card_is_as_before(app_here):
    assert await options(app_here) == {"setUp": False}


@pytest.mark.asyncio
async def test_a_ready_voice_offers_its_voices_the_instruction_and_a_whole_line(app_here):
    await install(app_here)
    app_here.engine.clips.add("femaleeventoned", wav(seconds=3))
    app_here.engine.clips.keep_skyrimnet("lydia", wav(seconds=3))
    o = await options(app_here)
    assert o["setUp"] and o["ready"] and not o["stopped"] and (o["program"], o["device"]) == ("Higgs", "this device")
    assert [v["label"] for v in o["voices"]] == ["Higgs: femaleeventoned (your clip)", "Higgs: lydia", "Higgs: built-in voice"]
    assert "[emotion-determination]" in o["moodPrompt"]
    before = len(app_here.requests())
    saved = sorted(p.name for p in app_here.engine.clips.folder.rglob("*"))
    r = await speak(app_here, text=LINE, voice="lydia")
    assert r.status_code == 200, r.text
    assert base64.b64decode(r.json()["wav"])[:4] == b"RIFF" and not r.json()["stripped"] and not r.json()["cut"]
    sent = app_here.requests()[before:]
    heard = (await app_here.client.post("/quicktest/voice/hears", json={"text": LINE})).json()
    assert len(sent) == 1 and sent[0]["input"] == heard["words"] and heard["moods"] == ["determination"] and not heard["takesHow"]
    assert sorted(p.name for p in app_here.engine.clips.folder.rglob("*")) == saved and app_here.recorded == []
    assert app_here.handles.service.prep.done == {} and app_here.handles.service.game_voices == {} and app_here.cfg.get("voice_location") is None
    changed = (await speak(app_here, exact={"words": "<|emotion:grumpy|>My own words.", "how": ""}, voice="lydia")).json()
    assert changed["wav"] and app_here.requests()[-1]["input"] == "<|emotion:grumpy|>My own words."


@pytest.mark.asyncio
async def test_a_stopped_voice_still_shows_the_switch_offers_start_and_is_never_started_by_a_line(app_here):
    await install(app_here)
    await app_here.engine.stop()
    o = await options(app_here)
    assert o["setUp"] and o["stopped"] and o["canStart"] and o["start"] == {"path": "/config/voice/start", "body": {}} and o["problem"] == qv.NOT_RUNNING
    r = await speak(app_here, text="Hello.")
    assert r.status_code == 409 and r.json() == {"detail": qv.NOT_RUNNING, "stopped": True} and app_here.engine.state == "stopped"
    heard = (await app_here.client.post("/quicktest/voice/hears", json={"text": "[emotion-fear]Hi."})).json()
    assert heard["ok"] and heard["words"] == "<|emotion:fear|>Hi."
    assert (await app_here.client.post(o["start"]["path"], json=o["start"]["body"])).status_code == 200
    await until(lambda: app_here.engine.state == "ready")
    assert (await speak(app_here, text="Hello.")).status_code == 200


@pytest.mark.asyncio
async def test_the_other_plain_refusals(app_here):
    await install(app_here)
    assert (await speak(app_here, text="  ")).json()["detail"] == qv.NOTHING_TO_SAY
    assert (await speak(app_here, text="a" * (qv.TEXT_MAX + 1))).status_code == 413
    svc = app_here.handles.service
    svc.stale_after = 0.2
    await svc.queue.turn(5, time.time())
    r = await speak(app_here, text="Hello.")
    svc.queue.release()
    assert r.status_code == 503 and r.json()["detail"] == "Voice is busy · Higgs was too busy to speak this line." and not r.json()["stopped"]


@pytest.mark.asyncio
async def test_a_program_that_needs_words_only_offers_voices_that_have_them_and_never_works_them_out(app_here):
    await install(app_here)
    engine = app_here.engine
    engine.clips.add("has words", wav(seconds=3), "These are the words.")
    engine.clips.add("no words", wav(seconds=3))
    engine.model_key = "breeze"
    engine.catalog = {**engine.catalog, "breeze": ve.VOICE_MODELS["breeze"]}
    engine.installed = lambda: True
    rows = (await options(app_here))["voices"]
    assert [v["label"] for v in rows] == ["Breeze: has_words (your clip)"], rows
    r = await speak(app_here, text="Hello.", voice="no words")
    assert r.status_code == 409 and r.json()["detail"] == qv.NEEDS_WORDS and engine.clips.words_for("no words") == ""
    heard = (await app_here.client.post("/quicktest/voice/hears", json={"text": "[emotion-determination]Hi. [sfx-sigh]"})).json()
    assert heard == {"ok": True, "words": "Hi.", "how": "Speak firmly, with determination.", "takesHow": True, "moods": ["determination"]}


def streaming_on(a, log_pieces=4, **kw):
    engine = a.engine
    engine.model_key = "breeze"
    engine.catalog = {**engine.catalog, "breeze": ve.VOICE_MODELS["breeze"]}
    engine.installed = lambda: True
    engine.set_inworld_door(True)
    log = stand_in(engine, pieces=log_pieces, **kw)
    engine.streaming_entry = True
    return log


@pytest.mark.asyncio
async def test_with_the_streaming_voice_the_sound_arrives_in_pieces(app_here):
    await install(app_here)
    log = streaming_on(app_here, delay=0.1)
    seen, times = [], []
    t0 = time.time()
    async with app_here.client.stream("POST", "/quicktest/voice/speak", json={"text": "[emotion-fear]Welcome.", "voice": ""}) as r:
        assert r.headers["content-type"].startswith("application/x-ndjson")
        async for line in r.aiter_lines():
            seen.append(json.loads(line))
            times.append(time.time() - t0)
    assert [s["type"] for s in seen] == ["audio"] * 4 + ["done"] and base64.b64decode(seen[0]["pcm"]) == tone24(0.16) and seen[0]["rate"] == 24000
    assert log["asked"][0]["stream"] and log["asked"][0]["text"] == "<|emotion:fear|>Welcome." and app_here.recorded == []
    assert app_here.handles.service.queue.idle


@pytest.mark.asyncio
async def test_a_streaming_refusal_before_any_sound_falls_back_to_the_whole_line(app_here):
    await install(app_here)
    streaming_on(app_here)

    @asynccontextmanager
    async def refuses(*a, **k):
        raise ve.VoiceEngineError(502, "speech streaming requires a model configured with mode=streaming")
        yield
    app_here.engine.open_speech = refuses
    app_here.engine.clips.add("lydia", wav(seconds=3), "Words.")
    r = await speak(app_here, text="Hello.", voice="lydia")
    assert r.status_code == 200 and r.json()["wav"] and app_here.handles.service.queue.idle


@pytest.mark.asyncio
async def test_stop_gives_a_streamed_line_up_and_frees_the_turn(app_here):
    await install(app_here)
    log = streaming_on(app_here, log_pieces=50, delay=0.1)

    async def listen():
        async with app_here.client.stream("POST", "/quicktest/voice/speak", json={"text": "Welcome.", "voice": ""}) as r:
            async for _ in r.aiter_lines():
                pass
    task = asyncio.ensure_future(listen())
    await asyncio.sleep(0.5)
    task.cancel()
    assert await until(lambda: app_here.handles.service.queue.idle, 8), log


@pytest.mark.asyncio
async def test_stop_gives_a_whole_line_up_too(tmp_path):
    """The page's Stop closes the request: the route notices and cancels the line (the same way a game line SkyrimNet gave up on is stopped)."""
    engine = Recorder(slow=30)
    svc = service_with(tmp_path, engine)

    async def make():
        return await quick(svc, "long")
    task = asyncio.ensure_future(make())
    await asyncio.sleep(0.1)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert svc.queue.idle


# ---- another device, through a real Courier on 127.0.0.1 -----------------------------------------------------------------------------
async def courier_app(rig):
    await installed_rig(rig)
    await move_to(rig, PC)
    app = FastAPI()
    qv.setup(app, rig.handles, lambda: TAGS)
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8000", timeout=60)


@pytest.mark.asyncio
async def test_on_another_device_the_couriers_own_engine_says_what_it_hears_and_speaks_it_as_written(rig):
    async with await courier_app(rig) as client:
        o = (await client.get("/quicktest/voice/options")).json()
        assert o["setUp"] and o["ready"] and o["device"] == PC
        heard = (await client.post("/quicktest/voice/hears", json={"text": "[emotion-fear]Stay close."})).json()
        assert heard["ok"] and heard["words"] == "<|emotion:fear|>Stay close."
        done = rig.c_engine.lines_done
        before = len(rig.requests())
        r = await client.post("/quicktest/voice/speak", json={"text": "[emotion-fear]Stay close.", "voice": ""})
        assert r.status_code == 200 and r.json()["wav"], r.text
        assert rig.requests()[before]["input"] == heard["words"]
        r = await client.post("/quicktest/voice/speak", json={"exact": {"words": "<|emotion:grumpy|>As written.", "how": ""}, "voice": ""})
        assert r.status_code == 200 and rig.requests()[-1]["input"] == "<|emotion:grumpy|>As written."
        assert rig.c_engine.lines_done == done, "the Courier counts no test line"


@pytest.mark.asyncio
async def test_an_older_courier_still_speaks_but_never_gets_words_it_would_work_over(rig):
    async with await courier_app(rig) as client:
        real = rig.handles.routed.remote._voice
        rig.handles.routed.remote._voice = lambda: {k: v for k, v in real().items() if k != "quickTest"}
        heard = (await client.post("/quicktest/voice/hears", json={"text": "Hi."})).json()
        assert not heard["ok"] and "Courier needs update" in heard["why"]
        r = await client.post("/quicktest/voice/speak", json={"exact": {"words": "As written.", "how": ""}, "voice": ""})
        assert r.status_code == 409 and "Courier needs update" in r.json()["detail"]
        assert (await client.post("/quicktest/voice/speak", json={"text": "Hi.", "voice": ""})).status_code == 200


# ---- the cloud voice, with a stand-in Inworld --------------------------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_the_cloud_voice_speaks_without_copying_any_voice_into_the_account(tmp_path, fake):
    engine, _, _ = make_engine(tmp_path)
    cfg = {voice_wiring.CLOUD_KEY: "inworld"}
    app = FastAPI()
    handles = voice_wiring.setup(app, lambda: json.loads(json.dumps(cfg)), lambda d: (cfg.clear(), cfg.update(d)), lambda: str(tmp_path / "settings"), lambda s: s,
                                 __import__("logging").getLogger("qt"), this_pc=lambda: "gaming-pc", engine=engine, inworld_key=lambda: KEY, inworld_base=fake.base)
    qv.setup(app, handles, lambda: TAGS)
    engine.clips.add("lydia", wav(seconds=5))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8000", timeout=60) as client:
        o = (await client.get("/quicktest/voice/options")).json()
        assert o["setUp"] and o["ready"] and (o["program"], o["device"], o["moodPrompt"]) == ("Inworld", None, "")
        assert [v["label"] for v in o["voices"]] == ["Inworld: Ashley"]
        r = await client.post("/quicktest/voice/speak", json={"text": "Hello.", "voice": ""})
        assert r.status_code == 200, r.text
        assert handles.cloud.last_line is None
        r = await client.post("/quicktest/voice/speak", json={"text": "Hello.", "voice": "lydia"})
        assert r.status_code == 409 and "copy of this voice" in r.json()["detail"]
        assert not any("clone" in path for _, path in fake.calls), fake.calls
        await handles.cloud.voice_for("lydia", engine.clips.resolve("lydia", None))          # (the game used this voice: Inworld has its copy)
        assert [v["id"] for v in (await client.get("/quicktest/voice/options")).json()["voices"]] == ["lydia", ""]


# ---- the page ------------------------------------------------------------------------------------------------------------------------
def test_the_page_has_the_switch_the_voice_block_above_it_and_the_approved_words(test_client):
    html = test_client.get("/").text
    pane = html[html.index('id="userMsg"'):html.index('id="qtPane"')]
    assert pane.index('id="qtVoiceBox"') < pane.index('id="qtSeg"') < pane.index('id="testBtn"')
    for words in (">Show only</button>", ">Show and speak</button>", ">Voice</label>", "Open Voice tab →"):
        assert words in pane, words
    for words in ("'Preparing voice...'", "'■ Stop'", "'Speaking'", "'▶ Play again'", "'First sound: '", "' · Whole reply ready: '", "'Ready in '", "'What the voice hears'",
                  "'No moods'", "'Mood: '", "'Moods: '", "'Words'", "'How to say it'", "'Speak changes'", "'Reset'", "'Start voice'", "'Using '"):
        assert words in qvu.JS, words
    assert qv.NOT_RUNNING == "Voice not running · The voice program isn't running."
    assert "qtVoiceOpened()" in html


def test_the_new_page_code_uses_the_theme_and_never_markup():
    import re
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b|rgb\(", qvu.CSS)
    assert "innerHTML" not in qvu.JS


@pytest.mark.skipif(NODE is None, reason="Node isn't installed")
def test_show_only_sends_exactly_the_chat_and_show_and_speak_adds_the_instruction_without_changing_the_history():
    script = qvu.JS + r"""
const history = [{role: 'system', content: 'You are Lydia.'}, {role: 'user', content: 'Hi'}];
const kept = JSON.stringify(history);
qtVoiceOpts = {setUp: true, moodPrompt: 'MOODS'};
const out = {
  show: qtMessagesFor(history, false) === history,
  none: (qtVoiceOpts = {setUp: true, moodPrompt: ''}, qtMessagesFor(history, true) === history),
};
qtVoiceOpts = {setUp: true, moodPrompt: 'MOODS'};
const spoken = qtMessagesFor(history, true);
out.system = spoken[0].content; out.rest = spoken.length; out.untouched = JSON.stringify(history) === kept;
out.tags = [qtMoodTag([]), qtMoodTag(['fear']), qtMoodTag(['determination', 'fear']), qtMoodTag(['determination', 'fear', 'awe', 'pride'])];
const wavBytes = qtWavOf([new Uint8Array([1, 0]), new Uint8Array([2, 0])], 24000);
out.wav = [wavBytes.length, String.fromCharCode(...wavBytes.slice(0, 4))];
console.log(JSON.stringify(out));
"""
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(script)
    out = json.loads(subprocess.run([NODE, f.name], capture_output=True, text=True, encoding="utf-8", check=True).stdout)
    assert out == {"show": True, "none": True, "system": "You are Lydia.\n\nMOODS", "rest": 2, "untouched": True,
                   "tags": ["No moods", "Mood: fear", "Moods: determination, fear", "Moods: determination, fear +2"], "wav": [48, "RIFF"]}


@pytest.mark.skipif(NODE is None, reason="Node isn't installed")
def test_a_marked_name_is_shown_bold_and_every_piece_goes_in_as_text():
    script = qvu.JS + r"""
const qtDocText = [];
global.document = {createElement: tag => ({tag: tag, textContent: ''})};
const el = {replaceChildren: (...parts) => { el.parts = parts.map(x => typeof x === 'string' ? x : [x.tag, x.textContent]); }};
qtRich(el, 'Open the **Voice** tab and click **Log** <i>.');
console.log(JSON.stringify(el.parts));
"""
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(script)
    out = json.loads(subprocess.run([NODE, f.name], capture_output=True, text=True, encoding="utf-8", check=True).stdout)
    assert out == ["Open the ", ["b", "Voice"], " tab and click ", ["b", "Log"], " <i>."]


@pytest.mark.asyncio
@pytest.mark.parametrize("raised, shown", [
    (vs.STALE, "Voice is busy · Higgs was too busy to speak this line."),
    (voice_wiring.TEST_FAILED, "Voice test failed · The voice couldn't speak a line. Open the **Voice** tab and click **Log** to see why."),
])
async def test_quick_test_words_two_older_lines_its_own_way(app_here, monkeypatch, raised, shown):
    await install(app_here)

    async def fails(*a, **k):
        raise ve.VoiceEngineError(503, raised)
    monkeypatch.setattr(app_here.handles.service, "quick_line", fails)
    r = await speak(app_here, text="Hello.")
    assert r.json()["detail"] == shown, r.text


def test_a_new_test_and_a_newer_reply_end_the_older_sound():
    start = quicktest_ui.JS[quicktest_ui.JS.index("function sendQuickTest()"):]
    assert "qtNewChat();" in start
    assert "function qtNewChat() {\n  qtStopSpeaking();" in qvu.JS and "function qtTake(v) {\n  qtStopSpeaking();" in qvu.JS



# ---- the switch and the Voice row never wait for the voice list (2026-12-04: on test40 they showed 10 to 20 s late, voice on MSI, and the card jumped) ----------------
def slow_list(rig, monkeypatch, seconds):
    """The Courier's voice list answers only after `seconds` (a device with a few hundred voices took 8 to 11 s to list them)."""
    real = rig.handles.remote.clips_list

    async def slow(pc, fresh=False):
        await asyncio.sleep(seconds)
        return await real(pc, fresh=True)
    monkeypatch.setattr(rig.handles.remote, "clips_list", slow)


@pytest.mark.asyncio
async def test_a_slow_voice_list_never_holds_back_or_hides_the_switch(rig, monkeypatch):
    monkeypatch.setattr(qv, "VOICES_WAIT_SECONDS", 0.2)
    async with await courier_app(rig) as client:
        slow_list(rig, monkeypatch, 1.5)
        t0 = time.monotonic()
        o = (await client.get("/quicktest/voice/options")).json()
        took = time.monotonic() - t0
        assert took < 1.0, took
        assert o["setUp"] and o["device"] == PC and o["voicesLoading"] and o["voices"] is None and o["voicesProblem"] == ""          # (no "no voice ready" while it loads)
        v = (await client.get("/quicktest/voice/voices")).json()
        assert v["voicesLoading"] is False and [x["id"] for x in v["voices"]] == [""]          # (the built-in voice: the stand-in Courier has no clips)
        o = (await client.get("/quicktest/voice/options")).json()
        assert o["voicesLoading"] and o["voices"] == v["voices"], "the last list this program on this device had, while a fresh one is asked for"
        await asyncio.sleep(1.6)
        o = (await client.get("/quicktest/voice/options")).json()
        assert o["voices"] == v["voices"]


@pytest.mark.asyncio
async def test_a_quick_list_still_comes_with_the_options(rig):
    async with await courier_app(rig) as client:
        o = (await client.get("/quicktest/voice/options")).json()
        assert o["voicesLoading"] is False and [x["id"] for x in o["voices"]] == [""]


@pytest.mark.skipif(NODE is None, reason="Node isn't installed")
@pytest.mark.parametrize("saved", [False, True])
def test_the_page_draws_the_switch_before_the_list_and_shows_the_saved_list_first(saved):
    script = r"""
const els = {};
function el(tag) {
  const e = { tag, hidden: false, className: '', attrs: {}, dataset: {}, children: [], value: '', disabled: false, textContent: '',
    setAttribute(k, v) { this.attrs[k] = v; }, append(...c) { this.children.push(...c); }, replaceChildren(...c) { this.children = c; },
    querySelectorAll(sel) { const out = []; const walk = n => { for (const c of n.children || []) { if (c && c.tag === sel) out.push(c); if (c && c.children) walk(c); } }; walk(this); return out; } };
  return e;
}
global.document = { createElement: el };
for (const id of ['qtSeg', 'qtSendRow', 'qtModeShow', 'qtModeSpeak', 'qtVoiceBox', 'qtVoicePicks', 'qtVoiceUsing', 'qtVoiceNote']) { els[id] = el('div'); els[id].hidden = true; }
global.$ = id => els[id] || null;
const store = { 'quicktest.speak': '1' };
global.window = { localStorage: { getItem: k => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); } } };
global.mpWarnNodes = t => [t];
let release;
const listReady = new Promise(r => { release = r; });
const LIST = [{ id: 'lydia', label: 'Breeze: lydia' }, { id: '', label: 'Breeze: built-in voice' }];
global.fetch = async url => {
  if (url === '/quicktest/voice/options') return { ok: true, json: async () => ({ setUp: true, ready: true, program: 'Breeze', device: 'MSI', voices: null, voicesLoading: true, voicesProblem: '' }) };
  await listReady;
  return { ok: true, json: async () => ({ voices: LIST, voicesProblem: '', voicesLoading: false }) };
};
""" + qvu.JS + r"""
const shown = () => ({ seg: !els.qtSeg.hidden, box: !els.qtVoiceBox.hidden, opts: els.qtVoicePicks.querySelectorAll('select').flatMap(s => s.children.map(o => o.textContent)),
  disabled: els.qtVoicePicks.querySelectorAll('select').every(s => s.disabled) });
(async () => {
  const out = {};
  if (SAVED) {
    store['quicktest.voiceShape'] = JSON.stringify({ setUp: true, program: 'Breeze', device: 'MSI' });
    store['quicktest.voices.Breeze|MSI'] = JSON.stringify([{ id: 'old', label: 'Breeze: old' }]);
  }
  qtVoiceOpened();
  out.first = shown();                    // before any answer
  await new Promise(r => setTimeout(r, 0)); await new Promise(r => setTimeout(r, 0));
  out.options = shown();                  // the options answered, the list didn't
  release();
  await qtVoiceList();
  out.list = shown();
  out.kept = JSON.parse(store['quicktest.voices.Breeze|MSI']);
  console.log(JSON.stringify(out));
})();
""".replace("SAVED", "true" if saved else "false")
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(script)
    out = json.loads(subprocess.run([NODE, f.name], capture_output=True, text=True, encoding="utf-8", check=True).stdout)
    if saved:
        assert out["first"] == {"seg": True, "box": True, "opts": ["Breeze: old"], "disabled": False}, "drawn at once from last time: nothing appears or jumps later"
        assert out["options"]["opts"] == ["Breeze: old"], "the saved list, while the fresh one loads"
    else:
        assert out["first"]["seg"] is False
        assert out["options"] == {"seg": True, "box": True, "opts": ["Loading voices…"], "disabled": True}, "the switch and the Voice row before the list, the wait in the picker"
    assert out["list"] == {"seg": True, "box": True, "opts": ["Breeze: lydia", "Breeze: built-in voice"], "disabled": False}
    assert [v["id"] for v in out["kept"]] == ["lydia", ""]
