"""A start-by-itself on another device that fails is tried again (autostart_retry.py). Unit tests use a fake sleep (no waiting); the integration tests use the real voice and decision
rigs with a fake engine whose start fails first, and delays cut to a fraction of a second. Nothing real is started."""
import asyncio

import pytest

import autostart_retry as ar
from voice_engine import VoiceEngineError

from tests.test_autostart_other_device import comes_online, VPC, DPC  # noqa: F401
from tests.test_autostart_other_device import voice_rig, voice_install, dec_rig, dec_installed, move_to, until  # noqa: F401

pytestmark = pytest.mark.asyncio


class Lines:
    def __init__(self):
        self.out = []

    def info(self, m):
        self.out.append(("info", m))

    def warning(self, m):
        self.out.append(("warning", m))

    def exception(self, m):
        self.out.append(("exception", m))


def machine(fails, log=None, delays=(15, 45, 120)):
    """A Retries with a fake sleep; `fails` is how many tries fail before one works."""
    log, slept, tries = log or Lines(), [], []

    async def sleep(s):
        slept.append(s)
        await asyncio.sleep(0)

    async def step(first):
        tries.append(first)
        if len(tries) <= fails:
            raise ar.Retryable("the device didn't answer")
    return ar.Retries(log, delays, sleep), log, slept, tries, step


async def settle(rt):
    await asyncio.gather(*list(rt.tasks.values()), return_exceptions=True)


async def test_the_first_try_fails_and_the_second_works():
    rt, log, slept, tries, step = machine(1)
    rt.start(("msi", "voice"), "voice", "MSI", step)
    await settle(rt)
    assert tries == [True, False] and slept == [15]
    assert log.out == [("info", "The voice didn't start on MSI; trying again in 15 seconds (1 of 3)")]


async def test_all_four_tries_fail_and_one_warning_follows():
    rt, log, slept, tries, step = machine(99)
    rt.start(("msi", "voice"), "voice", "MSI", step)
    await settle(rt)
    assert slept == [15, 45, 120] and len(tries) == 4
    assert log.out == [("info", "The voice didn't start on MSI; trying again in 15 seconds (1 of 3)"),
                       ("info", "The voice didn't start on MSI; trying again in 45 seconds (2 of 3)"),
                       ("info", "The voice didn't start on MSI; trying again in 2 minutes (3 of 3)"),
                       ("warning", "The voice didn't start on MSI by itself after 4 tries: the device didn't answer")]
    assert rt.tasks == {}


async def test_a_condition_turning_false_ends_the_retries_quietly_and_a_success_is_not_repeated():
    log, slept, tries = Lines(), [], []

    async def sleep(s):
        slept.append(s)

    async def step(first):
        tries.append(first)
        if len(tries) == 1:
            raise ar.Retryable("no answer")
        return                                   # (the choice was switched off: the step just returns)
    rt = ar.Retries(log, (15, 45, 120), sleep)
    rt.start(("msi", "voice"), "voice", "MSI", step)
    await settle(rt)
    assert tries == [True, False] and slept == [15] and [k for k, _ in log.out] == ["info"], "no warning, no third try"


async def test_a_new_sequence_for_the_same_device_cancels_the_old_one_and_two_devices_are_independent():
    gate, ran = asyncio.Event(), []

    async def slow_sleep(s):
        await gate.wait()

    async def failing(first):
        ran.append("old")
        raise ar.Retryable("x")

    async def fine(first):
        ran.append("new")
    rt = ar.Retries(Lines(), (15,), slow_sleep)
    old = rt.start(("msi", "voice"), "voice", "MSI", failing)
    other = rt.start(("pc2", "voice"), "voice", "PC2", failing)
    await asyncio.sleep(0.01)
    new = rt.start(("msi", "voice"), "voice", "MSI", fine)
    await asyncio.sleep(0.01)
    assert old.cancelled() and not other.done() and ran.count("old") == 2 and ran.count("new") == 1
    gate.set()
    await settle(rt)


def test_which_failures_can_pass():
    class E(Exception):
        def __init__(self, status):
            self.status = status
    assert ar.retryable(asyncio.TimeoutError()) and ar.retryable(E(502)) and ar.retryable(E(503)) and ar.retryable(E(429))
    assert not ar.retryable(E(409)) and not ar.retryable(E(403)) and not ar.retryable(E(404))


# ---- the real wirings, with a fake engine that fails first ----
def fail_first(engine, times, status=503):
    real, calls = engine.start, []

    async def flaky(*a, **k):
        calls.append(1)
        if len(calls) <= times:
            raise VoiceEngineError(status, "Can't reach it · the device is still starting.")
        return await real(*a, **k)
    engine.start = flaky
    return calls


async def ready_voice(rg):
    await voice_install(rg)
    await rg.client.post("/config/voice/location", json={"pc": VPC})
    await rg.client.post("/config/voice/autostart", json={"on": True, "pc": VPC})
    await rg.c_engine.stop()


async def test_the_voice_that_failed_to_start_is_tried_again_and_starts(voice_rig, monkeypatch, caplog):
    monkeypatch.setattr(ar, "RETRY_DELAYS", (0.05, 0.05, 0.05))
    await ready_voice(voice_rig)
    calls = fail_first(voice_rig.c_engine, 1)
    with caplog.at_level("INFO"):
        await comes_online(voice_rig)
        assert await until(lambda: voice_rig.c_engine.state == "ready", 30)
    assert len(calls) == 2
    assert any("The voice didn't start on" in m and "trying again in 0.05 seconds (1 of 3)" in m for m in caplog.messages)
    assert not any("by itself after 4 tries" in m for m in caplog.messages)
    n = len(calls)
    await asyncio.sleep(0.4)
    assert len(calls) == n, "no retry after a success"


async def test_a_refusal_that_says_why_is_one_warning_and_not_retried(voice_rig, monkeypatch, caplog):
    monkeypatch.setattr(ar, "RETRY_DELAYS", (0.05, 0.05, 0.05))
    await ready_voice(voice_rig)
    calls = fail_first(voice_rig.c_engine, 99, status=409)
    with caplog.at_level("INFO"):
        await comes_online(voice_rig)
        await asyncio.sleep(0.5)
    assert len(calls) == 1 and any("didn't start on" in m and "by itself:" in m for m in caplog.messages)
    assert not any("trying again" in m for m in caplog.messages)


async def test_all_four_tries_fail_on_the_voice_and_one_warning_follows(voice_rig, monkeypatch, caplog):
    monkeypatch.setattr(ar, "RETRY_DELAYS", (0.05, 0.05, 0.05))
    await ready_voice(voice_rig)
    calls = fail_first(voice_rig.c_engine, 99)
    with caplog.at_level("INFO"):
        await comes_online(voice_rig)
        assert await until(lambda: len(calls) == 4, 30)
        await asyncio.sleep(0.4)
    assert len(calls) == 4 and len([m for m in caplog.messages if "by itself after 4 tries" in m]) == 1


async def test_a_stop_between_tries_ends_the_retries(voice_rig, monkeypatch):
    monkeypatch.setattr(ar, "RETRY_DELAYS", (0.4, 0.4, 0.4))
    await ready_voice(voice_rig)
    calls = fail_first(voice_rig.c_engine, 99)
    await comes_online(voice_rig)
    assert await until(lambda: len(calls) == 1, 10)
    assert (await voice_rig.client.post("/config/voice/pc/stop", json={"id": VPC})).status_code == 200
    n = len(calls)
    await asyncio.sleep(1.5)
    assert len(calls) == n, "the player pressed Stop: nothing starts again by itself"


async def test_the_choice_switched_off_or_the_voice_moved_between_tries_ends_the_retries(voice_rig, monkeypatch):
    monkeypatch.setattr(ar, "RETRY_DELAYS", (0.4, 0.4, 0.4))
    await ready_voice(voice_rig)
    calls = fail_first(voice_rig.c_engine, 99)
    await comes_online(voice_rig)
    assert await until(lambda: len(calls) == 1, 10)
    await voice_rig.client.post("/config/voice/autostart", json={"on": False, "pc": VPC})
    await asyncio.sleep(1.5)
    assert len(calls) == 1
    await voice_rig.client.post("/config/voice/autostart", json={"on": True, "pc": VPC})
    await comes_online(voice_rig)          # (a fresh coming-online starts the whole sequence again)
    assert await until(lambda: len(calls) == 2, 10)
    await voice_rig.client.post("/config/voice/location", json={"pc": "this"})
    await asyncio.sleep(1.5)
    assert len(calls) == 2


async def test_the_device_going_offline_ends_the_retries(voice_rig, monkeypatch):
    monkeypatch.setattr(ar, "RETRY_DELAYS", (0.4, 0.4, 0.4))
    await ready_voice(voice_rig)
    calls = fail_first(voice_rig.c_engine, 99)
    await comes_online(voice_rig)
    assert await until(lambda: len(calls) == 1, 10)
    monkeypatch.setattr(voice_rig.remotes, "_apply_report", lambda *a, **k: None)          # (the stand-in Courier still runs: its next report would bring it back, a fresh coming-online)
    voice_rig.remotes.mark(voice_rig.remote, False, "gone")
    await asyncio.sleep(1.5)
    assert len(calls) == 1


async def test_the_decision_model_is_tried_again_the_same_way(dec_rig, monkeypatch, caplog):
    import decision_engine as de
    monkeypatch.setattr(ar, "RETRY_DELAYS", (0.05, 0.05, 0.05))
    await dec_installed(dec_rig)
    await move_to(dec_rig, DPC)
    await dec_rig.c_engine.stop()
    real, calls = dec_rig.c_engine.start, []

    async def flaky(*a, **k):
        calls.append(1)
        if len(calls) == 1:
            raise de.DecisionError(503, "Can't reach it · still starting.")
        return await real(*a, **k)
    dec_rig.c_engine.start = flaky
    with caplog.at_level("INFO"):
        await comes_online(dec_rig)
        assert await until(lambda: dec_rig.c_engine.state == "ready", 30)
    assert len(calls) == 2 and any("The decision model didn't start on" in m and "(1 of 3)" in m for m in caplog.messages)
