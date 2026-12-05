"""Running services on another device get Restart and Shut down (director 2026-12-03, MSI): every service row under a device in Other devices says
Restart and Shut down while it runs and Start while it is stopped, the Decisions tab's row reaches a copy left running too, and Shut down / Restart end
EVERY copy of the decision engine the Courier started (by the ids it recorded, never by name)."""
import json
import os
import shutil
import subprocess
import sys

import pytest

import decision_engine as de
from tests.decision_helpers import installed_engine, make_engine
from tests.ui_js_file import _ui_js_file

HARNESS = r"""
const vm = require('vm');
const ghost = new Proxy({}, { has: () => true, get: (t, k) => (k in t ? t[k] : (k === Symbol.unscopables ? undefined : (k in globalThis ? globalThis[k] : () => ''))), set: (t, k, v) => { t[k] = v; return true; } });
vm.createContext(ghost);
const noop = () => new Proxy(function () {}, { get: () => noop(), apply: () => noop() });
for (const n of ['window', 'localStorage', 'navigator', 'history', 'location']) ghost[n] = noop();
const box = { style: {}, innerHTML: '', focus() {} };
ghost.document = { getElementById: () => box, addEventListener() {}, activeElement: null };
ghost.esc = (s) => String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
ghost.jsq = (s) => String(s).replace(/\\/g, '\\\\').replace(/'/g, "\\'");
ghost.opDot = (d, t) => '<i class="dot ' + d + '"></i>';
ghost.lmFmt = (b) => (b / 1e9).toFixed(1) + ' GB';
const posts = []; ghost.__posts = posts;
ghost.lmPost = async (url, body) => { posts.push([url, body]); return {}; };
for (const src of JSON.parse(require("fs").readFileSync(process.env.UI_JS_FILE, "utf-8"))) vm.runInContext(src, ghost);
const run = (code) => vm.runInContext(code, ghost);
run("opRefresh = async () => {}; opRender = () => {}; opPillRefresh = () => {}; opShowError = (m) => { __errs.push(m); }"); const errs = []; ghost.__errs = errs;
// MSI as the director saw it: the decision model running (and in use), the engine with one model loaded, Breeze stopped
const llama = (state, models) => ({ id: 'llamacpp', name: 'llama.cpp', installed: true, state, version: 'b11946', capabilities: {}, available: [], models, downloads: [], engine: { removable: true } });
const msi = (over) => ({ id: 'MSI', name: 'MSI', models: [], online: true, report: Object.assign({
  programs: [llama('ready', [{ id: 'gemma', name: 'Gemma', loaded: true, state: 'loaded' }])],
  voice: { installed: true, state: 'stopped', label: 'Stopped', activeModel: 'breeze' }, decisions: { installed: true, state: 'ready', label: 'Running' } }, over || {}) });
const pc = msi();
ghost.__servers = [pc]; run("opState = { servers: __servers }; dcSt = { location: 'MSI', settings: {} }");
const out = {};
out.decision = ghost.dcPcRow(pc); out.llama = ghost.opProgramBlock(pc, pc.report.programs[0]); out.voice = ghost.vcPcRow(pc);
const voiceOn = msi({ voice: { installed: true, state: 'ready', label: 'Running', activeModel: 'breeze' } }); out.voiceOn = ghost.vcPcRow(voiceOn);
const decOff = msi({ decisions: { installed: true, state: 'stopped', label: 'Stopped' } }); out.decisionOff = ghost.dcPcRow(decOff);
const decLeft = msi({ decisions: { installed: true, state: 'stopped', label: 'Stopped', leftoverRunning: true } }); out.decisionLeft = ghost.dcPcRow(decLeft);
run("dcSt = { location: 'this', settings: {} }"); out.decisionNotInUse = ghost.dcPcRow(pc); run("dcSt = { location: 'MSI', settings: {} }");
const engOff = msi({ programs: [llama('stopped', [{ id: 'gemma', name: 'Gemma', loaded: false, state: 'available' }])] }); out.llamaOff = ghost.opProgramBlock(engOff, engOff.report.programs[0]);
const ollama = { id: 'ollama', name: 'Ollama', installed: true, running: true, state: 'ready', capabilities: { start: true, stop: true, restart: true }, models: [], downloads: [] };
out.ollama = ghost.opProgramBlock(pc, ollama);
run("opPowBusy['MSI:decisions'] = 'stop'"); out.decisionBusy = ghost.dcPcRow(pc); run("delete opPowBusy['MSI:decisions']");
// the Decisions tab's own row: a copy still running while it reads Stopped gets Shut down too
out.dcPowerLeft = ghost.dcPower('MSI', { state: 'stopped', leftoverRunning: true }, 'MSI', true);
out.dcPowerReady = ghost.dcPower('MSI', { state: 'ready' }, 'MSI', false);
(async () => {
  await ghost.opSvcPower('MSI', 'decisions', 'stop');
  await ghost.opSvcPower('MSI', 'voice', 'restart');
  await ghost.opSvcPower('MSI', 'llamacpp', 'stop');
  pc.report.programs[0] = llama('stopped', [{ id: 'gemma', name: 'Gemma', loaded: false, state: 'available' }]);
  out.llamaAfterStop = ghost.opProgramBlock(pc, pc.report.programs[0]);
  await ghost.opSvcPower('MSI', 'llamacpp', 'start');
  out.posts = posts; out.errs = errs;
  console.log(JSON.stringify(out));
})();
"""


@pytest.fixture(scope="module")
def ui():
    import claude_ui
    import decision_ui
    import other_pcs_ui
    import voice_ui
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node isn't installed")
    srcs = [other_pcs_ui.OTHER_PCS_JS, claude_ui.CLAUDE_JS, voice_ui.VOICE_JS, decision_ui.DECISION_JS]
    r = subprocess.run([node, "-e", HARNESS], capture_output=True, text=True, encoding="utf-8", env=dict(os.environ, UI_JS_FILE=_ui_js_file(srcs)), timeout=60)
    assert r.returncode == 0, r.stderr[:1500]
    return json.loads(r.stdout)


def _order(html, *words):
    at = [html.find(">" + w + "</button>") for w in words]
    return all(a >= 0 for a in at) and at == sorted(at)


class TestTheButtonsPerState:
    def test_msi_as_the_director_saw_it(self, ui):
        assert _order(ui["decision"], "Restart", "Shut down", "Open Decisions", "Uninstall") and ">Start</button>" not in ui["decision"]
        assert _order(ui["llama"], "Restart", "Shut down", "Show", "Uninstall")
        assert _order(ui["voice"], "Start", "Uninstall") and ">Shut down</button>" not in ui["voice"]

    def test_a_running_voice_gets_restart_and_shut_down(self, ui):
        assert _order(ui["voiceOn"], "Restart", "Shut down", "Uninstall") and ">Start</button>" not in ui["voiceOn"]

    def test_a_stopped_decision_model_gets_start_and_a_copy_left_running_also_shut_down(self, ui):
        assert _order(ui["decisionOff"], "Start", "Open Decisions") and ">Shut down</button>" not in ui["decisionOff"]
        assert _order(ui["decisionLeft"], "Start", "Shut down", "Open Decisions")

    def test_running_but_not_the_one_in_use_says_so_with_shut_down(self, ui):
        assert "still running, not in use" in ui["decisionNotInUse"] and _order(ui["decisionNotInUse"], "Shut down", "Open Decisions")
        assert ">Restart</button>" not in ui["decisionNotInUse"]

    def test_an_engine_with_nothing_loaded_has_no_start_until_shut_down_unloaded_something(self, ui):
        assert ">Start</button>" not in ui["llamaOff"] and ">Shut down</button>" not in ui["llamaOff"] and ">Show</button>" in ui["llamaOff"]
        assert _order(ui["llamaAfterStop"], "Start", "Show")

    def test_other_programs_get_both_too(self, ui):
        assert _order(ui["ollama"], "Restart", "Shut down")

    def test_while_shut_down_runs_its_button_says_so_and_nothing_can_be_pressed(self, ui):
        h = ui["decisionBusy"]
        assert "Shutting down..." in h and 'disabled>Restart</button>' in h and "opSvcPower(" not in h

    def test_the_decisions_tab_row(self, ui):
        assert "&#39;stop&#39;" in ui["dcPowerLeft"].replace("'", "&#39;") and ">Start</button>" in ui["dcPowerLeft"]
        assert ">Restart</button>" in ui["dcPowerReady"] and ">Shut down</button>" in ui["dcPowerReady"]

    def test_each_press_goes_to_that_services_own_call(self, ui):
        p = ui["posts"]
        assert p and not ui["errs"], ui["errs"]
        assert p[0] == ["/config/decisions/stop", {"pc": "MSI"}]
        assert p[1] == ["/config/voice/pc/restart", {"id": "MSI"}]
        assert p[2] == ["/config/other-pcs/courier/action", {"id": "MSI", "program": "llamacpp", "action": "unload", "model": "gemma"}]
        assert p[3] == ["/config/other-pcs/courier/action", {"id": "MSI", "program": "llamacpp", "action": "load", "model": "gemma"}], "Start loads what Shut down unloaded"
        assert len(p) == 4


def _sleeper():
    return subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])


def _copy(proc, owner_pid=None):
    owner_pid = owner_pid or os.getpid()
    return {"pid": proc.pid, "token": de._process_token(proc.pid), "owner": owner_pid, "ownerToken": de._process_token(owner_pid)}


@pytest.mark.asyncio
class TestShutDownEndsEveryCopy:
    async def test_a_duplicate_on_record_goes_with_the_one_it_holds(self, tmp_path, monkeypatch):
        engine, _, _ = await installed_engine(tmp_path)
        dup = _sleeper()
        try:
            d = json.loads(engine.pid_file.read_text())
            d["copies"].insert(0, _copy(dup))                  # the copy MSI was running twice
            engine.pid_file.write_text(json.dumps(d))
            killed = []
            real_kill = de.kill_tree_sync
            monkeypatch.setattr(de, "_pid_is_llama_server", lambda pid: True)
            monkeypatch.setattr(de, "kill_tree_sync", lambda pid: (killed.append(pid), real_kill(pid)))
            own = engine.proc.pid
            await engine.stop()
            assert dup.pid in killed and own in killed and engine.proc is None and engine.status()["state"] == "stopped"
            assert not engine.pid_file.exists(), "nothing left on record"
            assert any(f"Stopped another copy of the decision engine (process ID {dup.pid})" in l for l in engine.log_tail().splitlines())
        finally:
            dup.kill()
            dup.wait()
            await engine.close()

    async def test_a_start_keeps_a_copy_still_running_on_record_until_it_is_stopped(self, tmp_path):
        engine, _, _ = await installed_engine(tmp_path)
        try:
            d = json.loads(engine.pid_file.read_text())
            assert d["engine"] == engine.proc.pid and [c["pid"] for c in d["copies"]] == [engine.proc.pid]
        finally:
            await engine.close()

    async def test_only_recorded_ids_and_never_another_running_owners_copy(self, tmp_path, monkeypatch):
        engine, _, _ = make_engine(tmp_path)
        engine.folder.mkdir(parents=True)
        mine, theirs, owner = _sleeper(), _sleeper(), _sleeper()
        try:
            engine.pid_file.write_text(json.dumps({"engine": mine.pid, "owner": os.getpid(), "token": de._process_token(os.getpid()),
                                                   "copies": [_copy(theirs, owner.pid), _copy(mine)]}))
            killed = []
            monkeypatch.setattr(de, "_pid_is_llama_server", lambda pid: True)
            monkeypatch.setattr(de, "kill_tree_sync", lambda pid: killed.append(pid))
            assert engine.stop_other_copies() == 1 and killed == [mine.pid]
            assert [c["pid"] for c in json.loads(engine.pid_file.read_text())["copies"]] == [theirs.pid]
        finally:
            for p in (mine, theirs, owner):
                p.kill()
                p.wait()
