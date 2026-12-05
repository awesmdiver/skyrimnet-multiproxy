"""Where your tokens go (speed_tokens.py, GET /stats/tokens, the Tokens view's script): the sorting, the windows, a side nobody reported (a dash, never zero), the coverage line,
Earlier history, Paid by, the filter, by service, the export and the Overview link. Stand-in rows only; no real provider is called."""
import itertools
import json
import os
import shutil
import sqlite3
import subprocess
import tempfile

import pytest

import speed_tokens as st
import speeds_tokens_ui

_n = itertools.count()
NODE = shutil.which("node")
NOW = 1_800_000_000.0
DAY = 86400.0


def make_db(tmp_path, rows):
    path = str(tmp_path / f"t{next(_n)}.db")
    with sqlite3.connect(path) as c:
        c.execute("CREATE TABLE speed_history (ts REAL, provider TEXT, model TEXT, elapsed REAL, success INTEGER, job TEXT, chain_id TEXT, tokens_in INTEGER, out_tokens INTEGER, cost REAL, cost_note TEXT, facts_json TEXT)")
        for i, r in enumerate(rows):
            d = {"ts": NOW - 60, "provider": "Nano-GPT", "model": "m", "elapsed": 1.0, "success": 1, "job": "memory", "chain_id": f"c{i}", **r}
            c.execute("INSERT INTO speed_history (" + ",".join(d) + ") VALUES (" + ",".join("?" * len(d)) + ")", list(d.values()))
    return path


PAID = {"Nano-GPT": "pay", "DeepSeek": "pay", "Claude": "subscription", "Kev": "free"}
paid_of = lambda p, m: PAID.get(p, "unknown")
names = lambda k: {"memory": "Memory", "dialogue": "Dialogue", "decisions": "Quick decisions"}.get(k, k.title())
svc = lambda p, m: (p, p)


def build(path, **kw):
    kw.setdefault("paid_of", paid_of)
    kw.setdefault("task_name", names)
    kw.setdefault("service_of", svc)
    return st.build(path, kw.pop("window", "7d"), NOW, **kw)


def task(d, name):
    return next(t for t in d["tasks"] if t["name"] == name)


def rows():
    return ([{"job": "memory", "tokens_in": 1000, "out_tokens": 100} for _ in range(3)] +
            [{"job": "dialogue", "provider": "DeepSeek", "tokens_in": 500, "out_tokens": 10}] +
            [{"job": "vision", "provider": "Claude", "tokens_in": 200, "out_tokens": 20}])


def test_highest_total_first_and_the_figures_add_up(tmp_path):
    d = build(make_db(tmp_path, rows()))
    assert [t["name"] for t in d["tasks"]] == ["Memory", "Dialogue", "Vision"]
    m = task(d, "Memory")
    assert (m["in"], m["out"], m["total"], m["requests"], m["perRequest"]) == (3000, 300, 3300, 3, 1100)
    assert d["scale"] == 3300


def test_the_window_decides_what_counts(tmp_path):
    p = make_db(tmp_path, [{"ts": NOW - 3 * DAY, "tokens_in": 10, "out_tokens": 1}, {"ts": NOW - 20 * DAY, "tokens_in": 99, "out_tokens": 9}])
    assert build(p, window="7d")["tasks"][0]["total"] == 11
    assert build(p, window="30d")["tasks"][0]["total"] == 119
    assert build(p, window="hour")["tasks"] == []


def test_a_side_nobody_reported_is_a_dash_not_zero_and_not_summed(tmp_path):
    p = make_db(tmp_path, [{"job": "decisions", "provider": "Kev", "tokens_in": 200, "out_tokens": None}, {"job": "decisions", "provider": "Kev", "tokens_in": None, "out_tokens": None}])
    t = task(build(p), "Quick decisions")
    assert t["in"] == 200 and t["out"] is None and t["total"] == 200 and t["requests"] == 2 and t["perRequest"] == 200, "per request = total / requests that reported"


def test_a_task_nothing_reported_has_no_total_at_all(tmp_path):
    t = task(build(make_db(tmp_path, [{"tokens_in": None, "out_tokens": None}])), "Memory")
    assert (t["in"], t["out"], t["total"], t["perRequest"]) == (None, None, None, None) and t["requests"] == 1


def test_the_coverage_percentages(tmp_path):
    p = make_db(tmp_path, [{"tokens_in": 1, "out_tokens": 1}, {"tokens_in": 1, "out_tokens": None}, {"tokens_in": None, "out_tokens": None}, {"tokens_in": None, "out_tokens": 5}])
    c = build(p)["coverage"]
    assert (c["requests"], c["reported"], c["pct"], c["inPct"], c["outPct"]) == (4, 3, 75, 50, 50)


def test_old_rows_with_no_task_are_one_earlier_history_row(tmp_path):
    p = make_db(tmp_path, [{"job": None, "tokens_in": 5, "out_tokens": 1}, {"job": None, "provider": "Claude", "tokens_in": 5, "out_tokens": 1}, {"job": "memory", "tokens_in": 1, "out_tokens": 1}])
    d = build(p)
    old = [t for t in d["tasks"] if t["earlier"]]
    assert len(old) == 1 and old[0]["name"] == "Earlier history" and old[0]["requests"] == 2


def test_a_new_kind_of_task_appears_without_a_code_change(tmp_path):
    d = build(make_db(tmp_path, [{"job": "brand_new_task", "tokens_in": 7, "out_tokens": 1}]))
    assert d["tasks"][0]["key"] == "brand_new_task"


@pytest.mark.parametrize("provider,want", [("Nano-GPT", "pay"), ("Claude", "subscription"), ("Kev", "free"), ("Mystery", "unknown")])
def test_paid_by_for_each_setup_type_and_an_unknown_one(tmp_path, provider, want):
    t = task(build(make_db(tmp_path, [{"provider": provider, "tokens_in": 1, "out_tokens": 1}])), "Memory")
    assert t["paid"] == want


def test_what_the_request_recorded_wins_over_what_the_provider_is_now(tmp_path):
    p = make_db(tmp_path, [{"provider": "Claude", "tokens_in": 1, "out_tokens": 1, "facts_json": json.dumps({"paid": "pay"})}])
    assert task(build(p), "Memory")["paid"] == "pay"


def test_the_paid_by_filter_narrows_the_tasks_and_the_coverage(tmp_path):
    d = build(make_db(tmp_path, rows()), paid="subscription")
    assert [t["name"] for t in d["tasks"]] == ["Vision"] and d["coverage"]["requests"] == 1
    assert build(make_db(tmp_path, rows()), paid="free")["tasks"] == []


def test_a_task_shared_by_a_backup_says_several(tmp_path):
    p = make_db(tmp_path, [{"provider": "Nano-GPT", "tokens_in": 1, "out_tokens": 1}] * 3 + [{"provider": "DeepSeek", "tokens_in": 1, "out_tokens": 1}])
    t = task(build(p), "Memory")
    assert t["handled"]["several"] and t["handled"]["name"] == "Nano-GPT" and t["paid"] == "pay"
    one = [{"provider": "Nano-GPT", "tokens_in": 1, "out_tokens": 1}] * 30 + [{"provider": "DeepSeek", "tokens_in": 1, "out_tokens": 1}]
    assert not task(build(make_db(tmp_path, one)), "Memory")["handled"]["several"], "a stray backup request is not 'Several'"


def test_by_service_shares_requests_and_a_reported_cost_with_its_count(tmp_path):
    p = make_db(tmp_path, [{"provider": "Nano-GPT", "tokens_in": 900, "out_tokens": 0, "cost": 0.5, "cost_note": "reported by the AI"},
                           {"provider": "Nano-GPT", "tokens_in": 100, "out_tokens": 0, "cost": 0.25, "cost_note": "worked out from the AI's own prices"},
                           {"provider": "DeepSeek", "tokens_in": 1000, "out_tokens": 0}])
    d = build(p)
    n = next(s for s in d["services"] if s["name"] == "Nano-GPT")
    assert n["total"] == 1000 and n["share"] == 0.5 and n["requests"] == 2 and n["cost"] == {"amount": 0.5, "n": 1, "of": 2}
    assert next(s for s in d["services"] if s["name"] == "DeepSeek")["cost"] is None


def test_a_failed_request_with_no_answer_is_not_counted(tmp_path):
    d = build(make_db(tmp_path, [{"success": 0, "tokens_in": 50, "out_tokens": 5}]))
    assert d["tasks"] == [] and d["coverage"]["pct"] is None


def test_the_export_is_the_table_with_empty_cells_for_what_was_not_reported(tmp_path):
    d = build(make_db(tmp_path, [{"tokens_in": 7, "out_tokens": None}]))
    lines = st.csv_text(d, "task").splitlines()
    assert lines[0] == "Task,Total,In,Out,Requests,Per request,Handled by,Paid by" and lines[1] == "Memory,7,7,,1,7,Nano-GPT,Pay per token"
    assert st.csv_text(d, "service").splitlines()[1].startswith("Nano-GPT,7,7,,100.0,1,Pay per token")


# ---- the route and the export ---------------------------------------------------------------------------------------------------------------------------------
def test_the_route_answers_and_the_save_window_decides_where(proxy_module, test_client, monkeypatch, tmp_path):
    monkeypatch.setattr(proxy_module, "SPEED_HISTORY_DB", make_db(tmp_path, rows()))
    monkeypatch.setattr(st.time, "time", lambda: NOW)
    got = test_client.get("/stats/tokens?window=7d").json()
    assert got["window"] == "7d" and got["tasks"] and got["coverage"]["requests"] == 5
    assert test_client.get("/stats/tokens?window=nope").status_code == 400
    target = tmp_path / "out.csv"
    monkeypatch.setattr(proxy_module.local_models, "save_file_dialog", lambda *a, **k: str(target))
    r = test_client.post("/config/stats/tokens/save", json={"window": "7d", "show": "task"}, headers={"X-MultiProxy": "1"})
    assert r.json() == {"saved": True} and target.read_text(encoding="utf-8").startswith("Task,Total")
    monkeypatch.setattr(proxy_module.local_models, "save_file_dialog", lambda *a, **k: None)
    assert test_client.post("/config/stats/tokens/save", json={}, headers={"X-MultiProxy": "1"}).json() == {"cancelled": True}


def test_each_new_request_records_how_it_is_paid(proxy_module):
    assert proxy_module._paid_by("Nano-GPT", "x") == "pay" and proxy_module._paid_by("Claude", "opus") == "subscription"
    assert proxy_module._paid_by("Local", "m.gguf") == "free" and proxy_module._paid_by("Mystery Cloud", "x") == "unknown"


# ---- the page script, run under Node ----------------------------------------------------------------------------------------------------------------------------
HARNESS = """
const els = {};
const mk = id => els[id] = els[id] || { innerHTML: '', value: '', style: {} };
['tkBody', 'tkShow', 'tkPaid'].forEach(mk);
global.$ = id => els[id] || null;
global._escapeHtml = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
global.localStorage = { getItem: () => null, setItem: () => {} };
const posted = [];
global.lmPost = async (u, b) => { posted.push([u, b]); return {}; };
"""


def run_js(tail):
    src = HARNESS + speeds_tokens_ui.TOKENS_JS + "\n" + tail
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(src)
        path = f.name
    try:
        out = subprocess.run([NODE, path], capture_output=True, timeout=30)
    finally:
        os.unlink(path)
    assert out.returncode == 0, out.stderr.decode("utf-8", "replace")
    return json.loads(out.stdout.decode("utf-8"))


SAMPLE = {"scale": 3300, "coverage": {"requests": 5, "pct": 86, "inPct": 78, "outPct": 85}, "tasks": [
    {"key": "memory", "name": "Memory", "requests": 3, "in": 3000, "out": 300, "total": 3300, "perRequest": 1100, "handled": {"name": "Nano-GPT", "several": False, "all": [{"name": "Nano-GPT", "requests": 3}]}, "paid": "pay"},
    {"key": "decisions", "name": "Quick decisions", "requests": 2, "in": 200, "out": None, "total": 200, "perRequest": 100, "handled": {"name": "Kev-4B on MSI", "several": False, "all": []}, "paid": "free"},
    {"key": "vision", "name": "Vision", "requests": 1, "in": None, "out": None, "total": None, "perRequest": None, "handled": {"name": "Claude", "several": True, "all": [{"name": "Claude", "requests": 1}]}, "paid": "subscription"}],
    "services": [{"id": "N", "name": "Nano-GPT", "requests": 3, "in": 3000, "out": 300, "total": 3300, "share": 0.9, "paid": "pay", "cost": {"amount": 3.1, "n": 257, "of": 512}}]}


@pytest.mark.skipif(NODE is None, reason="Node isn't installed")
def test_the_page_draws_highest_first_with_dashes_the_coverage_line_and_the_words():
    r = run_js("tkData = %s; tkDraw(); console.log(JSON.stringify({ h: els.tkBody.innerHTML, c: [14800000, 360000, 11700, 800].map(tkCompact).join(' '), win: tkRange }));" % json.dumps(SAMPLE))
    h = r["h"]
    assert r["win"] == "7d" and r["c"] == "14.8M 0.36M 11.7K 800"
    assert h.index("Memory") < h.index("Quick decisions") < h.index("Vision"), "highest total first, the one with no total last"
    assert "Pay per token" in h and "Free (your PC)" in h and "Subscription" in h and ">Several<" in h
    assert 'title="3,300">3.3K' in h, "the exact number is in the hover"
    assert 'class="soft" title="Not reported by the service">-</span>' in h
    assert "Tokens were reported for 86% of requests in this window (input for 78%, output for 85%); the rest are not in these totals." in h
    for w in ("Task", "Total", "In", "Out", "Requests", "Per request", "Handled by", "Paid by", "Export"):
        assert ">" + w in h


@pytest.mark.skipif(NODE is None, reason="Node isn't installed")
def test_sorting_a_column_flips_and_keeps_dashes_last_and_by_service_draws():
    r = run_js("tkData = %s; tkSortBy('requests'); const a = els.tkBody.innerHTML; tkSortBy('requests'); const b = els.tkBody.innerHTML; tkSortBy('perRequest'); const c = els.tkBody.innerHTML;"
               " tkShowSet('service'); console.log(JSON.stringify({ a, b, c, s: els.tkBody.innerHTML }));" % json.dumps(SAMPLE))
    pos = lambda h, n: h.index(n)
    assert pos(r["a"], "Memory") < pos(r["a"], "Quick decisions") < pos(r["a"], "Vision")
    assert pos(r["b"], "Vision") < pos(r["b"], "Quick decisions") < pos(r["b"], "Memory")
    assert pos(r["c"], "Memory") < pos(r["c"], "Quick decisions") < pos(r["c"], "Vision"), "no per-request figure sorts last"
    s = r["s"]
    assert "$3.10 (257 of 512)" in s and "90%" in s and "Reported cost" in s and "Share" in s


@pytest.mark.skipif(NODE is None, reason="Node isn't installed")
def test_the_window_is_remembered_and_export_asks_the_save_window():
    r = run_js("tkData = %s; tkLoad = () => {}; tkSetRange('30d'); tkPaid = 'free'; (async () => { await tkExport(); console.log(JSON.stringify({ r: tkRange, p: posted })); })();" % json.dumps(SAMPLE))
    assert r["r"] == "30d" and r["p"] == [["/config/stats/tokens/save", {"window": "30d", "paid": "free", "show": "task"}]]


def test_the_overview_links_to_the_view_and_the_view_is_in_the_page(proxy_module, test_client):
    h = test_client.get("/").text
    assert "showSpeedsView('tokens')" in h and 'id="speedsTokensView"' in h and "function skOpenTokens" in h and "Where your tokens go" in h


# ---------------- Claude's cached tokens, and services that report no tokens (2026-11-21) ----------------

def facts(**t):
    return json.dumps({"tokens": t})


def test_a_claude_request_counts_its_cached_prompt_in_the_input(tmp_path):
    p = make_db(tmp_path, [{"job": "dialogue", "provider": "Claude", "tokens_in": 3, "out_tokens": 40, "facts_json": facts(cache_read=9000, cache_write=50)}])
    t = task(build(p), "Dialogue")
    assert (t["in"], t["out"], t["total"], t["perRequest"]) == (9053, 40, 9093, 9093)
    assert t["inSplit"] == {"prompt": 3, "read": 9000, "write": 50}
    s = build(p)["services"][0]
    assert s["total"] == 9093 and s["inSplit"]["read"] == 9000


def test_a_claude_row_without_cache_facts_is_unchanged(tmp_path):
    p = make_db(tmp_path, [{"job": "dialogue", "provider": "Claude", "tokens_in": 200, "out_tokens": 20}])
    t = task(build(p), "Dialogue")
    assert (t["in"], t["total"], t["inSplit"]) == (200, 220, None)


def test_an_openai_style_request_with_cached_tokens_is_not_added_again(tmp_path):
    p = make_db(tmp_path, [{"job": "dialogue", "provider": "DeepSeek", "tokens_in": 500, "out_tokens": 10, "facts_json": facts(cache_read=400)}])
    t = task(build(p), "Dialogue")
    assert (t["in"], t["total"], t["inSplit"]) == (500, 510, None)


def test_the_one_function_that_knows_which_services_keep_cached_tokens_apart():
    assert st.input_parts("Claude", 3, facts(cache_read=10, cache_write=5)) == (18, {"prompt": 3, "read": 10, "write": 5})
    assert st.input_parts("OpenAI", 3, facts(cache_read=10)) == (3, None)
    assert st.input_parts("Claude", None, None) == (None, None)
    assert st.input_parts("Claude", 7, "not json") == (7, None)


def test_a_task_and_a_service_with_no_tokens_are_listed_with_their_requests(tmp_path):
    p = make_db(tmp_path, [{"job": "decisions", "provider": "Google Decisions", "tokens_in": None, "out_tokens": None}] * 2 +
                [{"job": "memory", "tokens_in": 1000, "out_tokens": 100}])
    d = build(p)
    t = task(d, "Quick decisions")
    assert (t["requests"], t["total"], t["in"], t["out"], t["perRequest"], t["noTokens"]) == (2, None, None, None, None, True)
    assert round(t["requestShare"] * 100) == 67
    assert [s["name"] for s in d["services"]] == ["Nano-GPT", "Google Decisions"], "no-token rows come last"
    g = next(s for s in d["services"] if s["name"] == "Google Decisions")
    assert g["requests"] == 2 and g["total"] is None and g["noTokens"] and g["share"] is None
    assert d["scale"] == 1100 and d["requestsScale"] == 2, "a row with no tokens is in no token sum"


def test_no_token_rows_sort_last_among_themselves_by_requests(tmp_path):
    p = make_db(tmp_path, [{"job": "vision", "tokens_in": None, "out_tokens": None}] + [{"job": "decisions", "tokens_in": None, "out_tokens": None}] * 3 +
                [{"job": "memory", "tokens_in": 5, "out_tokens": 5}])
    assert [t["name"] for t in build(p)["tasks"]] == ["Memory", "Quick decisions", "Vision"]


def test_a_service_that_reported_one_side_shows_it_and_a_dash_for_the_other(tmp_path):
    t = task(build(make_db(tmp_path, [{"job": "dialogue", "provider": "Perplexity", "tokens_in": 300, "out_tokens": None}])), "Dialogue")
    assert (t["in"], t["out"], t["total"], t["noTokens"]) == (300, None, 300, False)


NO_TOKENS = {"scale": 3300, "requestsScale": 9, "coverage": {"requests": 12, "pct": 75, "inPct": 75, "outPct": 75}, "tasks": [
    {"key": "memory", "name": "Memory", "requests": 3, "requestShare": 0.25, "in": 3000, "out": 300, "total": 3300, "perRequest": 1100, "noTokens": False,
     "inSplit": {"prompt": 3, "read": 2990, "write": 7}, "handled": {"name": "Claude", "several": False, "all": []}, "paid": "subscription"},
    {"key": "decisions", "name": "Quick decisions", "requests": 9, "requestShare": 0.75, "in": None, "out": None, "total": None, "perRequest": None, "noTokens": True,
     "handled": {"name": "Google Decisions", "several": False, "all": []}, "paid": "pay"}], "services": []}


@pytest.mark.skipif(NODE is None, reason="Node isn't installed")
def test_the_page_says_a_no_count_row_does_not_report_and_splits_claudes_input_in_the_hover():
    r = run_js("tkData = %s; tkDraw(); console.log(JSON.stringify({ h: els.tkBody.innerHTML }));" % json.dumps(NO_TOKENS))
    h = r["h"]
    assert h.count('title="This service does not report token counts."') >= 5, "bar, Total, In, Out and Per request all say so"
    assert 'title="Prompt 3, cached read 2,990, cached write 7"' in h
    assert "(75%)" in h and "(25%)" in h and "Rank by" not in h
    assert h.index("Memory") < h.index("Quick decisions")


@pytest.mark.skipif(NODE is None, reason="Node isn't installed")
def test_rank_by_requests_reorders_and_the_bar_shows_requests():
    r = run_js("tkData = %s; tkRankSet('requests'); const a = els.tkBody.innerHTML; tkRankSet('tokens'); const b = els.tkBody.innerHTML; console.log(JSON.stringify({ a, b }));" % json.dumps(NO_TOKENS))
    assert r["a"].index("Quick decisions") < r["a"].index("Memory")
    assert 'title="Requests: 9"' in r["a"] and 'style="width:100.00%"' in r["a"]
    assert r["b"].index("Memory") < r["b"].index("Quick decisions")


def test_the_rank_by_choice_is_on_the_page():
    assert 'Rank by <select id="tkRank"' in speeds_tokens_ui.TOKENS_HTML and '<option value="tokens">Tokens</option><option value="requests">Requests</option>' in speeds_tokens_ui.TOKENS_HTML
