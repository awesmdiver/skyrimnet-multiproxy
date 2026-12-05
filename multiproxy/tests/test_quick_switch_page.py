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


@needs_node
def test_the_table_has_three_columns_the_four_groups_and_no_now_or_details():
    h = card(data(many(6)))
    assert re.findall(r"<th>([^<]+)</th>", h) == ["Task", "Service", "Model"]
    heads = re.findall(r'<tr class="qs-head"><td colspan="3">(?:<div class="qs-hbar"><span>)?([^<]+)(?:<span class="qs-count">([^<]+)</span>)?', h)
    assert heads == [("Tasks", "4 of 6"), ("Decisions", ""), ("Voice", ""), ("Fallback", "")]
    assert h.index(">Fallback<") < h.index("Everything else") and "Handles any task without its own choice" in h
    for gone in ("qs-now", ">Now<", "Details", "Hide details", "ov-dot", "qs-detail", "Start</button>", "Shut down", "Running", "Billed from", "Open on the Routing tab"):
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
def test_the_slim_line_has_search_and_presets_and_the_tasks_heading_has_several_and_show_all():
    h = card(data(many(6)), "qp.st = { presets: [], current: null };\n")
    bar = h[h.index('<div class="qs-slim">'):h.index('<div id="qsBody">')]
    order = ["Search tasks...", ">Preset<", "No presets yet", "Save as new preset", 'class="qs-vd"', ">Undo</button>"]
    pos = [bar.index(x) for x in order]
    assert pos == sorted(pos), "search, the presets, a small gap, Undo"
    assert "Manage presets" not in bar and "Save as preset" not in bar and "Undo last change" not in bar and "Set several at once" not in bar and "Show all" not in bar
    assert 'disabled>Undo</button>' in bar, "nothing to undo yet: outlined and disabled"
    head = h[h.index('<div class="qs-hbar">'):h.index("</tr>", h.index('<div class="qs-hbar">'))]
    assert head.index("Tasks") < head.index("Set several at once") < head.index("Show all 6 tasks"), "the two table buttons at the right of the Tasks row"
    assert h.count("Show all") == 1, "one place only"
    assert "Show all" not in card(data(many(3)), "qp.st = { presets: [], current: null };\n")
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
def _pill(h):
    return re.search(r'<div class="qs-hbar"><span>Tasks<span class="qs-count">([^<]+)</span>', h).group(1)


def _rows(h):
    body = h[h.index('class="qs-hbar"'):h.index(">Decisions<")]
    return re.findall(r'<div class="qs-tn"><b>([^<]+)</b>', body)


@needs_node
def test_the_count_tells_the_truth_and_the_toggle_says_what_it_does():
    out = node(script("""
const r = {};
r.cut = qsCard({}); qsAll(); r.all = qsCard({}); qsAll();
qsTQSet('Task 1'); r.search = qsCard({}); qsTQSet('');
qsSeveralToggle(); r.open = qsCard({});
console.log(JSON.stringify(r));""", data(many(6))))
    assert _pill(out["cut"]) == "4 of 6" and len(_rows(out["cut"])) == 4 and ">Show all 6 tasks</button>" in out["cut"]
    assert _pill(out["all"]) == "6" and len(_rows(out["all"])) == 6 and ">Show only the 4 in use</button>" in out["all"]
    assert _pill(out["search"]) == "1 of 6" and _rows(out["search"]) == ["Task 1"], "a search counts the rows it leaves"
    assert _pill(card(data(many(3)))) == "3", "nothing cut down: just the number"
    o = out["open"]
    assert 'class="ghost on" aria-pressed="true" onclick="qsSeveralToggle()">Set several at once' in o, "its button shows it is open"
    assert o.index('class="qs-hbar"') < o.index('class="qs-several"') < o.index('<div class="qs-tn"><b>'), "it opens right under the Tasks heading"
    assert "qsCloseAll(true)" not in o and 'onclick="qsSeveralToggle()">Cancel</button>' in o, "no Close at the top right; Cancel stays next to Apply"
    assert '<button type="button" class="qs-sel" aria-haspopup="listbox" aria-label="Service" onclick="qsSeveralOpen(\'service\')"><span>Choose service…</span>' in o and "<span>Choose model…</span>" in o


@needs_node
def test_set_several_lists_skyrimnets_tasks_then_the_add_on_tasks_each_a_to_z():
    ts = [entry("memory", "Memory", ai("m")), entry("sever_banter", "sever_banter", ai("m"), addon=True), entry("combat", "Combat", ai("m")), entry("bioforge", "bioforge", ai("m"), addon=True)]
    h = node(script("qsSeveralToggle(); console.log(JSON.stringify(qsCard({})));", data(ts)))
    p = h[h.index('class="qs-several"'):]
    assert ">Select all</a> <span class=\"qs-sdot\">·</span> <a" in p and ">Clear</a>" in p and 'type="checkbox" onchange="qsTickAll' not in p, "Select all · Clear on the step line, not a box"
    assert p.index(">SkyrimNet’s tasks<") < p.index(">Combat<") < p.index(">Memory<") < p.index(">Add-on tasks (2)<") < p.index(">bioforge<") < p.index(">sever_banter<")
    assert '<div class="qs-grid qs-mono">' in p


def _routes(n):
    return [{"key": f"custom.{i:08x}", "name": name, "models": models} for i, (name, models) in enumerate([("companion", ["claude-sonnet-5-5", "deepseek-flash"]), ("guards", ["deepseek-flash"]), ("merchants", []), ("thieves", ["qwen"])][:n])]


@needs_node
def test_custom_routes_are_one_closed_row_that_opens_to_read_only_rows():
    out = node(script("""
global.shown = []; global.showMainTab = t => shown.push(t); global.fmOpenTask = k => shown.push(k);
const r = {};
r.closed = qsCard({}); qsCustomToggle(); r.open = qsCard({}); qsCustomToggle();
qsTQSet('guard'); r.search = qsCard({}); qsTQSet('zzz'); r.none = qsCard({}); qsTQSet('');
qsEditCustom('custom.00000001'); r.shown = shown;
console.log(JSON.stringify(r));""", data(many(6), customRoutes=_routes(4))))
    c = out["closed"]
    row = c[c.index('class="qs-crow"'):c.index("</tr>", c.index('class="qs-crow"'))]
    assert 'aria-expanded="false"' in row and "<b>Custom routes</b></button><span class=\"qs-count\">4</span>" in row and '<span class="qs-static">Set in Routing</span>' in row
    assert "companion, guards, merchants and 1 more" in row and ">Edit in Routing</button>" in row and "custom.00000000" in row
    assert c.index('class="qs-crow"') > c.rindex('<div class="qs-tn"><b>Task') and c.index('class="qs-crow"') < c.index(">Decisions<"), "after SkyrimNet's tasks"
    assert "qs-csub" not in c and _pill(c) == "5 of 7", "closed by default; one row in the count"
    for gone in ("qs-sel", "qsMulti(", "Switch back"):
        assert gone not in row
    o = out["open"]
    subs = re.findall(r'<tr class="qs-csub">(.*?)</tr>', o)
    assert len(subs) == 4 and 'aria-expanded="true"' in o
    assert "claude-sonnet-5-5 and 1 more" in subs[0] and "No models yet" in subs[2] and all(">Edit</button>" in s and "qs-sel" not in s for s in subs), "read-only, each with its own Edit"
    assert "qsEditCustom('custom.00000001')" in subs[1]
    s = out["search"]
    assert re.findall(r'<tr class="qs-csub"><td class="ov-wrap"><div class="qs-plain" title="([^"]+)"', s) == ["guards"], "a search opens the row and shows the matches"
    assert "qs-crow" not in out["none"]
    assert out["shown"] == ["routing", "custom.00000001"], "Edit opens that route in Routing"
    assert "qs-crow" not in card(data(many(6))) and "qs-crow" not in card(data(many(6), customRoutes=[])), "no row when there are none"
