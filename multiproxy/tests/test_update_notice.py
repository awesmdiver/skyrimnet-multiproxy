"""The new-version link above the cog (2026-11-21): shown on every tab only while a newer version is known, nothing otherwise.

The page's own script (settings_ui.JS, the tu* functions) runs under Node with a stand-in link; the route is tested through the real app.
"""
import json
import shutil
import subprocess

import pytest

import settings_ui

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node isn't installed")


def _tu_script() -> str:
    js = settings_ui.JS
    return js[js.index("const TU_WORDS"):js.index("async function stLoad()")]


def _run(updates: list) -> list:
    """Feed each update answer to tuSet and report what the link looked like after it."""
    prog = (
        "const link = { hidden: true, textContent: '', title: '', href: '' };\n"
        "const document = { getElementById: id => id === 'tabUpdate' ? link : null, addEventListener() {}, hidden: false };\n"
        + _tu_script() + "\n"
        "const out = [];\n"
        f"for (const u of {json.dumps(updates)}) {{ tuSet(u); out.push({{ hidden: link.hidden, text: link.textContent, title: link.title, href: link.href }}); }}\n"
        "console.log(JSON.stringify(out));\n"
    )
    r = subprocess.run([NODE, "-e", prog], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_the_link_sits_on_the_tagline_out_of_the_flow_and_starts_hidden(test_client):
    h = test_client.get("/").text
    tagline = h[h.index('<div class="subtitle">'):h.index('<div class="tabs">')]
    assert 'id="tabUpdate" hidden target="_blank" rel="noopener noreferrer"' in tagline
    rule = h.split(".tab-update {")[1].split("}")[0]
    assert "position:absolute" in rule and "white-space:nowrap" in rule          # it takes no room: nothing moves when it comes or goes
    assert "scrollbar-width:none" not in settings_ui.CSS          # the tab row's scrollbar is the sign of more tabs: no notice hides it
    assert ".tab-update:hover { text-decoration:underline }" in h


def test_the_link_is_on_the_page_for_every_tab_and_refreshed_when_one_opens(test_client):
    h = test_client.get("/").text
    assert "tuRefresh()" in h.split("function showMainTab(which)")[1].split("speedsTimerSync()")[0], "every tab switch asks (at most once a minute)"
    assert h.count('id="tabUpdate"') == 1, "one link above the tabs, not one per pane"


def test_the_route_answers_with_the_update_state(test_client, proxy_module, monkeypatch):
    async def newer():
        return {"tag": "v99.0.0", "url": "https://example.test/r99"}
    monkeypatch.setattr(proxy_module, "_fetch_latest_release", newer)
    test_client.post("/config/settings/check-update")
    d = test_client.get("/config/update-state").json()
    assert d["state"] == "available" and d["latest"] == "99.0.0" and d["url"] == proxy_module.FATELESS_PAGE_URL          # (where to get it is always MultiProxy's Fateless page, #837)


@needs_node
def test_shown_only_when_available_with_the_right_words_and_target():
    out = _run([{"state": "available", "latest": "4.3.0", "url": "https://github.com/x/y/releases/tag/v4.3.0"}])
    assert out[0] == {"hidden": False, "text": "New version 4.3.0", "title": "A new version of MultiProxy is available. See what's new.", "href": "https://github.com/x/y/releases/tag/v4.3.0"}


@needs_node
def test_nothing_for_current_unknown_failed_or_an_unsafe_address():
    cases = [{"state": "current", "latest": "4.1.0", "url": "https://x.test/r"}, {"state": "unknown", "latest": None, "url": "https://x.test/r"}, {}, None,
             {"state": "available", "latest": "9.9.9", "url": "javascript:alert(1)"}, {"state": "available", "latest": "9.9.9", "url": ""}]
    assert all(o["hidden"] for o in _run(cases))


@needs_node
def test_it_appears_at_once_and_goes_when_the_version_becomes_current():
    out = _run([{"state": "available", "latest": "4.3.0", "url": "https://x.test/r"}, {"state": "current", "latest": "4.3.0", "url": "https://x.test/r"}])
    assert [o["hidden"] for o in out] == [False, True]


def test_check_now_and_the_settings_load_feed_the_link():
    js = settings_ui.JS
    assert "tuSet(d);" in js.split("async function stCheckNow")[1].split("stRender()")[0]
    assert "tuSet((stState.about || {}).update);" in js.split("async function stLoad")[1].split("stRender()")[0]
    assert "Updated" not in js and "New version available" in js, "the Settings About line is unchanged"


def test_a_test_build_newer_than_the_release_shows_nothing_and_an_older_build_does(proxy_module, monkeypatch):
    import asyncio

    async def release():
        return {"tag": "v4.3.0", "url": "https://example.test/r"}
    monkeypatch.setattr(proxy_module, "_fetch_latest_release", release)
    monkeypatch.setattr(proxy_module, "PROXY_VERSION", "4.3.1-test4")
    assert asyncio.run(proxy_module._check_for_update())["state"] == "current"
    monkeypatch.setattr(proxy_module, "PROXY_VERSION", "4.1.0")
    assert asyncio.run(proxy_module._check_for_update())["state"] == "available"
    monkeypatch.setattr(proxy_module, "PROXY_VERSION", "4.3.0")
    assert asyncio.run(proxy_module._check_for_update())["state"] == "current"
