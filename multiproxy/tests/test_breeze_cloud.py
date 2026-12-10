"""Breeze (cloud) as a provider you set up once and check (breeze_cloud.py, cloud_voice.py, the Providers entry and its two routes).

Everything runs against a stand-in on 127.0.0.1 (tests/fake_breeze_cloud.py): never the real service and never a real key.
"""
import asyncio
import logging

import pytest
import pytest_asyncio

import breeze_cloud as bc
import cloud_voice
from tests.fake_breeze_cloud import FakeBreeze, MP3

KEY = "brz_stand-in-key-0123456789"


@pytest_asyncio.fixture
async def fake():
    f = await FakeBreeze(KEY).start()
    yield f
    await f.stop()


@pytest.fixture(autouse=True)
def _fresh_state(monkeypatch):
    bc.set_key(None)
    sleeps = []

    async def no_wait(s):
        sleeps.append(s)

    monkeypatch.setattr(bc, "_sleep", no_wait)
    monkeypatch.setattr(bc, "_test_sleeps", sleeps, raising=False)
    yield
    bc.set_key(None)


def client(fake, key=KEY):
    return bc.BreezeCloud(key, fake.base)


# ---- the key's check ---------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_verify_works_and_the_key_only_travels_as_a_header(fake):
    info = await client(fake).verify()
    assert info.status == "active" and info.credit_limit is None
    method, path, query, headers, _ = fake.calls[0]
    assert (method, path, query) == ("GET", "/v1/api-keys/current", {}) and headers["xi-api-key"] == KEY
    assert all(KEY not in c[1] and KEY not in str(c[2]) for c in fake.calls)


@pytest.mark.asyncio
async def test_a_key_that_is_not_right_is_a_bad_key(fake):
    with pytest.raises(bc.BadKey):
        await client(fake, "brz_wrong-key-0123456789").verify()
    fake.key_status = "disabled"
    with pytest.raises(bc.BadKey):
        await client(fake).verify()


@pytest.mark.asyncio
async def test_no_answer_and_odd_answers_are_unreachable(fake):
    dead = bc.BreezeCloud(KEY, "http://127.0.0.1:9")
    with pytest.raises(bc.Unreachable):
        await dead.verify()
    for mode in ("server-error", "junk"):
        fake.mode = mode
        with pytest.raises(bc.Unreachable):
            await client(fake).verify()


@pytest.mark.asyncio
async def test_a_redirect_is_never_followed(fake):
    fake.mode = "redirect"
    with pytest.raises(bc.Unreachable):
        await client(fake).verify()
    assert fake.paths() == ["/v1/api-keys/current"]          # the place it pointed at was never asked (and so never got the key)


def test_only_breezes_own_address_or_this_pc_is_ever_asked():
    for bad in ("https://evil.example", "https://api.breeze.blue.evil.example", "http://api.breeze.blue", "https://api.breeze.blue@evil.example",
                "http://192.168.1.5:8000", "http://localhost:8000", "https://api.breeze.blue/v1", "ftp://api.breeze.blue", "https://api.breeze.blue:8443"):
        assert not bc.base_allowed(bad), bad
        with pytest.raises(ValueError):
            bc.BreezeCloud(KEY, bad)
    assert bc.base_allowed("https://api.breeze.blue") and bc.base_allowed("http://127.0.0.1:5555")


# ---- the account ---------------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_plan_limits_and_balance_are_read_as_they_are_said(fake):
    e = await client(fake).entitlements()
    assert (e.plan_code, e.saved_voice_limit, e.max_concurrent_generations, e.commercial_use_allowed) == ("free", 5, 1, False)
    b = await client(fake).balance()
    assert (b.balance, b.settlement_pending) == (396.5, False)
    assert fake.paths() == ["/v1/entitlements", "/v1/balance"]


# ---- a design preview ----------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_a_design_preview_is_decoded_and_nothing_is_saved_to_the_account(fake):
    p = await client(fake).design_preview("A gruff Nord guard, low and weary.", "Move along, citizen.")
    assert (p.audio, p.media_type, p.duration_secs) == (MP3, "audio/mpeg", 4.2)
    method, path, query, headers, body = fake.calls[0]
    assert (method, path, query) == ("POST", "/v1/voice-previews/design", {"output_format": "mp3"})
    assert body == {"voice_description": "A gruff Nord guard, low and weary.", "text": "Move along, citizen.", "guidance_scale": 4.0, "preview_count": 1}
    assert not any("save" in c[1] for c in fake.calls)


@pytest.mark.asyncio
async def test_a_description_that_is_too_short_or_too_long_is_made_to_fit(fake):
    with pytest.raises(ValueError):
        await client(fake).design_preview("hi", "Move along.")
    await client(fake).design_preview("x" * 900, "Move along, citizen.", guidance_scale=40)
    body = fake.calls[-1][4]
    assert len(body["voice_description"]) == bc.DESCRIPTION_MAX and body["guidance_scale"] == 10.0


@pytest.mark.asyncio
async def test_a_busy_plan_is_waited_for_with_retry_after_plus_a_little_jitter(fake):
    fake.design_queue = [(429, {"code": "GENERATION_CONCURRENCY_EXCEEDED"}, {"Retry-After": "2"})]
    p = await client(fake).design_preview("A gruff Nord guard.", "Move along, citizen.")
    assert p.audio == MP3 and len(fake.calls) == 2
    (wait,) = bc._test_sleeps
    assert 2.0 <= wait <= 2.5


@pytest.mark.asyncio
async def test_a_busy_plan_that_stays_busy_is_given_up_on_and_said(fake):
    fake.design_queue = [(429, {"code": "RATE_LIMITED"}, {"Retry-After": "1"})] * 5
    with pytest.raises(bc.RateLimited) as e:
        await client(fake).design_preview("A gruff Nord guard.", "Move along, citizen.")
    assert e.value.retry_after == 1.0 and len(fake.calls) == bc.RETRIES + 1


@pytest.mark.asyncio
async def test_shared_capacity_and_long_waits_are_not_waited_for(fake):
    fake.design_queue = [(429, {"code": "GENERATION_CAPACITY_EXCEEDED"}, {})]
    with pytest.raises(bc.RateLimited) as e:
        await client(fake).design_preview("A gruff Nord guard.", "Move along, citizen.")
    assert e.value.capacity and len(fake.calls) == 1
    fake.calls.clear()
    fake.design_queue = [(429, {"code": "RATE_LIMITED"}, {"Retry-After": "600"})]
    with pytest.raises(bc.RateLimited) as e:
        await client(fake).design_preview("A gruff Nord guard.", "Move along, citizen.")
    assert e.value.retry_after == 600.0 and len(fake.calls) == 1 and not bc._test_sleeps


@pytest.mark.asyncio
async def test_out_of_credits_says_whose_budget_it_is(fake):
    fake.design_queue = [(402, {"code": "BILLING_INSUFFICIENT_CREDITS"}, {}), (402, {"code": "API_KEY_CREDIT_LIMIT_EXCEEDED"}, {})]
    with pytest.raises(bc.OutOfCredits) as account:
        await client(fake).design_preview("A gruff Nord guard.", "Move along, citizen.")
    with pytest.raises(bc.OutOfCredits) as budget:
        await client(fake).design_preview("A gruff Nord guard.", "Move along, citizen.")
    assert not account.value.key_budget and budget.value.key_budget and len(fake.calls) == 2


@pytest.mark.asyncio
async def test_an_answer_with_no_sound_is_not_a_voice(fake):
    from tests import fake_breeze_cloud as fb
    real = fb.base64.b64encode
    try:
        fb.base64.b64encode = lambda b: b"!!not base64!!"
        with pytest.raises(bc.Unreachable):
            await client(fake).design_preview("A gruff Nord guard.", "Move along, citizen.")
    finally:
        fb.base64.b64encode = real


# ---- the key is never shown ----------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_the_key_never_appears_in_a_log_line_an_error_or_a_repr(fake, caplog):
    caplog.set_level(logging.DEBUG)
    c = client(fake)
    words = [repr(c), str(c)]
    for mode in ("", "server-error", "redirect", "junk"):
        fake.mode = mode
        for call in (c.verify, c.entitlements, c.balance):
            try:
                await call()
            except bc.BreezeError as e:
                words += [str(e), repr(e)]
    fake.mode = ""
    fake.design_queue = [(402, {"code": "BILLING_INSUFFICIENT_CREDITS"}, {}), (429, {"code": "RATE_LIMITED"}, {"Retry-After": "0"})] * 3
    for _ in range(2):
        try:
            await c.design_preview("A gruff Nord guard.", "Move along, citizen.")
        except bc.BreezeError as e:
            words += [str(e), repr(e)]
    bad = bc.BreezeCloud("brz_wrong-key-0123456789", fake.base)
    try:
        await bad.verify()
    except bc.BadKey as e:
        words += [str(e), repr(e)]
    await bc.check()
    words += [str(bc.status_view()), repr(bc._state.__dict__.get("problem"))]
    assert not any(KEY in w or "wrong-key" in w for w in words)
    assert not any(KEY in r.getMessage() or "wrong-key" in r.getMessage() for r in caplog.records)


# ---- the saved key and "is Cloud voice ready" ----------------------------------------------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_cloud_voice_is_ready_only_after_a_saved_key_has_been_checked(fake, monkeypatch):
    monkeypatch.setattr(bc, "BASE", fake.base)
    assert not bc.breeze_cloud_ready() and not cloud_voice.cloud_voice_ready() and bc.status_view() == {"state": "off", "status": "No key yet"}
    bc.set_key(KEY)
    assert not bc.breeze_cloud_ready() and bc.status_view()["state"] == "warn" and "Not checked yet" in bc.status_view()["status"]
    st = await bc.check()
    assert st == {"state": "ok", "status": "Works · Free plan"} and bc.breeze_cloud_ready() and cloud_voice.cloud_voice_ready()
    assert cloud_voice.first_ready().id == "breeze"
    bc.set_key("brz_another-key-0123456789")           # a changed key: the old check no longer counts
    assert not bc.breeze_cloud_ready() and not cloud_voice.cloud_voice_ready()
    st = await bc.check()
    assert st["state"] == "warn" and st["status"].startswith("Key not accepted ·") and "didn't accept" in st["status"] and not bc.breeze_cloud_ready()
    bc.set_key(None)
    assert not bc.has_key() and not bc.breeze_cloud_ready()


@pytest.mark.asyncio
async def test_a_service_that_cannot_be_reached_keeps_it_off_and_says_why(fake, monkeypatch):
    monkeypatch.setattr(bc, "BASE", "http://127.0.0.1:9")
    bc.set_key(KEY)
    st = await bc.check()
    assert st["state"] == "warn" and st["status"].startswith("Can't reach Breeze ·") and not bc.breeze_cloud_ready()


@pytest.mark.asyncio
async def test_a_working_key_whose_plan_cannot_be_read_still_works_and_never_guesses_a_plan(fake, monkeypatch):
    monkeypatch.setattr(bc, "BASE", fake.base)
    orig = bc.BreezeCloud.entitlements

    async def broken(self):
        raise bc.Unreachable("no")

    monkeypatch.setattr(bc.BreezeCloud, "entitlements", broken)
    bc.set_key(KEY)
    assert await bc.check() == {"state": "ok", "status": "Works"} and bc.breeze_cloud_ready()
    monkeypatch.setattr(bc.BreezeCloud, "entitlements", orig)


@pytest.mark.asyncio
async def test_the_cloud_designer_makes_a_preview_only_when_ready(fake, monkeypatch):
    monkeypatch.setattr(bc, "BASE", fake.base)
    d = cloud_voice.MAKERS[0]
    with pytest.raises(bc.BadKey):
        await d.design("A gruff Nord guard.", "Move along, citizen.")
    bc.set_key(KEY)
    await bc.check()
    got = await d.design("A gruff Nord guard.", "Move along, citizen.")
    assert (got.audio, got.media_type, got.duration_secs) == (MP3, "audio/mpeg", 4.2)
    assert cloud_voice.OFF_WORDS == "In cloud is off until a cloud provider is set up and checked in Providers."


# ---- the Providers tab -----------------------------------------------------------------------------------------------------------------------------------------
def test_the_providers_tab_lists_it_as_a_voices_only_key(proxy_module):
    entry = next(p for p in asyncio.run(proxy_module._dashboard_providers()) if p["id"] == "breeze")
    assert (entry["keyEndpoint"], entry["refreshEndpoint"], entry["group"], entry["tag"], entry["testable"], entry["models"]) == (
        "/config/breeze-key", "/config/breeze-check", "key", "Voices only", False, [])
    assert (entry["state"], entry["status"], entry["hasKey"]) == ("off", "No key yet", False) and "does not write dialogue" in entry["help"] and "breezeblue.ai" in entry["help"]


def test_it_is_never_offered_for_chat(proxy_module, test_client):
    proxy_module.breeze_cloud.set_key(KEY)
    listing = str(test_client.get("/v1/models").json()).lower()
    assert "breeze" not in listing and "brz_" not in listing


@pytest.fixture
def threaded_fake():
    """The stand-in on a loop of its own, so the app under test (which runs its own) can ask it while the test is blocked on a request."""
    import threading
    loop = asyncio.new_event_loop()
    t = threading.Thread(target=loop.run_forever, daemon=True)
    t.start()
    f = FakeBreeze(KEY)
    asyncio.run_coroutine_threadsafe(f.start(), loop).result(10)
    yield f
    asyncio.run_coroutine_threadsafe(f.stop(), loop).result(10)
    loop.call_soon_threadsafe(loop.stop)
    t.join(5)
    loop.close()


def test_the_key_is_saved_checked_by_the_card_and_never_logged(proxy_module, test_client, threaded_fake, monkeypatch, caplog):
    monkeypatch.setattr(bc, "BASE", threaded_fake.base)
    caplog.set_level(logging.DEBUG)
    assert test_client.post("/config/breeze-key", json={"key": f"  {KEY} "}).json() == {"status": "saved"}
    assert proxy_module.breeze_api_key == KEY and proxy_module._load_config()["breeze_api_key"] == KEY and not bc.breeze_cloud_ready()
    assert test_client.post("/config/breeze-key", json={"key": "has a space"}).status_code == 400
    got = test_client.get("/config/breeze-check").json()
    assert (got["state"], got["status"], got["models"], got["cloudVoiceReady"]) == ("ok", "Works · Free plan", [], True)
    entry = next(p for p in asyncio.run(proxy_module._dashboard_providers()) if p["id"] == "breeze")
    assert (entry["state"], entry["status"], entry["hasKey"]) == ("ok", "Works · Free plan", True)
    assert test_client.post("/config/breeze-key", json={"key": ""}).json() == {"status": "cleared"}
    assert proxy_module.breeze_api_key is None and "breeze_api_key" not in proxy_module._load_config() and not bc.breeze_cloud_ready()
    assert not any(KEY in r.getMessage() for r in caplog.records)


def test_the_shape_of_the_key_is_masked_in_the_log(proxy_module):
    sample = "brz_Ab1234Cd5678Ef9012Gh3456"
    out = proxy_module._redact_text(f"x {sample} y")
    assert "REDACTED" in out and sample not in out
