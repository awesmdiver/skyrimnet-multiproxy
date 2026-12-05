"""The dashboard's "Voice" tab (2026-10-02): set up and run Higgs voice, on this device or on a Courier device, built to design/higgs-voice-mockup.html (sections 1 to 6;
section 6 is a warning with Install anyway, as the spec says) with the wording of the Gemini review. Plain strings in their own file, spliced into multiproxy.py's
page like the other tabs, so none of the CSS/JS needs doubled braces. Everything that came from the server or another device goes through esc() (defined by the Local
models card's script, on the same page) before it reaches HTML. The data comes from `GET /config/voice/overview` (voice_wiring.py) every 2 seconds while the tab is
open; the buttons call the plain routes next to it.
"""
import jump_ui
import tab_desc_ui

VOICE_TAB_HTML = """<div class="tab" id="tabVoice" onclick="showMainTab('voice')">Voice</div>"""

VOICE_CSS = r"""
  /* Voice tab -- vc-* classes; the op-* dots, modal and log from the Other devices tab and the lm-* text styles are reused */
  .vc-row { display:flex; align-items:center; gap:14px; flex-wrap:wrap }
  .vc-grow { flex:1; min-width:220px }
  .vc-nm { white-space:nowrap; overflow:hidden; text-overflow:ellipsis }
  .vc-sub { margin-left:22px; padding:12px 0 2px; border-top:1px solid var(--line); margin-top:14px }
  .vc-sub h3 { margin:0 0 6px; font-size:0.9rem }
  .vc-meta { color:var(--muted); font-size:0.82rem; margin:2px 0 0 17px; line-height:1.5 }
  .vc-btns { display:flex; gap:6px; align-items:center; flex-wrap:wrap }
  .vc-pick { display:flex; gap:8px; align-items:center; flex-wrap:wrap }
  .vc-pick select { max-width:320px }
  .vc-warn { display:flex; gap:8px; align-items:flex-start; color:var(--muted); font-size:0.82rem; margin:12px 0 0; line-height:1.5 }
  .vc-warn .op-dot { margin-top:6px }
  .vc-warn > button { margin-left:auto; flex:none }
  .vc-warn > span.uc-r { margin-left:auto; text-align:right }          /* the update words sit right beside their button */
  .vc-warn > span.uc-r + button { margin-left:0 }          /* an action on a warning line (Update Courier) sits at the right edge, like Remove */
  .vc-bar { height:8px; border-radius:4px; background:var(--line); overflow:hidden; margin:10px 0 6px 17px }
  .vc-bar i { display:block; height:100%; background:var(--accent) }
  .vc-inline { display:flex; gap:8px; margin:6px 0 }
  .vc-inline input { flex:1; min-width:0; font-family:ui-monospace,Consolas,monospace; font-size:0.85rem }
  .vc-menu-wrap { position:relative }
  .vc-menu { position:absolute; right:0; top:100%; margin-top:6px; z-index:20; min-width:260px; background:var(--panel); border:1px solid var(--line2, var(--line)); border-radius:8px; box-shadow:0 8px 24px rgba(0,0,0,0.4); padding:6px }
  .vc-menu button { display:block; width:100%; text-align:left; background:transparent; border:0; border-radius:6px; padding:8px 10px; color:var(--text); font-size:0.82rem }
  .vc-menu button:hover { background:color-mix(in srgb, var(--text) 8%, transparent) }
  .vc-menu .vc-menu-note { color:var(--muted); font-size:0.75rem; padding:2px 10px 6px }
  .vc-move { border:1px solid color-mix(in srgb, var(--accent) 40%, var(--line)); border-left:3px solid var(--accent); background:color-mix(in srgb, var(--accent) 7%, var(--panel)); border-radius:8px; padding:10px 14px; margin-top:12px }
  .vc-move .vc-kick { font-size:0.68rem; letter-spacing:0.14em; text-transform:uppercase; color:var(--accent); font-weight:700; margin:0 0 4px }
  .vc-move .vc-drow { display:flex; align-items:center; gap:10px; padding:5px 0 }
  .vc-move .vc-ft { margin-top:10px; padding-top:10px; border-top:1px solid var(--line) }
  .vc-dialog { background:var(--panel); border:1px solid var(--line2, var(--line)); border-radius:12px; padding:22px 26px; width:min(560px, 100%); display:flex; flex-direction:column; gap:10px; outline:none }
  .vc-dialog h3 { margin:0 0 2px; font-size:1.1rem }
  .vc-dialog p, .vc-dialog li { font-size:0.88rem; line-height:1.5; margin:0 }
  .vc-dialog ul { padding-left:20px; margin:4px 0; display:flex; flex-direction:column; gap:6px }
  .vc-chk { display:flex; gap:10px; align-items:flex-start; font-size:0.88rem; margin:10px 0 }
  .vc-chk input { margin-top:3px }
  .vc-ft { display:flex; justify-content:flex-end; gap:8px; margin-top:14px }
  /* Voice clips */
  .vc-clip { display:flex; align-items:center; gap:10px; flex-wrap:wrap; padding:10px 0 2px 22px; margin-top:10px; border-top:1px solid var(--line) }
  .vc-clip .vc-grow { min-width:180px }
  .vc-clip.vc-bad .vc-voice { color:var(--muted) }
  .vc-clip .vc-words { font-size:12px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; margin-top:2px }
  .vc-voice { font-weight:600; overflow-wrap:anywhere }
  .vc-field label { display:block; font-size:0.78rem; color:var(--muted); margin:6px 0 4px }
  .vc-field input { width:100%; box-sizing:border-box }
  /* The three steps (Setup, Download, Install): one row, one step's content below it. Tabs and the copy icon never fill on hover (DESIGN.md). */
  .vc-stp { display:flex; margin:6px 0 18px; border-bottom:1px solid var(--line) }
  .vc-st, .vc-st:hover, .vc-st:active { flex:1; display:flex; gap:10px; align-items:center; text-align:left; font:inherit; font-size:0.9rem; padding:10px 14px 12px; margin-bottom:-1px; border:0; border-bottom:2px solid transparent; border-radius:0; background:none; color:var(--muted); cursor:pointer }
  .vc-st:hover { color:var(--text) }
  .vc-st small { display:block; color:var(--muted); font-size:0.78rem; font-weight:400 }
  .vc-st.done { color:var(--text) }
  .vc-st.now, .vc-st.now:hover { color:var(--text); border-bottom-color:var(--accent) }
  .vc-n { width:24px; height:24px; border-radius:50%; border:1px solid var(--line); display:inline-flex; align-items:center; justify-content:center; font-size:0.8rem; flex:none }
  .vc-st.done .vc-n { background:var(--ok); border-color:var(--ok); color:var(--bg) }
  .vc-st.now .vc-n { border-color:var(--accent); color:var(--accent-text) }
  .vc-st.done.now .vc-n { color:var(--bg) }
  .vc-pane { min-height:96px }
  .vc-lead { margin:0 0 6px }
  .vc-fld { display:flex; gap:12px; align-items:center; flex-wrap:wrap; margin:10px 0 }
  .vc-lbl { color:var(--muted); min-width:110px }
  .vc-lic { display:flex; gap:10px; align-items:flex-start; margin:12px 0; padding:12px 14px; border:1px solid var(--line); border-radius:8px; background:var(--bg); font-size:0.9rem }
  .vc-lic input { margin-top:4px }
  .vc-barrow { display:flex; align-items:center; gap:12px; margin:8px 0 }
  .vc-bar2 { flex:1; height:8px; border-radius:6px; background:var(--line); overflow:hidden }
  .vc-bar2 i { display:block; height:100%; background:var(--accent) }
  .vc-pct { color:var(--muted); font-size:0.86rem; min-width:3.2em; text-align:right }
  .vc-fname { background:var(--bg); padding:1px 7px; border-radius:6px; border:1px solid var(--line); font-size:0.85rem; font-weight:400 }
  .vc-url { display:inline-flex; align-items:center; gap:14px; margin-left:17px; background:var(--bg); border:1px solid var(--line); border-radius:8px; padding:7px 12px; font-family:ui-monospace,Consolas,monospace; font-size:0.85rem }
  .vc-copyi, .vc-copyi:hover, .vc-copyi:active { background:none; border:0; padding:4px; border-radius:6px; display:inline-flex; color:var(--muted); cursor:pointer }
  .vc-copyi:hover { color:var(--text) }
  .vc-kept { margin-top:14px; padding-top:12px; border-top:1px solid var(--line) }
  /* How it should sound (Breeze): one row per choice, the active one ringed; built to design/mockup-breeze-sound-choice.html (revision 2) */
  .vc-takes { margin-left:0; border-top:0; padding-top:4px }
  .vc-opt { display:grid; grid-template-columns:22px 1fr; gap:6px 10px; padding:10px 12px; border:1px solid var(--line); border-radius:8px; margin:8px 0; background:var(--bg); cursor:pointer }
  .vc-opt.on { border-left:3px solid var(--ok); padding-left:10px }          /* the chosen row: the same green bar as the takes, no coloured border */
  .vc-optttl { display:flex; align-items:baseline; justify-content:space-between; flex-wrap:wrap; gap:2px 14px }
  .vc-optwarn { font-size:.85rem; font-weight:400; margin-left:auto; text-align:right }          /* the missing key or the reason, on the right of the title line; wraps under the title when narrow */
  .vc-opt.off { opacity:.55; cursor:default }
  .vc-opt input { margin-top:4px }
  .vc-opt .d { color:var(--muted); font-size:0.85rem }
  .vc-optrow { display:flex; align-items:baseline; justify-content:space-between; flex-wrap:wrap; gap:2px 14px }
  .vc-optrow .vc-optst { margin-left:auto; text-align:right; font-size:.85rem }          /* the status at the right end of the description row; wraps under only when narrow */
  .vc-opt.lock { cursor:not-allowed }
  .vc-facts { display:flex; flex-wrap:wrap; gap:4px 22px; font-size:0.82rem; margin-top:6px }
  .vc-facts small { display:block; color:var(--muted); font-size:0.74rem; text-transform:uppercase; letter-spacing:0.04em }
  /* the takes as rows with aligned columns (design/mockup-voice-takes-layout.html, revision 2): the running one a green bar on the left, the picked one the accent border */
  .vc-tklist { display:flex; flex-direction:column; gap:10px; margin-top:10px }
  .vc-tkcols, .vc-tk { display:grid; grid-template-columns:24px minmax(0,1fr) 110px 120px 120px; gap:14px; align-items:center }
  .vc-tkcols { padding:6px 16px; background:color-mix(in srgb, var(--accent) 12%, var(--panel2)); border-radius:8px; color:var(--accent); font-size:0.68rem; letter-spacing:0.1em; text-transform:uppercase; margin-top:10px }
  .vc-tkcols .r, .vc-tk .r { text-align:right }
  .vc-tk { padding:12px 16px; border:1px solid var(--line); border-radius:8px; background:color-mix(in srgb, var(--accent) 3%, var(--panel)); cursor:pointer }
  .vc-tk:hover { border-color:color-mix(in srgb, var(--accent) 50%, var(--line)) }
  .vc-tk.run { border-left:3px solid var(--ok) }
  .vc-tk.dis { cursor:default }
  .vc-tk input { margin:0 }
  .vc-tkname { display:flex; align-items:center; gap:8px; flex-wrap:wrap }
  .vc-tkname b { font-size:1rem }
  .vc-tk .d { color:var(--muted); font-size:0.85rem; margin-top:2px; font-weight:400 }
  .vc-tkpill { font-size:0.72rem; padding:1px 9px; border-radius:99px; white-space:nowrap; font-weight:600; color:var(--muted); background:color-mix(in srgb, var(--text) 9%, transparent) }
  .vc-tk .spec { font-size:0.88rem; font-weight:400 }
  .vc-tk .spec.sub { color:var(--muted) }
  .vc-tkprog { grid-column:2 / -1; font-weight:400; cursor:default }
  .vc-tkprog .vc-barrow { margin:0 0 4px }
  .vc-tkprog .vc-takewarn { margin:0 }
  .vc-tkprog .vc-tkline { display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap; font-size:0.85rem; color:var(--muted) }
  .vc-tkprog .vc-tkline.err { color:var(--bad); align-items:flex-start }
  .vc-tkbtns { display:flex; gap:8px; margin-left:auto }
  @media (max-width:820px) { .vc-tkcols { display:none } .vc-tk { grid-template-columns:24px 1fr } .vc-tk .spec { text-align:left; grid-column:2 } .vc-tk .spec::before { content:attr(data-l) ": "; color:var(--muted) } }
  /* the running card: one status row (dot, name, choice, state pill), one filled button, the SkyrimNet steps folded (design/mockup-voice-card-running.html; DESIGN.md "running service") */
  .vc-title { display:flex; align-items:center; gap:8px; min-width:0 }
  .vc-title .vc-nm { flex:0 1 auto; min-width:0 }
  .vc-v { color:var(--muted) }
  /* the Start / Starting... / Shutting down... button keeps one width, and while it is busy a small ring turns inside it (not under reduced motion) */
  .vc-btns button.vc-go { min-width:8.4rem }
  button.vc-busy::before { content:""; display:inline-block; box-sizing:border-box; width:0.85em; height:0.85em; margin-right:0.5em; vertical-align:-0.1em; border-radius:50%; border:2px solid color-mix(in srgb, currentColor 30%, transparent); border-top-color:currentColor; animation:vcSpin 0.8s linear infinite }
  @keyframes vcSpin { to { transform:rotate(360deg) } }
  @media (prefers-reduced-motion:reduce) { button.vc-busy::before { display:none } }
  button.vc-shut:hover { color:var(--bad); border-color:color-mix(in srgb, var(--bad) 50%, var(--line)); background:color-mix(in srgb, var(--bad) 8%, transparent) }
  .vc-fold { margin-top:12px }          /* (the look is steps_ui.py's: mp-card) */
  .vc-takewarn { color:var(--warn); font-size:0.88rem; margin:8px 0 0 }
  @media (max-width:640px) { .vc-st small { display:none } .vc-st { padding:10px 8px } }
  /* the page as cards (design/mockup-voice-card-look.html, 2026-11-24): the same look as the Decisions page's dc-* cards (a header strip with the accent heading, then the body) */
  .card.vc-c { padding:0; overflow:hidden }
  .vc-ch { display:flex; justify-content:space-between; align-items:flex-start; gap:12px; flex-wrap:wrap; padding:13px 16px; border-bottom:1px solid var(--line) }
  .vc-ch > div:first-child { flex:1 1 20rem; min-width:0 }
  .vc-ct { display:inline-block; margin:0; color:var(--accent-text); font-size:0.74rem; font-weight:700; letter-spacing:0.07em; text-transform:uppercase }
  .vc-cnt { display:inline-block; font-size:0.72rem; line-height:1.5; padding:0 8px; border-radius:99px; border:1px solid var(--line); color:var(--muted); margin-left:8px; font-variant-numeric:tabular-nums }
  .vc-csub { color:var(--muted); font-size:0.84rem; margin-top:3px }
  .vc-bd { padding:14px 16px }
  .vc-ext { display:inline-flex; align-items:center; gap:6px; font-size:0.85rem; padding:4px 12px; border-radius:7px; border:1px solid var(--line); color:var(--text); text-decoration:none; white-space:nowrap }
  .vc-ext:hover, .vc-ext:focus-visible { border-color:var(--accent); color:var(--accent-text) }
  .vc-info { display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap; margin:10px 0 0; padding:8px 12px; border-radius:7px; background:color-mix(in srgb, var(--text) 4%, var(--panel)); color:var(--muted); font-size:0.82rem }
  .vc-runbar { padding:10px 14px; border-radius:9px; background:color-mix(in srgb, var(--text) 4%, var(--panel)); border:1px solid var(--line); margin-bottom:6px }
  .vc-lab { color:var(--muted); font-size:0.68rem; letter-spacing:0.12em; text-transform:uppercase; font-weight:700; margin:16px 0 6px }
  button.vc-shut { color:var(--muted) }
  /* two side-by-side tiles, or a 2 by 2 grid: radio behaviour, the chosen one outlined in the accent; one column under 760 px */
  .vc-tiles { display:grid; grid-template-columns:1fr 1fr; gap:10px }
  @media (max-width:760px) { .vc-tiles { grid-template-columns:1fr } }
  .vc-tile { position:relative; display:flex; justify-content:space-between; align-items:flex-start; gap:12px; min-width:0; padding:12px 14px; border-radius:9px; background:color-mix(in srgb, var(--text) 4%, var(--panel)); border:1px solid var(--line); cursor:pointer }
  .vc-tile > div { flex:1; min-width:0 }
  .vc-tile.on { border-color:var(--accent); background:color-mix(in srgb, var(--accent) 10%, var(--panel)) }
  .vc-tile.off { opacity:.55; cursor:default }
  .vc-tile.lock { cursor:not-allowed }
  .vc-tile:focus-within { outline:2px solid var(--accent); outline-offset:2px }
  .vc-tile input { position:absolute; opacity:0; width:1px; height:1px; pointer-events:none }
  .vc-tile .d { color:var(--muted); font-size:0.82rem; margin-top:2px }
  .vc-tile .vc-optrow { display:block }
  .vc-tile .vc-optrow .vc-optst { display:block; margin:6px 0 0; text-align:left }
  .vc-tile .key-ico { color:var(--warn-text, var(--warn)); border-color:var(--warn) }
  .vc-keytip { position:relative; display:inline-flex; flex:none }
  .vc-keytip:hover::after, .vc-keytip:focus-within::after { content:attr(data-tip); position:absolute; right:0; top:100%; margin-top:6px; z-index:20; white-space:nowrap; padding:5px 10px; border-radius:6px; background:var(--panel); border:1px solid var(--line2, var(--line)); color:var(--text); font-size:0.8rem; box-shadow:0 6px 18px rgba(0,0,0,0.35) }
  /* speech to text "On a device": the Decisions tab's block per device (decision_ui.py .dc-blk, .dc-dev, .dc-opt), lined up with the card's own edges */
  .vc-stt .dc-blk { margin:12px 0 0 }
  .vc-stt .dc-opt .vc-bar { margin:6px 0 2px }
  .vc-stt .dc-opt > div { flex:1; min-width:0 }
  .vc-stt .dc-optbtn { flex:none; align-self:center }
"""

VOICE_PANE_HTML = """
  <div id="paneVoice" style="display:none">
""" + tab_desc_ui.html("voice") + """    """ + jump_ui.row("vcJump") + """
    <div id="vcModalBox" class="op-modal" style="display:none" onclick="if (event.target === this) vcCloseModal()"></div>
    <div id="vcBody"><div class="lm-muted">Looking at your devices…</div></div>
  </div>
"""

VOICE_JS = r"""// ---------------- Voice tab ----------------
if (typeof jumpRegister === 'function') jumpRegister('vcJump', 'paneVoice', () => jumpIds(['vcMainCard', 'vcStreamCard', 'vcInworldCard', 'vcSttCard', 'vcClipsCard']), {});
let vcOv = null, vcTimer = null, vcLoading = false, vcClipsBusy = false;
let vcFit = {};              // device key ('this' or a device's name) -> { fit, error, at }
let vcPick = null;           // a device chosen in "Run it on" that Higgs isn't installed on yet (null: the card follows where Higgs runs)
let vcSwitching = null;       // a voice or device change waiting for the other device's answer: { kind: 'model'|'pc', k, model, pc, was } (the screen shows the new choice at once, with "Switching...")
let vcSwitchWarn = '';       // the one line shown when a switch did not work
const VC_SWITCH_LIMIT_MS = 20000;
let vcModelPick = null;      // a voice model chosen in "Voice" that isn't installed on the shown device yet (null: the card follows the model that device uses)
let vcPaused = {}, vcWas = {}, vcFinished = {}, vcDismiss = {};   // device key -> paused download / saw it install / ended on "set up" / a failed-check message the player closed
let vcLook = null, vcSig = '';   // a finished step being looked at again; which step the card was last on
let vcModal = null;          // { type: 'license' | 'uninstall' | 'clear' | 'log', key, ... }
let vcTick = {}, vcMenu = false, vcMoving = false;
let vcNote = '', vcErr = '', vcCarry = '';   // vcCarry: the one amber line said when copying the clips to another device FAILED (a success says nothing)
let vcSamples = {};          // device key -> [[seconds, bytes done]] (for an honest "time left")
let vcCancelled = {};        // device key -> true once its install was cancelled (until the next one starts)
let vcTest = { busy: false, note: '', warn: '' };      // the Test button: making a line / what to say after it (note: nothing was made, warn: it failed)
let vcChange = null;                                  // Change voice (model)…: { k: the device, old: the voice being replaced } from the player's yes until the new voice is in and the old one is removed
let vcTestVoice = '';                                 // which of the player's own clips the Test line uses (only asked when there is more than one)
let vcSttErr = '';
let vcClips = null, vcClipsTick = 0, vcClipErr = '', vcClipNote = '', vcPlaying = '', vcAudio = null;

const VC_HOW = [
  '<b>Setup</b>: Choose a voice and which device will run it, tick the license box, and click Next: Download.',
  '<b>Download</b>: Wait for the big voice file to save to your main device (you can leave this page).',
  '<b>Install</b>: Everything sets itself up automatically and gives you an address to copy when ready.',
  '<b>SkyrimNet</b>: When the voice is ready, its card shows the steps for SkyrimNet, written for the voice you chose. They end with <b>Save Changes</b> and <b>Test Voice</b>.'
];
function vcRich(s) { return esc(s).replace(/\*\*(.+?)\*\*/g, '<b>$1</b>').replace(/`([^`]+)`/g, '<code>$1</code>'); }
// A warning line (steps_ui.py mpWarn, DESIGN.md "A warning line has a short lead-in, then the details") whose details may carry **bold** names and `values` (chips).
// The lines Gemini marked as a plain status (W797, W869): they come from the server, so they are told apart by their lead-in.
const VC_STATUS_LEADS = ['Test line after install', 'Voice still starting'];
function vcWarn(text, opts) {
  const p = mpWarnParts(text);
  if (!p.lead && !p.rest) return '';
  if (!p.sign && VC_STATUS_LEADS.indexOf(p.lead) >= 0) { const o = opts || {}, tag = o.tag || 'div'; return '<' + tag + (o.cls ? ' class="' + o.cls + '"' : '') + (o.attrs ? ' ' + o.attrs : '') + '>' + vcPlain(text) + '</' + tag + '>'; }
  const rich = p.rest ? vcRich(p.rest).replace(/<code>/g, '<code class="mp-wl-v">') : '';
  return mpWarn(p.sign + (p.lead && rich ? p.lead + ' · ' + rich : p.lead || rich), Object.assign({ title: mpWarnPlain(text).replace(/\*\*/g, '') }, opts || {}, { html: true }));
}
// A line from the server or the browser that may come without a lead-in: the line's own lead-in goes first then; one that has its own keeps it.
function vcLead(lead, s) { s = String(s || ''); return s.indexOf(' · ') > 0 ? s : lead + ' · ' + s; }
// A plain status in two parts (no sign, no amber): the lead-in in bold, then the details.
function vcPlain(s) { s = String(s || ''); const at = s.indexOf(' · '); return at > 0 ? '<b>' + esc(s.slice(0, at)) + '</b> · ' + vcRich(s.slice(at + 3)) : esc(s); }
// The player picked Streaming voice (and it can work here). The Inworld steps show at once, also while the voice service restarts for streaming (2026-12-03: the
// director switched and saw the OpenAI-Compatible steps during the restart); picking Standard voice shows the OpenAI-Compatible steps again at once.
function vcStreamPicked() {
  const c = typeof vcOv !== 'undefined' && vcOv && vcOv.streaming;
  return !!(c && c.visible && c.available !== false && c.choice === 'streaming');
}
function vcSnSteps(i, thisAddress, asItems) {           // the SkyrimNet settings steps, in SkyrimNet's own words, chosen by the installed voice: Higgs has its own engine in SkyrimNet; Qwen3-TTS and Chatterbox go through its OpenAI-Compatible one (its Model is the reserved name multiproxy: the voice chosen in Quick Switch answers, whatever voice it is, 2026-12-01)
  const key = (i && i.model) || 'higgs';
  const open = 'In SkyrimNet, open <b>Voice</b> &gt; <b>Text-to-Speech</b>.';
  const save = 'Press <b>Save</b>, then <b>Test Voice</b>.';
  const steps = key === 'breeze' && vcStreamPicked() ? vcStrSteps()          // Streaming voice picked: SkyrimNet's Inworld engine (these steps are drawn only here)
    : key === 'higgs' ? [open,
    'Set <b>TTS Engine</b> to <b>Higgs</b>, then open the <b>Higgs</b> tab.',
    'Paste ' + thisAddress + ' into <b>Endpoint</b> and check that <b>tts.model</b> says <code>higgs</code>.',
    'Turn <b>Enable Audio Tags</b> on.', save] : [open,
    'Set <b>TTS Engine</b> to <b>OpenAI-Compatible</b>, then open the <b>OpenAI-Compatible</b> tab.',
    'Set <b>Service</b> to <b>Self-hosted</b> and paste ' + thisAddress + ' into <b>Endpoint</b>.',
    'Type ' + mpPill('multiproxy') + ' into <b>Model</b> and leave <b>API Key</b> empty.', save];
  return asItems ? steps : mpSteps(steps);
}
const VC_CLIPS_WHAT = [
  'Voice clips are short recordings that the voice copies to give characters a unique sound.',
  'Adding your own custom clips replaces the game\'s flat defaults with clearer, much better voices.'
];
const VC_CLIPS_STEPS = [
  'Click "Add a clip..." and type the voice\'s name.',
  'Choose a WAV recording from your computer.',
  'Click "Play" to hear your new custom voice.'
];
const VC_CLIPS_TIP = 'Tip: The best clips are 8 to 15 seconds long, feature one voice in a quiet room, have no music, and are saved as a WAV file.';
function vcGb(bytes) { return (bytes / 1073741824).toFixed(1); }
// ---- which voice model: Higgs, Qwen3-TTS, VoxCPM2, MOSS-TTS Nano, Chatterbox (kept for those who have it) or Breeze (each PC has one chosen; the other installed ones stay on disk) ----
function vcModels() { return (vcOv && vcOv.models) || []; }
function vcMN(key) { const m = vcModels().find(x => x.key === key); return m ? m.name : 'Higgs voice'; }
function vcMRow(key) { return vcModels().find(x => x.key === key) || { key: 'higgs', name: 'Higgs voice', label: 'Higgs', oneLine: '', licenseWho: 'Boson AI', licenseUrl: (vcOv || {}).licenseUrl || '', licenseNote: '', sizeBytes: 0 }; }
function vcActiveModel(k) {                      // the model that PC uses now
  if (k === 'this') return (vcOv.thisEngine || {}).model || vcOv.model || 'higgs';
  const p = (vcOv.pcs || []).find(x => x.id === k);
  return (p && p.voice && p.voice.model) || (p && p.lastKnown && p.lastKnown.model) || 'higgs';          // (the voice the device last said it had before any default: a device that is off shows ITS voice)
}
function vcInstalledModels(k) {
  if (k === 'this') return (vcOv.thisPc || {}).installedModels || [];
  const p = (vcOv.pcs || []).find(x => x.id === k);
  return (p && p.voice && p.voice.installedModels) || (p && p.lastKnown && p.lastKnown.installedModels) || [];
}
function vcCanRun(p, model) { return !!p && p.hasVoice !== false && (p.supportedModels || ['higgs']).indexOf(model) >= 0; }          // (a Courier that lists no voices runs Higgs only)
function vcModelOf(k) { return (vcSwitching && vcSwitching.kind === 'model' && vcSwitching.k === k && vcSwitching.model) || vcModelPick || vcActiveModel(k); }          // the model the card is about
function vcFitKey(k) { return k + '|' + vcModelOf(k); }
function vcMbGb(mb) { return (mb / 1024).toFixed(1); }
function vcCard(gpu) { return gpu && gpu.name ? opShortCard(gpu.name) + (gpu.memoryGb ? ', ' + Math.round(gpu.memoryGb) + ' GB' : '') : ''; }
function vcShowPc(k) { const p = ((vcOv && vcOv.pcs) || []).find(x => x.id === k); return (p && p.name) || k; }          // a device's name as typed or found (MSI); its id (msi) is only the key
function vcPcName(key) { return key === 'this' ? 'this device' : vcShowPc(key); }
function vcCarryText(n, err, pc) {
  return err ? vcLead("Action didn't finish", String(err).replace(/\s+$/, '').replace(/([^.!?])$/, '$1.')) + " The voice itself isn't affected." : '';          // the server's own sentence, said once, then the reassurance
}

// ---- loading ----
function vcOpened() {
  try { history.replaceState(null, '', '#voice'); } catch (e) {}
  vcLoad();
  if (!vcTimer) vcTimer = setInterval(vcLoad, 2000);
}
try { document.addEventListener('visibilitychange', () => { if (!document.hidden && vcTimer) vcLoad(); }); } catch (e) {}
function vcClosed() {
  if (vcTimer) { clearInterval(vcTimer); vcTimer = null; }
  try { if (location.hash === '#voice') history.replaceState(null, '', location.pathname + location.search); } catch (e) {}
}
async function vcLoad() {
  if (vcLoading || (document.hidden && vcOv)) return;        // (a hidden browser tab asks for nothing more; it refreshes the moment it is shown again. The FIRST load is never held back: a page opened hidden would stay on its loading text)
  vcLoading = true;
  try {
    const r = await fetchWithin('/config/voice/overview');
    if (!r.ok) throw new Error('overview ' + r.status);
    vcOv = await r.json();
    if (vcOv.carried) vcCarry = vcCarryText(vcOv.carried.count, vcOv.carried.error, vcOv.carried.pc);
    vcErr = vcErr === 'LOAD' ? '' : vcErr;
    if (vcPick && vcPick === vcOv.location) vcPick = null;
    vcChangeFinish();
    if (vcModelPick && vcActiveModel(vcShownKey()) === vcModelPick) vcModelPick = null;
    if (vcChangeWant) vcChangeAsk();
    vcWantFit();
    try { const tk = vcShownKey(), ti = vcInfo(tk); if (ti) vcWantTakeFit(tk, ti); } catch (e) {}
  } catch (e) { if (!vcOv) { vcErr = 'LOAD'; (typeof reportDrawFailure === 'function' && reportDrawFailure('voice', e, 'vcBody', "Couldn't read Higgs voice's state. Check that MultiProxy is still running.")); } }
  vcLoading = false;
  vcDraw();                                                // the page is drawn the moment the overview is in: the clip list is another request, can be slow (it asks the device Higgs runs on), and follows
  if (vcOv && (!vcClips || ++vcClipsTick % 2 === 0 || vcClips.pc !== vcOv.location)) vcLoadClips().then(vcRender);
}
function vcDraw() {
  try { vcRender(); } catch (e) { (typeof reportDrawFailure === 'function' && reportDrawFailure('voice', e, 'vcBody', "Couldn't read Higgs voice's state. Check that MultiProxy is still running.")); }
}
function vcShownKey() {
  const ov = vcOv;
  if (vcSwitching && vcSwitching.kind === 'pc') return vcSwitching.pc;
  if (ov.thisEngine && ov.thisEngine.install && ov.thisEngine.install.state === 'running') return 'this';
  for (const p of ov.pcs || []) {
    if ((p.job && p.job.state === 'running') || (p.voice && p.voice.install && p.voice.install.state === 'running')) return p.id;
  }
  return vcPick || ov.location || 'this';
}
function vcWantFit() {
  const k = vcShownKey(), i = vcInfo(k);
  if (!i || i.installed || i.job || i.online === false) return;
  const fk = vcFitKey(k), m = vcModelOf(k);
  const f = vcFit[fk];
  if (f && f.loading) return;
  if (f && Date.now() - f.at < 15000) return;
  vcFit[fk] = { ...(f || {}), loading: true, at: f ? f.at : 0 };
  const done = (fit, error) => { vcFit[fk] = { fit, error, at: Date.now() }; vcRender(); };
  if (k === 'this') fetch('/config/voice/fit?model=' + encodeURIComponent(m)).then(r => r.json()).then(d => done(d, ''), () => done(null, "Couldn't check this device · MultiProxy couldn't check this device right now. Try again."));
  else fetch('/config/voice/pc?id=' + encodeURIComponent(k) + '&model=' + encodeURIComponent(m)).then(r => r.json()).then(d => done(d.fit || null, d.fitError || (d.fit ? '' : (d.detail || "Couldn't check that device · MultiProxy couldn't check that device right now. Try again."))),
    () => done(null, "Couldn't check that device · MultiProxy couldn't check that device right now. Try again."));
}

// ---- what is known about one device ----
function vcInfo(key) {
  const ov = vcOv;
  let i;
  if (key === 'this') {
    const e = ov.thisEngine || {}, t = ov.thisPc || {}, inst = e.install || null;
    i = { key, online: true, hasVoice: true, installed: !!e.installed, state: e.state, label: e.label, detail: e.detail, ready: !!e.ready,
      gpuMb: e.gpuMemoryMb, lastMs: e.lastLineMs, waiting: e.linesWaiting || 0, licenseOk: !!t.licenseOk, gpu: t.gpu, ramGb: t.ramGb, autostart: !!t.autostart,
      job: inst && inst.state === 'running' && inst.step !== 'take' ? { step: inst.step, done: inst.done, total: inst.total, speed: 0, message: '' } : null,
      jobError: inst && inst.state === 'error' && inst.step !== 'take' ? inst.error : '', jobReason: inst && inst.state === 'error' && inst.step !== 'take' ? (inst.reason || '') : '', jobBad: inst && inst.state === 'error' && inst.step !== 'take' ? (inst.badFile || '') : '', jobFailStage: 'this',
      jobDone: !!(inst && inst.state === 'done' && inst.step !== 'take'), died: e.state === 'died', take: e.take || '', takes: e.takes || [], takeJob: inst && inst.step === 'take' ? inst : null };
  } else {
    const p = (ov.pcs || []).find(x => x.id === key);
    if (!p) return null;
    const lk = p.lastKnown, gone = p.online === false && !!(p.voice || lk);          // (a device that is off, whose voice is known: it is "not ready", and its card is about THAT voice)
    const v = p.voice || (lk ? { installed: lk.installed, model: lk.model, installedModels: lk.installedModels, state: 'unreachable' } : {}), j = p.job, vit = v.install && v.install.step === 'take' ? v.install : null, vi = vit ? null : v.install;
    let job = null, jobError = '', jobReason = '';
    if (j && j.state === 'running') job = { step: null, stage: j.stage, done: j.done, total: j.total, speed: j.speed_bps || 0, message: j.message || '' };
    else if (vi && vi.state === 'running') job = { step: null, stage: 'installing', done: vi.done, total: vi.total, speed: 0, message: '' };
    if (j && j.state === 'error') { jobError = j.error; jobReason = j.reason || ''; } else if (vi && vi.state === 'error') { jobError = vi.error; jobReason = vi.reason || ''; }
    i = { key, online: p.online, hasVoice: p.hasVoice, installed: !!v.installed, state: gone ? 'unreachable' : (v.state || 'not_installed'), label: gone ? '' : v.label, detail: gone ? 'Not ready' : v.detail, ready: gone ? false : !!v.ready,
      gpuMb: v.gpuMemoryMb, lastMs: v.lastLineMs, waiting: v.linesWaiting || 0, licenseOk: !!(ov.thisPc || {}).licenseOk, gpu: p.gpu, ramGb: p.ramGb, autostart: !!p.autostart, job, jobError, jobReason,
      takesOld: p.online !== false && p.takesSupported === false, jobBad: j && j.state === 'error' ? (j.badFile || '') : '', jobFailStage: j ? j.stage : '', jobDone: !!((j && j.state === 'done') || (vi && vi.state === 'done')), died: v.state === 'died', pcRow: p, take: v.take || '', takes: v.takes || [], takeJob: vit };
  }
  i.activeModel = vcActiveModel(key); i.model = vcModelOf(key); i.modelName = vcMN(i.activeModel);
  i.canRun = key === 'this' || vcCanRun(i.pcRow, i.model);
  if (i.model !== i.activeModel) {                          // a voice that is not installed on that PC yet is being set up: the card is about that one
    i.installed = vcInstalledModels(key).includes(i.model); i.modelName = vcMN(i.model);
    i.licenseOk = !!(((vcOv.thisPc || {}).licenses || {})[i.model]);
  } else if (!i.licenseOk || key !== 'this') {
    i.licenseOk = !!(((vcOv.thisPc || {}).licenses || {})[i.model]);
  }
  if (vcDismiss[key] && vcDismiss[key] === i.jobBad) { i.jobBad = ''; i.jobError = ''; i.jobReason = ''; }
  if (key === ov.location && ov.status) {                  // where lines go: the routed status knows the queue and an unreachable device
    i.waiting = ov.status.linesWaiting || 0;
    if (ov.status.state === 'unreachable') { i.state = 'unreachable'; i.detail = i.detail === 'Not ready' ? i.detail : ov.status.detail; i.ready = false; }          // (a device that is simply offline says "Not ready" and the waiting line; other trouble keeps its own sentence)
    else if (i.ready && ov.status.label && /^Busy/.test(ov.status.label)) i.busyLabel = ov.status.label;
  }
  return i;
}

// ---- words ----
function vcSpeedEta(key, done, total, bps) {
  const now = Date.now() / 1000;
  const s = (vcSamples[key] = (vcSamples[key] || []).filter(x => now - x[0] < 30 && x[1] <= done));
  if (!s.length || now - s[s.length - 1][0] >= 1) s.push([now, done]);
  let rate = bps > 0 ? bps : 0;
  if (!rate && s.length >= 2) {
    const a = s[0], b = s[s.length - 1];
    if (b[0] - a[0] >= 8 && b[1] > a[1]) rate = (b[1] - a[1]) / (b[0] - a[0]);
  }
  if (!rate) return '';
  const mb = rate / 1048576;
  let t = (mb >= 10 ? Math.round(mb) : mb.toFixed(1)) + ' MB/s';
  return t;
}
function vcTight(i, fit) {
  // The card's own memory is the clear case ("has 4 GB; needs about 6"); when the card is big and only busy right now, the engine's own plain warning says so.
  const flags = fit.flags || [];
  const vramWarn = flags.includes('vram') || (!fit.flags && (fit.warnings || []).some(w => /graphics memory/.test(w)));
  if (!vramWarn) return null;
  const total = i.gpu && i.gpu.memoryGb;
  if (total && total < 6) {
    const who = i.key === 'this' ? "This device's" : i.key + "'s";
    return 'Graphics card may struggle · ' + who + ' graphics card may be too small—lines may be slower and Skyrim may stutter.';
  }
  return (fit.warnings || []).find(w => /graphics memory/.test(w)) || null;
}

// ---- the card: three steps in one row (Setup, Download, Install), one step's content at a time ----
function vcDot(cls, title) { return opDot(cls, title); }
const VC_STEPS = [['Setup', 'The voice, where it runs, and the license'], ['Download', 'Saved on this device'], ['Install', 'Send it to the PC where it runs']];
function vcPickRow(k, i) {
  const ov = vcOv, pcs = ov.pcs || [];
  const label = (name, gpu, extra) => name + (vcCard(gpu) ? ' (' + vcCard(gpu) + ')' : '') + extra;
  const opts = ['<option value="this"' + (k === 'this' ? ' selected' : '') + '>' + esc(label('This device', (ov.thisPc || {}).gpu, (ov.thisEngine || {}).installed ? ' · installed' : '')) + '</option>']
    .concat(pcs.map(p => '<option value="' + esc(p.id) + '"' + (k === p.id ? ' selected' : '') + (p.online ? '' : ' disabled') + '>' +
      esc(label(p.name || p.id, p.gpu, (p.voice && p.voice.installed ? ' · installed' : '') + (p.online ? '' : ' · offline') + (vcCanRun(p, vcModelOf(k)) ? '' : ' · needs updating'))) + '</option>'));
  let h = '<label class="vc-lbl" for="vcSelPc">Run voice on</label>';
  if (pcs.length) h += '<select id="vcSelPc" onchange="vcChoosePc(this.value)">' + opts.join('') + '</select>';
  else h += '<span id="vcSelPc">' + esc(label('This device', (ov.thisPc || {}).gpu, '')) + '</span>';
  return h;
}
function vcModelRow(k, i) {
  const installed = vcInstalledModels(k), cur = i.model;
  const opts = vcModels().filter(m => !m.retired || installed.includes(m.key) || m.key === cur).map(m => '<option value="' + esc(m.key) + '"' + (m.key === cur ? ' selected' : '') + '>' + esc(m.label + (m.isNew ? ' · New' : '') + (installed.includes(m.key) ? ' · installed' : '') + (vcChange && vcChange.k === k && m.key === vcChange.old ? ' · current' : '')) + '</option>').join('');
  const row = vcMRow(cur);
  return '<label class="vc-lbl" for="vcSelModel">Voice</label><select id="vcSelModel" onchange="vcChooseModel(this.value)">' + opts + '</select>' +
    '<div class="lm-muted" style="margin:4px 0 0">' + esc(row.oneLine) + (row.sizeBytes ? ' About ' + vcGb(row.sizeBytes) + ' GB to download.' : '') + '</div>' +
    (row.warning ? mpWarn(row.warning, { cls: 'vc-takewarn' }) : '');
}
function vcStepper(now, finished) {
  let h = '<div class="vc-stp" role="tablist">';
  VC_STEPS.forEach((s, n) => {
    const done = finished || n < now, on = (!finished && n === now) || vcLook === n;
    h += '<button class="vc-st' + (done ? ' done' : '') + (on ? ' now' : '') + '" role="tab" aria-selected="' + on + '"' +
      (done ? ' onclick="vcLookAt(' + n + ')"' : ' tabindex="-1" aria-disabled="true" style="cursor:default"') + '>' +
      '<span class="vc-n">' + (done ? '&#10003;' : n + 1) + '</span><span><b>' + s[0] + '</b><small>' + s[1] + '</small></span></button>';
  });
  return h + '</div>';
}
function vcPhase(k, i) {                        // which step a running install is on: 1 Download, 2 Install
  const j = i.job;
  if (k === 'this') return j.step === 'warmup' ? 2 : 1;
  return j.stage === 'preparing' ? 1 : 2;
}
function vcFailPhase(k, i) { return k === 'this' || i.jobFailStage === 'preparing' ? 1 : 2; }
function vcBarRow(pct, bad) {
  return '<div class="vc-barrow"><div class="vc-bar2"><i style="width:' + pct + '%' + (bad ? ';background:var(--err)' : '') + '"></i></div><span class="vc-pct">' + pct + '%</span></div>';
}
// The numbered steps under the old-NVIDIA-driver sentence (this PC only: the steps are for the PC MultiProxy runs on). One short line each; the first has the link to NVIDIA's own page.
function vcDriverSteps(k, fit) {
  const n = k === 'this' && (fit.flags || []).includes('driver') && vcOv && vcOv.thisPc ? vcOv.thisPc.driverNotice : null;
  if (!n) return '';
  return mpSteps(n.steps.map((s, x) => esc(s) + (x === 0 && n.link ? ' <a class="lm-link" href="' + esc(n.link.url) + '" target="_blank" rel="noopener noreferrer">' + esc(n.link.label) + '</a>.' : '')));
}
function vcGate(k, i) {                         // can "Next: Download" be pressed for this device, and what to tell the player
  const f = vcFit[vcFitKey(k)] || {}, fit = f.fit;
  if (i.hasVoice === false) {
    const uc = ucInline(k, vcShowPc(k));            // a Courier that can take the update gets the button; one that cannot keeps the old advice
    return { ok: false, busy: '', notes: uc.btn
      ? mpWarn('Courier needs update · <code class="mp-wl-v">' + esc(vcShowPc(k)) + '</code> runs an older MultiProxy Courier.' + (uc.text ? ' ' + uc.text : ''), { cls: 'vc-warn', html: true, after: uc.btn })
      : vcWarn('Courier needs update · `' + vcShowPc(k) + '` runs an older MultiProxy Courier. Update it using the newest download, then come back.', { cls: 'vc-warn' }) };
  }
  if (i.online === false) return { ok: false, busy: '', notes: vcWarn("Can't reach " + vcShowPc(k) + ' · `' + vcShowPc(k) + "` isn't answering. It may be asleep or turned off.", { cls: 'vc-warn', err: true }) };
  if (i.canRun === false) { const uc = ucInline(k, vcShowPc(k)); return { ok: false, busy: '', notes: mpWarn('Courier needs update · Courier on <code class="mp-wl-v">' + esc(vcShowPc(k)) + '</code> needs an update.' + (uc.text ? ' ' + uc.text : ''), { cls: 'vc-warn', html: true, after: uc.btn }) }; }
  if (f.loading && !fit) return { ok: false, busy: 'Checking ' + esc(vcPcName(k)) + '…', notes: '' };
  if (!fit) return { ok: false, busy: '', notes: vcWarn(f.error || "Couldn't check that device · MultiProxy couldn't check that device right now. Try again.", { cls: 'vc-warn' }) };
  if (fit.verdict === 'refuse') {
    return { ok: false, busy: '', notes: (fit.reasons || []).map(r => vcWarn(r.replace(/^This device's/, k === 'this' ? "This device's" : k + "'s"), { cls: 'vc-warn', err: true })).join('') + vcDriverSteps(k, fit) +
      ((vcOv.pcs || []).length ? vcWarn("Device can't run voice · Pick another device in **Run voice on**, if you have one.", { cls: 'vc-warn', err: true }) : '') };
  }
  let notes = '';
  if (fit.verdict === 'warn') {
    const tight = vcTight(i, fit);
    if (tight) notes += vcWarn(tight, { cls: 'vc-warn' });
    (fit.warnings || []).filter(w => !/graphics memory/.test(w) || !tight).forEach(w => { notes += vcWarn(k === 'this' ? w : w.replace(/(^| · )This device will/, '$1' + k + ' will'), { cls: 'vc-warn' }); });
    notes += vcDriverSteps(k, fit);
  }
  return { ok: true, busy: '', notes };
}
function vcPaneSetup(k, i) {
  const gate = vcGate(k, i), lic = !!i.licenseOk, ticked = lic || !!vcTick[i.model];       // the box is per voice: ticking one never ticks another
  const mrow = vcMRow(i.model);
  let h = '<div class="vc-fld">' + vcModelRow(k, i) + '</div><div class="vc-fld">' + vcPickRow(k, i) + '</div>' + gate.notes;
  if (k === 'this') h += vcWarn('Shares your graphics card · On this PC, voice shares your card with Skyrim and local models. Another PC keeps memory free.', { cls: 'vc-warn' });
  const read = '<a class="lm-link" href="' + esc(mrow.licenseUrl) + '" target="_blank" rel="noopener noreferrer">Read it</a>' + (mrow.licenseNote ? '<br><span class="lm-muted">' + esc(mrow.licenseNote) + '</span>' : '');
  if (lic) h += '<div class="vc-lic" id="vcLicDone"><span>You accepted the ' + esc(mrow.licenseWho) + ' license' + (mrow.key === 'breeze' ? '' : ' for ' + esc(mrow.label)) + '. ' + read + '</span></div>';      // already accepted: a plain line for this voice only
  else h += '<label class="vc-lic"><input type="checkbox" id="vcTickBox" data-model="' + esc(i.model) + '"' + (ticked ? ' checked' : '') + ' onchange="vcTickChange(this)"><span>I have read and agree to the <a class="lm-link" href="' + esc(mrow.licenseUrl) + '" target="_blank" rel="noopener noreferrer">' + esc(mrow.licenseWho) + ' license</a>.' + (mrow.licenseNote ? ' <span class="lm-muted">' + esc(mrow.licenseNote) + '</span>' : '') +
    '<br><span class="lm-muted">You only need to agree once per voice, and it covers every PC you install ' + esc(mrow.label) + ' on.</span></span></label>';
  const same = !!(vcChange && vcChange.k === k && i.model === vcChange.old);          // changing the voice, but still on the one it has: nothing to download
  h += '<div class="vc-fld"><button class="primary" id="vcNext" data-gate="' + (gate.ok && !same ? 1 : 0) + '"' + (gate.ok && ticked && !same ? '' : ' disabled') + ' onclick="vcNext(\'' + jsq(k) + '\')">Next: Download</button>' +
    (vcChange && vcChange.k === k ? '<button class="ghost" onclick="vcChangeCancel()">Cancel</button>' : '') +
    (same ? '<span class="lm-muted">Pick a different voice to change to.</span>' : (gate.busy ? '<span class="lm-muted">' + gate.busy + '</span>' : '')) + '</div>';
  return h;
}
function vcPaneDownload(k, i) {
  const j = i.job;
  let label, done, total;
  if (k === 'this') {
    const modelBytes = vcOv.modelBytes || 0, engineBytes = Math.max(0, j.total - modelBytes);
    if (j.step === 'engine') { done = j.done; total = engineBytes; label = 'Voice engine'; }
    else { done = Math.max(0, j.done - engineBytes); total = modelBytes; label = i.modelName + ' model'; }
  } else { done = j.done; total = j.total; label = i.modelName + ' files'; }
  const pct = total ? Math.min(100, Math.round(done * 100 / total)) : 0;
  const rate = vcSpeedEta(k, j.done, j.total, j.speed);
  const left = j.left ? ' · ' + j.left : '';                // worded and measured by the server (download_meter.py): nothing until the speed is known
  return '<p class="vc-lead">' + label + (total ? ' (' + vcGb(total) + ' GB) · ' + vcGb(done) + ' of ' + vcGb(total) + ' GB' + left : '') + '</p>' + vcBarRow(pct) +
    (rate ? '<div class="lm-muted">' + rate + '</div>' : '') +
    '<div class="vc-fld"><button class="ghost" onclick="vcPause(\'' + jsq(k) + '\')">Pause</button><button class="ghost" onclick="vcCancel(\'' + jsq(k) + '\')">Cancel</button>' +
    '<span class="lm-muted">You can leave this page. It keeps going and moves on to Install by itself.</span></div>';
}
function vcPanePaused(k, i) {
  const part = ((vcOv.downloads || {}).partials || [])[0];
  return '<p class="vc-lead">Paused' + (part ? ' · ' + vcGb(part.size) + ' GB downloaded' : '') + '</p>' +
    '<div class="vc-fld"><button class="primary" onclick="vcResume(\'' + jsq(k) + '\')">Resume</button><button class="ghost" onclick="vcStopPause(\'' + jsq(k) + '\')">Cancel</button>' +
    '<span class="lm-muted">Your download progress is saved.</span></div>';
}
function vcPaneInstall(k, i) {
  const j = i.job;
  if (k !== 'this' && j.stage === 'copying') {
    const pct = j.total ? Math.min(100, Math.round(j.done * 100 / j.total)) : 0;
    return '<p class="vc-lead">Copying from this device to ' + esc(vcShowPc(k)) + '…</p>' + vcBarRow(pct) +
      '<div class="vc-fld"><button class="ghost" onclick="vcCancel(\'' + jsq(k) + '\')">Cancel</button></div>';
  }
  return '<p class="vc-lead">Installing on ' + (k === 'this' ? 'this device' : esc(vcShowPc(k))) + '...</p>';
}
function vcPaneBad(k, i) {
  let h = '';
  if (k !== 'this' && vcFailPhase(k, i) === 2) h += '<p class="vc-lead">Copying from this device to ' + esc(vcShowPc(k)) + '…</p>' + vcBarRow(100, true);
  h += vcWarn('Download failed safety check · `' + i.jobBad + "` doesn't match the official release and may be damaged.", { cls: 'vc-warn', err: true }) +
    '<div class="vc-fld"><button class="primary" onclick="vcRedownload(\'' + jsq(k) + '\', \'' + jsq(i.jobBad) + '\')">Download it again</button>' +
    '<button class="ghost" onclick="vcDismissBad(\'' + jsq(k) + '\')">Cancel</button></div>';
  return h;
}
function vcCopyIcon(btn) {
  const v = (document.getElementById('vcAddr') || {}).textContent || '';
  try { navigator.clipboard.writeText(v); } catch (e) {}
  const o = btn.innerHTML; btn.textContent = 'Copied'; setTimeout(() => { btn.innerHTML = o; }, 1200);
}
const VC_COPY_SVG = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V6a2 2 0 0 1 2-2h9"/></svg>';
function vcPaneDone(k, i) {
  const msg = k === 'this' ? esc(i.modelName) + ' is set up on this device.' : 'The remote device (' + esc(vcShowPc(k)) + ') is set up to run ' + esc(i.modelName) + '.';
  return '<p class="vc-lead">' + vcDot('on') + '<b>' + msg + '</b></p>' +
    vcStepsCard('done:' + k, 'How to connect SkyrimNet', vcSnSteps(i, 'the address above', true), true, { id: 'vcAddr', text: vcOv.address });
}
function vcPaneLook(k, i, n) {
  const where = k === 'this' ? 'this device' : esc(vcShowPc(k));
  if (n === 0) return '<p class="vc-lead">Voice runs on <b>' + where + '</b>. The license is accepted.</p>';
  if (n === 1) return '<p class="vc-lead">The voice files are downloaded and saved on this device.</p>';
  return '<p class="vc-lead">Installed on <b>' + where + '</b>.</p>';
}
function vcKeptSteps() {
  const offer = vcOv.moveOffer;
  let h = '<div class="vc-kept"><span class="lm-muted">MultiProxy keeps downloads on this PC so it can send them to your other devices.</span>' +
    '<div class="vc-fld" style="margin-top:6px"><code>' + esc(vcOv.downloadsFolder || '') + '</code><button class="ghost" onclick="vcOpenKept()">Open folder</button>' +
    '<button class="ghost" onclick="vcChangeKept()">Change folder…</button></div>';
  if (offer) h += '<div class="vc-warn" style="margin-top:10px"><span><b>Move kept downloads?</b> · Move your kept voice downloads to <code>' + esc(offer.to) + '</code>?</span></div>' +
    '<div class="vc-inline" style="margin-top:6px"><button class="primary" onclick="vcMoveKept(true)">Move</button><button class="ghost" onclick="vcMoveKept(false)">Not now</button></div>';
  return h + '</div>';
}
function vcTrack(k, i) {                        // remember an install we watched run, so the card can end on "set up" instead of jumping to the running card
  if (i.job) { vcWas[k] = true; return; }
  if (vcWas[k]) {
    if (i.installed) { vcFinished[k] = true; delete vcWas[k]; }
    else if (!i.jobDone) delete vcWas[k];
  }
  if (!i.installed && !vcWas[k]) delete vcFinished[k];
}
function vcWantSteps(k, i) {
  return !!((vcChange && vcChange.k === k) || i.job || i.jobBad || vcFinished[k] || (vcWas[k] && i.jobDone) || (!i.installed && !['starting', 'getting_ready', 'unreachable'].includes(i.state)));
}
// A failed install, on every step: the red line, why it failed when that is known, and the Log button for the device the install was for.
function vcFailLine(k, i) {
  const why = i.jobReason ? vcWarn("Install didn't finish · `" + i.modelName + "` didn't finish installing on `" + vcPcName(k) + '`: ' + String(i.jobReason).replace(/\.\s*$/, '') + '.', { cls: 'vc-why', err: true }) : '';
  return '<div class="vc-failed" style="margin:0 0 10px"><div class="vc-inline">' + vcWarn(vcLead('Install failed', i.jobError), { cls: 'vc-grow', err: true }) +
    '<button onclick="vcOpenLog(\'' + jsq(k) + '\')">Log</button></div>' + why + '</div>';
}
function vcSteps(k, i) {
  const finished = !!(vcFinished[k] || (vcWas[k] && i.jobDone && !i.job));
  let now, pane;
  if (finished) { now = 3; pane = vcPaneDone(k, i); }
  else if (i.job) { now = vcPhase(k, i); pane = now === 1 ? vcPaneDownload(k, i) : vcPaneInstall(k, i); }
  else if (i.jobBad) { now = vcFailPhase(k, i); pane = vcPaneBad(k, i); }
  else if (vcPaused[k]) { now = 1; pane = vcPanePaused(k, i); }
  else { now = 0; pane = vcPaneSetup(k, i); }
  const sig = k + ':' + now + (finished ? 'f' : '');
  if (sig !== vcSig) { vcSig = sig; vcLook = null; }
  if (vcLook !== null && (finished || vcLook < now)) pane = vcPaneLook(k, i, vcLook); else vcLook = null;
  let h = vcStepper(now, finished);
  if (finished && vcLook === null && i.installed) return h;          // set up: the running card below says so once, and holds the steps for SkyrimNet
  h += '<div class="vc-pane">';
  if (!i.job && !finished && i.jobError && !i.jobBad) h += vcFailLine(k, i);
  if (vcNote && !finished) h += vcNote.indexOf(' · ') > 0 ? vcWarn(vcNote, { attrs: 'style="margin:0 0 10px"' }) : '<div class="lm-muted" style="margin:0 0 10px">' + esc(vcNote) + '</div>';
  h += pane + '</div>';
  if (!finished && now <= 1) h += vcKeptSteps();
  return h;
}
function vcKept() {
  const d = vcOv.downloads || {}, kept = d.totalBytes || 0, offer = vcOv.moveOffer;
  let h = '<div class="vc-sub"><div class="vc-meta" style="margin-left:0"><b>Downloads on this PC: ' + (kept > 0 ? vcGb(kept) + ' GB' : 'none yet') + '.</b></div>' +
    '<div class="vc-meta" style="margin-left:0"><code>' + esc(vcOv.downloadsFolder || '') + '</code></div>';
  if (!(vcOv.thisEngine || {}).install || (vcOv.thisEngine.install || {}).state !== 'running') {
    (d.partials || []).forEach(p => { h += '<div class="vc-meta" style="margin-left:0">Half-downloaded: ' + esc(p.name) + ' (' + vcGb(p.size) + ' GB). It carries on next time you set it up.</div>'; });
  }
  h += '<div class="vc-inline" style="margin-top:8px"><button class="ghost" onclick="vcOpenKept()">Open folder</button><button class="ghost" onclick="vcChangeKept()">Change folder…</button></div>';
  if (offer) h += '<div class="vc-warn" style="margin-top:10px"><span><b>Move kept downloads?</b> · Move your kept voice downloads to <code>' + esc(offer.to) + '</code>?</span></div>' +
    '<div class="vc-inline" style="margin-top:6px"><button class="primary" onclick="vcMoveKept(true)">Move</button><button class="ghost" onclick="vcMoveKept(false)">Not now</button></div>';
  return h + '</div>';
}
function vcOpenKept() { vcDo(() => lmPost('/config/voice/downloads/open-folder')); }
async function vcChangeKept() {
  vcMenu = false;
  try {
    const r = await lmPost('/config/settings/pick-folder', { what: 'voicedownloads' });
    if (r && r.path) await lmPost('/config/voice/folders', { downloadsFolder: r.path });
  } catch (e) { vcErr = e.message; }
  await vcLoad();
}
function vcMoveKept(go) {
  vcDo(async () => {
    const d = await lmPost('/config/voice/downloads/move', { move: go });
    vcNote = go ? (d.left ? 'Some files stayed put · Moved ' + d.moved + ' file(s); ' + d.left + ' couldn\'t be checked and stayed where they were.' : '') : '';
  });
}
function vcFacts(i) {
  return i.state === 'ready' && i.busyLabel ? i.busyLabel + '.' : '';          // (the state itself is the pill: "Ready")
}
// Breeze only: the sound it runs with, in the director's words ("Breeze on MSI using Standard voice"). Nothing when the device did not say which (an older Courier, not answered yet, last known state):
// never a guess. It is the same saved value the "How it should sound" choice reads (i.take, from the engine's take_key).
// While the voice restarts for a choice just made there (vcTakeSwitch), it reads "switching to Standard voice" until it is ready again (director 2026-12-02); a plain start keeps the plain words.
function vcUsing(i, k) {
  const t = i.activeModel === 'breeze' && i.take ? (i.takes || []).find(x => x.key === i.take) : null;
  if (!t || !t.label) return '';
  const sw = vcTakeSwitchOf(k, i);
  return (sw && sw.to === i.take && (i.state === 'starting' || i.state === 'getting_ready') ? 'switching to ' : '') + t.label + ' voice';
}
// The switch a choice made here is still in (null once the voice is ready on the new choice, or it failed): the device saves the new choice before the restart, so while it
// restarts its own `take` already names the new one.
function vcTakeSwitchOf(k, i) {
  const sw = k != null ? vcTakeSwitch[k] : null;
  if (!sw) return null;
  const restarting = i.state === 'starting' || i.state === 'getting_ready';
  if (sw.to === i.take && !restarting && (i.state !== 'stopped' || !sw.posting)) { delete vcTakeSwitch[k]; return null; }          // ready (or stopped for good) on the new choice
  return sw;
}
function vcHowFold(k, i) {          // "How to connect SkyrimNet": the fold line is the heading, with the address and its copy icon right beside it; open by itself when the voice is not ready, kept as the person left it when it is (steps_ui.py's one fold rule)
  return mpCard(vcSnSteps(i, 'the address above', true), { title: 'How to connect SkyrimNet', cls: 'vc-fold', fold: { key: 'voice:' + k, auto: i.state !== 'ready' && !vcTakeSwitchOf(k, i) && !vcStrSwitching(), redraw: 'vcRender()', chip: mpChip('vcAddr', vcOv.address) } });
}
function vcStrSwitching() { return !!(vcOv && vcOv.streaming && vcOv.streaming.state === 'switching'); }          // (a restart for Streaming or Standard voice never opens and closes the fold)
// Any other set of steps on this tab: the same card as the voice card's, fold line as its heading, the address chip beside it (steps_ui.py).
function vcStepsCard(key, title, items, auto, addr) {
  return mpCard(items, { title: title, cls: 'vc-fold', fold: { key: key, auto: auto, redraw: 'vcRender()', chip: addr ? mpChip(addr.id, addr.text) : '' } });
}
// How SkyrimNet talks to MultiProxy, on the engine line of the voice in use (director 2026-12-03): "Switching to Streaming…" while the voice restarts for that choice, then
// "Streaming · Most natural voice". Nothing when the choice is not there to make (not Breeze, not the device in use, streaming not possible here). The choice
// already names the new mode while it restarts; a failed restart puts the old one back (voice_streaming.py), so the line shows the old mode again by itself.
function vcStrMode(k, i) {
  const c = vcOv && vcOv.streaming;
  if (!c || !c.visible || !c.available || i.activeModel !== 'breeze' || k !== (vcOv.location || 'this')) return null;
  const mode = c.choice === 'streaming' ? 'Streaming' : 'Standard';
  return { switching: c.state === 'switching', text: c.state === 'switching' ? 'Switching to ' + mode + '…' : mode };
}
// The running card's line under its title: a line with a lead-in is the warning line (red when the voice is down); a plain status ("Not ready") keeps its plain look.
function vcRunLine(s, err) { return String(s || '').indexOf(' · ') > 0 ? vcWarn(s, { tag: 'span', err: !!err }) : vcRich(s); }
function vcRunningCard(k, i, finished) {
  const where = k === 'this' ? '' : ' on ' + vcShowPc(k), sm = vcStrMode(k, i), using = vcUsing(i, k);
  const choice = !sm ? using : sm.switching ? sm.text : sm.text + (using ? ' · ' + using : '');
  let dot = 'on', text = '';
  if (i.state === 'ready') { text = vcFacts(i); }
  else if (i.state === 'stopped') { dot = 'idle'; }
  else if (i.state === 'starting' || i.state === 'getting_ready') { dot = 'warn'; }          // (the button says it, and turns while it does: no line repeating it)
  else if (i.state === 'too_slow') { dot = 'warn'; text = vcRunLine(i.detail || "Too slow for live talk · This graphics card can't keep up with live talk."); }
  else if (i.state === 'unreachable') { dot = 'off'; text = vcRunLine(i.detail || ("Can't reach " + k + ' · `' + k + "` isn't answering right now."), true); }
  else if (i.state === 'died') {
    dot = 'off';
    text = vcRunLine(i.detail || ('Voice stopped · `' + i.modelName + '` stopped running.'), true);
  } else { dot = 'off'; text = vcRunLine(i.detail || i.label || ('Voice problem · `' + i.modelName + '` ran into a problem.'), true); }
  if (sm && sm.switching) dot = 'warn';          // (amber for the whole switch, as for any start)
  const canStart = ['stopped', 'died', 'error'].includes(i.state);
  let btns = '';
  const busy = vcBusy[k] || (i.state === 'starting' || i.state === 'getting_ready' ? 'start' : '');          // the call still running, or the engine starting (the real state)
  if (busy === 'start') btns += '<button class="vc-go vc-busy" disabled>Starting...</button>';
  else if (busy === 'stop') btns += '<button class="ghost vc-go vc-busy" disabled>Shutting down...</button>';
  else if (canStart) btns += '<button class="vc-go" onclick="vcAct(\'' + jsq(k) + '\', \'start\')">Start</button>';
  if (i.state === 'ready' && !busy) btns += vcTestButtons();                       // the one filled button while it runs
  if (!busy && !canStart && i.state !== 'unreachable') btns += '<button class="ghost vc-shut" onclick="vcAct(\'' + jsq(k) + '\', \'stop\')">Shut down</button>';
  if (i.state === 'died' && k === 'this') btns += '<button class="ghost" onclick="vcOpenFolder()">Open folder</button>';
  if (i.state === 'too_slow') btns += '<button onclick="vcStartMove()">Move to another device</button>';
  btns += '<span class="vc-menu-wrap"><button class="ghost" onclick="vcToggleMenu(event)" aria-label="More">⋯</button>' + (vcMenu ? vcMenuHtml(k, i) : '') + '</span>';
  let h = '<div class="vc-runbar"><div class="vc-row"><div class="vc-grow"><div class="vc-title"><div class="vc-nm" title="' + esc(vcMN(i.activeModel) + where + (choice ? ' · ' + choice : '')) + '">' + vcDot(dot, i.label || '') + '<b>' + esc(vcMN(i.activeModel)) + '</b>' + esc(where) +
    (choice ? '<span class="vc-v"> · ' + esc(choice) + '</span>' : '') + '</div></div>' + (text ? '<div class="vc-meta">' + text + '</div>' : '') + '</div><div class="vc-btns">' + btns + '</div></div></div>';
  if (i.state === 'ready' && typeof qlLine === 'function') h += qlLine();          // "Why is it quiet?" (quiet_line_ui.py): one fixed-height line, empty when all is quiet
  if (k !== 'this' && i.state === 'unreachable' && i.online === false) h += '<div class="vc-meta">Waiting for ' + esc(vcShowPc(k)) + ' to come online</div>';          // (said whatever else is true of the device: it is what the person is waiting for)
  if (k !== 'this' && !i.autostart) h += '<div class="vc-warn"><span><b>Won\'t start on its own</b> · Select <a onclick="vcAuto(true, \'' + jsq(k) + '\')">Start when MultiProxy starts</a> to launch it automatically.</span></div>';
  if (vcNote) h += vcNote.indexOf(' · ') > 0 ? vcWarn(vcNote, { cls: 'vc-warn' }) : '<div class="vc-meta">' + esc(vcNote) + '</div>';
  if (vcCarry) h += vcWarn(vcCarry, { cls: 'vc-warn' });
  if (i.state === 'starting' || i.state === 'getting_ready') vcTest.warn = '';          // a test's "isn't running" is stale once it starts: the button says Starting... (director 2026-12-02)
  if (vcTest.busy) { /* the Test button itself says "Testing" while a line is made (no extra line: it made the page jump) */ }
  else if (vcTest.warn) h += vcWarn(vcTest.warn, { cls: 'vc-warn' });
  else if (vcTest.note) h += '<div class="vc-meta">' + vcPlain(vcTest.note) + '</div>';
  const ask = (vcOv.status || {}).askedModel;
  if (ask) h += '<div class="vc-meta">SkyrimNet asked for ' + esc(ask.asked) + '; ' + esc(ask.answered) + ' answered.</div>';
  if (vcMoving) h += vcMovePicker(k);          // only when asked: from the menu, or the "too slow" button; it sits right under the status row
  h += vcHowFold(k, i);
  h += vcTakesBlock(k, i);
  h += typeof heStrengthBlock === 'function' ? heStrengthBlock(k, i) : '';          // Emotion strength + Hear emotions (voice_emotions.py), on the Breeze card
  if (vcOv.tagsSwitchedOn) h += '<p class="lm-muted">✓ "My NPCs use the Higgs voice engine" was switched on for you in Settings.</p>';
  return h;
}
// The Test button: one short line made with the installed voice, the way SkyrimNet's lines are, and played right here. A small choice of clip shows only when the player has
// more than one of their own.
function vcTestButtons() {
  const own = ((vcClips && vcClips.clips) || []).filter(c => c.source === 'yours' && c.supported);
  let h = '';
  if (own.length > 1) {
    const cur = own.some(c => c.voice === vcTestVoice) ? vcTestVoice : own[0].voice;
    h += '<select id="vcSelTest" aria-label="Voice clip for the test" onchange="vcTestVoice = this.value">' + own.map(c => '<option value="' + esc(c.voice) + '"' + (c.voice === cur ? ' selected' : '') + '>' + esc(c.voice) + '</option>').join('') + '</select>';
  }
  return h + '<button' + (vcTest.busy ? ' disabled' : '') + ' onclick="vcTestRun()">' + (vcTest.busy ? 'Testing' : 'Test') + '</button>';
}
async function vcTestRun() {
  if (vcTest.busy) return;
  const own = ((vcClips && vcClips.clips) || []).filter(c => c.source === 'yours' && c.supported);
  const voice = own.some(c => c.voice === vcTestVoice) ? vcTestVoice : (own[0] ? own[0].voice : '');
  vcTest = { busy: true, note: '', warn: '' }; vcRender();
  const failed = "Voice test failed · The voice couldn't speak a line. Click **Log** to see why.";
  try {
    const r = await fetch('/config/voice/test', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ voice }) });
    if (r.ok && /audio/.test(r.headers.get('Content-Type') || '')) {
      const blob = await r.blob();
      vcTest = { busy: false, note: '', warn: '' };
      if (vcAudio) { try { vcAudio.pause(); } catch (e) {} }
      vcPlaying = '';
      const url = URL.createObjectURL(blob);
      vcAudio = new Audio(url);
      vcAudio.onended = vcAudio.onerror = () => { try { URL.revokeObjectURL(url); } catch (e) {} };
      try { await vcAudio.play(); } catch (e) { vcTest = { busy: false, note: '', warn: "Browser playback failed · Couldn't play the test line in this browser." }; }
    } else {
      const d = await r.json().catch(() => ({}));
      // 503 = the voice isn't running or its PC isn't answering: the card's dot and buttons already say so, and a line here outlived the restart (director 2026-12-02)
      vcTest = d.needsClip ? { busy: false, note: d.detail || 'Clip needed to test · Add a voice clip below to test it.', warn: '' } : { busy: false, note: '', warn: r.status === 503 ? '' : (d.detail || failed) };
      if (r.status === 503) vcLoad();
    }
  } catch (e) { vcTest = { busy: false, note: '', warn: failed }; }
  vcRender();
}
function vcMenuHtml(k, i) {
  const kept = (vcOv.downloads && vcOv.downloads.totalBytes) || 0;
  const frees = k === 'this' ? (vcOv.uninstallFreesBytes || 0) : 0;
  let h = '<div class="vc-menu" onclick="event.stopPropagation()">';
  if (i.state !== 'unreachable') h += '<button onclick="vcMenu = false; vcOpenLog(\'' + jsq(k) + '\')">Log</button><button onclick="vcMenu = false; vcOpenOutput(\'' + jsq(k) + '\')">Engine output</button>';
  h += '<button onclick="vcAskChange(\'' + jsq(k) + '\')">Change voice (model)…</button>';
  h += '<button onclick="vcAuto(' + (i.autostart ? 'false' : 'true') + ', \'' + jsq(k) + '\')" title="' + esc(vcMN(vcActiveModel(k))) + ' starts automatically when MultiProxy starts.">' + (i.autostart ? '✓ ' : '') + 'Start when MultiProxy starts</button>';
  h += '<button onclick="vcCheckEngine(\'' + jsq(k) + '\')">Check for an update</button>';
  if ((vcOv.pcs || []).length) h += '<button onclick="vcStartMove()">Move to another device</button>';
  if (kept > 0) h += '<button onclick="vcAskClear()">Clear kept downloads (' + vcGb(kept) + ' GB)</button>';
  h += '<button onclick="vcAskUninstall(\'' + jsq(k) + '\')">Uninstall' + (frees ? ' (frees ' + vcGb(frees) + ' GB)' : '') + '</button>';
  return h + '</div>';
}
function vcMovePicker(k) {
  const ov = vcOv;
  const rows = [{ id: 'this', name: 'This device', gpu: (ov.thisPc || {}).gpu, installed: (ov.thisEngine || {}).installed, online: true }]
    .concat((ov.pcs || []).map(p => ({ id: p.id, name: p.name || p.id, gpu: p.gpu, installed: p.voice && p.voice.installed, online: p.online, hasVoice: vcCanRun(p, vcActiveModel(ov.location || 'this')) ? p.hasVoice : false })))
    .filter(r => r.id !== ov.location);
  let h = '<div class="vc-move" id="vcMovePanel"><div class="vc-kick">Move the voice</div><b>Move to another device</b><p class="lm-muted" style="margin:2px 0 8px">SkyrimNet\'s settings won\'t need to change.</p>';
  rows.forEach(r => {
    const note = r.online && r.hasVoice === false ? ' <span class="lm-muted">· needs updating</span>' : '';          // (a grey dot says offline: no words)
    h += '<div class="vc-drow"><div class="vc-grow">' + vcDot(r.online ? 'on' : 'idle') + '<b>' + esc(r.name) + '</b>' + (vcCard(r.gpu) ? ' <span class="lm-muted">· ' + esc(vcCard(r.gpu)) + '</span>' : '') +
      note + '</div><button' + (!r.online || r.hasVoice === false ? ' disabled' : '') + ' onclick="vcMoveTo(\'' + jsq(r.id) + '\')">' + (r.installed ? 'Use it' : 'Set it up…') + '</button></div>';
  });
  return h + '<div class="vc-ft"><button class="ghost" onclick="vcMoving = false; vcRender()">Cancel</button></div></div>';
}
// ---- How it should sound (Breeze): Quickest, Standard, More natural, Most natural. Words and rounded numbers: design/mockup-breeze-sound-choice.html (revision 2); they come from the
// server's table (voice_engine.py, Take), so this script only lays them out. A choice whose file is not on the device downloads first (the voice keeps running as it is), then the
// voice restarts once; a failed download keeps the old choice and says so. ----
let vcTakePick = {}, vcTakeFit = {};              // device -> the choice just clicked, until the device says it; 'device|choice' -> { fit, at } (the memory check of the choice in use)
let vcTakeSwitch = {};                            // device -> { to, posting }: a choice made here, until the voice is ready on it (the card's title says "switching to ..." while it restarts: vcUsing)
function vcTakeGb(b) { return vcGb(b) + ' GB'; }          // (the sizes of the files count like the rest of this tab, the way Windows Explorer does: 4,459,531,840 bytes is 4.2 GB)
function vcWantTakeFit(k, i) {
  if (!i.take || i.activeModel !== 'breeze' || !i.installed || i.online === false) return;
  const fk = k + '|' + i.take, f = vcTakeFit[fk];
  if (f && (f.loading || Date.now() - f.at < 15000)) return;
  vcTakeFit[fk] = { ...(f || {}), loading: true, at: f ? f.at : 0 };
  const done = fit => { vcTakeFit[fk] = { fit, at: Date.now() }; vcRender(); };
  const url = k === 'this' ? '/config/voice/take-fit?take=' : '/config/voice/pc-take-fit?id=' + encodeURIComponent(k) + '&take=';
  fetch(url + encodeURIComponent(i.take)).then(r => r.json()).then(d => done(d && d.verdict ? d : null), () => done(null));
}
const VC_TAKES_OLD = '` before changing how Breeze sounds. Press **Update Courier** in **Overview**, then try again.';
function vcTakesOldText(k) {          // the one amber line for a device whose Courier is too old to change how Breeze sounds ('' for this PC, a current Courier, or one that has not answered)
  const i = vcOv ? vcInfo(k) : null;
  return i && i.takesOld && i.activeModel === 'breeze' ? 'Courier needs update · Update Courier on `' + vcShowPc(k) + VC_TAKES_OLD : '';
}
function vcTakesBlock(k, i) {
  const old = vcTakesOldText(k);
  if (old && i.installed) return '<div class="vc-sub vc-takes"><div class="vc-lab">How it should sound</div>' + vcWarn(old, { cls: 'vc-takewarn' }) + '</div>';
  const takes = i.takes || [];
  if (!takes.length || i.activeModel !== 'breeze' || !i.installed) return '';
  const tj = i.takeJob, running = !!(tj && tj.state === 'running');
  if (vcTakePick[k] && (vcTakePick[k] === i.take || (tj && tj.state === 'error'))) delete vcTakePick[k];
  const pending = running ? tj.take : (vcTakePick[k] || ''), on = pending || i.take;
  const fit = ((vcTakeFit[k + '|' + i.take] || {}).fit) || null;
  const nameOf = key => (takes.find(t => t.key === key) || {}).label || '';
  const switching = !!pending && pending !== i.take;          // another take is being fetched or switched to (the green border alone marks the one still running; no "In use" pill, director 2026-12-02)
  // The green in-use border stays on the sound the voice really runs until it is ready on the new one, then moves by itself; only the radio moves at the click (director 2026-12-02).
  const sw = vcTakeSwitchOf(k, i), live = sw && sw.to === i.take && sw.from ? sw.from : i.take;
  let h = '<div class="vc-sub vc-takes"><div class="vc-lab">How it should sound</div>' +
    '<div class="vc-tkcols"><span></span><span>Choice</span><span class="r">Speed</span><span class="r">Graphics memory</span><span class="r">Download</span></div><div class="vc-tklist">';
  takes.forEach(t => {
    const sel = t.key === on, inUse = t.key === live;
    const cls = 'vc-tk' + (inUse ? ' run' : '') + (running ? ' dis' : '');
    const dl = t.needsDownloadBytes ? '<span class="spec r sub" data-l="Download">+' + vcTakeGb(t.downloadBytes) + '</span>' : '<span class="spec r sub" data-l="Download">&#10003; Downloaded</span>';
    h += '<label class="' + cls + '"><input type="radio" name="vcTake-' + esc(k) + '" value="' + esc(t.key) + '"' + (sel ? ' checked' : '') + (running ? ' disabled' : '') +
      ' onchange="vcChooseTake(\'' + jsq(k) + '\', \'' + jsq(t.key) + '\')"><div><div class="vc-tkname"><b>' + esc(t.label) + '</b></div><div class="d">' + esc(t.oneLine) + '</div></div>' +
      '<span class="spec r" data-l="Speed">' + esc(t.speed) + '</span><span class="spec r" data-l="Graphics memory">' + esc(t.memory) + '</span>' + dl;
    if (running && t.key === tj.take) {
      const pct = tj.total ? Math.min(100, Math.round(tj.done * 100 / tj.total)) : 0;
      h += '<div class="vc-tkprog">' + vcBarRow(pct) + '<div class="vc-tkline"><span>Downloading ' + vcTakeGb(tj.done) + ' of ' + vcTakeGb(tj.total) + (tj.left ? ' · ' + esc(tj.left) : '') + '</span>' +
        '<span class="vc-tkbtns"><button class="ghost" onclick="vcTakeCancel(\'' + jsq(k) + '\')">Cancel</button></span></div></div>';
    } else if (!running && tj && tj.state === 'error' && t.key === tj.take) {
      h += '<div class="vc-tkprog"><div class="vc-tkline">' + vcWarn(vcLead("Couldn't switch take", tj.error) + ' MultiProxy is still using `' + nameOf(i.take) + '`.', { tag: 'span', cls: 'vc-grow', err: true }) +
        '<span class="vc-tkbtns"><button onclick="vcOpenLog(\'' + jsq(k) + '\')">Log</button>' + (tj.badFile ? '<button class="primary" onclick="vcChooseTake(\'' + jsq(k) + '\', \'' + jsq(t.key) + '\', true)">Download it again</button>' : '') + '</span></div></div>';
    } else if (sel && !running && fit && (fit.flags || []).includes('vram') && (fit.warnings || []).length) {
      h += '<div class="vc-tkprog">' + mpWarn(fit.warnings[0], { cls: 'vc-takewarn' }) + '</div>';
    }
    h += '</label>';
  });
  return h + '</div>' +
    '<div class="vc-info"><span>The creator recommends a graphics card with 12 GB of memory or more for Breeze.</span><a class="vc-ext" href="https://huggingface.co/BreezeBlue/Breeze-TTS-2" target="_blank" rel="noopener noreferrer">Breeze model page <span aria-hidden="true">&#8599;</span></a></div></div>';
}
function vcChooseTake(k, key, again) {
  vcMenu = false; vcNote = '';
  const ae = document.activeElement; if (ae && ae.blur) ae.blur();          // (a focused radio would hold the card back from redrawing: the same as vcStrPick)
  const i = vcInfo(k);
  if (!i || (key === i.take && !again)) { delete vcTakePick[k]; vcRender(); return; }
  vcTakePick[k] = key;
  const sw = vcTakeSwitch[k] = { to: key, from: i.take, posting: true };
  vcRender();
  vcDo(async () => {
    try { await (k === 'this' ? lmPost('/config/voice/take', { take: key, again: !!again }) : lmPost('/config/voice/pc/take', { id: k, take: key, again: !!again })); }
    catch (e) { delete vcTakePick[k]; if (vcTakeSwitch[k] === sw) delete vcTakeSwitch[k]; throw e; }
    finally { sw.posting = false; }
  });
}
function vcTakeCancel(k) { vcDo(() => k === 'this' ? lmPost('/config/voice/cancel') : lmPost('/config/voice/pc/cancel', { id: k })); }
function vcRender() {
  const box = document.getElementById('vcBody');
  if (!box) return;
  const ae = document.activeElement;
  if (ae && ae.id && /^vcSel/.test(ae.id) && !vcSwitching) return;                 // an open drop-down would close if the card were rebuilt under it (a choice just made has closed it: vcBlur)
  if (ae && ae.closest && ae.closest('#vcBody') && ae.tagName === 'INPUT') return;      // and so would the address someone is selecting to copy
  if (!vcOv) { box.innerHTML = vcErr === 'LOAD' ? vcWarn("Can't reach voice status · Couldn't read Higgs voice's state. Check that MultiProxy is still running.", { err: true }) : '<div class="lm-muted">Looking at your devices…</div>'; return; }
  const k = vcShownKey(), i = vcInfo(k) || vcInfo(vcOv.location) || vcInfo('this');
  vcTrack(i.key, i);
  const stepped = vcWantSteps(i.key, i);
  let body;
  if (vcSwitching) body = (stepped ? vcSteps(i.key, i) : '<div class="vc-fld">' + vcModelRow(i.key, i) + '</div><div class="vc-fld">' + vcPickRow(i.key, i) + '</div>') + vcSwitchingRow(i);
  else if (stepped) body = vcSteps(i.key, i) + (i.installed ? vcRunningCard(i.key, i, true) : '');
  else body = vcRunningCard(i.key, i);
  if (vcSwitchWarn && !vcSwitching) body = vcWarn(vcSwitchWarn, { cls: 'vc-warn' }) + body;
  box.innerHTML = '<div class="card vc-c" id="vcMainCard" onclick="if (vcMenu) { vcMenu = false; vcRender(); }"><div class="vc-ch"><div><h3 class="vc-ct">Voice</h3>' +
    '<div class="vc-csub">Give your NPCs a voice that runs on your local PC or another device. Choose Higgs, Qwen3-TTS, VoxCPM2, MOSS-TTS Nano, or Breeze.</div></div>' + (typeof wvLink === 'function' ? wvLink() : '') + '</div>' +
    '<div class="vc-bd">' + mpCard(VC_HOW, { title: 'Start here', tag: 'h3', name: 'voice' }) +
    (vcErr && vcErr !== 'LOAD' ? vcWarn(vcLead('Voice action failed', vcErr), { err: true, attrs: 'style="margin:0 0 10px"' }) : '') + body + (i.key === 'this' && !stepped ? vcKept() : '') + '</div></div>' +
    (!i.job && i.installed && typeof rvCard === 'function' ? rvCard() : '') +          // Ready voices (ready_voices_ui.py): drawn only while a voice that keeps prepared voices runs
    vcStreamCard() + vcInworldCard() + vcSttCard() + (!i.job && i.installed ? vcClipsCard() : '');
  if (typeof wvAfterRender === 'function') wvAfterRender();          // (voice_which.py: a voice picked in the Which voice? pop-up carries on from here)
}

// ---- actions ----
let vcBusy = {};                 // device -> 'start' | 'stop' while that button's call is still running
async function vcDo(fn) {
  vcErr = '';
  try { await fn(); } catch (e) { vcErr = e.message; }
  await vcLoad();
}
// A choice in a drop-down: the box keeps the focus after it closes, and the card is not redrawn under a focused drop-down, so without this the line under the box
// stayed on the old voice until the player clicked elsewhere.
function vcBlur() { const ae = document.activeElement; if (ae && ae.id && /^vcSel/.test(ae.id) && ae.blur) ae.blur(); }
function vcSwitchingRow(i) {
  const s = vcSwitching, to = s.kind === 'model' ? vcMN(s.model) : vcShowPc(s.pc);
  return '<div class="vc-row"><div class="vc-grow">' + vcDot('warn') + '<b>' + esc(vcMN(vcActiveModel(i.key))) + '</b>' + (i.key === 'this' ? '' : ' on ' + esc(vcShowPc(i.key))) + '<div class="vc-meta">Switching to ' + esc(to) + '…</div></div></div>';
}
// Run a change on a device: the screen shows the new choice and "Switching..." at once; when the device answers the card settles, and when it fails or does not
// answer in time, the box and the line go back to what the device really uses and one warning says so.
async function vcSwitchRun(sw, fn) {
  vcMenu = false; vcNote = ''; vcErr = ''; vcSwitchWarn = '';
  const k0 = vcShownKey();
  sw.was = { pc: k0, model: vcActiveModel(k0) };
  vcBlur();
  vcSwitching = sw; vcRender();
  let why = null, timer;
  try {
    await Promise.race([fn(), new Promise((_, rej) => { timer = setTimeout(() => rej(new Error('`' + vcPcName(sw.pc || sw.k).replace(/^./, c => c.toUpperCase()) + "` didn't answer in time.")), VC_SWITCH_LIMIT_MS); })]);
  } catch (e) { why = (e && e.message) || "It didn't work."; }
  clearTimeout(timer);
  vcSwitching = null;
  if (sw.kind === 'model') vcModelPick = null;
  await vcLoad();
  if (why) {
    const done = sw.kind === 'model' ? vcActiveModel(sw.k) === sw.model : (vcOv.location || 'this') === sw.pc;      // (an answer that came late may have worked after all)
    if (!done) {
      const w = String(why).replace(/^[^·]*? · /, '').replace(/\.\s*$/, '');          // (a server line's own lead-in is left out inside the brackets)
      vcSwitchWarn = sw.kind === 'model'
        ? "Couldn't switch voice · Couldn't switch to `" + vcMN(sw.model) + '` on `' + vcPcName(sw.k) + '` (' + w + '). Still using `' + vcMN(sw.was.model) + '`.'
        : "Couldn't move voice · Couldn't move voice to `" + vcShowPc(sw.pc) + '` (' + w + '). Still on `' + vcPcName(sw.was.pc) + '`.';
      vcRender();
    }
  }
}
function vcChooseModel(m) {
  vcMenu = false; vcNote = ''; vcSwitchWarn = '';
  const k = vcShownKey();
  if (m === vcActiveModel(k)) { vcModelPick = null; vcBlur(); vcRender(); return; }
  if (vcInstalledModels(k).includes(m)) {                  // already on that PC: just use it (a running voice is stopped; start it again from the card)
    vcModelPick = null;
    vcSwitchRun({ kind: 'model', k, model: m }, () => k === 'this' ? lmPost('/config/voice/model', { model: m }) : lmPost('/config/voice/pc/select', { id: k, model: m }));
    return;
  }
  vcModelPick = m; vcBlur(); vcRender(); vcWantFit();
}
function vcChoosePc(v) {
  vcMenu = false; vcNote = ''; vcSwitchWarn = '';
  const p = (vcOv.pcs || []).find(x => x.id === v);
  if (v === (vcOv.location || 'this') || (p && p.voice && p.voice.installed) || (v === 'this' && (vcOv.thisEngine || {}).installed)) { vcPick = null; vcMoveTo(v); return; }
  vcPick = v; vcBlur(); vcRender(); vcWantFit();
}
function vcMoveTo(id) {
  vcMoving = false; vcMenu = false;
  const pc = (vcOv.pcs || []).find(x => x.id === id);
  const installed = id === 'this' ? !!(vcOv.thisEngine || {}).installed : !!(pc && pc.voice && pc.voice.installed);
  if (!installed) { vcPick = id; vcRender(); vcWantFit(); return; }
  vcSwitchRun({ kind: 'pc', k: id, pc: id }, async () => { const d = await lmPost('/config/voice/location', { pc: id }); vcCarry = vcCarryText(d.clipsCarried, d.clipsError, id); });
}
function vcStartMove() { vcMenu = false; vcMoving = true; vcRender(); const el = document.getElementById('vcMovePanel'); if (el && el.scrollIntoView) el.scrollIntoView({ behavior: 'smooth', block: 'nearest' }); }
function vcToggleMenu(ev) { ev.stopPropagation(); vcMenu = !vcMenu; vcRender(); }
function vcTickChange(el) {
  vcTick[el.dataset.model] = el.checked;
  const b = document.getElementById('vcNext');
  if (b) b.disabled = !(el.checked && b.dataset.gate === '1');
}
function vcLookAt(n) { vcLook = vcLook === n ? null : n; vcRender(); }
async function vcNext(k) {
  vcMenu = false; vcNote = ''; delete vcPaused[k];
  const i = vcInfo(k);
  if (!i.licenseOk && !vcTick[i.model]) return;
  await vcInstall(k);
}
async function vcInstall(k) {
  delete vcCancelled[k]; delete vcDismiss[k]; vcSamples[k] = [];
  const m = vcModelOf(k);
  await vcDo(async () => {
    if (!((vcOv.thisPc || {}).licenses || {})[m]) await lmPost('/config/voice/license', { model: m });           // asked once per voice: this device's yes covers the other devices (the server passes it on)
    if (k === 'this') await lmPost('/config/voice/install', { model: m });
    else await lmPost('/config/voice/pc/install', { id: k, model: m });
  });
}
function vcPause(k) {
  vcPaused[k] = true; vcNote = '';
  vcDo(() => k === 'this' ? lmPost('/config/voice/cancel') : lmPost('/config/voice/pc/cancel', { id: k }));
}
function vcResume(k) { delete vcPaused[k]; vcInstall(k); }
function vcStopPause(k) { delete vcPaused[k]; vcNote = 'Cancelled. What was downloaded is kept, so Set it up carries on from there.'; vcRender(); }
async function vcRedownload(k, file) {
  delete vcDismiss[k]; vcSamples[k] = [];
  await vcDo(() => lmPost('/config/voice/redownload', { pc: k, file }));
}
function vcDismissBad(k) { const i = vcInfo(k); vcDismiss[k] = i.jobBad; vcRender(); }
function vcCancel(k) {
  vcCancelled[k] = true;
  vcNote = 'Cancelled. What was downloaded is kept, so Set it up carries on from there.';
  vcDo(() => k === 'this' ? lmPost('/config/voice/cancel') : lmPost('/config/voice/pc/cancel', { id: k }));
}
function vcAct(k, what) {
  vcNote = ''; vcMenu = false; vcBusy[k] = what; if (typeof vcRender === 'function') vcRender();
  vcDo(async () => { try { await (k === 'this' ? lmPost('/config/voice/' + what) : lmPost('/config/voice/pc/' + what, { id: k })); } finally { delete vcBusy[k]; } });
}
function vcAuto(on, k) { vcMenu = false; vcDo(() => lmPost('/config/voice/autostart', { on, pc: k || 'this' })); }
async function vcCheckEngine(k) {          // about the device whose card is shown
  vcMenu = false;
  let note;
  try {
    const r = await fetch('/config/voice/engine-check' + (k === 'this' ? '' : '?pc=' + encodeURIComponent(k)));
    if (!r.ok) throw new Error();
    const d = await r.json();
    note = d.upToDate ? 'You have the newest engine MultiProxy has been tested with (' + d.newest + ').'
      : d.courierOld ? (d.courierFix ? 'Courier needs update · Update Courier on `' + vcShowPc(k) + '` before getting engine `' + d.newest + '`. Press **Update Courier** in **Overview**, then try again.'
        : 'Courier version mismatch · Update MultiProxy Courier on `' + vcShowPc(k) + '` with the newest download, then try again.')          // (newer, or can't tell: Update Courier may not be there)
      : d.installed ? 'A newer engine (' + d.newest + ') is ready. Uninstall and install again to update.'
      : k === 'this' ? 'Voice not installed · This voice isn\'t installed on this device yet.' : 'Voice not installed · This voice isn\'t installed on `' + vcShowPc(k) + '` yet.';
  } catch (e) { note = "Couldn't check right now · Try checking again later."; }
  if (vcShownKey() === k) vcNote = note;          // (the player moved to another device while it was asking: this answer is not about that card)
  vcRender();
}
function vcOpenFolder() { vcDo(() => lmPost('/config/voice/open-folder')); }
function vcCopy(btn) {
  const v = (document.getElementById('vcAddr') || {}).value || '';
  try { navigator.clipboard.writeText(v); } catch (e) {}
  const o = btn.textContent; btn.textContent = 'Copied'; setTimeout(() => { btn.textContent = o; }, 1200);
}


// ---- Voice clips: your own clip for any voice (voice_clips.py). They live on the device that runs Higgs. ----
async function vcLoadClips() {
  if (vcClipsBusy) return;                                   // one clip request at a time: a slow one is never joined by a new one every 2 s
  vcClipsBusy = true;
  try {
    const r = await fetchWithin('/config/voice/clips');
    const d = await r.json().catch(() => ({}));
    if (!r.ok) { vcClips = { pc: vcOv.location, clips: [], onThisPc: vcOv.location === 'this', error: d.detail || "Couldn't read clips · MultiProxy couldn't read the voice clips." }; return; }
    vcClips = d; vcClips.error = '';
  } catch (e) { vcClips = { pc: vcOv.location, clips: [], onThisPc: vcOv.location === 'this', error: "Couldn't read clips · MultiProxy couldn't read the voice clips." }; }
  finally { vcClipsBusy = false; }
}
function vcClipsHeader() {
  const c = vcClips || { clips: [] };
  const mine = c.clips.filter(x => x.source === 'yours' && x.supported).length;
  return '<div class="vc-row"><div class="vc-grow"><b>' + (mine ? mine + ' of your own clips in use' : 'No clips of your own yet.</b> <span class="lm-muted">Add one to make voices sound exactly right!</span><b>') + '</b></div>' +
    (c.onThisPc ? '<button class="ghost" onclick="vcClipsOpenFolder()">Open folder</button>' : '') + '</div>';
}
function vcClipRow(x) {
  const v = jsq(x.voice);
  const qwen = !!vcClips && !!vcMRow(vcActiveModel(vcClips.pc)).needsWords;      // (Qwen3-TTS and Breeze: the voices that need the words a clip says)
  // These voices need the words a clip says. The voice works them out by itself (when it can); a row speaks up only when that has failed or can't be done.
  const needWords = x.supported && qwen && !x.hasWords && (x.wordsFailed || !x.canTranscribe);
  const what = (x.supported ? 'your clip' + (x.seconds ? ' · ' + x.seconds.toFixed(1) + ' s' : '') : 'your file · format not supported') +
    (needWords ? '</span> ' + mpWarn(x.canTranscribe ? "Clip words needed · Couldn't work out the words in this clip. Add them using Edit words…." : 'Clip words needed · Add the words this clip says using Replace….', { tag: 'span' }) + '<span>' : '');          // (closes the muted span, the warning, then an empty one the row's own </span> closes)
  const wordsLine = x.supported && qwen && x.hasWords
    ? '<div class="lm-muted vc-words" title="' + esc(x.words || '') + '">' + (x.wordsFrom === 'auto' ? 'Words the voice worked out: ' : 'Words you typed: ') + esc(x.words || '') + '</div>' : '';
  const btns = (x.supported ? '<button onclick="vcPlay(\'' + v + '\', \'yours\')">' + (vcPlaying === x.voice + '|yours' ? '■ Stop' : '▶ Play') + '</button>' : '') +
    (x.supported && qwen && (x.hasWords || x.canTranscribe) ? '<button onclick="vcEditWords(\'' + v + '\')">Edit words…</button>' : '') +
    '<button onclick="vcAskClip(\'' + v + '\')">Replace…</button><button onclick="vcRemoveClip(\'' + v + '\')">Remove</button>';
  return '<div class="vc-clip' + (x.supported ? '' : ' vc-bad') + '"><div class="vc-grow"><span class="vc-voice">' + esc(x.voice) + '</span> <span class="lm-muted">· ' + what + '</span>' + wordsLine + '</div>' +
    '<div class="vc-btns">' + btns + '</div></div>';
}
// Only the player's own clips are listed; the voices SkyrimNet has asked for show up only as suggestions inside the Add a clip pop-up.
function vcClipRows() {
  const c = vcClips || { clips: [] };
  return c.clips.filter(x => x.source === 'yours').map(vcClipRow).join('');
}
function vcClipsDraw() { const el = document.getElementById('vcClipRows'); if (el) el.innerHTML = vcClipRows(); }
function vcClipsCard() {
  const c = vcClips, ok = !!c && !c.error;
  const own = ok ? c.clips.filter(x => x.source === 'yours').length : 0;
  let h = '<div class="card vc-c" id="vcClipsCard"><div class="vc-ch"><div><h3 class="vc-ct">Voice clips</h3>' + (ok ? '<span class="vc-cnt">' + own + '</span>' : '') +
    '<div class="vc-csub">' + VC_CLIPS_WHAT.join(' ') + '</div></div>' + (ok ? '<button class="primary" onclick="vcAskClip(\'\')">Add a clip…</button>' : '') + '</div><div class="vc-bd">';
  if (!c) return h + '<div class="lm-muted">Looking for your clips…</div></div></div>';
  if (c.error) return h + vcWarn(vcLead("Couldn't read clips", c.error), { err: true }) + '</div></div>';
  if (vcClipErr) h += vcWarn(vcClipErr, { err: true, attrs: 'style="margin:0 0 10px"' });
  if (vcClipNote) h += '<div class="lm-muted" style="margin:0 0 10px">' + esc(vcClipNote) + '</div>';
  h += vcClipsHeader() + '<div id="vcClipRows">' + vcClipRows() + '</div>' +
    vcStepsCard('clips', 'How to add a clip', VC_CLIPS_STEPS.map(esc), false, null) +
    '<div class="vc-info"><span>' + VC_CLIPS_TIP + '</span></div></div></div>';
  return h;
}
function vcPlay(voice, which) {
  const key = voice + '|' + which;
  if (vcAudio) { try { vcAudio.pause(); } catch (e) {} vcAudio = null; }
  if (vcPlaying === key) { vcPlaying = ''; vcClipsDraw(); return; }
  vcPlaying = key;
  vcAudio = new Audio('/config/voice/clips/audio?voice=' + encodeURIComponent(voice) + '&which=' + which + '&t=' + Date.now());
  vcAudio.onended = vcAudio.onerror = () => { if (vcPlaying === key) { vcPlaying = ''; vcClipsDraw(); } };
  vcAudio.play().catch(() => { vcPlaying = ''; vcClipErr = "Couldn't play clip · MultiProxy couldn't play that voice clip."; vcRender(); });
  vcClipsDraw();
}
function vcAskClip(voice) { vcModal = { type: 'clip', voice: voice || '', error: '' }; vcModalDraw(); }
function vcEditWords(voice) {                        // the same pop-up, with only the words (no new file): an automatic transcript can be wrong
  const row = ((vcClips && vcClips.clips) || []).find(x => x.voice === voice) || {};
  vcModal = { type: 'clip', voice, wordsOnly: true, words: row.words || '', error: '' }; vcModalDraw();
}
async function vcWordsSave() {
  const m = vcModal; if (!m || !m.wordsOnly) return;
  m.error = ''; m.busy = true; vcModalDraw();
  try { await lmPost('/config/voice/clips/words', { voice: m.voice, words: (document.getElementById('vcClipWords').value || '').trim() }); }
  catch (e) { m.error = e.message; m.busy = false; vcModalDraw(); return; }
  await vcLoadClips();
  if (vcModal === m) vcCloseModal();
  vcRender();
}
async function vcPickClip(voice) {                    // Replace… / Use my own…: the voice is known, so straight to the file window
  vcClipErr = ''; vcClipNote = '';
  await vcChooseAndAdd(voice);
}
async function vcChooseAndAdd(voice, words) {
  let path = null;
  try { path = (await lmPost('/config/voice/clips/pick')).path; } catch (e) { return e.message; }
  if (!path) return '';                                // cancelled (or no screen): nothing to do
  try { await lmPost('/config/voice/clips/add', words ? { voice, path, words } : { voice, path }); } catch (e) { return e.message; }
  await vcLoadClips();
  return '';
}
async function vcClipDialogGo() {
  const m = vcModal; if (!m || m.type !== 'clip') return;
  const voice = (document.getElementById('vcClipVoice').value || '').trim();
  if (!voice) { m.error = 'Voice needed · Choose which voice this clip is for.'; vcModalDraw(); return; }
  m.voice = voice; m.error = ''; m.busy = true; vcModalDraw();
  const err = await vcChooseAndAdd(voice, (document.getElementById('vcClipWords').value || '').trim());
  if (err) { m.error = err; m.busy = false; vcModalDraw(); return; }
  if (vcModal === m) vcCloseModal();
  vcRender();
}
async function vcRemoveClip(voice) {
  vcClipErr = ''; vcClipNote = '';
  try { await lmPost('/config/voice/clips/remove', { voice }); } catch (e) { vcClipErr = e.message; }
  await vcLoadClips(); vcRender();
}
async function vcClipsOpenFolder() { try { await lmPost('/config/voice/clips/open-folder'); } catch (e) { vcClipErr = e.message; vcRender(); } }

// ---- dialogs: the license, uninstall, clear kept downloads, the log ----
function vcCloseModal() { vcModal = null; if (vcOutTimer) { clearTimeout(vcOutTimer); vcOutTimer = null; } vcOut = null; vcModalDraw(); }
async function vcOpenLog(k, url) {
  vcModal = { type: 'log', key: k, text: null, error: '' }; vcModalDraw();
  try {
    const r = await fetch(url || (k === 'this' ? '/config/voice/log' : '/config/voice/pc-log?id=' + encodeURIComponent(k)));
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || "Couldn't read log · MultiProxy couldn't open that voice log.");
    if (vcModal && vcModal.type === 'log') { vcModal.text = d.log || ''; vcModal.error = ''; }
  } catch (e) { if (vcModal && vcModal.type === 'log') vcModal.error = e.message; }
  vcModalDraw();
  const pre = document.getElementById('vcLogText'); if (pre) pre.scrollTop = pre.scrollHeight;
}
// ---- Engine output: what the voice engine itself prints, as it happens. It asks for the lines after the last one it has about once a second while this window is open and
// not paused; closing the window (or Pause) stops everything. The text shown is exactly what Copy all copies. ----
let vcOut = null, vcOutTimer = null;
const VC_OUT_SIZES = [200, 1000, 5000];
function vcOutLine(l) { return new Date(l.t * 1000).toTimeString().slice(0, 8) + '  ' + (l.src === 'multiproxy' ? 'MultiProxy: ' : '') + l.text; }
function vcOutText() { return vcOut.lines.map(vcOutLine).join('\n'); }
function vcOpenOutput(k) {
  vcOut = { key: k, lines: [], since: 0, size: 200, follow: true, error: '', model: '', rtf: null, tick: 0, busy: false };
  vcModal = { type: 'output', key: k }; vcModalDraw(); vcOutPoll();
}
async function vcOutPoll() {
  if (vcOutTimer) { clearTimeout(vcOutTimer); vcOutTimer = null; }
  if (!vcModal || vcModal.type !== 'output' || !vcOut || !vcOut.follow) return;
  if (!document.hidden && !vcOut.busy) await vcOutFetch();
  if (vcModal && vcModal.type === 'output' && vcOut && vcOut.follow && !vcOutTimer) vcOutTimer = setTimeout(vcOutPoll, 1000);
}
async function vcOutFetch(from) {
  const o = vcOut;
  if (!o) return;
  o.busy = true;
  try {
    const url = (o.key === 'this' ? '/config/voice/output?' : '/config/voice/pc-output?id=' + encodeURIComponent(o.key) + '&') + 'since=' + (from === undefined ? o.since : from) + '&limit=' + o.size;
    const r = await fetch(url);
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || "Couldn't read engine output · MultiProxy couldn't read the engine output.");
    if (vcOut !== o) return;
    if (d.reset || from === 0) o.lines = [];
    o.lines = o.lines.concat(d.lines || []).slice(-o.size);
    o.since = d.next; o.model = d.modelName || ''; o.error = '';
    if (o.tick++ % 10 === 0) {
      try { const j = await (await fetch('/config/voice/speaking-rate')).json(); o.rtf = j.rtf; } catch (e) {}
    }
  } catch (e) { o.error = e.message; } finally { o.busy = false; }
  vcOutDraw();
}
function vcOutDraw() {
  const o = vcOut, pre = document.getElementById('vcOutText'), head = document.getElementById('vcOutHead');
  if (!o || !pre || !head) return;
  const rate = o.rtf == null ? '' : ' \u00b7 speaking ' + (o.rtf < 1 ? o.rtf.toFixed(2) : o.rtf.toFixed(1)) + ' s per second of audio';
  head.innerHTML = esc(o.model || '') + esc(rate) + (o.error ? ' ' + vcWarn(vcLead("Couldn't read engine output", o.error), { tag: 'span', err: true }) : '');
  const text = o.lines.length ? vcOutText() : 'Nothing yet. Lines appear here as the voice prints them.';
  if (pre.textContent !== text) {
    pre.textContent = text;
    if (o.follow) pre.scrollTop = pre.scrollHeight;
  }
  const b = document.getElementById('vcOutPause'); if (b) b.textContent = o.follow ? 'Pause' : 'Follow';
}
function vcOutToggle() { if (!vcOut) return; vcOut.follow = !vcOut.follow; vcOutDraw(); if (vcOut.follow) vcOutPoll(); else if (vcOutTimer) { clearTimeout(vcOutTimer); vcOutTimer = null; } }
function vcOutClear() { if (!vcOut) return; vcOut.lines = []; vcOutDraw(); }          // (the view only: the lines already seen are not asked for again)
function vcOutSize(v) { if (!vcOut) return; vcOut.size = parseInt(v, 10) || 200; vcOut.lines = []; vcOut.since = 0; vcOutFetch(0); }
function vcCopyOut(btn) {
  try { navigator.clipboard.writeText(vcOut ? vcOutText() : ''); } catch (e) {}
  const o = btn.textContent; btn.textContent = 'Copied'; setTimeout(() => { btn.textContent = o; }, 1200);
}
function vcCopyLog(btn) {
  try { navigator.clipboard.writeText((vcModal && vcModal.text) || ''); } catch (e) {}
  const o = btn.textContent; btn.textContent = 'Copied'; setTimeout(() => { btn.textContent = o; }, 1200);
}
function vcAskUninstall(k) { vcMenu = false; vcModal = { type: 'uninstall', key: k, model: vcActiveModel(k), installed: vcInstalledModels(k) }; vcModalDraw(); }
// Change voice (model)…: ask first (it stops what is running), then the Setup step with the voice picker opens for that device, the current voice marked. Once the new voice is in,
// the old voice's own files are removed the same way Uninstall removes a voice (its clips and settings stay). Cancel at any step changes nothing.
// `pick`: the voice to have chosen in that step already (Quick Switch's picker, a voice not downloaded yet); nothing is downloaded until the person goes on from there.
function vcAskChange(k, pick) { vcMenu = false; vcModal = { type: 'change', key: k, old: vcActiveModel(k), pick: pick || null }; vcModalDraw(); }
async function vcConfirmChange() {
  const m = vcModal; vcCloseModal(); if (!m) return;
  vcChange = { k: m.key, old: m.old }; vcModelPick = m.pick && m.pick !== m.old ? m.pick : null; vcPick = null; vcNote = '';
  vcRender();
  if (vcModelPick) vcWantFit();
}
// Quick Switch picked a voice that is not downloaded: open the Voice tab and ask the Change voice (model) question for the device the voice runs on, that voice chosen.
let vcChangeWant = null;
function vcChangeTo(model) { vcChangeWant = model; showMainTab('voice'); if (vcOv) vcChangeAsk(); }
function vcChangeAsk() { const m = vcChangeWant; vcChangeWant = null; if (m && vcOv) vcAskChange(vcOv.location || 'this', m); }
function vcChangeCancel() { vcChange = null; vcModelPick = null; vcRender(); }
function vcChangeFinish() {            // after every read: the new voice is in and nothing is installing, so the old voice's files go
  if (!vcChange || !vcOv) return;
  const k = vcChange.k, i = vcInfo(k);
  if (!i || i.job) return;
  const now = vcActiveModel(k), old = vcChange.old;
  if (now === old || !vcInstalledModels(k).includes(now)) return;
  const had = vcInstalledModels(k).includes(old);
  vcChange = null;
  if (had) lmPost(k === 'this' ? '/config/voice/uninstall' : '/config/voice/pc/uninstall', k === 'this' ? { model: old } : { id: k, model: old }).then(() => vcLoad(), () => {});
}
function vcAskClear() { vcMenu = false; vcModal = { type: 'clear' }; vcModalDraw(); }
async function vcConfirmUninstall() {
  const m = vcModal; vcCloseModal(); if (!m) return;
  vcNote = '';
  await vcDo(() => m.key === 'this' ? lmPost('/config/voice/uninstall', { model: m.model }) : lmPost('/config/voice/pc/uninstall', { id: m.key, model: m.model }));
}
async function vcConfirmClear() {
  vcCloseModal(); vcNote = '';
  await vcDo(async () => { const d = await lmPost('/config/voice/downloads/clear'); vcNote = 'Cleared ' + vcGb(d.freedBytes || 0) + ' GB of kept downloads.'; });
}
// ---- How SkyrimNet talks to MultiProxy: Standard voice or Streaming voice (voice_streaming.py; the streaming door of voice_inworld.py) ----
// SkyrimNet's Inworld engine, in its own labels (design/mockup-inworld-connect-steps.html). The address is the voice card's: /voice answers both engines. Any non-empty
// API Key is accepted by the door (voice_inworld.py), so the copyable multiproxy chip is the same one the Standard steps use for Model.
function vcStrSteps() {
  return [
    'In SkyrimNet, open <b>Voice</b> &gt; <b>Text-to-Speech</b>.',
    'Set <b>TTS Engine</b> to <b>Inworld</b>, then open the <b>Inworld</b> tab.',
    'Paste the address above into <b>Endpoint</b>.',
    'Type ' + mpPill('multiproxy') + ' into <b>API Key</b> and into <b>Workspace ID</b>.',
    'Under <b>Advanced</b>, turn on <b>Stream Audio</b>.',
    'Press <b>Save</b>, then <b>Test Voice</b>.'];
}
const VC_STR_WHERE = 'The steps are under <b>How to connect SkyrimNet</b> above.';
let vcStrErr = '';
const VC_STR_RESTARTING = 'Restarting voice · Restarting the voice service for streaming.';          // Gemini's words (2026-12-04): a plain status (Quick Test shows its lead-in in bold)
// Why streaming can't work now, in plain text (Quick Test shows the same words under Play again): `why` from voice_streaming.why_not, or `restarting`.
function vcStrWhy(why, label) {
  return why === 'voice' ? 'Works with Breeze only · Your voice is `' + label + '`. Choose **Breeze** above to use streaming.'
    : why === 'old' ? "Courier can't stream yet · The Courier running Breeze is older and can't stream. Update it to use this."
    : why === 'offline' || why === 'elsewhere' ? "Can't check streaming · The PC running Breeze isn't answering. Check that it's turned on."
    : why === 'restarting' ? VC_STR_RESTARTING : '';
}
function vcStrStatus(c, streaming) {          // the dot and word under the chosen row
  if (c.state === 'switching') return null;          // the engine line above says "Switching to Streaming…" (vcStrMode): no second line saying the same
  if (!streaming) return null;
  if (c.state === 'ready' && c.mismatch) return ['idle', 'Not in use'];          // ready on MultiProxy's side, but SkyrimNet still sends its lines the standard way (grey: nothing sends it work)
  if (c.state === 'ready') return ['on', 'Ready'];
  if (c.state === 'failed') return ['off', "Breeze stopped · Breeze stopped and couldn't start again."];
  if (c.state === 'stopped') return ['idle', "Breeze isn't running"];
  return null;
}
// SkyrimNet sends its lines the other way than the one chosen (voice_streaming.MISMATCH_WORDS, from its settings and the real lines): one warning line under the two choices.
// Its space is kept (the same words, invisible) whenever the choice can be made, so nothing moves when it comes and goes.
function vcStrMismatch(c) {
  if (!c.available || !c.mismatchWords) return '';
  return mpWarn(c.mismatch || c.mismatchWords, { cls: 'vc-takewarn', id: 'vcStrMismatch', attrs: c.mismatch ? '' : 'style="visibility:hidden" aria-hidden="true"' });
}
function vcStreamCard() {
  const c = vcOv && vcOv.streaming;
  if (!c || !c.visible) return '';
  const streaming = c.choice === 'streaming', busy = c.state === 'switching';
  const st = vcStrStatus(c, streaming);
  const why = c.why === 'restarting' ? '' : vcStrWhy(c.why, vcMRow(c.voice).label);
  const status = (chosen) => !(chosen && st) ? '' : st[1].indexOf(' · ') > 0 ? vcWarn(st[1], { tag: 'span', cls: 'vc-optst', err: true }) : '<span class="vc-optst">' + vcDot(st[0]) + esc(st[1]) + '</span>';
  let h = '<div class="card vc-c" id="vcStreamCard"><div class="vc-ch"><div><h3 class="vc-ct">How SkyrimNet talks to MultiProxy</h3>' +
    '<div class="vc-csub">Speech can start sooner with streaming voice. You change one setting in SkyrimNet.</div></div></div><div class="vc-bd"><div class="vc-tiles">';
  h += '<label class="vc-tile' + (!streaming ? ' on' : '') + (busy ? ' lock' : '') + '"><input type="radio" name="vcStrChoice"' + (!streaming ? ' checked' : '') + (busy ? ' disabled' : '') + ' onchange="vcStrPick(false)"><div><div class="vc-optttl"><b>Standard voice</b></div>' +
    '<div class="vc-optrow"><div class="d">SkyrimNet\'s OpenAI-Compatible voice engine. Each line plays when it is finished.</div>' + status(!streaming) + '</div></div></label>';
  h += '<label class="vc-tile' + (streaming ? ' on' : '') + (!c.available ? ' off' : '') + (busy ? ' lock' : '') + '"><input type="radio" name="vcStrChoice"' + (streaming ? ' checked' : '') + (busy || !c.available ? ' disabled' : '') + ' onchange="vcStrPick(true)"><div><div class="vc-optttl"><b>Streaming voice</b>' + (!c.available && why ? vcWarn(why, { tag: 'span', cls: 'lm-warn vc-optwarn' }) : '') + '</div>' +
    '<div class="vc-optrow"><div class="d">SkyrimNet\'s Inworld voice engine. Speech starts while the line is still being made.</div>' + status(streaming) + '</div></div></label></div>';
  h += vcStrMismatch(c);
  if (streaming && c.state === 'ready') {
    h += '<div class="vc-meta">' + VC_STR_WHERE + '</div>';          // (the steps themselves are in the voice card's fold, never a second copy here)
    (c.words || []).forEach(w => { h += vcWarn(w, { cls: 'vc-takewarn' }); });
  } else if (streaming && (c.state === 'failed' || c.state === 'stopped')) {
    h += vcWarn("Breeze not running · Lines won't play until Breeze is back. Press **Start** above, or switch to standard voice.", { cls: 'vc-takewarn' });
  }
  if (c.error && !busy) h += vcWarn("Voice couldn't restart · Couldn't restart: " + String(c.error).replace(/^[^·]*? · /, '').replace(/\.\s*$/, '') + '. Your previous choice is still in use.', { cls: 'vc-takewarn' });
  if (vcStrErr) h += vcWarn(vcLead('Streaming setting failed', vcStrErr), { err: true, attrs: 'style="margin:6px 0"' });
  return h + '</div></div>';
}
async function vcStrPick(on) {
  if (vcOv && vcOv.streaming && vcOv.streaming.state === 'switching') return;          // locked while it restarts
  vcStrErr = '';
  const ae = document.activeElement; if (ae && ae.blur) ae.blur();          // (a focused radio would hold the card back from redrawing)
  try { const c = await lmPost('/config/voice/streaming', { on }); if (vcOv) vcOv.streaming = c; vcRender(); } catch (e) { vcStrErr = e.message; }
  await vcLoad();
}
// ---- Speech to text: Off, With xAI (stt_xai.py: the voice leaves the PC, so it is asked first), With Inworld, or On a device (stt_local.py: Qwen3-ASR or Moonshine, on this
// device or a Courier device: stt_remote.py). "On a device" runs on one device at a time and draws the Decisions tab's block per device (design/mockup-speech-to-text-devices.html):
// the device in use first with the green bar and its engine list as radio buttons; any other device is one line with Set it up, which opens the list with Install and Cancel. ----
const VC_STT_STEPS = [
  'In SkyrimNet, open the speech settings and choose <b>External Whisper</b>.',
  'Paste the address above.',
  'Press the push-to-talk key and speak.'];
let vcSttOpen = {}, vcSttPicked = {}, vcSttFits = {};
function vcSttGb(bytes) { return (bytes / 1073741824).toFixed(1); }
// Each engine's memory line, in the Decisions wording: what it needs, and the download until it is downloaded on that device
function vcSttSizes(r) {
  const need = 'about ' + vcSttGb(r.graphicsBytes || 0) + ' GB of graphics memory.';
  if (r.installed) return 'Needs ' + need;
  return (r.downloadBytes > 0 ? 'Download about ' + vcSttGb(r.downloadBytes) + ' GB; needs ' : 'Already downloaded; needs ') + need;
}
// "58 min ago", never "3480 s ago": seconds under a minute, then minutes, hours and days
function vcSttAgo(sec) {
  const s = Math.max(0, Math.round(sec || 0));
  if (s < 60) return s + ' s ago';
  if (s < 3600) return Math.round(s / 60) + ' min ago';
  const h = Math.round(s / 3600);
  if (h < 24) return h + (h === 1 ? ' hour ago' : ' hours ago');
  const d = Math.round(h / 24);
  return d + (d === 1 ? ' day ago' : ' days ago');
}
function vcSttLastText(last) {
  if (!last) return '';
  return last.ok ? 'last request ' + vcSttAgo(last.ago) + ', answered in ' + last.took.toFixed(1) + ' s' : 'last request failed ' + vcSttAgo(last.ago);
}
// this device first, then every Courier device; each with what it says about speech to text (rows, state, the model it runs)
function vcSttDevs(s) {
  const here = s.here || { rows: [] }, tp = (vcOv && vcOv.thisPc) || {};
  const base = (here.rows || []).map(r => ({ key: r.key, name: r.name, line: r.line, graphicsBytes: r.graphicsBytes, downloadBytes: r.sizeBytes, installed: false, running: false, job: null }));
  const out = [{ k: 'this', name: 'This device', sub: [tp.name, vcCard(tp.gpu).replace(', ', ' · ')].filter(Boolean).join(' · '), gpu: tp.gpu, online: true, hasStt: true, info: here, job: s.thisJob }];
  (s.devices || []).forEach(d => out.push({ k: d.id, name: d.name || d.id, sub: vcCard(d.gpu).replace(', ', ' · '), gpu: d.gpu, online: d.online !== false && d.heard !== false, hasStt: d.hasStt !== false,
    info: d.stt && (d.stt.rows || []).length ? d.stt : { rows: base, state: 'stopped' }, job: d.job }));
  return out;
}
function vcSttRec(dev) { const mb = dev.gpu && dev.gpu.memoryGb ? dev.gpu.memoryGb * 1024 : 0; return mb && mb < 4 * 1024 ? 'moonshine' : 'qwen3asr'; }
function vcSttWantFit(k, key) {
  const id = k + '|' + key, cur = vcSttFits[id];
  if (cur && (cur.loading || Date.now() - cur.at < 30000)) return;
  vcSttFits[id] = { ...(cur || {}), loading: true, at: cur ? cur.at : 0 };
  fetch('/config/voice/stt/fit?pc=' + encodeURIComponent(k) + '&model=' + encodeURIComponent(key)).then(async r => { const d = await r.json().catch(() => ({})); if (!r.ok) throw new Error(d.detail || ''); return d; })
    .then(d => { vcSttFits[id] = { fit: d, at: Date.now() }; vcRender(); },
      e => { vcSttFits[id] = { fit: null, error: (e && e.message) || "Couldn't check " + vcPcName(k) + " · MultiProxy couldn't check speech to text on `" + vcPcName(k) + '`.', at: Date.now() }; vcRender(); });
}
// The engine list of one device: radio buttons. On the device in use a pick runs that engine (an engine not there yet is installed first, then it switches);
// on a device whose Set it up was pressed it is the engine Install puts there.
function vcSttList(dev, use, sel) {
  const q = jsq(dev.k), rec = vcSttRec(dev);
  return '<div class="dc-mlist" role="radiogroup" aria-label="Engine">' + (dev.info.rows || []).map(r => {
    const on = r.key === sel, job = r.job && r.job.state === 'running' ? r.job : null, kq = jsq(r.key);
    const act = on || job ? '' : (use ? (r.installed ? 'vcSttPost({ choice: \'local\', model: \'' + kq + '\', pc: \'' + q + '\' })' : 'vcSttInstall(\'' + kq + '\', \'' + q + '\')') : 'vcSttChoose(\'' + q + '\', \'' + kq + '\')');
    const words = job ? '<div class="dc-sm">Installing, ' + (job.percent || 0) + '%</div><div class="vc-bar"><i style="width:' + (job.percent || 0) + '%"></i></div>'
      : '<div class="dc-sm">' + esc(r.line) + ' ' + esc(vcSttSizes(r)) + '</div>' + (r.job && r.job.state === 'error' ? vcSttWarn(vcLead('Install failed', r.job.error)) : '');
    const btn = job ? '<button class="dc-optbtn" onclick="event.stopPropagation(); vcSttCancel(\'' + kq + '\', \'' + q + '\')">Cancel</button>'
      : (use && r.installed && !on ? '<button class="ghost dc-del dc-optbtn" onclick="event.stopPropagation(); vcSttUninstall(\'' + kq + '\', \'' + q + '\')">Uninstall</button>' : '');
    return '<div class="dc-opt" role="radio" aria-checked="' + on + '" tabindex="0"' + (act ? ' onclick="' + act + '" onkeydown="if (event.key === \' \' || event.key === \'Enter\') { event.preventDefault(); ' + act + '; }"' : '') + '>' +
      '<span class="dc-rad' + (on ? ' on' : '') + '"></span><div><div class="dc-optn">' + esc(r.name) + (!use && r.key === rec ? '<span class="dc-rec">Recommended</span>' : '') + '</div>' + words + '</div>' + btn + '</div>';
  }).join('') + '</div>';
}
function vcSttWarn(text) { return '<div class="vc-warn">' + vcWarn(text, { tag: 'span', cls: 'lm-warn' }) + '</div>'; }          // (the plain words: vcWarn makes them safe)
// One device's block: the row (name, state, buttons), then the engine list for the device in use, or for a device whose Set it up was pressed
function vcSttBlock(dev, use, s) {
  const k = dev.k, q = jsq(k), i = dev.info || { rows: [] }, rows = i.rows || [];
  const installing = rows.find(r => r.job && r.job.state === 'running'), installed = rows.filter(r => r.installed);
  const failed = rows.find(r => r.job && r.job.state === 'error');
  let dot = 'idle', word = '', acts = '', extra = '', list = '', on = false, grey = false;
  const chosen = k === 'this' ? (s.here || {}).local : i.local;
  if (!dev.online) {
    grey = true; dot = use ? 'off' : 'idle'; word = 'Offline';
  } else if (!dev.hasStt) {
    grey = true; dot = 'warn'; word = vcWarn('Courier needs update · Needs a newer MultiProxy Courier.', { tag: 'span' });
    const uc = typeof ucInline === 'function' ? ucInline(k, dev.name) : { text: '', btn: '' };
    if (uc.text) word += '<span class="dc-sm">' + uc.text + '</span>';
    acts = uc.btn || '';
  } else if (use) {
    const sel = i.running || chosen || vcSttRec(dev), st = i.running ? i.state : (installed.some(r => r.key === sel) ? 'stopped' : 'not_installed');
    if (st === 'ready') {
      on = true; dot = 'on'; const lr = (s.here || {}).last;          // (the clip's front is always this device, so its last request is the one shown, wherever it ran)
      word = 'Running' + (lr ? ' · ' + esc(vcSttLastText(lr)) : '');
      acts = '<button class="ghost" onclick="vcSttAct(\'' + q + '\', \'restart\')">Restart</button><button class="ghost" onclick="vcSttLog(\'' + q + '\')">Log</button><button class="ghost dc-del" onclick="vcSttPost({ choice: \'off\' })">Shut down</button>';
    } else if (st === 'starting') {
      dot = 'warn'; word = 'Starting…'; acts = '<button class="ghost" onclick="vcSttLog(\'' + q + '\')">Log</button>';
    } else if (st === 'error') {
      dot = 'off'; word = esc(i.detail || 'Stopped unexpectedly');
      acts = '<button class="primary" onclick="vcSttPost({ choice: \'local\', model: \'' + jsq(sel) + '\', pc: \'' + q + '\' })">Start</button><button class="ghost" onclick="vcSttLog(\'' + q + '\')">Log</button>';
    } else if (st === 'stopped') {
      word = 'Stopped'; acts = '<button class="primary" onclick="vcSttPost({ choice: \'local\', model: \'' + jsq(sel) + '\', pc: \'' + q + '\' })">Start</button>';
    } else {
      word = installing ? '' : 'Not installed';
      if (k === 'this' && (s.here || {}).warning) extra += vcSttWarn(s.here.warning);
    }
    list = '<div class="dc-blkbd"><span class="dc-lab">Engine</span>' + vcSttList(dev, true, sel) + '</div>';
  } else if (installing) {
    dot = 'warn'; word = 'Installing ' + esc(installing.name) + ', ' + (installing.job.percent || 0) + '%<div class="vc-bar"><i style="width:' + (installing.job.percent || 0) + '%"></i></div>';
    acts = '<button onclick="vcSttCancel(\'' + jsq(installing.key) + '\', \'' + q + '\')">Cancel</button>';
  } else if (i.running && (i.state === 'ready' || i.state === 'starting')) {
    dot = 'warn'; word = vcPlain('Running, not in use · Still running, though nothing is using it right now.');          // left running where nothing sends it work (amber, with a way to shut it down)
    acts = '<button class="ghost dc-del" onclick="vcSttAct(\'' + q + '\', \'stop\')">Shut down</button><button class="primary" onclick="vcSttPost({ choice: \'local\', model: \'' + jsq(i.running) + '\', pc: \'' + q + '\' })">Use it</button>';
  } else if (installed.length && !vcSttOpen[k]) {
    acts = '<button class="primary" onclick="vcSttPost({ choice: \'local\', model: \'' + jsq((installed.find(r => r.key === chosen) || installed[0]).key) + '\', pc: \'' + q + '\' })">Use it</button>';
  } else {
    word = installed.length ? '' : 'Not installed'; dot = installed.length ? 'idle' : 'none';
    if (vcSttOpen[k]) {
      const pick = vcSttPicked[k] || vcSttRec(dev), f = vcSttFits[k + '|' + pick] || {};
      let ok = true;
      vcSttWantFit(k, pick);
      if (f.loading && !f.fit) { ok = false; word += '<span class="dc-sm">Checking ' + esc(vcPcName(k)) + '…</span>'; }
      else if (!f.fit) { ok = false; extra += vcSttWarn(f.error || "Couldn't check " + vcPcName(k) + " · MultiProxy couldn't check speech to text on `" + vcPcName(k) + '`.'); }
      else if (f.fit.verdict === 'refuse') { ok = false; extra += (f.fit.reasons || []).map(x => vcSttWarn(x)).join(''); }
      else extra += (f.fit.warnings || []).map(x => vcSttWarn(x)).join('');
      list = '<div class="dc-blkbd"><span class="dc-lab">Engine</span>' + vcSttList(dev, false, pick) +
        '<div class="vc-btns" style="margin-top:10px"><button class="primary"' + (ok ? '' : ' disabled') + ' onclick="vcSttInstall(\'' + jsq(pick) + '\', \'' + q + '\')">Install</button><button class="ghost" onclick="vcSttCloseList(\'' + q + '\')">Cancel</button></div></div>';
    } else acts = '<button class="primary" onclick="vcSttOpenList(\'' + q + '\')">Set it up</button>';
  }
  if (failed && !use) extra += vcSttWarn(vcLead('Install failed', failed.job.error));
  return '<div class="dc-blk' + (on ? ' dc-on' : '') + '"><div class="dc-dev' + (grey ? ' dc-grey' : '') + (on ? ' dc-on' : '') + '" id="vcSttRow-' + esc(String(k).replace(/[^A-Za-z0-9_-]/g, '_')) + '"><div class="dc-nm" title="' + esc(dev.name + (dev.sub ? ' · ' + dev.sub : '')) + '">' + vcDot(dot) + '<b>' + esc(dev.name) + '</b>' +
    (dev.sub ? '<span class="dc-sm">· ' + esc(dev.sub) + '</span>' : '') + '</div><div class="dc-state">' + word + '</div><div class="dc-act">' + acts + '</div>' + (extra ? '<div class="dc-extra">' + extra + '</div>' : '') + '</div>' + list + '</div>';
}
function vcSttOpenList(k) { vcSttOpen[k] = true; delete vcSttPicked[k]; vcRender(); }
function vcSttCloseList(k) { delete vcSttOpen[k]; delete vcSttPicked[k]; vcRender(); }
function vcSttChoose(k, key) { vcSttPicked[k] = key; vcRender(); }
// ---- Inworld's cloud voice: every line made by Inworld instead of the voice above (voice_inworld_cloud.py) ----
let vcIwErr = '', vcIwCheck = null, vcIwBusy = false;
function vcInworldCard() {
  const s = (vcOv && vcOv.inworld) || { on: false, hasKey: false, problem: '', last: null };
  if (!s.hasKey && !s.on) return '';          // listed only once an Inworld key is saved
  let last = 'No lines yet';
  if (s.last) last = s.last.ok ? 'Last line: ' + Math.round(s.last.ago) + ' s ago, made in ' + s.last.took.toFixed(1) + ' s' : 'Last line failed · Last line failed ' + Math.round(s.last.ago) + ' s ago.';
  const opt = (on, label, disabled, note) => '<label class="vc-opt' + (s.on === on ? ' on' : '') + '"><input type="radio" name="vcIwChoice" value="' + (on ? 'iw' : 'here') + '"' + (s.on === on ? ' checked' : '') + (disabled ? ' disabled' : '') +
    ' onchange="vcIwSet(' + on + ')"><div><div class="vc-optttl"><b>' + label + '</b>' + (note ? mpWarn(note, { tag: 'span', html: true, cls: 'lm-warn vc-optwarn' }) : '') + '</div></div></label>';
  const chk = vcIwCheck ? (vcIwCheck.ok ? '<div class="vc-meta" style="margin-left:0">Your key can see ' + vcIwCheck.count + ' voice' + (vcIwCheck.count === 1 ? '' : 's') + (vcIwCheck.names.length ? ': ' + esc(vcIwCheck.names.join(', ')) + (vcIwCheck.count > vcIwCheck.names.length ? ', and more' : '') : '') + '.</div>'
    : vcWarn(vcIwCheck.error, { err: true, attrs: 'style="margin:6px 0"' })) : '';
  return '<div class="card vc-c" id="vcInworldCard"><div class="vc-ch"><div><h3 class="vc-ct">Inworld voice</h3>' +
    '<div class="vc-csub">Let Inworld speak your NPCs\' lines. It needs no voice on this PC and no graphics memory. Each voice SkyrimNet uses is copied once from its sample.</div></div></div><div class="vc-bd">' +
    '<div class="vc-sub vc-takes"><label class="vc-lbl">Who makes the voice lines</label><div class="vc-opts">' + opt(false, 'The voice above') + opt(true, 'Inworld', !s.hasKey, s.hasKey ? '' : 'Inworld key needed · Needs your Inworld key. ' + keyIconButton('inworld', 'Add your Inworld key') + '') + '</div></div>' +
    (s.problem ? vcWarn(s.problem, { cls: 'vc-warn' }) : '') +
    (vcIwErr ? vcWarn(vcLead('Inworld setting failed', vcIwErr), { err: true, attrs: 'style="margin:6px 0"' }) : '') + chk +
    (last.indexOf(' · ') > 0 ? vcWarn(last, { cls: 'vc-warn' }) : '<div class="vc-meta" style="margin-left:0">' + esc(last) + '</div>') +
    '<div class="vc-btns" style="margin-top:8px"><button class="ghost"' + (!s.hasKey || vcIwBusy ? ' disabled' : '') + ' onclick="vcIwTest()">' + (vcIwBusy ? 'Checking…' : 'Check my key') + '</button></div></div></div>';
}
async function vcIwSet(on, confirmed) {
  vcIwErr = '';
  const s = (vcOv && vcOv.inworld) || {};
  if (on && !s.confirmed && !confirmed) { vcModal = { type: 'iw' }; vcModalDraw(); vcRender(); return; }          // the first time: ask first; the choice stays where it was until the answer
  try { await lmPost('/config/voice/inworld', on ? { on, confirm: true } : { on }); } catch (e) { vcIwErr = e.message; }
  await vcLoad();
}
function vcIwConfirm() { vcCloseModal(); vcIwSet(true, true); }
async function vcIwTest() {
  vcIwBusy = true; vcIwErr = ''; vcRender();
  try { const r = await fetch('/config/voice/inworld/voices'); vcIwCheck = await r.json(); } catch (e) { vcIwCheck = { ok: false, count: 0, names: [], error: "Couldn't check key · Check that MultiProxy is still running, then try again." }; }
  vcIwBusy = false; vcRender();
}
function vcSttCard() {
  const s = (vcOv && vcOv.stt) || { on: false, hasKey: false, last: null, address: '', choice: 'off', here: { rows: [], warning: '', local: null } };
  const choice = s.choice || (s.on ? 'xai' : 'off'), loc = s.location || 'this';
  // a missing key is only an amber key icon; its words are the hover and focus text (the same icon as before, no sentence beside it)
  const keyOnly = (id, words) => '<span class="vc-keytip" data-tip="' + esc(words) + '">' + keyIconButton(id, words).replace(/ title="[^"]*"/, '') + '</span>';
  const tile = (key, label, disabled, note, icon) => '<label class="vc-tile' + (choice === key ? ' on' : '') + '"><input type="radio" name="vcSttChoice" value="' + key + '"' + (choice === key ? ' checked' : '') + (disabled ? ' disabled' : '') +
    ' onchange="vcSttPick(\'' + key + '\')"><div><div class="vc-optttl"><b>' + label + '</b>' + (note ? mpWarn(note, { tag: 'span', html: true, cls: 'lm-warn vc-optwarn' }) : '') + '</div></div>' + (icon || '') + '</label>';
  const devs = vcSttDevs(s), use = choice === 'local' ? (devs.find(d => d.k === loc) || null) : null;
  const order = use ? [use].concat(devs.filter(d => d !== use)) : devs;
  const cloud = (choice === 'xai' || choice === 'inworld') && s.last ? (s.last.ok ? '<div class="vc-meta" style="margin-left:0">' + esc('Last request ' + vcSttAgo(s.last.ago) + ', answered in ' + s.last.took.toFixed(1) + ' s') + '</div>'
    : vcWarn('Last request failed · Last request failed ' + vcSttAgo(s.last.ago) + '.', { cls: 'vc-warn' })) : '';
  return '<div class="card vc-c" id="vcSttCard"><div class="vc-ch"><div><h3 class="vc-ct">Speech to text</h3><div class="vc-csub">Talk to your NPCs with SkyrimNet\'s push-to-talk.</div></div></div><div class="vc-bd">' +
    '<div class="vc-lab" style="margin-top:0">Turn my voice into text</div><div class="vc-tiles">' + tile('off', 'Off') +
    tile('xai', 'With xAI', !s.hasKey, '', s.hasKey ? '' : keyOnly('xai', 'xAI key needed · Needs your xAI key.')) +
    tile('inworld', 'With Inworld', !s.hasInworldKey, '', s.hasInworldKey ? '' : keyOnly('inworld', 'Inworld key needed · Needs your Inworld key.')) + tile('local', 'On a device') + '</div>' + cloud +
    '<div class="vc-stt" id="vcSttEngines">' + order.map(d => vcSttBlock(d, d === use, s)).join('') + '</div>' +
    (vcSttErr ? vcWarn(vcLead('Speech to text failed', vcSttErr), { err: true, attrs: 'style="margin:6px 0"' }) : '') +
    vcStepsCard('stt', 'How to connect SkyrimNet to speech', VC_STT_STEPS, !s.last, { id: 'vcSttAddr', text: s.address }) + '</div></div>';
}
function vcSttCopy(btn) {
  const v = (document.getElementById('vcSttAddr') || {}).textContent || '';
  try { navigator.clipboard.writeText(v); } catch (e) {}
  const o = btn.innerHTML; btn.textContent = 'Copied'; setTimeout(() => { btn.innerHTML = o; }, 1200);
}
function vcSttPick(choice) {
  if (choice === 'xai' || choice === 'inworld') { vcModal = { type: 'stt', who: choice }; vcModalDraw(); vcRender(); return; }          // turning it on is confirmed first; the choice stays where it was until then
  vcSttPost({ choice });
}
async function vcSttPost(body) {
  vcSttErr = '';
  try { await lmPost('/config/voice/stt', body); } catch (e) { vcSttErr = e.message; }
  await vcLoad();
}
async function vcSttInstall(model, pc) {
  vcSttErr = '';
  try { await lmPost('/config/voice/stt/install', { model, pc: pc || 'this' }); delete vcSttOpen[pc || 'this']; delete vcSttPicked[pc || 'this']; } catch (e) { vcSttErr = e.message; }
  await vcLoad();
}
async function vcSttCancel(model, pc) { try { await lmPost('/config/voice/stt/cancel', { model, pc: pc || 'this' }); } catch (e) {} await vcLoad(); }
async function vcSttUninstall(model, pc) {
  vcSttErr = '';
  try { await lmPost('/config/voice/stt/uninstall', { model, pc: pc || 'this' }); } catch (e) { vcSttErr = e.message; }
  await vcLoad();
}
async function vcSttAct(pc, action) {
  vcSttErr = '';
  try { await lmPost('/config/voice/stt/act', { pc, action }); } catch (e) { vcSttErr = e.message; }
  await vcLoad();
}
function vcSttLog(pc) { vcOpenLog(pc, '/config/voice/stt/log?pc=' + encodeURIComponent(pc)); }
function vcSttSet(on, who) { return vcSttPost({ choice: on ? (who || 'xai') : 'off' }); }
function vcSttConfirm(who) { vcCloseModal(); vcSttSet(true, who); }
function vcModalDraw() {
  const box = document.getElementById('vcModalBox');
  if (!box) return;
  const m = vcModal;
  if (!m) { box.style.display = 'none'; box.innerHTML = ''; return; }
  let h;
  if (m.type === 'stt') {
    h = '<div class="vc-dialog" role="dialog" aria-modal="true" tabindex="-1" id="vcDialog"><h3>Turn on speech to text?</h3>' +
      (m.who === 'inworld' ? '<p>Your voice recordings will be sent to Inworld to be turned into text. Inworld\'s terms apply. Turn this on?</p>' : '<p>Your voice recordings will be sent to xAI to be turned into text. xAI\'s terms apply. Turn this on?</p>') +
      '<div class="vc-ft"><button class="ghost" onclick="vcCloseModal()">Cancel</button><button class="primary" onclick="vcSttConfirm(\'' + (m.who === 'inworld' ? 'inworld' : 'xai') + '\')">Turn on</button></div></div>';
  } else if (m.type === 'iw') {
    h = '<div class="vc-dialog" role="dialog" aria-modal="true" tabindex="-1" id="vcDialog"><h3>Send your NPCs\' lines to Inworld?</h3>' +
      '<p>Every line your NPCs speak, and the voice samples used to make their voices, will be sent to Inworld. Inworld\'s terms apply. Continue?</p>' +
      '<div class="vc-ft"><button class="ghost" onclick="vcCloseModal()">Cancel</button><button class="primary" onclick="vcIwConfirm()">Continue</button></div></div>';
  } else if (m.type === 'clip' && m.wordsOnly) {
    h = '<div class="vc-dialog" role="dialog" aria-modal="true" aria-labelledby="vcClipTitle" tabindex="-1" id="vcDialog"><h3 id="vcClipTitle">Edit the words for ' + esc(m.voice) + '</h3>' +
      '<div class="vc-field"><label for="vcClipWords">The words spoken in the clip</label>' +
      '<input type="text" id="vcClipWords" value="' + esc(m.words) + '" placeholder="Type exactly what the clip says" onkeydown="if (event.key === \'Enter\') vcWordsSave()"></div>' +
      (m.error ? vcWarn(vcLead("Couldn't save clip", m.error), { err: true }) : '') +
      '<div class="vc-ft"><button class="ghost" onclick="vcCloseModal()">Cancel</button><button class="primary"' + (m.busy ? ' disabled' : '') + ' onclick="vcWordsSave()">Save</button></div></div>';
  } else if (m.type === 'clip') {
    const seen = ((vcClips && vcClips.clips) || []).map(x => '<option value="' + esc(x.voice) + '">').join('');
    h = '<div class="vc-dialog" role="dialog" aria-modal="true" aria-labelledby="vcClipTitle" tabindex="-1" id="vcDialog"><h3 id="vcClipTitle">Add a clip</h3>' +
      '<div class="vc-field"><label for="vcClipVoice">Which voice is this clip for?</label>' +
      '<input type="text" id="vcClipVoice" list="vcClipVoices" value="' + esc(m.voice) + '" placeholder="femalenord" onkeydown="if (event.key === \'Enter\') vcClipDialogGo()"><datalist id="vcClipVoices">' + seen + '</datalist></div>' +
      '<div class="vc-field"><label for="vcClipWords">The words spoken in the clip (this voice needs them)</label>' +
      '<input type="text" id="vcClipWords" placeholder="Type exactly what the clip says"></div>' +
      '<p class="lm-muted" style="margin:0">Type the exact name SkyrimNet uses for the voice, then choose your audio file.</p>' +
      (m.error ? vcWarn(vcLead("Couldn't save clip", m.error), { err: true }) : '') +
      '<div class="vc-ft"><button class="ghost" onclick="vcCloseModal()">Cancel</button><button class="primary"' + (m.busy ? ' disabled' : '') + ' onclick="vcClipDialogGo()">' + (m.busy ? 'Waiting for the file window…' : 'Choose file…') + '</button></div></div>';
  } else if (m.type === 'uninstall') {
    const where = m.key === 'this' ? 'this device' : esc(m.key);
    const frees = m.key === 'this' && vcOv.uninstallFreesBytes ? ' It frees about ' + vcGb(vcOv.uninstallFreesBytes) + ' GB.' : '';
    const others = (m.installed || []).filter(x => x !== m.model);
    h = '<div class="vc-dialog" role="dialog" aria-modal="true" tabindex="-1" id="vcDialog"><h3>Uninstall ' + esc(vcMN(m.model)) + '?</h3>' +
      (others.length ? '<p>This removes the ' + esc(vcMN(m.model)) + ' model from ' + where + '. ' + esc(vcMN(others[0])) + ' stays. Your own voice clips are kept. You can install it again any time.</p>'
        : '<p>This removes the voice engine and the voice model from ' + where + '.' + frees + ' Your own voice clips are kept. You can install it again any time.</p>') +
      '<div class="vc-ft"><button class="ghost" onclick="vcCloseModal()">Cancel</button><button class="primary" onclick="vcConfirmUninstall()">Uninstall</button></div></div>';
  } else if (m.type === 'change') {
    const where = m.key === 'this' ? 'this device' : esc(vcShowPc(m.key));
    h = '<div class="vc-dialog" role="dialog" aria-modal="true" tabindex="-1" id="vcDialog"><h3>Change the voice on ' + where + '?</h3>' +
      '<p>' + esc(vcMN(m.old)) + ' stops now, and its files are removed once the new voice is installed. Your own voice clips are kept.</p>' +
      '<div class="vc-ft"><button class="ghost" onclick="vcCloseModal()">Cancel</button><button class="primary" onclick="vcConfirmChange()">Change voice (model)</button></div></div>';
  } else if (m.type === 'clear') {
    const kept = (vcOv.downloads && vcOv.downloads.totalBytes) || 0;
    h = '<div class="vc-dialog" role="dialog" aria-modal="true" tabindex="-1" id="vcDialog"><h3>Clear kept downloads?</h3>' +
      '<p>This frees up ' + vcGb(kept) + ' GB. Your working voices won\'t break, but installing on another device later will mean downloading the files again.</p>' +
      '<div class="vc-ft"><button class="ghost" onclick="vcCloseModal()">Cancel</button><button class="primary" onclick="vcConfirmClear()">Clear kept downloads</button></div></div>';
  } else if (m.type === 'output') {
    h = '<div class="op-modal-box" role="dialog" aria-modal="true" tabindex="-1" id="vcDialog"><h3>Engine output on ' + (m.key === 'this' ? 'this device' : esc(vcShowPc(m.key))) + '</h3>' +
      '<div class="lm-muted" id="vcOutHead"></div><pre class="op-log" id="vcOutText"></pre>' +
      '<div class="vc-ft"><label class="lm-muted">Show more lines <select onchange="vcOutSize(this.value)">' + VC_OUT_SIZES.map(n => '<option value="' + n + '"' + (vcOut && vcOut.size === n ? ' selected' : '') + '>' + n + '</option>').join('') + '</select></label>' +
      '<button id="vcOutPause" onclick="vcOutToggle()">Pause</button><button onclick="vcOutClear()">Clear view</button><button onclick="vcCopyOut(this)">Copy all</button><button class="primary" onclick="vcCloseModal()">Close</button></div></div>';
  } else {
    const body = m.error ? vcWarn(vcLead("Couldn't read log", m.error), { err: true }) : m.text == null ? '<div class="lm-muted">Reading details…</div>' :
      !m.text.trim() ? '<div class="lm-muted">Nothing to show yet.</div>' : '<pre class="op-log" id="vcLogText">' + esc(m.text) + '</pre>';
    h = '<div class="op-modal-box" role="dialog" aria-modal="true" tabindex="-1" id="vcDialog"><h3>Voice log on ' + (m.key === 'this' ? 'this device' : esc(vcShowPc(m.key))) + '</h3>' + body +
      '<div class="vc-ft"><button onclick="vcCopyLog(this)">Copy</button><button class="primary" onclick="vcCloseModal()">Close</button></div></div>';
  }
  box.innerHTML = h;
  box.style.display = 'flex';
  if (m.type === 'output') vcOutDraw();
  const focus = document.getElementById(m.type === 'clip' ? (m.wordsOnly ? 'vcClipWords' : 'vcClipVoice') : 'vcDialog');
  if (focus && focus.focus) focus.focus();
}
document.addEventListener('keydown', e => { if (e.key === 'Escape' && vcModal) vcCloseModal(); });

// ---- the Other devices tab: Higgs as one more program on a device's card ----
function vcPcVoiceName(v) { const m = vcModels().find(x => x.key === v.model); return (m && m.name) || v.modelName || 'Voice'; }          // (the voice tab's list is only loaded once that tab has been open: the device's own report names its voice, never a default)
function vcPcRow(r) {
  const rep = r.report || {}, v = rep.voice;
  if (!v) return '';
  const id = r.id, j = v.install, vname = vcPcVoiceName(v);
  let dot, text, btn = '';
  if (typeof opUnBusy !== 'undefined' && opUnBusy[opUnKey(id, 'voice')]) { dot = 'warn'; text = 'Uninstalling'; }
  else if (j && j.state === 'running') { dot = 'warn'; text = 'installing'; }
  else if (!v.installed) {
    dot = 'none'; text = 'not installed';
    btn = '<button class="ghost" onclick="vcSetupOn(\'' + jsq(id) + '\')">Set it up</button>';
  } else if (v.state === 'ready') {
    dot = 'on'; text = 'ready' + (v.gpuMemoryMb ? ' · ' + vcMbGb(v.gpuMemoryMb) + ' GB' : '');
    btn = opPowerBtns(id, 'voice', 'running');          // Restart and Shut down, as on every service row (other_pcs_ui.py)
  } else if (v.state === 'starting' || v.state === 'getting_ready') { dot = 'warn'; text = String(v.label || 'starting').toLowerCase(); btn = opPowerBtns(id, 'voice', ''); }
  else {
    dot = v.state === 'stopped' ? 'idle' : 'off'; text = String(v.label || 'stopped').toLowerCase();
    btn = opPowerBtns(id, 'voice', 'stopped');
  }
  if (v.installed && text !== 'Uninstalling' && !(j && j.state === 'running')) btn += '<button class="ghost lc-del" onclick="opAskUninstall(\'' + jsq(id) + '\', \'voice\')">Uninstall</button>';
  let h = '<div class="op-prog">' + opDot(dot, v.label || '') + '<b>' + esc(vname) + '</b> <span class="lm-muted">' + esc(text) + '</span><span class="op-grow"></span>' + btn + '</div>';
  const g = (rep.gpus || [])[0];
  const anyLoaded = (rep.programs || []).some(p => (p.models || []).some(m => m.loaded));
  if (v.state === 'ready' && anyLoaded && g && g.memory_total_mb && g.memory_used_mb != null && g.memory_used_mb / g.memory_total_mb >= 0.9)
    h += '<div style="padding:0 0 6px 17px">' + mpWarn('Graphics memory nearly full · `' + vname + '` and a loaded AI model are near this card\'s limit, so lines may be slower.', { cls: 'op-note' }) + '</div>';
  return h;
}
async function vcPcAct(id, what) {
  try { await lmPost('/config/voice/pc/' + what, { id }); } catch (e) { if (typeof opShowError === 'function') opShowError(opLead('Voice action failed', e.message), true); else opNote = e.message; }
  if (typeof opRefresh === 'function') opRefresh(true);
}
function vcSetupOn(id) { vcPick = id; showMainTab('voice'); }

function vcFromHash() { if (location.hash === '#voice') showMainTab('voice'); }
window.addEventListener('hashchange', vcFromHash);
window.addEventListener('load', vcFromHash);
"""
