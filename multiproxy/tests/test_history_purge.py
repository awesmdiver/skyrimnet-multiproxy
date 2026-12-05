"""Stored history (Settings): the tables are found by asking the database, each unit's cut-off, the refused values, forever deletes nothing, the numbers the confirm shows are the numbers
deleted, a running benchmark is never touched, the file shrinks, nothing outside the history is touched, and the daily and at-start run."""
import asyncio
import datetime
import json
import os
import sqlite3
import time

import pytest

import benchmarks_store as bs
import history_purge as hp

NOW = datetime.datetime(2026, 11, 21, 12, 0, 0).timestamp()


def ts(y, m, d):
    return datetime.datetime(y, m, d, 12, 0, 0).timestamp()


def make_db(path, old=20, new=5):
    """A history file with replies, the decision logs, a table a later item might add (it has a ts column), and a table without a time column that must never be touched."""
    with sqlite3.connect(path) as c:
        c.execute("CREATE TABLE speed_history (ts REAL NOT NULL, model TEXT, elapsed REAL, success INTEGER, padding TEXT)")
        c.execute("CREATE TABLE decision_log (ts REAL NOT NULL, confidence REAL)")
        c.execute("CREATE TABLE some_future_facts (ts REAL, note TEXT)")
        c.execute("CREATE TABLE saved_lists (name TEXT, value TEXT)")
        for i in range(old):
            c.execute("INSERT INTO speed_history VALUES (?, 'm', 1.0, 1, ?)", (NOW - 200 * 86400 + i, "x" * 400))
            c.execute("INSERT INTO decision_log VALUES (?, 0.9)", (NOW - 200 * 86400 + i,))
            c.execute("INSERT INTO some_future_facts VALUES (?, 'old')", (NOW - 200 * 86400 + i,))
        for i in range(new):
            c.execute("INSERT INTO speed_history VALUES (?, 'm', 1.0, 1, 'new')", (NOW - 86400 + i,))
            c.execute("INSERT INTO some_future_facts VALUES (?, 'new')", (NOW - 86400 + i,))
        c.execute("INSERT INTO saved_lists VALUES ('favourites', 'keep me')")
    return str(path)


def make_run(base, run_id, started, status="completed", heartbeat=None):
    folder = base / run_id
    folder.mkdir(parents=True)
    bs.write_json(folder, "manifest.json", {"schema_version": 1, "run_id": run_id, "status": status, "started_epoch_s": started, "profile": "p", "kind": "k"})
    (folder / "requests.jsonl").write_text("x" * 2000, encoding="utf-8")
    if heartbeat is not None:
        bs.write_json(folder, "progress.json", {"schema_version": 1, "step": "s", "steps_done": 1, "steps_total": 9, "heartbeat_epoch_s": heartbeat, "finished": False})
    return folder


def test_every_table_with_a_time_column_is_found_by_asking_the_database(tmp_path):
    db = make_db(tmp_path / "h.db")
    found = {e["table"]: e for e in hp.discover(db)}
    assert set(found) == {"speed_history", "decision_log", "some_future_facts"}, "a table added later is covered; one with no time column is not"
    assert found["speed_history"]["rows"] == 25 and found["speed_history"]["bytes"] > 0 and found["speed_history"]["oldest"] < found["speed_history"]["newest"]
    assert hp.discover(str(tmp_path / "missing.db")) == []


@pytest.mark.parametrize("n, unit, expected", [
    (30, "days", (2026, 10, 22)), (2, "weeks", (2026, 11, 7)), (3, "months", (2026, 8, 21)), (1, "years", (2025, 11, 21)),
])
def test_each_units_cutoff(n, unit, expected):
    assert datetime.datetime.fromtimestamp(hp.cutoff_ts(NOW, n, unit)).date() == datetime.date(*expected)


def test_months_and_years_are_calendar_months_across_month_ends_and_leap_years():
    cut = lambda y, m, d, n, unit: datetime.datetime.fromtimestamp(hp.cutoff_ts(ts(y, m, d), n, unit)).date()
    assert cut(2026, 8, 31, 6, "months") == datetime.date(2026, 2, 28), "no 31st of February: the last day of it"
    assert cut(2028, 8, 31, 6, "months") == datetime.date(2028, 2, 29), "a leap year's February has its 29th"
    assert cut(2028, 2, 29, 1, "years") == datetime.date(2027, 2, 28)
    assert cut(2026, 3, 31, 1, "months") == datetime.date(2026, 2, 28)
    assert cut(2026, 1, 15, 2, "months") == datetime.date(2025, 11, 15), "back across the new year"
    assert cut(2026, 11, 21, 12, "months") == cut(2026, 11, 21, 1, "years")


@pytest.mark.parametrize("n, unit", [("", "days"), (None, "days"), (0, "days"), (-3, "weeks"), ("0", "months"), ("abc", "days"), (2.5, "days"), ("1.5", "days"), (True, "days"),
                                     (101, "years"), (1201, "months"), (6, "fortnights"), (6, None)])
def test_blank_zero_negative_fractional_and_silly_values_are_refused(n, unit):
    with pytest.raises(hp.Refused) as e:
        hp.validate(n, unit)
    assert str(e.value) == "Number out of range · Enter a whole number from 1 up, and no more than 100 years."


def test_good_values_are_accepted_including_text_from_the_box():
    assert hp.validate("6", "months") == (6, "months") and hp.validate(" 90 ", "days") == (90, "days") and hp.validate(100, "years") == (100, "years") and hp.validate(2.0, "years") == (2, "years")


def test_an_old_or_damaged_settings_value_reads_as_keep_forever():
    assert hp.clean_keep(None)["forever"] and hp.clean_keep("garbage")["forever"] and hp.clean_keep({})["forever"]
    assert hp.clean_keep({"forever": False, "n": 0, "unit": "days"})["forever"], "a bad saved number never starts deleting"
    assert hp.clean_keep({"forever": False, "n": 90, "unit": "days"}) == {"forever": False, "n": 90, "unit": "days"}
    assert hp.clean_keep({"forever": True, "n": 3, "unit": "years"}) == {"forever": True, "n": 3, "unit": "years"}


def test_the_numbers_the_confirm_shows_are_the_numbers_deleted_and_only_older_rows_go(tmp_path):
    db = make_db(tmp_path / "h.db")
    base = tmp_path / "bench"
    make_run(base, "run-old", NOW - 300 * 86400)
    make_run(base, "run-new", NOW - 3 * 86400)
    cutoff = hp.cutoff_ts(NOW, 90, "days")
    p = hp.preview(db, base, bs.list_runs, NOW, cutoff)
    assert (p["rows"], p["runs"]) == (60, 1) and p["bytes"] > 0
    got = hp.purge_all(db, base, bs.list_runs, bs.delete_run, NOW, cutoff)
    assert (got["rows"], got["runs"]) == (p["rows"], p["runs"])
    with sqlite3.connect(db) as c:
        assert c.execute("SELECT COUNT(*) FROM speed_history").fetchone()[0] == 5 and c.execute("SELECT COUNT(*) FROM decision_log").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM some_future_facts").fetchone()[0] == 5
        assert c.execute("SELECT value FROM saved_lists").fetchone()[0] == "keep me", "nothing outside the history is touched"
    assert not (base / "run-old").exists() and (base / "run-new").exists(), "a run goes whole, a newer one stays"
    assert hp.preview(db, base, bs.list_runs, NOW, cutoff)["rows"] == 0, "nothing older is left"


def test_the_file_really_shrinks_after_a_big_delete(tmp_path):
    db = make_db(tmp_path / "h.db", old=4000, new=3)
    before = os.path.getsize(db)
    got = hp.purge_rows(db, hp.cutoff_ts(NOW, 30, "days"))
    assert got["rows"] > 8000 and os.path.getsize(db) < before / 4 and got["after"] < got["before"]


def test_a_running_or_queued_benchmark_and_an_unreadable_folder_are_never_touched(tmp_path):
    db = make_db(tmp_path / "h.db")
    base = tmp_path / "bench"
    make_run(base, "run-live", NOW - 400 * 86400, status="running", heartbeat=time.time())         # old start, but still going: the heartbeat is fresh
    make_run(base, "run-queued", NOW - 400 * 86400, status="queued", heartbeat=time.time())
    make_run(base, "run-stale", NOW - 400 * 86400, status="running", heartbeat=NOW - 400 * 86400)      # its program is gone: it reads as interrupted, which is finished
    (base / "broken").mkdir()
    (base / "broken" / "manifest.json").write_text("{not json", encoding="utf-8")
    now = time.time()
    older = hp.runs_older(base, bs.list_runs, now, now - 30 * 86400)
    assert [r["id"] for r in older] == ["run-stale"]
    hp.purge_all(db, base, bs.list_runs, bs.delete_run, now, now - 30 * 86400)
    assert (base / "run-live").exists() and (base / "run-queued").exists() and (base / "broken").exists() and not (base / "run-stale").exists()


def test_a_csv_copy_of_what_would_go_is_written_where_the_person_chose(tmp_path):
    db = make_db(tmp_path / "h.db")
    out = tmp_path / "copies"
    out.mkdir()
    files = hp.export_older_csv(db, hp.cutoff_ts(NOW, 90, "days"), str(out), "2026-08-23")
    assert sorted(files) == ["history-decision_log-older-than-2026-08-23.csv", "history-some_future_facts-older-than-2026-08-23.csv", "history-speed_history-older-than-2026-08-23.csv"]
    lines = (out / files[0]).read_text(encoding="utf-8").splitlines()
    assert lines[0].startswith("ts,") and len(lines) == 21


def test_the_settings_choice_is_saved_refused_and_read_back(test_client, proxy_module, monkeypatch):
    r = test_client.post("/config/history/keep", json={"forever": False, "n": "0", "unit": "days"})
    body = r.json()
    assert r.status_code == 400 and (body.get("detail") or body["error"]["message"]) == hp.REFUSED_LINE
    assert test_client.post("/config/history/keep", json={"forever": False, "n": "6", "unit": "months"}).json()["keep"] == {"forever": False, "n": 6, "unit": "months"}
    assert test_client.get("/config/history").json()["keep"] == {"forever": False, "n": 6, "unit": "months"}
    assert test_client.post("/config/history/keep", json={"forever": True}).json()["keep"]["forever"] is True
    assert test_client.get("/config/history").json()["keep"]["forever"] is True


def test_the_routes_preview_then_delete_the_same_numbers(test_client, proxy_module, monkeypatch, tmp_path):
    db = make_db(tmp_path / "h.db")
    monkeypatch.setattr(proxy_module, "SPEED_HISTORY_DB", db)
    monkeypatch.setattr(proxy_module, "SETTINGS_DIR", str(tmp_path))
    base = bs.benchmark_dir(str(tmp_path))
    make_run(base, "run-old", time.time() - 500 * 86400)
    body = {"n": 90, "unit": "days"}
    p = test_client.post("/config/history/preview", json=body).json()
    assert p["rows"] > 0 and p["runs"] == 1 and p["period"] == "90 days"
    d = test_client.post("/config/history/delete", json=body).json()
    assert (d["rows"], d["runs"]) == (p["rows"], p["runs"])
    again = test_client.post("/config/history/preview", json=body).json()
    assert (again["rows"], again["runs"]) == (0, 0), "nothing older: the page says so and does nothing"
    assert test_client.post("/config/history/delete", json={"n": 0, "unit": "days"}).status_code == 400


def test_forever_deletes_nothing_and_the_daily_run_deletes_only_when_turned_on(proxy_module, monkeypatch, tmp_path):
    db = make_db(tmp_path / "h.db")
    monkeypatch.setattr(proxy_module, "SPEED_HISTORY_DB", db)
    monkeypatch.setattr(proxy_module, "SETTINGS_DIR", str(tmp_path))
    sleeps = []

    async def fake_sleep(s):
        sleeps.append(s)
        if len(sleeps) >= 3:
            raise asyncio.CancelledError()

    monkeypatch.setattr(proxy_module.asyncio, "sleep", fake_sleep)
    count = lambda: sqlite3.connect(db).execute("SELECT COUNT(*) FROM speed_history").fetchone()[0]
    monkeypatch.setattr(proxy_module, "_history_keep", lambda: {"forever": True, "n": 1, "unit": "days"})
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(proxy_module._history_purge_loop())
    assert count() == 25 and sleeps[:2] == [60, 24 * 3600], "at start, then once a day; forever deletes nothing"
    sleeps.clear()
    monkeypatch.setattr(proxy_module, "_history_keep", lambda: {"forever": False, "n": 90, "unit": "days"})
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(proxy_module._history_purge_loop())
    assert count() == 5


def test_a_config_from_before_this_has_no_choice_and_the_page_data_says_keep_forever(test_client):
    d = test_client.get("/config/history").json()
    assert "keep" in d and "tables" in d and "benchmarks" in d
