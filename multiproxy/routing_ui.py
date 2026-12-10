"""The dashboard's "Routing" tab. The **Flow map** is routing_map_ui.py and the **Advanced** pages are routing_advanced_ui.py; this file is the tab itself, the notices above both
views and today's live view (shown on Advanced > Live activity). Until Routing 5.0 it was the whole page. Plain strings, spliced into multiproxy.py's page like the other tabs.
Everything that came from the server goes through esc() (defined by the Local models card's script, on the same page).
"""
import routing_advanced_ui
import routing_map_ui
import tab_desc_ui

ROUTING_TAB_HTML = """<div class="tab" id="tabRouting" onclick="showMainTab('routing')">Routing</div>"""

ROUTING_CSS = r"""
  /* Routing tab: the live view (rt-*); the op-* dots, the lm-* text styles and the card are reused */
  .rt-row { display:flex; align-items:center; gap:14px; flex-wrap:wrap }
  .rt-grow { flex:1; min-width:200px }
  .rt-note { color:var(--muted); font-size:0.82rem; margin:8px 0 0; line-height:1.5 }
  .rt-state { color:var(--muted); font-size:0.85rem; min-width:5.5em }
  .rt-pause { min-width:6.5em }
  .rt-pause.on, .rt-pause.on:hover { border-color:var(--accent); color:var(--text); background:color-mix(in srgb, var(--accent) 14%, transparent) }
  .rt-live-box { background:var(--bg); border:1px solid var(--line); border-radius:8px; padding:10px 12px; max-height:340px; overflow:auto; font-family:ui-monospace,Consolas,monospace; font-size:0.76rem; line-height:1.7; user-select:text }
  .rt-live-box .rt-think { color:var(--muted); white-space:pre-wrap; margin:2px 0 6px 14px; border-left:2px solid var(--line); padding-left:8px }
  .rt-live-box .rt-bad { color:var(--err) }
"""

ROUTING_PANE_HTML = """
  <div id="paneRouting" style="display:none">
""" + tab_desc_ui.html("routing") + routing_map_ui.SWITCH_HTML + routing_map_ui.MAP_HTML + routing_advanced_ui.HTML + """  </div>
"""

ROUTING_JS = r"""// ---------------- Routing tab ----------------
// ---- Live (step 6): requests and thinking as they happen. Streamed only while its page is on screen; nothing is saved anywhere ----
const RT_LIVE_TITLE = 'Live activity', RT_LIVE_ON = 'Live', RT_LIVE_PAUSED = 'Paused', RT_LIVE_CLEAR = 'Clear';
const RT_LIVE_OPEN_NOTE = '"Thinking" shows a model\'s reasoning as it is written, for the models that share it. Nothing is saved.';
const RT_LIVE_EMPTY = 'Waiting for the next request…';
const RT_LIVE_COLORS = ['#e8a838', '#7cefab', '#22b8cf', '#c792ea', '#ff8a80', '#82aaff', '#f2d16b', '#5eead4'];
const rtLiveCleared = new Set();          // request lines the player cleared: a page that reconnects is sent them again
let rtLiveMode = 'both', rtLivePaused = false, rtLiveSrc = null, rtLiveItems = [], rtLivePending = [], rtLiveDirty = false;
function rtLiveColor(key) { let h = 0; for (const c of String(key || '')) h = (h * 31 + c.charCodeAt(0)) >>> 0; return RT_LIVE_COLORS[h % RT_LIVE_COLORS.length]; }
function rtLiveShouldStream() { const pane = document.getElementById('paneRouting'); return !!pane && pane.style.display !== 'none' && (typeof fm === 'undefined' || (fm.view === 'advanced' && fm.sub === 'live')) && !document.hidden; }
function rtLiveSync() {
  const want = rtLiveShouldStream();
  if (want && !rtLiveSrc && typeof EventSource !== 'undefined') {
    try {
      rtLiveSrc = new EventSource('/live/stream?thinking=' + (rtLiveMode === 'req' ? 0 : 1));
      rtLiveSrc.onmessage = ev => { try { rtLiveTake(JSON.parse(ev.data)); } catch (e) {} };
    } catch (e) { rtLiveSrc = null; }
  } else if (!want && rtLiveSrc) { rtLiveSrc.close(); rtLiveSrc = null; }
}
function rtLiveTake(ev) {
  if (!ev || (ev.k !== 'req' && ev.k !== 'think')) return;
  if (rtLivePaused) { rtLivePending.push(ev); if (rtLivePending.length > 300) rtLivePending.shift(); return; }
  rtLivePut(ev);
  rtLiveDraw();
}
function rtLiveId(ev) { return JSON.stringify([ev.id, ev.t, ev.ai, ev.detail]); }
function rtLivePut(ev) {
  if (ev.k === 'req' && rtLiveCleared.has(rtLiveId(ev))) return;
  if (ev.k === 'think') {
    const last = rtLiveItems.slice().reverse().find(x => x.k === 'think' && x.id === ev.id);
    if (last) last.text = (last.text + ev.text).slice(-4000); else rtLiveItems.push({ k: 'think', id: ev.id, job: ev.job, text: ev.text.slice(-4000) });
  } else if (!rtLiveItems.some(x => x.k === 'req' && x.id === ev.id && x.t === ev.t && x.ai === ev.ai && x.detail === ev.detail)) rtLiveItems.push(ev);   // a page that reconnects is sent the recent lines again
  if (rtLiveItems.length > 200) rtLiveItems.splice(0, rtLiveItems.length - 200);
}
function rtLiveLine(ev) {
  const col = rtLiveColor(ev.jobKey);
  return '<div' + (ev.failed ? ' class="rt-bad"' : '') + '><span style="color:' + col + '">' + esc(ev.job) + '</span> → ' + (ev.handover ? esc(ev.handover) : '') + esc(ev.ai) + (ev.answered ? ' answered' : '') +
    (ev.detail ? ' · ' + esc(ev.detail) : '') + ' <span class="lm-muted">' + esc(ev.t) + '</span></div>';
}
function rtLiveHtmlRows() {
  const rows = rtLiveItems.filter(x => rtLiveMode === 'both' || (rtLiveMode === 'req' && x.k === 'req') || (rtLiveMode === 'think' && x.k === 'think'));
  if (!rows.length) return '<div class="lm-muted">' + esc(RT_LIVE_EMPTY) + '</div>';
  return rows.map(x => x.k === 'req' ? rtLiveLine(x) : '<div><span style="color:' + rtLiveColor(x.job) + '">' + esc(x.job) + '</span> <span class="lm-muted">is thinking</span></div><div class="rt-think">' + esc(x.text) + '</div>').join('');
}
function rtLiveDraw() {
  const box = document.getElementById('rtLiveBox');
  if (!box) return;
  try { const sel = window.getSelection(); if (sel && !sel.isCollapsed && box.contains(sel.anchorNode)) { rtLiveDirty = true; return; } } catch (e) {}   // text being selected to copy stays put
  const atEnd = box.scrollHeight - box.scrollTop - box.clientHeight < 30;
  box.innerHTML = rtLiveHtmlRows();
  rtLiveDirty = false;
  if (atEnd) box.scrollTop = box.scrollHeight;
}
function rtLiveRender() {
  const el = document.getElementById('rtLive');
  if (!el) return;
  const seg = [['req', 'Requests'], ['think', 'Thinking'], ['both', 'Both']].map(m => '<button type="button" aria-pressed="' + (rtLiveMode === m[0]) + '" onclick="rtLiveSetMode(\'' + m[0] + '\')">' + m[1] + '</button>').join('');
  el.innerHTML = '<div class="fm-card"><div class="fm-head"><span class="fm-grp"><span class="fm-ct">' + esc(RT_LIVE_TITLE) + '</span><span class="rt-state" role="status"><span class="fm-dot ' + (rtLivePaused ? 'amber' : 'green') + '"></span>' + esc(rtLivePaused ? RT_LIVE_PAUSED : RT_LIVE_ON) + '</span></span>' +
    '<span class="fm-grp"><span class="fm-seg" role="group" aria-label="Show">' + seg + '</span><button type="button" class="ghost rt-pause' + (rtLivePaused ? ' on' : '') + '" onclick="rtLivePause()">' + (rtLivePaused ? 'Resume' : 'Pause') + '</button>' +
    '<button type="button" class="ghost" onclick="rtLiveClear()">' + esc(RT_LIVE_CLEAR) + '</button></span></div>' +
    '<div class="fa-text"><div class="rt-live-box" id="rtLiveBox" aria-live="off">' + rtLiveHtmlRows() + '</div><div class="rt-note" style="margin-top:10px">' + esc(RT_LIVE_OPEN_NOTE) + '</div></div></div>';
  const box = document.getElementById('rtLiveBox');
  if (box) box.scrollTop = box.scrollHeight;
}
function rtLiveClear() {
  for (const x of rtLiveItems.concat(rtLivePending)) if (x.k === 'req') rtLiveCleared.add(rtLiveId(x));
  rtLiveItems = []; rtLivePending = []; rtLiveDirty = false;
  rtLiveRender();
}
function rtLiveSetMode(m) {
  const reopen = (m === 'req') !== (rtLiveMode === 'req');
  rtLiveMode = m;
  if (reopen && rtLiveSrc) { rtLiveSrc.close(); rtLiveSrc = null; rtLiveItems = []; }
  rtLiveRender();
  rtLiveSync();
}
function rtLivePause() {
  rtLivePaused = !rtLivePaused;
  if (!rtLivePaused) { rtLivePending.forEach(rtLivePut); rtLivePending = []; }
  rtLiveRender();
}
setInterval(() => { rtLiveSync(); if (rtLiveDirty) rtLiveDraw(); }, 1500);
try { document.addEventListener('visibilitychange', rtLiveSync); } catch (e) {}

function rtOpened() {
  try { history.replaceState(null, '', '#routing'); } catch (e) {}
  if (typeof fmShow === 'function') fmShow(fm.view);
}
function rtClosed() {
  if (typeof fmClosed === 'function') fmClosed();
  setTimeout(rtLiveSync, 0);
  try { if (location.hash === '#routing') history.replaceState(null, '', location.pathname + location.search); } catch (e) {}
}
function rtAndList(l) { return l.length < 3 ? l.join(' and ') : l.slice(0, -1).join(', ') + ', and ' + l[l.length - 1]; }
// ---- the flag: SkyrimNet is on the MultiProxy preset while Quick Switch was never set up (preset_flag.py; the words come from there) ----
function rtBold(t) { return esc(t).replace(/\*\*(.+?)\*\*/g, '<b>$1</b>'); }
function rtPresetFlag(src) {
  const f = src && src.presetFlag;
  if (!f) return '';
  const steps = f.steps.map((t, n) => (n === 0 ? '<a class="lm-link" onclick="rtSetUpQs()">' + esc(f.setUp) + '</a>.' : rtBold(t)));
  const folder = f.folder ? '<div class="vc-url" style="margin:6px 0 0"><span>' + esc(f.folder) + '</span><button class="vc-copyi" title="' + esc(f.copy) + '" aria-label="' + esc(f.copy) + '" onclick="rtCopyText(this)">' + VC_COPY_SVG + '</button>' +
    '<button class="ghost" onclick="rtOpenPresets()">' + esc(f.openFolder) + '</button></div>' : '';
  return '<div id="rtPresetFlag" style="margin:0 0 12px">' + mpWarn(f.line, { cls: 'lm-warn' }) + '<div style="margin-top:6px"><b>' + esc(f.title) + '</b></div>' + mpSteps(steps, { style: 'margin:8px 0 4px' }) + folder + '</div>';
}
function rtSetUpQs() { if (typeof wcOpen === 'function') wcOpen('again'); }
function rtCopyText(btn) { const v = ((btn.parentNode || {}).firstChild || {}).textContent || ''; try { navigator.clipboard.writeText(v); } catch (e) {} const o = btn.innerHTML; btn.textContent = 'Copied'; setTimeout(() => { btn.innerHTML = o; }, 1200); }
async function rtOpenPresets() { try { await lmPost('/config/settings/open-folder', { what: 'presets' }); } catch (e) { fm.error = e.message; fmRender(); } }
// ---- the one-time notice: the two rules that are gone (and the line when the 4.x settings could not be updated) ----
const RT_RULES_GONE = 'Routing modes retired · \u201cFree ones first\u201d and \u201cCheapest first\u201d are gone; those tasks now use Primary, then backups. Check the order for: ';          // (Gemini, 2026-12-04; the task names and a full stop follow)
const RT_RULES_OK = 'Got it';
let rtTopSrc = null;                                                // the latest answer that says what the lines at the top of the tab hold
function rtRulesNotice(src) {
  let h = '';
  const failed = src && src.moveLine, n = src && src.rulesNotice;
  if (failed) h += '<div class="lm-warn" style="margin:0 0 12px">' + mpWarnBody(failed) + '</div>';
  if (n) h += '<div id="rtRulesNotice" style="margin:0 0 12px"><div class="lm-warn">' + mpWarnBody(RT_RULES_GONE + rtAndList(n.names) + '.') + '</div>' +
    '<div style="margin-top:6px"><button type="button" class="ghost" onclick="rtRulesSeen()">' + esc(RT_RULES_OK) + '</button></div></div>';
  return h;
}
function rtTopDraw(src) {                                           // above the Flow map | Advanced switch, so it is seen whichever is open
  if (src) rtTopSrc = src;
  const el = document.getElementById('rtTop');
  if (!el) return;
  const h = rtRulesNotice(rtTopSrc) + rtPresetFlag(rtTopSrc);
  if (el._h !== h) { el._h = h; el.innerHTML = h; }
}
async function rtRulesSeen() {
  const n = rtTopSrc && rtTopSrc.rulesNotice;
  if (!n) return;
  try { await lmPost('/config/routing/rules-notice', { keys: n.keys }); await fmLoad(true); }
  catch (e) { fm.error = e.message; fmRender(); }
}
// (the map's "Test this flow" says this while it runs)
const RT_TEST_BUSY = 'Testing… a model that isn\'t loaded yet can take a few minutes.';
function rtFromHash() { if (location.hash === '#routing') showMainTab('routing'); }
window.addEventListener('hashchange', rtFromHash);
window.addEventListener('load', rtFromHash);
"""
