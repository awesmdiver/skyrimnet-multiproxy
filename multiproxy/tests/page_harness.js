// Runs the whole assembled dashboard script (argv[2]) in a stand-in page and walks through start-up, each tab and the welcome.
// argv[3] is the address hash the page is opened with (#settings, #help...). Prints one JSON line: { errors: [...] }: every ReferenceError (a let/const used before its line ran) or SyntaxError;
const fs = require('fs');
const vm = require('vm');
const errors = [];
const note = (where, e) => { errors.push((e && e.name ? e.name : 'Error') + ': ' + (e && e.message ? e.message : String(e)) + ' (' + where + ')'); };
let where = 'start-up';

function fake(store) {                       // an element that accepts anything: reads give another fake, calls do nothing, what was set is remembered
  store = store || {};
  const fn = function () { return fake(); };
  return new Proxy(fn, {
    get(t, k) {
      if (k === Symbol.toPrimitive) return () => '';
      if (k in store) return store[k];
      if (k === 'style' || k === 'dataset') return (store[k] = fake());
      if (k === 'classList') return { add() {}, remove() {}, toggle() {}, contains() { return false; } };
      if (k === 'children' || k === 'childNodes' || k === 'options') return [];
      if (k === 'then') return undefined;
      if (k === 'length') return 0;
      if (k === 'innerHTML' || k === 'value' || k === 'textContent' || k === 'className' || k === 'id' || k === 'innerText') return '';
      if (k === 'getBoundingClientRect') return () => ({ top: 0, left: 0, width: 0, height: 0, right: 0, bottom: 0 });
      if (k === 'querySelectorAll' || k === 'getElementsByClassName' || k === 'getElementsByTagName') return () => [];
      if (k === 'checked' || k === 'disabled' || k === 'hidden') return false;
      return fake();
    },
    set(t, k, v) { store[k] = v; return true; },
    has() { return true; },
    apply() { return fake(); },
  });
}

const els = {};
const doc = fake({
  getElementById: id => (els[id] = els[id] || fake()),
  querySelector: () => fake(), querySelectorAll: () => [], createElement: () => fake(), createTextNode: () => fake(),
  addEventListener() {}, removeEventListener() {}, body: fake(), documentElement: fake(), activeElement: null, hidden: false, readyState: 'complete', cookie: '',
});
const ls = new Map();
const g = globalThis;
g.window = g; g.self = g;
g.document = doc;
g.location = { hash: process.argv[3] || '', pathname: '/', search: '', href: 'http://127.0.0.1:8000/', origin: 'http://127.0.0.1:8000', reload() {}, assign() {}, replace() {} };
g.history = { replaceState() {}, pushState() {} };
g.localStorage = { getItem: k => (ls.has(k) ? ls.get(k) : null), setItem: (k, v) => ls.set(k, String(v)), removeItem: k => ls.delete(k) };
g.sessionStorage = g.localStorage;
g.matchMedia = () => ({ matches: false, addEventListener() {}, addListener() {} });
try { Object.defineProperty(g, 'navigator', { value: { clipboard: { writeText: async () => {} }, userAgent: 'node', language: 'en-US', platform: 'Win32' }, configurable: true }); } catch (e) {}
g.addEventListener = () => {}; g.removeEventListener = () => {};
g.scrollTo = () => {}; g.scrollY = 0; g.innerWidth = 1280; g.innerHeight = 900; g.getComputedStyle = () => fake();
g.requestAnimationFrame = f => setTimeout(f, 0); g.cancelAnimationFrame = () => {};
g.ResizeObserver = class { observe() {} disconnect() {} }; g.IntersectionObserver = g.ResizeObserver; g.MutationObserver = g.ResizeObserver;
g.EventSource = class { close() {} }; g.WebSocket = class { close() {} send() {} };
g.alert = () => {}; g.confirm = () => true; g.prompt = () => ''; g.open = () => null;
g.fetch = async url => ({ ok: true, status: 200, headers: { get: () => '' }, json: async () => ({}), text: async () => '', blob: async () => ({}) });
process.on('uncaughtException', e => note(where, e));
process.on('unhandledRejection', e => note(where + ' (promise)', e));

const src = fs.readFileSync(process.argv[2], 'utf8');
const run = (label, code) => { where = label; try { vm.runInThisContext(code, { filename: label }); } catch (e) { note(label, e); } };
const wait = ms => new Promise(r => setTimeout(r, ms));

(async () => {
  run('page script', src);
  await wait(1500);                                                       // the welcome starts about a second after the page loads
  for (const tab of ['overview', 'qswitch', 'setup', 'local', 'quick', 'other', 'voice', 'decisions', 'models', 'routing', 'speeds', 'help', 'settings', 'overview']) {
    run('open the ' + tab + ' tab', "showMainTab('" + tab + "')");
    await wait(60);
  }
  run('the welcome', "typeof wcOpen === 'function' && wcOpen('welcome')");
  await wait(60);
  run('the welcome, turn it on', "typeof wcOpen === 'function' && wcOpen('turnon')");
  await wait(60);
  run('Get started', "typeof openGetStarted === 'function' && openGetStarted()");
  await wait(200);
  console.log(JSON.stringify({ errors: [...new Set(errors)].filter(e => /^(ReferenceError|SyntaxError)/.test(e)) }));
  process.exit(0);
})();
