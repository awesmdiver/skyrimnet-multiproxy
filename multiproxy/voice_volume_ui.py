"""The Voice tab's "Voice volume" card (design/mockup-voice-loudness.html, words approved by the director; the mockup's words are used as written).

Plain strings spliced into multiproxy.py's page like ready_voices_ui.py; voice_ui.py calls `vvCard()` after the NPC voices card. The setting itself lives in voice_engine.py
(`volume_on`, `volume_step`, saved in the voice's state file) and reaches the page as `vcOv.volume` ({"on", "step"}); the route is POST /config/voice/volume.
Even out voices Off greys the slider, Play a test line and each voice's Custom choice in place (never hidden), each with its hover; nothing moves.
Play a test line speaks one short line through Quick Test's own route (POST /quicktest/voice/speak), in the voice Quick Test last used (else the first it lists)."""

WORDS = {
    "title": "Voice volume",
    "sub": "Turn on to bring voices to a steadier volume.",
    "switch": "Even out voices", "on": "On", "off": "Off",
    "onTip": "Brings voices to a steadier volume.", "offTip": "Plays voices as they were made.",
    "slider": "Volume of all voices", "quiet": "1 · Quiet", "normal": "5 · Normal", "loud": "10 · Loud",
    "hint": "5 is normal. Changes apply from the next line.",
    "test": "Play a test line", "testTip": "Hear how loud voices are now.",
    "greyTip": "Turn on Even out voices to adjust volume or play a test line.",
}

CSS = r"""
  /* Voice volume (voice_volume_ui.py): the volume slider with its number over the dot, the scale under it, and the dimmed look of what is switched off (greyed in place, never hidden).
     The dot is 16px wide, so its middle runs from 8px to 8px short of the end: --p (0 at 1, 1 at 10) places the number there, and "5" in the scale is placed by the same sum. */
  .vv-slide { position:relative; padding-top:22px; margin-top:6px }
  .vv-slide input[type=range] { display:block; width:100%; margin:0; padding:0; border:0; background:transparent; accent-color:var(--accent) }
  .vv-slide b { position:absolute; top:0; left:calc(8px + (100% - 16px) * var(--p)); transform:translateX(-50%); line-height:20px }
  .vv-scale { position:relative; height:1.5em; margin:2px 0 6px; color:var(--muted); font-size:0.8rem }
  .vv-scale span { position:absolute; top:0; white-space:nowrap }
  .vv-scale span:nth-child(1) { left:0 }
  .vv-scale span:nth-child(2) { left:calc(8px + (100% - 16px) * 4 / 9); transform:translateX(-50%) }
  .vv-scale span:nth-child(3) { right:0 }
  .vv-off { opacity:0.45 }
  .vv-card .nv-warn { margin-top:6px }
"""

JS = r"""// ---------------- Voice volume (voice_volume_ui.py) ----------------
const VV_W = __WORDS__;
let vvTesting = false, vvWarn = '';
function vvSetting() { return (vcOv && vcOv.volume) || { on: true, step: 5 }; }
// The volume slider, 1 to 10, its number riding over the dot (this card and the voice pop-up's Custom volume). `attrs`: the input's own extra attributes.
function vvAt(n) { return (Number(n) - 1) / 9; }
function vvMove(el) { el.parentNode.style.setProperty('--p', vvAt(el.value)); el.previousElementSibling.textContent = el.value; }
function vvSlider(id, label, value, cls, attrs) {
  return '<div class="vv-slide' + cls + '" style="--p:' + vvAt(value) + '"><b id="' + id + 'N">' + value + '</b><input type="range" min="1" max="10" step="1" id="' + id + '" aria-label="' + esc(label) + '" value="' + value + '"' + attrs + '></div>';
}
function vvCard() {
  if (!vcOv || !vcOv.volume) return '';
  const W = VV_W, v = vvSetting(), off = !v.on, grey = ' title="' + esc(W.greyTip) + '"';
  const test = '<button class="ghost"' + (off || vvTesting ? ' disabled' : '') + ' onclick="vvTest()" title="' + esc(off ? W.greyTip : W.testTip) + '">&#9654; ' + esc(W.test) + '</button>';
  const slider = vvSlider('vvStep', W.slider, v.step, off ? ' vv-off' : '', (off ? ' disabled' : '') + ' oninput="vvMove(this)" onchange="vvSetStep(this.value)"') +
    '<div class="vv-scale' + (off ? ' vv-off' : '') + '"><span>' + esc(W.quiet) + '</span><span>' + esc(W.normal) + '</span><span>' + esc(W.loud) + '</span></div>';
  return '<div class="card vc-c vv-card" id="vvCard"><div class="vc-ch"><div><h3 class="vc-ct">' + esc(W.title) + '</h3><div class="vc-csub">' + esc(W.sub) + '</div></div></div><div class="vc-bd">' +
    '<div class="vc-row"><div class="vc-grow"><b>' + esc(W.switch) + '</b></div><span title="' + esc(off ? W.offTip : W.onTip) + '"><div class="st-seg"><button class="' + (off ? '' : 'on') + '" onclick="vvSetOn(true)">' + esc(W.on) +
    '</button><button class="' + (off ? 'on' : '') + '" onclick="vvSetOn(false)">' + esc(W.off) + '</button></div></span></div>' +
    '<div class="vc-row" style="margin-top:10px"><div class="vc-grow"><b>' + esc(W.slider) + '</b></div>' + (off ? '<span' + grey + '>' + test + '</span>' : test) + '</div>' +
    (off ? '<span' + grey + '>' + slider + '</span>' : slider) +
    '<div class="nv-hint">' + esc(W.hint) + '</div><div class="nv-warn" id="vvWarn">' + (vvWarn ? mpWarn(vvWarn, { tag: 'span' }) : '') + '</div></div></div>';
}
async function vvSave(body) {
  try { vcOv.volume = await lmPost('/config/voice/volume', body); } catch (e) { vvWarn = (e && e.message) || "Couldn't save · That didn't save."; }
  vcRender();
  if (typeof nvDraw === 'function') nvDraw();
}
function vvSetOn(on) { if (vvSetting().on === on) return; vvWarn = ''; return vvSave({ on: on }); }
function vvSetStep(n) { vvWarn = ''; return vvSave({ step: Number(n) }); }
// ▶ Play a test line: one short line through Quick Test's own route, in the voice Quick Test last used (else the first it lists), at the volume now saved.
function vvSay(text) { vvWarn = text; const el = document.getElementById('vvWarn'); if (el) el.innerHTML = vvWarn ? mpWarn(vvWarn, { tag: 'span' }) : ''; }
function vvWavOf(chunks, rate) {
  const n = chunks.reduce((a, c) => a + c.length, 0), out = new Uint8Array(44 + n), dv = new DataView(out.buffer), t = (o, s) => { for (let i = 0; i < s.length; i++) out[o + i] = s.charCodeAt(i); };
  t(0, 'RIFF'); dv.setUint32(4, 36 + n, true); t(8, 'WAVEfmt '); dv.setUint32(16, 16, true); dv.setUint16(20, 1, true); dv.setUint16(22, 1, true); dv.setUint32(24, rate, true); dv.setUint32(28, rate * 2, true); dv.setUint16(32, 2, true); dv.setUint16(34, 16, true);
  t(36, 'data'); dv.setUint32(40, n, true);
  let at = 44; for (const c of chunks) { out.set(c, at); at += c.length; }
  return out;
}
function vvBytes(b64) { const bin = atob(b64), a = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) a[i] = bin.charCodeAt(i); return a; }
async function vvTest() {
  if (vvTesting) return;
  vvTesting = true; vvWarn = ''; vcRender();
  let problem = '';
  try {
    const o = await (await fetch('/quicktest/voice/options', { cache: 'no-store' })).json();
    const list = (o && o.voices) || [];
    if (!o || !o.setUp || !o.ready || !list.length) { problem = (o && (o.voicesProblem || o.problem)) || ''; throw new Error(problem); }
    let id = ''; try { id = localStorage.getItem('quicktest.voice') || ''; } catch (e) {}
    if (!list.some(x => x.id === id)) id = list[0].id;
    const r = await fetch('/quicktest/voice/speak', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text: 'This is how loud I sound right now.', voice: id }) });
    let bytes = null;
    if ((r.headers.get('content-type') || '').indexOf('ndjson') >= 0) {
      const chunks = []; let rate = 24000;
      for (const line of (await r.text()).split('\n')) { if (!line.trim()) continue; const it = JSON.parse(line); if (it.type === 'audio') { chunks.push(vvBytes(it.pcm)); rate = it.rate; } else if (it.type === 'error') problem = it.message; }
      if (chunks.length) bytes = vvWavOf(chunks, rate);
    } else {
      const d = await r.json().catch(() => ({}));
      if (r.ok && d.wav) bytes = vvBytes(d.wav); else problem = d.detail || '';
    }
    if (!bytes) throw new Error(problem);
    const url = URL.createObjectURL(new Blob([bytes], { type: 'audio/wav' })), a = new Audio(url);
    a.onended = a.onerror = () => URL.revokeObjectURL(url);
    await a.play();
  } catch (e) { vvWarn = (e && e.message) || problem || "Couldn't play a test line · The voice didn't answer."; }
  vvTesting = false; vcRender();
}
"""
JS = JS.replace("__WORDS__", __import__("json").dumps(WORDS))
