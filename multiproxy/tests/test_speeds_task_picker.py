"""Speeds, By task: the searchable task picker that replaced the row of pills. It lists the tasks with requests in the chosen period or set up in routing, busiest first, filters as you type,
works from the keyboard, keeps the choice across a period change, and the highlighted row of the models table has rounded corners."""
import json
import shutil

import pytest

import speed_queries
from tests.test_speed_record import make_db
from tests.test_speeds_v2 import _run_node

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="Node isn't installed")

SETUP = """
global.skOv = { v2: { tasks: [{ task: 'Memory', steps: [{ key: 'a' }] }, { task: 'Universal Translator', steps: [] }, { task: 'Vision', steps: [{ key: 'b' }] }] } };
let answers = {};
global.fetch = async (url) => ({ ok: true, json: async () => answers[url.split('range=')[1]] || { roles: [], counts: {} } });
els.rpList = { innerHTML: '', querySelector: () => null };
els.rpQ = { focus() {} }; els.rpBtn = { focus() {} };
const day = { roles: ['Dialogue', 'Memory', 'Universal Translator', 'Vision', 'Game Master'], counts: { Dialogue: 176, Memory: 184, 'Game Master': 12 } };
const week = { roles: day.roles, counts: { Dialogue: 900, Memory: 100, Vision: 5, 'Universal Translator': 0 } };
answers.today = day; answers['7d'] = week;
"""


@needs_node
def test_only_tasks_with_data_or_routing_are_listed_busiest_first_and_the_first_load_picks_the_busiest(proxy_module):
    out = json.loads(_run_node(proxy_module, SETUP + "currentSpeedRange = 'today';\n(async () => { await fetchSpeedRoles(); console.log(JSON.stringify({ list: roleList, cur: currentRole })); })();"))
    assert out["list"] == ["Memory", "Dialogue", "Game Master", "Vision"], "busiest first; Universal Translator has no data and no route, so it is absent; Vision is routed so it stays with 0"
    assert out["cur"] == "Memory"


@needs_node
def test_the_choice_survives_a_period_change_and_falls_back_to_the_busiest_only_when_it_is_not_listed(proxy_module):
    out = json.loads(_run_node(proxy_module, SETUP + """
(async () => {
  currentSpeedRange = 'today'; await fetchSpeedRoles(); selectRole = function (r) { currentRole = r; }; rpChoose('Dialogue');
  currentSpeedRange = '7d'; await fetchSpeedRoles(); const kept = currentRole;
  currentRole = 'Game Master'; await fetchSpeedRoles(); const gone = currentRole;           // no data in 7 days and not set up: not listed any more
  currentRole = 'Vision'; currentSpeedRange = 'today'; await fetchSpeedRoles();                // no data today but set up: kept
  console.log(JSON.stringify({ kept, gone, routedKept: currentRole, list7: roleListFrom(week.roles, week.counts, roleRouted) }));
})();"""))
    assert out["kept"] == "Dialogue" and out["gone"] == "Dialogue" and out["routedKept"] == "Vision"
    assert out["list7"] == ["Dialogue", "Memory", "Vision"]


@needs_node
def test_typing_narrows_the_list_and_the_keyboard_chooses(proxy_module):
    out = json.loads(_run_node(proxy_module, SETUP + """
(async () => {
  currentSpeedRange = 'today'; await fetchSpeedRoles(); selectRole = function (r) { currentRole = r; };
  rpToggle(); const open = rpOpen;
  rpQ = 'GAME'; const typed = rpFiltered();                  // case-insensitive, anywhere in the name (the label is "Game Master")
  rpQ = 'ia'; const inside = rpFiltered();
  rpQ = ''; rpIdx = 0;
  rpKey({ key: 'ArrowDown', preventDefault() {} }); rpKey({ key: 'ArrowDown', preventDefault() {} }); rpKey({ key: 'ArrowUp', preventDefault() {} });
  const idx = rpIdx; rpKey({ key: 'Enter', preventDefault() {} });
  const chosen = currentRole, closed = !rpOpen;
  rpToggle(); rpKey({ key: 'Escape', preventDefault() {} });
  console.log(JSON.stringify({ open, typed, inside, idx, chosen, closed, escaped: !rpOpen }));
})();"""))
    assert out["open"] is True and out["typed"] == ["Game Master"] and out["inside"] == ["Dialogue"], out
    assert out["idx"] == 1 and out["chosen"] == "Dialogue" and out["closed"] is True and out["escaped"] is True


@needs_node
def test_the_picker_says_task_and_the_count_and_the_pills_are_gone(proxy_module):
    out = json.loads(_run_node(proxy_module, SETUP + """
(async () => {
  currentSpeedRange = 'today'; await fetchSpeedRoles();
  const closed = els.roleTabs.innerHTML; rpOpen = true; rpDraw(); const open = els.roleTabs.innerHTML; els.rpList.innerHTML = ''; rpDrawList();
  console.log(JSON.stringify({ closed, open, list: els.rpList.innerHTML, one: roleCount(1), many: roleCount(176), none: roleCount(0) }));
})();"""))
    assert "Task" in out["closed"] and "184 requests" in out["closed"] and "rtab" not in out["closed"] + out["open"], "the row of pills is gone"
    assert 'placeholder="Search tasks..."' in out["open"] and out["one"] == "1 request" and out["many"] == "176 requests" and out["none"] == "0 requests"
    assert "Dialogue" in out["list"] and "176 requests" in out["list"]


@needs_node
def test_nothing_listed_hides_the_picker_and_the_existing_empty_line_stands(proxy_module):
    out = json.loads(_run_node(proxy_module, SETUP + """
(async () => { answers.today = { roles: [], counts: {} }; global.skOv = { v2: { tasks: [] } }; currentSpeedRange = 'today'; currentRole = null; await fetchSpeedRoles();
  console.log(JSON.stringify({ role: currentRole, html: els.roleTabs.innerHTML })); })();"""))
    assert out == {"role": None, "html": ""}


def test_the_page_has_the_picker_and_rounds_the_highlighted_row(test_client, proxy_module, monkeypatch):
    monkeypatch.setattr(proxy_module, "ENABLE_SPEED_TRACKING", True)
    html = test_client.get("/").text
    assert ".role-table tr.current td:first-child { border-top-left-radius:8px; border-bottom-left-radius:8px }" in html
    assert ".role-table tr.current td:last-child { border-top-right-radius:8px; border-bottom-right-radius:8px }" in html
    assert 'id="roleTabs"' in html and "function rpDraw" in html


def test_the_counts_per_task_come_from_the_saved_requests_in_the_window(tmp_path):
    rows = [{"ts": 100.0, "roles_json": json.dumps(["Dialogue"])}, {"ts": 101.0, "roles_json": json.dumps(["Dialogue"])}, {"ts": 102.0, "roles_json": json.dumps(["Dialogue", "Memory"])},
            {"ts": 5.0, "roles_json": json.dumps(["Vision"])}, {"ts": 103.0, "roles_json": None}]
    db = make_db(tmp_path, rows)
    roles_of = lambda j: json.loads(j)
    assert speed_queries.role_counts(db, 50.0, roles_of) == {"Dialogue": 3, "Memory": 1}
    assert speed_queries.role_counts(db, None, roles_of) == {"Dialogue": 3, "Memory": 1, "Vision": 1}


def test_the_roles_route_gives_counts_for_a_window_and_checks_it(test_client, proxy_module, monkeypatch):
    monkeypatch.setattr(proxy_module, "ENABLE_SPEED_TRACKING", True)
    assert test_client.get("/stats/speeds/roles", params={"range": "year"}).status_code == 400
    d = test_client.get("/stats/speeds/roles", params={"range": "today"}).json()
    assert set(d) == {"roles", "counts"}
    assert set(test_client.get("/stats/speeds/roles").json()) == {"roles"}, "without a window it answers as before"
