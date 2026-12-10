"""Installing or uninstalling a voice lets go of everything this program started from the engine folder, and a failed install stays on its own step (2026-12-09).

Real case (a Courier laptop, Breeze to Fish Audio): speech to text runs the voice engine's own program, nothing stopped it, and the old engine files could not be removed.
"""
import asyncio
import json
import logging
import subprocess
import sys
from pathlib import Path

import pytest

import courier_events
import stt_local
import voice_engine as ve
from tests.test_stt_local import fake_models, launcher
from tests.test_voice_engine import wait_job
from tests.test_voice_failed_install import RED, failed_on_msi, page
from tests.test_voice_steps import needs_node, plain
from tests.voice_helpers import make_engine
from voice_downloads import FolderSource


def running(proc) -> bool:
    return proc.poll() is None


async def make_rig(tmp_path, monkeypatch):
    engine, src, store = make_engine(tmp_path)
    monkeypatch.setattr(stt_local, "MODELS", fake_models(src))
    cfg = {}
    stt = stt_local.LocalStt(lambda: dict(cfg), lambda d: (cfg.clear(), cfg.update(d)), engine, store, lambda: engine.folder, lambda m: None,
                             source_factory=lambda: FolderSource(src), launcher=launcher, port_range=(29200, 29249))
    monkeypatch.setattr(stt, "_build", lambda: engine.builds["fake"])          # (the stand-in release has one made-up build)
    engine.start_install(FolderSource(src))
    assert (await wait_job(engine)).state == "done", engine.job.error
    await stt.start_install("qwen3asr").task
    cfg[stt_local.CONFIG_KEY] = "qwen3asr"
    await stt.settle()
    assert stt.state == "ready" and stt._from_voice
    return engine, src, store, stt


@pytest.mark.asyncio
async def test_install_stops_speech_to_text_before_the_files_are_touched_and_starts_it_again(tmp_path, monkeypatch):
    engine, src, store, stt = await make_rig(tmp_path, monkeypatch)
    try:
        first, seen = stt.proc, []
        clear = engine._clear_engine_folder

        async def checked(target):
            seen.append((running(first), stt.proc, engine.proc, engine._helpers(), engine.swapping))
            await stt.start("qwen3asr")                          # nothing new starts while the files are being replaced
            seen.append(stt.proc)
            await clear(target)
        monkeypatch.setattr(engine, "_clear_engine_folder", checked)
        engine.start_install(FolderSource(src))
        assert (await wait_job(engine)).state == "done", engine.job.error
        await stt._resume_task
        assert seen == [(False, None, None, {}, 1), None]
        assert stt.state == "ready" and running(stt.proc) and list(engine._helpers()) == [stt.proc.pid]
    finally:
        await stt.stop()
        await engine.close()
    assert engine._helpers() == {}


@pytest.mark.asyncio
async def test_uninstall_stops_it_first_and_it_carries_on_with_its_own_copy(tmp_path, monkeypatch):
    engine, src, store, stt = await make_rig(tmp_path, monkeypatch)
    try:
        first = stt.proc
        await engine.uninstall()
        assert not running(first) and not engine.engine_dir.exists()
        await stt._resume_task
        assert stt.state == "ready" and not stt._from_voice and stt.own_engine_dir in stt.engine_exe().parents
    finally:
        await stt.stop()
        await engine.close()


@pytest.mark.asyncio
async def test_only_programs_it_wrote_down_are_stopped_and_one_left_from_before_is(tmp_path):
    engine, _, _ = make_engine(tmp_path)
    sleeper = [sys.executable, "-c", "import time; time.sleep(60)"]
    mine, other = subprocess.Popen(sleeper), subprocess.Popen(sleeper)
    try:
        engine.note_helper(mine.pid, Path(sys.executable).name, "words")          # (as written by an earlier run)
        async with engine.engine_files_free() as free:
            assert free and mine.wait(timeout=5) is not None and running(other)
        assert engine._helpers() == {}
    finally:
        for p in (mine, other):
            p.kill()
            p.wait()
        await engine.close()


@pytest.mark.asyncio
async def test_a_helper_that_will_not_end_means_nothing_is_removed(tmp_path, monkeypatch):
    engine, src, _ = make_engine(tmp_path)
    engine.engine_dir.mkdir(parents=True)
    (engine.engine_dir / "ggml-base.dll").write_bytes(b"x")
    engine.note_helper(4242, "audiocpp_server.exe", "stt")
    monkeypatch.setattr(ve, "process_image", lambda pid: "audiocpp_server.exe")
    monkeypatch.setattr(ve, "kill_tree_sync", lambda pid: None)
    monkeypatch.setattr(ve, "STOP_WAIT_SECONDS", 0.1)
    try:
        engine.start_install(FolderSource(src))
        job = await wait_job(engine)
        assert job.state == "error" and job.error == ve.STILL_RUNNING and job.to_json()["failedIn"] == "install"
        assert (engine.engine_dir / "ggml-base.dll").exists() and "**Stop**" not in ve.STILL_RUNNING
    finally:
        monkeypatch.undo()
        engine._write_helpers({})
        await engine.close()


@pytest.mark.asyncio
async def test_clip_words_cut_short_by_a_swap_are_not_remembered_as_failed(tmp_path, monkeypatch):
    engine, _, _ = make_engine(tmp_path)
    noted = []
    monkeypatch.setattr(type(engine), "vmodel", property(lambda self: type("V", (), {"needs_words": True, "companion": object()})()))
    monkeypatch.setattr(engine, "can_transcribe", lambda: True)
    monkeypatch.setattr(engine.clips, "words_for", lambda v: "")
    monkeypatch.setattr(engine.clips, "words_failed", lambda *a: False)
    monkeypatch.setattr(engine.clips, "note_words_failed", lambda *a: noted.append(a))

    async def swapped(wav):
        async with engine.engine_files_free():
            pass
        raise ve.VoiceEngineError(502, "stopped")
    monkeypatch.setattr(engine, "transcribe", swapped)
    assert await engine._line_words("malenord", b"clip") == "" and noted == []


@pytest.mark.asyncio
async def test_a_retried_install_fetches_nothing_it_already_has(tmp_path):
    engine, src, _ = make_engine(tmp_path)
    fetched = []

    class Counting(FolderSource):
        async def fetch(self, spec, dest, on_bytes):
            fetched.append(spec.name)
            await super().fetch(spec, dest, on_bytes)
    try:
        engine.start_install(Counting(src))
        assert (await wait_job(engine)).state == "done"
        have = len(fetched)
        engine.start_install(Counting(src))
        assert (await wait_job(engine)).state == "done" and len(fetched) == have
    finally:
        await engine.close()


def test_the_courier_log_does_not_call_the_programs_own_stop_unasked(caplog):
    state = {"state": "ready", "letGo": ""}
    log = logging.getLogger("swap-test")
    events = courier_events.CourierEvents(log, {"voice": lambda: {"label": "The voice (Breeze)", **state}})
    with caplog.at_level(logging.INFO, "swap-test"):
        events.poll()
        state.update(state="installing", letGo="to make way for a voice change")
        events.poll()
    assert caplog.messages == ["The voice (Breeze) stopped to make way for a voice change."]


@needs_node
@pytest.mark.parametrize("stage,step", [("installing", "Install"), ("preparing", "Download")])
def test_a_failed_install_stays_on_the_step_that_failed_with_one_button(stage, step):
    o = failed_on_msi()
    o["pcs"][0]["voice"] = {"installed": False, "state": "not_installed", "model": "qwen3tts"}
    o["pcs"][0]["job"] = {"state": "error", "stage": stage, "model": "qwen3tts", "error": RED, "reason": "", "done": 0, "total": 0}
    h = page(o, "vcModelPick.msi = 'qwen3tts'; vcOpenRow('msi'); vcRender()")["html"]
    t = plain(h)
    assert RED in t and h.count(">Try again</button>") == 1 and "Next: Download</button>" not in h
    done = h.count('class="vc-st done')
    assert done == (2 if step == "Install" else 1)
    again = page(o, "vcModelPick.msi = 'qwen3tts'; vcOpenRow('msi'); vcRender(); vcLookAt(0, 'msi')")["html"]
    assert "Next: Download</button>" in again                    # Setup is still there to change the voice
