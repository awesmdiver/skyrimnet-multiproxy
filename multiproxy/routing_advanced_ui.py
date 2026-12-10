"""Routing's **Advanced** pages (Routing 5.0 step 5), built to design/mockup-routing-5-0.html with the rules of design/routing-5-0-spec.md section 7: **Task settings**, **Busy and
failing** and **Live activity** (routing_ui.py's live view, in its place here).

Task settings and the Flow map are one draft per task: this page edits `fm.draft.settings` ({service: {setting: value}}, only the services changed) through `fmChange`, and
Save, Undo and "leave with unsaved changes?" are the map's (routing_map_ui.py). What a column takes, what applies now, what SkyrimNet sent and the tested settings all come
from `GET /config/routing/live?settings=<task>`. Busy and failing saves each change at once (`/config/routing/service-order`, `/limit`, `/busy`), each carrying what the page
showed so a newer change is never overwritten, and each card keeps its own Undo for this visit. Plain strings, spliced into the page; classes are `fa-*`. Every server string
goes through esc(); a control says which column, box or row it is by its place in the list, never by a name written into an attribute.
Uses esc, lmPost, and routing_map_ui's fm / fmSet / fmChange / fmDrawn / fmDiscard / fmSave / fmTake / fmLoad / fmPickerPlace / fmModalClose.
"""

HTML = """    <div id="fmAdvanced" style="display:none">
      <div class="fa-tabs" role="tablist" aria-label="Advanced">
        <button type="button" role="tab" id="faTabTasks" aria-selected="true" aria-controls="faTasks" onclick="fmShow('advanced','tasks')" onkeydown="faTabKey(event,0)">Task settings</button>
        <button type="button" role="tab" id="faTabBusy" aria-selected="false" aria-controls="faBusy" onclick="fmShow('advanced','busy')" onkeydown="faTabKey(event,1)">Busy and failing</button>
        <button type="button" role="tab" id="faTabLive" aria-selected="false" aria-controls="rtLive" onclick="fmShow('advanced','live')" onkeydown="faTabKey(event,2)">Live activity</button>
      </div>
      <div id="faTasks" role="tabpanel" aria-labelledby="faTabTasks">
        <div class="fm-card">
          <div class="fm-head"><span class="fm-grp"><span class="fm-ct">Task settings</span><span id="faPickSlot"></span></span><button type="button" class="ghost" id="faReset" onclick="faResetAll()" disabled>Reset to defaults</button></div>
          <div class="fa-body" id="faBody"><div class="lm-muted">Checking your models…</div></div>
          <div id="faFoot"></div>
        </div>
      </div>
      <div id="faBusy" role="tabpanel" aria-labelledby="faTabBusy" style="display:none">
        <div class="fa-two"><div id="faFull"></div><div id="faFailing"><div class="lm-muted">Checking your models…</div></div></div>
      </div>
      <div id="rtLive" role="tabpanel" aria-labelledby="faTabLive" style="display:none"></div>
    </div>
"""

CSS = r"""
  /* Routing > Advanced (routing_advanced_ui.py) -- fa-* classes; theme colours only; the card, its head and the unsaved bar are the map's fm-* ones */
  .fa-tabs { display:flex; gap:2px; border-bottom:1px solid var(--line); margin:0 0 14px; overflow-x:auto }
  .fa-tabs > button, .fa-tabs > button:hover { font:inherit; font-size:0.88rem; background:transparent; border:0; border-bottom:2px solid transparent; border-radius:0; color:var(--muted); padding:6px 14px; cursor:pointer; white-space:nowrap }
  .fa-tabs > button:hover { color:var(--text) }
  .fa-tabs > button[aria-selected="true"] { color:var(--text); border-bottom-color:var(--accent) }
  .fa-body { padding:12px 16px 14px }
  .fa-scroll { overflow-x:auto }
  .fa-grid { border-collapse:collapse; width:100%; font-size:0.86rem }
  .fa-grid th, .fa-grid td { text-align:left; padding:8px 10px; border-top:1px solid var(--line); vertical-align:middle }
  .fa-grid thead th { border-top:0; font-size:0.9rem; color:var(--text); min-width:190px; vertical-align:bottom }
  .fa-grid thead th small, .fa-grid tbody th small { display:block; color:var(--muted); font-weight:400; font-size:0.76rem }
  .fa-grid th:first-child { position:sticky; left:0; z-index:2; background:var(--panel); min-width:150px }          /* the setting's name stays in view when five columns scroll */
  .fa-grid tbody th { font-weight:500; color:var(--body) }
  .fa-grid tr.fa-hidden { display:none }
  .fa-model { display:block; color:var(--muted); font-weight:400; font-size:0.8rem; max-width:16em; overflow:hidden; text-overflow:ellipsis; white-space:nowrap }          /* the column's model, one line, the full name on hover */
  .fa-cell { display:inline-flex; align-items:center; gap:8px; flex-wrap:wrap }
  .fa-cell input[type=text] { width:12.5em; max-width:100%; box-sizing:border-box; font-family:inherit; font-size:0.86rem }
  .fa-cell select { min-width:12.5em; font-family:inherit; font-size:0.86rem }
  .fa-chg { width:7px; height:7px; border-radius:50%; background:var(--accent); flex:none }
  .fa-chg.off { visibility:hidden }
  .fa-no { color:var(--muted); padding-left:25px !important }
  .fa-bad { color:var(--err-text); font-size:0.76rem; margin:3px 0 0 15px }
  .fa-sub { margin:3px 0 0 15px; color:var(--muted); font-size:0.76rem }
  .fa-fold { margin-top:10px; font-size:0.86rem }
  .fa-note { color:var(--muted); font-size:0.82rem; line-height:1.5; margin:10px 0 0 }
  .fa-old { margin:10px 0 0; font-size:0.86rem; color:var(--body) }
  .fa-two { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1fr); gap:14px; align-items:start }
  .fa-two > #faFull:empty { display:none } .fa-two > #faFull:empty + #faFailing { grid-column:1 / -1 }
  @media (max-width:900px) { .fa-two { grid-template-columns:minmax(0,1fr) } }
  .fa-text { padding:12px 16px 14px; color:var(--body); font-size:0.86rem; line-height:1.5 }
  .fa-svc { background:var(--bg); border:1px solid var(--line); border-radius:9px; margin-top:12px; overflow:hidden }
  .fa-svchead { display:flex; justify-content:space-between; align-items:center; gap:10px; flex-wrap:wrap; padding:9px 12px; border-bottom:1px solid var(--line); color:var(--text) }
  .fa-svchead label { display:inline-flex; align-items:center; gap:6px; font-size:0.82rem; color:var(--muted); white-space:nowrap }
  .fa-svchead input[type=text] { width:4.5em; text-align:center }
  .fa-now { padding:6px 12px; font-size:0.8rem; color:var(--muted); border-bottom:1px solid var(--line); font-variant-numeric:tabular-nums }
  .fa-order { list-style:none; margin:0; padding:0 }
  .fa-row { display:flex; align-items:center; gap:9px; padding:7px 12px; border-top:1px solid var(--line); font-size:0.88rem; color:var(--text); cursor:grab; user-select:none; -webkit-user-select:none }
  .fa-row:first-child { border-top:0 } .fa-row:hover { box-shadow:inset 3px 0 0 var(--accent) }
  .fa-row.fm-dragging { opacity:0.5 } .fa-row.fm-over { box-shadow:inset 0 0 0 1px var(--accent) }
  .fa-row .fa-name { min-width:0; overflow-wrap:anywhere }
  .fa-rank { color:var(--muted); font-size:0.8rem; min-width:1.2em; font-variant-numeric:tabular-nums }
  .fa-use { margin-left:auto; padding-left:10px; color:var(--muted); font-size:0.8rem; text-align:right }
  .fa-sentence { display:flex; gap:8px; align-items:center; flex-wrap:wrap; margin-top:12px }
  .fa-err { margin:8px 0 0 }
  .fa-pop { height:min(470px, 85vh); box-sizing:border-box; max-width:100% }
  .fa-pop .fa-list { flex:1; min-height:0; overflow-y:auto; border-top:1px solid var(--line); border-bottom:1px solid var(--line) }
  .fa-pop .fa-item { padding:8px 2px; border-bottom:1px solid var(--line); font-size:0.88rem } .fa-pop .fa-item:last-child { border-bottom:0 }
  .fa-pop .fa-item small { display:block; color:var(--muted); font-size:0.78rem; margin-left:25px }
  .fa-pop .fa-plain { margin-left:25px }
"""

JS = r"""// ---------------- Routing > Advanced (routing_advanced_ui.py) ----------------
const FA_THREE = ['temperature', 'max_tokens', 'thinking'];
const FA_SN = "SkyrimNet's setting";
const FA_THINK = [['', FA_SN], ['on', 'On'], ['off', 'Off']];
const FA_NO = "Setting not supported · This service doesn't take this setting.";          // (a hover; Gemini 2026-12-04)
const FA_FIRST = 'Primary', FA_BACKUP = 'Backup ', FA_TURN = 'Turn ', FA_FASTEST = 'Fastest right now';
const FA_TESTED = 'Tested settings', FA_KEEP = 'Keep loaded', FA_MORE = 'More settings';
const FA_SENDS = v => 'SkyrimNet sends ' + v;
const FA_ALSO_SENT = list => 'SkyrimNet also sends: ' + list + '.';
const FA_NOTHING_SEEN = "SkyrimNet's numbers appear here after its next request for this task.";
const FA_EMPTY_HELP = "An empty box uses SkyrimNet's setting.";
const FA_LOADING = 'Checking your models…';
const FA_COVERED = 'This task uses Everything else. Add a model to it on the Flow map to give it settings of its own.';
const FA_NO_MODELS = 'No model is picked for this task. Add one on the Flow map to set it up here.';
const FA_SN_ANSWERS = names => "SkyrimNet's own choice answers it now: " + names + '.';
const FA_OLD = words => 'Saved settings still apply · Earlier saved settings still apply: ' + words + '.';          // (a plain status, Gemini 2026-12-04: its lead-in bold, no amber)
const FA_REMOVE_OLD = 'Remove these settings';
const FA_OPEN_MAP = 'Open the Flow map';
const FA_ELSEWHERE = (provider, tasks) => 'Sent to ' + provider + ', so not through MultiProxy: ' + tasks + '.';
const FA_ABOUT = 'What does this task do?', FA_FROM = 'from ';
const FA_CHOOSE = n => n ? 'Choose… (' + n + ' on)' : 'Choose…';
const FA_POP_TITLE = service => 'Tested settings: ' + service;
const FA_POP_FOR = (family, job) => 'For ' + family + ', task ' + job + '.';
const FA_POP_STEPS = ['Press Use the recommended settings, then Save.', 'Play, then run Check it like SkyrimNet in Quick Test.'];
const FA_POP_ALL = 'Use the recommended settings', FA_POP_NONE = 'Switch them all off', FA_POP_DONE = 'Done';
const FA_BUILT_IN = 'Always on (built in)', FA_ON_TESTED = 'Tested: ';
const FA_QUICK_TEST = 'Open Quick Test';
// Busy and failing
const FA_FULL_TITLE = 'When a service is full';
const FA_FULL_TEXT = 'Each service has its own order.\n- When full, the next free spot goes to the highest waiting task in its list.\n- A task already being answered is never cut off.';
const FA_AT_ONCE = 'Requests at once', FA_NO_LIMIT = 'No limit';
const FA_NOW = (running, waiting) => 'Right now: ' + running + ' running · ' + (waiting ? waiting : 'none') + ' waiting';
const FA_USES_EE = what => 'Everything else' + (what ? ': ' + what : ''), FA_SN_OWN = "SkyrimNet's own choice";
const FA_MOVE_TASK = (name, service) => 'Move ' + name + ' in the ' + service + ' order. Use the arrow keys.';
const FA_MOVED = (name, n) => name + ' is now number ' + n + '.';
const FA_AGING_1 = 'Move a waiting task up one place every', FA_AGING_2 = 'so no task waits forever';
const FA_FAIL_TITLE = 'When a model keeps failing';
const FA_AFTER = 'After', FA_FAILURES = n => n + ' failures', FA_WITHIN = 'within', FA_REST_FOR = 'rest it for';
const FA_FAIL_TEXT = '- A failure, "busy" or empty reply always passes the request to the next model.\n- A reply that has already started never switches to another model.\n- If a model on this device (Ollama or LM Studio) takes too long to say its first word, MultiProxy gives up on it so the next model can answer.';
const FA_REST_TEXT = 'Resting applies to every task.\n- MultiProxy doesn\'t rest a model while it\'s still loading.\n- If every model in a list is resting, MultiProxy still tries them.';
function faOldHtml(words) { const o = mpWarnParts(FA_OLD(words)); return '<b>' + esc(o.lead) + '</b> ' + esc(o.rest); }
const FA_TYPE_LIMIT = 'Number out of range · Type a whole number from 1 to 999.';
const FA_UNDO = 'Undo';
const FA_SECONDS = n => n < 90 ? n + ' s' : (Math.round(n / 6) / 10) + ' minutes';
const FA_AGING = [3, 5, 10, 20, 30], FA_FAILS = [2, 3, 5, 10], FA_WITHINS = [30, 60, 120, 300], FA_RESTS = [60, 120, 300, 600];

let fa = { aboutKeys: {}, typed: {}, bad: {}, about: {}, pop: null, force: false, undo: { full: [], failing: [] }, err: { full: '', failing: '' }, pinned: {}, saving: false, drag: null, limitDraft: {}, focus: null };

// What a box or list calls when it changes: the change is made one beat later, once the keyboard has moved on (Tab fires the change first), so the redraw keeps the focus.
function faOn(name, ...args) { setTimeout(() => FA_CHANGES[name](...args), 0); }
function faTabKey(ev, i) {
  const step = ev.key === 'ArrowRight' ? 1 : ev.key === 'ArrowLeft' ? -1 : 0;
  if (!step) return;
  ev.preventDefault();
  const names = ['tasks', 'busy', 'live'], to = (i + step + 3) % 3;
  fmShow('advanced', names[to]);
  const el = document.getElementById(['faTabTasks', 'faTabBusy', 'faTabLive'][to]);
  if (el && el.focus) el.focus();
}
function faPanels() {          // which of the three pages is on screen
  for (const [tab, panel, sub] of [['faTabTasks', 'faTasks', 'tasks'], ['faTabBusy', 'faBusy', 'busy'], ['faTabLive', 'rtLive', 'live']]) {
    const b = document.getElementById(tab), p = document.getElementById(panel);
    if (b) { b.setAttribute('aria-selected', fm.sub === sub ? 'true' : 'false'); b.setAttribute('tabindex', fm.sub === sub ? '0' : '-1'); }
    if (p && p.style) p.style.display = fm.sub === sub ? '' : 'none';
  }
}
function faRender() {
  if (fm.view !== 'advanced') return;
  if (fm.sub === 'tasks') faTasksRender();
  else if (fm.sub === 'busy') faBusyRender();
}

// ---- Task settings ----------------------------------------------------------------------------------------------------------------------------------------------------
function faSpec(name) { return ((fm.data && fm.data.fields) || []).find(f => f.name === name) || { name: name, plain: name, kind: 'number' }; }
function faEntry() { return fm.draft ? fmEntry(fm.draft.task) : fmTask(); }
// What a column shows: the unsaved settings of its service when there are any, else what is saved and applies now.
function faValues(t, col) {
  const d = fmDraftFor(t);
  return d && d.settings && d.settings[col.service] ? d.settings[col.service] : col.values;
}
function faPositions(how, positions) {
  if (how === 'turns') return FA_TURN + positions.map(p => p + 1).join(', ');
  if (how === 'fastest') return FA_FASTEST;
  const backups = positions.filter(p => p > 0);
  return [positions.includes(0) ? FA_FIRST : '', backups.length ? FA_BACKUP + backups.join(', ') : ''].filter(Boolean).join(', ');
}
function faSame(a, b) {
  const norm = x => JSON.stringify(Object.keys(x || {}).sort().map(k => [k, k === 'tested' ? Object.keys(x[k]).sort().map(s => [s, x[k][s]]) : x[k]]));
  return norm(a) === norm(b);
}
// Change one column's settings in the draft. A column that comes back to what is saved is no change.
function faPut(t, col, change) {
  const entry = JSON.parse(JSON.stringify(faValues(t, col)));
  change(entry);
  if (entry.tested && !Object.keys(entry.tested).length) delete entry.tested;
  fa.force = true;
  return fmChange(t, d => {
    const all = Object.assign({}, d.settings || {});
    if (faSame(entry, col.values)) delete all[col.service]; else all[col.service] = entry;
    d.settings = all;
  });
}
function faColumns() { const t = faEntry(); return (t && t.settings && t.settings.columns) || []; }
// A typed or picked value. An empty box is SkyrimNet's setting; a value the setting can't take is said beside the box and is not part of the draft.
function faSet(c, name, raw) {
  const t = faEntry(), col = faColumns()[c];
  if (!t || !col) return;
  const key = col.service + ' ' + name, spec = faSpec(name), text = String(raw == null ? '' : raw).trim();
  delete fa.bad[key]; delete fa.typed[key];
  if (text !== '' && spec.kind !== 'onoff') {
    const n = Number(text.replace(',', '.'));
    if (!isFinite(n) || n < spec.min || n > spec.max || (spec.kind === 'int' && !Number.isInteger(n))) {
      fa.typed[key] = text;
      fa.bad[key] = 'Number out of range · `' + spec.plain + '` needs a ' + (spec.kind === 'int' ? 'whole ' : '') + 'number from ' + spec.min + ' to ' + spec.max + '.';
      fa.force = true;
      fmRender();
      return;
    }
    return faPut(t, col, e => { e[name] = n; });
  }
  return faPut(t, col, e => { if (text === '') delete e[name]; else e[name] = text; });
}
function faSetKeep(c, on) {
  const t = faEntry(), col = faColumns()[c];
  if (!t || !col || !col.keep) return;
  return faPut(t, col, e => { if (!('keep_loaded' in col.values) && !!on === col.keep.default) delete e.keep_loaded; else e.keep_loaded = !!on; });
}
function faInvalid() { return Object.keys(fa.bad).length > 0; }
function faForget() { fa.bad = {}; fa.typed = {}; fa.force = true; }
function faCellHtml(t, col, c, name) {
  if (!col.fields.includes(name)) return '<td class="fa-no" title="' + esc(FA_NO) + '" aria-label="' + esc(FA_NO) + '">–</td>';
  const v = faValues(t, col), key = col.service + ' ' + name, has = name in v, spec = faSpec(name);
  const label = esc(spec.plain + ', ' + col.label), fk = 'v' + c + '_' + name;
  let box;
  if (spec.kind === 'onoff') box = '<select data-fk="' + fk + '" aria-label="' + label + '" onchange="faOn(\'set\',' + c + ',\'' + name + '\',this.value)">' + FA_THINK.map(o => '<option value="' + o[0] + '"' + (o[0] === (v[name] || '') ? ' selected' : '') + '>' + esc(o[1]) + '</option>').join('') + '</select>';
  else box = '<input type="text" inputmode="decimal" data-fk="' + fk + '" aria-label="' + label + '"' + (fa.bad[key] ? ' aria-invalid="true"' : '') + ' placeholder="' + esc(FA_SN) + '" value="' + esc(key in fa.typed ? fa.typed[key] : has ? String(v[name]) : '') + '" onchange="faOn(\'set\',' + c + ',\'' + name + '\',this.value)">';
  return '<td><span class="fa-cell"><span class="fa-chg' + (has ? '' : ' off') + '"' + (has ? ' title="Changed"' : '') + '></span>' + box + '</span>' + (fa.bad[key] ? mpWarn(fa.bad[key], { err: true, cls: 'fa-bad', attrs: 'role="alert"' }) : '') + '</td>';
}
function faTestedOn(col, v) { return col.tested ? col.tested.rows.filter(r => r.tested && !r.builtInAlways && ((v.tested || {})[r.id] !== undefined ? v.tested[r.id] : r.defaultOn)).length : 0; }
function faGridHtml(t, s, how) {
  const cols = s.columns;
  let h = '<div class="fa-scroll" id="faScroll" tabindex="0" role="group" aria-label="Task settings"><table class="fa-grid"><thead><tr><th scope="col"></th>' +
    cols.map(c => { const names = (c.models || []).join(', '); return '<th scope="col"><b>' + esc(c.label) + '</b><small>' + esc(faPositions(how, c.positions)) + '</small>' + (names ? '<span class="fa-model" title="' + esc(names) + '">' + esc(names) + '</span>' : '') + '</th>'; }).join('') + '</tr></thead><tbody>';
  const row = (title, sub, cells, more, changed) => '<tr' + (more && !mpFoldOpen('fa-more') && !changed ? ' class="fa-hidden"' : '') + '><th scope="row">' + esc(title) + (sub ? '<small>' + esc(sub) + '</small>' : '') + '</th>' + cells + '</tr>';
  let hidden = false;
  for (const spec of (fm.data.fields || [])) {
    const name = spec.name, more = !FA_THREE.includes(name);
    if (!cols.some(c => c.fields.includes(name))) continue;          // no column has anything to change: no row
    const changed = cols.some(c => c.fields.includes(name) && (name in faValues(t, c) || fa.bad[c.service + ' ' + name]));
    if (more && !changed) hidden = true;
    const sent = name in s.sent ? FA_SENDS(name === 'max_tokens' ? s.sent[name] + ' tokens' : String(s.sent[name])) : '';
    h += row(spec.plain, sent, cols.map((c, i) => faCellHtml(t, c, i, name)).join(''), more, changed);
  }
  if (cols.some(c => c.tested)) {
    const changed = cols.some(c => c.tested && faValues(t, c).tested);
    if (!changed) hidden = true;
    h += row(FA_TESTED, '', cols.map((c, i) => {
      if (!c.tested) return '<td class="fa-no">–</td>';
      const v = faValues(t, c);
      return '<td><span class="fa-cell"><span class="fa-chg' + (v.tested ? '' : ' off') + '"' + (v.tested ? ' title="Changed"' : '') + '></span><button type="button" class="ghost" data-fk="tested' + i + '" aria-label="' + esc(FA_POP_TITLE(c.label)) + '" onclick="faPopOpen(' + i + ')">' + esc(FA_CHOOSE(faTestedOn(c, v))) + '</button></span></td>';
    }).join(''), true, changed);
  }
  if (cols.some(c => c.keep)) {
    const changed = cols.some(c => c.keep && 'keep_loaded' in faValues(t, c));
    if (!changed) hidden = true;
    h += row(FA_KEEP, '', cols.map((c, i) => {
      if (!c.keep) return '<td class="fa-no">–</td>';
      const v = faValues(t, c), has = 'keep_loaded' in v, on = has ? v.keep_loaded : c.keep.default;
      return '<td><span class="fa-cell"><span class="fa-chg' + (has ? '' : ' off') + '"' + (has ? ' title="Changed"' : '') + '></span><label title="' + esc(c.keep.why) + '"><input type="checkbox" data-fk="keep' + i + '"' + (on ? ' checked' : '') + ' onchange="faOn(\'keep\',' + i + ',this.checked)"> ' + esc(c.keep.label) + '</label></span>' +
        '<div class="fa-sub">' + esc(c.keep.why) + (c.keep.words ? '<br>' + (c.keep.words.indexOf(' · ') > 0 ? mpWarn(c.keep.words + (c.keep.problem ? ': ' + c.keep.problem : ''), { tag: 'span' })          // a warning (not loaded): the line with its lead-in, the engine's reason after it
          : '<span class="fm-dot ' + faKeepDot(c.keep.dot) + '"></span>' + esc(c.keep.words) + (c.keep.problem ? ' (' + esc(c.keep.problem) + ')' : '')) : '') + '</div></td>';
    }).join(''), true, changed);
  }
  h += '</tbody></table></div>';
  if (hidden) h += faFold('more', mpFoldOpen('fa-more'), 'faMore()', esc(FA_MORE), '');
  return h;
}
function faKeepDot(d) { return d === 'on' ? 'green' : d === 'warn' ? 'amber' : d === 'err' || d === 'bad' ? 'red' : ''; }
// A plain fold (the Decisions tab's dc-fold look). The page keeps whether it is open, so a redraw never shuts it.
function faFold(key, open, call, title, inside) {
  return '<details class="dc-fold fa-fold"' + (open ? ' open' : '') + '><summary data-fk="' + key + '" onclick="event.preventDefault();' + call + '">' + title + '</summary>' + inside + '</details>';
}
// Reset to defaults: every changed setting of the task on screen is emptied, as an unsaved change (Save or Undo, as ever).
function faCanReset() { const t = faEntry(); return !!t && !fm.saving && (faInvalid() || faColumns().some(c => Object.keys(faValues(t, c)).length > 0)); }
function faResetAll() {
  const t = faEntry();
  if (!t || !faCanReset()) return;
  const cols = faColumns();
  faForget();
  return fmChange(t, d => {
    const all = Object.assign({}, d.settings || {});
    for (const col of cols) { if (faSame({}, col.values)) delete all[col.service]; else all[col.service] = {}; }
    d.settings = all;
  });
}
function faResetDraw() { const b = document.getElementById('faReset'); if (b) b.disabled = !faCanReset(); }
function faMore() { mpFoldSet('fa-more', !mpFoldOpen('fa-more')); fa.force = true; fmRender(); }
function faAbout(i) { mpFoldSet(fa.aboutKeys[i], !fa.about[i]); fa.force = true; fmRender(); }
function faAboutHtml(s) {
  s.about.forEach((a, i) => { fa.aboutKeys[i] = 'fa-about:' + a.label; fa.about[i] = mpFoldOpen(fa.aboutKeys[i]); });          // (remembered per service)
  return s.about.map((a, i) => faFold('about' + i, fa.about[i], 'faAbout(' + i + ')',
    (s.about.length > 1 ? '<b>' + esc(a.label) + '</b> ' : '') + esc(FA_ABOUT) + (a.mod ? ' <span class="lm-muted">' + esc((s.about.length > 1 ? '' : FA_FROM) + a.mod) + '</span>' : ''),
    fa.about[i] ? '<div class="fa-note">' + esc(a.about) + '</div>' : '')).join('');
}
function faBodyHtml(t, drawn, s) {
  let h = '';
  const elsewhere = s.elsewhere.map(e => '<p class="fa-note">' + esc(FA_ELSEWHERE(e.provider, fmNames(e.tasks))) + '</p>').join('');
  if (!s.columns.length) {
    h += '<p class="fa-old">' + esc(drawn.usesEverythingElse ? FA_COVERED : FA_NO_MODELS) + '</p>';
    if (!drawn.usesEverythingElse && s.skyrimnetModels.length) h += '<p class="fa-note">' + esc(FA_SN_ANSWERS(s.skyrimnetModels.join(', '))) + '</p>';
    if (s.old) h += '<p class="fa-old">' + faOldHtml(s.old) + '</p><button type="button" class="ghost" data-fk="removeold" onclick="faRemoveOld()"' + (fm.draft || fm.saving ? ' disabled' : '') + '>' + esc(FA_REMOVE_OLD) + '</button>';
    h += '<p><button type="button" class="ghost" data-fk="tomap" onclick="fmShow(\'map\')">' + esc(FA_OPEN_MAP) + '</button></p>';
    return h + elsewhere + faAboutHtml(s);
  }
  h += faGridHtml(t, s, drawn.how);
  h += '<p class="fa-note">' + esc(FA_EMPTY_HELP) + (s.hasSent ? '' : ' ' + esc(FA_NOTHING_SEEN)) + (s.also.length ? ' ' + esc(FA_ALSO_SENT(s.also.map(o => o.name + ' ' + o.value).join(', '))) : '') + '</p>';
  return h + elsewhere + faAboutHtml(s);
}
// The body is not rebuilt under a box that is being typed in or a list that is open, unless the person's own change asked for it.
function faTyping() {
  const a = document.activeElement, body = document.getElementById('faBody');
  if (fa.force || !a || !body || !body.contains || !body.contains(a)) return false;
  return a.tagName === 'SELECT' || (a.tagName === 'INPUT' && a.type === 'text' && a.value !== a.defaultValue);
}
function faTasksRender() {
  fmPickerPlace();
  faResetDraw();
  if (!fm.data) { if (fm.failed) fmSet('faBody', fmErrLine(FM_LOAD_FAILED)); return; }
  const t = faEntry();
  if (!t) return;
  const drawn = fmDrawn(t);
  const s = t.settings;
  if (!s) { fmSet('faBody', '<div class="lm-muted">' + esc(FA_LOADING) + '</div>'); fmSet('faFoot', ''); return; }
  if (!faTyping()) {
    const el = document.getElementById('faScroll'), left = el ? el.scrollLeft : 0;
    if (fmSet('faBody', faBodyHtml(t, drawn, s)) && left) { const again = document.getElementById('faScroll'); if (again) again.scrollLeft = left; }
    fa.force = false;
  }
  fmSet('faFoot', faFootHtml(t, drawn));
  if (fa.pop) faPopDraw();
}
function faFootHtml(t, drawn) {
  let h = '';
  const err = fm.error ? '<div class="fm-err lm-warn" role="alert">' + mpWarnBody(fm.error) + '</div>' : '';
  h += fmDraftFor(t) || faInvalid() ? fmStickHtml(fmUnsavedHtml(t, !drawn.flow.length, faInvalid()) + err) : err;
  if (fm.note) h += '<div class="fm-err lm-warn" role="status">' + mpWarnBody(fm.note) + '</div>';
  const step = fm.data && fm.data.undo;
  if (step && step.kind === 'settings-removed') h += '<div class="fm-unsaved"><span>' + esc(FM_DONE[step.kind](step.names)) + '</span><button type="button" class="ghost" data-fk="oldundo" onclick="fmStepUndo()">' + esc(FA_UNDO) + '</button></div>';
  return h;
}
async function faRemoveOld() {
  const t = faEntry();
  if (!t || fm.saving || fm.draft) return;
  fm.saving = true; fm.error = ''; fm.note = '';
  await fmWrite('/config/routing/forget-settings', { task: t.id, version: t.version }, FM_FAILED);
  fm.saving = false;
  fa.force = true;
  fmRender();
}

// ---- the tested settings pop-up: its switches are part of the draft ----
function faPopOpen(c) { if (!faColumns()[c] || !faColumns()[c].tested) return; fa.pop = { c: c, service: faColumns()[c].service }; faPopDraw(true); }
function faPopDraw(focus) {
  const box = document.getElementById('fmModal'), t = faEntry();
  const c = faColumns().findIndex(x => fa.pop && x.service === fa.pop.service), col = faColumns()[c];
  if (!box) return;
  if (!t || !col || !col.tested) { faPopClose(); return; }
  const v = faValues(t, col), info = col.tested;
  const rows = info.rows.map((r, i) => {
    const on = (v.tested || {})[r.id] !== undefined ? v.tested[r.id] : r.defaultOn;
    const switchable = r.tested && !r.builtInAlways;
    const under = r.builtInAlways ? FA_BUILT_IN : r.tested ? (r.evidence ? FA_ON_TESTED + r.evidence : '') : r.recommended;
    return '<div class="fa-item">' + (switchable ? '<label><input type="checkbox" data-fk="sw' + i + '"' + (on ? ' checked' : '') + ' onchange="faOn(\'sw\',' + i + ',this.checked)"> ' + esc(r.label) + '</label>' : '<div class="fa-plain">' + esc(r.label) + '</div>') + (under ? '<small>' + esc(under) + '</small>' : '') + '</div>';
  }).join('');
  const html = '<div class="vc-dialog fa-pop" role="dialog" aria-modal="true" aria-labelledby="faPopTitle" tabindex="-1"><h3 id="faPopTitle">' + esc(FA_POP_TITLE(col.label)) + '</h3>' +
    '<div class="lm-muted">' + esc(FA_POP_FOR(info.family || info.model, info.jobName)) + ' ' + esc(info.testedOn || '') + '</div><div class="fa-list">' + rows + '</div>' +
    mpSteps(FA_POP_STEPS.map(esc)) + '<div class="lm-muted"><a class="lm-link" role="button" tabindex="0" onclick="faPopClose();showMainTab(\'quick\')">' + esc(FA_QUICK_TEST) + '</a></div>' +
    '<div class="vc-ft"><button type="button" class="ghost" data-fk="popnone" onclick="faPopEvery(false)">' + esc(FA_POP_NONE) + '</button><button type="button" class="ghost" data-fk="popall" onclick="faPopEvery(true)">' + esc(FA_POP_ALL) + '</button><button type="button" class="primary" data-fk="popdone" onclick="faPopClose(true)">' + esc(FA_POP_DONE) + '</button></div></div>';
  fmSet('fmModal', html);
  box.style.display = 'flex';
  if (focus) { const b = box.querySelector ? box.querySelector('[data-fk="popdone"]') : null; if (b && b.focus) b.focus(); }
}
function faPopChange(change) {
  const t = faEntry(), c = faColumns().findIndex(x => fa.pop && x.service === fa.pop.service), col = faColumns()[c];
  if (!t || !col) return;
  return faPut(t, col, e => { const sw = Object.assign({}, e.tested || {}); change(sw, col.tested.rows); e.tested = sw; });
}
function faPopSet(i, on) { return faPopChange((sw, rows) => { if (rows[i]) sw[rows[i].id] = !!on; }); }
function faPopEvery(on) { return faPopChange((sw, rows) => { for (const r of rows) if (r.tested && !r.builtInAlways) sw[r.id] = on; }); }
function faPopClose(refocus) {
  if (!fa.pop) return;
  const c = fa.pop.c;
  fa.pop = null;
  fmModalClose();
  if (refocus) fm.focus = 'tested' + c;
  fmRender();
}
try { document.addEventListener('keydown', ev => { if (ev.key === 'Escape' && fa.pop) faPopClose(true); }); } catch (e) {}

// ---- Busy and failing: each change is saved at once, and each card has its own Undo ----------------------------------------------------------------------------------
function faBusy() { return (fm.data && fm.data.busy) || null; }
function faBoxes() {          // a limited service (or one whose limit the player changed, or one shown during this visit, so a No limit tick can be taken back)
  const b = faBusy();
  return b ? b.boxes.filter(x => x.limit > 0 || x.limit !== x.default || fa.pinned[x.service]) : [];
}
function faOptions(list, current, words) {
  const all = list.includes(current) ? list : list.concat([current]).sort((a, b) => a - b);
  return all.map(n => '<option value="' + n + '"' + (n === current ? ' selected' : '') + '>' + esc(words(n)) + '</option>').join('');
}
function faUses(row) {
  const what = row.positions.length ? faPositions(row.how, row.positions) : '';
  return row.via === 'everything_else' ? FA_USES_EE(what) : row.via === 'skyrimnet' ? FA_SN_OWN : what;
}
function faCardHead(title, card) {
  return '<div class="fm-head"><span class="fm-ct">' + esc(title) + '</span><button type="button" class="ghost" data-fk="undo-' + card + '" onclick="faUndo(\'' + card + '\')"' + (fa.undo[card].length && !fa.saving ? '' : ' disabled') + '>' + esc(FA_UNDO) + '</button></div>';
}
function faCardErr(card) { return fa.err[card] ? mpWarn(fa.err[card], { cls: 'lm-warn fa-err', attrs: 'role="alert"' }) : ''; }
function faFullHtml(boxes) {
  const aging = faBusy().aging_s;
  let h = '<div class="fm-card">' + faCardHead(FA_FULL_TITLE, 'full') + '<div class="fa-text">' + mpLines(FA_FULL_TEXT) + faCardErr('full');
  boxes.forEach((b, i) => {
    const typing = b.service in fa.limitDraft, none = b.limit === 0 && !typing;
    h += '<div class="fa-svc" data-box="' + i + '"><div class="fa-svchead"><b>' + esc(b.label) + '</b><span class="fm-grp"><label>' + esc(FA_AT_ONCE) + ' <input type="text" inputmode="numeric" data-fk="lim' + i + '" aria-label="' + esc(FA_AT_ONCE + ', ' + b.label) + '"' + (none ? ' disabled' : '') +
      ' value="' + esc(typing ? fa.limitDraft[b.service] : b.limit ? String(b.limit) : '') + '" onchange="faOn(\'limit\',' + i + ',this.value)"></label><label><input type="checkbox" data-fk="nolim' + i + '"' + (none ? ' checked' : '') + ' onchange="faOn(\'nolimit\',' + i + ',this.checked)"> ' + esc(FA_NO_LIMIT) + '</label></span></div>' +
      '<div class="fa-now" data-fa-now="' + i + '">' + esc(FA_NOW(b.running, b.waiting)) + '</div><ol class="fa-order" aria-label="' + esc(b.label) + '">' +
      b.rows.map((r, k) => '<li class="fa-row" draggable="true" ondragstart="faDragStart(event,' + i + ',' + k + ')" ondragover="faDragOver(event,' + i + ',' + k + ')" ondragleave="fmDragLeave(event)" ondrop="faDrop(event,' + i + ',' + k + ')" ondragend="faDragEnd()">' +
        '<button type="button" class="fm-grip" data-fk="o' + i + '_' + k + '" aria-label="' + esc(FA_MOVE_TASK(r.name, b.label)) + '" title="' + esc(FA_MOVE_TASK(r.name, b.label)) + '" onkeydown="faGripKey(event,' + i + ',' + k + ')">⋮⋮</button>' +
        '<span class="fa-rank">' + (k + 1) + '</span><span class="fa-name">' + esc(r.name) + '</span><span class="fa-use">' + esc(faUses(r)) + '</span></li>').join('') + '</ol></div>';
  });
  return h + '<div class="fa-sentence"><label for="faAging">' + esc(FA_AGING_1) + '</label><select id="faAging" data-fk="aging" onchange="faOn(\'aging\',this.value)">' + faOptions(FA_AGING, aging, FA_SECONDS) + '</select><span class="lm-muted">' + esc(FA_AGING_2) + '</span></div></div></div>';
}
function faFailingHtml() {
  const r = faBusy().rest;
  const pick = (id, field, list, words, label) => '<select id="' + id + '" data-fk="' + field + '" aria-label="' + esc(label) + '" onchange="faOn(\'rest\',\'' + field + '\',this.value)">' + faOptions(list, r[field], words) + '</select>';
  return '<div class="fm-card">' + faCardHead(FA_FAIL_TITLE, 'failing') + '<div class="fa-text"><div class="fa-sentence" style="margin-top:0"><span>' + esc(FA_AFTER) + '</span>' + pick('faRestN', 'failures', FA_FAILS, FA_FAILURES, FA_FAIL_TITLE + ': failures') +
    '<span>' + esc(FA_WITHIN) + '</span>' + pick('faRestW', 'within_s', FA_WITHINS, FA_SECONDS, FA_WITHIN) + '<span>' + esc(FA_REST_FOR) + '</span>' + pick('faRestF', 'for_s', FA_RESTS, FA_SECONDS, FA_REST_FOR) + '</div>' + faCardErr('failing') +
    '<div class="fa-note">' + mpLines(FA_FAIL_TEXT) + '</div><div class="fa-note">' + mpLines(FA_REST_TEXT) + '</div></div></div>';
}
function faBusyRender() {
  if (fa.drag !== null) return;
  if (!faBusy()) { if (fm.failed) fmSet('faFailing', fmErrLine(FM_LOAD_FAILED)); return; }
  const boxes = faBoxes();
  for (const b of boxes) fa.pinned[b.service] = true;
  const a = document.activeElement;
  const typing = a && a.tagName === 'INPUT' && a.type === 'text' && a.value !== a.defaultValue && !fa.force;
  if (!typing) {          // the running and waiting counts change often: only they are rewritten while a box is being typed in
    fmSet('faFull', boxes.length || fa.undo.full.length || fa.err.full ? faFullHtml(boxes) : '');
    fmSet('faFailing', faFailingHtml());
    fa.force = false;
  } else {
    const root = document.getElementById('faFull');
    if (root && root.querySelectorAll) root.querySelectorAll('[data-fa-now]').forEach(el => { const b = boxes[Number(el.getAttribute('data-fa-now'))]; if (b) el.textContent = FA_NOW(b.running, b.waiting); });
  }
  if (fa.focus) {
    const el = document.getElementById('faBusy'), again = el && el.querySelector ? el.querySelector('[data-fk="' + fa.focus + '"]') : null;
    fa.focus = null;
    if (again && again.focus) again.focus();
  }
}
// One saved change. `back(answer)` says how to put it back (the call and what it sends), using what the server answered.
async function faSave(card, url, body, back) {
  if (fa.saving) return false;
  fa.saving = true; fa.err[card] = ''; fa.force = true;
  let done = false;
  try {
    const answer = await lmPost(url, body);
    fm.turn = (fm.turn || 0) + 1; fm.loading = false;
    fmTake(answer);
    if (back) { const step = back(answer); if (step) fa.undo[card].push(step); }
    done = true;
  } catch (e) {
    fa.err[card] = e.status ? e.message : FM_FAILED;
    if (e.code === 'stale') { fa.undo[card] = []; await fmLoad(true); }
  }
  fa.saving = false; fa.force = true;
  fmRender();
  return done;
}
async function faUndo(card) {
  const step = fa.undo[card][fa.undo[card].length - 1];
  if (!step || fa.saving) return;
  if (await faSave(card, step.url, step.body, null)) { fa.undo[card].pop(); fa.force = true; fmRender(); }
}
function faBoxIn(answer, service) { return ((answer.busy || {}).boxes || []).find(b => b.service === service); }
function faSetLimit(b, limit) {
  const was = b.limit;
  delete fa.limitDraft[b.service];
  if (limit === was) { fa.force = true; fmRender(); return; }
  return faSave('full', '/config/routing/limit', { service: b.service, limit: limit, expect: was }, () => ({ url: '/config/routing/limit', body: { service: b.service, limit: was, expect: limit } }));
}
function faLimit(i, text) {
  const b = faBoxes()[i];
  if (!b) return;
  const n = Number(String(text).trim());
  if (!Number.isInteger(n) || n < 1 || n > 999) { fa.limitDraft[b.service] = String(text); fa.err.full = FA_TYPE_LIMIT; fa.force = true; fmRender(); return; }
  fa.err.full = '';
  if (b.limit) fa.last = Object.assign(fa.last || {}, { [b.service]: b.limit });
  return faSetLimit(b, n);
}
// No limit ticked: saved at once. Unticked: the number it had before (or the program's own) comes back; with neither, the box opens for a number and nothing is saved until one is typed.
function faNoLimit(i, on) {
  const b = faBoxes()[i];
  if (!b) return;
  fa.err.full = '';
  if (on) { delete fa.limitDraft[b.service]; if (b.limit) fa.last = Object.assign(fa.last || {}, { [b.service]: b.limit }); return faSetLimit(b, 0); }
  const back = (fa.last || {})[b.service] || b.default;
  if (back) return faSetLimit(b, back);
  fa.limitDraft[b.service] = ''; fa.force = true; fa.focus = 'lim' + i;
  fmRender();
}
function faReorder(i, from, to) {
  const b = faBoxes()[i];
  if (!b || fa.saving || from === to || from < 0 || to < 0 || from >= b.rows.length || to >= b.rows.length) return;
  const rows = b.rows.slice(), [one] = rows.splice(from, 1);
  rows.splice(to, 0, one);
  fa.focus = 'o' + i + '_' + to;
  fmSayNow(FA_MOVED(one.name, to + 1));
  const service = b.service, was = b.own || null;
  return faSave('full', '/config/routing/service-order', { service: service, version: b.version, tasks: rows.map(r => r.id) }, answer => {
    const now = faBoxIn(answer, service);
    return now ? { url: '/config/routing/service-order', body: { service: service, restore: was, version: now.version } } : null;
  });
}
function faGripKey(ev, i, k) {
  const step = ev.key === 'ArrowUp' ? -1 : ev.key === 'ArrowDown' ? 1 : 0;
  if (!step) return;
  ev.preventDefault();
  return faReorder(i, k, k + step);
}
function faDragStart(ev, i, k) {
  fa.drag = { i: i, k: k };
  try { ev.currentTarget.classList.add('fm-dragging'); ev.dataTransfer.setData('text/plain', String(k)); ev.dataTransfer.effectAllowed = 'move'; } catch (e) {}
}
function faDragOver(ev, i, k) {
  if (!fa.drag || fa.drag.i !== i) return;          // a row moves within its own service only
  ev.preventDefault();
  if (k !== fa.drag.k) { try { ev.currentTarget.classList.add('fm-over'); } catch (e) {} }
}
function faDrop(ev, i, k) {
  if (!fa.drag || fa.drag.i !== i) return;
  ev.preventDefault();
  const from = fa.drag.k;
  fa.drag = null;
  fmDragClear();
  return faReorder(i, from, k);
}
function faDragEnd() { if (!fa.drag) return; fa.drag = null; fmDragClear(); fmRender(); }
function faAgingSet(v) {
  const was = faBusy().aging_s, n = Number(v);
  if (n === was) return;
  return faSave('full', '/config/routing/busy', { aging_s: n, expect: { aging_s: was } }, () => ({ url: '/config/routing/busy', body: { aging_s: was, expect: { aging_s: n } } }));
}
function faRestSet(field, v) {
  const was = faBusy().rest, now = Object.assign({}, was, { [field]: Number(v) });
  if (now[field] === was[field]) return;
  return faSave('failing', '/config/routing/busy', { rest: now, expect: { rest: was } }, () => ({ url: '/config/routing/busy', body: { rest: was, expect: { rest: now } } }));
}
const FA_CHANGES = { set: faSet, keep: faSetKeep, sw: faPopSet, limit: faLimit, nolimit: faNoLimit, aging: faAgingSet, rest: faRestSet };
"""
