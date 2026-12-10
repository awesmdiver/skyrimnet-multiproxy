"""Quick Switch lists every voice (2026-12-03): the downloaded ones first, then the rest tagged "Not downloaded", a voice the device cannot run dimmed with why; picking one not
downloaded opens the Voice tab's Change voice (model) question with that voice chosen, and nothing is downloaded or stopped before yes. Stand-ins only: no voice engine runs."""
import json

from tests.test_quick_switch_card import ai, data, entry, node, script, needs_node
from tests.test_quick_switch_voice_row import BREEZE_ON_MSI, put_on
from tests.test_voice_steps import _with_voice, plain, run_with


# ---- the server's list -------------------------------------------------------------------------------------------------------------------------------------------------
def _voice_models(test_client):
    return test_client.get("/config/task-choices/options", params={"task": "voice"}).json()["services"][0]["models"]


def test_every_voice_is_listed_downloaded_first_then_the_rest_in_catalog_order(proxy_module, monkeypatch, test_client):
    catalog = list(proxy_module.voice_handles.engine.catalog)
    can_all = {**BREEZE_ON_MSI, "supportedModels": catalog}
    put_on(proxy_module, monkeypatch, can_all)
    got = _voice_models(test_client)
    retired = [k for k, m in proxy_module.voice_handles.engine.catalog.items() if m.retired and k not in ("breeze", "qwen3tts")]
    assert [m["ai"] for m in got] == [k for k in catalog if k in ("breeze", "qwen3tts")] + [k for k in catalog if k not in ("breeze", "qwen3tts") and k not in retired]
    assert [m["downloaded"] for m in got[:2]] == [True, True] and not any(m["downloaded"] for m in got[2:])
    assert all(m["canRun"] and "why" not in m and m["paymentWords"] == "Free" for m in got)


def test_a_voice_the_device_cannot_run_is_listed_with_why_and_never_counted_as_downloaded(proxy_module, monkeypatch, test_client):
    put_on(proxy_module, monkeypatch, {**BREEZE_ON_MSI, "supportedModels": ["higgs", "breeze"]})
    got = {m["ai"]: m for m in _voice_models(test_client)}
    assert got["breeze"]["downloaded"] and got["breeze"]["canRun"]
    q = got["qwen3tts"]
    assert (q["downloaded"], q["canRun"], q["why"]) == (False, False, "Courier needs update"), "installed there but its Courier cannot run it"
    assert got["higgs"]["canRun"] and not got["higgs"]["downloaded"]


# ---- the picker on the page --------------------------------------------------------------------------------------------------------------------------------------------
OPTS = {"services": [{"service": "Voice", "shown": "Voice on MSI", "configured": True, "models": [
    {"ai": "breeze", "name": "Breeze", "payment": "free", "paymentWords": "Free", "downloaded": True, "canRun": True},
    {"ai": "qwen3tts", "name": "Qwen3-TTS voice", "payment": "free", "paymentWords": "Free", "downloaded": True, "canRun": True},
    {"ai": "higgs", "name": "Higgs voice", "payment": "free", "paymentWords": "Free", "downloaded": False, "canRun": True},
    {"ai": "voxcpm2", "name": "VoxCPM2 voice", "payment": "free", "paymentWords": "Free", "downloaded": False, "canRun": False, "why": "Courier needs update"}]}], "kinds": None}


def _drive(body):
    src = ("function vcChangeTo(m) { calls.push({ url: 'vcChangeTo', body: m }); }\n"
           "qs.opts.voice = { data: " + json.dumps(OPTS) + ", at: Date.now() };\nqsCard({}); const vri = qsReg.findIndex(t => t && t.key === 'voice'); qsOpen(vri, 'model'); qsCard({});\n" + body)
    return node(script(src, data([entry("dialogue", "Dialogue", ai("m1"))])))


@needs_node
def test_the_voice_picker_tags_not_downloaded_and_dims_what_cannot_run():
    out = _drive("const html = qsListHtml(); console.log(JSON.stringify({ rows: qs.items.map(i => i.id + '|' + i.right), html }));")
    assert out["rows"] == ["breeze|Free", "qwen3tts|Free", "higgs|Not downloaded · Free", "voxcpm2|Courier needs update"]
    vox = out["html"].split('id="qsOpt3"')[0].rsplit('<div class="qs-opt', 1)[1]
    assert "qs-off" in vox and "qs-off" not in out["html"].split('id="qsOpt2"')[0].rsplit('<div class="qs-opt', 1)[1]
    assert 'aria-disabled="true"' in out["html"].split('id="qsOpt3"')[1].split(">")[0]


@needs_node
def test_picking_a_voice_not_downloaded_hands_off_to_change_voice_and_sets_nothing_and_a_dimmed_one_does_nothing():
    out = _drive("qsPick(3); const off = { calls: calls.length, open: !!qs.open }; qsPick(2); console.log(JSON.stringify({ off, calls, open: !!qs.open }));")
    assert out["off"] == {"calls": 0, "open": True}, "a voice that device cannot run is never picked"
    assert out["calls"] == [{"url": "vcChangeTo", "body": "higgs"}] and out["open"] is False, "no /set: nothing is switched from here"


# ---- the Voice tab's side ----------------------------------------------------------------------------------------------------------------------------------------------
@needs_node
def test_the_hand_off_asks_first_then_opens_setup_with_that_voice_chosen_and_nothing_is_posted_before_yes():
    r = run_with(_with_voice("higgs", installed=("higgs",)), "vcChangeTo('qwen3tts'); posts.push(['modal', el('vcModalBox').innerHTML, vcModelPick.this || null, vcChange]);")
    modal = [p for p in r["posts"] if p[0] == "modal"][0]
    assert "Change the voice on this device?" in plain(modal[1]) and "Change voice (model)" in plain(modal[1]) and modal[2] is None and modal[3] is None
    assert not [p for p in r["posts"] if p[0].startswith("/config")]
    r = run_with(_with_voice("higgs", installed=("higgs",)), "vcChangeTo('qwen3tts'); await vcConfirmChange(); vcRender(); posts.push(['pick', vcModelPick.this, vcChange && vcChange.old]);")
    assert ["pick", "qwen3tts", "higgs"] in r["posts"]
    assert '<option value="qwen3tts" selected>' in r["html"] and "Next: Download" in plain(r["html"])
    assert not [p for p in r["posts"] if p[0].startswith("/config")], "nothing downloaded or stopped until the person goes on from Setup"


@needs_node
def test_cancel_from_the_hand_off_leaves_everything_as_it_was():
    r = run_with(_with_voice("higgs", installed=("higgs",)), "vcChangeTo('qwen3tts'); vcCloseModal(); posts.push(['state', vcChange, vcModelPick.this || null]);")
    assert ["state", None, None] in r["posts"] and not [p for p in r["posts"] if p[0].startswith("/config")]


@needs_node
def test_the_menu_says_change_voice_model_and_the_start_hover_names_the_devices_voice():
    h = run_with(_with_voice("qwen3tts"), "vcMenu = 'this'; vcRender();")["html"]
    assert ">Change voice (model)…</button>" in h and "Change voice…" not in h
    assert 'title="Qwen3-TTS voice starts automatically when MultiProxy starts."' in h and "Higgs starts automatically" not in h
