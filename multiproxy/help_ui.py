"""The dashboard's "Help" tab (2026-10-01), built to design/dashboard-help-mockup.html. The pages themselves come from
docs/help/help-content.md (see help_content.py); this is only the frame: topic list with a search box, live dots, buttons.
Plain strings in their own file, spliced into multiproxy.py's page, so none of the CSS/JS needs doubled braces.
"""
import tab_desc_ui

HELP_TAB_HTML = """<div class="tab" id="tabHelp" onclick="showMainTab('help')">Help</div>"""

HELP_HOW_LINK = """<span class="hp-how"><a onclick="openHelp('%s')">How do I set this up?</a></span>"""

HELP_CSS = r"""
  /* Help tab (2026-10-01) -- hp-* classes */
  .hp { display:grid; grid-template-columns:230px 1fr; gap:22px; align-items:start }
  .hp-nav { background:var(--panel); border:1px solid var(--line); border-radius:10px; padding:0 14px 14px; position:sticky; top:calc(var(--pin-h, 0px) + 16px); max-height:calc(100vh - var(--pin-h, 0px) - 40px); overflow-y:auto }
  .hp-search { position:sticky; top:0; z-index:2; background:var(--panel); margin:0 -14px 6px; padding:14px 14px 10px; border-bottom:1px solid var(--line) }          /* stays at the top of the list while it scrolls: solid, so the pages never show through */
  .hp-search input { width:100%; box-sizing:border-box; margin:0; font-size:0.82rem }
  .hp-grp { font-size:0.68rem; letter-spacing:0.08em; text-transform:uppercase; color:var(--muted); margin:14px 0 4px }
  .hp-grp:first-of-type { margin-top:4px }
  .hp-nav a { display:flex; align-items:center; gap:8px; padding:5px 8px; border-radius:6px; font-size:0.85rem; color:var(--text); text-decoration:none; cursor:pointer }
  .hp-nav a:hover { background:var(--panel2, var(--line)) }
  .hp-nav a.on { background:color-mix(in srgb, var(--accent) 14%, var(--panel)); color:var(--text) }
  .hp-nav a.sub { padding-left:24px; font-size:0.8rem; color:var(--muted) }
  .hp-nav a.sub.on { color:var(--text) }
  .hp-muted { color:var(--muted); font-size:0.82rem }
  details.hp-grp2, details.hp-tech { border:1px solid var(--line); border-radius:10px; margin:8px 0; background:var(--bg) }
  details.hp-grp2 > summary, details.hp-tech > summary { cursor:pointer; padding:10px 14px; list-style:none }
  details.hp-grp2 > summary::-webkit-details-marker, details.hp-tech > summary::-webkit-details-marker, .hp-phead::-webkit-details-marker { display:none }
  details.hp-grp2 > summary:before, details.hp-tech > summary:before { content:"\25B8"; display:inline-block; width:1.1em; color:var(--muted) }
  details.hp-grp2[open] > summary:before, details.hp-tech[open] > summary:before { content:"\25BE" }
  .hp-gs { color:var(--muted); font-size:0.85rem; margin:2px 0 0 1.1em }
  .hp-prow { border-top:1px solid var(--line) }
  .hp-phead { display:flex; gap:12px; align-items:baseline; padding:8px 14px 8px 28px; cursor:pointer; list-style:none }
  .hp-phead .hp-car { color:var(--muted) }
  .hp-prow[open] .hp-car { display:inline-block; transform:rotate(90deg) }
  .hp-pbody { padding:2px 14px 14px 28px }
  .hp-pl { font-size:0.7rem; letter-spacing:0.06em; text-transform:uppercase; color:var(--muted); margin:10px 0 3px }
  pre.hp-pre { white-space:pre-wrap; word-break:break-word; background:var(--panel); border:1px solid var(--line); border-radius:8px; padding:10px 12px; font-size:0.8rem; line-height:1.5; max-height:340px; overflow:auto; margin:0 }
  details.hp-tech > p { margin:0 14px 10px 28px }
  .hp-fp code { color:var(--muted); font-size:0.78rem; word-break:break-all }
  .hp-dot { width:8px; height:8px; border-radius:50%; background:var(--muted); flex-shrink:0; display:inline-block }
  .hp-dot.ok { background:var(--ok) } .hp-dot.warn { background:var(--warn) }
  .hp-page { background:var(--panel); border:1px solid var(--line); border-radius:10px; padding:24px 28px; min-width:0 }
  .hp-page h2 { font-size:1.2rem; margin:0 0 6px }
  .hp-page h3 { font-size:0.9rem; margin:18px 0 4px; color:var(--accent-text) }
  .hp-page p, .hp-page li { font-size:0.9rem; line-height:1.55 }
  .hp-page ul { padding-left:20px; margin:6px 0 }
  .hp-page ul li { margin:5px 0 }
  .hp-page code { font-family:ui-monospace,Consolas,monospace; font-size:0.82rem; color:var(--accent-text); background:var(--bg); border:1px solid var(--line); border-radius:4px; padding:1px 6px }
  .hp-page a { color:var(--accent-text) }
  .hp-lead { color:var(--muted); font-size:0.95rem !important; margin:0 0 6px }
  .hp-note { color:var(--muted); font-weight:normal }
  .hp-groupnote { color:var(--muted); font-size:0.82rem !important; border-left:2px solid var(--line); padding-left:10px; margin:0 0 12px }
  .hp-cmd { display:flex; gap:8px; align-items:center; background:var(--bg); border:1px solid var(--line); border-radius:6px; padding:8px 10px; margin:6px 0; font-family:ui-monospace,Consolas,monospace; font-size:0.82rem; color:var(--accent-text) }
  .hp-cmd > span { flex:1; overflow-x:auto; white-space:nowrap }
  .hp-mini { font-size:0.68rem !important; padding:1px 7px !important; margin-left:2px }
  .hp-callout { border-left:3px solid var(--warn); background:color-mix(in srgb, var(--warn) 10%, var(--panel)); border-radius:6px; padding:9px 12px; font-size:0.85rem; margin:10px 0 }
  .hp-go { display:flex; gap:8px; flex-wrap:wrap; margin-top:18px; padding-top:14px; border-top:1px solid var(--line) }
  .hp-page table { border-collapse:collapse; width:100%; font-size:0.85rem; margin:8px 0 }
  .hp-page td, .hp-page th { text-align:left; padding:7px 9px; border-bottom:1px solid var(--line); vertical-align:top }
  .hp-page th { color:var(--muted); font-weight:500; font-size:0.78rem }
  .hp-page h4 { font-size:0.74rem; letter-spacing:0.06em; text-transform:uppercase; color:var(--muted); margin:18px 0 4px }
  .hp-page td { overflow-wrap:break-word; font-size:0.82rem }
  .hp-page td:first-child { white-space:nowrap }
  .hp-link { color:var(--accent-text); cursor:pointer; text-decoration:underline }
  /* the Glossary: a split list (the term on the left, the meaning on the right, the full width of the page), with a filter and an A to Z strip that stay at the top */
  .hp-glbar { position:sticky; top:var(--pin-h, 0px); z-index:2; background:var(--panel); display:flex; align-items:center; justify-content:space-between; gap:12px 16px; flex-wrap:wrap; padding:12px 0; margin:6px 0 0; border-bottom:1px solid var(--line) }
  .hp-glbar input { background:var(--bg); color:var(--text); border:1px solid var(--line); border-radius:7px; padding:6px 10px; font:inherit; font-size:0.9rem; width:240px; max-width:100% }
  .hp-alpha { display:flex; flex-wrap:wrap; gap:3px }
  .hp-alpha button { background:transparent; border:1px solid transparent; color:var(--muted); font:inherit; font-size:0.78rem; font-weight:600; width:24px; height:24px; padding:0; border-radius:6px; cursor:pointer }
  .hp-alpha button:hover:not(:disabled) { background:color-mix(in srgb, var(--text) 8%, transparent); color:var(--text) }
  .hp-alpha button:focus-visible { outline:2px solid var(--accent); outline-offset:1px }
  .hp-alpha button:disabled { opacity:0.25; cursor:default }
  .hp-glempty { padding:26px; text-align:center; color:var(--muted) }
  .hp-gl { margin:0 }
  .hp-ge { display:grid; grid-template-columns:240px minmax(0, 1fr); column-gap:24px; align-items:baseline; padding:13px 10px; border-bottom:1px solid var(--line); border-radius:8px; scroll-margin-top:90px }
  .hp-ge:hover { background:color-mix(in srgb, var(--text) 4%, transparent) }
  .hp-ge.hit { background:color-mix(in srgb, var(--accent) 12%, transparent); box-shadow:inset 3px 0 0 var(--accent) }
  .hp-ge[hidden], .hp-ge.none { display:none }
  .hp-gl dt { font-weight:600; color:var(--text); line-height:1.4; margin:0 }
  .hp-gl dt .hp-note { display:block; width:fit-content; margin-top:4px; padding:1px 9px; border-radius:99px; border:1px solid var(--line); background:var(--panel2, var(--bg)); color:var(--muted); font-size:0.74rem; font-weight:500 }
  .hp-gl dd { margin:0; color:var(--muted); font-size:0.9rem; line-height:1.55 }
  .hp-gl dd code { font-size:0.82rem; padding:1px 6px; border-radius:5px; background:var(--bg); border:1px solid var(--line); color:var(--accent-text) }
  @container (max-width:720px) { .hp-ge { grid-template-columns:1fr; row-gap:4px } }
  @media (max-width:720px) { .hp-ge { grid-template-columns:1fr; row-gap:4px } }
  .gl-term { border-bottom:1px dotted currentColor; cursor:pointer; text-decoration:none }
  .st-gl { color:inherit; cursor:pointer; text-decoration:none }          /* a Glossary word that looks like plain text (no underline); the pointer and hover colour say it opens */
  .st-gl:hover { color:var(--accent-text) }
  .hp-how { margin-left:8px; white-space:nowrap }
  .hp-how a { color:var(--accent-text); cursor:pointer; text-decoration:underline }
  .mf { margin-top:22px }
  .mf h2 { font-size:1.15rem; margin:0 0 4px }
  .mf-lead { color:var(--muted); font-size:0.88rem; margin:0 0 14px }
  .mf-tools { display:grid; grid-template-columns:repeat(3, 1fr); gap:12px }
  .mf-tool { background:var(--bg); border:1px solid var(--line); border-radius:10px; padding:14px 16px; display:flex; flex-direction:column; gap:6px }
  .mf-tool.here { border-color:var(--accent) }
  .mf-name { font-weight:600; font-size:0.92rem }
  .mf-desc { color:var(--muted); font-size:0.82rem; line-height:1.45; flex:1 }
  .mf-foot { display:flex; justify-content:space-between; align-items:center; font-size:0.82rem; min-height:18px }
  .mf-foot a { color:var(--accent-text) }
  .mf-here { font-size:0.78rem; color:var(--accent-text) }
  .mf-support { display:flex; align-items:center; gap:10px; flex-wrap:wrap; margin-top:16px; padding-top:14px; border-top:1px solid var(--line); font-size:0.85rem }
  .mf-support > div { flex:1; min-width:220px }
  .mf-btn { color:#fff !important; text-decoration:none; font-size:0.82rem; font-weight:600; border-radius:6px; padding:6px 16px }
  @media (max-width:760px) { .mf-tools { grid-template-columns:1fr } }
  @media (max-width:760px) { .hp { grid-template-columns:1fr } .hp-nav { position:static; max-height:none } }

  /* Help tab: the shared reading treatment (2026-11-22; the variables are the theme block's --rule, --tint-*, --strong, --muted). Look only. */
  .hp-page { padding:26px 32px 30px; color:var(--muted) }
  /* The page template (2026-11-23): the article uses the whole width of its card (no narrow text column); two columns on a wide window, one on a narrow one. */
  .hp-titlerow { position:relative; display:flex; justify-content:space-between; align-items:flex-start; gap:16px; flex-wrap:wrap; padding-bottom:14px; margin-bottom:16px; border-bottom:1px solid var(--rule) }
  .hp-titlerow.hp-hasback { padding-right:44px }
  .hp-headl { flex:1 1 24rem; min-width:0 }
  .hp-headl h2 { margin:0; padding:0; border:0 }
  .hp-headl .hp-lead { margin:8px 0 0 }
  .hp-headr { display:flex; align-items:center; gap:12px; flex:0 0 auto; flex-wrap:wrap }
  .hp-st { display:inline-flex; align-items:center; gap:8px; font-size:0.85rem; color:var(--body) }
  .hp-open { font-size:0.82rem; padding:5px 12px }
  .hp-need { display:inline-flex; align-items:baseline; gap:6px; margin:10px 0 0; padding:4px 11px; border-radius:7px; background:var(--tint-code); border:1px solid var(--rule); color:var(--muted); font-size:0.85rem; line-height:1.5 }
  .hp-need b { color:var(--strong); white-space:nowrap }
  .hp-cols { display:grid; grid-template-columns:minmax(0, 1.5fr) minmax(0, 1fr); gap:8px 28px; align-items:start; margin-top:4px }
  .hp-cols.hp-one { grid-template-columns:minmax(0, 1fr) }
  .hp-col { min-width:0 }
  .hp-col > :first-child { margin-top:0 }
  .hp-page { container-type:inline-size }          /* (the columns follow the width of the article itself, not of the window) */
  @container (max-width:600px) { .hp-cols { grid-template-columns:minmax(0, 1fr) } }
  details.hp-fold { margin:12px 0; border:1px solid var(--rule); border-radius:8px; background:var(--bg) }
  details.hp-fold > summary { cursor:pointer; padding:8px 14px; list-style:none; color:var(--body); font-size:0.9rem }
  details.hp-fold > summary::-webkit-details-marker { display:none }
  details.hp-fold > summary::before { content:"\25B8"; display:inline-block; width:1.1em; color:var(--muted) }
  details.hp-fold[open] > summary::before { content:"\25BE" }
  details.hp-fold > summary:focus-visible { outline:2px solid var(--accent); outline-offset:2px }
  .hp-foldbody { padding:0 14px 10px }
  .hp-foldbody table { margin:4px 0 }
  .hp-page code.hp-chip { cursor:pointer; user-select:none }
  .hp-page code.hp-chip:hover { background:color-mix(in srgb, var(--accent) 14%, transparent) }
  .hp-page .hp-start { margin:12px 0 }
  .hp-page .hp-start .mp-hd { margin:0 0 6px }
  .hp-quiet { margin:6px 0 0 !important; font-size:0.85rem !important }
  .hp-go .hp-ext { text-decoration:none }
  .hp-back { position:absolute; top:0; right:0; display:inline-flex; align-items:center; justify-content:center; width:30px; height:30px; padding:0; border:1px solid var(--accent); border-radius:6px; background:transparent; color:var(--accent-text); cursor:pointer }
  .hp-back:hover { background:color-mix(in srgb, var(--accent) 14%, transparent) }
  .hp-back:focus-visible { outline:2px solid var(--accent); outline-offset:2px }
  .hp-back svg { width:16px; height:16px; display:block }
  .hp-eyebrow { color:var(--accent-text); font-size:0.76rem; font-weight:600; letter-spacing:0.08em; text-transform:uppercase; margin:0 0 6px }
  .hp-page h2 { font-size:1.35rem; color:var(--text); margin:0 }
  .hp-page h3 { font-size:0.95rem; color:var(--text); margin:20px 0 6px }
  .hp-page h4 { color:var(--accent-text); margin:20px 0 6px }
  .hp-page b, .hp-page strong { color:var(--strong) }
  .hp-page b.hp-btn, .hp-page .hp-btn { color:var(--accent-text) }
  .hp-page ul { margin:6px 0; padding-left:22px }
  .hp-page ul li { margin:0 0 7px }
  .hp-page ul > li::marker { color:var(--accent) }
  .hp-page ol.mp-steps { margin:10px 0 }          /* (a numbered list on a Help page is a set of steps: steps_ui.py's look, in its card) */
  .hp-page .mp-card > ol.mp-steps { margin:0 }
  .hp-page code { color:var(--strong); background:var(--tint-code); border:0 }
  .hp-page a, .hp-link, .hp-how a { color:var(--accent-text) }
  .hp-lead { color:var(--body); }
  .hp-note { color:var(--muted) }
  .hp-groupnote { color:var(--muted); border-left:2px solid var(--tint-accent-line) }
  .hp-page td, .hp-page th { border-bottom-color:var(--rule) }
  .hp-page th { color:var(--accent-text); font-weight:600 }
  .hp-note-card { background:var(--tint-accent); border:1px solid var(--tint-accent-line); border-left:3px solid var(--accent); border-radius:10px; padding:10px 16px 4px; margin:8px 0 }
  .hp-note-card > ul, .hp-note-card > ol { margin:2px 0 }
  .hp-note-card > ol.mp-steps { margin:8px 0 }
  .hp-page .hp-safe { background:var(--tint-ok); border:1px solid var(--tint-ok-line); border-radius:10px; padding:10px 14px; margin:8px 0; list-style:none }
  .hp-page li.hp-safe::marker { content:"" }
  .hp-page p.hp-safe { color:var(--body) }
  .hp-callout { background:none; border-left:0; border-radius:0; padding:2px 0 2px 1.7em; text-indent:-1.7em; color:var(--warn-text); margin:8px 0 }
  .hp-nav a { color:var(--body) }
  .hp-nav a.on { background:color-mix(in srgb, var(--accent) 14%, var(--panel)); color:var(--text); box-shadow:inset 3px 0 0 var(--accent) }
  .hp-nav a.sub { color:var(--muted) }
  .hp-grp { color:var(--accent-text); font-weight:700 }
  .hp-go { border-top-color:var(--rule) }
  .mf-desc, .mf-lead { color:var(--muted) }
  .mf-name { color:var(--text) }
  details.hp-tech { border-color:var(--rule) } details.hp-tech > summary { color:var(--body) }
"""

# The "More from me" section under every Help page (2026-10-01): one small list, so a fourth tool is a one-place change.
# `label` names the link (default "GitHub"); `here` marks this tool; a tool whose public page doesn't exist yet has url None (its card shows with no link).
MORE_TITLE = "More tools"
MORE_LEAD = "Free tools for a smoother modded Skyrim."
MORE_TOOLS = [
    {"name": "Vortex Collection Tools", "desc": "Everything you need to run massive Vortex collections without the friction.",
     "url": "https://github.com/awesmdiver/vortex-collection-tools", "here": False},
    {"name": "SkyrimNet MultiProxy", "desc": "More ways to run, route, and watch every AI behind SkyrimNet.",
     "url": "https://fateless.ai/plugins/awesmdiver/skyrimnet-multiproxy", "label": "Plugins page", "here": True},
    {"name": "ModPacer", "desc": "Automatic version checking and downloads for SkyrimNet Hub add-ons.",
     "url": "https://fateless.ai/plugins/awesmdiver/modpacer", "label": "Plugins page", "here": False},
]
MORE_TIP_BOLD = "Enjoying these?"
MORE_TIP_TEXT = "They're free and always will be. A tip keeps the coffee flowing."
MORE_TIPS = [
    {"name": "PayPal", "url": "https://paypal.me/awesmdiver", "color": "#00457C"},
    {"name": "Venmo", "url": "https://www.venmo.com/u/awesmdiver", "color": "#3D95CE"},
]


def _more_html() -> str:
    from html import escape as e
    cards = ""
    for t in MORE_TOOLS:
        link = f'<a href="{e(t["url"])}" target="_blank" rel="noopener">{e(t.get("label", "GitHub"))} ↗</a>' if t["url"] else ""
        tag = '<span class="mf-here">You&#39;re here</span>' if t["here"] else ""
        cards += (f'<div class="mf-tool{" here" if t["here"] else ""}"><div class="mf-name">{e(t["name"])}</div>'
                  f'<div class="mf-desc">{e(t["desc"])}</div><div class="mf-foot">{link}{tag}</div></div>')
    tips = "".join(f'<a href="{e(b["url"])}" target="_blank" rel="noopener" class="mf-btn" style="background:{b["color"]}">{e(b["name"])}</a>' for b in MORE_TIPS)
    return (f'<div class="card mf" id="moreFromMe"><h2>{e(MORE_TITLE)}</h2><p class="mf-lead">{e(MORE_LEAD)}</p>'
            f'<div class="mf-tools">{cards}</div>'
            f'<div class="mf-support"><div><b>{e(MORE_TIP_BOLD)}</b> <span class="lm-muted">{e(MORE_TIP_TEXT)}</span></div>{tips}</div></div>')


HELP_PANE_HTML = """
  <div id="paneHelp" style="display:none">
""" + tab_desc_ui.html("help") + """    <div class="hp">
      <div class="hp-nav"><div class="hp-search"><input id="helpSearch" placeholder="Search help…" oninput="helpSearch(this.value)"></div><div id="helpNav"></div></div>
      <div class="hp-page" id="helpPage"><div class="lm-muted">Loading help…</div></div>
    </div>
  </div>
"""

HELP_JS = r"""// ---------------- Help tab ----------------
// Pages come from /help/content (built from docs/help/help-content.md); the dots and the top line are the providers' real state.
let helpTopics = null;
let helpCur = null;
var helpFrom = null, helpFromScroll = 0;          // the tab a link opened Help from (null when the person opened the Help tab themselves) and where that page was scrolled to
let helpQuery = '';
let helpAnchor = null;   // a term inside the Glossary page to scroll to, e.g. 'provider'

let helpRetry = null, helpLoadBusy = null;
async function helpLoad() {
  if (helpTopics) return;
  if (helpLoadBusy) return helpLoadBusy;                     // one read at a time: clicking Help again while it is on its way joins it
  helpLoadBusy = (async () => {
    try {
      const r = await fetchWithin('/help/content');
      if (!r.ok) throw new Error('help ' + r.status);
      helpTopics = (await r.json()).topics || null;
    } catch (e) { helpTopics = null; }                       // (not remembered as an empty list: the next try asks again)
    helpLoadBusy = null;
  })();
  return helpLoadBusy;
}
async function helpRefreshStatus() {
  try {
    const r = await fetch('/help/status');
    const st = await r.json();
    for (const p of PROVIDERS) if (st[p.id]) { p.state = st[p.id].state; p.status = st[p.id].status; }
  } catch (e) {}
}
function helpVisible(t) { return !t.provider || !!byId(t.provider); }
function helpMatches(t) {
  const q = helpQuery.trim().toLowerCase();
  return !q || t.title.toLowerCase().includes(q) || t.text.toLowerCase().includes(q) || (t.search || '').includes(q);
}
// Help could not be read: one red warning line (steps_ui.mpWarn, Gemini's words 2026-12-04).
function helpLoadFail() { return mpWarn("Couldn't load help · Help couldn't load.", { err: true }); }
async function helpOpened() {
  try { await helpOpenedRound(); } catch (e) {
    const pg = $('helpPage'); if (pg && /Loading help/.test(pg.textContent || '')) pg.innerHTML = helpLoadFail();
    (typeof reportDrawFailure === 'function' && reportDrawFailure('help', e));
  }
}
async function helpOpenedRound() {
  clearTimeout(helpRetry);
  await helpLoad();
  if (!helpTopics) {                                         // it did not come: say so (the page's own line) and ask again in a few seconds while Help is on screen
    (typeof reportDrawFailure === 'function' && reportDrawFailure('help', 'the help pages could not be read'));
    const pg = $('helpPage'); if (pg) pg.innerHTML = helpLoadFail();
    helpRetry = setTimeout(() => { const t = $('tabHelp'); if (t && t.className.indexOf('active') >= 0) helpOpened(); }, 5000);
    return;
  }
  helpRender();
  await helpRefreshStatus();
  helpRender();
  helpAnchor = null;
}
function helpRender() {
  if (!helpTopics) return;
  const list = helpTopics.filter(helpVisible);
  if (!helpCur || !list.some(t => t.id === helpCur)) helpCur = list.length ? list[0].id : null;
  const shown = list.filter(helpMatches);
  let nav = '', group = null;
  for (const t of shown) {
    if (t.group !== group) { group = t.group; nav += '<div class="hp-grp">' + esc(group) + '</div>'; }
    const p = t.provider ? byId(t.provider) : null;
    nav += '<a class="' + (t.parent ? 'sub ' : '') + (t.id === helpCur ? 'on' : '') + '" onclick="helpSelect(\'' + t.id + '\')">' +
      (t.provider ? '<span class="hp-dot ' + (p && (p.state === 'ok' || p.state === 'warn') ? p.state : '') + '"></span>' : '') + esc(t.title) + '</a>';
  }
  if (!shown.length) nav = '<div class="lm-muted">Nothing matches that.</div>';
  $('helpNav').innerHTML = nav;
  const t = list.find(x => x.id === helpCur);
  if (!t) { $('helpPage').innerHTML = helpLoadFail(); return; }
  const p = t.provider ? byId(t.provider) : null;
  const open = helpOpenAction(t, p);          // the one way into MultiProxy from this page (or null)
  // the bottom row: the one internal button is primary, an outside link is a quiet secondary button after it
  let go = '';
  if (open) go += '<button class="primary" onclick="' + open.call + '">' + esc(open.long) + '</button>';
  if (t.link) go += '<a class="hp-ext" href="' + esc(t.link.url) + '" target="_blank" rel="noopener"><button type="button" class="ghost">' + esc(t.link.label) + ' ↗</button></a>';
  // the title row: the group, the title and the summary on the left; the status (a dot and a word) and a compact "Open ... ›" on the right
  const status = p ? '<span class="hp-st"><span class="hp-dot ' + (p.state === 'ok' || p.state === 'warn' ? p.state : '') + '"></span>' + esc(p.status || '') + '</span>' : '';
  const back = helpBackButton();
  const right = status || open ? '<div class="hp-headr">' + status + (open ? '<button type="button" class="hp-open" onclick="' + open.call + '">' + esc(open.short) + ' ›</button>' : '') + '</div>' : '';
  const lead = t.lead !== undefined ? t.lead : '', body = t.lead !== undefined && t.body !== undefined ? t.body : t.html;
  $('helpPage').innerHTML = '<div class="hp-titlerow' + (back ? ' hp-hasback' : '') + '"><div class="hp-headl">' + (t.group ? '<div class="hp-eyebrow">' + esc(t.group) + '</div>' : '') + '<h2>' + esc(t.title) + '</h2>' + lead + '</div>' + right + back + '</div>' + body + (go ? '<div class="hp-go">' + go + '</div>' : '');
  if (helpAnchor) {
    const el = document.getElementById('gl-' + helpAnchor);
    const dt = el && el.tagName === 'SPAN' ? el.parentNode : el;
    const row = dt && dt.closest ? (dt.closest('.hp-ge') || dt) : dt;          // the whole entry lights up, with the accent bar
    if (row && row.scrollIntoView) { row.scrollIntoView({ block: 'center' }); if (row.classList) row.classList.add('hit'); }
  }
}
// What opens from a page: { call, short, long } (the button at the top says "Open <short> ›", the one at the bottom says <long>), or null when the page has nothing to open (or its tab is not shown).
const HELP_TABS = { local: 'Local device', decisions: 'Decisions', other: 'Other devices', voice: 'Voice', quick: 'Quick Test', qswitch: 'Quick Switch', routing: 'Routing', benchmarks: 'Benchmarks', speeds: 'Speeds' };
function helpOpenAction(t, p) {
  if (p && t.tab !== 'local' && t.tab !== 'other') return { call: "helpGoSetup('" + t.provider + "')", short: t.title, long: 'Open ' + t.title + ' in the Providers tab' };
  const name = HELP_TABS[t.tab];
  if (!name) return null;
  const shown = { qswitch: () => !!$('tabQuickSwitch'), routing: () => !!$('tabRouting'), benchmarks: () => !!$('tabBenchmarks'), speeds: () => !!$('tabSpeeds') }[t.tab];
  if (shown && !shown()) return null;
  return { call: "showMainTab('" + t.tab + "')", short: name, long: 'Open the ' + name + ' tab' };
}
function helpSelect(id, anchor) {
  helpCur = id;
  helpAnchor = anchor || null;
  try { history.replaceState(null, '', '#help/' + id + (anchor ? '/' + anchor : '')); } catch (e) {}
  helpRender();
  helpAnchor = null;
  const pg = $('helpPage'); if (pg && pg.scrollIntoView && window.innerWidth < 760) pg.scrollIntoView();
}
// "Back to <tab>": only when a link on another tab opened this page. The name is the tab's own.
function helpTabName(key) {
  const t = Array.from(document.querySelectorAll('.tab')).find(x => (x.getAttribute('onclick') || '').indexOf("showMainTab('" + key + "')") >= 0);
  return t ? (t.textContent || '').replace(/\s+/g, ' ').trim() : '';
}
function helpBackButton() {
  if (!helpFrom) return '';
  const name = helpTabName(helpFrom);
  if (!name) return '';
  const label = 'Back to ' + name;
  return '<button type="button" class="hp-back" id="helpBack" title="' + esc(label) + '" aria-label="' + esc(label) + '" onclick="helpGoBack()"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 14L4 9l5-5"/><path d="M4 9h10a6 6 0 0 1 0 12h-3"/></svg></button>';
}
function helpGoBack() {
  const to = helpFrom, y = helpFromScroll;
  if (!to) return;
  showMainTab(to);          // (that tab was only hidden, so its open cards are as they were)
  setTimeout(() => { try { window.scrollTo(0, y); } catch (e) {} }, 0);
}
// ---- the Glossary's filter and A to Z strip ----
function glFilter(v) {
  const q = String(v || '').trim().toLowerCase();
  let n = 0;
  document.querySelectorAll('#glList .hp-ge').forEach(r => { const show = !q || (r.getAttribute('data-k') || '').indexOf(q) >= 0; r.classList.toggle('none', !show); if (show) n++; });
  const e = document.getElementById('glEmpty'); if (e) e.hidden = n > 0;
}
function glJump(c) {
  const r = Array.from(document.querySelectorAll('#glList .hp-ge')).find(x => x.getAttribute('data-l') === c && !x.classList.contains('none'));
  if (!r) return;
  r.scrollIntoView({ behavior: 'smooth', block: 'center' });
  r.classList.add('hit');
  setTimeout(() => r.classList.remove('hit'), 1400);
}
function helpSearch(v) { helpAnchor = null; helpQuery = v; helpRender(); }
function helpGoSetup(id) { const from = typeof curMainTab === 'undefined' ? '' : curMainTab; showMainTab('setup'); selectProvider(id, { from: from }); }
// One helper for every "Add your ... key" link: the Providers tab on THAT provider (not the last one shown), the cursor in its key box (2026-11-23)
function goProviderKey(id) {
  helpGoSetup(id);
  try { history.replaceState(null, "", "#setup/" + id); } catch (e) {}
  const box = document.getElementById("keyInput");
  if (box) { box.scrollIntoView({ block: "center" }); box.focus(); }
}
function openHelp(id, anchor) {
  if (typeof curMainTab !== 'undefined' && curMainTab && curMainTab !== 'help') { helpFrom = curMainTab; helpFromScroll = window.pageYOffset || 0; }          // a link on another tab: remember it (a link inside Help keeps what was remembered)
  if (id) helpCur = id;
  helpAnchor = anchor || null;
  showMainTab('help');
  if (id) { try { history.replaceState(null, '', '#help/' + id + (anchor ? '/' + anchor : '')); } catch (e) {} }
}
function helpFromHash() {
  const m = /^#help(?:\/([\w-]+)(?:\/([\w-]+))?)?$/.exec(location.hash || '');
  if (!m) return false;
  openHelp(m[1] || null, m[2] || null);
  return true;
}
document.addEventListener('click', e => {
  const b = e.target && e.target.closest ? e.target.closest('#helpPage [data-copy]') : null;
  if (b) copyModel(b, b.getAttribute('data-copy'));
});
document.addEventListener('keydown', e => {          // a copy chip is a button: Enter and Space work too
  const b = (e.key === 'Enter' || e.key === ' ') && e.target && e.target.closest ? e.target.closest('#helpPage code[data-copy]') : null;
  if (b) { e.preventDefault(); copyModel(b, b.getAttribute('data-copy')); }
});
// a dotted-underline word on another screen opens its Glossary entry
document.addEventListener('click', e => {
  const g = e.target && e.target.closest ? e.target.closest('[data-gl]') : null;
  if (g) openHelp('glossary', g.getAttribute('data-gl'));
});
window.addEventListener('hashchange', helpFromHash);
// A first look with nothing set up lands on the Providers tab (its banner says what to do), not on a Help article.
// (After the whole page script has run, never in the middle of it: this file is spliced in before the other tabs' scripts, so showMainTab reached
// their `let` variables before they existed and threw, and every tab after that stayed on its loading text. 2026-11-20, a PC with no provider set up.)
setTimeout(() => { if (!helpFromHash() && typeof HELP_FIRST_RUN !== 'undefined' && HELP_FIRST_RUN && !location.hash) { try { showMainTab('setup'); } catch (e) {} } }, 0);
"""
