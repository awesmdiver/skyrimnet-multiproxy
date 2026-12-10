"""The "Free memory while you play" card on Local device (design/mockup-close-hungry-programs.html, Version 6; the while-playing states are Version 3's).

The card is the last one on Local device, in its own box (HTML) under the settings cards, and shows only where it works: the server says `supported` (Windows, not run as
administrator) and this device runs the game. Everything it knows comes from /config/free-memory* (free_memory_wiring.py).

A status change never moves the page: rows keep their order until Refresh (or the tab is opened again), the status cell and the footer keep their height, and a
refusal is said in the footer's own line.
"""

HTML = """
  <div id="fmemMount"></div>
"""

CSS = r"""
  /* Free memory while you play (fmem-*): the card shell, table, fold and switch are the shared ones (sk-*, lc-*, st-seg); only what is new is here */
  #fmemCard .fmem-top { display:flex; justify-content:space-between; gap:10px; flex-wrap:wrap; align-items:center }
  #fmemCard .fmem-reopen { display:flex; gap:8px; align-items:center; font-size:0.85rem }
  #fmemCard input[type=checkbox] { width:16px; height:16px; margin:0; accent-color:var(--accent); cursor:pointer; flex:none }
  #fmemCard input[type=checkbox]:disabled { cursor:default }
  #fmemCard table.fmem-cols { table-layout:fixed; width:100%; min-width:58rem }          /* the main list and the folds share these widths, so the figures line up down the card */
  #fmemCard table.fmem-cols th.num, #fmemCard table.fmem-cols td.num { text-align:center }
  #fmemCard table.sk-table td { vertical-align:middle; height:3.3rem; box-sizing:border-box }
  #fmemCard td.fmem-name, #fmemCard td.fmem-stc { white-space:nowrap; overflow:hidden; text-overflow:ellipsis }
  #fmemCard td.fmem-name { font-weight:600 }
  #fmemCard td.fmem-x { text-align:right; white-space:nowrap }
  #fmemCard td.fmem-x button.bm-ref { padding:5px 8px }
  #fmemCard .fmem-st { display:inline-flex; align-items:center; gap:7px }
  #fmemCard td.fmem-stc .mp-wl { display:inline-flex; margin:0; line-height:1.3; vertical-align:middle }
  #fmemCard td.fmem-empty { color:var(--muted) }
  #fmemCard details.fmem-fold { padding:0; border-top:1px solid var(--line) }
  #fmemCard details.fmem-fold > summary { padding-left:16px }
  #fmemCard details.fmem-fold > div > p { margin:0; padding:0 16px 8px }
  #fmemCard table.fmem-hid { width:100% }
  #fmemCard table.fmem-hid td { padding-left:16px; padding-right:16px }
  #fmemCard .fmem-foot { display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap; min-height:3.6rem; box-sizing:border-box }
  #fmemCard .fmem-foot .mp-wl { margin:0 }
  #fmemCard .fmem-btns { display:flex; gap:8px; margin-left:auto }
"""

JS = r"""// ---------------- Free memory while you play ----------------
const FMEM_WORDS = {
  title: 'Free memory while you play', experimental: 'Experimental', switchLabel: 'Close ticked apps when Skyrim starts', on: 'On', off: 'Off',
  refresh: 'Refresh', refreshTip: 'Read numbers again', intro: 'Apps using over 1 GB. Tick to close when Skyrim starts.', reopenBox: 'Open them again when I quit',
  cols: ['Program', 'Graphics memory', 'System memory', 'Status'], thisPage: 'This page', empty: 'Nothing over 1 GB right now.',
  leave: 'Better left running', leaveNote: 'We suggest leaving these open. Tick one if you want it closed.', hidden: 'Hidden by you', showAgain: 'Show again', hide: 'Don’t show this app',
  running: 'Running', notRunning: 'Not running', closing: 'Closing…', closedUntil: 'Closed until you quit', closed: 'Closed', reopening: 'Reopening…',
  stillOpen: 'Still open · stayed in tray or blocked', stillWindows: 'Still open · more than one window',
  nothing: 'Nothing ticked', ticked: 'Ticked', freed: 'Freed', graphics: 'graphics', system: 'system', inUse: 'In use', closeNow: 'Close them now', reopenAll: 'Reopen all'
};
const FMEM_HIDE_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M3 3l18 18"/><path d="M10.6 5.1A10 10 0 0 1 12 5c6 0 10 7 10 7a17 17 0 0 1-3.2 3.9M6.6 6.6A17 17 0 0 0 2 12s4 7 10 7a10 10 0 0 0 4.4-1"/><path d="M9.9 9.9a3 3 0 0 0 4.2 4.2"/></svg>';
const FMEM_REFRESH_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" aria-hidden="true"><path d="M21 12a9 9 0 1 1-2.6-6.4"/><path d="M21 4v5h-5"/></svg>';
let fmemData = null, fmemOrder = [], fmemError = '', fmemTimer = null, fmemReopening = false, fmemAsked = 0, fmemDrawn = '';

async function fmemCall(path, body) {
  const headers = { 'X-MultiProxy-Run': window.MP_RUN_KEY || '' };
  const init = body === undefined ? { headers } : { method: 'POST', headers: Object.assign(headers, { 'Content-Type': 'application/json' }), body: JSON.stringify(body) };
  const r = await fetch('/config/free-memory' + path, init);
  let d = {};
  try { d = await r.json(); } catch (e) {}
  if (r.status === 403 && d.code === 'key') {          // MultiProxy restarted under this open page: its secret is new
    try { window.sessionStorage.setItem(MP_RELOAD_TAB, 'local'); window.sessionStorage.setItem('mpReloadLd', 'run'); } catch (e) {}
    location.reload();
  }
  return { ok: r.ok, data: d };
}
// One request and its answer drawn. A later request's answer is never overwritten by an earlier one that comes back late.
async function fmemDo(path, body) {
  const n = ++fmemAsked;
  clearTimeout(fmemTimer);          // no reading of our own while this one is on its way
  let res;
  try { res = await fmemCall(path, body); } catch (e) { return; }
  if (n !== fmemAsked) return;
  if (res.ok) { fmemData = res.data; fmemError = ''; }
  else fmemError = res.data.detail || '';
  fmemDraw();
  fmemPoll();
}
function fmemOpened() { fmemOrder = []; fmemError = ''; fmemDo(''); }
function fmemRefresh() { fmemOrder = []; fmemError = ''; fmemDo(''); }
function fmemTabOpen() { const p = document.getElementById('paneLocal'); return !!p && p.style.display !== 'none'; }
// Reads again by itself only while something can change on its own: an app closing, or anything ticked or closed (the game starting or ending).
function fmemPoll() {
  clearTimeout(fmemTimer);
  const d = fmemData;
  if (!d || !d.supported) return;
  const busy = d.apps.some(a => a.status === 'closing' || a.status === 'reopening');
  if (!busy && !d.playing && !d.apps.some(a => a.ticked || a.status === 'closed')) return;
  fmemTimer = setTimeout(() => { if (!fmemTabOpen()) return; if (document.hidden) { fmemPoll(); return; } fmemDo(''); }, busy ? 1500 : 8000);
}
function fmemOption(name, value) { const b = {}; b[name] = value; fmemDo('/options', b); }
function fmemTick(id, ticked) { fmemDo('/tick', { id, ticked }); }
function fmemHide(id, hidden) { fmemDo('/hide', { id, hidden }); }
function fmemClose() { fmemDo('/close', {}); }
async function fmemReopen() { fmemReopening = true; fmemDraw(); try { await fmemDo('/reopen', {}); } finally { fmemReopening = false; fmemDraw(); } }

function fmemGb(mb) { return mb == null ? '–' : (mb / 1024).toFixed(1) + ' GB'; }
function fmemInUse(m) {
  const part = (v, word) => v ? '<b>' + (v.usedMb / 1024).toFixed(1) + '</b> of ' + Math.ceil(v.totalMb / 1024 - 0.05) + ' GB ' + word : '';
  const parts = [part(m && m.graphics, FMEM_WORDS.graphics), part(m && m.system, FMEM_WORDS.system)].filter(Boolean);
  return parts.length ? FMEM_WORDS.inUse + ': ' + parts.join(' · ') : '';
}
function fmemStatus(a, d) {
  if (a.status === 'still_open') return mpWarn(a.stillOpenWhy === 'windows' ? FMEM_WORDS.stillWindows : FMEM_WORDS.stillOpen, { tag: 'span' });
  const [dot, word] = a.status === 'running' ? ['ok', FMEM_WORDS.running] : a.status === 'closing' ? ['ok', FMEM_WORDS.closing] : a.status === 'closed' ? ['off', d.reopen ? FMEM_WORDS.closedUntil : FMEM_WORDS.closed]
    : a.status === 'reopening' ? ['off', FMEM_WORDS.reopening] : ['off', FMEM_WORDS.notRunning];
  return '<span class="fmem-st"><span class="dot ' + dot + '"></span>' + word + '</span>';
}
function fmemRow(a, d, leave) {
  const box = a.canTick ? '<input type="checkbox" data-fmem="t' + esc(a.id) + '" aria-label="Close ' + esc(a.name) + '"' + (a.ticked ? ' checked' : '') + (d.playing ? ' disabled' : '') + ' onchange="fmemTick(\'' + esc(a.id) + '\', this.checked)">' : '';
  // Under Better left running the last column says why, until something is happening to the app.
  const why = leave && (!a.canTick || a.status === 'running' || a.status === 'not_running');
  const last = why ? '<td class="fmem-stc soft" title="' + esc(a.whyText) + '">' + esc(a.whyText) + '</td>' : '<td class="fmem-stc">' + fmemStatus(a, d) + '</td>';
  return '<tr><td>' + box + '</td><td class="fmem-name" title="' + esc(a.name) + '">' + esc(a.name) + (a.thisPage ? '<span class="sk-tag">' + FMEM_WORDS.thisPage + '</span>' : '') + '</td>' +
    '<td class="num">' + fmemGb(a.graphicsMb) + '</td><td class="num">' + fmemGb(a.systemMb) + '</td>' + last +
    '<td class="fmem-x"><button type="button" class="ghost bm-ref" data-fmem="h' + esc(a.id) + '" title="' + FMEM_WORDS.hide + '" aria-label="' + FMEM_WORDS.hide + '" onclick="fmemHide(\'' + esc(a.id) + '\', true)">' + FMEM_HIDE_SVG + '</button></td></tr>';
}
function fmemTable(rows, head) {
  return '<div class="sk-scroll"><table class="sk-table fmem-cols"><colgroup><col style="width:52px"><col><col style="width:160px"><col style="width:160px"><col style="width:310px"><col style="width:64px"></colgroup>' +
    (head ? '<tr><th></th><th>' + FMEM_WORDS.cols[0] + '</th><th class="num">' + FMEM_WORDS.cols[1] + '</th><th class="num">' + FMEM_WORDS.cols[2] + '</th><th>' + FMEM_WORDS.cols[3] + '</th><th></th></tr>' : '') + rows + '</table></div>';
}
function fmemFold(key, title, n, body) {
  return '<details class="lc-fold fmem-fold"' + mpFoldAttrs('fmem-' + key) + '><summary>' + title + ' (' + n + ')</summary><div>' + body + '</div></details>';
}
function fmemFoot(d) {
  const all = d.apps, closing = all.some(a => a.status === 'closing'), closed = all.some(a => a.status === 'closed');
  const ticked = all.filter(a => a.ticked);
  const sum = k => ticked.reduce((n, a) => n + (a[k] || 0), 0);
  const figures = (word, g, s) => '<span>' + word + ': <b>' + fmemGb(g) + '</b> ' + FMEM_WORDS.graphics + ' · <b>' + fmemGb(s) + '</b> ' + FMEM_WORDS.system + '</span>';
  let left = fmemError ? mpWarn(fmemError, { tag: 'span' }) : closed ? figures(FMEM_WORDS.freed, d.freed.graphicsMb, d.freed.systemMb)
    : ticked.length ? figures(FMEM_WORDS.ticked, sum('graphicsMb'), sum('systemMb')) : '<span>' + FMEM_WORDS.nothing + '</span>';
  const canClose = ticked.some(a => a.status === 'running' || a.status === 'still_open');
  let buttons = '';
  if (closing) buttons = '<button type="button" class="outline" disabled>' + FMEM_WORDS.closing + '</button>';
  else if (fmemReopening) buttons = '<button type="button" class="outline" disabled>' + FMEM_WORDS.reopening + '</button>';
  else {
    if (d.canReopen && closed) buttons += '<button type="button" class="outline" data-fmem="reopen" onclick="fmemReopen()">' + FMEM_WORDS.reopenAll + '</button>';
    if (!d.playing && (canClose || !closed)) buttons += '<button type="button" class="outline" data-fmem="close"' + (canClose ? '' : ' disabled') + ' onclick="fmemClose()">' + FMEM_WORDS.closeNow + '</button>';
  }
  return '<div class="lc-foot fmem-foot">' + left + '<span class="fmem-btns">' + buttons + '</span></div>';
}
function fmemCardHtml(s) {
  const d = fmemData;
  if (!d || !d.supported || (s && (s.supported === false || s.skipped || s.modelServer || !s.hasGame))) return '';          // Windows only, only on the device that runs the game, and not with "Skip local installation"
  // Rows stay where they are while their numbers and states change; new ones go to the end.
  for (const a of d.apps) if (!fmemOrder.includes(a.id)) fmemOrder.push(a.id);
  const rows = d.apps.slice().sort((a, b) => fmemOrder.indexOf(a.id) - fmemOrder.indexOf(b.id));
  const main = rows.filter(a => a.group === 'apps'), leave = rows.filter(a => a.group !== 'apps'), hidden = d.hidden || [];
  const seg = '<div class="st-seg" role="radiogroup" aria-label="' + FMEM_WORDS.switchLabel + '">' + [[true, FMEM_WORDS.on], [false, FMEM_WORDS.off]].map(([v, w]) =>
    '<button type="button" role="radio" data-fmem="on' + v + '" aria-checked="' + (d.on === v) + '" class="' + (d.on === v ? 'on' : '') + '" onclick="fmemOption(\'on\', ' + v + ')">' + w + '</button>').join('') + '</div>';
  let h = '<div class="sk-card" id="fmemCard"><div class="sk-ch"><h3 class="sk-ct">' + FMEM_WORDS.title + '</h3><span class="ls-st" title="' + FMEM_WORDS.experimental + '"><span class="ls-dot warn"></span>' + FMEM_WORDS.experimental + '</span>' + seg +
    '<span class="lc-grow"></span><span class="lc-meta">' + fmemInUse(d.memory) + '</span><button type="button" class="ghost bm-ref" data-fmem="refresh" title="' + FMEM_WORDS.refreshTip + '" onclick="fmemRefresh()">' + FMEM_REFRESH_SVG + FMEM_WORDS.refresh + '</button></div>' +
    '<div class="lc-body fmem-top"><span class="lc-sm">' + FMEM_WORDS.intro + '</span><label class="fmem-reopen"><input type="checkbox" data-fmem="reopenbox"' + (d.reopen ? ' checked' : '') + ' onchange="fmemOption(\'reopen\', this.checked)"> ' + FMEM_WORDS.reopenBox + '</label></div>' +
    fmemTable(main.length ? main.map(a => fmemRow(a, d, false)).join('') : '<tr><td></td><td class="fmem-empty" colspan="5">' + FMEM_WORDS.empty + '</td></tr>', true);
  if (leave.length) h += fmemFold('leave', FMEM_WORDS.leave, leave.length, '<p class="lc-sm">' + FMEM_WORDS.leaveNote + '</p>' + fmemTable(leave.map(a => fmemRow(a, d, true)).join(''), false));
  if (hidden.length) h += fmemFold('hidden', FMEM_WORDS.hidden, hidden.length, '<table class="sk-table fmem-hid">' + hidden.map(a =>
    '<tr><td class="fmem-name" title="' + esc(a.name) + '">' + esc(a.name) + '</td><td class="fmem-x"><button type="button" class="outline" data-fmem="s' + esc(a.id) + '" onclick="fmemHide(\'' + esc(a.id) + '\', false)">' + FMEM_WORDS.showAgain + '</button></td></tr>').join('') + '</table>');
  return h + fmemFoot(d) + '</div>';
}
// Only the card's own box is redrawn, and only when it would look different; the keyboard stays on the control it was on.
function fmemDraw() {
  const box = document.getElementById('fmemMount');
  const s = typeof lmState !== 'undefined' ? lmState : null;
  if (!box || !s) return;
  const html = fmemCardHtml(s);
  if (html === fmemDrawn) return;
  fmemDrawn = html;
  const at = document.activeElement && box.contains(document.activeElement) ? document.activeElement.getAttribute('data-fmem') : null;
  box.innerHTML = html;
  if (at) { const el = box.querySelector('[data-fmem="' + at + '"]'); if (el) el.focus(); }
}
"""
