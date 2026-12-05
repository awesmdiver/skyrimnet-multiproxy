"""New tasks: make a SkyrimNet preset that adds them (2026-11-29; new_tasks_preset.py, skyrimnet_import.build_task_preset, new_tasks_ui.py).

A made-up SkyrimNet folder in the test's own temp folder, with two mods' tasks, lists of every kind and a task with no list. Nothing of a real SkyrimNet folder is read or written.
"""
import asyncio
import hashlib
import json
import os
import shutil
import subprocess
import tempfile

import pytest
import yaml

import job_names
import new_tasks as nt
import new_tasks_preset as ntp
import new_tasks_ui
import routing
import skyrimnet_import as si
import steps_ui
from tests.test_task_choices import Rig, run

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node isn't installed")

PROVIDERS = """providers:
  - id: mp
    name: My Router
    endpoint: http://127.0.0.1:8000/v1/chat/completions
    api_style: chat
    api_key: NOT-A-REAL-KEY
  - id: ds
    name: DeepSeek
    endpoint: https://api.deepseek.com/v1/chat/completions
    api_style: chat
  - id: other
    name: SomeCloud
    endpoint: https://api.somecloud.example/v1/chat/completions
    api_style: chat
"""

SETUP = """openrouter:
  model_name: deepseek-chat   # the default
  api_key: NOT-A-REAL-KEY
  timeout: 30
  rotation_mode: sequential
  model_params:
    - provider_id: ds
      temperature: 0.6
  variants:
    memory:
      model_name: memory-model   # an old task: first-time rules must leave it alone
      model_params:
        - provider_id: other
    old_mixed:
      model_name: other/first, nano/second
      model_params:
        - provider_id: other
        - provider_id: mp
    old_only_mp:
      model_name: nano/a, deepseek/c
      model_params:
        - provider_id: mp
        - provider_id: mp
    a_single:
      model_name: deepseek-chat
      model_params:
        - provider_id: ds
    a_turns:
      model_name: deepseek-chat, deepseek-reasoner
      model_params:
        - provider_id: ds
        - provider_id: ds
          temperature: 0.2
    a_random:
      model_name: other/x, other/y
      rotation_mode: random
      model_params:
        - provider_id: other
        - provider_id: other
    a_cloud:
      model_name: other/z
      model_params:
        - provider_id: other
    a_nolist: {}
    b_mixed:
      model_name: other/first, nano/b1, nano/b2
      model_params:
        - provider_id: other
        - provider_id: mp
        - provider_id: mp
    b_combine:
      model_name: nano/a, deepseek/c
      model_params:
        - provider_id: mp
          temperature: 0.5
        - provider_id: mp
    b_rename:
      model_name: nano/only
      timeout: 99
      model_params:
        - provider_id: mp
    decisions:
      model_name: typesafe/jev-1.13
      model_params:
        - provider_id: other
"""

A = ["a_single", "a_turns", "a_random", "a_cloud", "a_nolist"]
B = ["b_mixed", "b_combine", "b_rename", "b_manifest_only"]          # the last one only the mod's manifest declares: SkyrimNet's settings do not list it
TEN = A + B


def manifest(mod, names):
    return f"plugin: {{name: {mod}}}\nvariants:\n" + "".join(f"  - {{name: {n}, description: words}}\n" for n in names)


def tree_hash(folder):
    h = hashlib.sha1()
    for root, _dirs, files in sorted(os.walk(folder)):
        for f in sorted(files):
            h.update(os.path.join(root, f).encode())
            h.update(open(os.path.join(root, f), "rb").read())
    return h.hexdigest()


class World:
    def __init__(self, tmp_path, routes=None, everything=None, cannot=(), locked=(), groups=()):
        self.tmp = tmp_path
        self.net = tmp_path / "SkyrimNet"
        (self.net / "config" / "model_presets").mkdir(parents=True)
        (self.net / "config" / "OpenRouter.yaml").write_text(SETUP, encoding="utf-8")
        (self.net / "config" / "Providers.yaml").write_text(PROVIDERS, encoding="utf-8")
        for mod, names in (("AlphaMod", A), ("BetaMod", B)):
            d = self.net / "config" / "plugins" / mod
            d.mkdir(parents=True)
            (d / "manifest.yaml").write_text(manifest(mod, names), encoding="utf-8")
        job_names.NAMES.refresh(str(self.net), force=True)
        self.out = tmp_path / "data"
        self.out.mkdir()
        self.rig = Rig(tmp_path, routes=routes or {}, table={}, groups=groups)
        if everything:
            self.rig.block["everything_else"] = {"ais": [everything], "how": "order", "slow_limit_s": None}
        if locked:
            self.rig.block["set_in_routing"] = list(locked)
        self.cannot = {a: "Needs your key." for a in cannot}
        self.ports = si.Ports(self.rig.t, can_answer=lambda ai: self.cannot.get(ai))

    def setup(self):
        return si.read_setup(str(self.net))

    def review(self, keys=TEN, classic="claude-default"):
        return ntp.review(self.setup(), list(keys), self.ports, classic=classic, mod_of=lambda k: job_names.NAMES.info(k)["mod"])

    def save(self, ticked=TEN, name="MultiProxy 2", keys=TEN, stamp=None, classic="claude-default"):
        stamp = stamp if stamp is not None else self.review(keys, classic)["stamp"]
        return run(ntp.save(self.setup(), list(keys), list(ticked), name, stamp, self.ports, str(self.out), classic=classic, mod_of=lambda k: job_names.NAMES.info(k)["mod"]))

    def files(self):
        folder = self.out / si.PRESET_FOLDER
        return sorted(os.listdir(folder)) if folder.is_dir() else []

    def preset(self, name):
        return yaml.safe_load((self.out / si.PRESET_FOLDER / name).read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def _forget_mods():
    yield
    job_names.NAMES.refresh(None, force=True)


def source_structure():
    return si._src_structure(yaml.safe_load(SETUP)["openrouter"], set(), {})["variants"]


def row(rev, key):
    return next(r for r in rev["rows"] if r["key"] == key)


# ---- the file ----------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("ticked", [TEN, ["a_single"], ["a_nolist", "b_mixed"], ["b_manifest_only"], ["a_random"]])
def test_only_the_ticked_tasks_differ_from_the_players_setup_task_by_task(tmp_path, ticked):
    w = World(tmp_path)
    before = tree_hash(w.net)
    got = w.save(ticked=ticked, keys=TEN)
    assert got["file"] == "MultiProxy 2.yaml" and got["listed"] == "MultiProxy-2" and tree_hash(w.net) == before, "nothing written into SkyrimNet"
    text = (w.out / si.PRESET_FOLDER / got["file"]).read_text(encoding="utf-8")
    assert "# Name: MultiProxy 2\n" in text and "NOT-A-REAL-KEY" not in text and "api_key" not in text
    new, old = w.preset(got["file"])["variants"], source_structure()
    assert set(new) == set(old) | ({"b_manifest_only"} & set(ticked)), "no task is lost, and only a ticked one is added"
    for key in old:
        if key not in ticked:
            assert new[key] == old[key], f"{key} was not ticked and differs"
    for key in ticked:
        assert routing.quick_switch_name(key) in new[key]["model_name"], key


def test_each_kind_of_list_gets_the_right_names(tmp_path):
    w = World(tmp_path)
    v = w.preset(w.save()["file"])["variants"]
    for key in ("a_single", "a_turns", "a_random", "a_cloud", "a_nolist", "b_combine", "b_rename", "b_manifest_only"):
        assert v[key]["model_name"] == routing.quick_switch_name(key) and len(v[key]["model_params"]) == 1 and v[key]["model_params"][0]["provider_id"] == "mp", key
    assert v["b_mixed"]["model_name"] == "other/first, multiproxy/b-mixed, multiproxy/b-mixed"
    assert [p["provider_id"] for p in v["b_mixed"]["model_params"]] == ["other", "mp", "mp"]
    assert v["a_nolist"]["model_params"] == [{"provider_id": "mp", "temperature": 0.6}], "a task with no list gets its own copy of the default's"
    assert v["b_rename"]["timeout"] == 99
    assert v["default"]["model_name"] == "deepseek-chat" and v["old_only_mp"]["model_name"] == "nano/a, deepseek/c" and v["old_mixed"]["model_name"] == "other/first, nano/second", \
        "the first-time rules never touch a list that was not ticked"


def test_the_players_setup_is_backed_up_once_and_a_presets_own_result_never(tmp_path):
    w = World(tmp_path)
    w.save(ticked=["a_single"])
    assert w.files() == ["Before MultiProxy.yaml", "MultiProxy 2.yaml"]
    kept = (w.out / si.PRESET_FOLDER / "Before MultiProxy.yaml").read_bytes()
    shutil.copy(w.out / si.PRESET_FOLDER / "MultiProxy 2.yaml", w.tmp / "imported.yaml")
    applied = yaml.safe_load(SETUP)
    applied["openrouter"]["variants"] = {k: v for k, v in w.preset("MultiProxy 2.yaml")["variants"].items() if k != "default"}          # (as if SkyrimNet had applied it)
    (w.net / "config" / "OpenRouter.yaml").write_text(yaml.safe_dump(applied, sort_keys=False), encoding="utf-8")
    w.save(ticked=["a_turns"], keys=TEN[1:], name="MultiProxy 3")
    assert w.files() == ["Before MultiProxy.yaml", "MultiProxy 2.yaml", "MultiProxy 3.yaml"], "a setup that carries multiproxy/ names is not saved as the player's"
    assert (w.out / si.PRESET_FOLDER / "Before MultiProxy.yaml").read_bytes() == kept


def test_no_file_is_ever_replaced_and_a_used_name_is_refused(tmp_path):
    w = World(tmp_path)
    folder = w.out / si.PRESET_FOLDER
    folder.mkdir()
    for n in ("MultiProxy.yaml", "Evening Play.yaml"):
        (folder / n).write_text("mine", encoding="utf-8")
    (w.net / "config" / "model_presets" / "MultiProxy-2.yaml").write_text("imported", encoding="utf-8")
    assert ntp.next_name(str(folder), str(w.net)) == "MultiProxy 3", "one SkyrimNet already has is not offered: importing it would replace that preset"
    for name in ("MultiProxy", "multiproxy", "Before MultiProxy", "Before MultiProxy 2026-11-29", "Evening Play", "evening play", "Evening-Play", "MultiProxy 2", "multiproxy-2"):
        with pytest.raises(Exception) as e:
            w.save(ticked=["a_single"], name=name)
        assert e.value.code == "bad-name" and e.value.words == "Name already in use · That name is already used. Type a different one.", name
    assert w.files() == ["Evening Play.yaml", "MultiProxy.yaml"] and w.rig.saves == 0
    assert all((folder / n).read_text(encoding="utf-8") == "mine" for n in w.files())


@pytest.mark.parametrize("name,word", [("", "nameEmpty"), ("   ", "nameEmpty"), (None, "nameEmpty"), ("a/b", "nameChars"), ("a\\b", "nameChars"), ("..\\..\\x", "nameChars"), ("a:b", "nameChars"),
                                       ('say "hi"', "nameChars"), ("what?", "nameChars"), ("line\nbreak", "nameChars"), ("nul\x00", "nameChars"), ("CON", "nameWindows"), ("com1", "nameWindows"),
                                       ("LPT9.old", "nameWindows"), ("aux .txt", "nameWindows"), ("name.", "nameWindows"), (".hidden", "nameWindows"), ("..", "nameWindows"), ("x" * 61, "nameLong")])
def test_a_name_windows_cannot_use_is_refused_and_nothing_is_saved(tmp_path, name, word):
    w = World(tmp_path)
    with pytest.raises(Exception) as e:
        w.save(ticked=["a_single"], name=name)
    assert e.value.code == "bad-name" and e.value.words == ntp.WORDS[word]
    assert w.files() == [] and w.rig.saves == 0
    assert not [f for root, _d, files in os.walk(tmp_path) for f in files if f.endswith(".yaml") and "SkyrimNet" not in root], "no preset anywhere"


def test_a_good_name_with_spaces_and_other_letters_is_used_as_typed(tmp_path):
    got = World(tmp_path).save(ticked=["a_single"], name="  S\u00f3lstheim & friends (v2)  ")
    assert got["file"] == "S\u00f3lstheim & friends (v2).yaml" and got["listed"] == "S-lstheim---friends--v2-"


def test_a_file_that_appears_at_the_last_moment_is_kept(tmp_path, monkeypatch):
    w = World(tmp_path)
    folder = w.out / si.PRESET_FOLDER
    folder.mkdir()
    real = ntp.check_name

    def then_taken(raw, *a):
        name = real(raw, *a)
        (folder / (name + ".yaml")).write_text("someone else's", encoding="utf-8")
        return name
    monkeypatch.setattr(ntp, "check_name", then_taken)
    with pytest.raises(Exception) as e:
        w.save(ticked=["a_single"])
    assert e.value.code == "bad-name" and (folder / "MultiProxy 2.yaml").read_text(encoding="utf-8") == "someone else's" and w.rig.saves == 0


# ---- the review: what really answers -------------------------------------------------------------------------------------------------------------
def test_the_review_shows_what_skyrimnet_uses_the_name_and_what_will_answer(tmp_path):
    w = World(tmp_path, everything="lmstudio/ee")
    rev = w.review()
    assert [r["key"] for r in rev["rows"]] == TEN
    a = row(rev, "a_single")
    assert a["uses"] == {"models": ["deepseek-chat"], "rotation": None} and a["will"] == [{"name": "multiproxy/a-single", "ours": True}] and a["mod"] == "AlphaMod"
    assert a["own"]["ai"] == "deepseek/deepseek-chat" and a["save"] is True, "the same matching the first-time setup uses"
    assert row(rev, "a_turns")["own"]["how"] == "turns" and len(row(rev, "a_turns")["own"]["ais"]) == 2
    for key in ("a_random", "a_cloud"):          # MultiProxy cannot answer these with their own model: Everything else
        assert row(rev, key)["own"] is None and row(rev, key)["save"] is False
    assert rev["restSaved"]["ai"] == "lmstudio/ee" and rev["restSaved"]["everythingElse"] is True
    assert row(rev, "a_nolist")["uses"]["models"] == ["deepseek-chat"] and row(rev, "b_manifest_only")["uses"]["models"] == ["deepseek-chat"]
    m = row(rev, "b_mixed")
    assert m["edit"] == "partial" and [x["name"] for x in m["will"]] == ["other/first", "multiproxy/b-mixed", "multiproxy/b-mixed"] and m["mpEntries"] == ["nano/b1", "nano/b2"]
    assert m["own"]["ais"] == ["nano/b1", "nano/b2"]
    assert row(rev, "b_combine")["edit"] == "combine" and row(rev, "b_combine")["lost"] == [] and row(rev, "a_turns")["lost"] == [{"name": "deepseek-reasoner", "settings": ["temperature"]}]
    assert w.rig.saves == 0, "looking saves nothing"


def test_the_players_own_choice_is_kept_and_a_routing_locked_task_is_never_changed(tmp_path):
    mine = {"ais": ["lmstudio/mine"], "how": "order"}
    w = World(tmp_path, routes={"a_single": mine, "a_turns": mine}, everything="lmstudio/ee", locked=["a_turns"])
    rev = w.review()
    assert row(rev, "a_single")["own"]["ai"] == "lmstudio/mine" and row(rev, "a_single")["save"] is False
    assert row(rev, "a_turns")["setInRouting"] and row(rev, "a_turns")["save"] is False
    got = w.save()
    routes = w.rig.block["routes"]
    assert routes["a_single"]["ais"] == ["lmstudio/mine"] and routes["a_turns"]["ais"] == ["lmstudio/mine"]
    assert w.rig.block["set_in_routing"] == ["a_turns"] and not {"a_single", "a_turns"} & set(got["saved"])


def test_choices_are_saved_only_by_save_as_one_quick_switch_undo_step(tmp_path):
    w = World(tmp_path, everything="lmstudio/ee")
    w.review()
    assert w.rig.saves == 0
    got = w.save(ticked=["a_single", "a_turns", "a_cloud"])
    assert got["saved"] == ["a_single", "a_turns"] and set(w.rig.block["routes"]) == {"a_single", "a_turns"}, "an unticked task and an Everything else one get no choice"
    assert w.rig.block["everything_else"]["ais"] == ["lmstudio/ee"]
    log = w.rig.t._log()
    assert len(log) == 1 and log[0]["what"] == "New tasks preset \u201cMultiProxy 2\u201d"
    run(w.rig.t.undo_last(stamp=w.rig.t.read()["stamp"]))
    assert w.rig.block["routes"] == {}


def test_nothing_to_save_writes_the_file_and_no_undo_step(tmp_path):
    w = World(tmp_path, everything="lmstudio/ee")
    assert w.save(ticked=["a_cloud"])["saved"] == [] and w.rig.block["routes"] == {} and w.rig.t._log() == [] and "MultiProxy 2.yaml" in w.files()


def test_a_choice_that_cannot_answer_now_says_why(tmp_path):
    w = World(tmp_path, everything="lmstudio/ee", cannot=["lmstudio/ee", "deepseek/deepseek-chat"])
    rev = w.review()
    assert rev["restSaved"]["warn"] == "Needs your key." and row(rev, "a_single")["own"] is None, "a model MultiProxy cannot answer with is not saved: Everything else instead"


def test_with_no_everything_else_the_review_says_what_a_task_without_a_choice_really_gets(tmp_path):
    w = World(tmp_path, routes={"memory": {"ais": ["lmstudio/m"]}})          # Quick Switch is set up, no Everything else: such a request is refused
    rev = w.review()
    assert rev["inUse"] and rev["restIdle"] is None and rev["restSaved"] is None


def test_with_quick_switch_never_set_up_the_usual_order_is_shown_until_a_save_makes_a_choice(tmp_path):
    rev = World(tmp_path).review()
    assert not rev["inUse"] and rev["restIdle"]["ai"] == "claude-default" and rev["restIdle"]["everythingElse"] is False, "nothing saved: it is answered as before"
    assert rev["keepAnswering"] is False and rev["restSaved"] is None, "after the first saved choice such a name is refused"


def test_a_first_choice_never_silences_a_name_skyrimnet_already_sends(tmp_path):
    w = World(tmp_path)
    p = w.net / "config" / "OpenRouter.yaml"
    p.write_text(SETUP.replace("model_name: memory-model", "model_name: multiproxy/memory"), encoding="utf-8")
    rev = w.review()
    assert rev["keepAnswering"] and rev["restSaved"]["ai"] == "claude-default" and rev["restSaved"]["everythingElse"] is True
    w.save(ticked=["a_single"])
    assert w.rig.block["everything_else"]["ais"] == ["claude-default"], "what answered multiproxy/memory before still does"


def test_a_new_task_that_looks_like_a_routed_old_one_keeps_its_own_current_model(tmp_path):
    """New tasks often cannot be told apart from an older one by shape. That one's choice is not a choice the player made for them."""
    w = World(tmp_path, routes={"memory": {"ais": ["lmstudio/memorys-own"]}}, everything="lmstudio/ee", groups=[["memory", "a_single", "a_cloud", "b_rename"]], cannot=["nano/only"])
    rev = w.review()
    assert row(rev, "a_single")["own"]["ai"] == "deepseek/deepseek-chat" and row(rev, "a_single")["save"] is True
    cloud = row(rev, "a_cloud")          # it never came through MultiProxy and MultiProxy cannot answer its model: Everything else, not the look-alike's
    assert cloud["own"] is None and cloud["alone"] and rev["restSaved"]["ai"] == "lmstudio/ee"
    through = row(rev, "b_rename")          # it already came through MultiProxy: it goes on being answered as it was, by the look-alike's choice
    assert through["own"]["ai"] == "lmstudio/memorys-own" and not through["alone"] and through["save"] is False
    w.save(ticked=["a_single", "a_cloud", "b_rename"])
    assert w.rig.block["split_copied"] == ["a_cloud"]
    assert w.rig.block["routes"]["a_single"]["ais"] == ["deepseek/deepseek-chat"] and w.rig.block["routes"]["memory"]["ais"] == ["lmstudio/memorys-own"]


# ---- stale, and two at once ----------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("change", ["setup", "tasks", "choices"])
def test_a_stale_review_saves_nothing(tmp_path, change):
    w = World(tmp_path, everything="lmstudio/ee")
    stamp = w.review()["stamp"]
    keys = list(TEN)
    if change == "setup":
        p = w.net / "config" / "OpenRouter.yaml"
        p.write_text(SETUP.replace("other/z", "other/changed"), encoding="utf-8")
    elif change == "tasks":
        keys = TEN[:-1]
    else:
        w.rig.block["routes"]["a_single"] = {"ais": ["lmstudio/new"], "how": "order", "slow_limit_s": None}
    with pytest.raises(Exception) as e:
        w.save(keys=keys, stamp=stamp)
    assert e.value.code == "stale" and e.value.words == "SkyrimNet list updated · SkyrimNet changed since you looked, so here is the new list." and w.files() == [] and w.rig.saves == 0


def test_if_the_choices_cannot_be_saved_the_new_file_goes_and_nothing_else(tmp_path, monkeypatch):
    w = World(tmp_path, everything="lmstudio/ee")

    def broken(block):
        raise OSError("disk full")
    monkeypatch.setattr(w.rig.t.p, "save_block", broken)
    with pytest.raises(Exception):
        w.save(ticked=["a_single"])
    assert w.files() == ["Before MultiProxy.yaml"]


def test_nothing_ticked_and_no_provider_are_refused(tmp_path):
    w = World(tmp_path)
    with pytest.raises(Exception) as e:
        w.save(ticked=[])
    assert e.value.code == "nothing"
    (w.net / "config" / "Providers.yaml").write_text(PROVIDERS.replace("127.0.0.1:8000", "127.0.0.1:9999"), encoding="utf-8")
    with pytest.raises(Exception) as e:
        w.save(ticked=["a_single"])
    assert e.value.code == "pick-provider" and w.files() == [] and w.rig.saves == 0, "(2026-12-03) a provider on this PC at another port could be MultiProxy: the review asks for it"


# ---- the card's memory: a task stays until SkyrimNet sends the name ------------------------------------------------------------------------------
def listed(key, *models, multi=False):
    return {"key": key, "alreadyMultiproxy": multi, "models": [{"name": m} for m in models]}


def test_a_task_stays_on_the_card_after_a_save_until_skyrimnet_sends_its_name(tmp_path):
    book = nt.NewTasks(str(tmp_path / "nt.json"))
    seen = {}
    look = lambda tasks, known=(): [p["key"] for p in book.review("C:/N", tasks, set(known), seen.get)["pending"]]
    look([])
    tasks = [listed("one", "x"), listed("two", "x"), listed("mix", "other/a", "nano/b")]
    assert look(tasks) == ["one", "two", "mix"]
    book.remember_preset("C:/N", ["one"])
    seen["two"] = {"model": "x"}          # the game asked for an unticked task under its old model
    assert look(tasks, known={"one", "two"}) == ["one", "two", "mix"], "a saved choice, or a request under the old name, handles nothing"
    assert book.preset_keys() == {"one"} and nt.NewTasks(str(tmp_path / "nt.json")).preset_keys() == {"one"}
    imported = [listed("one", "multiproxy/one", multi=True), listed("two", "x"), listed("mix", "other/a", "multiproxy/mix")]
    assert look(imported, known={"one", "two"}) == ["two"], "after the import the ticked ones leave by themselves, a mixed list too; the unticked one stays"
    book.leave("C:/N", ["two"])
    assert look(imported, known={"one", "two"}) == []
    book.reconsider("C:/N", "two")
    assert look(imported, known={"one", "two"}) == ["two"]


def test_the_card_groups_by_the_mod_that_declares_each_task(tmp_path):
    World(tmp_path)
    pub = nt.public({"pending": [{"key": k, "name": k} for k in ("zz_nobody", "a_single", "b_rename", "a_turns")], "left": []}, "found", "My Router")
    n = pub["notice"]
    assert [(g["mod"], [t["task"] for t in g["tasks"]]) for g in n["groups"]] == [("AlphaMod", ["a_single", "a_turns"]), ("BetaMod", ["b_rename"]), ("Other tasks", ["zz_nobody"])]
    assert n["count"] == 4 and n["offer"] == "MultiProxy can create a new SkyrimNet preset with these tasks added. It copies your existing SkyrimNet model settings and adds only the new tasks—everything else stays as-is, and your earlier presets are not changed."
    assert n["fix"] == "In SkyrimNet, open **AI > Models**, find the task, pick **My Router** and type its name below as the model:"
    one = nt.public({"pending": [{"key": "a_single", "name": "a_single"}], "left": []}, "found")["notice"]
    assert one["offer"] == "MultiProxy can create a new SkyrimNet preset with this task added. It copies your existing SkyrimNet model settings and adds only the new task—everything else stays as-is, and your earlier presets are not changed." and one["leave"] == "Leave it as it is"


# ---- through the program -------------------------------------------------------------------------------------------------------------------------
@pytest.fixture
def app(proxy_module, test_client, tmp_path, monkeypatch):
    w = World(tmp_path, everything="lmstudio/ee")
    pm = proxy_module
    monkeypatch.setattr(pm, "_read_skyrimnet_setup", lambda folder="": w.setup())
    monkeypatch.setattr(pm, "_refresh_job_names", lambda force=False: None)
    monkeypatch.setattr(pm, "_WELCOME_OUT_DIR", str(w.out))
    monkeypatch.setattr(pm, "_NEW_TASKS", nt.NewTasks(str(tmp_path / "nt.json")))
    monkeypatch.setitem(pm._new_tasks_read, "setup", None)

    async def ports():
        return w.ports
    monkeypatch.setattr(pm, "_welcome_ports", ports)
    nt_path = pm._NEW_TASKS
    nt_path.review(str(w.net), [listed(k, "x") for k in ("old_mixed", "old_only_mp")], set(), lambda k: None)          # the first look, before the mods arrive
    w.pm, w.client = pm, test_client
    return w


H = {"X-MultiProxy": "1"}


def test_the_review_and_save_routes(app):
    card = app.client.get("/config/new-tasks").json()
    assert card["notice"]["count"] == 9, "the nine mod tasks (the old tasks were there at the first look)"
    rev = app.client.get("/config/new-tasks/preset").json()
    assert rev["blocked"] is None and rev["suggestedName"] == "MultiProxy 2" and rev["rows"] and app.files() == [] and app.rig.saves == 0
    body = {"keys": ["a_single", "b_manifest_only"], "name": "MultiProxy 2", "stamp": rev["stamp"]}
    bad = app.client.post("/config/new-tasks/preset", json={**body, "name": "a/b"}, headers=H)
    assert bad.status_code == 400 and bad.json()["code"] == "bad-name"
    old = app.client.post("/config/new-tasks/preset", json={**body, "stamp": "nope"}, headers=H)
    assert old.status_code == 409 and old.json()["code"] == "stale" and old.json()["review"]["stamp"] == rev["stamp"] and app.files() == []
    ok = app.client.post("/config/new-tasks/preset", json=body, headers=H)
    assert ok.status_code == 200, ok.text
    assert ok.json()["file"] == "MultiProxy 2.yaml" and ok.json()["listed"] == "MultiProxy-2" and ok.json()["saved"] == ["a_single", "b_manifest_only"]
    after = app.client.get("/config/new-tasks?fresh=true").json()
    assert {p["key"] for p in after["pending"]} == {p["key"] for p in card["pending"]}, "making the file handles nothing"
    assert app.pm._NEW_TASKS.preset_keys() == {"a_single", "b_manifest_only"} and app.pm._named_jobs({}) >= {"a_single", "b_manifest_only"}
    assert app.client.get("/config/new-tasks/preset").json()["suggestedName"] == "MultiProxy 3"


@pytest.mark.parametrize("memory_routed", [True, False])
def test_through_the_program_what_the_review_says_is_what_answers_the_new_name(proxy_module, test_client, tmp_path, monkeypatch, memory_routed):
    """The program's own saved settings, grouping and routing: save, pretend SkyrimNet imported the preset, and each `multiproxy/<task>` is answered by what the review showed.
    The new tasks look exactly like the old task Memory, as new mod tasks often do."""
    pm = proxy_module
    w = World(tmp_path)
    routing_block = {"everything_else": {"ais": ["lmstudio/ee"], "how": "order"}, "routes": {"memory": {"ais": ["lmstudio/memorys-own"], "how": "order"}} if memory_routed else {}}
    pm._save_routing_block(routing_block)
    like = {"max_tokens": 700, "temperature": 0.9, "timeout": 30}
    table = {k: {**like, "models": [m], "providers": [None]} for k, m in (("memory", "memory-model"), ("a_single", "deepseek-chat"), ("a_turns", "deepseek-chat"), ("a_cloud", "other/z"))}
    monkeypatch.setattr(pm, "_skyrimnet_job_table", lambda: table)
    monkeypatch.setattr(pm, "_read_skyrimnet_setup", lambda folder="": w.setup())
    monkeypatch.setattr(pm, "_refresh_job_names", lambda force=False: None)
    monkeypatch.setattr(pm, "_WELCOME_OUT_DIR", str(w.out))
    monkeypatch.setattr(pm, "_NEW_TASKS", nt.NewTasks(str(tmp_path / "nt.json")))

    async def available():
        return lambda ai: None
    monkeypatch.setattr(pm, "_model_availability", available)
    pm._NEW_TASKS.review(str(w.net), [listed(k, "x") for k in ("old_mixed", "old_only_mp", "memory")], set(), lambda k: None)
    groups_before = pm._hard_groups()
    assert any({"memory", "a_single", "a_cloud"} <= set(g) for g in groups_before)
    rev = test_client.get("/config/new-tasks/preset").json()
    shown = {r["key"]: r["own"] or rev["restSaved"] for r in rev["rows"]}
    assert shown["a_single"]["ai"] == "deepseek/deepseek-chat"
    assert shown["a_cloud"]["ai"] == "lmstudio/ee"
    got = test_client.post("/config/new-tasks/preset", json={"keys": ["a_single", "a_turns", "a_cloud"], "name": "MultiProxy 2", "stamp": rev["stamp"]}, headers=H)
    assert got.status_code == 200, got.text
    assert pm._routing_settings()["routes"]["a_single"]["ais"] == ["deepseek/deepseek-chat"]

    def answers(model):
        plan = pm._routing_plan(pm.ChatRequest(model=model, messages=[pm.ChatMessage(role="user", content="hi")], max_tokens=700, temperature=0.9), type("R", (), {"headers": {}})())
        return plan.route["ais"] if plan else None
    # before the import: SkyrimNet still sends the old models, and the saved choice answers none of them
    assert answers("memory-model") != ["deepseek/deepseek-chat"] and "a_single" not in {k for g in pm._hard_groups() for k in g}
    for k in ("a_single", "a_turns", "a_cloud"):          # the import
        table[k] = {**like, "models": ["multiproxy/" + k], "providers": [None]}
    for key in ("a_single", "a_turns", "a_cloud"):
        assert answers("multiproxy/" + key) == shown[key]["ais"], key
    assert pm._routing_settings()["routes"].get("memory", {}).get("ais") == (["lmstudio/memorys-own"] if memory_routed else None)


@pytest.mark.asyncio
async def test_two_saves_at_once_make_one_file_per_name_and_never_collide(app):
    import httpx
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app.pm.app), base_url="http://t", headers=H) as c:
        rev = (await c.get("/config/new-tasks/preset")).json()
        body = {"keys": ["a_single", "a_turns"], "name": "MultiProxy 2", "stamp": rev["stamp"]}
        got = await asyncio.gather(*[c.post("/config/new-tasks/preset", json=body) for _ in range(8)])
    assert sorted(r.status_code for r in got) == [200] + [409] * 7, [r.text for r in got]
    assert [f for f in app.files() if f.startswith("MultiProxy")] == ["MultiProxy 2.yaml"] and len(app.rig.t._log()) == 1


# ---- the page ------------------------------------------------------------------------------------------------------------------------------------
def js_run(body):
    pill = steps_ui.JS[steps_ui.JS.index("function mpPill("):steps_ui.JS.index("// The key icon button")]
    src = ("const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/\"/g, '&quot;');\n"
           "const els = {}; const el = id => els[id] || (els[id] = { id, innerHTML: '', style: {}, focus() {}, contains: () => false, querySelectorAll: () => [] });\n"
           "const document = { getElementById: id => (id === 'ntpScroll' ? null : el(id)), activeElement: null }; const posts = []; let ANSWERS = [];\n"
           "const MP_COPY_SVG = ''; const mpEsc = esc; const mpChip = (i, t) => '[chip ' + t + ']'; const mpSteps = x => '<ol>' + x.map(s => '<li>' + s + '</li>').join('') + '</ol>';\n"
           "const wcDash = v => v || '-';\n"
           "const WC_WORDS = { none: 'none', inRouting: 'Set in Routing', backups: n => n ? ' +' + n : '', afterTurns: (m, n) => 'takes turns ' + n + ' ' + m, modelsTurns: n => n + ' models taking turns', modelsRandom: n => n + ' random',\n"
           "  afterAlready: 'already points', warnWhole: x => 'WHOLE ' + x.join(), warnCombine: x => 'COMBINE ' + x.join(), warnLost: x => 'LOST', warnSame: (n, a) => 'SAME ' + a, steps: ['s1', 's2'], goBackLead: 'To go back later:',\n"
           "  goBackNone: ['In SkyrimNet, choose the preset you used before.'], back: 'Back', doneIt: 'I\\u2019ve done it', failed: 'failed' };\n"
           "globalThis.fetch = async (url, init) => { if (init && init.method === 'POST') posts.push({ url, body: JSON.parse(init.body) }); const a = ANSWERS.shift() || { status: 404, body: {} }; return { ok: a.status === 200, status: a.status, json: async () => a.body }; };\n"
           + pill + "\n" + new_tasks_ui.JS + "\n(async () => { const out = {};\n" + body + "\nconsole.log(JSON.stringify(out)); })();\n")
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(src)
        path = f.name
    try:
        proc = subprocess.run([NODE, path], capture_output=True, timeout=30)
    finally:
        os.unlink(path)
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")
    return json.loads(proc.stdout.decode("utf-8"))


@needs_node
def test_the_popup_ticks_counts_answers_and_sends_only_what_is_ticked(tmp_path):
    w = World(tmp_path, everything="lmstudio/ee")
    rev = {**w.review(), "blocked": None, "otherWords": "Other tasks", "suggestedName": "MultiProxy 2"}
    saved = {"ok": True, "folder": "X:\\p", "file": "MultiProxy 2.yaml", "listed": "MultiProxy-2", "saved": []}
    got = js_run(f"""
const REV = {json.dumps(rev)};
ANSWERS = [{{ status: 200, body: REV }}]; await ntpOpen(); const box = el('ntpBox'); out.all = box.innerHTML;
ntpTickGroup(0, false); out.group = box.innerHTML;
ntpTickAll(false); out.none = box.innerHTML; ntpTick('a_single', true); out.one = box.innerHTML;
ntpGo('name'); out.name = box.innerHTML;
ANSWERS = [{{ status: 400, body: {{ detail: 'Name already in use · That name is already used. Type a different one.', code: 'bad-name' }} }}]; await ntpSave(); out.bad = box.innerHTML;
ANSWERS = [{{ status: 409, body: {{ detail: 'SkyrimNet list updated · SkyrimNet changed since you looked, so here is the new list.', code: 'stale', review: REV }} }}]; await ntpSave(); out.stale = box.innerHTML;
ntpGo('name'); ANSWERS = [{{ status: 200, body: {json.dumps(saved)} }}]; await ntpSave(); out.imported = box.innerHTML;
await new Promise(r => setTimeout(r, 20)); ntpGo('name'); await ntpSave(); out.posts = posts;
""")
    assert "10 tasks" not in got["all"] and "9 of 9 selected" in got["all"] and "Continue (9)" in got["all"] and got["all"].count('class="ntp-grp"') == 2
    assert "AlphaMod" in got["all"] and "multiproxy/a-single" in got["all"] and "2 models taking turns" in got["all"] and "Everything else</span> ee" in got["all"] and "WHOLE deepseek-chat,deepseek-reasoner" in got["all"]
    assert "WHOLE other/z" not in got["all"], "one model with nothing lost: no line"
    assert "4 of 9 selected" in got["group"] and got["group"].count("ntp-off") == 5
    assert "0 of 9 selected" in got["none"] and 'id="ntpNext" onclick="ntpGo(\'name\')" disabled' in got["none"] and "WHOLE" not in got["none"]
    assert "1 of 9 selected" in got["one"] and "Continue (1)" in got["one"]
    assert "adds the 1 task you selected." in got["name"] and 'value="MultiProxy 2"' in got["name"] and "Safe to import" in got["name"]
    assert ">Name already in use</b>" in got["bad"] and "That name is already used. Type a different one." in got["bad"]
    assert "SkyrimNet changed since you looked, so here is the new list." in got["stale"] and "1 of 9 selected" in got["stale"], "the ticks are kept"
    assert "Choose <code>MultiProxy 2.yaml</code>" in got["imported"] and "<b>MultiProxy-2</b>" in got["imported"] and "[chip X:\\p]" in got["imported"] and "choose the preset you used before" in got["imported"]
    assert [p["body"]["keys"] for p in got["posts"]] == [["a_single"]] * 3, "Back and Save again with nothing changed makes no second file"


@needs_node
def test_replaces_the_whole_list_is_not_said_for_one_model_with_nothing_lost(tmp_path):
    w = World(tmp_path, everything="lmstudio/ee")
    rows = {r["key"]: r for r in w.review()["rows"]}
    single, two, follows = rows["a_single"], rows["a_turns"], rows["a_nolist"]
    assert single["edit"] == "whole" and len(single["uses"]["models"]) == 1 and not single["lost"]
    assert two["edit"] == "whole" and len(two["uses"]["models"]) == 2
    losing = {**single, "lost": [{"name": "deepseek-chat", "settings": ["timeout"]}]}
    cases = {"single": single, "losing": losing, "two": two, "two_nothing_lost": {**two, "lost": []}, "follows": follows}
    got = js_run(f"ntp.data = {{ rows: [] }}; for (const [k, r] of Object.entries({json.dumps(cases)})) out[k] = ntpRowWarns(r);")
    assert got["single"] == []
    assert got["losing"] == ["WHOLE deepseek-chat", "LOST"], "a lost setting is still said, with the line as before"
    assert got["two"][0] == "WHOLE deepseek-chat,deepseek-reasoner" and got["two_nothing_lost"] == ["WHOLE deepseek-chat,deepseek-reasoner"]
    assert got["follows"] == []


@needs_node
def test_with_no_everything_else_the_cell_says_no_model_only_where_nothing_would_answer(tmp_path):
    w = World(tmp_path, routes={"memory": {"ais": ["lmstudio/m"]}})
    rev = {**w.review(), "blocked": None, "otherWords": "Other tasks", "suggestedName": "MultiProxy 2"}
    got = js_run(f"ANSWERS = [{{ status: 200, body: {json.dumps(rev)} }}]; await ntpOpen(); out.h = el('ntpBox').innerHTML;")
    assert got["h"].count("Choose a model in <b>Quick Switch</b>.") == 2, "the random list and the other service's model"


def test_the_page_carries_the_popup(proxy_module, test_client):
    h = test_client.get("/").text
    assert 'id="ntpBox"' in h and "function ntpOpen(" in h and ".ntp-table" in h


# ---- tasks that only have a borrowed name (2026-12-01): SkyrimNet fills a task a preset does not name with the default's model, `multiproxy/dialogue` -----------------
def _mp_entry(key, model):
    return f"    {key}:\n      model_name: {model}\n      model_params:\n        - provider_id: mp\n"


BORROWED = (SETUP.replace("model_name: deepseek-chat   # the default", "model_name: multiproxy/dialogue")
            .replace("    - provider_id: ds\n      temperature: 0.6\n  variants:\n", "    - provider_id: mp\n      temperature: 0.6\n  variants:\n")
            .replace("    decisions:\n", _mp_entry("rumour_a", "multiproxy/dialogue") + _mp_entry("rumour_plain", "multiproxy") + _mp_entry("rumour_own", "multiproxy/rumour_own")
                     + "    rumour_mixed:\n      model_name: other/first, multiproxy/dialogue\n      model_params:\n        - provider_id: other\n        - provider_id: mp\n"
                     + "    decisions:\n"))
NAMELESS = ["a_nolist", "b_manifest_only", "rumour_a", "rumour_plain", "rumour_mixed"]          # (a_nolist and b_manifest_only have no list; the default is on MultiProxy)


def borrowed_world(tmp_path, **kw):
    w = World(tmp_path, **kw)
    (w.net / "config" / "OpenRouter.yaml").write_text(BORROWED, encoding="utf-8")
    return w


def listed_by_program(w):
    """SkyrimNet's tasks as the program hands them to the memory (multiproxy._waiting_new_tasks)."""
    s = w.setup()
    keys = [t["key"] for t in s.tasks[1:]] + ["b_manifest_only"]
    return [{**(ntp._task_for(s, k)), "borrowed": si.borrowed_name(ntp._task_for(s, k))} for k in keys]


def test_what_counts_as_a_name_of_its_own(tmp_path):
    w = borrowed_world(tmp_path)
    got = {t["key"]: (t["borrowed"], si.answered_as_dialogue(t)) for t in listed_by_program(w)}
    assert sorted(k for k, v in got.items() if v[0]) == sorted(NAMELESS)
    assert got["rumour_own"] == (False, False) and got["a_single"] == (False, False) and got["b_rename"] == (False, False), "its own name, another service, a real model on MultiProxy"
    assert got["rumour_a"] == (True, True) and got["a_nolist"] == (True, True) and got["rumour_plain"] == (True, False), "plain multiproxy is not read as Dialogue"
    assert not si.borrowed_name(w.setup().default) and not si.borrowed_name({**w.setup().default, "key": "decisions"})


def test_an_older_memory_that_learned_a_borrowed_name_as_set_up_asks_again_once(tmp_path):
    w = borrowed_world(tmp_path)
    tasks = listed_by_program(w)
    folder = str(w.net)
    path = tmp_path / "nt.json"
    old = {"setups": {nt.setup_id(folder): {"folder": folder, "known": sorted([t["key"] for t in tasks] + ["sever_background"]), "left": ["rumour_plain"], "asked": []}}}
    path.write_text(json.dumps(old), encoding="utf-8")
    book = nt.NewTasks(str(path))
    seen = {k: {"model": "multiproxy/dialogue", "at": 1} for k in NAMELESS}
    seen["rumour_a"] = {"model": "multiproxy/rumour_a", "at": 1}          # older than SkyrimNet's list, which now says Dialogue's name
    look = lambda: book.review(folder, tasks, set(NAMELESS), seen.get)
    got = look()
    again = ["a_nolist", "b_manifest_only", "rumour_a", "rumour_mixed"]
    assert sorted(p["key"] for p in got["pending"]) == again and [p["key"] for p in got["left"]] == ["rumour_plain"], "left stays left"
    assert sorted(got["unnamed"]) == sorted(NAMELESS)
    assert look() == got, "and they stay on the card at every later look"
    book.leave(folder, again)
    after = nt.NewTasks(str(path)).review(folder, tasks, set(), seen.get)
    assert after["pending"] == [] and sorted(after["unnamed"]) == sorted(NAMELESS), "left for good, and the button still lists them"


def test_a_task_with_its_own_name_is_never_offered_and_leaves_the_card_when_it_gets_one(tmp_path):
    book = nt.NewTasks(str(tmp_path / "nt.json"))
    nameless = {"key": "mod_x", "alreadyMultiproxy": True, "borrowed": True, "models": [{"name": "multiproxy/dialogue"}]}
    own = {**nameless, "borrowed": False, "models": [{"name": "multiproxy/mod_x"}]}
    book.review("C:/N", [], set(), lambda k: None)
    for sent in ("multiproxy/dialogue", "multiproxy"):
        got = book.review("C:/N", [nameless], set(), lambda k: {"model": sent, "at": 1})
        assert [p["key"] for p in got["pending"]] == ["mod_x"] and got["unnamed"] == ["mod_x"], sent
    assert book.review("C:/N", [own], set(), lambda k: None) == {"pending": [], "left": [], "unnamed": []}
    other = nt.NewTasks(str(tmp_path / "other.json"))
    other.review("C:/N", [], set(), lambda k: None)
    assert other.review("C:/N", [own], set(), lambda k: None)["pending"] == []


def test_tasks_there_at_the_first_look_are_not_on_the_card_but_the_button_lists_them(tmp_path):
    w = borrowed_world(tmp_path)
    book = nt.NewTasks(str(tmp_path / "nt.json"))
    for _ in range(2):
        got = book.review(str(w.net), listed_by_program(w), set(), lambda k: None)
        assert got["pending"] == [] and sorted(got["unnamed"]) == sorted(NAMELESS)
    assert nt.public(got, "found")["preset"] == {"button": "Make a SkyrimNet preset", "count": 5}
    assert nt.public({"pending": [], "left": [], "unnamed": []}, "found")["preset"]["count"] == 0


def test_the_saved_preset_gives_each_borrowed_task_its_own_name(tmp_path):
    w = borrowed_world(tmp_path, routes={"dialogue": {"ais": ["lmstudio/talk"]}})
    got = w.save(ticked=NAMELESS, keys=NAMELESS)
    made = w.preset(got["file"])["variants"]
    for k in ("a_nolist", "b_manifest_only", "rumour_a", "rumour_plain"):
        assert made[k]["model_name"] == routing.quick_switch_name(k) and made[k]["model_params"] == [{"provider_id": "mp", **({"temperature": 0.6} if k in ("a_nolist", "b_manifest_only") else {})}], k
    assert made["rumour_mixed"]["model_name"] == "other/first, multiproxy/rumour-mixed", "the other service keeps its place"
    assert made["default"]["model_name"] == "multiproxy/dialogue" and made["rumour_own"]["model_name"] == "multiproxy/rumour_own"


def test_a_picked_task_keeps_its_choice_and_settings_and_an_unpicked_one_starts_with_dialogues(tmp_path):
    talk = {"ais": ["lmstudio/talk", "lmstudio/spare"], "how": "turns", "slow_limit_s": 9.0}
    mine = {"ais": ["lmstudio/mine", "lmstudio/mine2"], "how": "order", "slow_limit_s": 4.0}
    w = borrowed_world(tmp_path, routes={"dialogue": talk, "rumour_a": dict(mine)}, groups=[["rumour_a", "rumour_plain", "memory"]])
    per = {"lmstudio": {"max_tokens": 111}}
    w.rig.block["task_settings"] = {"dialogue": {"lmstudio": {"max_tokens": 321}}, "rumour_a": per, "b_manifest_only": per}          # (one has settings but no choice)
    w.rig.block["overrides"] = {"dialogue": {"temperature": 0.2}}
    rev = w.review(NAMELESS)
    r = row(rev, "rumour_a")
    assert not r["asDialogue"] and not r["save"] and not r["alone"] and r["own"]["ais"] == mine["ais"] and r["today"]["ais"] == talk["ais"] and r["viaDialogue"]
    other = row(rev, "rumour_mixed")
    assert other["asDialogue"] and other["save"] and other["own"]["ais"] == talk["ais"] == other["today"]["ais"]
    assert not row(rev, "rumour_plain")["viaDialogue"]
    got = w.save(ticked=NAMELESS, keys=NAMELESS)
    assert "rumour_a" not in got["saved"]

    def check():
        block = w.rig.block
        assert block["routes"]["rumour_a"] == mine and block["task_settings"]["rumour_a"] == per and "rumour_a" not in block["overrides"]
        assert block["task_settings"]["b_manifest_only"] == per and "b_manifest_only" not in block["overrides"], "its own settings are not replaced or hidden"
    check()
    routes = w.rig.block["routes"]
    for k in ("a_nolist", "b_manifest_only", "rumour_mixed"):
        assert routes[k] == routing.clean_settings({"routes": {"x": talk}})["routes"]["x"], k
    assert w.rig.block["task_settings"]["rumour_mixed"] == w.rig.block["task_settings"]["dialogue"] and w.rig.block["overrides"]["rumour_mixed"] == {"temperature": 0.2}
    assert set(w.rig.block["split_copied"]) >= {"a_nolist", "b_manifest_only", "rumour_a", "rumour_mixed"}
    run(w.rig.t.undo_last(stamp=w.rig.t.read()["stamp"]))
    check()
    assert set(w.rig.block["routes"]) == {"dialogue", "rumour_a"}


def test_with_dialogue_set_in_routing_a_task_keeps_its_own_choice_and_own_settings(tmp_path):
    talk, mine, per = {"ais": ["lmstudio/talk"]}, {"ais": ["lmstudio/mine"]}, {"lmstudio": {"max_tokens": 111}}
    w = borrowed_world(tmp_path, routes={"dialogue": talk, "rumour_a": mine}, locked=["dialogue"])
    w.rig.block["task_settings"] = {"dialogue": {"lmstudio": {"max_tokens": 321}}, "b_manifest_only": per}
    w.save(ticked=NAMELESS, keys=NAMELESS)
    block = w.rig.block
    assert block["routes"]["rumour_a"]["ais"] == mine["ais"] and "rumour_a" not in block["set_in_routing"] and "rumour_a" not in block["task_settings"], "its own: nothing of Dialogue's added"
    assert "b_manifest_only" in block["set_in_routing"] and block["task_settings"]["b_manifest_only"] == per
    assert "a_nolist" in block["set_in_routing"] and block["task_settings"]["a_nolist"] == block["task_settings"]["dialogue"]


@needs_node
def test_the_popup_shows_what_answers_now_only_where_the_import_changes_it(tmp_path):
    w = borrowed_world(tmp_path, routes={"dialogue": {"ais": ["lmstudio/talk"]}, "rumour_a": {"ais": ["lmstudio/mine"]}, "a_nolist": {"ais": ["lmstudio/talk"]}})
    rev = {**w.review(NAMELESS), "blocked": None, "otherWords": "Other tasks", "suggestedName": "MultiProxy 2"}
    got = js_run(f"""
ANSWERS = [{{ status: 200, body: {json.dumps(rev)} }}]; await ntpOpen(true); out.on = el('ntpBox').innerHTML;
out.cell = ntpAnswerCell(ntpRows().find(r => r.key === 'rumour_a'));
ntpTick('rumour_a', false); out.off = el('ntpBox').innerHTML;
ntp.data.restIdle = null; ntpTick('rumour_a', true); const r = ntpRows().find(r => r.key === 'rumour_a'); out.none = ntpAnswerCell({{ ...r, today: null }});
""")
    assert got["on"].count("ntp-now") == 1, "a pick equal to Dialogue's, and the tasks that start with Dialogue's, say nothing more"
    assert got["cell"].startswith("mine (LM Studio)<div") and got["cell"].endswith('ntp-now">Now: talk (LM Studio)</div>'), got["cell"]
    assert "ntp-now" not in got["off"] and "Now: none</div>" in got["none"]


DIALOGUE_STATES = {
    "quick-switch": {"routes": {"dialogue": {"ais": ["lmstudio/talk", "lmstudio/spare"], "how": "order", "slow_limit_s": 9.0}}, "everything_else": {"ais": ["lmstudio/ee"], "how": "order"}},
    "set-in-routing": {"routes": {"dialogue": {"ais": ["lmstudio/talk", "lmstudio/spare"], "how": "turns"}}, "everything_else": {"ais": ["lmstudio/ee"], "how": "order"},
                       "set_in_routing": ["dialogue"], "task_settings": {"dialogue": {"lmstudio": {"max_tokens": 321}}}},
    "not-set": {"routes": {"rumour_a": {"ais": ["lmstudio/unused"]}}, "everything_else": {"ais": ["lmstudio/ee"], "how": "order"}, "overrides": {"dialogue": {"temperature": 0.2}}},
    "never-set-up": {},
    "picked": {"routes": {"dialogue": {"ais": ["lmstudio/talk"], "how": "order"}, "rumour_a": {"ais": ["lmstudio/mine", "lmstudio/mine2"], "how": "turns", "slow_limit_s": 4.0},
                          "a_nolist": {"ais": ["lmstudio/locked"], "how": "order"}},
               "everything_else": {"ais": ["lmstudio/ee"], "how": "order"}, "set_in_routing": ["a_nolist"],
               "task_settings": {"dialogue": {"lmstudio": {"max_tokens": 321}}, "rumour_a": {"lmstudio": {"max_tokens": 111}}, "a_nolist": {"lmstudio": {"max_tokens": 222}}}},
}


@pytest.mark.parametrize("state", sorted(DIALOGUE_STATES))
def test_through_the_program_the_review_says_what_answers_a_borrowed_task_before_and_after_it_gets_its_name(proxy_module, test_client, tmp_path, monkeypatch, state):
    """The program's own settings and routing. A task with no choice of its own is answered after the import as Dialogue's name was before the save; a picked one by its own choice
    and settings. What the review shows (today and after) is what the program answers."""
    pm = proxy_module
    w = borrowed_world(tmp_path)
    pm._save_routing_block(DIALOGUE_STATES[state])
    like = {"max_tokens": 700, "temperature": 0.9, "timeout": 30, "providers": [None]}
    keys = ["a_nolist", "b_manifest_only", "rumour_a", "rumour_mixed"]
    table = {"dialogue": {**like, "models": ["multiproxy/dialogue"]}, **{k: {**like, "models": ["multiproxy/dialogue"]} for k in keys}}
    monkeypatch.setattr(pm, "_skyrimnet_job_table", lambda: table)
    monkeypatch.setattr(pm, "_read_skyrimnet_setup", lambda folder="": w.setup())
    monkeypatch.setattr(pm, "_refresh_job_names", lambda force=False: None)
    monkeypatch.setattr(pm, "_WELCOME_OUT_DIR", str(w.out))
    monkeypatch.setattr(pm, "_NEW_TASKS", nt.NewTasks(str(tmp_path / "nt.json")))

    async def available():
        return lambda ai: None
    monkeypatch.setattr(pm, "_model_availability", available)

    def answers(model):
        """The route, and the per-task settings that go with it, for a request carrying this model name."""
        plan = pm._routing_plan(pm.ChatRequest(model=model, messages=[pm.ChatMessage(role="user", content="hi")], max_tokens=700, temperature=0.9), type("R", (), {"headers": {}})())
        if plan is None:
            return None
        block, used = pm._routing_settings(), "everything_else" if plan.job == "everything_else" else None
        task = routing.job_from_name(model, table) or "dialogue"
        per = [(block.get(p) or {}).get(task) for p in ("task_settings", "overrides", "tested")] + [task in (block.get("set_in_routing") or [])]
        return {"route": {k: plan.route.get(k) for k in ("ais", "how", "slow_limit_s")}, "everythingElse": used, "settings": per}

    before = answers("multiproxy/dialogue")
    if state == "not-set":
        assert before["route"]["ais"] == ["lmstudio/ee"]
    if state == "never-set-up":
        assert before is None, "the usual order"
    rev = test_client.get("/config/new-tasks/preset?all=true").json()
    assert set(keys) <= {r["key"] for r in rev["rows"]} and "rumour_own" not in {r["key"] for r in rev["rows"]}
    picked = {k: v for k, v in pm._routing_settings()["routes"].items() if k in keys}
    shown = {r["key"]: r for r in rev["rows"] if r["key"] in keys}
    for k in keys:
        today = shown[k]["today"] or rev["restIdle"]
        if before is not None:
            assert today["ais"] == before["route"]["ais"], k
    got = test_client.post("/config/new-tasks/preset", json={"keys": keys, "name": "MultiProxy 2", "stamp": rev["stamp"], "all": True}, headers=H)
    assert got.status_code == 200, got.text
    assert answers("multiproxy/dialogue") == before, "saving changes nothing for what SkyrimNet still sends"
    for k in keys:          # the import
        table[k] = {**like, "models": ["multiproxy/" + k]}
    for k in keys:
        after, said = answers("multiproxy/" + k), shown[k]["own"] or rev["restSaved"] or rev["restIdle"]
        if after is not None:
            assert after["route"]["ais"] == said["ais"], k
        if k in picked:
            assert after["route"] == {f: picked[k].get(f) for f in ("ais", "how", "slow_limit_s")} and after["everythingElse"] is None, k
            block = pm._routing_settings()
            saved = DIALOGUE_STATES[state]
            assert block["task_settings"].get(k) == saved.get("task_settings", {}).get(k) and (k in block["set_in_routing"]) is (k in saved.get("set_in_routing", [])), k
        else:
            assert after == before, k
    assert answers("multiproxy/dialogue") == before


def test_the_button_review_lists_every_task_without_a_name_and_the_card_only_its_own(proxy_module, test_client, tmp_path, monkeypatch):
    pm = proxy_module
    w = borrowed_world(tmp_path, everything="lmstudio/ee")
    monkeypatch.setattr(pm, "_read_skyrimnet_setup", lambda folder="": w.setup())
    monkeypatch.setattr(pm, "_refresh_job_names", lambda force=False: None)
    monkeypatch.setattr(pm, "_WELCOME_OUT_DIR", str(w.out))
    monkeypatch.setattr(pm, "_NEW_TASKS", nt.NewTasks(str(tmp_path / "nt.json")))
    monkeypatch.setitem(pm._new_tasks_read, "setup", None)

    async def ports():
        return w.ports
    monkeypatch.setattr(pm, "_welcome_ports", ports)
    first = test_client.get("/config/new-tasks").json()
    assert first["notice"] is None and first["preset"]["count"] == 5
    card = test_client.get("/config/new-tasks/preset").json()
    assert set(NAMELESS) <= {r["key"] for r in card["rows"]}, "(2026-12-03) the card's preset gives every task without a name its own too, and every MultiProxy entry still to rename"
    rev = test_client.get("/config/new-tasks/preset?all=true").json()
    assert sorted(r["key"] for r in rev["rows"]) == sorted(r["key"] for r in card["rows"]) and set(NAMELESS) <= {r["key"] for r in rev["rows"]} and all(r["edit"] for r in rev["rows"])
    ok = test_client.post("/config/new-tasks/preset", json={"keys": ["rumour_a"], "name": "MultiProxy 2", "stamp": rev["stamp"], "all": True}, headers=H)
    assert ok.status_code == 200, ok.text
    assert w.preset("MultiProxy 2.yaml")["variants"]["rumour_a"]["model_name"] == "multiproxy/rumour-a"


@needs_node
def test_the_toolbar_button_and_its_words(tmp_path):
    w = borrowed_world(tmp_path, everything="lmstudio/ee")
    rev = {**w.review(NAMELESS), "blocked": None, "otherWords": "Other tasks", "suggestedName": "MultiProxy 2"}
    got = js_run(f"""
out.unread = ntToolButton(); nt.d = {{ preset: {{ button: 'Make a SkyrimNet preset', count: 0 }} }}; out.none = ntToolButton();
nt.d.preset.count = 5; out.some = ntToolButton();
const urls = []; const real = globalThis.fetch; globalThis.fetch = (u, i) => {{ urls.push(u); return real(u, i); }};
ANSWERS = [{{ status: 200, body: {json.dumps(rev)} }}]; await ntpOpen(true); out.review = el('ntpBox').innerHTML;
ntpGo('name'); out.name = el('ntpBox').innerHTML;
ANSWERS = [{{ status: 400, body: {{ detail: 'x' }} }}]; await ntpSave(); out.urls = urls; out.posts = posts;
""")
    assert got["unread"] == "" and got["none"] == "" and 'onclick="ntpOpen(true)">Make a SkyrimNet preset</button>' in got["some"]
    assert "SkyrimNet preset · step 1 of 2" in got["review"] and "New tasks" not in got["review"] and "5 of 5 selected" in got["review"]
    assert "SkyrimNet preset · step 2 of 2" in got["name"] and "adds only the tasks you ticked" in got["name"]
    assert got["urls"][0] == "/config/new-tasks/preset?all=true" and got["posts"][0]["body"]["all"] is True


def test_the_toolbar_line_carries_the_button(proxy_module, test_client):
    h = test_client.get("/").text
    assert "function ntToolButton(" in h and "typeof ntToolButton === 'function' ? ntToolButton() : ''" in h


@needs_node
def test_the_review_note_says_nothing_changes_yet_and_follows_the_ticks(tmp_path):
    talk = {"ais": ["lmstudio/talk", "lmstudio/spare"]}
    w = borrowed_world(tmp_path, routes={"dialogue": talk, "rumour_a": {"ais": ["lmstudio/mine"]}})
    rev = {**w.review(NAMELESS), "blocked": None, "otherWords": "Other tasks", "suggestedName": "MultiProxy 2"}
    got = js_run(f"""
ANSWERS = [{{ status: 200, body: {json.dumps(rev)} }}]; await ntpOpen(true);
out.many = el('ntpBox').innerHTML;
ntpTick('b_manifest_only', false); ntpTick('rumour_mixed', false); out.one = el('ntpBox').innerHTML;
ntpTick('a_nolist', false); out.none = el('ntpBox').innerHTML;
""")
    many = ("<strong>Nothing changes yet.</strong> These 3 tasks use your Dialogue setup today (LM Studio, 1 backup), and the preset keeps it. "
            "Later, give any task its own model in Quick Switch.")
    assert many in got["many"] and got["many"].count("ntp-safe ntp-note") == 2, "(the second note is the backups one) three tasks start with Dialogue's; the one with its own pick is not counted"
    assert ("<strong>Nothing changes yet.</strong> This task uses your Dialogue setup today (LM Studio, 1 backup), and the preset keeps it. "
            "Later, give it its own model in Quick Switch.") in got["one"] and "These" not in got["one"].split("ntpTopNote")[1].split("</div>")[0]
    assert "ntpTopNote" not in got["none"], "nothing ticked starts with Dialogue's: no note"
    for h in got.values():
        assert "at any time" not in h and "Cancel" in h and "Continue" in h, "the footer line is gone, its buttons stay"
    assert "Choose a model in **Quick Switch**." in js_run("out.w = NTP_WORDS.noModel;")["w"]


@needs_node
def test_the_backups_note_shows_only_for_a_ticked_own_pick_with_fewer_backups_than_dialogues(tmp_path):
    talk = {"ais": ["lmstudio/talk", "lmstudio/b1", "lmstudio/b2"]}
    mine = {"ais": ["lmstudio/mine"]}
    w = borrowed_world(tmp_path, routes={"dialogue": talk, "rumour_a": dict(mine), "a_nolist": {"ais": ["lmstudio/mine", "lmstudio/b1", "lmstudio/b2"]}, "b_manifest_only": dict(mine)})
    rev = {**w.review(NAMELESS), "blocked": None, "otherWords": "Other tasks", "suggestedName": "MultiProxy 2"}
    rev2 = {**rev, "rows": [{**r, "own": {**r["own"], "model": "other", "service": "Other"} if r["key"] == "b_manifest_only" else r["own"]} for r in rev["rows"]]}
    solo = {**rev, "rows": [r for r in rev["rows"] if r["key"] != "b_manifest_only"]}
    nobk = borrowed_world(tmp_path / "x", routes={"dialogue": {"ais": ["lmstudio/talk"]}, "rumour_a": dict(mine)})
    none = {**nobk.review(NAMELESS), "blocked": None, "otherWords": "Other tasks", "suggestedName": "MultiProxy 2"}
    got = js_run(f"""
ANSWERS = [{{ status: 200, body: {json.dumps(rev)} }}]; await ntpOpen(true); out.two = el('ntpBox').innerHTML;
ANSWERS = [{{ status: 200, body: {json.dumps(rev2)} }}]; await ntpOpen(true); out.mixed = el('ntpBox').innerHTML;
ANSWERS = [{{ status: 200, body: {json.dumps(solo)} }}]; await ntpOpen(true); out.one = el('ntpBox').innerHTML;
ntpTick('rumour_a', false); out.none = el('ntpBox').innerHTML;
ANSWERS = [{{ status: 200, body: {json.dumps(none)} }}]; await ntpOpen(true); out.nobackups = el('ntpBox').innerHTML;
""")
    two = ("<strong>Backups change.</strong> These 2 tasks have their own model (LM Studio, no backups), so after the import they no longer use Dialogue\u2019s 2 backups. "
           "You can add backups in Quick Switch.")
    assert two in got["two"] and got["two"].count("Backups change.") == 1, "the one with the same backups (a_nolist) is not counted"
    assert got["two"].index("Backups change.") < got["two"].index("Nothing changes yet."), "the backups note first, with the other note for the tasks that start with Dialogue's"
    assert got["mixed"].count("Backups change.") == 2 and "This task has its own model (LM Studio, no backups)" in got["mixed"] and "This task has its own model (Other, no backups)" in got["mixed"]
    assert "This task has its own model (LM Studio, no backups), so after the import it no longer uses Dialogue\u2019s 2 backups." in got["one"] and "These" not in got["one"].split("ntpBackupsNote")[1].split("</div>")[0]
    assert "Backups change." not in got["none"], "unticked: no note"
    assert "Backups change." not in got["nobackups"], "Dialogue has no backups"


@needs_node
def test_the_now_line_is_not_a_second_copy_of_the_answer_above_it(tmp_path):
    talk = {"ais": ["lmstudio/talk", "lmstudio/spare"]}
    w = borrowed_world(tmp_path, routes={"dialogue": talk, "rumour_a": {"ais": ["lmstudio/talk", "lmstudio/other"]}, "a_nolist": {"ais": ["lmstudio/talk"]}})
    rev = {**w.review(NAMELESS), "blocked": None, "otherWords": "Other tasks", "suggestedName": "MultiProxy 2"}
    got = js_run(f"""
ANSWERS = [{{ status: 200, body: {json.dumps(rev)} }}]; await ntpOpen(true);
const cell = k => ntpAnswerCell(ntpRows().find(r => r.key === k));
out.same_words = cell('rumour_a'); out.fewer_backups = cell('a_nolist'); out.starts_with_dialogues = cell('rumour_mixed');
""")
    assert "ntp-now" not in got["same_words"], "other backup, same words as Dialogue's: the same line twice"
    assert "ntp-now" not in got["starts_with_dialogues"]
    assert "Now: talk (LM Studio)" in got["fewer_backups"], "a pick without Dialogue's backups really changes what answers: kept"


# ---- a preset made from a setup that came from another SkyrimNet: the provider ids that are not there are the real MultiProxy provider's ------------
def _ids(doc):
    out = []
    for v in [doc["variants"][k] for k in doc["variants"]]:
        out += [p.get("provider_id") for p in (v.get("model_params") or []) if isinstance(p, dict)]
    return out


def foreign_world(tmp_path, providers=None):
    """The player's setup names the provider `custom` (the old SkyrimNet's id); this SkyrimNet's provider that points at MultiProxy is `custom-provider`."""
    w = World(tmp_path)
    (w.net / "config" / "OpenRouter.yaml").write_text(SETUP.replace("provider_id: mp", "provider_id: custom"), encoding="utf-8")
    (w.net / "config" / "Providers.yaml").write_text(providers or PROVIDERS.replace("id: mp", "id: custom-provider"), encoding="utf-8")
    return w


def test_an_id_from_another_setup_becomes_the_provider_that_is_really_there_and_real_ones_stay(tmp_path):
    w = foreign_world(tmp_path)
    got = w.save(ticked=["a_single", "b_mixed"])
    new = w.preset(got["file"])
    ids = _ids(new)
    assert "custom" not in ids and "custom-provider" in ids and got["fixedProviderIds"] > 0
    assert set(ids) == {"custom-provider", "ds", "other"} and [q["provider_id"] for q in new["variants"]["a_turns"]["model_params"]] == ["ds", "ds"], "the ids that exist here are left alone"
    assert [p["provider_id"] for p in new["variants"]["b_mixed"]["model_params"]] == ["custom-provider"], "the old id was not MultiProxy's here, so the list is replaced by one entry on the real provider"
    assert new["variants"]["old_only_mp"]["model_params"][0]["provider_id"] == "custom-provider", "a task that was not ticked is made readable too"
    before = (w.out / si.PRESET_FOLDER / "Before MultiProxy.yaml").read_text(encoding="utf-8")
    assert "provider_id: custom\n" in before and "custom-provider" not in before, "the backup is the player's setup exactly as it was"


def test_a_setup_whose_ids_all_exist_is_written_as_before(tmp_path):
    w = World(tmp_path)
    got = w.save(ticked=["a_single"])
    assert got["fixedProviderIds"] == 0 and set(_ids(w.preset(got["file"]))) == {"mp", "ds", "other"}


def test_with_two_providers_pointing_at_multiproxy_the_first_is_used(tmp_path):
    two = PROVIDERS.replace("id: mp", "id: first-one") + "  - id: second-one\n    name: Again\n    endpoint: http://127.0.0.1:8000/v1/chat/completions\n    api_style: chat\n"
    w = foreign_world(tmp_path, two)
    ids = _ids(w.preset(w.save(ticked=["a_single"])["file"]))
    assert "custom" not in ids and "second-one" not in ids and "first-one" in ids


def test_without_a_provider_for_multiproxy_nothing_is_written_even_with_foreign_ids(tmp_path):
    w = foreign_world(tmp_path, PROVIDERS.replace("127.0.0.1:8000", "127.0.0.1:9999").replace("id: mp", "id: custom-provider"))
    with pytest.raises(Exception) as e:
        w.save(ticked=["a_single"])
    assert e.value.code == "pick-provider" and w.files() == [], "(2026-12-03) asked for, never guessed"
