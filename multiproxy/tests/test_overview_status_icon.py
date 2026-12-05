"""Overview: the Models and services table has a quiet Status icon (a pulse line) as the last control of every row, not an underlined "Open" link (2026-11-22)."""
import re

import overview_ui
from tests.test_overview import draw, needs_node
from tests.test_overview_status_popover import data, model


def rows(h):
    body = h[h.index("Models and services"):]
    return re.findall(r"<tr>.*?</tr>", body, re.S)


def with_buttons():
    d = data(lines=[])
    d["v2"]["models"] = [model("local:a", "Gemma", action={"kind": "stop", "label": "Shut down", "restart": {"label": "Restart"}}, test={"model": "x"}), model("provider:Claude", "Claude (Anthropic)")]
    return d


@needs_node
def test_no_open_link_is_left_in_the_table_and_every_row_has_the_status_button_that_goes_where_open_went():
    h = draw(with_buttons())
    body = h[h.index("Models and services"):]
    assert "Open</a>" not in body
    rs = [r for r in rows(h) if "ov-statbtn" in r]
    assert len(rs) == 2
    for r in rs:
        assert r.count('aria-label="Status" title="Status"') == 1 and 'onclick="ovGo(' in r.split("ov-statbtn")[1] and "<polyline" in r and 'stroke="currentColor"' in r


@needs_node
def test_it_is_the_last_control_with_a_gap_after_the_action_buttons_that_are_unchanged():
    rs = [r for r in rows(draw(with_buttons())) if "ov-statbtn" in r]
    first, second = rs
    act = first[first.index('<td class="ov-act">'):]
    assert act.index(">Test</button>") < act.index(">Restart</button>") < act.index(">Shut down</button>") < act.index('class="ov-actsep"') < act.index('class="ov-statbtn"')
    assert act.rindex("<button") == act.index('<button type="button" class="ov-statbtn"'), "the icon is the last button on the row"
    plain = second[second.index('<td class="ov-act">'):]
    assert "ov-actsep" not in plain and plain.count("<button") == 1, "no buttons before it, so no gap and no empty space"


def test_the_icon_is_quiet_until_hovered_and_uses_only_theme_colours():
    css = overview_ui.CSS
    assert ".ov-statbtn:hover" in css and ".ov-statbtn:focus-visible" in css and "text-decoration" not in css.split(".ov-statbtn")[1][:200]
    assert "color-mix(in srgb, var(--text) 52%, var(--bg))" in css and ".ov-actsep" in css
    assert not re.search(r"ov-statbtn[^}]*#[0-9a-fA-F]{3,8}\b", css)
