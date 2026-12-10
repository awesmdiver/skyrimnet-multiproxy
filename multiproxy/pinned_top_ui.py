"""The top of the dashboard stays put (2026-12-07, design/mockup-pinned-header.html, version A): the title line (name, version, its links), the tagline and the tab row with the cog
stay at the top while any page scrolls. Each page's first lines scroll away.

Three sticky pieces, not one wrapper, so the page looks as before at rest: the title line sticks at the top, the tagline just below it, and the tab row below that.

The pinned height is measured (the lines wrap on a narrow window) and kept in CSS variables:
  --sub-top  where the tagline stops (the title line's height)
  --pin-top  where the tab row stops
  --pin-h    the whole pinned height: anything else that sticks goes at `top:var(--pin-h, 0px)`
`html { scroll-padding-top }` makes every scrollIntoView, deep link and focus scroll land below it; a script that works out a scroll position itself takes `mpPinH()` off.
Stacking: above page content (menus there reach 40), below pop-ups (50 and up).
On a short window (600 px high and less) the space above the title tightens and the tagline scrolls away; it also does when the three would take more than 40% of the window.
If the title line and the tab row alone would take more than that, only the tab row stays.
"""

CSS = r"""
  /* The pinned top -- see pinned_top_ui.py. The numbers here are only what is used until the script has measured. */
  :root { --sub-top:48px; --pin-top:82px; --pin-h:122px }
  html { scroll-padding-top:var(--pin-h) }
  body { margin-top:20px }          /* with the title line's own 12px this is the same 32px as before, and the pinned title keeps that 12px above it */
  body > .page-head { position:sticky; top:0; z-index:46; padding-top:12px }
  body > .subtitle { position:sticky; top:var(--sub-top); z-index:45; margin-bottom:0; padding-bottom:14px }          /* the gap under it is padding, so it is solid too */
  body > .tabs { position:sticky; top:var(--pin-top); z-index:45 }
  /* solid behind all three, out to the page's own side padding, so nothing shows through or peeks out beside them */
  body > .page-head::before, body > .subtitle::before, body > .tabs::before { content:""; position:absolute; z-index:-1; top:-1px; bottom:-1px; left:calc(0px - var(--page-pad)); right:calc(0px - var(--page-pad)); background:var(--bg) }
  /* focusing a link or tab up here must not scroll the page (it is already in view, inside the scroll padding) */
  body > .page-head *, body > .tabs * { scroll-margin-top:calc(0px - var(--pin-h)) }
  html.mp-pin-tabs body > .page-head, html.mp-pin-no-tag body > .subtitle { position:relative; top:0 }
  @media (max-height:600px) { body { margin-top:28px } body > .page-head { padding-top:4px } }
"""

JS = r"""// ---------------- The pinned top (pinned_top_ui.py): measure it ----------------
const MP_PIN_MOST = 0.4;          // the pinned part never takes more than this share of the window: the tagline gives way first, then the title line
const MP_PIN_SHORT = 600;         // a window this high or less is short (the same number as the CSS): the tagline scrolls away
function mpPinH() {
  try { return parseFloat(document.documentElement.style.getPropertyValue('--pin-h')) || 0; } catch (e) { return 0; }
}
function mpPinMeasure() {
  try {
    const head = document.querySelector('body > .page-head'), tag = document.querySelector('body > .subtitle'), tabs = document.querySelector('body > .tabs'), root = document.documentElement;
    if (!head || !tag || !tabs) return;
    const h = head.getBoundingClientRect().height, s = tag.getBoundingClientRect().height, t = tabs.getBoundingClientRect().height;
    const high = window.innerHeight || Infinity, most = MP_PIN_MOST * high;
    const only = h + t > most;
    const noTag = only || high <= MP_PIN_SHORT || h + s + t > most;
    root.classList.toggle('mp-pin-tabs', only);
    root.classList.toggle('mp-pin-no-tag', noTag);
    const top = only ? 0 : noTag ? h : h + s;
    root.style.setProperty('--sub-top', h + 'px');
    root.style.setProperty('--pin-top', top + 'px');
    root.style.setProperty('--pin-h', (top + t) + 'px');
  } catch (e) {}
}
try {
  window.addEventListener('resize', mpPinMeasure);
  if (window.ResizeObserver) {          // (a link that arrives later, the tester line or a wrapped tab row changes the height)
    const ro = new ResizeObserver(mpPinMeasure);
    for (const el of document.querySelectorAll('body > .page-head, body > .subtitle, body > .tabs')) ro.observe(el);
  }
} catch (e) {}
mpPinMeasure();
"""
