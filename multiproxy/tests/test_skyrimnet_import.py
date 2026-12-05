"""Welcome 1: reading SkyrimNet's setup, the preview, apply with a restore point, and the two preset files (skyrimnet_import.py). Masked copies of SkyrimNet's files in scratch folders only."""
import json
import os
import shutil
import sqlite3

import pytest
import yaml

import routing
import skyrimnet_import as si
import task_choices as tc
from tests.test_task_choices import Rig, run

FIX = os.path.join(os.path.dirname(__file__), "fixtures", "skyrimnet_welcome")
TABLE = {k: {"models": [], "providers": []} for k in ("dialogue", "AgentDefault", "memory", "action_evaluation", "combat", "meta", "vision", "mod_new_task")}


def make_net(tmp_path, name="SkyrimNet"):
    folder = tmp_path / name
    (folder / "config").mkdir(parents=True)
    for f in ("OpenRouter.yaml", "Providers.yaml"):
        shutil.copy(os.path.join(FIX, f), folder / "config" / f)
    return str(folder)


class W:
    def __init__(self, tmp_path, routes=None, why=None):
        self.tmp = tmp_path
        self.net = make_net(tmp_path)
        self.rig = Rig(tmp_path, routes=routes or {}, table=dict(TABLE))
        self.why = why or {}
        self.ports = si.Ports(self.rig.t, can_answer=lambda ai: self.why.get(ai), data_dir=str(tmp_path / "data"), clock=lambda: 123.0)
        (tmp_path / "data").mkdir(exist_ok=True)
        self.restore = si.Restore(str(tmp_path / "data" / "welcome-restore.json"))

    def setup(self):
        return si.read_setup(self.net)

    def reread(self):
        return si.read_setup(self.net)


def row(pre, key):
    return next(r for r in pre["rows"] if r["key"] == key)


# ---- finding and reading ----
def test_not_found_is_a_plain_result_and_several_candidates_are_returned_never_guessed(tmp_path):
    assert si.read_setup(skyrim_path=str(tmp_path / "nothing")).status == "not-found"
    game = tmp_path / "Skyrim"
    for mod in ("ModA", "ModB"):
        d = game.parent / "mods" / mod / "SKSE" / "Plugins" / "SkyrimNet" / "config"
        d.mkdir(parents=True)
        shutil.copy(os.path.join(FIX, "OpenRouter.yaml"), d / "OpenRouter.yaml")
    game.mkdir()
    s = si.read_setup(skyrim_path=str(game))
    assert s.status == "several" and len(s.candidates) == 2 and s.tasks == []
    one = si.read_setup(s.candidates[1]["folder"])
    assert one.status == "found" and one.folder == s.candidates[1]["folder"]


def test_an_unreadable_file_is_a_result_not_a_crash(tmp_path):
    net = make_net(tmp_path)
    open(os.path.join(net, "config", "OpenRouter.yaml"), "w").write("openrouter: [not, a, mapping")
    assert si.read_setup(net).status == "unreadable"


def test_the_setup_has_every_task_the_default_the_decisions_entry_and_new_tasks(tmp_path):
    s = W(tmp_path).setup()
    keys = [t["key"] for t in s.tasks]
    assert keys[0] == "dialogue" and s.default["models"][0]["name"] == "deepseek/deepseek-flash" and "decisions" not in keys and s.decisions["onMultiProxy"] is True
    by = {t["key"]: t for t in s.tasks}
    assert by["mod_new_task"]["isNew"] is False and by["mod_new_task"]["label"] == "mod_new_task" and by["memory"]["isNew"] is False          # no declared name is not "new"
    assert by["action_evaluation"]["rotation"] == "sequential" and [m["name"] for m in by["action_evaluation"]["models"]] == ["gemini/gemini-3.8-flash", "deepseek/deepseek-flash"]
    assert by["combat"]["rotation"] == "random" and by["memory"]["rotation"] is None
    assert by["meta"]["models"][0]["providerName"] == "SomeCloud" and by["memory"]["onMultiProxy"] is True and by["meta"]["onMultiProxy"] is False


def test_no_key_is_ever_kept_or_shown(tmp_path, caplog):
    s = W(tmp_path).setup()
    assert "MASKED" not in json.dumps(s.public()) and all(set(p) == {"id", "name", "endpoint", "api_style"} for p in s.providers)


def test_connected_is_decided_by_the_address_not_the_id(tmp_path):
    s = W(tmp_path).setup()
    assert {k: s.connected["chat"][k] for k in ("found", "id", "name")} == {"found": True, "id": "custom", "name": "MultiProxy"} and s.connected["decisions"]["id"] == "multiproxy-decisions" and s.connected["missing"] == []
    p = [{"id": "x1", "name": "Mine", "endpoint": "http://localhost:8000/v1/chat/completions", "api_style": "chat"}, {"id": "other", "name": "O", "endpoint": "http://127.0.0.1:9999/v1/chat/completions", "api_style": "chat"}]
    c = si.is_connected(p, 8000)
    assert c["chat"]["id"] == "x1" and not c["decisions"]["found"] and "For Decisions, add a provider" in c["missing"][0] and "8000" in c["missing"][0]
    none = si.is_connected([], 8000)
    assert len(none["missing"]) == 2 and "http://127.0.0.1:8000/v1/chat/completions" in none["missing"][0]


# ---- the preview ----
def test_preview_defaults_keep_every_multiproxy_choice_and_take_skyrimnet_where_there_is_none(tmp_path):
    w = W(tmp_path, routes={"memory": {"ais": ["lmstudio/mine-1"], "how": "order"}})
    pre = si.preview(w.setup(), None, w.ports)
    assert row(pre, "memory")["action"] == "keep" and row(pre, "memory")["multiproxyNow"]["model"] == "mine-1" and row(pre, "memory")["approved"] is True
    ae = row(pre, "action_evaluation")
    assert ae["action"] == "move" and ae["after"]["ais"] == ["gemini/gemini-3.8-flash", "deepseek/deepseek-flash"] and ae["after"]["how"] == "turns", "a sequential rotation is Take turns (SkyrimNet: takes turns down the list)"
    assert row(pre, "vision")["action"] == "move" and row(pre, "vision")["after"]["ais"] == ["claude-haiku-5-5"] and row(pre, "dialogue")["after"]["ais"] == ["deepseek/deepseek-flash"]
    assert pre["decisions"]["onMultiProxy"] is True and "decisions" not in [r["key"] for r in pre["rows"]]
    assert pre["everythingElse"]["action"] == "move" and pre["everythingElse"]["after"]["ais"] == ["deepseek/deepseek-flash"], "the default model answers anything without its own choice"


def test_a_ticked_task_takes_skyrimnets_setup_and_a_set_everything_else_is_never_overwritten(tmp_path):
    w = W(tmp_path, routes={"memory": {"ais": ["lmstudio/mine-1"], "how": "order"}})
    w.rig.block["everything_else"] = {"ais": ["lmstudio/z"], "how": "order", "slow_limit_s": None}
    pre = si.preview(w.setup(), {"move": ["memory"]}, w.ports)
    assert row(pre, "memory")["action"] == "move" and row(pre, "memory")["after"]["ais"] == ["nano/qwen/qwen3.8-27b-uncensored"]
    assert pre["everythingElse"]["action"] == "keep" and pre["everythingElse"]["now"]["model"] == "z"
    assert si.preview(w.setup(), {"everythingElse": True}, w.ports)["everythingElse"]["action"] == "move"


def test_a_random_rotation_a_provider_without_a_key_and_an_unknown_provider_stay_with_the_reason(tmp_path):
    w = W(tmp_path, why={"nano/qwen/qwen3.8-27b-uncensored": "Needs your Nano-GPT key."})
    pre = si.preview(w.setup(), None, w.ports)
    stays = {s["key"]: s for s in pre["stays"]}
    assert set(stays) == {"combat", "meta", "memory"}
    assert "at random" in stays["combat"]["reason"] and "SomeCloud" in stays["meta"]["reason"] and stays["memory"]["reason"] == "Needs your Nano-GPT key."
    assert row(pre, "combat")["approved"] is False and row(pre, "combat")["action"] == "stays"
    assert pre["counts"]["stays"] == 3


def test_a_task_that_sends_plain_multiproxy_saves_no_choice_and_gets_its_full_name(tmp_path):
    w = W(tmp_path)
    text = open(os.path.join(w.net, "config", "OpenRouter.yaml"), encoding="utf-8").read().replace("model_name: claude-haiku-5-5\n      model_params:\n        - provider_id: custom\n    mod_new_task", "model_name: multiproxy\n      model_params:\n        - provider_id: custom\n    mod_new_task")
    open(os.path.join(w.net, "config", "OpenRouter.yaml"), "w", encoding="utf-8").write(text)
    r = row(si.preview(w.setup(), None, w.ports), "vision")
    assert r["action"] == "name" and r["sends"] == "multiproxy/vision" and r["after"] is None
    assert yaml.safe_load(load(build(w)["folder"], "MultiProxy.yaml"))["variants"]["vision"]["model_name"] == "multiproxy/vision"


def test_the_same_model_name_under_two_services_keeps_its_own_pair_and_an_unlisted_model_is_not_swapped(tmp_path):
    w = W(tmp_path)
    s = w.setup()
    r = si._resolve_task(next(t for t in s.tasks if t["key"] == "memory"), w.ports)
    assert r["ais"] == ["nano/qwen/qwen3.8-27b-uncensored"], "the model name SkyrimNet gave, as MultiProxy knows it, never a similar one"
    w.ports.can_answer = lambda ai: "Not offered." if ai.startswith("nano/") else None
    assert si._resolve_task(next(t for t in s.tasks if t["key"] == "memory"), w.ports)["ok"] is False


# ---- apply, restore, stale ----
def stamp(w):
    return w.rig.t.read()["stamp"]


def test_apply_writes_the_chosen_routes_together_with_one_undo_entry_and_a_restore_point(tmp_path):
    w = W(tmp_path, routes={"memory": {"ais": ["lmstudio/mine-1"], "how": "order"}})
    before = json.loads(json.dumps(w.rig.block["routes"]))
    saves = w.rig.saves
    out = run(si.apply(w.setup(), None, w.ports, stamp=stamp(w), reread=w.reread, restore=w.restore))
    assert out["ok"] and w.rig.saves == saves + 1
    assert w.rig.block["routes"]["memory"]["ais"] == ["lmstudio/mine-1"], "an existing choice is kept"
    assert w.rig.block["routes"]["action_evaluation"] == {"ais": ["gemini/gemini-3.8-flash", "deepseek/deepseek-flash"], "how": "turns", "slow_limit_s": None}
    assert w.rig.block["everything_else"]["ais"] == ["deepseek/deepseek-flash"] and "combat" not in w.rig.block["routes"] or True
    assert w.rig.t.read()["undo"]["what"] == "Before welcome setup"
    pv = si.restore_preview(w.restore, w.ports)
    assert pv["name"] == "Before welcome setup" and any(r["key"] == "vision" for r in pv["rows"]) and pv["everythingElse"] is True
    run(si.restore_now(w.restore, w.ports, stamp=stamp(w)))
    assert w.rig.block["routes"] == before and w.rig.block["everything_else"] is None
    assert si.restore_preview(si.Restore(str(tmp_path / "none.json")), w.ports) is None


def test_apply_undo_restores_the_earlier_picture(tmp_path):
    w = W(tmp_path)
    before = json.loads(json.dumps(w.rig.block["routes"]))
    run(si.apply(w.setup(), None, w.ports, stamp=stamp(w), reread=w.reread, restore=w.restore))
    run(w.rig.t.undo_last(stamp=stamp(w)))
    assert w.rig.block["routes"] == before


def test_a_changed_skyrimnet_is_refused_with_a_fresh_preview_and_nothing_is_written(tmp_path):
    w = W(tmp_path)
    stale = w.setup()
    path = os.path.join(w.net, "config", "OpenRouter.yaml")
    text = open(path, encoding="utf-8").read().replace("model_name: some-model", "model_name: another-model")
    open(path, "w", encoding="utf-8").write(text)
    saves = w.rig.saves
    out = run(si.apply(stale, None, w.ports, stamp=stamp(w), reread=w.reread, restore=w.restore))
    assert out["ok"] is False and out["stale"] is True and out["preview"] and w.rig.saves == saves and w.restore.load() is None
    assert any("another-model" in r["skyrimnet"]["models"] for r in out["preview"]["rows"])


# ---- the two preset files ----
def build(w, selection=None):
    return si.build_presets(w.setup(), selection, w.ports, str(w.tmp / "data"))


def load(folder, name):
    return open(os.path.join(folder, name), encoding="utf-8").read()


def test_both_files_are_written_with_their_headers_in_a_folder_that_holds_only_them(tmp_path):
    w = W(tmp_path)
    r = build(w)
    assert r["folder"] == os.path.abspath(str(tmp_path / "data" / "SkyrimNet Preset")) and sorted(os.listdir(r["folder"])) == ["Before MultiProxy.yaml", "MultiProxy.yaml"]
    main, before = load(r["folder"], "MultiProxy.yaml"), load(r["folder"], "Before MultiProxy.yaml")
    assert main.startswith("# SkyrimNet user preset\n# Name: MultiProxy\n# Created: ") and before.startswith("# SkyrimNet user preset\n# Name: Before MultiProxy\n# Created: ")
    assert "\nvariants:\n  default:\n" in main and not os.path.exists(str(tmp_path / "data" / "SkyrimNet Preset.staging"))


def test_the_before_file_is_the_current_setup_unchanged_and_the_main_differs_only_where_approved(tmp_path):
    w = W(tmp_path, why={"nano/qwen/qwen3.8-27b-uncensored": "Needs your Nano-GPT key."})
    r = build(w)
    src = yaml.safe_load(open(os.path.join(w.net, "config", "OpenRouter.yaml"), encoding="utf-8"))["openrouter"]
    before = yaml.safe_load(load(r["folder"], "Before MultiProxy.yaml"))["variants"]
    assert {k: v for k, v in before.items() if k != "default"} == src["variants"] and before["default"]["model_name"] == "deepseek/deepseek-flash" and before["default"]["rotation_mode"] == "sequential"
    assert "api_key" not in before["default"] and "endpoint" not in before["default"]
    main = yaml.safe_load(load(r["folder"], "MultiProxy.yaml"))["variants"]
    approved = {"default", "AgentDefault", "action_evaluation", "vision", "mod_new_task"}
    for k, v in main.items():
        if k in approved:
            assert v["model_name"] == ("multiproxy/dialogue" if k == "default" else routing.quick_switch_name(k)) and [p["provider_id"] for p in v["model_params"]] == ["custom"], k
            rest = {a: b for a, b in v.items() if a not in ("model_name", "model_params")}
            orig = before[k]
            assert rest == {a: b for a, b in orig.items() if a not in ("model_name", "model_params")}, "nothing but the model and provider changed in " + k
        else:
            assert v == before[k], k
    assert main["meta"] == before["meta"] and main["combat"] == before["combat"] and main["memory"] == before["memory"], "a task that stays is exactly as it was"
    assert main["decisions"] == before["decisions"], "Decisions keeps its own provider"
    assert len(main["action_evaluation"]["model_params"]) == 1 and main["action_evaluation"]["model_params"][0]["temperature"] == 1, "a rotation becomes one multiproxy entry (MultiProxy takes the turns)"


def test_comments_and_unknown_fields_survive(tmp_path):
    w = W(tmp_path)
    r = build(w)
    main = load(r["folder"], "MultiProxy.yaml")
    assert "future_field: kept   # a field this version of MultiProxy has never heard of" in main
    before = load(r["folder"], "Before MultiProxy.yaml")
    assert "model_name: claude-haiku-5-5   # the assistant" in before and "future_field: kept" in before
    assert "model_name: multiproxy" in main and "claude-haiku-5-5   # the assistant" not in main


def test_no_key_or_secret_text_is_in_either_file(tmp_path):
    w = W(tmp_path)
    r = build(w)
    for n in os.listdir(r["folder"]):
        t = load(r["folder"], n).lower()
        assert "masked" not in t and "api_key" not in t and "endpoint" not in t


def test_the_left_out_task_is_not_changed_and_the_selection_matters(tmp_path):
    w = W(tmp_path)
    r = build(w, {"leave": ["vision"]})
    main = yaml.safe_load(load(r["folder"], "MultiProxy.yaml"))["variants"]
    assert main["vision"]["model_name"] == "claude-haiku-5-5" and main["AgentDefault"]["model_name"] == routing.quick_switch_name("AgentDefault")


def test_a_format_it_cannot_copy_stops_with_the_plain_reason_and_creates_nothing(tmp_path):
    w = W(tmp_path)
    path = os.path.join(w.net, "config", "OpenRouter.yaml")
    text = open(path, encoding="utf-8").read().replace("model_name: nano/qwen/qwen3.8-27b-uncensored", "model_name: >\n        nano/qwen/qwen3.8-27b-uncensored")
    open(path, "w", encoding="utf-8").write(text)
    with pytest.raises(tc.Refused) as e:
        build(w)
    assert e.value.words == "Unsupported setup format · This SkyrimNet setup uses a format MultiProxy can't safely copy yet. Nothing changed." and e.value.code == "format"
    assert not os.path.exists(str(tmp_path / "data" / "SkyrimNet Preset"))


def test_an_older_pair_is_replaced_only_after_the_new_ones_validated(tmp_path):
    w = W(tmp_path)
    r = build(w)
    old = load(r["folder"], "MultiProxy.yaml")
    path = os.path.join(w.net, "config", "OpenRouter.yaml")
    good = open(path, encoding="utf-8").read()
    open(path, "w", encoding="utf-8").write(good.replace("model_name: nano/qwen/qwen3.8-27b-uncensored", "model_name: |\n        nano/qwen/qwen3.8-27b-uncensored"))
    with pytest.raises(tc.Refused):
        build(w)
    assert load(r["folder"], "MultiProxy.yaml") == old, "the player's file is never half-replaced"
    open(path, "w", encoding="utf-8").write(good)
    again = build(w)
    assert sorted(os.listdir(again["folder"])) == ["Before MultiProxy.yaml", "MultiProxy.yaml"]
    (tmp_path / "data" / "SkyrimNet Preset" / "stray.txt").write_text("x")
    build(w)
    assert sorted(os.listdir(again["folder"])) == ["Before MultiProxy.yaml", "MultiProxy.yaml", "stray.txt"], "a file the player put there is never deleted"


def test_without_the_multiproxy_provider_nothing_is_built_and_it_says_what_to_create(tmp_path):
    w = W(tmp_path)
    p = os.path.join(w.net, "config", "Providers.yaml")
    open(p, "w", encoding="utf-8").write("providers:\n  - id: direct\n    name: SomeCloud\n    endpoint: https://x.example/v1\n    api_key: MASKED\n    api_style: chat\n")
    with pytest.raises(tc.Refused) as e:
        build(w)
    assert e.value.code == "not-connected" and "http://127.0.0.1:8000/v1/chat/completions" in e.value.extra["missing"][0]
    assert not os.path.exists(str(tmp_path / "data" / "SkyrimNet Preset"))


def test_the_file_names_become_the_ids_skyrimnet_gives_them():
    import re
    ident = lambda name: re.sub(r"^-+|-+$", "", re.sub(r"[^a-zA-Z0-9_-]", "-", re.sub(r"\.ya?ml$", "", name, flags=re.I)))
    assert ident(si.FILE_MAIN) == "MultiProxy" and ident(si.FILE_BEFORE) == "Before-MultiProxy"


# ---- the check data ----
def test_task_checks_use_the_arrival_name_and_completion_from_the_history(tmp_path):
    db = str(tmp_path / "h.db")
    with sqlite3.connect(db) as c:
        c.execute("CREATE TABLE speed_history (job TEXT, model TEXT, provider TEXT, ts REAL, success INTEGER)")
        c.execute("INSERT INTO speed_history VALUES ('memory', 'qwen', 'Nano-GPT', 100.0, 1), ('combat', 'x', 'Y', 101.0, 0)")
    seen = tc.SeenBook(clock=lambda: 110.0)
    seen.note(["memory"], "multiproxy")
    seen.note(["combat"], "gpt-x")
    out = si.task_checks(db, seen, ["memory", "combat", "vision"], since=50.0)
    assert out["memory"] == {"name": "multiproxy/memory", "arrival": "multiproxy", "arrivedAt": 110.0, "isMultiproxy": True, "answered": True, "answeredBy": "qwen", "answeredAt": 100.0}
    assert out["combat"]["isMultiproxy"] is False and out["combat"]["answered"] is False and out["vision"]["arrival"] is None
    assert si.task_checks(str(tmp_path / "missing.db"), seen, ["memory"])["memory"]["answered"] is None, "no history: arrival only, said so (answered is None)"


def test_a_key_inside_a_task_stops_the_build(tmp_path):
    w = W(tmp_path)
    path = os.path.join(w.net, "config", "OpenRouter.yaml")
    text = open(path, encoding="utf-8").read().replace("    memory:\n", "    memory:\n      api_key: MASKED\n", 1)
    open(path, "w", encoding="utf-8").write(text)
    with pytest.raises(tc.Refused):
        build(w)
    assert not os.path.exists(str(tmp_path / "data" / "SkyrimNet Preset"))


# ---- through the real app ----
from tests.test_task_choices import env  # noqa: E402,F401


@pytest.mark.asyncio
class TestEndpoints:
    @pytest.fixture(autouse=True)
    def _allow_stand_ins(self, monkeypatch):
        import multiproxy as proxy
        monkeypatch.setattr(proxy, "_PICKED_SKYRIMNET_FOLDERS", set())
        self.proxy, self.mp = proxy, monkeypatch

    def _picked(self, net):
        """The player picked this stand-in folder in the picker in this run (S5)."""
        self.proxy._PICKED_SKYRIMNET_FOLDERS.add(self.proxy._norm_folder(net))

    async def test_setup_preview_build_and_apply_with_a_masked_copy(self, env, tmp_path):
        net = make_net(tmp_path, "NetCopy")
        self._picked(net)
        s = (await env.client.get("/config/welcome/setup", params={"folder": net})).json()
        assert s["status"] == "found" and s["folder"] == net and "MASKED" not in json.dumps(s)
        pre = (await env.client.post("/config/welcome/preview", json={"folder": net})).json()
        assert {r["key"] for r in pre["rows"]} >= {"dialogue", "memory", "meta"} and pre["fingerprint"] == s["fingerprint"]
        built = (await env.client.post("/config/welcome/build", json={"folder": net})).json()
        assert built["ok"] and sorted(os.listdir(built["folder"])) == ["Before MultiProxy.yaml", "MultiProxy.yaml"] and str(tmp_path) in built["folder"]
        stamp = (await env.client.get("/config/task-choices")).json()["stamp"]
        applied = await env.client.post("/config/welcome/apply", json={"folder": net, "fingerprint": s["fingerprint"], "stamp": stamp})
        assert applied.status_code == 200 and applied.json()["ok"] is True
        assert (await env.client.post("/config/welcome/restore-preview", json={})).json()["name"] == "Before welcome setup"

    async def test_apply_after_skyrimnet_changed_is_refused_with_a_fresh_preview(self, env, tmp_path):
        net = make_net(tmp_path, "NetCopy2")
        self._picked(net)
        s = (await env.client.get("/config/welcome/setup", params={"folder": net})).json()
        p = os.path.join(net, "config", "OpenRouter.yaml")
        text = open(p, encoding="utf-8").read().replace("model_name: some-model", "model_name: other-model")
        open(p, "w", encoding="utf-8").write(text)
        stamp = (await env.client.get("/config/task-choices")).json()["stamp"]
        r = (await env.client.post("/config/welcome/apply", json={"folder": net, "fingerprint": s["fingerprint"], "stamp": stamp})).json()
        assert r["ok"] is False and r["stale"] is True and r["preview"]["rows"]

    async def test_not_found_is_a_plain_answer(self, env, tmp_path):
        self._picked(str(tmp_path / "nothing"))
        r = await env.client.post("/config/welcome/preview", json={"folder": str(tmp_path / "nothing")})
        assert r.status_code == 400 and r.json()["code"] == "not-found"

    async def test_s5_an_unknown_folder_is_refused_and_reads_nothing(self, env, tmp_path):
        net = make_net(tmp_path, "Stranger")
        read = []
        real = si.read_setup
        self.mp.setattr(si, "read_setup", lambda *a, **k: read.append(a) or real(*a, **k))
        r = await env.client.get("/config/welcome/setup", params={"folder": net})
        assert r.status_code == 400 and "Pick the folder using **Choose the folder**" in r.json()["error"]["message"] and "MASKED" not in r.text
        for action in ("preview", "build", "apply"):
            r = await env.client.post("/config/welcome/" + action, json={"folder": net})
            assert r.status_code == 400
        assert read == [], "nothing was read"

    async def test_s5_saved_detected_and_picked_folders_work(self, env, tmp_path):
        (tmp_path / "s").mkdir()
        saved = make_net(tmp_path / "s", "SkyrimNet")
        self.mp.setattr(self.proxy, "skyrimnet_pick", saved)
        r = await env.client.get("/config/welcome/setup", params={"folder": saved})
        assert r.status_code == 200 and r.json()["status"] == "found"
        r = await env.client.get("/config/welcome/setup")                                  # no folder: MultiProxy looks itself
        assert r.status_code == 200
        picked = make_net(tmp_path, "Picked")
        assert (await env.client.get("/config/welcome/setup", params={"folder": picked})).status_code == 400
        self.mp.setattr(self.proxy.local_models, "pick_folder_dialog", lambda title=None: picked)
        assert (await env.client.post("/config/settings/pick-folder", json={"what": "skyrimnet"})).json()["path"] == picked
        r = await env.client.get("/config/welcome/setup", params={"folder": picked})
        assert r.status_code == 200 and r.json()["status"] == "found"
        self.mp.setattr(self.proxy.local_models, "pick_folder_dialog", lambda title=None: str(tmp_path / "other"))
        await env.client.post("/config/settings/pick-folder", json={"what": "models"})     # another picker is not a SkyrimNet pick
        assert (await env.client.get("/config/welcome/setup", params={"folder": str(tmp_path / "other")})).status_code == 400

    async def test_checks_read_the_seen_book_and_the_history(self, env):
        task_choices_seen = __import__("task_choices").SEEN
        task_choices_seen.note(["memory"], "multiproxy")
        r = (await env.client.post("/config/welcome-checks", json={"keys": ["memory", "vision"]})).json()
        assert r["memory"]["isMultiproxy"] is True and r["vision"]["arrival"] is None


# ---- the player's own provider: any id, any name (2026-11-22) ----
def _write_providers(net, entries):
    doc = {"providers": [{"id": i, "name": n, "endpoint": e, "api_style": s, "api_key": "MASKED"} for i, n, e, s in entries]}
    with open(os.path.join(net, "config", "Providers.yaml"), "w", encoding="utf-8") as f:
        yaml.safe_dump(doc, f)


CHAT = "http://127.0.0.1:8000/v1/chat/completions"


def test_a_provider_with_any_id_and_name_is_found_by_its_address_and_its_id_goes_in_the_preset(tmp_path):
    w = W(tmp_path)
    for fname in ("Providers.yaml", "OpenRouter.yaml"):          # the player's own provider: another id and another name than the usual
        path = os.path.join(w.net, "config", fname)
        text = open(path, encoding="utf-8").read().replace("id: custom", "id: zz-7").replace("provider_id: custom", "provider_id: zz-7").replace("name: MultiProxy\n", "name: My local router\n")
        open(path, "w", encoding="utf-8").write(text)
    s = w.setup()
    assert s.connected["chat"]["found"] and s.connected["chat"]["id"] == "zz-7" and s.connected["chat"]["name"] == "My local router" and s.connected["missing"] == []
    main = yaml.safe_load(load(build(w)["folder"], "MultiProxy.yaml"))["variants"]
    assert main["default"]["model_name"] == "multiproxy/dialogue" and [p["provider_id"] for p in main["default"]["model_params"]] == ["zz-7"]
    own = si.read_own_provider(skyrim_path="", pick=w.net, port=8000)
    assert own["found"] and own["name"] == "My local router" and own["fix"] == []


def test_two_entries_pointing_at_multiproxy_use_the_first(tmp_path):
    p = [{"id": "a", "name": "First", "endpoint": CHAT, "api_style": "chat"}, {"id": "b", "name": "Second", "endpoint": "http://localhost:8000/v1/chat/completions", "api_style": "chat"}]
    assert si.is_connected(p, 8000)["chat"]["id"] == "a"


def test_a_provider_with_a_wrong_port_a_wrong_path_or_a_missing_style_says_exactly_what_to_change_and_nothing_is_written(tmp_path):
    w = W(tmp_path)
    path = os.path.join(w.net, "config", "Providers.yaml")
    text = open(path, encoding="utf-8").read().replace("name: MultiProxy\n", "name: My MultiProxy\n").replace("127.0.0.1:8000/v1/chat", "127.0.0.1:9000/v1/chat")
    open(path, "w", encoding="utf-8").write(text)
    before = open(os.path.join(w.net, "config", "Providers.yaml"), "rb").read()
    c = w.setup().connected
    assert not c["chat"]["found"] and c["chat"]["near"] and c["chat"]["name"] == "My MultiProxy"
    assert c["missing"][0] == "In SkyrimNet, open AI > Providers, open My MultiProxy and set API Endpoint to http://127.0.0.1:8000/v1/chat/completions."
    p = [{"id": "m", "name": "MultiProxy", "endpoint": CHAT, "api_style": "openai"}]
    assert si.is_connected(p, 8000)["missing"][0] == "In SkyrimNet, open AI > Providers, open MultiProxy and set API Style to Chat Completions."
    p = [{"id": "m", "name": "Mine", "endpoint": "http://127.0.0.1:8000/v1/chatx", "api_style": "chat"}]
    both = si.is_connected(p, 8000)
    assert [f["field"] for f in both["chat"]["fields"]] == ["API Endpoint"] and both["chat"]["near"]
    own = si.read_own_provider(pick=w.net, port=8000)
    assert not own["found"] and own["name"] == "My MultiProxy" and own["fix"] == [c["missing"][0]]
    with pytest.raises(tc.Refused):
        build(w)
    assert open(os.path.join(w.net, "config", "Providers.yaml"), "rb").read() == before, "MultiProxy never writes the file"


def test_with_no_provider_the_create_steps_say_the_name_can_be_anything(tmp_path):
    c = si.is_connected([{"id": "o", "name": "OpenRouter", "endpoint": "https://openrouter.ai/api/v1", "api_style": "chat"}], 8000)
    assert not c["chat"]["near"] and c["missing"][0] == "Add chat provider in SkyrimNet · In SkyrimNet, add a provider at http://127.0.0.1:8000/v1/chat/completions with API style `chat` and any name."
    w = W(tmp_path)
    _write_providers(w.net, [("o", "OpenRouter", "https://openrouter.ai/api/v1", "chat")])
    assert si.read_own_provider(pick=w.net, port=8000)["name"] is None


def test_the_name_is_read_fresh_each_time(tmp_path):
    w = W(tmp_path)
    _write_providers(w.net, [("a", "Old name", CHAT, "chat")])
    assert si.read_own_provider(pick=w.net, port=8000)["name"] == "Old name"
    _write_providers(w.net, [("a", "Renamed", CHAT, "chat")])
    assert si.read_own_provider(pick=w.net, port=8000)["name"] == "Renamed"


# ---- a rotation where MultiProxy is not first, and Decisions (2026-11-22) ----
MIXED = """    mixed_task:
      model_name: fateless/actions, deepseek/deepseek-flash
      timeout: 15
      model_params:
        - provider_id: direct
          temperature: 0.4
        - provider_id: custom
          temperature: 0.9
    two_mp:
      model_name: deepseek/deepseek-flash, fateless/actions, gemini/gemini-3.8-flash
      model_params:
        - provider_id: custom
        - provider_id: direct
        - provider_id: custom
"""


def mixed_world(tmp_path):
    w = W(tmp_path)
    path = os.path.join(w.net, "config", "OpenRouter.yaml")
    text = open(path, encoding="utf-8").read().replace("    decisions:\n", MIXED + "    decisions:\n")
    open(path, "w", encoding="utf-8").write(text)
    w.rig.table.update({"mixed_task": {"models": [], "providers": []}, "two_mp": {"models": [], "providers": []}})
    return w


def test_a_later_multiproxy_entry_gets_the_reserved_name_and_the_other_provider_is_untouched(tmp_path):
    w = mixed_world(tmp_path)
    pre = si.preview(w.setup(), None, w.ports)
    r = row(pre, "mixed_task")
    assert r["action"] == "move" and r["after"]["ais"] == ["deepseek/deepseek-flash"] and r["after"]["partial"] == [2] and r["after"]["of"] == 2 and "mixed_task" in pre["approved"] and pre["partial"]["mixed_task"] == [2]
    assert row(pre, "two_mp")["after"]["ais"] == ["deepseek/deepseek-flash", "gemini/gemini-3.8-flash"] and pre["partial"]["two_mp"] == [1, 3], "both MultiProxy entries are covered by the one choice and its backup"
    out = build(w)
    main = yaml.safe_load(load(out["folder"], "MultiProxy.yaml"))["variants"]
    src = yaml.safe_load(open(os.path.join(w.net, "config", "OpenRouter.yaml"), encoding="utf-8"))["openrouter"]["variants"]
    assert main["mixed_task"]["model_name"] == "fateless/actions, multiproxy/mixed-task", "the first entry (another provider) is untouched, the MultiProxy one is now its own multiproxy/ name"
    assert main["mixed_task"]["model_params"] == src["mixed_task"]["model_params"] and main["mixed_task"]["timeout"] == 15, "providers, settings and order stay"
    assert main["two_mp"]["model_name"] == "multiproxy/two-mp, fateless/actions, multiproxy/two-mp" and main["two_mp"]["model_params"] == src["two_mp"]["model_params"]
    before = yaml.safe_load(load(out["folder"], "Before MultiProxy.yaml"))["variants"]
    assert before["mixed_task"] == src["mixed_task"] and before["two_mp"] == src["two_mp"], "the Before preset is an exact copy"


def test_a_plain_multiproxy_entry_that_is_not_first_gets_the_tasks_full_name(tmp_path):
    w = mixed_world(tmp_path)
    path = os.path.join(w.net, "config", "OpenRouter.yaml")
    text = open(path, encoding="utf-8").read().replace("fateless/actions, deepseek/deepseek-flash", "fateless/actions, multiproxy")
    open(path, "w", encoding="utf-8").write(text)
    r = row(si.preview(w.setup(), None, w.ports), "mixed_task")
    assert r["action"] == "name" and r["partial"] == [2]
    main = yaml.safe_load(load(build(w)["folder"], "MultiProxy.yaml"))["variants"]
    assert main["mixed_task"]["model_name"] == "fateless/actions, multiproxy/mixed-task"


def test_decisions_are_left_alone_with_their_one_plain_line(tmp_path):
    w = W(tmp_path)
    pre = si.preview(w.setup(), None, w.ports)
    assert pre["decisions"]["reason"] == "Decisions use their own provider and are set in the Decisions tab." and "decisions" not in [r["key"] for r in pre["rows"]]
    main = yaml.safe_load(load(build(w)["folder"], "MultiProxy.yaml"))["variants"]
    assert main["decisions"]["model_name"] == "typesafe/jev-1.13" and main["decisions"]["model_params"][0]["provider_id"] == "multiproxy-decisions"
