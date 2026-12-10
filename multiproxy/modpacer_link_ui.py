"""The "Track with ModPacer" link and its pop-up (4.2.1), built to design/mockup-modpacer-link.html, Revision 2; the words are design/gemini-modpacer-modal-reply.md's.

A plain text link at the right end of the page header line (the line with the title, not the tab row), shown on every tab (5.1, the director: like Get log). It opens a pop-up that says how to
track MultiProxy in ModPacer. The pop-up is the page's own `op-modal` / `op-modal-box` pattern (same scrim, card and Esc / click-outside closing), at a fixed width.

"Don't show this link again" (ticked, then closed any way) saves `show_modpacer_link: false` and the link goes at once. The way back is a Settings checkbox
(settings_ui.py, Appearance) that is the same saved setting. Plain strings in their own file, spliced into multiproxy.py's page (no doubled braces here).
"""
import html
import json
import urllib.parse

# Every word of the link and its pop-up, in one place. The steps carry <b> for the button words; nothing else is markup.
WORDS = {
    "link": "ModPacer \u2197",
    "title": "Track MultiProxy with ModPacer",
    "intro": "ModPacer is a free tool that checks the fateless.ai Plugin Hub to tell you when your SkyrimNet add-ons have an update. It can keep an eye on MultiProxy for you, too!",
    "steps": [
        "Open ModPacer and press <b>Check now</b>.",
        "Find <b>SkyrimNet MultiProxy</b> in the <b>Not installed</b> list.",
        "Press <b>I have this</b>, then <b>The latest</b> (or type your version and press <b>Save</b>).",
        "When a new version appears under <b>Updates</b>, press <b>Open download page</b>, install it, then press <b>I updated it</b>.",
    ],
    "note": "This requires ModPacer 1.5 or newer.",
    "noModpacer": "Don't have ModPacer yet?",
    "get": "Get ModPacer",
    "getUrl": "https://fateless.ai/plugins/awesmdiver/modpacer",
    "hide": "Don't show this link again",
    "close": "Close",
    "setting": "Show the ModPacer link in the header",
}

# "Get log" (5.0.1): a small quiet link beside the ModPacer button (under it made the header taller and moved the tabs), on every tab.
# 5.1 (design/mockup-get-log-pop-up.html, Version 1): it opens a small pop-up under it, the Overview's status pop-up look (overview_ui.py ov-pop): the logs' size, Download log (the
# browser saves multiproxy-logs.zip in front of everything, ready to drag into Discord) and Show in folder (5.0.1's Explorer with multiproxy.log selected, which Windows often put
# behind the browser). The No log yet words come from the server (GET_LOG_MISSING / GET_LOG_OFF), drawn in the pop-up's reserved warning line.
LOG_WORDS = {
    "link": "Get log",
    "tip": "Show log file",
    "failed": "Couldn't open log · Try again.",
    "title": "Your log",
    "download": "Download log",
    "show": "Show in folder",
    "close": "Close",
    "checking": "Checking other devices…",
    "left_out": "Not included · {names}",
    "left_out_all": "Not included · your other devices",
}

# The one saved setting (config.json). Missing means shown; only an explicit false hides it.
CONFIG_KEY = "show_modpacer_link"


def version_html(version: str) -> str:
    """The running version right after the title, small and muted on the same line (2026-12-04, ModPacer's own `.app-version` look). Drawn with the page, so the header
    never moves; a test build shows its full version (v5.0.0-test38). Escaped, though it is always our own PROXY_VERSION."""
    v = html.escape(str(version or "").strip())
    return (' <span class="app-version" id="appVersion">v' + v + '</span>') if v else ""


# The tester page (2026-12-06): one link at the left of the header's links, in three states (tester_status.py says which): not a tester yet, request sent, approved.
# Plain links that open in a new tab; the program only opens them. One named address; empty means no link.
TESTER_PAGE_URL = "https://awesmdiver.github.io/skyrimnet-multiproxy/"
TESTER_WORDS = {
    "join": "Become a beta tester \u2197",
    "waiting": "Request sent, waiting for approval",
    "open": "Open tester page \u2197",
    "hello": "Hi {name}, thanks for testing!",
    "helloNoName": "Thanks for testing!",
    "review": "Review build \u2197",
}


def tester_url(ident: str, version: str = "", base: str = None, join: bool = False) -> str:
    """The tester page for this install: `?build=<version>` when a version is given, the install id in the fragment (never sent to a server), plus `&join=1` to open the sign-up. "" with no address."""
    base = (TESTER_PAGE_URL if base is None else base or "").strip()
    if not base:
        return ""
    v = str(version or "").strip()
    if v:
        base += ("&" if "?" in base else "?") + "build=" + urllib.parse.quote(v, safe="")
    return base + "#id=" + urllib.parse.quote(str(ident or ""), safe="") + ("&join=1" if join else "")


def tester_link_inner(tester: dict, version: str = "", base: str = None) -> str:
    """What the header's tester slot holds. `tester` is tester_status.state(). An approved tester on a release build, or anyone who opted out, sees nothing."""
    status, ident = tester.get("status") or "", tester.get("id") or ""
    approved = status == "approved"
    if tester.get("out") or (approved and "-test" not in str(version or "")):
        return ""
    url = tester_url(ident, version, base, join=status not in ("approved", "pending"))
    if not url:
        return ""

    def link(kind: str) -> str:
        return ('<a class="gl-link" id="tpLink" data-tp="' + kind + '" href="' + html.escape(url) + '" target="_blank" rel="noopener noreferrer">'
                + html.escape(TESTER_WORDS[kind]) + '</a>')

    if approved:
        name = tester.get("name") or ""
        hello = TESTER_WORDS["hello"].replace("{name}", name) if name else TESTER_WORDS["helloNoName"]
        return '<span class="tp-hi">' + html.escape(hello) + '</span>' + link("review")
    if status == "pending":
        return '<span class="tp-wait"><span class="tp-dot"></span>' + html.escape(TESTER_WORDS["waiting"]) + '</span>' + link("open")
    return link("join")


def tester_card(tester: dict, version: str = "", base: str = None) -> dict:
    """What Settings > Beta testing draws: the switch, the state, the id and the tester page's address ("" when opted out)."""
    ident = tester.get("id") or ""
    out = bool(tester.get("out"))
    state = "out" if out else (tester.get("status") or "none")
    url = "" if out else tester_url(ident, version, base, join=state == "none")
    return {"on": not out, "state": state, "id": ident, "url": url}


def link_html(show: bool, version: str = "", tester: dict = None) -> str:
    """The header line: the title (with the version beside it) and, at its right end, the link (hidden for now when the player turned it off; the script shows it on every tab)."""
    return ('<div class="page-head"><h1>SkyrimNet MultiProxy' + version_html(version) + '</h1>'
            '<div class="ph-right"><span class="tp" id="tpBox">' + (tester_link_inner(tester, version) if tester else "") + '</span>'
            '<a class="gl-link" id="glLink" href="#" role="button" aria-haspopup="dialog" aria-expanded="false" aria-controls="glPop" title="' + html.escape(LOG_WORDS["tip"]) + '"'
            ' onclick="event.stopPropagation(); glOpen(); return false">'
            + html.escape(LOG_WORDS["link"]) + '</a>'
            '<a class="mp-link lm-link" id="mpLink" href="#" role="button" data-on="' + ("1" if show else "0") + '" hidden onclick="mpOpen(); return false">'
            + WORDS["link"] + '</a></div></div>')


# Get log's pop-up: the Overview's status pop-up (ov-pop, ov-pophead), placed under the link by glPlace. Drawn with the page and hidden, so nothing on the page moves.
PANE_HTML = ("""<div id="mpModal" class="op-modal" style="display:none" onclick="if (event.target === this) mpClose()"></div>"""
             '<div class="ov-pop gl-pop" id="glPop" role="dialog" aria-labelledby="glPopTitle" hidden onclick="event.stopPropagation()">'
             '<div class="ov-pophead"><b id="glPopTitle">' + html.escape(LOG_WORDS["title"]) + '</b>'
             '<button type="button" class="mp-x" title="' + html.escape(LOG_WORDS["close"]) + '" aria-label="' + html.escape(LOG_WORDS["close"]) + '" onclick="glClose(true)">×</button></div>'          # (5.1: the compact x every small pop-up has)
             '<p class="gl-file" id="glFile"></p>'
             '<div class="gl-acts"><button type="button" id="glDl" onclick="glDownload()">' + html.escape(LOG_WORDS["download"]) + '</button>'
             '<button type="button" class="ghost" id="glShow" onclick="glShow()">' + html.escape(LOG_WORDS["show"]) + '</button></div>'
             '<div class="gl-popwarn" id="glPopWarn" aria-live="polite"></div></div>')

CSS = r"""
  /* Track with ModPacer (4.2.1) -- mp-* classes */
  .page-head { display:flex; justify-content:space-between; align-items:baseline; gap:4px 16px; flex-wrap:wrap }
  .page-head h1 { margin:0 0 4px }
  .app-version { color:var(--muted); font-size:0.75rem; font-weight:400; margin-left:6px; white-space:nowrap }
  /* The right end of the header: Get log (every tab), then ModPacer. Beside it, not under it: under it made the header 14 px taller and moved the tabs.
     On a tab without ModPacer its slot stays (invisible), so Get log never moves; when the player turned the ModPacer link off, the slot goes on every tab alike. */
  .ph-right { margin-left:auto; display:flex; align-items:baseline; gap:14px; position:relative }
  .ph-right .mp-link[hidden][data-on="1"] { display:inline-block; visibility:hidden }
  .gl-link { font-size:0.78rem; color:var(--muted); text-decoration:none }
  /* The tester slot: one line in every state, so nothing moves. Empty, it takes no room. */
  .tp { display:inline-flex; align-items:baseline; flex-wrap:wrap; gap:4px 10px; font-size:0.78rem }
  .tp:empty { display:none }
  .tp-hi { color:var(--text); font-weight:600; overflow-wrap:anywhere }
  .tp-wait { color:var(--text) }
  .tp-dot { display:inline-block; width:8px; height:8px; border-radius:50%; background:var(--warn); margin-right:6px }
  .gl-link:hover, .gl-link:focus-visible, .gl-link[aria-expanded="true"] { color:var(--accent); text-decoration:underline }
  /* Get log's pop-up (5.1): the Overview's ov-pop, with the file line, the two buttons and a warning line whose space is always kept */
  .gl-pop .ov-pophead { margin-bottom:8px }
  .gl-file { margin:0 0 12px; color:var(--soft) }
  .gl-file[hidden] { display:none }
  .gl-acts { display:flex; gap:8px }
  .gl-acts button:disabled { opacity:0.45; cursor:default }
  .gl-popwarn { min-height:1.5em; margin-top:10px }
  .gl-popwarn .mp-wl { margin:0 }
  .gl-popwarn .mp-wl, .gl-popwarn .mp-wl > .mp-wl-text { white-space:normal }          /* the whole No log yet line, wrapped as in the mockup (a narrow pop-up cut it at "Try agai...") */
  .gl-popwarn.gl-one .mp-wl, .gl-popwarn.gl-one .mp-wl > .mp-wl-text { white-space:nowrap }          /* which device is not included: one line, the whole of it on hover, so the pop-up keeps its size */
  .gl-wait { color:var(--muted); line-height:1.5 }
  .mp-link { font-size:0.8rem; text-decoration:none; color:var(--text); border:1px solid var(--line); border-radius:7px; padding:3px 10px; background:transparent }
  .mp-link:hover, .mp-link:focus-visible { text-decoration:none; border-color:var(--accent) }
  .mp-link[hidden] { display:none }
  .mp-box { width:min(560px, 100%); padding:22px 26px 20px; gap:0 }
  .mp-box h3 { font-size:1.15rem; margin:0 0 8px }
  .mp-box p { margin:0 0 12px; max-width:none }
  .mp-box ol { margin:0 0 12px 22px; padding:0 }
  .mp-box li { margin:6px 0 }
  .mp-box .mp-note { color:var(--muted); font-size:0.88rem; margin:0 0 14px }
  .mp-box .bm-opt { font-size:0.9rem; margin:0 0 12px }
  .mp-foot { display:flex; justify-content:space-between; align-items:center; gap:14px; border-top:1px solid var(--line); padding-top:14px; margin-top:6px }
  .mp-foot .mp-no { color:var(--muted); font-size:0.88rem }
  @media (max-width:520px) {
    .mp-box { padding:18px 18px 16px }
    .mp-foot { flex-direction:column; align-items:flex-start }
    .mp-foot button { align-self:flex-end }
  }
"""

JS = r"""// ---------------- Track with ModPacer ----------------
const MP_WORDS = __MP_WORDS__;
const GL_WORDS = __GL_WORDS__;
let mpOn = true;           // the saved setting (the link's data-on says it before the first draw)
var mpTab = 'overview';    // the tab on screen (the link shows on every tab since 5.1; kept for the tab hook) (`var`, not `let`: showMainTab can run before this line does, and a `let` then throws for good)
let mpFrom = null;         // what had focus when the pop-up opened
function mpSync() {
  const a = document.getElementById('mpLink');
  if (!a) return;
  a.hidden = !mpOn;                                                      // every tab (5.1), unless the player turned it off
  if (a.setAttribute) a.setAttribute('data-on', mpOn ? '1' : '0');      // (the CSS keeps an "on" link's slot on other tabs, so Get log under it stays put)
}
// Get log (5.1): a small pop-up under the link (the Overview's ov-pop look and behaviour: Close, Escape or a click away closes it, and the focus goes back to the link).
// It opens once the logs' size is read, so nothing in it moves. Download log: the browser saves multiproxy-logs.zip. Show in folder: 5.0.1's Explorer with the log selected.
// Success says nothing; a problem is one warning line in the pop-up's reserved space.
// With other devices paired, their logs are read once the pop-up is up (that line says so meanwhile, and Download log waits); a device left out is then named in the same line.
let glIsOpen = false;
let glSeq = 0;          // which opening a late answer belongs to
let glNote = '';        // "Not included · ...": stays in the line after Download log and Show in folder
function glWarnText(w) {
  const el = document.getElementById('glPopWarn');
  if (!el) return;
  el.className = 'gl-popwarn' + (!w && glNote ? ' gl-one' : '');
  el.innerHTML = w || glNote ? mpWarn(w || glNote) : '';
}
function glFileLine(name, size) {
  const file = document.getElementById('glFile');
  if (!file) return;
  file.hidden = name == null;
  file.innerHTML = name == null ? '' : '<code>' + esc(name) + '</code>' + (size == null ? '' : ' · ' + esc(hpSize(size)));
}
async function glDevices(info, seq) {
  let d = null;
  try { const r = await fetch('/config/settings/log-devices'); if (r.ok) d = await r.json(); } catch (e) {}
  if (!glIsOpen || seq !== glSeq) return;
  const any = !!(info.files || (d && d.files));
  glFileLine(any ? info.name : null, info.size + (d ? d.size : 0));
  const dl = document.getElementById('glDl'); if (dl) dl.disabled = !any;
  glNote = !d ? GL_WORDS.left_out_all : d.leftOut.length ? GL_WORDS.left_out.replace('{names}', () => d.leftOut.join(', ').replace(/`/g, '')) : '';
  glWarnText(info.files ? '' : (info.missing || GL_WORDS.failed));
}
async function glDetail(r) {
  try { const j = await r.json(); const d = j && (j.detail || (j.error && j.error.message)); if (typeof d === 'string' && d) return d; } catch (e) {}
  return GL_WORDS.failed;
}
function glPlace() {
  const a = document.getElementById('glLink'), p = document.getElementById('glPop');
  if (!a || !p || !a.getBoundingClientRect) return;
  const ra = a.getBoundingClientRect(), w = p.offsetWidth || 384, vw = window.innerWidth || 1200;
  p.style.top = (ra.bottom + 6) + 'px';
  p.style.left = Math.max(8, Math.min(ra.right - w, vw - w - 8)) + 'px';          // under the link, its right edge under the link's (the link sits at the page's right end)
}
async function glOpen() {
  if (glIsOpen) { glClose(true); return; }
  const p = document.getElementById('glPop'), a = document.getElementById('glLink');
  if (!p) return;
  let info = null, warn = '';
  try {
    const r = await fetch('/config/settings/log-info');
    if (r.ok) info = await r.json(); else warn = await glDetail(r);
  } catch (e) { warn = GL_WORDS.failed; }
  const has = !!(info && info.files), others = !!(info && info.devices);
  if (info && !has) warn = info.missing || GL_WORDS.failed;
  glNote = ''; glSeq += 1;
  glFileLine(has || others ? info.name : null, others ? null : has ? info.size : null);
  const dl = document.getElementById('glDl'); if (dl) dl.disabled = !has || others;
  const show = document.getElementById('glShow'); if (show) show.disabled = !has;
  glWarnText(others ? '' : warn);
  if (others) { const w = document.getElementById('glPopWarn'); if (w) w.innerHTML = '<div class="gl-wait">' + esc(GL_WORDS.checking) + '</div>'; }
  p.hidden = false; glIsOpen = true;
  if (a && a.setAttribute) a.setAttribute('aria-expanded', 'true');
  glPlace();
  if (others) await glDevices(info, glSeq);
}
function glClose(back) {
  const p = document.getElementById('glPop'), a = document.getElementById('glLink');
  if (!glIsOpen) return;
  glIsOpen = false;
  if (p) p.hidden = true;
  if (a && a.setAttribute) a.setAttribute('aria-expanded', 'false');
  if (back && a && a.focus) a.focus();
}
function glDownload() {
  glWarnText('');
  const a = document.createElement('a');
  a.href = '/config/settings/log-download'; a.download = 'multiproxy-logs.zip'; a.style.display = 'none';
  document.body.appendChild(a); a.click(); a.remove();
}
async function glShow() {
  glWarnText('');
  let text = '';
  try {
    const r = await fetch('/config/settings/open-folder', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ what: 'log' }) });
    if (!r.ok) text = await glDetail(r);
  } catch (e) { text = GL_WORDS.failed; }
  if (text) glWarnText(text);
}
function mpInit() {
  const a = document.getElementById('mpLink');
  mpOn = !a || a.getAttribute('data-on') !== '0';
  mpSync();
}
// Called by showMainTab and by Settings when the checkbox changes.
function mpTabChanged(which) { mpTab = which; mpSync(); }
function mpSetOn(on) { mpOn = !!on; mpSync(); }
function mpOpen() {
  const m = document.getElementById('mpModal');
  if (!m) return;
  mpFrom = document.activeElement;
  m.innerHTML = '<div class="op-modal-box mp-box" role="dialog" aria-modal="true" aria-labelledby="mpTitle" tabindex="-1">' +
    '<h3 id="mpTitle">' + esc(MP_WORDS.title) + '</h3>' +
    '<p>' + esc(MP_WORDS.intro) + '</p>' +
    mpSteps(MP_WORDS.steps) +
    '<p class="mp-note">' + esc(MP_WORDS.note) + '</p>' +
    '<label class="bm-opt"><input type="checkbox" id="mpHide"> <span>' + esc(MP_WORDS.hide) + '</span></label>' +
    '<div class="mp-foot"><span class="mp-no">' + esc(MP_WORDS.noModpacer) + ' <a class="lm-link" href="' + esc(MP_WORDS.getUrl) + '" target="_blank" rel="noopener noreferrer">' + esc(MP_WORDS.get) + '</a></span>' +
    '<button class="primary" id="mpCloseBtn" onclick="mpClose()">' + esc(MP_WORDS.close) + '</button></div></div>';
  m.style.display = 'flex';
  const box = m.firstChild;
  if (box && box.focus) box.focus();
}
async function mpClose() {
  const m = document.getElementById('mpModal');
  if (!m || m.style.display === 'none') return;
  const hide = document.getElementById('mpHide');
  const ticked = !!(hide && hide.checked);
  m.style.display = 'none';
  m.innerHTML = '';
  if (ticked) {
    mpSetOn(false);           // gone at once; the save follows (a failed save puts it back at the next page load, nothing to say)
    try {
      await fetch('/config/settings', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ showModpacerLink: false }) });
      if (typeof stState !== 'undefined' && stState) stState.showModpacerLink = false;
    } catch (e) {}
  }
  const back = document.getElementById('mpLink');
  const target = (back && !back.hidden) ? back : (mpFrom && document.body.contains(mpFrom) ? mpFrom : document.body);
  if (target && target.focus) target.focus();
  mpFrom = null;
}
if (document.addEventListener) {
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && glIsOpen) glClose(true); });          // Get log's pop-up (like the Overview's)
  document.addEventListener('click', () => { if (glIsOpen) glClose(false); });          // a click away (the link and the pop-up stop their own clicks)
  if (typeof window !== 'undefined' && window.addEventListener) { window.addEventListener('resize', () => { if (glIsOpen) glPlace(); }); window.addEventListener('scroll', () => { if (glIsOpen) glPlace(); }, true); }
  document.addEventListener('keydown', e => {
    const m = document.getElementById('mpModal');
    if (!m || m.style.display === 'none') return;
    if (e.key === 'Escape') { e.preventDefault(); mpClose(); return; }
    if (e.key === 'Tab') {          // keep the Tab key inside the pop-up
      const els = Array.from(m.querySelectorAll('input, a[href], button'));
      if (!els.length) return;
      const first = els[0], last = els[els.length - 1];
      if (e.shiftKey && (document.activeElement === first || document.activeElement === m.firstChild)) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    }
  });
  document.addEventListener('DOMContentLoaded', mpInit);
}
if (typeof document !== 'undefined' && document.readyState && document.readyState !== 'loading') mpInit();
// ---------------- the tester link (2026-12-06) ----------------
// The first click on Become a beta tester is remembered (only then is the tester list ever read). The slot is redrawn when the tab comes back into view.
if (typeof document !== 'undefined' && document.addEventListener) {
  const tpClicked = e => { const a = e.target && e.target.closest ? e.target.closest('[data-tp="join"]') : null; if (a) fetch('/api/tester/asked', { method: 'POST', keepalive: true }).catch(() => {}); };
  document.addEventListener('click', tpClicked);
  document.addEventListener('auxclick', tpClicked);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) tpRefresh(); });
}
// The header slot and Settings' Beta testing card, as they are now (also called by the card's switch).
async function tpRefresh() {
  const box = document.getElementById('tpBox');
  try {
    const r = await fetch('/api/tester');
    if (!r.ok) return;
    const j = await r.json();
    if (box && typeof j.html === 'string' && j.html !== box.innerHTML) box.innerHTML = j.html;
    if (j.card && typeof stState !== 'undefined' && stState && stState.tester && JSON.stringify(j.card) !== JSON.stringify(stState.tester)) { stState.tester = j.card; stRender(); }
  } catch (e) {}
}
""".replace("__MP_WORDS__", json.dumps(WORDS)).replace("__GL_WORDS__", json.dumps(LOG_WORDS))
