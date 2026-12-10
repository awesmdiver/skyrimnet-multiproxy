"""Automatic voices through Cloud voice (cloud_voice.py's design_wav / AutoDesigner, automatic_voices.py's cloud handling), kind to the free plan.
Everything runs against the stand-ins on 127.0.0.1 (tests/fake_breeze_cloud.py, tests/fake_skyrimnet_dashboard.py): never the real service, never a real key, never a real SkyrimNet."""
import io
import wave

import pytest
import pytest_asyncio

import breeze_cloud as bc
import cloud_voice
from tests.fake_breeze_cloud import FakeBreeze, MP3, PCM
from tests.test_automatic_voices import World

KEY = "brz_stand-in-key-0123456789"


class CloudGate:
    """A stand-in gate: the card's busy answer, and the line queue's own."""

    def __init__(self):
        self.card, self.line, self.started_n = None, None, 0

    def wait_reason(self):
        return self.card or self.line

    def line_wait_reason(self):
        return self.line

    def started(self):
        self.started_n += 1


@pytest_asyncio.fixture
async def fake():
    f = await FakeBreeze(KEY).start()
    yield f
    await f.stop()


@pytest.fixture
def cloud(fake, monkeypatch, tmp_path):
    bc.set_key(None)
    sleeps = []

    async def no_wait(s):
        sleeps.append(s)
    monkeypatch.setattr(bc, "_sleep", no_wait)
    monkeypatch.setattr(bc, "BASE", fake.base)
    w = World(tmp_path)
    w.gate = CloudGate()
    w.av.gate = w.gate
    w.av.designer_fn = lambda where: cloud_voice.auto_designer() if where == "cloud" else w.designer
    w.av.store.set(where="cloud")
    w.now = [1000.0]
    w.av.clock = lambda: w.now[0]
    w.sleeps = sleeps
    w.add("00AB01", "Hulda", 100)
    yield w
    bc.set_key(None)


async def ready_key():
    bc.set_key(KEY)
    await bc.check()
    assert cloud_voice.cloud_voice_ready()


def designs(fake):
    return [c for c in fake.calls if c[1] == "/v1/voice-previews/design"]


@pytest.mark.asyncio
async def test_a_cloud_design_becomes_a_wav_and_nothing_is_saved_to_the_account(cloud, fake):
    await ready_key()
    fake.calls.clear()
    assert await cloud.av.step() == "designed"
    (method, path, query, headers, body), = designs(fake)
    assert query == {"output_format": "pcm_24000"} and not any("save" in c[1] for c in fake.calls) and set(c[1] for c in fake.calls) == {"/v1/voice-previews/design"}
    assert set(body) == {"voice_description", "text", "guidance_scale", "preview_count"}            # the description and the sample sentence are all that is sent
    assert body["text"] == cloud_voice.AUTO_SENTENCE and len(body["text"]) <= 40 and "Hulda" not in body["voice_description"] and "00AB01" not in str(body)
    rec = next(iter(cloud.fake.recordings.values()))
    assert rec["wav"][:4] == b"RIFF" and rec["transcript"] == cloud_voice.AUTO_SENTENCE
    with wave.open(io.BytesIO(rec["wav"])) as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()) == (1, 2, 24000, len(PCM) // 2)
    assert cloud.av.view()["trouble"] is None


def test_the_sound_becomes_a_wav_without_a_decoder_and_an_mp3_is_refused():
    out = cloud_voice.to_wav(PCM)
    assert out[:4] == b"RIFF" and cloud_voice.to_wav(out) == out
    with pytest.raises(cloud_voice.CloudTrouble):
        cloud_voice.to_wav(MP3 + bytes(5000))


@pytest.mark.asyncio
async def test_out_of_credits_waits_quietly_and_carries_on_when_the_balance_is_back(cloud, fake):
    await ready_key()
    fake.design_queue = [(402, {"code": "BILLING_INSUFFICIENT_CREDITS"}, {})]
    fake.calls.clear()
    assert await cloud.av.step() == "failed" and cloud.av.view()["trouble"] == "credits"
    n = len(fake.calls)
    cloud.now[0] += 600
    assert await cloud.av.step() is None and len(fake.calls) == n          # (not asked again before 30 minutes)
    fake.balance_value = 0.5
    cloud.now[0] += 1300
    assert await cloud.av.step() is None and fake.paths()[-1] == "/v1/balance" and cloud.av.view()["trouble"] == "credits"
    fake.balance_value = 400
    cloud.now[0] += 1900
    assert await cloud.av.step() == "designed" and cloud.av.view()["trouble"] is None
    assert [p for p in fake.paths() if p == "/v1/balance"].__len__() == 2


@pytest.mark.asyncio
async def test_unreachable_backs_off_and_then_carries_on(cloud, fake):
    await ready_key()
    fake.mode = "server-error"
    assert await cloud.av.step() == "failed" and cloud.av.view()["trouble"] == "net"
    n = len(fake.calls)
    cloud.now[0] += 10
    assert await cloud.av.step() is None and len(fake.calls) == n
    cloud.now[0] += 30
    assert await cloud.av.step() == "failed" and len(fake.calls) > n          # (tried again, still down: a longer wait)
    assert cloud.av._net_until - cloud.now[0] > 30
    fake.mode = ""
    cloud.now[0] += 100
    assert await cloud.av.step() == "designed" and cloud.av.view()["trouble"] is None


@pytest.mark.asyncio
async def test_a_bad_key_stops_and_cloud_voice_goes_back_to_disabled(cloud, fake):
    await ready_key()
    fake.key = "brz_a-different-key-9876543210"
    assert await cloud.av.step() == "failed" and cloud.av.view()["trouble"] == "key"
    assert not bc.breeze_cloud_ready() and not cloud_voice.cloud_voice_ready()
    n = len(fake.calls)
    cloud.now[0] += 5000
    assert await cloud.av.step() is None and len(fake.calls) == n          # nothing more is sent
    cloud.av.set_where("pc")
    assert cloud.av.view()["trouble"] is None


@pytest.mark.asyncio
async def test_a_busy_plan_is_waited_for_with_retry_after(cloud, fake):
    await ready_key()
    fake.design_queue = [(429, {"code": "GENERATION_CONCURRENCY_EXCEEDED"}, {"Retry-After": "2"})]
    assert await cloud.av.step() == "designed"
    assert len(cloud.sleeps) == 1 and 2.0 <= cloud.sleeps[0] <= 2.5 and len(designs(fake)) == 2


@pytest.mark.asyncio
async def test_one_at_a_time_and_speech_first_but_not_the_graphics_card(cloud, fake):
    await ready_key()
    cloud.add("00AB02", "Second", 200)
    cloud.gate.card = "busy"                       # the card is busy: it does not matter, Cloud voice does not use it
    cloud.busy = True                              # a real line is being made: it waits
    assert await cloud.av.step() is None and not designs(fake)
    cloud.busy = False
    cloud.gate.line = "after a line"               # a line just finished: it waits
    assert await cloud.av.step() is None and not designs(fake)
    cloud.gate.line = None
    assert await cloud.av.step() == "designed" and len(designs(fake)) == 1          # (one design per step: serial)
    assert cloud.gate.started_n == 1


@pytest.mark.asyncio
async def test_this_pc_still_waits_for_the_card(cloud, fake):
    cloud.av.store.set(where="pc")
    cloud.gate.card = "busy"
    assert await cloud.av.step() is None and not cloud.designer.calls


def test_the_real_gate_has_a_line_queue_only_wait():
    from background_gate import BackgroundGate
    t = [100.0]
    g = BackgroundGate(lambda: {"busy": 99, "free_mb": 100}, lambda: 99.0, clock=lambda: t[0])
    assert g.line_wait_reason() == "after a line" and g.wait_reason() == "after a line"
    t[0] = 200.0
    assert g.line_wait_reason() is None and g.wait_reason() == "busy"


# ---- security review: what an answer that is not good sound does ----------------------------------------------------------------------------------------------
def _wav(rate=24000, frames=24000, width=2, channels=1):
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(width)
        w.setframerate(rate)
        w.writeframes(bytes(frames * width * channels))
    return out.getvalue()


@pytest.mark.parametrize("bad", [b"", b"x", b'{"error": "nope"}' + bytes(48000), b"<html>" + bytes(48000), b"ID3\x03" + bytes(48000), b"\xff\xfb\x90" + bytes(48000),
                                 b"OggS" + bytes(48000), bytes(100), bytes(48000 * 2 * 61), b"RIFF" + bytes(40), _wav(width=1), _wav(rate=96000), _wav(frames=10), _wav(frames=24000 * 120)], ids=lambda b: f"bad{len(b)}-{bytes(b[:4])!r}"[:40])
def test_what_is_not_good_sound_is_never_made_into_a_voice(bad):
    with pytest.raises(cloud_voice.CloudTrouble):
        cloud_voice.to_wav(bad)


def test_a_wav_with_a_lying_header_is_refused_and_odd_sizes_are_trimmed():
    good = _wav()
    with pytest.raises(cloud_voice.CloudTrouble):
        cloud_voice.to_wav(good[:-5000])
    assert cloud_voice.to_wav(good) == good
    out = cloud_voice.to_wav(bytes(range(1, 200)) * 301)          # an odd number of bytes: the last half sample is dropped
    with wave.open(io.BytesIO(out)) as w:
        assert w.getsampwidth() == 2 and w.getnframes() == (len(bytes(range(1, 200)) * 301)) // 2


def test_one_swap_per_npc_at_a_time(tmp_path):
    import asyncio
    import npc_voice_swap as nvs
    import skyrimnet_dashboard as sd
    from tests.fake_skyrimnet_dashboard import FakeSkyrimNet
    fake = FakeSkyrimNet()
    fake.add_npc("00AB01", "Hulda", distance=100)
    dash = sd.Dashboard("http://127.0.0.1:8080", fake)
    npc = dash.nearby()[0]
    nvs._SWAPPING.add(npc.uuid)
    try:
        sw = nvs.NpcVoiceSwapper(dash, tmp_path, None, lambda *a: "v1")
        res = asyncio.run(sw.swap(npc, clip=(_wav(), "x", "y")))
        assert (res.ok, res.state) == (False, "deferred") and not fake.overrides
    finally:
        nvs._SWAPPING.discard(npc.uuid)


def test_two_threads_writing_the_journal_lose_nothing(tmp_path):
    import threading
    import npc_voice_swap as nvs
    j1, j2 = nvs.Journal(tmp_path), nvs.Journal(tmp_path)

    def work(j, tag):
        for i in range(40):
            j.update(f"{tag}{i}", state="done")
    ts = [threading.Thread(target=work, args=(j, t)) for j, t in ((j1, "a"), (j2, "b"))]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len(nvs.Journal(tmp_path).load()["ops"]) == 80
