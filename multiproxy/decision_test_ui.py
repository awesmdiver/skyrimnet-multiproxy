"""Quick Test for Quick decisions (Jev) (2026-10-05): a second card on the Quick Test tab, in the Quick Test page's card style (a row of pickers, the scene on the left and the answers on the right, a green
timing line, a red error box). Plain strings spliced into multiproxy.py's page. Everything the server sent goes in with textContent, never as markup.
5.1: a last Scenario, Custom (write your own): the player's own scene and one question, in the chat card's field look; the server checks it again (decision_test.custom_request).
5.1 (2026-12-05, design/mockup-quick-test-redesign-for-review.html): its own page, the same two-pane look as Try a provider. Left: the Scene in a full-size box, the Questions
as a two-column table (the question's name, then its plain question), Send at the right. Right: the Answers as a table (name, the answer in bold, "82% sure" muted at the right)
and the "Answered by" line at the bottom of the pane. Custom's purpose sits in the card's title line (quick_sections_ui.qsPurpose).
5.1 (2026-12-05, design/mockup-quick-decision-page-for-review.html, with Gemini's points): 20 px under the pickers; both panes as tall as the taller one; the Answers header is
Try a provider's Reply header, the measured time a small tag at its right, and the bottom line says only who answered; Send in the shared actions row with the thin line above
it; Custom's "Tests your own scene and question" under the pickers (quick_sections_ui.qsPurpose)."""

CSS = r"""
  /* Quick Test for Quick decisions (2026-10-05) -- dq-* classes; the rest is the chat test's own look */
  .dq-state { white-space:pre-wrap; font-size:0.9rem; line-height:1.55; color:var(--text); background:var(--panel); border:1px solid var(--line); border-radius:7px; padding:10px 13px; min-height:200px;
    max-height:calc(1.55em * 30); overflow-y:auto; overflow-wrap:anywhere }
  .dq-out h4:first-child { margin-top:0 }
  .dq-out h4 { margin:14px 0 6px; font-size:0.78rem; text-transform:uppercase; letter-spacing:0.05em; color:var(--muted) }
  /* (2026-12-05) the Questions and the Answers are both two-or-three-column tables: the name, then the words */
  .dq-qs, .dq-row { display:grid; grid-template-columns:minmax(0, 150px) minmax(0, 1fr) auto; gap:0; align-items:stretch }
  .dq-qs > span, .dq-row > span { padding:7px 12px 7px 0; border-bottom:1px solid var(--line); font-size:0.9rem; overflow-wrap:anywhere }
  .dq-qs { grid-template-columns:minmax(0, 150px) minmax(0, 1fr) }
  .dq-qs .name, .dq-row .name { color:var(--soft) }
  .dq-row .ans { color:var(--text); font-weight:700 }
  .dq-row .conf { color:var(--muted); font-size:0.8rem; text-align:right; white-space:nowrap }
  .dq-acts { justify-content:flex-end; margin-top:auto; padding-top:10px; border-top:1px solid var(--line) }          /* Try a provider's actions row: the thin line above Send */
  .qt-timing.dq-by { margin-top:auto; color:var(--muted); font-size:0.85rem; min-height:1.4em }
  #dqScene { min-height:160px }
  /* (5.1) Scenario sits over the Answers side exactly, like the chat card's Ready-made list; .r2.dq-pick so quick_sections_ui's later .qc-row.r2 doesn't win */
  .qc-row.r2.dq-pick { grid-template-columns:minmax(0, 1fr) minmax(0, 1fr); column-gap:14px; margin-bottom:20px }
  @media (max-width:860px) { .qc-row.r2.dq-pick { grid-template-columns:1fr } }
  /* (5.1) Custom (write your own): the chat card's fields */
  .dq-custom:not([hidden]) { display:flex; flex-direction:column; gap:10px }
  .dq-custom input { width:100%; font-family:system-ui,sans-serif }
  .dq-custom .dq-note { color:var(--muted) }
  .dq-range:not([hidden]) { display:flex; gap:10px }
  .dq-range > div { flex:0 0 7rem }
"""

PANE_HTML = """
    <div class="qc-row r2 dq-pick">
      <div><label class="qc-lab" for="dqWho">Who answers</label><select id="dqWho" onchange="dqShowCost(); dqResetAnswers()"></select></div>
      <div><label class="qc-lab" for="dqScenario">Scenario</label><select id="dqScenario" onchange="dqShowScenario(); dqResetAnswers()"></select></div>
    </div>
    <div class="qc-purp-line" id="qsPurp-decision" hidden></div>
    <div class="qc-split">
      <div class="qc-pane">
        <div class="qt-field" id="dqSceneField"><span class="qt-label">Scene</span><div class="dq-state" id="dqState"></div></div>
        <div class="qt-field" id="dqQsField"><span class="qt-label">Questions</span><div class="dq-qs" id="dqQs"></div></div>
        <div class="dq-custom" id="dqCustom" hidden>
          <div class="qt-field"><label class="qt-label" for="dqScene">Scene</label><textarea id="dqScene" rows="3"></textarea></div>
          <div class="qt-field"><label class="qt-label" for="dqQuestion">Question</label><input id="dqQuestion" type="text"></div>
          <div class="qt-field"><label class="qt-label" for="dqKind">Answer type</label>
            <select id="dqKind" onchange="dqShowKind()"><option value="choice">Pick one</option><option value="score">Score</option><option value="noul">Yes or no</option></select></div>
          <div class="qt-field" id="dqChoicesField"><label class="qt-label" for="dqChoices">Choices <span class="dq-note">(comma-separated)</span></label><input id="dqChoices" type="text" placeholder="attack, flee, surrender"></div>
          <div class="qt-field dq-range" id="dqRangeField" hidden>
            <div><label class="qt-label" for="dqFrom">From</label><input id="dqFrom" type="number" step="1" value="1"></div>
            <div><label class="qt-label" for="dqTo">To</label><input id="dqTo" type="number" step="1" value="10"></div>
          </div>
        </div>
        <div class="purpose-hint" id="dqCost"></div>
        <div class="qc-actions dq-acts"><button onclick="dqSend()" id="dqBtn">Send</button></div>
      </div>
      <div class="qc-pane dq-ans" aria-live="polite">
        <div class="qc-rh"><span>Answers</span><span class="qc-tags" id="dqTags"></span></div>
        <div class="dq-out qc-out" id="dqOut"><div class="qc-empty">The answers show here.</div></div>
        <div class="qt-timing dq-by" id="dqBy"></div>
      </div>
    </div>
"""

JS = r"""// ---------------- Quick Test for Quick decisions ----------------
let dqData = null, dqBusy = false, dqRun = 0;
const DQ_COST = 'This sends one real request.';

async function dqOpened() {
  if (dqBusy) return;
  try { dqData = await (await fetch('/quicktest/decision/options')).json(); } catch (e) { return; }
  const who = $('dqWho'), sc = $('dqScenario');
  const keepWho = who.value, keepSc = sc.value;
  who.replaceChildren(); sc.replaceChildren();
  let firstOn = '';
  for (const c of dqData.choices) {
    const o = document.createElement('option');
    o.value = c.id; o.textContent = c.reason ? (c.name || c.label) + ', ' + (c.short || 'off') : c.label; o.disabled = !!c.reason;
    who.appendChild(o);
    if (!c.reason && !firstOn) firstOn = c.id;
  }
  const keep = dqData.choices.find(c => c.id === keepWho && !c.reason);
  who.value = keep ? keepWho : firstOn;
  for (const s of dqData.scenarios.concat(dqData.custom ? [dqData.custom] : [])) {          // (Custom (write your own) last)
    const o = document.createElement('option');
    o.value = s.id; o.textContent = s.name;
    sc.appendChild(o);
  }
  if (dqData.scenarios.some(s => s.id === keepSc) || (dqData.custom && keepSc === dqData.custom.id)) sc.value = keepSc;
  dqShowScenario(); dqShowCost();
}

function dqIsCustom() { return !!(dqData && dqData.custom) && $('dqScenario').value === dqData.custom.id; }

// A canned scene shows read-only; Custom swaps in the fields (what was typed stays while the page is open).
function dqShowScenario() {
  const custom = dqIsCustom(), s = !custom && dqData && dqData.scenarios.find(x => x.id === $('dqScenario').value);
  $('dqState').textContent = s ? s.state : '';
  $('dqSceneField').hidden = custom; $('dqQsField').hidden = custom; $('dqCustom').hidden = !custom;
  $('dqQs').replaceChildren(...((s && s.questions) || []).flatMap(q => [dqCell('name', q.name), dqCell('', q.text)]));
  if (typeof qsPurpose === 'function') qsPurpose('decision', custom ? dqData.custom.purpose : '');
  dqShowKind();
}

function dqShowKind() {
  const k = $('dqKind').value;
  $('dqChoicesField').hidden = k !== 'choice'; $('dqRangeField').hidden = k !== 'score';
}

function dqCustomBody() {
  return { scene: $('dqScene').value, question: $('dqQuestion').value, kind: $('dqKind').value, choices: $('dqChoices').value, from: $('dqFrom').value, to: $('dqTo').value };
}

// The same checks as the server (decision_test.custom_request), with its words: '' when all is well.
function dqCheck(c) {
  const L = dqData.custom.limits, W = dqData.custom.words, scene = String(c.scene || '').trim(), q = String(c.question || '').trim();
  if (!scene) return W.scene;
  if (scene.length > L.scene) return W.sceneLong;
  if (!q) return W.question;
  if (q.length > L.question) return W.questionLong;
  if (c.kind === 'choice') {
    const p = String(c.choices || '').split(',').map(x => x.trim()).filter(Boolean);
    if (p.length < L.minChoices || p.length > L.maxChoices || new Set(p.map(x => x.toLowerCase())).size !== p.length) return W.choices;
    if (p.some(x => x.length > L.choice)) return W.choiceLong;
  } else if (c.kind === 'score') {
    const whole = v => /^\s*[+-]?\d+\s*$/.test(String(v)) ? parseInt(v, 10) : null, lo = whole(c.from), hi = whole(c.to);
    if (lo === null || hi === null || !(-L.score <= lo && lo < hi && hi <= L.score)) return W.score;
  } else if (c.kind !== 'noul') return W.kind;
  return '';
}

// A check that didn't pass: one warning line where the answers show (that space is always there, so nothing moves).
function dqWarn(text) {
  $('dqOut').replaceChildren(mpWarnEl(text, { role: 'alert' }));
}

// A new "Who answers" or Scenario: the Answers go back to how they start, and answers still on their way are dropped (never drawn).
function dqResetAnswers() {
  dqRun++;
  dqBusy = false; $('dqBtn').disabled = false; $('dqBtn').textContent = 'Send';
  const empty = document.createElement('div'); empty.className = 'qc-empty'; empty.textContent = 'The answers show here.';
  $('dqOut').replaceChildren(empty);
  $('dqBy').textContent = ''; dqSetTime('');
}

// The measured time, a small tag at the right of the Answers header (as Try a provider's Reply header): '' takes it away.
function dqSetTime(text) {
  const host = $('dqTags');
  host.replaceChildren();
  if (text) { const tag = document.createElement('span'); tag.className = 'qc-tag'; tag.textContent = text; host.appendChild(tag); }
}

// A paid choice says so before it runs, and it runs on the button only.
function dqShowCost() {
  const c = dqData && dqData.choices.find(x => x.id === $('dqWho').value);
  $('dqCost').textContent = c && c.paid ? DQ_COST : '';
}

function dqCell(cls, text) { const c = document.createElement('span'); c.className = cls; c.textContent = text; return c; }
// One answer: its name, the answer in bold, and how sure at the right ('' when the answerer gave none).
function dqRow(name, text, conf) {
  const row = document.createElement('div'); row.className = 'dq-row';
  row.append(dqCell('name', name), dqCell('ans', text), dqCell('conf', conf !== null && conf !== undefined ? Math.round(conf * 100) + '% sure' : ''));
  return row;
}

async function dqSend() {
  if (dqBusy || !dqData) return;
  const custom = dqIsCustom(), c = custom ? dqCustomBody() : null;
  if (custom) {
    const bad = dqCheck(c);
    if (bad) { dqRun++; dqWarn(bad); return; }
  }
  const run = ++dqRun, btn = $('dqBtn'), out = $('dqOut');
  dqBusy = true; btn.disabled = true; btn.textContent = 'Waiting…';
  out.replaceChildren(); $('dqBy').textContent = ''; dqSetTime('');
  const typing = document.createElement('div'); typing.className = 'qt-typing'; typing.textContent = 'Waiting for the answers…'; out.appendChild(typing);
  let r;
  try {
    const send = { who: $('dqWho').value, scenario: $('dqScenario').value };
    if (custom) send.custom = c;
    const resp = await fetch(location.origin + '/quicktest/decision', {
      method: 'POST', headers: {'Content-Type': 'application/json', 'X-MultiProxy-Quick-Test': '1'},
      body: JSON.stringify(send),
    });
    r = await resp.json();
    if (!resp.ok) r = {ok: false, error: (r.error && r.error.message) || 'Something went wrong · Something went wrong.', check: custom && resp.status === 400};
  } catch (e) { r = {ok: false, error: e.message}; }
  if (run !== dqRun) return;
  out.replaceChildren();
  if (r.ok) {          // (what was asked is on the left already: the pane holds the answers, and the line saying who answered sits at its bottom)
    for (const a of r.answers) out.appendChild(dqRow(a.name, a.text, a.confidence));
    $('dqBy').textContent = r.by || r.line || '';          // who answered; the time is the tag in the header
    dqSetTime(typeof r.seconds === 'number' ? r.seconds.toFixed(1) + ' s' : '');
  } else if (r.check) {
    dqWarn(r.error);          // (the server's own check refused it: the same one line as the page's)
  } else {
    const turn = document.createElement('div'); turn.className = 'qt-turn error';
    const label = document.createElement('div'); label.className = 'who'; label.textContent = 'Error';
    const body = document.createElement('div'); body.className = 'text'; body.append(...mpWarnNodes(r.error, true));
    if (r.next) { const n = document.createElement('div'); n.append(...(String(r.next).indexOf(' · ') > 0 ? mpWarnNodes(r.next, true) : [String(r.next)])); body.appendChild(n); }          // "Lead-in · details": the lead-in in bold red
    turn.append(label, body); out.appendChild(turn);
  }
  dqBusy = false; btn.disabled = false; btn.textContent = 'Send';
  dqOpened();
}
"""
