"""The page half of Quick Test's "Show and speak" (design/mockup-quick-test-speaks.html revision 4; words: design/mockup-quick-test-speaks-words.html). The server half is
`quicktest_voice.py`. Spliced into multiproxy.py's page next to `quicktest_ui.py`'s chat. Everything a person, a provider or a device typed goes in with textContent.

The card is as before until a voice is set up. With the switch on "Show and speak", each reply gets its own player bar, a closed "What the voice hears" line and its own
saved sound ("Play again" replays what was heard, without making it again). One line plays at a time: a newer one, a new test or Stop ends the older one. The times are
measured here, from Send's click on the sound: "First sound" when the first piece really started playing, "Whole reply ready" when the last piece had arrived.

A reply is spoken the way the game sends it (2026-12-02): cut into short lines (the server's `reply_pieces`), one request per piece, the next asked for while the one before
plays, so the first words come fast and a long reply never meets the per-line time limit. A scenario with two or more `speakers` (multiproxy.py's SCENARIOS) gets one
picker per speaker; its reply is first split by "Name:" at the start of a line, and each speaker's turn is then cut into pieces spoken in that speaker's voice.
"""

PANE_HTML = """<div class="qt-voicebox" id="qtVoiceBox" hidden>
          <div class="qt-vhead"><span class="qt-label" id="qtVoiceUsing">Voices</span><button type="button" class="key-ico qt-vgo" title="Open Voice tab" aria-label="Open Voice tab" onclick="showMainTab('voice')">→</button></div>
          <div class="qt-vrow">
            <div class="qt-vpicks" id="qtVoicePicks"><div class="qt-vpick"><label class="qt-label" for="qtVoiceSel">Voice</label><select id="qtVoiceSel" onchange="qtVoicePicked(this)"></select></div></div>
          </div>
          <div class="qt-vnote" id="qtVoiceNote" hidden></div>
        </div>
        <div class="qc-actions qt-send" id="qtSendRow">
          <div class="qt-seg" id="qtSeg" role="group" aria-label="Show reply only, or show and speak" hidden><button type="button" id="qtModeShow" aria-pressed="true" onclick="qtSetMode(false)">Show only</button><button type="button" id="qtModeSpeak" aria-pressed="false" onclick="qtSetMode(true)">Show and speak</button></div>
          <button onclick="sendQuickTest()" id="testBtn">Send</button>
        </div>"""

CSS = r"""
  /* Quick Test: show and speak (2026-11-28) -- more qt-* classes */
  .qt-send.voiced { margin-top:auto; padding-top:10px; border-top:1px solid var(--line); justify-content:space-between }
  .qt-voicebox { margin-top:4px; padding-top:10px;          /* right under the boxes; the spare room sits above Send (director, 2026-12-05) */ border-top:1px solid var(--line) }
  .qt-voicebox + .qt-send.voiced { margin-top:0 }
  .qt-voicebox[hidden], .qt-seg[hidden], .qt-vnote[hidden], .qt-say [hidden] { display:none !important }
  .qt-vhead { display:flex; justify-content:space-between; align-items:center; gap:10px; margin:0 0 6px }
  .qt-vhead .qt-label { margin:0 }
  .qt-vgo { font-size:1rem; line-height:1 }
  .qt-vrow { display:flex; gap:12px; flex-wrap:wrap; align-items:flex-end }
  .qt-vpicks { display:contents }
  .qt-vpick { flex:0 1 250px; min-width:180px }
  .qt-vrow select { width:100%; font-family:system-ui,sans-serif }
  .qt-vhost { display:flex; gap:10px; flex-wrap:wrap; align-items:center; color:var(--muted); font-size:0.84rem; padding-bottom:5px }
  .qt-vhost b { color:var(--text) }
  .qt-vnote { color:var(--muted); font-size:0.84rem; margin-top:8px }
  .qt-chip { background:transparent; color:var(--text); border:1px solid var(--line); border-radius:999px; padding:3px 11px; font-size:0.78rem }
  .qt-chip:hover, .qt-chip:active { background:transparent; border-color:var(--accent) }
  .qt-seg { display:inline-flex; gap:2px; border:1px solid var(--line); border-radius:8px; padding:2px; background:var(--bg) }
  .qt-seg button { background:transparent; color:var(--text); border:0; padding:6px 12px }
  .qt-seg button:hover { background:transparent; color:var(--accent-text) }
  .qt-seg button[aria-pressed="true"], .qt-seg button[aria-pressed="true"]:hover { background:var(--accent); color:var(--on-accent) }
  .qt-say { margin-top:8px }
  .qt-warn-line { margin-top:8px; font-size:0.86rem }
  .qt-warn { display:grid; grid-template-columns:22px minmax(0,1fr); color:var(--warn-text, var(--warn)); font-size:0.86rem; margin-top:8px }
  .qt-bar { display:flex; justify-content:space-between; gap:12px; flex-wrap:wrap; align-items:center; margin-top:8px; padding:7px 10px; border-radius:8px; background:var(--panel); border:1px solid var(--line); font-variant-numeric:tabular-nums }
  .qt-barl { display:flex; gap:10px; align-items:center; flex-wrap:wrap; font-size:0.86rem; min-height:30px }          /* as tall as its buttons in every state: "Preparing voice..." turning into "Play again" never moves the card (principle 19) */
  .qt-bart { color:var(--muted); font-size:0.8rem }
  .qt-waited { color:var(--muted); font-variant-numeric:tabular-nums }
  .qt-waitw { min-width:16em }          /* Speak changes while a voice starts: as wide as its longest words, so it keeps one size through all three */
  .qt-bart b { color:var(--text) }
  .qt-bar button.qt-quiet, .qt-editrow button.qt-quiet { background:transparent; color:var(--text); border:1px solid var(--line); padding:5px 12px }
  .qt-bar button.qt-quiet:hover, .qt-editrow button.qt-quiet:hover { background:transparent; border-color:var(--accent) }
  .qt-bar button.qt-stop { background:color-mix(in srgb, var(--err) 10%, transparent); color:var(--err-text, var(--err)); border:1px solid color-mix(in srgb, var(--err) 55%, transparent); padding:5px 12px }
  .qt-bar button.qt-stop:hover { background:color-mix(in srgb, var(--err) 18%, transparent) }
  .qt-bar button.qt-chip { border:1px solid var(--line); padding:3px 11px }
  .qt-led { display:inline-block; width:9px; height:9px; border-radius:50%; background:var(--ok); margin-right:6px }
  .qt-spin { display:inline-block; width:16px; height:16px; box-sizing:border-box; border-radius:50%; border:2px solid var(--line); border-top-color:var(--accent); animation:qtSpin .8s linear infinite }
  @keyframes qtSpin { to { transform:rotate(360deg) } }
  @media (prefers-reduced-motion: reduce) { .qt-spin { animation-duration:2.4s } }
  .qt-sum { display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin-top:8px; background:transparent; border:0; padding:2px 0; color:var(--muted); font-size:0.84rem; text-align:left }
  .qt-sum:hover, .qt-sum:active { background:transparent; color:var(--text) }
  .qt-mtag { border:1px solid var(--line); border-radius:999px; padding:1px 9px; font-size:0.76rem; color:var(--soft); background:var(--panel) }
  .qt-edit { margin-top:8px; padding:10px 12px; border-radius:8px; background:var(--panel); border:1px solid var(--line) }
  .qt-edit textarea, .qt-edit input { width:100%; box-sizing:border-box; font-size:0.82rem }
  .qt-edit label { color:var(--muted); font-size:0.78rem; display:block; margin:8px 0 4px }
  .qt-edit label:first-child { margin-top:0 }
  .qt-editrow { display:flex; gap:8px; flex-wrap:wrap; margin-top:10px }
  /* What the voice hears, opened (2026-12-05, design/mockup-quick-test-redesign-for-review.html): one quiet box, a block per speaker, the moods table, the row */
  .qt-edit.qt-hears { display:flex; flex-direction:column; gap:12px; border-radius:10px; background:color-mix(in srgb, var(--panel) 55%, transparent) }
  .qt-edit.qt-hears[hidden] { display:none }
  .qt-spk { border:1px solid var(--line); border-radius:9px; padding:12px; display:flex; flex-direction:column; gap:8px; background:color-mix(in srgb, var(--bg) 40%, transparent) }
  .qt-spk label { margin:0 }
  .qt-spkh { display:flex; justify-content:space-between; align-items:center; gap:10px; font-weight:600; color:var(--text); min-width:0 }
  .qt-spkh .qt-nb { font-weight:400; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; min-width:0 }
  .qt-nb { color:var(--muted); font-size:0.82rem }
  .qt-edit .qt-mono { font-family:Consolas, monospace }
  .qt-presets { display:flex; gap:6px; flex-wrap:wrap }
  .qt-edit button.qt-pre, .qt-edit button.qt-pre:hover { background:var(--panel); color:var(--soft); border:1px solid var(--line); border-radius:999px; padding:3px 12px; font-size:0.8rem }
  .qt-edit button.qt-pre.on { border-color:var(--accent); color:var(--text) }
  /* Pick moods by ticking them in the list; the pills only show what is picked. One colour, two looks: speaker 1 solid, speaker 2 an outline (both the theme accent). */
  .qt-extra { display:contents }
  .qt-edit button.qt-pre.on.qt-s1, .qt-edit button.qt-pre.on.qt-s1:hover { background:var(--accent); border-color:var(--accent); color:var(--on-accent) }
  .qt-edit button.qt-pre.on.qt-s2, .qt-edit button.qt-pre.on.qt-s2:hover { background:transparent; border-color:var(--accent); color:var(--accent-text, var(--accent)) }
  .qt-num { display:inline-block; box-sizing:border-box; min-width:1.5em; padding:0 6px; margin-right:8px; border:1px solid var(--accent); border-radius:999px; text-align:center; font-size:0.78rem; font-weight:700; line-height:1.4 }
  .qt-num.qt-s1 { background:var(--accent); color:var(--on-accent) }
  .qt-num.qt-s2 { background:transparent; color:var(--accent-text, var(--accent)) }
  .qt-edit button.qt-tk, .qt-edit button.qt-tk:hover { display:inline-block; box-sizing:border-box; width:18px; height:18px; padding:0; margin:0 4px 0 0; border:1px solid var(--line); border-radius:4px; background:var(--bg); color:var(--soft);
                                                       font-size:0.78rem; line-height:16px; text-align:center; vertical-align:middle }
  .qt-edit button.qt-tk.on.qt-s1, .qt-edit button.qt-tk.on.qt-s1:hover { background:var(--accent); border-color:var(--accent); color:var(--on-accent) }
  .qt-edit button.qt-tk.on.qt-s2, .qt-edit button.qt-tk.on.qt-s2:hover { background:transparent; border-color:var(--accent); color:var(--accent-text, var(--accent)) }
  .qt-mt th { font-size:0.78rem; font-weight:700; color:var(--muted); text-align:left; padding:4px 8px; position:sticky; top:0; background:var(--panel) }
  .qt-mt th.qt-mck { text-align:center }
  .qt-mt th.qt-s1, .qt-mt th.qt-s2 { color:var(--accent-text, var(--accent)) }
  .qt-slide { display:flex; align-items:center; gap:10px; font-size:0.84rem; color:var(--soft) }
  .qt-slide input[type=range] { flex:1 1 auto; max-width:260px; width:auto; accent-color:var(--accent); padding:0; border:0; background:transparent }
  .qt-slab { min-width:120px } .qt-val { min-width:1.5em; text-align:right; color:var(--text); font-weight:600 }
  .qt-sline { min-height:1.4em }
  .qt-edit button.qt-link, .qt-edit button.qt-link:hover { background:none; border:0; padding:0; color:var(--accent-text, var(--accent)); font-size:inherit; cursor:pointer }
  .qt-edit button.qt-link:hover { text-decoration:underline }
  .qt-edit button.qt-link[hidden], .qt-def[hidden] { display:none }
  .qt-moodhd { display:flex; justify-content:space-between; align-items:baseline; margin:0 0 4px }
  .qt-moodhd .qt-label { color:var(--muted); font-size:0.78rem }
  .qt-mtw { max-height:20rem; overflow-y:auto }
  .qt-mt td.qt-mck, .qt-mt th.qt-mck { white-space:nowrap; padding-right:0; width:1% }
  .qt-mt { width:100%; border-collapse:collapse; font-size:0.86rem }
  .qt-mt td { padding:6px 8px; border-bottom:1px solid var(--line); vertical-align:middle }
  .qt-mt td.qt-mn { color:var(--soft); white-space:nowrap; width:130px }
  .qt-mt td.qt-mr { width:70px; text-align:right }
  .qt-mt input.qt-ch { border-color:var(--accent) }
  .qt-allmoods { margin-top:6px }
  .qt-edacts { justify-content:flex-end; align-items:center; flex-wrap:wrap; row-gap:6px; margin-top:0 }
  .qt-edacts > button { flex:none }
  .qt-glob { flex:1 0 100%; min-height:1.4em; color:var(--warn-text); font-size:0.84rem; min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap }          /* its space is always there: nothing moves when it shows or clears; its own line over the buttons, as the reply pane is narrow */
  .qt-edit .qt-edacts button.qt-outl, .qt-edit .qt-edacts button.qt-outl:hover { background:transparent; color:var(--text); border:1px solid var(--accent); padding:5px 12px }
  .qt-edit .qt-edacts button:disabled { opacity:0.5; cursor:default }
  .qt-why { color:var(--muted); font-size:0.84rem }
  /* Edit by sentence (experiment): the switch with where the tags are, and a block headed by its sentence */
  .qt-sentbar { display:flex; flex-direction:column; gap:4px }
  .qt-edit .qt-check { display:flex; align-items:center; gap:8px; margin:0; font-size:0.86rem; color:var(--text) }
  .qt-edit .qt-check input { width:auto; accent-color:var(--accent) }
  .qt-spkh .qt-whose { display:flex; align-items:center; min-width:0; overflow:hidden }
  .qt-spkh .qt-sent { font-weight:400; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; min-width:0 }
"""

JS = r"""
// ---------------- Quick Test: show and speak ----------------
// Gemini's words (2026-12-04), "Lead-in · details" (drawn with steps_ui.py's warning line)
const QT_STRIPPED = "Mood tags skipped · The voice couldn't use the mood tags, so this line was spoken without them.";
const QT_CUT = 'Audio cut short · The audio was too long, so it was cut short.';
const QT_PIECE_FAILED = "Partial reply spoken · The voice couldn't speak part of the reply.";
const QT_NO_REACH = "MultiProxy didn't answer · Check that MultiProxy is still running.";
const QT_NOT_STARTED = "Voice didn't start · The voice program didn't start. Open the **Voice** tab to see why.";
const QT_START_WAIT_MS = 420000;
const QT_PIECE_WAIT_MS = 120000;          // one piece of a line gets this long before the line is given up
const QT_TOO_LONG = "Voice didn't answer · Try again, or open the **Voice** tab.";
const QT_BROKE = "Couldn't speak · Something went wrong. Try again, or open the **Voice** tab.";
const QT_HELD = "Sound held back · The browser didn't play it by itself. Press **Play again** above the reply.";
const QT_PREPARING = 'Preparing voice...';
const QT_WAITING = { starting: 'Starting voice...', getting_ready: 'Getting the voice ready...' };          // while the voice itself is coming up, with the time waited
const QT_LOADING_VOICES = 'Loading voices…';
let qtVoiceOpts = { setUp: false };
let qtSpeaking = null;          // the line being prepared or played now: {v, abort, audio, sources, done}
let qtAudioCtx = null;          // plays pieces as they arrive
let qtVoiceAsk = 0;             // only the newest options answer is drawn
let qtClickAt = 0;              // when Send (or another click that asks for sound) was clicked: "First sound" counts from it

function qtStored(key) { try { return window.localStorage.getItem(key); } catch (e) { return null; } }
function qtStore(key, value) { try { window.localStorage.setItem(key, value); } catch (e) {} }
function qtWantsSpeech() { return qtStored('quicktest.speak') === '1'; }

function qtEl(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text !== undefined) el.textContent = text;
  return el;
}
// A sentence that marks a button or tab name with ** for bold. Every piece goes in as text.
// A plain status (no amber): "Lead-in · details" shows its lead-in in bold.
function qtStatusLine(el, text) { const at = String(text).indexOf(' · '); if (at > 0) el.replaceChildren(qtEl('b', '', text.slice(0, at)), ' ' + text.slice(at + 3)); else el.textContent = text; return el; }
function qtRich(el, text) {
  if (String(text).indexOf(' · ') > 0) { el.replaceChildren(...mpWarnNodes(text)); return el; }          // "Lead-in · details" (steps_ui.py)
  el.replaceChildren(...String(text).split('**').map((part, i) => i % 2 ? qtEl('b', '', part) : part));
  return el;
}
function qtButton(cls, text, click) {
  const b = qtEl('button', cls, text);
  b.type = 'button';
  b.onclick = click;
  return b;
}

// ---- the left side: the switch and the voice ----
async function qtVoiceRefresh() {
  const ask = ++qtVoiceAsk;
  try {
    const r = await fetch('/quicktest/voice/options');
    if (!r.ok) return qtVoiceOpts;
    const o = await r.json();
    if (ask === qtVoiceAsk) {
      if (o.voicesLoading && !o.voices) o.voices = qtVoicesSaved(o);          // (the list isn't here yet: the last one this program on this device had)
      qtVoiceOpts = o; qtVoiceKeep(o); qtVoiceDraw();
      if (o.voicesLoading) qtVoiceList();
    }
  } catch (e) {}
  return qtVoiceOpts;
}
// The voice list when /options answered without it (2026-12-04: a Courier with many voices took 8 to 11 s to list them, and the switch and the Voice row waited for it).
let qtVoiceListing = null;
function qtVoiceList() {
  if (!qtVoiceListing) qtVoiceListing = (async () => {
    try {
      const r = await fetch('/quicktest/voice/voices');
      if (r.ok && qtVoiceOpts.setUp) { Object.assign(qtVoiceOpts, await r.json()); qtVoiceKeep(qtVoiceOpts); qtVoiceDraw(); }
    } catch (e) {}
    qtVoiceListing = null;
    return qtVoiceOpts;
  })();
  return qtVoiceListing;
}
// What the switch and the Voice row need to be drawn at once next time (this browser): is a voice set up, which program on which device, and its last voice list.
function qtVoicesKey(o) { return 'quicktest.voices.' + (o.program || '') + '|' + (o.device || ''); }
function qtVoicesSaved(o) { try { const v = JSON.parse(qtStored(qtVoicesKey(o)) || 'null'); return Array.isArray(v) ? v : null; } catch (e) { return null; } }
function qtVoiceKeep(o) {
  qtStore('quicktest.voiceShape', JSON.stringify(o.setUp ? { setUp: true, program: o.program || '', device: o.device || null } : { setUp: false }));
  if (o.setUp && !o.voicesLoading && Array.isArray(o.voices) && o.voices.length) qtStore(qtVoicesKey(o), JSON.stringify(o.voices));
}
function qtVoiceOpened() {
  if (!qtVoiceOpts.setUp) {          // (first open: drawn from what was known last time, so nothing appears or jumps when the answer comes)
    let shape = null;
    try { shape = JSON.parse(qtStored('quicktest.voiceShape') || 'null'); } catch (e) {}
    if (shape && shape.setUp) { qtVoiceOpts = { ...shape, voices: qtVoicesSaved(shape), voicesLoading: true, voicesProblem: '' }; qtVoiceDraw(); }
  }
  qtVoiceRefresh();
}

function qtVoiceDraw() {
  if (!$('qtSeg')) return;
  const o = qtVoiceOpts, on = !!o.setUp && qtWantsSpeech();
  $('qtSeg').hidden = !o.setUp;
  $('qtSendRow').className = 'qc-actions qt-send' + (o.setUp ? ' voiced' : '');
  $('qtModeShow').setAttribute('aria-pressed', on ? 'false' : 'true');
  $('qtModeSpeak').setAttribute('aria-pressed', on ? 'true' : 'false');
  $('qtVoiceBox').hidden = !on;
  if (!on) return;
  const host = $('qtVoicePicks'), list = o.voices || [], speakers = qtSpeakers();
  qtVoiceReroll(list, speakers);
  const loading = !!o.voicesLoading && !list.length;
  const sig = JSON.stringify([qtScenarioKey(), speakers, list, loading]);
  if (host.dataset.sig !== sig) {          // (an unchanged list is left alone, so an open menu is never closed under the player)
    host.dataset.sig = sig;
    // One picker named "Voice", or one per speaker named after them, side by side. A speaker's pick is kept for that scenario; a new one starts on the single pick.
    host.replaceChildren(...(speakers.length > 1 ? speakers : ['']).map((name, i) => {
      const box = qtEl('div', 'qt-vpick'), label = qtEl('label', 'qt-label', name || 'Voice'), sel = qtEl('select');
      sel.id = i ? 'qtVoiceSel' + i : 'qtVoiceSel';
      label.htmlFor = sel.id;
      sel.dataset.speaker = name;
      sel.onchange = () => qtVoicePicked(sel);
      sel.replaceChildren(...(loading ? [qtEl('option', '', QT_LOADING_VOICES)] : list.map(x => { const op = qtEl('option', '', x.label); op.value = x.id; return op; })));          // (in the picker itself: the row keeps its place)
      const own = qtStored(qtVoiceKey(name)), keep = own !== null ? own : qtStored('quicktest.voice');
      if (keep !== null && list.some(x => x.id === keep)) sel.value = keep;
      else if (list.length) { const v = qtRandomVoice(list, qtSpeakerGender(name), []); if (v) sel.value = v.id; }          // (the pick isn't in this engine's list: a voice of the right gender, not saved)
      box.append(label, sel);
      return box;
    }));
  }
  for (const sel of host.querySelectorAll('select')) sel.disabled = !list.length;
  $('qtVoiceUsing').textContent = 'Voices · ' + (o.device || o.program || 'cloud');          // (2026-12-05: the device the voice runs on; a cloud voice names its service)
  qtRich($('qtVoiceNote'), o.voicesProblem || '');
  $('qtVoiceNote').hidden = !o.voicesProblem;
}
function qtVoicePicked(sel) { qtStore(qtVoiceKey(sel.dataset.speaker || ''), sel.value); }

// ---- each scenario starts on a random voice of its character's gender (2026-12-03) ----
// A voice's gender is read from its name the way SkyrimNet names them (voice_femaleeventoned, malenord): "female" first, since it contains "male". A name with neither
// can't be told. The voices picked belong to one scenario ('quicktest.voice.scenario'): picking another scenario (or a reload, which starts on scenario 1) draws new
// ones; the player's own pick is kept until then. Custom keeps whatever voice is there.
function qtVoiceGender(v) {
  const s = String((v && (v.id || v.label)) || '').toLowerCase();
  return s.includes('female') ? 'female' : s.includes('male') ? 'male' : '';
}
function qtSpeakerGender(name) {
  const s = typeof SCENARIOS === 'undefined' ? null : SCENARIOS[qtScenarioKey()];
  if (!s) return '';
  return (name && s.genders && s.genders[name]) || s.gender || '';
}
// A random voice of that gender, not one in `taken` when another is there. No voice of that gender: one that can't be told, then any. 'any' (or none): any voice.
function qtRandomVoice(list, gender, taken) {
  const pick = from => { const fresh = from.filter(v => !taken.includes(v.id)), use = fresh.length ? fresh : from; return use.length ? use[Math.floor(Math.random() * use.length)] : null; };
  if (gender !== 'male' && gender !== 'female') return pick(list);
  const same = list.filter(v => qtVoiceGender(v) === gender), grown = same.filter(v => !String(v.id || v.label || '').toLowerCase().includes('child'));
  if (same.length) return pick(grown.length ? grown : same);          // (every scenario's character is grown up: femalechild only when it's the only one)
  const unknown = list.filter(v => !qtVoiceGender(v));
  return pick(unknown.length ? unknown : list);
}
function qtVoiceReroll(list, speakers) {
  const key = qtScenarioKey();
  if (!list.length || !key) return;
  const was = qtStored('quicktest.voice.scenario');
  if (was === key) return;
  qtStore('quicktest.voice.scenario', key);
  if (was === null && qtStored('quicktest.voice') !== null) return;          // (the first time after this update: the voice already picked stays)
  const s = typeof SCENARIOS === 'undefined' ? null : SCENARIOS[key];
  if (!s || !s.gender) return;
  const taken = [];
  for (const name of (speakers.length > 1 ? speakers : [''])) {
    const v = qtRandomVoice(list, qtSpeakerGender(name), taken);
    if (v) { taken.push(v.id); qtStore(qtVoiceKey(name), v.id); }
  }
}

// ---- scenarios with two speakers ----
// The Scenario picker and its data live in multiproxy.py's page (SCENARIOS); a scenario with a `speakers` list of two or more gets a voice per speaker.
function qtScenarioKey() {          // (a Recent line open: its own key, since Ready-made then reads -- Select --)
  if (typeof qtRl !== 'undefined' && qtRl.line) return qtRlKey(qtRl.line);
  const s = $('testScenario'); return s ? String(s.value || '') : '';
}
// The name of a one-speaker reply's speaker: the Recent line's, else the ready-made scenario's `who` ('' for Custom or a narrator-less scene).
function qtWhoSpeaks() {
  if (typeof qtRl !== 'undefined' && qtRl.line) return qtRl.line.who || '';
  const s = typeof SCENARIOS === 'undefined' ? null : SCENARIOS[qtScenarioKey()];
  return (s && s.who) || '';
}
function qtSpeakers() {
  if (typeof SCENARIOS === 'undefined') return [];
  const s = SCENARIOS[qtScenarioKey()];
  return (s && s.speakers) || [];
}
function qtVoiceKey(name) { return name ? 'quicktest.voice.' + qtScenarioKey() + '.' + name : 'quicktest.voice'; }
// The voice picked for a speaker ('' = the first picker's voice when the name has no picker of its own).
function qtVoiceFor(name) {
  const host = $('qtVoicePicks');
  const sels = host && host.querySelectorAll ? Array.from(host.querySelectorAll('select')) : [];
  const hit = sels.find(s => s.dataset.speaker === name) || sels[0] || $('qtVoiceSel');
  return (hit && hit.value) || '';
}

// A two-speaker reply, line by line: "Name: words" goes to that name, without the name; any other line goes to the first speaker. Voice tags in front of the name stay
// in front of the words, a bold or underlined name ("**Nazeem:**") is still a name, and a first name alone ("Carlotta:") is enough. Lines in a row from one speaker
// are one part.
const QT_LEAD_TAGS = /^(?:\s*(?:<\|[^|>]*\|>|\[\s*(?:emotion|prosody|style|sfx)\s*-\s*[a-z_]+\s*\]))*/i;
function qtSpeakerParts(reply, speakers) {
  const words = speakers.map(n => [n, n]).concat(speakers.map(n => [n.split(/\s+/)[0], n])).sort((a, b) => b[0].length - a[0].length);
  const parts = [];
  for (const line of String(reply).split(/\r?\n/)) {
    if (!line.trim()) continue;
    const lead = line.match(QT_LEAD_TAGS)[0], rest = line.slice(lead.length);
    let speaker = speakers[0], text = line;
    for (const [word, name] of words) {
      const m = new RegExp('^[\\s*_]*' + word.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '[\\s*_]*:[\\s*_]*', 'i').exec(rest);
      if (m) { speaker = name; text = lead.trim() + rest.slice(m[0].length); break; }
    }
    if (!text.trim()) continue;
    const last = parts[parts.length - 1];
    if (last && last.speaker === speaker) last.text += '\n' + text;
    else parts.push({ speaker: speaker, text: text });
  }
  return parts;
}
function qtSetMode(speak) {
  qtStore('quicktest.speak', speak ? '1' : '0');
  if (!speak) qtStopSpeaking();
  qtVoiceDraw();
  if (speak) qtVoiceRefresh();
}

// A browser only lets a page make sound after a click: the player is woken during the click on Send.
function qtUnlockAudio() {
  qtClickAt = performance.now();
  if (!qtVoiceOpts.setUp || !qtWantsSpeech()) return;
  try {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!qtAudioCtx && Ctx) qtAudioCtx = new Ctx();
    if (qtAudioCtx && qtAudioCtx.state !== 'running') qtAudioCtx.resume().catch(() => {});
  } catch (e) {}
}

// What goes to the AI: exactly the chat as it is, plus (only when its reply will be spoken by a voice that can act on moods) the instruction about mood tags.
function qtMessagesFor(messages, speak) {
  const prompt = speak ? qtVoiceOpts.moodPrompt : '';
  if (!prompt) return messages;
  const first = messages[0];
  return [Object.assign({}, first, { content: (first.content ? first.content + '\n\n' : '') + prompt })].concat(messages.slice(1));
}

// ---- the reply as the player reads it: without the voice tags ----
// Only what the voice conversion itself treats as a tag is hidden (voice_service.convert_tags): any <|...|> form, and [emotion-...], [style-...], [prosody-...], [sfx-...]. Other
// brackets and asterisks stay. A sound tag takes the written sound glued to it ("[sfx-sigh]Haah, ") with it, but only a word that is a written sound: a real word glued to a tag
// stays. This changes only what is on screen: the voice, the editor and the chat sent back to the AI all get the reply exactly as the AI wrote it.
const QT_TAG = /<\|[^|>]*\|>|\[\s*(?:emotion|prosody|style|sfx)\s*-\s*[a-z_]+\s*\]/gi;
const QT_BROKEN_TAG = /\[[a-z][a-z_!:]*-[a-z_!:\-]*\]/g;          // a garbled tag (lowercase words joined by hyphens): the voice drops it too (voice_service.TAG_SHAPED)
const QT_SOUND_TAG ='(?:<\\|\\s*sfx\\s*:\\s*[a-z_]+\\s*\\|>|\\[\\s*sfx\\s*-\\s*[a-z_]+\\s*\\])';
const QT_SOUND_WORD = '(?:h+a+h*(?:a+h*)*|h+e+h*(?:e+h*)*|h+m+|m{2,}h*|u+h+|u+g+h+|a+h+|a+h+e+m+|a+c+h+o+o+|s+n+i+f+|b+u+r+p+|s+o+b+|w+a+h+)';
const QT_SOUND = new RegExp(QT_SOUND_TAG + QT_SOUND_WORD + "(?![A-Za-z'])[,.!?…~\\-—]*", 'gi');
function qtShownText(reply) {
  const text = String(reply);
  const marked = text.replace(QT_SOUND, '\u0000').replace(QT_TAG, '\u0000').replace(QT_BROKEN_TAG, '\u0000');
  if (marked === text) return text;          // no tags: the reply is shown exactly as it is
  const shown = marked
    .replace(/,((?:[ \t]*\u0000)+[ \t]*)(?=[,.;:!?])/g, '$1')          // "Wait, <tag>, fine" keeps one comma
    .replace(/[ \t]*(?:\u0000[ \t]*)+/g, (gap, at, all) => {          // one place where tags were: tidy the spaces it leaves
      const before = all.charAt(at - 1), after = all.charAt(at + gap.length);
      if (!before || before === '\n' || !after || after === '\n' || /[,.;:!?…)]/.test(after)) return '';
      return /[ \t]/.test(gap) || /[.!?,;:…]/.test(before) || (/[\w']/.test(before) && /\w/.test(after)) ? ' ' : '';
    });
  return /[A-Za-z0-9À-ɏЀ-鿿]/.test(shown) ? shown.trim() : text;          // a reply that is only tags is shown as written, never as an empty bubble
}

// ---- one spoken reply ----
let qtHearsOpen = mpFoldOpen('qt-hears');        // "What the voice hears": open or closed as the player left it, for every reply drawn from now on (first visit: closed)
let qtSpoken = [];              // this chat's spoken replies (a new test lets their saved sound go)
function qtNewChat() {
  qtStopSpeaking();
  for (const v of qtSpoken) qtDropSound(v);
  qtSpoken = [];
}
function qtDropSound(v) {
  if (v.url) URL.revokeObjectURL(v.url);
  for (const url of v.urls || []) URL.revokeObjectURL(url);
  v.url = ''; v.urls = [];
}

function qtSpeakReply(turn, reply) {
  const host = qtEl('div', 'qt-say');
  const v = { reply: reply, host: host, state: 'preparing', times: null, url: '', urls: [], warn: '', note: '', canStart: false, ask: { text: reply }, hears: null, open: qtHearsOpen, from: qtClickAt,
              who: qtWhoSpeaks() };          // (the one speaker's name, for their emotion strength: '' when the scenario has none)
  const speakers = qtSpeakers();
  if (speakers.length > 1) {          // (two speakers: one part per speaker's turn, each in that speaker's voice)
    v.parts = qtSpeakerParts(reply, speakers);
    if (!v.parts.length) v.parts = null;
  }
  v.top = qtEl('div'); v.fold = qtEl('div');
  host.append(v.top, v.fold);
  turn.appendChild(host);          // (right under the reply)
  qtSpoken.push(v);
  qtLoadHears(v);
  qtSpeak(v);
}

function qtSecs(s) { return s.toFixed(1) + ' s'; }

function qtDrawBar(v) {
  const nodes = [];
  const line = String(v.warn || v.note || '');
  if (line) {
    const said = mpWarnEl(line, { cls: 'qt-warn-line', role: 'status' });          // the shared warning line (steps_ui.py): its lead-in in bold amber, the details in plain text
    if (v.state === 'stopped' && typeof v.held === 'string') said.title = v.held;          // (the hover says which Settings switch holds the voice back, else there is none)
    nodes.push(said);
  }
  const bar = qtEl('div', 'qt-bar'), left = qtEl('span', 'qt-barl'), right = qtEl('span', 'qt-bart');
  v.waitSaid = v.waitCount = null;
  if (v.state === 'preparing') {
    v.waitSaid = qtEl('span', '', QT_WAITING[v.wait] || QT_PREPARING);
    left.append(qtEl('span', 'qt-spin'), v.waitSaid);
    if (QT_WAITING[v.wait]) { v.waitCount = qtEl('span', 'qt-waited', qtWaited(v)); left.append(v.waitCount); }
  } else if (v.state === 'speaking') {
    const said = qtEl('span', '', 'Speaking');
    said.prepend(qtEl('span', 'qt-led'));
    left.append(qtButton('qt-stop', '■ Stop', () => qtStopSpeaking()), said);
  } else if (v.state === 'stopped') {
    if (v.canStart) left.append(qtButton('qt-quiet', 'Start voice', () => qtStartVoice(v)));
    right.append(qtButton('qt-chip', 'Open Voice tab →', () => showMainTab('voice')));
  } else {
    left.append(qtButton('qt-quiet', '▶ Play again', () => qtPlayAgain(v)));
    if (v.state === 'error') right.append(qtButton('qt-chip', 'Open Voice tab →', () => showMainTab('voice')));
  }
  if (v.times && (v.state === 'speaking' || v.state === 'ready')) {
    const part = (label, s) => { right.append(label, qtEl('b', '', qtSecs(s))); };
    if (v.times.first !== undefined) {
      part('First sound: ', v.times.first);
      if (v.times.whole !== undefined) part(' · Whole reply ready: ', v.times.whole);
    } else if (v.times.whole !== undefined) {
      part('Ready in ', v.times.whole);
    }
    if (v.times.sent && v.times.whole !== undefined) right.append(QT_ED.perSentence, qtEl('b', '', v.times.sent.map(qtSecs).join(' · ')));          // (Edit by sentence: each sentence's own time, to compare with one piece)
  }
  bar.append(left, right);
  nodes.push(bar);
  if (v.streamWhy && (v.state === 'speaking' || v.state === 'ready')) nodes.push(qtStatusLine(qtEl('div', 'qt-why'), v.streamWhy));          // (Streaming voice is chosen, but these pieces were made whole)
  v.top.replaceChildren(...nodes);
}
function qtState(v, state) { v.state = state; qtDrawBar(v); if (v.ui) qtEdState(v); qtWatchSync(); }          // (the opened box follows too: its Speak changes button and its line)

// While a voice is starting the bar says which step it is on and counts the time waited. The words and the count change in place, so the spinner never jumps.
function qtWaited(v) { const s = Math.max(0, Math.floor((Date.now() - v.waitFrom) / 1000)); return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0'); }
function qtWaitStep(v, step) {          // 'starting' | 'getting_ready'
  if (v.state === 'preparing' && v.wait === step) return;
  const had = v.state === 'preparing' && !!v.waitCount;
  v.wait = step; v.waited = true;
  if (had) { v.waitSaid.textContent = QT_WAITING[step]; if (v.ui) qtEdState(v); }
  else qtState(v, 'preparing');
}
function qtWaitClock(me, v) {
  const timer = setInterval(() => {
    if (qtSpeaking !== me || v.state !== 'preparing' || !v.wait) { clearInterval(timer); return; }
    if (v.waitCount) v.waitCount.textContent = qtWaited(v);
  }, 250);
  if (timer.unref) timer.unref();
}

// "Voice not running" looks again by itself (2026-12-06): while any reply on the page shows it (its state is 'stopped'), the voice's state is asked for every QT_WATCH_MS (the same
// /options call the page already uses), never while the tab is hidden, and at once when the tab is looked at again. When the voice is up the warning and its buttons go and the
// reply shows Play again; nothing is spoken by itself (a browser only lets a click make sound). With no such warning on the page nothing runs.
const QT_WATCH_MS = 5000;
let qtWatchTimer = null, qtWatchBusy = false;
function qtStoppedReplies() { return qtSpoken.filter(v => v.state === 'stopped'); }
function qtWatchSync() {
  const any = qtStoppedReplies().length > 0;
  if (any && !qtWatchTimer) { qtWatchTimer = setInterval(qtWatchCheck, QT_WATCH_MS); if (qtWatchTimer.unref) qtWatchTimer.unref(); }
  else if (!any && qtWatchTimer) { clearInterval(qtWatchTimer); qtWatchTimer = null; }
}
async function qtWatchCheck() {
  if (qtWatchBusy || (typeof document !== 'undefined' && document.hidden)) return;
  if (!qtStoppedReplies().length) { qtWatchSync(); return; }
  qtWatchBusy = true;
  try {
    const o = await qtVoiceRefresh();
    if (o && !o.ready) for (const v of qtStoppedReplies()) { if (typeof v.held === 'string' && v.held !== (o.held || '')) { v.held = o.held || ''; qtDrawBar(v); } }          // (the switch is read live)
    if (o && o.ready) for (const v of qtStoppedReplies()) { if (qtSpeaking && qtSpeaking.v === v) continue; v.warn = ''; v.note = ''; v.canStart = false; qtState(v, 'ready'); }
  } catch (e) {}
  qtWatchBusy = false;
  qtWatchSync();
}
if (typeof document !== 'undefined' && document.addEventListener) document.addEventListener('visibilitychange', () => { if (!document.hidden) qtWatchCheck(); });
if (typeof window !== 'undefined' && window.addEventListener) window.addEventListener('focus', () => qtWatchCheck());

// Stop: the sound ends at once, and a line still being made is given up (MultiProxy stops it where the voice program allows).
function qtStopSpeaking() {
  const now = qtSpeaking;
  if (!now) return;
  qtSpeaking = null;
  if (now.abort) now.abort.abort();
  if (now.audio) { now.audio.onended = null; now.audio.pause(); }
  for (const src of now.sources) { src.onended = null; try { src.stop(); } catch (e) {} }
  qtState(now.v, 'ready');
}
function qtTake(v) {
  qtStopSpeaking();
  v.wait = ''; v.waitFrom = 0;
  qtSpeaking = { v: v, abort: null, audio: null, sources: [], done: false };
  return qtSpeaking;
}
function qtOver(me) {
  if (qtSpeaking !== me) return;
  qtSpeaking = null;
  me.v.waited = false;
  qtState(me.v, 'ready');
}

function qtBytes(b64) {
  const raw = atob(b64), out = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
  return out;
}
function qtWavUrl(bytes) { return URL.createObjectURL(new Blob([bytes], { type: 'audio/wav' })); }
function qtWavOf(pieces, rate) {          // one WAV out of the pieces that arrived, so "Play again" never makes the line twice
  const size = pieces.reduce((n, p) => n + p.length, 0), out = new Uint8Array(44 + size), d = new DataView(out.buffer);
  const word = (at, s) => { for (let i = 0; i < s.length; i++) out[at + i] = s.charCodeAt(i); };
  word(0, 'RIFF'); d.setUint32(4, 36 + size, true); word(8, 'WAVEfmt '); d.setUint32(16, 16, true); d.setUint16(20, 1, true); d.setUint16(22, 1, true);
  d.setUint32(24, rate, true); d.setUint32(28, rate * 2, true); d.setUint16(32, 2, true); d.setUint16(34, 16, true); word(36, 'data'); d.setUint32(40, size, true);
  let at = 44;
  for (const p of pieces) { out.set(p, at); at += p.length; }
  return out;
}

// ---- speaking a reply: one short line at a time, like the game ----
// The reply (or each speaker's turn) is cut into the short lines the game would send (/quicktest/voice/pieces, the server's one rule). Each piece is one request to
// /quicktest/voice/speak, asked for as soon as the one before it is made, so the next is being made while the current one plays. Pieces play one after another with no gap;
// a piece that streams plays as its sound arrives. "First sound" is when the first piece really started playing, "Whole reply ready" when the last piece had arrived.
// Every piece's sound is kept, so "Play again" replays them in order without making them again. A piece that fails is skipped and the line under the bar says so.
function qtTurns(v) { return v.parts || [{ speaker: '', text: v.reply }]; }

async function qtPiecesOf(texts, exact) {
  try {
    const r = await fetch('/quicktest/voice/pieces', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ texts: texts, exact: !!exact }) });
    const d = r.ok ? await r.json() : null;
    if (d && Array.isArray(d.pieces) && d.pieces.length === texts.length && d.pieces.some(p => p.length)) return d.pieces;
  } catch (e) {}
  return texts.map(t => [t]);          // (no answer: each turn whole, as before)
}

// Whatever goes wrong inside, the press answers: a failure line in the box (and the bar), never silence.
async function qtSpeak(v) {
  try { await qtSpeakRun(v); }
  catch (e) {
    const me = qtSpeaking && qtSpeaking.v === v ? qtSpeaking : null;
    if (me) qtFail(me, v, QT_BROKE);
    else if (!qtSpeaking) { v.warn = QT_BROKE; qtState(v, 'error'); }
  }
}
async function qtSpeakRun(v) {
  const me = qtTake(v);
  v.warn = ''; v.note = ''; v.times = null;
  qtDropSound(v);
  if (!qtVoiceOpts.starting) v.wait = '';
  else { v.wait = qtVoiceOpts.state === 'getting_ready' ? 'getting_ready' : 'starting'; v.waitFrom = Date.now(); v.waited = true; }
  qtState(v, 'preparing');
  // (a voice already known to be ready is asked at once: the options are brought up to date beside it, never before it. Waiting for them first held every line
  //  on "Preparing voice..." for as long as the clips list took, 8 to 11 s on a device with many voices; a voice stopped since then answers the line with its own message.)
  const known = qtVoiceOpts.setUp && qtVoiceOpts.ready && (qtVoiceOpts.voices || []).length;
  let o = known ? (qtVoiceRefresh(), qtVoiceOpts) : await qtVoiceRefresh();
  if (o.setUp && o.voicesLoading && !(o.voices || []).length) o = await qtVoiceList();          // (no list yet, not even the last one: this line waits for it)
  if (qtSpeaking !== me) return;
  v.streamWhy = o.streamWhy && typeof vcStrWhy === 'function' ? vcStrWhy(o.streamWhy, o.program || '') : '';          // (the Voice tab's own words for it)
  if (o.starting) { qtWaitThenSpeak(me, v); return; }          // (already starting: someone pressed Start)
  if (o.setUp && !(o.voices || []).length && o.ready) { qtFail(me, v, o.voicesProblem || ''); return; }
  me.abort = new AbortController();
  const began = v.from || performance.now(), since = () => (performance.now() - began) / 1000;          // (from Send's click the first time; from now when spoken again)
  v.from = 0;
  const turns = v.ask.turns || qtTurns(v), exacts = v.ask.exact ? [].concat(v.ask.exact) : null;
  const split = await qtPiecesOf(exacts ? exacts.map(e => e.words) : turns.map(t => t.text), !!exacts);
  if (qtSpeaking !== me) return;
  const asks = [];
  const strengths = v.ask.strengths || null;          // (Speak changes: each speaker's strength in this test; otherwise the speaker's own, as the game would use it)
  split.forEach((pieces, i) => {
    const who = turns[i] && turns[i].speaker ? turns[i].speaker : (v.who || '');
    const voice = qtVoiceFor(turns[i] ? turns[i].speaker : '');
    const extra = Object.assign(who ? { who: who } : {}, strengths && strengths[i] !== null && strengths[i] !== undefined ? { strength: strengths[i] } : {});
    for (const piece of pieces) asks.push({ turn: i, body: Object.assign({ voice: voice }, extra, exacts ? { exact: { words: piece, how: exacts[i].how } } : { text: piece }) });
  });
  const player = qtPlayer(me, v, since), urls = [], spoken = split.map(() => []);
  let failed = 0, firstProblem = '';
  const sentTimes = v.ask.bySentence ? split.map(() => 0) : null;          // (Edit by sentence: how long each sentence took to arrive)
  const giveUp = () => { clearTimeout(me.timer); me.timer = setTimeout(() => { if (qtSpeaking === me && v.state === 'preparing') { if (me.abort) me.abort.abort(); qtFail(me, v, QT_TOO_LONG); } }, QT_PIECE_WAIT_MS); };          // (a voice that never answers)
  for (const ask of asks) {
    giveUp();
    const askedAt = performance.now();
    const got = await qtFetchPiece(me, ask.body, player);          // (one at a time: the voice speaks one line at a time anyway)
    if (sentTimes) sentTimes[ask.turn] += (performance.now() - askedAt) / 1000;
    if (qtSpeaking !== me) { if (got.url) URL.revokeObjectURL(got.url); for (const url of urls) URL.revokeObjectURL(url); return; }
    if (got.fail) {
      if (got.stopped) { for (const url of urls) URL.revokeObjectURL(url); await qtShowStopped(me, v, got.detail); return; }
      failed++;
      firstProblem = firstProblem || got.detail;
      continue;
    }
    urls.push(got.url);
    spoken[ask.turn].push(got.stripped ? got.words : null);
    if (got.stripped) v.note = QT_STRIPPED;
    else if (got.cut && !v.note) v.note = QT_CUT;
    if (got.problem) { failed++; firstProblem = firstProblem || got.problem; }
  }
  clearTimeout(me.timer);
  if (!urls.length) { qtFail(me, v, firstProblem || QT_NO_REACH); return; }
  v.urls = urls;
  if (failed) v.warn = QT_PIECE_FAILED;
  spoken.forEach((words, i) => { if (words.length && words.every(w => w)) qtShowSpoken(v, words.join(' '), i); });          // (the voice dropped the tags of every piece)
  v.times = Object.assign(v.times || {}, { whole: since() });
  if (sentTimes) v.times.sent = sentTimes;
  player.finish();
  if (v.hears && !v.hears.ok) qtLoadHears(v);
}

// Plays sound as it comes, each piece queued right behind the one before it. A browser that holds sound back plays nothing: "Play again" then works, because it is a click.
function qtPlayer(me, v, since) {
  const p = { nextAt: 0, playing: 0, done: false };
  const over = () => { if (p.done && !p.playing) qtOver(me); };
  const ctxNow = () => (qtAudioCtx && qtAudioCtx.state === 'running' && qtSpeaking === me ? qtAudioCtx : null);
  const queue = (ctx, buf) => {
    const src = ctx.createBufferSource();
    src.buffer = buf; src.connect(ctx.destination);
    const at = Math.max(ctx.currentTime + 0.03, p.nextAt);
    src.start(at);
    p.nextAt = at + buf.duration;
    me.sources.push(src); p.playing++;
    src.onended = () => { p.playing--; over(); };
    if (!v.times || v.times.first === undefined) { v.times = Object.assign(v.times || {}, { first: since() + (at - ctx.currentTime) }); qtState(v, 'speaking'); }
  };
  p.pcm = (bytes, rate) => {          // a streamed piece's sound: 16-bit mono at `rate`
    const ctx = ctxNow();
    if (!ctx) return;
    const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength), n = Math.floor(bytes.length / 2), buf = ctx.createBuffer(1, n, rate), ch = buf.getChannelData(0);
    for (let i = 0; i < n; i++) ch[i] = view.getInt16(i * 2, true) / 32768;
    queue(ctx, buf);
  };
  p.wav = async bytes => {          // a whole piece's sound
    const ctx = ctxNow();
    if (!ctx) return;
    try {
      const buf = await ctx.decodeAudioData(bytes.slice().buffer);
      if (ctxNow()) queue(ctx, buf);
    } catch (e) {}
  };
  p.finish = () => {
    p.done = true;
    if (!me.sources.length) { if (v.times) delete v.times.first; if (v.boxAsked && !v.warn && !v.note) v.note = QT_HELD; qtOver(me); return; }          // (made, but the browser held the sound back: said in the box too)
    if (p.playing) qtDrawBar(v);
    else over();
  };
  return p;
}

// One piece's sound, kept whole for "Play again" and played as it comes: {url, stripped, words, cut, problem} or {fail, stopped, detail}.
async function qtFetchPiece(me, body, player) {
  try {
    const r = await fetch('/quicktest/voice/speak', { method: 'POST', headers: { 'Content-Type': 'application/json' }, signal: me.abort.signal, body: JSON.stringify(body) });
    if (qtSpeaking !== me) return { fail: true };
    if ((r.headers.get('content-type') || '').indexOf('ndjson') >= 0) {
      const reader = r.body.getReader(), decoder = new TextDecoder(), pieces = [];
      let buffer = '', rate = 24000, problem = '';
      for (;;) {
        const step = await reader.read();
        if (qtSpeaking !== me) return { fail: true };
        buffer += decoder.decode(step.value || new Uint8Array(0), { stream: !step.done });
        const lines = buffer.split('\n');
        buffer = lines.pop();
        for (const line of lines) {
          if (!line.trim()) continue;
          const item = JSON.parse(line);
          if (item.type === 'audio') { const bytes = qtBytes(item.pcm); rate = item.rate; pieces.push(bytes); player.pcm(bytes, rate); }
          else if (item.type === 'error') problem = item.message;
        }
        if (step.done) break;
      }
      if (!pieces.length) return { fail: true, detail: problem || QT_NO_REACH };
      return { url: qtWavUrl(qtWavOf(pieces, rate)), problem: problem };
    }
    const data = await r.json().catch(() => ({}));
    if (!r.ok || !data.wav) return { fail: true, stopped: !!data.stopped, detail: data.detail || QT_NO_REACH };
    const bytes = qtBytes(data.wav);
    await player.wav(bytes);
    return { url: qtWavUrl(bytes), stripped: !!data.stripped, words: data.words || '', cut: !!data.cut };
  } catch (e) {
    return { fail: true, detail: QT_NO_REACH };
  }
}

// Play again: the pieces already made, in order, without asking the voice again.
function qtPlayAgain(v) {
  if (!(v.urls || []).length) { qtUnlockAudio(); qtSpeak(v); return; }
  qtPlaySaved(v);
}
async function qtPlaySaved(v) {
  const me = qtTake(v);
  qtState(v, 'ready');
  for (const url of v.urls) {
    const played = await qtPlayOne(me, v, url);
    if (qtSpeaking !== me) return;
    if (!played) { qtSpeaking = null; qtState(v, 'ready'); return; }
  }
  qtOver(me);
}

// Plays one saved sound to its end. False when it could not play or was stopped.
function qtPlayOne(me, v, url) {
  return new Promise(done => {
    const audio = new Audio(url);
    me.audio = audio;
    audio.onended = () => done(true);
    audio.onerror = () => done(false);
    audio.onpause = () => { if (qtSpeaking !== me) done(false); };
    const playing = audio.play();
    if (!playing) return;
    playing.then(() => { if (qtSpeaking === me) qtState(v, 'speaking'); }).catch(() => done(false));
  });
}

function qtFail(me, v, message) {
  if (qtSpeaking !== me) return;
  qtSpeaking = null;
  v.warn = message; v.wait = ''; v.waited = false;
  qtState(v, 'error');
}

async function qtShowStopped(me, v, message) {
  const o = await qtVoiceRefresh();
  if (qtSpeaking !== me) return;
  if (o.starting) { qtWaitThenSpeak(me, v); return; }
  qtSpeaking = null;
  v.warn = message || o.problem;
  v.held = o.held || '';
  v.canStart = !!o.canStart;
  qtState(v, 'stopped');
}

// Start voice: the Voice tab's own start, then this reply is spoken by itself once the voice is ready. Only ever on a click.
async function qtStartVoice(v) {
  const start = qtVoiceOpts.start;
  if (!start) { showMainTab('voice'); return; }
  qtUnlockAudio();
  const me = qtTake(v);
  v.warn = ''; v.note = '';
  v.waitFrom = Date.now();
  qtWaitStep(v, 'starting');          // at once, before the device has said anything
  let why = '';
  const asked = fetch(start.path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(start.body) })
    .then(async r => { if (!r.ok) why = (await r.json().catch(() => ({}))).detail || QT_NOT_STARTED; })
    .catch(() => { why = QT_NO_REACH; });
  let answered = false;
  asked.then(() => { answered = true; });
  qtWaitThenSpeak(me, v, () => ({ answered: answered, why: why }));
}

async function qtWaitThenSpeak(me, v, startAsk) {
  const began = Date.now();
  let idle = 0;
  v.waitFrom = v.waitFrom || began;          // (from the click on Start voice, else from when this wait began)
  qtWaitStep(v, v.wait || (qtVoiceOpts.state === 'getting_ready' ? 'getting_ready' : 'starting'));
  qtWaitClock(me, v);
  while (qtSpeaking === me) {
    const ask = startAsk ? startAsk() : { answered: true, why: '' };
    if (ask.why) { qtCannotStart(me, v, ask.why); return; }
    const o = await qtVoiceRefresh();
    if (qtSpeaking !== me) return;
    if (o.ready) { v.wait = ''; v.waitFrom = 0; qtSpeak(v); return; }
    if (o.starting) qtWaitStep(v, o.state === 'getting_ready' ? 'getting_ready' : 'starting');
    const failed = o.state === 'died' || o.state === 'error', gone = o.state === 'unreachable';
    idle = (ask.answered || gone) && !o.starting ? idle + 1 : 0;          // (a device that went away is not waited for, even when it never answered the start)
    if ((ask.answered && failed) || idle >= 3) { qtCannotStart(me, v, o.detail || o.problem || QT_NOT_STARTED); return; }
    if (Date.now() - began > QT_START_WAIT_MS) { qtCannotStart(me, v, o.detail || QT_NOT_STARTED); return; }
    await new Promise(done => setTimeout(done, 1000));
  }
}
function qtCannotStart(me, v, why) {
  if (qtSpeaking !== me) return;
  qtSpeaking = null;
  v.warn = why;
  v.held = null;          // (a start that failed: the line's own words on hover, as every warning)
  v.canStart = !!qtVoiceOpts.canStart;
  v.wait = ''; v.waited = false;
  qtState(v, 'stopped');
}

// ---- What the voice hears ----
function qtMoodTag(moods) {
  if (!moods.length) return 'No moods';
  if (moods.length === 1) return 'Mood: ' + moods[0];
  return 'Moods: ' + moods[0] + ', ' + moods[1] + (moods.length > 2 ? ' +' + (moods.length - 2) : '');
}

function qtMoodPill(moods) {          // the pill, with every mood in order on hover ("+2" hides the rest; the pill itself stays one line, so nothing moves)
  const tag = qtEl('span', 'qt-mtag', qtMoodTag(moods));
  if (moods.length > 1) tag.title = moods.join(', ');
  return tag;
}

async function qtHears(text, moods) {
  try {
    const r = await fetch('/quicktest/voice/hears', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(moods ? { text: text, moods: moods } : { text: text }) });
    if (r.ok) return await r.json();
  } catch (e) {}
  return { ok: false, why: QT_NO_REACH };
}

// What the voice hears for this reply, with this test's own mood words (v.ed.moods) when it has any.
async function qtHearsOne(v, moods) {          // the reply as one piece (a two-speaker reply: each speaker's turn, with the speaker's name)
  if (!v.parts) return await qtHears(v.reply, moods);
  const each = await Promise.all(v.parts.map(p => qtHears(p.text, moods)));
  const bad = each.find(h => !h.ok);
  const moodList = [];
  for (const h of each) for (const m of h.moods || []) if (moodList.indexOf(m) < 0) moodList.push(m);
  return bad || { ok: true, moods: moodList, parts: each.map((h, i) => Object.assign({ speaker: v.parts[i].speaker }, h)) };
}
async function qtLoadHears(v) {
  const moods = v.ed && Object.keys(v.ed.moods).length ? v.ed.moods : null;
  if (v.sent === undefined) v.sent = await qtSentencesOf(v) || false;          // (the sentences are asked for once per reply)
  if (v.bySentence === undefined) v.bySentence = qtBySentence;
  const got = v.bySentence && qtSentOk(v) ? await qtHearsBySentence(v, moods) : await qtHearsOne(v, moods);
  if (got.ok && !qtSaved) await qtLoadSaved();
  v.hears = got;
  qtDrawHears(v);
}

// ---- Edit by sentence (experiment, 2026-12-06): only here in Quick Test, the game's own speech path is not touched ----
// The server cuts each speaker's turn into sentences (/quicktest/voice/sentences, `reply_sentences`): `send` is a sentence with its own mood tags, or with the previous sentence's
// when it has none. With the switch on, "What the voice hears" has a block per sentence (the same parts layout a two-speaker reply has) and Speak changes speaks them one after
// another, each with its own words, direction and emotion strength.
let qtBySentence = false;          // the switch as the player left it, for every reply drawn from now on; lives as long as the page
const QT_SENT_MAX = 12;            // more sentences than this: the switch stays off (a tick column each would not fit)
async function qtSentencesOf(v) {
  const texts = v.parts ? v.parts.map(p => p.text) : [v.reply];
  try {
    const r = await fetch('/quicktest/voice/sentences', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ texts: texts }) });
    const d = r.ok ? await r.json() : null;
    if (d && Array.isArray(d.turns) && d.turns.length === texts.length) return d.turns;
  } catch (e) {}
  return null;
}
function qtSentList(v) {          // every sentence of the reply in order: {speaker, text, own, send}
  const out = [];
  (v.sent || []).forEach((turn, t) => turn.forEach(s => out.push(Object.assign({ speaker: v.parts ? v.parts[t].speaker : (v.who || '') }, s))));
  return out;
}
function qtSentOk(v) { const n = qtSentList(v).length; return n >= 2 && n <= QT_SENT_MAX; }
function qtSentHead(text) {          // a sentence's number's text: its first words, without the voice tags
  const t = qtShownText(text).replace(/\s+/g, ' ').trim();
  return t.length > 60 ? t.slice(0, 59) + '…' : t;
}
async function qtHearsBySentence(v, moods) {
  const list = qtSentList(v), each = await Promise.all(list.map(s => qtHears(s.send, moods)));
  const bad = each.find(h => !h.ok);
  const moodList = [];
  for (const h of each) for (const m of h.moods || []) if (moodList.indexOf(m) < 0) moodList.push(m);
  return bad || { ok: true, sentences: true, moods: moodList, parts: each.map((h, i) => Object.assign({ speaker: list[i].speaker, n: i + 1, heading: qtSentHead(list[i].text) }, h)) };
}
// Speak as one piece: the same reply the old way (one direction for the whole turn, as the box shows with the switch off), so the two can be heard one after the other.
async function qtSpeakAsOne(v) {
  const e = qtEd(v), one = await qtHearsOne(v, Object.keys(e.moods).length ? e.moods : null);
  if (!one.ok) { v.warn = one.why || QT_NO_REACH; v.boxAsked = true; v.boxWhich = 'one'; qtState(v, 'error'); return; }
  const ps = one.parts || [Object.assign({ speaker: v.who || '' }, one)];
  v.ask = { exact: ps.map(p => ({ words: p.words, how: p.how || '' })), strengths: ps.map(p => p.takesHow ? qtStrengthNow(v, p.speaker || '') : null) };
  qtUnlockAudio();
  v.from = qtClickAt;
  v.boxAsked = true; v.boxWhich = 'one';
  qtSpeak(v);
}
function qtTagLine(v) {          // where this reply's mood tags are (read only)
  const own = qtSentList(v).map(s => s.own), n = own.filter(x => x).length;
  if (!n) return QT_ED.tagsNone;
  if (n === 1 && own[0]) return own.length >= 2 ? QT_ED.tagsStartMany : QT_ED.tagsStart;
  return n === 1 ? QT_ED.tagsOne : QT_ED.tagsMany.replace('{n}', n);
}
function qtSentSwitch(v) {          // the switch and the tag line, on top of the opened box
  const wrap = qtEl('div', 'qt-sentbar'), label = qtEl('label', 'qt-check'), cb = qtEl('input');
  cb.type = 'checkbox'; cb.checked = !!v.hears.sentences; cb.disabled = !qtSentOk(v);
  cb.addEventListener('change', () => {
    v.bySentence = cb.checked; qtBySentence = cb.checked;
    const e = qtEd(v); e.on = {}; e.hand = {}; e.handText = {}; e.sstr = {};          // (the blocks are different ones now; the mood words and the strengths already edited stay)
    v.ask = { text: v.reply }; v.boxAsked = false; v.saveErr = '';
    qtLoadHears(v);
  });
  label.append(cb, qtEl('span', '', QT_ED.sentSwitch));
  wrap.append(label, qtEl('div', 'qt-nb', qtTagLine(v)));
  return wrap;
}

// ---- What the voice hears: edits are a test until Use in the game (2026-12-05, design/mockup-quick-test-redesign-for-review.html) ----
// Opened, everything for the voice sits in one quiet box: per speaker the name and voice, Words, How to say it with the preset pills, and Emotion strength (Breeze); then
// "How these moods sound" (only this reply's moods); then the row: the amber count of unsaved edits (its space always kept), Reset edits, Speak changes, Use in the game.
// A strength or a mood's words changed here changes only this test (sent with the test line: /quicktest/voice/speak `strength`, /quicktest/voice/hears `moods`).
// Use in the game saves them through the Voice tab's own routes: the strength for that person, the mood words for every line.
const QT_PRESETS = [['as', 'As written'], ['neutral', 'Neutral']];          // (the other moods are picked by ticking them in the list; their pills only show what is picked)
const QT_ED = {
  words: 'Words', how: 'How to say it', strength: 'Emotion strength', subtle: 'Subtle', dramatic: 'Dramatic',
  just: 'Just for {name}.', useDefault: 'Use the default ({n})', isDefault: 'The default. Move it to set one for {name}.', noName: 'The default for everyone.',
  moodsHead: 'Pick moods and edit how they sound', forEvery: 'For every voice', allMoods: 'All moods:', allMoodsLink: 'Voice tab, How each mood sounds', def: 'Default', reset: 'Reset',
  resetEdits: 'Reset edits', speak: 'Speak changes', use: 'Use in the game',
  one: '● 1 edit is only in this test so far', many: '● {n} edits are only in this test so far', cantSave: "Couldn't save · {why}",
  off: '{name}, turn off', tickFor: '{mood}, speaker {n}',          // (placeholders for a Gemini pass)
  sentSwitch: 'Edit by sentence (experiment)', speakOne: 'Speak as one piece', tickForSentence: '{mood}, sentence {n}',
  tagsNone: 'Mood tags: none in this reply.', tagsStart: 'Mood tags: at the start only.', tagsStartMany: 'Mood tags: at the start only, so every sentence would get the same mood.',
  tagsOne: 'Mood tags: in 1 place in the reply.', tagsMany: 'Mood tags: in {n} places in the reply.', perSentence: ' · Per sentence: ',
};
let qtSaved = null;          // the saved strengths and mood words (GET /config/voice/emotion-people), read when a reply's box is first drawn and after Use in the game
async function qtLoadSaved() {
  try { const r = await fetch('/config/voice/emotion-people', { cache: 'no-store' }); if (r.ok) qtSaved = await r.json(); } catch (e) {}
  return qtSaved;
}
async function qtPostJson(url, body) {
  const r = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  let d = {};
  try { d = await r.json(); } catch (e) {}
  if (!r.ok) throw new Error(d.detail || ('Something went wrong (' + r.status + ')'));
  return d;
}
function qtEveryone() { return qtSaved && qtSaved.everyone ? qtSaved.everyone : QT_STRENGTH_DEFAULT; }
function qtSavedOwn(name) {
  if (!qtSaved || !name) return null;
  const k = String(name).toLowerCase(), p = (qtSaved.people || []).find(x => String(x.name).toLowerCase() === k);
  return p ? p.strength : null;
}
function qtSavedMood(key) { return (qtSaved && (qtSaved.moods || []).find(x => x.key === key)) || null; }
function qtMoodKeyOf(name) { const m = qtSaved && (qtSaved.moods || []).find(x => x.name === name); return m ? m.key : ''; }
function qtEd(v) { if (!v.ed) v.ed = { str: {}, sstr: {}, moods: {}, on: {}, hand: {}, handText: {}, touched: false }; return v.ed; }
function qtOwnNow(v, name) { const e = qtEd(v); return Object.prototype.hasOwnProperty.call(e.str, name) ? e.str[name] : qtSavedOwn(name); }          // (null: the default)
function qtStrengthNow(v, name) { const own = qtOwnNow(v, name || ''); return own === null || own === undefined ? qtEveryone() : own; }
function qtMoodWordsOf(key, words) { const m = qtSavedMood(key); return String(words || '').trim() || (m ? m.builtIn : ''); }          // (an emptied box is the built-in words)
function qtMoodNow(v, key) { const e = qtEd(v); if (Object.prototype.hasOwnProperty.call(e.moods, key)) return qtMoodWordsOf(key, e.moods[key]); const m = qtSavedMood(key); return m ? m.words : ''; }
// What Use in the game would save: a named person whose number differs from the saved one, a mood whose words differ from the saved ones.
function qtEdits(v) {
  const e = qtEd(v), out = { people: [], moods: [] };
  for (const name of Object.keys(e.str)) if (name && e.str[name] !== qtSavedOwn(name)) out.people.push([name, e.str[name]]);
  for (const key of Object.keys(e.moods)) { const m = qtSavedMood(key); if (m && qtMoodWordsOf(key, e.moods[key]) !== m.words) out.moods.push([key, qtMoodWordsOf(key, e.moods[key])]); }
  return out;
}
function qtVoiceLabel(name) {
  const id = qtVoiceFor(name || ''), hit = (qtVoiceOpts.voices || []).find(x => x.id === id);
  return hit ? hit.label : (id || '');
}

function qtDrawHears(v) {
  const h = v.hears;
  const sum = qtButton('qt-sum', '', () => { v.open = !v.open; qtHearsOpen = v.open; mpFoldSet('qt-hears', v.open); mark(); });
  const arrow = qtEl('span', '', '▸');
  sum.append(arrow, qtEl('span', '', 'What the voice hears'));
  if (h.ok) sum.append(qtMoodPill(h.moods || []));
  const edit = qtEl('div', 'qt-edit qt-hears');
  v.boxes = null; v.ui = null;
  if (!h.ok) {
    edit.append(qtRich(qtEl('div', 'qt-why'), h.why || ''));
  } else {
    const e = qtEd(v);
    const parts = h.parts || [{ speaker: v.who || '', words: h.words, how: h.how, takesHow: h.takesHow }];
    const ui = v.ui = { blocks: [], moodRows: [], glob: null, speak: null, use: null, takers: [], sentences: !!h.sentences };
    if (v.sent) edit.append(qtSentSwitch(v));          // (the experiment's switch and where the tags are; not there when the server could not cut the reply)
    parts.forEach((p, i) => { if (p.takesHow) ui.takers.push(i); });          // the speakers whose moods can be picked: one tick column each, numbered when there are two
    const changed = () => { e.touched = true; qtEdState(v); };
    parts.forEach((p, i) => {
      const block = qtEl('div', 'qt-spk'), named = p.speaker || '';
      const head = qtEl('div', 'qt-spkh');
      const sc = qtSpeakerClass(ui, i), who = qtEl('span');
      if (!h.sentences && ui.takers.length > 1 && p.takesHow) who.append(qtEl('span', 'qt-num ' + sc, String(ui.takers.indexOf(i) + 1)));
      if (h.sentences) { who.className = 'qt-whose'; who.append(qtEl('span', 'qt-num ' + sc, String(p.n)), qtEl('span', 'qt-sent', (named && v.parts ? named + ': ' : '') + p.heading)); }
      else who.append(named);
      head.append(who, qtEl('span', 'qt-nb', qtVoiceLabel(named)));
      const words = qtEl('textarea', 'qt-mono');
      words.rows = 5;          /* five lines show by default (director, 2026-12-05); longer scrolls, or the box can be pulled taller */
      words.value = p.words; words.spellcheck = false;
      words.setAttribute('aria-label', (named ? named + ': ' : '') + QT_ED.words);
      words.addEventListener('input', changed);
      const wl = qtEl('label', '', QT_ED.words); wl.append(words);
      if (!p.takesHow) { words.setAttribute('aria-label', 'What the voice hears'); }
      if (named || p.takesHow || h.sentences) block.append(head);
      block.append(p.takesHow ? wl : words);
      const b = { part: p, words: words, how: null, pills: [], line: null, slider: null, val: null, sc: qtSpeakerClass(ui, i) };
      if (p.takesHow) {
        const how = qtEl('textarea', 'qt-mono');
        how.rows = 2;          /* grows with its text (qtFit), up to a cap, then scrolls */
        b.replyKeys = (p.moods || h.moods || []).map(qtMoodKeyOf).filter(Boolean);          // the moods this speaker's line came with (As written)
        if (!e.on[i]) e.on[i] = b.replyKeys.slice();
        how.value = e.hand[i] ? e.handText[i] : qtHowOf(v, b, i); how.spellcheck = false;
        how.addEventListener('input', () => { e.hand[i] = true; e.handText[i] = how.value; qtFit(how); changed(); });          // typed by hand: the text is the player's own; the ticks stay until one is ticked or unticked
        const hl = qtEl('label', '', QT_ED.how); hl.append(how);
        const pills = qtEl('div', 'qt-presets');
        for (const [key, label] of QT_PRESETS) {
          const pill = qtButton('qt-pre', label, () => qtPillPressed(v, i, key));
          pill.dataset.key = key;
          b.pills.push(pill); pills.append(pill);
        }
        b.extra = qtEl('span', 'qt-extra');          // one pill per ticked mood, each with its cross
        pills.append(b.extra);
        const row = qtEl('div', 'qt-slide'), slider = qtEl('input');
        slider.type = 'range'; slider.min = '1'; slider.max = '10'; slider.step = '1'; slider.value = String(h.sentences && e.sstr && e.sstr[i] !== undefined ? e.sstr[i] : qtStrengthNow(v, named));
        slider.setAttribute('aria-label', QT_ED.strength + (named ? ', ' + named : ''));
        const val = qtEl('span', 'qt-val', slider.value);
        slider.addEventListener('input', () => { if (h.sentences) { (e.sstr = e.sstr || {})[i] = Number(slider.value); } else e.str[named] = Number(slider.value); val.textContent = slider.value; changed(); });          // (a sentence's strength is its own, for this test only)
        row.append(qtEl('span', 'qt-slab', QT_ED.strength), qtEl('span', 'qt-nb', QT_ED.subtle), slider, qtEl('span', 'qt-nb', QT_ED.dramatic), val);
        b.line = qtEl('div', 'qt-nb qt-sline');
        b.how = how; b.slider = slider; b.val = val;
        block.append(hl, pills, row, b.line);
      }
      ui.blocks.push(b);
      edit.append(block);
    });
    // How these moods sound: only this reply's moods, each with its words for every voice (a test until Use in the game)
    if (parts.some(p => p.takesHow)) {
      const box = ui.moodBox = qtEl('div', 'qt-moods'), hd = qtEl('div', 'qt-moodhd');
      hd.append(qtEl('span', 'qt-label', QT_ED.moodsHead), qtEl('span', 'qt-nb', QT_ED.forEvery));
      const table = qtEl('table', 'qt-mt'), body = ui.moodBody = qtEl('tbody'), scroll = ui.moodScroll = qtEl('div', 'qt-mtw');          // (a long list scrolls inside its own frame)
      if (ui.takers.length > 1) {          // two speakers: a column each, headed 1 and 2 (matching the number before each name)
        const hr = qtEl('tr'), th = qtEl('th', 'qt-mck');
        ui.takers.forEach((i, n) => th.append(qtEl('span', 'qt-num ' + qtSpeakerClass(ui, i), String(h.sentences ? parts[i].n : n + 1))));
        hr.append(th, qtEl('th'), qtEl('th'), qtEl('th'));
        table.append(qtEl('thead')); table.firstChild.append(hr);
      }
      table.append(body); scroll.append(table);
      const all = qtEl('div', 'qt-nb qt-allmoods');
      all.append(QT_ED.allMoods + ' ', qtButton('qt-link', QT_ED.allMoodsLink, () => {
        showMainTab('voice');
        setTimeout(() => { const el = document.querySelector('.he-moods'); if (el && el.scrollIntoView) el.scrollIntoView({ block: 'start' }); }, 300);
      }));
      box.append(hd, scroll, all);
      edit.append(box);
      qtDrawMoodRows(v);
    }
    v.boxes = h.parts ? { parts: ui.blocks.map(b => ({ words: b.words, how: b.how })) } : { words: ui.blocks[0].words, how: ui.blocks[0].how };
    // The row: the amber count (space always kept), Reset edits (Reset voice on a Recent line), Speak changes, Use in the game
    const row = qtEl('div', 'qt-editrow qt-edacts');
    ui.glob = qtEl('span', 'qt-glob');
    ui.glob.setAttribute('role', 'status');
    const recent = typeof qtRl !== 'undefined' && qtRl.line;
    const resetBtn = qtButton('qt-quiet', recent ? 'Reset voice' : QT_ED.resetEdits, () => {          // (Recent lines: "Reset voice", only this box)
      v.ed = null; v.saveErr = ''; v.boxAsked = false; v.ask = { text: v.reply };
      qtLoadHears(v);
    });
    ui.speak = qtButton('qt-outl', QT_ED.speak, () => {
      v.ask = { exact: h.parts ? ui.blocks.map(b => ({ words: b.words.value, how: b.how ? b.how.value : '' })) : { words: ui.blocks[0].words.value, how: ui.blocks[0].how ? ui.blocks[0].how.value : '' },
                strengths: ui.blocks.map(b => b.slider ? Number(b.slider.value) : null) };          // as written: nothing converts it again; each speaker's strength in this test
      if (h.sentences) Object.assign(v.ask, { bySentence: true, turns: h.parts.map(p => ({ speaker: p.speaker || '' })) });          // (one part per sentence, each in its speaker's voice)
      v.boxWhich = 'speak';
      qtUnlockAudio();
      v.from = qtClickAt;
      v.boxAsked = true;          // (this press is answered in the box too: its button is busy, and a failure is said on its line)
      qtSpeak(v);
    });
    ui.use = qtButton('qt-outl', QT_ED.use, () => qtUseInGame(v));
    if (h.sentences) ui.one = qtButton('qt-outl', QT_ED.speakOne, () => qtSpeakAsOne(v));          // (the same text the old way, to hear the two one after the other)
    row.append(ui.glob, ...(typeof qtRlGiveButtons === 'function' ? qtRlGiveButtons() : []), resetBtn, ...(ui.one ? [ui.one] : []), ui.speak, ui.use);          // Give <NPC> this voice (recent_lines_ui.py)
    edit.append(row);
    qtEdState(v);
  }
  const mark = () => { arrow.textContent = v.open ? '▾' : '▸'; sum.setAttribute('aria-expanded', v.open ? 'true' : 'false'); edit.hidden = !v.open; if (v.open) { qtFitHows(v); qtShowFirstTick(v); } };
  mark();
  v.fold.replaceChildren(sum, edit);
  if (v.open) { qtFitHows(v); qtShowFirstTick(v); }          // (measured only once the box is in the page: a box that is not on screen has no height)
  if (v.ui) v.ui.openFold = () => { v.open = true; mark(); };
  if (qtMoodWanted && v.ui && v.ui.blocks.some(b => b.how)) { const k = qtMoodWanted; qtMoodWanted = ''; qtApplyMood(v, k); }
}

// The parts of the box that follow the edits: each speaker's line under the slider and its lit preset, each mood's Default or Reset, the count, the buttons.
// "How to say it" is a text area that shows its whole text: as tall as the text needs (a few rows at least), up to a cap, and its own scroll beyond that. A box that is closed
// has no height to measure, so it is fitted when it opens.
const QT_HOW_CAP = 200;
function qtFit(ta) {
  if (!ta || !ta.style) return;
  ta.style.height = 'auto';
  const h = ta.scrollHeight || 0;
  if (h) { ta.style.height = Math.min(h + 2, QT_HOW_CAP) + 'px'; ta.style.overflowY = h + 2 > QT_HOW_CAP ? 'auto' : 'hidden'; }
}
// The list opens scrolled so the first ticked mood is in view (a small scroll, never a reorder); once per box, when it is on the page.
function qtShowFirstTick(v) {
  const ui = v.ui;
  if (!ui || ui.shownTick || !ui.moodScroll) return;
  const row = ui.moodRows.find(r => r.ticks.some(t => (' ' + (t.className || '') + ' ').indexOf(' on ') >= 0));
  if (!row || !row.tr || !(row.tr.offsetTop > 0)) return;
  ui.shownTick = true;
  ui.moodScroll.scrollTop = Math.max(0, row.tr.offsetTop - 40);
}
function qtFitHows(v) { if (v.ui) for (const b of v.ui.blocks) if (b.how) qtFit(b.how); }
function qtEdState(v) {
  const ui = v.ui;
  if (!ui) return;
  if (v.open) qtFitHows(v);
  const e = qtEd(v), ed = qtEdits(v), n = ed.people.length + ed.moods.length;
  ui.blocks.forEach((b, i) => {
    qtPillsShow(v, b, i);
    if (!b.line) return;
    if (ui.sentences) { b.line.replaceChildren(); return; }          // (a sentence's strength is only its own, in this test)
    const name = b.part.speaker || '', own = name ? qtOwnNow(v, name) : null;
    if (!name) b.line.replaceChildren(QT_ED.noName);
    else if (own !== null && own !== undefined) b.line.replaceChildren(QT_ED.just.replace('{name}', name) + ' ', qtButton('qt-link', QT_ED.useDefault.replace('{n}', qtEveryone()), () => {
      e.str[name] = null; b.slider.value = String(qtEveryone()); b.val.textContent = b.slider.value; e.touched = true; qtEdState(v);
    }));
    else b.line.replaceChildren(QT_ED.isDefault.replace('{name}', name));
  });
  for (const r of ui.moodRows) {
    r.ticks.forEach((btn, n) => { const on = (e.on[ui.takers[n]] || []).indexOf(r.key) >= 0; btn.classList.toggle('on', on); btn.setAttribute('aria-checked', on ? 'true' : 'false'); btn.textContent = on ? '✓' : ''; });
    const isDefault = qtMoodNow(v, r.key) === r.m.builtIn;
    r.def.hidden = !isDefault; r.reset.hidden = isDefault;
    r.input.classList.toggle('qt-ch', !isDefault);
  }
  const said = v.saveErr || (v.boxAsked && v.state !== 'preparing' ? (v.warn || v.note) : '');          // (the line is always there: a failure of Speak changes or of saving shows in it, nothing moves)
  if (said) ui.glob.replaceChildren(mpWarnEl(said, { tag: 'span' }));
  else ui.glob.textContent = n ? (n === 1 ? QT_ED.one : QT_ED.many.replace('{n}', n)) : '';
  ui.glob.title = said ? '' : ui.glob.textContent;          // (a narrow pane cuts the line with an ellipsis: the whole line on hover)
  ui.speak.className = (e.touched || n) ? '' : 'qt-outl';          // (an outline until something is edited, then the normal filled look)
  ui.use.disabled = !n || !!v.saving;
  const busy = v.boxAsked && v.state === 'preparing';          // Speak changes: busy at once, and not pressable twice
  const busyOne = busy && v.boxWhich === 'one';          // (Speak as one piece: its own button is the busy one)
  const words = QT_WAITING[v.wait] || QT_PREPARING;          // the bar's own words
  if (ui.speakBusy !== busy || ui.busyOne !== busyOne || (busy && ui.busyWords !== words)) {
    ui.speakBusy = busy; ui.busyOne = busyOne; ui.busyWords = words;
    if (busy && !busyOne) ui.speak.replaceChildren(qtEl('span', 'qt-spin'), ' ' + words); else ui.speak.textContent = QT_ED.speak;
    if (ui.one) { if (busyOne) ui.one.replaceChildren(qtEl('span', 'qt-spin'), ' ' + words); else ui.one.textContent = QT_ED.speakOne; }
  }
  ui.speak.disabled = busy;
  if (ui.one) ui.one.disabled = busy;
  for (const b of [ui.speak, ui.one]) if (b && b.classList) b.classList.toggle('qt-waitw', !!(busy && v.waited && (b === ui.one) === busyOne));
}

// A mood's words changed: what the voice hears is asked again with this test's words (shortly after typing stops), and How to say it follows for a speaker on As written
// (or on the preset of that mood).
function qtRehearSoon(v) {
  clearTimeout(v.rehear);
  v.rehear = setTimeout(async () => {
    const moods = qtEd(v).moods, list = h => h.parts || [h];
    const was = v.hears;
    const got = was.sentences ? await Promise.all(qtSentList(v).map(s => qtHears(s.send, moods))) : v.parts ? await Promise.all(v.parts.map(p => qtHears(p.text, moods))) : [await qtHears(v.reply, moods)];
    if (v.hears !== was || !v.ui) return;
    const e = qtEd(v);
    list(was).forEach((p, i) => {
      const g = got[i], b = v.ui.blocks[i];
      if (!g || !g.ok || !b) return;
      p.how = g.how;
      if (!b.how || e.hand[i]) return;
      b.how.value = qtHowOf(v, b, i); qtFit(b.how);
    });
    if (!was.parts) was.how = got[0] && got[0].ok ? got[0].how : was.how;
  }, 500);
}

// Use in the game: the edited strengths for those people and the edited mood words for every line, through the Voice tab's routes. No note when it worked: the count goes.
async function qtUseInGame(v) {
  const ed = qtEdits(v);
  if (!ed.people.length && !ed.moods.length || v.saving) return;
  v.saveErr = '';
  v.saving = true; qtEdState(v);          // (the button is busy until the save has answered)
  try {
    for (const [name, n] of ed.people) qtSaved = await qtPostJson('/config/voice/emotion-people', { name: name, strength: n });
    for (const [key, words] of ed.moods) qtSaved = await qtPostJson('/config/voice/mood-words', { key: key, words: words });
  } catch (err) {
    const why = String((err && err.message) || '');
    v.saveErr = QT_ED.cantSave.replace('{why}', why.indexOf(' · ') > 0 ? why.split(' · ').slice(1).join(' · ') : why);
    await qtLoadSaved();
  }
  v.saving = false;
  for (const s of qtSpoken) qtEdState(s);          // (every reply's count follows what is saved now)
}
// The voice dropped the mood tags to finish the line: the box shows what was really spoken.
function qtShowSpoken(v, words, part) {
  if (!v.boxes || !words) return;
  const box = v.boxes.parts ? v.boxes.parts[part || 0] : v.boxes;
  if (box) box.words.value = words;
}
// ---- Moods mix and match (5.1, design/mockup-moods-fold-and-more.html) ----
// Each speaker's moods that are on (e.on[i], in the order they were turned on) make How to say it, joined exactly as a game line's tags are (voice_engine.direction_from_tags:
// "Speak " + the words joined with ", " + ".", words already said and the weaker of two speeds left out). The quick pills and every mood from More are toggles; As written puts
// back the reply's own moods and Neutral turns them all off. Typing in How to say it keeps the moods but unlights the pills until one is pressed again.
const QT_WEAKER = { 'prosody:speed_slow': 'prosody:speed_very_slow', 'prosody:speed_fast': 'prosody:speed_very_fast' };
const QT_FILLER = ['a', 'an', 'and', 'as', 'if', 'in', 'of', 'the', 'with'];
function qtJoinMoods(keys, wordsOf) {
  const parts = [], said = new Set();
  for (const key of keys) {
    const words = wordsOf(key);
    if (!words || (QT_WEAKER[key] && keys.indexOf(QT_WEAKER[key]) >= 0)) continue;
    const fresh = (String(words).toLowerCase().match(/[a-z]+/g) || []).filter(w => QT_FILLER.indexOf(w) < 0);
    if (fresh.every(w => said.has(w))) continue;
    parts.push(words); fresh.forEach(w => said.add(w));
  }
  return parts.length ? 'Speak ' + parts.join(', ') + '.' : '';
}
function qtSameKeys(a, b) { return a.length === b.length && a.every((k, n) => k === b[n]); }
function qtHowOf(v, b, i) {
  const on = qtEd(v).on[i] || [];
  return qtSameKeys(on, b.replyKeys || []) ? b.part.how : qtJoinMoods(on, key => qtMoodNow(v, key));          // (the reply's own moods: what the voice hears said, word for word)
}
function qtMoodLabel(key) { const hit = QT_MOOD_LABELS.find(x => x[0] === key); return hit ? hit[1] : key; }
function qtSpeakerClass(ui, i) { return ui.takers.indexOf(i) > 0 ? 'qt-s2' : 'qt-s1'; }          // one colour, two looks: speaker 1 solid, speaker 2 an outline
// The ticks are the one truth: ticking or unticking a mood (in the list, or with a pill's cross) rebuilds How to say it from the ticked moods, in the order they were ticked.
// Typing in the box by hand makes the text the player's own; the ticks stay as they are until one is ticked or unticked, which rebuilds the text from the ticks again.
function qtTickMood(v, i, key) {
  const e = qtEd(v), on = e.on[i] || (e.on[i] = []), at = on.indexOf(key);
  if (at >= 0) on.splice(at, 1); else on.push(key);
  e.hand[i] = false;
  qtMoodsChanged(v, i);
}
function qtPillPressed(v, i, key) {
  const e = qtEd(v), b = v.ui.blocks[i];
  if (key === 'as') { e.on[i] = (b.replyKeys || []).slice(); e.hand[i] = false; qtMoodsChanged(v, i); }
  else if (key === 'neutral') { e.on[i] = []; e.hand[i] = false; qtMoodsChanged(v, i); }
  else qtTickMood(v, i, key);
}
function qtMoodsChanged(v, i) {
  const e = qtEd(v), b = v.ui.blocks[i];
  if (b.how) { b.how.value = qtHowOf(v, b, i); qtFit(b.how); }
  e.touched = true;
  qtEdState(v);
}
function qtPillsShow(v, b, i) {
  if (!b.how) return;
  const e = qtEd(v), on = e.on[i] || [], lit = !e.hand[i], asw = qtSameKeys(on, b.replyKeys || []);
  for (const pill of b.pills) {
    const k = pill.dataset.key;
    pill.classList.toggle('on', lit && (k === 'as' ? asw : !on.length && !asw));
  }
  b.extra.replaceChildren(...on.map(k => {
    const x = qtButton('qt-pre on ' + b.sc, qtMoodLabel(k) + ' ×', () => qtTickMood(v, i, k));
    x.setAttribute('aria-label', QT_ED.off.replace('{name}', qtMoodLabel(k)));
    return x;
  }));
}
// Pick moods and edit how they sound: every mood the voice has, a tick box per speaker before its name (a ticked box is a pill under that speaker's How to say it). The rows keep their
// order is always alphabetical by the name shown on the row, ticked or not: nothing moves to the top and a row never jumps under a click.
function qtDrawMoodRows(v) {
  const ui = v.ui;
  if (!ui || !ui.moodBody) return;
  const e = qtEd(v);
  const keys = (((qtSaved && qtSaved.moods) || []).map(m => m.key)).sort((x, y) => qtSavedMood(x).name.localeCompare(qtSavedMood(y).name, 'en', { sensitivity: 'base' }));          // alphabetical by the shown name, ticked or not
  const changed = () => { e.touched = true; qtEdState(v); };
  const many = ui.takers.length > 1;
  ui.moodRows = [];
  const rows = keys.map(key => {
    const m = qtSavedMood(key), tr = qtEl('tr'), input = qtEl('input', 'qt-mono');
    input.value = qtMoodNow(v, key); input.maxLength = 120; input.spellcheck = false; input.setAttribute('aria-label', m.name);
    const right = qtEl('td', 'qt-mr');
    const follow = () => ui.blocks.forEach((b, i) => { if (b.how && !e.hand[i] && (e.on[i] || []).indexOf(key) >= 0 && !qtSameKeys(e.on[i], b.replyKeys || [])) { b.how.value = qtHowOf(v, b, i); qtFit(b.how); } });
    input.addEventListener('input', () => { e.moods[key] = input.value; follow(); changed(); qtRehearSoon(v); });
    const resetBtn = qtButton('qt-link', QT_ED.reset, () => { e.moods[key] = m.builtIn; input.value = m.builtIn; follow(); changed(); qtRehearSoon(v); });
    right.append(qtEl('span', 'qt-nb qt-def', QT_ED.def), resetBtn);
    const name = qtEl('td', 'qt-mn', m.name), cell = qtEl('td'), tickCell = qtEl('td', 'qt-mck');
    const ticks = ui.takers.map((i, n) => {
      const on = (e.on[i] || []).indexOf(key) >= 0;
      const t = qtButton('qt-tk ' + qtSpeakerClass(ui, i) + (on ? ' on' : ''), on ? '✓' : '', () => qtTickMood(v, i, key));
      t.setAttribute('role', 'checkbox'); t.setAttribute('aria-checked', on ? 'true' : 'false');
      t.setAttribute('aria-label', many ? (ui.sentences ? QT_ED.tickForSentence : QT_ED.tickFor).replace('{mood}', m.name).replace('{n}', String(ui.sentences ? v.hears.parts[i].n : n + 1)) : m.name);
      tickCell.append(t);
      return t;
    });
    cell.append(input);
    tr.append(tickCell, name, cell, right);
    ui.moodRows.push({ key: key, tr: tr, input: input, def: right.firstChild, reset: resetBtn, m: m, ticks: ticks });
    return tr;
  });
  ui.moodBody.replaceChildren(...rows);
  ui.moodBox.hidden = !keys.length;
}
// The Voice tab's → (Try it in Quick Test): that mood is turned on for each speaker of the newest reply, its box opened and scrolled to; with no reply yet, once one arrives.
let qtMoodWanted = '';
function qtWantMood(key) {
  const v = qtSpoken.slice().reverse().find(x => x.ui && x.ui.blocks.some(b => b.how) && x.fold && document.body && document.body.contains(x.fold));
  if (!v) { qtMoodWanted = key; return; }
  qtApplyMood(v, key);
}
function qtApplyMood(v, key) {
  const e = qtEd(v);
  v.ui.blocks.forEach((b, i) => {
    if (!b.how) return;
    const on = e.on[i] || (e.on[i] = []);
    if (on.indexOf(key) < 0) on.push(key);
    e.hand[i] = false;
    b.how.value = qtHowOf(v, b, i);
  });
  e.touched = true;
  qtDrawMoodRows(v); qtEdState(v);
  if (v.ui.openFold) v.ui.openFold();
  setTimeout(() => { if (v.fold && v.fold.scrollIntoView) v.fold.scrollIntoView({ block: 'center' }); }, 300);
}
"""

# 5.1: the moods More ▾ offers, grouped, with their names (the 21 emotions, two styles, the speeds and pitches; Whispering stays a quick pill).
import json as _json          # noqa: E402
from voice_engine import DIRECTIONS as _DIRECTIONS, EMOTION_STRENGTH_DEFAULT as _STRENGTH_DEFAULT          # noqa: E402

_SPEED_PITCH = [("prosody:speed_very_slow", "Very slow"), ("prosody:speed_slow", "Slow"), ("prosody:speed_fast", "Fast"), ("prosody:speed_very_fast", "Very fast"),
                ("prosody:pitch_low", "Low pitch"), ("prosody:pitch_high", "High pitch")]
MORE_GROUPS = [("Moods", [(k, k.split(":", 1)[1].replace("_", " ").capitalize()) for k in _DIRECTIONS if k.startswith("emotion:")]),
               ("Styles", [("style:singing", "Singing"), ("style:shouting", "Shouting")]),
               ("Speed and pitch", _SPEED_PITCH)]
_LABELS = [i for _g, items in MORE_GROUPS for i in items] + [("emotion:anger", "Angry"), ("emotion:fear", "Afraid"), ("style:whispering", "Whispering")]
JS = ("const QT_MOOD_LABELS = " + _json.dumps(_LABELS, ensure_ascii=False) + ";\nconst QT_STRENGTH_DEFAULT = " + str(_STRENGTH_DEFAULT) + ";\n" + JS)
