"""A model on this device that is still loading isn't rested (2026-11-29).

While MultiProxy's own load check for a model runs, a slow start (or the engine's "still loading") passes the request to the backup without counting toward resting. When the
check ends badly it counts once, and failures count as before. Every engine here is a stand-in on this PC's loopback, never the real Ollama or LM Studio.
"""
import asyncio
import json
import time

import httpx
import pytest
import pytest_asyncio
from aiohttp import web

import engine_trouble
from test_local_engine_trouble import StandIn

KEY = "Ollama::cold"
WORDS = "Well met, traveller."


class LoadingStandIn(StandIn):
    """Adds two kinds of model that is not loaded until the test sets `loaded`: "cold" holds each request (as an engine that is loading does), "says-loading" answers 503 at once."""

    def __init__(self, modes):
        super().__init__(modes)
        self.loaded = False
        self.real_error = None          # what real requests for "cold" get while the check's own request (one word) is still being held

    async def _chat(self, request: web.Request):
        body = await request.json()
        model = body.get("model")
        mode = self.modes.get(model, "ok")
        if model == "cold" and self.real_error and body.get("max_tokens") != 1:
            self.calls.append((model, self.real_error, bool(body.get("stream")), body.get("max_tokens")))
            if self.real_error == "memory":
                return web.Response(status=500, text='{"error":"cudaMalloc failed: out of memory"}', content_type="application/json")
            if self.real_error == "missing":
                return web.Response(status=404, text='{"error":"model not found, try pulling it first"}', content_type="application/json")
            return web.json_response({"choices": [{"index": 0, "message": {"role": "assistant", "content": ""}, "finish_reason": "stop"}]})
        if mode == "says-loading" and not self.loaded:
            self.calls.append((model, mode, bool(body.get("stream")), body.get("max_tokens")))
            return web.Response(status=503, text=json.dumps({"error": "model is still loading"}), content_type="application/json")
        if mode == "cold" and not self.loaded:
            self.calls.append((model, mode, bool(body.get("stream")), body.get("max_tokens")))
            try:
                while not self.loaded and self.modes.get(model) == "cold":
                    await asyncio.sleep(0.02)
            except asyncio.CancelledError:
                self.cancelled.append((model, body.get("max_tokens")))
                raise
            if self.modes.get(model) == "memory":
                return web.Response(status=500, text='{"error":"cudaMalloc failed: out of memory"}', content_type="application/json")
            if not body.get("stream"):
                return web.json_response({"choices": [{"index": 0, "message": {"role": "assistant", "content": WORDS}, "finish_reason": "stop"}]})
        self.modes[model] = "ok" if mode in ("cold", "says-loading") else mode
        return await super()._chat(request)

    def checks(self, model="cold"):
        return [c for c in self.calls if c[0] == model and c[3] == 1]


@pytest.fixture()
def world(proxy_module, monkeypatch):
    made = []
    rest = proxy_module._routing_engine.rest
    books = (rest._fails, rest._until, rest._why, rest._trial)
    for book in books:
        book.clear()
    # (some older tests re-make the module's engine with another naming rule and leave it so: this is the one the real program uses)
    monkeypatch.setattr(proxy_module._routing_engine, "key", lambda a: proxy_module._engine_key(a))
    monkeypatch.setattr(proxy_module, "ENGINE_PROBES", True)
    monkeypatch.setattr(proxy_module, "PROBE_LOADING_AGAIN_S", 0.05)
    monkeypatch.setattr(engine_trouble, "FIRST_WORD_S", 0.3)
    monkeypatch.setattr(engine_trouble, "WHOLE_REPLY_S", 0.3)
    monkeypatch.setattr(engine_trouble, "PROBE_PATIENCE_S", 20.0)

    async def unknown(provider, model):
        return False
    monkeypatch.setattr(proxy_module, "_engine_says_unloaded", unknown)

    def make(modes=None):
        e = LoadingStandIn({"cold": "cold", "good": "ok", **(modes or {})}).start()
        made.append(e)
        monkeypatch.setattr(proxy_module, "OLLAMA_LOCAL_BASE_URL", e.url)
        monkeypatch.setattr(proxy_module, "ollama_api_key", None)
        return e
    yield make
    for e in made:
        e.loaded = True
        e.stop()
    for book in books:
        book.clear()


class Api:
    def __init__(self, pm):
        self.pm = pm
        self.http = httpx.AsyncClient(transport=httpx.ASGITransport(app=pm.app), base_url="http://t", timeout=30)

    async def route(self, ais=("ollama/cold", "ollama/good")):
        r = await self.http.post("/config/routing", json={"routes": {"dialogue": {"ais": list(ais), "how": "order"}}})
        assert r.status_code == 200, r.text

    async def ask(self, stream=True):
        r = await self.http.post("/v1/chat/completions", json={"model": "job/dialogue", "messages": [{"role": "user", "content": "Hello there"}], "stream": stream, "max_tokens": 50})
        assert r.status_code == 200 and WORDS in r.text, r.text

    async def check_ends(self):
        await asyncio.wait_for(asyncio.gather(*list(self.pm._background), return_exceptions=True), 15)

    @property
    def rest(self):
        return self.pm._routing_engine.rest

    def counted(self, key=KEY):
        return len(self.rest._fails.get(key, []))

    def running(self, key=KEY):
        return self.pm._check_running(key)


@pytest_asyncio.fixture()
async def api(proxy_module, world):
    a = Api(proxy_module)
    yield a
    for task in list(proxy_module._background):
        task.cancel()
    await asyncio.gather(*list(proxy_module._background), return_exceptions=True)
    await a.http.aclose()


@pytest.mark.asyncio
async def test_many_requests_give_up_while_one_check_runs_and_none_is_counted(api, world):
    e = world()
    await api.route()
    await asyncio.gather(*(api.ask(stream=bool(i % 2)) for i in range(12)))
    await asyncio.gather(*(api.ask(stream=bool(i % 2)) for i in range(6)))
    assert api.running() and len(e.checks()) == 1, "one check for all of them"
    assert api.counted() == 0 and not api.rest.until(KEY), "nothing counted, the very give-up that started the check included"
    await asyncio.sleep(0.2)
    assert ("cold", 1) not in e.cancelled and ("cold", 50) in e.cancelled, "the given-up requests were cancelled; the check's own request keeps waiting"
    e.loaded = True
    await api.check_ends()
    assert not api.running() and api.counted() == 0 and api.pm._trouble.clause(KEY) is None


@pytest.mark.asyncio
async def test_after_a_check_that_succeeds_slow_starts_count_and_rest_the_model(api, world):
    e = world()
    await api.route()
    await api.ask()
    e.loaded = True
    await api.check_ends()
    e.loaded, e.modes["cold"] = False, "cold"
    await api.ask()
    await api.ask(stream=False)
    assert api.counted() == 2 and not api.running()
    await api.ask()
    assert api.rest.until(KEY)


@pytest.mark.asyncio
async def test_a_check_that_times_out_counts_once_and_later_failures_count_too(api, world, monkeypatch):
    world()
    monkeypatch.setattr(engine_trouble, "PROBE_PATIENCE_S", 1.0)
    await api.route()
    await api.ask()
    assert api.running() and api.counted() == 0
    await api.check_ends()
    assert api.counted() == 1 and not api.running()
    await api.ask()
    await api.ask()
    assert api.rest.until(KEY) and api.rest._why[KEY] == "error 504"


@pytest.mark.asyncio
async def test_a_check_that_fails_counts(api, world):
    e = world()
    await api.route()
    await api.ask()
    e.modes["cold"] = "memory"          # the held check now gets the engine's own out-of-memory answer
    await api.check_ends()
    assert api.counted() == 1 and api.pm._trouble.clause(KEY) == "couldn't load (ran out of memory while starting)"


@pytest.mark.parametrize("error", ["memory", "missing", "empty"])
@pytest.mark.asyncio
async def test_a_real_error_during_a_check_is_counted(api, world, error):
    e = world()
    await api.route()
    await api.ask()
    assert api.running() and api.counted() == 0
    e.real_error = error
    await api.ask(stream=False)
    assert api.running() and api.counted() == 1
    await api.ask(stream=False)
    await api.ask(stream=False)
    assert api.running() and api.rest.until(KEY), "real errors rest a model even while its check runs"


@pytest.mark.parametrize("stream", [True, False])
@pytest.mark.asyncio
async def test_the_engines_still_loading_answer_is_not_counted_while_a_check_runs(api, world, stream):
    e = world({"cold": "says-loading"})
    await api.route()
    for _ in range(5):
        await api.ask(stream=stream)
    assert api.running() and api.counted() == 0 and not api.rest.until(KEY)
    await asyncio.sleep(0.2)
    assert len(e.checks()) > 1 and api.running(), "an engine that answers the check with 'still loading' is asked again; that is not a failed check"
    e.loaded = True
    await api.check_ends()
    assert api.counted() == 0 and api.pm._trouble.clause(KEY) is None


@pytest.mark.asyncio
async def test_still_loading_to_the_end_of_the_checks_patience_counts(api, world, monkeypatch):
    world({"cold": "says-loading"})
    monkeypatch.setattr(engine_trouble, "PROBE_PATIENCE_S", 0.5)
    await api.route()
    await api.ask()
    await api.check_ends()
    assert api.counted() == 1
    await api.ask()
    await api.ask()
    assert api.rest.until(KEY), "no new check is due, so 'still loading' counts again"


@pytest.mark.parametrize("stream", [True, False])
@pytest.mark.asyncio
async def test_try_now_on_a_loading_model_does_not_rest_it_again_and_gives_the_trial_place_back(api, world, stream):
    e = world()
    await api.route()
    for _ in range(3):
        api.rest.fail(KEY, "error 504", {"failures": 3, "within_s": 60, "for_s": 120})
    r = await api.http.post("/config/routing/try-now", json={"model": "ollama/cold"})
    assert r.json()["ended"] is True
    await api.ask(stream=stream)
    assert not api.rest.until(KEY) and api.rest.on_trial(KEY) and not api.rest.trial_taken(KEY)
    await api.ask(stream=stream)
    assert len([c for c in e.calls if c[0] == "cold" and c[3] == 50]) == 2, "the next request may try it"
    e.loaded = True
    await api.check_ends()
    await api.ask(stream=stream)
    assert not api.rest.on_trial(KEY) and not api.rest.until(KEY)


@pytest.mark.asyncio
async def test_a_check_that_fails_puts_a_model_on_trial_back_to_rest(api, world, monkeypatch):
    world()
    monkeypatch.setattr(engine_trouble, "PROBE_PATIENCE_S", 0.8)
    await api.route()
    api.rest._trial[KEY] = False
    await api.ask()
    assert api.rest.on_trial(KEY)
    await api.check_ends()
    assert api.rest.until(KEY) and not api.rest.on_trial(KEY)


@pytest.mark.asyncio
async def test_with_checks_off_slow_starts_count_as_before(api, world, monkeypatch):
    e = world()
    monkeypatch.setattr(api.pm, "ENGINE_PROBES", False)
    await api.route()
    for _ in range(3):
        await api.ask()
    assert api.rest.until(KEY) and not e.checks()


def test_ollama_cloud_has_no_check(proxy_module, monkeypatch):
    monkeypatch.setattr(proxy_module, "ENGINE_PROBES", True)
    monkeypatch.setattr(proxy_module, "ollama_api_key", "k")
    assert not proxy_module._can_check("Ollama") and proxy_module._can_check("LM Studio") and not proxy_module._can_check("Gemini")


@pytest.mark.asyncio
async def test_a_check_that_ends_on_an_unexpected_error_counts_and_is_not_left_running(api, world, monkeypatch):
    world()

    async def broken(*a, **k):
        raise RuntimeError("boom")
    await api.route()
    real = api.pm.call_ollama_direct
    calls = {"n": 0}

    async def first_real(system, messages, model, max_tokens, **kw):
        calls["n"] += 1
        return await (broken() if max_tokens == 1 else real(system, messages, model, max_tokens, **kw))
    monkeypatch.setattr(api.pm, "call_ollama_direct", first_real)
    await api.ask()
    await api.check_ends()
    assert not api.running() and KEY not in api.pm._checking and api.counted() == 1


@pytest.mark.asyncio
async def test_a_cancelled_check_counts_nothing_and_is_not_left_running(api, world):
    world()
    await api.route()
    await api.ask()
    task = api.pm._checking[KEY][0]
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    assert not api.running() and api.counted() == 0
    await api.ask()
    assert api.counted() == 1


@pytest.mark.asyncio
async def test_a_check_past_its_own_patience_no_longer_counts_as_running(proxy_module):
    stuck = asyncio.get_running_loop().create_future()
    proxy_module._checking["k"] = (stuck, time.monotonic() + 60)
    assert proxy_module._check_running("k")
    proxy_module._checking["k"] = (stuck, time.monotonic() - 1)
    assert not proxy_module._check_running("k")
    stuck.cancel()


@pytest.mark.asyncio
async def test_a_model_the_engine_unloaded_again_gets_a_new_check_early(api, world, monkeypatch):
    e = world()
    await api.route()
    await api.ask()
    e.loaded = True
    await api.check_ends()
    e.loaded, e.modes["cold"] = False, "cold"

    async def unloaded(provider, model):
        return True
    monkeypatch.setattr(api.pm, "_engine_says_unloaded", unloaded)
    await asyncio.gather(*(api.ask() for _ in range(8)))
    assert api.running() and api.counted() == 0 and len(e.checks()) == 2, "many at once still make one new check"


@pytest.mark.asyncio
async def test_after_a_failed_check_no_check_is_made_early(api, world, monkeypatch):
    e = world()
    monkeypatch.setattr(engine_trouble, "PROBE_PATIENCE_S", 0.6)
    asked = []

    async def unloaded(provider, model):
        asked.append(model)
        return True
    monkeypatch.setattr(api.pm, "_engine_says_unloaded", unloaded)
    await api.route()
    await api.ask()
    await api.check_ends()
    await api.ask()
    assert not asked and not api.running() and len(e.checks()) == 1 and api.counted() == 2


@pytest.mark.asyncio
async def test_only_a_positive_not_in_memory_makes_a_check_due(proxy_module, monkeypatch):
    listed = []

    async def models(base, *, force=False):
        return listed

    async def loaded(ai):
        return answer
    monkeypatch.setattr(proxy_module, "_fetch_lmstudio_models", models)
    monkeypatch.setattr(proxy_module, "_engine_is_loaded", loaded)
    for answer, expected in ((False, True), (True, False), (None, False)):
        assert await proxy_module._engine_says_unloaded("Ollama", "m") is expected
    listed[:] = [{"id": "m", "loaded": False, "context": None}]
    assert await proxy_module._engine_says_unloaded("LM Studio", "m") is True
    listed[:] = [{"id": "m", "loaded": False}]          # an older LM Studio: it does not say what is loaded
    assert await proxy_module._engine_says_unloaded("LM Studio", "m") is False
    assert await proxy_module._engine_says_unloaded("LM Studio", "other") is False


@pytest.mark.parametrize("body", ['{"error":"error loading model: bad file"}', '{"error":"error while loading model"}', '{"error":"failed while the model is loading"}',
                                  '{"error":"the process loading model has terminated"}'])
def test_a_load_that_broke_is_a_real_error_not_still_loading(body):
    assert engine_trouble.explain("Ollama", 500, body).kind != "loading"


def test_still_loading_inside_a_stream_is_read_too(proxy_module):
    from fastapi import HTTPException
    assert proxy_module._says_loading("Ollama", HTTPException(502, "model is still loading"))
    assert not proxy_module._says_loading("Gemini", HTTPException(502, "model is still loading"))
    assert not proxy_module._says_loading("Ollama", HTTPException(502, "something else"))


def test_the_busy_and_failing_page_says_it(test_client):
    page = test_client.get("/").text
    assert "MultiProxy doesn\\'t rest a model while it\\'s still loading." in page and "for being slow or still loading" not in page
