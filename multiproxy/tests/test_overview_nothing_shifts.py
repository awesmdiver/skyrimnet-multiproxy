"""Overview: nothing shifts while the page first loads (2026-11-23).

A device that has not answered yet says "Checking" (grey), never "Offline" and never "too old to update"; the Machines and the Models and services tables
are fixed-layout grids with one reserved action cell; every row that lives on a device being updated says the device's word.
"""
import re

import courier_update_sender as cus
import other_pcs
import overview
import overview_ui
from tests.test_overview import draw, needs_node
from tests.test_overview import base
from tests.test_overview_status_popover import data, model
from tests.test_overview_updating_courier import _pc
from tests.test_update_courier_overview import devs, machine, page


def _remote(online=None, **kw):
    return other_pcs.Remote(id="MSI", kind="courier", name="MSI", base="http://192.168.1.50:8100", online=online, **kw)


def test_a_device_that_has_not_answered_yet_is_still_being_checked_for_a_few_seconds():
    r = _remote(online=False)
    now = r.created_at + 3
    assert r.shown_online(now) is None, "a first failed try is not 'Offline' yet"
    assert r.shown_online(r.created_at + other_pcs.FIRST_ANSWER_GRACE_SECONDS + 1) is False, "a real, lasting failure is Offline"


def test_a_device_that_answered_before_or_refused_the_code_is_shown_as_it_is():
    r = _remote(online=True)
    r.note_state()
    r.online = False
    assert r.shown_online(r.created_at + 1) is False
    c = _remote(online=False, code_changed=True)
    assert c.shown_online(c.created_at + 1) is False


def test_the_machines_row_of_a_device_not_asked_yet_says_checking_in_grey_with_no_note():
    d = base(pcs=[_pc(online=None)], uses={}, routes=[], tracking=False, figures=None)
    m = next(x for x in d["machines"] if x["name"] == "MSI")
    assert m["word"] == "Checking" and m["level"] == "off" and not m.get("notes")
    assert not [a for a in d["attention"] if a["name"] == "MSI"]


def test_the_decision_engine_and_voice_rows_on_an_updating_device_say_updating_courier():
    for key, svc in (("decisions", {"installed": True, "state": "unreachable", "pc": "MSI", "fallback": True}), ("voice", {"installed": True, "state": "unreachable", "pc": "MSI"})):
        kw = {key: svc}
        d = base(pcs=[_pc(online=False, updating=True)], uses={}, routes=[], tracking=False, figures=None, **kw)
        row = next(r for r in d["v2"]["models"] if r["key"] == key)
        assert row["word"] == overview.UPDATING_WORD and row["level"] == "off", key
        assert row.get("action") in (None, {}), "no Start / Stop while it restarts"


def test_the_decision_engine_row_of_a_device_not_asked_yet_says_checking():
    d = base(pcs=[_pc(online=None)], uses={}, routes=[], tracking=False, figures=None, decisions={"installed": True, "state": "unreachable", "pc": "MSI", "fallback": True})
    row = next(r for r in d["v2"]["models"] if r["key"] == "decisions")
    assert row["word"] == "Checking" and row["level"] == "off"


def test_the_update_report_flag_says_whether_the_device_has_sent_its_report():
    r = _remote(online=True)
    assert r.report is None
    assert cus.device_can_update(r.report) is False          # (the page must not read that as "too old": `reported` is what tells them apart)


def test_the_machines_table_is_a_fixed_grid_with_eight_columns_whatever_the_state():
    h0 = page([machine("This", "This device"), machine("MSI", "MSI")], devs(MSI=8), [])["html"]          # nothing to update
    h1 = page([machine("This", "This device"), machine("MSI", "MSI")], devs(MSI=7), ["MSI"])["html"]      # an update waiting
    for h in (h0, h1):
        assert 'class="ov-table ov-grid ov-machtable"' in h and h.count('<col class="c-') == 8
        head = h.split("<tr>")[1].split("</tr>")[0]
        assert head.count("<th") == 8, "the same eight columns with or without an update line (CPU, Memory and GPU temp since 2026-12-04)"
        assert re.findall(r'<td class="ov-ucc"', h).__len__() == 2, "every row has its action cell"
    assert 'class="ov-ucslot"></div>' in h0 and "ov-ucwide" not in h0, "an empty reserved cell, nothing else"


def test_the_css_fixes_the_layout_and_the_action_cell_width():
    css = overview_ui.CSS
    assert ".ov-grid { table-layout:fixed }" in css
    assert "col.c-uc { width:22rem }" in css and ".ov-ucslot { min-height:2.1rem" in css
    assert ".ov-modtable col.c-go" in css and "col.c-stat" in css


def test_the_status_column_has_room_for_updating_courier_and_more_on_a_wide_full_width_page():
    css = overview_ui.CSS
    base = float(re.search(r"\.ov-modtable col\.c-stat \{ width:([\d.]+)rem", css).group(1))
    assert base * 16 >= 124 + 12, '"Updating Courier" (124 px with its dot, measured in Chrome) and the cell padding'
    wide = [float(x) for x in re.findall(r'html\[data-width="full"\] \.ov-modtable col\.c-stat \{ width:([\d.]+)rem', css)]
    assert wide == [12.25, 19] and 19 * 16 >= 270 + 12          # ("SkyrimNet decisions active (OpenRouter)": 270 px)


def test_the_models_table_has_its_own_fixed_columns():
    assert "ov-modtable" in overview_ui.JS and '<colgroup><col class="c-name">' in overview_ui.JS


def test_the_vram_cell_has_room_for_the_longest_figure_and_its_bar():
    css = overview_ui.CSS
    num = lambda pattern: float(re.search(pattern, css).group(1))
    column = num(r"col\.c-mem \{ width:([\d.]+)rem") * 16
    padding = 2 * num(r"\.ov-table td \{ padding:\d+px (\d+)px")
    bar = num(r"\.ov-membar \{[^}]*?width:(\d+)px")
    text = len(overview._memory(100 * 1024, 128 * 1024)) * 0.62 * 0.88 * 16          # a generous width per character at the table's 0.88rem
    assert ".ov-bar2 { display:inline-flex; flex-direction:column;" in css and ".ov-bar2 .ov-membar { margin-left:0 }" in css          # (two lines since 2026-12-05: bar over figure)
    assert column - padding >= max(bar, text)
    wide = css.split("@container ovmach")[0]          # (the folded card's widths: tests/test_overview_machine_figures.py)
    others = sum(float(x) for x in re.findall(r"\.ov-machtable col\.c-(?:mach|mst|cpu|ram|mem|temp|uc) \{ width:([\d.]+)rem", wide))
    assert num(r"@container ovmach \(max-width:([\d.]+)rem\)") - others >= 4.5, "'Running here' keeps its room in the wide layout"


def test_a_size_with_no_live_use_keeps_the_bars_room_so_the_figures_line_up():
    h = page([dict(machine("This", "This device"), memory="32 GB", memPct=None)], devs(), [])["html"]
    assert '<span class="ov-membar ov-nobar" aria-hidden="true"></span><span class="ov-bfig">32 GB</span></span></td>' in h, "the empty bar's line stays above the figure"
    assert ".ov-membar.ov-nobar { visibility:hidden }" in overview_ui.CSS


def test_this_device_and_a_short_name_pill_fit_the_machine_column_whole():
    # The director saw "This device..." on test40 (2026-12-04): the PC's name pill was cut. "This device" and a pill like "Area-51" fit at both widths; a long one ends in "..."
    css = overview_ui.CSS
    num = lambda pattern, s=css: float(re.search(pattern, s).group(1))
    padding = 2 * num(r"\.ov-table td \{ padding:\d+px (\d+)px")
    name = len("This device") * 0.55 * 0.88 * 16          # (bold, at the table's 0.88rem; about 73 px in Chrome)
    pill = len("Area-51") * 0.55 * 0.72 * 16 + 16 + 2 + 6          # (its text, padding, border and the gap before it; about 62 px in Chrome)
    narrow = css.split("@container ovmach")[1].split("\n  }")[0]
    for layout in (css.split("@container ovmach")[0], narrow):
        assert num(r"col\.c-mach \{ width:([\d.]+)rem", layout) * 16 - padding >= name + pill
    assert ".ov-mname b:not(:last-child) { flex:none }" in css, "'This device' never gives way: the pill does"
    assert ".ov-mname .sk-tag { flex:0 1 auto; min-width:0; overflow:hidden; text-overflow:ellipsis }" in css
    assert ".ov-mname b { flex:0 1 auto; min-width:0; overflow:hidden; text-overflow:ellipsis }" in css, "a long device name ends in ..."
    h = page([dict(machine("This", "This device"), sub="Area-51"), machine("MSI", "The-very-long-gaming-rig-name-in-the-den")], devs(), [])["html"]
    assert '<td class="ov-mcell"><span class="ov-mname" title="This device"><b>This device</b><span class="sk-tag" title="Area-51">Area-51</span></span></td>' in h
    assert '<span class="ov-mname" title="The-very-long-gaming-rig-name-in-the-den"><b>' in h, "the whole name on hover"


@needs_node
def test_a_rows_result_sits_left_of_its_buttons_in_room_that_is_always_there():
    d = data(lines=[])
    d["v2"]["models"] = [model("local:a", "Gemma", test={"model": "x"})]
    h = draw(d)
    assert '<td class="ov-act"><div class="ov-actrow"><span class="ov-resslot"></span><span class="ov-btns">' in h, "empty, but there: nothing moves when a result comes"
    css = overview_ui.CSS
    assert ".ov-resslot { flex:1 1 0; min-width:6.5rem; contain:inline-size" in css and "'<div>' + ovStatusNote" not in overview_ui.JS, "never a second line"
