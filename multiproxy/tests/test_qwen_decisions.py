"""Qwen Cloud's own decision model on the Qwen key (2026-12-06): quick decisions only, shaped after docs.qwencloud.com's decision model page.

Stand-ins only: one server on 127.0.0.1 in place of Alibaba's regions, no real service and no real key. The live call is unproven. The request goes to the region that accepted the key,
pictures move to `images`, the answer is checked before SkyrimNet gets it, a region with no decision model passes the decision on with one plain line, and the key is never logged.
"""
import asyncio
import json
import logging
import threading
from unittest.mock import MagicMock, patch

import pytest
from aiohttp import web

import decision_test
import key_sources as ks

KEY = "sk-ws-qwen-test-key-0123456789abcdef"
SRC = ks.BY_ID["qwen"]
QUESTIONS = {"mood": {"type": "choice", "instructions": "How does the guard feel?", "criteria": {"angry": "Cross", "calm": None}},
             "speak": {"type": "noul", "instructions": "Should the guard speak?"},
             "threat": {"type": "score", "instructions": "How dangerous?", "criteria": ["none", "some", "grave"]}}
ANSWERS = {"mood": {"type": "choice", "choice": "calm", "confidence": 0.9, "probabilities": {"angry": 0.1, "calm": 0.9}},
           "speak": {"type": "noul", "noul": 0.8},
           "threat": {"type": "score", "score": 1.4, "confidence": 0.7, "legend": {"0": "none", "1": "some", "2": "grave"}, "probabilities": {"0": 0.1, "1": 0.4, "2": 0.5}}}


class Stand:
    """POST /<region>/systemone: answers with `status` and `reply`, and keeps what it was sent."""

    def __init__(self):
        self.seen = []
        self.status, self.reply = 200, {"model": "decision-model", "request_id": "r", "answers": ANSWERS, "usage": {"input_tokens": 42}, "latency_ms": 5}
        self.loop = asyncio.new_event_loop()
        ready = threading.Event()
        self.thread = threading.Thread(target=self._run, args=(ready,), daemon=True)
        self.thread.start()
        ready.wait(10)

    def _run(self, ready):
        asyncio.set_event_loop(self.loop)
        app = web.Application()
        app.router.add_post("/{region}/systemone", self._decide)
        self.runner = web.AppRunner(app)
        self.loop.run_until_complete(self.runner.setup())
        site = web.TCPSite(self.runner, "127.0.0.1", 0)
        self.loop.run_until_complete(site.start())
        self.port = site._server.sockets[0].getsockname()[1]
        ready.set()
        self.loop.run_forever()

    async def _decide(self, request):
        self.seen.append((request.match_info["region"], request.headers.get("Authorization"), await request.json()))
        return web.json_response(self.reply, status=self.status)

    def address(self, region: str) -> str:
        return f"http://127.0.0.1:{self.port}/{region}"

    def close(self):
        asyncio.run_coroutine_threadsafe(self.runner.cleanup(), self.loop).result(10)
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.thread.join(10)


@pytest.fixture()
def stand(proxy_module, monkeypatch):
    s = Stand()
    monkeypatch.setitem(ks.REGIONS, "qwen", [s.address("sg"), s.address("cn")])
    monkeypatch.setitem(proxy_module._ks_keys, "qwen", KEY)
    ks.remember_region(SRC, KEY, s.address("cn"))
    with patch.object(proxy_module, "auth", MagicMock(session=None)):
        yield s
    ks.remember_region(SRC, None, None)
    s.close()


def _ask(proxy_module, state="A guard watches you.", questions=QUESTIONS):
    status, body, _ = asyncio.run(proxy_module.call_qwen_decisions("decision-model", state, questions, "t1", limit=10))
    return status, json.loads(body) if body else None


def test_the_request_goes_to_the_keys_region_and_the_answer_comes_back(proxy_module, stand, caplog):
    with caplog.at_level(logging.DEBUG):
        status, got = _ask(proxy_module)
    assert status == 200 and got == {"model": "decision-model", "answers": ANSWERS, "usage": {"input_tokens": 42, "output_tokens": 0}}
    assert stand.seen == [("cn", f"Bearer {KEY}", {"model": "decision-model", "state": "A guard watches you.", "questions": QUESTIONS})]
    assert KEY not in caplog.text


def test_pictures_move_to_images_and_a_structured_state_goes_as_text(proxy_module, stand):
    url = "data:image/png;base64,AAAA"
    assert _ask(proxy_module, state={"scene": "gate", "view": [{"type": "image_url", "image_url": {"url": url}}]})[0] == 200
    sent = stand.seen[0][2]
    assert sent["images"] == [{"type": "image", "url": url}] and json.loads(sent["state"]) == {"scene": "gate", "view": ["[picture 1]"]}


def test_what_cannot_be_sent_never_leaves(proxy_module, stand):
    for q in ({"a": {"type": "essay", "instructions": "x"}}, {"a": {"type": "score", "criteria": ["only one"]}}, {"a": {"type": "noul"}}, {"a": {"type": "noul", "instructions": "x", "extra": 1}}):
        assert _ask(proxy_module, questions=q) == (422, None)
    assert stand.seen == []


@pytest.mark.parametrize("status, reply, expected, line", [
    (404, {"error": {"code": "model_not_found", "message": "A guard watches you."}}, 404, "No decision model · None in your key's region."),
    (400, {"code": "ModelNotFound", "message": "A guard watches you."}, 404, "No decision model · None in your key's region."),
    (401, {"error": {"code": "invalid_api_key"}}, 401, "Key not accepted"),
    (429, {}, 429, "Qwen Cloud is busy"),
    (200, {"answers": {"mood": ANSWERS["mood"]}}, 502, "Can't reach Qwen Cloud"),
])
def test_a_miss_is_a_status_and_one_plain_line(proxy_module, stand, caplog, status, reply, expected, line):
    stand.status, stand.reply = status, reply
    with caplog.at_level(logging.DEBUG):
        assert _ask(proxy_module) == (expected, None)
    assert proxy_module.qwen_decision_line(expected) == line
    assert KEY not in caplog.text and "A guard watches you." not in caplog.text


def test_registered_on_the_saved_key_after_google_and_before_nano(proxy_module, monkeypatch):
    prov = proxy_module.decision_providers.REGISTRY["qwen"]
    assert (prov.name, prov.choice, prov.label) == ("Qwen Cloud", "qwen", "My Qwen Cloud key")
    monkeypatch.setitem(proxy_module._ks_keys, "qwen", None)
    assert prov.models() == [] and not prov.ready()
    monkeypatch.setitem(proxy_module._ks_keys, "qwen", KEY)
    assert prov.models() == ["decision-model"] and prov.ready()
    order = proxy_module.decision_wiring.service_ids()
    assert order.index("google") + 1 == order.index("qwen") == order.index("nano") - 1
    assert decision_test.STEP_NAMES["qwen"] == "Qwen Cloud" and proxy_module._answer_step("Qwen Cloud") == "qwen"
    assert proxy_module._paid_by("Qwen Cloud", "decision-model") == proxy_module.speed_tokens.UNKNOWN


def test_a_decision_from_skyrimnet_is_answered_by_qwen(proxy_module, test_client, stand, monkeypatch):
    for name in ("typesafe_api_key", "nano_api_key", "gemini_api_key", "perplexity_api_key"):
        monkeypatch.setattr(proxy_module, name, None)
    r = test_client.post("/v1/systemone", json={"model": "multiproxy/decisions", "state": "A guard watches you.", "questions": QUESTIONS})
    assert r.status_code == 200 and r.json()["answers"] == ANSWERS and len(stand.seen) == 1
