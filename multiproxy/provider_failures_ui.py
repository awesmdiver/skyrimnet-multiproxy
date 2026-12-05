"""The failing service's own card (2026-11-22): "See requests" opens the Providers tab on that service, with its recent failures and a way to change the model.

`ovGo` (overview_ui.py) hands a link's `failures` (the service's entry ids and the time window) to `pvFailSet`, then opens the Providers tab on that service; `renderPanel`
(multiproxy.py) leaves an empty `#pvFail` at the top of the card and calls `pvFailDraw(p)`. The failures come from `/stats/failures` (speed_record.failures_page): the plain reason
(failure_reasons.py), the service's own cleaned words behind a **Details** link, and who answered instead. "Tasks using this service" comes from Quick Switch's own answer (`qs.d`):
**Change** opens Quick Switch on that task with its Service list open, **Change all of them...** opens "Set several at once" with those tasks ticked; Quick Switch then shows a Back link
to this card. Nothing here writes anything.
"""

CSS = r"""
  #pvFail { margin:0 0 14px }
  #pvFail:empty { display:none }
  .pv-back { margin:0 0 10px; font-size:0.88rem }
  .pv-sec .wc-sh { display:flex; align-items:center; gap:8px; margin:0 0 4px; font-size:0.95rem; font-weight:600; color:var(--text) }
  .pv-sec .wc-sub { margin:0 0 10px }
  .pv-sec + .pv-sec { margin-top:12px }
  .pv-head { display:flex; align-items:center; justify-content:space-between; gap:10px; flex-wrap:wrap; margin:0 0 6px }
  .pv-head .ov-switch { margin:0 }
  /* the failures table keeps its columns where they are: opening Details or the times never moves anything */
  .pv-fixed { table-layout:fixed; width:100% } .pv-fixed td, .pv-fixed th { overflow-wrap:anywhere; vertical-align:top }
  .pv-det > summary { cursor:pointer; color:var(--accent-text); font-size:0.82rem; margin-top:2px } .pv-det > div { color:var(--muted); font-size:0.82rem; margin-top:4px; overflow-wrap:anywhere }
  .pv-times > summary { cursor:pointer; list-style:none; display:inline-block } .pv-times > summary::-webkit-details-marker { display:none }
  .pv-times > div { color:var(--muted); font-size:0.8rem; margin-top:4px }
  .pv-none { color:var(--muted); font-size:0.88rem }
  .pv-task { display:flex; align-items:center; justify-content:space-between; gap:10px }
"""

JS = r"""// ---------------- the failing service's card ----------------
const PV_WORDS = {
  back: 'Back', recent: 'Recent failures', cols: ['When', 'Task', 'What happened', 'What stepped in'], none: 'No failed requests in this time.', loading: 'Reading the failures...',
  windows: [['hour', 'Last hour'], ['today', 'Today'], ['7d', '7 days']], windowIn: { hour: 'in the last hour', today: 'today', '7d': 'in the last 7 days' },
  details: 'Details', times: n => n + ' times',
  summary: (n, parts, win) => 'Recent failures · ' + n + ' ' + win + ': ' + (parts.length === 1 ? pvShort(parts[0].reason) : parts.map(p => p.n + ' \u00d7 ' + pvShort(p.reason)).join('; ')),
  using: 'Tasks using this service', usingNote: 'These tasks use it as their first choice.', change: 'Change', changeAll: 'Change all of them...', noTasks: 'No task uses it as a first choice right now.',
  loadFail: 'Couldn\'t load failures · MultiProxy couldn\'t read the recent failures.',
};
var pvFail = null;          // { ids, window, name, provider, data, err } for the one failing service that was opened from a link
function pvShort(r) { const p = mpWarnParts(r); return mpWarnPlain(p.lead || r); }          // a reason's lead-in alone, for the summary line (the table has the details)
function pvFailSet(f, t) { pvFail = { ids: f.ids || [], window: f.window || 'hour', name: f.name || '', provider: (t && t.provider) || null, data: null, err: false, seq: 0 }; }
function pvFailClear() { pvFail = null; const b = document.getElementById('pvFail'); if (b) b.innerHTML = ''; }
function pvTimeText(ts) {
  const d = new Date(ts * 1000), now = new Date();
  const hm = d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
  return d.toDateString() === now.toDateString() ? hm : d.toLocaleDateString([], { month: 'short', day: 'numeric' }) + ' ' + hm;
}
function pvFailWindow(w) { if (pvFail) { pvFail.window = w; pvFail.data = null; pvFailLoad(); } }
async function pvFailLoad() {
  const f = pvFail;
  if (!f) return;
  const seq = ++f.seq;
  pvFailPaint();
  try {
    const r = await fetch('/stats/failures?ids=' + encodeURIComponent(f.ids.join(',')) + '&window=' + encodeURIComponent(f.window));
    if (!r.ok) throw new Error('failures');
    const d = await r.json();
    if (pvFail !== f || seq !== f.seq) return;
    f.data = d; f.err = false;
  } catch (e) { if (pvFail !== f || seq !== f.seq) return; f.err = true; }
  pvFailPaint();
}
function pvTasksUsing(p) {
  const names = [p.name, p.short, p.pill].filter(Boolean).map(x => String(x).toLowerCase());
  const tasks = (typeof qs !== 'undefined' && qs.d && qs.d.tasks) || [];
  return tasks.filter(t => t.card !== 'skyrimnet' && t.first && t.first.service && names.indexOf(String(t.first.service).toLowerCase()) >= 0);
}
function pvFailHtml(p) {
  const f = pvFail;
  let h = '<div class="pv-back"><a class="lm-link" role="button" tabindex="0" onclick="pvFailBack()" onkeydown="if(event.key===\'Enter\'||event.key===\' \'){event.preventDefault();pvFailBack();}">← ' + esc(PV_WORDS.back) + '</a></div>';
  const win = PV_WORDS.windowIn[f.window] || PV_WORDS.windowIn.hour;
  let body;
  if (f.err) body = mpWarn(PV_WORDS.loadFail, { err: true, cls: 'pv-none' });
  else if (!f.data) body = '<div class="pv-none">' + esc(PV_WORDS.loading) + '</div>';
  else if (!f.data.groups.length) body = '<div class="pv-none">' + esc(PV_WORDS.none) + '</div>';
  else {
    const rows = f.data.groups.map(g => {
      const what = mpWarnText(g.what || g.reason, true) + (g.details ? '<details class="pv-det"><summary>' + esc(PV_WORDS.details) + '</summary><div>' + esc(g.details) + '</div></details>' : '');
      const when = g.n > 1 ? '<details class="pv-times"><summary>' + esc(pvTimeText(g.ts)) + ' <span class="wc-pill">' + esc(PV_WORDS.times(g.n)) + '</span></summary><div>' + g.times.map(x => esc(pvTimeText(x))).join('<br>') + '</div></details>' : esc(pvTimeText(g.ts));
      return '<tr><td class="wc-nw">' + when + '</td><td>' + esc(g.task) + '</td><td>' + what + '</td><td class="wc-soft">' + (String(g.stepped || '').indexOf(' · ') > 0 ? mpWarnText(g.stepped, true) : esc(g.stepped || '')) + '</td></tr>';
    }).join('');
    body = mpWarn(PV_WORDS.summary(f.data.total, f.data.reasons, win), { err: true, cls: 'wc-sub' }) + '<table class="wc-table pv-fixed"><colgroup><col style="width:20%"><col style="width:16%"><col style="width:40%"><col style="width:24%"></colgroup><tr>' + PV_WORDS.cols.map(c => '<th>' + esc(c) + '</th>').join('') + '</tr>' + rows + '</table>';
  }
  h += '<div class="wc-sec pv-sec"><div class="pv-head"><h3 class="wc-sh">' + esc(PV_WORDS.recent) + (f.data && f.data.total ? ' <span class="wc-pill">' + f.data.total + '</span>' : '') + '</h3><div class="ov-switch">' +
    PV_WORDS.windows.map(w => '<button class="ghost' + (f.window === w[0] ? ' ov-on' : '') + '" aria-pressed="' + (f.window === w[0]) + '" onclick="pvFailWindow(\'' + w[0] + '\')">' + esc(w[1]) + '</button>').join('') + '</div></div>' + body + '</div>';
  const tasks = pvTasksUsing(p);
  h += '<div class="wc-sec pv-sec"><h3 class="wc-sh">' + esc(PV_WORDS.using) + ' <span class="wc-pill">' + tasks.length + '</span></h3>';
  if (!tasks.length) h += '<div class="pv-none">' + esc(PV_WORDS.noTasks) + '</div>';
  else {
    h += '<div class="wc-sub">' + esc(PV_WORDS.usingNote) + '</div><table class="wc-table">' + tasks.map(t => '<tr><td class="wc-nw">' + esc(t.label) + '</td><td class="wc-soft">' + esc(t.first.model || t.first.ai) +
      '</td><td class="wc-r"><button class="ghost" onclick="pvChangeTask(\'' + mpJsq(t.key) + '\')">' + esc(PV_WORDS.change) + '</button></td></tr>').join('') + '</table>';
    if (tasks.length > 1) h += '<div style="margin-top:10px"><button class="ghost" onclick="pvChangeAll()">' + esc(PV_WORDS.changeAll) + '</button></div>';
  }
  return h + '</div>';
}
function pvFailPaint() {
  const box = document.getElementById('pvFail');
  const p = typeof byId === 'function' && pvFail ? byId(pvFail.provider) : null;
  if (!box) return;
  if (!pvFail || !p || (typeof selectedProvider !== 'undefined' && selectedProvider !== pvFail.provider)) { box.innerHTML = ''; return; }
  box.innerHTML = pvFailHtml(p);
}
// called by renderPanel after it draws the card
function pvFailDraw(p) {
  const box = document.getElementById('pvFail');
  if (!box) return;
  if (!pvFail || pvFail.provider !== p.id) { box.innerHTML = ''; return; }
  if (typeof qs !== 'undefined' && !qs.d && typeof qsLoad === 'function') qsLoad().then(pvFailPaint);
  if (pvFail.data) pvFailPaint(); else pvFailLoad();
  if (box.scrollIntoView) box.scrollIntoView({ block: 'start' });
}
function pvFailBack() {
  const f = pvFail;
  pvFailClear();
  showMainTab('overview');
}
// ---- fix it from here: Quick Switch opens on the task, with a Back link to this card ----
function pvBackToCard() { const f = pvFail; showMainTab('setup'); if (f && typeof selectProvider === 'function') selectProvider(f.provider); }
async function pvChangeTask(key) {
  const from = pvFail ? { provider: pvFail.provider, name: pvFail.name } : null;
  showMainTab('qswitch');
  if (typeof qsOpenTask === 'function') await qsOpenTask(key, from);
}
async function pvChangeAll() {
  const p = pvFail && typeof byId === 'function' ? byId(pvFail.provider) : null;
  const keys = p ? pvTasksUsing(p).map(t => t.key) : [];
  const from = pvFail ? { provider: pvFail.provider, name: pvFail.name } : null;
  showMainTab('qswitch');
  if (typeof qsOpenSeveral === 'function') await qsOpenSeveral(keys, from);
}
"""
