"""MultiProxy's task model names follow the task name SkyrimNet shows, all lower case with hyphens (director, 2026-12-03): one function makes them (routing.quick_switch_name),
the new names are read as their task, and the old ones (`multiproxy/<job key>`, any case) still are, so a SkyrimNet already set up keeps working untouched."""
import pytest

import routing
import task_choices

NEW = {
    "dialogue": "multiproxy/dialogue", "combat": "multiproxy/combat", "CharacterProfileGeneration": "multiproxy/character-profiles",
    "DiaryGeneration": "multiproxy/diary-generation", "memory": "multiproxy/memory", "gamemaster_evaluation": "multiproxy/gamemaster",
    "action_evaluation": "multiproxy/action-evaluation", "meta": "multiproxy/meta", "decisions": "multiproxy/decisions", "vision": "multiproxy/vision", "vision_quality": "multiproxy/vision-quality",
    "UniversalTranslator": "multiproxy/universal-translator", "AgentDefault": "multiproxy/ai-assistant",
}


@pytest.mark.parametrize("key,name", list(NEW.items()))
def test_each_builtin_task_gets_its_shown_name_in_lower_case_with_hyphens(key, name):
    assert routing.quick_switch_name(key) == name


def test_the_slug_rule():
    assert routing.task_slug("Character Profiles") == "character-profiles"
    assert routing.task_slug("  Rumour   Mill!  ") == "rumour-mill"
    assert routing.task_slug("A - B") == "a-b"                      # repeated hyphens collapse
    assert routing.task_slug("my_mod.task") == "my-modtask"         # underscores become hyphens; anything else but letters, digits and hyphens is dropped
    assert routing.task_slug("narrative_engine_director") == "narrative-engine-director" and routing.task_slug("agencyengine_impulse") == "agencyengine-impulse"
    assert routing.task_slug("???") == ""


def test_a_key_that_cannot_make_a_name_keeps_plain_multiproxy():
    assert routing.quick_switch_name("") == routing.RESERVED_MODEL and routing.quick_switch_name("a b/c") == routing.RESERVED_MODEL


def test_no_two_builtin_tasks_share_a_name():
    names = [routing.quick_switch_name(k) for k in routing.JOB_ORDER]
    assert len(names) == len(set(names))


@pytest.mark.parametrize("key,name", list(NEW.items()))
def test_new_and_old_names_are_both_read_as_their_task_in_any_case(key, name):
    for asked in (name, name.upper(), "multiproxy/" + key, "multiproxy/" + key.lower(), "MultiProxy/" + key.upper()):
        assert routing.job_from_name(asked) == key, asked


def test_spaces_in_a_typed_name_still_find_the_task_and_plain_names_stay_plain():
    assert routing.job_from_name("multiproxy/Character Profiles") == "CharacterProfileGeneration"
    assert routing.job_from_name("multiproxy/diary_generation") == "DiaryGeneration"          # read before this change too
    assert routing.job_from_name("multiproxy") is None and routing.job_from_name("multiproxy/") is None and routing.job_from_name("multiproxy/no-such-task") is None
    assert routing.job_from_name("local/decisions") is None                                   # (Decisions' local name keeps its own meaning, in decision_wiring)
    assert routing.is_reserved("multiproxy/gamemaster") and routing.is_reserved("multiproxy/gamemaster_evaluation")


def test_a_mod_task_is_named_from_its_name_and_its_old_name_still_works():
    assert routing.quick_switch_name("intel_story_dm") == "multiproxy/intel-story-dm"
    for asked in ("multiproxy/intel-story-dm", "multiproxy/intelstorydm", "multiproxy/intel_story_dm"):          # (the glued form was given out before 2026-12-03)
        assert routing.job_from_name(asked) == "intel_story_dm"
    assert routing.job_from_name("multiproxy/my_mod_job", ("my_mod_job",)) == "my_mod_job"
    assert routing.job_from_name("multiproxy/mymodjob", ("my_mod_job",)) == "my_mod_job"


def test_the_task_list_settings_shows_uses_the_new_names():
    rows = {r["key"]: r["name"] for r in task_choices.task_names({"gamemaster_evaluation": {}, "CharacterProfileGeneration": {}}, {}, {})}
    assert rows == {"gamemaster_evaluation": "multiproxy/gamemaster", "CharacterProfileGeneration": "multiproxy/character-profiles"}
