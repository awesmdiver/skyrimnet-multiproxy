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
          <div class="qt-vrow">
            <div class="qt-vpicks" id="qtVoicePicks"><div class="qt-vpick"><label class="qt-label" for="qtVoiceSel">Voice</label><select id="qtVoiceSel" onchange="qtVoicePicked(this)"></select></div></div>
            <div class="qt-vhost"><span id="qtVoiceUsing"></span><button type="button" class="qt-chip" onclick="showMainTab('voice')">Open Voice tab →</button></div>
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
  .qt-voicebox { margin-top:auto; padding-top:10px; border-top:1px solid var(--line) }
  .qt-voicebox + .qt-send.voiced { margin-top:0 }
  .qt-voicebox[hidden], .qt-seg[hidden], .qt-vnote[hidden], .qt-say [hidden] { display:none !important }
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
  .qt-why { color:var(--muted); font-size:0.84rem }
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
  const using = $('qtVoiceUsing');
  using.replaceChildren('Using ', qtEl('b', '', (o.program || 'Voice') + (o.device ? ' on ' + o.device : ' (cloud)')));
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
function qtScenarioKey() { const s = $('testScenario'); return s ? String(s.value || '') : ''; }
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
const QT_SOUND_TAG = '(?:<\\|\\s*sfx\\s*:\\s*[a-z_]+\\s*\\|>|\\[\\s*sfx\\s*-\\s*[a-z_]+\\s*\\])';
const QT_SOUND_WORD = '(?:h+a+h*(?:a+h*)*|h+e+h*(?:e+h*)*|h+m+|m{2,}h*|u+h+|u+g+h+|a+h+|a+h+e+m+|a+c+h+o+o+|s+n+i+f+|b+u+r+p+|s+o+b+|w+a+h+)';
const QT_SOUND = new RegExp(QT_SOUND_TAG + QT_SOUND_WORD + "(?![A-Za-z'])[,.!?…~\\-—]*", 'gi');
function qtShownText(reply) {
  const text = String(reply);
  const marked = text.replace(QT_SOUND, '\u0000').replace(QT_TAG, '\u0000');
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
  const v = { reply: reply, host: host, state: 'preparing', times: null, url: '', urls: [], warn: '', note: '', canStart: false, ask: { text: reply }, hears: null, open: false, from: qtClickAt };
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
    nodes.push(mpWarnEl(line, { cls: 'qt-warn-line', role: 'status' }));          // the shared warning line (steps_ui.py): its lead-in in bold amber, the details in plain text
  }
  const bar = qtEl('div', 'qt-bar'), left = qtEl('span', 'qt-barl'), right = qtEl('span', 'qt-bart');
  if (v.state === 'preparing') {
    left.append(qtEl('span', 'qt-spin'), qtEl('span', '', 'Preparing voice...'));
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
  }
  bar.append(left, right);
  nodes.push(bar);
  if (v.streamWhy && (v.state === 'speaking' || v.state === 'ready')) nodes.push(qtStatusLine(qtEl('div', 'qt-why'), v.streamWhy));          // (Streaming voice is chosen, but these pieces were made whole)
  v.top.replaceChildren(...nodes);
}
function qtState(v, state) { v.state = state; qtDrawBar(v); }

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
  qtSpeaking = { v: v, abort: null, audio: null, sources: [], done: false };
  return qtSpeaking;
}
function qtOver(me) {
  if (qtSpeaking !== me) return;
  qtSpeaking = null;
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

async function qtPiecesOf(texts) {
  try {
    const r = await fetch('/quicktest/voice/pieces', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ texts: texts }) });
    const d = r.ok ? await r.json() : null;
    if (d && Array.isArray(d.pieces) && d.pieces.length === texts.length && d.pieces.some(p => p.length)) return d.pieces;
  } catch (e) {}
  return texts.map(t => [t]);          // (no answer: each turn whole, as before)
}

async function qtSpeak(v) {
  const me = qtTake(v);
  v.warn = ''; v.note = ''; v.times = null;
  qtDropSound(v);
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
  const turns = qtTurns(v), exacts = v.ask.exact ? [].concat(v.ask.exact) : null;
  const split = await qtPiecesOf(exacts ? exacts.map(e => e.words) : turns.map(t => t.text));
  if (qtSpeaking !== me) return;
  const asks = [];
  split.forEach((pieces, i) => {
    const voice = qtVoiceFor(turns[i] ? turns[i].speaker : '');
    for (const piece of pieces) asks.push({ turn: i, body: Object.assign({ voice: voice }, exacts ? { exact: { words: piece, how: exacts[i].how } } : { text: piece }) });
  });
  const player = qtPlayer(me, v, since), urls = [], spoken = split.map(() => []);
  let failed = 0, firstProblem = '';
  for (const ask of asks) {
    const got = await qtFetchPiece(me, ask.body, player);          // (one at a time: the voice speaks one line at a time anyway)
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
  if (!urls.length) { qtFail(me, v, firstProblem || QT_NO_REACH); return; }
  v.urls = urls;
  if (failed) v.warn = QT_PIECE_FAILED;
  spoken.forEach((words, i) => { if (words.length && words.every(w => w)) qtShowSpoken(v, words.join(' '), i); });          // (the voice dropped the tags of every piece)
  v.times = Object.assign(v.times || {}, { whole: since() });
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
    if (!me.sources.length) { if (v.times) delete v.times.first; qtOver(me); return; }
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
  v.warn = message;
  qtState(v, 'error');
}

async function qtShowStopped(me, v, message) {
  const o = await qtVoiceRefresh();
  if (qtSpeaking !== me) return;
  if (o.starting) { qtWaitThenSpeak(me, v); return; }
  qtSpeaking = null;
  v.warn = message || o.problem;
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
  qtState(v, 'preparing');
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
  while (qtSpeaking === me) {
    const ask = startAsk ? startAsk() : { answered: true, why: '' };
    if (ask.why) { qtCannotStart(me, v, ask.why); return; }
    const o = await qtVoiceRefresh();
    if (qtSpeaking !== me) return;
    if (o.ready) { qtSpeak(v); return; }
    const failed = o.state === 'died' || o.state === 'error';
    idle = ask.answered && !o.starting ? idle + 1 : 0;
    if (ask.answered && (failed || idle >= 3)) { qtCannotStart(me, v, o.detail || o.problem || QT_NOT_STARTED); return; }
    if (Date.now() - began > QT_START_WAIT_MS) { qtCannotStart(me, v, o.detail || QT_NOT_STARTED); return; }
    await new Promise(done => setTimeout(done, 1000));
  }
}
function qtCannotStart(me, v, why) {
  if (qtSpeaking !== me) return;
  qtSpeaking = null;
  v.warn = why;
  v.canStart = !!qtVoiceOpts.canStart;
  qtState(v, 'stopped');
}

// ---- What the voice hears ----
function qtMoodTag(moods) {
  if (!moods.length) return 'No moods';
  if (moods.length === 1) return 'Mood: ' + moods[0];
  return 'Moods: ' + moods[0] + ', ' + moods[1] + (moods.length > 2 ? ' +' + (moods.length - 2) : '');
}

async function qtHears(text) {
  try {
    const r = await fetch('/quicktest/voice/hears', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text: text }) });
    if (r.ok) return await r.json();
  } catch (e) {}
  return { ok: false, why: QT_NO_REACH };
}

async function qtLoadHears(v) {
  let got;
  if (!v.parts) {
    got = await qtHears(v.reply);
  } else {          // (a two-speaker reply: what the voice hears for each speaker's turn, with the speaker's name)
    const each = await Promise.all(v.parts.map(p => qtHears(p.text)));
    const bad = each.find(h => !h.ok);
    const moods = [];
    for (const h of each) for (const m of h.moods || []) if (moods.indexOf(m) < 0) moods.push(m);
    got = bad || { ok: true, moods: moods, parts: each.map((h, i) => Object.assign({ speaker: v.parts[i].speaker }, h)) };
  }
  v.hears = got;
  qtDrawHears(v);
}

function qtDrawHears(v) {
  const h = v.hears;
  const sum = qtButton('qt-sum', '', () => { v.open = !v.open; mark(); });
  const arrow = qtEl('span', '', '▸');
  sum.append(arrow, qtEl('span', '', 'What the voice hears'));
  if (h.ok) sum.append(qtEl('span', 'qt-mtag', qtMoodTag(h.moods || [])));
  const edit = qtEl('div', 'qt-edit');
  v.boxes = null;
  if (!h.ok) {
    edit.append(qtRich(qtEl('div', 'qt-why'), h.why || ''));
  } else if (h.parts) {          // (two speakers: each turn under its speaker's name)
    const boxes = h.parts.map(p => {
      const words = qtEl('textarea');
      words.rows = 2; words.value = p.words; words.spellcheck = false;
      const a = qtEl('label', '', p.speaker);
      a.append(words);
      edit.append(a);
      let how = null;
      if (p.takesHow) {
        how = qtEl('input');
        how.value = p.how; how.spellcheck = false;
        const b = qtEl('label', '', 'How to say it');
        b.append(how);
        edit.append(b);
      }
      return { words: words, how: how };
    });
    v.boxes = { parts: boxes };
    const row = qtEl('div', 'qt-editrow');
    row.append(qtButton('', 'Speak changes', () => {
      v.ask = { exact: boxes.map(b => ({ words: b.words.value, how: b.how ? b.how.value : '' })) };          // as written: nothing converts it again
      qtUnlockAudio();
      v.from = qtClickAt;
      qtSpeak(v);
    }), qtButton('qt-quiet', 'Reset', () => {
      boxes.forEach((b, i) => { b.words.value = h.parts[i].words; if (b.how) b.how.value = h.parts[i].how; });
      v.ask = { text: v.reply };
    }));
    edit.append(row);
  } else {
    const words = qtEl('textarea');
    words.rows = 3; words.value = h.words; words.spellcheck = false;
    let how = null;
    if (h.takesHow) {
      how = qtEl('input');
      how.value = h.how; how.spellcheck = false;
      const a = qtEl('label', '', 'Words'), b = qtEl('label', '', 'How to say it');
      a.append(words); b.append(how);
      edit.append(a, b);
    } else {
      words.setAttribute('aria-label', 'What the voice hears');
      edit.append(words);
    }
    v.boxes = { words: words, how: how };
    const row = qtEl('div', 'qt-editrow');
    row.append(qtButton('', 'Speak changes', () => {
      v.ask = { exact: { words: words.value, how: how ? how.value : '' } };          // as written: nothing converts it again
      qtUnlockAudio();
      v.from = qtClickAt;
      qtSpeak(v);
    }), qtButton('qt-quiet', 'Reset', () => {
      words.value = h.words;
      if (how) how.value = h.how;
      v.ask = { text: v.reply };
    }));
    edit.append(row);
  }
  const mark = () => { arrow.textContent = v.open ? '▾' : '▸'; sum.setAttribute('aria-expanded', v.open ? 'true' : 'false'); edit.hidden = !v.open; };
  mark();
  v.fold.replaceChildren(sum, edit);
}
// The voice dropped the mood tags to finish the line: the box shows what was really spoken.
function qtShowSpoken(v, words, part) {
  if (!v.boxes || !words) return;
  const box = v.boxes.parts ? v.boxes.parts[part || 0] : v.boxes;
  if (box) box.words.value = words;
}
"""
