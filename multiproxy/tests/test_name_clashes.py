"""Two SkyrimNet tasks sending the same MultiProxy name (director, 2026-12-03): MultiProxy can't tell them apart, so Quick Switch says so at the top, one amber line per clash,
naming the tasks and the name each should get; Routing's entry for such tasks gets the short line. Detection is task_choices.name_clashes over SkyrimNet's task table."""
import re

import routing_map_ui
import task_choices as tc
from tests.test_overview import needs_node
from tests.test_quick_switch_card import card, data, many


def t(*models):
    return {"models": list(models), "providers": [None] * len(models)}


def clashes(table):
    return tc.name_clashes(table)


# ---- detection -------------------------------------------------------------------------------------------------------------------------------------------
def test_the_same_name_twice_names_both_tasks_and_renames_the_one_it_does_not_belong_to():
    got = clashes({"dialogue": t("multiproxy/dialogue"), "vision": t("multiproxy/vision"), "combat": t("multiproxy/vision")})
    assert [(c["name"], c["keys"], c["owner"], c["fix"]) for c in got] == [("multiproxy/vision", ["combat", "vision"], "vision", ["combat"])]
    assert got[0]["line"] == "Tasks share a name · Vision and Combat both send `multiproxy/vision`. In SkyrimNet, open **AI > Models** and give Combat the name `multiproxy/combat`."


def test_plain_multiproxy_inherited_from_dialogue_names_every_task_and_their_own_names():
    got = clashes({"dialogue": t("multiproxy"), "memory": t(), "meta": t(), "vision": t("multiproxy/vision")})
    assert len(got) == 1 and got[0]["name"] == "multiproxy" and got[0]["owner"] is None and set(got[0]["fix"]) == {"dialogue", "memory", "meta"}
    assert got[0]["line"] == ("Tasks share a name · Dialogue, Memory and Meta all send `multiproxy`. In SkyrimNet, open **AI > Models** and give Dialogue the name `multiproxy/dialogue`, "
                              "Memory the name `multiproxy/memory` and Meta the name `multiproxy/meta`.")


def test_tasks_inheriting_dialogues_own_name_clash_with_dialogue_and_many_get_one_short_instruction():
    got = clashes({"dialogue": t("multiproxy/dialogue"), "memory": t(), "meta": t(), "vision": t(), "combat": t()})
    assert len(got) == 1 and got[0]["owner"] == "dialogue" and "dialogue" not in got[0]["fix"]
    assert got[0]["line"].endswith("give every task but Dialogue its own name. **Settings** lists every name.")


def test_a_name_that_belongs_to_another_task_is_caught_even_when_only_one_task_sends_it():
    got = clashes({"dialogue": t("multiproxy/dialogue"), "combat": t("multiproxy/vision"), "vision": t("gpt-x")})
    assert got[0]["line"] == "Task name clash · Combat sends `multiproxy/vision`, which is Vision's name. In SkyrimNet, open **AI > Models** and give Combat the name `multiproxy/combat`."


def test_own_names_old_or_new_and_other_providers_are_fine():
    assert clashes({"dialogue": t("multiproxy/dialogue"), "gamemaster_evaluation": t("multiproxy/gamemaster_evaluation"), "memory": t("MultiProxy/Memory", "deepseek-chat"),
                    "vision": t("gpt-x"), "combat": t("gpt-x")}) == []
    assert clashes({"dialogue": t("gpt-x"), "memory": t(), "meta": t()}) == [], "a list with no MultiProxy name: nothing of ours to clash"
    assert clashes({}) == [] and clashes(None) == []


def test_decisions_inheriting_dialogue_is_not_a_clash():
    assert clashes({"dialogue": t("multiproxy/dialogue"), "decisions": t()}) == []


# ---- the lines ----------------------------------------------------------------------------------------------------------------------------------------------
def lines(h):
    return re.findall(r'<div class="mp-wl lm-warn ov-warnline qs-clash" title="([^"]*)"', h)          # (mpWarn: the plain words are its hover)


@needs_node
def test_quick_switch_shows_one_amber_line_per_clash_at_the_top_and_none_without_one():
    c = clashes({"dialogue": t("multiproxy/dialogue"), "vision": t("multiproxy/vision"), "combat": t("multiproxy/vision")})
    h = card(data(many(2), nameClashes=c))
    assert lines(h) == ["Tasks share a name · Vision and Combat both send multiproxy/vision. In SkyrimNet, open AI &gt; Models and give Combat the name multiproxy/combat."]
    assert h.index("qs-clash") < h.index('class="qs-slim"') < h.index('id="qsBody"'), "seen first, above the table"
    assert "qs-clash" not in card(data(many(2), nameClashes=[])) and "qs-clash" not in card(data(many(2))), "no clash: no line, no success note"


@needs_node
def test_more_than_three_clashes_show_three_then_and_n_more_with_show_all():
    five = [{"name": f"multiproxy/x{i}", "keys": ["a", "b"], "line": f"Clash {i}.", "short": ""} for i in range(5)]
    h = card(data(many(1), nameClashes=five))
    assert lines(h) == ["Clash 0.", "Clash 1.", "Clash 2.", "And 2 more"] and ">Show all</button>" in h
    assert lines(card(data(many(1), nameClashes=five), "qs.clashAll = true;\n")) == [f"Clash {i}." for i in range(5)]


def test_routing_draws_the_short_line_for_an_entry_that_stands_for_clashing_tasks():
    js = routing_map_ui.JS if hasattr(routing_map_ui, "JS") else "".join(v for v in vars(routing_map_ui).values() if isinstance(v, str) and "fmNotesHtml" in v)
    assert "fm.data.nameClashes" in js and "mpWarn(c.short" in js and "c.keys.filter(k => keys.includes(k)).length < 2" in js
    c = clashes({"dialogue": t("multiproxy/dialogue"), "vision": t("multiproxy/vision"), "combat": t("multiproxy/vision")})[0]
    assert c["short"] == "Task name clash · Vision and Combat all send `multiproxy/vision`, so MultiProxy can't tell them apart. Give each its own name in SkyrimNet (**AI > Models**)."
