"""Whether SkyrimNet speaks through MultiProxy or with its own engine (2026-11-24): the reader (stand-in config folders), the Overview voice row, and the Quick Switch Voice row."""
import os

import skyrimnet_voice_use as svu
from tests.test_overview import needs_node, base, rows
from tests.test_quick_switch_card import card, data

PORT = 8000
VOICE = {"state": "ready", "label": "Running", "pc": "", "installed": True}


def folder(tmp_path, engine=None, files=None, stt=None):
    cfg = tmp_path / "config"
    cfg.mkdir()
    if engine is not None:
        (cfg / "SkyrimNet.yaml").write_text(f"tts:\n  engine: {engine}\n  other: 1\n", encoding="utf-8")
    for name, text in (files or {}).items():
        (cfg / name).write_text(text, encoding="utf-8")
    if stt is not None:
        (cfg / "STT.yaml").write_text(stt, encoding="utf-8")
    return str(tmp_path)


def test_an_engine_of_its_own_is_own_and_named(tmp_path):
    f = folder(tmp_path, "chatterbox", {"Chatterbox.yaml": "endpoint: http://localhost:7860\n"})
    assert svu.read(f, PORT)["voice"] == {"use": "own", "engine": "Chatterbox"}


def test_a_cloud_engine_and_a_built_in_engine_are_own(tmp_path):
    f = folder(tmp_path, "elevenlabs", {"ElevenLabs.yaml": "endpoint: https://api.elevenlabs.io\nkey: SECRET\n"})
    assert svu.read(f, PORT)["voice"] == {"use": "own", "engine": "ElevenLabs"}


def test_an_engine_pointed_at_multiproxy_is_multiproxy(tmp_path):
    f = folder(tmp_path, "higgs", {"Higgs.yaml": "endpoint: http://127.0.0.1:8000\n"})
    assert svu.read(f, PORT)["voice"]["use"] == "multiproxy"
    (tmp_path / "b").mkdir()
    f2 = folder(tmp_path / "b", "openai_compatible", {"OpenAICompatibleTTS.yaml": "endpoint: http://localhost:8000/\n"})
    assert svu.read(f2, PORT)["voice"]["use"] == "multiproxy"


def test_the_same_engine_on_another_port_or_pc_is_own(tmp_path):
    f = folder(tmp_path, "higgs", {"Higgs.yaml": "endpoint: http://127.0.0.1:8001\n"})
    assert svu.read(f, PORT)["voice"]["use"] == "own"
    (tmp_path / "config" / "Higgs.yaml").write_text("endpoint: http://192.168.1.5:8000\n", encoding="utf-8")
    assert svu.read(f, PORT)["voice"]["use"] == "own"


def test_unreadable_gives_none(tmp_path):
    assert svu.read(None, PORT)["voice"]["use"] is None
    assert svu.read(str(tmp_path / "missing"), PORT)["voice"]["use"] is None
    f = folder(tmp_path, "mystery")                      # an engine with no file of its own: never guessed
    assert svu.read(f, PORT)["voice"]["use"] is None
    (tmp_path / "config" / "Mystery.yaml").write_text(":\n  - [broken", encoding="utf-8")
    assert svu.read(f, PORT)["voice"]["use"] is None


def test_listening(tmp_path):
    ours = "backend: external_whisper\nexternal_whisper:\n  api_endpoint: http://127.0.0.1:8000/v1/audio/transcriptions\n"
    f = folder(tmp_path, None, stt=ours)
    assert svu.read(f, PORT)["listening"]["use"] == "multiproxy"
    (tmp_path / "config" / "STT.yaml").write_text("backend: whisper\n", encoding="utf-8")
    assert svu.read(f, PORT)["listening"] == {"use": "own", "engine": "Whisper"}


def test_the_words():
    assert svu.own_voice_words("Chatterbox") == "SkyrimNet voice active (Chatterbox)"
    assert svu.own_voice_words(None) == "SkyrimNet voice active"


# ---- the Overview voice row ----
def test_the_overview_row_goes_grey_and_says_so_when_skyrimnet_uses_its_own():
    r = rows(base(voice=VOICE, skyrimnet_voice={"use": "own", "engine": "Chatterbox"}))["Voice"]
    assert r["level"] == "off" and r["word"] == "SkyrimNet voice active (Chatterbox)" and r["inUse"] is False and r["action"], "Start and Shut down stay"
    r2 = rows(base(voice=VOICE, skyrimnet_voice={"use": "own", "engine": None}))["Voice"]
    assert r2["word"] == "SkyrimNet voice active"


def test_the_overview_row_is_as_before_when_multiproxy_is_used_or_it_cannot_be_known():
    for sv in ({"use": "multiproxy", "engine": "Higgs"}, {"use": None, "engine": None}, None):
        r = rows(base(voice=VOICE, skyrimnet_voice=sv))["Voice"]
        assert r["level"] == "ok" and r["word"] == "Running" and r["inUse"] is True and not r.get("own")


def test_a_stopped_voice_keeps_its_own_word():
    r = rows(base(voice={"state": "stopped", "label": "", "pc": "", "installed": True}, skyrimnet_voice={"use": "own", "engine": "Chatterbox"}))["Voice"]
    assert r["word"] == "Stopped"


# ---- the Quick Switch Voice row ----
@needs_node
def test_the_quick_switch_voice_row_says_so_with_a_grey_dot():
    own = "SkyrimNet voice active (Chatterbox)"
    h = card(data([]), "global.ovShape = r => r;\n", {"v2": {"models": [{"key": "voice", "location": "This device", "own": own}], "tasks": []}})
    assert f'<span class="qs-static"><span class="ov-dot off" aria-hidden="true"></span>{own}</span>' in h and "Managed locally" not in h
    plain = card(data([]), "global.ovShape = r => r;\n", {"v2": {"models": [{"key": "voice", "location": "This device", "own": None}], "tasks": []}})
    assert '<span class="qs-static">Managed locally</span>' in plain
