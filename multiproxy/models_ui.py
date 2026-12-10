"""The dashboard's Models tab (2026-10-26, design/mockup-model-management.html): every downloaded model on each PC, where it is used, with Start / Stop / Remove / Add / Delete.

One table per PC, a PC picker only when there is more than one. Every action calls the same routes the Local device, Decisions, Voice and Other devices tabs call (nothing is
written twice), and Remove uses the Local device tab's own one pop-up (`lmRemoveFlow`). All the words of the tab are in `MD_WORDS`, in one place. The status is a dot and a word
(the Overview's `ovDot`), and the buttons sit on the right in two fixed slots so the first buttons line up in one column and the second buttons in another.
"""

import tab_desc_ui

MODELS_TAB_HTML = """<div class="tab" id="tabModels" onclick="showMainTab('models')">Models</div>"""

MODELS_PANE_HTML = """
  <div id="paneModels" style="display:none">
    """ + tab_desc_ui.html("models") + """<div id="mdBody"><div class="lm-muted">Looking at your devices…</div></div>
  </div>
"""

MODELS_CSS = r"""
  /* Models tab -- md-* classes; the ov-table / ov-fixed table, the ov-dot dots, lm-* text and the op-modal pop-up are reused */
  .md-pick { display:flex; gap:8px; flex-wrap:wrap; margin:0 0 12px }
  .md-table { table-layout:fixed; width:100% }
  .md-table col.c-size { width:6rem } .md-table col.c-used { width:14rem } .md-table col.c-st { width:11.5rem } .md-table col.c-act { width:13.5rem }
  .md-table col.c-note { width:22rem }
  .md-table td { overflow:hidden; text-overflow:ellipsis; white-space:nowrap }
  .md-table td.md-act { overflow:visible; text-align:right }
  .md-table th.md-act { text-align:right }
  .md-slots { display:flex; justify-content:flex-end; gap:8px }
  .md-slot { width:6rem; display:flex; justify-content:flex-end }
  .md-slot button { min-width:5.5rem }
  .md-own { color:var(--muted); font-size:0.78rem }
  .md-foot { margin:10px 0 0; display:flex; gap:12px; flex-wrap:wrap; align-items:center; color:var(--muted); font-size:0.85rem }
  .md-files-head { margin-bottom:14px }
  .md-note { color:var(--muted); font-size:0.85rem; margin:8px 0 0 }
  .md-st { white-space:nowrap }
  /* One card (2026-11-24, design/mockup-models-page.html): the Speeds card, header, count, tag and table styles (sk-*) and lc-* are reused; only what is new is here */
  .md-top { display:flex; align-items:center; justify-content:space-between; gap:10px 16px; flex-wrap:wrap; margin:0 0 12px }
  .md-seg { display:inline-flex; gap:4px; flex-wrap:wrap; padding:3px; border:1px solid var(--line); border-radius:10px; background:var(--panel) }
  .md-seg button { display:inline-flex; align-items:center; gap:7px; border:1px solid transparent; background:transparent; color:var(--muted); border-radius:8px; padding:4px 12px; font:inherit; font-size:0.85rem; cursor:pointer }
  .md-seg button:hover { color:var(--text) }
  .md-seg button.on { border-color:var(--accent); color:var(--text); font-weight:600 }
  .md-seg button:focus-visible { outline:2px solid var(--accent); outline-offset:1px }
  .md-seg .md-n { color:var(--muted); font-size:0.78rem; font-variant-numeric:tabular-nums }
  .md-card .sk-table td.num, .md-card .sk-table th.num { font-variant-numeric:tabular-nums }
  .md-card .sk-table td { vertical-align:middle }
  .md-card tr.ov-group td { background:color-mix(in srgb, var(--text) 4%, var(--panel)); color:var(--soft); font-size:0.76rem; letter-spacing:0.04em; text-transform:uppercase; padding:7px 14px }          /* the Overview tables' group row */
  .md-table td.md-need { white-space:normal }          /* "Needed by 5 chat models and Quick decisions" wraps instead of being cut */
  .sk-tag.md-used { margin:0 6px 0 0; cursor:pointer; font:inherit; color:var(--text); background:transparent; border:1px solid var(--line2, var(--muted)) }          /* the table's own font, an outline only */
  .sk-tag.md-used:hover, .sk-tag.md-used:focus-visible { background:transparent; border-color:var(--accent) }          /* the page's own button:hover would fill it with the accent */
  span.sk-tag.md-used { cursor:default; color:var(--muted) }
  tr.md-dim { opacity:0.72; transition:opacity .15s }
  tr.md-dim:hover, tr.md-dim:focus-within { opacity:1 }
  .md-slot { width:6.5rem } .md-slot button { min-width:6rem }
  /* a switched-off button looks off: the page's own disabled look, which a ghost button's transparent style was hiding */
  .md-table button.ghost:disabled, .md-table button.ghost:disabled:hover { background:var(--line); color:var(--muted); border-color:var(--line); cursor:not-allowed }
  .md-card .md-foot { margin:0; padding:11px 16px; background:var(--panel2, var(--bg)); border-top:1px solid var(--line) }
  .md-card .md-foot code { font-size:0.74rem; padding:1px 7px; border-radius:6px; border:1px solid var(--line); background:var(--bg); color:var(--accent-text) }
  .md-card .md-note { padding:0 16px 12px }
"""

MODELS_JS = r"""// ---------------- Models tab (every downloaded model on each PC) ----------------
const MD_WORDS = {
  heads: { model: 'Model', size: 'Size', used: 'Used by', status: 'Status' },
  notUsed: 'Not in use', ownTag: '(your file)',
  neededBy: (chat, decisions) => 'Needed by ' + [chat ? chat + ' chat model' + (chat === 1 ? '' : 's') : '', decisions ? 'Quick decisions' : ''].filter(Boolean).join(' and '),
  start: 'Start', stop: 'Shut down', remove: 'Remove', add: 'Add', del: 'Delete',
  removeTip: 'Takes it out of MultiProxy. You choose whether the files stay on this PC.', delTip: 'Deletes the files from this PC.',
  kinds: { chat: 'Chat', decision: 'Decisions', voice: 'Voice', engine: 'Engine' },
  filters: { all: 'All', added: 'Added', notAdded: 'Not added' }, addModel: '+ Add model', cardTitle: 'Downloaded models',
  folder: 'Models folder', openFolder: 'Open folder',
  usedFree: (used, free, drive) => (used ? used + ' used, ' : '') + (free ? free + ' free' + (drive ? ' on ' + drive : '') : ''),
  runnerInUse: 'Engine still in use · MultiProxy is using this engine right now.',          // Gemini's words (2026-12-04), "Lead-in · details" (a hover: shown as plain words)
  runnerCurrent: 'Current engine · MultiProxy runs local models with this version, so it can\u2019t be deleted.',          // the same hover while nothing runs from it
  filesTitle: total => 'Engine and download files' + (total ? ', ' + total : ''), show: 'Show', hide: 'Hide', filesHead: 'File', noteHead: 'Note',
  filesFolder: 'Downloads folder:', deleteUnused: 'Delete all unused',
  deleteUnusedAsk: size => 'Delete unused files? · Frees ' + size + ' and can\u2019t be undone. Files used by an installed model or engine aren\u2019t touched.',
  deleteUnusedGo: 'Delete files',
  noModels: 'No models are downloaded on this PC yet.',
  offline: 'This PC is offline',
};
let mdSt = null, mdTimer = null, mdPc = 'this', mdErr = '', mdBusy = false, mdFilesOpen = false, mdFilter = 'all';
function mdOpened() { mdLoad(); if (!mdTimer) mdTimer = setInterval(mdLoad, 5000); }
function mdClosed() { if (mdTimer) { clearInterval(mdTimer); mdTimer = null; } }
let mdLoading = false;
async function mdLoad() {
  if (mdBusy || mdLoading) return;                           // (a slow answer is never joined by a new request every 5 s)
  mdLoading = true;
  try { mdSt = await (await fetchWithin('/config/models-tab')).json(); } catch (e) { mdLoading = false; if (!mdSt) (typeof reportDrawFailure === 'function' && reportDrawFailure('models', e, 'mdBody', "🛑 Couldn't load models · Couldn't read the models. Check that MultiProxy is still running.")); return; }
  mdLoading = false;
  try { mdRender(); } catch (e) { (typeof reportDrawFailure === 'function' && reportDrawFailure('models', e, 'mdBody', "🛑 Couldn't load models · Couldn't read the models. Check that MultiProxy is still running.")); }
}
// After any action: ask the page again, and the Local device tab too if it is there (the same list is drawn on both).
async function mdAct(fn) {
  mdBusy = true; mdErr = '';
  try { await fn(); } catch (e) { mdErr = e.message; }
  mdBusy = false;
  await mdLoad();
  if (typeof lmRefresh === 'function') lmRefresh();
}
// "Dialogue, Actions, Memory" for three or fewer; "Dialogue, Actions and 8 more" for a long list (the full list is the hover).
function mdNames(list) { return list.length <= 3 ? list.join(', ') : list.slice(0, 2).join(', ') + ' and ' + (list.length - 2) + ' more'; }
// Where a job's tab is: Quick decisions and Voice have their own; every other job is set on the Routing tab (it falls back to the Overview while Quick Switch hides Routing).
function mdUsedTab(n) { return n === 'Quick decisions' ? 'decisions' : (n === 'Voice' ? 'voice' : 'routing'); }
function mdUsedCell(r) {
  const u = r.usedBy || [];
  if (!u.length) return '<td><span class="soft">' + esc(MD_WORDS.notUsed) + '</span></td>';
  if (r.kind === 'llama-runner') return '<td class="md-need" title="' + esc(u.join(', ')) + '"><span class="soft">' + esc(MD_WORDS.neededBy(r.chatModels, r.quickDecisions)) + '</span></td>';
  const tag = n => '<button type="button" class="sk-tag md-used" title="Open the ' + esc(n) + ' settings" onclick="showMainTab(\'' + mdUsedTab(n) + '\')">' + esc(n) + '</button>';
  return '<td title="' + esc(u.join(', ')) + '">' + u.slice(0, 2).map(tag).join('') + (u.length > 2 ? '<span class="sk-tag md-used">+' + (u.length - 2) + '</span>' : '') + '</td>';
}
// The kind of a model, from what it is (the row's own kind, or what a kept download is for): a chat model, the decision model, a voice model, or an engine build.
function mdKind(r) {
  if (r.kind === 'decision' || (r.kind === 'kept-dl' && r.what === 'decision')) return 'decision';
  if (r.kind === 'voice' || (r.kind === 'kept-dl' && r.what === 'voice')) return 'voice';
  if (r.kind === 'llama-runner') return 'engine';
  return 'chat';
}
function mdIsAdded(r) { return r.kind !== 'kept' && r.kind !== 'kept-dl'; }
function mdLevel(s) { return s === 'running' || s === 'inuse' ? 'ok' : (s === 'loading' ? 'warn' : (s === 'error' ? 'bad' : 'off')); }
// The first button (Start / Stop / Add) and the second (Remove / Delete) each have a fixed slot, so they line up down the table.
function mdBtn(label, onclick, primary, off) {
  const danger = label === MD_WORDS.remove || label === MD_WORDS.del || label === MD_WORDS.stop;
  const tip = off ? LM_OFF.hover : (label === MD_WORDS.remove ? MD_WORDS.removeTip : (label === MD_WORDS.del ? MD_WORDS.delTip : ''));
  return '<button class="ghost' + (danger ? ' lc-del' : '') + '"' + (off ? ' disabled' : '') + (tip ? ' title="' + esc(tip) + '"' : '') + ' onclick="' + onclick + '">' + esc(label) + '</button>';
}
function mdActions(pc, r) {
  const q = s => "'" + jsq(s) + "'";
  let a = '', b = '';
  if (!pc.this) {        // another PC: Start / Shut down only, as its own tabs do it; nothing is added or removed from here
    if (r.canRun && r.status !== 'loading') {
      const on = r.status === 'running';
      a = mdBtn(on ? MD_WORDS.stop : MD_WORDS.start, r.kind === 'voice' || r.kind === 'decision' ? 'mdRemoteEngine(' + q(r.kind) + ', ' + q(pc.id) + ', ' + q(on ? 'stop' : 'start') + ')'
        : 'mdRemote(' + q(pc.id) + ', ' + q(r.program) + ', ' + q(r.id) + ', ' + q(on ? 'unload' : 'load') + ')');
    }
  } else if (r.kind === 'kept') {
    a = mdBtn(MD_WORDS.add, 'mdAddKept(' + q(r.id) + ')', true);
    b = mdBtn(MD_WORDS.del, 'mdDeleteKept(' + q(r.id) + ', ' + q(r.name) + ', ' + q(r.sizeText || '') + ')');
  } else if (r.kind === 'llama-runner') {        // a llama.cpp runner build: the current one, and one something runs from, are greyed
    b = r.canDelete ? mdBtn(MD_WORDS.del, 'mdDeleteRunner(' + q(r.dirName) + ', ' + q(r.name) + ', ' + q(r.sizeText || '') + ')')
      : '<button class="ghost lc-del" disabled title="' + esc(r.status === 'inuse' ? MD_WORDS.runnerInUse : MD_WORDS.runnerCurrent) + '">' + esc(MD_WORDS.del) + '</button>';
  } else if (r.kind === 'kept-dl' || r.kind === 'runner' || r.kind === 'orphan') {        // a download in the kept store: a decision or voice model (Add + Delete), a runner or a leftover file (Delete)
    if (r.kind === 'kept-dl') a = mdBtn(MD_WORDS.add, 'mdAddDownload(' + q(r.what) + ', ' + q(r.modelKey) + ')', true);
    b = mdBtn(MD_WORDS.del, 'mdDeleteDownload(' + q(r.names.join('|')) + ', ' + q(r.name) + ', ' + q(r.sizeText || '') + ', ' + q((r.usedBy || []).join('|')) + ')');
  } else {
    const run = r.kind !== 'decision' && r.kind !== 'voice' ? true : r.canRun !== false;
    if (run && r.status !== 'loading') a = mdBtn(r.status === 'running' ? MD_WORDS.stop : MD_WORDS.start, 'mdRun(' + q(r.kind) + ', ' + q(r.id) + ', ' + q(r.status === 'running' ? 'stop' : 'start') + ')', false, r.status !== 'running' && (r.kind === 'model' || r.kind === 'own') && !!(mdSt && mdSt.modelsOff));      // the Settings switch: no model starts here
    b = mdBtn(MD_WORDS.remove, 'mdRemove(' + q(r.kind) + ', ' + q(r.id) + ', ' + q(r.name) + ', ' + q(r.sizeText || '') + ', ' + q((r.usedBy || []).join('|')) + ')');
  }
  return '<td class="md-act"><div class="md-slots"><div class="md-slot">' + a + '</div><div class="md-slot">' + b + '</div></div></td>';
}
const MD_GROUPS = ['chat', 'voice', 'decision', 'engine'];
// One heading row per kind that has rows to show; inside it the added models first, then the ones only on disk.
function mdGroups(pc, shown) {
  return MD_GROUPS.map(k => {
    const mine = shown.filter(r => mdKind(r) === k);
    if (!mine.length) return '';
    return '<tr class="ov-group"><td colspan="5">' + esc(MD_WORDS.kinds[k]) + '</td></tr>' +
      mine.filter(mdIsAdded).concat(mine.filter(r => !mdIsAdded(r))).map(r => mdRow(pc, r)).join('');
  }).join('');
}
function mdRow(pc, r) {
  return '<tr' + (mdIsAdded(r) ? '' : ' class="md-dim"') + '><td title="' + esc(r.name) + '"><b>' + esc(r.name) + '</b>' +
    (r.kind === 'own' ? ' <span class="md-own">' + esc(MD_WORDS.ownTag) + '</span>' : '') + '</td>' +
    '<td class="num">' + (r.sizeText ? esc(r.sizeText) : '<span class="soft">-</span>') + '</td>' + mdUsedCell(r) +
    '<td class="md-st" title="' + esc(r.word) + '">' + ovDot(mdLevel(r.status)) + esc(r.word) + '</td>' + mdActions(pc, r) + '</tr>';
}
function mdFilterBar(rows) {
  const n = { all: rows.length, added: rows.filter(mdIsAdded).length, notAdded: rows.filter(r => !mdIsAdded(r)).length };
  const key = { all: 'all', added: 'added', notAdded: 'notadded' };
  return '<span class="md-seg" role="group" aria-label="Filter the list">' + Object.keys(key).map(f =>
    '<button type="button" class="' + (mdFilter === key[f] ? 'on' : '') + '" aria-pressed="' + (mdFilter === key[f]) + '" onclick="mdSetFilter(\'' + key[f] + '\')">' + esc(MD_WORDS.filters[f]) + ' <span class="md-n">' + n[f] + '</span></button>').join('') + '</span>';
}
function mdSetFilter(f) { mdFilter = f; mdRender(); }
function mdTable(pc) {
  const rows = pc.rows || [];
  const shown = rows.filter(r => mdFilter === 'all' || (mdFilter === 'added') === mdIsAdded(r));
  let h = '<div class="sk-card md-card"><div class="sk-ch"><h3 class="sk-ct">' + esc(MD_WORDS.cardTitle) + ' · ' + esc(pc.name) + '</h3><span class="sk-count">' + rows.length + '</span><span class="lc-grow"></span>' + (rows.length ? mdFilterBar(rows) : '') + '</div>';
  h += '<table class="sk-table md-table"><colgroup><col><col class="c-size"><col class="c-used"><col class="c-st"><col class="c-act"></colgroup><tr><th>' + esc(MD_WORDS.heads.model) + '</th><th class="num">' + esc(MD_WORDS.heads.size) +
    '</th><th>' + esc(MD_WORDS.heads.used) + '</th><th>' + esc(MD_WORDS.heads.status) + '</th><th class="md-act"></th></tr>';
  h += mdGroups(pc, shown);
  h += '</table>';
  if (!rows.length && (pc.online === false || !pc.unknown)) h += '<div class="md-note">' + (pc.online === false ? mpWarnText(MD_WORDS.offline) : esc(MD_WORDS.noModels)) + '</div>';
  if (pc.note) { const p = mpWarnParts(pc.note); h += '<div class="md-note">' + (p.lead && p.rest ? '<b>' + esc(p.lead) + '</b> ' + esc(p.rest) : esc(pc.note)) + '</div>'; }          // a plain status (no amber): its lead-in in bold
  if (pc.folder || pc.freeBytes || pc.usedBytes) {
    const fmt = n => n ? lmFmt(n) : '';
    h += '<div class="md-foot">' + (pc.folder ? '<span>' + esc(MD_WORDS.folder) + ' <code>' + esc(pc.folder) + '</code></span>' : '') +
      (pc.this && pc.folder ? '<button class="ghost" onclick="mdOpenFolder()">' + esc(MD_WORDS.openFolder) + '</button>' : '') +
      '<span>' + esc(MD_WORDS.usedFree(fmt(pc.usedBytes), fmt(pc.freeBytes), pc.drive)) + '</span></div>';
  }
  return h + mdFiles(pc) + '</div>';
}
// + Add model: this PC's Pick a model card on Local device; another PC's own card on Other devices.
function mdAddModel(id) {
  if (id === 'this') { showMainTab('local'); if (typeof ldGoto === 'function') ldGoto('lmPick'); return; }
  showMainTab('other');
  if (typeof opOpenAt === 'function') opOpenAt(id);
}
// "Engine and download files": closed by default, one line with the total; opened it lists the kept downloads that are not models (engine builds, leftovers).
function mdFilesRow(pc, r) {
  const q = s => "'" + jsq(s) + "'";
  return '<tr><td title="' + esc(r.name) + '"><b>' + esc(r.name) + '</b></td><td>' + (r.sizeText ? esc(r.sizeText) : '<span class="soft">-</span>') + '</td>' +
    '<td title="' + esc(r.note || '') + '">' + esc(r.note || '') + '</td><td class="md-st" title="' + esc(r.word) + '">' + ovDot(mdLevel(r.status)) + esc(r.word) + '</td>' +
    '<td class="md-act"><div class="md-slots"><div class="md-slot"></div><div class="md-slot">' +
    mdBtn(MD_WORDS.del, 'mdDeleteDownload(' + q(r.names.join('|')) + ', ' + q(r.name) + ', ' + q(r.sizeText || '') + ', ' + q((r.usedBy || []).join('|')) + ')') + '</div></div></td></tr>';
}
function mdFiles(pc) {
  const f = pc.files;
  if (!pc.this || !f || !(f.rows || []).length) return '';
  const toggle = '<button type="button" class="ghost" onclick="mdToggleFiles()">' + esc(mdFilesOpen ? MD_WORDS.hide : MD_WORDS.show) + '</button>';
  let h = '<div class="md-foot md-files-head"><b>' + esc(MD_WORDS.filesTitle(f.totalText)) + '</b>' + toggle + '</div>';
  if (!mdFilesOpen) return h;
  h += '<table class="sk-table md-table"><colgroup><col><col class="c-size"><col class="c-note"><col class="c-st"><col class="c-act"></colgroup><tr><th>' + esc(MD_WORDS.filesHead) + '</th><th>' + esc(MD_WORDS.heads.size) +
    '</th><th>' + esc(MD_WORDS.noteHead) + '</th><th>' + esc(MD_WORDS.heads.status) + '</th><th class="md-act"></th></tr>';
  for (const r of f.rows) h += mdFilesRow(pc, r);
  h += '</table><div class="md-foot">' + (f.folder ? '<span>' + esc(MD_WORDS.filesFolder) + ' <code>' + esc(f.folder) + '</code></span><button class="ghost" onclick="mdOpenDownloads()">' + esc(MD_WORDS.openFolder) + '</button>' : '') +
    ((f.unusedNames || []).length ? '<button class="ghost" onclick="mdDeleteUnused(' + "'" + jsq(f.unusedText || '') + "'" + ')">' + esc(MD_WORDS.deleteUnused) + '</button>' : '') + '</div>';
  return h;
}
function mdToggleFiles() { mdFilesOpen = !mdFilesOpen; mdRender(); }
function mdOpenDownloads() { mdAct(() => lmPost('/config/settings/open-folder', { what: 'downloads' })); }
function mdDeleteUnused(sizeText) {
  ownAsk(MD_WORDS.deleteUnusedAsk(sizeText), MD_WORDS.deleteUnusedGo, { lead: true }).then(ok => { if (ok) mdAct(() => lmPost('/config/models-tab/delete-unused-downloads', {})); });
}
function mdRender() {
  const box = document.getElementById('mdBody');
  if (!box || !mdSt) return;
  const pcs = mdSt.pcs || [];
  if (!pcs.some(p => p.id === mdPc)) mdPc = 'this';
  let h = '';
  const pc = pcs.find(p => p.id === mdPc);
  h += '<div class="md-top">' + (pcs.length > 1 ? '<span class="md-seg" role="group" aria-label="Choose a PC">' + pcs.map(p => '<button type="button" class="' + (p.id === mdPc ? 'on' : '') + '" aria-pressed="' + (p.id === mdPc) +
    '" onclick="mdPick(\'' + jsq(p.id) + '\')">' + ovDot(p.online === false ? 'bad' : 'ok') + esc(p.name) + ' <span class="md-n">' + (p.rows || []).length + '</span></button>').join('') + '</span>' : '<span></span>') +
    '<button class="ghost" onclick="mdAddModel(\'' + (pc ? jsq(pc.id) : 'this') + '\')">' + esc(MD_WORDS.addModel) + '</button></div>';
  if (pc) h += mdTable(pc);
  if (mdErr) h += mpWarn(mdErr, { err: true, cls: 'lm-err' });
  box.innerHTML = h;
}
function mdPick(id) { mdPc = id; mdRender(); }
function mdOpenFolder() { mdAct(() => lmPost('/config/settings/open-folder', { what: 'models' })); }
function mdRun(kind, id, what) {
  const url = kind === 'decision' ? '/config/decisions/' + what : (kind === 'voice' ? '/config/voice/' + what : '/config/local-models/' + what);
  const body = kind === 'decision' ? { pc: 'this' } : (kind === 'voice' ? {} : { id });
  mdAct(() => lmPost(url, body));
}
function mdRemote(pcId, program, model, action) { mdAct(() => lmPost('/config/other-pcs/courier/action', { id: pcId, program, action, model })); }
function mdRemoteEngine(kind, pcId, what) {
  mdAct(() => kind === 'voice' ? lmPost('/config/voice/pc/' + what, { id: pcId }) : lmPost('/config/decisions/' + what, { pc: pcId }));
}
function mdRemove(kind, id, name, sizeText, usedBy) {
  const used = usedBy ? usedBy.split('|') : [];
  if (kind === 'decision' || kind === 'voice') {        // the same one pop-up as a downloaded chat model: keep the files, or delete them too
    lmRemoveFlow(id, name, false, sizeText, used).then(r => {
      if (r) mdAct(() => kind === 'decision' ? lmPost('/config/decisions/uninstall', { pc: 'this', model: id, deleteFiles: r.deleteFiles }) : lmPost('/config/voice/uninstall', { model: id, deleteFiles: r.deleteFiles }));
    });
    return;
  }
  lmRemoveFlow(id, name, kind === 'own', sizeText, used).then(r => { if (r) mdAct(() => lmPost('/config/local-models/remove', { id, deleteFiles: r.deleteFiles })); });
}
// Add from the kept files: the engines' own install checks each file's size and checksum first and downloads nothing that is kept.
function mdAddDownload(what, key) {
  mdAct(() => what === 'decision' ? lmPost('/config/decisions/install', { pc: 'this', model: key }) : lmPost('/config/voice/install', { model: key }));
}
function mdDeleteDownload(names, name, sizeText, usedBy) {
  const used = usedBy ? usedBy.split('|') : [];
  const go = ok => { if (ok) mdAct(() => lmPost('/config/models-tab/delete-downloads', { names: names.split('|') })); };
  if (used.length) ownAskRemove(LM_REMOVE_WORDS.deleteGo + ' ' + name + '?', LM_REMOVE_WORDS.deleteAsk(name, sizeText), LM_REMOVE_WORDS.deleteGo, null, used).then(go);
  else ownAsk(LM_REMOVE_WORDS.deleteAsk(name, sizeText), LM_REMOVE_WORDS.deleteGo).then(go);
}
function mdDeleteRunner(dir, name, sizeText) {
  ownAsk(LM_REMOVE_WORDS.deleteAsk(name, sizeText), LM_REMOVE_WORDS.deleteGo).then(ok => { if (ok) mdAct(() => lmPost('/config/local-models/delete-engine-build', { dir })); });
}
function mdAddKept(id) { mdAct(() => lmPost('/config/local-models/add-kept', { id })); }
function mdDeleteKept(id, name, sizeText) {
  ownAsk(LM_REMOVE_WORDS.deleteAsk(name, sizeText), LM_REMOVE_WORDS.deleteGo).then(ok => { if (ok) mdAct(() => lmPost('/config/local-models/delete-kept', { id })); });
}
"""
