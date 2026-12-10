"""Check it like SkyrimNet (2026-10-25): the third card on the Quick Test tab (as laid out in design/mockup-quick-test-page.html, 2026-11-24). Plain strings spliced into
multiproxy.py's page. Everything the server sent goes in with textContent, never as markup.

The check runs only on the button. The page asks the server for one part at a time ("one", "busy", "actions") and fills each line as it lands, so a person sees
progress without a bar the server could not honestly fill. A key or payment problem stops the check and shows the reason.
"""

CSS = r"""
  /* Check it like SkyrimNet (2026-10-25) -- ck-* classes; the steps box, labels and muted lines are the page's own */
  /* 5.1 (design/mockup-check-it-like-skyrimnet-for-review.html, Option B): Provider and Model over two panes, the check on the left, your own play on the right */
  .ck-pick { margin-bottom:20px }
  .ck-buttons { display:flex; flex-wrap:wrap; align-items:center; justify-content:flex-end; gap:8px }
  .ck-cost { margin:-4px 0 0; text-align:right }          /* the cost line sits under the buttons: nothing above them */
  .ck-table { font-size:0.9rem }
  .ck-head, .ck-line { display:grid; grid-template-columns:minmax(0, 1fr) minmax(0, 1fr) auto; gap:12px; padding:7px 0; border-bottom:1px solid var(--line) }
  .ck-head { font-size:0.75rem; text-transform:uppercase; letter-spacing:0.05em; color:var(--muted) }
  .ck-line .what { color:var(--soft) }
  .ck-line .num, .ck-head .num { text-align:right; color:var(--soft); white-space:nowrap; font-variant-numeric:tabular-nums }          /* figures never wrap */
  .ck-dec .ck-head, .ck-dec .ck-line { grid-template-columns:minmax(0, 1.6fr) minmax(0, 1fr) auto auto }
  .ck-state { display:flex; align-items:center; gap:8px; overflow-wrap:anywhere }
  .ck-state .dot { flex:none }
  .ck-warn { color:var(--warn) }
  .ck-sub { margin:8px 0 0; font-size:0.78rem; text-transform:uppercase; letter-spacing:0.05em; color:var(--muted) }
  /* "From your own play": the right pane, the other pages' pane header, right-aligned figures; a count above zero is amber, a zero is faded; the top ten jobs, the rest behind a button */
  .ck-own { width:100%; border-collapse:collapse; font-variant-numeric:tabular-nums }
  .ck-own th { color:var(--muted); font-size:0.7rem; font-weight:600; text-transform:uppercase; letter-spacing:0.06em; padding:7px 8px; text-align:left; border-bottom:1px solid var(--line) }
  .ck-own td { padding:8px; border-bottom:1px solid var(--line); font-size:0.86rem; overflow-wrap:anywhere }
  .ck-own th:first-child, .ck-own td:first-child { padding-left:0 }
  .ck-own th:last-child, .ck-own td:last-child { padding-right:0 }
  .ck-own th.num, .ck-own td.num { text-align:right }
  .ck-own td.num { white-space:nowrap; overflow-wrap:normal }
  .ck-own tbody tr:hover td { background:color-mix(in srgb, var(--text) 4%, transparent) }
  .ck-own td.ck-zero { color:var(--muted); opacity:0.55 }
  .ck-own td.ck-amber { color:var(--warn-text); font-weight:600 }
  .ck-own[hidden] { display:none }
  .ck-foot { margin-top:auto; display:flex; justify-content:space-between; align-items:center; gap:10px; color:var(--muted); font-size:0.8rem }          /* pinned to the bottom of the pane */
  .ck-foot[hidden] { display:none }
  .ck-foot button { padding:5px 12px }
  @media (max-width:700px) { .ck-head { display:none } .ck-line, .ck-dec .ck-line { grid-template-columns:1fr } .ck-line .num { text-align:left } .ck-own { display:block; overflow-x:auto } }
"""

PANE_HTML = """
    <div class="qc-row r2 ck-pick" style="grid-template-columns:1fr 1fr">
      <div><label class="qc-lab" for="ckProvider">Provider</label><select id="ckProvider" onchange="ckFillModels()"></select></div>
      <div><label class="qc-lab" for="ckModel">Model</label><select id="ckModel"></select></div>
    </div>
    <div class="qc-split">
      <div class="qc-pane">
        <div class="ck-buttons">
          <button class="ghost" onclick="ckRunDecision()" id="ckDecBtn" hidden>Check my decision model</button>
          <button onclick="ckRun()" id="ckBtn">Check it</button>
        </div>
        <div class="purpose-hint ck-cost" id="ckCost"></div>
        <div class="ck-table" id="ckTable" hidden>
          <div class="ck-head"><span>What was checked</span><span>Result</span><span class="num">Numbers</span></div>
          <div id="ckLines"></div>
          <div class="ck-warn" id="ckStopped" style="margin-top:10px" hidden></div>
          <div class="purpose-hint" style="margin-top:10px">The sample prompts are built in. They are shaped like the game's, but they are not your game.</div>
        </div>
        <div id="ckDecision" hidden>
          <h4 class="ck-sub">Check my decision model</h4>
          <div class="ck-table ck-dec">
            <div class="ck-head"><span>Sample question</span><span>Answer</span><span class="num">Confidence</span><span class="num">Time</span></div>
            <div id="ckDecLines"></div>
          </div>
          <div class="ck-warn" id="ckDecError" style="margin-top:10px" hidden></div>
          <div class="purpose-hint" style="margin-top:10px">The expected answers are built in. A warning appears if the model gives a different answer.</div>
        </div>
      </div>
      <div class="qc-pane" id="ckOwn">
        <div class="qc-rh"><span>From your own play (last 7 days)</span></div>
        <div class="qc-empty" id="ckOwnEmpty">Your own play shows here once SkyrimNet sends lines.</div>
        <table class="ck-own" id="ckOwnTable" hidden>
          <thead><tr><th>Job</th><th class="num">Replies</th><th class="num">Fine</th><th class="num">Repaired</th><th class="num">Asked again</th><th class="num">Longest wait in line</th></tr></thead>
          <tbody id="ckOwnLines"></tbody>
        </table>
        <div class="ck-foot" id="ckOwnFoot" hidden><span id="ckOwnCount"></span><button class="ghost" id="ckOwnMore" onclick="ckToggleOwn()"></button></div>
      </div>
    </div>
"""

JS = r"""// ---------------- Check it like SkyrimNet ----------------
let ckData = null, ckBusy = false, ckRunId = 0, ckOwnAll = false;
const CK_OWN_TOP = 10;          // the jobs shown before "Show all" (5.1: ten, with the pane to itself)
const CK_PARTS = [['one', 'One at a time'], ['busy', 'A busy room (6 at once)'], ['actions', 'Actions (10 sample commands)']];

function ckEl(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}
function ckSecs(s) { return s >= 10 ? Math.round(s) + ' s' : s.toFixed(1) + ' s'; }
function ckMs(s) { return s < 1 ? Math.round(s * 1000) + ' ms' : s.toFixed(1) + ' s'; }

// The model picker is Quick Test's own list: the providers that can answer now, and the chat models each one offers.
function ckFillProviders() {
  const sel = $('ckProvider'), keep = sel.value;
  const list = PROVIDERS.filter(chatUsable);
  sel.replaceChildren();
  if (!list.length) {
    const o = document.createElement('option'); o.value = ''; o.textContent = 'No providers set up yet. Go to the Providers tab to add one first.'; sel.appendChild(o);
  }
  for (const p of list) { const o = document.createElement('option'); o.value = p.id; o.textContent = p.name; sel.appendChild(o); }
  sel.disabled = !list.length;
  if (list.some(p => p.id === keep)) sel.value = keep;
  ckFillModels();
}

function ckFillModels() {
  const p = byId($('ckProvider').value), sel = $('ckModel'), keep = sel.value;
  sel.replaceChildren();
  if (!p) { sel.disabled = true; $('ckBtn').disabled = true; return; }
  for (const [mid, name] of chatModels(p)) {
    const o = document.createElement('option'); o.value = mid; o.textContent = name; sel.appendChild(o);
  }
  sel.disabled = !sel.options.length;
  if (keep && sel.querySelector('option[value="' + CSS.escape(keep) + '"]')) sel.value = keep;
  $('ckBtn').disabled = ckBusy || !sel.options.length;
}

async function ckOpened() {
  if (ckBusy) return;
  ckFillProviders();
  try { ckData = await (await fetch('/quicktest/check/options')).json(); } catch (e) { return; }
  $('ckCost').textContent = 'A check sends about 20 short requests to your chosen model.';
  $('ckDecBtn').hidden = !ckData.decision;
  ckDrawOwn();
}

// "From your own play": a table of jobs, the top ten and a footer with a button for the rest. A count above zero in Repaired or Asked again is amber, a zero is faded.
function ckCell(cls, text) { const td = ckEl('td', cls, text); return td; }
function ckCount(n) { return ckCell('num ' + (n > 0 ? 'ck-amber' : 'ck-zero'), String(n)); }
function ckDrawOwn() {
  const rows = (ckData && ckData.own) || [], body = $('ckOwnLines'), foot = $('ckOwnFoot');
  body.replaceChildren();
  const shown = ckOwnAll ? rows : rows.slice(0, CK_OWN_TOP);
  for (const a of shown) {
    const tr = document.createElement('tr');
    tr.append(ckCell('what', a.job), ckCell('num', String(a.replies)), ckCell('num', String(a.fine)), ckCount(a.repaired), ckCount(a.asked_again),
              ckCell('num', a.longest_wait === null ? '-' : ckSecs(a.longest_wait)));
    body.appendChild(tr);
  }
  $('ckOwnTable').hidden = !rows.length; $('ckOwnEmpty').hidden = !!rows.length;          // (no play yet: one muted line, and the pane stays so nothing jumps)
  foot.hidden = rows.length <= CK_OWN_TOP;
  if (!foot.hidden) {
    $('ckOwnCount').textContent = ckOwnAll ? 'Showing all ' + rows.length + ' jobs' : 'Showing the top ' + CK_OWN_TOP + ' of ' + rows.length + ' jobs';
    $('ckOwnMore').textContent = ckOwnAll ? 'Show fewer' : 'Show all ' + rows.length + ' jobs';
  }
}
function ckToggleOwn() { ckOwnAll = !ckOwnAll; ckDrawOwn(); }

// One result line: a dot, then the words. A green line says "Fine"; anything else is amber words beside the amber dot, no warning sign (DESIGN.md: a dot or a ⚠️, never both).
// Words in a row: "Lead-in · details" draws its lead-in in bold (steps_ui.py mpWarnText), anything else as plain text.
function ckWords(el, text) { const s = String(text); const sign = s.indexOf('⚠️ ') === 0 ? '⚠️ ' : ''; const t = s.slice(sign.length); if (t.indexOf(' · ') > 0) el.innerHTML = mpEsc(sign) + mpWarnText(t); else el.textContent = s; return el; }
function ckLine(name, state, text, numbers) {
  const row = ckEl('div', 'ck-line');
  const s = ckEl('span', 'ck-state');
  if (state === null) {
    s.append(ckEl('span', 'dot off'), ckEl('span', '', text));
  } else {
    s.append(ckEl('span', 'dot ' + ({green: 'ok', amber: 'warn', red: 'bad'}[state])), state === 'green' ? ckEl('span', '', text) : ckWords(ckEl('span', 'ck-warn'), text));
  }
  row.append(ckEl('span', 'what', name), s, ckEl('span', 'num', numbers || ''));
  return row;
}

function ckPartWords(part, r) {
  if (part === 'one') {
    const nums = (r.answered === r.total ? r.answered + ' answers' : r.answered + ' of ' + r.total + ' answered') + (r.slowest === null ? '' : ', slowest ' + ckSecs(r.slowest));
    return [r.state === 'green' ? 'Fine' : r.state === 'amber' ? 'Some failed to answer' : 'None answered', nums];
  }
  if (part === 'busy') {
    const bits = [];
    if (r.slowest !== null) bits.push('slowest ' + ckSecs(r.slowest));
    if (r.answered < r.total) bits.push(r.answered + ' of ' + r.total + ' answered');
    bits.push(r.waited ? r.waited + ' had to wait' : 'none had to wait');
    const slow = r.slowest !== null && r.slowest > ckData.slow;
    return [r.state === 'green' ? 'Fine' : r.state === 'red' ? 'None answered' : slow ? 'Slow when busy' : 'Some failed to answer', bits.join(', ')];
  }
  return [r.state === 'green' ? 'Fine' : 'Some answers unusable · ' + r.usable + ' of ' + r.total + ' were usable.',
          r.repaired ? r.repaired + ' needed repair' : (r.state === 'green' ? '' : r.total - r.usable + ' were unusable')];
}

async function ckRun() {
  if (ckBusy || !ckData) return;
  const model = $('ckModel').value;
  if (!model) return;
  const run = ++ckRunId;
  ckBusy = true; $('ckBtn').disabled = true; $('ckDecBtn').disabled = true; $('ckBtn').textContent = 'Checking…';
  const lines = $('ckLines'); lines.replaceChildren();
  $('ckTable').hidden = false; $('ckStopped').hidden = true;
  let stopped = null;
  for (const [part, name] of CK_PARTS) {
    if (stopped) break;
    const pending = ckLine(name, null, 'Checking…', '');
    lines.appendChild(pending);
    let r;
    try {
      const resp = await fetch(location.origin + '/quicktest/check', {
        method: 'POST', headers: {'Content-Type': 'application/json', 'X-MultiProxy-Quick-Test': '1', 'X-MultiProxy': '1'},
        body: JSON.stringify({model: model, part: part}),
      });
      r = await resp.json();
      if (!resp.ok) r = {error: (r.error && r.error.message) || 'Check stopped · Something went wrong.', total: 0, state: null};
    } catch (e) { r = {error: e.message, total: 0, state: null}; }
    if (run !== ckRunId) return;
    if (r.stopped) { stopped = r.stopped; pending.remove(); break; }
    if (!r.total || r.state === null) { pending.remove(); stopped = r.error || 'Check stopped · The model didn\'t answer.'; break; }
    const [words, nums] = ckPartWords(part, r);
    pending.replaceWith(ckLine(name, r.state, words, nums));
    if (r.error) { stopped = r.error; }
  }
  if (stopped) { $('ckStopped').innerHTML = mpWarn(stopped.indexOf(' · ') > 0 ? stopped : 'Check stopped · The check stopped: ' + stopped.replace(/[.\s]+$/, '') + '.', { tag: 'span' }); $('ckStopped').hidden = false; }          // (words with their own lead-in keep it)
  ckBusy = false; $('ckBtn').disabled = false; $('ckDecBtn').disabled = false; $('ckBtn').textContent = 'Check it';
  ckOpened();
}

async function ckRunDecision() {
  if (ckBusy) return;
  ckBusy = true; $('ckBtn').disabled = true; $('ckDecBtn').disabled = true; $('ckDecBtn').textContent = 'Checking…';
  $('ckDecision').hidden = false; $('ckDecError').hidden = true;
  const lines = $('ckDecLines'); lines.replaceChildren();
  let r;
  try {
    const resp = await fetch(location.origin + '/quicktest/check/decision', {
      method: 'POST', headers: {'Content-Type': 'application/json', 'X-MultiProxy-Quick-Test': '1', 'X-MultiProxy': '1'}, body: '{}',
    });
    r = await resp.json();
    if (!resp.ok) r = {ok: false, error: (r.error && r.error.message) || 'Something went wrong · Something went wrong.'};
  } catch (e) { r = {ok: false, error: e.message}; }
  if (r.ok) {
    for (const d of r.rows) {
      const row = ckEl('div', 'ck-line');
      const s = ckEl('span', 'ck-state');
      if (d.answer === null) {
        s.append(ckEl('span', 'dot warn'), ckEl('span', 'ck-warn', 'No answer'));
      } else if (d.as_expected) {
        s.append(ckEl('span', '', d.answer));
      } else {
        s.append(ckEl('span', 'dot warn'), ckWords(ckEl('span', 'ck-warn'), 'Unexpected answer · ' + d.answer));
      }
      row.append(ckEl('span', 'what', d.name), s, ckEl('span', 'num', d.confidence === null ? '-' : Math.round(d.confidence * 100) + '%'), ckEl('span', 'num', ckMs(d.seconds)));
      lines.appendChild(row);
    }
  } else {
    $('ckDecError').innerHTML = mpWarn(String(r.error).indexOf(' · ') > 0 ? r.error : 'Decision check failed · ' + r.error, { tag: 'span' }); $('ckDecError').hidden = false;
  }
  ckBusy = false; $('ckBtn').disabled = false; $('ckDecBtn').disabled = false; $('ckDecBtn').textContent = 'Check my decision model';
}
"""
