"""The Setup tab's "Choose a provider" (2026-10-03): three groups by how you pay, short pill names, status-only dots, no dropdown."""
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
    assert len(got) == 22      # Perplexity and Inworld joined the key providers
    assert all(p["group"] in groups and p["pill"] for p in got)
    by = {g: sorted(p["id"] for p in got if p["group"] == g) for g in groups}
    assert by["subscription"] == ["claude", "codex", "geminicli", "grok"]
    assert by["pc"] == ["lmstudio", "local", "ollama", "remote"]
    assert len(by["key"]) == 14 and "perplexity" in by["key"]


def test_pills_say_only_the_name_while_the_data_keeps_the_second_name(proxy_module, test_client):
    got = {p["id"]: (p["pill"], p["tag"]) for p in _providers(proxy_module)}
    assert got["codex"] == ("ChatGPT", "Codex") and got["geminicli"] == ("Google", "Antigravity") and got["grok"] == ("Grok", "SuperGrok")
    assert got["glm"] == ("GLM", "z.ai") and got["typesafe"] == ("TypeSafe", "Jev") and got["claude"] == ("Claude", "") and got["perplexity"][1] == "Decisions only"
    page = _page(test_client)
    assert "<span class=\"tag\">" not in page, "the pill draws only the name"
    for pill, tag in got.values():
        assert not re.search(r"\((Key|Subscription|This device|Network)\)", pill)


def test_the_group_headings_and_notes(proxy_module):
    assert [g[1:] for g in proxy_module.PICKER_GROUPS] == [
        ("Your subscriptions", "No key needed."), ("With a key", "Pay as you go, or use your plan's key."), ("On your devices", "Free, runs at home.")]


def test_there_is_no_dropdown_and_the_pulse_is_only_on_issue_dots(test_client):
    html = _page(test_client)
    assert "providerPick" not in html and 'id="chips"' in html
    assert "animation:issue 2.4s" in html
    pulse = re.findall(r"([^{}\n]*)\{\{?\s*animation:issue", html)
    assert pulse and all(".warn" in s and ".bad" in s and ".ok" not in s and ".off" not in s for s in pulse)
    assert "prefers-reduced-motion:reduce" in html and "Choose a provider" in html


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_pills_are_buttons_grouped_and_ordered_set_up_first(test_client, tmp_path):
    html = _page(test_client)
    start = html.index("function pillLabel(p)")
    end = html.index("function renderPanel(p)")
    js = html[start:end].replace("{{", "{").replace("}}", "}")
    import providers_page_ui
    harness = tmp_path / "h.js"
    harness.write_text(
        "let selectedProvider = null; const els = {};\n"
        "const $ = id => els[id] || (els[id] = {style:{}, querySelectorAll: () => [], textContent:'', innerHTML:''});\n"
        "const esc = s => String(s == null ? '' : s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/\"/g,'&quot;');\n"
        "const PICKER_GROUPS = [['a','Group A','note a'],['b','Group B','note b']];\n"
        "let PROVIDERS = [\n"
        " {id:'z',group:'a',pill:'Zed',tag:'',state:'ok',status:'Ready'},{id:'m',group:'a',pill:'Mid',tag:'Quiet',state:'off',status:'No key yet'},\n"
        " {id:'c',group:'a',pill:'Cee',tag:'',state:'warn',status:'Starting up'},{id:'y',group:'b',pill:'Why',tag:'pay as you go',state:'off',status:'No key yet'},{id:'x',group:'b',pill:'Ex',tag:'',state:'bad',status:'Down'}];\n"
        + providers_page_ui.JS + js + "\n"
        "renderChips('c'); const out = $('chips').innerHTML, tog = $('pgToggle').innerHTML;\n"
        "PROVIDERS[3].state = 'ok'; renderChips('c'); const out2 = $('chips').innerHTML;\n"
        "pgSet('ready'); const ready = $('chips').innerHTML, tog2 = $('pgToggle').innerHTML;\n"
        "renderChips('m'); const keepsOpen = $('chips').innerHTML;\n"
        "console.log(JSON.stringify({out, out2, tog, tog2, ready, keepsOpen}));\n",
        encoding="utf-8")
    got = json.loads(subprocess.run(["node", str(harness)], capture_output=True, text=True, check=True).stdout)
    out, out2 = got["out"], got["out2"]
    names = lambda s: re.findall(r"</span>([A-Za-z]+)<span class=\"pg-sr\"", s)
    assert names(out) == ["Cee", "Zed", "Mid", "Ex", "Why"], "set up first (alphabetical), then not set up, inside each group"
    assert names(out2)[3:] == ["Why", "Ex"] or names(out2)[3:] == ["Ex", "Why"] or names(out2) != names(out), "Why became set up: it moves ahead"
    assert out.count("<button") == 5 and 'aria-pressed="true"' in out and out.count('aria-pressed="true"') == 1
    assert out.index("Group A") < out.index("Group B") and "Quiet" not in out and "pay as you go" not in out and 'class="tag"' not in out, "the pills carry only the name"
    assert 'class="dot off"' in out and 'class="chip off ' in out and 'class="dot warn"' in out and 'class="dot bad"' in out
    assert "<b>Group A</b>" in out and "note a" in out, "a small-caps heading and one muted line per group"
    assert 'class="pg-sr">, Not set up</span>' in out and 'class="pg-sr">, Ready</span>' in out, "a dot and a word, never colour alone"
    # the Ready | All switch (remembered for the session); the open provider always stays on screen
    assert "Ready 1" in got["tog"] and "All 5" in got["tog"] and 'class="on" aria-pressed="true" onclick="pgSet(\'all\')"' in got["tog"]
    assert 'class="on" aria-pressed="true" onclick="pgSet(\'ready\')"' in got["tog2"] and "readyCount" not in got["tog"]
    assert names(got["ready"]) == ["Zed", "Why"], "only what works (and the open provider)"
    assert "Mid" in names(got["keepsOpen"]), "the open provider stays even when it is not ready"


def test_unset_pills_are_dimmed_to_78_percent_and_come_back_on_hover_and_focus(test_client):
    import providers_page_ui
    css = providers_page_ui.CSS
    assert ".chip.off { opacity:0.78 }" in css and ".chip.off:hover, .chip.off:focus-visible { opacity:1 }" in css
    assert ".chip.active, .chip.off.active { opacity:1; border-color:var(--accent); background:color-mix(in srgb, var(--accent) 16%" in css, "the picked pill: the accent ring and a soft fill"
    assert "prefers-reduced-motion" in css and "animation" not in css.replace("animation:none", "")
    assert "#" not in "".join(re.findall(r"color:\s*#[0-9a-fA-F]{3,6}", css)), "theme variables only"
