"""Quick Switch and the Routing map load (2026-12-07). A second `_task_state` replaced the first, so both reads answered 500 (seen on 5.1.0-test11). Here the real state functions run:
only the list of reachable models is a stand-in. Also: the program defines no top-level function twice, and a failed first read shows a warning instead of "Reading..." for good."""
import ast
import collections
import warnings

import pytest

from tests.test_overview import needs_node
from tests.test_quick_switch_card import node, script
from tests.test_routing import env, set_routes  # noqa: F401

THERE, GONE = "lmstudio/good-1", "lmstudio/not-there"


@pytest.fixture
def listed(env, monkeypatch):  # noqa: F811
    async def list_models():
        return {"data": [{"id": THERE}]}
    monkeypatch.setattr(env.pm, "list_models", list_models)
    set_routes(env, {"memory": {"ais": [THERE, GONE]}})
    return env


@pytest.mark.asyncio
async def test_quick_switch_reads_the_state_of_each_model(listed):
    r = await listed.client.get("/config/task-choices")
    assert r.status_code == 200, r.text
    memory = next(t for t in r.json()["tasks"] if t["key"] == "memory")
    assert (memory["first"]["state"], memory["backups"][0]["state"]) == ("running", "unreachable")


@pytest.mark.asyncio
async def test_the_routing_map_reads_the_state_of_each_model(listed):
    r = await listed.client.get("/config/routing/live")
    assert r.status_code == 200, r.text
    memory = next(t for t in r.json()["tasks"] if "memory" in t["keys"])
    assert [m["state"] for m in memory["flow"]] == ["ready", "unavailable"]


def test_the_program_defines_no_top_level_function_twice(proxy_module):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        with open(proxy_module.__file__, encoding="utf-8-sig") as f:
            tree = ast.parse(f.read())
    names = collections.Counter(n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)))
    assert [name for name, n in names.items() if n > 1] == [], "the later one silently replaces the earlier one"


@needs_node
def test_a_failed_first_read_says_so_and_a_later_good_one_clears_it():
    body = """(async () => {
  const before = qsCard({});
  respond = () => ({ ok: false, status: 500, data: {} }); await qsLoad(); const refused = qsCard({});
  qs.readFail = false; global.fetch = async () => { throw new Error('gone'); }; await qsLoad(); const thrown = qsCard({});
  global.fetch = async () => ({ ok: true, status: 200, json: async () => ({ stamp: 's', tasks: [], decisions: { key: 'decisions', backups: [] }, voice: { key: 'voice', backups: [] }, everythingElse: { key: 'everything_else', backups: [] }, undo: {} }) });
  await qsLoad(); const good = qsCard({});
  console.log(JSON.stringify({ before, refused, thrown, good }));
})();"""
    out = node(script(body))
    assert "Reading your choices..." in out["before"]
    for h in (out["refused"], out["thrown"]):
        assert "Reading your choices" not in h and "Couldn’t read your choices" in h and 'class="qs-wait"' in h and "mp-wl" in h
    assert "keeps trying" not in out["good"] and "Reading your choices" not in out["good"]
