"""The mod warning's Open button shows the mod zip selected in Explorer, even when its path has a space (the director's test38 opened Documents)."""
import sys

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="the Explorer /select call is Windows only")


@pytest.fixture
def calls(proxy_module, monkeypatch):
    got = {"popen": [], "startfile": []}
    monkeypatch.setattr(proxy_module.hidden_process, "popen", lambda cmd, *a, **k: got["popen"].append(cmd))
    monkeypatch.setattr(proxy_module.os, "startfile", lambda p, *a, **k: got["startfile"].append(p), raising=False)
    return got


def test_a_path_with_a_space_quotes_the_path_not_the_switch(proxy_module, calls, tmp_path):
    folder = tmp_path / "SkyrimNet MultiProxy" / "mod"
    folder.mkdir(parents=True)
    zip_ = folder / "SkyrimNetMultiProxy.zip"
    zip_.write_bytes(b"PK")
    proxy_module._open_in_file_manager(str(folder), str(zip_).replace("\\", "/"))
    assert calls["popen"] == [f'explorer /select,"{zip_}"'], "one command line, the switch bare and the backslashed path in quotes"
    assert calls["startfile"] == []


def test_a_missing_file_opens_its_folder_never_documents(proxy_module, calls, tmp_path):
    folder = tmp_path / "Some Folder"
    folder.mkdir()
    proxy_module._open_in_file_manager(str(folder), str(folder / "gone.zip"))
    assert calls["popen"] == [] and calls["startfile"] == [str(folder)]


def test_the_mod_route_selects_the_zip(proxy_module, calls, test_client, monkeypatch, tmp_path):
    zip_ = tmp_path / "With Space" / "SkyrimNetMultiProxy.zip"
    zip_.parent.mkdir()
    zip_.write_bytes(b"PK")
    monkeypatch.setattr(proxy_module, "_mod_package_path", lambda: str(zip_))
    assert test_client.post("/config/settings/open-folder", json={"what": "mod"}).json() == {"status": "opened"}
    assert calls["popen"] == [f'explorer /select,"{zip_}"']
