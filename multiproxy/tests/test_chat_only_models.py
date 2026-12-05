"""The chat tests ("Try a provider", "Check it like SkyrimNet", the Overview's Test) list only models that can answer a chat message (queue: quick-test-try-a-provider-lists-only-models-that-can-chat).
Nano-GPT's decision models are rows in the "Decisions" group: they get the kind Decisions, and the one shared rule (chatModels / chatUsable in the page) leaves them out."""
import json
import re
import shutil
import subprocess

import pytest

import model_kinds as mk
import skyrimnet_check_ui

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node isn't installed")

NANO_ROWS = [["nano/d3", "d3 (Decision Large)", "", False, "Decisions"], ["nano/typesafe/jev-latest", "Jev", "", False, "Decisions"],
             ["nano/gpt-4o-mini", "GPT-4o mini", "", False], ["nano/qwen", "Qwen", ""]]


def test_a_row_in_the_decisions_group_is_a_decisions_model_and_the_rest_stay_unknown():
    kinds = mk.row_kinds(NANO_ROWS)
    assert kinds == {"nano/d3": ["Decisions"], "nano/typesafe/jev-latest": ["Decisions"]}
    assert mk.row_kinds(NANO_ROWS, {"nano/qwen": ["Chat", "Vision"]})["nano/qwen"] == ["Chat", "Vision"]
    assert mk.row_kinds([["a", "A", ""]]) == {} and mk.row_kinds(None) == {}
    assert mk.row_kinds([["x", "X", "", False, "Decisions"]], {"x": ["Chat"]}) == {"x": ["Chat"]}, "what the provider itself reported wins"


def test_the_provider_list_carries_the_kinds(proxy_module):
    out = proxy_module._with_picker_info([{"id": "nano", "name": "Nano-GPT", "models": NANO_ROWS}, {"id": "openai", "name": "OpenAI", "models": [["openai/x", "X", ""]]}])
    assert out[0]["kinds"]["nano/d3"] == ["Decisions"] and "nano/gpt-4o-mini" not in out[0]["kinds"]
    assert "kinds" not in out[1], "a provider that says nothing about kinds stays as it was"


def _page_rule():
    import multiproxy
    src = open(multiproxy.__file__, encoding="utf-8").read()
    lines = [l for l in src.splitlines() if re.match(r"const (chatKind|chatModels|chatUsable) = ", l)]
    assert len(lines) == 3, "the one shared rule lives in the page once"
    return "\n".join(lines)


def _run(providers_json, tail):
    js = _page_rule() + f"\nconst P = {providers_json};\n" + tail
    out = subprocess.run([NODE, "-e", js], capture_output=True, timeout=30)
    assert out.returncode == 0, out.stderr.decode("utf-8", "replace")
    return json.loads(out.stdout.decode("utf-8"))


NANO = {"id": "nano", "testable": True, "any": None, "models": NANO_ROWS, "kinds": {"nano/d3": ["Decisions"], "nano/typesafe/jev-latest": ["Decisions"]}}
DEC_ONLY = {"id": "dec", "testable": True, "any": None, "models": [["dec/a", "A", "", False, "Decisions"]], "kinds": {"dec/a": ["Decisions"]}}
UNKNOWN = {"id": "unk", "testable": True, "any": None, "models": [["u/a", "A", ""], ["u/b", "B", ""]]}
TYPE_OWN = {"id": "own", "testable": True, "any": "kilo/provider/model", "models": []}
OFF = {"id": "off", "testable": False, "any": None, "models": [["o/a", "A", ""]]}


@needs_node
def test_a_provider_with_a_decision_model_and_a_chat_model_lists_only_the_chat_ones_and_unknown_stays():
    r = _run(json.dumps([NANO, UNKNOWN]), "console.log(JSON.stringify(P.map(p => chatModels(p).map(m => m[0]))))")
    assert r == [["nano/gpt-4o-mini", "nano/qwen"], ["u/a", "u/b"]]


@needs_node
def test_a_provider_with_only_decision_models_is_not_offered_but_one_you_can_type_into_or_that_is_off_follows_the_old_rule():
    r = _run(json.dumps([NANO, DEC_ONLY, UNKNOWN, TYPE_OWN, OFF]), "console.log(JSON.stringify(P.map(p => !!chatUsable(p))))")
    assert r == [True, False, True, True, False]


@needs_node
def test_a_saved_decision_choice_falls_back_to_the_first_chat_model():
    r = _run(json.dumps([NANO]), "const keep = 'nano/d3'; const ids = chatModels(P[0]).map(m => m[0]); console.log(JSON.stringify(ids.includes(keep) ? keep : ids[0]))")
    assert r == "nano/gpt-4o-mini"


def test_both_sections_use_the_same_rule():
    import multiproxy
    src = open(multiproxy.__file__, encoding="utf-8").read()
    assert "chatModels(p).map(" in src and "PROVIDERS.filter(chatUsable)" in src and "if (chatUsable(p))" in src, "Try a provider"
    assert "chatModels(p)" in skyrimnet_check_ui.JS and "PROVIDERS.filter(chatUsable)" in skyrimnet_check_ui.JS, "Check it like SkyrimNet"
    assert "includes('Chat')" not in skyrimnet_check_ui.JS, "no second copy of the rule"
