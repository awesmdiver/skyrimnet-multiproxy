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

REFUSED = "Model not started · Press Start on the Models page, or turn off Start local models myself."


# ---- the switch is saved and read -----------------------------------------------------------------------------------------------------
def test_the_words_are_exactly_these():
    assert manual_start.WORDS == {"title": "Start local models myself",
                                  "hint": "On: local models wait until you press Start. Off: they start on their own when MultiProxy opens.", "refused": REFUSED}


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
async def test_the_guard_does_not_start_a_model_again_while_it_is_on():
    cfg = {"start_models_myself": True}
    local = SimpleNamespace(guard_stops={"m": 1}, guard_repeat=set(), servers={}, start=AsyncMock(), installed=lambda: [], _load_cfg=lambda: cfg)
    g = gpu_guard.GraphicsGuard(local, SimpleNamespace(), game_running=lambda: True, enabled=lambda: True, events_path="", log=SimpleNamespace(info=print, exception=print))
    g._history["m"] = [-10_000.0]
    assert await g._resume([]) == [] and g.reads == 0, "it did not even look at the card"
    local.start.assert_not_called()


# ---- the quick-decision engine --------------------------------------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_decisions_with_it_on_nothing_starts_at_launch_after_a_crash_or_at_a_decision(proxy_module, handles):
    proxy_module._save_config({"decisions": {}, "start_models_myself": True})
    await handles.autostart()
    assert handles.engine.starts == 0, "not at launch"
    handles.engine.state = "died"
    await decide(handles)
    assert handles.engine.starts == 0 and handles.last_reason == "not_running", "not after a crash, and the decision still goes to the next answerer"
    handles.engine.state = "stopped"
    await decide(handles)
    assert handles.engine.starts == 0, "not at a decision that finds it stopped"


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
    i = src.index("stt_local.settle()")
    assert "manual_start.is_on(_load_config())" in src[i - 400:i]


def proxy_module_path():
    import multiproxy
    return multiproxy.__file__
