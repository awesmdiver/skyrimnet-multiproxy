"""The dashboard page reports its own errors and its browser to the log (2026-11-20). Stand-ins only: made-up reports, the in-memory client, the page scripts run in Node."""
import json
import logging
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import decision_ui  # noqa: E402
import help_ui  # noqa: E402
import local_guard  # noqa: E402
import models_ui  # noqa: E402
import page_errors_ui  # noqa: E402
import page_trace  # noqa: E402
import voice_ui  # noqa: E402

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node isn't installed")
OWN = "http://127.0.0.1:8000"
JSON = {"X-MultiProxy": "1", "Content-Type": "application/json"}
EDGE = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.6778.86"


def report(**kw):
    return {"kind": "error", "tab": "voice", "message": "x is not defined", "script": "http://127.0.0.1:8000/", "line": 120, **kw}


# ---------------------------------------------------------------------------------- what the server keeps
def test_the_line_wording():
    e = page_trace.PageErrors()
    assert e.lines(report()) == ["The dashboard page hit an error on the Voice tab: x is not defined (page:120)"]
    assert e.lines({"kind": "draw", "tab": "help", "message": "the help pages could not be read"}) == ["The Help tab could not draw: the help pages could not be read"]
    assert e.lines(report(tab="", message="boom", line=0, script="")) == ["The dashboard page hit an error on an unknown tab: boom"]
    assert e.lines(report(script="http://127.0.0.1:8000/static/app.js?x=1#y", line=7, message="other")) == ["The dashboard page hit an error on the Voice tab: other (app.js:7)"]


def test_a_long_message_is_cut_at_200():
    out = page_trace.PageErrors().lines(report(message="word " * 300))[0]
    said = out.split("tab: ", 1)[1].rsplit(" (", 1)[0]
    assert len(said) <= 200


def test_paths_addresses_and_long_tokens_never_reach_the_log():
    m = page_trace.clean_message("Failed at C:\\Users\\alice\\AppData\\x.js, /home/alice/x.py and \\\\nas\\share\\f, http://127.0.0.1:8000/a?key=sk-secret, token abcdefghijklmnopqrstuvwxyz0123456789")
    for private in ("jane", "AppData", "nas", "secret", "abcdefghijkl", "8000", "127.0.0.1"):
        assert private not in m, (private, m)
    assert "<path>" in m and "<address>" in m and "<long text>" in m


def test_only_our_script_names_are_kept():
    assert page_trace.script_name("http://127.0.0.1:8000/") == "page"
    assert page_trace.script_name("C:\\Users\\alice\\evil name.js") == "page"
    assert page_trace.script_name("http://127.0.0.1:8000/static/dash.js?token=abc") == "dash.js"


def test_each_different_error_is_written_once_and_20_at_most():
    e = page_trace.PageErrors()
    assert len(e.lines(report())) == 1 and e.lines(report()) == [], "the same error again says nothing"
    got = sum(len(e.lines(report(message=f"error {i}"))) for i in range(40))
    assert got + 1 == page_trace.ERRORS_MAX == 20
    assert e.lines(report(message="a new one after the limit")) == []


def test_the_browser_is_named_once_with_its_major_version_and_system():
    e = page_trace.PageErrors()
    assert e.lines({"kind": "hello", "ua": EDGE}) == ["The dashboard is open in Microsoft Edge 131 on Windows"]
    assert e.lines({"kind": "hello", "ua": EDGE}) == [], "once per start"
    assert e.lines(report(ua="Mozilla/5.0 (X11; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0")) == ["The dashboard page hit an error on the Voice tab: x is not defined (page:120)"]
    assert page_trace.browser_of("Mozilla/5.0 (X11; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0") == "Firefox 133 on Linux"
    assert page_trace.browser_of("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Safari/605.1.15") == "Safari 17 on Mac"
    assert page_trace.browser_of("garbage") == "an unknown browser on an unknown system"
    assert "Windows NT" not in page_trace.browser_of(EDGE) and "10.0" not in page_trace.browser_of(EDGE), "no other detail"


@pytest.mark.parametrize("bad", [None, [], "x", {}, {"kind": "other"}, {"kind": "error", "message": ["x"], "line": "abc"}])
def test_nonsense_never_breaks_it(bad):
    assert isinstance(page_trace.PageErrors().lines(bad), list)


# ---------------------------------------------------------------------------------- the route and its lock
@pytest.fixture()
def guarded(proxy_module):
    local_guard.ENABLED = True
    proxy_module._page_errors = page_trace.PageErrors()
    return TestClient(proxy_module.app, base_url=OWN)


def _said(caplog):
    return [r.getMessage() for r in caplog.records if r.getMessage().startswith(("The dashboard", "The Voice", "The Help"))]


def test_the_route_writes_the_lines(guarded, caplog):
    with caplog.at_level(logging.INFO):
        assert guarded.post("/config/page-error", json={**report(), "ua": EDGE}, headers={**JSON, "Origin": OWN}).json() == {"status": "ok"}
    assert _said(caplog) == ["The dashboard is open in Microsoft Edge 131 on Windows", "The dashboard page hit an error on the Voice tab: x is not defined (page:120)"]


@pytest.mark.parametrize("headers", [{"Origin": "https://evil.example"}, {"Origin": "http://127.0.0.1:8001"}, {"Host": "evil.example"}, {"Sec-Fetch-Site": "cross-site"}])
def test_a_wrong_origin_or_host_is_refused_and_writes_nothing(guarded, caplog, headers):
    with caplog.at_level(logging.INFO):
        r = guarded.post("/config/page-error", json=report(), headers={**JSON, **headers})
    assert r.status_code == 403 and _said(caplog) == []


def test_it_needs_the_custom_header_and_json(guarded, caplog):
    with caplog.at_level(logging.INFO):
        assert guarded.post("/config/page-error", json=report(), headers={"Origin": OWN}).status_code == 403
        assert guarded.post("/config/page-error", content="x", headers={"X-MultiProxy": "1", "Content-Type": "text/plain"}).status_code == 415
    assert _said(caplog) == []


def test_a_broken_body_is_answered_quietly(guarded):
    assert guarded.post("/config/page-error", content=b"{nope", headers=JSON).status_code == 200


# ---------------------------------------------------------------------------------- the page's own script
HARNESS = r"""
const sent = []; const timers = [];
global.XMLHttpRequest = function () { this.open = (m, u) => { this.u = u; }; this.setRequestHeader = (k, v) => { (this.h = this.h || {})[k] = v; }; this.send = (b) => { if (global.routeDown) throw new Error('down'); sent.push({ u: this.u, h: this.h, b: JSON.parse(b) }); }; };
const listeners = {}; const els = {};
const mkEl = (id, text, visible) => ({ id, textContent: text, offsetParent: visible ? {} : null, set innerHTML(v) { this._h = v; this.firstChild = { set textContent(t) { els[id]._t = t; } }; }, get innerHTML() { return this._h; } });
global.window = { addEventListener(n, f) { listeners[n] = f; } };
global.document = { hidden: false, querySelector(q) { return q === '.tab.active' ? { id: 'tabVoice' } : null; }, getElementById(id) { return els[id] || null; } };
Object.defineProperty(global, 'navigator', { value: { userAgent: %(ua)s }, configurable: true });
global.setInterval = (f) => { global.tick = f; return 1; };
let now = 1000; global.Date.now = () => now;
eval(%(js)s);
const out = {};
%(steps)s
console.log(JSON.stringify(out));
"""


def _run(steps):
    script = HARNESS % {"ua": json.dumps(EDGE), "js": json.dumps(page_errors_ui.JS), "steps": steps}
    f = Path(tempfile.mkdtemp(prefix="page-errors-")) / "run.js"
    f.write_text(script, encoding="utf-8")
    try:
        r = subprocess.run([NODE, str(f)], capture_output=True, text=True, timeout=30, encoding="utf-8")
    finally:
        shutil.rmtree(f.parent, ignore_errors=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


@needs_node
def test_the_page_says_which_browser_once_when_it_opens_and_sends_an_error():
    out = _run("""
listeners.error({ message: 'x is not defined', filename: 'http://127.0.0.1:8000/', lineno: 120 });
listeners.error({ message: 'x is not defined', filename: 'http://127.0.0.1:8000/', lineno: 120 });   // the same one: sent once
listeners.unhandledrejection({ reason: new Error('nope') });
listeners.error({ target: {} });                                                                         // a picture that did not load: no message, nothing to say
out.sent = sent;
""")
    kinds = [s["b"]["kind"] for s in out["sent"]]
    assert kinds == ["hello", "error", "error"]
    assert out["sent"][0]["b"]["ua"] == EDGE
    assert out["sent"][1]["b"] == {"kind": "error", "tab": "voice", "message": "x is not defined", "script": "http://127.0.0.1:8000/", "line": 120}
    assert all(s["u"] == "/config/page-error" and s["h"]["X-MultiProxy"] == "1" and s["h"]["Content-Type"] == "application/json" for s in out["sent"])


@needs_node
def test_the_page_stops_after_twenty_reports():
    out = _run("for (let i = 0; i < 60; i++) listeners.error({ message: 'e' + i, filename: 'a.js', lineno: i + 1 });\nout.n = sent.length;")
    assert out["n"] == 21, "the browser line and 20 errors"


@needs_node
def test_a_route_that_is_down_never_makes_the_page_throw():
    out = _run("""
global.routeDown = true;
let threw = false;
try { listeners.error({ message: 'x', filename: 'a.js', lineno: 1 }); window.reportDrawFailure('voice', new Error('y'), 'vcBody', 'z'); global.tick(); } catch (e) { threw = true; }
out.threw = threw;
""")
    assert out["threw"] is False


@needs_node
def test_a_tab_left_on_its_loading_text_says_so_after_twenty_seconds_and_gets_the_pages_own_line():
    out = _run("""
els.vcBody = mkEl('vcBody', 'Looking at your devices…', true);
els.helpPage = mkEl('helpPage', 'Loading help…', false);                  // not on screen: not counted
global.tick();                                                            // first look
now = 21000; global.tick();
now = 40000; global.tick();                                               // it is said once
window.reportDrawFailure('voice', new Error('overview 500'), 'vcBody', "Couldn't read Higgs voice's state. Check that MultiProxy is still running.");
out.draws = sent.filter(s => s.b.kind === 'draw').map(s => s.b);
out.line = els.vcBody._t;
""")
    assert out["draws"][0] == {"kind": "draw", "tab": "voice", "message": "still on its loading text after 20 s (page hidden: no)", "script": "", "line": 0}
    assert out["draws"][1]["message"] == "overview 500" and len(out["draws"]) == 2
    assert out["line"] == "Couldn't read Higgs voice's state. Check that MultiProxy is still running."


def test_the_script_has_its_own_tag_ahead_of_the_big_one(test_client):
    html = test_client.get("/").text
    mine = html.index("The page's own errors go to the log")
    assert mine < html.index("const PROVIDERS = ") and mine < html.index("<style>") + 10 ** 6
    assert html.rfind("<script>", 0, mine) > html.index("<head>")


# ---------------------------------------------------------------------------------- the three pages reach their own line when a request fails
PAGE = r"""
global.setTimeout = (f) => 1; global.clearTimeout = () => {}; global.setInterval = () => 1; global.clearInterval = () => {};
global.window = { addEventListener() {}, innerWidth: 1200 };
const els = {}; const el = (id) => els[id] || (els[id] = { id, style: {}, className: '', innerHTML: '', textContent: '', closest() { return null; }, tagName: 'DIV' });
global.document = { getElementById: el, hidden: %(hidden)s, activeElement: null, addEventListener() {}, body: {}, querySelector() { return null; } };
global.location = { hash: '', pathname: '/', search: '' }; global.history = { replaceState() {} };
const esc = s => String(s); const jsq = s => String(s); const $ = el;
const failures = []; global.reportDrawFailure = (tab, e, box, text) => { failures.push([tab, String(e && e.message || e)]); };
let mode = 'down'; const asked = [];
global.fetchWithin = async (u) => { asked.push(u); if (mode === 'down') throw new Error('Failed to fetch'); return { ok: true, json: async () => ({}) }; };
global.fetch = global.fetchWithin;
const settle = async () => { for (let i = 0; i < 10; i++) await Promise.resolve(); };
%(js)s
%(steps)s
"""


def _page(js, steps, hidden="false"):
    f = Path(tempfile.mkdtemp(prefix="page-errors-")) / "run.js"
    f.write_text(PAGE % {"js": js, "steps": steps, "hidden": hidden}, encoding="utf-8")
    try:
        r = subprocess.run([NODE, str(f)], capture_output=True, text=True, timeout=30, encoding="utf-8")
    finally:
        shutil.rmtree(f.parent, ignore_errors=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


@needs_node
def test_voice_and_decisions_show_their_cant_read_line_when_the_server_cannot_be_reached():
    out = _page(voice_ui.VOICE_JS + "\n" + decision_ui.DECISION_JS.replace("function dcDevices", "function dcDevicesUnused", 0), r"""
(async () => {
el('vcBody').innerHTML = 'Looking at your devices…'; el('dcBody').innerHTML = 'Looking at your devices…';
vcRender = vcRender;
await vcLoad(); await dcLoad(); await settle();
console.log(JSON.stringify({ vc: el('vcBody').innerHTML, dc: el('dcBody').innerHTML, failures }));
})();
""")
    assert "Can't reach voice status" not in out["vc"] and "Higgs" not in out["vc"]          # (2026-12-05: MultiProxy not running is the one line under the tabs, not the Voice tab's own: tests/test_every_tab_server_gone.py)
    assert "Couldn't read the local decision model's state. Check that MultiProxy is still running." in out["dc"]
    assert [f[0] for f in out["failures"]] == ["decisions"] and out["failures"][0][1] == "Failed to fetch"          # (the Voice tab no longer counts MultiProxy being closed as its own failure)


@needs_node
def test_a_page_opened_while_the_browser_calls_it_hidden_still_does_its_first_load():
    """The old rule 'a hidden page asks for nothing' also applied to the very first load: a page opened hidden stayed on its loading text until it was shown."""
    out = _page(voice_ui.VOICE_JS, r"""
(async () => { vcRender = function () {}; await vcLoad(); console.log(JSON.stringify({ asked })); })();
""", hidden="true")
    assert out["asked"] == ["/config/voice/overview"]


@needs_node
def test_a_hidden_page_that_already_has_its_data_still_asks_for_nothing_more():
    out = _page(voice_ui.VOICE_JS, r"""
(async () => { vcRender = function () {}; vcOv = { location: 'this', pcs: [], thisPc: {}, models: [] }; await vcLoad(); console.log(JSON.stringify({ asked })); })();
""", hidden="true")
    assert out["asked"] == []


@needs_node
def test_the_models_page_names_a_failed_read_and_help_names_a_failed_draw():
    out = _page(models_ui.MODELS_JS, r"""
(async () => { el('mdBody').innerHTML = 'Looking at your devices…'; await mdLoad(); console.log(JSON.stringify({ failures })); })();
""")
    assert out["failures"] == [["models", "Failed to fetch"]]
    out = _page(__import__('steps_ui').JS + help_ui.HELP_JS, r"""
(async () => {
el('helpPage').textContent = 'Loading help…'; el('helpPage').innerHTML = 'Loading help…';
helpLoad = async function () { throw new Error('draw broke'); };
await helpOpened(); await settle();
console.log(JSON.stringify({ page: el('helpPage').innerHTML, failures }));
})();
""")
    assert "Couldn't load help</b>" in out["page"] and "Help couldn't load." in out["page"] and "mp-wl bad" in out["page"] and out["failures"] == [["help", "draw broke"]]
