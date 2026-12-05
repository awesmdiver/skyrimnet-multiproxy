"""Quick Switch, part 1: the shared "what answers each task" setting (task_choices.py), its version stamp, its undo, the Everything else route, the reserved model name
`multiproxy`, and a request that keeps the route it started with. Fake engines and a scratch settings folder only."""
import asyncio
import json

import pytest

import routing
import task_choices as tc
from tests.test_routing import env, chat, rows, set_routes, FakeAIs  # noqa: F401  (the fixture and helpers the routing tests already use)

LMS = "LM Studio"


class Port:
    """A stand-in for the Decisions or Voice setting: a value, written the way the real one is (through set / restore)."""

    def __init__(self, service, model):
        self.v = {"service": service, "model": model}
        self.fail = False

    def get(self):
        row = {"ai": self.v["service"], "service": self.v["service"], "model": self.v["model"], "payment": "unknown", "paymentWords": "Cost unknown", "state": "running"}
        return {"first": row, "backups": [], "how": "order"}

    def snapshot(self):
        return dict(self.v)

    def restore(self, snap):
        self.v = dict(snap)

    def set(self, service, model):
        if self.fail:
            raise tc.Refused("bad-choice", "No.")
        self.v = {"service": service, "model": model}


PAY = {"lmstudio/paid-1": "balance", "lmstudio/paid-2": "balance", "lmstudio/mystery-1": "unknown", "lmstudio/sub-1": "subscription"}


class Rig:
    def __init__(self, tmp_path, routes=None, table=None, groups=()):
        self.block = routing.clean_settings({"routes": routes or {}})
        self.table = table if table is not None else {"dialogue": {"models": ["gpt-x"], "providers": ["myprov"]}, "memory": {"models": [], "providers": []}, "vision": {}}
        self.dec, self.voice = Port("local", "m1"), Port("Voice", "higgs")
        self.seen = tc.SeenBook()
        self.groups = list(groups)
        self.t = tc.TaskChoices(tc.Ports(
            load_block=lambda: json.loads(json.dumps(self.block)), save_block=self._save, table=lambda: self.table,
            name_of=lambda a: (a.split("/")[-1], LMS if a.startswith("lmstudio/") else "Other"), classify=lambda a: (routing.CLASS_FREE, "local"),
            payment_of=lambda a: PAY.get(a, "free"), state_of=lambda a: "running", groups=lambda: self.groups, decisions=self.dec, voice=self.voice,
            undo_path=str(tmp_path / "undo.json"), seen=self.seen))
        self.saves = 0

    def _save(self, block):
        self.saves += 1
        self.block = routing.clean_settings(block)

    def row(self, key, read=None):
        return next(t for t in (read or self.t.read())["tasks"] if t["key"] == key)


def run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


# ---- reading --------------------------------------------------------------------------------------------------------------------------------------------

def test_read_gives_every_shape_with_a_stamp(tmp_path):
    r = Rig(tmp_path, routes={"dialogue": {"ais": ["lmstudio/a-1", "lmstudio/b-1"], "how": "order"}, "memory": {"ais": ["lmstudio/a-1", "lmstudio/b-1"], "how": "turns"},
                              "vision": {"ais": ["lmstudio/a-1"], "how": "fastest"}})
    r.block["everything_else"] = {"ais": ["lmstudio/z-1"], "how": "order", "slow_limit_s": None}
    r.table["newjob"] = {"models": [], "providers": []}
    r.table["unrouted"] = {"models": ["x"], "providers": ["p"]}
    out = r.t.read()
    assert out["stamp"] and out["reservedModel"] == "multiproxy"
    d = r.row("dialogue", out)
    assert d["first"]["model"] == "a-1" and d["first"]["service"] == LMS and [b["model"] for b in d["backups"]] == ["b-1"] and d["howWords"] == "Primary, then backups" and d["state"] == "running"
    assert r.row("memory", out)["howWords"] == "Takes turns" and r.row("vision", out)["howWords"] == "Chooses fastest"
    assert r.row("newjob", out)["label"] == "newjob" and r.row("newjob", out)["state"] == "no-route"          # no file names it: listed by its own key
    assert not any(t["label"] == "New task" or "newTask" in t for t in out["tasks"])
    assert r.row("unrouted", out)["hasRoute"] is False and r.row("unrouted", out)["stateWords"] == "No route yet"
    assert out["decisions"]["first"]["model"] == "m1" and out["voice"]["first"]["model"] == "higgs"
    assert out["everythingElse"]["first"]["model"] == "z-1" and out["everythingElse"]["label"] == "Everything else"
    assert "decisions" not in [t["key"] for t in out["tasks"]], "Decisions is its own row, never in the task list"


def test_payment_is_in_the_row_in_plain_words(tmp_path):
    r = Rig(tmp_path, routes={"dialogue": {"ais": ["lmstudio/paid-1"]}, "memory": {"ais": ["lmstudio/mystery-1"]}, "vision": {"ais": ["lmstudio/sub-1"]}})
    out = r.t.read()
    assert r.row("dialogue", out)["paymentWords"] == "" and r.row("dialogue", out)["payment"] == "balance" and r.row("memory", out)["paymentWords"] == "Cost unknown"
    assert r.row("vision", out)["paymentWords"] == "Included in your subscription"


def test_card_states_come_from_what_each_task_has_really_sent(tmp_path):
    r = Rig(tmp_path, routes={"memory": {"ais": ["lmstudio/a-1"]}, "vision": {"ais": ["lmstudio/a-1"]}})
    r.table["dialogue"] = {"models": ["gpt-x"], "providers": ["myprov"]}
    out = r.t.read()
    assert r.row("dialogue", out)["card"] == "not-seen" and r.row("dialogue", out)["cardWords"] == "Not seen yet"
    tc.SeenBook.note(r.seen, ["dialogue"], "gpt-x")                  # no route, another name: SkyrimNet's own choice
    tc.SeenBook.note(r.seen, ["memory"], "multiproxy")               # managed here
    tc.SeenBook.note(r.seen, ["vision"], "some-model")               # a hand-set route, another name
    out = r.t.read()
    d, m, v = r.row("dialogue", out), r.row("memory", out), r.row("vision", out)
    assert d["card"] == "skyrimnet" and d["skyrimnetUsing"] == {"model": "gpt-x", "service": "myprov"} and d["button"] == "Let MultiProxy manage" and d["stateWords"] == "Let MultiProxy manage"
    assert m["card"] == "managed" and m["cardWords"] == "Managed here" and m["button"] == ""
    assert v["card"] == "routed-name" and v["cardWords"] == "Routed here · SkyrimNet sends some-model" and v["hint"] == "SkyrimNet sends some-model. Set it to multiproxy/" + v["key"] + " so this is clear." and v["quickName"] == "multiproxy/" + v["key"]
    tc.SeenBook.note(r.seen, ["dialogue"], "multiproxy")             # the person changed SkyrimNet: the row turns into a managed row on the next request
    assert r.row("dialogue")["card"] == "managed"


def test_the_provider_that_cannot_be_read_is_a_dash_for_the_row(tmp_path):
    r = Rig(tmp_path, table={"dialogue": {"models": ["gpt-x"], "providers": [None]}})
    tc.SeenBook.note(r.seen, ["dialogue"], "gpt-x")
    assert r.row("dialogue")["skyrimnetUsing"] == {"model": "gpt-x", "service": None}


def test_the_seen_names_survive_a_restart_and_keep_no_prompt(tmp_path):
    p = str(tmp_path / "seen.json")
    a = tc.SeenBook(p)
    a.note(["dialogue", "combat"], "multiproxy")
    b = tc.SeenBook(p)
    assert b.get("combat")["model"] == "multiproxy" and set(json.load(open(p))["dialogue"]) == {"model", "at"}


# ---- writing --------------------------------------------------------------------------------------------------------------------------------------------

def test_write_task_changes_the_first_choice_only_and_keeps_backups_and_mode(tmp_path):
    r = Rig(tmp_path, routes={"memory": {"ais": ["lmstudio/a-1", "lmstudio/b-1"], "how": "order", "slow_limit_s": 7}})
    out = run(r.t.write_task("memory", LMS, "lmstudio/c-1", stamp=r.t.read()["stamp"]))
    assert r.block["routes"]["memory"] == {"ais": ["lmstudio/c-1", "lmstudio/b-1"], "how": "order", "slow_limit_s": 7.0}
    assert r.row("memory", out)["first"]["model"] == "c-1"


def test_a_new_first_choice_that_was_a_backup_is_not_listed_twice(tmp_path):
    r = Rig(tmp_path, routes={"memory": {"ais": ["lmstudio/a-1", "lmstudio/b-1", "lmstudio/c-1"]}})
    run(r.t.write_task("memory", LMS, "lmstudio/c-1", stamp=r.t.read()["stamp"]))
    assert r.block["routes"]["memory"]["ais"] == ["lmstudio/c-1", "lmstudio/b-1"]


def test_a_task_with_no_route_gets_one_by_order_and_nothing_else_changes(tmp_path):
    r = Rig(tmp_path)
    run(r.t.write_task("dialogue", LMS, "lmstudio/c-1", stamp=r.t.read()["stamp"]))
    assert r.block["routes"] == {"dialogue": {"ais": ["lmstudio/c-1"], "how": "order", "slow_limit_s": None}}


@pytest.mark.parametrize("how", ["turns", "fastest"])
def test_take_turns_and_fastest_are_refused_unless_asked_use_this_first(tmp_path, how):
    r = Rig(tmp_path, routes={"memory": {"ais": ["lmstudio/a-1", "lmstudio/b-1"], "how": how}})
    with pytest.raises(tc.Refused) as e:
        run(r.t.write_task("memory", LMS, "lmstudio/c-1", stamp=r.t.read()["stamp"]))
    assert e.value.code == "needs-use-first" and e.value.words == f"Multiple models active · Memory {how == 'turns' and 'takes turns' or 'chooses fastest'}. Press **Change** on it to edit its models or how it chooses." and "Change the first model" not in e.value.words and r.saves == 0
    run(r.t.write_task("memory", LMS, "lmstudio/c-1", stamp=r.t.read()["stamp"], use_first=True))
    assert r.block["routes"]["memory"]["ais"] == ["lmstudio/c-1", "lmstudio/b-1"] and r.block["routes"]["memory"]["how"] == how, "the mode is never reset"


def test_a_model_already_in_the_list_goes_first_and_the_others_stay_in_order_as_backups(tmp_path):
    r = Rig(tmp_path, routes={"memory": {"ais": ["lmstudio/a-1", "lmstudio/b-1", "lmstudio/c-1"], "how": "turns", "slow_limit_s": 4}})
    run(r.t.write_task("memory", LMS, "lmstudio/c-1", stamp=r.t.read()["stamp"], use_first=True))
    assert r.block["routes"]["memory"] == {"ais": ["lmstudio/c-1", "lmstudio/a-1", "lmstudio/b-1"], "how": "turns", "slow_limit_s": 4.0}
    r2 = Rig(tmp_path / "x" if (tmp_path / "x").mkdir() is None else tmp_path, routes={"memory": {"ais": ["lmstudio/a-1", "lmstudio/b-1"], "how": "fastest"}})
    run(r2.t.write_task("memory", LMS, "lmstudio/b-1", stamp=r2.t.read()["stamp"], use_first=True))
    assert r2.block["routes"]["memory"]["ais"] == ["lmstudio/b-1", "lmstudio/a-1"] and r2.block["routes"]["memory"]["how"] == "fastest", "a swap keeps the old first as the backup"


def test_a_stale_stamp_is_refused_with_a_plain_reason(tmp_path):
    r = Rig(tmp_path)
    old = r.t.read()["stamp"]
    run(r.t.write_task("dialogue", LMS, "lmstudio/a-1", stamp=old))
    with pytest.raises(tc.Refused) as e:
        run(r.t.write_task("memory", LMS, "lmstudio/b-1", stamp=old))
    assert e.value.code == "stale" and "list updated" in e.value.words and "memory" not in r.block["routes"]
    with pytest.raises(tc.Refused):
        run(r.t.write_task("memory", LMS, "lmstudio/b-1", stamp=None))


def test_a_model_from_another_service_or_a_job_name_is_refused(tmp_path):
    r = Rig(tmp_path)
    for model, service in (("lmstudio/a-1", "Claude"), ("job/memory", None), ("multiproxy", None), ("", None), ("a, b", None)):
        with pytest.raises(tc.Refused) as e:
            run(r.t.write_task("dialogue", service, model, stamp=r.t.read()["stamp"]))
        assert e.value.code == "bad-choice"
    with pytest.raises(tc.Refused) as e:
        run(r.t.write_task("not_a_task", LMS, "lmstudio/a-1", stamp=r.t.read()["stamp"]))
    assert e.value.code == "unknown-task"


def test_write_many_is_all_or_nothing(tmp_path):
    r = Rig(tmp_path, routes={"memory": {"ais": ["lmstudio/a-1", "lmstudio/b-1"], "how": "turns"}})
    with pytest.raises(tc.Refused):                                  # memory takes turns: the whole change is refused, dialogue is not written either
        run(r.t.write_many(["dialogue", "memory"], LMS, "lmstudio/c-1", stamp=r.t.read()["stamp"]))
    assert "dialogue" not in r.block["routes"] and r.saves == 0
    run(r.t.write_many(["dialogue", "vision"], LMS, "lmstudio/c-1", stamp=r.t.read()["stamp"]))
    assert r.block["routes"]["dialogue"]["ais"] == r.block["routes"]["vision"]["ais"] == ["lmstudio/c-1"]


def test_tasks_that_cannot_be_told_apart_are_written_together(tmp_path):
    r = Rig(tmp_path, groups=[["dialogue", "combat"]])
    r.table["combat"] = {}
    out = run(r.t.write_task("dialogue", LMS, "lmstudio/c-1", stamp=r.t.read()["stamp"]))
    assert r.block["routes"]["combat"]["ais"] == ["lmstudio/c-1"] == r.block["routes"]["dialogue"]["ais"] and r.row("combat", out)["first"]["model"] == "c-1"


def test_everything_else_is_written_like_a_task_and_decisions_and_voice_use_their_own_setting(tmp_path):
    r = Rig(tmp_path)
    run(r.t.write_task("everything_else", LMS, "lmstudio/z-1", stamp=r.t.read()["stamp"]))
    assert r.block["everything_else"]["ais"] == ["lmstudio/z-1"] and r.block["routes"] == {}
    run(r.t.write_task("decisions", "typesafe", "t1", stamp=r.t.read()["stamp"]))
    run(r.t.write_task("voice", "this", "breeze", stamp=r.t.read()["stamp"]))
    assert r.dec.v == {"service": "typesafe", "model": "t1"} and r.voice.v == {"service": "this", "model": "breeze"} and "decisions" not in r.block["routes"]


def test_a_failing_decisions_write_leaves_everything_as_it_was(tmp_path):
    r = Rig(tmp_path)
    r.dec.fail = True
    with pytest.raises(tc.Refused):
        run(r.t.write_many(["dialogue", "decisions"], LMS, "lmstudio/c-1", stamp=r.t.read()["stamp"]))
    assert r.block["routes"] == {} and r.dec.v == {"service": "local", "model": "m1"}


# ---- undo -----------------------------------------------------------------------------------------------------------------------------------------------

def test_undo_restores_each_kind_of_change(tmp_path):
    r = Rig(tmp_path, routes={"memory": {"ais": ["lmstudio/a-1", "lmstudio/b-1"], "how": "fastest", "slow_limit_s": 5}})
    start = json.loads(json.dumps(r.block["routes"]))
    assert r.t.read()["undo"]["available"] is False
    run(r.t.write_task("memory", LMS, "lmstudio/c-1", stamp=r.t.read()["stamp"], use_first=True))
    run(r.t.undo_last(stamp=r.t.read()["stamp"]))
    assert r.block["routes"] == start, "first choice, backups and mode are back"
    run(r.t.write_many(["dialogue", "vision"], LMS, "lmstudio/c-1", stamp=r.t.read()["stamp"]))
    run(r.t.undo_last(stamp=r.t.read()["stamp"]))
    assert r.block["routes"] == start
    run(r.t.write_task("everything_else", LMS, "lmstudio/z-1", stamp=r.t.read()["stamp"]))
    run(r.t.undo_last(stamp=r.t.read()["stamp"]))
    assert r.block["everything_else"] is None
    run(r.t.write_many(["decisions", "voice"], "x", "y", stamp=r.t.read()["stamp"]))
    assert r.dec.v["model"] == "y"
    out = run(r.t.undo_last(stamp=r.t.read()["stamp"]))
    assert r.dec.v == {"service": "local", "model": "m1"} and r.voice.v == {"service": "Voice", "model": "higgs"} and out["undo"]["available"] is False
    assert out["undone"] and out["undo"]["note"] == "Undo puts your choices back. It does not take back answers already delivered or any charges."


def test_undo_with_nothing_to_undo_or_a_stale_stamp_is_refused(tmp_path):
    r = Rig(tmp_path)
    with pytest.raises(tc.Refused) as e:
        run(r.t.undo_last(stamp=r.t.read()["stamp"]))
    assert e.value.code == "nothing-to-undo"
    run(r.t.write_task("dialogue", LMS, "lmstudio/a-1", stamp=r.t.read()["stamp"]))
    with pytest.raises(tc.Refused) as e:
        run(r.t.undo_last(stamp="old"))
    assert e.value.code == "stale"


def test_only_the_last_twenty_changes_are_kept_and_no_key_is_in_the_log(tmp_path):
    r = Rig(tmp_path)
    for i in range(25):
        run(r.t.write_task("dialogue", LMS, f"lmstudio/m-{i}", stamp=r.t.read()["stamp"]))
    log = json.load(open(tmp_path / "undo.json"))
    assert len(log) == 20 and set(log[0]) == {"at", "what", "before"} and "key" not in json.dumps(log).lower().replace("keys", "")


# ---- the four (six) request cases, against the real request code ------------------------------------------------------------------------------------------------

IMAGE = {"role": "user", "content": [{"type": "text", "text": "what is this"}, {"type": "image_url", "image_url": {"url": "data:image/png;base64,iVBORw0KGgo="}}]}


def vision(model):
    return {"model": model, "stream": False, "messages": [IMAGE]}


def plain(model):
    return {"model": model, "stream": False, "messages": [{"role": "user", "content": "hello"}]}


CLEAR = "Model needed · Choose a model for this task in Quick Switch ("


@pytest.mark.asyncio
class TestTheCases:
    async def post(self, env, body):
        return await env.client.post("/v1/chat/completions", json=body)

    async def test_a_multiproxy_request_of_a_task_with_a_route_is_answered_by_that_route(self, env):
        set_routes(env, {"vision": {"ais": ["lmstudio/good-1"]}}, everything_else={"ais": ["lmstudio/good-9"]})
        r = await self.post(env, vision("multiproxy"))
        assert r.status_code == 200 and env.ais.calls == ["good-1"], "its own route wins over Everything else"

    async def test_b_multiproxy_with_no_route_goes_to_everything_else_or_fails_clearly_and_never_guesses(self, env):
        set_routes(env, {"memory": {"ais": ["lmstudio/good-1"]}})          # Quick Switch is set up (without it the name is answered the Classic way)
        r = await self.post(env, vision("multiproxy"))
        assert r.status_code == 404 and CLEAR in r.text and env.ais.calls == []
        set_routes(env, {}, everything_else={"ais": ["lmstudio/good-9"]})
        r = await self.post(env, vision("MultiProxy"))
        assert r.status_code == 200 and env.ais.calls == ["good-9"], "the name is read in any case"
        assert rows(env)[-1]["job"] and rows(env)[-1]["model"] == "good-9"

    async def test_c_multiproxy_with_a_task_nobody_recognises_goes_to_everything_else_or_fails_clearly(self, env):
        set_routes(env, {"memory": {"ais": ["lmstudio/good-1"]}})
        r = await self.post(env, plain("multiproxy"))
        assert r.status_code == 404 and CLEAR in r.text and env.ais.calls == []
        set_routes(env, {}, everything_else={"ais": ["lmstudio/good-9"]})
        r = await self.post(env, plain("multiproxy"))
        assert r.status_code == 200 and env.ais.calls == ["good-9"]

    async def test_d_another_name_with_no_route_is_answered_by_that_name_as_before(self, env):
        set_routes(env, {}, everything_else={"ais": ["lmstudio/good-9"]})
        r = await self.post(env, vision("lmstudio/good-2"))
        assert r.status_code == 200 and env.ais.calls == ["good-2"], "Everything else never touches a request that carries another name"
        env.ais.calls.clear()
        r = await self.post(env, plain("lmstudio/good-3"))
        assert r.status_code == 200 and env.ais.calls == ["good-3"]

    async def test_e_another_name_with_a_hand_set_route_is_still_routed(self, env):
        set_routes(env, {"vision": {"ais": ["lmstudio/good-1"]}})
        r = await self.post(env, vision("lmstudio/good-2"))
        assert r.status_code == 200 and env.ais.calls == ["good-1"], "nothing breaks for a player who set routes before"

    async def test_f_an_explicit_job_name_is_answered_by_its_route_and_says_so_when_it_has_none(self, env):
        set_routes(env, {"memory": {"ais": ["lmstudio/good-1"]}}, everything_else={"ais": ["lmstudio/good-9"]})
        r = await self.post(env, plain("job/memory"))
        assert r.status_code == 200 and env.ais.calls == ["good-1"]
        r = await self.post(env, plain("job/meta"))
        assert r.status_code == 404 and "Meta has no route yet" in r.text or "no route yet" in r.text, "Everything else is for the reserved name only"

    async def test_nothing_set_behaves_exactly_as_before_on_upgrade(self, env):
        r = await self.post(env, plain("lmstudio/good-1"))
        assert r.status_code == 200 and env.ais.calls == ["good-1"]
        assert env.pm._routing_settings()["everything_else"] is None

    async def test_the_name_each_task_sends_is_noted(self, env, tmp_path):
        tc.SEEN.attach(str(tmp_path / "seen.json"))
        await self.post(env, vision("lmstudio/good-2"))
        assert tc.SEEN.get("vision")["model"] == "lmstudio/good-2"
        await self.post(env, vision("multiproxy"))
        assert tc.SEEN.get("vision")["model"] == "multiproxy"

    async def test_a_request_keeps_the_route_it_started_with_while_a_change_is_made(self, env):
        set_routes(env, {"vision": {"ais": ["lmstudio/slow-1", "lmstudio/good-1"]}})
        first = asyncio.create_task(self.post(env, vision("multiproxy")))
        for _ in range(100):
            if env.ais.calls:
                break
            await asyncio.sleep(0.02)
        assert env.ais.calls == ["slow-1"]
        read = (await env.client.get("/config/task-choices")).json()
        change = await env.client.post("/config/task-choices/set", json={"stamp": read["stamp"], "tasks": ["vision"], "service": LMS, "model": "lmstudio/good-2"})
        assert change.status_code == 200 and env.pm._routing_settings()["routes"]["vision"]["ais"][0] == "lmstudio/good-2"
        done = await first
        assert done.status_code == 200 and "answer from slow-1" in done.text and env.ais.calls == ["slow-1"], "the running request finished on the model it started with"
        env.ais.calls.clear()
        await self.post(env, vision("multiproxy"))
        assert env.ais.calls == ["good-2"], "a new request uses the new setup"


@pytest.mark.asyncio
class TestTheEndpoints:
    async def test_read_set_stale_and_undo_through_the_real_app(self, env):
        r = (await env.client.get("/config/task-choices")).json()
        assert r["stamp"] and r["decisions"]["first"] and r["voice"] and "everythingElse" in r
        ok = await env.client.post("/config/task-choices/set", json={"stamp": r["stamp"], "tasks": ["everything_else"], "service": LMS, "model": "lmstudio/good-1"})
        assert ok.status_code == 200 and env.pm._routing_settings()["everything_else"]["ais"] == ["lmstudio/good-1"]
        stale = await env.client.post("/config/task-choices/set", json={"stamp": r["stamp"], "tasks": ["everything_else"], "service": LMS, "model": "lmstudio/good-2"})
        assert stale.status_code == 409 and stale.json()["code"] == "stale"
        undone = await env.client.post("/config/task-choices/undo", json={"stamp": ok.json()["stamp"]})
        assert undone.status_code == 200 and env.pm._routing_settings()["everything_else"] is None

    async def test_the_routing_page_saving_its_settings_does_not_wipe_everything_else(self, env):
        set_routes(env, {}, everything_else={"ais": ["lmstudio/good-9"]})
        page = (await env.client.get("/config/routing")).json()["settings"]
        assert page["everything_else"]["ais"] == ["lmstudio/good-9"]
        old_page = {k: v for k, v in page.items() if k != "everything_else"}
        await env.client.post("/config/routing", json=old_page)
        assert env.pm._routing_settings()["everything_else"]["ais"] == ["lmstudio/good-9"]


def test_decisions_first_choice_helpers_use_the_saved_settings_shape():
    import decision_wiring as dw
    s = {"decision_order": ["local", "typesafe", "nano"], "decision_models": {"nano": "x/y"}, "model": dw.de.DEFAULT_MODEL, "answer_first": "local"}
    assert dw.first_choice(s)["service"] == "local" and dw.first_choice(s)["model"] == dw.de.DEFAULT_MODEL
    new = dw.with_first_choice(s, "typesafe", "")
    assert new["decision_order"][0] == "typesafe" and new["decision_models"] == {"nano": "x/y"} and s["decision_order"][0] == "local", "the other steps and the input stay as they were"
    with pytest.raises(ValueError):
        dw.with_first_choice(s, "nonsense", "")
    with pytest.raises(ValueError):
        dw.with_first_choice(s, "local", "not-a-model")


# ---- set-up gives Everything else its first model when it has none (follow-up, 2026-11-22) ----

def test_set_up_sets_everything_else_when_none_is_set_and_undo_takes_it_back(tmp_path):
    r = Rig(tmp_path)
    line = run(r.t.default_everything_else("lmstudio/gemma-1"))
    assert line == "Everything else now uses LM Studio, gemma-1. Change it any time in Quick Switch."
    assert r.block["everything_else"]["ais"] == ["lmstudio/gemma-1"]
    assert r.t.read()["undo"]["available"] is True
    run(r.t.undo_last(stamp=r.t.read()["stamp"]))
    assert not r.block.get("everything_else")


def test_set_up_never_overwrites_an_everything_else_the_person_set(tmp_path):
    r = Rig(tmp_path)
    run(r.t.write_many([tc.EVERYTHING_ELSE], None, "lmstudio/mine-1", stamp=r.t.read()["stamp"]))
    saves = r.saves
    assert run(r.t.default_everything_else("lmstudio/gemma-1")) == ""
    assert r.block["everything_else"]["ais"] == ["lmstudio/mine-1"] and r.saves == saves


def test_set_up_with_no_ai_changes_nothing(tmp_path):
    r = Rig(tmp_path)
    assert run(r.t.default_everything_else("")) == ""
    assert not r.block.get("everything_else") and r.saves == 0
