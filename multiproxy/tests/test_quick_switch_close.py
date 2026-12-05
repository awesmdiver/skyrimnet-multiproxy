"""Quick Switch: every opened list closes (Escape, a click outside, the control again, its Close link), only one is open at a time, focus goes back to the control, and a list is as
tall as what it holds (an empty one is one short line). Drawn and driven under Node with stand-in data (quick_switch_ui.py, quick_switch_presets_ui.py)."""
import json

import quick_switch_ui
from tests.test_overview import needs_node
from tests.test_quick_switch_card import ai, data, entry, node, script
from tests.test_quick_switch_presets_ui import ST, T

KEYS = "const esc_ = { key: 'Escape', defaultPrevented: false, preventDefault() { this.defaultPrevented = true; } };\n"
OUTSIDE = "const outside = { target: { isConnected: true, closest: () => null } };\n"


def run(body, st=None, tasks=None):
    d = data(tasks or T)
    src = script("qp.st = " + json.dumps(st or ST) + ";\n" + KEYS + OUTSIDE + "async function main() {" + body + "}\nmain();", d)
    return node(src)


STATE = "({ open: !!qs.open, several: !!qs.several, save: !!qp.save, manage: qp.manage, panel: !!qp.panel })"


@needs_node
def test_escape_closes_the_preset_list_and_changes_nothing():
    out = run("qpOpen(); const before = !!qs.open; qsOnKey(esc_); console.log(JSON.stringify({ before: before, after: " + STATE + ", calls: calls.length, prevented: esc_.defaultPrevented }));")
    assert out["before"] is True and out["after"]["open"] is False and out["calls"] == 0 and out["prevented"] is True


@needs_node
def test_a_click_outside_closes_every_kind_of_list_but_a_click_inside_or_on_an_opener_does_not():
    out = run("""
const res = {};
const inside = { target: { isConnected: true, closest: sel => sel.indexOf('qs-pickbox') >= 0 ? {} : null } };
const opener = { target: { isConnected: true, closest: sel => sel === '[onclick]' ? { getAttribute: () => 'qpOpen()' } : null } };
const gone = { target: { isConnected: false, closest: () => null } };
qpOpen(); qsOnClick(inside); res.inside = !!qs.open; qsOnClick(opener); res.opener = !!qs.open; qsOnClick(gone); res.gone = !!qs.open; qsOnClick(outside); res.picker = !!qs.open;
qsSeveralToggle(); qsOnClick(outside); res.several = !!qs.several;
qpSaveOpen(); qsOnClick(outside); res.save = !!qp.save;
qpManage(); qsOnClick(outside); res.manage = qp.manage;
qp.panel = { id: 'p2', name: 'All local', missing: [] }; qsOnClick(outside); res.panel = !!qp.panel;
console.log(JSON.stringify(res));
""")
    assert out == {"inside": True, "opener": True, "gone": True, "picker": False, "several": False, "save": False, "manage": False, "panel": False}


@needs_node
def test_pressing_the_control_again_closes_its_list():
    out = run("""
const res = {};
qpOpen(); qpOpen(); res.preset = !!qs.open;
qsCard({}); qsOpen(0, 'service'); qsOpen(0, 'service'); res.row = !!qs.open;
qsSeveralToggle(); res.severalOn = !!qs.several; qsSeveralToggle(); res.severalOff = !!qs.several;
qpSaveOpen(); res.saveOn = !!qp.save; qpSaveOpen(); res.saveOff = !!qp.save;
qpManage(); res.manageOn = qp.manage; qpManage(); res.manageOff = qp.manage;
qsCard({}); qsSeveralToggle(); qsSeveralOpen('service'); res.innerOn = !!qs.open; qsSeveralOpen('service'); res.innerOff = !!qs.open; res.stillSeveral = !!qs.several;
console.log(JSON.stringify(res));
""")
    assert out == {"preset": False, "row": False, "severalOn": True, "severalOff": False, "saveOn": True, "saveOff": False, "manageOn": True, "manageOff": False,
                   "innerOn": True, "innerOff": False, "stillSeveral": True}


@needs_node
def test_every_panel_has_a_close_link_that_closes_it_without_choosing():
    out = run("""
const res = {};
qpOpen(); res.pickLink = qsCard({}).indexOf('qsClose(true)') >= 0; qsClose(true); res.pickClosed = !qs.open;
qsSeveralToggle(); res.severalLink = qsCard({}).indexOf('onclick="qsSeveralToggle()">Cancel</button>') >= 0; qsSeveralToggle(); res.severalClosed = !qs.several;          // (Set several at once closes with its Cancel: 2026-12-04 tidy-up)
qpSaveOpen(); res.saveLink = qsCard({}).indexOf('qpSaveCancel()') >= 0; qpSaveCancel(); res.saveClosed = !qp.save;
qpManage(); res.manageLink = qsCard({}).indexOf('onclick="qpManage()"') >= 0 && qsCard({}).indexOf('qs-closelnk') >= 0; qpManage(); res.manageClosed = !qp.manage;
qp.panel = { id: 'p2', name: 'All local', missing: [{ task: 'dialogue', label: 'Dialogue', words: 'w', result: 'r', backup: false }] };
res.panelLink = qsCard({}).indexOf('qpCancel()') >= 0; qpCancel(); res.panelClosed = !qp.panel;
res.calls = calls.length;
console.log(JSON.stringify(res));
""")
    assert all(out[k] is True for k in out if k != "calls") and out["calls"] == 0
    assert "close: 'Close'" in quick_switch_ui.JS, "the page's existing word for it"


@needs_node
def test_only_one_list_is_open_at_a_time():
    out = run("""
const res = {};
qpOpen(); qpManage(); res.managePicker = !!qs.open; res.manage = qp.manage;
qsSeveralToggle(); res.severalManage = qp.manage; res.several = !!qs.several;
qsCard({}); qsOpen(0, 'service'); res.rowSeveral = !!qs.several; res.row = !!qs.open;
qpSaveOpen(); res.savePicker = !!qs.open; res.save = !!qp.save;
qpOpen(); res.presetSave = !!qp.save; res.preset = !!qs.open;
console.log(JSON.stringify(res));
""")
    assert out == {"managePicker": False, "manage": True, "severalManage": False, "several": True, "rowSeveral": False, "row": True, "savePicker": False, "save": True, "presetSave": False, "preset": True}


@needs_node
def test_focus_goes_back_to_the_control_that_opened_the_list():
    out = run("""
let focused = 0;
const opener = { getAttribute: () => 'qpOpen()', focus() { focused++; } };
document.querySelectorAll = () => [opener];
window.event = { target: { closest: () => ({ getAttribute: () => 'qpOpen()' }) } };
qpOpen(); qsOnKey(esc_);
await new Promise(r => setTimeout(r, 20));
console.log(JSON.stringify({ focused: focused, opener: qs.openers.pick }));
""")
    assert out == {"focused": 1, "opener": "qpOpen()"}


@needs_node
def test_an_empty_list_is_one_short_line_and_a_long_one_is_capped_and_scrolls():
    out = run("""
qp.st = { presets: [], current: null };
qpOpen(); qsCard({});
const empty = qsListHtml();
qp.st = { presets: Array.from({ length: 40 }, (_, i) => ({ id: 'p' + i, name: 'Preset ' + i })), current: null };
qsListRedraw(); const long = qsListHtml();
console.log(JSON.stringify({ empty: empty, long: long, rows: (long.match(/class="qs-opt/g) || []).length }));
""")
    assert "Manage presets" in out["empty"], "an empty list still has its one row: Manage presets"
    assert 'style="height:1394px"' in out["long"] and out["rows"] <= 12, "only what is on screen is drawn, and the box scrolls"
    css = quick_switch_ui.CSS
    assert "height:264px" not in css and "max-height:274px" in css, "capped at 8 rows (8 x 34 px + the border), never a fixed tall box"
    assert ".qs-empty { padding:6px 12px;" in css


# (the Use model choice and its own close-on-Escape left the Providers page in its new look, #652: nothing of it is left to close)
