"""A character's own model in SkyrimNet wins (5.0, 2026-12-04; character_models.py).

A player gives one character their own Dialogue Model in SkyrimNet (provider MultiProxy). With a route for Dialogue in MultiProxy, that character's requests go to the
character's model first, and the route is the fallback. The dashboard unreadable keeps today's behaviour; `multiproxy` is never a character's model. Through the real app,
with a stand-in SkyrimNet dashboard and a fake AI; nothing here reaches a real SkyrimNet."""
import asyncio
import logging

import httpx
import pytest
import pytest_asyncio
from aiohttp import web

import character_models
import skyrimnet_dashboard
from tests.fixtures.courier_fakes import free_port

ROUTE_MODEL = "route-model"
OWN_MODEL = "lmstudio/serana-model"


class FakeAI:
    """LM Studio's shape. Records which model was asked; a model in `fail` answers 500."""

    def __init__(self):
        self.port, self.asked, self.fail, self.runner = free_port(), [], set(), None

    async def start(self):
        app = web.Application()
        app.router.add_post("/v1/chat/completions", self.chat)
        self.runner = web.AppRunner(app, access_log=None)
        await self.runner.setup()
        await web.TCPSite(self.runner, "127.0.0.1", self.port).start()
        return self

    async def chat(self, request):
        body = await request.json()
        self.asked.append(body["model"])
        if body["model"] in self.fail:
            return web.json_response({"error": {"message": "down"}}, status=500)
        return web.json_response({"choices": [{"index": 0, "message": {"role": "assistant", "content": "ok"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 1, "completion_tokens": 1}})


class FakeDashboard:
    def __init__(self, overrides=None, broken=False):
        self.overrides, self.broken = overrides or {}, broken

    def list_overrides(self):
        if self.broken:
            raise skyrimnet_dashboard.Unreachable()
        return [{"type": "character", "key": k} for k in self.overrides]

    def get_override(self, key, kind="character"):
        return skyrimnet_dashboard.Override(True, self.overrides[key])


@pytest_asyncio.fixture
async def env(proxy_module, monkeypatch, caplog):
    caplog.set_level(logging.INFO)
    ai = await FakeAI().start()
    pm = proxy_module
    monkeypatch.setattr(pm, "lmstudio_base_url", f"http://127.0.0.1:{ai.port}/v1")
    monkeypatch.setattr(pm, "_check_against_skyrimnet_log", lambda: None)
    monkeypatch.setattr(pm, "_skyrimnet_linked", lambda: True)
    monkeypatch.setattr(pm, "_skyrimnet_job_table", lambda: {})
    monkeypatch.setattr(pm.routing, "HINT_HEADERS", ("x-test-job",))          # the request says it is Dialogue (stand-in for SkyrimNet's own job)
    monkeypatch.setattr(pm, "_char_models_logged", set())
    cfg = pm._load_config()
    cfg["routing"] = {"routes": {"dialogue": {"ais": [f"lmstudio/{ROUTE_MODEL}"]}}}
    pm._save_config(cfg)
    e = type("Env", (), {})()
    e.ai, e.pm, e.caplog = ai, pm, caplog

    def dashboard(d):
        cm = character_models.CharacterModels(lambda: d, lambda m: pm.logger.info(m))
        cm.refresh()                                         # (read now, so the test doesn't wait for a thread)
        monkeypatch.setattr(pm, "_char_models", cm)
        return cm
    e.dashboard = dashboard
    e.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=pm.app), base_url="http://t", timeout=30)
    yield e
    await e.client.aclose()
    await ai.runner.cleanup()


async def ask(env, model):
    return await env.client.post("/v1/chat/completions", headers={"x-test-job": "dialogue"},
                                 json={"model": model, "stream": False, "messages": [{"role": "user", "content": "Hello"}]})


SERANA = {"serana_B74": {"openrouter": {"model_name": OWN_MODEL, "model_params": [{"provider_id": "multiproxy"}]}}}


@pytest.mark.asyncio
async def test_a_routed_dialogue_request_for_a_characters_own_model_goes_to_that_model(env):
    env.dashboard(FakeDashboard(SERANA))
    r = await ask(env, OWN_MODEL)
    assert r.status_code == 200 and env.ai.asked == ["serana-model"], "the character's own model answered, not the route"
    r = await ask(env, "default-dialogue-model")
    assert r.status_code == 200 and env.ai.asked[-1] == ROUTE_MODEL, "everyone else still goes by the route"
    await ask(env, OWN_MODEL)
    lines = [m for m in env.caplog.messages if "for a character with their own model in SkyrimNet: sent to" in m]
    assert len(lines) == 1 and lines[0].endswith(OWN_MODEL), "logged once per model, not per line"


@pytest.mark.asyncio
async def test_the_characters_model_failing_falls_back_to_the_route(env):
    env.dashboard(FakeDashboard(SERANA))
    env.ai.fail.add("serana-model")
    r = await ask(env, OWN_MODEL)
    assert r.status_code == 200 and env.ai.asked == ["serana-model", ROUTE_MODEL]


@pytest.mark.asyncio
async def test_with_the_dashboard_unreadable_todays_behaviour_stays_and_one_line_is_logged(env):
    cm = env.dashboard(FakeDashboard(broken=True))
    r = await ask(env, OWN_MODEL)
    assert r.status_code == 200 and env.ai.asked == [ROUTE_MODEL], "unknown: the route answers, as before"
    cm.refresh()
    assert len([m for m in env.caplog.messages if "couldn't read SkyrimNet's character settings" in m]) == 1
    assert cm.readable is False and cm.names() == frozenset()


@pytest.mark.asyncio
async def test_multiproxy_is_never_a_characters_model(env):
    env.dashboard(FakeDashboard({"x": {"openrouter": {"model_name": "multiproxy, job/dialogue, multiproxy/dialogue"}}}))
    assert env.pm._char_models.names() == frozenset()
    r = await ask(env, "multiproxy")
    assert r.status_code == 200 and env.ai.asked == [ROUTE_MODEL]


@pytest.mark.asyncio
async def test_a_name_skyrimnets_own_settings_use_for_the_job_is_not_a_characters(env, monkeypatch):
    env.dashboard(FakeDashboard(SERANA))
    monkeypatch.setattr(env.pm, "_skyrimnet_job_table", lambda: {"dialogue": {"models": [OWN_MODEL]}})
    r = await ask(env, OWN_MODEL)
    assert r.status_code == 200 and env.ai.asked == [ROUTE_MODEL], "everyone's dialogue asks for it: the route the player set wins"


def test_names_from_every_override_section_rotations_and_the_log_backup():
    assert character_models.names_in({"openrouter": {"model_name": "a, b"}, "other": {"variants": {"memory": {"model_name": "c"}}}}) == ["a", "b", "c"]
    log = ('[2026-12-04 10:00:00.1] [override: serana_B74] GenerateStreaming request [x]:\n  "model": "geminicli/gemini-4-carbon-low",\n'
           '[2026-12-04 10:00:01] [variant: default] GenerateStreaming request [y]:\n  "model": "multiproxy",\n')
    assert character_models.names_from_log(log) == {"geminicli/gemini-4-carbon-low"}
    assert character_models.first_choices("a,b", {"a"}, lambda s: [p.strip() for p in s.split(",")], []) == ["a", "b"]
    assert character_models.first_choices("multiproxy", {"multiproxy"}, lambda s: [s], []) == []


class _TodaysSkyrimNet:
    """list-overrides as SkyrimNet answers today (test41, 2026-12-04): `overrideKey` + `displayName`, no `key`."""
    def request(self, method, path, body, headers, timeout):
        import json
        assert method == "GET"
        if path == "/config?api=list-overrides":
            return skyrimnet_dashboard.Response(200, json.dumps([{"displayName": "malryn", "filename": "malryn_902.yaml", "lastModified": 1796445314,
                                                                   "overrideKey": "malryn_902", "type": "character"}]).encode())
        assert "key=malryn_902&type=character" in path
        return skyrimnet_dashboard.Response(200, json.dumps({"key": "malryn_902", "data": {"OpenRouter.yaml": {"openrouter": {
            "model_name": "gemini-x,job/companion", "model_params": []}}}}).encode())


def test_todays_override_list_shape_is_read():
    dash = skyrimnet_dashboard.Dashboard("http://127.0.0.1:8080", _TodaysSkyrimNet())
    cm = character_models.CharacterModels(lambda: dash, lambda m: None, clock=lambda: 0.0)
    cm.refresh()
    assert cm.readable and cm.is_character_model("gemini-x"), "a character's own model is seen with today's overrideKey"
    assert cm.job_users() == {"companion": ["malryn"]}
