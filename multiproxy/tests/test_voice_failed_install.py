"""A failed voice install says so on the same page: the red line, why it failed when that is known, and a Log button for the device the install was for (2026-10-07).

Page tests run the real script under Node (like test_voice_steps.py); engine tests use the fake engine program.
"""
import json
import os
import subprocess
import tempfile

import pytest

import program_uninstall
import voice_engine as ve
import voice_ui
from local_models import LocalModelError
from tests.test_voice_steps import HARNESS, NODE, needs_node, overview, plain
from tests.test_voice_engine import wait_job
from tests.voice_helpers import make_engine
from voice_downloads import FolderSource

RED = "Something went wrong while installing Qwen3-TTS voice. Its log has the details."
REASON = "a file the voice needs was still in use by another program."


def page(ov, tail):
    fetch = ("global.fetched = []; global.fetch = async url => { fetched.push(url); return { ok: true, json: async () => ({ log: 'line one' }) }; };\n")
    src = HARNESS + "function ucInline() { return { text: '', btn: '' }; }          // (the Other devices tab's help, a different script of the same page)\n" + fetch + f"const OV = {json.dumps(ov)};\n" + voice_ui.VOICE_JS + "\n" + (
        "vcLoadClips = async () => {}; vcOv = OV; vcOv.model = 'qwen3tts';\n"
        "(async () => { " + tail + "; console.log(JSON.stringify({ html: el('vcBody').innerHTML, modal: el('vcModalBox').innerHTML, fetched, posts })); })();")
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(src)
        path = f.name
    try:
        out = subprocess.run([NODE, path], capture_output=True, timeout=30)
    finally:
        os.unlink(path)
    assert out.returncode == 0, out.stderr.decode("utf-8", "replace")
    return json.loads(out.stdout.decode("utf-8"))


def failed_on_msi(reason=REASON):
    o = overview()
    o["pcs"][0]["name"] = "MSI"
    o["pcs"][0]["voice"] = {"installed": False, "state": "not_installed", "install": {"state": "error", "error": RED, "reason": reason}}
    o["location"] = "msi"
    return o


def failed_here(reason=REASON):
    o = overview()
    o["thisEngine"]["install"] = {"state": "error", "error": RED, "reason": reason}
    return o


@needs_node
@pytest.mark.parametrize("tail", ["vcModelPick.this = vcModelPick.msi = 'qwen3tts'; vcRender()", "vcModelPick.this = vcModelPick.msi = 'qwen3tts'; vcPaused['msi'] = true; vcRender()"], ids=["setup step", "download step"])
def test_a_failed_install_on_a_courier_device_shows_the_line_the_reason_and_the_log_button(tail):
    r = page(failed_on_msi(), tail)
    t = plain(r["html"])
    assert RED in t
    assert "Qwen3-TTS voice didn't finish installing on MSI: " + REASON in t.replace(" :", ":") and "Install didn't finish" in t
    assert ">Log</button>" in r["html"]


@needs_node
def test_the_log_button_opens_that_devices_log_and_the_window_names_it():
    r = page(failed_on_msi(), "vcRender(); await vcOpenLog('msi')")
    assert r["fetched"] == ["/config/voice/pc-log?id=msi"]
    assert "Voice log on MSI" in r["modal"] and "line one" in r["modal"]
    r = page(failed_here(), "vcRender(); await vcOpenLog('this')")
    assert r["fetched"] == ["/config/voice/log"] and "Voice log on this device" in r["modal"]


@needs_node
def test_a_failed_install_on_this_device_has_the_button_and_the_button_is_wired_to_this_devices_log():
    r = page(failed_here(), "vcModelPick.this = vcModelPick.msi = 'qwen3tts'; vcRender()")
    assert RED in plain(r["html"]) and "didn't finish installing on this device: " + REASON in plain(r["html"]).replace(" :", ":")
    assert "vcOpenLog(&#39;this&#39;)" in r["html"] or "vcOpenLog('this')" in r["html"]


@needs_node
def test_no_known_reason_still_gets_the_line_and_the_button_but_no_made_up_sentence():
    r = page(failed_on_msi(reason=""), "vcModelPick.this = vcModelPick.msi = 'qwen3tts'; vcRender()")
    t = plain(r["html"])
    assert RED in t and "didn't finish installing" not in t and ">Log</button>" in r["html"]


@needs_node
def test_the_install_step_while_running_has_no_failed_line():
    o = failed_on_msi()
    o["pcs"][0]["job"] = {"state": "running", "stage": "installing", "done": 1, "total": 2, "speed_bps": 0, "message": ""}
    r = page(o, "vcRender()")
    assert RED not in plain(r["html"])


# ---- the engine side ----
def test_the_reason_is_plain_never_raw_text():
    assert ve.plain_install_reason(PermissionError(13, "Permission denied", "E:\\x\\ggml-base.dll")) == REASON
    assert ve.plain_install_reason(OSError(28, "No space left on device")) == "there wasn't enough free space on the drive."
    assert ve.plain_install_reason(ValueError("boom")) == ""
    for e in (PermissionError(13, "x", "E:\\secret\\a.dll"), OSError(28, "x")):
        assert "E:" not in ve.plain_install_reason(e) and "Errno" not in ve.plain_install_reason(e)


@pytest.mark.asyncio
async def test_a_file_that_will_not_go_stops_the_install_with_a_plain_sentence_and_the_reason_is_sent(tmp_path, monkeypatch):
    engine, src, store = make_engine(tmp_path)
    (engine.engine_dir).mkdir(parents=True)
    (engine.engine_dir / "ggml-base.dll").write_bytes(b"x")
    monkeypatch.setattr(program_uninstall, "remove_tree", lambda d, *a, **k: (0, [str(d / "ggml-base.dll")]))
    try:
        engine.start_install(FolderSource(src))
        job = await wait_job(engine)
        assert job.state == "error" and job.error == ve.STILL_RUNNING
        assert "ggml" not in job.error and "E:" not in job.error
    finally:
        await engine.close()


@pytest.mark.asyncio
async def test_a_permission_denied_during_the_install_ends_as_the_plain_still_running_sentence(tmp_path, monkeypatch):
    engine, src, store = make_engine(tmp_path)

    async def boom(*a, **k):
        raise PermissionError(13, "Permission denied", "E:\\LM Models\\voice\\engine\\ggml-base.dll")
    monkeypatch.setattr(engine, "_clear_engine_folder", boom)
    (engine.engine_dir).mkdir(parents=True)
    try:
        engine.start_install(FolderSource(src))
        job = await wait_job(engine)
        j = job.to_json()
        assert j["state"] == "error" and j["error"] == ve.STILL_RUNNING and j["reason"] == REASON
        assert "ggml" not in json.dumps(j)
    finally:
        await engine.close()


def test_a_remote_install_carries_the_devices_reason():
    import voice_remote
    j = voice_remote.RemoteInstall("msi", "gaming-pc")
    j.reason = REASON
    assert j.to_json()["reason"] == REASON
