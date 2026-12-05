"""Quick Switch names each task: `multiproxy/<task>` (2026-11-23). The preset gives every task its own name, so Dialogue and Combat are told apart by name."""
import pytest
from fastapi import HTTPException

import multiproxy
import routing
import task_choices
import skyrimnet_import as si


@pytest.mark.parametrize("name,expected", [
    ("multiproxy", True), ("MultiProxy", True), ("  multiproxy  ", True), ("multiproxy/dialogue", True), ("MULTIPROXY/Combat", True),
    ("multiproxy/", True), ("multiproxy/not_a_task", True),
    ("multiproxy-x/y", False), ("multiproxyx", False), ("xmultiproxy/combat", False), ("job/combat", False), ("openrouter/multiproxy", False), ("", False), (None, False),
])
def test_which_names_are_the_quick_switch_name(name, expected):
    assert routing.is_reserved(name) is expected


@pytest.mark.parametrize("name,expected", [
    ("multiproxy/combat", "combat"), ("MultiProxy/Dialogue", "dialogue"), (" multiproxy/ memory ", "memory"), ("multiproxy/Dialogue", "dialogue"),
    ("job/combat", "combat"),
    ("multiproxy", None), ("multiproxy/", None), ("multiproxy/zzz_no_such_task", None), ("multiproxy-x/combat", None), ("multiproxyx/combat", None), ("", None), (None, None),
])
def test_the_task_a_name_carries(name, expected):
    assert routing.job_from_name(name or "") == expected


def test_a_task_an_unknown_task_is_known_when_skyrimnet_has_it():
    assert routing.job_from_name("multiproxy/my_mod_job") is None
    assert routing.job_from_name("multiproxy/my_mod_job", ("my_mod_job",)) == "my_mod_job"


def test_the_name_the_preset_gives_a_task():
    assert routing.quick_switch_name("combat") == "multiproxy/combat" and routing.quick_switch_name("my.mod-job_2") == "multiproxy/mymod-job-2"
    assert routing.quick_switch_name("") == "multiproxy" and routing.quick_switch_name("has space") == "multiproxy" and routing.quick_switch_name(None) == "multiproxy"
    assert si._qs_name("default") == "multiproxy/dialogue" and si._qs_name("combat") == "multiproxy/combat"


def _plan(monkeypatch, settings, model):
    monkeypatch.setattr(multiproxy, "_routing_settings", lambda: routing.clean_settings(settings))
    req = multiproxy.ChatRequest(model=model, messages=[{"role": "user", "content": "hi"}])
    return multiproxy._routing_plan(req, type("R", (), {"headers": {}})())


ROUTES = {"routes": {"dialogue": {"ais": ["lmstudio/talk"], "how": "order"}, "combat": {"ais": ["lmstudio/fight"], "how": "order"}, "memory": {"ais": ["lmstudio/recall"], "how": "order"}},
          "everything_else": {"ais": ["lmstudio/other"], "how": "order"}}


def test_dialogue_and_combat_are_told_apart_by_name_and_answered_by_different_routes(monkeypatch):
    d, c = _plan(monkeypatch, ROUTES, "multiproxy/dialogue"), _plan(monkeypatch, ROUTES, "multiproxy/combat")
    assert d.route["ais"] == ["lmstudio/talk"] and c.route["ais"] == ["lmstudio/fight"]
    assert d.recognition.keys == ("dialogue",) and d.recognition.how == routing.HOW_NAME and d.recognition.certain
    assert c.recognition.keys == ("combat",) and c.recognition.certain


def test_a_named_task_with_no_route_is_answered_by_everything_else_never_a_404(monkeypatch):
    p = _plan(monkeypatch, {"routes": {"dialogue": ROUTES["routes"]["dialogue"]}, "everything_else": ROUTES["everything_else"]}, "multiproxy/combat")
    assert p.route["ais"] == ["lmstudio/other"] and p.job == routing.EVERYTHING_ELSE


def test_a_named_task_with_no_route_and_no_everything_else_says_to_choose(monkeypatch):
    with pytest.raises(HTTPException) as e:
        _plan(monkeypatch, {"routes": {"dialogue": ROUTES["routes"]["dialogue"]}}, "multiproxy/combat")
    assert e.value.status_code == 404 and "Quick Switch" in e.value.detail


@pytest.mark.parametrize("model", ["multiproxy", "multiproxy/", "multiproxy/zzz_no_such_task"])
def test_the_plain_name_and_an_unknown_task_are_the_no_key_fallback(monkeypatch, model):
    p = _plan(monkeypatch, {"routes": {"memory": ROUTES["routes"]["memory"]}, "everything_else": ROUTES["everything_else"]}, model)
    assert p.route["ais"] == ["lmstudio/other"] and p.job == routing.EVERYTHING_ELSE


@pytest.mark.parametrize("model", ["multiproxy", "multiproxy/combat", "MultiProxy/Dialogue", "multiproxy/zzz"])
def test_classic_use_answers_every_form_of_the_name_the_usual_way(monkeypatch, model):
    assert _plan(monkeypatch, {}, model) is None


@pytest.mark.asyncio
@pytest.mark.parametrize("model", ["multiproxy/combat", "multiproxy"])
async def test_a_classic_request_is_answered_as_one_with_no_model(monkeypatch, model):
    seen = {}

    async def by_model(req, request, rid):
        seen["model"] = req.model
        return "ok"
    monkeypatch.setattr(multiproxy, "_routing_plan", lambda req, request: None)
    monkeypatch.setattr(multiproxy, "_answer_by_model", by_model)
    req = multiproxy.ChatRequest(model=model, messages=[{"role": "user", "content": "hi"}])
    assert await multiproxy._chat_completions_impl(req, None, "r1") == "ok" and seen["model"] is None


def test_a_name_that_only_starts_with_multiproxy_is_an_ordinary_model_name(monkeypatch):
    assert _plan(monkeypatch, ROUTES, "multiproxy-x/y") is None


def test_the_preset_flag_and_the_managed_cards_treat_both_forms_the_same():
    import preset_flag
    table = {"combat": {"models": ["multiproxy/combat"]}, "memory": {"models": ["multiproxy"]}, "vision": {"models": ["claude-x"]}, "odd": {"models": ["multiproxy-x/y"]}}
    assert preset_flag.jobs_using_name(table) == ["combat", "memory"]


def test_settings_lists_each_tasks_own_name():
    rows = task_choices.task_names({"combat": {}, "my_job": {}, "decisions": {}}, {"memory": "name"}, {"dialogue": {}})
    names = {r["key"]: r["name"] for r in rows}
    assert names["combat"] == "multiproxy/combat" and names["my_job"] == "multiproxy/my-job" and names["dialogue"] == "multiproxy/dialogue" and "decisions" not in names
    assert [r["key"] for r in rows].index("dialogue") < [r["key"] for r in rows].index("my_job")
