"""The Decisions page's per-model figures (2026-11-21): Answered, Share, Average certainty and Passed on for each row of "Who answers decisions", for Last hour / Today / All time.
Stand-in rows and stand-in answerers only (a stub local engine and a sleeping server on 127.0.0.1); no real key is used or printed."""
import sqlite3
import time
from unittest.mock import AsyncMock

import pytest

import decision_stats
import speed_store
from tests.test_ask_jev_when_unsure import REQ, ask, local_says, setup, with_nano      # noqa: F401  (setup is a fixture)
from tests.test_decision_order import local                                            # noqa: F401  (a fixture the setup one uses)

IDS = ["local", "typesafe", "perplexity", "google", "nano", "ollama"]


def _db(tmp_path):
    db = str(tmp_path / "h.db")
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE speed_history (model TEXT, provider TEXT, ts REAL, elapsed REAL, success INTEGER, first_token REAL, out_tokens INTEGER, job TEXT, roles_json TEXT)")
    conn.execute("CREATE TABLE voice_log (ts REAL NOT NULL, seconds REAL NOT NULL, ok INTEGER NOT NULL)")
    speed_store.prepare(conn)
    return db, conn


def _answer(conn, model, conf, age=60):
    conn.execute("INSERT INTO decision_answer_log (ts, model, confidence) VALUES (?,?,?)", (time.time() - age, model, conf))


def _pass(conn, model, reason, age=60):
    conn.execute("INSERT INTO decision_pass_log (ts, model, reason) VALUES (?,?,?)", (time.time() - age, model, reason))


def _figs(db, window, ids=IDS):
    now = time.time()
    t = time.localtime(now)
    midnight = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 0, 0, 0, 0, 0, -1))
    return decision_stats.page_figures(db, ids, window, now, midnight)["rows"]


# ---- the figures -------------------------------------------------------------------------------------------------------------------------------------
def test_each_model_gets_its_count_share_certainty_and_passes_and_the_shares_add_up_to_100(tmp_path):
    db, conn = _db(tmp_path)
    for c in (0.8, 0.8, 0.6):
        _answer(conn, "local", c)
    _answer(conn, "google", 0.9)
    _answer(conn, "nano", None)                            # a model that reports no certainty
    _answer(conn, "nano", None)
    _pass(conn, "local", "slow")
    _pass(conn, "local", "unsure")
    _pass(conn, "google", "failed")
    conn.commit()
    r = _figs(db, "all")
    assert r["local"] == {"answered": 3, "share": 50, "certainty": 73, "passed": 2}
    assert r["google"]["answered"] == 1 and r["google"]["certainty"] == 90 and r["google"]["passed"] == 1
    assert r["nano"]["answered"] == 2 and r["nano"]["certainty"] is None, "a dash, not a made-up figure"
    assert sum(v["share"] for v in r.values() if v["share"] is not None) == 100
    assert r["perplexity"] == {"answered": None, "share": None, "certainty": None, "passed": None}, "nothing in the window: a dash in all four"


def test_a_model_that_was_only_passed_on_shows_zero_answered(tmp_path):
    db, conn = _db(tmp_path)
    _answer(conn, "local", 0.9)
    _pass(conn, "typesafe", "slow")
    conn.commit()
    r = _figs(db, "all")
    assert r["typesafe"] == {"answered": 0, "share": 0, "certainty": None, "passed": 1}


def test_the_three_windows_follow_the_row_times(tmp_path):
    db, conn = _db(tmp_path)
    _answer(conn, "local", 0.9, age=600)                   # ten minutes ago: in all three
    _answer(conn, "local", 0.9, age=3 * 3600)              # three hours ago: not in the last hour (today only when it is not just after midnight)
    _answer(conn, "local", 0.9, age=10 * 86400)            # ten days ago: all time only
    _pass(conn, "local", "slow", age=10 * 86400)
    conn.commit()
    assert _figs(db, "hour")["local"]["answered"] == 1
    assert _figs(db, "all")["local"]["answered"] == 3 and _figs(db, "all")["local"]["passed"] == 1
    assert _figs(db, "hour")["local"]["passed"] == 0
    now = time.time()
    t = time.localtime(now)
    midnight = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 0, 0, 0, 0, 0, -1))
    assert decision_stats.window_start("today", now, midnight) == midnight and decision_stats.window_start("all", now, midnight) == 0.0
    assert decision_stats.window_start("hour", now, midnight) == now - 3600.0
    assert _figs(db, "today")["local"]["answered"] == (2 if now - midnight > 3 * 3600 else 1)


def test_an_old_history_file_is_upgraded_in_place_and_a_missing_one_gives_dashes(tmp_path):
    db = str(tmp_path / "old.db")
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE decision_log (ts REAL NOT NULL, confidence REAL, asked INTEGER NOT NULL, answered_by TEXT)")
    conn.execute("CREATE TABLE speed_history (model TEXT, provider TEXT, ts REAL, elapsed REAL, success INTEGER, first_token REAL, out_tokens INTEGER, job TEXT, roles_json TEXT)")
    conn.execute("CREATE TABLE voice_log (ts REAL NOT NULL, seconds REAL NOT NULL, ok INTEGER NOT NULL)")
    conn.commit()
    assert _figs(db, "all")["local"]["answered"] is None, "before the upgrade there is nothing to read: dashes"
    speed_store.prepare(conn)
    names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"decision_answer_log", "decision_pass_log"} <= names
    assert _figs(str(tmp_path / "nothing-here.db"), "all")["local"]["answered"] is None


def test_the_window_name_falls_back_to_today(tmp_path):
    db, _ = _db(tmp_path)
    assert decision_stats.page_figures(db, IDS, "nonsense", time.time(), 0.0)["window"] == "today"


def test_the_route_reads_the_list_in_the_players_order(proxy_module, test_client, monkeypatch):
    monkeypatch.setattr(proxy_module, "ENABLE_SPEED_TRACKING", True)
    proxy_module._init_speed_history_db()
    proxy_module._record_answer("Google Decisions", 0.7)
    proxy_module._record_pass("Perplexity", "slow")
    speed_store.flush()
    d = test_client.get("/config/decisions/stats?window=all").json()
    assert d["window"] == "all" and d["rows"]["google"] == {"answered": 1, "share": 100, "certainty": 70, "passed": 0}
    assert d["rows"]["perplexity"]["passed"] == 1 and set(d["rows"]) == set(proxy_module.decision_handles.settings()["decision_order"])


def test_names_are_turned_into_the_lists_row_ids(proxy_module):
    f = proxy_module._answer_step
    assert [f("local"), f("TypeSafe"), f("Nano-GPT"), f("Google Decisions"), f("Perplexity"), f("Ollama"), f("DeepSeek")] == ["local", "typesafe", "nano", "google", "perplexity", "ollama", "deepseek"]


# ---- what the proxy writes ---------------------------------------------------------------------------------------------------------------------------
def _rows(pm, table):
    speed_store.flush()
    with sqlite3.connect(pm.SPEED_HISTORY_DB) as conn:
        return [r[1:] for r in conn.execute(f"SELECT * FROM {table} ORDER BY ts, rowid")]


@pytest.fixture
def tracked(setup, monkeypatch):      # noqa: F811
    monkeypatch.setattr(setup.pm, "ENABLE_SPEED_TRACKING", True)
    setup.pm._init_speed_history_db()
    return setup


def test_a_sure_local_answer_is_one_answer_and_no_pass(tracked, test_client):
    tracked.stub.answer = AsyncMock(return_value=local_says(0.9, noul=0.8))
    ask(test_client)
    assert _rows(tracked.pm, "decision_answer_log") == [("local", pytest.approx(0.8))] and _rows(tracked.pm, "decision_pass_log") == []


def test_an_unsure_local_answer_passes_and_the_stepper_is_the_answer(tracked, test_client):
    with_nano(tracked)
    tracked.stub.answer = AsyncMock(return_value=local_says(0.39))
    ask(test_client)
    assert _rows(tracked.pm, "decision_answer_log") == [("nano", pytest.approx(0.9))], "its own certainty, not the local 0.39"
    assert _rows(tracked.pm, "decision_pass_log") == [("local", "unsure")]
    assert len(_rows(tracked.pm, "decision_log")) == 1, "the Overview's own log still gets its one row"


def test_a_slow_second_opinion_is_a_pass_and_the_local_answer_stands(tracked, test_client):
    with_nano(tracked)
    tracked.stub.answer = AsyncMock(return_value=local_says(0.3))
    tracked.server.delay = 1.0
    ask(test_client)
    assert _rows(tracked.pm, "decision_pass_log") == [("nano", "slow")]
    assert _rows(tracked.pm, "decision_answer_log") == [("local", pytest.approx(0.3))]


def test_a_local_model_that_was_too_slow_or_failed_is_a_pass_and_a_stopped_one_is_not(tracked, test_client):
    import decision_engine as de
    with_nano(tracked)
    for exc, want in ((de.DecisionTooSlow(0.8), [("local", "slow")]), (de.DecisionError(502, "broken"), [("local", "slow"), ("local", "failed")]), (de.DecisionNotReady(), [("local", "slow"), ("local", "failed")])):
        tracked.stub.answer = AsyncMock(side_effect=exc)
        ask(test_client)
        assert _rows(tracked.pm, "decision_pass_log") == want
    assert [m for m, _ in _rows(tracked.pm, "decision_answer_log")] == ["nano", "nano", "nano"], "the next model gave each final answer"


def test_a_cloud_answer_with_no_certainty_still_counts_as_an_answer(tracked, test_client):
    tracked.pm._record_cloud_decision(REQ["questions"], {"answers": {"pick": {"type": "choice", "choice": "a"}}}, "Perplexity")
    assert _rows(tracked.pm, "decision_answer_log") == [("perplexity", None)]
    assert _rows(tracked.pm, "decision_log") == [], "the Overview's log is unchanged: nothing written without a certainty"
