"""Qwen Cloud as a built-in "paste a key" provider (2026-12-05): a key works in one region only, and MultiProxy finds it without asking the player.

Stand-ins only: one OpenAI-style server on 127.0.0.1 serving three "regions" (/sg, /us, /cn) in place of Alibaba's addresses, no real service and no real key. The region search
(first region refuses, the second accepts and is remembered, the third is never asked), every region refusing (the warning), a request going to the remembered region, the key
never in the log, the page or a shared setup, and the picker entry.
"""
import asyncio
import json
import logging
import threading
from unittest.mock import MagicMock, patch

import pytest
from aiohttp import web

import key_sources as ks

KEY = "sk-ws-qwen-test-key-0123456789abcdef"
SRC = ks.BY_ID["qwen"]


class Regions:
    """GET /<region>/models and POST /<region>/chat/completions: a region in `accepts` takes KEY, every other answer is 401 invalid_api_key (as Alibaba's other regions do)."""

    def __init__(self):
        self.seen = []
        self.accepts = set()
        self.loop = asyncio.new_event_loop()
        ready = threading.Event()
        self.thread = threading.Thread(target=self._run, args=(ready,), daemon=True)
        self.thread.start()
        ready.wait(10)

    def _run(self, ready):
        asyncio.set_event_loop(self.loop)
        app = web.Application()
        app.router.add_get("/{region}/models", self._models)
        app.router.add_post("/{region}/chat/completions", self._chat)
        self.runner = web.AppRunner(app)
        self.loop.run_until_complete(self.runner.setup())
        site = web.TCPSite(self.runner, "127.0.0.1", 0)
        self.loop.run_until_complete(site.start())
        self.port = site._server.sockets[0].getsockname()[1]
        ready.set()
        self.loop.run_forever()

    def _ok(self, request) -> bool:
        return request.match_info["region"] in self.accepts and request.headers.get("Authorization") == f"Bearer {KEY}"

    @staticmethod
    def _refused():
        return web.json_response({"error": {"message": "Incorrect API key provided.", "type": "invalid_request_error", "code": "invalid_api_key"}}, status=401)

    async def _models(self, request):
        self.seen.append(("models", request.match_info["region"], request.headers.get("Authorization")))
        if not self._ok(request):
            return self._refused()
        return web.json_response({"object": "list", "data": [{"id": "qwen-plus"}, {"id": "qwen-flash"}, {"id": "text-embedding-v4"}, {"id": "qwen3-tts-flash"}]})

    async def _chat(self, request):
        body = await request.json()
        self.seen.append(("chat", request.match_info["region"], request.headers.get("Authorization"), body))
        if not self._ok(request):
            return self._refused()
        return web.json_response({"id": "x", "object": "chat.completion", "model": body["model"],
                                  "choices": [{"index": 0, "message": {"role": "assistant", "content": "Hail, traveller."}, "finish_reason": "stop"}],
                                  "usage": {"prompt_tokens": 5, "completion_tokens": 3, "total_tokens": 8}})

    def address(self, region: str) -> str:
        return f"http://127.0.0.1:{self.port}/{region}"

    def close(self):
        asyncio.run_coroutine_threadsafe(self.runner.cleanup(), self.loop).result(10)
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.thread.join(10)


@pytest.fixture()
def regions(proxy_module, monkeypatch):
    r = Regions()
    monkeypatch.setitem(ks.REGIONS, "qwen", [r.address("sg"), r.address("us"), r.address("cn")])          # in place of Singapore, the US and Beijing
    with patch.object(proxy_module, "auth", MagicMock(session=None)):
        yield r
    r.close()


def _save_and_look(client):
    assert client.post("/config/qwen-key", json={"key": KEY}).json() == {"status": "saved"}
    return client.get("/config/qwen-models").json()          # (what the panel does right after Save)


def test_the_picker_offers_it_like_the_other_keys(proxy_module):
    by = {e["id"]: e for e in asyncio.run(proxy_module._dashboard_providers())}
    e = by["qwen"]
    assert (e["pill"], e["group"], e["tag"], e["keyEndpoint"], e["refreshEndpoint"]) == ("Qwen Cloud", "key", "pay as you go", "/config/qwen-key", "/config/qwen-models")
    assert (e["state"], e["status"], e["hasKey"]) == ("off", "No key yet", False) and "home.qwencloud.com/api-keys" in e["help"] and "(More in Help)" in e["help"]
    assert ks.match("qwen/qwen-plus") is SRC and ks.strip_prefix("qwen/qwen-plus") == "qwen-plus" and ks.match("nano/qwen/qwen3") is None
    assert proxy_module._paid_by("Qwen Cloud", "qwen-plus") == proxy_module.speed_tokens.UNKNOWN          # Cost unknown, like your own providers
    assert ks.REGIONS["qwen"][0] == SRC.base_url


def test_the_real_region_list_is_singapore_then_the_us_then_beijing():
    hosts = [ks.own_host(a) for a in ks.REGIONS["qwen"]]
    assert hosts == ["ap-southeast-1.maas.qwencloudapi.com", "dashscope-intl.aliyuncs.com", "us-east-1.maas.qwencloudapi.com", "dashscope-us.aliyuncs.com",
                     "cn-beijing.maas.qwencloudapi.com", "dashscope.aliyuncs.com"]
    assert all(a.startswith("https://") and a.endswith("/compatible-mode/v1") for a in ks.REGIONS["qwen"])


def test_the_first_region_refuses_the_second_accepts_and_is_remembered(proxy_module, test_client, regions):
    regions.accepts = {"us"}
    st = _save_and_look(test_client)
    assert st["state"] == "ok" and [m[0] for m in st["models"]] == ["qwen/qwen-flash", "qwen/qwen-plus"]          # (not the embedding or speech models)
    assert [(s[0], s[1]) for s in regions.seen if s[0] == "models"][:2] == [("models", "sg"), ("models", "us")]
    assert not any(s[1] == "cn" for s in regions.seen)                                                              # the third is never asked
    assert proxy_module._load_config()["qwen_region"] == regions.address("us") and ks.region_address(SRC, KEY) == regions.address("us")
    # a reply goes to the remembered region, with the key
    regions.seen.clear()
    r = test_client.post("/v1/chat/completions", json={"model": "qwen/qwen-plus", "messages": [{"role": "user", "content": "Hello"}], "max_tokens": 50})
    assert r.status_code == 200 and r.json()["choices"][0]["message"]["content"] == "Hail, traveller."
    chats = [s for s in regions.seen if s[0] == "chat"]
    assert [(c[1], c[2], c[3]["model"]) for c in chats] == [("us", f"Bearer {KEY}", "qwen-plus")]
    # the next look asks only the remembered region
    regions.seen.clear()
    assert test_client.get("/config/qwen-models").json()["state"] == "ok" and {s[1] for s in regions.seen} == {"us"}


def test_every_region_refusing_says_key_not_accepted(proxy_module, test_client, regions):
    regions.accepts = set()
    st = _save_and_look(test_client)
    assert (st["state"], st["testable"]) == ("warn", False)
    assert st["status"] == "Key not accepted · Qwen Cloud said no to this key in every region. Check it, then press **Save**."
    assert [s[1] for s in regions.seen] == ["sg", "us", "cn"] and ks.region_address(SRC, KEY) is None and "qwen_region" not in proxy_module._load_config()
    regions.seen.clear()
    test_client.get("/")          # (the dashboard right after does not ask all three again)
    assert asyncio.run(proxy_module._ks_status(SRC))["status"].startswith("Key not accepted") and regions.seen == []


def test_a_new_key_looks_again_and_clearing_forgets_the_region(proxy_module, test_client, regions):
    regions.accepts = {"cn"}
    assert _save_and_look(test_client)["state"] == "ok" and ks.region_address(SRC, KEY) == regions.address("cn")
    assert test_client.post("/config/qwen-key", json={"key": ""}).json() == {"status": "cleared"}
    assert ks.region_address(SRC, KEY) is None and "qwen_region" not in proxy_module._load_config()
    # a region in config.json that is not one of the source's own is never used
    ks.remember_region(SRC, KEY, "https://somewhere-else.example/v1")
    assert ks.region_address(SRC, KEY) is None and ks.split_key(SRC, KEY) == (regions.address("sg"), KEY)


def test_the_key_never_reaches_the_log_the_page_or_a_shared_setup(proxy_module, test_client, regions, caplog, tmp_path, monkeypatch):
    caplog.set_level(logging.DEBUG)
    regions.accepts = {"us"}
    _save_and_look(test_client)
    test_client.post("/v1/chat/completions", json={"model": "qwen/qwen-plus", "messages": [{"role": "user", "content": "Hi"}]})
    assert KEY not in caplog.text and "Qwen Cloud" in caplog.text
    assert KEY not in test_client.get("/").text and KEY not in json.dumps(asyncio.run(proxy_module._dashboard_providers()))
    out = tmp_path / "mine.mpsetup"
    monkeypatch.setattr(proxy_module.local_models, "save_file_dialog", lambda *a, **k: str(out))
    monkeypatch.setattr(proxy_module, "_routing_settings", lambda: {"routes": {"dialogue": {"ais": ["qwen/qwen-plus"], "how": "order"}}})
    assert test_client.post("/config/setup/save").json() == {"saved": True}
    text = out.read_text(encoding="utf-8")
    assert "qwen/qwen-plus" in text and KEY not in text and "127.0.0.1" not in text
