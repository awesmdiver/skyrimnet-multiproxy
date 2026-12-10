"""Update all really updates everything, also after the Courier restarts (2026-12-07, seen live: only the Courier updated, Claude was dropped without a word).

A device lists no updates while its Courier restarts, so Update all carries its own list from the press to the end. Fake data only.
"""
import json

import pytest

import overview
from tests.test_other_pcs_screen import NODE
from tests.test_update_courier_overview import devs, machine, page, words

pytestmark = pytest.mark.skipif(NODE is None, reason="Node isn't installed")


def data(m):
    return {"machines": [m], "mcols": {}, "tiles": [], "groups": [], "cols": {}}


def msi(*tools, **more):
    m = machine("MSI", "MSI")
    m["updates"] = [overview.update_entry(what, "2.3.0", {"to": "other", "openPc": "MSI"}) for what in tools]
    m.update(more)
    return m


# A pretend device: `ovUpAction` records what was pressed, every wait is one second of a pretend clock, and `at[n]` happens at the n-th second.
SETUP = """
let now = 1000000, tick = 0; Date.now = () => now;
const ran = [], at = {}, seen = {};
const report = (kind, more) => { opState = opState || { servers: [{ id: 'MSI', kind: 'courier', online: true, report: {} }] }; opState.servers[0].report[kind] = Object.assign({ state: 'ready', installed: true, version: '2.2.0', latestVersion: '2.3.0', updateAvailable: true }, more || {}); };
const updated = kind => report(kind, { version: '2.3.0', updateAvailable: false });
const device = more => { ucInfo.devices.MSI = Object.assign({ build: 7, canUpdate: true, online: true, job: null }, more); };
const lists = m => { ovLast = Object.assign({}, ovLast, { machines: [m] }); };
const restarting = () => lists(__RESTARTING__);
const keys = () => ovUpBy.MSI.items.map(it => it.key);
ovUpAsk = async () => {};
ovUpSleep = async () => { tick++; now += 1000; if (at[tick]) at[tick](); ovUpSettleAll(); ovRepaint(); if (tick > 2000) throw new Error('never ended'); };
report('claude'); report('copilot');
"""


def run(m, build, script):
    restarting = msi()
    restarting["updNote"] = "voice restarting"
    js = (SETUP.replace("__RESTARTING__", json.dumps(restarting)) + "ovLast = " + json.dumps(data(m)) + "; ovHtml(ovLast); ovUpOpen = 'MSI'; ovUpAllShown = true;\n" +
          script + "\nclearInterval(ovUpTimer); clearTimeout(ucTimer);")
    got = page([m], devs(MSI=build), ["MSI"] if build < 8 else [], extra=js)["posted"][-1]
    got["pop"] = words(got["pop"]).replace("&#39;", "'")
    return got


END = "posted.push({ ran, seen, pop: ovUpPopHtml('MSI') });"

# The Courier updates: it is away for a few seconds, then back on the new build while the voice is still starting (and the device still lists nothing).
COURIER_THEN_CLAUDE = """
ovUpAction = async it => {
  ran.push([it.kind, tick]);
  if (it.kind === 'courier') { device({ job: { state: 'installing', to: 8 }, online: false }); restarting(); }
  else { seen.restartAtClaude = (ucInfo.devices.MSI.restart || {}).phase; updated(it.kind); }
};
at[5] = () => device({ build: 8, restart: { phase: 'restarting', words: 'voice', many: false } });
at[60] = () => device({ build: 8 });
"""


def test_claude_still_runs_after_the_courier_while_the_device_lists_nothing():
    got = run(msi("Claude"), 7, COURIER_THEN_CLAUDE + """
at[2] = () => { seen.waiting = ovUpPopHtml('MSI'); };
await ovUpAll('MSI');
while (ovUpRunning()) await ovUpSleep();
""" + END)
    assert [k for k, _ in got["ran"]] == ["courier", "claude"]
    assert got["ran"][1][1] >= 5, "Claude waits until the Courier answers again"
    assert got["seen"]["restartAtClaude"] == "restarting" and got["ran"][1][1] < 60, "and does not wait for the voice"
    waiting = words(got["seen"]["waiting"])
    assert "Courier" in waiting and "Claude 2.3.0 is out" in waiting, "its line stays while it waits its turn"
    assert got["pop"].count("✓ Updated") == 2


def test_closing_and_opening_the_pop_up_mid_run_keeps_every_line():
    got = run(msi("Claude"), 7, COURIER_THEN_CLAUDE + """
at[3] = () => { ovUpClose(false); ovRepaint(); seen.closed = ovUpBtn(ovLast.machines[0]); ovUpToggle('MSI'); };
at[8] = () => { ovUpClose(false); ovRepaint(); ovUpOpen = 'MSI'; seen.later = keys(); };
document.getElementById = (was => id => id === 'ovUpPop' ? { style: {}, setAttribute: () => {} } : was(id))(document.getElementById);
await ovUpAll('MSI');
while (ovUpRunning()) await ovUpSleep();
""" + END)
    assert "Updating…" in got["seen"]["closed"]
    assert got["seen"]["later"] == ["courier", "claude"]
    assert [k for k, _ in got["ran"]] == ["courier", "claude"]


def test_a_device_that_does_not_come_back_says_so_on_the_line_that_never_ran():
    got = run(msi("Claude"), 7, """
ovUpAction = async it => { ran.push([it.kind, tick]); device({ job: { state: 'installing', to: 8 }, online: false }); restarting(); };
at[5] = () => device({ online: false, job: { state: 'failed', code: 'unreachable', to: 8 } });
await ovUpAll('MSI');
""" + END)
    assert [k for k, _ in got["ran"]] == ["courier"]
    assert got["pop"].count("MSI didn't come back") == 2 and "Claude" in got["pop"]


def test_every_tool_runs_even_when_the_list_empties_between_them():
    got = run(msi("Claude", "Copilot"), 8, """
ovUpAction = async it => { ran.push([it.kind, tick]); updated(it.kind); restarting(); };
await ovUpAll('MSI');
""" + END)
    assert [k for k, _ in got["ran"]] == ["claude", "copilot"] and got["pop"].count("✓ Updated") == 2


def test_a_tool_removed_meanwhile_is_a_failure_line_not_a_silent_skip():
    got = run(msi("Claude", "Copilot"), 8, """
ovUpAction = async it => { ran.push([it.kind, tick]); updated(it.kind); report('copilot', { installed: false, state: 'not_installed', version: null, updateAvailable: false }); restarting(); };
await ovUpAll('MSI');
""" + END)
    assert [k for k, _ in got["ran"]] == ["claude"]
    assert "Copilot" in got["pop"] and "Update didn't go through" in got["pop"]


def test_a_courier_that_has_not_looked_up_the_newest_version_yet_is_not_updated():
    item = {"key": "claude", "what": "Claude", "version": "2.3.0", "kind": "claude", "id": "MSI"}
    got = run(msi("Claude"), 8, "report('claude', { latestVersion: null, updateAvailable: false });\n"
              "posted.push({ ran, seen: ovUpLive(" + json.dumps(item) + ", null), pop: '' });")
    assert got["seen"] == {}
