"""Qwen3-TTS and Chatterbox keep more prepared voice clips, as Breeze does (2026-11-19, measured on a quiet RTX 5090 with four voices taking turns).

The engine keeps the prepared form of ONE clip by default, so characters taking turns paid the clip's work on every line. Stand-ins only: the row's setting reaches the engine's config
with the spelling the real engine honours (Qwen3-TTS only with the family prefix; Chatterbox with the bare name, the one every measured run finished with).
"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import courier_files  # noqa: E402
import voice_engine as ve
from tests.test_voice_models import fake_models, install_voice
from tests.voice_helpers import make_engine

GIB = 1024**3


class TestTheRows:
    def test_each_voice_has_the_setting_with_the_spelling_the_engine_honours(self):
        assert dict(ve.VOICE_MODELS["qwen3tts"].options) == {"session_options": {"qwen3_tts.voice_prompt_cache_slots": 128}}
        assert dict(ve.VOICE_MODELS["chatterbox"].options) == {"session_options": {"conditionals_cache_slots": 4}}
        assert dict(ve.VOICE_MODELS["breeze"].options) == {"session_options": {"breeze_tts.reference_cache_slots": 128}}          # (16 until 2026-12-03)
        assert ve.VOICE_MODELS["higgs"].options == ()                                                                             # unchanged: it keeps no clip at all

    def test_the_chatterbox_name_is_bare_and_the_qwen_name_never_is(self):
        q = dict(ve.VOICE_MODELS["qwen3tts"].options)["session_options"]
        c = dict(ve.VOICE_MODELS["chatterbox"].options)["session_options"]
        assert all(k.startswith("qwen3_tts.") for k in q) and not any("." in k for k in c)

    def test_how_many_each_keeps(self):
        for key, name, kept in (("qwen3tts", "qwen3_tts.voice_prompt_cache_slots", 128), ("chatterbox", "conditionals_cache_slots", 4)):
            assert dict(ve.VOICE_MODELS[key].options)["session_options"][name] == kept          # (Chatterbox was not measured further: 2026-12-09)

    def test_the_memory_figures_still_cover_what_was_measured_with_the_slots(self):
        """Peak over what was already in use with the slots and 30 s clips on four voices: Qwen3-TTS 5,152 MiB, Chatterbox 4,095 MiB (the figures the check uses are the voices' own, unchanged)."""
        assert ve.VOICE_MODELS["qwen3tts"].vram_bytes >= 5152 * 1024**2 + GIB // 2 and ve.VOICE_MODELS["qwen3tts"].vram_bytes == int(6.4 * GIB)
        assert ve.VOICE_MODELS["chatterbox"].vram_bytes >= 4095 * 1024**2 and ve.VOICE_MODELS["chatterbox"].vram_bytes == int(4.3 * GIB)

    def test_no_new_file_is_carried_and_the_courier_gets_the_change_with_its_package(self):
        assert "voice_engine.py" in courier_files.update_set()          # the table lives in a file the Courier already ships; COURIER_BUILD is a release step


class TestWhatTheEngineIsHanded:
    @pytest.mark.asyncio
    @pytest.mark.parametrize("key,session", [("qwen3tts", {"qwen3_tts.voice_prompt_cache_slots": 128}), ("chatterbox", {"conditionals_cache_slots": 4}),
                                             ("breeze", {"breeze_tts.reference_cache_slots": 128})])
    async def test_the_engines_config_carries_the_setting(self, tmp_path, key, session):
        engine, src, _ = make_engine(tmp_path)
        fake_models(engine, src)
        await install_voice(engine, src, key)
        try:
            entry = json.loads((engine.folder / "server.json").read_text(encoding="utf-8"))["models"][0]
            assert entry["session_options"] == session and engine.state == "ready"
        finally:
            await engine.close()

    @pytest.mark.asyncio
    async def test_higgs_gets_no_session_options(self, tmp_path):
        engine, src, _ = make_engine(tmp_path)
        fake_models(engine, src)
        await install_voice(engine, src, "higgs")
        try:
            assert "session_options" not in json.loads((engine.folder / "server.json").read_text(encoding="utf-8"))["models"][0]
        finally:
            await engine.close()
