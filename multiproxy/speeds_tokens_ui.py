"""The Speeds tab's Tokens view (2026-11-21): where your tokens go, by task and by service (design/mockup-tokens-by-task.html; data: speed_tokens.py, GET /stats/tokens).

The page script (multiproxy.py) provides `$`, `_escapeHtml`, `lmPost`, `currentSpeedRange` and `selectSpeedRange`. This view has its OWN window (7 days unless the person picked another, remembered
in the browser), shown in the same window switch as the other views. A figure a service did not report is a dash with a hover, never zero. No advice text: Help explains how to read it.
"""

TOKENS_HTML = """
      <div id="speedsTokensView" style="display:none">
        <div class="sk-filters">
          <input type="search" id="tkQ" placeholder="Search..." oninput="tkQSet(this.value)">
          <label class="ov-fl">Show <select id="tkShow" onchange="tkShowSet(this.value)"><option value="task">By task</option><option value="service">By service</option></select></label>
          <label class="ov-fl">Rank by <select id="tkRank" onchange="tkRankSet(this.value)"><option value="tokens">Tokens</option><option value="requests">Requests</option></select></label>
          <label class="ov-fl">Paid by <select id="tkPaid" onchange="tkPaidSet(this.value)"><option value="all">All</option><option value="pay">Pay per token</option><option value="subscription">Subscription</option><option value="free">Free (your PC)</option></select></label>
        </div>
        <div id="tkBody"></div>
      </div>
"""

TOKENS_CSS = r"""
  /* Speeds: the Tokens view (tk-* classes; the table itself is the Speeds .sk-table) */
  .tk-bar { display:flex; height:14px; min-width:12rem; border-radius:4px; overflow:hidden; background:color-mix(in srgb, var(--text) 8%, var(--panel)) }
  .tk-bar i { display:block; height:100% }
  .tk-in { background:color-mix(in srgb, var(--text) 55%, var(--bg)) } .tk-out { background:var(--accent) }
  .tk-legend { display:flex; flex-wrap:wrap; gap:4px 22px; margin:2px 2px 8px; font-size:0.82rem; color:var(--muted) }
  .tk-cover { margin:10px 2px 0; font-size:0.88rem }
  .tk-foot { display:flex; flex-wrap:wrap; align-items:center; gap:8px 16px; margin-top:8px }
"""

TOKENS_JS = r"""
// ---------------- Speeds: the Tokens view (2026-11-21) ----------------
const TK_WORDS = {
  tokens: 'Tokens', total: 'Total', inn: 'In', out: 'Out', requests: 'Requests', per: 'Per request', handled: 'Handled by', paid: 'Paid by', task: 'Task', service: 'Service', share: 'Share', cost: 'Reported cost',
  several: 'Several', earlier: 'Earlier history', byTask: 'By task', byService: 'By service', export: 'Export', none: 'Nothing here yet',
  inTip: 'In: what SkyrimNet sent', outTip: 'Out: what came back', notReported: 'Not reported by the service', noCounts: 'This service does not report token counts.', rank: 'Rank by',
  split: (p, r, w) => 'Prompt ' + p + ', cached read ' + r + ', cached write ' + w,
  paidName: { pay: 'Pay per token', subscription: 'Subscription', free: 'Free (your PC)', unknown: 'Not known', several: 'Several' },
  cover: (a, b, c) => 'Tokens were reported for ' + a + '% of requests in this window (input for ' + b + '%, output for ' + c + '%); the rest are not in these totals.'
};
const TK_WINDOWS = ['hour', 'today', '7d', '30d', 'all'];
let tkRank = (function () { try { return localStorage.getItem('speeds.tokensRank') === 'requests' ? 'requests' : 'tokens'; } catch (e) { return 'tokens'; } })();
let tkOn = false, tkData = null, tkBusy = false, tkQ = '', tkPaid = 'all', tkLoaded = false;
let tkRange = (function () { try { const w = localStorage.getItem('speeds.tokensWindow'); return TK_WINDOWS.indexOf(w) >= 0 ? w : '7d'; } catch (e) { return '7d'; } })();
let tkShow = (function () { try { return localStorage.getItem('speeds.tokensShow') === 'service' ? 'service' : 'task'; } catch (e) { return 'task'; } })();
let tkSort = { task: { col: tkRank === 'requests' ? 'requests' : 'total', dir: -1 }, service: { col: tkRank === 'requests' ? 'requests' : 'total', dir: -1 } };
function tkCompact(n) {
  if (n == null) return null;
  if (n >= 1e6) return (n / 1e6).toFixed(1) + 'M';
  if (n >= 1e5) return (n / 1e6).toFixed(2) + 'M';
  if (n >= 1e3) return (n / 1e3).toFixed(1) + 'K';
  return String(n);
}
function tkNum(n, whyNot) {
  if (n == null) return '<span class="soft" title="' + _escapeHtml(whyNot || TK_WORDS.notReported) + '">-</span>';
  return '<span title="' + _escapeHtml(Number(n).toLocaleString('en-US')) + '">' + _escapeHtml(tkCompact(n)) + '</span>';
}
function tkRankSet(v) {                               // Rank by: Tokens (highest total first) or Requests (most requests first)
  tkRank = v === 'requests' ? 'requests' : 'tokens';
  try { localStorage.setItem('speeds.tokensRank', tkRank); } catch (e) {}
  tkSort.task = tkSort.service = { col: tkRank === 'requests' ? 'requests' : 'total', dir: -1 };
  tkDraw();
}
function tkSplitTip(r) { const s = r.inSplit; return s ? TK_WORDS.split(Number(s.prompt).toLocaleString('en-US'), Number(s.read).toLocaleString('en-US'), Number(s.write).toLocaleString('en-US')) : null; }
function tkCell(r, key) {                              // a token figure; a row with no counts at all says so, never zero
  if (key === 'in' && r.in != null && tkSplitTip(r)) return '<span title="' + _escapeHtml(tkSplitTip(r)) + '">' + _escapeHtml(tkCompact(r.in)) + '</span>';
  return tkNum(r[key], r.noTokens ? TK_WORDS.noCounts : null);
}
function tkReq(r) {
  const pct = r.requestShare == null ? '' : ' <span class="soft">(' + Math.round(r.requestShare * 100) + '%)</span>';
  return tkNum(r.requests) + pct;
}
function tkPaidWord(p) { return TK_WORDS.paidName[p] || TK_WORDS.paidName.unknown; }
async function tkLoad() {
  if (tkBusy) return;
  tkBusy = true;
  try {
    const r = await fetch('/stats/tokens?window=' + encodeURIComponent(tkRange) + '&paid=' + encodeURIComponent(tkPaid));
    if (!r.ok) return;
    tkData = await r.json();
    tkLoaded = true;
    tkDraw();
  } catch (e) {} finally { tkBusy = false; }
}
function tkOpen() {                                   // the Tokens view was chosen
  tkOn = true;
  if ($('tkShow')) $('tkShow').value = tkShow;
  if ($('tkRank')) $('tkRank').value = tkRank;
  if ($('tkPaid')) $('tkPaid').value = tkPaid;
  tkLoad();
}
function tkClose() { tkOn = false; }
function tkSetRange(r) { tkRange = r; try { localStorage.setItem('speeds.tokensWindow', r); } catch (e) {} tkLoad(); }
function tkQSet(v) { tkQ = v; tkDraw(); }
function tkShowSet(v) { tkShow = v === 'service' ? 'service' : 'task'; try { localStorage.setItem('speeds.tokensShow', tkShow); } catch (e) {} tkDraw(); }
function tkPaidSet(v) { tkPaid = v; tkLoad(); }
function tkSortBy(col) {
  const s = tkSort[tkShow];
  tkSort[tkShow] = s.col === col ? { col, dir: -s.dir } : { col, dir: (col === 'name' || col === 'handled' || col === 'paid') ? 1 : -1 };
  tkDraw();
}
function tkVal(r, col) {
  if (col === 'name') return String(r.name || '').toLowerCase();
  if (col === 'handled') return r.handled ? (r.handled.several ? 'several' : String(r.handled.name || '').toLowerCase()) : null;
  if (col === 'paid') return tkPaidWord(r.paid).toLowerCase();
  if (col === 'cost') return r.cost ? r.cost.amount : null;
  if (col === 'share') return r.share;
  return r[col];
}
function tkSorted(rows) {
  const s = tkSort[tkShow];
  return rows.slice().sort((a, b) => {
    const x = tkVal(a, s.col), y = tkVal(b, s.col);
    if (x == null && y == null) return (b.requests || 0) - (a.requests || 0);          // among rows with no figure, the busiest first
    if (x == null) return 1;                          // a figure not reported sorts last either way, never as zero
    if (y == null) return -1;
    return ((x < y ? -1 : x > y ? 1 : 0) * s.dir) || ((b.requests || 0) - (a.requests || 0));
  });
}
function tkTh(col, label, num, tip) {
  const s = tkSort[tkShow];
  return '<th' + (num ? ' class="num"' : '') + (tip ? ' title="' + _escapeHtml(tip) + '"' : '') + '><button onclick="tkSortBy(\'' + col + '\')">' + _escapeHtml(label) + (s.col === col ? (s.dir < 0 ? ' ▾' : ' ▴') : '') + '</button></th>';
}
function tkBar(r, scale, d) {
  if (tkRank === 'requests') {                         // the bar shows requests, so a service with no counts can be compared with the rest
    const rs = (d && d.requestsScale) || 0;
    if (!rs) return '';
    return '<div class="tk-bar" title="' + _escapeHtml(TK_WORDS.requests + ': ' + Number(r.requests).toLocaleString('en-US')) + '"><i class="tk-in" style="width:' + (100 * r.requests / rs).toFixed(2) + '%"></i></div>';
  }
  const i = r.in || 0, o = r.out || 0;
  if (r.noTokens) return '<span class="soft" title="' + _escapeHtml(TK_WORDS.noCounts) + '">-</span>';
  if (r.total == null || !scale) return '<span class="soft" title="' + _escapeHtml(TK_WORDS.notReported) + '">-</span>';
  return '<div class="tk-bar" title="' + _escapeHtml(TK_WORDS.inn + ': ' + (r.in == null ? '-' : Number(r.in).toLocaleString('en-US')) + '  ' + TK_WORDS.out + ': ' + (r.out == null ? '-' : Number(r.out).toLocaleString('en-US'))) +
    '"><i class="tk-in" style="width:' + (100 * i / scale).toFixed(2) + '%"></i><i class="tk-out" style="width:' + (100 * o / scale).toFixed(2) + '%"></i></div>';
}
function tkHandled(r) {
  const h = r.handled;
  if (!h) return tkNum(null);
  const tip = (h.all || []).map(a => a.name + ': ' + a.requests).join('\n');
  return '<span' + (tip && (h.several || h.all.length > 1) ? ' title="' + _escapeHtml(tip) + '"' : '') + '>' + _escapeHtml(h.several ? TK_WORDS.several : h.name) + '</span>';
}
function tkMatch(r) { return !tkQ || String(r.name).toLowerCase().indexOf(tkQ.toLowerCase()) >= 0; }
function tkTaskTable(d) {
  const rows = tkSorted((d.tasks || []).filter(tkMatch));
  let h = '<div class="tk-legend"><span><span class="sk-sw tk-in"></span>' + _escapeHtml(TK_WORDS.inTip) + '</span><span><span class="sk-sw tk-out"></span>' + _escapeHtml(TK_WORDS.outTip) + '</span></div>';
  h += '<table class="sk-table"><thead><tr>' + tkTh('name', TK_WORDS.task) + tkTh(tkRank === 'requests' ? 'requests' : 'total', tkRank === 'requests' ? TK_WORDS.requests : TK_WORDS.tokens) + tkTh('total', TK_WORDS.total, true) + tkTh('in', TK_WORDS.inn, true) + tkTh('out', TK_WORDS.out, true) +
    tkTh('requests', TK_WORDS.requests, true) + tkTh('perRequest', TK_WORDS.per, true) + tkTh('handled', TK_WORDS.handled) + tkTh('paid', TK_WORDS.paid) + '</tr></thead><tbody>';
  for (const r of rows) {
    h += '<tr><td class="sk-wrap"><b>' + _escapeHtml(r.name) + '</b></td><td>' + tkBar(r, d.scale, d) + '</td><td class="num">' + tkCell(r, 'total') + '</td><td class="num">' + tkCell(r, 'in') + '</td><td class="num">' + tkCell(r, 'out') +
      '</td><td class="num">' + tkReq(r) + '</td><td class="num">' + tkCell(r, 'perRequest') + '</td><td class="sk-wrap">' + tkHandled(r) + '</td><td class="sk-nw">' + _escapeHtml(tkPaidWord(r.paid)) + '</td></tr>';
  }
  return h + '</tbody></table>';
}
function tkCost(c) {
  if (!c) return tkNum(null, 'No service reported a cost for these requests');
  return '<span title="' + _escapeHtml(c.n + ' of ' + c.of + ' requests had a reported cost') + '">$' + c.amount.toFixed(2) + ' (' + c.n + ' of ' + c.of + ')</span>';
}
function tkServiceTable(d) {
  const rows = tkSorted((d.services || []).filter(tkMatch));
  let h = '<div class="tk-legend"><span><span class="sk-sw tk-in"></span>' + _escapeHtml(TK_WORDS.inTip) + '</span><span><span class="sk-sw tk-out"></span>' + _escapeHtml(TK_WORDS.outTip) + '</span></div>';
  h += '<table class="sk-table"><thead><tr>' + tkTh('name', TK_WORDS.service) + tkTh(tkRank === 'requests' ? 'requests' : 'total', tkRank === 'requests' ? TK_WORDS.requests : TK_WORDS.tokens) + tkTh('total', TK_WORDS.total, true) + tkTh('share', TK_WORDS.share, true) + tkTh('requests', TK_WORDS.requests, true) +
    tkTh('paid', TK_WORDS.paid) + tkTh('cost', TK_WORDS.cost, true) + '</tr></thead><tbody>';
  for (const r of rows) {
    h += '<tr><td class="sk-wrap"><b>' + _escapeHtml(r.name) + '</b></td><td>' + tkBar(r, d.scale, d) + '</td><td class="num">' + tkCell(r, 'total') + '</td><td class="num">' + (r.share == null ? tkNum(null, r.noTokens ? TK_WORDS.noCounts : null) : Math.round(r.share * 100) + '%') +
      '</td><td class="num">' + tkReq(r) + '</td><td class="sk-nw">' + _escapeHtml(tkPaidWord(r.paid)) + '</td><td class="num">' + tkCost(r.cost) + '</td></tr>';
  }
  return h + '</tbody></table>';
}
function tkCoverage(d) {
  const c = d.coverage || {};
  if (!c.requests || c.pct == null) return '';
  return '<div class="tk-cover lm-muted">' + _escapeHtml(TK_WORDS.cover(c.pct, c.inPct, c.outPct)) + '</div>';
}
function tkDraw() {
  const box = $('tkBody');
  if (!box) return;
  if ($('tkShow')) $('tkShow').value = tkShow;
  if ($('tkRank')) $('tkRank').value = tkRank;
  if (!tkData) { box.innerHTML = tkLoaded ? '' : ''; return; }
  const any = (tkData.tasks || []).length;
  box.innerHTML = any ? (tkShow === 'service' ? tkServiceTable(tkData) : tkTaskTable(tkData)) + tkCoverage(tkData) +
    '<div class="tk-foot"><button class="ghost" onclick="tkExport()">' + _escapeHtml(TK_WORDS.export) + '</button></div>' : '<div class="lm-muted">' + _escapeHtml(TK_WORDS.none) + '</div>';
}
async function tkExport() {
  try { await lmPost('/config/stats/tokens/save', { window: tkRange, paid: tkPaid, show: tkShow }); } catch (e) {}
}
function skOpenTokens() {                              // from the Overview's "Where your tokens go"
  if (typeof showSpeedsView === 'function') showSpeedsView('tokens');
}
"""
