"""The Providers page in the new look (2026-11-24), built to design/mockup-providers-page.html (with Gemini's reviews folded in).

Plain strings spliced into multiproxy.py's page (so no doubled braces). Nothing here knows a provider by name: the pills, the header, the key box, the Models strip and the rows are all
drawn from the provider's own data (`group`, `pill`, `tag`, `state`, `status`, `hasKey`, `models`, ...).

One action per model row, by mode (the same test the Quick Switch tab uses for "turned on": `wcOff()` in welcome_ui.py):
  * Quick Switch on: one quiet button, **Use model ›**. It calls `qsChooseJobFor({ service, model, label })`, defined by the Quick Switch page (until it exists the button just opens that
    tab). Nothing is assigned on this page, so there is no chooser, no confirmation and no failure line here.
  * Classic use: a copy icon ("Copy the model name"), and **Copy newest** on each family.

Every on-screen word is in WORDS (one place); the design side runs them through a Gemini pass.
"""
import json

WORDS = {
    "title": "Choose a provider",
    "ready": "Ready", "all": "All",
    "show": "Show",
    "notSetUp": "Not set up",
    "taskDialogue": "Dialogue", "taskDialogueNote": "Lines",
    "taskVoice": "Voice", "taskVoiceNote": "Speech",
    "taskDecision": "Decisions", "taskDecisionNote": "Actions",
    "inCloud": "Online", "onDevices": "Your devices",
    "setup": "How to set it up",
    "save": "Save", "replace": "Replace", "remove": "Remove", "cancel": "Cancel",
    "keySaved": "Key saved", "checking": "Checking the key…", "saving": "Saving…",
    "asking": "MultiProxy is asking {name} if the key works.",
    "available": "{n} models available", "available1": "1 model available",
    "notAccepted": "Key not accepted",
    "models": "Models", "check": "Check for models",
    "useModel": "Use model",
    "copyName": "Copy the model name", "copied": "Copied", "copyNewest": "Copy newest",
    "copyNewestTip": "Copy the name of the newest model in this family",
    "newest": "The newest model in this family", "latest": "Latest", "openQs": "Open Quick Switch",
    "modeQs": "Quick Switch", "modeClassic": "Classic use",
    "modeQsTip": "You choose the AI for each job inside MultiProxy. (In Classic use you copy a name into SkyrimNet instead.)",
    "modeClassicTip": "You type the model name into SkyrimNet yourself. (With Quick Switch you choose the AI for each job inside MultiProxy.)",
    "footQs": "Click Use model to assign a model to SkyrimNet tasks. Make sure SkyrimNet is pointed at MultiProxy first; custom rules set in the Routing tab still take priority.",
    "footClassic": "Click the copy icon, then paste the name into the Model box of the task in SkyrimNet. Type it exactly as shown.",
    "stepQs": "Press Use model next to the model you want.",
    "stepClassic": "Click the copy icon next to the model you want, then paste it into SkyrimNet.",
    "subSub": "Uses your subscription. No key needed.",
    "subKey": "Uses your own key.",
    "subPc": "Runs at home, on your devices.",
    "decisionsOnly": "Answers decisions only.",
    "voicesOnly": "Makes NPC voices only.",
    "checkKey": "Check key",
    "noModelsBreeze": "Breeze only makes NPC voices.",
    "noVoiceModels": "No voice models yet.",
    "noDecisionModels": "No decision models yet.",
    "noPick": "No models to pick. Can still answer decisions.",
    "openVoice": "Open the Voice tab", "openDecisions": "Open the Decisions tab",
    "saveError": "Couldn't save · Check the Help tab for details.",
}

CSS = r"""
  /* The Providers page in the new look (2026-11-24) -- pg-* classes, from design/mockup-providers-page.html. Colours only from the theme. */
  .pg-tog { display:inline-flex; border:1px solid var(--line); border-radius:6px; overflow:hidden; font-size:0.82rem }
  .pg-tog button { background:transparent; color:var(--soft); border:0; border-radius:0; padding:3px 12px; font-size:0.82rem; cursor:pointer }
  .pg-tog button + button { border-left:1px solid var(--line) }
  .pg-tog button.on { background:color-mix(in srgb, var(--text) 8%, var(--bg)); color:var(--text); font-weight:600 }
  .pg-tog button:hover { background:color-mix(in srgb, var(--text) 8%, var(--bg)); color:var(--text) }
  .grp-h b { font-weight:700; letter-spacing:0.12em; color:var(--accent-text) }
  .pg-headctl { display:inline-flex; flex-wrap:wrap; justify-content:flex-end; align-items:center; gap:12px }
  /* one row per task: its name and short label down the left, in one column across both groups; its pills wrap beside it */
  .pg-row { display:flex; align-items:flex-start; gap:14px; margin-top:12px }
  .pg-side { flex:0 0 6.5rem; padding-top:5px }
  .pg-side b { display:block; font-size:0.86rem; font-weight:600; color:var(--text) }
  .pg-side span { display:block; font-size:0.8rem; color:var(--muted) }
  .pg-row .chips { flex:1; min-width:0 }
  /* the status words for the keyboard (the mouse has the pill's `title`): drawn over the page, so nothing moves */
  .chip { position:relative }
  .pg-tip { display:none; position:absolute; left:0; top:100%; margin-top:6px; z-index:20; width:max-content; max-width:16rem; padding:5px 10px; border-radius:6px; background:var(--panel); border:1px solid var(--line2, var(--line)); color:var(--text); font-size:0.8rem; text-align:left; box-shadow:0 6px 18px rgba(0,0,0,0.35); pointer-events:none }
  .chip:focus-visible:not(:hover) .pg-tip { display:block }
  .chip { padding:5px 14px; font-size:0.92rem }
  .chip.off { opacity:0.78 }
  .chip.off:hover, .chip.off:focus-visible { opacity:1 }
  .chip.active, .chip.off.active { opacity:1; border-color:var(--accent); background:color-mix(in srgb, var(--accent) 16%, var(--bg)); box-shadow:0 0 0 2px color-mix(in srgb, var(--accent) 22%, transparent) }
  .chip.active:hover, .chip.active:active { background:color-mix(in srgb, var(--accent) 16%, var(--bg)) }
  .pg-sr { position:absolute; width:1px; height:1px; overflow:hidden; clip:rect(0 0 0 0); white-space:nowrap }
  .panel.pg-panel { margin-top:16px; padding:14px 0 0; background:none; border:0; border-top:1px solid var(--line); border-radius:0 }
  .pg-head { display:flex; justify-content:space-between; align-items:flex-start; gap:12px }
  .pg-kick { font-size:0.68rem; letter-spacing:0.14em; text-transform:uppercase; color:var(--accent-text); font-weight:700 }
  .pg-tl { display:flex; align-items:baseline; gap:10px; flex-wrap:wrap }
  .pg-tl h4 { margin:2px 0 0; font-size:1.3rem }
  .pg-sub { color:var(--muted); font-size:0.88rem }
  .pg-status { display:inline-flex; align-items:center; gap:8px; color:var(--soft); font-size:0.9rem; text-align:right }
  .pg-fam-sum { cursor:pointer; display:flex; justify-content:flex-start; align-items:center; gap:8px; color:var(--soft); font-size:0.88rem; list-style:none }
  .mg-row:focus-visible { outline:2px solid var(--accent); outline-offset:2px }
  .pg-card .help { margin:10px 0 0 }
  .pg-keyrow { display:flex; gap:8px; margin-top:14px }
  .pg-keyrow input { flex:1; min-width:0 }
  .pg-keyrow button.ghost { padding:7px 14px }
  .pg-kr { display:flex; align-items:center; gap:10px; margin-top:8px; font-size:0.88rem; color:var(--soft) }
  .pg-kr.warn { color:var(--warn-text) }
  .pg-strip { display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap; margin-top:18px; padding:6px 12px; background:color-mix(in srgb, var(--accent) 12%, color-mix(in srgb, var(--text) 6%, var(--bg))); border-radius:8px }
  .pg-strip b { font-size:0.68rem; letter-spacing:0.1em; text-transform:uppercase; color:var(--text) }          /* (the accent text was 4.28:1 on the tinted strip in Parchment) */
  .pg-strip .copy { background:transparent; color:var(--soft); border:1px solid var(--line); padding:5px 12px; font-size:0.82rem; border-radius:6px }
  .pg-strip .copy:hover { color:var(--text); border-color:var(--line2); background:transparent }
  .pg-count { font-size:0.75rem; padding:1px 10px; border-radius:99px; border:1px solid color-mix(in srgb, var(--accent) 50%, var(--line)); color:var(--text); font-variant-numeric:tabular-nums; margin-left:4px }
  .pg-mode { font-size:0.72rem; padding:1px 9px; border-radius:99px; border:1px solid var(--line); color:var(--soft); margin-left:6px }
  .pg-mr { display:flex; justify-content:space-between; align-items:center; gap:12px; padding:9px 12px; border-bottom:1px solid color-mix(in srgb, var(--line) 70%, transparent) }
  .pg-mr:last-child { border-bottom:none }
  .pg-id { display:flex; align-items:baseline; gap:12px; flex-wrap:wrap; min-width:0 }
  .pg-fr { color:var(--text); font-weight:500; font-size:0.92rem; overflow-wrap:anywhere }
  .pg-latest { font-size:0.7rem; padding:0 8px; border-radius:99px; border:1px solid color-mix(in srgb, var(--accent) 50%, var(--line)); background:color-mix(in srgb, var(--accent) 12%, transparent); color:var(--accent-text); font-weight:600; align-self:center }
  .pg-strip.pg-none { min-height:39px; box-sizing:border-box }
  .pg-strip .pg-btns { display:inline-flex; align-items:center; gap:8px }
  .pg-id code { color:var(--muted); font-size:0.8rem; overflow-wrap:anywhere }
  .pg-note { color:var(--muted); font-size:0.78rem; flex-basis:100% }
  .pg-acts { display:flex; align-items:center; gap:10px; flex:none }
  button.pg-use { background:color-mix(in srgb, var(--text) 6%, transparent); border:1px solid var(--line); color:var(--text); border-radius:7px; font-weight:500; padding:6px 14px }
  button.pg-use:hover, button.pg-use:focus-visible { background:var(--accent); border-color:var(--accent); color:var(--on-accent); font-weight:600 }
  button.pg-cp { background:transparent; border:1px solid var(--line); color:var(--muted); border-radius:7px; padding:5px 9px; line-height:1; display:inline-flex; align-items:center; gap:6px; font-size:0.85rem }
  button.pg-cp:hover, button.pg-cp:focus-visible { border-color:var(--accent); color:var(--text); background:transparent }
  button.pg-cp.done { border-color:color-mix(in srgb, var(--ok) 55%, var(--line)); color:var(--ok-text) }
  .pg-flat { margin-top:6px }
  .pg-foot { color:var(--muted); font-size:0.85rem; margin:10px 2px 0 }
  /* the model families, as recessed cards (model_groups_ui.py draws them) */
  .mgroup { background:color-mix(in srgb, var(--accent) 3%, var(--panel)); border:1px solid var(--line); border-radius:10px; margin-top:8px; overflow:hidden }
  .mgroup:first-of-type { border-top:1px solid var(--line) }
  .mg-row { display:flex; align-items:center; gap:10px; padding:11px 16px; cursor:pointer; justify-content:flex-start }
  .mg-row:hover { background:color-mix(in srgb, var(--text) 4%, transparent) }
  .mg-row:hover .mg-fam { color:var(--text) }
  .mg-chev { margin:0 -2px 0 0 }
  .mg-fam { font-weight:600; font-size:0.95rem; color:var(--text) }
  .mg-count { font-size:0.72rem; padding:1px 9px; border-radius:99px; border:1px solid color-mix(in srgb, var(--accent) 45%, var(--line)); color:var(--accent-text); font-weight:600; margin-left:10px }
  .mg-desc { flex:1; min-width:0; color:var(--muted); font-size:0.85rem }
  .mg-row .copy { margin-left:auto; flex:none; color:var(--muted); border-radius:7px; padding:5px 12px; font-size:0.82rem }
  .mg-items { padding:0; border-top:1px solid var(--line); background:color-mix(in srgb, var(--text) 4%, var(--panel)) }
  .mg-items .pg-mr { padding-left:68px }
  .mg-items .model:first-of-type { border-top:none }
  .mg-items .mgroup { margin:8px 12px 8px 40px }          /* a family under its maker: indented under it */
  .mg-items .mg-items .pg-mr { padding-left:44px }
  @media (max-width:640px) {
    .pg-row { flex-direction:column; align-items:stretch; gap:6px }
    .pg-side { flex:none; padding-top:0 }
    .pg-mr { flex-direction:column; align-items:flex-start; gap:8px }
    .mg-items .pg-mr, .mg-items .mg-items .pg-mr { padding-left:28px }
    .mg-items .mgroup { margin-left:16px }
    .mg-row { flex-wrap:wrap }
  }
  @media (prefers-reduced-motion:reduce) { .mg-chev { transition:none } }
"""

JS = r"""// ---------------- The Providers page in the new look ----------------
const PG = __WORDS__;
let pgScope = 'all';                       // 'ready' | 'unset' | 'all': which pills show (remembered while the page stays open)
const pgKeyNote = {};                      // provider -> 'checking' | 'error' while a key is being saved
const pgReplacing = {};                    // provider -> true while its saved key is being replaced
function pgQuickSwitchOn() { try { return !(typeof wcOff === 'function' && wcOff()); } catch (e) { return true; } }          // (before the welcome script has run: on, as the Quick Switch tab treats it)
// ---- the pick is the pill: provider AND task. A provider with several tasks shows one task at a time ----
var pgTask = null;                         // the task of the open provider ('dialogue' | 'voice' | 'decision')
const PG_TASK_OF_TAB = { voice: 'voice', decisions: 'decision' };          // a link from one of these tabs opens that task
// Which task to open. `opts.task`: the pill that was pressed. `opts.from`: a link, from that tab. Neither: a redraw, which keeps the task of the same provider.
function pgPickTask(p, opts, same) {
  const tasks = (p && p.tasks) || [], has = t => tasks.indexOf(t) >= 0;
  if (has(opts.task)) return opts.task;
  const link = opts.from !== undefined && !(opts.from === 'setup' && same);
  if (link && has(PG_TASK_OF_TAB[opts.from])) return PG_TASK_OF_TAB[opts.from];
  if (!link && same && has(pgTask)) return pgTask;
  return tasks[0] || null;
}
// The provider as its panel shows it: for a provider with several tasks, a copy holding only the open task's models, state and words. A provider with one task is itself.
function pgView(p) {
  const tasks = (p && p.tasks) || [];
  if (tasks.length < 2) return p;
  const task = tasks.indexOf(pgTask) >= 0 ? pgTask : tasks[0], all = p.models || [], extra = (p.taskModels || {})[task] || [];
  const v = Object.assign({}, pgFor(p, task), { task: task });
  if (task === 'dialogue') {          // everything but the models that only decide (a model that only embeds stays here, with its copy icon)
    v.models = all.filter(m => { const u = umUses(p, m[0]); return u.chat || !u.decisions; });
    return v;
  }
  const own = task === 'decision' ? all.filter(m => umUses(p, m[0]).decisions) : [];
  v.models = own.length ? own : extra;
  v.none = !v.models.length;
  v.any = null;
  delete v.headState;
  if (task === 'voice' || all.length || p.tabPick) v.empty = '';          // (the empty line is about chat models; a program that is not running keeps its own)
  if (!v.status) v.status = v.state === 'ok' ? PG.ready : v.state === 'off' ? PG.notSetUp : '';
  return v;
}
// A task whose models are chosen on its own tab, or that has none to pick here: no Use model, one link to that tab.
function pgTabOnly(p) { return !!p && (p.task === 'voice' || (p.task === 'decision' && (!!p.tabPick || !!p.none))); }
function pgUseStep(p) { return pgTabOnly(p) ? [] : [pgLastStep()]; }
function pgModeChanged() { try { if (selectedProvider && typeof selectProvider === 'function') selectProvider(selectedProvider); } catch (e) {} }          // drawn again when the page learns Quick Switch is on or off
function pgSet(scope) { pgScope = scope; if (typeof renderChips === 'function') renderChips(); }
function pgToggleHTML(ready, unset, total) {
  const b = (s, label, n) => '<button type="button" class="' + (pgScope === s ? 'on' : '') + '" aria-pressed="' + (pgScope === s) + '" onclick="pgSet(\'' + s + '\')">' + label + ' ' + n + '</button>';
  return '<span class="pg-tog" role="group" aria-label="' + PG.show + '">' + b('ready', PG.ready, ready) + b('unset', PG.notSetUp, unset) + b('all', PG.all, total) + '</span>';
}
function pgChipHTML(p, active, label, task) {
  const off = p.state === 'off', word = off ? PG.notSetUp : (p.state === 'ok' ? PG.ready : (p.status || ''));
  const on = p.id === active && (!task || !pgTask || task === pgTask);
  return '<button type="button" class="chip ' + (off ? 'off' : '') + ' ' + (on ? 'active' : '') + '" data-id="' + p.id + '"' + (task ? ' data-task="' + task + '"' : '') + ' onfocus="pgTipFit(this)" aria-pressed="' + on + '" title="' + esc(word) + '">' +
    '<span class="dot ' + p.state + '"></span>' + esc(label) + '<span class="pg-sr">, ' + esc(word) + '</span>' + (word ? '<span class="pg-tip" aria-hidden="true">' + esc(word) + '</span>' : '') + '</button>';
}
// A redraw replaces the pills (a status check coming back, or a pick): the one the keyboard is on keeps its place, and so its words.
function pgHeld() { const a = typeof document === 'undefined' ? null : document.activeElement; return a && a.matches && a.matches('#chips .chip') ? '#chips .chip[data-id="' + a.dataset.id + '"][data-task="' + a.dataset.task + '"]' : ''; }
function pgRefocus(sel) { const el = sel && document.querySelector(sel); if (el) el.focus({ preventScroll: true }); }
// A pill near the right edge: its keyboard words slide left, so they stay inside the row.
function pgTipFit(chip) {
  const tip = chip.querySelector('.pg-tip'), row = chip.closest('.pg-row');
  if (!tip || !row) return;
  tip.style.left = '0px';
  const over = tip.getBoundingClientRect().right - row.getBoundingClientRect().right;
  if (over > 0) tip.style.left = -over + 'px';
}
// Online first, then Your devices (`group` 'pc'); inside each, one row per task, its pills A to Z; a provider that does several tasks has a pill in each. A row or a group with
// nothing in this view is not drawn. The open provider stays on screen in every view.
const PG_TASKS = [['dialogue', 'taskDialogue'], ['voice', 'taskVoice'], ['decision', 'taskDecision']];          // [task, its words]
// A provider's pill under one task: its own `state` / `status`, unless it says otherwise for that task (`taskStates`).
function pgFor(p, task) { const s = (p.taskStates || {})[task]; return s ? Object.assign({}, p, s) : p; }
function pgPills(p) { return (p.tasks || []).map(t => pgFor(p, t)); }
function pgIsReady(p) { return pgPills(p).some(x => x.state === 'ok'); }                                  // any of its tasks is ready
function pgIsUnset(p) { return !pgIsReady(p) && pgPills(p).some(x => x.state === 'off'); }                // no task ready, and one not set up
function pgShown(p, task, active) {
  const state = pgFor(p, task).state;
  if (pgScope === 'all') return true;
  if (pgScope === 'ready') return p.id === active || state === 'ok';
  if (p.id === active) return state !== 'ok' || pgPills(p).every(x => x.state === 'ok');                  // (the open provider keeps a pill on screen)
  return state === 'off' && pgIsUnset(p);
}
const PG_PLACES = [['inCloud', false], ['onDevices', true]];          // [its words, on your devices]
function pgPillsHTML(providers, active) {
  return PG_PLACES.map(place => {
    const rows = PG_TASKS.map(t => {
      const list = providers.filter(p => (p.group === 'pc') === place[1] && (p.tasks || []).indexOf(t[0]) >= 0 && pgShown(p, t[0], active)).map(p => pgFor(p, t[0])).sort((a, b) => pillLabel(a).localeCompare(pillLabel(b)));
      if (!list.length) return '';
      return '<div class="pg-row" data-row="' + t[0] + '" role="group" aria-label="' + PG[t[1]] + '"><div class="pg-side"><b>' + PG[t[1]] + '</b><span>' + PG[t[1] + 'Note'] + '</span></div>' +
        '<div class="chips">' + list.map(p => pgChipHTML(p, active, pillLabel(p), t[0])).join('') + '</div></div>';
    }).join('');
    return rows ? '<div class="grp"><div class="grp-h"><b>' + PG[place[0]] + '</b></div>' + rows + '</div>' : '';
  }).join('');
}
function pgGroupLabel(p) { const g = (typeof PICKER_GROUPS !== 'undefined' ? PICKER_GROUPS : []).find(x => x[0] === p.group); return g ? g[1] : ''; }
function pgSub(p) {
  const base = p.group === 'subscription' ? PG.subSub : p.group === 'pc' ? PG.subPc : PG.subKey;
  return base + (p.tag === 'Decisions only' ? ' ' + PG.decisionsOnly : p.tag === 'Voices only' ? ' ' + PG.voicesOnly : '');
}
function pgKeyRefused(p) { return !!(p.hasKey && !p.keyless && p.state !== 'ok' && /didn.t accept/i.test(p.status || '')); }
function pgStatusWord(p) {
  if (pgKeyNote[p.id] === 'checking') return { dot: 'warn', word: PG.checking };
  if (pgKeyRefused(p)) return { dot: 'bad', word: PG.notAccepted };
  const n = (p.models || []).length;
  if (p.hasKey && !p.keyless && p.state === 'ok' && p.status === PG.keySaved && n) return { dot: 'ok', word: PG.keySaved + ': ' + (n === 1 ? PG.available1 : PG.available.replace('{n}', n)) };
  return { dot: p.headState || p.state, word: p.status || '' };          // (`headState`: the card's own dot, when the Dialogue pill's does not tell the whole story)
}
// A status in two parts ("Lead · details", DESIGN.md "A warning line has a short lead-in, then the details"): the header shows the lead-in (full words on hover) and the
// details sit under it as the warning line. A refused key's line is already in the key box.
function pgStatusParts(p) { const s = String(p.status || ''), at = s.indexOf(' · '); return at > 0 ? { lead: s.slice(0, at), rest: s.slice(at + 3) } : { lead: s, rest: '' }; }
function pgStatusLine(p) { return p.state !== 'ok' && pgStatusParts(p).rest && !pgKeyRefused(p) ? mpWarn(p.status, { cls: 'pg-stline' }) : ''; }
// The line under the model list (`empty`): a warning in the new shape; an empty list that is just a status (no devices yet) keeps the plain look, its lead-in in bold.
function pgEmptyHTML(p) {
  if (!p.empty) return '';
  if (!p.emptyStatus) return mpWarn(p.empty, { cls: 'empty' });
  const s = String(p.empty), at = s.indexOf(' · ');
  return '<div class="empty">' + (at > 0 ? '<b>' + esc(s.slice(0, at)) + '</b> · ' + esc(s.slice(at + 3)) : esc(s)) + '</div>';
}
function pgHeadHTML(p) {
  const s = pgStatusWord(p), t = p.task && PG_TASKS.find(x => x[0] === p.task);
  return '<div class="pg-head"><div><div class="pg-kick">' + esc(pgGroupLabel(p)) + '</div><div class="pg-tl"><h4>' + esc(p.pill || p.name) + '</h4>' + (t ? '<span class="pg-mode pg-task">' + PG[t[1]] + '</span>' : '') + '<span class="pg-sub">' + esc(pgSub(p)) + '</span></div></div>' +
    '<span class="pg-status" title="' + esc(s.word) + '"><span class="dot ' + s.dot + '"></span>' + esc(pgStatusParts({ status: s.word }).lead) + '</span></div>';
}
// "How to set it up": ONE card (steps_ui.py): the fold line is its heading, the steps under it, open while the provider is not ready and folded when it is (the player's own click wins, and is remembered).
function pgPanelRedraw() { try { if (selectedProvider) renderPanel(byId(selectedProvider)); } catch (e) {} }
function pgSetupCard(p, items, extra) {
  return mpCard(items, { title: PG.setup, cls: 'pg-card', name: 'setup-' + p.id, fold: { key: 'setup:' + p.id, auto: p.state !== 'ok', redraw: 'pgPanelRedraw()' }, extra: extra || '' });
}
function pgSetupHTML(p, inner) { return inner; }          // (the card above already is the fold)
function pgKeyHTML(p) {
  if (p.keyless || p.id === 'codex') return '';
  const showBox = !p.hasKey || pgReplacing[p.id] || pgKeyRefused(p), busy = pgKeyNote[p.id] === 'checking';
  if (!showBox) return '<div class="pg-keyrow"><input type="text" value="' + PG.keySaved + '" readonly aria-label="' + PG.keySaved + '"><button type="button" class="ghost" onclick="pgReplaceKey(\'' + p.id + '\')">' + PG.replace + '</button>' +
    (p.noModels ? '<button type="button" class="ghost" onclick="refreshLive(this, \'' + p.id + '\')">' + PG.checkKey + '</button>' : '') +          // a provider with no models still has its key to check (Breeze): the same check the model buttons ran (`refreshEndpoint`)
    '<button type="button" class="ghost" onclick="clearKeyReal(\'' + p.id + '\')">' + PG.remove + '</button></div><div id="keyCheck"></div>';
  const note = busy ? '<div class="pg-kr"><span class="dot warn"></span>' + PG.asking.replace('{name}', esc(p.pill || p.name)) + '</div>'
    : (pgKeyNote[p.id] === 'error' ? mpWarn(PG.saveError, { cls: 'pg-kr warn', html: true }) : (pgKeyRefused(p) ? mpWarn(p.status, { cls: 'pg-kr warn' }) : ''));
  return '<div class="pg-keyrow"><input type="password" id="keyInput" data-pid="' + p.id + '" placeholder="' + esc(p.placeholder || '') + '"' + (busy ? ' readonly' : '') + '>' +
    '<button type="button" onclick="saveKey(\'' + p.id + '\')"' + (busy ? ' disabled' : '') + '>' + (busy ? PG.saving : PG.save) + '</button>' +
    (pgReplacing[p.id] ? '<button type="button" class="ghost" onclick="pgReplaceKey(\'' + p.id + '\', true)">' + PG.cancel + '</button>' : '') + '</div><div id="keyCheck">' + note + '</div>';
}
function pgReplaceKey(id, cancel) { pgReplacing[id] = !cancel; const p = byId(id); if (p) renderPanel(p); const k = document.getElementById('keyInput'); if (k && k.focus && !cancel) k.focus(); }
function pgStripHTML(p, refresh) {
  if (p.noModels) return '<div class="pg-strip pg-none"><span>' + esc(p.id === 'breeze' ? PG.noModelsBreeze : '') + '</span></div>';          // a provider with no models to list: one plain line, no count, no buttons (same bar, same height)
  const qs = pgQuickSwitchOn(), count = (p.models || []).length;
  if (pgTabOnly(p)) {
    const tab = p.task === 'voice' ? 'voice' : 'decisions';
    const go = p.task === 'voice' && p.id === 'inworld' ? '<button type="button" class="copy pg-openqs" onclick="pgOpenQuickSwitch()">' + PG.openQs + '</button>'          // Inworld's voice is picked in Quick Switch
      : '<button type="button" class="copy pg-opentab" onclick="showMainTab(\'' + tab + '\')">' + (p.task === 'voice' ? PG.openVoice : PG.openDecisions) + '</button>';
    const none = p.task === 'voice' ? PG.noVoiceModels : p.standIn ? PG.noPick : PG.noDecisionModels;
    const left = p.none ? '<span>' + none + '</span>' : '<span><b>' + PG.models + '</b> <span class="pg-count">' + count + '</span></span>';
    return '<div class="pg-strip">' + left + '<span class="pg-btns">' + go + (p.task === 'decision' || p.tabPick ? refresh || '' : '') + '</span></div>';
  }
  const mode = qs ? '' : ' <span class="pg-mode" title="' + esc(PG.modeClassicTip) + '">' + PG.modeClassic + '</span>';
  const open = qs ? '<button type="button" class="copy pg-openqs" title="' + esc(PG.modeQsTip) + '" onclick="pgOpenQuickSwitch()">' + PG.openQs + '</button>' : '';
  return '<div class="pg-strip' + (open || refresh ? '' : ' pg-none') + '"><span><b>' + PG.models + '</b> <span class="pg-count">' + count + '</span>' + mode + '</span><span class="pg-btns">' + open + (refresh || '') + '</span></div>';
}
function pgOpenQuickSwitch() { if (typeof showMainTab === 'function') showMainTab('qswitch'); }
function pgFootHTML() { return '<div class="pg-foot">' + (pgQuickSwitchOn() ? PG.footQs : PG.footClassic) + '</div>'; }
function pgLastStep() { return pgQuickSwitchOn() ? PG.stepQs : PG.stepClassic; }
// ---- one action per model row, by mode ----
const PG_COPY_ICON = '<svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="5.5" y="5.5" width="8" height="8" rx="1.5"/><path d="M10.5 5.5V3.5a1.5 1.5 0 0 0-1.5-1.5H3.5A1.5 1.5 0 0 0 2 3.5V9a1.5 1.5 0 0 0 1.5 1.5h2"/></svg>';
function pgAction(p, mid) {
  if (pgTabOnly(p)) return '';
  const id = String(p && p.id || ''), u = p && p.task === 'decision' ? { decisions: true } : umUses(p, mid);
  if (pgQuickSwitchOn() && (u.chat || u.decisions)) return '<button type="button" class="pg-use" onclick="pgUse(this, \'' + jsq(id) + '\', \'' + jsq(mid) + '\')">' + PG.useModel + ' &#8250;</button>';
  return '<button type="button" class="pg-cp" title="' + PG.copyName + '" aria-label="' + PG.copyName + '" onclick="pgCopy(this, \'' + jsq(mid) + '\')">' + PG_COPY_ICON + '</button>';
}
function pgCopy(btn, mid) {
  try { navigator.clipboard.writeText(mid).catch(() => {}); } catch (e) {}
  if (btn.dataset.busy) return;
  btn.dataset.busy = '1';
  const was = btn.innerHTML;
  btn.classList.add('done'); btn.innerHTML = '✓ ' + PG.copied; btn.setAttribute('aria-label', PG.copied);
  setTimeout(() => { btn.classList.remove('done'); btn.innerHTML = was; btn.setAttribute('aria-label', PG.copyName); delete btn.dataset.busy; }, 1200);
}
// Use model: nothing is assigned on this page. The Quick Switch page owns the chooser ("Choose a job for <name>").
function pgUse(btn, pid, mid) {
  const full = typeof byId === 'function' ? byId(pid) : null, p = full && pgView(full), row = p && (p.models || []).find(m => m[0] === mid), label = (row && row[1]) || mid;
  const u = p ? umUses(full, mid) : {}, decides = !!p && (p.task === 'decision' || (!p.task && u.decisions && !u.chat));          // a decision model is a choice for the Decisions job only
  if (typeof qsChooseJobFor === 'function') qsChooseJobFor(decides ? { service: p.decisionService || pid, model: mid, label: label, decisions: true } : { service: pid, model: mid, label: label });
  else if (typeof showMainTab === 'function') showMainTab('qswitch');
}
// A model row: the friendly name first (plain text colour), the exact name muted in monospace beside it; the newest of a family gets a small Latest pill.
function pgRowHTML(p, row, inGroup, isNewest, extraClass, action) {
  const mid = row[0], mark = typeof mgMark === 'function' ? mgMark(row) : '';
  const note = !inGroup && !mark && row[2] ? '<span class="pg-note">' + _escapeHtml(row[2]) + '</span>' : '';
  const room = typeof mgMark === 'function' && !!(p.models || []).some(mgMark);
  return '<div class="pg-mr model' + (extraClass || '') + '"><span class="pg-id">' + (typeof mgDot === 'function' ? mgDot(mark, room) : '') + '<span class="pg-fr">' + _escapeHtml(row[1] || mid) + '</span>' + (isNewest ? '<span class="pg-latest" title="' + PG.newest + '">' + PG.latest + '</span>' : '') +
    '<code>' + _escapeHtml(mid) + '</code>' + note + '</span><span class="pg-acts">' + (action !== undefined ? action : pgAction(p, mid)) + '</span></div>';
}
// ---- Providers keeps up with your devices: while the tab is on screen (and the browser tab is not hidden), ask again what this device and the others run ----
var pgLiveTimer = null, pgLiveBusy = false;
function pgLiveShown() { const pane = document.getElementById('paneSetup'); return !document.hidden && !!pane && pane.style.display === 'block'; }
async function pgLiveRound() {
  if (pgLiveBusy || !pgLiveShown()) return;
  pgLiveBusy = true;
  try { await Promise.allSettled([opPillRefresh(), lmProviderPillRefresh()]); } finally { pgLiveBusy = false; }
}
function pgLiveSync() {
  if (pgLiveShown()) {
    if (!pgLiveTimer) { pgLiveTimer = setInterval(pgLiveRound, 5000); pgLiveRound(); }
  } else if (pgLiveTimer) {
    clearInterval(pgLiveTimer); pgLiveTimer = null;
  }
}
try { document.addEventListener('visibilitychange', pgLiveSync); } catch (e) {}
// ---- end of the live refresh ----
"""

JS = JS.replace("__WORDS__", json.dumps(WORDS))
