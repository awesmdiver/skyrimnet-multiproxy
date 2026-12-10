"""Pop-ups that stay until you close them (2026-12-08): the keyboard's half.

A pop-up that holds typed words or work in progress marks its backdrop (`.op-modal`) with `data-stay`. Its own module sees to it that a click outside and Escape do not close it;
this shared script keeps keyboard focus inside it: Tab goes round, a click on the dimmed page takes nothing away, and a redraw (a take arriving) gives focus and the text cursor
back to the same control. A question opened on top of it keeps its own focus.
"""

JS = r"""
// ---------------- pop-ups that stay (popup_stay_ui.py) ----------------
const PS_CAN = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), summary, [tabindex]:not([tabindex="-1"])';
let psLast = null;          // the last control that had focus in a pop-up that stays: { box, el }
function psBox() {
  const all = document.querySelectorAll('.op-modal[data-stay]');
  for (let i = all.length - 1; i >= 0; i--) if (all[i].getClientRects().length) return all[i];
  return null;
}
function psOnTop(box, el) { const m = el && el.closest && el.closest('.op-modal'); return !!m && m !== box; }
function psList(box) { return Array.from(box.querySelectorAll(PS_CAN)).filter(e => e.getClientRects().length); }
function psDialog(box) {
  const d = box.firstElementChild;
  if (!d) return;
  if (!d.hasAttribute('tabindex')) d.setAttribute('tabindex', '-1');
  d.focus({ preventScroll: true });
}
// The same control after a redraw: by its id, else only one that does and says exactly the same (never just "the one in that place": Enter must not press something else).
function psSame(box, old) {
  if (old.id) return psList(box).find(e => e.id === old.id) || null;
  const what = e => e.tagName + '|' + e.getAttribute('onclick') + '|' + e.getAttribute('onchange') + '|' + e.textContent;
  return psList(box).find(e => what(e) === what(old)) || null;
}
function psRestore() {
  const box = psBox();
  if (!box) { psLast = null; return; }
  const at = document.activeElement;
  if (at && (box.contains(at) || psOnTop(box, at))) return;
  const old = psLast && psLast.box === box ? psLast.el : null, to = old ? psSame(box, old) : null;
  if (!to) { psDialog(box); return; }
  const from = old.selectionStart, end = old.selectionEnd;
  to.focus({ preventScroll: true });
  try { if (from != null) to.setSelectionRange(from, end); } catch (e) {}
}
function psKey(e) {
  if (e.key !== 'Tab') return;
  const box = psBox(), at = document.activeElement;
  if (!box || psOnTop(box, at)) return;
  const list = psList(box), i = list.indexOf(at);
  if (!list.length) { e.preventDefault(); psDialog(box); }
  else if (e.shiftKey && i <= 0) { e.preventDefault(); list[list.length - 1].focus(); }
  else if (!e.shiftKey && (i < 0 || i === list.length - 1)) { e.preventDefault(); list[0].focus(); }
}
function psFocused(e) {
  const box = psBox();
  if (!box) return;
  if (box.contains(e.target)) psLast = { box: box, el: e.target };
  else if (!psOnTop(box, e.target)) psRestore();
}
function psDown(e) { if (e.target && e.target.matches && e.target.matches('.op-modal[data-stay]')) e.preventDefault(); }          // (the dimmed page: focus stays where it was)
if (typeof MutationObserver !== 'undefined' && document.body) {
  document.addEventListener('keydown', psKey, true);
  document.addEventListener('focusin', psFocused, true);
  document.addEventListener('mousedown', psDown, true);
  new MutationObserver(psRestore).observe(document.body, { childList: true, subtree: true });
}
"""
