"""Inworld: chat from the router (a key source with its own `Basic` word and its own list address) and decisions from its Preview Decisions API (a registered decision step).

Stand-ins only: a small server on 127.0.0.1 that speaks Inworld's public pages (docs.inworld.ai/router, read 2026-11-23). No real key is used or printed, nothing real is called.
"""
import asyncio
import dataclasses
import json
import logging
import threading
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiohttp import web

import key_sources as ks
from tests.test_decision_order import deepseek, lines, local                  # noqa: F401,E402  (local is a fixture)

KEY = "QWxhZGRpbjpvcGVuc2VzYW1lRkFLRQ0000000000000000=="          # a stand-in: plain Base64, nothing a real account has
SRC = ks.BY_ID["inworld"]
QUESTIONS = {
    "angry": {"type": "noul", "instructions": "Is anyone angry?", "criteria": {"true": "Shouting", "false": "Calm"}},
    "topic": {"type": "choice", "instructions": "What is it about?", "criteria": {"gate": "A gate", "money": "Money", "other": None}},
    "tension": {"type": "score", "instructions": "How tense is it?", "criteria": ["calm", "uneasy", "heated", "violent"]},
}
LIST = {"models": [
    {"id": "openai/gpt-5.4", "endpoints": ["/v1/chat/completions", "/v1/responses"], "spec": {"outputModalities": ["text"]}},
    {"id": "inworld/models/gemma-4-26b-a4b-it", "endpoints": ["/v1/chat/completions"], "spec": {"outputModalities": ["text"]}},
    {"id": "openai/some-image-model", "endpoints": ["/v1/images/generations"], "spec": {"outputModalities": ["image"]}},
]}
DECISIONS_LIST = {"models": [
    {"id": "typesafe/jev-1.14", "spec": {"outputModalities": ["decisions"]}},
    {"id": "typesafe/jev", "spec": {"outputModalities": ["decisions"]}},
    {"id": "perplexity/pplx-decider-v1.3", "spec": {"outputModalities": ["decisions"]}},
    {"id": "openai/not-a-decision-model", "spec": {"outputModalities": ["text"]}},
]}


def answers_for(questions, conf=0.8):
    out = {}
    for name, q in questions.items():
        if q["type"] == "noul":
            out[name] = {"type": "noul", "noul": 0.9}
        elif q["type"] == "choice":
            keys = list(q["criteria"])
            out[name] = {"type": "choice", "choice": keys[0], "confidence": conf, "probabilities": {k: (conf if i == 0 else (1 - conf) / (len(keys) - 1)) for i, k in enumerate(keys)}}
        else:
            n = len(q["criteria"])
            out[name] = {"type": "score", "score": 1.4, "confidence": 0.7, "probabilities": {str(i): 1 / n for i in range(n)}}          # (no legend: the public page does not define one)
    return out


class StandIn:
    """Inworld look-alike: /v1/chat/completions, /llm/v1alpha/models, /alpha/decisions. Remembers what it was sent; `status` and `body` make it fail."""

    def __init__(self):
        self.status, self.body, self.text, self.calls = 200, None, None, []
        self.loop, self.runner, self.base = asyncio.new_event_loop(), None, ""
        ready = threading.Event()

        async def note(request):
            raw = await request.read()
            self.calls.append({"path": request.path, "query": request.query_string, "headers": {k.lower(): v for k, v in request.headers.items()}, "body": json.loads(raw) if raw else None})

        async def chat(request):
            await note(request)
            if self.text is not None:
                return web.Response(status=self.status, text=self.text)
            body = self.calls[-1]["body"]
            if body.get("stream"):
                resp = web.StreamResponse(headers={"Content-Type": "text/event-stream"})
                await resp.prepare(request)
                for piece in ("Hel", "lo"):
                    await resp.write(b"data: " + json.dumps({"choices": [{"index": 0, "delta": {"content": piece}, "finish_reason": None}]}).encode() + b"\n\n")
                await resp.write(b"data: " + json.dumps({"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 3, "completion_tokens": 2}}).encode() + b"\n\n")
                await resp.write(b"data: [DONE]\n\n")
                return resp
            if body.get("tools"):
                msg = {"role": "assistant", "content": "", "tool_calls": [{"id": "c1", "type": "function", "index": 0, "function": {"name": "look", "arguments": "{}"}}]}
                return web.json_response({"choices": [{"message": msg, "finish_reason": "tool_calls"}], "usage": {}})
            return web.json_response({"choices": [{"message": {"role": "assistant", "content": "pong"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 3, "completion_tokens": 1}})

        async def models(request):
            await note(request)
            if self.status != 200:
                return web.Response(status=self.status, text="nope")
            return web.json_response(DECISIONS_LIST if "decisions" in request.query_string else LIST)

        async def decisions(request):
            await note(request)
            if self.text is not None:
                return web.Response(status=self.status, text=self.text)
            if self.body is not None or self.status != 200:
                return web.json_response(self.body if self.body is not None else {"error": {"message": "the scene said too much", "type": "invalid_request"}}, status=self.status)
            return web.json_response({"model": "typesafe/jev-1.14", "answers": answers_for(self.calls[-1]["body"]["questions"]), "usage": {"input_tokens": 123, "output_tokens": 0}, "metadata": {"generation_id": "g"}})

        async def start():
            app = web.Application()
            app.router.add_post("/v1/chat/completions", chat)
            app.router.add_get("/llm/v1alpha/models", models)
            app.router.add_post("/alpha/decisions", decisions)
            self.runner = web.AppRunner(app)
            await self.runner.setup()
            site = web.TCPSite(self.runner, "127.0.0.1", 0)
            await site.start()
            self.base = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"
            ready.set()

        threading.Thread(target=lambda: (asyncio.set_event_loop(self.loop), self.loop.run_until_complete(start()), self.loop.run_forever()), daemon=True).start()
        ready.wait(5)

    def close(self):
        asyncio.run_coroutine_threadsafe(self.runner.cleanup(), self.loop).result(5)
        self.loop.call_soon_threadsafe(self.loop.stop)


@pytest.fixture
def inworld(proxy_module, monkeypatch):
    server = StandIn()
    local_src = dataclasses.replace(SRC, base_url=server.base + "/v1", models_url=server.base + "/llm/v1alpha/models?endpoints=/v1/chat/completions")
    monkeypatch.setitem(ks.BY_ID, "inworld", local_src)
    monkeypatch.setattr(ks, "SOURCES", tuple(local_src if s.id == "inworld" else s for s in ks.SOURCES))
    monkeypatch.setattr(proxy_module, "INWORLD_DECISIONS_URL", server.base + "/alpha/decisions")
    monkeypatch.setattr(proxy_module, "INWORLD_DECISION_LIST_URL", server.base + "/llm/v1alpha/models?output_modalities=decisions")
    monkeypatch.setattr(proxy_module, "auth", type("A", (), {"session": None, "is_ready": False, "last_error": None})())
    monkeypatch.setitem(proxy_module._ks_keys, "inworld", KEY)
    monkeypatch.setattr(proxy_module, "typesafe_api_key", None)
    monkeypatch.setattr(proxy_module, "nano_api_key", None)
    monkeypatch.setattr(proxy_module, "perplexity_api_key", None)
    proxy_module._ks_models_cache.clear()
    proxy_module.decision_providers.CACHE.pop("inworld", None)
    yield server, local_src
    server.close()
    proxy_module.decision_handles.provider_lines.clear()
    proxy_module.decision_handles.last_answer = None


MSGS = [{"role": "user", "content": "hi"}]


# ---- chat ------------------------------------------------------------------------------------------------------------------------------------
class TestChat:
    def test_the_source_is_what_the_docs_say(self):
        assert SRC.base_url == "https://api.inworld.ai/v1" and SRC.auth_scheme == "Basic" and SRC.prefix == "inworld/"
        assert SRC.models_url == "https://api.inworld.ai/llm/v1alpha/models?endpoints=/v1/chat/completions"
        assert SRC.paid and not SRC.account_in_key and SRC.tag == "pay as you go"

    @pytest.mark.asyncio
    async def test_a_plain_line_uses_basic_with_the_key_as_it_is(self, proxy_module, inworld):
        server, src = inworld
        direct, _ = proxy_module._ks_call_pair(src)
        text, _usage = await direct(None, MSGS, "openai/gpt-5.4", 50, temperature=0.5, top_k=40, logprobs=True)
        c = server.calls[0]
        assert text == "pong" and c["path"] == "/v1/chat/completions"
        assert c["headers"]["authorization"] == f"Basic {KEY}", "the key goes across exactly as pasted, never encoded again"
        assert c["body"]["model"] == "openai/gpt-5.4" and c["body"]["temperature"] == 0.5 and not ({"top_k", "logprobs"} & set(c["body"]))

    @pytest.mark.asyncio
    async def test_a_streamed_line_comes_through(self, proxy_module, inworld):
        server, src = inworld
        _, streaming = proxy_module._ks_call_pair(src)
        chunks = [c async for c in streaming(None, MSGS, "openai/gpt-5.4", 50)]
        text = "".join(chunks)
        assert "Hel" in text and "lo" in text and "[DONE]" in text
        assert server.calls[0]["headers"]["authorization"] == f"Basic {KEY}" and server.calls[0]["body"]["stream"] is True

    @pytest.mark.asyncio
    async def test_tools_pass_through(self, proxy_module, inworld):
        server, src = inworld
        tools = [{"type": "function", "function": {"name": "look", "parameters": {"type": "object", "properties": {}}}}]
        direct, _ = proxy_module._ks_call_pair(src)
        await direct(None, MSGS, "openai/gpt-5.4", 50, tools=tools, tool_choice="auto", parallel_tool_calls=False, n=2)
        sent = server.calls[0]["body"]
        assert sent["tools"] == tools and sent["tool_choice"] == "auto" and sent["parallel_tool_calls"] is False and "n" not in sent

    @pytest.mark.asyncio
    async def test_an_account_rate_limit_is_the_plain_429(self, proxy_module, inworld):
        from fastapi import HTTPException
        server, src = inworld
        server.status, server.text = 429, "Rate limit exceeded"
        direct, _ = proxy_module._ks_call_pair(src)
        with pytest.raises(HTTPException) as e:
            await direct(None, MSGS, "openai/gpt-5.4", 50)
        assert e.value.status_code == 429 and e.value.detail == "Inworld error · Inworld: Rate limit exceeded"

    def test_the_names_route_here_and_the_prefix_is_stripped(self, proxy_module):
        assert ks.match("inworld/openai/gpt-5.4") is SRC and ks.strip_prefix("inworld/openai/gpt-5.4") == "openai/gpt-5.4"
        assert proxy_module._resolve_model_name("inworld/inworld/models/gemma-4-26b-a4b-it") == "inworld/models/gemma-4-26b-a4b-it"
        assert proxy_module._provider_label_for("inworld/openai/gpt-5.4") == "Inworld"

    @pytest.mark.asyncio
    async def test_the_list_shows_only_chat_models_and_asks_the_right_place(self, proxy_module, inworld):
        server, src = inworld
        st = await proxy_module._ks_status(src, force=True)
        assert st["state"] == "ok" and st["status"] == "Key saved: 2 models available"
        assert [m[0] for m in st["models"]] == ["inworld/inworld/models/gemma-4-26b-a4b-it", "inworld/openai/gpt-5.4"]
        c = server.calls[0]
        assert c["path"] == "/llm/v1alpha/models" and "chat/completions" in c["query"] and c["headers"]["authorization"] == f"Basic {KEY}"

    @pytest.mark.asyncio
    async def test_a_refused_key_says_so_and_a_missing_key_is_off(self, proxy_module, inworld):
        server, src = inworld
        server.status = 401
        st = await proxy_module._ks_status(src, force=True)
        assert st["state"] == "warn" and st["status"] == "Key not accepted · Inworld didn't accept this key. Make a new one at platform.inworld.ai and paste it here."
        proxy_module._ks_keys["inworld"] = None
        st = await proxy_module._ks_status(src, force=True)
        assert st["state"] == "off" and st["status"] == "No key yet"

    def test_a_pasted_key_with_spaces_or_the_word_basic_is_refused_before_saving(self):
        assert ks.key_problem(SRC, "Basic abc123") == ks.INWORLD_KEY_WRONG and ks.key_problem(SRC, "abc\n123") == ks.INWORLD_KEY_WRONG
        assert ks.key_problem(SRC, KEY) is None and ks.key_problem(ks.BY_ID["groq"], "gsk_x y") is None

    def test_the_key_route_saves_and_refuses(self, proxy_module, test_client, inworld):
        assert test_client.post("/config/inworld-key", json={"key": "Basic xyz"}).status_code == 400
        assert test_client.post("/config/inworld-key", json={"key": KEY}).json() == {"status": "saved"} and proxy_module._ks_keys["inworld"] == KEY
        assert test_client.post("/config/inworld-key", json={"key": ""}).json() == {"status": "cleared"} and proxy_module._ks_keys["inworld"] is None

    @pytest.mark.asyncio
    async def test_the_providers_tab_entry(self, proxy_module, inworld):
        entry = next(e for e in await proxy_module._dashboard_providers() if e["id"] == "inworld")
        assert (entry["group"], entry["tag"], entry["pill"]) == ("key", "pay as you go", "Inworld") and entry["keyEndpoint"] == "/config/inworld-key" and entry["live"] is True
        assert proxy_module._COST_CLASS_BY_PROVIDER["Inworld"] == proxy_module.routing.CLASS_PAID

    def test_the_saved_key_never_reaches_the_log(self, proxy_module, inworld):
        assert KEY not in proxy_module._redact_text(f"headers were Authorization: Basic {KEY} end") and "REDACTED" in proxy_module._redact_text(f"Basic {KEY}")
        proxy_module._ks_keys["inworld"] = None
        assert proxy_module._exact_secrets() == []


# ---- decisions -------------------------------------------------------------------------------------------------------------------------------
def call(proxy_module, state, questions, model="typesafe/jev"):
    return asyncio.run(proxy_module.call_inworld_decisions(model, state, questions, "t"))


def ask(test_client, body=None):
    return test_client.post("/v1/systemone", json=body or {"model": "typesafe/jev-latest", "state": {"scene": "A gate", "speaker": "Aela"}, "questions": QUESTIONS})


class TestDecisions:
    def test_the_address_the_word_and_the_body(self, proxy_module, inworld):
        server, _ = inworld
        status, body, _ = call(proxy_module, {"scene": "A gate"}, QUESTIONS)
        c = server.calls[0]
        assert status == 200 and c["path"] == "/alpha/decisions" and c["headers"]["authorization"] == f"Basic {KEY}"
        assert set(c["body"]) == {"model", "state", "questions"} and c["body"]["model"] == "typesafe/jev" and c["body"]["questions"] == QUESTIONS
        assert proxy_module.INWORLD_DECISIONS_URL.startswith("http://127.0.0.1")           # (the real one is checked below)

    def test_the_real_addresses(self):
        import multiproxy
        src = open(multiproxy.__file__, encoding="utf-8").read()
        assert 'INWORLD_DECISIONS_URL = "https://api.inworld.ai/alpha/decisions"' in src
        assert 'INWORLD_DECISION_LIST_URL = "https://api.inworld.ai/llm/v1alpha/models?output_modalities=decisions"' in src

    def test_every_kind_comes_back_in_its_own_kind_and_a_missing_legend_is_rebuilt(self, proxy_module, inworld):
        status, body, _ = call(proxy_module, "words", QUESTIONS)
        got = json.loads(body)
        assert status == 200 and got["model"] == "typesafe/jev-1.14" and got["usage"] == {"input_tokens": 123, "output_tokens": 0}
        assert got["answers"]["angry"] == {"type": "noul", "noul": 0.9} and got["answers"]["topic"]["choice"] == "gate"
        assert got["answers"]["tension"]["legend"] == {"0": "calm", "1": "uneasy", "2": "heated", "3": "violent"} and got["answers"]["tension"]["confidence"] == 0.7

    @pytest.mark.parametrize("why,state,questions", [
        ("a picture that is a web address", {"p": {"type": "image_url", "image_url": {"url": "https://x/y.png"}}}, QUESTIONS),
        ("no state", {}, QUESTIONS),
        ("a field Inworld does not have", "s", {"q": {"type": "noul", "instructions": "x", "threshold": 0.5}}),
        ("no instructions", "s", {"q": {"type": "noul"}}),
        ("a kind it does not have", "s", {"q": {"type": "number", "instructions": "x"}}),
        ("a score with one level", "s", {"q": {"type": "score", "instructions": "x", "criteria": ["only"]}}),
        ("a choice written as a list", "s", {"q": {"type": "choice", "instructions": "x", "criteria": ["a", "b"]}}),
    ])
    def test_what_it_cannot_take_is_passed_on_and_never_sent(self, proxy_module, inworld, why, state, questions):
        server, _ = inworld
        assert call(proxy_module, state, questions)[0] == proxy_module.INWORLD_NOT_MAPPED and server.calls == [], why

    @pytest.mark.parametrize("status,line", [
        (401, "Key not accepted · Inworld didn't accept the key."), (402, "No Inworld credits left · Inworld has no credits left."), (429, "Inworld limit reached · Inworld is rate limited right now."),
        (404, "Inworld preview unavailable · Inworld's Decisions preview isn't there anymore."), (500, "Can't reach Inworld · Inworld didn't answer."), (598, "No reply in time · Inworld didn't answer in time."), (422, "Inworld can't answer · Inworld can't take this decision."),
    ])
    def test_the_card_lines(self, proxy_module, status, line):
        assert proxy_module.inworld_decision_line(status) == line

    @pytest.mark.parametrize("status", [401, 402, 404, 429, 502, 504])
    def test_an_error_is_a_status_and_never_a_crash_and_its_words_stay_out_of_the_log(self, proxy_module, inworld, caplog, status):
        server, _ = inworld
        server.status = status
        with caplog.at_level(logging.INFO):
            got = call(proxy_module, "words", QUESTIONS)
        assert got[0] == status and got[1] == b""
        assert "the scene said too much" not in caplog.text and KEY not in caplog.text
        if status == 404:
            assert "preview may have changed" in caplog.text

    def test_a_plain_text_429_is_still_a_429(self, proxy_module, inworld):
        server, _ = inworld
        server.status, server.text = 429, "Rate limit exceeded"
        assert call(proxy_module, "words", QUESTIONS)[0] == 429

    def test_a_changed_shape_is_a_miss_not_a_crash(self, proxy_module, inworld, caplog):
        server, _ = inworld
        for broken in ({"answers": {}}, {"nope": 1}, {"answers": {"angry": {"type": "noul", "noul": "yes"}}}, ["list"]):
            server.body = broken
            assert call(proxy_module, "words", QUESTIONS)[0] == 502
        server.body = {"answers": {**answers_for(QUESTIONS), "topic": {"type": "choice", "choice": "not-an-option", "confidence": 0.5, "probabilities": {}}}}
        assert call(proxy_module, "words", QUESTIONS)[0] == 502

    def test_the_models_are_read_live_and_only_decision_models_count(self, proxy_module, inworld):
        server, _ = inworld
        assert asyncio.run(proxy_module._read_inworld_decision_models()) == ["typesafe/jev-1.14", "typesafe/jev", "perplexity/pplx-decider-v1.3"]
        c = server.calls[0]
        assert "output_modalities=decisions" in c["query"] and c["headers"]["authorization"] == f"Basic {KEY}"
        server.status = 500
        assert asyncio.run(proxy_module._read_inworld_decision_models()) == []
        proxy_module._ks_keys["inworld"] = None
        assert asyncio.run(proxy_module._read_inworld_decision_models()) == []

    def test_the_default_is_jev_when_the_list_has_it(self, proxy_module):
        d = proxy_module._inworld_decision_default
        assert d(["perplexity/x", "typesafe/jev-1.14", "typesafe/jev"]) == "typesafe/jev" and d(["a/b", "typesafe/jev-1.14"]) == "typesafe/jev-1.14" and d(["a/b"]) == "a/b" and d([]) == ""

    def test_it_is_in_the_list_only_with_a_key_and_a_decision_model(self, proxy_module, inworld):
        prov = proxy_module.decision_providers.REGISTRY["inworld"]
        assert (prov.choice, prov.label, prov.name) == ("inworld", "My Inworld key", "Inworld Decisions") and "inworld" in proxy_module.decision_wiring.answer_first_choices()
        asyncio.run(proxy_module.decision_providers.refresh(force=True))
        assert prov.ready() and prov.models()[0] == "typesafe/jev-1.14"
        proxy_module._ks_keys["inworld"] = None
        assert not prov.ready()
        proxy_module._ks_keys["inworld"] = KEY
        inworld[0].status = 500
        asyncio.run(proxy_module.decision_providers.refresh(force=True))
        assert not prov.ready(), "a key with no decision model on its list leaves the row off"

    def test_the_default_order_puts_it_after_typesafe_and_before_perplexity(self, proxy_module):
        assert proxy_module.decision_wiring.DECISION_ORDER == ("local", "typesafe", "inworld", "perplexity", "google", "qwen", "nano")

    def test_a_whole_decision_goes_to_it_and_the_speeds_row_names_it(self, proxy_module, test_client, inworld, monkeypatch):
        monkeypatch.setattr(proxy_module.decision_handles.engine, "installed", lambda key=None: False)
        asyncio.run(proxy_module.decision_providers.refresh(force=True))
        proxy_module._save_config({"decisions": {"decision_order": ["inworld", "nano"], "ask_when_unsure": False}})
        r = ask(test_client)
        assert r.status_code == 200 and r.json()["answers"]["topic"]["choice"] == "gate"
        assert inworld[0].calls[-1]["body"]["model"] == "typesafe/jev-1.14" or inworld[0].calls[-1]["body"]["model"] == "typesafe/jev"
        assert proxy_module.decision_handles.last_answer["by"] == "Inworld Decisions"

    def test_a_miss_is_one_plain_line_and_the_next_answerer_takes_it(self, proxy_module, test_client, inworld, monkeypatch):
        monkeypatch.setattr(proxy_module.decision_handles.engine, "installed", lambda key=None: False)
        asyncio.run(proxy_module.decision_providers.refresh(force=True))
        inworld[0].status = 404
        proxy_module._save_config({"decisions": {"decision_order": ["inworld", "nano"]}})
        monkeypatch.setattr(proxy_module, "nano_api_key", "sk-nano-FAKE")
        nano = AsyncMock(return_value=(200, json.dumps({"model": "m", "answers": answers_for(QUESTIONS), "usage": {}}).encode(), "application/json"))
        with patch.object(proxy_module, "call_nano_systemone", nano):
            assert ask(test_client).status_code == 200
        assert nano.await_count == 1
        assert proxy_module.decision_handles.provider_lines["inworld"] == "Inworld preview unavailable · Inworld's Decisions preview isn't there anymore. Another AI answered instead."

    def test_a_new_key_forgets_the_old_miss_and_the_old_list(self, proxy_module, test_client, inworld):
        proxy_module.decision_handles.provider_lines["inworld"] = "Inworld didn't accept the key. Another AI answered instead."
        proxy_module.decision_providers.CACHE["inworld"] = (1e12, ["stale/model"])
        test_client.post("/config/inworld-key", json={"key": KEY})
        assert "inworld" not in proxy_module.decision_handles.provider_lines and "inworld" not in proxy_module.decision_providers.CACHE

    def test_the_decision_test_knows_its_name(self):
        import decision_test
        assert decision_test.STEP_NAMES["inworld"] == "Inworld"


class TestTheVoiceFollowsTheKey:
    def test_a_new_or_removed_key_makes_the_voice_clone_again(self, proxy_module, test_client, inworld):
        with patch.object(proxy_module.voice_handles.cloud, "forget") as forget:
            test_client.post("/config/inworld-key", json={"key": KEY})
            test_client.post("/config/inworld-key", json={"key": ""})
            test_client.post("/config/groq-key", json={"key": "gsk_abcdefgh12345678"})
        assert forget.call_count == 2, "only Inworld's key does it"

    def test_the_voice_slots_come_from_the_request_line_with_a_safe_four(self, proxy_module):
        assert SRC.limit_default == 4
