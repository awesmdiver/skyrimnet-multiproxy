"""After a Courier update, the voice and decisions start again and say so (courier_restarts.py, 2026-12-04). A scripted stand-in device: its update restarts the Courier and
every engine closes with it (Courier 36 and later); a start puts a service in "starting" for a few reports, then "ready". Nothing real is started.
"""
import asyncio
import logging

import pytest

import courier_restarts as crs
import courier_update_sender as cus
import overview
from tests.test_courier_update_sender import NEW, FakeClient, FakeRemote, FakeRemotes, package, report, sender  # noqa: F401  (package is a fixture)

pytestmark = pytest.mark.asyncio
log = logging.getLogger("test-courier-restarts")


class Device(FakeClient):
    """A Courier whose services stop when it updates. `start(key)` puts one in "starting" for `slow` reports, then "ready". `lose` names starts that never arrive."""

    def __init__(self, name, log_, running=("voice", "decisions"), slow=2):
        super().__init__(name, log_)
        self.state = {k: "ready" for k in running}
        self.slow, self.lose, self.started, self.on_apply = slow, set(), [], None
        self._left = {}

    def _rep(self, build):
        rep = report(build)
        rep["voice"] = {"installed": True, "state": self.state.get("voice", "stopped")}
        rep["decisions"] = {"installed": True, "state": self.state.get("decisions", "stopped")}
        return rep

    async def update_call(self, path, body, timeout=60):
        out = await super().update_call(path, body, timeout)
        if path.endswith("/apply"):
            if self.on_apply:
                self.on_apply()
            self.state = {}                                  # the Courier restarts: every engine closes with it
        return out

    def start(self, key):
        self.started.append(key)
        if key in self.lose:
            self.lose.discard(key)
            return
        self.state[key], self._left[key] = "starting", self.slow

    async def fetch_report(self):
        for k, n in list(self._left.items()):
            if self.state.get(k) == "starting":
                if n <= 0:
                    self.state[k] = "ready"
                    del self._left[k]
                else:
                    self._left[k] = n - 1
        self.report = self._rep(NEW if self.applied and not self.stay_old else self.report_build)
        return self.report


def rig(package, running=("voice", "decisions"), **kw):
    r = FakeRemote("MSI", build=4)
    dev = Device("MSI", [], running=running, **kw)
    dev.report_build = 4
    r.client = dev
    r.report = dev._rep(4)
    remotes = FakeRemotes(r)
    rs = crs.of(remotes)
    rs.log, rs.poll, rs.settle = log, 0.02, 0.1

    def read(key, word):
        return lambda rep: {key: (word, (rep.get(key) or {}).get("state"), None)} if (rep.get(key) or {}).get("installed") else {}

    async def start(rr, key, arg):
        rr.client.start(key)
    rs.register("voice", read("voice", "voice"), start)
    rs.register("decisions", read("decisions", "decision model"), start)
    return r, dev, remotes, rs, sender(remotes, package)


async def settled(rs, pc="MSI", seconds=10.0):
    for _ in range(int(seconds / 0.02)):
        if pc not in rs.plans:
            return
        await asyncio.sleep(0.02)
    raise AssertionError(f"still restarting: {rs.plans.get(pc)}")


async def test_services_running_before_an_update_start_again_after_it_and_the_line_says_so(package, caplog):
    caplog.set_level(logging.INFO, logger="test-courier-restarts")
    r, dev, remotes, rs, s = rig(package)
    seen = []
    dev.on_apply = lambda: seen.append(rs.line("MSI"))
    s.start("MSI")
    await asyncio.wait_for(s.jobs["MSI"].task, 10)
    assert seen == [{"phase": "before", "words": "voice and decisions", "many": True}]
    assert crs.note_text(seen[0]) == "voice and decisions restart after"
    line = rs.line("MSI")
    assert line and line["phase"] == "restarting" and crs.note_text(line) == "voice and decisions restarting"
    assert s.status()["devices"]["MSI"]["restart"] == line                    # (the Other devices row reads it from here)
    await settled(rs)
    assert sorted(dev.started) == ["decisions", "voice"] and dev.state == {"voice": "ready", "decisions": "ready"}
    assert rs.line("MSI") is None and s.status()["devices"]["MSI"]["restart"] is None          # back to the normal status
    text = caplog.text
    assert "Restarting the voice on MSI after the Courier update" in text and "Restarting the decision model on MSI after the Courier update" in text
    assert "The voice on MSI is ready again after the Courier update (" in text and "The decision model on MSI is ready again after the Courier update (" in text


async def test_with_start_myself_on_what_ran_still_comes_back_and_a_lost_start_is_sent_again(package):
    r, dev, remotes, rs, s = rig(package)
    rs.by_hand = lambda: True                                                 # "Start other devices' models myself"
    dev.lose.add("voice")
    seen = []
    dev.on_apply = lambda: seen.append(crs.note_text(rs.line("MSI")))
    s.start("MSI")
    await asyncio.wait_for(s.jobs["MSI"].task, 10)
    assert seen == ["voice and decisions restart after"]
    await settled(rs)
    assert sorted(dev.started) == ["decisions", "voice", "voice"] and dev.state == {"voice": "ready", "decisions": "ready"}


async def test_what_the_person_stops_while_it_comes_back_stays_stopped(package):
    r, dev, remotes, rs, s = rig(package)
    dev.lose.add("voice")                                                     # (not running yet when the person presses Stop)
    s.start("MSI")
    await asyncio.wait_for(s.jobs["MSI"].task, 10)
    await asyncio.sleep(0.03)
    crs.note_stopped(remotes, "MSI", "voice")
    await settled(rs)
    await asyncio.sleep(0.2)                                                  # (past the time a lost start would be sent again)
    assert dev.started.count("voice") <= 1 and dev.state.get("voice") is None and dev.state["decisions"] == "ready"


async def test_a_start_asked_for_during_the_update_is_held_and_not_lost(package, caplog):
    caplog.set_level(logging.INFO, logger="test-courier-restarts")
    r, dev, remotes, rs, s = rig(package, running=())                  # nothing ran before: the device came online mid-update and asked for its voice
    held = []
    dev.on_apply = lambda: held.append((rs.hold("MSI", "voice", "voice"), list(dev.started)))
    s.start("MSI")
    await asyncio.wait_for(s.jobs["MSI"].task, 10)
    assert held == [(True, [])]                                               # held, nothing sent while the update was applied
    assert rs.hold("MSI", "voice", "voice") is False                          # (after the update nothing is held any more)
    await settled(rs)
    assert dev.started == ["voice"] and dev.state.get("voice") == "ready"
    assert "Starting the voice on MSI after its Courier update (it is updating now)" in caplog.text


async def test_a_start_lost_to_the_restart_is_sent_again_once(package, caplog):
    caplog.set_level(logging.INFO, logger="test-courier-restarts")
    r, dev, remotes, rs, s = rig(package, running=())
    dev.lose.add("voice")
    dev.start("voice")                                                        # (sent, and lost: the Courier was restarting)
    rs.watch(r, "voice", "voice")
    for _ in range(300):
        if dev.state.get("voice") == "ready":
            break
        await asyncio.sleep(0.02)
    assert dev.started == ["voice", "voice"] and dev.state["voice"] == "ready"
    assert "The voice on MSI wasn't running after it was started, so it was started again" in caplog.text


async def test_a_stuck_starting_is_asked_afresh_and_let_go(package, caplog):
    caplog.set_level(logging.INFO, logger="test-courier-restarts")
    r, dev, remotes, rs, s = rig(package, running=(), slow=10 ** 6)
    rs.stuck = 0.2
    dev.start("voice")
    rs.watch(r, "voice", "voice")
    task = rs._follows[("MSI", "voice")]
    await asyncio.wait_for(task, 5)
    assert remotes.applied and remotes.applied[-1][1]["voice"]["state"] == "starting"          # the page shows what the device says now
    assert "The voice on MSI still says it is starting after" in caplog.text and dev.started == ["voice"]


async def test_the_overview_row_says_updating_courier_and_what_restarts_then_clears():
    from tests.test_overview import base
    pc = {"id": "MSI", "name": "MSI", "online": False, "updating": True, "kind": "courier", "models": [], "problem": None, "coveredBy": None}
    before = {"phase": "before", "words": "voice and decisions", "many": True}
    m = next(x for x in base(pcs=[{**pc, "restart": before}])["machines"] if x.get("id") == "MSI")
    assert m["word"] == "Updating Courier" and m["level"] == "off" and m["updNote"] == "voice and decisions restart after"
    back = {**pc, "online": True, "updating": False, "restart": {"phase": "restarting", "words": "voice", "many": False}}          # answering again, the voice still starting
    m = next(x for x in base(pcs=[back])["machines"] if x.get("id") == "MSI")
    assert m["word"] == "Updating Courier" and m["updNote"] == "voice restarting"
    m = next(x for x in base(pcs=[{**back, "restart": None}])["machines"] if x.get("id") == "MSI")
    assert m["word"] == "Online" and "updNote" not in m                     # running again: the normal status
