"""Delete all unused keeps what is still used (2026-12-07). The Models tab knew only a voice's first model file and its companion, so Breeze's other "How it should sound" files,
its license and notice, the speech to text models and the engine files for another device showed as "Not used by anything". Driven through the program's own list with the real
catalog; the kept files are tiny stand-ins in a scratch folder. No engine and no model is run."""
import json

import pytest

import decision_courier
import models_tab
import stt_local
import voice_breezecpp
import voice_engine as ve
from voice_downloads import DownloadStore

BREEZE = ve.VOICE_MODELS["breeze"]
WAYS = [f.name for f in BREEZE.model_files()]
PAPERS = [f.name for f in BREEZE.licence_files]


@pytest.fixture
def tab(proxy_module, monkeypatch, tmp_path):
    """The program's Models tab over a scratch downloads folder: `keep(names)` puts files there, `installed(voices)` says which voices are installed."""
    kept = tmp_path / "kept"
    kept.mkdir()
    store = DownloadStore(lambda: kept)
    monkeypatch.setattr(proxy_module.voice_handles, "store", store)
    engine = proxy_module.voice_handles.engine

    class Tab:
        pm, folder = proxy_module, kept

        def keep(self, *names):
            for n in names:
                (kept / n).write_bytes(b"x" * 10)
            (kept / "index.json").write_text(json.dumps({n: {"size": 10, "sha256": "", "url": "", "kept": 1} for n in names}), encoding="utf-8")

        def installed(self, *voices):
            monkeypatch.setattr(engine, "installed_models", lambda: list(voices))

        def read(self):
            rows = proxy_module._models_tab_downloads(proxy_module.decision_handles.engine, engine)
            return models_tab.split_downloads(rows, None)

    return Tab()


def test_every_file_of_an_installed_voice_is_not_unused(tab):
    assert len(WAYS) == 3 and len(PAPERS) == 2
    tab.installed("breeze")
    tab.keep(*WAYS, *PAPERS, BREEZE.companion.name)
    models, section = tab.read()
    assert models == [] and section["rows"] == [] and section["unusedNames"] == []


def test_a_removed_voice_with_kept_model_files_keeps_its_license_and_notice_in_its_own_row(tab):
    tab.installed()
    tab.keep(WAYS[1], *PAPERS)                                        # only another way's file is left
    models, section = tab.read()
    assert [(r["id"], sorted(r["names"])) for r in models] == [("voice:breeze", sorted([WAYS[1], *PAPERS]))] and section["unusedNames"] == []


def test_a_license_and_notice_with_no_model_file_left_are_offered_for_deletion(tab):
    tab.installed()
    tab.keep(*PAPERS, BREEZE.companion.name)                          # (the shared words model alone does not make Breeze a kept voice)
    models, section = tab.read()
    assert models == [] and sorted(section["unusedNames"]) == sorted(PAPERS)


@pytest.mark.parametrize("name", [m.file.name for m in stt_local.MODELS.values()] + [voice_breezecpp.PINS["zip"].name] + [sorted(decision_courier.every_engine_spec())[0]])
def test_speech_to_text_the_second_breeze_engine_and_engine_files_for_another_device_are_not_unused(tab, name):
    tab.installed()
    tab.keep(name)
    models, section = tab.read()
    assert models == [] and [(r["names"], r["note"]) for r in section["rows"]] == [([name], models_tab.NOTE_CACHED)] and section["unusedNames"] == []


def test_the_other_voices_and_the_decision_models_are_all_claimed(tab):
    names = {f.name for vm in ve.VOICE_MODELS.values() for f in vm.model_files() + vm.extra_files()}
    names |= {f.name for m in tab.pm.decision_handles.engine.models.values() for f in m.files()}
    names |= {f.name for b in tab.pm.voice_handles.engine.builds.values() for f in b.files}
    tab.installed()
    tab.keep(*names)
    assert tab.read()[1]["unusedNames"] == []


def test_delete_all_unused_removes_only_what_nothing_uses(tab, test_client):
    tab.installed("breeze")
    old = ["llama-b1000-bin-win-cpu-x64.zip", "audiocpp-old-build.zip"]
    stt = stt_local.MODELS["moonshine"].file.name
    tab.keep(*WAYS, *PAPERS, stt, *old)
    assert test_client.post("/config/models-tab/delete-unused-downloads", json={}).status_code == 200
    assert sorted(p.name for p in tab.folder.iterdir() if p.name != "index.json") == sorted([*WAYS, *PAPERS, stt])


def test_an_installed_voices_row_counts_every_way_that_is_here(tab, monkeypatch, tmp_path):
    engine = tab.pm.voice_handles.engine
    folder = tmp_path / "voice"
    monkeypatch.setattr(engine, "_folder_fn", lambda: folder)
    (folder / "models").mkdir(parents=True)
    assert tab.pm._voice_size_here(engine, "breeze") == 0
    for f in BREEZE.model_files()[:2] + BREEZE.licence_files:
        (folder / "models" / f.name).write_bytes(b"x")
    assert tab.pm._voice_size_here(engine, "breeze") == sum(f.size for f in BREEZE.model_files()[:2] + BREEZE.licence_files)
