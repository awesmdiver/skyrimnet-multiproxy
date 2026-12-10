"""Quick Test's "Recent lines": the page's half (2026-12-05; `recent_lines.py` has the memory and the routes). Prefix `qt-rl-` / `qtRl`.

Follows design/mockup-quick-test-last-lines.html Revision 2, with the words of design/gemini-quick-test-last-lines-review.md:
  - the Scenario list gets a group "Recent lines" on top (the speaker's name only; one greyed line when empty) above the ready-made ones ("Ready-made"). The group is
    read again when the list is pointed at, focused or opened, and an open line is never cleared by that;
  - a dialogue line fills Provider and Model with the ones that answered in the game (or today's pick, with a warning), Background with SkyrimNet's whole prompt (collapsed,
    with a fade and "Show full prompt"), Prompt with the player's line and Additional context with the other turns; the reply pane reads FROM THE GAME, with the model, the
    reply, "Play in-game voice" and "What the voice hears" filled from the game's voice request;
  - a Voice only line greys Provider and Model ("Not used for this line"), hides the prompt boxes and says why; the voice side is the same;
  - after Send the pane reads NEW TEST REPLY; picking the line again brings the game's version back;
  - one warning line keeps its space at the bottom of the pane while a recent line is open, so nothing moves when it shows.
Sending never touches the game, and the sound plays from memory (a blob in the page; nothing is saved).

Two lists (2026-12-05, design/mockup-quick-test-redesign-for-review.html): the one Scenario list became **Ready-made** (a plain list: Custom first, then the numbered
ones) and **Recent lines** (its own small drop-down, so each line can show who spoke, the start of the words and how long ago). Both start on `-- Select --`; picking one
sets the other back to `-- Select --`, so only one is in use. Neither picked: the left pane shows one muted line instead of the boxes (multiproxy.py's `qtPickShape`).
"""

CSS = r"""
  /* Quick Test: Recent lines (2026-12-05) -- qt-rl-* classes */
  .qt-rl-fold { position:relative }
  .qt-rl-fold.qt-rl-shut textarea { overflow:hidden; resize:none }
  .qt-rl-fold.qt-rl-shut::after { content:""; position:absolute; left:1px; right:1px; bottom:1px; height:40px; border-radius:0 0 6px 6px; pointer-events:none;
    background:linear-gradient(transparent, var(--bg)) }
  .qt-rl-more { background:none; border:none; padding:0; margin:4px 0 0; color:var(--accent-text, var(--accent)); font-size:0.84rem; cursor:pointer }
  .qt-rl-more:hover, .qt-rl-more:active { background:none; text-decoration:underline }
  .qt-rl-more[hidden], .qt-rl-only[hidden], .qt-rl-warn[hidden], .qt-field[hidden] { display:none !important }
  .qt-rl-only { margin:0 0 14px; color:var(--muted); font-style:italic; font-size:0.9rem }
  .qt-rl-game { display:flex; gap:10px; align-items:center; flex-wrap:wrap; margin-top:8px; min-height:30px }
  .qt-rl-game button { background:transparent; color:var(--text); border:1px solid var(--line); padding:5px 12px }
  .qt-rl-game button:hover { background:transparent; border-color:var(--accent) }
  .qt-rl-none { color:var(--muted); font-size:0.86rem }
  .qt-rl-warn { min-height:3em; margin-top:10px; font-size:0.86rem }          /* two lines kept free while a recent line is open: a warning never moves anything */
  .qt-rl-warn .mp-wl, .qt-rl-warn .mp-wl > .mp-wl-text { white-space:normal; overflow:visible }          /* (the model or voice name it names is the point: it wraps, never cut) */
  /* the two lists (2026-12-05): Recent lines is a small drop-down shaped like the page's lists */
  .qt-rl-pick { position:relative; min-width:0 }
  .qt-rl-sel, .qt-rl-sel:hover { width:100%; display:flex; justify-content:space-between; align-items:center; gap:8px; background:var(--bg); color:var(--text); border:1px solid var(--line);
    border-radius:6px; padding:8px 10px; font-family:system-ui,sans-serif; font-size:0.86rem; text-align:left; cursor:pointer }
  .qt-rl-sel:focus-visible, .qt-rl-sel[aria-expanded="true"] { outline:none; border-color:var(--accent) }
  .qt-rl-sel > span:first-child { min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap }
  .qt-rl-sel.qt-rl-dim > span:first-child { color:var(--muted) }
  .qt-rl-arrow { color:var(--muted); flex:0 0 auto }
  .qt-rl-dd { position:absolute; left:0; right:0; top:calc(100% + 4px); z-index:40; background:var(--bg); border:1px solid var(--line); border-radius:8px; overflow:hidden auto;
    max-height:420px; box-shadow:0 8px 24px rgba(0, 0, 0, 0.35); scrollbar-width:thin; scrollbar-color:var(--line) transparent }
  .qt-rl-dd[hidden] { display:none }
  .qt-rl-dd:focus { outline:none }
  .qt-rl-it { display:grid; grid-template-columns:auto minmax(0, 1fr) auto; gap:10px; align-items:baseline; padding:7px 12px; font-size:0.86rem; cursor:pointer }
  .qt-rl-it b { font-weight:600; white-space:nowrap }
  .qt-rl-it .qt-rl-vo { color:var(--muted); font-weight:400 }
  .qt-rl-it .qt-rl-w { color:var(--soft); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; min-width:0 }
  .qt-rl-it .qt-rl-ago { color:var(--muted); font-size:0.8rem; white-space:nowrap }
  .qt-rl-it.on, .qt-rl-it:hover { background:color-mix(in srgb, var(--accent) 22%, transparent) }
  .qt-rl-it.qt-rl-empty { display:block; color:var(--muted); font-style:italic; cursor:default; background:none }
  /* neither list picked: one muted line where the boxes go (the boxes, the voice and Send step aside) */
  .qt-pick-first { min-height:120px; background:var(--bg); border:1px solid var(--line); border-radius:7px; padding:10px 13px; color:var(--muted); font-size:0.9rem }
  .qt-pick-first[hidden] { display:none }
  .qc-pane.qt-none > :not(#qtPickFirst) { display:none !important }
  /* the boxes get room (2026-12-05): Background, Prompt, Additional context and the Reply */
  #sysPrompt { min-height:150px } #userMsg { min-height:120px } #extraContext { min-height:96px }
  .qt-rl-fold.qt-rl-shut textarea#sysPrompt { height:150px !important }
  .qt-rl-fold.qt-rl-shut textarea#userMsg { height:120px !important }
  .qt-rl-fold.qt-rl-shut textarea#extraContext { height:96px !important }
  #qtEmpty { min-height:150px }
  #qtTranscript:not(:empty) { min-height:150px; max-height:calc(1.55em * 30); overflow-y:auto }
"""

JS = r"""
// ---------------- Quick Test: Recent lines (recent_lines.py) ----------------
// Gemini's words (2026-12-05, design/gemini-quick-test-last-lines-review.md); the warnings are "Lead-in · details" (steps_ui.py's warning line)
const QT_RL_GROUP = 'Recent lines', QT_RL_READY = 'Ready-made';
const QT_RL_EMPTY = 'No lines yet — play in Skyrim, then check back';
const QT_RL_HINT = "Sent by SkyrimNet — test changes here won't touch your game.";
const QT_RL_VOICE_ONLY = "Voice only — SkyrimNet didn't send the prompt through MultiProxy, so only the voice can be tested here.";
const QT_RL_NO_AUDIO = "No in-game audio — SkyrimNet didn't send this voice through MultiProxy.";
const QT_RL_NOT_USED = 'Not used for this line';
const QT_RL_MODEL_GONE = "Original model unavailable · `{was}` isn't set up anymore — using `{now}` instead.";
const QT_RL_VOICE_GONE = "Original voice unavailable · `{voice}` isn't set up anymore — pick another voice to test changes.";
const QT_RL_NO_ENGINE = 'No voice engine set up · Set up a voice engine in MultiProxy to hear changes here.';
const QT_RL_BG = "Background (SkyrimNet's full prompt)";
const QT_RL_FROM = 'FROM THE GAME', QT_RL_NEW = 'NEW TEST REPLY';
const QT_RL_SELECT = '-- Select --', QT_RL_VO = '(voice only)';
const QT_RL_JUST_NOW = 'just now', QT_RL_MIN_AGO = '{n} min ago', QT_RL_H_AGO = '{n} h ago';

let qtRl = { lines: [], line: null, fresh: false, asking: null, saved: null, audio: null, warn: '', open: false, idx: 0 };

function qtRlKey(line) { return 'recent:' + line.id; }
function qtRlFind(value) { const id = String(value || '').replace(/^recent:/, ''); return qtRl.lines.find(l => l.id === id) || (qtRl.line && qtRl.line.id === id ? qtRl.line : null); }

// The two lists. Ready-made: -- Select --, then Custom and the numbered ones (built once). Recent lines: the newest first, each one who spoke, the start of the words and how
// long ago (redrawn when something changed; the open line stays listed until another is picked: the list never takes it away).
function qtRlAgo(sec) {
  const s = Math.max(0, Number(sec) || 0);
  if (s < 60) return QT_RL_JUST_NOW;
  const m = Math.floor(s / 60);
  return m < 60 ? QT_RL_MIN_AGO.replace('{n}', m) : QT_RL_H_AGO.replace('{n}', Math.floor(m / 60));
}
function qtRlWords(l) {
  const raw = String((l.kind === 'voice' ? l.words : (l.reply || l.words)) || '');
  const shown = typeof qtShownText === 'function' ? qtShownText(raw) : raw;
  return shown.replace(/\s+/g, ' ').trim().slice(0, 200);
}
function qtRlShown() {
  const shown = qtRl.lines.slice();
  if (qtRl.line && !shown.some(l => l.id === qtRl.line.id)) shown.push(qtRl.line);
  return shown;
}
function qtRlFill() {
  const sel = $('testScenario');
  if (!sel) return;
  if (sel.dataset.sig !== String(SCENARIO_ORDER.length)) {
    sel.dataset.sig = String(SCENARIO_ORDER.length);
    const was = sel.value, none = qtEl('option', '', QT_RL_SELECT);
    none.value = '';
    sel.replaceChildren(none, ...SCENARIO_ORDER.map(key => { const o = qtEl('option', '', SCENARIOS[key].label); o.value = key; return o; }));
    sel.value = was || '';
  }
  qtRlDrawList();
}
function qtRlDrawButton() {
  const btn = $('qtRecentBtn'), text = $('qtRecentText');
  if (!btn || !text) return;
  text.textContent = qtRl.line ? qtRl.line.who + (qtRl.line.kind === 'voice' ? ' ' + QT_RL_VO : '') : QT_RL_SELECT;
  btn.classList.toggle('qt-rl-dim', !qtRl.line);
  btn.setAttribute('aria-expanded', qtRl.open ? 'true' : 'false');
}
function qtRlDrawList() {
  qtRlDrawButton();
  const host = $('qtRecentList');
  if (!host) return;
  host.hidden = !qtRl.open;
  const shown = qtRlShown();
  const sig = JSON.stringify(shown.map(l => [l.id, l.who, l.kind, qtRlAgo(l.age), qtRlWords(l)])) + '|' + qtRl.idx + '|' + (qtRl.line ? qtRl.line.id : '');
  if (host.dataset.sig === sig) return;
  host.dataset.sig = sig;
  if (!shown.length) {
    const e = qtEl('div', 'qt-rl-it qt-rl-empty', QT_RL_EMPTY);
    e.setAttribute('role', 'option'); e.setAttribute('aria-disabled', 'true');
    host.replaceChildren(e);
    host.removeAttribute('aria-activedescendant');
    return;
  }
  host.replaceChildren(...shown.map((l, i) => {
    const it = qtEl('div', 'qt-rl-it' + (i === qtRl.idx ? ' on' : ''));
    it.id = 'qtRlIt-' + i;
    it.setAttribute('role', 'option');
    it.setAttribute('aria-selected', qtRl.line && qtRl.line.id === l.id ? 'true' : 'false');
    const who = qtEl('b', '', l.who);
    if (l.kind === 'voice') who.append(' ', qtEl('span', 'qt-rl-vo', QT_RL_VO));
    const words = qtEl('span', 'qt-rl-w', qtRlWords(l));
    words.title = qtRlWords(l);
    it.append(who, words, qtEl('span', 'qt-rl-ago', qtRlAgo(l.age)));
    it.addEventListener('mousedown', e => e.preventDefault());          // (the list keeps the focus: the click picks)
    it.addEventListener('click', () => qtRlPick(l.id));
    return it;
  }));
  host.setAttribute('aria-activedescendant', 'qtRlIt-' + qtRl.idx);
}
function qtRlToggle(open) {
  qtRl.open = open === undefined ? !qtRl.open : !!open;
  if (qtRl.open) {
    const i = qtRl.line ? qtRlShown().findIndex(l => l.id === qtRl.line.id) : 0;
    qtRl.idx = Math.max(0, i);
    qtRlRefresh();
  }
  qtRlDrawList();
  if (qtRl.open && $('qtRecentList')) $('qtRecentList').focus();
}
// The keys: Down, Enter or Space open it; in the list, Up and Down move, Enter picks, Escape closes (back on the button), Tab closes.
function qtRlKeyDown(e) {
  const shown = qtRlShown();
  if (!qtRl.open) {
    if (['ArrowDown', 'Enter', ' '].includes(e.key)) { e.preventDefault(); qtRlToggle(true); }
    return;
  }
  if (e.key === 'Escape') { e.preventDefault(); qtRlToggle(false); $('qtRecentBtn').focus(); }
  else if (e.key === 'Tab') qtRlToggle(false);
  else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault();
    if (shown.length) { qtRl.idx = (qtRl.idx + (e.key === 'ArrowDown' ? 1 : shown.length - 1)) % shown.length; qtRlDrawList(); }
  } else if (e.key === 'Enter' || e.key === ' ') {
    e.preventDefault();
    if (shown[qtRl.idx]) qtRlPick(shown[qtRl.idx].id);
  }
}
// A recent line picked: Ready-made goes back to -- Select --. Picking the open line again (after Send) brings the game's version back.
function qtRlPick(id) {
  const line = qtRlFind(id);
  qtRl.open = false;
  if (!line) { qtRlDrawList(); return; }
  $('testScenario').value = '';
  qtRlOpen(line);
  qtRlDrawList();
  if ($('qtRecentBtn')) $('qtRecentBtn').focus();
}
async function qtRlRefresh() {
  if (!qtRl.asking) qtRl.asking = (async () => {
    try {
      const r = await fetch('/quicktest/recent', { cache: 'no-store' });
      if (r.ok) { qtRl.lines = (await r.json()).lines || []; qtRlFill(); }
    } catch (e) {}
    qtRl.asking = null;
  })();
  return qtRl.asking;
}
// A ready-made scenario picked (or -- Select --): Recent lines goes back to -- Select --.
function qtScenarioChanged() {
  qtRlLeave();
  qtRlDrawList();
  applyScenario();
  qtResetReply();
}

// ---- opening a line ----
function qtRlModelName(p, mid) { const m = p && (p.models || []).find(x => x[0] === mid); return m ? m[1] : mid; }
function qtRlProviderOf(mid) {
  if (!mid) return null;
  return PROVIDERS.filter(chatUsable).find(p => chatModels(p).some(m => m[0] === mid)) || null;
}
function qtRlRestore() {          // what the left side was before a recent line was opened (Provider, Model and the boxes)
  const s = qtRl.saved;
  if (!s) return;
  qtRl.saved = null;
  if (s.voiceOnly) { fillTestProviders(); if (s.provider) $('testProvider').value = s.provider; fillTestModels(s.model); }
  $('testProvider').disabled = !PROVIDERS.some(chatUsable);
  $('testModel').disabled = !$('testModel').options.length;
  $('extraContext').value = s.extra;
}
function qtRlLeave() {
  if (!qtRl.line) return;
  qtRlStopAudio();
  qtRl.line = null; qtRl.fresh = false; qtRl.warn = '';
  qtRlRestore();          // (after the line is let go: Provider and Model can be filled again)
  qtRlShape(false, false);
  $('qtHead').textContent = 'Reply';
  qtRlDrawWarn();
  qtRlDrawButton();
}
// The left side's shape: a recent line (the Background label and fold) and a Voice only line (no prompt boxes, no Send).
function qtRlShape(recent, voiceOnly) {
  $('sysLabel').textContent = recent ? QT_RL_BG : 'Background';
  for (const id of ['qtSysField', 'qtUserField', 'qtExtraField']) $(id).hidden = voiceOnly;
  $('qtRlOnly').hidden = !voiceOnly;
  $('testBtn').disabled = voiceOnly || $('testProvider').disabled;
  qtRlFold(recent);
}
// Background, Prompt and Additional context each fold the same way (2026-12-05, the director: "treat all three the same as background").
// Additional context sits in a closed fold, so it is measured again when it is opened (`only`: just that one).
const QT_RL_FOLDS = { sys: ['sysFold', 'sysPrompt', 'sysMore'], user: ['userFold', 'userMsg', 'userMore'], extra: ['extraFold', 'extraContext', 'extraMore'] };
function qtRlFold(shut, only) {
  for (const k in QT_RL_FOLDS) {
    if (only && k !== only) continue;
    const [f, b, m] = QT_RL_FOLDS[k], fold = $(f), box = $(b), more = $(m);
    if (!fold || !box || !more) continue;
    box.style.height = '';
    fold.classList.remove('qt-rl-shut');
    more.hidden = true;
    if (!shut) continue;
    const tall = box.scrollHeight > (parseFloat(getComputedStyle(box).minHeight) || 150) + 10;          // (each box folds at its own height)
    fold.classList.toggle('qt-rl-shut', tall);
    more.hidden = !tall;
    more.textContent = 'Show full prompt';
  }
}
function qtRlMore(which) {
  const [f, b, m] = QT_RL_FOLDS[which || 'sys'], fold = $(f), box = $(b), more = $(m);
  const open = fold.classList.contains('qt-rl-shut');
  fold.classList.toggle('qt-rl-shut', !open);
  const line = parseFloat(getComputedStyle(box).lineHeight) || 20;
  box.style.height = open ? Math.min(box.scrollHeight + 4, Math.round(line * 30)) + 'px' : '';          // (about 30 lines, then it scrolls inside the box)
  more.textContent = open ? 'Show less' : 'Show full prompt';
}

async function qtRlOpen(line) {
  qtRlStopAudio();
  qtRl.line = line; qtRl.fresh = false; qtRl.warn = '';
  if (!qtRl.saved) qtRl.saved = { provider: $('testProvider').value, model: $('testModel').value, extra: $('extraContext').value, voiceOnly: false };
  const voiceOnly = line.kind === 'voice';
  if (voiceOnly) {
    qtRl.saved.voiceOnly = true;
    for (const id of ['testProvider', 'testModel']) { const o = qtEl('option', '', QT_RL_NOT_USED); o.value = ''; $(id).replaceChildren(o); $(id).disabled = true; }
    $('customModel').hidden = true;
  } else {
    if (qtRl.saved.voiceOnly) { qtRl.saved.voiceOnly = false; fillTestProviders(); if (qtRl.saved.provider) $('testProvider').value = qtRl.saved.provider; fillTestModels(qtRl.saved.model); }
    const p = qtRlProviderOf(line.model);
    if (p) { $('testProvider').value = p.id; fillTestModels(line.model); }
    else {
      const now = $('testModel').selectedOptions[0];
      qtRl.warn = QT_RL_MODEL_GONE.replace('{was}', line.model || line.provider || 'unknown').replace('{now}', now ? now.textContent : 'none');
    }
    $('sysPrompt').value = line.background;
    $('userMsg').value = line.prompt;
    $('extraContext').value = line.context;
  }
  qsPurpose('provider', QT_RL_HINT);
  if (typeof qtPickShape === 'function') qtPickShape();
  qtRlShape(true, voiceOnly);
  qtRlShowGame(line);
  // The voice: on, set to the voice the game used (when this engine has it).
  const o = await qtVoiceRefresh();
  if (qtRl.line !== line) return;
  if (o.setUp) {
    if (!qtWantsSpeech()) qtSetMode(true);
    const list = (o.voicesLoading && !(o.voices || []).length) ? ((await qtVoiceList()).voices || []) : (o.voices || []);
    if (qtRl.line !== line) return;
    const hit = list.find(v => String(v.id).toLowerCase() === String(line.voice || '').toLowerCase());
    if (hit && $('qtVoiceSel')) $('qtVoiceSel').value = hit.id;
    else if (line.voice && !qtRl.warn) qtRl.warn = QT_RL_VOICE_GONE.replace('{voice}', line.voice);
  } else if (!qtRl.warn) qtRl.warn = QT_RL_NO_ENGINE;
  qtRlShowGame(line);          // (again, now the voice is known: the voice box shows or stays hidden)
}

// ---- the reply pane: FROM THE GAME ----
function qtRlPill() { if (!qtRl.line) return ''; const p = byId($('testProvider').value); return qtRl.line.kind === 'voice' ? '' : qtRl.fresh ? qtRlModelName(p, qtModelId) : (qtRlModelName(qtRlProviderOf(qtRl.line.model), qtRl.line.model) || ''); }
function qtRlShowGame(line) {
  qtClearChat();
  $('qtEmpty').hidden = true;
  $('qtHead').textContent = QT_RL_FROM;
  qtSetTags(qtRlPill(), '');
  const text = line.kind === 'voice' ? line.words : line.reply;
  const div = qtAddTurn('assistant', qtVoiceOpts.setUp ? qtShownText(text) : text);
  div.querySelector('.who').textContent = line.who;
  const game = qtEl('div', 'qt-rl-game');
  if (line.sounds) game.append(qtButton('', '▶ Play in-game voice', () => qtRlPlay(line, game.firstChild)));
  else game.append(qtEl('span', 'qt-rl-none', QT_RL_NO_AUDIO));
  div.appendChild(game);
  if (qtVoiceOpts.setUp) {          // the voice box, filled from the game's voice request (or the reply, when the voice didn't come through MultiProxy)
    const host = qtEl('div', 'qt-say');
    const v = { reply: line.words || line.reply, host: host, state: 'ready', times: null, url: '', urls: [], warn: '', note: '', canStart: false, ask: { text: line.words || line.reply }, hears: null, open: false, from: 0,
                who: line.who || '' };          // (folded like any reply, 2026-12-05; the name keeps that person's emotion strength: quicktest_voice_ui.py)
    v.top = qtEl('div'); v.fold = qtEl('div');
    host.append(v.top, v.fold);
    div.appendChild(host);
    qtSpoken.push(v);
    qtLoadHears(v);
  }
  qtRlDrawWarn();
}
// The pane's one warning line (its space always kept): a Recent line's own warning, else Quick Test's note (qtNote: the picked model stopped).
let qtPickNote = '';
const QT_MODEL_STOPPED = "Model stopped · `{was}` isn't running anymore — using `{now}` instead.";
const QT_MODEL_STOPPED_NONE = "Model stopped · `{was}` isn't running anymore, and no other model is ready.";
function qtNote(text) { qtPickNote = text || ''; qtRlDrawWarn(); }
function qtRlDrawWarn() {
  const host = $('qtRlWarn');
  if (!host) return;
  const text = (qtRl.line && qtRl.warn) || qtPickNote;
  host.replaceChildren(...(text ? [mpWarnEl(text, { tag: 'span' })] : []));
}
// Send from a recent line: a new test reply (the in-game voice goes with the cleared pane).
function qtRlSent() {
  if (!qtRl.line) return;
  qtRlStopAudio();
  qtRl.fresh = true;
  $('qtHead').textContent = QT_RL_NEW;
}

// ---- Play in-game voice: the game's own sound, from memory, piece after piece ----
function qtRlStopAudio() {
  const a = qtRl.audio;
  qtRl.audio = null;
  if (!a) return;
  a.stopped = true;
  if (a.el) { a.el.onended = null; a.el.pause(); }
  if (a.url) URL.revokeObjectURL(a.url);
  if (a.btn) a.btn.textContent = '▶ Play in-game voice';
}
async function qtRlPlay(line, btn) {
  if (qtRl.audio) { const same = qtRl.audio.btn === btn; qtRlStopAudio(); if (same) return; }
  qtStopSpeaking();
  const me = { btn: btn, el: null, url: '', stopped: false };
  qtRl.audio = me;
  btn.textContent = '■ Stop';
  for (let n = 0; n < line.sounds && !me.stopped; n++) {
    try {
      const r = await fetch('/quicktest/recent/audio?id=' + encodeURIComponent(line.id) + '&n=' + n, { cache: 'no-store' });
      if (!r.ok || me.stopped) break;
      me.url = URL.createObjectURL(await r.blob());
      if (me.stopped) break;
      me.el = new Audio(me.url);
      await new Promise(done => { me.el.onended = done; me.el.onerror = done; me.el.play().catch(done); });
      URL.revokeObjectURL(me.url); me.url = '';
    } catch (e) { break; }
  }
  if (qtRl.audio === me) qtRlStopAudio();
}

// ---- Give <NPC> this voice: the existing Fix this voice, with the voice picked here ----
function qtRlGiveButtons() {
  const line = qtRl.line;
  if (!line || !line.canFix || typeof fvOpen !== 'function') return [];
  return [qtButton('qt-quiet', 'Give ' + line.who + ' this voice', () => qtRlGive(line))];
}
async function qtRlGive(line) {
  const voice = qtVoiceFor('');
  await fvOpen(line.who, line.voice);
  if (!fv || fv.who !== line.who) return;
  fv.tab = 'clips';
  await fvLoadClips();
  if (fv && fv.who === line.who && voice) { fv.pick = { kind: 'clip', id: voice }; fvDraw(); }
}

(function qtRlStart() {
  const btn = $('qtRecentBtn');
  if (!btn) return;
  btn.addEventListener('pointerenter', () => qtRlRefresh());
  btn.addEventListener('focus', () => qtRlRefresh());
  document.addEventListener('mousedown', e => { if (qtRl.open && !(e.target && e.target.closest && e.target.closest('.qt-rl-pick'))) qtRlToggle(false); });          // (a click anywhere else closes it)
  const list = $('qtRecentList');
  if (list) list.addEventListener('blur', () => setTimeout(() => { if (qtRl.open && document.activeElement !== list && document.activeElement !== btn) qtRlToggle(false); }, 0));
  qtRlFill();
  qtRlRefresh();
})();
"""
