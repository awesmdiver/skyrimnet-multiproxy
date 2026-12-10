"""The Quick switch card (2026-11-22, Quick switch part 2; on its own tab since the same day, quick_switch_tab_ui.py): what answers each SkyrimNet task, changed right there.

It replaces the read-only "Which AI handles each task" table. The data is `GET /config/task-choices` (task_choices.py: the one shared setting, with its version stamp), the lists the
pickers show are `GET /config/task-choices/options`, and a change is `POST /config/task-choices/set`: a picked model is applied at once. Nothing is stored here: the card reads and writes the same Routing, Decisions and Voice settings the other tabs do.

The words that come from the server (a row's state, what it costs, "Takes turns", "Let MultiProxy manage", the stale-tab line) are drawn as they arrive, never retyped. The few words
that live here are in QS_WORDS below, one place. Strings here are drafts: the design side runs them through a Gemini pass.

Both scripts below are joined into `overview_ui` (they share its helpers `esc`, `ovDot`, `ovMoreLink`, `ovGo`, `ovJumps`, `ovActs`, `ovRepaint`), so the page and the tests load one script.
"""

CSS = r"""
  /* Quick switch card (2026-11-22) -- qs-* classes */
  .qs-note { color:var(--muted); font-size:0.85rem; margin:0 0 8px; white-space:pre-line }
  .qs-bar { display:flex; flex-wrap:wrap; align-items:center; gap:8px 16px; margin:0 0 8px }
  .qs-bar input[type=search] { width:14rem }
  .qs-page { padding:16px 18px }
  .qs-wait { min-height:1.8rem } .qs-wait .mp-wl { margin:0 }
  .qs-kick { font-size:0.68rem; letter-spacing:0.14em; text-transform:uppercase; color:var(--accent-text, var(--accent)); font-weight:700; margin:0 0 4px }
  .qs-h { font-size:1.2rem; font-weight:600; margin:0 0 12px }
  .qs-slim { display:flex; justify-content:space-between; align-items:center; gap:10px 14px; flex-wrap:wrap; margin:0 0 10px }
  .qs-slim .qs-l, .qs-slim .qs-r { display:flex; align-items:center; gap:8px; flex-wrap:wrap }
  .qs-slim .qs-lab { color:var(--muted); font-size:0.88rem }
  .qs-slim .qp-sel { width:auto; min-width:11rem }
  .qs-slim button.ghost { white-space:nowrap }
  .qs-slim #qsTQ { width:9.75rem }          /* the line still fits with "Make a SkyrimNet preset" in it */
  .qs-tw { background:color-mix(in srgb, var(--accent) 3%, var(--panel)); border:1px solid var(--line); border-radius:10px; overflow-x:auto }
  .qs-tw .ov-table { margin:0; border:0 }
  .qs-table td, .qs-table th { vertical-align:middle }
  .qs-table th { background:color-mix(in srgb, var(--accent) 12%, var(--panel2)); color:var(--accent-text, var(--accent)); font-size:0.68rem; letter-spacing:0.1em; text-transform:uppercase; padding:8px 14px; white-space:nowrap }
  .qs-table td { padding:9px 14px }
  /* Task, Service and Model have their own narrow widths; the empty last column takes the rest, so a task and its model sit close together (design/mockup-quick-switch-grouping.html) */
  .qs-table { min-width:36rem }          /* narrow screens scroll the table sideways (the page's own rule for tables) instead of squeezing a column to one letter */
  .qs-table th:nth-child(1) { width:26% } .qs-table th:nth-child(2) { width:24% }          /* (the tables without a colgroup: presets, the welcome pop-up) */
  .qs-tw .qs-table { table-layout:fixed } .qs-tw .qs-table th:nth-child(n) { width:auto }
  .qs-table col.t { width:17rem } .qs-table col.s { width:14rem } .qs-table col.m { width:24rem }
  .qs-tw { container-type:inline-size }
  @container (width <= 58rem) { .qs-table col.t { width:30% } .qs-table col.s { width:26% } .qs-table col.m { width:44% } .qs-table col.r { width:0 } .qs-table th:last-child, .qs-table tr > td.qs-rest { padding:0 } }
  .qs-table tr.qs-head td { background:color-mix(in srgb, var(--accent) 3%, var(--panel)); color:var(--accent-text, var(--accent)); font-size:0.7rem; font-weight:700; letter-spacing:0.1em; text-transform:uppercase; padding:7px 14px }
  .qs-n { margin-left:8px; color:var(--muted); font-weight:600; letter-spacing:0 }
  .qs-slug { display:block; color:var(--muted); font:400 0.74rem/1.3 ui-monospace, Consolas, monospace; overflow-wrap:anywhere }
  .qs-tn .qs-chev ~ small { padding-left:18px }
  .qs-table tr.qs-kid td:first-child { padding-left:34px }
  .qs-tn small { display:block; color:var(--muted); font-size:0.78rem; font-weight:400 }
  .qs-static { display:inline-block; color:var(--muted); background:color-mix(in srgb, var(--text) 3%, transparent); border:1px solid var(--line); border-radius:6px; padding:5px 10px; font-size:0.84rem }
  .qs-table tr.qs-flash td { background:color-mix(in srgb, var(--accent) 10%, var(--panel)) }
  .qs-ok { color:var(--ok); font-weight:600; font-size:0.85rem; margin-left:12px; white-space:nowrap }
  .qs-modelcell { display:flex; align-items:center; flex-wrap:wrap; gap:4px }
  .qs-modelcell .qs-sel { flex:1 1 12rem } .qs-modelcell .qs-plain:first-child { flex:1 1 10rem }
  .qs-modelcell button.ghost { font-size:0.78rem; padding:3px 12px; margin-left:auto }
  #qsSetupCard, #qsJobBox { margin:0 0 12px }          /* (the look is steps_ui.py's: mp-card) */
  .qs-job { display:flex; align-items:center; gap:8px 10px; flex-wrap:wrap; margin-top:10px }
  .qs-job select { min-width:16rem }
  .qs-sel { display:flex; justify-content:space-between; align-items:center; gap:8px; width:100%; padding:7px 12px; border:1px solid var(--line); border-radius:8px; background:var(--bg); color:var(--text); font:inherit; font-size:0.88rem; text-align:left; cursor:pointer }
  .qs-sel:hover { border-color:var(--accent); background:var(--bg) }          /* an outline only: the page's own button:hover would fill it with the accent */
  /* A task with two or more models (2026-11-28, design/mockup-quick-switch-two-model-row.html): a line and Change; opened, one line per model with its own menus */
  .qs-multiline { display:flex; justify-content:space-between; align-items:center; gap:8px 12px; flex-wrap:wrap }
  .qs-table tr.qs-multi td { background:color-mix(in srgb, var(--text) 3%, var(--panel)) }
  .qs-panel { border:1px solid var(--line); border-left:3px solid var(--accent); border-radius:9px; background:var(--panel); padding:12px 14px }
  .qs-mrow { display:grid; grid-template-columns:1.6rem minmax(0, 1fr) minmax(0, 2.2fr) auto; gap:10px; align-items:center; margin-bottom:8px }
  .qs-mrow .n { color:var(--muted); font-weight:700; text-align:center }
  @media (width <= 800px) { .qs-mrow { grid-template-columns:1fr } }
  .qs-mfoot { display:flex; justify-content:space-between; align-items:center; gap:10px 14px; flex-wrap:wrap; border-top:1px solid var(--line); padding-top:12px; margin-top:4px }
  .qs-how { display:flex; gap:10px; align-items:center; flex-wrap:wrap }
  .qs-how .qs-lab { color:var(--muted); font-size:0.88rem }
  .qs-seg { display:inline-flex; gap:2px; flex-wrap:wrap; background:var(--bg); border:1px solid var(--line); border-radius:8px; padding:3px }
  .qs-seg button { border:1px solid transparent; background:transparent; color:var(--body, var(--text)); border-radius:6px; padding:4px 12px; font:inherit; font-size:0.84rem; cursor:pointer }
  .qs-seg button.on { border-color:var(--accent); font-weight:600; color:var(--text) }
  .qs-seg button:hover { background:transparent; border-color:var(--accent) }
  .qs-seg button:focus-visible { outline:2px solid var(--accent); outline-offset:1px }
  .qs-sel:focus-visible { outline:2px solid var(--accent); outline-offset:2px }
  .qs-sel span:first-child { min-width:0; overflow-wrap:anywhere }          /* a long name wraps: nothing in a row is cut off */
  .qs-sel .m { color:var(--muted); flex:0 0 auto }
  .qs-sel.qs-gone span:first-child { color:var(--warn-text) }
  .qs-plain { padding:7px 13px; color:var(--muted); min-width:0; overflow-wrap:anywhere }          /* starts where the text inside a drop-down starts: 1px border + 12px padding */
  .qs-now { color:var(--muted); font-size:0.85rem }
  .qs-sub { color:var(--muted); font-size:0.78rem; margin-top:2px; white-space:normal }
  .qs-table tr.qs-pick td, .qs-table tr.qs-line td, .qs-table tr.qs-detail td { background:color-mix(in srgb, var(--text) 3%, var(--panel)) }
  .qs-pickbox { padding:0 }
  .ov-table:has(.qs-pickbox) { margin:0 0 10px }          /* a list opened by itself (the preset list) has the page's normal gap before the next control */
  .qs-pickbox input[type=search] { width:100%; margin:0 0 6px }
  .qs-pickhead { color:var(--muted); font-size:0.78rem; margin:0 0 4px; display:flex; justify-content:space-between; align-items:baseline; gap:12px }
  .qs-closelnk { font-size:0.82rem; cursor:pointer; white-space:nowrap }
  .qs-list { position:relative; max-height:274px; overflow-y:auto; border:1px solid var(--line); border-radius:8px; background:var(--bg) }
  .qs-spacer { position:relative; width:100% }
  .qs-opt { position:absolute; left:0; right:0; height:34px; display:flex; justify-content:space-between; align-items:center; gap:12px; padding:0 12px; cursor:pointer; font-size:0.88rem }
  .qs-opt span:first-child { min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap }
  .qs-opt span:last-child { color:var(--muted); font-size:0.78rem; flex:0 0 auto; white-space:nowrap }
  .qs-opt.qs-hl { background:color-mix(in srgb, var(--accent) 18%, var(--bg)) }
  .qs-opt.qs-cur span:first-child { font-weight:600 }
  .qs-opt.qs-off { opacity:0.55; cursor:default }
  .qs-empty { padding:6px 12px; color:var(--muted); font-size:0.88rem }
  /* Set several at once (2026-12-04 tidy-up): opens under the Tasks heading; the tasks in a grid, SkyrimNet's first, then the add-on tasks, each group A to Z */
  .qs-several { padding:14px 16px; background:var(--panel); border:1px solid var(--line); border-left:3px solid var(--accent); border-radius:8px; text-transform:none; letter-spacing:0; font-weight:400; font-size:0.9rem; color:var(--text) }
  .qs-sstep { display:flex; justify-content:space-between; align-items:baseline; gap:8px 14px; flex-wrap:wrap; color:var(--body, var(--text)); font-size:0.86rem; margin:12px 0 6px }
  .qs-sstep .lm-link { font-size:0.84rem; cursor:pointer }
  .qs-sstep .qs-sdot { color:var(--muted) }
  .qs-sgl { font-size:0.68rem; letter-spacing:0.1em; text-transform:uppercase; color:var(--muted); font-weight:700; margin:10px 0 6px }
  .qs-grid { display:grid; grid-template-columns:repeat(auto-fill, minmax(13rem, 1fr)); gap:6px 14px }
  .qs-grid label { display:flex; align-items:center; gap:7px; font-size:0.86rem; min-width:0 }
  .qs-grid label span { min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap }
  .qs-table tr.qs-srow td { padding:8px 14px 12px; background:color-mix(in srgb, var(--accent) 3%, var(--panel)) }
  /* the Tasks heading carries the two table buttons (2026-12-04) */
  .qs-hbar { display:flex; justify-content:space-between; align-items:center; gap:6px 12px; flex-wrap:wrap }
  .qs-hbar > span { display:inline-flex; align-items:center; gap:8px; flex-wrap:wrap }
  .qs-hbar .qs-n { margin-left:0 }
  .qs-hbtns { letter-spacing:0; text-transform:none; font-weight:400 }
  .qs-hbtns button.ghost { font-size:0.8rem; padding:3px 12px }
  .qs-hbtns button.ghost.on { border-color:var(--accent); color:var(--text); font-weight:600; background:color-mix(in srgb, var(--accent) 10%, transparent) }
  .qs-vd { width:1px; height:22px; background:var(--line); margin:0 4px; flex:none }          /* the small gap between the save buttons and Undo */
  /* a mod family's twisty, like the Overview's closed section (.ov-idle) */
  .qs-chev { display:inline-flex; align-items:center; background:none; border:0; padding:0; color:inherit; font:inherit; cursor:pointer }
  .qs-chev:focus-visible { outline:2px solid var(--accent); outline-offset:2px }
  .qs-chevmark { display:inline-block; width:6px; height:6px; margin:0 9px 2px 3px; border-right:2px solid var(--muted); border-bottom:2px solid var(--muted); transform:rotate(-45deg); transition:transform 0.15s }
  .qs-chev[aria-expanded="true"] .qs-chevmark { transform:rotate(45deg) }
  @media (prefers-reduced-motion: reduce) { .qs-chevmark { transition:none } }
  .qs-pair { display:flex; flex-wrap:wrap; gap:8px; align-items:flex-start; margin:6px 0 }
  .qs-pair > div { flex:1 1 14rem }
  .qs-act { display:flex; flex-wrap:wrap; gap:8px 14px; align-items:center; margin:8px 0 0 }
  /* the task-name warning is as wide as what shows, and stays there while the table is scrolled sideways: its lines wrap instead of being cut off */
  @media (max-width:760px) { .qs-line .mp-plainline { position:sticky; left:16px; box-sizing:border-box; width:calc(100cqi - 32px); white-space:normal } }
"""

JS = r"""// ---------------- Quick switch card (2026-11-22) ----------------
const QS_WORDS = {
  onBackup: 'Running on its backup',
  title: 'Quick Switch',
  sentence: 'Choose models for new requests. Requests already running finish on the model they started with.',
  search: 'Search tasks...', several: 'Set several at once', tasks: 'Tasks', decisions: 'Decisions', voice: 'Voice', everything: 'Everything else',
  everythingNow: 'for any task without its own choice',
  cols: ['Task', 'Service', 'Model'], fallback: 'Fallback', everythingSub: 'Handles any task without its own choice', voiceLocal: 'Managed locally', voiceOn: w => 'Managed on ' + w,
  kick: 'Quick Switch', heading: 'Choose the model for each task', inUse: 'In use only', noneAsked: 'No tasks asked for lately.', viewsLabel: 'How tasks are listed', views: { section: 'By section', service: 'By service', az: 'A\u2013Z' },
  core: 'Core SkyrimNet', mods: 'Mod tasks', routed: 'Routed or more than one', noService: 'No model yet', allTasks: n => 'all ' + n + ' tasks', nowAnswers: t => '\u2713 Now answers ' + t,
  clashMore: n => 'And ' + n + ' more', clashShowAll: 'Show all',          // two SkyrimNet tasks sending one MultiProxy name: the lines are the server's (task_choices.name_clashes)
  jobTitle: l => 'Choose a job for ' + l, jobChoose: 'Choose a job', use: 'Use', jobSeveral: 'set several at once', setupTitle: 'Set SkyrimNet up once',
  jobNoService: s => 'Service not set up · ' + s + ' isn\u2019t set up yet, so nothing changed. Set it up in **Providers** first.', jobNoModel: (m, t) => 'Model not available · `' + m + '` isn\u2019t available for ' + t + ', so nothing changed.', choose: 'Choose...', decisionsTab: 'Open the Decisions tab', swap: 'Swap the order', chooseFirst: 'Choose the first model', useFirstOf: m => 'Use ' + m + ' first', details: 'Details', hideDetails: 'Hide details',
  checkModels: 'Check for models',
  why: { failed: 'Couldn\u2019t read models · MultiProxy couldn\u2019t read this service\u2019s model list.', empty: 'No models listed · This service didn\u2019t list any models.', kind: 'No other matching models · None of this service\u2019s other models can do this task.', nokey: 'Key needed · Add this service\u2019s key in **Providers** to see its models.' },
  noMatch: 'No matching models', noMatchService: 'No matching services', loadFail: '\u{1F6D1} Couldn\u2019t load models · MultiProxy couldn\u2019t load the model list.', tryAgain: 'Try again', loading: 'Reading models...',
  searchService: 'Search services...', searchModel: 'Search models...', pickService: 'Service', pickModel: 'Model', recent: 'Recent', notDownloaded: 'Not downloaded',
  cancel: 'Cancel',
  fixIn: 'Repair it in Providers.', gone: 'unavailable',
  manageSteps: ['In SkyrimNet, open the settings for this task.', p => 'Pick ' + p + ' and type this as its model:', 'Come back here. After its next request this row turns into a normal one.'], close: 'Close',
  severalTitle: 'Set several at once', severalPick: '1. Pick the tasks.', severalChoose: '2. Pick the service and model for all of them.', selectAll: 'Select all', clear: 'Clear',
  severalOurs: 'SkyrimNet\u2019s tasks', severalAddons: n => 'Add-on tasks (' + n + ')', chooseService: 'Choose service\u2026', chooseModel: 'Choose model\u2026',
  custom: 'Custom routes', edit: 'Edit', noModels: 'No models yet',
  severalNote: 'It writes each task\u2019s own choice and nothing else.', apply: n => 'Apply to ' + n + ' task' + (n === 1 ? '' : 's'),
  handled: 'Handled', worked: 'First choice worked', stepped: 'Backup stepped in', backups: 'Backups', routing: 'Open in the Routing tab',
  turnsBetween: n => ' between ' + n + ' models', ordered: n => ', ' + n + ' models', change: 'Change',
  inRouting: 'Set in Routing', andMore: n => ' and ' + n + ' more', editRouting: 'Edit in Routing', notThere: m => 'Model not available · `' + m + '` isn\u2019t available right now.', howUsed: 'How they are used', takeTurns: 'Take turns', firstOne: 'First one, the other as backup',
  firstMany: 'First one, the others as backup', justOne: 'Use just one model', remove: 'Remove', reading: 'Reading your choices...', readFail: 'Couldn’t read your choices', failed: 'Change not saved · That change couldn\u2019t be made.',
};
function qsStored(key, fallback) { try { const v = JSON.parse(localStorage.getItem(key) || 'null'); return v === null ? fallback : v; } catch (e) { return fallback; } }
function qsStore(key, v) { try { localStorage.setItem(key, JSON.stringify(v)); } catch (e) {} }
// `all` false is "In use only" pressed; the page opens with everything showing (director, 2026-12-07). `view` and `openFams` (family id: open) are remembered.
let qs = { d: null, tq: '', all: true, view: ['section', 'service', 'az'].indexOf(qsStored('qsView', '')) >= 0 ? qsStored('qsView', '') : 'section', openFams: qsStored('qsFamilies', {}) || {}, famRows: {},
  open: null, multi: null, prep: {}, detail: {}, manage: {}, several: null, opts: {}, err: {}, note: '', items: [], busy: false };
let qsReg = [];

function qsRecent() { try { return JSON.parse(localStorage.getItem('qsRecent') || '[]') || []; } catch (e) { return []; } }
function qsRemember(ai) { try { const l = [ai].concat(qsRecent().filter(x => x !== ai)).slice(0, 8); localStorage.setItem('qsRecent', JSON.stringify(l)); } catch (e) {} }
async function qsLoad() {
  try {
    const r = await fetch('/config/task-choices');
    if (r.ok) qs.d = await r.json();
    qs.readFail = !r.ok;
    if (typeof qpLoad === 'function') await qpLoad();
    if (typeof wcLoad === 'function') await wcLoad();          // whether Quick switch is turned on (welcome_ui.py)          // the preset line's own data (quick_switch_presets_ui.py)
  } catch (e) { if (!qs.d) qs.readFail = true; }
}
// Before the first read: "Reading...", or the warning in its place once a read has failed (the next tick tries again). One box for both, so nothing moves.
function qsWaiting() { return '<div class="qs-wait">' + (qs.readFail ? mpWarn(QS_WORDS.readFail, { cls: 'lm-warn ov-warnline' }) : '<div class="lm-muted">' + esc(QS_WORDS.reading) + '</div>') + '</div>'; }
function qsRef(x) { qsReg.push(x); return qsReg.length - 1; }
// "In use only": SkyrimNet asked for it in the window the page's own counts cover (the Overview's last hour or today).
function qsAsked(key) { return ((((ovLast || {}).v2 || {}).asked) || []).indexOf(key) >= 0; }
function qsFresh(t) { return typeof ntPending === 'function' && !!ntPending(t.key); }          // a task SkyrimNet just added that still needs a decision (new_tasks_ui.py)
function qsSideRow(t) {          // the Voice row's own Overview row (one source), only to know which device the voice runs on (and, for Voice and Decisions, whether SkyrimNet uses its own)
  if (!t || (t.key !== 'voice' && t.key !== 'decisions')) return null;
  const r = (((ovLast || {}).v2 || {}).models || []).find(m => m.key === t.key);
  return r ? ovShape(r) : null;
}
function qsVoiceWhere(t) {          // the Service cell of the Voice row: a muted label, never a list
  const side = qsSideRow(t), w = side && side.location;
  if (side && side.own) return side.own;          // SkyrimNet speaks with its own engine: the words come from the server (skyrimnet_voice_use.own_voice_words)
  if (t.first && t.first.ai === 'inworld') return 'Inworld';          // the cloud voice is the service: no device speaks
  return !w || w === 'This device' ? QS_WORDS.voiceLocal : QS_WORDS.voiceOn(w);
}
function qsSelBtn(ri, which, text, label, gone) {
  const on = qs.open && qs.open.ri === ri && qs.open.which === which;
  return '<button type="button" class="qs-sel' + (gone ? ' qs-gone' : '') + '" aria-haspopup="listbox" aria-expanded="' + !!on + '" aria-label="' + esc(label) + '" onclick="qsOpen(' + ri + ',\'' + which + '\')"><span>' + esc(text) + '</span><span class="m">▾</span></button>';
}
// ---- a task with two or more models: a line and Change; opened (one at a time) it has a line per model, how they are used, and a way back to one. Every change saves at once. ----
function qsList(t) { return t && t.first ? [t.first].concat(t.backups) : []; }
function qsIsMulti(t) { return !!(t && t.hasRoute && t.card !== 'skyrimnet' && t.key !== 'voice' && t.key !== 'decisions' && qsList(t).length > 1); }
function qsMulti(ri) {
  const t = qsReg[ri];
  if (!t) return;
  qsDismissOthers('none');
  qs.multi = qs.multi === t.key ? null : t.key;
  ovRepaint();
}
function qsEntryOpen(ri, i, which) {
  const t = qsReg[ri], e = qsList(t)[i];
  if (!t || !e) return;
  qsNoteOpener('pick');
  if (qs.open && qs.open.key === t.key && qs.open.entry === i && qs.open.which === which) { qsClose(true); return; }
  qsDismissOthers('pick');
  qs.prep[t.key] = e.service;
  qs.open = { key: t.key, ri: ri, which: which, q: '', hl: 0, useFirst: false, entry: i };
  ovRepaint();
  qsEnsureOptions(t.key);
  qsFocusSoon();
}
function qsEntryPicked(key, i, ai) {
  const t = qsRowByKey(key);
  if (!t) return;
  const ais = qsList(t).map(a => a.ai);
  if (ais[i] === ai) { qsClose(true); return; }
  ais[i] = ai;
  return qsListChange(key, ais, t.how);
}
function qsEntryRemove(ri, i) { const t = qsReg[ri]; if (!t) return; const ais = qsList(t).map(a => a.ai); if (ais.length < 2) return; ais.splice(i, 1); qsListChange(t.key, ais, t.how); }
function qsHowSet(ri, how) { const t = qsReg[ri]; if (t && t.how !== how) qsListChange(t.key, qsList(t).map(a => a.ai), how); }
function qsJustOne(ri) { const t = qsReg[ri]; if (t) qsListChange(t.key, [t.first.ai], 'order'); }          // keeps the first one: a normal row again
async function qsListChange(key, ais, how) {
  if (qs.busy) return;
  qsKeepOpen(key);
  qs.busy = true;
  delete qs.err[key];
  try {
    const r = await qsPost('/config/task-choices/list', { stamp: qs.d.stamp, task: key, ais: ais, how: how });
    if (r.ok) { qs.d = r.data; qs.note = ''; qs.open = null; delete qs.prep[key]; if (ais.length < 2) qs.multi = null; }
    else if (r.status === 409) { await qsLoad(); qs.note = r.data.detail || ''; qs.open = null; }
    else { qs.err[key] = r.data.detail || QS_WORDS.failed; qs.open = null; }
  } catch (e) { qs.err[key] = QS_WORDS.failed; qs.open = null; }
  qs.busy = false;
  ovRepaint();
}
function qsMultiPanel(ri, t) {
  const list = qsList(t);
  let h = '<tr class="qs-multi"><td colspan="4"><div class="qs-panel">';
  list.forEach((a, i) => {
    const gone = a.state === 'unreachable';
    h += '<div class="qs-mrow"><span class="n">' + (i + 1) + '</span>' + qsEntryBtn(ri, i, 'service', a.service, QS_WORDS.pickService + ' ' + (i + 1) + ' for ' + t.label, false) +
      qsEntryBtn(ri, i, 'model', a.model + (gone ? ' ' + QS_WORDS.gone : ''), QS_WORDS.pickModel + ' ' + (i + 1) + ' for ' + t.label, gone) +
      '<button type="button" class="ghost lc-del" onclick="qsEntryRemove(' + ri + ',' + i + ')">' + esc(QS_WORDS.remove) + '</button></div>';
  });
  const seg = (how, words) => '<button type="button" class="' + (t.how === how ? 'on' : '') + '" aria-pressed="' + (t.how === how) + '" onclick="qsHowSet(' + ri + ',\'' + how + '\')">' + esc(words) + '</button>';
  h += '<div class="qs-mfoot"><span class="qs-how"><span class="qs-lab">' + esc(QS_WORDS.howUsed) + '</span><span class="qs-seg" role="group" aria-label="' + esc(QS_WORDS.howUsed) + '">' + seg('turns', QS_WORDS.takeTurns) +
    seg('order', list.length === 2 ? QS_WORDS.firstOne : QS_WORDS.firstMany) + '</span></span><button type="button" class="ghost" onclick="qsJustOne(' + ri + ')">' + esc(QS_WORDS.justOne) + '</button></div></div></td></tr>';
  return h;
}
function qsEntryBtn(ri, i, which, text, label, gone) {
  const on = qs.open && qs.open.ri === ri && qs.open.entry === i && qs.open.which === which;
  return '<button type="button" class="qs-sel' + (gone ? ' qs-gone' : '') + '" aria-haspopup="listbox" aria-expanded="' + !!on + '" aria-label="' + esc(label) + '" onclick="qsEntryOpen(' + ri + ',' + i + ',\'' + which + '\')"><span>' + esc(text) + '</span><span class="m">\u25be</span></button>';
}
function qsRow(t, i, opts) {
  opts = opts || {};
  const ri = qsRef(t), gone = t.first && t.state === 'unreachable';
  const locked = !!(t.setInRouting && t.first && t.key !== 'voice' && t.key !== 'decisions');          // set in Routing (spec 8): shown, never edited here
  const multi = !locked && qsIsMulti(t), opened = multi && qs.multi === t.key;
  let svc, mod;
  if (locked) {
    const list = qsList(t), words = list[0].model + (list.length > 1 ? QS_WORDS.andMore(list.length - 1) : '') + (gone ? ' ' + QS_WORDS.gone : '');
    svc = '<span class="qs-static">' + esc(QS_WORDS.inRouting) + '</span>';          // (one look for "set elsewhere": the Voice row's box)
    mod = '<div class="qs-modelcell"><div class="qs-plain' + (gone ? ' qs-gone' : '') + '" title="' + esc(list.map(a => a.model).join(', ')) + '">' + esc(words) + '</div><button type="button" class="ghost" aria-label="' + esc(QS_WORDS.editRouting + ': ' + t.label) + '" onclick="qsEditRouting(' + ri + ')">' + esc(QS_WORDS.editRouting) + '</button></div>';
  } else if (t.card === 'skyrimnet') {
    const u = t.skyrimnetUsing || {};
    svc = '<div class="qs-plain" title="' + esc(u.service || '') + '">' + (u.service ? esc(u.service) : '-') + '</div>';
    mod = '<div class="qs-modelcell"><div class="qs-plain" title="' + esc(u.model || '') + '">' + esc(u.model || '') + '</div><button class="ghost" onclick="qsManage(' + ri + ')">' + esc(t.button) + '</button></div>';
  } else if (multi) {
    const services = [...new Set(qsList(t).map(a => a.service))];
    mod = '<div class="qs-multiline"><span class="qs-plain">' + esc(t.howWords + (t.how === 'order' ? QS_WORDS.ordered : QS_WORDS.turnsBetween)(qsList(t).length)) + '</span><button type="button" class="ghost" aria-expanded="' + opened + '" onclick="qsMulti(' + ri + ')">' + esc(opened ? QS_WORDS.close : QS_WORDS.change) + '</button></div>';
    svc = '<div class="qs-plain" title="' + esc(services.join(', ')) + '">' + esc(services.join(', ')) + '</div>';
  } else if (t.key === 'voice') {
    const own = qsSideRow(t);
    svc = '<span class="qs-static">' + (own && own.own ? '<span class="ov-dot off" aria-hidden="true"></span>' : '') + esc(qsVoiceWhere(t)) + '</span>';
    mod = qsSelBtn(ri, 'model', t.first ? t.first.model : QS_WORDS.choose, QS_WORDS.pickModel + ' for ' + t.label, false);
  } else if (t.key === 'decisions' && (qsSideRow(t) || {}).own) {          // SkyrimNet's Decisions job goes to a provider of its own: the words come from the server (skyrimnet_voice_use.own_decisions_words); the model picker stays
    svc = '<span class="qs-static"><span class="ov-dot off" aria-hidden="true"></span>' + esc(qsSideRow(t).own) + '</span>';
    mod = qsSelBtn(ri, 'model', t.first ? t.first.model + (gone ? ' ' + QS_WORDS.gone : '') : QS_WORDS.choose, QS_WORDS.pickModel + ' for ' + t.label, gone);
  } else {
    svc = qsSelBtn(ri, 'service', t.first ? t.first.service + (gone ? ' ' + QS_WORDS.gone : '') : QS_WORDS.choose, QS_WORDS.pickService + ' for ' + t.label, gone);
    mod = qsSelBtn(ri, 'model', t.first ? t.first.model + (gone ? ' ' + QS_WORDS.gone : '') : QS_WORDS.choose, QS_WORDS.pickModel + ' for ' + t.label, gone);
  }
  const flash = qs.flash && qs.flash.key === t.key;
  if (flash) mod = '<div class="qs-modelcell">' + mod + '<span class="qs-ok">' + esc(QS_WORDS.nowAnswers(qs.flash.label)) + '</span></div>';
  const sub = t.key === 'everything_else' ? '<small>' + esc(QS_WORDS.everythingSub) + '</small>' : t.addon && t.label !== t.key ? '<span class="qs-slug">' + esc(t.key) + '</span>' : '';
  const name = t.members ? '<button type="button" class="qs-chev" aria-expanded="' + !!opts.famOpen + '" onclick="qsFamily(' + ri + ')"><span class="qs-chevmark" aria-hidden="true"></span><b>' + esc(t.label) + '</b></button><small>' + esc(QS_WORDS.allTasks(t.members.length)) + '</small>'
    : '<b>' + esc(t.label) + '</b>' + (typeof ntRowNote === 'function' ? ntRowNote(t) : '') + sub;
  const cls = [flash ? 'qs-flash' : '', opts.kid ? 'qs-kid' : ''].filter(Boolean).join(' ');
  let h = '<tr' + (cls ? ' class="' + cls + '"' : '') + '><td class="ov-wrap"><div class="qs-tn">' + name + '</div></td><td>' + svc + '</td><td>' + mod + '</td><td class="qs-rest"></td></tr>';
  if (t.plainName) h += '<tr class="qs-line"><td colspan="4"><div class="lm-warn ov-warnline mp-plainline">' + mpPlainName(t.plainName) + '</div></td></tr>';
  if (locked) {          // a model that is missing shows here too: a backup that is gone gets its own line (the first one says so in its own cell)
    for (const a of qsList(t).slice(1).filter(a => a.state === 'unreachable')) h += '<tr class="qs-line"><td colspan="4">' + mpWarn(QS_WORDS.notThere(a.model), { cls: 'lm-warn ov-warnline' }) + '</td></tr>';
  }
  if (qs.err[t.key]) h += '<tr class="qs-line"><td colspan="4"><div class="lm-warn ov-warnline">' + mpWarnBody(qs.err[t.key]) + '</div></td></tr>';
  if (qs.manage[t.key]) h += '<tr class="qs-line"><td colspan="4">' + mpSteps(qsManageSteps(t)) + '<a class="lm-link" onclick="qsManage(' + ri + ')">' + esc(QS_WORDS.close) + '</a></td></tr>';
  if (opened) h += qsMultiPanel(ri, t);
  if (qs.open && qs.open.ri !== undefined && qs.open.key === t.key) h += qsPickRow(4, t);
  return h;
}
function qsEditRouting(ri) {
  const t = qsReg[ri];
  if (!t) return;
  showMainTab('routing');
  if (typeof fmOpenTask === 'function') fmOpenTask(t.key);
}
// ---- the picker: one list for service and model; search, keyboard, a bounded list that draws only what is on screen ----
const QS_ROW_H = 34, QS_MAX_ROWS = 8;          // a list is as tall as what it holds, up to 8 rows, then it scrolls (an empty one is a single short line)
function qsPickRow(cols, t) {
  const o = qs.open, which = o.which;
  const head = which === 'service' ? QS_WORDS.pickService : QS_WORDS.pickModel + (qs.prep[o.key] ? ' (' + (qsServiceShown(o.key, qs.prep[o.key])) + ')' : '');
  return '<tr class="qs-pick"><td colspan="' + cols + '"><div class="qs-pickbox"><div class="qs-pickhead"><span>' + esc(o.head || (head + ' for ' + (t ? t.label : QS_WORDS.severalTitle))) + '</span>' + qsCloseLink('qsClose(true)') + '</div>' +
    '<input type="search" id="qsQ" role="combobox" aria-expanded="true" aria-controls="qsPickList" aria-label="' + esc(o.search || (which === 'service' ? QS_WORDS.searchService : QS_WORDS.searchModel)) + '" placeholder="' + esc(o.search || (which === 'service' ? QS_WORDS.searchService : QS_WORDS.searchModel)) + '" value="' + esc(o.q) + '" oninput="qsType(this.value)" onkeydown="qsKey(event)" autocomplete="off">' +
    qsWhyLine() + '<div class="qs-list" id="qsPickList" role="listbox" aria-label="' + esc(head) + '" onscroll="qsPaintList()">' + qsListHtml() + '</div></div></td></tr>';
}
// Why the picked service offers nothing of its own (the row's current model is still listed): one plain line, with Check for models where reading again can help.
function qsWhyLine() {
  const o = qs.open;
  if (!o || o.which !== 'model') return '';
  const e = qs.opts[qsOptKey(o.key)], s = e && e.data && e.data.services.find(x => x.service === qs.prep[o.key]);
  if (!s || !s.why) return '';
  const again = s.why === 'failed' || s.why === 'empty';
  return mpWarn(QS_WORDS.why[s.why] || '', { cls: 'lm-warn ov-warnline', id: 'qsWhy', after: again ? '<button type="button" class="ghost" onclick="qsCheckModels()">' + esc(QS_WORDS.checkModels) + '</button>' : '' });
}
function qsCheckModels() { if (qs.open) { const k = qs.open.key; qs.opts[qsOptKey(k)] = null; ovRepaint(); qsEnsureOptions(k, true); } }
function qsServiceShown(key, service) {
  const od = (qs.opts[qsOptKey(key)] || {}).data;
  const s = od && od.services.find(x => x.service === service);
  return s ? s.shown : service;
}
function qsOptKey(key) { return key === '*' ? 'dialogue' : (/^[pwrf]:/.test(String(key))) ? key.slice(2) : key; }
function qsHost() { if (typeof fmAddDraw === 'function') fmAddDraw(); }          // (the Routing map draws its own open picker: routing_map_ui.py)
function qsItems() {
  const o = qs.open;
  if (!o) return { items: [], state: 'none' };
  if (o.key === 'preset') return qpItems();
  const e = qs.opts[qsOptKey(o.key)];
  if (!e) return { items: [], state: 'loading' };
  if (e.err) return { items: [], state: 'error' };
  const q = (o.q || '').trim().toLowerCase();
  let items;
  if (o.which === 'service') items = e.data.services.map(s => ({ id: s.service, name: s.shown, right: s.configured ? s.models.length + ' model' + (s.models.length === 1 ? '' : 's') : QS_WORDS.gone, hay: (s.shown + ' ' + s.service).toLowerCase() }));
  else {
    const s = e.data.services.find(x => x.service === qs.prep[o.key]);
    const rec = qsRecent();
    items = ((s && s.models) || []).map(m => ({ id: m.ai, name: m.name, right: m.canRun === false ? (m.why || '') : [rec.indexOf(m.ai) >= 0 ? QS_WORDS.recent : '', m.downloaded === false ? QS_WORDS.notDownloaded : '', m.paymentWords].filter(Boolean).join(' \u00b7 '),
      hay: (m.name + ' ' + m.ai).toLowerCase(), recent: m.downloaded === false ? -1 : rec.indexOf(m.ai), get: m.downloaded === false, off: m.canRun === false, ask: !!m.ask }));          // (the Voice row lists every voice: get = not downloaded yet, off = that device cannot run it)
    items.sort((a, b) => (a.recent >= 0 ? 0 : 1) - (b.recent >= 0 ? 0 : 1) || (a.recent >= 0 && b.recent >= 0 ? a.recent - b.recent : 0));
    if (o.skip) items = items.filter(x => o.skip.indexOf(x.id) < 0);          // (a model already in the flow cannot be added again)
  }
  if (q) items = items.filter(x => x.hay.indexOf(q) >= 0);
  return { items: items, state: items.length ? 'ok' : 'empty' };
}
function qsListHtml() {
  const r = qsItems();
  qs.items = r.items;
  if (r.state === 'loading') return '<div class="qs-empty">' + esc(QS_WORDS.loading) + '</div>';
  if (r.state === 'error') return '<div class="qs-empty">' + mpWarnText(QS_WORDS.loadFail) + ' <a class="lm-link" onclick="qsRetry()">' + esc(QS_WORDS.tryAgain) + '</a></div>';
  const eo = qs.opts[qsOptKey(qs.open.key)], none = eo && eo.data && eo.data.empty;
  if (none && qs.open.which === 'service' && !(qs.open.q || '').trim()) return '<div class="qs-empty">' + mpWarnText(none) + ' <a class="lm-link" onclick="showMainTab(' + String.fromCharCode(39) + 'decisions' + String.fromCharCode(39) + ')">' + esc(QS_WORDS.decisionsTab) + '</a></div>';          // nothing at all is ready
  if (r.state === 'empty' && (qs.open.q || '').trim()) return '<div class="qs-empty">' + esc(qs.open.noMatch || (qs.open.which === 'service' ? QS_WORDS.noMatchService : QS_WORDS.noMatch)) + '</div>';          // "No matching" is only for a search that matches nothing
  if (r.state === 'empty') return '<div class="qs-empty">' + esc(qs.open.noMatch || '') + '</div>';
  return '<div class="qs-spacer" style="height:' + (r.items.length * QS_ROW_H) + 'px">' + qsVisible(0, QS_MAX_ROWS * QS_ROW_H) + '</div>';
}
function qsVisible(top, height) {
  const items = qs.items, from = Math.max(0, Math.floor(top / QS_ROW_H) - 3), to = Math.min(items.length, Math.ceil((top + height) / QS_ROW_H) + 3), o = qs.open;
  const cur = o.which === 'service' ? '' : currentAi();
  let h = '';
  for (let i = from; i < to; i++) {
    const it = items[i];
    h += '<div class="qs-opt' + (i === o.hl ? ' qs-hl' : '') + (it.id === cur ? ' qs-cur' : '') + (it.off ? ' qs-off' : '') + '" role="option" id="qsOpt' + i + '" aria-selected="' + (i === o.hl) + '"' + (it.off ? ' aria-disabled="true"' : '') + ' style="top:' + (i * QS_ROW_H) + 'px" onmousedown="event.preventDefault(); qsPick(' + i + ')"><span>' + esc(it.name) + '</span><span>' + esc(it.right) + '</span></div>';
  }
  return h;
}
function currentAi() {
  const o = qs.open, t = o && qsRowByKey(o.key);
  if (t && o.entry !== undefined) { const e = qsList(t)[o.entry]; return e ? e.ai : ''; }
  return t && t.first ? (o.key === 'decisions' ? t.first.model : t.first.ai) : '';
}
function qsRowByKey(key) {
  const d = qs.d;
  if (!d) return null;
  if (String(key).indexOf('f:') === 0) return qs.famRows[key] || null;
  return key === 'decisions' ? d.decisions : key === 'voice' ? d.voice : key === 'everything_else' ? d.everythingElse : d.tasks.find(t => t.key === key) || null;
}
function qsPaintList() {
  const box = document.getElementById('qsPickList');
  if (!box || !qs.open) return;
  const sp = box.querySelector('.qs-spacer');
  if (!sp) return;
  sp.innerHTML = qsVisible(box.scrollTop, box.clientHeight || 264);
}
function qsListRedraw() {
  if (!qs.open) return;
  const html = qsListHtml();                                  // (this also refreshes qs.items, the list the keys and clicks use)
  const box = document.getElementById('qsPickList');
  if (!box) return;
  box.innerHTML = html;
  box.scrollTop = 0;
  const q = document.getElementById('qsQ');
  if (q) q.setAttribute('aria-activedescendant', qs.items.length ? 'qsOpt' + qs.open.hl : '');
}
function qsType(v) { if (!qs.open) return; qs.open.q = v; qs.open.hl = 0; qsListRedraw(); }
function qsKey(e) {
  const o = qs.open;
  if (!o) return;
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault();
    const n = qs.items.length;
    if (!n) return;
    o.hl = (o.hl + (e.key === 'ArrowDown' ? 1 : -1) + n) % n;              // moves the highlight only: nothing is applied
    const box = document.getElementById('qsPickList');
    if (box) { const top = o.hl * QS_ROW_H; if (top < box.scrollTop) box.scrollTop = top; else if (top + QS_ROW_H > box.scrollTop + box.clientHeight) box.scrollTop = top + QS_ROW_H - box.clientHeight; }
    qsPaintList();
    const q = document.getElementById('qsQ');
    if (q) q.setAttribute('aria-activedescendant', 'qsOpt' + o.hl);
  } else if (e.key === 'Enter') { e.preventDefault(); qsPick(o.hl); }
  else if (e.key === 'Escape') { e.preventDefault(); qsClose(true); }                  // cancels: the old choice stays
  else if (e.key === 'Tab') qsClose(false);                                           // leaves the list; nothing is applied
}
async function qsEnsureOptions(task, retry) {
  if (task === 'preset') return;
  const k = qsOptKey(task), e = qs.opts[k];
  if (!retry && e && !e.err && Date.now() - e.at < 60000) return;
  qs.opts[k] = null;
  try {
    const r = await fetch('/config/task-choices/options?task=' + encodeURIComponent(k) + (retry ? '&retry=1' : ''));
    if (!r.ok) throw new Error('options');
    qs.opts[k] = { data: await r.json(), at: Date.now() };
  } catch (err) { qs.opts[k] = { err: true, at: Date.now() }; }
  if (qs.open && (qsWhyLine() || document.getElementById('qsWhy'))) { ovRepaint(); qsHost(); qsFocusSoon(); } else qsListRedraw();          // (the line above the list is drawn with the picker's frame)
}
function qsRetry() { if (qs.open) { qs.opts[qsOptKey(qs.open.key)] = null; qsListRedraw(); qsEnsureOptions(qs.open.key); } }
function qsFocusSoon() { setTimeout(() => { const e = document.getElementById('qsQ'); if (e) e.focus(); }, 0); }
function qsOpen(ri, which, useFirst) {
  const t = qsReg[ri];
  if (!t) return;
  qsNoteOpener('pick');
  if (qs.open && qs.open.key === t.key && qs.open.which === which && qs.open.ri === ri) { qsClose(true); return; }          // the control again: it closes
  qsDismissOthers('pick');
  if (which === 'model' && !qs.prep[t.key]) qs.prep[t.key] = t.first ? (t.key === 'decisions' ? t.first.ai : t.first.service) : null;
  if (which === 'service') delete qs.prep[t.key];
  qs.open = { key: t.key, ri: ri, which: which, q: '', hl: 0, useFirst: !!useFirst };
  if (which === 'model' && !qs.prep[t.key]) { qs.open.which = 'service'; }
  ovRepaint();
  qsEnsureOptions(t.key);
  qsFocusSoon();
}
function qsClose(refocus) {
  qs.open = null;
  qs.items = [];
  ovRepaint();
  if (typeof wc !== 'undefined' && wc.open) wcDraw();
  qsHost();
  if (refocus) qsRefocus('pick');
}
// ---- every opened list closes (2026-11-22): Escape, a click outside, the control again, its Close link; only one is open at a time; focus goes back to the control ----
const QS_OPENERS = /^(qsOpen|qsEntryOpen|fmAddOpen|qpOpen|qsSeveralToggle|qsSeveralOpen|qpSaveOpen|qpManage|qpFixOpen|qpFix|qpRename)\(/;
function qsCloseLink(call) { return '<a class="lm-link qs-closelnk" role="button" tabindex="0" onclick="' + call + '" onkeydown="if(event.key===\'Enter\'||event.key===\' \'){event.preventDefault();' + call + ';}">' + esc(QS_WORDS.close) + '</a>'; }
function qsNoteOpener(kind) {          // remember which control was pressed (by its own onclick text: the page is redrawn, so the element itself will not survive)
  let on = null;
  try { const t = window.event && window.event.target, c = t && t.closest && t.closest('[onclick]'); on = c ? c.getAttribute('onclick') : null; } catch (e) {}
  if (!qs.openers) qs.openers = {};
  if (on) qs.openers[kind] = on;          // (a key press inside the list names no control: the one that opened it stays)
}
function qsRefocus(kind) {
  const want = qs.openers && qs.openers[kind];
  if (!want) return;
  setTimeout(() => { try { const el = Array.from(document.querySelectorAll('#qsCardBox [onclick]')).find(x => x.getAttribute('onclick') === want); if (el && el.focus) el.focus(); } catch (e) {} }, 0);
}
function qsAnyOpen() { return !!(qs.open || qs.several || (typeof qp !== 'undefined' && (qp.save || qp.manage || qp.panel))); }
function qsDismissOthers(keep) {          // opening one list closes every other one; `keep` is the kind being opened ('pick', 'several', 'save', 'manage', 'panel')
  if (keep !== 'several') qs.several = null;
  if (typeof qp !== 'undefined') {
    if (keep !== 'save') qp.save = null;
    if (keep !== 'manage') { qp.manage = false; qp.confirm = null; }
    if (keep !== 'panel') { qp.panel = null; qp.fix = {}; qp.fixing = false; }
  }
  qs.open = null;
}
function qsCloseAll(refocus) {          // closing never chooses anything
  qsDismissOthers('none');
  qs.items = [];
  ovRepaint();
  qsHost();
  if (refocus) qsRefocus('panel');
}
function qsOnKey(e) {
  if (!e || e.key !== 'Escape' || e.defaultPrevented || !qsAnyOpen()) return;
  e.preventDefault();
  if (qs.open) qsClose(true); else qsCloseAll(true);          // the innermost list first
}
function qsOnClick(e) {
  if (!qsAnyOpen()) return;
  const t = e && e.target;
  if (!t || !t.closest || t.isConnected === false) return;          // (a click on something the page just redrew is not a click outside)
  if (t.closest('.qs-pickbox, .qs-several, .qs-line, .qs-panel')) return;
  const c = t.closest('[onclick]');
  if (c && QS_OPENERS.test(c.getAttribute('onclick') || '')) return;          // the control that opens a list decides for itself (it toggles)
  qsCloseAll(false);
}
if (typeof document !== 'undefined' && document.addEventListener) { document.addEventListener('keydown', qsOnKey); document.addEventListener('click', qsOnClick); }
function qsPick(i) {
  const o = qs.open, it = qs.items[i];
  if (!o || !it) return;
  if (o.key === '*') return qsSeveralPick(i);
  if (o.key === 'preset' || String(o.key).indexOf('p:') === 0) return qpPick(i);
  if (String(o.key).indexOf('r:') === 0) return fmAddPick(i);          // "+ Add model" on the Routing map (routing_map_ui.py)
  if (String(o.key).indexOf('w:') === 0) return wcPick(i);          // the welcome pop-up's "Choose a service here..." (welcome_ui.py)
  if (o.which === 'service') {                          // choosing a service only prepares; the model commits
    qs.prep[o.key] = it.id;
    qs.open = { key: o.key, ri: o.ri, which: 'model', q: '', hl: 0, useFirst: o.useFirst, entry: o.entry };
    ovRepaint();
    qsFocusSoon();
    return;
  }
  if (it.off) return;          // a voice that device cannot run: shown, never picked
  if (it.get && o.key === 'voice') { qsClose(false); if (typeof vcChangeTo === 'function') vcChangeTo(it.id); return; }          // not downloaded: the Voice tab's Change voice (model) step, this voice chosen; it asks before anything stops or downloads
  if (o.entry !== undefined) { qsEntryPicked(o.key, o.entry, it.id); return; }
  if (it.ask && o.key === 'voice') { const service = qs.prep[o.key]; qsClose(false); qsAskInworld(service, it.id); return; }          // the first time: the same question as everywhere (voice_ui.py); Cancel changes nothing
  const fam = qs.famRows[o.key];          // a family row: every task in it, as one change (one Undo step), the way "Set several at once" does it
  qsCommit(o.key, qs.prep[o.key], it.id, o.useFirst, fam ? fam.members : undefined);
}
// ---- changing ----
function qsAskInworld(service, ai) {
  vcModal = { type: 'iw', then: async () => {
    const r = await qsPost('/config/voice/inworld', { confirm: true, words: 2 }).catch(() => null);
    if (!r || !r.ok) { qs.err.voice = (r && r.data.detail) || QS_WORDS.failed; ovRepaint(); return; }
    delete qs.opts[qsOptKey('voice')];
    qsCommit('voice', service, ai);
  } };
  vcModalDraw();
}
async function qsPost(url, body) {
  const r = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  let data = {};
  try { data = await r.json(); } catch (e) {}
  return { ok: r.ok, status: r.status, data: data };
}
async function qsCommit(key, service, ai, useFirst, tasks) {
  const list = tasks || [key];
  if (qs.busy) return;
  qs.busy = true;
  delete qs.err[key];
  if (!tasks) qsKeepOpen(key);
  try {
    const r = await qsPost('/config/task-choices/set', { stamp: qs.d.stamp, tasks: list, service: service, model: ai, useFirst: !!useFirst });
    if (r.ok) { qs.d = r.data; qs.note = r.data.note || ''; qsRemember(ai); qs.open = null; qs.several = key === '*' ? null : qs.several; delete qs.prep[key]; if (qs.job && qs.job.go === key) { qs.job = null; qsFlashRow(key); } }
    else if (r.status === 409) { await qsLoad(); qs.note = r.data.detail || ''; qs.open = null; }          // another tab or page changed things: refresh the card and say so once
    else if (r.data.code === 'needs-use-first') { qs.err[key] = r.data.detail; qs.open = null; }
    else { qs.err[key] = r.data.detail || QS_WORDS.failed; qs.open = null; }
  } catch (e) { qs.err[key] = QS_WORDS.failed; qs.open = null; }
  qs.busy = false;
  if (qs.job) qs.job.go = null;
  ovRepaint();
}
// "Let MultiProxy manage": the steps, with the exact name to type for this task (it copies when clicked).
function qsManageSteps(t) {
  const who = typeof snName === 'function' && typeof snProv !== 'undefined' && snProv && snProv.name ? snName() : 'MultiProxy';
  const w = QS_WORDS.manageSteps;
  return [esc(w[0]), esc(w[1](who)) + ' ' + mpPill(t.quickName || ('multiproxy/' + t.key)), esc(w[2])];
}
function qsManage(ri) { const t = qsReg[ri]; if (!t) return; qs.manage[t.key] = !qs.manage[t.key]; ovRepaint(); }
function qsTQSet(v) { qs.tq = v; qsRedraw(); }
function qsAll() { qs.all = !qs.all; ovRepaint(); }
function qsRedraw() { const b = document.getElementById('qsBody'); if (b && ovLast) { qsReg = []; qsPopN = 0; b.innerHTML = qsBody(); } }
// ---- Set several at once ----
function qsSeveralToggle() {
  qsNoteOpener('panel');
  const was = qs.several;
  qsDismissOthers('none');
  qs.several = was ? null : { ticked: {}, service: null, model: null };
  ovRepaint();
  if (was) qsRefocus('panel');
}
function qsTick(key, on) { if (qs.several) { if (on) qs.several.ticked[key] = true; else delete qs.several.ticked[key]; ovRepaint(); } }
function qsTickAll(on) { if (qs.several && qs.d) { qs.several.ticked = {}; if (on) qs.d.tasks.forEach(t => { if (t.card !== 'skyrimnet') qs.several.ticked[t.key] = true; }); ovRepaint(); } }
function qsSeveralOpen(which) {
  const s = qs.several;
  if (!s) return;
  if (which === 'model' && !s.service) which = 'service';
  qsNoteOpener('pick');
  if (qs.open && qs.open.key === '*' && qs.open.which === which) { qsClose(true); return; }
  qs.open = { key: '*', ri: -1, which: which, q: '', hl: 0, useFirst: false, several: true };
  if (which === 'service') s.model = null;
  qs.prep['*'] = s.service;
  ovRepaint();
  qsEnsureOptions('*');
  qsFocusSoon();
}
function qsSeveralPick(i) {            // (the shared picker calls qsPick; for the panel it lands here through qsPick's key '*')
  const o = qs.open, it = qs.items[i], s = qs.several;
  if (!o || !it || !s) return;
  if (o.which === 'service') { s.service = it.id; s.model = null; qs.prep['*'] = it.id; qs.open = null; ovRepaint(); qsSeveralOpen('model'); return; }
  s.model = it.id;
  qs.open = null;
  ovRepaint();
}
function qsSeveralApply() {
  const s = qs.several;
  if (!s || !s.service || !s.model) return;
  const tasks = Object.keys(s.ticked);
  if (tasks.length) qsCommit('*', s.service, s.model, false, tasks);
}
function qsSeveralHtml() {
  const s = qs.several;
  if (!s || !qs.d) return '';
  const n = Object.keys(s.ticked).length;
  const tasks = qs.d.tasks.filter(t => t.card !== 'skyrimnet');
  const az = (a, b) => String(a.label).localeCompare(String(b.label), undefined, { sensitivity: 'base' });          // each group A to Z, for an easier find (director, 2026-12-04)
  const ours = tasks.filter(t => !t.addon).sort(az), addons = tasks.filter(t => t.addon).sort(az);
  const box = t => '<label title="' + esc(t.addon ? t.key : t.label) + '"><input type="checkbox" onchange="qsTick(\'' + mpJsq(t.key) + '\', this.checked)"' + (s.ticked[t.key] ? ' checked' : '') + '><span>' + esc(t.label) + '</span></label>';
  const link = (call, words) => '<a class="lm-link" role="button" tabindex="0" onclick="' + call + '" onkeydown="if(event.key===\'Enter\'||event.key===\' \'){event.preventDefault();' + call + ';}">' + esc(words) + '</a>';
  let h = '<div class="qs-several" role="group" aria-label="' + esc(QS_WORDS.severalTitle) + '"><b>' + esc(QS_WORDS.severalTitle) + '</b>' +
    '<div class="qs-sstep"><span>' + esc(QS_WORDS.severalPick) + '</span><span>' + link('qsTickAll(true)', QS_WORDS.selectAll) + ' <span class="qs-sdot">\u00b7</span> ' + link('qsTickAll(false)', QS_WORDS.clear) + '</span></div>' +
    (ours.length ? '<div class="qs-sgl">' + esc(QS_WORDS.severalOurs) + '</div><div class="qs-grid">' + ours.map(box).join('') + '</div>' : '') +
    (addons.length ? '<div class="qs-sgl">' + esc(QS_WORDS.severalAddons(addons.length)) + '</div><div class="qs-grid">' + addons.map(box).join('') + '</div>' : '') +
    '<div class="qs-sstep"><span>' + esc(QS_WORDS.severalChoose) + '</span></div><div class="qs-pair"><div><button type="button" class="qs-sel" aria-haspopup="listbox" aria-label="' + esc(QS_WORDS.pickService) + '" onclick="qsSeveralOpen(\'service\')"><span>' + esc(s.service ? qsServiceShown('*', s.service) : QS_WORDS.chooseService) +
    '</span><span class="m">▾</span></button></div><div><button type="button" class="qs-sel" aria-haspopup="listbox" aria-label="' + esc(QS_WORDS.pickModel) + '" onclick="qsSeveralOpen(\'model\')"><span>' + esc(s.model ? qsModelName(s.model) : QS_WORDS.chooseModel) + '</span><span class="m">▾</span></button></div></div>';
  if (qs.open && qs.open.key === '*') h += '<table class="ov-table qs-table"><tbody>' + qsPickRow(1, null) + '</tbody></table>';
  h += '<div class="qs-act"><button class="primary"' + (n && s.service && s.model ? '' : ' disabled') + ' onclick="qsSeveralApply()">' + esc(QS_WORDS.apply(n)) + '</button><button class="ghost" onclick="qsSeveralToggle()">' + esc(QS_WORDS.cancel) + '</button><span class="qs-now">' + esc(QS_WORDS.severalNote) + '</span></div></div>';
  return h;
}
function qsModelName(ai) {
  const e = qs.opts['dialogue'];
  const m = e && e.data && e.data.services.reduce((f, s) => f || s.models.find(x => x.ai === ai), null);
  return m ? m.name : ai;
}
// ---- the card ----
function qsAz(a, b) { return String(a.label).localeCompare(String(b.label), undefined, { sensitivity: 'base' }); }          // A to Z, capitals aside (director, 2026-12-07)
function qsOrdered() {
  const d = qs.d, q = qs.tq.toLowerCase();
  const rows = d.tasks.filter(t => !q || (t.label + ' ' + t.key + ' ' + (t.first ? t.first.model + ' ' + t.first.service : '') + ' ' + (t.sentModel || '')).toLowerCase().indexOf(q) >= 0);
  return rows.sort((a, b) => (qsFresh(b) - qsFresh(a)) || qsAz(a, b));          // a new task that still needs a decision is shown first
}
// ---- mod families: 2 or more tasks of one family on the same service and model are one row ----
function qsFolding() { return !qs.tq && qs.all && qs.view !== 'az'; }          // never while searching, in "In use only" or in A to Z: nothing is changed that cannot be seen
function qsFamilyMembers(id) { return qs.d.tasks.filter(t => t.family && t.family.id === id); }
function qsFoldable(members) {
  const one = members[0];
  return members.length > 1 && !!one.first && members.every(t => t.first && t.first.ai === one.first.ai && !t.setInRouting && !qsIsMulti(t) && t.card !== 'skyrimnet' && !t.plainName && !qs.manage[t.key] && !qsFresh(t));
}
function qsKeepOpen(key) {          // one task of a family is being changed on its own: its rows stay on screen, even when that makes the family match again
  const t = qs.d && qs.d.tasks.find(x => x.key === key);
  if (t && t.family && qsFolding()) { qs.openFams[t.family.id] = true; qsStore('qsFamilies', qs.openFams); }
}
function qsReveal(key) { const t = qs.d && qs.d.tasks.find(x => x.key === key); if (t && t.family) qs.openFams[t.family.id] = true; }
function qsFamily(ri) {
  const t = qsReg[ri];
  if (!t) return;
  qsDismissOthers('none');
  if (qs.openFams[t.famId]) delete qs.openFams[t.famId]; else qs.openFams[t.famId] = true;
  qsStore('qsFamilies', qs.openFams);
  ovRepaint();
}
function qsItemsOf(tasks) {          // the band's rows, A to Z: a task, or a family row with its tasks
  const out = [], done = {};
  for (const t of tasks) {
    const id = qsFolding() && t.family && t.family.id;
    const members = id ? qsFamilyMembers(id) : [];
    if (!id || !qsFoldable(members)) { out.push({ label: t.label, task: t }); continue; }
    if (done[id]) continue;
    done[id] = true;
    const row = { key: 'f:' + members[0].key, label: t.family.name, famId: id, members: members.map(m => m.key), first: members[0].first, backups: [], state: members[0].state, hasRoute: true, how: 'order' };
    qs.famRows[row.key] = row;
    out.push({ label: row.label, task: row, kids: members.slice().sort(qsAz) });
  }
  return out.sort(qsAz);
}
function qsRowsOf(tasks) {
  return qsItemsOf(tasks).map(x => {
    if (!x.kids) return qsRow(x.task, 0);
    const open = !!qs.openFams[x.task.famId] || x.kids.some(t => qs.err[t.key] || (qs.open && qs.open.key === t.key) || (qs.flash && qs.flash.key === t.key) || qs.multi === t.key);
    return qsRow(x.task, 0, { famOpen: open }) + (open ? x.kids.map(t => qsRow(t, 0, { kid: true })).join('') : '');
  }).join('');
}
// ---- the bands of each view ----
function qsServiceBands(tasks) {
  const by = new Map(), routed = [], none = [];
  for (const t of tasks) {
    const service = t.card === 'skyrimnet' ? (t.skyrimnetUsing || {}).service : t.first && t.first.service;
    if (t.first && (t.setInRouting || qsIsMulti(t))) routed.push(t);
    else if (!service) none.push(t);
    else { if (!by.has(service)) by.set(service, []); by.get(service).push(t); }
  }
  const bands = [...by.keys()].sort((a, b) => a.localeCompare(b, undefined, { sensitivity: 'base' })).map(name => ({ name: name, tasks: by.get(name) }));
  return bands.concat([{ name: QS_WORDS.noService, tasks: none }, { name: QS_WORDS.routed, tasks: routed }]);
}
function qsBands(tasks) {
  if (qs.view === 'service') return qsServiceBands(tasks);
  if (qs.view === 'az') return [{ name: QS_WORDS.tasks, tasks: tasks }];
  return [{ name: QS_WORDS.core, tasks: tasks.filter(t => !t.addon) }, { name: QS_WORDS.mods, tasks: tasks.filter(t => t.addon) }];
}
// A band's heading; the first one carries the view switch and the two table buttons.
function qsHead(name, count, tools) {
  const words = esc(name) + (count === null ? '' : '<span class="qs-n">' + count + '</span>');
  return '<tr class="qs-head"><td colspan="4">' + (tools ? '<div class="qs-hbar"><span>' + words + '</span>' + qsTools() + '</div>' : words) + '</td></tr>';
}
function qsTools() {
  const seg = v => '<button type="button" class="' + (qs.view === v ? 'on' : '') + '" aria-pressed="' + (qs.view === v) + '" onclick="qsView(\'' + v + '\')">' + esc(QS_WORDS.views[v]) + '</button>';
  return '<span class="qs-hbtns"><span class="qs-seg" role="group" aria-label="' + esc(QS_WORDS.viewsLabel) + '">' + seg('section') + seg('service') + seg('az') + '</span>' +
    '<button type="button" class="ghost' + (qs.several ? ' on' : '') + '" aria-pressed="' + !!qs.several + '" onclick="qsSeveralToggle()">' + esc(QS_WORDS.several) + '</button>' +
    '<button type="button" class="ghost' + (qs.all ? '' : ' on') + '" aria-pressed="' + !qs.all + '" onclick="qsAll()">' + esc(QS_WORDS.inUse) + '</button></span>';
}
function qsView(v) { qs.view = v; qsStore('qsView', v); qsDismissOthers('none'); ovRepaint(); }
function qsBody() {
  const d = qs.d;
  if (!d) return qsWaiting();
  qs.famRows = {};
  const searching = !!qs.tq, every = searching || qs.all, q = qs.tq.toLowerCase();
  const tasks = qsOrdered().filter(t => every || qsFresh(t) || qsAsked(t.key));
  const routes = (d.customRoutes || []).filter(c => searching ? String(c.name).toLowerCase().indexOf(q) >= 0 : every || qsAsked(c.key)).sort((a, b) => qsAz({ label: a.name }, { label: b.name }));
  let h = '<div class="qs-tw"><table class="ov-table qs-table" aria-label="' + esc(QS_WORDS.title) + '"><colgroup><col class="t"><col class="s"><col class="m"><col class="r"></colgroup><tr>' + QS_WORDS.cols.map(c => '<th>' + esc(c) + '</th>').join('') + '<th></th></tr>';
  h += tasks.filter(qsFresh).map(t => qsRow(t, 0)).join('');          // new tasks needing a decision: at the very top in every view
  let first = true;
  const band = (name, count, rows) => {
    h += qsHead(name, count, first);
    if (first && qs.several) h += '<tr class="qs-srow"><td colspan="4">' + qsSeveralHtml() + '</td></tr>';          // it opens right under the heading that has its button
    first = false;
    h += rows;
  };
  for (const b of qsBands(tasks.filter(t => !qsFresh(t)))) if (b.tasks.length) band(b.name, b.tasks.length, qsRowsOf(b.tasks));
  if (routes.length) band(QS_WORDS.custom, routes.length, qsCustomRows(routes));
  if (first) band(QS_WORDS.tasks, null, tasks.length ? '' : '<tr><td colspan="4" class="soft">' + esc(searching ? QS_WORDS.noMatch.replace('models', 'tasks') : QS_WORDS.noneAsked) + '</td></tr>');
  band(QS_WORDS.decisions, 1, qsRow(d.decisions, 0));
  band(QS_WORDS.voice, 1, qsRow(d.voice, 0));
  band(QS_WORDS.fallback, 1, qsRow(Object.assign({}, d.everythingElse, { label: QS_WORDS.everything }), 0));
  return h + '</table></div>';
}
// ---- Custom routes: made and changed only in Routing, one read-only row each ----
function qsRouteModels(c) { const m = c.models || []; return m.length ? m[0] + (m.length > 1 ? QS_WORDS.andMore(m.length - 1) : '') : QS_WORDS.noModels; }
function qsCustomRows(routes) {
  return routes.map(c => '<tr class="qs-crow"><td class="ov-wrap"><div class="qs-tn"><b>' + esc(c.name) + '</b></div></td><td><span class="qs-static">' + esc(QS_WORDS.inRouting) + '</span></td>' +
    '<td><div class="qs-modelcell"><div class="qs-plain" title="' + esc((c.models || []).join(', ')) + '">' + esc(qsRouteModels(c)) + '</div><button type="button" class="ghost" aria-label="' + esc(QS_WORDS.editRouting + ': ' + c.name) + '" onclick="qsEditCustom(\'' + mpJsq(c.key) + '\')">' + esc(QS_WORDS.editRouting) + '</button></div></td><td class="qs-rest"></td></tr>').join('');
}
function qsEditCustom(key) { showMainTab('routing'); if (typeof fmOpenTask === 'function') fmOpenTask(key); }          // that route's map in Routing (its CUSTOM group in the task list)
// ---- the page's one slim line: search and the presets (the two table buttons sit on the Tasks heading) ----
function qsSlim(d) {
  return '<div class="qs-slim"><div class="qs-l"><input type="search" id="qsTQ" aria-label="' + esc(QS_WORDS.search) + '" placeholder="' + esc(QS_WORDS.search) + '" value="' + esc(qs.tq) + '" oninput="qsTQSet(this.value)">' + (typeof qpControls === 'function' ? qpControls() : '') + (typeof ntToolButton === 'function' ? ntToolButton() : '') + '</div></div>';
}
// ---- before SkyrimNet has sent anything: the setup steps, and only then (the same steps Settings and Help show: SN_STEPS) ----
function qsSetupCard(d) {
  if ((d.tasks || []).some(t => t.card && t.card !== 'not-seen')) return '';
  const steps = (typeof SN_STEPS !== 'undefined' ? SN_STEPS : []);
  return mpCard(steps, { title: QS_WORDS.setupTitle, id: 'qsSetupCard' });
}
// ---- two SkyrimNet tasks sending the same MultiProxy name (director, 2026-12-03): one amber line each, at the top; more than 3: the first 3, "and N more", Show all. Gone with the clash. ----
const QS_CLASH_SHORT = 3;
function qsClashHtml(d) {
  const all = (d && d.nameClashes) || [];
  if (!all.length) return '';
  const shown = qs.clashAll || all.length <= QS_CLASH_SHORT ? all : all.slice(0, QS_CLASH_SHORT);
  let h = shown.map(c => mpWarn(c.line, { cls: 'lm-warn ov-warnline qs-clash' })).join('');
  if (shown.length < all.length) h += mpWarn(QS_WORDS.clashMore(all.length - shown.length), { cls: 'lm-warn ov-warnline qs-clash',
    after: '<button type="button" class="ghost" onclick="qs.clashAll = true; ovRepaint()">' + esc(QS_WORDS.clashShowAll) + '</button>' });
  return h;
}
function qsCard(d) {
  qsReg = []; qsPopN = 0;
  if (typeof wcOff === 'function' && wcOff()) return wcPanel();          // Quick switch is off: one short panel instead of the card (welcome_ui.py)
  let h = '<div class="card qs-page"><div class="qs-kick">' + esc(QS_WORDS.kick) + '</div><h2 class="qs-h" id="qsTitle">' + esc(QS_WORDS.heading) + '</h2><div class="qs-note"><span class="hp-how"><a onclick="openHelp(\'quick-switch\')">How do I set this up?</a></span></div>';
  if (!qs.d) return h + qsWaiting() + '</div>';
  h += qsClashHtml(qs.d) + qsJobHtml() + qsSetupCard(qs.d);
  if (qs.note) h += '<div class="qs-note">' + mpWarnSoft(qs.note) + '</div>';
  h += qsSlim(qs.d);
  if (typeof qpPanels === 'function') h += qpPanels();
  h += '<div id="qsBody">' + qsBody() + '</div>';          // (Set several at once opens inside it, under the Tasks heading; the shared graphics card line is not shown here: director, 2026-12-04)
  return h + '</div>';
}
// ---- "Choose a job for <model>": the other end of Use model on the Providers page ----
// qsChooseJobFor({ service, model, label }) opens this tab (it turns nothing on by itself) and shows the card at the top. Use sets that task's first choice through qsCommit, the code the
// table's own pickers use (one undo entry); Cancel, leaving the tab or calling this again closes the card.
async function qsChooseJobFor(x) {
  x = x || {};
  try { showMainTab('qswitch'); } catch (e) {}
  if (!qs.d && typeof qsLoad === 'function') await qsLoad();
  qsDismissOthers('none');
  qs.flash = null;
  qs.job = { service: String(x.service || ''), model: String(x.model || ''), label: String(x.label || x.model || ''), decisions: !!x.decisions, task: x.decisions ? 'decisions' : '', warn: '', go: null };
  ovRepaint();
  setTimeout(() => { const e = document.getElementById('qsJobBox'); if (e && e.scrollIntoView) e.scrollIntoView({ block: 'nearest' }); }, 30);
}
function qsJobTasks() {          // every task, in the table's order, Everything else last; a decision model has the one job
  if (!qs.d) return [];
  if (qs.job && qs.job.decisions) return [{ key: 'decisions', label: QS_WORDS.decisions }];
  const mark = (t, label) => label + (t && t.setInRouting ? ' (' + QS_WORDS.inRouting + ')' : '');
  return qsOrdered().map(t => ({ key: t.key, label: mark(t, t.label) })).concat([{ key: 'everything_else', label: mark(qs.d.everythingElse, QS_WORDS.everything) }]);
}
function qsJobHtml() {
  const j = qs.job;
  if (!j) return '';
  const opts = '<option value="">' + esc(QS_WORDS.jobChoose) + '</option>' + qsJobTasks().map(t => '<option value="' + esc(t.key) + '"' + (j.task === t.key ? ' selected' : '') + '>' + esc(t.label) + '</option>').join('');
  return '<div class="mp-card" id="qsJobBox" role="group" aria-label="' + esc(QS_WORDS.jobTitle(j.label)) + '"><b>' + esc(QS_WORDS.jobTitle(j.label)) + '</b> <span class="lm-muted">' + esc(j.model) + (j.service ? ' \u00b7 ' + esc(j.service) : '') + '</span>' +
    '<div class="qs-job"><select id="qsJobSel" aria-label="' + esc(QS_WORDS.jobChoose) + '" onchange="qsJobPick(this.value)">' + opts + '</select><button type="button" class="primary"' + (j.task ? '' : ' disabled') + ' onclick="qsJobUse()">' + esc(QS_WORDS.use) + '</button><button type="button" class="ghost" onclick="qsJobCancel()">' + esc(QS_WORDS.cancel) + '</button>' +
    (j.decisions ? '' : '<span class="qs-note" style="margin:0">or <a class="lm-link" role="button" tabindex="0" onclick="qsJobSeveral()">' + esc(QS_WORDS.jobSeveral) + '</a></span>') + '</div>' +
    (j.warn ? mpWarn(j.warn, { cls: 'lm-warn ov-warnline', attrs: 'style="margin-top:8px"' }) : '') + '</div>';
}
function qsJobPick(v) { if (qs.job) { qs.job.task = v; qs.job.warn = ''; ovRepaint(); } }
function qsJobCancel() { qs.job = null; ovRepaint(); }
function qsJobSeveral() { qs.job = null; qsDismissOthers('none'); qs.several = { ticked: {}, service: null, model: null }; ovRepaint(); }
function qsJobResolve(j, task) {          // the service and exact model name this task's own list offers for the model the Providers page named; {err} when it is not offered
  const e = qs.opts[qsOptKey(task)], list = e && e.data && e.data.services;
  if (!list) return { err: 'service' };
  const same = (a, b) => String(a || '').toLowerCase() === String(b || '').toLowerCase();
  const bare = j.decisions && String(j.model).indexOf(j.service + '/') === 0 ? String(j.model).slice(j.service.length + 1) : j.model;
  for (const s of j.decisions ? list.filter(s => same(s.service, j.service)) : list) {          // (two services can offer a decision model of the same name)
    const m = s.models.find(x => same(x.ai, bare) || same(x.ai, j.model) || same(x.name, j.model) || same(String(x.ai).split('/').slice(1).join('/'), j.model));
    if (m) return { service: s.service, ai: m.ai };
  }
  const bySvc = list.find(s => same(s.service, j.service) || same(s.shown, j.service));
  return { err: bySvc && bySvc.configured ? 'model' : 'service' };
}
async function qsJobUse() {
  const j = qs.job;
  if (!j || !j.task || qs.busy) return;
  j.warn = '';
  await qsEnsureOptions(j.task);
  const r = qsJobResolve(j, j.task), t = qsJobTasks().find(x => x.key === j.task);
  if (r.err) { j.warn = r.err === 'model' ? QS_WORDS.jobNoModel(j.label, t ? t.label : j.task) : QS_WORDS.jobNoService(j.service || j.label); ovRepaint(); return; }
  j.go = j.task;
  await qsCommit(j.task, r.service, r.ai, true);
}
function qsFlashRow(key) {          // the row that changed is tinted for a few seconds, with "Now answers <task>" in its place, then goes back to normal
  const t = qsRowByKey(key);
  qs.flash = { key: key, label: key === 'everything_else' ? QS_WORDS.everything : (t && t.label) || key };
  qs.tq = ''; qs.all = true;
  setTimeout(() => { if (qs.flash && qs.flash.key === key) { qs.flash = null; ovRepaint(); } }, 5000);
}
"""
