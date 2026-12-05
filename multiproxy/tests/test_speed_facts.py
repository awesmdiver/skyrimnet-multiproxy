"""The facts saved with every request for later (the device, the setting, the context size, the word count, the task kind, the graphics memory, the checks): each is written and read back, an old
history file upgrades in place and its old rows read as unknown, and nothing that holds text is kept."""
import json
import sqlite3
from types import SimpleNamespace

import pytest

import context_windows
import speed_record
import speed_store
from tests.test_routing import chat, env, rows, set_routes  # noqa: F401  (the fixture and helpers that run a real request)

NEW_COLUMNS = ("device_id", "device_name", "ctx_size", "ctx_max", "thinking", "quant", "out_words", "task_kind", "request_kind", "gpu_used_mb", "gpu_total_mb", "facts_json")


@pytest.mark.asyncio
async def test_a_real_request_saves_its_device_task_kind_request_kind_and_word_count_and_no_text(env):
    set_routes(env, {"memory": {"ais": ["lmstudio/good-1"]}})
    env.pm.gpu_monitor_svc._cache = (0.0, SimpleNamespace(used_mb=9000, total_mb=32000))        # the reading the memory guard already keeps
    r = await env.client.post("/v1/chat/completions", json=chat("job/memory"))
    assert r.status_code == 200
    speed_store.flush()
    row = rows(env)[-1]
    assert row["task_kind"] == "memory" and row["request_kind"] == "chat"
    assert row["device_id"] == env.pm.other_pcs.short_hostname().lower() and row["device_name"] == env.pm.other_pcs.short_hostname(), "LM Studio runs on this device"
    assert row["out_words"] == len("answer from good-1".split())
    assert (row["gpu_used_mb"], row["gpu_total_mb"]) == (9000, 32000)
    assert row["thinking"] is None, "nothing was asked of thinking"
    assert row["ctx_max"] is None, "an id the table does not know gives a dash, never a guess"
    assert "hello" not in json.dumps({k: v for k, v in row.items()}, default=str), "nothing from the prompt is kept"
    assert row["facts_json"] is None or isinstance(json.loads(row["facts_json"]), dict)


@pytest.mark.asyncio
async def test_the_failed_first_choice_row_has_the_facts_too_and_the_word_count_only_when_there_was_a_reply(env):
    set_routes(env, {"memory": {"ais": ["lmstudio/boom-1", "lmstudio/good-1"]}})
    await env.client.post("/v1/chat/completions", json=chat("job/memory"))
    speed_store.flush()
    failed = [r for r in rows(env) if not r["success"]][-1]
    assert failed["task_kind"] == "memory" and failed["device_id"] and failed["out_words"] is None


def test_an_old_history_file_gets_every_new_column_and_the_checks_table_and_its_old_rows_read_as_unknown(tmp_path, monkeypatch, proxy_module):
    path = str(tmp_path / "old.db")
    with sqlite3.connect(path) as c:
        c.execute("CREATE TABLE speed_history (ts REAL NOT NULL, model TEXT NOT NULL, elapsed REAL NOT NULL, success INTEGER NOT NULL)")
        c.execute("INSERT INTO speed_history VALUES (1.0, 'm', 1.0, 1)")
        c.execute("CREATE TABLE voice_log (ts REAL NOT NULL, seconds REAL NOT NULL, ok INTEGER NOT NULL)")
        c.execute("INSERT INTO voice_log VALUES (1.0, 2.0, 1)")
    monkeypatch.setattr(proxy_module, "SPEED_HISTORY_DB", path)
    proxy_module._init_speed_history_db()
    with sqlite3.connect(path) as c:
        cols = {r[1] for r in c.execute("PRAGMA table_info(speed_history)")}
        vcols = {r[1] for r in c.execute("PRAGMA table_info(voice_log)")}
        tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        old = c.execute("SELECT " + ", ".join(NEW_COLUMNS) + " FROM speed_history").fetchone()
        oldv = c.execute("SELECT device_id, take, facts_json FROM voice_log").fetchone()
    assert set(NEW_COLUMNS) <= cols and {"device_id", "device_name", "voice_model", "take", "facts_json"} <= vcols and "service_checks" in tables
    assert old == (None,) * len(NEW_COLUMNS) and oldv == (None, None, None)
    rec = speed_record.shared_record(path, "all", now=100.0)
    assert rec["entries"][0]["measures"]["attempts"]["value"] == 1, "the pages still read an old row"


def test_words_are_counted_across_the_pieces_a_stream_arrives_in(proxy_module):
    wc = proxy_module._WordCounter()
    for piece in ("Hel", "lo wor", "ld, how ", "are", " you"):
        wc.add(piece)
    assert wc.words == 5
    event = 'data: {"choices":[{"delta":{"content":"Hi there"}}]}'
    assert proxy_module._stream_event_facts(event) == (8, None, "Hi there")
    assert proxy_module._stream_event_facts("data: [DONE]") == (0, None, "")


def test_the_task_kind_is_one_of_a_few_steady_words(proxy_module):
    t = proxy_module._task_kind
    assert [t(k) for k in ("dialogue", "action_evaluation", "decisions", "memory", "vision", "combat", "other", None)] == ["dialogue", "action", "decision", "memory", "vision", "other", "other", None]


def test_a_cloud_models_largest_prompt_comes_from_the_table_and_an_unknown_one_is_unknown():
    assert context_windows.max_tokens("claude-sonnet-5-5") == 200_000 and context_windows.max_tokens("gemini-2.5-pro") == 1_048_576
    assert context_windows.max_tokens("my-own-model") is None and context_windows.max_tokens(None) is None


def test_a_local_models_readable_setup_has_its_context_size_and_quantisation_name(proxy_module, tmp_path):
    svc = proxy_module.local_svc
    facts = svc.setup_facts_of(SimpleNamespace(id="zzz-test-model", path=tmp_path / "Qwen3-8B-Q4_K_M.gguf"))
    assert facts["quant"] == "Q4_K_M" and isinstance(facts["ctx"], int) and facts["ctx"] > 0 and "parallel" in facts
    assert svc.setup_facts_of(SimpleNamespace(id="zzz", path=tmp_path / "plain-model.gguf"))["quant"] is None
    assert svc.facts_of_server("never-started") == {}


def test_checks_are_written_on_a_change_and_now_and_then_never_on_every_poll(proxy_module, monkeypatch):
    monkeypatch.setattr(proxy_module, "ENABLE_SPEED_TRACKING", True)
    monkeypatch.setattr(proxy_module, "_last_check", {})
    proxy_module._note_service_checks([("provider:Claude", None, "Ready", "Claude (cloud)"), ("machine:laptop", "laptop", "Online", None)])
    proxy_module._note_service_checks([("provider:Claude", None, "Ready", "Claude (cloud)")])                       # nothing changed: not written again
    proxy_module._note_service_checks([("provider:Claude", None, "Failing", "Claude (cloud)")])                     # it changed: written
    speed_store.flush()
    with sqlite3.connect(proxy_module.SPEED_HISTORY_DB) as c:
        got = c.execute("SELECT service_id, device_id, state, note FROM service_checks ORDER BY ts, rowid").fetchall()
    assert got == [("provider:Claude", None, "Ready", "Claude (cloud)"), ("machine:laptop", "laptop", "Online", None), ("provider:Claude", None, "Failing", "Claude (cloud)")]
    monkeypatch.setattr(proxy_module, "CHECK_REWRITE_SECONDS", -1)
    proxy_module._note_service_checks([("provider:Claude", None, "Failing", "Claude (cloud)")])                     # a steady state is written again after a while
    speed_store.flush()
    with sqlite3.connect(proxy_module.SPEED_HISTORY_DB) as c:
        assert c.execute("SELECT COUNT(*) FROM service_checks").fetchone()[0] == 4


def test_a_spoken_line_saves_its_device_voice_model_and_take(proxy_module, monkeypatch):
    monkeypatch.setattr(proxy_module, "ENABLE_SPEED_TRACKING", True)
    fake = SimpleNamespace(status=lambda: {"model": "breeze", "take": "natural", "pc": ""}, emotion_strength=60)
    monkeypatch.setattr(proxy_module.voice_handles, "routed", fake, raising=False)
    proxy_module._record_voice_line(3.0, True, 0.5, 2.0, 4.0, 40)
    speed_store.flush()
    with sqlite3.connect(proxy_module.SPEED_HISTORY_DB) as c:
        row = c.execute("SELECT device_id, device_name, voice_model, take, facts_json FROM voice_log ORDER BY ts DESC, rowid DESC LIMIT 1").fetchone()
    assert row[2:4] == ("breeze", "natural") and row[0] == proxy_module.other_pcs.short_hostname().lower() and json.loads(row[4]) == {"emotionStrength": 60}
