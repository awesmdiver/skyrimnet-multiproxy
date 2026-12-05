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
  @media (max-width:640px) {
    .pg-mr { flex-direction:column; align-items:flex-start; gap:8px }
    .mg-items .pg-mr { padding-left:28px }
    .mg-row { flex-wrap:wrap }
  }
  @media (prefers-reduced-motion:reduce) { .mg-chev { transition:none } }
"""

JS = r"""// ---------------- The Providers page in the new look ----------------
const PG = __WORDS__;
let pgScope = 'all';                       // 'ready' | 'all': which pills show (remembered while the page stays open)
const pgKeyNote = {};                      // provider -> 'checking' | 'error' while a key is being saved
const pgReplacing = {};                    // provider -> true while its saved key is being replaced
function pgQuickSwitchOn() { try { return !(typeof wcOff === 'function' && wcOff()); } catch (e) { return true; } }          // (before the welcome script has run: on, as the Quick Switch tab treats it)
function pgModeChanged() { try { if (selectedProvider && typeof selectProvider === 'function') selectProvider(selectedProvider); } catch (e) {} }          // drawn again when the page learns Quick Switch is on or off
function pgSet(scope) { pgScope = scope; if (typeof renderChips === 'function') renderChips(); }
function pgToggleHTML(ready, total) {
  const b = (s, label, n) => '<button type="button" class="' + (pgScope === s ? 'on' : '') + '" aria-pressed="' + (pgScope === s) + '" onclick="pgSet(\'' + s + '\')">' + label + ' ' + n + '</button>';
  return '<span class="pg-tog" role="group" aria-label="' + PG.show + '">' + b('ready', PG.ready, ready) + b('all', PG.all, total) + '</span>';
}
function pgChipHTML(p, active, label) {
  const off = p.state === 'off', word = off ? PG.notSetUp : (p.state === 'ok' ? PG.ready : (p.status || ''));
  return '<button type="button" class="chip ' + (off ? 'off' : '') + ' ' + (p.id === active ? 'active' : '') + '" data-id="' + p.id + '" aria-pressed="' + (p.id === active) + '" title="' + esc(word) + '">' +
    '<span class="dot ' + p.state + '"></span>' + esc(label) + '<span class="pg-sr">, ' + esc(word) + '</span></button>';
}
function pgGroupLabel(p) { const g = (typeof PICKER_GROUPS !== 'undefined' ? PICKER_GROUPS : []).find(x => x[0] === p.group); return g ? g[1] : ''; }
function pgSub(p) {
  const base = p.group === 'subscription' ? PG.subSub : p.group === 'pc' ? PG.subPc : PG.subKey;
  return base + (p.tag === 'Decisions only' ? ' ' + PG.decisionsOnly : '');
}
function pgKeyRefused(p) { return !!(p.hasKey && !p.keyless && p.state !== 'ok' && /didn.t accept/i.test(p.status || '')); }
function pgStatusWord(p) {
  if (pgKeyNote[p.id] === 'checking') return { dot: 'warn', word: PG.checking };
  if (pgKeyRefused(p)) return { dot: 'bad', word: PG.notAccepted };
  const n = (p.models || []).length;
  if (p.hasKey && !p.keyless && p.state === 'ok' && p.status === PG.keySaved && n) return { dot: 'ok', word: PG.keySaved + ': ' + (n === 1 ? PG.available1 : PG.available.replace('{n}', n)) };
  return { dot: p.state, word: p.status || '' };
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
  const s = pgStatusWord(p);
  return '<div class="pg-head"><div><div class="pg-kick">' + esc(pgGroupLabel(p)) + '</div><div class="pg-tl"><h4>' + esc(p.pill || p.name) + '</h4><span class="pg-sub">' + esc(pgSub(p)) + '</span></div></div>' +
    '<span class="pg-status" title="' + esc(s.word) + '"><span class="dot ' + s.dot + '"></span>' + esc(pgStatusParts({ status: s.word }).lead) + '</span></div>';
}
// "How to set it up": ONE card (steps_ui.py): the fold line is its heading, the steps under it, open while the provider is not ready and folded when it is (the player's own click wins, kept for the session).
function pgPanelRedraw() { try { if (selectedProvider) renderPanel(byId(selectedProvider)); } catch (e) {} }
function pgSetupCard(p, items, extra) {
  return mpCard(items, { title: PG.setup, cls: 'pg-card', name: 'setup-' + p.id, fold: { key: 'setup:' + p.id, auto: p.state !== 'ok', redraw: 'pgPanelRedraw()' }, extra: extra || '' });
}
function pgSetupHTML(p, inner) { return inner; }          // (the card above already is the fold)
function pgKeyHTML(p) {
  if (p.keyless || p.id === 'codex') return '';
  const showBox = !p.hasKey || pgReplacing[p.id] || pgKeyRefused(p), busy = pgKeyNote[p.id] === 'checking';
  if (!showBox) return '<div class="pg-keyrow"><input type="text" value="' + PG.keySaved + '" readonly aria-label="' + PG.keySaved + '"><button type="button" class="ghost" onclick="pgReplaceKey(\'' + p.id + '\')">' + PG.replace + '</button>' +
    '<button type="button" class="ghost" onclick="clearKeyReal(\'' + p.id + '\')">' + PG.remove + '</button></div><div id="keyCheck"></div>';
  const note = busy ? '<div class="pg-kr"><span class="dot warn"></span>' + PG.asking.replace('{name}', esc(p.pill || p.name)) + '</div>'
    : (pgKeyNote[p.id] === 'error' ? mpWarn(PG.saveError, { cls: 'pg-kr warn', html: true }) : (pgKeyRefused(p) ? mpWarn(p.status, { cls: 'pg-kr warn' }) : ''));
  return '<div class="pg-keyrow"><input type="password" id="keyInput" data-pid="' + p.id + '" placeholder="' + esc(p.placeholder || '') + '"' + (busy ? ' readonly' : '') + '>' +
    '<button type="button" onclick="saveKey(\'' + p.id + '\')"' + (busy ? ' disabled' : '') + '>' + (busy ? PG.saving : PG.save) + '</button>' +
    (pgReplacing[p.id] ? '<button type="button" class="ghost" onclick="pgReplaceKey(\'' + p.id + '\', true)">' + PG.cancel + '</button>' : '') + '</div><div id="keyCheck">' + note + '</div>';
}
function pgReplaceKey(id, cancel) { pgReplacing[id] = !cancel; const p = byId(id); if (p) renderPanel(p); const k = document.getElementById('keyInput'); if (k && k.focus && !cancel) k.focus(); }
function pgStripHTML(p, refresh) {
  const qs = pgQuickSwitchOn(), count = (p.models || []).length;
  const mode = qs ? '' : ' <span class="pg-mode" title="' + esc(PG.modeClassicTip) + '">' + PG.modeClassic + '</span>';
  const open = qs ? '<button type="button" class="copy pg-openqs" title="' + esc(PG.modeQsTip) + '" onclick="pgOpenQuickSwitch()">' + PG.openQs + '</button>' : '';
  return '<div class="pg-strip"><span><b>' + PG.models + '</b> <span class="pg-count">' + count + '</span>' + mode + '</span><span class="pg-btns">' + open + (refresh || '') + '</span></div>';
}
function pgOpenQuickSwitch() { if (typeof showMainTab === 'function') showMainTab('qswitch'); }
function pgFootHTML() { return '<div class="pg-foot">' + (pgQuickSwitchOn() ? PG.footQs : PG.footClassic) + '</div>'; }
function pgLastStep() { return pgQuickSwitchOn() ? PG.stepQs : PG.stepClassic; }
// ---- one action per model row, by mode ----
const PG_COPY_ICON = '<svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="5.5" y="5.5" width="8" height="8" rx="1.5"/><path d="M10.5 5.5V3.5a1.5 1.5 0 0 0-1.5-1.5H3.5A1.5 1.5 0 0 0 2 3.5V9a1.5 1.5 0 0 0 1.5 1.5h2"/></svg>';
function pgAction(p, mid) {
  const id = String(p && p.id || ''), u = umUses(p, mid);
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
  const p = typeof byId === 'function' ? byId(pid) : null, row = p && (p.models || []).find(m => m[0] === mid), label = (row && row[1]) || mid;
  if (typeof qsChooseJobFor === 'function') qsChooseJobFor({ service: pid, model: mid, label: label });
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
"""

JS = JS.replace("__WORDS__", json.dumps(WORDS))
