"""One look for every set of steps (2026-11-23), built once.

Design: design/mockup-steps-look.html ("Decided look"), with design/gemini-steps-look.md. The director's words: "the left side colour and the border colour is enough, outside of the
step numbers" and "since this is CSS, it's a global change for these".

* `CSS` is the ONE block every steps card and every steps list uses. The card colours, the ring recipe and the spacing are the named `--mp-*` variables at the top of it, so changing the
  look of every steps card is one edit here. No page keeps its own steps CSS. Colours come from the theme variables only (no hex), so the light and dark themes both work.
* `JS` is the helper the page scripts call: `mpSteps(items, opts)` (the numbered list), `mpCard(items, opts)` (the accent-bar card around it: a heading, or a fold line with the address chip
  beside it), `mpPill(value)` (a typed value that copies when clicked), `mpChip(id, text)` (an address with its copy icon), and the one fold rule (`mpFoldOpen`, `mpFoldClick`).
* The few places written straight into the page's HTML use the same classes: `<div class="mp-card"><h4 class="mp-hd">...</h4><ol class="mp-steps">...</ol></div>`.

Plain strings spliced into multiproxy.py's page (so no doubled braces).
"""

CSS = r"""
  /* ---- Steps: one look for every set of steps (2026-11-23) -- mp-* classes. Change the look HERE and every steps card follows. Theme variables only. ---- */
  :root {
    --mp-card-bg: var(--panel);                                   /* the card: the page's own panel colour, no accent tint */
    --mp-card-line: var(--line);                                  /* its thin neutral border, and the rule under the heading */
    --mp-bar-w: 3px;                                              /* the accent left bar, the one coloured edge */
    --mp-ring-fill: 14%;                                          /* the number rings: a faint fill of the card's colour ... */
    --mp-ring-line: 45%;                                          /* ... and a thin ring of it */
    --mp-num: 21px;                                               /* the ring's size */
    --mp-gap: 10px;                                               /* the space between steps */
    --mp-pad: 12px 16px;                                          /* inside the card */
  }
  .mp-card { --mp-bar: var(--accent); --mp-c: var(--accent-text); margin:4px 0 14px; padding:var(--mp-pad); background:var(--mp-card-bg); border:1px solid var(--mp-card-line);
    border-left:var(--mp-bar-w) solid var(--mp-bar); border-radius:8px; position:relative }
  .mp-card.warn { --mp-bar: var(--warn); --mp-c: var(--warn-text) }
  .mp-card.bad { --mp-bar: var(--err); --mp-c: var(--err-text) }
  .mp-card > .mp-hd, .mp-card > summary { margin:0 0 6px; padding:0 0 10px; border-bottom:1px solid var(--mp-card-line); font-size:0.95rem; font-weight:600 }
  .mp-card > summary { display:flex; align-items:center; justify-content:flex-start; gap:12px; flex-wrap:wrap; cursor:pointer; list-style:none; color:var(--soft); font-weight:400; font-size:0.9rem }
  .mp-card > summary::-webkit-details-marker { display:none }
  .mp-card > summary::before { content:"\25B8"; color:var(--mp-c); margin-right:-4px }
  .mp-card[open] > summary::before { content:"\25BE" }
  .mp-card:not([open]) > summary { margin:0; padding:0; border-bottom:0 }
  /* folded: only the line, "> How to ...": no card, no accent bar, no border, no address chip, no rule (the open card is the calm steps card above) */
  .mp-card.mp-fold:not([open]) { background:none; border:0; border-radius:0; padding:0; box-shadow:none }
  .mp-card.mp-fold:not([open]) .mp-chip { display:none }
  .mp-card > summary:hover { color:var(--text) }
  .mp-card > summary:focus-visible { outline:2px solid var(--accent); outline-offset:2px }
  .mp-card > summary > .mp-fold-t { flex:none }
  .mp-steps { --mp-c: var(--accent-text); list-style:none; counter-reset:mp; margin:var(--mp-gap) 0 0; padding:0 }
  .mp-card .mp-steps { --mp-c: inherit }
  .mp-card > .mp-steps { margin-top:0 }
  .mp-card.mp-plain { margin:8px 0 }
  .mp-steps > li { counter-increment:mp; position:relative; margin:var(--mp-gap) 0; padding-left:calc(var(--mp-num) + 11px); font-size:0.9rem; line-height:1.5; color:var(--body, var(--text)) }
  .mp-steps > li:first-child { margin-top:0 } .mp-steps > li:last-child { margin-bottom:0 }
  .mp-steps > li::before { content:counter(mp); position:absolute; left:0; top:calc((1.5em - var(--mp-num)) / 2); width:var(--mp-num); height:var(--mp-num); box-sizing:border-box; border-radius:50%;
    display:flex; align-items:center; justify-content:center; font-size:0.75rem; font-weight:700; line-height:1; color:var(--mp-c);
    background:color-mix(in srgb, var(--mp-bar, var(--mp-c)) var(--mp-ring-fill), transparent); border:1px solid color-mix(in srgb, var(--mp-bar, var(--mp-c)) var(--mp-ring-line), transparent) }
  /* the small key button that replaces a repeated "Add a key" link beside a status that already says it (principle 16) */
  .key-ico { display:inline-flex; align-items:center; justify-content:center; width:28px; height:28px; padding:0; vertical-align:middle; background:transparent; border:1px solid var(--line); border-radius:6px; color:var(--muted); cursor:pointer }
  .key-ico:hover { color:var(--accent-text); border-color:var(--accent) }
  .key-ico:focus-visible { outline:2px solid var(--accent); outline-offset:2px }
  .key-ico svg { width:15px; height:15px; display:block }
  .mp-steps b { color:var(--text) }
  /* words in lines (mpLines): "- " lines are bullets. A warning in lines (mpWarnBody) has one sign, and every line under it starts where the first line's text does. */
  .mp-lines ul { margin:3px 0; padding-left:20px; list-style:disc } .mp-lines li { margin:2px 0 }
  .mp-lines > div + div { margin-top:3px }
  button.mp-modopen { flex:none; padding:2px 10px; margin-left:10px; font-size:0.82rem; line-height:1.3; vertical-align:middle }          /* the Skyrim mod warning's Open button: small, so its line keeps its height */
  .mp-warn { display:grid; grid-template-columns:auto minmax(0,1fr); column-gap:6px; text-align:left }
  /* One warning line (mpWarn, 2026-12-04, DESIGN.md "A warning line has a short lead-in, then the details"): the sign and a short bold amber lead-in (red for an error), then the details
     in normal text with compared values in small code chips. One line: long details end with an ellipsis, the full words are on hover. Theme variables only. */
  .mp-wl { display:flex; align-items:baseline; column-gap:6px; min-width:0; max-width:100%; white-space:nowrap; line-height:1.5; text-align:left }
  span.mp-wl { display:inline-flex; vertical-align:baseline }
  .mp-wl > .mp-wl-sign { flex:none }
  .mp-wl > .mp-wl-text { flex:0 1 auto; min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; color:var(--text); font-weight:400 }
  .mp-wl .mp-wl-lead { color:var(--warn-text); font-weight:600 }
  .mp-wl.bad .mp-wl-lead { color:var(--err-text) }
  .mp-wl .mp-wl-sep, .mp-wl-sep { color:var(--muted) }
  b.mp-wl-lead { color:var(--warn-text); font-weight:600 } b.mp-wl-lead.bad { color:var(--err-text) }          /* mpWarnText: the same words outside a line */
  code.mp-wl-v { font-family:Consolas, monospace; font-size:0.85em; padding:0 6px; border-radius:4px; background:var(--bg); border:1px solid var(--line); color:var(--text) }
  .mp-wl > .mp-wl-after { flex:none; display:inline-flex; align-items:baseline; gap:8px; white-space:nowrap }
  .mp-wl > .mp-wl-after:empty { display:none }
  .mp-wl button.mp-modopen { margin-left:4px }
  .mp-steps ul { margin:6px 0 0 4px; padding:0; list-style:none; display:flex; flex-direction:column; gap:7px }
  /* a step with a button (and maybe a progress strip) on it: the words, then the button at the end of the line, then a strip under it */
  .mp-steps > li.mp-act { display:flex; flex-wrap:wrap; align-items:center; column-gap:0 }
  .mp-act-text { flex:1 1 200px; min-width:0 }
  .mp-act-btn { flex:none; margin-left:auto; padding-left:10px }
  .mp-act-bar { flex:1 0 100%; height:9px; box-sizing:border-box }
  .mp-act-bar .lm-bar { width:100%; margin:4px 0 0 }
  /* the address with its copy icon (it sits right beside the heading) */
  .mp-chip { display:inline-flex; align-items:center; gap:8px; max-width:100%; font-family:Consolas, monospace; font-size:0.82rem; padding:3px 6px 3px 10px; border:1px solid var(--mp-card-line); border-radius:6px; background:color-mix(in srgb, var(--text) 5%, var(--bg)); color:var(--text) }
  .mp-chip > span { overflow-wrap:anywhere }
  .mp-copyi { background:transparent; border:0; padding:3px; margin:0; color:var(--muted); cursor:pointer; display:inline-flex; align-items:center; border-radius:4px }
  .mp-copyi:hover, .mp-copyi:focus-visible { color:var(--text); background:transparent }
  /* a typed value in a step: a small click-to-copy pill */
  :is(.mp-steps, .ov-urls, .mp-plainline) code.mp-cp { cursor:pointer; padding:1px 8px; border-radius:999px; border:1px solid color-mix(in srgb, var(--accent) 40%, var(--mp-card-line)); background:color-mix(in srgb, var(--accent) 10%, transparent); color:var(--accent-text); display:inline-flex; align-items:center; gap:5px }
  :is(.mp-steps, .ov-urls, .mp-plainline) code.mp-cp svg { width:12px; height:12px; color:var(--muted) }
  :is(.mp-steps, .ov-urls, .mp-plainline) code.mp-cp:hover, :is(.mp-steps, .ov-urls, .mp-plainline) code.mp-cp:focus-visible { border-color:var(--accent) }
  :is(.mp-steps, .ov-urls, .mp-plainline) code.mp-cp.done { color:var(--ok-text); border-color:color-mix(in srgb, var(--ok) 55%, var(--mp-card-line)) }
"""

JS = r"""// ---------------- Steps: one look for every set of steps (steps_ui.py) ----------------
const MP_COPY_SVG = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V6a2 2 0 0 1 2-2h9"/></svg>';
function mpEsc(s) { return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;'); }
// A value inside a quoted click action (onclick="f('...')"): quote marks and backslashes are taken out first, since the browser undoes HTML escaping before the action runs
// (the 4.3.1 security review's M1). Task keys and addresses never hold either.
function mpJsq(s) { return mpEsc(String(s == null ? '' : s).replace(/[\\']/g, '')); }
// Words in lines: "\n" starts a new line, and lines that begin "- " are bullets. Everything is escaped here.
function mpLines(text) {
  let h = '', list = '';
  const flush = () => { if (list) { h += '<ul>' + list + '</ul>'; list = ''; } };
  for (const line of String(text == null ? '' : text).split('\n')) {
    if (line.indexOf('- ') === 0) list += '<li>' + mpEsc(line.slice(2)) + '</li>';
    else { flush(); h += '<div>' + mpEsc(line) + '</div>'; }
  }
  flush();
  return '<div class="mp-lines">' + h + '</div>';
}
// What goes inside a warning line: one line is mpWarn's (a lead-in, then the details). Words in lines (a list the player reads through) keep one sign, every line under the first one's text.
function mpWarnBody(text) {
  const s = String(text == null ? '' : text);
  return s.indexOf('\n') < 0 ? mpWarn(s, { tag: 'span' }) : '<div class="mp-warn"><span>\u26a0\ufe0f</span>' + mpLines(s) + '</div>';
}
// One step is a string of HTML, or { html, cls } for a step that needs a class of its own (a step with a button: cls 'mp-act').
function mpStep(x) {
  if (x && typeof x === 'object') return '<li' + (x.cls ? ' class="' + mpEsc(x.cls) + '"' : '') + '>' + x.html + '</li>';
  return '<li>' + x + '</li>';
}
// A step that has a button (and maybe a strip for progress under it): the words, the button at the end of the line, a reserved strip so the card never changes size.
function mpActStep(text, btn, bar) {
  return { cls: 'mp-act', html: '<span class="mp-act-text">' + text + '</span><span class="mp-act-btn">' + (btn || '') + '</span><span class="mp-act-bar">' + (bar || '') + '</span>' };
}
// A numbered list on its own is never drawn bare (2026-11-23): `mpSteps` returns the steps card (no heading, for a place that already has its own), `mpList` is the list inside it.
function mpSteps(items, opts) {
  const o = Object.assign({}, opts || {}); delete o.style;
  return '<div class="mp-card mp-plain">' + mpList(items, o) + '</div>';
}
// The numbered list. opts: { id, cls, style }.
function mpList(items, opts) {
  const o = opts || {};
  return '<ol class="mp-steps' + (o.cls ? ' ' + mpEsc(o.cls) : '') + '"' + (o.id ? ' id="' + mpEsc(o.id) + '"' : '') + (o.style ? ' style="' + mpEsc(o.style) + '"' : '') + '>' + (items || []).map(mpStep).join('') + '</ol>';
}
// A typed value that copies when clicked ("Copied" flashes). Ordinary words stay plain bold.
function mpPill(value) {
  const v = String(value);
  return '<code class="mp-cp" role="button" tabindex="0" title="Copy" data-copy="' + mpEsc(v) + '" onclick="mpCopyPill(this)" onkeydown="if (event.key === \'Enter\' || event.key === \' \') { event.preventDefault(); mpCopyPill(this); }">' + mpEsc(v) + MP_COPY_SVG + '</code>';
}
// The amber warning for a task SkyrimNet sends as plain `multiproxy` that MultiProxy can't tell apart, in lines (one sign, like mpWarnBody): what is wrong, what to enter
// (**bold** words), the task's own name to copy, and one line for each thing that is true meanwhile.
function mpPlainName(n) {
  const line = h => '<div>' + h + '</div>';
  return '<div class="mp-warn"><span>\u26a0\ufe0f</span><div class="mp-lines">' + line(mpWarnSoft(n.text)) + line(mpWarnSoft(n.enter)) + line(mpPill(n.name)) +
    (n.after || []).map(a => line(mpWarnSoft(a))).join('') + '</div></div>';
}
function mpCopyPill(el) {
  try { navigator.clipboard.writeText(el.getAttribute('data-copy') || ''); } catch (e) {}
  if (el.classList.contains('done')) return;
  const o = el.innerHTML; el.classList.add('done'); el.textContent = 'Copied';
  setTimeout(() => { el.innerHTML = o; el.classList.remove('done'); }, 1200);
}
// The key icon button: a key glyph, the tooltip and accessible name are the label ("Add a key"); it goes where the text link went.
function keyIconButton(id, label) {
  const l = String(label).replace(/"/g, '&quot;');
  return '<button type="button" class="key-ico" title="' + l + '" aria-label="' + l + '" onclick="goProviderKey(\'' + String(id).replace(/\\/g, '\\\\').replace(/'/g, "\\'") + '\')"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="7.5" cy="15.5" r="4.5"/><path d="M10.7 12.3L21 2"/><path d="M17 6l3 3"/><path d="M14 9l2.5 2.5"/></svg></button>';
}
// An address with its copy icon. `id` is the span that holds the text (a page can update it later).
function mpChip(id, text) {
  return '<span class="mp-chip"><span' + (id ? ' id="' + mpEsc(id) + '"' : '') + '>' + mpEsc(text) + '</span><button type="button" class="mp-copyi" title="Copy" aria-label="Copy the address" onclick="event.stopPropagation(); mpCopyIcon(this)">' + MP_COPY_SVG + '</button></span>';
}
function mpCopyIcon(btn) {
  const t = btn.previousElementSibling;
  try { navigator.clipboard.writeText((t && t.textContent) || ''); } catch (e) {}
  const o = btn.innerHTML; btn.textContent = 'Copied'; setTimeout(() => { btn.innerHTML = o; }, 1200);
}
// ---- the one fold rule (the person's own click wins; until then the card opens by itself while the thing is not ready) ----
const mpFoldUser = {};                   // key -> true/false once the person has opened or folded that card (kept while the page stays open)
function mpFoldOpen(key, auto) { return mpFoldUser[key] !== undefined ? !!mpFoldUser[key] : !!auto; }
function mpFoldClick(ev, key, effective) { ev.preventDefault(); mpFoldUser[key] = !effective; }          // (the card draws itself again right after, see `redraw` below)
// The card around a set of steps. opts:
//   title   the heading (a card that does not fold keeps its own heading), tag: 'h3' | 'h4' (default h4)
//   fold    { key, auto, redraw, chip } -> the card folds: the fold line IS the heading (no second heading inside), the address chip sits right beside it. `auto` = open by itself
//           (true while the thing is not ready), `redraw` = the page's own call that draws it again, run right after the click (for example 'vcRender()').
//   variant 'warn' (amber) | 'bad' (red) for fix-it steps; setup steps stay the accent.   name: the Start here name (shBox, the hide button).   id, cls, extra (html after the list)
function mpCard(items, opts) {
  const o = opts || {};
  const cls = 'mp-card' + (o.variant === 'warn' ? ' warn' : o.variant === 'bad' ? ' bad' : '') + (o.cls ? ' ' + mpEsc(o.cls) : '');
  const attrs = (o.id ? ' id="' + mpEsc(o.id) + '"' : '') + (o.aria ? ' role="group" aria-label="' + mpEsc(o.aria) + '"' : '');
  const list = mpList(items, o.list) + (o.extra || '');
  let html;
  if (o.fold) {
    const f = o.fold, open = mpFoldOpen(f.key, f.auto);
    html = '<details class="' + cls + ' mp-fold"' + attrs + (open ? ' open' : '') + '><summary onclick="mpFoldClick(event, \'' + String(f.key).replace(/\\/g, '\\\\').replace(/'/g, "\\'") + '\', ' + open + '); ' + (f.redraw || '') + '"><span class="mp-fold-t">' + mpEsc(o.title) + '</span>' + (f.chip || '') + '</summary>' + list + '</details>';
  } else {
    const tag = o.tag === 'h3' ? 'h3' : 'h4';
    html = '<div class="' + cls + '"' + attrs + '>' + (o.title ? '<' + tag + ' class="mp-hd">' + mpEsc(o.title) + '</' + tag + '>' : '') + list + '</div>';
  }
  return o.name && typeof shBox === 'function' ? shBox(o.name, html) : html;
}
// ---- One warning line (2026-12-04, DESIGN.md "A warning line has a short lead-in, then the details") ----
// The words are "⚠️ Lead · details": an optional sign (⚠️, or 🛑 for an error), a short lead-in naming the problem, " · ", then the details, where `a value` is a small code chip
// and **a button or setting name** is bold.
// With no " · " the words are one piece: short ones (up to MP_WL_SHORT characters) are all lead-in, longer ones are all details. Drawn on one line, cut with an ellipsis, full words on hover.
const MP_WL_SHORT = 48;
const MP_WL_SIGNS = ['⚠️', '⚠', '🛑'];
function mpWarnParts(text) {
  let s = String(text == null ? '' : text).trim(), sign = '';
  for (const g of MP_WL_SIGNS) if (s.indexOf(g) === 0) { sign = g; s = s.slice(g.length).trim(); break; }
  const at = s.indexOf(' · ');
  if (at > 0) return { sign, lead: s.slice(0, at).trim(), rest: s.slice(at + 3).trim() };
  return s.length <= MP_WL_SHORT ? { sign, lead: s, rest: '' } : { sign, lead: '', rest: s };
}
// The plain words (no sign, no chip marks): for a hover title, an aria-label or a place that can only show text.
function mpWarnPlain(text) {
  const p = mpWarnParts(text);
  return [p.lead, p.rest].filter(Boolean).join(' · ').replace(/`([^`]*)`/g, '$1').replace(/\*\*(.+?)\*\*/g, '$1');
}
// The details as HTML: escaped, `a value` is a small code chip and **a button, tab or setting name** is bold.
function mpWarnRest(rest) {
  return mpEsc(rest).replace(/`([^`]*)`/g, (_, v) => '<code class="mp-wl-v">' + v + '</code>').replace(/\*\*(.+?)\*\*/g, '<b>$1</b>');
}
// The words alone, no sign and no line around them (the lead-in bold amber, red with `err`): for a table cell, a list line, or a line that already has its sign.
function mpWarnText(text, err) {
  const p = mpWarnParts(text);
  return (p.lead ? '<b class="mp-wl-lead' + (err || p.sign === '🛑' ? ' bad' : '') + '">' + mpEsc(p.lead) + '</b>' : '') + (p.lead && p.rest ? '<span class="mp-wl-sep"> · </span>' : '') + mpWarnRest(p.rest);
}
// For a place that shows words of several kinds (a note, a reason, a line in a list): words written "Lead-in · details" get mpWarnText's shape, anything else is plain details.
function mpWarnSoft(text) { return String(text == null ? '' : text).indexOf(' · ') > 0 ? mpWarnText(text) : mpWarnRest(String(text == null ? '' : text)); }
// The line. opts: { err (red, 🛑), tag ('div' or 'span'), cls, id, attrs (raw attributes), title (the hover words; default: the plain words), html (the details are already HTML),
// after (HTML after the words: a button, a link; never cut) }.
// With `html` some callers pass words they already made safe (the Overview's device notes, the Decisions rows) and some don't (the Voice tab, Providers): the lead-in is
// undone first and made safe once, so it never reads "didn&#39;t" on screen and is never left raw.
function mpWarnUnesc(s) { return String(s).replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&amp;/g, '&'); }
function mpWarn(text, opts) {
  const o = opts || {}, p = mpWarnParts(text), err = !!o.err || p.sign === '🛑';
  if (!p.lead && !p.rest) return '';
  const sign = err ? '🛑' : '⚠️', tag = o.tag === 'span' ? 'span' : 'div';
  const rest = o.html ? p.rest : mpWarnRest(p.rest);
  const title = o.title != null ? o.title : (o.html ? String(mpWarnPlain(text)).replace(/<[^>]*>/g, '').replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&#39;/g, "'") : mpWarnPlain(text));
  return '<' + tag + ' class="mp-wl' + (err ? ' bad' : '') + (o.cls ? ' ' + mpEsc(o.cls) : '') + '"' + (o.id ? ' id="' + mpEsc(o.id) + '"' : '') + (title ? ' title="' + mpEsc(title) + '"' : '') + (o.attrs ? ' ' + o.attrs : '') + '>' +
    '<span class="mp-wl-sign">' + sign + '</span><span class="mp-wl-text">' + (p.lead ? '<b class="mp-wl-lead">' + mpEsc(o.html ? mpWarnUnesc(p.lead) : p.lead) + '</b>' : '') + (p.lead && p.rest ? '<span class="mp-wl-sep"> · </span>' : '') + rest + '</span>' +
    (o.after ? '<span class="mp-wl-after">' + o.after + '</span>' : '') + '</' + tag + '>';
}
// The same words and line built as elements, for pages that never set innerHTML from what the server sent (Quick Test). mpWarnNodes: the words alone (like mpWarnText);
// mpWarnEl: the whole line (like mpWarn; opts: err, cls, tag, role). mpWarnNodes gives a list of elements and strings, for append(...) or replaceChildren(...).
function mpWarnNodes(text, err) {
  const p = mpWarnParts(text), f = [], el = (tag, cls, t) => { const e = document.createElement(tag); if (cls) e.className = cls; e.textContent = t; return e; };
  if (p.lead) f.push(el('b', 'mp-wl-lead' + (err || p.sign === '🛑' ? ' bad' : ''), p.lead));
  if (p.lead && p.rest) f.push(el('span', 'mp-wl-sep', ' · '));
  String(p.rest).split(/(`[^`]*`|\*\*.+?\*\*)/).forEach(s => {
    if (!s) return;
    if (s[0] === '`' && s.length > 1 && s[s.length - 1] === '`') f.push(el('code', 'mp-wl-v', s.slice(1, -1)));
    else if (s.indexOf('**') === 0 && s.length > 4) f.push(el('b', '', s.slice(2, -2)));
    else f.push(s);
  });
  return f;
}
function mpWarnEl(text, opts) {
  const o = opts || {}, p = mpWarnParts(text), err = !!o.err || p.sign === '🛑';
  const line = document.createElement(o.tag === 'span' ? 'span' : 'div'), sign = document.createElement('span'), words = document.createElement('span');
  line.className = 'mp-wl' + (err ? ' bad' : '') + (o.cls ? ' ' + o.cls : '');
  line.title = mpWarnPlain(text);
  if (o.role) line.setAttribute('role', o.role);
  sign.className = 'mp-wl-sign'; sign.textContent = err ? '🛑' : '⚠️';
  words.className = 'mp-wl-text'; words.append(...mpWarnNodes(text, err));
  line.append(sign, words);
  return line;
}

// The Skyrim mod warning's Open button (skyrim_mod_check.py; Overview's SkyrimNet row and the Voice tab's Ready voices line, 2026-12-04): Explorer with the mod zip selected,
// through the Settings page's own route, or the release page when there's no zip (a zip install), as Settings does. No button when there's neither.
function mpModOpenBtn(mod) {
  const m = mod || {}, url = /^https:[/][/]/.test(m.releaseUrl || '') ? m.releaseUrl : '';
  if (!m.line || (!m.package && !url)) return '';
  return '<button type="button" class="ghost mp-modopen" data-pkg="' + (m.package ? '1' : '') + '" data-url="' + mpEsc(url) + '" onclick="event.stopPropagation(); mpModOpen(this)">Open</button>';
}
async function mpModOpen(btn) {
  const url = btn.dataset.url || '';
  if (btn.dataset.pkg) {
    try { const r = await fetch('/config/settings/open-folder', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ what: 'mod' }) }); if (r.ok) return; } catch (e) {}
  }
  if (url) window.open(url, '_blank', 'noopener');          // no zip here (or it went missing): the release page instead
}
"""
