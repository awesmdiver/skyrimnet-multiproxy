"""Draft with AI asks the Dialogue route and nothing else, and leaves no trace as a game line (multiproxy._voice_draft_ask), with a stand-in model."""
import asyncio

import pytest

import multiproxy
import voice_draft

pytestmark = pytest.mark.asyncio


class _Request:
    headers: dict = {}

    class url:
        path = "/config/custom-voice/draft"


def _settings(routes, everything_else=None):
    return multiproxy.routing.clean_settings({"routes": routes, "everything_else": everything_else})


async def test_only_the_dialogue_route_is_used_and_it_is_marked_as_a_test(monkeypatch):
    seen = {}

    async def answer(plan, req, request, rid):
        rec = multiproxy.request_facts.current()
        seen.update(job=plan.job, ais=plan.route["ais"], test=rec.test, name=rec.job, stream=req.stream, roles=[m.role for m in req.messages], rank=rec.queue_keys)
        return {"choices": [{"message": {"content": "A voice."}}]}

    monkeypatch.setattr(multiproxy, "_answer_by_route", answer)
    monkeypatch.setattr(multiproxy, "_routing_settings", lambda: _settings({"dialogue": {"ais": ["stand-in-model"]}}))
    before = multiproxy._recent.__dict__.copy()
    assert await multiproxy._voice_draft_ask(_Request(), "sys", "user") == "A voice."
    assert seen == {"job": "dialogue", "ais": ["stand-in-model"], "test": True, "name": "Draft with AI", "stream": False, "roles": ["system", "user"],
                    "rank": (multiproxy.routing.OTHER,)}
    assert multiproxy._recent.__dict__ == before

    monkeypatch.setattr(multiproxy, "_routing_settings", lambda: _settings({"memory": {"ais": ["other-model"]}}, {"ais": ["catch-all"]}))
    assert await multiproxy._voice_draft_ready() is False
    with pytest.raises(voice_draft.DraftTrouble) as e:
        await multiproxy._voice_draft_ask(_Request(), "sys", "user")
    assert e.value.reason == "No Dialogue model is ready"


async def test_a_refusal_or_a_slow_model_gives_a_plain_reason(monkeypatch):
    monkeypatch.setattr(multiproxy, "_routing_settings", lambda: _settings({"dialogue": {"ais": ["stand-in-model"]}}))

    async def refused(*a):
        raise multiproxy.HTTPException(status_code=401, detail="Bearer sk-secret rejected")

    async def slow(*a):
        await asyncio.sleep(5)

    monkeypatch.setattr(voice_draft, "WAIT_S", 0.05)
    for answer, why in ((refused, "Its key or sign-in was refused"), (slow, "The model didn't answer")):
        monkeypatch.setattr(multiproxy, "_answer_by_route", answer)
        with pytest.raises(voice_draft.DraftTrouble) as e:
            await multiproxy._voice_draft_ask(_Request(), "sys", "user")
        assert e.value.reason == why
