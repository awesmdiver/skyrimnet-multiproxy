"""Ready voices on the Voice tab, and Settings > Ready voices (2026-12-04), built to design/mockup-skyrimnet-api-voice-features.html, Revision 4, with the final words of
design/gemini-voice-features-words-rev4.md (they win over the mockup). Plain strings spliced into multiproxy.py's page like voice_ui.py. Data: GET /config/voice/ready
(ready_voices_wiring.py), read with the Voice tab's own 2-second refresh. Everything from the server goes through esc().

The card: the counter, the Off / Close by / Nearby / Whole area switch (the Settings page's own segmented control, .st-seg), Ranges, Pinned (always in the same place, editable
in every state), one reserved line for the empty states and the warning (it keeps its height, so nothing moves when it shows or clears), then Around you. The Skyrim mod's
warning (missing or out of date, skyrim_mod_check.py, sent as "mod" with the card's data) takes that line first.

Around you shows everyone (Revision 5): a character whose voice isn't known has a muted dash for the voice, a grey dot and "Voice not heard yet", and **Make voice** (the Fix
this voice window, fix_voice_ui.py's fvOpen with the character's uuid) beside **Pin**; "Your SkyrimNet voice" rows have Pin only. The action column (`rv-act2`) is wide enough for
both buttons on every row, so nothing moves. Someone already pinned has no Pin there (2026-12-04): the button is hidden (`rv-gone`), its space kept.
Pinned's Why says "Companion" or "Following you" for the player's real followers (from the Skyrim mod) and "Pinned by you" for the player's own pins.

**Ranges ⚙** opens a pop-up over the Voice tab (2026-12-07) with the Settings section's own form (`rvSetInner`): the same fields, saving, warnings and reset. The two copies share the
numbers; the pop-up's element ids end in "Pop" so both can be on the page. The pop-up is on the page's body, so the Voice tab's refresh never touches it, and its form is only
drawn again when what it shows has changed and nothing in it is being typed.
"""

CSS = r"""
  /* Ready voices (ready_voices_ui.py) -- rv-* classes; the card shell is the Voice tab's (.vc-c), the switch is Settings' .st-seg, the dots are .op-dot */
  .rv-top { display:flex; align-items:center; gap:10px; flex-wrap:wrap }
  .rv-top .rv-lbl { color:var(--muted); font-size:0.85rem }
  .rv-top .rv-grow { flex:1 }
  .rv-count { color:var(--muted); font-size:0.78rem; font-variant-numeric:tabular-nums; white-space:nowrap }
  .rv-line { height:22px; line-height:22px; margin:6px 0 0; color:var(--muted); font-size:0.85rem; white-space:nowrap; overflow:hidden; text-overflow:ellipsis }
  .rv-line.rv-warn { color:var(--warn-text) }
  .rv-line.rv-modline { display:flex; align-items:center }          /* the Skyrim mod's warning, then its Open button on the same line (the line keeps its 22px) */
  .rv-modline .rv-linetext { min-width:0; overflow:hidden; text-overflow:ellipsis }
  .rv-h { font-size:0.72rem; letter-spacing:0.07em; text-transform:uppercase; color:var(--muted); font-weight:700; margin:12px 0 4px }
  .rv-h span { text-transform:none; letter-spacing:0; font-weight:400 }
  .rv-t { width:100%; border-collapse:collapse; font-size:0.85rem; table-layout:fixed }
  .rv-t th { text-align:left; font-size:0.7rem; letter-spacing:0.06em; text-transform:uppercase; color:var(--muted); font-weight:600; padding:6px 10px; border-bottom:1px solid var(--line) }
  .rv-t td { padding:6px 10px; border-top:1px solid var(--line); white-space:nowrap; overflow:hidden; text-overflow:ellipsis }
  .rv-t tr:first-child td { border-top:0 }
  .rv-t .rv-num { text-align:right; font-variant-numeric:tabular-nums }
  .rv-t .rv-act { width:84px; text-align:right }
  .rv-t .rv-act2 { width:190px; text-align:right }
  .rv-t .rv-act2 button + button { margin-left:6px }
  .rv-t .rv-who { width:26% } .rv-t .rv-why, .rv-t .rv-st { width:20% } .rv-t th.rv-num { width:16% }
  .rv-slug { font-family:ui-monospace,Consolas,monospace; font-size:0.78rem; padding:1px 7px; border-radius:5px; border:1px solid var(--line); color:var(--muted) }
  .rv-t button { padding:2px 10px; font-size:0.78rem }
  .rv-ring { display:inline-block; box-sizing:border-box; width:9px; height:9px; margin-right:8px; vertical-align:0; border-radius:50%; border:2px solid color-mix(in srgb, var(--accent) 30%, transparent); border-top-color:var(--accent); animation:vcSpin 0.8s linear infinite }
  @media (prefers-reduced-motion:reduce) { .rv-ring { animation:none } }
  .rv-pin { display:flex; gap:8px; margin-top:8px }
  .rv-t .rv-gone { visibility:hidden }   /* an already pinned character's Pin: hidden, its space kept so nothing moves */
  .rv-pin input { flex:1; min-width:0 }
  .rv-more { margin-top:8px }
  /* Settings > Ready voices */
  .rv-set table { border-collapse:collapse; font-size:0.86rem; margin:4px 0 0 }
  .rv-set th { text-align:left; font-size:0.7rem; letter-spacing:0.06em; text-transform:uppercase; color:var(--muted); font-weight:600; padding:6px 14px 6px 0 }
  .rv-set td { padding:5px 14px 5px 0 }
  .rv-set input { width:64px }
  .rv-set .rv-def { color:var(--muted) }
  .rv-set .rv-line { margin:6px 0 0 }
  .rv-set button:disabled { opacity:0.45; cursor:default }
  /* the Ranges pop-up: .op-modal + .vc-dialog, the form is Settings' */
  .rv-dialog { width:min(600px, 100%); max-height:92vh; overflow:auto }
  .rv-dialog .rv-set .st-row { max-width:none }
"""

JS = r"""// ---------------- Ready voices (ready_voices_ui.py) ----------------
const RV_W = {
  title: 'Ready voices',
  sub: 'Prepares voices ahead of time so lines start sooner. Pinned voices always stay ready.',
  count: (n, m, k) => n + ' of ' + m + ' loaded · covers ' + k + ' character' + (k === 1 ? '' : 's'),
  around: 'Characters around you:',
  modes: [['off', 'Off'], ['close', 'Close by'], ['nearby', 'Nearby'], ['area', 'Whole area']],
  ranges: 'Ranges ⚙',
  pinned: n => 'Pinned (' + n + ')',
  cols: ['Who', 'Voice', 'Why', 'Lines spoken'],
  why: { companion: 'Companion', following: 'Following you', you: 'Pinned by you' },
  unpin: 'Unpin', pin: 'Pin',
  unpinTip: name => name + " won't be pinned automatically again",
  pinBox: 'Pin a character by name…',
  tooMany: m => '⚠️ This voice keeps ' + m + ' ready. Unpin some so the rest fit.',
  noPins: 'No pinned voices yet. Your companions show up here as you play, or pin someone below.',
  aroundHead: 'Around you',
  aroundCols: ['Who', 'Voice', 'Status'],
  chars: n => n + ' character' + (n === 1 ? '' : 's'),
  status: { ready: 'Ready', getting: 'Getting ready', not_loaded: 'Not loaded', unheard: 'Voice not heard yet', skyrimnet: 'Your SkyrimNet voice' },
  makeVoice: 'Make voice',
  showAll: n => 'Show all ' + n + ' ▾', showFewer: 'Show fewer ▴',
  off: 'Only pinned voices are kept ready.',
  noGame: 'Start Skyrim to ready nearby voices. Pinned voices stay ready.',
  cantSee: "⚠️ Nearby list unavailable · Can't see who's around right now. Pinned and speaking characters still get ready.",
  nobody: 'No characters around you right now.',
  // Settings > Ready voices
  setSub: 'How far each range on the Voice tab reaches.',
  setCols: ['Choice', 'Reaches', 'Default'],
  setDefaults: { close: 'about one room', nearby: 'a hall or a market square', area: 'as far as the game keeps people loaded' },
  setNote: "Past the game's loaded range, higher numbers act like Whole area.",
  orderClose: '⚠️ Invalid distance order · **Close by** has to be shorter than **Nearby**.',
  orderNearby: '⚠️ Invalid distance order · **Nearby** has to be shorter than **Whole area**.',
  number: '⚠️ Distance out of range · Type a whole number of meters, from 1 to 1000.',
  reset: 'Reset defaults', resetTip: 'Already at the defaults',
  popTitle: 'Ranges', close: 'Close',
};
let rvState = null, rvLoading = false, rvAll = false, rvPinText = '', rvErr = '', rvDraft = null, rvSetWarn = '';
async function rvLoad() {
  if (rvLoading) return;
  rvLoading = true;
  try { const r = await fetchWithin('/config/voice/ready'); if (r.ok) rvState = await r.json(); } catch (e) {}
  rvLoading = false;
  rvDraw();
  rvSetDraw();
}
function rvTyping() { const ae = document.activeElement; return !!(ae && ae.id && /^rv(Pin|Rng)/.test(ae.id)); }
// A number being typed in this copy of the ranges form (the other copy is still brought up to date).
function rvTypingIn(el) { const ae = document.activeElement; return !!(ae && ae.id && /^rvRng/.test(ae.id) && (!el.contains || el.contains(ae))); }
function rvDraw() {
  const el = document.getElementById('rvCard');
  if (!el || rvTyping()) return;
  el.outerHTML = rvCardHtml();
}
// The card's place on the Voice tab (voice_ui.py's vcRender): drawn from what was last read, and read again in the background.
function rvCard() { rvLoad(); return rvCardHtml(); }
function rvModeName(m) { const x = RV_W.modes.find(p => p[0] === m); return x ? x[1] : m; }
function rvVoice(v) { return v ? '<span class="rv-slug" title="' + esc(v) + '">' + esc(v) + '</span>' : '<span class="lm-muted">—</span>'; }
function rvStatus(s) {
  if (s === 'ready') return opDot('on') + esc(RV_W.status.ready);
  if (s === 'getting') return '<span class="rv-ring"></span>' + esc(RV_W.status.getting);
  if (s === 'not_loaded') return opDot('idle') + esc(RV_W.status.not_loaded);
  if (s === 'unheard' || s === 'skyrimnet') return opDot('idle') + '<span class="lm-muted">' + esc(RV_W.status[s]) + '</span>';
  return '';
}
function rvCardHtml() {
  const s = rvState;
  if (!s || !s.applies) return '<div id="rvCard"></div>';
  const mode = s.mode || 'nearby';
  let h = '<div class="card vc-c" id="rvCard"><div class="vc-ch"><div><h3 class="vc-ct">' + esc(RV_W.title) + '</h3><div class="vc-csub">' + esc(RV_W.sub) + '</div></div>' +
    '<span class="rv-count">' + esc(RV_W.count(s.inMemory || 0, s.slots || 0, s.covers || 0)) + '</span></div><div class="vc-bd">';
  h += '<div class="rv-top"><span class="rv-lbl">' + esc(RV_W.around) + '</span><div class="st-seg" role="radiogroup" aria-label="' + esc(RV_W.around) + '">' +
    RV_W.modes.map(p => '<button role="radio" aria-checked="' + (mode === p[0]) + '" class="' + (mode === p[0] ? 'on' : '') + '" onclick="rvSetMode(\'' + p[0] + '\')">' + esc(p[1]) + '</button>').join('') +
    '</div><span class="rv-grow"></span><button class="ghost" id="rvRangesBtn" onclick="rvOpenRanges()">' + esc(RV_W.ranges) + '</button></div>';
  // the one reserved line: an empty state or the warning, never both, always the same height
  let line = '', warn = false;
  const around = s.around || [];
  if (s.mod && s.mod.line) { line = s.mod.line; warn = true; }          // the Skyrim mod missing or out of date (skyrim_mod_check.py, the server's words): it explains everything below, so it comes first
  else if (mode === 'off') line = RV_W.off;
  else if (s.sight === 'no_game') line = RV_W.noGame;
  else if (s.sight === 'cant_see') { line = RV_W.cantSee; warn = true; }
  else if (s.sight === 'ok' && !around.length) line = RV_W.nobody;
  const open = s.mod && s.mod.line && typeof mpModOpenBtn === 'function' ? mpModOpenBtn(s.mod) : '';          // the mod's Open button (steps_ui.py): Explorer with the zip, or the release page
  h += warn ? mpWarn(line, { cls: 'rv-line rv-warn' + (open ? ' rv-modline' : ''), after: open })          // a warning: the lead-in, then the details (steps_ui.py mpWarn), Open after it
    : '<div class="rv-line" title="' + esc(line) + '">' + esc(line) + '</div>';
  if (rvErr) h += mpWarn(rvErr, { err: true, attrs: 'style="margin:6px 0 0"' });
  // Pinned: the same place in every state
  const pins = s.pinned || [];
  h += '<div class="rv-h">' + esc(RV_W.pinned(pins.length)) + '</div>';
  if (!pins.length) h += '<div class="rv-line">' + esc(RV_W.noPins) + '</div>';
  else {
    h += '<table class="rv-t"><tr><th class="rv-who">' + esc(RV_W.cols[0]) + '</th><th>' + esc(RV_W.cols[1]) + '</th><th class="rv-why">' + esc(RV_W.cols[2]) + '</th><th class="rv-num">' + esc(RV_W.cols[3]) + '</th><th class="rv-act"></th></tr>';
    for (const p of pins) {
      const tip = (p.why === 'companion' || p.why === 'following') ? ' title="' + esc(RV_W.unpinTip(p.name)) + '"' : '';
      h += '<tr><td class="rv-who" title="' + esc(p.name) + '">' + esc(p.name) + '</td><td>' + rvVoice(p.voice) + '</td><td>' + esc(RV_W.why[p.why] || '') + '</td><td class="rv-num">' + (p.lines || 0) +
        '</td><td class="rv-act"><button class="ghost"' + tip + ' onclick="rvUnpin(\'' + mpJsq(p.name) + '\')">' + esc(RV_W.unpin) + '</button></td></tr>';
    }
    h += '</table>';
  }
  // one reserved line under Pinned, so nothing moves when more are pinned than the voice keeps
  h += s.tooMany ? mpWarn(RV_W.tooMany(s.slots || 0), { cls: 'rv-line rv-warn' }) : '<div class="rv-line"></div>';
  const names = s.names || [];
  h += '<div class="rv-pin"><input type="text" id="rvPinBox" list="rvPinNames" placeholder="' + esc(RV_W.pinBox) + '" value="' + esc(rvPinText) + '" oninput="rvPinText = this.value" onkeydown="if (event.key === \'Enter\') rvPin()" onblur="setTimeout(rvDraw, 200)">' +
    '<datalist id="rvPinNames">' + names.map(n => '<option value="' + esc(n) + '">').join('') + '</datalist><button class="ghost" onclick="rvPin()">' + esc(RV_W.pin) + '</button></div>';
  // Around you (hidden with Off, and while nobody can be shown)
  if (mode !== 'off' && s.sight === 'ok' && around.length) {
    const shown = rvAll ? around : around.slice(0, 4);
    h += '<div class="rv-h">' + esc(RV_W.aroundHead) + ' <span>' + (s.place ? '· ' + esc(s.place) + ' ' : '') + '· ' + esc(RV_W.chars(around.length)) + '</span></div>';
    h += '<table class="rv-t"><tr><th class="rv-who">' + esc(RV_W.aroundCols[0]) + '</th><th>' + esc(RV_W.aroundCols[1]) + '</th><th class="rv-st">' + esc(RV_W.aroundCols[2]) + '</th><th class="rv-act2"></th></tr>' +
      shown.map(a => '<tr><td class="rv-who" title="' + esc(a.name) + '">' + esc(a.name) + '</td><td>' + rvVoice(a.voice) + '</td><td>' + rvStatus(a.status) + '</td><td class="rv-act2">' +
        (a.make ? '<button class="ghost" data-who="' + esc(a.name) + '" data-uuid="' + esc(a.uuid || '') + '" onclick="fvOpen(this.dataset.who, \'\', this.dataset.uuid)">' + esc(RV_W.makeVoice) + '</button>' : '') +
        (a.pinned ? '<button class="ghost rv-gone" tabindex="-1" aria-hidden="true" disabled>' + esc(RV_W.pin) + '</button>'
                  : '<button class="ghost" onclick="rvPinName(\'' + mpJsq(a.name) + '\')">' + esc(RV_W.pin) + '</button>') + '</td></tr>').join('') + '</table>';
    if (around.length > 4) h += '<div class="rv-more"><button class="ghost" onclick="rvAll = !rvAll; rvDraw()">' + esc(rvAll ? RV_W.showFewer : RV_W.showAll(around.length)) + '</button></div>';
  }
  return h + '</div></div>';
}
async function rvAct(path, body) {
  rvErr = '';
  try { rvState = await lmPost(path, body); } catch (e) { rvErr = e.message; }
  rvDraw();
  rvSetDraw();
}
function rvSetMode(m) { if (rvState) rvState.mode = m; rvDraw(); return rvAct('/config/voice/ready/mode', { mode: m }); }
function rvUnpin(name) { return rvAct('/config/voice/ready/unpin', { name: name }); }
function rvPinName(name) { return rvAct('/config/voice/ready/pin', { name: name }); }
function rvPin() {
  const n = (rvPinText || '').trim();
  if (!n) return;
  rvPinText = '';
  const box = document.getElementById('rvPinBox'); if (box && box.blur) box.blur();
  return rvPinName(n);
}
// ---- Settings > Ready voices (settings_ui.py places it; its own refresh, so the Settings page is not drawn again for it) ----
function rvSettingsHtml() { rvLoad(); return '<span id="st-readyvoices"></span><div class="rv-set" id="rvSet">' + rvSetInner() + '</div>'; }
function rvSetDraw() {
  const el = document.getElementById('rvSet'); if (el && !rvTypingIn(el)) el.innerHTML = rvSetInner();
  const pop = document.getElementById('rvSetPop');
  if (!pop || rvTypingIn(pop)) return;
  const h = rvSetInner('Pop');
  if (h !== rvPopDrawn) { pop.innerHTML = h; rvPopDrawn = h; }          // (an unchanged form is left alone, so the focus stays where it is)
}
// ---- the Ranges pop-up on the Voice tab ----
let rvPopDrawn = '';
function rvPopBox() {
  let box = document.getElementById('rvModalBox');
  if (!box) {
    box = document.createElement('div'); box.id = 'rvModalBox'; box.className = 'op-modal'; box.style.display = 'none';
    let outside = false;          // (a drag that starts on a number and ends outside is not a click outside)
    box.addEventListener('mousedown', e => { outside = e.target === box; });
    box.addEventListener('click', e => { if (e.target === box && outside) rvCloseRanges(); });
    document.body.appendChild(box);
  }
  return box;
}
function rvPopOpen() { const box = document.getElementById('rvModalBox'); return !!(box && box.style.display !== 'none'); }
function rvOpenRanges() {
  const box = rvPopBox();
  rvPopDrawn = rvSetInner('Pop');
  box.innerHTML = '<div class="vc-dialog rv-dialog" role="dialog" aria-modal="true" aria-labelledby="rvPopTitle" tabindex="-1" id="rvDialog"><div class="nv-kick">' + esc(RV_W.title) + '</div>' +
    '<h3 id="rvPopTitle">' + esc(RV_W.popTitle) + '</h3><div class="rv-set" id="rvSetPop">' + rvPopDrawn + '</div>' +
    '<div class="vc-ft nv-ft"><button class="ghost" onclick="rvCloseRanges()">' + esc(RV_W.close) + '</button></div></div>';
  box.style.display = 'flex';
  const d = document.getElementById('rvDialog'); if (d && d.focus) d.focus();
  return rvLoad();
}
function rvCloseRanges() {
  if (!rvPopOpen()) return;
  const ae = document.activeElement; if (ae && ae.blur && /^rvRng/.test(ae.id || '')) ae.blur();          // a number just typed is saved, as when leaving the box
  const box = rvPopBox();
  box.style.display = 'none'; box.innerHTML = ''; rvPopDrawn = '';
  const b = document.getElementById('rvRangesBtn'); if (b && b.focus) b.focus();
}
if (document.addEventListener) document.addEventListener('keydown', e => { if (e.key === 'Escape' && rvPopOpen()) rvCloseRanges(); });
function rvRanges() { return rvDraft || (rvState && rvState.ranges) || null; }
function rvOrder(r) {
  const n = k => Number(String(r[k]).trim());
  for (const k of ['close', 'nearby', 'area']) { const v = n(k); if (!Number.isInteger(v) || v < 1 || v > 1000) return 'number'; }
  if (n('close') >= n('nearby')) return 'close';
  if (n('nearby') >= n('area')) return 'nearby';
  return '';
}
function rvWarnText(code) { return code === 'close' ? RV_W.orderClose : code === 'nearby' ? RV_W.orderNearby : code === 'number' ? RV_W.number : ''; }
function rvSetInner(at) {          // `at`: '' in Settings, 'Pop' in the pop-up (their element ids must not clash)
  at = at || '';
  const r = rvRanges(), d = (rvState && rvState.defaults) || { close: 15, nearby: 30, area: 120 };
  if (!r) return '<div class="lm-muted">…</div>';
  const same = ['close', 'nearby', 'area'].every(k => String(r[k]).trim() === String(d[k]));
  let h = '<table><tr>' + RV_W.setCols.map(c => '<th>' + esc(c) + '</th>').join('') + '</tr>';
  for (const k of ['close', 'nearby', 'area']) {
    h += '<tr><td>' + esc(rvModeName(k)) + '</td><td><input type="text" inputmode="numeric" class="st-num" id="rvRng' + at + '_' + k + '" aria-label="' + esc(rvModeName(k)) + '" value="' + esc(String(r[k])) +
      '" oninput="rvTypeRange(\'' + k + '\', this.value)" onchange="rvSaveRanges()" onkeydown="if (event.key === \'Enter\') this.blur()"> m</td><td class="rv-def">' + d[k] + ' m · ' + esc(RV_W.setDefaults[k]) + '</td></tr>';
  }
  h += '</table><div class="rv-line">' + esc(RV_W.setNote) + '</div>' +
    '<div class="rv-line rv-warn" id="rvSetWarn' + at + '">' + mpWarn(rvWarnText(rvSetWarn), { tag: 'span' }) + '</div>' +
    '<div class="st-row" style="justify-content:flex-end;margin-top:4px"><button class="ghost" id="rvReset' + at + '"' + (same ? ' disabled title="' + esc(RV_W.resetTip) + '"' : '') + ' onclick="rvResetRanges()">' + esc(RV_W.reset) + '</button></div>';
  return h;
}
function rvTypeRange(k, v) {
  rvDraft = Object.assign({}, rvRanges() || {}, { [k]: v });
  rvSetWarn = rvOrder(rvDraft);
  for (const id of ['rvSetWarn', 'rvSetWarnPop']) { const w = document.getElementById(id); if (w) w.innerHTML = mpWarn(rvWarnText(rvSetWarn), { tag: 'span' }); }          // (only the line's words change: it keeps its space)
}
async function rvSaveRanges() {
  const r = rvDraft;
  if (!r) return;
  rvSetWarn = rvOrder(r);
  if (rvSetWarn) { rvSetDraw(); return; }             // nothing is saved until the order is right
  try {
    rvState = await lmPost('/config/voice/ready/ranges', { ranges: { close: Number(r.close), nearby: Number(r.nearby), area: Number(r.area) } });
    if (rvDraft === r) rvDraft = null;          // (another number may be half typed by now: that one is kept)
  } catch (e) { rvSetWarn = e.code || 'number'; }
  rvSetDraw();
}
function rvResetRanges() {
  const d = (rvState && rvState.defaults) || { close: 15, nearby: 30, area: 120 };
  rvDraft = Object.assign({}, d);
  rvSetWarn = '';
  return rvSaveRanges();
}
"""
