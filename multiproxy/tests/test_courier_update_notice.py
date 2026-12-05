"""A Courier update notice that no longer applies goes away, and a slow return is not a failure (2026-11-24)."""
import asyncio
import time

import pytest

import courier_update_sender as cus
from tests.test_courier_update_sender import FakeRemote, FakeRemotes, NEW, package, sender, finish  # noqa: F401
from tests.test_courier_update_sender import report


@pytest.mark.asyncio
async def test_a_failed_job_clears_when_the_device_answers_as_the_new_build_and_stays_while_it_does_not(package):
    r = FakeRemote("MSI", build=4)
    r.client.silent = True
    remotes = FakeRemotes(r)
    remotes._remotes = remotes.remotes
    r.report_at = 0.0
    s = sender(remotes, package, wait=0.2, grace=0.2)
    s.start("MSI")
    job = await finish(s, "MSI")
    assert job.state == "failed"
    r.online, r.report = True, report(4, True)                       # answering again, but still the old build: the failure is still true
    assert s.job_json("MSI") is not None
    r.report = report(NEW, True)                                     # answering as the new build: the notice no longer applies
    assert s.job_json("MSI") is None
    r.online = False
    assert s.job_json("MSI") is not None, "while it is not answering the line stays"


@pytest.mark.asyncio
async def test_a_failure_other_than_unreachable_clears_the_same_way(package):
    r = FakeRemote("MSI", build=4)
    remotes = FakeRemotes(r)
    remotes._remotes = remotes.remotes
    s = sender(remotes, package, wait=0.2, grace=0.2)
    s.start("MSI")
    await finish(s, "MSI")
    s.jobs["MSI"].state, s.jobs["MSI"].code = "failed", "update_failed"
    r.report = report(4, True)
    assert s.job_json("MSI")["code"] == "update_failed"
    r.report = report(NEW, True)
    assert s.job_json("MSI") is None


@pytest.mark.asyncio
async def test_a_device_that_still_answers_as_the_old_build_is_updating_not_failed_until_the_whole_window_is_over(package):
    r = FakeRemote("MSI", build=4)
    r.client.stay_old = True                                         # its report never changes: the old Courier keeps answering
    remotes = FakeRemotes(r)
    remotes._remotes = remotes.remotes
    s = sender(remotes, package, wait=0.2, grace=0.6)
    s.start("MSI")
    await asyncio.sleep(0.5)                                         # past `wait`, inside wait + grace
    j = s.job_json("MSI")
    assert j["state"] == "installing" and j["code"] == "", "no failure before the whole window"
    job = await finish(s, "MSI")
    assert job.state == "failed" and job.code == "update_failed"


def test_the_overview_says_updating_courier_for_the_whole_window_and_the_window_matches_the_wait():
    assert cus.RETURN_WAIT_SECONDS + cus.RETURN_GRACE_SECONDS == cus.UPDATING_WINDOW_SECONDS
    s = cus.UpdateSender.__new__(cus.UpdateSender)
    j = cus.UpdateJob("MSI", "MSI", 27, 28)
    j.state, j.installing_at = "installing", 1000.0
    s.jobs = {"MSI": j}
    assert s.updating_ids(1000.0 + cus.RETURN_WAIT_SECONDS + 5) == {"MSI"}, "a quiet device is still 'Updating Courier' after the old 30 seconds"
