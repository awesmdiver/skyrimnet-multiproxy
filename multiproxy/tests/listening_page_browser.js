// Drives a real Chrome (headless, its own throwaway profile, 127.0.0.1 debugging port) over the DevTools protocol and clicks through the listening page opened from a local folder.
// usage: node listening_page_browser.js <chrome.exe> <profile dir> <port> <bundle index.html> <hostile index.html>   -> prints one JSON object of what it saw
'use strict';
const { spawn } = require('child_process');
const [chrome, profile, port, bundle, hostile] = process.argv.slice(2);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const out = {};

async function main() {
  const proc = spawn(chrome, ['--headless=new', '--remote-debugging-port=' + port, '--remote-debugging-address=127.0.0.1', '--user-data-dir=' + profile, '--disable-sync',
    '--disable-extensions', '--no-first-run', '--no-default-browser-check', '--autoplay-policy=no-user-gesture-required', '--allow-file-access-from-files=false',
    '--window-size=1100,1400', 'about:blank'], { stdio: 'ignore' });
  try {
    let list = null;
    for (let i = 0; i < 60 && !list; i++) { try { list = await (await fetch('http://127.0.0.1:' + port + '/json/list')).json(); } catch (e) { await sleep(250); } }
    const target = list.find((t) => t.type === 'page');
    const ws = new WebSocket(target.webSocketDebuggerUrl);
    await new Promise((r) => (ws.onopen = r));
    let id = 0; const pending = new Map(); const events = [];
    ws.onmessage = (m) => { const d = JSON.parse(m.data); if (d.id && pending.has(d.id)) { pending.get(d.id)(d); pending.delete(d.id); } else if (d.method) events.push(d); };
    const send = (method, params = {}) => new Promise((r) => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
    const ev = async (expr) => { const r = await send('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true }); if (r.result.exceptionDetails) throw new Error(JSON.stringify(r.result.exceptionDetails)); return r.result.result.value; };
    await send('Page.enable'); await send('Runtime.enable'); await send('Network.enable'); await send('Log.enable');
    const open = async (url) => { events.length = 0; await send('Page.navigate', { url }); for (let i = 0; i < 80; i++) { await sleep(150); if (await ev("document.readyState === 'complete' && !!document.querySelector('h1')")) break; } await sleep(300); };
    const click = async (x, y) => { for (const type of ['mouseMoved', 'mousePressed', 'mouseReleased']) await send('Input.dispatchMouseEvent', { type, x, y, button: 'left', clickCount: 1 }); await sleep(250); };
    const centre = (sel, idx = 0) => ev(`(() => { const e = document.querySelectorAll(${JSON.stringify(sel)})[${idx}]; e.scrollIntoView({block:'center'}); const r = e.getBoundingClientRect(); return {x: r.left + r.width/2, y: r.top + r.height/2, l: r.left, t: r.top, h: r.height}; })()`);
    const key = async (k, code, vk, text) => { for (const type of ['rawKeyDown', 'char', 'keyUp']) { if (type === 'char' && !text) continue; await send('Input.dispatchKeyEvent', { type, key: k, code, windowsVirtualKeyCode: vk, ...(type === 'char' ? { text } : {}) }); } await sleep(200); };
    const problems = () => events.filter((e) => (e.method === 'Log.entryAdded' && e.params.entry.level === 'error') || e.method === 'Runtime.exceptionThrown').map((e) => JSON.stringify(e.params).slice(0, 300));
    const requests = () => events.filter((e) => e.method === 'Network.requestWillBeSent').map((e) => e.params.request.url);

    // ---- neutral (no link) ----
    await open('file:///' + bundle.replace(/\\/g, '/'));
    out.neutral = {
      title: await ev("document.querySelector('h1').textContent"), cards: await ev("document.querySelectorAll('section.card').length"),
      ids: await ev("[...document.querySelectorAll('section.card')].map(c => c.id)"), problems: problems(), requestsBeforePlay: requests(),
      audiosBeforePlay: await ev("document.querySelectorAll('audio').length"), preloads: await ev("[...new Set([...document.querySelectorAll('audio')].map(a => a.preload))]"),
      accent: await ev("getComputedStyle(document.documentElement).getPropertyValue('--accent').trim()"),
      bodyBg: await ev("getComputedStyle(document.body).backgroundColor"),
      pills: await ev("[...document.querySelectorAll('section.card')].map(c => { const p = c.querySelector('.mode'); return p ? [c.id, p.textContent, p.title, p.tabIndex] : [c.id, null]; })"),
      statuses: await ev("[...document.querySelectorAll('section.card .head .row')].map(r => r.textContent)"),
      lineBefore: await ev("document.querySelector('.line').textContent"), srcBefore: await ev("document.querySelector('#fish-audio-s2-pro audio').getAttribute('src')"),
    };
    // line buttons: a real click
    let b = await centre('.bar button', 1); await click(b.x, b.y);
    out.longLine = { line: await ev("document.querySelector('.line').textContent"), src: await ev("document.querySelector('#fish-audio-s2-pro audio').getAttribute('src')"),
      pressed: await ev("[...document.querySelectorAll('.bar button')].map(x => x.getAttribute('aria-pressed') + ':' + x.className)") };
    b = await centre('.bar button', 0); await click(b.x, b.y);
    out.shortAgain = { line: await ev("document.querySelector('.line').textContent"), pressed: await ev("[...document.querySelectorAll('.bar button')].map(x => x.getAttribute('aria-pressed'))") };
    // keyboard: Tab to the Long line button and press Enter
    await ev("document.activeElement.blur(); window.scrollTo(0,0); document.body.focus()");
    const seen = [];
    for (let i = 0; i < 8; i++) { await key('Tab', 'Tab', 9); const t = await ev("document.activeElement.tagName + ':' + document.activeElement.textContent.slice(0, 20)"); seen.push(t); if (t === 'BUTTON:Long line') break; }
    out.keyboard = { focused: await ev("document.activeElement.textContent"), seen }; await key('Enter', 'Enter', 13, '\r');
    out.keyboard.line = await ev("document.querySelector('.line').textContent");
    b = await centre('.bar button', 0); await click(b.x, b.y);
    // players stop each other: press the real play button of one clip, then of another
    const a0 = await centre('#higgs-tts-3 audio', 0); await click(a0.l + 22, a0.y);
    const first = await ev("[...document.querySelectorAll('audio')].map(a => !a.paused)");
    const a1 = await centre('#higgs-tts-3 audio', 1); await click(a1.l + 22, a1.y);
    const second = await ev("[...document.querySelectorAll('audio')].map(a => !a.paused)");
    out.players = { firstPlaying: first.filter(Boolean).length, secondPlaying: second.filter(Boolean).length, requestsAfterPlay: requests().filter((u) => u.endsWith('.mp3')) };
    // anchors
    await open('file:///' + bundle.replace(/\\/g, '/') + '#fish-audio-s2-pro');
    out.anchor = { top: await ev("Math.round(document.getElementById('fish-audio-s2-pro').getBoundingClientRect().top)"), scrolled: await ev('window.scrollY > 100'),
      href: await ev("document.querySelector('#fish-audio-s2-pro .anc').getAttribute('href')"), title: await ev("document.querySelector('#fish-audio-s2-pro .anc').title") };

    // ---- themed ----
    await open('file:///' + bundle.replace(/\\/g, '/') + '?accent=c9a444&bg=17181d&text=e9e6dc');
    out.themed = { accent: await ev("getComputedStyle(document.documentElement).getPropertyValue('--accent').trim()"), bodyBg: await ev("getComputedStyle(document.body).backgroundColor"),
      linkContrast: await ev("ListeningTheme.contrast(getComputedStyle(document.documentElement).getPropertyValue('--accent').trim().slice(1), '17181d')"),
      onButton: await ev("getComputedStyle(document.querySelector('.bar button.on')).backgroundColor"), problems: problems() };
    await open('file:///' + bundle.replace(/\\/g, '/') + '?accent=red&bg=%23ffffff&text=12345&x=1');
    out.badTheme = { accent: await ev("getComputedStyle(document.documentElement).getPropertyValue('--accent').trim()"), bodyBg: await ev("getComputedStyle(document.body).backgroundColor") };
    await open('file:///' + bundle.replace(/\\/g, '/') + '?accent=ffee00&bg=ffffff&text=000000');          // a pale accent on white: kept readable
    out.pale = { accent: await ev("getComputedStyle(document.documentElement).getPropertyValue('--accent').trim()"),
      contrast: await ev("ListeningTheme.contrast(getComputedStyle(document.documentElement).getPropertyValue('--accent').trim().slice(1), 'ffffff')") };

    // ---- a manifest full of markup is only ever text ----
    await open('file:///' + hostile.replace(/\\/g, '/'));
    out.hostile = { title: await ev('document.title'), pwned: await ev('window.__pwned === true'), images: await ev("document.querySelectorAll('img').length"), bold: await ev("document.querySelectorAll('section.card b, section.card i, section.card script').length"),
      name: await ev("document.querySelector('section.card h3').textContent"), badLink: await ev("[...document.querySelectorAll('section.card a')].map(a => a.getAttribute('href')).filter(h => h && !h.startsWith('https://') && !h.startsWith('#'))"), problems: problems() };
    console.log(JSON.stringify(out));
    ws.close();
  } finally {
    proc.kill();
  }
}
main().then(() => process.exit(0)).catch((e) => { console.error(e); process.exit(1); });
