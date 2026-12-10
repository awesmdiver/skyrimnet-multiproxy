"""The Quick Test tab as three cards (2026-11-24), as in design/mockup-quick-test-page.html: "Try a provider", "Try a Quick decision" and "Check it like SkyrimNet".

Each card has an accent heading (with a small line beside it when it has one), and on the right a fold called "How this test works" that holds the card's steps in the app's shared steps
look (`mpSteps`). The fold is open the first time the person sees the tab and folded after that; their own click wins (the shared fold rule, `mpFoldOpen`). Each test's body is plain
markup in the pane (inside `#qsBodies`, hidden until built); `QS_SECTIONS` below is the list the tab walks: an id, a title, an optional small line, the steps and `body()`, the function
that gives the element to show. The body is moved, not copied, so every control keeps its id and state.

To add a quick test: put its markup in a `<div id="qsBody-<id>">` inside `#qsBodies` (multiproxy.py's Quick Test pane) and add one entry to `QS_SECTIONS`.

One test at a time (2026-12-05, design/mockup-quick-test-redesign-for-review.html): the Jump to pills switch which card shows (the others are hidden, never scrolled past), the
picked pill is lit, and the tab opens on the last one picked (kept in this browser; the first visit opens Try a provider). The scenario's purpose line ("Tests ...") sits just
under the pickers, above the panes (`qsPurpose`, the line `#qsPurp-<id>` each body carries; hidden when there is none, so no empty row is left), with no period; the title line keeps
only the card's small line (the director, 2026-12-05, after Gemini's review: design/mockup-quick-decision-page-for-review.html).

Shared look for the three tests' contents (qc-*): the cards, a row of pickers, two panes side by side (stacked under 860 px), a pane header with small tags, the empty line, and
the amber/faded counts of a table. Theme variables only.
"""

CSS = r"""
  /* Quick Test cards (2026-11-24) -- qc-* classes; the steps card is the shared mp-card */
  .qc-card { background:var(--panel); border:1px solid var(--line); border-radius:10px; margin:0 0 14px; overflow:hidden }
  .qc-card[hidden] { display:none }
  .qc-head { display:flex; justify-content:space-between; align-items:center; gap:12px; padding:12px 16px; border-bottom:1px solid var(--line) }
  .qc-title { color:var(--accent-text); font-size:0.74rem; font-weight:700; letter-spacing:0.07em; text-transform:uppercase; flex:1 1 auto; min-width:0; white-space:nowrap; overflow:hidden; text-overflow:ellipsis }
  .qc-head .qc-fold { flex:0 0 auto; white-space:nowrap }
  .qc-sub { color:var(--muted); font-size:0.84rem; font-weight:400; letter-spacing:0; text-transform:none; margin-left:10px }
  .qc-purp-line { color:var(--muted); font-size:0.88rem; margin:-8px 0 16px }          /* "Tests ..." under the pickers, above the panes */
  .qc-purp-line[hidden] { display:none }
  .qc-fold { background:transparent; border:0; padding:2px 4px; color:var(--soft); font:inherit; font-size:0.85rem; cursor:pointer; border-radius:6px }
  .qc-fold::before { content:"\25B8"; color:var(--muted); margin-right:7px }
  .qc-fold[aria-expanded="true"]::before { content:"\25BE" }
  .qc-fold:hover { color:var(--text) }
  .qc-fold:focus-visible { outline:2px solid var(--accent); outline-offset:2px }
  .qc-steps { padding:12px 16px 0 }
  .qc-steps .mp-card { margin:0 }
  .qc-body { padding:14px 16px }
  .qc-row { display:grid; gap:10px; margin-bottom:14px }
  .qc-row.r4 { grid-template-columns:minmax(0, 1fr) minmax(0, 1fr); grid-template-rows:auto auto; grid-auto-flow:column; gap:12px 14px; margin-bottom:20px }      /* Provider over Model, Ready-made over Recent lines: lined up with the two panes below (2026-12-05) */
  .qc-row.r2 { grid-template-columns:1fr 1.4fr }
  .qc-row select, .qc-row input { width:100%; min-width:0; font-family:system-ui,sans-serif; font-size:0.86rem }
  .qc-lab { font-size:0.78rem; color:var(--muted); margin:0 0 4px; display:block }
  .qc-line { color:var(--muted); font-size:0.84rem; margin:-8px 0 12px }
  .qc-split { display:grid; grid-template-columns:minmax(0, 1fr) minmax(0, 1fr); gap:14px; align-items:stretch }
  .qc-pane { display:flex; flex-direction:column; gap:10px; padding:14px; border-radius:9px; background:var(--bg); border:1px solid var(--line); min-width:0 }
  .qc-pane .qt-field { margin:0 }
  .qc-pane textarea { width:100%; box-sizing:border-box }
  .qc-pane details > summary { cursor:pointer; color:var(--soft); font-size:0.85rem }
  .qc-pane details[open] > summary { margin-bottom:8px }
  .qc-actions { display:flex; gap:8px; align-items:center; flex-wrap:wrap }
  .qc-rh { display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap; color:var(--muted); font-size:0.72rem; font-weight:700; letter-spacing:0.06em; text-transform:uppercase }
  .qc-tags { display:inline-flex; gap:6px; flex-wrap:wrap; text-transform:none; letter-spacing:0; font-weight:400 }
  .qc-tag { border:1px solid var(--line); border-radius:999px; padding:1px 9px; font-size:0.74rem; color:var(--soft); background:var(--panel) }
  .qc-empty { color:var(--muted); font-style:italic; font-size:0.9rem }
  .qc-out { min-height:2.4em; overflow-wrap:anywhere }
  /* the boxes that hold long text: thin dark scroll bars (2026-12-05) */
  .qc-pane textarea, .qc-pane .qc-out, .qc-pane .dq-state { scrollbar-width:thin; scrollbar-color:var(--line) transparent }
  @media (max-width:860px) { .qc-row.r4, .qc-row.r2, .qc-split { grid-template-columns:1fr } .qc-row.r4 { grid-auto-flow:row } }
"""

JS = r"""// ---------------- Quick Test cards ----------------
// One entry per quick test: id, title, the small line beside it (or ''), the steps of its "How this test works" fold, and the function that gives its body element.
const QS_SECTIONS = [
  { id: 'provider', title: 'Try a provider', sub: 'Try a provider before you play', body: () => $('qsBody-provider'),
    steps: ['Pick a provider and model.', 'Pick a ready-made scenario or one of your recent lines.', 'Press <b>Send</b>.', 'Read the reply beside the prompt. Type more under it to keep talking.', 'Recent lines show up once SkyrimNet sends dialogue or voice.'] },
  { id: 'decision', title: 'Try a Quick decision', sub: "See how a model makes SkyrimNet's quick calls", body: () => $('qsBody-decision'),
    steps: ['Pick who should answer.', 'Keep the sample scenario or pick another.', 'Press <b>Send</b>.', 'Read the answers beside the scene.'] },
  { id: 'check', title: 'Check it like SkyrimNet', sub: 'See how a model holds up in the game', body: () => $('qsBody-check'),
    steps: ['Pick a model.', 'Press <b>Check it</b>. It takes about a minute and uses the model the way the game does.', 'Read the three lines. A green dot means the model can handle it.'] },
];

// "Seen before" is kept in this browser: the fold opens the first time and is folded after that. A failed read counts as seen (folded).
function qsSeen(id) { try { return localStorage.getItem('qsSeen-' + id) === '1'; } catch (e) { return true; } }
function qsMarkSeen(id) { try { localStorage.setItem('qsSeen-' + id, '1'); } catch (e) {} }
function qsFoldKey(id) { return 'qs-' + id; }
const qsOpenAtStart = {};          // whether each fold opened by itself when the tab was built (the first visit)
function qsFoldIsOpen(id) { return mpFoldOpen(qsFoldKey(id), !!qsOpenAtStart[id]); }

function qsDrawFold(s) {
  const open = qsFoldIsOpen(s.id), btn = $('qsFold-' + s.id), host = $('qsSteps-' + s.id);
  if (btn) btn.setAttribute('aria-expanded', open ? 'true' : 'false');
  if (host) { host.hidden = !open; host.innerHTML = open ? mpSteps(s.steps) : ''; }
}
function qsFold(id) {
  const s = QS_SECTIONS.find(x => x.id === id);
  mpFoldSet(qsFoldKey(id), !qsFoldIsOpen(id));          // the person's own click wins from now on
  qsMarkSeen(id);
  qsDrawFold(s);
}

// One test at a time: the card picked last (this browser), else the first.
function qsPageSaved() { try { return localStorage.getItem('qsPage') || ''; } catch (e) { return ''; } }
let qsPage = '';
function qsShow(id) {
  const key = String(id || '').replace(/^qs-/, '');
  if (!QS_SECTIONS.some(s => s.id === key)) return;
  qsPage = key;
  for (const s of QS_SECTIONS) { const c = $('qs-' + s.id); if (c) c.hidden = s.id !== key; }
  try { localStorage.setItem('qsPage', key); } catch (e) {}
}
// The scenario's purpose ("Tests ..."), on its own line under the pickers, no period; with none the line is hidden, so no empty row is left.
function qsPurpose(id, text) {
  const t = String(text || '').trim().replace(/[.\s]+$/, ''), p = $('qsPurp-' + id);
  if (p) { p.textContent = t; p.hidden = !t; }
}

function qsBuild() {
  const host = $('qsList');
  if (!host || host.childElementCount) return;
  for (const s of QS_SECTIONS) {
    const card = document.createElement('div');
    card.className = 'qc-card'; card.id = 'qs-' + s.id;
    const head = document.createElement('div'); head.className = 'qc-head';
    const title = document.createElement('span'); title.className = 'qc-title'; title.id = 'qsTitle-' + s.id; title.textContent = s.title;
    const sub = document.createElement('span'); sub.className = 'qc-sub'; sub.textContent = s.sub || '';
    title.appendChild(sub);
    title.title = title.textContent;                 // (the whole line on hover, when it is cut)
    const fold = document.createElement('button');
    fold.type = 'button'; fold.className = 'qc-fold'; fold.id = 'qsFold-' + s.id; fold.textContent = 'How this test works';
    fold.setAttribute('aria-expanded', 'false');
    fold.addEventListener('click', () => qsFold(s.id));
    head.append(title, fold);
    const steps = document.createElement('div'); steps.className = 'qc-steps'; steps.id = 'qsSteps-' + s.id; steps.hidden = true;
    const body = document.createElement('div'); body.className = 'qc-body';
    body.appendChild(s.body());                      // moved, not copied: every control keeps its id and its state
    card.append(head, steps, body);
    host.appendChild(card);
    qsOpenAtStart[s.id] = !qsSeen(s.id);
    qsDrawFold(s);
    qsMarkSeen(s.id);                                // shown once: from the next visit on the fold starts folded
  }
  $('qsBodies').remove();
  const extra = $('qtExtraField'); if (extra) extra.open = mpFoldOpen('qt-extra');          // "Additional context": as the person left it
  const saved = qsPageSaved();
  qsShow(QS_SECTIONS.some(s => s.id === saved) ? saved : QS_SECTIONS[0].id);
}
qsBuild();
"""

# The shared "Jump to" row (jump_ui.py) over the three cards. Spliced after jump_ui.JUMP_JS, because the cards' script above runs before the row's script exists. A card's heading is a
# span (not an h3, so jumpIds would not find it): the links take each card's own title from QS_SECTIONS, the same words the heading shows.
# One card at a time: a pill switches the card (show), the lit pill is the card showing (current), and the row shows however short the page is (minTall 0).
JUMP_JS = r"""jumpRegister('qsJump', 'paneQuick', () => QS_SECTIONS.map(s => ['qs-' + s.id, s.title]).filter(l => $(l[0])), { minTall: 0, show: qsShow, current: () => 'qs-' + qsPage });
"""
