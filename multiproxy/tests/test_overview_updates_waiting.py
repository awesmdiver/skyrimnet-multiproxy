"""The Overview shows every update waiting: one button per machine, "1 update ▾" / "2 updates ▾", whose pop-up updates each one right there (5.1); the dot stays.
Fake data only: nothing is asked of GitHub, a device or a real engine."""
import asyncio
import json

import pytest

import overview
from tests.test_other_pcs_screen import NODE
from tests.test_update_courier_overview import devs, device_rows, machine, page, words


def this_pc(updates=None):
    m = machine("", "This device")
    m.pop("id")
    m["tab"] = {"to": "local"}
    if updates is not None:
        m["updates"] = updates
    return m


ENGINE = overview.update_entry("llama.cpp", "b12001", {"to": "local", "scroll": "lmEngine"})


# ---- the page --------------------------------------------------------------------------------------------------------------------------------------------
# 5.1 (design/mockup-updates-available-button.html, Revision 2): every update a machine has is one accent button at the end of its row, "1 update ▾" / "2 updates ▾", which opens
# the Overview's own pop-up (one line per update, each with an Update button that runs it right there). No warning on the row for an update, and the dot stays.
@pytest.mark.skipif(NODE is None, reason="Node isn't installed")
class TestThePage:
    def test_this_pcs_engine_update_is_one_button_on_its_row_and_no_warning(self):
        row = device_rows(page([this_pc([ENGINE])], {}, [])["html"])[0]
        assert ">1 update ▾</button>" in row and 'class="ov-upbtn"' in row and "ovUpToggle('this'" in row
        assert "llama.cpp" not in words(row) and "b12001" not in words(row) and "mp-wl" not in row and "ov-mwarnpop" not in row
        assert 'class="ov-dot ok"' in row          # (an update waiting is not a fault: the dot stays green)

    def test_up_to_date_shows_nothing(self):
        h = page([this_pc([])], {}, [])["html"]
        assert "ov-upbtn" not in h and "update" not in words(h).lower()

    def test_the_pop_up_lists_each_update_with_its_own_update_button_and_a_compact_x(self):
        m = machine("MSI", "MSI")
        m["updates"] = [overview.update_entry("Claude", "2.3.0", {"to": "other", "openPc": "MSI"})]
        got = page([m], devs(MSI=8), [], extra=_after_draw([m], "posted.push(ovUpPopHtml('MSI'));"))
        pop = got["posted"][0]
        assert "Updates for MSI" in words(pop) and "Claude" in words(pop) and "<code>2.3.0</code> is out" in pop
        assert "ovUpStart('MSI', 'claude')" in pop and ">Update</button>" in pop
        assert 'class="mp-x" title="Close"' in pop and ">Close</button>" not in pop
        assert "Update all" not in pop, "Update all shows from two waiting"

    def test_two_updates_say_how_many_and_the_pop_up_has_update_all(self):
        m = machine("MSI", "MSI")
        m["updates"] = [overview.update_entry("Claude", "2.3.0", {"to": "other", "openPc": "MSI"}), overview.update_entry("Copilot", "1.2", {"to": "other", "openPc": "MSI"})]
        got = page([m], devs(MSI=7), ["MSI"], extra=_after_draw([m], "ovUpOpen = 'MSI'; ovUpAllShown = true; posted.push(ovUpPopHtml('MSI'));"))
        row = device_rows(got["html"])[0]
        assert ">3 updates ▾</button>" in row, "the Courier, Claude and Copilot: one button"
        pop = words(got["posted"][0])
        assert pop.index("Courier") < pop.index("Claude") < pop.index("Copilot") and "1.8 is out" in pop and pop.endswith("Update all")

    def test_a_problem_is_in_the_running_here_list_beside_the_button(self):
        m = this_pc([ENGINE])
        m["things"] = [overview.machine_thing("voice", "Voice", "not working", "No voices", level="bad")]
        row = device_rows(page([m], {}, [])["html"])[0]
        assert "Voice · not working" in words(row) and "bm-svc-pin bm-bad" in row and ">1 update ▾</button>" in row

    def test_while_one_runs_the_row_says_updating_and_its_line_shows_the_bar_then_updated(self):
        d = devs(MSI=7)
        d["MSI"]["job"] = {"state": "sending", "percent": 45, "to": 8}
        m = machine("MSI", "MSI")
        got = page([m], d, ["MSI"], extra=_after_draw([m], "posted.push(ovUpPopHtml('MSI'));"))
        row = device_rows(got["html"])[0]
        assert 'class="ghost ov-upbtn"' in row and ">Updating…</button>" in row, "the muted button, so progress shows with the pop-up closed"
        pop = got["posted"][0]
        assert "Updating to <code>1.8</code>" in pop and 'style="width:45%"' in pop and ">Update</button>" not in pop
        # finished while the pop-up is open: "✓ Updated" on its line until it closes, then the button goes
        done = page([m], devs(MSI=8), [], extra=("ovUpRun['MSI|courier'] = { phase: 'done', item: { key: 'courier', what: 'Courier', version: '1.8', kind: 'courier', id: 'MSI' } }; ovUpOpen = 'MSI';\n"
                                                 + _after_draw([m], "posted.push(ovUpPopHtml('MSI')); ovUpOpen = null; ovUpForget('MSI'); posted.push(ovHtml(" + json.dumps(_data([m])) + "));")))
        assert "✓ Updated" in done["posted"][0] and "<code>1.8</code>" in done["posted"][0]
        assert "ov-upbtn" not in done["posted"][1], "all done and closed: no button"

    def test_a_failure_is_the_warning_line_in_its_own_line_with_update_to_try_again(self):
        d = devs(MSI=7)
        d["MSI"]["job"] = {"state": "failed", "code": "unreachable", "to": 8}
        m = machine("MSI", "MSI")
        got = page([m], d, ["MSI"], extra=_after_draw([m], "posted.push(ovUpPopHtml('MSI'));"))
        pop = got["posted"][0]
        assert "lm-warn ov-upv" in pop and "MSI didn't come back" in words(pop).replace("&#39;", "'") and ">Update</button>" in pop
        assert "didn" not in words(device_rows(got["html"])[0]), "a failure is said in the pop-up, not on the row"


def _data(machines):
    return {"machines": machines, "mcols": {}, "tiles": [], "groups": [], "cols": {}}


def _after_draw(machines, js):
    """Draw the page (so the pop-up knows each machine's updates), then run `js`."""
    return "ovHtml(" + json.dumps(_data(machines)) + ");\n" + js


# The pop-up's Update runs the very call the thing's own tab makes with its Update button (5.1).
@pytest.mark.skipif(NODE is None, reason="Node isn't installed")
@pytest.mark.parametrize("what,key,tab_call", [("Claude", "claude", "ccAct('MSI', 'update')"), ("Copilot", "copilot", "cpAct('MSI', 'update')")])
def test_the_pop_ups_update_calls_the_same_action_as_the_tabs_own_button(what, key, tab_call):
    import claude_ui
    import copilot_ui
    m = machine("MSI", "MSI")
    m["updates"] = [overview.update_entry(what, "2.3.0", {"to": "other", "openPc": "MSI"})]
    js = _after_draw([m], "await ovUpStart('MSI', '" + key + "'); const fromPop = posted.splice(0); await " + tab_call + "; posted.push({ fromPop, fromTab: posted.splice(0) }); clearInterval(ovUpTimer);")
    got = page([m], devs(MSI=8), [], extra=js, scripts=claude_ui.CLAUDE_JS + "\n" + copilot_ui.COPILOT_JS)["posted"][0]
    assert got["fromPop"] == got["fromTab"] == [["/config/" + key + "/pc/update", {"id": "MSI"}]]


# ---- the data --------------------------------------------------------------------------------------------------------------------------------------------
def test_tool_updates_come_from_the_courier_report_only_when_waiting():
    rep = {"claude": {"updateAvailable": True, "latestVersion": "2.3.0"}, "copilot": {"updateAvailable": False, "latestVersion": "1.1"}}
    assert overview.tool_updates("MSI", rep) == [{"what": "Claude", "version": "2.3.0", "tab": {"to": "other", "openPc": "MSI"}}]
    assert overview.tool_updates("MSI", {}) == [] and overview.tool_updates("MSI", None) == []


def test_this_pcs_engine_update_reaches_the_overview_data(proxy_module, monkeypatch):
    async def offer(force=False):
        return {"available": True, "build": "b12001", "sizeBytes": 1}
    monkeypatch.setattr(proxy_module.local_svc, "engine_update_info", offer)
    assert asyncio.run(proxy_module._overview_this_pc_updates()) == [ENGINE]

    async def none(force=False):
        return {"available": False}
    monkeypatch.setattr(proxy_module.local_svc, "engine_update_info", none)
    assert asyncio.run(proxy_module._overview_this_pc_updates()) == []

    async def broken(force=False):
        raise OSError("offline")
    monkeypatch.setattr(proxy_module.local_svc, "engine_update_info", broken)
    assert asyncio.run(proxy_module._overview_this_pc_updates()) == []
