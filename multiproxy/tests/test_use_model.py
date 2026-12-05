"""Quick Switch part 4 (2026-11-22): which uses a model has, and the "set SkyrimNet up once" words. (The Use model chooser and the "..." menu are gone: the Providers page assigns nothing now, see tests/test_providers_page.py.)

The page scripts run in node with small stand-ins (no browser, no real server): the real script text from use_model_ui.py, skyrimnet_setup_ui.py and get_started_ui.py.
The setting itself is task_choices.py's (tests/test_task_choices.py proves it); here only what the Providers tab sends and shows is checked.
"""
import json
import os
import shutil
import subprocess
import tempfile

import pytest

import get_started_ui
import overview_ui
import routing
import settings_ui
import skyrimnet_setup_ui
import start_here_ui
import task_choices
import use_model_ui

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node isn't installed")

PRELUDE = r"""
const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const jsq = s => String(s).replace(/\\/g, '\\\\').replace(/'/g, "\\'");
const PROVIDERS = [
  { id: 'nano', name: 'Nano-GPT', tag: '', kinds: { 'chat/a': ['Chat'], 'dec/d': ['Decisions'], 'both/b': ['Chat', 'Decisions'], 'emb/e': ['Embeddings'], 'vis/v': ['Chat', 'Vision'] } },
  { id: 'deepseek', name: 'DeepSeek', tag: '' },
  { id: 'perplexity', name: 'Perplexity', tag: 'Decisions only' },
];
const byId = id => PROVIDERS.find(p => p.id === id);
const posts = [];
let ovCalls = 0;
function ovLoad() { ovCalls++; }
const READ = { stamp: 'S1', tasks: [{ key: 'dialogue', label: 'Dialogue' }, { key: 'memory', label: 'Memory' }, { key: 'vision', label: 'Vision' }] };
let REFUSE = null;
globalThis.fetch = async (url, init) => {
  const body = init && init.body ? JSON.parse(init.body) : null;
  if (init && init.method === 'POST') posts.push({ url, body });
  const ok = d => ({ ok: true, status: 200, json: async () => d });
  if (url === '/config/task-choices') return ok(READ);
  if (url === '/config/task-choices/set') return REFUSE ? { ok: false, status: 400, json: async () => REFUSE } : ok({ stamp: 'S2' });
  return { ok: false, status: 404, json: async () => ({}) };
};
function mkSlot(selectValue) {
  const note = { innerHTML: '' };
  const slot = { innerHTML: '<x>', closest: () => slot, querySelector: q => q === '.um-note' ? note : q === 'select' ? { value: selectValue || '' } : null };
  return { slot, note, el: { closest: () => slot } };
}
"""


def run(body: str):
    src = PRELUDE + use_model_ui.JS + "\n(async () => {\nconst out = {};\n" + body + "\nconsole.log(JSON.stringify(out));\n})();\n"
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(src)
        path = f.name
    try:
        proc = subprocess.run([NODE, path], capture_output=True, timeout=30)
    finally:
        os.unlink(path)
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")
    return json.loads(proc.stdout.decode("utf-8"))


# ---- which uses a model is offered ----------------------------------------------------------------------------------------------------------------
@needs_node
def test_a_model_only_offers_the_uses_its_provider_said_it_has():
    r = run("""
const u = (pid, mid) => umUses(byId(pid), mid);
out.chat = u('nano', 'chat/a'); out.dec = u('nano', 'dec/d'); out.both = u('nano', 'both/b'); out.emb = u('nano', 'emb/e'); out.vis = u('nano', 'vis/v');
out.unknown = u('deepseek', 'deepseek-flash'); out.decOnly = u('perplexity', 'pplx-decider-latest');
""")
    assert r["chat"] == {"chat": True, "decisions": False}, "a chat model never offers Decisions"
    assert r["dec"] == {"chat": False, "decisions": True}, "a decision model only offers Decisions"
    assert r["both"] == {"chat": True, "decisions": True}, "a model with both uses asks: it is never guessed"
    assert r["emb"] == {"chat": False, "decisions": False}
    assert r["vis"] == {"chat": True, "decisions": False}
    assert r["unknown"] == {"chat": True, "decisions": False}, "no kind reported: a chat model, as this page always treated it"
    assert r["decOnly"] == {"chat": False, "decisions": True}, "a provider shown as Decisions only"


# ---- the words for setting SkyrimNet up once ---------------------------------------------------------------------------------------------------------
def test_the_setup_words_say_to_type_the_reserved_name_and_match_the_request_table():
    js = get_started_ui.JS
    name = routing.RESERVED_MODEL
    assert name == "multiproxy"
    assert f"like <code>{name}/dialogue</code>" in js and f'value="{name}/dialogue"' in js
    assert "Any other name stays SkyrimNet" in js, "case (d)/(e): another name is SkyrimNet's own choice"
    assert f"Everything else answers any <code>{name}</code> or <code>{name}/task</code> request whose task has no choice of its own." in js, "case (b)/(c): the task has no route, so Everything else answers"
    assert "any model name" not in js.lower() and "takes any model" not in js
    assert "Set it to {own}" in task_choices.ROUTED_NAME_HINT and routing.quick_switch_name("memory") == f"{name}/memory", "the card's advice gives the task's own name"
    assert "Choose a model for this task in Quick Switch." == task_choices.NO_ROUTE_FAILURE


def test_settings_shows_the_model_name_with_a_copy_button_and_the_steps(proxy_module, test_client):
    h = test_client.get("/").text
    assert 'id="addrModel"' in h and "<span>multiproxy/&lt;task&gt;</span>" in h and 'id="addrTaskNames"' in h and "addrRenderTaskNames" in test_client.get("/").text
    assert "SN_ELSE" in settings_ui.JS


# (The SkyrimNet setup box and its count line were replaced on 2026-11-23 by the accent-bar card on the Quick Switch page: tests/test_quick_switch_page.py.)


def test_the_page_carries_the_new_scripts(proxy_module, test_client):
    h = test_client.get("/").text
    assert "function umUses(" in h and "function pgAction(" in h and "function snSetupOpen(" in h and ".pg-use" in h and "function umAsk(" not in h
