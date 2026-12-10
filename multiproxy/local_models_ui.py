"""The dashboard's "Local models" card (2026-09-30), built to design/dashboard-local-models-mockup.html.

Kept as plain strings in their own file (spliced into multiproxy.py's dashboard page) so none of the
CSS/JS needs the doubled-brace escaping the page's f-string would otherwise force on it. Every
piece of text that came from the server or the player's own files goes through esc() before it is
put into the page.
"""

import models_off

LOCAL_MODELS_CSS = r"""
  /* Local models card (2026-09-30) -- lm-* classes so nothing here collides with the page's own */
  .lm-hint { color:var(--muted); font-size:0.85rem; margin:0 0 14px; line-height:1.5 }
  .lm-step { display:block; font-size:0.9rem; font-weight:600; color:var(--accent-text); margin:22px 0 6px }
  .lm-gpu { display:flex; gap:14px; align-items:center; background:var(--panel); border:1px solid var(--line); border-radius:8px; padding:12px 14px; margin-bottom:12px }
  .lm-opt { display:grid; grid-template-columns:22px 1fr auto; gap:10px; align-items:center; border:1px solid var(--line); border-radius:8px; padding:10px 14px; margin:8px 0; cursor:pointer }
  .lm-opt.sel { border-color:var(--accent); background:color-mix(in srgb, var(--accent) 8%, transparent) }
  .lm-opt input { margin:0 }
  .lm-muted { color:var(--muted); font-size:0.8rem }
  .lm-rm-title { display:block; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; margin-bottom:6px }
  .lm-speed { margin-top:6px; font-size:0.78rem; color:var(--muted) }
  .lm-speed .lm-pill { border-color:var(--line); color:var(--muted) } .lm-speed .lm-pill b { color:var(--ok) }
  .lm-row { display:grid; grid-template-columns:1fr 110px 170px 150px; gap:12px; align-items:center; border:1px solid var(--line); border-radius:8px; padding:12px 14px; margin:9px 0; background:var(--panel) }
  .lm-row > div:last-child { justify-self:end; text-align:right }
  .lm-name { font-weight:600; font-size:0.9rem; overflow-wrap:anywhere }
  .lm-meta { color:var(--muted); font-size:0.75rem; margin-top:2px; overflow-wrap:anywhere }
  .lm-pill { font-size:0.78rem; white-space:nowrap; display:inline-block }
  .lm-st { white-space:nowrap; font-size:0.9rem } .lm-st i { display:inline-block; width:9px; height:9px; border-radius:50%; margin-right:7px; background:var(--ok) }
  .lm-st i.warn { background:var(--warn) } .lm-st i.bad { background:var(--err) } .lm-st i.off { background:var(--muted) }
  .lm-ok { color:var(--ok) } .lm-warn { color:var(--warn-text) } .lm-bad { color:var(--err) } .lm-info { color:var(--info, #60a5fa) }
  .lm-bar { height:5px; background:var(--line); border-radius:3px; margin-top:6px; overflow:hidden; width:150px; margin-left:auto }
  .lm-bar i { display:block; height:5px; background:var(--accent) }
  .lm-engine-note { color:var(--warn-text); font-size:0.78rem; margin-top:6px; line-height:1.4 }
  .lm-adv { margin:10px 0 4px } .lm-adv summary { cursor:pointer; color:var(--accent-text); font-size:0.85rem }
  .lm-err { color:var(--err); font-size:0.78rem; margin-top:6px; line-height:1.4 }
  .lm-err.lm-top { margin:0 0 10px; min-height:1.5em }          /* the top line keeps its space, empty or not, so nothing moves (DESIGN.md) */
  .lm-folder { display:flex; gap:8px; align-items:center; flex-wrap:wrap; margin:0 0 6px }
  .lm-statusline { display:flex; gap:8px 14px; align-items:center; flex-wrap:wrap; margin:0 0 6px }
  .lm-statusline .lm-warn { font-size:0.8rem }
  .lm-statusline .lm-path { font-family:monospace; font-size:0.78rem; color:var(--accent-text); overflow-wrap:anywhere }
  .lm-folder .lm-path { font-family:monospace; font-size:0.78rem; color:var(--accent-text); overflow-wrap:anywhere }
  .lm-pick { background:var(--bg); border:1px solid var(--line); border-radius:8px; padding:14px; margin:8px 0 }
  .lm-form { background:var(--bg); border:1px solid var(--line); border-radius:8px; padding:14px; margin-top:10px }
  .lm-form label { display:block; color:var(--soft); font-size:0.8rem; margin:10px 0 4px }
  .lm-form .lm-line { display:flex; gap:8px }
  .lm-form input { flex:1; font-family:system-ui,sans-serif }
  .lm-link { color:var(--accent-text); cursor:pointer; text-decoration:underline }
  .lm-actions { text-align:right; margin-top:12px }
  /* Quieter model rows (Revision 4): icons after the name, one-line description, size under the button */
  .lm-mrow { display:grid; grid-template-columns:minmax(0,1fr) auto; gap:14px; align-items:center; border:1px solid var(--line); border-radius:8px; padding:12px 16px; margin:9px 0; background:var(--panel) }
  .lm-mrow .lm-meta { white-space:nowrap; overflow:hidden; text-overflow:ellipsis }
  .lm-act { display:flex; flex-direction:column; align-items:flex-end; gap:4px }
  /* "Pick a model" as a table (2026-10-26): every model is two lines (name, then description) with Size, Status and the buttons in their own fixed columns, like the Models tab */
  .lm-tbl { overflow-x:auto }
  .lm-tbl-in { min-width:44rem }
  .lm-trow, .lm-thead { display:grid; grid-template-columns:minmax(0,1fr) 5rem 11rem 12.5rem; gap:14px; align-items:center }
  .lm-trow { border:1px solid var(--line); border-radius:8px; padding:10px 16px; margin:8px 0; background:var(--panel); min-height:3.1rem }
  .lm-thead { padding:0 16px; color:var(--muted); font-size:0.75rem }
  .lm-thead span:nth-child(2), .lm-trow .lm-tsize { text-align:right }
  .lm-trow .lm-tsize { color:var(--muted); font-size:0.85rem; white-space:nowrap }
  .lm-trow .lm-meta { white-space:nowrap; overflow:hidden; text-overflow:ellipsis }
  .lm-trow .lm-name { white-space:nowrap; overflow:hidden; text-overflow:ellipsis }
  .lm-tst { min-width:0; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; font-size:0.85rem }
  .lm-tst .lm-bar { width:100%; margin:5px 0 0 }
  .lm-tslots { display:flex; justify-content:flex-end; gap:8px }
  .lm-tslot { width:6rem; display:flex; justify-content:flex-end }
  .lm-tslot button { min-width:5.5rem }
  .lm-size { color:var(--muted); font-size:0.72rem }
  /* Only status dots carry color: the eye icon is plain and muted, and one yellow dot says "heads up on fit" */
  .lm-ic { margin-left:7px; font-size:0.85rem; cursor:help; color:var(--muted) }
  .lm-dot { margin-left:7px; font-size:0.85rem; cursor:help; color:var(--warn) }
  .lm-legend { display:flex; gap:18px; flex-wrap:wrap; font-size:0.75rem; color:var(--muted); margin:2px 0 10px }
  .lm-legend .lm-ic, .lm-legend .lm-dot { margin:0 4px 0 0; cursor:default }
  /* Graphics memory card (Revisions 5 and 6) */
  .mem-head { display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap }
  .mem-head h3 { margin:0 }
  .mem-head select { max-width:100%; font-family:system-ui,sans-serif; font-size:0.85rem; padding:6px 10px }
  .mem-sub { color:var(--muted); font-size:0.8rem; margin-top:6px }
  .mem-live { color:var(--ok); font-size:0.72rem; margin-left:8px }
  .mem-bar { display:flex; height:22px; border-radius:6px; overflow:hidden; border:1px solid var(--line); margin:10px 0 8px }
  .mem-bar i { display:block; height:100% }
  .mem-key { display:flex; gap:16px; flex-wrap:wrap; font-size:0.78rem; color:var(--muted) }
  .mem-key span::before { content:""; display:inline-block; width:10px; height:10px; border-radius:2px; margin-right:6px; vertical-align:-1px; background:var(--c); outline:1px solid var(--line); outline-offset:-1px }
  .mem-key b { color:var(--text); font-weight:600 }
  .mem-tip { white-space:pre-line; font-size:0.8rem; color:var(--text); margin-top:8px }
  .mem-tip:empty { display:none }
  .mem-peak { font-size:0.8rem; color:var(--muted); margin-top:10px }
  .mem-peak b { color:var(--text) }
  .mem-peak button { font-size:0.72rem; padding:2px 9px; margin-left:6px }
  /* The Local device page as separate cards (2026-11-24, design/mockup-local-device-page.html): the Speeds page's card, header, count, tag and table styles (sk-*) are reused; only what is new is here (lc-*) */
  .sk-ch h3.sk-ct { margin:0; font-size:0.74rem; font-weight:700 }
  .lc-grow { flex:1 }
  .lc-meta { color:var(--muted); font-size:0.82rem }
  .lc-body { padding:12px 16px }
  .lc-body p { margin:0 0 8px }
  .lc-sm { color:var(--muted); font-size:0.85rem }
  .sk-ch { flex-wrap:wrap }
  .lc-row { display:flex; justify-content:space-between; align-items:center; gap:10px 16px; flex-wrap:wrap; padding:12px 16px; border-bottom:1px solid var(--line) }
  .lc-main { min-width:0; flex:1 1 20rem }
  .lc-l1 { display:flex; align-items:center; gap:8px; flex-wrap:wrap }
  .lc-nm { font-weight:600 }
  .lc-l2 { display:flex; align-items:center; gap:4px 14px; flex-wrap:wrap; margin-top:3px }
  .lc-warnslot { min-height:1.45em; margin-top:2px }          /* the row's warning space, kept when empty: "Running out of room" or "Large SkyrimNet prompt" never moves the rows below */
  .lc-warnslot .mp-wl { margin:0; font-size:0.84rem; white-space:nowrap; overflow:hidden; text-overflow:ellipsis }
  .lc-l2 .lm-speed { margin:0; display:inline-flex; align-items:center; gap:8px; flex-wrap:wrap }
  .lc-rt { display:flex; align-items:center; gap:12px; flex-wrap:wrap; font-variant-numeric:tabular-nums }
  .lc-size { color:var(--muted); font-size:0.88rem; white-space:nowrap }
  /* The Local device tab's two tabs (design/mockup-local-device-page.html, round 3): the Graphics memory card and the tabs stay under the page's pinned top; one attribute on the pane says which half shows. */
  .ld-pin { position:sticky; top:var(--pin-h, 0px); z-index:30; background:var(--bg); padding-top:10px }
  .ld-pin .sk-card { margin:0 }
  .nv-tabs.ld-tabs button:hover { background:none; color:var(--text) }
  #paneLocal[data-ld="run"] .ld-get, #paneLocal[data-ld="get"] .ld-run { display:none }
  /* Your local models: the warning space sits inside the row's bottom edge, and the buttons right of each cog have fixed widths so every cog is in one column */
  #lmYours .lc-row { position:relative; padding:19px 16px }
  #lmYours .lc-warnslot { position:absolute; left:16px; right:16px; bottom:0; margin:0; min-height:0 }
  #lmYours .lc-cog, #lmYours .lc-act, #lmYours .lc-rm { display:inline-flex; justify-content:center; flex:none }
  #lmYours .lc-cog { width:2.6rem } #lmYours .lc-act { width:7rem } #lmYours .lc-rm { width:5.5rem }
  #lmYours .lc-act button, #lmYours .lc-rm button { width:100% }
  .lc-tbl tr.ov-group td { background:color-mix(in srgb, var(--text) 4%, var(--panel)); color:var(--soft); font-size:0.76rem; letter-spacing:0.04em; text-transform:uppercase; padding:7px 14px }
  .lc-del { color:var(--muted) }
  .lc-del:hover, .lc-del:focus-visible { color:var(--err); border-color:color-mix(in srgb, var(--err) 50%, var(--line)); background:color-mix(in srgb, var(--err) 8%, transparent) }
  .lc-foot { padding:11px 16px; background:var(--panel2, var(--bg)); border-top:1px solid var(--line); color:var(--muted); font-size:0.82rem }
  .lc-warn { border-color:var(--warn); color:var(--warn-text, var(--warn)); background:none; font-weight:600 }
  .lc-tbl td .lc-nm { margin-bottom:2px }
  .lc-tbl td.num { width:1%; white-space:nowrap }
  .lc-stcell { display:flex; align-items:center; justify-content:space-between; gap:10px 14px; flex-wrap:wrap }
  .lc-sttxt { min-width:7rem; flex:1 1 7rem }
  .lc-btns { display:flex; gap:8px; flex-wrap:wrap }
  .lc-fold { padding:0 16px }
  .lc-fold > summary { cursor:pointer; padding:12px 0; color:var(--body, var(--text)); list-style:none; font-size:0.9rem }
  .lc-fold > summary::-webkit-details-marker { display:none }
  .lc-fold > summary::before { content:"\25B8"; color:var(--muted); margin-right:8px }
  .lc-fold[open] > summary::before { content:"\25BE" }
  .lc-fold > summary:focus-visible { outline:2px solid var(--accent); outline-offset:2px }
  .lc-fold > :not(summary) { padding-bottom:12px }
  .lc-eng-ok { display:inline-flex; align-items:center; gap:7px; font-size:0.85rem; white-space:nowrap }
  .lc-eng-ok i { width:9px; height:9px; border-radius:50%; background:var(--muted); display:inline-block }          /* grey: installed is not running */
  .lc-card-body-gpu { margin:8px 0 }
  @media (max-width:700px) { .lm-row { grid-template-columns:1fr } .lm-row > div:last-child { justify-self:start; text-align:left } .lm-bar { margin-left:0 } }
"""

LOCAL_MODELS_CARD_HTML = """
  <div id="ldTop"></div>
  <div class="ld-pin" id="ldPin">
    <div class="sk-card" id="memCard" style="display:none"></div>
    <div class="nv-tabs ld-tabs" role="tablist"><button type="button" role="tab" id="ldTabRun" class="on" aria-selected="true" onclick="ldPick('run')">Run &amp; performance</button><button type="button" role="tab" id="ldTabGet" aria-selected="false" onclick="ldPick('get')">Get models</button></div>
  </div>
  <div id="localCard">
    <p class="lm-hint ld-get">Run AI models on your own graphics card. Free, private, and no internet needed once they're downloaded. <span class="hp-how"><a onclick="openHelp('local')">How do I set this up?</a></span></p>
    <div id="lmMain"><div class="lm-muted">Looking at this device…</div></div>
  </div>
"""

LOCAL_MODELS_JS = models_off.js_words("LM_OFF") + r"""// ---------------- Local models card ----------------
// Built to design/dashboard-local-models-mockup.html. Polls /config/local-models while anything is
// downloading or loading, and re-fetches after every action so what's on screen is always what the
// proxy really has.
let lmState = null;
let lmSpeeds = {};
let lmPickedEngine = null;
let lmSkipPicked = false;               // the fourth choice on the first-time card; lmPickedEngine keeps the last real pick for when the person comes back
let lmEngUpdate = null, lmEngUpdateAsked = false;   // the answer to "is a newer engine available": asked again each time the tab opens and after any engine change (the server keeps the half-hour network check)
let lmAddOpen = false;
let lmPollTimer = null;
const lmAddForm = { path: '', mmproj: '' };

function esc(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}
// A value headed for an inline onclick="...('HERE')" -- quotes and backslashes can't survive there.
function jsq(s) { return esc(String(s == null ? '' : s).replace(/[\\']/g, '')); }
// MultiProxy's own question pop-up (the Other devices / Voice dialogs' look), never the browser's "127.0.0.1:8000 says" box.
// ownAsk(question, actionLabel) resolves true on the action button, false on Cancel, Esc or a click outside. Focus starts on Cancel,
// so Enter right away is the safe answer; Enter on the action button (or anywhere else in the pop-up) confirms.
function ownAsk(question, actionLabel, opts) {          // opts.lines: the question comes in lines and "- " bullets (mpLines); its box keeps one size and scrolls. opts.lead: words written "Lead-in · details" (mpWarnText)
  return new Promise(resolve => {
    const wrap = document.createElement('div');
    wrap.className = 'op-modal';
    wrap.innerHTML = '<div class="op-modal-box" role="alertdialog" aria-modal="true" style="width:min(460px,100%)"><div class="op-confirm" id="ownAskText"></div>' +
      '<div class="op-btns" style="justify-content:flex-end"><button class="ghost" id="ownAskCancel">Cancel</button><button id="ownAskGo"></button></div></div>';
    const text = wrap.querySelector('#ownAskText');
    if (opts && opts.lines) { text.className = 'op-confirm op-lines'; text.innerHTML = mpLines(question); } else if (opts && opts.lead) text.innerHTML = mpWarnText(question); else text.textContent = question;          // opts.lead: "Lead-in · details"
    wrap.querySelector('#ownAskGo').textContent = actionLabel;
    const prevFocus = document.activeElement;
    const done = ans => { document.removeEventListener('keydown', onKey, true); wrap.remove(); if (prevFocus && prevFocus.focus) try { prevFocus.focus(); } catch (e) {} resolve(ans); };
    const onKey = ev => {
      if (ev.key === 'Escape') { ev.preventDefault(); ev.stopPropagation(); done(false); }
      else if (ev.key === 'Enter' && !(ev.target && ev.target.tagName === 'BUTTON')) { ev.preventDefault(); done(true); }
    };
    document.addEventListener('keydown', onKey, true);
    wrap.addEventListener('click', ev => { if (ev.target === wrap) done(false); });
    wrap.querySelector('#ownAskCancel').onclick = () => done(false);
    wrap.querySelector('#ownAskGo').onclick = () => done(true);
    document.body.appendChild(wrap);
    wrap.querySelector('#ownAskCancel').focus();
  });
}
// The Remove question for a downloaded model: ONE pop-up, a title, one plain line and three buttons on the right (Cancel, Remove keeping the files, Remove deleting them).
// Nothing happens until a button is pressed; Esc, a click outside and Cancel all mean Cancel. Resolves 'keep', 'delete' or false.
function ownAskRemove(title, line, keepLabel, deleteLabel, usedBy) {
  return new Promise(resolve => {
    const wrap = document.createElement('div');
    wrap.className = 'op-modal';
    wrap.innerHTML = '<div class="op-modal-box" role="alertdialog" aria-modal="true" style="width:min(520px,100%)"><div class="op-confirm"><b id="ownRmTitle" class="lm-rm-title"></b><div id="ownRmUsed"></div><div id="ownRmLine"></div></div>' +
      '<div class="op-btns" style="justify-content:flex-end"><button class="ghost" id="ownRmCancel">Cancel</button><button id="ownRmKeep"></button><button class="ghost" id="ownRmDelete"></button></div></div>';
    wrap.querySelector('#ownRmTitle').textContent = title;
    wrap.querySelector('#ownRmLine').textContent = line;
    wrap.querySelector('#ownRmKeep').textContent = keepLabel;
    if (deleteLabel) wrap.querySelector('#ownRmDelete').textContent = deleteLabel; else wrap.querySelector('#ownRmDelete').remove();
    if (usedBy && usedBy.length) {                         // a model jobs use: the one short warning line, the job names on hover
      const w = wrap.querySelector('#ownRmUsed');
      w.style.margin = '0 0 6px'; w.innerHTML = mpWarn(LM_REMOVE_WORDS.inUse, { cls: 'lm-warn', title: usedBy.join(', ') });
    }
    const prevFocus = document.activeElement;
    const done = ans => { document.removeEventListener('keydown', onKey, true); wrap.remove(); if (prevFocus && prevFocus.focus) try { prevFocus.focus(); } catch (e) {} resolve(ans); };
    const onKey = ev => { if (ev.key === 'Escape') { ev.preventDefault(); ev.stopPropagation(); done(false); } };
    document.addEventListener('keydown', onKey, true);
    wrap.addEventListener('click', ev => { if (ev.target === wrap) done(false); });
    wrap.querySelector('#ownRmCancel').onclick = () => done(false);
    wrap.querySelector('#ownRmKeep').onclick = () => done('keep');
    if (deleteLabel) wrap.querySelector('#ownRmDelete').onclick = () => done('delete');
    document.body.appendChild(wrap);
    wrap.querySelector('#ownRmCancel').focus();
  });
}
// A visible "Start here" list (steps_ui.py's one look, the same as the Providers tab's).
function lmSteps(steps) {
  return mpCard(steps, { title: 'Start here', name: 'local-models' });
}
function lmFmt(bytes) { return bytes >= 1e8 ? (bytes / 1e9).toFixed(1) + ' GB' : Math.round(bytes / 1e6) + ' MB'; }

async function lmPost(url, body) {
  const r = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) });
  let data = {};
  try { data = await r.json(); } catch (e) {}
  if (!r.ok) { const e = new Error(data.detail || ('Something went wrong (' + r.status + ')')); e.code = data.code; e.status = r.status; e.data = data; throw e; }
  return data;
}

var ldFrom = '';                    // the tab that was showing before this one (showMainTab sets it)
function lmOpened() {               // the Local models tab was opened
  lmEngUpdateAsked = false;
  const from = ldFrom;
  if (from !== 'local' && from !== 'help') ldDecide = true;          // (coming back from Help keeps the tab it was on)
  let kept = null; try { kept = window.sessionStorage.getItem(LD_RELOAD); window.sessionStorage.removeItem(LD_RELOAD); } catch (e) {}          // a page that reloaded itself goes back to where it was
  if (kept) ldShow(kept); else ldDefault();
  lmRefresh(); if (typeof fmemOpened === 'function') fmemOpened();
}
// ---------------- Run & performance | Get models ----------------
// Opening the tab picks one (Get models when no local model is installed); after that only the person, or a link to a section, changes it.
const LD_RELOAD = 'mpReloadLd';
const LD_PART = { lmPick: 'get', lmEngine: 'get', localCard: 'get', lmYours: 'run', lsDeviceCard: 'run', fmemCard: 'run' };          // which tab each section is on
let ldTab = 'run', ldDecide = true;
function ldShow(tab) {
  ldTab = tab === 'get' ? 'get' : 'run'; ldDecide = false;
  const pane = document.getElementById('paneLocal');
  if (pane && pane.setAttribute) pane.setAttribute('data-ld', ldTab);
  for (const [id, key] of [['ldTabRun', 'run'], ['ldTabGet', 'get']]) {
    const b = document.getElementById(id);
    if (b && b.classList) { b.classList.toggle('on', key === ldTab); b.setAttribute('aria-selected', key === ldTab ? 'true' : 'false'); }
  }
}
function ldDefault() { if (ldDecide && lmState && lmState.installed) ldShow(lmState.installed.length ? 'run' : 'get'); }
// A click on a tab: the new half starts at its top, right under the pinned part.
function ldPick(tab) {
  ldShow(tab);
  try {
    const top = document.getElementById('ldTop'), pin = typeof mpPinH === 'function' ? mpPinH() : 0;
    if (top && top.getBoundingClientRect().top < pin) window.scrollTo(0, top.getBoundingClientRect().top + (window.pageYOffset || 0) - pin);
  } catch (e) {}
}
// A link from somewhere else to a section: the right tab first, then the section just under the pinned part.
function ldGoto(id) {
  ldShow(LD_PART[id] || ldTab);
  setTimeout(() => {
    try {
      const el = document.getElementById(id) || document.getElementById('localCard'), pin = document.getElementById('ldPin');
      if (!el || !el.getBoundingClientRect) return;
      const over = (typeof mpPinH === 'function' ? mpPinH() : 0) + (pin ? pin.offsetHeight : 0) + 8;
      window.scrollTo({ top: Math.max(0, el.getBoundingClientRect().top + (window.pageYOffset || 0) - over), behavior: 'smooth' });
    } catch (e) {}
  }, 80);
}
async function lmRefresh() {
  try {
    lmState = await (await fetch('/config/local-models')).json();
  } catch (e) { if (mpIsGone(e && e.message)) mpGoneSeen(); lmSchedule(); return; }          // (the box over the page says so: steps_ui mpGoneShow)
  if (lmTopMsg() === MP_GONE) lmClearError();             // (an older page's own line, if any, goes too)
  try {
    const sp = await (await fetch('/config/local-models/speeds')).json();
    lmSpeeds = {};
    for (const m of (sp.models || [])) lmSpeeds[m.id] = m;
  } catch (e) {}
  if (lmPickedEngine == null || !lmState.engine.options.some(o => o.kind === lmPickedEngine)) {
    const rec = lmState.engine.options.find(o => o.recommended) || lmState.engine.options[0];
    lmPickedEngine = rec ? rec.kind : null;
  }
  lmRender();
  lmSchedule();
  if (typeof lsSync === 'function') lsSync();         // the settings screens (local_settings_ui.py)
}

function lmSpeedLine(id) {
  const m = lmSpeeds[id];
  if (!m) return '';
  const was = m.previous ? ' (was ' + Math.round(m.previous.tokensPerSecond) + ' before the last change)' : '';
  if (m.state !== 'ok' && m.state !== 'not_reported' && !was) return '';          // nothing recorded yet: no line at all
  if (m.state === 'ok') {
    return '<div class="lm-speed"><span class="lm-pill"><b>' + Math.round(m.tokensPerSecond) + '</b> tokens/s · last ' + m.requests + ' request' + (m.requests === 1 ? '' : 's') + '</span>' + esc(was) + '</div>';
  }
  return '<div class="lm-speed"><span class="lm-muted">' + (m.state === 'not_reported' ? 'Not reported' : 'Not enough requests yet') + esc(was) + '</span></div>';
}

function lmBusy() {
  if (!lmState) return false;
  const e = lmState.engine.download;
  if (e && e.state === 'running') return true;
  if (lmState.catalog.some(m => m.download && m.download.state === 'running')) return true;
  return lmState.installed.some(m => m.state === 'starting');
}
function lmSchedule() {
  clearTimeout(lmPollTimer);
  lmPollTimer = setTimeout(async () => { if (document.hidden) { lmSchedule(); return; } await lmRefresh(); lmProviderPillRefresh(); }, lmBusy() ? 1200 : 6000);
}

async function lmProviderPillRefresh() {
  try {
    providerEntryUpdate('local', await (await fetch('/config/local-models/provider')).json());   // (chips and Quick Test's lists follow)
  } catch (e) {}
}

async function lmAct(fn) {
  let err = null;
  try { await fn(); } catch (e) { err = e.message; }
  lmEngUpdateAsked = false;              // an install, update, removal or switch may have changed the engine: ask again
  await lmRefresh();
  if (err) lmShowError(err);
  lmProviderPillRefresh();
}
// The line at the top of the page (a warning line: "Lead-in · details", drawn by steps_ui.py's mpWarn; the words are kept for the next redraw). Its space is always reserved, so
// nothing below moves when it comes or goes (DESIGN.md). A request that never reached MultiProxy says so (steps_ui MP_GONE); an empty message is never drawn.
function lmShowError(msg) {
  const box = document.getElementById('lmTopError');
  if (!box) return;
  msg = String(msg == null ? '' : msg).trim();
  if (mpIsGone(msg) || msg === MP_GONE) { mpGoneSeen(); return; }          // a request that never reached MultiProxy: the one box over the page says so, not a second one here
  if (!msg) { lmClearError(); return; }
  box.innerHTML = LM_STATUS_WORDS.indexOf(msg) >= 0 ? '<span class="lm-muted">' + esc(msg) + '</span>' : mpWarn(msg, { err: true });
  box.dataset.msg = msg;
}
function lmClearError() { const box = document.getElementById('lmTopError'); if (box) { box.innerHTML = ''; box.dataset.msg = ''; } }
function lmTopMsg() { const box = document.getElementById('lmTopError'); return (box && box.dataset.msg) || ''; }
// Answers that are a plain status, not an error (Gemini, 2026-12-04): shown muted, without the red line. The words come from the server as they are here.
const LM_STATUS_WORDS = ["There's no downloaded engine on this PC.", 'There are no paused downloads here.', 'You already have the newest version.'];

async function lmChooseFolder() {
  const r = await lmPost('/config/local-models/pick-folder');
  if (!r.path) return false;
  await lmPost('/config/local-models/folder', { path: r.path });
  return true;
}
async function lmEnsureFolder() {
  if (lmState && lmState.folder) return true;
  return await lmChooseFolder();
}

// Before a download on THIS device, ask whether there is graphics memory to spare (download_room.py). Only advice: when the answer is "not much", the amber line shows beside the
// Download button with Cancel and Download anyway. Nothing about the answer is remembered, and a reading that can't be taken never warns.
// The wording lives in download_room.WORDS; the line itself comes from the server.
const LM_ROOM_WORDS = { go: 'Download anyway', cancel: 'Cancel' };
let lmRoom = null;                                         // { key: 'engine' | 'model:<id>', line, go } while a warning is showing
async function lmGuarded(key, url, go) {
  let r = {};
  try { r = await (await fetch(url)).json(); } catch (e) {}
  if (r && r.warn && r.line) { lmRoom = { key, line: r.line, go }; lmRender(); return; }
  lmRoom = null;
  go();
}
function lmRoomGo() { const g = lmRoom && lmRoom.go; lmRoom = null; lmRender(); if (g) g(); }
function lmRoomCancel() { lmRoom = null; lmRender(); }
// A red error line: words that lead with their own short heading ("Lead · details", as another device's Courier sends them) are one warning line (steps_ui.mpWarn); others as before.
function lmErrLine(text) { return String(text || '').indexOf(' · ') > 0 ? mpWarn(text, { err: true, cls: 'lm-err' }) : '<div class="lm-err">' + esc(text) + '</div>'; }
function lmRoomLine(key) {
  if (!lmRoom || lmRoom.key !== key) return '';
  return '<div class="lm-statusline">' + mpWarn(lmRoom.line, { tag: 'span', cls: 'lm-warn' }) + '<span style="margin-left:auto"><button class="ghost" onclick="lmRoomCancel()">' + LM_ROOM_WORDS.cancel +
    '</button> <button onclick="lmRoomGo()">' + LM_ROOM_WORDS.go + '</button></span></div>';
}
function lmDownloadEngineNow() {
  lmAct(async () => {
    if (!(await lmEnsureFolder())) return;
    await lmPost('/config/local-models/engine/download', { kind: lmPickedEngine });
  });
}
function lmDownloadEngine() { lmGuarded('engine', '/config/local-models/room?what=engine', lmDownloadEngineNow); }
function lmDownloadModelNow(id) {
  lmAct(async () => {
    if (!(await lmEnsureFolder())) return;
    await lmPost('/config/local-models/model/download', { id });
  });
}
function lmDownloadModel(id) { lmGuarded('model:' + id, '/config/local-models/room?what=model&id=' + encodeURIComponent(id), () => lmDownloadModelNow(id)); }
function lmCancel(key) { lmAct(() => lmPost('/config/local-models/cancel', { key })); }
function lmPause(key) { lmAct(() => lmPost('/config/local-models/pause', { key })); }
function lmResume(key) { lmAct(() => lmPost('/config/local-models/resume', { key })); }
function lmStop(id) { lmAct(() => lmPost('/config/local-models/stop', { id })); }
function lmStart(id) { lmAct(() => lmPost('/config/local-models/start', { id })).then(() => { if (typeof mpBeat === 'function') mpBeat(); }); }          // (a Start that cannot fit: the pop-up at once)
// Too many models, or a Start refused for lack of room (gpu_guard.OverloadWatch): one pop-up, on whatever tab is showing. It comes with the page's check-in (/alive, steps_ui mpBeat) until OK is pressed once.
const LM_OVERLOAD_WORDS = { title: 'Too many models loaded', text: 'MultiProxy stopped your local models to keep your PC from locking up. Start them again one at a time.', ok: 'OK' };
// `refused`: a person's Start that did not fit, so nothing was stopped. (A device that does not say which gets the words above.)
const LM_NO_ROOM_WORDS = { title: 'Not enough room', text: "There isn't enough free memory to load this model. Shut down another one, then press **Start**.", ok: 'OK' };
let lmOverloadOpen = false;
function lmOverload(n) {
  if (!n || lmOverloadOpen) return;
  lmOverloadOpen = true;
  const words = n.refused ? LM_NO_ROOM_WORDS : LM_OVERLOAD_WORDS;
  const wrap = document.createElement('div');
  wrap.className = 'op-modal';
  wrap.innerHTML = '<div class="vc-dialog" role="alertdialog" aria-modal="true" tabindex="-1"><h3 id="lmOverTitle"></h3><p id="lmOverText"></p><ul id="lmOverList" style="margin:0;max-height:40vh;overflow:auto"></ul>' +
    '<div class="vc-ft"><button class="primary" id="lmOverOk"></button></div></div>';
  wrap.querySelector('#lmOverTitle').textContent = words.title;
  wrap.querySelector('#lmOverText').innerHTML = words.text.replace(/\*\*(.+?)\*\*/g, '<b>$1</b>');          // (our own words, never a model's name)
  const list = wrap.querySelector('#lmOverList');
  for (const name of n.models || []) { const li = document.createElement('li'); li.textContent = name; list.appendChild(li); }
  wrap.querySelector('#lmOverOk').textContent = words.ok;
  const prevFocus = document.activeElement;
  const done = async () => {
    document.removeEventListener('keydown', onKey, true); wrap.remove(); if (prevFocus && prevFocus.focus) try { prevFocus.focus(); } catch (e) {}
    try { await lmPost('/config/overload/seen', { marks: n.marks }); } catch (e) {}
    lmOverloadOpen = false;
  };
  const onKey = ev => { if (ev.key === 'Escape') { ev.preventDefault(); ev.stopPropagation(); done(); } };
  document.addEventListener('keydown', onKey, true);
  wrap.querySelector('#lmOverOk').onclick = done;
  document.body.appendChild(wrap);
  wrap.querySelector('#lmOverOk').focus();
}
// Every button of the screens below goes through here: sc is 'this' (this PC) or a paired PC's id (other_pcs_ui.py's opLmDo sends it to that PC's Courier).
function lmDo(sc, verb, a, b, c, d) {
  if (sc && sc !== 'this') return opLmDo(sc, verb, a, b, c, d);
  const f = { download: lmDownloadModel, cancel: lmCancel, pause: lmPause, resume: lmResume, start: lmStart, stop: lmStop, remove: lmRemove, addKept: lmAddKept, deleteKept: lmDeleteKept,
              updateEngine: lmUpdateEngine, useEngine: lmUseEngine, addToggle: lmToggleAdd }[verb];
  return f(a, b, c, d);
}
const LM_REMOVE_WORDS = {
  title: n => 'Remove ' + n + '?',
  own: 'Your file stays where it is.',
  keepLine: size => 'The files use ' + size + '. Keep them to add the model back or copy it to another PC without downloading it again.',
  keep: 'Remove, keep files', del: 'Remove, delete files', remove: 'Remove',
  deleteAsk: (n, size) => 'Delete ' + n + ' from this PC? Frees ' + size + ', and you can download it again later.', deleteGo: 'Delete',
  kept: 'On this PC', add: 'Add', delete: 'Delete', inUse: 'In use',
};
// The one Remove question, shared by the Local device tab and the Models tab. Resolves { deleteFiles } or null (Cancel). `usedBy` (job names) adds the short "In use" warning line.
async function lmRemoveFlow(id, name, custom, sizeText, usedBy) {
  if (custom) {
    const ok = await ownAskRemove(LM_REMOVE_WORDS.title(name), LM_REMOVE_WORDS.own, LM_REMOVE_WORDS.remove, null, usedBy);
    return ok ? { deleteFiles: false } : null;
  }
  const answer = await ownAskRemove(LM_REMOVE_WORDS.title(name), LM_REMOVE_WORDS.keepLine(sizeText), LM_REMOVE_WORDS.keep, LM_REMOVE_WORDS.del, usedBy);
  return answer ? { deleteFiles: answer === 'delete' } : null;
}
function lmRemove(id, name, custom, sizeText) {
  lmRemoveFlow(id, name, custom, sizeText, []).then(r => { if (r) lmAct(() => lmPost('/config/local-models/remove', r.deleteFiles ? { id, deleteFiles: true } : { id })); });
}
// Uninstall the engine from this PC: the same pop-up as the other programs' Uninstall (a title, a plain line, Cancel on the left, the normal Uninstall on the right),
// plus one unticked box for the downloaded models. Resolves { deleteModels } or null (Cancel, Esc, a click outside).
const LM_ENGINE_UN_WORDS = {
  title: 'Uninstall the model engine (llama.cpp)?',
  body: (freed) => (freed > 0 ? 'Frees about ' + lmFmt(freed) + ' and stops' : 'Stops') + ' running models; your downloaded models stay. Loading a model installs it again.',
  models: (size) => 'Also delete my downloaded models' + (size > 0 ? ' (' + lmFmt(size) + ')' : ''),
  go: 'Uninstall',
};
function ownAskUninstallEngine(freed, modelsBytes) {
  return new Promise(resolve => {
    const wrap = document.createElement('div');
    wrap.className = 'op-modal';
    wrap.innerHTML = '<div class="vc-dialog" role="alertdialog" aria-modal="true" tabindex="-1"><h3 id="ownUeTitle"></h3><p id="ownUeBody"></p>' +
      (modelsBytes > 0 ? '<label class="lm-muted" style="display:flex;gap:8px;align-items:center;margin:0 0 10px"><input type="checkbox" id="ownUeModels"><span id="ownUeModelsText"></span></label>' : '') +
      '<div class="vc-ft"><button class="ghost" id="ownUeCancel">Cancel</button><button class="primary" id="ownUeGo"></button></div></div>';
    wrap.querySelector('#ownUeTitle').textContent = LM_ENGINE_UN_WORDS.title;
    wrap.querySelector('#ownUeBody').textContent = LM_ENGINE_UN_WORDS.body(freed);
    if (modelsBytes > 0) wrap.querySelector('#ownUeModelsText').textContent = LM_ENGINE_UN_WORDS.models(modelsBytes);
    wrap.querySelector('#ownUeGo').textContent = LM_ENGINE_UN_WORDS.go;
    const prevFocus = document.activeElement;
    const done = ans => { document.removeEventListener('keydown', onKey, true); wrap.remove(); if (prevFocus && prevFocus.focus) try { prevFocus.focus(); } catch (e) {} resolve(ans); };
    const onKey = ev => { if (ev.key === 'Escape') { ev.preventDefault(); ev.stopPropagation(); done(null); } };
    document.addEventListener('keydown', onKey, true);
    wrap.addEventListener('click', ev => { if (ev.target === wrap) done(null); });
    wrap.querySelector('#ownUeCancel').onclick = () => done(null);
    wrap.querySelector('#ownUeGo').onclick = () => { const box = wrap.querySelector('#ownUeModels'); done({ deleteModels: !!(box && box.checked) }); };
    document.body.appendChild(wrap);
    wrap.querySelector('#ownUeCancel').focus();
  });
}
// Refused up front while the decision model runs on this engine (local_models.engine_used_by): one amber line under the button, nothing asked, stopped or removed.
let lmEngUnRefused = false;
function lmEngUnLine(eng) {
  const users = (eng && eng.usedBy) || [];
  if (!users.length) { lmEngUnRefused = false; return ''; }
  return lmEngUnRefused ? '<div class="lm-statusline">' + mpWarn('Engine still in use · The ' + users[0] + ' on this PC uses this engine. Shut it down on the **Decisions** tab first.', { tag: 'span', cls: 'lm-warn' }) + '</div>' : '';
}
function lmAskUninstallEngine() {
  const e = (lmState && lmState.engine) || {};
  if ((e.usedBy || []).length) { lmEngUnRefused = true; lmRender(); return; }
  ownAskUninstallEngine(e.diskBytes || 0, e.modelsBytes || 0).then(r => { if (r) lmAct(() => lmPost('/config/local-models/engine/uninstall', r.deleteModels ? { deleteModels: true } : {})); });
}
function lmAddKept(id) { lmAct(() => lmPost('/config/local-models/add-kept', { id })); }
function lmDeleteKept(id, name, sizeText) {
  ownAsk(LM_REMOVE_WORDS.deleteAsk(name, sizeText), LM_REMOVE_WORDS.deleteGo).then(ok => { if (ok) lmAct(() => lmPost('/config/local-models/delete-kept', { id })); });
}

async function lmBrowse(which) {
  try {
    const r = await lmPost('/config/local-models/pick-file');
    if (r.path) { lmAddForm[which] = r.path; document.getElementById(which === 'path' ? 'lmAddPath' : 'lmAddMm').value = r.path; }
  } catch (e) { lmShowError(e.message); }
}
function lmAddSubmit() {
  lmAddForm.path = document.getElementById('lmAddPath').value;
  lmAddForm.mmproj = document.getElementById('lmAddMm').value;
  lmAct(async () => {
    await lmPost('/config/local-models/add', lmAddForm);
    lmAddOpen = false; lmAddForm.path = ''; lmAddForm.mmproj = '';
  });
}
function lmToggleAdd() { lmAddOpen = !lmAddOpen; lmRender(); }
function lmEngineOption(o) {
  const sel = !lmSkipPicked && o.kind === lmPickedEngine;
  return '<label class="lm-opt' + (sel ? ' sel' : '') + '" onclick="lmPickEngine(\'' + jsq(o.kind) + '\')">' +
         '<input type="radio" name="lmEngine"' + (sel ? ' checked' : '') + '>' +
         '<div><b>' + esc(o.label) + '</b>' +
         '<div class="lm-muted">' + esc(o.blurb) + '</div></div><div class="lm-muted">' + lmFmt(o.sizeBytes) + '</div></label>';
}
// Installed engine: a newer numbered build (only when one exists), and the Advanced faster versions. Nothing changes until a button here is pressed.
async function lmCheckEngineUpdate() {
  if (lmEngUpdateAsked) return;
  lmEngUpdateAsked = true;
  try {
    const r = await (await fetch('/config/local-models/engine/update')).json();
    const changed = JSON.stringify(r) !== JSON.stringify(lmEngUpdate);
    lmEngUpdate = r;
    if (changed) lmRender();
  } catch (e) {}
}
function lmUpdateEngine() { return lmAct(async () => { await lmPost('/config/local-models/engine/update'); lmEngUpdate = null; }); }
function lmBuildNumber(tag) { const m = /(\d+)/.exec(String(tag == null ? '' : tag)); return m ? parseInt(m[1], 10) : 0; }
function lmUseEngine(kind) { lmAct(async () => { await lmPost('/config/local-models/engine/download', { kind }); }); }
function lmEngineUpdateInline(s) {
  const remote = s.scope && s.scope !== 'this';
  if (remote && s.engineUpdating) return s.engineNote ? '<div class="lm-statusline"><span class="lm-muted">' + esc(s.engineNote) + '</span></div>' : '';          // (the row itself says Updating...: no button, no other line)
  if (!remote) lmCheckEngineUpdate();
  const upd = remote ? s.engineUpdate : lmEngUpdate;
  if (!(upd && upd.available)) return '';
  if (s.engine && lmBuildNumber(upd.build) <= lmBuildNumber(s.engine.build)) return '';       // never for the build already installed (or an older one)
  if (remote) {
    const f = s.engineFail, fail = f ? '<div class="lm-statusline">' + mpWarn(f.why === 'get' ? "Couldn't download engine · That device couldn't get `" + f.build + '`. Try again, or check its internet connection.'
      : "Update Courier first · Couldn't update to `" + f.build + '` yet. Update Courier on that device first.', { tag: 'span', cls: 'lm-warn' }) + '</div>' : '';
    const how = upd.how || 'button', line = how === 'plain' ? mpWarn('Update Courier first · Newer engine `' + upd.build + '` is available. Update Courier on that device first.', { tag: 'span', cls: 'lm-warn' })
      : '<span class="lm-muted">' + esc('Engine update available · Newer engine ' + upd.build + ' is available.') + '</span>';          // (an update on offer is a plain status, Gemini 2026-12-04)
    if (how === 'plain') return '<div class="lm-statusline">' + line + '</div>' + fail;
    const btn = how === 'courierFirst' ? '<button class="outline" style="margin-left:auto" onclick="ucStart(\'' + jsq(s.scope) + '\')">Update the Courier first</button>'
      : '<button class="outline" style="margin-left:auto" onclick="lmDo(\'' + jsq(s.scope) + '\', \'updateEngine\')">Update engine</button>';
    return '<div class="lm-statusline">' + line + btn + '</div>' + fail;
  }
  return '<div class="lm-statusline">' + '<span class="lm-muted">' + esc('Engine update available · A newer llama.cpp version is available (' + upd.build + ', ' + lmFmt(upd.sizeBytes) + ').') + '</span>' + '<button class="outline" style="margin-left:auto" onclick="lmDo(\'' + jsq(s.scope || 'this') + '\', \'updateEngine\')">Update llama.cpp</button></div>';
}
function lmInstalledEngineExtras(eng, sc) {
  let h = '';
  const dl = eng.download;
  if (dl && (dl.state === 'running' || dl.state === 'paused')) return '<div class="lm-row" style="grid-template-columns:1fr auto"><div><div class="lm-name">' + (dl.state === 'paused' ? 'The software download' : 'Downloading the software…') + '</div></div><div>' + lmDlBlock(dl, 'engine', sc) + '</div></div>';
  if (dl && dl.state === 'error') h += mpWarn(dl.error, { err: true, cls: 'lm-err' });
  const onFast = eng.options.some(x => x.kind === eng.kind && x.advanced);
  const others = eng.options.filter(o => o.kind !== eng.kind && (o.advanced || (onFast && o.kind === 'vulkan')));
  if (others.length) {
    h += '<details class="lm-adv"' + mpFoldAttrs('lm-switch:' + sc) + '><summary>Advanced: switch version</summary>' + others.map(o =>
      '<div class="lm-muted" style="margin:8px 0"><b>' + esc(o.label) + '</b> (' + lmFmt(o.sizeBytes) + '). ' + esc(o.blurb) + ' <button class="ghost" onclick="lmDo(\'' + jsq(sc) + '\', \'useEngine\', \'' + jsq(o.kind) + '\')">Use this one</button></div>').join('') + '</details>';
  }
  return h;
}
function lmPickEngine(kind) { lmPickedEngine = kind; lmSkipPicked = false; lmRender(); }
// "Skip local installation": the fourth choice on the first-time card (same row look as the versions, no size). Skip saves the setting and the page tidies itself (lmDeviceHtml, local_settings_ui.py).
const LM_SKIP_WORDS = { title: 'Skip local installation', blurb: 'Use a cloud provider or another device instead.', button: 'Skip', off: 'Local models are off on this device.', setUp: 'Set up local models' };
function lmSkipOption() {
  return '<label class="lm-opt' + (lmSkipPicked ? ' sel' : '') + '" onclick="lmPickSkip()">' +
         '<input type="radio" name="lmEngine"' + (lmSkipPicked ? ' checked' : '') + '>' +
         '<div><b>' + esc(LM_SKIP_WORDS.title) + '</b><div class="lm-muted">' + esc(LM_SKIP_WORDS.blurb) + '</div></div><div class="lm-muted"></div></label>';
}
function lmPickSkip() { lmSkipPicked = true; lmRender(); }
function lmSetSkip(on) { lmAct(async () => { await lmPost('/config/local-models/skip', { skip: !!on }); if (!on) lmSkipPicked = false; }); }

// The hover words of a Tight fit / Too big pill or dot, with the numbers the verdict used (so a wrong figure shows at once). On a model server there's no Skyrim.
function lmFitWords(fit, m, modelServer) {
  const why = m.fitWhy ? ' (' + m.fitWhy + ')' : '';
  if (fit === 'tight') return (modelServer ? 'Tight fit on this device' : 'Tight fit alongside Skyrim') + why;
  return modelServer ? 'Too big for this device' + why : 'Too big alongside Skyrim. Fine on a spare PC' + why + '.';
}
// The graphics memory guard's line under a model it stopped (gpu_guard.WORDS), with the Help link.
// "Running out of room" (2026-12-05): the model's biggest prompt so far (or one refused for room) over 85% of the room one request gets (the server works it out:
// local_engine_settings.room_warning). One line in the row's own warning space, which every row keeps (.lc-warnslot), so nothing moves when it comes or goes;
// with no room warning the slot holds the Speeds tab's "Large SkyrimNet prompt" line instead (prompt_size_ui.py), never both.
const LM_CTX_WORDS = "Running out of room · SkyrimNet sent {n} tokens; each request has room for {m}. Try **Suggested for this device**.";
function lmCtxWarn(m) {
  const r = m && m.room;
  return r ? mpWarn(LM_CTX_WORDS.replace('{n}', Number(r.peak).toLocaleString('en-US')).replace('{m}', Number(r.room).toLocaleString('en-US')), { cls: 'lc-roomwarn' }) : '';
}
function lmGuardLine(m) {
  return m.guardNote ? mpWarn(m.guardNote + (m.guardWait ? ' ' + m.guardWait : ''), { cls: 'lm-engine-note', after: '<span class="hp-how"><a onclick="openHelp(\'memory-guard\')">Help</a></span>' }) : '';
}
// Icons after a model's name (no icon when it fits). On a model server there's no Skyrim to wait for.
function lmIcons(m, modelServer, st) {
  let h = m.vision ? '<span class="lm-ic" title="Sees pictures">👁</span>' : '';
  if (st && st.modelsOff && (!st.scope || st.scope === 'this')) return h;           // the Settings switch is on: no fit dots
  if (m.fit === 'tight') h += '<span class="lm-dot" title="' + esc(lmFitWords('tight', m, modelServer)) + '">●</span>';        // (no game runs on a model server)
  if (m.fit === 'too_big') h += '<span class="lm-dot" title="' + esc(lmFitWords('too_big', m, modelServer)) + '">●</span>';
  return h;
}
// Words instead of icons on this device's list: a Vision pill, and a Tight fit (or Too big) pill with the same explanation on hover the dots had.
function lmPills(m, modelServer, st) {
  let h = m.vision ? '<span class="sk-tag" title="Sees pictures">Vision</span>' : '';
  if (st && st.modelsOff && (!st.scope || st.scope === 'this')) return h;
  const game = modelServer ? '' : ' with Skyrim';          // (a model server runs no game: the short words)
  if (m.fit === 'tight') h += '<span class="sk-tag lc-warn" title="' + esc(lmFitWords('tight', m, modelServer)) + '">Tight fit' + game + '</span>';
  if (m.fit === 'too_big') h += '<span class="sk-tag lc-warn" title="' + esc(lmFitWords('too_big', m, modelServer)) + '">Too big' + game + '</span>';
  return h;
}
function lmLegend(modelServer, st) {
  if (st && st.modelsOff && (!st.scope || st.scope === 'this')) return '';                  // the Settings switch is on: no legend, no busiest-moment line
  return '<div class="lm-legend"><span><b class="lm-ic">👁</b>Sees pictures</span>' +
    '<span><b class="lm-dot">●</b> Too big or a tight fit (hover to see why)</span></div>' + lmSkyrimPeakLine(modelServer, st);
}
// Skyrim's busiest moment, the figure the dots use: with its date, and a Reset that clears it (it is learned again while playing).
const LM_PEAK_WORDS = { line: (gb, when) => "Skyrim's peak memory: " + gb + (when ? ' (' + when + ')' : ''), none: "Skyrim's peak memory: not measured yet", reset: 'Reset tracker', resetTip: 'Reset (relearns as you play)' };
function lmSkyrimPeakLine(modelServer, st) {
  if (modelServer || !st || !st.hasGame) return '';
  let when = '';
  if (st.skyrimPeakDay) { const d = new Date(st.skyrimPeakDay + 'T00:00:00'); when = d.getDate() + ' ' + d.toLocaleString('en', { month: 'short' }); }
  return '<div class="lm-muted" style="margin:0 0 10px">' + esc(st.skyrimPeakMb ? LM_PEAK_WORDS.line((st.skyrimPeakMb / 1024).toFixed(1) + ' GB', when) : LM_PEAK_WORDS.none) +
    (st.skyrimPeakMb ? ' <span class="hp-how"><a title="' + esc(LM_PEAK_WORDS.resetTip) + '" onclick="lmPeakReset()">' + LM_PEAK_WORDS.reset + '</a></span>' : '') + '</div>';
}
function lmPeakReset() { lmAct(() => lmPost('/config/local-models/memory/reset')); }
const LM_RUN = {
  running: ['Running', ''],            // the word and the colour of its dot (green is the default; grey = stopped on purpose, amber = on its way, red = a problem)
  starting: ['Loading…', 'warn'],
  stopped: ['Stopped', 'off'],
  failed: ['Problem', 'bad'],
};
function lmStatus(word, level) { return '<span class="lm-st"><i' + (level ? ' class="' + level + '"' : '') + '></i>' + word + '</span>'; }

// "<done> of <total> GB", then "· about 40 min left" (or "waiting for network") once the program has really measured the speed; `left` is worded by the server (download_meter.py).
function lmDlSizes(d) { return (d.done / 1e9).toFixed(1) + ' of ' + lmFmt(d.total) + (d.left ? ' · ' + d.left : ''); }
function lmDlBlock(d, key, sc) {
  if (!d || (d.state !== 'running' && d.state !== 'paused')) return null;
  const k = jsq(key), c = jsq(sc || 'this');
  if (d.state === 'paused') {
    return lmStatus('Paused · ' + (d.done / 1e9).toFixed(1) + ' GB downloaded', 'off') +
      '<div class="lm-bar"><i style="width:' + d.percent + '%"></i></div>' +
      '<div class="lm-muted" style="margin-top:4px"><button onclick="lmDo(\'' + c + '\', \'resume\', \'' + k + '\')">Resume</button> <button class="ghost" onclick="lmDo(\'' + c + '\', \'cancel\', \'' + k + '\')">Cancel</button></div>';
  }
  return lmStatus('Downloading… ' + d.percent + '%', 'warn') +
    '<div class="lm-bar"><i style="width:' + d.percent + '%"></i></div>' +
    '<div class="lm-muted" style="margin-top:4px">' + lmDlSizes(d) + '</div>' +
    '<div class="lm-muted" style="margin-top:4px"><button class="ghost" onclick="lmDo(\'' + c + '\', \'pause\', \'' + k + '\')">Pause</button> <button class="ghost" onclick="lmDo(\'' + c + '\', \'cancel\', \'' + k + '\')">Cancel</button></div>';
}

const LM_TABLE_WORDS = { model: 'Model', size: 'Size', status: 'Status', downloaded: 'Downloaded', updateAvail: 'Update available', toGet: 'Available to download', gotIt: 'Already downloaded' };
// One model on "Pick a model": always two lines. Line 1 the name, the eye and the fit dot; line 2 the description. Then Size, Status (a dot and a word; the bar of a running
// download sits under it) and two fixed button slots, so no state makes the row taller.
function lmModelRow(m, s, asTr) {
  const id = jsq(m.id);
  const sc = jsq(s.scope || 'this');
  const go = (verb, arg, more) => 'lmDo(\'' + sc + '\', \'' + verb + '\', \'' + arg + '\'' + (more || '') + ')';
  const btn = (label, onclick, ghost, title) => '<button' + (ghost ? ' class="ghost"' : '') + (title ? ' title="' + esc(title) + '"' : '') + ' onclick="' + onclick + '">' + esc(label) + '</button>';
  const dlBtn = (label, ghost) => btn(label, go('download', id), ghost);
  const ew = m.elsewhere, d = m.download;
  let st = '', a = '', b = '', stTitle = '';
  if (d && d.state === 'running') {
    st = lmStatus((d.copy ? 'Copying… ' : 'Downloading… ') + d.percent + '%', 'warn') + '<div class="lm-bar"><i style="width:' + d.percent + '%"></i></div>';
    b = btn('Cancel', go('cancel', jsq('model:' + m.id)), true);
    if (d.note) stTitle = d.note;                            // (a copy to a sleeping PC: it carries on by itself)
  } else if (m.update) {
    st = lmStatus(LM_TABLE_WORDS.updateAvail, 'warn');
    a = dlBtn('Update');
  } else if (m.kept) {
    st = lmStatus(LM_REMOVE_WORDS.kept, 'off');
    a = btn(LM_REMOVE_WORDS.add, go('addKept', id));
    b = btn(LM_REMOVE_WORDS.delete, go('deleteKept', id, ', \'' + jsq(m.name) + '\', \'' + jsq(m.sizeText) + '\''), true);
  } else if (m.installed) {
    st = lmStatus(LM_TABLE_WORDS.downloaded, '');
  } else if (ew) {
    st = lmStatus('Already in ' + esc(ew.program), '');
    stTitle = ew.name;
    if (ew.useName) a = btn('Use it', 'copyModel(this, \'' + jsq(ew.useName) + '\')');
    b = dlBtn('Download', true);
  } else if (m.copyFrom) {                                  // another PC, and this PC has the file: copying is faster than downloading again
    a = btn('Copy', go('send', id), false, 'Copy from this device (faster)');
    b = dlBtn('Download', true);
  } else {
    a = dlBtn('Download');
  }
  const warnKey = 'model:' + m.id;
  const warnHere = sc === 'this' && lmRoom && lmRoom.key === warnKey;
  if (warnHere) { a = ''; b = ''; }                         // the warning line under the row has Cancel and Download anyway in their place
  const err = d && d.state === 'error';
  const line2 = err ? mpWarn(d.error, { err: true, cls: 'lm-meta' }) : '<div class="lm-meta" title="' + esc(m.blurb) + '">' + esc(m.blurb) + '</div>';
  if (asTr) {
    return '<tr><td><div class="lc-nm">' + esc(m.name) + lmPills(m, s.modelServer, s) + '</div>' + line2 + '</td><td class="num">' + esc(m.sizeText) + '</td>' +
      '<td><div class="lc-stcell"><div class="lc-sttxt"' + (stTitle ? ' title="' + esc(stTitle) + '"' : '') + '>' + st + '</div><div class="lc-btns">' + a + b + '</div></div></td></tr>' +
      (warnHere ? '<tr><td colspan="3">' + lmRoomLine(warnKey) + '</td></tr>' : '');
  }
  return '<div class="lm-trow"><div style="min-width:0"><div class="lm-name">' + esc(m.name) + lmIcons(m, s.modelServer, s) + '</div>' + line2 + '</div>' +
    '<div class="lm-tsize">' + esc(m.sizeText) + '</div><div class="lm-tst"' + (stTitle ? ' title="' + esc(stTitle) + '"' : '') + '>' + st + '</div>' +
    '<div class="lm-tslots"><div class="lm-tslot">' + a + '</div><div class="lm-tslot">' + b + '</div></div></div>' + (warnHere ? lmRoomLine(warnKey) : '');
}

// The one place the "Engine / Pick a model / Your local models / own file" screens are drawn. The Local device tab draws it for this PC (s from /config/local-models);
// Other devices draws it for a paired PC (s from opLmState(), the same shape, read from that PC's Courier). s.scope is 'this' or the PC's id; every button goes through lmDo(),
// which sends it to this PC or to that PC. A button that PC's Courier can't do is simply not drawn (s.caps).
// x: { addOpen, addForm } -- the "Add it here…" panel belongs to the scope (a form here, a scan of that PC there).
function lmDeviceHtml(s, x) {
  const sc = s.scope || 'this';
  const remote = sc !== 'this';
  const q = jsq(sc);
  const caps = s.caps || {};
  const steps = list => remote ? '' : lmSteps(list);
  if (!remote && !s.skipped) return lmThisDevice(s, x);          // this device: separate cards (the other device's list below keeps its own look)
  if (s.skipped && !remote) {                                // skipped on this device: one line and one button; everything else is hidden (local_settings_ui.py empties its part too)
    return '<div class="lm-statusline"><span class="lm-muted">' + esc(LM_SKIP_WORDS.off) + '</span><button style="margin-left:auto" onclick="lmSetSkip(false)">' + esc(LM_SKIP_WORDS.setUp) + '</button></div>';
  }
  let h = (s.modelsOff && !remote ? '<div class="lm-muted" id="lmOffLine" style="margin:0 0 10px">' + esc(s.runsOn ? LM_OFF.runsOn.replace('{pc}', s.runsOn) : LM_OFF.off) + '</div>' : '') + steps([
    'Pick a drive with enough space for your models (Settings > Folders), or wait for your first download to ask.',
    'Press Download for the software below, then for a model.',
    'Press Start next to the model under "Your local models".',
    'Copy its name and paste it into SkyrimNet.']);

  // The folder is changed in Settings > Folders. Here it only shows when none is chosen yet (one amber line and the button).
  if (!remote && !s.folder) {
    h += '<div class="lm-statusline">' + mpWarn('Models folder needed · Choose where to keep your models.', { tag: 'span', cls: 'lm-warn' }) + '<button onclick="lmAct(lmChooseFolder)">Choose a folder</button></div>';
  }

  // The models folder did not answer in time (a drive that is not connected): one amber line, the rest of the card shows what it could.
  if (!remote && s.readFailed) h += '<div class="lm-statusline">' + mpWarn(s.readFailed, { tag: 'span', cls: 'lm-warn' }) + '</div>';

  // 1. Engine
  const eng = s.engine;
  if (!eng.installed) {
    if (remote) {
      if (eng.note) h += '<div class="lm-statusline"><span class="lm-muted">' + esc(eng.note) + '</span></div>';
    }          // (this device's engine card is lmEngineCard)
  } else {
    const label = (eng.options.find(o => o.kind === eng.kind) || {}).label || eng.label || eng.kind;
    const dlRunning = eng.download && (eng.download.state === 'running' || eng.download.state === 'paused');
    const unBtn = (!remote && eng.removable && !dlRunning) ? '<button class="ghost" style="margin-left:auto" onclick="lmAskUninstallEngine()">Uninstall</button>' : '';
    h += '<div class="lm-statusline"><span class="lm-muted">✓ Ready to run models' + (label ? ' (' + esc(label) + ')' : '') + '</span>' + unBtn + '</div>' + (unBtn ? lmEngUnLine(eng) : '') + lmEngineUpdateInline(s) + lmInstalledEngineExtras(eng, sc);
  }

  // 2. Model picker
  h += '<h3 class="lm-step">Pick a model</h3>' + steps([
    'Pick a model from the list that fits (no yellow dot).',
    'Press Download and wait for the bar to fill.',
    'Go to "Your local models" below and press Start.',
    'If you already have a model file, press Add your own file…, Browse… to find it, then press Add.']);
  h += '<div class="lm-hint" style="margin:0 0 8px">' + (s.modelServer
    ? 'These models work great with SkyrimNet. This device isn\'t running the game, so models can use the whole graphics card.'
    : 'These models work great with SkyrimNet. We check your graphics card to see which ones fit alongside the game.') + '</div>' + lmLegend(s.modelServer, s);
  h += '<div class="lm-tbl"><div class="lm-tbl-in"><div class="lm-thead"><span>' + LM_TABLE_WORDS.model + '</span><span>' + LM_TABLE_WORDS.size + '</span><span>' + LM_TABLE_WORDS.status + '</span><span></span></div>';
  for (const m of s.catalog) h += lmModelRow(m, s);
  h += '</div></div>';
  h += '<p class="lm-muted" style="margin-top:10px">Have your own model file? <span class="lm-link" onclick="lmDo(\'' + q + '\', \'addToggle\')">' + (x.addOpen ? 'Never mind' : 'Add it here…') + '</span>' +
       (!remote && typeof smuOpen === 'function' ? ' &nbsp; <span class="lm-link" onclick="smuOpen()">Set me up</span>' : '') + '</p>';
  if (x.addOpen) h += x.addForm;

  // 3. Installed
  if (s.installed.length) {
    h += '<h3 class="lm-step">Your local models</h3>' + steps([
      'Press Start next to the model and wait for it to say Running.',
      'Press Copy next to "Paste this into SkyrimNet".',
      'In SkyrimNet, choose ' + (typeof snName === 'function' && snProv && snProv.name ? esc(snName()) : 'the MultiProxy provider') + ' and paste that name as the model.',
      'If it says Problem, read the red line under the name and press Try again.']);
    for (const m of s.installed) {
      const st = LM_RUN[m.state] || LM_RUN.stopped;
      const id = jsq(m.id);
      // Starting a model fetches the engine first when it isn't here yet, so Start is never greyed out for that
      const ed = m.engineDl || ((m.engineWait && eng.download && eng.download.state === 'running') ? eng.download : null);
      const btn = (m.state === 'running' || m.state === 'starting')
        ? (caps.unload === false ? '' : '<button onclick="lmDo(\'' + q + '\', \'stop\', \'' + jsq(id) + '\')">' + (m.engineWait ? 'Cancel' : 'Shut down') + '</button>')
        : (caps.load === false ? '' : '<button' + (s.modelsOff && !remote ? ' disabled title="' + esc(LM_OFF.hover) + '"' : '') + ' onclick="lmDo(\'' + q + '\', \'start\', \'' + jsq(id) + '\')">' + (m.state === 'failed' ? 'Try again' : 'Start') + '</button>');
      const rm = caps.delete === false ? '' : ' <button class="ghost" onclick="lmDo(\'' + q + '\', \'remove\', \'' + jsq(id) + '\', \'' + jsq(m.name) + '\', ' + (m.custom ? 'true' : 'false') + ', \'' + jsq(m.sizeText) + '\')">Remove</button>';
      const engineLine = m.engineWait ? '<div class="lm-muted">Downloading the engine software (first time only)…' +
        (ed && ed.total ? ' ' + (ed.done / 1e9).toFixed(1) + ' of ' + lmFmt(ed.total) : '') + '</div>' +
        (ed && ed.total ? '<div class="lm-bar"><i style="width:' + Math.min(100, Math.round(ed.done * 100 / ed.total)) + '%"></i></div>' : '') : '';
      h += '<div class="lm-row"><div><div class="lm-name">' + esc(m.name) + lmIcons({ vision: m.vision }, s.modelServer, s) + '</div>' +
           '<div class="lm-meta">Paste this into SkyrimNet\'s model box: <span class="lm-name-copy">' + esc(m.modelName) + '</span> ' +
           '<button class="copy" onclick="copyModel(this, \'' + jsq(m.modelName) + '\')">Copy</button></div>' +
           engineLine + (remote ? '' : lmSpeedLine(m.id) + (typeof lsModelTag === 'function' ? lsModelTag(m.id) : '')) +
           (m.message ? mpWarn(m.message, { err: true, cls: 'lm-err' }) : '') +
           '<div class="lc-warnslot">' + (m.engineNote ? mpWarn(m.engineNote, { cls: 'lm-engine-note' }) : '') + '</div>' +
           lmGuardLine(m) + '</div>' +
           '<div class="lm-muted">' + esc(m.sizeText) + '</div>' +
           '<div>' + lmStatus(st[0], st[1]) + '</div>' +
           '<div>' + btn + rm + '</div></div>';
    }
    if (!remote) h += '<p class="lm-muted">A model you start comes back when MultiProxy starts. One you shut down stays off.</p>';
  }
  return h;
}
// ---------------- this device as separate cards (design/mockup-local-device-page.html) ----------------
function lmFoldList(items) { return typeof mpList === 'function' ? mpList(items) : '<ol>' + items.map(i => '<li>' + i + '</li>').join('') + '</ol>'; }
function lmThisDevice(s, x) {
  let h = (s.modelsOff ? '<div class="lm-muted" id="lmOffLine" style="margin:0 0 10px">' + esc(s.runsOn ? LM_OFF.runsOn.replace('{pc}', s.runsOn) : LM_OFF.off) + '</div>' : '');
  if (!s.folder) h += '<div class="lm-statusline">' + mpWarn('Models folder needed · Choose where to keep your models.', { tag: 'span', cls: 'lm-warn' }) + '<button onclick="lmAct(lmChooseFolder)">Choose a folder</button></div>';
  if (s.readFailed) h += '<div class="lm-statusline">' + mpWarn(s.readFailed, { tag: 'span', cls: 'lm-warn' }) + '</div>';
  return h + '<div class="ld-run">' + (s.installed.length ? lmYoursCard(s) : '') + '</div><div class="ld-get">' + lmPickCard(s, x) + lmEngineCard(s) + '</div>';
}
function lmYoursCard(s) {
  const caps = s.caps || {}, eng = s.engine;
  const running = s.installed.filter(m => m.state === 'running').length;
  let h = '<div class="sk-card" id="lmYours"><div class="sk-ch"><h3 class="sk-ct">Your local models</h3><span class="sk-count">' + s.installed.length + '</span><span class="lc-grow"></span><span class="lc-meta" id="lmStatus">' + running + ' of ' + s.installed.length + ' running</span></div>';
  for (const m of s.installed) {
    const st = LM_RUN[m.state] || LM_RUN.stopped;
    const id = jsq(m.id);
    const ed = m.engineDl || ((m.engineWait && eng.download && eng.download.state === 'running') ? eng.download : null);
    const btn = (m.state === 'running' || m.state === 'starting')
      ? (caps.unload === false ? '' : '<button class="ghost" onclick="lmDo(\'this\', \'stop\', \'' + id + '\')">' + (m.engineWait ? 'Cancel' : 'Shut down') + '</button>')
      : (caps.load === false ? '' : '<button' + (s.modelsOff ? ' disabled title="' + esc(LM_OFF.hover) + '"' : '') + ' onclick="lmDo(\'this\', \'start\', \'' + id + '\')">' + (m.state === 'failed' ? 'Try again' : 'Start') + '</button>');
    const rm = caps.delete === false ? '' : '<button class="ghost lc-del" onclick="lmDo(\'this\', \'remove\', \'' + id + '\', \'' + jsq(m.name) + '\', ' + (m.custom ? 'true' : 'false') + ', \'' + jsq(m.sizeText) + '\')">Remove</button>';
    const engineLine = m.engineWait ? '<div class="lm-muted">Downloading the engine software (first time only)…' +
      (ed && ed.total ? ' ' + (ed.done / 1e9).toFixed(1) + ' of ' + lmFmt(ed.total) : '') + '</div>' +
      (ed && ed.total ? '<div class="lm-bar"><i style="width:' + Math.min(100, Math.round(ed.done * 100 / ed.total)) + '%"></i></div>' : '') : '';
    const chip = typeof mpChip === 'function' ? mpChip(null, m.modelName) : '<code>' + esc(m.modelName) + '</code>';
    const speed = lmSpeedLine(m.id);
    h += '<div class="lc-row"><div class="lc-main"><div class="lc-l1"><span class="lc-nm">' + esc(m.name) + '</span>' + lmPills({ vision: m.vision }, s.modelServer, s) + chip +
         (typeof lsModelTag === 'function' ? lsModelTag(m.id) : '') + '</div>' + (speed ? '<div class="lc-l2">' + speed + '</div>' : '') +
         '<div class="lc-warnslot">' + (lmCtxWarn(m) || (m.engineNote ? mpWarn(m.engineNote, { cls: 'lm-engine-note' }) : '') ||          // one line: running out of room, then the engine, then a large prompt
           (!m.room && typeof pszLocalWarn === 'function' ? pszLocalWarn(m.id) : '')) + '</div>' + engineLine +
         (m.message ? mpWarn(m.message, { err: true, cls: 'lm-err' }) : '') +
         lmGuardLine(m) + '</div>' +
         '<div class="lc-rt"><span class="lc-size">' + esc(m.sizeText) + '</span>' + lmStatus(st[0], st[1]) + '<span class="lc-cog">' + (typeof lsCog === 'function' ? lsCog(m.id) : '') + '</span>' +
         '<span class="lc-act">' + btn + '</span><span class="lc-rm">' + rm + '</span></div></div>';
  }
  return h + '<div class="lc-foot">A model you start comes back when MultiProxy starts. One you shut down stays off.</div></div>';
}
function lmPickCard(s, x) {
  let h = '<div class="sk-card" id="lmPick"><div class="sk-ch"><h3 class="sk-ct">Pick a model</h3><span class="sk-count">' + s.catalog.length + '</span><span class="lc-grow"></span>' +
    (typeof smuOpen === 'function' ? '<button class="ghost" onclick="smuOpen()">Set me up</button>' : '') +
    '<button class="ghost" onclick="lmDo(\'this\', \'addToggle\')">' + (x.addOpen ? 'Never mind' : '+ Add your own model') + '</button></div>';
  h += '<div class="lc-body" style="padding-bottom:4px"><p class="lc-sm" style="margin:0">' + (s.modelServer
    ? 'These models work great with SkyrimNet. This device isn\'t running the game, so models can use the whole graphics card.'
    : 'These models work great with SkyrimNet. We check your graphics card to see which ones fit alongside the game.') + '</p></div>';
  if (x.addOpen) h += '<div class="lc-body">' + x.addForm + '</div>';
  h += '<div class="sk-scroll"><table class="sk-table lc-tbl"><tr><th>' + LM_TABLE_WORDS.model + '</th><th class="num">' + LM_TABLE_WORDS.size + '</th><th>' + LM_TABLE_WORDS.status + '</th></tr>';
  const have = m => !!(m.installed || m.kept || m.update);          // its files are on this PC
  for (const [head, list] of [[LM_TABLE_WORDS.toGet, s.catalog.filter(m => !have(m))], [LM_TABLE_WORDS.gotIt, s.catalog.filter(have)]]) {
    if (list.length) h += '<tr class="ov-group"><td colspan="3">' + head + '</td></tr>' + list.map(m => lmModelRow(m, s, true)).join('');
  }
  h += '</table></div>';
  h += '<details class="lc-fold"' + mpFoldAttrs('lm-setup') + '><summary>How do I set this up?</summary>' + lmFoldList([
    'Pick a model without a "Too big" label.',
    'Press Download and wait for the bar to fill.',
    'Open Run & performance and press Start.',
    'If you already have a model file, press Add your own model, Browse… to find it, then press Add.']) + '</details></div>';
  return h;
}
function lmEngineCard(s) {
  const eng = s.engine, sc = 'this';
  let head = '', body = '';
  if (!eng.installed) {
    head = '<span class="lc-meta">Not installed</span>';
    body += '<div style="margin:0 0 10px">' + esc('To run local models, you need the llama.cpp engine. Just pick the version that matches your PC and click Download.') + '</div>';
    body += lmFoldList([
      'Make sure the graphics card shown is yours.',
      'Leave the highlighted option selected.',
      'Press Download and wait for the bar to fill.',
      'Move on to "Pick a model" above.']);
    if (s.gpu) {
      const mem = s.gpu.memoryGb ? ' · ' + s.gpu.memoryGb + ' GB of <a class="gl-term" data-gl="graphics-memory">graphics memory</a>' : '';
      body += '<div class="lm-gpu"><div><b>' + esc(s.gpu.name) + '</b>' + mem + '<div class="lm-muted">Found on this device</div></div></div>';
    } else {
      body += '<div class="lm-gpu"><div><b>No graphics card found</b><div class="lm-muted">The processor-only version works, but it runs slower.</div></div></div>';
    }
    const dl = eng.download;
    if (dl && (dl.state === 'running' || dl.state === 'paused')) {
      body += '<div class="lm-row" style="grid-template-columns:1fr auto"><div><div class="lm-name">' + (dl.state === 'paused' ? 'The software download' : 'Downloading the software…') + '</div></div><div>' + lmDlBlock(dl, 'engine', sc) + '</div></div>';
    } else {
      for (const o of eng.options.filter(o => !o.advanced)) body += lmEngineOption(o);
      body += lmSkipOption();
      const fast = eng.options.filter(o => o.advanced);
      if (fast.length) body += '<details class="lm-adv"' + mpFoldAttrs('lm-faster', fast.some(o => o.kind === lmPickedEngine) ? true : null) + '><summary>Advanced: a faster version for your card</summary>' + fast.map(lmEngineOption).join('') + '</details>';
      if (dl && dl.state === 'error') body += mpWarn(dl.error, { err: true, cls: 'lm-err' });
      body += (lmRoom && lmRoom.key === 'engine') ? lmRoomLine('engine') : '<div class="lm-actions">' + (lmSkipPicked ? '<button onclick="lmSetSkip(true)">' + esc(LM_SKIP_WORDS.button) + '</button>' : '<button onclick="lmDownloadEngine()">Download</button>') + '</div>';
    }
  } else {
    const label = (eng.options.find(o => o.kind === eng.kind) || {}).label || eng.label || eng.kind;
    const dlRunning = eng.download && (eng.download.state === 'running' || eng.download.state === 'paused');
    head = '<span class="lc-eng-ok"><i></i>Installed' + (label ? ' · ' + esc(label) : '') + '</span>';
    body += lmEngineUpdateInline(s) + lmInstalledEngineExtras(eng, sc) + ((eng.removable && !dlRunning) ? '<div class="lm-actions" style="text-align:left"><button class="ghost" onclick="lmAskUninstallEngine()">Uninstall</button></div>' + lmEngUnLine(eng) : '');
  }
  return '<div class="sk-card" id="lmEngine"><div class="sk-ch"><h3 class="sk-ct">Local engine (llama.cpp)</h3><span class="lc-grow"></span>' + head + '</div>' +
    '<details class="lc-fold"' + mpFoldAttrs('lm-engine', !eng.installed) + '><summary>' + (eng.installed ? 'Manage engine' : 'First time: set up local models') + '</summary><div>' + body + '</div></details></div>';
}
function lmAddFormHtml() {
  return '<div class="lm-form"><label>Model file</label><div class="lm-line"><input type="text" id="lmAddPath" placeholder="Full path to the file" value="' + esc(lmAddForm.path) + '"><button class="ghost" onclick="lmBrowse(\'path\')">Browse…</button></div>' +
         '<label>Vision file (optional, for models that see pictures)</label><div class="lm-line"><input type="text" id="lmAddMm" placeholder="Full path to the matching vision file" value="' + esc(lmAddForm.mmproj) + '"><button class="ghost" onclick="lmBrowse(\'mmproj\')">Browse…</button></div>' +
         '<div class="lm-actions"><button onclick="lmAddSubmit()">Add</button></div></div>';
}
function lmRender() {
  const box = document.getElementById('lmMain');
  const s = lmState;
  if (!s) return;
  if (typeof fmemDraw === 'function') fmemDraw();          // Free memory while you play: the last card, in its own box (free_memory_ui.py)
  // Don't rebuild the page under someone who is typing in the Add form.
  const ae = document.activeElement;
  if (ae && (ae.id === 'lmAddPath' || ae.id === 'lmAddMm')) return;
  const running = s.installed.filter(m => m.state === 'running').length;
  if (!s.supported) {
    box.innerHTML = '<div class="lm-muted">Local models don\'t run on Mac yet. Use a cloud provider instead.</div>';
    return;
  }
  const errText = lmTopMsg();
  s.scope = 'this';
  box.innerHTML = '<div id="lmTopError" class="lm-err lm-top" role="status"></div>' + lmDeviceHtml(s, { addOpen: lmAddOpen, addForm: lmAddFormHtml() });
  if (errText) lmShowError(errText);
  ldDefault();
}
// ---------------- Graphics memory card (Revisions 5 and 6) ----------------
// Polls every few seconds ONLY while the Local models tab is showing. `memPick` is which device's card is on
// screen ('this' or a nickname); it's remembered while the page stays open.
let memPick = 'this';
let memTimer = null;
let memPrograms = null, memProgramsAt = 0, memProgramsBusy = false, memTipOpen = '';       // the last per-program reading (this PC only) and which tap tip is open
const MEM_COLORS = { skyrim: '#8b6fd6', other: 'var(--muted)' };
const memOtherTips = {};          // another device's bar (Other devices tab): device -> { tips, open }, so a tap shows under its own bar
const MEM_MODEL_COLORS = ['var(--accent)', '#4aa3a2', '#c26d9a', '#7f9f4a', '#5b8bd6'];

function memTabOpen() {
  const pane = document.getElementById('paneLocal');
  return !!pane && pane.style.display !== 'none';
}
function memStart() { clearTimeout(memTimer); memRefresh(); }
function memGb(mb) { return (mb / 1024).toFixed(1) + ' GB'; }
// AMD cards are new and not fully tested: one short muted line, only when the card on screen is AMD.
const MEM_AMD_NEW = ['AMD support is experimental: not fully tested yet. If something looks wrong, tell us on the project\'s ', 'Issues page', '.'];
function memAmdNote(d) {
  if (!d || d.vendor !== 'amd') return '';
  return '<div class="mem-peak lm-muted">' + esc(MEM_AMD_NEW[0]) + '<a class="lm-link" href="https://github.com/awesmdiver/skyrimnet-multiproxy/issues" target="_blank" rel="noopener noreferrer">' + esc(MEM_AMD_NEW[1]) + '</a>' + esc(MEM_AMD_NEW[2]) + '</div>';
}

async function memRefresh() {
  clearTimeout(memTimer);
  if (!memTabOpen()) return;
  if (document.hidden) { memTimer = setTimeout(memRefresh, 3500); return; }       // (a hidden browser tab asks for nothing)
  const asked = memPick;
  let data = null;
  try { data = await (await fetch('/config/local-models/memory?pc=' + encodeURIComponent(asked))).json(); } catch (e) {}
  if (data && asked === memPick) { memRender(data); memProgramsMaybe(); }     // an answer for a device that's no longer the picked one is ignored
  memTimer = setTimeout(memRefresh, 3500);
}
// Who is using the card: one counter call is heavier than the card total, so at most every 5 seconds, only while this tab is open, never for another device.
const MEM_PROGRAMS_EVERY_MS = 5000;
async function memProgramsMaybe() {
  if (memPick !== 'this' || !memTabOpen() || document.hidden || memProgramsBusy || Date.now() - memProgramsAt < MEM_PROGRAMS_EVERY_MS) return;
  memProgramsBusy = true; memProgramsAt = Date.now();
  try { const r = await (await fetch('/config/local-models/memory/programs?pc=this')).json(); memPrograms = r && r.available ? r.programs || [] : null; } catch (e) { memPrograms = null; }
  memProgramsBusy = false;
}
// The hover (and tap) text of a bar segment. Everything else lists the programs, biggest first, top five and "N more"; nothing is drawn when there is no reading.
function memTipText(g, d, showSkyrim, pc) {
  if (g.key === 'skyrim') return 'Skyrim ' + memGb(g.mb) + ' now' + (d.peakMb ? ', highest ' + memGb(d.peakMb) : '');
  if (g.key === 'free') return 'Free: what is left for models.';
  if (g.key === 'other' && !pc && memPick === 'this' && memPrograms) {          // (the program list is this PC's: never under another device's bar)
    const list = memPrograms.filter(p => !(showSkyrim && p.name === 'Skyrim'));
    if (list.length) {
      const top = list.slice(0, 5), rest = list.slice(5);
      return 'Using the card now\n' + top.map(p => p.name + ' ' + memGb(p.mb)).join('\n') + (rest.length ? '\n' + rest.length + ' more ' + memGb(rest.reduce((a, p) => a + p.mb, 0)) : '');
    }
  }
  return g.label + ' ' + memGb(g.mb);
}
function memTip(i, pc) {
  const el = document.getElementById(pc ? 'memTip:' + pc : 'memTip'); if (!el) return;
  const other = pc ? memOtherTips[pc] || { tips: [], open: '' } : null;
  const t = (other ? other.tips : window.memTips || [])[i];
  const close = (other ? other.open : memTipOpen) === String(i) || !t;       // a tap opens the same text (no hover on a touch screen); another tap closes it
  if (other) other.open = close ? '' : String(i); else memTipOpen = close ? '' : String(i);
  el.textContent = close ? '' : t;
}
function memPickChanged(v) {
  memPick = v;
  const body = document.getElementById('memBody');
  const opt = document.querySelector('#memPicker option:checked');
  if (body) body.innerHTML = '<div class="mem-peak">Reading ' + esc(opt ? opt.textContent.replace(/ \(offline\)$/, '') : v) + '…</div>';   // never the last device's numbers under the new name
  memRefresh();
}
async function memReset() {
  try { await lmPost('/config/local-models/memory/reset'); } catch (e) {}
  await memRefresh();
  lmRefresh();
}

function memBar(d, showSkyrim, pc) {          // pc: another device's id (Other devices tab); none: the Local device card
  const total = d.totalMb || 1;
  const segs = [];
  let mi = 0;
  for (const g of d.segments || []) {
    if (g.key === 'skyrim' && !showSkyrim) continue;
    segs.push({ key: g.key === 'skyrim' ? 'skyrim' : 'model', label: g.label, mb: g.mb, color: g.key === 'skyrim' ? MEM_COLORS.skyrim : MEM_MODEL_COLORS[mi++ % MEM_MODEL_COLORS.length] });
  }
  segs.push({ key: 'other', label: 'Everything else', mb: d.otherMb, color: MEM_COLORS.other });
  const tips = segs.map(g => memTipText(g, d, showSkyrim, pc)).concat([memTipText({ key: 'free' }, d, showSkyrim, pc)]);
  let open = '';          // another device's open tip is drawn again, so a refresh moves nothing under it
  if (pc) { const o = memOtherTips[pc] = { tips: tips, open: (memOtherTips[pc] || {}).open || '' }; open = o.open === '' ? '' : tips[o.open] || ''; } else window.memTips = tips;
  const tap = i => 'onclick="memTip(' + i + (pc ? ', \'' + jsq(pc) + '\'' : '') + ')"';
  const bar = segs.map((g, i) => '<i style="width:' + Math.min(100, g.mb * 100 / total).toFixed(1) + '%;background:' + g.color + '" title="' + esc(tips[i]) + '" ' + tap(i) + '></i>').join('') +
    '<i style="flex:1" title="' + esc(tips[segs.length]) + '" ' + tap(segs.length) + '></i>';          // (the empty end of the bar is Free)
  const key = segs.map((g, i) => '<span style="--c:' + g.color + '" title="' + esc(tips[i]) + '" ' + tap(i) + '>' + esc(g.label) + ' <b>' + memGb(g.mb) + '</b></span>').join('') +
    '<span style="--c:transparent" title="' + esc(tips[segs.length]) + '" ' + tap(segs.length) + '>Free <b>' + memGb(d.freeMb) + '</b></span>';
  return '<div class="mem-bar">' + bar + '</div><div class="mem-key">' + key + '</div><div class="mem-tip" id="' + (pc ? 'memTip:' + esc(pc) : 'memTip') + '">' + esc(open) + '</div>';
}

function memRender(d) {
  const card = document.getElementById('memCard');
  const multi = (d.pcs || []).length > 1;
  if (!multi && d.pc === 'this' && !d.available) { card.style.display = 'none'; return; }   // nothing to show: no fake bar
  // The picker is built once and only rebuilt when the list of devices really changes, so an open dropdown (or one that still has
  // focus after a pick) is never disturbed; only the body below it is redrawn on every refresh.
  const picker = multi ? '<select id="memPicker" onchange="memPickChanged(this.value)">' + d.pcs.map(p =>
    '<option value="' + esc(p.id) + '"' + (p.online ? '' : ' style="color:var(--muted)"') + '>' + esc(p.label) + (p.online ? '' : ' (offline)') + '</option>').join('') + '</select>' : '';
  const pickerKey = multi ? d.pcs.map(p => p.id + '|' + p.label + '|' + p.online).join(';') : '';
  let body = '';
  let live = '';
  if (d.pc === 'this' || d.state === 'ok') {
    if (!d.available && d.pc === 'this') { card.style.display = 'none'; return; }
    const showSkyrim = d.pc === 'this' && d.skyrimShown;
    live = d.pc !== 'this' || !d.skyrimShown || d.skyrimRunning ? '<span class="mem-live">● Live</span>' : '<span class="mem-live" style="color:var(--muted)">· Skyrim isn\'t running</span>';
    body += '<div class="mem-sub">' + esc(d.pc === 'this' ? d.card : d.name + ' · ' + d.card) + ' · ' + memGb(d.totalMb) + live + '</div>' + memBar(d, showSkyrim) + memAmdNote(d);
    if (showSkyrim) {
      if (d.peakMb) {
        body += '<div class="mem-peak">Skyrim\'s highest memory use: <b>' + memGb(d.peakMb) + '</b>' + (d.skyrimRunning ? '' : ' (seen ' + esc(d.peakWhen) + ')') +
          '. Models will only use the free space left over. <button class="ghost" onclick="memReset()">Reset</button></div>';
      } else {
        body += '<div class="mem-peak">Play Skyrim once so MultiProxy can measure how much space it uses.</div>';
      }
    } else if (d.pc !== 'this') {
      body += '<div class="mem-peak">This device doesn\'t run Skyrim, so models can use the whole graphics card.</div>';
    }
  } else if (d.state === 'own') {
    body = '<div class="mem-peak">' + esc(d.name) + ' was connected directly (without the MultiProxy Courier). We can\'t see its graphics memory here, but its models will still work.</div>';
  } else if (d.state === 'offline') {
    body = mpWarn(d.name + ' is offline', { cls: 'mem-peak' });
  } else if (d.state === 'older') {
    body = mpWarn('Update needed · `' + d.name + '` needs a newer MultiProxy version to show this.', { cls: 'mem-peak' });
  }
  if (!document.getElementById('memBody') || card.dataset.pickerKey !== pickerKey) {
    card.innerHTML = '<div class="sk-ch"><h3 class="sk-ct">Graphics memory</h3><span class="lc-grow"></span>' + picker + '</div><div class="lc-body"><div id="memBody"></div></div>';
    card.dataset.pickerKey = pickerKey;
  }
  const sel = document.getElementById('memPicker');
  if (sel && sel.value !== d.pc && !(document.activeElement === sel)) sel.value = d.pc;
  document.getElementById('memBody').innerHTML = body;
  card.style.display = '';
}

lmRefresh();
"""
