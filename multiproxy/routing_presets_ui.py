"""The **Routing preset** bar and its pop-ups (Routing 5.0 step 6), built to design/mockup-routing-5-0.html with the rules of design/routing-5-0-spec.md section 9: the preset
list, "<name>, changed" with Update this preset, Save as new preset, Undo, Manage presets (Use, Copy, Rename, Delete, and Switch all back to Quick Switch), and what is
asked before a preset is used while a model is missing. It sits beside Flow map | Advanced and shows on the Flow map and Task settings. No preset editor.

The bar is drawn from `routingPresets` in the map's read (and from each preset call's answer). Calls: `POST /config/routing/presets/{save|update|rename|copy|delete|check|use}`
(routing_presets.py; check and use with `undo: true` are the bar's own Undo); the Undo of a used preset is the Routing pages' own (`/config/routing/undo`). Save, Update and Use ask about unsaved changes first (fmAsk).
The list is the task drop-down's own pattern (fm-pick classes): a browser's own drop-down would use a preset on every arrow key press. Pop-ups are drawn in #fmModal and keep
one size whatever they say. Plain strings, spliced into the page; classes are `rps-*`. Every server string goes through esc(); a row says which preset it is by its place in
the list. Uses esc, lmPost, and routing_map_ui's fm / fmSet / fmAsk / fmRender / fmTake / fmLoad / fmDirty / fmNames / fmStepUndo / fmModalClose.
"""

HTML = """<span class="rps-bar" id="rpsBar"></span>"""
UNDER_HTML = """    <div id="rpsUnder"></div>
"""

CSS = r"""
  /* Routing presets (routing_presets_ui.py) -- rps-* classes; theme colours only; the list is the task drop-down's fm-* one */
  .rps-bar { display:flex; align-items:center; justify-content:flex-end; gap:8px; flex-wrap:wrap; margin-left:auto; min-width:0 }
  .rps-lab { color:var(--muted); font-size:0.82rem; white-space:nowrap }
  .rps-bar > button { font-size:0.82rem; padding:5px 11px; white-space:nowrap }
  .rps-bar .fm-pickbtn { min-width:170px; max-width:min(18rem, 70vw) }
  .rps-bar .fm-pickbtn:disabled { cursor:default; opacity:0.6 }
  .rps-bar .fm-pop { left:auto; right:0 }
  .rps-all { margin-right:auto }
  #rpsUnder .lm-warn { margin:0 0 12px; overflow-wrap:anywhere }
  /* the pop-ups: their size never changes with their text */
  .rps-pop { height:min(460px, 85vh); box-sizing:border-box; max-width:100% }
  .rps-name { height:min(300px, 85vh) }
  #fmModal .rps-manage { width:min(680px, 100%) }
  .rps-pop .rps-list { flex:1; min-height:0; overflow-y:auto; border-top:1px solid var(--line); border-bottom:1px solid var(--line) }
  .rps-one { white-space:nowrap; overflow:hidden; text-overflow:ellipsis; min-width:0 }
  .rps-row { display:flex; align-items:center; gap:8px; flex-wrap:wrap; padding:7px 2px; border-bottom:1px solid var(--line); font-size:0.88rem }
  .rps-row:last-child { border-bottom:0 }
  .rps-row > .rps-one { flex:1; min-width:9rem }
  .rps-row small { color:var(--muted); font-size:0.78rem; width:5.5em; flex:none; white-space:nowrap }
  .rps-btns { display:flex; gap:8px; flex:none; flex-wrap:wrap }          /* the buttons stay together: in a narrow window they all move under the name */
  .rps-row button { font-size:0.8rem; padding:3px 10px; flex:none }
  .rps-gone { padding:7px 2px; border-bottom:1px solid var(--line) } .rps-gone:last-child { border-bottom:0 }
  .rps-gone > div { font-size:0.88rem } .rps-gone > div + div { font-size:0.8rem; color:var(--muted) }
  .rps-say { height:2.9em; overflow:hidden; font-size:0.84rem; line-height:1.45; overflow-wrap:anywhere }
  .rps-pop input[type=text] { width:100%; box-sizing:border-box }
  .rps-grow { flex:1 }
  .rps-pop .vc-ft { margin-top:0 }
"""

JS = r"""// ---------------- Routing presets (routing_presets_ui.py) ----------------
const RPS_LAB = 'Routing preset', RPS_NONE = 'No preset', RPS_NONE_SAVED = 'No presets yet', RPS_SEARCH = 'Search presets…', RPS_NO_MATCH = 'No matching presets';
const RPS_IN_USE = 'in use', RPS_IN_USE_CHANGED = 'in use, changed';
const RPS_UPDATE = 'Update this preset', RPS_SAVE_AS = 'Save as new preset', RPS_MANAGE = 'Manage presets';
const RPS_REVERT = 'Undo', RPS_REVERT_TIP = 'Restores saved preset';
const RPS_NOTHING_TIP = 'Set a task in Routing first. A preset saves the tasks that are Set in Routing.';
const RPS_SAVE_WHAT = 'Saves every task Set in Routing: its models, rule, slow limit and task settings.', RPS_RENAME_TITLE = 'Rename preset';
const RPS_NAME = 'Name this preset', RPS_SAVE = 'Save', RPS_CANCEL = 'Cancel', RPS_REPLACE = 'Replace it', RPS_ANOTHER = 'Choose another name';
const RPS_YOURS = 'Your Routing presets', RPS_COL_USE = 'Use', RPS_COPY = 'Copy', RPS_RENAME = 'Rename', RPS_DELETE = 'Delete', RPS_CLOSE = 'Close';
const RPS_EMPTY = 'No presets saved yet.', RPS_TODAY = 'Today', RPS_SURE = name => 'Delete “' + name + '”?';
const RPS_MISSING_TITLE = 'Some models missing',          // (Gemini's lead-in, as the pop-up's title)
      RPS_PRESET = name => 'Preset: ' + name;
const RPS_MISSING_TEXT = 'Some models unavailable · These models aren\'t available now, and nothing takes their place.', RPS_IF_REST = 'If you use the rest:';
const RPS_NOTHING = 'No models available · Nothing in this preset can be used right now, so nothing would change.';
const RPS_USE_REST = 'Use the rest';
const RPS_DONE = (name, tasks) => 'The preset “' + name + '” changed ' + fmNames(tasks) + '.';
const RPS_BACK_DONE = (name, tasks) => 'Preset “' + name + '” restored: ' + fmNames(tasks) + ' changed.';
const RPS_FAILED = "Action failed · That didn't work. Check that MultiProxy is still running.";

let rps = { open: false, q: '', at: -1, shown: [], panel: null, msg: '', busy: false };

function rpsData() { return (fm.data && fm.data.routingPresets) || null; }
function rpsLabel(d) { return d.current ? d.current.label : d.presets.length ? RPS_NONE : RPS_NONE_SAVED; }
function rpsTake(answer) { if (fm.data && answer && answer.routingPresets) fm.data.routingPresets = answer.routingPresets; }

// ---- the bar ----
function rpsBarHtml(d) {
  const cur = d.current, none = !d.presets.length, tip = d.canSave ? '' : ' disabled title="' + esc(RPS_NOTHING_TIP) + '"';
  return '<span class="rps-lab" id="rpsLab">' + esc(RPS_LAB) + '</span><span class="fm-pick" id="rpsPick"><button type="button" class="fm-pickbtn" id="rpsPickBtn" data-fk="rppick" aria-haspopup="listbox" aria-expanded="false" aria-labelledby="rpsLab rpsPickName" title="' + esc(rpsLabel(d)) + '" onclick="rpsToggle(event)" onkeydown="rpsBtnKey(event)"' + (none ? ' disabled' : '') + '><span class="fm-pickname" id="rpsPickName">' + esc(rpsLabel(d)) + '</span><span class="fm-caret" aria-hidden="true">&#9662;</span></button>' +
    '<div class="fm-pop" id="rpsPop" hidden><input type="text" id="rpsSearch" data-fk="rpsearch" role="combobox" aria-expanded="true" aria-controls="rpsList" aria-autocomplete="list" aria-label="' + esc(RPS_SEARCH) + '" placeholder="' + esc(RPS_SEARCH) + '" autocomplete="off" oninput="rpsSearchInput(this.value)" onkeydown="rpsKey(event)"><div class="fm-list" id="rpsList" role="listbox" aria-label="' + esc(RPS_LAB) + '"></div></div></span>' +
    (cur && cur.changed && d.canSave ? '<button type="button" class="ghost" data-fk="rpupdate" onclick="rpsUpdate()">' + esc(RPS_UPDATE) + '</button>' : '') +
    '<button type="button" class="ghost" data-fk="rpsave" onclick="rpsSaveAsk()"' + tip + '>' + esc(RPS_SAVE_AS) + '</button>' +
    (cur && cur.changed ? '<button type="button" class="ghost" data-fk="rprevert" title="' + esc(RPS_REVERT_TIP) + '" onclick="rpsRevert()"' + (fmDirty() || fm.saving || rps.busy ? ' disabled' : '') + '>' + esc(RPS_REVERT) + '</button>' : '') +
    '<button type="button" class="ghost" data-fk="rpmanage" onclick="rpsManage()">' + esc(RPS_MANAGE) + '</button>';
}
// Under the bar: why something with a preset didn't work, and what the last preset (or the bar's Undo) changed, with its Undo. Switch all back is pressed in Manage presets,
// so away from the map (whose own line says it) it is said here.
function rpsUnderHtml() {
  const step = fm.data && fm.data.undo;
  let h = '';
  if (rps.msg) h += mpWarn(rps.msg, { cls: 'lm-warn', attrs: 'role="alert"' });
  const line = (words, fn) => '<div class="fm-under" role="status"><span>' + esc(words) + '</span><button type="button" class="ghost" data-fk="rpundo" onclick="' + fn + '()"' + (fmDirty() || fm.saving || rps.busy ? ' disabled' : '') + '>' + esc(FM_UNDO) + '</button></div>';
  if (step && step.kind === 'preset') h += line((step.back ? RPS_BACK_DONE : RPS_DONE)(step.preset, step.names), 'rpsUndo');
  else if (step && step.kind === 'switch-all' && fm.view === 'advanced') h += line(FM_DONE[step.kind](step.names), 'rpsStepUndo');
  return h;
}
function rpsPlace() {          // the bar is for what a preset holds: not on Busy and failing or Live activity (it keeps its space, so the tabs under it stay put)
  const off = (fm.view === 'advanced' && fm.sub !== 'tasks') || (typeof vbOn === 'function' && vbOn()), bar = document.getElementById('rpsBar'), under = document.getElementById('rpsUnder');          // (presets don't hold the voice)
  if (bar && bar.style) bar.style.visibility = off ? 'hidden' : '';
  if (under && under.style) under.style.display = off ? 'none' : '';
}
function rpsDraw() {          // called from fmRender: only what changed is rewritten
  rpsPlace();
  const d = rpsData();
  if (!d) return;
  if (fmSet('rpsBar', rpsBarHtml(d)) && rps.open) rpsShowList();
  else if (rps.open) rpsList();
  fmSet('rpsUnder', rpsUnderHtml());
  if (rps.panel && rps.panel.kind === 'manage') rpsManageDraw();
}
function rpsRedraw() { rpsDraw(); }
function rpsFocus(key) {          // after a pop-up closes the keyboard goes back to the bar
  const bar = document.getElementById('rpsBar'), el = bar && bar.querySelector ? bar.querySelector('[data-fk="' + key + '"]') : null;
  if (el && el.focus) el.focus();
}

// ---- the list ----
function rpsToggle(ev) { if (ev) ev.stopPropagation(); if (rps.open) rpsListClose(true); else rpsOpen(); }
function rpsBtnKey(ev) { if (ev.key === 'ArrowDown' || ev.key === 'ArrowUp') { ev.preventDefault(); rpsOpen(); } }
function rpsOpen() {
  const d = rpsData();
  if (!d || !d.presets.length) return;
  if (typeof fmPickClose === 'function') fmPickClose();
  rps.open = true; rps.q = ''; rps.at = d.current ? d.presets.findIndex(p => p.id === d.current.id) : 0;
  rpsShowList();
  const q = document.getElementById('rpsSearch');
  if (q && q.focus) q.focus();
}
function rpsShowList() {
  const pop = document.getElementById('rpsPop'), btn = document.getElementById('rpsPickBtn'), q = document.getElementById('rpsSearch');
  if (pop) pop.hidden = false;
  if (btn && btn.setAttribute) btn.setAttribute('aria-expanded', 'true');
  if (q && q.value !== rps.q) q.value = rps.q;
  const list = document.getElementById('rpsList');
  if (list) list._h = null;
  rpsList();
}
function rpsListClose(refocus) {
  const was = rps.open;
  rps.open = false;
  const pop = document.getElementById('rpsPop'), btn = document.getElementById('rpsPickBtn');
  if (pop) pop.hidden = true;
  if (btn && btn.setAttribute) btn.setAttribute('aria-expanded', 'false');
  if (was && refocus && btn && btn.focus) btn.focus();
}
function rpsList() {
  const d = rpsData(), cur = d && d.current, q = rps.q.trim().toLowerCase();
  rps.shown = ((d && d.presets) || []).filter(p => !q || p.name.toLowerCase().includes(q));
  rps.at = rps.shown.length ? Math.max(0, Math.min(rps.at, rps.shown.length - 1)) : -1;
  fmSet('rpsList', rps.shown.map((p, i) => '<div class="fm-opt" role="option" id="rpsOpt' + i + '" aria-selected="' + !!(cur && cur.id === p.id) + '" onmousedown="event.preventDefault()" onclick="rpsPick(' + i + ')"><span class="fm-optname">' + esc(p.name) + '</span>' +
    (cur && cur.id === p.id ? '<small>' + esc(cur.changed ? RPS_IN_USE_CHANGED : RPS_IN_USE) + '</small>' : '') + '</div>').join('') || '<div class="fm-none lm-muted">' + esc(RPS_NO_MATCH) + '</div>');
  rpsMark(false);
}
function rpsMark(scroll) {
  const q = document.getElementById('rpsSearch');
  if (q && q.setAttribute) q.setAttribute('aria-activedescendant', rps.at >= 0 ? 'rpsOpt' + rps.at : '');
  rps.shown.forEach((p, i) => { const el = document.getElementById('rpsOpt' + i); if (el && el.classList) el.classList.toggle('cur', i === rps.at); });
  const el = document.getElementById('rpsOpt' + rps.at);
  if (scroll && el && el.scrollIntoView) el.scrollIntoView({ block: 'nearest' });
}
function rpsSearchInput(v) { rps.q = String(v || ''); rps.at = 0; rpsList(); }
function rpsKey(ev) {
  const n = rps.shown.length;
  if (ev.key === 'Escape') { ev.preventDefault(); ev.stopPropagation(); rpsListClose(true); return; }
  if (ev.key === 'Tab') { rpsListClose(); return; }
  if (ev.key === 'Enter') { ev.preventDefault(); if (rps.at >= 0) rpsPick(rps.at); return; }
  const step = { ArrowDown: 1, ArrowUp: -1, PageDown: 8, PageUp: -8 }[ev.key];
  if (!step || !n) return;
  ev.preventDefault();
  rps.at = Math.max(0, Math.min(n - 1, rps.at + step));
  rpsMark(true);
}
function rpsPick(i) {
  const p = rps.shown[i];
  if (!p) return;
  rpsListClose(true);
  return rpsUseAsk(p.id);
}

// ---- using a preset: unsaved changes are asked about, then it is checked, and a missing model is named before anything changes ----
function rpsUseAsk(id) { rpsClose(); rps.msg = ''; return new Promise(done => { fmAsk(() => done(rpsCheck(id))); }); }
async function rpsCheck(id, undo) {
  if (rps.busy) return;
  rps.busy = true; rpsRedraw();
  let c = null;
  try { c = await lmPost('/config/routing/presets/check', undo ? { id: id, undo: true } : { id: id }); }
  catch (e) { rps.msg = e.status ? e.message : RPS_FAILED; }
  rps.busy = false;
  if (!c) { await fmLoad(true); rpsRedraw(); return; }
  if (!c.missing.length && c.canUse) return rpsApply(c, false);
  rps.panel = { kind: 'check', check: c };
  rpsCheckDraw();
  rpsRedraw();
}
function rpsCheckHtml(c) {
  const title = c.missing.length ? RPS_MISSING_TITLE : c.name;
  let body = c.missing.length ? '<div class="rps-one" title="' + esc(RPS_PRESET(c.name)) + '">' + esc(RPS_PRESET(c.name)) + '</div>' : '';
  if (c.missing.length) body += (c.canUse ? mpWarn(RPS_MISSING_TEXT) + '<p>' + esc(RPS_IF_REST) + '</p>' : mpWarn(RPS_NOTHING)) + '<div class="rps-list">' + c.missing.map(m => {
    const lines = [m.task + (c.canUse ? ': ' + m.result : ''), m.model + ' (' + m.service + ')', m.words];          // one line each, so a long name never hides the reason
    return '<div class="rps-gone">' + lines.map(x => '<div class="rps-one" title="' + esc(x) + '">' + esc(x) + '</div>').join('') + '</div>';
  }).join('') + '</div>';
  else body = mpWarn(RPS_NOTHING) + '<div class="rps-grow"></div>';
  return '<div class="vc-dialog rps-pop" role="dialog" aria-modal="true" aria-labelledby="rpsTitle" tabindex="-1"><h3 id="rpsTitle" class="rps-one" title="' + esc(title) + '">' + esc(title) + '</h3>' + body +
    '<div class="vc-ft"><button type="button" class="ghost" id="rpsCancel" onclick="rpsCancel()">' + esc(c.canUse ? RPS_CANCEL : RPS_CLOSE) + '</button>' +
    (c.canUse ? '<button type="button" class="primary" id="rpsGo" onclick="rpsApplyAsked()">' + esc(RPS_USE_REST) + '</button>' : '') + '</div></div>';
}
function rpsShowModal(html, focusId) {
  const box = document.getElementById('fmModal');
  if (!box) return;
  box.innerHTML = html;
  box.style.display = 'flex';
  const el = document.getElementById(focusId);
  if (el && el.focus) el.focus();
}
function rpsCheckDraw() { rpsShowModal(rpsCheckHtml(rps.panel.check), 'rpsCancel'); }
function rpsApplyAsked() {
  const p = rps.panel;
  if (!p || p.kind !== 'check') return;
  rps.panel = null; fmModalClose();
  return rpsApply(p.check, true);          // (the pop-up has a button only when models are missing)
}
async function rpsApply(c, rest) {
  if (rps.busy || fm.saving) return;
  rps.busy = true; fm.saving = true; rps.msg = ''; fm.note = ''; fm.error = ''; fm.test = null;
  fmRender();
  let again = false;
  try {
    fmTake(await lmPost('/config/routing/presets/use', Object.assign({ id: c.id, version: c.version, rest: !!rest }, c.undo ? { undo: true } : {})));
    fm.turn = (fm.turn || 0) + 1; fm.loading = false;          // a read that was on its way is older than this answer
    if (typeof faForget === 'function' && !fm.draft) faForget();
  } catch (e) {
    rps.msg = e.status ? e.message : RPS_FAILED;
    again = e.code === 'missing';
  }
  rps.busy = false; fm.saving = false;
  await fmLoad(true);
  fmRender();
  rpsFocus('rppick');
  if (again) return rpsCheck(c.id, c.undo);
}
function rpsCancel() { rps.panel = null; fmModalClose(); rpsFocus('rppick'); }
async function rpsUndo() {
  const step = fm.data && fm.data.undo;
  if (!step || step.kind !== 'preset' || fm.saving || fm.draft || rps.busy) return;
  rps.msg = '';
  fm.saving = true; fm.note = ''; fm.test = null;
  try { fmTake(await lmPost('/config/routing/undo', { id: step.id })); fm.turn = (fm.turn || 0) + 1; fm.loading = false; }
  catch (e) { rps.msg = e.status ? e.message : RPS_FAILED; }
  fm.saving = false;
  await fmLoad(true);
  fmRender();
}

// The bar's Undo: the same check and use as a preset, with what was kept when this one was saved, updated or used.
function rpsRevert() {
  const d = rpsData(), cur = d && d.current;
  if (!cur || !cur.changed || fmDirty() || fm.saving || rps.busy) return;
  rps.msg = '';
  return rpsCheck(cur.id, true);
}
async function rpsStepUndo() {          // Undo of Switch all back, pressed on Task settings
  await fmStepUndo();
  if (typeof faForget === 'function' && !fm.draft) faForget();
  await fmLoad(true);
}

// ---- save as, update ----
function rpsUpdate() {
  const d = rpsData(), cur = d && d.current;
  if (!cur) return;
  rps.msg = '';
  fmAsk(() => rpsSend('update', { id: cur.id }));
}
async function rpsSend(action, body) {          // a change to the presets file alone: no task changes
  if (rps.busy) return false;
  rps.busy = true;
  let done = false;
  try { rpsTake(await lmPost('/config/routing/presets/' + action, body)); done = true; }
  catch (e) { rps.msg = e.status ? e.message : RPS_FAILED; }
  rps.busy = false;
  await fmLoad(true);
  rpsRedraw();
  return done;
}
function rpsSaveAsk() {
  const d = rpsData();
  if (!d || !d.canSave) return;
  rps.msg = '';
  fmAsk(() => rpsNameOpen(null));
}
// The name box: for "Save as new preset" (`id` null) or for Rename (which goes back to Manage presets).
function rpsNameOpen(id) {
  rpsListClose();
  const d = rpsData(), p = id && d ? d.presets.find(x => x.id === id) : null;
  rps.panel = { kind: 'name', id: id, name: p ? p.name : '', error: '', duplicate: false };
  const title = id ? RPS_RENAME_TITLE : RPS_SAVE_AS;
  rpsShowModal('<div class="vc-dialog rps-pop rps-name" role="dialog" aria-modal="true" aria-labelledby="rpsTitle" tabindex="-1"><h3 id="rpsTitle">' + esc(title) + '</h3>' +
    (id ? '' : '<p>' + esc(RPS_SAVE_WHAT) + '</p>') +
    '<input type="text" id="rpsName" maxlength="40" autocomplete="off" aria-label="' + esc(RPS_NAME) + '" placeholder="' + esc(RPS_NAME) + '" value="' + esc(rps.panel.name) + '" oninput="rpsNameInput(this.value)" onkeydown="if(event.key===\'Enter\'){event.preventDefault();rpsNameGo(false);}">' +
    '<div class="rps-say" id="rpsSay" role="alert"></div><div class="rps-grow"></div><div class="vc-ft"><button type="button" class="ghost" onclick="rpsNameCancel()">' + esc(RPS_CANCEL) + '</button><button type="button" class="primary" id="rpsGo" onclick="rpsNameGo(false)">' + esc(RPS_SAVE) + '</button></div></div>', 'rpsName');
  const el = document.getElementById('rpsName');
  if (el && el.select) el.select();
}
function rpsNameInput(v) { if (rps.panel && rps.panel.kind === 'name') rps.panel.name = v; }
function rpsNameSay() {
  const p = rps.panel, box = document.getElementById('rpsSay');
  if (!p || !box) return;
  box.innerHTML = p.error ? mpWarn(p.error, { tag: 'span', cls: 'lm-warn' }) + (p.duplicate ? ' <a class="lm-link" role="button" tabindex="0" onclick="rpsNameGo(true)" onkeydown="rpsLinkKey(event)">' + esc(RPS_REPLACE) + '</a> &nbsp; <a class="lm-link" role="button" tabindex="0" onclick="rpsNameAnother()" onkeydown="rpsLinkKey(event)">' + esc(RPS_ANOTHER) + '</a>' : '') : '';
}
function rpsLinkKey(ev) { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); ev.target.click(); } }
function rpsNameAnother() {
  if (!rps.panel) return;
  rps.panel.error = ''; rps.panel.duplicate = false;
  rpsNameSay();
  const el = document.getElementById('rpsName');
  if (el && el.focus) { el.focus(); if (el.select) el.select(); }
}
async function rpsNameGo(replace) {
  const p = rps.panel;
  if (!p || p.kind !== 'name' || rps.busy) return;
  rps.busy = true;
  try {
    rpsTake(await lmPost('/config/routing/presets/' + (p.id ? 'rename' : 'save'), p.id ? { id: p.id, name: p.name, replace: !!replace } : { name: p.name, replace: !!replace }));
  } catch (e) {
    rps.busy = false;
    p.error = e.status ? e.message : RPS_FAILED; p.duplicate = e.code === 'duplicate';
    rpsNameSay();
    return;
  }
  rps.busy = false;
  rpsNameDone(p.id);
}
function rpsNameDone(renamed) {
  rps.panel = null; fmModalClose();
  if (renamed) { rpsManage(); return; }
  rpsRedraw();
  rpsFocus('rpsave');
}
function rpsNameCancel() { if (rps.panel && rps.panel.kind === 'name') rpsNameDone(rps.panel.id); }

// ---- Manage presets: Use, Copy, Rename, Delete, and Switch all back to Quick Switch ----
function rpsManage() {
  rpsListClose();
  rps.msg = '';
  rps.panel = { kind: 'manage', confirm: null, error: '' };
  rpsShowModal('<div class="vc-dialog rps-pop rps-manage" role="dialog" aria-modal="true" aria-labelledby="rpsTitle" tabindex="-1"><h3 id="rpsTitle">' + esc(RPS_YOURS) + '</h3><div class="rps-list" id="rpsRows"></div><div class="rps-say" id="rpsSay" role="alert"></div>' +
    '<div class="vc-ft"><span class="rps-all" id="rpsAll"></span><button type="button" class="ghost" id="rpsCancel" onclick="rpsManageClose()">' + esc(RPS_CLOSE) + '</button></div></div>', 'rpsCancel');
  rpsManageDraw();
  rpsRedraw();
}
function rpsDay(seconds) {
  const d = new Date(seconds * 1000), now = new Date();
  if (!seconds) return '';
  if (d.toDateString() === now.toDateString()) return RPS_TODAY;
  return d.toLocaleDateString(undefined, d.getFullYear() === now.getFullYear() ? { day: 'numeric', month: 'short' } : { month: 'short', year: 'numeric' });
}
function rpsRowsHtml() {
  const list = (rpsData() || {}).presets || [], p = rps.panel;
  rps.rows = list;
  if (!list.length) return '<div class="rps-row lm-muted">' + esc(RPS_EMPTY) + '</div>';
  const b = (word, fn, i, key) => '<button type="button" class="ghost" data-fk="' + key + i + '" aria-label="' + esc(word + ': ' + list[i].name) + '" onclick="' + fn + '(' + i + ')">' + esc(word) + '</button>';
  return list.map((x, i) => '<div class="rps-row">' + (p.confirm === x.id
    ? '<span class="rps-one" title="' + esc(RPS_SURE(x.name)) + '">' + esc(RPS_SURE(x.name)) + '</span><span class="rps-btns">' + b(RPS_DELETE, 'rpsDelete', i, 'rpyes') + b(RPS_CANCEL, 'rpsKeep', i, 'rpno')
    : '<span class="rps-one" title="' + esc(x.name) + '">' + esc(x.name) + '</span><small>' + esc(rpsDay(x.saved)) + '</small><span class="rps-btns">' + b(RPS_COL_USE, 'rpsRowUse', i, 'rpuse') + b(RPS_COPY, 'rpsRowCopy', i, 'rpcopy') + b(RPS_RENAME, 'rpsRowRename', i, 'rprename') + b(RPS_DELETE, 'rpsAskDelete', i, 'rpdel')) + '</span></div>').join('');
}
function rpsManageDraw() {
  if (!rps.panel || rps.panel.kind !== 'manage') return;
  fmSet('rpsRows', rpsRowsHtml());
  fmSet('rpsAll', fmLocked().length ? '<button type="button" class="ghost" data-fk="all" title="' + esc(FM_SWITCH_ALL_TIP) + '" onclick="rpsSwitchAll()"' + (fmDirty() || fm.saving ? ' disabled' : '') + '>' + esc(FM_SWITCH_ALL) + '</button>' : '');
  const say = document.getElementById('rpsSay');
  if (say) say.innerHTML = rps.panel.error ? mpWarn(rps.panel.error, { tag: 'span', cls: 'lm-warn' }) : '';
}
function rpsManageClose() { rps.panel = null; fmModalClose(); rpsFocus('rpmanage'); }
async function rpsSwitchAll() {          // the pop-up closes first, then the map's own question
  if (!fmLocked().length || fmDirty() || fm.saving || rps.busy) return;
  rpsManageClose();
  await fmSwitchAll();
  if (typeof faForget === 'function' && !fm.draft) faForget();
  await fmLoad(true);
}
function rpsRow(i) { return rps.panel && rps.panel.kind === 'manage' ? (rps.rows || [])[i] : null; }
function rpsFocusRow(key) { const box = document.getElementById('rpsRows'), el = box && box.querySelector ? box.querySelector('[data-fk="' + key + '"]') : null; if (el && el.focus) el.focus(); }
function rpsRowUse(i) { const x = rpsRow(i); if (x) return rpsUseAsk(x.id); }
function rpsRowRename(i) { const x = rpsRow(i); if (x) rpsNameOpen(x.id); }
async function rpsRowCopy(i) { const x = rpsRow(i); if (x) return rpsManageSend('copy', x.id); }
function rpsAskDelete(i) { const x = rpsRow(i); if (!x) return; rps.panel.confirm = x.id; rpsManageDraw(); rpsFocusRow('rpno' + i); }
function rpsKeep(i) { if (!rpsRow(i)) return; rps.panel.confirm = null; rpsManageDraw(); rpsFocusRow('rpdel' + i); }
async function rpsDelete(i) { const x = rpsRow(i); if (x) return rpsManageSend('delete', x.id); }
async function rpsManageSend(action, id) {
  const p = rps.panel;
  if (rps.busy) return;
  rps.busy = true; p.error = '';
  try { rpsTake(await lmPost('/config/routing/presets/' + action, { id: id })); p.confirm = null; }
  catch (e) { p.error = e.status ? e.message : RPS_FAILED; p.confirm = null; await fmLoad(true); }
  rps.busy = false;
  rpsManageDraw();
  rpsRedraw();
}

// Leaving the page: the list and any pop-up of the bar's close.
function rpsClose() {
  rpsListClose();
  if (rps.panel) { rps.panel = null; fmModalClose(); }
}
try { document.addEventListener('click', ev => { if (rps.open && !(ev.target && ev.target.closest && ev.target.closest('#rpsPick'))) rpsListClose(); }); } catch (e) {}
try { document.addEventListener('keydown', ev => { if (ev.key !== 'Escape' || !rps.panel) return; if (rps.panel.kind === 'name') rpsNameCancel(); else if (rps.panel.kind === 'manage') rpsManageClose(); else rpsCancel(); }); } catch (e) {}
"""
