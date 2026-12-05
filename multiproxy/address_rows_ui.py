"""Settings > SkyrimNet connection shows every address a player pastes into SkyrimNet (2026-10-03), not only the chat one: Chat (always there), Voice (the OpenAI-Compatible
Endpoint, `.../voice` since 2026-12-01) and Quick decisions (the System One API Endpoint). Voice and Quick decisions come from `GET /config/addresses`, which takes each address from the helper its
own card uses (`voice_wiring.endpoint_address`, `decision_wiring.endpoint_address`): one source, no copy. Until one is set up its row still shows, quieter, with
"Not set up yet" and a link to the tab where it is set up, so the player learns it exists. Plain strings, spliced into multiproxy.py's page.
"""

CSS = r"""
  /* Settings > SkyrimNet connection: the other addresses (2026-10-03) */
  .addr-row { margin-top:14px }
  /* Get connected (2026-11-24): the Name row, the four addresses in a two by two grid of small copy boxes (one column on a narrow window), the default model name, then the task names in a fold */
  .addr-grid { display:grid; grid-template-columns:1fr 1fr; gap:10px; margin:10px 0 }
  .addr-grid > .addr-row, .addr-rows > .addr-row { margin:0; padding:10px 12px; border-radius:8px; background:var(--bg); border:1px solid var(--line); min-width:0 }
  .addr-rows { display:contents }
  .addr-grid .endpoint { overflow-wrap:anywhere; word-break:break-all }
  .addr-grid .endpoint > button, .addr-row .endpoint > button.copy { flex:none; white-space:nowrap }
  .addr-tasks { display:grid; grid-template-columns:1fr 1fr; gap:6px 14px; margin-top:8px }
  .addr-tasks .endpoint { display:flex; justify-content:space-between; align-items:center; gap:10px; margin:0 !important; padding:6px 10px; min-width:0 }
  .addr-tasks .endpoint > span, .addr-tasks .endpoint code { color:var(--text) }
  .addr-tasks .endpoint code { overflow-wrap:anywhere }
  @media (max-width:760px) { .addr-grid, .addr-tasks { grid-template-columns:1fr } }
  .addr-row .endpoint { display:flex; justify-content:space-between; align-items:center; gap:10px }
  /* The "Paste into..." line: the same size as the row's name above it, never larger. */
  .addr-hint { color:var(--muted); font-size:0.8rem; margin-top:4px }
  /* Not set up yet: the same box as the chat address, with the words and a link in place of the address (no grey block, no fading). */
  .addr-row .endpoint .addr-off { color:var(--muted); font-family:system-ui,sans-serif }
"""

JS = r"""// ---------------- Settings > SkyrimNet connection: the voice and quick decisions addresses ----------------
const ADDR_ROWS = [
  { key: 'voice', name: 'Voice', hint: 'In SkyrimNet, open Voice > Text-to-Speech, open OpenAI-Compatible.', tab: 'voice', link: 'Open the Voice tab' },
  { key: 'decisions', name: 'Quick decisions', hint: "Paste into SkyrimNet under AI > Providers, API Endpoint (API Style: System One (TypeSafe)).", tab: 'decisions', link: 'Open the Decisions tab' },
];
function addrRenderRows(data) {
  const host = document.getElementById('addrRows');
  if (!host) return;
  host.replaceChildren();
  // Speech to text: its address never changes, so the row always shows it (only when the read worked); the hint drops "Turn it on first" once the switch is on.
  const rows = ADDR_ROWS.slice();
  const stt = (data || {}).stt;
  if (stt && stt.address) rows.push({ key: 'stt', name: 'Speech to text', always: true,
    hint: 'In SkyrimNet, open Voice > Speech-to-Text, open External Whisper.' + (stt.on ? '' : ' Turn it on first in the Voice tab.') });
  for (const r of rows) {
    const info = r.always ? { setUp: true, address: stt.address } : ((data || {})[r.key] || {});
    const row = document.createElement('div');
    row.className = 'addr-row';
    const name = document.createElement('span');
    name.className = 'label addr-name';
    name.textContent = r.name;
    row.appendChild(name);
    if (info.setUp) {
      const box = document.createElement('div');
      box.className = 'endpoint';
      const span = document.createElement('span');
      span.textContent = info.address;
      const btn = document.createElement('button');
      btn.className = 'copy';
      btn.textContent = 'Copy';
      btn.onclick = () => copyModel(btn, info.address);
      box.append(span, btn);
      row.appendChild(box);
    } else {
      const box = document.createElement('div');
      box.className = 'endpoint';
      const off = document.createElement('span');
      off.className = 'addr-off';
      off.append('Not set up yet. ');
      const a = document.createElement('a');
      a.className = 'hp-link';
      a.textContent = r.link;
      a.onclick = () => showMainTab(r.tab);
      off.appendChild(a);
      box.appendChild(off);
      row.appendChild(box);
    }
    const hint = document.createElement('div');
    hint.className = 'addr-hint';
    hint.textContent = r.hint;
    row.appendChild(hint);
    host.appendChild(row);
  }
}
// Each task's own name (multiproxy/<task>), each with a copy icon: the name to type in SkyrimNet for a task that is set by hand.
function addrCopyIcon() {          // the same two-sheets icon as the Voice tab's copy buttons, built from nodes
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  for (const [k, v] of [['viewBox', '0 0 24 24'], ['width', '16'], ['height', '16'], ['fill', 'none'], ['stroke', 'currentColor'], ['stroke-width', '1.8'], ['stroke-linecap', 'round'], ['stroke-linejoin', 'round'], ['aria-hidden', 'true']]) svg.setAttribute(k, v);
  const r = document.createElementNS(ns, 'rect');
  for (const [k, v] of [['x', '9'], ['y', '9'], ['width', '11'], ['height', '11'], ['rx', '2']]) r.setAttribute(k, v);
  const p = document.createElementNS(ns, 'path');
  p.setAttribute('d', 'M5 15V6a2 2 0 0 1 2-2h9');
  svg.append(r, p);
  return svg;
}
let addrTaskTotal = null;          // how many task names the last read gave (the fold's heading says it)
function addrTaskSummary() { return 'Per-task model overrides' + (!addrTaskTotal ? '' : ' (' + addrTaskTotal + ' tasks)'); }
function addrRenderTaskNames(data) {
  const host = document.getElementById('addrTaskNames');
  if (!host) return;
  host.replaceChildren();
  if ((data || {}).taskNames) addrTaskTotal = data.taskNames.length;
  const sum = document.getElementById('addrTaskSummary');
  if (sum) sum.textContent = addrTaskSummary();
  for (const t of (data || {}).taskNames || []) {
    const row = document.createElement('div');
    row.className = 'endpoint';
    const label = document.createElement('span');
    label.textContent = t.label;
    const code = document.createElement('code');
    code.textContent = t.name;
    const btn = document.createElement('button');
    btn.className = 'vc-copyi';
    btn.title = 'Copy ' + t.name;
    btn.setAttribute('aria-label', 'Copy the name for ' + t.label);
    btn.appendChild(addrCopyIcon());
    btn.onclick = () => { try { navigator.clipboard.writeText(t.name); } catch (e) {} btn.replaceChildren('Copied'); setTimeout(() => btn.replaceChildren(addrCopyIcon()), 1200); };
    const right = document.createElement('span');
    right.style.cssText = 'display:inline-flex;align-items:center;gap:8px';
    right.append(code, btn);
    row.append(label, right);
    host.appendChild(row);
  }
}
async function addrLoad() {
  try { const d = await (await fetch('/config/addresses')).json(); addrRenderRows(d); addrRenderTaskNames(d); }
  catch (e) { addrRenderRows({}); }
}
// (The Settings page draws these rows into #addrRows each time it is drawn and calls addrLoad() itself.)
addrLoad();
"""
