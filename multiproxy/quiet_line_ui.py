"""The "Why is it quiet?" line's look (5.0, 2026-12-04; design/mockup-skyrimnet-api-voice-features.html, Revision 4): one muted line of fixed height under the voice, on the
Voice tab (voice_ui.vcRunBar, while the voice is ready) and on a voice's Speeds page (speeds_kinds_ui.skDrawPage). Empty when all is quiet, and it always keeps its height,
so nothing below it moves. Making voice and Waiting on the AI carry the small turning ring of the voice's Start button (none under reduced motion); Waiting on SkyrimNet has none.

A page draws `qlLine()` where the line goes; the line then asks `/config/voice/quiet` (quiet_line.py) about once a second while it is on screen and the browser tab is shown,
and updates only itself (outside the page's own redraw). It stops asking by itself once no line is on screen.
"""

CSS = r"""
  /* "Why is it quiet?" (quiet_line_ui.py): one line of fixed height under the voice; empty keeps its height */
  .ql-line { height:1.5rem; line-height:1.5rem; margin-top:6px; color:var(--muted); font-size:0.9rem; white-space:nowrap; overflow:hidden; text-overflow:ellipsis }
  .ql-ring { display:inline-block; box-sizing:border-box; width:0.85em; height:0.85em; margin-right:0.5em; vertical-align:-0.1em; border-radius:50%;
    border:2px solid color-mix(in srgb, var(--accent) 30%, transparent); border-top-color:var(--accent); animation:qlSpin 0.8s linear infinite }
  @keyframes qlSpin { to { transform:rotate(360deg) } }
  @media (prefers-reduced-motion:reduce) { .ql-ring { display:none } }
  /* On the Voice tab the words sit at the end of the voice's own row (2026-12-05, design/mockup-voice-quiet-line-placement.html): " · " only when there are words */
  .ql-in { color:var(--muted) }
  .ql-in:not(:empty)::before { content:' \00B7  ' }
"""

JS = r"""
// ---- "Why is it quiet?" (quiet_line_ui.py): the line under the voice ----
const QL_WORDS = {
  making: who => who ? 'Making voice for ' + who : 'Making voice',
  ai: () => 'Waiting on the AI',
  skyrimnet: () => 'Waiting on SkyrimNet',
};
let qlState = null, qlTimer = null, qlAsking = false;
function qlEsc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]); }
function qlInner(s) {
  const f = s && QL_WORDS[s.state];
  if (!f) return '';
  return (s.state === 'skyrimnet' ? '' : '<span class="ql-ring" aria-hidden="true"></span>') + qlEsc(f(s.who));
}
function qlLine() {
  if (!qlTimer) { qlTimer = setInterval(qlTick, 1000); setTimeout(qlTick, 0); }
  const h = qlInner(qlState);
  return '<div class="ql-line" data-ql role="status" aria-live="polite" title="' + qlEsc(h ? h.replace(/<[^>]*>/g, '') : '') + '">' + h + '</div>';
}
// The same words inline, at the end of a row (the Voice tab's voice row): empty when all is quiet, and the row's height never changes.
function qlInline() {
  if (!qlTimer) { qlTimer = setInterval(qlTick, 1000); setTimeout(qlTick, 0); }
  return '<span class="ql-in" data-ql role="status" aria-live="polite">' + qlInner(qlState) + '</span>';
}
async function qlTick() {
  const els = Array.from(document.querySelectorAll('[data-ql]'));
  if (!els.some(e => e.offsetParent !== null)) { clearInterval(qlTimer); qlTimer = null; return; }          // (no line on screen: stop asking; the next qlLine starts again)
  if (document.hidden || qlAsking) return;
  qlAsking = true;
  try { const r = await fetch('/config/voice/quiet'); if (r.ok) qlState = await r.json(); } catch (e) {}
  qlAsking = false;
  const h = qlInner(qlState), t = h.replace(/<[^>]*>/g, '');
  for (const e of document.querySelectorAll('[data-ql]')) if (e.innerHTML !== h) { e.innerHTML = h; e.title = t; }
}
"""
