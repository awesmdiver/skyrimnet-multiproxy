"""audio.cpp v0.9.8's Windows Vulkan build crashes loading Qwen3-TTS (2026-12-09): that one voice is left out on AMD and Intel cards, through the one switch VOICES_NOT_ON."""
import asyncio
import time

import pytest

import voice_engine as ve
from local_models import GpuInfo
from tests.test_voice_engine import hw, installed_engine

AMD = GpuInfo("AMD Radeon RX 7800 XT", 16384, "amd")
QWEN, BREEZE = ve.VOICE_MODELS["qwen3tts"], ve.VOICE_MODELS["breeze"]


def test_the_switch_is_one_line_and_only_names_windows_vulkan_at_this_engine_version():
    assert ve.VOICES_NOT_ON == {("win-vulkan", "v0.9.8"): ("qwen3tts",)} and ve.ENGINE_VERSION == "v0.9.8"
    assert ve.voice_not_on("win-vulkan", "qwen3tts") and not ve.voice_not_on("win-vulkan", "breeze")
    assert not ve.voice_not_on("win-cuda13.3", "qwen3tts") and not ve.voice_not_on("win-cuda12.4", "qwen3tts") and not ve.voice_not_on("linux-cuda12.8", "qwen3tts")
    assert not ve.voice_not_on("win-vulkan", "qwen3tts", "v0.9.7"), "an engine installed before the move still runs it"


def test_qwen3_tts_is_refused_with_one_reason_on_an_amd_or_intel_card_and_nothing_else_changes():
    f = ve.assess(hw(gpu=AMD, driver=None), QWEN)
    assert f.verdict == "refuse" and f.build == "win-vulkan" and f.reasons == ["Voice not available here · `Qwen3-TTS voice` doesn't run on AMD or Intel graphics cards. Pick another voice."]
    assert ve.assess(hw(gpu=GpuInfo("Intel Arc A770", 16384, "intel"), driver=None), QWEN).verdict == "refuse"
    assert ve.assess(hw(gpu=AMD, driver=None), BREEZE).verdict in ("ok", "warn")                         # (every other voice still gets Vulkan)
    assert ve.assess(hw(), QWEN).verdict in ("ok", "warn") and ve.assess(hw(driver=560.0), QWEN).build == "win-cuda12.4"      # (NVIDIA, both CUDA builds)


@pytest.mark.asyncio
async def test_an_installed_qwen3_tts_on_the_new_vulkan_engine_is_not_started_and_says_why_once(tmp_path):
    engine, _, _ = await installed_engine(tmp_path)
    try:
        await engine.stop()
        (engine.models_dir / QWEN.file.name).write_bytes(b"x")          # (a stand-in file: the voice counts as installed)
        (engine.models_dir / QWEN.companion.name).write_bytes(b"x")
        engine.builds = {"win-vulkan": engine.builds["fake"]}          # (the stand-in program, filed as the Windows Vulkan build)
        engine._apply_model("qwen3tts")
        engine._write_state(build="win-vulkan", engine="v0.9.8")
        await engine.start()
        assert engine.state == "error" and engine.detail == ve.NOT_ON_BUILD.format(name="Qwen3-TTS voice") and engine.proc is None
    finally:
        await engine.close()


@pytest.mark.asyncio
async def test_a_qwen3_tts_installed_with_the_older_vulkan_engine_keeps_working(tmp_path):
    engine, _, _ = await installed_engine(tmp_path)
    try:
        await engine.stop()
        (engine.models_dir / QWEN.file.name).write_bytes(b"x")          # (a stand-in file: the voice counts as installed)
        (engine.models_dir / QWEN.companion.name).write_bytes(b"x")
        engine.builds = {"win-vulkan": engine.builds["fake"]}          # (the stand-in program, filed as the Windows Vulkan build)
        engine._apply_model("qwen3tts")
        engine._write_state(build="win-vulkan", engine="v0.9.7")
        await engine.start()
        assert engine.detail != ve.NOT_ON_BUILD.format(name="Qwen3-TTS voice")
    finally:
        await engine.close()


@pytest.mark.asyncio
async def test_the_lists_leave_it_out_on_a_vulkan_device_only(tmp_path):
    engine, _, _ = await installed_engine(tmp_path)
    await engine.close()
    for card, left_out in ((AMD, ["qwen3tts"]), (GpuInfo("NVIDIA GeForce RTX 5090", 32768, "nvidia"), [])):
        engine._hardware_fn = lambda folder, g=card: hw(gpu=g, driver=None if g.vendor != "nvidia" else 617.14)
        engine._offer = ([], -1e9, False)
        assert engine.not_offered() == []                    # (the first answer never waits for the cards)
        for _ in range(100):
            await asyncio.sleep(0.02)
            if not engine._offer[2]:
                break
        assert engine.not_offered() == left_out and engine.status()["unavailableModels"] == left_out
        engine._offer = (engine._offer[0], time.monotonic(), False)


def test_the_voice_card_the_which_voice_page_and_quick_switch_leave_it_out_unless_the_device_has_it():
    import voice_ui
    import voice_which
    assert "(!vcNotOffered(k).includes(m.key) || installed.includes(m.key) || m.key === cur)" in voice_ui.VOICE_JS
    assert "vcNotOffered(vcShownKey()).includes(r.model))) && !wvHas(r.model)" in voice_which.JS
    import inspect
    import multiproxy
    src = inspect.getsource(multiproxy._voice_picker_models)
    assert "k in left_out) and k not in have" in src and 'v.get("unavailableModels")' in src and "e.not_offered()" in src
