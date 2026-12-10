"""The layers icon popover (layers_pop_ui.py): one shared definition, a title and one name per line, a fixed maximum height, and every page that has the icon uses it."""
import json
import os
import re
import subprocess
import tempfile

import pytest

import benchmarks_ui
import layers_pop_ui
import other_pcs_ui
from tests.test_overview import NODE, needs_node

ESC = "function esc(s) { return String(s == null ? '' : s).replace(/[&<>\"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',\"'\":'&#39;'}[c])); }\n"


def draw(n):
    src = ESC + layers_pop_ui.JS + "\nconsole.log(JSON.stringify(lpLayers('Running on MSI (' + %d + ')', Array.from({length: %d}, (_, i) => 'Name ' + i))));\n" % (n, n)
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(src)
        path = f.name
    try:
        out = subprocess.run([NODE, path], capture_output=True, timeout=30)
    finally:
        os.unlink(path)
    assert out.returncode == 0, out.stderr.decode("utf-8", "replace")
    return json.loads(out.stdout.decode("utf-8"))


@needs_node
@pytest.mark.parametrize("n", [1, 4, 12])
def test_a_title_and_one_list_item_per_name(n):
    h = draw(n)
    assert h.count("<li>") == n and h.count("<ul>") == 1 and h.count('<div class="pt">Running on MSI (%d)</div>' % n) == 1
    assert h.count('<i class="bm-pdot"></i>') == n and 'tabindex="0"' in h and 'role="tooltip"' in h and 'aria-label="Running on MSI (%d)"' % n in h
    assert "," not in re.sub(r"<[^>]+>|Running on MSI \(\d+\)", "", h), "never a comma-separated line"


@needs_node
def test_no_icon_when_nothing_runs():
    assert draw(0) == ""


def test_the_list_is_placed_on_the_screen_so_no_card_can_clip_it():
    rule = re.search(r"\.bm-svc-pop \{[^}]*\}", layers_pop_ui.CSS).group(0)
    assert "position:fixed" in rule
    for css in (benchmarks_ui.BENCHMARKS_CSS, other_pcs_ui.OTHER_PCS_CSS):
        assert ".bm-svc-pop" not in css, "only the shared piece says where the list opens"


@needs_node
def test_every_pill_places_its_list_and_it_stays_inside_the_window():
    h = draw(2)
    assert 'onmouseenter="lpPlace(this)"' in h and 'onfocus="lpPlace(this)"' in h
    src = ESC + "const window = { innerWidth: 800, innerHeight: 600 };\n" + layers_pop_ui.JS + """
const at = (top, h) => { const p = { offsetWidth: 200, offsetHeight: h, style: {} };
  lpPlace({ querySelector: () => p, getBoundingClientRect: () => ({ top: top, bottom: top + 20, left: 700 }) }); return [p.style.top, p.style.left]; };
console.log(JSON.stringify([at(100, 150), at(550, 150), at(300, 560)]));
"""
    out = subprocess.run([NODE, "-"], input=src.encode("utf-8"), capture_output=True, timeout=30)
    assert out.returncode == 0, out.stderr.decode("utf-8", "replace")
    below, above, neither = json.loads(out.stdout)
    assert below == ["126px", "592px"] and above[0] == "394px" and neither[0] == "32px"


def test_a_long_list_stops_at_about_eight_lines_and_scrolls():
    ul = re.search(r"\.bm-svc-pop ul \{[^}]*\}", layers_pop_ui.CSS).group(0)
    assert "max-height:12.5rem" in ul and "overflow-y:auto" in ul and "scrollbar-width:thin" in ul
    assert "overflow-wrap:anywhere" in layers_pop_ui.CSS, "a long name wraps, never cut"


def test_every_page_with_the_icon_uses_the_shared_popover_and_draws_none_of_its_own():
    for js in (benchmarks_ui.BENCHMARKS_JS, other_pcs_ui.OTHER_PCS_JS):
        assert "lpLayers(" in js and "bm-svc-pop" not in js and "bm-pdot" not in js and "<polygon" not in js
    assert ".bm-svc-pop {" not in benchmarks_ui.BENCHMARKS_CSS and ".bm-svc-pill {" not in benchmarks_ui.BENCHMARKS_CSS
    src = open("multiproxy.py", encoding="utf-8").read()
    assert src.count("{layers_pop_ui.JS}") == 1 and src.count("{layers_pop_ui.CSS}") == 1
    assert src.index("{layers_pop_ui.JS}") < src.index("{benchmarks_ui.BENCHMARKS_JS}")
