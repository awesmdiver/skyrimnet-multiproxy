"""**Voice** on the Routing page (design/mockup-voice-backup.html): the primary and its backups as the flow map's own cards (fm-* classes), "+ Add backup", and Save / Undo
as any task has. It is offered on the Flow map only: never in Task settings or Busy and failing.

Drawn from `voice` in the map's read ({places, options, counts}; voice_backups_wiring.view). Calls: `POST /config/voice/backups` ({places}) and `.../backups/setup` ({pc}).
Plain strings, spliced into the page after routing_map_ui; classes it adds are `vb-*`. Every server string goes through esc(); buttons say which row by its place in the list.
"""

CSS = r"""
  /* Voice on Routing (voice_backups_ui.py): the cards are the flow map's; only the "+ Add backup" list is its own */
  .vb-pop { margin:12px auto 0; width:min(30rem, 100%); background:var(--panel); border:1px solid var(--line2); border-radius:9px; padding:6px }
  .vb-row { display:flex; align-items:center; justify-content:space-between; gap:12px; width:100%; box-sizing:border-box; padding:7px 10px; font-size:0.86rem; color:var(--body) }
  button.vb-row, button.vb-row:hover { background:transparent; border:0; text-align:left; font:inherit; font-size:0.86rem; color:var(--body); cursor:pointer }
  button.vb-row:hover { background:color-mix(in srgb, var(--text) 8%, transparent); color:var(--text) }
  .vb-row small, .vb-row .lm-link { white-space:nowrap }
"""

JS = r"""
const VB_ID = '__voice';
const VB_NAME = 'Voice';
const VB_ADD = '+ Add backup';
const VB_SETUP = 'Set it up on the Voice tab';
const VB_SETUP_KEY = 'Add your Inworld key';          // Inworld needs only its key (Providers)
const VB_FOOT = "A line goes to the backup when the primary fails. Lines already playing don't switch.";
const VB_LINES = { today: 'lines today', week: 'lines in 7 days' };
const VB_HUB_ALL = (n, p) => n + (n === 1 ? ' line' : ' lines') + ' · ' + p + '% by the Primary';
const VB_HUB_BACKUP = (n, b) => n + (n === 1 ? ' line' : ' lines') + ' · ' + b + ' by the Backup';

let vb = { draft: null, saving: false, error: '', adding: false, shown: false, drag: null };

function vbData() { return (fm.data && fm.data.voice) || null; }
function vbEntry() {
  const d = vbData(), first = d && d.places[0];
  return d ? { id: VB_ID, keys: [VB_ID], labels: [VB_NAME], dot: first ? first.dot : 'grey', word: first ? first.state : '' } : null;
}
function vbOn() { return fm.view === 'map' && fm.task === VB_ID && !fm.draft && !!vbData(); }

// the places as drawn: the saved ones, or the unsaved order
function vbCards() {
  const d = vbData();
  if (!vb.draft) return d.places;
  return vb.draft.map(id => {
    const saved = d.places.find(p => p.id === id);
    if (saved) return Object.assign({}, saved, { lit: saved.lit });
    const o = d.options.find(x => x.id === id) || { label: id, state: '' }, parts = String(o.label).split(' · ');
    return { id: id, model: parts[0], where: parts.slice(1).join(' · '), state: o.state || '', dot: o.state === 'Ready' ? 'green' : 'grey', lit: false };
  });
}
function vbIds() { return vb.draft ? vb.draft.slice() : vbData().places.map(p => p.id); }
function vbPending() {          // for the map's "Save your changes to Voice?" (fmPending)
  return vb.draft ? { task: VB_ID, name: VB_NAME, canSave: true, save: vbSave, discard: vbUndoQuiet } : null;
}
function vbUndoQuiet() { vb.draft = null; vb.error = ''; }
function vbChange(ids) {
  const saved = vbData().places.map(p => p.id);
  vb.draft = JSON.stringify(ids) === JSON.stringify(saved) ? null : ids;
  vb.error = '';
  fmRender();
}

function vbCardHtml(c, i, count, counts, total) {
  const move = count > 1, name = c.model + ' · ' + c.where;
  const head = '<div class="fm-nh">' + (move ? '<button type="button" class="fm-grip" data-fk="grip' + i + '" aria-label="' + esc(FM_MOVE_LABEL(name)) + '" title="' + esc(FM_MOVE_LABEL(name)) + '" onkeydown="vbGripKey(event,' + i + ')">⋮⋮</button>' : '') +
    '<span class="fm-role">' + esc(fmRole('order', i)) + '</span>' + (move ? '<button type="button" class="fm-x" data-fk="x' + i + '" aria-label="' + esc(FM_REMOVE_LABEL(name)) + '" title="' + esc(FM_REMOVE_LABEL(name)) + '" onclick="vbRemove(' + i + ')">×</button>' : '') + '</div>';
  const drag = move ? ' draggable="true" ondragstart="vbDragStart(event,' + i + ')" ondragover="vbDragOver(event)" ondragleave="fmDragLeave(event)" ondrop="vbDrop(event,' + i + ')" ondragend="vbDragEnd()"' : '';
  const n = counts[c.id] || 0;
  const unsaved = !!vb.draft && fmNotSaved(vbData().places.map(p => p.id), c.id, i, true);
  return '<li class="fm-node' + (c.lit ? ' lit' : '') + '" data-fm-card="' + i + '"' + drag + '>' + head + '<div class="fm-nm" title="' + esc(c.model) + '">' + esc(c.model) + '</div>' +
    '<span class="fm-svc" title="' + esc(c.where) + '">' + esc(c.where) + '</span><div class="fm-state"><span><span class="fm-dot ' + (unsaved ? 'grey' : c.dot) + '"></span>' + esc(unsaved ? FM_CARD_UNSAVED : c.state) + '</span></div>' +
    '<div class="fm-stats"><strong>' + n + '</strong> ' + esc(VB_LINES[fm.period]) + (total ? ' · ' + Math.round(100 * n / total) + '%' : '') + '</div><div class="fm-note"></div></li>';
}

function vbAddHtml() {
  const taken = vbIds();
  const rows = vbData().options.concat(vbData().places.filter(p => !taken.includes(p.id)).map(p => ({ id: p.id, label: p.model + ' · ' + p.where, state: p.state })));
  return '<div class="vb-pop">' + rows.map((o, i) => taken.includes(o.id) ? '' : o.setup
    ? '<div class="vb-row"><span class="lm-muted">' + esc(o.label) + '</span><a class="lm-link" role="button" tabindex="0" data-fk="vbs' + i + '" onclick="vbSetup(' + i + ')" onkeydown="if(event.key===\'Enter\'||event.key===\' \'){event.preventDefault();vbSetup(' + i + ');}">' + esc(o.id === 'inworld' ? VB_SETUP_KEY : VB_SETUP) + '</a></div>'
    : '<button type="button" class="vb-row" data-fk="vbo' + i + '" onclick="vbAdd(' + i + ')"><span>' + esc(o.label) + '</span><small class="lm-muted">' + esc(o.state) + '</small></button>').join('') + '</div>';
}
function vbRow(i) {
  const d = vbData(), taken = vbIds();
  return d.options.concat(d.places.filter(p => !taken.includes(p.id)).map(p => ({ id: p.id }))) [i];
}

function vbFootHtml() {
  let h = '<div class="fm-foot"><span class="lm-muted">' + esc(VB_FOOT) + '</span></div>';
  const err = vb.error ? '<div class="fm-err lm-warn" role="alert">' + mpWarnBody(vb.error) + '</div>' : '';
  return h + (vb.draft ? fmStickHtml(fmBarHtml('', esc(FM_UNSAVED_WHY), 'vbUndo', 'vbSave', vb.saving, false) + err) : err);
}

function vbRender() {
  if (vb.drag !== null) return;
  const cards = vbCards(), counts = (vbData().counts || {})[fm.period] || {}, stacked = fmStacked();
  const total = cards.reduce((n, c) => n + (counts[c.id] || 0), 0);
  const lit = cards.findIndex(c => c.lit);
  vb.shown = true;
  if (typeof vcIwAskAhead === 'function') vcIwAskAhead(vbData().askAhead);
  fm.cards = cards.map(() => ({})); fm.until = []; fm.grey = [];
  fm.targets = lit >= 0 ? [{ i: lit, kind: lit ? 'stand' : 'flow' }] : [{ i: 0, kind: 'dead' }];
  const name = document.getElementById('fmPickName'), btn = document.getElementById('fmPickBtn');
  if (name && name.textContent !== VB_NAME) name.textContent = VB_NAME;
  if (btn) { btn.setAttribute('aria-label', 'Task: ' + VB_NAME); btn.title = VB_NAME; }
  const ct = document.getElementById('fmCt');
  if (ct && ct.textContent !== FM_HEAD) ct.textContent = FM_HEAD;
  const rule = ((fm.data.hows || []).find(h => h.id === 'order') || {}).label || 'Primary, then backups';
  fmSet('fmRule', '<span class="fm-seg" role="group" aria-label="Rule"><button type="button" aria-pressed="true">' + esc(rule) + '</button></span>');
  fmSet('fmCustomBar', '');
  for (const [id, p] of [['fmToday', 'today'], ['fmWeek', 'week']]) { const b = document.getElementById(id); if (b) b.setAttribute('aria-pressed', fm.period === p ? 'true' : 'false'); }
  const backup = total - (counts[(cards[0] || {}).id] || 0);
  const box = document.getElementById('fmHub');
  if (box && box.classList) box.classList.toggle('fm-haspill', false);
  fmSet('fmHub', '<b>' + esc(VB_NAME) + '</b>' + (total ? '<small>' + esc(backup ? VB_HUB_BACKUP(total, backup) : VB_HUB_ALL(total, 100)) + '</small>' : '') + '<div class="fm-say" role="status"></div>');
  const canvas = document.getElementById('fmCanvas');
  if (canvas && canvas.classList) { canvas.classList.toggle('fm-stack', stacked); canvas.classList.toggle('fm-compact', !stacked && fmCompact(cards.length, true)); }
  let h = '<ol class="fm-chain" aria-label="Voices">';
  cards.forEach((c, i) => {
    if (i) {
      const n = cards.slice(i).reduce((sum, x) => sum + (counts[x.id] || 0), 0);
      h += fmBridgeHtml({ cls: n ? 'past' : 'unused', text: FM_PASSED(n) }, stacked);
    }
    h += vbCardHtml(c, i, cards.length, counts, total);
  });
  fmSet('fmChain', h + '<li class="fm-add"><button type="button" data-fk="add" aria-expanded="' + !!vb.adding + '" onclick="vbAddToggle()">' + esc(VB_ADD) + '</button></li></ol>');
  fmSet('fmAdd', vb.adding ? vbAddHtml() : '');
  fmSet('fmNotes', '');
  fmSet('fmFoot', vbFootHtml());
  fmSet('fmUnder', '');
  fmFocusAfter('fmMap');
  if (fm.open) fmPickList();
  fmWires();
}
function vbLeave() {          // another task is on screen: the voice's own list goes
  if (!vb.shown) return;
  vb.shown = false; vb.adding = false; vb.error = '';
  fmSet('fmAdd', '');
}

function vbAddToggle() { vb.adding = !vb.adding; fmRender(); }
function vbAdd(i) {
  const o = vbRow(i);
  if (!o) return;
  if (o.ask) { vcModal = { type: 'iw', then: () => vbYes(o.id) }; vcModalDraw(); return; }          // the Voice tab's own question; No changes nothing
  vb.adding = false; fm.focus = 'add';
  vbChange(vbIds().concat([o.id]));
}
async function vbYes(id) {          // the yes is saved, then it joins as the last backup (never the primary)
  vb.error = '';
  try { await lmPost('/config/voice/inworld', { confirm: true, words: 2 }); }
  catch (e) { vb.error = e.status ? e.message : FM_FAILED; fmRender(); return; }
  await fmLoad(true);
  vb.adding = false; fm.focus = 'add';
  if (!vbIds().includes(id)) vbChange(vbIds().concat([id]));
}
function vbRemove(i) { const ids = vbIds(); if (ids.length > 1) { ids.splice(i, 1); fm.focus = 'add'; vbChange(ids); } }
function vbMove(from, to) {
  const ids = vbIds();
  if (from < 0 || from >= ids.length || to < 0 || to >= ids.length || from === to) return;
  ids.splice(to, 0, ids.splice(from, 1)[0]);
  fm.focus = 'grip' + to;
  vbChange(ids);
}
function vbGripKey(ev, i) {
  const step = ev.key === 'ArrowLeft' || ev.key === 'ArrowUp' ? -1 : ev.key === 'ArrowRight' || ev.key === 'ArrowDown' ? 1 : 0;
  if (!step) return;
  ev.preventDefault();
  vbMove(i, i + step);
}
function vbDragStart(ev, i) {
  vb.drag = i;
  try { ev.currentTarget.classList.add('fm-dragging'); ev.dataTransfer.setData('text/plain', String(i)); ev.dataTransfer.effectAllowed = 'move'; } catch (e) {}
}
function vbDragOver(ev) { if (vb.drag === null) return; ev.preventDefault(); if (ev.currentTarget.classList) ev.currentTarget.classList.add('fm-over'); }
function vbDrop(ev, i) { if (vb.drag === null) return; ev.preventDefault(); const from = vb.drag; vb.drag = null; fmDragClear(); vbMove(from, i); }
function vbDragEnd() { if (vb.drag === null) return; vb.drag = null; fmDragClear(); fmRender(); }
function vbUndo() { vbUndoQuiet(); fmRender(); }
async function vbSave() {
  if (!vb.draft || vb.saving) return false;
  vb.saving = true; vb.error = ''; fmRender();
  try { fm.data.voice = await lmPost('/config/voice/backups', { places: vb.draft }); vb.draft = null; }
  catch (e) { vb.error = e.status ? e.message : FM_FAILED; }
  vb.saving = false;
  const done = !vb.draft;
  await fmLoad(true);
  return done;
}
function vbSetup(i) {
  const o = vbRow(i);
  if (!o) return;
  vb.adding = false;
  let done;
  fmAsk(() => { done = vbSetupGo(o); });          // it leaves for the Voice tab: an unsaved change is asked about first
  return done;
}
async function vbSetupGo(o) {
  if (o.id === 'inworld') { fmRender(); goProviderKey('inworld'); return; }
  try { fm.data.voice = await lmPost('/config/voice/backups/setup', { pc: o.id }); }
  catch (e) { vb.error = e.status ? e.message : FM_FAILED; fmRender(); return; }
  fmRender();
  showMainTab('voice');
  if (typeof vcLoad !== 'function') return;
  await vcLoad();
  vcPick = o.id; vcRender();          // (that device's row opens)
}
"""
