"""Your own provider on the Providers page (2026-12-05), built to design/mockup-your-own-provider.html (Version 1, approved).

Any service that speaks OpenAI's shape, from a name, a web address and a key. A **+ Custom provider** button in the card's header opens an empty card; each saved one is
its own chip (an entry of PROVIDERS with `own: true`, made by `_ks_entry` in multiproxy.py). The card is the key providers' card with two more boxes: the same head, the same
"How to set it up" fold, the same Models strip and rows (providers_page_ui.py), and ONE reserved line under the boxes for "checking" and the two warnings, so nothing below moves.

Plain strings spliced into multiproxy.py's page (so no doubled braces). Every on-screen word is in WORDS (placeholder copy: the design side runs a Gemini pass on it).
"""
import json

WORDS = {
    "add": "+ Custom provider",
    "addTitle": "Add your own provider",
    "sub": "Any service that works like OpenAI's: a web address and a key.",
    "group": "With a key",
    "steps": [
        "Find the API address and key on the service's website. Look for <b>OpenAI-compatible</b>.",
        "Give it a short name, then paste the address and key.",
        "Press <b>Save</b>.",
    ],
    "foot": "(More in Help)",
    "name": "Name", "address": "Web address", "key": "Key",
    "namePh": "Together AI (example)",
    "addressPh": "https://api.together.xyz/v1 (example)",
    "keyPh": "Paste your key",
    "keyKept": "Key saved",
    "prefixHint": "Models show as {prefix}.",
    "ready": "Ready", "notReached": "Not reached", "notAccepted": "Key not accepted", "checking": "Checking…",
    "asking": "MultiProxy is asking {name} if the key works.",
    "save": "Save", "replace": "Replace", "remove": "Remove", "saving": "Saving…",
    "suggest": "Your service doesn't work like OpenAI's?",
    "suggestLink": "Suggest it on GitHub ›",
}
# The public repo's own feature-request form (2026-12-05). Nothing about the player goes in the address: only the start of the title.
SUGGEST_URL = "https://github.com/awesmdiver/skyrimnet-multiproxy/issues/new?template=feature_request.yml&title=New%20provider%3A%20"

CSS = r"""
  /* Your own provider (own_provider_ui.py): the add button beside the Show control (its size and corner), the three boxes, the one reserved line */
  button.own-add { background:color-mix(in srgb, var(--text) 6%, var(--bg)); color:var(--text); border:1px solid var(--line); border-radius:6px; padding:3px 12px; font-size:0.82rem; cursor:pointer }
  button.own-add:hover { background:color-mix(in srgb, var(--text) 8%, var(--bg)); border-color:color-mix(in srgb, var(--accent) 60%, var(--line)); color:var(--text) }
  button.own-add.active { border-color:var(--accent); background:color-mix(in srgb, var(--accent) 16%, var(--bg)) }
  .own-form { display:grid; grid-template-columns:150px minmax(0,1fr); gap:8px 12px; align-items:center; margin-top:14px }
  .own-form label { color:var(--soft); font-size:0.9rem }
  .own-form input { width:100%; min-width:0 }
  .own-hint { grid-column:2; color:var(--muted); font-size:0.82rem; margin-top:-4px }
  .own-hint code { font-size:0.86em; color:var(--accent-text) }
  .own-acts { grid-column:2; display:flex; gap:8px; margin-top:4px }
  .own-suggest { color:var(--muted); font-size:0.85rem; margin:14px 2px 0 }          /* the card's last line, always there: nothing moves */
  .own-suggest a { color:var(--accent-text); font-weight:600; text-decoration:none }
  .own-suggest a:hover { text-decoration:underline }
  .own-line { min-height:26px; margin-top:8px; font-size:0.88rem; color:var(--soft); display:flex; gap:8px; align-items:center }
  @media (max-width:640px) { .own-form { grid-template-columns:1fr } .own-hint, .own-acts { grid-column:1 } }
"""

JS = r"""// ---------------- Your own provider (own_provider_ui.py) ----------------
const OWN = __WORDS__;
const OWN_SUGGEST_URL = __SUGGEST__;
// The card's last line: a service that doesn't work like OpenAI's can be asked for on GitHub (a new tab, like the page's other outside links).
function ownSuggestHTML() {
  return '<p class="own-suggest" id="ownSuggest">' + esc(OWN.suggest) + ' <a href="' + esc(OWN_SUGGEST_URL) + '" target="_blank" rel="noopener">' + esc(OWN.suggestLink) + '</a></p>';
}
const OWN_NEW_ID = 'own-new';
const OWN_NEW = { id: OWN_NEW_ID, own: true, isNew: true, group: 'key', pill: OWN.addTitle, name: OWN.addTitle, state: 'off', status: '', models: [], hasKey: false, testable: false, any: null, live: false };
const ownBusy = {};                       // provider -> true while its boxes are being saved and checked
const ownErr = {};                        // provider -> the reason the last Save was refused (shown on the reserved line)
const ownDraft = {};                      // provider -> {name, address, key} typed but not saved (kept across a redraw of the same card)
function ownSlug(name) { return String(name || '').toLowerCase().replace(/[^a-z0-9]/g, ''); }
function ownAddButtonHTML(active) {
  return '<button type="button" class="own-add' + (active === OWN_NEW_ID ? ' active' : '') + '" data-id="' + OWN_NEW_ID + '" aria-pressed="' + (active === OWN_NEW_ID) + '">' + esc(OWN.add) + '</button>';
}
// The word and dot in the card's head (and the chip's hover): Not set up, Checking…, Ready, Key not accepted, Not reached, else the status's own lead-in.
function ownStatus(p) {
  if (ownBusy[p.id]) return { dot: 'warn', word: OWN.checking };
  if (p.isNew) return { dot: 'off', word: PG.notSetUp };
  if (p.problem === 'refused') return { dot: 'warn', word: OWN.notAccepted };
  if (p.problem === 'unreachable') return { dot: 'warn', word: OWN.notReached };
  if (p.state === 'ok') return { dot: 'ok', word: OWN.ready };
  return { dot: p.state, word: pgStatusParts(p).lead };
}
function ownDraftOf(p) {
  const was = $('ownName');
  if (was && was.dataset.pid === p.id) ownDraft[p.id] = { name: was.value, address: $('ownAddress').value, key: $('ownKey').value };
  return ownDraft[p.id] || { name: p.isNew ? '' : p.pill, address: p.isNew ? '' : (p.address || ''), key: '' };
}
function ownPrefixHTML(name) {
  const s = ownSlug(name);
  return esc(OWN.prefixHint).replace('{prefix}', '<code>' + esc((s || 'name') + '/MODEL') + '</code>');
}
function ownTyped() { const n = $('ownName'), h = $('ownPrefix'); if (n && h) h.innerHTML = ownPrefixHTML(n.value); }
// The one reserved line under the boxes: "asking" while saving, the reason a Save was refused, the two warnings, or what the key gave.
function ownLineHTML(p, d) {
  if (ownBusy[p.id]) return '<span class="dot warn"></span>' + esc(OWN.asking.replace('{name}', d.name || p.pill || ''));
  if (ownErr[p.id]) return mpWarn(ownErr[p.id], { tag: 'span' });
  if (p.isNew) return '';
  if (p.state !== 'ok') return p.status ? mpWarn(p.status, { tag: 'span' }) : '';
  const n = (p.models || []).length;
  return esc(PG.keySaved + ' · ' + (n === 1 ? PG.available1 : PG.available.replace('{n}', n)));
}
function renderOwnPanel(p) {
  const d = ownDraftOf(p), busy = !!ownBusy[p.id], s = ownStatus(p);
  const head = '<div class="pg-head"><div><div class="pg-kick">' + esc(OWN.group) + '</div><div class="pg-tl"><h4>' + esc(p.isNew ? OWN.addTitle : p.pill) + '</h4><span class="pg-sub">' + esc(OWN.sub) + '</span></div></div>' +
    '<span class="pg-status" title="' + esc(s.word) + '"><span class="dot ' + s.dot + '"></span>' + esc(s.word) + '</span></div>';
  const steps = OWN.steps.concat(pgLastStep());
  const setup = pgSetupCard(p, steps, '<div class="help">' + moreHelp(OWN.foot, 'own') + '</div>');
  const ro = busy ? ' readonly' : '';
  const form = '<div class="own-form">' +
    '<label for="ownName">' + esc(OWN.name) + '</label><input type="text" id="ownName" data-pid="' + p.id + '" maxlength="40" autocomplete="off" placeholder="' + esc(OWN.namePh) + '" value="' + esc(d.name) + '" oninput="ownTyped()"' + ro + '>' +
    '<span class="own-hint" id="ownPrefix">' + ownPrefixHTML(d.name) + '</span>' +
    '<label for="ownAddress">' + esc(OWN.address) + '</label><input type="text" id="ownAddress" maxlength="300" autocomplete="off" spellcheck="false" placeholder="' + esc(OWN.addressPh) + '" value="' + esc(d.address) + '"' + ro + '>' +
    '<label for="ownKey">' + esc(OWN.key) + '</label><input type="password" id="ownKey" autocomplete="off" placeholder="' + esc(p.hasKey ? OWN.keyKept : OWN.keyPh) + '" value="' + esc(d.key) + '"' + ro + '>' +
    '<div class="own-acts"><button type="button" onclick="ownSave(\'' + p.id + '\')"' + (busy ? ' disabled' : '') + '>' + esc(busy ? OWN.saving : (p.isNew ? OWN.save : OWN.replace)) + '</button>' +
    (p.isNew ? '' : '<button type="button" class="ghost" onclick="ownRemove(\'' + p.id + '\')"' + (busy ? ' disabled' : '') + '>' + esc(OWN.remove) + '</button>') + '</div></div>' +
    '<div class="own-line" id="ownLine" role="status">' + ownLineHTML(p, d) + '</div>';
  const refresh = p.isNew ? '' : '<button class="copy" onclick="refreshLive(this, \'' + p.id + '\')">' + PG.check + '</button>';
  const longPart = longListParts(p);
  $('panel').innerHTML = head + setup + '<div id="pvFail"></div>' + form + pgStripHTML(p, refresh) +
    longPart.box + longPart.legend + '<div id="modelRows">' + longPart.rows + '</div><div id="modelMore" style="margin:8px 0">' + longPart.more + '</div>' + ((p.models || []).length ? pgFootHTML() : '') + ownSuggestHTML();
}
async function ownSave(id) {
  const p = byId(id);
  if (!p || ownBusy[id]) return;
  const d = { name: $('ownName').value.trim(), address: $('ownAddress').value.trim(), key: $('ownKey').value.trim() };
  ownDraft[id] = d; ownBusy[id] = true; delete ownErr[id];
  renderOwnPanel(p);
  try {
    const r = await fetch('/config/own-provider', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ old: p.isNew ? '' : p.id, name: d.name, address: d.address, key: d.key }) });
    let j = {};
    try { j = await r.json(); } catch (e) {}
    delete ownBusy[id];
    if (!r.ok || !j.entry) { ownErr[id] = (j && typeof j.detail === 'string' && j.detail) || PG.saveError; renderOwnPanel(p); return; }
    const e = j.entry;
    for (let i = PROVIDERS.length - 1; i >= 0; i--) if (PROVIDERS[i].id === e.id || (j.old && PROVIDERS[i].id === j.old)) PROVIDERS.splice(i, 1);
    PROVIDERS.push(e);
    delete ownDraft[id]; delete ownDraft[e.id]; delete ownErr[e.id];
    try { history.replaceState(null, '', '#setup/' + e.id); } catch (x) {}
    selectProvider(e.id);
  } catch (e) {
    delete ownBusy[id]; ownErr[id] = PG.saveError; renderOwnPanel(p);
  }
}
async function ownRemove(id) {
  try {
    const r = await fetch('/config/own-provider/remove', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id: id }) });
    if (!r.ok && r.status !== 404) throw new Error('request failed');
    for (let i = PROVIDERS.length - 1; i >= 0; i--) if (PROVIDERS[i].id === id) PROVIDERS.splice(i, 1);
    delete ownDraft[id]; delete ownErr[id]; delete ownDraft[OWN_NEW_ID]; delete ownErr[OWN_NEW_ID];
    try { history.replaceState(null, '', '#setup/' + OWN_NEW_ID); } catch (x) {}
    selectProvider(OWN_NEW_ID);
  } catch (e) {
    ownErr[id] = PG.saveError; renderOwnPanel(byId(id));
  }
}
"""

JS = JS.replace("__WORDS__", json.dumps(WORDS)).replace("__SUGGEST__", json.dumps(SUGGEST_URL))
