"""Classic use (Quick Switch never set up): the reserved name `multiproxy` is answered the usual way, never a dead end that points at a screen the person doesn't use."""
import pytest
from fastapi import HTTPException

import multiproxy
import routing
import voice_service as vs
from tests.test_voice_service import env, engine_requests  # noqa: F401


def test_quick_switch_is_set_up_only_when_a_task_or_everything_else_has_a_choice():
    assert not routing.quick_switch_in_use(None) and not routing.quick_switch_in_use({"routes": {}, "everything_else": None})
    assert routing.quick_switch_in_use({"routes": {"vision": {"ais": ["x"]}}, "everything_else": None})
    assert routing.quick_switch_in_use({"routes": {}, "everything_else": {"ais": ["x"]}})


class _Req:
    def __init__(self, model):
        self.model, self.messages, self.stream, self.questions, self.max_tokens, self.temperature, self.model_extra = model, [], False, None, None, None, {}
        self.model_fields_set = set()


def _plan(monkeypatch, settings, model="multiproxy"):
    monkeypatch.setattr(multiproxy, "_routing_settings", lambda: routing.clean_settings(settings))
    req = multiproxy.ChatRequest(model=model, messages=[{"role": "user", "content": "hi"}])
    return multiproxy._routing_plan(req, type("R", (), {"headers": {}})())


@pytest.mark.parametrize("job_model", ["multiproxy", "MultiProxy"])
def test_chat_with_no_quick_switch_has_no_plan_so_the_usual_order_answers(monkeypatch, job_model):
    assert _plan(monkeypatch, {}, job_model) is None


def test_chat_with_quick_switch_set_up_but_no_choice_for_the_task_still_says_to_choose(monkeypatch):
    with pytest.raises(HTTPException) as e:
        _plan(monkeypatch, {"routes": {"memory": {"ais": ["lmstudio/a-1"]}}})
    assert e.value.status_code == 404 and "Quick Switch" in e.value.detail


@pytest.mark.asyncio
async def test_a_classic_reserved_request_is_answered_as_one_with_no_model(monkeypatch):
    seen = {}

    async def by_model(req, request, rid):
        seen["model"] = req.model
        return "ok"
    monkeypatch.setattr(multiproxy, "_routing_plan", lambda req, request: None)
    monkeypatch.setattr(multiproxy, "_answer_by_model", by_model)
    req = multiproxy.ChatRequest(model="multiproxy", messages=[{"role": "user", "content": "hi"}])
    assert await multiproxy._chat_completions_impl(req, None, "r1") == "ok" and seen["model"] is None
    req2 = multiproxy.ChatRequest(model="claude-x", messages=[{"role": "user", "content": "hi"}])
    await multiproxy._chat_completions_impl(req2, None, "r2")
    assert seen["model"] == "claude-x"


async def _say(e):
    return await e.client.post("/v1/audio/speech", json={"model": "multiproxy", "input": "Hello there."})


@pytest.mark.asyncio
async def test_voice_with_no_quick_switch_is_answered_even_when_no_choice_was_written(env, monkeypatch):
    env.engine._write_state(active=None)
    monkeypatch.setattr(vs, "quick_switch_in_use", lambda: False)
    assert (await _say(env)).status_code == 200


@pytest.mark.asyncio
async def test_voice_with_quick_switch_set_up_and_no_voice_chosen_still_says_to_choose(env, monkeypatch):
    env.engine._write_state(active=None)
    monkeypatch.setattr(vs, "quick_switch_in_use", lambda: True)
    before = len(engine_requests(env))
    r = await _say(env)
    assert r.status_code == 400 and r.json()["error"]["message"] == vs.NO_VOICE_CHOSEN and len(engine_requests(env)) == before


def test_a_voice_on_another_device_that_is_unreachable_is_never_refused_as_not_chosen():
    class Eng:
        location = "msi"
        def status(self): return {"state": "unreachable"}
    svc = vs.VoiceService.__new__(vs.VoiceService)
    svc.engine = Eng()
    assert svc.voice_chosen() is True
    Eng.status = lambda self: {"state": "running", "ready": True, "installed": False, "model": "higgs"}
    assert svc.voice_chosen() is True
