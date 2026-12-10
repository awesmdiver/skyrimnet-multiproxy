"""The Other devices page never shows a guessed voice (2026-11-19): a device's voice row is named from what the device itself reported, never from a default ("Higgs voice")
while the Voice tab's list has not loaded; a device that has not answered yet shows its remembered voice muted with no buttons, or a plain "Checking ..." line."""
import json

import pytest

import voice_ui
from tests.test_other_pcs_screen import NODE, S2, draw, prog, report, server, text

pytestmark = pytest.mark.skipif(NODE is None, reason="Node isn't installed")

_J = voice_ui.VOICE_JS
VC = ("let vcOv = null;\nfunction vcModels() { return (vcOv && vcOv.models) || []; }\nfunction vcMN(k) { return 'Higgs voice'; }\n"
      "function vcMbGb(mb) { return (mb / 1024).toFixed(1); }\n" + _J[_J.index("function vcPcVoiceName"):_J.index("async function vcPcAct")])


def voice_rep(model="breeze", name="Breeze", state="ready"):
    rep = report([prog("ollama", "Ollama", "0.12.3")])
    rep["voice"] = {"installed": True, "state": state, "label": "Ready", "model": model, "modelName": name, "gpuMemoryMb": 6553}
    return rep


def test_the_row_is_named_from_the_devices_own_report_not_a_default():
    h = draw([server("MSI", voice_rep())], opened=["MSI"], extra=VC)["body"]
    t = text(h)
    assert "Breeze ready · 6.4 GB" in t and "Shut down" in t and "Shut down Breeze" not in t and "Higgs" not in t


def test_a_report_with_no_name_says_voice_never_higgs():
    rep = voice_rep()
    del rep["voice"]["modelName"]
    t = text(draw([server("MSI", rep)], opened=["MSI"], extra=VC)["body"])
    assert "Higgs" not in t and "Voice ready" in t


def test_the_voice_tabs_list_wins_when_it_is_loaded():
    t = text(draw([server("MSI", voice_rep())], opened=["MSI"], extra=VC + "vcOv = { models: [{ key: 'breeze', name: 'Breeze voice' }] };")["body"])
    assert "Breeze voice ready" in t


def test_before_the_device_answers_its_remembered_voice_shows_muted_without_buttons():
    s = server("MSI", None, online=None)
    s["lastKnownVoice"] = {"name": "Breeze"}
    h = draw([s], opened=["MSI"], extra=VC)["body"]
    t = text(h)
    assert "Breeze last known" in t and "Waiting for MSI" in t and "<button" not in h.split("Breeze")[1].split("Waiting for")[0] and "Higgs" not in t


def test_nothing_remembered_shows_a_plain_checking_line():
    t = text(draw([server("MSI", None, online=None)], opened=["MSI"], extra=VC)["body"])
    assert "Checking MSI…" in t and "Higgs" not in t and "Breeze" not in t


def test_a_live_report_replaces_the_remembered_row():
    s = server("MSI", voice_rep("qwen3_tts", "Qwen3-TTS"))
    s["lastKnownVoice"] = {"name": "Breeze"}
    t = text(draw([s], opened=["MSI"], extra=VC)["body"])
    assert "Qwen3-TTS ready" in t and "last known" not in t and "Breeze" not in t


def test_the_server_sends_the_remembered_voice_only_before_a_report(monkeypatch):
    import multiproxy

    class R:
        id, kind, report = "msi", "courier", None
    monkeypatch.setattr(multiproxy, "_load_config", lambda: {"voice_last_known": {"msi": {"model": "breeze"}}})
    assert multiproxy._last_known_voice(R)["name"] == "Breeze"
    R.report = {"voice": {}}
    assert multiproxy._last_known_voice(R) is None
    R.report = None
    monkeypatch.setattr(multiproxy, "_load_config", lambda: {})
    assert multiproxy._last_known_voice(R) is None
