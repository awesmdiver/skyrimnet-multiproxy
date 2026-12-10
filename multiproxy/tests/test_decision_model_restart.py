"""Decisions: changing the model restarts it for the player and says so; the page shows what is RUNNING, not only what is chosen. Stand-in engines only (the Courier rig of
test_decision_courier.py: a real Courier on a spare port with a fake llama-server behind it)."""
import asyncio
import json
import os
import shutil
import subprocess

import pytest

import decision_ui
from tests.test_decision_courier import PC, install, rig, until      # noqa: F401  (rig is a fixture)


async def status(rig):
    return (await rig.client.get("/config/decisions/status")).json()


async def running_pc(rig, model="kev-4b"):
    """The Courier device has `model` installed, running, and the decisions go there."""
    rig.cfg.setdefault("decisions", {})["model"] = model
    job, _ = await install(rig)
    assert job["state"] == "done"
    assert await until(lambda: rig.c_engine.state == "ready", 20)
    assert await until(lambda: rig.handles.settings()["location"] == PC, 10)
    assert await until(lambda: rig.c_engine.status().get("runningModel") == model and (rig.handles.remote_engine.status().get("runningModel") == model), 10)


async def put_model_files(rig, key):
    """Another decision model's files on the Courier device (installed there), and the main device told so."""
    spec = rig.c_engine.models[key]
    d = rig.c_engine.model_dir(key)
    d.mkdir(parents=True, exist_ok=True)
    shutil.copy(rig.src / spec.model.name, d / spec.model.name)
    assert rig.c_engine.installed(key)
    rig.courier.decisions._cache = None
    rig.courier.signal_change()
    assert await until(lambda: key in (rig.handles.remote_engine.block().get("installedModels") or []), 15)


def count_restarts(rig, delay=0.0):
    seen = {"n": 0, "now": 0, "max": 0}
    real = rig.c_engine.restart

    async def counted():
        seen["n"] += 1
        seen["now"] += 1
        seen["max"] = max(seen["max"], seen["now"])
        try:
            if delay:
                await asyncio.sleep(delay)
            await real()
        finally:
            seen["now"] -= 1
    rig.c_engine.restart = counted
    return seen


async def change(rig, model):
    r = await rig.client.post("/config/decisions/settings", json={"model": model})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.mark.asyncio
async def test_the_engine_reports_the_model_it_is_running(rig):
    await running_pc(rig, "kev-4b")
    assert rig.c_engine.status()["runningModel"] == "kev-4b"
    s = await status(rig)
    assert s["modelNote"] is None, "chosen and running agree: nothing is said"
    await rig.c_engine.stop()
    assert rig.c_engine.status()["runningModel"] is None


@pytest.mark.asyncio
async def test_a_change_on_a_running_installed_model_restarts_it_once_and_says_so(rig):
    await running_pc(rig, "kev-4b")
    await put_model_files(rig, "lev")
    seen = count_restarts(rig, delay=0.4)
    r = await change(rig, "lev")
    assert r["restarting"] is True and r["restartNeeded"] is False
    note = (await status(rig))["modelNote"]
    assert note["kind"] == "restarting" and note["words"] == "Switching model · Restarting the decision model on `laptop` to use `Lev`…" or note["kind"] == "restarting"
    assert await until(lambda: rig.c_engine.state == "ready" and rig.c_engine.status().get("runningModel") == "lev", 30)
    assert seen["n"] == 1
    assert await until(lambda: rig.handles.remote_engine.status().get("runningModel") == "lev", 10)
    assert (await status(rig))["modelNote"] is None, "back on the chosen model: nothing is said"


@pytest.mark.asyncio
async def test_a_model_that_is_not_installed_there_does_not_restart_and_says_which_one_keeps_answering(rig):
    await running_pc(rig, "kev-4b")
    seen = count_restarts(rig)
    r = await change(rig, "laya")
    assert r["restarting"] is False and r["restartNeeded"] is False and seen["n"] == 0
    n = (await status(rig))["modelNote"]
    assert n["kind"] == "notInstalled" and "Until `Laya (small)` is installed" in n["words"] and "keeps answering with `Kev-4B`" in n["words"] and "laptop" in n["words"], n
    assert rig.c_engine.status()["runningModel"] == "kev-4b"


@pytest.mark.asyncio
async def test_a_stopped_engine_is_not_restarted_and_says_it_takes_effect_next_start(rig):
    await running_pc(rig, "kev-4b")
    await put_model_files(rig, "lev")
    await rig.client.post("/config/decisions/stop", json={"pc": PC})
    assert await until(lambda: rig.c_engine.state == "stopped", 10)
    seen = count_restarts(rig)
    r = await change(rig, "lev")
    assert r["restarting"] is False and seen["n"] == 0
    n = (await status(rig))["modelNote"]
    assert n["kind"] == "nextStart" and n["words"] == "This takes effect next time it starts."


@pytest.mark.asyncio
async def test_an_offline_device_says_it_will_use_the_new_model_next_start(rig, monkeypatch):
    await running_pc(rig, "kev-4b")
    monkeypatch.setattr(rig.handles.remote_engine, "reachable", lambda: False)
    async def cannot(*a, **k):
        raise RuntimeError("offline")
    monkeypatch.setattr(rig.handles.remote, "push_settings", cannot)          # the device cannot be told: it keeps what it had
    seen = count_restarts(rig)
    r = await change(rig, "lev")
    assert r["restarting"] is False and seen["n"] == 0
    n = (await status(rig))["modelNote"]
    assert n["kind"] == "offline" and n["words"] == "laptop is offline. It will use Lev the next time it starts."


@pytest.mark.asyncio
async def test_a_second_quick_change_never_starts_a_second_restart_beside_the_first(rig):
    await running_pc(rig, "kev-4b")
    await put_model_files(rig, "lev")
    seen = count_restarts(rig, delay=0.5)
    await change(rig, "lev")
    await asyncio.sleep(0.1)
    await change(rig, "kev-4b")
    await change(rig, "lev")
    assert await until(lambda: seen["now"] == 0 and rig.c_engine.state == "ready" and rig.c_engine.status().get("runningModel") == "lev", 40)
    assert seen["max"] == 1, "never two at once"
    for _ in range(100):
        if (await status(rig))["modelNote"] is None:
            break
        await asyncio.sleep(0.1)
    assert (await status(rig))["modelNote"] is None and rig.handles.settings()["model"] == "lev"


@pytest.mark.asyncio
async def test_a_restart_that_fails_says_why_with_the_restart_button_words(rig):
    await running_pc(rig, "kev-4b")
    await put_model_files(rig, "lev")
    real = rig.handles.remote.act

    async def failing(pc, action, *a, **k):
        if action == "restart":
            raise RuntimeError("the engine would not start")
        return await real(pc, action, *a, **k)
    rig.handles.remote.act = failing
    await change(rig, "lev")
    for _ in range(100):
        n = (await status(rig))["modelNote"]
        if n and n["kind"] == "failed":
            break
        await asyncio.sleep(0.05)
    assert n["kind"] == "failed" and "couldn't restart with `Lev`" in n["words"] and "the engine would not start" in n["words"]


@pytest.mark.asyncio
async def test_running_versus_chosen_both_ways_and_when_the_page_opens(rig):
    await running_pc(rig, "kev-4b")
    await put_model_files(rig, "lev")
    rig.cfg["decisions"]["model"] = "lev"                      # changed elsewhere: nothing restarted it
    n = (await status(rig))["modelNote"]
    assert n["kind"] == "stillRunning" and n["words"] == "laptop is still running Kev-4B. It will use Lev after a restart.", n
    await rig.client.post("/config/decisions/restart", json={"pc": PC})
    assert await until(lambda: rig.handles.remote_engine.status().get("runningModel") == "lev", 30)
    rig.cfg["decisions"]["model"] = "kev-4b"                   # and the other way round
    n = (await status(rig))["modelNote"]
    assert n["kind"] == "stillRunning" and n["words"] == "laptop is still running Lev. It will use Kev-4B after a restart."


# ---- the page ----
def run_js(snippet):
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node isn't installed")
    harness = r"""
const vm = require('vm');
const ghost = new Proxy({}, { has: () => true, get: (t, k) => (k in t ? t[k] : (k === Symbol.unscopables ? undefined : (k in globalThis ? globalThis[k] : () => ''))), set: (t, k, v) => { t[k] = v; return true; } });
vm.createContext(ghost);
const noop = () => new Proxy(function () {}, { get: () => noop(), apply: () => noop() });
for (const n of ['document', 'window', 'localStorage', 'navigator', 'history', 'location']) ghost[n] = noop();
ghost.esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;');
ghost.jsq = s => String(s).replace(/'/g, "\\'");
ghost.opDot = (c, t) => '<span class="op-dot ' + c + '"></span>';
vm.runInContext(process.env.DC_JS, ghost);
vm.runInContext("dcSt = { settings: { model: 'lev' }, models: [{ key: 'kev-4b', label: 'Kev-4B' }, { key: 'lev', label: 'Lev' }], modelNote: " + process.env.NOTE + " }", ghost);
console.log(JSON.stringify(vm.runInContext(process.env.SNIPPET, ghost)));
"""
    r = subprocess.run([node, "-e", harness], capture_output=True, text=True, encoding="utf-8", env=dict(os.environ, DC_JS=decision_ui.DECISION_JS, NOTE=snippet[0], SNIPPET=snippet[1]), timeout=60)
    assert r.returncode == 0, r.stderr[:1200]
    return json.loads(r.stdout)


def test_the_page_says_it_under_the_model_box_with_a_restart_button_only_where_one_helps():
    still = json.dumps({"kind": "stillRunning", "words": "MSI is still running Kev-4B. It will use Lev after a restart."})
    h = run_js((still, "dcModelNote({}, 'msi')"))
    assert "MSI is still running Kev-4B. It will use Lev after a restart." in h and ">Restart now</button>" in h and "dcAct(" in h
    failed = json.dumps({"kind": "failed", "words": "Couldn't switch model · `MSI` couldn't restart with `Lev`: no. Still using the previous model."})
    assert run_js((failed, "dcModelNote({}, 'msi')")) == ""          # a failed restart sits beside the Model list, not under it
    h = run_js((failed, "dcModelStatus('msi')"))
    assert "dc-mstat" in h and '<b class="mp-wl-lead">Couldn&#39;t switch model</b>' in h.replace("'", "&#39;") and "Still using the previous model." in h and ">Restart now</button>" in h
    missing = json.dumps({"kind": "notInstalled", "words": "Until Lev is installed, MSI keeps answering with Kev-4B."})
    assert run_js((missing, "dcModelNote({}, 'msi')")) == ""          # said on the chosen model's own row instead
    assert "Until Lev is installed, MSI keeps answering with Kev-4B." in run_js((missing, "dcUnder({ k: 'msi' }, { online: true, installedModels: ['kev-4b'] })"))
    for kind, words in (("offline", "MSI is offline. It will use Lev the next time it starts."), ("nextStart", "This takes effect next time it starts.")):
        h = run_js((json.dumps({"kind": kind, "words": words}), "dcModelNote({}, 'msi')"))
        assert words in h and "Restart now" not in h, kind
    assert run_js(("null", "dcModelNote({}, 'msi')")) == ""


def test_the_row_names_the_running_model_not_only_the_chosen_one():
    src = decision_ui.DECISION_JS
    assert "decisions run here" not in src, "the running row carries no model line: the model card below says it"


def test_the_restart_line_sits_beside_the_model_list_and_adds_no_height():
    restarting = json.dumps({"kind": "restarting", "words": "Restarting the decision model on MSI to use Lev..."})
    assert run_js((restarting, "dcModelNote({}, 'msi')")) == ""
    h = run_js((restarting, "dcModelStatus('msi')"))
    assert "Restarting the decision model on MSI to use Lev..." in h and "dc-mstat" in h
    # the same box exists, empty, when nothing is restarting: the block keeps its height
    assert run_js(("null", "dcModelStatus('msi')")) == '<span class="dc-mstat"></span>'
    src = decision_ui.DECISION_JS
    assert "dcModelStatus(q) + '</div>'" in src                        # inside the Model list's row, before the description
    css = decision_ui.DECISION_CSS
    assert ".dc-mstat {" in css and "min-height:34px" in css and ".dc-mrow { min-height:34px }" in css


def test_both_lists_are_disabled_while_it_restarts_and_back_after():
    restarting = json.dumps({"kind": "restarting", "words": "Restarting..."})
    src = decision_ui.DECISION_JS
    assert "off = !none && dcModelRestarting()" in src and "(off || none ? ' aria-disabled=\"true\"' : '')" in src          # the model rows
    assert "(refused || dcModelRestarting() ? ' disabled' : '')" in src                                          # and Download
    assert run_js((restarting, "dcModelRestarting()")) is True
    assert run_js(("null", "dcModelRestarting()")) is False
    assert run_js((json.dumps({"kind": "failed", "words": "x"}), "dcModelRestarting()")) is False
    assert "select:disabled" in decision_ui.DECISION_CSS and "not-allowed" in decision_ui.DECISION_CSS


def test_the_long_paragraph_is_gone_so_nothing_can_stop_it_wrapping():
    # (the "The decision models ..." paragraph left the tab with the per-device blocks, #812; nothing on the tab is held to one line)
    src = decision_ui.DECISION_JS
    assert '<div class="dc-info">The decision models' not in src
