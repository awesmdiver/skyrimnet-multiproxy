"""Quick Switch part 2: the card on the Overview (quick_switch_ui.py), drawn and driven under Node with stand-in data; the endpoints behind its pickers; the Routing tab's stamp."""
import json
import os
import re
import subprocess
import tempfile

import pytest

import layers_pop_ui
import overview_ui
import quick_switch_ui
import task_choices
from tests.test_overview import ESC, HARNESS, NODE, needs_node
from tests.test_task_choices import env, chat, set_routes  # noqa: F401
import pytest_asyncio  # noqa: F401

STUBS = """
global.localStorage = { _m: {}, getItem(k) { return this._m[k] === undefined ? null : this._m[k]; }, setItem(k, v) { this._m[k] = String(v); } };
global.calls = [];
global.respond = (url, body) => ({ ok: true, status: 200, data: {} });
global.fetch = async (url, opts) => { const body = opts && opts.body ? JSON.parse(opts.body) : null; calls.push({ url, body }); const r = respond(url, body); return { ok: r.ok, status: r.status, json: async () => r.data }; };
"""


def ai(model, service="DeepSeek", state="running", payment="balance", words=None):
    return {"ai": model, "model": model, "service": service, "payment": payment, "paymentWords": words or {"balance": "", "subscription": "Included in your subscription", "unknown": "Cost unknown", "free": "Free"}[payment], "state": state}


def entry(key, label, first=None, backups=(), how="order", card="managed", **kw):
    f = first
    e = {"key": key, "label": label, "first": f, "backups": list(backups), "backupCount": len(backups), "how": how, "howWords": {"order": "Primary, then backups", "turns": "Takes turns", "fastest": "Chooses fastest"}[how],
         "hasRoute": bool(f), "payment": f["payment"] if f else None, "paymentWords": f["paymentWords"] if f else "", "state": f["state"] if f else "no-route",
         "stateWords": {"running": "Running", "off": "Off", "loading": "Loading", "unreachable": "Not reachable", "no-route": "No route yet"}.get(f["state"] if f else "no-route", ""), "card": card,
         "cardWords": {"managed": "Managed here", "not-seen": "Not seen yet", "routed-name": "Routed here · SkyrimNet sends claude-sonnet", "skyrimnet": ""}[card], "sentModel": None, "skyrimnetUsing": None, "hint": "", "button": ""}
    e.update(kw)
    return e


def data(tasks, **kw):
    ee = entry("everything_else", "Everything else", ai("qwen", "Nano-GPT", payment="subscription"))
    base = {"stamp": "s1", "tasks": tasks, "decisions": entry("decisions", "Decisions", ai("kev", "This device", payment="unknown")), "voice": entry("voice", "Voice", ai("breeze", "Voice", payment="free")),
            "everythingElse": ee, "reservedModel": "multiproxy", "undo": {"available": False, "what": "", "note": ""}}
    base.update(kw)
    return base


def script(body, qsd=None, ov=None):
    return (HARNESS + STUBS + ESC + "\n" + layers_pop_ui.JS + "\n" + overview_ui.JS + "\n" + "qs.all = true;\n" + ("qs.d = " + json.dumps(qsd) + ";\n" if qsd else "") + ("ovLast = " + json.dumps(ov) + ";\n" if ov else "") + body)


def node(src):
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(src)
        path = f.name
    try:
        out = subprocess.run([NODE, path], capture_output=True, timeout=60)
    finally:
        os.unlink(path)
    assert out.returncode == 0, out.stderr.decode("utf-8", "replace")
    return json.loads(out.stdout.decode("utf-8"))


def card(qsd, extra="", ov=None):
    return node(script(extra + "console.log(JSON.stringify(qsCard({})));", qsd, ov))


def many(n):
    return [entry(f"t{i}", f"Task {i}", ai(f"m{i}", "DeepSeek"), card="managed") for i in range(n)]


# ---- every row kind ----
@needs_node
def test_a_task_skyrimnet_manages_shows_its_provider_and_model_as_muted_text_and_the_button():
    t = entry("combat", "Combat", card="skyrimnet", skyrimnetUsing={"service": "Ollama", "model": "gemma-4-12b-it"}, button="Let MultiProxy manage", state="skyrimnet", stateWords="Let MultiProxy manage")
    h = card(data([t]))
    assert '<div class="qs-plain" title="Ollama">Ollama</div>' in h and '<div class="qs-plain" title="gemma-4-12b-it">gemma-4-12b-it</div>' in h
    assert '<button class="ghost" onclick="qsManage(' in h and "Let MultiProxy manage</button>" in h and 'class="primary" onclick="qsManage' not in h and 'aria-label="Service for Combat"' not in h
    for banned in ("SkyrimNet chooses", "Chosen in SkyrimNet", "Not managed here", "Let MultiProxy choose"):
        assert banned not in h
    dash = card(data([entry("combat", "Combat", card="skyrimnet", skyrimnetUsing={"service": None, "model": "gpt-x"}, button="Let MultiProxy manage")]))
    assert '<div class="qs-plain" title="">-</div>' in dash and ">gpt-x<" in dash, "a provider that cannot be read is a dash"
    steps = node(script("qs.manage.combat = true; console.log(JSON.stringify(qsCard({})));", data([t])))
    assert "<ol" in steps and "Pick MultiProxy and type this as its model: " in steps and "multiproxy/combat" in steps and steps.count("<li>") == 3


@needs_node
def test_the_muted_text_starts_where_the_drop_down_text_starts():
    css = quick_switch_ui.CSS
    sel = re.search(r"(?m)^\s*\.qs-sel \{[^}]*\}", css).group(0)
    plain = re.search(r"\.qs-plain \{[^}]*\}", css).group(0)
    border = int(re.search(r"border:(\d+)px", sel).group(1))
    pad = int(re.search(r"padding:\d+px (\d+)px", sel).group(1))
    assert int(re.search(r"padding:\d+px (\d+)px", plain).group(1)) == border + pad


# ---- the picker ----
def big_options(n=636):
    models = [{"ai": f"deepseek/model-{i}", "name": f"model-{i}", "payment": "balance" if i % 3 else "subscription", "paymentWords": "" if i % 3 else "Included in your subscription"} for i in range(n)]
    return {"services": [{"service": "DeepSeek", "shown": "DeepSeek", "configured": True, "models": models}, {"service": "Nano-GPT", "shown": "Nano-GPT", "configured": True, "models": [{"ai": "q", "name": "Qwen", "payment": "unknown", "paymentWords": "Cost unknown"}]}], "kinds": "Chat"}


OPEN = "qs.opts.dialogue = { data: %s, at: Date.now() };\nqsOpen(qsReg.length ? 0 : (qsCard({}), 0), 'model');\n"


def drive(body, tasks=None):
    t = tasks or [entry("dialogue", "Dialogue", ai("model-5", "DeepSeek"))]
    src = "qs.opts.dialogue = { data: " + json.dumps(big_options()) + ", at: Date.now() };\nqsCard({}); qsOpen(0, 'model'); qsCard({});\n" + body
    return node(script(src, data(t)))


@needs_node
def test_the_picker_draws_only_what_is_visible_out_of_636_and_says_so_for_no_match():
    out = drive("const n636 = (qsListHtml().match(/class=\"qs-opt/g) || []).length; qsType('zzzz'); const none = qsListHtml(); qsType('model-63'); console.log(JSON.stringify({ n636, total: qs.items.length, none, few: qs.items.length }));")
    assert out["n636"] < 30 and "No matching models" in out["none"] and 'style="height:' not in out["none"], out
    assert out["few"] == 7, "model-63 and model-630 to model-635"


@needs_node
def test_search_matches_the_real_model_name_and_a_failed_load_is_not_no_match():
    out = drive("qsType('DEEPSEEK/MODEL-9'); const a = qs.items.length; qs.opts.dialogue = { err: true, at: 0 }; qsType(''); console.log(JSON.stringify({ a, html: qsListHtml() }));")
    assert out["a"] >= 10 and ">Couldn’t load models</b>" in out["html"] and "MultiProxy couldn’t load the model list." in out["html"] and "Try again" in out["html"] and "No matching" not in out["html"]


@needs_node
def test_keyboard_arrows_move_the_highlight_without_applying_enter_applies_escape_cancels():
    out = drive("""
const ev = k => ({ key: k, preventDefault() {} });
qsKey(ev('ArrowDown')); qsKey(ev('ArrowDown')); qsKey(ev('ArrowUp'));
const hl = qs.open.hl, applied = calls.filter(c => c.url.indexOf('set') >= 0).length;
qsKey(ev('Escape'));
const closed = qs.open === null, afterEsc = calls.length;
qsOpen(0, 'model'); qsCard({}); qsKey(ev('Tab')); const tabbed = qs.open === null && calls.length === afterEsc;
console.log(JSON.stringify({ hl, applied, closed, afterEsc, tabbed }));""")
    assert out == {"hl": 1, "applied": 0, "closed": True, "afterEsc": 0, "tabbed": True}, out


@needs_node
def test_the_list_has_screen_reader_labels_and_selected_state():
    out = drive("console.log(JSON.stringify({ row: qsCard({}), opt: qsListHtml() }));")
    assert 'role="combobox"' in out["row"] and 'role="listbox"' in out["row"] and 'aria-controls="qsPickList"' in out["row"] and 'aria-expanded="true"' in out["row"]
    assert 'role="option"' in out["opt"] and 'aria-selected="true"' in out["opt"] and 'aria-selected="false"' in out["opt"]


@needs_node
def test_each_result_says_what_it_costs_in_words_and_recent_ones_come_first():
    out = drive("qsRemember('deepseek/model-40'); qsRemember('deepseek/model-3'); qsType(''); console.log(JSON.stringify({ first: qs.items.slice(0, 4).map(i => i.id + '|' + i.right) }));")
    # model-3 is in the subscription; model-40 and every i % 3 one bill the balance, which shows no words and no separator left behind
    assert out["first"] == ["deepseek/model-3|Recent \u00b7 Included in your subscription", "deepseek/model-40|Recent", "deepseek/model-0|Included in your subscription", "deepseek/model-1|"]


@needs_node
def test_choosing_a_service_only_prepares_and_choosing_a_model_commits():
    out = drive("""
qsOpen(0, 'service'); qsCard({});
const svcItems = qs.items.map(i => i.id);
qsPick(svcItems.indexOf('Nano-GPT'));
const afterService = { calls: calls.length, which: qs.open.which, prep: qs.prep.dialogue };
qsClose();
const stillOld = qs.d.tasks[0].first.model;
console.log(JSON.stringify({ svcItems, afterService, stillOld }));""")
    assert out["svcItems"] == ["DeepSeek", "Nano-GPT"] and out["afterService"] == {"calls": 0, "which": "model", "prep": "Nano-GPT"} and out["stillOld"] == "model-5", "closing leaves the old route"


PICK = """
global.respond = (url, body) => ({ ok: true, status: 200, data: Object.assign({}, qs.d, { stamp: 's2' }) });
qsOpen(0, 'service'); qsCard({}); qsPick(1); qsCard({}); qsPick(0);
"""


@needs_node
def test_picking_a_model_applies_it_at_once_with_one_click_and_no_question():
    src = "async function main() {" + PICK + """await new Promise(r => setTimeout(r, 20));
console.log(JSON.stringify({ line: qsCard({}), urls: calls.map(c => c.url), body: calls[calls.length - 1].body, stamp: qs.d.stamp })); }
main();"""
    paid = big_options()
    for s in paid["services"]:
        for m in s["models"]:
            m["payment"] = "balance"
    out = node(script("qs.opts.dialogue = { data: " + json.dumps(paid) + ", at: Date.now() };\nqsCard({});\n" + src, data([entry("dialogue", "Dialogue", ai("model-5"))])))
    assert out["urls"] == ["/config/task-choices/set"], "one request: the pick itself"
    assert out["body"]["stamp"] == "s1" and out["body"]["tasks"] == ["dialogue"] and out["stamp"] == "s2", out
    assert "spend" not in out["line"] and "lm-warn" not in out["line"]


@needs_node
def test_a_stale_stamp_refreshes_the_card_and_says_so_once_in_one_muted_line():
    src = """
global.respond = (url, body) => url.indexOf('/set') >= 0 ? { ok: false, status: 409, data: { detail: 'These choices were changed somewhere else. The list is refreshed. Please try again.', code: 'stale' } } : { ok: true, status: 200, data: Object.assign({}, qs.d, { stamp: 'fresh' }) };
async function main() { qsCard({}); qsOpen(0, 'service'); qsCard({}); qsPick(1); qsCard({}); qsPick(0); await new Promise(r => setTimeout(r, 30)); const h = qsCard({}); console.log(JSON.stringify({ stamp: qs.d.stamp, h })); }
main();"""
    out = node(script("qs.opts.dialogue = { data: " + json.dumps(big_options()) + ", at: Date.now() };\n" + src, data([entry("dialogue", "Dialogue", ai("model-5"))])))
    assert out["stamp"] == "fresh" and out["h"].count("These choices were changed somewhere else.") == 1 and '<div class="qs-note">These choices' in out["h"]


@needs_node
def test_use_this_first_sends_the_explicit_flag():
    t = entry("meta", "Meta", ai("a", "Nano-GPT"), [ai("b", "Claude", payment="subscription")], how="turns")
    src = """
global.respond = (url, body) => ({ ok: true, status: 200, data: Object.assign({}, qs.d) });
async function main() { qsCard({}); qsOpen(0, 'service', true); qsCard({}); qsPick(1); qsCard({}); qsPick(0); await new Promise(r => setTimeout(r, 30)); console.log(JSON.stringify(calls[calls.length - 1].body)); }
main();"""
    out = node(script("qs.opts.meta = { data: " + json.dumps(big_options()) + ", at: Date.now() };\n" + src, data([t])))
    assert out["useFirst"] is True and out["tasks"] == ["meta"]


@needs_node
def test_set_several_at_once_ticks_picks_one_model_and_writes_all_or_nothing():
    ts = [entry("dialogue", "Dialogue", ai("m1")), entry("memory", "Memory", ai("m2")), entry("vision", "Vision", ai("m3"))]
    src = """
global.respond = (url, body) => ({ ok: true, status: 200, data: Object.assign({}, qs.d, { stamp: 's9' }) });
async function main() {
  qsCard({}); qsSeveralToggle(); qsTick('dialogue', true); qsTick('memory', true);
  const h1 = qsCard({});
  qsSeveralOpen('service'); qsCard({}); qsPick(0);               // DeepSeek
  qsCard({}); qsPick(0);                                          // its first model
  qsCard({}); const h2 = qsCard({}); qsSeveralApply(); await new Promise(r => setTimeout(r, 40));
  console.log(JSON.stringify({ h1, h2, set: calls.filter(c => c.url.indexOf('/set') >= 0).map(c => c.body), several: qs.several })); }
main();"""
    out = node(script("qs.opts.dialogue = { data: " + json.dumps(big_options()) + ", at: Date.now() };\n" + src, data(ts)))
    assert "Set several at once" in out["h1"] and "Apply to 2 tasks" in out["h1"] and "1. Pick the tasks." in out["h1"] and "2. Pick the service and model for all of them." in out["h1"]
    assert "It writes each task’s own choice and nothing else." in out["h1"]
    assert len(out["set"]) == 1 and sorted(out["set"][0]["tasks"]) == ["dialogue", "memory"] and out["set"][0]["model"] == "deepseek/model-0" and out["several"] is None


# ---- the endpoints the card uses ----
@pytest.mark.asyncio
class TestEndpoints:
    async def test_options_list_services_models_of_the_right_kind_with_cost_words(self, env):
        r = (await env.client.get("/config/task-choices/options", params={"task": "dialogue"})).json()
        assert "services" in r and all({"service", "shown", "configured", "models"} <= set(s) for s in r["services"])
        assert r["kinds"] == "Chat" and (await env.client.get("/config/task-choices/options", params={"task": "vision"})).json()["kinds"] == "Vision"
        for s in r["services"]:
            for m in s["models"]:
                assert m["paymentWords"] in task_choices.PAYMENT_WORDS.values()

    async def test_options_keep_a_service_a_route_points_at_even_when_nothing_lists_it(self, env):
        set_routes(env, {"memory": {"ais": ["ollama/ghost-1"]}})
        r = (await env.client.get("/config/task-choices/options", params={"task": "memory"})).json()
        ghost = [s for s in r["services"] if s.get("why")]
        assert ghost and [m["ai"] for m in ghost[0]["models"]] == ["ollama/ghost-1"], "the model the task uses is always there to be seen and picked (2026-11-28)"

    async def test_decisions_and_voice_options_are_their_own_lists(self, env):
        d = (await env.client.get("/config/task-choices/options", params={"task": "decisions"})).json()
        assert [s["service"] for s in d["services"]][0] == "local", "the saved choice keeps its row; a stopped local model offers no models for new picks"
        v = (await env.client.get("/config/task-choices/options", params={"task": "voice"})).json()
        assert v["services"][0]["models"]

    async def test_decisions_and_voice_agree_with_their_tabs(self, env):
        tc = (await env.client.get("/config/task-choices")).json()
        dec = (await env.client.get("/config/decisions")).json()["settings"] if False else env.pm.decision_handles.settings()
        assert tc["decisions"]["first"]["ai"] == dec["decision_order"][0]
        assert tc["voice"]["first"]["ai"] == env.pm.voice_handles.engine.model_key
        order = [i for i in dec["decision_order"]]
        second = order[1]
        r = await env.client.post("/config/task-choices/set", json={"stamp": tc["stamp"], "tasks": ["decisions"], "service": second, "model": ""})
        assert r.status_code == 200 and env.pm.decision_handles.settings()["decision_order"][0] == second, "the Decisions tab's own setting changed"
        assert r.json()["decisions"]["first"]["ai"] == second

    async def test_the_routing_tab_save_uses_the_stamp(self, env):
        view = (await env.client.get("/config/routing")).json()
        assert view["stamp"]
        ok = await env.client.post("/config/routing", json={**view["settings"], "_stamp": view["stamp"]})
        assert ok.status_code == 200
        tc = (await env.client.get("/config/task-choices")).json()
        await env.client.post("/config/task-choices/set", json={"stamp": tc["stamp"], "tasks": ["everything_else"], "service": "LM Studio", "model": "lmstudio/good-1"})
        stale = await env.client.post("/config/routing", json={**view["settings"], "_stamp": view["stamp"]})
        assert stale.status_code == 409 and stale.json()["code"] == "stale"
        assert env.pm._routing_settings()["everything_else"]["ais"] == ["lmstudio/good-1"], "the card's newer change was not overwritten"


def test_no_colour_literals_icons_or_wide_text_caps_in_the_card_code():
    src = quick_switch_ui.CSS + quick_switch_ui.JS
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b|rgb\(|hsl\(", src), "theme variables only"
    assert not re.search("[🌀-🫿☀-➿]", src), "no icons or emoji (the warning sign is written as an escape, the page's one warning line)"
    assert "max-width" not in quick_switch_ui.CSS.replace("@media (max-width:760px)", "")


@needs_node
def test_the_overview_no_longer_draws_the_card_and_keeps_its_other_blocks():
    """The card moved to its own tab (quick_switch_tab_ui.py): the Overview page string has none of it, and the rest follows the heading as before."""
    out = node(script("console.log(JSON.stringify(ovHtml({v2: {legend: [], lines: [], figures: [], models: [{}]}, machines: [], attention: []})));", data([entry("a", "A", ai("m", "DeepSeek"), card="managed")])))
    assert "Quick Switch</h2>" not in out and "qs-table" not in out and "qsBody" not in out and "Choose models for new requests." not in out
    i_title, i_machines, i_models = out.index('id="ovTitle"'), out.index('id="ovMachines"'), out.index('id="ovModels"')
    assert i_title < i_machines < i_models


@needs_node
def test_one_draw_puts_the_overview_in_its_body_and_the_card_in_the_quick_switch_tab():
    out = node(script("""
const boxes = { ovBody: { innerHTML: '' }, qsCardBox: { innerHTML: '' } };
global.document.getElementById = id => boxes[id] || null;
ovPaint({v2: {legend: [], lines: [], figures: [], models: [{}]}, machines: [], attention: []});
console.log(JSON.stringify({ ov: boxes.ovBody.innerHTML, card: boxes.qsCardBox.innerHTML }));""", data([entry("a", "A", ai("m", "DeepSeek"), card="managed")])))
    assert 'id="ovMachines"' in out["ov"] and "Quick Switch</h2>" not in out["ov"]
    assert 'id="qsTitle"' in out["card"] and "Choose the model for each task" in out["card"] and 'id="ovMachines"' not in out["card"]


# ---- Decisions and Voice get the same dot and details as every other row (2026-11-22) ----
def _cells(h, label):
    m = re.search(r"<b>" + label + r"</b>.*?</tr>", h, re.S)
    assert m, label
    return m.group(0)


def _side_ov(dec=None, voice=None):
    models = []
    if dec:
        models.append({"key": "decisions", "name": "Quick decisions", **dec})
    if voice:
        models.append({"key": "voice", "name": "Voice", **voice})
    return {"v2": {"tasks": [], "models": models}}


def _dec(first_ai="local", service="MSI", state="running", payment="free", words="Free: your own PC", backups=5):
    f = ai(first_ai if first_ai != "local" else "local", service, state=state, payment=payment, words=words)
    f["model"] = "kev-4b"
    return entry("decisions", "Decisions", f, [ai(f"b{i}", "Nano-GPT", payment="subscription") for i in range(backups)])


START = {"kind": "start", "label": "Start", "url": "/x", "body": {}}


def test_the_decisions_port_says_free_for_a_local_model_and_never_cost_unknown():
    import multiproxy as proxy
    row = proxy._DecisionsPort()._row("local", "kev-4b")
    assert row["payment"] == "free" and row["paymentWords"] == "Free: your own PC" and row["state"] in ("running", "off", "loading", "unreachable")
    cloud = proxy._DecisionsPort()._row("typesafe", "jev")
    assert cloud["payment"] == "unknown" and cloud["paymentWords"] == "Cost unknown"
