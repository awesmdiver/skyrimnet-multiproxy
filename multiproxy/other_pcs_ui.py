"""The dashboard's "Other devices" tab (2026-09-30; every device run through its Courier 2026-10-01), built to
design/dashboard-multi-pc-control-mockup.html (Revision 2) and design/multiproxy-courier-mockup.html ("On your gaming
desktop"). Plain strings in their own file, spliced into multiproxy.py's page, so none of the CSS/JS needs doubled braces.
Everything that came from the server or another device goes through esc() (defined by the Local models card's script, which
is on the same page) before it reaches HTML.
"""
import jump_ui
import tab_desc_ui

OTHER_PCS_CSS = r"""
  /* Other devices tab -- op-* classes; the lm-* ones from the Local models card are reused */
  .op-sw { width:38px; height:20px; border-radius:10px; background:var(--line2); position:relative; flex-shrink:0; margin-top:2px; cursor:pointer; border:none; padding:0 }
  .op-sw::after { content:""; position:absolute; top:3px; left:3px; width:14px; height:14px; border-radius:50%; background:var(--bg) }
  .op-sw.on { background:var(--accent) } .op-sw.on::after { left:21px }
  .op-toggle { display:flex; gap:12px; align-items:flex-start; margin:6px 0 12px }
  .op-boxes { display:flex; gap:16px; flex-wrap:wrap; margin:10px 0 }
  .op-box { background:var(--panel); border:1px solid var(--line); border-radius:8px; padding:12px 16px }
  .op-code { font-family:ui-monospace,Consolas,monospace; font-size:1.5rem; letter-spacing:0.15em; color:var(--accent-text) }
  .op-addr { font-family:ui-monospace,Consolas,monospace; font-size:0.95rem; color:var(--accent-text) }
  .op-cmd { background:var(--bg); border:1px solid var(--line); border-radius:8px; padding:10px 14px; display:flex; justify-content:space-between; gap:10px; align-items:center; margin:6px 0 }
  .op-cmd code { font-size:0.78rem; overflow-wrap:anywhere }
  .op-found { display:grid; grid-template-columns:1fr 110px auto; gap:12px; align-items:center; border:1px solid var(--line); border-radius:8px; padding:12px 14px; margin:9px 0; background:var(--panel) }
  .op-banner { border:1px solid color-mix(in srgb, var(--accent) 45%, transparent); background:color-mix(in srgb, var(--accent) 7%, transparent); border-radius:10px; padding:16px 18px; margin:16px 0 }
  .op-banner h2 { margin:0 0 4px; font-size:1.15rem }
  /* One device: a collapsible row. The dots carry the only color; icons are grey. */
  .op-server { border:1px solid var(--line); border-radius:8px; margin:9px 0; background:var(--panel) }
  .op-head { display:flex; align-items:center; gap:10px; padding:12px 14px; cursor:pointer; flex-wrap:wrap }
  .op-upd { cursor:pointer; font-size:0.8rem }          /* the amber line in a device's header; clicking it opens the card */
  .op-head.op-off { opacity:0.8 }          /* (not .off: the page's own .off fills a box with grey) */
  .op-arrow { color:var(--muted); width:12px; font-size:0.75rem }
  .op-grow { flex:1 }
  .op-dot { display:inline-block; width:9px; height:9px; border-radius:50%; margin-right:8px; vertical-align:1px; flex-shrink:0 }
  .op-dot.on { background:var(--ok) } .op-dot.off { background:var(--err) } .op-dot.warn { background:var(--warn) } .op-dot.idle { background:var(--muted) }        /* idle = off or not loaded on purpose (grey); off = a real fault or an offline device (red) */
  .op-dot.none { background:transparent; border:1px solid var(--line) }
  .op-app { font-size:0.75rem; color:var(--muted); border:1px solid var(--line); border-radius:6px; padding:0 7px; cursor:help }
  .op-pw { font-size:0.95rem; cursor:help; filter:grayscale(1) brightness(1.4); opacity:0.75 }
  .op-body { padding:0 14px 14px 34px }
  .op-stats { display:flex; gap:6px 18px; flex-wrap:wrap; font-size:0.78rem; color:var(--muted); margin:2px 0 12px }
  .op-stats b { color:var(--text); font-weight:600 }
  .op-mem { margin:0 0 14px }          /* the Local device bar (mem-*), under the pills */
  .op-mem-lab { font-size:0.78rem; color:var(--muted) }
  .op-prog { display:flex; align-items:center; gap:6px; flex-wrap:wrap; padding:8px 0 4px; border-top:1px solid var(--line); margin-top:8px }
  .op-prog .op-note { flex-basis:100%; margin-left:17px }
  .op-prog .op-sum { flex:1 1 0; min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap }   /* the engine's summary gives way to its buttons: one line, the whole text on hover */
  .op-prog .lm-link { font-size:0.85rem }
  .op-m { display:grid; grid-template-columns:minmax(0,1fr) auto; gap:14px; align-items:center; padding:7px 0 7px 17px }
  .op-m code { font-size:0.74rem; color:var(--accent-text) }
  .op-m .lm-meta { white-space:normal }
  .op-btns { display:flex; gap:6px; align-items:center }
  .uc-head { display:flex; align-items:center; justify-content:space-between; gap:12px; flex-wrap:wrap; padding-right:14px }          /* Update all ends where the Remove buttons below it end */
  .uc-head h3 { margin:0 }
  .uc-line { display:flex; align-items:center; gap:8px 14px; flex-wrap:wrap; padding:0 14px 10px 34px }          /* text on the left, the action at the right edge (the same edge as Remove) */
  .uc-line > button { margin-left:auto; flex:none }
  .uc-line > .uc-r, .uc-line > .uc-fail.uc-r { margin-left:auto }          /* the words sit right beside their button, at the right edge */
  .uc-line > .uc-r ~ button { margin-left:0 }
  .uc-line > .uc-r ~ .uc-fail, .uc-line > .uc-fail.uc-r { flex:none }
  .uc-line .uc-note { color:var(--muted); font-size:0.82rem }
  .uc-line .lm-bar { margin:0; flex:1 1 160px; min-width:120px }
  .uc-line .uc-fail { margin:0; flex:1 1 auto }
  .uc-btn { display:inline-grid }          /* both words share one cell: the button is as wide as the longer one, so "Updating..." never changes its size */
  .uc-btn > span, .uc-btn::after { grid-area:1 / 1 }
  .uc-btn::after { content:attr(data-alt); visibility:hidden }          /* (the other word, unseen: it only holds the width) */
  .uc-fail span:last-child { color:var(--warn) }
  .uc-indet i { width:35%; animation:ucSlide 1.4s ease-in-out infinite }
  @keyframes ucSlide { 0% { margin-left:0 } 50% { margin-left:65% } 100% { margin-left:0 } }
  .op-dl { display:flex; gap:8px; margin-top:12px; align-items:center; flex-wrap:wrap }
  .op-dl input { flex:1; min-width:220px; font-family:system-ui,sans-serif }
  .op-set { display:flex; gap:16px; flex-wrap:wrap; align-items:center; margin-top:14px; padding-top:10px; border-top:1px solid var(--line); font-size:0.78rem; color:var(--muted) }
  .op-set label { display:flex; gap:6px; align-items:center; cursor:pointer }
  .op-set input { margin:0 }
  .op-set .op-models { margin-right:auto }
  .op-ro { padding:4px 0 4px 17px }
  /* The page as separate cards (2026-11-24, design/mockup-other-devices-page.html): the Speeds, Local device and Benchmarks styles (sk-*, lc-*, bm-svc-*) are reused */
  #paneOther .sk-card .lc-body { padding-top:6px }
  .op-head .bm-svc { position:relative; right:auto; bottom:auto }
  .op-stats span { display:inline-flex; gap:5px; padding:2px 9px; border-radius:99px; border:1px solid var(--line); background:var(--panel2, var(--bg)); font-variant-numeric:tabular-nums }
  .op-prog:has(.op-dot.idle, .op-dot.none) { opacity:0.7; transition:opacity .15s }
  .op-prog:has(.op-dot.idle, .op-dot.none):hover, .op-prog:has(.op-dot.idle, .op-dot.none):focus-within { opacity:1 }
  .op-set { flex-direction:column; align-items:stretch; gap:10px }
  .op-set .op-line { display:flex; gap:8px 16px; flex-wrap:wrap; align-items:center }
  .op-set .op-models code { font-size:0.74rem; padding:1px 7px; border-radius:6px; border:1px solid var(--line); background:var(--bg); color:var(--accent-text) }
  .op-card-sw { display:inline-flex; align-items:center; gap:10px; font-size:0.85rem }
  .op-card-sw .op-sw { margin-top:0 }
  .op-dim { opacity:0.5; transition:opacity .15s }
  .op-adds { display:flex; gap:8px; flex-wrap:wrap; align-items:center; margin-top:10px }
  .op-modal { position:fixed; inset:0; background:rgba(0,0,0,0.6); z-index:50; display:flex; align-items:center; justify-content:center; padding:20px }
  .op-modal-box { background:var(--panel); border:1px solid var(--line); border-radius:12px; padding:18px 20px; width:min(860px, 100%); max-height:85vh; display:flex; flex-direction:column; gap:10px }
  .op-modal-box h3 { margin:0 }
  .op-log { background:var(--bg); border:1px solid var(--line); border-radius:8px; padding:10px 12px; margin:0; overflow:auto; flex:1; min-height:200px; font-family:ui-monospace,Consolas,monospace; font-size:0.75rem; line-height:1.5; white-space:pre-wrap; overflow-wrap:anywhere }
  .op-problem { font-size:0.78rem !important; padding:0 14px 10px 34px; margin-top:-6px }
  .op-covered { padding:0 14px 10px 34px; margin-top:-6px }
  .op-confirm { color:var(--text); font-size:0.85rem; line-height:1.4 }
  .op-confirm.op-lines { height:min(14em, 60vh); overflow-y:auto; overflow-wrap:anywhere }
  .op-pick { border:1px solid var(--line); border-radius:8px; background:var(--bg); padding:12px 14px; margin:10px 0 6px 17px }
  .op-lm { margin:6px 0 10px 17px }           /* the Local device tab's screens, inside a PC's card */
  .op-pick h4 { margin:0 0 2px; font-size:0.9rem }
  .op-fm { display:grid; grid-template-columns:auto minmax(0,1fr) auto; gap:10px; align-items:center; padding:7px 0; border-bottom:1px solid color-mix(in srgb, var(--line) 60%, transparent); font-size:0.83rem }
  .op-fm:last-of-type { border-bottom:0 }
  .op-fm .lm-meta { white-space:normal; overflow-wrap:anywhere }
  .op-drive { display:grid; grid-template-columns:auto 1fr auto; gap:10px; align-items:center; padding:7px 10px; border:1px solid var(--line); border-radius:6px; margin:6px 0; font-size:0.83rem; cursor:pointer }
  .op-drive.sel { border-color:var(--accent); background:color-mix(in srgb, var(--accent) 8%, var(--panel)) }
  .op-row { display:flex; gap:8px; flex-wrap:wrap; align-items:center; margin-top:10px }
  .op-row input[type=text] { flex:1; min-width:240px }
  @media (max-width:700px) { .op-found { grid-template-columns:1fr } .op-body { padding-left:14px } }
"""

OTHER_PCS_TAB_HTML = """<div class="tab" id="tabOther" onclick="showMainTab('other')">Other devices</div>"""

OTHER_PCS_PANE_HTML = """
  <div id="paneOther" style="display:none">
""" + tab_desc_ui.html("other") + """    """ + jump_ui.row("opJump") + """
    <div id="opLogModal" class="op-modal" style="display:none" onclick="if (event.target === this) opCloseLog()"></div>
    <div id="opFolderModal" class="op-modal" data-stay style="display:none"></div>
    <div id="opUnModal" class="op-modal" style="display:none" onclick="if (event.target === this) opUnClose()"></div>
    <div id="opBody"><div class="lm-muted">Looking at your network…</div></div>
  </div>
"""

OTHER_PCS_JS = r"""// ---------------- Other devices tab ----------------
if (typeof jumpRegister === 'function') jumpRegister('opJump', 'paneOther', () => jumpIds(['opDevicesCard', 'opBackupCard', 'opAddCard']), {});
// Built to design/dashboard-multi-pc-control-mockup.html (Revision 2) and design/multiproxy-courier-mockup.html. Re-fetches after
// every action, and every few seconds while the tab is open (fast while something is loading or downloading), so what you see is
// what the proxy really has: each Courier device pushes its report over a live connection and this page just reads the latest one.
let opState = null;
let opFound = null;           // null = not scanned yet; [] = scanned, nothing found
let opScanning = false;
let opTimer = null;
let opOpen = { address: false, own: false, code: false };
// Every word of the Add a PC block, in one place.
const OP_ADD_TEXT = {
  hint: 'Use another PC at home to run models, voice or Claude.',
  button: 'Add a PC',
  steps: ['On the other PC, open this address in a web browser:', 'Press Download and run the file.', 'It will appear here by itself.'],
  copy: 'Copy',
  waiting: 'Waiting for the other PC',
  seen: ' is paired',
  works: 'This address works for 15 minutes.',
  fresh: 'New address',
  done: 'Done',
  onList: 'It is now on your Other devices list.',
  notSeen: 'Waiting for other PC · Not seen yet—make sure the other PC is on the same home network as this one.',
  other: 'Use a different address',
  otherWrong: 'Use a different address',
  expired: 'Address expired · This address has expired. Make a new one.',
  joins: ' wants to join',
  allow: 'Add',
  deny: 'No',
  codeLink: 'Have a code instead?',
  codeBack: 'Hide code option'
};

const opForm = { address: '', code: '', nick: '', ownAddress: '', ownNick: '', ownKey: '' };
const opCodes = {};           // pairing code typed for each found device
const opPcOpen = {};          // which devices are opened (the person's own choice is remembered, steps_ui.py)
const opDlText = {};          // what was typed in each Ollama "get a model" box
const opDlOpen = {};          // devices whose Ollama "Add a model" box is shown (it stays away until the player asks)
let opDelAsk = null;          // { id, program, model, name }: the delete being confirmed
let opNote = '';              // a short confirmation shown at the top (a new pairing code was made...)
let opCodeAsk = null;         // the device whose "make a new pairing code?" question is open
const opFind = {};            // per device: the "Find models on <PC>" panel (null/absent = closed)
let opFolder = null;          // the "Where should models be saved?" chooser: {id, pending, drives, text, error, loading, saving}
let opBackupOptions = null;   // [{id, label}] every ready model on this device and in the cloud (fetched when the tab opens)

async function opGet(url) { return await (await fetch(url)).json(); }

async function opRefresh(force) {
  try { opState = await opGet('/config/other-pcs' + (force ? '?refresh=true' : '')); } catch (e) { if (mpIsGone(e && e.message)) mpGoneSeen(); return; }
  if (opTopMsg === MP_GONE) opClearError();              // MultiProxy answers again: the "isn't running" line goes away by itself
  ucAdopt(opState);
  opRender();
}
// The red line at the top after a failed action stays until the player's next press (a refresh never wipes it: the reason has to be readable).
let opErrAuto = false;
let opTopMsg = '';            // the words on the red line at the top (kept so a redraw shows them again)
function opClearError() {
  opErrAuto = false; opTopMsg = '';
  const box = document.getElementById('opTopError');
  if (box) box.innerHTML = '';                        // (its space stays: lm-top keeps the line's height, so nothing moves)
}
// Programs the player hid on a device (kept in this browser), and programs that turned out not to be installed when Start failed.
const opNotInst = {};          // device|program -> true: Start failed, so the program is not there
let opShowHidden = {};         // device -> true: hidden programs are shown again for now
function opHiddenGet() { try { return JSON.parse(localStorage.getItem('opHiddenPrograms') || '{}') || {}; } catch (e) { return {}; } }
function opHiddenSet(h) { try { localStorage.setItem('opHiddenPrograms', JSON.stringify(h)); } catch (e) {} }
function opHideProgram(id, program) { const h = opHiddenGet(); h[id + '|' + program] = true; opHiddenSet(h); opRender(); }
function opShowHiddenToggle(id) { opShowHidden[id] = !opShowHidden[id]; opRender(); }
function opHiddenCount(r) {
  const h = opHiddenGet();
  return ((r.report && r.report.programs) || []).filter(p => p.id !== 'llamacpp' && h[r.id + '|' + p.id] && opIsNotInstalled(r.id, p)).length;
}
function opIsNotInstalled(id, p) { return p.id !== 'llamacpp' && !p.running && (p.installed === false || !!opNotInst[id + '|' + p.id]); }
function opBusyNow() {
  if (!opState) return false;
  if (opState.addAPc && opState.addAPc.active) return true;                 // an address is waiting for the other PC: look more often
  if (ucActive()) return true;                 // an update is on its way: look more often, so its bar moves
  return opState.servers.some(r => r.kind === 'courier' && opPcOpen[r.id] && r.report && r.report.programs.some(p =>
    p.state === 'loading' || p.state === 'busy' || (p.downloads || []).some(d => d.state === 'running')));
}
function opSchedule() {
  clearTimeout(opTimer);
  if (document.getElementById('paneOther').style.display === 'none') return;
  opTimer = setTimeout(async () => { if (!document.hidden) await opRefresh(false); opSchedule(); }, opBusyNow() ? 1500 : 5000);
}
async function opLoadBackupOptions() {
  try { opBackupOptions = (await opGet('/config/other-pcs/backup-options')).options; } catch (e) { opBackupOptions = opBackupOptions || []; }
  opRender();
}
function opSetBackup(enabled, model) {
  opAct(async () => { await lmPost('/config/other-pcs/backup', { enabled, model }); await opLoadBackupOptions(); });
}
function opToggleBackup() {
  const b = (opState && opState.backup) || { enabled: false, model: '' };
  const model = b.model || (opBackupOptions && opBackupOptions[0] ? opBackupOptions[0].id : '');
  opSetBackup(!b.enabled, model);
}
function opPickBackup(model) { const b = (opState && opState.backup) || { enabled: false }; opSetBackup(!!b.enabled, model); }
async function opOpened() {
  opLoadBackupOptions();
  await opRefresh(true);
  opSchedule();
  if (opFound === null) opScan();
}
async function opScan() {
  opScanning = true; opRender();
  try { opFound = (await lmPost('/config/other-pcs/scan')).found; } catch (e) { opFound = []; }
  opScanning = false; opRender();
}
// An action on a model row puts its error on THAT row (rowKey = device|program|model), not at the top of the tab, far from the button.
// Tab-wide things (pairing, adding a device, a program's Start / Stop, settings) still use the box at the top.
const opRowErr = {};
const opRowAct = {};          // the action each row error came from (only a failed Load gets "Try loading it again.")
function opRowKey(id, program, model) { return id + '|' + program + '|' + model; }
async function opAct(fn, rowKey) {
  let err = null;
  opClearError();
  try { await fn(); } catch (e) { err = e.message; }
  await opRefresh(false);
  if (err) { if (rowKey) { opRowErr[rowKey] = err; opRender(); } else opShowError(err); }
  opPillRefresh();
}
// Words from the server that already lead with their own short heading ("Lead · details") keep it; any other words get the general one.
function opLead(lead, msg) { const m = String(msg == null ? '' : msg).trim(); return m.indexOf(' · ') > 0 ? m : (m ? lead + ' · ' + m : lead); }
// The same, with a few words before the details ("Couldn't finish `model`: "): a message with its own heading keeps it, its details follow those words.
function opFrame(lead, before, msg) {
  const m = String(msg == null ? '' : msg).trim(), at = m.indexOf(' · ');
  return at > 0 ? m.slice(0, at) + ' · ' + before + m.slice(at + 3) : lead + ' · ' + before + m;
}
// One red warning line for the Other devices tab (steps_ui.mpWarn); `cls` adds the row's own class.
function opErrLine(text, cls, opts) { return mpWarn(text, Object.assign({ err: true, cls: 'lm-err' + (cls ? ' ' + cls : '') }, opts || {})); }
function opShowError(msg, plain) {
  const box = document.getElementById('opTopError');
  if (!box) return;
  if (mpIsGone(msg) || msg === MP_GONE) { mpGoneSeen(); return; }          // a request that never reached MultiProxy: the one box over the page says so (steps_ui mpGoneShow)
  opTopMsg = plain ? String(msg || '') : opLead('Action failed', msg);
  if (!opTopMsg.trim()) { opClearError(); return; }
  box.innerHTML = mpWarn(opTopMsg, { err: true }); opErrAuto = !plain;
}
// "Start here": a short numbered list, shown where it is seen first
function opSteps(steps) {
  return mpCard(steps.map(esc), { title: 'Start here', name: 'other-pcs' });
}
// a sentence from the device + what to try, without doubling the full stop (plain words: drawn by mpWarn, which makes them safe)
function opThen(msg, next) { return String(msg || '').replace(/[.\s]+$/, '') + '. ' + next; }
async function opPillRefresh() {
  try {
    providerEntryUpdate('remote', await opGet('/config/other-pcs/provider'));   // (chips and Quick Test's lists follow)
  } catch (e) {}
}

function opPair(address, instance) {
  const code = (opCodes[instance || address] || '').trim();
  opAct(async () => { await lmPost('/config/other-pcs/servers/add-multiproxy', { address, code, nickname: '' }); delete opCodes[instance || address]; await opScan(); });
}
function opAddByAddress() {
  opForm.address = document.getElementById('opAddr').value; opForm.code = document.getElementById('opCode').value; opForm.nick = document.getElementById('opNick').value;
  opAct(async () => {
    await lmPost('/config/other-pcs/servers/add-multiproxy', { address: opForm.address, code: opForm.code, nickname: opForm.nick });
    opOpen.address = false; opForm.address = opForm.code = opForm.nick = '';
  });
}
function opAddOwn() {
  opForm.ownAddress = document.getElementById('opOwnAddr').value; opForm.ownNick = document.getElementById('opOwnNick').value; opForm.ownKey = document.getElementById('opOwnKey').value;
  opAct(async () => {
    await lmPost('/config/other-pcs/servers/add-own', { address: opForm.ownAddress, nickname: opForm.ownNick, key: opForm.ownKey });
    opOpen.own = false; opForm.ownAddress = opForm.ownNick = opForm.ownKey = '';
  });
}
// a device's name as the player typed it or the device calls itself (MSI); its id (msi) is only the key for lookups
function opName(r) { return (r && r.name) || (r && r.id) || ''; }
function opNameOf(id) { return opName(((opState && opState.servers) || []).find(x => x.id === id) || { id }); }
function opRemove(id, name) {
  ownAsk('Remove ' + name + '? Its models stop showing up here.', 'Remove').then(ok => {
    if (!ok) return;
    let note = '';
    opAct(async () => { const res = await lmPost('/config/other-pcs/servers/remove', { id }); note = (res && res.note) || ''; })
      .then(() => { if (note) opShowError(note, true); });
  });
}
function opToggleForm(which) { opOpen[which] = !opOpen[which]; opRender(); }
// ---- Add a PC: an address to open on the other PC (add_a_pc.py) ----
let opAddErr = '';
let opAddPick = false;        // the list of this PC's other addresses is open
let opAddPaired = '';         // the PC that paired while this card was open (kept until Done)
function opAddPc(a) {
  const T = OP_ADD_TEXT;
  if (a && a.pairedName) opAddPaired = a.pairedName;
  if (opAddPaired) {
    return '<div>' + opDot('on') + '<b>' + esc(opAddPaired) + '</b>' + esc(T.seen) + '</div><div class="op-row" style="justify-content:space-between"><span class="lm-muted">' + esc(T.onList) + '</span>' +
      '<button class="primary" onclick="opAddDone()">' + esc(T.done) + '</button></div>';
  }
  if (!a || !a.active) {
    return '<p class="lm-hint" style="margin:0 0 10px">' + esc(T.hint) + '</p>' + (a && a.expired ? mpWarn(T.expired, { cls: 'vc-warn' }) : '') +
      (opAddErr ? mpWarn(opLead("Couldn't start pairing", opAddErr), { cls: 'vc-warn' }) : '') +
      '<div class="op-row"><button class="primary" onclick="opAddNew()">' + esc(T.button) + '</button></div>';
  }
  const ask = a.joinName ? '<div>' + opDot('none') + '<b>' + esc(a.joinName) + '</b>' + esc(T.joins) + '</div><div class="op-row"><button class="primary" onclick="opAddAnswer(true)">' + esc(T.allow) +
    '</button><button class="ghost" onclick="opAddAnswer(false)">' + esc(T.deny) + '</button></div>' : '';
  return ask + mpSteps([esc(T.steps[0]) + '<br><b style="word-break:break-all">' + esc(a.url) + '</b> &nbsp; <button class="ghost" onclick="opCopy(this, \'' + jsq(a.url) + '\')">' + esc(T.copy) + '</button>',
    esc(T.steps[1]), esc(T.steps[2])]) +
    '<div>' + opDot('none') + '<span class="lm-muted">' + esc(T.waiting) + '</span></div>' +
    (a.warnNetwork ? mpWarn(T.notSeen, { cls: 'vc-warn' }) : '') +
    opAddOther(a) +
    '<div class="op-row" style="justify-content:space-between"><span class="lm-muted">' + esc(T.works) + '</span><button class="ghost" onclick="opAddNew()">' + esc(T.fresh) + '</button></div>';
}
function opAddOther(a) {
  const T = OP_ADD_TEXT, list = (a && a.others) || [];
  if (!list.length) return '';
  const link = '<a href="#" onclick="opAddTogglePick();return false">' + esc(a.wrongNetwork ? T.otherWrong : T.other) + '</a>';
  if (!opAddPick) return '<div class="op-row">' + link + '</div>';
  return '<div class="op-row">' + link + '</div><div class="op-row">' + list.map(c => '<button class="ghost" onclick="opAddNew(\'' + jsq(c.ip) + '\')">' + esc(c.label) + '</button>').join('') + '</div>';
}
function opAddTogglePick() { opAddPick = !opAddPick; opRender(); }
async function opAddNew(ip) {
  opAddErr = ''; opAddPaired = ''; opAddPick = false;
  try { await lmPost('/config/other-pcs/add-a-pc/new', ip ? { ip: ip } : {}); } catch (e) { opAddErr = e.message; }
  await opRefresh(false);
}
async function opAddAnswer(allow) {
  try { await lmPost('/config/other-pcs/add-a-pc/answer', { allow: allow }); } catch (e) {}
  await opRefresh(false);
}
async function opAddDone() {
  opAddPaired = '';
  try { await lmPost('/config/other-pcs/add-a-pc/done', {}); } catch (e) {}
  await opRefresh(false);
}
function opCopy(btn, text) { copyModel(btn, text); }
function opCodeInput(key, v) { opCodes[key] = v; }
function opTogglePc(id) { opTouched = true; opPcOpen[id] = !opPcOpen[id]; mpFoldSet('op-pc:' + id, opPcOpen[id]); opDelAsk = null; opRender(); opSchedule(); }
function opNick(r) { const n = opName(r); return n.length > 18 ? n.slice(0, 17) + '…' : n; }          // a long nickname is cut with an ellipsis; the full text is in the hover
function opDlToggle(id) { if (opDlOpen[id]) opDlForget(id); opDlOpen[id] = !opDlOpen[id]; opRender(); }
function opGoAdd() { const el = document.getElementById('opAddCard'); if (el) el.scrollIntoView({ behavior: 'smooth', block: 'start' }); }

// ---- a Courier device's actions ----
function opCAct(id, program, action, model) {
  opNote = '';
  if (program === 'llamacpp' && action === 'load') {                         // the first Load on a device with no engine fetches it: ask where first
    const r = (opState && opState.servers || []).find(x => x.id === id);
    const lp = r && r.report && (r.report.programs || []).find(x => x.id === 'llamacpp');
    const st = (r && r.report && r.report.settings) || {};
    if (lp && !lp.installed && !st.models_folder_chosen) { opFolderOpen(id, model, 'load'); return; }
  }
  if (program === 'llamacpp' && action === 'download') {                       // the first download to a device asks where the models should go
    const r = (opState && opState.servers || []).find(x => x.id === id);
    const st = (r && r.report && r.report.settings) || {};
    if (r && r.report && !st.models_folder_chosen) { opFolderOpen(id, model); return; }
  }
  const rowKey = model && ['load', 'unload', 'delete', 'download', 'cancel'].includes(action) ? opRowKey(id, program, model) : null;
  if (rowKey) { delete opRowErr[rowKey]; opRowAct[rowKey] = action; }
  if (action === 'start' && (program === 'ollama' || program === 'lmstudio')) {          // a Start that fails means the program is not on that device: say so on its row, no red line
    opAct(async () => {
      try { await lmPost('/config/other-pcs/courier/action', { id, program, action, model: '' }); delete opNotInst[id + '|' + program]; }
      catch (e) { opNotInst[id + '|' + program] = true; }
    });
    return;
  }
  opAct(() => lmPost('/config/other-pcs/courier/action', { id, program, action, model: model || '' }), rowKey);
}
// Stop never asks (2026-10-23): Start is right there once it has stopped.
function opStop(id, program) { opCAct(id, program, 'stop'); }
// ---- Restart / Shut down / Start on every service row under a device (director 2026-12-03): running -> Restart and Shut down, stopped -> Start. Neither asks (Start is right there).
// While the call runs, its button says so and is off (and so is its partner): the same words as the Decisions tab's own row (decision_ui.py dcPower).
const opPowBusy = {};          // "<device id>:<service>" -> 'start' | 'restart' | 'stop' while that call runs
const opPowLast = {};          // device id -> the models Shut down unloaded from its model engine, so Start loads them again
function opPowerBtns(id, svc, st) {          // st: 'running' (Restart + Shut down), 'stopped' (Start), 'shut' (only Shut down: a copy runs that isn't the one in use), '' (none)
  const b = opPowBusy[opUnKey(id, svc)], call = (what, text, cls) => '<button class="' + cls + '" onclick="opSvcPower(\'' + jsq(id) + '\', \'' + jsq(svc) + '\', \'' + what + '\')">' + text + '</button>';
  const off = text => '<button class="ghost" disabled>' + text + '</button>';
  if (b === 'start') return '<button class="primary" disabled>Starting...</button>';
  if (b === 'restart') return off('Restarting...') + off('Shut down');
  if (b === 'stop') return st === 'shut' ? off('Shutting down...') : off('Restart') + off('Shutting down...');
  if (st === 'running') return call('restart', 'Restart', 'ghost') + call('stop', 'Shut down', 'ghost');
  if (st === 'shut') return call('stop', 'Shut down', 'ghost');
  if (st === 'stopped') return call('start', 'Start', 'primary');
  return '';
}
// The model engine has no switch of its own: its "service" is the models it runs. Shut down unloads every one, Restart unloads and loads the same ones again,
// and Start loads again what Shut down unloaded (each model is one copy the Courier started and recorded: nothing is stopped by name).
async function opEnginePower(id, what) {
  const r = (opState && opState.servers || []).find(x => x.id === id);
  const p = r && r.report && (r.report.programs || []).find(x => x.id === 'llamacpp');
  const running = ((p && p.models) || []).filter(m => m.loaded || m.state === 'loading').map(m => m.id);
  const act = (action, model) => lmPost('/config/other-pcs/courier/action', { id, program: 'llamacpp', action, model });
  if (what === 'start') { for (const m of (opPowLast[id] || [])) await act('load', m); delete opPowLast[id]; return; }
  for (const m of running) await act('unload', m);
  if (what === 'stop') { opPowLast[id] = running; return; }
  for (const m of running) await act('load', m);
}
function opPowerCall(id, svc, what) {
  if (svc === 'decisions') return lmPost('/config/decisions/' + what, { pc: id });
  if (svc === 'voice') return lmPost('/config/voice/pc/' + what, { id });
  if (svc === 'llamacpp') return opEnginePower(id, what);
  return lmPost('/config/other-pcs/courier/action', { id, program: svc, action: what, model: '' });
}
async function opSvcPower(id, svc, what) {
  const k = opUnKey(id, svc);
  if (opPowBusy[k]) return;
  opNote = ''; opPowBusy[k] = what; opRender();
  await opAct(async () => { try { await opPowerCall(id, svc, what); } finally { delete opPowBusy[k]; } });
}
// ---- "Download once": copy a model from this device instead of downloading it again on the other device ----
function opSend(id, model) {
  opNote = '';
  const r = (opState && opState.servers || []).find(x => x.id === id);
  const st = (r && r.report && r.report.settings) || {};
  if (r && r.report && !st.models_folder_chosen) { opFolderOpen(id, model, 'send'); return; }     // like a download: the first model asks where models should go
  opAct(() => lmPost('/config/other-pcs/courier/send', { id, model }));
}
function opSendCancel(id, model) { opAct(() => lmPost('/config/other-pcs/courier/send/cancel', { id, model })); }
function opGamingHas(modelId) { return ((opState && opState.gamingModels) || []).find(g => g.id === modelId) || null; }
function opSendJob(r, modelId) { return ((r && r.sends) || []).find(j => j.model === modelId && (j.state === 'sending' || j.state === 'paused')) || null; }
function opAskDelete(id, program, model, name, custom) { opDelAsk = { id, program, model, name, custom: !!custom }; opRender(); }
function opCancelDelete() { opDelAsk = null; opRender(); }
function opDoDelete() { const d = opDelAsk; opDelAsk = null; if (d) opCAct(d.id, d.program, 'delete', d.model); }
// ---- the Ollama box: suggestions from what that device has, and plain answers when a name is wrong ----
const opDlHide = {};          // "<device id>|<model>" -> true once the person typed again or pressed Close: that old failed-download line stays away
// MultiProxy's own "ollama/" routing prefix (and a pasted "ollama run ") is not part of an Ollama model name
function opOllamaClean(v) { return String(v || '').trim().replace(/^ollama\s+(run|pull)\s+/i, '').replace(/^ollama\//i, '').trim(); }
function opOllamaProg(id) {
  const r = (opState && opState.servers || []).find(x => x.id === id);
  return { r, p: r && r.report && (r.report.programs || []).find(x => x.id === 'ollama') };
}
function opOllamaHas(p, name) {
  const n = String(name || '').toLowerCase(); if (!n) return false;
  return ((p && p.models) || []).some(m => { const k = String(m.id || m.name || '').toLowerCase(); return k === n || k === n + ':latest'; });
}
function opOllamaList(id) {                     // <option>s: what is installed first, then the catalog's names that are not
  const p = opOllamaProg(id).p;
  const have = ((p && p.models) || []).map(m => m.id || m.name).filter(Boolean);
  let h = have.map(n => '<option value="' + esc(n) + '" label="installed"></option>').join('');
  ((opState && opState.ollamaCatalog) || []).filter(n => !opOllamaHas(p, n)).forEach(n => { h += '<option value="' + esc(n) + '" label="easy to get"></option>'; });
  return h;
}
function opDlSync(id) {                         // the Download button and the quiet "Using ..." line follow what is typed
  const { p } = opOllamaProg(id);
  const raw = (opDlText[id] || '').trim(), v = opOllamaClean(raw);
  const btn = document.getElementById('opDlGo_' + id), note = document.getElementById('opDlNote_' + id);
  if (btn) btn.textContent = opOllamaHas(p, v) ? 'Already installed' : 'Download';
  if (note) note.textContent = v && v !== raw ? 'Using ' + v : '';
}
function opDlForget(id) {                       // the old red lines from earlier tries go away when the person types again or closes the box
  const { p } = opOllamaProg(id);
  ((p && p.downloads) || []).forEach(d => { if (d.state === 'error') opDlHide[id + '|' + d.model] = true; });
  try { Array.from(document.querySelectorAll('.op-dl-err')).forEach(e => { e.style.display = 'none'; }); } catch (e) {}
}
function opDlInput(id, v) { opDlText[id] = v; opDlForget(id); opDlSync(id); }
// One warning line (lead-in · details) for what Ollama (through the Courier) answered about a download of `model`. Never its own words.
function opOllamaWords(raw, model, pc, version) {
  const t = String(raw || ''), m = String(model || '');
  const fin = "Couldn't finish `" + m + '`: ', at = '`' + pc + '`', ver = version ? ' (`' + version + '`)' : '';
  if (/newer version|requires a newer|upgrade ollama/i.test(t)) return 'Ollama update needed · ' + fin + 'it needs a newer Ollama than ' + at + ' has' + ver + '.';
  if (/no space|not enough (disk )?space|disk full|out of space/i.test(t)) return 'Not enough disk space · ' + fin + at + ' is out of room. Free some space and try again.';
  if (/cannot connect|connection refused to .*11434|11434|server disconnected|did not answer|didn.t answer|not answering/i.test(t)) return 'Ollama not answering · ' + fin + 'Ollama on ' + at + ' isn\'t answering. Start it and try again.';
  if (/dial tcp|no such host|i\/o timeout|timed? ?out|lookup |network|unreachable|tls|eof/i.test(t) && !/does not exist/i.test(t)) return 'No internet on ' + pc + ' · ' + fin + at + ' couldn\'t reach the internet. Check its connection and try again.';
  if (/hugging ?face/i.test(t) || (m.indexOf('/') > 0 && !/^hf\.co\//i.test(m) && m.indexOf(':') < 0 && /file does not exist|manifest|not found|pull/i.test(t)))
    return 'Not an Ollama name · ' + fin + 'that looks like a Hugging Face name, not an Ollama one.';
  if (/does not exist|manifest|not found|pull model|404|unknown model|invalid model/i.test(t))
    return 'Model not found · ' + fin + 'check the spelling or pick from suggestions' + (version ? ' (' + at + ' runs Ollama `' + version + '`)' : '') + '.';
  return "Download didn't finish · Ollama couldn't download `" + m + '`. Check the name and try again.';
}
function opOllamaGet(id) {
  const { p } = opOllamaProg(id);
  const v = opOllamaClean(opDlText[id]);
  if (!v) { opShowError('Model name needed · Type a model name to download it.', true); return; }
  if (opOllamaHas(p, v)) return;                                              // already there: nothing to pull again
  delete opDlHide[id + '|' + v];
  opDlText[id] = '';
  opDlOpen[id] = false;
  opCAct(id, 'ollama', 'download', v);
}
function opCSet(id, key, on) {
  opNote = '';
  opAct(() => lmPost('/config/other-pcs/courier/settings', { id, [key]: on }));
}
// ---- Uninstall a program that was installed on a device from here: one confirm for all four (same look as Higgs' own) ----
const opUnBusy = {};          // "<device id>:<program>" -> true while it is being removed: the row says Uninstalling
let opUnAsk = null;           // {id, program}: the "Uninstall ... from <PC>?" question is open
function opUnKey(id, program) { return id + ':' + program; }
function opUnWords(r, program) {
  const pc = opName(r), rep = r.report || {};
  const frees = (b) => b > 0 ? ' It frees about ' + lmFmt(b) + '.' : '';
  if (program === 'claude') return { title: 'Uninstall Claude from ' + pc + '?',
    body: 'This removes Claude and its sign-in from ' + pc + '. Your Claude account is not touched.' + frees((rep.claude || {}).diskBytes) + ' You can install it again any time.' };
  if (program === 'copilot') return { title: 'Uninstall Copilot from ' + pc + '?',
    body: 'This removes Copilot and its sign-in from ' + pc + '. Your GitHub account is not touched.' + frees((rep.copilot || {}).diskBytes) + ' You can install it again any time.' };
  if (program === 'llamacpp') {
    const p = (rep.programs || []).find(x => x.id === 'llamacpp') || {};
    return { title: 'Uninstall the model engine (llama.cpp) from ' + pc + '?',
      body: 'This removes the engine program from ' + pc + '. Your downloaded models stay.' + frees(((p.engine || {}).diskBytes) || 0) + ' You can install it again any time: loading a model gets it again.' };
  }
  if (program === 'voice') return { title: 'Uninstall Higgs voice from ' + pc + '?',
    body: 'This removes the voice engine and model from ' + pc + '. Your own voice clips stay. You can install it again any time.' };
  return { title: 'Uninstall decision model?',          // (W1110, Gemini 2026-12-04: the same words as the Decisions tab's own pop-up)
    body: 'Removes it from ' + pc + '; copied files stay there for later. Other providers aren\'t affected.' };
}
// What else runs on that device's model engine right now (other_pcs.engine_users_of): the Courier's own `usedBy`, else the decision model when it runs there.
function opEngUsers(r) {
  const rep = (r && r.report) || {}, p = (rep.programs || []).find(x => x.id === 'llamacpp') || {}, e = p.engine || {};
  if (Array.isArray(e.usedBy)) return e.usedBy.filter(Boolean);
  const d = rep.decisions || {};
  return ['starting', 'getting_ready', 'ready'].indexOf(d.state) >= 0 ? ['decision model'] : [];
}
const OP_ENG_USED = (user, pc) => 'Engine still in use · The ' + user + ' on `' + pc + '` uses this engine. Shut it down on the **Decisions** tab first.';
const opUnRefused = {};          // device id -> true: Uninstall of its engine was refused up front (the line shows while something still uses it)
function opAskUninstall(id, program) {
  if (program === 'llamacpp') {
    const r = ((opState && opState.servers) || []).find(x => x.id === id);
    if (r && opEngUsers(r).length) { opUnRefused[id] = true; opRender(); return; }          // refused up front: nothing is asked, stopped or removed
  }
  opUnAsk = { id, program }; opUnDraw();
}
function opUnClose() { opUnAsk = null; opUnDraw(); }
function opUnDraw() {
  const box = document.getElementById('opUnModal');
  if (!box) return;
  const r = opUnAsk && ((opState && opState.servers) || []).find(x => x.id === opUnAsk.id);
  if (!opUnAsk || !r) { box.style.display = 'none'; box.innerHTML = ''; return; }
  const w = opUnWords(r, opUnAsk.program);
  box.innerHTML = '<div class="vc-dialog" role="dialog" aria-modal="true" tabindex="-1" id="opUnDialog"><h3>' + esc(w.title) + '</h3><p>' + esc(w.body) + '</p>' +
    '<div class="vc-ft"><button class="ghost" onclick="opUnClose()">Cancel</button><button class="primary" onclick="opConfirmUninstall()">Uninstall</button></div></div>';
  box.style.display = 'flex';
  const d = document.getElementById('opUnDialog'); if (d && d.focus) d.focus();
}
async function opConfirmUninstall() {
  const a = opUnAsk; opUnClose(); if (!a) return;
  if (a.program === 'claude') { ccAct(a.id, 'uninstall'); return; }                    // Claude's own row shows Uninstalling and any trouble
  if (a.program === 'copilot') { cpAct(a.id, 'uninstall'); return; }                   // so does Copilot's
  const key = opUnKey(a.id, a.program), pc = opNameOf(a.id);
  opNote = ''; opUnBusy[key] = true; opRender();
  await opAct(async () => {
    try {
      if (a.program === 'voice') await lmPost('/config/voice/pc/uninstall', { id: a.id });
      else if (a.program === 'decisions') await lmPost('/config/decisions/uninstall', { pc: a.id });
      else await lmPost('/config/other-pcs/courier/action', { id: a.id, program: 'llamacpp', action: 'uninstall' });
    } catch (e) { throw new Error(String(e.message || '').split('<PC>').join(pc)); }
  });
  delete opUnBusy[key]; opRender();
}
if (document.addEventListener) document.addEventListener('keydown', e => { if (e.key === 'Escape' && opUnAsk) opUnClose(); });
// ---- a Courier device's log, in a panel (the last ~200 lines, newest at the bottom) ----
let opLog = null;
function opOpenLog(id) { opLog = { id, lines: null, error: '', loading: true }; opLogDraw(); opLogLoad(); }
function opCloseLog() { opLog = null; opLogDraw(); }
async function opLogLoad() {
  const id = opLog && opLog.id;
  if (!id) return;
  opLog.loading = true; opLogDraw();
  try {
    const r = await fetch('/config/other-pcs/courier/log?id=' + encodeURIComponent(id));
    const d = await r.json().catch(() => ({}));
    if (!opLog || opLog.id !== id) return;
    if (!r.ok) throw new Error(d.detail || "Couldn't read details · MultiProxy couldn't read the technical details.");
    opLog.lines = d.lines || []; opLog.error = '';
  } catch (e) { if (!opLog || opLog.id !== id) return; opLog.lines = null; opLog.error = e.message; }
  opLog.loading = false; opLogDraw();
  const pre = document.getElementById('opLogText'); if (pre) pre.scrollTop = pre.scrollHeight;
}
function opCopyLog(btn) {
  const text = opLog && opLog.lines ? opLog.lines.join('\n') : '';
  try { navigator.clipboard.writeText(text); } catch (e) {}
  const o = btn.textContent; btn.textContent = 'Copied'; setTimeout(() => { btn.textContent = o; }, 1200);
}
function opLogDraw() {
  const box = document.getElementById('opLogModal');
  if (!box) return;
  if (!opLog) { box.style.display = 'none'; box.innerHTML = ''; return; }
  let body;
  if (opLog.error) body = opErrLine(opLead("Couldn't read details", opLog.error));
  else if (opLog.loading && !opLog.lines) body = '<div class="lm-muted">Reading details for ' + esc(opNameOf(opLog.id)) + '…</div>';
  else if (!opLog.lines || !opLog.lines.length) body = '<div class="lm-muted">Nothing to show yet.</div>';
  else body = '<pre class="op-log" id="opLogText">' + esc(opLog.lines.join('\n')) + '</pre>';
  box.innerHTML = '<div class="op-modal-box"><h3>Technical details for ' + esc(opNameOf(opLog.id)) + '</h3>' + body +
    '<div class="op-btns" style="justify-content:flex-end"><button class="ghost" onclick="opLogLoad()">Refresh</button>' +
    '<button class="ghost" onclick="opCopyLog(this)">Copy</button><button onclick="opCloseLog()">Close</button></div></div>';
  box.style.display = 'flex';
}
function opAskNewCode(id) { opCodeAsk = id; opRender(); }
function opCNewCode(id, name) {
  opCodeAsk = null; opCodeOpen[id] = false;
  opAct(async () => { await lmPost('/config/other-pcs/courier/new-code', { id }); opNote = 'Made a new pairing code on ' + name + '. This device already has it.'; });
}

// ---- giving a saved device the new pairing code it now shows ----
const opNetOpen = {};         // device id -> the "VPN networks" input is open
const opNets = {};            // device id -> what is typed in it
function opToggleNets(id, current) { opNetOpen[id] = !opNetOpen[id]; if (opNetOpen[id]) opNets[id] = (current || []).join(', '); delete opRowErr['net:' + id]; opRender(); }
function opSaveNets(id) {
  opAct(async () => { await lmPost('/config/other-pcs/courier/settings', { id, private_networks: opNets[id] || '' }); opNetOpen[id] = false; }, 'net:' + id);
}
function opNetForm(r, st) {
  const k = 'net:' + r.id;
  return '<div class="op-row"><input type="text" placeholder="10.8.0.0/16" value="' + esc(opNets[r.id] || '') + '" oninput="opNets[\'' + jsq(r.id) + '\'] = this.value">' +
    '<button class="primary" onclick="opSaveNets(\'' + jsq(r.id) + '\')">Save</button><button class="ghost" onclick="opToggleNets(\'' + jsq(r.id) + '\')">Cancel</button></div>' +
    '<div class="lm-muted">Only needed if your VPN uses addresses outside normal home ranges. Separate them with commas.</div>' +
    (opRowErr[k] ? opErrLine(opRowErr[k]) : '');
}
const opCodeOpen = {};        // device id -> the "Change pairing code" input is open
function opCodeKey(id) { return 'newcode|' + id; }
function opToggleSetCode(id) { opCodeOpen[id] = !opCodeOpen[id]; delete opRowErr[opCodeKey(id)]; opRender(); }
function opSetCode(id) {
  const k = opCodeKey(id);
  const code = (opCodes[k] || '').trim();
  delete opRowErr[k];
  opAct(async () => { await lmPost('/config/other-pcs/courier/set-code', { id, code }); delete opCodes[k]; opCodeOpen[id] = false; }, k);
}
function opCodeForm(r, withNew) {
  const k = opCodeKey(r.id);
  return '<div class="op-row"><input type="text" placeholder="Code, like KX7-42M" value="' + esc(opCodes[k] || '') + '" oninput="opCodeInput(\'' + jsq(k) + '\', this.value)">' +
    '<button class="primary" onclick="opSetCode(\'' + jsq(r.id) + '\')">Update code</button>' +
    (withNew ? '<button class="ghost" onclick="opAskNewCode(\'' + jsq(r.id) + '\')">Make a new one for me</button>' : '') +
    (r.codeChanged ? '' : '<button class="ghost" onclick="opToggleSetCode(\'' + jsq(r.id) + '\')">Cancel</button>') + '</div>' +
    (opRowErr[k] ? opErrLine(opRowErr[k]) : '');
}

// ---- The Model engine (llama.cpp) row opens into the Local device tab's own screens, scoped to one PC ----
const opLmOpen = {};          // PCs whose Model engine (llama.cpp) screens are open (closed at first)
const opEngFail = {};         // per PC: the build a device answered "you already have the newest" for (said on its engine row, never as a red line on top)
let opTouched = false;         // the person opened or closed a device card themselves (a card opens by itself, once, only before that)
const opAutoDone = {};        // devices already looked at for the first-time open
const opEngWant = {}, opEngPumping = { on: false };
const opEngInflight = {};     // device -> the engine question in flight (a second ask joins it, never a second request)
const opEngFails = {};        // device -> how many questions in a row failed (the wait doubles, up to a minute)
const opEngUpdating = {};     // device -> {want, from, since}: Update engine was pressed and has not finished
const opEngNote = {};         // device -> a plain muted line on its engine row
let opErrOwner = null;        // what the red line at the top came from: {kind: 'engine'|'courier', id, want}, so it can go when that thing is done
const opEng = {};             // per PC: what its Courier says about the engine (kind, build, a newer build, faster versions), asked once when the screens open
function opLmToggle(id) { opLmOpen[id] = !opLmOpen[id]; mpFoldSet('op-lm:' + id, opLmOpen[id]); if (!opLmOpen[id] && opFind[id]) opFindClose(id); opRender(); }
async function opEngLoad(id, installed, at) {
  at = at || '';        // the build that PC's report showed when this was asked: a different build later (an update finished) means ask again
  if (opEngUpdating[id]) return;          // its Courier is busy downloading and installing: no question until the update is over
  if (opEngInflight[id]) return opEngInflight[id];
  const prev = opEng[id];
  opEng[id] = { loading: true, installed, at };
  opEngInflight[id] = (async () => {
    try {
      const got = Object.assign(await opGet('/config/other-pcs/courier/engine?id=' + encodeURIComponent(id)), { installed, at });
      if (got.detail) throw new Error(got.detail);
      opEng[id] = got;
      delete opEngFails[id];
    } catch (e) {
      const n = (opEngFails[id] || 0) + 1;
      opEngFails[id] = n;
      const retryAt = Date.now() + Math.min(60000, 2000 * Math.pow(2, n - 1));          // 2 s, 4 s, 8 s ... a minute at most
      // what was known about this same build stays (a missed answer is not "no update"); with nothing known the entry says it failed
      opEng[id] = prev && prev.installed === installed && prev.at === at && prev.update ? Object.assign({}, prev, { retryAt }) : { installed, at, failed: true, retryAt };
    } finally { delete opEngInflight[id]; }
    opRender();
    if (typeof ovRepaintSoft === 'function') ovRepaintSoft();          // (the Overview says the same thing beside its device)
  })();
  return opEngInflight[id];
}
// The engine answer for a device whose card is closed (and for the Overview): asked once per build, one device at a time, only from the refreshes the page already makes. No answer yet: nothing is said.
function opEngStale(id, installed, at) { const e = opEng[id]; return !e || e.installed !== !!installed || e.at !== (at || '') || !!(e.retryAt && Date.now() >= e.retryAt); }
function opEngEnsure(id, installed, at) {
  if (opEngUpdating[id] || opEngInflight[id] || !opEngStale(id, installed, at)) return;
  opEngWant[id] = { installed: !!installed, at: at || '' };
  opEngPump();
}
function opEngPump() {
  if (opEngPumping.on) return;
  const id = Object.keys(opEngWant).find(k => !opEngUpdating[k] && opEngStale(k, opEngWant[k].installed, opEngWant[k].at));
  if (!id) return;
  const w = opEngWant[id];
  delete opEngWant[id];
  opEngPumping.on = true;
  opEngLoad(id, w.installed, w.at).finally(() => { opEngPumping.on = false; opEngPump(); });
}
// Is that device's model engine behind (the very test the "Newer engine available" line uses)? Returns the build on offer, or ''.
function opEngBehind(id, at) {
  const e = opEng[id];
  if (!e || e.failed || e.loading || !e.update || !e.update.available) return '';
  return lmBuildNumber(e.update.build) > lmBuildNumber(at || e.build) ? String(e.update.build) : '';
}
// One phrase for everything on a device that needs an update, for its closed header ('' when nothing does).
function opUpdateWords(r) {
  if (r.kind !== 'courier' || r.online !== true) return '';
  ucEnsure();
  const d = ucDev(r.id), p = ((r.report || {}).programs || []).find(x => x.id === 'llamacpp');
  const courier = d && ucPkgBuild() !== null && ucBehind(d) && d.online === true ? (d.canUpdate ? 'update' : 'manual') : '';
  const engine = p && p.installed ? opEngBehind(r.id, p.version) : '';
  if (courier === 'manual') return 'Courier needs manual update';
  if (courier && engine) return 'Courier and engine updates';
  if (courier) return 'Courier update available';
  return engine ? 'Engine update available' : '';
}
function opEngRowId(id) { return 'opEngRow_' + String(id).replace(/[^A-Za-z0-9_-]/g, '_'); }
// Clicking the header line opens the card and goes to the engine row (it is not a second button).
function opOpenAt(id) {
  opTouched = true;
  opPcOpen[id] = true; mpFoldSet('op-pc:' + id, true);
  opRender();
  setTimeout(() => { const el = document.getElementById(opEngRowId(id)); if (el && el.scrollIntoView) el.scrollIntoView({ behavior: 'smooth', block: 'center' }); }, 60);
}
// The Overview's engine line beside a device (the same fact, no button there).
function opEngOverviewLine(id, at) {
  if (!at) return '';
  opEngEnsure(id, true, at);
  const b = opEngBehind(id, at);
  return b ? '<div class="uc-line"><span class="uc-note">Newer engine available: ' + esc(b) + '</span></div>' : '';
}
function opLmSummary(p, r) {
  const n = (p.models || []).length, m = (p.models || []).filter(x => x.loaded).length;
  const dec = r && opEngUsers(r).indexOf('decision model') >= 0 ? ', decision model running' : '';          // ("0 models" counts chat models only: the decision model runs on this engine too)
  return (p.version ? p.version + ' · ' : '') + n + (n === 1 ? ' model' : ' models') + ', ' + m + ' running' + dec;
}
// The state the Local device tab's own screens draw, made from that PC's report (same shape as /config/local-models). That PC's card decides the fit dots; no game runs on a model PC, so no Skyrim share.
function opLmState(r, p) {
  const id = r.id, caps = p.capabilities || {}, e = opEng[id] || {}, dls = p.downloads || [];
  const catalog = (p.available || []).map(a => {
    const job = dls.find(d => d.model === a.id && d.state === 'running'), send = opSendJob(r, a.id);
    const sendErr = (r.sends || []).find(j => j.model === a.id && j.state === 'error');
    const err = dls.find(d => d.model === a.id && d.state === 'error' && !opDlHide[id + '|' + a.id]);
    const rowErr = opRowErr[opRowKey(id, p.id, a.id)];
    let download = null;
    const note = send && send.state === 'paused' ? 'Waiting for ' + opName(r) + ' · The copy will finish on its own once ' + opName(r) + ' answers.' : '';
    if (job) download = { state: 'running', percent: job.percent == null ? 0 : job.percent, copy: job.source === 'gaming-pc', note };
    else if (send) download = { state: 'running', percent: send.percent == null ? 0 : send.percent, copy: true, note };
    else if (err) download = { state: 'error', error: err.error };
    else if (sendErr) download = { state: 'error', error: opLead('Copy failed', sendErr.message) };
    else if (rowErr) download = { state: 'error', error: rowErr };
    return { id: a.id, name: a.name, blurb: a.blurb || '', vision: !!a.vision, sizeText: lmFmt(a.size_bytes), fit: a.fit, installed: !!a.installed, download,
             copyFrom: !a.installed && !!caps.receive && !!opGamingHas(a.id) };
  });
  const installed = (p.models || []).map(m => {
    const rowErr = opRowErr[opRowKey(id, p.id, m.id)];
    return { id: m.id, name: m.name, modelName: id + '/' + m.id, vision: !!m.vision, state: m.loaded ? 'running' : (m.state === 'loading' ? 'starting' : (m.state === 'error' ? 'failed' : 'stopped')),
             sizeText: m.size_bytes ? lmFmt(m.size_bytes) : '', custom: !!m.custom, message: rowErr || (m.state === 'error' ? m.error : '') || '',
             engineWait: !!m.engine_download, engineDl: m.engine_download ? { state: 'running', done: m.engine_download.done, total: m.engine_download.total } : null, engineNote: m.engine_note || '' };
  });
  return { scope: id, supported: true, modelServer: true, hasGame: false, folder: ((r.report || {}).settings || {}).models_folder || '', gpu: r.gpu, modelsOff: false,
           engine: { installed: !!p.installed, kind: e.kind || '', label: e.label || '', build: p.version || e.build || '', note: (p.notes || [])[0] || '', download: null,
                     options: (e.options || []).map(o => Object.assign({ advanced: true }, o)) },
           engineUpdate: e.update || null, engineFail: opEngFail[id] || null, engineUpdating: !!opEngUpdating[id], engineNote: opEngNote[id] || '', catalog, installed, caps: { load: !!caps.load, unload: !!caps.unload, delete: !!caps.delete } };
}
function opLmBlock(r, p) {
  const id = r.id, f = opFind[id];
  if (!opEng[id] || opEng[id].installed !== !!p.installed || opEng[id].at !== (p.version || '')) opEngLoad(id, !!p.installed, p.version);       // asked when the screens open, when the engine arrives and whenever that PC's build changes (an update finished)
  return '<div class="op-lm">' + lmDeviceHtml(opLmState(r, p), { addOpen: !!f, addForm: f ? opFindPanel(r, p) : '' }) + '</div>';
}
// What the Local device tab's buttons do here: the same words, sent to that PC's Courier (never to this PC).
function opLmDo(id, verb, a, b, c, d) {
  const r = (opState && opState.servers || []).find(x => x.id === id);
  const p = r && r.report && (r.report.programs || []).find(x => x.id === 'llamacpp');
  if (!p) return;
  if (verb === 'download') opCAct(id, 'llamacpp', 'download', a);
  else if (verb === 'send') opSend(id, a);
  else if (verb === 'start') opCAct(id, 'llamacpp', 'load', a);
  else if (verb === 'stop') opCAct(id, 'llamacpp', ((p.models || []).find(m => m.id === a) || {}).engine_download ? 'cancel' : 'unload', a);
  else if (verb === 'cancel') { const m = String(a).replace(/^model:/, ''); if (opSendJob(r, m)) opSendCancel(id, m); else opCAct(id, 'llamacpp', 'cancel', m); }
  else if (verb === 'remove') {
    (async () => {                      // the Local device tab's own questions; that PC's Courier has no keep-the-files choice, so a downloaded model can only be deleted
      const ok = c ? await ownAskRemove(LM_REMOVE_WORDS.title(b), LM_REMOVE_WORDS.own, LM_REMOVE_WORDS.remove, null, [])
                   : await ownAsk(LM_REMOVE_WORDS.deleteAsk(b, d), LM_REMOVE_WORDS.deleteGo);
      if (ok) opCAct(id, 'llamacpp', 'delete', a);
    })();
  }
  else if (verb === 'updateEngine') {
    if (opEngUpdating[id]) return;          // already running: there is no button, and a second press does nothing
    const want = ((opEng[id] || {}).update || {}).build || '';
    delete opEngFail[id]; delete opEngNote[id];
    opClearError();
    opEngUpdating[id] = { want, from: p.version || '', since: Date.now() };          // the row says Updating... at once
    opRender();
    return (async () => {          // (returned: the Overview's Updates pop-up waits for the start to be answered)
      try { await lmPost('/config/other-pcs/courier/engine', { id, action: 'update', build: want }); }
      catch (e) {
        const m = e.message || '';
        if (/busy on that device/i.test(m)) opEngNote[id] = 'Update already running · An update is already running on that device.';          // one is running already (from somewhere else): it keeps its Updating...
        else if (/already have the newest/i.test(m)) { delete opEngUpdating[id]; opEngFail[id] = { build: want, why: 'old' }; }          // a Courier that cannot take an exact build: said on the row, not on top
        else if (/could not get b\d+/i.test(m)) { delete opEngUpdating[id]; opEngFail[id] = { build: want, why: 'get' }; }
        else { delete opEngUpdating[id]; opErrOwner = { kind: 'engine', id, want }; opShowError(m); }
      }
      await opRefresh(false);
      opRender();          // (also when the refresh could not be read)
    })();
  }
  else if (verb === 'useEngine') opAct(async () => { await lmPost('/config/other-pcs/courier/engine', { id, action: 'use', kind: a }); await opEngLoad(id, !!p.installed, p.version); });
  else if (verb === 'addToggle') { if (opFind[id]) opFindClose(id); else opFindOpen(id); }
}

// ---- "Find models on <PC>": model files already there are used where they sit, never copied ----
function opFindOpen(id) {
  opFind[id] = { loading: true, error: '', items: [], searched: [], selected: {}, scan: null, extraOpen: false, extraText: '', adding: false };
  opRender();
  opFindLoad(id, '');
}
function opFindClose(id) { opScanStop(id, true); delete opFind[id]; opRender(); }
function opFindMerge(f, items, preTick) {
  const have = new Set(f.items.map(i => i.path));
  items.forEach(i => {
    if (!have.has(i.path)) { f.items.push(i); if (preTick && !i.added) f.selected[i.path] = true; }
    else { const old = f.items.find(x => x.path === i.path); old.added = i.added; }
  });
}
async function opFindLoad(id, folder) {
  const f = opFind[id]; if (!f) return;
  f.loading = true; f.error = ''; opRender();
  try {
    const d = await lmPost('/config/other-pcs/courier/models/find', { id, folder });
    if (opFind[id] !== f) return;
    opFindMerge(f, d.found || [], false);
    f.searched = d.searched || [];
    if (d.scan && d.scan.state === 'running') { f.scan = d.scan; opScanPoll(id); }
    if (folder) f.extraOpen = false;
  } catch (e) { if (opFind[id] === f) f.error = e.message; }
  if (opFind[id] === f) { f.loading = false; opRender(); }
}
function opFindAll(id, on) {
  const f = opFind[id]; if (!f) return;
  f.selected = {};
  if (on) f.items.forEach(i => { if (!i.added) f.selected[i.path] = true; });
  opRender();
}
function opFindTickAt(id, n, on) { const f = opFind[id]; const i = f && f.items[n]; if (i) opFindTick(id, i.path, on); }
function opFindTick(id, path, on) { const f = opFind[id]; if (f) { if (on) f.selected[path] = true; else delete f.selected[path]; opRender(); } }
function opFindExtraToggle(id) { const f = opFind[id]; if (f) { f.extraOpen = !f.extraOpen; opRender(); } }
function opFindExtraInput(id, v) { const f = opFind[id]; if (f) f.extraText = v; }
function opFindExtraGo(id) {
  const f = opFind[id]; if (!f) return;
  const el = document.getElementById('opFindExtra_' + id);
  f.extraText = el ? el.value : f.extraText;
  if (!f.extraText.trim()) { f.error = 'Folder path needed · Type the folder to look in, like `D:\\AI\\gguf`.'; opRender(); return; }
  opFindLoad(id, f.extraText.trim());
}
async function opScanStart(id) {
  const f = opFind[id]; if (!f) return;
  try { f.scan = await lmPost('/config/other-pcs/courier/models/scan', { id, action: 'start' }); } catch (e) { f.error = e.message; opRender(); return; }
  opFindMerge(f, f.scan.found || [], false); opRender(); opScanPoll(id);
}
function opScanPoll(id) {
  setTimeout(async () => {
    const f = opFind[id]; if (!f || !f.scan || f.scan.state !== 'running') return;
    try {
      f.scan = await lmPost('/config/other-pcs/courier/models/scan', { id, action: 'status' });
      opFindMerge(f, f.scan.found || [], false);
    } catch (e) { f.error = e.message; f.scan = null; opRender(); return; }
    opRender();
    opScanPoll(id);
  }, 1500);
}
async function opScanStop(id, quiet) {
  const f = opFind[id]; if (!f || !f.scan || f.scan.state !== 'running') return;
  try { f.scan = await lmPost('/config/other-pcs/courier/models/scan', { id, action: 'stop' }); } catch (e) { if (!quiet) f.error = e.message; }
  if (!quiet) { opFindMerge(f, (f.scan && f.scan.found) || [], false); opRender(); }
}
function opFindAdd(id) {
  const f = opFind[id]; if (!f) return;
  const paths = f.items.filter(i => f.selected[i.path] && !i.added).map(i => i.path);
  if (!paths.length) return;
  f.adding = true; opRender();
  opAct(async () => {
    try {
      const d = await lmPost('/config/other-pcs/courier/models/add', { id, paths });
      const n = (d.added || []).length;
      if (d.problems && d.problems.length) { f.adding = false; f.error = "Couldn't add some files · " + d.problems.map(p => { const t = String(p.message || ''), at = t.indexOf(' · '); return at > 0 ? t.slice(at + 3) : t; }).join(' '); }
      if (n) { opScanStop(id, true); if (!(d.problems && d.problems.length)) delete opFind[id]; opNote = 'Added ' + n + (n === 1 ? ' model' : ' models') + ' on ' + id + '. They stay where they are.'; }
    } finally { if (opFind[id]) opFind[id].adding = false; }
  });
}
function opFindPanel(r, p) {
  const f = opFind[r.id];
  const name = esc(opName(r));
  let h = '<div class="op-pick"><div class="lm-muted">Model files already on ' + name + '. They run from where they are, so nothing is copied.</div>';
  if (f.error) h += opErrLine(opLead("Couldn't scan folder", f.error), '', { attrs: 'style="margin:8px 0 0"' });
  if (f.loading && !f.items.length) h += '<div class="lm-muted" style="margin-top:8px">Looking on ' + name + '…</div>';
  else if (!f.items.length) h += '<div class="lm-muted" style="margin-top:8px">' + (f.scan && f.scan.state === 'running' ? '' :
    'No models found in the usual places. Press Look in another folder or Scan all drives.') + '</div>';
  if (f.items.some(i => !i.added)) h += '<div class="lm-muted" style="margin:8px 0 0"><span class="lm-link" onclick="opFindAll(\'' + jsq(r.id) + '\', true)">Select all</span> · <span class="lm-link" onclick="opFindAll(\'' + jsq(r.id) + '\', false)">Select none</span></div>';
  f.items.forEach((i, ix) => {
    const box = i.added ? '<span></span>' :
      '<input type="checkbox"' + (f.selected[i.path] ? ' checked' : '') + ' onchange="opFindTickAt(\'' + jsq(r.id) + '\', ' + ix + ', this.checked)">';
    h += '<div class="op-fm">' + box + '<div style="min-width:0"><div class="lm-name">' + esc(i.name) +
      (i.vision ? '<span class="lm-ic" title="Has a vision file next to it, so it can see pictures">👁</span>' : '') + '</div>' +
      '<div class="lm-meta">' + lmFmt(i.size_bytes) + ' · <code>' + esc(i.folder) + '</code></div></div>' +
      '<div class="lm-muted">' + (i.added ? 'Already added' : '') + '</div></div>';
  });
  const n = f.items.filter(i => f.selected[i.path] && !i.added).length;
  const scanning = f.scan && f.scan.state === 'running';
  if (scanning) h += '<div class="op-row"><span class="lm-muted">Scanning ' + name + '\'s drives…</span><button class="ghost" onclick="opScanStop(\'' + jsq(r.id) + '\')">Stop</button></div>';
  else if (f.scan && f.scan.state === 'done') h += '<div class="lm-muted" style="margin-top:8px">Finished scanning ' + name + '\'s drives.</div>';
  else if (f.scan && f.scan.state === 'stopped') h += '<div class="lm-muted" style="margin-top:8px">Stopped scanning.</div>';
  if (f.extraOpen) h += '<div class="op-row"><input type="text" id="opFindExtra_' + esc(r.id) + '" placeholder="A folder on ' + name + ', like C:\\Models" value="' + esc(f.extraText) + '" ' +
    'oninput="opFindExtraInput(\'' + jsq(r.id) + '\', this.value)" onkeydown="if(event.key===\'Enter\')opFindExtraGo(\'' + jsq(r.id) + '\')">' +
    '<button onclick="opFindExtraGo(\'' + jsq(r.id) + '\')">Look here</button></div>';
  h += '<div class="op-row"><button class="primary"' + (n && !f.adding ? '' : ' disabled') + ' onclick="opFindAdd(\'' + jsq(r.id) + '\')">' +
    (n ? 'Add ' + n + (n === 1 ? ' model' : ' models') : 'Add selected models') + '</button>' +
    '<button class="ghost" onclick="opFindExtraToggle(\'' + jsq(r.id) + '\')">Look in another folder…</button>' +
    (scanning ? '' : '<button class="ghost" onclick="opScanStart(\'' + jsq(r.id) + '\')">Scan all drives</button>') +
    '<button class="ghost" onclick="opFindClose(\'' + jsq(r.id) + '\')">Cancel</button></div>';
  if ((r.report.programs || []).some(x => x.id === 'ollama' && !opIsNotInstalled(r.id, x)))
    h += '<div class="lm-muted" style="margin-top:4px">Ollama models can\'t be added here. Use the Ollama section above to download them.</div>';
  return h + '</div>';
}

// ---- "Where should new downloads be saved on <PC>?" (a drive list plus a typed folder: no folder window, it would open on that device's screen) ----
async function opFolderOpen(id, pending, kind) {
  opFolder = { id, pending: pending || '', kind: kind || 'download', drives: [], text: '', current: '', error: '', loading: true, saving: false };
  opFolderDraw();
  try {
    const d = await opGet('/config/other-pcs/courier/drives?id=' + encodeURIComponent(id));
    if (!opFolder || opFolder.id !== id) return;
    if (d.detail) throw new Error(d.detail);
    opFolder.drives = d.drives || []; opFolder.current = d.current || ''; opFolder.text = (d.chosen ? d.current : d.default) || d.current || '';
  } catch (e) { if (!opFolder || opFolder.id !== id) return; opFolder.error = e.message; }
  opFolder.loading = false; opFolderDraw();
}
function opFolderClose() { opFolder = null; opFolderDraw(); }
function opFolderInput(v) { if (opFolder) opFolder.text = v; }
function opFolderPick(i) { if (opFolder && opFolder.drives[i]) { opFolder.text = opFolder.drives[i].suggested; opFolder.error = ''; opFolderDraw(); } }
function opFolderUse() {
  const f = opFolder; if (!f || f.saving) return;
  const el = document.getElementById('opFolderText'); if (el) f.text = el.value;
  f.saving = true; f.error = ''; opFolderDraw();
  opAct(async () => {
    try {
      await lmPost('/config/other-pcs/courier/models-folder', { id: f.id, path: f.text });
    } catch (e) { f.saving = false; f.error = e.message; opFolderDraw(); return; }
    opFolder = null; opFolderDraw();
    await opRefresh(false);
    if (f.pending && f.kind === 'send') await lmPost('/config/other-pcs/courier/send', { id: f.id, model: f.pending });
    else if (f.pending && f.kind === 'load') await lmPost('/config/other-pcs/courier/action', { id: f.id, program: 'llamacpp', action: 'load', model: f.pending });
    else if (f.pending) await lmPost('/config/other-pcs/courier/action', { id: f.id, program: 'llamacpp', action: 'download', model: f.pending });
  });
}
function opFolderDraw() {
  const box = document.getElementById('opFolderModal');
  if (!box) return;
  const f = opFolder;
  if (!f) { box.style.display = 'none'; box.innerHTML = ''; return; }
  const low = (f.text || '').toLowerCase();
  let body = '';
  if (f.loading) body = '<div class="lm-muted">Looking at ' + esc(opNameOf(f.id)) + '\'s drives…</div>';
  else {
    body = '<div class="lm-muted">These files are big, up to about 20 GB each. Pick a drive with room.</div>';
    f.drives.forEach((d, i) => {
      const sel = low && d.path && low.startsWith(d.path.toLowerCase().replace(/[\\/]+$/, '')) && d.path.length > 1;
      body += '<div class="op-drive' + (sel ? ' sel' : '') + '" onclick="opFolderPick(' + i + ')"><b>' + esc(d.name) + '</b><span>' + esc(d.label || '') + '</span><span class="lm-muted">' + d.free_gb + ' GB free</span></div>';
    });
    body += '<div class="op-row"><input type="text" id="opFolderText" value="' + esc(f.text) + '" oninput="opFolderInput(this.value)" onkeydown="if(event.key===\'Enter\')opFolderUse()"></div>' +
      '<div class="lm-muted" style="margin-top:6px">Picking a drive fills in a folder for you. You can also type any folder on ' + esc(opNameOf(f.id)) + '.</div>';
  }
  if (f.error) body += opErrLine(opLead("Couldn't save folder", f.error));
  box.innerHTML = '<div class="op-modal-box"><h3>Where should new downloads be saved on ' + esc(opNameOf(f.id)) + '?</h3>' + body +
    '<div class="op-btns" style="justify-content:flex-end"><button class="ghost" onclick="opFolderClose()">Cancel</button>' +
    '<button class="primary"' + (f.loading || f.saving ? ' disabled' : '') + ' onclick="opFolderUse()">Use this folder</button></div></div>';
  box.style.display = 'flex';
}

// ---- small formatters ----
function opGb(mb) { const g = mb / 1024; return (g >= 10 ? Math.round(g) : Math.round(g * 10) / 10) + ''; }
function opAgo(sec) {
  if (sec == null) return '';
  if (sec < 90) return 'just now';
  if (sec < 5400) return Math.round(sec / 60) + ' minutes ago';
  return Math.round(sec / 3600) + ' hours ago';
}
function opGpuLine(gpu, models) {
  const parts = [];
  if (gpu && gpu.name) parts.push(gpu.name + (gpu.memoryGb ? ' · ' + gpu.memoryGb + ' GB' : ''));
  if (models && models.length) parts.push(models.join(', ') + ' ready');
  return parts.join(' · ') || 'No model ready yet';
}
function opShortCard(name) { return String(name || '').replace(/^(NVIDIA|AMD|Intel)\s+/i, '').replace(/^GeForce\s+/i, ''); }
function opCardText(rep) {
  return (rep.gpus || []).map(g => opShortCard(g.name) + (g.memory_total_mb ? ' · ' + opGb(g.memory_total_mb) + ' GB' : '')).join(' + ');
}
function opDot(cls, title) { return '<span class="op-dot ' + cls + '"' + (title ? ' title="' + esc(title) + '"' : '') + '></span>'; }
function opPower(rep) {
  const p = rep && rep.power;
  if (!p || !p.has_battery) return '';
  if (p.plugged_in === true) return '<span class="op-pw" title="Plugged in">🔌</span>';
  if (p.plugged_in === false) return '<span class="op-pw" title="Running on battery · Graphics cards slow way down when unplugged.">🔋</span>';
  return '';
}
function opFoundLine(f) {
  const parts = [];
  if (f.gpu && f.gpu.name) parts.push(opShortCard(f.gpu.name) + (f.gpu.memoryGb ? ' · ' + Math.round(f.gpu.memoryGb) + ' GB' : ''));
  return parts.join(' · ');
}
function opProgramTip(r) {
  if (r.kind === 'multiproxy') return 'Needs MultiProxy Courier to manage from here';
  return r.program;
}

// ---- one opened Courier device ----
// The same graphics memory bar as Local device (memBar), under an opened Courier device's pills. Asked only for opened devices, while this tab is showing and the browser tab is visible.
const OP_MEM_EVERY_MS = 3500;          // (Local device's pace)
const opMem = {}, opMemBusy = {};      // device -> its last answer (null: no figures); not there yet: not answered
let opMemTimer = null;
function opMemSameCard(a, name, mb) { return opShortCard(a.name) === opShortCard(name) && Math.abs((a.memory_total_mb || 0) - mb) <= mb * 0.02; }
function opMemPossible(rep) {          // false: no figures, or cards that could never be told apart
  const gpus = rep.gpus || [];
  return gpus.some(g => g.memory_total_mb && (gpus.length < 2 || gpus.filter(x => opMemSameCard(x, g.name, g.memory_total_mb)).length === 1));
}
// Which of the report's cards the answer measured; -1 when it doesn't say for certain (never guessed).
function opMemCard(rep, d) {
  const gpus = rep.gpus || [];
  if (gpus.length < 2) return 0;
  const hits = gpus.map((g, i) => opMemSameCard(g, d.card, d.totalMb) ? i : -1).filter(i => i >= 0);
  return hits.length === 1 ? hits[0] : -1;
}
// null: no bar (today's pills). card -1: the space is held until the first answer.
function opMemView(r) {
  const rep = r.report;
  if (!rep || !opMemPossible(rep)) return null;
  const d = opMem[r.id];
  if (d === undefined) return { card: -1, d: null };
  const card = d ? opMemCard(rep, d) : -1;
  return card < 0 ? null : { card: card, d: d };
}
function opMemId(id) { return 'opMem_' + id; }
function opMemInner(r, v) {
  const gpus = r.report.gpus || [];
  const label = 'Graphics memory' + (v.d && gpus.length > 1 ? ' · ' + opShortCard(gpus[v.card].name) : '');
  return '<div class="op-mem-lab">' + esc(label) + '</div>' + (v.d ? memBar(v.d, false, r.id)
    : '<div class="mem-bar"><i style="flex:1"></i></div><div class="mem-key">Reading ' + esc(opName(r)) + '…</div>');
}
function opMemTabOpen() { const p = document.getElementById('paneOther'); return !!p && p.style.display !== 'none'; }
function opMemWanted() {          // the devices whose bar is on screen
  return ((opState && opState.servers) || []).filter(r => r.kind === 'courier' && opPcOpen[r.id] && r.online !== false && r.report && opMemPossible(r.report) &&
    !(r.update && (r.update.state === 'sending' || r.update.state === 'installing'))).map(r => r.id);
}
async function opMemAsk(id) {
  if (opMemBusy[id]) return;
  opMemBusy[id] = true;
  let d = null;
  try { d = await opGet('/config/local-models/memory?pc=' + encodeURIComponent(id)); } catch (e) {}
  opMemBusy[id] = false;
  const r = ((opState && opState.servers) || []).find(x => x.id === id);
  if (!r || opMemWanted().indexOf(id) < 0) return;
  const before = opMemView(r);
  opMem[id] = d && d.pc === id && d.state === 'ok' && d.available && d.totalMb ? d : null;
  const after = opMemView(r), box = document.getElementById(opMemId(id));
  if (box && before && after && before.card === after.card) box.innerHTML = opMemInner(r, after);          // only the bar changes
  else if (before || after) opRender();          // the bar, its label or a pill comes or goes
}
function opMemTick() {
  clearTimeout(opMemTimer); opMemTimer = null;
  if (!opMemTabOpen()) return;
  const ids = opMemWanted();
  Object.keys(opMem).forEach(id => { if (ids.indexOf(id) < 0) { delete opMem[id]; delete memOtherTips[id]; } });          // closed or offline: never old numbers when it is back
  if (!ids.length) return;
  if (!document.hidden) ids.forEach(opMemAsk);
  opMemTimer = setTimeout(opMemTick, OP_MEM_EVERY_MS);
}
function opMemEnsure() {          // after a redraw: start the rounds, and ask at once for a card that was just opened
  if (!opMemTimer) opMemTick();
  else if (opMemTabOpen() && !document.hidden) opMemWanted().filter(id => opMem[id] === undefined).forEach(opMemAsk);
}
function opStats(rep, barCard) {          // barCard: the card the bar below is about, which needs no pill
  const parts = [];
  const gpus = rep.gpus || [];
  gpus.forEach((g, i) => {
    if (i === barCard) return;
    const pre = gpus.length > 1 ? esc(opShortCard(g.name)) + ' ' : '';
    if (g.memory_total_mb) parts.push('<span>' + pre + 'Graphics memory <b>' + (g.memory_used_mb != null ? opGb(g.memory_used_mb) + ' / ' : '') + opGb(g.memory_total_mb) + ' GB</b></span>');
  });
  if (rep.pc_memory) parts.push('<span>System memory <b>' + opGb(rep.pc_memory.used_mb) + ' / ' + opGb(rep.pc_memory.total_mb) + ' GB</b></span>');
  if (rep.disk) parts.push('<span>Disk <b>' + Math.round(rep.disk.free_gb) + ' GB</b> free</span>');
  return '<div class="op-stats">' + parts.join('') + '</div>';
}
function opModelRow(r, p, m) {
  const id = r.id;
  if (opDelAsk && opDelAsk.id === id && opDelAsk.program === p.id && opDelAsk.model === m.id && opDelAsk.custom) {
    return '<div class="op-m"><div class="op-confirm">Remove <b>' + esc(m.name) + '</b> from this list? The file stays where it is.</div>' +
      '<div class="op-btns"><button class="ghost" onclick="opCancelDelete()">Cancel</button><button onclick="opDoDelete()">Remove</button></div></div>';
  }
  if (opDelAsk && opDelAsk.id === id && opDelAsk.program === p.id && opDelAsk.model === m.id) {
    return '<div class="op-m"><div class="op-confirm">Delete <b>' + esc(m.name) + '</b> from <b>' + esc(opName(r)) + '</b>? This removes the file from that device and can\'t be undone.</div>' +
      '<div class="op-btns"><button class="ghost" onclick="opCancelDelete()">Cancel</button><button onclick="opDoDelete()">Delete</button></div></div>';
  }
  const loaded = !!m.loaded, loading = m.state === 'loading';
  const pct = m.on_card_percent;
  const spill = loaded && pct != null && pct < 100;
  const dot = loading ? 'none' : loaded ? (spill ? 'warn' : 'on') : (m.state === 'error' ? 'off' : 'idle');          // not loaded is nothing wrong: grey; red only for a real problem
  const tip = loading ? 'Loading' : loaded ? (spill ? 'Partially in system memory · Loaded, with ' + (100 - pct) + '% spilled into system memory, so replies may be slower.' :
    (pct === 100 ? 'Loaded, all on the graphics card' : 'Loaded')) : 'Downloaded, not loaded';
  let note = '';
  if (loaded && pct === 100) note = ' · all on the graphics card';
  else if (spill) note = ' · ' + (100 - pct) + '% in system memory (slower)';
  const ed = m.engine_download;                       // loading a model fetches the llama.cpp engine first when it isn't there yet
  let engineLine = '';
  if (loading && ed) {
    const pctE = ed.total ? Math.min(100, Math.round(ed.done * 100 / ed.total)) : 0;
    engineLine = '<div class="lm-muted" style="margin-top:4px">Downloading the engine first (one time)…' +
      (ed.total ? ' ' + (ed.done / 1e9).toFixed(1) + ' of ' + lmFmt(ed.total) : '') + '</div>' +
      '<div class="lm-bar"><i style="width:' + pctE + '%"></i></div>';
  }
  const rowErr = (!loaded && !loading) ? opRowErr[opRowKey(id, p.id, m.id)] : '';
  let right;
  if (loading && ed) right = '<button class="ghost" onclick="opCAct(\'' + jsq(id) + '\', \'' + jsq(p.id) + '\', \'cancel\', \'' + jsq(m.id) + '\')">Cancel</button>';
  else if (loading) right = '<span class="lm-muted">Loading…</span>';
  else if (loaded) right = '<button onclick="opCAct(\'' + jsq(id) + '\', \'' + jsq(p.id) + '\', \'unload\', \'' + jsq(m.id) + '\')">Unload</button>';
  else right = '<button class="primary" onclick="opCAct(\'' + jsq(id) + '\', \'' + jsq(p.id) + '\', \'load\', \'' + jsq(m.id) + '\')">' + (m.state === 'error' ? 'Try again' : 'Load') + '</button>' +
    (!(p.capabilities || {}).delete ? '' : m.custom ?
      '<button class="ghost" title="Take it off this list (the file stays where it is)" onclick="opAskDelete(\'' + jsq(id) + '\', \'' + jsq(p.id) + '\', \'' + jsq(m.id) + '\', \'' + jsq(m.name) + '\', true)">Remove</button>' :
      '<button class="ghost" title="Delete from ' + esc(opName(r)) + '" onclick="opAskDelete(\'' + jsq(id) + '\', \'' + jsq(p.id) + '\', \'' + jsq(m.id) + '\', \'' + jsq(m.name) + '\')">🗑</button>');
  return '<div class="op-m"><div style="min-width:0"><div class="lm-name">' + opDot(dot, tip) + esc(m.name) +
    (m.vision ? '<span class="lm-ic" title="Sees pictures">👁</span>' : '') + '</div>' +
    '<div class="lm-meta" style="margin-left:17px">Paste into SkyrimNet: <code>' + esc(id + '/' + m.id) + '</code>' + esc(note) +
    ' <button class="copy" onclick="opCopy(this, \'' + jsq(id + '/' + m.id) + '\')">Copy</button>' +
    engineLine +
    (m.state === 'error' && m.error ? opErrLine(opLead("Couldn't load model", opThen(m.error, 'Try loading it again.'))) : '') +
    (rowErr ? opErrLine(opRowAct[opRowKey(id, p.id, m.id)] === 'load' ? opLead("Couldn't load model", opThen(rowErr, 'Try loading it again.')) : rowErr) : '') + '</div></div>' +
    '<div class="op-btns">' + right + '</div></div>';
}
function opSpeed(bps) { return bps ? ' · ' + (bps >= 1e6 ? Math.round(bps / 1e6) + ' MB/s' : Math.round(bps / 1e3) + ' KB/s') : ''; }
function opCopyRow(r, p, d) {
  const job = opSendJob(r, d.model);
  const waiting = job && job.state === 'paused';
  const pct = d.percent == null ? 0 : d.percent;
  const line = waiting ? 'Waiting for ' + esc(opName(r)) + ' · The copy will finish on its own once ' + esc(opName(r)) + ' answers.'
    : 'Copying from this device… ' + (d.done / 1e9).toFixed(1) + ' of ' + lmFmt(d.total) + opSpeed(d.speed_bps);
  return '<div class="op-m"><div style="min-width:0"><div class="lm-name">' + opDot('none') + esc(d.model) + '</div>' +
    '<div class="lm-meta" style="margin-left:17px">' + line + '</div><div class="lm-bar" style="margin-left:17px"><i style="width:' + pct + '%"></i></div></div>' +
    '<div class="op-btns"><button onclick="opSendCancel(\'' + jsq(r.id) + '\', \'' + jsq(d.model) + '\')">Cancel</button></div></div>';
}
function opDownloadRow(r, p, d) {
  if (d.source === 'gaming-pc') return opCopyRow(r, p, d);
  let line, bar = '';
  if (d.progress_known && d.total) {
    line = d.bytes ? 'Downloading to ' + esc(opName(r)) + '… ' + (d.done / 1e9).toFixed(1) + ' of ' + lmFmt(d.total)
                   : 'Downloading to ' + esc(opName(r)) + '… ' + (d.percent == null ? 0 : d.percent) + '%';
    bar = '<div class="lm-bar" style="margin-left:17px"><i style="width:' + (d.percent == null ? 0 : d.percent) + '%"></i></div>';
  } else line = 'Downloading to ' + esc(opName(r)) + '…';
  return '<div class="op-m"><div style="min-width:0"><div class="lm-name">' + opDot('none') + esc(d.model) + '</div>' +
    '<div class="lm-meta" style="margin-left:17px">' + line + '</div>' + bar + '</div>' +
    '<div class="op-btns"><button onclick="opCAct(\'' + jsq(r.id) + '\', \'' + jsq(p.id) + '\', \'cancel\', \'' + jsq(d.model) + '\')">Cancel</button></div></div>';
}
function opProgramBlock(r, p) {
  const id = r.id;
  const caps = p.capabilities || {};
  if (p.id !== 'llamacpp') {
    const hk = id + '|' + p.id;
    const hh = opHiddenGet();
    if (p.running) { delete opNotInst[hk]; if (hh[hk]) { delete hh[hk]; opHiddenSet(hh); } }       // it came back: the row returns by itself
    else if (p.installed === true && hh[hk] === 'gone') { delete opNotInst[hk]; delete hh[hk]; opHiddenSet(hh); }       // hidden while the device said it was gone, now reported installed again (stopped): back, and the Hide is forgotten
    else if (opIsNotInstalled(id, p)) {
      if (hh[hk] && p.installed === false && hh[hk] !== 'gone') { hh[hk] = 'gone'; opHiddenSet(hh); }       // remember the device itself said it was gone (a failed Start alone does not count)
      if (hh[hk] && !opShowHidden[id]) return '';
      const word = p.installed === false ? 'Not installed' : p.name + ' isn\'t installed on ' + opName(r) + '.';
      return '<div class="op-prog">' + opDot('idle', 'Not installed') + '<b>' + esc(p.name) + '</b> <span class="lm-muted">' + esc(word) + '</span><span class="op-grow"></span>' +
        '<button class="ghost" onclick="opHideProgram(\'' + jsq(id) + '\', \'' + jsq(p.id) + '\')">Hide</button></div>';
    }
  }
  const ver = p.id === 'llamacpp' ? '' : (p.version ? ' ' + esc(p.version) : '');
  let dot, extra = '', btn = '';
  if (p.id === 'llamacpp') {
    const noEngine = !p.installed;                    // the built-in engine isn't on that device yet: no green dot, and say when it arrives
    dot = p.state === 'error' ? 'off' : (noEngine ? 'none' : 'on');
  } else {
    dot = p.state === 'error' ? 'off' : (p.state === 'stopped' ? 'idle' : 'on');
    if (p.state === 'stopped') extra = 'isn\'t serving models right now';
  }
  const blocked = (p.notes || []).length > 0 && p.id === 'lmstudio';           // its command-line tool wasn't found: buttons would only fail
  if (!blocked && caps.start && p.state === 'stopped') btn = '<button class="primary" onclick="opCAct(\'' + jsq(id) + '\', \'' + jsq(p.id) + '\', \'start\')">Start</button>';
  else if (!blocked && (caps.stop || caps.restart) && p.state !== 'stopped') {
    if (caps.stop && caps.restart) btn = opPowerBtns(id, p.id, 'running');           // running: Restart and Shut down, as on every service row
    else btn = caps.stop ? '<button class="ghost" onclick="opStop(\'' + jsq(id) + '\', \'' + jsq(p.id) + '\')">Shut down</button>'
        : '<button class="ghost" onclick="opCAct(\'' + jsq(id) + '\', \'' + jsq(p.id) + '\', \'restart\')">Restart</button>';   // no Stop on that program: Restart is all there is
  }
  const lmShow = p.id === 'llamacpp' && Array.isArray(p.available);        // a Courier that can't manage models yet keeps the row as it is
  if (opLmOpen[id] === undefined && mpFoldUser['op-lm:' + id] !== undefined) opLmOpen[id] = mpFoldUser['op-lm:' + id];
  const lmOpen = lmShow && !!opLmOpen[id];
  if (lmShow) {
    const runs = ['ready', 'busy', 'loading'].includes(p.state), back = !runs && (opPowLast[id] || []).length > 0;          // (Start only brings back what Shut down unloaded: a first model is loaded from Show)
    btn = opPowerBtns(id, 'llamacpp', runs ? 'running' : back ? 'stopped' : '') +
      '<button class="ghost" onclick="opLmToggle(\'' + jsq(id) + '\')">' + (lmOpen ? 'Hide' : 'Show') + '</button>';
    extra = opLmSummary(p, r);
  }
  if (p.id === 'ollama' && p.running && !opDlOpen[id]) btn += '<button class="ghost" onclick="opDlToggle(\'' + jsq(id) + '\')">Add a model</button>';
  if (p.id === 'llamacpp' && opEngUpdating[id]) { dot = 'warn'; btn = ''; extra = 'Updating\u2026'; }
  else if (p.id === 'llamacpp' && opUnBusy[opUnKey(id, 'llamacpp')]) { dot = 'warn'; btn = ''; extra = 'Uninstalling'; }
  else if (p.id === 'llamacpp' && (p.engine || {}).removable && !(p.downloads || []).some(d => d.state === 'running')) btn += '<button class="ghost lc-del" onclick="opAskUninstall(\'' + jsq(id) + '\', \'llamacpp\')">Uninstall</button>';
  const name = p.id === 'llamacpp' ? 'Model engine (llama.cpp)' : esc(p.name);
  let h = '<div class="op-prog"' + (p.id === 'llamacpp' ? ' id="' + opEngRowId(id) + '"' : '') + '>' + opDot(dot, p.state) + '<b>' + name + ver + '</b>' + (extra ? ' <span class="lm-muted' + (lmShow ? ' op-sum" title="' + esc(extra) : '') + '">' + esc(extra) + '</span>' : '') +
    '<span class="op-grow"></span>' + btn;
  if (blocked) h += opErrLine(opLead('LM Studio tool missing', opThen(p.notes[0], 'Check **Help** to fix this on that device.')), 'op-note');
  if (p.stop_note) h += opErrLine("Couldn't stop program · Restart the other device to stop it.", 'op-note');
  if (p.error && p.state === 'error') h += opErrLine(opLead('Program error', p.error), 'op-note');
  if (p.id === 'llamacpp' && opUnRefused[id]) {
    const users = opEngUsers(r);
    if (users.length) h += mpWarn(OP_ENG_USED(users[0], opName(r)), { cls: 'lm-warn op-note' });
    else delete opUnRefused[id];                                    // (nothing uses it any more: the line goes, the next Uninstall asks as usual)
  }
  h += '</div>';
  if (lmOpen) h += opLmBlock(r, p);
  else if (lmShow && r.online === true && p.installed) {        // closed: the newer-engine line and its button still show here (asked once per build, never automatic)
    if (!opEng[id] || opEng[id].installed !== !!p.installed || opEng[id].at !== (p.version || '')) opEngLoad(id, !!p.installed, p.version);
    h += lmEngineUpdateInline(opLmState(r, p));
  }
  if (lmShow) return h;                                        // its models, downloads and copies are drawn inside the screens above
  (p.models || []).forEach(m => { h += opModelRow(r, p, m); });
  if (p.id === 'llamacpp') {
    ((r && r.sends) || []).forEach(j => {                       // a copy that has started but isn't in the report yet, or that hit a problem
      const inReport = (p.downloads || []).some(d => d.source === 'gaming-pc' && d.model === j.model);
      if (!inReport && (j.state === 'sending' || j.state === 'paused'))
        h += opCopyRow(r, p, { model: j.name || j.model, done: j.done, total: j.total, percent: j.percent, speed_bps: j.speed_bps });
      else if (j.state === 'error') h += '<div class="op-m">' + opErrLine(opFrame("Copy didn't finish", "Couldn't finish copying `" + (j.name || j.model) + '`: ', j.message)) + '</div>';
    });
  }
  (p.downloads || []).forEach(d => {
    if (d.state === 'running') h += opDownloadRow(r, p, d);
    else if (d.state === 'error' && !opDlHide[id + '|' + d.model]) {
      const line = p.id === 'ollama' ? opOllamaWords(d.error, d.model, opName(r), p.version)       // Ollama's own words never reach the screen
        : opFrame("Download didn't finish", "Couldn't finish `" + d.model + '`: ', d.error);
      h += '<div class="op-m op-dl-err">' + opErrLine(line) + '</div>';
    }
  });
  if (p.id === 'ollama' && p.running && opDlOpen[id]) {
    const typed = opOllamaClean(opDlText[id]), q = jsq(id);
    h += '<div class="op-dl"><input type="text" id="opDl_' + esc(id) + '" list="opDlList_' + esc(id) + '" autocomplete="off" placeholder="Type the Ollama model name, like gemma:2b" value="' + esc(opDlText[id] || '') + '" ' +
      'oninput="opDlInput(\'' + q + '\', this.value)" onkeydown="if(event.key===\'Enter\')opOllamaGet(\'' + q + '\')"><datalist id="opDlList_' + esc(id) + '">' + opOllamaList(id) + '</datalist>' +
      '<button class="primary" id="opDlGo_' + esc(id) + '" onclick="opOllamaGet(\'' + q + '\')">' + (opOllamaHas(p, typed) ? 'Already installed' : 'Download') + '</button><button class="ghost" onclick="opDlToggle(\'' + q + '\')">Close</button>' +
      '<span class="lm-muted" id="opDlNote_' + esc(id) + '" style="flex-basis:100%">' + (typed && typed !== (opDlText[id] || '').trim() ? 'Using ' + esc(typed) : '') + '</span></div>';
  }
  return h;
}
function opCourierBody(r) {
  const rep = r.report;
  if (!rep) {
    const lk = r.lastKnownVoice;          // what the device last said about its voice: shown muted, with no buttons, until it answers (never a default voice)
    return lk && lk.name ? '<div class="op-prog">' + opDot('idle', '') + '<b>' + esc(lk.name) + '</b> <span class="lm-muted">last known</span></div><div class="lm-muted op-ro">Waiting for ' + esc(opName(r)) + '</div>'
                         : '<div class="lm-muted op-ro">Checking ' + esc(opName(r)) + '…</div>';
  }
  let h = opSteps(['If the device has no models, press Show on Model engine (llama.cpp) to download one (or press Add it here… to use an existing file).',
    'Pick a model and press Download (or press Copy if it is faster from this device).', 'When it finishes, press Start.',
    'Click Copy to grab the model name, then paste it into SkyrimNet.', 'Press Stop to free up memory.']);
  const mem = opMemView(r);          // before the first answer only a lone card's pill is known to give way
  h += opStats(rep, mem ? (mem.d ? mem.card : (rep.gpus || []).length === 1 ? 0 : -1) : -1);
  if (mem) h += '<div class="op-mem" id="' + esc(opMemId(r.id)) + '">' + opMemInner(r, mem) + '</div>';
  rep.programs.forEach(p => { h += opProgramBlock(r, p); });
  if (typeof vcPcRow === 'function') h += vcPcRow(r);               // Higgs voice, one more program on the card (voice_ui.py)
  if (typeof dcPcRow === 'function') h += dcPcRow(r);               // the local decision model, another one (decision_ui.py)
  if (typeof ccPcRow === 'function') h += ccPcRow(r);               // Claude with the player's own subscription, one more (claude_ui.py)
  if (typeof cpPcRow === 'function') h += cpPcRow(r);               // and Copilot, the same kind of row (copilot_ui.py)
  const st = rep.settings || {};
  h += '<div class="op-set"><div class="op-line">' + (st.models_folder ? '<span class="op-models">Models are saved in <code>' + esc(st.models_folder) + '</code> <button class="ghost" onclick="opFolderOpen(\'' + jsq(r.id) + '\', \'\')">Change…</button></span>' : '') + '<label><input type="checkbox"' + (st.keep_awake ? ' checked' : '') + ' onchange="opCSet(\'' + jsq(r.id) + '\', \'keep_awake\', this.checked)">Keep this device awake</label>';
  if (st.start_with_windows_supported) h += '<label><input type="checkbox"' + (st.start_with_windows ? ' checked' : '') + ' onchange="opCSet(\'' + jsq(r.id) + '\', \'start_with_windows\', this.checked)">Start with Windows</label>';
  h += '</div><div class="op-line">';
  if (opCodeAsk === r.id) {
    const q = (opState && opState.newCodeConfirm) || { question: '', cancel: 'Cancel', confirm: 'Make new code' };
    h += '<span class="op-confirm">' + esc(q.question) + '</span><span class="op-btns"><button class="ghost" onclick="opAskNewCode(null)">' + esc(q.cancel) + '</button>' +
      '<button onclick="opCNewCode(\'' + jsq(r.id) + '\', \'' + jsq(opName(r)) + '\')">' + esc(q.confirm) + '</button></span>';
  } else h += '<button class="ghost" onclick="opToggleSetCode(\'' + jsq(r.id) + '\')">Change pairing code…</button>' +
    '<button class="ghost" onclick="opToggleNets(\'' + jsq(r.id) + '\', ' + esc(JSON.stringify(st.private_networks || [])) + ')">Other VPN or Tailscale networks…</button>' +
    (opHiddenCount(r) ? '<button class="ghost" onclick="opShowHiddenToggle(\'' + jsq(r.id) + '\')">' + (opShowHidden[r.id] ? 'Hide them again' : 'Show hidden programs') + '</button>' : '') +
    '<button class="ghost" onclick="opOpenLog(\'' + jsq(r.id) + '\')">Log</button>';
  if (st.keep_awake && st.keep_awake_active === false) h += opErrLine("Couldn't keep device awake · Check Windows power settings on this device.", '', { tag: 'span', attrs: 'style="margin:0"' });
  h += '</div></div>';
  if (opCodeOpen[r.id]) h += opCodeForm(r, true);
  if (opNetOpen[r.id]) h += opNetForm(r, st);
  return h;
}
function opReadOnlyBody(r) {
  let h = opSteps(['Press the link to jump to Add a device.', 'Follow the Add a device steps on that device.', 'Remove this old entry after the new one is paired.']);
  const jump = '<span class="lm-link" onclick="opGoAdd()">Jump to Add a device</span>';
  if (r.kind === 'multiproxy') h += mpWarn('Old version on ' + opName(r) + ' · Install MultiProxy Courier on `' + opName(r) + '` to manage it from here.', { cls: 'op-ro', after: jump });
  else h += '<div class="lm-muted op-ro">Added by address · Install MultiProxy Courier on ' + esc(opName(r)) + ' to manage it from here. ' + jump + '</div>';          // (a plain status, not a warning)
  if (!r.models.length) return h + '<div class="lm-muted op-ro">No models listed.</div>';
  r.models.forEach(m => {
    const dot = (m.state === 'running' || m.state === 'starting') ? 'on' : 'idle';
    h += '<div class="op-m"><div style="min-width:0"><div class="lm-name">' + opDot(dot, m.state === 'stopped' ? 'Stopped' : 'Ready') + '<code>' + esc(m.modelName) + '</code>' +
      (m.vision ? '<span class="lm-ic" title="Sees pictures">👁</span>' : '') + '</div></div>' +
      '<div class="op-btns"><button class="copy" onclick="opCopy(this, \'' + jsq(m.modelName) + '\')">Copy</button></div></div>';
  });
  return h;
}
// ---- Update Courier (the signed Courier update the main device carries; courier_update_sender.py) ------------------------------------------------
// One shared picture of "which device is behind and how its update is going" for the Other devices tab and the places that say a Courier is too old (the Decisions and
// Voice rows). It comes with the Other devices state, or from /config/other-pcs/courier/update when another tab needs it; a timer runs only while an update is under way.
let ucInfo = null, ucTimer = null, ucLoading = false, ucAt = 0, ucSeq = 0;          // (ucSeq: counts each new picture of the updates, so a click is only settled by news that came after it)
const ucErr = {};             // per device: the sentence the server gave when a start was refused
// Pressed and not yet showing as begun: the button stays put, reads "Updating..." and is off, until the device's status takes over (2026-12-03: it used to vanish at once, then
// nothing showed for 10 to 20 seconds). Per device { at: when pressed, seq: the picture the start was answered in, label: the word the button had }.
const ucPend = {};
let ucAllPend = null;          // the same for Update all
const UC_PEND_MS = 30000;      // a press that never shows up as begun lets go after this (the button comes back)
const UC_BUSY_WORD = 'Updating...';
function ucAdopt(s) {
  ucSeq++; ucAt = Date.now();
  const devs = {};
  (s.servers || []).forEach(r => { if (r.kind === 'courier') devs[r.id] = { name: opName(r), build: r.courierBuild == null ? null : r.courierBuild, canUpdate: !!r.canUpdate, online: r.online, job: r.update || null }; });
  const cu = s.courierUpdate || {};
  ucInfo = { package: cu.package || { ok: false, build: null }, devices: devs, eligible: cu.eligible || [], allRunning: !!cu.allRunning, need: cu.need == null ? null : cu.need, testBuild: !!cu.testBuild };
}
function ucActive() {
  if (Object.keys(ucPend).length || ucAllPend) return true;          // (a press waiting to show as begun: keep asking)
  return !!ucInfo && (ucInfo.allRunning || Object.values(ucInfo.devices).some(d => d.job && (d.job.state === 'sending' || d.job.state === 'installing' || d.job.state === 'busy')));          // (busy: it waits for the device to be free and updates then, so the row follows it)
}
function ucPkgBuild() { return ucInfo && ucInfo.package && ucInfo.package.ok ? ucInfo.package.build : null; }
function ucDev(id) { return (ucInfo && ucInfo.devices && ucInfo.devices[id]) || null; }
// An update is only ever on offer to a device that is ONLINE and said it is behind (an offline device may have been updated since: we cannot know).
function ucBehind(d) { const b = ucPkgBuild(); return b !== null && !!d && d.online === true && (d.build == null || d.build < b); }
// An offline device whose last reported build is older than the one on offer: a quiet note, never an offer.
function ucLastSeenOld(d) { const b = ucPkgBuild(); return b !== null && !!d && d.online === false && d.build != null && d.build < b; }
function ucPaneShown(id) { const el = document.getElementById(id); return !!el && el.style.display !== 'none'; }
async function ucLoad() {
  if (ucLoading) return;
  ucLoading = true;
  try {
    const r = await fetch('/config/other-pcs/courier/update');
    if (r.ok === false) throw new Error('no answer');          // (an error answer is a failed check, never the picture)
    ucInfo = await r.json(); ucSeq++;
  } catch (e) { /* the page keeps what it had */ }
  ucAt = Date.now();          // (answered or failed: the redraw below must not ask again at once)
  ucLoading = false;
  ucRedraw();
  ucSchedule();
}
function ucRedraw() {
  ucFixPaint();
  if (ucPaneShown('paneOther') && typeof opRender === 'function') opRender();
  if (ucPaneShown('paneDecisions') && typeof dcRender === 'function') dcRender();
  if (ucPaneShown('paneVoice') && typeof vcRender === 'function') vcRender();
  if (ucPaneShown('paneOverview') && typeof ovRepaintSoft === 'function') ovRepaintSoft();
}
function ucSchedule() {
  clearTimeout(ucTimer);
  if (!ucActive() || ucPaneShown('paneOther')) return;           // (the Other devices tab already refreshes itself, faster while an update runs)
  ucTimer = setTimeout(() => { if (!document.hidden) ucLoad(); else ucSchedule(); }, 1500);
}
const UC_RETRY_MS = 5000;          // a drawing that wants the news asks again only this long after the last try (a button asks at once, through ucLoad)
function ucEnsure() { if (!ucInfo && !ucLoading && Date.now() - ucAt > UC_RETRY_MS) ucLoad(); }
function ucWhy(id, code, name) {          // the whole line for a failed update: a short lead-in, then the details (`values` are chips)
  const b = (ucDev(id) || {}).build, n = '`' + name + '`';
  const m = {
    bad_signature: "Update file not trusted · Update stopped because the update file isn't trusted.",
    bad_package: 'Update file damaged · Update stopped because the update file is damaged.',
    not_newer: 'Already up to date · ' + n + ' is already on the newest version.',
    no_space: 'Not enough disk space · Update failed: not enough free space on ' + n + '.',
    runtime_changed: 'Manual update needed · ' + n + ' needs to be updated on that device this time.',
    rolled_back: 'Update rolled back · ' + n + " didn't answer after updating and was restored to " + (b == null ? 'the old version' : '`1.' + b + '`') + '.',
    no_package: "No update file found · There isn't an update file here.",
    update_failed: "Update didn't go through · The update couldn't be completed."
  };
  return m[code] || m.update_failed;
}
// The whole failure line for a job (plain words with a lead-in, drawn by mpWarn): a device that never came back says so in its own words.
function ucFailText(id, job, name) {
  if (job.code === 'unreachable') return name + " didn't come back · Didn't reconnect after updating. Check that `" + name + '` is on and Courier is running.';
  return ucWhy(id, job.code, name);
}
function ucOldText(d) {
  return 'Manual update needed · ' + (d.build == null ? 'This Courier' : '`1.' + d.build + '`') + ' is too old to update from here. Update it on that device once.';
}
// A failure line that is a plain status, not a warning (Gemini, 2026-12-04): "already up to date".
function ucIsStatus(job) { return !!job && job.code === 'not_newer'; }
async function ucStart(id, anyway) {
  delete ucErr[id];
  const held = !anyway;          // (Update anyway sits on the busy line, whose own words already say what happens)
  const was = (ucDev(id) || {}).job;
  if (held) { ucPend[id] = { at: Date.now(), seq: Infinity, label: was && was.state === 'failed' ? 'Try again' : 'Update Courier' }; ucRedraw(); }          // the button says Updating... right away
  try { await lmPost('/config/other-pcs/courier/update', { id, anyway: !!anyway }); if (ucPend[id]) ucPend[id].seq = ucSeq; }
  catch (e) { ucErr[id] = e.message; delete ucPend[id]; }          // refused: the button comes back with the reason, as before
  if (ucPaneShown('paneOther') && typeof opRefresh === 'function') { await opRefresh(false); opSchedule(); } else await ucLoad();     // (the tab's own timer, now faster)
  ucSchedule();
}
async function ucAll() {
  ucAllPend = { at: Date.now(), seq: Infinity }; ucRedraw();
  try { await lmPost('/config/other-pcs/courier/update/all', {}); if (ucAllPend) ucAllPend.seq = ucSeq; }
  catch (e) { ucAllPend = null; if (typeof opShowError === 'function') { opErrOwner = { kind: 'courier', id: '*' }; opShowError(e.message); } }
  if (ucPaneShown('paneOther') && typeof opRefresh === 'function') { await opRefresh(false); opSchedule(); } else await ucLoad();
  ucSchedule();
}
// Does this device's button still read "Updating..."? From the press until the update shows as begun on the page: while it is sent (no other status says so yet), and while
// it installs until the device's Status says "Updating Courier" (`statusShows`: the Overview passes its row's own word; elsewhere unknown). Busy, a failure, a refusal, or
// the update gone (done or cancelled) let go at once; a press that never shows up lets go after UC_PEND_MS.
function ucHeld(id, job, statusShows) {
  const p = ucPend[id], st = job && job.state;
  if (st === 'sending') return true;
  if (st === 'installing') { if (statusShows === false) return true; delete ucPend[id]; return false; }
  if (!p) return false;
  const news = ucSeq > p.seq;          // (a picture from before the start was answered may still show an old failure: only newer news settles it; no update at all then means it already ended)
  if (news || ucErr[id] || Date.now() - p.at > UC_PEND_MS) { delete ucPend[id]; return false; }
  return true;
}
function ucHeldLabel(id) { return (ucPend[id] && ucPend[id].label) || 'Update Courier'; }          // (the word it had, so its width is kept)
// The button, off, in the same place and size, while it is held.
function ucBusyBtn(label, cls) {
  return '<button class="' + (cls ? cls + ' ' : '') + 'uc-btn" data-alt="' + esc(label) + '" disabled><span>' + UC_BUSY_WORD + '</span></button>';
}
// Update all (shown from two devices behind): it reads "Updating..." from the press until the run shows as begun (then it goes, as before, and each device's own row takes over).
function ucAllBtn(n) {
  const a = ucAllPend;
  if (a && ((ucSeq > a.seq) || Date.now() - a.at > UC_PEND_MS)) ucAllPend = null;          // (news after the press: running, or already over)
  const label = 'Update all (' + n + ')';
  if (ucAllPend) return ucBusyBtn(label, 'primary');
  return n >= 2 ? '<button class="primary uc-btn" data-alt="' + UC_BUSY_WORD + '" onclick="ucAll()"><span>' + esc(label) + '</span></button>' : '';
}
async function ucCancel(id) {
  try { await lmPost('/config/other-pcs/courier/update/cancel', { id }); } catch (e) { /* it finished first */ }
  if (typeof opRefresh === 'function') await opRefresh(false);
}
const UC_BUSY_WAIT = name => 'Device busy, waiting · ' + name + " is busy and will update as soon as it's free.";          // (a plain status: MultiProxy asks it again every few seconds and updates it then, no second click)
const UC_ANYWAY_HELP = 'Update anyway stops what the device is doing. A model download can be started again later, and a voice line is made again.';
function ucBtn(id, label, anyway, cls) {
  return '<button class="' + (cls ? cls + ' ' : '') + 'uc-btn" data-alt="' + UC_BUSY_WORD + '"' + (anyway ? ' title="' + esc(UC_ANYWAY_HELP) + '"' : '') + ' onclick="event.stopPropagation(); ucStart(\'' + jsq(id) + '\'' + (anyway ? ', true' : '') + ')"><span>' + esc(label) + '</span></button>';
}
// The whole line under a device's name on the Other devices tab (empty when there is nothing to say: no "up to date" line).
function ucRow(r) {
  if (r.kind !== 'courier') return '';
  const d = ucDev(r.id), pkg = ucPkgBuild();
  if (!d) return '';
  const name = opName(r), job = d.job, id = r.id;
  const rs = ucRestartWords(d.restart);
  if (job && (job.state === 'sending' || job.state === 'installing')) {
    const sending = job.state === 'sending';
    return '<div class="uc-line"><span class="uc-note">Updating to 1.' + job.to + (rs ? ' · ' + esc(rs) : '') + '</span><div class="lm-bar' + (sending ? '' : ' uc-indet') + '"><i' + (sending ? ' style="width:' + job.percent + '%"' : '') + '></i></div>' +
      (sending ? '<button onclick="event.stopPropagation(); ucCancel(\'' + jsq(id) + '\')">Cancel</button>' : '') + '</div>';
  }
  if (rs && d.restart.phase === 'restarting') return '<div class="uc-line"><span class="uc-note">Updated · ' + esc(rs) + '</span><div class="lm-bar uc-indet"><i></i></div></div>';          // (the same line and bar until they run: then it goes, as the update line always did)
  if (ucHeld(id, job)) return '<div class="uc-line"><span class="uc-note uc-r">1.' + pkg + ' available</span>' + ucBusyBtn(ucHeldLabel(id), 'primary') + '</div>';          // pressed, not begun yet: the same line, the button off
  if (job && job.state === 'busy') {
    return '<div class="uc-line"><span class="uc-note uc-r">' + esc(UC_BUSY_WAIT(name)) + '</span>' + ucBtn(id, 'Update anyway', true) + '</div>';
  }
  const upToDate = r.online === true && d.reported !== false && !ucBehind(d) && !ucLastSeenOld(d);          // answering and not behind: an old failure or refusal no longer applies
  if (upToDate) delete ucErr[id];
  const failed = job && job.state === 'failed' && !upToDate;
  const failLine = failed ? (ucIsStatus(job) ? '<div class="lm-muted uc-fail">' + esc(mpWarnPlain(ucFailText(id, job, name))) + '</div>' : mpWarn(ucFailText(id, job, name), { cls: 'vc-warn uc-fail' }))
    : (ucErr[id] && !upToDate ? mpWarn(opLead("Couldn't start update", ucErr[id]), { cls: 'vc-warn uc-fail' }) : '');
  if (ucLastSeenOld(d)) return '<div class="uc-line"><span class="uc-note">Last seen on 1.' + d.build + '</span>' + failLine + '</div>';
  if (!ucBehind(d)) return failLine ? '<div class="uc-line">' + failLine + '</div>' : '';
  if (r.online !== true || d.reported === false) return '';          // (a device that has not sent its report yet: nothing to say, never "too old")
  if (!d.canUpdate) return '<div class="uc-line">' + mpWarn(ucOldText(d), { tag: 'span', cls: 'uc-note' }) + '</div>';
  return '<div class="uc-line"><span class="uc-note uc-r">1.' + pkg + ' available</span>' + failLine + ucBtn(id, failed ? 'Try again' : 'Update Courier', false, 'primary') + '</div>';
}
// What starts again after a device's Courier update (the same words as courier_restarts.note_text): "voice and decisions restart after", then "voice and decisions restarting".
function ucRestartWords(r) {
  if (!r || !r.words) return '';
  return r.phase === 'before' ? r.words + (r.many ? ' restart after' : ' restarts after') : r.words + ' restarting';
}
// For the Decisions and Voice rows: the same help in a few words (text) and the button, so a row that says a Courier is too old can fix it.
// `statusShows`: whether the device's own Status already says "Updating Courier" (the Overview knows; elsewhere leave it out).
function ucInline(id, name, statusShows, label) {          // (`label`: the plain update button's own words; the Overview's row puts the version on it)
  ucEnsure();
  const d = ucDev(id), pkg = ucPkgBuild();
  if (!d || pkg === null || !ucBehind(d) || d.online !== true || d.reported === false) { delete ucPend[id]; return { text: '', btn: '' }; }
  const job = d.job;
  if (ucHeld(id, job, statusShows)) return { text: '', btn: ucBusyBtn(ucHeldLabel(id), 'primary') };          // pressed, not begun on the page yet: the button stays, off
  if (job && (job.state === 'sending' || job.state === 'installing')) return { text: 'Updating to 1.' + job.to, btn: '' };
  if (job && job.state === 'busy') return { text: esc(UC_BUSY_WAIT(name)), btn: ucBtn(id, 'Update anyway', true), notice: true };
  const failed = job && job.state === 'failed';
  const text = esc(mpWarnPlain(failed ? ucFailText(id, job, name) : (ucErr[id] ? opLead("Couldn't start update", ucErr[id]) : '')));          // (plain words here: the other tabs draw them in their own line)
  if (!d.canUpdate) return { text: esc(mpWarnPlain(ucOldText(d))), btn: '', notice: true };
  return { text, btn: ucBtn(id, failed ? 'Try again' : (label || 'Update Courier'), false, 'primary'), notice: !!text };
}
// The Overview's line under a device (the same words and the same button as above; empty when the device is up to date): "1.8 available" right beside Update Courier.
// It comes in two parts so a notice is never squashed: `cell` is the short thing for the narrow action cell ("1.8 available" or "Updating to 1.8", and the button); `notice` is any sentence (a failure, busy, too old, a refusal), drawn full width in its own row under the machine in the page's one amber warning line.
// 2026-12-05 ("The Machines row makes room for its update warning"): no separate "1.42 available" note on the Overview any more; the version is on the button, Update Courier 1.42.
function ucOverviewParts(id, name, statusShows) {
  const u = ucInline(id, name, statusShows, ucOvBtnLabel(ucPkgBuild()));
  if (!u.text && !u.btn) return { cell: '', notice: '' };
  if (u.notice) return { cell: u.btn ? '<div class="uc-line">' + u.btn + '</div>' : '', notice: '<div class="vc-warn uc-fail">' + opDot('warn') + '<span>' + u.text + '</span></div>', warn: u.text };          // (`warn`: the sentence alone, already made safe, for the Overview's device line)
  return { cell: '<div class="uc-line">' + (u.text ? '<span class="uc-note' + (u.btn ? ' uc-r' : '') + '">' + u.text + '</span>' : '') + u.btn + '</div>', notice: '' };          // (a note only while it updates: "Updating to 1.42")
}
function ucOvBtnLabel(build) { return 'Update Courier 1.' + build; }        // the Overview row's button (the Other devices tab keeps plain Update Courier beside its own note)
function ucOverviewLine(id, name) { const p = ucOverviewParts(id, name); return p.cell + p.notice; }
// How many devices are behind and can take the update right now (Update all shows from two).
function ucBehindCount() { return ucInfo && !ucInfo.allRunning ? (ucInfo.eligible || []).length : 0; }

// ---- The link on a "needs an update" line (mpWarn adds it, steps_ui.py): it goes to what fixes that device ------------------------------------------
// "update": Update Courier is there for it (or its update is under way). "download": only the Courier download can. "": neither would help (already on this MultiProxy's
// Courier or newer, not answering, or a test build, whose Courier is newer than the public download).
const UC_FIX_WORDS = { update: 'Jump to Update Courier', download: 'Jump to Courier download' };
function ucFixKind(d) {
  if (!ucInfo || !d) return '';
  const pkg = ucPkgBuild(), need = ucInfo.need == null ? null : ucInfo.need;
  if (d.job && (d.job.state === 'sending' || d.job.state === 'installing' || d.job.state === 'busy')) return 'update';
  if (ucBehind(d) && d.canUpdate && d.reported !== false && (need === null || pkg >= need)) return 'update';
  if (d.online !== true || d.reported === false) return '';
  if (need !== null && d.build != null && d.build >= need) return '';
  return ucInfo.testBuild && d.canUpdate ? '' : 'download';
}
// Which device a line is about: the one given, else the one it names, else the only one there is.
function ucFixDevice(id, text) {
  const devs = (ucInfo && ucInfo.devices) || {}, ids = Object.keys(devs);
  if (id && devs[id]) return id;
  const said = String(text || '').toLowerCase();
  const named = ids.filter(k => [devs[k].name, k].some(n => n && (said.indexOf('`' + String(n).toLowerCase() + '`') >= 0 || said.indexOf(String(n).toLowerCase() + "'s courier") >= 0)));
  return named.length === 1 ? named[0] : (ids.length === 1 ? ids[0] : '');
}
function ucFixInner(id, text) {
  const k = ucFixDevice(id, text), kind = k ? ucFixKind(ucInfo.devices[k]) : '';
  if (!kind) return '';
  return '<a class="lm-link" role="button" tabindex="0" onclick="event.stopPropagation(); ucGoFix(\'' + jsq(k) + '\')" onkeydown="if (event.key === \'Enter\' || event.key === \' \') { event.preventDefault(); this.click(); }">' + UC_FIX_WORDS[kind] + '</a>';
}
// The slot inside the warning line. It is filled now from what is known and again whenever newer news arrives, so a line drawn before the news still gets its link.
function ucFixAfter(text, id) {
  if (!ucLoading && Date.now() - ucAt > UC_RETRY_MS) ucLoad();
  return '<span class="uc-fix" data-uc-id="' + esc(id || '') + '" data-uc-text="' + esc(text) + '">' + ucFixInner(id, text) + '</span>';
}
function ucFixPaint() {
  if (!document.querySelectorAll) return;
  document.querySelectorAll('.uc-fix').forEach(el => { const h = ucFixInner(el.getAttribute('data-uc-id'), el.getAttribute('data-uc-text')); if (el.innerHTML !== h) el.innerHTML = h; });
}
function ucScrollTo(selector, tries, then) {          // (the tab may still be drawing)
  const el = document.querySelector(selector);
  if (el && el.offsetParent !== null) { el.scrollIntoView({ behavior: 'smooth', block: 'center' }); if (then) then(); }
  else if (tries > 0) setTimeout(() => ucScrollTo(selector, tries - 1, then), 100);
}
// The Overview keeps Update Courier in the row's updates pop-up (overview_ui.py): open it once the scroll has settled, so the button is on screen.
function ucOpenUpdates(id) {
  setTimeout(() => { if (typeof ovUpToggle === 'function' && ovUpOpen !== String(id)) ovUpToggle(String(id), ovUpAnchor(String(id))); }, 600);
}
function ucGoFix(id) {
  const kind = ucFixKind(ucDev(id));
  if (kind === 'update') {          // the device's row on the Overview, where its Update Courier button is
    showMainTab('overview');
    ucScrollTo('#ovMachinesCard tr[data-pc="' + String(id).replace(/["\\]/g, '\\$&') + '"]', 50, () => ucOpenUpdates(id));
  } else if (kind === 'download') {
    opOpen.code = true;
    showMainTab('other');
    if (opState) opRender();
    ucScrollTo('#opCourierDl', 50);
  }
}

// The services running (or ready) on a device, for the stacked-layers count in its header: a stopped or not installed one is not counted.
function opRunningOn(r) {
  const rep = r.report;
  if (!rep || r.kind !== 'courier') return [];
  const out = [];
  (rep.programs || []).forEach(p => {
    const on = p.installed !== false && !!p.state && p.state !== 'stopped' && p.state !== 'error';          // (running, never only installed: llama.cpp runs while it holds a model)
    if (on) out.push(p.id === 'llamacpp' ? 'Model engine (llama.cpp)' : p.name);
  });
  if (rep.voice && rep.voice.installed && rep.voice.state === 'ready') out.push(typeof vcPcVoiceName === 'function' ? vcPcVoiceName(rep.voice) : 'Voice');
  if (rep.decisions && rep.decisions.state === 'ready') out.push('Local decision model');
  if (rep.claude && rep.claude.state === 'ready') out.push('Claude');
  if (rep.copilot && rep.copilot.state === 'ready') out.push('Copilot');
  return out;
}
function opLayersPill(r) {          // (the one shared popover: layers_pop_ui.py)
  const items = opRunningOn(r);
  return lpLayers('Running on ' + opName(r) + ' (' + items.length + ')', items);
}
function opServerRow(r) {
  const llp = r.kind === 'courier' && r.online === true ? ((r.report || {}).programs || []).find(x => x.id === 'llamacpp') : null;
  if (llp && llp.installed) opEngEnsure(r.id, true, llp.version);          // (asked without opening the card)
  const updWords = opUpdateWords(r);
  if (opPcOpen[r.id] === undefined && mpFoldUser['op-pc:' + r.id] !== undefined) opPcOpen[r.id] = mpFoldUser['op-pc:' + r.id];
  if (updWords && !opAutoDone[r.id]) {          // the first time an update is waiting: the card opens by itself, once, unless the person has already opened or closed a card
    opAutoDone[r.id] = true;
    if (!opTouched && opPcOpen[r.id] === undefined) opPcOpen[r.id] = true;
  }
  const open = !!opPcOpen[r.id];
  const updating = !!(r.update && (r.update.state === 'sending' || r.update.state === 'installing'));      // a restart is expected: no "not answering" while it runs
  const online = r.online !== false || updating;
  const needsCode = !online && !!r.codeChanged;       // it answers, only its code changed: amber, not offline
  const rep = r.report;
  let right;
  if (r.kind === 'courier' && rep && (rep.gpus || []).length) right = opCardText(rep);
  else right = r.models.length + (r.models.length === 1 ? ' model' : ' models');
  if (r.kind === 'courier' && r.courierBuild != null) right += ' · Courier 1.' + r.courierBuild;
  let h = '<div class="op-server"><div class="op-head' + (online || needsCode ? '' : ' op-off') + '" onclick="opTogglePc(\'' + jsq(r.id) + '\')">' +
    '<span class="op-arrow">' + (open ? '▼' : '▶') + '</span><span class="lm-name">' + (needsCode ? opDot(r.unused ? 'idle' : 'warn', 'Needs pairing code') : opDot(online ? 'on' : r.unused ? 'idle' : 'off', online ? 'Online' : 'Offline')) + esc(opName(r)) + '</span>' +
    (r.kind !== 'courier' && r.program ? '<span class="op-app" title="' + esc(opProgramTip(r)) + '">' + esc(r.program) + '</span>' : '') +          // (an address-added device has no Courier: the app it runs is all there is to say)
    opLayersPill(r) +
    (updWords ? (updWords === 'Courier needs manual update' ? mpWarn(updWords, { tag: 'span', cls: 'lm-warn op-upd', attrs: 'onclick="event.stopPropagation(); opOpenAt(\'' + jsq(r.id) + '\')"' })
      : '<span class="lm-muted op-upd" onclick="event.stopPropagation(); opOpenAt(\'' + jsq(r.id) + '\')">' + esc(updWords) + '</span>') : '') +          // (an update on offer is a plain status; only a manual update is a warning)
    '<span class="op-grow"></span><span class="lm-muted">' + esc(right) + '</span>' +
    '<button class="ghost lc-del" onclick="event.stopPropagation(); opRemove(\'' + jsq(r.id) + '\', \'' + jsq(opName(r)) + '\')">Remove</button></div>';
  if (r.problem) {
    const pw = opLead('Device needs a look', opThen(r.problem.message, 'Try restarting it on that device.'));
    h += mpWarn(pw, { cls: 'op-problem', title: mpWarnPlain(pw) + (r.problem.agoSeconds == null ? '' : ' (' + opAgo(r.problem.agoSeconds) + ')') });
  }
  h += ucRow(r);
  if (r.courierOlder && online && ucPkgBuild() === null) h += mpWarn('Courier needs update · Courier on `' + opName(r) + '` needs an update.', { cls: 'vc-warn', device: r.id });
  if (r.coveredBy) h += '<div class="lm-muted op-covered">Covered by ' + esc(r.coveredBy) + ' until it\'s back</div>';
  if (open) {
    h += '<div class="op-body">';
    if (needsCode) h += mpWarn('Pairing code changed · Type the new pairing code shown in this device\'s Courier window.', { cls: 'vc-warn' }) + opCodeForm(r);
    else if (r.online === false && !updating) h += opErrLine('Can\'t reach device · Make sure it\'s on, on your home network or VPN, and running MultiProxy Courier.');
    else if (!updating) h += r.kind === 'courier' ? opCourierBody(r) : opReadOnlyBody(r);
    h += '</div>';
  }
  return h + '</div>';
}

// An update that was started from this page ends when the device reports the wanted build (or, with none named, a different one), or after twenty minutes; the red line at the top
// that came from Update engine / Update Courier goes with it. Rule: a message never outlives the thing it was about.
function opSweepUpdates(s) {
  for (const id of Object.keys(opEngUpdating)) {
    const r = (s.servers || []).find(x => x.id === id), p = r && ((r.report || {}).programs || []).find(x => x.id === 'llamacpp');
    const u = opEngUpdating[id], v = p && p.version ? p.version : '';
    const done = !r || (v && (u.want ? lmBuildNumber(v) >= lmBuildNumber(u.want) : v !== u.from)) || Date.now() - u.since > 20 * 60 * 1000;
    if (done) { delete opEngUpdating[id]; delete opEngNote[id]; delete opEngFail[id]; if (opErrOwner && opErrOwner.kind === 'engine' && opErrOwner.id === id) { opErrOwner = null; opClearError(); } }
  }
  if (opErrOwner && opErrOwner.kind === 'engine') {
    const r = (s.servers || []).find(x => x.id === opErrOwner.id), p = r && ((r.report || {}).programs || []).find(x => x.id === 'llamacpp');
    if (!r || (p && p.version && opErrOwner.want && lmBuildNumber(p.version) >= lmBuildNumber(opErrOwner.want))) { opErrOwner = null; opClearError(); }
  }
  if (opErrOwner && opErrOwner.kind === 'courier' && !(ucInfo && (ucInfo.eligible || []).length)) { opErrOwner = null; opClearError(); }
}
function opRender() {
  const s = opState;
  if (!s) return;
  opSweepUpdates(s);
  const ae = document.activeElement;
  if (ae && ae.closest && ae.closest('#opBody') && (ae.tagName === 'INPUT') && ae.type !== 'checkbox') return;   // don't rebuild under someone typing
  const keep = document.getElementById('opTopError');
  const errText = keep && keep.innerHTML ? opTopMsg : '';
  let h = '<div id="opTopError" class="lm-err lm-top" role="status"></div>';          // Local device's top line (local_models_ui.py .lm-top): its space is always reserved (DESIGN.md)
  if (opNote) h += '<div class="lm-muted" style="margin:0 0 10px">' + esc(opNote) + '</div>';

  // ---- Other devices (Main device): every other device, each run through its Courier ----
  {
    h += '<div class="card">' + opSteps(['Run models on a second device to save your main computer\'s memory.',
      'If the list says "None yet", scroll down to Add a device.', 'Click a device\'s name to see its models.',
      'Press Load next to a model to use it, or Remove to delete the device from the list.',
      'If a device has a red dot, make sure it is turned on and MultiProxy Courier is running on it.']) + '</div>';
    const upN = ucInfo && !ucInfo.allRunning ? (ucInfo.eligible || []).length : 0;
    h += '<div class="sk-card" id="opDevicesCard"><div class="sk-ch"><h3 class="sk-ct">Other devices</h3><span class="sk-count">' + s.servers.length + '</span><span class="lc-grow"></span>' + ucAllBtn(upN) + '</div><div class="lc-body">';
    if (ucInfo && ucPkgBuild() === null && s.servers.some(x => x.kind === 'courier' && x.courierOlder && x.online === true)) h += mpWarn('No update file found', { cls: 'vc-warn' });
    if (!s.servers.length) h += '<p class="lm-muted" style="margin-top:8px">None yet. Scroll down to Add a device.</p>';
    s.servers.forEach(r => { h += opServerRow(r); });
    h += '</div></div>';

    // ---- When a device doesn't answer ----
    const bk = s.backup || { enabled: false, model: '' };
    const opts = opBackupOptions || [];
    const known = opts.some(o => o.id === bk.model);
    const optHtml = (bk.model && !known ? '<option value="' + esc(bk.model) + '" selected>' + esc(bk.model) + ' not ready</option>' : '') +
      (opts.length ? '' : (bk.model ? '' : '<option value="">Nothing ready to pick yet</option>')) +
      opts.map(o => '<option value="' + esc(o.id) + '"' + (o.id === bk.model ? ' selected' : '') + '>' + esc(o.label) + '</option>').join('');
    h += '<div class="sk-card" id="opBackupCard"><div class="sk-ch"><h3 class="sk-ct">When a device doesn\'t answer</h3><span class="lc-grow"></span>' +
      '<span class="op-card-sw"><button class="op-sw' + (bk.enabled ? ' on' : '') + '" onclick="opToggleBackup()" aria-label="Use a backup" role="switch" aria-checked="' + (bk.enabled ? 'true' : 'false') + '"></button><b>Use a backup</b></span></div><div class="lc-body">' +
      '<p class="lm-hint" style="margin-top:2px">If a model on another device doesn\'t answer, this backup model answers that request instead. Chat and decisions only; voice isn\'t covered.</p>' +
      '<div class="' + (bk.enabled ? '' : 'op-dim') + '" id="opBackupList" style="display:flex;gap:10px;align-items:center;flex-wrap:wrap"><span class="lm-muted">Backup:</span>' +
      '<select onchange="opPickBackup(this.value)">' + optHtml + '</select></div></div></div>';

    // ---- Add a device ----
    h += '<div class="sk-card" id="opAddCard"><div class="sk-ch"><h3 class="sk-ct">Add a device</h3></div><div class="lc-body">' + opAddPc(s.addAPc) +
      '<div class="op-adds"><button class="ghost" onclick="opToggleForm(\'code\')">' + esc(opOpen.code ? OP_ADD_TEXT.codeBack : OP_ADD_TEXT.codeLink) + '</button>' +
      '<button class="ghost" onclick="opToggleForm(\'own\')">' + (opOpen.own ? 'Cancel' : 'Add a model running elsewhere (Advanced)') + '</button></div>';
    if (opOpen.code) {
    h += '<p class="lm-hint" id="opCourierDl" style="margin:0 0 10px">Download Courier for the other device.</p>' +
      '<div style="display:flex;gap:18px;flex-wrap:wrap;margin-bottom:6px">' +
      '<div><button class="ghost" onclick="opCopy(this, \'' + jsq(s.downloadUrl) + '\')">Windows</button><div class="lm-muted" style="font-size:0.78rem;margin-top:4px">Copies the download link</div></div>' +
      '<div><button class="ghost" onclick="opCopy(this, \'' + jsq(s.linuxCommand) + '\')">Linux</button><div class="lm-muted" style="font-size:0.78rem;margin-top:4px">Copies the install command</div></div></div>' +
      opSteps(['On the other device, download MultiProxy Courier and double-click Set up this PC.', 'Back here, wait for the device to appear under "Found on your network".',
        'Type the pairing code shown on the other device\'s window and press Pair.',
        'If it doesn\'t appear, check that both devices are on the same network and press scan again, or add it manually below.',
        '(Optional) Turn on "Use a backup" so chat and decisions still get an answer if a device goes offline mid-game.']);
    h += '<div class="lm-muted" style="margin:14px 0 6px">Found on your network</div>';
    if (opScanning) h += '<div class="lm-muted">Looking…</div>';
    else if (opFound && opFound.length) {
      for (const f of opFound) {
        const key = f.instance || f.address;
        h += '<div class="op-found"><div><div class="lm-name">' + esc(f.name) + '</div><div class="lm-meta">' + esc(opFoundLine(f)) + '</div></div>' +
          (f.paired ? '<div class="lm-muted">Already added</div><div></div>' :
           '<div><input type="text" style="width:100%" placeholder="Code" value="' + esc(opCodes[key] || '') + '" oninput="opCodeInput(\'' + jsq(key) + '\', this.value)"></div>' +
           '<div><button class="primary" onclick="opPair(\'' + jsq(f.address) + '\', \'' + jsq(f.instance || '') + '\')">Pair</button></div>') + '</div>';
      }
    } else h += '<div class="lm-muted">No devices found yet · Make sure the other device is running MultiProxy Courier on the same network.</div>';
    h += '<div class="op-row"><button class="ghost" onclick="opScan()">Scan again</button>' +
      '<button class="ghost" onclick="opToggleForm(\'address\')">' + (opOpen.address ? 'Cancel' : 'Add manually') + '</button></div>';
    if (opOpen.address) {
      h += '<div class="lm-form"><label>MultiProxy\'s address on the other device (like 192.168.1.50)</label><input type="text" id="opAddr" placeholder="192.168.1.50" value="' + esc(opForm.address) + '">' +
        '<label>Pairing code</label><input type="text" id="opCode" placeholder="Code, like KX7-42M" value="' + esc(opForm.code) + '">' +
        '<label>Nickname (optional)</label><input type="text" id="opNick" placeholder="Defaults to the other device\'s name" value="' + esc(opForm.nick) + '">' +
        '<div class="lm-actions"><button onclick="opAddByAddress()">Add</button></div></div>';
    }
    }
    if (opOpen.own) {
      h += '<div class="lm-form"><label>Network address (like http://192.168.1.60:8080)</label><input type="text" id="opOwnAddr" placeholder="http://192.168.1.60:8080" value="' + esc(opForm.ownAddress) + '">' +
        '<label>Nickname</label><input type="text" id="opOwnNick" placeholder="Like den-llama" value="' + esc(opForm.ownNick) + '">' +
        '<label>API Key (if needed)</label><input type="text" id="opOwnKey" placeholder="Leave empty if it doesn\'t" value="' + esc(opForm.ownKey) + '">' +
        '<div class="lm-muted" style="margin-top:8px">Add a connection to an AI provider already running on your network. <span class="hp-how" style="margin-left:0">' + "<a onclick=\"openHelp('remote')\">More in Help.</a>" + '</span></div>' +
        '<div class="lm-actions"><button onclick="opAddOwn()">Add</button></div></div>';
    }
    h += '</div></div>';
  }

  document.getElementById('opBody').innerHTML = h;
  if (errText) opShowError(errText, true);
  opMemEnsure();
}
"""
