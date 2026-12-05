"""Quick Switch: a service with no models is not offered; TypeSafe has its decision models; a program that is stopped is not offered for new picks. Stand-ins only."""
import json

import pytest

import decision_providers as dp
from tests.test_task_choices import env  # noqa: F401
from tests.test_quick_switch_card import big_options, data, entry, ai, node, script
from tests.test_overview import needs_node


@pytest.fixture(autouse=True)
def _fresh_lists():
    dp.CACHE.clear()
    yield
    dp.CACHE.clear()


async def options(env, task="decisions"):
    return (await env.client.get("/config/task-choices/options", params={"task": task})).json()


def by(o):
    return {s["service"]: s for s in o["services"]}


@pytest.mark.asyncio
async def test_services_with_no_models_are_not_listed_and_the_empty_line_is_said(env, monkeypatch):
    for name in dir(env.pm):          # nothing of the real PC counts: none of ITS saved keys, and no Ollama of its own that happens to be running
        if name.endswith("_api_key") and isinstance(getattr(env.pm, name), (str, type(None))):
            monkeypatch.setattr(env.pm, name, "")

    async def no_ollama():
        return []
    monkeypatch.setattr(env.pm, "_read_ollama_decision_models", no_ollama)
    o = await options(env)
    assert set(by(o)) <= {"local"}, "no key, no Ollama: nothing else is offered"
    assert by(o)["local"]["models"] == [] and by(o)["local"]["configured"] is False, "only the saved choice keeps its row, with nothing to pick"
    assert o["empty"] == "No decision service ready · Set up a decision service in the **Decisions** tab first."


@pytest.mark.asyncio
async def test_typesafe_with_a_key_lists_its_models_and_a_pick_is_saved_and_used(env, monkeypatch):
    monkeypatch.setattr(env.pm, "typesafe_api_key", "stand-in")
    o = await options(env)
    ts = by(o)["typesafe"]
    assert [m["ai"] for m in ts["models"]] == ["jev-latest", "jev-1.13.0", "jev-preview"] and o["empty"] is None
    s = (await env.client.get("/config/task-choices")).json()["stamp"]
    r = await env.client.post("/config/task-choices/set", json={"stamp": s, "tasks": ["decisions"], "service": "typesafe", "model": "jev-1.13.0"})
    assert r.status_code == 200, r.text
    st = env.pm.decision_handles.settings()
    assert st["decision_order"][0] == "typesafe" and st["decision_models"]["typesafe"] == "jev-1.13.0"
    assert env.pm._typesafe_model_to_send("typesafe/jev-latest") == "jev-1.13.0", "the chosen model is the one sent, whatever SkyrimNet asked for"
    cfg = env.pm._load_config()
    cfg["decisions"]["decision_models"] = {}
    env.pm._save_config(cfg)
    assert env.pm._typesafe_model_to_send("typesafe/jev-1.13") == "jev-1.13.0" and env.pm._typesafe_model_to_send("typesafe/jev-latest") == "jev-latest", "no choice: as before"


@pytest.mark.asyncio
async def test_typesafe_without_a_key_is_hidden_and_cannot_be_picked(env, monkeypatch):
    monkeypatch.setattr(env.pm, "typesafe_api_key", "")
    assert "typesafe" not in by(await options(env))


@pytest.mark.asyncio
async def test_perplexity_with_and_without_a_key(env, monkeypatch):
    monkeypatch.setattr(env.pm, "perplexity_api_key", "")
    assert "perplexity" not in by(await options(env)), "no key: hidden by design"
    monkeypatch.setattr(env.pm, "perplexity_api_key", "stand-in")
    dp.CACHE.clear()
    p = by(await options(env))["perplexity"]
    assert [m["ai"] for m in p["models"]] == list(env.pm.PERPLEXITY_DECISION_MODELS)


@pytest.mark.asyncio
async def test_ollama_is_listed_only_while_it_runs_and_has_decision_models(env, monkeypatch):
    async def stopped():
        return []

    async def running():
        return ["clef"]
    monkeypatch.setattr(env.pm, "_read_ollama_decision_models", stopped)
    assert "ollama" not in by(await options(env))
    dp.CACHE.clear()
    monkeypatch.setattr(env.pm, "_read_ollama_decision_models", running)
    o = by(await options(env))
    assert [m["ai"] for m in o["ollama"]["models"]] == ["clef"] and o["ollama"]["configured"] is True, "the first read is waited for: not a false 0 models"


@pytest.mark.asyncio
async def test_a_saved_choice_for_a_service_that_lost_its_models_keeps_its_row_with_nothing_to_pick(env, monkeypatch):
    monkeypatch.setattr(env.pm, "typesafe_api_key", "stand-in")
    s = (await env.client.get("/config/task-choices")).json()["stamp"]
    await env.client.post("/config/task-choices/set", json={"stamp": s, "tasks": ["decisions"], "service": "typesafe", "model": "jev-latest"})
    monkeypatch.setattr(env.pm, "typesafe_api_key", "")
    row = by(await options(env))["typesafe"]
    assert row["models"] == [] and row["configured"] is False
    d = (await env.client.get("/config/task-choices")).json()["decisions"]
    assert d["state"] == "unreachable" and d["stateWords"] == "Not reachable", "the existing amber look, never an empty list"


@pytest.mark.asyncio
async def test_a_stopped_program_is_not_offered_for_a_new_pick_but_a_saved_choice_keeps_its_row(env, monkeypatch):
    listed = [{"id": "local/gemma-4-12b", "owned_by": "local"}, {"id": "local/other-model", "owned_by": "local"}, {"id": "lmstudio/x", "owned_by": "lmstudio"}]

    async def fake():
        return {"data": listed}
    monkeypatch.setattr(env.pm, "list_models", fake)
    monkeypatch.setattr(env.pm.local_svc, "state_of", lambda mid: ("stopped", "") if mid == "other-model" else ("running", ""))
    from tests.test_routing import set_routes
    set_routes(env, {"memory": {"ais": ["local/other-model"]}})
    models = [m["ai"] for s in (await options(env, "memory"))["services"] for m in s["models"]]
    assert "local/gemma-4-12b" in models and "lmstudio/x" in models, "running programs are offered"
    assert "local/other-model" in models, "the saved choice keeps its row even while stopped"
    set_routes(env, {})
    models = [m["ai"] for s in (await options(env, "memory"))["services"] for m in s["models"]]
    assert "local/other-model" not in models and "local/gemma-4-12b" in models


@pytest.mark.asyncio
async def test_the_voice_list_offers_the_voices_this_device_has(env):
    o = await options(env, "voice")
    keys = [m["ai"] for m in o["services"][0]["models"]]
    assert env.pm.voice_handles.engine.model_key in keys and set(keys) <= set(env.pm.voice_handles.engine.catalog)


@needs_node
def test_nothing_ready_shows_one_muted_line_with_a_link_and_a_search_with_no_match_keeps_its_own_words():
    o = {"services": [{"service": "local", "shown": "MSI", "configured": False, "models": []}], "kinds": None, "empty": "No decision service ready · Set up a decision service in the **Decisions** tab first."}
    body = ("qs.opts.decisions = { data: " + json.dumps(o) + ", at: Date.now() };" + chr(10) + "qs.open = { key: 'decisions', ri: -1, which: 'service', q: '', hl: 0 };" + chr(10) +
            "const a = qsListHtml(); qs.open.q = 'zzz'; const b = qsListHtml(); console.log(JSON.stringify({ a, b }));")
    out = node(script(body, data([])))
    assert ">No decision service ready</b>" in out["a"] and "Set up a decision service in the <b>Decisions</b> tab first." in out["a"] and "Open the Decisions tab" in out["a"]
    assert "No matching services" in out["b"] and "No decision service ready" not in out["b"]
