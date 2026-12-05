"""The Settings page's "Stored history" section (2026-11-21): what is stored and how big, how long to keep it (forever by default, or a number of days, weeks, months or years), and a
button that deletes what is older, behind a confirm. Plain strings in their own file, spliced into the page; settings_ui.py draws `hpHtml()` before About and calls `hpLoad()` when
the page loads. The data is `GET /config/history` (history_purge.py). Everything from the server goes through esc().
"""

CSS = r"""
  /* Stored history (Settings) -- hp-* classes */
  .hp-line { font-size:0.88rem; margin:4px 0 }
  .hp-line .soft { color:var(--muted) }
  .st-row input.hp-num { flex:0 0 5rem; min-width:0; width:5rem }
  .hp-rows { margin:8px 0 0 }
  .hp-rows summary { cursor:pointer; color:var(--muted); font-size:0.82rem }
"""

JS = r"""// ---------------- Settings: stored history ----------------
const HP_WORDS = {
  title: 'Stored history', replies: 'Replies and other history', runs: 'Benchmark runs', nothing: 'Nothing stored yet.', keepFor: 'Keep history for', forever: 'Keep history forever',
  save: 'Save', saved: 'Saved.', delOlder: 'Delete older now', delete: 'Delete', cancel: 'Cancel', copy: 'Save a copy first', units: [['days', 'days'], ['weeks', 'weeks'], ['months', 'months'], ['years', 'years']],
  nothingOlder: p => 'There is nothing older than ' + p + '.',
  confirmTitle: 'Delete older history?',
  confirm: (n, k, p, size) => 'Permanently deletes ' + n.toLocaleString() + ' ' + (n === 1 ? 'reply' : 'replies') + ' and ' + k + ' benchmark ' + (k === 1 ? 'run' : 'runs') + ' older than ' + p + ' (about ' + size + '). Can\'t be undone; settings and models stay.',
  copied: n => n ? 'Saved ' + n + ' file' + (n === 1 ? '' : 's') + '.' : 'Nothing older to save.',
};
let hp = { data: null, n: null, unit: null, msg: null, dlg: null };
function hpSize(b) {
  if (b == null) return '-';
  if (b < 1024) return b + ' B';
  const u = ['KB', 'MB', 'GB', 'TB'];
  let v = b / 1024, i = 0;
  while (v >= 1024 && i < u.length - 1) { v /= 1024; i++; }
  return (v < 10 ? v.toFixed(1) : Math.round(v)) + ' ' + u[i];
}
function hpDate(ts) { return ts == null ? '' : new Date(ts * 1000).toLocaleDateString([], { year: 'numeric', month: 'short', day: 'numeric' }); }
async function hpLoad() {
  try { hp.data = await stFetch('/config/history'); } catch (e) { return; }
  if (hp.n === null) { hp.n = String(hp.data.keep.n); hp.unit = hp.data.keep.unit; }
  if (typeof stRender === 'function') stRender();
}
function hpHtml() {
  const d = hp.data;
  if (!d) return '';
  const rows = (d.tables || []).reduce((a, t) => a + t.rows, 0), bytes = (d.tables || []).reduce((a, t) => a + (t.bytes || 0), 0);
  const oldest = (d.tables || []).map(t => t.oldest).filter(x => x != null).sort((a, b) => a - b)[0];
  let h = '<h3 class="st-sec" id="st-history">' + esc(HP_WORDS.title) + '</h3>';
  if (rows) h += '<div class="hp-line"><b>' + esc(HP_WORDS.replies) + '</b> <span class="soft">' + rows.toLocaleString() + ' entries, ' + esc(hpSize(bytes)) + (oldest ? ', going back to ' + esc(hpDate(oldest)) : '') + '</span></div>';
  if (d.benchmarks && d.benchmarks.runs) h += '<div class="hp-line"><b>' + esc(HP_WORDS.runs) + '</b> <span class="soft">' + d.benchmarks.runs + ', ' + esc(hpSize(d.benchmarks.bytes)) + (d.benchmarks.oldest ? ', going back to ' + esc(hpDate(d.benchmarks.oldest)) : '') + '</span></div>';
  if (!rows && !(d.benchmarks && d.benchmarks.runs)) h += '<div class="hp-line soft">' + esc(HP_WORDS.nothing) + '</div>';
  if (rows) h += '<details class="hp-rows"><summary>' + (d.tables || []).length + ' kinds of history</summary>' + d.tables.map(t => '<div class="hp-line"><span class="soft">' + esc(t.table) + '</span> ' + t.rows.toLocaleString() + ', ' + esc(hpSize(t.bytes)) + (t.estimated ? ' (about)' : '') + '</div>').join('') + '</details>';
  const forever = d.keep.forever;
  h += '<div class="st-field"><label>' + esc(HP_WORDS.keepFor) + '</label>' +
    '<div class="st-toggle"><button class="op-sw' + (forever ? ' on' : '') + '" aria-label="' + esc(HP_WORDS.forever) + '" onclick="hpForever(' + (!forever) + ')"></button><div><b>' + esc(HP_WORDS.forever) + '</b></div></div>' +
    '<div class="st-row"><input type="text" inputmode="numeric" id="hpN" class="hp-num" value="' + esc(hp.n) + '" oninput="hp.n = this.value; hp.msg = null"' + (forever ? ' disabled' : '') + '> ' +
    '<select id="hpUnit" onchange="hp.unit = this.value"' + (forever ? ' disabled' : '') + '>' + HP_WORDS.units.map(u => '<option value="' + u[0] + '"' + (u[0] === hp.unit ? ' selected' : '') + '>' + esc(u[1]) + '</option>').join('') + '</select> ' +
    (forever ? '' : '<button onclick="hpSaveKeep()">' + esc(HP_WORDS.save) + '</button> ') +
    '<button class="danger-subtle" onclick="hpAskDelete()">' + esc(HP_WORDS.delOlder) + '</button></div>' +
    (hp.msg ? (hp.msg.ok ? '<div class="st-ok">' + esc(hp.msg.text) + '</div>' : mpWarn(hp.msg.text, { err: true, cls: 'st-err' })) : '') + '</div>';
  return h;
}
async function hpForever(on) {
  hp.msg = null;
  try {
    const r = await stPost('/config/history/keep', on ? { forever: true, n: hp.n, unit: hp.unit } : { forever: false, n: hp.n, unit: hp.unit });
    hp.data.keep = r.keep;
  } catch (e) { hp.msg = { text: e.message, ok: false }; }
  stRender();
}
async function hpSaveKeep() {
  hp.msg = null;
  try { const r = await stPost('/config/history/keep', { forever: false, n: hp.n, unit: hp.unit }); hp.data.keep = r.keep; hp.msg = { text: HP_WORDS.saved, ok: true }; }
  catch (e) { hp.msg = { text: e.message, ok: false }; }
  stRender();
}
async function hpAskDelete() {
  hp.msg = null;
  let p;
  try { p = await stPost('/config/history/preview', { n: hp.n, unit: hp.unit }); }
  catch (e) { hp.msg = { text: e.message, ok: false }; stRender(); return; }
  if (!p.rows && !p.runs) { hp.msg = { text: HP_WORDS.nothingOlder(p.period), ok: true }; stRender(); return; }
  hp.dlg = { p, busy: false, note: '' };
  hpDraw();
}
function hpClose() { hp.dlg = null; hpDraw(); }
function hpDraw() {
  const box = $('stModalBox');
  if (!box) return;
  const m = hp.dlg;
  if (!m) { box.style.display = 'none'; box.innerHTML = ''; return; }
  box.innerHTML = '<div class="vc-dialog" role="dialog" aria-modal="true" tabindex="-1" id="hpDialog"><h3>' + esc(HP_WORDS.confirmTitle) + '</h3>' +
    '<div>' + esc(HP_WORDS.confirm(m.p.rows, m.p.runs, m.p.period, hpSize(m.p.bytes))) + '</div>' + (m.note ? (m.noteErr ? mpWarn(m.note, { err: true }) : '<div class="lm-muted">' + esc(m.note) + '</div>') : '') +
    '<div class="vc-ft"><button class="ghost" onclick="hpClose()">' + esc(HP_WORDS.cancel) + '</button><button class="ghost"' + (m.busy ? ' disabled' : '') + ' onclick="hpCopy()">' + esc(HP_WORDS.copy) + '</button>' +
    '<button class="primary"' + (m.busy ? ' disabled' : '') + ' onclick="hpDelete()">' + esc(HP_WORDS.delete) + '</button></div></div>';
  box.style.display = 'flex';
  const d = $('hpDialog'); if (d && d.focus) d.focus();
}
async function hpCopy() {
  try { const r = await stPost('/config/history/export', { n: hp.n, unit: hp.unit }); if (hp.dlg && r.saved) { hp.dlg.note = HP_WORDS.copied(r.files); hp.dlg.noteErr = false; } } catch (e) { if (hp.dlg) { hp.dlg.note = e.message; hp.dlg.noteErr = true; } }
  hpDraw();
}
async function hpDelete() {
  if (!hp.dlg) return;
  hp.dlg.busy = true; hpDraw();
  try { await stPost('/config/history/delete', { n: hp.n, unit: hp.unit }); } catch (e) { hp.msg = { text: e.message, ok: false }; }
  hp.dlg = null; hpDraw();
  await hpLoad();
}
window.addEventListener('keydown', e => { if (e.key === 'Escape' && hp.dlg) hpClose(); });
"""
