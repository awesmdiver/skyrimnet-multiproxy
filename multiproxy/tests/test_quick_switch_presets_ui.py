"""Quick Switch part 3: the preset line, the missing-choices panel, Manage presets and Undo, drawn and driven under Node (quick_switch_presets_ui.py)."""
import json

import quick_switch_presets_ui
from tests.test_overview import needs_node
from tests.test_quick_switch_card import ai, data, entry, node, script, big_options  # noqa: F401

ST = {"presets": [{"id": "p1", "name": "Evening play"}, {"id": "p2", "name": "All local"}], "current": {"id": "p1", "name": "Evening play", "changed": True, "partial": False, "label": "Evening play, changed"}}
T = [entry("dialogue", "Dialogue", ai("m1", "DeepSeek")), entry("memory", "Memory", ai("m2", "Nano-GPT", payment="subscription"))]


def page(st=None, undo=False, extra="", tasks=None):
    d = data(tasks or T)
    if undo:
        d["undo"] = {"available": True, "what": "Preset Evening play", "note": "Undo puts your choices back. It does not take back answers already delivered or any charges."}
    return node(script("qp.st = " + json.dumps(st or ST) + ";\n" + extra + "console.log(JSON.stringify(qsCard({})));", d))


def run(body, st=None, tasks=None, undo=False):
    d = data(tasks or T)
    if undo:
        d["undo"] = {"available": True, "what": "Preset Evening play", "note": "n"}
    return node(script("qp.st = " + json.dumps(st or ST) + ";\nasync function main() {" + body + "}\nmain();", d))


@needs_node
def test_the_preset_controls_are_on_the_slim_line_with_changed_and_the_buttons():
    h = page()
    assert h.index("Search tasks...") < h.index(">Preset</span>") < h.index("Evening play") < h.index("Save as new preset")
    assert 'aria-label="Preset"' in h and ">Preset</span>" in h
    for words in ("Update this preset", "Save as new preset", ">Undo</button>"):
        assert words in h
    for gone in ("Manage presets", "Save as preset", "Undo last change"):
        assert gone not in h, gone
    assert 'disabled>Undo</button>' in h, "nothing to undo yet"
    clean = page({**ST, "current": {**ST["current"], "changed": False, "label": "Evening play"}})
    assert "Update this preset" not in clean and ">Evening play<" in clean
    none = page({"presets": [], "current": None})
    assert "No presets yet" in none and "Update this preset" not in none


@needs_node
def test_undo_is_live_only_when_there_is_something_and_the_note_is_its_hover_text():
    h = page(undo=True)
    assert 'onclick="qpUndo()" title="Preset Evening play. Undo puts your choices back. It does not take back answers already delivered or any charges.">Undo</button>' in h and "Undo last change" not in h


@needs_node
def test_the_drop_down_only_picks_and_lists_the_presets_with_the_one_in_use_and_manage_last():
    out = run("qpOpen(); qsCard({}); console.log(JSON.stringify({ items: qs.items.map(i => i.name + '|' + i.right), calls: calls.length })); ")
    assert out["items"] == ["Evening play|in use, changed", "All local|", "Manage presets|"] and out["calls"] == 0


def respond(js):
    return "global.respond = (url, body) => { " + js + " };\n"


CHECK_OK = "if (url.indexOf('/check') >= 0) return { ok: true, status: 200, data: { id: body.id, name: 'All local', missing: [], complete: true } };"
APPLY_OK = "if (url.indexOf('/apply') >= 0) return { ok: true, status: 200, data: Object.assign({}, qs.d, { stamp: 's7', presets: { presets: qp.st.presets, current: { id: body.id, name: 'All local', changed: false, partial: false, label: 'All local' } } }) };"


@needs_node
def test_picking_a_complete_preset_checks_then_applies_it_together_with_the_stamp():
    out = run(respond(CHECK_OK + APPLY_OK + "return { ok: true, status: 200, data: {} };") + "qpOpen(); qsCard({}); qsPick(1); await new Promise(r => setTimeout(r, 40)); console.log(JSON.stringify({ urls: calls.map(c => c.url), body: calls[calls.length - 1].body, label: qpLabel(), stamp: qs.d.stamp }));")
    assert out["urls"] == ["/config/task-presets/check", "/config/task-presets/apply"] and out["body"]["id"] == "p2" and out["body"]["stamp"] == "s1" and out["body"]["rest"] is False
    assert out["label"] == "All local" and out["stamp"] == "s7"


MISSING = {"id": "p2", "name": "All local", "complete": False, "missing": [
    {"task": "dialogue", "label": "Dialogue", "ai": "local/kev-9b", "name": "Kev-9B", "kind": "not-installed", "words": "Model not installed · `Kev-9B` isn't installed on `MSI`.", "backup": False, "stays": "m1", "result": "Stays on m1"},
    {"task": "memory", "label": "Memory", "ai": "msi/q", "name": "Q", "kind": "offline", "words": "Device offline · `MSI` is offline right now.", "backup": False, "stays": "m2", "result": "Stays on m2"}]}


@needs_node
def test_a_preset_with_missing_choices_shows_the_panel_with_what_stays_and_three_buttons():
    out = run(respond("if (url.indexOf('/check') >= 0) return { ok: true, status: 200, data: " + json.dumps(MISSING) + " }; return { ok: true, status: 200, data: {} };") +
              "qpOpen(); qsCard({}); qsPick(1); await new Promise(r => setTimeout(r, 40)); console.log(JSON.stringify({ h: qsCard({}), urls: calls.map(c => c.url) }));")
    h = out["h"]
    assert out["urls"] == ["/config/task-presets/check"], "nothing is applied before the person chooses"
    assert ">Some choices missing</b>" in h and "All local has some choices that aren’t available right now." in h and ">Some choices unavailable</b>" in h and "This preset needs 2 things that aren’t available now. Applying the rest leaves things as listed:" in h
    assert ">Model not installed</b>" in h and '<code class="mp-wl-v">Kev-9B</code> isn\'t installed on <code class="mp-wl-v">MSI</code>' in h and "Stays on m1" in h and '<code class="mp-wl-v">MSI</code> is offline right now.' in h and "Stays on m2" in h
    assert ">Fix choices</button>" in h and ">Apply the rest</button>" in h and ">Cancel</button>" in h


@needs_node
def test_apply_the_rest_sends_the_rest_flag_and_cancel_applies_nothing():
    base = respond("if (url.indexOf('/check') >= 0) return { ok: true, status: 200, data: " + json.dumps(MISSING) + " };" + APPLY_OK.replace("label: 'All local'", "label: 'All local, missing some models'").replace("partial: false", "partial: true") + " return { ok: true, status: 200, data: {} };")
    out = run(base + "qpOpen(); qsCard({}); qsPick(1); await new Promise(r => setTimeout(r, 40)); qpApplyRest(); await new Promise(r => setTimeout(r, 40)); console.log(JSON.stringify({ body: calls[calls.length - 1].body, label: qpLabel(), panel: qp.panel }));")
    assert out["body"]["rest"] is True and out["label"] == "All local, missing some models" and out["panel"] is None
    c = run(base + "qpOpen(); qsCard({}); qsPick(1); await new Promise(r => setTimeout(r, 40)); qpCancel(); console.log(JSON.stringify({ urls: calls.map(c => c.url), panel: qp.panel }));")
    assert c["urls"] == ["/config/task-presets/check"] and c["panel"] is None


@needs_node
def test_fix_choices_picks_another_model_and_checks_again_with_it():
    ok2 = {**MISSING, "missing": [MISSING["missing"][1]]}
    out = run(respond("if (url.indexOf('/check') >= 0) return { ok: true, status: 200, data: " + json.dumps(MISSING) + " }; return { ok: true, status: 200, data: {} };") +
              "qs.opts.dialogue = { data: " + json.dumps(big_options()) + ", at: Date.now() };\n" +
              "qpOpen(); qsCard({}); qsPick(1); await new Promise(r => setTimeout(r, 40)); qpFix(); const h1 = qsCard({}); qpFixOpen('dialogue'); qsCard({}); qsPick(0); qsCard({}); qsPick(0); await new Promise(r => setTimeout(r, 40)); console.log(JSON.stringify({ h1, fix: qp.fix, body: calls[calls.length - 1].body }));")
    assert "Choose another" in out["h1"] and "Choose another model for each task that is missing one, then apply." in out["h1"]
    assert out["fix"] == {"dialogue": "deepseek/model-0"} and out["body"]["replacements"] == {"dialogue": "deepseek/model-0"}


@needs_node
def test_a_stale_preset_apply_refreshes_the_card_and_says_so():
    out = run(respond(CHECK_OK + "if (url.indexOf('/apply') >= 0) return { ok: false, status: 409, data: { code: 'stale', detail: 'These choices were changed somewhere else. The list is refreshed. Please try again.' } }; return { ok: true, status: 200, data: Object.assign({}, qs.d, { stamp: 'fresh' }) };") +
              "qpOpen(); qsCard({}); qsPick(1); await new Promise(r => setTimeout(r, 40)); console.log(JSON.stringify({ stamp: qs.d.stamp, h: qsCard({}) }));")
    assert out["stamp"] == "fresh" and out["h"].count("changed somewhere else") == 1


@needs_node
def test_save_as_new_preset_and_a_duplicate_name_offers_replace_or_another_name():
    dup = {"detail": "Name already in use · A preset called Evening play already exists.", "code": "duplicate"}
    out = run(respond("if (url.indexOf('/save') >= 0) return body.replace ? { ok: true, status: 200, data: " + json.dumps(ST) + " } : { ok: false, status: 400, data: " + json.dumps(dup) + " }; return { ok: true, status: 200, data: {} };") +
              "qpSaveOpen(); qp.save.name = 'Evening play'; await qpSaveGo(false); const h = qsCard({}); const first = calls.length; await qpSaveGo(true); console.log(JSON.stringify({ h, first, body: calls[calls.length - 1].body, closed: qp.save === null }));")
    assert "already exists." in out["h"] and "Replace it" in out["h"] and "Choose another name" in out["h"]
    assert out["body"] == {"name": "Evening play", "replace": True} and out["closed"] is True


@needs_node
def test_manage_presets_lists_renames_and_deletes_after_a_question():
    h = node(script("qp.st = " + json.dumps(ST) + ";\nqp.manage = true; console.log(JSON.stringify(qsCard({})));", data(T)))
    assert "Manage presets</b>" in h and "Evening play" in h and "All local" in h and "Rename" in h and "Delete" in h
    out = run(respond("return { ok: true, status: 200, data: { presets: [{ id: 'p1', name: 'Evening play' }], current: null } };") +
              "qp.manage = true; qpConfirm('p2'); const h = qsCard({}); await qpDelete('p2'); console.log(JSON.stringify({ h, urls: calls.map(c => c.url), left: qp.st.presets.length }));")
    assert "Delete “All local”?" in out["h"] and out["urls"] == ["/config/task-presets/delete"] and out["left"] == 1
    r = run(respond("return { ok: true, status: 200, data: " + json.dumps(ST) + " };") + "qpRename('p2'); qp.save.name = 'Late'; await qpSaveGo(false); console.log(JSON.stringify({ body: calls[0].body, url: calls[0].url }));")
    assert r == {"body": {"id": "p2", "name": "Late", "replace": False}, "url": "/config/task-presets/rename"}


@needs_node
def test_undo_last_change_sends_the_stamp_and_redraws():
    out = run(respond("if (url.indexOf('undo') >= 0) return { ok: true, status: 200, data: Object.assign({}, qs.d, { stamp: 'u2', undo: { available: false, what: '', note: '' } }) }; return { ok: true, status: 200, data: {} };") +
              "await qpUndo(); console.log(JSON.stringify({ urls: calls.map(c => c.url), body: calls[0].body, stamp: qs.d.stamp }));", undo=True)
    assert out["urls"][0] == "/config/task-choices/undo" and out["body"] == {"stamp": "s1"} and out["stamp"] == "u2"


def test_the_preset_code_has_no_colour_literals_icons_or_stray_wide_text():
    import re
    src = quick_switch_presets_ui.JS
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b|rgb\(|hsl\(", src)
    assert not re.search("[" + chr(0x1F300) + "-" + chr(0x1FAFF) + chr(0x2600) + "-" + chr(0x27BF) + "]", src), "no icons or emoji (the warning sign is an escape)"
