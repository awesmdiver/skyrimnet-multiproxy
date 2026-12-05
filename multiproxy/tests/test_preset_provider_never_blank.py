"""Make a preset never leaves the provider blank, and asks for the provider when it cannot find it (director, 2026-12-03).

The cause: SkyrimNet makes a provider's id from its name. "+ Add Custom Provider" saves `custom`; typing "MultiProxy" into Name makes it `multiproxy`. A preset made in between names
`custom`, which SkyrimNet then no longer has, so every task shows a blank provider. A made-up SkyrimNet folder in the test's own temp folder; nothing real is read or written.
"""
import json

import pytest
import yaml

import new_tasks as nt
import new_tasks_preset as ntp
import skyrimnet_import as si
from tests.test_new_tasks_preset import PROVIDERS, SETUP, TEN, World, js_run, needs_node, run

LAN = PROVIDERS.replace("id: mp\n    name: My Router\n    endpoint: http://127.0.0.1:8000", "id: router\n    name: Router\n    endpoint: http://gaming-pc:8001")
NAMED = PROVIDERS.replace("id: mp\n    name: My Router\n    endpoint: http://127.0.0.1:8000", "id: multiproxy\n    name: MultiProxy\n    endpoint: http://192.168.1.20:8000")
DEC = "  - id: multiproxy-decisions\n    name: MultiProxy Decisions\n    endpoint: http://192.168.1.20:8000/v1/systemone\n    api_style: systemone\n"


def world(tmp_path, providers=PROVIDERS, setup=SETUP):
    w = World(tmp_path)
    (w.net / "config" / "Providers.yaml").write_text(providers, encoding="utf-8")
    (w.net / "config" / "OpenRouter.yaml").write_text(setup, encoding="utf-8")
    return w


def make(w, picks=None, ticked=("a_single",)):
    setup = w.setup()
    found = si.preset_providers(setup, picks)
    setup = si.with_providers(setup, found)
    keys = ntp.preset_keys(setup, list(TEN), [])
    stamp = ntp.review(setup, keys, w.ports, classic="c", mod_of=lambda k: None, providers=found)["stamp"]
    got = run(ntp.save(setup, keys, list(ticked), "Mine", stamp, w.ports, str(w.out), classic="c", mod_of=lambda k: None, providers=found))
    return got, w.preset(got["file"]), found


def ids_in(doc):
    out = set()
    for v in doc["variants"].values():
        out |= {p.get("provider_id") for p in (v.get("model_params") or []) if isinstance(p, dict)}
    return out


# ---- the cause ---------------------------------------------------------------------------------------------------------------------------------------
def test_skyrimnet_makes_the_id_from_the_name_so_renaming_the_provider_changes_it():
    assert si.provider_id_for("Custom") == "custom" and si.provider_id_for("MultiProxy") == "multiproxy"
    assert si.provider_id_for("MultiProxy Decisions") == "multiproxy-decisions" and si.provider_id_for("  ") == "provider"


def test_a_setup_still_naming_the_old_id_after_the_rename_gets_the_real_one_in_every_task(tmp_path):
    """The player's own settings keep `custom` after the rename (SkyrimNet: "will silently break those slots"): the preset never names it."""
    w = world(tmp_path, NAMED.replace("192.168.1.20", "127.0.0.1"), SETUP.replace("provider_id: mp", "provider_id: custom"))
    got, doc, found = make(w)
    assert found["chat"]["id"] == "multiproxy" and "custom" not in ids_in(doc)
    assert ids_in(doc) <= {p["id"] for p in si.read_providers(str(w.net / "config"))}, "every provider the preset names is one SkyrimNet has"


def test_a_preset_that_would_still_name_a_missing_provider_is_never_written(tmp_path):
    flow = SETUP.replace("    b_rename:\n      model_name: nano/only\n      timeout: 99\n      model_params:\n        - provider_id: mp\n",
                         "    b_rename:\n      model_name: nano/only\n      timeout: 99\n      model_params: [{provider_id: gone}]\n")
    w = world(tmp_path, setup=flow)
    with pytest.raises(Exception) as e:
        make(w, ticked=("a_single",))
    assert e.value.code == "blank-provider" and [f for f in w.files() if f.startswith("Mine")] == []


# ---- found by name, or asked -----------------------------------------------------------------------------------------------------------------------
def test_a_provider_named_like_the_setup_steps_is_used_even_on_another_address(tmp_path):
    w = world(tmp_path, NAMED + DEC, SETUP.replace("provider_id: mp", "provider_id: multiproxy").replace(
        "      model_name: typesafe/jev-1.13\n      model_params:\n        - provider_id: other", "      model_name: typesafe/jev-1.13\n      model_params:\n        - provider_id: multiproxy-decisions"))
    got, doc, found = make(w)
    assert (found["chat"]["id"], found["chat"]["how"]) == ("multiproxy", "name") and (found["decisions"]["id"], found["decisions"]["how"]) == ("multiproxy-decisions", "name")
    assert doc["variants"]["a_single"]["model_params"][0]["provider_id"] == "multiproxy"
    assert doc["variants"]["decisions"]["model_name"] == "multiproxy/decisions" and doc["variants"]["decisions"]["model_params"][0]["provider_id"] == "multiproxy-decisions"
    assert got["decisions"] == "edit"


def test_decisions_sent_to_another_provider_stay_and_missing_ones_need_the_decisions_provider(tmp_path):
    w = world(tmp_path)
    setup = w.setup()
    assert si.decisions_plan(setup, None) == "stays", "the fixture sends Decisions to SomeCloud"
    _got, doc, _found = make(w)
    assert doc["variants"]["decisions"] == yaml.safe_load(SETUP)["openrouter"]["variants"]["decisions"]
    gone = world(tmp_path / "g", setup=SETUP.replace("      model_name: typesafe/jev-1.13\n      model_params:\n        - provider_id: other",
                                                     "      model_name: typesafe/jev-1.13\n      model_params:\n        - provider_id: custom-decisions"))
    assert si.decisions_plan(gone.setup(), None) == "needs"


def test_when_it_cannot_be_found_the_review_asks_and_the_save_waits_for_the_pick(tmp_path):
    w = world(tmp_path, LAN)
    setup = w.setup()
    found = si.preset_providers(setup)
    assert found["chat"] is None and found["choices"]["chat"] == [{"id": "router", "name": "Router"}], "only a plain http provider that is not SkyrimNet's own: no DeepSeek or SomeCloud"
    asked = ntp.providers_review(setup, found)
    assert asked["ask"]["chat"] == [{"id": "router", "name": "Router"}] and asked["ask"]["decisions"] is None
    with pytest.raises(Exception) as e:
        si.build_task_preset(si.with_providers(setup, found), [], "Mine", str(w.out), providers=found)
    assert e.value.code == "pick-provider" and str(e.value) == "Pick MultiProxy provider · Choose which SkyrimNet provider is MultiProxy first."
    got, doc, found = make(w, {"chat": "router"})
    assert found["chat"]["how"] == "picked" and doc["variants"]["a_single"]["model_params"][0]["provider_id"] == "router"
    assert ntp.providers_review(w.setup(), found)["ask"]["chat"], "a picked provider keeps its list, so the pick can be changed"


def test_with_no_provider_that_could_be_it_the_setup_steps_stay(tmp_path):
    w = world(tmp_path, PROVIDERS.replace("http://127.0.0.1:8000", "https://example.org"))
    found = si.preset_providers(w.setup())
    assert found["chat"] is None and found["choices"]["chat"] is None
    with pytest.raises(Exception) as e:
        si.build_task_preset(w.setup(), [], "Mine", str(w.out), providers=found)
    assert e.value.code == "not-connected"


def test_the_pick_is_remembered_by_id_and_forgotten_when_the_provider_is_gone(tmp_path):
    book = nt.NewTasks(str(tmp_path / "nt.json"))
    book.review("X:/net", [], set(), lambda k: None)
    book.remember_providers("X:/net", {"chat": "router", "other": "nope"})
    assert book.provider_picks("X:/net", {"router", "ds"}) == {"chat": "router"}
    assert book.provider_picks("X:/net", {"ds"}) == {} and book.provider_picks("X:/net", {"router"}) == {}, "dropped once it was gone"


# ---- every task its own name ---------------------------------------------------------------------------------------------------------------------
def test_every_task_with_a_multiproxy_entry_gets_its_own_name_and_one_sent_elsewhere_stays(tmp_path):
    w = world(tmp_path)
    setup = w.setup()
    keys = ntp.preset_keys(setup, ["a_single"], [])
    assert keys[0] == "a_single" and {"old_mixed", "old_only_mp", "b_mixed", "b_combine", "b_rename"} <= set(keys)
    assert "memory" not in keys and "a_cloud" not in keys
    stays = {r["key"]: r["providers"] for r in ntp.elsewhere(setup, keys, lambda k: None)}
    assert stays["memory"] == ["SomeCloud"] and stays["a_turns"] == ["DeepSeek"] and "a_single" not in stays


# ---- the page --------------------------------------------------------------------------------------------------------------------------------------
@needs_node
def test_the_popup_asks_for_the_provider_and_continue_waits_for_the_pick(tmp_path):
    w = world(tmp_path, LAN)
    setup = w.setup()
    found = si.preset_providers(setup)
    setup = si.with_providers(setup, found)
    keys = ntp.preset_keys(setup, ["a_single"], [])
    rev = {**ntp.review(setup, keys, w.ports, classic="c", mod_of=lambda k: None, providers=found), **ntp.providers_review(setup, found),
           "elsewhere": ntp.elsewhere(setup, keys, lambda k: None), "blocked": None, "otherWords": "Other tasks", "suggestedName": "Mine"}
    picked = {**rev, "providers": {"chat": {"id": "router", "name": "Router", "how": "picked"}, "decisions": None}}
    got = js_run(f"""
globalThis.jsq = s => String(s).replace(/[\\\\']/g, '');
ANSWERS = [{{ status: 200, body: {json.dumps(rev)} }}]; await ntpOpen(); const box = el('ntpBox'); out.before = box.innerHTML;
ANSWERS = [{{ status: 200, body: {json.dumps(picked)} }}]; await ntpPickProvider('chat', 'router'); out.after = box.innerHTML;
""")
    assert "Which provider is MultiProxy in SkyrimNet?" in got["before"] and ">Router</div>" in got["before"] and "DeepSeek</div>" not in got["before"]
    assert 'id="ntpNext"' in got["before"] and got["before"].split('id="ntpNext"')[1].split(">")[0].endswith("disabled"), "Continue is off until a provider is picked"
    assert 'aria-checked="true"' in got["after"] and not got["after"].split('id="ntpNext"')[1].split(">")[0].endswith("disabled")
    assert "These stay as they are, because SkyrimNet sends them to another provider:" in got["before"] and "memory" in got["before"]
