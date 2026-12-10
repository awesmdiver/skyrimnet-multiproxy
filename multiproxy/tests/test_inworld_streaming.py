"""Inworld's voice streamed (voice_inworld_cloud.stream), through SkyrimNet's Inworld engine (the door of voice_inworld.py), and the Standard | Streaming switch while Inworld
is the voice. A stand-in Inworld on 127.0.0.1 answers as docs.inworld.ai says its stream does: newline-delimited JSON, a WAV header in every piece. Nothing real is called."""
import base64
import io
import json
import wave

import pytest
import pytest_asyncio
from aiohttp import web

import voice_inworld_cloud as vic
from tests.test_inworld_voice import KEY, LINE, SAMPLE, FakeInworld, tab, v          # noqa: F401  (fixtures)
from tests.test_stt_xai import _iw_run
from tests.test_voice_service import wav
from voice_engine import VoiceEngineError

PIECE = wav(24000, 1, 2, seconds=0.4)


class StreamingInworld(FakeInworld):
    def __init__(self):
        super().__init__()
        self.streamed = "ok"          # ok | cut (an error line after one piece) | refuse | missing (once) | redirect | silent

    async def stream(self, request):
        await self._note(request)
        how = self.streamed
        if how == "refuse":
            return web.Response(status=402, text=json.dumps({"error": {"code": 8, "message": "no credits"}}))
        if how == "missing":
            self.streamed = "ok"
            return web.Response(status=404, text=json.dumps({"error": {"code": 5, "message": "Voice not found"}}))
        if how == "redirect":
            return web.Response(status=302, headers={"Location": "/elsewhere"})
        r = web.StreamResponse()
        await r.prepare(request)
        line = json.dumps({"result": {"audioContent": base64.b64encode(PIECE).decode()}}).encode() + b"\n"
        for n in range({"ok": 3, "cut": 1, "silent": 0}[how]):
            await r.write(line[:50])
            await r.write(line[50:])          # (a line may arrive in parts)
        if how == "cut":
            await r.write(json.dumps({"error": {"code": 13, "message": "the road north is long and it broke"}}).encode() + b"\n")
        return r


@pytest_asyncio.fixture
async def fake():
    f = StreamingInworld()
    app = web.Application(client_max_size=64 * 1024 * 1024)
    app.router.add_post("/voices/v1/voices:clone", f.clone)
    app.router.add_get("/voices/v1/voices", f.voices)
    app.router.add_get("/voices/v1/voices:customVoiceCapacity", f.capacity)
    app.router.add_post("/tts/v1/voice", f.tts)
    app.router.add_post("/tts/v1/voice:stream", f.stream)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    f.base = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"
    yield f
    await runner.cleanup()


def asked(fake) -> int:
    return fake.calls.count(("POST", "/tts/v1/voice:stream"))


async def pieces_of(eng, **kw):
    return [p async for p in eng.stream(LINE, voice="femalenord", **kw)]


@pytest.mark.asyncio
async def test_the_pieces_arrive_with_the_same_voice_copy_and_request(v):
    v.state["clips"].clip = SAMPLE
    got = await pieces_of(v.eng)
    assert len(got) == 3 and all(rate == 24000 and len(pcm) == int(24000 * 0.4) * 2 for pcm, rate in got)
    body = v.fake.seen[("POST", "/tts/v1/voice:stream")]["body"]
    assert body["text"] == LINE and body["voiceId"].startswith("ws__multiproxy_femalenord_") and body["audioConfig"] == {"audioEncoding": "LINEAR16", "sampleRateHertz": 24000}
    assert v.fake.clone_n == 1 and asked(v.fake) == 1 and v.eng.last_line["ok"] is True


@pytest.mark.parametrize("how, says", [("refuse", vic.NO_CREDITS), ("silent", vic.NOTHING_BACK), ("redirect", "error `302`"), ("cut", "error `13`")])
@pytest.mark.asyncio
async def test_a_trouble_is_the_plain_sentence_asked_once_and_logs_nothing_of_the_line(v, how, says):
    v.fake.streamed = how
    with pytest.raises(VoiceEngineError) as e:
        await pieces_of(v.eng)
    assert says in e.value.message and asked(v.fake) == 1 and v.eng.last_line["ok"] is False
    log = " ".join(v.logs)
    assert KEY not in log and "road north is long" not in log and ("GET", "/elsewhere") not in v.fake.calls and ("POST", "/elsewhere") not in v.fake.calls


@pytest.mark.asyncio
async def test_a_copy_removed_in_the_portal_is_made_again_once(v):
    v.state["clips"].clip = SAMPLE
    v.fake.streamed = "missing"
    assert len(await pieces_of(v.eng)) == 3
    assert v.fake.clone_n == 2 and asked(v.fake) == 2


async def streaming_with_inworld(tab, on=True):
    tab.key["v"] = KEY
    await tab.client.post("/config/voice/inworld", json={"on": True, "confirm": True})
    r = await tab.client.post("/config/voice/streaming", json={"on": on})
    assert r.status_code == 200, r.text
    tab.handles.engine.clips._keep_first("femalenord", SAMPLE)
    return r.json()


def door_line(tab):
    return tab.client.post("/voice/tts/v1/voice:stream", json={"text": LINE, "voiceId": "femalenord", "audioConfig": {"sampleRateHertz": 24000}}, headers={"Authorization": "Basic multiproxy"})


def sound_seconds(r) -> float:
    total = 0.0
    for line in r.text.strip().splitlines():
        with wave.open(io.BytesIO(base64.b64decode(json.loads(line)["result"]["audioContent"])), "rb") as w:
            total += w.getnframes() / w.getframerate()
    return total


@pytest.mark.asyncio
async def test_the_switch_is_about_inworld_with_no_voice_installed_and_skyrimnets_inworld_engine_gets_its_stream(tab, fake):
    card = await streaming_with_inworld(tab)
    assert (card["visible"], card["cloud"], card["choice"], card["state"], card["available"], card["words"]) == (True, "inworld", "streaming", "ready", True, [])
    r = await door_line(tab)
    assert r.status_code == 200 and abs(sound_seconds(r) - 1.2) < 0.05, r.text[:300]
    assert asked(fake) == 1 and ("POST", "/tts/v1/voice") not in fake.calls


@pytest.mark.asyncio
async def test_a_failure_before_the_first_sound_is_an_error_and_after_it_the_line_just_ends(tab, fake):
    await streaming_with_inworld(tab)
    fake.streamed = "refuse"
    r = await door_line(tab)
    assert r.status_code == 503 and "No Inworld credits left" in r.text and asked(fake) == 1
    card = tab.handles.streaming.card()
    assert card["problem"] == vic.NO_CREDITS and card["failedAgo"] is not None
    fake.streamed = "cut"
    r = await door_line(tab)
    assert r.status_code == 200 and abs(sound_seconds(r) - 0.4) < 0.05 and asked(fake) == 2


@pytest.mark.asyncio
async def test_with_no_backup_ready_inworld_is_not_asked_twice(tab, fake):
    await streaming_with_inworld(tab)
    tab.cfg["voice_backups"] = ["this"]          # a backup in the list with no voice installed there
    fake.streamed = "silent"
    r = await door_line(tab)
    assert r.status_code == 502 and "No audio returned" in r.text and asked(fake) == 1 and ("POST", "/tts/v1/voice") not in fake.calls


@pytest.mark.asyncio
async def test_standard_chosen_keeps_skyrimnets_inworld_engine_off_and_quick_switch_never_turns_inworld_on_unasked(tab, fake):
    await streaming_with_inworld(tab, on=False)
    assert (await door_line(tab)).status_code == 503 and asked(fake) == 0
    tab.handles.set_cloud(False)
    assert "voice_cloud" not in tab.cfg
    tab.cfg.pop("voice_inworld_confirmed")
    with pytest.raises(VoiceEngineError):
        tab.handles.set_cloud(True)
    assert "voice_cloud" not in tab.cfg


def dot(card: str) -> list:
    return _iw_run("console.log(JSON.stringify(vcStrDot(Object.assign({ cloud: 'inworld', state: 'ready', words: [], error: '', problem: '', failedAgo: null, full: false, mismatch: '' }, "
                   + card + "))));")


def test_the_dot_is_only_about_inworld_and_never_says_press_start():
    assert dot("{}") == ["on", "plain", ["Ready"]]
    assert dot("{ problem: 'Key not accepted · No.', full: true }") == ["warn", "", ["Key not accepted · No."]]
    assert dot("{ failedAgo: 5 }") == ["warn", "", ["Last line failed · Last line failed 5 s ago."]]
    assert dot("{ full: true }") == ["warn", "", [vic.COPIES_FULL]]
    assert dot("{ mismatch: 'M · m' }") == ["idle", "", ["M · m"]]
