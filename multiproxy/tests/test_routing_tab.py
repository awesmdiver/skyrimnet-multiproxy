"""Routing, step 2 (2026-10-02): the Routing tab. The data it reads (routing_view.build and GET /config/routing), the page it is drawn on (the tab, the exact words,
a syntax check of its script) and what its buttons and drops send (its script run under node with a stand-in page)."""
import json
import os
import shutil
import subprocess
import sys

import httpx
import pytest
import pytest_asyncio

import routing
import routing_ui
import routing_view

FIX = os.path.join(os.path.dirname(__file__), "fixtures")
NODE = shutil.which("node")


def _table():
    doc = json.load(open(os.path.join(FIX, "routing_skyrimnet_job_settings.json"), encoding="utf-8"))
    return {k: {"max_tokens": v.get("max_tokens"), "temperature": v.get("temperature"), "timeout": v.get("timeout_s"), "models": v.get("models", [])} for k, v in doc["jobs"].items()}


def _build(**kw):
    args = dict(settings=routing.clean_settings({}), table={}, status={"resting": [], "checks": {}, "working": {}}, reachable=[], remotes={}, stats={}, seen={}, costs=lambda j, k: None,
                classify=lambda a: (routing.CLASS_FREE, "local"), key_of=lambda a: a, name_of=lambda a: (a.split("/")[-1], "LM Studio"), now_resting={})
    args.update(kw)
    return routing_view.build(**args)


# ---- jobs that really can't be told apart ----------------------------------------------------------------------------------------------------------------

def test_only_jobs_whose_prompts_overlap_are_a_hard_group():
    assert routing.indistinguishable_groups(_table()) != routing.hard_groups(_table()), "shape and numbers alone over-group: the prompt's opening splits most of them"
    assert routing.hard_groups(_table()) == [["narrative_engine_composer", "narrative_engine_director"]]
    assert routing.hard_groups({}) == []
    t = {"a": {"max_tokens": 1, "temperature": 1}, "b": {"max_tokens": 1, "temperature": 1}}
    assert routing.hard_groups(t, openings={}) == [["a", "b"]], "two jobs with the same numbers and no known opening can't be told apart"
    assert routing.hard_groups(t, openings={"x": ("a",), "y": ("b",)}) == []


def test_every_job_has_a_plain_line_about_it():
    assert all(routing.about(k) for k in routing.JOB_ORDER), "SkyrimNet's own description, or the plain line saying none has been seen"


# ---- the view ---------------------------------------------------------------------------------------------------------------------------------------------

REACH = [{"id": "lmstudio/gemma", "owned_by": "lmstudio"}, {"id": "lmstudio/qwen", "owned_by": "lmstudio"}, {"id": "den-pc/llama", "owned_by": "other-pc"},
         {"id": "claude-sonnet-5-5", "owned_by": "anthropic"}, {"id": "deepseek/deepseek-flash", "owned_by": "deepseek"}, {"id": "nano/*", "owned_by": "nano-gpt"}]


class TestView:
    def test_places_ais_and_jobs_from_real_state(self):
        t = {"dialogue": {"models": ["lmstudio/gemma"], "max_tokens": 4096, "temperature": 1}, "memory": {"models": ["lmstudio/qwen"], "max_tokens": 4000, "temperature": 1},
             "vision": {"models": ["google/gemma-4-31b-it"], "max_tokens": 4000, "temperature": 0.7}}
        v = _build(table=t, reachable=REACH, remotes={"den-pc": "courier"}, stats={"lmstudio/gemma": {"calls": 10, "ok": 9, "first_word": 0.4}}, seen={"dialogue": "recognised"})
        assert [p["id"] for p in v["places"]] == ["this", "pc:den-pc", "cloud", "lost"]
        by = {a["id"]: a for a in v["ais"]}
        assert by["lmstudio/gemma"]["place"] == "this" and by["lmstudio/gemma"]["firstWord"] == 0.4 and by["lmstudio/gemma"]["worked"] == 90 and by["lmstudio/gemma"]["calls"] == 10
        assert by["den-pc/llama"]["place"] == "pc:den-pc" and by["google/gemma-4-31b-it"]["place"] == "lost" and by["google/gemma-4-31b-it"]["state"] == "warn"
        assert "claude-sonnet-5-5" not in by and "deepseek/deepseek-flash" not in by, "a cloud model nobody uses is not drawn"
        assert any(p["id"] == "claude-sonnet-5-5" for p in v["pickable"]) and not any(p["id"].endswith("*") for p in v["pickable"])
        jobs = {j["key"]: j for j in v["jobs"]}
        assert set(jobs) == {"dialogue", "memory", "vision"} and jobs["dialogue"]["onAis"] == ["lmstudio/gemma"] and jobs["dialogue"]["how"] == "recognised" and jobs["memory"]["how"] is None
        assert jobs["dialogue"]["name"] == "job/dialogue" and jobs["dialogue"]["about"]

    def test_a_job_with_a_route_sits_on_its_ais_in_order_and_a_job_nobody_has_seen_is_not_shown(self):
        s = routing.clean_settings({"routes": {"memory": {"ais": ["lmstudio/gemma", "claude-sonnet-5-5"], "how": "free"}}})
        v = _build(settings=s, reachable=REACH)
        assert [j["key"] for j in v["jobs"]] == ["memory"] and v["jobs"][0]["onAis"] == ["lmstudio/gemma", "claude-sonnet-5-5"]
        assert "claude-sonnet-5-5" in {a["id"] for a in v["ais"]}, "a cloud AI with a job on it is drawn"

    def test_a_key_provider_that_answers_any_model_name_is_not_called_unreachable(self):
        s = routing.clean_settings({"routes": {"memory": {"ais": ["nano/qwen/anything"]}}})
        a = [x for x in _build(settings=s, reachable=REACH)["ais"] if x["id"] == "nano/qwen/anything"][0]
        assert a["place"] == "cloud" and a["state"] == "on" and a["anyModel"]

    def test_jobs_that_cant_be_told_apart_share_one_route_and_say_so(self):
        s = routing.clean_settings({"routes": {"narrative_engine_director": {"ais": ["lmstudio/gemma"]}}})
        v = _build(settings=s, table=_table(), reachable=REACH)
        jobs = {j["key"]: j for j in v["jobs"]}
        assert jobs["narrative_engine_composer"]["sharesWith"] == ["narrative_engine_director"] and jobs["narrative_engine_composer"]["route"]["ais"] == ["lmstudio/gemma"]
        assert v["groups"] == [["narrative_engine_composer", "narrative_engine_director"]]

    def test_two_providers_with_the_same_model_name_each_read_their_own_numbers(self):
        t = {"dialogue": {"models": ["continuum/grok-4.7", "grok/grok-4.7"], "max_tokens": 1, "temperature": 1}}
        names = {"continuum/grok-4.7": ("grok-4.7", "Continuum"), "grok/grok-4.7": ("grok-4.7", "Grok")}
        v = _build(table=t, reachable=[], name_of=lambda a: names[a], key_of=lambda a: names[a][1] + "::" + names[a][0],
                   stats={"Continuum::grok-4.7": {"calls": 5, "ok": 3, "first_word": 1.0}, "Grok::grok-4.7": {"calls": 2, "ok": 2, "first_word": 0.5}},
                   now_resting={"Continuum::grok-4.7": 60})
        by = {a["id"]: a for a in v["ais"]}
        assert (by["continuum/grok-4.7"]["calls"], by["continuum/grok-4.7"]["worked"]) == (5, 60)
        assert (by["grok/grok-4.7"]["calls"], by["grok/grok-4.7"]["worked"]) == (2, 100)
        assert by["continuum/grok-4.7"]["resting"] == 60 and by["grok/grok-4.7"]["resting"] is None

    def test_resting_cost_and_the_way_of_choosing_are_in_the_view(self):
        s = routing.clean_settings({"routes": {"memory": {"ais": ["claude-sonnet-5-5", "deepseek/deepseek-flash", "lmstudio/gemma"], "how": "cheapest"}}})
        cls = {"claude-sonnet-5-5": routing.CLASS_INCLUDED, "deepseek/deepseek-flash": routing.CLASS_PAID, "lmstudio/gemma": routing.CLASS_FREE}
        v = _build(settings=s, reachable=REACH, classify=lambda a: (cls.get(a, routing.CLASS_FREE), "x"), costs=lambda j, k: 0.0012 if k == "deepseek/deepseek-flash" else None, now_resting={"deepseek/deepseek-flash": 95})
        by = {a["id"]: a for a in v["ais"]}
        assert by["deepseek/deepseek-flash"]["state"] == "warn" and by["deepseek/deepseek-flash"]["resting"] == 95 and by["deepseek/deepseek-flash"]["costByJob"] == {"memory": 0.0012}
        assert by["claude-sonnet-5-5"]["class"] == "included" and by["lmstudio/gemma"]["class"] == "free"
        assert [h["label"] for h in v["hows"]] == ["Primary, then backups", "Take turns", "Fastest right now"]


@pytest_asyncio.fixture
async def client(proxy_module, monkeypatch):
    monkeypatch.setattr(proxy_module, "_skyrimnet_job_table", _table)
    monkeypatch.setattr(proxy_module, "_check_against_skyrimnet_log", lambda: None)
    c = httpx.AsyncClient(transport=httpx.ASGITransport(app=proxy_module.app), base_url="http://t", timeout=30)
    c.pm = proxy_module
    yield c


@pytest.mark.asyncio
async def test_the_endpoint_gives_the_whole_picture_and_a_save_comes_back_redrawn(client):
    g = (await client.get("/config/routing")).json()
    assert set(g) >= {"settings", "places", "ais", "pickable", "jobs", "groups", "hows", "status", "skyrimNetLinked"} and g["skyrimNetLinked"]
    assert "This device" in [p["name"] for p in g["places"]] and len(g["jobs"]) == 19
    p = await client.post("/config/routing", json={"routes": {"memory": {"ais": ["lmstudio/x", "claude-sonnet-5-5"], "how": "fastest"}}})
    j = {x["key"]: x for x in p.json()["jobs"]}["memory"]
    assert j["route"]["how"] == "fastest" and j["onAis"] == ["lmstudio/x", "claude-sonnet-5-5"]
    assert {a["id"]: a["state"] for a in p.json()["ais"]}["lmstudio/x"] == "warn", "an AI nobody can reach needs attention (amber)"


def test_nothing_in_first_time_setup_mentions_routing():
    import get_started_ui
    assert "routing" not in get_started_ui.PANE_HTML.lower() and "routing" not in getattr(get_started_ui, "JS", "").lower()


def test_no_prose_says_plugin():
    assert "plugin" not in routing_ui.ROUTING_JS.lower() and "plugin" not in "".join(routing.about(k) for k in routing.JOB_ORDER).lower()


# ---- the script itself --------------------------------------------------------------------------------------------------------------------------------

@pytest.mark.skipif(not NODE, reason="node is not installed")
def test_the_script_is_valid_javascript(tmp_path):
    f = tmp_path / "rt.js"
    f.write_text(routing_ui.ROUTING_JS, encoding="utf-8")
    r = subprocess.run([NODE, "--check", str(f)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


HARNESS = r"""
const posts = [];
const els = {};
global.document = { getElementById: id => els[id] || null, activeElement: null, querySelectorAll: () => [] };
global.window = { addEventListener() {} };
global.location = { hash: '' };
global.history = { replaceState() {} };
global.esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
global.setInterval = () => 0; global.clearInterval = () => {};
global.fetch = async () => ({ ok: true, json: async () => ({}) });
global.lmPost = async (url, body) => { posts.push(JSON.parse(JSON.stringify(body))); return { ...view, settings: body }; };
global.showMainTab = () => {};
const view = {
  settings: { routes: { memory: { ais: ['a', 'b', 'c'], how: 'order', slow_limit_s: null } }, rest: { failures: 3, within_s: 60, for_s: 120 }, slow_handover: { enabled: false, streamed_dialogue: false } },
  places: [{ id: 'this', name: 'This device', caption: 'its own models' }],
  ais: [{ id: 'a', name: 'A', kind: 'LM Studio', place: 'this', state: 'on', class: 'free', calls: 3, worked: 100, firstWord: 0.4, costByJob: {} }],
  pickable: [{ id: 'd', name: 'D', kind: 'X', place: 'this' }],
  jobs: [
    { key: 'memory', label: 'Memory', about: 'm', route: { ais: ['a', 'b', 'c'], how: 'order', slow_limit_s: null }, onAis: ['a', 'b', 'c'], sharesWith: [], how: null, models: [] },
    { key: 'meta', label: 'Meta', about: 'x', route: null, onAis: ['b'], sharesWith: [], how: null, models: ['b'] },
    { key: 'narrative_engine_composer', label: 'Narrative Composer', about: '', route: null, onAis: ['a'], sharesWith: ['narrative_engine_director'], how: null, models: ['a'] },
    { key: 'narrative_engine_director', label: 'Narrative Director', about: '', route: null, onAis: ['a'], sharesWith: ['narrative_engine_composer'], how: null, models: ['a'] },
  ],
  hows: [{ id: 'order', label: 'In this order' }], groups: [], status: {}, skyrimNetLinked: true,
};
"""


# ---- the link icons (Revision 6) -----------------------------------------------------------------------------------------------------------------------

# ---- Clear all routes (asks first) ---------------------------------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_saving_no_routes_keeps_priority_and_overrides(client):
    await client.post("/config/routing", json={"routes": {"memory": {"ais": ["lmstudio/x"], "how": "order"}}, "priority": ["memory", "meta"], "aging_s": 10})
    p = (await client.post("/config/routing", json={"routes": {}, "priority": ["memory", "meta"], "aging_s": 10})).json()
    assert p["settings"]["routes"] == {} and p["settings"]["priority"][:2] == ["memory", "meta"] and p["settings"]["aging_s"] == 10
    assert all(j["route"] is None for j in p["jobs"])


# ---- whose choice: SkyrimNet's own setting or MultiProxy's route ---------------------------------------------------------------------------------------

# ---- the key to the icons ------------------------------------------------------------------------------------------------------------------------------

# ---- the columns fit their cards ----------------------------------------------------------------------------------------------------------------------

# ---- dropping a job on another model: moved, with the old model kept only when the player says so ------------------------------------------------------

DROP_SCRIPT = r"""
const mk = (id, state, extra) => Object.assign({ id: id, name: id, kind: 'k', place: 'this', state: state, resting: null, trouble: '' }, extra || {});
const baseView = (mode) => ({
  settings: { routes: { memory: { ais: ['old', 'sick'], how: 'order', slow_limit_s: null }, dialogue: { ais: ['old'], how: 'order', slow_limit_s: null },
                        meta: { ais: ['old', 'new'], how: 'order', slow_limit_s: null } },
              rest: { failures: 3, within_s: 60, for_s: 120 }, slow_handover: { enabled: false, streamed_dialogue: false }, on_move: mode },
  places: [{ id: 'this', name: 'This device', caption: 'c' }],
  ais: [mk('old', 'on'), mk('new', 'on'), mk('sick', 'warn', { trouble: 'ran out of memory' }), mk('resting', 'warn', { resting: 30 })],
  pickable: [],
  jobs: [
    { key: 'memory', label: 'Memory', about: '', route: { ais: ['old', 'sick'], how: 'order' }, onAis: ['old', 'sick'], sharesWith: [], how: null, models: [] },
    { key: 'dialogue', label: 'Dialogue', about: '', route: { ais: ['old'], how: 'order' }, onAis: ['old'], sharesWith: [], how: null, models: [] },
    { key: 'meta', label: 'Meta', about: '', route: { ais: ['old', 'new'], how: 'order' }, onAis: ['old', 'new'], sharesWith: [], how: null, models: [] },
    { key: 'free', label: 'Free', about: '', route: null, onAis: ['old'], sharesWith: [], how: null, models: [] },
  ],
  hows: [], groups: [], status: {}, skyrimNetLinked: true,
});
els.rtModalBox = { style: { display: 'none' }, innerHTML: '' };
els.rtKeepYes = { focus() {} };
const drop = async (jobKey, aiId, mode) => {
  rtView = baseView(mode); posts.length = 0; els.rtModalBox.innerHTML = '';
  await rtMoveJob(rtJobByKey(jobKey), aiId);
  return { posts: posts.map(p => p.routes), asked: els.rtModalBox.innerHTML };
};
"""


def _run_node(tmp_path, script):
    f = tmp_path / "d.js"
    f.write_text(script, encoding="utf-8")
    r = subprocess.run([NODE, str(f)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])
