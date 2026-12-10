"""A voice being designed gives way to a line (voice_engine.design_clip). Automatic voices' side (talk and fights) is in test_automatic_voices.py."""
import asyncio
import base64
import io
import json
import wave

import pytest

import voice_engine as ve


class Eng(ve.VoiceEngine):
    """Only what design_clip needs, with `_speak` stood in for: each request waits until the test lets it finish."""
    vmodel = type("M", (), {"directions": True, "engine_id": "breeze"})()

    def __init__(self, streaming):
        self.proc = type("P", (), {"poll": lambda self: None})()
        self.state, self.streaming_entry = "ready", streaming
        self._design_reqs, self._prep_req, self._real_lines, self._freeing = set(), None, 0, None
        self.waiting_fn = lambda: 0
        self.bodies, self.let_go, self.release = [], 0, asyncio.Event()

    async def _speak(self, text, ref_wav, **kw):
        self.bodies.append(kw["body_override"])
        try:
            await self.release.wait()
        except asyncio.CancelledError:
            self.let_go += 1
            raise
        return ve.SpeechResult(wav=b"clip %d" % len(self.bodies), wall_ms=1, audio_ms=1, rtf=1)


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(ve, "DESIGN_WAIT_STEP", 0.01)


async def pause():
    await asyncio.sleep(0.05)


def test_a_line_ends_a_streamed_design_which_is_made_again_after_it():
    async def go():
        eng = Eng(True)
        design = asyncio.ensure_future(eng.design_clip("a gruff voice", "Hello.", 7))
        await pause()
        real = eng._real_line_in(20000)
        await pause()
        assert eng.let_go == 1 and len(eng.bodies) == 1 and not design.done()          # nothing new while the line is there
        eng._real_line_out(real)
        await pause()
        eng.release.set()
        assert await design == b"clip 2"
        assert eng.bodies[0] == eng.bodies[1] and eng.bodies[0]["stream"] is True and eng.bodies[0]["seed"] == 7
    asyncio.run(go())


def test_a_voice_being_made_ready_never_ends_a_design():
    async def go():
        eng = Eng(True)
        design = asyncio.ensure_future(eng.design_clip("a gruff voice", "Hello.", 7))
        await pause()
        eng._real_line_in(1)
        eng.release.set()
        assert await design == b"clip 1" and not eng.let_go
    asyncio.run(go())


def test_standard_voice_is_asked_as_before_and_left_to_finish():
    async def go():
        eng = Eng(False)
        design = asyncio.ensure_future(eng.design_clip("a gruff voice", "Hello.", 7))
        await pause()
        eng._real_line_in(20000)
        await pause()
        eng.release.set()
        assert await design == b"clip 1" and not eng.let_go and "stream" not in eng.bodies[0] and not eng.design_can_stop
    asyncio.run(go())


def test_stopping_the_caller_hangs_up_and_is_not_made_again():
    async def go():
        eng = Eng(True)
        design = asyncio.ensure_future(eng.design_clip("a gruff voice", "Hello.", 7))
        await pause()
        design.cancel()
        with pytest.raises(asyncio.CancelledError):
            await design
        await pause()
        assert eng.let_go == 1 and len(eng.bodies) == 1 and not eng._design_reqs
    asyncio.run(go())


def test_lines_that_keep_coming_end_it_as_busy():
    async def go():
        eng = Eng(True)
        eng._real_line_in(20000)
        with pytest.raises(ve.EngineBusy):
            await eng.design_clip("a gruff voice", "Hello.", 7, timeout=0.05)
        assert not eng.bodies
    asyncio.run(go())


def test_the_streamed_pieces_come_back_as_one_wav():
    parts = [b"\x01\x00" * 100, b"\x02\x00" * 50]
    events = b"".join(b"data: " + json.dumps({"type": "speech.audio.delta", "audio": base64.b64encode(p).decode()}).encode() + b"\n\n" for p in parts)

    class Content:
        async def iter_any(self):
            for i in range(0, len(events), 37):
                yield events[i:i + 37]

    r = type("R", (), {"headers": {"Content-Type": "text/event-stream"}, "content": Content()})()
    with wave.open(io.BytesIO(asyncio.run(ve.VoiceEngine._whole_wav(r)))) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (24000, 1, 2) and w.readframes(w.getnframes()) == b"".join(parts)
