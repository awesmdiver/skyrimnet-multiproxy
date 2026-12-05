"""The preset line on the Quick switch card (2026-11-22, Quick switch part 3): pick a saved preset, see "<name>, changed", Update / Save as new / Manage presets / Undo last change,
and the check before a preset is applied: with nothing missing it is applied at once, else "some choices are missing" (Fix choices, Apply the rest, Cancel).

Data: `GET /config/task-presets` (the list and the line), `POST /config/task-presets/{save|update|rename|delete|check|apply}` (task_presets.py), `POST /config/task-choices/undo`
(task_choices.py). Joined into `overview_ui` after quick_switch_ui.py (it uses the card's picker: qs, qsPickRow, qsListRedraw, ovRepaint). Strings are drafts, in QP_WORDS; the
design side runs them through a Gemini pass. What the server says (a missing model's reason, the duplicate-name line, the stale line) is drawn as it arrives.
"""

CSS = r"""
  /* Quick switch presets (2026-11-22) -- qp-* classes */
  .qp-panel .ov-table { margin:6px 0 }
"""

JS = r"""// ---------------- Quick switch presets (2026-11-22) ----------------
const QP_WORDS = {
  label: 'Preset', none: 'No preset', noneSaved: 'No presets yet', pick: 'Preset', searchPreset: 'Search presets...', noMatch: 'No matching presets',
  update: 'Update this preset', saveNew: 'Save as new preset', manage: 'Manage presets', undo: 'Undo',
  namePlaceholder: 'Name this preset', save: 'Save', cancel: 'Cancel', replace: 'Replace it', another: 'Choose another name',
  rename: 'Rename', delete: 'Delete', yes: 'Delete', sureDelete: n => 'Delete “' + n + '”?', done: 'Done', none2: 'No presets saved yet.',
  missingTitle: n => 'Some choices missing · ' + n + ' has some choices that aren\u2019t available right now.',          // Gemini's words (2026-12-04), "Lead-in · details"
  missingText: n => 'Some choices unavailable · This preset needs ' + n + ' thing' + (n === 1 ? '' : 's') + ' that ' + (n === 1 ? 'isn\u2019t' : 'aren\u2019t') + ' available now. Applying the rest leaves things as listed:',
  fix: 'Fix choices', rest: 'Apply the rest', fixHint: 'Choose another model for each task that is missing one, then apply.', chooseAnother: 'Choose another',
  failed: 'Change not saved · That change couldn\u2019t be made.',
};
const QP_MANAGE_ID = '__manage';
let qp = { st: null, panel: null, save: null, manage: false, edit: {}, confirm: null, fix: {}, fixing: false, msg: '' };

async function qpLoad() {
  try { const r = await fetch('/config/task-presets'); if (r.ok) { const d = await r.json(); if (d && Array.isArray(d.presets)) qp.st = d; } } catch (e) {}
}
async function qpPost(action, body) { return qsPost('/config/task-presets/' + action, body); }
function qpLabel() {
  const s = qp.st;
  if (!s) return QP_WORDS.none;
  if (s.current) return s.current.label;
  return s.presets.length ? QP_WORDS.none : QP_WORDS.noneSaved;
}
function qpLink(text, fn, arg) { return '<a class="lm-link" role="button" tabindex="0" onclick="' + fn + '(' + (arg === undefined ? '' : arg) + ')" onkeydown="if(event.key===\'Enter\'||event.key===\' \'){event.preventDefault();' + fn + '(' + (arg === undefined ? '' : arg) + ');}">' + esc(text) + '</a>'; }
function qpControls() {          // the slim line's part: Preset, its list, (Update this preset), Save as new preset, Undo (the page's one line, quick_switch_ui.py qsSlim)
  const s = qp.st;
  if (!s) return '';
  const cur = s.current, undo = qs.d && qs.d.undo && qs.d.undo.available;
  const tip = undo ? [qs.d.undo.what, qs.d.undo.note].filter(Boolean).join('. ') : '';
  return '<span class="qs-lab qp-lab">' + esc(QP_WORDS.label) + '</span><button type="button" class="qs-sel qp-sel" aria-haspopup="listbox" aria-expanded="' + !!(qs.open && qs.open.key === 'preset') + '" aria-label="' + esc(QP_WORDS.pick) + '" onclick="qpOpen()"><span>' + esc(qpLabel()) +
    '</span><span class="m">▾</span></button>' + (cur && cur.changed ? '<button type="button" class="ghost" onclick="qpUpdate()">' + esc(QP_WORDS.update) + '</button>' : '') +
    '<button type="button" class="ghost" onclick="qpSaveOpen()">' + esc(QP_WORDS.saveNew) + '</button><span class="qs-vd" aria-hidden="true"></span>' +
    '<button type="button" class="ghost" id="qpUndoBtn"' + (undo ? ' onclick="qpUndo()" title="' + esc(tip) + '"' : ' disabled') + '>' + esc(QP_WORDS.undo) + '</button>';
}
function qpPanels() {          // what opens under the slim line: a message, the preset list, the save box, Manage presets, the missing-choices panel
  const s = qp.st;
  if (!s) return '';
  let h = '';
  if (qp.msg) h += mpWarn(qp.msg, { cls: 'lm-warn ov-warnline' });
  if (qs.open && qs.open.key === 'preset') h += '<table class="ov-table qs-table"><tbody>' + qsPickRow(1, null) + '</tbody></table>';
  if (qp.save) h += qpSaveHtml();
  if (qp.manage) h += qpManageHtml();
  if (qp.panel) h += qpPanelHtml();
  return h;
}
// ---- the picker (the card's own list) ----
function qpOpen() {
  qsNoteOpener('pick');
  if (qs.open && qs.open.key === 'preset') { qsClose(true); return; }          // the control again: it closes
  qsDismissOthers('pick');
  qs.open = { key: 'preset', ri: -1, which: 'preset', q: '', hl: 0, head: QP_WORDS.pick, search: QP_WORDS.searchPreset, noMatch: QP_WORDS.noMatch };
  ovRepaint();
  qsFocusSoon();
}
function qpItems() {
  const o = qs.open, q = (o.q || '').trim().toLowerCase(), cur = qp.st && qp.st.current;
  let items = ((qp.st && qp.st.presets) || []).map(p => ({ id: p.id, name: p.name, right: cur && cur.id === p.id ? (cur.changed ? 'in use, changed' : 'in use') : '', hay: p.name.toLowerCase() }));
  if (q) items = items.filter(x => x.hay.indexOf(q) >= 0);
  items.push({ id: QP_MANAGE_ID, name: QP_WORDS.manage, right: '', hay: '' });          // Manage presets is the list's own last row
  return { items: items, state: 'ok' };
}
function qpPick(i) {
  const o = qs.open, it = qs.items[i];
  if (!o || !it) return;
  if (o.key === 'preset') { qs.open = null; if (it.id === QP_MANAGE_ID) { qp.manage = false; qpManage(); return; } qpCheck(it.id); return; }
  const task = o.key.slice(2);                                 // "Fix choices": another model for a task whose model is missing
  if (o.which === 'service') { qs.prep[o.key] = it.id; qs.open = { key: o.key, ri: -1, which: 'model', q: '', hl: 0, head: o.head }; ovRepaint(); qsFocusSoon(); return; }
  qp.fix[task] = it.id;
  qs.open = null;
  qpCheck(qp.panel.id, true);
}
// ---- check, then apply ----
async function qpCheck(id, keepFix) {
  if (!keepFix) qp.fix = {};
  qp.msg = '';
  const r = await qpPost('check', { id: id, replacements: qp.fix });
  if (!r.ok) { qp.msg = r.data.detail || QP_WORDS.failed; qp.panel = null; ovRepaint(); return; }
  const c = r.data;
  if (c.complete) { qp.panel = null; return qpApply(id, false); }
  qsDismissOthers('panel');
  qp.panel = { id: id, name: c.name, missing: c.missing };
  ovRepaint();
}
async function qpApply(id, rest) {
  if (qs.busy) return;
  qs.busy = true;
  try {
    const r = await qpPost('apply', { id: id, stamp: qs.d.stamp, rest: !!rest, replacements: qp.fix });
    if (r.ok) { qp.st = r.data.presets; delete r.data.presets; qs.d = r.data; qp.panel = null; qp.fix = {}; qp.fixing = false; qp.msg = ''; qs.note = r.data.note || ''; }
    else if (r.status === 409 && r.data.code === 'stale') { await qsLoad(); qp.panel = null; qs.note = r.data.detail || ''; }
    else { qp.msg = r.data.detail || QP_WORDS.failed; qp.panel = null; }
  } catch (e) { qp.msg = QP_WORDS.failed; qp.panel = null; }
  qs.busy = false;
  ovRepaint();
}
function qpCancel() { qp.panel = null; qp.fix = {}; qp.fixing = false; qs.open = null; ovRepaint(); qsRefocus('panel'); }
function qpFix() { qp.fixing = true; ovRepaint(); }
function qpFixOpen(task) {
  qsNoteOpener('pick');
  if (qs.open && qs.open.key === 'p:' + task) { qsClose(true); return; }
  qs.open = { key: 'p:' + task, ri: -1, which: 'service', q: '', hl: 0, head: QP_WORDS.chooseAnother };
  delete qs.prep['p:' + task];
  ovRepaint();
  qsEnsureOptions(task);
  qsFocusSoon();
}
function qpApplyRest() { if (qp.panel) qpApply(qp.panel.id, true); }
function qpPanelHtml() {
  const p = qp.panel;
  let h = '<div class="qs-several qp-panel" role="group" aria-label="' + esc(mpWarnPlain(QP_WORDS.missingTitle(p.name))) + '">' + qsCloseLink('qpCancel()');
  h += mpWarn(QP_WORDS.missingTitle(p.name)) + '<div class="qs-note">' + mpWarnText(QP_WORDS.missingText(p.missing.length)) + '</div><table class="ov-table qs-table"><tbody>';
  p.missing.forEach(m => {
    h += '<tr><td>' + esc(m.label) + '</td><td class="qs-now">' + mpWarnSoft(m.words) + '</td><td class="qs-now">' + esc(m.result) + (qp.fixing && !m.backup ? ' &nbsp; ' + qpLink(QP_WORDS.chooseAnother, 'qpFixOpen', "'" + esc(m.task) + "'") + (qp.fix[m.task] ? ' ' + esc(qsModelName(qp.fix[m.task])) : '') : '') + '</td></tr>';
    if (qs.open && qs.open.key === 'p:' + m.task) h += qsPickRow(3, { label: m.label });
  });
  h += '</tbody></table>';
  if (qp.fixing) h += '<div class="qs-note">' + esc(QP_WORDS.fixHint) + '</div>';
  h += '<div class="qs-act">' + (!qp.fixing ? '<button class="ghost" onclick="qpFix()">' + esc(QP_WORDS.fix) + '</button>' : '') + '<button class="ghost" onclick="qpApplyRest()">' + esc(QP_WORDS.rest) + '</button>';
  h += '<button class="ghost" onclick="qpCancel()">' + esc(QP_WORDS.cancel) + '</button></div></div>';
  return h;
}
// ---- save, update, undo ----
function qpSaveOpen() {
  qsNoteOpener('panel');
  if (qp.save && !qp.save.rename) { qpSaveCancel(); return; }          // the control again: it closes
  qsDismissOthers('save');
  qp.save = { name: '', err: null, dup: null, rename: null }; ovRepaint(); setTimeout(() => { const e = document.getElementById('qpName'); if (e) e.focus(); }, 0); }
function qpSaveHtml() {
  const s = qp.save;
  let h = '<div class="qs-several" role="group" aria-label="' + esc(s.rename ? QP_WORDS.rename : QP_WORDS.saveNew) + '">' + qsCloseLink('qpSaveCancel()') + '<div class="qs-pair"><div><input type="text" id="qpName" aria-label="' + esc(QP_WORDS.namePlaceholder) + '" placeholder="' + esc(QP_WORDS.namePlaceholder) + '" value="' + esc(s.name) +
    '" maxlength="40" oninput="qp.save.name = this.value" onkeydown="if(event.key===\'Enter\'){event.preventDefault();qpSaveGo(false);} else if(event.key===\'Escape\'){qpSaveCancel();}"></div></div>';
  if (s.err) h += mpWarn(s.err, { cls: 'lm-warn ov-warnline', after: s.dup ? qpLink(QP_WORDS.replace, 'qpSaveGo', 'true') + ' &nbsp; ' + qpLink(QP_WORDS.another, 'qpSaveAnother') : '' });
  return h + '<div class="qs-act"><button class="primary" onclick="qpSaveGo(false)">' + esc(QP_WORDS.save) + '</button><button class="ghost" onclick="qpSaveCancel()">' + esc(QP_WORDS.cancel) + '</button></div></div>';
}
function qpSaveCancel() { qp.save = null; ovRepaint(); qsRefocus('panel'); }
function qpSaveAnother() { qp.save.err = null; qp.save.dup = null; ovRepaint(); setTimeout(() => { const e = document.getElementById('qpName'); if (e) { e.focus(); e.select(); } }, 0); }
async function qpSaveGo(replace) {
  const s = qp.save;
  if (!s) return;
  const r = s.rename ? await qpPost('rename', { id: s.rename, name: s.name, replace: !!replace }) : await qpPost('save', { name: s.name, replace: !!replace });
  if (r.ok) { qp.st = r.data; qp.save = null; qp.msg = ''; }
  else { s.err = r.data.detail || QP_WORDS.failed; s.dup = r.data.code === 'duplicate'; }
  ovRepaint();
}
async function qpUpdate() {
  const cur = qp.st && qp.st.current;
  if (!cur) return;
  const r = await qpPost('update', { id: cur.id });
  if (r.ok) qp.st = r.data; else qp.msg = r.data.detail || QP_WORDS.failed;
  ovRepaint();
}
async function qpUndo() {
  if (!qs.d) return;
  const u = await qsPost('/config/task-choices/undo', { stamp: qs.d.stamp });
  if (u.ok) { qs.d = u.data; qp.msg = ''; qs.note = u.data.note || ''; await qpLoad(); }
  else if (u.status === 409) { await qsLoad(); qs.note = u.data.detail || ''; }
  else qp.msg = u.data.detail || QP_WORDS.failed;
  ovRepaint();
}
// ---- Manage presets: rename, delete ----
function qpManage() {
  qsNoteOpener('panel');
  const was = qp.manage;
  qsDismissOthers(was ? 'none' : 'manage');
  qp.manage = !was;
  ovRepaint();
  if (was) qsRefocus('panel');
}
function qpManageHtml() {
  const list = (qp.st && qp.st.presets) || [];
  let h = '<div class="qs-several" role="group" aria-label="' + esc(QP_WORDS.manage) + '">' + qsCloseLink('qpManage()') + '<b>' + esc(QP_WORDS.manage) + '</b>';
  if (!list.length) h += '<div class="qs-note">' + esc(QP_WORDS.none2) + '</div>';
  list.forEach(p => {
    h += '<div class="qs-act"><span>' + esc(p.name) + '</span>';
    if (qp.confirm === p.id) h += '<span class="qs-note">' + esc(QP_WORDS.sureDelete(p.name)) + '</span>' + qpLink(QP_WORDS.yes, 'qpDelete', "'" + esc(p.id) + "'") + qpLink(QP_WORDS.cancel, 'qpConfirm', 'null');
    else h += qpLink(QP_WORDS.rename, 'qpRename', "'" + esc(p.id) + "'") + qpLink(QP_WORDS.delete, 'qpConfirm', "'" + esc(p.id) + "'");
    h += '</div>';
  });
  return h + '<div class="qs-act"><button class="ghost" onclick="qpManage()">' + esc(QP_WORDS.done) + '</button></div></div>';
}
function qpConfirm(id) { qp.confirm = id; ovRepaint(); }
async function qpDelete(id) { const r = await qpPost('delete', { id: id }); if (r.ok) qp.st = r.data; qp.confirm = null; ovRepaint(); }
function qpRename(id) {
  const p = ((qp.st && qp.st.presets) || []).find(x => x.id === id);
  if (!p) return;
  qp.save = { name: p.name, err: null, dup: null, rename: id };
  qp.manage = false;
  ovRepaint();
  setTimeout(() => { const e = document.getElementById('qpName'); if (e) { e.focus(); e.select(); } }, 0);
}
"""
