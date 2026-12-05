"""Inworld's speech to text (stt_inworld.py) and cloud voice (voice_inworld_cloud.py), against a stand-in Inworld on 127.0.0.1 (nothing real is called, no real key exists here).

The stand-in speaks what docs.inworld.ai says (read 2026-11-23): /stt/v1/transcribe, /voices/v1/voices, /voices/v1/voices:clone, DELETE /voices/v1/voices/<id>, /tts/v1/voice.
"""
import asyncio
import base64
import io
import json
import struct
import wave

import httpx
import pytest
import pytest_asyncio
from aiohttp import web
from fastapi import FastAPI

import stt_inworld
import stt_local
import voice_inworld_cloud as vic
import voice_wiring
from tests.test_stt_capture import form
from tests.test_voice_service import wav
from tests.voice_helpers import make_engine
from voice_engine import VoiceEngineError

pytestmark = pytest.mark.asyncio

KEY = "SW53b3JsZEtleUlkOnNlY3JldC10aGF0LW11c3QtbmV2ZXItYmUtbG9nZ2Vk"          # a stand-in: plain Base64, nothing a real account has
WORDS = "the secret words said aloud"
LINE = "The road north is long, but the inn ahead will have a warm fire."


class FakeInworld:
    def __init__(self):
        self.mode, self.calls, self.seen = "ok", [], {}
        self.clone_n = 0

    async def _note(self, request):
        raw = await request.read()
        body = json.loads(raw) if raw else None
        self.calls.append((request.method, request.path))
        self.seen[(request.method, request.path)] = {"auth": request.headers.get("Authorization"), "body": body}
        return body

    def _fail(self):
        m = self.mode
        if m in ("401", "402", "429", "500", "400", "404"):
            return web.Response(status=int(m), text=json.dumps({"code": 16, "message": "the secret scene must never reach a log"}))
        if m == "403":
            return web.Response(status=403, text=json.dumps({"code": 7, "message": "API key has insufficient access level for 'voices'"}))
        return None

    async def stt(self, request):
        await self._note(request)
        if self.mode == "garbage":
            return web.Response(text="<html>no</html>")
        return self._fail() or web.json_response({"transcription": {"transcript": WORDS, "isFinal": True}, "usage": {"transcribedAudioMs": 2500, "modelId": "inworld/inworld-stt-1"}})

    async def clone(self, request):
        body = await self._note(request)
        bad = self._fail()
        if bad is not None and self.mode != "404":
            return bad
        self.clone_n += 1
        return web.json_response({"voice": {"voiceId": f"ws__{body['displayName']}_{self.clone_n}", "source": "IVC"}, "audioSamplesValidated": []})

    async def delete(self, request):
        await self._note(request)
        return web.json_response({})

    async def voices(self, request):
        await self._note(request)
        return self._fail() or web.json_response({"voices": [{"voiceId": "Ashley", "displayName": "Ashley"}, {"voiceId": "Alex", "displayName": "Alex"}], "totalSize": 2})

    async def tts(self, request):
        body = await self._note(request)
        if self.mode == "unknown_voice":
            return web.Response(status=404, text=json.dumps({"code": 5, "message": "Unknown voice"}))
        if self.mode == "empty":
            return web.json_response({"audioContent": base64.b64encode(b"").decode()})
        bad = self._fail()
        if bad is not None:
            return bad
        return web.json_response({"audioContent": base64.b64encode(wav(24000, 1, 2, seconds=0.5)).decode(), "usage": {"processedCharactersCount": len(body["text"])}})


@pytest_asyncio.fixture
async def fake():
    f = FakeInworld()
    app = web.Application(client_max_size=64 * 1024 * 1024)
    app.router.add_post("/stt/v1/transcribe", f.stt)
    app.router.add_post("/voices/v1/voices:clone", f.clone)
    app.router.add_delete("/voices/v1/voices/{vid}", f.delete)
    app.router.add_get("/voices/v1/voices", f.voices)
    app.router.add_post("/tts/v1/voice", f.tts)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    f.base = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"
    yield f
    await runner.cleanup()


# ---- speech to text ------------------------------------------------------------------------------------------------------------------------------
@pytest_asyncio.fixture
async def rig(fake, tmp_path):
    cfg, logs, state = {}, [], {"key": KEY, "now": 1000.0}
    stt = stt_inworld.InworldStt(lambda: dict(cfg), lambda: state["key"], logs.append, url=fake.base + "/stt/v1/transcribe", clock=lambda: state["now"])
    import stt_capture
    app = FastAPI()
    app.include_router(stt_capture.build_router(logs.append, stt))
    client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8000")
    yield type("Rig", (), dict(fake=fake, cfg=cfg, logs=logs, state=state, stt=stt, client=client))
    await client.aclose()


async def say(rig, sound=None, language="en", fname="audio.wav"):
    parts = [("file", sound if sound is not None else wav(44100, 2, 2, seconds=2.5), fname, "audio/wav"), ("model", "openai/whisper-1", None, None)]
    if language:
        parts.insert(1, ("language", language, None, None))
    body, ctype = form(parts)
    return await rig.client.post("/v1/audio/transcriptions", content=body, headers={"content-type": ctype})


async def test_it_is_off_until_chosen_and_asks_nothing_then(rig):
    assert (await say(rig)).status_code == 501 and rig.fake.calls == []


async def test_a_wav_goes_as_sixteen_khz_mono_linear16_with_basic_and_the_text_comes_back(rig):
    rig.cfg["stt_inworld"] = True
    r = await say(rig)                                                             # (44.1 kHz stereo, as SkyrimNet might send it)
    assert r.status_code == 200 and r.json() == {"text": WORDS}
    seen = rig.fake.seen[("POST", "/stt/v1/transcribe")]
    assert seen["auth"] == f"Basic {KEY}"
    cfg = seen["body"]["transcribeConfig"]
    assert cfg == {"modelId": "inworld/inworld-stt-1", "audioEncoding": "LINEAR16", "sampleRateHertz": 16000, "numberOfChannels": 1, "language": "en"}
    pcm = base64.b64decode(seen["body"]["audioData"]["content"])
    assert abs(len(pcm) / 2 / 16000 - 2.5) < 0.05 and not pcm.startswith(b"RIFF"), "raw samples, 2.5 s long at 16 kHz"
    assert "includeWordTimestamps" not in cfg


async def test_a_sound_that_is_not_plain_pcm_goes_as_it_is_with_auto_detect(rig):
    rig.cfg["stt_inworld"] = True
    mp3 = b"ID3\x03\x00\x00\x00\x00\x00\x00" + b"\xff\xfb\x90\x00" * 400
    r = await say(rig, sound=mp3, fname="clip.mp3")
    assert r.status_code == 200
    body = rig.fake.seen[("POST", "/stt/v1/transcribe")]["body"]
    assert body["transcribeConfig"]["audioEncoding"] == "AUTO_DETECT" and base64.b64decode(body["audioData"]["content"]) == mp3
    assert "sampleRateHertz" not in body["transcribeConfig"]


async def test_a_language_that_is_not_a_short_code_is_not_passed_on(rig):
    rig.cfg["stt_inworld"] = True
    await say(rig, language="en; drop table")
    assert "language" not in rig.fake.seen[("POST", "/stt/v1/transcribe")]["body"]["transcribeConfig"]


@pytest.mark.parametrize("mode,status,sentence", [
    ("401", 401, "Key not accepted · Inworld didn't accept the key. Check it in the Providers tab."),
    ("403", 401, "Key not accepted · Inworld didn't accept the key. Check it in the Providers tab."),
    ("402", 402, "No Inworld credits left · Inworld says there are no credits left."),
    ("429", 503, "Inworld is busy · Inworld is busy right now. Try again in a moment."),
    ("500", 503, "Inworld is busy · Inworld is busy right now. Try again in a moment."),
    ("400", 502, "Couldn't read recording · Inworld couldn't read that recording."),
    ("garbage", 502, "Unexpected Inworld reply · Inworld sent back something MultiProxy couldn't read."),
])
async def test_every_trouble_is_one_plain_sentence_and_nothing_raw_reaches_the_player_or_the_log(rig, mode, status, sentence):
    rig.cfg["stt_inworld"] = True
    rig.fake.mode = mode
    r = await say(rig)
    assert r.status_code == status and r.json()["error"]["message"] == sentence
    assert "secret scene" not in r.text and "secret scene" not in " ".join(rig.logs) and KEY not in " ".join(rig.logs)


async def test_no_key_is_a_plain_refusal_and_asks_nothing(rig):
    rig.cfg["stt_inworld"] = True
    rig.state["key"] = None
    r = await say(rig)
    assert r.status_code == 401 and r.json()["error"]["message"] == "Inworld key needed · No Inworld key is saved. Add it in the Providers tab." and rig.fake.calls == []


async def test_the_log_says_who_and_how_long_and_never_the_words_or_the_key(rig):
    rig.cfg["stt_inworld"] = True
    await say(rig)
    line = " ".join(rig.logs)
    assert "Speech to text via Inworld: 2.5 s of sound, answered in" in line and WORDS not in line and KEY not in line


async def test_the_switch_answers_with_the_one_that_is_on(rig):
    cfg = {"stt_inworld": True}
    xai = type("X", (), {"enabled": lambda s: False})()
    local = type("L", (), {"enabled": lambda s: False})()
    sw = stt_local.SttSwitch(xai, local, stt_inworld.InworldStt(lambda: cfg, lambda: KEY, lambda m: None))
    assert sw.enabled() is True and sw._cloud() is sw.inworld
    cfg.clear()
    assert sw.enabled() is False


# ---- the Voice tab's switches --------------------------------------------------------------------------------------------------------------------
@pytest_asyncio.fixture
async def tab(fake, tmp_path):
    engine, _src, _ = make_engine(tmp_path / "g")
    cfg, key = {}, {"v": None}
    app = FastAPI()
    handles = voice_wiring.setup(app, lambda: json.loads(json.dumps(cfg)), lambda d: (cfg.clear(), cfg.update(d)), lambda: str(tmp_path / "settings"), lambda s: s,
                                 __import__("logging").getLogger("t"), this_pc=lambda: "gaming-pc", engine=engine, main_port=lambda: 8123, xai_key=lambda: None,
                                 inworld_key=lambda: key["v"], inworld_stt_url=fake.base + "/stt/v1/transcribe", inworld_base=fake.base)
    client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8123", timeout=30)
    yield type("Tab", (), dict(client=client, cfg=cfg, key=key, handles=handles, tmp=tmp_path))
    await client.aclose()
    await engine.close()


async def test_the_speech_to_text_choice_inworld_needs_the_key_and_the_others_forget_it(tab):
    r = await tab.client.post("/config/voice/stt", json={"choice": "inworld"})
    assert r.status_code == 400 and "stt_inworld" not in tab.cfg
    tab.key["v"] = KEY
    r = await tab.client.post("/config/voice/stt", json={"choice": "inworld"})
    assert r.status_code == 200 and r.json()["choice"] == "inworld" and tab.cfg["stt_inworld"] is True and r.json()["hasInworldKey"] is True
    r = await tab.client.post("/config/voice/stt", json={"choice": "off"})
    assert r.json()["choice"] == "off" and "stt_inworld" not in tab.cfg
    await tab.client.post("/config/voice/stt", json={"choice": "inworld"})
    r = await tab.client.post("/config/voice/stt", json={"on": True})
    assert r.status_code == 400, "xAI has no key here, and the old on/off setting still means xAI"


async def test_the_default_is_unchanged_off(tab):
    st = (await tab.client.get("/config/voice/overview")).json()
    assert st["stt"]["choice"] == "off" and st["inworld"] == {"on": False, "confirmed": False, "hasKey": False, "problem": "", "last": None}


async def test_the_voice_switch_needs_the_key_and_turns_the_routing_over(tab):
    r = await tab.client.post("/config/voice/inworld", json={"on": True})
    assert r.status_code == 400 and "voice_cloud" not in tab.cfg
    tab.key["v"] = KEY
    r = await tab.client.post("/config/voice/inworld", json={"on": True})
    assert r.status_code == 200 and r.json()["on"] is True and tab.cfg["voice_cloud"] == "inworld"
    st = (await tab.client.get("/config/voice/overview")).json()
    assert st["status"]["ready"] is True and st["status"]["model"] == "inworld" and st["inworld"]["on"] is True
    r = await tab.client.post("/config/voice/inworld", json={"on": False})
    assert r.json()["on"] is False and "voice_cloud" not in tab.cfg


async def test_checking_the_key_lists_the_voices_and_says_a_refusal_plainly(tab, fake):
    tab.key["v"] = KEY
    d = (await tab.client.get("/config/voice/inworld/voices")).json()
    assert d == {"ok": True, "count": 2, "names": ["Ashley", "Alex"], "error": ""}
    fake.mode = "401"
    d = (await tab.client.get("/config/voice/inworld/voices")).json()
    assert d["ok"] is False and d["error"] == vic.KEY_REFUSED
    tab.key["v"] = None
    assert (await tab.client.get("/config/voice/inworld/voices")).json()["error"] == vic.NO_KEY


# ---- the voice -----------------------------------------------------------------------------------------------------------------------------------
class Clips:
    def __init__(self, clip=None, words=""):
        self.clip, self.words = clip, words

    def resolve(self, voice, upload):
        return self.clip or upload

    def words_for(self, voice):
        return self.words


@pytest_asyncio.fixture
async def v(fake, tmp_path):
    state = {"key": KEY, "clips": Clips(), "slots": 4}
    logs = []
    eng = vic.InworldVoice(lambda: state["key"], lambda: state["clips"], lambda: tmp_path / "set" / "inworld_voices.json", logs.append, slots=lambda: state["slots"], base=fake.base)
    yield type("V", (), dict(eng=eng, state=state, logs=logs, fake=fake, tmp=tmp_path))


SAMPLE = wav(24000, 1, 2, seconds=6)


async def test_the_status_says_what_is_missing_and_what_is_ready(v):
    assert v.eng.status()["ready"] is True and v.eng.status()["model"] == "inworld" and v.eng.line_slots() == 4
    v.state["key"] = None
    s = v.eng.status()
    assert s["ready"] is False and s["detail"] == vic.NO_KEY and v.eng.not_ready_message() == vic.NO_KEY
    with pytest.raises(VoiceEngineError) as e:
        await v.eng.synthesize(LINE, SAMPLE, voice="femalenord")
    assert e.value.message == vic.NO_KEY and v.fake.calls == []


async def test_a_sample_is_cloned_once_and_every_line_uses_the_clone(v):
    for _ in range(3):
        res = await v.eng.synthesize(LINE, SAMPLE, voice="FemaleNord.wav")
    assert [c for c in v.fake.calls if c[1].endswith(":clone")] == [("POST", "/voices/v1/voices:clone")] and v.fake.clone_n == 1
    assert sum(1 for c in v.fake.calls if c == ("POST", "/tts/v1/voice")) == 3
    clone = v.fake.seen[("POST", "/voices/v1/voices:clone")]
    assert clone["auth"] == f"Basic {KEY}" and clone["body"]["displayName"].startswith("multiproxy_femalenord_") and clone["body"]["languageCode"] == "auto"
    assert base64.b64decode(clone["body"]["voiceSamples"][0]["audioData"]) == SAMPLE and "transcription" not in clone["body"]["voiceSamples"][0]
    tts = v.fake.seen[("POST", "/tts/v1/voice")]["body"]
    assert tts["voiceId"].startswith("ws__multiproxy_femalenord_") and tts["modelId"] == "inworld-tts-2" and tts["text"] == LINE
    assert tts["audioConfig"] == {"audioEncoding": "LINEAR16", "sampleRateHertz": 24000}
    with wave.open(io.BytesIO(res.wav), "rb") as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (24000, 1, 2)
    assert res.audio_ms and abs(res.audio_ms - 500) < 5


async def test_the_clone_survives_a_restart_and_a_changed_sample_is_cloned_again_and_the_old_one_deleted(v, fake):
    await v.eng.synthesize(LINE, SAMPLE, voice="femalenord")
    again = vic.InworldVoice(lambda: KEY, lambda: Clips(), lambda: v.tmp / "set" / "inworld_voices.json", lambda m: None, base=fake.base)
    await again.synthesize(LINE, SAMPLE, voice="femalenord")
    assert fake.clone_n == 1
    other = wav(24000, 1, 2, seconds=7)
    await again.synthesize(LINE, other, voice="femalenord")
    assert fake.clone_n == 2 and any(c[0] == "DELETE" for c in fake.calls)
    assert fake.seen[("DELETE", next(c[1] for c in fake.calls if c[0] == "DELETE"))]["auth"] == f"Basic {KEY}"


async def test_the_players_own_clip_and_its_words_win(v):
    mine = wav(24000, 1, 2, seconds=5)
    v.state["clips"] = Clips(clip=mine, words="hello there traveler")
    await v.eng.synthesize(LINE, SAMPLE, voice="femalenord")
    s = v.fake.seen[("POST", "/voices/v1/voices:clone")]["body"]["voiceSamples"][0]
    assert base64.b64decode(s["audioData"]) == mine and s["transcription"] == "hello there traveler"


async def test_no_sample_speaks_with_inworlds_own_voice_and_nothing_is_cloned(v):
    await v.eng.synthesize(LINE, None, voice=None)
    assert v.fake.clone_n == 0 and v.fake.seen[("POST", "/tts/v1/voice")]["body"]["voiceId"] == "Ashley"


async def test_a_sample_that_is_too_short_is_said_plainly(v):
    with pytest.raises(VoiceEngineError) as e:
        await v.eng.synthesize(LINE, wav(24000, 1, 2, seconds=1), voice="x")
    assert e.value.message == vic.SAMPLE_TOO_SHORT and v.fake.calls == []


async def test_a_sample_over_thirty_seconds_is_cut_to_thirty(v):
    await v.eng.synthesize(LINE, wav(24000, 1, 2, seconds=40), voice="long")
    sent = base64.b64decode(v.fake.seen[("POST", "/voices/v1/voices:clone")]["body"]["voiceSamples"][0]["audioData"])
    assert abs(vic.sample_seconds(sent) - 30) < 0.01


async def test_a_read_only_key_gets_one_plain_line_for_the_clone(v):
    v.fake.mode = "403"
    with pytest.raises(VoiceEngineError) as e:
        await v.eng.synthesize(LINE, SAMPLE, voice="femalenord")
    assert e.value.message == vic.READ_ONLY and v.eng.status()["detail"] == vic.READ_ONLY
    assert "insufficient access" not in " ".join(v.logs)


@pytest.mark.parametrize("mode,sentence", [("401", vic.KEY_REFUSED), ("402", vic.NO_CREDITS), ("429", vic.BUSY), ("empty", vic.NOTHING_BACK)])
async def test_a_line_that_fails_is_one_plain_sentence_and_no_raw_text_or_key_is_logged(v, mode, sentence):
    v.state["clips"] = Clips()
    await v.eng.synthesize(LINE, None)                       # (works, to have a good line to compare)
    v.fake.mode = mode
    with pytest.raises(VoiceEngineError) as e:
        await v.eng.synthesize(LINE, None)
    assert e.value.message == sentence
    log = " ".join(v.logs)
    assert "secret scene" not in log and KEY not in log and LINE not in log


async def test_a_clone_removed_in_the_portal_is_made_again_once(v):
    await v.eng.synthesize(LINE, SAMPLE, voice="femalenord")
    v.fake.mode = "unknown_voice"
    with pytest.raises(VoiceEngineError) as e:
        await v.eng.synthesize(LINE, SAMPLE, voice="femalenord")
    assert e.value.message == vic.VOICE_MISSING and v.fake.clone_n == 2, "it tried the clone again, then said so"


async def test_two_lines_of_a_new_voice_at_once_make_one_clone(v):
    await asyncio.gather(*[v.eng.synthesize(LINE, SAMPLE, voice="femalenord") for _ in range(3)])
    assert v.fake.clone_n == 1


async def test_a_long_line_is_split_at_sentence_ends_under_the_limit_and_joined(v):
    sentence = "The wind carries the smell of smoke over the hills tonight. "
    text = sentence * 60                                        # about 3,500 characters
    res = await v.eng.synthesize(text.strip(), None)
    sent = [c for c in v.fake.calls if c == ("POST", "/tts/v1/voice")]
    assert len(sent) >= 2
    assert res.audio_ms and abs(res.audio_ms - 500 * len(sent)) < 20, "the parts are one clip"


def test_the_splitter_never_goes_over_the_limit_and_keeps_every_word():
    text = ("Hello there. " * 500) + ("x" * 3000) + (" \U0001F600" * 800)
    parts = vic.split_text(text)
    assert all(vic.utf16_units(p) <= vic.CHUNK_UNITS < vic.LIMIT_UNITS for p in parts)
    assert "".join(parts).replace(" ", "") == text.replace(" ", "").replace("\n", "")
    assert vic.split_text("   ") == [] and vic.split_text("Short.") == ["Short."]


async def test_the_slots_follow_the_setting_and_a_bad_one_falls_back(v):
    v.state["slots"] = 7
    assert v.eng.line_slots() == 7
    v.state["slots"] = "x"
    assert v.eng.line_slots() == vic.DEFAULT_SLOTS


async def test_a_key_change_forgets_the_clones(v):
    await v.eng.synthesize(LINE, SAMPLE, voice="femalenord")
    v.eng.forget()
    await v.eng.synthesize(LINE, SAMPLE, voice="femalenord")
    assert v.fake.clone_n == 2


async def test_tags_are_taken_out_for_this_voice():
    import voice_service
    assert voice_service.voice_uses_tags("inworld") is False


# ---- a whole line through the voice service ------------------------------------------------------------------------------------------------------
async def test_a_line_from_skyrimnet_is_made_by_inworld_through_the_normal_door(tab, fake):
    tab.key["v"] = KEY
    await tab.client.post("/config/voice/inworld", json={"on": True})
    body = {"model": "multiproxy", "input": LINE, "voice": "femalenord", "voice_ref": base64.b64encode(wav(24000, 1, 2, seconds=6)).decode()}
    r = await tab.client.post("/v1/audio/speech", json=body)
    assert r.status_code == 200 and r.content[:4] == b"RIFF", r.text[:200]
    assert fake.clone_n == 1 and fake.seen[("POST", "/tts/v1/voice")]["body"]["text"] == LINE
    r = await tab.client.post("/v1/audio/speech", json={"model": "higgs-v2", "input": "Again.", "voice": "femalenord"})
    assert r.status_code == 200 and fake.clone_n == 1, "the same voice is not cloned again; any model name is answered"


async def test_a_trouble_reaches_skyrimnet_as_the_plain_sentence(tab, fake):
    tab.key["v"] = KEY
    await tab.client.post("/config/voice/inworld", json={"on": True})
    fake.mode = "402"
    r = await tab.client.post("/v1/audio/speech", json={"model": "multiproxy", "input": LINE, "voice": "x", "voice_ref": base64.b64encode(wav(24000, 1, 2, seconds=6)).decode()})
    assert r.status_code == 503 and vic.NO_CREDITS in r.text


async def test_the_voice_tabs_test_button_works_with_inworld(tab, fake):
    tab.key["v"] = KEY
    await tab.client.post("/config/voice/inworld", json={"on": True})
    r = await tab.client.post("/config/voice/test", json={})
    assert r.status_code == 200 and (r.json().get("needsClip") is True), "no clip yet: it says so, nothing is asked of Inworld"
    assert fake.calls == []
    tab.handles.engine.clips._keep_first("femalenord", wav(24000, 1, 2, seconds=6))
    r = await tab.client.post("/config/voice/test", json={})
    assert r.status_code == 200 and r.content[:4] == b"RIFF" and fake.clone_n == 1


async def test_the_one_time_yes_is_remembered_and_an_inworld_voice_already_on_counts_as_yes(tab):
    tab.key["v"] = KEY
    st = (await tab.client.get("/config/voice/overview")).json()
    assert st["inworld"]["confirmed"] is False
    r = await tab.client.post("/config/voice/inworld", json={"on": True, "confirm": True})
    assert r.json()["on"] is True and r.json()["confirmed"] is True and tab.cfg["voice_inworld_confirmed"] is True
    await tab.client.post("/config/voice/inworld", json={"on": False})
    assert (await tab.client.get("/config/voice/overview")).json()["inworld"]["confirmed"] is True, "remembered after turning it off"
    tab.cfg.pop("voice_inworld_confirmed")
    tab.cfg["voice_cloud"] = "inworld"
    assert (await tab.client.get("/config/voice/overview")).json()["inworld"]["confirmed"] is True, "already in use before this build: no question"
