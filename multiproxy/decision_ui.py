"""The dashboard's "Decisions" tab (2026-10-23): where the local decision model runs, one row per device, built to design/mockup-decisions-tab.html (revision 2, approved).
Before this it was a "Quick decisions" card far down the Local models tab (2026-10-02, design/local-jev-mockup.html); the card's parts moved here as they were.

Plain strings in their own file, spliced into multiproxy.py's page like the other tabs, so none of the CSS/JS needs doubled braces. Everything that came from the server
goes through esc() (defined by the Local models card's script, on the same page) before it reaches HTML. The data is `GET /config/decisions/status` every 2 seconds while
the tab is open (plus `/config/decisions/fit` for each device that doesn't have the model yet); the buttons call the plain routes next to it (decision_wiring.py).
The sentences about where it runs, the problems and the labels come from the server and are shown as they are. Reuses the Voice tab's look (its dialog, menu and button
classes: vc-*, op-modal, op-log) so the two tabs behave alike.

The tab is "Where decisions run" (2026-12-03, design/mockup-decisions-where-they-run.html version 4): the "How to connect SkyrimNet" fold, then one bordered block per
device (this one and every paired one), the device in use first with its Model list, Run on and menu; then "Who answers decisions". "Set it up" is only for a device with no
decision engine: one press installs the engine and the recommended model for its card there (until then the in-use device's list is greyed); the server (decision_wiring.py)
moves the decisions there only when the install has finished and the model is running. A model picked on a set-up device that is not downloaded there yet has one line under
its row with Download, and the download's bar takes that place (design/mockup-decisions-page.html, 2026-12-07). `dcGoRow(device)` is how every other page (Overview, Other devices, Help, Local models) lands on a device's row.
"""

DECISION_TAB_HTML = """<div class="tab" id="tabDecisions" onclick="showMainTab('decisions')">Decisions</div>"""

DECISION_CSS = r"""
  /* Decisions tab -- dc-* classes; the vc-* ones from the Voice tab, op-* dots/modal/log and lm-* text are reused */
  /* the settings use the run-settings card's two-column classes (ls-grid, ls-coltitle, ls-f, ls-why in local_settings_ui.py); only the checkbox and its numbers are new */
  .dc-check { display:flex; gap:8px; align-items:center; font-weight:600; margin-top:6px }
  .dc-row { display:flex; gap:28px; flex-wrap:wrap; align-items:center; margin-top:12px; color:var(--muted); font-size:0.9rem }
  .dc-state.dc-r { text-align:right }          /* the update words sit right beside their button */
  .dc-field { display:flex; align-items:center; gap:8px; flex-wrap:wrap }
  .dc-field input { flex:1; min-width:180px; max-width:420px; font-family:ui-monospace,Consolas,monospace; font-size:0.82rem }
  .dc-field b { min-width:96px }
  .dc-num { width:90px !important; flex:0 0 auto !important }
  .dc-sentence { display:flex; gap:6px 8px; flex-wrap:wrap; align-items:center; cursor:default }
  .dc-sentence .dc-num { width:56px !important }
  /* the numbered list of who answers: handle, number, name, model, status, link */
  .dc-ord { width:100%; border-collapse:collapse; table-layout:fixed }
  .dc-ord col.c-h { width:2.8rem } .dc-ord col.c-n { width:2rem } .dc-ord col.c-as { width:20.25rem } .dc-ord col.c-st { width:11rem }
  .dc-ord col.c-an { width:5.25rem } .dc-ord col.c-sh { width:4rem } .dc-ord col.c-ac { width:6rem } .dc-ord col.c-po { width:4.25rem }
  .dc-ord th.dc-fig, .dc-ord td.dc-fig { text-align:right; font-variant-numeric:tabular-nums }
  .dc-ord td.dc-fig.dc-soft { color:var(--muted) }
  .dc-win { display:inline-flex; margin:0 }
  .dc-ord th { font-weight:500; color:var(--muted); font-size:0.78rem; text-align:left; padding:6px 8px; border-bottom:1px solid var(--line) }
  .dc-ord td { padding:10px 8px; border-bottom:1px solid var(--line); vertical-align:middle; overflow:hidden; text-overflow:ellipsis; white-space:nowrap }
  .dc-more { padding:10px 16px; border-top:1px solid var(--line); text-align:right; font-size:0.8rem }
  .dc-none .lm-link { font-size:0.8rem }
  .dc-ord td.dc-h { overflow:visible; text-overflow:clip }
  .dc-ord select { max-width:100% }
  .dc-ord-note td { white-space:normal; padding-top:0 }
  .dc-n { color:var(--muted) } .dc-grip { cursor:grab; color:var(--muted); user-select:none; padding:2px 4px; border-radius:4px } .dc-grip:focus-visible { outline:2px solid var(--accent) }
  .dc-ord-row[draggable="true"]:active { opacity:.7 }
  /* one row per device, like the Voice tab's */
  .dc-devs { padding:2px 0 4px }
  .dc-dev { display:grid; grid-template-columns:minmax(0, 1.2fr) minmax(0, 1.4fr) minmax(0, 1.3fr); gap:6px 16px; align-items:center; padding:10px 14px }
  .dc-dev > * { min-width:0; overflow-wrap:anywhere }
  .dc-nm { display:flex; align-items:center; gap:6px; min-width:0 }
  .dc-nm > .op-dot { flex:none }
  .dc-nm > .mp-ar { flex:none; width:14px; text-align:left }
  .dc-can > .dc-dev { cursor:pointer }
  .dc-can > .dc-dev > .dc-act, .dc-can > .dc-dev > .dc-extra { cursor:default }
  .dc-nm > b { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; min-width:0 }
  .dc-nm .dc-sm { white-space:nowrap; overflow:hidden; text-overflow:ellipsis; min-width:0 }
  .dc-dev.dc-grey .dc-nm, .dc-dev.dc-grey .dc-state { opacity:.55 }
  .dc-sm { display:block; color:var(--muted); font-size:0.8rem; line-height:1.5 }
  .dc-nm .dc-sm { display:inline }
  .dc-act { display:flex; gap:8px; justify-content:flex-end; flex-wrap:wrap }
  .dc-extra { grid-column:1 / -1 }
  .dc-extra .vc-warn { margin:0 }
  .dc-extra .op-dot { flex:none; margin-top:5px }
  .dc-state .vc-bar { margin:6px 0 4px 0 }
  .dc-pickhead { color:var(--muted); font-size:0.85rem; margin:2px 0 4px }
  .dc-opt { display:flex; gap:12px; align-items:flex-start; padding:8px 0; cursor:pointer }
  .dc-opt:focus-visible { outline:2px solid var(--accent); border-radius:6px }
  .dc-opt > div { flex:1; min-width:0 }
  /* under the picked model's row: the one line and Download, or the bar and its buttons; the buttons keep to the card's right edge, so nothing moves when a download starts */
  .dc-under { display:flex; align-items:center; gap:12px; flex-wrap:wrap; margin-top:6px }
  .dc-under .mp-wl, .dc-under .vc-warn { margin:0 }
  .dc-under > .dc-lines { flex:1 1 260px; min-width:0 }
  .dc-under .vc-bar { flex:1; max-width:320px; margin:0 }
  .dc-under .dc-btns { margin-left:auto; flex:none; display:flex; gap:8px }
  .dc-mlist.dc-off { opacity:.45; pointer-events:none }
  #dcSelRun:disabled { opacity:.45 }
  .dc-rad { flex:none; width:16px; height:16px; border-radius:50%; border:2px solid var(--muted); margin-top:3px }
  .dc-rad.on { border-color:var(--accent); background:radial-gradient(var(--accent) 45%, transparent 50%) }
  .dc-optn { font-weight:600 } .dc-rec { color:var(--accent); font-size:0.8rem; font-weight:400; margin-left:8px }
  /* the restart status beside the Model list: fixed height, so it adds no line; it wraps under the list only on a narrow window */
  .dc-mrow { min-height:34px }
  .dc-mstat { display:flex; gap:8px; align-items:center; min-width:0; flex:1 1 220px; min-height:34px; color:var(--muted); font-size:0.82rem }
  .dc-mstat .op-dot { flex:none }
  .dc-mstat .dc-mtxt { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; min-width:0 }
  .dc-mstat > .mp-wl { flex:0 1 auto; min-width:0 }
  /* A plain status line (Gemini's "(status?)" words, 2026-12-04): its lead-in in bold, never amber; `values` as the same small chips as a warning line */
  .dc-plain { color:var(--muted) }
  .dc-plain b { color:var(--text); font-weight:600 }
  .dc-plain code.mp-wl-v { font-family:Consolas, monospace; font-size:0.85em; padding:0 6px; border-radius:4px; background:var(--bg); border:1px solid var(--line); color:var(--text) }
  .dc-mstat button { flex:none; margin-left:auto }
  .dc-mrow select:disabled { opacity:.55; cursor:not-allowed }
  .dc-flash { outline:2px solid var(--accent); outline-offset:-2px; border-radius:8px }
  .dc-head { display:flex; align-items:center; gap:14px; flex-wrap:wrap; margin-bottom:4px }
  /* the page as cards (design/mockup-decisions-page.html, 2026-11-24): a header strip with the accent heading, then the body */
  .card.dc-c { padding:0; overflow:hidden }
  .dc-ch { display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap; padding:12px 16px; border-bottom:1px solid var(--line) }
  .dc-ct { margin:0; color:var(--accent-text); font-size:0.74rem; font-weight:700; letter-spacing:0.07em; text-transform:uppercase }
  .dc-cnt { display:inline-block; font-size:0.72rem; line-height:1.5; padding:0 8px; border-radius:99px; border:1px solid var(--line); color:var(--muted); margin-left:8px; font-variant-numeric:tabular-nums }
  .dc-sub { color:var(--muted); font-size:0.82rem; margin-top:2px }
  .dc-bd { padding:14px 16px }
  .dc-bd p { margin:0 0 8px }
  .dc-ext { display:inline-flex; align-items:center; gap:6px; font-size:0.85rem; padding:4px 12px; border-radius:7px; border:1px solid var(--line); color:var(--text); text-decoration:none; white-space:nowrap }
  .dc-ext:hover { border-color:var(--accent); color:var(--accent-text) }
  .dc-fold > summary { cursor:pointer; color:var(--text); list-style:none; margin-top:4px }
  .dc-fold > summary::-webkit-details-marker { display:none }
  .dc-fold > summary::before { content:"\25B8"; color:var(--muted); margin-right:8px }
  .dc-fold[open] > summary::before { content:"\25BE" }
  .dc-fold > summary:focus-visible { outline:2px solid var(--accent); outline-offset:2px; border-radius:4px }
  .dc-fold > .mp-card { margin-top:10px }
  .dc-del { color:var(--muted) } .dc-del:hover, .dc-del:focus-visible { color:var(--err-text, var(--err)); border-color:var(--err-text, var(--err)) }
  /* one bordered block per device (design/mockup-decisions-where-they-run.html, version 4): the device in use first, with the running card's 3px green bar */
  .dc-blk { margin:12px 16px; border:1px solid var(--line); border-radius:9px; background:color-mix(in srgb, var(--text) 3%, var(--panel)) }
  .dc-blk.dc-on { border-left:3px solid var(--ok) }
  .dc-blkbd { padding:2px 14px 14px 38px }
  .dc-lab { display:block; font-size:0.72rem; font-weight:700; letter-spacing:0.06em; text-transform:uppercase; color:var(--muted); margin:6px 0 4px }
  .dc-labrow { display:flex; align-items:center; gap:14px; min-height:34px }
  .dc-labrow .dc-lab { margin:0 }
  .dc-opt.dc-optoff { cursor:not-allowed; opacity:.55 }
  .dc-runon { display:flex; align-items:center; gap:10px 14px; flex-wrap:wrap; margin-top:10px }
  .dc-runon .dc-lab { margin:0 }
  .dc-connect { padding:12px 16px 0 }          /* the How to connect SkyrimNet fold lines up with the device blocks under it */
  .dc-two { display:grid; grid-template-columns:1fr 1fr; gap:18px }
  @media (max-width:800px) { .dc-two { grid-template-columns:1fr } }
  .dc-ordwrap { overflow-x:auto }
  .dc-ord.dc-flat { min-width:66rem }
  .dc-ord.dc-flat th { background:color-mix(in srgb, var(--text) 4%, var(--panel)); text-transform:uppercase; letter-spacing:0.06em; font-size:0.71rem; font-weight:600; padding:8px 14px }
  .dc-ord.dc-flat td { padding:10px 14px }
  .dc-ord.dc-flat th.dc-fig, .dc-ord.dc-flat td.dc-fig { padding-left:6px; padding-right:10px }
  .dc-ord.dc-flat col.c-n { width:2.4rem } .dc-ord.dc-flat th:nth-child(2), .dc-ord.dc-flat td.dc-n { padding-left:6px; padding-right:6px; text-align:center }
  .dc-ord.dc-flat th:nth-child(1), .dc-ord.dc-flat td.dc-h { padding-left:16px; padding-right:4px }
  .dc-ord.dc-flat tr.dc-dim { opacity:.65 } .dc-ord.dc-flat tr.dc-dim:hover, .dc-ord.dc-flat tr.dc-dim:focus-within { opacity:1 }
  .dc-ord.dc-flat tr.dc-ord-row:hover td { background:color-mix(in srgb, var(--text) 4%, transparent) }
  .dc-rules { background:color-mix(in srgb, var(--text) 4%, var(--panel)); border-top:1px solid var(--line); padding:12px 16px; display:flex; flex-direction:column; gap:8px; font-size:0.86rem }
  .dc-rules .dc-check { margin-top:0; font-weight:400 }
  .dc-rules .dc-sentence { font-weight:400 }
  .dc-card-head-btn { display:inline-flex; align-items:center }
  @media (max-width:900px) { .dc-dev { grid-template-columns:minmax(0, 1fr) } .dc-act { justify-content:flex-start } }
"""

DECISION_PANE_HTML = """
  <div id="paneDecisions" style="display:none">
    <div id="dcModalBox" class="op-modal" style="display:none" onclick="if (event.target === this && !dcStays()) dcCloseModal()"></div>
    <div id="dcBody"><div class="lm-muted">Looking at your devices…</div></div>
  </div>
"""

# What stays on the Local models tab (the chat models and the graphics-memory panel only): one muted line, and no card.
LOCAL_MODELS_LINE_HTML = """
  <p class="lm-muted" id="dcLocalLine" style="margin:14px 0 0">Quick decisions have their own tab. <a class="lm-link" onclick="dcGoRow()">Open Decisions</a></p>
"""

DECISION_JS = r"""// ---------------- Decisions tab (the local decision model, one row per device) ----------------
let dcSt = null, dcTimer = null, dcLoading = false;
let dcFits = {};                  // per device: { fit, error, at, loading }
let dcMenu = false, dcModal = null, dcNote = '', dcErr = '', dcRestart = false;
let dcBusy = {};                 // device -> 'start' | 'stop' | 'restart' while that button's call is still running (the server's own state takes over after it)
let dcSwitched = '';              // the one amber line after Cloud only moved the first choice to a key (until the next change)
const DC_CLOUD = { box: 'Cloud only: never start a local decision model.' };
let dcSamples = {};               // device -> [[seconds, bytes done]] for an honest "time left"
let dcSource = 'gaming-pc';       // where another device gets its files: 'gaming-pc' (copied from this device) | 'that-pc' (it downloads them itself); the one click always uses the first
let dcFail = {};                  // device -> the message of a Set it up that was refused or failed, until the next try
let dcCancelled = {};             // device -> true once its install was cancelled (until the next one starts)
let dcPaused = {};                // another device -> true once its install was paused (this device's own pause is remembered by the server, so it survives a restart)
let dcWin = (function () { try { const w = localStorage.getItem('dcStatsWindow'); return w === 'hour' || w === 'today' || w === 'all' ? w : 'today'; } catch (e) { return 'today'; } })();
let dcStats = null, dcStatsAt = 0, dcStatsBusy = false;          // the per-model figures of the window shown (answered, share, certainty, passed on), read at most every 5 seconds
const DC_WINDOWS = [['hour', 'Last hour'], ['today', 'Today'], ['all', 'All time']];
const DC_FIG_HEADS = [['Answered', 'Decisions this model gave the final answer to.'], ['Share', 'Its part of all the answers.'], ['Average certainty', 'How sure it said it was, on average.'],
  ['Passed on', 'Times it was asked and the next model took over because it was too slow or not sure enough.']];
let dcWantRow = null, dcFlash = null, dcLast = '';   // a device row another page asked to be shown; the row being flashed; the markup last drawn

function dcGb(bytes) { return (bytes / 1073741824).toFixed(1); }
function dcSelected() { return dcSt && (dcSt.models || []).find(m => m.key === dcSt.settings.model) || { key: 'kev-4b', label: 'Kev-4B', blurb: '', graphicsBytes: 5 * 1073741824, diskBytes: 4.5e9 }; }
function dcSafe(k) { return String(k).replace(/[^A-Za-z0-9_-]/g, c => '_' + c.charCodeAt(0).toString(16)); }

// ---- loading ----
function dcOpened() {
  dcLoad();
  if (!dcTimer) dcTimer = setInterval(dcLoad, 2000);
}
try { document.addEventListener('visibilitychange', () => { if (!document.hidden && dcTimer) dcLoad(); }); } catch (e) {}
function dcClosed() { if (dcTimer) { clearInterval(dcTimer); dcTimer = null; } }
async function dcLoad() {
  if (dcLoading || (document.hidden && dcSt)) return;        // (a hidden browser tab asks for nothing more; it refreshes the moment it is shown again; a round never starts while one is running. The FIRST load is never held back)
  dcLoading = true;
  try {
    const r = await fetchWithin('/config/decisions/status');
    if (!r.ok) throw new Error('status ' + r.status);
    dcSt = await r.json();
    dcErr = dcErr === 'LOAD' ? '' : dcErr;
    for (const dev of dcDevices()) {
      const i = dcInfo(dev.k);
      if (dcCanSetUp(i) && !i.installed && !(i.install && i.install.state === 'running')) dcWantFit(dev.k);
    }
  } catch (e) { if (!dcSt) { dcErr = 'LOAD'; (typeof reportDrawFailure === 'function' && reportDrawFailure('decisions', e, 'dcBody', "Can't reach decision status · Couldn't read the local decision model's state. Check that MultiProxy is still running.")); } }
  dcLoading = false;
  await dcLoadStats(false);
  try { dcRender(); } catch (e) { (typeof reportDrawFailure === 'function' && reportDrawFailure('decisions', e, 'dcBody', "Can't reach decision status · Couldn't read the local decision model's state. Check that MultiProxy is still running.")); }
}
async function dcLoadStats(force) {
  if (dcStatsBusy || (!force && dcStats && dcStats.window === dcWin && Date.now() - dcStatsAt < 5000)) return;
  dcStatsBusy = true;
  const win = dcWin;
  try { const r = await fetchWithin('/config/decisions/stats?window=' + encodeURIComponent(win)); if (r.ok) { const d = await r.json(); if (win === dcWin) { dcStats = d; dcStatsAt = Date.now(); } } } catch (e) {}
  dcStatsBusy = false;
}
function dcPickWindow(w) {
  if (w === dcWin) return;
  dcWin = w; dcStats = null;
  try { localStorage.setItem('dcStatsWindow', w); } catch (e) {}
  dcLast = ''; dcRender();
  dcLoadStats(true).then(() => { dcLast = ''; dcRender(); });
}
function dcFigCells(id) {
  const f = dcStats && dcStats.window === dcWin ? (dcStats.rows || {})[id] : null;
  const one = (v, t) => '<td class="dc-fig' + (v === null || v === undefined ? ' dc-soft">-' : '">' + t) + '</td>';
  if (!f || f.answered === null || f.answered === undefined) return one(null) + one(null) + one(null) + one(null);
  return one(f.answered, f.answered) + '<td class="dc-fig dc-soft">' + f.share + '%</td>' + one(f.certainty, f.certainty + '%') + one(f.passed, f.passed);
}
function dcCard(gpu) { return gpu && gpu.name ? opShortCard(gpu.name) + (gpu.memoryGb ? ', ' + Math.round(gpu.memoryGb) + ' GB' : '') : ''; }
function dcShowPc(k) { const p = ((dcSt && dcSt.pcs) || []).find(x => x.id === k); return (p && p.name) || k; }          // a device's name as typed or found (MSI); its id (msi) is only the key
function dcPcName(k) { return k === 'this' ? 'this device' : dcShowPc(k); }
function dcWhere(k) { return k === 'this' ? (((dcSt && dcSt.thisPc) || {}).name || 'This PC') + ' (this PC)' : dcShowPc(k); }          // the device the local decision model runs on, by name (the same words as Quick Switch)
function dcDevName(k) { return k === 'this' ? 'This device' : dcShowPc(k); }
function dcCanSetUp(i) { return i.online !== false && i.hasSupport !== false; }
function dcWantFit(k) {
  const cur = dcFits[k];
  if (cur && (cur.loading || Date.now() - cur.at < 30000)) return;
  dcFits[k] = { ...(cur || {}), loading: true, at: cur ? cur.at : 0 };
  fetch('/config/decisions/fit' + (k === 'this' ? '' : '?pc=' + encodeURIComponent(k))).then(async r => { const d = await r.json().catch(() => ({})); if (!r.ok) throw new Error(d.detail || ''); return d; })
    .then(d => { dcFits[k] = { fit: d, at: Date.now() }; dcRender(); },
      e => { dcFits[k] = { fit: null, error: (e && e.message) || (k === 'this' ? "Couldn't check this device · MultiProxy couldn't check this device right now." : "Couldn't check " + dcShowPc(k) + ' · MultiProxy couldn\'t check `' + dcShowPc(k) + '` right now.'), at: Date.now() }; dcRender(); });
}
// this device first, then every paired device
function dcDevices() {
  const st = dcSt, out = [{ k: 'this', name: 'This device', sub: [(st.thisPc || {}).name, dcCard((st.thisPc || {}).gpu).replace(', ', ' · ')].filter(Boolean).join(' · '), gpu: (st.thisPc || {}).gpu }];
  (st.pcs || []).forEach(p => out.push({ k: p.id, name: p.name || p.id, sub: dcCard(p.gpu).replace(', ', ' · '), gpu: p.gpu }));
  return out;
}
// everything the tab draws for one device, in the shape the status has for the one that runs it
function dcInfo(k) {
  const st = dcSt;
  const shared = { key: k, settings: st.settings, models: st.models, cloudKey: st.cloudKey, cloudOnlyWords: st.cloudOnlyWords, typesafeKey: st.typesafeKey, nanoKey: st.nanoKey, nanoLine: st.nanoLine, typesafeLine: st.typesafeLine, nanoActive: st.nanoActive, providers: st.providers || [], lastAnswer: st.lastAnswer, providerName: st.providerName, apiKeyWord: st.apiKeyWord,
    address: st.address, localName: st.localName, downloads: st.downloads, online: true, hasSupport: true, jobError: '' };
  if (k === 'this') return { ...(k === st.location ? st : (st.thisEngine || {})), ...shared };
  const p = (st.pcs || []).find(x => x.id === k) || {};
  const base = k === st.location ? st : { ...(p.decisions || {}), installed: !!(p.decisions && p.decisions.installed) };
  const i = { ...base, ...shared, online: p.online !== false && p.heard !== false, hasSupport: p.hasDecisions !== false };          // (a device that has said nothing yet is treated as not answering: never "not installed")
  const job = p.job;
  if (job && job.state === 'running') i.install = job;
  else if (job && job.state === 'error') i.jobError = job.error;
  if (!i.online) {
    i.state = 'unreachable';
    const lk = p.lastKnown;                  // what the device last said about its decision model, kept by MultiProxy (decision_wiring.py)
    if (lk && !i.installed) { i.installed = !!lk.installed; i.model = i.model || lk.model || undefined; i.installedModels = (i.installedModels && i.installedModels.length) ? i.installedModels : (lk.installedModels || []); }
  }
  return i;
}

// ---- the models of one device ----
function dcRecommendedKey(dev) {
  const mb = dev.gpu && dev.gpu.memoryGb ? dev.gpu.memoryGb * 1024 : 0;
  return mb && mb < 4 * 1024 ? 'laya' : 'kev-4b';
}
// A device has a decision engine once any decision model is on it; the model picked may still have to be downloaded there.
function dcHasEngine(i) { return !!(i.installed || (i.installedModels || []).length); }
function dcHas(i, key) { return (i.installedModels || []).includes(key) || !!(i.installed && key === dcSt.settings.model); }
// What is still to download ON THAT DEVICE: nothing for a model it has, or whose files it keeps from before.
function dcMissing(m, k) {
  if (dcHas(dcInfo(k), m.key)) return 0;
  if (!m.files) return m.diskBytes || 0;
  const rep = k === 'this' ? dcSt.downloads : ((((dcSt.pcs || []).find(x => x.id === k) || {}).decisions) || {}).downloads;
  const kept = (rep && rep.files) || [];
  return m.files.filter(f => !kept.some(x => x.name === f.name && x.size === f.size)).reduce((n, f) => n + f.size, 0);
}
// The model "Set it up" installs: the recommended one for that device's card. The model is one saved choice for wherever it runs, so one the device in use has working is kept.
function dcSetupKey(dev) {
  const models = dcSt.models || [], has = key => models.some(m => m.key === key), saved = dcSt.settings.model, loc = dcSt.location || 'this';
  const rec = dcRecommendedKey(dev);
  if (saved !== rec && loc !== dev.k && has(saved) && dcHas(dcInfo(loc), saved)) return saved;
  return has(rec) ? rec : (models[0] ? models[0].key : 'kev-4b');
}
let dcDlModel = {};               // device -> the model its install was started with (the bar stays under that row)
function dcDlKey(k) { return dcDlModel[k] || dcSt.settings.model; }
// An install on the device in use that already has another model: a model download, shown under its row. Anything else is a setup, shown in the device's row.
function dcModelDownload(k, i) { return k === (dcSt.location || 'this') && (i.installedModels || []).some(x => x !== dcDlKey(k)); }
// The radio list of models. A pick switches the model (not while it restarts). With no engine yet the list is greyed and out of reach, the model Set it up installs marked.
function dcModelList(dev, i) {
  const models = dcSt.models || [], rec = dcRecommendedKey(dev), none = !dcHasEngine(i), off = !none && dcModelRestarting();
  const going = (i.install && i.install.state === 'running') || i.paused || dcPaused[dev.k];
  const sel = none ? (going ? dcDlKey(dev.k) : dcSetupKey(dev)) : dcSt.settings.model;
  const under = none ? '' : dcUnder(dev, i), at = under && going ? dcDlKey(dev.k) : sel;
  return '<div class="dc-mlist' + (none ? ' dc-off' : '') + '" role="radiogroup" aria-label="Model">' + models.map(m => {
    const on = m.key === sel, act = on || off || none ? '' : 'dcSetting({ model: \'' + jsq(m.key) + '\' })';
    return '<div class="dc-opt' + (off ? ' dc-optoff' : '') + '" role="radio" aria-checked="' + on + '" tabindex="' + (none ? '-1' : '0') + '"' + (off || none ? ' aria-disabled="true"' : '') +
      (act ? ' onclick="' + act + '" onkeydown="if (event.key === \' \' || event.key === \'Enter\') { event.preventDefault(); ' + act + '; }"' : '') + '>' +
      '<span class="dc-rad' + (on ? ' on' : '') + '"></span><div><div class="dc-optn">' + esc(m.label) + (m.key === rec ? '<span class="dc-rec">Recommended</span>' : '') + '</div>' +
      '<div class="dc-sm">' + esc(m.blurb) + ' ' + esc(dcSizes(m, dev.k)) + '</div>' + (m.key === at ? under : '') + '</div></div>';
  }).join('') + '</div>';
}
// Who answers while the local model can't: the next one in the real order, '' when nothing would.
function dcNextName(i) {
  const n = dcSt.nextAnswer;
  if (!n) return '';
  return n.name || dcSvc(n.step, i, i).name;
}
// Under the picked model's row on the device in use: the download (running or paused), or the one line about a model that is not downloaded, with its button.
function dcUnder(dev, i) {
  const k = dev.k, q = jsq(k);
  if (i.online === false) return '';
  const j = i.install && i.install.state === 'running' ? i.install : null;
  const row = (body, btns) => '<div class="dc-under">' + body + '<span class="dc-btns">' + btns + '</span></div>';
  const bar = pct => '<div class="vc-bar"><i style="width:' + pct + '%"></i></div>';
  if (j) {
    if (!dcModelDownload(k, i)) return '';
    const b = dcInstallBits(k, j);
    return row(bar(b.pct) + '<span class="dc-sm">' + esc(b.line) + '</span>', b.cancel ? (b.pause ? '<button class="ghost" onclick="dcPause(\'' + q + '\')">Pause</button>' : '') + '<button class="ghost" onclick="dcCancel(\'' + q + '\')">Cancel</button>' : '');
  }
  if (!i.installed && (i.paused || dcPaused[k])) {
    if (!dcModelDownload(k, i)) return '';
    const p = i.paused || {};
    return row((p.total ? bar(Math.min(100, Math.round(p.done * 100 / p.total))) : '') + '<span class="dc-sm">Paused' + (p.done ? ' · ' + dcGb(p.done) + ' GB downloaded' : '') + '. Your download progress is saved.</span>',
      '<button class="primary" onclick="dcResume(\'' + q + '\')">Resume</button><button class="ghost" onclick="dcStopPause(\'' + q + '\')">Cancel</button>');
  }
  const key = dcSt.settings.model, m = (dcSt.models || []).find(x => x.key === key);
  if (!m || dcHas(i, key)) return '';
  const fit = (dcFits[k] || {}).fit, refused = !!(fit && fit.verdict === 'refuse');
  const bad = dcFail[k] || i.jobError || (i.install && i.install.state === 'error' ? i.install.error : '');
  const note = dcSt.modelNote && dcSt.modelNote.kind === 'notInstalled' ? dcSt.modelNote : null;
  const next = dcNextName(i);
  const line = refused ? (fit.reasons || []).map(x => dcWarn(esc(x))).join('')
    : bad ? dcWarn(dcLead('Setup failed', esc(bad)))
    : note ? dcPlain(esc(note.words))                    // the device still answers with the model it had: that line is the one message
    : dcWarn('Model not downloaded · ' + (next ? esc(next) + ' is answering for now.' : 'Nothing is answering decisions right now.') + ' Press <b>Download</b>.');
  const size = dcMissing(m, k);
  return row('<div class="dc-lines">' + line + '</div>', '<button class="primary"' + (refused || dcModelRestarting() ? ' disabled' : '') + ' onclick="dcDownload(\'' + q + '\')">Download' + (size ? ' (' + dcGb(size) + ' GB)' : '') + '</button>');
}
function dcSizes(m, k) {
  const left = dcMissing(m, k);
  return (left > 0 ? 'Download about ' + dcGb(left) + ' GB; needs' : 'Already downloaded; needs') + ' about ' + dcGb(m.graphicsBytes) + ' GB of graphics memory.';
}
function dcNeeds(m) {
  return 'needs about ' + Math.max(1, Math.round(m.graphicsBytes / 1073741824)) + ' GB of graphics memory' + (m.diskBytes > 0 ? ' and ' + dcGb(m.diskBytes) + ' GB of disk space' : '');
}
function dcAbout(m) {
  return 'Needs about ' + Math.max(1, Math.round(m.graphicsBytes / 1073741824)) + ' GB of graphics memory' + (m.diskBytes > 0 ? ' and ' + dcGb(m.diskBytes) + ' GB of disk space' : '') + '.';
}
function dcModelLabel(key) { const m = (dcSt.models || []).find(x => x.key === key); return m ? m.label : (key || 'The decision model'); }
function dcRunOnOptions(cur) {
  return [['automatic', 'Automatic'], ['gpu', 'Graphics card'], ['cpu', 'System memory']].map(o => '<option value="' + o[0] + '"' + (cur === o[0] ? ' selected' : '') + '>' + o[1] + '</option>').join('');
}

// ---- the rows: "Where decisions run" ----
function dcStatusText(s) {
  if (s.state === 'ready') {
    const busy = s.waiting ? esc(s.label) + '. ' : '';
    if (s.runOn === 'cpu') {
      if (/graphics card is too full/.test(s.runOnReason || '')) return busy + 'Ready. Using system memory because your graphics card is full. Answers will be slower.';
      return busy + 'Ready. Using system memory.';
    }
    return busy + 'Ready.';
  }
  if (s.state === 'stopped') return s.runnerMissing ? 'Needs the engine.' : 'Stopped.';
  return esc(s.detail || s.label || '');
}
// the install in a row: which step of how many, the bar, and the words under it (the main device's own words while it downloads or copies for that device)
function dcInstallBits(k, j) {
  const own = !!(j.message && j.stage !== 'installing'), only = !!j.runnerOnly;
  let step, of;
  if (k === 'this') { of = 3; step = { engine: 1, model: 2, warmup: 3 }[j.step] || 1; }
  else { of = 4; step = j.stage === 'preparing' ? 1 : j.stage === 'copying' ? 2 : (j.step === 'warmup' ? 4 : 3); }
  let line;
  if (own) line = j.message + (j.total ? ' (' + dcGb(j.done) + ' of ' + dcGb(j.total) + ' GB).' : '');
  else if (j.step === 'engine') line = 'Getting the engine software (one time)…';
  else if (j.step === 'model') line = 'Downloading the decision model (' + dcGb(j.done) + ' of ' + dcGb(j.total) + ' GB).';
  else line = 'Getting ready: doing a quick test.';
  const eta = (own ? !!j.total : j.step === 'model') && j.left ? '· ' + j.left : '';          // worded and measured by the server (download_meter.py): nothing until the speed is known
  const pct = only ? (j.total ? Math.min(100, Math.round(j.done * 100 / j.total)) : 0) : j.step === 'warmup' && !own ? 100 : ((j.step === 'engine' && !own) ? 0 : Math.min(100, Math.round(j.done * 100 / (j.total || 1))));
  return { line: line.replace(/\.$/, '') + (eta ? ' ' + eta : '.'), pct, step, of, only, cancel: !(j.step === 'warmup' && !own), pause: !(j.step === 'warmup' && !own) };
}
function dcUsingLine(dev) {              // "Nothing was changed: ..." names the device the decisions are still going to (nothing, when no device has the model)
  const loc = dcSt.location || 'this';
  return loc !== dev.k && dcHasEngine(dcInfo(loc)) ? 'Nothing changed: decisions still go to `' + esc(dcDevName(loc)) + '`.' : 'Nothing was changed.';
}
// The tab's warning line: the shared one (steps_ui.mpWarn, "Lead-in · details"). `text` is already made safe (it may hold a link or <b>); `values` in backticks become chips.
// `dot` 'off' (red) makes it an error line.
function dcChips(html) { return String(html).replace(/`([^`]*)`/g, '<code class="mp-wl-v">$1</code>'); }
function dcWarn(text, dot) { return mpWarn(dcChips(text), { html: true, err: dot === 'off' || dot === 'bad', cls: 'vc-warn' }); }
// The tab's own lead-in for a reason that has none yet (a reason from the server usually brings its own: "Not enough disk space · ...").
function dcLead(lead, text) { return String(text).indexOf(' · ') > 0 ? text : lead + ' · ' + text; }
// A plain status line (no amber): the lead-in in bold, then the details. `text` is already made safe.
function dcPlain(text, cls) {
  const s = String(text), at = s.indexOf(' · ');
  return '<div class="lm-muted dc-plain' + (cls ? ' ' + cls : '') + '">' + (at > 0 ? '<b>' + s.slice(0, at) + '</b> · ' + dcChips(s.slice(at + 3)) : dcChips(s)) + '</div>';
}
// A row's own explanation under its status word (a stop or a problem): the lead-in in bold, then the details, in the row's small muted text.
function dcSub(text) {
  const s = esc(text || ''), at = s.indexOf(' · ');
  return at > 0 ? '<b>' + s.slice(0, at) + '</b> · ' + dcChips(s.slice(at + 3)) : dcChips(s);
}
function dcRowBits(dev) {
  const k = dev.k, i = dcInfo(k), st = dcSt, here = k === (st.location || 'this'), q = jsq(k);
  const j = i.install && i.install.state === 'running' ? i.install : null;
  const r = { dot: 'off', word: '', sub: '', bar: '', acts: '', extra: '', grey: false };
  if (st.settings && st.settings.cloud_only) {            // Cloud only: no device runs one, so every row reads Not used (an installed copy can still be uninstalled)
    r.grey = true; r.dot = 'idle'; r.word = 'Not used';
    if (dcHasEngine(i) && i.online !== false && i.hasSupport !== false) r.acts = '<button class="ghost dc-del" onclick="dcAskUninstall(\'' + q + '\')">Uninstall</button>';
    return r;
  }
  if (i.online === false) {
    r.grey = true; r.word = 'Offline';          // (red dot, as before and as the Voice tab: the model it runs is out of reach. The model it last had is shown, never "not installed")
    if (i.installed) {
      if (i.model) r.sub = esc(dcModelLabel(i.model));
      if (here) {
        r.sub += '<span class="dc-sm">Waiting for ' + esc(dcShowPc(k)) + ' to come online.</span>';
        if (!((st.pcs || []).find(x => x.id === k) || {}).autostart) r.extra += dcPlain('Won\'t start on its own · Select <a onclick="dcAuto(true, \'' + q + '\')">Start when MultiProxy starts</a> to launch it automatically.');
      }
    }
  } else if (i.hasSupport === false) {
    r.grey = true; r.word = 'Courier needs update'; r.dot = 'warn';
    const uc = ucInline(k, dcDevName(k));          // the same Update Courier help as the Other devices tab
    r.sub = uc.text + (!uc.btn && typeof ucFixAfter === 'function' ? ' ' + ucFixAfter('', k) : ''); r.acts = uc.btn; r.right = !!uc.btn;
  } else if ((j || (!i.installed && (i.paused || dcPaused[k]))) && dcModelDownload(k, i) && i.state !== 'ready') {
    r.dot = 'idle'; r.word = 'Not ready';          // a model download: its bar and buttons are under the model's row
  } else if (j && !dcModelDownload(k, i)) {
    const b = dcInstallBits(k, j);
    r.dot = 'warn'; r.word = 'Installing, step ' + b.step + ' of ' + b.of;
    r.bar = '<div class="vc-bar"><i style="width:' + b.pct + '%"></i></div>';
    r.sub = esc(b.line);
    if (b.cancel) r.acts = (b.pause ? '<button class="ghost" onclick="dcPause(\'' + q + '\')">Pause</button>' : '') + '<button onclick="dcCancel(\'' + q + '\')">Cancel</button>';
  } else if (!i.installed && (i.paused || dcPaused[k]) && !dcModelDownload(k, i)) {
    const part = i.paused && i.paused.done ? ' · ' + dcGb(i.paused.done) + ' GB downloaded' : '';
    r.dot = 'idle'; r.word = 'Paused' + part;
    if (i.paused && i.paused.total) r.bar = '<div class="vc-bar"><i style="width:' + Math.min(100, Math.round(i.paused.done * 100 / i.paused.total)) + '%"></i></div>';
    r.sub = 'Your download progress is saved.';
    r.acts = '<button class="primary" onclick="dcResume(\'' + q + '\')">Resume</button><button class="ghost" onclick="dcStopPause(\'' + q + '\')">Cancel</button>';
  } else if (!dcHasEngine(i) && !['starting', 'getting_ready'].includes(i.state)) {
    r.word = 'Not set up'; r.dot = 'none';
    const f = dcFits[k] || {}, fit = f.fit;
    let ok = true;
    if (f.loading && !fit) { ok = false; r.sub += '<span class="dc-sm">Checking ' + esc(dcPcName(k)) + '…</span>'; }
    else if (!fit) { ok = false; r.extra += dcWarn(esc(f.error || (k === 'this' ? "Couldn't check this device · MultiProxy couldn't check this device right now." : "Couldn't check " + dcPcName(k) + ' · MultiProxy couldn\'t check `' + dcPcName(k) + '` right now.'))); }
    else if (fit.verdict === 'refuse') { ok = false; r.extra += (fit.reasons || []).map(x => dcWarn(esc(x))).join(''); }
    else r.extra += (fit.warnings || []).map(w => dcWarn(esc(w))).join('');
    const bad = dcFail[k] || i.jobError || (i.install && i.install.state === 'error' ? i.install.error : '');
    if (bad) r.extra += dcWarn(dcLead('Setup failed', esc(bad)) + ' ' + dcUsingLine(dev));
    else if (dcCancelled[k]) r.extra += dcPlain('Setup cancelled · Downloaded files are kept, so <b>Set it up</b> continues from here. ' + dcUsingLine(dev).replace('Nothing changed: decisions still go to', 'Decisions still go to'));
    r.acts = '<button class="primary"' + (ok ? '' : ' disabled') + ' onclick="dcSetUp(\'' + q + '\')">' + (bad ? 'Try again' : 'Set it up') + '</button>';
  } else if (!here) {
    const still = ['ready', 'starting', 'getting_ready'].includes(i.state) || i.leftoverRunning;      // an engine left running that nothing uses (amber, with a way to shut it down)
    r.dot = 'idle'; r.word = still ? 'Running, not in use' : 'Installed, not in use';          // a plain status, so a grey dot: nothing is wrong when it is only not the one in use
    r.acts = (still ? (dcBusy[k] === 'stop' ? '<button disabled>Shutting down...</button>' : '<button class="ghost dc-del" onclick="dcAct(\'' + q + '\', \'stop\')">Shut down</button>') : '') +
      '<button class="primary" onclick="dcUse(\'' + q + '\')">Use it</button><button class="ghost dc-del" onclick="dcAskUninstall(\'' + q + '\')">Uninstall</button>';
    const bad = dcFail[k] || i.jobError;
    if (bad) r.extra += dcWarn(esc(bad));
  } else if (!dcHas(i, st.settings.model) && !['ready', 'starting', 'getting_ready', 'unreachable'].includes(i.state)) {
    r.dot = 'idle'; r.word = 'Not ready';          // the model picked is not downloaded here: the one line about it is under its row
    if (i.leftoverRunning) r.acts = '<button class="ghost dc-del" onclick="dcAct(\'' + q + '\', \'stop\')">Shut down</button>';
    const fit = (dcFits[k] || {}).fit;
    if (fit && fit.verdict !== 'refuse') r.extra += (fit.warnings || []).map(w => dcWarn(esc(w))).join('');
  } else {
    const canStart = ['stopped', 'died', 'error'].includes(i.state);
    r.dot = i.state === 'ready' ? 'on' : (i.state === 'starting' || i.state === 'getting_ready') ? 'warn' : (i.state === 'stopped' ? (i.runnerMissing ? 'warn' : 'idle') : 'off');       // stopped is grey; a missing runner needs a fix (amber); died / problem stay red
    if (i.state === 'ready') {
      r.word = ''; r.on = true;          // running: the green dot and the green bar say it; the model and where it runs are in the block, under the row
    } else if (i.state === 'stopped') {
      r.word = i.runnerMissing ? 'Needs the engine' : 'Stopped';
    } else if (i.state === 'starting' || i.state === 'getting_ready') {
      r.word = esc(i.label || 'Starting'); r.sub = esc(i.detail || '');
    } else if (i.state === 'died') {
      r.word = 'Stopped unexpectedly'; r.sub = dcSub(i.detail);
    } else {
      r.word = esc(i.label || 'Problem'); r.sub = dcSub(i.detail);
    }
    if (i.state === 'unreachable') { r.word = 'Not ready'; r.sub = dcSub(i.detail); }
    const badRunner = i.runnerMissing && canStart ? (dcFail[k] || i.jobError || (i.install && i.install.state === 'error' ? i.install.error : '')) : '';
    if (canStart && i.runnerMissing) r.acts += '<button class="primary" onclick="dcGetRunner(\'' + q + '\')">' + (badRunner ? 'Try again</button>' : 'Get the engine</button>');
    else r.acts += dcPower(k, i, q, canStart);
    if (i.state !== 'unreachable' && i.state !== 'ready' && !r.acts.includes('dcOpenLog(')) r.acts += dcLogBtn(q);          // (a restart or shut down under way already drew its Log: one is enough)
    if (i.runnerMissing && canStart) r.extra += dcWarn(badRunner ? dcLead('Engine download failed', esc(badRunner)) + ' ' + dcUsingLine(dev) : 'Engine not installed · The engine software is missing.');
    if (((dcSt.settings.decision_order || [])[0] || 'local') === 'local' && canStart && !i.runnerMissing && i.state !== 'unreachable') r.extra += dcWarn('Decision model off · Decisions are going to another AI for now. Press <b>Start</b>.');
    if (dcNote) r.sub += '<span class="dc-sm">' + esc(dcNote) + '</span>';
    const bad = dcFail[k] || (i.install && i.install.state === 'error' ? i.install.error : '');
    if (bad && dcHas(i, st.settings.model)) r.extra += dcWarn(esc(bad));          // (for a model that is not downloaded it is said under that model's row)
    if (k !== 'this') {
      if (!((st.pcs || []).find(x => x.id === k) || {}).autostart) r.extra += dcPlain('Won\'t start on its own · Select <a onclick="dcAuto(true, \'' + q + '\')">Start when MultiProxy starts</a> to launch it automatically.');
    }
  }
  return r;
}
// Start / Shut down / Restart on a device row. While one runs, its button says what is happening and is off (and so is its partner), from the real state: the call
// still running (dcBusy), the server's `restarting` mark, or the engine starting. A row redrawn or reloaded mid-restart reads the same.
function dcLogBtn(q) { return '<button class="ghost" onclick="dcOpenLog(\'' + q + '\')">Log</button>'; }
function dcPower(k, i, q, canStart) {
  const starting = i.state === 'starting' || i.state === 'getting_ready';
  const busy = dcBusy[k] || (i.restarting ? 'restart' : starting ? 'start' : '');
  const act = (what, text, cls) => '<button' + (cls ? ' class="' + cls + '"' : '') + ' onclick="dcAct(\'' + q + '\', \'' + what + '\')">' + text + '</button>';
  const off = text => '<button disabled>' + text + '</button>';
  if (busy === 'start') return '<button class="primary" disabled>Starting...</button>';
  if (busy === 'restart') return off('Restarting...') + dcLogBtn(q) + off('Shut down');
  if (busy === 'stop') return off('Restart') + dcLogBtn(q) + off('Shutting down...');
  if (canStart) return act('start', 'Start', 'primary') + (i.leftoverRunning ? act('stop', 'Shut down', 'ghost dc-del') : '');          // (a copy from before still runs: Shut down ends it)
  return i.state === 'ready' ? act('restart', 'Restart', 'ghost') + dcLogBtn(q) + act('stop', 'Shut down', 'ghost dc-del') : '';
}
// One device: its own bordered block. The row (name, state, buttons), then for the device in use (`use`: its status) the Model list and Run on. The device in use also carries the menu (start with MultiProxy, waiting limit, uninstall) beside its buttons.
function dcFoldOpen(k) { return mpFoldOpen('dcdev:' + k, true); }          // (only the device in use has something to open, and it starts open)
function dcToggle(k) { mpFoldSet('dcdev:' + k, !dcFoldOpen(k)); dcMenu = false; dcRender(); }
// Closed, the row says the model and the state, and keeps on show what the opened part would have warned about (and a model download with its buttons).
function dcClosedBits(dev, use, r) {
  const i = dcInfo(dev.k), q = jsq(dev.k), n = dcSt.modelNote;
  const model = dcHasEngine(i) ? esc(dcModelLabel(i.runningModel || dcSt.settings.model)) : '';
  r.word = [r.sub.indexOf(model) < 0 ? model : '', r.word || (r.on ? 'Running' : '')].filter(Boolean).join(' · ');
  r.extra += (dcHasEngine(i) ? dcUnder(dev, i) : '') + dcModelNote(use, q) + (n && n.kind === 'failed' ? dcModelStatus(q) : '');
}
function dcRow(dev, use, tri) {
  const r = dcRowBits(dev), open = use ? dcFoldOpen(dev.k) : null;
  if (open === false) dcClosedBits(dev, use, r);
  if (use) r.acts += '<span class="vc-menu-wrap"><button class="ghost" onclick="dcToggleMenu(event)" aria-label="More">\u22ef</button>' + (dcMenu ? dcMenuHtml(dev.k) : '') + '</span>';
  return '<div class="dc-blk' + (r.on ? ' dc-on' : '') + (use ? ' dc-can" onclick="if (mpTriClick(event)) dcToggle(\'' + jsq(dev.k) + '\')' : '') + '"><div class="dc-dev' + (r.grey ? ' dc-grey' : '') + (r.on ? ' dc-on' : '') + '" id="dcRow-' + dcSafe(dev.k) + '" data-k="' + esc(dev.k) + '"><div class="dc-nm" title="' + esc(dev.name + (dev.sub ? ' · ' + dev.sub : '')) + '">' + (tri ? mpTri(open, dev.name, 'dcToggle(\'' + jsq(dev.k) + '\')') : '') + opDot(r.dot) + '<b>' + esc(dev.name) + '</b>' +
    (dev.sub ? '<span class="dc-sm">· ' + esc(dev.sub) + '</span>' : '') + '</div><div class="dc-state' + (r.right ? ' dc-r' : '') + '">' + r.word + r.bar + (r.sub ? '<span class="dc-sm">' + r.sub + '</span>' : '') + '</div>' +
    '<div class="dc-act">' + r.acts + '</div>' + (r.extra ? '<div class="dc-extra">' + r.extra + '</div>' : '') + '</div>' + (open ? dcUseBody(dev, use) : '') + '</div>';
}
// "Add it here": the Providers tab with TypeSafe selected (the same jump the Help pages use), then its key box in view and ready to type in
function dcGoKey(id) {
  goProviderKey(id || 'typesafe');
}
// ---- the card of the device in use ----
// What is under the Model box: the model RUNNING on that device against the one chosen (the server works it out: `modelNote`); nothing when they agree.
function dcModelNote(s, q) {
  const n = dcSt && dcSt.modelNote;
  if (!n || n.kind === 'restarting' || n.kind === 'failed' || n.kind === 'notInstalled') return '';          // beside the Model list (dcModelStatus), or under the model's row (dcUnder)
  const btn = '<button onclick="dcAct(\'' + q + '\', \'restart\')">Restart now</button>';
  if (n.kind === 'stillRunning') return '<div class="ls-why">' + esc(n.words) + ' ' + btn + '</div>';
  return dcPlain(esc(n.words), 'ls-why');          // offline, next start
}
// The restart status of the decision model, at the right of the Model list. Its place is always reserved (dc-mstat has a fixed height), so the card never moves.
function dcModelRestarting() { const n = dcSt && dcSt.modelNote; return !!(n && n.kind === 'restarting'); }
function dcModelStatus(q) {
  const n = dcSt && dcSt.modelNote;
  if (!n) return '<span class="dc-mstat"></span>';
  if (n.kind === 'restarting') return '<span class="dc-mstat" role="status">' + opDot('idle') + '<span class="dc-mtxt dc-plain" title="' + esc(String(n.words).replace(/`/g, '')) + '">' + dcSub(n.words) + '</span></span>';          // (a plain status, Gemini)
  if (n.kind === 'failed') return '<span class="dc-mstat dc-mfail" role="status">' + mpWarn(n.words, { tag: 'span', cls: 'dc-mtxt' }) + '<button onclick="dcAct(\'' + q + '\', \'restart\')">Restart now</button></span>';
  return '<span class="dc-mstat"></span>';
}
// Under the row of the device in use: the Model list (its restart status beside the label) and Run on.
function dcUseBody(dev, s) {
  const set = s.settings, q = jsq(dev.k), i = dcInfo(dev.k);
  return '<div class="dc-blkbd"><div class="dc-labrow dc-mrow"><span class="dc-lab">Model</span>' + dcModelStatus(q) + '</div>' + dcModelList(dev, i) + dcModelNote(s, q) +
    '<div class="dc-runon"><label class="dc-lab" for="dcSelRun">Run on</label><select id="dcSelRun"' + (dcModelRestarting() || !dcHasEngine(i) ? ' disabled' : '') + ' onchange="dcSetting({ runOn: this.value })">' + dcRunOnOptions(set.run_on) + '</select>' +
    (dcRestart && s.installed ? '<span class="lm-muted">Restart it to use this.</span><button onclick="dcAct(\'' + q + '\', \'restart\')">Restart now</button>' : '<span class="dc-sm">Takes effect next time it starts.</span>') + '</div></div>';
}
// "Who answers decisions": a numbered list, dragged into the player's own order. One row per service that is SET UP (the saved order is `settings.decision_order`, which also
// holds the ones not set up): the first one that is ready answers, a row that is not ready (stopped, starting, offline) is skipped, and the sentence under the list hands a question to the next
// model down when the current one is not sure enough or takes too long.
let dcOrdDrag = null, dcOrdFocus = null;
function dcSvc(id, s, li) {
  const loc = dcSt.location || 'this', set = s.settings;
  if (id === 'local') {
    const label = dcModelLabel((li.online !== false && li.runningModel) || set.model);          // the one answering, while the picked one is still to come
    const o = { id, name: 'Decision model', sub: '· ' + dcWhere(loc), model: '<span class="lm-muted">' + esc(label) + '</span>', dot: 'idle', word: 'Not set up' };
    if (li.online === false) { o.dot = 'idle'; o.word = 'Offline'; }          // (a device that is off, or has not answered yet, is not "not installed")
    else if (dcHasEngine(li)) {
      if (!dcHas(li, set.model) && !['ready', 'starting', 'getting_ready'].includes(li.state)) o.word = 'Not downloaded';
      else if (li.state === 'ready') { o.dot = 'on'; o.word = 'Ready'; }
      else if (li.state === 'starting' || li.state === 'getting_ready') { o.dot = 'warn'; o.word = 'Starting'; }
      else { o.dot = 'idle'; o.word = 'Stopped'; }
    }
    if (set.cloud_only) { o.dot = 'idle'; o.word = 'Not used'; }
    return o;
  }
  if (id === 'typesafe') {
    return { id, name: 'TypeSafe', sub: '', model: '<span class="lm-muted">Chosen in SkyrimNet</span>', dot: s.typesafeKey ? 'on' : 'idle', word: s.typesafeKey ? 'Ready' : 'No key' };
  }
  const p = (s.providers || []).find(x => x.id === id) || { id, label: id, models: [] };
  const keyed = id === 'nano' ? !!s.nanoKey : p.keyOk !== false;
  const ready = id === 'nano' ? (!!s.nanoKey) : !!p.ready;
  const name = id === 'nano' ? 'Nano-GPT' : String(p.label || id).replace(/^My /, '').replace(/ decision model$/, '').replace(/ key$/, '');
  const models = p.models || [];
  let model = '<span class="lm-muted">-</span>';
  const own = id === 'nano';          // Nano-GPT adds new decision models before any list shows them: its box ends with "Type your own"
  if (ready && own && dcOwn[id]) {
    model = '<input type="text" id="dcOwnBox" maxlength="100" placeholder="maker/model" autocomplete="off" onkeydown="if (event.key === \'Enter\') dcOwnSave(\'' + jsq(id) + '\')"> ' +
      '<button class="primary" onclick="dcOwnSave(\'' + jsq(id) + '\')">Use</button> <button class="ghost" onclick="dcOwnCancel(\'' + jsq(id) + '\')">Cancel</button>' +
      (dcOwnErr ? dcWarn(esc(dcOwnErr)) : '');
  } else if (ready && (models.length > 1 || own)) {
    const opt = m => '<option value="' + esc(m) + '"' + (m === p.model ? ' selected' : '') + '>' + esc((p.labels || {})[m] || m) + '</option>';
    const marks = p.marks || {}, sectioned = Object.keys(marks).length > 0;
    let list;
    if (sectioned) {          // with a plan: the models it includes under their heading, then the others with no heading, then Type your own
      const inc = models.filter(m => marks[m] === true), rest = models.filter(m => marks[m] === false).concat(models.filter(m => typeof marks[m] !== 'boolean'));          // (a typed id stays last)
      list = (inc.length ? '<optgroup label="' + DC_INCLUDED + '">' + inc.map(opt).join('') + '</optgroup>' : '') + rest.map(opt).join('');
    } else list = models.map(opt).join('');
    model = '<select id="dcSelModelOf' + esc(id) + '" onchange="dcPickDecision(\'' + jsq(id) + '\', this.value)">' + list + (own ? '<option value="__own__">Type your own…</option>' : '') + '</select>';
  } else if (ready && models.length === 1) model = '<span class="lm-muted">' + esc((p.labels || {})[models[0]] || models[0]) + '</span>';
  return { id, name, sub: '', model, dot: ready ? 'on' : 'idle', word: ready ? 'Ready' : (keyed ? 'Stopped' : 'No key') };
}
const DC_INCLUDED = 'Included in your subscription';          // (the heading of the Nano-GPT box's included models)
let dcOwn = {}, dcOwnErr = '';          // a Decisions row that is asking for a model id typed by hand
const DC_OWN_ID = /^(?=.{1,100}$)[A-Za-z0-9][A-Za-z0-9._-]*(\/[A-Za-z0-9][A-Za-z0-9._-]*)+$/;
function dcPickDecision(id, value) {
  if (value === '__own__') { dcOwn[id] = true; dcOwnErr = ''; dcLast = ''; dcRender(); return; }
  dcSetting({ decisionModel: { provider: id, model: value } });
}
function dcOwnCancel(id) { delete dcOwn[id]; dcOwnErr = ''; dcLast = ''; dcRender(); }
function dcOwnSave(id) {
  const box = document.getElementById('dcOwnBox'), v = box ? String(box.value || '').trim() : '';
  if (!DC_OWN_ID.test(v)) { dcOwnErr = 'Model format looks wrong · Type the model as `maker/model`, like `typesafe/jev-1.14`.'; dcLast = ''; dcRender(); return; }
  delete dcOwn[id]; dcOwnErr = '';
  dcSetting({ decisionModel: { provider: id, model: v } });
}
// Is this service set up? Only those are listed. The local model: installed on the device decisions run on, or that device is away (a problem is never hidden). A program on
// this PC (Ollama): it reports a decision model, or did since MultiProxy started (`seen`: it has stopped). Everything else: a saved key.
function dcIsSetUp(id, s, li) {
  if (id === 'local') return !!(li.installed || (li.installedModels || []).length || ((dcSt.location || 'this') !== 'this' && li.online === false));
  if (id === 'typesafe') return !!s.typesafeKey;
  if (id === 'nano') return !!s.nanoKey;
  const p = (s.providers || []).find(x => x.id === id);
  if (!p) return false;
  return p.local ? !!((p.models || []).length || p.seen) : p.keyOk !== false;
}
function dcShownIds(s, li) { return (s.settings.decision_order || []).filter(id => dcIsSetUp(id, s, li)); }
const DC_WHO_WORDS = { more: n => n === 1 ? '1 more service can answer decisions.' : n + ' more services can answer decisions.', none: 'Nothing is set up to answer decisions.', add: 'Add one on the Providers page' };
function dcAddLine(words) { return '<span class="lm-muted">' + esc(words) + '</span> <a class="lm-link" onclick="dcGoProviders()">' + esc(DC_WHO_WORDS.add) + '</a>'; }
// The Providers tab with every pill shown and the first Decisions row in view
function dcGoProviders() {
  if (typeof pgSet === 'function') pgSet('all');
  showMainTab('setup');
  const row = document.querySelector('#chips .pg-row[data-row="decision"]');
  if (row) row.scrollIntoView({ block: 'start' });
}
function dcOrdTable(s, li) {
  const ids = dcShownIds(s, li);
  let h = '<div class="dc-ordwrap"><table class="dc-ord dc-flat"><colgroup><col class="c-h"><col class="c-n"><col class="c-as"><col class="c-md"><col class="c-st"><col class="c-an"><col class="c-sh"><col class="c-ac"><col class="c-po"></colgroup>' +
    '<tr><th></th><th></th><th>Order</th><th>Model</th><th>Status</th>' + DC_FIG_HEADS.map(x => '<th class="dc-fig" title="' + esc(x[1]) + '">' + esc(x[0]) + '</th>').join('') + '</tr>';
  ids.forEach((id, i) => {
    const v = dcSvc(id, s, li), line = (s.answerLines || {})[id];
    h += '<tr class="dc-ord-row' + (v.dot === 'idle' ? ' dc-dim' : '') + '" draggable="true" data-i="' + i + '" ondragstart="dcOrdStart(event, ' + i + ')" ondragend="dcOrdEnd()" ondragover="dcOrdOver(event)" ondrop="dcOrdDrop(event, ' + i + ')">' +
      '<td class="dc-h"><span class="dc-grip" id="dcH-' + esc(id) + '" tabindex="0" role="button" aria-label="Move ' + esc(v.name) + ' (Up and Down arrow keys)" onkeydown="dcOrdKey(event, ' + i + ')">⋮⋮</span></td>' +
      '<td class="dc-n">' + (i + 1) + '</td><td title="' + esc(v.name + (v.sub ? ' ' + v.sub : '')) + '"><b>' + esc(v.name) + '</b>' + (v.sub ? ' <span class="lm-muted">' + esc(v.sub) + '</span>' : '') + '</td><td>' + v.model + '</td>' +
      '<td class="dc-st">' + opDot(v.dot) + esc(v.word) + '</td>' + dcFigCells(id) + '</tr>' +
      (line ? '<tr class="dc-ord-note"><td></td><td></td><td colspan="7">' + dcWarn(esc(line)) + '</td></tr>' : '');
  });
  const hidden = (s.settings.decision_order || []).length - ids.length;
  return h + '</table></div>' + (hidden ? '<div class="dc-more">' + dcAddLine(DC_WHO_WORDS.more(hidden)) + '</div>' : '');
}
// `from` and `to` count the rows SHOWN. The shown ones change places among their own slots of the saved order; the hidden ones stay where they are.
function dcOrdMove(from, to) {
  const shown = dcShownIds(dcSt, dcInfo(dcSt.location || 'this'));
  if (from === to || from < 0 || to < 0 || from >= shown.length || to >= shown.length) return;
  const moved = shown.slice();
  moved.splice(to, 0, moved.splice(from, 1)[0]);
  let n = 0;
  const l = (dcSt.settings.decision_order || []).map(id => shown.includes(id) ? moved[n++] : id);
  dcSt.settings.decision_order = l;                    // the numbers follow at once; the server keeps the order
  dcLast = ''; dcRender();
  dcSetting({ decisionOrder: l });
}
function dcOrdStart(ev, i) { dcOrdDrag = i; try { ev.dataTransfer.effectAllowed = 'move'; ev.dataTransfer.setData('text/plain', String(i)); } catch (e) {} }
function dcOrdEnd() { dcOrdDrag = null; }
function dcOrdOver(ev) { if (dcOrdDrag !== null) ev.preventDefault(); }
function dcOrdDrop(ev, i) { ev.preventDefault(); const from = dcOrdDrag; dcOrdDrag = null; if (from !== null) dcOrdMove(from, i); }
function dcOrdKey(ev, i) {
  const to = ev.key === 'ArrowUp' ? i - 1 : ev.key === 'ArrowDown' ? i + 1 : null;
  if (to === null) return;
  ev.preventDefault();
  const l = dcShownIds(dcSt, dcInfo(dcSt.location || 'this'));
  if (to < 0 || to >= l.length) return;
  dcOrdFocus = l[i];                                    // the handle keeps the keyboard focus after the list is drawn again
  dcOrdMove(i, to);
}
// The one sentence and its box: the director's own words. The two numbers are disabled while the box is unticked.
function dcHandOver(set) {
  const on = set.ask_when_unsure !== false;
  return '<label class="dc-sentence"><input type="checkbox" id="dcAskUnsure"' + (on ? ' checked' : '') + ' onchange="dcSetting({ askWhenUnsure: this.checked })"> Try the next model down if the current one takes longer than ' +
    '<input type="text" class="dc-num" id="dcPaidLimit" inputmode="decimal" value="' + esc(String(set.paid_limit_seconds || 6)) + '"' + (on ? '' : ' disabled') + ' onchange="dcSetting({ paidLimitSeconds: this.value })"> seconds or is less than ' +
    '<input type="text" class="dc-num" id="dcSurePct" inputmode="numeric" value="' + esc(String(set.sure_percent || 60)) + '"' + (on ? '' : ' disabled') + ' onchange="dcSetting({ surePercent: this.value })"> % sure.</label>';
}
// the numbered steps at the top of the card; the values SkyrimNet needs sit inside them, each with its Copy button
const DC_API_STYLE = 'System One (TypeSafe)';          // SkyrimNet's own name for the style; MultiProxy's /v1/systemone is TypeSafe's System One
const DC_CONNECT = 'How to connect SkyrimNet';
function dcConnectSteps(s) {
  return ['In SkyrimNet, open <b>AI</b> &gt; <b>Providers</b> and press <b>+ Add Custom Provider</b>.',
    'Type ' + mpPill(s.providerName) + ' into <b>Name</b> and paste the address above into <b>API Endpoint</b>.',
    'Set <b>API Style</b> to <b>' + DC_API_STYLE + '</b> and type ' + mpPill(s.apiKeyWord) + ' into <b>API Key</b>.',
    'Open <b>AI</b> &gt; <b>Models</b> &gt; <b>Decisions</b>, pick <b>' + esc(s.providerName) + '</b> and type ' + mpPill(s.localName) + ' into the model name.',
    'Press <b>Save</b>.'];
}
// Open by itself while no decision engine is ready; folded to its one line once one is, and kept folded while that engine restarts (the person's own click wins).
let dcWasReady = false;
function dcConnectFold(s, running) {
  if (running) dcWasReady = true;
  const li = dcInfo(s.location || 'this');
  const restarting = dcWasReady && !!(li.restarting || dcBusy[s.location || 'this'] === 'restart' || dcModelRestarting() || ['starting', 'getting_ready'].includes(li.state));
  return '<div class="dc-connect">' + mpCard(dcConnectSteps(s), { title: DC_CONNECT, id: 'dcConnect', fold: { key: 'decisions-connect', auto: !(running || restarting), redraw: 'dcRender()', chip: mpChip('dcAddr', s.address) } }) + '</div>';
}
function dcMenuHtml(k) {
  const q = jsq(k), frees = k === 'this' ? dcInfo(k).uninstallFreesBytes || 0 : 0;
  let h = '<div class="vc-menu" onclick="event.stopPropagation()">';
  { const on = k === 'this' ? !!dcSt.settings.autostart : !!((dcSt.pcs || []).find(x => x.id === k) || {}).autostart;
    h += '<button onclick="dcAuto(' + (on ? 'false' : 'true') + ', \'' + q + '\')">' + (on ? '✓ ' : '') + 'Start when MultiProxy starts</button>'; }
  h += '<button onclick="dcAskLimit()">Waiting limit…</button>';
  if (dcHasEngine(dcInfo(k))) h += '<button onclick="dcAskUninstall(\'' + q + '\')">' + (dcGb(frees) !== '0.0' ? 'Uninstall (frees about ' + dcGb(frees) + ' GB)' : 'Uninstall') + '</button>';
  return h + '</div>';
}
// The numbered steps shown while no device has the model yet (the Start here box can be hidden, like the others)
const DC_SETUP_STEPS = ['Press <b>Set it up</b> on the device you want in the list below.', 'Wait for the install to finish (you can keep using MultiProxy in the meantime).',
  'Follow <b>How to connect SkyrimNet</b> in <b>Where decisions run</b>.'];
function dcSetupSteps() { return mpList(DC_SETUP_STEPS); }
function dcStartHere() {
  if (dcDevices().some(d => dcHasEngine(dcInfo(d.k)))) return '';
  return '<div class="dc-bd" style="padding-bottom:0">' + mpCard(DC_SETUP_STEPS, { title: 'Start here', tag: 'h3', name: 'decisions' }) + '</div>';
}
// The "Cloud only" box (same words and behaviour as before the list existed): needs a key, says why when it cannot be ticked, and the one-time line when it switched the first choice.
function dcCloudBox(s) {
  const co = !!(s.settings || {}).cloud_only;
  return '<label class="dc-check"><input type="checkbox" id="dcCloudOnly"' + (co ? ' checked' : '') + (!co && !s.cloudKey ? ' disabled' : '') + ' onchange="dcSetting({ cloudOnly: this.checked })"> ' + esc(DC_CLOUD.box) + '</label>' +
    (!co && !s.cloudKey ? dcWarn(esc((s.cloudOnlyWords || {}).needKey || 'Key needed')) : '') +
    (dcSwitched ? '<div id="dcCloudSwitched" style="margin-top:6px">' + dcPlain(esc(dcSwitched)) + '</div>' : '');          // (Gemini: "Cloud only active" is a plain status)
}
// "Who answers decisions": the numbered list, the sentence, and what the last decision said about whoever could not answer
// SkyrimNet's Decisions is set to a different model than the one MultiProxy answers to: one amber line (the page's warning style), then the same SkyrimNet steps the device card has
// (a link to them when that card is on this page). Nothing when the names match, when decisions are not set up here, or when SkyrimNet's settings could not be read.
const DC_NAME_WORDS = { line: n => 'SkyrimNet decisions mismatch · SkyrimNet\'s Decisions is set to `' + n + '`, so MultiProxy isn\'t answering them.', show: 'Show the steps' };
// SkyrimNet's Decisions job goes to a provider of its own (read from its files, skyrimnet_voice_use.py): one grey line with a grey dot, and no amber line about the model name (it would only say the same thing as a fault).
function dcOwnLine() {
  return dcSt && dcSt.skyrimnetOwn ? '<div class="lm-muted" id="dcOwnLine" style="margin:0 0 10px">' + opDot('idle') + esc(dcSt.skyrimnetOwn) + '</div>' : '';
}
function dcNameWarn(li) {
  if (!dcSt || !dcSt.skyrimnetName || dcSt.skyrimnetOwn) return '';
  return '<div class="card" id="dcNameWarn">' + mpWarn(DC_NAME_WORDS.line(dcSt.skyrimnetName), { cls: 'lm-warn', id: 'dcNameLine' }) +
    '<p class="lm-muted" style="margin:6px 0 0"><a class="lm-link" onclick="dcShowSteps()">' + esc(DC_NAME_WORDS.show) + '</a></p></div>';
}
// "Show the steps": the How to connect SkyrimNet fold opens and comes into view.
function dcShowSteps() {
  mpFoldSet('decisions-connect', true); dcLast = ''; dcRender();
  const el = document.getElementById('dcConnect');
  if (el && el.scrollIntoView) { try { el.scrollIntoView({ behavior: 'smooth', block: 'start' }); } catch (e) {} }
}
function dcWindowSwitch() {
  return '<div class="range-picker dc-win" id="dcWindow">' + DC_WINDOWS.map(w => '<span class="range-opt' + (w[0] === dcWin ? ' active' : '') + '" onclick="dcPickWindow(\'' + w[0] + '\')">' + esc(w[1]) + '</span>').join('') + '</div>';
}
function dcWhoCard(li) {
  const set = dcSt.settings;
  const last = dcSt.lastAnswer && dcSt.lastAnswer.line ? '<div class="dc-bd" style="padding-top:10px">' + (dcSt.lastAnswer.plain ? dcPlain(esc(dcSt.lastAnswer.line)) : dcWarn(esc(dcSt.lastAnswer.line))) + '</div>' : '';
  if (!dcShownIds(dcSt, li).length) {          // nothing to order, time or count. A ticked Cloud only box stays: it keeps local models from starting, so it must be here to untick
    return '<div class="dc-ch"><div><h3 class="dc-ct">Who answers decisions</h3></div></div><div class="dc-bd dc-none">' + dcAddLine(DC_WHO_WORDS.none) + '</div>' +
      (set.cloud_only ? '<div class="dc-rules">' + dcCloudBox(dcSt) + '</div>' : '') + last;
  }
  return '<div class="dc-ch"><div><h3 class="dc-ct">Who answers decisions</h3><div class="dc-sub">Drag a row by its handle to change the order. The first one that is ready answers.</div></div>' + dcWindowSwitch() + '</div>' +
    dcOrdTable(dcSt, li) + '<div class="dc-rules"><div>' + dcHandOver(set) + '</div>' + dcCloudBox(dcSt) + '</div>' + last;
}
function dcRender() {
  const box = document.getElementById('dcBody');
  if (!box) return;
  const ae = document.activeElement;
  if (ae && ae.id && /^dcSel/.test(ae.id)) return;                    // an open drop-down would close if the tab were rebuilt under it
  if (ae && ae.closest && ae.closest('#dcBody') && ae.tagName === 'INPUT') return;
  if (dcOrdDrag !== null) return;                                      // a drag in progress would be cut off by a redraw
  if (!dcSt) { box.innerHTML = dcErr === 'LOAD' ? mpWarn("Can't reach decision status · Couldn't read the local decision model's state. Check that MultiProxy is still running.", { err: true }) : '<div class="lm-muted">Looking at your devices…</div>'; return; }
  const loc = dcSt.location || 'this', li = dcInfo(loc);
  const devs = dcDevices(), running = devs.some(d => dcInfo(d.k).state === 'ready' && !(dcSt.settings && dcSt.settings.cloud_only));
  const useK = (li.installed || (li.online !== false && ((li.installedModels || []).length || li.hasSupport !== false))) && !(dcSt.settings && dcSt.settings.cloud_only) ? loc : null;          // the device in use: its block comes first, with the Model list and Run on
  let h = '<div onclick="if (dcMenu) { dcMenu = false; dcRender(); }"><div class="card dc-c" id="dcQuick"><div class="dc-ch"><h3 class="dc-ct">Quick decisions</h3><a class="dc-ext" href="https://huggingface.co/ggml-org" target="_blank" rel="noopener" title="huggingface.co/ggml-org">ggml-org <span aria-hidden="true">\u2197</span></a></div><div class="dc-bd">' +
    '<p class="lm-hint">SkyrimNet asks dozens of tiny background questions while you play, such as "who is speaking next?". MultiProxy answers them with a small model on your own device. It never writes dialogue; it only directs the flow of the game.</p>' +
    '<p class="lm-hint">Models: Kev-4B, Laya and Lev, small decision models from ggml-org (the group behind llama.cpp).</p>' +
    '<details class="dc-fold" id="dcSetupFold"' + mpFoldAttrs('decisions-setup', !running) + '><summary>How do I set this up?</summary>' + dcSetupSteps() + '</details></div></div>' +
    (dcErr && dcErr !== 'LOAD' ? mpWarn(dcErr, { err: true, attrs: 'style="margin:0 0 10px"' }) : '') + dcOwnLine() + dcNameWarn(li) +
    '<div class="card dc-c" id="dcDevices"><div class="dc-ch"><div><h3 class="dc-ct" style="display:inline">Where decisions run</h3><span class="dc-cnt">' + devs.length + '</span></div></div>' + dcStartHere() + dcConnectFold(dcSt, running) +
    '<div class="dc-devs">' + devs.slice().sort((a, b) => (b.k === useK) - (a.k === useK)).map(d => dcRow(d, d.k === useK ? li : null, !!useK)).join('') + '</div></div>';
  h += '<div class="card dc-c" id="dcWho">' + dcWhoCard(li) + '</div></div>';
  if (h !== dcLast) { box.innerHTML = h; dcLast = h; }                 // (the same page is left alone: a focused button keeps its focus)
  if (dcOrdFocus) { const g = document.getElementById('dcH-' + dcOrdFocus); dcOrdFocus = null; if (g) try { g.focus(); } catch (e) {} }
  dcFocusRow();
}
// Every "set it up" or "move" link lands here: the Decisions tab with that device's row in view, flashed once, its button focused
function dcGoRow(k) {
  dcWantRow = k || null;
  if (k) mpFoldSet('dcdev:' + k, true);
  if (typeof showMainTab === 'function') showMainTab('decisions');
  if (dcSt) { dcLast = ''; dcRender(); }
}
function dcFocusRow() {
  if (dcWantRow === null || !dcSt) return;
  const el = document.getElementById('dcRow-' + dcSafe(dcWantRow));
  dcWantRow = null;
  if (!el) return;
  try { el.scrollIntoView({ block: 'center' }); } catch (e) {}
  dcFlash = el;
  try { el.classList.add('dc-flash'); } catch (e) {}
  setTimeout(() => { try { if (dcFlash) dcFlash.classList.remove('dc-flash'); } catch (e) {} dcFlash = null; }, 1800);
  try { const b = el.querySelector('button:not([disabled]):not(.vc-ar)'); if (b && b.focus) b.focus(); } catch (e) {}
}

// ---- actions ----
async function dcDo(fn) {
  dcErr = '';
  try { await fn(); } catch (e) { dcErr = e.message; }
  await dcLoad();
}
// One click: the install starts on that device at once and the tab stays where it is. "Set it up" gets the engine and the recommended model (the decisions move there only
// when it is ready); "Download" and "Resume" get the model picked.
async function dcInstall(k, model) {
  delete dcFail[k]; delete dcCancelled[k]; dcSamples[k] = []; dcNote = ''; dcErr = '';
  dcDlModel[k] = model;
  try { await lmPost('/config/decisions/install', { pc: k, source: dcSource, model }); } catch (e) { dcFail[k] = e.message; }
  await dcLoad();
}
function dcSetUp(k) { return dcInstall(k, dcSetupKey(dcDevices().find(d => d.k === k) || { k })); }
function dcDownload(k) { return dcInstall(k, dcSt.settings.model); }
function dcGetRunner(k) { dcNote = ''; dcDo(() => lmPost('/config/decisions/install', { pc: k, source: dcSource, runnerOnly: true })); }
function dcCancel(k) { dcCancelled[k] = true; delete dcPaused[k]; dcDo(() => lmPost('/config/decisions/cancel', { pc: k })); }
function dcPause(k) { if (k !== 'this') dcPaused[k] = true; dcDo(() => lmPost('/config/decisions/pause', { pc: k })); }
function dcResume(k) { delete dcPaused[k]; return dcInstall(k, dcDlKey(k)); }
function dcStopPause(k) { delete dcPaused[k]; dcCancelled[k] = true; dcDo(() => lmPost('/config/decisions/cancel', { pc: k })); }
function dcAct(k, what) {
  dcNote = ''; dcMenu = false; dcRestart = false; dcBusy[k] = what; dcLast = ''; dcRender();
  dcDo(async () => { try { await lmPost('/config/decisions/' + what, { pc: k }); } finally { delete dcBusy[k]; } });
}
function dcSetting(change) {
  dcMenu = false;
  if (change.model) { dcFail = {}; }          // a refused download was for the model picked before
  try { const ae = document.activeElement; if (ae && ae.id && /^dcSel/.test(ae.id) && ae.blur) ae.blur(); } catch (e) {}          // (a box left focused would stop the page being redrawn, so the new pick would show nothing)
  dcSwitched = '';
  dcDo(async () => {
    const d = await lmPost('/config/decisions/settings', change);
    if (d.cloudOnlySwitched) dcSwitched = d.cloudOnlySwitched;
    if (d.restartNeeded) dcRestart = true;
    dcFits = {};
  });
}
// "Use it": the decisions go to a device that already has the model installed
function dcUse(k) { dcMenu = false; dcDo(async () => { delete dcFail[k]; const d = await lmPost('/config/decisions/location', { pc: k }); if (d && d.moveWarning) dcFail[d.moveWarningPc] = d.moveWarning; }); }        // the copy they came from is stopped by the server; if that failed, its row says so
function dcToggleMenu(ev) { ev.stopPropagation(); dcMenu = !dcMenu; dcLast = ''; dcRender(); }
function dcAuto(on, k) { dcMenu = false; dcDo(() => lmPost('/config/decisions/settings', k && k !== 'this' ? { autostartPc: { pc: k, on } } : { autostart: on })); }

// ---- dialogs: waiting limit, uninstall, the log ----
function dcStays() { return !!(dcModal && dcModal.type === 'limit'); }          // (a typed number: only its buttons close it)
function dcCloseModal() { dcModal = null; dcModalDraw(); }
function dcAskLimit() { dcMenu = false; dcModal = { type: 'limit', error: '' }; dcModalDraw(); }
function dcAskUninstall(k) { dcMenu = false; dcModal = { type: 'uninstall', pc: k || 'this' }; dcModalDraw(); }
async function dcSaveLimit(useUsual) {
  const m = dcModal; if (!m) return;
  let v = 0;
  if (!useUsual) {
    const raw = (document.getElementById('dcLimitBox').value || '').trim();
    if (raw !== '') { v = parseFloat(raw.replace(',', '.')); if (!(v >= 0)) { m.error = 'Number needed · Enter a number of seconds.'; dcModalDraw(); return; } }
  }
  try { await lmPost('/config/decisions/settings', { limitSeconds: v }); } catch (e) { m.error = e.message; dcModalDraw(); return; }
  dcCloseModal(); await dcLoad();
}
async function dcConfirmUninstall() {
  const pc = (dcModal && dcModal.pc) || 'this';
  dcCloseModal(); dcNote = '';
  await dcDo(async () => { const d = await lmPost('/config/decisions/uninstall', { pc }); dcFits = {}; });
}
async function dcOpenLog(k) {
  dcModal = { type: 'log', text: null, error: '' }; dcModalDraw();
  try {
    const r = await fetch('/config/decisions/log' + (k && k !== 'this' ? '?pc=' + encodeURIComponent(k) : '')); const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || "Couldn't read log · MultiProxy couldn't open that log.");
    if (dcModal && dcModal.type === 'log') dcModal.text = d.log || '';
  } catch (e) { if (dcModal && dcModal.type === 'log') dcModal.error = e.message; }
  dcModalDraw();
  const pre = document.getElementById('dcLogText'); if (pre) pre.scrollTop = pre.scrollHeight;
}
function dcCopyLog(btn) {
  try { navigator.clipboard.writeText((dcModal && dcModal.text) || ''); } catch (e) {}
  const o = btn.textContent; btn.textContent = 'Copied'; setTimeout(() => { btn.textContent = o; }, 1200);
}
function dcModalDraw() {
  const box = document.getElementById('dcModalBox');
  if (!box) return;
  const m = dcModal;
  if (!m) { box.style.display = 'none'; box.innerHTML = ''; return; }
  if (box.toggleAttribute) box.toggleAttribute('data-stay', dcStays());
  const set = (dcSt && dcSt.settings) || {};
  let h;
  if (m.type === 'limit') {
    const usual = dcSt && dcSt.runOn === 'cpu' ? 6 : 0.8;
    h = '<div class="vc-dialog" role="dialog" aria-modal="true" aria-labelledby="dcLimTitle" tabindex="-1" id="dcDialog"><h3 id="dcLimTitle">Waiting limit</h3>' +
      '<p>Skip the local model if it hasn\'t answered in</p>' +
      '<div class="dc-field"><input type="text" class="dc-num" id="dcLimitBox" inputmode="decimal" value="' + (set.limit_seconds > 0 ? esc(String(set.limit_seconds)) : '') + '" placeholder="' + usual + '" onkeydown="if (event.key === \'Enter\') dcSaveLimit(false)"> <span>seconds</span></div>' +
      '<p class="lm-muted" style="margin:0">Try starting with 0.8 seconds for a graphics card, or 6 seconds if you\'re using system memory. If your PC needs a little more breathing room, you can always bump this up! If skipped, your next available provider will answer.</p>' +
      (m.error ? mpWarn(m.error, { err: true }) : '') +
      '<div class="vc-ft"><button class="ghost" onclick="dcCloseModal()">Cancel</button><button class="ghost" onclick="dcSaveLimit(true)">Use the usual</button><button class="primary" onclick="dcSaveLimit(false)">Save</button></div></div>';
  } else if (m.type === 'uninstall') {
    const kept = dcSt && dcSt.downloads ? dcSt.downloads.totalBytes : 0;
    const there = m.pc && m.pc !== 'this' ? dcShowPc(m.pc) : '';
    h = '<div class="vc-dialog" role="dialog" aria-modal="true" tabindex="-1" id="dcDialog"><h3>Uninstall decision model?</h3>' +          // (Gemini, 2026-12-04)
      (there ? '<p class="dc-plain">Removes it from ' + dcChips('`' + esc(there) + '`') + '; copied files stay there for later. Other providers aren\'t affected.</p>'
        : '<p>Removes it from this PC; downloaded files' + (kept ? ' (' + dcGb(kept) + ' GB)' : '') + ' stay for later. Other providers aren\'t affected.</p>') +
      '<div class="vc-ft"><button class="ghost" onclick="dcCloseModal()">Cancel</button><button class="primary" onclick="dcConfirmUninstall()">Uninstall</button></div></div>';
  } else {
    const body = m.error ? mpWarn(m.error, { err: true }) : m.text == null ? '<div class="lm-muted">Reading the log…</div>' :
      !m.text.trim() ? '<div class="lm-muted">Nothing in the log yet.</div>' : '<pre class="op-log" id="dcLogText">' + esc(m.text) + '</pre>';
    h = '<div class="op-modal-box" role="dialog" aria-modal="true" tabindex="-1" id="dcDialog"><h3>Local decision model log</h3>' + body +
      '<div class="vc-ft"><button onclick="dcCopyLog(this)">Copy</button><button class="primary" onclick="dcCloseModal()">Close</button></div></div>';
  }
  box.innerHTML = h;
  box.style.display = 'flex';
  const focus = document.getElementById(m.type === 'limit' ? 'dcLimitBox' : 'dcDialog');
  if (focus && focus.focus) focus.focus();
}
document.addEventListener('keydown', e => { if (e.key === 'Escape' && dcModal && !dcStays()) dcCloseModal(); });

// ---- the decision model's short line on a device's card under Other devices (other_pcs_ui.py calls this, as it does the voice row): the state and a link to the Decisions tab ----
function dcPcRow(r) {
  const rep = r.report || {}, d = rep.decisions;
  if (!d) return '';
  const id = r.id, j = d.install;
  const runs = ['ready', 'starting', 'getting_ready'].includes(d.state), extra = !!d.leftoverRunning;          // (extra: a copy still runs that this Courier doesn't hold: Shut down reaches it too)
  let dot, text, pow = '';
  if (typeof opUnBusy !== 'undefined' && opUnBusy[opUnKey(id, 'decisions')]) { dot = 'warn'; text = 'Uninstalling'; }
  else if (typeof dcSt !== 'undefined' && dcSt && dcSt.settings && dcSt.settings.cloud_only) { dot = 'idle'; text = 'not used'; if (runs || extra) pow = 'shut'; }
  else if (j && j.state === 'running') { dot = 'warn'; text = 'installing'; }
  else if (!d.installed && !['ready', 'starting', 'getting_ready'].includes(d.state)) { dot = 'none'; text = 'not installed'; }
  else if (typeof dcSt !== 'undefined' && dcSt && (dcSt.location || 'this') !== id) {
    if (runs || extra) { dot = 'warn'; text = 'still running, not in use'; pow = 'shut'; }          // (the same words and button as its row on the Decisions tab)
    else { dot = 'idle'; text = 'installed, not in use'; }
  }
  else if (d.state === 'ready') { dot = 'on'; text = 'running'; pow = 'running'; }
  else if (d.state === 'starting' || d.state === 'getting_ready') { dot = 'warn'; text = String(d.label || 'starting').toLowerCase(); }
  else if (d.runnerMissing) { dot = 'warn'; text = 'needs the engine'; pow = extra ? 'shut' : ''; }
  else { dot = d.state === 'stopped' ? 'idle' : 'off'; text = String(d.label || 'stopped').toLowerCase(); pow = 'stopped'; }
  const btns = typeof opPowerBtns === 'function' ? opPowerBtns(id, 'decisions', pow) + (pow === 'stopped' && extra && !opPowBusy[opUnKey(id, 'decisions')] ? opPowerBtns(id, 'decisions', 'shut') : '') : '';
  return '<div class="op-prog">' + opDot(dot, d.label || '') + '<b>Local decision model</b> <span class="lm-muted">' + esc(text) + '</span><span class="op-grow"></span>' + btns +
    '<button class="ghost" onclick="dcGoRow(\'' + jsq(id) + '\')">Open Decisions</button>' +
    (d.installed && text !== 'Uninstalling' && !(j && j.state === 'running') ? '<button class="ghost lc-del" onclick="opAskUninstall(\'' + jsq(id) + '\', \'decisions\')">Uninstall</button>' : '') + '</div>';
}
"""
