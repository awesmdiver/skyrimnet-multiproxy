"""Your own provider (2026-12-05): any service that speaks OpenAI's shape, from a name, a web address and a key (key_sources.py, "the player's own providers").

A real stand-in OpenAI-style server on 127.0.0.1 (a port of its own), no real service and no real key: saving and removing one, the name-to-prefix rule and its clashes, a request
routed to it (the model list and a chat reply, streamed and not), the key never in the log or in a shared setup, and both warnings (key not accepted, address not reached).
"""
import asyncio
import json
import logging
import socket
import threading
from unittest.mock import MagicMock, patch

import pytest
from aiohttp import web

import key_sources as ks

KEY = "own-test-key-0123456789abcdef"


class StandIn:
    """An OpenAI-style service on 127.0.0.1: GET /v1/models and POST /v1/chat/completions, both refusing any key but KEY (401). Remembers what it was sent."""

    def __init__(self):
        self.seen = []
        self.loop = asyncio.new_event_loop()
        self.port = None
        ready = threading.Event()
        self.thread = threading.Thread(target=self._run, args=(ready,), daemon=True)
        self.thread.start()
        ready.wait(10)

    def _run(self, ready):
        asyncio.set_event_loop(self.loop)
        app = web.Application()
        app.router.add_get("/v1/models", self._models)
        app.router.add_post("/v1/chat/completions", self._chat)
        self.runner = web.AppRunner(app)
        self.loop.run_until_complete(self.runner.setup())
        site = web.TCPSite(self.runner, "127.0.0.1", 0)
        self.loop.run_until_complete(site.start())
        self.port = site._server.sockets[0].getsockname()[1]
        ready.set()
        self.loop.run_forever()

    def _ok(self, request) -> bool:
        return request.headers.get("Authorization") == f"Bearer {KEY}"

    async def _models(self, request):
        self.seen.append(("models", request.headers.get("Authorization"), None))
        if not self._ok(request):
            return web.json_response({"error": {"message": "Invalid API key"}}, status=401)
        return web.json_response({"object": "list", "data": [{"id": "qwen-plus"}, {"id": "qwen-max"}]})

    async def _chat(self, request):
        body = await request.json()
        self.seen.append(("chat", request.headers.get("Authorization"), body))
        if not self._ok(request):
            return web.json_response({"error": {"message": "Invalid API key"}}, status=401)
        if not body.get("stream"):
            return web.json_response({"id": "x", "object": "chat.completion", "model": body["model"],
                                      "choices": [{"index": 0, "message": {"role": "assistant", "content": "Hail, traveller."}, "finish_reason": "stop"}],
                                      "usage": {"prompt_tokens": 5, "completion_tokens": 3, "total_tokens": 8}})
        resp = web.StreamResponse(headers={"Content-Type": "text/event-stream"})
        await resp.prepare(request)
        for word in ("Hail, ", "traveller."):
            chunk = {"id": "x", "object": "chat.completion.chunk", "model": body["model"], "choices": [{"index": 0, "delta": {"content": word}, "finish_reason": None}]}
            await resp.write(f"data: {json.dumps(chunk)}\n\n".encode())
        await resp.write(b'data: {"id":"x","object":"chat.completion.chunk","choices":[{"index":0,"delta":{},"finish_reason":"stop"}]}\n\n')
        await resp.write(b"data: [DONE]\n\n")
        return resp

    @property
    def address(self) -> str:
        return f"http://127.0.0.1:{self.port}/v1"

    def close(self):
        asyncio.run_coroutine_threadsafe(self.runner.cleanup(), self.loop).result(10)
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.thread.join(10)


@pytest.fixture()
def standin():
    s = StandIn()
    yield s
    s.close()


@pytest.fixture()
def own(proxy_module):
    """No own providers before or after the test (they live in module tables)."""
    ks.set_own([])
    proxy_module._own_sync_tables()
    with patch.object(proxy_module, "auth", MagicMock(session=None)):          # (each call opens its own session, as the key providers' tests do)
        yield proxy_module
    for s in ks.own_sources():
        proxy_module._ks_keys.pop(s.id, None)
    ks.set_own([])
    proxy_module._own_sync_tables()


def _save(client, **body):
    return client.post("/config/own-provider", json={"name": "Sky Cloud", "key": KEY, **body})


def _closed_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


# ---- the name becomes the prefix --------------------------------------------------------------------------------------------------------------------------
def test_the_name_becomes_the_prefix():
    assert ks.own_slug("Sky Cloud") == "skycloud"
    assert ks.own_slug("  My-Server #2! ") == "myserver2"
    assert ks.own_slug("???") == ""
    assert ks.address_ok("https://dashscope-intl.aliyuncs.com/compatible-mode/v1/") and ks.address_ok("http://192.168.1.20:8080/v1")
    assert not ks.address_ok("ftp://example.com") and not ks.address_ok("example.com/v1") and not ks.address_ok("https://")


@pytest.mark.parametrize("name", ["OpenAI", "Mistral", "groq", "Claude", "Ollama", "Local", "G.L.M.", "Kilo Gateway", "Qwen Cloud", "QwenCloud", "qwen"])
def test_a_name_that_clashes_with_a_built_in_provider_is_refused(own, test_client, standin, name):
    r = _save(test_client, name=name, address=standin.address)
    assert r.status_code == 400 and r.json()["detail"].startswith("Name already used")
    assert not ks.own_sources() and not [c for c in standin.seen]          # nothing saved, nothing asked


def test_a_second_one_with_the_same_prefix_is_refused_but_more_than_one_is_fine(own, test_client, standin):
    assert _save(test_client, address=standin.address).status_code == 200
    r = _save(test_client, name="sky-cloud", address=standin.address)
    assert r.status_code == 400 and "You already have" in r.json()["detail"] and "`skycloud`" in r.json()["detail"]
    assert _save(test_client, name="Friend's server", address=standin.address).status_code == 200
    assert [s.id for s in ks.own_sources()] == ["skycloud", "friendsserver"]


@pytest.mark.parametrize("body,lead", [({"address": "ftp://x.example"}, "Web address looks wrong"), ({"key": ""}, "Key needed"), ({"name": " !! "}, "Name needed"),
                                       ({"key": "two words"}, "Key looks wrong")])
def test_boxes_that_cannot_be_saved_say_why(own, test_client, standin, body, lead):
    r = _save(test_client, **{"address": standin.address, **body})
    assert r.status_code == 400 and r.json()["detail"].startswith(lead) and not ks.own_sources()


# ---- saving, the models, a request ------------------------------------------------------------------------------------------------------------------------
def test_saving_one_lists_its_models_and_writes_it_with_the_other_keys(own, test_client, standin):
    r = _save(test_client, address=standin.address + "/")
    assert r.status_code == 200
    e = r.json()["entry"]
    assert (e["id"], e["pill"], e["group"], e["own"], e["state"], e["hasKey"], e["testable"]) == ("skycloud", "Sky Cloud", "key", True, "ok", True, True)
    assert e["models"] == [["skycloud/qwen-max", "qwen-max", ""], ["skycloud/qwen-plus", "qwen-plus", ""]] and e["address"] == standin.address
    assert e["refreshEndpoint"] == "/config/own-provider/skycloud/models" and test_client.get(e["refreshEndpoint"]).json()["state"] == "ok"
    saved = own._load_config()[ks.OWN_CONFIG]
    assert saved == [{"id": "skycloud", "name": "Sky Cloud", "address": standin.address, "key": KEY}]
    # the page lists it with the others, and so do /v1/models and the provider tables
    assert any(p["id"] == "skycloud" for p in asyncio.run(own._dashboard_providers()))
    assert {"skycloud/qwen-plus", "skycloud/qwen-max"} <= {m["id"] for m in test_client.get("/v1/models").json()["data"]}
    assert own._PROVIDER_SHORT["skycloud"] == "Sky Cloud" and own._PICKER_INFO["skycloud"][0] == "key"
    assert own._provider_label_for("skycloud/qwen-plus") == "Sky Cloud" and own._resolve_model_name("skycloud/qwen-plus") == "qwen-plus"
    assert own._task_payment("skycloud/qwen-plus") == "unknown" and own._paid_by("Sky Cloud", "qwen-plus") == own.speed_tokens.UNKNOWN          # Cost unknown


def test_replacing_keeps_the_key_when_the_box_is_empty_and_remove_takes_it_away(own, test_client, standin):
    _save(test_client, address=standin.address)
    r = test_client.post("/config/own-provider", json={"old": "skycloud", "name": "Sky Intl", "address": standin.address, "key": ""})
    assert r.status_code == 200 and r.json()["entry"]["id"] == "skyintl"
    assert [s.id for s in ks.own_sources()] == ["skyintl"] and own._ks_keys["skyintl"] == KEY and "skycloud" not in own._ks_keys
    assert "skycloud" not in own._PROVIDER_SHORT and r.json()["entry"]["state"] == "ok"
    r = test_client.post("/config/own-provider/remove", json={"id": "skyintl"})
    assert r.status_code == 200 and not ks.own_sources() and "skyintl" not in own._ks_keys and "skyintl" not in own._PICKER_INFO
    assert ks.OWN_CONFIG not in own._load_config() and ks.match("skyintl/qwen-plus") is None


def test_loaded_again_at_start_from_config():
    cfg = {ks.OWN_CONFIG: [{"id": "x", "name": "Sky Cloud", "address": "https://a.example/v1", "key": "k"}, {"name": "Mistral", "address": "https://b.example", "key": "k"},
                           {"name": "Bad", "address": "nope", "key": "k"}, "junk"]}
    got = ks.own_from_config(cfg)
    assert [(s.id, s.prefix, s.base_url, k) for s, k in got] == [("skycloud", "skycloud/", "https://a.example/v1", "k")]


def test_a_chat_request_goes_to_the_address_with_the_key_streamed_and_not(own, test_client, standin):
    _save(test_client, address=standin.address)
    r = test_client.post("/v1/chat/completions", json={"model": "skycloud/qwen-plus", "messages": [{"role": "user", "content": "Hello"}], "max_tokens": 50})
    assert r.status_code == 200, r.text
    assert r.json()["choices"][0]["message"]["content"] == "Hail, traveller."
    r = test_client.post("/v1/chat/completions", json={"model": "skycloud/qwen-max", "messages": [{"role": "user", "content": "Hello"}], "stream": True})
    assert r.status_code == 200 and "Hail, " in r.text and "traveller." in r.text
    chats = [x for x in standin.seen if x[0] == "chat"]
    assert [c[2]["model"] for c in chats] == ["qwen-plus", "qwen-max"] and all(c[1] == f"Bearer {KEY}" for c in chats)
    assert not chats[0][2].get("stream") and chats[1][2]["stream"] is True


# ---- the two warnings -------------------------------------------------------------------------------------------------------------------------------------
def test_a_key_the_service_refuses_says_key_not_accepted(own, test_client, standin):
    e = _save(test_client, address=standin.address, key="wrong-key-0123456789").json()["entry"]
    assert (e["state"], e["problem"], e["testable"]) == ("warn", "refused", False)
    assert e["status"] == "Key not accepted · Sky Cloud said no to this key. Check it, then press **Save**."


def test_an_address_where_nothing_answers_says_address_not_reached(own, test_client):
    port = _closed_port()
    e = _save(test_client, address=f"http://127.0.0.1:{port}/v1").json()["entry"]
    assert (e["state"], e["problem"], e["testable"]) == ("warn", "unreachable", False)
    assert e["status"] == f"Address not reached · Check `127.0.0.1:{port}` in the service's docs, then press **Save**."


# ---- the key stays secret ---------------------------------------------------------------------------------------------------------------------------------
def test_the_key_never_reaches_the_log(own, test_client, standin, caplog):
    caplog.set_level(logging.DEBUG)
    _save(test_client, address=standin.address)
    test_client.post("/v1/chat/completions", json={"model": "skycloud/qwen-plus", "messages": [{"role": "user", "content": "Hi"}]})
    _save(test_client, old="skycloud", address=standin.address, key="wrong-key-0123456789")
    assert KEY not in caplog.text and "wrong-key-0123456789" not in caplog.text
    assert "Sky Cloud" in caplog.text
    _save(test_client, old="skycloud", address=standin.address)
    assert KEY not in own._redact_text(f"the service said: bad key {KEY}")          # (a service's message that repeats the key is masked too)


def test_the_page_never_carries_the_key(own, test_client, standin):
    _save(test_client, address=standin.address)
    assert KEY not in test_client.get("/").text and KEY not in json.dumps(asyncio.run(own._dashboard_providers()))


def test_a_shared_setup_never_carries_the_key_or_the_address(own, test_client, standin, tmp_path, monkeypatch):
    _save(test_client, address=standin.address)
    out = tmp_path / "mine.mpsetup"
    monkeypatch.setattr(own.local_models, "save_file_dialog", lambda *a, **k: str(out))
    monkeypatch.setattr(own, "_routing_settings", lambda: {"routes": {"dialogue": {"ais": ["skycloud/qwen-plus"], "how": "order"}}})
    assert test_client.post("/config/setup/save").json() == {"saved": True}
    text = out.read_text(encoding="utf-8")
    assert "skycloud/qwen-plus" in text and KEY not in text and "127.0.0.1" not in text


def test_the_card_says_where_to_suggest_a_service_that_does_not_work_like_openai(test_client):
    """(2026-12-05) The card's last line, always shown: the public repo's feature-request form, in a new tab, with nothing about the player in the address."""
    import own_provider_ui
    url = "https://github.com/awesmdiver/skyrimnet-multiproxy/issues/new?template=feature_request.yml&title=New%20provider%3A%20"
    assert own_provider_ui.SUGGEST_URL == url
    html = test_client.get("/").text
    assert own_provider_ui.WORDS["suggest"] == "Your service doesn't work like OpenAI's?" and own_provider_ui.WORDS["suggestLink"] == "Suggest it on GitHub ›"
    assert '"suggest": ' + json.dumps(own_provider_ui.WORDS["suggest"]) in html and '"suggestLink": ' + json.dumps(own_provider_ui.WORDS["suggestLink"]) in html
    assert "const OWN_SUGGEST_URL = " + json.dumps(url) + ";" in html
    assert "target=\"_blank\" rel=\"noopener\">' + esc(OWN.suggestLink)" in html and "pgFootHTML() : '') + ownSuggestHTML();" in html
