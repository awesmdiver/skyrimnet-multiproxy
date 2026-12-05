"""The Speeds tab's Characters view (2026-12-04, the 5.0 voice features): who talked, the busiest moments and where the AI went, for the current playthrough.

One more switch beside By model, By task, Tokens and Failures. It has its own period switch (Last hour | Today | This playthrough), so the shared window switch is hidden (its
space kept) while it shows, and **Clear** sits apart and asks once ("Clear counts?" with Clear and Keep, in the same reserved spot, so nothing moves). The data is
`GET /stats/characters?period=` (characters.CharacterCounts.page: counts kept as things arrive, never re-read from history); Clear is `POST /config/characters/clear` (this page's
counts for the current playthrough only). Design: design/mockup-skyrimnet-api-voice-features.html, Revision 4; the words are design/gemini-voice-features-words-rev4.md.
The Pin column: **Pin** on a character row pins them in Ready voices through the Voice tab's own route (`POST /config/voice/ready/pin`, ready_voices_wiring.py; the same
store, playthroughs.Playthroughs.pin). A row already pinned (by the player, or a companion Ready voices keeps) says "Pinned" instead (`pinned` on each row, from
`/stats/characters`). No Pin for You or Narrator (`canPin` false). The column has a fixed width, so nothing moves when a row changes.
"""

CHARACTERS_HTML = """
      <div id="speedsCharactersView" style="display:none">
        <div id="chBody"></div>
      </div>
"""

CHARACTERS_CSS = r"""
  /* Speeds: the Characters view (ch-* classes) */
  .ch-head { display:flex; align-items:flex-start; gap:12px 16px; flex-wrap:wrap; margin:0 0 12px }
  .ch-head .ch-tt { flex:1; min-width:14rem }
  .ch-title { margin:0; font-size:1.15rem }
  .ch-sub { margin:2px 0 0; color:var(--muted); font-size:0.85rem }
  .ch-period { display:flex; gap:2px; background:var(--bg); border:1px solid var(--line); border-radius:8px; padding:3px }
  .ch-clear { display:flex; justify-content:flex-end; align-items:center; gap:8px; min-width:15rem; min-height:2.1rem; margin-left:24px }
  .ch-clear .ch-ask { color:var(--text); font-size:0.85rem; white-space:nowrap }
  .ch-spark { display:flex; align-items:flex-end; gap:2px; height:64px; border-bottom:1px solid var(--line2, var(--line)); margin-top:4px }
  .ch-spark i { display:block; flex:1 1 0; min-width:2px; max-width:22px; background:var(--muted); opacity:0.65; border-radius:1px 1px 0 0 }
  .ch-spark i.ch-peak { background:var(--accent); opacity:1 }
  .ch-axis { display:flex; justify-content:space-between; color:var(--muted); font-size:0.74rem; margin-top:2px }
  .ch-note { color:var(--muted); font-size:0.82rem; line-height:1.45; min-height:1.45em; margin:6px 0 0 }
  .ch-none { color:var(--muted); font-size:0.85rem; padding:12px 16px }
  .ch-body { padding:10px 16px 14px }
  .sk-table.ch-who { table-layout:fixed }
  .ch-who col.ch-c-name { width:auto } .ch-who col.ch-c-n { width:9.5rem } .ch-who col.ch-c-place { width:30% } .ch-who col.ch-c-pin { width:6rem }
  .ch-who td.ch-pin { text-align:right; white-space:nowrap } .ch-who td.ch-pin .soft { color:var(--muted); font-size:0.82rem }
  .ch-who td.ch-clip { white-space:nowrap; overflow:hidden; text-overflow:ellipsis }
  .ch-jobs col.ch-c-job { width:12rem } .ch-jobs col.ch-c-req { width:13rem }
  .ch-bar { height:10px; border-radius:5px; background:color-mix(in srgb, var(--text) 6%, transparent); overflow:hidden; margin-top:4px }
  .ch-bar i { display:block; height:100%; background:var(--accent) }
"""

CHARACTERS_JS = r"""
// ---------------- Speeds: the Characters view (2026-12-04) ----------------
const CH_WORDS = {
  title: 'Characters', sub: 'Who talked, and how much of the AI they used.',
  periods: [['hour', 'Last hour'], ['today', 'Today'], ['playthrough', 'This playthrough']],
  clear: 'Clear', clearTip: 'Clears the names and counts on this page', ask: 'Clear counts?', keep: 'Keep',
  busiest: 'Busiest moments', who: 'Who talked', jobs: 'Where the AI went',
  cols: ['Who', 'Lines in game', 'Voiced by MultiProxy', 'AI replies', 'Most heard in'],
  pin: 'Pin', pinned: 'Pinned', pinTip: name => 'Keep ' + name + "'s voice ready (Ready voices)",
  voicedTip: 'Lines MultiProxy voiced. Can be lower than Lines in game if you or the game voiced some.',
  jobCols: ['Job', 'Requests through MultiProxy'],
  jobsNote: "Only what SkyrimNet sends to MultiProxy. Anything sent straight to another service isn't counted.",
  now: 'Now', lines: n => n === 1 ? '1 line' : n + ' lines',
  chart: (when, place, n) => 'Lines per minute. Busiest: ' + when + (place ? ' · ' + place : '') + ' (' + (n === 1 ? '1 line' : n + ' lines') + ').',
  noLines: 'No lines yet in this time.', noWho: 'No one has talked yet in this time.', noJobs: 'No requests yet in this time.',
  loading: 'Reading the counts...', loadFail: "Couldn't load counts · MultiProxy couldn't read the counts."
};
let chOn = false, chData = null, chErr = false, chSeq = 0, chAsking = false, chTimer = null;
let chPeriod = (function () { try { const p = localStorage.getItem('speeds.charactersPeriod'); return ['hour', 'today', 'playthrough'].indexOf(p) >= 0 ? p : 'hour'; } catch (e) { return 'hour'; } })();
function chOpen() {                                               // the Characters view was chosen
  chOn = true; chAsking = false; chLoad();
  if (!chTimer) chTimer = setInterval(() => { if (chOn && !document.hidden) chLoad(true); }, 15000);
}
function skOpenCharacters(win) {                              // from the Overview's Chattiest character tile: the Characters view, in the window the Overview shows
  if (win === 'hour' || win === 'today') chPeriod = win;
  if (typeof showSpeedsView === 'function') showSpeedsView('characters');
}
function chClose() { chOn = false; chAsking = false; if (chTimer) { clearInterval(chTimer); chTimer = null; } }
function chSetPeriod(p) { chPeriod = p; try { localStorage.setItem('speeds.charactersPeriod', p); } catch (e) {} chLoad(); }
async function chLoad(quiet) {
  const seq = ++chSeq;
  if (!quiet) { chErr = false; if (!chData || chData.period !== chPeriod) chData = null; chDraw(); }
  try {
    const r = await fetch('/stats/characters?period=' + encodeURIComponent(chPeriod));
    if (!r.ok) throw new Error('characters');
    const d = await r.json();
    if (seq !== chSeq) return;
    chData = d; chErr = false;
  } catch (e) { if (seq !== chSeq) return; if (!quiet) chErr = true; }
  chDraw();
}
function chAsk(on) { chAsking = !!on; chDraw(); }
let chPinning = '';
async function chPin(name) {                                      // Pin: the Voice tab's own pin route and store (Ready voices)
  if (chPinning) return;
  chPinning = name; chDraw();
  try {
    const v = await lmPost('/config/voice/ready/pin', { name: name });
    if (typeof rvState !== 'undefined' && v && typeof rvDraw === 'function') { rvState = v; rvDraw(); }       // the Voice tab's card shows the pin at once
  } catch (e) {}
  chPinning = '';
  chLoad(true);
}
async function chClearNow() {
  chAsking = false;
  try { await fetch('/config/characters/clear', { method: 'POST' }); } catch (e) {}
  chLoad();
}
function chSameDay(a, b) { const x = new Date(a * 1000), y = new Date(b * 1000); return x.toDateString() === y.toDateString(); }
function chWhen(ts, now) {
  const d = new Date(ts * 1000), t = d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
  return now && !chSameDay(ts, now) ? d.toLocaleDateString([], { month: 'short', day: 'numeric' }) + ', ' + t : t;
}
function chNum(v) { return v == null ? '<td class="num"><span class="soft">-</span></td>' : '<td class="num">' + v + '</td>'; }
function chChart(d) {
  const W = CH_WORDS, bars = d.bars || [];
  const max = Math.max(1, ...bars.map(b => b.n || 0));
  const peak = d.busiest ? bars.findIndex(b => b.n === d.busiest.n && b.minute === d.busiest.minute) : -1;
  const spark = '<div class="ch-spark" role="img" aria-label="' + esc(W.busiest) + '">' + bars.map((b, i) => {
    const h = b.n ? Math.max(3, Math.round(100 * b.n / max)) : 0;
    const tip = b.n ? chWhen(b.minute, d.now) + ' · ' + W.lines(b.n) + (b.place ? ' · ' + b.place : '') : '';
    return '<i' + (i === peak ? ' class="ch-peak"' : '') + ' style="height:' + h + '%"' + (tip ? ' title="' + esc(tip) + '"' : '') + '></i>';
  }).join('') + '</div>';
  let axis = '';
  if (bars.length) {
    const first = chWhen(bars[0].at, d.now), mid = bars.length > 2 ? chWhen(bars[Math.floor(bars.length / 2)].at, d.now) : '';
    axis = '<div class="ch-axis"><span>' + esc(first) + '</span><span>' + esc(mid) + '</span><span>' + esc(d.period === 'playthrough' ? chWhen(bars[bars.length - 1].at, d.now) : W.now) + '</span></div>';
  }
  const note = d.busiest ? W.chart(chWhen(d.busiest.minute, d.now), d.busiest.place, d.busiest.n) : W.noLines;
  return spark + axis + '<div class="ch-note">' + esc(note) + '</div>';
}
function chWho(d) {
  const W = CH_WORDS;
  if (!(d.people || []).length) return '<div class="ch-none">' + esc(W.noWho) + '</div>';
  const head = '<tr><th>' + esc(W.cols[0]) + '</th><th class="num">' + esc(W.cols[1]) + '</th><th class="num" title="' + esc(W.voicedTip) + '">' + esc(W.cols[2]) + ' ⓘ</th><th class="num">' +
    esc(W.cols[3]) + '</th><th>' + esc(W.cols[4]) + '</th><th></th></tr>';
  const pinCell = p => '<td class="ch-pin">' + (!p.canPin ? '' : p.pinned ? '<span class="soft">' + esc(W.pinned) + '</span>'
    : '<button type="button" class="ghost" title="' + esc(W.pinTip(p.name)) + '"' + (chPinning ? ' disabled' : '') + ' onclick="chPin(\'' + mpJsq(p.name) + '\')">' + esc(W.pin) + '</button>') + '</td>';
  const rows = d.people.map(p => '<tr><td class="ch-clip" title="' + esc(p.name) + '">' + esc(p.name) + '</td>' + chNum(p.game) + chNum(p.voiced) + chNum(p.replies) +
    '<td class="ch-clip" title="' + esc(p.place || '') + '">' + (p.place ? esc(p.place) : '<span class="soft">-</span>') + '</td>' + pinCell(p) + '</tr>').join('');
  return '<table class="sk-table ch-who"><colgroup><col class="ch-c-name"><col class="ch-c-n"><col class="ch-c-n"><col class="ch-c-n"><col class="ch-c-place"><col class="ch-c-pin"></colgroup>' + head + rows + '</table>';
}
function chJobs(d) {
  const W = CH_WORDS, jobs = d.jobs || [];
  let body;
  if (!jobs.length) body = '<div class="ch-none">' + esc(W.noJobs) + '</div>';
  else {
    const total = jobs.reduce((a, j) => a + j.n, 0) || 1;
    body = '<table class="sk-table ch-jobs"><colgroup><col class="ch-c-job"><col class="ch-c-req"><col></colgroup><tr><th>' + esc(W.jobCols[0]) + '</th><th class="num">' + esc(W.jobCols[1]) + '</th><th></th></tr>' +
      jobs.map(j => '<tr><td>' + esc(j.job) + '</td><td class="num">' + j.n + '</td><td><div class="ch-bar"><i style="width:' + Math.max(1, Math.round(100 * j.n / total)) + '%"></i></div></td></tr>').join('') + '</table>';
  }
  return body + '<div class="ch-note" style="padding:0 16px 12px">' + esc(W.jobsNote) + '</div>';
}
function chCard(title, html, pad) { return '<div class="sk-card"><div class="sk-ch"><span class="sk-ct">' + esc(title) + '</span></div>' + (pad ? '<div class="ch-body">' + html + '</div>' : html) + '</div>'; }
function chDraw() {
  const box = document.getElementById('chBody');
  if (!box) return;
  const W = CH_WORDS;
  const period = '<div class="ch-period">' + W.periods.map(p => '<span class="range-opt' + (p[0] === chPeriod ? ' active' : '') + '" role="button" tabindex="0" onclick="chSetPeriod(\'' + p[0] + '\')" onkeydown="if(event.key===\'Enter\'||event.key===\' \'){event.preventDefault();chSetPeriod(\'' + p[0] + '\');}">' + esc(p[1]) + '</span>').join('') + '</div>';
  const clear = '<div class="ch-clear">' + (chAsking
    ? '<span class="ch-ask">' + esc(W.ask) + '</span><button type="button" class="ghost" onclick="chClearNow()">' + esc(W.clear) + '</button><button type="button" class="ghost" onclick="chAsk(false)">' + esc(W.keep) + '</button>'
    : '<button type="button" class="ghost" title="' + esc(W.clearTip) + '" onclick="chAsk(true)">' + esc(W.clear) + '</button>') + '</div>';
  let h = '<div class="ch-head"><div class="ch-tt"><h3 class="ch-title">' + esc(W.title) + '</h3><p class="ch-sub">' + esc(W.sub) + '</p></div>' + period + clear + '</div>';
  if (chErr) h += mpWarn(W.loadFail, { err: true, cls: 'ch-none' });
  else if (!chData) h += '<div class="ch-none">' + esc(W.loading) + '</div>';
  else h += chCard(W.busiest, chChart(chData), true) + chCard(W.who, chWho(chData)) + chCard(W.jobs, chJobs(chData));
  box.innerHTML = h;
}
"""
