"""Streaming voice, part 3: a streamed line relayed through a Courier PC as it is made (courier.py `stream`, voice_courier.speak, courier_client.voice_speak_open,
voice_remote.RemoteVoiceEngine.open_speech, voice_inworld's door and voice_streaming's choice). A real Courier on 127.0.0.1 with a stand-in engine behind it (it streams pieces with
pauses, so the test can see that sound crosses before the line is finished); an older Courier is the report without the new fields."""
import asyncio
import base64
import json
import time
from contextlib import asynccontextmanager

import pytest

import voice_inworld as vi
import voice_remote
import voice_streaming as vsm
from voice_engine import VoiceEngineError
from tests.test_voice_courier import PC, installed_rig, move_to, rig, until  # noqa: F401

pytestmark = pytest.mark.asyncio


def tone24(seconds: float) -> bytes:
    return b"\x10\x00" * int(24000 * seconds)


def stand_in(engine, pieces=4, delay=0.3, whole=False, die_after=None):
    """Replace the Courier's engine call by one that streams like audio.cpp does (SSE events with base64 PCM) and records what it was asked and how it ended."""
    log = {"asked": [], "ended": [], "aborted": [], "produced": 0}
    engine.streaming_entry = not whole          # (the Courier asks for a stream only from an engine that was started with a streaming entry)

    @asynccontextmanager
    async def open_speech(text, ref_wav=None, *, voice=None, stream=False, **kw):
        log["asked"].append({"text": text, "voice": voice, "stream": stream, "ref": ref_wav is not None})

        class R:
            headers = {"Content-Type": "audio/wav" if whole else "text/event-stream", "X-AudioCPP-Wall-Ms": "10", "X-AudioCPP-Audio-Duration-Ms": "1000", "X-AudioCPP-RTF": "0.1"}

            async def read(self):
                import io
                import wave
                b = io.BytesIO()
                with wave.open(b, "wb") as w:
                    w.setnchannels(1), w.setsampwidth(2), w.setframerate(24000)
                    w.writeframes(tone24(0.5))
                return b.getvalue()

            class content:
                @staticmethod
                async def iter_any():
                    if whole:
                        yield await R().read()
                        return
                    for i in range(pieces):
                        if die_after is not None and i >= die_after:
                            raise RuntimeError("the engine died")
                        await asyncio.sleep(delay)
                        log["produced"] += 1
                        yield b"event: audio\ndata: " + json.dumps({"type": "audio", "audio": base64.b64encode(tone24(0.16)).decode(), "timing": {}}).encode() + b"\n\n"

                @staticmethod
                async def iter_chunked(n):
                    async for c in R.content.iter_any():
                        yield c
        try:
            yield R()
            log["ended"].append(text)
        except BaseException:
            log["aborted"].append(text)
            raise
    engine.open_speech = open_speech
    return log


def remote_engine(rig):
    return voice_remote.RemoteVoiceEngine(rig.remotes, lambda: PC, lambda: rig.tmp / "g" / "voice" / "work")


async def read_pieces(eng, **kw):
    out, t0 = [], time.time()
    async with eng.open_speech("Welcome to Whiterun.", None, voice="femaleeventoned", stream=True, timeout=30, **kw) as r:
        async for pcm, rate in vi.engine_pieces(r):
            out.append((round(time.time() - t0, 2), len(pcm), rate))
    return out


# ---- what the Courier tells the main device ----
async def test_the_courier_reports_that_it_can_pass_a_stream_on(rig):
    await installed_rig(rig)
    v = rig.remote.report["voice"]
    assert v["streamRelay"] is True and v["inworldDoor"] is False and v["streamingEntry"] is False
    eng = remote_engine(rig)
    assert eng.can_relay_stream() and not eng.inworld_door


async def test_telling_the_courier_to_stream_sets_its_flag_and_restarts_breeze_there(rig):
    await installed_rig(rig)
    eng = remote_engine(rig)
    await eng.set_streaming(True)
    assert rig.c_engine.inworld_door is True and eng.inworld_door is True, "the flag is kept on that PC and the main device sees it in the report"
    await eng.set_streaming(False)
    assert rig.c_engine.inworld_door is False and not eng.inworld_door


# ---- the stream crosses as it is made ----
async def test_sound_crosses_before_the_line_is_finished(rig):
    await installed_rig(rig)
    log = stand_in(rig.c_engine, pieces=4, delay=0.3)
    got = await read_pieces(remote_engine(rig))
    assert len(got) == 4 and all(rate == 24000 for _, _, rate in got)
    assert got[0][0] < 0.9 and got[-1][0] > 1.0, "the first piece arrived long before the last: it is not held until the line is done"
    assert log["asked"] == [{"text": "Welcome to Whiterun.", "voice": "femaleeventoned", "stream": True, "ref": False}] and log["ended"], "the Courier's engine was asked to stream and finished"


async def test_an_engine_without_a_streaming_entry_still_gets_the_line_through_as_one_piece(rig):
    await installed_rig(rig)
    stand_in(rig.c_engine, whole=True)
    got = await read_pieces(remote_engine(rig))
    assert len(got) == 1 and got[0][1] > 1000, "the whole WAV is handed on as one piece: it arrives all at once, but it arrives"


async def test_giving_up_a_line_reaches_the_courier_and_stops_the_work_there(rig):
    await installed_rig(rig)
    log = stand_in(rig.c_engine, pieces=20, delay=0.2)
    eng = remote_engine(rig)
    async with eng.open_speech("A very long line.", None, voice="x", stream=True, timeout=30) as r:
        async for pcm, rate in vi.engine_pieces(r):
            break                                        # the player left the conversation: the reader stops
    await asyncio.sleep(1.5)
    assert log["produced"] < 12 and (log["aborted"] or log["ended"]), "the Courier stopped making the line when the main device gave it up (it did not run on for twenty pieces)"


async def test_the_courier_going_away_in_the_middle_is_a_plain_error_naming_the_pc(rig):
    await installed_rig(rig)
    stand_in(rig.c_engine, pieces=20, delay=0.1, die_after=2)          # the line is cut off on that PC after two pieces (the engine or the PC went away)
    eng = remote_engine(rig)
    with pytest.raises(VoiceEngineError) as e:
        async with eng.open_speech("A long line.", None, voice="x", stream=True, timeout=30) as r:
            async for pcm, rate in vi.engine_pieces(r):
                pass
    assert PC in e.value.message and "stopped answering" in e.value.message


async def test_a_refusal_comes_back_as_the_plain_voice_error(rig):
    await installed_rig(rig)
    eng = remote_engine(rig)
    await rig.c_engine.stop()
    assert await until(lambda: not (rig.remote.report.get("voice") or {}).get("ready"), 10)
    with pytest.raises(VoiceEngineError) as e:
        await read_pieces(eng)
    assert "isn't running" in e.value.message and PC in e.value.message


# ---- an older Courier ----
def make_old(rig):
    v = rig.remote.report["voice"]
    for k in ("streamRelay", "inworldDoor", "streamingEntry"):
        v.pop(k, None)


async def test_an_older_courier_is_said_so_and_never_sent_the_new_request(rig):
    await installed_rig(rig)
    make_old(rig)
    eng = remote_engine(rig)
    assert not eng.can_relay_stream()
    with pytest.raises(VoiceEngineError) as e:
        await read_pieces(eng)
    assert "older MultiProxy Courier" in e.value.message and "Update it" in e.value.message
    with pytest.raises(VoiceEngineError) as e:
        await eng.set_streaming(True)
    assert e.value.status == 409 and "before it can stream" in e.value.message and "Courier needs update" in e.value.message
    assert rig.c_engine.inworld_door is False, "nothing was sent to the older Courier"


# ---- the choice on the Voice tab ----
class Svc:
    def __init__(self, engine):
        self.engine, self.words_failed = engine, {}


class Routed:
    def __init__(self, remote, location):
        self.remote, self.location = remote, location


class LocalStub:
    def __init__(self):
        self.inworld_door, self.model_key, self.state, self.streaming_entry = False, "breeze", "stopped", False
        self.second = type("S", (), {"active": staticmethod(lambda: False)})()

    def installed(self):
        return False

    def set_inworld_door(self, on):
        self.inworld_door = bool(on)
        return False


async def test_the_choice_works_with_breeze_on_a_courier_and_says_why_when_it_cannot(rig):
    await installed_rig(rig)
    rig.remote.report["voice"]["model"] = "breeze"
    eng = remote_engine(rig)
    local = LocalStub()
    ch = vsm.StreamingChoice(local, Svc(Routed(eng, PC)), lambda: PC)
    c = ch.card()
    assert (c["available"], c["why"], c["visible"], c["choice"]) == (True, "", True, "standard")
    c = await ch.choose(True)
    assert local.inworld_door is True
    await ch.task
    assert rig.c_engine.inworld_door is True, "that PC was told to run Breeze as a streaming voice"
    rig.remote.report["voice"]["model"] = "breeze"          # (this stand-in Courier runs the test voice; the card reads the model it reports)
    c = ch.card()
    assert c["choice"] == "streaming" and c["state"] in ("ready", "switching", "stopped")
    make_old(rig)
    assert ch.card()["why"] == "old" and not ch.card()["available"]
    rig.remote.report["voice"]["model"] = "higgs"
    assert ch.card()["why"] == "voice"
    rig.remote.online = False
    rig.remote.report["voice"]["model"] = "breeze"
    assert vsm.StreamingChoice(local, Svc(Routed(eng, PC)), lambda: PC).card()["why"] in ("offline", "old", "")


# ---- the door ----
class DoorEngine:
    """The routed engine as the door sees it: Breeze on another PC."""

    def __init__(self, remote):
        self.remote, self.location = remote, PC
        self.local = LocalStub()
        self.local.inworld_door = True

    def status(self):
        return self.remote.status()


async def test_the_door_answers_for_a_courier_and_refuses_with_the_right_words_otherwise(rig):
    await installed_rig(rig)
    rig.remote.report["voice"]["model"] = "breeze"
    eng = remote_engine(rig)
    de = DoorEngine(eng)
    svc = type("S", (), {"engine": de, "log": lambda self, m: None})()
    door = vi.InworldDoor(svc)
    assert door.runner is eng
    de.local.inworld_door = False
    assert door.refusal() == (503, vi.DOOR_OFF)
    de.local.inworld_door = True
    make_old(rig)
    assert door.refusal() == (503, vi.OLD_COURIER)
    rig.remote.report["voice"].update(streamRelay=True, inworldDoor=False, streamingEntry=False)
    told = []

    async def fake_set(on):
        told.append(on)
    eng.set_streaming = fake_set
    assert door.refusal() == (503, vi.RESTARTING), "a Courier that was not told yet is told now, and SkyrimNet is asked to try again"
    await asyncio.sleep(0.05)
    assert told == [True]
    told.clear()
    door._last_restart, door.restarting = 0.0, False
    rig.remote.report["voice"].update(inworldDoor=True, streamingEntry=False)
    assert door.refusal() == (503, vi.RESTARTING), "the flag is set but Breeze there has not restarted as a streaming voice yet: a streamed line would be refused by the engine, so it is told again"
    await asyncio.sleep(0.05)
    assert told == [True]
    rig.remote.report["voice"]["streamingEntry"] = True
    assert door.refusal() is None
    rig.remote.report["voice"]["model"] = "higgs"
    assert door.refusal() == (503, vi.NOT_BREEZE)
