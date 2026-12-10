"""Fix this voice: the page's half (2026-12-04; `fix_voice.py` has the routes). Prefix `fv-`.

On the voice's Speeds page, each voice line that names a character gets a **Fix voice** text button (or **Put back the old voice** once MultiProxy has set that character's voice).
The dialog follows mockup Revision 4 with the final words of `design/gemini-voice-features-words-rev4.md`: the title, how many others share the voice, **Now** pinned on top with
▶ Play, the switch **Describe a voice | Pick one of your clips**, two takes or the clip list (radio, ▶ Play / ■ Stop), and **Use …** naming the pick (greyed out until a take or a
clip is picked; Now can't be picked). One warning line under the buttons keeps its space, so nothing moves when it shows. Reuses the Voice tab's dialog (`vc-dialog`, `op-modal`)
and the Speeds page's switch (`ov-switch`).

Make voice (Ready voices' Around you, mockup Revision 5) opens this same dialog with the character's uuid and no voice: titled "A voice for <name>", its own subtitle, no Now
row (there is no voice to play yet); the tabs, the footer and the write are Fix this voice's (the uuid names exactly that character).
"""

CSS = r"""
  .fv-dialog { width:min(640px, 100%) }
  .fv-head { display:flex; align-items:center; gap:10px }
  .fv-head h3 { flex:1; min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap }
  .fv-x { padding:2px 9px }
  .fv-sub { color:var(--muted) }
  code.fv-slug { font-family:ui-monospace, Consolas, monospace; font-size:.79rem; padding:1px 7px; border-radius:6px; background:color-mix(in srgb, var(--text) 5%, var(--panel)); border:1px solid var(--line); color:var(--text) }
  .fv-take { display:flex; align-items:center; gap:10px; border:1px solid var(--line); border-radius:8px; padding:8px 12px; background:color-mix(in srgb, var(--text) 3%, var(--panel)) }
  .fv-take.fv-on { border-color:var(--accent) }
  label.fv-take { cursor:pointer }
  .fv-take b { width:56px; flex:none }
  .fv-take .fv-grow { flex:1; min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap }
  .fv-take .fv-len { color:var(--muted); font-size:.8rem; flex:none }
  .fv-take input[type=radio] { margin:0; flex:none; accent-color:var(--accent) }
  .fv-seg { margin:6px 0 0 }
  .fv-row { display:flex; align-items:center; gap:10px }
  .fv-row input[type=text] { flex:1; min-width:0 }
  .fv-count { color:var(--muted); font-size:.8rem; flex:none }
  .fv-pane { height:236px; display:flex; flex-direction:column; gap:8px }
  .fv-list { flex:1; min-height:0; overflow:auto; display:flex; flex-direction:column; gap:6px }
  .fv-empty { display:flex; align-items:center; gap:10px; color:var(--muted); font-size:.86rem }
  .fv-empty span { flex:1 }
  .fv-ft { display:flex; align-items:center; gap:8px; margin-top:4px }
  .fv-ft .fv-note { flex:1; min-width:0; color:var(--muted); font-size:.8rem }
  .fv-ft .primary { max-width:280px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap }
  .fv-warn { min-height:1.45em; line-height:1.45em; color:var(--warn-text, var(--warn)); font-size:.86rem }
  .sk-vl col.sk-vl-fixc { width:12.5rem }
  .sk-vl .sk-vl-fix { text-align:right }
  .fv-act { background:none; border:none; padding:0; color:var(--accent-text, var(--accent)); font-size:.86rem; cursor:pointer; white-space:nowrap }
  .fv-act:hover, .fv-act:active { background:none; text-decoration:underline }
"""

JS = r"""
// ---------------- Fix this voice (fix_voice.py, fix_voice_ui.py; 2026-12-04) ----------------
let fv = null;                       // the open dialog: { who, voice, others, description, blocked, tab, takes, pick, clips, find, busy, warn, making }
let fvAudio = null, fvPlaying = '';  // the one sound playing and what it is ('now', 'take:<id>', 'clip:<voice>')
function fvEsc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])); }
function fvCell(r) {                 // the voice line's last cell: Fix voice, Put back the old voice, or nothing
  if (r.fix === 'fix') return '<button class="fv-act" data-who="' + fvEsc(r.who) + '" data-voice="' + fvEsc(r.voice || '') + '" onclick="fvOpen(this.dataset.who, this.dataset.voice)">Fix voice</button>';
  if (r.fix === 'undo') return '<button class="fv-act" data-op="' + fvEsc(r.fixOp) + '" onclick="fvPutBack(this.dataset.op, false, this)">Put back the old voice</button>';
  return '';
}
function fvBox() {
  let box = document.getElementById('fvModalBox');
  if (!box) {
    box = document.createElement('div'); box.id = 'fvModalBox'; box.className = 'op-modal'; box.style.display = 'none';
    box.addEventListener('click', e => { if (e.target === box && fv && fv.ask !== undefined) fvClose(); });          // (the voice pop-up stays; only the small put-back question closes this way)
    document.body.appendChild(box);
  }
  return box;
}
async function fvOpen(who, voice, uuid) {
  fv = { who, voice, uuid: uuid || '', make: !!uuid && !voice, others: null, description: '', blocked: '', tab: 'describe', takes: [], pick: null, clips: null, find: '', busy: false, warn: '', making: false, loading: true };
  fvDraw();
  try {
    const r = await fetch('/config/fix-voice/open?who=' + encodeURIComponent(who) + '&voice=' + encodeURIComponent(voice || '') + '&uuid=' + encodeURIComponent(uuid || ''));
    const d = await r.json().catch(() => ({}));
    if (!fv || fv.who !== who) return;
    Object.assign(fv, { others: d.others, description: d.description || '', blocked: d.blocked || '', loading: false });
    const box = document.getElementById('fvDesc'); if (box) box.value = fv.description;          // (the redraw reads the box, which was drawn empty while loading)
  } catch (e) { if (fv) { fv.loading = false; fv.blocked = 'Can\'t reach SkyrimNet · Couldn\'t reach SkyrimNet\'s dashboard. Check that SkyrimNet is running.'; } }
  fvDraw();
}
// A warning line; its details may name a button in **bold** or a `value` (the Voice tab's vcWarn draws those; mpWarn when this pop-up opens without it).
function fvWarn(text, opts) { return typeof vcWarn === 'function' ? vcWarn(text, opts) : mpWarn(String(text || '').replace(/\*\*/g, ''), opts); }
const FV_NOTHING = 'Nothing changed · No changes were made.';          // a plain status, not a warning (Gemini, 2026-12-04)
function fvClose() { fvStop(); fv = null; fvDraw(); }
function fvStop() { if (fvAudio) { try { fvAudio.pause(); } catch (e) {} } fvAudio = null; fvPlaying = ''; }
async function fvPlay(what, url, post) {
  if (!fv) return;
  if (fvPlaying === what) { fvStop(); fvDraw(); return; }
  fvStop(); fvPlaying = what; fv.warn = ''; fvDraw();
  try {
    const r = post ? await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-MultiProxy': '1' }, body: JSON.stringify(post) }) : await fetch(url);
    if (!r.ok) { const d = await r.json().catch(() => ({})); throw new Error(d.detail || 'Playback failed · The voice couldn\'t play that.'); }
    const blob = await r.blob();
    if (!fv || fvPlaying !== what) return;
    fvAudio = new Audio(URL.createObjectURL(blob));
    fvAudio.onended = () => { if (fvPlaying === what) { fvPlaying = ''; fvAudio = null; fvDraw(); } };
    await fvAudio.play();
  } catch (e) { if (fv && fvPlaying === what) { fvPlaying = ''; fv.warn = e.message; } }
  fvDraw();
}
function fvPlayBtn(what, onclick) {
  return '<button class="ghost" onclick="event.preventDefault(); event.stopPropagation(); ' + onclick + '">' + (fvPlaying === what ? '■ Stop' : '▶ Play') + '</button>';
}
function fvTab(t) { if (!fv || fv.tab === t) return; const d = document.getElementById('fvDesc'); if (d) fv.description = d.value; fv.tab = t; fv.warn = ''; if (t === 'clips' && !fv.clips) fvLoadClips(); fvDraw(); }
async function fvLoadClips() {
  try {
    const d = await (await fetch('/config/voice/clips')).json();
    if (!fv) return;
    fv.clips = (d.clips || []).filter(c => c.source === 'yours' && c.supported);
  } catch (e) { if (fv) fv.clips = []; }
  fvDraw();
}
async function fvMakeTakes() {
  if (!fv || fv.making || fv.blocked) return;
  const box = document.getElementById('fvDesc');
  fv.description = box ? box.value : fv.description;
  fv.making = true; fv.warn = ''; fvDraw();
  try {
    const r = await fetch('/config/fix-voice/takes', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-MultiProxy': '1' }, body: JSON.stringify({ description: fv.description }) });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || 'Couldn\'t make takes · The voice couldn\'t create the takes.');
    if (!fv) return;
    if (fv.pick && fv.pick.kind === 'take') fv.pick = null;
    fv.takes = (d.takes || []).map((t, i) => ({ ...t, n: i + 1 }));
  } catch (e) { if (fv) fv.warn = e.message; }
  if (fv) fv.making = false;
  fvDraw();
}
function fvPick(kind, id) { if (!fv) return; fv.pick = { kind, id }; fv.warn = ''; fvDraw(); }
function fvPickName() {
  const p = fv && fv.pick;
  if (!p) return '';
  if (p.kind === 'take') { const t = fv.takes.find(x => x.id === p.id); return t ? 'Take ' + t.n : ''; }
  const c = (fv.clips || []).find(x => x.voice === p.id); return c ? (c.file || c.voice) : '';
}
function fvFind(v) { if (!fv) return; fv.find = v; fvDrawList(); }
function fvClearFind() { if (!fv) return; fv.find = ''; const i = document.getElementById('fvFind'); if (i) i.value = ''; fvDrawList(); }
async function fvUse() {
  if (!fv || !fv.pick || fv.busy || fv.blocked) return;
  fvStop(); fv.busy = true; fv.warn = ''; fvDraw();
  const pick = fv.pick.kind === 'take' ? { kind: 'take', id: fv.pick.id } : { kind: 'clip', voice: fv.pick.id };
  try {
    const r = await fetch('/config/fix-voice/use', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-MultiProxy': '1' }, body: JSON.stringify({ who: fv.who, voice: fv.voice, uuid: fv.uuid || '', pick }) });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || 'Something went wrong · Error `' + r.status + '`.');
    if (!d.ok) throw new Error(d.detail || FV_NOTHING);
    fvClose();
    if (typeof skLoadPage === 'function') skLoadPage();
    if (typeof rvLoad === 'function') rvLoad();
    return;
  } catch (e) { if (fv) { fv.busy = false; fv.warn = e.message; } }
  fvDraw();
}
// Put back the old voice: issue 635's restore. When the voice was changed after MultiProxy set it, its question is asked in a small dialog first.
async function fvPutBack(op, anyway, btn) {
  if (btn) btn.disabled = true;
  let d = {};
  try {
    const r = await fetch('/config/fix-voice/restore', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-MultiProxy': '1' }, body: JSON.stringify({ opId: op, anyway: !!anyway }) });
    d = await r.json().catch(() => ({}));
  } catch (e) { d = { state: 'partial', detail: 'Can\'t reach SkyrimNet · Couldn\'t reach SkyrimNet\'s dashboard. Check that SkyrimNet is running.' }; }
  if (d.state === 'needs-answer') { fv = { ask: op, question: d.detail }; fvDraw(); return; }
  if (d.state === 'partial') { fv = { ask: null, problem: d.detail || 'Partial restore only · Part of it couldn\'t be put back; nothing else was touched.' }; fvDraw(); }
  else if (fv && fv.ask !== undefined) fvClose();
  if (typeof skLoadPage === 'function') skLoadPage();
}
function fvDrawList() {
  const box = document.getElementById('fvList'), cnt = document.getElementById('fvCount');
  if (!box || !fv) return;
  const all = fv.clips || [], q = (fv.find || '').trim().toLowerCase();
  const shown = q ? all.filter(c => (c.file || c.voice).toLowerCase().includes(q)) : all;
  if (cnt) cnt.textContent = fv.clips == null ? '' : all.length + (all.length === 1 ? ' clip' : ' clips');
  let h = '';
  if (fv.clips == null) h = '';
  else if (!all.length) h = '<div class="fv-empty"><span>No voice clips found yet. Add clips on the Voice tab, or describe a voice instead.</span><button class="ghost" onclick="fvTab(\'describe\')">Describe a voice</button></div>';
  else if (!shown.length) h = '<div class="fv-empty"><span>No clips match "' + fvEsc(fv.find.trim()) + '".</span><button class="ghost" onclick="fvClearFind()">Clear search</button></div>';
  else h = shown.map(c => {
    const on = fv.pick && fv.pick.kind === 'clip' && fv.pick.id === c.voice, name = c.file || c.voice;
    return '<label class="fv-take' + (on ? ' fv-on' : '') + '"><input type="radio" name="fvPick"' + (on ? ' checked' : '') + ' data-v="' + fvEsc(c.voice) + '" onchange="fvPick(\'clip\', this.dataset.v)">' +
      '<span class="fv-grow" title="' + fvEsc(name) + '"><code class="fv-slug">' + fvEsc(name) + '</code></span>' + (c.seconds != null ? '<span class="fv-len">' + Number(c.seconds).toFixed(1) + ' s</span>' : '') +
      fvPlayBtn('clip:' + c.voice, 'fvPlay(\'clip:' + fvEsc(c.voice) + '\', \'/config/voice/clips/audio?which=yours&voice=' + encodeURIComponent(c.voice) + '\')') + '</label>';
  }).join('');
  box.innerHTML = h;
  const use = document.getElementById('fvUseBtn');
  if (use) { use.disabled = !fv.pick || fv.busy || !!fv.blocked; use.textContent = fv.pick ? 'Use ' + fvPickName() : 'Use'; }
}
function fvDraw() {
  const box = fvBox();
  if (!fv) { box.style.display = 'none'; box.innerHTML = ''; return; }
  box.style.display = 'flex';
  if (box.toggleAttribute) box.toggleAttribute('data-stay', fv.ask === undefined);
  const desc = document.getElementById('fvDesc');
  if (desc && fv.tab === 'describe') fv.description = desc.value;          // (a redraw keeps what the player typed)
  let h;
  if (fv.ask !== undefined) {           // the put-back question, or what could not be put back
    h = '<div class="vc-dialog fv-dialog" role="dialog" aria-modal="true" tabindex="-1">' + (fv.ask ?
      fvWarn(fv.question) + '<div class="vc-ft fv-ft"><span class="fv-note"></span><button class="ghost" onclick="fvClose()">Cancel</button><button class="primary" onclick="fvPutBack(fv.ask, true)">Put back</button></div>' :
      fvWarn(fv.problem, { cls: 'fv-warn' }) + '<div class="vc-ft fv-ft"><span class="fv-note"></span><button class="ghost" onclick="fvClose()">Close</button></div>') + '</div>';
    box.innerHTML = h; return;
  }
  const w = fvEsc(fv.who), slug = '<code class="fv-slug">' + fvEsc(fv.voice || '-') + '</code>';
  const shares = fv.others ? w + ' shares ' + slug + ' with ' + fv.others + (fv.others === 1 ? ' other' : ' others') + '. This changes only ' + w + '.' : 'This changes only ' + w + '.';
  h = '<div class="vc-dialog fv-dialog" role="dialog" aria-modal="true" aria-labelledby="fvTitle" tabindex="-1">' +
    '<div class="fv-head"><h3 id="fvTitle">' + (fv.make ? 'A voice for ' : 'A new voice for ') + w + '</h3><button class="ghost fv-x" aria-label="Close" onclick="fvClose()">✕</button></div>' +
    '<p class="fv-sub">' + (fv.make ? 'MultiProxy hasn\'t heard ' + w + ' speak yet. The voice you pick is used from ' + w + '\'s first line.' : fv.loading ? '&nbsp;' : shares) + '</p>' +
    (fv.make ? '' : '<div class="fv-take"><b>Now</b><span class="fv-grow">' + slug + '</span>' + (fv.voice ? fvPlayBtn('now', 'fvPlay(\'now\', \'/config/fix-voice/now\', { voice: fv.voice })') : '') + '</div>') +
    '<div class="ov-switch fv-seg" role="group" aria-label="How to get a new voice">' +
    '<button class="ghost' + (fv.tab === 'describe' ? ' ov-on' : '') + '" aria-pressed="' + (fv.tab === 'describe') + '" onclick="fvTab(\'describe\')">Describe a voice</button>' +
    '<button class="ghost' + (fv.tab === 'clips' ? ' ov-on' : '') + '" aria-pressed="' + (fv.tab === 'clips') + '" onclick="fvTab(\'clips\')">Pick one of your clips</button></div>';
  if (fv.tab === 'describe') {
    h += '<div class="fv-pane"><div class="fv-row"><input type="text" id="fvDesc" aria-label="Describe the voice" value="' + fvEsc(fv.description) + '" onkeydown="if (event.key === \'Enter\') fvMakeTakes()">' +
      '<button class="ghost"' + (fv.making || fv.blocked ? ' disabled' : '') + ' onclick="fvMakeTakes()">' + (fv.making ? 'Generating takes…' : 'Generate takes') + '</button></div><div class="fv-list">' +
      fv.takes.map(t => {
        const on = fv.pick && fv.pick.kind === 'take' && fv.pick.id === t.id;
        return '<label class="fv-take' + (on ? ' fv-on' : '') + '"><input type="radio" name="fvPick"' + (on ? ' checked' : '') + ' onchange="fvPick(\'take\', \'' + fvEsc(t.id) + '\')"><b>Take ' + t.n + '</b>' +
          '<span class="fv-grow fv-sub" title="' + fvEsc(t.description) + '">' + fvEsc(t.description) + '</span>' + fvPlayBtn('take:' + t.id, 'fvPlay(\'take:' + fvEsc(t.id) + '\', \'/config/fix-voice/take?id=' + encodeURIComponent(t.id) + '\')') + '</label>';
      }).join('') + '</div></div>';
  } else {
    h += '<div class="fv-pane"><div class="fv-row"><input type="text" id="fvFind" placeholder="Find a clip…" aria-label="Find a clip" value="' + fvEsc(fv.find) + '" oninput="fvFind(this.value)"><span class="fv-count" id="fvCount"></span></div>' +
      '<div class="fv-list" id="fvList"></div></div>';
  }
  const name = fvPickName();
  h += '<div class="vc-ft fv-ft"><span class="fv-note">You can put the old voice back from ' + w + '\'s voice lines.</span><button class="ghost" onclick="fvClose()">Cancel</button>' +
    '<button class="primary" id="fvUseBtn"' + (!fv.pick || fv.busy || fv.blocked ? ' disabled' : '') + ' onclick="fvUse()">' + (name ? 'Use ' + fvEsc(name) : 'Use') + '</button></div>' +
    '<div class="fv-warn" role="status" aria-live="polite">' + (fv.warn === FV_NOTHING && !fv.blocked ? '<span><b>Nothing changed</b> · No changes were made.</span>' : fv.blocked || fv.warn ? fvWarn(fv.blocked || fv.warn, { tag: 'span' }) : '&nbsp;') + '</div></div>';
  const keep = document.activeElement && document.activeElement.id === 'fvFind';
  box.innerHTML = h;
  if (fv.tab === 'clips') fvDrawList();
  if (keep) { const i = document.getElementById('fvFind'); if (i) { i.focus(); i.setSelectionRange(i.value.length, i.value.length); } }
}
document.addEventListener('keydown', e => { if (e.key === 'Escape' && fv && fv.ask !== undefined) fvClose(); });
"""
