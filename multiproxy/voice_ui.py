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
  /* Your devices (design/mockup-voice-devices.html): one row per device; the columns have fixed widths, so opening a row never moves another's */
  #vcMainCard { overflow:visible }
  .vc-dv { border:1px solid var(--line); border-radius:9px; background:color-mix(in srgb, var(--text) 4%, var(--panel)); padding:10px 14px; margin-bottom:8px }
  .vc-dv.open { border-color:color-mix(in srgb, var(--accent) 55%, var(--line)) }
  .vc-dvh { display:grid; grid-template-columns:14px minmax(0,1fr) 190px 120px 74px 300px; gap:10px; align-items:center; min-height:34px; cursor:pointer }
  .vc-dvh.norole { grid-template-columns:14px minmax(0,1fr) 190px 120px 300px }
  .vc-dvh > div:not(.vc-btns) { white-space:nowrap; overflow:hidden; text-overflow:ellipsis; min-width:0 }
  .vc-ar, .vc-ar:hover, .vc-ar:active { background:none; border:0; padding:0; color:var(--accent); font:inherit; cursor:pointer }
  .vc-dvr { color:var(--muted) }
  .vc-dvmode { color:var(--muted); font-size:0.85rem }
  .vc-dvh .vc-btns { justify-content:flex-end; flex-wrap:nowrap; cursor:default }
  .vc-dvm { padding-left:24px }
  .vc-dvm .vc-meta { margin-left:0 }
  .vc-dvbody { border-top:1px solid var(--line); margin-top:10px; padding:0 0 4px 24px }
  .vc-dvbody .vc-sub { margin-left:0 }
  .vc-dvfoot { font-size:0.85rem; margin-top:4px }
  @media (max-width:900px) { .vc-dvh, .vc-dvh.norole { grid-template-columns:14px minmax(0,1fr) auto } .vc-dvh .vc-dvv { grid-column:2 } .vc-dvh .vc-dvs, .vc-dvh .vc-dvr { grid-column:2 } .vc-dvh .vc-btns { grid-column:2 / -1; justify-content:flex-start; flex-wrap:wrap } }
  .vc-dialog { background:var(--panel); border:1px solid var(--line2, var(--line)); border-radius:12px; padding:22px 26px; width:min(560px, 100%); display:flex; flex-direction:column; gap:10px; outline:none }
  .vc-dialog h3 { margin:0 0 2px; font-size:1.1rem }
  .vc-dialog p, .vc-dialog li { font-size:0.88rem; line-height:1.5; margin:0 }
  .vc-dialog ul { padding-left:20px; margin:4px 0; display:flex; flex-direction:column; gap:6px }
  .vc-chk { display:flex; gap:10px; align-items:flex-start; font-size:0.88rem; margin:10px 0 }
  .vc-chk input { margin-top:3px }
  .vc-ft { display:flex; justify-content:flex-end; gap:8px; margin-top:14px }
  /* Voice clips */
  .vc-t td.vc-who { font-weight:600; color:var(--text) }
  .vc-t td.vc-file code { font-family:ui-monospace, Consolas, monospace; font-size:0.8rem; color:var(--muted); background:none; padding:0 }
  .vc-t td.vc-act { width:152px; text-align:right; overflow:visible; white-space:nowrap }
  .vc-t td.vc-act > span + span { margin-left:4px }
  .vc-t td.vc-act button + button { margin-left:0 }
  .vc-t td.vc-act button.vc-ib { width:28px; height:28px; padding:0; display:inline-flex; align-items:center; justify-content:center; font-size:0.78rem }
  .vc-t td.vc-act button.vc-del { border-color:var(--line); color:inherit }
  .vc-t td.vc-act button.vc-del:hover, .vc-t td.vc-act button.vc-del:focus-visible { border-color:color-mix(in srgb, var(--err) 70%, transparent); background:color-mix(in srgb, var(--err) 14%, transparent); color:var(--err-text) }
  .vc-t tr.vc-warnrow td { border-top:0; padding-top:0; white-space:normal }
  .vc-t .vc-dash { color:var(--muted) }
  .vc-empty { color:var(--muted); padding:22px 4px; text-align:center }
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
  .vc-ownx { font-size:0.78rem; padding:1px 9px }
  .vc-own { margin-top:10px }
  .vc-own .lm-form { margin-top:8px }
  .vc-ownmsg { min-height:1.6em; margin-top:4px }
  .lm-form label.chk { display:flex; align-items:center; gap:8px }
  .lm-form label.chk input { flex:none }
  .vc-own .vc-info.vc-ownnote { display:block }
  .vc-own details { margin-top:10px }
  .vc-own pre { white-space:pre-wrap; overflow-wrap:anywhere; margin:6px 0 0; font-size:0.8rem; color:var(--muted) }
  @media (max-width:820px) { .vc-tkcols { display:none } .vc-tk { grid-template-columns:24px 1fr } .vc-tk .spec { text-align:left; grid-column:2 } .vc-tk .spec::before { content:attr(data-l) ": "; color:var(--muted) } }
  /* a running voice: one filled button, the SkyrimNet steps folded (DESIGN.md "running service") */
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
  /* Standard | Streaming on the Voice card's header (design/mockup-voice-streaming-switch.html): the status dot and the switch (Settings' .st-seg), Which voice? under them.
     The hovers open under the description, never catch the mouse, and show on hover or keyboard focus only; the card must not cut them off. */
  #vcMainCard { overflow:visible }
  .vc-swcol { display:flex; flex-direction:column; align-items:flex-end; gap:8px; margin-left:auto }
  .vc-swline { display:flex; align-items:center; gap:6px }
  .vc-swdot { display:inline-flex; align-items:center; padding:7px 5px; border-radius:6px; cursor:help }
  .vc-swdot .op-dot { margin:0 }
  .vc-swdot:focus-visible, .vc-swline .st-seg button:focus-visible { outline:2px solid var(--accent); outline-offset:-2px }
  .vc-swline .st-seg button[aria-disabled="true"] { cursor:not-allowed }
  .vc-swline .st-seg button.vc-swoff { opacity:.45 }
  .vc-swhead > div:first-child { position:relative }
  .vc-tip { position:absolute; right:0; top:100%; margin-top:6px; z-index:20; visibility:hidden; pointer-events:none; width:max-content; max-width:min(540px, 100%); box-sizing:border-box; padding:6px 10px; border-radius:6px; background:var(--panel); border:1px solid var(--line2, var(--line)); color:var(--text); font-size:0.85rem; line-height:1.45; text-align:left; box-shadow:0 6px 18px rgba(0,0,0,0.35) }
  .vc-swhead:has(#vcSwDot:hover, #vcSwDot:focus-visible) #vcTipDot, .vc-swhead:has(#vcSwStd:hover, #vcSwStd:focus-visible) #vcTipStd, .vc-swhead:has(#vcSwStr:hover, #vcSwStr:focus-visible) #vcTipStr { visibility:visible }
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
    <div id="vcModalBox" class="op-modal" style="display:none" onclick="if (event.target === this && !vcStays()) vcCloseModal()"></div>
    <div id="vcBody"><div class="lm-muted">Looking at your devices…</div></div>
  </div>
"""

VOICE_JS = r"""// ---------------- Voice tab ----------------
// The pills are the cards on the page, in page order: a new card needs no entry here to get one. VC_JUMP_ALL only keeps the row's room for a card that is not there now.
const VC_JUMP_ALL = ['Voice', 'Ready voices', 'NPC voices', 'Voice volume', 'Speech to text', 'Voice clips'];
if (typeof jumpRegister === 'function') jumpRegister('vcJump', 'paneVoice', () => jumpIds(Array.from(document.querySelectorAll('#vcBody .vc-c[id]'), c => c.id)), { reserve: VC_JUMP_ALL });
let vcOv = null, vcTimer = null, vcLoading = false, vcClipsBusy = false;
let vcFit = {};              // device key ('this' or a device's name) -> { fit, error, at }
let vcPick = null;           // a device another page asked for ("Set it up"): its row is opened and brought into view at the next draw
let vcFirstMain = null;      // the primary when the tab was first drawn: its row is the one open until the person says otherwise
let vcDrawKey = '';          // the device whose row is being drawn (a warning's Fix it button is about that one)
let vcSwitching = null;       // a voice or device change waiting for the other device's answer: { kind: 'model'|'pc', k, model, pc, was } (the screen shows the new choice at once, with "Switching...")
let vcSwitchWarn = {};       // device -> the one line shown when a switch did not work
const VC_SWITCH_LIMIT_MS = 20000;
let vcModelPick = {};        // device -> a voice chosen in "Voice on this device" that isn't installed there yet (nothing: the row follows the voice that device uses)
let vcPaused = {}, vcWas = {}, vcDismiss = {};   // device key -> paused download / saw it install / a failed-check message the player closed
let vcLook = {}, vcSig = {};     // device -> a finished step being looked at again; which step its row was last on
let vcModal = null;          // { type: 'license' | 'uninstall' | 'clear' | 'log', key, ... }
let vcTick = {}, vcMenu = '';          // vcMenu: the device whose ⋯ is open
let vcNote = {}, vcRowErr = {}, vcErr = '', vcCarry = '', vcCarryTo = '';   // per device: a note, a failed action. vcCarry: the one amber line said when copying the clips to another device FAILED (a success says nothing)
let vcSamples = {};          // device key -> [[seconds, bytes done]] (for an honest "time left")
let vcCancelled = {};        // device key -> true once its install was cancelled (until the next one starts)
let vcTest = { k: '', busy: false, note: '', warn: '' };      // the Test button: which row, making a line / what to say after it (note: nothing was made, warn: it failed)
let vcChange = null;                                  // Change voice (model)…: { k: the device, old: the voice being replaced } from the player's yes until the new voice is in and the old one is removed
let vcTestVoice = '';                                 // which of the player's own clips the Test line uses (only asked when there is more than one)
let vcSttErr = '';
let vcClips = null, vcClipsTick = 0, vcClipErr = '', vcClipNote = '', vcPlaying = '', vcAudio = null;

const VC_HOW = [
  '<b>Setup</b>: Open a device, choose a voice, tick the license, and click Next: Download.',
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
  const here = vcDrawKey || (typeof vcShownKey === 'function' && typeof vcOv !== 'undefined' && vcOv ? vcShownKey() : '');          // (a line in a device's row is about that device)
  return mpWarn(p.sign + (p.lead && rich ? p.lead + ' · ' + rich : p.lead || rich), Object.assign({ title: mpWarnPlain(text).replace(/\*\*/g, ''), device: here === 'this' ? '' : here }, opts || {}, { html: true }));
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
const VC_STREAM_KEYS = ['breeze', 'fish'];          // the voices the engine can stream (voice_engine.STREAMING_VOICES; a test keeps the two lists equal)
function vcCloudVoice() { return !!(typeof vcOv !== 'undefined' && vcOv && vcOv.streaming && vcOv.streaming.cloud); }
function vcSnSteps(i, thisAddress, asItems) {           // the SkyrimNet settings steps, in SkyrimNet's own words, chosen by the installed voice: Higgs has its own engine in SkyrimNet; Qwen3-TTS and Chatterbox go through its OpenAI-Compatible one (its Model is the reserved name multiproxy: the voice chosen in Quick Switch answers, whatever voice it is, 2026-12-01)
  const key = (i && i.model) || 'higgs';
  const open = 'In SkyrimNet, open <b>Voice</b> &gt; <b>Text-to-Speech</b>.';
  const save = 'Press <b>Save</b>, then <b>Test Voice</b>.';
  const cloud = vcCloudVoice();          // Inworld is the voice: the steps are the same two ways, whatever the devices have
  const steps = (cloud || VC_STREAM_KEYS.includes(key)) && vcStreamPicked() ? vcStrSteps()          // Streaming voice picked: SkyrimNet's Inworld engine (these steps are drawn only here)
    : !cloud && key === 'higgs' ? [open,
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
  'Click \u25b6 to hear the clip.'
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
function vcNotOffered(k) { const e = k === 'this' ? (vcOv.thisEngine || {}) : ((((vcOv.pcs || []).find(x => x.id === k)) || {}).voice || {}); return e.unavailableModels || []; }          // voices this device's engine can't run (voice_engine.VOICES_NOT_ON): left out unless it already has them, as a retired voice is
function vcMine(k) { return vcModels().filter(m => m.custom && m.device === k); }          // that device's own voices (models not on the list)
function vcModelOf(k) { return (vcSwitching && vcSwitching.kind === 'model' && vcSwitching.k === k && vcSwitching.model) || vcModelPick[k] || vcActiveModel(k); }          // the model a device's row is about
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
    if (vcOv.carried) { vcCarry = vcCarryText(vcOv.carried.count, vcOv.carried.error, vcOv.carried.pc); vcCarryTo = vcOv.carried.pc; }
    vcErr = vcErr === 'LOAD' ? '' : vcErr;
    vcChangeFinish();
    Object.keys(vcModelPick).forEach(k => { if (vcActiveModel(k) === vcModelPick[k]) delete vcModelPick[k]; });
    if (vcChangeWant) vcChangeAsk();
    vcWantFit();
    try { vcKeys().forEach(tk => { const ti = vcInfo(tk); if (ti) vcWantTakeFit(tk, ti); }); } catch (e) {}
  } catch (e) {
    if (typeof mpIsGone === 'function' && mpIsGone(e && e.message)) mpGoneSeen();          // MultiProxy isn't running: the one box over the page says so (steps_ui mpGoneShow), not this tab's own
    else if (!vcOv) { vcErr = 'LOAD'; (typeof reportDrawFailure === 'function' && reportDrawFailure('voice', e, 'vcBody', VC_CANT_READ.split(' · ')[1])); }
  }
  vcLoading = false;
  vcDraw();                                                // the page is drawn the moment the overview is in: the clip list is another request, can be slow (it asks the device Higgs runs on), and follows
  if (vcOv && (!vcClips || ++vcClipsTick % 2 === 0 || vcClips.pc !== vcOv.location)) vcLoadClips().then(vcRender);
}
function vcDraw() {
  try { vcRender(); } catch (e) { (typeof reportDrawFailure === 'function' && reportDrawFailure('voice', e, 'vcBody', VC_CANT_READ.split(' · ')[1])); }
}
// The device the voice runs on (the Primary, unless the cloud voice is): the cards below the list and Which voice? are about this one.
function vcShownKey() { return (vcSwitching && vcSwitching.kind === 'pc' && vcSwitching.pc) || (vcOv && vcOv.location) || 'this'; }
function vcChain() { const c = vcOv && vcOv.backups && vcOv.backups.chain; return c && c.length ? c : [(vcOv && vcOv.location) || 'this']; }          // [primary, backup 1, ...], as Routing numbers them
function vcSpeaker() { return vcChain()[0]; }
function vcKeys() {          // the rows: the ones in use first, in their order, then the rest
  const all = ['this'].concat((vcOv.pcs || []).map(p => p.id)), used = vcChain().filter(k => all.includes(k));
  return used.concat(all.filter(k => !used.includes(k)));
}
function vcOpen(k) {
  const key = 'vcdev:' + k, i = vcInfo(k, true);
  if (i && (i.job || i.jobError || vcPaused[k]) && mpFoldUser[key] === undefined) mpFoldSet(key, true);          // an install under way or gone wrong is shown, and stays open when it ends
  return mpFoldOpen(key, k === (vcFirstMain || vcShownKey()) ? true : null);          // (null, never false: a row that was merely closed can still open by itself when it is the primary)
}
function vcOpenRow(k) { mpFoldSet('vcdev:' + k, true); }
function vcRowToggle(k) { mpFoldSet('vcdev:' + k, !vcOpen(k)); vcMenu = ''; vcRender(); vcWantFit(); }
function vcWantFit(only) {          // the memory and disk check, for each open row that is setting a voice up
  if (!vcOv) return;
  (only ? [only] : vcKeys().filter(vcOpen)).forEach(k => {
    const i = vcInfo(k);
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
  });
}

// A download that changes nothing about how the voice runs (another way to sound; the extra file for making new voices): never shown as the voice installing.
function vcSideStep(j) { return !!j && (j.step === 'take' || j.step === 'design'); }
// ---- what is known about one device ----
function vcInfo(key, raw) {          // raw: the device as it is, whatever voice is being picked in its row
  const ov = vcOv;
  let i;
  if (key === 'this') {
    const e = ov.thisEngine || {}, t = ov.thisPc || {}, inst = e.install || null;
    i = { key, online: true, hasVoice: true, installed: !!e.installed, state: e.state, label: e.label, detail: e.detail, ready: !!e.ready,
      gpuMb: e.gpuMemoryMb, lastMs: e.lastLineMs, waiting: e.linesWaiting || 0, licenseOk: !!t.licenseOk, gpu: t.gpu, ramGb: t.ramGb, autostart: !!t.autostart,
      job: inst && inst.state === 'running' && !vcSideStep(inst) ? { step: inst.step, done: inst.done, total: inst.total, speed: 0, message: '' } : null,
      jobError: inst && inst.state === 'error' && !vcSideStep(inst) ? inst.error : '', jobReason: inst && inst.state === 'error' && !vcSideStep(inst) ? (inst.reason || '') : '', jobBad: inst && inst.state === 'error' && !vcSideStep(inst) ? (inst.badFile || '') : '', jobFailStage: inst && inst.failedIn === 'download' ? 'preparing' : 'installing',
      jobDone: !!(inst && inst.state === 'done' && !vcSideStep(inst)), died: e.state === 'died', take: e.take || '', takes: e.takes || [], takeJob: inst && inst.step === 'take' ? inst : null, ownFailed: e.ownFailed || null, trial: e.trial || null };
  } else {
    const p = (ov.pcs || []).find(x => x.id === key);
    if (!p) return null;
    const lk = p.lastKnown, gone = p.online === false && !!(p.voice || lk);          // (a device that is off, whose voice is known: it is "not ready", and its card is about THAT voice)
    const v = p.voice || (lk ? { installed: lk.installed, model: lk.model, installedModels: lk.installedModels, state: 'unreachable' } : {}), j = p.job, vit = v.install && v.install.step === 'take' ? v.install : null, vi = vcSideStep(v.install) ? null : v.install;
    let job = null, jobError = '', jobReason = '';
    if (j && j.state === 'running') job = { step: null, stage: j.stage, done: j.done, total: j.total, speed: j.speed_bps || 0, message: j.message || '' };
    else if (vi && vi.state === 'running') job = { step: null, stage: 'installing', done: vi.done, total: vi.total, speed: 0, message: '' };
    if (j && j.state === 'error') { jobError = j.error; jobReason = j.reason || ''; } else if (vi && vi.state === 'error') { jobError = vi.error; jobReason = vi.reason || ''; }
    i = { key, online: p.online, hasVoice: p.hasVoice, installed: !!v.installed, state: gone ? 'unreachable' : (v.state || 'not_installed'), label: gone ? '' : v.label, detail: gone ? 'Not ready' : v.detail, ready: gone ? false : !!v.ready,
      gpuMb: v.gpuMemoryMb, lastMs: v.lastLineMs, waiting: v.linesWaiting || 0, licenseOk: !!(ov.thisPc || {}).licenseOk, gpu: p.gpu, ramGb: p.ramGb, autostart: !!p.autostart, job, jobError, jobReason,
      takesOld: p.online !== false && p.takesSupported === false, jobBad: j && j.state === 'error' ? (j.badFile || '') : '', jobFailStage: j ? j.stage : vi && vi.failedIn === 'download' ? 'preparing' : '', jobModel: j && j.state === 'error' ? (j.model || '') : '', jobDone: !!((j && j.state === 'done') || (vi && vi.state === 'done')), died: v.state === 'died', pcRow: p, take: v.take || '', takes: v.takes || [], takeJob: vit, ownFailed: v.ownFailed || null, trial: v.trial || null };
  }
  i.activeModel = vcActiveModel(key); i.model = raw ? i.activeModel : vcModelOf(key); i.modelName = vcMN(i.activeModel);
  i.canRun = key === 'this' || vcCanRun(i.pcRow, i.model);
  if (i.model !== i.activeModel) {                          // a voice that is not installed on that PC yet is being set up: the card is about that one
    i.installed = vcInstalledModels(key).includes(i.model); i.modelName = vcMN(i.model);
    i.licenseOk = !!(((vcOv.thisPc || {}).licenses || {})[i.model]);
  } else if (!i.licenseOk || key !== 'this') {
    i.licenseOk = !!(((vcOv.thisPc || {}).licenses || {})[i.model]);
  }
  if (vcDismiss[key] && vcDismiss[key] === i.jobBad) { i.jobBad = ''; i.jobError = ''; i.jobReason = ''; }
  if (key === ov.location && key === vcSpeaker() && ov.status) {                  // where lines go: the routed status knows the queue and an unreachable device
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
const VC_STEPS = [['Setup', 'The voice and the license'], ['Download', 'Saved on this device'], ['Install', 'Send it to the PC where it runs']];
function vcModelRow(k, i) {
  const installed = vcInstalledModels(k), cur = i.model, id = 'vcSelModel-' + esc(k);
  const opts = vcModels().filter(m => (!m.custom || m.device === k) && (!m.retired || installed.includes(m.key) || m.key === cur) && (!vcNotOffered(k).includes(m.key) || installed.includes(m.key) || m.key === cur)).map(m => '<option value="' + esc(m.key) + '"' + (m.key === cur ? ' selected' : '') + '>' + esc(m.label + (m.isNew ? ' · New' : '') + (installed.includes(m.key) && !m.custom ? ' · installed' : '') + (vcChange && vcChange.k === k && m.key === vcChange.old ? ' · current' : '')) + '</option>').join('');
  const row = vcMRow(cur);
  return '<div class="vc-lab">Voice on this device</div><select id="' + id + '" aria-label="Voice on this device" onchange="vcChooseModel(this.value, \'' + jsq(k) + '\')">' + opts + '</select>' +
    '<div class="lm-muted" style="margin:4px 0 0">' + esc(row.oneLine) + (row.sizeBytes ? ' About ' + vcGb(row.sizeBytes) + ' GB to download.' : '') + '</div>' +
    (row.builtWith ? '<div class="lm-muted" style="margin:2px 0 0">' + esc(row.builtWith) + '</div>' : '') +          // the licence asks for it where the voice is shown (Fish Audio)
    (row.warning ? mpWarn(row.warning, { cls: 'vc-takewarn' }) : '');
}
function vcStepper(now, finished, k) {
  let h = '<div class="vc-stp" role="tablist">';
  VC_STEPS.forEach((s, n) => {
    const done = finished || n < now, on = (!finished && n === now) || vcLook[k] === n;
    h += '<button class="vc-st' + (done ? ' done' : '') + (on ? ' now' : '') + '" role="tab" aria-selected="' + on + '"' +
      (done ? ' onclick="vcLookAt(' + n + ', \'' + jsq(k) + '\')"' : ' tabindex="-1" aria-disabled="true" style="cursor:default"') + '>' +
      '<span class="vc-n">' + (done ? '&#10003;' : n + 1) + '</span><span><b>' + s[0] + '</b><small>' + s[1] + '</small></span></button>';
  });
  return h + '</div>';
}
function vcPhase(k, i) {                        // which step a running install is on: 1 Download, 2 Install
  const j = i.job;
  if (k === 'this') return j.step === 'warmup' ? 2 : 1;
  return j.stage === 'preparing' ? 1 : 2;
}
function vcFailPhase(k, i) { return i.jobFailStage === 'preparing' ? 1 : 2; }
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
      : vcWarn('Courier needs update · `' + vcShowPc(k) + '` runs an older MultiProxy Courier. Update it using the newest download, then come back.', { cls: 'vc-warn', device: k }) };
  }
  if (i.online === false) return { ok: false, busy: '', notes: vcWarn("Can't reach " + vcShowPc(k) + ' · `' + vcShowPc(k) + "` isn't answering. It may be asleep or turned off.", { cls: 'vc-warn', err: true }) };
  if (i.canRun === false) { const uc = ucInline(k, vcShowPc(k)); return { ok: false, busy: '', notes: mpWarn('Courier needs update · Courier on <code class="mp-wl-v">' + esc(vcShowPc(k)) + '</code> needs an update.' + (uc.text ? ' ' + uc.text : ''), { cls: 'vc-warn', html: true, after: uc.btn, device: k }) }; }
  if (f.loading && !fit) return { ok: false, busy: 'Checking ' + esc(vcPcName(k)) + '…', notes: '' };
  if (!fit) return { ok: false, busy: '', notes: vcWarn(f.error || "Couldn't check that device · MultiProxy couldn't check that device right now. Try again.", { cls: 'vc-warn' }) };
  if (fit.verdict === 'refuse') {
    return { ok: false, busy: '', notes: (fit.reasons || []).map(r => vcWarn(r.replace(/^This device's/, k === 'this' ? "This device's" : k + "'s"), { cls: 'vc-warn', err: true })).join('') + vcDriverSteps(k, fit) +
      ((vcOv.pcs || []).length ? vcWarn("Device can't run voice · Set up on another device.", { cls: 'vc-warn', err: true }) : '') };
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
  let h = '<div>' + vcModelRow(k, i) + '</div>' + gate.notes;
  if (k === 'this') h += vcWarn('Shares your graphics card · On this PC, voice shares your card with Skyrim and local models. Another PC keeps memory free.', { cls: 'vc-warn' });
  const read = '<a class="lm-link" href="' + esc(mrow.licenseUrl) + '" target="_blank" rel="noopener noreferrer">Read it</a>' + (mrow.licenseNote ? '<br><span class="lm-muted">' + esc(mrow.licenseNote) + '</span>' : '');
  if (lic) h += '<div class="vc-lic" id="vcLicDone"><span>You accepted the ' + esc(mrow.licenseWho) + ' license' + (mrow.key === 'breeze' ? '' : ' for ' + esc(mrow.label)) + '. ' + read + '</span></div>';      // already accepted: a plain line for this voice only
  else h += '<label class="vc-lic"><input type="checkbox" id="vcTickBox-' + esc(k) + '" data-k="' + esc(k) + '" data-model="' + esc(i.model) + '"' + (ticked ? ' checked' : '') + ' onchange="vcTickChange(this)"><span>I have read and agree to the <a class="lm-link" href="' + esc(mrow.licenseUrl) + '" target="_blank" rel="noopener noreferrer">' + esc(mrow.licenseWho) + ' license</a>.' + (mrow.licenseNote ? ' <span class="lm-muted">' + esc(mrow.licenseNote) + '</span>' : '') +
    '<br><span class="lm-muted">You only need to agree once per voice, and it covers every PC you install ' + esc(mrow.label) + ' on.</span></span></label>';
  const same = !!(vcChange && vcChange.k === k && i.model === vcChange.old);          // changing the voice, but still on the one it has: nothing to download
  h += '<div class="vc-fld"><button class="primary" id="vcNext-' + esc(k) + '" data-gate="' + (gate.ok && !same ? 1 : 0) + '"' + (gate.ok && ticked && !same ? '' : ' disabled') + ' onclick="vcNext(\'' + jsq(k) + '\')">Next: Download</button>' +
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
// A failed install stays on the step that failed (the red line is above it): one button tries again. What was downloaded or sent is kept, so it is not fetched or sent twice.
function vcPaneFailed(k) { return '<div class="vc-fld"><button class="primary" onclick="vcResume(\'' + jsq(k) + '\')">Try again</button></div>'; }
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
  if (n === 0) return '<p class="vc-lead">Voice set up on <b>' + where + '</b>. License accepted.</p>';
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
function vcTrack(k, i) {                        // remember an install we watched run: done but not yet reported installed stays on "set up", not back to Setup. Installed: the steps go
  if (i.job) vcWas[k] = true;
  else if (i.installed || !i.jobDone) delete vcWas[k];
}
function vcWantSteps(k, i) {
  return !!((vcChange && vcChange.k === k) || i.job || i.jobBad || (vcWas[k] && i.jobDone) || (!i.installed && !['starting', 'getting_ready', 'unreachable'].includes(i.state)));
}
// A failed install, on every step: the red line, why it failed when that is known, and the Log button for the device the install was for.
function vcFailLine(k, i) {
  const why = i.jobReason ? vcWarn("Install didn't finish · `" + i.modelName + "` didn't finish installing on `" + vcPcName(k) + '`: ' + String(i.jobReason).replace(/\.\s*$/, '') + '.', { cls: 'vc-why', err: true }) : '';
  return '<div class="vc-failed" style="margin:0 0 10px"><div class="vc-inline">' + vcWarn(vcLead('Install failed', i.jobError), { cls: 'vc-grow', err: true }) +
    '<button onclick="vcOpenLog(\'' + jsq(k) + '\')">Log</button></div>' + why + '</div>';
}
function vcSteps(k, i) {
  const finished = !!(vcWas[k] && i.jobDone && !i.job);
  let now, pane, failed = false;
  if (finished) { now = 3; pane = vcPaneDone(k, i); }
  else if (i.job) { now = vcPhase(k, i); pane = now === 1 ? vcPaneDownload(k, i) : vcPaneInstall(k, i); }
  else if (i.jobBad) { now = vcFailPhase(k, i); pane = vcPaneBad(k, i); }
  else if (vcPaused[k]) { now = 1; pane = vcPanePaused(k, i); }
  else if (i.jobError && i.model === (i.jobModel || i.activeModel)) { failed = true; now = vcFailPhase(k, i); pane = vcPaneFailed(k); }          // (another voice picked: back to Setup)
  else { now = 0; pane = vcPaneSetup(k, i); }
  const sig = now + (finished ? 'f' : '');
  if (sig !== vcSig[k]) { vcSig[k] = sig; delete vcLook[k]; }
  if (vcLook[k] !== undefined && (finished || vcLook[k] < now)) pane = failed && vcLook[k] === 0 ? vcPaneSetup(k, i) : vcPaneLook(k, i, vcLook[k]); else delete vcLook[k];          // (after a failure, Setup is the real one: the voice can be changed there)
  let h = vcStepper(now, finished, k);
  h += '<div class="vc-pane">';
  if (!i.job && !finished && i.jobError && !i.jobBad) h += vcFailLine(k, i);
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
    '<div class="vc-inline" style="margin-top:6px"><button class="ghost" onclick="vcMoveKept(true)">Move</button><button class="ghost" onclick="vcMoveKept(false)">Not now</button></div>';
  return h + '</div>';
}
function vcOpenKept() { vcDo(() => lmPost('/config/voice/downloads/open-folder')); }
async function vcChangeKept() {
  vcMenu = '';
  try {
    const r = await lmPost('/config/settings/pick-folder', { what: 'voicedownloads' });
    if (r && r.path) await lmPost('/config/voice/folders', { downloadsFolder: r.path });
  } catch (e) { vcErr = e.message; }
  await vcLoad();
}
function vcMoveKept(go) {
  vcDo(async () => {
    const d = await lmPost('/config/voice/downloads/move', { move: go });
    vcNote.this = go ? (d.left ? 'Some files stayed put · Moved ' + d.moved + ' file(s); ' + d.left + ' couldn\'t be checked and stayed where they were.' : '') : '';
  });
}
function vcFacts(i) {
  return i.state === 'ready' && i.busyLabel ? i.busyLabel + '.' : '';          // (the state itself is the pill: "Ready")
}
// Breeze only: the sound it runs with, in the director's words ("Breeze on MSI using Standard voice"). Nothing when the device did not say which (an older Courier, not answered yet, last known state):
// never a guess. It is the same saved value the "How it should sound" choice reads (i.take, from the engine's take_key).
// While the voice restarts for a choice just made there (vcTakeSwitch), it reads "switching to Standard voice" until it is ready again (director 2026-12-02); a plain start keeps the plain words.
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
  return mpCard(vcSnSteps(i, 'the address above', true), { title: 'How to connect SkyrimNet', cls: 'vc-fold', fold: { key: 'voice:' + k, auto: vcTakeSwitchOf(k, i) || vcStrSwitching() ? null : vcCloudVoice() ? !!vcOv.streaming.problem : i.state !== 'ready', redraw: 'vcRender()', chip: mpChip('vcAddr', vcOv.address) } });
}
function vcStrSwitching() { return !!(vcOv && vcOv.streaming && vcOv.streaming.state === 'switching'); }          // (a restart for Streaming or Standard voice never opens and closes the fold)
// Any other set of steps on this tab: the same card as the voice card's, fold line as its heading, the address chip beside it (steps_ui.py).
function vcStepsCard(key, title, items, auto, addr) {
  return mpCard(items, { title: title, cls: 'vc-fold', fold: { key: key, auto: auto, redraw: 'vcRender()', chip: addr ? mpChip(addr.id, addr.text) : '' } });
}
// Standard or Streaming, on the engine line of the voice in use (director 2026-12-03): "Switching to Streaming…" while the voice restarts for that choice, then
// "Streaming · Most natural voice". Nothing when the choice is not there to make (not Breeze, not the device in use, streaming not possible here). The choice
// already names the new mode while it restarts; a failed restart puts the old one back (voice_streaming.py), so the line shows the old mode again by itself.
function vcStrMode(k, i) {
  const c = vcOv && vcOv.streaming;
  if (!c || !c.visible || !c.available || c.cloud || !VC_STREAM_KEYS.includes(i.activeModel) || k !== (vcOv.location || 'this')) return null;          // (c.cloud: Inworld speaks, no device does)
  const mode = c.choice === 'streaming' ? 'Streaming' : 'Standard';
  return { switching: c.state === 'switching', text: c.state === 'switching' ? 'Switching to ' + mode + '…' : mode };
}
// The running card's line under its title: a line with a lead-in is the warning line (red when the voice is down); a plain status ("Not ready") keeps its plain look.
function vcRunLine(s, err) { return String(s || '').indexOf(' · ') > 0 ? vcWarn(s, { tag: 'span', err: !!err }) : vcRich(s); }
// ---- one row per device: arrow, name and card, voice and quality, state, role, buttons; open, it holds that device's own choices ----
function vcName(k) { return k === 'this' ? 'This device' : vcShowPc(k); }
function vcRole(k) { const n = vcChain().indexOf(k); return n < 0 || (vcChain().length < 2 && !vcHasVoice(k)) ? '' : n ? 'Backup ' + n : 'Primary'; }          // (no voice anywhere in use: nothing is Primary yet)
function vcHasVoice(k) { if (k === 'inworld') return true; const i = vcInfo(k, true); return !!(i && i.installed); }
function vcRowVoice(k, i) {
  if (!i.installed) return i.online === false ? '' : '<span class="lm-muted">No voice yet</span>';
  let t = i.take ? (i.takes || []).find(x => x.key === i.take) : null;
  if (t && i.activeModel !== 'breeze' && !t.own) t = null;
  const sw = t ? vcTakeSwitchOf(k, i) : null;
  const text = vcMRow(i.activeModel).label + (t && t.label ? ' · ' + (sw && sw.to === i.take && (i.state === 'starting' || i.state === 'getting_ready') ? 'switching to ' : '') + t.label : '');
  const sm = vcStrMode(k, i);          // Streaming or Standard: the second line, on the device that speaks
  return '<span title="' + esc(text) + '">' + esc(text) + '</span>' + (sm ? '<br><span class="vc-dvmode">' + esc(sm.text) + '</span>' : '');
}
// The dot and the word. Red or amber only where something is waiting for this device; a device nothing sends lines to is grey whatever it does.
function vcRowState(k, i) {
  const used = vcChain().includes(k), bk = (vcOv && vcOv.backups) || {}, first = !!bk.has && k === vcSpeaker();
  const down = first ? (bk.cover ? 'warn' : 'off') : '';
  const sm = i.installed ? vcStrMode(k, i) : null;
  if ((vcSwitching && vcSwitching.k === k) || (sm && sm.switching)) return ['warn', 'Switching…'];
  if (vcBusy[k] === 'stop') return ['warn', 'Shutting down…'];
  if (i.job) return ['warn', k === 'this' ? (i.job.step === 'warmup' ? 'Installing' : 'Downloading') : (i.job.stage === 'preparing' ? 'Downloading' : 'Installing')];
  if (vcPaused[k]) return ['idle', 'Paused'];
  if (!i.installed) {
    if (i.online === false) return ['idle', 'Offline'];
    return i.jobError ? ['off', 'Install failed'] : ['idle', 'Not set up'];
  }
  if (i.state === 'ready') return [used ? 'on' : 'idle', 'Running'];
  if (vcBusy[k] === 'start' || i.state === 'starting' || i.state === 'getting_ready') return ['warn', 'Starting…'];
  if (i.state === 'too_slow') return ['warn', 'Too slow'];
  if (i.state === 'stopped') return [down || 'idle', 'Stopped'];
  const dot = down || (!used ? 'idle' : k === vcSpeaker() ? 'off' : 'warn');
  if (i.state === 'unreachable') return [dot, 'Not ready'];
  return [dot, i.state === 'died' ? 'Stopped working' : 'Problem'];
}
// The row's buttons: at most one filled one (Test while it runs, Start when stopped, Set up when there is no voice). `quiet`: the open row already has a filled button of its own.
function vcRowButtons(k, i, open, quiet) {
  const q = jsq(k), fill = quiet ? 'ghost ' : '';
  let btns = '';
  const kept = k === 'this' && ((vcOv.downloads && vcOv.downloads.totalBytes) || 0) > 0;
  if (!i.installed) {
    if (!open && i.online !== false && !i.job && !vcPaused[k]) btns += '<button onclick="vcSetUp(\'' + q + '\')">Set up</button>';
  } else {
    const canStart = ['stopped', 'died', 'error'].includes(i.state);
    const busy = vcBusy[k] || (i.state === 'starting' || i.state === 'getting_ready' ? 'start' : '');          // the call still running, or the engine starting (the real state)
    if (busy === 'start') btns += '<button class="' + fill + 'vc-go vc-busy" disabled>Starting...</button>';
    else if (busy === 'stop') btns += '<button class="ghost vc-go vc-busy" disabled>Shutting down...</button>';
    else if (canStart) btns += '<button class="' + fill + 'vc-go" onclick="vcAct(\'' + q + '\', \'start\')">Start</button>';
    if (i.state === 'ready' && !busy) btns += vcTestButton(k, fill);
    if (k !== vcSpeaker() && i.online !== false && !i.job) btns += '<button class="ghost" onclick="vcMoveTo(\'' + q + '\')"' + (vcSwitching ? ' disabled' : '') + '>Make primary</button>';
    if (!busy && !canStart && i.state !== 'unreachable') btns += '<button class="ghost vc-shut" onclick="vcAct(\'' + q + '\', \'stop\')">Shut down</button>';
  }
  if (i.installed || kept) btns += '<span class="vc-menu-wrap"><button class="ghost" onclick="vcToggleMenu(event, \'' + q + '\')" aria-label="More">⋯</button>' + (vcMenu === k ? vcMenuHtml(k, i) : '') + '</span>';
  return btns;
}
// What is wrong or worth knowing about one device: under its row, open or closed.
function vcRowNotes(k, i, open) {
  const used = vcChain().includes(k), speaker = k === vcSpeaker(), bk = (vcOv && vcOv.backups) || {};
  const covered = !!bk.has && speaker && !!bk.cover;
  let h = '', text = '';
  if (vcSwitching && vcSwitching.k === k) h += '<div class="vc-meta">Switching to ' + esc(vcSwitching.kind === 'model' ? vcMN(vcSwitching.model) : vcShowPc(vcSwitching.pc)) + '…</div>';
  if (i.installed && (used || open)) {
    if (i.state === 'ready') text = vcFacts(i) ? esc(vcFacts(i)) : '';
    else if (i.state === 'too_slow') text = vcRunLine(i.detail || "Too slow for live talk · This graphics card can't keep up with live talk.");
    else if (i.state === 'unreachable') text = vcRunLine(i.detail || ("Can't reach " + k + ' · `' + k + "` isn't answering right now."), used && !covered);
    else if (i.state === 'died') text = vcRunLine(i.detail || ('Voice stopped · `' + i.modelName + '` stopped running.'), used && !covered);
    else if (!['stopped', 'starting', 'getting_ready', 'installing', 'not_installed'].includes(i.state)) text = vcRunLine(i.detail || i.label || ('Voice problem · `' + i.modelName + '` ran into a problem.'), used && !covered);
    if (text) h += '<div class="vc-meta">' + text + '</div>';
    if (i.state === 'died' && k === 'this') h += '<div class="vc-meta"><button class="ghost" onclick="vcOpenFolder()">Open folder</button></div>';
    if (k !== 'this' && i.state === 'unreachable' && i.online === false) h += '<div class="vc-meta">Waiting for ' + esc(vcShowPc(k)) + ' to come online</div>';          // (said whatever else is true of the device: it is what the person is waiting for)
    if (k !== 'this' && used && !i.autostart) h += '<div class="vc-warn"><span><b>Won\'t start on its own</b> · Select <a onclick="vcAuto(true, \'' + jsq(k) + '\')">Start when MultiProxy starts</a> to launch it automatically.</span></div>';
  }
  if (speaker && i.state === 'ready' && typeof qlInline === 'function') h += '<div class="vc-meta">' + qlInline() + '</div>';
  const note = vcNote[k];
  if (note) h += note.indexOf(' · ') > 0 ? vcWarn(note, { cls: 'vc-warn' }) : '<div class="vc-meta">' + esc(note) + '</div>';
  if (vcRowErr[k]) h += vcWarn(vcLead('Voice action failed', vcRowErr[k]), { cls: 'vc-warn', err: true });
  if (vcSwitchWarn[k] && !vcSwitching) h += vcWarn(vcSwitchWarn[k], { cls: 'vc-warn' });
  if (vcCarry && (vcCarryTo || vcShownKey()) === k) h += vcWarn(vcCarry, { cls: 'vc-warn' });
  if (i.state === 'starting' || i.state === 'getting_ready') { if (vcTest.k === k) vcTest.warn = ''; }          // a test's "isn't running" is stale once it starts: the button says Starting... (director 2026-12-02)
  if (vcTest.k === k && !vcTest.busy) {          // (while a line is made the button itself says "Testing": no extra line, it made the page jump)
    if (vcTest.warn) h += vcWarn(vcTest.warn, { cls: 'vc-warn' });
    else if (vcTest.note) h += '<div class="vc-meta">' + vcPlain(vcTest.note) + '</div>';
  }
  const ask = speaker ? (vcOv.status || {}).askedModel : null;
  if (ask) h += '<div class="vc-meta">SkyrimNet asked for ' + esc(ask.asked) + '; ' + esc(ask.answered) + ' answered.</div>';
  return h;
}
function vcRowBody(k, i, stepped) {
  let h = '';
  if (stepped) h += vcSteps(k, i);
  else if (i.installed) h += vcModelRow(k, i);
  else { const gate = vcGate(k, i); h += gate.notes || '<div class="lm-muted" style="margin-top:10px">' + gate.busy + '</div>'; }
  const raw = vcInfo(k, true);
  if (raw.installed && i.model === raw.activeModel && !raw.job) h += vcTakesBlock(k, raw);
  if (raw.installed && raw.state === 'ready') h += vcTestPick(k);
  const speaker = vcSpeaker();
  if (k !== speaker && vcHasVoice(speaker)) h += '<p class="lm-muted" style="margin:10px 0 0">Changing this does not move your voice. ' + esc(speaker === 'inworld' ? 'Inworld' : speaker === 'this' ? 'Your main device' : vcName(speaker)) + ' keeps speaking.</p>';
  if (k === 'this' && !stepped) h += vcKept();
  return h;
}
function vcRow(k, solo) {
  vcDrawKey = k === 'this' ? '' : k;
  const raw = vcInfo(k, true), i = vcInfo(k);
  vcTrack(k, i);
  const open = vcOpen(k), stepped = open && vcWantSteps(k, i);
  const quiet = stepped && !raw.job;
  const st = vcRowState(k, raw), card = vcCard(k === 'this' ? (vcOv.thisPc || {}).gpu : (raw.pcRow || {}).gpu), q = jsq(k);
  const notes = vcRowNotes(k, raw, open);
  const h = '<div class="vc-dv' + (open ? ' open' : '') + '" id="vcDev-' + esc(String(k).replace(/[^A-Za-z0-9_-]/g, '_')) + '"><div class="vc-dvh' + (solo ? ' norole' : '') + '" onclick="vcRowToggle(\'' + q + '\')">' +
    '<button type="button" class="vc-ar" aria-expanded="' + open + '" aria-label="' + esc(vcName(k)) + '" onclick="event.stopPropagation(); vcRowToggle(\'' + q + '\')">' + (open ? '&#9662;' : '&#9656;') + '</button>' +
    '<div title="' + esc(vcName(k) + (card ? ' · ' + card : '')) + '"><b>' + esc(vcName(k)) + '</b>' + (card ? ' <span class="lm-muted">· ' + esc(card) + '</span>' : '') + '</div>' +
    '<div class="vc-dvv">' + vcRowVoice(k, raw) + '</div><div class="vc-dvs">' + vcDot(st[0]) + esc(st[1]) + '</div>' + (solo ? '' : '<div class="vc-dvr">' + vcRole(k) + '</div>') +
    '<div class="vc-btns" onclick="event.stopPropagation()">' + vcRowButtons(k, raw, open, quiet) + '</div></div>' +
    (notes ? '<div class="vc-dvm">' + notes + '</div>' : '') + (open ? '<div class="vc-dvbody">' + vcRowBody(k, i, stepped) + '</div>' : '') + '</div>';
  vcDrawKey = '';
  return h;
}
function vcDevices() {
  const keys = vcKeys(), solo = !(vcOv.pcs || []).length && vcChain().length < 2 && vcSpeaker() !== 'inworld';          // one device and nothing else to choose between: no role column
  return '<div class="vc-lab">Your devices</div>' + keys.map(k => vcRow(k, solo)).join('') +
    ((vcOv.pcs || []).length ? '<div class="vc-dvfoot lm-muted">Primary speaks NPC lines. Backups run in <a class="lm-link" role="button" tabindex="0" onclick="vcToRouting()" onkeydown="if (event.key === \'Enter\') vcToRouting()">Routing</a> order.</div>' : '');
}
function vcToRouting() { showMainTab('routing'); if (typeof fmOpenTask === 'function') fmOpenTask('__voice'); }
function vcSetUp(k) { vcOpenRow(k); vcRender(); vcWantFit(k); }
// The Test button: one short line made with the installed voice, the way SkyrimNet's lines are, and played right here. A small choice of clip shows only when the player has
// more than one of their own.
function vcTestClips() { return ((vcClips && vcClips.clips) || []).filter(c => c.source === 'yours' && c.supported); }
function vcTestButton(k, cls) {
  const mine = vcTest.busy && vcTest.k === k;
  return '<button' + (cls ? ' class="' + cls.trim() + '"' : '') + (vcTest.busy ? ' disabled' : '') + ' onclick="vcTestRun(\'' + jsq(k) + '\')">' + (mine ? 'Testing' : 'Test') + '</button>';
}
function vcTestPick(k) {          // which of the player's own clips the Test line uses (only asked when there is more than one)
  const own = vcTestClips();
  if (own.length < 2) return '';
  const cur = own.some(c => c.voice === vcTestVoice) ? vcTestVoice : own[0].voice;
  return '<div class="vc-lab">Voice clip for the test</div><select id="vcSelTest-' + esc(k) + '" aria-label="Voice clip for the test" onchange="vcTestVoice = this.value">' + own.map(c => '<option value="' + esc(c.voice) + '"' + (c.voice === cur ? ' selected' : '') + '>' + esc(c.voice) + '</option>').join('') + '</select>';
}
async function vcTestRun(k) {
  if (vcTest.busy) return;
  k = k || vcShownKey();
  const own = vcTestClips();
  const voice = own.some(c => c.voice === vcTestVoice) ? vcTestVoice : (own[0] ? own[0].voice : '');
  vcTest = { k, busy: true, note: '', warn: '' }; vcRender();
  const failed = "Voice test failed · The voice couldn't speak a line. Click **Log** to see why.";
  try {
    const r = await fetch('/config/voice/test', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(k === vcSpeaker() ? { voice } : { voice, pc: k }) });          // (a device that is not speaking is asked by name)
    if (r.ok && /audio/.test(r.headers.get('Content-Type') || '')) {
      const blob = await r.blob();
      vcTest = { k, busy: false, note: '', warn: '' };
      if (vcAudio) { try { vcAudio.pause(); } catch (e) {} }
      vcPlaying = '';
      const url = URL.createObjectURL(blob);
      vcAudio = new Audio(url);
      vcAudio.onended = vcAudio.onerror = () => { try { URL.revokeObjectURL(url); } catch (e) {} };
      try { await vcAudio.play(); } catch (e) { vcTest = { k, busy: false, note: '', warn: "Browser playback failed · Couldn't play the test line in this browser." }; }
    } else {
      const d = await r.json().catch(() => ({}));
      // 503 = the voice isn't running or its PC isn't answering: the card's dot and buttons already say so, and a line here outlived the restart (director 2026-12-02)
      vcTest = d.needsClip ? { k, busy: false, note: d.detail || 'Clip needed to test · Add a voice clip below to test it.', warn: '' } : { k, busy: false, note: '', warn: r.status === 503 ? '' : (d.detail || failed) };
      if (r.status === 503) vcLoad();
    }
  } catch (e) { vcTest = { k, busy: false, note: '', warn: failed }; }
  vcRender();
}
function vcMenuHtml(k, i) {
  const kept = (vcOv.downloads && vcOv.downloads.totalBytes) || 0;
  const frees = k === 'this' ? (vcOv.uninstallFreesBytes || 0) : 0;
  let h = '<div class="vc-menu" onclick="event.stopPropagation()">';
  if (i.installed) {
    if (i.state !== 'unreachable') h += '<button onclick="vcMenu = \'\'; vcOpenLog(\'' + jsq(k) + '\')">Log</button><button onclick="vcMenu = \'\'; vcOpenOutput(\'' + jsq(k) + '\')">Engine output</button>';
    h += '<button onclick="vcAskChange(\'' + jsq(k) + '\')">Change voice (model)…</button>';
    h += '<button onclick="vcAuto(' + (i.autostart ? 'false' : 'true') + ', \'' + jsq(k) + '\')" title="' + esc(vcMN(vcActiveModel(k))) + ' starts automatically when MultiProxy starts.">' + (i.autostart ? '✓ ' : '') + 'Start when MultiProxy starts</button>';
    h += '<button onclick="vcCheckEngine(\'' + jsq(k) + '\')">Check for an update</button>';
  }
  if (k === 'this' && kept > 0) h += '<button onclick="vcAskClear()">Clear kept downloads (' + vcGb(kept) + ' GB)</button>';          // (the kept files are on this PC)
  if (i.installed) h += '<button onclick="vcAskUninstall(\'' + jsq(k) + '\')">Uninstall' + (frees ? ' (frees ' + vcGb(frees) + ' GB)' : '') + '</button>';
  return h + '</div>';
}
// ---- How it should sound (Breeze): Quickest, Standard, More natural, Most natural. Words and rounded numbers: design/mockup-breeze-sound-choice.html (revision 2); they come from the
// server's table (voice_engine.py, Take), so this script only lays them out. A choice whose file is not on the device downloads first (the voice keeps running as it is), then the
// voice restarts once; a failed download keeps the old choice and says so. ----
let vcTakePick = {}, vcTakeFit = {};              // device -> the choice just clicked, until the device says it; 'device|choice' -> { fit, at } (the memory check of the choice in use)
let vcTakeSwitch = {};                            // device -> { to, posting }: a choice made here, until the voice is ready on it (the card's title says "switching to ..." while it restarts: vcUsing)
function vcTakeGb(b) { return vcGb(b) + ' GB'; }          // (the sizes of the files count like the rest of this tab, the way Windows Explorer does: 4,459,531,840 bytes is 4.2 GB)
function vcWantTakeFit(k, i) {
  if (!i.take || (i.activeModel !== 'breeze' && !i.take.startsWith('own:')) || !i.installed || i.online === false) return;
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
  if (!i.installed) return '';
  const takes = i.takes || [], add = vcOwnBlock(k, i);
  if (!takes.length) return add ? '<div class="vc-sub vc-takes">' + add + '</div>' : '';
  const tj = i.takeJob, running = !!(tj && tj.state === 'running'), cur = i.take || 'pinned';          // ('pinned': MultiProxy's file of a voice with one way)
  if (vcTakePick[k] && (vcTakePick[k] === cur || (tj && tj.state === 'error'))) delete vcTakePick[k];
  const pending = running ? tj.take : (vcTakePick[k] || ''), on = pending || cur;
  const fit = ((vcTakeFit[k + '|' + i.take] || {}).fit) || null;
  const nameOf = key => (takes.find(t => t.key === key) || {}).label || '';
  // The green in-use border stays on the sound the voice really runs until it is ready on the new one, then moves by itself; only the radio moves at the click (director 2026-12-02).
  const sw = vcTakeSwitchOf(k, i), live = sw && sw.to === i.take && sw.from ? sw.from : cur;
  let h = '<div class="vc-sub vc-takes"><div class="vc-lab">How it should sound</div>' +
    '<div class="vc-tkcols"><span></span><span>Choice</span><span class="r">Speed</span><span class="r">Graphics memory</span><span class="r">Download</span></div><div class="vc-tklist">';
  takes.forEach(t => {
    const sel = t.key === on, inUse = t.key === live;
    const gone = !!t.own && !t.onDisk, off = running || gone;
    const cls = 'vc-tk' + (inUse ? ' run' : '') + (off ? ' dis' : '');
    const dl = '<span class="spec r sub" data-l="Download">' + (t.own ? (gone ? 'Not found' : '&#10003; On this device') : t.needsDownloadBytes ? '+' + vcTakeGb(t.downloadBytes) : '&#10003; Downloaded') + '</span>';
    const remove = t.own ? '<button type="button" class="ghost vc-ownx"' + (running ? ' disabled' : '') + ' onclick="event.preventDefault(); vcOwnRemove(\'' + jsq(k) + '\', \'' + jsq(t.label) + '\')">Remove</button>' : '';
    h += '<label class="' + cls + '"><input type="radio" name="vcTake-' + esc(k) + '" value="' + esc(t.key) + '"' + (sel ? ' checked' : '') + (off ? ' disabled' : '') +
      ' onchange="vcChooseTake(\'' + jsq(k) + '\', \'' + jsq(t.key) + '\')"><div><div class="vc-tkname"><b>' + esc(t.label) + '</b>' + remove + '</div><div class="d">' + esc(t.oneLine) + '</div></div>' +
      '<span class="spec r" data-l="Speed">' + (esc(t.speed) || '&mdash;') + '</span><span class="spec r" data-l="Graphics memory">' + (esc(t.memory) || '&mdash;') + '</span>' + dl;
    if (running && t.key === tj.take) {
      const pct = tj.total ? Math.min(100, Math.round(tj.done * 100 / tj.total)) : 0;
      h += '<div class="vc-tkprog">' + vcBarRow(pct) + '<div class="vc-tkline"><span>Downloading ' + vcTakeGb(tj.done) + ' of ' + vcTakeGb(tj.total) + (tj.left ? ' · ' + esc(tj.left) : '') + '</span>' +
        '<span class="vc-tkbtns"><button class="ghost" onclick="vcTakeCancel(\'' + jsq(k) + '\')">Cancel</button></span></div></div>';
    } else if (!running && tj && tj.state === 'error' && t.key === tj.take) {
      h += '<div class="vc-tkprog"><div class="vc-tkline">' + vcWarn(vcLead("Couldn't switch take", tj.error) + ' MultiProxy is still using `' + nameOf(i.take) + '`.', { tag: 'span', cls: 'vc-grow', err: true }) +
        '<span class="vc-tkbtns"><button onclick="vcOpenLog(\'' + jsq(k) + '\')">Log</button>' + (tj.badFile ? '<button class="primary" onclick="vcChooseTake(\'' + jsq(k) + '\', \'' + jsq(t.key) + '\', true)">Download it again</button>' : '') + '</span></div></div>';
    } else if (i.ownFailed && t.own && t.label === i.ownFailed.file) {
      h += '<div class="vc-tkprog">' + vcWarn(i.ownFailed.message, { cls: 'vc-takewarn' }) + '</div>';
    } else if (sel && !running && fit && (fit.flags || []).includes('vram') && (fit.warnings || []).length) {
      h += '<div class="vc-tkprog">' + mpWarn(fit.warnings[0], { cls: 'vc-takewarn' }) + '</div>';
    }
    h += '</label>';
  });
  return h + '</div>' + add +
    (i.activeModel === 'breeze' ? '<div class="vc-info"><span>The creator recommends a graphics card with 12 GB of memory or more for Breeze.</span><a class="vc-ext" href="https://huggingface.co/BreezeBlue/Breeze-TTS-2" target="_blank" rel="noopener noreferrer">Breeze model page <span aria-hidden="true">&#8599;</span></a></div>' : '') + '</div>';
}
// ---- your own model file (voice_own.py): the same button and steps as Local device. The file is picked on THIS device; another device is sent a copy. ----
let vcOwn = {};          // device -> { open, path, error, busy, info (the form of a model that is not on the list), name, deps, clone, transcript, moods, settings, more, key (Edit) }
function vcOwnState(k) { return vcOwn[k] || (vcOwn[k] = { open: false, path: '', error: '', busy: false }); }
function vcOwnFresh(path) { return { open: true, path: path || '', error: '', busy: false, info: null, name: '', deps: {}, clone: true, transcript: null, moods: 'remove', settings: '', more: false, key: '' }; }
function vcOwnWords(f) { return f.transcript ?? !!(f.info && (f.info.canTranscribe || f.info.needsTranscript)); }          // until the player ticks it: on only where this device can make the words, or the model needs them
function vcOwnBlock(k, i) {
  if (i.online === false || i.state === 'unreachable') return '';
  const f = vcOwnState(k), q = jsq(k), send = k !== 'this' ? (i.pcRow || {}).ownSend : null;
  if (send && ['checking', 'sending', 'paused'].includes(send.state)) {
    const line = send.state === 'checking' ? 'Checking the file…' : send.state === 'paused' ? send.message : 'Sending to ' + vcShowPc(k) + ' · ' + vcGb(send.done) + ' of ' + vcGb(send.total) + ' GB';
    return '<div class="vc-own"><div class="vc-lab">Your own model</div><div class="vc-runbar"><div class="vc-row"><div class="vc-grow"><b>' + esc(send.file) + '</b><div class="lm-muted">' + esc(line) + '</div>' +
      vcBarRow(send.total ? Math.min(100, Math.round(send.done * 100 / send.total)) : 0) + '</div><button class="ghost" onclick="vcOwnCancel(\'' + q + '\')">Cancel</button></div></div><div class="vc-ownmsg"></div></div>';
  }
  const error = f.error || (send && send.state === 'error' ? send.message : '');
  const t = i.trial || null;
  if (t && t.state === 'testing' && !f.open) f.open = true;
  let h = '<div class="vc-own">' + vcOwnList(k) + '<button class="ghost" onclick="vcOwnToggle(\'' + q + '\')">' + (f.open ? 'Never mind' : '+ Add your own model') + '</button>';
  if (f.open && (f.info || (t && !f.path))) return h + vcOwnProfile(k, f, t, error) + '</div>';
  if (f.open) h += '<div class="lm-form"><label>Model file</label><div class="lm-line"><input type="text" id="vcOwnPath-' + esc(k) + '" placeholder="Full path to the file" value="' + esc(f.path) + '" oninput="vcOwnState(\'' + q + '\').path = this.value">' +
    '<button class="ghost" onclick="vcOwnBrowse(\'' + q + '\')">Browse…</button></div><div class="lm-actions"><button' + (f.busy ? ' disabled' : '') + ' onclick="vcOwnAdd(\'' + q + '\')">Add</button></div></div>';
  return h + '<div class="vc-ownmsg">' + (error ? vcWarn(vcLead("Couldn't add the file", error), { cls: 'vc-takewarn' }) : '') + '</div></div>';
}
function vcOwnList(k) {          // "Your own voice": the models of a kind that is not on the list, on this device
  const q = jsq(k), mine = vcMine(k);
  if (!mine.length) return '';
  return '<div class="vc-lab">Your own voice</div>' + mine.map(m => '<div class="vc-runbar"><div class="vc-row"><div class="vc-grow"><b>' + esc((m.profile || {}).file || m.name) + '</b><div class="lm-muted">Untested. Check its license before use.</div></div>' +
    '<div class="vc-btns"><button class="ghost" onclick="vcOwnEdit(\'' + q + '\', \'' + jsq(m.key) + '\')">Edit</button><button class="ghost" onclick="vcOwnDrop(\'' + q + '\', \'' + jsq(m.key) + '\')">Remove</button></div></div></div>').join('');
}
function vcOwnProfile(k, f, t, error) {          // the form of a model that is not on the list, and how its test went
  const q = jsq(k), info = f.info, testing = !!(t && t.state === 'testing'), passed = !!(t && t.state === 'ok'), S = 'vcOwnState(\'' + q + '\')';
  let h = '<div class="lm-form">';
  if (info) {
    h += '<label>Model file</label><div class="lm-line"><input type="text" id="vcOwnPath-' + esc(k) + '" placeholder="Full path to the file" value="' + esc(f.path) + '" oninput="' + S + '.path = this.value" onchange="vcOwnInspect(\'' + q + '\')"><button class="ghost" onclick="vcOwnBrowse(\'' + q + '\')">Browse…</button></div>' +
      '<div class="vc-info vc-ownnote"><div>Detected <b>' + esc(info.model) + '</b>. This model isn\'t on the tested list.</div><div>Graphics memory usage unknown. Only load files from trusted sources.</div></div>';
    (info.needs || []).forEach(n => {
      h += '<label>Needed file: ' + esc(n.label) + '</label><div class="lm-line"><input type="text" placeholder="Full path to the file" value="' + esc(f.deps[n.id] || '') + '" oninput="' + S + '.deps[\'' + jsq(n.id) + '\'] = this.value"><button class="ghost" onclick="vcOwnBrowse(\'' + q + '\', \'' + jsq(n.id) + '\')">Browse…</button></div>';
    });
    h += '<label>Name</label><div class="lm-line"><input type="text" maxlength="60" value="' + esc(f.name) + '" oninput="' + S + '.name = this.value"></div>';
  }
  if (passed) {
    const keep = t.previousKey !== t.key;
    return h + '<div class="vc-info"><span>Test line ready—listen before switching.</span><button class="ghost" onclick="vcOwnPlay(\'' + q + '\')">▶ Play</button></div><div class="lm-actions">' +
      (keep ? '<button class="ghost" onclick="vcOwnKeep(\'' + q + '\')">Keep ' + esc(t.previous) + '</button> ' : '') + '<button class="primary" onclick="vcOwnUse(\'' + q + '\', \'' + jsq(t.key) + '\')">Use this voice</button></div></div><div class="vc-ownmsg">' + (error ? vcWarn(error, { cls: 'vc-takewarn' }) : '') + '</div>';
  }
  if (info) {
    h += '<details' + (f.more ? ' open' : '') + ' ontoggle="' + S + '.more = this.open"><summary>More settings</summary>';
    if (info.canClone) h += '<label class="chk"><input type="checkbox"' + (f.clone || info.onlyClones ? ' checked' : '') + (info.onlyClones ? ' disabled' : '') + ' onchange="this.blur(); ' + S + '.clone = this.checked; vcRender()"> Clone each NPC\'s voice from their sample clip</label>';
    if (info.canClone && info.takesTranscript && (f.clone || info.onlyClones)) h += '<label class="chk"><input type="checkbox"' + (vcOwnWords(f) ? ' checked' : '') + ' onchange="this.blur(); ' + S + '.transcript = this.checked"> Include the sample clip\'s transcript</label>';
    h += '<label>Mood tags</label><select id="vcSelMood-' + esc(k) + '" onchange="' + S + '.moods = this.value; this.blur()"><option value="remove"' + (f.moods === 'keep' ? '' : ' selected') + '>Remove</option><option value="keep"' + (f.moods === 'keep' ? ' selected' : '') + '>Keep</option></select>' +
      '<label>Extra settings (name=value, leave empty if unsure)</label><div class="lm-line"><input type="text" placeholder="temperature=0.8" value="' + esc(f.settings) + '" oninput="' + S + '.settings = this.value"></div>' +
      '<div class="lm-muted">Supported settings for this model: ' + esc((info.settings || []).join(', ')) + '.</div></details>' +
      '<div class="lm-actions"><button' + (f.busy || testing ? ' disabled' : '') + ' onclick="vcOwnTest(\'' + q + '\')">Add and test</button></div>';
  }
  if (testing && t.wasRunning) h += '<div class="lm-muted">Pausing ' + esc(t.previous) + ' while testing this voice…</div>';
  h += '</div><div class="vc-ownmsg">';
  if (error) h += vcWarn(error, { cls: 'vc-takewarn' });
  else if (t && t.state === 'failed') h += vcWarn("Couldn't load this voice" + (t.back ? ' · ' + t.previous + ' is back on.' : ''), { cls: 'vc-takewarn' }) +
    (t.details ? '<details' + (f.detailsOpen ? ' open' : '') + ' ontoggle="' + S + '.detailsOpen = this.open"><summary>Engine details</summary><pre>' + esc(t.details) + '</pre></details>' : '');
  return h + '</div>';
}
async function vcOwnInspect(k) {          // what the picked file is: a listed voice's (nothing changes), or a model that is not on the list (the form grows)
  const f = vcOwnState(k);
  if (!f.path) return;
  try {
    const r = await lmPost('/config/voice/own/inspect', { pc: k, path: f.path });
    f.error = '';
    if (r.profile) {
      if (!f.info || f.info.family !== r.profile.family) f.deps = f.deps || {};
      f.info = r.profile;
      if (!f.key && (!f.name || f.name === f.suggested)) f.name = f.suggested = r.profile.name;
    } else f.info = null;
    f.listed = !!r.listed;
  } catch (e) { f.error = e.message; f.info = null; f.listed = false; }
  const ae = document.activeElement; if (ae && ae.blur) ae.blur();
  vcRender();
}
async function vcOwnTest(k) {
  const f = vcOwnState(k);
  if (f.busy) return;
  f.busy = true; f.error = '';
  const ae = document.activeElement; if (ae && ae.blur) ae.blur();
  vcRender();
  try {
    await lmPost('/config/voice/own/test', { pc: k, key: f.key, name: f.name, path: f.path, deps: f.deps, clone: f.clone, transcript: vcOwnWords(f), moods: f.moods, settings: f.settings });
  } catch (e) { f.error = e.message; }
  f.busy = false;
  await vcLoad();
}
async function vcOwnPlay(k) {
  const f = vcOwnState(k);
  try {
    const r = await fetch('/config/voice/own/audio?pc=' + encodeURIComponent(k));
    if (!r.ok) throw new Error(((await r.json().catch(() => ({}))).detail) || "Browser playback failed · Couldn't play the test line in this browser.");
    if (vcAudio) { try { vcAudio.pause(); } catch (e) {} }
    vcPlaying = '';
    const url = URL.createObjectURL(await r.blob());
    vcAudio = new Audio(url);
    vcAudio.onended = vcAudio.onerror = () => { try { URL.revokeObjectURL(url); } catch (e) {} };
    await vcAudio.play();
    f.error = '';
  } catch (e) { f.error = e.message; }
  vcRender();
}
function vcOwnUse(k, key) { vcOwn[k] = { open: false, path: '', error: '', busy: false }; delete vcModelPick[k]; vcDo(() => lmPost('/config/voice/own/use', { pc: k, key }), k); }
function vcOwnKeep(k) { vcOwn[k] = { open: false, path: '', error: '', busy: false }; vcDo(() => lmPost('/config/voice/own/dismiss', { pc: k }), k); }
function vcOwnDrop(k, key) { delete vcModelPick[k]; vcDo(() => lmPost('/config/voice/own/remove', { pc: k, key }), k); }
async function vcOwnEdit(k, key) {
  const m = vcMine(k).find(x => x.key === key);
  if (!m) return;
  const p = m.profile || {};
  const f = vcOwn[k] = { ...vcOwnFresh(p.path), key, name: m.name, deps: { ...(p.deps || {}) }, clone: !!p.clone, transcript: p.clone ? !!p.transcript : null, moods: p.moods || 'remove', settings: p.settings || '' };
  try { await lmPost('/config/voice/own/dismiss', { pc: k }); } catch (e) {}
  await vcLoad();
  if (f.path) await vcOwnInspect(k);
}
function vcOwnToggle(k) {
  const f = vcOwnState(k), p = (vcOv.pcs || []).find(x => x.id === k);
  const i = vcInfo(k, true);
  if (f.open && i && i.trial) { vcOwnKeep(k); return; }          // closing the form: a tested profile stays added
  if (f.open) vcOwn[k] = { open: false, path: '', error: '', busy: false };
  else { vcOwn[k] = vcOwnFresh(); if (i && i.trial) { i.trial = null; lmPost('/config/voice/own/dismiss', { pc: k }).then(vcLoad, () => {}); } }
  if (p && p.ownSend && p.ownSend.state === 'error') { delete p.ownSend; lmPost('/config/voice/own/cancel', { pc: k }).catch(() => {}); }          // a failed send's line goes
  vcRender();
}
async function vcOwnBrowse(k, need) {
  const f = vcOwnState(k);
  let picked = '';
  try { const r = await lmPost('/config/local-models/pick-file'); if (r.path) { picked = r.path; f.error = ''; if (need) f.deps[need] = picked; else f.path = picked; } } catch (e) { f.error = e.message; }
  vcRender();
  if (picked && !need) await vcOwnInspect(k);
}
async function vcOwnAdd(k) {
  const f = vcOwnState(k), el = document.getElementById('vcOwnPath-' + k);
  if (el) f.path = el.value;
  if (f.busy) return;
  f.busy = true; f.error = '';
  const ae = document.activeElement; if (ae && ae.blur) ae.blur();
  vcRender();
  try {
    const what = await lmPost('/config/voice/own/inspect', { pc: k, path: f.path }).catch(() => null);          // (a file that can't be read is refused by Add, in its own words)
    if (what && what.profile) { f.busy = false; await vcOwnInspect(k); return; }
    await lmPost('/config/voice/own/add', { pc: k, voice: vcActiveModel(k), path: f.path });
    f.open = false; f.path = '';
  } catch (e) { f.error = e.message; }
  f.busy = false;
  await vcLoad();
}
function vcOwnCancel(k) { vcDo(() => lmPost('/config/voice/own/cancel', { pc: k }), k); }
function vcOwnRemove(k, file) { delete vcTakePick[k]; delete vcTakeSwitch[k]; vcDo(() => lmPost('/config/voice/own/remove', { pc: k, file }), k); }
function vcChooseTake(k, key, again) {
  vcMenu = ''; delete vcNote[k];
  const ae = document.activeElement; if (ae && ae.blur) ae.blur();          // (a focused radio would hold the card back from redrawing)
  const i = vcInfo(k);
  if (!i || (key === (i.take || 'pinned') && !again)) { delete vcTakePick[k]; vcRender(); return; }
  vcTakePick[k] = key;
  const sw = vcTakeSwitch[k] = { to: key, from: i.take, posting: true };
  vcRender();
  vcDo(async () => {
    try { await (k === 'this' ? lmPost('/config/voice/take', { take: key, again: !!again }) : lmPost('/config/voice/pc/take', { id: k, take: key, again: !!again })); }
    catch (e) { delete vcTakePick[k]; if (vcTakeSwitch[k] === sw) delete vcTakeSwitch[k]; throw e; }
    finally {
      sw.posting = false;
      if (key === 'pinned' || key.startsWith('own:')) { delete vcTakePick[k]; if (vcTakeSwitch[k] === sw) delete vcTakeSwitch[k]; }          // (no download to wait for: the device's answer is the truth, also when it went back)
    }
  }, k);
}
function vcTakeCancel(k) { vcDo(() => k === 'this' ? lmPost('/config/voice/cancel') : lmPost('/config/voice/pc/cancel', { id: k }), k); }
// MultiProxy answered but the voice's state couldn't be read (its real case: "isn't running" is the shared box over the page). No voice is named: none has been read yet.
const VC_CANT_READ = "Can't reach voice status · Couldn't read the voice's state.";
function vcRender() {
  const box = document.getElementById('vcBody');
  if (!box) return;
  const ae = document.activeElement;
  if (ae && ae.id && /^vcSel/.test(ae.id) && !vcSwitching) return;                 // an open drop-down would close if the card were rebuilt under it (a choice just made has closed it: vcBlur)
  if (ae && ae.closest && ae.closest('#vcBody') && ae.tagName === 'INPUT') return;      // and so would the address someone is selecting to copy
  if (!vcOv) { box.innerHTML = vcErr === 'LOAD' ? vcWarn(VC_CANT_READ, { err: true }) : typeof mpGone !== 'undefined' && mpGone ? '' : '<div class="lm-muted">Looking at your devices…</div>'; return; }
  if (vcFirstMain === null) vcFirstMain = vcShownKey();
  const asked = vcPick && vcKeys().includes(vcPick) ? vcPick : null;
  vcPick = null;
  if (asked) vcOpenRow(asked);
  const main = vcShownKey(), i = vcInfo(main, true) || vcInfo('this', true), k = i.key;          // the primary: what the cards below the list are about
  const rows = vcDevices();          // (first: it follows the installs, which the cards below read)
  const sw = vcStrSwitch(), which = typeof wvLink === 'function' ? wvLink() : '';
  const swFocus = ae && ae.id && /^vcSw/.test(ae.id) ? ae.id : '';          // (the dot or a choice someone reached with the keyboard keeps the focus, and so its hover, across a redraw)
  box.innerHTML = '<div class="card vc-c" id="vcMainCard" onclick="if (vcMenu) { vcMenu = \'\'; vcRender(); }"><div class="vc-ch' + (sw ? ' vc-swhead' : '') + '"><div><h3 class="vc-ct">Voice</h3>' +
    '<div class="vc-csub">Choose Higgs, Qwen3-TTS, VoxCPM2, MOSS-TTS Nano, Breeze, or Fish Audio.</div>' + (sw ? sw.tips : '') + '</div>' +
    (sw ? '<div class="vc-swcol">' + sw.controls + which + '</div>' : which) + '</div>' +
    '<div class="vc-bd">' + mpCard(VC_HOW, { title: 'Start here', tag: 'h3', name: 'voice' }) +
    (vcErr && vcErr !== 'LOAD' ? vcWarn(vcLead('Voice action failed', vcErr), { err: true, attrs: 'style="margin:0 0 10px"' }) : '') +
    (vcCloudVoice() || (i.installed && !i.job) ? vcHowFold(i.key, i) : '') + rows +
    (i.installed && typeof heStrengthBlock === 'function' ? heStrengthBlock(k, i) : '') +          // Emotion strength + Hear emotions (voice_emotions.py): the primary's
    (vcOv.tagsSwitchedOn ? '<p class="lm-muted">✓ "My NPCs use the Higgs voice engine" was switched on for you in Settings.</p>' : '') + '</div></div>' +
    (!i.job && i.installed && typeof rvCard === 'function' ? rvCard() : '') +          // Ready voices (ready_voices_ui.py): drawn only while a voice that keeps prepared voices runs
    (typeof nvCard === 'function' ? nvCard() : '') + (typeof vvCard === 'function' ? vvCard() : '') + vcSttCard() + (!i.job && i.installed ? vcClipsCard() : '');
  if (asked) { const el = document.getElementById('vcDev-' + String(asked).replace(/[^A-Za-z0-9_-]/g, '_')); if (el && el.scrollIntoView) el.scrollIntoView({ block: 'nearest' }); vcWantFit(asked); }
  if (swFocus) { const el = document.getElementById(swFocus); if (el && el.focus) el.focus({ preventScroll: true }); }
  vcIwAskAhead((vcOv.inworld || {}).askAhead);
  if (typeof wvAfterRender === 'function') wvAfterRender();          // (voice_which.py: a voice picked in the Which voice? pop-up carries on from here)
}

// ---- actions ----
let vcBusy = {};                 // device -> 'start' | 'stop' while that button's call is still running
async function vcDo(fn, k) {          // k: the device the button was on; a failure is said in its row
  vcErr = ''; if (k) delete vcRowErr[k];
  try { await fn(); } catch (e) { if (k) vcRowErr[k] = e.message; else vcErr = e.message; }
  await vcLoad();
}
// A choice in a drop-down: the box keeps the focus after it closes, and the card is not redrawn under a focused drop-down, so without this the line under the box
// stayed on the old voice until the player clicked elsewhere.
function vcBlur() { const ae = document.activeElement; if (ae && ae.id && /^vcSel/.test(ae.id) && ae.blur) ae.blur(); }
// Run a change on a device: the screen shows the new choice and "Switching..." at once; when the device answers the card settles, and when it fails or does not
// answer in time, the box and the line go back to what the device really uses and one warning says so.
async function vcSwitchRun(sw, fn) {
  vcMenu = ''; delete vcNote[sw.k]; delete vcRowErr[sw.k]; delete vcSwitchWarn[sw.k]; vcErr = '';
  const was = sw.kind === 'pc' ? vcShownKey() : sw.k;
  sw.was = { pc: was, model: vcActiveModel(was) };
  vcBlur();
  vcSwitching = sw; vcRender();
  let why = null, timer;
  try {
    await Promise.race([fn(), new Promise((_, rej) => { timer = setTimeout(() => rej(new Error('`' + vcPcName(sw.pc || sw.k).replace(/^./, c => c.toUpperCase()) + "` didn't answer in time.")), VC_SWITCH_LIMIT_MS); })]);
  } catch (e) { why = (e && e.message) || "It didn't work."; }
  clearTimeout(timer);
  vcSwitching = null;
  if (sw.kind === 'model') delete vcModelPick[sw.k];
  await vcLoad();
  if (why) {
    const done = sw.kind === 'model' ? vcActiveModel(sw.k) === sw.model : (vcOv.location || 'this') === sw.pc;      // (an answer that came late may have worked after all)
    if (!done) {
      const w = String(why).replace(/^[^·]*? · /, '').replace(/\.\s*$/, '');          // (a server line's own lead-in is left out inside the brackets)
      vcSwitchWarn[sw.k] = sw.kind === 'model'
        ? "Couldn't switch voice · Couldn't switch to `" + vcMN(sw.model) + '` on `' + vcPcName(sw.k) + '` (' + w + '). Still using `' + vcMN(sw.was.model) + '`.'
        : "Couldn't move voice · Couldn't move voice to `" + vcShowPc(sw.pc) + '` (' + w + '). Still on `' + vcPcName(sw.was.pc) + '`.';
      vcRender();
    }
  }
}
function vcChooseModel(m, k) {
  k = k || vcShownKey();
  vcMenu = ''; delete vcNote[k]; delete vcSwitchWarn[k];
  vcOpenRow(k);
  if (m === vcActiveModel(k)) { delete vcModelPick[k]; vcBlur(); vcRender(); return; }
  if (vcInstalledModels(k).includes(m)) {                  // already on that PC: just use it (a running voice is stopped; start it again from the row)
    delete vcModelPick[k];
    vcSwitchRun({ kind: 'model', k, model: m }, () => k === 'this' ? lmPost('/config/voice/model', { model: m }) : lmPost('/config/voice/pc/select', { id: k, model: m }));
    return;
  }
  vcModelPick[k] = m; vcBlur(); vcRender(); vcWantFit(k);
}
function vcMoveTo(id) {          // Make primary
  vcMenu = '';
  const cloud = !!(vcOv.inworld && vcOv.inworld.on);
  vcSwitchRun({ kind: 'pc', k: id, pc: id }, async () => {
    const d = await lmPost('/config/voice/location', { pc: id }); vcCarry = vcCarryText(d.clipsCarried, d.clipsError, id); vcCarryTo = id;
    if (cloud) await lmPost('/config/voice/inworld', { on: false });          // (Inworld was speaking: "primary" means this device speaks now)
  });
}
function vcToggleMenu(ev, k) { ev.stopPropagation(); vcMenu = vcMenu === k ? '' : k; vcRender(); }
function vcTickChange(el) {
  vcTick[el.dataset.model] = el.checked;
  const b = document.getElementById('vcNext-' + el.dataset.k);
  if (b) b.disabled = !(el.checked && b.dataset.gate === '1');
}
function vcLookAt(n, k) { if (vcLook[k] === n) delete vcLook[k]; else vcLook[k] = n; vcRender(); }
async function vcNext(k) {
  vcMenu = ''; delete vcNote[k]; delete vcPaused[k]; vcOpenRow(k);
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
  }, k);
}
function vcPause(k) {
  vcPaused[k] = true; delete vcNote[k];
  vcDo(() => k === 'this' ? lmPost('/config/voice/cancel') : lmPost('/config/voice/pc/cancel', { id: k }), k);
}
function vcResume(k) { delete vcPaused[k]; vcInstall(k); }
function vcStopPause(k) { delete vcPaused[k]; vcNote[k] = 'Cancelled. What was downloaded is kept, so Set it up carries on from there.'; vcRender(); }
async function vcRedownload(k, file) {
  delete vcDismiss[k]; vcSamples[k] = [];
  await vcDo(() => lmPost('/config/voice/redownload', { pc: k, file }), k);
}
function vcDismissBad(k) { const i = vcInfo(k); vcDismiss[k] = i.jobBad; vcRender(); }
function vcCancel(k) {
  vcCancelled[k] = true;
  vcNote[k] = 'Cancelled. What was downloaded is kept, so Set it up carries on from there.';
  vcDo(() => k === 'this' ? lmPost('/config/voice/cancel') : lmPost('/config/voice/pc/cancel', { id: k }), k);
}
function vcAct(k, what) {
  delete vcNote[k]; vcMenu = ''; vcBusy[k] = what; if (typeof vcRender === 'function') vcRender();
  vcDo(async () => { try { await (k === 'this' ? lmPost('/config/voice/' + what) : lmPost('/config/voice/pc/' + what, { id: k })); } finally { delete vcBusy[k]; } }, k);
}
function vcAuto(on, k) { vcMenu = ''; vcDo(() => lmPost('/config/voice/autostart', { on, pc: k || 'this' }), k || 'this'); }
async function vcCheckEngine(k) {          // about the device whose row asked
  vcMenu = '';
  let note;
  try {
    const r = await fetch('/config/voice/engine-check' + (k === 'this' ? '' : '?pc=' + encodeURIComponent(k)));
    if (!r.ok) throw new Error();
    const d = await r.json();
    note = d.upToDate ? 'You have the newest engine MultiProxy has been tested with (' + d.newest + ').'
      : d.courierOld ? (d.courierSays ? d.courierSays : d.courierFix ? 'Courier needs update · Update Courier on `' + vcShowPc(k) + '` before getting engine `' + d.newest + '`. Press **Update Courier** in **Overview**, then try again.'
        : 'Courier version mismatch · Update MultiProxy Courier on `' + vcShowPc(k) + '` with the newest download, then try again.')          // (newer, or can't tell: Update Courier may not be there)
      : d.installed ? 'A newer engine (' + d.newest + ') is ready. Uninstall and install again to update.'
      : k === 'this' ? 'Voice not installed · This voice isn\'t installed on this device yet.' : 'Voice not installed · This voice isn\'t installed on `' + vcShowPc(k) + '` yet.';
  } catch (e) { note = "Couldn't check right now · Try checking again later."; }
  vcNote[k] = note;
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
// The list is a table (design/mockup-voice-clips-list.html, Version 2): NPC, Type, Game ID and Voice file, then four small icon buttons. A character MultiProxy has a voice record for
// (the route adds `npc`: name, game id and the Type word saved when the voice was made) shows by name; any other clip shows its voice name, with a dash for Type and Game ID.
const VC_ICON = (d) => '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="' + d + '"/></svg>';
const VC_ICONS = { edit: VC_ICON('M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z'), swap: VC_ICON('M17 3l4 4-4 4M21 7H8M7 21l-4-4 4-4M3 17h13'), bin: VC_ICON('M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6M10 11v6M14 11v6') };
const VC_CLIP_WORDS = {
  empty: "No voice clips added. Click Add a clip\u2026 or create one from an NPC's row.",
  needWords: "Clip words needed \u00b7 Couldn't read the words in this clip. Add them with Edit words.",
  needWordsNoEdit: 'Clip words needed \u00b7 Add the words this clip says using Replace file.',
  unsupported: '\u00b7 Unsupported file format',
  play: 'Play clip', stop: 'Stop', edit: 'Edit words', replace: 'Replace file', remove: 'Remove clip', cols: ['NPC', 'Type', 'Game ID', 'Voice file']
};
function vcIconBtn(tip, inner, onclick, cls) {
  return '<span title="' + esc(tip) + '"><button class="ghost vc-ib' + (cls ? ' ' + cls : '') + '" aria-label="' + esc(tip) + '" onclick="' + onclick + '">' + inner + '</button></span>';
}
function vcClipRow(x) {
  const v = jsq(x.voice), W = VC_CLIP_WORDS;
  const qwen = !!vcClips && !!vcMRow(vcActiveModel(vcClips.pc)).needsWords;      // (Qwen3-TTS and Breeze: the voices that need the words a clip says)
  // These voices need the words a clip says. The voice works them out by itself (when it can); a row speaks up only when that has failed or can't be done.
  const needWords = x.supported && qwen && !x.hasWords && (x.wordsFailed || !x.canTranscribe);
  const canEdit = x.supported && qwen && (x.hasWords || x.canTranscribe);
  const n = x.npc || null, dash = '<span class="vc-dash">\u2013</span>';
  const playing = vcPlaying === x.voice + '|yours';
  const btns = (x.supported ? vcIconBtn(playing ? W.stop : W.play, playing ? '&#9632;' : '&#9654;', 'vcPlay(\'' + v + '\', \'yours\')') : '') +
    (canEdit ? vcIconBtn(W.edit, VC_ICONS.edit, 'vcEditWords(\'' + v + '\')') : '') +
    vcIconBtn(W.replace, VC_ICONS.swap, 'vcAskClip(\'' + v + '\')') + vcIconBtn(W.remove, VC_ICONS.bin, 'vcRemoveClip(\'' + v + '\')', 'vc-del');
  const name = n ? n.name : x.voice;
  const type = n && n.type ? esc(n.type) : dash;
  const id = n && n.gameId && typeof nvId === 'function' ? nvId(n.gameId) : dash;
  const file = '<code>' + esc(x.voice) + '</code>' + (x.supported ? '' : ' <span class="lm-muted">' + esc(W.unsupported) + '</span>');
  return '<tr><td class="vc-who" title="' + esc(name) + '">' + esc(name) + '</td><td>' + type + '</td><td>' + id + '</td><td class="vc-file" title="' + esc(x.voice) + '">' + file + '</td><td class="vc-act">' + btns + '</td></tr>' +
    (needWords ? '<tr class="vc-warnrow"><td colspan="5">' + mpWarn(x.canTranscribe ? W.needWords : W.needWordsNoEdit, { tag: 'span' }) + '</td></tr>' : '');
}
// Only the player's own clips are listed; the voices SkyrimNet has asked for show up only as suggestions inside the Add a clip pop-up.
function vcClipRows() {
  const c = vcClips || { clips: [] };
  const rows = c.clips.filter(x => x.source === 'yours');
  if (!rows.length) return '<div class="vc-empty">' + esc(VC_CLIP_WORDS.empty) + '</div>';
  return '<table class="nv-t vc-t"><colgroup><col style="width:17%"><col style="width:10%"><col style="width:12%"><col><col style="width:152px"></colgroup><tr>' +
    VC_CLIP_WORDS.cols.map(h => '<th>' + esc(h) + '</th>').join('') + '<th></th></tr>' + rows.map(vcClipRow).join('') + '</table>';
}
function vcClipsDraw() { const el = document.getElementById('vcClipRows'); if (el) el.innerHTML = vcClipRows(); }
function vcClipsCard() {
  const c = vcClips, ok = !!c && !c.error;
  const own = ok ? c.clips.filter(x => x.source === 'yours').length : 0;
  let h = '<div class="card vc-c" id="vcClipsCard"><div class="vc-ch"><div><h3 class="vc-ct">Voice clips</h3>' + (ok ? '<span class="vc-cnt">' + own + '</span>' : '') +
    '<div class="vc-csub">' + VC_CLIPS_WHAT.join(' ') + '</div></div>' + (ok ? '<div class="vc-btns">' + (c.onThisPc ? '<button class="ghost" onclick="vcClipsOpenFolder()">Open folder</button>' : '') + '<button class="primary" onclick="vcAskClip(\'\')">Add a clip…</button></div>' : '') + '</div><div class="vc-bd">';
  if (!c) return h + '<div class="lm-muted">Looking for your clips…</div></div></div>';
  if (c.error) return h + vcWarn(vcLead("Couldn't read clips", c.error), { err: true }) + '</div></div>';
  if (vcClipErr) h += vcWarn(vcClipErr, { err: true, attrs: 'style="margin:0 0 10px"' });
  if (vcClipNote) h += '<div class="lm-muted" style="margin:0 0 10px">' + esc(vcClipNote) + '</div>';
  h += '<div id="vcClipRows">' + vcClipRows() + '</div>' +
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
function vcStays() { return !!(vcModal && vcModal.type === 'clip'); }          // (typed words: only its buttons close it)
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
function vcAskUninstall(k) { vcMenu = ''; vcModal = { type: 'uninstall', key: k, model: vcActiveModel(k), installed: vcInstalledModels(k) }; vcModalDraw(); }
// Change voice (model)…: ask first (it stops what is running), then the Setup step with the voice picker opens for that device, the current voice marked. Once the new voice is in,
// the old voice's own files are removed the same way Uninstall removes a voice (its clips and settings stay). Cancel at any step changes nothing.
// `pick`: the voice to have chosen in that step already (Quick Switch's picker, a voice not downloaded yet); nothing is downloaded until the person goes on from there.
function vcAskChange(k, pick) { vcMenu = ''; vcModal = { type: 'change', key: k, old: vcActiveModel(k), pick: pick || null }; vcModalDraw(); }
async function vcConfirmChange() {
  const m = vcModal; vcCloseModal(); if (!m) return;
  vcChange = { k: m.key, old: m.old }; delete vcNote[m.key]; vcOpenRow(m.key);
  if (m.pick && m.pick !== m.old) vcModelPick[m.key] = m.pick; else delete vcModelPick[m.key];
  vcRender();
  if (vcModelPick[m.key]) vcWantFit(m.key);
}
// Quick Switch picked a voice that is not downloaded: open the Voice tab and ask the Change voice (model) question for the device the voice runs on, that voice chosen.
let vcChangeWant = null;
function vcChangeTo(model) { vcChangeWant = model; showMainTab('voice'); if (vcOv) vcChangeAsk(); }
function vcChangeAsk() { const m = vcChangeWant; vcChangeWant = null; if (m && vcOv) vcAskChange(vcOv.location || 'this', m); }
function vcChangeCancel() { if (vcChange) delete vcModelPick[vcChange.k]; vcChange = null; vcRender(); }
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
function vcAskClear() { vcMenu = ''; vcModal = { type: 'clear' }; vcModalDraw(); }
async function vcConfirmUninstall() {
  const m = vcModal; vcCloseModal(); if (!m) return;
  delete vcNote[m.key];
  await vcDo(() => m.key === 'this' ? lmPost('/config/voice/uninstall', { model: m.model }) : lmPost('/config/voice/pc/uninstall', { id: m.key, model: m.model }), m.key);
}
async function vcConfirmClear() {
  vcCloseModal(); delete vcNote.this;
  await vcDo(async () => { const d = await lmPost('/config/voice/downloads/clear'); vcNote.this = 'Cleared ' + vcGb(d.freedBytes || 0) + ' GB of kept downloads.'; });
}
// ---- Standard or Streaming: the small switch on the Voice card's header (voice_streaming.py; the streaming door of voice_inworld.py) ----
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
let vcStrErr = '';
const VC_STR_RESTARTING = 'Restarting voice · Restarting the voice service.';          // a plain status (Quick Test shows its lead-in in bold)
const VC_STR_STARTING = 'Starting voice · Starting service.';          // (a plain start: no change of choice behind it)
// Why streaming can't work now, in Quick Test's words under Play again: `why` from voice_streaming.why_not, or `restarting`.
function vcStrWhy(why, label) {
  return why === 'voice' ? 'Works with Breeze and Fish Audio only · Voice is `' + label + '`. Choose **Breeze** or **Fish Audio** to stream.'
    : why === 'old' ? "Courier can't stream · Update Courier to use this."
    : why === 'offline' || why === 'elsewhere' ? "Can't check streaming · PC not answering. Check that it's on."
    : why === 'restarting' ? VC_STR_RESTARTING : '';
}
// The switch's hovers (design/mockup-voice-streaming-switch.html): what each choice is, and on a greyed Streaming why it can't be chosen.
const VC_SW_STANDARD = 'OpenAI-Compatible voice engine in SkyrimNet. Plays each line once finished. Change in SkyrimNet.';
const VC_SW_STREAMING = 'Inworld voice engine in SkyrimNet. Starts speaking while generating. Change in SkyrimNet.';
const VC_SW_NO_VOICE = 'Breeze and Fish Audio only · Choose **Breeze** or **Fish Audio** below to stream.';
const VC_SW_OLD = 'Courier too old · Update it to stream.';
const VC_SW_AWAY = "Device not answering · Check that it's turned on.";
function vcSwReason(s) { return String(s).replace(/^[^·]*? · /, ''); }          // (the server's reason without its own lead-in)
// The status dot, the only message: one state at a time, the first that is true, the same for Standard and Streaming. [dot, the lead-in's colour, the lines of the hover]
function vcStrDot(c) {
  if (c.cloud) return vcStrCloudDot(c);
  if (c.state === 'failed') return ['off', 'bad', ["Voice crashed · Press **Start** below."]];
  if (c.state === 'stopped') return ['warn', '', ['Voice stopped · Press **Start** below.']];
  if (c.error && c.state !== 'switching') return ['warn', '', ['Restart failed · ' + vcSwReason(c.error).replace(/\.\s*$/, '') + '. Your previous choice is still in use.']];
  if (vcStrErr) return ['warn', '', ['Setting not saved · ' + vcSwReason(vcStrErr)]];
  if (c.words && c.words.length) return ['warn', '', c.words.map(v => "Clip words missing · Couldn't read words in `" + v + "`'s clip. Add a clear clip or type its words below.")];
  if (c.state === 'switching' || c.state === 'starting') return ['idle', 'plain', [c.state === 'switching' || c.restart ? VC_STR_RESTARTING : VC_STR_STARTING]];
  if (c.why === 'offline' || c.why === 'elsewhere') return ['idle', '', [VC_SW_AWAY]];          // (never "Ready" for a device that can't be asked)
  if (c.mismatch) return ['idle', '', [c.mismatch]];
  return ['on', 'plain', ['Ready']];
}
// Inworld's own cloud voice: nothing to start or restart, so only what Inworld itself reports.
function vcStrCloudDot(c) {
  if (c.error) return ['warn', '', ['Restart failed · ' + vcSwReason(c.error).replace(/\.\s*$/, '') + '. Your previous choice is still in use.']];
  if (vcStrErr) return ['warn', '', ['Setting not saved · ' + vcSwReason(vcStrErr)]];
  if (c.problem) return ['warn', '', [c.problem]];
  if (c.failedAgo !== null && c.failedAgo !== undefined) return ['warn', '', ['Last line failed · Last line failed ' + vcSttAgo(c.failedAgo) + '.']];
  if (c.full) return ['warn', '', [VC_IW_FULL]];
  if (c.mismatch) return ['idle', '', [c.mismatch]];
  return ['on', 'plain', ['Ready']];
}
// One line of a hover: the lead-in (amber, red or plain bold), then the details; the "·" between them is not drawn.
function vcTipLine(text, tone) {
  const at = text.indexOf(' · ');
  if (at < 0) return '<div>' + mpWarnRest(text) + '</div>';
  const lead = mpEsc(text.slice(0, at));
  return '<div>' + (tone === 'plain' ? '<b>' + lead + '</b>' : '<b class="mp-wl-lead' + (tone === 'bad' ? ' bad' : '') + '">' + lead + '</b>') + ' ' + mpWarnRest(text.slice(at + 3)) + '</div>';
}
// {tips: the hover bubbles (they sit under the header's description), controls: the dot and the switch}, or null when there is no choice to show.
function vcStrSwitch() {
  const c = vcOv && vcOv.streaming;
  if (!c || !c.visible) return null;
  const streaming = c.choice === 'streaming', busy = c.state === 'switching';
  const st = vcStrDot(c);
  const off = c.available ? '' : c.why === 'voice' ? VC_SW_NO_VOICE : c.why === 'old' ? VC_SW_OLD : VC_SW_AWAY;
  const tip = (id, html) => '<div class="vc-tip" role="tooltip" id="' + id + '">' + html + '</div>';
  // aria-disabled, not disabled: a greyed choice stays reachable with the keyboard, so its hover can be read (vcStrPick refuses it)
  const btn = (id, tipId, words, on, picked, locked, grey) => '<button type="button" id="' + id + '" class="' + [picked ? 'on' : '', grey ? 'vc-swoff' : ''].join(' ').trim() + '" aria-pressed="' + picked + '"' +
    (locked ? ' aria-disabled="true"' : '') + ' aria-describedby="' + tipId + '" onclick="vcStrPick(' + on + ')">' + words + '</button>';
  const said = st[2].map(t => mpWarnPlain(t).replace(' · ', '. ')).join(' ');
  return {
    tips: tip('vcTipDot', st[2].map(t => vcTipLine(t, st[1])).join('')) + tip('vcTipStd', vcTipLine(VC_SW_STANDARD)) + tip('vcTipStr', vcTipLine(off || VC_SW_STREAMING)),
    controls: '<div class="vc-swline"><span class="vc-swdot" id="vcSwDot" tabindex="0" role="img" aria-label="' + mpEsc(said) + '">' + vcDot(st[0]) + '</span>' +
      '<div class="st-seg">' + btn('vcSwStd', 'vcTipStd', 'Standard', false, !streaming, busy, busy) + btn('vcSwStr', 'vcTipStr', 'Streaming', true, streaming, busy || !c.available, busy || !c.available) + '</div></div>'
  };
}
async function vcStrPick(on) {
  const c = vcOv && vcOv.streaming;
  if (c && (c.state === 'switching' || (on && !c.available) || (c.choice === 'streaming') === on)) return;          // locked while it restarts, not possible here, or already chosen
  vcStrErr = '';
  try { const got = await lmPost('/config/voice/streaming', { on }); if (vcOv) vcOv.streaming = got; vcRender(); } catch (e) { vcStrErr = e.message; }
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
function vcSttToggle(k) { mpFoldSet('sttdev:' + k, !mpFoldOpen('sttdev:' + k, true)); vcRender(); }
function vcSttBlock(dev, use, s, tri) {
  const k = dev.k, q = jsq(k), i = dev.info || { rows: [] }, rows = i.rows || [];
  const installing = rows.find(r => r.job && r.job.state === 'running'), installed = rows.filter(r => r.installed);
  const failed = rows.find(r => r.job && r.job.state === 'error');
  let dot = 'idle', word = '', acts = '', extra = '', list = '', on = false, grey = false, used = '';
  const chosen = k === 'this' ? (s.here || {}).local : i.local;
  if (!dev.online) {
    grey = true; dot = use ? 'off' : 'idle'; word = 'Offline';
  } else if (!dev.hasStt) {
    const uc = typeof ucInline === 'function' ? ucInline(k, dev.name) : { text: '', btn: '' };
    grey = true; dot = 'warn'; word = vcWarn('Courier needs update · Needs a newer MultiProxy Courier.', { tag: 'span', device: k, nofix: !!uc.btn });
    if (uc.text) word += '<span class="dc-sm">' + uc.text + '</span>';
    acts = uc.btn || '';
  } else if (use) {
    const sel = used = i.running || chosen || vcSttRec(dev), st = i.running ? i.state : (installed.some(r => r.key === sel) ? 'stopped' : 'not_installed');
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
  // The device in use opens and closes like a Voice device, and starts open. Closed, its row says the engine and the state, and keeps an install and its problems on show.
  const open = use && list ? mpFoldOpen('sttdev:' + k, true) : null;
  if (open === false) {
    list = '';
    const row = rows.find(r => r.key === used);
    if (installing) {
      dot = 'warn'; word = 'Installing ' + esc(installing.name) + ', ' + (installing.job.percent || 0) + '%<div class="vc-bar"><i style="width:' + (installing.job.percent || 0) + '%"></i></div>';
      acts += '<button onclick="vcSttCancel(\'' + jsq(installing.key) + '\', \'' + q + '\')">Cancel</button>';
    } else if (row && row.installed) word = [esc(row.name), word].filter(Boolean).join(' · ');
  }
  if (failed && (!use || open === false)) extra += vcSttWarn(vcLead('Install failed', failed.job.error));
  return '<div class="dc-blk' + (on ? ' dc-on' : '') + (open === null ? '' : ' dc-can" onclick="if (mpTriClick(event)) vcSttToggle(\'' + q + '\')') + '"><div class="dc-dev' + (grey ? ' dc-grey' : '') + (on ? ' dc-on' : '') + '" id="vcSttRow-' + esc(String(k).replace(/[^A-Za-z0-9_-]/g, '_')) + '"><div class="dc-nm" title="' + esc(dev.name + (dev.sub ? ' · ' + dev.sub : '')) + '">' + (tri ? mpTri(open, dev.name, 'vcSttToggle(\'' + q + '\')') : '') + vcDot(dot) + '<b>' + esc(dev.name) + '</b>' +
    (dev.sub ? '<span class="dc-sm">· ' + esc(dev.sub) + '</span>' : '') + '</div><div class="dc-state">' + word + '</div><div class="dc-act">' + acts + '</div>' + (extra ? '<div class="dc-extra">' + extra + '</div>' : '') + '</div>' + list + '</div>';
}
function vcSttOpenList(k) { vcSttOpen[k] = true; delete vcSttPicked[k]; vcRender(); }
function vcSttCloseList(k) { delete vcSttOpen[k]; delete vcSttPicked[k]; vcRender(); }
function vcSttChoose(k, key) { vcSttPicked[k] = key; vcRender(); }
// ---- Inworld's cloud voice (voice_inworld_cloud.py): picked in Quick Switch or Routing; here only the status dot's words and the yes to sending voices ----
const VC_IW_FULL = 'Inworld voice copies are full · New NPCs speak in a stock voice.';          // (voice_inworld_cloud.COPIES_FULL)
function vcIwConfirm() { const m = vcModal; vcCloseModal(); if (m && m.then) m.then(); }          // (`then`: whoever asked, Quick Switch or Routing, carries on)
// Someone who said yes to the older words and has Inworld as a backup is asked once more (Voice tab and Routing). Cancel is remembered; nothing else changes.
let vcIwAheadShown = false;
function vcIwAskAhead(ask) {
  if (!ask || vcIwAheadShown || vcModal) return;
  vcIwAheadShown = true;
  setTimeout(() => {
    if (vcModal) { vcIwAheadShown = false; return; }
    vcModal = { type: 'iw', then: () => vcIwAheadAnswer({ confirm: true, words: 2 }), no: () => vcIwAheadAnswer({ aheadAsked: true }) };
    vcModalDraw();
  }, 0);
}
async function vcIwAheadAnswer(body) { try { await lmPost('/config/voice/inworld', body); } catch (e) {} }
function vcIwCancel() { const m = vcModal; vcCloseModal(); if (m && m.no) m.no(); }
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
    '<div class="vc-stt" id="vcSttEngines">' + order.map(d => vcSttBlock(d, d === use, s, !!(use && use.online && use.hasStt))).join('') + '</div>' +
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
  if (document.body && box.parentNode && box.parentNode !== document.body) document.body.appendChild(box);          // shown over any tab, not only the Voice tab
  const m = vcModal;
  if (!m) { box.style.display = 'none'; box.innerHTML = ''; return; }
  if (box.toggleAttribute) box.toggleAttribute('data-stay', vcStays());
  let h;
  if (m.type === 'stt') {
    h = '<div class="vc-dialog" role="dialog" aria-modal="true" tabindex="-1" id="vcDialog"><h3>Turn on speech to text?</h3>' +
      (m.who === 'inworld' ? '<p>Your voice recordings will be sent to Inworld to be turned into text. Inworld\'s terms apply. Turn this on?</p>' : '<p>Your voice recordings will be sent to xAI to be turned into text. xAI\'s terms apply. Turn this on?</p>') +
      '<div class="vc-ft"><button class="ghost" onclick="vcCloseModal()">Cancel</button><button class="primary" onclick="vcSttConfirm(\'' + (m.who === 'inworld' ? 'inworld' : 'xai') + '\')">Turn on</button></div></div>';
  } else if (m.type === 'iw') {
    h = '<div class="vc-dialog" role="dialog" aria-modal="true" tabindex="-1" id="vcDialog"><h3>Allow Inworld to generate NPC voices?</h3>' +
      '<p>Unlike local voices, Inworld runs in the cloud. Voice samples are sent to Inworld\'s servers to clone them, some before a line is needed, along with any line Inworld speaks. Inworld\'s terms apply.</p>' +
      '<div class="vc-ft"><button class="ghost" onclick="vcIwCancel()">Cancel</button><button class="primary" onclick="vcIwConfirm()">Continue</button></div></div>';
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
document.addEventListener('keydown', e => { if (e.key === 'Escape' && vcModal && !vcStays()) vcCloseModal(); });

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
function vcSetupOn(id) { vcPick = id; showMainTab('voice'); if (vcOv) vcRender(); }          // (that device's row opens)

function vcFromHash() { if (location.hash === '#voice') showMainTab('voice'); }
window.addEventListener('hashchange', vcFromHash);
window.addEventListener('load', vcFromHash);
"""
