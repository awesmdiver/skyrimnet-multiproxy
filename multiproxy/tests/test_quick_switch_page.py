"""The Quick Switch page in the new look (2026-11-23): one simple page. Three columns, the groups, no Now column or Details, the setup steps only before SkyrimNet has sent anything,
the slim line, the not-turned-on card, and qsChooseJobFor (the other end of Use model on the Providers page). Driven under Node with stand-in data, like test_quick_switch_card.py."""
import json
import re

import quick_switch_ui
import welcome_ui
from tests.test_overview import needs_node
from tests.test_quick_switch_card import ai, card, data, entry, many, node, script


def opts(services):
    return {"services": [{"service": s, "shown": s, "configured": c, "models": [{"ai": m, "name": n, "payment": "balance", "paymentWords": ""} for m, n in ms]} for s, c, ms in services], "kinds": None}


OPTS = opts([("Claude", True, [("claude-opus-5-5", "Opus 5.5"), ("claude-sonnet-5-5", "Sonnet 5.5")]), ("Nano-GPT", False, [])])


HEADS = re.compile(r'<tr class="qs-head"><td colspan="4">(?:<div class="qs-hbar"><span>)?([^<]+)(?:<span class="qs-n">([^<]+)</span>)?')


@needs_node
def test_the_table_has_its_columns_its_bands_and_no_now_or_details():
    h = card(data(many(6)))
    assert re.findall(r"<th>([^<]*)</th>", h) == ["Task", "Service", "Model", ""], "the empty last column keeps the other three narrow"
    assert HEADS.findall(h) == [("Core SkyrimNet", "6"), ("Decisions", "1"), ("Voice", "1"), ("Fallback", "1")]
    assert h.index(">Fallback<") < h.index("Everything else") and "Handles any task without its own choice" in h
    for gone in ("qs-now", ">Now<", "Details", "Hide details", "ov-dot", "qs-detail", "Start</button>", "Shut down", "Running", "Billed from", "Open on the Routing tab", "qs-count"):
        assert gone not in h, gone
    assert 'class="qs-kick">Quick Switch</div><h2 class="qs-h" id="qsTitle">Choose the model for each task</h2>' in h
    assert "Choose models for new requests" not in h and "SkyrimNet has sent" not in h


@needs_node
def test_voice_is_a_muted_label_managed_locally_or_on_another_device():
    h = card(data(many(1)))
    assert '<span class="qs-static">Managed locally</span>' in h
    ov = {"v2": {"models": [{"key": "voice", "location": "MSI"}], "tasks": []}}
    h2 = card(data(many(1)), "global.ovShape = r => r;\n", ov)
    assert '<span class="qs-static">Managed on MSI</span>' in h2


@needs_node
def test_the_setup_steps_show_only_before_skyrimnet_has_sent_anything():
    pre = "global.SN_STEPS = ['one', 'two', 'three'];\n"
    none = card(data([entry("t0", "Task 0", ai("m"), card="not-seen"), entry("t1", "Task 1", ai("m"), card="not-seen")]), pre)
    assert 'id="qsSetupCard"' in none and "Set SkyrimNet up once" in none and "<li>one</li><li>two</li><li>three</li>" in none
    some = card(data([entry("t0", "Task 0", ai("m"), card="not-seen"), entry("t1", "Task 1", ai("m"), card="managed")]), pre)
    assert "qsSetupCard" not in some and "Set SkyrimNet up once" not in some and "SkyrimNet setup" not in some, "gone once any task has been received: no fold line, no link"


@needs_node
def test_the_slim_line_has_search_and_presets_and_the_first_heading_has_the_table_buttons():
    h = card(data(many(6)), "qp.st = { presets: [], current: null };\n")
    bar = h[h.index('<div class="qs-slim">'):h.index('<div id="qsBody">')]
    order = ["Search tasks...", ">Preset<", "No presets yet", "Save as new preset", 'class="qs-vd"', ">Undo</button>"]
    pos = [bar.index(x) for x in order]
    assert pos == sorted(pos), "search, the presets, a small gap, Undo"
    assert "Manage presets" not in bar and "Save as preset" not in bar and "Undo last change" not in bar and "Set several at once" not in bar and "In use only" not in bar
    assert 'disabled>Undo</button>' in bar, "nothing to undo yet: outlined and disabled"
    head = h[h.index('<div class="qs-hbar">'):h.index("</tr>", h.index('<div class="qs-hbar">'))]
    order = ["Core SkyrimNet", ">By section<", ">By service<", ">A–Z<", "Set several at once", "In use only"]
    pos = [head.index(x) for x in order]
    assert pos == sorted(pos), "the view switch and the two table buttons at the right of the first heading"
    assert h.count("In use only</button>") == 1, "one place only"
    undo = card(data(many(2), undo={"available": True, "what": "Dialogue changed", "note": "Reverts your last model change."}), "qp.st = { presets: [], current: null };\n")
    assert 'onclick="qpUndo()"' in undo and "Reverts your last model change." in undo


@needs_node
def test_manage_presets_is_the_last_row_of_the_preset_list():
    out = node(script("qp.st = { presets: [{id: 'a', name: 'Night'}], current: null }; qsCard({}); qpOpen(); qsListHtml(); console.log(JSON.stringify(qs.items.map(i => i.name)));", data(many(1))))
    assert out == ["Night", "Manage presets"]
    out2 = node(script("qp.st = { presets: [], current: null }; qsCard({}); qpOpen(); qsListHtml(); console.log(JSON.stringify(qs.items.map(i => i.name)));", data(many(1))))
    assert out2 == ["Manage presets"]


@needs_node
def test_not_turned_on_is_the_accent_bar_card_with_one_solid_button():
    h = node(script("wc.st = { quickSwitch: false }; console.log(JSON.stringify(qsCard({})));", data(many(1))))
    assert "<b>Quick Switch is off</b> Quick Switch isn’t turned on yet." in h and "Turn it on</button>" in h and "Not now</button>" in h and "qs-slim" not in h
    assert 'class="primary" onclick="wcOpen(' in h and h.count('class="primary"') == 1, "one solid button"
    assert "mp-card wc-qs-off" in welcome_ui.JS, "the not-turned-on card uses the shared steps look (steps_ui.py)"


# ---- "Choose a job for <model>" ----
def job_script(body, tasks=None):
    t = tasks or [entry("dialogue", "Dialogue", ai("m1", "DeepSeek")), entry("memory", "Memory", ai("m2", "DeepSeek"))]
    pre = ("global.shown = []; global.showMainTab = t => shown.push(t);\n"
           "global.respond = (url, body) => url.indexOf('/set') >= 0 ? { ok: true, status: 200, data: Object.assign({}, qs.d, { stamp: 's2' }) } : { ok: true, status: 200, data: {} };\n"
           "for (const k of ['dialogue', 'memory', 'everything_else']) qs.opts[k] = { data: " + json.dumps(OPTS) + ", at: Date.now() };\n")
    return script(pre + body, data(t))


@needs_node
def test_choose_a_job_opens_the_tab_and_shows_the_card_with_every_task_and_everything_else_last():
    out = node(job_script("""
async function main() {
  await qsChooseJobFor({ service: 'claude', model: 'claude-opus-5-5', label: 'Opus 5.5' });
  console.log(JSON.stringify({ shown, html: qsCard({}), changes: calls.filter(c => c.url.indexOf('/set') >= 0).length }));
}
main();"""))
    h = out["html"]
    assert out["shown"] == ["qswitch"] and out["changes"] == 0, "it turns nothing on and changes nothing by itself"
    assert "Choose a job for Opus 5.5" in h and "claude-opus-5-5 &middot; claude".replace("&middot;", "·") in h
    opts_ = re.findall(r'<option value="([^"]*)"[^>]*>([^<]+)</option>', h[h.index('id="qsJobSel"'):h.index("</select>")])
    assert opts_[0][1] == "Choose a job" and [o[1] for o in opts_[1:]] == ["Dialogue", "Memory", "Everything else"]
    assert h.index("qsJobBox") < h.index('class="qs-slim"'), "the card is at the top"
    assert 'class="primary" disabled onclick="qsJobUse()">Use</button><button type="button" class="ghost" onclick="qsJobCancel()">Cancel</button>' in h
    assert "set several at once</a>" in h


@needs_node
def test_use_sets_the_first_choice_through_the_same_code_closes_the_card_and_tints_the_row():
    out = node(job_script("""
async function main() {
  await qsChooseJobFor({ service: 'claude', model: 'claude-opus-5-5', label: 'Opus 5.5' });
  qsJobPick('memory');
  await qsJobUse();
  const setCalls = calls.filter(c => c.url.indexOf('/set') >= 0).map(c => c.body);
  console.log(JSON.stringify({ setCalls, job: qs.job, flash: qs.flash, html: qsCard({}), urls: calls.map(c => c.url) }));
}
main();"""))
    assert out["setCalls"] == [{"stamp": "s1", "tasks": ["memory"], "service": "Claude", "model": "claude-opus-5-5", "useFirst": True}], "the very call a table picker makes (so the same undo entry)"
    assert out["urls"] == ["/config/task-choices/set"] and out["job"] is None and "qsJobBox" not in out["html"], "the card closes"
    assert out["flash"]["key"] == "memory" and '<tr class="qs-flash">' in out["html"] and "✓ Now answers Memory" in out["html"]


@needs_node
def test_the_tint_goes_away_after_a_few_seconds():
    out = node(job_script("""
global.timers = []; global.setTimeout = (f, ms) => { timers.push([f, ms]); return timers.length; };
async function main() {
  await qsChooseJobFor({ service: 'claude', model: 'claude-opus-5-5', label: 'Opus 5.5' });
  qsJobPick('memory'); await qsJobUse();
  const had = qs.flash && qs.flash.key; const t = timers.filter(x => x[1] >= 3000 && x[1] <= 10000);
  t.forEach(x => x[0]());
  console.log(JSON.stringify({ had, after: qs.flash }));
}
main();"""))
    assert out["had"] == "memory" and out["after"] is None


@needs_node
def test_cancel_leaving_the_tab_or_asking_again_closes_the_card():
    out = node(job_script("""
async function main() {
  const r = {};
  await qsChooseJobFor({ service: 'claude', model: 'claude-opus-5-5', label: 'Opus 5.5' }); qsJobCancel(); r.cancel = qs.job;
  await qsChooseJobFor({ service: 'claude', model: 'claude-opus-5-5', label: 'Opus 5.5' }); r.left = 'x';
  await qsChooseJobFor({ service: 'claude', model: 'claude-opus-5-5', label: 'Opus 5.5' }); qsJobPick('memory');
  await qsChooseJobFor({ service: 'claude', model: 'claude-sonnet-5-5', label: 'Sonnet 5.5' }); r.again = { label: qs.job.label, task: qs.job.task };
  console.log(JSON.stringify(r));
}
main();"""))
    assert out == {"cancel": None, "left": "x", "again": {"label": "Sonnet 5.5", "task": ""}}
    import quick_switch_tab_ui
    assert "qs.job = null; qs.flash = null;" in quick_switch_tab_ui.JS.split("function qsTabClosed()")[1].split(chr(10))[0], "leaving the tab closes the card"


@needs_node
def test_a_service_that_is_not_set_up_says_so_in_one_amber_line_and_changes_nothing():
    out = node(job_script("""
async function main() {
  await qsChooseJobFor({ service: 'nano', model: 'nano-gpt/some-model', label: 'Some model' });
  qsJobPick('memory'); await qsJobUse();
  console.log(JSON.stringify({ setCalls: calls.filter(c => c.url.indexOf('/set') >= 0).length, warn: qs.job.warn, html: qsCard({}) }));
}
main();"""))
    assert out["setCalls"] == 0 and "isn’t set up yet, so nothing changed. Set it up in **Providers** first." in out["warn"]
    assert out["html"].count('<b class="mp-wl-lead">Service not set up</b>') == 1 and "lm-warn" in out["html"]


@needs_node
def test_set_several_at_once_from_the_card_opens_the_panel():
    out = node(job_script("""
async function main() { await qsChooseJobFor({ service: 'claude', model: 'claude-opus-5-5', label: 'Opus 5.5' }); qsJobSeveral(); console.log(JSON.stringify({ job: qs.job, several: !!qs.several })); }
main();"""))
    assert out == {"job": None, "several": True}


def test_colours_come_from_the_theme_only():
    src = quick_switch_ui.CSS + quick_switch_ui.JS
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b|rgb\(|hsl\(", src)


# ---- the tidy-up (2026-12-04, design/mockup-quick-switch-page.html "Revision 2026-12-04: tidy-up") ----
def _rows(h):
    body = h[h.index('class="qs-hbar"'):h.index(">Decisions<")]
    return re.findall(r'<div class="qs-tn">(?:<button[^>]*><span[^>]*></span>)?<b>([^<]+)</b>', body)


def _mod(key, label, model="m", service="DeepSeek", family=None, **kw):
    return entry(key, label, ai(model, service), addon=True, family={"id": family, "name": family} if family else None, **kw)


def _sever(model="m"):
    return [entry("memory", "Memory", ai("m", "Claude")), _mod("sever_banter", "SEVER · Banter", family="SEVER"), _mod("sever_stories", "SEVER · Stories", model, family="SEVER")]


@needs_node
def test_in_use_only_shows_every_task_asked_for_lately_and_says_so_when_there_is_none():
    out = node(script("""
const r = {};
qs.all = false; r.some = qsCard({}); qsAll(); r.all = qsCard({}); qsAll();
ovLast = { v2: { asked: [] } }; r.none = qsCard({});
qsTQSet('Task 1'); r.search = qsCard({});
console.log(JSON.stringify(r));""", data(many(8)), {"v2": {"asked": ["t0", "t1", "t2", "t5", "t6", "t7"]}}))
    assert _rows(out["some"]) == ["Task 0", "Task 1", "Task 2", "Task 5", "Task 6", "Task 7"], "all of them, not the four busiest"
    assert 'class="ghost on" aria-pressed="true" onclick="qsAll()">In use only</button>' in out["some"]
    assert len(_rows(out["all"])) == 8 and 'class="ghost" aria-pressed="false" onclick="qsAll()">In use only</button>' in out["all"], "the label stays the same"
    assert "No tasks asked for lately." in out["none"] and ">In use only</button>" in out["none"] and not _rows(out["none"])
    assert _rows(out["search"]) == ["Task 1"], "a search looks at every task"


@needs_node
def test_the_three_views_and_the_choice_is_remembered():
    ts = [entry("memory", "Memory", ai("m", "Claude")), entry("combat", "Combat", ai("m", "DeepSeek")), entry("meta", "Meta", ai("m", "Claude"), backups=[ai("n", "Gemini")]),
          _mod("bioforge", "Bioforge", service="Claude")]
    out = node(script("""
const kept = {}; global.localStorage = { getItem: k => kept[k] || null, setItem: (k, v) => { kept[k] = v; } };
const r = {};
r.section = qsCard({}); qsView('service'); r.service = qsCard({}); qsView('az'); r.az = qsCard({}); r.kept = kept.qsView;
console.log(JSON.stringify(r));""", data(ts)))
    assert HEADS.findall(out["section"])[:2] == [("Core SkyrimNet", "3"), ("Mod tasks", "1")] and _rows(out["section"]) == ["Combat", "Memory", "Meta", "Bioforge"]
    assert HEADS.findall(out["service"])[:3] == [("Claude", "2"), ("DeepSeek", "1"), ("Routed or more than one", "1")] and _rows(out["service"]) == ["Bioforge", "Memory", "Combat", "Meta"]
    assert HEADS.findall(out["az"])[0] == ("Tasks", "4") and _rows(out["az"]) == ["Bioforge", "Combat", "Memory", "Meta"]
    assert '<span class="qs-slug">bioforge</span>' in out["section"] and '<span class="qs-slug">memory</span>' not in out["section"], "a mod task keeps its real name under it"
    assert out["kept"] == '"az"'


@needs_node
def test_a_new_task_waiting_for_a_decision_is_above_every_band():
    out = node(script("""
global.ntPending = k => k === 'sever_stories'; const r = {};
for (const v of ['section', 'service', 'az']) { qsView(v); r[v] = qsCard({}); }
console.log(JSON.stringify(r));""", data(_sever())))
    for h in out.values():
        assert h.index("SEVER · Stories") < h.index('class="qs-head"')


@needs_node
def test_a_family_on_one_model_is_one_row_that_opens_and_changes_every_task_at_once():
    out = node(script("""
const sent = []; global.fetch = async (u, o) => { if (o) sent.push(JSON.parse(o.body)); return { ok: true, status: 200, json: async () => (o ? qs.d : { services: [] }) }; };
const r = {};
r.closed = qsCard({});
const ri = qsReg.findIndex(t => t.members);
qsFamily(ri); r.open = qsCard({}); qsFamily(qsReg.findIndex(t => t.members));
qsTQSet('sever'); r.search = qsCard({}); qsTQSet('');
qsView('az'); r.az = qsCard({}); qsView('section');
qs.all = false; ovLast = { v2: { asked: ['sever_banter', 'sever_stories'] } }; r.inuse = qsCard({}); qs.all = true;
qsCard({}); const row = qsReg.findIndex(t => t.members), key = qsReg[row].key;
qsOpen(row, 'model'); qs.items = [{ id: 'n' }];
(async () => { qsPick(0); await new Promise(f => setTimeout(f, 20)); r.sent = sent; console.log(JSON.stringify(r)); process.exit(0); })();""", data(_sever())))
    assert _rows(out["closed"]) == ["Memory", "SEVER"] and "<small>all 2 tasks</small>" in out["closed"] and 'aria-expanded="false" onclick="qsFamily(' in out["closed"]
    assert HEADS.findall(out["closed"])[1] == ("Mod tasks", "2"), "the band counts tasks"
    assert _rows(out["open"]) == ["Memory", "SEVER", "SEVER · Banter", "SEVER · Stories"] and out["open"].count('class="qs-kid"') == 2
    for k in ("search", "az", "inuse"):
        assert "all 2 tasks" not in out[k] and "SEVER · Banter" in out[k], k
    assert len(out["sent"]) == 1 and out["sent"][0]["tasks"] == ["sever_banter", "sever_stories"], "one request, so one Undo step"


@needs_node
def test_a_family_whose_tasks_differ_is_separate_rows_and_changing_one_keeps_them_on_screen():
    assert _rows(card(data(_sever("other")))) == ["Memory", "SEVER · Banter", "SEVER · Stories"]
    locked = _sever()
    locked[1]["setInRouting"] = True
    assert "all 2 tasks" not in card(data(locked))
    out = node(script("""
const same = JSON.parse(JSON.stringify(qs.d)); same.tasks[2].first = same.tasks[1].first;
global.fetch = async () => ({ ok: true, status: 200, json: async () => same });
(async () => { qsCard({}); await qsCommit('sever_stories', 'DeepSeek', 'm', false); console.log(JSON.stringify(qsCard({}))); process.exit(0); })();""", data(_sever("other"))))
    assert _rows(out) == ["Memory", "SEVER", "SEVER · Banter", "SEVER · Stories"], "they match again, and nothing jumps shut"


@needs_node
def test_set_several_lists_skyrimnets_tasks_then_the_add_on_tasks_each_a_to_z():
    ts = [entry("memory", "Memory", ai("m")), _mod("sever_banter", "SEVER · Banter"), entry("combat", "Combat", ai("m")), _mod("bioforge", "Bioforge")]
    h = node(script("qsSeveralToggle(); console.log(JSON.stringify(qsCard({})));", data(ts)))
    p = h[h.index('class="qs-several"'):]
    assert ">Select all</a> <span class=\"qs-sdot\">·</span> <a" in p and ">Clear</a>" in p and 'type="checkbox" onchange="qsTickAll' not in p, "Select all · Clear on the step line, not a box"
    assert p.index(">SkyrimNet’s tasks<") < p.index(">Combat<") < p.index(">Memory<") < p.index(">Add-on tasks (2)<") < p.index(">Bioforge<") < p.index(">SEVER · Banter<")
    assert '<label title="sever_banter">' in p, "the real name is the hover"
    assert h.index('class="qs-hbar"') < h.index('class="qs-several"') < h.index('<div class="qs-tn">'), "it opens right under the first heading"
    assert 'class="ghost on" aria-pressed="true" onclick="qsSeveralToggle()">Set several at once' in h and 'onclick="qsSeveralToggle()">Cancel</button>' in h


def _routes(n):
    return [{"key": f"custom.{i:08x}", "name": name, "models": models} for i, (name, models) in enumerate([("companion", ["claude-sonnet-5-5", "deepseek-flash"]), ("guards", ["deepseek-flash"]), ("merchants", []), ("thieves", ["qwen"])][:n])]


@needs_node
def test_custom_routes_have_their_own_band_of_read_only_rows():
    out = node(script("""
global.shown = []; global.showMainTab = t => shown.push(t); global.fmOpenTask = k => shown.push(k);
const r = {};
r.all = qsCard({});
qsTQSet('guard'); r.search = qsCard({}); qsTQSet('zzz'); r.none = qsCard({}); qsTQSet('');
qsEditCustom('custom.00000001'); r.shown = shown;
console.log(JSON.stringify(r));""", data(many(6), customRoutes=_routes(4))))
    a = out["all"]
    assert HEADS.findall(a)[1] == ("Custom routes", "4") and a.index(">Custom routes<") < a.index(">Decisions<")
    rows = re.findall(r'<tr class="qs-crow">(.*?)</tr>', a)
    assert len(rows) == 4 and "claude-sonnet-5-5 and 1 more" in rows[0] and "No models yet" in rows[2]
    assert all(">Edit in Routing</button>" in x and '<span class="qs-static">Set in Routing</span>' in x and "qs-sel" not in x for x in rows)
    assert re.findall(r'<tr class="qs-crow"><td class="ov-wrap"><div class="qs-tn"><b>([^<]+)</b>', out["search"]) == ["guards"]
    assert "qs-crow" not in out["none"] and "No matching tasks" in out["none"]
    assert out["shown"] == ["routing", "custom.00000001"], "Edit in Routing opens that route"
    assert "qs-crow" not in card(data(many(6))) and "qs-crow" not in card(data(many(6), customRoutes=[]))
