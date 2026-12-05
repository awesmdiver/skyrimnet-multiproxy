"""The Quick switch tab's new-task card and "Make a preset" (director, 2026-11-29; design/mockup-new-tasks-preset.html). The checking and the memory are new_tasks.py, the preset's
rules new_tasks_preset.py.

One card above the Quick switch card, only while there is something to decide: the new tasks grouped by the mod that declares them, "Make a preset", "Type them yourself" (the same
tasks as the names to type, each copying when clicked) and "Leave them as they are". "Make a preset" opens a pop-up in three views: review what will change, name the preset, and
the steps to import it. A task still waiting for a decision gets a small "New task" word beside its own name in its row (never instead of the name);
a task that was left shows "You left this task as it is." and "Ask me again" there. The card's words come from the server (`new_tasks.WORDS`); the pop-up's are NTP_WORDS here, and the ones the first-time setup already says (its review
warnings, import steps and buttons) are used from WC_WORDS (welcome_ui.py), never retyped. MultiProxy never writes into SkyrimNet's folders.

Plain strings spliced into multiproxy.py's page. Everything from the server goes through esc().
"""

CSS = r"""
  /* Quick switch tab: the new-task card (2026-11-29) -- nt-* classes; the pop-up is ntp-*. Theme variables only. */
  #qsNewTasks .nt-card { margin:0 0 14px; background:var(--panel); border:1px solid var(--line); border-left:3px solid var(--accent); border-radius:10px; overflow:hidden }
  #qsNewTasks .nt-top { padding:13px 16px 12px; border-bottom:1px solid var(--line) }
  .nt-eyebrow { display:flex; align-items:center; gap:8px; color:var(--accent-text); font-size:.74rem; font-weight:700; letter-spacing:.07em; text-transform:uppercase; margin-bottom:4px }
  .nt-pill { flex:none; font-size:.72rem; padding:0 9px; border-radius:99px; border:1px solid color-mix(in srgb, var(--accent) 50%, var(--line)); color:var(--accent-text); font-weight:600; letter-spacing:0; font-variant-numeric:tabular-nums }
  #qsNewTasks .nt-head { margin:0; font-size:1rem; font-weight:600; overflow-wrap:anywhere }
  #qsNewTasks .nt-sub { margin:3px 0 0; color:var(--muted); font-size:.85rem; min-height:1.55em }
  #qsNewTasks .nt-sub b { color:var(--text) }
  #qsNewTasks .nt-grid { display:grid; grid-template-columns:repeat(auto-fit, minmax(min(100%, 300px), 1fr)); gap:12px; padding:14px 16px; align-items:stretch }
  #qsNewTasks .nt-mod { background:color-mix(in srgb, var(--text) 4%, var(--panel)); border:1px solid var(--line); border-radius:9px; padding:11px 13px; min-width:0 }
  #qsNewTasks .nt-modh { display:flex; justify-content:space-between; align-items:center; gap:8px; padding-bottom:8px; margin-bottom:10px; border-bottom:1px solid var(--line); font-size:.9rem; font-weight:600 }
  #qsNewTasks .nt-modh > span:first-child { min-width:0; overflow-wrap:anywhere }
  #qsNewTasks .nt-chips { display:flex; flex-wrap:wrap; gap:6px }
  #qsNewTasks .nt-chips code { font-family:ui-monospace, Consolas, monospace; font-size:.79rem; padding:3px 8px; border-radius:6px; background:var(--panel); border:1px solid var(--line); color:var(--text); overflow-wrap:anywhere; max-width:100% }
  #qsNewTasks .nt-chips code.mp-cp { cursor:pointer; display:inline-flex; align-items:center; gap:6px }
  #qsNewTasks .nt-chips code.mp-cp svg { flex:none; width:12px; height:12px; color:var(--muted) }
  #qsNewTasks .nt-chips code.mp-cp:hover, #qsNewTasks .nt-chips code.mp-cp:focus-visible { border-color:var(--accent) }
  #qsNewTasks .nt-chips code.mp-cp.done { color:var(--ok-text); border-color:var(--ok) }
  #qsNewTasks .nt-foot { display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap; padding:11px 16px; background:color-mix(in srgb, var(--text) 4%, var(--panel)); border-top:1px solid var(--line) }
  #qsNewTasks .nt-main { display:flex; gap:8px; flex-wrap:wrap }
  #qsNewTasks button, .ntp button.ntp-btn { font:inherit; font-size:.86rem; padding:6px 14px; border-radius:7px; cursor:pointer; background:transparent; color:var(--text); border:1px solid color-mix(in srgb, var(--text) 28%, var(--line)) }
  #qsNewTasks button.nt-pri, .ntp button.ntp-btn.nt-pri { background:var(--accent); border-color:var(--accent); color:var(--on-accent); font-weight:600 }
  #qsNewTasks button.nt-quiet { border-color:transparent; color:var(--muted); margin-left:auto }
  #qsNewTasks button.nt-quiet:hover { color:var(--text); background:color-mix(in srgb, var(--text) 7%, transparent) }
  #qsNewTasks button:focus-visible, .ntp button:focus-visible { outline:2px solid var(--accent); outline-offset:2px }
  .ntp button.ntp-btn:disabled { opacity:.45; cursor:default }
  /* the pop-up: one frame for the three views; the review is one fixed size, the other two fit what they say */
  .ntp { background:var(--panel); border:1px solid var(--line); border-radius:12px; width:min(980px, 100%); height:min(640px, 92vh); display:flex; flex-direction:column; overflow:hidden; outline:none }
  .ntp.fit { height:auto; max-height:92vh }
  .ntp-head { display:flex; justify-content:space-between; align-items:flex-start; gap:16px; padding:16px 20px 14px; border-bottom:1px solid var(--line) }
  .ntp-head h3 { margin:0; font-size:1.12rem }
  .ntp-head .nt-eyebrow { margin-bottom:4px }
  .ntp-desc { margin:4px 0 0; color:var(--muted); font-size:.85rem }
  .ntp-desc b { color:var(--text) }
  .ntp-count { flex:none; padding:4px 10px; border-radius:999px; border:1px solid var(--line); background:color-mix(in srgb, var(--text) 5%, var(--panel)); font-size:.78rem; font-weight:600; font-variant-numeric:tabular-nums; min-width:128px; text-align:center }
  .ntp-scroll { flex:1 1 auto; min-height:0; overflow:auto }
  .ntp-pad { padding:14px 20px }
  .ntp-pad p { margin:0 0 8px; font-size:.88rem } .ntp-pad .ntp-muted { color:var(--muted) } .ntp-pad ul { margin:4px 0 0; padding-left:20px; color:var(--muted); font-size:.86rem }
  .ntp-note { margin:10px 20px; font-size:.86rem }
  table.ntp-table { width:100%; min-width:640px; border-collapse:separate; border-spacing:0; margin:0 }
  .ntp-table thead th { position:sticky; top:0; z-index:2; text-align:left; background:color-mix(in srgb, var(--text) 7%, var(--panel)); color:var(--muted); font-size:.7rem; font-weight:700; letter-spacing:.08em; text-transform:uppercase; padding:9px 12px; border-bottom:1px solid var(--line) }
  .ntp-table td { padding:8px 12px; font-size:.86rem; vertical-align:middle; border-bottom:1px solid var(--line); overflow-wrap:anywhere }
  .ntp-table .ntp-ck { width:44px; padding-left:20px; padding-right:4px } .ntp-table input { accent-color:var(--accent); width:15px; height:15px }
  .ntp-table tr.ntp-hasw > td { border-bottom:0 }
  .ntp-table tr.ntp-warnrow > td { padding-top:0 }
  .ntp-table tbody tr:not(.ntp-grp):hover > td { background:color-mix(in srgb, var(--text) 5%, transparent) }
  .ntp-table tr.ntp-off > td:not(.ntp-ck) { opacity:.52 }
  .ntp-table tr.ntp-grp > td { background:color-mix(in srgb, var(--text) 4%, var(--panel)); font-weight:600 }
  .ntp-grpl { display:inline-flex; align-items:center; gap:8px }
  .ntp-table .ntp-soft { color:var(--muted) }
  .ntp-table .ntp-warn, .ntp-warnline { font-size:.82rem; margin:2px 0 0 }
  code.ntp-slug { font-family:ui-monospace, Consolas, monospace; font-size:.79rem; padding:2px 8px; border-radius:6px; background:color-mix(in srgb, var(--text) 5%, var(--panel)); border:1px solid var(--line); color:var(--text); display:inline-block }
  .ntp-tag { display:inline-block; padding:1px 8px; margin-right:5px; border-radius:999px; border:1px solid var(--line); color:var(--muted); font-size:.72rem; font-weight:500 }
  .ntp-foot { display:flex; justify-content:space-between; align-items:center; gap:14px; flex-wrap:wrap; padding:12px 20px; background:color-mix(in srgb, var(--text) 4%, var(--panel)); border-top:1px solid var(--line) }
  .ntp-hint { color:var(--muted); font-size:.82rem }
  .ntp-btns { display:flex; gap:10px; margin-left:auto }
  .ntp-step2 { padding:18px 20px 20px; display:flex; flex-direction:column; gap:6px; overflow:auto }
  .ntp-field { display:flex; flex-direction:column; gap:6px; font-size:.86rem; font-weight:600 }
  .ntp-field input { width:100%; max-width:360px; box-sizing:border-box; padding:8px 12px; border-radius:8px; font:inherit; font-weight:400; font-size:.92rem; background:var(--bg); color:var(--text); border:1px solid var(--line) }
  .ntp-field input:focus { outline:none; border-color:var(--accent) }
  .ntp-err { min-height:1.5em; font-size:.84rem; margin:0 0 4px }
  .ntp-safe { display:flex; flex-direction:column; gap:2px; padding:11px 14px; border-radius:9px; background:color-mix(in srgb, var(--text) 5%, var(--panel)); border:1px solid var(--line); color:var(--muted); font-size:.84rem; line-height:1.5 }
  .ntp-safe strong { color:var(--text); font-weight:600 }
  .ntp-lab { display:none }
  @media (max-width:700px) {
    .ntp-head { flex-wrap:wrap; gap:8px }
    table.ntp-table, .ntp-table thead, .ntp-table tbody { display:block; min-width:0; width:100% }
    .ntp-table tr { display:grid; grid-template-columns:44px minmax(0,1fr) }
    .ntp-table thead tr { position:sticky; top:0; z-index:2; background:color-mix(in srgb, var(--text) 7%, var(--panel)) }
    .ntp-table thead th { position:static; background:transparent }
    .ntp-table thead th:nth-child(n+3) { display:none }
    .ntp-table td { min-width:0; border-bottom:0; padding:3px 12px }
    .ntp-table td.ntp-ck { grid-column:1; padding:8px 4px 0 14px }
    .ntp-table tr.ntp-row > td:not(.ntp-ck), .ntp-table tr.ntp-warnrow > td:not(.ntp-ck), .ntp-table tr.ntp-grp > td:not(.ntp-ck) { grid-column:2 }
    .ntp-table tr.ntp-row > td.ntp-ck { grid-row:1 / span 4 }
    .ntp-table tr.ntp-row > td:nth-child(2) { padding-top:8px; font-weight:600 }
    .ntp-table tr.ntp-row:not(.ntp-hasw), .ntp-table tr.ntp-warnrow { border-bottom:1px solid var(--line); padding-bottom:6px }
    .ntp-table tr.ntp-grp { border-bottom:1px solid var(--line) } .ntp-table tr.ntp-grp > td { padding-top:8px; padding-bottom:8px }
    .ntp-lab { display:block; color:var(--muted); font-size:.66rem; font-weight:700; letter-spacing:.08em; text-transform:uppercase; margin-top:2px }
  }
"""

HTML = """<div id="ntpBox" class="op-modal" style="display:none"></div>"""

JS = r"""// ---------------- Quick switch tab: a new SkyrimNet task appears ----------------
let nt = { d: null, at: 0, sig: '', manual: false };
function ntPending(key) { return !!(nt.d && (nt.d.pending || []).some(p => p.key === key)); }
function ntLeftOf(key) { return !!(nt.d && (nt.d.left || []).some(p => p.key === key)); }
// The Quick Switch line's way to a preset, whenever a task has no name of its own (the card may be gone: left, or there at the first look).
function ntToolButton() {
  const p = nt.d && nt.d.preset;
  return p && p.count ? '<button type="button" class="ghost" id="ntAllBtn" onclick="ntpOpen(true)">' + esc(p.button) + '</button>' : '';
}
// A word beside a new task's name, or the "left as it is" line with its way back, in the task's own row of the Quick switch card.
function ntRowNote(t) {
  if (!nt.d) return '';
  const w = nt.d.row || {};
  if (ntPending(t.key)) return ' <span class="soft">' + esc(w.new || '') + '</span>';
  if (ntLeftOf(t.key)) return '<div class="qs-sub">' + esc(w.left || '') + ' <a class="lm-link" role="button" tabindex="0" onclick="ntAgain(\'' + mpJsq(t.key) + '\')">' + esc(w.again || '') + '</a></div>';
  return '';
}
function ntBold(s) { return esc(s).replace(/\*\*(.+?)\*\*/g, '<b>$1</b>'); }
function ntHtml() {
  const n = nt.d && nt.d.notice;
  if (!n) return '';
  const own = nt.manual;          // "Type them yourself": the same tasks as the names to type; each copies when clicked (mpPill, steps_ui.py)
  const groups = (n.groups || []).map(g => '<div class="nt-mod"><div class="nt-modh"><span>' + esc(g.mod) + '</span><span class="nt-pill">' + g.tasks.length + '</span></div><div class="nt-chips">' +
    g.tasks.map(x => own ? mpPill(x.name) : '<code>' + esc(x.task) + '</code>').join('') + '</div></div>').join('');
  return '<div class="nt-card"><div class="nt-top"><div class="nt-eyebrow">' + esc(n.eyebrow) + ' <span class="nt-pill">' + n.count + '</span></div><h3 class="nt-head">' + esc(n.head) + '</h3>' +
    '<p class="nt-sub">' + (own ? ntBold(n.fix) : esc(n.offer)) + '</p></div><div class="nt-grid">' + groups + '</div>' +
    '<div class="nt-foot"><div class="nt-main"><button type="button" class="nt-pri" id="ntMake" onclick="ntpOpen()">' + esc(n.make) + '</button>' +
    '<button type="button" id="ntOwn" aria-pressed="' + own + '" onclick="ntManual()">' + esc(own ? n.hide : n.manual) + '</button></div>' +
    '<button type="button" class="nt-quiet" id="ntLeaveBtn" onclick="ntLeave()">' + esc(n.leave) + '</button></div></div>';
}
function ntShow() {
  const box = document.getElementById('qsNewTasks'), html = ntHtml();
  if (box && box._h !== html) { box._h = html; box.innerHTML = html; }          // only a change redraws it: a name being copied keeps its place and the keyboard
}
function ntManual() { nt.manual = !nt.manual; ntShow(); const b = document.getElementById('ntOwn'); if (b && b.focus) b.focus(); }
function ntApply(d) {
  nt.d = d;
  ntShow();
  const sig = JSON.stringify([(d.pending || []).map(p => p.key), (d.left || []).map(p => p.key), !!(d.preset && d.preset.count)]);
  if (sig !== nt.sig) { nt.sig = sig; if (typeof ovRepaint === 'function') ovRepaint(); }          // the rows follow what the notice says
}
// Called each time the Overview and the Quick switch tab are drawn: SkyrimNet's files are read at most every 30 seconds.
async function ntDraw(force, fresh) {
  if (!document.getElementById('qsNewTasks')) return;
  if (!force && Date.now() - nt.at < 30000) return;
  nt.at = Date.now();
  try {
    const r = await fetch('/config/new-tasks' + (fresh ? '?fresh=true' : ''));
    if (r.ok) ntApply(await r.json());
  } catch (e) {}
}
async function ntPost(action, body) {
  try {
    const r = await fetch('/config/new-tasks/' + action, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    if (r.ok) { nt.at = Date.now(); ntApply(await r.json()); }
  } catch (e) {}
}
function ntLeave() { ntPost('leave', { keys: ((nt.d && nt.d.pending) || []).map(p => p.key) }); }
function ntAgain(key) { ntPost('reconsider', { key: key }); }

// ---------------- "Make a preset": review, name, import ----------------
const NTP_WORDS = {
  step: n => 'New tasks · step ' + n + ' of 2', eye: 'New tasks',
  reviewTitle: 'Review what will change', reviewText: 'For each ticked task, the new preset tells SkyrimNet to use <b>MultiProxy</b> with the name shown. Everything else in your setup stays the same.',
  selected: (n, m) => n + ' of ' + m + ' selected', cols: ['Task', 'SkyrimNet uses now', 'SkyrimNet will use', 'MultiProxy answers with'], allTasks: 'All tasks', allOf: m => 'All ' + m + ' tasks',
  everything: 'Everything else', now: 'Now:', noModel: 'No model set · Choose a model in **Quick Switch**.',
  noteLead: 'Nothing changes yet.', group: 'Dialogue', backupsLead: 'Backups change.', noBackups: 'no backups',
  backupsMany: (n, a, g, k) => 'These ' + n + ' tasks have their own model (' + a + '), so after the import they no longer use ' + g + '\u2019s ' + k + '. You can add backups in Quick Switch.',
  backupsOne: (a, g, k) => 'This task has its own model (' + a + '), so after the import it no longer uses ' + g + '\u2019s ' + k + '. You can add backups in Quick Switch.',
  noteMany: (n, g, a) => 'These ' + n + ' tasks use your ' + g + ' setup today (' + a + '), and the preset keeps it. Later, give any task its own model in Quick Switch.',
  noteOne: (g, a) => 'This task uses your ' + g + ' setup today (' + a + '), and the preset keeps it. Later, give it its own model in Quick Switch.',
  cancel: 'Cancel', next: n => 'Continue (' + n + ') →', reading: 'Reading SkyrimNet...',
  nameTitle: 'Save your new preset', nameText: n => 'Builds on your current SkyrimNet setup and adds the ' + (n === 1 ? '1 task' : n + ' tasks') + ' you selected.',
  taskCount: n => n + (n === 1 ? ' task' : ' tasks'), nameLabel: 'Preset name', safeTitle: 'Safe to import',
  safeText: 'This preset copies your existing SkyrimNet settings and adds only the new tasks you ticked—everything else stays as-is, and your earlier presets are not changed.',
  save: 'Save preset',
  importTitle: 'Import the new preset into SkyrimNet', savedIn: 'We saved your preset in this folder:',
  choose: f => 'Choose <code>' + esc(f) + '</code> and press <b>Select</b>.', pick: n => 'In <b>Model Presets</b>, choose <b>' + esc(n) + '</b> under <b>MY PRESETS</b>.',
  // (2026-12-03) when MultiProxy can't find its providers in SkyrimNet by their address or name: the player picks them, once (drafts)
  askChat: 'Which provider is MultiProxy in SkyrimNet?', askDecisions: 'Which provider is MultiProxy Decisions in SkyrimNet?',
  askHint: 'Provider not found · MultiProxy couldn\u2019t find it. Pick it once and MultiProxy will remember it.',
  stays: 'These stay as they are, because SkyrimNet sends them to another provider:',
};
// From the Quick Switch button the tasks listed need not be new: the lines that say so, without that word.
const NTP_ALL_WORDS = {
  step: n => 'SkyrimNet preset · step ' + n + ' of 2', eye: 'SkyrimNet preset',
  safeText: 'This preset copies your existing SkyrimNet settings and adds only the tasks you ticked—everything else stays as-is, and your earlier presets are not changed.',
};
function ntpWord(k) { return (ntp.all ? NTP_ALL_WORDS : NTP_WORDS)[k]; }
function ntpUrl() {
  const q = [];
  if (ntp.all) q.push('all=true');
  ['chat', 'decisions'].forEach(k => { if (ntp.picks[k]) q.push(k + 'Provider=' + encodeURIComponent(ntp.picks[k])); });
  return '/config/new-tasks/preset' + (q.length ? '?' + q.join('&') : '');
}
let ntp = { open: false, all: false, view: 'review', data: null, off: {}, picks: {}, name: '', err: '', note: '', busy: false, saved: null };
function ntpBox() { return document.getElementById('ntpBox'); }
async function ntpOpen(all) {
  ntp = { open: true, all: !!all, view: 'review', data: null, off: {}, picks: {}, name: '', err: '', note: '', busy: false, saved: null };
  ntpDraw(true);
  await ntpRead();
}
async function ntpRead() {
  let d = null;
  try { const r = await fetch(ntpUrl()); if (r.ok) d = await r.json(); } catch (e) {}
  if (!ntp.open) return;
  if (d) ntpTake(d); else ntp.note = WC_WORDS.failed;
  ntpDraw();
}
function ntpTake(d) {
  ntp.data = d; if (!ntp.name) ntp.name = d.suggestedName || '';
  ['chat', 'decisions'].forEach(k => { const p = (d.providers || {})[k]; if (p && p.how === 'picked' && !ntp.picks[k]) ntp.picks[k] = p.id; });          // a remembered pick shows as picked
}
// The providers a preset must name and MultiProxy could not find: one pick list each (the Decisions tab's choice list look), the save stays off until each is picked.
function ntpAsks() { const a = (ntp.data && ntp.data.ask) || {}; return ['chat', 'decisions'].filter(k => a[k] && a[k].length); }
function ntpNeedsPick() { return ntpAsks().some(k => !ntp.picks[k]); }
async function ntpPickProvider(kind, id) {
  if (ntp.picks[kind] === id) return;
  ntp.picks[kind] = id; ntpDraw();
  await ntpRead();          // the review again: which tasks are MultiProxy's depends on the pick
}
function ntpAskHtml() {
  return ntpAsks().map(k => '<div class="ntp-pad ntp-ask" id="ntpAsk_' + k + '"><span class="dc-lab">' + esc(k === 'chat' ? NTP_WORDS.askChat : NTP_WORDS.askDecisions) + '</span>' +
    '<div class="ntp-muted" style="font-size:.84rem">' + mpWarnText(NTP_WORDS.askHint) + '</div><div role="radiogroup" aria-label="' + esc(k === 'chat' ? NTP_WORDS.askChat : NTP_WORDS.askDecisions) + '">' +
    ntp.data.ask[k].map(p => {
      const on = ntp.picks[k] === p.id, act = 'ntpPickProvider(\'' + k + '\', \'' + jsq(p.id) + '\')';
      return '<div class="dc-opt" role="radio" aria-checked="' + on + '" tabindex="0" onclick="' + esc(act) + '" onkeydown="if (event.key === \' \' || event.key === \'Enter\') { event.preventDefault(); ' + esc(act) + '; }">' +
        '<span class="dc-rad' + (on ? ' on' : '') + '"></span><div class="dc-optn">' + esc(p.name) + '</div></div>';
    }).join('') + '</div></div>').join('');
}
function ntpStaysHtml() {
  const rows = (ntp.data && ntp.data.elsewhere) || [];
  return rows.length ? '<div class="ntp-pad ntp-stays" id="ntpStays"><p class="ntp-muted">' + esc(NTP_WORDS.stays) + '</p><ul>' + rows.map(r => '<li>' + esc(r.name) + ' <span class="ntp-soft">(' + esc(r.providers.join(', ')) + ')</span></li>').join('') + '</ul></div>' : '';
}
function ntpClose() {
  if (ntp.busy) return;
  ntp.open = false;
  ntpDraw();
  const b = document.getElementById(ntp.all ? 'ntAllBtn' : 'ntMake');
  if (b && b.focus) b.focus();
}
function ntpRows() { return (ntp.data && ntp.data.rows) || []; }
function ntpTickable() { return ntpRows().filter(r => r.edit); }
function ntpTicked() { return ntpTickable().filter(r => !ntp.off[r.key]); }
function ntpTick(key, on) { ntp.off[key] = !on; ntpDraw(); }
function ntpTickAll(on) { ntpTickable().forEach(r => { ntp.off[r.key] = !on; }); ntpDraw(); }
function ntpGroups() {
  const out = [], by = new Map();
  ntpRows().forEach(r => { const k = r.mod || (ntp.data && ntp.data.otherWords) || ''; if (!by.has(k)) { by.set(k, []); out.push({ mod: k, last: !r.mod, rows: by.get(k) }); } by.get(k).push(r); });
  return out.sort((a, b) => a.last - b.last);
}
function ntpTickGroup(i, on) { ntpGroups()[i].rows.filter(r => r.edit).forEach(r => { ntp.off[r.key] = !on; }); ntpDraw(); }
// What will answer a task's name: its own choice, else what everything without a choice gets, which depends on whether this save gives any ticked task one (new_tasks_preset.py).
function ntpAnswer(r) { return r.own || (ntpTicked().some(x => x.save) ? ntp.data.restSaved : ntp.data.restIdle); }
function ntpWarn(line) { return mpWarn(line, { cls: 'lm-warn ov-warnline ntp-warn' }); }
function ntpAnswerWords(a) {
  const words = a.how === 'turns' && a.ais.length > 1 ? WC_WORDS.afterTurns(a.model, a.ais.length) : a.model + (a.everythingElse || !a.service ? '' : ' (' + a.service + ')') + WC_WORDS.backups(a.backups);
  return (a.everythingElse ? '<span class="ntp-tag">' + esc(NTP_WORDS.everything) + '</span> ' : '') + esc(words);
}
// A ticked task SkyrimNet answers through Dialogue's name today, where its own choice takes over with the import: what answers it now, under what will.
function ntpNowLine(r, after) {
  if (!r.viaDialogue || !r.edit || ntp.off[r.key]) return '';
  const now = r.today || ntp.data.restIdle, same = x => JSON.stringify(x ? [x.ais, x.ais.length > 1 ? x.how : ''] : null);
  if (same(now) === same(after)) return '';
  if (now && after && ntpAnswerWords(now) === ntpAnswerWords(after)) return '';          // the same words as the answer above: a second line would only repeat it
  return '<div class="ntp-soft ntp-now">' + esc(NTP_WORDS.now) + ' ' + (now ? ntpAnswerWords(now) : esc(WC_WORDS.none)) + '</div>';
}
function ntpAnswerCell(r) {
  const a = ntpAnswer(r), routed = r.setInRouting ? ' <span class="ntp-soft">· ' + esc(WC_WORDS.inRouting) + '</span>' : '';
  if (!a) return ntpWarn(NTP_WORDS.noModel) + routed + ntpNowLine(r, a);
  return ntpAnswerWords(a) + routed + (a.warn ? ntpWarn(a.warn) : '') + ntpNowLine(r, a);
}
function ntpLab(i) { return '<span class="ntp-lab">' + esc(NTP_WORDS.cols[i]) + '</span>'; }          // shown only in a narrow window, where a row stacks
function ntpUsesCell(r) {
  const m = r.uses.models;
  if (!m.length) return wcDash('');
  if (m.length > 1 && !(r.edit === 'partial')) return '<span title="' + esc(m.join(', ')) + '">' + esc(r.uses.rotation === 'random' ? WC_WORDS.modelsRandom(m.length) : WC_WORDS.modelsTurns(m.length)) + '</span>';
  return m.map(x => esc(x)).join('<br>');
}
function ntpWillCell(r) {          // a list shared with other services keeps their names: only MultiProxy's own places change
  if (!r.edit) return '<span class="ntp-soft">' + esc(WC_WORDS.afterAlready) + '</span>';
  return r.will.map(x => x.ours ? '<code class="ntp-slug">' + esc(x.name) + '</code>' : '<span class="ntp-soft">' + esc(x.name) + '</span>').join('<br>');
}
// The first-time review's own safety warnings, in its own words, wherever they apply to a ticked task. One exception here: swapping a single model, with nothing else lost, is what
// this whole screen is about, so "Replaces the whole list" is not said for it.
function ntpRowWarns(r) {
  const out = [], names = r.uses.models;
  if (r.edit === 'whole' && (names.length > 1 || (r.lost && r.lost.length))) out.push(WC_WORDS.warnWhole(names));
  if (r.edit === 'combine') out.push(WC_WORDS.warnCombine(names));
  if (r.lost && r.lost.length) out.push(WC_WORDS.warnLost(r.lost));
  if (r.edit === 'partial' && new Set(r.mpEntries).size > 1) { const a = ntpAnswer(r); if (a) out.push(WC_WORDS.warnSame(r.mpEntries, '`' + a.model + '`' + (a.backups ? ' (with' + WC_WORDS.backups(a.backups).replace('+', '') + ')' : ''))); }
  return out;
}
function ntpBoxFor(id, label, on, total, change) {
  return '<input type="checkbox" id="' + id + '" aria-label="' + esc(label) + '"' + (total && on === total ? ' checked' : '') + (total ? '' : ' disabled') + ' data-some="' + (on > 0 && on < total ? '1' : '') + '" onchange="' + change + '">';
}
// Under the subtitle: only while a ticked task starts with Dialogue's setup (it answers through Dialogue's name today and has no choice of its own). `{answer}` is the service and the
// number of backups, as the column shows them, without the model's long name.
function ntpShortAnswer(a) {
  const who = a.service || a.model;
  if (a.how === 'turns' && a.ais.length > 1) return who + ', ' + WC_WORDS.modelsTurns(a.ais.length);
  return who + (a.backups ? ', ' + a.backups + (a.backups === 1 ? ' backup' : ' backups') : '');
}
// The second note: a ticked task that answers through Dialogue's name today, has a model saved under its own name and has fewer backups than Dialogue's setup. After the import it
// answers with its own pick alone. Tasks whose own pick differs from each other get one note each (the words name the pick); a setup that takes turns has no "backups" to count.
function ntpBackupsHtml() {
  const turns = x => x.how === 'turns' && x.ais.length > 1, by = new Map();
  ntpTicked().filter(r => r.viaDialogue && r.ownSaved && r.own && r.today && !turns(r.own) && !turns(r.today) && r.own.backups < r.today.backups).forEach(r => {
    const a = ntpShortAnswer(r.own) + (r.own.backups ? '' : ', ' + NTP_WORDS.noBackups), k = r.today.backups + (r.today.backups === 1 ? ' backup' : ' backups'), id = a + '|' + k;
    if (!by.has(id)) by.set(id, { a: a, k: k, n: 0 });
    by.get(id).n++;
  });
  return Array.from(by.values()).map((x, i) => '<div class="ntp-safe ntp-note" id="ntpBackupsNote' + (i ? i : '') + '"><span><strong>' + esc(NTP_WORDS.backupsLead) + '</strong> ' +
    esc(x.n === 1 ? NTP_WORDS.backupsOne(x.a, NTP_WORDS.group, x.k) : NTP_WORDS.backupsMany(x.n, x.a, NTP_WORDS.group, x.k)) + '</span></div>').join('');
}
function ntpNoteHtml() {
  const rows = ntpTicked().filter(r => r.asDialogue && r.today);
  if (!rows.length) return ntpBackupsHtml();
  const a = ntpShortAnswer(rows[0].today), g = NTP_WORDS.group;
  const text = rows.length === 1 ? NTP_WORDS.noteOne(g, a) : NTP_WORDS.noteMany(rows.length, g, a);
  return ntpBackupsHtml() + '<div class="ntp-safe ntp-note" id="ntpTopNote"><span><strong>' + esc(NTP_WORDS.noteLead) + '</strong> ' + esc(text) + '</span></div>';
}
function ntpTable() {
  const all = ntpTickable(), on = ntpTicked().length;
  const body = ntpGroups().map((g, i) => {
    const can = g.rows.filter(r => r.edit), had = can.filter(r => !ntp.off[r.key]).length;
    return '<tr class="ntp-grp"><td class="ntp-ck">' + ntpBoxFor('ntpG' + i, NTP_WORDS.allOf(g.mod), had, can.length, 'ntpTickGroup(' + i + ', this.checked)') + '</td><td colspan="4"><span class="ntp-grpl">' + esc(g.mod) + ' <span class="nt-pill">' + g.rows.length + '</span></span></td></tr>' +
      g.rows.map(r => {
        const ticked = !!r.edit && !ntp.off[r.key], off = ticked || !r.edit ? '' : ' ntp-off', warns = ticked ? ntpRowWarns(r) : [];
        return '<tr class="ntp-row' + off + (warns.length ? ' ntp-hasw' : '') + '"><td class="ntp-ck"><input type="checkbox" id="ntpT_' + esc(r.key) + '" aria-label="' + esc(r.name) + '"' + (ticked ? ' checked' : '') + (r.edit ? '' : ' disabled') + ' onchange="ntpTick(\'' + mpJsq(r.key) + '\', this.checked)"></td>' +
          '<td>' + esc(r.name) + '</td><td class="ntp-soft">' + ntpLab(1) + ntpUsesCell(r) + '</td><td>' + ntpLab(2) + ntpWillCell(r) + '</td><td>' + ntpLab(3) + ntpAnswerCell(r) + '</td></tr>' +
          (warns.length ? '<tr class="ntp-warnrow"><td class="ntp-ck"></td><td colspan="4">' + warns.map(ntpWarn).join('') + '</td></tr>' : '');
      }).join('');
  }).join('');
  return '<table class="ntp-table"><thead><tr><th class="ntp-ck">' + ntpBoxFor('ntpAll', NTP_WORDS.allTasks, on, all.length, 'ntpTickAll(this.checked)') + '</th>' + NTP_WORDS.cols.map(c => '<th>' + esc(c) + '</th>').join('') + '</tr></thead><tbody>' + body + '</tbody></table>';
}
function ntpHead(eye, title, desc, count) {
  return '<div class="ntp-head"><div><div class="nt-eyebrow">' + esc(eye) + '</div><h3 id="ntpTitle">' + esc(title) + '</h3>' + (desc ? '<p class="ntp-desc">' + desc + '</p>' : '') + '</div>' +
    (count === null ? '' : '<span class="ntp-count" aria-live="polite">' + esc(count) + '</span>') + '</div>';
}
function ntpButton(id, words, click, main, off) { return '<button type="button" class="ntp-btn' + (main ? ' nt-pri' : '') + '" id="' + id + '" onclick="' + click + '"' + (off ? ' disabled' : '') + '>' + esc(words) + '</button>'; }
function ntpReviewHtml() {
  const d = ntp.data, n = ntpTicked().length, blocked = d && d.blocked;
  let body = '';
  if (ntp.note) body += mpWarn(ntp.note, { cls: 'lm-warn ov-warnline ntp-note', attrs: 'id="ntpNote"' });
  if (blocked) body += '<div class="ntp-note">' + ntpWarn(blocked.words) + (blocked.missing || []).map(ntpWarn).join('') + '</div>';
  if (!d) body += ntp.note ? '' : '<div class="ntp-pad ntp-muted">' + esc(NTP_WORDS.reading) + '</div>';
  else {
    body += ntpAskHtml();
    if (d.rows.length) body += ntpTable();
    body += ntpStaysHtml();
  }
  return ntpHead(ntpWord('step')(1), NTP_WORDS.reviewTitle, NTP_WORDS.reviewText, NTP_WORDS.selected(n, ntpTickable().length)) + ntpNoteHtml() + '<div class="ntp-scroll" id="ntpScroll">' + body + '</div>' +
    '<div class="ntp-foot"><span class="ntp-btns">' + ntpButton('ntpCancel', NTP_WORDS.cancel, 'ntpClose()') +
    ntpButton('ntpNext', NTP_WORDS.next(n), 'ntpGo(\'name\')', true, !n || !!blocked || !d || ntpNeedsPick()) + '</span></div>';
}
function ntpNameHtml() {
  const n = ntpTicked().length;
  return ntpHead(ntpWord('step')(2), NTP_WORDS.nameTitle, esc(NTP_WORDS.nameText(n)), NTP_WORDS.taskCount(n)) +
    '<div class="ntp-step2"><label class="ntp-field"><span>' + esc(NTP_WORDS.nameLabel) + '</span><input type="text" id="ntpName" value="' + esc(ntp.name) + '" autocomplete="off" spellcheck="false" aria-describedby="ntpErr" oninput="ntp.name = this.value" onkeydown="if (event.key === \'Enter\') { event.preventDefault(); ntpSave(); }"></label>' +
    '<div class="ntp-err lm-warn" id="ntpErr" aria-live="polite">' + (ntp.err ? mpWarn(ntp.err, { tag: 'span' }) : '') + '</div>' +
    '<div class="ntp-safe"><strong>' + esc(NTP_WORDS.safeTitle) + '</strong><span>' + esc(ntpWord('safeText')) + '</span></div></div>' +
    '<div class="ntp-foot">' + ntpButton('ntpBack', WC_WORDS.back, 'ntpGo(\'review\')', false, ntp.busy) + '<span class="ntp-btns">' + ntpButton('ntpSaveBtn', NTP_WORDS.save, 'ntpSave()', true, ntp.busy) + '</span></div>';
}
function ntpImportHtml() {
  const s = ntp.saved;
  return ntpHead(ntpWord('eye'), NTP_WORDS.importTitle, '', null) + '<div class="ntp-scroll ntp-pad"><p class="ntp-muted">' + esc(NTP_WORDS.savedIn) + '</p><p>' + mpChip('ntpPath', s.folder) + '</p>' +
    mpSteps([WC_WORDS.steps[0], WC_WORDS.steps[1], NTP_WORDS.choose(s.file), NTP_WORDS.pick(s.listed)]) +
    '<p class="ntp-muted">' + esc(WC_WORDS.goBackLead) + '</p><ul><li>' + WC_WORDS.goBackNone[0] + '</li></ul></div>' +
    '<div class="ntp-foot">' + ntpButton('ntpBack', WC_WORDS.back, 'ntpGo(\'name\')') + '<span class="ntp-btns">' + ntpButton('ntpDone', WC_WORDS.doneIt, 'ntpDone()', true) + '</span></div>';
}
function ntpGo(view) { ntp.view = view; ntp.err = ''; ntpDraw(true); }
function ntpDraw(newView) {
  const box = ntpBox();
  if (!box) return;
  if (!ntp.open) { box.style.display = 'none'; box.innerHTML = ''; return; }
  const was = document.getElementById('ntpScroll'), top = was && !newView ? was.scrollTop : 0;          // a tick redraws the list: it stays where it was, and so does the keyboard
  const keep = !newView && document.activeElement && box.contains(document.activeElement) ? document.activeElement.id : '';
  const h = ntp.view === 'name' ? ntpNameHtml() : ntp.view === 'import' ? ntpImportHtml() : ntpReviewHtml();
  box.style.display = '';
  box.innerHTML = '<div class="ntp' + (ntp.view === 'review' ? '' : ' fit') + '" id="ntpDialog" role="dialog" aria-modal="true" aria-labelledby="ntpTitle" tabindex="-1" onkeydown="if (event.key === \'Escape\') { event.stopPropagation(); ntpClose(); }">' + h + '</div>';
  box.querySelectorAll && box.querySelectorAll('input[data-some="1"]').forEach(e => { e.indeterminate = true; });
  const now = document.getElementById('ntpScroll');
  if (now && top) now.scrollTop = top;
  const f = document.getElementById(keep || (newView && ntp.view === 'name' ? 'ntpName' : 'ntpDialog'));
  if (f && f.focus && (keep || newView)) f.focus();
}
async function ntpSave() {
  if (ntp.busy || !ntp.data) return;
  const keys = ntpTicked().map(r => r.key), asked = JSON.stringify([keys, ntp.name.trim(), ntp.picks]);
  if (ntp.saved && ntp.saved.asked === asked) { ntpGo('import'); return; }          // Back from the import steps and Save again with nothing changed: that file is already there
  ntp.busy = true; ntp.err = ''; ntpDraw();
  let r = null, d = {};
  try {
    r = await fetch('/config/new-tasks/preset', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ keys: keys, name: ntp.name, stamp: ntp.data.stamp, all: ntp.all, chatProvider: ntp.picks.chat || '', decisionsProvider: ntp.picks.decisions || '' }) });
    d = await r.json();
  } catch (e) {}
  ntp.busy = false;
  if (r && r.ok) {
    ntp.saved = Object.assign({ asked: asked }, d); ntp.note = ''; ntpGo('import');
    if (typeof qsLoad === 'function') qsLoad();
    ntDraw(true, true);
    try { const again = await fetch(ntpUrl()); if (again.ok && ntp.open) ntp.data = await again.json(); } catch (e) {}          // (Back: the review as it is now)
    return;
  }
  if (d && d.code === 'stale' && d.review) { ntpTake(d.review); ntp.note = d.detail; ntpGo('review'); return; }
  ntp.err = (d && typeof d.detail === 'string' && d.detail) || WC_WORDS.failed;
  ntpDraw();
  const e = document.getElementById('ntpName');
  if (e && e.focus) e.focus();
}
function ntpDone() { ntpClose(); ntDraw(true, true); }          // SkyrimNet is read again: the tasks that now send MultiProxy's name leave the card by themselves
"""
