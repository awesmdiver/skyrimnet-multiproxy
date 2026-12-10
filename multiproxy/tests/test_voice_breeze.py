"""Breeze TTS 2 as the fourth voice (2026-11-16): the table row, the license gate, the words step, the pins, the memory and disk checks, the Courier's file list.

Stand-ins only (the fake engine program, small fake files for the 5 GB model and the license text): the real download is never made. What needs a real card, a real Courier PC
or SkyrimNet is in the handoff.
"""
import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import courier_files  # noqa: E402
import voice_engine as ve
import voice_service
from tests.test_voice_courier import PC, rig                      # noqa: F401  (the Courier rig is a fixture)
from tests.test_voice_models import fake_models, install_voice, tab, wait_job      # noqa: F401  (`tab` is a fixture)
from tests.voice_helpers import good_hardware, make_engine
from voice_downloads import FolderSource

BZ = ve.VOICE_MODELS["breeze"]
GIB = 1024**3


# ---- the table row and what is pinned ------------------------------------------------------------------------------------------------------
class TestTheRow:
    def test_the_row_and_its_settings(self):
        assert (BZ.key, BZ.name, BZ.label) == ("breeze", "Breeze", "Breeze")
        assert (BZ.family, BZ.task, BZ.engine_id) == ("breeze_tts", "tts", "breeze")
        assert BZ.needs_words and BZ.needs_clip and BZ.directions and not BZ.uses_tags
        assert BZ.companion is ve.ASR_FILE                                  # the same words model Qwen3-TTS uses: one download for both
        assert BZ.task in ve.TASKS and BZ.license_who == "BreezeBlue" and BZ.license_version
        assert BZ.license_note == "Breeze is for personal, non-commercial use only, and you need permission to copy anyone's voice. MultiProxy will download the files for you."
        assert BZ.one_line == "Natural voices that copy a short clip and take directions on how to speak. English only. Needs about 6 GB of graphics memory."
        assert not re.search(r"\bfree\b", f"{BZ.one_line} {BZ.license_note}", re.I)

    def test_the_memory_figure_covers_a_normal_line_with_room_for_a_long_one(self):
        assert 5.1 * GIB < BZ.vram_bytes < 6.7 * GIB + 0.4 * GIB and BZ.vram_vulkan_bytes > BZ.vram_bytes

    def test_the_files_are_pinned_by_commit_size_and_checksum_and_never_follow_main(self):
        f = BZ.file
        assert (f.name, f.size, f.sha256) == ("breeze-tts-2-q8_0.gguf", 5_079_670_336, "b17b89b1c21107c44e8d556ab0a856d7acd06bdd0c914e68e0e57f6e33f555a3")
        lic, notice = BZ.licence_files
        assert (lic.name, lic.size, lic.sha256) == ("breeze-tts-2-LICENSE.txt", 18_718, "44c5d53ee309bc36b5ea3ec2144abc6f3996ce431dedbe262f302a85956bc94b")
        assert (notice.name, notice.size, notice.sha256) == ("breeze-tts-2-NOTICE.txt", 146, "c03e2ed6cde7844a6b4336f548b362a7bd28fa1d72b9d8f4ce886e9f0a72d8d5")
        for spec in (f, lic, notice):
            assert re.fullmatch(r"https://huggingface\.co/audio-cpp/audio\.cpp-gguf/resolve/[0-9a-f]{40}/Breeze-TTS-2-GGUF/(breeze-tts-2-q8_0\.gguf|LICENSE|NOTICE)", spec.url), spec.url
            assert len(spec.sha256) == 64
        assert re.search(r"/blob/[0-9a-f]{40}/Breeze-TTS-2-GGUF/LICENSE$", BZ.license_url)         # the link the card opens: the license text, at the same commit
        assert BZ.extra_files() == (ve.ASR_FILE, lic, notice)

    def test_english_only_is_offered(self):
        assert voice_service.VOICE_LANGUAGES["breeze"] == ("en",)
        assert voice_service.language_problem("breeze", "en-US", "Breeze") is None
        said = voice_service.language_problem("breeze", "zh_CN", "Breeze")
        assert said == "Language not supported · `Breeze` only speaks English. Pick another voice on the Voice page or change the character's language."


# ---- what is sent to the engine -----------------------------------------------------------------------------------------------------------
class TestWhatIsSent:
    @pytest.mark.asyncio
    async def test_a_clip_without_its_words_is_refused_and_with_them_goes_as_reference_text(self, tmp_path):
        engine, src, _ = make_engine(tmp_path)
        fake_models(engine, src)
        await engine.select_model("breeze")
        with pytest.raises(ve.NeedsWords):
            engine._speech_body("Stay close.", b"RIFFxxxx", None, None, None, None)
        body = engine._speech_body("Stay close.", b"RIFFxxxx", None, None, None, None, "Some words the clip says.")
        assert body["model"] == "breeze" and body["reference_text"] == "Some words the clip says." and "voice_ref" in body and "instruct" not in body
        with pytest.raises(ve.VoiceEngineError) as e:
            engine._speech_body("Stay close.", None, None, None, None, None)
        assert e.value.status == 400 and "Voice clip required · `Breeze` needs a voice clip for every voice." == e.value.message
        await engine.close()

    @pytest.mark.asyncio
    async def test_the_tags_become_one_spoken_direction_and_are_never_read_out(self, tmp_path):
        engine, src, _ = make_engine(tmp_path)
        fake_models(engine, src)
        await engine.select_model("breeze")
        words = "Some words."
        body = engine._speech_body("<|emotion:fear|>Stay close to me. <|sfx:sigh|>Uh", b"x", 0.7, 5, 0.9, 2000, words)
        assert "<|" not in body["input"] and body["input"].startswith("Stay close to me.")
        assert body["instruct"] == "Speak fearfully, with a shaky voice." and (body["temperature"], body["seed"], body["top_p"], body["busy_timeout_ms"]) == (0.7, 5, 0.9, 2000)
        two = engine._speech_body("<|emotion:sadness|>Gone.<|style:whispering|><|prosody:speed_slow|>", b"x", None, None, None, None, words)
        assert two["instruct"] == "Speak sadly, in a whisper, slowly."
        for plain in ("No tags at all.", "<|sfx:cough|>Ahem.", "<|prosody:pause|>Wait.", "<|emotion:notathing|>Hmm."):          # nothing that has a wording: no direction is sent
            assert "instruct" not in engine._speech_body(plain, b"x", None, None, None, None, words), plain
        await engine.select_model("qwen3tts")
        assert "instruct" not in engine._speech_body("<|emotion:fear|>Run.", b"x", None, None, None, None, words)           # only Breeze gets one
        await engine.select_model("higgs")
        assert "instruct" not in engine._speech_body("<|emotion:fear|>Run.", None, None, None, None, None) and "<|emotion:fear|>" in engine._speech_body("<|emotion:fear|>Run.", None, None, None, None, None)["input"]
        await engine.close()

    def test_every_tag_the_higgs_list_has_is_either_worded_or_deliberately_dropped(self):
        worded = set(ve.DIRECTIONS)
        assert {f"emotion:{n}" for n in voice_service.EMOTIONS} <= worded and {f"style:{n}" for n in voice_service.STYLES} <= worded
        assert all(re.fullmatch(r"[a-z ,'-]+", w) for w in ve.DIRECTIONS.values())
        dropped = set(voice_service.ALLOWED_TAGS) - worded
        assert all(t.startswith(("sfx:", "prosody:")) for t in dropped), dropped

    @pytest.mark.asyncio
    async def test_the_server_file_names_the_breeze_family(self, tmp_path):
        engine, src, _ = make_engine(tmp_path)
        fake_models(engine, src)
        try:
            await install_voice(engine, src, "breeze")
            entry = json.loads((engine.folder / "server.json").read_text(encoding="utf-8"))["models"][0]
            assert (entry["id"], entry["family"], entry["task"], entry["mode"]) == ("breeze", "breeze_tts", "tts", "offline") and entry["path"].endswith("breeze.gguf")
            assert entry["session_options"] == {"breeze_tts.reference_cache_slots": 128}      # many voices keep their clip's prepared form (speed trial 2026-11-18)
        finally:
            await engine.close()

    def test_higgs_has_no_extra_engine_settings(self):
        assert ve.VOICE_MODELS["higgs"].options == ()                  # (Qwen3-TTS and Chatterbox keep more clips too since 2026-11-19: tests/test_voice_clip_slots.py)


# ---- the license gate ---------------------------------------------------------------------------------------------------------------------
class TestTheLicenseGate:
    @pytest.mark.asyncio
    async def test_nothing_is_downloaded_before_the_license_is_accepted_and_declining_changes_nothing(self, tab):
        r = await tab.client.post("/config/voice/install", json={"model": "breeze"})
        assert r.status_code == 403 and r.json()["detail"] == "License acceptance needed · Accept the Breeze license first."
        assert not tab.engine.installed() and tab.engine.job is None          # nothing was started, so nothing was fetched
        ov = (await tab.client.get("/config/voice/overview")).json()
        assert ov["thisPc"]["licenses"]["breeze"] is False
        assert not (tab.tmp / "settings" / "voice" / "voice-license-this-pc-breeze.json").exists()          # never ticked for the person
        again = await tab.client.post("/config/voice/install", json={"model": "breeze"})                      # asking again changes nothing
        assert again.status_code == 403 and not tab.engine.installed()
        assert (await tab.client.post("/config/voice/license", json={"model": "chatterbox"})).status_code == 200      # another voice's yes is not Breeze's
        assert (await tab.client.post("/config/voice/install", json={"model": "breeze"})).status_code == 403

    @pytest.mark.asyncio
    async def test_accepting_is_remembered_and_the_license_text_ends_up_beside_the_model(self, tab):
        rec = (await tab.client.post("/config/voice/license", json={"model": "breeze"})).json()["license"]
        assert rec["license_version"] == BZ.license_version and rec["model"] == "breeze"
        assert (tab.tmp / "settings" / "voice" / "voice-license-this-pc-breeze.json").is_file()
        ov = (await tab.client.get("/config/voice/overview")).json()
        assert ov["thisPc"]["licenses"]["breeze"] is True
        row = next(m for m in ov["models"] if m["key"] == "breeze")
        assert row["licenseWho"] == "BreezeBlue" and row["licenseUrl"] == BZ.license_url and row["needsWords"] is True and row["licenseNote"] == BZ.license_note
        assert (await tab.client.post("/config/voice/install", json={"model": "breeze"})).status_code == 200
        job = await wait_job(tab.engine)
        assert job.state == "done", job.error
        models = tab.engine.models_dir
        assert (models / "breeze.gguf").is_file() and (models / "breeze-tts-2-LICENSE.txt").is_file() and (models / "breeze-tts-2-NOTICE.txt").is_file()
        assert (models / tab.engine.catalog["breeze"].companion.name).is_file()                                  # the words model came with it

    @pytest.mark.asyncio
    async def test_an_older_license_version_is_not_enough(self, tab):
        d = tab.tmp / "settings" / "voice"
        d.mkdir(parents=True, exist_ok=True)
        (d / "voice-license-this-pc-breeze.json").write_text(json.dumps({"pc": "x", "accepted_at": 1, "license_version": "an-older-text", "model": "breeze"}), encoding="utf-8")
        assert (await tab.client.post("/config/voice/install", json={"model": "breeze"})).status_code == 403

    @pytest.mark.asyncio
    async def test_removing_breeze_leaves_the_words_model_to_the_voice_that_also_uses_it(self, tab):
        for key in ("qwen3tts", "breeze"):
            await install_voice(tab.engine, tab.src, key)
        companion = tab.engine.models_dir / tab.engine.catalog["qwen3tts"].companion.name
        assert companion.is_file() and tab.engine.installed_models() == ["qwen3tts", "breeze"] or set(tab.engine.installed_models()) == {"qwen3tts", "breeze"}
        await tab.engine.uninstall(model_key="breeze")
        assert companion.is_file()                                                                              # still there for Qwen3-TTS
        assert not (tab.engine.models_dir / "breeze.gguf").exists() and not (tab.engine.models_dir / "breeze-tts-2-LICENSE.txt").exists()


# ---- pins, memory and disk -------------------------------------------------------------------------------------------------------------
class TestRefusals:
    @pytest.mark.asyncio
    @pytest.mark.parametrize("which", ["model", "license"])
    async def test_a_wrong_checksum_is_refused_for_the_model_and_for_the_license_text(self, tmp_path, which):
        engine, src, store = make_engine(tmp_path)
        fake_models(engine, src)
        await engine.select_model("breeze")
        target = engine.model if which == "model" else engine.vmodel.licence_files[0]
        (src / target.name).write_bytes(b"x" * target.size)                                                     # the right size, the wrong bytes
        engine.start_install(FolderSource(src))
        job = await wait_job(engine)
        assert job.state == "error" and "safety check" in job.error and not engine.installed()
        assert target.name not in {f["name"] for f in store.listing()["files"]}
        await engine.close()

    def test_too_little_graphics_memory_warns_and_names_the_voice(self):
        hw = ve.Hardware(system="windows", gpu=good_hardware().gpu, driver=617.14, free_vram_bytes=4 * GIB, free_ram_bytes=32 * GIB, free_disk_bytes=500 * GIB)
        f = ve.assess(hw, BZ)
        assert f.verdict == "warn" and "vram" in f.flags and any("needs 6.0 GB" in w for w in f.warnings)
        roomy = ve.assess(ve.Hardware(system="windows", gpu=good_hardware().gpu, driver=617.14, free_vram_bytes=12 * GIB, free_ram_bytes=32 * GIB, free_disk_bytes=500 * GIB), BZ)
        assert roomy.verdict == "ok" and roomy.flags == []

    def test_no_room_on_the_drive_refuses_and_counts_the_words_model_and_the_license_files(self):
        hw = ve.Hardware(system="windows", gpu=good_hardware().gpu, driver=617.14, free_vram_bytes=20 * GIB, free_ram_bytes=32 * GIB, free_disk_bytes=GIB)
        f = ve.assess(hw, BZ)
        assert f.verdict == "refuse" and "`Breeze` needs about" in f.reasons[0]
        qwen = ve.assess(hw, ve.VOICE_MODELS["qwen3tts"])
        assert f.need_disk_bytes - qwen.need_disk_bytes == (BZ.file.size - ve.VOICE_MODELS["qwen3tts"].file.size) + sum(x.size for x in BZ.licence_files)

    def test_what_is_already_kept_is_not_counted_again(self):
        hw = ve.Hardware(system="windows", gpu=good_hardware().gpu, driver=617.14, free_vram_bytes=20 * GIB, free_ram_bytes=32 * GIB, free_disk_bytes=500 * GIB)
        seen = []
        ve.assess(hw, BZ, lambda specs: (seen.extend(s.name for s in specs), 0)[1])
        assert {"breeze-tts-2-q8_0.gguf", ve.ASR_FILE.name, "breeze-tts-2-LICENSE.txt", "breeze-tts-2-NOTICE.txt"} <= set(seen)


# ---- the Courier and the packages -----------------------------------------------------------------------------------------------------
class TestCourierAndPackages:
    def test_no_new_file_is_carried_the_pins_live_in_the_engine_module_the_courier_already_ships(self):
        assert {"voice_engine.py", "voice_courier.py", "voice_downloads.py", "voice_clips.py"} <= set(courier_files.update_set())
        assert not any("breeze" in n.lower() for n in courier_files.update_set())            # the model and its license text are never part of the Courier package

    @pytest.mark.asyncio
    async def test_the_courier_knows_the_license_files_and_refuses_them_until_the_license(self, rig):
        import file_transfer
        fake_models(rig.c_engine, rig.src)
        fake_models(rig.g_engine, rig.src)
        spec = rig.c_engine.catalog["breeze"].licence_files[0]
        assert {f.name for f in rig.c_engine.catalog["breeze"].licence_files} <= set(rig.courier.voice._specs())          # the Courier's list of files it accepts
        t = {"kind": "voice", "model": "breeze-voice", "file": spec.name, "sha256": spec.sha256, "size": spec.size}
        with pytest.raises(Exception) as e:
            await file_transfer.send_file(rig.remote.client, t, rig.src / spec.name, lambda *a: None, lambda: False)
        assert "hasn't received your license acceptance" in str(getattr(e.value, "message", e.value))
        await rig.client.post("/config/voice/license", json={"model": "breeze"})
        await rig.client.post("/config/voice/pc/license", json={"id": PC, "model": "breeze"})
        await file_transfer.send_file(rig.remote.client, t, rig.src / spec.name, lambda *a: None, lambda: False)


# ---- the words on the card (the Gemini pass of 2026-11-16) -----------------------------------------------------------------------------------
from tests.test_voice_steps import CARD, needs_node, overview as steps_overview, plain, run      # noqa: E402


def _breeze_overview(accepted):
    ov = steps_overview(thisPc={"licenseOk": accepted, "gpu": CARD, "ramGb": 32, "licenses": {"higgs": False, "qwen3tts": False, "chatterbox": False, "breeze": accepted}})
    ov["models"].append({"key": "breeze", "name": BZ.name, "label": BZ.label, "oneLine": BZ.one_line, "sizeBytes": BZ.file.size, "licenseWho": BZ.license_who,
                         "licenseUrl": BZ.license_url, "licenseNote": BZ.license_note, "licenseVersion": BZ.license_version, "needsWords": True})
    ov["model"] = "breeze"
    return ov


@needs_node
def test_the_card_says_what_the_gemini_pass_said_for_breeze():
    t = plain(run(_breeze_overview(False), "vcRender()")["html"])
    assert "Natural voices that copy a short clip and take directions on how to speak. English only. Needs about 6 GB of graphics memory. About 4.7 GB to download." in t
    assert re.search(r"I have read and agree to the BreezeBlue license\s*\.", t)          # (the link is the words "BreezeBlue license")
    assert "Breeze is for personal, non-commercial use only, and you need permission to copy anyone's voice. MultiProxy will download the files for you." in t
    done = plain(run(_breeze_overview(True), "vcRender()")["html"])
    assert "You accepted the BreezeBlue license. Read it" in done and "license for Breeze" not in done
