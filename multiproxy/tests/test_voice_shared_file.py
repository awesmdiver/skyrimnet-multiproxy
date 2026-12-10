"""A file two voices use (Breeze and Qwen3 TTS share the model that works out a clip's words). A tester's second PC refused it with "License not synced yet" although the
Breeze license was accepted: it also asked for the Qwen3 TTS one. Also: removing one voice, the kept downloads list and "Download it again" with a shared file."""
import pytest

import models_tab
import voice_courier
import voice_downloads
from tests.test_voice_courier import PC, install, rig, until      # noqa: F401  (`rig` is a fixture)
from tests.test_voice_takes import fake_takes

VOICES = ("breeze", "qwen3tts")


def share(rg):
    """Stand-in files on both devices, with ONE words model for Breeze and Qwen3 TTS (as the real catalog has; the other tests give each voice its own)."""
    from dataclasses import replace
    for engine in (rg.c_engine, rg.g_engine):
        fake_takes(engine, rg.src)
        engine.catalog["qwen3tts"] = replace(engine.catalog["qwen3tts"], companion=engine.catalog["breeze"].companion)
        engine._apply_model(engine.model_key)
    return rg.c_engine.catalog["breeze"].companion


def sent(spec):
    return {"file": spec.name, "size": spec.size, "sha256": spec.sha256}


def test_the_real_catalog_shares_the_words_model():
    import voice_engine as ve
    assert ve.VOICE_MODELS["breeze"].companion == ve.VOICE_MODELS["qwen3tts"].companion is not None


@pytest.mark.asyncio
class TestTheLicense:
    @pytest.mark.parametrize("accepted,other", [VOICES, VOICES[::-1]])
    async def test_the_shared_file_needs_only_one_of_its_voices_licenses(self, rig, accepted, other):
        shared = share(rig)
        assert (await rig.client.post("/config/voice/pc/license", json={"id": PC, "model": accepted})).status_code == 200
        voice = rig.courier.voice
        assert voice.resolve_voice_dest(sent(shared)).name == shared.name
        assert voice.resolve_voice_dest(sent(rig.c_engine.catalog[accepted].file))
        for spec in rig.c_engine.catalog[other].model_files() + rig.c_engine.catalog[other].licence_files:      # a file only one voice uses still needs that voice's license
            with pytest.raises(Exception) as e:
                voice.resolve_voice_dest(sent(spec))
            assert voice_courier.LICENSE_REQUIRED in str(getattr(e.value, "message", e.value))

    async def test_nothing_is_taken_with_no_license(self, rig):
        shared = share(rig)
        for spec in (shared, rig.c_engine.catalog["breeze"].file, rig.c_engine.catalog["qwen3tts"].file):
            with pytest.raises(Exception):
                rig.courier.voice.resolve_voice_dest(sent(spec))

    @pytest.mark.parametrize("model", VOICES)
    async def test_the_whole_setup_on_a_second_pc_with_only_that_voices_license(self, rig, model):
        shared = share(rig)
        job, _ = await install(rig, model=model)
        assert job["state"] == "done", job
        eng = rig.c_engine
        assert eng.installed() and eng.model_key == model
        for spec in (eng.model, shared) + eng.catalog[model].licence_files:
            assert (eng.models_dir / spec.name).is_file(), spec.name
        assert [k for k in VOICES if rig.courier.voice.license_ok(k)] == [model]


@pytest.mark.asyncio
class TestRemoving:
    @pytest.mark.parametrize("gone,stays", [VOICES, VOICES[::-1]])
    async def test_on_a_second_pc_the_other_voice_keeps_the_shared_file(self, rig, gone, stays):
        shared = share(rig)
        for model in VOICES:
            assert (await install(rig, model=model))[0]["state"] == "done"
        r = await rig.client.post("/config/voice/pc/uninstall", json={"id": PC, "model": gone})
        assert r.status_code == 200, r.text
        assert await until(lambda: gone not in rig.c_engine.installed_models())
        assert stays in rig.c_engine.installed_models() and (rig.c_engine.models_dir / shared.name).is_file()

    async def test_delete_files_for_a_voice_that_is_not_installed_keeps_the_installed_voices_file(self, rig):
        shared = share(rig)
        await rig.g_engine.select_model("qwen3tts")
        rig.g_engine.start_install(voice_downloads.FolderSource(rig.src))          # (the route would download for real)
        assert await until(lambda: rig.g_engine.job and rig.g_engine.job.state != "running")
        assert rig.g_engine.installed_models() == ["qwen3tts"] and rig.g_engine.store.has(shared)
        r = await rig.client.post("/config/voice/uninstall", json={"model": "breeze", "deleteFiles": True})
        assert r.status_code == 200, r.text
        assert rig.g_engine.store.has(shared) and (rig.g_engine.models_dir / shared.name).is_file()


@pytest.mark.asyncio
class TestDownloadItAgain:
    async def test_it_sets_up_the_voice_that_device_was_getting(self, rig):
        shared = share(rig)
        assert (await install(rig, model="breeze"))[0]["state"] == "done"
        assert rig.g_engine.model_key == "higgs"                       # this device runs another voice, and Breeze's license was accepted for that device only
        rig.c_engine.store.discard(shared.name)                        # as after a failed check: that device does not have it, and this device's copy is suspect
        r = await rig.client.post("/config/voice/redownload", json={"pc": PC, "file": shared.name})
        assert r.status_code == 200, r.text
        assert r.json()["model"] == "breeze"
        assert await until(lambda: rig.handles.remote.jobs[PC].state != "running")
        assert rig.handles.remote.jobs[PC].state == "done" and rig.g_engine.store.has(shared) and rig.c_engine.store.has(shared)


# ---- the Models tab's kept downloads ---------------------------------------------------------------------------------------------
FILES = {"breeze.gguf": 50, "qwen.gguf": 30, "words.gguf": 13}


def rows(files, installed=()):
    voices = [{"key": k, "name": k, "names": [own, "words.gguf"], "installed": k in installed} for k, own in (("breeze", "breeze.gguf"), ("qwen3tts", "qwen.gguf"))]
    return models_tab.download_rows(files, [], voices, [])


class TestKeptDownloads:
    def test_one_kept_voice_holds_the_shared_file_and_the_other_gets_no_row(self):
        got = rows({"breeze.gguf": 50, "words.gguf": 13})
        assert [(r["id"], r["sizeBytes"]) for r in got] == [("voice:breeze", 63)]

    def test_two_kept_voices_count_it_once_and_neither_deletes_it(self):
        got = rows(FILES)
        assert sum(r["sizeBytes"] for r in got) == 93
        assert [r["names"] for r in got if r["kind"] == "kept-dl"] == [["breeze.gguf"], ["qwen.gguf"]]
        models, section = models_tab.split_downloads(got, None)
        assert [r["names"] for r in section["rows"]] == [["words.gguf"]] and section["unusedNames"] == []

    def test_left_on_its_own_it_is_shown_and_is_not_called_unused(self):
        models, section = models_tab.split_downloads(rows({"words.gguf": 13}), None)
        assert models == [] and [r["names"] for r in section["rows"]] == [["words.gguf"]] and section["unusedNames"] == []

    def test_an_installed_voice_keeps_it_out_of_the_other_voices_row(self):
        got = rows(FILES, installed=("breeze",))
        assert [(r["id"], r["names"]) for r in got] == [("voice:qwen3tts", ["qwen.gguf"])]
