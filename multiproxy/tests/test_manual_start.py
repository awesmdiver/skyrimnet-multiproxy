"""The Settings switch "Start local models myself" (2026-11-22): with it on, MultiProxy never starts a local model or engine by itself; a person's Start always works.

Everything here uses the fake engine, stub engines and scratch folders: no real model is started."""
import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio

import gpu_guard
import local_models as lm
import manual_start
import settings_ui
from tests.test_decision_autostart import decide, handles  # noqa: F401  (fixture: a stub decision engine)
from tests.test_local_models import _install_fake_engine, _install_fake_model, store, svc  # noqa: F401  (fixtures: a real LocalModels with a fake engine)

REFUSED = "Model not started. Press Start in Models, or turn off Start this PC's models myself."


# ---- the switch is saved and read -----------------------------------------------------------------------------------------------------
def test_the_words_are_exactly_these():
    assert manual_start.WORDS == {
        "title": "Start this PC's models myself", "hint": "Won't start until you press Start.",
        "otherTitle": "Start other devices' models myself", "otherHint": "Won't start until you press Start.",
        "refused": REFUSED, "refusedOther": "Model not started. Press Start in Models, or turn off Start other devices' models myself.",
        "heldHere": "Settings: Start this PC's models myself is on.", "heldOther": "Settings: Start other devices' models myself is on."}


# ---- two switches ----------------------------------------------------------------------------------------------------------------------
def test_a_saved_value_from_the_one_switch_applies_to_both_until_one_is_changed():
    assert manual_start.is_on({}) is False and manual_start.other_is_on({}) is False
    old = {"start_models_myself": True}
    assert manual_start.is_on(old) and manual_start.other_is_on(old) and old == {"start_models_myself": True}, "reading converts nothing"


def test_after_that_they_are_separate(test_client, proxy_module):
    try:
        proxy_module._save_config({"start_models_myself": True})          # as the released switch left it
        s = test_client.get("/config/settings").json()
        assert s["startModelsMyself"] is True and s["startOtherModelsMyself"] is True
        s = test_client.post("/config/settings", json={"startModelsMyself": False}).json()
        assert s["startModelsMyself"] is False and s["startOtherModelsMyself"] is True
        s = test_client.post("/config/settings", json={"startOtherModelsMyself": False}).json()
        assert s["startModelsMyself"] is False and s["startOtherModelsMyself"] is False
        s = test_client.post("/config/settings", json={"startModelsMyself": True}).json()
        assert s["startModelsMyself"] is True and s["startOtherModelsMyself"] is False
        proxy_module._save_config({})                                      # never had it: turning this PC's on leaves the other off
        s = test_client.post("/config/settings", json={"startModelsMyself": True}).json()
        assert s["startOtherModelsMyself"] is False
    finally:
        proxy_module._save_config({})


def test_the_second_switch_is_drawn_only_with_another_device(test_client, proxy_module, monkeypatch):
    assert test_client.get("/config/settings").json()["hasOtherDevices"] is False
    monkeypatch.setattr(proxy_module.remote_svc, "all", lambda: [object()])
    s = test_client.get("/config/settings").json()
    assert s["hasOtherDevices"] is True
    assert s["startOtherModelsMyselfWords"] == {"title": manual_start.WORDS["otherTitle"], "hint": manual_start.WORDS["otherHint"]}
    src = open(settings_ui.__file__, encoding="utf-8").read()
    assert "s.startOtherModelsMyselfWords && s.hasOtherDevices" in src
    assert src.index("stToggle('startModelsMyself'") < src.index("stToggle('startOtherModelsMyself'") < src.index("stToggle('startWithWindows'")


# ---- a chat request to another device ---------------------------------------------------------------------------------------------------
def test_a_request_for_an_unloaded_courier_model_is_refused_only_with_the_other_switch(proxy_module):
    from types import SimpleNamespace
    from fastapi import HTTPException

    def pc(program="llamacpp", state="available", kind="courier", online=True):
        return SimpleNamespace(kind=kind, online=online, models=[{"id": "m", "program": program, "state": state}])
    try:
        proxy_module._save_config({"start_models_myself": True, "start_other_models_myself": False})
        proxy_module._hold_remote_start(pc(), "m")                          # this PC's switch does nothing elsewhere
        proxy_module._save_config({"start_other_models_myself": True})
        with pytest.raises(HTTPException) as e:
            proxy_module._hold_remote_start(pc(), "m")
        assert e.value.status_code == 503 and e.value.detail == manual_start.WORDS["refusedOther"] and e.value.stopped_on_purpose
        for fine in (pc(state="running"), pc(state="starting"), pc(program="ollama"), pc(kind="openai"), pc(online=False)):
            proxy_module._hold_remote_start(fine, "m")
    finally:
        proxy_module._save_config({})


# ---- after a Courier update --------------------------------------------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_the_other_switch_holds_back_only_what_was_not_running_when_the_courier_updated():
    import courier_restarts
    from types import SimpleNamespace
    sent = []
    rs = courier_restarts.Restarts(None)

    async def start(r, key, arg):
        sent.append(key)
    rs.register("voice", lambda rep: {"voice": ("voice", rep.get("state"), None)}, start)
    r = SimpleNamespace(id="MSI", label="MSI", report={"state": "ready"})
    rs.by_hand = lambda: True
    rs.before_update(r)
    assert rs.line("MSI")["words"] == "voice" and rs.coming_back("MSI", "voice")
    on = {"v": False}
    rs.by_hand = lambda: on["v"]
    r.report = {"state": "stopped"}
    rs.before_update(SimpleNamespace(id="PC2", label="PC2", report=r.report))
    assert rs.hold("PC2", "voice", "voice")                                  # asked for by itself during the update, nothing ran
    assert not rs.coming_back("PC2", "voice")
    on["v"] = True                                                          # switched on while the update ran
    await rs._bring_back(SimpleNamespace(id="PC2", label="PC2", report=r.report), rs.plans["PC2"], "voice", "voice", None)
    assert sent == []


# ---- speech to text on the Courier ---------------------------------------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_the_courier_does_not_start_speech_to_text_when_told_to_wait():
    import stt_courier
    cfg, settled, logged = {}, [], []

    class Stt:
        def load_cfg(self):
            return dict(cfg)

        def save_cfg(self, new):
            cfg.clear()
            cfg.update(new)

        def log(self, m):
            logged.append(m)

        async def settle(self):
            settled.append(1)

        async def stop(self):
            pass

        def status(self):
            return {}
    c = stt_courier.CourierStt.__new__(stt_courier.CourierStt)
    c.stt, c.changed = Stt(), lambda: None
    await c.act("by-hand")
    assert settled == []
    await c.start()
    assert settled == [] and "Start other devices' models myself is switched on" in logged[-1]
    await c.act("restart")                                                   # a person's Restart works
    assert settled == [1]
    await c.act("by-itself")
    await c.start()
    assert settled == [1, 1] and cfg == {}


# ---- Quick Test: why, on hover ------------------------------------------------------------------------------------------------------------
def test_the_hover_names_this_pcs_switch_only_when_it_is_what_holds_the_voice_back(test_client, proxy_module, monkeypatch):
    h = proxy_module.voice_handles
    monkeypatch.setattr(h.engine, "installed", lambda *a, **k: True)
    monkeypatch.setattr(h.engine, "stop", AsyncMock())
    monkeypatch.setattr(h.engine, "start", AsyncMock())
    monkeypatch.setattr(h.engine, "state", "stopped", raising=False)
    monkeypatch.setattr(h.service.prep, "prepare_saved", lambda *a, **k: None)
    try:
        proxy_module._save_config({"voice_autostart": True, "start_models_myself": True, "start_other_models_myself": False})
        assert h.held_by_switch() == manual_start.WORDS["heldHere"]
        proxy_module._save_config({"voice_autostart": True, "start_other_models_myself": True})
        assert h.held_by_switch() == "", "the other devices' switch says nothing about this PC"
        proxy_module._save_config({"start_models_myself": True})
        assert h.held_by_switch() == "", "it does not start by itself anyway"
        proxy_module._save_config({"voice_autostart": True, "start_models_myself": True})
        test_client.post("/config/voice/stop")
        assert h.held_by_switch() == "", "shut down by hand"
        test_client.post("/config/voice/start")
        assert h.held_by_switch() == manual_start.WORDS["heldHere"]
        monkeypatch.setattr(h.engine, "state", "died", raising=False)
        assert h.held_by_switch() == "", "a crash is another reason"
    finally:
        proxy_module._save_config({})


def test_it_is_off_by_default_is_saved_under_a_plain_name_and_gone_when_turned_off(test_client, proxy_module):
    s = test_client.get("/config/settings").json()
    assert s["startModelsMyself"] is False and s["startModelsMyselfWords"] == {"title": manual_start.WORDS["title"], "hint": manual_start.WORDS["hint"]}
    assert "start_models_myself" not in proxy_module._load_config()
    assert test_client.post("/config/settings", json={"startModelsMyself": True}).json()["startModelsMyself"] is True
    assert proxy_module._load_config()["start_models_myself"] is True
    assert test_client.get("/config/settings").json()["startModelsMyself"] is True          # survives a fresh read (the file is the only place it lives)
    test_client.post("/config/settings", json={"startModelsMyself": False})
    assert test_client.get("/config/settings").json()["startModelsMyself"] is False and "start_models_myself" not in proxy_module._load_config()


def test_the_settings_page_draws_the_switch_in_the_starting_card():
    src = open(settings_ui.__file__, encoding="utf-8").read()
    assert "stToggle('startModelsMyself'" in src
    assert src.index("stToggle('startModelsMyself'") > src.index("id=\"st-start\"") and src.index("stToggle('startModelsMyself'") < src.index("id=\"st-fixing\"")


# ---- models on this PC (the real service, a fake engine) -----------------------------------------------------------------------------
@pytest.mark.asyncio
class TestLocalModels:
    @pytest_asyncio.fixture(autouse=True)
    async def _cleanup(self, svc):
        yield
        await svc.stop_all()

    async def test_with_it_on_start_all_starts_nothing(self, svc, tmp_path, store):
        _install_fake_engine(svc, tmp_path)
        _install_fake_model(svc)
        store["start_models_myself"] = True
        await svc.start_all()
        assert svc.servers == {}

    async def test_with_it_off_start_all_is_exactly_as_before(self, svc, tmp_path):
        _install_fake_engine(svc, tmp_path)
        _install_fake_model(svc)
        svc.mark_started("tiny-model")                       # (only a started model loads by itself)
        await svc.start_all()
        assert svc.state_of("tiny-model")[0] == "running"

    async def test_a_request_to_a_stopped_model_fails_clearly_and_starts_nothing(self, svc, tmp_path, store):
        _install_fake_engine(svc, tmp_path)
        _install_fake_model(svc)
        store["start_models_myself"] = True
        with pytest.raises(lm.LocalModelError) as e:
            await svc.ensure_ready("local/tiny-model")
        assert e.value.status == 503 and e.value.message == REFUSED
        assert svc.state_of("tiny-model")[0] == "stopped"

    async def test_a_request_never_fetches_a_missing_engine_for_it(self, svc, tmp_path, store):
        svc.set_folder(str(tmp_path / "m"))
        _install_fake_model(svc)
        store["start_models_myself"] = True
        with pytest.raises(lm.LocalModelError) as e:
            await svc.ensure_ready("local/tiny-model")
        assert e.value.message == REFUSED and "engine" not in svc.jobs

    async def test_the_start_button_and_restart_still_work_and_a_started_model_answers(self, svc, tmp_path, store):
        _install_fake_engine(svc, tmp_path)
        _install_fake_model(svc)
        store["start_models_myself"] = True
        s = await svc.start("tiny-model")
        await asyncio.wait_for(s.ready.wait(), 20)
        assert (await svc.ensure_ready("local/tiny-model")).endswith(f":{s.port}/v1")
        s = await svc.restart("tiny-model")
        await asyncio.wait_for(s.ready.wait(), 20)
        assert s.state == "running"

    async def test_with_it_off_a_stopped_model_still_gets_the_old_line(self, svc, tmp_path):
        _install_fake_engine(svc, tmp_path)
        _install_fake_model(svc)
        with pytest.raises(lm.LocalModelError) as e:
            await svc.ensure_ready("local/tiny-model")
        assert "is stopped" in e.value.message and e.value.message != REFUSED


# ---- the graphics-memory guard starting a model again ----------------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_the_guard_starts_a_model_it_stopped_again_while_it_is_on():
    cfg = {"start_models_myself": True}
    local = SimpleNamespace(guard_stops={"m": {}}, guard_repeat=set(), servers={}, start=AsyncMock(), installed=lambda: [], _load_cfg=lambda: cfg)
    g = gpu_guard.GraphicsGuard(local, SimpleNamespace(), game_running=lambda: True, enabled=lambda: True, events_path="", log=SimpleNamespace(info=print, exception=print))
    g._history["m"] = [-10_000.0]
    g.monitor.card_memory = lambda: [(1000, 24000)]
    g._card_of = AsyncMock(return_value=0)
    g._room_since["m"] = -10_000.0
    assert await g._resume([]) == ["m"]
    local.start.assert_awaited_once_with("m")


# ---- the quick-decision engine --------------------------------------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_decisions_with_it_on_nothing_starts_at_launch_or_for_a_model_that_was_not_running(proxy_module, handles):
    proxy_module._save_config({"decisions": {}, "start_models_myself": True})
    await handles.autostart()
    assert handles.engine.starts == 0, "not at launch"
    handles.engine.state = "died"
    await decide(handles)
    assert handles.engine.starts == 0 and handles.last_reason == "not_running", "not one that died while loading, and the decision still goes to the next answerer"
    handles.engine.state = "stopped"
    await decide(handles)
    assert handles.engine.starts == 0, "not at a decision that finds it stopped"


@pytest.mark.asyncio
async def test_decisions_a_model_that_crashed_while_running_starts_again_with_it_on_at_most_once_per_wait(proxy_module, handles):
    proxy_module._save_config({"decisions": {}, "start_models_myself": True})
    handles.engine.state, handles.engine.crashed, handles.last_auto_start = "died", True, 0.0
    await decide(handles)
    assert handles.engine.starts == 1
    handles.engine.state = "died"
    await decide(handles)
    assert handles.engine.starts == 1, "the same wait between tries as with the switch off"
    handles.stopped_by_player, handles.last_auto_start = True, 0.0
    await decide(handles)
    assert handles.engine.starts == 1, "what the person stopped stays stopped"


def test_only_a_decision_model_that_died_while_ready_counts_as_crashed():
    import decision_engine as de
    no_log = type("NoLog", (de.DecisionEngine,), {"server_log": "no-such-file"})
    for state, crashed in (("starting", False), ("getting_ready", False), ("ready", True)):
        e = no_log.__new__(no_log)
        e.state, e.crashed, e.started_at = state, False, 0.0
        e.log_tail, e.log, e.redact = (lambda n: ""), (lambda m: None), (lambda t: t)
        e._died(1)
        assert e.state == "died" and e.crashed is crashed, state


def test_decisions_the_start_button_still_works_with_it_on(proxy_module, test_client, handles):
    proxy_module._save_config({"decisions": {}, "start_models_myself": True})
    assert test_client.post("/config/decisions/start", json={}).status_code == 200
    assert handles.engine.starts == 1


@pytest.mark.asyncio
async def test_decisions_with_it_off_launch_and_crash_restart_are_as_before(proxy_module, handles):
    proxy_module._save_config({"decisions": {}})
    await handles.autostart()
    assert handles.engine.starts == 1
    handles.engine.state = "died"
    handles.last_auto_start = 0.0
    await decide(handles)
    assert handles.engine.starts == 2


# ---- the voice engine -------------------------------------------------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_voice_with_it_on_does_not_start_at_launch_and_the_button_still_works(proxy_module, test_client, monkeypatch):
    h = proxy_module.voice_handles
    start = AsyncMock()
    monkeypatch.setattr(h.engine, "start", start)
    monkeypatch.setattr(h.engine, "installed", lambda *a, **k: True)
    monkeypatch.setattr(h.service.prep, "prepare_saved", lambda *a, **k: None)
    try:
        proxy_module._save_config({"voice_autostart": True, "start_models_myself": True})
        await h.autostart()
        start.assert_not_called()
        proxy_module._save_config({"voice_autostart": True})
        await h.autostart()
        start.assert_awaited_once()                                    # off: as before
        start.reset_mock()
        proxy_module._save_config({"start_models_myself": True})
        assert test_client.post("/config/voice/start").status_code == 200
        start.assert_awaited_once()                                    # a person's Start works
    finally:
        proxy_module._save_config({})


# ---- speech to text and keep-warm (start-up) ---------------------------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_keep_warm_loads_nothing_while_it_is_on(proxy_module, monkeypatch):
    seen = []

    async def tick(wanted, off, ka):
        seen.append(list(wanted))
    monkeypatch.setattr(proxy_module._keepwarm, "tick", tick)
    monkeypatch.setattr(proxy_module, "_keepwarm_wanted", lambda: ["ollama/gemma"])
    proxy_module._save_config({"start_models_myself": True})
    try:
        await proxy_module._keepwarm_tick()
        proxy_module._save_config({})
        await proxy_module._keepwarm_tick()
    finally:
        proxy_module._save_config({})
    assert seen == [[], ["ollama/gemma"]]


def test_the_start_up_gate_for_speech_to_text_is_in_the_lifespan():
    src = open(proxy_module_path(), encoding="utf-8").read()
    i = src.index('steps.insert(0, ("speech to text", _start_speech_to_text))')
    assert "manual_start.is_on(_load_config())" in src[i - 400:i]


def proxy_module_path():
    import multiproxy
    return multiproxy.__file__


# ---- a Shut down is remembered after a restart (2026-12-09) -----------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_a_shut_down_decision_model_stays_off_after_a_restart(proxy_module, test_client, handles):
    proxy_module._save_config({"decisions": {}})
    assert test_client.post("/config/decisions/stop", json={}).status_code == 200
    assert manual_start.shut_down(proxy_module._load_config(), "decisions") == {"this"}
    await handles.autostart()
    assert handles.engine.starts == 0
    assert test_client.post("/config/decisions/start", json={}).status_code == 200
    assert manual_start.shut_down(proxy_module._load_config(), "decisions") == set() and handles.engine.starts == 1


@pytest.mark.asyncio
async def test_a_decision_model_with_no_room_waits_and_a_decision_does_not_load_it(proxy_module, handles):
    proxy_module._save_config({"decisions": {}})
    held = []

    async def hold(key, name, need_mb, start, wanted):
        held.append((key, start))
        return True
    handles.waits_for_room = lambda: bool(held)
    await handles.autostart(hold)
    await decide(handles)
    assert [k for k, _ in held] == ["decisions"] and handles.engine.starts == 0
