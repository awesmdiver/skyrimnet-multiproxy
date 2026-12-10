"""VoxCPM2 and MOSS-TTS Nano, the two new local voices next to Qwen3-TTS (2026-11-21), and Chatterbox kept only for those who already have it.

Stand-ins only (the fake engine program and small fake model files); the real run with the real files is in the handoff.
"""
import json
import re
from dataclasses import replace

import httpx
import pytest
from fastapi import FastAPI

import voice_engine as ve
import voice_ui
import voice_which
import voice_wiring
from tests.test_voice_models import install_voice
from tests.voice_helpers import make_engine, sha
from voice_downloads import FileSpec

NEW = ("voxcpm2", "mossnano")


def fake(engine, src):
    for key in NEW:
        data = (f"fake {key} model " * 800).encode()
        (src / f"{key}.gguf").write_bytes(data)
        engine.catalog[key] = replace(engine.catalog[key], file=FileSpec(f"{key}.gguf", f"http://unused.invalid/{key}.gguf", len(data), sha(data)))
    engine._apply_model(engine.model_key)


class TestPins:
    def test_the_two_files_are_pinned_by_commit_size_and_hash(self):
        v, m = ve.VOICE_MODELS["voxcpm2"], ve.VOICE_MODELS["mossnano"]
        assert (v.file.name, v.file.size, v.file.sha256) == ("voxcpm2-q8_0.gguf", 2_955_000_480, "c8e01ab4416011e12a28f24ede298a1aa5ce64b43f8e8aaad53b1e2fe7c96432")
        assert (m.file.name, m.file.size, m.file.sha256) == ("moss-tts-nano-100m-q8_0.gguf", 193_337_984, "3b9c138ce4093514b6493b77abaf3e62f4d2ac58412616d2f7ee89cca28be388")
        for vm in (v, m):
            assert vm.file.url.startswith("https://huggingface.co/audio-cpp/audio.cpp-gguf/resolve/e36610ac69b5262e914a52635324050bee8f1ad2/")      # the commit Qwen3-TTS uses
            assert re.fullmatch(r"[0-9a-f]{64}", vm.file.sha256) and vm.task == "tts" and vm.task in ve.TASKS
        assert (v.family, v.engine_id, m.family, m.engine_id) == ("voxcpm2", "voxcpm2", "moss_tts_nano", "moss")

    def test_neither_needs_a_clip_or_its_words_and_neither_takes_directions(self):
        for k in NEW:
            vm = ve.VOICE_MODELS[k]
            assert not (vm.needs_clip or vm.needs_words or vm.directions or vm.uses_tags) and vm.companion is None and vm.new

    def test_the_card_notes_and_the_memory_figures(self):
        assert ve.VOICE_MODELS["voxcpm2"].one_line == "Copies a voice from a short clip."
        assert ve.VOICE_MODELS["mossnano"].one_line == "For PCs that are short on graphics memory."
        assert ve.VOICE_MODELS["mossnano"].vram_bytes < ve.VOICE_MODELS["voxcpm2"].vram_bytes < ve.VOICE_MODELS["qwen3tts"].vram_bytes

    def test_chatterbox_is_retired_with_one_warning_line(self):
        c = ve.VOICE_MODELS["chatterbox"]
        assert c.retired and c.warning == "No longer supported · This voice is no longer supported. Try `VoxCPM2` instead."
        assert not any(ve.VOICE_MODELS[k].retired for k in ("higgs", "qwen3tts", "breeze") + NEW)


class TestTheRequest:
    @pytest.mark.asyncio
    async def test_a_cloned_line_sends_the_clip_and_its_words_and_no_direction(self, tmp_path):
        engine, src, _ = make_engine(tmp_path)
        fake(engine, src)
        engine.emotion_strength = 8
        text = "Run <|emotion:fear|> now <|sfx:cough|>Ahem."
        for key in NEW:
            await engine.select_model(key)
            body = engine._speech_body(text, b"RIFFclip", None, 7, None, None, "The words of the clip.")
            assert body["model"] == ve.VOICE_MODELS[key].engine_id and body["reference_text"] == "The words of the clip." and body["voice_ref"]["type"] == "base64"
            assert "instruct" not in body and "guidance_scale" not in body and "voice" not in body and "<|" not in body["input"] and body["seed"] == 7
        await engine.close()

    @pytest.mark.asyncio
    async def test_a_line_with_no_clip_is_the_models_own_voice_never_a_name_alone(self, tmp_path):
        engine, src, _ = make_engine(tmp_path)
        fake(engine, src)
        for key in NEW:
            await engine.select_model(key)
            body = engine._speech_body("Hello there.", None, None, None, None, None, "")
            assert body == {"model": ve.VOICE_MODELS[key].engine_id, "input": "Hello there."}        # no voice name, no clip, no words, no direction
        await engine.close()

    @pytest.mark.asyncio
    async def test_both_install_and_start_from_a_stand_in_download(self, tmp_path):
        engine, src, _ = make_engine(tmp_path)
        fake(engine, src)
        try:
            for key in NEW:
                await install_voice(engine, src, key)
                entry = json.loads((engine.folder / "server.json").read_text(encoding="utf-8"))["models"][0]
                vm = ve.VOICE_MODELS[key]
                assert (entry["id"], entry["family"], entry["task"]) == (vm.engine_id, vm.family, vm.task) and "session_options" not in entry
                assert engine.status()["state"] == "ready" and key in engine.installed_models()
        finally:
            await engine.close()


class TestTheLists:
    @pytest.mark.asyncio
    async def test_the_overview_lists_every_voice_with_the_new_tag_and_the_chatterbox_warning(self, tmp_path):
        engine, src, _ = make_engine(tmp_path / "g")
        app, cfg = FastAPI(), {}
        voice_wiring.setup(app, lambda: dict(cfg), lambda d: (cfg.clear(), cfg.update(d)), lambda: str(tmp_path / "s"), lambda s: s, __import__("logging").getLogger("t"),
                           engine=engine, main_port=lambda: 8123)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8123") as c:
            rows = {m["key"]: m for m in (await c.get("/config/voice/overview")).json()["models"]}
        assert [k for k, m in rows.items() if m["isNew"]] == ["voxcpm2", "mossnano", "fish"]
        assert [k for k, m in rows.items() if m["retired"]] == ["chatterbox"] and rows["chatterbox"]["warning"] == "No longer supported · This voice is no longer supported. Try `VoxCPM2` instead."
        assert rows["voxcpm2"]["oneLine"] == "Copies a voice from a short clip." and not rows["voxcpm2"]["warning"]

    def test_the_picker_hides_a_retired_voice_unless_it_is_installed_and_names_the_voices(self):
        js = voice_ui.VOICE_JS
        assert "(!m.retired || installed.includes(m.key) || m.key === cur)" in js and "m.isNew ?" in js and "row.warning" in js
        assert "Choose Higgs, Qwen3-TTS, VoxCPM2, MOSS-TTS Nano, Breeze, or Fish Audio." in js and "Chatterbox, or Breeze" not in js

    def test_the_which_voice_pop_up_has_the_new_rows_and_hides_use_for_a_retired_voice(self):
        t = voice_which.table()
        rows = {r["model"]: r for r in t["rows"] if not r["take"]} if t["rows"] else {}
        names = [r["name"] for r in voice_which.ROWS]
        assert "VoxCPM2" in names and "MOSS-TTS Nano 100M" in names
        if rows:      # (the sample file is bundled in a full copy)
            assert rows["chatterbox"]["retired"] and rows["chatterbox"]["tip"] == "No longer supported · This voice is no longer supported. Try `VoxCPM2` instead."
        assert {l["model"] for l in t["licences"]} >= {"voxcpm2", "mossnano"} if t["licences"] else True
        assert "((r.retired || (" in voice_which.JS and "&& !wvHas(r.model)" in voice_which.JS

    def test_a_courier_reports_both_new_voices(self, tmp_path):
        engine, _, _ = make_engine(tmp_path)
        assert {"voxcpm2", "mossnano"} <= set(engine.catalog)
