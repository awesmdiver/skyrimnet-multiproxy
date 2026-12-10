"""The dashboard's Settings page behind a cog (2026-10-01), built to design/installer-and-tray-mockup.html, section 3.

A cog at the right end of the tab line (not a tab in the row) opens it; `#settings` is its deep link. Plain strings in their own
file, spliced into multiproxy.py's page, so none of the CSS/JS needs doubled braces. The page is drawn by `settings_ui.JS` from
`GET /config/settings`; everything that came from the server goes through esc() (defined by the Local models card's script).
The "I make QOL mods to make things easier." section (moved here from the Help tab) is built by help_ui._more_html().
"""
import json

import modpacer_link_ui
import skyrimnet_finder
import tab_desc_ui

# The new-version notice (2026-11-21): a plain link, drawn only while a newer version is known (settings_ui.JS: tuSet). It sits at the right end of the tagline, above the cog,
# out of the page's flow: it takes no room from the tabs and nothing moves when it comes or goes (2026-12-08).
UPDATE_HTML = """<a class="tab-update" id="tabUpdate" hidden target="_blank" rel="noopener noreferrer"></a>"""
COG_HTML = """<div class="tab-cog" id="tabCog" onclick="openSettings()" title="Settings" role="button" aria-label="Settings">&#9881;</div>"""

CSS = r"""
  /* Settings page (2026-10-01) -- st-* classes */
  .tabs { align-items:flex-end; container-type:inline-size }
  /* A tab name is always one line (2026-11-28). When the tabs do not fit, first the gaps and padding tighten; if that is still not enough the row scrolls sideways inside itself (the active tab
     kept in view); the cog stays at the right, outside the scrolling row. The row's scrollbar is the sign that there are more tabs, so it is never hidden. */
  .tab-row { display:flex; align-items:flex-end; gap:4px; flex:1 1 auto; min-width:0; overflow-x:auto; overflow-y:hidden; scrollbar-width:thin; scrollbar-color:var(--line2) transparent }
  .tab-row .tab { white-space:nowrap; flex:none }
  @container (max-width:1240px) { .tab-row { gap:2px } .tab-row .tab { padding-left:9px; padding-right:9px } }
  @container (max-width:1060px) { .tab-row { gap:0 } .tab-row .tab { padding-left:6px; padding-right:6px; font-size:0.84rem } }
  .tab-cog { margin-left:auto; padding:6px 12px; font-size:1.15rem; color:var(--muted); border-bottom:2px solid transparent; cursor:pointer; line-height:1.2 }
  /* The new-version link (both kinds): on the tagline's own line, so the tab line is the same with or without it. */
  .subtitle { container-type:inline-size }
  .tab-update { position:absolute; right:0; bottom:14px; font-size:0.85rem; color:var(--accent-text); white-space:nowrap; text-decoration:none; cursor:pointer; scroll-margin-top:calc(0px - var(--pin-h, 0px)) }
  .tab-update:hover { text-decoration:underline }
  .tab-update[hidden] { display:none }
  @container (max-width:650px) { .tab-update:not([hidden]) { position:static; display:block } }          /* too narrow to share the line: under the tagline, not over it */
  .tab-cog:hover { color:var(--text) }
  .tab-cog.active { color:var(--accent-text); border-color:var(--accent) }
  .st h2 { font-size:1.15rem; margin:0 0 4px }
  .st h3.st-sec { font-size:0.9rem; margin:22px 0 6px; color:var(--accent-text) }
  .st-toggle { display:flex; gap:12px; align-items:flex-start; margin:12px 0; font-size:0.88rem }
  .st-toggle.off-disabled { opacity:0.75 }
  .st-toggle .lm-muted { max-width:none }
  .st-swap { display:grid; grid-template-columns:minmax(0,1fr) } .st-swap > * { grid-area:1/1 }
  .st-swap.st-said > span { visibility:hidden }          /* (not `warn`: the page's own .warn fills a box with the warning colour, which hid the words) */
  .st-swap > .mp-wl { height:0; overflow:visible; line-height:inherit }
  .st-field { margin:10px 0 }
  .st-field label { display:block; font-size:0.78rem; color:var(--muted); margin-bottom:3px }
  .st-row { display:flex; gap:8px; align-items:center; flex-wrap:wrap; max-width:640px }
  .st-row input[type=text] { flex:1; min-width:200px }
  .st-hint { color:var(--muted); font-size:0.8rem; margin-top:4px }
  .st-err { color:var(--err); font-size:0.82rem; margin-top:4px }
  .st-ok { color:var(--ok); font-size:0.82rem; margin-top:4px }
  .st-about { font-size:0.88rem }
  .st-about .st-hint { display:inline; margin:0 0 0 4px }
  .st-dot { display:inline-block; width:9px; height:9px; border-radius:50%; margin-right:8px; background:var(--muted) }
  .st-dot.on { background:var(--ok) }
  .st-seg { display:inline-flex; border:1px solid var(--line); border-radius:6px; overflow:hidden }
  .st-seg button { border:0; border-radius:0; background:var(--bg); color:var(--muted); padding:7px 16px; cursor:pointer; font-size:0.85rem }
  .st-seg button + button { border-left:1px solid var(--line) }
  .st-seg button.on { background:var(--accent); color:var(--on-accent); font-weight:600 }
  .st-conn + .mp-steps { margin-top:14px }
  .st-adv { margin:14px 0 4px; font-size:0.88rem }
  .st-adv summary { cursor:pointer; color:var(--accent-text); font-weight:600 }
  .st-limits { border-collapse:collapse; margin:8px 0; font-size:0.85rem }
  .st-limits td, .st-limits th { text-align:left; padding:4px 14px 4px 0; vertical-align:top }
  .st-limits th { color:var(--muted); font-weight:500; font-size:0.78rem }
  .st-num { width:64px }
  .st-limcell { display:inline-flex; align-items:center; gap:8px; flex-wrap:wrap } .st-limcell label { display:inline-flex; align-items:center; gap:6px; white-space:nowrap }
  .st-limcell .st-num:disabled { opacity:0.5 }
  .st-limhelp { margin:8px 0 }
  .st-share-list { max-height:50vh; overflow:auto; border-top:1px solid var(--line); margin-top:6px }
  .st-share-line { padding:7px 0; border-bottom:1px solid var(--line); font-size:0.9rem }
  .st-share-line > div { white-space:nowrap; overflow:hidden; text-overflow:ellipsis }
  .st-share-line .mp-lines > div, .st-share-line .mp-lines li { white-space:nowrap; overflow:hidden; text-overflow:ellipsis }          /* a line that comes in several: each is one line */
  .st-share-line .mp-lines li { list-style-position:inside }          /* (a line cut short would clip a bullet drawn outside it) */
  /* Seven sections (2026-11-22, design/mockup-settings-sections.html option A): a section list on the left, one card per section with a title band. Three shades: the page, the card, the band. */
  .st-wrap { display:grid; grid-template-columns:190px minmax(0,1fr); gap:22px; align-items:start; margin-top:14px }
  .st-nav { position:sticky; top:calc(var(--pin-h, 0px) + 12px); max-height:calc(100vh - var(--pin-h, 0px) - 24px); overflow-y:auto; display:flex; flex-direction:column; gap:2px; padding:4px 0 }
  .st-nav button { background:none; border:0; border-left:3px solid transparent; border-radius:0 6px 6px 0; text-align:left; padding:8px 12px; font:inherit; font-size:0.9rem; color:var(--muted); cursor:pointer }
  .st-nav button:hover { color:var(--text); background:var(--panel) }
  .st-nav button.on { color:var(--text); font-weight:600; border-left-color:var(--accent); background:var(--panel) }
  .st-nav button:focus-visible { outline:2px solid var(--accent); outline-offset:2px }
  .st-main { min-width:0; display:flex; flex-direction:column; gap:18px }
  .st-card { background:var(--panel); border:1px solid var(--line2); border-radius:10px; overflow:hidden; scroll-margin-top:12px }
  /* the card header (2026-11-24, design/mockup-settings-card-look.html): the accent heading at the left, one short muted hint at the right */
  .st-band { display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:2px 16px; padding:12px 18px; background:var(--panel); border-bottom:1px solid var(--line2) }
  .st-band b { font-size:0.74rem; font-weight:700; letter-spacing:0.07em; text-transform:uppercase; color:var(--accent-text) }
  .st-band span { font-size:0.8rem; color:var(--muted) }
  /* a small tag beside a name (a switch that cannot be used says why here, not in a muted sentence) */
  .st-tag { display:inline-block; margin-left:8px; padding:0 8px; border-radius:99px; border:1px solid var(--line); background:var(--bg); color:var(--muted); font-size:0.72rem; font-weight:500; vertical-align:middle }
  /* the buttons: solid is only for Save; the rest are plain; the one that deletes is a muted red outline */
  button.danger-subtle { background:transparent; color:var(--err-text); border:1px solid color-mix(in srgb, var(--err) 50%, var(--line)); padding:7px 12px }
  button.danger-subtle:hover { background:color-mix(in srgb, var(--err) 12%, transparent) }
  button.danger-subtle:disabled { background:transparent; color:var(--muted); border-color:var(--line) }
  /* Get connected: the four addresses in a two by two grid, the folds under them */
  .st-fold { margin:10px 0 4px; font-size:0.88rem }
  .st-fold > summary { cursor:pointer; color:var(--soft); list-style:none }
  .st-fold > summary::-webkit-details-marker { display:none }
  .st-fold > summary::before { content:"\25B8"; color:var(--muted); margin-right:8px }
  .st-fold[open] > summary::before { content:"\25BE" }
  .st-fold > summary:hover { color:var(--text) }
  .st-fold > summary:focus-visible { outline:2px solid var(--accent); outline-offset:2px }
  .st-fold > .mp-card { margin-top:10px }
  /* Beta testing: the opted-out note is always laid out and only hidden, so its space is the same at every width and nothing under it moves */
  .st-beta-row { font-size:0.88rem }
  .st-beta-note.off { visibility:hidden }
  .st-modrow { display:flex; justify-content:space-between; align-items:center; gap:10px 14px; flex-wrap:wrap }
  .st-body { padding:4px 18px 16px }
  .st h3.st-sec { scroll-margin-top:16px }
  .st-body h3.st-sec { margin:0; padding:18px 0 4px; border-top:1px solid var(--line); text-transform:uppercase; letter-spacing:0.05em; font-size:0.76rem; color:var(--accent-text) }
  .st-body > h3.st-sec:first-child { border-top:0; padding-top:14px }
  .st-gpu { border-top:1px solid var(--line); margin-top:18px; padding-top:14px }
  .st-gpu h2 { margin:0 0 6px; text-transform:uppercase; letter-spacing:0.05em; font-size:0.76rem; color:var(--accent-text) }
  @media (max-width: 820px) {
    .st-wrap { grid-template-columns:minmax(0,1fr); gap:12px }
    .st-nav { top:var(--pin-h, 0px); max-height:none; z-index:5; flex-direction:row; overflow-x:auto; background:var(--bg); padding:6px 0; border-bottom:1px solid var(--line) }
    .st-nav button { white-space:nowrap; border-left:0; border-bottom:2px solid transparent; border-radius:0 }
    .st-nav button.on { border-bottom-color:var(--accent) }
    .st-card, .st h3.st-sec { scroll-margin-top:56px }          /* a section lands under this row of names too */
  }
  @media (max-width: 420px) { .st-nav { display:none } }
"""

PANE_HTML = """
  <div id="paneSettings" style="display:none">
""" + tab_desc_ui.html("settings") + """    <div class="st st-page" id="stCard"><div class="lm-muted">Reading your settings…</div></div>
    <div class="card st" id="stGpuCard" style="display:none"></div>
    <div id="stModalBox" class="op-modal" style="display:none" onclick="if (event.target === this) stCloseShare()"></div>
  </div>
"""

JS = r"""// ---------------- Settings page ----------------
// State from GET /config/settings. Opened by the cog (or #settings); drawn here, saved by small routes.
let stState = null;
let stMsg = {};            // per-control message {key: {text, ok}}
let stNetText = null;      // what's typed in the VPN networks box
let stPortText = null;     // what's typed in the port box, kept across redraws
let stBusy = false;

// The sections, in order: [id, name, the short line in its title band, the groups inside it (the ids of today's headings, in order)].
const ST_SECTIONS = [
  ['quick', 'Quick Switch', 'Choose models in one place, or keep working the Classic way', ['quickswitch']],
  ['get', 'Get connected', 'Skyrim mod, SkyrimNet connection, your Skyrim folder', ['mod', 'skyrimnet']],
  ['run', 'Starting and running', 'When MultiProxy starts, and the dashboard', ['start', 'dashboard']],
  ['replies', 'Replies', 'Reply fixes', ['fixing']],
  ['voices', 'Ready voices', 'How far each range on the Voice tab reaches', ['readyvoices']],
  ['pc', 'This PC and network', 'Models folder, the port, other networks', ['models', 'connection']],
  ['look', 'Appearance', 'Page width and the ModPacer link', ['appearance']],
  ['data', 'Backup and history', 'Save and load your setup, stored history', ['share', 'history']],
  ['beta', 'Beta testing', 'Try early builds and share feedback', ['beta']],
  ['help', 'Help and logs', 'Logs, troubleshooting, version and credits', ['logs', 'troubleshooting', 'guides', 'about']],
];
let stSpyOn = false;
function stNavLight(id) { try { document.querySelectorAll('#stNav button').forEach(b => b.classList.toggle('on', b.getAttribute('data-s') === id)); } catch (e) {} }
function stNavTo(id) {
  try {
    const el = document.getElementById('stS-' + id);
    if (!el) return;
    let calm = false;
    try { calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches; } catch (e) {}
    if (el.scrollIntoView) el.scrollIntoView({ behavior: calm ? 'auto' : 'smooth', block: 'start' });
    stNavLight(id);
  } catch (e) {}
}
// The section list lights the section in view: the last one whose top has passed just under the top of the page (the last one at the very bottom).
function stNavSpy() {
  try {
    const nav = document.getElementById('stNav');
    if (!nav || nav.offsetParent === null) return;
    let cur = ST_SECTIONS[0][0];
    for (const sec of ST_SECTIONS) { const el = document.getElementById('stS-' + sec[0]); if (el && el.getBoundingClientRect().top <= 120 + (typeof mpPinH === 'function' ? mpPinH() : 0)) cur = sec[0]; }
    const de = document.documentElement;
    if ((window.innerHeight || 0) + (window.pageYOffset || 0) >= (de.scrollHeight || Infinity) - 2) cur = ST_SECTIONS[ST_SECTIONS.length - 1][0];
    stNavLight(cur);
  } catch (e) {}
}
function openSettings(section) {
  showMainTab('settings');
  try { history.replaceState(null, '', '#settings'); } catch (e) {}
  if (section) setTimeout(() => { const el = document.getElementById('st-' + section); if (el && el.scrollIntoView) el.scrollIntoView(); }, 50);
}
const ST_QS = { title: 'Quick Switch', hint: 'On: The Quick Switch tab shows the card where you choose a model for every task. <br>Off: The tab asks you to turn it on. Nothing in SkyrimNet or in your saved choices changes.', setUp: 'Set up Quick Switch...', restore: 'Restore setup...' };
const ST_DASHES = { title: 'Replace long dashes in NPC lines', tip: "Skyrim's subtitle font cannot draw them, so they would show as an empty square." };
// 5.1, placeholder words for a Gemini pass: off by default; dialogue only (stray_letters.py)
const ST_STRAY = { title: 'Drop stray foreign letters', hint: 'Removes Chinese, Japanese, or Korean characters slipped into English replies.' };
const ST_UNREACHABLE = "MultiProxy not answering · Check that MultiProxy is still running.";
// The one way every Settings call goes out. An unreachable server (the browser's own "Failed to fetch") becomes a plain line; a real error
// from the server keeps the server's own plain message.
async function stFetch(path, opts) {
  let r;
  try { r = await fetch(path, opts); }
  catch (e) { throw new Error(ST_UNREACHABLE); }
  const d = await r.json().catch(() => ({}));
  if (!r.ok) { const e = new Error(d.detail || (d.error && d.error.message) || 'Something went wrong'); e.code = d.code; throw e; }
  return d;
}
// The tab row scrolls sideways when it must: keep the open tab in view, and let an up-and-down mouse wheel move it.
function tabsKeepActive() {
  const row = document.getElementById('tabRow');
  if (!row || !row.querySelector) return;
  const a = row.querySelector('.tab.active');
  if (!a) return;
  const left = a.offsetLeft - row.offsetLeft, right = left + a.offsetWidth;
  if (left < row.scrollLeft) row.scrollLeft = Math.max(0, left - 8);
  else if (right > row.scrollLeft + row.clientWidth) row.scrollLeft = right - row.clientWidth + 8;
}
function tabsWheel(e) {
  const row = e.currentTarget;
  if (row.scrollWidth <= row.clientWidth || Math.abs(e.deltaY) <= Math.abs(e.deltaX)) return;          // it all fits, or the wheel already moves sideways
  row.scrollLeft += e.deltaY;
  e.preventDefault();
}
if (typeof document !== 'undefined' && document.addEventListener) {
  const tabsStart = () => { const row = document.getElementById('tabRow'); if (row && row.addEventListener) { row.addEventListener('wheel', tabsWheel, { passive: false }); tabsKeepActive(); } };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', tabsStart); else tabsStart();
  if (typeof window !== 'undefined' && window.addEventListener) window.addEventListener('resize', tabsKeepActive);
}
// The new-version link above the cog: shown only while the check holds a newer version; nothing otherwise. It asks the server on load, when a tab is opened (at most once a minute) and when the page comes back to the front.
const TU_WORDS = { text: v => 'New version ' + v, hover: "A new version of MultiProxy is available. See what's new.", test: v => 'Test build ' + v + ' is ready' };          // test: an approved beta tester's newer test build
let tuAt = 0;
// A link is written only for an address that starts with https:// (never javascript: or anything else); any other address is shown as plain text.
function stHttps(u) { return /^https:[/][/]/.test(String(u || '')); }
function stOpen(u) { return stHttps(u) ? 'a href="' + esc(u) + '" target="_blank" rel="noopener"' : 'span'; }
function stTag(u) { return stHttps(u) ? 'a' : 'span'; }
function tuSet(u) {
  const a = document.getElementById('tabUpdate');
  if (!a) return;
  const ok = !!u && u.state === 'available' && u.latest && /^https:\/\//.test(String(u.url || ''));
  a.hidden = !ok;
  if (!ok) return;
  a.textContent = u.testBuild ? TU_WORDS.test(u.latest) : TU_WORDS.text(u.latest);
  a.title = u.testBuild ? TU_WORDS.test(u.latest) : TU_WORDS.hover;
  a.href = u.url;
}
async function tuRefresh(force) {
  if (!force && Date.now() - tuAt < 60000) return;
  tuAt = Date.now();
  try { tuSet(await stFetch('/config/update-state')); } catch (e) {}
}
try { document.addEventListener('visibilitychange', () => { if (!document.hidden) tuRefresh(); }); } catch (e) {}
async function stLoad() {
  try {
    stState = await stFetch('/config/settings');
    tuSet((stState.about || {}).update);
  } catch (e) {
    if (!stState) { $('stCard').innerHTML = mpWarn(e.message === ST_UNREACHABLE ? ST_UNREACHABLE : "Couldn't load settings · MultiProxy couldn't read your settings.", { err: true, cls: 'lm-err' }); return; }
  }
  try { stCanUndo = !!(await stFetch('/config/setup')).canUndo; } catch (e) {}
  stRender();
  if (typeof hpLoad === 'function') hpLoad();      // Stored history (history_purge_ui.py)
  if (typeof gcLoad === 'function') gcLoad();      // the "Which graphics card" card (gpu_choice_ui.py): hidden unless a device has two cards
}
// The address, the Name to use and the two numbered SkyrimNet steps. The markup is the page's own <template id="stConnTemplate"> (made by the server, which knows the port and
// whether the mod and MultiProxy versions match); the steps are the walk-through's (SN_STEPS, get_started_ui.py), worded once.
// A fold (a <details>) that is open on its own while `auto` is true and folds when it turns false; once the person clicks it, their choice wins (the shared fold rule, mpFoldOpen).
function stFold(key, auto, id, summary, inner) {
  return '<details class="st-fold" id="' + id + '"' + mpFoldAttrs(key, !!auto) + '><summary>' + summary + '</summary>' + inner + '</details>';
}
// The addresses, the Name to use and the two numbered SkyrimNet steps. The markup is the page's own <template id="stConnTemplate"> (made by the server, which knows the port and
// whether the mod and MultiProxy versions match); the steps are the walk-through's (SN_STEPS, get_started_ui.py), worded once. The two folds (the task names, the manual set-up)
// are open while the Skyrim mod is not detected and fold once it is.
function stConnHtml(modDetected) {
  const t = document.getElementById('stConnTemplate');
  const manual = mpSteps(typeof SN_STEPS !== 'undefined' ? SN_STEPS : []) + (typeof SN_ELSE !== 'undefined' ? '<div class="lm-muted">' + SN_ELSE + '</div>' : '');
  return (t ? t.innerHTML : '') +
    stFold('st-tasks', !modDetected, 'stTasks', '<span id="addrTaskSummary">' + esc(typeof addrTaskSummary === 'function' ? addrTaskSummary() : 'Per-task model overrides') + '</span>', '<div id="addrTaskNames" class="addr-tasks"></div>') +
    stFold('st-manual', !modDetected, 'stManual', 'Manual SkyrimNet provider setup', manual);
}
function stNote(key) {
  const m = stMsg[key];
  return m ? (m.ok ? '<div class="st-ok">' + esc(m.text) + '</div>' : mpWarn(m.text, { err: true, cls: 'st-err' })) : '';
}
// The short words a switch that cannot be used shows beside its name, from the plain reason the server gives (the reason itself stays in the tooltip). An unknown reason is shown as it is.
const ST_TAGS = {
  "Background mode required · Can't change this setting because MultiProxy isn't running in the background.": 'Requires background mode',
  "Feature not available · This feature isn't in this version yet.": 'Not in this version yet',
  'Skyrim mod required · Install the Skyrim mod above to use this.': 'Needs the Skyrim mod',
  'Skyrim mod required · Needs the Skyrim mod (above).': 'Needs the Skyrim mod',
};
// Start with Windows says that it couldn't be changed in the place of its hint (the hint keeps its room, unseen), so nothing below the row moves.
// Switched off in Windows itself needs no line: a saved on is switched on in Windows again before the switch is drawn (director, 2026-12-07).
function stWinLine(s, hint) {
  const m = stMsg.startWithWindows;
  const warn = m && !m.ok ? mpWarn(m.text, { err: true }) : '';
  return '<div class="st-swap' + (warn ? ' st-said' : '') + '"><span>' + hint + '</span>' + warn + '</div>';
}
function stToggle(key, on, title, hint, disabled, disabledLine, tip, noNote) {
  const tag = disabled && disabledLine ? '<span class="st-tag" title="' + esc(disabledLine) + '">' + esc(ST_TAGS[disabledLine] || disabledLine) + '</span>' : '';
  return '<div class="st-toggle' + (disabled ? ' off-disabled' : '') + '"' + (tip ? ' title="' + esc(tip) + '"' : '') + '><button class="op-sw' + (on ? ' on' : '') + '" aria-label="' + esc(title) + '"' +
    (disabled ? ' disabled style="cursor:not-allowed"' : ' onclick="stSetToggle(\'' + key + '\', ' + (!on) + ')"') + '></button><div><b>' + esc(title) + '</b>' + tag +
    (hint ? '<div class="lm-muted">' + hint + '</div>' : '') + (noNote ? '' : stNote(key)) + '</div></div>';
}
function stRender() {
  const s = stState;
  if (!s) return;
  let h = '<h2>Settings</h2>';
  const B = {}; let cur = '_top';
  const sw = id => { B[cur] = (B[cur] || '') + h; h = ''; cur = id; };       // from here on, what is drawn belongs to group `id`
  // ---- Quick Switch: the switch, and the way back into its set-up and restore ----
  sw('quickswitch');
  h += '<span id="st-quickswitch"></span>';          // (the card's own heading says it; this keeps the old deep link working)
  h += stToggle('quickSwitch', s.quickSwitch !== false, ST_QS.title, ST_QS.hint);          // the Quick switch tab: its card, or a short panel asking to turn it on (welcome_state.py)
  h += '<div class="st-row" style="margin-top:10px"><button class="ghost" onclick="wcOpen(\'again\')">' + ST_QS.setUp + '</button><button class="ghost" onclick="wcOpen(\'restore\')">' + ST_QS.restore + '</button></div>';
  // ---- Skyrim mod and the Skyrim folder, together ----
  sw('mod');
  const mod = s.mod || {};
  const f = s.folders || {};
  h += '<h3 class="st-sec" id="st-mod">Skyrim mod and folder</h3>';
  h += '<div class="st-modrow"><div class="st-about"><span class="st-dot' + (mod.detected ? ' on' : '') + '"></span>' +
    (mod.detected ? 'Detected' + (mod.version ? ' (version ' + esc(mod.version) + ')' : '') : 'Mod not detected') + '</div>' +
    (!mod.package && !mod.detected && stHttps(mod.releaseUrl) ? '<button class="ghost" onclick="window.open(\'' + mpJsq(mod.releaseUrl) + '\', \'_blank\', \'noopener\')">Open release page ↗</button>' : '') + '</div>';
  if (mod.package) {
    h += '<div class="st-field"><label>The mod package</label><div class="st-row"><input type="text" readonly value="' + esc(mod.package) + '">' +
      '<button class="ghost" onclick="stOpenFolder(\'mod\')">Open folder</button><button class="ghost" onclick="stCopy(this, ' + "'mod'" + ')">Copy location</button></div>' +
      '<div class="st-hint">Drag this file into your mod manager (in Vortex, drop it on "Drop File(s)" at the bottom of the Mods page). Or copy the location and use your manager\'s "Install from file" button.</div>' + stNote('mod') + '</div>';
  } else if (!mod.detected) {
    h += '<div class="st-hint" style="margin:6px 0">Download the Skyrim mod from the release page and add it to your mod manager (Vortex or Mod Organizer 2).</div>';
  }
  h += '<div class="st-field" id="st-folders"><label>Your Skyrim folder</label><div class="st-row"><input type="text" readonly value="' + esc(f.skyrim || '') + '" placeholder="Not chosen yet">' +
    '<button class="ghost" onclick="stBrowse(\'skyrim\')">Browse…</button></div><div class="st-hint">If you use Mod Organizer 2, pick its Stock Game folder.</div>' +
    (f.skyrim && f.skyrimnetFound === false ? stAskSkyrimNet() : '') +
    stNote('skyrim') + '</div>';
  // ---- SkyrimNet connection (the old Connect card of the Providers tab) ----
  sw('skyrimnet');
  h += '<h3 class="st-sec" id="st-skyrimnet">SkyrimNet endpoints</h3>' + stConnHtml(!!mod.detected);
  // ---- Starting and stopping ----
  sw('start');
  h += '<h3 class="st-sec" id="st-start">Starting and stopping</h3>';
  h += stToggle('startStopWithSkyrim', !!s.startStopWithSkyrim, 'Start and stop with Skyrim',
    'On: Opens and closes with the game. <br>Off: Stays running in the background so models load faster and other devices stay connected.',
    !s.skyrimToggleEnabled, 'Skyrim mod required · Install the Skyrim mod above to use this.');   // disabled with its own line when the mod isn't detected
  if (s.startModelsMyselfWords)           // the two "Start ... models myself" switches: their words come from manual_start.WORDS
    h += stToggle('startModelsMyself', !!s.startModelsMyself, s.startModelsMyselfWords.title, esc(s.startModelsMyselfWords.hint));
  if (s.startOtherModelsMyselfWords && s.hasOtherDevices)          // only once another device is added
    h += stToggle('startOtherModelsMyself', !!s.startOtherModelsMyself, s.startOtherModelsMyselfWords.title, esc(s.startOtherModelsMyselfWords.hint));
  if (s.windowsSupported !== false)       // not on Linux: the installer asks about starting at login and the systemd user service does it
    h += stToggle('startWithWindows', !!s.startWithWindows, 'Start with Windows', stWinLine(s, 'Runs in the background until you need it.'),
      !s.windowsToggleEnabled, s.windowsToggleNote, '', true);
  if (s.graphicsGuardWords)       // the memory guard's switch and its words come from gpu_guard.WORDS
    h += s.graphicsGuardReadable === false
      ? stToggle('graphicsGuard', false, s.graphicsGuardWords.title, s.graphicsGuardWords.hint, true) + mpWarn(s.graphicsGuardWords.unreadable, { cls: 'lm-warn' })          // a card the guard can't read: not "On", and one plain line why
      : stToggle('graphicsGuard', !!s.graphicsGuard, s.graphicsGuardWords.title, s.graphicsGuardWords.hint);
  // ---- Fixing AI replies / Dashboard / Logs / Advanced (every option that used to mean editing multiproxy.ini) ----
  const o = s.options || {};
  sw('fixing');
  h += '<h3 class="st-sec" id="st-fixing">Fixing provider replies</h3>';
  h += stToggle('fixNpcTags', !!o.fixNpcTags, 'Fix small mistakes in NPC names', 'Catches small spelling mistakes before SkyrimNet sees them.');
  h += stToggle('fixBrokenReplies', !!o.fixBrokenReplies, 'Repair or retry a broken reply', 'Some jobs, like memories, need an exact format. This fixes bad replies or asks the AI again.');
  h += stToggle('replaceFancyDashes', o.replaceFancyDashes !== false, ST_DASHES.title, '', false, '', ST_DASHES.tip);
  h += stToggle('dropStrayLetters', !!o.dropStrayLetters, ST_STRAY.title, esc(ST_STRAY.hint));
  h += stToggle('fixHiggsVoiceTags', !!o.fixHiggsVoiceTags, 'My NPCs use the Higgs voice engine', 'Turn this on only if you use the Higgs voice engine.');
  sw('readyvoices');
  h += typeof rvSettingsHtml === 'function' ? rvSettingsHtml() : '';          // the three ranges of Ready voices (ready_voices_ui.py)
  sw('dashboard');
  h += '<h3 class="st-sec" id="st-dashboard">Dashboard</h3>';
  h += stToggle('openBrowserOnStart', !!o.openBrowserOnStart, 'Open the dashboard when MultiProxy starts', '');
  h += stToggle('speedTracking', !!o.speedTracking, 'Track how fast each AI is (the Speeds tab)', '');
  const lim = s.limits || { providers: [], queueSeconds: 10 };
  h += '<details class="st-adv" id="st-advanced"' + mpFoldAttrs('st-advanced') + '><summary>Advanced: Requests at once</summary>' +
    '<div class="lm-muted st-limhelp">' + mpLines(ST_LIMIT_HELP) + '</div>' +
    '<table class="st-limits"><tr><th>Service</th><th>Requests at once</th><th>Service</th><th>Requests at once</th></tr>';
  for (let i = 0; i < lim.providers.length; i += 2) {
    h += '<tr>' + [lim.providers[i], lim.providers[i + 1]].map(p => p ? '<td>' + esc(p.label) + '</td><td>' + stLimitCell(p) + '</td>' : '<td></td><td></td>').join('') + '</tr>';
  }
  h += '</table><div class="st-field"><label>How many seconds a request waits before trying another service</label><div class="st-row">' + stLimitBox('queueSeconds', lim.queueSeconds, 'width:56px;flex:none') + '</div></div></details>';
  // ---- Share your setup ----
  sw('share');
  h += '<h3 class="st-sec" id="st-share">' + esc(ST_SHARE.title) + '</h3><div class="st-hint" style="margin:0 0 8px">' + esc(ST_SHARE.sub) + '</div>' +
    '<div class="st-row"><button class="primary" onclick="stShareSave()">' + esc(ST_SHARE.save) + '</button><button class="ghost" onclick="stShareOpen()">' + esc(ST_SHARE.load) + '</button>' +
    (stCanUndo ? '<button class="ghost" onclick="stShareUndo()">' + esc(ST_SHARE.undo) + '</button>' : '') + '</div>' +
    '<div class="st-hint">' + esc(ST_SHARE.hint) + '</div>' + stNote('share');
  // ---- Folders (the Skyrim folder moved up beside the mod) ----
  sw('models');
  h += '<h3 class="st-sec" id="st-models">Folders</h3>';
  h += '<div class="st-field"><label>Models folder (stores text and voice models)</label><div class="st-row"><input type="text" readonly value="' + esc(f.models || '') + '" placeholder="Not chosen yet">' +
    '<button class="ghost" onclick="stBrowse(\'models\')">Browse…</button></div><div class="st-hint">Voice models and downloads go in a "voice" folder inside it.</div>' + stNote('models') + '</div>';
  if (s.localModelsOffWords) h += stToggle('localModelsOff', !!s.localModelsOff, s.localModelsOffWords.title, esc(s.localModelsOffWords.hint));       // the switch sits with the models folder
  // ---- Connection ----
  const c = s.connection || {};
  if (stPortText === null) stPortText = String(c.port);
  sw('connection');
  h += '<h3 class="st-sec" id="st-connection">Connection</h3>';
  h += '<div class="st-field"><label><a class="st-gl" data-gl="port">Port</a> SkyrimNet connects to</label><div class="st-row" style="max-width:420px"><input type="text" id="stPort" value="' + esc(stPortText) + '" oninput="stPortText = this.value" onkeydown="if (event.key === \'Enter\') stSavePort()">' +
    '<button onclick="stSavePort()">Save</button></div>' +
    '<div class="st-hint">' + "Change this only if another program uses this port. You must also update SkyrimNet's address to match." + '</div>' + stNote('port') + '</div>';
  if (stNetText === null) stNetText = (c.privateNetworks || []).join(', ');
  h += '<div class="st-field"><label>Other VPN or Tailscale networks</label><div class="st-row"><input type="text" id="stNets" value="' + esc(stNetText) + '" placeholder="10.8.0.0/16" oninput="stNetText = this.value" onkeydown="if (event.key === \'Enter\') stSaveNets()">' +
    '<button onclick="stSaveNets()">Save</button></div>' +
    '<div class="st-hint">Only needed if your VPN uses addresses outside normal home ranges. Separate them with commas.</div>' + stNote('nets') + '</div>';
  // ---- Appearance ----
  const pw = s.pageWidth || 'wide';
  sw('appearance');
  h += '<span id="st-appearance"></span>';          // (the card's own heading says it; this keeps the old deep link working)
  h += '<div class="st-field"><label>Page width</label><div class="st-seg" role="radiogroup" aria-label="Page width">' +
    [['comfortable', 'Comfortable'], ['wide', 'Wide'], ['full', 'Full']].map(p =>
      '<button role="radio" aria-checked="' + (pw === p[0]) + '" class="' + (pw === p[0] ? 'on' : '') + '" onclick="stSetWidth(\'' + p[0] + '\')">' + p[1] + '</button>').join('') +
    '</div><div class="st-hint">How much of the window the dashboard uses.</div>' + stNote('pageWidth') + '</div>';
  if (typeof MP_WORDS !== 'undefined')       // the same saved setting as "Don't show this link again" in the Track with ModPacer pop-up (modpacer_link_ui.py)
    h += '<div class="st-field"><label class="bm-opt" style="font-size:0.88rem;color:var(--text);margin:0"><input type="checkbox" id="stModpacerLink"' + (s.showModpacerLink !== false ? ' checked' : '') +
      ' onchange="stSetModpacerLink(this.checked)"> <span>' + esc(MP_WORDS.setting) + '</span></label>' + stNote('showModpacerLink') + '</div>';
  // ---- Troubleshooting ----
  // ---- Logs: where the log is and a button to open its folder (the switch only when the log isn't always written) ----
  const lg = s.logs;
  const lw = (lg && lg.words) || {};
  const lf = s.logFields || { on: false, secondsLeft: 0 };
  if (lg) {
    sw('logs');
    h += '<h3 class="st-sec" id="st-logs">' + esc(lw.title) + '</h3>';
    if (lg.always) h += '<div class="st-hint" style="margin:0 0 8px">' + esc(String(lw.always).replace('{files}', lg.files).replace('{mb}', lg.mb)) + '</div>';
    else h += stToggle('keepLog', !!(s.options || {}).keepLog, lw.keepTitle, esc(lw.keepHint));
    h += '<div class="st-field"><label>' + esc(lw.where) + '</label><div class="st-row"><input type="text" readonly value="' + esc(lg.folder) + '">' +
      '<button class="ghost" onclick="stOpenFolder(\'logs\')">' + esc(lw.open) + '</button></div>' + stNote('logs') + '</div>';
    h += stToggle('logFields', !!lf.on, ST_LOG_FIELDS, ST_LOG_FIELDS_HINT + (lf.on ? '<br>' + esc(stOffIn(lf.secondsLeft)) : ''));
  }
  sw('troubleshooting');
  if (!lg) h += '<h3 class="st-sec" id="st-troubleshooting">Troubleshooting</h3>';
  if (!lg) h += stToggle('logFields', !!lf.on, ST_LOG_FIELDS, ST_LOG_FIELDS_HINT + (lf.on ? '<br>' + esc(stOffIn(lf.secondsLeft)) : ''));      // an older answer with no Logs group keeps it here
  stWatchLogFields(lf);
  sw('guides');
  h += shGuidesRow(!!s.getStarted);      // "Troubleshooting and setup guides": the setup wizard and "Show hidden guides (N of M)" (start_here_ui.py)
  sw('history');
  h += typeof hpHtml === 'function' ? hpHtml() : '';          // Stored history (history_purge_ui.py)
  sw('beta');
  h += stBetaHtml(s.tester);
  // ---- About ----
  const a = s.about || {};
  const u = a.update || {};
  let status;
  if (u.state === 'available' && u.testBuild) status = '<span class="st-hint">· </span><' + stOpen(u.url) + ' style="color:var(--accent-text)"><b>' + esc(TU_WORDS.test(u.latest)) + '</b> ↗</' + stTag(u.url) + '>';
  else if (u.state === 'available') status ='<span class="st-hint">· </span><b style="color:var(--accent-text)">New version available</b> <' + stOpen(u.url) + ' style="color:var(--accent-text)">' + esc(u.latest || 'See what\'s new') + ' ↗</' + stTag(u.url) + '>';
  else if (u.state === 'current') status = '<span class="st-hint">· you\'re up to date</span>';
  else status = '';
  sw('about');
  h += '<h3 class="st-sec" id="st-about">About</h3>';
  h += '<div class="st-about">SkyrimNet MultiProxy ' + esc(a.version || '') + (a.build ? ', built ' + esc(a.build) : '') + ' ' + status + ' <button class="ghost" style="margin-left:8px" onclick="stCheckNow(this)">Check now</button></div>' + stNote('about');
  const nt = (a.notices || []);
  if (nt.length) {
    h += '<details class="st-notices" style="margin-top:10px"' + mpFoldAttrs('st-notices') + '><summary>Credits and notices</summary>' + nt.map(n =>
      '<div class="st-hint" style="margin-top:8px"><b>' + esc(n.name) + '</b>' + (n.url ? ' <' + stOpen(n.url) + ' style="color:var(--accent-text)">' + esc(n.url.replace(/^https:\/\//, '')) + ' ↗</' + stTag(n.url) + '>' : '') +
      '<br>' + esc(n.text) + (n.notice ? '<br>' + esc(n.notice) : '') + '</div>').join('') + '</details>';
  }
  sw('_end');
  const placed = new Set(); ST_SECTIONS.forEach(sec => sec[3].forEach(k => placed.add(k)));
  const loose = Object.keys(B).filter(k => k !== '_top' && k !== '_end' && !placed.has(k)).map(k => B[k]).join('');          // a group nobody placed is kept, at the end (nothing is ever dropped)
  const cards = ST_SECTIONS.map((sec, i) => '<section class="st-card" id="stS-' + sec[0] + '"><div class="st-band"><b>' + esc(sec[1]) + '</b><span>' + esc(sec[2]) + '</span></div><div class="st-body">' +
    sec[3].map(k => B[k] || '').join('') + (i === ST_SECTIONS.length - 1 ? loose : '') + '</div></section>').join('');
  const nav = '<nav class="st-nav" id="stNav" aria-label="Settings sections">' + ST_SECTIONS.map(sec => '<button type="button" data-s="' + sec[0] + '" onclick="stNavTo(this.dataset.s)">' + esc(sec[1]) + '</button>').join('') + '</nav>';
  let gpu = null;
  try { gpu = $('stGpuCard'); const home = $('paneSettings'); if (gpu && home && gpu.parentNode !== home) { home.appendChild(gpu); gpu.className = 'card st'; } } catch (e) { gpu = null; }       // (its own card, kept out of the way while the cards are redrawn)
  $('stCard').innerHTML = (B._top || '') + '<div class="st-wrap">' + nav + '<div class="st-main">' + cards + '</div></div>';
  try { const body = gpu && document.querySelector('#stS-pc .st-body'); if (body) { body.appendChild(gpu); gpu.className = 'st st-gpu'; } } catch (e) {}       // the graphics card choice belongs with This PC and network
  if (!stSpyOn) { stSpyOn = true; try { window.addEventListener('scroll', stNavSpy, { passive: true }); window.addEventListener('resize', stNavSpy); } catch (e) {} }
  stNavSpy();
  if (typeof addrLoad === 'function') addrLoad();        // the voice and quick decisions addresses (address_rows_ui.py)
}
function stPost(path, body) {
  return stFetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) });
}
// Beta testing (design/mockup-settings-beta-testing.html, Version 2). The two link words are the header's own.
const ST_TP = __TESTER_WORDS__;
const ST_BETA = {
  title: 'Take part in beta testing',
  hint: 'Shows the tester link in the header.',
  status: 'Status', id: 'Tester ID', copy: 'Copy',
  note: 'Tester link is hidden. Your ID stays saved here if you turn this back on\u2014ask the developer on GitHub to remove your name from the list.',
  states: { none: ['idle', 'Not signed up'], pending: ['warn', 'Waiting for approval'], approved: ['on', 'Approved'], out: ['idle', 'Opted out'] },
};
function stBetaHtml(t) {
  if (!t) return '';
  const st = ST_BETA.states[t.state] || ST_BETA.states.none;
  const join = t.state === 'none';
  const link = stHttps(t.url) ? '<a class="gl-link"' + (join ? ' data-tp="join"' : '') + ' href="' + esc(t.url) + '" target="_blank" rel="noopener noreferrer">' + esc(join ? ST_TP.join : ST_TP.open) + '</a>' : '';
  return '<span id="st-beta"></span>' + stToggle('betaTesting', !!t.on, ST_BETA.title, esc(ST_BETA.hint)) +
    '<div class="st-field"><label>' + esc(ST_BETA.status) + '</label><div class="st-row st-beta-row"><span><span class="op-dot ' + st[0] + '"></span>' + esc(st[1]) + '</span>' + link + '</div>' +
    '<div class="st-hint st-beta-note' + (t.state === 'out' ? '' : ' off') + '">' + esc(ST_BETA.note) + '</div></div>' +
    '<div class="st-field"><label>' + esc(ST_BETA.id) + '</label><div class="st-row" style="max-width:420px"><input type="text" readonly aria-label="' + esc(ST_BETA.id) + '" value="' + esc(t.id) + '">' +
    '<button class="ghost" onclick="stCopy(this, \'tester\')">' + esc(ST_BETA.copy) + '</button></div></div>';
}
const ST_LOG_FIELDS = 'Log what SkyrimNet sends';
const ST_LOG_FIELDS_HINT = 'Writes the names and sizes of each voice and speech request to the log: never the words or the sound.';
// "Off in 52 minutes", from the real time left (the server turns the switch off by itself after an hour).
function stOffIn(secs) {
  const m = Math.ceil((secs || 0) / 60);
  return m <= 1 ? 'Off in less than a minute' : 'Off in ' + m + ' minutes';
}
// While the switch is on, ask again every half minute so the countdown stays true and the page shows it off the moment it runs out.
let stLogTimer = null;
function stWatchLogFields(lf) {
  if (stLogTimer) { clearTimeout(stLogTimer); stLogTimer = null; }
  if (!lf.on) return;
  stLogTimer = setTimeout(() => { stLogTimer = null; stLoad(); }, Math.min(30, Math.max(1, lf.secondsLeft)) * 1000);
  if (stLogTimer && stLogTimer.unref) stLogTimer.unref();
}
let stLimitDraft = {};
let stLimitErr = {};
function stLimitBox(id, value, style) {
  const shown = (id in stLimitDraft) ? stLimitDraft[id] : value;
  return '<input type="text" class="st-num" id="stLim_' + id + '" value="' + esc(shown) + '" style="' + (style || '') + '" onchange="stSaveLimit(\'' + id + '\', this.value)" onkeydown="if (event.key === \'Enter\') this.blur()">' +
    (stLimitErr[id] ? mpWarn(stLimitErr[id], { err: true, cls: 'st-err' }) : '');
}
// "Requests at once" for one service: the number, and the No limit tick box beside it (the same one as on Routing > Advanced > Busy and failing). 0 is how No limit is saved:
// it is never typed or shown.
const ST_NO_LIMIT = 'No limit', ST_TYPE_LIMIT = 'Number out of range · Type a whole number from 1 to 999.', ST_AT_ONCE = 'Requests at once';
const ST_LIMIT_HELP = "Set how many requests each service can run at once.\n- Tick No limit to let any number run.\n- Check your service's plan for its limits.";
let stLimitLast = {};          // the number a provider had before No limit was ticked, during this visit
let stLimitOpen = {};          // No limit was just unticked and there is no number to bring back: the box waits for one
function stLimitCell(p) {
  const none = !p.value && !(p.id in stLimitDraft) && !stLimitOpen[p.id];
  const shown = (p.id in stLimitDraft) ? stLimitDraft[p.id] : (p.value || '');
  return '<span class="st-limcell"><input type="text" inputmode="numeric" class="st-num" id="stLim_' + p.id + '" aria-label="' + esc(ST_AT_ONCE + ', ' + p.label) + '"' + (none ? ' disabled' : '') + ' value="' + esc(shown) +
    '" onchange="stTypeLimit(\'' + p.id + '\', this.value)" onkeydown="if (event.key === \'Enter\') this.blur()"><label><input type="checkbox" id="stNoLim_' + p.id + '" aria-label="' + esc(ST_NO_LIMIT + ', ' + p.label) + '"' +
    (none ? ' checked' : '') + ' onchange="stNoLimit(\'' + p.id + '\', this.checked)"> ' + esc(ST_NO_LIMIT) + '</label></span>' + (stLimitErr[p.id] ? mpWarn(stLimitErr[p.id], { err: true, cls: 'st-err' }) : '');
}
function stLimitOf(id) { return ((stState.limits || {}).providers || []).find(p => p.id === id) || { value: 0, default: 0 }; }
function stTypeLimit(id, value) {
  const n = Number(String(value).trim());
  if (!Number.isInteger(n) || n < 1 || n > 999) { stLimitDraft[id] = String(value); stLimitErr[id] = ST_TYPE_LIMIT; stRender(); return; }
  delete stLimitOpen[id];
  return stSaveLimit(id, String(n));
}
function stNoLimit(id, on) {
  const p = stLimitOf(id);
  delete stLimitErr[id]; delete stLimitDraft[id];
  if (on) { delete stLimitOpen[id]; if (p.value) stLimitLast[id] = p.value; return stSaveLimit(id, '0'); }
  const back = stLimitLast[id] || p.default;
  if (back) return stSaveLimit(id, String(back));
  stLimitOpen[id] = true;
  stRender();
  const box = $('stLim_' + id);
  if (box && box.focus) box.focus();
}
async function stSaveLimit(id, value) {
  delete stLimitErr[id];
  stLimitDraft[id] = value;
  try {
    const d = await stPost('/config/settings/limits', { [id]: value });
    delete stLimitDraft[id];
    stState.limits = d;
  } catch (e) { stLimitErr[id] = e.message; }
  stRender();
}
async function stSetWidth(w) {
  delete stMsg.pageWidth;
  try {
    stState = Object.assign(stState, await stPost('/config/settings', { pageWidth: w }));
    document.documentElement.setAttribute('data-width', w);
  } catch (e) { stMsg.pageWidth = { text: e.message, ok: false }; }
  stRender();
}
async function stSetModpacerLink(on) {
  delete stMsg.showModpacerLink;
  try {
    stState = Object.assign(stState, await stPost('/config/settings', { showModpacerLink: !!on }));
    if (typeof mpSetOn === 'function') mpSetOn(!!on);
  } catch (e) { stMsg.showModpacerLink = { text: e.message, ok: false }; }
  stRender();
}
function stRunGetStarted() { if (typeof openGetStarted === 'function') openGetStarted(true); }
// Turning "Don't run models on this PC" on while models are running asks first, naming them; they are stopped only on yes (Cancel on the left).
async function stLocalOffAsk() {
  let names = [];
  try { const d = await (await fetch('/config/local-models')).json(); names = (d.installed || []).filter(m => m.state === 'running' || m.state === 'starting').map(m => m.name); } catch (e) {}
  if (!names.length) return {};
  const w = stState.localModelsOffWords;
  const ok = await ownAsk(w.confirm.replace('{names}', names.join(', ')), w.confirmGo, { lead: true });
  return ok ? { stopRunning: true } : null;
}
async function stSetToggle(key, on) {
  stMsg[key] = null;
  let extra = {};
  if (key === 'localModelsOff' && on) { extra = await stLocalOffAsk(); if (extra === null) { stRender(); return; } }
  try { stState = Object.assign(stState, await stPost('/config/settings', Object.assign({ [key]: on }, extra))); }
  catch (e) { stMsg[key] = { text: e.message, ok: false }; }
  stRender();
  if (key === 'betaTesting' && !stMsg[key] && typeof tpRefresh === 'function') tpRefresh();      // the header's tester link goes or comes back at once
  if (key === 'betaTesting' && !stMsg[key]) tuSet((stState.about || {}).update);          // and so does a test build's notice
  if (key === 'speedTracking' && !stMsg[key]) location.reload();      // the Speeds tab is part of the page: it appears or goes on a reload
  if (key === 'quickSwitch' && !stMsg[key]) { if (typeof wcLoad === 'function') wcLoad(); stPresetNote(on ? 'quick' : 'classic'); }          // (wcLoad also shows or hides the Routing tab)
}
// Switching between Classic and Quick Switch: a short note about SkyrimNet's preset (preset_flag.py), only when SkyrimNet's own names say its preset does not match. Information only.
let stPN = null;
async function stPresetNote(mode) {
  try { const n = await (await fetch('/config/preset-notice?mode=' + mode)).json(); stPN = n && n.show ? n : null; } catch (e) { stPN = null; }
  stPNDraw();
}
function stPNDraw() {
  const box = $('stModalBox');
  if (!box) return;
  const n = stPN;
  if (!n) { box.style.display = 'none'; box.innerHTML = ''; return; }
  const bold = t => esc(t).replace(/\*\*(.+?)\*\*/g, '<b>$1</b>');
  box.innerHTML = '<div class="vc-dialog" role="dialog" aria-modal="true" tabindex="-1" id="stPNDialog"><h3>' + esc(n.title) + '</h3>' + mpSteps(n.steps.map(bold)) +
    (n.folder ? '<div class="vc-url" style="margin:0"><span>' + esc(n.folder) + '</span><button class="vc-copyi" title="' + esc(n.copy) + '" aria-label="' + esc(n.copy) + '" onclick="stPNCopy(this)">' + VC_COPY_SVG + '</button>' +
      '<button class="ghost" onclick="stOpenFolder(\'presets\')">' + esc(n.openFolder) + '</button></div>' : '') +
    '<div class="vc-ft"><button class="primary" onclick="stPN = null; stPNDraw()">' + esc(n.gotIt) + '</button></div></div>';
  box.style.display = 'flex';
  const d = $('stPNDialog'); if (d && d.focus) d.focus();
}
function stPNCopy(btn) { const v = ((btn.parentNode || {}).firstChild || {}).textContent || ''; try { navigator.clipboard.writeText(v); } catch (e) {} const o = btn.innerHTML; btn.textContent = 'Copied'; setTimeout(() => { btn.innerHTML = o; }, 1200); }
window.addEventListener('keydown', e => { if (e.key === 'Escape' && stPN) { stPN = null; stPNDraw(); } });
// "Where is your SkyrimNet folder?" (skyrimnet_finder.WORDS): shown only while the folder was not found; the SkyrimNet folder, its mod folder or an MO2 setup all work.
var SN_WORDS = __SN_WORDS__;
function stAskSkyrimNet() {
  return mpWarn(SN_WORDS.askLead + ' · ' + SN_WORDS.ask) + '<div class="st-row"><input type="text" readonly value="" placeholder="Not chosen yet">' +
    '<button class="ghost" onclick="stBrowse(\'skyrimnet\')">' + esc(SN_WORDS.browse) + '</button></div><div class="st-hint">' + esc(SN_WORDS.hint) + '</div>';
}
async function stBrowse(what) {
  stMsg[what === 'skyrimnet' ? 'skyrim' : what] = null;
  try {
    const d = await stPost('/config/settings/pick-folder', { what });
    if (d.path && what === 'skyrimnet') {
      const r = await stPost('/config/skyrimnet-folder', { path: d.path });
      await stLoad();
      stMsg.skyrim = { text: r.line, ok: !!r.ok };
      stRender();
    } else if (d.path) {
      if (what === 'skyrim') await stPost('/config/skyrim-path', { path: d.path });
      else await stPost('/config/local-models/folder', { path: d.path });
      await stLoad();
      if (typeof lmRefresh === 'function' && what === 'models') lmRefresh();
      if (typeof detectSkyrimPath === 'function' && what === 'skyrim') { try { detectSkyrimPath(); } catch (e) {} }
    }
  } catch (e) { stMsg[what] = { text: e.message, ok: false }; stRender(); }
}
async function stOpenFolder(what) {
  stMsg[what] = null;
  try { await stPost('/config/settings/open-folder', { what }); }
  catch (e) { stMsg[what] = { text: e.message, ok: false }; stRender(); }
}
function stCopy(btn, what) {
  const text = what === 'mod' ? ((stState.mod || {}).package || '') : what === 'tester' ? ((stState.tester || {}).id || '') : '';
  try { navigator.clipboard.writeText(text); } catch (e) {}
  const o = btn.textContent; btn.textContent = 'Copied'; setTimeout(() => { btn.textContent = o; }, 1200);
}
async function stSaveNets() {
  stMsg.nets = null;
  try {
    const d = await stPost('/config/settings/private-networks', { networks: stNetText || '' });
    stState.connection = Object.assign(stState.connection || {}, { privateNetworks: d.privateNetworks });
    stNetText = d.privateNetworks.join(', ');
    stMsg.nets = { text: 'Saved.', ok: true };
  } catch (e) { stMsg.nets = { text: e.message, ok: false }; }
  stRender();
}
async function stSavePort() {
  stMsg.port = null;
  const port = parseInt((stPortText || '').trim(), 10);
  try {
    const d = await stPost('/config/settings/port', { port: (stPortText || '').trim() });
    if (d.restarting) {
      stMsg.port = { text: 'Restarting on port ' + d.port + '…', ok: true };
      stRender();
      // the dashboard moves to the new address once the new copy answers
      const target = location.protocol + '//' + location.hostname + ':' + d.port + '/#settings';
      for (let i = 0; i < 40; i++) {
        await new Promise(r => setTimeout(r, 1000));
        try { const r = await fetch(location.protocol + '//' + location.hostname + ':' + d.port + '/health', { mode: 'no-cors' }); location.href = target; return; } catch (e) {}
      }
      return;
    }
    stState.connection = Object.assign(stState.connection || {}, { port: d.port });
    stMsg.port = { text: 'Saved.', ok: true };
  } catch (e) { stMsg.port = { text: e.message, ok: false }; }
  stRender();
}
async function stCheckNow(btn) {
  stMsg.about = null;
  const o = btn.textContent; btn.textContent = 'Checking…'; btn.disabled = true;
  try {
    const d = await stPost('/config/settings/check-update');
    stState.about = Object.assign(stState.about || {}, { update: d });
    tuSet(d);
    if (d.state === 'unknown') stMsg.about = { text: "Couldn't check right now · MultiProxy couldn't check right now.", ok: false };
  } catch (e) { stMsg.about = { text: e.message === ST_UNREACHABLE ? ST_UNREACHABLE : "Couldn't check right now · MultiProxy couldn't check right now.", ok: false }; }
  stRender();
}
// ---- Share your setup (setup_file.py): Save my setup / Load a setup. All the words are here. ----
const ST_SHARE = {
  title: 'Share your setup',
  sub: "Save your routes and settings to a file, or load someone else's.",
  save: 'Save my setup', load: 'Load a setup', undo: 'Undo the last load',
  hint: 'Saved: which model does which job, backups, speed and thinking settings. Not saved: keys, sign-ins, pairing codes and addresses.',
  nothing: 'Nothing changes until you press Load.',
  keep: 'Keep them', replace: 'Replace them', nothingAsk: 'Nothing changes until you choose.',
  skipped: 'Skipped.', skippedLead: 'Skipped', warnLead: 'Setup warning', errLead: "Couldn't load setup",
  cancel: 'Cancel',
  loadN: n => 'Load ' + n + (n === 1 ? ' change' : ' changes'),
  loadTitle: f => 'Load "' + f + '"',
};
let stCanUndo = false;
let stShare = null;        // the load pop-up: {file, lines, count, token, busy, error}
function stCloseShare() { stShare = null; stShareDraw(); }
function stShareDraw() {
  const box = $('stModalBox');
  if (!box) return;
  const m = stShare;
  if (!m) { box.style.display = 'none'; box.innerHTML = ''; return; }
  const rows = m.lines.map(l => '<div class="st-share-line"><div title="' + esc(l.text) + '"' + (l.skip ? ' class="lm-muted"' : '') + '>' + (l.text.indexOf('\n') < 0 ? esc(l.text) : mpLines(l.text)) + '</div>' +
    (l.skip ? mpWarn((l.skip.indexOf(' · ') > 0 ? '' : ST_SHARE.skippedLead + ' · ') + l.skip + ' ' + ST_SHARE.skipped, { cls: 'lm-warn' })          // a reason with its own lead-in keeps it
      : l.warn ? l.warn.split('\n').filter(Boolean).map(w => mpWarn(w.indexOf(' · ') > 0 ? w : ST_SHARE.warnLead + ' · ' + w, { cls: 'lm-warn' })).join('') : '') + '</div>').join('');
  box.innerHTML = '<div class="vc-dialog" role="dialog" aria-modal="true" tabindex="-1" id="stShareDialog"><h3>' + esc(ST_SHARE.loadTitle(m.file)) + '</h3>' +
    '<div class="st-share-list">' + rows + '</div>' + (m.error ? mpWarn(m.error.indexOf(' · ') > 0 ? m.error : ST_SHARE.errLead + ' · ' + m.error, { err: true, cls: 'lm-err' }) : '') +
    (m.ask ? mpWarn(m.ask, { cls: 'lm-warn', id: 'stShareAsk' }) : '') +
    '<div class="lm-muted">' + esc(m.ask ? ST_SHARE.nothingAsk : ST_SHARE.nothing) + '</div>' +
    '<div class="vc-ft"><button class="ghost" onclick="stCloseShare()">' + esc(ST_SHARE.cancel) + '</button>' +
    (m.ask ? '<button class="ghost"' + (m.busy ? ' disabled' : '') + ' onclick="stShareApply(\'keep\')">' + esc(ST_SHARE.keep) + '</button><button class="primary"' + (m.busy ? ' disabled' : '') + ' onclick="stShareApply(\'replace\')">' + esc(ST_SHARE.replace) + '</button>'
      : '<button class="primary"' + (m.busy || !m.count ? ' disabled' : '') + ' onclick="stShareApply()">' + esc(ST_SHARE.loadN(m.count)) + '</button>') + '</div></div>';
  box.style.display = 'flex';
  const d = $('stShareDialog'); if (d && d.focus) d.focus();
}
window.addEventListener('keydown', e => { if (e.key === 'Escape' && stShare) stCloseShare(); });
async function stShareSave() {
  delete stMsg.share;
  try { await stPost('/config/setup/save'); }
  catch (e) { stMsg.share = { text: e.message, ok: false }; }
  stRender();
}
async function stShareOpen() {
  delete stMsg.share;
  try {
    const d = await stPost('/config/setup/open');
    if (!d.cancelled) { stShare = { file: d.file, lines: d.lines, count: d.count, token: d.token, ask: d.lockedAsk || '', busy: false, error: '' }; stShareDraw(); }
  } catch (e) { stMsg.share = { text: e.message, ok: false }; }
  stRender();
}
async function stShareApply(choice) {          // `choice`: "keep" or "replace", the answer to the question about tasks set in Routing
  if (!stShare || stShare.busy) return;
  stShare.busy = true; stShare.error = ''; stShareDraw();
  try {
    const d = await stPost('/config/setup/apply', choice ? { token: stShare.token, locked: choice } : { token: stShare.token });
    stCanUndo = !!d.canUndo;
    stShare = null; stShareDraw(); stRender();
  } catch (e) {
    stShare.busy = false;
    if (e.code === 'locked') stShare.ask = e.message; else stShare.error = e.message;          // (a task was set in Routing after the file was opened: ask now)
    stShareDraw();
  }
}
async function stShareUndo() {
  delete stMsg.share;
  try { stCanUndo = !!(await stPost('/config/setup/undo')).canUndo; }
  catch (e) { stMsg.share = { text: e.message, ok: false }; }
  stRender();
}
function stHash() {
  if ((location.hash || '') === '#settings') { openSettings(); return true; }
  return false;
}
window.addEventListener('hashchange', stHash);
setTimeout(stHash, 0);          // (after the whole page script has run: this file comes before the Overview's and Get started's scripts, whose variables showMainTab uses)
tuRefresh(true);
"""

JS = JS.replace("__SN_WORDS__", json.dumps(skyrimnet_finder.WORDS)).replace("__TESTER_WORDS__", json.dumps({k: modpacer_link_ui.TESTER_WORDS[k] for k in ("join", "open")}))
