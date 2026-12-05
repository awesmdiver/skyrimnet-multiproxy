"""The stacked-layers icon with a count ("what runs on this device") and its popover: ONE definition for every page that has it (Benchmarks' "Test on" list, the Other devices
device headers, and any later page: docs/UX-PRINCIPLES.md principle 18). A title ("Running on <device> (N)") and the names one per line, top to bottom, each with its small status
dot; opens on hover and on keyboard focus, closes on blur. At most about eight lines tall, then it scrolls inside itself; a long name wraps instead of being cut.
Where the pill sits (absolute on a card, inline in a header) stays with each page's own CSS; the look of the pill and the popover is only here."""

CSS = r"""
  .bm-svc-pill { display:inline-flex; align-items:center; gap:5px; padding:2px 9px; border-radius:99px; background:var(--panel); border:1px solid var(--line); color:var(--muted); font-size:0.78rem; font-weight:600 }
  .bm-svc-pill svg { width:14px; height:14px; color:var(--ok) }
  .bm-svc:hover .bm-svc-pill, .bm-svc:focus-within .bm-svc-pill { border-color:var(--accent); color:var(--text) }
  .bm-svc-pop { position:absolute; right:0; bottom:calc(100% + 6px); min-width:13rem; max-width:min(24rem, 80vw); padding:10px 12px; border-radius:9px; background:color-mix(in srgb, var(--text) 6%, var(--panel)); border:1px solid var(--line); box-shadow:0 12px 28px color-mix(in srgb, var(--bg) 60%, transparent); opacity:0; visibility:hidden; transition:opacity 0.15s; z-index:5 }
  .bm-svc:hover .bm-svc-pop, .bm-svc:focus-within .bm-svc-pop { opacity:1; visibility:visible }
  .bm-svc-pop .pt { color:var(--accent-text); font-size:0.68rem; font-weight:700; letter-spacing:0.07em; text-transform:uppercase; margin-bottom:6px; padding-bottom:5px; border-bottom:1px solid var(--line); white-space:nowrap }
  .bm-pdot { display:inline-block; width:8px; height:8px; border-radius:50%; background:var(--ok); flex:none }
  .bm-svc-pop ul { margin:0; padding:0 4px 0 0; list-style:none; max-height:12.5rem; overflow-y:auto; scrollbar-width:thin; scrollbar-color:var(--line2) transparent }          /* about eight lines, then it scrolls inside itself */
  .bm-svc-pop li { display:flex; gap:7px; align-items:flex-start; font-size:0.82rem; line-height:1.35; margin:4px 0; overflow-wrap:anywhere }
  .bm-svc-pop li .bm-pdot { margin-top:0.38em }
  .bm-pdot.bm-grey { background:var(--muted) }
  .bm-svc-pop li.bm-strong { font-weight:700 }
  /* { fixed: true }: a pill inside a card or table that would clip the list (the Overview Machines card): it sits in the flow and the list is placed on the screen when it opens */
  .bm-svc.bm-svc-fixed { position:relative; right:auto; bottom:auto }
  .bm-svc-fixed .bm-svc-pop { position:fixed; bottom:auto; right:auto; z-index:60 }
  @media (prefers-reduced-motion:reduce) { .bm-svc-pop { transition:none } }
"""

JS = r"""// ---------------- the layers icon and its popover (layers_pop_ui.py: the one shared definition) ----------------
const LP_LAYERS = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/></svg>';
// Under the pill, on the screen (for `fixed`): below it, kept inside the window.
function lpPlace(el) {
  const p = el && el.querySelector ? el.querySelector('.bm-svc-pop') : null;
  if (!p || !el.getBoundingClientRect) return;
  const r = el.getBoundingClientRect();
  p.style.top = (r.bottom + 6) + 'px';
  p.style.left = Math.max(8, Math.min(r.left, (window.innerWidth || 1200) - 260)) + 'px';
}
// `title` is the whole "Running on <device> (N)" line; `items` are the names (already only what is running or ready), or { text, strong, grey } for a line in bold or with a grey
// dot (one that isn't known to be running). No icon when there are none.
// `opts.fixed`: place the list on the screen instead of on the pill; `opts.cls`: extra class on the pill. A click on the pill never reaches the row or link around it.
function lpLayers(title, items, opts) {
  if (!items || !items.length) return '';
  const o = opts || {};
  return '<span class="bm-svc' + (o.fixed ? ' bm-svc-fixed' : '') + (o.cls ? ' ' + o.cls : '') + '" tabindex="0" aria-label="' + esc(title) + '"' + (o.fixed ? ' onmouseenter="lpPlace(this)" onfocus="lpPlace(this)"' : '') + ' onclick="event.preventDefault(); event.stopPropagation()"><span class="bm-svc-pill">' + LP_LAYERS + items.length + '</span>' +
    '<span class="bm-svc-pop" role="tooltip"><div class="pt">' + esc(title) + '</div><ul>' + items.map(i => { const x = typeof i === 'string' ? { text: i } : i; return '<li' + (x.strong ? ' class="bm-strong"' : '') + '><i class="bm-pdot' + (x.grey ? ' bm-grey' : '') + '"></i><span>' + esc(x.text) + '</span></li>'; }).join('') + '</ul></span></span>';
}
"""
