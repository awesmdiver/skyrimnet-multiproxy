"""A dashboard page that is still loading after ten seconds says what it is waiting for (2026-11-20).

Every data request the page makes with `fetch` is watched. When one has not answered after `SLOW_MS`, one plain amber line appears on the title's own row (right-aligned, so it
never moves the page), naming the tab (and, for the Local device tab, the models folder) the page is waiting for, with a **Reload** button. The line stays for as long as the tab
is still not answering and goes only when it answers again (2026-11-21): each tab that went slow is kept as "slow since", a failed or dropped refresh does NOT count as an answer
(the page asks again every half minute, which used to make the line vanish and come back), and a recovery needs two good answers in a row, or one good answer and RECOVER_MS
with nothing slow after it, so one lucky quick answer cannot flicker it. Two or more slow tabs are one line. A success gets no note. The server writes its own log line for the
same request (slow_requests.py), so the two sides tell the same story.

The words live in `WORDS` (one place: the strings list and its test read it).
"""
import json

SLOW_MS = 10000
TRACE_MS = 3000          # a page's data that takes longer than this is written to the log (the server's own line comes at SLOW_MS)
LEFT_MS = 1000           # leaving a tab whose data has been loading longer than this is written to the log
RECOVER_MS = 5000        # one good answer from a tab that was slow clears the line only when nothing slow follows for this long (two good answers in a row clear it at once)
GIVE_UP_MS = 45000       # a page's own refresh that has not answered by now is dropped and asked again (it used to wait for ever, and no later round could start)

# The dashboard's tabs as the log names them, by the name the tab is shown with (the key showMainTab is called with).
TABS = {"overview": "Overview tab", "qswitch": "Quick Switch tab", "setup": "Providers tab", "local": "Local device tab", "quick": "Quick Test tab", "other": "Other devices tab", "voice": "Voice tab",
        "decisions": "Decisions tab", "models": "Models tab", "routing": "Routing tab", "speeds": "Speeds tab", "benchmarks": "Benchmarks tab", "help": "Help tab",
        "settings": "Settings tab"}

# Gemini's words (2026-12-04), "Lead-in · details": a plain status (no amber, no sign), its lead-in in bold, `a path` as a code chip, **a tab or button** in bold.
WORDS = {
    "tab": "Still waiting · Waiting for the {part}. Check that its drive or device is connected.",
    "folder": "Still waiting · Waiting for the **Local device** tab's models folder (`{path}`). Check that the drive is connected.",
    "tabs2": "Still waiting · Waiting for the {a} and the {b}. Check that their drives or devices are connected.",
    "tabsMore": "Still waiting · Waiting for the {a}, the {b}, and {n} more. Check that their drives or devices are connected.",
    "unknown": "Waiting for MultiProxy · Press **Reload**, or open the log folder from the tray.",
    "reload": "Reload",
}

# Which part of the page a request belongs to, by the start of its address (first match wins). Words a player knows: the tab's own name.
PARTS = [
    ["/config/local-models", "Local device tab"],
    ["/config/other-pcs", "Other devices tab"],
    ["/config/routing", "Routing tab"],
    ["/routing/", "Routing tab"],
    ["/stats/overview", "Overview tab"],
    ["/config/task-choices", "Quick Switch tab"],
    ["/config/new-tasks", "Quick Switch tab"],
    ["/stats/", "Speeds tab"],
    ["/config/models-tab", "Models tab"],
    ["/config/prompt-size", "Speeds tab"],
    ["/quicktest/", "Quick Test tab"],
    ["/help/", "Help tab"],
    ["/config/settings", "Settings tab"],
    ["/config/addresses", "Settings tab"],
    ["/config/skyrim-path", "Settings tab"],
    ["/config/get-started", "Get started page"],
    ["/config/set-me-up", "Get started page"],
    ["/config/voice", "Voice tab"],
    ["/config/decisions", "Decisions tab"],
    ["/config/", "Providers tab"],
]

CSS = r"""
  /* The "still waiting" line (2026-11-20): the one amber warning-line style, no box, at the top of the page */
  #slowPageLine { display:none; align-items:center; gap:12px; margin:0 0 14px; color:var(--muted); font-size:0.9rem }
  #slowPageText b { color:var(--text); font-weight:600 }
  #slowPageText code { font-family:Consolas, monospace; font-size:0.85em; padding:0 6px; border-radius:4px; background:var(--bg); border:1px solid var(--line); color:var(--text) }
  #slowPageLine button { margin-left:auto }
  /* On the title's own row (2026-11-21): always there, only shown or hidden, so the row never changes height and nothing moves. One line; a long one ends in "..." (the hover has it all). */
  .page-head { flex-wrap:nowrap; min-height:2.4rem }
  .page-head h1 { flex:none }
  .page-head #slowPageLine { display:flex; flex:1 1 0; min-width:0; margin:0; justify-content:flex-end; visibility:hidden }
  .page-head #slowPageLine.on { visibility:visible }
  .page-head #slowPageLine button { margin-left:0; flex:none; padding:2px 10px; font-size:0.82rem }
  #slowPageText { min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap }
  @media (max-width:640px) {
    .page-head { flex-wrap:wrap }
    .page-head #slowPageLine { order:3; flex:1 1 100%; min-height:1.9rem; justify-content:flex-start }
  }
"""

JS = r"""// ---------------- A page that is still loading says what it waits for ----------------
(function () {
  const WORDS = __SLOW_WORDS__, PARTS = __SLOW_PARTS__, LIMIT = __SLOW_MS__, TRACE = __TRACE_MS__, LEFT = __LEFT_MS__, GIVE_UP = __GIVE_UP_MS__, TABS = __TABS__, RECOVER = __RECOVER_MS__;
  const pending = new Map();
  let seq = 0, line = null, current = null, hooked = false;
  const sentAt = [];
  // One line in the log per event (the tab's name and the seconds, nothing else; at most 20 a minute). XMLHttpRequest, so it is never counted as one of the page's own reads.
  function trace(event, part, ms) {
    try {
      const t = Date.now();
      while (sentAt.length && t - sentAt[0] >= 60000) sentAt.shift();
      if (sentAt.length >= 20 || typeof XMLHttpRequest !== 'function') return;
      sentAt.push(t);
      const x = new XMLHttpRequest();
      x.open('POST', '/config/page-trace');
      x.setRequestHeader('Content-Type', 'application/json');
      x.setRequestHeader('X-MultiProxy', '1');
      x.send(JSON.stringify({ event: event, part: part, seconds: Math.round(ms / 100) / 10 }));
    } catch (e) {}
  }
  function partOf(path) {
    for (const p of PARTS) if (path.indexOf(p[0]) === 0) return p[1];
    return '';
  }
  // Leaving a tab while its own data is still on the way: one line, with how long it had been waiting.
  function leaving(which) {
    const prev = current;
    current = which;
    if (!prev || prev === which || !TABS[prev]) return;
    const now = Date.now();
    pending.forEach(function (r) {
      if (!r.left && r.part === TABS[prev] && now - r.at >= LEFT) { r.left = true; trace('left', r.part, now - r.at); }
    });
  }
  function hookTabs() {
    if (hooked || typeof window.showMainTab !== 'function') return;
    const orig = window.showMainTab;
    window.showMainTab = function (which) { try { leaving(which); } catch (e) {} return orig.apply(this, arguments); };
    hooked = true;
  }
  // Which tabs are slow, and since when. A tab goes in when a request for it has waited LIMIT; it comes out only when it ANSWERS again (see check): a refresh that failed or was
  // dropped does not count, so the line does not vanish and come back with every new poll. Never removed by a timer alone.
  const slowParts = new Map();
  function words() {
    const list = Array.from(slowParts.entries()).sort(function (x, y) { return x[1].since - y[1].since; });
    const named = list.filter(function (e) { return e[0] !== ''; });
    if (!named.length) return WORDS.unknown;
    if (named.length === 1) {
      const part = named[0][0];
      if (part === 'Local device tab') {
        let f = '';
        try { f = (typeof lmState !== 'undefined' && lmState && lmState.folder) || ''; } catch (e) {}
        if (f) return WORDS.folder.replace('{path}', f);
      }
      return WORDS.tab.replace('{part}', part);
    }
    if (named.length === 2) return WORDS.tabs2.replace('{a}', named[0][0]).replace('{b}', named[1][0]);
    return WORDS.tabsMore.replace('{a}', named[0][0]).replace('{b}', named[1][0]).replace('{n}', String(named.length - 2));
  }
  function ensure() {
    if (line) return line;
    line = document.createElement('div');
    line.id = 'slowPageLine';
    const msg = document.createElement('span'); msg.id = 'slowPageText';
    const btn = document.createElement('button'); btn.textContent = WORDS.reload; btn.onclick = function () { location.reload(); };
    line.appendChild(msg); line.appendChild(btn);
    let head = null;
    try { head = document.querySelector && document.querySelector('.page-head'); } catch (e) {}
    if (head) { head.insertBefore(line, head.children[1] || null); line.inHead = true; }      // the title's own row: it is always there and only shown or hidden, so nothing moves
    else document.body.insertBefore(line, document.body.firstChild);
    return line;
  }
  // A plain status, built as elements: the lead-in before " · " in bold, then the details, `a path` as a code chip and **a name** in bold.
  function drawWords(el, text) {
    const at = text.indexOf(' · '), out = [];
    const add = (tag, t) => { const e = document.createElement(tag); e.textContent = t; out.push(e); };
    if (at > 0) { add('b', text.slice(0, at)); out.push(' '); }
    String(at > 0 ? text.slice(at + 3) : text).split(/(`[^`]*`|\*\*.+?\*\*)/).forEach(function (s) {
      if (!s) return;
      if (s[0] === '`' && s.length > 1) add('code', s.slice(1, -1));
      else if (s.indexOf('**') === 0 && s.length > 4) add('b', s.slice(2, -2));
      else out.push(s);
    });
    if (el.replaceChildren) el.replaceChildren.apply(el, out); else el.textContent = text;
  }
  function show(on, text) {
    const l = ensure();
    if (on) {
      drawWords(l.firstChild, text);
      try { l.firstChild.title = text.replace(/\*\*|`/g, ''); } catch (e) {}
    }
    if (l.inHead) { if (l.classList) l.classList.toggle('on', on); else l.className = on ? 'on' : ''; }
    else l.style.display = on ? 'flex' : 'none';
  }
  function check() {
    const now = Date.now();
    pending.forEach(function (r) {                 // a request that has waited LIMIT makes its tab slow (again): any good answers so far no longer count
      if (now - r.at >= LIMIT) {
        const s = slowParts.get(r.part);
        if (s) { s.good = 0; s.goodAt = 0; } else slowParts.set(r.part, { since: r.at, path: r.path, good: 0, goodAt: 0 });
      }
    });
    slowParts.forEach(function (s, part) {         // recovered: two good answers in a row, or one with nothing slow for RECOVER after it
      const stillSlow = Array.from(pending.values()).some(function (r) { return r.part === part && now - r.at >= LIMIT; });
      if (!stillSlow && (s.good >= 2 || (s.good >= 1 && now - s.goodAt >= RECOVER))) slowParts.delete(part);
    });
    if (slowParts.size) show(true, words());
    else if (line) show(false);
  }
  const realFetch = window.fetch;
  window.fetch = function (input, init) {
    let path = null;
    try {
      const url = new URL(typeof input === 'string' ? input : (input.url || String(input)), location.href);
      const method = String((init && init.method) || (typeof input !== 'string' && input.method) || 'GET').toUpperCase();
      if (url.origin === location.origin && method === 'GET' && url.pathname !== '/live/stream') path = url.pathname;
    } catch (e) {}
    const p = realFetch.apply(this, arguments);
    if (path === null) return p;
    const id = ++seq;
    const rec = { path: path, part: partOf(path), at: Date.now(), left: false };
    pending.set(id, rec);
    const done = function (answered) {
      pending.delete(id);
      const now = Date.now(), took = now - rec.at;
      if (rec.part && took >= TRACE) trace('slow', rec.part, took);
      if (took >= LIMIT && !slowParts.has(rec.part)) slowParts.set(rec.part, { since: rec.at, path: rec.path, good: 0, goodAt: 0 });      // it was slow even if no tick saw it
      const s = slowParts.get(rec.part);
      if (s) {
        if (answered) { s.good++; if (!s.goodAt) s.goodAt = now; }          // an answer: the tab is back (the line goes after the debounce in check)
        else { s.good = 0; s.goodAt = 0; }                                    // a failed or dropped refresh is not an answer
      }
      check();
    };
    p.then(function (res) { done(!(res && res.ok === false)); }, function () { done(false); });
    return p;
  };
  // A page's own refresh: gives up after `ms` (45 s unless told otherwise) so one request that never comes back cannot hold the page on "loading" for ever.
  window.fetchWithin = function (url, ms, init) {
    const lim = ms || GIVE_UP;
    const c = typeof AbortController === 'function' ? new AbortController() : null;
    const part = partOf(String(url).split('?')[0]);
    const timer = c ? setTimeout(function () { try { trace('gaveup', part, lim); c.abort(); } catch (e) {} }, lim) : 0;
    const opts = Object.assign({}, init || {}, c ? { signal: c.signal } : {});
    const p = window.fetch(url, opts);
    const stop = function () { clearTimeout(timer); };
    p.then(stop, stop);
    return p;
  };
  setInterval(function () { hookTabs(); check(); }, 1000);
  hookTabs();
  try { if (document.querySelector && document.querySelector('.page-head')) ensure(); } catch (e) {}      // (reserved from the start)
  window.__slowPage = { check: check, pending: pending, leaving: leaving, trace: trace };
})();
"""
JS = JS.replace("__SLOW_WORDS__", json.dumps(WORDS)).replace("__SLOW_PARTS__", json.dumps(PARTS)).replace("__SLOW_MS__", str(SLOW_MS)) \
      .replace("__TRACE_MS__", str(TRACE_MS)).replace("__LEFT_MS__", str(LEFT_MS)).replace("__GIVE_UP_MS__", str(GIVE_UP_MS)).replace("__RECOVER_MS__", str(RECOVER_MS)).replace("__TABS__", json.dumps(TABS))
