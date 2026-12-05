"""After a restart, the voice gets the last-used voices ready again (2026-12-03). The voices whose real lines were made are kept on disk, newest first; after the voice starts and
its warm-up passes, each is prepared again with one thrown-away word, newest first, in the background. A real line always goes first; a voice whose clip is gone is dropped;
shutting the voice down stops it; a failure while preparing is logged and skipped, never a reason to free or restart the voice. A stand-in engine (tests/fake_audiocpp_server.py).
"""
import asyncio
import json
import time

import pytest

import voice_engine as ve
from tests.test_voice_engine import installed_engine

VOICES = ["femalenord", "malenord", "femaleelfhaughty", "maleeventoned", "femalecommoner"]


@pytest.fixture
def slots(monkeypatch, tmp_path):
    monkeypatch.setattr(ve, "prepared_voice_slots", lambda vm, take=None: 128)          # (the stand-in runs as Higgs; Breeze keeps 128 voices prepared)
    monkeypatch.setattr(ve, "REWARM_PAUSE_SECONDS", 0.05)
    monkeypatch.setenv("FAKE_LOG", str(tmp_path / "requests.jsonl"))


def requests(tmp_path) -> list:
    p = tmp_path / "requests.jsonl"
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()] if p.is_file() else []


def log_text(engine) -> str:
    return engine.log_file.read_text(encoding="utf-8")


async def speak_each(engine, voices):
    for v in voices:
        engine.clips.add(v, ve.make_silence_wav(1.0 + VOICES.index(v) / 10))
        await engine.synthesize("A real line.", None, voice=v)


async def finished(engine, seconds=20.0):
    t = time.time()
    while engine._rewarm_task is not None and not engine._rewarm_task.done() and time.time() - t < seconds:
        await asyncio.sleep(0.05)
    assert engine._rewarm_task is None or engine._rewarm_task.done()


def preps(tmp_path) -> list:
    return [r for r in requests(tmp_path) if r["input"] == ve.REWARM_WORD and r["busy_timeout_ms"] == 1]


@pytest.mark.asyncio
async def test_the_list_survives_a_restart_and_the_voices_are_made_ready_newest_first(tmp_path, slots):
    engine, src, store = await installed_engine(tmp_path)
    try:
        await speak_each(engine, VOICES[:4])
        await engine.synthesize("Again.", None, voice=VOICES[1])
        want = [VOICES[1], VOICES[3], VOICES[2], VOICES[0]]
        assert ve.RecentVoices(lambda: engine.folder / ve.RECENT_VOICES_FILE).load(engine.model_key) == want        # (read back from the file, as a new start reads it)
        raw = json.loads((engine.folder / ve.RECENT_VOICES_FILE).read_text(encoding="utf-8"))
        assert "A real line" not in json.dumps(raw)                                                             # the voice names only, never a line's words
        before = len(requests(tmp_path))
        await engine.restart()
        await finished(engine)
        got = preps(tmp_path)
        assert len(got) == 4 and all(r["ref_bytes"] for r in got)
        assert requests(tmp_path)[before]["busy_timeout_ms"] != 1                                                # the warm-up first, then the voices
        assert [r["ref_bytes"] for r in got] == [len(engine.clips.current_clip(v)) for v in want]                # newest first, each with its own clip
        text = log_text(engine)
        assert "Getting 4 recent voices ready again" in text and "Got 4 of 4 recent voices ready again in" in text
        assert text.index("Ready after") < text.index("Getting 4 recent voices ready again")
        assert engine._freeing is None
    finally:
        await engine.close()


@pytest.mark.asyncio
async def test_a_real_line_arriving_midway_goes_first_and_is_never_refused(tmp_path, slots, monkeypatch):
    engine, src, store = await installed_engine(tmp_path)
    try:
        await speak_each(engine, VOICES)
        monkeypatch.setenv("FAKE_DELAY", "0.3")
        await engine.restart()
        t = time.time()
        while not preps(tmp_path) and time.time() - t < 10:                  # (the first voice is being made ready)
            await asyncio.sleep(0.02)
        assert engine._rewarm_task is not None and not engine._rewarm_task.done()
        t0 = time.time()
        res = await engine.synthesize("A real line in the middle.", None, voice=VOICES[0], busy_timeout_ms=5000)
        assert res.wav[:4] == b"RIFF" and time.time() - t0 < 1.5                # it went first: at most the one short word already in the engine was ahead of it
        await finished(engine)
        text = log_text(engine)
        assert "Got 5 of 5 recent voices ready again" in text
        assert "refused as busy" not in text and "Freeing the voice" not in text
        order = [r["input"] for r in requests(tmp_path)]
        real = order.index("A real line in the middle.")
        assert ve.REWARM_WORD in order[real + 1:]                               # the rest came after it
    finally:
        await engine.close()


@pytest.mark.asyncio
async def test_a_voice_whose_clip_is_gone_is_dropped(tmp_path, slots):
    engine, src, store = await installed_engine(tmp_path)
    try:
        await speak_each(engine, VOICES[:3])
        assert engine.clips.remove(VOICES[1])
        await engine.restart()
        await finished(engine)
        assert len(preps(tmp_path)) == 2
        assert VOICES[1] not in engine.recent.load(engine.model_key)
        text = log_text(engine)
        assert f"Voice {VOICES[1]} was left out: its clip isn't here any more" in text
        assert "Got 2 of 3 recent voices ready again" in text and "1 dropped (clip gone)" in text
    finally:
        await engine.close()


@pytest.mark.asyncio
async def test_shutting_the_voice_down_stops_it(tmp_path, slots, monkeypatch):
    engine, src, store = await installed_engine(tmp_path)
    try:
        await speak_each(engine, VOICES)
        monkeypatch.setenv("FAKE_DELAY", "0.4")
        await engine.restart()
        t = time.time()
        while not preps(tmp_path) and time.time() - t < 10:
            await asyncio.sleep(0.02)
        task = engine._rewarm_task
        await engine.stop()
        await asyncio.sleep(0.2)
        assert task.done()
        n = len(preps(tmp_path))
        await asyncio.sleep(1.0)
        assert len(preps(tmp_path)) == n < 5
        assert "Stopped getting recent voices ready" in log_text(engine)
    finally:
        await engine.close()


@pytest.mark.asyncio
async def test_a_failure_while_preparing_is_logged_and_skipped_never_a_restart(tmp_path, slots, monkeypatch):
    engine, src, store = await installed_engine(tmp_path)
    try:
        await speak_each(engine, VOICES[:2])
        monkeypatch.setattr(ve, "REWARM_SECONDS", 0.2)
        monkeypatch.setenv("FAKE_DELAY", "0.6")                               # every word takes longer than it may: each one times out
        await engine.restart()
        pid = engine.proc.pid
        await finished(engine)
        text = log_text(engine)
        assert text.count("Couldn't get voice") == 2 and "Got 0 of 2 recent voices ready again" in text
        assert engine._freeing is None and engine.proc.pid == pid and engine.status()["ready"]
        assert "Freeing the voice" not in text
    finally:
        await engine.close()
