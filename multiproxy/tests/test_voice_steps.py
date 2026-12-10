"""The Voice tab's setup is three steps in one row: Setup, Download, Install (2026-10-03, voice-setup-steps-mockup.html, revision 3).

The page's script runs under Node with a stand-in page (like the Settings and Other devices screens); each state is drawn from a fake overview.
"""
import json
import os
import re
import shutil
import subprocess
import tempfile

import pytest

import voice_ui

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node isn't installed")

HARNESS = r"""
const els = {}; const posts = [];
const el = id => els[id] || (els[id] = { id, innerHTML: '', style: {}, dataset: {}, focus() {}, closest() { return null; } });
global.document = { getElementById: el, activeElement: null, hidden: false, addEventListener() {}, querySelector() { return null; }, body: {} };
global.window = { addEventListener() {} };
global.location = { hash: '', pathname: '/', search: '' };
global.history = { replaceState() {} };
global.navigator = { clipboard: { writeText() {} } };
global.Audio = function () {};
global.esc = s => String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
global.jsq = s => String(s).replace(/\\/g, '\\\\').replace(/'/g, "\\'");
global.opDot = (cls, title) => '<span class="op-dot ' + cls + '"></span>';
global.opShortCard = n => n;
global.shBox = (id, html) => '';
global.showMainTab = () => {};
global.lmPost = async (url, body) => { posts.push([url, body || null]); return {}; };
global.fetch = async url => ({ ok: true, json: async () => OV });
"""

CARD = {"name": "NVIDIA GeForce RTX 4060", "memoryGb": 8}


def overview(**kw):
    o = {"location": "this", "status": {"state": "stopped", "label": "Not installed"},
         "pcs": [{"id": "msi", "online": True, "gpu": CARD, "ramGb": 16, "voice": {"installed": False, "state": "not_installed"}, "hasVoice": True, "licenseOk": False, "job": None}],
         "thisPc": {"licenseOk": False, "gpu": CARD, "ramGb": 32, "autostart": False},
         "thisEngine": {"installed": False, "state": "not_installed", "label": "Not installed", "install": None},
         "address": "http://192.168.0.5:8000", "licenseUrl": "https://example.test/license", "licenseVersion": "1", "modelBytes": 5095354048,
         "downloads": {"files": [], "totalBytes": 0, "partials": []}, "downloadsFolder": "G:\\Local Models\\voice\\downloads", "moveOffer": None,
         "tagsSwitchedOn": False, "uninstallFreesBytes": 0}
    o.update(kw)
    # what the overview always carries since the voice models (Higgs, Qwen3-TTS, Chatterbox): the picker's rows and each license by model
    o.setdefault("model", "higgs")
    o.setdefault("models", [{"key": k, "name": n + " voice", "label": n, "oneLine": "One line.", "sizeBytes": 5095354048, "licenseWho": w, "licenseUrl": "https://example.test/license",
                             "licenseNote": "", "licenseVersion": "1"} for k, n, w in (("higgs", "Higgs", "Boson AI"), ("qwen3tts", "Qwen3-TTS", "Qwen team (Alibaba)"), ("chatterbox", "Chatterbox", "Resemble AI"))])
    t = o["thisPc"]
    t.setdefault("licenses", {"higgs": bool(t.get("licenseOk")), "qwen3tts": False, "chatterbox": False})
    t.setdefault("installedModels", ["higgs"] if o["thisEngine"].get("installed") else [])
    for p in o["pcs"]:
        p.setdefault("licenses", dict(t["licenses"]))
    return o


def run(ov, tail):
    src = HARNESS + "function ucInline() { return { text: '', btn: '' }; }          // (the Other devices tab's help, a different script of the same page)\n" + f"const OV = {json.dumps(ov)};\n" + voice_ui.VOICE_JS + "\n" + (
        "vcOv = OV; vcFit['this|higgs'] = { fit: { verdict: 'ok' }, error: '', at: Date.now() + 1e9 }; vcFit['msi|higgs'] = { fit: { verdict: 'ok' }, error: '', at: Date.now() + 1e9 };\n"
        "(async () => { " + tail + "; console.log(JSON.stringify({ html: el('vcBody').innerHTML, posts })); })();")
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(src)
        path = f.name
    try:
        out = subprocess.run([NODE, path], capture_output=True, timeout=30)
    finally:
        os.unlink(path)
    assert out.returncode == 0, out.stderr.decode("utf-8", "replace")
    return json.loads(out.stdout.decode("utf-8"))


def plain(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h)).replace("&#39;", "'")


KEPT = "MultiProxy keeps downloads on this PC so it can send them to your other devices."


def row(h, k="this"):
    """One device's row (open or closed)."""
    rest = h[h.index(f'id="vcDev-{k}"'):]
    end = re.search(r'<div class="vc-dv(?: open)?" id=|<div class="vc-dvfoot|<div class="card', rest)
    return rest[:end.start()] if end else rest


def steps(h):
    return [x.strip() for x in re.findall(r'<button class="vc-st((?: \w+)*)"', h)]


@needs_node
def test_setup_is_the_first_step_with_the_dropdown_the_license_and_next_disabled_until_ticked():
    h = run(overview(), "vcRender()")["html"]
    t = plain(h)
    assert [re.search(r"<b>(\w+)</b>", s).group(1) for s in re.findall(r'<button class="vc-st.*?</button>', h)] == ["Setup", "Download", "Install"]
    assert steps(h) == ["now", "", ""]
    for words in ("Voice on this device", "I have read and agree to the Boson AI license", "You only need to agree once per voice, and it covers every PC you install Higgs on.", "Next: Download"):
        assert words in t, words
    assert 'id="vcNext-this" data-gate="1" disabled' in h
    assert KEPT in t and "G:\\Local Models\\voice\\downloads" in t and "Open folder" in t


@needs_node
def test_a_license_already_accepted_shows_a_plain_accepted_line_for_that_voice_and_next_is_open():
    h = run(overview(thisPc={"licenseOk": True, "gpu": CARD, "ramGb": 32}), "vcRender()")["html"]
    t = plain(h)
    assert "You accepted the Boson AI license for Higgs." in t and "vcTickBox" not in h and "Asked once" not in t
    assert "disabled" not in h.split('id="vcNext-this"')[1].split(">")[0]


@needs_node
def test_ticking_one_voice_never_ticks_another_and_the_box_can_be_unticked():
    h = run(overview(), "vcTick.higgs = true; vcChooseModel('qwen3tts'); vcRender()")["html"]
    assert "checked" not in h.split('id="vcTickBox-this"')[1].split("onchange")[0] and "Qwen team (Alibaba) license" in plain(h)
    assert "disabled" in h.split('id="vcNext-this"')[1].split(">")[0]
    h = run(overview(), "vcTick.higgs = true; vcRender()")["html"]
    assert "checked" in h.split('id="vcTickBox-this"')[1].split("onchange")[0] and "disabled" not in h.split('id="vcTickBox-this"')[1].split("onchange")[0]
    r = run(overview(), "vcTick.higgs = false; await vcNext('this')")
    assert r["posts"] == []


@needs_node
def test_a_device_that_has_no_acceptance_does_not_block_a_ticked_box():
    ov = overview(thisPc={"licenseOk": True, "gpu": CARD, "ramGb": 32})
    ov["pcs"][0]["licenses"] = {"higgs": False, "qwen3tts": False, "chatterbox": False}
    r = run(ov, "vcPick = 'msi'; await vcNext('msi')")
    assert [p[0] for p in r["posts"]] == ["/config/voice/pc/install"]


@needs_node
def test_download_running_shows_one_bar_with_the_percent_beside_it_pause_cancel_and_the_stored_locally_block():
    inst = {"state": "running", "step": "model", "done": 2000000000 + 1000000000, "total": 6000000000}
    h = run(overview(thisEngine={"installed": False, "state": "installing", "label": "Installing", "install": inst}), "vcRender()")["html"]
    t = plain(h)
    assert steps(h) == ["done", "done now", ""] or steps(h) == ["done", "now", ""]
    assert "Higgs voice model (4.7 GB)" in t and "of 4.7 GB" in t
    assert 'class="vc-barrow"' in h and re.search(r'class="vc-pct">\d+%<', h)
    assert "Pause" in t and "Cancel" in t and "You can leave this page. It keeps going and moves on to Install by itself." in t
    assert KEPT in t


@needs_node
def test_install_running_on_another_pc_says_copying_with_one_bar_and_the_stored_locally_block_is_gone():
    job = {"state": "running", "stage": "copying", "done": 72, "total": 100, "speed_bps": 1000, "message": ""}
    pcs = overview()["pcs"]
    pcs[0]["job"] = job
    h = row(run(overview(pcs=pcs), "vcRender()")["html"], "msi")          # (an install under way opens its device's row)
    t = plain(h)
    assert "Copying from this device to msi…" in t and "72%" in t
    assert steps(h) == ["done", "done", "now"]
    assert KEPT not in t and "Open folder" not in t


@needs_node
def test_install_on_this_pc_is_a_plain_working_line_and_asks_nothing_about_starting():
    inst = {"state": "running", "step": "warmup", "done": 1, "total": 1}
    t = plain(run(overview(thisEngine={"installed": True, "state": "getting_ready", "label": "Getting ready", "install": inst}), "vcRender()")["html"])
    assert "Installing on this device..." in t and KEPT not in t and "Getting ready." not in t


@needs_node
def test_done_names_the_pc_and_gives_the_address_with_a_copy_icon_and_no_stored_locally_block():
    pcs = overview()["pcs"]
    pcs[0]["job"] = {"state": "running", "stage": "installing", "done": 0, "total": 0, "speed_bps": 0, "message": ""}
    ov = overview(pcs=pcs)
    # watch it run, then finish (the report now says installed)
    done_pcs = overview()["pcs"]
    done_pcs[0]["voice"] = {"installed": True, "state": "ready", "label": "Ready", "ready": True}
    tail = "vcPick = 'msi'; vcRender(); vcOv = %s; vcFit['msi|higgs'] = { fit: { verdict: 'ok' }, error: '', at: Date.now() + 1e9 }; vcRender()" % json.dumps(overview(pcs=done_pcs, location="msi"))
    h = run(ov, tail)["html"]
    t = plain(h)
    assert "is set up to run" not in t and "is set up on this device" not in t, "the state is said once, in the status row"
    tight = re.sub(r" ([.,])", r"\1", t)             # (the tags between words leave a space before a full stop in `plain`)
    assert "How to connect SkyrimNet" in t and "Paste the address above into Endpoint and check that tts.model says higgs." in tight and "Press Save, then Test Voice." in tight and "http://192.168.0.5:8000" in t
    assert 'class="mp-copyi"' in h and "<svg" in h and "Copy</button>" not in h
    assert '<details class="mp-card vc-fold mp-fold">' in h, "ready: the steps are folded"
    card = row(h, "msi")          # the page that watched the install shows the installed card at once, as a reloaded one does
    assert steps(card) == [] and "Voice on this device" in plain(card) and KEPT not in plain(card)


@needs_node
def test_a_died_card_shows_the_servers_words_with_bold_and_code_and_the_settings_line_fits_the_voice():
    higgs_fields, openai_fields = ("Higgs", "tts.model", "Enable Audio Tags"), ("OpenAI-Compatible", "Service", "Self-hosted", "API Key")
    for model, name, tags in (("higgs", "Higgs voice", True), ("chatterbox", "Chatterbox voice", False), ("qwen3tts", "Qwen3-TTS voice", False)):
        eng = {"installed": True, "state": "died", "label": "Stopped", "install": None, "model": model, "modelName": name,
               "detail": f"{name} couldn't start with this setup. Open **Log** to see why. Folder `C:\\x`."}
        t = plain(run(overview(thisEngine=eng, model=model), "vcRender()")["html"])
        assert "couldn't start with this setup. Open Log to see why." in t and "ntivirus" not in t
        t = re.sub(r" ([.,])", r"\1", t)
        # the line follows the installed voice, and names only fields that exist on the SkyrimNet tab it names
        assert ("Set TTS Engine to Higgs, then open the Higgs tab." in t) == tags and ("Turn Enable Audio Tags on." in t) == tags and ("tts.model" in t) == tags
        openai = ["Set TTS Engine to OpenAI-Compatible, then open the OpenAI-Compatible tab.", "Set Service to Self-hosted and paste the address above into Endpoint.", "Type multiproxy into Model and leave API Key empty."]
        assert all((s in t) == (not tags) for s in openai) and ("Enable Audio Tags" in t) == tags
        assert ("Type " + model + " into Model") not in t, "the voice's own name is never the Model to type"
        assert "Press Save, then Test Voice." in t and "still uses this setting" not in t


@needs_node
def test_a_failed_check_names_the_file_and_offers_download_it_again_and_cancel_never_a_silent_redownload():
    pcs = overview()["pcs"]
    pcs[0]["job"] = {"state": "error", "stage": "copying", "done": 100, "total": 100, "speed_bps": 0, "message": "", "error": "x", "badFile": "higgs-audio-v3-tts-4b-q8_0.gguf"}
    h = row(run(overview(pcs=pcs), "vcRender()")["html"], "msi")
    t = plain(h)
    assert "Download failed safety check · higgs-audio-v3-tts-4b-q8_0.gguf doesn't match the official release and may be damaged." in t
    assert "Download it again" in t and "Cancel" in t and 'class="mp-wl-v">higgs-audio-v3-tts-4b-q8_0.gguf<' in h
    assert KEPT not in t
    r = run(overview(pcs=pcs), "vcPick = 'msi'; await vcRedownload('msi', 'higgs-audio-v3-tts-4b-q8_0.gguf')")
    assert ["/config/voice/redownload", {"pc": "msi", "file": "higgs-audio-v3-tts-4b-q8_0.gguf"}] in r["posts"]


@needs_node
def test_the_license_is_posted_once_for_this_pc_and_the_courier_is_never_asked_separately_and_there_is_no_source():
    r = run(overview(), "vcPick = 'msi'; vcTick.higgs = true; await vcNext('msi')")
    assert [p[0] for p in r["posts"]] == ["/config/voice/license", "/config/voice/pc/install"] and r["posts"][0][1] == {"model": "higgs"} and r["posts"][1][1] == {"id": "msi", "model": "higgs"}
    r = run(overview(thisPc={"licenseOk": True, "gpu": CARD, "ramGb": 32}), "vcPick = 'msi'; await vcNext('msi')")
    assert [p[0] for p in r["posts"]] == ["/config/voice/pc/install"]
    r = run(overview(), "await vcNext('this')")
    assert r["posts"] == [], "nothing happens until the box is ticked"


def test_the_old_flow_is_gone_from_the_script():
    js = voice_ui.VOICE_JS
    for gone in ("vcSource", "Download on that device", "Get the files:", "Download and install", "Before you install Higgs", "vcAcceptAndInstall"):
        assert gone not in js, gone
    for new in ("Next: Download", "Copying from this device to ", "Download failed safety check · ", "Download it again", "is set up to run ' + esc(i.modelName) + '.", "esc(i.modelName) + ' is set up on this device."):
        assert new in js, new


# ---- choosing another voice or device: the screen follows at once, and goes back when it did not work (2026-10-06) ----------------------------------------------------
def switch_overview(model="higgs", **kw):
    o = overview(thisEngine={"installed": True, "state": "stopped", "label": "Stopped", "install": None, "model": model},
                 thisPc={"licenseOk": True, "gpu": CARD, "ramGb": 32, "autostart": False, "installedModels": ["higgs", "chatterbox"], "licenses": {"higgs": True, "qwen3tts": False, "chatterbox": True}},
                 model=model, **kw)
    for m in o["models"]:
        m["oneLine"] = f"The line of {m['label']}."
    return o


def run_with(ov, tail, patch=None, after=None):
    """Like run(), but the page's own source can be patched (a shorter wait) and `after` is a second overview the page gets once it asks again."""
    js = voice_ui.VOICE_JS if patch is None else voice_ui.VOICE_JS.replace(*patch)
    src = HARNESS + f"let OV = {json.dumps(ov)}; const OV2 = {json.dumps(after or ov)};\n" + js + "\n" + (
        "vcLoadClips = async () => {}; vcClips = { pc: 'this', clips: [], voices: [] }; vcOv = OV; for (const k of ['this|higgs', 'this|chatterbox', 'msi|higgs']) vcFit[k] = { fit: { verdict: 'ok' }, error: '', at: Date.now() + 1e9 };\n"
        "(async () => { " + tail + "; console.log(JSON.stringify({ html: el('vcBody').innerHTML, posts })); })();")
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(src)
        path = f.name
    try:
        out = subprocess.run([NODE, path], capture_output=True, timeout=30)
    finally:
        os.unlink(path)
    assert out.returncode == 0, out.stderr.decode("utf-8", "replace")
    return json.loads(out.stdout.decode("utf-8"))


def selected(h, sel_id):
    block = h.split(f'id="{sel_id}"')[1].split("</select>")[0]
    return re.search(r'<option value="([^"]+)" selected', block).group(1)


@needs_node
def test_choosing_another_voice_changes_the_line_and_says_switching_before_the_device_answers():
    tail = ("global.lmPost = () => new Promise(() => {}); vcChooseModel('chatterbox'); await new Promise(r => setTimeout(r, 20))")
    h = run_with(switch_overview(), tail)["html"]
    t = plain(h)
    assert selected(h, "vcSelModel-this") == "chatterbox" and "The line of Chatterbox." in t and "The line of Higgs." not in t
    assert "Switching to Chatterbox voice…" in t


@needs_node
def test_a_slow_answer_settles_the_card_when_it_comes():
    tail = ("let done; global.lmPost = () => new Promise(r => { done = r; }); vcChooseModel('chatterbox'); await new Promise(r => setTimeout(r, 20));\n"
            "global.fetch = async () => ({ ok: true, json: async () => OV2 }); done({}); await new Promise(r => setTimeout(r, 50))")
    r = run_with(switch_overview(), tail, after=switch_overview(model="chatterbox"))
    t = plain(r["html"])
    assert "Switching" not in t and "Couldn't switch" not in t and r["posts"] == []
    assert 'class="vc-dvh' in r["html"]          # (the card is drawn again; this used to look for "chatterbox", which only the voices hint line named)


@needs_node
def test_a_failed_switch_puts_the_box_and_the_line_back_with_one_warning():
    tail = ("global.lmPost = async () => { throw new Error('The device said no.'); }; vcChooseModel('chatterbox'); await new Promise(r => setTimeout(r, 80))")
    h = run_with(switch_overview(), tail)["html"]
    t = plain(h)
    assert "The line of Higgs." in t or 'id="vcSelModel-this"' not in h
    if 'id="vcSelModel-this"' in h:
        assert selected(h, "vcSelModel-this") == "higgs"
    assert "Couldn't switch voice · Couldn't switch to Chatterbox voice on this device (The device said no). Still using Higgs voice." in t.replace(" .", ".")
    # (the Speech to text card, a separate card on the same page, has its own warning when no xAI key is saved: only the voice card's block is counted here)
    marker = '<div class="card" id="vcSttCard">'
    voice_card = h.split(marker)[0] if marker in h else h
    assert "Switching" not in t and voice_card.count("vc-warn") == 1
    assert "Still using Higgs voice." in plain(voice_card).replace(" .", "."), "the warning is the voice card's own"


@needs_node
def test_a_device_that_does_not_answer_in_time_is_given_up_on_and_the_old_voice_stays():
    tail = ("global.lmPost = () => new Promise(() => {}); vcChooseModel('chatterbox'); await new Promise(r => setTimeout(r, 300))")
    r = run_with(switch_overview(), tail, patch=("const VC_SWITCH_LIMIT_MS = 20000;", "const VC_SWITCH_LIMIT_MS = 50;"))
    t = plain(r["html"])
    assert "Couldn't switch voice · Couldn't switch to Chatterbox voice on this device (This device didn't answer in time). Still using Higgs voice." in r["html"] and "Switching" not in t          # (the line's hover holds the whole sentence; on screen the names are chips)
    assert '<b class="mp-wl-lead">Couldn\'t switch voice</b>' in r["html"]


@needs_node
def test_make_primary_says_switching_at_once_and_stays_where_it_was_when_it_fails():
    ov = switch_overview(pcs=[{"id": "msi", "name": "MSI", "online": True, "gpu": CARD, "ramGb": 16, "hasVoice": True, "licenseOk": True, "job": None,
                               "voice": {"installed": True, "state": "stopped", "label": "Stopped", "model": "higgs", "installedModels": ["higgs"]}}])
    pending = run_with(ov, "global.lmPost = () => new Promise(() => {}); vcMoveTo('msi'); await new Promise(r => setTimeout(r, 20))")["html"]
    assert "Switching to MSI…" in plain(row(pending, "msi"))
    failed = run_with(ov, "global.lmPost = async () => { throw new Error('No luck.'); }; vcMoveTo('msi'); await new Promise(r => setTimeout(r, 80))")["html"]
    t = plain(row(failed, "msi"))
    assert "Couldn't move voice · Couldn't move voice to MSI (No luck). Still on this device." in t.replace(" .", ".") and "Switching" not in t
    assert "Primary" in plain(row(failed)) and "Primary" not in plain(row(failed, "msi"))


@needs_node
def test_a_drop_down_that_still_has_the_focus_does_not_hold_back_the_new_line():
    ov = overview()          # nothing installed yet: picking another voice only changes the card, no call to the device
    for m in ov["models"]:
        m["oneLine"] = f"The line of {m['label']}."
    tail = ("document.activeElement = { id: 'vcSelModel-this', blur() { document.activeElement = null; } }; vcChooseModel('chatterbox'); await new Promise(r => setTimeout(r, 20))")
    h = run_with(ov, tail)["html"]
    assert selected(h, "vcSelModel-this") == "chatterbox" and "The line of Chatterbox." in plain(h) and "The line of Higgs." not in plain(h)


# ---- a device whose Courier cannot run the chosen voice (2026-10-06) ----------------------------------------------------------------------------------------------
def older_courier_overview(**kw):
    ov = overview(**kw)
    for p in ov["pcs"]:
        p["name"] = "MSI"
        p["supportedModels"] = ["higgs"]
        p["courierOlder"] = True
    return ov


@needs_node
def test_a_device_that_cannot_run_the_chosen_voice_says_so_and_next_download_stays_off():
    tail = "vcPick = 'msi'; vcModelPick.msi = 'chatterbox'; vcFit['msi|chatterbox'] = { fit: { verdict: 'ok' }, error: '', at: Date.now() + 1e9 }; vcRender()"
    h = run(older_courier_overview(), tail)["html"]
    t = plain(h)
    assert "Courier on MSI needs an update." in t
    assert re.search(r'id="vcNext-msi"[^>]*disabled', h)


@needs_node
def test_the_same_device_is_fine_for_higgs():
    tail = "vcPick = 'msi'; vcRender()"
    h = run(older_courier_overview(), tail)["html"]
    t = plain(h)
    assert "needs an update" not in t and "MSI · NVIDIA GeForce RTX 4060, 8 GB" in t


@needs_node
def test_a_current_courier_is_not_tagged_for_any_voice():
    ov = overview()
    for p in ov["pcs"]:
        p["supportedModels"] = ["higgs", "qwen3tts", "chatterbox"]
    h = run(ov, "vcPick = 'msi'; vcModelPick.msi = 'chatterbox'; vcFit['msi|chatterbox'] = { fit: { verdict: 'ok' }, error: '', at: Date.now() + 1e9 }; vcRender()")["html"]
    assert "needs an update" not in plain(h)


# ---- the Test button on the voice row (2026-10-06) ---------------------------------------------------------------------------------------------------------------
def _running(state):
    o = switch_overview()
    o["thisEngine"].update({"state": state, "ready": state == "ready", "label": "Ready" if state == "ready" else "Stopped"})
    o["status"] = {"state": state, "label": "Ready" if state == "ready" else "Stopped", "ready": state == "ready"}
    return o


STUBS = ("global.URL = { createObjectURL: () => 'blob:test', revokeObjectURL() {} }; const played = []; "
         "global.Audio = function (u) { this.url = u; this.pause = () => {}; this.play = async () => { played.push(u); }; };\n")


@needs_node
def test_the_test_button_is_on_the_row_only_while_the_voice_is_running():
    assert ">Test<" in run_with(_running("ready"), "vcRender()")["html"]
    assert ">Test<" not in run_with(_running("stopped"), "vcRender()")["html"]


@needs_node
def test_while_the_line_is_being_made_the_row_says_so_quietly_and_the_button_waits():
    tail = ("vcClips = { pc: 'this', clips: [{ voice: 'serana', source: 'yours', supported: true }] };\n"
            "global.fetch = () => new Promise(() => {});\n"
            "vcTestRun(); await new Promise(r => setTimeout(r, 20));")
    h = run_with(_running("ready"), tail)["html"]
    # The button itself says "Testing"; no extra line (it made the page jump, director 2026-12-02).
    assert "Making a line" not in plain(h) and re.search(r"<button disabled onclick=\"vcTestRun\('this'\)\">Testing</button>", h)


@needs_node
def test_a_good_test_plays_in_the_page():
    tail = (STUBS + "vcClips = { pc: 'this', clips: [{ voice: 'serana', source: 'yours', supported: true }] };\n"
            "global.fetch = async () => ({ ok: true, headers: { get: () => 'audio/wav' }, blob: async () => ({}) });\n"
            "await vcTestRun(); posts.push(['played', played.slice()]);")
    r = run_with(_running("ready"), tail)
    assert ["played", ["blob:test"]] in r["posts"], "the sound was handed to the page's player"
    assert "Making a line" not in r["html"] and "vc-warn" not in r["html"].split("vc-sub")[0], "when it works nothing more is said"


@needs_node
def test_a_failed_test_shows_one_plain_sentence_and_nothing_raw():
    tail = ("vcClips = { pc: 'this', clips: [{ voice: 'serana', source: 'yours', supported: true }] };\n"
            "global.fetch = async () => ({ ok: false, headers: { get: () => 'application/json' }, json: async () => ({ detail: \"Voice test failed · The voice couldn't speak a line. Click **Log** to see why.\" }) });\n"
            "await vcTestRun();")
    t = plain(run_with(_running("ready"), tail)["html"])
    assert "Voice test failed · The voice couldn't speak a line. Click Log to see why." in t and "{" not in t.split("Voice clips")[0]
    tail2 = tail.replace("json: async () => ({ detail: \"Voice test failed · The voice couldn't speak a line. Click **Log** to see why.\" })", "json: async () => { throw new Error('x'); }")
    assert "Voice test failed · The voice couldn't speak a line. Click Log to see why." in plain(run_with(_running("ready"), tail2)["html"])


@needs_node
def test_no_clip_gives_the_plain_line_and_the_page_plays_nothing():
    tail = (STUBS + "global.fetch = async () => ({ ok: true, headers: { get: () => 'application/json' }, json: async () => ({ needsClip: true, detail: 'Clip needed to test · Add a voice clip below to test it.' }) });\n"
            "await vcTestRun();")
    t = plain(run_with(_running("ready"), tail)["html"])
    assert "Clip needed to test · Add a voice clip below to test it." in t


@needs_node
def test_a_choice_of_clip_shows_only_with_more_than_one_of_their_own():
    one = "vcClips = { pc: 'this', clips: [{ voice: 'serana', source: 'yours', supported: true }, { voice: 'kept', source: 'skyrimnet', supported: true }] }; vcRender();"
    two = "vcClips = { pc: 'this', clips: [{ voice: 'serana', source: 'yours', supported: true }, { voice: 'lydia', source: 'yours', supported: true }] }; vcRender();"
    assert 'id="vcSelTest-this"' not in run_with(_running("ready"), one)["html"]
    h = run_with(_running("ready"), two)["html"]
    assert 'id="vcSelTest-this"' in h and ">lydia<" in h and ">serana<" in h


@needs_node
def test_the_row_says_once_and_quietly_when_skyrimnet_asked_for_a_name_that_is_not_the_running_voice():
    o = _running("ready")
    t = plain(run_with(o, "vcRender()")["html"])
    assert "SkyrimNet asked for" not in t
    o["status"]["askedModel"] = {"asked": "higgs", "answered": "Qwen3-TTS voice"}
    h = run_with(o, "vcRender()")["html"]
    assert "SkyrimNet asked for higgs; Qwen3-TTS voice answered." in plain(h) and h.count("SkyrimNet asked for") == 1


# ---- the voice row names its voice, can change it, and is just called Voice (2026-10-06) -----------------------------------------------------------------------------
def _with_voice(key, state="ready", installed=("higgs", "qwen3tts", "chatterbox")):
    o = _running(state)
    o["model"] = key
    o["thisEngine"]["model"] = key
    o["thisPc"]["installedModels"] = list(installed)
    return o


@needs_node
@pytest.mark.parametrize("key,name", [("higgs", "Higgs voice"), ("qwen3tts", "Qwen3-TTS voice"), ("chatterbox", "Chatterbox voice")])
def test_the_row_names_the_installed_voice_and_never_says_npc_voice(key, name):
    h = run_with(_with_voice(key), "vcRender()")["html"]
    assert f">{name.removesuffix(' voice')}</span></div>" in row(h) and "NPC Voice" not in h and "NPC voice" not in h


@needs_node
def test_the_row_for_another_device_says_which_device_and_the_switching_row_names_the_voice_too():
    ov = _with_voice("qwen3tts")
    ov["location"] = "msi"
    ov["pcs"] = [{"id": "msi", "name": "MSI", "online": True, "gpu": CARD, "ramGb": 16, "hasVoice": True, "licenseOk": True, "job": None, "supportedModels": ["higgs", "qwen3tts", "chatterbox"],
                  "voice": {"installed": True, "state": "ready", "ready": True, "label": "Ready", "model": "qwen3tts", "installedModels": ["qwen3tts"], "install": None}}]
    h = run_with(ov, "vcRender()")["html"]
    r = plain(row(h, "msi"))
    assert "MSI" in r and "Qwen3-TTS" in r and "Running" in r and "Primary" in r
    sw = run_with(ov, "global.lmPost = () => new Promise(() => {}); vcChooseModel('qwen3tts'); vcSwitching = { kind: 'pc', k: 'msi', pc: 'msi', was: {} }; vcRender()")["html"]
    assert "NPC Voice" not in sw


@needs_node
def test_the_menu_has_change_voice_and_it_asks_before_anything_stops():
    tail = "vcMenu = 'this'; vcRender();"
    assert ">Change voice (model)…</button>" in run_with(_with_voice("higgs"), tail)["html"]
    r = run_with(_with_voice("higgs"), "vcAskChange('this'); vcModalDraw(); posts.push(['modal', el('vcModalBox').innerHTML]);")
    modal = plain(dict(r["posts"])["modal"] if isinstance(r["posts"][-1], list) else "")
    assert "Change the voice on this device? Higgs voice stops now, and its files are removed once the new voice is installed. Your own voice clips are kept." in modal
    assert "Cancel" in modal and "Change voice (model)" in modal and r["posts"][:-1] == [], "asking changed nothing"


@needs_node
def test_cancelling_the_question_or_the_setup_changes_nothing():
    r = run_with(_with_voice("higgs"), "vcAskChange('this'); vcCloseModal(); posts.push(['change', vcChange]);")
    assert ["change", None] in r["posts"] and not [p for p in r["posts"] if p[0].startswith("/config")]
    r = run_with(_with_voice("higgs"), "vcAskChange('this'); await vcConfirmChange(); vcChangeCancel(); posts.push(['change', vcChange]);")
    assert ["change", None] in r["posts"] and not [p for p in r["posts"] if p[0].startswith("/config")]


@needs_node
def test_yes_opens_the_setup_with_the_voice_picker_and_marks_the_current_voice():
    r = run_with(_with_voice("higgs"), "vcAskChange('this'); await vcConfirmChange();")
    h = r["html"]
    assert "Voice on this device" in plain(h) and 'id="vcSelModel-this"' in h and "Higgs · installed · current" in plain(h).replace("Higgs · installed · current", "Higgs · installed · current")
    assert re.search(r'id="vcNext-this"[^>]*disabled', h) and "Pick a different voice to change to." in plain(h) and ">Cancel<" in h
    assert not [p for p in r["posts"] if p[0].startswith("/config")], "nothing was stopped or removed yet"


@needs_node
def test_once_the_new_voice_is_in_the_old_voices_files_go_and_its_clips_stay():
    ov = _with_voice("higgs", installed=("higgs",))
    after = _with_voice("chatterbox", installed=("higgs", "chatterbox"))
    tail = ("vcAskChange('this'); await vcConfirmChange(); vcOv = OV2; vcChangeFinish(); await new Promise(r => setTimeout(r, 30));")
    r = run_with(ov, tail, after=after)
    assert ["/config/voice/uninstall", {"model": "higgs"}] in r["posts"], "only the old voice's model is removed, and not its clips (no alsoClips)"


@needs_node
def test_the_old_voice_stays_while_the_new_one_is_still_installing_or_not_yet_chosen():
    ov = _with_voice("higgs", installed=("higgs",))
    busy = _with_voice("chatterbox", installed=("higgs", "chatterbox"))
    busy["thisEngine"]["install"] = {"state": "running", "step": "model", "done": 1, "total": 10}
    r = run_with(ov, "vcAskChange('this'); await vcConfirmChange(); vcOv = OV2; vcChangeFinish(); await new Promise(r => setTimeout(r, 30));", after=busy)
    assert not [p for p in r["posts"] if p[0] == "/config/voice/uninstall"]
    r = run_with(ov, "vcAskChange('this'); await vcConfirmChange(); vcChangeFinish(); await new Promise(r => setTimeout(r, 30));")
    assert not [p for p in r["posts"] if p[0] == "/config/voice/uninstall"], "the voice is still the old one"


def test_no_npc_voice_is_left_in_the_page_scripts():
    import voice_ui as vu
    assert not re.search(r"NPC [Vv]oice\b", vu.VOICE_JS), "the card is Voice (the plural, the NPC voices section and Inworld's question, is meant)"


# ---- "How to connect SkyrimNet" follows the Streaming / Standard pick at once (2026-12-03) ----
def _tidy(t):
    return __import__("re").sub(r" ([.,])", r"\1", t)


def _breeze_with(streaming):
    o = _running("ready")
    o["thisEngine"]["model"] = o["model"] = "breeze"
    o["streaming"] = {"visible": True, "available": True, "voice": "breeze", "words": [], "why": "", "error": "", **streaming}
    return o


@needs_node
def test_a_streaming_pick_shows_the_inworld_steps_while_the_voice_restarts_and_standard_shows_openai_at_once():
    from tests.test_voice_running_card import FIT_MSI
    t = plain(run_with(_breeze_with({"choice": "streaming", "state": "switching"}), FIT_MSI + " vcRender();")["html"])
    fold = _tidy(t[t.index("How to connect SkyrimNet"):])
    assert "Set TTS Engine to Inworld, then open the Inworld tab." in fold and "OpenAI-Compatible tab" not in fold
    assert "into API Key and into Workspace ID." in fold and "Press Save, then Test Voice." in fold
    t = plain(run_with(_breeze_with({"choice": "standard", "state": "switching"}), FIT_MSI + " vcRender();")["html"])
    fold = _tidy(t[t.index("How to connect SkyrimNet"):])
    assert "Set TTS Engine to OpenAI-Compatible" in fold and "TTS Engine to Inworld" not in fold
    t = plain(run_with(_breeze_with({"choice": "streaming", "state": "ready", "available": False, "why": "old"}), FIT_MSI + " vcRender();")["html"])
    assert "TTS Engine to Inworld" not in t, "streaming that cannot work here keeps the Standard steps"


@needs_node
def test_the_inworld_steps_use_the_same_copyable_multiproxy_chip_as_the_standard_steps():
    from tests.test_voice_running_card import FIT_MSI
    html = run_with(_breeze_with({"choice": "streaming", "state": "ready"}), FIT_MSI + " vcRender();")["html"]
    std = run_with(_breeze_with({"choice": "standard", "state": "ready"}), FIT_MSI + " vcRender();")["html"]
    chip = std[std.rindex("<", 0, std.index(">multiproxy<")):std.index(">multiproxy<")]
    assert chip and chip in html, chip
