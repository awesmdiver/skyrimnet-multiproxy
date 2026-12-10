"""A quick llama.cpp update no longer says it failed (2026-12-07, seen live: downloaded in 5 seconds, installed, and the Overview's pop-up said it didn't go through).

The pop-up judges an update by what is really there (the installed build, the build a device reports), not by whether it happened to see the job running. Fake data only.
"""
import json
import logging

import httpx
import pytest

import local_models
import overview
from tests.test_other_pcs_screen import NODE
from tests.test_update_courier_overview import devs, machine, page, words

node = pytest.mark.skipif(NODE is None, reason="Node isn't installed")

OLD, NEW = "b13000", "b13500"
ENGINE = overview.update_entry("llama.cpp", NEW, {"to": "local", "scroll": "lmEngine"})
FAILED = "Update didn't go through"
REASON = "Download failed · The site answered `404`. Press **Download** to try again."


def this_pc():
    m = machine("", "This device")
    m.pop("id")
    m["updates"] = [ENGINE]
    return m


def _draw(m):
    return "ovHtml(" + json.dumps({"machines": [m], "mcols": {}, "tiles": [], "groups": [], "cols": {}}) + ");\n"


def local_state(build, download=None):
    return "lmState = " + json.dumps({"engine": {"build": build, "download": download}, "catalog": [], "installed": []}) + ";\n"


def press_here(after_press, before="", then=""):
    """Press Update on this PC's line. `after_press` is what the page's own reload finds, `then` runs later. -> the pop-up's words."""
    js = (before + _draw(this_pc()) + "lmAct = async fn => { await fn(); " + after_press + " };\n" +
          "await ovUpStart('this', 'engine');\n" + then + "\nclearInterval(ovUpTimer); posted.push(ovUpPopHtml('this'));")
    got = page([this_pc()], {}, [], extra=js)
    return words(got["posted"][-1]).replace("&#39;", "'")


# Time passes, and the page looks again.
LATER = "ovUpRun['this|engine'].at -= OV_UP_START_MS + 1000; ovUpSettleAll();"


@node
class TestThisPc:
    def test_over_before_the_first_look_is_updated_not_failed(self):
        pop = press_here(local_state(NEW, {"state": "done", "percent": 100}), before=local_state(OLD), then=LATER)
        assert "✓ Updated" in pop and FAILED not in pop

    def test_the_installed_build_is_enough_even_with_no_job_to_read(self):
        assert "✓ Updated" in press_here(local_state(NEW), before=local_state(OLD))

    def test_seen_running_then_finished_while_the_overview_still_offers_it(self):
        pop = press_here(local_state(OLD, {"state": "running", "percent": 40}), before=local_state(OLD),
                         then=local_state(NEW, {"state": "done", "percent": 100}) + "ovUpSettleAll();")
        assert "✓ Updated" in pop and FAILED not in pop

    def test_a_real_failure_says_the_engines_own_reason(self):
        pop = press_here(local_state(OLD, {"state": "error", "error": REASON}), before=local_state(OLD))
        assert "The site answered" in pop and "✓ Updated" not in pop

    def test_nothing_happening_is_still_a_failure_after_a_while(self):
        pop = press_here(local_state(OLD), before=local_state(OLD), then=LATER)
        assert FAILED in pop and "✓ Updated" not in pop

    def test_a_failed_line_goes_once_the_new_build_is_there(self):
        pop = press_here(local_state(OLD, {"state": "error", "error": REASON}), before=local_state(OLD), then=local_state(NEW) + "ovUpSettleAll();")
        assert "✓ Updated" in pop and "404" not in pop


def report(version=None, claude=None):
    rep = {"programs": [{"id": "llamacpp", "installed": True, "version": version}]}
    if claude:
        rep["claude"] = claude
    return "opState = " + json.dumps({"servers": [{"id": "MSI", "kind": "courier", "online": True, "report": rep}]}) + ";\n"


def press_other(key, kind, version, after_press, then=""):
    m = machine("MSI", "MSI")
    m["updates"] = [overview.update_entry("Claude" if kind == "claude" else "llama.cpp", version, {"to": "other", "openPc": "MSI"})]
    item = {"key": key, "what": m["updates"][0]["what"], "version": version, "kind": kind, "id": "MSI"}
    js = (_draw(m) + "ovUpBy.MSI = { name: 'MSI', items: [" + json.dumps(item) + "], m: " + json.dumps(m) + " };\n" +
          "ovUpAction = async () => { " + after_press + " };\n" +
          "await ovUpStart('MSI', '" + key + "');\n" + then + "\nclearInterval(ovUpTimer); posted.push(ovUpPopHtml('MSI'));")
    got = page([m], devs(MSI=8), [], extra=js)
    return words(got["posted"][-1]).replace("&#39;", "'")


LATER_OTHER = "ovUpRun['MSI|engine'].at -= OV_UP_START_MS + 1000; ovUpSettleAll();"


@node
class TestASecondDevice:
    def test_an_engine_update_over_before_the_first_look_is_updated(self):
        pop = press_other("engine", "engineOther", NEW, report(NEW), then=LATER_OTHER)
        assert "✓ Updated" in pop and FAILED not in pop

    def test_the_tab_letting_go_of_an_update_that_never_arrived_is_not_a_success(self):
        pop = press_other("engine", "engineOther", NEW, report(OLD) + "opEngUpdating.MSI = { want: 'b13500', from: 'b13000', since: Date.now() };",
                          then="delete opEngUpdating.MSI; ovUpSettleAll();")          # (the tab gives up after twenty minutes)
        assert FAILED in pop and "✓ Updated" not in pop

    def test_its_refusal_is_said(self):
        pop = press_other("engine", "engineOther", NEW, report(OLD) + "opEngFail.MSI = { build: 'b13500', why: 'get' };")
        assert "Couldn't download engine" in pop

    def test_claude_installed_before_the_first_look_is_updated_even_with_an_old_warning_line(self):
        pop = press_other("claude", "claude", "2.3.0", report(claude={"state": "ready", "version": "2.3.0", "latestVersion": "2.3.0", "updateAvailable": False}) +
                          "global.ccLine = { MSI: { kind: 'warn', text: 'Something old' } };")
        assert "✓ Updated" in pop and "Something old" not in pop


@node
def test_a_courier_that_only_went_offline_is_not_updated():
    m = machine("MSI", "MSI")
    item = {"key": "courier", "what": "Courier", "version": "1.8", "kind": "courier", "id": "MSI"}
    gone = devs(MSI=7)
    gone["MSI"]["online"] = False
    got = page([m], gone, [], extra="posted.push([ovUpLive(" + json.dumps(item) + ", null), ovUpCurrent(" + json.dumps(item) + ")]);")
    assert got["posted"][-1] == [{}, False]


@pytest.mark.asyncio
async def test_an_update_that_cannot_start_writes_one_line_with_the_reason(proxy_module, monkeypatch, caplog):
    async def refuse(build=""):
        raise local_models.LocalModelError(400, "Not enough room · Free some space and try again.")
    monkeypatch.setattr(proxy_module.local_svc, "update_engine", refuse)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=proxy_module.app), base_url="http://127.0.0.1") as client:
        with caplog.at_level(logging.WARNING):
            r = await client.post("/config/local-models/engine/update", json={})
    assert r.status_code == 400
    assert [x.getMessage() for x in caplog.records if x.getMessage().startswith("Engine update didn't start")] == ["Engine update didn't start: Not enough room · Free some space and try again."]
