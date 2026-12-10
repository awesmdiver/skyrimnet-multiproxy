"""Long model lists, grouped by model family (2026-10-01), built to design/dashboard-model-groups-mockup.html.

One shared piece for every provider card that lists models (Claude, Gemini, Codex, Google Antigravity,
Ollama, Local models, Other devices, Kilo, Nano-GPT, OpenAI, DeepSeek, GLM, TypeSafe, and anything added
later). A list with MORE THAN 5 models is shown as one row per family, newest model first; 5 or fewer
keep the flat list. Plain strings spliced into multiproxy.py's page (so no doubled braces); the logic part has
no DOM in it, so tests run it under Node with real model names.

How the family is worked out (see TECHNICAL.md, "Model families"):
  * Names-based providers (Claude, Gemini, Antigravity, Codex, OpenAI, DeepSeek, GLM, Nano-GPT, ...):
    from the display name, minus the maker word, the version, size and "(High)"-style tags.
        "Sonnet 5.5" -> Sonnet     "Gemini 3.1 Flash Lite Preview" -> Flash Lite     "GPT-5.6-Terra" -> Terra
  * Id-based providers (Ollama, Local models, Other devices): the base model name before the size/tag.
        "gemma4:26b" -> gemma4     "gemma-4-12b" -> gemma-4     "qwen3-coder:30b" -> qwen3-coder
  * Anything that leaves nothing -> "Other". Models you pinned (Codex) are a "Pinned" group, first.

A list whose model ids carry a maker (`inworld/openai/gpt-5.4`, `kilo/anthropic/...`) and has more than one gets two levels: the maker, then the same families inside it.
The family is always worked out from the name without the maker path, so no heading shows a "/".
"""

MODEL_GROUPS_CSS = r"""
  /* Grouped model lists (2026-10-01) -- mg-* classes, from design/dashboard-model-groups-mockup.html */
  .mgroup { border-top:1px solid var(--line) }
  .mgroup:first-of-type { border-top:none }
  .mg-row { display:grid; grid-template-columns:20px minmax(0,auto) minmax(0,1fr) auto; gap:12px; align-items:center; padding:10px 0; cursor:pointer }
  .mg-row:hover .mg-fam { color:var(--accent-text) }
  .mg-chev { color:var(--accent-text); font-size:0.75rem; display:inline-block }
  .mgroup.open > .mg-row .mg-chev { transform:rotate(90deg) }
  .mg-fam { font-weight:600; font-size:0.9rem }
  .mg-count { color:var(--muted); font-size:0.78rem; margin-left:8px; font-weight:400 }
  .mg-desc { color:var(--muted); font-size:0.78rem; overflow:hidden; text-overflow:ellipsis; white-space:nowrap }
  .mg-items { display:none; padding:0 0 8px 32px }
  .mgroup.open > .mg-items { display:block }
  .mg-items .model:first-of-type { border-top:none }
  @media (max-width:600px) { .mg-row { grid-template-columns:20px 1fr auto } .mg-desc { display:none } }
"""

# Pure logic: no DOM. `rows` are the provider's own [id, name, note, pinned?] rows.
MODEL_GROUPS_LOGIC_JS = r"""// ---------------- Model families (2026-10-01) ----------------
const MODEL_GROUP_THRESHOLD = 5;       // a list gets grouped when it has MORE than this many models

// Words that name the MAKER (or the product line), not the family: "Claude Sonnet" is Sonnet.
const MG_MAKER_WORDS = new Set(['claude', 'gemini', 'gpt', 'deepseek', 'glm', 'qwen', 'llama', 'mistral', 'grok', 'jev']);
// Words that only say how a model is offered, never which family it is.
const MG_NOISE_WORDS = new Set(['preview', 'latest', 'custom', 'tools', 'thinking', 'beta', 'experimental', 'exp']);
const MG_SIZE = /^\d+(\.\d+)?[bkm]$/i;                   // 120B, 7b, 270m
const MG_VERSION = /^v?\d+(\.\d+)*[a-z]?$/i;             // 5.5, V4, 4o
const MG_ID_STOP = /^(\d+(\.\d+)?[bkm]|a\d+b|it|instruct|chat|q\d.*|iq\d.*|f16|bf16|fp\d+|latest|cloud|gguf)$/i;
const MG_ID_PROVIDERS = new Set(['ollama', 'local', 'remote']);   // grouped from the model id, not a display name
// Lists that mix MAKERS (or have no real "newer"): version numbers can't be compared across them (Claude 4.6 is
// not "newer" than Gemini 3.8), so the groups keep the provider's own order instead of being sorted by version.
const MG_KEEP_ORDER = new Set(['geminicli', 'kilo', 'nano', 'ollama', 'local', 'remote']);

// A row can carry a subscription mark in its note ("Included in your subscription": Nano-GPT with a plan). It is drawn as a dot, never as words on every row.
const MG_INCLUDED = 'Included in your subscription';
function mgMark(row) { return row[2] === MG_INCLUDED ? 'ok' : ''; }
// `room`: the list has marks, so a name without one keeps the dot's room (an unseen dot) and the names stay in line.
function mgDot(mark, room) { return mark || room ? '<span class="mark-dot ' + (mark || 'none') + '"></span>' : ''; }

const MG_SPELLED = { gpt: 'GPT', glm: 'GLM', deepseek: 'DeepSeek', minimax: 'MiniMax' };          // family words an id writes in small letters
function mgTitle(s) {
  return s.split(' ').map(w => MG_SPELLED[w] || (w === w.toLowerCase() ? w.charAt(0).toUpperCase() + w.slice(1) : w)).join(' ');
}

// ---- makers: how each spells itself (one table; a maker not in it is capitalised) ----
const MG_MAKERS = {
  openai: 'OpenAI', anthropic: 'Anthropic', xai: 'xAI', 'x-ai': 'xAI', mistral: 'Mistral', mistralai: 'Mistral', deepinfra: 'DeepInfra', deepseek: 'DeepSeek', 'deepseek-ai': 'DeepSeek',
  inworld: 'Inworld', google: 'Google', 'google-ai-studio': 'Google AI Studio', 'google-vertex': 'Google Vertex', meta: 'Meta', 'meta-llama': 'Meta', qwen: 'Qwen', zai: 'Z.ai', 'z-ai': 'Z.ai',
  'zai-org': 'Z.ai', groq: 'Groq', cerebras: 'Cerebras', fireworks: 'Fireworks', together: 'Together AI', togetherai: 'Together AI', cohere: 'Cohere', nvidia: 'NVIDIA', microsoft: 'Microsoft',
  perplexity: 'Perplexity', moonshotai: 'Moonshot AI', minimax: 'MiniMax', openrouter: 'OpenRouter', typesafe: 'TypeSafe', nousresearch: 'Nous Research', amazon: 'Amazon', bedrock: 'Amazon Bedrock',
  azure: 'Azure', 'kilo-auto': 'Kilo', bytedance: 'ByteDance',
};
// "inworld/openai/gpt-5.4" -> OpenAI, "inworld/inworld/models/glm" -> Inworld, "cloudflare/@cf/meta/llama" -> Meta, "openai/gpt-5.4" on OpenAI's own card -> '' (no maker in the id).
function mgMaker(providerId, row) {
  if (MG_ID_PROVIDERS.has(providerId)) return '';          // a model on your own device: its path is where it was downloaded from
  let id = String(row[0] || '');
  if (id.indexOf(providerId + '/') === 0) id = id.slice(providerId.length + 1);
  const parts = id.split('/').filter(p => p.charAt(0) !== '@');
  if (parts.length < 2) return '';
  const raw = parts[0] === 'models' ? providerId : parts[0], low = raw.toLowerCase();
  return MG_MAKERS[low] || raw.charAt(0).toUpperCase() + raw.slice(1);
}
// The name a family is worked out from: without the maker path, a "Maker: " in front or a ":free" behind.
function mgBareName(name) {
  return String(name || '').replace(/^(?:[^\s\/]+\/)+/, '').replace(/^[A-Za-z0-9 ._-]{1,30}:\s+/, '').replace(/:[a-z]+$/, '');
}

// "Sonnet 5.5" -> Sonnet, "Gemini 3.1 Flash Lite Preview" -> Flash Lite, "GPT-5.6-Terra" -> Terra,
// "Claude Sonnet 4.6 (Thinking)" -> Sonnet, "GPT-OSS 120B (Medium)" -> GPT-OSS, "Qwen3.8 27B (uncensored)" -> Qwen.
function mgFamilyFromName(name) {
  const bare = mgBareName(name).replace(/\([^)]*\)/g, ' ');
  let tokens = bare.split(/[\s\-_]+/).filter(Boolean);
  if (tokens.length >= 2 && tokens[0].toLowerCase() === 'gpt' && tokens[1].toLowerCase() === 'oss') {
    tokens = ['GPT-OSS'].concat(tokens.slice(2));
  }
  const kept = [];
  for (let t of tokens) {
    const low = t.toLowerCase();
    if (MG_NOISE_WORDS.has(low) || MG_SIZE.test(t)) continue;
    if (MG_VERSION.test(t) && /\d/.test(t)) continue;
    const glued = t.match(/^([A-Za-z]{3,}?)v?\d[\d.]*[a-z]?$/);     // "Qwen3.8", "GLM4", "gemma4" -> the letters ("R1", "o3" stay)
    if (glued) t = glued[1];
    kept.push(t);
  }
  let words = kept;
  if (words.length > 1 && MG_MAKER_WORDS.has(words[0].toLowerCase())) words = words.slice(1);
  const family = mgTitle(words.join(' ')).trim();
  return family || 'Other';
}

// "ollama/gemma4:26b" -> gemma4, "local/gemma-4-12b" -> gemma-4, "den-pc/qwen3-coder:30b" -> qwen3-coder.
function mgFamilyFromId(mid) {
  let base = String(mid || '');
  base = base.slice(base.lastIndexOf('/') + 1);          // drop ollama/ local/ <nickname>/ and any maker/ path
  base = base.split(':')[0];
  const out = [];
  for (const t of base.split('-')) {
    if (MG_ID_STOP.test(t)) break;
    out.push(t);
  }
  return out.join('-') || 'Other';
}

function mgFamily(providerId, row) {
  if (typeof row[4] === 'string' && row[4]) return row[4];          // a row that names its own group (Nano-GPT's Decisions)
  return MG_ID_PROVIDERS.has(providerId) ? mgFamilyFromId(row[0]) : mgFamilyFromName(row[1] || row[0]);
}

// The first version-looking number in a name (or id): "Opus 4.5" -> [4,5], "gemma4" -> [4], none -> [].
function mgVersion(row, providerId) {
  const text = MG_ID_PROVIDERS.has(providerId) ? String(row[0]).slice(String(row[0]).lastIndexOf('/') + 1) : (row[1] || row[0]);
  for (const t of String(text).split(/[\s\-_:\/()]+/)) {
    if (MG_SIZE.test(t) || /^\d{6,}$/.test(t)) continue;
    const m = t.match(/^[A-Za-z]*?v?(\d+(?:\.\d+)*)[a-z]?$/);
    if (m && /\d/.test(t)) return m[1].split('.').map(Number);
  }
  return [];
}
function mgCompareVersions(a, b) {     // > 0 when a is newer than b; a missing version is oldest
  for (let i = 0; i < Math.max(a.length, b.length); i++) {
    const d = (a[i] === undefined ? -1 : a[i]) - (b[i] === undefined ? -1 : b[i]);
    if (d !== 0) return d;
  }
  return 0;
}
function mgIsPreview(row) { return /preview|beta|exp/i.test((row[1] || '') + ' ' + (row[2] || '')); }

// Newest first. Ties keep the provider's own order, except that a finished model beats a "preview" one
// and Ollama's `:latest` beats other tags.
function mgSortNewestFirst(rows, providerId) {
  const decorated = rows.map((row, i) => ({ row, i, v: mgVersion(row, providerId) }));
  decorated.sort((a, b) =>
    mgCompareVersions(b.v, a.v)
    || (mgIsPreview(a.row) - mgIsPreview(b.row))
    || ((/:latest$/.test(b.row[0]) ? 1 : 0) - (/:latest$/.test(a.row[0]) ? 1 : 0))
    || (a.i - b.i));
  return decorated.map(d => d.row);
}

// -> [{ family, pinned, newest, rows }], Pinned first, then families ordered by their newest model. A list of more than one maker: one group per maker (its models in `rows`, its
// families in `groups`), in the list's own order, "Other" (no maker in the name) last; Pinned and a group the provider names itself stay on their own, first.
function mgGroupRows(providerId, rows, keepOrder) {
  const own = r => r[3] || (typeof r[4] === 'string' && r[4] !== ''), plain = rows.filter(r => !own(r));
  const makers = new Map();
  plain.forEach(row => { const m = mgMaker(providerId, row) || 'Other'; if (!makers.has(m)) makers.set(m, []); makers.get(m).push(row); });
  if ([...makers.keys()].filter(m => m !== 'Other').length < 2) return mgFamilyGroups(providerId, rows, keepOrder);
  const groups = [...makers].map(([maker, list]) => ({ family: maker, pinned: false, newest: null, rows: list, groups: mgFamilyGroups(providerId, list) }));
  groups.sort((a, b) => (a.family === 'Other') - (b.family === 'Other'));
  return mgFamilyGroups(providerId, rows.filter(own), keepOrder).concat(groups);
}
function mgFamilyGroups(providerId, rows, keepOrder) {
  const pinned = rows.filter(r => r[3]);
  const plain = rows.filter(r => !r[3]);
  const byFamily = new Map();
  plain.forEach((row, i) => {
    const fam = mgFamily(providerId, row);
    if (!byFamily.has(fam)) byFamily.set(fam, { family: fam, first: i, rows: [] });
    byFamily.get(fam).rows.push(row);
  });
  const groups = [...byFamily.values()].map(g => {
    const sorted = mgSortNewestFirst(g.rows, providerId);
    return { family: g.family, pinned: false, newest: sorted[0], rows: sorted, first: g.first };
  });
  if (!keepOrder && !MG_KEEP_ORDER.has(providerId)) {
    groups.sort((a, b) => mgCompareVersions(mgVersion(b.newest, providerId), mgVersion(a.newest, providerId)) || (a.first - b.first));
  }
  // "Other" is the catch-all: always last, so it never outranks a real family
  if (!keepOrder) groups.sort((a, b) => (a.family === 'Other') - (b.family === 'Other'));
  const out = pinned.length ? [{ family: 'Pinned', pinned: true, newest: null, rows: pinned }] : [];
  return out.concat(groups);
}

// The long lists' sort (Providers tab): the family GROUPS sorted by `mode` ('az', 'za', 'most', 'fewest'); inside a group the models stay newest first. A group the provider names
// itself (Nano-GPT's Decisions) and a Pinned group stay at the top, "Other" stays last, and ties keep the provider's order. A group's size is its real size.
function mgSortedGroups(providerId, rows, mode) {
  const groups = mgGroupRows(providerId, rows);
  const fixed = g => g.pinned || (g.rows[0] && typeof g.rows[0][4] === 'string' && g.rows[0][4] !== '');
  const top = groups.filter(fixed), other = groups.filter(g => !fixed(g) && g.family === 'Other'), movable = groups.filter(g => !fixed(g) && g.family !== 'Other');
  const by = {
    az: (a, b) => a.family.localeCompare(b.family, undefined, { sensitivity: 'base' }),
    za: (a, b) => b.family.localeCompare(a.family, undefined, { sensitivity: 'base' }),
    most: (a, b) => b.rows.length - a.rows.length,
    fewest: (a, b) => a.rows.length - b.rows.length,
  }[mode];
  if (by) { movable.sort(by); movable.forEach(g => { if (g.groups) g.groups.sort(by); }); }
  return top.concat(movable, other);
}
"""

# DOM part: builds the HTML and handles opening/closing.
MODEL_GROUPS_RENDER_JS = r"""
const openModelGroups = new Set();     // remembered while the page stays open, not across restarts

function toggleModelGroup(rowEl, key) {
  const group = rowEl.parentElement;
  const open = group.classList.toggle('open');
  if (rowEl.setAttribute) rowEl.setAttribute('aria-expanded', open ? 'true' : 'false');
  if (open) openModelGroups.add(key); else openModelGroups.delete(key);
}

// rowHtml(row, inGroup, isNewest) draws one model row; inGroup=true means "leave the description off" (it's on the
// group row) and isNewest marks the newest model of its family (its name is drawn in the accent colour). `listKey` tells two lists apart
// (e.g. each Codex provider) so their open groups don't mix.
function renderModelListHTML(providerId, listKey, rows, rowHtml, keepOrder) {
  if (rows.length <= MODEL_GROUP_THRESHOLD) return '<div class="pg-flat">' + rows.map(r => rowHtml(r, false, false)).join('') + '</div>';
  return renderModelGroupsHTML(listKey, mgGroupRows(providerId, rows, keepOrder), rowHtml);
}
// A family header opens and closes from the keyboard too (Enter or Space).
function modelGroupKey(ev, rowEl, key) { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); toggleModelGroup(rowEl, key); } }
// Draws whole groups (each with ALL its models and its real count): the long lists page by group rows.
function renderModelGroupsHTML(listKey, groups, rowHtml) {
  const classic = typeof pgQuickSwitchOn === 'function' && !pgQuickSwitchOn();
  const marked = groups.some(g => g.rows.some(mgMark));
  return groups.map(g => {
    const key = (listKey + '|' + g.family).replace(/['"<>&\\]/g, '');     // the same safe key is stored and looked up
    const open = openModelGroups.has(key) ? ' open' : '';
    const count = g.rows.length + (g.rows.length === 1 ? ' model' : ' models');
    const marks = new Set(g.rows.map(mgMark)), dot = mgDot(marks.size === 1 ? [...marks][0] : '', marked);          // a dot on the group only when every model inside is marked
    const note = g.newest && g.newest[2] && !mgMark(g.newest) ? g.newest[2] : '';
    const desc = note ? `<span class="mg-desc" title="${_escapeHtml(note)}">${_escapeHtml(note)}</span>` : '<span class="mg-desc"></span>';
    const copy = g.newest && classic
      ? `<button class="copy" title="Copies ${_escapeHtml(g.newest[0])}" aria-label="Copy the name of the newest model in this family" onclick="event.stopPropagation(); copyModel(this, '${jsq(g.newest[0])}')" onkeydown="event.stopPropagation()">Copy newest</button>`
      : '';
    return `<div class="mgroup${open}"><div class="mg-row" role="button" tabindex="0" aria-expanded="${open ? 'true' : 'false'}" onclick="toggleModelGroup(this, '${key}')" onkeydown="modelGroupKey(event, this, '${key}')">` +
      `<span class="mg-chev">▶</span><span class="mg-fam">${dot}${_escapeHtml(g.family)}<span class="mg-count">${count}</span></span>${desc}${copy}</div>` +
      `<div class="mg-items" onclick="event.stopPropagation()">${g.groups ? renderModelGroupsHTML(listKey + '|' + g.family, g.groups, rowHtml) : g.rows.map(r => rowHtml(r, true, r === g.newest)).join('')}</div></div>`;
  }).join('');
}
"""
