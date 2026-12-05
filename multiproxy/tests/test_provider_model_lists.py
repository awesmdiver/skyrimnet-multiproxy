"""Check for models on the key providers that had only fixed rows (OpenAI, DeepSeek, Nano-GPT, Kilo Gateway), 2026-11-20.

Each provider is asked at its own address, on this device only (127.0.0.1 stand-in servers, no real key, no real network), in the answer shapes it can send: an OpenAI-style object with
`data`, a plain list, an error and a slow answer. The button asks only that provider's address with the key; a good list replaces the fixed rows; a failure keeps what was showing;
the list is kept across a restart; a dashboard load never asks.
"""
import asyncio
import dataclasses
import json
import shutil
import subprocess
import tempfile
import os

import pytest
import pytest_asyncio
from aiohttp import web
from aiohttp.test_utils import TestServer

import nano_subscription
import provider_model_lists as pml

KEY = "sk-test-key-not-real"
PIDS = ["openai", "deepseek", "nano", "kilo"]
OPENAI_SHAPE = {"object": "list", "data": [{"id": "gpt-4o", "name": "GPT-4o"}, {"id": "gpt-4o-mini"}, {"id": "text-embedding-3-small"}, {"id": "whisper-1"}, {"id": "gpt-4o"}]}
NODE = shutil.which("node")


@pytest_asyncio.fixture
async def stand_in(proxy_module, monkeypatch):
    """One stand-in server for every provider's list address: records each request, answers per `state`."""
    state = {"seen": [], "answer": OPENAI_SHAPE, "status": 200, "delay": 0.0}

    async def models(request):
        state["seen"].append((request.path, request.headers.get("Authorization")))
        if state["delay"]:
            await asyncio.sleep(state["delay"])
        if request.headers.get("Authorization") != f"Bearer {KEY}":
            return web.json_response({"error": {"message": "Incorrect API key provided"}}, status=401)
        return web.json_response(state["answer"], status=state["status"])

    async def decision_models(request):
        state["seen"].append((request.path, request.headers.get("Authorization")))
        return web.json_response({"data": [{"id": "typesafe/jev-latest", "name": "Jev (latest)", "subscription": {"included": True}}]})

    app = web.Application()
    for pid in PIDS:
        app.router.add_get(f"/{pid}/models", models)
    app.router.add_get("/nano/decision-models", decision_models)
    server = TestServer(app, host="127.0.0.1")
    await server.start_server()
    for pid in PIDS:
        monkeypatch.setitem(pml.SPECS, pid, dataclasses.replace(pml.SPECS[pid], url=f"http://127.0.0.1:{server.port}/{pid}/models",
                                                                 **({"decisions_url": f"http://127.0.0.1:{server.port}/nano/decision-models"} if pid == "nano" else {})))
    state["port"] = server.port
    try:
        yield state
    finally:
        await server.close()


def set_key(proxy, monkeypatch, pid, key=KEY):
    monkeypatch.setattr(proxy, {"openai": "openai_api_key", "deepseek": "deepseek_api_key", "nano": "nano_api_key", "kilo": "kilo_api_key"}[pid], key)


def view(proxy, pid, fixed=None, included=None):
    return proxy._pml_view(pid, fixed if fixed is not None else proxy._static_rows_for(pid, included), included)


def ids(rows):
    return [r[0] for r in rows if len(r) < 5]          # (the Decisions group on the Nano-GPT card is looked at on its own)


@pytest.mark.asyncio
@pytest.mark.parametrize("pid", PIDS)
async def test_the_button_asks_only_that_providers_address_with_its_key_and_the_list_replaces_the_fixed_rows(proxy_module, stand_in, monkeypatch, pid):
    set_key(proxy_module, monkeypatch, pid)
    before = view(proxy_module, pid)
    assert before["status"] == "Key saved" and before["live"] and before["longList"] and before["refreshEndpoint"] == f"/config/{pid}-models"
    await proxy_module._pml_check(pid)
    expected = [(f"/{pid}/models", f"Bearer {KEY}")] + ([("/nano/decision-models", f"Bearer {KEY}")] if pid == "nano" else [])
    assert stand_in["seen"] == expected, "that provider's own addresses only, with the key"
    after = view(proxy_module, pid)
    assert ids(after["models"]) == [f"{pid}/gpt-4o", f"{pid}/gpt-4o-mini"], "chat models only, no repeats, sorted"
    n = 3 if pid == "nano" else 2          # (Nano-GPT's own Decisions group counts too)
    assert after["status"] == f"Key saved: {n} models available" and after["state"] == "ok"
    assert dict((r[0], r[1]) for r in after["models"])[f"{pid}/gpt-4o"] == "GPT-4o" and dict((r[0], r[1]) for r in after["models"])[f"{pid}/gpt-4o-mini"] == "gpt-4o-mini"


@pytest.mark.asyncio
@pytest.mark.parametrize("answer", [["gpt-a", "gpt-b"], [{"id": "gpt-a"}, {"id": "gpt-b"}], {"data": ["gpt-a", "gpt-b"]}])
async def test_a_plain_list_and_a_list_of_names_are_read_too(proxy_module, stand_in, monkeypatch, answer):
    set_key(proxy_module, monkeypatch, "deepseek")
    stand_in["answer"] = answer
    await proxy_module._pml_check("deepseek")
    assert ids(view(proxy_module, "deepseek")["models"]) == ["deepseek/gpt-a", "deepseek/gpt-b"]


@pytest.mark.asyncio
async def test_a_key_the_provider_refuses_says_so_and_keeps_the_rows_that_were_showing(proxy_module, stand_in, monkeypatch):
    set_key(proxy_module, monkeypatch, "openai")
    await proxy_module._pml_check("openai")
    good = view(proxy_module, "openai")["models"]
    set_key(proxy_module, monkeypatch, "openai", "a-different-key")
    bad_fixed = view(proxy_module, "openai")
    assert ids(bad_fixed["models"]) == ids(proxy_module._static_rows_for("openai", None)), "a list read with another key is not shown"
    await proxy_module._pml_check("openai")
    v = view(proxy_module, "openai")
    assert v["state"] == "warn" and v["status"] == "Key not accepted · OpenAI didn't accept this key. Make a new one at platform.openai.com and paste it here."
    assert ids(v["models"]) == ids(proxy_module._static_rows_for("openai", None))
    set_key(proxy_module, monkeypatch, "openai")
    assert view(proxy_module, "openai")["models"] == good, "the good list for the good key is still kept"


@pytest.mark.asyncio
async def test_a_failed_check_keeps_the_last_good_list(proxy_module, stand_in, monkeypatch):
    set_key(proxy_module, monkeypatch, "kilo")
    await proxy_module._pml_check("kilo")
    good = view(proxy_module, "kilo")["models"]
    stand_in["answer"], stand_in["status"] = {"error": "boom"}, 500
    await proxy_module._pml_check("kilo")
    v = view(proxy_module, "kilo")
    assert v["state"] == "warn" and v["models"] == good and "couldn't read the live model list" in v["status"]
    stand_in["answer"], stand_in["status"] = {"data": []}, 200
    await proxy_module._pml_check("kilo")
    v = view(proxy_module, "kilo")
    assert v["status"] == "Model list came back empty · Key saved, but the live model list came back empty." and v["models"] == good
    stand_in["answer"] = OPENAI_SHAPE
    await proxy_module._pml_check("kilo")
    assert view(proxy_module, "kilo")["state"] == "ok", "a check that works clears the line"


@pytest.mark.asyncio
async def test_a_slow_answer_is_one_plain_line_and_keeps_the_fixed_rows(proxy_module, stand_in, monkeypatch):
    set_key(proxy_module, monkeypatch, "nano")
    monkeypatch.setattr(pml, "CHECK_TIMEOUT", 0.2)
    stand_in["delay"] = 1.0
    await proxy_module._pml_check("nano")
    v = view(proxy_module, "nano")
    assert v["state"] == "warn" and v["status"] == "Couldn't reach model list · Key saved, but MultiProxy couldn't reach the live model list." and ids(v["models"]) == ids(proxy_module._static_rows_for("nano", None))


@pytest.mark.asyncio
async def test_the_list_is_kept_across_a_restart_and_a_dashboard_load_never_asks(proxy_module, stand_in, monkeypatch, tmp_path):
    set_key(proxy_module, monkeypatch, "openai")
    await proxy_module._pml_check("openai")
    n = len(stand_in["seen"])
    path = proxy_module._pml_cache._path_fn()
    stored = json.loads(open(path, encoding="utf-8").read())["lists"]["openai"]
    assert set(stored) == {"at", "fp", "rows"} and KEY not in json.dumps(stored), "a time, a fingerprint and the rows; never the key"
    monkeypatch.setattr(proxy_module, "_pml_cache", pml.ListCache(lambda: path))          # a new start reads the same file
    entries = {p["id"]: p for p in await proxy_module._dashboard_providers()}
    assert ids(entries["openai"]["models"]) == ["openai/gpt-4o", "openai/gpt-4o-mini"] and entries["openai"]["status"] == "Key saved: 2 models available"
    assert len(stand_in["seen"]) == n, "loading the dashboard asked nobody"


@pytest.mark.asyncio
async def test_nano_gpt_marks_what_the_subscription_includes_and_the_check_shows_the_full_list(proxy_module, stand_in, monkeypatch):
    set_key(proxy_module, monkeypatch, "nano")
    stand_in["answer"] = {"data": [{"id": "gpt-4o"}, {"id": "deepseek/deepseek-v4-flash-latest", "name": "DeepSeek V4 Flash"}, {"id": "claude-x"}]}
    await proxy_module._pml_check("nano")
    plain = view(proxy_module, "nano")
    chat = [r for r in plain["models"] if len(r) < 5]
    assert [r[2] for r in chat] == ["", "", ""] and len(chat) == 3, "no subscription: the full list, no marks"
    marked = [r for r in view(proxy_module, "nano", included=["deepseek/deepseek-v4-flash-latest"])["models"] if len(r) < 5]
    assert marked[0][0] == "nano/deepseek/deepseek-v4-flash-latest" and marked[0][2] == nano_subscription.INCLUDED_NOTE
    assert [r[2] for r in marked[1:]] == ["", ""] and len(marked) == 3


@pytest.mark.asyncio
async def test_the_route_answers_in_the_shape_the_card_reads_and_providers_without_a_list_get_no_button(proxy_module, stand_in, monkeypatch):
    set_key(proxy_module, monkeypatch, "deepseek")
    route = next(r for r in proxy_module.app.routes if getattr(r, "path", "") == "/config/deepseek-models" and "GET" in r.methods)
    body = await route.endpoint()
    assert set(body) == {"state", "status", "models", "testable", "any", "empty", "label"} and body["status"] == "Key saved: 2 models available"
    entries = {p["id"]: p for p in await proxy_module._dashboard_providers()}
    for pid in ("glm", "typesafe", "perplexity", "cloudflare"):
        assert not entries[pid].get("live"), f"{pid} has no list address: no Check for models button"
    for pid in PIDS + ["gemini", "xai", "continuum", "mistral", "groq"]:
        assert entries[pid]["live"] and entries[pid]["refreshEndpoint"], pid


def test_rows_leave_out_what_is_not_a_chat_model_and_the_key_is_never_part_of_a_row():
    rows = pml.rows_from(pml.SPECS["openai"], [{"id": "gpt-5"}, {"id": "gpt-image-1"}, {"id": "tts-1-hd"}, {"id": "o3-mini"}, 5, None, {"nope": 1}])
    assert ids(rows) == ["openai/gpt-5", "openai/o3-mini"]


# ---- the card: the first 12 under a filter box, Show more / Show less, Sort, the legend dots (all run under Node on the page's own script) ----
import model_groups_ui
import providers_page_ui
import use_model_ui

PAGE_PRE = ("const esc = s => String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/\"/g, '&quot;'); const PICKER_GROUPS = [['key', 'With a key', 'x']];\n"
            + use_model_ui.JS + providers_page_ui.JS)


def run_card(test_client, body: str):
    """The page's own long-list script (model_groups_ui + the card's functions) with a stand-in page; `body` runs last and prints JSON through `out`."""
    h = test_client.get("/").text
    a = h.index("const MODEL_SHOW_FIRST")
    b = h.index("function showLessModels")
    b = h.index("\n}", b) + 2
    js = ("const _escapeHtml = s => String(s); const jsq = s => s;\n" + PAGE_PRE +
          "const els = { modelRows: {}, modelCount: {}, modelMore: {} }; const $ = id => els[id]; let scrolled = 0; els.modelRows.scrollIntoView = () => { scrolled++; };\n"
          + model_groups_ui.MODEL_GROUPS_LOGIC_JS + model_groups_ui.MODEL_GROUPS_RENDER_JS + h[a:b] +
          "\nconst P = { id: 'nano', longList: true, models: [] }; const byId = () => P;\n"
          "const rows = () => (els.modelRows.innerHTML.match(/class=\"pg-mr model\"/g) || []).length;\n"
          "const groups = () => (els.modelRows.innerHTML.match(/class=\"mg-fam\">(?:<span[^>]*><\\/span>)?([^<]*)/g) || []).map(x => x.replace(/.*>/, ''));\n"
          "const out = {};\n" + body + "\nconsole.log(JSON.stringify(out));")
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(js)
        path = f.name
    try:
        proc = subprocess.run([NODE, path], capture_output=True, timeout=30)
    finally:
        os.unlink(path)
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")
    return json.loads(proc.stdout.decode("utf-8"))


# A Nano-GPT-shaped list: a Decisions group of 21 first (named by its rows), then 26 small families (1 to 4 models, Alpha 1, Bravo 2, Charlie 3, Delta 4, Echo 1, ...) with a big
# "Flash" family of 16 after Charlie: 28 group rows, 21 + 16 + 63 = 100 models.
FAMS = ["Alpha", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot", "Golf", "Hotel", "India", "Juliet", "Kilo", "Lima", "Mike", "Nectar", "Oscar", "Papa", "Quebec", "Romeo", "Sierra", "Tango",
        "Uniform", "Victor", "Whiskey", "Xray", "Yankee", "Zulu"]
SIZES = {n: i % 4 + 1 for i, n in enumerate(FAMS)}
SIZES["Flash"] = 16
SIZES["Decisions"] = 21
MODELS_JS = ("const fam = (n, k) => Array.from({ length: k }, (_, i) => ['p/' + n.toLowerCase() + '-' + (i + 1), n + ' ' + (i + 1), '']);\n"
             "P.models = Array.from({ length: 21 }, (_, i) => ['typesafe/d' + i, 'D' + i, '', false, 'Decisions']);\n"
             "const FAMS = " + json.dumps(FAMS) + "; const SZ = " + json.dumps(SIZES) + ";\n"
             "for (const n of FAMS) { P.models = P.models.concat(fam(n, SZ[n])); if (n === 'Charlie') P.models = P.models.concat(fam('Flash', 16)); }\n"
             "const counts = () => { const o = {}; (els.modelRows.innerHTML.match(/class=\"mg-fam\">(?:<span[^>]*><\\/span>)?[^<]*<span class=\"mg-count\">\\d+ models?/g) || []).forEach(x => { const m = x.match(/>([^<>]*)<span class=\"mg-count\">(\\d+) model/); o[m[1]] = +m[2]; }); return o; };\n"
             "const names = () => Object.keys(counts());\n")


def true_counts(names):
    return {n: SIZES[n] for n in names}


@pytest.mark.skipif(NODE is None, reason="Node isn't installed")
def test_the_first_page_is_twelve_group_rows_with_their_real_counts_and_show_more_adds_twelve_more(test_client):
    got = run_card(test_client, MODELS_JS +
                   "drawModelRows('nano'); out.first = [names(), counts(), els.modelCount.textContent, els.modelMore.innerHTML.includes('Show more'), els.modelMore.innerHTML.includes('Show all'), els.modelMore.innerHTML.includes('Show less')];\n"
                   "showMoreModels('nano', 12); out.second = [names().length, els.modelCount.textContent, els.modelMore.innerHTML.includes('Show less'), counts().Flash];\n"
                   "showMoreModels('nano', 12); out.third = [names().length, els.modelCount.textContent, els.modelMore.innerHTML.includes('Show more'), els.modelMore.innerHTML.includes('Show less')];\n"
                   "showLessModels('nano'); out.less = [names().length, els.modelCount.textContent, scrolled];\n"
                   "showMoreModels('nano', 0); out.all = [names().length, els.modelCount.textContent];\n")
    names, counts, line, more, all_, less = got["first"]
    assert len(names) == 12 and names[0] == "Decisions" and names[:4] == ["Decisions", "Alpha", "Bravo", "Charlie"] and names[4] == "Flash"
    assert counts["Decisions"] == 21 and counts["Flash"] == 16, "the real size of a group, never the number of its models shown"
    shown = sum(counts.values())
    assert line == f"{shown} of 100 models" and more and all_ and not less, "the models inside the group rows shown"
    assert got["second"][:3] == [24, "{} of 100 models".format(sum([21, 16] + [SIZES[n] for n in FAMS[:22]])), True] and got["second"][3] == 16, "Show more: the next 12 group rows, counts unchanged"
    assert got["third"] == [28, "100 models", False, True], "all groups: the plain total, and only Show less is left"
    assert got["less"] == [12, f"{shown} of 100 models", 1] and got["all"] == [28, "100 models"]


@pytest.mark.skipif(NODE is None, reason="Node isn't installed")
def test_a_sort_or_a_filter_goes_back_to_twelve_group_rows_with_the_full_counts(test_client):
    got = run_card(test_client, MODELS_JS +
                   "showMoreModels('nano', 12); sortModels('nano', 'most'); out.most = [names(), counts()];\n"
                   "sortModels('nano', 'az'); out.az = names();\n"
                   "showMoreModels('nano', 12); filterModels('nano', 'flash'); out.flash = [names(), counts(), els.modelCount.textContent];\n"
                   "filterModels('nano', ''); out.back = names().length;\n")
    names, counts = got["most"]
    assert len(names) == 12 and names[0] == "Decisions" and names[1] == "Flash" and counts["Flash"] == 16 and counts["Decisions"] == 21, "the biggest first, whole groups, real counts"
    assert counts == true_counts(counts)
    assert len(got["az"]) == 12 and got["az"][:4] == ["Decisions", "Alpha", "Bravo", "Charlie"] and got["az"][4] == "Delta" and got["az"][5] == "Echo"
    assert got["flash"][0] == ["Flash"] and got["flash"][1] == {"Flash": 16} and got["flash"][2] == "16 of 100 models"
    assert got["back"] == 12


@pytest.mark.skipif(NODE is None, reason="Node isn't installed")
def test_fewer_than_twelve_groups_all_show_so_six_or_more_are_always_there(test_client):
    got = run_card(test_client, "const fam = (n, k) => Array.from({ length: k }, (_, i) => ['p/' + n.toLowerCase() + '-' + (i + 1), n + ' ' + (i + 1), '']);\n"
                   "P.models = [].concat(fam('Alpha', 2), fam('Bravo', 2), fam('Charlie', 2), fam('Delta', 2), fam('Echo', 2), fam('Foxtrot', 2), fam('Golf', 2), fam('Hotel', 1));\n"
                   "const counts = () => (els.modelRows.innerHTML.match(/class=\"mg-count\">\\d+ models?/g) || []).length;\n"
                   "drawModelRows('nano'); out.n = counts(); out.line = els.modelCount.textContent; out.more = els.modelMore.innerHTML;\n"
                   "out.single = els.modelRows.innerHTML.includes('>1 model<');\n")
    assert got["n"] == 8 and got["line"] == "15 models" and got["more"] == "" and got["single"] is True, "all eight groups, a one-model group says 1 model, no buttons"


@pytest.mark.skipif(NODE is None, reason="Node isn't installed")
def test_show_less_keeps_the_filter_and_the_sort_and_the_choice_survives_a_redraw(test_client):
    got = run_card(test_client, MODELS_JS +
                   "filterModels('nano', 'a'); sortModels('nano', 'za'); showMoreModels('nano', 12); showLessModels('nano');\n"
                   "out.v = [modelFilter.nano, modelSortBy.nano, names().length]; const again = longListParts(P); out.selected = again.box.match(/<option value=\"([a-z]+)\" selected/)[1]; out.typed = again.box.includes('value=\"a\"');\n")
    assert got["v"][:2] == ["a", "za"] and got["v"][2] <= 12 and got["selected"] == "za" and got["typed"] is True


@pytest.mark.skipif(NODE is None, reason="Node isn't installed")
def test_the_sort_orders_the_groups_keeps_decisions_first_and_ties_keep_the_providers_order(test_client):
    got = run_card(test_client, MODELS_JS +
                   "for (const m of ['az', 'za', 'most', 'fewest']) { sortModels('nano', m); showMoreModels('nano', 0); out[m] = names(); }\n")
    for mode in ("az", "za", "most", "fewest"):
        assert got[mode][0] == "Decisions" and len(got[mode]) == 28
    assert got["az"][1:] == sorted(FAMS + ["Flash"]) and got["za"][1:] == sorted(FAMS + ["Flash"], reverse=True)
    sizes = [SIZES[n] for n in got["most"][1:]]
    assert sizes == sorted(sizes, reverse=True) and got["most"][1] == "Flash"
    ties = [n for n in got["most"][1:] if SIZES[n] == 4]
    assert ties == [n for n in FAMS if SIZES[n] == 4], "equal sizes keep the provider's order"
    sizes = [SIZES[n] for n in got["fewest"][1:]]
    assert sizes == sorted(sizes) and got["fewest"][-1] == "Flash"


@pytest.mark.skipif(NODE is None, reason="Node isn't installed")
def test_marks_are_dots_with_one_legend_and_a_group_dot_only_when_every_model_is_the_same(test_client):
    inc, paid = nano_subscription.INCLUDED_NOTE, ""
    got = run_card(test_client,
                   "const fam = (n, k, note) => Array.from({ length: k }, (_, i) => ['p/' + n.toLowerCase() + '-' + (i + 1), n + ' ' + (i + 1), note || '']);\n"
                   "P.models = [['typesafe/jev', 'Jev', '" + inc + "', false, 'Decisions'], ['x/clef', 'Clef', '" + paid + "', false, 'Decisions'], ['y/d1', 'D1', '', false, 'Decisions']]"
                   ".concat(fam('Jev', 2, '" + inc + "'), fam('Clef', 2, '" + paid + "'), fam('Mixed', 1, '" + inc + "'), fam('Mixed', 1, '" + paid + "'), fam('Plain', 8));\n"
                   "drawModelRows('nano'); const html = els.modelRows.innerHTML; const grp = n => html.match(new RegExp('class=\"mg-fam\">(<span[^>]*></span>)?' + n))[1] || '';\n"
                   "out.legend = longListParts(P).legend;\n"
                   "out.dots = { decisions: grp('Decisions'), jev: grp('Jev'), clef: grp('Clef'), mixed: grp('Mixed'), plain: grp('Plain') };\n"
                   "out.words = html.includes('Billed from your balance') || html.includes('Included in your subscription');\n"
                   "P.models = fam('Plain', 14); out.noLegend = longListParts(P).legend; out.noDot = longListParts(P).rows.includes('mark-dot');\n"
                   "P.models = [['p/jev-1', 'Jev 1', '" + inc + "'], ['p/cl-1', 'Clef 1', '" + paid + "']];\n"
                   "out.flat = longListParts(P).rows;\n")
    unseen = '<span class="mark-dot none"></span>'          # no dot to see, but its room is kept so the names stay in line
    assert [got["dots"][n] for n in ("decisions", "clef", "mixed", "plain")] == [unseen] * 4, "only a group of included models has a dot"
    assert "mark-dot ok" in got["dots"]["jev"]
    assert got["legend"].count("mark-dot") == 1 and inc in got["legend"] and "balance" not in got["legend"]
    assert got["words"] is False, "the phrase is not repeated on rows or groups"
    assert got["noLegend"] == "" and got["noDot"] is False, "no subscription: no dots, no legend"
    assert got["flat"].count("mark-dot ok") == 1 and got["flat"].count("mark-dot none") == 1 and 'class="pg-note"' not in got["flat"], "a short list: a dot or its room before the name, no note"


# ---- the saved key: Clear on the header line, no box ----
def _key_card(test_client, has_key: bool, typed: str = "", extra: str = ""):
    """The page's own renderPanel / selectProvider on a stand-in page: returns what the header and the panel hold."""
    h = test_client.get("/").text
    a = h.index("function renderPanel(p) {")
    b = h.index("// --- Codex multi-provider panel")
    js = ("const _escapeHtml = s => String(s); const jsq = s => s; const SU_ANY = ''; const mgMark = () => ''; const mgDot = () => ''; const MG_INCLUDED = '', MG_PAID = ''; const byId = id => ({ id, models: [] });\n" + PAGE_PRE +
          "const renderModelListHTML = () => ''; const renderModelGroupsHTML = () => ''; const mgGroupRows = () => []; const mgSortedGroups = () => []; const MODEL_GROUP_THRESHOLD = 5;\n"
          "const suSteps = () => ''; const moreHelp = () => ''; const claudeTroubleLine = undefined; const lmsPanelExtras = undefined; const renderCodexPanel = () => {}; const SU_STEPS = {};\n"
          "const els = { panel: {}, keyInput: null }; const $ = id => els[id];\n"
          + h[a:b] +
          "\nconst p = { id: 'nano', name: 'Nano-GPT', placeholder: 'Paste your Nano-GPT key', hasKey: " + ("true" if has_key else "false") + ", state: 'ok', models: [], live: true, state: 'ok', ...{}, label: 'Models', empty: '' };\n"
          + extra +
          "renderPanel(p);\nconsole.log(JSON.stringify({ panel: els.panel.innerHTML }));")
    import tempfile
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(js)
        path = f.name
    try:
        proc = subprocess.run([NODE, path], capture_output=True, timeout=30)
    finally:
        os.unlink(path)
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")
    return json.loads(proc.stdout.decode("utf-8"))


@pytest.mark.skipif(NODE is None, reason="Node isn't installed")
def test_a_saved_key_hides_the_box_and_save_and_shows_replace_and_remove(test_client):
    saved = _key_card(test_client, True)
    assert 'onclick="clearKeyReal(\'nano\')">Remove</button>' in saved["panel"] and ">Replace</button>" in saved["panel"] and 'value="Key saved" readonly' in saved["panel"]
    assert "keyInput" not in saved["panel"] and ">Save<" not in saved["panel"] and "placeholder" not in saved["panel"]
    none = _key_card(test_client, False)
    assert 'id="keyInput"' in none["panel"] and ">Save<" in none["panel"] and "Remove" not in none["panel"] and "Replace" not in none["panel"]


@pytest.mark.skipif(NODE is None, reason="Node isn't installed")
def test_a_key_typed_but_not_saved_survives_a_redraw_of_the_same_card_only(test_client):
    h = test_client.get("/").text
    a = h.index("function renderPanel(p) {")
    b = h.index("// --- Codex multi-provider panel")
    js = ("const _escapeHtml = s => String(s); const jsq = s => s; const SU_ANY = ''; const mgMark = () => ''; const mgDot = () => ''; const MG_INCLUDED = '', MG_PAID = ''; const byId = id => ({ id, models: [] });\n" + PAGE_PRE +
          "const renderModelListHTML = () => ''; const renderModelGroupsHTML = () => ''; const mgGroupRows = () => []; const mgSortedGroups = () => []; const MODEL_GROUP_THRESHOLD = 5;\n"
          "const suSteps = () => ''; const moreHelp = () => ''; const claudeTroubleLine = undefined; const lmsPanelExtras = undefined; const renderCodexPanel = () => {}; const SU_STEPS = {};\n"
          "const els = { panel: {} }; const $ = id => els[id] || null;\n"
          + h[a:b] +
          "\nconst mk = id => ({ id, name: id, placeholder: 'k', hasKey: false, state: 'off', models: [], live: true, label: 'Models', empty: '' });\n"
          "// a stand-in for the browser: innerHTML with an input puts a fresh input element in `els.keyInput`\n"
          "Object.defineProperty(els.panel, 'innerHTML', { set(v) { const m = v.match(/id=\"keyInput\" data-pid=\"([a-z]+)\"/); els.keyInput = m ? { dataset: { pid: m[1] }, value: '' } : null; }, get() { return ''; } });\n"
          "const out = {};\nrenderPanel(mk('nano')); els.keyInput.value = 'sk-typed';\nrenderPanel(mk('nano')); out.same = els.keyInput.value;\nrenderPanel(mk('openai')); out.other = els.keyInput.value;\n"
          "console.log(JSON.stringify(out));")
    import tempfile
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(js)
        path = f.name
    try:
        proc = subprocess.run([NODE, path], capture_output=True, timeout=30)
    finally:
        os.unlink(path)
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")
    got = json.loads(proc.stdout.decode("utf-8"))
    assert got == {"same": "sk-typed", "other": ""}
