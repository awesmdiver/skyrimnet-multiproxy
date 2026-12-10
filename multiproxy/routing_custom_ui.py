"""Routing > custom routes (2026-12-04), built to design/mockup-your-own-names-in-routing.html Revision 2: the picker's CUSTOM group and "+ New custom route…", the New custom
route, Rename and Delete pop-ups, the `job/<name>` line with Copy at the top of the flow map, and the job card's "Used by …" lines. Plain strings spliced into
the page at the end of routing_map_ui.py (CSS and JS), whose `fm` state, fmSet, fmTake, fmSetTask, fmModalClose and lmPost/esc it uses. Classes are `rc-*`.

What a custom route is and how it answers: routing.py ("custom routes"). The server's writes: `/config/routing/custom/check`, `/new`, `/rename`, `/delete` (multiproxy.py).
Each route in the map's read carries `custom: {name, model, users, auto, state}` (multiproxy._custom_view). The pop-ups never change height: the warning line and the
impact lines keep their space whether or not they hold words.
"""

CSS = r"""
  /* Routing > custom routes (routing_custom_ui.py) -- rc-* classes; theme colours only */
  .rc-grp { padding:8px 9px 3px; color:var(--accent-text); font-size:0.7rem; font-weight:700; letter-spacing:0.07em; text-transform:uppercase; border-top:1px solid var(--line); margin-top:4px }
  .fm-opt small.rc-note { max-width:145px; overflow:hidden; text-overflow:ellipsis }
  .fm-opt.rc-new { color:var(--accent-text); font-weight:600 }
  .rc-bar { display:flex; align-items:center; gap:10px; flex-wrap:wrap; padding:9px 16px; border-bottom:1px solid var(--line); color:var(--muted); font-size:0.86rem }
  .rc-bar code { font-family:ui-monospace, Consolas, monospace; font-size:0.82rem; padding:2px 8px; border-radius:6px; background:var(--bg); border:1px solid var(--line); color:var(--text) }
  .rc-btns { display:inline-flex; gap:6px }
  .rc-one { white-space:nowrap; overflow:hidden; text-overflow:ellipsis; max-width:100% }
  .rc-amber { color:var(--warn-text, var(--warn)) }
  .rc-row { display:flex; align-items:center; gap:10px }
  .rc-row > .rc-lbl { width:110px; flex:none; color:var(--muted); font-weight:600 }
  .rc-row > input, .rc-row > select { flex:1; min-width:0 }
  .rc-row > input.rc-bad { border-color:var(--warn) }
  .rc-warn { color:var(--warn-text, var(--warn)); height:20px; line-height:20px; font-size:0.8rem; margin:2px 0 0 120px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis }
  .rc-steps { margin:4px 0 0; padding-left:22px; line-height:1.7 }
  .rc-steps code { font-family:ui-monospace, Consolas, monospace; font-size:0.82rem; padding:1px 7px; border-radius:6px; background:var(--bg); border:1px solid var(--line); color:var(--text) }
  .rc-scope { color:var(--muted); font-size:0.8rem; margin:2px 0 0 }
  .rc-impact { height:44px; line-height:22px; font-size:0.82rem }
  .rc-delbody { height:22px; line-height:22px }
  .rc-delwarn { height:22px; line-height:22px; font-size:0.82rem }
  .rc-x { margin-left:auto; background:transparent; border:0; color:var(--muted); font-size:1rem; cursor:pointer; padding:2px 6px }
  .rc-x:hover { color:var(--text) }
  .rc-err { min-height:0 }
  .rc-nomodels { display:block; font-size:0.82rem; margin-top:3px; white-space:nowrap }
  .fm-hub .rc-nomodels b { display:inline }
  .rc-sm { padding:1px 9px; font-size:0.8rem }
  .rc-steps button:disabled, .rc-bar button:disabled { opacity:0.45; cursor:default }
  .fm-add.fm-alone:has(.rc-primary) { width:210px } .fm-add.fm-alone button.rc-primary { min-height:92px; border-color:var(--accent); color:var(--text); font-weight:600 }
"""

JS = r"""// ---------------- Routing > custom routes (routing_custom_ui.py) ----------------
const RC_GROUP = 'Custom', RC_NEW = '+ New custom route…';
const RC_NOTE_NONE = 'No models yet', RC_NOTE_UNUSED = 'not used yet';
const RC_NEW_TITLE = 'New custom route';
const RC_NEW_INTRO = 'Give specific characters their own AI and backups. Existing overrides keep working.';
const RC_NAME = 'Name', RC_NAME_HINT = 'e.g. companion', RC_START = 'Start with', RC_NEW_NAME = 'New name';
const RC_START_DIALOGUE = "Dialogue's models", RC_START_OF = name => name + "'s models", RC_START_EMPTY = 'Empty (no models yet)';
const RC_THEN = 'Then in SkyrimNet:';
const RC_STEP1 = 'Open SkyrimNet, go to <b>Characters</b>, and pick a character.';
const RC_STEP2 = 'Open <b>Overrides</b> → <b>Dialogue Model</b> and set <b>Provider</b> to <b>MultiProxy</b>.';
const RC_STEP3 = (slug, copy) => 'Set <b>Model</b> to ' + slug + ' ' + copy + ' and save.';
const RC_SCOPE = 'Works anywhere else in SkyrimNet that asks for a model.';
const RC_COPY = 'Copy', RC_COPIED = 'Copied', RC_CANCEL = 'Cancel', RC_CREATE = 'Create', RC_RENAME = 'Rename', RC_DELETE = 'Delete', RC_CLOSE = 'Close';
const RC_WARN = { builtin: 'Name already reserved · That name is used by a built-in task.', taken: 'Name already in use · That name is already in use.', chars: 'Invalid characters in name · Use letters, numbers, and dashes only.' };          // (Gemini, 2026-12-04)
const RC_SET_MODEL = 'In SkyrimNet, set <b>Model</b> to';
const RC_CARD_USED = names => 'Used by ' + names, RC_CARD_UNUSED = 'Not used in SkyrimNet yet';
const RC_NO_REQUESTS = 'No requests yet';
const RC_NO_MODELS = "No models yet · Using **Dialogue**'s models for now.";
const RC_ADD_PRIMARY = '+ Add Primary model';
const RC_RENAME_TITLE = code => 'Rename ' + code, RC_DELETE_TITLE = code => 'Delete ' + code + '?';          // (`code`: the name, already made safe)
const RC_NOBODY = code => 'No characters in SkyrimNet use ' + code + '.';
const RC_USED_BY = names => 'Used by ' + names + ' in SkyrimNet.';
const RC_UPDATE = slug => 'Update their SkyrimNet <b>Model</b> to ' + slug + ' after renaming.';
const RC_FALLBACK = "Falls back to Dialogue · After deleting, they will fall back to **Dialogue**'s models.";          // (a warning line, steps_ui.py mpWarn: lead-in · details)
const RC_FAILED = "Couldn't save · Check that MultiProxy is still running.";

let rc = null;          // the open pop-up: {kind: 'new' | 'rename' | 'delete', key, typed, name, problem, start, busy, error, asked}

function rcIs(t) { return !!(t && t.custom); }
function rcNames(list, max, more) {          // "Serana, Lydia +2" (picker, max 2) or "Serana, Lydia, Inigo, Lucien +2 more" (card and pop-ups, max 4)
  const l = list || [], n = l.length - max;
  return l.slice(0, max).join(', ') + (n > 0 ? ' +' + n + (more ? ' more' : '') : '');
}
function rcSlug(name) { return 'job/' + (name || '<name>'); }
function rcCode(text) { return '<code>' + esc(text) + '</code>'; }
function rcDot(t) { const s = t.custom.state; return s === 'none' ? 'amber' : s === 'used' ? 'green' : ''; }
function rcNote(t) { const c = t.custom; return c.state === 'none' ? RC_NOTE_NONE : c.users.length ? rcNames(c.users, 2, false) : RC_NOTE_UNUSED; }
function rcOptHtml(t) {          // one custom route in the picker
  return '<span class="fm-dot ' + rcDot(t) + '"></span><span class="fm-optname">' + esc(fmName(t)) + '</span><small class="rc-note" title="' + esc(rcNote(t)) + '">' + esc(rcNote(t)) + '</small>';
}

// ---- the flow map: the `job/<name>` line with Rename and Delete, the job card's lines ----
function rcBarHtml(t) {
  if (!rcIs(t)) return '';
  const off = fm.draft || fm.saving ? ' disabled' : '';
  return '<div class="rc-bar"><span>' + RC_SET_MODEL + '</span>' + rcCode(t.custom.model) +
    '<button type="button" class="ghost rc-sm" data-fk="rccopy" onclick="rcCopy(this, ' + "'" + esc(t.custom.model) + "'" + ')">' + esc(RC_COPY) + '</button>' +
    '<span style="flex:1"></span><span class="rc-btns"><button type="button" class="ghost" data-fk="rcrename" onclick="rcOpen(\'rename\')"' + off + '>' + esc(RC_RENAME) + '</button>' +
    '<button type="button" class="ghost" data-fk="rcdelete" onclick="rcOpen(\'delete\')"' + off + '>' + esc(RC_DELETE) + '</button></span></div>';
}
function rcHubLines(t, model) {          // under the name on the job card
  const c = t.custom, total = t.counts && t.counts.week ? (t.counts.week.total || 0) + (t.counts.week.unanswered || 0) : 0;
  let h = '<small class="rc-one" title="' + esc(c.users.join(', ')) + '">' + esc(c.users.length ? RC_CARD_USED(rcNames(c.users, 4, true)) : RC_CARD_UNUSED) + '</small>';
  if (!model.flow.length) return h + '<div class="rc-amber rc-nomodels" role="status"><span class="fm-dot amber"></span>' + mpWarnText(RC_NO_MODELS) + '</div>';
  // The flow map's own line (routing_map_ui.py, FM_SUB / FM_SUB_NONE) shows whenever it has counts, and already says when there are none: "No requests yet" only
  // stands in when it doesn't. One line either way, so the box keeps its height when the first request arrives.
  return h + (total || model.counts ? '' : '<small>' + esc(RC_NO_REQUESTS) + '</small>');
}
function rcCopy(btn, text) {
  try { navigator.clipboard.writeText(text); } catch (e) {}
  if (!btn) return;
  btn.textContent = RC_COPIED;
  setTimeout(() => { btn.textContent = RC_COPY; }, 1200);
}

// ---- the pop-ups ----
function rcOpen(kind) {
  const t = kind === 'new' ? null : fmTask();
  if (kind !== 'new' && !rcIs(t)) return;
  if (fmPending()) { fmAsk(() => rcOpen(kind)); return; }
  rc = { kind: kind, key: t ? t.id : null, typed: '', name: '', problem: 'empty', start: '', busy: false, error: '', asked: 0 };
  rcDraw(true);
}
function rcClose() { rc = null; fmModalClose(); }
function rcEntry() { return rc && rc.key ? fmEntry(rc.key) : null; }
function rcStartOptions() {          // "Dialogue's models" first, then every other task that has models, then "Empty (no models yet)"
  const opts = [['', RC_START_DIALOGUE]];
  for (const t of fmTasks()) {
    if (rcIs(t) || !(t.flow || []).length || t.usesEverythingElse || (t.keys || []).includes('dialogue')) continue;
    opts.push([t.id, RC_START_OF(fmName(t))]);
  }
  const ee = fmEE();
  if (ee && (ee.flow || []).length) opts.push([ee.id, RC_START_OF('Everything else')]);
  return opts.concat([['empty', RC_START_EMPTY]]);
}
function rcDraw(first) {
  const box = document.getElementById('fmModal');
  if (!box || !rc) return;
  if (!first) { rcUpdate(); return; }
  let h = '';
  const x = '<button type="button" class="rc-x" aria-label="' + RC_CLOSE + '" onclick="rcClose()">✕</button>';
  if (rc.kind === 'new') {
    h = '<div class="rc-row"><h3 id="rcTitle" style="margin:0">' + esc(RC_NEW_TITLE) + '</h3>' + x + '</div><p class="lm-muted" style="margin:0">' + esc(RC_NEW_INTRO) + '</p>' +
      '<div><div class="rc-row"><label class="rc-lbl" for="rcName">' + esc(RC_NAME) + '</label><input type="text" id="rcName" placeholder="' + esc(RC_NAME_HINT) + '" autocomplete="off" spellcheck="false" maxlength="60" oninput="rcTyped(this.value)"></div>' +
      '<div class="rc-warn" id="rcWarn" role="status">&nbsp;</div>' +
      '<div class="rc-row"><label class="rc-lbl" for="rcStart">' + esc(RC_START) + '</label><select id="rcStart" onchange="rc.start = this.value">' +
      rcStartOptions().map(o => '<option value="' + esc(o[0]) + '">' + esc(o[1]) + '</option>').join('') + '</select></div></div>' +
      '<div class="lm-muted">' + esc(RC_THEN) + '</div><ol class="rc-steps"><li>' + RC_STEP1 + '</li><li>' + RC_STEP2 + '</li><li id="rcStep3"></li></ol><p class="rc-scope">' + esc(RC_SCOPE) + '</p>' +
      '<div class="lm-warn rc-err" id="rcErr" role="alert"></div>' +
      '<div class="vc-ft"><button type="button" class="ghost" onclick="rcClose()">' + esc(RC_CANCEL) + '</button><button type="button" class="primary" id="rcGo" onclick="rcGo()" disabled>' + esc(RC_CREATE) + '</button></div>';
  } else if (rc.kind === 'rename') {
    const t = rcEntry();
    h = '<div class="rc-row"><h3 id="rcTitle" style="margin:0">' + RC_RENAME_TITLE(rcCode(t.custom.name)) + '</h3>' + x + '</div>' +
      '<div><div class="rc-row"><label class="rc-lbl" for="rcName">' + esc(RC_NEW_NAME) + '</label><input type="text" id="rcName" autocomplete="off" spellcheck="false" maxlength="60" oninput="rcTyped(this.value)"></div>' +
      '<div class="rc-warn" id="rcWarn" role="status">&nbsp;</div><div class="rc-impact" id="rcImpact"></div></div>' +
      '<div class="lm-warn rc-err" id="rcErr" role="alert"></div>' +
      '<div class="vc-ft"><button type="button" class="ghost" onclick="rcClose()">' + esc(RC_CANCEL) + '</button><button type="button" class="primary" id="rcGo" onclick="rcGo()" disabled>' + esc(RC_RENAME) + '</button></div>';
  } else {
    const t = rcEntry(), c = t.custom;
    h = '<div class="rc-row"><h3 id="rcTitle" style="margin:0">' + RC_DELETE_TITLE(rcCode(c.name)) + '</h3>' + x + '</div>' +
      (c.users.length ? '<div class="rc-delbody rc-one">' + esc(RC_USED_BY(rcNames(c.users, 4, true))) + '</div>' + mpWarn(RC_FALLBACK, { cls: 'rc-delwarn rc-one' })
        : '<div class="rc-delbody rc-one lm-muted">' + RC_NOBODY(rcCode(c.model)) + '</div><div class="rc-delwarn">&nbsp;</div>') +
      '<div class="lm-warn rc-err" id="rcErr" role="alert"></div>' +
      '<div class="vc-ft"><button type="button" class="ghost" id="rcCancel" onclick="rcClose()">' + esc(RC_CANCEL) + '</button><button type="button" class="primary" id="rcGo" onclick="rcGo()">' + esc(RC_DELETE) + '</button></div>';
  }
  box.innerHTML = '<div class="vc-dialog" role="dialog" aria-modal="true" aria-labelledby="rcTitle" tabindex="-1" onkeydown="if (event.key === \'Escape\') { event.preventDefault(); rcClose(); }">' + h + '</div>';
  box.style.display = 'flex';
  rcUpdate();
  const f = document.getElementById(rc.kind === 'delete' ? 'rcCancel' : 'rcName');
  if (f && f.focus) f.focus();
}
function rcUpdate() {          // only the parts that change while typing: the warning line, the live `job/<name>`, the impact lines and the buttons
  if (!rc) return;
  const ok = !rc.problem && !rc.busy, warn = document.getElementById('rcWarn'), input = document.getElementById('rcName');
  if (warn) { if (RC_WARN[rc.problem]) warn.innerHTML = mpWarn(RC_WARN[rc.problem], { tag: 'span' }); else warn.textContent = ' '; }          // (short: one piece, all lead-in)
  if (input && input.classList) input.classList.toggle('rc-bad', !!RC_WARN[rc.problem]);
  const step = document.getElementById('rcStep3');
  if (step) step.innerHTML = RC_STEP3(rcCode(rcSlug(rc.name)), '<button type="button" class="ghost rc-sm" id="rcCopyBtn" onclick="rcCopy(this, rcSlug(rc.name))"' + (rc.problem ? ' disabled' : '') + '>' + esc(RC_COPY) + '</button>');
  const impact = document.getElementById('rcImpact'), t = rcEntry();
  if (impact && t) {
    const c = t.custom;
    impact.className = 'rc-impact' + (c.users.length ? ' rc-amber' : ' lm-muted');
    impact.innerHTML = c.users.length ? mpWarn('Route in use · ' + RC_USED_BY(rcNames(c.users, 4, true)), { cls: 'rc-one' }) + '<div class="rc-one">' + RC_UPDATE(rcCode(rcSlug(rc.name || c.name))) + '</div>'
      : '<div class="rc-one">' + RC_NOBODY(rcCode(c.model)) + '</div><div class="rc-one">&nbsp;</div>';
  }
  const err = document.getElementById('rcErr');
  if (err) err.innerHTML = rc.error ? mpWarn(rc.error, { tag: 'span' }) : '';
  const go = document.getElementById('rcGo');
  if (go) go.disabled = rc.kind === 'delete' ? rc.busy : !ok;
}
function rcClean(s) {          // as the server keeps it: a leading job/ dropped, lower case, spaces as dashes
  let v = String(s || '').trim();
  if (v.toLowerCase().startsWith('job/')) v = v.slice(4);
  return v.trim().toLowerCase().replace(/\s+/g, '-');
}
async function rcTyped(value) {
  if (!rc) return;
  rc.typed = value; rc.name = rcClean(value); rc.error = '';
  rc.problem = !rc.name ? 'empty' : /^[a-z0-9]+(-[a-z0-9]+)*$/.test(rc.name) && rc.name.length <= 40 ? 'checking' : 'chars';
  if (rc.kind === 'rename') { const t = rcEntry(); if (t && rc.name === t.custom.name) rc.problem = 'same'; }
  rcUpdate();
  if (rc.problem !== 'checking') return;
  const asked = ++rc.asked, name = rc.name;
  try {
    const r = await (await fetch('/config/routing/custom/check?name=' + encodeURIComponent(name) + (rc.key ? '&key=' + encodeURIComponent(rc.key) : ''))).json();
    if (!rc || asked !== rc.asked) return;
    rc.problem = r.problem || '';
  } catch (e) { if (rc && asked === rc.asked) rc.problem = ''; }          // (the save checks again)
  rcUpdate();
}
async function rcGo() {
  if (!rc || rc.busy || (rc.kind !== 'delete' && rc.problem)) return;
  rc.busy = true; rc.error = ''; rcUpdate();
  const url = '/config/routing/custom/' + rc.kind;
  const body = rc.kind === 'new' ? { name: rc.name, start: rc.start || undefined } : rc.kind === 'rename' ? { task: rc.key, name: rc.name } : { task: rc.key };
  try {
    const data = await lmPost(url, body);
    fmTake(data);
    const kind = rc.kind;
    rcClose();
    if (kind === 'new' && data.made) fmSetTask(data.made);
    else if (kind === 'delete') { fm.task = null; try { localStorage.removeItem('routing.task'); } catch (e) {} fmRender(); }
    else fmRender();
  } catch (e) {
    if (!rc) return;
    rc.busy = false;
    if (RC_WARN[e.code]) rc.problem = e.code; else rc.error = e.status ? e.message : RC_FAILED;
    rcUpdate();
  }
}
"""
