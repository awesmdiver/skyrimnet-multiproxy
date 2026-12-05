"""The Speeds tab's By model view (2026-11-21, Overview and Speeds part 3): one table per kind of service, drawn from the shared record.

Everything comes from two answers: `GET /stats/service-record?window=` (every service entry's measures with the number of replies each rests on, and the table of measure definitions)
and `GET /stats/overview?window=` (the Overview's own rows: the names, locations, status dots and whether a model is in use). A group's columns are NOT written here: they are the measures whose
definition lists a `columns` entry for that kind (speed_record.TABLE_COLUMNS), so a new kind of service appears as a table of its own with its generic columns.

A figure a service does not report is a dash with a hover; dashes sort last, never as zero; every percent has its counts beside it. No sparkline and no bar. The words are the ones in
design/words-overview-and-speeds-decided.md. The page script (multiproxy.py) provides `$`, `_escapeHtml`, `currentSpeedRange`, `currentThresholds` and the other Speeds views.
"""

TOOLBAR_HTML = """
      <div class="sk-filters" id="skFilters">
        <div class="sk-fl">
          <input type="search" id="skQ" placeholder="Search..." oninput="skQSet(this.value)">
          <label class="ov-fl">Where <select id="skWhere" onchange="skWhereSet(this.value)"></select></label>
          <label class="ov-fl">Show <select id="skShow" onchange="skShowSet(this.value)">
            <option value="inuse">In use</option><option value="data">Had data</option></select></label>
        </div>
        <button type="button" class="sk-thresh" id="threshBtn" onclick="toggleThresh()"><svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/></svg>Edit speed thresholds</button>
      </div>
"""

SPEEDS_KINDS_CSS = r"""
  /* Speeds: one table per kind (sk-* classes) */
  #speedPcBox[data-hide="1"] { display:none !important }
  .sk-filters { display:flex; justify-content:space-between; flex-wrap:wrap; align-items:center; gap:8px 16px; margin:0 0 14px }
  .sk-fl { display:flex; flex-wrap:wrap; align-items:center; gap:8px 16px }
  .sk-thresh { display:inline-flex; align-items:center; gap:7px; background:transparent; color:var(--soft, var(--muted)); border:1px solid var(--line); border-radius:7px; padding:6px 12px; font:inherit; font-size:0.85rem; cursor:pointer }
  .sk-thresh:hover, .sk-thresh:focus-visible { color:var(--text); background:color-mix(in srgb, var(--text) 5%, transparent) }
  .sk-card { background:var(--panel); border:1px solid var(--line); border-radius:10px; margin:0 0 14px; overflow:hidden }
  .sk-ch { display:flex; align-items:center; gap:8px; padding:11px 16px; border-bottom:1px solid var(--line) }
  .sk-ct { color:var(--accent-text, var(--accent)); font-size:0.74rem; font-weight:700; letter-spacing:0.07em; text-transform:uppercase }
  .sk-count { font-size:0.72rem; padding:0 8px; border-radius:99px; border:1px solid var(--line); color:var(--muted) }
  .sk-card .sk-table { border:0; border-radius:0 }
  .sk-tag { display:inline-block; margin:0 0 0 6px; padding:0 8px; border-radius:99px; border:1px solid var(--line); background:color-mix(in srgb, var(--text) 5%, transparent); color:var(--muted); font-size:0.72rem; font-weight:500 }
  .sk-code { margin-left:6px; font-family:Consolas, monospace; font-size:0.8rem; color:var(--muted); font-weight:400 }
  .sk-filters input[type=search] { width:14rem }
  .sk-group { margin:14px 0 4px; color:var(--muted); font-size:0.82rem; font-weight:600; letter-spacing:0.04em; text-transform:uppercase }
  .sk-table { width:100%; border-collapse:collapse; background:var(--panel); border:1px solid var(--line); border-radius:10px; overflow:hidden; font-size:0.88rem }
  .sk-table th { text-align:left; color:var(--muted); font-weight:600; font-size:0.71rem; text-transform:uppercase; letter-spacing:0.05em; padding:8px 12px; border-bottom:1px solid var(--line); vertical-align:bottom; background:color-mix(in srgb, var(--text) 5%, var(--panel)) }
  .sk-table th.num, .sk-table td.num { text-align:right }
  .sk-table td.sk-child { padding-left:28px }
  .sk-table th button { all:unset; cursor:pointer; color:inherit; font:inherit }
  .sk-table th button:hover, .sk-table th button:focus-visible { color:var(--text); text-decoration:underline }
  .sk-table th button:focus-visible { outline:2px solid var(--accent); outline-offset:2px }
  .sk-table td { padding:10px 12px; border-bottom:1px solid var(--line); vertical-align:top }
  .sk-table tr:last-child td { border-bottom:0 }
  .sk-table td.num { font-variant-numeric:tabular-nums; white-space:nowrap }
  .sk-table td.sk-wrap { white-space:normal; overflow-wrap:anywhere }
  .sk-table .soft { color:var(--muted) }
  .sk-table tr.sk-detail td { background:color-mix(in srgb, var(--text) 4%, var(--panel)) }
  .sk-stages { display:flex; flex-wrap:wrap; gap:6px 28px }
  .sk-stages div { white-space:nowrap }
  .sk-stages .soft { margin-right:6px }
  .sk-table td.sk-nw { white-space:nowrap }
  /* The Text, Voice and Decisions tables share ONE column grid (2026-11-21): the same widths in all three, so Name, Location and the Status icon line up and each number sits in the same slot. */
  .sk-scroll { overflow-x:auto }
  .sk-table.sk-grid { table-layout:fixed; min-width:62rem }
  .sk-grid col.sk-c-name { width:17rem } .sk-grid col.sk-c-loc { width:9rem } .sk-grid col.sk-c-slot { width:5.8rem } .sk-grid col.sk-c-slot0 { width:11rem } .sk-grid col.sk-c-open { width:3rem }
  .sk-grid td.num { white-space:normal }          /* a figure is never cut: a long dash sentence wraps instead */
  .sk-pct { font-variant-numeric:tabular-nums; white-space:nowrap }
  .sk-pct.sk-r-warn { color:var(--warn); font-weight:600 } .sk-pct.sk-r-bad { color:var(--err); font-weight:600 }
  .sk-pct .sk-dot { animation:none }
  /* The voice's Voice lines table (2026-12-03): fixed columns, so nothing moves as rows load or the filter changes */
  .sk-table.sk-vl { table-layout:fixed; min-width:64rem }
  .sk-vl col.sk-vl-when { width:8rem } .sk-vl col.sk-vl-n { width:4rem } .sk-vl col.sk-vl-s { width:5rem } .sk-vl col.sk-vl-how { width:6.2rem }          /* (Voice: as wide as the window's longest name, see skVLVoiceCol; the rest goes to Result) */
  .sk-vl td.sk-clip { white-space:nowrap; overflow:hidden; text-overflow:ellipsis }
  /* Why the Who column is empty (2026-12-04): a muted hint line above the table that always keeps its one line, shown or not, so the table never jumps */
  .sk-vl-names { color:var(--muted); font-size:0.82rem; line-height:1.45; height:1.45em; margin:6px 0 4px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis }
  .sk-vl .sk-dot.warn { animation:none }
  .sk-vl-warn { color:var(--warn-text, var(--warn)) }
  .sk-vl-chips { margin:2px 0 8px }
  .sk-vl-more { min-height:1.4em }
  .sk-cnt { margin-left:0.4rem; color:var(--muted); font-variant-numeric:tabular-nums; white-space:nowrap }
  .sk-grid th { white-space:normal; overflow-wrap:break-word }
  .sk-grid td.sk-clip { white-space:nowrap; overflow:hidden; text-overflow:ellipsis }
  .sk-grid td.sk-act { text-align:right; white-space:nowrap }
  .sk-table td.sk-act button.ov-statbtn { width:30px; height:30px; padding:0; border-radius:7px; color:var(--muted) }
  .sk-table tr:hover td.sk-act button.ov-statbtn { background:color-mix(in srgb, var(--text) 8%, transparent); color:var(--text) }
  .sk-title { margin:10px 0 2px; font-size:1.15rem }
  .sk-sub { margin:0 0 6px; font-size:0.85rem }
  .sk-extra { margin:4px 2px; font-size:0.88rem }
  .sk-bar { display:flex; height:12px; border-radius:6px; overflow:hidden; background:var(--panel); border:1px solid var(--line); margin:6px 0 }
  .sk-bar i { display:block; height:100% }
  .sk-s1 { background:var(--muted) } .sk-s2 { background:color-mix(in srgb, var(--text) 55%, var(--bg)) } .sk-s3 { background:color-mix(in srgb, var(--accent) 55%, var(--bg)) } .sk-s4 { background:var(--accent) }
  .sk-sw { display:inline-block; width:10px; height:10px; border-radius:2px; margin-right:8px }
  .sk-legend td { padding:6px 12px }
  .sk-spark { display:flex; align-items:flex-end; gap:2px; height:48px; border-bottom:1px solid var(--line2) }
  .sk-spark i { display:block; width:8px; background:var(--muted); border-radius:1px 1px 0 0 }
  .sk-spark i.sk-bad { background:var(--err); opacity:0.7 }
  .sk-axis { display:flex; justify-content:space-between; color:var(--muted); font-size:0.74rem; margin-top:2px }
  .sk-num { width:5rem }
  .sk-limits td, .sk-limits th { padding:6px 12px }
  .sk-note { color:var(--muted); font-size:0.8rem; margin:6px 2px 0 }
  .sk-dot { display:inline-block; width:9px; height:9px; border-radius:50%; margin-right:7px; background:var(--muted); vertical-align:baseline }
  .sk-dot.ok { background:var(--ok) }
  .sk-dot.warn { background:var(--warn); animation:ov-issue 2.4s ease-in-out infinite }
  .sk-dot.bad { background:var(--err); animation:ov-issue 2.4s ease-in-out infinite }
  @media (prefers-reduced-motion:reduce) { .sk-dot.warn, .sk-dot.bad { animation:none } }
"""

SPEEDS_KINDS_JS = r"""
// ---------------- Speeds: one table per kind (2026-11-21) ----------------
const SK_WINDOWS = ['hour', 'today', '7d', '30d', 'all'];
let skRec = null, skOv = null, skBusy = false;
function skPref(k, d) { try { return localStorage.getItem('speeds.' + k) || d; } catch (e) { return d; } }
function skPrefSet(k, v) { try { localStorage.setItem('speeds.' + k, v); } catch (e) {} }
let skF = { q: '', where: '', show: ['inuse', 'data'].indexOf(skPref('show', 'inuse')) >= 0 ? skPref('show', 'inuse') : 'inuse', sort: {}, open: {}, allTasks: false };
const SK_DASH = { off: 'Not tracked here', quiet: 'Quiet lately', none: 'Nothing here yet' };
function skDash(tip) { return '<span class="soft" title="' + _escapeHtml(tip || SK_DASH.none) + '">-</span>'; }
function skSecs(v) { return v < 10 ? v.toFixed(1) + ' s' : Math.round(v) + ' s'; }
function skAgo(ts, now) {
  if (ts == null) return null;
  const d = Math.max(now - ts, 0);
  return d < 60 ? 'just now' : d < 3600 ? Math.floor(d / 60) + ' min ago' : d < 86400 ? Math.floor(d / 3600) + ' h ago' : Math.floor(d / 86400) + ' d ago';
}
// The colour of a status dot: green for running, ready or online, amber, red; anything else (off, stopped on purpose, not set up) is the plain grey dot.
function skDotClass(level) { return level === 'ok' || level === 'warn' || level === 'bad' ? level : ''; }
// The colour of a success rate (the whole percent shown): 95 to 100 plain, 70 to 94 amber, under 70 red; a dot beside it so colour is not the only signal.
function skRateClass(pct) { return pct >= 95 ? '' : pct >= 70 ? 'warn' : 'bad'; }
// A name as the provider, a small tag for each bracket word, then the technical model name in code type: "Gemini (API key)" + model -> Gemini [API key] gemini-3.5-flash. No double brackets.
function skNameHtml(r) {
  const base = r.base != null ? r.base : r.name, tags = [];
  const plain = String(base).replace(/\s*\(([^)]*)\)/g, (_, t) => { String(t).split(',').forEach(x => { x = x.trim(); if (x) tags.push(x); }); return ''; }).trim();
  return '<b>' + _escapeHtml(plain || base) + '</b>' + tags.map(t => '<span class="sk-tag">' + _escapeHtml(t) + '</span>').join('') + (r.model ? '<span class="sk-code">' + _escapeHtml(r.model) + '</span>' : '');
}
function skTitle(kind) { const k = String(kind || ''); return k.charAt(0).toUpperCase() + k.slice(1); }
async function skFetch() {
  if (skBusy) return;
  skBusy = true;
  try {
    const w = encodeURIComponent(currentSpeedRange);
    const [r, o] = await Promise.all([fetch('/stats/service-record?window=' + w), fetch('/stats/overview?window=' + w)]);
    if (!r.ok || !o.ok) return;
    skRec = await r.json();
    skOv = await o.json();
    skDraw();
    if (skMach) skDrawMachine(); else if (skJob) skLoadJob(); else if (skPage) skLoadPage();                       // an open page follows the window and stays current
  } catch (e) {} finally { skBusy = false; }
}
// The rows: each of the Overview's rows with its saved replies (one table row per service it covers), then any service with replies that no Overview row claims.
function skRows() {
  const entries = (skRec && skRec.entries) || [], byId = {}, used = {}, rows = [];
  entries.forEach(e => { byId[e.id] = e; });
  for (const m of (((skOv || {}).v2 || {}).models || [])) {
    const es = (m.entryIds || []).map(id => byId[id]).filter(Boolean);
    es.forEach(e => { used[e.id] = true; });
    if (es.length) es.forEach(e => rows.push({ id: m.key + '|' + e.id, name: es.length > 1 ? m.name + ' (' + e.model + ')' : m.name, base: m.name, model: es.length > 1 ? e.model : '', kind: e.kind, location: m.location, entry: e, level: m.level, word: m.word, tier: 'active', row: m }));
    else if (m.kind !== 'Other' && m.inUse) rows.push({ id: m.key, name: m.name, kind: String(m.kind || 'text').toLowerCase(), location: m.location, entry: null, level: m.level, word: m.word, tier: 'setup', row: m });          // (only what is in use: routed to, loaded now, or answered in this period; a model that is merely available has no row at all)
  }
  entries.filter(e => !used[e.id]).forEach(e => rows.push({ id: e.id, name: String(e.name || e.model).replace(/^[^/]*\//, ''), kind: e.kind, location: e.where || e.provider || '', entry: e, level: 'ok', word: '', tier: 'active', row: null }));
  return rows;
}
function skCategory(entry) {
  const jobs = (entry && entry.jobs) || [];
  const map = { 'Dialogue': 'dialogue', 'GameMaster': 'gamemaster', 'Game Master': 'gamemaster', 'Vision': 'vision', 'Vision - Quality': 'vision' };
  for (const c of ['dialogue', 'gamemaster', 'vision']) if (jobs.some(j => map[j] === c)) return c;
  return jobs.length ? 'background' : null;
}
// A dot flags a failing service (the Overview's own dot) or one slower than the player's limit for its kind of task; nothing reorders on its own.
function skFlag(r) {
  if (r.level === 'warn' || r.level === 'bad') return { level: r.level, tip: r.word || 'Failing' };
  const e = r.entry, lim = e && e.limits;
  if (lim) {
    const t = e.measures.typical_total, w = e.measures.typical_wait;
    if (lim.full && t && t.value != null && t.value > lim.full.slow) return { level: 'warn', tip: 'Slower than your limit' };
    if (lim.starts && w && w.value != null && w.value > lim.starts.slow) return { level: 'warn', tip: 'Slower than your limit to start' };
  }
  return null;
}
// The numeric slots of the shared grid. Text has the most columns and defines the five slots; the others put a column in the slot of the one that means the same thing
// (Waiting for response / Wait to speak, Finished in / Speak time / Finished in), then take the next free slots in order. A kind not named here fills the slots in order.
const SK_SLOT_COUNT = 5;
const SK_SLOTS = {
  text: { succeeded: 0, typical_wait: 1, typical_total: 2, p90_total: 3, words_per_second: 4 },
  voice: { voice_wait: 1, voice_speak: 2, lines: 3 },
  decisions: { typical_total: 2, certainty: 3, answered: 4 }
};
function skSlotOf(kind, cols) {
  const map = SK_SLOTS[kind], used = {}, out = {};
  if (map) cols.forEach(c => { if (map[c.id] != null) { out[c.id] = map[c.id]; used[map[c.id]] = true; } });
  let next = 0;
  cols.forEach(c => { if (out[c.id] == null) { while (used[next]) next++; out[c.id] = next; used[next] = true; } });
  return out;
}
function skColumns(kind) {
  const defs = ((skRec && skRec.definitions) || {}).measures || [];
  let cols = defs.filter(d => d.columns && d.columns[kind]);
  if (!cols.length) cols = defs.filter(d => d.columns && d.columns['*']);
  const key = d => (d.columns[kind] || d.columns['*']);
  return cols.map(d => ({ id: d.id, unit: d.unit, label: key(d).label, order: key(d).order })).sort((a, b) => a.order - b.order);
}
// One cell: {html, key} where key is what the column sorts by (null = a dash, which always sorts last).
function skCell(c, r) {
  const e = r.entry;
  if (!e) return { html: skDash(SK_DASH.quiet), key: null };
  const att = (e.measures.attempts || {}).value || 0, m = e.measures[c.id];
  if (c.id === 'succeeded') {
    if (!att || !m) return { html: skDash(SK_DASH.quiet), key: null };
    const pct = Math.round(100 * m.value / att), cls = skRateClass(pct);
    return { html: '<span class="sk-pct' + (cls ? ' sk-r-' + cls : '') + '">' + (cls ? '<span class="sk-dot ' + cls + '"></span>' : '') + pct + '%</span><span class="sk-cnt">(' + m.value.toLocaleString('en-US') + ' of ' + att.toLocaleString('en-US') + ')</span>', key: m.value / att };
  }
  if (!m || m.value == null) return { html: skDash(m && m.n > 0 && !m.enough ? 'Still learning (only ' + m.n + ' replies)' : (att > 0 ? SK_DASH.off : SK_DASH.quiet)), key: null };
  if (c.unit === 'seconds') return { html: skSecs(m.value), key: m.value };
  if (c.unit === 'percent') return { html: Math.round(m.value <= 1 ? 100 * m.value : m.value) + '%', key: m.value };
  if (c.id === 'words_per_second') return { html: Math.round(m.value) + '', key: m.value };
  return { html: String(m.value), key: Number(m.value) };
}
function skSortSet(kind, id) {
  const cur = skF.sort[kind];
  skF.sort[kind] = cur && cur.id === id ? { id, dir: -cur.dir } : { id, dir: 1 };
  skDraw();
}
function skGroupHtml(kind, rows) {
  const cols = skColumns(kind), sort = skF.sort[kind];
  const cells = rows.map(r => ({ r, cs: cols.map(c => skCell(c, r)) }));
  if (sort) {
    const i = cols.findIndex(c => c.id === sort.id);
    if (i >= 0) cells.sort((a, b) => {
      const x = a.cs[i].key, y = b.cs[i].key;
      if (x == null || y == null) return x == null && y == null ? 0 : (x == null ? 1 : -1);          // dashes always last, never as zero
      return (x - y) * sort.dir;
    });
  } else cells.sort((a, b) => a.r.name.localeCompare(b.r.name));
  const est = rows.some(r => r.entry && r.entry.measures.words_per_second && r.entry.measures.words_per_second.estimated);
  const slotOf = skSlotOf(kind, cols), nSlots = Math.max(SK_SLOT_COUNT, cols.length);
  const slotted = (fn) => { let o = ''; for (let n = 0; n < nSlots; n++) { const i = cols.findIndex(c => slotOf[c.id] === n); o += fn(i >= 0 ? i : -1); } return o; };
  const head = slotted(i => { if (i < 0) return '<th></th>'; const c = cols[i];
    const label = c.id === 'words_per_second' && est ? '~' + c.label : c.label;
    const arrow = sort && sort.id === c.id ? (sort.dir > 0 ? ' \u25b2' : ' \u25bc') : '';
    return '<th class="num" aria-sort="' + (sort && sort.id === c.id ? (sort.dir > 0 ? 'ascending' : 'descending') : 'none') + '"><button onclick="skSortSet(\'' + kind + '\', \'' + c.id + '\')">' + _escapeHtml(label) + arrow + '</button></th>';
  });
  const colgroup = '<colgroup><col class="sk-c-name"><col class="sk-c-loc">' + Array.from({ length: nSlots }, (_, n) => '<col class="sk-c-slot' + (n === 0 ? ' sk-c-slot0' : '') + '">').join('') + '<col class="sk-c-open"></colgroup>';
  let h = '<div class="sk-card"><div class="sk-ch"><span class="sk-ct">' + _escapeHtml(skTitle(kind)) + '</span><span class="sk-count">' + rows.length + '</span></div><div class="sk-scroll"><table class="sk-table sk-grid">' + colgroup + '<tr><th aria-sort="' + (sort ? 'none' : 'ascending') + '">Name</th><th>Location</th>' + head + '<th></th></tr>';
  for (const x of cells) {
    const r = x.r, f = skFlag(r);
    h += '<tr><td class="sk-clip" title="' + _escapeHtml(r.name) + '">' + (f ? '<span class="sk-dot ' + f.level + '" title="' + _escapeHtml(f.tip) + '"></span>' : '') + skNameHtml(r) + '</td><td class="sk-clip soft" title="' + _escapeHtml(r.location || '') + '">' + _escapeHtml(r.location || '') + '</td>' +
      slotted(i => i < 0 ? '<td></td>' : '<td class="num">' + x.cs[i].html + '</td>') + '<td class="sk-act">' + (r.entry ? '<button type="button" class="ov-statbtn" aria-label="Status" title="Status" data-id="' + _escapeHtml(r.id) + '" onclick="skOpen(this.dataset.id)">' + OV_STATUS_ICON + '</button>' : '') + '</td></tr>';
  }
  return h + '</table></div></div>';
}
function skDraw() {
  const box = $('skBody');
  if (!box || !skRec) return;
  const all = skRows(), q = skF.q.toLowerCase();
  const wheres = Array.from(new Set(all.map(r => r.location).filter(Boolean))).sort();
  const sel = $('skWhere');
  if (sel) {
    const sig = wheres.join('|');
    if (sel.dataset.sig !== sig) { sel.innerHTML = '<option value="">All</option>' + wheres.map(w => '<option value="' + _escapeHtml(w) + '">' + _escapeHtml(w) + '</option>').join(''); sel.dataset.sig = sig; }
    sel.value = skF.where;
  }
  if ($('skShow')) $('skShow').value = skF.show;
  const rows = all.filter(r => (skF.show !== 'data' || r.entry) && (!skF.where || r.location === skF.where) && (!q || (r.name + ' ' + (r.location || '') + ' ' + r.kind).toLowerCase().indexOf(q) >= 0));
  const kinds = Array.from(new Set(rows.map(r => r.kind)));
  const order = k => ['text', 'voice', 'decisions'].indexOf(k) >= 0 ? ['text', 'voice', 'decisions'].indexOf(k) : 3;
  kinds.sort((a, b) => order(a) - order(b) || a.localeCompare(b));
  $('trueEmptyCard').style.display = all.length ? 'none' : 'block';
  box.innerHTML = rows.length ? kinds.map(k => skGroupHtml(k, rows.filter(r => r.kind === k))).join('') : (all.length ? '<div class="lm-muted">' + SK_DASH.none + '</div>' : '');
}
function skQSet(v) { skF.q = v; skDraw(); }
function skWhereSet(v) { skF.where = v; skDraw(); }
function skShowSet(v) { skF.show = v; skPrefSet('show', v); skDraw(); }
// ---------------- The model page (part 4): replaces the table in place; Back keeps the filters, the window and the scroll position ----------------
let skPage = null, skPageData = null, skScroll = 0, skPendingModel = null, skLocal = null;
const SK_STAGE_CLASS = { stage_queue: 'sk-s1', stage_sending: 'sk-s2', typical_wait: 'sk-s3', stage_receiving: 'sk-s4', voice_wait: 'sk-s1', voice_speak: 'sk-s3' };
function skOpen(rowId) {
  const r = skRows().find(x => x.id === rowId);
  if (!r || !r.entry) return;
  skPage = { id: r.entry.id, row: r };
  skVL = { show: 'all', limit: SK_VL_STEP };
  skMach = null;
  skScroll = window.scrollY || 0;
  skShowPage(true);
  skLoadPage();
  window.scrollTo(0, 0);
}
// From the Overview (or the Local models warning): open the page of the row with this key, once the table's data is here.
async function skOpenModel(rowKey) {
  skPendingModel = rowKey;
  if (!skRec || !skOv) await skFetch();
  const r = skRows().find(x => x.row && x.row.key === rowKey && x.entry);
  skPendingModel = null;
  if (r) skOpen(r.id);
}
function skBack() {
  skPage = null; skPageData = null;
  skShowPage(false);
  skDraw();
  window.scrollTo(0, skScroll);
}
function skShowPage(on) {
  const hide = on ? 'none' : '';
  for (const id of ['skFilters', 'skBody']) if ($(id)) $(id).style.display = hide;
  if ($('skPage')) $('skPage').style.display = on ? 'block' : 'none';
}
async function skLoadPage() {
  if (!skPage) return;
  const want = skPage.id;
  try {
    const vq = String(want).indexOf('voice|') === 0 ? '&show=' + encodeURIComponent(skVL.show) + '&lines=' + skVL.limit : '';          // (the voice's page: the Voice lines filter and Show more)
    const r = await fetch('/stats/model-page?id=' + encodeURIComponent(want) + '&window=' + encodeURIComponent(currentSpeedRange) + vq);
    if (!skPage || skPage.id !== want) return;
    skPageData = r.ok ? await r.json() : { empty: true };
    if (skPage.row && String(skPage.row.row && skPage.row.row.key || '').indexOf('local:') === 0) {
      try { const l = await (await fetch('/config/local-models/speeds')).json(); skLocal = (l.models || []).find(m => 'local:' + m.id === skPage.row.row.key) || null; } catch (e) { skLocal = null; }
    } else skLocal = null;
  } catch (e) { return; }
  skDrawPage();
}
function skFmtWhen(ts) {
  const d = new Date(ts * 1000), today = new Date().toDateString() === d.toDateString();
  return today ? d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : d.toLocaleDateString([], { month: 'short', day: 'numeric' }) + ' ' + d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}
function skNameOfEntry(id) {
  for (const m of (((skOv || {}).v2 || {}).models || [])) if ((m.entryIds || []).indexOf(id) >= 0) return m.name;
  const e = ((skRec && skRec.entries) || []).find(x => x.id === id);
  return e ? String(e.name || e.model).replace(/^[^/]*\//, '') : id;
}
function skTaskName(key) {
  const t = (((skOv || {}).v2 || {}).tasks || []).find(x => x.key === key);
  return t ? t.task : (key ? skTitle(key) : '');
}
function skFig(label, html, tip) { return '<div class="ov-tile"' + (tip ? ' title="' + _escapeHtml(tip) + '"' : '') + '><div class="n">' + html + '</div><div class="l">' + _escapeHtml(label) + '</div></div>'; }
function skMeasureText(e, id, unit) {
  const m = e.measures[id];
  if (!m || m.value == null) return skDash(m && m.n > 0 && !m.enough ? 'Still learning (only ' + m.n + ' replies)' : SK_DASH.off);
  return unit === 'seconds' ? skSecs(m.value) : unit === 'percent' ? Math.round(m.value <= 1 ? 100 * m.value : m.value) + '%' : String(Math.round(m.value));
}
function skPageFigures(d) {
  const e = d.entry, att = (e.measures.attempts || {}).value || 0, ok = (e.measures.succeeded || {}).value || 0, row = skPage.row.row;
  const f = [skFig('Successes', att ? Math.round(100 * ok / att) + '% (' + ok + ' of ' + att + ')' : skDash(SK_DASH.quiet))];
  if (e.kind === 'voice') f.push(skFig('Wait to speak', skMeasureText(e, 'voice_wait', 'seconds')), skFig('Speak time', skMeasureText(e, 'voice_speak', 'seconds')), skFig('Lines', String(att)), skFig('9 in 10 finish within', skMeasureText(e, 'p90_total', 'seconds')));
  else if (e.kind === 'decisions') f.push(skFig('Answered', skMeasureText(e, 'answered', 'count')), skFig('Certainty', skMeasureText(e, 'certainty', 'percent')), skFig('Finished in', skMeasureText(e, 'typical_total', 'seconds')), skFig('Passed on', skMeasureText(e, 'passed', 'count')));
  else {
    f.push(skFig('Backup used', row && row.backupUsed != null ? String(row.backupUsed) : skDash(SK_DASH.off)), skFig('Finished in', skMeasureText(e, 'typical_total', 'seconds')), skFig('9 in 10 finish within', skMeasureText(e, 'p90_total', 'seconds')));
    if (e.measures.words_per_second) { const w = e.measures.words_per_second; f.push(skFig(w.estimated ? '~Words per sec' : 'Words per sec', skMeasureText(e, 'words_per_second', 'count'))); }
  }
  return '<div class="ov-tiles q">' + f.join('') + '</div>';
}
function skPageProblems(d) {
  if (!d.problems.length) return '';
  let h = '<h4 class="sk-group">Failures and backups</h4><table class="sk-table"><tr><th>When</th><th>Task</th><th>Why</th><th>Covered by</th><th class="num">Extra wait</th></tr>';
  for (const p of d.problems.slice(0, 20)) {
    h += '<tr><td class="sk-nw">' + _escapeHtml(skFmtWhen(p.ts)) + '</td><td class="sk-wrap">' + _escapeHtml(skTaskName((p.job || '').split('/')[0])) + '</td><td class="sk-wrap">' + mpWarnText(p.why, true) + (p.said ? '<details class="pv-det"><summary>Details</summary><div>' + _escapeHtml(p.said) + '</div></details>' : '') + '</td><td class="sk-wrap">' +
      (p.coveredBy ? _escapeHtml(skNameOfEntry(p.coveredBy.id)) : '<span class="soft">' + (String(p.stepped || '').indexOf(' · ') > 0 ? mpWarnText(p.stepped, true) : _escapeHtml(p.stepped)) + '</span>') + '</td><td class="num">' + (p.extraWait != null ? '+' + skSecs(p.extraWait) : skDash(SK_DASH.none)) + '</td></tr>';
  }
  return h + '</table>' + (d.problems.length > 20 ? '<div class="sk-note">Showing the latest 20 of ' + d.problems.length + '.</div>' : '');
}
// ---------------- The voice's page (2026-12-03): every voice line, newest first, with its filter chips and Show more ----------------
const SK_VL_SHOWS = [['all', 'All'], ['notplayed', 'Not played'], ['stream', 'Streaming'], ['standard', 'Standard']];
const SK_VL_STEP = 50;
let skVL = { show: 'all', limit: SK_VL_STEP };
function skFmtWhenSec(ts) {
  const d = new Date(ts * 1000), t = d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
  return new Date().toDateString() === d.toDateString() ? t : d.toLocaleDateString([], { month: 'short', day: 'numeric' }) + ' ' + t;
}
function skVLNum(v) { return v == null ? '<td class="num">' + skDash(SK_DASH.off) + '</td>' : '<td class="num">' + skSecs(v) + '</td>'; }
function skVLResult(r) {
  const res = r.result || {}, cls = res.level === 'ok' ? 'ok' : res.level === 'warn' ? 'warn' : '';
  return '<span class="sk-dot ' + cls + '"></span>' + (res.level === 'warn' ? '<span class="sk-vl-warn">' + mpWarnText(res.text) + '</span>' : _escapeHtml(res.text)) +
    (r.newVoice ? ' <span class="soft">· new voice</span>' : '');
}
// The Voice column (2026-12-04, "there is no reason why the Voice should be cropped"): as wide as the longest voice name in the whole window (the server's `voiceChars`, 0.9 ch a letter: a lower-case name is narrower than its count of ch; whatever
// the filter or Show more, so it is sized once and never moves), at most a third of the table; only a name longer than that is shortened, with the whole name on hover.
function skVLNameCh(chars, least, per) { return Math.ceil((per || 0.9) * Math.max(least || 6, Number(chars) || 0)) + 1; }
function skVLVoiceCol(chars, cls, least, per) { return '<col class="' + (cls || 'sk-vl-voice') + '" style="width:min(calc(' + skVLNameCh(chars, least, per) + 'ch + 26px), 34%)">'; }
// The table is at least as wide as its columns need (the fixed ones, both names in full, and 15rem for Result), and scrolls sideways inside its card when the page is narrower:
// a fixed-layout table squeezes every column when they don't fit, which cut the names (2026-12-04, the Who column). Sized once from the window: it never moves.
function skVLTableWidth(vl) { return 'width:max(100%, calc(' + (skVLNameCh(vl.whoChars, 3, 1.05) + skVLNameCh(vl.voiceChars)) + 'ch + 52px + 53.2rem + 12.5rem))'; }          // (+ the Fix voice column, fix_voice_ui.py)
// The Who column (2026-12-04): who said the line, from SkyrimNet's own log ("Gisli", "Narrator"), sized by the same rule as Voice (`whoChars`; 1.05 ch a letter: names are capitalised and have spaces, wider than a voice name); a dash when it isn't known.
function skVLWho(r) { return '<td class="sk-clip" title="' + _escapeHtml(r.who || '') + '">' + (r.who ? _escapeHtml(r.who) : skDash(SK_DASH.off)) + '</td>'; }
// Why the Who column is empty (2026-12-04), from the server's `namesNote` (skyrimnet_speakers.names_note): SkyrimNet only names who is talking in its log at Log Level debug
// (SkyrimNet: Settings > Developer > Analytics > Logging > Log Level). Nothing when names come in or there are no lines yet; the line keeps its space either way.
const SK_VL_NAMES = {
  logging_off: mpWarnText("No character names yet · Set SkyrimNet's **Log Level** to debug (**SkyrimNet: Settings → Developer → Analytics**) to see who's talking."),          // (Gemini, 2026-12-04)
  no_log: mpWarnText("SkyrimNet log not found · MultiProxy can't find SkyrimNet's log on this PC, so it can't tell who's talking."),
};
function skVLNames(vl) {
  const t = SK_VL_NAMES[vl.namesNote] || '';
  return '<div class="sk-vl-names"' + (t ? ' title="' + _escapeHtml(t.replace(/<[^>]*>/g, '')) + '"' : ' aria-hidden="true"') + '>' + (t || '&nbsp;') + '</div>';
}
function skPageVoiceLines(d) {
  const vl = d.voiceLines || { rows: [], total: 0 };
  let h = '<h4 class="sk-group">Voice lines</h4><div class="ov-switch sk-vl-chips" role="group" aria-label="Show which voice lines">' +
    SK_VL_SHOWS.map(s => '<button class="ghost' + (skVL.show === s[0] ? ' ov-on' : '') + '" aria-pressed="' + (skVL.show === s[0]) + '" onclick="skVLShow(\'' + s[0] + '\')">' + s[1] + '</button>').join('') + '</div>';
  h += skVLNames(vl);
  h += '<div class="sk-scroll"><table class="sk-table sk-vl" style="' + skVLTableWidth(vl) + '"><colgroup><col class="sk-vl-when">' + skVLVoiceCol(vl.whoChars, 'sk-vl-who', 3, 1.05) + skVLVoiceCol(vl.voiceChars) + '<col class="sk-vl-n"><col class="sk-vl-s"><col class="sk-vl-s"><col class="sk-vl-s"><col class="sk-vl-s"><col class="sk-vl-how"><col class="sk-vl-res"><col class="sk-vl-fixc"></colgroup>' +
    '<tr><th>When</th><th>Who</th><th>Voice</th><th class="num">Words</th><th class="num">Waited in line</th><th class="num">First sound</th><th class="num">Made in</th><th class="num">Speech</th><th>How</th><th>Result</th><th class="sk-vl-fix" aria-label="Fix voice"></th></tr>';
  for (const r of vl.rows) {
    h += '<tr><td class="sk-nw">' + _escapeHtml(skFmtWhenSec(r.ts)) + '</td>' + skVLWho(r) + '<td class="sk-clip" title="' + _escapeHtml(r.voice || '') + '">' + (r.voice ? _escapeHtml(r.voice) : skDash(SK_DASH.off)) + '</td>' +
      '<td class="num">' + (r.words != null ? String(r.words) : skDash(SK_DASH.off)) + '</td>' + skVLNum(r.waited) + skVLNum(r.first) + skVLNum(r.made) + skVLNum(r.speech) +
      '<td class="sk-nw">' + _escapeHtml(r.how) + '</td><td class="sk-clip" title="' + _escapeHtml((r.result || {}).text || '') + '">' + skVLResult(r) + '</td>' +
      '<td class="sk-vl-fix">' + (typeof fvCell === 'function' ? fvCell(r) : '') + '</td></tr>';          // (Fix voice / Put back the old voice: fix_voice_ui.py)
  }
  if (!vl.rows.length) h += '<tr><td colspan="11" class="soft">' + SK_DASH.none + '</td></tr>';
  h += '</table></div>';
  const more = vl.total > vl.rows.length;
  return h + '<div class="ov-more sk-vl-more">' + (more ? '<a class="lm-link" role="button" tabindex="0" onclick="skVLMore()" onkeydown="if(event.key===\'Enter\'||event.key===\' \'){event.preventDefault();skVLMore();}">Show more</a> <span class="soft">(' +
    vl.rows.length + ' of ' + vl.total + ')</span>' : (vl.total ? '<span class="soft">Newest first, all ' + vl.total + ' shown.</span>' : '&nbsp;')) + '</div>';
}
function skVLShow(s) { skVL = { show: s, limit: SK_VL_STEP }; skLoadPage(); }          // (the table stays as it is until the new rows are here: nothing jumps)
function skVLMore() { skVL.limit += SK_VL_STEP; skLoadPage(); }
function skVoiceFigures(d) {
  const t = d.voiceTiles || {}, m = x => !x || x.value == null ? skDash(x && x.n > 0 && !x.enough ? 'Still learning (only ' + x.n + ' lines)' : SK_DASH.quiet) : skSecs(x.value);
  return '<div class="ov-tiles q">' + skFig('Lines played', t.lines ? t.played + ' of ' + t.lines : skDash(SK_DASH.quiet)) +
    skFig('Typical wait for the first sound', m(t.firstSound), 'The middle value of the lines played: for Streaming, until the first piece of sound; for Standard, until the whole line is ready.') +
    skFig('Typical time to make a line', m(t.made), 'The middle value of the lines played: how long the voice took to make each one.') +
    skFig('Not played (see below)', t.lines ? String(t.notPlayed) : skDash(SK_DASH.quiet), 'Lines SkyrimNet moved on from and lines that were not made. See the Voice lines below.') + '</div>';
}
function skPageStages(d) {
  const st = d.stages || [];
  if (!st.length || !st.some(s => s.seconds != null)) return '';
  const bar = st.filter(s => s.share != null).map(s => '<i class="' + (SK_STAGE_CLASS[s.id] || 'sk-s2') + '" style="width:' + (100 * s.share).toFixed(1) + '%" title="' + _escapeHtml(s.label + ' ' + skSecs(s.seconds)) + '"></i>').join('');
  const legend = st.map(s => '<tr title="' + _escapeHtml(s.hover) + '"><td><i class="sk-sw ' + (SK_STAGE_CLASS[s.id] || 'sk-s2') + '"></i>' + _escapeHtml(s.label) + '</td><td class="num">' + (s.seconds != null ? skSecs(s.seconds) : skDash(s.n > 0 ? 'Still learning (only ' + s.n + ' replies)' : SK_DASH.off)) +
    '</td><td class="num">' + (s.share != null ? Math.round(100 * s.share) + '%' : '') + '</td></tr>').join('');
  return '<h4 class="sk-group">Where the time goes</h4><div class="sk-bar">' + bar + '</div><table class="sk-table sk-legend">' + legend +
    (d.whole != null ? '<tr><td><b>Whole reply</b></td><td class="num"><b>' + skSecs(d.whole) + '</b></td><td></td></tr>' : '') + '</table>' +
    '<div class="sk-note">Typical times of the parts can differ a little from the typical of the whole, so the rows may not add up exactly.</div>';
}
function skPageLast(d) {
  if (!d.last.length) return '';
  const top = d.axisMax || 5;
  const bars = d.last.map(r => r.ok ? '<i style="height:' + Math.max(4, Math.min(100, Math.round(100 * r.s / top))) + '%" title="' + _escapeHtml(skSecs(r.s)) + '"></i>' : '<i class="sk-bad" style="height:100%" title="Failed"></i>').join('');
  return '<h4 class="sk-group">Recent replies</h4><div class="sk-spark">' + bars + '</div><div class="sk-axis"><span>0 s</span><span>' + top + ' s</span></div><div class="sk-note">Seconds, same scale for every model, older to newest.</div>';
}
function skPageTasks(d) {
  const e = d.entry, tasks = (((skOv || {}).v2 || {}).tasks || []), name = skPage.row.name, used = {};
  d.tasks.forEach(t => { used[t.job] = t; });
  const place = t => t.first === name ? 'First choice' : (t.backups.map(b => b.name).indexOf(name) >= 0 ? 'Backup ' + (t.backups.map(b => b.name).indexOf(name) + 1) : null);
  const rows = tasks.filter(t => place(t) || used[t.key]).map(t => ({ t, place: place(t), u: used[t.key] }));
  rows.forEach(x => { used[x.t.key] = null; });
  Object.keys(used).filter(k => used[k]).forEach(k => rows.push({ t: { key: k, task: skTaskName(k) }, place: null, u: used[k] }));
  rows.sort((a, b) => ((b.u && b.u.handled) || 0) - ((a.u && a.u.handled) || 0));
  if (!rows.length) return '';
  const show = skF.allTasks ? rows : rows.slice(0, 5);
  let h = '<h4 class="sk-group">Tasks handled</h4><table class="sk-table"><tr><th>Task</th><th>Its place in the order</th><th class="num">Handled</th><th class="num">Finished in</th></tr>';
  for (const x of show) h += '<tr><td class="sk-wrap"><a class="lm-link" data-key="' + _escapeHtml(x.t.key) + '" onclick="skOpenJob(this.dataset.key, \'model\')"><b>' + _escapeHtml(x.t.task) + '</b></a></td><td>' + (x.place ? _escapeHtml(x.place) + (x.u ? '' : ' <span class="soft">(not used)</span>') : '<span class="soft">Not in its order</span>') + '</td><td class="num">' +
    (x.u ? x.u.handled : skDash(SK_DASH.quiet)) + '</td><td class="num">' + (x.u && x.u.finished != null ? skSecs(x.u.finished) : skDash(SK_DASH.quiet)) + '</td></tr>';
  h += '</table>';
  if (rows.length > show.length) h += '<div class="ov-more"><a class="lm-link" onclick="skF.allTasks = true; skDrawPage()">Show all ' + rows.length + ' tasks</a></div>';
  return h;
}
function skPageExtras(d) {
  const x = d.extras, e = d.entry, line = (label, html) => '<div class="sk-extra"><span class="soft">' + _escapeHtml(label) + '</span> ' + html + '</div>';
  let h = '<h4 class="sk-group">Also here</h4>';
  h += line('Runs on', skMachineName(skPage.row.location || e.where || ''));
  h += line('First replies since start', x.cold ? String(x.cold) : 'none in this window');
  if (x.checked) h += line('Repaired or asked again', (x.repaired + x.askedAgain) + ' of ' + x.checked);
  if (x.promptN) h += line('Prompt size, typical / largest', Math.round(x.promptTypical).toLocaleString() + ' / ' + Math.round(x.promptLargest).toLocaleString() + ' tokens');
  if (x.tokensIn != null || x.tokensOut != null) h += line('Tokens used', 'in ' + (x.tokensIn != null ? Number(x.tokensIn).toLocaleString() : '-') + ', out ' + (x.tokensOut != null ? Number(x.tokensOut).toLocaleString() : '-'));
  if (x.cost && x.cost.n) h += line('Cost', _escapeHtml('Provider charged $' + (x.cost.amount < 0.01 ? x.cost.amount.toFixed(4) : x.cost.amount.toFixed(2)) + ' for some requests (' + x.cost.n + ' of ' + x.cost.of + ').'));
  if (x.busyAloneSeconds != null && x.busyOthersSeconds != null) h += line('Finished in', 'on its own ' + skSecs(x.busyAloneSeconds) + ', with other requests running ' + skSecs(x.busyOthersSeconds));
  if (skLocal) {
    h += line('Settings in use', _escapeHtml(skLocal.setupWords || ''));
    if (skLocal.state === 'ok') h += line('Tokens per second', Math.round(skLocal.tokensPerSecond) + ' (last ' + skLocal.requests + ' request' + (skLocal.requests === 1 ? '' : 's') + (skLocal.previous ? ', was ' + Math.round(skLocal.previous.tokensPerSecond) + ' before the last change' : '') + ')');
  }
  if (e.kind === 'decisions') h += '<div class="sk-extra"><a class="lm-link" onclick="showMainTab(\'decisions\')">Change the order in the Decisions page</a></div>';
  h += skLimitsBlock(d);
  return h;
}
function skAdjust() { skBack(); if (typeof toggleThresh === 'function' && $('threshPanel') && $('threshPanel').style.display !== 'block') toggleThresh(); }
function skDrawPage() {
  const box = $('skPage');
  if (!box || !skPage) return;
  const r = skPage.row;
  let h = '<a class="lm-link" role="button" tabindex="0" onclick="skBack()" onkeydown="if(event.key===\'Enter\'||event.key===\' \'){event.preventDefault();skBack();}">Back to models</a>';
  if (!skPageData) { box.innerHTML = h + '<div class="lm-muted">Reading...</div>'; return; }
  if (skPageData.empty) { box.innerHTML = h + '<div class="lm-muted">' + SK_DASH.quiet + '</div>'; return; }
  const d = skPageData, e = d.entry, m = e.measures;
  const status = r.word ? '<span class="sk-dot ' + skDotClass(r.level) + '"></span>' + _escapeHtml(r.word) : '';
  h += '<h3 class="sk-title">' + _escapeHtml(r.name) + '</h3><div class="sk-sub soft">' + _escapeHtml([e.provider, r.location, skTitle(e.kind)].filter((x, i, a) => x && a.indexOf(x) === i).join(', ')) + '</div>' +
    '<div class="sk-sub">' + (status ? status + ' - ' : '') + (e.kind === 'voice' ? 'Last line ' + _escapeHtml(skAgo(m.last_request && m.last_request.value, d.now) || '-')
      : 'Last request ' + _escapeHtml(skAgo(m.last_request && m.last_request.value, d.now) || '-') + ', last reply ' + _escapeHtml(skAgo(m.last_reply && m.last_reply.value, d.now) || '-')) + '</div>';
  if (e.kind === 'voice' && typeof qlLine === 'function') h += qlLine();          // "Why is it quiet?" (quiet_line_ui.py), under the voice's name, as on the Voice tab
  if (e.kind === 'voice' && d.voiceLines) { box.innerHTML = h + skVoiceFigures(d) + skPageVoiceLines(d) + skPageStages(d) + skPageLast(d) + skPageTasks(d) + skPageExtras(d); return; }          // (a voice: its own tiles and every line, 2026-12-03)
  box.innerHTML = h + skPageFigures(d) + skPageProblems(d) + skPageStages(d) + skPageLast(d) + skPageTasks(d) + skPageExtras(d);
}
// ---------------- The task page (part 5): the order as set, and what each choice did ----------------
let skJob = null, skJobData = null;
function skOpenJob(key, from) {
  skJob = { key, from: from || 'speeds' };
  skMach = null;
  skJobData = null;
  if (from === 'model') { for (const id of ['skPage']) if ($(id)) $(id).style.display = 'block'; }
  else { skScroll = window.scrollY || 0; skShowPage(true); }
  skDrawJob();
  skLoadJob();
  window.scrollTo(0, 0);
}
// From the Overview: switch to Speeds first, make sure the table's own data (the order, the names) is here, then open.
async function skOpenTask(key) {
  if (!skRec || !skOv) await skFetch();
  skOpenJob(key, 'overview');
}
async function skLoadJob() {
  if (!skJob) return;
  const want = skJob.key;
  try {
    const r = await fetch('/stats/job-page?job=' + encodeURIComponent(want) + '&window=' + encodeURIComponent(currentSpeedRange));
    if (!skJob || skJob.key !== want) return;
    skJobData = r.ok ? await r.json() : { empty: true };
  } catch (e) { return; }
  skDrawJob();
}
function skBackJob() {
  const from = skJob && skJob.from;
  skJob = null; skJobData = null;
  if (from === 'model' && skPage) { skDrawPage(); return; }
  if (from === 'overview') { skPage = null; skShowPage(false); skDraw(); showMainTab('overview'); return; }
  if (from === 'role') { skShowPage(false); skDraw(); if (typeof showSpeedsView === 'function') showSpeedsView('role'); window.scrollTo(0, skScroll); return; }
  skShowPage(false); skDraw();
  window.scrollTo(0, skScroll);
}
function skRoutingLink(key) { return '<a class="lm-link" data-key="' + _escapeHtml(key) + '" onclick="skToRouting(this.dataset.key)">Change the order in the Routing page</a>'; }
function skToRouting(key) { if (typeof fm !== 'undefined') { fm.view = 'advanced'; fm.sub = 'busy'; if (key) fm.task = key; } showMainTab('routing'); }          // (each service's waiting order is on Advanced > Busy and failing)
// The By task view's link to the task page. The task page lives in the By model view, which is hidden while By task shows (2026-12-03: the link opened a page nobody
// could see), so By model is shown first and Back returns to By task.
function skRoleLink(role) {
  const t = (((skOv || {}).v2 || {}).tasks || []).find(x => x.task === role || x.task === (ROLE_TAB_TEXT[role] || role));
  return t ? ' <a class="lm-link" data-key="' + _escapeHtml(t.key) + '" onclick="skOpenJobFromRole(this.dataset.key)">Open this task</a>' : '';
}
function skOpenJobFromRole(key) {
  if (typeof showSpeedsView === 'function') showSpeedsView('model');
  skOpenJob(key, 'role');
}
function skJobSteps(task, d) {
  const used = {}, rows = [];
  (d.services || []).forEach(s => { used[s.id] = s; });
  (task ? task.steps : []).forEach((st, i) => {
    const ss = (st.entryIds || []).map(id => used[id]).filter(Boolean);
    (st.entryIds || []).forEach(id => { delete used[id]; });
    const best = ss.sort((a, b) => b.attempts - a.attempts)[0] || null;
    rows.push({ order: i === 0 ? 'First choice' : 'Backup ' + i, name: st.name, level: st.level, s: best, answered: ss.reduce((n, s) => n + s.answered, 0), attempts: ss.reduce((n, s) => n + s.attempts, 0), ok: ss.reduce((n, s) => n + s.ok, 0) });
  });
  Object.keys(used).forEach(id => { const s = used[id]; rows.push({ order: 'Not in its order', name: skNameOfEntry(id), level: 'off', s, answered: s.answered, attempts: s.attempts, ok: s.ok }); });
  return rows;
}
function skDrawJob() {
  const box = $('skPage');
  if (!box || !skJob) return;
  const task = (((skOv || {}).v2 || {}).tasks || []).find(t => t.key === skJob.key) || null;
  const label = skJob.from === 'overview' || skJob.from === 'role' ? 'Back to tasks' : (skJob.from === 'model' ? 'Back to ' + (skPage ? skPage.row.name : 'models') : 'Back to models');
  let h = '<a class="lm-link" role="button" tabindex="0" onclick="skBackJob()" onkeydown="if(event.key===\'Enter\'||event.key===\' \'){event.preventDefault();skBackJob();}">' + _escapeHtml(label) + '</a>';
  h += '<h3 class="sk-title">' + _escapeHtml(task ? task.task : skTitle(skJob.key)) + '</h3>';
  if (task && !task.steps.length) h += mpWarn('No route set · Nothing is set up to answer this task.', { cls: 'lm-warn ov-warnline' });
  else if (task && task.unusable) h += mpWarn('All choices down · Every choice for this task is down right now.', { cls: 'lm-warn ov-warnline' });
  const d = skJobData;
  if (!d) { box.innerHTML = h + '<div class="lm-muted">Reading...</div>'; return; }
  if (d.empty) { box.innerHTML = h + '<div class="lm-muted">' + SK_DASH.quiet + '</div>'; return; }
  const s = d.summary;
  h += '<div class="ov-tiles q">' + skFig('Handled', String(s.handled)) + skFig('First choice worked', String(s.byFirstChoice)) + skFig('Backup stepped in', String(s.neededBackup)) + skFig('Failed for good', String(s.failed)) + '</div>';
  const t = s.typical, p = s.p90;
  h += '<div class="sk-note">Wait times include failed first attempts.' + (t && t.value != null ? ' Typical ' + skSecs(t.value) + (p && p.value != null ? ', 9 in 10 within ' + skSecs(p.value) : '') + '.' : '') + (s.partial ? ' <b>Some tries untimed</b> ' + s.partial + ' include an untimed try, so actual waits are slightly longer.' : '')          /* (a plain status, Gemini 2026-12-04) */ + '</div>';
  if (d.matchedByDefault) h += '<div class="sk-note">MultiProxy matched this task by its own reading, not by name.</div>';
  const rows = skJobSteps(task, d);
  if (rows.length) {
    h += '<h4 class="sk-group">First choice and backups</h4><table class="sk-table"><tr><th>Order</th><th>Name</th><th class="num">Answered</th><th class="num">Successes</th><th class="num">Finished in</th><th>Last reply</th></tr>';
    for (const r of rows) {
      const sv = r.s;
      h += '<tr><td class="sk-nw">' + _escapeHtml(r.order) + '</td><td class="sk-wrap"><span class="sk-dot ' + skDotClass(r.level) + '"></span><b>' + _escapeHtml(r.name) + '</b></td><td class="num">' + (sv ? r.answered : skDash(SK_DASH.quiet)) +
        '</td><td class="num">' + (r.attempts ? r.ok + ' of ' + r.attempts : skDash(SK_DASH.quiet)) + '</td><td class="num">' + (sv && sv.finished != null ? skSecs(sv.finished) : skDash(sv && sv.finishedN > 0 ? 'Still learning (only ' + sv.finishedN + ' replies)' : SK_DASH.quiet)) +
        '</td><td class="sk-nw">' + (sv && sv.lastReply != null ? _escapeHtml(skAgo(sv.lastReply, d.now)) : skDash(SK_DASH.quiet)) + '</td></tr>';
    }
    h += '</table>';
  }
  box.innerHTML = h + '<div class="sk-extra">' + skRoutingLink(skJob.key) + '</div>';
}
// ---------------- Adjust warnings: just this model, all models of its kind, or all models ----------------
let skLimScope = null;
function skKindWords(kind) { return 'All ' + String(kind || 'text') + ' models'; }
function skScopeLine(e) {
  const sc = (e.limits || {}).scope || 'all';
  return sc === 'model' ? 'Limits in force: just this model.' : sc === 'kind' ? 'Limits in force: ' + skKindWords(e.kind).toLowerCase() + '.' : 'Limits in force: all models.';
}
function skLimitsBlock(d) {
  const e = d.entry, lim = e.limits || {}, inForce = lim.scope || 'all', scope = skLimScope || (inForce === 'all' ? 'all' : inForce);
  const num = (id, v) => '<input type="number" min="0" step="0.1" id="' + id + '" value="' + (v == null ? '' : v) + '" class="sk-num"> s';
  let h = '<h4 class="sk-group">Adjust warnings</h4><div class="sk-extra"><span class="soft">' + _escapeHtml(skScopeLine(e)) + '</span>' +
    (inForce !== 'all' ? ' <a class="lm-link" onclick="skLimitsRemove(\'' + inForce + '\')">Use the broader limits again</a>' : '') + '</div>';
  h += '<div class="sk-extra"><label class="ov-fl"><select id="skLimScope" onchange="skLimScope = this.value; skDrawPage()">' +
    [['model', 'Just this model'], ['kind', skKindWords(e.kind)], ['all', 'All models']].map(o => '<option value="' + o[0] + '"' + (o[0] === scope ? ' selected' : '') + '>' + _escapeHtml(o[1]) + '</option>').join('') + '</select></label></div>';
  if (scope === 'all') return h + '<div class="sk-extra"><a class="lm-link" onclick="skAdjust()">Change warning limits</a></div>';
  const full = lim.full || {}, starts = lim.starts || {};
  h += '<table class="sk-table sk-limits"><tr><th></th><th>Quick under</th><th>Slow over</th></tr>' +
    '<tr><td>Finished in</td><td>' + num('skFg', full.good) + '</td><td>' + num('skFs', full.slow) + '</td></tr>' +
    '<tr><td>Waiting for response</td><td>' + num('skSg', starts.good) + '</td><td>' + num('skSs', starts.slow) + '</td></tr></table>' +
    '<div class="sk-extra"><button onclick="skLimitsSave(\'' + scope + '\')">Save</button> <span id="skLimMsg" class="soft"></span></div>';
  return h;
}
async function skLimitsSave(scope) {
  const g = id => { const v = parseFloat(($(id) || {}).value); return isNaN(v) ? null : v; };
  const pair = (a, b) => (g(a) == null && g(b) == null) ? null : { good: g(a), slow: g(b) };
  const e = skPageData.entry, key = scope === 'model' ? e.id : e.kind;
  try {
    const r = await fetch('/config/warning-limits', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ scope, id: key, full: pair('skFg', 'skFs'), starts: pair('skSg', 'skSs') }) });
    const data = await r.json();
    if (!r.ok) { if ($('skLimMsg')) $('skLimMsg').innerHTML = mpWarn(data.detail || "Couldn't save", { tag: 'span' }); return; }
    skLimScope = null;
    await skLoadPage();
    skFetch();
  } catch (x) { if ($('skLimMsg')) $('skLimMsg').innerHTML = mpWarn("Couldn't save", { tag: 'span' }); }
}
async function skLimitsRemove(scope) {
  const e = skPageData.entry;
  try { await fetch('/config/warning-limits', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ scope, id: scope === 'model' ? e.id : e.kind }) }); } catch (x) { return; }
  skLimScope = null;
  await skLoadPage();
  skFetch();
}
// ---------------- The machine page (part 6): what runs on it, what depends on it, and what covers those tasks if it is turned off ----------------
let skMach = null;
function skMachineOf(name) { return (((skOv || {}).v2 || {}).machines || []).find(x => x.name === name) || null; }
// A machine's name on a model page: a link to its page when it is one of the Overview's machines, plain words otherwise (a cloud service is not a machine).
function skMachineName(name) {
  return skMachineOf(name) ? '<a class="lm-link" onclick="skOpenMachine(decodeURIComponent(\'' + encodeURIComponent(name) + '\'), \'model\')">' + _escapeHtml(name) + '</a>' : _escapeHtml(name);
}
function skOpenMachine(name, from) {
  skJob = null; skJobData = null;
  skMach = { name, from: from || 'speeds' };
  if (from === 'model') { if ($('skPage')) $('skPage').style.display = 'block'; }
  else { skScroll = window.scrollY || 0; skShowPage(true); }
  skDrawMachine();
  window.scrollTo(0, 0);
}
// From the Overview: switch to Speeds first, make sure the Overview's own data is here, then open.
async function skOpenMachineFrom(name) {
  if (!skRec || !skOv) await skFetch();
  skOpenMachine(name, 'overview');
}
function skBackMachine() {
  const from = skMach && skMach.from;
  skMach = null;
  if (from === 'model' && skPage) { skDrawPage(); return; }
  if (from === 'overview') { skPage = null; skShowPage(false); skDraw(); showMainTab('overview'); return; }
  skShowPage(false); skDraw();
  window.scrollTo(0, skScroll);
}
// If the machine is turned off: a task nothing else can answer fails; otherwise the working choices that stand in, in their order.
function skIfOff(deps) {
  if (!deps.length) return '<span class="soft" title="' + _escapeHtml(SK_DASH.none) + '">-</span>';
  return deps.map(t => {
    return '<div>' + _escapeHtml((deps.length > 1 && t.covered.length ? t.task + ': ' : '') + skStepsIn(t.covered, t.task)) + '</div>';
  }).join('');
}
function skStepsIn(names, task) {
  if (!names.length) return task + ' will fail';
  return names.length === 1 ? names[0] + ' steps in' : names[0] + ' steps in, then ' + names.slice(1).join(', then ');
}
function skDrawMachine() {
  const box = $('skPage');
  if (!box || !skMach) return;
  const m = skMachineOf(skMach.name);
  const label = skMach.from === 'model' && skPage ? 'Back to ' + skPage.row.name : 'Back to machines';
  let h = '<a class="lm-link" role="button" tabindex="0" onclick="skBackMachine()" onkeydown="if(event.key===\'Enter\'||event.key===\' \'){event.preventDefault();skBackMachine();}">' + _escapeHtml(label) + '</a>';
  h += '<h3 class="sk-title">' + _escapeHtml(skMach.name) + '</h3>';
  if (!m) { box.innerHTML = h + '<div class="lm-muted">' + SK_DASH.none + '</div>'; return; }
  const dot = '<span class="sk-dot ' + skDotClass(m.level) + '"></span>';
  const bits = [dot + _escapeHtml(m.word || '')];
  if (m.checked) bits.push('checked ' + _escapeHtml(m.checked));
  if (m.gpu) bits.push(_escapeHtml(m.gpu));
  if (m.memory) bits.push(_escapeHtml(m.memory) + ' graphics memory in use (the whole machine, not one model)');
  h += '<div class="sk-sub">' + bits.join(' - ') + '</div>';
  if (m.here.length) {
    h += '<table class="sk-table"><tr><th>Running here</th><th>Kind</th><th>Status</th><th>Dependent tasks</th><th>If turned off:</th></tr>';
    const row = (r, child) => '<tr' + (child ? ' class="sk-childrow"' : '') + '><td class="sk-wrap' + (child ? ' sk-child' : '') + '"' + (child ? ' title="Models in use here"' : '') + '>' + (child ? _escapeHtml(r.name) : '<b>' + _escapeHtml(r.name) + '</b>') +
      '</td><td class="soft">' + _escapeHtml(r.kind) + '</td><td class="sk-nw"><span class="sk-dot ' + skDotClass(r.level) + '"></span>' + _escapeHtml(r.word) +
      '</td><td class="sk-wrap">' + (r.tasks.length ? r.tasks.map(t => _escapeHtml(t.task)).join(', ') : '<span class="soft" title="' + _escapeHtml(SK_DASH.none) + '">-</span>') + '</td><td class="sk-wrap">' + skIfOff(r.tasks) + '</td></tr>';
    for (const r of m.here) {
      h += row(r, false);
      for (const c of (r.children || [])) h += row(c, true);          // only the models in use here, indented under their service
    }
    h += '</table>';
  } else h += '<div class="lm-muted">' + SK_DASH.none + '</div>';
  for (const line of ((skOv || {}).cardLines || [])) if (mpWarnPlain(line).indexOf(skMach.name + "'s graphics card") >= 0) h += mpWarn(line, { cls: 'lm-warn ov-warnline' });          // (the line is "Lead-in · details", the device name a code chip)
  box.innerHTML = h;
}
"""
