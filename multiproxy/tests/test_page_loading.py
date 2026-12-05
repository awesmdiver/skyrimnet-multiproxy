"""Why the Voice, Decision and Help pages could stay on "loading" on a slow PC, and what the log now says about it (2026-11-20).

Stand-ins only: a fetch that is slow or never answers, run in Node against the real page scripts (the same way tests/test_slow_pages.py does), a download that is slow, a
server route. Nothing here touches a real folder or a running MultiProxy.
"""
import asyncio
import json
import logging
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import help_ui  # noqa: E402
import local_models as lm  # noqa: E402
import models_ui  # noqa: E402
import page_trace  # noqa: E402
import slow_page_ui  # noqa: E402
import voice_ui  # noqa: E402
from tests.test_local_models import store, svc  # noqa: E402,F401  (fixtures)

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node isn't installed")


# ---------------------------------------------------------------------------------- the log lines the page asks for
def test_the_three_facts_become_three_plain_lines():
    assert page_trace.line({"event": "slow", "part": "Voice tab", "seconds": 5.24}) == "The Voice tab's data took 5.2 s to arrive"
    assert page_trace.line({"event": "left", "part": "Decisions tab", "seconds": 2.0}) == "Left the Decisions tab after 2.0 s while its data was still loading"
    assert page_trace.line({"event": "gaveup", "part": "Help tab", "seconds": 45}) == "Gave up waiting for the Help tab's data after 45 s and asked again"


@pytest.mark.parametrize("bad", [None, [], "x", {}, {"event": "slow"}, {"event": "slow", "part": "C:\\Users\\alice\\x", "seconds": 5}, {"event": "slow", "part": "Voice tab", "seconds": "abc"},
                                 {"event": "slow", "part": "Voice tab", "seconds": -1}, {"event": "typed", "part": "Voice tab", "seconds": 5}, {"event": "slow", "part": ["Voice tab"], "seconds": 5}])
def test_anything_else_is_dropped_and_nothing_private_can_get_through(bad):
    assert page_trace.line(bad) is None


def test_the_route_writes_one_line_and_ignores_the_rest(test_client, caplog):
    with caplog.at_level(logging.INFO):
        assert test_client.post("/config/page-trace", json={"event": "left", "part": "Voice tab", "seconds": 3.3}).json() == {"status": "ok"}
        assert test_client.post("/config/page-trace", json={"event": "left", "part": "sk-abcdefghijklmnop", "seconds": 3.3}).status_code == 200
        assert test_client.post("/config/page-trace", content=b"not json", headers={"Content-Type": "application/json"}).status_code == 200
    said = [r.getMessage() for r in caplog.records if "Voice tab" in r.getMessage() or "sk-" in r.getMessage()]
    assert said == ["Left the Voice tab after 3.3 s while its data was still loading"]


def test_the_decision_page_is_named_as_itself_not_as_the_providers_tab():
    names = dict((p, n) for p, n in slow_page_ui.PARTS)
    assert names["/config/decisions"] == "Decisions tab" and names["/config/voice"] == "Voice tab" and names["/help/"] == "Help tab"


# ---------------------------------------------------------------------------------- the page script: slow, left, gave up
HARNESS = r"""
let now = 0; const timers = []; let tid = 0;
global.Date.now = () => now;
global.setTimeout = (f, ms) => { const id = ++tid; timers.push({ id, f, at: now + (ms || 0) }); return id; };
global.clearTimeout = (id) => { const i = timers.findIndex(t => t.id === id); if (i >= 0) timers.splice(i, 1); };
let tick = null; global.setInterval = (f) => { tick = f; return 1; };
const advance = (ms) => { now += ms; for (const t of timers.filter(t => t.at <= now)) { timers.splice(timers.indexOf(t), 1); t.f(); } if (tick) tick(); };
const sent = [];
global.XMLHttpRequest = function () { this.open = (m, u) => { this.u = u; }; this.setRequestHeader = () => {}; this.send = (b) => sent.push([this.u, JSON.parse(b)]); };
const waiting = [];
global.window = { fetch(input, init) { return new Promise((res, rej) => { const w = { url: String(input), res, rej }; waiting.push(w); if (init && init.signal) init.signal.addEventListener('abort', () => rej(new Error('aborted'))); }); } };
const els = []; const mk = () => ({ children: [], style: {}, appendChild(c) { this.children.push(c); this.firstChild = this.children[0]; } });
global.document = { createElement: mk, body: Object.assign(mk(), { insertBefore(c) { this.children.unshift(c); this.firstChild = c; } }) };
global.location = { href: 'http://127.0.0.1:8000/', origin: 'http://127.0.0.1:8000', reload() {} };
const shown = []; window.showMainTab = (w) => { shown.push(w); };
eval(%(js)s);
const get = (u) => { const p = window.fetch(u); p.catch(() => {}); return p; };
const out = {};
(async () => {
%(steps)s
console.log(JSON.stringify(out));
})();
"""


def _run(steps):
    script = HARNESS % {"js": json.dumps(slow_page_ui.JS), "steps": steps}
    r = subprocess.run([NODE, "-e", script], capture_output=True, text=True, timeout=30, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


@needs_node
def test_a_tabs_data_that_took_three_seconds_is_reported_and_a_quick_one_is_not():
    out = _run("""
get('/config/voice/overview'); get('/config/decisions/status');
now = 2500; waiting[1].res({});
await Promise.resolve(); await Promise.resolve();
now = 3200; waiting[0].res({});
await Promise.resolve(); await Promise.resolve();
out.sent = sent;
""")
    assert out["sent"] == [["/config/page-trace", {"event": "slow", "part": "Voice tab", "seconds": 3.2}]]


@needs_node
def test_leaving_a_tab_while_its_data_is_still_loading_is_reported_once_and_only_for_that_tab():
    out = _run("""
window.showMainTab('voice');
get('/config/voice/overview');
get('/config/local-models');                       // the Local device page polls in the background: the person is not on it
now = 2400;
window.showMainTab('decisions');
window.showMainTab('help');
out.sent = sent; out.shown = shown;
""")
    assert out["sent"] == [["/config/page-trace", {"event": "left", "part": "Voice tab", "seconds": 2.4}]]
    assert out["shown"] == ["voice", "decisions", "help"], "the tab still changes exactly as before"


@needs_node
def test_leaving_in_under_a_second_says_nothing():
    out = _run("""
window.showMainTab('voice'); get('/config/voice/overview'); now = 600; window.showMainTab('help');
out.sent = sent;
""")
    assert out["sent"] == []


@needs_node
def test_a_refresh_that_never_answers_is_dropped_after_45_seconds_and_says_so():
    out = _run("""
let failed = null;
window.fetchWithin('/config/voice/overview').catch(e => { failed = e.message; });
advance(44000); await Promise.resolve(); out.before = failed;
advance(1500); await Promise.resolve(); await Promise.resolve(); out.after = failed;
out.sent = sent;
""")
    assert out["before"] is None and out["after"] == "aborted"
    assert out["sent"][0] == ["/config/page-trace", {"event": "gaveup", "part": "Voice tab", "seconds": 45}]


@needs_node
def test_an_answer_in_time_cancels_the_give_up():
    out = _run("""
const p = window.fetchWithin('/config/voice/overview'); waiting[0].res({ ok: true });
await p; advance(60000); out.sent = sent;
""")
    assert out["sent"] == []


# ---------------------------------------------------------------------------------- the three pages themselves
PAGE_HARNESS = r"""
let now = 0; const timers = []; let tid = 0;
global.setTimeout = (f, ms) => { const id = ++tid; timers.push({ id, f, at: now + (ms || 0) }); return id; };
global.clearTimeout = (id) => { const i = timers.findIndex(t => t.id === id); if (i >= 0) timers.splice(i, 1); };
global.setInterval = () => 1; global.clearInterval = () => {};
global.window = { addEventListener() {}, innerWidth: 1200 };
const advance = (ms) => { now += ms; for (const t of timers.filter(t => t.at <= now)) { timers.splice(timers.indexOf(t), 1); t.f(); } };
const els = {}; const el = (id) => els[id] || (els[id] = { id, style: {}, className: '', innerHTML: '', closest() { return null; }, tagName: 'DIV' });
global.document = { getElementById: el, hidden: false, activeElement: null, addEventListener() {}, body: {}, querySelector() { return null; } };
global.location = { hash: '', pathname: '/', search: '' }; global.history = { replaceState() {} };
const esc = s => String(s); const jsq = s => String(s); const $ = el;
const asked = []; const waiting = [];
global.fetchWithin = (url) => { asked.push(url); return new Promise((res, rej) => { waiting.push({ url, res, rej }); }); };
global.fetch = global.fetchWithin;
const reply = (w, body, ok = true) => w.res({ ok, status: ok ? 200 : 500, json: async () => body });
const settle = async () => { for (let i = 0; i < 8; i++) await Promise.resolve(); };
%(js)s
%(steps)s
"""


def _page(js, steps):
    script = PAGE_HARNESS % {"js": js, "steps": steps}
    f = Path(tempfile.mkdtemp(prefix="page-loading-")) / "run.js"          # (a file: the page's script is too long for a command line on Windows)
    f.write_text(script, encoding="utf-8")
    try:
        r = subprocess.run([NODE, str(f)], capture_output=True, text=True, timeout=30, encoding="utf-8")
    finally:
        shutil.rmtree(f.parent, ignore_errors=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


@needs_node
def test_the_voice_page_is_drawn_when_the_overview_arrives_even_if_the_clip_list_never_does():
    """The bug: the page waited for the clip list (another request, which asks the device Higgs runs on) before drawing anything, and asked for another one every 2 s."""
    out = _page(voice_ui.VOICE_JS, r"""
(async () => {
let rendered = 0; vcRender = function () { rendered++; };
vcLoad();
reply(waiting[0], { location: 'this', pcs: [], thisPc: {}, models: [] });
await settle();
const out = { renderedBeforeClips: rendered, asked: asked.slice() };
vcLoad(); await settle();                       // the next 2 s round
reply(waiting[1], { location: 'this', pcs: [], thisPc: {}, models: [] }); await settle();
vcLoad(); await settle();
out.clipRequests = asked.filter(u => u.indexOf('/clips') >= 0).length;
out.vcOvLoaded = !!vcOv;
console.log(JSON.stringify(out));
})();
""")
    assert out["vcOvLoaded"] and out["renderedBeforeClips"] >= 1, "drawn before the clip list answers"
    assert out["asked"][0] == "/config/voice/overview" and "/config/voice/clips" in out["asked"]
    assert out["clipRequests"] == 1, "a clip request that is still on its way is never joined by another"


@needs_node
def test_a_hung_voice_overview_does_not_block_the_next_round_for_ever_once_the_request_is_dropped():
    out = _page(voice_ui.VOICE_JS, r"""
(async () => {
vcRender = function () {};
vcLoad(); await settle();
const first = asked.length;
waiting[0].rej(new Error('aborted'));           // what fetchWithin does at 45 s
await settle();
vcLoad(); await settle();
console.log(JSON.stringify({ first, second: asked.length, err: vcErr }));
})();
""")
    assert out["first"] == 1 and out["second"] == 2 and out["err"] == "LOAD"


@needs_node
def test_the_decision_page_asks_again_after_a_dropped_request():
    import decision_ui
    out = _page(decision_ui.DECISION_JS, r"""
(async () => {
dcRender = function () {};
dcLoad(); await settle();
waiting[0].rej(new Error('aborted'));
await settle();
dcLoad(); await settle();
console.log(JSON.stringify({ asked: asked.filter(u => u.indexOf('/status') >= 0).length, all: asked.length, err: dcErr }));
})();
""")
    # The page asks for its state twice (the dropped request, then again). The third request is the figures call (/config/decisions/stats, added by #539: Answered, Share,
    # Certainty, Passed on), which every load makes after its state read and which never answers here: intended, so the test counts the state requests only.
    assert out["asked"] == 2 and out["all"] == 3 and out["err"] == "LOAD"


@needs_node
def test_help_that_did_not_come_is_asked_for_again_and_not_remembered_as_no_pages():
    """The bug: one failed read set the list to empty for good, and a read that never answered left "Loading help..." with every later click starting another read."""
    out = _page(__import__('steps_ui').JS + help_ui.HELP_JS, r"""
(async () => {
const tab = el('tabHelp'); tab.className = 'tab active';
let renders = 0; helpRender = function () { renders++; }; helpRefreshStatus = async function () {};
helpOpened(); await settle();
waiting[0].rej(new Error('aborted')); await settle();
const o = { afterFail: helpTopics, page: el('helpPage').innerHTML, renders };
advance(5000); await settle();                       // the retry while Help is on screen
o.askedAfterRetry = asked.length;
reply(waiting[1], { topics: [{ id: 'a', title: 'A' }] }); await settle();
o.topics = helpTopics && helpTopics.length; o.renders = renders;
o.joined = (helpOpened(), asked.length);
console.log(JSON.stringify(o));
})();
""")
    assert out["afterFail"] is None and "Couldn't load help</b>" in out["page"] and "mp-wl bad" in out["page"]
    assert out["askedAfterRetry"] == 2 and out["topics"] == 1 and out["renders"] >= 1
    assert out["joined"] == 2, "once the pages are in, opening Help again asks for nothing"


@needs_node
def test_two_quick_clicks_on_help_share_one_read():
    out = _page(help_ui.HELP_JS, r"""
(async () => {
helpRender = function () {}; helpRefreshStatus = async function () {};
helpOpened(); helpOpened(); await settle();
console.log(JSON.stringify({ asked: asked.length }));
})();
""")
    assert out["asked"] == 1


@needs_node
def test_the_models_page_never_has_two_refreshes_running():
    out = _page(models_ui.MODELS_JS if hasattr(models_ui, "MODELS_JS") else models_ui.JS, r"""
(async () => {
mdRender = function () {};
mdLoad(); mdLoad(); mdLoad(); await settle();
const o = { asked: asked.length };
reply(waiting[0], { x: 1 }); await settle();
mdLoad(); await settle();
o.afterAnswer = asked.length;
console.log(JSON.stringify(o));
})();
""")
    assert out["asked"] == 1 and out["afterAnswer"] == 2


def test_every_page_that_uses_the_time_limited_read_gets_it_from_the_one_frame(test_client):
    html = test_client.get("/").text
    assert "window.fetchWithin = function" in html
    for js in (voice_ui.VOICE_JS, help_ui.HELP_JS, models_ui.MODELS_JS if hasattr(models_ui, "MODELS_JS") else models_ui.JS):
        assert "fetchWithin(" in js


# ---------------------------------------------------------------------------------- downloads: the log, and leaving the page does nothing to them
pytestmark_async = pytest.mark.asyncio


def _lines(caplog):
    return [r.getMessage() for r in caplog.records if r.getMessage().startswith("Download ")]


async def _slow_download(svc, monkeypatch, tmp_path, seconds=0.6):
    monkeypatch.setattr(lm.shutil, "disk_usage", lambda p: type("U", (), {"free": 10**12})())
    monkeypatch.setattr(lm, "platform_supported", lambda: True)

    async def fake(session, url, dest, size, sha, on_bytes):
        Path(dest).parent.mkdir(parents=True, exist_ok=True)
        Path(dest).with_name(Path(dest).name + ".part").write_bytes(b"x" * 10)         # (a half-fetched file: what makes a paused download resumable)
        for _ in range(6):
            await asyncio.sleep(seconds / 6)
            on_bytes(size // 6)
    monkeypatch.setattr(lm, "download_file", fake)
    svc.set_folder(str(tmp_path / "m"))
    job = svc.download_engine(next(iter(lm.engine_files_table())))
    job.after = None                                  # (the unpacking step needs the real archive; this is only about the download)
    return job


@pytest.mark.asyncio
async def test_a_download_goes_on_by_itself_with_nobody_looking_and_the_page_finds_the_real_progress_afterwards(svc, tmp_path, monkeypatch, caplog):
    """Nothing the page does (polling, stopping its polling, leaving the tab) is part of a download: it is a task on the server. 'Leaving the tab' here is: never asking."""
    with caplog.at_level(logging.INFO):
        job = await _slow_download(svc, monkeypatch, tmp_path)
        assert job.state == "running"
        await asyncio.sleep(0.25)                                    # nobody asks for the state: the person is on another tab
        mid = job.to_json()
        assert mid["state"] == "running" and 0 < mid["done"] < mid["total"], "it went on without the page"
        snap = await svc.snapshot()                                  # the person comes back: what the tab asks for
        assert snap["engine"]["download"]["state"] == "running" and snap["engine"]["download"]["done"] >= mid["done"]
        await job.task
    assert job.state == "done"
    lines = _lines(caplog)
    assert lines[0].startswith("Download started: the engine software") and lines[-1] == "Download finished: the engine software"


@pytest.mark.asyncio
async def test_pause_resume_and_cancel_each_say_who_stopped_it(svc, tmp_path, monkeypatch, caplog):
    with caplog.at_level(logging.INFO):
        job = await _slow_download(svc, monkeypatch, tmp_path, seconds=3)
        await asyncio.sleep(0.2)
        await svc.pause("engine")
        job2 = svc.download_engine(next(iter(lm.engine_files_table())))
        await asyncio.sleep(0.2)
        await svc.cancel("engine")
        job3 = svc.download_engine(next(iter(lm.engine_files_table())))
        await asyncio.sleep(0.1)
        job3.task.cancel()                                           # MultiProxy closing: nobody pressed anything
        await asyncio.gather(job3.task, return_exceptions=True)
    lines = _lines(caplog)
    assert [x.split(":")[0] + ":" + x.split(":")[1].split(" (")[0] for x in lines if "(" not in x.split(":")[0]][:1] == ["Download started: the engine software"]
    joined = "\n".join(lines)
    assert "Download paused: the engine software (you pressed Pause)" in joined
    assert "Download resumed: the engine software" in joined
    assert "Download stopped: the engine software (you pressed Cancel)" in joined
    assert "Download stopped: the engine software (MultiProxy was closing or restarting)" in joined
    assert all("\\" not in x and "/" not in x.replace("(", "") or "GB" in x for x in lines), "no paths in the lines"


@pytest.mark.asyncio
async def test_a_failed_download_says_why_in_one_line(svc, tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(lm.shutil, "disk_usage", lambda p: type("U", (), {"free": 10**12})())
    monkeypatch.setattr(lm, "platform_supported", lambda: True)

    async def broken(session, url, dest, size, sha, on_bytes):
        raise lm.LocalModelError(502, "The download failed. Press Download to try again.")
    monkeypatch.setattr(lm, "download_file", broken)
    svc.set_folder(str(tmp_path / "m"))
    with caplog.at_level(logging.INFO):
        job = svc.download_engine(next(iter(lm.engine_files_table())))
        await asyncio.gather(job.task, return_exceptions=True)
    assert job.state == "error"
    assert "Download failed: the engine software: The download failed. Press Download to try again." in _lines(caplog)
