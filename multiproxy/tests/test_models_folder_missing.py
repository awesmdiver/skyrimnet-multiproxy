"""A models folder that is gone (deleted, or on a drive that isn't there) no longer crashes a download with a raw 500 (2026-11-20).

From a player's log: the engine download failed 13 times with "[WinError 3] The system cannot find the path specified"."""
import shutil
import string
import time

import pytest

import local_models as lm
from tests.test_local_models import store, svc  # noqa: F401  (fixtures)

pytestmark = pytest.mark.asyncio


def _absent_drive_folder() -> str:
    import os
    if os.name != "nt":
        return "/proc/definitely/not/here/models"           # nothing can be made under /proc
    used = {d for d in string.ascii_uppercase if os.path.exists(f"{d}:\\")}
    free = [d for d in string.ascii_uppercase[::-1] if d not in used][0]
    return f"{free}:\\gone\\models"


def _point_at(svc, folder: str):
    svc._update(folder=folder)


async def test_a_deleted_folder_is_made_again_and_the_engine_download_starts(svc, tmp_path, monkeypatch):
    svc.set_folder(str(tmp_path / "m"))
    shutil.rmtree(tmp_path / "m")
    monkeypatch.setattr(lm.shutil, "disk_usage", lambda p: type("U", (), {"free": 10**12})())
    monkeypatch.setattr(lm, "platform_supported", lambda: True)

    async def fake(session, url, dest, size, sha, on_bytes):
        return None
    monkeypatch.setattr(lm, "download_file", fake)
    kind = next(iter(lm.engine_files_table()))
    job = svc.download_engine(kind)
    assert (tmp_path / "m").is_dir() and job.key == "engine"
    job.task.cancel()


async def test_free_space_is_measured_on_the_nearest_folder_that_exists(svc, tmp_path, monkeypatch):
    svc.set_folder(str(tmp_path / "m"))
    shutil.rmtree(tmp_path / "m")
    seen = []

    def usage(p):
        seen.append(p)
        if not p.exists():
            raise FileNotFoundError(3, "The system cannot find the path specified")
        return type("U", (), {"free": 10**12})()
    monkeypatch.setattr(lm.shutil, "disk_usage", usage)
    monkeypatch.setattr(lm.Path, "mkdir", lambda self, *a, **k: (_ for _ in ()).throw(OSError(3, "no")) if False else None)    # (leave the folder missing: only the probe walk is checked)
    svc._check_space(1000)
    assert all(p.exists() for p in seen[-1:]), seen


async def test_a_missing_drive_gets_one_plain_sentence_not_a_server_error(svc, store, monkeypatch):
    folder = _absent_drive_folder()
    _point_at(svc, folder)
    monkeypatch.setattr(lm, "platform_supported", lambda: True)
    kind = next(iter(lm.engine_files_table()))
    with pytest.raises(lm.LocalModelError) as e:
        svc.download_engine(kind)
    assert e.value.status == 400
    assert e.value.message == f"Models folder not found · Couldn't find `{folder}`. Pick another folder in the **Local device** tab."
    assert "WinError" not in e.value.message
    with pytest.raises(lm.LocalModelError) as e2:
        svc.download_model("tiny-model")
    assert "Models folder not found" in e2.value.message


def test_the_route_answers_a_missing_drive_with_the_sentence(proxy_module, test_client, monkeypatch, tmp_path):
    folder = _absent_drive_folder()
    monkeypatch.setattr(proxy_module.local_svc, "_cfg", lambda: {"folder": folder})
    monkeypatch.setattr(lm, "platform_supported", lambda: True)
    kind = next(iter(lm.engine_files_table()))
    r = test_client.post("/config/local-models/engine/download", json={"kind": kind})
    assert r.status_code == 400 and "Models folder not found" in r.text and "WinError" not in r.text


# ---- the dashboard pages with the folders gone: each request answers fast ------------------------------------------------------------------------
PAGES = ["/config/local-models", "/config/local-models/speeds", "/config/local-models/memory", "/config/local-models/room", "/config/local-models/settings",
         "/config/local-models/provider", "/config/settings", "/config/voice/speaking-rate"]


def test_every_dashboard_page_loads_fast_with_the_folders_missing(proxy_module, test_client, monkeypatch):
    folder = _absent_drive_folder()
    monkeypatch.setattr(proxy_module.local_svc, "_cfg", lambda: {"folder": folder})
    slow = []
    for path in PAGES:
        t = time.monotonic()
        r = test_client.get(path)
        took = time.monotonic() - t
        assert r.status_code < 500, (path, r.status_code, r.text[:200])
        if took > 2:
            slow.append((path, round(took, 1)))
    assert not slow, slow
