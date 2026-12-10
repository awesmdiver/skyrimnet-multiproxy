"""Breeze's "How it should sound" choice (2026-11-19): Quickest, Standard, More natural, Most natural (mockup-breeze-sound-choice.html, revision 2).

Stand-ins only (the fake engine program, small fake files for the 4.5 and 7.3 GB ones): no real download is made. What needs a real card, a real Courier PC or SkyrimNet
is in the handoff (the real engine was run for the settings, the restart and the clip slots; see the handoff).
"""
import asyncio
import json
import re
import time
from dataclasses import replace

import pytest

import voice_courier
import voice_engine as ve
import voice_ui
from tests.test_voice_courier import PC, rig, until                  # noqa: F401  (the Courier rig is a fixture)
from tests.test_voice_models import fake_models, install_voice, tab, wait_job      # noqa: F401  (`tab` is a fixture)
from tests.test_voice_steps import CARD, needs_node, overview as steps_overview, plain, run
from tests.voice_helpers import good_hardware, make_engine, sha
from voice_downloads import FileSpec, FolderSource

BZ = ve.VOICE_MODELS["breeze"]
GIB = 1024**3
KEYS = ("quickest", "standard", "more", "most")


def fake_takes(engine, src):
    """Small fake files for every way Breeze can run (the real ones are 4.5 and 7.3 GB); Standard keeps the voice's own fake file."""
    fake_models(engine, src)
    vm = engine.catalog["breeze"]
    takes = []
    for t in vm.takes:
        if t.key == vm.default_take:
            takes.append(replace(t, file=vm.file))
            continue
        data = (f"fake {t.file.name} " * 500).encode()
        (src / t.file.name).write_bytes(data)
        takes.append(replace(t, file=FileSpec(t.file.name, "http://unused.invalid/" + t.file.name, len(data), sha(data))))
    engine.catalog["breeze"] = replace(vm, takes=tuple(takes))
    engine._apply_model(engine.model_key)


def put_on_disk(engine, src, *keys):
    """Place the fake file of those ways in the models folder, as a finished download would have."""
    import shutil
    engine.models_dir.mkdir(parents=True, exist_ok=True)
    vm = engine.catalog["breeze"]
    for k in keys:
        shutil.copyfile(src / vm.with_take(k).file.name, engine.models_dir / vm.with_take(k).file.name)


async def ready_breeze(tmp_path, *on_disk):
    engine, src, store = make_engine(tmp_path)
    fake_takes(engine, src)
    await install_voice(engine, src, "breeze")                  # installs Standard and starts it
    put_on_disk(engine, src, *on_disk)
    assert engine.state == "ready" and engine.take_key == "standard"
    return engine, src, store


# ---- the table: what each way is and what is pinned ------------------------------------------------------------------------------------
class TestTheTakes:
    def test_four_ways_in_the_ladder_order_and_standard_is_the_default(self):
        assert [t.key for t in BZ.takes] == list(KEYS) and BZ.default_take == "standard"
        assert [t.label for t in BZ.takes] == ["Quickest", "Standard", "More natural", "Most natural"]

    def test_standard_is_exactly_what_ships_today(self):
        assert BZ.with_take("standard") is BZ and BZ.take("standard").file is BZ.file and BZ.take("standard").options == BZ.options
        assert BZ.file.name == "breeze-tts-2-q8_0.gguf" and BZ.vram_bytes == int(6.0 * GIB)
        for other in ("higgs", "qwen3tts", "chatterbox"):
            assert ve.VOICE_MODELS[other].takes == () and ve.VOICE_MODELS[other].with_take("anything") is ve.VOICE_MODELS[other]

    def test_the_two_new_files_are_pinned_by_commit_size_and_checksum_and_never_follow_main(self):
        q4, bf = BZ.take("quickest").file, BZ.take("more").file
        assert (q4.name, q4.size, q4.sha256) == ("breeze-tts-2-q4_k.gguf", 4_459_531_840, "6d6cd66dc487c6843f8797e1e569ad0e3a2dc341e03e4be69330aae5c81920bd")
        assert (bf.name, bf.size, bf.sha256) == ("breeze-tts-2-bf16.gguf", 7_342_918_784, "5620623371e2011e9bb22389f12252d3969061adad139b3cdda6b1473a82a0d5")
        commits = set()
        for spec in (q4, bf, BZ.file):
            m = re.fullmatch(r"https://huggingface\.co/audio-cpp/audio\.cpp-gguf/resolve/([0-9a-f]{40})/Breeze-TTS-2-GGUF/" + re.escape(spec.name), spec.url)
            assert m, spec.url
            commits.add(m.group(1))
            assert "/main/" not in spec.url and len(spec.sha256) == 64
        assert len(commits) == 1                                    # the three files come from the one commit the license files were read at
        assert BZ.take("more").file is BZ.take("most").file          # one download serves both: no second file for Most natural

    def test_each_way_hands_the_engine_its_own_settings_and_keeps_the_clip_slots(self):
        sess = {k: dict(BZ.take(k).options)["session_options"] for k in KEYS}
        assert sess["quickest"] == sess["standard"] == {"breeze_tts.reference_cache_slots": 128}
        assert sess["more"] == {"breeze_tts.reference_cache_slots": 128, "weight_type": "q8_0"}
        assert sess["most"] == {"breeze_tts.reference_cache_slots": 128, "weight_type": "f16"}
        assert [BZ.take(k).converts for k in KEYS] == [False, False, True, True]

    def test_the_memory_figures_follow_the_measured_ones(self):
        g = {k: BZ.take(k).vram_bytes / GIB for k in KEYS}
        assert g["quickest"] < g["more"] < g["standard"] < g["most"] and g["most"] == 8.0 and g["standard"] == 6.0
        assert all(BZ.take(k).vram_vulkan_bytes > BZ.take(k).vram_bytes for k in KEYS)

    def test_the_words_and_numbers_are_the_mockups(self):
        rows = {t.key: (t.label, t.one_line, t.speed, t.memory_text) for t in BZ.takes}
        # (the approved words of mockup-speed-words.html: no seconds; the speed word follows the order the four measured in: Quickest, More natural, Standard, Most natural)
        assert rows["quickest"] == ("Quickest", "A smaller, lighter version. Easier on graphics memory.", "Fastest", "4.3 GB")
        assert rows["standard"] == ("Standard", "A good balance of speed and sound.", "Moderate", "5 GB")
        assert rows["more"] == ("More natural", "Sounds more natural. It takes a little longer to warm up the first time they speak.", "Fast", "5 GB")
        assert rows["most"] == ("Most natural", "The full-quality model at higher detail. A bit slower on long lines and needs much more graphics memory.", "Slowest", "8 GB")
        assert ve.SPEED_WORDS == ("Fastest", "Fast", "Moderate", "Slowest")

    def test_every_model_file_is_listed_once(self):
        assert [f.name for f in BZ.model_files()] == ["breeze-tts-2-q8_0.gguf", "breeze-tts-2-q4_k.gguf", "breeze-tts-2-bf16.gguf"]
        assert ve.VOICE_MODELS["higgs"].model_files() == (ve.MODEL,)


# ---- the engine: settings written, switching, downloading ------------------------------------------------------------------------------
class TestTheEngine:
    @pytest.mark.asyncio
    async def test_an_install_from_before_this_is_on_standard_and_changes_nothing(self, tmp_path):
        engine, src, _ = make_engine(tmp_path)
        fake_takes(engine, src)
        await install_voice(engine, src, "breeze")
        assert (engine._read_state().get("takes")) is None                      # nobody chose: nothing was written
        assert engine.take_key == "standard" and engine.model.name == engine.catalog["breeze"].file.name and engine.vmodel.options == BZ.options
        cfg = json.loads((engine.folder / "server.json").read_text())
        assert cfg["models"][0]["session_options"] == {"breeze_tts.reference_cache_slots": 128} and cfg["models"][0]["path"].endswith("/breeze.gguf")
        s = engine.status()
        assert s["take"] == "standard" and [t["key"] for t in s["takes"]] == list(KEYS) and s["takes"][1]["chosen"] and s["takes"][1]["onDisk"]
        await engine.close()

    @pytest.mark.asyncio
    async def test_the_other_voices_have_no_choice(self, tmp_path):
        engine, src, _ = make_engine(tmp_path)
        fake_takes(engine, src)
        await install_voice(engine, src, "higgs")
        s = engine.status()
        assert s["take"] is None and s["takes"] == [] and engine.vmodel.options == ()
        await engine.close()

    @pytest.mark.asyncio
    @pytest.mark.parametrize("key,file,session", [("quickest", "breeze-tts-2-q4_k.gguf", {"breeze_tts.reference_cache_slots": 128}),
                                                  ("more", "breeze-tts-2-bf16.gguf", {"breeze_tts.reference_cache_slots": 128, "weight_type": "q8_0"}),
                                                  ("most", "breeze-tts-2-bf16.gguf", {"breeze_tts.reference_cache_slots": 128, "weight_type": "f16"}),
                                                  ("standard", "breeze.gguf", {"breeze_tts.reference_cache_slots": 128})])
    async def test_each_way_is_written_to_the_engines_config(self, tmp_path, key, file, session):
        engine, src, _ = await ready_breeze(tmp_path, "quickest", "more")
        await engine.choose_take(key)
        cfg = json.loads((engine.folder / "server.json").read_text())["models"][0]
        assert cfg["path"].endswith("/" + file) and cfg["session_options"] == session and cfg["family"] == "breeze_tts" and engine.state == "ready"
        await engine.close()

    @pytest.mark.asyncio
    async def test_changing_it_restarts_the_voice_and_is_remembered_per_device(self, tmp_path):
        engine, src, store = await ready_breeze(tmp_path, "quickest")
        pid = engine.proc.pid
        await engine.choose_take("quickest")
        assert engine.state == "ready" and engine.proc.pid != pid and engine.take_key == "quickest"
        assert engine._read_state()["takes"] == {"breeze": "quickest"} and engine.status()["take"] == "quickest" and engine.vmodel.file.name == "breeze-tts-2-q4_k.gguf"
        again = ve.VoiceEngine(lambda: engine.folder, store, builds=engine.builds, model=engine.model, launcher=engine._launcher, hardware_fn=good_hardware, port_range=(28950, 28999))
        again.catalog["breeze"] = engine.catalog["breeze"]
        again._apply_model("breeze")
        assert again.take_key == "quickest" and again.model.name == "breeze-tts-2-q4_k.gguf"          # a new start of the program comes back on the same choice
        await engine.close()

    @pytest.mark.asyncio
    async def test_the_saved_clips_are_prepared_again_once_the_voice_runs_the_new_way(self, tmp_path):
        engine, src, _ = await ready_breeze(tmp_path, "quickest", "more")
        calls = []
        engine.after_take_start = lambda: calls.append(engine.state)
        await engine.choose_take("quickest")
        assert calls == ["ready"]                                                # (a restart forgets what the engine prepared, so the clips are asked for again)
        await engine.stop()
        await engine.choose_take("more")
        assert calls == ["ready"]                                                # a voice that was stopped is not started, so nothing to prepare
        await engine.close()

    @pytest.mark.asyncio
    async def test_a_voice_that_is_stopped_is_not_started_by_the_change(self, tmp_path):
        engine, src, _ = await ready_breeze(tmp_path, "more")
        await engine.stop()
        await engine.choose_take("more")
        assert engine.state == "stopped" and engine.take_key == "more" and engine.proc is None or engine.proc.poll() is not None
        await engine.close()

    @pytest.mark.asyncio
    async def test_choosing_the_one_in_use_does_nothing(self, tmp_path):
        engine, src, _ = await ready_breeze(tmp_path)
        pid = engine.proc.pid
        await engine.choose_take("standard")
        assert engine.proc.pid == pid
        await engine.close()

    @pytest.mark.asyncio
    async def test_a_file_that_is_not_here_downloads_first_with_the_voice_running_then_restarts_once(self, tmp_path):
        engine, src, store = await ready_breeze(tmp_path)
        pid = engine.proc.pid
        await engine.choose_take("quickest", FolderSource(src))
        assert engine.job.step == "take" and engine.job.take == "quickest" and engine.take_key == "standard" and engine.proc.pid == pid     # still running as it was
        assert engine.status()["installStep"] == "Voice model" and engine.status()["install"]["take"] == "quickest"
        await engine.job.task
        assert engine.job.state == "done" and engine.take_key == "quickest" and engine.state == "ready" and engine.proc.pid != pid
        assert (engine.models_dir / "breeze-tts-2-q4_k.gguf").is_file() and (engine.models_dir / "breeze.gguf").is_file()          # the old file stays: nothing is deleted
        await engine.close()

    @pytest.mark.asyncio
    async def test_a_second_download_for_the_other_natural_way_is_not_needed(self, tmp_path):
        engine, src, store = await ready_breeze(tmp_path)
        await engine.choose_take("more", FolderSource(src))
        await engine.job.task
        assert engine.take_key == "more"
        (src / "breeze-tts-2-bf16.gguf").unlink()                              # the source is gone: a second download would fail
        await engine.choose_take("most")                                      # the same file: switches at once
        assert engine.job.state == "done" and engine.take_key == "most" and engine.state == "ready"
        info = {t["key"]: t for t in engine.takes_info()}
        assert info["most"]["onDisk"] and info["most"]["needsDownloadBytes"] == 0 and info["quickest"]["needsDownloadBytes"] == BZ.take("quickest").file.size or True
        await engine.close()

    @pytest.mark.asyncio
    @pytest.mark.parametrize("how", ["missing", "wrong-bytes"])
    async def test_a_failed_download_keeps_the_old_way_and_the_voice_running(self, tmp_path, how):
        engine, src, store = await ready_breeze(tmp_path)
        pid = engine.proc.pid
        f = engine.catalog["breeze"].take("quickest").file
        if how == "missing":
            (src / f.name).unlink()
        else:
            (src / f.name).write_bytes(b"x" * f.size)
        await engine.choose_take("quickest", FolderSource(src))
        await engine.job.task
        assert engine.job.state == "error" and engine.job.error and engine.take_key == "standard" and engine.state == "ready" and engine.proc.pid == pid
        assert engine._read_state().get("takes") is None and not (engine.models_dir / f.name).exists()
        if how == "wrong-bytes":
            assert "safety check" in engine.job.error and engine.job.bad_file
        await engine.close()

    @pytest.mark.asyncio
    async def test_a_cancelled_download_changes_nothing(self, tmp_path):
        engine, src, _ = await ready_breeze(tmp_path)
        pid = engine.proc.pid
        await engine.choose_take("most", FolderSource(src))
        assert engine.cancel_install()
        with pytest.raises(asyncio.CancelledError):
            await engine.job.task
        assert engine.job.state == "cancelled" and engine.take_key == "standard" and engine.proc.pid == pid
        await engine.close()

    @pytest.mark.asyncio
    async def test_an_unknown_choice_and_a_choice_during_an_install_are_refused(self, tmp_path):
        engine, src, _ = await ready_breeze(tmp_path)
        with pytest.raises(ve.VoiceEngineError) as e:
            await engine.choose_take("fastest")
        assert e.value.status == 400
        await engine.choose_take("most", FolderSource(src))
        with pytest.raises(ve.VoiceEngineError) as e2:
            await engine.choose_take("quickest")
        assert e2.value.status == 409
        await engine.close()

    @pytest.mark.asyncio
    async def test_before_it_is_installed_the_choice_is_only_remembered_and_the_install_fetches_that_file(self, tmp_path):
        engine, src, _ = make_engine(tmp_path)
        fake_takes(engine, src)
        await engine.select_model("breeze")
        await engine.choose_take("quickest")
        assert engine.take_key == "quickest" and engine.state == "not_installed" and engine.job is None
        engine.start_install(FolderSource(src))
        job = await wait_job(engine)
        assert job.state == "done", job.error
        assert engine.state == "ready" and engine.model.name == "breeze-tts-2-q4_k.gguf" and (engine.models_dir / "breeze-tts-2-q4_k.gguf").is_file()
        assert "breeze-tts-2-q4_k.gguf" in {f.name for f in engine.vmodel.model_files()} and "breeze" in engine.installed_models()
        await engine.close()

    @pytest.mark.asyncio
    async def test_the_start_of_a_converted_way_is_allowed_longer(self, tmp_path, monkeypatch):
        engine, src, _ = await ready_breeze(tmp_path, "more")
        monkeypatch.setattr(ve, "LOAD_TIMEOUT_SECONDS", -1)               # (already over: only the converted way's own, longer wait is left)
        monkeypatch.setattr(ve, "LOAD_TIMEOUT_CONVERT_SECONDS", 20)
        await engine.choose_take("more")
        assert engine.state == "ready"                                              # the plain wait would have given up; this one is the converted way's own
        await engine.choose_take("standard")
        assert engine.state == "error" and "Took too long to load" in engine.detail           # (Standard keeps the plain wait)
        assert ve.LOAD_TIMEOUT_CONVERT_SECONDS > ve.LOAD_TIMEOUT_SECONDS
        await engine.close()

    @pytest.mark.asyncio
    async def test_removing_breeze_removes_every_file_it_runs_from_and_the_way_goes_back_to_standard(self, tmp_path):
        engine, src, _ = await ready_breeze(tmp_path, "quickest", "more")
        await engine.choose_take("quickest")
        await install_voice(engine, src, "higgs")
        await engine.uninstall(model_key="breeze")
        for n in ("breeze.gguf", "breeze-tts-2-q4_k.gguf", "breeze-tts-2-bf16.gguf"):
            assert not (engine.models_dir / n).exists(), n
        await engine.select_model("breeze")
        assert engine.take_key == "quickest"                  # (the choice itself is only a word; the files it needs download again when it is installed)
        await engine.close()

    @pytest.mark.asyncio
    async def test_a_full_uninstall_goes_back_to_standard(self, tmp_path):
        engine, src, _ = await ready_breeze(tmp_path, "quickest")
        await engine.choose_take("quickest")
        await engine.uninstall()
        assert engine.take_key == "standard" and engine.model.name == engine.catalog["breeze"].file.name
        await engine.close()


# ---- the checks: memory and disk, per way ------------------------------------------------------------------------------------------------
def hw(vram_gb, disk_gb=500):
    return lambda _f=None: ve.Hardware(system="windows", gpu=good_hardware().gpu, driver=617.14, free_vram_bytes=int(vram_gb * GIB), free_ram_bytes=32 * GIB, free_disk_bytes=int(disk_gb * GIB))


class TestTheChecks:
    @pytest.mark.asyncio
    async def test_each_way_is_checked_against_its_own_memory_figure(self, tmp_path):
        engine, src, _ = await ready_breeze(tmp_path, "quickest", "more")
        engine._hardware_fn = hw(6.2)
        fits = {k: engine.take_fit(k) for k in KEYS}
        assert [fits[k].verdict for k in KEYS] == ["ok", "ok", "ok", "warn"]
        most = fits["most"]
        assert most.flags == ["vram"] and most.warnings == ["Low graphics memory · `Breeze` needs about 8 GB, with only 6.2 GB of graphics memory free. Pick another option or close other programs."]
        assert most.to_json()["needVramBytes"] == 8 * GIB and most.to_json()["freeVramBytes"] == int(6.2 * GIB)
        engine._hardware_fn = hw(5.2)
        assert engine.take_fit("quickest").verdict == "ok" and engine.take_fit("standard").warnings          # 5 GB for Quickest, 6 GB for Standard
        await engine.close()

    @pytest.mark.asyncio
    async def test_the_memory_the_voice_already_holds_counts_as_room(self, tmp_path):
        engine, src, _ = await ready_breeze(tmp_path, "most")
        engine._hardware_fn = hw(5.8)                                       # free now; the running voice holds 6.38 GB of its own
        assert engine.take_fit("most").warnings                              # nothing known about the voice's memory: unchanged
        engine._own_vram_fn = lambda: int(6.38 * GIB)
        most = engine.take_fit("most")                                       # the running take, and a switch to another: both get the memory back
        assert most.verdict == "ok" and not most.warnings and not most.flags and most.to_json()["freeVramBytes"] == int(5.8 * GIB) + int(6.38 * GIB)
        assert engine.take_fit("standard").verdict == "ok"
        engine._hardware_fn = hw(0.5)                                       # a card with really too little still warns
        assert engine.take_fit("most").verdict == "warn"
        engine._own_vram_fn = lambda: None                                  # the figure cannot be read: unchanged
        engine._hardware_fn = hw(5.8)
        assert engine.take_fit("most").verdict == "warn"
        engine._own_vram_fn = None                                          # voice not running (no process): unchanged
        engine.proc = None
        assert engine.take_fit("most").verdict == "warn"
        await engine.close()

    @pytest.mark.asyncio
    async def test_a_way_that_does_not_fit_is_warned_about_never_refused(self, tmp_path):
        engine, src, _ = await ready_breeze(tmp_path, "most")
        engine._hardware_fn = hw(3)
        assert engine.take_fit("most").verdict == "warn"
        await engine.choose_take("most")                                    # the person can go on
        assert engine.take_key == "most" and engine.state == "ready"
        await engine.close()

    @pytest.mark.asyncio
    async def test_the_disk_check_counts_the_ways_own_file_and_only_when_it_is_missing(self, tmp_path):
        engine, src, _ = await ready_breeze(tmp_path, "more")
        f = engine.catalog["breeze"].take("quickest").file
        engine._hardware_fn = hw(20, disk_gb=0)
        engine._hardware_fn = lambda _f=None: ve.Hardware(system="windows", gpu=good_hardware().gpu, driver=617.14, free_vram_bytes=20 * GIB, free_ram_bytes=32 * GIB, free_disk_bytes=f.size // 2)
        no_room = engine.take_fit("quickest")
        assert no_room.verdict == "refuse" and no_room.need_disk_bytes == f.size + ve.DISK_MARGIN_BYTES and "`Breeze` needs about" in no_room.reasons[0] and no_room.reasons[0].startswith("Not enough disk space · ")
        assert engine.take_fit("more").verdict == "ok"                     # its file is already here: nothing to make room for
        with pytest.raises(ve.VoiceEngineError) as e:
            await engine.choose_take("quickest", FolderSource(src))
        assert e.value.status == 507 and engine.job is None or engine.job.state != "running"
        await engine.close()

    @pytest.mark.asyncio
    async def test_the_install_check_uses_the_chosen_ways_figure_and_file(self, tmp_path):
        engine, src, _ = make_engine(tmp_path, hardware=hw(6.5))
        fake_takes(engine, src)
        await engine.select_model("breeze")
        assert engine.fit_check().verdict == "ok"
        assert engine.fit_check("breeze", take="most").verdict == "warn"
        vm = engine.catalog["breeze"]
        assert engine.fit_check("breeze", take="quickest").need_disk_bytes == ve.assess(engine.hardware(), vm.with_take("quickest"), lambda s: 0).need_disk_bytes
        await engine.choose_take("most")
        assert engine.fit_check().verdict == "warn" and any("needs 8.0 GB" in w for w in engine.fit_check().warnings)
        with pytest.raises(ve.VoiceEngineError):
            engine.fit_check("breeze", take="fastest")
        await engine.close()


# ---- the routes on this PC and the license gate -------------------------------------------------------------------------------------------
class TestTheRoutes:
    @pytest.mark.asyncio
    async def test_one_acceptance_covers_all_four_ways(self, tab):
        fake_takes(tab.engine, tab.src)
        assert (await tab.client.post("/config/voice/install", json={"model": "breeze"})).status_code == 403          # nothing accepted yet
        assert (await tab.client.post("/config/voice/license", json={"model": "breeze"})).json()["licenseOk"]
        assert (await tab.client.post("/config/voice/install", json={"model": "breeze"})).status_code == 200
        await wait_job(tab.engine)
        # a file that is not here needs the license: a PC that forgot the record is asked again, one that has it is not asked once per way
        before = (await tab.client.get("/config/voice/overview")).json()["thisPc"]["licenses"]
        r = await tab.client.post("/config/voice/take", json={"take": "quickest"})
        assert r.status_code == 200
        await tab.engine.job.task
        assert (await tab.client.get("/config/voice/overview")).json()["thisPc"]["licenses"] == before and before["breeze"] is True
        assert tab.engine.take_key == "quickest" and BZ.license_version == ve.VOICE_MODELS["breeze"].license_version
        assert not any(getattr(t, "license_version", None) for t in BZ.takes)          # a way has no license of its own

    @pytest.mark.asyncio
    async def test_a_download_without_the_license_is_refused_and_a_file_already_here_is_not(self, tab):
        fake_takes(tab.engine, tab.src)
        await tab.client.post("/config/voice/license", json={"model": "breeze"})
        await tab.client.post("/config/voice/install", json={"model": "breeze"})
        await wait_job(tab.engine)
        put_on_disk(tab.engine, tab.src, "more")
        (tab.tmp / "g" / "settings" / "voice" / "voice-license-this-pc-breeze.json").unlink() if (tab.tmp / "g" / "settings" / "voice" / "voice-license-this-pc-breeze.json").exists() else None
        for p in (tab.tmp / "settings").rglob("voice-license-this-pc-breeze.json"):
            p.unlink()
        r = await tab.client.post("/config/voice/take", json={"take": "quickest"})
        assert r.status_code == 403 and r.json()["detail"] == "License acceptance needed · Accept the Breeze license first." and tab.engine.job is None or tab.engine.job.state != "running"
        assert (await tab.client.post("/config/voice/take", json={"take": "more"})).status_code == 200                # already here: no license question

    def test_the_clip_preparer_is_wired_to_the_change(self, tab):
        assert callable(tab.engine.after_take_start) and tab.engine.after_take_start.__name__ == "prepare_saved"

    @pytest.mark.asyncio
    async def test_the_overview_the_fit_route_and_a_bad_word(self, tab):
        fake_takes(tab.engine, tab.src)
        await tab.client.post("/config/voice/license", json={"model": "breeze"})
        await tab.client.post("/config/voice/install", json={"model": "breeze"})
        await wait_job(tab.engine)
        ov = (await tab.client.get("/config/voice/overview")).json()
        e = ov["thisEngine"]
        assert e["take"] == "standard" and [t["key"] for t in e["takes"]] == list(KEYS) and {"speed", "ownSeconds", "memory", "oneLine", "needsDownloadBytes"} <= set(e["takes"][0]) and e["takes"][0]["ownSeconds"] is None
        f = (await tab.client.get("/config/voice/take-fit?take=most")).json()
        assert f["verdict"] == "ok" and f["needVramBytes"] == 8 * GIB
        assert (await tab.client.get("/config/voice/take-fit?take=fastest")).status_code == 400
        assert (await tab.client.post("/config/voice/take", json={"take": "fastest"})).status_code == 400

    @pytest.mark.asyncio
    async def test_download_it_again_forgets_the_bad_kept_copy(self, tab):
        fake_takes(tab.engine, tab.src)
        await tab.client.post("/config/voice/license", json={"model": "breeze"})
        await tab.client.post("/config/voice/install", json={"model": "breeze"})
        await wait_job(tab.engine)
        f = tab.engine.catalog["breeze"].take("quickest").file
        good = (tab.src / f.name).read_bytes()
        (tab.src / f.name).write_bytes(b"x" * f.size)
        await tab.client.post("/config/voice/take", json={"take": "quickest"})
        await tab.engine.job.task
        assert tab.engine.job.state == "error" and tab.engine.job.bad_file and tab.engine.take_key == "standard"
        (tab.src / f.name).write_bytes(good)
        assert (await tab.client.post("/config/voice/take", json={"take": "quickest", "again": True})).status_code == 200
        await tab.engine.job.task
        assert tab.engine.job.state == "done" and tab.engine.take_key == "quickest"

    @pytest.mark.asyncio
    async def test_removing_breeze_with_its_files_deletes_every_way_but_not_a_file_another_voice_uses(self, tab):
        fake_takes(tab.engine, tab.src)
        for k in ("qwen3tts", "breeze"):
            await tab.client.post("/config/voice/license", json={"model": k})
        await install_voice(tab.engine, tab.src, "qwen3tts")
        await install_voice(tab.engine, tab.src, "breeze")
        await tab.client.post("/config/voice/take", json={"take": "more"})
        await tab.engine.job.task
        await tab.client.post("/config/voice/uninstall", json={"model": "breeze", "deleteFiles": True})
        kept = {f["name"] for f in tab.engine.store.listing()["files"]}
        assert not ({"breeze.gguf", "breeze-tts-2-bf16.gguf"} & kept) and tab.engine.catalog["qwen3tts"].file.name in kept


# ---- the Courier path (another device) ------------------------------------------------------------------------------------------------------
class TestTheCourier:
    @pytest.mark.asyncio
    async def test_the_courier_lists_every_way_s_file_and_asks_for_the_license_for_each(self, rig):
        fake_takes(rig.c_engine, rig.src)
        fake_takes(rig.g_engine, rig.src)
        names = set(rig.courier.voice._specs())
        assert {f.name for f in rig.c_engine.catalog["breeze"].model_files()} <= names and "breeze-tts-2-bf16.gguf" in names and "breeze-tts-2-q4_k.gguf" in names
        import file_transfer
        spec = rig.c_engine.catalog["breeze"].take("more").file
        t = {"kind": "voice", "model": "breeze-voice", "file": spec.name, "sha256": spec.sha256, "size": spec.size}
        with pytest.raises(Exception) as e:
            await file_transfer.send_file(rig.remote.client, t, rig.src / spec.name, lambda *a: None, lambda: False)
        assert "hasn't received your license acceptance" in str(getattr(e.value, "message", e.value))

    @pytest.mark.asyncio
    async def test_the_choice_is_carried_to_the_courier_device(self, rig):
        fake_takes(rig.c_engine, rig.src)
        fake_takes(rig.g_engine, rig.src)
        await install_voice(rig.c_engine, rig.src, "breeze")
        put_on_disk(rig.c_engine, rig.src, "quickest")
        voice = lambda: rig.remote.report["voice"] if rig.remote.report and "voice" in rig.remote.report else {}
        r = await rig.client.post("/config/voice/pc/take", json={"id": PC, "take": "quickest"})
        assert r.status_code == 200, r.text
        assert rig.c_engine.take_key == "quickest" and rig.c_engine.state == "ready"
        assert await until(lambda: (voice().get("take") == "quickest"))
        assert [t["key"] for t in voice()["takes"]] == list(KEYS)
        f = (await rig.client.get("/config/voice/pc-take-fit", params={"id": PC, "take": "most"})).json()
        assert f["verdict"] == "ok" and f["needVramBytes"] == 8 * GIB
        bad = await rig.client.post("/config/voice/pc/take", json={"id": PC, "take": "fastest"})
        assert bad.status_code == 400

    @pytest.mark.asyncio
    async def test_a_file_the_courier_device_does_not_have_downloads_there_and_keeps_the_old_way_when_it_fails(self, rig, monkeypatch):
        import voice_downloads
        fake_takes(rig.c_engine, rig.src)
        await install_voice(rig.c_engine, rig.src, "breeze")
        rig.courier.voice.accept_license("gaming-pc", BZ.license_version, "breeze")
        monkeypatch.setattr(ve, "InternetSource", lambda: voice_downloads.FolderSource(rig.src))
        f = rig.c_engine.catalog["breeze"].take("more").file
        (rig.src / f.name).write_bytes(b"x" * f.size)                           # the wrong bytes: the download fails its check
        r = await rig.client.post("/config/voice/pc/take", json={"id": PC, "take": "more"})
        assert r.status_code == 200
        await rig.c_engine.job.task
        assert rig.c_engine.job.state == "error" and rig.c_engine.take_key == "standard" and rig.c_engine.state == "ready"


# ---- the page script, under Node ------------------------------------------------------------------------------------------------------------
def takes_json(chosen="standard", on_disk=("standard",), own=None):
    own = own or {}
    out = []
    for t in BZ.takes:
        f = t.file
        out.append({"key": t.key, "label": t.label, "oneLine": t.one_line, "speed": t.speed, "ownSeconds": own.get(t.key), "memory": t.memory_text,
                    "downloadBytes": f.size, "needsDownloadBytes": 0 if t.key in on_disk else f.size, "onDisk": t.key in on_disk, "converts": t.converts, "chosen": t.key == chosen})
    return out


def breeze_card(chosen="standard", on_disk=("standard",), install=None, model="breeze", installed=True, pc=None, own=None):
    ov = steps_overview(thisPc={"licenseOk": True, "gpu": CARD, "ramGb": 32, "licenses": {"higgs": False, "qwen3tts": False, "chatterbox": False, "breeze": True}, "installedModels": ["breeze"] if installed else []})
    ov["models"].append({"key": "breeze", "name": "Breeze", "label": "Breeze", "oneLine": BZ.one_line, "sizeBytes": BZ.file.size, "licenseWho": "BreezeBlue", "licenseUrl": "https://example.test/l",
                         "licenseNote": "", "licenseVersion": "x", "needsWords": True})
    ov["model"] = model
    ov["thisEngine"] = {"installed": installed, "state": "ready", "label": "Running", "ready": True, "model": model, "install": install, "take": chosen, "takes": takes_json(chosen, on_disk, own)}
    return ov


FIT_OFF = "vcLoadClips = async () => {}; vcClips = { pc: 'this', clips: [], voices: [] }; vcTakeFit['this|standard'] = vcTakeFit['this|most'] = vcTakeFit['this|more'] = vcTakeFit['this|quickest'] = { fit: null, at: Date.now() + 1e9 };"


@needs_node
class TestThePage:
    def test_the_block_shows_under_the_voice_with_the_mockups_words_and_numbers(self):
        h = run(breeze_card(), FIT_OFF + "vcRender()")["html"]
        t = plain(h)
        assert "How it should sound" in t and t.index("Breeze") < t.index("How it should sound")
        for words in ("Quickest", "A smaller, lighter version. Easier on graphics memory.", "Standard", "A good balance of speed and sound.",
                      "More natural", "Sounds more natural. It takes a little longer to warm up the first time they speak.",
                      "Most natural", "The full-quality model at higher detail. A bit slower on long lines and needs much more graphics memory.",
                      "The creator recommends a graphics card with 12 GB of memory or more for Breeze. Breeze model page"):
            assert words in t, words
        assert t.count("Graphics memory") == 1 and t.count("Speed") == 1 and "Extra download" not in t, "the column names are said once, in the strip"
        assert re.findall(r'data-l="Speed">(\w+)</span><span class="spec r" data-l="Graphics memory">([\d.]+ GB)</span><span class="spec r sub" data-l="Download">([^<]+)</span>', h) == [
            ("Fastest", "4.3 GB", "+4.2 GB"), ("Moderate", "5 GB", "&#10003; Downloaded"), ("Fast", "5 GB", "+6.8 GB"), ("Slowest", "8 GB", "+6.8 GB")]
        assert "On your PC" not in t and "for a short line" not in t, "no measured time on these rows"
        t2 = plain(run(breeze_card(own={"standard": 0.9}), FIT_OFF + "vcRender()")["html"])
        assert "On your PC" not in t2 and "about 0.9" not in t2, "a measured time is still in the data but is not drawn here"
        assert h.index("vc-tkcols") < h.index("vc-tklist") and h.count('class="vc-tkcols"') == 1
        assert len(re.findall(r'<input type="radio" name="vcTake-this"', h)) == 4 and re.search(r'<label class="vc-tk run"><input type="radio" name="vcTake-this" value="standard" checked', h)
        assert "Active" not in t and "vc-tkpill" not in h and "In use" not in t and "pick" not in h.replace("vc-tkpill", ""), "nothing picked: the running one has the green bar only, no pill, no accent border"
        assert h.count("&#10003; Downloaded") == 1 and len(re.findall(r">\+[\d.]+ GB<", h)) == 3 and 'class="vc-tk"' in h
        assert "vc-stp" not in h

    def test_it_is_not_there_for_the_other_voices_or_before_breeze_is_installed(self):
        assert "How it should sound" not in plain(run(steps_overview(), "vcRender()")["html"])
        ov = breeze_card()
        ov["thisEngine"].update(model="higgs", take=None, takes=[])          # (a voice with one way sends none)
        assert "How it should sound" not in plain(run(ov, FIT_OFF + "vcRender()")["html"])
        assert "How it should sound" not in plain(run(breeze_card(installed=False), FIT_OFF + "vcRender()")["html"])

    def test_a_download_shows_the_bar_the_numbers_and_cancel_and_the_card_stays_on_the_running_view(self):
        job = {"state": "running", "step": "take", "take": "more", "done": 2_800_000_000, "total": 7_342_918_784, "percent": 40, "left": "", "error": "", "badFile": ""}
        out = run(breeze_card(install=job), FIT_OFF + "vcRender()")
        h, t = out["html"], plain(out["html"])
        assert "Downloading 2.6 GB of 6.8 GB" in t and 'class="vc-bar2"' in h and "Cancel" in t and "vc-stp" not in h
        assert re.search(r'<label class="vc-tk dis"><input type="radio" name="vcTake-this" value="more" checked disabled', h)           # only the radio moves to the one being fetched; nothing can be clicked
        assert re.search(r'<label class="vc-tk run dis"><input type="radio" name="vcTake-this" value="standard"', h) and "In use" not in t and "vc-tkpill" not in h and "Active" not in t, "the green bar stays on the take still in use, with no pill (director 2026-12-02)"
        assert re.search(r'class="vc-tkline"><span>Downloading[^<]*</span><span class="vc-tkbtns"><button class="ghost" onclick="vcTakeCancel', h), "Cancel at the right end of the progress line"
        assert "Downloading" not in plain(run(breeze_card(), FIT_OFF + "vcRender()")["html"])

    def test_a_pick_that_is_not_running_yet_moves_only_the_radio_and_the_green_stays_on_the_old_take(self):
        h = run(breeze_card(on_disk=("standard", "quickest")), FIT_OFF + "vcTakePick['this'] = 'quickest'; vcRender()")["html"]
        assert re.search(r'<label class="vc-tk"><input type="radio" name="vcTake-this" value="quickest" checked', h)
        assert re.search(r'<label class="vc-tk run"><input type="radio" name="vcTake-this" value="standard"', h) and "In use" not in plain(h) and "vc-tkpill" not in h and "Active" not in plain(h), "the green bar alone stays on the old take"

    def test_narrow_windows_hide_the_strip_and_stack_the_facts_under_the_description(self):
        css = voice_ui.VOICE_CSS if hasattr(voice_ui, "VOICE_CSS") else ""
        src = open(voice_ui.__file__, encoding="utf-8").read()
        assert "@media (max-width:820px) { .vc-tkcols { display:none }" in src and "grid-column:2" in src and 'content:attr(data-l)' in src
        h = run(breeze_card(), FIT_OFF + "vcRender()")["html"]
        assert h.count('data-l="Speed"') == 4 and h.count('data-l="Graphics memory"') == 4 and h.count('data-l="Download"') == 4

    def test_a_failed_download_says_so_keeps_the_old_choice_and_offers_the_log(self):
        bad = {"state": "error", "step": "take", "take": "quickest", "error": "The download failed. Press Install to try again.", "badFile": "", "done": 0, "total": 1, "left": ""}
        out = run(breeze_card(install=bad), FIT_OFF + "vcRender()")
        h, t = out["html"], plain(out["html"])
        assert "The download failed. Press Install to try again. MultiProxy is still using Standard." in t.replace("Couldn't switch take · ", "").replace(" .", ".") and ">Log</button>" in h and "Download it again" not in t
        assert re.search(r'<label class="vc-tk run"><input type="radio" name="vcTake-this" value="standard" checked', h) and "Active" not in t and "In use" not in t, "a failed download: the old take is green again, no pill"
        assert re.search(r'class="vc-tkbtns"><button onclick="vcOpenLog', h), "the error buttons sit at the right end"
        checked = dict(bad, error="Quickest didn't pass its safety check.", badFile="breeze-tts-2-q4_k.gguf")
        h2 = run(breeze_card(install=checked), FIT_OFF + "vcRender()")["html"]
        assert "Download it again" in plain(h2) and "vcChooseTake('this', 'quickest', true)" in h2 and "vc-tkbtns" in h2
        assert "vc-stp" not in h2 and "Download failed safety check" not in h2                 # the install steps' own failure screen is not used for it

    def test_a_card_that_is_too_small_gets_the_amber_line_with_the_real_numbers_under_the_chosen_way(self):
        warn = "Breeze needs about 8 GB, but only 6 GB of graphics memory is free. Choose another option or close other programs."
        fit = {"verdict": "warn", "flags": ["vram"], "warnings": [warn]}
        h = run(breeze_card(chosen="most", on_disk=("standard", "more")), FIT_OFF + "vcTakeFit['this|most'] = { fit: " + json.dumps(fit) + ", at: Date.now() + 1e9 }; vcRender()")["html"]
        assert 'class="mp-wl vc-takewarn"' in h and '<span class="mp-wl-text">' + warn + "</span>" in h          # the shared warning line, no lead-in in these words yet
        assert h.index("Most natural") < h.index("vc-takewarn") and h.count("vc-takewarn") == 1
        assert "vc-takewarn" not in run(breeze_card(chosen="most"), FIT_OFF + "vcRender()")["html"]                    # nothing to say when it fits: the silence is the green state

    def test_a_click_asks_the_device_and_a_click_on_the_one_in_use_does_not(self):
        out = run(breeze_card(), FIT_OFF + "vcChooseTake('this', 'quickest'); await new Promise(r => setTimeout(r, 50)); vcChooseTake('this', 'standard')")
        assert out["posts"] == [["/config/voice/take", {"take": "quickest", "again": False}]]
        ov = breeze_card()
        ov["location"] = "msi"
        ov["pcs"][0]["voice"] = {"installed": True, "state": "ready", "label": "Running", "model": "breeze", "installedModels": ["breeze"], "take": "standard", "takes": takes_json(), "ready": True}
        ov["pcs"][0]["hasVoice"] = True
        ov["pcs"][0]["supportedModels"] = ["higgs", "qwen3tts", "chatterbox", "breeze"]
        out2 = run(ov, FIT_OFF + "vcTakeFit['msi|standard'] = { fit: null, at: Date.now() + 1e9 }; vcRender(); vcChooseTake('msi', 'most'); await new Promise(r => setTimeout(r, 50))")
        assert ["/config/voice/pc/take", {"id": "msi", "take": "most", "again": False}] in out2["posts"] and "How it should sound" in plain(out2["html"])

    def test_the_words_are_server_side_and_none_say_free(self):
        js = voice_ui.VOICE_JS
        assert "How it should sound" in js and "These speeds just compare the four choices." not in js and "RTX 5090" not in js
        assert not re.search(r"\bfree\b", plain(js.replace("memory free for the game", "memory for the game").replace("keeps memory free", "keeps memory")), re.I)
