"""A "Courier needs update" line takes the player to what fixes it, and an up-to-date Courier is never told it is the wrong one (2026-12-07, a tester's first Breeze setup on a second PC)."""
import json
import subprocess
from types import SimpleNamespace

import pytest

import courier as cr
import courier_update_sender as cus
import other_pcs_ui
import overview_ui
import voice_engine as ve
import voice_remote as vr
from tests.test_courier_update_sender import FakeRemote, FakeRemotes, package, sender  # noqa: F401  (`package` is a fixture)
from tests.test_voice_steps import needs_node

BREEZE = ve.VOICE_MODELS["breeze"]


def main_device(take, said):
    """This MultiProxy with its own Breeze set to `take`, and a log that collects."""
    engine = SimpleNamespace(builds=ve.BUILDS, catalog=ve.VOICE_MODELS, model_key="breeze", model=BREEZE.with_take(take).file)
    return vr.VoiceRemote(None, engine, None, lambda: None, lambda: "main", said.append)


def asks(files):
    return {"files": [{"name": f.name, "size": f.size, "sha256": f.sha256, "have": True} for f in files]}


@pytest.mark.asyncio
@pytest.mark.parametrize("here", [t.key for t in BREEZE.takes])
@pytest.mark.parametrize("there", [t.key for t in BREEZE.takes])
async def test_this_devices_own_breeze_choice_never_fails_another_devices_file_check(here, there):
    build = next(iter(ve.BUILDS.values()))
    files = list(build.files) + [BREEZE.with_take(there).file] + list(BREEZE.extra_files())
    await main_device(here, [])._get_files_over(SimpleNamespace(id="msi", label="MSI", report={}), vr.RemoteInstall("msi", "gaming-pc", "breeze"), asks(files))


def test_the_facts_say_what_would_fix_a_device(package):
    s, need = sender(FakeRemotes(), package), cr.COURIER_BUILD
    assert s.facts(FakeRemote("MSI", build=need - 1)) == {"state": "update", "carried": need + 1, "need": need}
    assert s.facts(FakeRemote("MSI", build=need))["state"] == "update"          # (the carried update is one build on)
    assert s.facts(FakeRemote("MSI", build=need, update=False))["state"] == "same"
    assert s.facts(FakeRemote("MSI", build=need + 1))["state"] == "newer"
    assert s.facts(FakeRemote("MSI", build=need - 1, update=False))["state"] == "other"
    r = FakeRemote("MSI", build=need - 1)
    job = cus.UpdateJob(r.id, r.label, need - 1, need + 1)
    s.jobs[r.id] = job
    assert s.facts(r)["state"] == "updating"
    job.state, job.task = "busy", SimpleNamespace(done=lambda: False)
    assert s.facts(r)["state"] == "waiting"


@pytest.mark.asyncio
@pytest.mark.parametrize("state,line", [
    ("update", vr.SETUP_OLD), ("updating", vr.SETUP_UPDATING), ("waiting", vr.SETUP_WAITING), ("newer", vr.SETUP_NEWER), ("same", vr.SETUP_SAME), ("other", vr.SETUP_OTHER)])
async def test_a_refused_setup_says_the_right_line_and_logs_why(state, line):
    said = []
    remote = main_device("standard", said)
    remote.update_facts = lambda r: {"state": state, "carried": 49, "need": 48}
    other = ve.FileSpec(BREEZE.file.name, "http://unused.invalid/x", 5, "0" * 64)
    with pytest.raises(ve.VoiceEngineError) as e:
        await remote._get_files_over(SimpleNamespace(id="msi", label="MSI", report={"courier": {"build": 47}}), vr.RemoteInstall("msi", "gaming-pc", "breeze"), asks([other]))
    assert e.value.message == line.format(device="MSI")
    [log] = said
    assert "MSI" in log and BREEZE.file.name in log and "size 5" in log and f"size {BREEZE.file.size}" in log
    assert "Device Courier build 47, update carried here 49, this MultiProxy's Courier 48" in log


# ---- the page ----
def block(js, start, end):
    return js[js.index(start):js.index(end)]


def page(device, line="'Courier needs update · Courier on `MSI` needs an update.'", pkg=49, test_build=False, opts="{}"):
    """The real update and link code under Node, for one device: the warning line, and where a click on its link goes."""
    uc = block(other_pcs_ui.OTHER_PCS_JS, "// ---- Update Courier (", "// The services running (or ready)")
    info = {"package": {"ok": pkg is not None, "build": pkg}, "need": 48, "testBuild": test_build, "devices": {"msi": {"name": "MSI", "reported": True, **device}}}
    script = """
const esc = s => String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
const jsq = s => String(s);
const went = [];
let opOpen = { code: false }, opState = null;
function showMainTab(t) { went.push(t); }
function opRender() {}
let ovUpOpen = null;
const ovUpAnchor = id => null, ovUpToggle = id => went.push('updates pop-up ' + id);
globalThis.document = { getElementById: () => null, querySelector: sel => ({ offsetParent: 1, scrollIntoView: () => went.push(sel) }) };
%s
ucInfo = %s; ucAt = Date.now();
const html = mpWarn(%s, %s);
ucGoFix('msi');
setTimeout(() => { console.log(JSON.stringify({ html, went, code: opOpen.code })); process.exit(0); }, 800);
""" % (uc, json.dumps(info), line, opts)
    res = subprocess.run(["node", "-"], input=script, capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert res.returncode == 0, res.stderr
    return json.loads(res.stdout)


OLDER = {"build": 47, "canUpdate": True, "online": True, "job": None}


@needs_node
@pytest.mark.parametrize("lead", ["Courier needs update", "Courier version mismatch"])
def test_when_update_courier_works_the_link_goes_to_that_devices_row(lead):
    out = page(OLDER, line=f"'{lead} · Update Courier on `MSI`.'")
    assert "Jump to Update Courier" in out["html"] and 'class="mp-wl-after"' in out["html"]
    assert out["went"] == ["overview", '#ovMachinesCard tr[data-pc="msi"]', "updates pop-up msi"]


@needs_node
def test_when_it_does_not_the_link_goes_to_the_courier_download():
    out = page({**OLDER, "canUpdate": False})
    assert "Jump to Courier download" in out["html"] and "Update Courier</a>" not in out["html"]
    assert out["went"] == ["other", "#opCourierDl"] and out["code"] is True


@needs_node
def test_an_update_under_way_is_linked_too():
    out = page({**OLDER, "job": {"state": "busy"}}, line="'Courier update waiting · `MSI` is busy.'")
    assert "Jump to Update Courier" in out["html"]


@needs_node
@pytest.mark.parametrize("device,kw", [
    ({**OLDER, "build": 48}, {"pkg": 48}),                              # already on this MultiProxy's Courier
    ({**OLDER, "build": 50}, {}),                                       # newer
    ({**OLDER, "online": False}, {}),                                   # not answering
    (OLDER, {"pkg": None, "test_build": True}),                         # a test build with no update file: the public download is older than what it needs
])
def test_nothing_that_cannot_fix_it_is_linked(device, kw):
    out = page(device, **kw)
    assert "Jump to" not in out["html"] and out["went"] == []


@needs_node
def test_a_line_with_its_own_button_and_any_other_warning_get_no_link():
    assert "uc-fix" not in page(OLDER, opts="{ after: '<button>Update Courier</button>' }")["html"]
    assert "uc-fix" not in page(OLDER, line="'Low graphics memory · Close something.'")["html"]


def test_the_two_places_the_links_land_are_there():
    assert 'data-pc="' in overview_ui.JS and 'id="opCourierDl"' in other_pcs_ui.OTHER_PCS_JS
