"""The player's own speed, shown instead of numbers from our test PC (2026-11-21): a Breeze way of running shows "On your PC: about N seconds for a short line" once the player's
OWN real lines have measured it (the first short line after a start is the warm-up and is dropped), and Benchmarks shows "Last run on your PC: N minutes per model" from the
player's own finished runs (none on the first run). Nothing is measured on our side and nothing is sent anywhere."""
import benchmarks_tab
import benchmarks_ui
import voice_engine as ve
from tests.voice_helpers import make_engine


def breeze_engine(tmp_path, take="standard"):
    engine, _src, _store = make_engine(tmp_path)
    engine.model_key = "breeze"
    engine.take_key = take
    return engine


def test_with_no_line_yet_there_is_no_own_time_and_the_card_has_only_the_speed_word(tmp_path):
    engine = breeze_engine(tmp_path)
    rows = {t["key"]: t for t in engine.takes_info()}
    assert all(t["ownSeconds"] is None for t in rows.values())
    assert [rows[k]["speed"] for k in ("quickest", "more", "standard", "most")] == ["Fastest", "Fast", "Moderate", "Slowest"]


def test_the_first_short_line_is_the_warm_up_and_is_not_shown_the_second_shows_the_time(tmp_path):
    engine = breeze_engine(tmp_path)
    engine.note_line_done(900.0, 0.3)             # 3.0 s of speech, took 0.9 s: the first one after a start (warm-up): dropped
    assert engine.own_seconds("standard") is None
    engine.note_line_done(800.0, 0.4)             # 2.0 s of speech
    assert engine.own_seconds("standard") == 0.8
    assert {t["key"]: t["ownSeconds"] for t in engine.takes_info()}["standard"] == 0.8
    assert engine.own_seconds("most") is None      # another way of running keeps its own


def test_only_a_short_real_line_counts(tmp_path):
    engine = breeze_engine(tmp_path)
    engine.note_line_done(300.0, 1.0)              # 0.3 s of speech: MultiProxy's own "Hm." that prepares a clip: ignored, and it does not use up the warm-up drop
    engine.note_line_done(2000.0, 0.1)             # 20 s of speech: not a short line
    assert engine.own_seconds("standard") is None
    engine.note_line_done(1000.0, 0.5)             # the first short line: dropped
    engine.note_line_done(1200.0, 0.5)
    assert engine.own_seconds("standard") == 1.2


def test_the_middle_of_the_last_ten_is_shown_and_it_is_kept_for_the_next_start(tmp_path):
    engine = breeze_engine(tmp_path)
    engine.note_line_done(500.0, 0.25)
    for ms in (700, 900, 800, 1000, 600, 4000, 650, 720, 880, 760, 810, 950):
        engine.note_line_done(float(ms), 0.4)
    kept = engine._read_state()["own_times"]["breeze/standard"]
    assert len(kept) == ve.OWN_TIMES_KEPT == 10 and kept[-1] == 950
    assert engine.own_seconds("standard") == sorted(kept)[len(kept) // 2] / 1000.0 or engine.own_seconds("standard") == round(sorted(kept)[len(kept) // 2] / 1000.0, 1)
    again = ve.VoiceEngine(engine._folder_fn, engine.store, builds=engine.builds, model=engine.model)
    again.model_key = "breeze"
    assert again.own_seconds("standard") == engine.own_seconds("standard")


def test_a_voice_with_nothing_to_choose_keeps_no_time(tmp_path):
    engine, _src, _store = make_engine(tmp_path)         # Higgs: no ways of running
    engine.note_line_done(800.0, 0.4)
    engine.note_line_done(800.0, 0.4)
    assert "own_times" not in engine._read_state()


# ---- Benchmarks: the player's own last run ------------------------------------------------------------------------------------------------
def test_last_run_minutes_is_the_players_own_latest_finished_run_per_device():
    runs = [{"status": "completed", "started_epoch_s": 1000, "ended_epoch_s": 1000 + 7 * 60 + 20, "device": {"kind": "this"}},
            {"status": "completed", "started_epoch_s": 500, "ended_epoch_s": 500 + 20 * 60, "device": {"kind": "this"}},      # older: not used
            {"status": "failed", "started_epoch_s": 2000, "ended_epoch_s": 2100, "device": {"kind": "this"}},                  # not finished: not used
            {"status": "completed", "started_epoch_s": 3000, "ended_epoch_s": 3010, "device": {"kind": "courier", "id": "den"}},   # under a minute: at least 1
            {"status": "running", "started_epoch_s": 4000, "ended_epoch_s": None, "device": {"kind": "this"}}]
    assert benchmarks_tab.last_run_minutes(runs) == {"this": 7, "den": 1}
    assert benchmarks_tab.last_run_minutes([]) == {}


def test_the_benchmarks_words_promise_no_minutes_of_ours():
    js = benchmarks_ui.BENCHMARKS_JS if hasattr(benchmarks_ui, "BENCHMARKS_JS") else "".join(str(v) for v in vars(benchmarks_ui).values() if isinstance(v, str) and "BM_WORDS" in v)
    assert "Expect about 6 minutes" not in js and "rows.length * 12" not in js
    assert "Last run took ' + n + (n === 1 ? ' minute' : ' minutes') + ' per model.'" in js          # (the player's own measured time, Gemini 2026-12-04)
    assert "This takes a little while per model. Loading, running the steady test, and letting your PC cool down all add to the wait." in js
