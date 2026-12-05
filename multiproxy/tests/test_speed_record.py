"""The shared record (speed_record.py), checked against small made-up histories worked out by hand: jobs against attempts, the percentile, first replies since start
kept out, the windows (midnight included), and a kind with no measures. Stand-in rows only."""
import datetime
import itertools
import json
import sqlite3

import pytest

import request_facts
import speed_record
import speed_store

_n = itertools.count()
COLS = ("ts", "model", "elapsed", "success", "first_token", "out_tokens", "out_chars", "fail_reason", "provider", "roles_json", "job", "skipped", "queue_wait", "own_ms", "cold",
        "stand_in", "chain_id", "tokens_in", "cost", "cost_note", "reply_repair", "fail_note", "setup_fp", "in_flight", "job_how")


def make_db(tmp_path, rows=(), voice=()):
    path = str(tmp_path / f"h{next(_n)}.db")
    with sqlite3.connect(path) as c:
        c.execute("CREATE TABLE speed_history (" + ", ".join(f"{k} REAL" if k in ("ts", "elapsed", "first_token", "queue_wait", "own_ms", "cost") else f"{k} INTEGER" if k in ("success", "cold", "out_tokens", "out_chars", "tokens_in", "in_flight") else f"{k} TEXT" for k in COLS) + ")")
        c.execute("CREATE TABLE voice_log (ts REAL NOT NULL, seconds REAL NOT NULL, ok INTEGER NOT NULL)")
        for r in rows:
            d = {"model": "m", "elapsed": 1.0, "success": 1, "provider": "P", "job": "dialogue", **r}
            c.execute("INSERT INTO speed_history (" + ",".join(d) + ") VALUES (" + ",".join("?" * len(d)) + ")", list(d.values()))
        for v in voice:
            c.execute("INSERT INTO voice_log VALUES (?,?,?)", v)
    return path


def jobs_of(tmp_path, rows):
    return speed_record.build_jobs(speed_record.read_rows(make_db(tmp_path, rows), None))


def test_first_choice_fails_and_a_backup_answers_is_one_job(tmp_path):
    jobs = jobs_of(tmp_path, [
        {"ts": 100.0, "chain_id": "a", "provider": "Claude", "model": "opus", "success": 0, "elapsed": 3.0, "fail_reason": "server", "queue_wait": 0.5},
        {"ts": 104.0, "chain_id": "a", "provider": "DeepSeek", "model": "flash", "success": 1, "elapsed": 2.0, "queue_wait": 0.25, "own_ms": 50.0,
         "skipped": json.dumps([["claude/opus", "failed (500)"]])},
    ])
    assert len(jobs) == 1
    j = jobs[0]
    assert (j["attempts"], j["answered"], j["needed_backup"], j["partial"]) == (2, True, True, False)
    assert j["first_choice"] == {"ai": None, "provider": "Claude", "model": "opus"}
    assert j["answerer"]["model"] == "flash"
    assert j["total_s"] == pytest.approx(0.5 + 3.0 + 0.25 + 2.0 + 0.05)           # the failed first attempt's time counts toward the wait
    fig = speed_record.job_figures(jobs)
    assert (fig["jobsHandled"], fig["jobsFailed"], fig["jobsNeededBackup"]) == (1, 0, 1)


def test_no_backup_set_the_failed_job_is_counted_once(tmp_path):
    jobs = jobs_of(tmp_path, [{"ts": 100.0, "chain_id": "a", "success": 0, "elapsed": 4.0, "fail_reason": "timeout"}])
    fig = speed_record.job_figures(jobs)
    assert (fig["jobsHandled"], fig["jobsFailed"], fig["jobsNeededBackup"]) == (1, 1, 0)
    assert fig["typicalWait"]["n"] == 0 and fig["typicalWait"]["value"] is None            # a failed job has no wait to average


def test_a_skipped_first_choice_leaves_no_row_but_still_counts_as_a_backup(tmp_path):
    jobs = jobs_of(tmp_path, [{"ts": 100.0, "chain_id": "a", "provider": "DeepSeek", "model": "flash", "success": 1, "elapsed": 2.0,
                               "skipped": json.dumps([["claude/opus", "too slow"]])}])
    j = jobs[0]
    assert j["needed_backup"] and j["partial"]                                       # the abandoned attempt wrote no row: the total is a lower bound
    assert j["first_choice"]["ai"] == "claude/opus"


def test_a_stand_in_without_a_failed_row_is_a_backup(tmp_path):
    jobs = jobs_of(tmp_path, [{"ts": 100.0, "chain_id": "a", "success": 1, "stand_in": "TypeSafe", "job": "decisions"}])
    assert jobs[0]["needed_backup"] and not jobs[0]["partial"]


def test_the_same_job_twice_is_two_jobs_and_old_rows_are_one_each(tmp_path):
    jobs = jobs_of(tmp_path, [
        {"ts": 100.0, "chain_id": "a", "success": 1},
        {"ts": 101.0, "chain_id": "b", "success": 1},            # SkyrimNet asked again: a new request
        {"ts": 102.0, "chain_id": None, "success": 1},           # from before chain ids existed
        {"ts": 103.0, "chain_id": None, "success": 0},
    ])
    assert len(jobs) == 4
    assert speed_record.job_figures(jobs)["jobsHandled"] == 4


def test_percentile_is_nearest_rank_and_shown_only_with_enough_replies():
    assert speed_record.percentile([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 0.9) == 9
    assert speed_record.percentile([5.0], 0.9) == 5.0
    assert speed_record.percentile([], 0.9) is None
    assert speed_record.median([1, 2, 3, 4]) == 2.5
    few = speed_record._p90([1.0] * 9)
    assert few["value"] is None and few["enough"] is False and few["n"] == 9
    ten = speed_record._p90(list(range(1, 11)))
    assert ten["value"] == 9 and ten["enough"]


def test_cold_starts_stay_out_of_the_typical_figures_and_are_counted_apart(tmp_path):
    rows = [{"ts": 100.0 + i, "provider": "Local", "model": "q", "elapsed": 2.0, "chain_id": f"c{i}"} for i in range(4)]
    rows.append({"ts": 200.0, "provider": "Local", "model": "q", "elapsed": 60.0, "cold": 1, "chain_id": "cold"})
    rec = speed_record.shared_record(make_db(tmp_path, rows), "all", now=300.0)
    m = rec["entries"][0]["measures"]
    assert m["typical_total"]["value"] == 2.0 and m["typical_total"]["n"] == 4
    assert m["cold_starts"]["value"] == 1
    assert m["attempts"]["value"] == 5
    assert rec["jobs"]["coldStarts"] == 1


def test_dialogue_within_ten_seconds_counts_the_whole_job(tmp_path):
    jobs = jobs_of(tmp_path, [
        {"ts": 100.0, "chain_id": "a", "elapsed": 9.0, "queue_wait": 0.5, "own_ms": 100.0},         # 9.6 s: within
        {"ts": 110.0, "chain_id": "b", "elapsed": 9.5, "queue_wait": 1.0, "own_ms": 100.0},         # 10.6 s: the service alone was within, the job was not
        {"ts": 120.0, "chain_id": "c", "elapsed": 1.0, "job": "memory"},                           # not a dialogue line
        {"ts": 130.0, "chain_id": "d", "elapsed": 1.0, "success": 0},                              # not answered: not counted either way
    ])
    d = speed_record.job_figures(jobs)["dialogue"]
    assert (d["jobs"], d["within"], d["limitSeconds"]) == (2, 1, 10.0)


def test_stages_add_up_and_wait_is_the_service_alone(tmp_path):
    rows = [{"ts": 100.0 + i, "provider": "A", "model": "m", "elapsed": 5.0, "first_token": 2.0, "queue_wait": 1.0, "own_ms": 200.0, "chain_id": f"c{i}"} for i in range(3)]
    m = speed_record.shared_record(make_db(tmp_path, rows), "all", now=300.0)["entries"][0]["measures"]
    q, s, w, r = (m[k]["value"] for k in ("stage_queue", "stage_sending", "typical_wait", "stage_receiving"))
    assert (q, s, w, r) == (1.0, 0.2, 2.0, 3.0)
    assert q + s + w + r == pytest.approx(1.0 + 0.2 + 5.0)                           # queue + own + the service's whole time


def test_windows_including_midnight():
    now = datetime.datetime(2026, 11, 21, 15, 30).timestamp()
    midnight = datetime.datetime(2026, 11, 21, 0, 0).timestamp()
    assert speed_record.window_start("hour", now) == now - 3600
    assert speed_record.window_start("today", now) == midnight
    assert speed_record.window_start("today", midnight) == midnight                   # exactly at midnight: today has just begun
    just_after = midnight + 1
    assert speed_record.window_start("today", just_after) == midnight
    assert speed_record.window_start("7d", now) == now - 7 * 86400
    assert speed_record.window_start("30d", now) == now - 30 * 86400
    assert speed_record.window_start("all", now) is None
    with pytest.raises(ValueError):
        speed_record.window_start("year", now)


def test_window_filters_rows(tmp_path):
    now = datetime.datetime(2026, 11, 21, 15, 30).timestamp()
    midnight = datetime.datetime(2026, 11, 21, 0, 0).timestamp()
    rows = [{"ts": midnight - 10, "chain_id": "yesterday"}, {"ts": midnight + 10, "chain_id": "today"}, {"ts": now - 60, "chain_id": "recent"}, {"ts": now - 7200, "chain_id": "two-hours"}]
    db = make_db(tmp_path, rows)
    counts = {w: speed_record.shared_record(db, w, now=now)["jobs"]["jobsHandled"] for w in speed_record.WINDOWS}
    assert counts == {"hour": 1, "today": 3, "7d": 4, "30d": 4, "all": 4}


def test_a_kind_with_no_measures_still_gets_an_entry_and_nothing_is_invented(tmp_path):
    entry = speed_record.voice_entry(make_db(tmp_path), None, "Voice (Breeze)", "This device")
    assert entry["kind"] == "voice" and entry["measures"]["typical_total"]["value"] is None and entry["measures"]["attempts"]["value"] == 0
    assert "typical_wait" not in entry["measures"]                                  # a voice has no first word to wait for
    # a model whose kind lists no measures (speech to text, other) keeps its entry with an empty measure set
    assert all("speech to text" not in d["kinds"] for d in speed_record.MEASURE_DEFINITIONS)
    assert speed_record.KINDS == ("text", "voice", "decisions", "speech to text", "other")


def test_voice_entry_uses_the_voice_log(tmp_path):
    voice = [(100.0 + i, 5.0 + i, 1) for i in range(10)] + [(200.0, 9.0, 0)]
    e = speed_record.voice_entry(make_db(tmp_path, voice=voice), None, "Voice (Breeze)", "MSI", "running")
    m = e["measures"]
    assert (m["attempts"]["value"], m["succeeded"]["value"]) == (11, 10)
    assert m["p90_total"]["value"] == 13.0 and m["p90_total"]["n"] == 10


def test_entries_are_per_provider_and_model_and_kinds_are_told_apart(tmp_path):
    rows = [{"ts": 100.0, "provider": "MSI", "model": "MSI/qwen", "chain_id": "a"}, {"ts": 101.0, "provider": "Area-51", "model": "Area-51/qwen", "chain_id": "b"},
            {"ts": 102.0, "provider": "Local decision model", "model": "local/decisions", "roles_json": '["Decisions"]', "job": None, "chain_id": "c"}]
    entries = speed_record.shared_record(make_db(tmp_path, rows), "all", now=300.0)["entries"]
    assert len(entries) == 3 and len({e["id"] for e in entries}) == 3
    assert {e["kind"] for e in entries} == {"text", "decisions"}
    assert all(set(e) >= {"id", "name", "kind", "provider", "where", "status", "checkedAt", "jobs", "measures"} for e in entries)


def test_evidence_age_and_words_are_marked_as_estimates(tmp_path):
    rows = [{"ts": 100.0 + i, "provider": "A", "model": "m", "elapsed": 3.0, "first_token": 1.0, "out_chars": 400, "chain_id": f"c{i}"} for i in range(3)]
    rows.append({"ts": 500.0, "provider": "A", "model": "m", "success": 0, "elapsed": 1.0, "chain_id": "z"})
    m = speed_record.shared_record(make_db(tmp_path, rows), "all", now=600.0)["entries"][0]["measures"]
    assert m["last_request"]["value"] == 500.0 and m["last_reply"]["value"] == 102.0
    assert m["words_per_second"]["estimated"] is True and m["words_per_second"]["value"] == pytest.approx(400 / 4 / 2 * 0.75)


def test_definitions_say_how_each_figure_is_made():
    d = speed_record.definitions()
    ids = [m["id"] for m in d["measures"]]
    assert len(ids) == len(set(ids))
    for m in d["measures"] + d["jobMeasures"]:
        assert m["label"] and m["unit"] and m["how"] and m["source"] and m["kinds"] and "minReplies" in m and "lowerIsBetter" in m
    assert {m["id"]: m["minReplies"] for m in d["measures"]}["p90_total"] == 10


def test_every_attempt_of_a_request_shares_the_chain_id():
    rec = request_facts.begin("abcd1234", "/v1/chat/completions", "chat")
    import multiproxy
    assert multiproxy._routing_columns()["chain_id"] == "abcd1234"
    request_facts.CURRENT.set(None)
    assert multiproxy._routing_columns() == {}


def test_an_old_history_file_gets_the_chain_id_column(tmp_path, monkeypatch):
    import multiproxy
    path = str(tmp_path / "old.db")
    with sqlite3.connect(path) as c:
        c.execute("CREATE TABLE speed_history (ts REAL NOT NULL, model TEXT NOT NULL, elapsed REAL NOT NULL, success INTEGER NOT NULL)")
        c.execute("INSERT INTO speed_history VALUES (1.0, 'm', 1.0, 1)")
    monkeypatch.setattr(multiproxy, "SPEED_HISTORY_DB", path)
    multiproxy._init_speed_history_db()
    with sqlite3.connect(path) as c:
        cols = {r[1] for r in c.execute("PRAGMA table_info(speed_history)")}
    assert {"chain_id", "queue_wait", "own_ms"} <= cols
    jobs = speed_record.build_jobs(speed_record.read_rows(path, None))
    assert len(jobs) == 1 and jobs[0]["answered"]                                    # the old row is a job of its own


def test_speed_store_import_is_the_real_reader():
    assert speed_store.reader is not None
