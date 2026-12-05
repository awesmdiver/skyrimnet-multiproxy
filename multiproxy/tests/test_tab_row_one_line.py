"""A tab name is always one line; when the tabs do not fit, the padding tightens and then the row scrolls sideways inside itself, the gear staying at the right (2026-11-28)."""
import settings_ui
from tests.test_dashboard_tabs import *          # noqa: F401,F403  (its fixtures: the real page through the app)


def test_no_tab_wraps_and_the_row_is_the_scrolling_part_with_the_gear_outside_it():
    css = settings_ui.CSS
    assert ".tab-row .tab { white-space:nowrap; flex:none }" in css
    row = css[css.index(".tab-row {"):css.index(".tab-row .tab {")]
    assert "overflow-x:auto" in row and "min-width:0" in row and "flex-wrap" not in row


def test_it_tightens_before_it_scrolls():
    css = settings_ui.CSS
    assert css.index("@container (max-width:1240px) { .tab-row { gap:2px }") < css.index("@container (max-width:1060px) { .tab-row { gap:0 }") and "container-type:inline-size" in css


def test_the_open_tab_is_kept_in_view_and_the_wheel_moves_the_row():
    js = settings_ui.JS
    assert "function tabsKeepActive()" in js and "function tabsWheel(e)" in js and "addEventListener('resize', tabsKeepActive)" in js
