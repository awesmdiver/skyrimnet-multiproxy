"""A stuck voice frees itself and leaves a clear log (2026-12-03). On the director's second PC a line hung for 60 s, the engine kept working on it after the time-out, and
every line after it was refused as "busy" for minutes, with nothing in the device's log to say why. Here:

  * a line that hangs (the stand-in engine's HANG) times out, the voice is freed by itself: the engine still won't take a test line, so it is restarted, once, and the
    next line works; the voice log says each step, with a "still running" line while the stuck line runs;
  * an engine that dies in the middle of a line (CRASH) is written in the log with its exit code and its last output, straight away;
  * on the main device, a line that took too long on another PC asks that PC to free its voice, and multiproxy.log gets one line naming the PC, the voice and what was done;
  * SkyrimNet's voice warm-up (GET /voice/health) gets a 200, not a 405.
"""
import asyncio
from types import SimpleNamespace

import pytest

import voice_engine as ve
from tests.test_voice_engine import installed_engine


def log_text(engine) -> str:
    return engine.log_file.read_text(encoding="utf-8")


@pytest.fixture
def quick(monkeypatch):
    monkeypatch.setattr(ve, "LINE_WATCH_SECONDS", 0.4)
    monkeypatch.setattr(ve, "STUCK_PROBE_BUSY_MS", 400)
    monkeypatch.setattr(ve, "gpu_memory_text", lambda: "graphics memory 14,702 MB in use, 1,290 MB free")


@pytest.mark.asyncio
async def test_a_line_that_hangs_frees_the_voice_by_itself_and_the_next_line_works(tmp_path, quick):
    engine, src, store = await installed_engine(tmp_path)
    try:
        first_pid = engine.proc.pid
        with pytest.raises(ve.LineTimedOut):
            await engine.synthesize("HANG on this line.", None, voice="silvmalrynvoice", timeout=1.2)
        out = await asyncio.wait_for(engine.free_stuck(), 60)           # (the main device asking too: it gets the answer of the freeing already under way)
        assert out["done"] == "restarted"
        assert engine.status()["ready"] and engine.proc.pid != first_pid
        res = await engine.synthesize("Hello again.", None, voice="silvmalrynvoice")
        assert res.wav[:4] == b"RIFF"
        text = log_text(engine)
        assert "Line started: voice silvmalrynvoice, 18 characters, a new voice" in text
        assert "Line still running after" in text and "1,290 MB free" in text
        assert "Line failed after" in text and ve.TOOK_TOO_LONG.rstrip(".") in text
        assert "Freeing the voice: a line for voice silvmalrynvoice took too long" in text
        assert "so it is being restarted, once, by itself" in text and "Restarted by itself after a stuck line" in text
        assert "Line finished in" in text
        assert "HANG on this line" not in text and "Hello again" not in text          # never the words of a line
    finally:
        await engine.close()


@pytest.mark.asyncio
async def test_an_engine_that_dies_in_a_line_is_logged_with_its_exit_code_and_last_output(tmp_path, quick):
    engine, src, store = await installed_engine(tmp_path)
    try:
        with pytest.raises(ve.VoiceEngineError):
            await engine.synthesize("CRASH here.", None, voice="maleeventoned", timeout=10)
        await asyncio.sleep(0.5)
        engine._check_alive()
        text = log_text(engine)
        assert "Engine stopped (exit code 7" in text and "out of memory" in text and "Its last output:" in text
        assert "Line failed after" in text
    finally:
        await engine.close()


class _Client:
    def __init__(self):
        self.posted = []

    async def voice_speak(self, body, dest, timeout=60):
        raise ve.VoiceEngineError(504, ve.TOOK_TOO_LONG)

    async def voice_post(self, what, body=None, timeout=30):
        self.posted.append((what, body))
        return {"done": "restarted", "detail": ""}


@pytest.mark.asyncio
async def test_a_line_that_took_too_long_on_another_pc_asks_it_to_free_the_voice_and_says_so(tmp_path):
    from voice_remote import RemoteVoiceEngine
    client = _Client()
    remote = SimpleNamespace(client=client, online=True, report={"voice": {"state": "ready", "ready": True, "installed": True}})
    lines = []
    eng = RemoteVoiceEngine(SimpleNamespace(_courier=lambda pc: remote), lambda: "MSI", lambda: tmp_path, log=lines.append)
    with pytest.raises(ve.VoiceEngineError):
        await eng.synthesize("A line.", None, voice="silvmalrynvoice")
    await asyncio.wait_for(eng._freeing, 5)
    assert client.posted == [("free", {"voice": "silvmalrynvoice"})]
    assert lines == ["A voice line timed out on MSI (voice silvmalrynvoice): the voice still wouldn't take a line, so it was restarted there and is ready again."]


def test_skyrimnets_voice_warm_up_gets_a_200():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    import voice_service
    app = FastAPI()

    @app.post("/{path:path}")                         # (MultiProxy's own catch-all: it is what answered 405 before)
    async def catch_all(path: str):
        return {}
    service = SimpleNamespace(engine=SimpleNamespace(status=lambda: {"state": "ready", "ready": True}), log=lambda m: None, status=lambda: {})
    voice_service.mount(app, service)
    app.router.routes.append(app.router.routes.pop(next(i for i, r in enumerate(app.router.routes) if getattr(r, "path", "") == "/{path:path}")))
    r = TestClient(app).get("/voice/health")
    assert r.status_code == 200 and r.json() == {"status": "ok", "voice": "ready", "ready": True}
