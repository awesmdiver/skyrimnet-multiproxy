"""The Quick Switch tab (2026-11-22): the card has its own tab right after Overview.

The card's own behaviour is tests/test_quick_switch_card.py and test_quick_switch_presets_ui.py (moved, not rebuilt). Here: where the tab is, that the Overview no longer carries the card,
that the setup box and its link sit at the top of the new tab, the address, and every changed word.
"""
import re

import get_started_ui
import quick_switch_tab_ui
import quick_switch_ui
import slow_page_ui
import task_choices


def _page(test_client):
    return test_client.get("/").text


def _pane(html, pane_id):
    start = html.index(f'<div id="{pane_id}"')
    nxt = re.search(r'<div id="pane[A-Z]\w*"', html[start + 10:])
    return html[start:start + 10 + nxt.start()] if nxt else html[start:]


def test_the_tab_is_right_after_overview_and_named_quick_switch(test_client):
    html = _page(test_client)
    bar = html[html.index('<div class="tabs">'):html.index('<div id="paneOverview">')]
    tabs = re.findall(r"showMainTab\('(\w+)'\)\">([^<]+)<", bar)
    assert tabs[:3] == [("overview", "Overview"), ("qswitch", "Quick Switch"), ("setup", "Providers")]
    assert 'id="tabQuickSwitch"' in bar and quick_switch_tab_ui.HASH == "#quick-switch" and quick_switch_tab_ui.KEY == "qswitch"


def test_the_pane_follows_the_overview_pane_and_starts_hidden_with_the_setup_box_first(test_client):
    html = _page(test_client)
    assert html.index('<div id="paneOverview">') < html.index('<div id="paneQuickSwitch"') < html.index('<div id="paneSetup"')
    pane = _pane(html, "paneQuickSwitch")
    assert '<div id="paneQuickSwitch" style="display:none">' in pane
    assert 'id="qsSnSetup"' not in pane, "the setup steps are drawn inside the card, only before SkyrimNet has sent anything"
    over = _pane(html, "paneOverview")
    assert "qsCardBox" not in over and "qsSnSetup" not in over and "ovSnSetup" not in html


def test_show_main_tab_knows_the_new_tab_and_opens_the_overview_refresh_for_it(test_client):
    html = _page(test_client)
    assert "['tabQuickSwitch', 'qswitch']" in html and "['paneQuickSwitch', 'qswitch']" in html
    assert "if (which === 'overview' || which === 'qswitch') ovOpened(); else ovClosed();" in html
    assert "if (which === 'qswitch') qsTabOpened(); else qsTabClosed();" in html
    assert "function qsTabOpened()" in html and "'#quick-switch'" in html and "qsFromHash" in html


def test_the_overview_draws_no_card_and_one_draw_fills_both_places(test_client):
    html = _page(test_client)
    assert "ovTitle(d) + ovSkyrimNet(d)" in html and "ovTitle(d) + qsCard(d)" not in html
    assert "if (q) q.innerHTML = qsCard(d);" in html and "function ovPaint(d)" in html
    assert "jumpIds(['ovMachines', 'ovModels'])" in html, "the Overview's jump row no longer lists the card"


def test_the_log_names_the_new_tab():
    assert slow_page_ui.TABS["qswitch"] == "Quick Switch tab"
    assert ["/config/task-choices", "Quick Switch tab"] in slow_page_ui.PARTS
    assert slow_page_ui.PARTS.index(["/config/task-choices", "Quick Switch tab"]) < slow_page_ui.PARTS.index(["/config/", "Providers tab"]), "before the catch-all"


def test_every_changed_word_points_at_the_new_tab():
    assert task_choices.FIRST_DEFAULT_WORDS == "Everything else now uses {service}, {model}. Change it any time in Quick Switch."
    assert "Use the Quick Switch tab or press <b>Use model</b> in the Providers tab." in get_started_ui.JS
    assert "Use the Overview or press" not in get_started_ui.JS
    assert "Set SkyrimNet up once" in quick_switch_ui.JS and "SkyrimNet setup" not in quick_switch_ui.JS
