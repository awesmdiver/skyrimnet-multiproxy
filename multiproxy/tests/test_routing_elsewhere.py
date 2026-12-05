"""A job SkyrimNet sends to OpenRouter (2026-10-23): the Routing tab says so by name instead of "not set up" with nothing tying the model to SkyrimNet. SkyrimNet's own provider block
says, per model, which provider it goes to (`model_params[].provider_id`); a model sent to OpenRouter never reaches MultiProxy (which no longer carries it)."""
import json
import shutil
import subprocess

import pytest

import routing
import routing_view
from tests.test_routing_tab import HARNESS, NODE, _build, _run_node
import routing_ui

PLUGIN_JOBS = ("agencyengine_resolve", "agencyengine_impulse", "intel_story_dm", "sever_background", "snrom_background", "bioforge", "snrom_judgement")


def _doc(only_openrouter=True):
    """SkyrimNet's provider block as the director's own looked (names and provider ids only): two jobs wholly on OpenRouter, two split between MultiProxy and OpenRouter, three on MultiProxy."""
    mp, orr = {"provider_id": "skyrimnet-multiproxy"}, {"provider_id": "openrouter"}
    same = {"default_params": {"max_tokens": 4096, "temperature": 1}}
    return {"model_name": "deepseek/deepseek-flash", "model_params": [mp], "default_params": {"max_tokens": 4096, "temperature": 1}, "variants": {
        "agencyengine_resolve": {**same, "model_name": "google/gemma-4-31b-it", "model_params": [orr]},
        "agencyengine_impulse": {**same, "model_name": "claude-sonnet-5-5", "model_params": [mp]},
        "intel_story_dm": {**same, "model_name": "google/gemma-4-31b-it", "model_params": [orr]},
        "sever_background": {**same, "model_name": "claude-sonnet-5.5, google/gemma-4-31b-it", "model_params": [mp, orr]},
        "snrom_background": {**same, "model_name": "claude-sonnet-5-5, google/gemma-4-31b-it", "model_params": [mp, orr]},
        "bioforge": {**same, "model_name": "deepseek/deepseek-flash", "model_params": [mp]},
        "snrom_judgement": {**same, "model_name": "deepseek/deepseek-flash", "model_params": [mp]},
        "memory": {"default_params": {"max_tokens": 4000, "temperature": 0.4}, "model_name": "deepseek/deepseek-flash", "model_params": [mp]}}}


def _view(doc=None, groups=True):
    table = routing.settings_table(doc if doc is not None else _doc())
    v = _build(table=table, reachable=[{"id": "claude-sonnet-5-5", "owned_by": "anthropic"}, {"id": "claude-sonnet-5.5", "owned_by": "anthropic"}, {"id": "deepseek/deepseek-flash", "owned_by": "deepseek"}])
    return v, table


def job_of(v, key):
    return next(j for j in v["jobs"] if j["key"] == key)


# ---- what SkyrimNet's settings say ----
def test_the_table_carries_the_provider_of_each_model_in_order():
    t = routing.settings_table(_doc())
    assert t["agencyengine_resolve"]["providers"] == ["openrouter"] and t["agencyengine_resolve"]["models"] == ["google/gemma-4-31b-it"]
    assert t["sever_background"]["models"] == ["claude-sonnet-5.5", "google/gemma-4-31b-it"] and t["sever_background"]["providers"] == ["skyrimnet-multiproxy", "openrouter"]
    assert t["dialogue"]["providers"] == ["skyrimnet-multiproxy"]
    odd = routing.settings_table({"model_name": "a, b", "model_params": [{"provider_id": "x"}, {"provider_id": "y"}, {"provider_id": "z"}], "variants": {"j": {"model_name": "a", "model_params": []}}})
    assert odd["dialogue"]["providers"] == [None, None] and odd["j"]["providers"] == [None], "ids that do not line up with the names are not guessed"
    assert routing.elsewhere_name("openrouter") == "OpenRouter" and routing.elsewhere_name("my-OpenRouter-2") == "OpenRouter"
    assert routing.elsewhere_name("skyrimnet-multiproxy") is None and routing.elsewhere_name("some-other") is None and routing.elsewhere_name(None) is None


def test_the_view_marks_what_goes_elsewhere_and_what_does_not():
    v, _ = _view()
    assert job_of(v, "agencyengine_resolve")["elsewhere"] == [{"model": "google/gemma-4-31b-it", "provider": "OpenRouter"}]
    assert job_of(v, "sever_background")["elsewhere"] == [{"model": "google/gemma-4-31b-it", "provider": "OpenRouter"}]
    assert job_of(v, "memory")["elsewhere"] == [] and job_of(v, "agencyengine_impulse")["elsewhere"] == []
    gem = next(a for a in v["ais"] if a["id"] == "google/gemma-4-31b-it")
    assert gem["setIn"] == "OpenRouter" and gem["place"] == "elsewhere" and gem["state"] == "idle" and gem["kind"] == "OpenRouter, set in SkyrimNet", "grey, never a fault"
    assert {"id": "elsewhere", "name": "Set in SkyrimNet", "caption": "SkyrimNet sends these to a provider MultiProxy does not support."} in v["places"]
    assert not any(p["id"] == "lost" for p in v["places"]), "the model was never asked of MultiProxy, so it is not 'not reachable'"


def test_a_model_also_named_under_multiproxy_stays_ordinary_and_no_settings_changes_nothing():
    doc = _doc()
    doc["variants"]["bioforge"] = {"model_name": "google/gemma-4-31b-it", "model_params": [{"provider_id": "skyrimnet-multiproxy"}]}
    v, _ = _view(doc)
    gem = next(a for a in v["ais"] if a["id"] == "google/gemma-4-31b-it")
    assert gem["setIn"] is None and gem["place"] == "lost"
    v2 = _build(table={}, reachable=[])
    assert all(j["elsewhere"] == [] for j in v2["jobs"]) and all(a["setIn"] is None for a in v2["ais"])
    v3, _ = _view({"model_name": "gemma", "variants": {"j": {"model_name": "gemma"}}})
    assert job_of(v3, "dialogue")["elsewhere"] == [] and all(a["setIn"] is None for a in v3["ais"])


# ---- the page ----
def _page(tmp_path, view, open_key, extra=""):
    script = HARNESS + routing_ui.ROUTING_JS + "\nrtView = " + json.dumps(view) + ";\nrtOpenKey = " + json.dumps(open_key) + ";\nconst job = rtJobByKey(rtOpenKey);\n" + r"""
global.jsq = s => String(s);
els.rtJobCard = { scrollIntoView() {} };
const out = { card: rtJobCard(job), label: rtGroupLabel(job), names: rtNames(job) };
""" + extra + "\nconsole.log(JSON.stringify(out));\n"
    return _run_node(tmp_path, script)
