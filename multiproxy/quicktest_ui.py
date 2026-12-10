"""Quick Test's chat, inside the "Reply" pane of the Try a provider card (2026-11-24; until then it opened as a panel over the dashboard).

Send puts the model's answer in the pane beside the prompt, with its total time and token counts as small tags in the pane header. Before the first Send the pane says "The reply shows
here." After the first reply a small box under it takes a next line, so a chat can go on exactly as it did in the panel (the history is kept until the next Send from the left, which
starts a new chat; a reply still on its way to the old chat is dropped; a new Scenario, Provider or Model clears the pane back to its start the same way). Every message carries `X-MultiProxy-Quick-Test: 1` (Routing skips Quick Test). Plain strings in their own file,
spliced into multiproxy.py's page. Everything the person or a provider typed goes in with textContent, never as markup.
"""

CSS = r"""
  /* Quick Test's chat panel (2026-10-03) -- qt-* classes */
  .qt-transcript { overflow-wrap:anywhere }
  .qt-turn { margin-bottom:16px }
  .qt-turn:last-child { margin-bottom:0 }          /* the space between turns, never under the last one: the card's own gap leads to the divider (director, 2026-12-03) */
  .qt-turn .who { font-size:0.75rem; text-transform:uppercase; letter-spacing:0.05em; color:var(--muted); margin-bottom:4px }
  .qt-turn.you .who { color:var(--accent-text) }
  .qt-turn.assistant .who { color:var(--ok-text) }
  .qt-turn.error .who { color:var(--err-text); display:flex; justify-content:space-between; align-items:center }
  .qt-turn .text { white-space:pre-wrap; font-size:0.95rem; line-height:1.6; background:var(--bg); border:1px solid var(--line); border-radius:8px; padding:12px 14px; overflow-wrap:anywhere }
  .qt-turn.you .text { background:color-mix(in srgb, var(--accent) 19%, transparent); border-color:color-mix(in srgb, var(--accent) 25%, transparent) }
  .qt-turn.error .text { background:color-mix(in srgb, var(--err) 14%, transparent); border-color:color-mix(in srgb, var(--err) 45%, transparent); color:color-mix(in srgb, var(--err) 60%, var(--text)) }
  .qt-dismiss { background:transparent; border:none; color:var(--err); font-size:1rem; line-height:1; cursor:pointer; padding:0 4px }
  .qt-dismiss:hover { background:var(--bg) }
  .qt-timing { color:var(--ok-text); font-size:0.75rem }
  .qt-timing .tokens { color:var(--muted); margin-left:6px }
  .qt-composer { display:flex; gap:8px; padding-top:10px; border-top:1px solid var(--line) }
  .qt-composer[hidden] { display:none }
  .qt-composer input { flex:1; min-width:0; background:var(--bg); color:var(--text); border:1px solid var(--line); border-radius:6px; padding:9px 12px; font-family:inherit; font-size:0.9rem }
  .qt-composer input:focus { outline:none; border-color:var(--accent) }
  .qt-composer button { background:var(--accent); color:var(--on-accent); border:none; padding:9px 18px; border-radius:6px; cursor:pointer; font-size:0.85rem; flex:none }
  .qt-composer button:hover { background:var(--accent-hover) }
  .qt-composer button:disabled { background:var(--line); color:var(--muted); cursor:wait }
  .qt-typing { color:var(--muted); font-size:0.85rem; font-style:italic }
  .qt-warm { min-height:1.5em; margin-top:4px; font-style:normal }          /* the "Warming up" line's space is kept while a local model's reply is waited for, so nothing moves (DESIGN.md) */
"""

JS = r"""// ---------------- Quick Test chat, in the Reply pane ----------------
let qtRun = 0;                 // which chat is current; an answer still on its way to an older chat is dropped
let qtMessages = [];
let qtModelId = '';
let qtBusy = false;

function qtAddTurn(who, text) {
  const t = $('qtTranscript');
  const div = document.createElement('div');
  div.className = 'qt-turn ' + who;
  const label = document.createElement('div');
  label.className = 'who';
  label.textContent = who === 'you' ? 'You' : who === 'error' ? 'Error' : (typeof qtRl !== 'undefined' && qtRl.line ? qtRl.line.who : '');          // (a Recent line: who spoke it)
  label.hidden = !label.textContent;          // a model's reply has no label: the Reply header already says what it is (director, 2026-12-05)
  const body = document.createElement('div');
  body.className = 'text';
  if (who === 'error') body.append(...mpWarnNodes(text, true)); else body.textContent = text;          // an error is "Lead-in · details" (steps_ui.py), its lead-in in bold red
  div.appendChild(label);
  div.appendChild(body);
  // An error is never removed by a timer or a refresh: it stays until the player clicks the small x.
  if (who === 'error') {
    const x = document.createElement('button');
    x.className = 'qt-dismiss';
    x.textContent = '×';
    x.title = 'Close error';
    x.setAttribute('aria-label', 'Close error');
    x.onclick = () => div.remove();
    label.appendChild(x);
  }
  t.appendChild(div);
  t.scrollTop = t.scrollHeight;
  return div;
}

function qtSetTags(time, tokens) {
  const host = $('qtTags');
  host.replaceChildren();
  const pill = typeof qtRl !== 'undefined' && qtRl.line && qtRl.fresh ? qtRlPill() : '';          // (a new test reply on a Recent line: the model that made it)
  for (const t of [pill, time, tokens]) {
    if (!t) continue;
    const tag = document.createElement('span'); tag.className = 'qc-tag'; tag.textContent = t; host.appendChild(tag);
  }
}

// A failed turn stays visible in the transcript (added by the caller before this runs) so the conversation's own history is never silently lost, but the failed
// user message itself is popped back out of the history: it was never answered, so the next attempt is a clean new turn.
// A local model on this PC that started (or restarted) and has not finished a reply since: its first reply can be slow, so the wait says so, and the player waits rather than
// restarting MultiProxy (a tester's log, 2026-12-05). The line's space is kept for every local model's wait, so nothing moves when it shows; it goes with the wait.
const QT_WARMING = '⚠️ Warming up · The first reply after a model starts takes longer.';
function qtWarmLine(typing, modelId) {
  if (!String(modelId || '').toLowerCase().startsWith('local/')) return null;
  const line = document.createElement('div');
  line.className = 'qt-warm';
  typing.appendChild(line);
  fetch(location.origin + '/quicktest/warming?model=' + encodeURIComponent(modelId)).then(r => r.json()).then(d => {
    if (d && d.warming && line.isConnected !== false) line.replaceChildren(mpWarnEl(QT_WARMING));
  }).catch(() => {});
  return line;
}

async function qtSendReal(userMsg) {
  const run = qtRun;
  const t = $('qtTranscript'), input = $('qtInput'), btn = $('qtSend'), first = $('testBtn');
  qtMessages.push({role: 'user', content: userMsg});
  qtBusy = true; btn.disabled = true; btn.textContent = 'Waiting…'; first.disabled = true; first.textContent = 'Waiting…';
  const typing = document.createElement('div');
  typing.className = 'qt-typing';
  typing.textContent = 'Assistant is replying...';
  qtWarmLine(typing, qtModelId);
  t.appendChild(typing);
  t.scrollTop = t.scrollHeight;
  // "Show and speak": the voice is read afresh, so the mood instruction fits the voice that will speak. With "Show only" nothing here changes what is sent.
  let speak = false;
  if (qtWantsSpeech()) {
    await qtVoiceRefresh();
    if (run !== qtRun) { typing.remove(); return; }          // (the Reply was cleared while the voice was read)
    speak = !!qtVoiceOpts.setUp;
  }
  const outgoing = qtMessagesFor(qtMessages, speak);
  const start = Date.now();
  // A local backend (Ollama, LM Studio, a program like Codex) that isn't running can leave this in silence for minutes before the server's own timeout, so after a
  // threshold well past a normal working reply (a cold local model measured 14.8 s) the SAME line says what to check.
  const isLocalBackend = qtModelId.startsWith('ollama/') || qtModelId.startsWith('lmstudio/') || qtModelId.startsWith('codex/') || qtModelId.startsWith('geminicli/') || qtModelId.startsWith('grok/');
  const hintTimer = isLocalBackend ? setTimeout(() => {
    const lead = document.createElement('b'); lead.textContent = 'Still waiting';
    typing.replaceChildren(lead, ' If you use Ollama, LM Studio, Codex, or Antigravity, make sure that app is running.');          // a plain status (Gemini's words, 2026-12-04): its lead-in in bold, no amber
  }, 20000) : null;
  const finish = () => {
    if (run !== qtRun) return;
    qtBusy = false; btn.disabled = false; btn.textContent = 'Send'; first.disabled = false; first.textContent = 'Send';
    if (!$('qtComposer').hidden) input.focus();
  };
  try {
    const r = await fetch(location.origin + '/v1/chat/completions', {
      method: 'POST', headers: {'Content-Type': 'application/json', 'X-MultiProxy-Quick-Test': '1'},
      body: JSON.stringify({model: qtModelId, messages: outgoing}),
    });
    const data = await r.json();
    const elapsed = ((Date.now() - start) / 1000).toFixed(1);
    clearTimeout(hintTimer);
    typing.remove();
    if (run !== qtRun) return;
    if (r.ok && data.choices) {
      const reply = data.choices[0].message.content;
      qtMessages.push({role: 'assistant', content: reply});
      const div = qtAddTurn('assistant', speak && qtWantsSpeech() ? qtShownText(reply) : reply);          // (a spoken reply is read without the voice tags; the chat, the voice and the editor keep it as written)
      const tokens = data.usage ? (data.usage.prompt_tokens + ' tokens in / ' + data.usage.completion_tokens + ' tokens out') : '';
      qtSetTags(elapsed + ' s', tokens);
      $('qtComposer').hidden = false;
      if (speak && qtWantsSpeech()) { qtSpeakReply(div, reply); $('qtTranscript').scrollTop = $('qtTranscript').scrollHeight; }
    } else {
      qtMessages.pop();
      const raw = ((data.error && data.error.message) || '').replace(/[.\s]+$/, '');
      // The Help tab has steps for a refused key, a missing sign-in or key, no credit and a program that is not installed; a problem on the provider's side is temporary.
      const helpHasSteps = /key|sign(ed)? in|credit|balance|billing|not installed|didn.t accept/i.test(raw);
      const temporary = r.status >= 500 || r.status === 429 || /temporar|try again|overload|unavailable|timed out|took too long|too busy/i.test(raw);
      const tail = helpHasSteps ? '. See the **Help** tab for steps to fix this.' : temporary ? '. Try again in a moment, or pick another model.' : '.';
      qtAddTurn('error', !raw ? 'Something went wrong · Something went wrong.' : (raw.indexOf(' · ') > 0 ? '' : 'Request failed · ') + raw + tail);          // (the server's words keep their own lead-in)
    }
  } catch (e) {
    clearTimeout(hintTimer);
    typing.remove();
    if (run !== qtRun) return;
    qtMessages.pop();
    if (typeof mpIsGone === 'function' && mpIsGone(e && e.message)) { mpGoneSeen(); qtAddTurn('error', MP_GONE); }          // the same words as the box over the page
    else qtAddTurn('error', 'Request failed · ' + e.message);
  }
  finish();
}

function qtSendTurn() {
  if (qtBusy) return;
  const input = $('qtInput');
  const msg = input.value.trim();
  if (!msg) return;
  qtUnlockAudio();
  qtAddTurn('you', msg);
  input.value = '';
  qtSendReal(msg);
}

function sendQuickTest() {
  if (qtBusy) return;
  const modelSel = $('testModel').value;
  const model = modelSel === '__custom' ? $('customModel').value.trim() : modelSel;
  const sys = $('sysPrompt').value;
  const extra = $('extraContext').value.trim();
  const fullSystem = extra ? sys + '\n\n' + extra : sys;
  const userMsg = $('userMsg').value;

  // A new test is a new chat: the old history, transcript, sound and any reply still on its way are dropped.
  qtClearChat();
  if (typeof qtRlSent === 'function') qtRlSent();          // (from a Recent line: the pane is now a new test reply)
  qtUnlockAudio();
  qtMessages = [{role: 'system', content: fullSystem}];
  qtModelId = model;
  $('qtEmpty').hidden = true;
  qtSendReal(userMsg);
}

// Drops the chat: its history, transcript, sound, time and token tags, the next-line box, and any reply still on its way (it is never drawn).
function qtClearChat() {
  if (typeof qtNote === 'function') qtNote('');          // (a new test, scenario, provider or model: the "model stopped" note has done its job)
  qtNewChat();
  qtRun++;
  qtMessages = [];
  qtBusy = false;
  $('qtTranscript').replaceChildren();
  qtSetTags('', '');
  $('qtComposer').hidden = true;
  $('qtInput').value = '';
  $('qtSend').disabled = false; $('qtSend').textContent = 'Send';
  $('testBtn').textContent = 'Send'; $('testBtn').disabled = $('testProvider').disabled;          // (an old reply on its way no longer holds Send)
}

// A new Scenario, Provider or Model: the Reply goes back to how it starts ("The reply shows here.").
function qtResetReply() {
  if (typeof qtRl !== 'undefined' && qtRl.line) { qtRl.fresh = false; qtRlShowGame(qtRl.line); return; }          // (a Recent line: back to the game's own reply)
  qtClearChat();
  $('qtEmpty').hidden = false;
}

// Enter in the next-line box sends it.
document.addEventListener('keydown', e => {
  if (e.key === 'Enter' && e.target && e.target.id === 'qtInput') { e.preventDefault(); qtSendTurn(); }
});
"""
