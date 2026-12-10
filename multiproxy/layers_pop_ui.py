"""The stacked-layers icon with a count ("what runs on this device") and its popover: ONE definition for every page that has it (Benchmarks' "Test on" list, the Other devices
device headers, and any later page: docs/UX-PRINCIPLES.md principle 18). A title ("Running on <device> (N)") and the names one per line, top to bottom, each with its small status
dot; opens on hover and on keyboard focus, closes on blur. At most about eight lines tall, then it scrolls inside itself; a long name wraps instead of being cut.
With `opts.pin` (the Overview's Machines card, whose list holds buttons) a click keeps it open until a click elsewhere or Escape, the pointer can cross from the icon into it, the
open one stays open across the page's redraws (`lpKeep`), a line may carry a muted line under it and a button, and the icon turns amber or red when something there needs a look.
Where the pill sits (absolute on a card, inline in a header) stays with each page's own CSS; the look of the pill and the popover is only here, and so is WHERE THE LIST OPENS: it is
placed on the screen (`lpPlace`), so no card or table can clip it. A page never positions `.bm-svc-pop` itself."""

CSS = r"""
  .bm-svc-pill { display:inline-flex; align-items:center; gap:5px; padding:2px 9px; border-radius:99px; background:var(--panel); border:1px solid var(--line); color:var(--muted); font-size:0.78rem; font-weight:600 }
  .bm-svc-pill svg { width:14px; height:14px; color:var(--ok) }
  .bm-svc:hover .bm-svc-pill, .bm-svc:focus-within .bm-svc-pill { border-color:var(--accent); color:var(--text) }
  .bm-svc-pop { position:fixed; top:0; left:0; min-width:13rem; max-width:min(24rem, 80vw); padding:10px 12px; border-radius:9px; background:color-mix(in srgb, var(--text) 6%, var(--panel)); border:1px solid var(--line); box-shadow:0 12px 28px color-mix(in srgb, var(--bg) 60%, transparent); opacity:0; visibility:hidden; transition:opacity 0.15s; z-index:60 }
  .bm-svc:hover .bm-svc-pop, .bm-svc:focus-within .bm-svc-pop { opacity:1; visibility:visible }
  .bm-svc-pop .pt { color:color-mix(in srgb, var(--accent-text) 80%, var(--text)); font-size:0.68rem; font-weight:700; letter-spacing:0.07em; text-transform:uppercase; margin-bottom:6px; padding-bottom:5px; border-bottom:1px solid var(--line); white-space:nowrap }
  .bm-pdot { display:inline-block; width:8px; height:8px; border-radius:50%; background:var(--ok); flex:none }
  .bm-svc-pop ul { margin:0; padding:0 4px 0 0; list-style:none; max-height:12.5rem; overflow-y:auto; scrollbar-width:thin; scrollbar-color:var(--line2) transparent }          /* about eight lines, then it scrolls inside itself */
  .bm-svc-pop li { display:flex; gap:7px; align-items:flex-start; font-size:0.82rem; line-height:1.35; margin:4px 0; overflow-wrap:anywhere }
  .bm-svc-pop li .bm-pdot { margin-top:0.38em }
  .bm-pdot.bm-grey { background:var(--muted) }
  .bm-svc-pop li.bm-strong { font-weight:700 }
  /* { fixed: true }: the pill sits in the flow (the Overview Machines card, Routing's task box) */
  .bm-svc.bm-svc-fixed { position:relative; right:auto; bottom:auto }
  .bm-pdot.bm-amber { background:var(--warn) } .bm-pdot.bm-red { background:var(--err) }
  /* { pin: id }: shown only by .bm-open (lpShow / lpClose), one fixed width, long names wrap */
  .bm-svc.bm-svc-pin:hover .bm-svc-pop, .bm-svc.bm-svc-pin:focus-within .bm-svc-pop { opacity:0; visibility:hidden }
  .bm-svc.bm-svc-pin.bm-open .bm-svc-pop { opacity:1; visibility:visible }
  .bm-svc-pin .bm-svc-pop { box-sizing:border-box; width:min(23rem, 92vw); min-width:0; max-width:none; white-space:normal; text-align:left; cursor:default }
  .bm-svc-pin .bm-svc-pop .pt { white-space:normal; overflow-wrap:anywhere }
  .bm-svc-pin .bm-svc-pop ul { max-height:min(19rem, 60vh) }
  .bm-svc-pin .bm-svc-pop li { display:grid; grid-template-columns:auto minmax(0, 1fr) auto; column-gap:7px; align-items:start; margin:6px 0 }
  .bm-svc-pop li button { grid-column:3; grid-row:1; margin:-2px 0 -3px; font-size:0.76rem; line-height:1.3; padding:1px 10px }
  .bm-svc-pop .bm-why { grid-column:2 / -1; color:var(--muted); font-size:0.8rem; line-height:1.4; margin-top:2px }
  .bm-svc-pop .bm-why.bm-bad { color:var(--err-text) }
  .bm-svc-pop li.bm-muted > span { color:var(--muted) }
  .bm-svc-pop li.bm-grp, .bm-svc-pin .bm-svc-pop li.bm-grp { display:block; color:color-mix(in srgb, var(--muted) 80%, var(--text)); font-size:0.7rem; font-weight:700; letter-spacing:0.06em; text-transform:uppercase; margin:9px 0 3px }
  .bm-svc-pop li.bm-plain, .bm-svc-pin .bm-svc-pop li.bm-plain { display:block; color:var(--text) }          /* (its own colour: the cell around it is muted) */
  .bm-svc.bm-warn .bm-svc-pill, .bm-svc.bm-warn .bm-svc-pill svg { color:var(--warn-text); border-color:var(--warn) }
  .bm-svc.bm-bad .bm-svc-pill, .bm-svc.bm-bad .bm-svc-pill svg { color:var(--err-text); border-color:var(--err) }
  @media (prefers-reduced-motion:reduce) { .bm-svc-pop { transition:none } }
"""

JS = r"""// ---------------- the layers icon and its popover (layers_pop_ui.py: the one shared definition) ----------------
const LP_LAYERS = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/></svg>';
// The list's place on the screen: below the pill (above when there is no room below), kept inside the window.
function lpPlace(el) {
  const p = el && el.querySelector ? el.querySelector('.bm-svc-pop') : null;
  if (!p || !el.getBoundingClientRect) return;
  const r = el.getBoundingClientRect(), w = p.offsetWidth || 260, h = p.offsetHeight || 0, vw = window.innerWidth || 1200, vh = window.innerHeight || 800;
  const below = r.bottom + 6, above = r.top - h - 6;
  p.style.top = (below + h <= vh - 8 ? below : (above >= 8 ? above : Math.max(8, vh - h - 8))) + 'px';
  p.style.left = Math.max(8, Math.min(r.left, vw - w - 8)) + 'px';
}
// The one open `pin` popover: { id, pinned }. Hover and focus open it; a click (the icon, or anything in the list) pins it; the icon again, a click elsewhere or Escape closes it.
let lpOpen = null, lpTimer = null, lpQuiet = false;
function lpFind(id) { return Array.from(document.querySelectorAll('.bm-svc-pin')).find(x => x.getAttribute('data-lp') === id) || null; }
function lpMark(el, on) { el.classList.toggle('bm-open', on); el.setAttribute('aria-expanded', on ? 'true' : 'false'); if (on) lpPlace(el); }
function lpShow(id, pinned) {
  clearTimeout(lpTimer);
  if (lpOpen && lpOpen.id !== id) lpClose();
  const el = lpFind(id);
  if (!el) return;
  lpOpen = { id: id, pinned: !!pinned || !!(lpOpen && lpOpen.pinned) };
  lpMark(el, true);
}
function lpClose(back) {
  clearTimeout(lpTimer);
  if (!lpOpen) return;
  const el = lpFind(lpOpen.id);
  lpOpen = null;
  if (!el) return;
  lpMark(el, false);
  if (back && el.contains(document.activeElement)) { lpQuiet = true; try { el.focus(); } finally { lpQuiet = false; } }
}
function lpEnter(el) { if (!lpQuiet) lpShow(el.getAttribute('data-lp'), false); }
function lpLeave(el) {
  const id = el.getAttribute('data-lp');
  if (!lpOpen || lpOpen.id !== id || lpOpen.pinned) return;
  clearTimeout(lpTimer);
  lpTimer = setTimeout(() => { if (lpOpen && lpOpen.id === id && !lpOpen.pinned) lpClose(); }, 180);
}
function lpBlur(e, el) {
  if (lpQuiet || (e.relatedTarget && el.contains(e.relatedTarget))) return;
  if (lpOpen && lpOpen.id === el.getAttribute('data-lp') && !lpOpen.pinned) lpClose();
}
function lpClick(e, el) {
  const id = el.getAttribute('data-lp'), inList = !!(e.target && e.target.closest && e.target.closest('.bm-svc-pop'));
  if (!inList && lpOpen && lpOpen.id === id && lpOpen.pinned) lpClose(); else lpShow(id, true);
}
// Around a redraw that replaces the icons: the open list stays open, and keyboard focus stays on its icon.
function lpKeep(draw) {
  const was = lpOpen ? lpFind(lpOpen.id) : null, focused = !!(was && was.contains(document.activeElement));
  lpQuiet = true;
  try {
    draw();
    if (!lpOpen) return;
    const el = lpFind(lpOpen.id);
    if (!el) { lpOpen = null; return; }
    lpMark(el, true);
    if (focused) el.focus();
  } finally { lpQuiet = false; }
}
if (typeof document !== 'undefined' && document.addEventListener && typeof window !== 'undefined' && !window.__lpKeys) {
  window.__lpKeys = true;
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && lpOpen) lpClose(true); });
  document.addEventListener('click', e => { if (lpOpen && !(e.target && e.target.closest && e.target.closest('.bm-svc-pin'))) lpClose(); }, true);
  const again = () => {          // every list that is showing follows its pill
    const el = lpOpen ? lpFind(lpOpen.id) : null;
    if (el) lpPlace(el);
    document.querySelectorAll('.bm-svc:not(.bm-svc-pin):hover, .bm-svc:not(.bm-svc-pin):focus').forEach(lpPlace);
  };
  if (window.addEventListener) { window.addEventListener('scroll', again, true); window.addEventListener('resize', again); }
  // A page that redraws under a still pointer makes a new, unplaced list: place it.
  if (typeof MutationObserver !== 'undefined' && document.documentElement) new MutationObserver(again).observe(document.documentElement, { childList: true, subtree: true });
}
// `title` is the popover's heading; `items` are the names, or { text, strong, grey } for a line in bold or with a grey dot (one that isn't known to be running), and with
// `opts.pin` also { dot: 'amber' | 'red', muted, why, whyBad, btn (its button's HTML) }. { group } is a small heading over the lines after it, { text, plain } a line with no dot. No
// icon when there are none.
// `opts.fixed`: the pill sits in the flow (the list is always placed on the screen); `opts.cls`: extra class on the pill; `opts.pin`: its id (see above); `opts.count`: the number on the icon when it
// is not the number of lines; `opts.level`: 'warn' or 'bad' colours the icon; `opts.label`: the icon's spoken name. A click on the pill never reaches the row or link around it.
function lpLayers(title, items, opts) {
  if (!items || !items.length) return '';
  const o = opts || {};
  const line = i => {
    const x = typeof i === 'string' ? { text: i } : i;
    if (x.group) return '<li class="bm-grp">' + esc(x.group) + '</li>';
    if (x.plain) return '<li class="bm-plain">' + esc(x.text) + '</li>';
    const cls = [x.strong ? 'bm-strong' : '', x.muted ? 'bm-muted' : ''].filter(Boolean).join(' ');
    return '<li' + (cls ? ' class="' + cls + '"' : '') + '><i class="bm-pdot' + (x.grey ? ' bm-grey' : (x.dot ? ' bm-' + x.dot : '')) + '"></i><span>' + esc(x.text) + '</span>' + (x.btn || '') +
      (x.why ? '<span class="bm-why' + (x.whyBad ? ' bm-bad' : '') + '">' + esc(x.why) + '</span>' : '') + '</li>';
  };
  const on = o.pin ? ' data-lp="' + esc(o.pin) + '" role="group" aria-expanded="false" onmouseenter="lpEnter(this)" onmouseleave="lpLeave(this)" onfocusin="lpEnter(this)" onfocusout="lpBlur(event, this)"'
    : ' onmouseenter="lpPlace(this)" onfocus="lpPlace(this)"';
  return '<span class="bm-svc' + (o.fixed ? ' bm-svc-fixed' : '') + (o.pin ? ' bm-svc-pin' : '') + (o.level ? ' bm-' + o.level : '') + (o.cls ? ' ' + o.cls : '') + '" tabindex="0" aria-label="' + esc(o.label || title) + '"' + on +
    ' onclick="event.preventDefault(); event.stopPropagation()' + (o.pin ? '; lpClick(event, this)' : '') + '"><span class="bm-svc-pill">' + LP_LAYERS + (o.count != null ? o.count : items.length) + '</span>' +
    '<span class="bm-svc-pop" role="' + (o.pin ? 'dialog' : 'tooltip') + '"><div class="pt">' + esc(title) + '</div><ul>' + items.map(line).join('') + '</ul></span></span>';
}
"""
