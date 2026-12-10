"""The Setup tab's "Choose a provider": Online and Your devices, a row per task in each, short names, status-only dots, no dropdown."""
import asyncio
import json
import re
import shutil
import subprocess

import pytest


def _page(test_client):
    return test_client.get("/").text


def _providers(proxy_module):
    return asyncio.run(proxy_module._dashboard_providers())


def test_every_provider_declares_a_known_group(proxy_module):
    groups = {g[0] for g in proxy_module.PICKER_GROUPS}
    got = _providers(proxy_module)
    assert len(got) == 24      # Perplexity and Inworld joined the key providers, then Qwen Cloud and Breeze (voices only)
    assert all(p["group"] in groups and p["pill"] for p in got)
    by = {g: sorted(p["id"] for p in got if p["group"] == g) for g in groups}
    assert by["subscription"] == ["claude", "codex", "geminicli", "grok"]
    assert by["pc"] == ["lmstudio", "local", "ollama", "remote"]
    assert len(by["key"]) == 16 and "perplexity" in by["key"] and "breeze" in by["key"]


def test_pills_say_only_the_name_while_the_data_keeps_the_second_name(proxy_module, test_client):
    got = {p["id"]: (p["pill"], p["tag"]) for p in _providers(proxy_module)}
    assert got["codex"] == ("ChatGPT", "Codex") and got["geminicli"] == ("Google", "Antigravity") and got["grok"] == ("Grok", "SuperGrok")
    assert got["glm"] == ("GLM", "z.ai") and got["typesafe"] == ("TypeSafe", "Jev") and got["claude"] == ("Claude", "") and got["perplexity"][1] == "Decisions only"
    page = _page(test_client)
    assert "<span class=\"tag\">" not in page, "the pill draws only the name"
    for pill, tag in got.values():
        assert not re.search(r"\((Key|Subscription|This device|Network)\)", pill)


def test_each_provider_arrives_with_its_tasks(proxy_module):
    got = {p["id"]: p["tasks"] for p in _providers(proxy_module)}
    assert got["breeze"] == ["voice"] and got["perplexity"] == ["decision"] and got["typesafe"] == ["decision"]
    assert all(set(got[i]) == {"dialogue", "voice", "decision"} for i in ("inworld", "local", "remote"))
    assert all(got[i] == ["dialogue"] for i in ("codex", "geminicli", "grok", "xai", "lmstudio", "mistral"))


def test_whoever_can_be_sent_a_decision_sits_under_decision(proxy_module):
    tasks = proxy_module._PICKER_TASKS
    registered = {"gemini" if i == "google" else i for i in proxy_module.decision_providers.REGISTRY}          # (Google Decisions uses the Gemini key)
    stand_ins = set(proxy_module._STAND_IN_LINES.values())
    assert {i for i, t in tasks.items() if "decision" in t} == registered | stand_ins | {"local", "remote"}


def test_the_live_entries_of_the_two_device_providers_keep_their_place(test_client):
    for url in ("/config/local-models/provider", "/config/other-pcs/provider"):
        got = test_client.get(url).json()
        assert got["group"] == "pc" and got["pill"] and got["tasks"] == ["dialogue", "voice", "decision"], url
        assert got["taskStates"] == {"voice": {"state": "off", "status": ""}, "decision": {"state": "off", "status": ""}}, url          # (a fresh scratch install: really read, not skipped)


def test_there_is_no_dropdown_and_the_pulse_is_only_on_issue_dots(test_client):
    html = _page(test_client)
    assert "providerPick" not in html and 'id="chips"' in html
    assert "animation:issue 2.4s" in html
    pulse = re.findall(r"([^{}\n]*)\{\{?\s*animation:issue", html)
    assert pulse and all(".warn" in s and ".bad" in s and ".ok" not in s and ".off" not in s for s in pulse)
    assert "prefers-reduced-motion:reduce" in html and "Choose a provider" in html


def _draw(test_client, tmp_path, body):
    """The page's own renderChips and providers_page_ui's script under Node, with a handful of made-up providers."""
    import own_provider_ui
    import providers_page_ui
    html = _page(test_client)
    js = html[html.index("function pillLabel(p)"):html.index("function renderPanel(p)")].replace("{{", "{").replace("}}", "}")
    harness = tmp_path / "h.js"
    harness.write_text(
        "let selectedProvider = null; const els = {};\n"
        "const $ = id => els[id] || (els[id] = {style:{}, querySelectorAll: () => [], textContent:'', innerHTML:''});\n"
        "const esc = s => String(s == null ? '' : s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/\"/g,'&quot;');\n"
        "const P = (id, pill, group, tasks, state) => ({id, pill, group, tasks, state, tag:'Quiet', status: state});\n"
        "let PROVIDERS = [P('z','Zed','key',['dialogue'],'ok'), P('m','mid','subscription',['dialogue','decision'],'off'), P('c','Cee','key',['dialogue'],'warn'),\n"
        "  P('h','Home','pc',['dialogue','voice'],'ok'), P('a','Attic','pc',['dialogue'],'off'), P('v','Vox','key',['voice'],'off'), P('d','Dee','pc',['decision'],'ok')];\n"
        + providers_page_ui.JS + own_provider_ui.JS + js + "\nconst out = {}; const grab = () => ({chips: $('chips').innerHTML, tog: $('pgToggle').innerHTML, add: $('ownAdd').innerHTML});\n"
        + body + "\nconsole.log(JSON.stringify(out));\n",
        encoding="utf-8")
    return json.loads(subprocess.run(["node", str(harness)], capture_output=True, text=True, check=True, timeout=30, encoding="utf-8").stdout)


def _groups(chips):
    """{group heading: {task row: its pills}}, in the order drawn"""
    out = {}
    for block in chips.split('<div class="grp">')[1:]:
        rows = out[re.search(r'<div class="grp-h"><b>([^<]+)</b></div>', block).group(1)] = {}
        for row in block.split('<div class="pg-row"')[1:]:
            rows[re.search(r'<div class="pg-side"><b>(\w+)</b>', row).group(1)] = re.findall(r'</span>([A-Za-z]+)<span class="pg-sr"', row)
    return out


needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="needs node")


@needs_node
def test_online_then_your_devices_with_a_row_per_task_a_to_z(test_client, tmp_path):
    got = _draw(test_client, tmp_path, "pgTask = 'decision'; renderChips('m'); out.all = grab();")["all"]
    chips = got["chips"]
    drawn = _groups(chips)
    assert list(drawn) == ["Online", "Your devices"] and all(list(rows) == ["Dialogue", "Voice", "Decisions"] for rows in drawn.values())
    assert drawn == {
        "Online": {"Dialogue": ["Cee", "mid", "Zed"], "Voice": ["Vox"], "Decisions": ["mid"]},          # A to Z, set up or not
        "Your devices": {"Dialogue": ["Attic", "Home"], "Voice": ["Home"], "Decisions": ["Dee"]}}
    for name, note in (("Dialogue", "Lines"), ("Voice", "Speech"), ("Decisions", "Actions")):
        assert chips.count('<div class="pg-side"><b>' + name + "</b><span>" + note + "</span></div>") == 2
    assert '<span class="pg-tip" aria-hidden="true">Not set up</span>' in chips, "the keyboard's words, hidden from a screen reader"
    assert chips.count('data-id="m"') == 2 and chips.count('aria-pressed="true"') == 1, "a provider with two tasks: only the picked task's pill lights up"
    assert "Quiet" not in chips and 'class="pg-sr">, Not set up</span>' in chips and 'class="dot warn"' in chips
    assert "+ Custom provider</button>" in got["add"] and "own-add" not in chips and 'class="own-add"' in got["add"] and 'data-id="own-new"' in got["add"] and "chip" not in got["add"]
    assert "Ready 3" in got["tog"] and "Not set up 3" in got["tog"] and "All 7" in got["tog"]
    assert got["tog"].index("Ready 3") < got["tog"].index("Not set up 3") < got["tog"].index("All 7")


@needs_node
def test_the_three_views_hide_empty_lines_and_tasks_and_keep_the_open_provider(test_client, tmp_path):
    got = _draw(test_client, tmp_path,
                "pgSet('unset'); out.unset = grab(); pgSet('ready'); out.ready = grab(); renderChips('c'); out.open = grab();\n"
                "pgSet('unset'); PROVIDERS = PROVIDERS.filter(p => p.id === 'a' || p.state !== 'off'); renderChips(null); out.one = grab();")
    assert _groups(got["unset"]["chips"]) == {"Online": {"Dialogue": ["mid"], "Voice": ["Vox"], "Decisions": ["mid"]}, "Your devices": {"Dialogue": ["Attic"]}}
    assert _groups(got["ready"]["chips"]) == {"Online": {"Dialogue": ["Zed"]}, "Your devices": {"Dialogue": ["Home"], "Voice": ["Home"], "Decisions": ["Dee"]}}
    assert "Cee" in _groups(got["open"]["chips"])["Online"]["Dialogue"], "the open provider stays on screen"
    assert _groups(got["one"]["chips"]) == {"Your devices": {"Dialogue": ["Attic"]}}, "a row or a group with nothing in this view is not drawn"
    assert 'class="on" aria-pressed="true" onclick="pgSet(\'unset\')"' in got["unset"]["tog"]
    assert all('data-id="own-new"' in got[k]["add"] for k in got), "Custom provider shows in every view"


def test_unset_pills_are_dimmed_to_78_percent_and_come_back_on_hover_and_focus(test_client):
    import providers_page_ui
    css = providers_page_ui.CSS
    assert ".chip.off { opacity:0.78 }" in css and ".chip.off:hover, .chip.off:focus-visible { opacity:1 }" in css
    assert ".chip.active, .chip.off.active { opacity:1; border-color:var(--accent); background:color-mix(in srgb, var(--accent) 16%" in css, "the picked pill: the accent ring and a soft fill"
    assert "prefers-reduced-motion" in css and "animation" not in css.replace("animation:none", "")
    assert "#" not in "".join(re.findall(r"color:\s*#[0-9a-fA-F]{3,6}", css)), "theme variables only"


@needs_node
def test_a_pill_follows_the_task_it_sits_under(test_client, tmp_path):
    got = _draw(test_client, tmp_path,
                "const S = (state, status) => ({state, status: status || ''});\n"
                "PROVIDERS = [Object.assign(P('l','Local','pc',['dialogue','voice','decision'],'off'), {taskStates: {voice: S('ok'), decision: S('warn','Downloaded, not running')}}),\n"
                "  Object.assign(P('r','Remote','pc',['dialogue','voice','decision'],'warn'), {taskStates: {voice: S('off')}})];\n"
                "renderChips(null); out.all = grab(); pgSet('ready'); out.ready = grab(); pgSet('unset'); out.unset = grab(); renderChips('l'); out.open = grab();")
    pills = re.findall(r'title="([^"]*)"><span class="dot (\w+)"></span>(\w+)', got["all"]["chips"])
    assert pills == [("Not set up", "off", "Local"), ("warn", "warn", "Remote"),                          # Dialogue
                     ("Ready", "ok", "Local"), ("Not set up", "off", "Remote"),                          # Voice
                     ("Downloaded, not running", "warn", "Local"), ("warn", "warn", "Remote")]           # Decision (Remote's is unknown: the chat dot stays)
    assert "Ready 1" in got["all"]["tog"] and "Not set up 1" in got["all"]["tog"] and "All 2" in got["all"]["tog"]
    assert _groups(got["ready"]["chips"]) == {"Your devices": {"Voice": ["Local"]}}
    assert _groups(got["unset"]["chips"]) == {"Your devices": {"Voice": ["Remote"]}}, "a provider with a ready task is not listed as not set up"
    assert _groups(got["open"]["chips"]) == {"Your devices": {"Dialogue": ["Local"], "Voice": ["Remote"], "Decisions": ["Local"]}}, "the open one: its ready pill is hidden"


def test_voice_and_decision_states_come_from_what_is_installed_and_running(proxy_module):
    state = proxy_module._pill_state
    assert state({"installed": False, "state": "not_installed"}) == {"state": "off", "status": ""}
    assert state({"installed": True, "state": "ready", "label": "Running"}) == {"state": "ok", "status": ""}
    assert state({"installed": True, "state": "stopped", "label": "Stopped"}) == {"state": "warn", "status": "Downloaded, not running"}
    assert state({"installed": False, "installedModels": ["higgs"], "state": "not_installed"})["state"] == "warn"
    assert state({"installed": True, "state": "died", "label": "Stopped unexpectedly"})["status"] == "Stopped unexpectedly"


def test_other_devices_take_the_best_device_and_leave_out_what_cannot_be_known(proxy_module):
    from types import SimpleNamespace as R
    got = proxy_module._remote_task_states
    running = {"voice": {"installed": True, "state": "ready"}, "decisions": {"installed": False}}
    on = R(kind="courier", online=True, report=running)
    gone = R(kind="courier", online=False, report=running)
    unheard = R(kind="courier", online=False, report=None)
    assert got([]) == got([R(kind="server", online=True, report=None)]) == {"voice": {"state": "off", "status": ""}, "decision": {"state": "off", "status": ""}}
    assert got([gone, on])["voice"] == {"state": "ok", "status": ""} and got([on])["decision"]["state"] == "off"
    assert got([gone])["voice"] == {"state": "warn", "status": "Offline"}
    assert got([unheard]) == {}
    assert got([unheard, on]) == {"voice": {"state": "ok", "status": ""}}
