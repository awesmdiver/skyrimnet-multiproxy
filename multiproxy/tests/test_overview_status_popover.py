"""Overview: a row's problems live in its Status cell (a pressable control that opens a pop-over), not as amber lines above the tiles."""
import json
import os
import re
import subprocess
import tempfile

import layers_pop_ui
import overview_ui
from tests.test_overview import ESC, HARNESS, NODE, draw, needs_node


def model(key, name, level="ok", word="Ready", problem=False, **kw):
    return {"key": key, "name": name, "purpose": "", "location": "Cloud", "kind": "Text", "level": level, "word": word, "requests": 3, "backupUsed": 0, "lastReply": "1 min ago",
            "tier": "active", "problem": problem, "state": "running", "failed": 0, "listed": True, "tasks": [], **kw}


def data(lines=None, extra_models=None):
    models = [model("provider:Nano", "Nano-GPT", "bad", "Failed", True), model("provider:Gemini", "Gemini (API key)", "warn", "Failing", True), model("provider:Claude", "Claude (Anthropic)")] + (extra_models or [])
    lines = lines if lines is not None else [
        {"level": "bad", "text": "Nano-GPT failed 1 time with no backup to catch it.", "key": "provider:Nano", "name": "Nano-GPT", "count": 1, "noBackup": True, "link": {"label": "Add a backup", "tab": {"to": "routing"}}},
        {"level": "warn", "text": "Gemini (API key) failed 66 times in the last hour, but a backup stepped in.", "key": "provider:Gemini", "name": "Gemini (API key)", "count": 66, "link": {"label": "See requests", "tab": {"to": "speeds"}}}]
    return {"v2": {"models": models, "tasks": [], "figures": [{"id": "total", "label": "Total requests", "value": "5", "level": "ok"}], "lines": lines, "legend": ""}, "machines": [], "attention": [], "cardLines": []}


@needs_node
def test_no_warning_line_is_left_above_the_tiles_and_the_text_moves_into_the_pop_overs():
    h = draw(data())
    assert "ov-warnline" not in h, "the per-row amber lines above the tiles are gone"
    top = h[:h.index("Models and services")]
    assert "failed 66 times" not in top and "no backup to catch it" not in top and "Add a backup" not in top
    assert "Gemini (API key) failed 66 times in the last hour, but a backup stepped in." in h and "Nano-GPT failed 1 time with no backup to catch it." in h


@needs_node
def test_a_problem_rows_status_is_a_pressable_control_with_the_issue_the_count_and_the_action_and_a_plain_row_is_plain():
    h = draw(data())
    assert len(re.findall(r'<button type="button" class="ov-stbtn"', h)) == 2
    assert 'aria-expanded="false" aria-controls="ovPop0"' in h and 'role="dialog" aria-label="Nano-GPT: Failed, what is wrong"' in h and '<b title="Nano-GPT · Failed">Nano-GPT · Failed</b><span class="ov-cnt" title="Nano-GPT failed 1 time with no backup to catch it.">1</span><span class="ov-nobak">- no backup</span>' in h
    assert '<span class="ov-cnt" title="66 failures">66</span>' in h
    assert ">Add a backup</button>" in h and ">See requests</button>" in h and 'class="mp-x" title="Close"' in h
    nano = h[h.index('id="ovPop0"'):h.index('id="ovSB1"')]
    assert "🛑" not in nano and "ov-iss" not in nano and 'class="ov-popact ov-popend"' in nano, "said once, in the heading; Add a backup on the right"
    claude = h[h.index("<b>Claude</b>"):]
    row = claude[:claude.index("</tr>")]
    assert 'class="ov-st" title="Ready"' in row and "ov-stbtn" not in row and "ov-pop" not in row


@needs_node
def test_a_status_that_only_repeats_itself_has_no_panel_and_is_a_link_only_where_it_goes_somewhere():
    fixable = model("provider:Grok", "Grok (SuperGrok)", "warn", "Installed, but not signed in", True, tab={"to": "setup", "provider": "grok"})
    nowhere = model("provider:Odd", "Odd", "warn", "Needs a look", True)
    h = draw(data(lines=[], extra_models=[fixable, nowhere]))
    row = lambda name: (lambda t: t[:t.index("</tr>")])(h[h.index("<b>" + name + "</b>"):])
    g = row("Grok")
    assert "goProviderKey(\'grok\')" in g and 'title="Open Grok (SuperGrok) in the Providers tab"' in g and "ov-pop" not in g and "Close" not in g and "aria-haspopup" not in g
    assert g.count("Installed, but not signed in") == 1, "said once"
    o = row("Odd")
    assert "ov-stbtn" not in o and "ov-pop" not in o and ">Needs a look</td>" in o.replace("</span>", "</span>"), "nowhere to go and nothing to add: plain text"
    still = draw(data())
    assert len(re.findall(r'<button type="button" class="ov-stbtn" id="ovSB', still)) == 2 and "ov-pop" in still, "rows with real issues keep their panel"


@needs_node
def test_close_and_escape_leave_it_closed_even_though_focus_goes_back_to_the_status():
    r = run("""
      els.ovSB0 = mk('ovSB0'); els.ovSB0.focus = () => { global.focused = 'ovSB0'; ovPopFocus(0); };          // the real button's onfocus
      ovPopClick(0); ovPopClose(true); out.close = els.ovPop0.hidden;
      ovPopClick(0); fire('keydown', { key: 'Escape' }); out.esc = els.ovPop0.hidden;
      ovPopFocus(0); out.tab = els.ovPop0.hidden;          // a keyboard Tab onto the status still opens it
    """)
    assert r["close"] is True and r["esc"] is True and r["tab"] is False


def test_a_fixable_status_opens_that_providers_page_through_the_shared_helper():
    import help_ui
    src = "".join(open(help_ui.__file__, encoding="utf-8").read().splitlines(True)).replace(chr(13), "")
    assert "function goProviderKey(id) {" + chr(10) + "  helpGoSetup(id);" in src
    assert "goProviderKey" in overview_ui.JS


FAKE = """
const els = {}, handlers = {}, jumps = [];
function mk(id) { return els[id] = els[id] || { id, hidden: true, attrs: {}, style: {}, offsetWidth: 380, offsetHeight: 100, setAttribute(k, v) { this.attrs[k] = v; }, focus() { global.focused = id; }, getBoundingClientRect: () => ({ top: 100, bottom: 120, left: 50 }) }; }
global.document.getElementById = id => /^ovSB|^ovPop/.test(id) ? mk(id) : null;
global.document.addEventListener = (t, f) => { (handlers[t] = handlers[t] || []).push(f); };
const fire = (t, e) => (handlers[t] || []).forEach(f => f(e));
global.window.innerWidth = 1000; global.window.innerHeight = 800; global.window.addEventListener = () => {};
global.showMainTab = t => jumps.push(t);
"""


def run(script: str) -> dict:
    src = (HARNESS + FAKE + ESC + "\n" + layers_pop_ui.JS + "\n" + overview_ui.JS + "\n(async () => { const d = " + json.dumps(data()) + "; const h = ovHtml(d); const out = {};\n" + script +
           "\nconsole.log(JSON.stringify(out)); })();\n")
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(src)
        path = f.name
    try:
        res = subprocess.run([NODE, path], capture_output=True, timeout=30)
    finally:
        os.unlink(path)
    assert res.returncode == 0, res.stderr.decode("utf-8", "replace")
    return json.loads(res.stdout.decode("utf-8"))


@needs_node
def test_click_pins_it_open_and_escape_an_outside_click_and_close_shut_it_and_the_action_works():
    r = run("""
      ovPopHover(0); out.hover = [els.ovPop0.hidden, els.ovSB0.attrs['aria-expanded']];
      ovPopClick(0); out.pinned = [els.ovPop0.hidden, ovPopOpen.pinned];
      ovPopLeave(0); await new Promise(r => setTimeout(r, 250)); out.afterLeave = els.ovPop0.hidden;
      fire('keydown', { key: 'Escape' }); out.esc = [els.ovPop0.hidden, els.ovSB0.attrs['aria-expanded'], global.focused];
      ovPopClick(1); fire('click', { target: { closest: () => null } }); out.outside = els.ovPop1.hidden;
      ovPopClick(0); fire('click', { target: { closest: () => ({}) } }); out.inside = els.ovPop0.hidden;
      ovPopClose(true); out.close = els.ovPop0.hidden;
      const m = h.match(/onclick="ovPopClose\\(\\); ovGo\\((\\d+)\\)">Add a backup/); ovPopClick(0); ovPopClose(); ovGo(+m[1]); out.act = [jumps, els.ovPop0.hidden];
      ovPopHover(0); ovPopHover(1); out.one = [els.ovPop0.hidden, els.ovPop1.hidden];
    """)
    assert r["hover"] == [False, "true"], "hover or focus opens it"
    assert r["pinned"] == [False, True] and r["afterLeave"] is False, "a click pins it: leaving the row does not close it"
    assert r["esc"] == [True, "false", "ovSB0"], "Escape closes it and gives focus back to the control"
    assert r["outside"] is True and r["inside"] is False and r["close"] is True
    assert r["act"] == [["routing"], True], "the action works and shuts the pop-over"
    assert r["one"] == [True, False], "only one is open at a time"


@needs_node
def test_it_opens_upward_near_the_bottom_and_stays_inside_the_window():
    r = run("""
      els.ovSB0 = mk('ovSB0'); els.ovSB0.getBoundingClientRect = () => ({ top: 760, bottom: 780, left: 900 });
      ovPopShow(0, true); out.pos = [els.ovPop0.style.top, els.ovPop0.style.left];
    """)
    assert r["pos"] == ["654px", "612px"], "100 px tall, above the control (760 - 100 - 6) and pulled back from the right edge (1000 - 380 - 8)"
