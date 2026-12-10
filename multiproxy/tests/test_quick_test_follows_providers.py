"""Quick Test's Provider list follows a provider that changes after the page opened (2026-12-05, 5.0.1).

The director started Gemma 4 E2B on the Local device tab and Quick Test's Provider list still had no Local device: the in-place
refresh of the `local` entry redrew only the chips. Now one helper (`providerEntryUpdate`) redraws the chips and refills Quick Test's
lists, and Check it like SkyrimNet's, keeping the current pick when it is still listed; the same goes for Other devices (`remote`).
"""
import json
import shutil
import subprocess

import pytest


needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="needs node")

# A tiny <select>: options from innerHTML or appendChild, value = the picked option or the first one.
DOM = r"""
class Sel {
  constructor() { this.options = []; this._v = null; this.disabled = false; this.hidden = false; this.placeholder = ''; this.textContent = ''; }
  set innerHTML(h) { this.options = [...String(h).matchAll(/<option value="([^"]*)">([^<]*)<\/option>/g)].map(m => ({ value: m[1], textContent: m[2] })); this._v = null; }
  get innerHTML() { return this.options.map(o => o.value).join(','); }
  replaceChildren() { this.options = []; this._v = null; }
  appendChild(o) { this.options.push(o); }
  querySelector(q) { const m = /value="(.*)"\]/.exec(q); return this.options.find(o => o.value === (m && m[1])) || null; }
  set value(v) { if (this.options.some(o => o.value === v)) this._v = v; }
  get value() { return this._v !== null ? this._v : (this.options[0] ? this.options[0].value : ''); }
  get selectedOptions() { const o = this.options.find(x => x.value === this.value); return o ? [o] : []; }
}
const els = {};
const $ = id => els[id] || (els[id] = new Sel());
const document = { createElement: () => ({ value: '', textContent: '' }), getElementById: $ };
const CSS = { escape: s => s };
let selectedProvider = 'claude', ckBusy = false, chipsDrawn = 0, resets = 0;
function renderChips() { chipsDrawn++; }
function qtResetReply() { resets++; }
const notes = [];
function qtNote(t) { notes.push(t); }
const _escapeHtml = s => String(s);
const byId = id => PROVIDERS.find(p => p.id === id);
const CLAUDE = { id: 'claude', name: 'Claude', testable: true, models: [['sonnet', 'Sonnet']] };
const OFF = { id: 'local', name: 'Local device', testable: false, models: [] };
const ON = { id: 'local', name: 'Local device', testable: true, models: [['local/gemma-4-e2b', 'Gemma 4 E2B']] };
const REMOTE_OFF = { id: 'remote', name: 'Other devices', testable: false, models: [] };
const REMOTE_ON = { id: 'remote', name: 'Other devices', testable: true, models: [['remote/qwen', 'Qwen']] };
const PROVIDERS = [CLAUDE, OFF, REMOTE_OFF];
let serverLocal = OFF, serverRemote = REMOTE_OFF;
global.fetch = async () => ({ json: async () => serverLocal });
const opGet = async () => serverRemote;
"""


def _quick_test_js(html):
    start = html.index("const usable = p => p.testable;")
    end = html.index("function toggleCustom()")
    end = html.index("\n", end)
    return html[start:end]


def _cut(src, first, before):
    return src[src.index(first):src.index(before)]


@needs_node
def test_a_local_model_started_after_the_page_opened_joins_quick_test_and_leaves_again(test_client, tmp_path):
    html = test_client.get("/").text
    js = (DOM + _quick_test_js(html) + "\n"
          + _cut(html, "function ckFillProviders()", "async function ckOpened()")
          + _cut(html, "async function lmProviderPillRefresh()", "async function lmAct(")
          + _cut(html, "async function opPillRefresh()", "function opPair(")
          + _cut(html, "const QT_MODEL_STOPPED =", "function qtNote(")
          + r"""
const ids = id => $(id).options.map(o => o.value);
(async () => {
  fillTestProviders(); fillTestModels(); ckFillProviders();
  const before = { qt: ids('testProvider'), ck: ids('ckProvider') };
  await lmProviderPillRefresh();                                   // nothing changed: nothing is redrawn
  const quiet = chipsDrawn;
  serverLocal = ON; await lmProviderPillRefresh();                 // Gemma started on the Local device tab
  const on = { qt: ids('testProvider'), ck: ids('ckProvider'), pick: $('testProvider').value, model: $('testModel').value, chips: chipsDrawn, resets };
  $('testProvider').value = 'local'; fillTestModels();
  serverLocal = OFF; await lmProviderPillRefresh();                // the last local model shut down
  const off = { qt: ids('testProvider'), ck: ids('ckProvider'), pick: $('testProvider').value, resets, notes: notes.slice() };
  serverRemote = REMOTE_ON; await opPillRefresh();                 // another device came online
  const remote = { qt: ids('testProvider'), ck: ids('ckProvider'), pick: $('testProvider').value };
  console.log(JSON.stringify({ before, quiet, on, off, remote }));
})();
""")
    f = tmp_path / "quick_test_follows.js"
    f.write_text(js, encoding="utf-8")
    out = subprocess.run(["node", str(f)], capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert out.returncode == 0, out.stderr
    got = json.loads(out.stdout)
    assert got["before"] == {"qt": ["claude"], "ck": ["claude"]}
    assert got["quiet"] == 0, "an unchanged entry redraws nothing"
    on = got["on"]
    assert on["qt"] == ["claude", "local"] and on["ck"] == ["claude", "local"], "Local device appears without a reload"
    assert on["pick"] == "claude" and on["model"] == "sonnet" and on["resets"] == 0, "the current pick stays, and so does the reply"
    assert on["chips"] == 1
    off = got["off"]
    assert off["qt"] == ["claude"] and off["ck"] == ["claude"], "Local device leaves when it can no longer answer"
    assert off["pick"] == "claude" and off["resets"] == 1, "the reply resets because the chosen model changed"
    assert off["notes"] == ["Model stopped · `Gemma 4 E2B` isn't running anymore — using `Sonnet` instead."], "one line says the pick moved"
    assert got["remote"]["qt"] == ["claude", "remote"] and got["remote"]["ck"] == ["claude", "remote"] and got["remote"]["pick"] == "claude"


@needs_node
def test_a_local_model_shut_down_by_hand_leaves_the_lists_and_the_pick_moves_on(test_client, tmp_path):
    """(5.0.1-test1) Gemma 4 12B shut down by hand while another local model still ran stayed in the Model list, and picking it failed. The Local device's entry
    lists every downloaded model; `idle` names the ones not running, and `chatModels` leaves them out."""
    html = test_client.get("/").text
    js = (DOM + _quick_test_js(html) + "\n"
          + _cut(html, "function ckFillProviders()", "async function ckOpened()")
          + _cut(html, "async function lmProviderPillRefresh()", "async function lmAct(")
          + _cut(html, "const QT_MODEL_STOPPED =", "function qtNote(")
          + r"""
const ids = id => $(id).options.map(o => o.value);
const BOTH = [['local/gemma-4-e4b', 'Gemma 4 E4B'], ['local/gemma-4-12b', 'Gemma 4 12B']];
const TWO = { id: 'local', name: 'Local device', testable: true, models: BOTH, idle: [] };
const ONE = { id: 'local', name: 'Local device', testable: true, models: BOTH, idle: ['local/gemma-4-12b'] };
const NONE = { id: 'local', name: 'Local device', testable: false, models: BOTH, idle: ['local/gemma-4-e4b', 'local/gemma-4-12b'] };
(async () => {
  serverLocal = TWO; await lmProviderPillRefresh();
  $('testProvider').value = 'local'; fillTestModels('local/gemma-4-12b');
  const picked = $('testModel').value, r0 = resets, n0 = notes.length;
  serverLocal = ONE; await lmProviderPillRefresh();                // 12B shut down by hand; E4B still runs
  const stopped = { models: ids('testModel'), pick: $('testModel').value, provider: $('testProvider').value, resets: resets - r0, notes: notes.slice(n0) };
  serverLocal = NONE; await lmProviderPillRefresh();               // and then E4B too
  const none = { qt: ids('testProvider'), pick: $('testProvider').value, notes: notes.slice(n0 + 1) };
  console.log(JSON.stringify({ picked, stopped, none }));
})();
""")
    f = tmp_path / "quick_test_stops.js"
    f.write_text(js, encoding="utf-8")
    out = subprocess.run(["node", str(f)], capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert out.returncode == 0, out.stderr
    got = json.loads(out.stdout)
    assert got["picked"] == "local/gemma-4-12b"
    st = got["stopped"]
    assert st["models"] == ["local/gemma-4-e4b"], "a stopped model leaves the Model list"
    assert st["provider"] == "local" and st["pick"] == "local/gemma-4-e4b" and st["resets"] == 1, "the next usable model is picked"
    assert st["notes"] == ["Model stopped · `Gemma 4 12B` isn't running anymore — using `Gemma 4 E4B` instead."]
    assert got["none"] == {"qt": ["claude"], "pick": "claude", "notes": ["Model stopped · `Gemma 4 E4B` isn't running anymore — using `Sonnet` instead."]}


@needs_node
def test_the_real_local_entry_offers_only_the_running_model(test_client, proxy_module, monkeypatch, tmp_path):
    """(5.1.0-test9) All three downloaded models were offered with one running: the real entry dropped `idle`, and the tests above hand-wrote their entries."""
    from types import SimpleNamespace

    names = {"e2b": "Gemma 4 E2B", "e4b": "Gemma 4 E4B", "12b": "Gemma 4 12B"}
    monkeypatch.setattr(proxy_module.local_svc, "installed",
                        lambda: [SimpleNamespace(id=i, name=n, model_name="local/" + i, vision=False) for i, n in names.items()])
    monkeypatch.setattr(proxy_module.local_svc, "state_of", lambda i: ("running" if i == "e4b" else "stopped", ""))
    entry = test_client.get("/config/local-models/provider").json()
    assert [m[0] for m in entry["models"]] == ["local/e2b", "local/e4b", "local/12b"]          # (the Local device panel still lists every download)

    js = (DOM + _quick_test_js(test_client.get("/").text)
          + f"\nconsole.log(JSON.stringify(chatModels({json.dumps(entry)}).map(m => m[0])));\n")
    f = tmp_path / "quick_test_real_entry.js"
    f.write_text(js, encoding="utf-8")
    out = subprocess.run(["node", str(f)], capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == ["local/e4b"]


def test_a_model_stopped_on_purpose_is_never_counted_as_failing(proxy_module):
    """The tester's Gemma 4 12B read Failed on the Overview: two Quick Test requests sent to it while it was stopped were saved as its failures ("Busy or overloaded"),
    so once it ran again the Overview counted them. MultiProxy refused those itself; they are logged, never counted."""
    import asyncio
    import local_models
    from fastapi import HTTPException

    async def refuse(model):
        raise local_models.ModelStopped(503, "Model stopped · `local/gemma-4-12b` is stopped. Start it in the Local device tab.")

    proxy_module.local_svc.ensure_ready = refuse
    try:
        asyncio.run(proxy_module._local_base_url("local/gemma-4-12b"))
    except HTTPException as e:
        assert e.status_code == 503 and proxy_module._fail_reason(e) == proxy_module.STOPPED_ON_PURPOSE
    else:
        raise AssertionError("expected a refusal")
    assert proxy_module._fail_reason(HTTPException(503, "Model not running · crashed")) == "server"          # (a crash still counts)
    asyncio.run(proxy_module._record_speed("gemma-4-12b", 0.0, False, fail_reason=proxy_module.STOPPED_ON_PURPOSE, provider="Local model"))
    import sqlite3
    with sqlite3.connect(proxy_module.SPEED_HISTORY_DB) as conn:
        assert conn.execute("SELECT COUNT(*) FROM speed_history").fetchone()[0] == 0
