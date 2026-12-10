"""The Speeds tab's Failures view (2026-11-22): the Overview's "Failed for good" and "Saved by backup" tiles open it.

It is one more switch beside By model, By task and Tokens, and one table, filtered to the requests no backup rescued (or, with the toggle, the requests a backup saved), in the window
the Overview was showing (the shared window switch and the Where filter work as on the other views). The data is `GET /stats/failures-all` (speed_record.requests_failures_page): it counts
the way the Overview's tiles count, so a tile and this page agree. The table is the one the failing service's card uses (provider_failures_ui.py: `pv-*` styles, the plain reasons from
failure_reasons.py, the service's own cleaned words behind **Details**, identical failures as one row with a count pill). A row's service name opens that service's card on the Providers tab
(the same place See requests goes), where its model can be changed. Nothing here writes anything.
"""

FAILURES_HTML = """
      <div id="speedsFailuresView" style="display:none">
        <div id="flBody"></div>
      </div>
"""

FAILURES_CSS = r"""
  /* Speeds: the Failures view (fl-* classes; the table is the failing service card's own) */
  .fl-head { display:flex; align-items:center; justify-content:space-between; gap:10px; flex-wrap:wrap; margin:0 0 6px }
  .fl-toggle { font-size:0.82rem; color:var(--muted) }
  .fl-svc { font-weight:600 } .fl-model { color:var(--muted); font-size:0.82rem; overflow-wrap:anywhere }
"""

FAILURES_JS = r"""
// ---------------- Speeds: the Failures view (2026-11-22) ----------------
const FL_WORDS = {
  back: 'Back', failed: 'Failed for good', saved: 'Saved by backup', showSaved: 'Show saved by backup', showFailed: 'Show failed for good',
  cols: ['When', 'Task', 'Service and model', 'What happened', 'What stepped in'], none: 'No failed requests in this time.', loading: 'Reading the failures...', loadFail: "Couldn't load failures · MultiProxy couldn't read the failures.",
  details: 'Details', times: n => n + ' times',
  windowIn: { hour: 'in the last hour', today: 'today', '7d': 'in the last 7 days', '30d': 'in the last 30 days', all: 'in all time' },
  summary: (kind, n, parts, win) => n + (kind === 'saved' ? (n === 1 ? ' request was saved by a backup ' : ' requests were saved by a backup ')
    : parts.length && parts.every(p => p.left) ? (n === 1 ? ' request got no reply ' : ' requests got no reply ') : (n === 1 ? ' request failed for good ' : ' requests failed for good ')) + win +
    (parts.length === 1 ? ': <b>' + esc(flShort(parts[0].reason)) + '</b>' : parts.length ? ': ' + parts.map(p => p.n + ' \u00d7 <b>' + esc(flShort(p.reason)) + '</b>').join('; ') : ''),
  toTile: { failed: 'Failed for good', saved: 'Saved by backup' }, failedLead: 'Requests failed for good · '
};
let flOn = false, flKind = 'failed', flData = null, flErr = false, flSeq = 0;
let flRange = (function () { try { const w = localStorage.getItem('speeds.failuresWindow'); return ['hour', 'today', '7d', '30d', 'all'].indexOf(w) >= 0 ? w : 'today'; } catch (e) { return 'today'; } })();
// A reason's lead-in alone (the summary line names reasons, the table under it has the details); "What stepped in" with a lead-in is drawn like a reason.
function flShort(r) { const p = mpWarnParts(r); return mpWarnPlain(p.lead || r); }
function flStep(s) { s = s || ''; return s.indexOf(' · ') > 0 ? mpWarnText(s, true) : esc(s); }
function flOpen() { flOn = true; flLoad(); }                      // the Failures view was chosen
function flClose() { flOn = false; }
function flSetRange(r) { flRange = r; try { localStorage.setItem('speeds.failuresWindow', r); } catch (e) {} flLoad(); }
function flKindSet(k) { flKind = k === 'saved' ? 'saved' : 'failed'; flLoad(); }
function skOpenFailures(kind, win) {                              // from the Overview's tiles: that kind, in the window the Overview shows
  flKind = kind === 'saved' ? 'saved' : 'failed';
  if (win) flRange = win === 'today' ? 'today' : 'hour';
  if (typeof showSpeedsView === 'function') showSpeedsView('failures');
}
async function flLoad() {
  const seq = ++flSeq;
  flData = null; flErr = false;
  flDraw();
  try {
    const r = await fetch('/stats/failures-all?kind=' + encodeURIComponent(flKind) + '&window=' + encodeURIComponent(flRange) + (typeof pcParam === 'function' ? pcParam() : ''));
    if (!r.ok) throw new Error('failures');
    const d = await r.json();
    if (seq !== flSeq) return;
    flData = d;
  } catch (e) { if (seq !== flSeq) return; flErr = true; }
  flDraw();
}
function flTimeText(ts) { return typeof pvTimeText === 'function' ? pvTimeText(ts) : new Date(ts * 1000).toLocaleString(); }
function flProvider(name) {          // the Providers tab's own entry for a service named in the history (its name, short name or pill), or null
  const want = String(name || '').toLowerCase();
  if (!want || typeof PROVIDERS === 'undefined') return null;
  return PROVIDERS.find(p => [p.name, p.short, p.pill].filter(Boolean).some(x => String(x).toLowerCase() === want)) || null;
}
function flService(name) {          // the service's own card on the Providers tab, with its failures, as See requests does
  const p = flProvider(name);
  if (!p || !flData) return;
  const ids = [...new Set(flData.groups.filter(g => g.service === name && g.entry).map(g => g.entry))];
  const win = ['hour', 'today', '7d'].indexOf(flRange) >= 0 ? flRange : '7d';
  if (typeof pvFailSet === 'function') pvFailSet({ ids: ids, window: win, name: name }, { provider: p.id });
  showMainTab('setup');
  if (typeof selectProvider === 'function') selectProvider(p.id, { from: 'speeds' });
}
function flBack() { showMainTab('overview'); }
function flDraw() {
  const box = document.getElementById('flBody');
  if (!box) return;
  const W = FL_WORDS, win = W.windowIn[flRange] || W.windowIn.today;
  let h = '<div class="pv-back"><a class="lm-link" role="button" tabindex="0" onclick="flBack()" onkeydown="if(event.key===\'Enter\'||event.key===\' \'){event.preventDefault();flBack();}">← ' + esc(W.back) + '</a></div>';
  let body;
  if (flErr) body = mpWarn(W.loadFail, { err: true, cls: 'pv-none' });
  else if (!flData) body = '<div class="pv-none">' + esc(W.loading) + '</div>';
  else if (!flData.groups.length) body = '<div class="pv-none">' + esc(W.none) + '</div>';
  else {
    const rows = flData.groups.map(g => {
      const what = mpWarnText(g.what || g.reason, true) + (g.details ? '<details class="pv-det"><summary>' + esc(W.details) + '</summary><div>' + esc(g.details) + '</div></details>' : '');
      const when = g.n > 1 ? '<details class="pv-times"><summary>' + esc(flTimeText(g.ts)) + ' <span class="wc-pill">' + esc(W.times(g.n)) + '</span></summary><div>' + g.times.map(x => esc(flTimeText(x))).join('<br>') + '</div></details>' : esc(flTimeText(g.ts));
      const svcName = g.service || '-';
      const svc = flProvider(g.service) ? '<a class="lm-link fl-svc" role="button" tabindex="0" onclick="flService(this.dataset.s)" data-s="' + esc(g.service) + '" onkeydown="if(event.key===\'Enter\'||event.key===\' \'){event.preventDefault();flService(this.dataset.s);}">' + esc(svcName) + '</a>' : '<span class="fl-svc">' + esc(svcName) + '</span>';
      return '<tr><td class="wc-nw">' + when + '</td><td>' + esc(g.task) + '</td><td>' + svc + '<div class="fl-model">' + esc(g.model || '') + '</div></td><td>' + what + '</td><td class="wc-soft">' + flStep(g.stepped) + '</td></tr>';
    }).join('');
    body = '<table class="wc-table pv-fixed"><colgroup><col style="width:17%"><col style="width:14%"><col style="width:24%"><col style="width:25%"><col style="width:20%"></colgroup><tr>' + W.cols.map(c => '<th>' + esc(c) + '</th>').join('') + '</tr>' + rows + '</table>';
  }
  const summary = flData && flData.groups.length ? (flKind === 'saved' ? '<div class="wc-sub">' + W.summary(flKind, flData.total, flData.reasons, win) + '</div>'
    : mpWarn(W.failedLead + W.summary(flKind, flData.total, flData.reasons, win) + '.', { err: true, html: true, cls: 'wc-sub' })) : '';
  const other = flKind === 'saved' ? 'failed' : 'saved';
  h += '<div class="wc-sec pv-sec"><div class="fl-head"><h3 class="wc-sh">' + esc(W[flKind]) + (flData && flData.total ? ' <span class="wc-pill">' + flData.total + '</span>' : '') + '</h3>' +
    '<button type="button" class="ghost fl-toggle" aria-pressed="' + (flKind === 'saved') + '" onclick="flKindSet(\'' + other + '\')">' + esc(flKind === 'saved' ? W.showFailed : W.showSaved) + '</button></div>' + summary + body + '</div>';
  box.innerHTML = h;
}
"""
