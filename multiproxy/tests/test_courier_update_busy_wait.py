"""A device that says it is busy when Update Courier is pressed is asked again every few seconds and updated by itself as soon as it is free, with no second click; Update anyway
goes at once; a device that goes offline stops the wait quietly (director, 2026-12-03: "when MSI is clear, it should just continue the update")."""
import asyncio
import logging

import pytest

import courier_update_sender as cus
from tests.test_courier_update_sender import NEW, FakeRemote, FakeRemotes, package, sender  # noqa: F401

pytestmark = pytest.mark.asyncio


class BusyThenFree:
    """The device's apply: "busy" for the first `times` asks, then it takes the update."""

    def __init__(self, r, times):
        self.left = times
        self.bodies = []
        orig = r.client.update_call

        async def call(path, body, timeout=60):
            if path.endswith("/apply"):
                self.bodies.append(dict(body))
                if self.left > 0 and not body.get("anyway"):
                    self.left -= 1
                    r.client.calls.append("apply")
                    import courier_client as cc
                    raise cc.UpdateRefused("busy", 409)
            return await orig(path, body, timeout)
        r.client.update_call = call


async def until(cond, timeout=5.0):
    end = asyncio.get_running_loop().time() + timeout
    while not cond():
        assert asyncio.get_running_loop().time() < end, "timed out"
        await asyncio.sleep(0.01)


async def test_a_busy_device_is_updated_once_by_itself_when_it_is_free(package, caplog):
    caplog.set_level(logging.INFO, logger="test-update-sender")
    r = FakeRemote("MSI", build=4)
    dev = BusyThenFree(r, 3)
    s = sender(FakeRemotes(r), package, busy_poll=0.02)
    s.start("MSI")
    await until(lambda: s.jobs["MSI"].state == "busy")
    assert s.job_json("MSI")["state"] == "busy" and s.jobs["MSI"].waiting
    assert "MSI" not in [x.id for x in s.eligible()], "a waiting device is not offered again (Update all skips it)"
    await asyncio.wait_for(s.jobs["MSI"].task, 5)
    job = s.jobs["MSI"]
    assert job.state == "done" and s.job_json("MSI") is None
    assert r.client.calls.count("begin") == 1 and r.client.calls.count("stage") == 1, "the file is sent once; only the install is asked again"
    assert r.client.calls.count("apply") == 4 and "cancel" not in r.client.calls, "three busy answers, then the one that went in; nothing staged was dropped"
    assert all(b["anyway"] is False for b in dev.bodies)
    lines = [m for m in caplog.messages if m.startswith("Courier update on")]
    assert lines == [f"Courier update on MSI: 1.4 to 1.{NEW}: MSI is busy, it updates as soon as it's free",
                     f"Courier update on MSI: 1.4 to 1.{NEW}: MSI is free, installing",
                     f"Courier update on MSI: 1.4 to 1.{NEW}: ok"], "one line when it waits, one when it goes in, not one per check"


async def test_while_its_report_shows_work_the_device_is_not_asked(package):
    r = FakeRemote("MSI", build=4)
    BusyThenFree(r, 1)
    s = sender(FakeRemotes(r), package, busy_poll=0.02)
    r.report["programs"] = [{"id": "llamacpp", "state": "busy", "downloads": []}]
    s.start("MSI")
    await until(lambda: s.jobs["MSI"].state == "busy")
    await asyncio.sleep(0.2)
    assert r.client.calls.count("apply") == 1, "a chat being answered shows in its report: no refusal every few seconds in its log"
    r.report["programs"] = [{"id": "llamacpp", "state": "ready", "downloads": [{"model": "x", "state": "running"}]}]
    await asyncio.sleep(0.1)
    assert r.client.calls.count("apply") == 1
    r.report["programs"] = [{"id": "llamacpp", "state": "ready", "downloads": []}]
    await asyncio.wait_for(s.jobs["MSI"].task, 5)
    assert s.jobs["MSI"].state == "done"


async def test_update_anyway_while_it_waits_goes_in_at_once_on_the_same_job(package):
    r = FakeRemote("MSI", build=4)
    dev = BusyThenFree(r, 10_000)
    s = sender(FakeRemotes(r), package, busy_poll=30)            # (a long wait: only the click can make it go now)
    a = s.start("MSI")
    await until(lambda: a.state == "busy")
    assert s.start("MSI") is a and not a.anyway, "a plain Update Courier while it waits changes nothing"
    b = s.start("MSI", anyway=True)
    assert b is a
    await asyncio.wait_for(a.task, 5)
    job = a
    assert job.state == "done" and dev.bodies[-1]["anyway"] is True and r.client.calls.count("begin") == 1


async def test_a_device_that_goes_offline_while_it_waits_stops_the_wait_quietly(package, caplog):
    caplog.set_level(logging.INFO, logger="test-update-sender")
    r = FakeRemote("MSI", build=4)
    BusyThenFree(r, 10_000)
    s = sender(FakeRemotes(r), package, busy_poll=0.02)
    s.start("MSI")
    await until(lambda: s.jobs["MSI"].state == "busy")
    r.online = False
    await asyncio.wait_for(s.jobs["MSI"].task, 5)
    job = s.jobs["MSI"]
    assert job.state == "cancelled" and s.job_json("MSI") is None, "the row is plain Offline again: no busy line, no failure"
    assert r.client.calls[-1] == "cancel", "it is told to drop what it staged, if it can still hear"
    assert any(m.endswith("stopped waiting, MSI went offline") for m in caplog.messages)
    r.online = True
    assert [x.id for x in s.eligible()] == ["MSI"], "back online, Update Courier is offered again"


async def test_a_moment_without_an_answer_while_it_waits_is_not_a_failure(package):
    r = FakeRemote("MSI", build=4)
    BusyThenFree(r, 2)
    orig, fails = r.client.fetch_report, {"n": 0}

    async def flaky():
        if r.client.calls.count("apply") == 1 and fails["n"] < 2:
            fails["n"] += 1
            raise OSError("no answer")
        return await orig()
    r.client.fetch_report = flaky
    s = sender(FakeRemotes(r), package, busy_poll=0.02)
    s.start("MSI")
    await asyncio.wait_for(s.jobs["MSI"].task, 5)
    assert s.jobs["MSI"].state == "done" and fails["n"] == 2


async def test_what_the_report_shows_as_work():
    assert cus.report_looks_busy({"programs": [{"state": "loading", "downloads": []}]})
    assert cus.report_looks_busy({"programs": [{"state": "ready", "downloads": [{"state": "running"}]}]})
    assert not cus.report_looks_busy({"programs": [{"state": "ready", "downloads": [{"state": "done"}]}, {"state": "available", "downloads": []}]})
    assert not cus.report_looks_busy(None) and not cus.report_looks_busy({})
