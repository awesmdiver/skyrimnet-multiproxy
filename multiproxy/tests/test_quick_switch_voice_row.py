"""Quick Switch's Voice row follows the voice that is really chosen and running, wherever it runs (here: Breeze on another device, not this PC's own model). Stand-ins only."""
import asyncio
from types import SimpleNamespace

import voice_service as vs


class FakeRemote:
    """Stands in for the voice's remote side: what a device last said about its voice, and the Voice tab's own action call."""

    def __init__(self, voice, reachable=True, label="MSI"):
        self.voice, self.reachable, self.label, self.acted = voice, reachable, label, []

    def device_voice(self, pc):
        return {"label": self.label, "reachable": self.reachable, "voice": dict(self.voice)}

    async def act(self, pc, action, body=None):
        self.acted.append((pc, action, body))
        return {}


BREEZE_ON_MSI = {"model": "breeze", "modelName": "Breeze", "state": "ready", "installed": True, "installedModels": ["breeze", "qwen3tts"], "supportedModels": ["higgs", "breeze", "qwen3tts", "voxcpm2"]}


def put_on(proxy_module, monkeypatch, voice, location="MSI", **kw):
    cfg = proxy_module._load_config()
    cfg["voice_location"] = location
    proxy_module._save_config(cfg)
    fake = FakeRemote(voice, **kw)
    monkeypatch.setattr(proxy_module.voice_handles, "remote", fake, raising=False)
    return fake


def test_the_row_shows_the_model_the_other_device_really_runs_not_this_pcs_own(proxy_module, monkeypatch):
    put_on(proxy_module, monkeypatch, BREEZE_ON_MSI)
    eng = proxy_module.voice_handles.engine
    monkeypatch.setattr(eng, "model_key", "higgs")                                                       # this PC's own voice is made different from the device's, whatever the real PC has chosen
    monkeypatch.setattr(type(eng), "voice_name", property(lambda self: "Higgs voice"))
    assert eng.voice_name == "Higgs voice"
    first = proxy_module._VoicePort().get()["first"]
    assert (first["ai"], first["model"], first["service"], first["state"]) == ("breeze", "Breeze", "Voice", "running")
    assert first["model"] != eng.voice_name and first["ai"] != eng.model_key, "not the main PC's idea of it"
    snap = proxy_module._VoicePort().snapshot()
    assert snap == {"model": "breeze", "pc": "MSI"}


def test_a_stopped_or_unreachable_device_shows_its_chosen_model_with_a_matching_state(proxy_module, monkeypatch):
    put_on(proxy_module, monkeypatch, {**BREEZE_ON_MSI, "state": "stopped"})
    assert proxy_module._VoicePort().get()["first"]["model"] == "Breeze" and proxy_module._VoicePort().get()["first"]["state"] == "off"
    put_on(proxy_module, monkeypatch, BREEZE_ON_MSI, reachable=False)
    assert proxy_module._VoicePort().get()["first"]["state"] == "unreachable"


def test_a_single_pc_setup_is_unchanged(proxy_module):
    e = proxy_module.voice_handles.engine
    got = proxy_module._VoicePort().get()["first"]
    assert (got["ai"], got["model"], got["state"]) == (e.model_key, e.voice_name, "running") and proxy_module._VoicePort().snapshot() == {"model": e.model_key}


def test_the_list_is_the_voices_that_device_can_run_with_the_one_in_use_and_the_device_name(proxy_module, monkeypatch, test_client):
    put_on(proxy_module, monkeypatch, BREEZE_ON_MSI)
    r = test_client.get("/config/task-choices/options", params={"task": "voice"}).json()["services"][0]
    assert r["shown"] == "Voice on MSI" and sorted(m["ai"] for m in r["models"] if m["downloaded"]) == ["breeze", "qwen3tts"]
    put_on(proxy_module, monkeypatch, {**BREEZE_ON_MSI, "supportedModels": ["higgs", "breeze"]})
    models = test_client.get("/config/task-choices/options", params={"task": "voice"}).json()["services"][0]["models"]
    assert [m["ai"] for m in models if m["downloaded"]] == ["breeze"] and not any(m["canRun"] for m in models if m["ai"] not in ("higgs", "breeze")), "a voice that device cannot run is never offered as one to pick"


def test_picking_a_model_sends_the_voice_tabs_own_call_to_that_device(proxy_module, monkeypatch):
    fake = put_on(proxy_module, monkeypatch, BREEZE_ON_MSI)
    asyncio.run(proxy_module._VoicePort().set("Voice", "qwen3tts"))
    # the Voice tab posts {"id": "MSI", "model": "qwen3tts"} to /config/voice/pc/select, which does `remote.act(id, "select", body)` (voice_wiring.voice_pc_action): the very same call
    assert fake.acted == [("MSI", "select", {"id": "MSI", "model": "qwen3tts"})]
    import inspect, voice_wiring
    assert 'return await rem.act(str(data.get("id", "")), action, data)' in inspect.getsource(voice_wiring.setup)


def test_multiproxy_is_answered_by_the_voice_chosen_on_the_other_device():
    def service(status):
        eng = SimpleNamespace(location="MSI", status=lambda: status)
        return SimpleNamespace(engine=eng)
    chosen = vs.VoiceService.voice_chosen
    assert chosen(service({"state": "ready", "installed": True, "model": "breeze"})) is True
    assert chosen(service({"state": "stopped", "installed": True, "model": "breeze"})) is True, "stopped but chosen: still that voice"
    assert chosen(service({"state": "not_installed", "installed": False, "model": "higgs"})) is False, "nothing set up there: the plain 'choose a voice' answer"
    assert chosen(service({"state": "unreachable", "installed": False})) is True, "an unreachable device is reported by the line itself, not as 'choose a voice'"
