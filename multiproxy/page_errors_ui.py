"""The dashboard page tells the log about its own errors (2026-11-20).

A player's Voice, Decision and Help pages stayed on their loading text while the server log showed a quiet, healthy start. A script error in the browser (or a browser that
cannot reach something) leaves a page like that, and the server cannot see it. This script is its own `<script>` in the page's head, ahead of the big one, so even a script that
fails to load at all (a syntax error) is still reported. It sends small reports to `POST /config/page-error` (see page_trace.py for what the server keeps of them):

- `hello`  the browser's own identification, once, when the page opens
- `error`  a script error or a promise nobody caught
- `draw`   a tab that could not draw (a page's own load failed, or it is still on its loading text after 20 s)

It never throws and never waits: a report that cannot be sent is dropped. At most 20 a page, the same error once.
"""

JS = r"""// ---------------- The page's own errors go to the log ----------------
(function () {
  var MAX = 20, STILL_MS = 20000, sent = 0, seen = {}, since = {};
  var HOLDERS = [['vcBody', 'voice'], ['dcBody', 'decisions'], ['mdBody', 'models'], ['helpPage', 'help']];
  function tabKey() {
    try {
      var a = document.querySelector('.tab.active');
      if (a && a.id) return String(a.id).replace(/^tab/, '').toLowerCase();
      if (document.querySelector('.tab-cog.active')) return 'settings';
    } catch (e) {}
    return '';
  }
  function send(o) {
    try {
      if (typeof XMLHttpRequest !== 'function') return;
      var x = new XMLHttpRequest();
      x.open('POST', '/config/page-error');
      x.setRequestHeader('Content-Type', 'application/json');
      x.setRequestHeader('X-MultiProxy', '1');
      x.onerror = function () {};
      x.send(JSON.stringify(o));
    } catch (e) {}
  }
  function report(kind, message, script, line, tab) {
    try {
      var key = kind + '|' + (tab || '') + '|' + message + '|' + script + '|' + line;
      if (seen[key] || sent >= MAX) return;
      seen[key] = 1; sent++;
      send({ kind: kind, tab: tab || tabKey(), message: String(message || '').slice(0, 400), script: String(script || '').slice(0, 200), line: +line || 0 });
    } catch (e) {}
  }
  try { send({ kind: 'hello', ua: String(navigator.userAgent || '').slice(0, 300) }); } catch (e) {}
  try {
    window.addEventListener('error', function (e) { if (e && e.message) report('error', e.message, e.filename, e.lineno); });
    window.addEventListener('unhandledrejection', function (e) { var r = e && e.reason; report('error', (r && r.message) || String(r), (r && r.fileName) || '', 0); });
  } catch (e) {}
  // A page whose own load or draw failed calls this: the line in the log, and the loading text (if it is still there) is replaced by the page's own "couldn't read" line.
  window.reportDrawFailure = function (tab, reason, boxId, text) {
    try {
      report('draw', (reason && reason.message) || String(reason || 'unknown'), '', 0, tab);
      var box = boxId && document.getElementById(boxId);
      if (box && /Looking at your devices|Loading help/.test(box.textContent || '')) { if (String(text || '').indexOf(' · ') > 0 && typeof mpWarn === 'function') box.innerHTML = mpWarn(text, { err: true, cls: 'lm-err' }); else { box.innerHTML = '<div class="lm-err"></div>'; box.firstChild.textContent = text; } }          // "Lead-in · details": the shared warning line
    } catch (e) {}
  };
  // Any tab left on its loading text for 20 s says so once, with whether the browser has the page hidden (a hidden page used to ask for nothing).
  try {
    setInterval(function () {
      var now = Date.now();
      HOLDERS.forEach(function (h) {
        var el = document.getElementById(h[0]);
        var loading = !!el && el.offsetParent !== null && /Looking at your devices|Loading help/.test(el.textContent || '');
        if (!loading) { delete since[h[0]]; return; }
        if (!since[h[0]]) since[h[0]] = now;
        else if (now - since[h[0]] >= STILL_MS) report('draw', 'still on its loading text after 20 s (page hidden: ' + (document.hidden ? 'yes' : 'no') + ')', '', 0, h[1]);
      });
    }, 5000);
  } catch (e) {}
})();
"""
