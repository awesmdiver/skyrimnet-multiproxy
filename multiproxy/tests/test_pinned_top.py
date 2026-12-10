"""The title line, the tagline and the tab row stay at the top while any page scrolls (pinned_top_ui.py, 2026-12-07): the served page pins both, everything else that sticks to the window stops
below them, a jump lands below them, and the height is measured (run under node with a stand-in page)."""
import json
import re
import shutil
import subprocess

import pytest

import help_ui
import jump_ui
import pinned_top_ui
import settings_ui
from tests.test_dashboard_tabs import *          # noqa: F401,F403  (its fixtures: the real page through the app)
from tests.test_dashboard_tabs import _page

NODE = shutil.which("node")


def test_the_served_page_pins_the_title_line_the_tagline_and_the_tabs_which_are_the_bodys_own_children(test_client):
    html = _page(test_client)
    assert pinned_top_ui.CSS in html and "function mpPinMeasure()" in html
    body = html[html.index("\n<body>"):]
    before_tabs = body[:body.index('<div class="tabs">')]
    assert '<div class="page-head">' in before_tabs and before_tabs.count("<div") - before_tabs.count("</div>") == 0, "both are direct children of the body, so they can stick to the window"
    assert '<div class="subtitle">More ways to run, route, and watch every AI behind SkyrimNet.' + settings_ui.UPDATE_HTML + '</div>' in before_tabs
    assert html.index("  .tabs { display:flex;") < html.index(pinned_top_ui.CSS), "these rules come after the page's own, so the smaller top margin wins"


def test_the_pinned_lines_are_solid_and_between_the_page_and_its_pop_ups():
    css = pinned_top_ui.CSS
    assert "body > .page-head { position:sticky; top:0; z-index:46;" in css and "body > .tabs { position:sticky; top:var(--pin-top); z-index:45 }" in css
    assert "body > .subtitle { position:sticky; top:var(--sub-top); z-index:45;" in css and "body > .subtitle::before" in css
    assert "background:var(--bg) }" in css and "scroll-padding-top:var(--pin-h)" in css
    assert "body > .page-head *, body > .tabs * { scroll-margin-top:calc(0px - var(--pin-h)) }" in css, "focusing a header link must not scroll the page"
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b|rgb\(|hsl\(", css)


def test_everything_else_that_sticks_to_the_window_stops_below_it():
    assert ".jump-row { position:sticky; top:var(--pin-h, 0px);" in jump_ui.JUMP_CSS
    assert ".st-nav { position:sticky; top:calc(var(--pin-h, 0px) + 12px);" in settings_ui.CSS and ".st-nav { top:var(--pin-h, 0px);" in settings_ui.CSS
    assert "position:sticky; top:calc(var(--pin-h, 0px) + 16px); max-height:calc(100vh - var(--pin-h, 0px) - 40px)" in help_ui.HELP_CSS
    assert ".hp-glbar { position:sticky; top:var(--pin-h, 0px);" in help_ui.HELP_CSS


def test_a_script_that_works_out_its_own_scroll_takes_the_pinned_height_off():
    assert "- (typeof mpPinH === 'function' ? mpPinH() : 0);" in jump_ui.JUMP_JS
    assert "120 + (typeof mpPinH === 'function' ? mpPinH() : 0)" in settings_ui.JS


@pytest.mark.skipif(not NODE, reason="node is not installed")
def test_the_height_is_measured_and_a_short_window_lets_the_tagline_then_the_title_go(tmp_path):
    f = tmp_path / "p.js"
    f.write_text(r"""
const vars = {}, cls = new Set(); let headH = 47.5, tagH = 34, tabsH = 40;
const box = h => ({ getBoundingClientRect: () => ({ height: h() }) });
global.document = { querySelector: s => box(() => s.includes('page-head') ? headH : s.includes('subtitle') ? tagH : tabsH), querySelectorAll: () => [],
  documentElement: { classList: { toggle(c, on) { on ? cls.add(c) : cls.delete(c); } }, style: { setProperty: (k, v) => { vars[k] = v; }, getPropertyValue: k => vars[k] || '' } } };
global.window = { innerHeight: 720, addEventListener() {} };
""" + pinned_top_ui.JS + r"""
const read = () => ({ sub: vars['--sub-top'], top: vars['--pin-top'], h: vars['--pin-h'], noTag: cls.has('mp-pin-no-tag'), tabsOnly: cls.has('mp-pin-tabs'), px: mpPinH() });
const out = [read()];
window.innerHeight = 600; mpPinMeasure(); out.push(read());   // a short window
headH = 160; window.innerHeight = 520; mpPinMeasure(); out.push(read());
window.innerHeight = 800; mpPinMeasure(); out.push(read());   // tall, the title line wrapped: all three are 234 of 800, under 40%
tagH = 140; mpPinMeasure(); out.push(read());                 // all three are over 40%, title and tabs are not
window.innerHeight = 300; mpPinMeasure(); out.push(read());   // title and tabs are over 40% too
console.log(JSON.stringify(out));
""", encoding="utf-8")
    r = subprocess.run([NODE, str(f)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    first, short, narrow_short, wrapped, tall_tag, tiny = json.loads(r.stdout.strip().splitlines()[-1])
    assert first == {"sub": "47.5px", "top": "81.5px", "h": "121.5px", "noTag": False, "tabsOnly": False, "px": 121.5}
    assert short == {"sub": "47.5px", "top": "47.5px", "h": "87.5px", "noTag": True, "tabsOnly": False, "px": 87.5}
    assert narrow_short["h"] == "200px" and narrow_short["noTag"] and not narrow_short["tabsOnly"]
    assert wrapped["h"] == "234px" and not wrapped["noTag"]
    assert tall_tag["h"] == "200px" and tall_tag["noTag"] and not tall_tag["tabsOnly"]
    assert tiny == {"sub": "160px", "top": "0px", "h": "40px", "noTag": True, "tabsOnly": True, "px": 40}
