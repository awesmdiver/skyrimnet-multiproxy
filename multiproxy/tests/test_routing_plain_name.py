"""A task's setup is never silently skipped: plain `multiproxy` requests that could be Dialogue or Combat (SkyrimNet's numbers match neither, or SkyrimNet isn't linked), many at
once. What answers, where it is counted, what Routing shows, and the one line that says what to do, which goes when the task's own name arrives."""
import asyncio
import json
import shutil
import subprocess

import pytest

import quick_switch_ui
import routing
import routing_map_ui
import routing_store
import steps_ui
from tests.test_routing import env, set_routes  # noqa: F401

PERSONA = "You are Aerina, a Female Nord in Skyrim. You are speaking to the player."
D, C, E = "lmstudio/good-d", "lmstudio/good-c", "lmstudio/good-e"
FOLLOWERS = "Shared Dialogue model · SkyrimNet also uses Dialogue's model for Memory."


def _row(max_tokens, models=("multiproxy",)):
    return {"max_tokens": max_tokens, "temperature": 1.0, "timeout": None, "models": list(models), "providers": [None] * len(models)}


# SkyrimNet's file tells the two apart by their numbers; what it really sends (3000) matches neither.
DIFFER = {"dialogue": _row(4096), "combat": _row(2000), "memory": _row(4000, ())}


@pytest.fixture
def plain(env, monkeypatch):
    pm = env.pm
    written = []
    monkeypatch.setattr(pm.routing_log, "write", lambda db, **kw: written.append(kw))
    monkeypatch.setattr(pm, "ENABLE_SPEED_TRACKING", True)
    monkeypatch.setattr(pm, "_skyrimnet_job_table", lambda: env.table)
    env.table, env.written = DIFFER, written
    pm._unsure.attach(None)
    pm._named_seen.clear()
    pm._seen_how.clear()
    pm.task_choices.SEEN.attach(None)
    pm.task_choices.SEEN._by.clear()
    yield env
    pm._unsure.attach(None)
    pm._named_seen.clear()
    pm.task_choices.SEEN._by.clear()


async def ask(env, model="multiproxy", max_tokens=3000, times=12):
    env.ais.calls.clear()
    env.written.clear()
    body = {"model": model, "stream": True, "max_tokens": max_tokens, "temperature": 1.0,
            "messages": [{"role": "system", "content": PERSONA}] + [{"role": "user", "content": "line %d" % i} for i in range(12)]}
    got = await asyncio.gather(*[env.client.post("/v1/chat/completions", json=body) for _ in range(times)])
    assert len(env.written) == len([r for r in got if r.status_code == 200]) and len(env.ais.calls) == len(env.written)
    return {r.status_code for r in got}, set(env.ais.calls), {w["task"] for w in env.written}


def entries(env):
    return [e["keys"] for e in env.pm._routing_task_entries() if set(e["keys"]) & {"dialogue", "combat"}]


def note(env, key):
    return env.pm._plain_name_note(key)


def route(ai):
    return {"ais": [ai], "how": "order"}


@pytest.mark.asyncio
@pytest.mark.parametrize("table", [DIFFER, {}], ids=["numbers match neither", "SkyrimNet not linked"])
@pytest.mark.parametrize("routes, answers", [({"dialogue": route(D)}, D), ({"combat": route(C)}, C), ({"dialogue": route(D), "combat": route(D)}, D), ({}, E)],
                         ids=["only Dialogue", "only Combat", "both the same", "neither"])
@pytest.mark.parametrize("locked", [True, False], ids=["Routing", "Quick Switch"])
async def test_one_entry_whose_setup_answers_and_counts(plain, table, routes, answers, locked):
    plain.table = table
    set_routes(plain, routes, everything_else=route(E), set_in_routing=list(routes) if locked else [])
    status, asked, counted = await ask(plain)
    assert status == {200} and asked == {answers.split("/")[1]}, "the very first request already counts"
    assert entries(plain) == [["dialogue", "combat"]]
    owner = "everything_else" if answers == E else next(k for k in ("dialogue", "combat") if k in routes)
    assert counted == {owner}
    n = note(plain, "dialogue")
    assert n["name"] == "multiproxy/dialogue" and n["text"] == "Tasks share a name · MultiProxy can't tell this task apart from Combat."
    assert n["enter"] == "Set model in SkyrimNet · In SkyrimNet, open **AI > Models** and enter this as its model:"
    assert not any("Until then" in a for a in n["after"]) and note(plain, "combat")["name"] == "multiproxy/combat"
    if table:          # a request that matches one of the two numbers is answered by the same entry
        _, again, where = await ask(plain, max_tokens=2000, times=3)
        assert again == asked and where <= {"dialogue", "combat", "everything_else"} and (where == {"everything_else"}) == (owner == "everything_else")


@pytest.mark.asyncio
@pytest.mark.parametrize("everything_else", [True, False])
async def test_different_setups_stay_two_entries_and_the_page_says_who_answers(plain, everything_else):
    set_routes(plain, {"dialogue": route(D), "combat": route(C)}, **({"everything_else": route(E)} if everything_else else {}))
    status, asked, counted = await ask(plain)
    assert (status, asked, counted) == (({200}, {"good-e"}, {"everything_else"}) if everything_else else ({404}, set(), set())), "no task is guessed"
    assert entries(plain) == [["dialogue"], ["combat"]]
    last = ("Using fallback route · Until then, tasks MultiProxy can't tell apart use Everything else." if everything_else
            else "Tasks won't get replies · Until then, tasks MultiProxy can't tell apart won't get a reply.")
    assert note(plain, "combat")["after"] == [last]
    assert note(plain, "dialogue")["after"] == [last, FOLLOWERS], "both lines show on Dialogue, each on its own"
    assert (await ask(plain, max_tokens=2000, times=3))[1:] == ({"good-c"}, {"combat"}), "one that can be told apart still goes to its own"


@pytest.mark.asyncio
async def test_one_entry_from_the_numbers_with_two_saved_setups_says_whose_is_used(plain):
    plain.table = {"dialogue": _row(4096), "combat": _row(4096)}
    set_routes(plain, {"dialogue": route(D), "combat": route(C)})
    assert (await ask(plain, max_tokens=4096))[1:] == ({"good-d"}, {"dialogue"})
    assert entries(plain) == [["dialogue", "combat"]]
    assert note(plain, "combat")["after"] == ["Using another task's setup · Until then, tasks MultiProxy can't tell apart use the setup for Dialogue."]


@pytest.mark.asyncio
async def test_the_line_goes_when_the_own_name_arrives_and_nothing_moves(plain):
    set_routes(plain, {"dialogue": route(D)}, set_in_routing=["dialogue"], everything_else=route(E),
               task_settings={"dialogue": {"lmstudio": {"temperature": 0.3}}})
    await ask(plain)
    assert note(plain, "dialogue") and note(plain, "combat")
    assert (await ask(plain, "multiproxy/combat"))[1:] == ({"good-d"}, {"combat"}), "Combat, told apart, still goes where it went"
    assert note(plain, "dialogue") is None and note(plain, "combat") is None
    assert entries(plain) == [["dialogue"], ["combat"]]
    block = plain.pm._routing_settings()
    assert block["routes"]["combat"] == block["routes"]["dialogue"] and "combat" in block["set_in_routing"]
    assert block["task_settings"]["combat"] == block["task_settings"]["dialogue"]


@pytest.mark.asyncio
async def test_the_followers_are_named_only_for_dialogue_and_only_when_there_are_some(plain):
    set_routes(plain, {"dialogue": route(D)})
    await ask(plain)
    assert note(plain, "dialogue")["after"] == [FOLLOWERS]
    assert note(plain, "combat")["after"] == []
    plain.table = {**DIFFER, "memory": _row(4000)}
    assert note(plain, "dialogue")["after"] == []


@pytest.mark.asyncio
async def test_both_pages_get_the_line(plain):
    set_routes(plain, {"dialogue": route(D)})
    await ask(plain)
    live = (await plain.client.get("/config/routing/live")).json()
    entry = next(t for t in live["tasks"] if "combat" in t["keys"])
    assert entry["labels"] == ["Dialogue", "Combat"] and set(entry["plainNames"]) == {"dialogue", "combat"}
    rows = {t["key"]: t for t in (await plain.client.get("/config/task-choices")).json()["tasks"]}
    assert rows["combat"]["plainName"]["name"] == "multiproxy/combat" and rows["memory"]["plainName"] is None


def test_what_was_seen_survives_a_restart(tmp_path):
    path = str(tmp_path / "unsure.json")
    routing.UnsureBook(path).note(("dialogue", "combat"))
    again = routing.UnsureBook(path)
    assert again.sets() == [frozenset(("dialogue", "combat"))]
    again.forget("combat")
    assert routing.UnsureBook(path).sets() == []


def test_only_dialogue_and_combat_are_ever_joined():
    block = routing.clean_settings({})
    assert routing_store.with_unsure([], [frozenset(("memory", "meta"))], block) == []
    pair = [frozenset(("dialogue", "combat"))]
    assert routing_store.with_unsure([], pair, block) == [["dialogue", "combat"]]
    assert routing_store.with_unsure([], pair, block, {"combat"}) == []


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_the_line_as_each_page_draws_it(tmp_path):
    n = {"text": "Words <here>.", "enter": "Open **AI > Models**:", "name": "multiproxy/dialogue", "after": ["After <one>.", "Two."]}
    quick = quick_switch_ui.JS[quick_switch_ui.JS.index("function qsRow("):quick_switch_ui.JS.index("function qsEditRouting(")]
    notes = routing_map_ui.JS[routing_map_ui.JS.index("function fmNotesHtml("):routing_map_ui.JS.index("function fmLegendHtml(")]
    script = steps_ui.JS + notes + """
const esc = mpEsc, fm = { task: 'combat', data: {} };
const t = { keys: ['dialogue', 'combat'], plainNames: { dialogue: %s, combat: Object.assign({}, %s, { name: 'multiproxy/combat' }) } };
console.log(JSON.stringify([fmNotesHtml(t, {}), fmNotesHtml({ keys: ['dialogue'], plainNames: {} }, {}), mpPlainName(%s)]));
""" % (json.dumps(n), json.dumps(n), json.dumps(n))
    f = tmp_path / "line.js"
    f.write_text(script, encoding="utf-8")
    r = subprocess.run([shutil.which("node"), str(f)], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr[-2000:]
    shown, gone, line = json.loads(r.stdout.strip().splitlines()[-1])
    assert shown.count("lm-warn") == 1 and 'data-copy="multiproxy/combat"' in shown, "one line, for the picked task"
    head = '<div class="mp-warn"><span>⚠️</span><div class="mp-lines">'
    assert gone == "" and line.startswith(head) and line.endswith("</div></div>") and line.count("⚠️") == 1, "one sign"
    rows_ = line[len(head):-len("</div></div>")][len("<div>"):-len("</div>")].split("</div><div>")
    assert rows_[:2] == ["Words &lt;here&gt;.", "Open <b>AI &gt; Models</b>:"] and rows_[3:] == ["After &lt;one&gt;.", "Two."], "each sentence on its own line"
    assert rows_[2].startswith("<code") and rows_[2].endswith("</code>") and 'onclick="mpCopyPill(this)"' in rows_[2], "the name alone, with its copy button"
    css = steps_ui.CSS + routing_map_ui.CSS + quick_switch_ui.CSS
    assert ".qs-line .mp-plainline { position:sticky" in css, "a narrow Quick Switch wraps the lines instead of cutting them off"
    assert ".mp-plainline) code.mp-cp" in css and "max-width" not in "".join(r for r in css.split("}") if "mp-plainline" in r and "mp-cp" not in r)
    assert "mpPlainName(t.plainName)" in quick
