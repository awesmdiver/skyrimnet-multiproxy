"""A dashboard page that is still loading after ten seconds says what it is waiting for (2026-11-20).

Stand-ins only: a route that sleeps, a server that is stuck, a models folder that does not answer, a device that does not answer, the page's script run in Node with a fetch
that never finishes. The real limit is 10 s; the tests scale it down (the limit is a parameter) and one test pins the real number.
"""
import asyncio
import json
import logging
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import local_models as lm  # noqa: E402
import other_pcs  # noqa: E402
import read_limit  # noqa: E402
import slow_page_ui  # noqa: E402
import slow_requests  # noqa: E402

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node isn't installed")


# ---------------------------------------------------------------------------------- the server's log lines
def test_the_real_limit_is_ten_seconds():
    assert slow_requests.LIMIT_S == 10.0
    assert slow_page_ui.SLOW_MS == 10000


def test_only_the_pages_own_reads_count():
    c = slow_requests.counts
    assert c("GET", "/config/local-models") and c("GET", "/stats/speeds") and c("GET", "/")
    assert not c("POST", "/config/local-models/folder")
    assert not c("GET", "/live/stream")                           # a feed that stays open on purpose
    assert not c("POST", "/v1/chat/completions") and not c("GET", "/v1/models")


def test_a_request_past_the_limit_is_logged_once_while_running_and_once_when_done():
    now = [100.0]
    lines = []
    w = slow_requests.SlowRequestWatch(lines.append, limit_s=10.0, clock=lambda: now[0])
    rid = w.begin("/config/local-models")
    now[0] += 9.0
    w.check()
    assert lines == []
    now[0] += 2.0
    w.check(); w.check()
    assert lines == ["Dashboard request /config/local-models is still running after 10 s"]
    now[0] += 3.2
    w.end(rid)
    assert lines[-1] == "Dashboard request /config/local-models took 14.2 s"
    assert len(lines) == 2


def test_a_quick_request_writes_nothing():
    now = [0.0]
    lines = []
    w = slow_requests.SlowRequestWatch(lines.append, clock=lambda: now[0])
    rid = w.begin("/config/settings")
    now[0] += 0.4
    w.check(); w.end(rid)
    assert lines == []


def _app(sleep_s, blocking=False):
    from starlette.applications import Starlette
    from starlette.responses import JSONResponse
    from starlette.routing import Route

    async def slow(request):
        if blocking:
            time.sleep(sleep_s)                                    # holds the whole loop, like a drive that does not answer
        else:
            await asyncio.sleep(sleep_s)
        return JSONResponse({"ok": True})
    return Starlette(routes=[Route("/config/slow-thing", slow), Route("/v1/chat/completions", slow)])


@pytest.mark.asyncio
async def test_a_route_that_sleeps_gets_both_lines_with_the_route_only():
    import httpx
    lines = []
    watch = slow_requests.SlowRequestWatch(lines.append, limit_s=0.3, tick_s=0.05)
    app = slow_requests.SlowRequestLog(_app(0.8), watch)
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
            r = await c.get("/config/slow-thing?secret=abc123")
            assert r.status_code == 200
            await c.post("/v1/chat/completions")                     # the proxy's own traffic is left alone
    finally:
        watch.stop()
    assert any(l.startswith("Dashboard request /config/slow-thing is still running after") for l in lines), lines
    assert any(l.startswith("Dashboard request /config/slow-thing took ") for l in lines), lines
    assert not any("abc123" in l or "?" in l for l in lines)
    assert not any("chat/completions" in l for l in lines)


@pytest.mark.asyncio
async def test_a_stuck_server_says_where_it_was_stuck():
    import httpx
    lines = []
    watch = slow_requests.SlowRequestWatch(lines.append, limit_s=0.3, tick_s=0.05)
    app = slow_requests.SlowRequestLog(_app(1.0, blocking=True), watch)
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
            await c.get("/config/slow-thing")
    finally:
        watch.stop()
    stuck = [l for l in lines if l.startswith("The dashboard has not answered for")]
    assert stuck and "slow" in stuck[0], lines


# ---------------------------------------------------------------------------------- the time limit
@pytest.mark.asyncio
async def test_a_fast_look_answers_and_a_stuck_one_gives_up_without_piling_up_workers():
    started = []

    def quick():
        return 7

    def stuck():
        started.append(1)
        time.sleep(0.6)
        return 9
    assert await read_limit.within("t-quick", quick, 1.0) == (True, 7)
    t0 = time.monotonic()
    assert await read_limit.within("t-stuck", stuck, 0.1) == (False, None)
    assert time.monotonic() - t0 < 0.5
    assert await read_limit.within("t-stuck", stuck, 0.1) == (False, None)       # the first is still stuck: no second worker
    assert started == [1]
    await asyncio.sleep(0.7)
    assert await read_limit.within("t-stuck", stuck, 2.0) == (True, 9)           # once it has ended, looking works again
    assert started == [1, 1]


# ---------------------------------------------------------------------------------- the models folder
def _service(tmp_path):
    store = {}
    s = lm.LocalModels(lambda: json.loads(json.dumps(store)), lambda d: (store.clear(), store.update(d)), logging.getLogger("t-slow"), str(tmp_path / "pids.json"),
                       gpu_detector=lambda: lm.GpuInfo("Test GPU", 16384, "nvidia", cuda=(13, 4)))
    return s


@pytest.mark.asyncio
async def test_a_missing_models_folder_still_answers(tmp_path):
    s = _service(tmp_path)
    s.set_folder(str(tmp_path / "not-there" / "models"))
    snap = await s.snapshot()
    assert snap["installed"] == [] and "readFailed" not in snap


@pytest.mark.asyncio
async def test_a_models_folder_that_does_not_answer_gives_the_plain_line(tmp_path, monkeypatch):
    s = _service(tmp_path)
    s.set_folder(str(tmp_path / "models"))
    monkeypatch.setattr(read_limit, "LIMIT_S", 0.2)
    monkeypatch.setattr(s, "_snapshot_from_disk", lambda gpu, gpus: time.sleep(0.8))
    t0 = time.monotonic()
    snap = await s.snapshot()
    assert time.monotonic() - t0 < 0.7
    assert snap["readFailed"] == f"Models folder unavailable · Still waiting for `{tmp_path / 'models'}`. Check that the drive is connected."
    assert snap["installed"] == [] and snap["catalog"] and snap["engine"]["installed"] is False
    await asyncio.sleep(0.9)                                         # (let the stuck worker end before the next test)


# ---------------------------------------------------------------------------------- a device that does not answer, the Skyrim folder, the page frame
@pytest.mark.asyncio
async def test_a_device_that_does_not_answer_is_could_not_read(monkeypatch):
    import multiproxy as proxy
    monkeypatch.setattr(proxy, "DEVICE_READ_LIMIT_S", 0.1)

    async def never():
        await asyncio.sleep(5)
    with pytest.raises(other_pcs.OtherPcsError) as e:
        await proxy._device_read(never(), "Couldn't read drives")
    assert e.value.status == 504
    assert e.value.message == "Couldn't read drives · Check that the device is on and connected."


def test_a_skyrim_folder_that_does_not_answer_is_one_plain_line(test_client, monkeypatch):
    import multiproxy as proxy
    monkeypatch.setattr(read_limit, "LIMIT_S", 0.2)
    monkeypatch.setattr(proxy, "skyrim_install_path", r"Z:\Games\Skyrim")
    monkeypatch.setattr(proxy.os.path, "isdir", lambda p: time.sleep(0.6) or True)
    r = test_client.get("/config/skyrim-path/detect")
    assert r.status_code == 200
    assert r.json()["readFailed"] == r"Still waiting for the Skyrim folder (Z:\Games\Skyrim). Check that the drive is connected."
    time.sleep(0.7)


def test_the_page_frame_opens_when_skyrimnets_folder_does_not_answer(test_client, monkeypatch):
    import multiproxy as proxy
    monkeypatch.setattr(proxy, "skyrim_install_path", r"Z:\Games\Skyrim")
    calls = []

    def theme(path):
        calls.append(path)
        if path:
            time.sleep(3.5)
        return ":root{--bg:#000}"
    monkeypatch.setattr(proxy, "_dashboard_theme_css", theme)
    t0 = time.monotonic()
    r = test_client.get("/")
    assert r.status_code == 200 and time.monotonic() - t0 < 4.5
    assert "slowPageLine" in r.text and "Press **Reload**, or open the log folder from the tray." in r.text
    assert calls == [r"Z:\Games\Skyrim", ""]                          # the default colours were used
    time.sleep(0.2)


# ---------------------------------------------------------------------------------- the words
def _all_words():
    return [slow_page_ui.WORDS["tab"], slow_page_ui.WORDS["folder"], slow_page_ui.WORDS["tabs2"], slow_page_ui.WORDS["tabsMore"], slow_page_ui.WORDS["unknown"], slow_page_ui.WORDS["reload"],
            lm.READ_FAILED_LINE, "Still waiting for the Skyrim folder ({path}). Check that the drive is connected.",
            "Could not read {what} from that device. Check that it is on and connected."]


def test_every_new_line_is_plain_and_short():
    for w in _all_words():
        assert len(w) < 130, w
        low = w.lower()
        for jargon in ("http", "request", "/config", "timeout", "timed out", "api", "endpoint", "server", "route", "404", "500"):
            assert jargon not in low, (w, jargon)
        if w != slow_page_ui.WORDS["reload"]:
            assert w.endswith(".") and (w.startswith("Still waiting") or w.startswith("Could not read") or " · " in w), w          # (every line now has a lead-in: "Lead-in · details")
    import multiproxy as proxy
    assert proxy.SKYRIM_READ_FAILED in _all_words()


# ---------------------------------------------------------------------------------- the page
HARNESS = r"""
const WORDS = %(words)s;
let now = 0, tick = null;
const els = [];
function mk(tag) { return { tag, children: [], style: {}, set textContent(v) { this._t = v; }, get textContent() { return this._t; }, appendChild(c) { this.children.push(c); this.firstChild = this.children[0]; return c; } }; }
const body = mk('body'); body.insertBefore = function (c) { this.children.unshift(c); this.firstChild = c; };
const head = mk('head'); head.insertBefore = function (c, ref) { this.children.splice(ref ? this.children.indexOf(ref) : this.children.length, 0, c); }; head.children.push(mk('h1'), mk('a'));
global.document = { createElement: mk, body, querySelector: (q) => (global.useHead && q === '.page-head') ? head : null };
global.location = { href: 'http://127.0.0.1:8000/', origin: 'http://127.0.0.1:8000', reload() { global.reloaded = true; } };
global.Date.now = () => now;
global.setInterval = (f) => { tick = f; };
const waiting = [];
global.window = { fetch(input, init) { return new Promise((res, rej) => { waiting.push({ res, rej }); }); } };
global.lmState = %(lm)s;
eval(%(js)s);
const fetchIt = (u, init) => { const p = window.fetch(u, init); p.catch(() => {}); return p; };
const line = () => body.children.find(c => c.id === 'slowPageLine');
const text = () => line() && line().style.display === 'flex' ? line().firstChild.textContent : null;
const out = {};
(async () => {
%(steps)s
console.log(JSON.stringify(out));
})();
"""


def _run(steps, lm_state="undefined"):
    script = HARNESS % {"words": json.dumps(slow_page_ui.WORDS), "js": json.dumps(slow_page_ui.JS), "steps": steps, "lm": lm_state}
    r = subprocess.run([NODE, "-e", script], capture_output=True, text=True, timeout=30, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


@needs_node
def test_after_ten_seconds_the_line_names_the_local_device_tab_and_its_folder():
    out = _run("""
fetchIt('/config/local-models');
now = 9000; tick(); out.at9 = text();
now = 10000; tick(); out.at10 = text();
line().children[1].onclick(); out.reloaded = global.reloaded === true;
out.button = line().children[1].textContent;
""", lm_state='{ folder: "D:\\\\SkyrimNet Models" }')
    assert out["at9"] is None
    assert out["at10"] == "Still waiting · Waiting for the **Local device** tab's models folder (`D:\\SkyrimNet Models`). Check that the drive is connected."
    assert out["reloaded"] is True and out["button"] == "Reload"


@needs_node
def test_a_tab_without_a_folder_and_an_unknown_request_get_their_own_lines():
    out = _run("""
fetchIt('/stats/speeds?range=7d');
now = 10500; tick(); out.speeds = text();
""")
    assert out["speeds"] == "Still waiting · Waiting for the Speeds tab. Check that its drive or device is connected."
    out = _run("""
fetchIt('/something/new');
now = 12000; tick(); out.unknown = text();
""")
    assert out["unknown"] == "Waiting for MultiProxy · Press **Reload**, or open the log folder from the tray."


@needs_node
def test_the_line_stays_while_the_tab_is_not_answering_and_a_failed_refresh_never_clears_it():
    out = _run("""
fetchIt('/config/voice');
now = 11000; tick(); out.shown = text();
waiting[0].rej(new Error('x'));
await Promise.resolve(); await Promise.resolve();
out.afterFail = text();
for (let i = 0; i < 6; i++) { now += 30000; fetchIt('/config/voice'); now += 12000; tick(); out['p' + i] = text(); waiting[i + 1].res({ ok: false }); await Promise.resolve(); await Promise.resolve(); tick(); out['f' + i] = text(); }
now += 600000; tick(); out.late = text();
""")
    want = "Still waiting · Waiting for the Voice tab. Check that its drive or device is connected."
    assert out["shown"] == want and out["afterFail"] == want
    assert all(out[k] == want for k in out if k[0] in "pf" and k[1:].isdigit()), "still there across every poll, whether the poll was slow, dropped or an error answer"
    assert out["late"] == want, "never removed by a timer"


@needs_node
def test_it_goes_only_when_the_tab_answers_and_one_lucky_answer_does_not_flicker_it():
    out = _run("""
fetchIt('/config/voice');
now = 11000; tick(); out.shown = text();
waiting[0].res({ ok: true });
await Promise.resolve(); await Promise.resolve();
out.afterOne = text();
now += 2000; tick(); out.twoSecLater = text();
fetchIt('/config/voice'); now += 12000; tick(); out.slowAgain = text();
waiting[1].res({ ok: true }); await Promise.resolve(); await Promise.resolve();
out.afterOneMore = text();
fetchIt('/config/voice'); waiting[2].res({ ok: true }); await Promise.resolve(); await Promise.resolve();
out.afterTwoInARow = text();
""")
    assert out["shown"] and out["afterOne"] and out["twoSecLater"], "a single quick answer keeps the line for now"
    assert out["slowAgain"] and out["afterOneMore"], "slow again: the count starts over"
    assert out["afterTwoInARow"] is None, "two good answers in a row: the tab is back"


@needs_node
def test_one_good_answer_clears_it_after_five_quiet_seconds():
    out = _run("""
fetchIt('/config/voice');
now = 11000; tick(); out.shown = text();
waiting[0].res({ ok: true });
await Promise.resolve(); await Promise.resolve();
now += 4000; tick(); out.at4 = text();
now += 1500; tick(); out.at5 = text();
""")
    assert out["shown"] and out["at4"] and out["at5"] is None


@needs_node
def test_two_slow_tabs_are_one_line_and_each_goes_when_it_is_back():
    out = _run("""
fetchIt('/config/voice'); fetchIt('/config/models-tab'); fetchIt('/stats/speeds');
now = 11000; tick(); out.three = text();
out.rows = body.children.filter(c => c.id === 'slowPageLine').length;
""")
    assert out["three"] == "Still waiting · Waiting for the Voice tab, the Models tab, and 1 more. Check that their drives or devices are connected."
    assert out["rows"] == 1
    two = _run("""
fetchIt('/config/voice'); fetchIt('/config/models-tab');
now = 11000; tick(); out.two = text();
""")
    assert two["two"] == "Still waiting · Waiting for the Voice tab and the Models tab. Check that their drives or devices are connected."


@needs_node
def test_the_line_sits_on_the_title_row_from_the_start_and_is_only_shown_or_hidden():
    out = _run("""
global.useHead = true;
fetchIt('/config/voice');
now = 11000; tick();
const l = head.children.find(c => c.id === 'slowPageLine');
out.where = head.children.indexOf(l);
out.n = head.children.length;
out.on = l.className;
out.display = l.style.display || '';
out.hover = l.firstChild.title;
waiting[0].res({ ok: true }); await Promise.resolve(); await Promise.resolve(); fetchIt('/config/voice'); waiting[1].res({ ok: true }); await Promise.resolve(); await Promise.resolve();
out.off = l.className; out.n2 = head.children.length; out.inBody = body.children.length;
""")
    assert out["where"] == 1 and out["n"] == 3, "between the title and the link, in the row itself"
    assert out["on"] == "on" and out["display"] == "", "shown by a class (visibility), never by changing display or adding a row"
    assert out["hover"].startswith("Still waiting · Waiting for the Voice tab")
    assert out["off"] == "" and out["n2"] == 3 and out["inBody"] == 0


def test_the_title_row_is_a_fixed_height_row_that_does_not_wrap_on_wide_windows():
    css = slow_page_ui.CSS
    assert ".page-head { flex-wrap:nowrap; min-height:2.4rem }" in css
    assert "#slowPageLine { display:flex" in css.replace(".page-head ", "") and "visibility:hidden" in css and "text-overflow:ellipsis" in css
    assert "@media (max-width:640px)" in css and "min-height:1.9rem" in css, "on a narrow window it drops under the title and always keeps its space"


@needs_node
def test_posts_and_the_open_feed_are_never_counted():
    out = _run("""
fetchIt('/config/local-models/folder', { method: 'POST' });
fetchIt('/live/stream');
fetchIt('https://example.com/x');
now = 60000; tick(); out.line = text(); out.pending = window.__slowPage.pending.size;
""")
    assert out["line"] is None and out["pending"] == 0


def test_the_frame_carries_the_script_and_the_style(test_client):
    html = test_client.get("/").text
    assert "A page that is still loading says what it waits for" in html
    assert "#slowPageLine" in html
