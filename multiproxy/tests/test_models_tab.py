"""The Models tab (2026-10-26): every downloaded model on each PC, where it is used, with its actions. Small stand-in data only, no real model files."""
import json
import os
import re
import subprocess
import tempfile

import pytest

import decision_engine
import local_models
import local_models_ui
import models_tab
import models_ui
import overview_ui
from tests.test_overview import ESC, HARNESS, NODE, needs_node
from voice_engine import VOICE_MODELS

INSTALLED = [
    {"id": "gemma-4-12b", "name": "Gemma 4 12B", "state": "running", "sizeBytes": 7_600_000_000, "custom": False},
    {"id": "qwen", "name": "Qwen 3", "state": "failed", "sizeBytes": 3_000_000_000, "custom": False},
    {"id": "my-own", "name": "my-own-model.gguf", "state": "stopped", "sizeBytes": 4_200_000_000, "custom": True},
]
KEPT = [{"id": "gemma-4-26b", "name": "Gemma 4 26B A4B", "sizeBytes": 18_000_000_000}]
USES = {"local:gemma-4-12b": ["Dialogue", "Actions", "Memory backup"], "local:qwen": ["Dialogue backup"]}
DEC = {"id": "kev-4b", "name": "Kev-4B", "sizeBytes": 3_000_000_000, "state": "running", "current": True}
VOICE = {"id": "higgs", "name": "Higgs voice", "sizeBytes": 5_300_000_000, "state": "stopped", "current": True}


def by_name(rows):
    return {r["name"]: r for r in rows}


# ---- this PC ----
def test_this_pc_lists_installed_kept_own_decision_and_voice_models_with_where_they_are_used():
    rows = by_name(models_tab.this_pc_rows(INSTALLED, KEPT, USES, [DEC], [VOICE]))
    assert list(rows) == ["Gemma 4 12B", "Qwen 3", "my-own-model.gguf", "Gemma 4 26B A4B", "Kev-4B", "Higgs voice"]
    g = rows["Gemma 4 12B"]
    assert (g["kind"], g["word"], g["sizeText"], g["usedBy"]) == ("model", "Running", "7.6 GB", ["Dialogue", "Actions", "Memory"]), "a backup is the same job"
    assert rows["Qwen 3"]["word"] == "Problem" and rows["Qwen 3"]["usedBy"] == ["Dialogue"]
    assert rows["my-own-model.gguf"]["kind"] == "own" and rows["my-own-model.gguf"]["usedBy"] == [] and rows["my-own-model.gguf"]["word"] == "Stopped"
    k = rows["Gemma 4 26B A4B"]
    assert (k["kind"], k["status"], k["word"], k["sizeText"], k["usedBy"]) == ("kept", "kept", "On disk, not added", "18.0 GB", [])
    assert rows["Kev-4B"]["usedBy"] == ["Quick decisions"] and rows["Higgs voice"]["usedBy"] == ["Voice"]


def test_a_missing_decision_or_voice_model_leaves_no_row_and_the_totals_add_up():
    rows = models_tab.this_pc_rows(INSTALLED[:1], [], {}, [], [])
    assert [r["name"] for r in rows] == ["Gemma 4 12B"] and rows[0]["usedBy"] == []
    t = models_tab.this_table("Area-51", models_tab.this_pc_rows(INSTALLED, KEPT, USES, [], []), "G:\\Models", 113_800_000_000, "G:")
    assert t["usedBytes"] == 7_600_000_000 + 3_000_000_000 + 4_200_000_000 + 18_000_000_000 and t["freeBytes"] == 113_800_000_000 and t["this"] is True


# ---- another PC ----
def _report(can=True):
    return {"programs": [{"id": "llamacpp", "capabilities": {"load": can, "unload": can}, "models": [
        {"id": "gemma", "name": "Gemma", "loaded": True, "size_bytes": 7_600_000_000},
        {"id": "qwen", "name": "Qwen", "loaded": False, "state": "available", "size_bytes": None}]}],
        "settings": {"models_folder": "D:\\Models"}, "disk": {"path": "D:\\Models", "free_gb": 100.0, "total_gb": 500.0}}


def test_a_paired_pcs_table_comes_from_its_report_with_dashes_for_what_it_did_not_say():
    t = models_tab.remote_table("msi", "MSI", True, _report(), {"pc:msi/gemma": ["Dialogue"]})
    rows = by_name(t["rows"])
    assert rows["Gemma"]["usedBy"] == ["Dialogue"] and rows["Gemma"]["word"] == "Running" and rows["Gemma"]["canRun"] is True and rows["Gemma"]["program"] == "llamacpp"
    assert rows["Qwen"]["sizeBytes"] is None and rows["Qwen"]["sizeText"] is None, "no size reported: a dash, never a guess"
    assert t["readOnly"] is False and t["note"] == "" and t["folder"] == "D:\\Models" and t["drive"] == "D:"


def test_a_pc_whose_courier_cannot_start_or_stop_is_read_only_and_says_so_once():
    t = models_tab.remote_table("msi", "MSI", True, _report(can=False), {})
    assert t["readOnly"] is True and t["note"] == "Remote control unavailable · Models on this PC can't be started or stopped from here yet."
    assert all(r["canRun"] is False for r in t["rows"])
    nothing = models_tab.remote_table("msi", "MSI", True, None, {})
    assert nothing["rows"] == [] and nothing["readOnly"] is True


# ---- the page ----
def _run_js(tail: str):
    lm = local_models_ui.LOCAL_MODELS_JS
    pre = lm[lm.index("function jsq"):lm.index("// MultiProxy's own question pop-up")] + lm[lm.index("function lmFmt"):lm.index("function lmFmt") + 140].split("\n")[0] + "\n"
    src = HARNESS + ESC + "\n" + pre + "const LM_REMOVE_WORDS = { inUse: 'In use' };\n" + overview_ui.JS + "\n" + models_ui.MODELS_JS + "\n" + tail
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(src)
        path = f.name
    try:
        out = subprocess.run([NODE, path], capture_output=True, timeout=30)
    finally:
        os.unlink(path)
    assert out.returncode == 0, out.stderr.decode("utf-8", "replace")
    return json.loads(out.stdout.decode("utf-8"))


@needs_node
def test_the_table_draws_the_columns_words_dots_and_two_button_slots():
    rows = models_tab.this_pc_rows(INSTALLED, KEPT, USES, [DEC], [VOICE])
    pc = models_tab.this_table("Area-51", rows, "G:\\Models", 113_800_000_000, "G:")
    h = _run_js("console.log(JSON.stringify(mdTable(" + json.dumps(pc) + ")));")
    for s in ("<th>Model</th>", "<th class=\"num\">Size</th>", "<th>Used by</th>", "<th>Status</th>", "Not in use", "(your file)", "On disk, not added", "Dialogue", "Actions", "+1", "7.6 GB",
              "Models folder", "Open folder", "113.8 GB free on G:", "ov-dot ok", "ov-dot off"):
        assert s in h, s
    assert h.count('class="md-slot"') == 2 * len(rows), "every row has the first-button slot and the second-button slot"
    kept = h[h.index("Gemma 4 26B A4B"):]
    kept = kept[:kept.index("</tr>")]
    assert kept.index(">Add<") < kept.index(">Delete<") and 'class="ghost" onclick="mdAddKept' in kept, "Add is a plain button, then Delete"
    run = h[h.index("Gemma 4 12B"):]
    run = run[:run.index("</tr>")]
    assert run.index(">Shut down<") < run.index(">Remove<") and "primary" not in run, "Shut down then Remove, both outlined"


@needs_node
def test_a_long_used_by_list_is_shortened_and_the_other_pc_has_no_remove_and_a_pc_picker_only_with_two_pcs():
    assert _run_js("console.log(JSON.stringify([mdNames(['A','B','C']), mdNames(['A','B','C','D','E','F','G','H','I','J'])]));") == ["A, B, C", "A, B and 8 more"]
    one = {"pcs": [models_tab.this_table("Area-51", [], None, None, None)]}
    two = {"pcs": one["pcs"] + [models_tab.remote_table("msi", "MSI", True, _report(), {})]}
    tail = ("const box = { innerHTML: '' }; document.getElementById = id => id === 'mdBody' ? box : null;\n"
            "mdSt = %s; mdRender(); const a = box.innerHTML; mdSt = %s; mdRender(); const b = box.innerHTML; mdPc = 'msi'; mdRender(); const c = box.innerHTML;\n"
            "console.log(JSON.stringify({a, b, c}));") % (json.dumps(one), json.dumps(two))
    o = _run_js(tail)
    assert "md-seg" not in o["a"].split("md-top")[1].split("md-card")[0].replace("<span></span>", "") and "Choose a PC" in o["b"] and "Choose a PC" not in o["a"]
    assert "Remove" not in o["c"] and ">Shut down<" in o["c"] and ">Start<" in o["c"] and "Delete" not in o["c"]


# ---- the pop-ups ----
def test_the_remove_pop_up_has_cancel_left_and_the_main_button_next_to_the_delete_one():
    js = local_models_ui.LOCAL_MODELS_JS
    pop = js[js.index("function ownAskRemove"):js.index("// A visible")]
    order = [pop.index(x) for x in ('id="ownRmCancel"', 'id="ownRmKeep"', 'id="ownRmDelete"')]
    assert order == sorted(order), "Cancel, Remove (keep files), Remove (delete files), left to right"
    assert 'class="ghost" id="ownRmCancel"' in pop and 'class="ghost" id="ownRmDelete"' in pop and '<button id="ownRmKeep">' in pop, "the safe one is the main button, the others outlined"
    assert "justify-content:flex-end" in pop
    assert "'In use'" in js and "mpWarn(LM_REMOVE_WORDS.inUse, { cls: 'lm-warn', title: usedBy.join(', ') })" in pop, "one short amber line; the job names are the hover"
    assert "deleteLabel) wrap.querySelector('#ownRmDelete').textContent" in pop.replace("if (deleteLabel) wrap.querySelector('#ownRmDelete').textContent", "deleteLabel) wrap.querySelector('#ownRmDelete').textContent"), "an own file gets no delete button"


def test_the_models_page_has_one_set_of_words_and_calls_the_existing_routes_only():
    js = models_ui.MODELS_JS
    for route in ("/config/local-models/' + what", "/config/local-models/remove", "/config/local-models/add-kept", "/config/local-models/delete-kept", "/config/decisions/", "/config/voice/",
                  "/config/other-pcs/courier/action", "/config/settings/open-folder"):
        assert route in js, route
    assert "lmRemoveFlow(" in js, "Remove is the Local device tab's own pop-up"
    assert "copy" not in js.lower().replace("copyright", ""), "no copy-to-PC button in this item"


# ---- the route, through the real app (nothing downloaded here: an empty table, no guesses) ----
def test_the_route_answers_with_this_pc_first_and_nothing_made_up(test_client):
    d = test_client.get("/config/models-tab").json()
    assert d["pcs"][0]["id"] == "this" and d["pcs"][0]["this"] is True and isinstance(d["pcs"][0]["rows"], list)
    assert all(p["id"] != "this" for p in d["pcs"][1:])


# ---- the kept downloads (2026-10-26): Quick decisions and Voice use the same Remove pop-up, and what is kept is never hidden ----
FILES = {"Kev-4B-Q4_K_M.gguf": 3_000_000_000, "higgs.gguf": 5_000_000_000, "asr.gguf": 600_000_000, "chatter.gguf": 2_000_000_000, "runner-a.zip": 90_000_000, "old-build.zip": 40_000_000}
DECS = [{"key": "kev-4b", "name": "Kev-4B", "names": ["Kev-4B-Q4_K_M.gguf"], "installed": False}]
VOICES = [{"key": "higgs", "name": "Higgs voice", "names": ["higgs.gguf", "asr.gguf"], "installed": False},
          {"key": "chatter", "name": "Chatterbox", "names": ["chatter.gguf", "asr.gguf"], "installed": True}]
RUNNERS = [{"key": "a", "name": "Voice engine (A)", "names": ["runner-a.zip"], "inUse": True}]


def test_kept_only_models_runners_and_leftovers_all_show_with_the_right_state():
    rows = by_name(models_tab.download_rows(FILES, DECS, VOICES, RUNNERS))
    k = rows["Kev-4B"]
    assert (k["kind"], k["word"], k["names"], k["what"], k["modelKey"]) == ("kept-dl", "On disk, not added", ["Kev-4B-Q4_K_M.gguf"], "decision", "kev-4b")
    h = rows["Higgs voice"]
    assert h["names"] == ["higgs.gguf"], "the words-from-speech file an installed voice also uses is not offered for deletion here"
    assert "Chatterbox" not in rows, "an installed model has its own row"
    r = rows["Voice engine (A)"]
    assert (r["kind"], r["word"], r["usedBy"]) == ("runner", "In use", ["Voice"])
    o = rows["old-build.zip"]
    assert (o["kind"], o["word"], o["names"], o["note"]) == ("orphan", "Kept on this PC", ["old-build.zip"], "Not used by anything"), "a leftover file and a runner nothing needs are Kept on this PC; a kept model stays On this PC"
    assert r["note"] == "Kept so a reinstall does not download again"


def test_engine_and_leftover_files_leave_the_models_list_and_only_unclaimed_files_are_unused():
    models, section = models_tab.split_downloads(models_tab.download_rows(FILES, DECS, VOICES, RUNNERS), "C:/dl")
    assert sorted(r["name"] for r in models) == ["Higgs voice", "Kev-4B"]
    assert sorted(r["name"] for r in section["rows"]) == ["Voice engine (A)", "old-build.zip"]
    assert section["unusedNames"] == ["old-build.zip"] and section["totalBytes"] == 130_000_000 and section["totalText"] == "0.1 GB" and section["folder"] == "C:/dl"
    assert "mdFiles" in models_ui.MODELS_JS and "delete-unused-downloads" in models_ui.MODELS_JS


def test_an_installed_decision_model_has_no_kept_row_and_a_runner_nothing_needs_is_on_this_pc():
    rows = by_name(models_tab.download_rows({"Kev-4B-Q4_K_M.gguf": 5, "runner-a.zip": 7}, [{**DECS[0], "installed": True}], [], [{**RUNNERS[0], "inUse": False}]))
    assert list(rows) == ["Voice engine (A)"] and rows["Voice engine (A)"]["word"] == "Kept on this PC" and rows["Voice engine (A)"]["usedBy"] == []


def test_decision_and_voice_remove_use_the_same_one_pop_up_and_pass_the_choice_on():
    js = models_ui.MODELS_JS
    flow = js[js.index("function mdRemove"):js.index("function mdAddDownload")]
    assert flow.count("lmRemoveFlow(") == 2, "decision/voice and the others share the one pop-up"
    assert "deleteFiles: r.deleteFiles" in flow and "/config/decisions/uninstall" in flow and "/config/voice/uninstall" in flow
    assert "files are deleted" not in js and "removeDecision" not in js and "removeVoice" not in js
    assert "/config/models-tab/delete-downloads" in js and "'kept-dl'" in js and "mdAddDownload" in js


def test_deleting_downloads_clears_only_the_named_kept_files(tmp_path):
    from voice_downloads import DownloadStore
    store = DownloadStore(lambda: tmp_path)
    for n in ("a.gguf", "b.gguf"):
        (tmp_path / n).write_bytes(b"x" * 10)
    (tmp_path / "index.json").write_text(json.dumps({n: {"size": 10, "sha256": "", "url": "", "kept": 1} for n in ("a.gguf", "b.gguf")}))
    assert store.clear(["a.gguf"]) == 10
    assert not (tmp_path / "a.gguf").exists() and (tmp_path / "b.gguf").exists()


def _builds(tmp_path):
    return [{"dir": f"b{n}-{k}", "build": f"b{n}", "kind": k, "path": str(tmp_path / f"b{n}-{k}"), "bytes": n, "current": cur} for n, k, cur in ((100, "cpu", False), (200, "cuda", True))]


def test_an_engine_build_is_in_use_only_while_a_program_from_it_runs(tmp_path):
    builds = _builds(tmp_path)
    exe = lambda b: str(tmp_path / b / "bin" / "llama-server.exe")
    idle = by_name(models_tab.runner_rows(builds, ["Gemma", "Qwen"], True, []))
    old, cur = idle["Model engine (llama.cpp b100)"], idle["Model engine (llama.cpp b200)"]
    assert (old["word"], old["canDelete"], old["usedBy"]) == ("Kept on this PC", True, [])
    assert (cur["word"], cur["canDelete"], cur["chatModels"], cur["quickDecisions"], cur["usedBy"]) == ("Ready", False, 2, True, ["Gemma", "Qwen", "Quick decisions"])
    busy = by_name(models_tab.runner_rows(builds, ["Gemma"], False, [{"exe": exe("b200-cuda"), "chat": "Gemma", "decisions": False}]))
    assert busy["Model engine (llama.cpp b200)"]["word"] == "In use" and busy["Model engine (llama.cpp b100)"]["word"] == "Kept on this PC"
    left = by_name(models_tab.runner_rows(builds, ["Gemma"], True, [{"exe": exe("b100-cpu"), "chat": "Gemma", "decisions": False}]))
    old = left["Model engine (llama.cpp b100)"]
    assert (old["word"], old["chatModels"], old["quickDecisions"]) == ("In use", 1, False) and left["Model engine (llama.cpp b200)"]["word"] == "Ready"


@needs_node
@pytest.mark.parametrize("who, words", [
    ({"chat": None, "decisions": True}, "Engine still in use · Quick decisions is using this version."),
    ({"chat": "Qwen", "decisions": False}, "Engine still in use · Qwen is using this version."),
    ({"chat": None, "decisions": False}, "Engine still in use · MultiProxy is using this engine right now, so it can't be deleted."),          # a benchmark
])
def test_an_older_engine_something_runs_from_cannot_be_deleted(tmp_path, who, words):
    old = tmp_path / "engine" / "b100-cpu"
    old.mkdir(parents=True)
    (old / "llama-server.exe").write_bytes(b"x" * 20)
    running = [{"exe": str(old / "llama-server.exe"), **who}]
    svc = local_models.LocalModels.__new__(local_models.LocalModels)
    svc.engine_builds = lambda: [{"dir": "b100-cpu", "build": "b100", "path": str(old), "bytes": 20, "current": False}]
    svc._model_using_build = lambda folder: ""
    with pytest.raises(local_models.LocalModelError) as e:
        svc.delete_engine_build("b100-cpu", running)
    assert str(words) in str(getattr(e.value, "message", e.value)) and old.exists()
    row = models_tab.runner_rows(svc.engine_builds(), [], False, running)[0]
    assert row["canDelete"] is False and row["word"] == "In use", "the button is greyed too"
    assert svc.delete_engine_build("b100-cpu", [{"exe": str(tmp_path / "engine" / "b200-cpu" / "llama-server.exe"), **who}]) == 20 and not old.exists(), "another build's program never blocks this one"


def test_the_delete_route_asks_what_is_running(monkeypatch):
    import asyncio
    import multiproxy
    seen = []
    running = [{"exe": "x", "chat": None, "decisions": True}]
    monkeypatch.setattr(multiproxy, "_running_llama_engines", lambda decision: running)
    monkeypatch.setattr(multiproxy.local_svc, "delete_engine_build", lambda dir_name, now=(): seen.append((dir_name, now)) or 5)

    class Req:
        async def json(self):
            return {"dir": "b100-cpu"}

    assert asyncio.run(multiproxy.local_models_delete_engine_build(Req())) == {"status": "deleted", "freedBytes": 5}
    assert seen == [("b100-cpu", running)]


def test_a_switched_off_button_looks_off():
    rule = re.search(r"\.md-table button\.ghost:disabled[^{]*\{([^}]*)\}", models_ui.MODELS_CSS).group(1)
    assert "background:var(--line)" in rule and "color:var(--muted)" in rule and "cursor:not-allowed" in rule


def test_the_engine_row_says_who_needs_it_and_its_greyed_delete_says_why_truthfully(tmp_path):
    builds = _builds(tmp_path)[1:]
    run = [{"exe": str(tmp_path / "b200-cuda" / "llama-server.exe"), "chat": "Gemma", "decisions": False}]
    pages = {}
    for key, rows in (("many", models_tab.runner_rows(builds, ["Gemma", "Qwen"], False, [])), ("one", models_tab.runner_rows(builds, ["Gemma"], False, run)),
                      ("both", models_tab.runner_rows(builds, ["Gemma", "Qwen"], True, [])), ("dec", models_tab.runner_rows(builds, [], True, [])),
                      ("none", models_tab.runner_rows(builds, [], False, []))):
        pages[key] = _run_js("console.log(JSON.stringify(mdTable(%s)));" % json.dumps(models_tab.this_table("A", rows, None, None, None)))
    assert '<span class="soft">Needed by 2 chat models</span>' in pages["many"] and 'title="Gemma, Qwen"' in pages["many"] and "ov-dot off" in pages["many"] and ">Ready</td>" in pages["many"]
    assert "Needed by 1 chat model<" in pages["one"] and ">In use</td>" in pages["one"] and "ov-dot ok" in pages["one"]
    assert "Needed by 2 chat models and Quick decisions<" in pages["both"] and "Needed by Quick decisions<" in pages["dec"] and "Not in use" in pages["none"]
    assert "using this engine right now" in pages["one"] and "right now" not in pages["many"] and "runs local models with this version" in pages["many"]
    assert all("disabled title=" in p for p in pages.values())


@needs_node
def test_rows_sit_under_their_kind_added_first_and_an_empty_group_has_no_heading():
    rows = models_tab.download_rows(FILES, DECS, VOICES, []) + models_tab.this_pc_rows(INSTALLED, KEPT, USES, [DEC], [VOICE]) + models_tab.runner_rows(
        [{"dir": "b1-cpu", "build": "b1", "kind": "cpu", "bytes": 1, "current": True}], ["Gemma"], False, [])
    pc = json.dumps(models_tab.this_table("A", [r for r in rows if r["kind"] != "orphan"], None, None, None))
    o = _run_js("const o = {}; o.all = mdTable(%s); mdFilter = 'notadded'; o.not = mdTable(%s); console.log(JSON.stringify(o));" % (pc, pc))
    head = lambda h: [x.split("<")[0] for x in h.split('<tr class="ov-group"><td colspan="5">')[1:]]
    assert head(o["all"]) == ["Chat", "Voice", "Decisions", "Engine"] and head(o["not"]) == ["Chat", "Voice", "Decisions"]
    chat = o["all"].split(">Chat</td></tr>")[1].split('class="ov-group"')[0]
    assert chat.index("my-own-model.gguf") < chat.index("Gemma 4 26B A4B"), "added first, then the ones only on disk"


@needs_node
def test_the_one_card_the_kind_headings_the_filter_the_add_button_and_the_footer():
    rows = models_tab.this_pc_rows(INSTALLED, KEPT, USES, [DEC], [VOICE])
    pc = models_tab.this_table("Area-51", rows, "G:\\Models", 113_800_000_000, "G:")
    o = _run_js("globalThis.out = {}; out.all = mdTable(%s); mdFilter = 'added'; out.added = mdTable(%s); mdFilter = 'notadded'; out.not = mdTable(%s); console.log(JSON.stringify(out));" % ((json.dumps(pc),) * 3))
    h = o["all"]
    assert '<h3 class="sk-ct">Downloaded models · Area-51</h3><span class="sk-count">%d</span>' % len(rows) in h
    for kind in ("Chat", "Decisions", "Voice"):
        assert '<tr class="ov-group"><td colspan="5">%s</td></tr>' % kind in h, kind
    assert "md-kind" not in h, "no kind pill beside the names"
    assert h.count('<td class="num">') == len(rows) and "<th class=\"num\">Size</th>" in h
    assert "primary" not in h.split("<table")[1], "no solid button in the rows"
    assert 'title="Takes it out of MultiProxy. You choose whether the files stay on this PC."' in h and 'title="Deletes the files from this PC."' in h
    assert h.count('class="md-dim"') == 1 and "On disk, not added" in h
    assert "All <span" in h and "Added <span" in h and "Not added <span" in h and 'class="on" aria-pressed="true"' in h
    assert "On disk, not added" not in o["added"].split("</tr>", 1)[1] and "On disk, not added" in o["not"] and "Gemma 4 12B" not in o["not"].split("</tr>", 1)[1]
    foot = h[h.index('class="md-foot"'):]
    assert "<code>G:\\Models</code>" in foot and ">Open folder</button>" in foot and "113.8 GB free on G:" in foot


@needs_node
def test_add_model_goes_to_pick_a_model_for_this_pc_and_to_the_courier_card_for_another():
    this = _run_js("const calls = []; globalThis.showMainTab = t => calls.push(['tab', t]); globalThis.opOpenAt = id => calls.push(['open', id]); globalThis.setTimeout = f => {}; mdAddModel('this'); mdAddModel('msi'); console.log(JSON.stringify(calls));")
    assert this == [["tab", "local"], ["tab", "other"], ["open", "msi"]]
    assert "mdAddModel('this')" in _run_js("mdSt = {pcs: [%s]}; const box = {innerHTML: ''}; document.getElementById = id => id === 'mdBody' ? box : null; mdRender(); console.log(JSON.stringify(box.innerHTML));" % json.dumps(models_tab.this_table("A", [], None, None, None)))


# ---- another PC's voice and decision models (tester issue 29) ----
def _engine_report(**voice):
    higgs = VOICE_MODELS["higgs"]
    other = VOICE_MODELS["qwen3tts"]
    return {"programs": [], "voice": {"state": "ready", "model": "higgs", "installed": True, "installedModels": ["higgs"],
                                      "downloads": {"files": [{"name": f.name, "size": f.size} for f in (higgs.file, other.file)]}, **voice},
            "decisions": {"state": "stopped", "model": decision_engine.DEFAULT_MODEL, "installed": True, "installedModels": [decision_engine.DEFAULT_MODEL]}}


def _device(report, online=True, voice_used=True, decision_used=False):
    return models_tab.remote_table("msi", "MSI", online, report, {}, VOICE_MODELS, decision_engine.MODELS, voice_used, decision_used)


def test_a_devices_voice_and_decision_models_are_listed_with_state_use_and_known_sizes():
    t = _device(_engine_report())
    higgs, spec = VOICE_MODELS["higgs"], decision_engine.MODELS[decision_engine.DEFAULT_MODEL]
    rows = by_name(t["rows"])
    v, d, k = rows[higgs.name], rows[spec.label], rows[VOICE_MODELS["qwen3tts"].name]
    assert (v["kind"], v["word"], v["usedBy"], v["canRun"]) == ("voice", "Running", ["Voice"], True)
    assert v["sizeBytes"] == higgs.file.size + sum(f.size for f in higgs.extra_files())
    assert (d["kind"], d["word"], d["usedBy"], d["sizeBytes"]) == ("decision", "Stopped", [], spec.total_bytes())
    assert (k["kind"], k["what"], k["word"], k["sizeBytes"]) == ("kept-dl", "voice", "On disk, not added", VOICE_MODELS["qwen3tts"].file.size)
    assert len(t["rows"]) == 3 and t["usedBytes"] == sum(r["sizeBytes"] for r in t["rows"]) and t["note"] == "" and t["unknown"] is False
    assert by_name(_device(_engine_report(), voice_used=False, decision_used=True)["rows"])[spec.label]["usedBy"] == ["Quick decisions"]
    assert by_name(_device(_engine_report(), voice_used=False)["rows"])[higgs.name]["usedBy"] == []


def test_a_second_installed_voice_has_no_buttons_and_an_offline_device_has_none_at_all():
    two = by_name(_device(_engine_report(installedModels=["higgs", "qwen3tts"]))["rows"])
    q = two[VOICE_MODELS["qwen3tts"].name]
    assert (q["kind"], q["word"], q["usedBy"], q["canRun"]) == ("voice", "Stopped", [], False)
    assert (q["sizeBytes"] is None) == bool(VOICE_MODELS["qwen3tts"].takes), "a size only when the report settles which file it is"
    away = _device(_engine_report(), online=False)
    assert [r["word"] for r in away["rows"] if r["kind"] == "voice"] == ["Stopped"] and not any(r.get("canRun") for r in away["rows"])


@needs_node
def test_a_devices_rows_start_and_shut_down_through_its_own_routes_and_never_remove():
    t = _device(_engine_report())
    t["rows"].append(models_tab._row("own", "mine", "mine.gguf", "own", "stopped", None, [], program="llamacpp", canRun=True))
    h = _run_js("console.log(JSON.stringify(mdTable(%s)));" % json.dumps(t))
    assert "mdRemoteEngine('voice', 'msi', 'stop')" in h and "mdRemoteEngine('decision', 'msi', 'start')" in h
    assert "mdRemote('msi', 'llamacpp', 'mine', 'load')" in h, "your own file on another PC starts there, not here"
    for here in ("mdRemove(", "mdRun(", "mdAddDownload(", "mdDeleteDownload("):
        assert here not in h
    assert "No models are downloaded" not in h
    posts = _run_js("const sent = []; globalThis.lmPost = (u, b) => sent.push([u, b]); mdAct = f => f(); mdRemoteEngine('voice', 'msi', 'stop'); mdRemoteEngine('decision', 'msi', 'start'); console.log(JSON.stringify(sent));")
    assert posts == [["/config/voice/pc/stop", {"id": "msi"}], ["/config/decisions/start", {"pc": "msi"}]]


@needs_node
def test_the_empty_line_is_only_for_a_device_that_said_it_has_none():
    empty, unheard = _device({"programs": []}), _device(None)
    out = _run_js("console.log(JSON.stringify([mdTable(%s), mdTable(%s)]));" % (json.dumps(empty), json.dumps(unheard)))
    assert "No models are downloaded" in out[0] and "No models are downloaded" not in out[1]


def test_the_models_tab_route_passes_a_devices_voice_to_its_table(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    import multiproxy as proxy
    device = SimpleNamespace(kind="courier", id="MSI", label="MSI", online=True, report=_engine_report())
    monkeypatch.setattr(proxy.remote_svc, "all", lambda: [device])
    monkeypatch.setattr(proxy, "_models_tab_this_pc", lambda uses: models_tab.this_table("A", [], None, None, None))
    monkeypatch.setattr(proxy.voice_handles.backups.backups, "chain", lambda: ["this", "msi"])
    rows = by_name(asyncio.run(proxy.models_tab_payload())["pcs"][1]["rows"])
    assert rows[VOICE_MODELS["higgs"].name]["usedBy"] == ["Voice"], "a backup voice is in use"


# ---- this PC lists every installed voice and decision model, and Remove takes only that one ----
def _put(folder, specs):
    folder.mkdir(parents=True, exist_ok=True)
    for f in specs:
        (folder / f.name).write_bytes(b"x" * f.size)


def _stand_ins(monkeypatch, tmp_path):
    """The real this-PC table over two voices that share a file and two decision models, all a few bytes big."""
    from types import SimpleNamespace
    import multiproxy as proxy
    spec = lambda name, size: SimpleNamespace(name=name, size=size)
    shared = spec("words.gguf", 7)

    def voice(name, size):
        own = spec(name.lower() + ".gguf", size)
        return SimpleNamespace(name=name, file=own, companion=shared, licence_files=(), model_files=lambda: (own,), extra_files=lambda: (shared,))

    catalog = {"one": voice("One", 100), "two": voice("Two", 200)}
    _put(tmp_path / "voice", [catalog["one"].file, catalog["two"].file, shared])
    ve = SimpleNamespace(catalog=catalog, model_key="two", model=catalog["two"].file, models_dir=tmp_path / "voice", state="ready",
                         installed_models=lambda: ["one", "two"], installed=lambda: False, builds={}, second=None)
    models = {k: SimpleNamespace(key=k, label=k.upper(), files=lambda k=k: (spec(k + ".gguf", 10),), total_bytes=lambda: 10) for k in ("a", "b")}
    eng = decision_engine.DecisionEngine.__new__(decision_engine.DecisionEngine)
    eng.models, eng._folder_fn, eng._settings_fn = models, lambda: tmp_path / "dec", lambda: {"model": "b"}
    eng.state, eng.loaded_model, eng.job, eng.proc = "stopped", None, None, None
    for k in models:
        _put(tmp_path / "dec" / k, models[k].files())
    monkeypatch.setattr(proxy.decision_handles, "engine", eng)
    monkeypatch.setattr(proxy.voice_handles, "engine", ve)
    monkeypatch.setattr(proxy.local_svc, "installed", lambda: [])
    monkeypatch.setattr(proxy.local_svc, "kept", lambda: [])
    monkeypatch.setattr(proxy.local_svc, "engine_builds", lambda: [])
    monkeypatch.setattr(proxy, "_models_tab_downloads", lambda *a: [])
    return proxy, eng


def test_this_pc_lists_both_voices_and_both_decision_models_and_a_shared_file_counts_once(monkeypatch, tmp_path):
    proxy, _eng = _stand_ins(monkeypatch, tmp_path)
    t = proxy._models_tab_this_pc({})
    rows = by_name(t["rows"])
    assert [(n, r["word"], r["usedBy"], r["canRun"], r["sizeBytes"]) for n, r in rows.items()] == [
        ("A", "Stopped", [], False, 10), ("B", "Stopped", ["Quick decisions"], True, 10),
        ("One", "Stopped", [], False, 100), ("Two", "Running", ["Voice"], True, 207)]
    assert t["usedBytes"] == 10 + 10 + 100 + 200 + 7


@needs_node
def test_only_the_one_in_use_gets_start_and_every_row_removes_its_own_model(monkeypatch, tmp_path):
    proxy, _eng = _stand_ins(monkeypatch, tmp_path)
    h = _run_js("console.log(JSON.stringify(mdTable(%s)));" % json.dumps(proxy._models_tab_this_pc({})))
    assert "mdRun('voice', 'two', 'stop')" in h and "mdRun('decision', 'b', 'start')" in h
    assert "mdRun('voice', 'one'" not in h and "mdRun('decision', 'a'" not in h
    for call in ("mdRemove('voice', 'one'", "mdRemove('voice', 'two'", "mdRemove('decision', 'a'", "mdRemove('decision', 'b'"):
        assert call in h, call
    posts = _run_js("const sent = []; globalThis.lmPost = (u, b) => sent.push([u, b]); mdAct = f => f(); globalThis.lmRemoveFlow = () => ({ then: f => f({ deleteFiles: false }) });"
                    "mdRemove('decision', 'a', 'A', '', ''); mdRemove('voice', 'one', 'One', '', ''); console.log(JSON.stringify(sent));")
    assert posts == [["/config/decisions/uninstall", {"pc": "this", "model": "a", "deleteFiles": False}], ["/config/voice/uninstall", {"model": "one", "deleteFiles": False}]]


def test_removing_one_decision_model_leaves_the_others(monkeypatch, tmp_path):
    import asyncio
    _proxy, eng = _stand_ins(monkeypatch, tmp_path)
    eng._lock, eng.log = asyncio.Lock(), lambda m: None
    assert asyncio.run(eng.uninstall(model_key="nope")) == 0
    assert asyncio.run(eng.uninstall(model_key="a")) == 10
    assert not (tmp_path / "dec" / "a").exists() and eng.installed("b")
    assert asyncio.run(eng.uninstall(model_key="a")) == 0 and eng.installed("b"), "a row that is out of date removes nothing"


def test_the_remove_route_takes_only_the_named_decision_model_and_moves_the_pick_only_when_it_was_that_one(monkeypatch, tmp_path, test_client):
    from types import SimpleNamespace
    import multiproxy as proxy
    eng = proxy.decision_handles.engine
    models = {k: SimpleNamespace(key=k, label=k, blurb="", graphics_bytes=1, files=lambda k=k: (SimpleNamespace(name=k + ".gguf", size=10),), total_bytes=lambda: 10) for k in ("kev-4b", "laya", "lev")}
    monkeypatch.setattr(eng, "models", models)
    monkeypatch.setattr(eng, "_folder_fn", lambda: tmp_path)
    for k in models:
        _put(tmp_path / k, models[k].files())
    pick = eng.model_key()
    first, second = [k for k in models if k != pick]

    def remove(key):
        r = test_client.post("/config/decisions/uninstall", json={"pc": "this", "model": key, "deleteFiles": False})
        assert r.status_code == 200, r.text
        return [k for k in models if eng.installed(k)]

    assert remove(first) == [k for k in models if k != first] and eng.model_key() == pick, "another row never touches the one in use"
    assert remove(pick) == [second] and eng.model_key() == second, "the one still here takes the removed pick's place"
