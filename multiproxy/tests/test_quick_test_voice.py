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


@pytest.mark.parametrize("model,places", [("qwen3tts", 128), ("chatterbox", 4), ("breeze", 128)])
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
    svc = service_with(tmp_path, Recorder("chatterbox"))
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
    for words in (">Show only</button>", ">Show and speak</button>", ">Voice</label>", 'title="Open Voice tab" aria-label="Open Voice tab"'):
        assert words in pane, words
    for words in ("'Preparing voice...'", "'■ Stop'", "'Speaking'", "'▶ Play again'", "'First sound: '", "' · Whole reply ready: '", "'Ready in '", "'What the voice hears'",
                  "'No moods'", "'Mood: '", "'Moods: '", "'Words'", "'How to say it'", "'Speak changes'", "'Reset'", "'Start voice'", "'Voices · '"):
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
def test_hovering_the_moods_pill_shows_every_mood_in_order():
    script = qvu.JS + r"""
global.document = {createElement: tag => ({tag: tag, textContent: ''})};
const many = qtMoodPill(['contemplation', 'contentment', 'awe', 'pride']), one = qtMoodPill(['fear']);
console.log(JSON.stringify({text: many.textContent, title: many.title, one: one.title || ''}));
"""
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(script)
    out = json.loads(subprocess.run([NODE, f.name], capture_output=True, text=True, encoding="utf-8", check=True).stdout)
    assert out == {"text": "Moods: contemplation, contentment +2", "title": "contemplation, contentment, awe, pride", "one": ""}


def test_a_removed_tag_never_joins_two_sentences():
    """The tester's line (2026-12-05): "current. [emotion-contentment]Draconic" was spoken as "current.Draconic"."""
    breeze = next(m for m in ve.VOICE_MODELS.values() if m.directions and not m.uses_tags)
    conv = vs.convert_tags("a... deep... current. [emotion-contentment][prosody-speed_slow]Draconic... breath... [prosody-speed_very_slow]", sounds=False)[0]
    words, _how = ve.spoken_parts(breeze, conv)
    assert words == "a... deep... current. Draconic... breath..."
    assert ve.remove_tags("Well<|emotion:fear|>, fine.<|emotion:awe|>") == "Well, fine." and ve.remove_tags("a <|emotion:awe|> b") == "a b"


def test_the_way_to_say_it_never_repeats_a_word():
    """The tester's line (2026-12-05): "Speak thoughtfully and slowly, slowly, very slowly." """
    line = "<|emotion:contemplation|>The wind.<|emotion:contentment|><|prosody:speed_slow|>Draconic.<|prosody:speed_very_slow|>"
    assert ve.direction_from_tags(line) == "Speak thoughtfully and slowly, calm and content, very slowly."
    assert ve.direction_from_tags("<|emotion:contemplation|>Hm.<|prosody:speed_slow|>") == "Speak thoughtfully and slowly."
    assert ve.direction_from_tags("<|prosody:speed_fast|>Go<|prosody:speed_very_fast|>!") == "Speak very quickly."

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


# ---- What the voice hears: edits are a test until Use in the game (2026-12-05) ---------------------------------------------------------
@pytest.mark.asyncio
async def test_a_test_line_carries_the_speakers_strength_or_its_own_and_saves_nothing(app_here, monkeypatch):
    await install(app_here)
    app_here.engine.set_person_strength("Nazeem", 6)
    got = []
    service = app_here.handles.service
    own = service.quick_line

    async def spy(text, voice, exact=None, guidance_scale=None):
        got.append(guidance_scale)
        return await own(text, voice, exact, guidance_scale=guidance_scale)
    monkeypatch.setattr(service, "quick_line", spy)
    for body in ({"who": "nazeem"}, {"who": "Nazeem", "strength": 9}, {"who": "Lydia"}, {}):
        r = await speak(app_here, text="Hello there, traveller.", **body)
        assert r.status_code == 200, r.text
    assert got == [6, 9, 4, None]          # the speaker's own, this test's own, Everyone's, and none for a line with no speaker
    assert app_here.engine.emotion_people == {"Nazeem": 6}


@pytest.mark.asyncio
async def test_this_tests_mood_words_change_what_the_voice_hears_and_are_never_saved(app_here):
    await install(app_here)
    app_here.engine.model_key = "breeze"
    app_here.engine.catalog = {**app_here.engine.catalog, "breeze": ve.VOICE_MODELS["breeze"]}

    async def hears(**body):
        return (await app_here.client.post("/quicktest/voice/hears", json={"text": "[emotion-anger]Get out of my shop.", **body})).json()
    assert (await hears())["how"] == "Speak angrily."
    assert (await hears(moods={"emotion:anger": "furiously, through gritted teeth"}))["how"] == "Speak furiously, through gritted teeth."
    assert (await hears(moods={"emotion:anger": "", "emotion:nonsense": "x"}))["how"] == "Speak angrily."
    assert app_here.engine.mood_words == {} and (await hears())["how"] == "Speak angrily."


HEARS_PAGE = r"""
function mk(tag) {
  const el = { tag: tag, children: [], className: '', own: '', hidden: false, dataset: {}, attrs: {}, value: '', disabled: false, listeners: {}, title: '', style: {}, scrollHeight: 0 };
  Object.defineProperty(el, 'textContent', { get() { return this.own + this.children.map(c => c.textContent).join(''); }, set(t) { this.own = String(t); this.children = []; } });
  Object.defineProperty(el, 'classList', { get() { const self = el; return {
    toggle(c, on) { const s = new Set(self.className.split(' ').filter(Boolean)); if (on === undefined ? !s.has(c) : on) s.add(c); else s.delete(c); self.className = Array.from(s).join(' '); },
    contains(c) { return self.className.split(' ').indexOf(c) >= 0; } }; } });
  Object.defineProperty(el, 'firstChild', { get() { return this.children[0]; } });
  el.append = (...k) => { for (const c of k) el.children.push(typeof c === 'string' ? { textContent: c, children: [] } : c); };
  el.replaceChildren = (...k) => { el.own = ''; el.children = []; el.append(...k); };
  el.setAttribute = (k, v) => { el.attrs[k] = v; };
  el.addEventListener = (t, f) => { (el.listeners[t] = el.listeners[t] || []).push(f); };
  return el;
}
global.document = { createElement: mk, querySelector: () => null };
global.$ = () => null;
function all(el, pred, out) { out = out || []; if (pred(el)) out.push(el); for (const c of el.children || []) all(c, pred, out); return out; }
function one(el, pred) { return all(el, pred)[0]; }
const byText = (root, tag, t) => one(root, e => e.tag === tag && e.textContent === t);
const has = (e, c) => (' ' + (e.className || '') + ' ').indexOf(' ' + c + ' ') >= 0;
function type(el, value) { el.value = value; for (const f of el.listeners.input || []) f(); }
const rowOf = (box, mood) => all(box, e => e.tag === 'tr').find(tr => { const n = one(tr, c => has(c, 'qt-mn')); return n && n.textContent === mood; });
const tick = (box, mood, n) => all(rowOf(box, mood), e => has(e, 'qt-tk'))[n || 0];          // a mood's tick box for speaker n (0 = the first)
const pillOf = (box, label) => one(box, e => e.tag === 'button' && has(e, 'qt-pre') && (e.textContent === label || e.textContent === label + ' \u00d7'));
const MOODS = [{ key: 'emotion:pride', name: 'pride', words: 'proudly', builtIn: 'proudly' }, { key: 'emotion:anger', name: 'anger', words: 'angrily', builtIn: 'angrily' },
               { key: 'emotion:fear', name: 'fear', words: 'fearfully, with a shaky voice', builtIn: 'fearfully, with a shaky voice' },
               { key: 'style:whispering', name: 'whispering', words: 'in a whisper', builtIn: 'in a whisper' }];
let saved = { everyone: 1, people: [{ name: 'Nazeem', strength: 4 }], moods: MOODS };
const posts = [];
const HEARD = { ok: true, words: 'By the Nine, out of my way.', how: 'Speak proudly, angrily.', takesHow: true, moods: ['pride', 'anger'] };
global.fetch = async (url, opts) => {
  const body = opts && opts.body ? JSON.parse(opts.body) : null;
  if (opts && opts.method === 'POST' && url !== '/quicktest/voice/hears' && url !== '/quicktest/voice/sentences') posts.push([url, body]);
  if (url === '/config/voice/emotion-people' && body) saved = { ...saved, people: [{ name: body.name, strength: body.strength }] };
  if (url === '/config/voice/mood-words') saved = { ...saved, moods: MOODS.map(m => m.key === body.key ? { ...m, words: body.words, changed: true } : m) };
  const data = url === '/quicktest/voice/hears' ? HEARD : saved;
  return { ok: true, json: async () => JSON.parse(JSON.stringify(data)) };
};
const spoke = [];
qtSpeak = v => { spoke.push(JSON.parse(JSON.stringify(v.ask))); };
qtUnlockAudio = () => {};
const sleep = ms => new Promise(r => setTimeout(r, ms));
(async () => {
  const out = {};
  const v = { reply: '[emotion-pride]By the Nine, [emotion-anger]out of my way.', who: 'Nazeem', open: false, fold: mk('div'), ask: { text: 'x' } };
  qtSpoken.push(v);
  await qtLoadHears(v);
  const sum = one(v.fold, e => has(e, 'qt-sum')), box = one(v.fold, e => has(e, 'qt-hears'));
  out.folded = [box.hidden, sum.textContent];
  sum.onclick();
  out.opened = !box.hidden;
  out.remembered = qtHearsOpen;          // opening one box is remembered for the next reply, which is drawn open (and closing it is remembered too)
  const next = { reply: 'Hi again.', who: 'Nazeem', open: qtHearsOpen, fold: mk('div'), ask: { text: 'Hi again.' } };
  qtSpoken.push(next);
  await qtLoadHears(next);
  out.nextOpen = !one(next.fold, e => has(e, 'qt-hears')).hidden;
  one(next.fold, e => has(e, 'qt-sum')).onclick();
  out.afterClose = [qtHearsOpen, one(next.fold, e => has(e, 'qt-hears')).hidden, !box.hidden];          // (a reply already on the page keeps its own state)
  one(next.fold, e => has(e, 'qt-sum')).onclick();
  const tall = one(next.fold, e => e.tag === 'textarea' && e.value === HEARD.how);          // (on the second reply, so the first reply's edit count stays as it was)
  out.how = [tall.tag, tall.rows];
  tall.scrollHeight = 90; type(tall, HEARD.how + ' and more words'); out.fitShort = [tall.style.height, tall.style.overflowY];
  tall.scrollHeight = 400; type(tall, HEARD.how + ' and a very long direction'); out.fitLong = [tall.style.height, tall.style.overflowY];
  const how = one(box, e => e.tag === 'textarea' && e.value === HEARD.how), slider = one(box, e => e.tag === 'input' && e.type === 'range');
  const glob = one(box, e => has(e, 'qt-glob')), use = byText(box, 'button', 'Use in the game'), speakBtn = byText(box, 'button', 'Speak changes');
  out.start = [glob.textContent, use.disabled, speakBtn.className, slider.value, one(box, e => has(e, 'qt-sline')).textContent];
  out.pills = all(box, e => has(e, 'qt-pre')).map(e => e.textContent);
  tick(box, 'anger').onclick(); out.angry = how.value;
  tick(box, 'fear').onclick(); out.afraid = how.value;
  byText(box, 'button', 'Neutral').onclick(); out.neutral = how.value;
  byText(box, 'button', 'As written').onclick(); out.asWritten = how.value;
  out.lit = all(box, e => has(e, 'qt-pre') && has(e, 'on')).map(e => e.textContent);
  out.afterPreset = [glob.textContent, use.disabled, speakBtn.className];          // a preset is a test of How to say it: nothing to save yet
  out.moodRows = all(box, e => has(e, 'qt-mn')).map(e => e.textContent);
  out.moodTicks = all(box, e => has(e, 'qt-tk')).map(e => e.textContent);
  out.head = [one(box, e => has(e, 'qt-label')).textContent, all(box, e => has(e, 'qt-num')).length, one(box, e => has(e, 'qt-mck')).children.length];
  type(slider, '7');
  out.edited = [glob.textContent, use.disabled, speakBtn.className];
  const anger = one(box, e => e.tag === 'input' && e.value === 'angrily');
  type(anger, 'furiously');
  out.twoEdits = glob.textContent;
  byText(box, 'button', 'Neutral').onclick(); tick(box, 'anger').onclick(); out.angryNow = how.value;
  speakBtn.onclick(); out.spoke = spoke[0];
  await qtUseInGame(v);
  out.posts = posts.splice(0);
  out.afterUse = [glob.textContent, use.disabled, one(box, e => has(e, 'qt-sline')).textContent];
  // Reset edits: a fresh reply, one edit, then Reset edits takes it away and draws the box again
  const w = { reply: 'Hi.', who: 'Carlotta Valentia', open: true, fold: mk('div'), ask: { text: 'Hi.' } };
  qtSpoken.push(w);
  await qtLoadHears(w);
  let wbox = one(w.fold, e => has(e, 'qt-hears'));
  out.carlotta = one(wbox, e => has(e, 'qt-sline')).textContent;
  type(one(wbox, e => e.tag === 'input' && e.type === 'range'), '3');
  out.wEdited = one(wbox, e => has(e, 'qt-glob')).textContent;
  byText(wbox, 'button', 'Reset edits').onclick();
  await sleep(20);
  wbox = one(w.fold, e => has(e, 'qt-hears'));
  out.wReset = [one(wbox, e => has(e, 'qt-glob')).textContent, byText(wbox, 'button', 'Use in the game').disabled, one(wbox, e => e.type === 'range').value];
  out.wPosts = posts.length;
  console.log(JSON.stringify(out));
  process.exit(0);
})();
"""


@pytest.mark.skipif(NODE is None, reason="Node isn't installed")
def test_what_the_voice_hears_starts_folded_and_edits_stay_a_test_until_use_in_the_game():
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(qvu.JS + HEARS_PAGE)
    out = json.loads(subprocess.run([NODE, f.name], capture_output=True, text=True, encoding="utf-8", check=True, timeout=60).stdout)
    assert out["folded"] == [True, "▸What the voice hearsMoods: pride, anger"] and out["opened"]
    assert out["start"] == ["", True, "qt-outl", "4", "Just for Nazeem. Use the default (1)"]
    assert out["pills"] == ["As written", "Neutral", "Pride ×", "Anger ×"], "the pills only show what is picked (no More menu, no wall of moods)"
    # the ticks in the list are the one truth: unticking anger drops it, ticking fear adds it, Neutral empties it, As written puts the reply's own back
    assert (out["angry"], out["afraid"], out["neutral"], out["asWritten"]) == ("Speak proudly.", "Speak proudly, fearfully, with a shaky voice.", "", "Speak proudly, angrily.")
    assert out["lit"] == ["As written", "Pride ×", "Anger ×"] and out["afterPreset"] == ["", True, ""]
    assert out["moodRows"] == ["anger", "fear", "pride", "whispering"], "every mood the voice has, alphabetical by the shown name; the reply's own are not moved up"
    assert out["moodTicks"] == ["✓", "", "✓", ""] and out["head"] == ["Pick moods and edit how they sound", 0, 1], "one speaker: one tick column, no numbers"
    assert (out["remembered"], out["nextOpen"], out["afterClose"]) == (True, True, [False, True, True]) and out["how"] == ["textarea", 2]
    assert out["fitShort"] == ["92px", "hidden"] and out["fitLong"] == ["200px", "auto"]
    assert out["edited"] == ["● 1 edit is only in this test so far", False, ""]
    assert out["twoEdits"] == "● 2 edits are only in this test so far" and out["angryNow"] == "Speak furiously."
    assert out["spoke"] == {"exact": {"words": "By the Nine, out of my way.", "how": "Speak furiously."}, "strengths": [7]}
    assert out["posts"] == [["/config/voice/emotion-people", {"name": "Nazeem", "strength": 7}], ["/config/voice/mood-words", {"key": "emotion:anger", "words": "furiously"}]]
    assert out["afterUse"] == ["", True, "Just for Nazeem. Use the default (1)"]
    assert out["carlotta"] == "The default. Move it to set one for Carlotta Valentia."
    assert out["wEdited"] == "● 1 edit is only in this test so far"
    assert out["wReset"] == ["", True, "1"] and out["wPosts"] == 0


# ---- 5.1: moods mix and match (design/mockup-moods-fold-and-more.html) ---------------------------------------------------------------------------
def test_the_pill_names_cover_the_21_moods_2_styles_and_6_speeds_and_pitches():
    groups = dict(qvu.MORE_GROUPS)
    assert list(groups) == ["Moods", "Styles", "Speed and pitch"]
    assert len(groups["Moods"]) == 21 and groups["Moods"][0] == ("emotion:affection", "Affection") and ("emotion:awe", "Awe") in groups["Moods"]
    assert groups["Styles"] == [("style:singing", "Singing"), ("style:shouting", "Shouting")]
    assert [n for _k, n in groups["Speed and pitch"]] == ["Very slow", "Slow", "Fast", "Very fast", "Low pitch", "High pitch"]
    assert {k for g in groups.values() for k, _n in g} | {"style:whispering"} == set(ve.DIRECTIONS)


JOIN_CASES = [["emotion:anger", "emotion:awe"], ["emotion:determination", "emotion:awe", "prosody:pitch_low"], ["emotion:contemplation", "prosody:speed_slow"],
              ["prosody:speed_slow", "prosody:speed_very_slow"], ["prosody:speed_fast", "emotion:fear", "prosody:speed_very_fast"], ["style:whispering"], []]


@pytest.mark.skipif(NODE is None, reason="Node isn't installed")
def test_two_moods_on_at_once_make_one_how_to_say_it_the_way_a_game_lines_tags_do():
    js = qvu.JS + "\nconst W = " + json.dumps(ve.DIRECTIONS) + ";\nconsole.log(JSON.stringify(" + json.dumps(JOIN_CASES) + ".map(ks => qtJoinMoods(ks, k => W[k]))));\n"
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write("global.document = undefined;\n" + js)
    got = json.loads(subprocess.run([NODE, f.name], capture_output=True, text=True, encoding="utf-8", check=True, timeout=60).stdout)
    assert got == [ve.direction_from_tags("".join(f"<|{k}|>" for k in ks) + "Hi.") for ks in JOIN_CASES]
    assert got[0] == "Speak angrily, in awe, hushed and amazed."


MIX_PAGE = HEARS_PAGE.split("(async () => {")[0].replace(
    "               { key: 'style:whispering', name: 'whispering', words: 'in a whisper', builtIn: 'in a whisper' }];",
    "               { key: 'style:whispering', name: 'whispering', words: 'in a whisper', builtIn: 'in a whisper' },\n"
    "               { key: 'emotion:awe', name: 'awe', words: 'in awe, hushed and amazed', builtIn: 'in awe, hushed and amazed' },\n"
    "               { key: 'prosody:pitch_low', name: 'pitch low', words: 'deeply', builtIn: 'in a low pitch', changed: true }];") + r"""
const rowsOn = box => all(box, e => e.tag === 'tr').filter(tr => all(tr, c => has(c, 'qt-tk') && has(c, 'on')).length).map(tr => one(tr, c => has(c, 'qt-mn')).textContent);          // (the moods that are ticked: every other mood is listed too, unticked)
const litPills = box => all(box, e => has(e, 'qt-pre') && has(e, 'on')).map(e => e.textContent);
(async () => {
  const out = {};
  qtWantMood('emotion:awe');          // the Voice tab's → before any reply: picked once one arrives
  const v = { reply: '[emotion-pride]By the Nine, [emotion-anger]out of my way.', who: 'Nazeem', open: false, fold: mk('div'), ask: { text: 'x' } };
  qtSpoken.push(v);
  await qtLoadHears(v);
  const box = one(v.fold, e => has(e, 'qt-hears')), how = one(box, e => e.tag === 'textarea' && has(e, 'qt-mono') && e.value.indexOf('Speak') === 0);
  out.wanted = [v.open, how.value, rowsOn(box), litPills(box)];
  out.everyMood = all(box, e => has(e, 'qt-mn')).length;
  const names = () => all(box, e => has(e, 'qt-mn')).map(e => e.textContent);
  out.order0 = names();
  byText(box, 'button', 'Neutral').onclick();
  tick(box, 'anger').onclick(); tick(box, 'whispering').onclick();
  out.two = [how.value, litPills(box), rowsOn(box)];
  tick(box, 'pitch low').onclick();
  out.picked = [how.value, litPills(box), rowsOn(box)];
  pillOf(box, 'Low pitch').onclick();
  out.offAgain = [how.value, litPills(box), rowsOn(box)];
  pillOf(box, 'Anger').onclick();
  out.angryOff = [how.value, rowsOn(box)];
  // the tester's bug: the phrase deleted by hand, the mood still ticked. The text is now the player's own; the ticks stay; the next tick rebuilds the text from the ticks.
  type(how, 'Speak like a pirate.');
  out.hand = [how.value, litPills(box), rowsOn(box)];
  tick(box, 'fear').onclick();
  out.rebuilt = [how.value, litPills(box), rowsOn(box)];
  type(how, '');
  tick(box, 'fear').onclick();
  out.untickAfterHand = [how.value, rowsOn(box)];
  pillOf(box, 'As written').onclick();
  out.asWritten = [how.value, litPills(box), rowsOn(box)];
  out.orderEnd = names();
  console.log(JSON.stringify(out));
  process.exit(0);
})();
"""


@pytest.mark.skipif(NODE is None, reason="Node isn't installed")
def test_moods_mix_and_match_in_quick_test():
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(qvu.JS + MIX_PAGE)
    out = json.loads(subprocess.run([NODE, f.name], capture_output=True, text=True, encoding="utf-8", check=True, timeout=60).stdout)
    assert out["wanted"] == [True, "Speak proudly, angrily, in awe, hushed and amazed.", ["anger", "awe", "pride"], ["Pride ×", "Anger ×", "Awe ×"]], "the Voice tab's → before a reply: picked once it arrives"
    assert out["order0"] == sorted(out["order0"], key=str.lower) and out["orderEnd"] == out["order0"], "alphabetical, and ticking, unticking and hand edits never move a row"
    assert out["everyMood"] == 6, "every mood the voice has is in the list, not only the ones the reply uses"
    assert out["two"] == ["Speak angrily, in a whisper.", ["Anger ×", "Whispering ×"], ["anger", "whispering"]], "ticked in the order they were ticked, joined like a game line's tags"
    assert out["picked"] == ["Speak angrily, in a whisper, deeply.", ["Anger ×", "Whispering ×", "Low pitch ×"], ["anger", "pitch low", "whispering"]]
    assert out["offAgain"] == ["Speak angrily, in a whisper.", ["Anger ×", "Whispering ×"], ["anger", "whispering"]], "a pill's cross unticks it in the list"
    assert out["angryOff"] == ["Speak in a whisper.", ["whispering"]]
    assert out["hand"] == ["Speak like a pirate.", ["Whispering ×"], ["whispering"]], "typed by hand: the text is theirs and the ticks stay as they are"
    assert out["rebuilt"] == ["Speak in a whisper, fearfully, with a shaky voice.", ["Whispering ×", "Fear ×"], ["fear", "whispering"]], "the next tick rebuilds the text from the ticks"
    assert out["untickAfterHand"] == ["Speak in a whisper.", ["whispering"]]
    assert out["asWritten"] == ["Speak proudly, angrily.", ["As written", "Pride ×", "Anger ×"], ["anger", "pride"]]


# ---- pick moods by ticking them in the list: two speakers get a tick column each, numbered, one colour in two looks (solid and outline) --------------
TWO_PAGE = HEARS_PAGE.split("(async () => {")[0] + r"""
(async () => {
  const out = {};
  const v = { reply: 'x', who: 'Nazeem', parts: [{ speaker: 'Nazeem', text: '[emotion-pride]Hi.' }, { speaker: 'Carlotta', text: '[emotion-anger]Go.' }], open: true, fold: mk('div'), ask: { text: 'x' } };
  qtSpoken.push(v);
  global.fetch = (f => async (url, opts) => {          // one answer per speaker: the first has pride, the second anger
    if (url === '/quicktest/voice/hears') { const t = JSON.parse(opts.body).text; return { ok: true, json: async () => (t.indexOf('pride') > 0 ? { ok: true, words: 'Hi.', how: 'Speak proudly.', takesHow: true, moods: ['pride'] } : { ok: true, words: 'Go.', how: 'Speak angrily.', takesHow: true, moods: ['anger'] }) }; }
    return f(url, opts);
  })(global.fetch);
  await qtLoadHears(v);
  const box = one(v.fold, e => has(e, 'qt-hears'));
  const nums = all(box, e => has(e, 'qt-num')).map(e => [e.textContent, has(e, 'qt-s1') ? 's1' : has(e, 'qt-s2') ? 's2' : '']);
  out.numbers = nums;          // two badges before the names, two in the list's header
  out.cols = [rowOf(box, 'pride'), rowOf(box, 'anger')].map(tr => all(tr, e => has(e, 'qt-tk')).map(e => [e.textContent, e.attrs['aria-label'], has(e, 'qt-s1') ? 's1' : 's2']));
  const hows = all(box, e => e.tag === 'textarea' && has(e, 'qt-mono') && e.value.indexOf('Speak') === 0);
  out.hows = hows.map(h => h.value);
  const pillsOf = n => all(all(box, e => has(e, 'qt-presets'))[n], e => has(e, 'qt-pre') && has(e, 'on')).map(e => [e.textContent, has(e, 'qt-s1') ? 's1' : has(e, 'qt-s2') ? 's2' : '']);
  out.pills = [pillsOf(0), pillsOf(1)];
  tick(box, 'fear', 1).onclick();          // fear for the second speaker only
  out.after = [hows.map(h => h.value), pillsOf(0), pillsOf(1)];
  tick(box, 'anger', 1).onclick();
  out.untick = [hows[1].value, pillsOf(1)];
  console.log(JSON.stringify(out));
  process.exit(0);
})();
"""


@pytest.mark.skipif(NODE is None, reason="Node isn't installed")
def test_two_speakers_get_a_tick_column_each_numbered_in_one_colour_two_looks():
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(qvu.JS + TWO_PAGE)
    out = json.loads(subprocess.run([NODE, f.name], capture_output=True, text=True, encoding="utf-8", check=True, timeout=60).stdout)
    assert out["numbers"] == [["1", "s1"], ["2", "s2"], ["1", "s1"], ["2", "s2"]], "a number badge before each name and the same two over the tick columns; speaker 1 solid, speaker 2 an outline"
    assert out["cols"] == [[["✓", "pride, speaker 1", "s1"], ["", "pride, speaker 2", "s2"]], [["", "anger, speaker 1", "s1"], ["✓", "anger, speaker 2", "s2"]]]
    assert out["hows"] == ["Speak proudly.", "Speak angrily."]
    assert out["pills"] == [[["As written", ""], ["Pride ×", "s1"]], [["As written", ""], ["Anger ×", "s2"]]], "a ticked mood is a pill in its speaker's look; As written and Neutral stay plain"
    assert out["after"][0] == ["Speak proudly.", "Speak angrily, fearfully, with a shaky voice."], "each speaker's ticks are separate; the words are shared"
    assert out["untick"][0] == "Speak fearfully, with a shaky voice."


# ---- Speak changes always answers: busy at once, a failure said on the box's own line --------------------------------------------------------------
SPEAK_PAGE = HEARS_PAGE.split("(async () => {")[0].replace("qtSpeak = v => { spoke.push(JSON.parse(JSON.stringify(v.ask))); };", "") + r"""
const mk0 = document.createElement;
document.createElement = t => { const e = mk0(t); e.prepend = (...k) => { e.children.unshift(...k); }; return e; };          // (the stand-in element has no prepend)
global.mpWarnEl = (t, o) => { const e = mk('span'); e.className = 'mp-wl'; e.textContent = t; return e; };
global.mpWarnNodes = t => [t];
const store = { 'quicktest.speak': '1' };
global.window = { localStorage: { getItem: k => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); } } };
let opts = { setUp: true, ready: true, voices: [{ id: 'a', label: 'A' }] };
qtVoiceRefresh = async () => { if (opts.boom) throw new Error('boom'); qtVoiceOpts = opts; return opts; };
qtVoiceDraw = () => {};
let ctx = null, sources = [];
const fakeCtx = () => ({ state: 'running', currentTime: 0, destination: {}, resume: async () => {}, decodeAudioData: async () => ({ duration: 1 }), createBuffer: () => ({ duration: 1, getChannelData: () => [] }),
  createBufferSource: () => { const s = { start() {}, stop() {}, connect() {} }; sources.push(s); return s; } });
let speak = null, pieces = 1;
const wav = Buffer.from([1, 0, 2, 0]).toString('base64');
const baseFetch = global.fetch;
global.fetch = async (url, o) => {
  if (url === '/quicktest/voice/pieces') return { ok: true, json: async () => ({ pieces: JSON.parse(o.body).texts.map(t => Array.from({ length: pieces }, (_, n) => t + n)) }) };
  if (url === '/quicktest/voice/speak') return speak(o);
  return baseFetch(url, o);
};
const sleep2 = ms => new Promise(r => setTimeout(r, ms));
const okSpeak = async () => ({ ok: true, headers: { get: () => 'application/json' }, json: async () => ({ wav: wav }) });
const failSpeak = (status, detail, extra) => async () => ({ ok: false, status: status, headers: { get: () => 'application/json' }, json: async () => Object.assign({ detail: detail }, extra || {}) });
async function run(name, setup) {
  opts = { setUp: true, ready: true, voices: [{ id: 'a', label: 'A' }] }; ctx = null; sources = []; pieces = 1; qtAudioCtx = null; qtSpeaking = null; qtVoiceOpts = { setUp: false };
  setup();
  const v = { reply: '[emotion-pride]A very long reply.', who: '', open: true, fold: mk('div'), top: mk('div'), ask: { text: 'x' } };
  qtSpoken.push(v);
  await qtLoadHears(v);
  const box = one(v.fold, e => has(e, 'qt-hears')), btn = byText(box, 'button', 'Speak changes'), glob = one(box, e => has(e, 'qt-glob'));
  btn.onclick();
  const r = { busy: [btn.disabled, btn.textContent.trim(), v.state] };          // (straight after the press)
  await sleep2(150);
  if (sources.length && sources[0].onended) { sources.forEach(s => s.onended && s.onended()); await sleep2(20); }
  r.after = [v.state, one(box, e => e.tag === 'button' && has(e, 'qt-pre')) ? true : true, btn.disabled, btn.textContent, glob.textContent];
  out[name] = r;
}
const out = {};
(async () => {
  await run('works', () => { qtAudioCtx = null; speak = okSpeak; const c = fakeCtx(); global.window.AudioContext = function () { return c; }; qtAudioCtx = c; });
  await run('notSetUp', () => { opts = { setUp: false }; speak = failSpeak(400, "Voice isn't set up · Open the **Voice** tab."); });
  await run('engineFails', () => { speak = failSpeak(502, 'Voice failed · The voice program stopped answering.'); });
  await run('engineOff', () => { speak = failSpeak(503, 'Voice is off · Start it from the **Voice** tab.', { stopped: true }); });
  await run('hangs', () => { speak = (o) => new Promise((_, rej) => { o.signal.addEventListener('abort', () => rej(new Error('aborted'))); }); });
  await run('held', () => { speak = okSpeak; });
  await run('threw', () => { opts = { boom: true }; speak = okSpeak; });
  await run('long', () => { pieces = 3; speak = okSpeak; const c = fakeCtx(); qtAudioCtx = c; });
  console.log(JSON.stringify(out));
  process.exit(0);
})();
"""


@pytest.mark.skipif(NODE is None, reason="Node isn't installed")
def test_speak_changes_is_busy_at_once_and_says_why_it_could_not_speak():
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(qvu.JS.replace("QT_PIECE_WAIT_MS = 120000", "QT_PIECE_WAIT_MS = 60") + SPEAK_PAGE)          # (a hang is given up after 60 ms here, not 2 minutes)
    out = json.loads(subprocess.run([NODE, f.name], capture_output=True, text=True, encoding="utf-8", check=True, timeout=60).stdout)
    busy = [True, "Preparing voice...", "preparing"]
    assert all(r["busy"] == busy for r in out.values()), "every press answers at once: the button is busy and cannot be pressed twice"
    assert all(r["after"][2:3] == [False] for r in out.values()), "and is free again when it has answered"
    assert out["works"]["after"][0] in ("speaking", "ready") and out["works"]["after"][4] == ""
    assert out["notSetUp"]["after"][4] == "Voice isn't set up · Open the **Voice** tab."
    assert out["engineFails"]["after"][4] == "Voice failed · The voice program stopped answering."
    assert out["engineOff"]["after"][4].startswith("Voice is off")
    assert out["hangs"]["after"][:1] == ["error"] and out["hangs"]["after"][4].startswith("Voice didn't answer")
    assert out["held"]["after"][4].startswith("Sound held back")
    assert out["threw"]["after"][4].startswith("Couldn't speak")
    assert out["long"]["after"][4] == "" and out["long"]["after"][0] in ("speaking", "ready")


# ---- Edit by sentence (experiment, 2026-12-06): Quick Test only ---------------------------------------------------------------------------
TROLLS = ("[emotion-fear]Frost Trolls are terrible beasts. Once saw one bite a merchant's head clean off. "
          "[emotion-determination]But if we ever encounter one I will protect you.")


def test_a_reply_is_cut_into_sentences_without_splitting_titles_initials_ellipses_or_quotes():
    cut = lambda t: [s["text"] for s in qv.reply_sentences(t)]  # noqa: E731
    assert cut("Mr. Smith met Dr. Jones. Wait... what? Yes!") == ["Mr. Smith met Dr. Jones.", "Wait... what?", "Yes!"]
    assert cut("J. R. Tolkien wrote it. He said \"No.\" Then left.") == ["J. R. Tolkien wrote it.", "He said \"No.\"", "Then left."]
    assert cut("Hmm... and then? Fine.") == ["Hmm... and then?", "Fine."], "an ellipsis followed by a lowercase word goes on"
    assert cut("One sentence only") == ["One sentence only"] and cut("") == [] and cut("   ") == []
    assert cut("First line.\nSecond line.") == ["First line.", "Second line."], "a line break ends a sentence too"
    assert cut("Hello there. [emotion-fear]Run! ") == ["Hello there.", "[emotion-fear]Run!"], "a tag stays with the words after it"
    assert cut("Done. [emotion-fear]") == ["Done. [emotion-fear]"], "tags at the very end are never a sentence of their own"


def test_a_sentence_without_a_mood_tag_carries_the_one_before_and_sounds_never_carry():
    got = qv.reply_sentences(TROLLS)
    assert [s["own"] for s in got] == [True, False, True]
    assert got[1]["send"] == "[emotion-fear]Once saw one bite a merchant's head clean off.", "the untagged middle sentence is spoken afraid"
    assert got[2]["send"] == got[2]["text"] and got[0]["send"] == got[0]["text"]
    sounds = qv.reply_sentences("[emotion-fear]Oh no. [sfx-sigh]Haah, fine. Then we go.")
    assert sounds[0]["send"] == "[emotion-fear]Oh no." and sounds[1]["send"] == "[emotion-fear][sfx-sigh]Haah, fine.", "the sound tag stays where it is"
    assert sounds[1]["own"] is False and sounds[2]["send"].startswith("[emotion-fear]"), "a sound tag is not a mood: the mood still carries"
    assert [s["own"] for s in qv.reply_sentences("No tags here. None at all.")] == [False, False]
    assert qv.reply_sentences("One. Two. Three.")[2]["send"] == "Three.", "no mood, nothing to carry"


@pytest.mark.asyncio
async def test_the_sentences_route_answers_per_turn_and_changes_nothing(app_here):
    r = await app_here.client.post("/quicktest/voice/sentences", json={"texts": [TROLLS, "Just one."]})
    turns = r.json()["turns"]
    assert [len(t) for t in turns] == [3, 1] and turns[0][1]["send"].startswith("[emotion-fear]")
    assert (await app_here.client.post("/quicktest/voice/sentences", json={"texts": "nope"})).json() == {"turns": []}


SENTENCE_PAGE = HEARS_PAGE.split("(async () => {")[0] + r"""
const TAGS = { 'emotion-fear': ['fear', 'fearfully'], 'emotion-determination': ['determination', 'firmly'] };
const TEXTS = [
  { text: '[emotion-fear]Frost Trolls are terrible beasts.', own: true, send: '[emotion-fear]Frost Trolls are terrible beasts.' },
  { text: "Once saw one bite a merchant's head clean off.", own: false, send: "[emotion-fear]Once saw one bite a merchant's head clean off." },
  { text: '[emotion-determination]But I will protect you.', own: true, send: '[emotion-determination]But I will protect you.' }];
const hearsFor = text => {
  const tags = (text.match(/\[(emotion-[a-z]+)\]/g) || []).map(t => t.slice(1, -1));
  return { ok: true, words: text.replace(/\[[^\]]+\]/g, ''), how: tags.length ? 'Speak ' + tags.map(t => TAGS[t][1]).join(', ') + '.' : '', takesHow: true, moods: tags.map(t => TAGS[t][0]) };
};
let sentenceAnswer = { turns: [TEXTS] };
global.fetch = async (url, opts) => {
  const body = opts && opts.body ? JSON.parse(opts.body) : null;
  const data = url === '/quicktest/voice/sentences' ? sentenceAnswer : url === '/quicktest/voice/hears' ? hearsFor(body.text) : saved;
  return { ok: true, json: async () => JSON.parse(JSON.stringify(data)) };
};
const spoken = [];
qtSpeak = v => { spoken.push(JSON.parse(JSON.stringify(v.ask))); };
qtUnlockAudio = () => {};
const wait = ms => new Promise(r => setTimeout(r, ms));
const seen = (v) => {
  const box = one(v.fold, e => has(e, 'qt-hears'));
  return { box: box, check: one(box, e => e.tag === 'input' && e.type === 'checkbox'), blocks: all(box, e => has(e, 'qt-spk')), line: one(box, e => has(e, 'qt-sentbar')) };
};
(async () => {
  const out = {};
  const mkv = reply => ({ reply: reply, who: 'Nazeem', open: true, fold: mk('div'), ask: { text: reply } });
  const v = mkv(TEXTS.map(t => t.text).join(' ')); qtSpoken.push(v);
  await qtLoadHears(v);
  let s = seen(v);
  out.off = [s.check.checked, s.check.disabled, s.line.children[1].textContent, s.blocks.length, all(s.box, e => e.tag === 'button' && e.textContent === 'Speak as one piece').length];
  s.check.checked = true; s.check.listeners.change.forEach(f => f());
  await wait(30);
  s = seen(v);
  out.on = [s.check.checked, s.blocks.length, s.blocks.map(b => one(b, e => has(e, 'qt-sent')).textContent), s.blocks.map(b => one(b, e => has(e, 'qt-num')).textContent),
            all(s.box, e => e.tag === 'textarea' && has(e, 'qt-mono')).filter((e, n) => n % 2 === 1).map(e => e.value)];
  out.remembered = qtBySentence;
  out.columns = all(s.box, e => e.tag === 'th' && has(e, 'qt-mck'))[0].children.map(c => c.textContent);
  out.sliders = all(s.box, e => e.tag === 'input' && e.type === 'range').length;
  type(all(s.box, e => e.tag === 'input' && e.type === 'range')[1], '9');
  out.edits = [one(s.box, e => has(e, 'qt-glob')).textContent, byText(s.box, 'button', 'Use in the game').disabled];          // (a sentence's strength is only a test, and never counts as something to save)
  byText(s.box, 'button', 'Speak changes').onclick();
  out.speak = spoken[0];
  byText(s.box, 'button', 'Speak as one piece').onclick();
  await wait(30);
  out.one = spoken[1];
  out.bar = [saved.moods.length, posts.length];
  // a next reply is drawn with the switch on, a one-sentence reply never offers it, and a reply the server could not cut has no switch at all
  const w = mkv('y'); qtSpoken.push(w); await qtLoadHears(w);
  out.next = [seen(w).blocks.length, seen(w).check.checked];
  sentenceAnswer = { turns: [[TEXTS[0]]] };
  const z = mkv('z'); qtSpoken.push(z); await qtLoadHears(z);
  out.single = [seen(z).blocks.length, seen(z).check.disabled, seen(z).check.checked, seen(z).line.children[1].textContent];
  sentenceAnswer = { nothing: 1 };
  const q = mkv('q'); qtSpoken.push(q); await qtLoadHears(q);
  out.none = one(one(q.fold, e => has(e, 'qt-hears')), e => has(e, 'qt-sentbar')) === undefined;
  console.log(JSON.stringify(out));
  process.exit(0);
})();
"""


@pytest.mark.skipif(NODE is None, reason="Node isn't installed")
def test_speak_by_sentence_gives_each_sentence_its_own_block_mood_and_strength_and_nothing_is_saved():
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(qvu.JS + SENTENCE_PAGE)
    out = json.loads(subprocess.run([NODE, f.name], capture_output=True, text=True, encoding="utf-8", check=True, timeout=60).stdout)
    assert out["off"] == [False, False, "Mood tags: in 2 places in the reply.", 1, 0], "off by default: one block, the tag line, no second button"
    assert out["on"][0] is True and out["on"][1] == 3 and out["remembered"] is True
    assert out["on"][2] == ["Frost Trolls are terrible beasts.", "Once saw one bite a merchant's head clean off.", "But I will protect you."]
    assert out["on"][3] == ["1", "2", "3"] and out["columns"] == ["1", "2", "3"], "a number per sentence, the same over its tick column"
    assert out["on"][4] == ["Speak fearfully.", "Speak fearfully.", "Speak firmly."], "the sentence with no tag of its own is spoken in the mood before it"
    assert out["sliders"] == 3 and out["edits"] == ["", True]
    assert [e["words"] for e in out["speak"]["exact"]] == ["Frost Trolls are terrible beasts.", "Once saw one bite a merchant's head clean off.", "But I will protect you."]
    assert out["speak"]["strengths"] == [4, 9, 4] and out["speak"]["bySentence"] is True and len(out["speak"]["turns"]) == 3
    assert [e["how"] for e in out["speak"]["exact"]] == ["Speak fearfully.", "Speak fearfully.", "Speak firmly."]
    assert "bySentence" not in out["one"] and len(out["one"]["exact"]) == 1, "Speak as one piece is the old way: one text, one direction for all of it"
    assert out["one"]["exact"][0]["how"] == "Speak fearfully, firmly." and out["one"]["strengths"] == [4]
    assert out["bar"][1] == 0, "nothing is saved by speaking"
    assert out["next"] == [3, True], "the switch is remembered for the next reply"
    assert out["single"] == [1, True, False, "Mood tags: at the start only."], "one sentence: the switch is there but cannot be used"
    assert out["none"] is True, "a reply the server could not cut gets the box exactly as before"


def test_the_tag_line_says_where_the_tags_are():
    src = qvu.JS
    for words in ("Mood tags: none in this reply.", "Mood tags: at the start only.", "Mood tags: at the start only, so every sentence would get the same mood.",
                  "Mood tags: in 1 place in the reply.", "Mood tags: in {n} places in the reply.", "Edit by sentence (experiment)", "Speak as one piece"):
        assert words in src
    assert "bySentence" in src and "Per sentence" in src


# ---- "Voice not running" looks again by itself and clears when the voice is up (2026-12-06) ---------------------------------------------------
WATCH_PAGE = HEARS_PAGE.split("(async () => {")[0].replace("qtSpeak = v => { spoke.push(JSON.parse(JSON.stringify(v.ask))); };", "") + r"""
global.mpWarnEl = (t, o) => { const e = mk('span'); e.className = 'mp-wl'; e.textContent = t; return e; };
let calls = 0, ready = false;
qtVoiceRefresh = async () => { calls++; qtVoiceOpts = { setUp: true, ready: ready }; return qtVoiceOpts; };
const sleep3 = ms => new Promise(r => setTimeout(r, ms));
const shown = v => ({ state: v.state, warn: v.warn, canStart: v.canStart, texts: all(v.top, e => e.tag === 'button').map(b => b.textContent) });
(async () => {
  const out = {};
  const mkv = () => { const v = { reply: 'Hi.', who: '', open: false, fold: mk('div'), top: mk('div'), ask: { text: 'Hi.' }, state: 'preparing', warn: '', note: '', canStart: false }; qtSpoken.push(v); return v; };
  out.idle = (await sleep3(80), calls);                                  // no warning on the page: nothing asks
  const v = mkv();
  v.warn = "Voice not running · The voice program isn't running."; v.canStart = true; qtState(v, 'stopped');
  out.warned = shown(v);
  await sleep3(100); out.stillStopped = [v.state, calls > 0];
  global.document.hidden = true; const before = calls; await sleep3(100); out.hidden = calls === before;          // (a hidden tab asks for nothing)
  global.document.hidden = false;
  ready = true; await sleep3(100);
  out.cleared = shown(v);
  const after = calls; await sleep3(100); out.quiet = calls === after;                                           // (the warning is gone: the asking stops)
  const w = mkv(); ready = false; qtState(w, 'stopped'); await qtWatchCheck(); out.focus = [calls > after, w.state];     // (looked at again: asked at once)
  const t0 = calls; await sleep3(200); out.cap = calls - t0 <= 8;
  console.log(JSON.stringify(out));
  process.exit(0);
})();
"""


@pytest.mark.skipif(NODE is None, reason="Node isn't installed")
def test_voice_not_running_checks_again_by_itself_and_clears_when_the_voice_is_up():
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(qvu.JS.replace("QT_WATCH_MS = 5000", "QT_WATCH_MS = 40") + WATCH_PAGE)
    out = json.loads(subprocess.run([NODE, f.name], capture_output=True, text=True, encoding="utf-8", check=True, timeout=60).stdout)
    assert out["idle"] == 0, "no warning showing: nothing is asked"
    assert out["warned"]["state"] == "stopped" and "Voice not running" in out["warned"]["warn"]
    assert out["stillStopped"] == ["stopped", True] and out["hidden"] is True
    assert out["cleared"] == {"state": "ready", "warn": "", "canStart": False, "texts": ["\u25b6 Play again"]}, "the warning and its buttons go, the reply can be played"
    assert out["quiet"] is True and out["focus"][1] == "stopped" and out["focus"][0] is True
    assert out["cap"] is True, "no request storm"
