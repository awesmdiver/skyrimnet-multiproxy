"""Quick Switch's model picker never says "No matching models" with nothing typed (2026-11-28): the provider's own kept list (read right then when there is none), the row's current model
always listed, why a list is empty, Check for models, and one log line. Stand-in providers only: no real address, no real key."""
import json
import logging

import pytest

import quick_switch_ui
from tests.test_quick_switch_card import ai, card, data, entry, node, script, needs_node
from tests.test_routing import env, set_routes  # noqa: F401

KEY = "stand-in-key-never-printed-123456"
CURRENT = "nano/Sao10K/L3.3-70B-Euryale-v2.3"
LIVE = [{"id": "Sao10K/L3.3-70B-Euryale-v2.3"}, {"id": "deepseek/deepseek-v3.2"}, {"id": "google/gemma-4-31b-it"}]


@pytest.fixture
def rig(env, monkeypatch, tmp_path):
    pm = env.pm
    monkeypatch.setattr(pm, "nano_api_key", KEY)
    monkeypatch.setattr(pm, "SETTINGS_DIR", str(tmp_path))
    for n in ("kilo_api_key", "openai_api_key", "deepseek_api_key"):
        monkeypatch.setattr(pm, n, None)
    pm._pml_failure.clear()
    env.asked = []
    env.answer = {"nano": LIVE, "problem": None}

    async def fake_list(pid, label, url, key, timeout):
        env.asked.append(pid)
        if pid == "nano" and env.answer["problem"]:
            pm._model_list_problems[(pid, key)] = env.answer["problem"]
            return None
        return env.answer["nano"] if pid == "nano" else None

    async def listed():          # what /v1/models says: Nano-GPT is only a placeholder there
        return {"data": [{"id": "nano/*", "owned_by": "nano-gpt"}]}

    monkeypatch.setattr(pm, "_get_key_model_list", fake_list)
    monkeypatch.setattr(pm, "list_models", listed)
    set_routes(env, {"memory": {"ais": [CURRENT], "how": "order"}})
    return env


async def options(env, task="memory", **q):
    r = await env.client.get("/config/task-choices/options", params={"task": task, **q})
    assert r.status_code == 200
    return {s["service"]: s for s in r.json()["services"]}


@pytest.mark.asyncio
async def test_a_nano_list_never_read_is_read_right_then_and_the_whole_list_is_offered(rig):
    s = await options(rig)
    nano = s["Nano-GPT"]
    assert rig.asked[0] == "nano" and "why" not in nano and {m["ai"] for m in nano["models"]} == {CURRENT, "nano/deepseek/deepseek-v3.2", "nano/google/gemma-4-31b-it"}
    rig.asked.clear()
    await options(rig)
    assert "nano" not in rig.asked, "kept: not asked again"


@pytest.mark.asyncio
async def test_a_failed_read_says_so_keeps_the_current_model_and_check_for_models_tries_again(rig, caplog):
    rig.answer["problem"] = "unreachable"
    with caplog.at_level(logging.INFO):
        s = await options(rig)
    nano = s["Nano-GPT"]
    assert nano["why"] == "failed" and nano["configured"] is True and [m["ai"] for m in nano["models"]] == [CURRENT]
    line = [r.getMessage() for r in caplog.records if "Quick Switch picker" in r.getMessage()]
    assert len(line) == 1 and "Nano-GPT" in line[0] and "could not be read" in line[0] and "last read never" in line[0] and KEY not in caplog.text
    rig.answer["problem"] = None
    again = await options(rig, retry=1)
    assert "why" not in again["Nano-GPT"] and len(again["Nano-GPT"]["models"]) == 3


@pytest.mark.asyncio
async def test_a_list_with_no_model_for_this_task_and_an_empty_list_say_why(rig, monkeypatch):
    rig.answer["nano"] = [{"id": "text-embedding-3"}]          # only a model that is left out: an empty list
    s = await options(rig)
    assert s["Nano-GPT"]["why"] == "empty" and [m["ai"] for m in s["Nano-GPT"]["models"]] == [CURRENT]
    rig.answer["nano"] = LIVE
    pm = rig.pm
    pm._pml_cache.forget("nano")
    import model_kinds
    monkeypatch.setattr(model_kinds.BOOK, "get", lambda ai: ["embedding"] if ai.startswith("nano/") else None)
    s = await options(rig)
    assert s["Nano-GPT"]["why"] == "kind" and [m["ai"] for m in s["Nano-GPT"]["models"]] == [CURRENT]


@pytest.mark.asyncio
async def test_a_service_without_a_key_says_so_and_the_current_model_is_there(rig, monkeypatch):
    monkeypatch.setattr(rig.pm, "nano_api_key", None)
    s = await options(rig)
    nano = s["Nano-GPT"]
    assert nano["why"] == "nokey" and nano["configured"] is False and [m["ai"] for m in nano["models"]] == [CURRENT] and "nano" not in rig.asked


@pytest.mark.asyncio
async def test_openai_offers_the_list_it_read_instead_of_the_built_in_names(rig, monkeypatch):
    pm = rig.pm
    monkeypatch.setattr(pm, "openai_api_key", KEY)

    async def fake_list(pid, label, url, key, timeout):
        return [{"id": "gpt-9"}] if pid == "openai" else None

    async def listed():
        return {"data": [{"id": "openai/gpt-4o"}]}
    monkeypatch.setattr(pm, "_get_key_model_list", fake_list)
    monkeypatch.setattr(pm, "list_models", listed)
    set_routes(rig, {"memory": {"ais": ["openai/gpt-4o"], "how": "order"}})
    s = await options(rig)
    assert {m["ai"] for m in s["OpenAI"]["models"]} == {"openai/gpt-9", "openai/gpt-4o"}, "the kept list, and the row's own model even when the list has dropped it"


# ---------------- the page ----------------
def one():
    return entry("memory", "Memory", ai(CURRENT, "Nano-GPT"))


def listed_opts(**svc):
    base = {"service": "Nano-GPT", "shown": "Nano-GPT", "configured": True, "models": [{"ai": CURRENT, "name": "Sao10K/L3.3-70B-Euryale-v2.3", "payment": "balance", "paymentWords": ""}]}
    base.update(svc)
    return {"services": [base], "kinds": "chat"}


def open_model(opts, extra=""):
    return node(script("qs.opts.memory = { data: %s, at: Date.now() }; qsCard({}); qs.prep.memory = 'Nano-GPT'; qs.open = { key: 'memory', ri: 0, which: 'model', q: '', hl: 0 }; %s console.log(JSON.stringify(qsCard({})));" % (json.dumps(opts), extra), data([one()])))


@needs_node
def test_with_nothing_typed_it_never_says_no_matching_models_and_the_current_model_is_listed():
    h = open_model(listed_opts(why="failed"))
    assert "No matching models" not in h and "Sao10K/L3.3-70B-Euryale-v2.3" in h
    assert "MultiProxy couldn’t read this service’s model list." in h and ">Check for models</button>" in h
    searched = open_model(listed_opts(why="failed"), "qs.open.q = 'zzz';")
    assert "No matching models" in searched, "only a search that matches nothing"
    empty = open_model(listed_opts(models=[]))
    assert "No matching models" not in empty
    for why, words, button in (("empty", "This service didn’t list any models.", True), ("kind", "None of this service’s other models can do this task.", False), ("nokey", "Add this service’s key in <b>Providers</b> to see its models.", False)):
        h = open_model(listed_opts(why=why))
        assert words in h and (">Check for models</button>" in h) is button, why


@needs_node
def test_the_loading_line_and_check_for_models_asks_again_with_retry():
    waiting = node(script("qsCard({}); qs.prep.memory = 'Nano-GPT'; qs.open = { key: 'memory', ri: 0, which: 'model', q: '', hl: 0 }; console.log(JSON.stringify(qsCard({})));", data([one()])))
    assert "Reading models..." in waiting
    out = node(script("global.respond = () => ({ ok: true, status: 200, data: { services: [], kinds: 'chat' } }); qs.opts.memory = { data: %s, at: Date.now() };\nasync function main() { qsCard({}); qs.prep.memory = 'Nano-GPT'; qs.open = { key: 'memory', ri: 0, which: 'model', q: '', hl: 0 }; qsCheckModels(); await new Promise(r => setTimeout(r, 30)); console.log(JSON.stringify(calls.map(c => c.url))); }\nmain();" % json.dumps(listed_opts(why="failed")), data([one()])))
    assert any("options?task=memory&retry=1" in u for u in out)


def test_the_words_are_in_the_card():
    js = quick_switch_ui.JS
    assert "loading: 'Reading models...'" in js and "checkModels: 'Check for models'" in js
