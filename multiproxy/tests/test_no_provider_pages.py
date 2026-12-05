"""MultiProxy with no AI provider set up: every page loads (2026-11-20).

What a player found (4.3.1-test1, fresh install, no provider): Overview, Models, Voice, Decisions and Help stayed on "Looking at your devices..." / "Loading help..." for ever;
adding one provider key made them all load. The cause was not a provider at all. With nothing ready (and a settings file that already holds some setting), the page lands on the
Providers tab by itself, and that call ran in the middle of the page script, before the ModPacer link's `let mpTab` line had run. `showMainTab` threw on it, for that call and for
every tab click after it, before it ever reached the tab's own loader. A provider key made the page skip that first-run landing, which is why it "fixed" things.

Stand-ins only: the page's own scripts run in Node against a stand-in page (every name it asks for is a quiet stub); no real folder, no running MultiProxy.
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import multiproxy_tray  # noqa: E402

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node isn't installed")

RUNNER = r"""
const vm = require('vm'), fs = require('fs');
const parts = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));          // the page's own pieces, in the order the page has them
const timers = [], opened = [], errors = [];
const el = () => ({ style: {}, className: '', classList: { add() {}, remove() {}, toggle() {} }, textContent: '', innerHTML: '', hidden: false, addEventListener() {} });
const g = { console, setTimeout: (f) => { timers.push(f); return 1; }, document: { getElementById: el, querySelector: () => null, addEventListener() {} }, location: { hash: '' },
  $: el, HELP_FIRST_RUN: true, helpFromHash: () => false, stLoad() {}, ovClosed() {}, opOpened() {}, rtOpened() {}, dqOpened() {}, ckOpened() {}, rtClosed() {}, mdClosed() {}, bmClosed() {},
  dcClosed() {}, vcClosed() {}, speedsTimerSync() {}, lmOpened() {}, memStart() {}, lmRefresh() {}, applyUnitToggle() {}, applyHealthShowSelect() {}, detectSkyrimPath() {}, speedsTabLoaded: true };
g.qsTabOpened = () => {}; g.qsTabClosed = () => {};          // (the Quick Switch tab's own hooks, quick_switch_tab_ui.py: not part of this test)
for (const n of ['ovOpened', 'vcOpened', 'mdOpened', 'dcOpened', 'helpOpened']) g[n] = () => { opened.push(n); };
g.mdOpened = () => { opened.push('mdOpened'); };
vm.createContext(g);
for (const p of parts) { try { vm.runInContext(p, g); } catch (e) { errors.push(e.message); } }          // (each piece the way the browser runs a script: one that throws stops, the rest carry on)
while (timers.length) { try { timers.shift()(); } catch (e) { errors.push('timer: ' + e.message); } }
const tabErrors = [];
for (const tab of ['overview', 'setup', 'voice', 'decisions', 'models', 'help', 'local']) { try { vm.runInContext("showMainTab('" + tab + "')", g); } catch (e) { tabErrors.push(tab + ': ' + e.message); } }
console.log(JSON.stringify({ loadErrors: errors, tabErrors, opened }));
"""


def _between(text: str, start: str, end: str) -> str:
    a = text.index(start)
    return text[a:text.index(end, a)]


def _pieces(html: str) -> list:
    """The three pieces of the page script that matter here, cut out of the real page in the order the page has them. A missing marker fails loudly."""
    first_run = html.index("HELP_FIRST_RUN && !location.hash")
    line_start = html.rfind("\n", 0, first_run) + 1
    mp = re.search(r"(?:var|let) mpTab = 'overview';", html).start()
    show = _between(html, "function showMainTab(which) {", "\n}\n") + "\n}\n"
    help_line = html[line_start:html.index("\n", first_run)]
    modpacer = _between(html, html[mp:mp + len("var mpTab = 'overview';")], "function mpSetOn")
    modpacer += "function mpSetOn(on) { mpOn = !!on; mpSync(); }\n"
    assert line_start < mp, "the page used to run the first-run landing BEFORE the ModPacer link's script: that is the order this test is about"
    return ["let mpOn = true;\n" + show.replace("function showMainTab", "function showMainTab", 1), help_line, modpacer]


def _run(html: str) -> dict:
    d = Path(tempfile.mkdtemp(prefix="no-provider-"))
    pieces = _pieces(html)
    # the same order the page has: showMainTab, then the first-run line, then the ModPacer script (the real page has all three in ONE script, so one piece = one script here too)
    (d / "scripts.json").write_text(json.dumps(["\n".join(pieces)]), encoding="utf-8")
    (d / "run.js").write_text(RUNNER, encoding="utf-8")
    try:
        r = subprocess.run([NODE, str(d / "run.js"), str(d / "scripts.json")], capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, r.stderr[-800:]
        return json.loads(r.stdout.strip().splitlines()[-1])
    finally:
        shutil.rmtree(d, ignore_errors=True)


async def _no_ai_ready(proxy_module, monkeypatch):
    async def none_ready():
        return [{"id": "claude", "name": "Claude", "state": "off", "status": "x", "models": [], "any": None, "help": ""}]
    monkeypatch.setattr(proxy_module, "_dashboard_providers", none_ready)


@needs_node
@pytest.mark.asyncio
async def test_with_nothing_ready_the_first_look_lands_on_providers_and_every_tab_still_opens(proxy_module, test_client, monkeypatch):
    await _no_ai_ready(proxy_module, monkeypatch)
    proxy_module._save_config({"page_width": "wide"})            # (some setting, so it is not the Get started first install; no Help seen; no provider ready)
    html = test_client.get("/").text
    assert "const HELP_FIRST_RUN = true;" in html
    out = _run(html)
    assert out["tabErrors"] == [], out
    assert [e for e in out["loadErrors"] if "mpTab" in e or "before initialization" in e] == [], out
    assert {"ovOpened", "vcOpened", "mdOpened", "dcOpened", "helpOpened"} <= set(out["opened"]), out


@needs_node
@pytest.mark.asyncio
async def test_a_first_install_with_no_settings_file_opens_every_tab_too(proxy_module, test_client, monkeypatch):
    await _no_ai_ready(proxy_module, monkeypatch)
    proxy_module._save_config({})
    out = _run(test_client.get("/").text)
    assert out["tabErrors"] == [] and {"vcOpened", "dcOpened", "helpOpened", "mdOpened"} <= set(out["opened"]), out


@needs_node
@pytest.mark.asyncio
async def test_a_tab_opens_even_when_the_modpacer_link_is_broken(proxy_module, test_client, monkeypatch):
    await _no_ai_ready(proxy_module, monkeypatch)
    html = test_client.get("/").text.replace("function mpTabChanged(which) { mpTab = which; mpSync(); }", "function mpTabChanged(which) { throw new Error('ModPacer link broke'); }")
    assert "ModPacer link broke" in html
    out = _run(html)
    assert out["tabErrors"] == [] and {"vcOpened", "helpOpened"} <= set(out["opened"]), out


def test_the_first_run_landing_waits_until_the_whole_page_script_has_run():
    import help_ui
    assert "setTimeout(() => { if (!helpFromHash() && typeof HELP_FIRST_RUN !== 'undefined' && HELP_FIRST_RUN && !location.hash) { try { showMainTab('setup'); } catch (e) {} } }, 0);" in help_ui.HELP_JS
    assert "\nif (!helpFromHash() && typeof HELP_FIRST_RUN !== 'undefined' && HELP_FIRST_RUN && !location.hash) showMainTab('setup');" not in help_ui.HELP_JS


def test_the_modpacer_tab_name_cannot_be_caught_before_it_exists():
    import modpacer_link_ui
    assert "var mpTab = 'overview';" in modpacer_link_ui.JS and "let mpTab" not in modpacer_link_ui.JS


# ---------------------------------------------------------------------------------- the tray icon's hover text
def test_the_yellow_icon_says_in_words_that_no_ai_is_set_up():
    t = multiproxy_tray.hover_text("running", ready=0, total=14)
    assert t == "No AI set up · MultiProxy is running; voice and decisions still work." and len(t) <= 127


def test_the_hover_keeps_its_old_words_once_an_ai_is_ready_or_nothing_is_known_yet():
    assert multiproxy_tray.hover_text("running", ready=3, total=14) == "MultiProxy is running · 3 of 14 models ready"
    assert multiproxy_tray.hover_text("running", ready=0, total=0) == "MultiProxy is running · 0 of 0 models ready"
