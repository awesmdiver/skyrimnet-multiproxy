"""Providers keeps up with what your PCs are running (a tester, 5.1.0-test14).

Breeze was running on their second PC while Providers, under Voice, still showed Other devices as not set up: the page's `local` and
`remote` entries were written in at load and only refreshed from the Local device and Other devices tabs. Providers now asks while it is
on screen. And a device that runs a voice or a decision model but no chat model is no longer called offline / nothing online.
"""
import json
import subprocess

import pytest

import other_pcs as op
from tests.test_quick_test_follows_providers import _cut, needs_node

BREEZE = {"state": "ready", "label": "Running", "installed": True, "installedModels": ["breeze"], "model": "breeze"}
NOTHING = {"state": "not_installed", "label": "Not installed", "installed": False, "installedModels": []}


def _courier(voice=NOTHING, decisions=NOTHING, online=True, rid="s2"):
    return op.Remote(id=rid, kind="courier", name=rid, base="http://127.0.0.1:1", code="X", online=online, report={"voice": voice, "decisions": decisions})


def _entry(test_client, proxy_module, monkeypatch, servers):
    monkeypatch.setattr(proxy_module.remote_svc, "all", lambda: servers)
    return test_client.get("/config/other-pcs/provider").json()


def test_a_device_running_only_a_voice_is_not_called_offline_or_empty(test_client, proxy_module, monkeypatch):
    got = _entry(test_client, proxy_module, monkeypatch, [_courier(voice=BREEZE)])
    assert got["taskStates"]["voice"] == {"state": "ok", "status": ""}
    assert got["status"] == "1 online" and got["headState"] == "ok"
    assert got["state"] == "warn" and not got["testable"], "the Dialogue pill still has no chat model"
    assert got["empty"] == "No chat models running · Voice is running on your other devices."

    got = _entry(test_client, proxy_module, monkeypatch, [_courier(decisions=BREEZE)])
    assert got["empty"] == "No chat models running · Decisions are running on your other devices."
    got = _entry(test_client, proxy_module, monkeypatch, [_courier(voice=BREEZE), _courier(decisions=BREEZE, rid="s3")])
    assert got["status"] == "2 online" and got["empty"] == "No chat models running · Voice and decisions are running on your other devices."


def test_an_off_or_unheard_second_device_does_not_change_the_answer(test_client, proxy_module, monkeypatch):
    off = _courier(online=False, rid="s3")
    unheard = op.Remote(id="s4", kind="courier", name="s4", base="http://127.0.0.1:1", code="X")
    got = _entry(test_client, proxy_module, monkeypatch, [off, unheard, _courier(voice=BREEZE)])
    assert got["taskStates"]["voice"] == {"state": "ok", "status": ""} and got["status"] == "1 online"
    gone = _entry(test_client, proxy_module, monkeypatch, [_courier(voice=BREEZE, online=False)])
    assert gone["status"] == "Offline" and "headState" not in gone and gone["empty"].startswith("No devices online")


def test_an_online_device_with_nothing_running_is_not_offline(test_client, proxy_module, monkeypatch):
    got = _entry(test_client, proxy_module, monkeypatch, [_courier(), _courier(online=False, rid="s3")])
    assert got["status"] == "1 online" and got["headState"] == "ok" and got["state"] == "warn" and not got["testable"]
    assert got["empty"] == "Nothing running · Start something in the Other devices tab."
    server = op.Remote(id="s4", kind="openai", name="s4", base="http://127.0.0.1:1", online=True)
    got = _entry(test_client, proxy_module, monkeypatch, [server])
    assert got["status"] == "1 online" and got["empty"] == "No models listed · Load a model on that device."


def test_check_for_models_asks_the_devices_now(test_client, proxy_module, monkeypatch):
    pc = _courier(online=False)

    async def answers():
        pc.online = True

    monkeypatch.setattr(proxy_module.remote_svc, "poll_all", answers)
    before = _entry(test_client, proxy_module, monkeypatch, [pc])
    assert before["status"] == "Offline", "the page's own 5 s refresh asks no device"
    assert test_client.get(before["refreshEndpoint"]).json()["status"] == "1 online"
    assert "refreshEndpoint" not in _entry(test_client, proxy_module, monkeypatch, []), "no devices: nothing to check"
    assert "refreshEndpoint" not in test_client.get("/config/local-models/provider").json()
    assert "p.live && p.refreshEndpoint ?" in test_client.get("/").text, "no address to ask, no button"


PAGE = r"""
const els = {};
const card = { open: true };
const document = { hidden: false, getElementById: id => els[id] || null, addEventListener: () => {} };
els.paneSetup = { style: { display: 'none' } };
const $ = id => els[id];
els.panel = { querySelector: () => card };
let scrolled = [], panels = [], changed = 0, asked = [], timers = [];
const window = { scrollY: 240, scrollTo: (x, y) => scrolled.push(y) };
const setInterval = (fn, ms) => { timers.push(ms); return 1; };
const clearInterval = () => timers.pop();
const mpFoldUser = {};
let selectedProvider = 'remote';
function providersChanged() { changed++; }
function renderPanel(p) { panels.push({ status: p.status, fold: mpFoldUser['setup:' + p.id] }); }
const PROVIDERS = [{ id: 'remote', status: 'No other devices yet' }, { id: 'local', status: 'Off' }];
let server = { id: 'remote', status: '1 online' };
async function opPillRefresh() { asked.push('remote'); providerEntryUpdate('remote', server); }
async function lmProviderPillRefresh() { asked.push('local'); providerEntryUpdate('local', { detail: 'Internal Server Error' }); }
const tick = () => new Promise(r => setImmediate(r));
"""


@needs_node
def test_providers_asks_while_on_screen_and_redraws_the_open_card_in_place(test_client, tmp_path):
    html = test_client.get("/").text
    js = (PAGE + _cut(html, "function providerEntryUpdate(", "function providersChanged()")
          + _cut(html, "var pgLiveTimer", "// ---- end of the live refresh")
          + r"""
(async () => {
  pgLiveSync(); await tick();
  const elsewhere = { asked: asked.length, timers: timers.length };
  els.paneSetup.style.display = 'block'; pgLiveSync(); await tick();
  const open = { asked: asked.slice(), timers: timers.slice(), panels: panels.slice(), changed, scrolled: scrolled.slice(), left: Object.keys(mpFoldUser),
                 local: PROVIDERS[1].status };
  document.hidden = true; await pgLiveRound(); pgLiveSync();
  const hidden = { asked: asked.length, timers: timers.length };
  console.log(JSON.stringify({ elsewhere, open, hidden }));
})();
""")
    f = tmp_path / "providers_live.js"
    f.write_text(js, encoding="utf-8")
    out = subprocess.run(["node", str(f)], capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert out.returncode == 0, out.stderr
    got = json.loads(out.stdout)
    assert got["elsewhere"] == {"asked": 0, "timers": 0}, "nothing is asked while another tab is open"
    o = got["open"]
    assert sorted(o["asked"]) == ["local", "remote"] and o["timers"] == [5000], "opening Providers asks at once, then every 5 s"
    assert o["panels"] == [{"status": "1 online", "fold": True}] and o["changed"] == 1, "the open card follows, its open fold stays open"
    assert o["left"] == [] and o["scrolled"] == [240], "the fold rule is left as it was and the page stays put"
    assert o["local"] == "Off", "an error answer never replaces a provider"
    assert got["hidden"] == {"asked": 2, "timers": 0}, "a hidden browser tab asks nothing"
    assert "pgLiveSync()" in _cut(html, "function showMainTab(", "let speedsTimer")
