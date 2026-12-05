"""Quick Switch part 3: presets (task_presets.py) and the endpoints behind the card's preset line. Fake engines, scratch settings folders, no keys."""
import json

import pytest

import routing
import task_choices as tc
import task_presets as tp
from tests.test_task_choices import Rig, LMS, PAY, run, env  # noqa: F401
from tests.test_routing import set_routes


class Gone:
    def __init__(self):
        self.bad = {}

    def __call__(self, ai):
        return self.bad.get(ai)


def make(tmp_path, routes=None, **kw):
    r = Rig(tmp_path, routes=routes if routes is not None else {"dialogue": {"ais": ["lmstudio/a-1", "lmstudio/b-1"], "how": "order"}, "memory": {"ais": ["lmstudio/a-1"], "how": "turns"}}, **kw)
    gone = Gone()
    book = tp.PresetBook(str(tmp_path / "presets.json"))
    return r, gone, book, tp.TaskPresets(r.t, book, gone)


def stamp(r):
    return r.t.read()["stamp"]


# ---- saving, naming, changed ----
def test_save_update_rename_delete_and_the_line_says_changed(tmp_path):
    r, gone, book, p = make(tmp_path)
    s = p.save("Evening play")
    assert s["presets"] == [{"id": s["current"]["id"], "name": "Evening play"}] and s["current"]["label"] == "Evening play" and s["current"]["changed"] is False
    run(r.t.write_task("dialogue", LMS, "lmstudio/c-1", stamp=stamp(r)))
    st = p.state()
    assert st["current"]["label"] == "Evening play, changed" and st["current"]["changed"] is True
    p.update(st["current"]["id"])
    assert p.state()["current"]["label"] == "Evening play"
    assert json.loads(json.dumps(book.get(st["current"]["id"])["picture"]["routes"]["dialogue"]["ais"])) == ["lmstudio/c-1", "lmstudio/b-1"]
    p.rename(st["current"]["id"], "  Late   night ")
    assert p.state()["presets"][0]["name"] == "Late night"
    p.delete(st["current"]["id"])
    assert p.state() == {"presets": [], "current": None}


def test_duplicate_names_offer_replace_never_overwrite_silently(tmp_path):
    r, gone, book, p = make(tmp_path)
    a = p.save("Play")["current"]["id"]
    with pytest.raises(tc.Refused) as e:
        p.save("play")
    assert e.value.code == "duplicate" and "already exists" in e.value.words and len(book.list()) == 1
    run(r.t.write_task("dialogue", LMS, "lmstudio/c-1", stamp=stamp(r)))
    p.save("PLAY", replace=True)
    assert len(book.list()) == 1 and book.list()[0]["picture"]["routes"]["dialogue"]["ais"][0] == "lmstudio/c-1"
    b = p.save("Other")["current"]["id"]
    with pytest.raises(tc.Refused):
        p.rename(b, "play")
    p.rename(b, "play", replace=True)
    assert [x["name"] for x in book.list()] == ["play"]
    with pytest.raises(tc.Refused) as e:
        p.save("   ")
    assert e.value.code == "need-name"


def test_a_preset_holds_the_whole_picture_and_nothing_secret(tmp_path):
    r, gone, book, p = make(tmp_path)
    r.block["everything_else"] = {"ais": ["lmstudio/z-1"], "how": "order", "slow_limit_s": None}
    p.save("All")
    raw = json.load(open(tmp_path / "presets.json"))
    assert set(raw) == {"presets", "current"} and set(raw["presets"][0]) == {"id", "name", "saved", "picture", "labels"}
    pic = raw["presets"][0]["picture"]
    assert set(pic) == {"routes", "everything_else", "decisions", "voice"} and pic["routes"]["memory"]["how"] == "turns" and pic["everything_else"]["ais"] == ["lmstudio/z-1"]
    assert pic["decisions"] and pic["voice"]
    text = json.dumps(raw).lower()
    for banned in ("key", "token", "start_models_myself", "secret", "password"):
        assert banned not in text


# ---- applying ----
def test_apply_puts_the_whole_preset_in_together_with_one_save_and_one_undo(tmp_path):
    r, gone, book, p = make(tmp_path)
    r.block["everything_else"] = {"ais": ["lmstudio/z-1"], "how": "order", "slow_limit_s": None}
    pid = p.save("A")["current"]["id"]
    before = json.loads(json.dumps(r.block["routes"]))
    run(r.t.write_many(["dialogue", "memory", "vision"], LMS, "lmstudio/c-1", stamp=stamp(r), use_first=True))
    r.dec.v = {"service": "typesafe", "model": "t"}
    saves = r.saves
    out = run(p.apply(pid, stamp=stamp(r)))
    assert r.saves == saves + 1, "one save: a request can never see half of it"
    assert r.block["routes"] == before and r.dec.v == {"service": "local", "model": "m1"} and out["presets"]["current"]["label"] == "A"
    run(r.t.undo_last(stamp=stamp(r)))
    assert r.block["routes"]["dialogue"]["ais"] == ["lmstudio/c-1", "lmstudio/b-1"] and r.dec.v == {"service": "typesafe", "model": "t"}, "undo of a preset apply puts the earlier picture back"


def test_apply_needs_the_current_stamp(tmp_path):
    r, gone, book, p = make(tmp_path)
    pid = p.save("A")["current"]["id"]
    with pytest.raises(tc.Refused) as e:
        run(p.apply(pid, stamp="old"))
    assert e.value.code == "stale"


@pytest.mark.parametrize("kind,words", [("not-installed", "gemma is not installed on this device."), ("offline", "MSI is offline."), ("key", "Needs your DeepSeek key.")])
def test_a_missing_choice_of_each_kind_is_listed_with_what_stays_in_use(tmp_path, kind, words):
    r, gone, book, p = make(tmp_path)
    pid = p.save("A")["current"]["id"]
    run(r.t.write_task("dialogue", LMS, "lmstudio/c-1", stamp=stamp(r)))
    gone.bad["lmstudio/a-1"] = {"kind": kind, "words": words}
    c = p.check(pid)
    first = next(m for m in c["missing"] if m["task"] == "dialogue" and not m["backup"])
    assert c["complete"] is False and first["kind"] == kind and first["words"] == words and first["stays"] == "c-1" and first["result"] == "Stays on c-1"
    assert {m["task"] for m in c["missing"]} == {"dialogue", "memory"}
    with pytest.raises(tc.Refused) as e:
        run(p.apply(pid, stamp=stamp(r)))
    assert e.value.code == "missing" and len(e.value.extra["missing"]) == 2, "never applied blindly"


def test_apply_the_rest_keeps_those_tasks_as_they_are_drops_missing_backups_and_says_so(tmp_path):
    r, gone, book, p = make(tmp_path)
    pid = p.save("All local")["current"]["id"]
    run(r.t.write_many(["dialogue", "memory"], LMS, "lmstudio/c-1", stamp=stamp(r), use_first=True))
    gone.bad["lmstudio/a-1"] = {"kind": "offline", "words": "MSI is offline."}
    run(p.apply(pid, stamp=stamp(r), rest=True))
    assert r.block["routes"]["dialogue"]["ais"] == ["lmstudio/c-1", "lmstudio/b-1"] and r.block["routes"]["memory"]["ais"] == ["lmstudio/c-1"], "the tasks whose first choice is missing stay as they are"
    assert p.state()["current"]["label"] == "All local, missing some models"
    run(r.t.write_task("vision", LMS, "lmstudio/c-1", stamp=stamp(r)))
    assert p.state()["current"]["label"].endswith("changed")
    r2, gone2, book2, p2 = make(tmp_path / "x" if (tmp_path / "x").mkdir() is None else tmp_path)
    pid2 = p2.save("B")["current"]["id"]
    gone2.bad["lmstudio/b-1"] = {"kind": "key", "words": "Needs your x key."}
    run(p2.apply(pid2, stamp=stamp(r2), rest=True))
    assert r2.block["routes"]["dialogue"]["ais"] == ["lmstudio/a-1"], "a missing backup is left out, the first choice applies"


def test_fix_choices_picks_another_model_for_a_missing_first_choice(tmp_path):
    r, gone, book, p = make(tmp_path)
    pid = p.save("A")["current"]["id"]
    run(r.t.write_task("dialogue", LMS, "lmstudio/c-1", stamp=stamp(r)))
    gone.bad["lmstudio/a-1"] = {"kind": "offline", "words": "MSI is offline."}
    c = p.check(pid, {"dialogue": "lmstudio/c-2", "memory": "lmstudio/c-3"})
    assert c["complete"] is True
    run(p.apply(pid, stamp=stamp(r), replacements={"dialogue": "lmstudio/c-2", "memory": "lmstudio/c-3"}))
    assert r.block["routes"]["dialogue"]["ais"] == ["lmstudio/c-2", "lmstudio/b-1"] and r.block["routes"]["memory"]["how"] == "turns"
    assert p.state()["current"]["partial"] is False


def test_an_offline_or_stopped_model_is_not_a_removed_one(tmp_path):
    r, gone, book, p = make(tmp_path)
    pid = p.save("A")["current"]["id"]
    assert p.check(pid)["complete"] is True, "nothing marked unavailable: a stopped model is simply applied (its row says Off)"


# ---- through the real app ----
@pytest.fixture
def listed(env, monkeypatch):
    """The models the app says it can reach: lmstudio/good-1 to good-3 (the fake engines answer for them)."""
    async def fake():
        return {"data": [{"id": f"lmstudio/good-{i}", "owned_by": "lmstudio"} for i in (1, 2, 3)]}
    monkeypatch.setattr(env.pm, "list_models", fake)
    return env


@pytest.mark.asyncio
@pytest.mark.usefixtures("listed")
class TestEndpoints:
    async def test_save_apply_undo_and_the_stale_line(self, env):
        set_routes(env, {"memory": {"ais": ["lmstudio/good-1", "lmstudio/good-2"]}})
        r = await env.client.post("/config/task-presets/save", json={"name": "Evening"})
        assert r.status_code == 200 and r.json()["current"]["label"] == "Evening"
        dup = await env.client.post("/config/task-presets/save", json={"name": "evening"})
        assert dup.status_code == 400 and dup.json()["code"] == "duplicate"
        s = (await env.client.get("/config/task-choices")).json()["stamp"]
        await env.client.post("/config/task-choices/set", json={"stamp": s, "tasks": ["memory"], "service": "LM Studio", "model": "lmstudio/good-3"})
        assert (await env.client.get("/config/task-presets")).json()["current"]["label"] == "Evening, changed"
        pid = r.json()["current"]["id"]
        chk = (await env.client.post("/config/task-presets/check", json={"id": pid})).json()
        assert chk["complete"] is True and "cost" not in chk
        stale = await env.client.post("/config/task-presets/apply", json={"id": pid, "stamp": "old"})
        assert stale.status_code == 409 and stale.json()["code"] == "stale"
        s = (await env.client.get("/config/task-choices")).json()["stamp"]
        ok = await env.client.post("/config/task-presets/apply", json={"id": pid, "stamp": s})
        assert ok.status_code == 200 and env.pm._routing_settings()["routes"]["memory"]["ais"] == ["lmstudio/good-1", "lmstudio/good-2"] and ok.json()["presets"]["current"]["label"] == "Evening"
        un = await env.client.post("/config/task-choices/undo", json={"stamp": ok.json()["stamp"]})
        assert un.status_code == 200 and env.pm._routing_settings()["routes"]["memory"]["ais"][0] == "lmstudio/good-3"

    async def test_a_missing_model_is_found_from_the_real_state(self, env):
        set_routes(env, {"memory": {"ais": ["lmstudio/good-1"]}, "meta": {"ais": ["local/not-installed-here", "lmstudio/good-2"]}})
        pid = (await env.client.post("/config/task-presets/save", json={"name": "X"})).json()["current"]["id"]
        set_routes(env, {"memory": {"ais": ["lmstudio/good-2"]}})
        c = (await env.client.post("/config/task-presets/check", json={"id": pid})).json()
        assert [m["kind"] for m in c["missing"]] == ["not-installed"] and c["missing"][0]["task"] == "meta"

    @pytest.mark.parametrize("by_hand", [True, False])
    async def test_applying_never_starts_a_model_with_the_switch_on_or_off(self, env, by_hand, monkeypatch):
        started = []

        async def no_start(*a, **k):
            started.append(a)
            raise AssertionError("a preset apply must not start anything")
        monkeypatch.setattr(env.pm.local_svc, "start", no_start)
        cfg = env.pm._load_config()
        cfg["start_models_myself"] = by_hand
        env.pm._save_config(cfg)
        set_routes(env, {"memory": {"ais": ["lmstudio/good-1"]}})
        pid = (await env.client.post("/config/task-presets/save", json={"name": "S"})).json()["current"]["id"]
        set_routes(env, {"memory": {"ais": ["lmstudio/good-2"]}})
        s = (await env.client.get("/config/task-choices")).json()["stamp"]
        r = await env.client.post("/config/task-presets/apply", json={"id": pid, "stamp": s})
        assert r.status_code == 200 and started == []
        assert env.pm._load_config().get("start_models_myself") == by_hand, "the switch is never saved in or changed by a preset"
        assert "start_models_myself" not in open(env.pm._TASK_PRESETS_FILE if False else env.pm._preset_book.path, encoding="utf-8").read()
