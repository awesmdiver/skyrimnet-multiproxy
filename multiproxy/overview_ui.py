"""The Overview tab (2026-10-05), built to design/overview-page-mockup.html as approved: the first thing you see, one look at every machine, model and service.

Everything on the page comes from `GET /stats/overview` (overview.py builds it from what MultiProxy really measures; a figure that cannot be measured is simply not
in it, and this file draws only what is there). The page is five short parts: a row of number tiles, Machines, Models and services, Needs a look (hidden when nothing is
wrong). Above them all sits the Setup box, only while setup is unfinished. Status is a dot and one or two words, nothing else: no icons, pills or coloured boxes.

Live, quietly: the numbers refresh every 5 s while this tab is the one on screen. A refresh that fails keeps the last numbers and shows nothing new; a refresh is skipped
while text is selected in the page or a control in it has focus. Rows keep their width (tabular numbers) so nothing jumps. The strings are plain on purpose.
Everything that came from the server goes through esc() (defined by the Local models card's script, on the same page).
"""

import jump_ui
import quick_switch_ui
import quick_switch_presets_ui
import welcome_ui

TAB_HTML = """<div class="tab active" id="tabOverview" onclick="showMainTab('overview')">Overview</div>"""

PANE_HTML = """
  <div id="paneOverview">
    """ + jump_ui.row("ovJump") + """
    <div id="ovBody"><div class="lm-muted">Reading your setup…</div></div>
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
  .ov-machtable { min-width:65rem }
  .ov-machtable col.c-mach { width:12rem } .ov-machtable col.c-mst { width:12.5rem } .ov-machtable col.c-cpu { width:7.5rem } .ov-machtable col.c-ram { width:12rem } .ov-machtable col.c-mem { width:13rem }
  .ov-machtable col.c-temp { width:6rem } .ov-machtable col.c-uc { width:22rem }          /* (Machine 12rem: "This device" and a name pill like "Area-51" whole, 2026-12-04; the room came from Status, Memory and GPU temp, which keep their longest figure) */
  /* CPU, Memory and GPU temp (2026-12-04, design/mockup-overview-card-look.html, the last revision): fixed columns like VRAM in use, so nothing moves when a device answers, updates
     or goes quiet. When the card is too narrow for all of them (the card's own width, not the window's: Settings > Appearance > page width counts too), CPU and Memory fold into one
     muted line under the status; VRAM in use and GPU temp stay columns. Every row keeps the fold line's room, so the rows stay one height. */
  .ov-machscroll { container-type:inline-size; container-name:ovmach }
  .ov-machtable td.ov-mst { padding-right:22px }          /* a little room between the status and the columns after it */
  .ov-mfold { display:none; font-size:0.8rem; color:var(--muted); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; min-height:1.2em; margin-top:2px }
  @container ovmach (max-width:89.5rem) {
    .ov-machtable { min-width:65.5rem }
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
  .ov-machtable td.ov-mst { overflow:hidden }          /* a device's Status cell: the dot, the word and its warning on one line that never grows */
  .ov-mstline { display:flex; align-items:center; min-width:0; white-space:nowrap }
  .ov-mstline .ov-dot, .ov-mstline .ov-mword { flex:none }          /* the status word stays whole; what follows it (the Updating Courier note) is cut first */
  .ov-mstline .ov-mupd { flex:0 1 auto; min-width:0; overflow:hidden; text-overflow:ellipsis; margin-left:0.35em }          /* "· voice and decisions restart after": on the Updating Courier line, cut with an ellipsis (the hover has it all) */
  .ov-machtable td.ov-mrest { overflow:hidden; white-space:nowrap }          /* Running here and the action cell as one, when the device has a warning: the warning gets the free space between them */
  .ov-mrestline { display:flex; align-items:center; min-width:0; white-space:nowrap; height:2.1rem }          /* the action slot's own height: the row is the same height with or without the warning */
  .ov-mrestline .ov-mruns { flex:none; max-width:40%; overflow:hidden; text-overflow:ellipsis }
  .ov-mrestline .ov-mwarn { flex:0 1 auto; min-width:0; margin-left:12px; overflow:hidden; text-overflow:ellipsis; font-size:0.88rem }
  .ov-mrestline .ov-mmore { flex:none; margin-left:6px }
  .ov-mrestline .ov-ucwrap { flex:1 0 auto; margin-left:12px }
  .ov-machtable td.ov-ucc { width:auto }
  .ov-ucslot { min-height:2.1rem; display:flex; align-items:center; justify-content:flex-end }
  .ov-ucslot .uc-line { width:100%; flex-wrap:nowrap; justify-content:flex-end; min-width:0 }
  .ov-ucslot .uc-line .uc-note { min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap }
  .ov-modtable { min-width:62rem }
  .ov-modtable col.c-name { width:13rem } .ov-modtable col.c-purp { width:11rem } .ov-modtable col.c-loc { width:9rem } .ov-modtable col.c-stat { width:11rem }
  .ov-modtable col.c-n { width:6.5rem } .ov-modtable col.c-last { width:8rem } .ov-modtable col.c-go { width:15rem }
  .ov-grid td.ov-wrap { overflow-wrap:anywhere } .ov-grid td.ov-nw { overflow:hidden; text-overflow:ellipsis; white-space:nowrap }
  .ov-table tr.ov-uc { display:none }          /* narrow screens only (below): the update line under its device */
  .ov-table tr.ov-uc td { padding:0 14px 10px }
  .ov-table tr.ov-uc .uc-line, .ov-table td.ov-ucc .uc-line, .ov-mrestline .uc-line { padding:0 }          /* (.ov-mrestline: the same action slot, in a row with a warning) */
  .ov-table td.ov-ucc { text-align:right; width:1%; white-space:nowrap }          /* the update line and button end the device's own row */
  .ov-table td.ov-ucc .uc-line, .ov-mrestline .uc-line { flex-wrap:nowrap; justify-content:flex-end }
  .ov-table td.ov-ucc .uc-line .lm-bar { flex:0 0 140px; min-width:0 }          /* the bar keeps one line, so the row does not grow while an update runs */
  .ov-table td.ov-ucc .uc-fail { white-space:normal; text-align:left }
  @media (max-width:760px) {
    .ov-table .ov-ucc, .ov-machtable col.c-uc { display:none }
    .ov-mrestline .ov-ucwrap { display:none }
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
  .ov-okmark { display:inline-flex; align-items:center; gap:6px; color:var(--ok-text); transition:opacity 0.4s ease }
  .ov-okmark.gone { opacity:0 }
  .ov-okmark.fresh { animation:ov-okin 0.3s ease }
  .ov-okmark svg { width:16px; height:16px; flex:none }
  @keyframes ov-okin { from { opacity:0 } to { opacity:1 } }
  @media (prefers-reduced-motion:reduce) { .ov-okmark { transition:none } .ov-okmark.fresh { animation:none } }
  @media (width <= 760px) { .ov-okslot { flex:1 1 100%; justify-content:flex-start } }
  .ov-top .ov-sp { flex:0 0 auto; margin-left:auto; white-space:nowrap }
  @media (max-width:760px) { .ov-table { display:block; overflow-x:auto } }

  .ov-titlerow { display:flex; align-items:center; flex-wrap:wrap; gap:8px 16px; margin:0 0 8px }
  .ov-title { font-size:1.25rem; font-weight:600; margin:0 }
  .ov-switch { display:flex; gap:6px }
  .ov-switch button.ov-on { border-color:var(--accent); font-weight:600 }
  .ov-switch button.ov-on:hover, .ov-switch button.ghost:hover { background:transparent }
  @media (width <= 1000px) { .ov-titlerow .ov-legend { order:3; flex:1 1 100%; margin:0 } .ov-titlerow .ov-switch { margin-left:auto } }
  .ov-filters { display:flex; flex-wrap:wrap; align-items:center; gap:8px 16px; margin:0 0 8px }
  .ov-filters input[type=search] { width:14rem }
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
  .ov-pop { position:fixed; z-index:60; inline-size:min(24rem, calc(100vw - 16px)); box-sizing:border-box; background:var(--panel); color:var(--text); border:1px solid var(--line); border-inline-start:3px solid var(--accent); border-radius:10px; padding:10px 14px 12px; box-shadow:0 8px 24px rgba(0,0,0,0.28); font-size:0.88rem; white-space:normal; text-align:start }
  .ov-pop[hidden] { display:none }
  .ov-pophead { display:flex; align-items:center; gap:8px; margin:0 0 6px } .ov-pophead b { flex:1 1 auto; min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap }
  .ov-iss { display:flex; align-items:flex-start; gap:8px; margin:6px 0 }
  .ov-iss .ov-isst { flex:1 1 auto; min-width:0 }
  .ov-cnt { flex:0 0 auto; color:var(--muted); border:1px solid var(--line); border-radius:999px; padding:0 8px; font-size:0.78rem; line-height:1.5 }
  .ov-popact { display:flex; justify-content:space-between; gap:8px; margin:10px 0 0 }
  /* The card look (2026-11-24, design/mockup-overview-card-look.html): the Speeds card, header, count and tag styles (sk-*) and lc-* are reused; only what is new is here */
  .sk-card .ov-table { border:0; border-radius:0; background:transparent }
  .sk-card .ov-table th { background:color-mix(in srgb, var(--text) 4%, var(--panel)); text-transform:uppercase; letter-spacing:0.05em; font-size:0.71rem; font-weight:600 }
  .sk-card .ov-scroll { overflow-x:auto }
  .sk-card .ov-filters { margin:0; padding:10px 16px; background:color-mix(in srgb, var(--text) 4%, var(--panel)); border-bottom:1px solid var(--line) }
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
  .ov-modtable td.ov-one { white-space:nowrap; overflow:hidden; text-overflow:ellipsis }
  .ov-modtable td.num, .ov-modtable th.num { text-align:right; font-variant-numeric:tabular-nums }
  .ov-modtable .ov-zero { color:var(--muted) }          /* a quiet 0 or "-": the theme's grey, not a fade (a fade was 2.29:1 in Parchment) */
  .ov-modtable td.ov-one .sk-tag { margin-left:6px }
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

JS = r"""// ---------------- Overview ----------------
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
// A result or failure sits in the row's Result cell (one line, cut with an ellipsis, full text on hover), so no row ever grows and no column moves.
function ovMsg(m) {
  if (!m) return '';
  if (!m.ok) return mpWarn(m.text, { tag: 'span', err: true, cls: 'ov-msg ov-fail' });          // (a failure: the red lead-in, then the details; full words on hover)
  return '<span class="ov-msg ov-pass" title="' + esc(m.text) + '">' + esc(m.text) + '</span>';
}
// What the Result cell says: a failure or test result when there is one, else how many requests failed in the last hour (only when some did).
function ovStatusNote(r) {
  const m = ovFail[r.key] ? { ok: false, text: ovFail[r.key] } : ovTestMsg[r.key];
  if (m) return ovMsg(m);
  return r.failed ? '<span class="ov-msg soft" title="' + esc(r.failed + ' failed in the last hour') + '">' + esc(r.failed + ' failed') + '</span>' : '';
}
// Online providers that are ready but not used yet: one closed section (its state is remembered in this browser; a failed read just shows it closed).
// A program the player hid on Other devices (one remembered choice per device, shared with that page) is not listed here while it is not running; "Show hidden programs" there brings it back here too.
function ovHiddenRow(r) {
  const m = /^engine:([^\/]+)\/(.+)$/.exec(r.key || '');
  if (!m || r.state === 'running' || typeof opHiddenGet !== 'function') return false;
  return !!opHiddenGet()[m[1] + '|' + m[2]] && !(typeof opShowHidden !== 'undefined' && opShowHidden[m[1]]);
}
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
  return ovOkSlot(warned) + '<button class="ghost ov-ck"' + (c.busy ? ' disabled' : '') + ' onclick="ovCheckRun()">' + esc(c.busy ? OV_CHECK_WORDS.busy : OV_CHECK_WORDS.button) + '</button>';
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
  if (t.provider && typeof selectProvider === 'function') { try { selectProvider(t.provider); } catch (e) {} }
  if (t.model && typeof skOpenModel === 'function') skOpenModel(t.model);
  if (t.task && typeof skOpenTask === 'function') skOpenTask(t.task);
  if (t.tokens && typeof skOpenTokens === 'function') skOpenTokens();
  if (t.failpage && typeof skOpenFailures === 'function') skOpenFailures(t.failpage.kind, t.failpage.window);
  if (t.chars && typeof skOpenCharacters === 'function') skOpenCharacters(t.chars.window);
  if (t.machine && typeof skOpenMachineFrom === 'function') skOpenMachineFrom(t.machine);
  if (t.row !== undefined && typeof dcGoRow === 'function') dcGoRow(t.row);              // the Decisions tab opens with that device's row in view
  if (t.scroll) setTimeout(() => { const el = document.getElementById(t.scroll); if (el && el.scrollIntoView) el.scrollIntoView({ block: 'start' }); }, 60);
}
function ovContinueSetup() { if (typeof openGetStarted === 'function') openGetStarted(); }

// The Overview's body and the Quick switch tab's card are one draw (ovPaint): what is being used in either one keeps the page as it is.
function ovBoxes() { return ['ovBody', 'qsCardBox'].map(id => document.getElementById(id)).filter(Boolean); }
function ovPaint(d) {
  const b = document.getElementById('ovBody');
  if (b) b.innerHTML = ovHtml(d);          // (ovHtml starts the button numbers over; the card is drawn straight after, so both use numbers from this one draw)
  const q = document.getElementById('qsCardBox');
  if (q) q.innerHTML = qsCard(d);
  ovPopRestore();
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
// The words are the ones in design/words-overview-and-speeds-decided.md. Filters and the window are remembered in this browser (a failed read just uses the defaults).
let ovWin = (function () { try { return localStorage.getItem('ovWindow') === 'today' ? 'today' : 'hour'; } catch (e) { return 'hour'; } })();
let ovF = (function () {
  let o = {};
  try { o = JSON.parse(localStorage.getItem('ovFilters') || '{}') || {}; } catch (e) {}
  return { show: ['active', 'setup', 'all'].indexOf(o.show) >= 0 ? o.show : 'setup', type: o.type || '', where: o.where || '', q: '', tq: '', allTasks: false };
})();
function ovFSave() { try { localStorage.setItem('ovFilters', JSON.stringify({ show: ovF.show, type: ovF.type, where: ovF.where })); } catch (e) {} }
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
  if (own.length) return own.map(x => ({ text: x.text, count: x.count, link: x.link, level: x.level }));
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
// The dot and word as a small button with its pop-over (also used by the Quick Switch rows: `at` is then a fixed number, so its ids never collide with the table's)
function ovStatusPop(r, issues, at) {
  const body = ovDot(r.level) + esc(r.word);
  let i;
  if (at === undefined) { ovPops.push(r.key); i = ovPops.length - 1; } else i = at;
  const isOpen = ovPopOpen && ovPopOpen.i === i;
  const iss = issues.map(x => {
    let act = '';
    if (x.link) { ovJumps.push(x.link.tab); act = '<button type="button" class="ghost" onclick="ovPopClose(); ovGo(' + (ovJumps.length - 1) + ')">' + esc(x.link.label) + '</button>'; }
    return '<div class="ov-iss"><div class="ov-isst">' + mpWarn(x.text, { cls: 'lm-warn', err: x.level === 'bad' }) + (act ? '<div class="ov-popact">' + act + '</div>' : '') + '</div>' + (x.count ? '<span class="ov-cnt" title="' + esc(x.count + (x.count === 1 ? ' failure' : ' failures')) + '">' + esc(x.count) + '</span>' : '') + '</div>';
  }).join('');
  return '<span class="ov-stwrap" onmouseenter="ovPopHover(' + i + ')" onmouseleave="ovPopLeave(' + i + ')" onfocusout="ovPopFocusOut(event, ' + i + ')">' +
    '<button type="button" class="ov-stbtn" id="ovSB' + i + '" aria-expanded="' + (isOpen ? 'true' : 'false') + '" aria-controls="ovPop' + i + '" aria-haspopup="dialog" onfocus="ovPopFocus(' + i + ')" onclick="ovPopClick(' + i + ')">' + body + '</button>' +
    '<div class="ov-pop" id="ovPop' + i + '" role="dialog" aria-label="' + esc(r.name + ': ' + r.word + ', what is wrong') + '"' + (isOpen ? '' : ' hidden') + '>' +
    '<div class="ov-pophead">' + ovDot(r.level) + '<b>' + esc(r.name) + ' \u00b7 ' + esc(r.word) + '</b><button type="button" class="ghost" onclick="ovPopClose(true)">Close</button></div>' + iss + '</div></span>';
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
// Running here: only the stacked-layers icon with a count; the list is the hover (fixed in place, so the card never clips it). A device with no list keeps its words.
function ovLayers(m) {
  const items = (m.runsList || []).filter(x => x !== 'MultiProxy' && x !== 'Models off here');
  if (!items.length) return m.runs ? '<span' + (m.updating ? ' class="soft"' : '') + ' title="' + esc(m.runs) + '">' + esc(m.runs) + '</span>' : ovDash(OV_DASH.none);
  return lpLayers('Running on ' + m.name + ' (' + items.length + ')', items, { fixed: true, cls: m.updating ? 'soft' : '' });          // (the one shared icon and list, layers_pop_ui.py)
}
// A device's Status cell: the dot and the word, then its warnings on the same line (the warning sign and the first one, cut with an ellipsis; "+N" when there are more; every one in full on hover and focus). The row never grows.
// `warns` are already made safe (the page's notes go through esc; a Courier update notice comes made safe).
function ovMachStatus(m, warns) {
  const head = ovDot(m.level) + '<span class="ov-mword">' + esc(m.word) + '</span>';
  if (m.updating) return '<td class="ov-mst ov-mstupd" colspan="5"' + (m.updNote ? ' title="' + esc(m.word + ' · ' + m.updNote) + '"' : '') + '><div class="ov-mstline">' + head +
    (m.updNote ? '<span class="soft ov-mupd">· ' + esc(m.updNote) + '</span>' : '') + '</div>' + ovMachFold(m) + '</td>';          // (2026-12-04, test42: while it updates the figure cells are empty, so the Status cell runs across them and "Updating Courier · voice and decisions restart after" shows whole; the columns keep their widths, so nothing moves. Cut with an ellipsis only on a card too narrow even for that, the whole line on hover)
  return '<td class="ov-mst"' + (warns.length ? '' : ' title="' + esc(ovStatusTip(m.word)) + '"') + '><div class="ov-mstline">' + head + '</div>' + ovMachFold(m) + '</td>';
}
// CPU, Memory and GPU temp (2026-12-04): a figure the device measured, or an empty cell (offline, updating, an older Courier's CPU, a card that gives no temperature). No colour for a
// high figure: it is a figure, not a verdict. The bar is VRAM in use's own.
function ovBarFig(text, pct) {
  if (!text) return '';
  return esc(text) + (pct != null ? '<span class="ov-membar" role="img" aria-label="' + pct + ' percent"><i style="width:' + pct + '%"></i></span>' : '<span class="ov-membar ov-nobar" aria-hidden="true"></span>');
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
// A device's warnings: the warning sign and the first one, then "+N" when there are more. The line runs across the row's free space, from what runs there to the button (2026-12-03:
// the Status column alone cut "MSI is busy" off mid-word); the whole text shows on hover only when it does not fit (ovFitTip); a screen reader always gets all of it.
function ovMachWarn(warns) {
  const all = warns.map(w => String(w).replace(/`/g, '')).join(' • ');
  return mpWarn(String(warns[0]).replace(/`([^`]*)`/g, '<code class="mp-wl-v">$1</code>'), { tag: 'span', html: true, cls: 'lm-warn ov-mwarn', title: '', attrs: 'tabindex="0" data-full="' + all + '" aria-label="' + all + '" onmouseenter="ovFitTip(this)" onfocus="ovFitTip(this)"' }) +
    (warns.length > 1 ? '<span class="sk-tag ov-mmore" tabindex="0" title="' + all + '" aria-label="' + all + '">+' + (warns.length - 1) + '</span>' : '');
}
function ovFitTip(el) { const t = (el.querySelector && el.querySelector('.mp-wl-text')) || el; el.title = t.scrollWidth > t.clientWidth + 1 ? el.getAttribute('data-full') : ''; }
// The Running here cell and the action cell. With a warning they are one cell over the same two columns (so nothing moves): what runs there, the warning across the free space, the button at the right end.
function ovMachRest(m, warns, uc, jump) {
  const runs = ovLayers(m);
  const act = '<div class="ov-ucwrap" onclick="event.stopPropagation()"><div class="ov-ucslot' + (uc ? ' ov-ucwide' : '') + '">' + uc + '</div><span class="ov-chev" aria-hidden="true" onclick="ovGo(' + jump + ')">›</span></div>';
  if (!warns.length) return '<td class="ov-clip' + (m.updating ? ' soft' : '') + '">' + runs + '</td><td class="ov-ucc" onclick="event.stopPropagation()">' + act + '</td>';
  return '<td class="ov-mrest" colspan="2"><div class="ov-mrestline"><span class="ov-mruns' + (m.updating ? ' soft' : '') + '">' + runs + '</span>' + ovMachWarn(warns) + act + '</div></td>';
}
function ovMachines(d) {
  const upN = typeof ucBehindCount === 'function' ? ucBehindCount() : 0, cols = 8;
  const parts = (d.machines || []).map(m => m.id && typeof ucOverviewParts === 'function' ? ucOverviewParts(m.id, m.name, !!m.updating) : { cell: '', notice: '' });          // (the button reads Updating... until this row's Status says "Updating Courier")
  const ucs = (d.machines || []).map((m, i) => m.id && typeof ucOverviewParts === 'function' ? parts[i].cell + (typeof opEngOverviewLine === 'function' ? opEngOverviewLine(m.id, m.engineAt) : '') : '');          // a Courier with an update waiting: the same line and button as the Other devices tab
  let h = '<div class="sk-card" id="ovMachinesCard"><div class="sk-ch"><h3 class="sk-ct" id="ovMachines">Machines</h3><span class="sk-count">' + (d.machines || []).length + '</span><span class="lc-grow"></span>' + (typeof ucAllBtn === 'function' ? ucAllBtn(upN) : '') + '</div><div class="ov-scroll ov-machscroll"><table class="ov-table ov-grid ov-machtable"><colgroup><col class="c-mach"><col class="c-mst"><col class="c-cpu"><col class="c-ram"><col class="c-mem"><col class="c-temp"><col class="c-runs"><col class="c-uc"></colgroup><tr><th>Machine</th><th>Status</th>' +
    '<th class="num ov-cpu">CPU</th><th class="num ov-ram">Memory</th><th class="num">VRAM in use</th><th class="num">GPU temp</th><th>Running here</th><th class="ov-ucc"></th></tr>';          // (always eight columns and fixed widths: nothing moves while a device answers, updates or goes quiet)
  (d.machines || []).forEach((m, i) => {
    const uc = ucs[i];
    ovJumps.push({ to: 'speeds', machine: m.name });
    const warns = (m.notes || []).map(esc).concat(parts[i].warn ? [parts[i].warn] : []);
    h += '<tr class="ov-go" onclick="ovGo(' + (ovJumps.length - 1) + ')"><td class="ov-mcell"><span class="ov-mname" title="' + esc(m.name) + '"><b>' + esc(m.name) + '</b>' + (m.sub ? '<span class="sk-tag" title="' + esc(m.sub) + '">' + esc(m.sub) + '</span>' : '') + '</span></td>' + ovMachStatus(m, warns) +
      (m.updating ? '' : ovMachFigs(m) + '<td class="num">' + (m.memory ? ovBarFig(m.memory, m.memPct) : ovDash(OV_DASH.off)) + '</td>' + ovMachTemp(m)) +          // (updating: the Status cell covers these five)
      ovMachRest(m, warns, uc, ovJumps.length - 1) + '</tr>';
    if (uc) h += '<tr class="ov-uc"><td colspan="' + cols + '">' + uc + '</td></tr>';          // (narrow windows only: the short part, when the action cell is hidden)
  });          // (a device's warnings, a service's and a Courier update's, sit in its own Status cell: no row is ever added between devices or under the card, director 2026-12-03)
  return h + '</table></div></div>';
}
// A row with a problem is never hidden by Show, Type, Location or the search.
function ovKeepRow(r) {
  if (r.problem) return true;
  if (ovF.type && r.kind !== ovF.type) return false;
  if (ovF.where && r.location !== ovF.where) return false;
  if (ovF.q && (r.name + ' ' + r.purpose + ' ' + r.location + ' ' + r.kind).toLowerCase().indexOf(ovF.q.toLowerCase()) < 0) return false;
  const rank = { active: 0, setup: 1, all: 2 };
  return rank[r.tier] <= rank[ovF.show];
}
const OV_STATUS_ICON =   // (one definition: the Speeds tables use it too, speeds_kinds_ui.py)
   '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg>';          // Activity (pulse): opens the row's status page
// A name with a bracket word, "Voice (Breeze, Most natural)", shows the bracket words as small pills.
function ovNameHtml(name) {
  const m = /^(.*?)\s*\(([^)]*)\)\s*$/.exec(String(name || ''));
  if (!m || !m[1]) return '<b>' + esc(name) + '</b>';
  return '<b>' + esc(m[1]) + '</b>' + m[2].split(/\s*[,\u00b7\/]\s*/).filter(Boolean).map(x => '<span class="sk-tag">' + esc(x) + '</span>').join('');
}
// The Purpose cell is one line: the first task, and a "+N tasks" pill when there are more (its hover is the whole list).
function ovPurpose(r) {
  const u = r.uses && r.uses.length ? r.uses : (r.purpose ? [r.purpose] : []);
  if (!u.length) return ovDash(OV_DASH.none);
  const all = u.join(', ');
  return '<span title="' + esc(all) + '">' + esc(u[0]) + '</span>' + (u.length > 1 ? '<span class="sk-tag" tabindex="0" title="' + esc(all) + '" aria-label="' + esc(all) + '">+' + (u.length - 1) + (u.length - 1 === 1 ? ' task' : ' tasks') + '</span>' : '');
}
// An entry that is no job's first choice and only backs jobs up (every task it has says "backup") is drawn in the backup card.
function ovBackupOnly(r) { return !!(r.uses && r.uses.length) && r.uses.every(x => / backup$/.test(String(x))); }
function ovModelRow(r0) {
  if (ovHiddenRow(r0)) return '';
  const r = ovShape(r0);
  ovJumps.push({ to: 'speeds', model: r.key });
  const acts = ovActCell(r), go = ovJumps.length - 1;
  const open = (acts ? '<span class="ov-actsep" aria-hidden="true"></span>' : '') + '<button type="button" class="ov-statbtn" aria-label="Status" title="Status" onclick="ovGo(' + go + ')">' + OV_STATUS_ICON + '</button>';
  const num = v => v === null || v === undefined ? ovDash(OV_DASH.off) : (v === 0 ? '<span class="ov-zero" title="' + esc(OV_DASH.quiet) + '">0</span>' : esc(v));
  return '<tr><td class="ov-one"' + (r.line ? ' title="' + esc(r.line) + '"' : '') + '>' + ovNameHtml(r.name) + '</td><td class="ov-one soft">' + ovPurpose(r) + '</td><td class="ov-one soft">' + esc(r.location) +
    '</td>' + ovStatusCell(r) + '<td class="num">' + num(r.requests) + '</td><td class="num">' + num(r.backupUsed) + '</td><td class="num">' +
    (r.lastReply ? esc(r.lastReply) : '<span class="ov-zero">' + ovDash(OV_DASH.quiet) + '</span>') + '</td><td class="ov-act">' + acts + open + (ovFail[r.key] || ovTestMsg[r.key] ? '<div>' + ovStatusNote(r) + '</div>' : '') + '</td></tr>';
}
function ovModelsBody(d, backup) {
  const rows = ((d.v2 || {}).models || []).filter(r => ovBackupOnly(r) === !!backup).filter(ovKeepRow).slice();
  rows.sort((a, b) => (b.problem ? 1 : 0) - (a.problem ? 1 : 0));
  const body = rows.map(ovModelRow).join('');
  if (!body) return '<div class="lm-muted">' + esc(OV_DASH.none) + '</div>';
  return '<div class="ov-scroll"><table class="ov-table ov-grid ov-modtable"><colgroup><col class="c-name"><col class="c-purp"><col class="c-loc"><col class="c-stat"><col class="c-n"><col class="c-n"><col class="c-last"><col class="c-go"></colgroup><tr><th>Name</th><th>Purpose</th><th>Location</th><th>Status</th><th class="num">Requests</th><th class="num">Backup used</th><th class="num">Last reply</th><th></th></tr>' + body + '</table></div>';
}
function ovSelect(id, label, opts, cur, fn) {
  return '<label class="ov-fl">' + esc(label) + ' <select id="' + id + '" onchange="' + fn + '(this.value)">' + opts.map(o => '<option value="' + esc(o[0]) + '"' + (o[0] === cur ? ' selected' : '') + '>' + esc(o[1]) + '</option>').join('') + '</select></label>';
}
function ovModels(d) {
  const v = d.v2 || {}, rows = v.models || [];
  if (!rows.length) return '';
  const opt = (list) => [['', 'All']].concat(list.map(x => [x, x]));
  const nBak = rows.filter(ovBackupOnly).length;
  let h = '<div class="sk-card" id="ovModelsCard"><div class="sk-ch"><h3 class="sk-ct" id="ovModels">Models and services</h3><span class="sk-count">' + (rows.length - nBak) + '</span></div><div class="ov-filters"><input type="search" id="ovQ" placeholder="Search..." value="' + esc(ovF.q) + '" oninput="ovQSet(this.value)">' +
    ovSelect('ovShow', 'Show:', [['active', 'Active lately'], ['setup', 'Set up'], ['all', 'All']], ovF.show, 'ovShowSet') + ovSelect('ovType', 'Type', opt(v.kinds || []), ovF.type, 'ovTypeSet') +
    ovSelect('ovWhere', 'Location', opt(v.locations || []), ovF.where, 'ovWhereSet') + '</div><div id="ovModelsBody">' + ovModelsBody(d, false) + '</div></div>';
  if (nBak) h += '<div class="sk-card ov-bakcard" id="ovBackupCard"><div class="sk-ch"><h3 class="sk-ct" id="ovBackups">Models and services backup</h3><span class="sk-count">' + nBak + '</span></div><div id="ovBackupBody">' + ovModelsBody(d, true) + '</div></div>';
  return h;
}
function ovModelsRedraw() {
  const b = document.getElementById('ovModelsBody'), k = document.getElementById('ovBackupBody');
  if (b && ovLast) { ovJumps = []; ovActs = []; ovPops = []; b.innerHTML = ovModelsBody(ovLast, false); if (k) k.innerHTML = ovModelsBody(ovLast, true); ovPopRestore(); }
}
function ovQSet(v) { ovF.q = v; ovModelsRedraw(); }
function ovShowSet(v) { ovF.show = v; ovFSave(); ovModelsRedraw(); }
function ovTypeSet(v) { ovF.type = v; ovFSave(); ovModelsRedraw(); }
function ovWhereSet(v) { ovF.where = v; ovFSave(); ovModelsRedraw(); }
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
