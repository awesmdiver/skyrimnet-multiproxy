"""The Overview tab (2026-10-05), built to design/overview-page-mockup.html as approved: the first thing you see, one look at every machine, model and service.

Everything on the page comes from `GET /stats/overview` (overview.py builds it from what MultiProxy really measures; a figure that cannot be measured is simply not
in it, and this file draws only what is there). The page is five short parts: a row of number tiles, Machines, Models and services, Needs a look (hidden when nothing is
wrong). Above them all sits the Setup box, only while setup is unfinished. Status is a dot and one or two words, nothing else: no icons, pills or coloured boxes.

Live, quietly: the numbers refresh every 5 s while this tab is the one on screen. A refresh that fails keeps the last numbers and shows nothing new; a refresh is skipped
while text is selected in the page or a control in it has focus. Rows keep their width (tabular numbers) so nothing jumps. The strings are plain on purpose.
Everything that came from the server goes through esc() (defined by the Local models card's script, on the same page).
"""

import json

import fix_it
import jump_ui
import quick_switch_ui
import quick_switch_presets_ui
import welcome_ui

TAB_HTML = """<div class="tab active" id="tabOverview" onclick="showMainTab('overview')">Overview</div>"""

PANE_HTML = """
  <div id="paneOverview">
    """ + jump_ui.row("ovJump") + """
    <div id="ovBody"><div class="lm-muted">Reading your setup…</div></div>
    <div class="ov-pop ov-uppop" id="ovUpPop" role="dialog" aria-labelledby="ovUpTitle" hidden onclick="event.stopPropagation()"></div>
  </div>
"""

CSS = r"""
  /* Overview (2026-10-05) -- ov-* classes */
  .ov-tiles { display:flex; flex-wrap:wrap; gap:8px; margin:0 0 6px }
  .ov-tile { background:var(--panel); border:1px solid var(--line); border-radius:8px; padding:7px 12px; min-width:96px }
  .ov-tile .n { font-size:1.1rem; font-weight:600; line-height:1.2; font-variant-numeric:tabular-nums }
  .ov-tile .l { color:var(--muted); font-size:0.78rem }
  .ov-tiles.q { margin:0 0 6px }
  .ov-tile .n.ov-n-warn { color:var(--warn-text) }          /* (not `warn` / `bad`: the page's own .warn and .bad fill a box with a colour) */
  .ov-tile .n.ov-n-bad { color:var(--err-text) }
  .ov-tiles.q .ov-tile .l { white-space:nowrap; overflow:hidden; text-overflow:ellipsis }
  .ov-sub { color:var(--muted); font-size:0.82rem; font-weight:600; margin:14px 2px 6px }
  .ov-h { font-size:0.82rem; margin:26px 0 10px; color:var(--muted); font-weight:600; letter-spacing:0.04em; text-transform:uppercase }
  .ov-table { width:100%; border-collapse:collapse; background:var(--panel); border:1px solid var(--line); border-radius:10px; overflow:hidden; font-size:0.88rem }
  .ov-table th { text-align:left; color:var(--muted); font-weight:500; font-size:0.76rem; padding:9px 14px; border-bottom:1px solid var(--line) }
  .ov-table td { padding:11px 14px; border-bottom:1px solid var(--line) }
  .ov-table tr:last-child td { border-bottom:0 }
  .ov-table .num { text-align:right; font-variant-numeric:tabular-nums; white-space:nowrap }
  .ov-table .mid { text-align:center; font-variant-numeric:tabular-nums; white-space:nowrap }
  .ov-table .soft { color:var(--muted) }
  .ov-machead .ov-h { margin:26px 0 10px }
  /* Two tables that never move (2026-11-23): fixed layout, a fixed width for every column that carries a status, a button or a figure, and one reserved action cell, so a device answering, updating or going quiet changes nothing around it */
  .ov-scroll { overflow-x:auto }
  .ov-grid { table-layout:fixed }
  .ov-grid td.ov-clip, .ov-grid td.ov-st, .ov-grid td.mid, .ov-grid td.num { overflow:hidden; text-overflow:ellipsis; white-space:nowrap }
  .ov-machtable { min-width:57rem }
  .ov-machtable col.c-mach { width:12rem } .ov-machtable col.c-mst { width:12.5rem } .ov-machtable col.c-cpu { width:6rem } .ov-machtable col.c-ram { width:8.5rem } .ov-machtable col.c-mem { width:9rem }          /* (2026-12-05: the figures are two lines, bar over figure, so these three are narrower and Running here gets the room) */
  .ov-machtable col.c-temp { width:6rem } .ov-machtable col.c-uc { width:22rem }          /* (Machine 12rem: "This device" and a name pill like "Area-51" whole, 2026-12-04; the room came from Status, Memory and GPU temp, which keep their longest figure) */
  /* CPU, Memory and GPU temp (2026-12-04, design/mockup-overview-card-look.html, the last revision): fixed columns like VRAM in use, so nothing moves when a device answers, updates
     or goes quiet. When the card is too narrow for all of them (the card's own width, not the window's: Settings > Appearance > page width counts too), CPU and Memory fold into one
     muted line under the status; VRAM in use and GPU temp stay columns. Every row keeps the fold line's room, so the rows stay one height. */
  .ov-machscroll { container-type:inline-size; container-name:ovmach }
  .ov-machtable td.ov-mst { padding-right:22px }          /* a little room between the status and the columns after it */
  .ov-mfold { display:none; font-size:0.8rem; color:var(--muted); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; min-height:1.2em; margin-top:2px }
  @container ovmach (max-width:89.5rem) {
    .ov-machtable { min-width:61.5rem }
    .ov-machtable col.c-mach { width:12rem } .ov-machtable col.c-mst { width:13.5rem } .ov-machtable col.c-temp { width:6rem }          /* (the status cell carries the CPU and Memory line: "CPU 38% · Memory 30 of 64 GB" still fits) */
    .ov-machtable col.c-cpu, .ov-machtable col.c-ram { width:0 }          /* (zero wide, not removed: an updating device's Status cell spans the same five columns in both layouts) */
    .ov-machtable .ov-cpu, .ov-machtable .ov-ram { padding:0; border-left:0; border-right:0; overflow:hidden; visibility:hidden; white-space:nowrap; font-size:0 }
    .ov-machtable col.c-uc { width:15rem }          /* (the update line's note is cut with an ellipsis sooner, so Running here keeps 6rem) */
    .ov-mfold { display:block }
  }
  .ov-machtable td.ov-mcell { overflow:hidden }          /* the Machine cell (2026-12-04): "This device" is never cut and its name pill shows whole at the normal page width; a very long pill or device name ends in "…" (the whole name on hover) */
  .ov-mname { display:flex; align-items:center; min-width:0; white-space:nowrap }
  .ov-mname b { flex:0 1 auto; min-width:0; overflow:hidden; text-overflow:ellipsis }
  .ov-mname b:not(:last-child) { flex:none }          /* (a name with a pill is "This device": the pill gives way, the name never does) */
  .ov-mname .sk-tag { flex:0 1 auto; min-width:0; overflow:hidden; text-overflow:ellipsis }
  .ov-machtable td.ov-mst { overflow:hidden }          /* a device's Status cell: one line that never grows */
  .ov-mstline { display:flex; align-items:center; min-width:0; white-space:nowrap }
  .ov-mstline .ov-dot, .ov-mstline .ov-mword { flex:none }          /* the status word stays whole; what follows it (the Updating Courier note) is cut first */
  .ov-mstline .ov-mupd { flex:0 1 auto; min-width:0; overflow:hidden; text-overflow:ellipsis; margin-left:0.35em }          /* "· voice and decisions restart after": on the Updating Courier line, cut with an ellipsis (the hover has it all) */
  .ov-machtable td.ov-ucc { width:auto }
  .ov-ucslot { min-height:2.1rem; display:flex; align-items:center; justify-content:flex-end }
  .ov-ucslot .uc-line { width:100%; flex-wrap:nowrap; justify-content:flex-end; min-width:0 }
  .ov-ucslot .uc-line .uc-note { min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap }
  /* The name takes what the other columns leave; the row buttons' column fits a result, Test, Restart, Shut down and the status icon, so they stay on the card and end in one line on the right */
  .ov-modtable { min-width:66rem }
  .ov-modtable col.c-purp { width:5.25rem } .ov-modtable col.c-loc { width:6.75rem } .ov-modtable col.c-stat { width:9rem }          /* ("Updating Courier" whole at every width; the room comes from Name) */
  .ov-modtable col.c-n { width:4.625rem } .ov-modtable col.c-bu { width:5.625rem } .ov-modtable col.c-last { width:5.25rem } .ov-modtable col.c-go { width:24.25rem }
  /* Full page width on a wide window leaves Name far more than it needs, so Status takes the longer words: first every one without brackets ("SkyrimNet decisions active"), then
     the longest, with its brackets. The width depends on the window only, never on what a row says, so nothing moves when a status changes (2026-12-09). */
  @media (width >= 1280px) { html[data-width="full"] .ov-modtable col.c-stat { width:12.25rem } }
  @media (width >= 1440px) { html[data-width="full"] .ov-modtable col.c-stat { width:19rem } }
  .ov-table.ov-modtable td, .ov-table.ov-modtable th { padding-left:6px; padding-right:6px }
  .ov-table.ov-modtable .ov-actsep { margin:0 6px }
  .ov-table.ov-modtable td.ov-act button:not(.ov-statbtn) { padding-left:9px; padding-right:9px }
  /* A row's result sits on the buttons' line, to their left (2026-12-09). Its room is always there and it takes only what the buttons leave (contain: its words never size anything), so nothing moves and no row grows. */
  .ov-actrow { display:flex; align-items:center; gap:8px }
  .ov-resslot { flex:1 1 0; min-width:6.5rem; contain:inline-size; display:flex; justify-content:flex-end; overflow:hidden; white-space:nowrap }
  .ov-table .ov-resslot .ov-msg { max-inline-size:100%; margin:0 }
  .ov-btns { flex:none }
  .ov-grid td.ov-wrap { overflow-wrap:anywhere } .ov-grid td.ov-nw { overflow:hidden; text-overflow:ellipsis; white-space:nowrap }
  .ov-table tr.ov-uc { display:none }          /* narrow screens only (below): the update line under its device */
  .ov-table tr.ov-uc td { padding:0 14px 10px }
  .ov-table tr.ov-uc .ov-ucslot { justify-content:flex-start }          /* (5.1: the row spans the whole scrolling table, so at its right end the button was out of view) */
  .ov-table tr.ov-uc .uc-line, .ov-table td.ov-ucc .uc-line { padding:0 }
  .ov-table td.ov-ucc { text-align:right; width:1%; white-space:nowrap }          /* the update line and button end the device's own row */
  .ov-table td.ov-ucc .uc-line { flex-wrap:nowrap; justify-content:flex-end }
  .ov-table td.ov-ucc .uc-line .lm-bar { flex:0 0 140px; min-width:0 }          /* the bar keeps one line, so the row does not grow while an update runs */
  .ov-table td.ov-ucc .uc-fail { white-space:normal; text-align:left }
  @media (max-width:760px) {
    .ov-table .ov-ucc, .ov-machtable col.c-uc { display:none }
    .ov-table tr.ov-uc { display:table-row }
  }
  .ov-table tr.ov-go { cursor:pointer }
  .ov-table tr.ov-go:hover td { background:color-mix(in srgb, var(--text) 5%, var(--panel)) }
  .ov-table tr.ov-group td { background:color-mix(in srgb, var(--text) 4%, var(--panel)); color:var(--soft); font-size:0.76rem; letter-spacing:0.04em; text-transform:uppercase; padding:7px 14px }
  .ov-dot { display:inline-block; width:9px; height:9px; border-radius:50%; margin-right:7px; background:var(--ok) }
  .ov-dot.warn { background:var(--warn); animation:ov-issue 2.4s ease-in-out infinite }
  .ov-dot.bad { background:var(--err); animation:ov-issue 2.4s ease-in-out infinite }
  .ov-dot.off { background:var(--muted) }
  @keyframes ov-issue { 0%,100% { opacity:1 } 50% { opacity:0.45 } }
  @media (prefers-reduced-motion:reduce) { .ov-dot.warn, .ov-dot.bad { animation:none } }
  .ov-idle { margin:10px 0 0 }
  .ov-idle summary { cursor:pointer; color:var(--muted); font-size:0.85rem; padding:6px 2px; list-style:none }
  .ov-idle summary::-webkit-details-marker { display:none }
  .ov-idle summary::before { content:''; display:inline-block; width:6px; height:6px; margin:0 9px 2px 3px; border-right:2px solid var(--muted); border-bottom:2px solid var(--muted); transform:rotate(-45deg); transition:transform 0.15s }
  .ov-idle[open] summary::before { transform:rotate(45deg) }
  .ov-idle .ov-table { margin-top:6px }
  .ov-table td.ov-act { text-align:right; white-space:nowrap }
  .ov-table td.ov-act button { font-size:0.78rem; padding:3px 12px }
  /* The row's Status icon (a pulse line): always the last control, quiet until hovered or focused, with a clear gap before the buttons that act so a quick click can never land on Shut down */
  .ov-actsep { display:inline-block; width:1px; height:16px; margin:0 14px; background:var(--line); vertical-align:middle }
  .ov-table td.ov-act button.ov-statbtn, .sk-table td.sk-act button.ov-statbtn { all:unset; box-sizing:border-box; display:inline-flex; align-items:center; justify-content:center; cursor:pointer; vertical-align:middle; padding:4px 7px; border-radius:6px; color:color-mix(in srgb, var(--text) 52%, var(--bg)) }
  .ov-table td.ov-act button.ov-statbtn:hover, .ov-table td.ov-act button.ov-statbtn:focus-visible, .sk-table td.sk-act button.ov-statbtn:hover, .sk-table td.sk-act button.ov-statbtn:focus-visible { color:var(--text); background:color-mix(in srgb, var(--accent) 14%, transparent) }
  .ov-table td.ov-act button.ov-statbtn:focus-visible, .sk-table td.sk-act button.ov-statbtn:focus-visible { outline:2px solid var(--accent); outline-offset:1px }
  .ov-pass { color:var(--ok-text); font-size:0.78rem; margin-top:3px }
  .ov-fail { color:var(--err-text); font-size:0.78rem; margin-top:3px }
  .ov-table td.ov-st { white-space:nowrap }
  /* Models and services: fixed columns whose widths never depend on what is in them; only Name and Result take the rest. */
  .ov-table.ov-fixed { table-layout:fixed; min-width:60rem }
  .ov-fixed col.c-does { width:10rem } .ov-fixed col.c-where { width:11rem } .ov-fixed col.c-st { width:9rem } .ov-fixed col.c-speed { width:7.5rem }
  .ov-fixed col.c-dec { width:12rem } .ov-fixed col.c-req { width:7.5rem } .ov-fixed col.c-avg { width:7.5rem } .ov-fixed col.c-res { width:17rem } .ov-fixed col.c-act { width:15rem }
  .ov-fixed th { height:3rem; vertical-align:bottom; line-height:1.25; white-space:normal; overflow:hidden }
  .ov-fixed td.ov-res, .ov-fixed th.ov-res { padding-left:1rem }
  .ov-fixed td { overflow:hidden; text-overflow:ellipsis }
  .ov-fixed td.ov-res { white-space:nowrap }
  .ov-fixed td.ov-res .ov-msg { display:block; max-inline-size:none; margin:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap }
  .ov-table .ov-msg { display:inline-block; vertical-align:bottom; max-inline-size:22rem; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; margin:0 0 0 10px }
  .ov-step { display:block; margin:0 0 2px } .ov-step .n { color:var(--muted); font-size:0.78rem; margin-right:6px } .ov-step .soft { color:var(--muted) }
  .ov-jobs td { vertical-align:top }
  .ov-warnline { margin:12px 2px 0; font-size:0.88rem }
  .ov-dec { display:flex; justify-content:space-between; gap:10px; white-space:nowrap } .ov-dec span:first-child { color:var(--muted); overflow:hidden; text-overflow:ellipsis; min-width:0 } .ov-dec span:last-child { font-variant-numeric:tabular-nums; flex:none }
  /* The dot colours, always on show beside the window switch: the tables' own .ov-dot, held still here (a pulse means something is wrong) */
  .ov-legend { color:var(--muted); font-size:0.82rem; margin:0 0 0 auto; display:flex; flex-wrap:wrap; gap:4px 16px }
  .ov-legend > span { white-space:nowrap }
  .ov-legend .ov-dot { margin-right:5px; animation:none }
  .ov-look { margin:4px 2px 0; font-size:0.95rem }
  .ov-look > div { padding:5px 0; cursor:pointer }
  .ov-look .soft { color:var(--muted) }
  .ov-look .ov-lookline { display:flex; align-items:baseline; column-gap:8px; min-width:0 }          /* the name, then its warning line (mpWarn), cut with an ellipsis: the line keeps one row */
  .ov-look .ov-lookline > .mp-wl { flex:0 1 auto; min-width:0 }
  .ov-chk td:first-child { max-width:0; width:100% }          /* a long warning line ends in an ellipsis (every word on hover) and its button stays in view */
  .ov-chkd .mp-wl-v { font-family:Consolas, monospace; font-size:0.85em; padding:0 6px; border-radius:4px; background:var(--bg); border:1px solid var(--line); color:var(--text) }
  .ov-setup { margin:0 0 14px; background:var(--panel); border:1px solid var(--line); border-radius:10px; padding:14px 18px; display:flex; justify-content:space-between; align-items:center; gap:16px; flex-wrap:wrap }
  .ov-setup .soft { color:var(--muted) }
  .ov-check { display:flex; align-items:center; gap:14px; flex-wrap:wrap; margin:0 0 14px; font-size:0.9rem }
  .ov-check + .ov-table { margin:-4px 0 14px }
  .ov-fix { margin:8px 0 4px }          /* (the look is steps_ui.py's: mp-card, amber for a warning, red for a failure) */
  .ov-top { display:flex; align-items:baseline; flex-wrap:wrap; gap:8px 16px; min-height:1.5em; margin:0 0 14px; font-size:0.9rem }
  .ov-top .ov-sn { flex:1 1 auto; min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; cursor:pointer }
  .ov-top .ov-ck { flex:0 0 auto }
  /* the SkyrimNet row's first line: the status and the preset flag, each cut with an ellipsis, then Check everything and its answer slot */
  .ov-top .ov-snwrap { flex:1 1 0; min-width:12rem;          /* (basis 0: a long status is cut, never pushes Check everything onto a second line) */ display:flex; align-items:center; column-gap:16px }
  .ov-top .ov-snwrap .ov-sn { flex:0 1 auto }
  /* its second line, only while a warning shows (the Skyrim mod's, skyrim_mod_check.py, with Open; the voice-way one under it): the full sentence, wrapping, never cut (2026-12-04) */
  .ov-top .ov-warns { flex:1 0 100%; display:flex; flex-direction:column; gap:4px; min-width:0 }
  .ov-top .ov-wline { line-height:1.5 }          /* (one line each, mpWarn: the lead-in, then the details cut with an ellipsis, the full words on hover; 2026-12-04) */
  .ov-top .ov-wline.ov-vm { cursor:pointer }
  /* The answer of Check everything: a reserved slot just left of the button, so the check appearing or fading moves nothing (2026-11-23). */
  .ov-okslot { flex:0 0 12rem; min-width:0; display:flex; justify-content:flex-end; align-items:center; align-self:center; white-space:nowrap; height:1.6rem }
  .ov-top .ov-ck { min-width:9.5rem }          /* (the button keeps its width whatever it says, so the slot beside it never shifts) */
  /* Check everything's hover (fix_it.HOVER): the page's tooltip look, below the button on hover and keyboard focus, laid over the page so nothing moves */
  .ov-hint { position:relative; display:inline-flex; flex:0 0 auto }
  .ov-tip { display:none; position:absolute; right:0; top:100%; margin-top:6px; z-index:20; width:max-content; max-width:min(330px, 80vw); text-align:left; pointer-events:none; padding:8px 12px; border-radius:6px; background:var(--panel); border:1px solid var(--line2, var(--line)); color:var(--text); font-size:0.8rem; line-height:1.45; box-shadow:0 6px 18px rgba(0,0,0,0.35) }
  .ov-hint:hover .ov-tip, .ov-hint:has(:focus-visible) .ov-tip { display:block }
  .ov-tip b { display:block; margin-bottom:5px; font-weight:600 }
  .ov-tip ul { margin:0; padding-left:16px; display:flex; flex-direction:column; gap:3px; color:var(--muted) }
  .ov-tip li { margin:0 }
  .ov-okmark { display:inline-flex; align-items:center; gap:6px; color:var(--ok-text); transition:opacity 0.4s ease }
  .ov-okmark.gone { opacity:0 }
  .ov-okmark.fresh { animation:ov-okin 0.3s ease }
  .ov-okmark svg { width:16px; height:16px; flex:none }
  @keyframes ov-okin { from { opacity:0 } to { opacity:1 } }
  @media (prefers-reduced-motion:reduce) { .ov-okmark { transition:none } .ov-okmark.fresh { animation:none } }
  @media (width <= 760px) { .ov-okslot { flex:1 1 100%; justify-content:flex-start } }
  @media (width <= 760px) { .ov-hint:hover::after, .ov-hint:has(:focus-visible)::after { left:0; right:auto } }          /* (there the button starts its own line, at the left) */
  .ov-top .ov-sp { flex:0 0 auto; margin-left:auto; white-space:nowrap }
  @media (max-width:760px) { .ov-table { display:block; overflow-x:auto } }

  .ov-titlerow { display:flex; align-items:center; flex-wrap:wrap; gap:8px 16px; margin:0 0 8px }
  .ov-title { font-size:1.25rem; font-weight:600; margin:0 }
  .ov-switch { display:flex; gap:6px }
  .ov-switch button.ov-on { border-color:var(--accent); font-weight:600 }
  .ov-switch button.ov-on:hover, .ov-switch button.ghost:hover { background:transparent }
  @media (width <= 1000px) { .ov-titlerow .ov-legend { order:3; flex:1 1 100%; margin:0 } .ov-titlerow .ov-switch { margin-left:auto } }
  .ov-fl { color:var(--muted); font-size:0.82rem; display:inline-flex; align-items:center; gap:6px }
  .ov-table td.ov-wrap { white-space:normal; overflow-wrap:anywhere }
  .ov-table td.ov-nw { white-space:nowrap }
  .ov-more { margin:8px 2px 0; font-size:0.85rem }
  .ov-tile.ov-tilelink { cursor:pointer }
  .ov-tile.ov-tilelink:hover { border-color:var(--accent) }
  button.ov-tilebtn { font:inherit; color:inherit; text-align:left; cursor:pointer; background:var(--panel) }
  button.ov-tilebtn:hover { background:color-mix(in srgb, var(--accent) 8%, var(--panel)) }
  button.ov-tilebtn:focus-visible { outline:2px solid var(--accent); outline-offset:2px }
  .ov-tile.ov-tilelink:focus-visible { outline:2px solid var(--accent); outline-offset:2px }
  .ov-stwrap { display:inline-block; position:relative }
  .ov-stbtn { all:unset; cursor:pointer; text-decoration:underline dotted var(--muted); text-underline-offset:3px; border-radius:4px; padding:0 2px; margin:0 -2px }
  .ov-stbtn:focus-visible { outline:2px solid var(--accent); outline-offset:2px }
  .ov-stbtn:hover { background:none }          /* (the page's own button:hover fill outranks the all:unset above: it showed as an accent box behind the words) */
  .ov-pop { position:fixed; z-index:60; inline-size:min(24rem, calc(100vw - 16px)); box-sizing:border-box; background:var(--panel); color:var(--text); border:1px solid var(--line); border-inline-start:3px solid var(--accent); border-radius:10px; padding:10px 14px 12px; box-shadow:0 8px 24px rgba(0,0,0,0.28); font-size:0.88rem; white-space:normal; text-align:start }
  .ov-pop[hidden] { display:none }
  .ov-pophead { display:flex; align-items:center; gap:8px; margin:0 0 6px }
  /* One update button per machine (5.1, design/mockup-updates-available-button.html Revision 2): the row's button, and its pop-up's lines. Every line keeps one height and its
     right end one width, so the pop-up never changes size while an update runs, ends or fails. */
  button.ov-upbtn { white-space:nowrap }
  .ov-uppop { inline-size:min(25rem, calc(100vw - 16px)) }
  .ov-upitem { display:flex; align-items:center; gap:10px; padding:8px 0; border-top:1px solid var(--line); min-height:3.3rem; box-sizing:border-box }
  .ov-upt { flex:1 1 auto; min-width:0 }
  .ov-upt b { display:block; overflow:hidden; text-overflow:ellipsis; white-space:nowrap }
  .ov-upv { display:block; color:var(--muted); font-size:0.82rem; overflow:hidden; text-overflow:ellipsis; white-space:nowrap }
  .ov-upv.mp-wl { display:flex }
  .ov-upact { flex:0 0 7.5rem; display:flex; justify-content:flex-end; align-items:center }
  .ov-upact .lm-bar { width:100%; margin:0 }
  .ov-updone { color:var(--ok); font-weight:600; white-space:nowrap }
  .ov-upall { display:flex; justify-content:flex-end; padding:8px 0 0; border-top:1px solid var(--line) } .ov-pophead b { flex:1 1 auto; min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap }
  .ov-iss { display:flex; align-items:flex-start; gap:8px; margin:6px 0 }
  .ov-iss .ov-isst { flex:1 1 auto; min-width:0 }
  .ov-cnt { flex:0 0 auto; color:var(--muted); border:1px solid var(--line); border-radius:999px; padding:0 8px; font-size:0.78rem; line-height:1.5 }
  .ov-popact { display:flex; justify-content:space-between; gap:8px; margin:10px 0 0 }
  .ov-popact.ov-popend { justify-content:flex-end }
  /* A failed service with no backup says it once, in its heading: the name (cut with an ellipsis), the count, "no backup" */
  .ov-pophead.ov-onehead b { flex:0 1 auto }
  .ov-pophead.ov-onehead .ov-nobak { flex:0 0 auto; white-space:nowrap }
  .ov-pophead.ov-onehead .mp-x { margin-left:auto }
  /* The card look (2026-11-24, design/mockup-overview-card-look.html): the Speeds card, header, count and tag styles (sk-*) and lc-* are reused; only what is new is here */
  .sk-card .ov-table { border:0; border-radius:0; background:transparent }
  .sk-card .ov-table th { background:color-mix(in srgb, var(--text) 4%, var(--panel)); text-transform:uppercase; letter-spacing:0.05em; font-size:0.71rem; font-weight:600 }
  .sk-card .ov-scroll { overflow-x:auto }
  .ov-top { background:color-mix(in srgb, var(--text) 4%, var(--panel)); border:1px solid var(--line); border-radius:10px; padding:8px 14px; align-items:center }
  .ov-tiles.q { display:grid; grid-template-columns:repeat(4, minmax(0, 1fr)); gap:10px; margin:0 0 14px }
  .ov-tiles.q.ten { grid-template-columns:repeat(5, minmax(0, 1fr)) }          /* the Overview's ten tiles: five and five */
  .ov-tiles.q .ov-tile .n { white-space:nowrap; overflow:hidden; text-overflow:ellipsis }          /* (a long name ends in "…", the whole name on hover) */
  .ov-tiles.q .ov-tile { min-width:0; padding:10px 14px }
  .ov-tiles.q .ov-tile .n { font-size:1.35rem }
  @media (width <= 780px) { .ov-tiles.q, .ov-tiles.q.ten { grid-template-columns:repeat(2, minmax(0, 1fr)) } }
  .ov-tile .n.ov-n-amber { color:var(--warn-text, var(--warn)) }
  .ov-table tr.ov-go td.ov-clip b { font-weight:700 }
  .ov-chev { color:var(--muted); margin-left:10px; flex:none }
  .ov-ucwrap { display:flex; align-items:center; justify-content:flex-end }
  .ov-ucwrap .ov-ucslot { flex:1 1 auto; min-width:0 }
  .ov-membar { display:inline-block; width:56px; height:6px; border-radius:3px; background:var(--line); vertical-align:middle; margin-left:8px; overflow:hidden }
  .ov-membar i { display:block; height:100%; background:var(--accent) }
  .ov-membar.ov-nobar { visibility:hidden }          /* a size with no live use ("32 GB"): the bar's room stays, so the figures line up from row to row */
  /* The Machines figures in two lines (2026-12-05): the bar above, the figure under it, right-aligned like the heading. Every device row is the same height (two lines), figures or not. */
  .ov-bar2 { display:inline-flex; flex-direction:column; align-items:flex-end; gap:5px; max-width:100%; vertical-align:middle }
  .ov-bar2 .ov-membar { margin-left:0 }
  .ov-bar2 .ov-bfig { max-width:100%; overflow:hidden; text-overflow:ellipsis }
  .ov-machtable tr.ov-go > td { height:3.4rem }
  .ov-modtable td.ov-one { white-space:nowrap; overflow:hidden; text-overflow:ellipsis }
  .ov-modtable td.num, .ov-modtable th.num { text-align:right; font-variant-numeric:tabular-nums }
  .ov-modtable .ov-zero { color:var(--muted) }          /* a quiet 0 or "-": the theme's grey, not a fade (a fade was 2.29:1 in Parchment) */
  .ov-modtable .ov-tag { color:var(--muted); margin-left:6px; font-size:0.82rem }          /* a bracket word kept only when two rows would otherwise read the same */
  .ov-cloud { vertical-align:-2px; margin-right:6px }
  /* Backups: one row a task. Task, then who answers first and who is next. */
  .ov-baktable { min-width:44rem }
  .ov-baktable col.c-task { width:16rem }
  .ov-baktable td { white-space:nowrap; overflow:hidden; text-overflow:ellipsis }
  .ov-baktable .ov-how { color:var(--muted); font-size:0.82rem; margin-left:8px }
  .ov-baktable .ov-plus { color:var(--muted); font-size:0.82rem; margin-left:8px }
  .ov-bakmore { margin:0; padding:9px 16px; border-top:1px solid var(--line) }
  .ov-nothing { padding:14px 16px; color:var(--muted) }
  .ov-table td.ov-act button { min-width:4.2rem }
  .ov-table td.ov-act button.ov-statbtn { min-width:0; width:30px; height:30px; padding:0; border:1px solid var(--line); border-radius:7px; vertical-align:middle }
  .ov-bakcard { margin-top:14px }
  /* SkyrimNet connection (2026-12-01, design/mockup-skyrimnet-address-check.html v4): the four addresses on a fixed grid (dot, name, address with its copy icon, where to paste it). The
     eyebrow is the new-task card's (.nt-eyebrow), the address the task-name warning's copy pill (steps_ui.py mpPill), the dot the tables' own .ov-dot. */
  .ov-urls { margin:0 0 14px; background:var(--panel); border:1px solid var(--line); border-radius:10px; overflow:hidden }
  .ov-urls-top { padding:13px 16px 12px; border-bottom:1px solid var(--line) }
  .ov-urls-eye { display:flex; justify-content:space-between; align-items:center; gap:4px 12px; flex-wrap:wrap; margin-bottom:4px }
  .ov-urls-eye .nt-eyebrow { margin:0 }
  .ov-urls-key { display:inline-flex; flex-wrap:wrap; align-items:center; gap:4px 12px; color:var(--muted); font-size:0.76rem }
  .ov-urls-key > span { white-space:nowrap }
  .ov-urls-key .ov-dot { margin-right:5px; animation:none }
  .ov-urls-h { margin:0; font-size:1rem; font-weight:600 }
  .ov-urls-sub { margin:4px 0 0; color:var(--muted); font-size:0.84rem; line-height:1.45 }
  .ov-urls-rows { padding:6px 16px 10px }
  .ov-urow { display:grid; grid-template-columns:12px 8.5rem minmax(0, 26rem) minmax(0, 1fr); column-gap:12px; row-gap:4px; align-items:center; padding:8px 0; border-top:1px solid var(--line) }
  .ov-urow:first-child { border-top:0 }
  .ov-urow .ov-dot { margin:0 }
  .ov-urow .ov-un { font-weight:700; min-width:0 }
  .ov-urow code.mp-cp { justify-self:start; min-width:0; font-size:0.82rem; overflow-wrap:anywhere }          /* (justify-self:start sizes it to fit its column, so a long address wraps inside it) */
  .ov-urow .ov-uw { color:var(--muted); font-size:0.84rem; min-width:0 }
  .ov-urow .ov-uw b { color:var(--text) }
  @media (width <= 1000px) { .ov-urow { grid-template-columns:12px 8.5rem minmax(0, 1fr) } .ov-urow .ov-uw { grid-column:2 / -1 } }          /* narrow: the where-words go under the address */
  @media (width <= 560px) { .ov-urow { grid-template-columns:12px minmax(0, 1fr) } .ov-urow code.mp-cp, .ov-urow .ov-uw { grid-column:2 / -1 } }
""" + quick_switch_ui.CSS + quick_switch_presets_ui.CSS + welcome_ui.CSS

JS = "const OV_CHECK_TIP = " + json.dumps("\n".join(fix_it.HOVER)) + ";\n" + r"""// ---------------- Overview ----------------
if (typeof jumpRegister === 'function') jumpRegister('ovJump', 'paneOverview', () => jumpIds(['ovMachines', 'ovModels']), {});
var ovTimer = null, ovBusy = false, ovJumps = [], ovHave = false;          // (var: an early tab opening from the address can never hit these before their line has run)
let ovFailState = {};
let ovTesting = false, ovTestMsg = {};                                              // Test: one at a time; the result shows in its row for a few seconds
let ovPending = {}, ovFail = {}, ovActs = [], ovLast = null;     // Start / Shut down: what is in progress, what failed
const OV_SECONDS = 5;

function ovDot(level) { return '<span class="ov-dot ' + esc(level) + '"></span>'; }
function ovCell(v, cls, tip) { return '<td' + (cls ? ' class="' + cls + '"' : '') + (v ? ' title="' + esc(tip || v) + '"' : '') + '>' + (v ? esc(v) : '<span class="soft">-</span>') + '</td>'; }   // a cell cut with an ellipsis shows its full text on hover
function ovJump(tab) { ovJumps.push(tab || { to: 'local' }); return ' class="ov-go" onclick="ovGo(' + (ovJumps.length - 1) + ')"'; }

// A row while its Start / Shut down is in progress shows the in-progress word (and no button) until the server's own state catches up (or two minutes pass).
function ovShape(r) {
  const p = ovPending[r.key];
  if (p) {
    const done = !p.hold && (p.want === 'run' ? r.state === 'running' : (r.state === 'stopped' || r.state === 'offline'));
    if (done || Date.now() > p.until) delete ovPending[r.key];
    else return Object.assign({}, r, { level: 'warn', word: p.word, action: null });
  }
  if (ovFail[r.key] && ovFailState[r.key] !== r.state) { delete ovFail[r.key]; delete ovFailState[r.key]; }       // a failure line stays until the service changes state or the next click
  return r;
}
function ovActCell(r) {
  if (!r.action && !r.test) return '';
  ovActs.push(r);
  const i = ovActs.length - 1;
  let h = '';
  if (r.test) h += '<button class="ghost"' + (ovTesting ? ' disabled' : '') + ' onclick="event.stopPropagation(); ovTest(' + i + ')">Test</button> ';          // (Start, Restart and Test are one plain button; Shut down is muted and red on hover)
  if (r.action && r.action.restart) h += '<button class="ghost" onclick="event.stopPropagation(); ovRestart(' + i + ')">' + esc(r.action.restart.label) + '</button> ';
  if (r.action) h += '<button class="ghost' + (r.action.kind === 'start' ? '' : ' lc-del') + '" onclick="event.stopPropagation(); ' + (r.action.kind === 'start' ? 'ovStart(' : 'ovStop(') + i + ')">' + esc(r.action.label) + '</button>';
  return h;
}
// A result or failure sits left of the row's buttons (.ov-resslot: one line, cut with an ellipsis, full text on hover), so no row ever grows and no column moves.
function ovMsg(m) {
  if (!m) return '';
  if (!m.ok) return mpWarn(m.text, { tag: 'span', err: true, cls: 'ov-msg ov-fail' });          // (a failure: the red lead-in, then the details; full words on hover)
  return '<span class="ov-msg ov-pass" title="' + esc(m.text) + '">' + esc(m.text) + '</span>';
}
// What that slot says: a failure or test result when there is one, else how many requests failed in the last hour (only when some did).
function ovStatusNote(r) {
  const m = ovFail[r.key] ? { ok: false, text: ovFail[r.key] } : ovTestMsg[r.key];
  if (m) return ovMsg(m);
  return r.failed ? '<span class="ov-msg soft" title="' + esc(r.failed + ' failed in the last hour') + '">' + esc(r.failed + ' failed') + '</span>' : '';
}
// Online providers that are ready but not used yet: one closed section (its state is remembered in this browser; a failed read just shows it closed).
function ovOpenGet(k) { try { return localStorage.getItem(k) === '1'; } catch (e) { return false; } }
function ovOpenSet(k, el) { try { localStorage.setItem(k, el.open ? '1' : '0'); } catch (e) {} }
function ovIdleOpen() { return ovOpenGet('ovIdleOpen'); }
function ovIdleToggle(el) { ovOpenSet('ovIdleOpen', el); }
function ovMoreToggle(el) { ovOpenSet('ovMoreOpen', el); }
// The numbered steps under a row (the NVIDIA driver one): one short line each, the first with the link to NVIDIA's own driver page.
function ovDriverSteps(x) {
  if (!x.steps || !x.steps.length) return '';
  return '<div onclick="event.stopPropagation()">' + mpCard(x.steps.map((s, i) => esc(s) + (i === 0 && x.link ? ' <a href="' + esc(x.link.url) + '" target="_blank" rel="noopener noreferrer">' + esc(x.link.label) + '</a>.' : '')), { variant: x.level === 'bad' ? 'bad' : 'warn', cls: 'ov-fix' }) + '</div>';
}
// Check everything: one button; it shows only what is wrong (the checks and their words come from the server, fix_it.py). The result stays across the page's quiet refreshes.
const OV_CHECK_WORDS = { button: 'Check everything', busy: 'Checking…', how: 'Show how', hide: 'Hide', updating: 'Updating…', failed: 'Something went wrong' };
let ovCheck = { busy: false, result: null, open: {}, acted: {}, err: {} };
let ovStatusShown = [];          // the warning lines the status box shows right now (ovSkyrimNet): Check everything's list leaves those out, said once (director, 2026-12-04)
function ovSteps(list) { return mpCard(list.map(s => esc(s).replace(/`([^`]*)`/g, '<code>$1</code>')), { variant: 'warn', cls: 'ov-fix' }); }
// The button sits on the SkyrimNet status line (ovSkyrimNet), just before the Speeds link; what the check found is drawn under that line by ovCheckBox.
// An all-clear is a green check with its words in a reserved slot just left of the button: it fades after OV_CHECK_OK_SECONDS, goes at once when the tab is left or another check starts, and never returns by itself.
const OV_CHECK_OK_SECONDS = 60, OV_CHECK_FADE_MS = 400;
const OV_CHECK_ICON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><polyline points="20 6 9 17 4 12"/></svg>';
let ovOkTimer = null;
function ovOkSlot(warned) {
  const c = ovCheck, res = c.result;
  if (warned && c.okAt) ovOkClear();          // a warning on the status box: the all-clear goes and never comes back by itself (the two never disagree, whichever loaded first)
  const on = !warned && !c.busy && c.okAt && res && !(res.problems || []).length && res.allWell;
  return '<span class="ov-okslot" role="status" aria-live="polite">' + (on ? '<span class="ov-okmark' + (c.okFading ? ' gone' : (Date.now() - c.okAt < 800 ? ' fresh' : '')) + '">' + OV_CHECK_ICON + esc(res.allWell) + '</span>' : '') + '</span>';
}
function ovOkClear() { clearTimeout(ovOkTimer); ovOkTimer = null; ovCheck.okAt = 0; ovCheck.okFading = false; }
function ovOkFade() {
  ovOkTimer = null;
  let calm = false;
  try { calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches; } catch (e) {}
  if (calm || !document.querySelector('#ovBody .ov-okmark')) { ovOkClear(); ovRepaint(); return; }
  ovCheck.okFading = true;
  const el = document.querySelector('#ovBody .ov-okmark');
  if (el) el.classList.add('gone');
  ovOkTimer = setTimeout(() => { ovOkClear(); ovRepaint(); }, OV_CHECK_FADE_MS + 50);
}
function ovCheckButton(warned) {
  const c = ovCheck;
  const tip = esc(OV_CHECK_TIP);
  const lines = OV_CHECK_TIP.split('\n');
  const list = '<span class="ov-tip" aria-hidden="true"><b>' + esc(lines[0]) + '</b><ul>' + lines.slice(1).map(l => '<li>' + esc(l) + '</li>').join('') + '</ul></span>';
  return ovOkSlot(warned) + '<span class="ov-hint"><button class="ghost ov-ck" aria-description="' + tip + '"' + (c.busy ? ' disabled' : '') + ' onclick="ovCheckRun()">' + esc(c.busy ? OV_CHECK_WORDS.busy : OV_CHECK_WORDS.button) + '</button>' + list + '</span>';
}
function ovCheckBox() {
  const c = ovCheck, res = c.result;
  let h = '';
  const shown = p => String(p.key || '').indexOf('status-') === 0 && ovStatusShown.indexOf(p.title) >= 0;          // already on the status box just above: not repeated (it still keeps the all-clear away)
  const items = res && !c.busy ? (res.problems || []).filter(p => !shown(p)) : [];
  if (!items.length) return h;
  h += '<table class="ov-table ov-chk">';
  (res.problems || []).forEach((p, i) => {          // (i: the problem's place in the answer, which the Show how and button calls use)
    if (shown(p)) return;
    let act = p.action ? (c.acted[p.key] ? '<button disabled>' + esc(OV_CHECK_WORDS.updating) + '</button>' : '<button class="primary" onclick="ovCheckAct(' + i + ')">' + esc(p.action.label) + '</button>') : '';
    if (p.mod && typeof mpModOpenBtn === 'function') act = mpModOpenBtn(p.mod);          // a status box warning keeps its own button (the Skyrim mod's Open) ...
    let attrs = '';
    if (p.go) { ovJumps.push(p.go); attrs = 'onclick="ovGo(' + (ovJumps.length - 1) + ')"'; }          // ... or opens the same place its line on the status box does
    const how = p.steps ? '<button class="ghost" onclick="ovCheckHow(' + i + ')">' + esc(c.open[p.key] ? OV_CHECK_WORDS.hide : OV_CHECK_WORDS.how) + '</button> ' : '';
    h += '<tr><td>' + mpWarn(p.title, { cls: 'lm-warn', attrs: attrs }) + (p.detail ? '<div class="soft ov-chkd">' + ovCheckDetail(p.detail) + '</div>' : '') + (c.err[p.key] ? mpWarn(c.err[p.key], { err: true, cls: 'ov-fail' }) : '') +
      (p.steps && c.open[p.key] ? ovSteps(p.steps) : '') + '</td><td class="ov-act">' + how + act + '</td></tr>';
  });
  return h + '</table>';
}
// A Check everything detail: its words, `values` as chips, and a lead-in ("Claude can't sign in · ...") in bold.
function ovCheckDetail(t) {
  const chips = s => esc(s).replace(/`([^`]*)`/g, '<code class="mp-wl-v">$1</code>');
  const at = String(t).indexOf(' · ');
  return at > 0 ? '<b>' + esc(t.slice(0, at)) + '</b> · ' + chips(t.slice(at + 3)) : chips(t);
}
async function ovCheckRun() {
  if (ovCheck.busy) return;
  ovOkClear();
  ovCheck = { busy: true, result: null, open: ovCheck.open, acted: {}, err: {} };
  ovRepaint();
  try { const r = await fetch('/config/check-everything', { method: 'POST' }); ovCheck.result = r.ok ? await r.json() : { problems: [], allWell: null }; }
  catch (e) { ovCheck.result = { problems: [], allWell: null }; }          // a check that cannot run says nothing
  ovCheck.busy = false;
  const res = ovCheck.result;
  if (res && !(res.problems || []).length && res.allWell) { ovCheck.okAt = Date.now(); ovOkTimer = setTimeout(ovOkFade, OV_CHECK_OK_SECONDS * 1000); }
  ovRepaint();
}
function ovCheckHow(i) { const p = ((ovCheck.result || {}).problems || [])[i]; if (!p) return; ovCheck.open[p.key] = !ovCheck.open[p.key]; ovRepaint(); }
async function ovCheckAct(i) {
  const p = ((ovCheck.result || {}).problems || [])[i];
  if (!p || !p.action || ovCheck.acted[p.key]) return;
  ovCheck.acted[p.key] = true; delete ovCheck.err[p.key];
  ovRepaint();
  try { await ovPost({ url: p.action.url, body: p.action.body }); }
  catch (e) { delete ovCheck.acted[p.key]; ovCheck.err[p.key] = e.message || OV_CHECK_WORDS.failed; }
  ovRepaint();
}
function ovSetup(d) {
  const s = d.setup || {};
  if (!s.show) return '';
  return '<div class="ov-setup"><div><b>' + esc(s.title) + '</b> <span class="soft">' + esc(s.line) + '</span></div><button onclick="ovContinueSetup()">Continue setup</button></div>';
}

function ovGo(i) {
  const t = ovJumps[i];
  if (!t) return;
  if (t.failures && typeof pvFailSet === 'function') pvFailSet(t.failures, t);          // See requests: the failing service's own card, with its failures
  if (t.section && typeof openSettings === 'function') { openSettings(t.section); return; }       // a section of the Settings page
  if (t.to === 'routing' && typeof fm !== 'undefined') fm.view = t.advanced ? 'advanced' : 'map';
  showMainTab(t.to);
  if (t.job && typeof fmOpenTask === 'function') fmOpenTask(t.job);          // that task's flow map
  if (t.provider && typeof selectProvider === 'function') { try { selectProvider(t.provider, { from: 'overview' }); } catch (e) {} }
  if (t.model && typeof skOpenModel === 'function') skOpenModel(t.model);
  if (t.task && typeof skOpenTask === 'function') skOpenTask(t.task);
  if (t.tokens && typeof skOpenTokens === 'function') skOpenTokens();
  if (t.failpage && typeof skOpenFailures === 'function') skOpenFailures(t.failpage.kind, t.failpage.window);
  if (t.chars && typeof skOpenCharacters === 'function') skOpenCharacters(t.chars.window);
  if (t.machine && typeof skOpenMachineFrom === 'function') skOpenMachineFrom(t.machine);
  if (t.row !== undefined && typeof dcGoRow === 'function') dcGoRow(t.row);              // the Decisions tab opens with that device's row in view
  if (t.openPc && typeof opOpenAt === 'function') opOpenAt(t.openPc);          // Other devices: that device's card open, at its engine row (where its Update buttons are)
  if (t.scroll && t.to === 'local' && typeof ldGoto === 'function') ldGoto(t.scroll);          // (its section is on one of that tab's two halves)
  else if (t.scroll) setTimeout(() => { const el = document.getElementById(t.scroll); if (el && el.scrollIntoView) el.scrollIntoView({ block: 'start' }); }, 60);
}
function ovContinueSetup() { if (typeof openGetStarted === 'function') openGetStarted(); }

// The Overview's body and the Quick switch tab's card are one draw (ovPaint): what is being used in either one keeps the page as it is.
function ovBoxes() { return ['ovBody', 'qsCardBox'].map(id => document.getElementById(id)).filter(Boolean); }
function ovPaint(d) {
  const b = document.getElementById('ovBody');
  if (b) lpKeep(() => { b.innerHTML = ovHtml(d); });          // (an open Running here list stays open)          // (ovHtml starts the button numbers over; the card is drawn straight after, so both use numbers from this one draw)
  const q = document.getElementById('qsCardBox');
  if (q) q.innerHTML = qsCard(d);
  ovPopRestore();
  ovUpSettleAll();
  ovUpDraw();          // (the Updates pop-up, when one is open: its lines follow the page's news)
}
function ovBusyWithPage() {
  const boxes = ovBoxes();
  if (!boxes.length || !document.getElementById('ovBody')) return true;
  try { const sel = window.getSelection(); if (sel && !sel.isCollapsed && boxes.some(box => box.contains(sel.anchorNode))) return true; } catch (e) {}   // text being selected to copy stays put
  const a = document.activeElement;
  return !!(a && ['INPUT', 'SELECT', 'TEXTAREA', 'BUTTON'].includes(a.tagName) && boxes.some(box => box.contains(a)));                                                                          // so does a control being used
}
async function ovLoad(force) {
  if (ovBusy) return;
  ovBusy = true;
  try {
    if (typeof ucLoad === 'function') ucLoad();          // (which Couriers have an update waiting; it repaints this page itself when that changes)
    const r = await fetch('/stats/overview?window=' + ovWin);
    if (!r.ok) return;                                    // keep the last numbers; say nothing new
    const d = await r.json();
    ovLast = d;
    if (typeof qsLoad === 'function') await qsLoad();          // the Quick switch card's own data (its version stamp comes with it)
    if (!force && ovBusyWithPage()) return;
    ovPaint(d);
    ovHave = true;
    if (typeof ntDraw === 'function') ntDraw();          // (the new-task notice, new_tasks_ui.py)
  } catch (e) {} finally { ovBusy = false; }
}
function ovRepaintSoft() {          // after an update-state change: repaint, unless text in the page is being selected
  try { const sel = window.getSelection(); if (sel && !sel.isCollapsed && ovBoxes().some(box => box.contains(sel.anchorNode))) return; } catch (e) {}
  ovRepaint();
}
function ovRepaint() { if (ovLast) ovPaint(ovLast); }
// Start / Shut down: the very call the owning tab makes (the row carries its url and body). Neither Shut down nor Restart asks: Start is right there.
async function ovPost(a) {
  const r = await fetch(a.url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(a.body || {}) });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.detail || 'Something went wrong');
  if (d && d.status === 'failed') throw new Error(d.message || 'Something went wrong');
  return d;
}
async function ovDo(r, want, word) {
  delete ovFail[r.key];
  ovPending[r.key] = { want, word, until: Date.now() + 120000 };
  ovRepaint();
  try { await ovPost(r.action); }
  catch (e) { delete ovPending[r.key]; ovFail[r.key] = e.message; ovFailState[r.key] = r.state; }
  ovBusy = false;
  await ovLoad(true);
}
// Restart: the owning tab's own stop, then its own start, one after the other (the row carries both calls). 
async function ovRestart(i) {
  const r = ovActs[i];
  if (!r || !r.action || !r.action.restart) return;
  delete ovFail[r.key];
  const p = ovPending[r.key] = { want: 'run', word: 'Restarting\u2026', until: Date.now() + 180000, hold: true };
  ovRepaint();
  try { for (const call of r.action.restart.calls) await ovPost(call); }
  catch (e) { delete ovPending[r.key]; ovFail[r.key] = e.message; ovFailState[r.key] = r.state; }
  p.hold = false;
  ovBusy = false;
  await ovLoad(true);
}
// Test: Quick Test's own check for this one model or provider -- one real tiny chat request, sent the way the Quick Test tab sends it (it never goes through a route and changes no setting).
const OV_TEST_PROMPT = 'Say hello in a few words.';
async function ovTest(i) {
  const r = ovActs[i];
  if (!r || !r.test || ovTesting) return;
  ovTesting = true;
  ovTestMsg[r.key] = { ok: true, text: 'Testing\u2026' };
  ovRepaint();
  const t0 = Date.now();
  let res;
  // One try per model: the chosen one, and (only when it says "does not support chat") the next one once.
  const models = [r.test.model].concat((r.test.next || []).slice(0, 1));
  for (let n = 0; n < models.length; n++) {
    try {
      const resp = await fetch('/v1/chat/completions', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-MultiProxy-Quick-Test': '1' },
        body: JSON.stringify({ model: models[n], max_tokens: 16, messages: [{ role: 'user', content: OV_TEST_PROMPT }] }) });
      const data = await resp.json().catch(() => ({}));
      if (resp.ok && data.choices) { res = { ok: true, text: 'Answered in ' + ((Date.now() - t0) / 1000).toFixed(1) + ' s' }; break; }
      const why = (data.error && data.error.message) || 'Something went wrong';
      res = { ok: false, text: 'No answer · ' + why.replace(/[.\s]+$/, '') };
      if (!/does not support chat/i.test(why)) break;
    } catch (e) { res = { ok: false, text: 'No answer · ' + e.message }; break; }
  }
  ovTesting = false;
  ovTestMsg[r.key] = res;
  ovRepaint();
  setTimeout(() => { delete ovTestMsg[r.key]; ovRepaint(); }, 6000);
}
function ovStart(i) { const r = ovActs[i]; if (r) ovDo(r, 'run', 'Starting\u2026'); }
function ovStop(i) { const r = ovActs[i]; if (r) ovDo(r, 'stop', 'Shutting down\u2026'); }
function ovShown() { return ['paneOverview', 'paneQuickSwitch'].some(id => { const p = document.getElementById(id); return !!p && p.style.display !== 'none'; }) && !document.hidden; }          // (the Quick switch tab is drawn from the same answer)
function ovTick() { if (ovShown()) ovLoad(); }
function ovOpened() {
  ovLoad(true);                                           // the tab was just switched to: nothing on it is being used, so paint what the server says now
  if (!ovTimer) ovTimer = setInterval(ovTick, OV_SECONDS * 1000);
}
function ovClosed() { if (ovTimer) { clearInterval(ovTimer); ovTimer = null; } try { ovOkClear(); } catch (e) {} }          // (the all-clear never comes back when the person returns)
document.addEventListener('visibilitychange', () => { if (ovShown()) ovLoad(); });
// ---------------- The new Overview (2026-11-21, part 2): window switch, dot-colour legend, amber lines, five figures, Machines, Models and services, Which AI handles each task ----------------
// The words are the ones in design/words-overview-and-speeds-decided.md. The window is remembered in this browser (a failed read just uses the default).
let ovWin = (function () { try { return localStorage.getItem('ovWindow') === 'today' ? 'today' : 'hour'; } catch (e) { return 'hour'; } })();
function ovSetWindow(w) { ovWin = w === 'today' ? 'today' : 'hour'; try { localStorage.setItem('ovWindow', ovWin); } catch (e) {} ovLoad(true); }
const OV_DASH = { off: 'Not tracked here', quiet: 'Quiet lately', none: 'Nothing here yet' };
function ovDash(tip) { return '<span class="soft" title="' + esc(tip || OV_DASH.none) + '">-</span>'; }
function ovTitle(d) {
  const v = d.v2 || {};
  return '<div class="ov-titlerow"><h2 class="ov-title" id="ovTitle">Overview</h2><div class="ov-legend">' + (v.legend || []).map(l => '<span>' + ovDot(l[0]) + esc(l[1]) + '</span>').join('') + '</div><div class="ov-switch">' +
    [['hour', 'Last hour'], ['today', 'Today']].map(w => '<button class="ghost' + (ovWin === w[0] ? ' ov-on' : '') + '" aria-pressed="' + (ovWin === w[0]) + '" onclick="ovSetWindow(\'' + w[0] + '\')">' + w[1] + '</button>').join('') +
    '</div></div>';
}
// A row's problems: the Status cell is a small button that opens a themed pop-over (hover or keyboard focus shows it, a click pins it; Escape, a click elsewhere or Close shuts it).
let ovIssueLines = [], ovPops = [], ovPopOpen = null;          // ovPopOpen: { i, pinned } of the one that is open
let ovPopTimer = null, ovPopQuiet = false;          // ovPopQuiet: focus that Close, Escape or a click away just gave back to the status must not open the panel again
// A status that only says its own words again (no line of its own, no failures listed) needs no panel: where it can be fixed it is one link to that provider's page, otherwise plain text.
function ovRepeatOnly(r) { return !ovIssueLines.some(x => x.key === r.key) && (!r.line || r.line === r.word); }
function ovFixProvider(r) { return r.tab && r.tab.to === 'setup' && r.tab.provider ? r.tab.provider : ''; }
function ovRowIssues(r) {
  const own = ovIssueLines.filter(x => x.key === r.key);
  if (own.length) return own.map(x => ({ text: x.text, count: x.count, link: x.link, level: x.level, noBackup: x.noBackup }));
  return r.problem ? [{ text: r.line || r.word, count: 0, link: null }] : [];
}
function ovStatusCell(r) {
  const issues = ovRowIssues(r);
  if (!issues.length) return '<td class="ov-st" title="' + esc(ovStatusTip(r.word)) + '">' + ovDot(r.level) + esc(r.word) + '</td>';
  if (ovRepeatOnly(r)) {
    const fix = ovFixProvider(r);
    if (fix) return '<td class="ov-st"><button type="button" class="ov-stbtn" title="' + esc('Open ' + r.name + ' in the Providers tab') + '" onclick="goProviderKey(\'' + mpJsq(fix) + '\')">' + ovDot(r.level) + esc(r.word) + '</button></td>';
    return '<td class="ov-st" title="' + esc(ovStatusTip(r.word)) + '">' + ovDot(r.level) + esc(r.word) + '</td>';
  }
  return '<td class="ov-st">' + ovStatusPop(r, issues) + '</td>';
}
// The dot and word (or `body`) as a small button with its pop-over. A failed service with no backup says it once, in the heading: "Name \u00b7 Failed", the count, "- no backup".
// No line in a pop-over repeats the red of its heading's dot.
function ovStatusPop(r, issues, body) {
  ovPops.push(r.key);
  const i = ovPops.length - 1, name = ovBare(r.name);
  const isOpen = ovPopOpen && ovPopOpen.i === i;
  const pill = x => x.count ? '<span class="ov-cnt" title="' + esc(x.noBackup ? mpWarnPlain(x.text) : x.count + (x.count === 1 ? ' failure' : ' failures')) + '">' + esc(x.count) + '</span>' : '';
  const act = (x, cls) => {
    if (!x.link) return '';
    ovJumps.push(x.link.tab);
    return '<div class="ov-popact' + cls + '"><button type="button" class="ghost" onclick="ovPopClose(); ovGo(' + (ovJumps.length - 1) + ')">' + esc(x.link.label) + '</button></div>';
  };
  const one = issues.length === 1 && issues[0].noBackup ? issues[0] : null;
  const iss = one ? act(one, ' ov-popend') : issues.map(x => {
    const words = r.level === 'bad' ? '<div class="ov-isswords">' + esc(mpWarnPlain(x.text)) + '</div>' : mpWarn(x.text, { cls: 'lm-warn' });
    return '<div class="ov-iss"><div class="ov-isst">' + words + act(x, '') + '</div>' + pill(x) + '</div>';
  }).join('');
  return '<span class="ov-stwrap" onmouseenter="ovPopHover(' + i + ')" onmouseleave="ovPopLeave(' + i + ')" onfocusout="ovPopFocusOut(event, ' + i + ')">' +
    '<button type="button" class="ov-stbtn" id="ovSB' + i + '" aria-expanded="' + (isOpen ? 'true' : 'false') + '" aria-controls="ovPop' + i + '" aria-haspopup="dialog"' + (body ? ' title="' + esc(r.word) + '"' : '') + ' onfocus="ovPopFocus(' + i + ')" onclick="ovPopClick(' + i + ')">' + (body || ovDot(r.level) + esc(r.word)) + '</button>' +
    '<div class="ov-pop" id="ovPop' + i + '" role="dialog" aria-label="' + esc(name + ': ' + r.word + ', what is wrong') + '"' + (isOpen ? '' : ' hidden') + '>' +
    '<div class="ov-pophead' + (one ? ' ov-onehead' : '') + '">' + ovDot(r.level) + '<b title="' + esc(name + ' \u00b7 ' + r.word) + '">' + esc(name) + ' \u00b7 ' + esc(r.word) + '</b>' + (one ? pill(one) + '<span class="ov-nobak">- no backup</span>' : '') +
    '<button type="button" class="mp-x" title="Close" aria-label="Close" onclick="ovPopClose(true)">×</button></div>' + iss + '</div></span>';          // (5.1: the compact x every small pop-up has)
}
function ovPopPlace(i) {
  const b = document.getElementById('ovSB' + i), p = document.getElementById('ovPop' + i);
  if (!b || !p || !b.getBoundingClientRect) return;
  const rb = b.getBoundingClientRect(), w = p.offsetWidth || 384, h = p.offsetHeight || 120, vw = window.innerWidth || 1200, vh = window.innerHeight || 800;
  let top = rb.bottom + 6;
  if (top + h > vh - 8) top = Math.max(8, rb.top - h - 6);                    // near the bottom: open upward
  const left = Math.max(8, Math.min(rb.left, vw - w - 8));
  p.style.top = top + 'px'; p.style.left = left + 'px';
}
function ovPopShow(i, pinned) {
  if (ovPopOpen && ovPopOpen.i !== i) ovPopClose();
  clearTimeout(ovPopTimer);
  const b = document.getElementById('ovSB' + i), p = document.getElementById('ovPop' + i);
  if (!b || !p) return;
  ovPopOpen = { i: i, pinned: !!pinned || !!(ovPopOpen && ovPopOpen.i === i && ovPopOpen.pinned) };
  p.hidden = false; b.setAttribute('aria-expanded', 'true');
  ovPopPlace(i);
}
function ovPopClose(back) {
  clearTimeout(ovPopTimer);
  if (!ovPopOpen) return;
  const i = ovPopOpen.i, b = document.getElementById('ovSB' + i), p = document.getElementById('ovPop' + i);
  ovPopOpen = null;
  if (p) p.hidden = true;
  if (b) { b.setAttribute('aria-expanded', 'false'); if (back && b.focus) { ovPopQuiet = true; try { b.focus(); } finally { ovPopQuiet = false; } } }          // (the focus we give back is not a reason to open it again)
}
function ovPopHover(i) { clearTimeout(ovPopTimer); if (ovPopQuiet) return; if (!ovPopOpen || ovPopOpen.i !== i) ovPopShow(i, false); }
function ovPopFocus(i) { if (!ovPopQuiet) ovPopHover(i); }
function ovPopLeave(i) { if (ovPopOpen && ovPopOpen.i === i && !ovPopOpen.pinned) { clearTimeout(ovPopTimer); ovPopTimer = setTimeout(() => { if (ovPopOpen && ovPopOpen.i === i && !ovPopOpen.pinned) ovPopClose(); }, 180); } }
function ovPopFocusOut(e, i) {
  const w = e.currentTarget, to = e.relatedTarget;
  if (to && w && w.contains && w.contains(to)) return;
  if (ovPopOpen && ovPopOpen.i === i && !ovPopOpen.pinned) ovPopClose();
}
function ovPopClick(i) {
  if (ovPopOpen && ovPopOpen.i === i && ovPopOpen.pinned) ovPopClose(); else ovPopShow(i, true);
}
function ovPopRestore() { if (ovPopOpen) { if (document.getElementById('ovPop' + ovPopOpen.i)) ovPopPlace(ovPopOpen.i); else ovPopOpen = null; } }
if (typeof document !== 'undefined' && document.addEventListener && !(typeof window !== 'undefined' && window.__ovPopKeys)) {
  if (typeof window !== 'undefined') window.__ovPopKeys = true;
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && ovPopOpen) ovPopClose(true); });
  document.addEventListener('click', e => { if (ovPopOpen && ovPopOpen.pinned && !(e.target && e.target.closest && e.target.closest('.ov-stwrap'))) ovPopClose(); });
  if (typeof window !== 'undefined' && window.addEventListener) { window.addEventListener('scroll', () => { if (ovPopOpen) ovPopOpen.pinned ? ovPopPlace(ovPopOpen.i) : ovPopClose(); }, true); window.addEventListener('resize', ovPopRestore); }
}
function ovTokenText(n) { return typeof tkCompact === 'function' ? tkCompact(n) : Number(n).toLocaleString('en-US'); }      // the Tokens view's own way of writing a big number
function ovFigures(d) {
  const f = (d.v2 || {}).figures || [];
  if (!f.length) return '';
  return '<div class="ov-tiles q' + (f.length > 6 ? ' ten' : '') + '">' + f.map(t => {
    const value = t.tokens !== undefined ? esc(ovTokenText(t.tokens || 0)) : (t.value === '-' ? '<span class="soft">-</span>' : esc(t.value));
    const hover = t.hover || (t.tokens !== undefined ? Number(t.tokens || 0).toLocaleString('en-US') : '');
    const tip = hover ? ' title="' + esc(hover) + '"' : '';
    const lvl = t.id === 'backup' && t.n > 0 ? 'amber' : (t.id === 'failed' && t.n > 0 ? 'bad' : (t.level && t.level !== 'ok' ? t.level : ''));          // Failed for good above zero is red, Saved by backup above zero is amber
    const inner = '<div class="n' + (lvl ? ' ov-n-' + esc(lvl) : '') + '">' + value + '</div><div class="l" title="' + esc(t.label) + '">' + esc(t.label) + '</div>';
    if (t.fail && t.n > 0) {          // Failed for good / Saved by backup: the whole tile is one button that opens the Speeds Failures view in this window (nothing to open at 0)
      ovJumps.push({ to: 'speeds', failpage: { kind: t.fail, window: ovWin } });
      const fgo = ovJumps.length - 1, name = t.fail === 'saved' ? 'the requests a backup saved' : 'the failures';
      return '<button type="button" class="ov-tile ov-tilelink ov-tilebtn"' + tip + ' aria-label="' + esc(t.label + ': ' + t.value + ', open ' + name) + '" onclick="ovGo(' + fgo + ')">' + inner + '</button>';
    }
    if (t.chars) {          // Chattiest character: the whole tile opens the Speeds Characters view, in the window the Overview shows
      ovJumps.push({ to: 'speeds', chars: { window: ovWin } });
      return '<button type="button" class="ov-tile ov-tilelink ov-tilebtn"' + tip + ' aria-label="' + esc(t.label + ': ' + t.value + ', open Characters') + '" onclick="ovGo(' + (ovJumps.length - 1) + ')">' + inner + '</button>';
    }
    if (!t.link) return '<div class="ov-tile"' + tip + '>' + inner + '</div>';
    ovJumps.push({ to: 'speeds', tokens: true });
    const go = ovJumps.length - 1;
    return '<div class="ov-tile ov-tilelink" role="link" tabindex="0"' + tip + ' onclick="ovGo(' + go + ')" onkeydown="if(event.key===\'Enter\'||event.key===\' \'){event.preventDefault();ovGo(' + go + ');}">' + inner + '</div>';
  }).join('') + '</div>';
}
function ovStatusTip(word) { return word === 'Needs setup' ? 'Missing some details' : word === 'Offline' ? "Can't connect right now" : word; }
// Running here: only the stacked-layers icon with the count of what is running; its list (titled with the device's name) says what each thing is doing and holds the device's warnings.
// The icon turns amber or red when something there needs a look. A device with nothing to list keeps its words.
let ovThingActs = [];          // the Start buttons of the lists, numbered by this draw of the Machines card (a filter redraws the other tables' buttons, never these)
function ovThingStart(i) { const r = ovThingActs[i]; if (r) ovDo(r, 'run', 'Starting\u2026'); }
const OV_COURIER = { name: 'Courier', state: 'needs update', manual: 'Update it on that device', use: n => 'Use ' + n + (n === 1 ? ' update' : ' updates') };
// The device's lines, plus what only this page knows about its Courier: too old to update from here, or which button updates it.
function ovThings(m) {
  const list = (m.things || []).map(t => Object.assign({}, t));
  let c = list.find(t => t.id === 'courier');
  const old = ovCourierTooOld(m);
  if (old && !c) { c = { id: 'courier', name: OV_COURIER.name, state: OV_COURIER.state, level: 'warn', running: false }; list.unshift(c); }
  if (c) {
    const left = ovUpItems(m).filter(it => ovUpPhase(ovUpKey(m), it) !== 'done');
    c.why = old ? OV_COURIER.manual : (left.some(it => it.key === 'courier') ? OV_COURIER.use(left.length) : '');
  }
  return list;
}
function ovThingLine(t) {
  const p = t.key ? ovShape({ key: t.key, state: t.running ? 'running' : t.rowState, level: t.level, word: t.state, action: t.action }) : null;
  const pending = !!(t.key && ovPending[t.key]), failed = t.key ? ovFail[t.key] : '';
  const state = pending ? p.word.replace('\u2026', '').toLowerCase() : t.state;
  const x = { text: t.name + (state ? ' \u00b7 ' + state : ''), why: failed || t.why || '', whyBad: !!failed, muted: t.level === 'off' && !!state,
              dot: t.level === 'warn' ? 'amber' : (t.level === 'bad' ? 'red' : ''), grey: t.level === 'off' };
  if (t.action && !pending) {
    ovThingActs.push({ key: t.key, action: t.action, state: t.rowState });
    x.btn = '<button type="button" class="ghost" onclick="ovThingStart(' + (ovThingActs.length - 1) + ')">' + esc(t.action.label) + '</button>';
  }
  return x;
}
function ovLayers(m, things) {
  if (!things.length) return m.runs ? '<span' + (m.updating ? ' class="soft"' : '') + ' title="' + esc(m.runs) + '">' + esc(m.runs) + '</span>' : ovDash(OV_DASH.none);
  const count = things.filter(t => t.running).length, level = things.some(t => t.level === 'bad') ? 'bad' : (things.some(t => t.level === 'warn') ? 'warn' : '');
  return lpLayers(m.name, things.map(ovThingLine), { fixed: true, pin: ovUpKey(m), count: count, level: level, cls: m.updating ? 'soft' : '',          // (the one shared icon and list, layers_pop_ui.py)
    label: 'Running on ' + m.name + ' (' + count + ')' + (level ? ', needs a look' : '') });
}
// A device's Status cell: the dot and the word. Its warnings are in its Running here list. The row never grows.
function ovMachStatus(m) {
  const head = ovDot(m.level) + '<span class="ov-mword">' + esc(m.word) + '</span>';
  if (m.updating) return '<td class="ov-mst ov-mstupd" colspan="5"' + (m.updNote ? ' title="' + esc(m.word + ' · ' + m.updNote) + '"' : '') + '><div class="ov-mstline">' + head +
    (m.updNote ? '<span class="soft ov-mupd">· ' + esc(m.updNote) + '</span>' : '') + '</div>' + ovMachFold(m) + '</td>';          // (2026-12-04, test42: while it updates the figure cells are empty, so the Status cell runs across them and "Updating Courier · voice and decisions restart after" shows whole; the columns keep their widths, so nothing moves. Cut with an ellipsis only on a card too narrow even for that, the whole line on hover)
  return '<td class="ov-mst" title="' + esc(ovStatusTip(m.word)) + '"><div class="ov-mstline">' + head + '</div>' + ovMachFold(m) + '</td>';
}
// CPU, Memory and GPU temp (2026-12-04): a figure the device measured, or an empty cell (offline, updating, an older Courier's CPU, a card that gives no temperature). No colour for a
// high figure: it is a figure, not a verdict. The bar is VRAM in use's own.
// Two lines (2026-12-05, "The Machines row makes room for its update warning"): the bar above, the figure under it, both right-aligned like the column's heading, so the columns are
// narrower and Running here gets the room.
function ovBarFig(text, pct) {
  if (!text) return '';
  return '<span class="ov-bar2">' + (pct != null ? '<span class="ov-membar" role="img" aria-label="' + pct + ' percent"><i style="width:' + pct + '%"></i></span>' : '<span class="ov-membar ov-nobar" aria-hidden="true"></span>') +
    '<span class="ov-bfig">' + esc(text) + '</span></span>';
}
function ovMachFigs(m) {
  return '<td class="num ov-cpu">' + ovBarFig(m.cpu, m.cpuPct) + '</td><td class="num ov-ram">' + ovBarFig(m.ram, m.ramPct) + '</td>';
}
function ovMachTemp(m) { return '<td class="num ov-temp"' + (m.tempTip ? ' title="' + esc(m.tempTip) + '"' : '') + '>' + (m.temp ? esc(m.temp) : '') + '</td>'; }
// The narrow card's line under the status: "CPU 38% · Memory 30 of 64 GB" (only what was measured; an empty line keeps its room).
function ovMachFold(m) {
  const parts = [m.cpu ? 'CPU ' + m.cpu : '', m.ram ? 'Memory ' + m.ram : ''].filter(Boolean).join(' · ');
  return '<div class="ov-mfold"' + (parts ? ' title="' + esc(parts) + '"' : '') + '>' + esc(parts) + '</div>';
}
// ---- One update button per machine (5.1, design/mockup-updates-available-button.html, Revision 2 approved 2026-12-05) ----
// Everything a machine has to update (its Courier, Claude, Copilot, its engine: overview.py update_entry, the Other devices tab's checks) is one accent button at the end of its row,
// "1 update ▾" / "2 updates ▾". It opens the Overview's own pop-up (ov-pop), right-aligned 6 px under the button, with one line per update and an Update button that runs the very
// call that thing's own tab makes (ovUpAction). While one runs, the row's button is a muted "Updating…" and the line shows what its tab shows (the Courier's bar, the engine's
// download bar, or the words only); a finished line says "✓ Updated" until the pop-up closes; a failure is the one warning line, in that line's own space. The pop-up never
// changes size: every line keeps one fixed height, and "Update all" (from two waiting) keeps its place while the pop-up is open. No update waiting: no button, nothing moves.
const OV_UPD = { count: n => n + (n === 1 ? ' update' : ' updates') + ' ▾', busy: 'Updating…', done: '✓ Updated',
                title: name => 'Updates for ' + name, out: v => '`' + v + '` is out', running: v => 'Updating to `' + v + '`…', finished: v => '`' + v + '`',
                update: 'Update', all: 'Update all', close: 'Close',
                failed: "Update didn't go through · The update couldn't be completed." };
const OV_UP_RUN_MS = 30 * 60 * 1000;          // a run that never shows an end lets go after this (the line says it didn't go through)
const OV_UP_START_MS = 30000;                 // started, nothing shows it running and it isn't installed: after this the line says it didn't go through
const OV_UP_BACK_MS = 3 * 60 * 1000;          // Update all: how long the next one waits for a device that isn't answering (a Courier update still on its way doesn't count)
const ovUpRun = {};          // 'machine|item' -> { phase: 'run' | 'done' | 'fail', pend (the start call is still out), at, seen (showed as running), pct, note, fail, item }
// An update is judged by what is really there, never by whether this page happened to see it running: a quick one is over before the first look.
let ovUpBy = {};             // machine key -> { name, items } from the last draw
let ovUpOpen = null;         // the machine key whose pop-up is open
let ovUpAllShown = false;    // Update all was in the pop-up when it opened: it keeps its place (off while something runs) until it closes
let ovUpTimer = null, ovUpAllRunning = '';
const ovUpHeld = {};         // machine key -> the lines Update all was pressed with: they stay, in that order, whatever the machine's list says meanwhile
function ovUpKey(m) { return m.id ? String(m.id) : 'this'; }
function ovUpDomId(mk) { return String(mk).replace(/[^A-Za-z0-9_-]/g, '_'); }
// What can be updated on a machine right now, as its own tab sees it.
function ovUpOffers(m) {
  const out = [], id = m.id || '';
  if (id && !m.updating && typeof ucDev === 'function' && typeof ucPkgBuild === 'function') {
    const d = ucDev(id), pkg = ucPkgBuild();
    if (d && pkg !== null && ucBehind(d) && d.canUpdate && d.reported !== false) out.push({ key: 'courier', what: 'Courier', version: '1.' + pkg, kind: 'courier', id });
  }
  if (id && m.engineAt && !m.updating && typeof opEngEnsure === 'function' && typeof opEngBehind === 'function') {
    opEngEnsure(id, true, m.engineAt);
    const b = opEngBehind(id, m.engineAt);
    if (b) out.push({ key: 'engine', what: 'llama.cpp', version: b, kind: 'engineOther', id });
  }
  (m.updates || []).forEach(u => {
    const kind = u.tab && u.tab.to === 'local' ? 'engineLocal' : (u.what === 'Claude' ? 'claude' : (u.what === 'Copilot' ? 'copilot' : ''));
    if (kind) out.push({ key: kind === 'engineLocal' ? 'engine' : kind, what: u.what, version: u.version, kind, id: kind === 'engineLocal' ? 'this' : ((u.tab && u.tab.openPc) || id) });
  });
  return out;
}
// The lines the pop-up shows: what Update all was pressed with, what is on offer, then anything started here that the tab no longer lists (it is running, or just finished).
function ovUpItems(m) {
  const mk = ovUpKey(m), offers = ovUpOffers(m), items = (ovUpHeld[mk] || []).map(h => offers.find(o => o.key === h.key) || h);
  offers.forEach(o => { if (!items.some(it => it.key === o.key)) items.push(o); });
  Object.keys(ovUpRun).forEach(k => {
    const r = ovUpRun[k];
    if (k.split('|')[0] === mk && !items.some(it => mk + '|' + it.key === k)) items.push(r.item);
  });
  return items;
}
// A line's state: one started here (ovUpRun), else what its tab shows for it now (a Courier update started on the Other devices tab, running or failed; Claude or Copilot
// installing). Only a run or a Courier failure is taken from the tab this way: anything else is "on offer".
function ovUpState(mk, it) {
  const r = ovUpRun[mk + '|' + it.key];
  if (r) return r;
  const L = ovUpLive(it, (ovUpBy[mk] || {}).m || ovUpMachine(mk));
  if (L.run) return { phase: 'run', pct: L.pct, note: L.note || '' };
  if (L.fail && it.kind === 'courier') return { phase: 'fail', fail: L.fail };
  return { phase: 'wait' };
}
function ovUpPhase(mk, it) { return ovUpState(mk, it).phase; }
// What the thing's own tab says right now: { run, pct (a number, 'indet' or null), note } | { fail } | { done } | {} (on offer, nothing running).
function ovUpLive(it, m) {
  const id = it.id;
  if (it.kind === 'courier') {
    const d = typeof ucDev === 'function' ? ucDev(id) : null, job = d && d.job;
    if (job && job.state === 'sending') return { run: true, pct: job.percent == null ? 0 : job.percent };
    if (typeof ucHeld === 'function' && ucHeld(id, job, !!(m && m.updating))) return { run: true, pct: 'indet' };
    if (job && job.state === 'installing') return { run: true, pct: 'indet' };
    if (job && job.state === 'busy') return { run: true, pct: null, note: UC_BUSY_WAIT(m ? m.name : id) };
    if ((m && m.updating) || (d && d.restart && d.restart.phase === 'restarting')) return { run: true, pct: 'indet' };
    if (ovUpCurrent(it)) return { done: true };
    if (job && job.state === 'failed') return { fail: ucFailText(id, job, m ? m.name : id) };
    if (typeof ucErr !== 'undefined' && ucErr[id]) return { fail: opLead("Couldn't start update", ucErr[id]) };
    return {};          // (a device that is only offline is not "updated")
  }
  if (it.kind === 'claude' || it.kind === 'copilot') {
    const claude = it.kind === 'claude', busy = claude ? (typeof ccBusy !== 'undefined' ? ccBusy[id] : '') : (typeof cpBusy !== 'undefined' ? cpBusy[id] : '');
    const line = claude ? (typeof ccLine !== 'undefined' ? ccLine[id] : null) : (typeof cpLine !== 'undefined' ? cpLine[id] : null);
    const r = typeof opState !== 'undefined' && opState ? (opState.servers || []).find(x => x.id === id) : null, c = r && r.report ? r.report[it.kind] : null;
    if (busy === 'update') return { run: true, pct: null };
    if (line && line.kind === 'warn') return { fail: typeof ccPcText === 'function' ? ccPcText(line.text, r) : line.text };
    if (c && c.state === 'installing') { const j = c.install || {}; return { run: true, pct: j.total && j.step === 'Downloading' ? (j.percent || 0) : null }; }
    if (c && !c.updateAvailable && c.latestVersion) return { done: true };          // (a Courier that just restarted hasn't looked up the newest version yet: that isn't "updated")
    return c && c.warning ? { warning: c.warning } : {};          // (on offer again: after it ran, its own warning is why it didn't go through)
  }
  if (it.kind === 'engineOther') {
    if (typeof opEngUpdating !== 'undefined' && opEngUpdating[id]) return { run: true, pct: null };
    const f = typeof opEngFail !== 'undefined' ? opEngFail[id] : null;
    if (f) return { fail: f.why === 'get' ? "Couldn't download engine · That device couldn't get `" + f.build + '`. Try again, or check its internet connection.'
                                          : "Update Courier first · Couldn't update to `" + f.build + '` yet. Update Courier on that device first.' };
    if (typeof opErrOwner !== 'undefined' && opErrOwner && opErrOwner.kind === 'engine' && opErrOwner.id === id && typeof opTopMsg !== 'undefined' && opTopMsg) return { fail: opTopMsg };
    return {};          // (done is the build the device reports, ovUpCurrent: the tab also lets go of an update that never finished)
  }
  if (it.kind === 'engineLocal') {
    const dl = typeof lmState !== 'undefined' && lmState && lmState.engine ? lmState.engine.download : null;
    if (dl && (dl.state === 'running' || dl.state === 'paused')) return { run: true, pct: dl.percent == null ? 0 : dl.percent };
    const top = typeof lmTopMsg === 'function' ? lmTopMsg() : '';          // (cleared when Update is pressed here, so it is the answer to that press)
    if (top) return { fail: top };
    if (dl && dl.state === 'error') return { fail: dl.error };
    return dl && dl.state === 'done' ? { done: true } : {};
  }
  return {};
}
// Is the thing plainly at the version on offer (or past it), from what is installed or what the device itself reports?
function ovUpCurrent(it) {
  const id = it.id;
  if (it.kind === 'courier') {
    const d = typeof ucDev === 'function' ? ucDev(id) : null, pkg = typeof ucPkgBuild === 'function' ? ucPkgBuild() : null;
    return !!d && pkg !== null && d.build != null && d.build >= pkg;
  }
  const server = typeof opState !== 'undefined' && opState ? (opState.servers || []).find(x => x.id === id) : null, report = (server && server.report) || {};
  if (it.kind === 'claude' || it.kind === 'copilot') {
    const c = report[it.kind];
    return !!c && c.state !== 'installing' && !!c.version && (c.version === it.version || c.version === c.latestVersion);
  }
  let have = '';
  if (it.kind === 'engineLocal') have = typeof lmState !== 'undefined' && lmState && lmState.engine ? lmState.engine.build : '';
  if (it.kind === 'engineOther') have = ((report.programs || []).find(x => x.id === 'llamacpp') || {}).version || '';
  return !!have && typeof lmBuildNumber === 'function' && lmBuildNumber(it.version) > 0 && lmBuildNumber(have) >= lmBuildNumber(it.version);
}
// Settle a line that was started here from what its tab says now.
function ovUpSettle(k, m) {
  const r = ovUpRun[k];
  if (!r || r.pend) return;
  if (r.phase === 'fail' && ovUpCurrent(r.item)) { r.phase = 'done'; r.fail = ''; return; }          // a failure line never outlives it: the thing is up to date
  if (r.phase !== 'run') return;
  const L = ovUpLive(r.item, m);
  if (L.run) { r.seen = true; r.pct = L.pct; r.note = L.note || ''; if (Date.now() - r.at > OV_UP_RUN_MS) { r.phase = 'fail'; r.fail = OV_UPD.failed; } return; }
  if (ovUpCurrent(r.item)) { r.phase = 'done'; return; }
  if (L.fail) { r.phase = 'fail'; r.fail = L.fail; return; }
  if (L.done) { r.phase = 'done'; return; }
  if (r.seen || Date.now() - r.at > OV_UP_START_MS) { r.phase = 'fail'; r.fail = L.warning || OV_UPD.failed; }          // on offer again after it ran, or it never began
}
function ovUpMachine(mk) { return ovLast ? (ovLast.machines || []).find(x => ovUpKey(x) === mk) || null : null; }
function ovUpSettleAll() { Object.keys(ovUpRun).forEach(k => ovUpSettle(k, ovUpMachine(k.split('|')[0]))); }
function ovUpRunning() { return Object.keys(ovUpRun).some(k => ovUpRun[k].phase === 'run'); }
// The very call each thing's own tab makes with its Update button.
async function ovUpAction(it) {
  if (it.kind === 'courier') return ucStart(it.id);
  if (it.kind === 'claude') return ccAct(it.id, 'update');
  if (it.kind === 'copilot') return cpAct(it.id, 'update');
  if (it.kind === 'engineOther') { if (typeof opState === 'undefined' || !opState) await opRefresh(false); return lmDo(it.id, 'updateEngine'); }          // (the Other devices tab's state, which its button reads)
  if (it.kind === 'engineLocal') { if (typeof lmClearError === 'function') lmClearError(); return lmDo('this', 'updateEngine'); }
}
async function ovUpStart(mk, key, item) {
  const it = item || ((ovUpBy[mk] || {}).items || []).find(x => x.key === key);
  if (!it || ovUpPhase(mk, it) === 'run' || ovUpPhase(mk, it) === 'done') return;
  const k = mk + '|' + key, r = ovUpRun[k] = { phase: 'run', pend: true, at: Date.now(), seen: false, pct: null, note: '', fail: '', item: it };
  if (it.kind === 'claude' && typeof ccLine !== 'undefined') ccLine[it.id] = null;
  if (it.kind === 'copilot' && typeof cpLine !== 'undefined') cpLine[it.id] = null;
  ovUpRedraw();
  try { await ovUpAction(it); } catch (e) { r.phase = 'fail'; r.fail = opLead("Couldn't start update", e && e.message); }
  r.pend = false;
  ovUpSettle(k, ovUpMachine(mk));
  ovUpRedraw();
  ovUpWatch();
}
// Update all: everything waiting at the press, each in turn. It carries its own list to the end (a machine that is restarting lists nothing), and every line ends updated or says why not.
async function ovUpAll(mk) {
  if (ovUpAllRunning) return;
  const items = (ovUpBy[mk] || {}).items || [];
  const todo = items.filter(it => ['wait', 'fail'].indexOf(ovUpPhase(mk, it)) >= 0);
  if (!todo.length) return;
  ovUpAllRunning = mk;
  ovUpHeld[mk] = items.filter(it => todo.indexOf(it) >= 0 || ovUpRun[mk + '|' + it.key]);
  todo.sort((a, b) => (b.kind === 'courier') - (a.kind === 'courier'));          // (the Courier first: the others go through it)
  try { for (const it of todo) await ovUpTurn(mk, it); }
  finally { ovUpAllRunning = ''; ovUpRedraw(); }
}
function ovUpSleep(ms) { return new Promise(res => setTimeout(res, ms)); }
// Is a Courier update still on its way to that machine (started here, or from the Other devices tab)?
function ovUpCourierWorking(mk) {
  const r = ovUpRun[mk + '|courier'], d = typeof ucDev === 'function' ? ucDev(mk) : null, st = d && d.job && d.job.state;
  return !!(r && r.phase === 'run' && !ovUpCurrent(r.item)) || st === 'sending' || st === 'installing' || st === 'busy';
}
// Can that machine take its next update? Its Courier answers and no update is being put on it. What starts again afterwards (the voice, models) is not waited for.
function ovUpCanTake(mk, it) {
  if (it.kind === 'courier' || mk === 'this') return true;
  if (ovUpCourierWorking(mk)) return false;
  const d = typeof ucDev === 'function' ? ucDev(mk) : null;
  return !d || (d.online === true && !(d.restart && d.restart.phase === 'before'));
}
async function ovUpAsk(mk) {
  if (mk === 'this') return;
  try {
    if (typeof ucLoad === 'function') await ucLoad();
    if (typeof opRefresh === 'function') await opRefresh(false);
  } catch (e) {}
}
// One line of Update all: wait until the machine can take it, run it, and (but for the Courier, which the next line waits on) stay until it ends.
async function ovUpTurn(mk, it) {
  const k = mk + '|' + it.key;
  const end = (phase, fail) => { ovUpRun[k] = { phase, pend: false, at: Date.now(), seen: false, pct: null, note: '', fail: fail || '', item: it }; ovUpRedraw(); };
  let since = Date.now();
  for (;;) {
    if (ovUpCurrent(it)) return end('done');
    if (ovUpCanTake(mk, it)) break;
    if (ovUpCourierWorking(mk)) since = Date.now();
    else if (Date.now() - since > OV_UP_BACK_MS) {
      const withCourier = (ovUpHeld[mk] || []).some(x => x.kind === 'courier');
      return end('fail', withCourier ? ucFailText(mk, { code: 'unreachable' }, (ovUpBy[mk] || {}).name || mk) : OV_UPD.failed);
    }
    await ovUpSleep(1000);
    await ovUpAsk(mk);
  }
  if (it.kind === 'claude' || it.kind === 'copilot') {
    const server = typeof opState !== 'undefined' && opState ? (opState.servers || []).find(x => x.id === it.id) : null, c = server && server.report ? server.report[it.kind] : null;
    if (c && c.installed === false) return end('fail', OV_UPD.failed);          // (removed from that device meanwhile: Update must not put it back)
  }
  if (ovUpPhase(mk, it) === 'run' && !ovUpRun[k]) { end('run'); ovUpRun[k].seen = true; ovUpWatch(); }          // (already running, started on its tab: followed here)
  else await ovUpStart(mk, it.key, it);
  while (it.kind !== 'courier' && ovUpRun[k] && ovUpRun[k].phase === 'run') await ovUpSleep(1000);
}
// While something started here runs, ask its tab's own state again every two seconds (the Courier's has its own timer: ucSchedule).
function ovUpWatch() {
  if (ovUpTimer || !ovUpRunning()) return;
  ovUpTimer = setInterval(async () => {
    const kinds = Object.keys(ovUpRun).filter(k => ovUpRun[k].phase === 'run').map(k => ovUpRun[k].item.kind);
    if (!kinds.length) { clearInterval(ovUpTimer); ovUpTimer = null; return; }
    try {
      if (kinds.some(x => x === 'claude' || x === 'copilot' || x === 'engineOther') && typeof opRefresh === 'function') await opRefresh(false);
      if (kinds.indexOf('engineLocal') >= 0 && typeof lmRefresh === 'function') await lmRefresh();
      if (kinds.indexOf('courier') >= 0 && typeof ucLoad === 'function' && !ucTimer) await ucLoad();
    } catch (e) {}
    ovUpSettleAll();
    ovUpRedraw();
  }, 2000);
}
// The row's button (in the action cell; the same one in the narrow row). `narrow`: the copy under the device on small screens.
function ovUpBtn(m, narrow) {
  const mk = ovUpKey(m), items = ovUpItems(m);
  ovUpBy[mk] = { name: m.name, items, m };
  if (!items.length) return '';
  const phases = items.map(it => ovUpPhase(mk, it)), left = phases.filter(p => p !== 'done').length, running = phases.indexOf('run') >= 0 || (ovUpAllRunning === mk && left > 0);          // (also between two of Update all's)
  if (!left && ovUpOpen !== mk) { ovUpForget(mk); return ''; }          // all done and the pop-up is closed: the button goes
  const quiet = running || !left, open = ovUpOpen === mk;
  return '<button type="button" class="' + (quiet ? 'ghost ' : '') + 'ov-upbtn" id="ovUpB_' + ovUpDomId(mk) + (narrow ? '_n' : '') + '" aria-haspopup="dialog" aria-expanded="' + (open ? 'true' : 'false') + '" aria-controls="ovUpPop"' +
    ' onclick="event.stopPropagation(); ovUpToggle(\'' + mpJsq(mk) + '\', this)">' + esc(running ? OV_UPD.busy : (left ? OV_UPD.count(left) : OV_UPD.done)) + '</button>';
}
function ovUpForget(mk) {
  if (ovUpAllRunning === mk) return;          // (closed and opened again mid-run: every line is still there)
  delete ovUpHeld[mk];
  Object.keys(ovUpRun).forEach(k => { if (k.split('|')[0] === mk && ovUpRun[k].phase === 'done') delete ovUpRun[k]; });
}
function ovUpCode(t) { return esc(t).replace(/`([^`]*)`/g, '<code>$1</code>'); }
// One line: the name, under it what is on offer (or running, or the failure), and at the right end its button, its bar or "✓ Updated".
function ovUpLine(mk, it) {
  const r = ovUpState(mk, it), ph = r.phase;
  let sub, act = '';
  if (ph === 'run') {
    sub = r.note ? '<span class="ov-upv">' + ovUpCode(mpWarnPlain(r.note)) + '</span>' : '<span class="ov-upv">' + ovUpCode(OV_UPD.running(it.version)) + '</span>';
    if (r.pct === 'indet') act = '<div class="lm-bar uc-indet"><i></i></div>';
    else if (typeof r.pct === 'number') act = '<div class="lm-bar"><i style="width:' + Math.max(0, Math.min(100, r.pct)) + '%"></i></div>';
  } else if (ph === 'done') {
    sub = '<span class="ov-upv">' + ovUpCode(OV_UPD.finished(it.version)) + '</span>';
    act = '<span class="ov-updone">' + esc(OV_UPD.done) + '</span>';
  } else {
    sub = ph === 'fail' ? mpWarn(r.fail, { tag: 'span', cls: 'lm-warn ov-upv' }) : '<span class="ov-upv">' + ovUpCode(OV_UPD.out(it.version)) + '</span>';
    act = '<button type="button" onclick="ovUpStart(\'' + mpJsq(mk) + '\', \'' + mpJsq(it.key) + '\')"' + (ovUpAllRunning === mk ? ' disabled' : '') + '>' + esc(OV_UPD.update) + '</button>';
  }
  return '<div class="ov-upitem"><div class="ov-upt"><b>' + esc(it.what) + '</b>' + sub + '</div><div class="ov-upact">' + act + '</div></div>';
}
function ovUpPopHtml(mk) {
  const g = ovUpBy[mk];
  if (!g) return '';
  const waiting = g.items.filter(it => ['wait', 'fail'].indexOf(ovUpPhase(mk, it)) >= 0).length;
  const allDone = g.items.every(it => ovUpPhase(mk, it) === 'done');          // (2026-12-05, the director: once everything is updated, Update all goes)
  const all = ovUpAllShown && !allDone ? '<div class="ov-upall"><button type="button" class="ghost" onclick="ovUpAll(\'' + mpJsq(mk) + '\')"' + (ovUpRunning() || ovUpAllRunning || waiting < 1 ? ' disabled' : '') + '>' + esc(OV_UPD.all) + '</button></div>' : '';
  return '<div class="ov-pophead"><b id="ovUpTitle">' + esc(OV_UPD.title(g.name)) + '</b><button type="button" class="mp-x" title="' + esc(OV_UPD.close) + '" aria-label="' + esc(OV_UPD.close) + '" onclick="ovUpClose(true)">×</button></div>' +
    g.items.map(it => ovUpLine(mk, it)).join('') + all;
}
// The open pop-up's button: the visible one of the row's two (the wide cell's, or the narrow row's).
function ovUpAnchor(mk) {
  const ids = ['ovUpB_' + ovUpDomId(mk), 'ovUpB_' + ovUpDomId(mk) + '_n'];
  for (const id of ids) { const b = document.getElementById(id); if (b && b.getBoundingClientRect) { const r = b.getBoundingClientRect(); if (r.width || r.height) return b; } }
  return document.getElementById(ids[0]);
}
// Right-aligned under the button with a 6 px gap, never over it: near the bottom of the window it opens above the button instead.
function ovUpPlace() {
  const p = document.getElementById('ovUpPop'), b = ovUpOpen ? ovUpAnchor(ovUpOpen) : null;
  if (!p || !b || !b.getBoundingClientRect) return;
  const rb = b.getBoundingClientRect(), w = p.offsetWidth || 384, h = p.offsetHeight || 160, vw = window.innerWidth || 1200, vh = window.innerHeight || 800;
  let top = rb.bottom + 6;
  if (top + h > vh - 8 && rb.top - h - 6 >= 8) top = rb.top - h - 6;
  p.style.top = top + 'px'; p.style.left = Math.max(8, Math.min(rb.right - w, vw - w - 8)) + 'px';
}
function ovUpRedraw() {
  if (typeof ovRepaintSoft === 'function') ovRepaintSoft();          // (the row's button; ovPaint draws the open pop-up again too)
  else ovUpDraw();
}
function ovUpDraw() {
  const p = document.getElementById('ovUpPop');
  if (!p) return;
  if (!ovUpOpen || !ovUpBy[ovUpOpen] || !ovUpAnchor(ovUpOpen)) { if (ovUpOpen) ovUpClose(false); return; }
  p.innerHTML = ovUpPopHtml(ovUpOpen);
  ovUpPlace();
}
function ovUpToggle(mk, btn) {
  if (ovUpOpen === mk) { ovUpClose(false); return; }
  if (ovUpOpen) ovUpClose(false);
  const g = ovUpBy[mk], p = document.getElementById('ovUpPop');
  if (!g || !p) return;
  ovUpOpen = mk;
  ovUpAllShown = ovUpAllRunning === mk || g.items.filter(it => ovUpPhase(mk, it) !== 'done').length >= 2;
  p.hidden = false;
  if (btn && btn.setAttribute) btn.setAttribute('aria-expanded', 'true');
  ovUpDraw();
}
function ovUpClose(back) {
  const mk = ovUpOpen, p = document.getElementById('ovUpPop');
  if (!mk) return;
  const b = ovUpAnchor(mk);
  ovUpOpen = null; ovUpAllShown = false;
  if (p) { p.hidden = true; p.innerHTML = ''; }
  ovUpForget(mk);          // the finished lines go with the pop-up (and the button, once nothing is left)
  if (ovLast) ovRepaint();
  const b2 = ovUpAnchor(mk) || b;
  if (back && b2 && b2.focus) b2.focus();
}
if (typeof document !== 'undefined' && document.addEventListener && !(typeof window !== 'undefined' && window.__ovUpKeys)) {
  if (typeof window !== 'undefined') window.__ovUpKeys = true;
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && ovUpOpen) ovUpClose(true); });
  document.addEventListener('click', e => { if (ovUpOpen && !(e.target && e.target.closest && (e.target.closest('#ovUpPop') || e.target.closest('.ov-upbtn')))) ovUpClose(false); });
  if (typeof window !== 'undefined' && window.addEventListener) { window.addEventListener('scroll', () => { if (ovUpOpen) ovUpPlace(); }, true); window.addEventListener('resize', () => { if (ovUpOpen) ovUpPlace(); }); }
}
function ovMachRest(m, runs, uc, jump) {
  const act = '<div class="ov-ucwrap" onclick="event.stopPropagation()"><div class="ov-ucslot' + (uc ? ' ov-ucwide' : '') + '">' + uc + '</div><span class="ov-chev" aria-hidden="true" onclick="ovGo(' + jump + ')">›</span></div>';
  return '<td class="ov-clip' + (m.updating ? ' soft' : '') + '">' + runs + '</td><td class="ov-ucc" onclick="event.stopPropagation()">' + act + '</td>';
}
// A Courier too old to update from here: a real problem, so it is a line of the device's list (there is nothing to press: it is updated on that device once).
function ovCourierTooOld(m) {
  if (!m.id || m.updating || typeof ucDev !== 'function') return false;
  if (typeof ucEnsure === 'function') ucEnsure();
  const d = ucDev(m.id);
  return !!(d && ucPkgBuild() !== null && ucBehind(d) && !d.canUpdate && d.reported !== false);
}
function ovMachines(d) {
  const upN = typeof ucBehindCount === 'function' ? ucBehindCount() : 0, cols = 8;
  ovUpBy = {};
  ovThingActs = [];
  let h = '<div class="sk-card" id="ovMachinesCard"><div class="sk-ch"><h3 class="sk-ct" id="ovMachines">Machines</h3><span class="sk-count">' + (d.machines || []).length + '</span><span class="lc-grow"></span>' + (typeof ucAllBtn === 'function' ? ucAllBtn(upN) : '') + '</div><div class="ov-scroll ov-machscroll"><table class="ov-table ov-grid ov-machtable"><colgroup><col class="c-mach"><col class="c-mst"><col class="c-cpu"><col class="c-ram"><col class="c-mem"><col class="c-temp"><col class="c-runs"><col class="c-uc"></colgroup><tr><th>Machine</th><th>Status</th>' +
    '<th class="num ov-cpu">CPU</th><th class="num ov-ram">Memory</th><th class="num">VRAM in use</th><th class="num">GPU temp</th><th>Running here</th><th class="ov-ucc"></th></tr>';          // (always eight columns and fixed widths: nothing moves while a device answers, updates or goes quiet)
  (d.machines || []).forEach(m => {
    const uc = ovUpBtn(m, false);
    ovJumps.push({ to: 'speeds', machine: m.name });
    const jump = ovJumps.length - 1;
    const things = ovThings(m), runs = ovLayers(m, things);          // (an update waiting is the button, never a warning)
    const look = m.level === 'ok' && things.some(t => t.level === 'warn' || t.level === 'bad');          // (a warning only this page knows: the status says so too)
    const shown = look ? Object.assign({}, m, { level: 'warn', word: m.word === 'Online' ? 'Needs a look' : m.word }) : m;
    h += '<tr class="ov-go" onclick="ovGo(' + jump + ')"' + (m.id ? ' data-pc="' + esc(m.id) + '"' : '') + '><td class="ov-mcell"><span class="ov-mname" title="' + esc(m.name) + '"><b>' + esc(m.name) + '</b>' + (m.sub ? '<span class="sk-tag" title="' + esc(m.sub) + '">' + esc(m.sub) + '</span>' : '') + '</span></td>' + ovMachStatus(shown) +
      (m.updating ? '' : ovMachFigs(m) + '<td class="num">' + (m.memory ? ovBarFig(m.memory, m.memPct) : ovDash(OV_DASH.off)) + '</td>' + ovMachTemp(m)) +          // (updating: the Status cell covers these five)
      ovMachRest(m, runs, uc, jump) + '</tr>';
    if (uc) h += '<tr class="ov-uc"><td colspan="' + cols + '"><div class="ov-ucslot">' + ovUpBtn(m, true) + '</div></td></tr>';          // (narrow windows only: the same button under the device, when the action cell is hidden)
  });          // (a device's warnings sit in its Running here list: no row is ever added between devices or under the card, director 2026-12-03)
  return h + '</table></div></div>';
}
const OV_STATUS_ICON =   // (one definition: the Speeds tables use it too, speeds_kinds_ui.py)
   '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg>';          // Activity (pulse): opens the row's status page
// A name without its bracket words ("Voice (Breeze, Most natural)" -> "Voice"), and those words.
function ovBare(name) { const m = /^(.*?)\s*\(([^)]*)\)\s*$/.exec(String(name || '')); return m && m[1] ? m[1] : String(name || ''); }
function ovTagOf(name) { const m = /^(.*?)\s*\(([^)]*)\)\s*$/.exec(String(name || '')); return m && m[1] ? m[2] : ''; }
function ovCalled(r) { return r.model || ovBare(r.name); }          // the voice and decision rows say the model they run; every other row its name
const OV_CLOUD = '<svg class="ov-cloud" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" role="img" aria-label="Cloud"><title>Cloud</title><path d="M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z"/></svg>';
function ovWhereHtml(location) { const m = /^(.*?) \(cloud\)$/.exec(String(location || '')); return m ? OV_CLOUD + esc(m[1]) : esc(location); }
// Purpose: one task shows its word; more than one is the shared layers icon with the count, its list split by how the row serves each task (a click keeps it open).
const OV_ROLES = [['first', 'First choice'], ['turns', 'Takes turns'], ['fastest', 'Chooses fastest'], ['backup', 'Backup']];
function ovPurpose(r) {
  const t = r.tasks || [];
  if (t.length < 2) { const w = t.length ? t[0].task : r.purpose; return w ? '<span title="' + esc(w) + '">' + esc(w) + '</span>' : ovDash(OV_DASH.none); }
  const items = [];
  OV_ROLES.forEach(role => {
    const mine = t.filter(x => x.role === role[0]);
    if (!mine.length) return;
    items.push({ group: role[1] + ' · ' + mine.length });
    mine.forEach(x => items.push({ text: x.task + (x.note ? ' · ' + x.note : ''), plain: true }));
  });
  const title = ovCalled(r) + ' · ' + t.length + ' tasks';
  return lpLayers(title, items, { fixed: true, pin: 'tasks:' + r.key, count: t.length, label: title });
}
function ovModelRow(r0, tag) {
  const r = ovShape(r0), name = ovCalled(r);
  ovJumps.push({ to: 'speeds', model: String(r.key).replace(/^(voice|decisions):.*$/, '$1') });          // (a spare copy on another device has the service's own Status page)
  const acts = ovActCell(r), go = ovJumps.length - 1;
  const open = (acts ? '<span class="ov-actsep" aria-hidden="true"></span>' : '') + '<button type="button" class="ov-statbtn" aria-label="Status" title="Status" onclick="ovGo(' + go + ')">' + OV_STATUS_ICON + '</button>';
  const num = v => v === null || v === undefined ? ovDash(OV_DASH.off) : (v === 0 ? '<span class="ov-zero" title="' + esc(OV_DASH.quiet) + '">0</span>' : esc(v));
  return '<tr><td class="ov-one" title="' + esc(r.line || name) + '"><b>' + esc(name) + '</b>' + (tag ? '<span class="ov-tag">' + esc(tag) + '</span>' : '') + '</td><td class="ov-purp soft">' + ovPurpose(r) + '</td><td class="ov-one soft" title="' + esc(r.location) + '">' + ovWhereHtml(r.location) +
    '</td>' + ovStatusCell(r) + '<td class="num">' + num(r.requests) + '</td><td class="num">' + num(r.backupUsed) + '</td><td class="num">' +
    (r.lastReply ? esc(r.lastReply) : '<span class="ov-zero">' + ovDash(OV_DASH.quiet) + '</span>') + '</td><td class="ov-act"><div class="ov-actrow"><span class="ov-resslot">' + (ovFail[r.key] || ovTestMsg[r.key] ? ovStatusNote(r) : '') + '</span><span class="ov-btns">' + acts + open + '</span></div></td></tr>';
}
// Only what is in use (the server's `listed`), problems first. Two rows that would read the same name and location keep their bracket word.
function ovModelsBody(d) {
  const rows = ((d.v2 || {}).models || []).filter(r => r.listed);
  rows.sort((a, b) => (b.problem ? 1 : 0) - (a.problem ? 1 : 0));
  if (!rows.length) {
    ovJumps.push({ to: 'setup' }); ovJumps.push({ to: 'routing' });
    const link = (i, word) => '<a class="lm-link" role="button" tabindex="0" onclick="ovGo(' + i + ')" onkeydown="if(event.key===\'Enter\'||event.key===\' \'){event.preventDefault();ovGo(' + i + ');}">' + word + '</a>';
    return '<div class="ov-nothing">Nothing is in use yet. Add an AI on ' + link(ovJumps.length - 2, 'Providers') + ', then give it tasks on ' + link(ovJumps.length - 1, 'Routing') + '.</div>';
  }
  const read = {};
  rows.forEach(r => { const k = ovCalled(r) + '|' + r.location; read[k] = (read[k] || 0) + 1; });
  const body = rows.map(r => ovModelRow(r, read[ovCalled(r) + '|' + r.location] > 1 ? ovTagOf(r.name) : '')).join('');
  return '<div class="ov-scroll"><table class="ov-table ov-grid ov-modtable"><colgroup><col class="c-name"><col class="c-purp"><col class="c-loc"><col class="c-stat"><col class="c-n"><col class="c-bu"><col class="c-last"><col class="c-go"></colgroup><tr><th>Name</th><th>Purpose</th><th>Location</th><th>Status</th><th class="num">Requests</th><th class="num">Backup used</th><th class="num">Last reply</th><th></th></tr>' + body + '</table></div>';
}
// One AI of the Backups table: its live dot and name. A dot that is not green opens the pop-over that service has on this page (or its provider's page, where that is all there is to say).
function ovStep(d, s) {
  if (!s) return '<span class="soft">-</span>';
  const name = s.name + (s.which ? ' · ' + s.which : ''), r = ((d.v2 || {}).models || []).find(x => x.key === s.key);
  const body = ovDot(r ? r.level : s.level) + esc(name);
  if (!r || r.level === 'ok') return '<span title="' + esc(name + (r && r.word ? ': ' + r.word : '')) + '">' + body + '</span>';
  if (ovRepeatOnly(r)) {
    const fix = ovFixProvider(r);
    if (fix) return '<button type="button" class="ov-stbtn" title="' + esc(r.word) + '" onclick="goProviderKey(\'' + mpJsq(fix) + '\')">' + body + '</button>';
    return ovStatusPop(r, [], body);
  }
  return ovStatusPop(r, ovRowIssues(r), body);
}
const OV_BAK_SHOWN = 8;
let ovBakAll = false;          // "Show all N tasks" stays open across the page's refreshes
function ovBakToggle() { ovBakAll = !ovBakAll; ovRepaint(); }
function ovBackups(d) {
  const all = (d.v2 || {}).backups || [];
  if (!all.length) return '';
  const rows = all.slice().sort((a, b) => (b.problem ? 1 : 0) - (a.problem ? 1 : 0));
  const body = (ovBakAll ? rows : rows.slice(0, Math.max(OV_BAK_SHOWN, rows.filter(x => x.problem).length))).map(x => {
    const rest = x.steps.slice(3), names = rest.map(s => s.name + (s.which ? ' · ' + s.which : '')).join(', ');
    return '<tr><td title="' + esc(x.task) + '"><b>' + esc(x.task) + '</b>' + (x.how ? '<span class="ov-how">' + esc(x.how) + '</span>' : '') + '</td><td>' + ovStep(d, x.steps[0]) + '</td><td>' + ovStep(d, x.steps[1]) + '</td><td>' + ovStep(d, x.steps[2]) +
      (rest.length ? '<span class="ov-plus" tabindex="0" title="' + esc(names) + '" aria-label="' + esc(names) + '">+' + rest.length + ' more</span>' : '') + '</td></tr>';
  }).join('');
  const shown = Math.max(OV_BAK_SHOWN, rows.filter(x => x.problem).length);
  return '<div class="sk-card ov-bakcard" id="ovBackupCard"><div class="sk-ch"><h3 class="sk-ct" id="ovBackups">Backups</h3></div><div class="ov-scroll"><table class="ov-table ov-grid ov-baktable"><colgroup><col class="c-task"><col><col><col></colgroup><tr><th>Task</th><th>First choice</th><th>Backup 1</th><th>Backup 2</th></tr>' + body + '</table></div>' +
    ovMoreLink(rows.length, shown, ovBakAll, 'ovBakToggle', 'tasks').replace('class="ov-more"', 'class="ov-more ov-bakmore"') + '</div>';
}
function ovModels(d) {
  if (!d.v2) return '';
  return '<div class="sk-card" id="ovModelsCard"><div class="sk-ch"><h3 class="sk-ct" id="ovModels">Models and services</h3></div><div id="ovModelsBody">' + ovModelsBody(d) + '</div></div>' + ovBackups(d);
}
// A short list with one link under it that opens the rest and closes it again: "Show all {n} {things}" / "Show fewer". Shared, so any list on the page can use it.
function ovMoreLink(total, shown, expanded, fn, things) {
  if (total <= shown) return '';
  return '<div class="ov-more"><a class="lm-link" role="button" tabindex="0" onclick="' + fn + '()" onkeydown="if(event.key===\'Enter\'||event.key===\' \'){event.preventDefault();' + fn + '();}">' + (expanded ? 'Show fewer' : 'Show all ' + total + ' ' + things) + '</a></div>';
}
// What else needs a look (the NVIDIA driver, the memory guard, the Skyrim folder, a device that is off): lines that are not a service's own failures, which a row's Status pop-over says.
function ovAttention(d) {
  const said = {};
  for (const l of ((d.v2 || {}).lines || [])) said[l.name] = true;
  const a = (d.attention || []).filter(x => !said[x.name] && x.host === undefined);          // (a line about a service on a machine is in the Machines table)
  // (SkyrimNet's voice way not matching the Voice tab's choice is on the SkyrimNet row now, ovSkyrimNet: its empty reserved line here was the blank gap above the figures, 2026-12-04)
  if (!a.length) return '';
  return '<div class="ov-look" id="ovLook">' + a.map(x => {
    ovJumps.push(x.tab || { to: 'local' });
    const go = ovJumps.length - 1;
    let btn = '';
    if (x.action) { ovActs.push({ key: x.key, action: x.action, state: 'stopped' }); btn = ' <button class="primary" onclick="event.stopPropagation(); ovStart(' + (ovActs.length - 1) + ')">' + esc(x.action.label) + '</button>'; }
    const how = x.help ? ' <span class="hp-how"><a data-help="' + esc(x.help) + '" onclick="event.stopPropagation(); openHelp(this.dataset.help)">How?</a></span>' : '';
    return '<div onclick="ovGo(' + go + ')"><div class="ov-lookline"><b>' + esc(x.name) + '</b>' + (x.line ? mpWarn(x.line, { tag: 'span', err: x.level === 'bad', after: how + btn }) : how + btn) + '</div>' + ovDriverSteps(x) + '</div>';
  }).join('') + '</div>';
}
// The SkyrimNet connection card: the one documented address for each feature, and a dot from SkyrimNet's own saved settings (skyrimnet_urls.py; the server's d.snUrls).
const OV_URLS = [
  { key: 'chat', name: 'Chat', where: 'In SkyrimNet, open <b>AI &gt; Providers</b>, open <b>MultiProxy</b>' },
  { key: 'decisions', name: 'Decisions', where: 'In SkyrimNet, open <b>AI &gt; Providers</b>, open <b>MultiProxy Decisions</b>' },
  { key: 'voice', name: 'Voice', where: 'In SkyrimNet, open <b>Voice &gt; Text-to-Speech</b>, open <b>OpenAI-Compatible</b>' },
  { key: 'stt', name: 'Speech to text', where: 'In SkyrimNet, open <b>Voice &gt; Speech-to-Text</b>, open <b>External Whisper</b>' },
];
function ovUrls(d) {
  const u = d.snUrls;
  if (!u || !OV_URLS.some(r => (u[r.key] || {}).state === 'bad')) return '';          // only when a URL is wrong: green and grey alone are silence (director, 2026-12-01)
  const key =(lvl, w) => '<span>' + ovDot(lvl) + w + '</span>';
  let h = '<div class="ov-urls" id="ovUrls"><div class="ov-urls-top"><div class="ov-urls-eye"><span class="nt-eyebrow">SkyrimNet connection</span><span class="ov-urls-key">' +
    key('ok', 'Connected') + key('bad', 'Wrong URL') + key('off', 'Not used') + '</span></div><h3 class="ov-urls-h">Check your SkyrimNet URLs</h3>' +
    '<p class="ov-urls-sub">A red dot means the wrong URL is saved. Copy each URL below into its SkyrimNet menu on the right.</p></div><div class="ov-urls-rows">';
  for (const r of OV_URLS) {
    const x = u[r.key] || {};
    const lvl = x.state === 'ok' ? 'ok' : x.state === 'bad' ? 'bad' : 'off';
    const tip = lvl === 'bad' ? 'Wrong URL saved · SkyrimNet currently has ' + (x.has || '(empty)') + '.' : lvl === 'ok' ? 'Connected' : 'Not used';
    h += '<div class="ov-urow" data-k="' + esc(r.key) + '"><span title="' + esc(tip) + '">' + ovDot(lvl) + '</span><span class="ov-un">' + esc(r.name) + '</span>' + (x.address ? (typeof mpPill === 'function' ? mpPill(x.address) : '<code>' + esc(x.address) + '</code>') : '<span></span>') + '<span class="ov-uw">' + r.where + '</span></div>';
  }
  return h + '</div></div>';
}
function ovSkyrimNet(d) {
  const s = d.skyrimnet;
  let left = '', warns = '';
  ovStatusShown = [];
  if (s) {
    ovJumps.push({ to: 'settings', section: 'skyrimnet' });
    const sw = s.line || (s.connected ? 'Connected in-game' : 'Waiting for SkyrimNet');
    left = '<div class="ov-sn" title="' + esc('SkyrimNet ' + sw) + '" onclick="ovGo(' + (ovJumps.length - 1) + ')">' + ovDot(s.connected ? 'ok' : 'off') + '<b>SkyrimNet</b> ' + esc(sw) + '</div>';
    if (s.preset) ovStatusShown.push(s.preset);
    if (s.preset) { ovJumps.push({ to: 'routing', advanced: true }); left += mpWarn(s.preset, { cls: 'lm-warn ov-sn', attrs: 'onclick="ovGo(' + (ovJumps.length - 1) + ')"' }); }          // SkyrimNet is on the MultiProxy preset but Quick Switch is not set up (preset_flag.py): the flag itself is on the Routing tab, under Advanced
    // A second line in the same card, only while a warning shows (director, 2026-12-04: on the first line it was cut to "...mod isn't installed in ..."). Each warning is one mpWarn line:
    // the short lead-in, then the details, cut with an ellipsis only when the window is narrow, every word on hover.
    // The Skyrim mod missing or out of date (skyrim_mod_check.py, the server's words), with its Open button (steps_ui.py mpModOpenBtn) after it.
    const mod = (d.skyrimMod && d.skyrimMod.line) || '';
    if (mod) ovStatusShown.push(mod);
    if (mod) warns += mpWarn(mod, { cls: 'lm-warn ov-wline ov-modline ov-modwarn', after: typeof mpModOpenBtn === 'function' ? mpModOpenBtn(d.skyrimMod) : '' });
    // SkyrimNet sends its speech the other way than the Voice tab's Standard/Streaming choice (overview._voice_match): under the mod's line when both show, opening the Voice tab
    const vm = d.voiceMatch && d.voiceMatch.line;
    if (vm) ovStatusShown.push(vm);
    if (vm) { ovJumps.push(d.voiceMatch.tab || { to: 'voice' }); warns += mpWarn(vm, { cls: 'lm-warn ov-wline ov-vm', attrs: 'onclick="ovGo(' + (ovJumps.length - 1) + ')"' }); }
  }
  return '<div class="ov-top">' + (left ? '<div class="ov-snwrap">' + left + '</div>' : '<div class="ov-sn"></div>') + ovCheckButton(!!(warns || (s && s.preset))) + (warns ? '<div class="ov-warns">' + warns + '</div>' : '') + '</div>';
}
// The whole page as one string, from the server's answer (pure: the tests run it with made-up answers).
function ovHtml(d) {
  ovJumps = [];
  ovActs = [];
  ovPops = [];
  ovIssueLines = (d.v2 || {}).lines || [];
  return ovSetup(d) + (typeof ovSetMeUp === 'function' ? ovSetMeUp(d) : '') + ovTitle(d) + ovSkyrimNet(d) + ovCheckBox() + ovUrls(d) + ovAttention(d) + ovFigures(d) + ovMachines(d) + ovModels(d);
}
""" + quick_switch_ui.JS + quick_switch_presets_ui.JS + welcome_ui.JS
