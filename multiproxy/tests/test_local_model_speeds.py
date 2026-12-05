"""The Speeds tab and the Local models card show each local model's REAL tokens per second (speed_queries.local_model_speeds): the average over the last 20 warm replies
under the model's current setup, the first reply after the engine started skipped, the number from before the last settings change kept next to the new one, setups never
mixed, and "Not enough requests yet" / "Not reported" instead of any estimate. Rows are saved with the setup fingerprint (local_models.note_request); nothing is ever pruned.
"""
import asyncio
import json
import logging
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

import local_engine_settings as eset
import local_models as lm
import speed_queries as sq

log = logging.getLogger("test-local-speeds")
MODEL = "gemma-4-12b"


class Db:
    """Seeds speed_history rows with explicit times, newest last."""

    def __init__(self, path):
        self.path, self.t = path, 1_000_000.0

    def add(self, tps=100.0, *, fp="A", cold=0, ok=1, model=MODEL, provider="Local", elapsed=1.5, timings="auto", prompt_n=200, prompt_ms=100.0, predicted_n=50):
        self.t += 1
        if timings == "auto":
            timings = json.dumps({"tokens_per_second": tps, "predicted_n": predicted_n, "prompt_n": prompt_n, "prompt_ms": prompt_ms}) if tps is not None else None
        with sqlite3.connect(self.path) as c:
            c.execute("INSERT INTO speed_history (ts, model, elapsed, success, provider, timings_json, setup_fp, cold) VALUES (?,?,?,?,?,?,?,?)",
                      (self.t, model, elapsed, ok, provider, timings, fp, cold))

    def many(self, n, tps=100.0, **kw):
        for _ in range(n):
            self.add(tps, **kw)

    def read(self, current="A", model=MODEL):
        return sq.local_model_speeds(self.path, {model: current})[model]


@pytest.fixture
def db(proxy_module):
    return Db(proxy_module.SPEED_HISTORY_DB)


class TestAverage:
    def test_the_average_over_the_last_20_warm_requests(self, db):
        for tps in range(1, 31):
            db.add(float(tps))
        r = db.read()
        assert r["state"] == "ok" and r["requests"] == 20 and r["tokensPerSecond"] == 20.5, "requests 11 to 30 only"

    def test_prompt_speed_and_the_typical_wait(self, db):
        for i in range(6):
            db.add(100.0, prompt_n=1000, prompt_ms=250.0, elapsed=1.0 + i)
        r = db.read()
        assert r["promptTokensPerSecond"] == 4000.0 and r["typicalWaitSeconds"] == 3.5

    def test_the_first_reply_after_a_start_is_skipped(self, db):
        db.add(5.0, cold=1)
        db.many(6, 100.0)
        r = db.read()
        assert r["tokensPerSecond"] == 100.0 and r["requests"] == 6 and r["coldSkipped"] == 1

    def test_a_cold_reply_in_the_middle_is_skipped_too(self, db):
        db.many(3, 100.0)
        db.add(1.0, cold=1)
        db.many(3, 100.0)
        assert db.read()["tokensPerSecond"] == 100.0

    def test_failed_replies_and_other_models_do_not_count(self, db):
        db.many(5, 100.0)
        db.many(4, 1.0, ok=0)
        db.many(4, 1.0, model="other")
        db.many(4, 1.0, provider="Ollama")
        r = db.read()
        assert r["tokensPerSecond"] == 100.0 and r["requests"] == 5


class TestEnoughOrNot:
    def test_fewer_than_5_is_not_enough_and_never_an_estimate(self, db):
        db.many(4, 100.0)
        r = db.read()
        assert r["state"] == "not_enough" and r["requests"] == 4 and "tokensPerSecond" not in r
        db.add(100.0)
        assert db.read()["state"] == "ok"

    def test_a_cold_reply_does_not_make_up_the_five(self, db):
        db.many(4, 100.0)
        db.add(100.0, cold=1)
        assert db.read()["state"] == "not_enough"

    def test_a_model_with_no_replies_at_all(self, db):
        r = db.read()
        assert r["state"] == "not_enough" and r["requests"] == 0 and r["previous"] is None

    def test_a_server_that_reports_no_timing_block_is_not_reported(self, db):
        db.many(6, None)
        r = db.read()
        assert r["state"] == "not_reported" and "tokensPerSecond" not in r

    def test_a_few_replies_without_timings_are_just_not_enough_yet(self, db):
        db.many(3, None)
        assert db.read()["state"] == "not_enough"

    def test_some_replies_with_and_some_without_use_only_the_ones_that_report(self, db):
        db.many(3, None)
        db.many(5, 80.0)
        r = db.read()
        assert r["state"] == "ok" and r["requests"] == 5 and r["tokensPerSecond"] == 80.0

    def test_a_reply_that_wrote_nothing_has_no_speed(self, db):
        db.many(6, 0.0)
        assert db.read()["state"] == "not_reported"

    def test_timing_blocks_in_other_shapes(self):
        assert sq._timing_numbers(json.dumps({"predicted_n": 100, "predicted_ms": 1000, "prompt_n": 10, "prompt_ms": 5})) == (100.0, 10.0, 5.0)
        assert sq._timing_numbers(json.dumps({"tokens_per_second": 50})) == (50.0, 0.0, 0.0)
        for bad in (None, "", "not json", "[]", json.dumps({}), json.dumps({"tokens_per_second": "fast"}), json.dumps({"tokens_per_second": -3})):
            assert sq._timing_numbers(bad) is None


class TestSettingsChange:
    def test_the_new_number_has_the_old_one_next_to_it(self, db):
        db.many(25, 118.0, fp="A")
        db.many(7, 165.0, fp="B")
        r = db.read("B")
        assert r["state"] == "ok" and r["tokensPerSecond"] == 165.0 and r["requests"] == 7
        assert r["previous"] == {"tokensPerSecond": 118.0, "requests": 20} and r["setup"] == "B"

    def test_setups_are_never_mixed(self, db):
        db.many(25, 118.0, fp="A")
        db.many(7, 165.0, fp="B")
        assert db.read("B")["tokensPerSecond"] == 165.0, "not 118 and 165 averaged"
        assert db.read("A")["tokensPerSecond"] == 118.0 and db.read("A")["requests"] == 20

    def test_the_old_number_goes_away_after_20_new_requests(self, db):
        db.many(25, 118.0, fp="A")
        db.many(19, 165.0, fp="B")
        assert db.read("B")["previous"] is not None
        db.add(165.0, fp="B")
        r = db.read("B")
        assert r["requests"] == 20 and r["previous"] is None

    def test_right_after_a_restart_there_is_no_number_yet_but_the_old_one_shows(self, db):
        db.many(25, 118.0, fp="A")
        r = db.read("B")                     # the engine restarted with new settings and has answered nothing yet
        assert r["state"] == "not_enough" and r["requests"] == 0 and r["previous"] == {"tokensPerSecond": 118.0, "requests": 20}

    def test_the_cold_reply_of_the_new_setup_is_skipped_and_not_counted_for_the_old(self, db):
        db.many(10, 118.0, fp="A")
        db.add(7.0, fp="B", cold=1)
        db.many(5, 165.0, fp="B")
        r = db.read("B")
        assert r["tokensPerSecond"] == 165.0 and r["previous"]["tokensPerSecond"] == 118.0

    def test_an_old_setup_with_fewer_than_5_replies_is_not_shown(self, db):
        db.many(3, 118.0, fp="A")
        db.many(6, 165.0, fp="B")
        assert db.read("B")["previous"] is None

    def test_only_the_setup_just_before_is_shown(self, db):
        db.many(8, 50.0, fp="A")
        db.many(8, 118.0, fp="B")
        db.many(8, 165.0, fp="C")
        r = db.read("C")
        assert r["previous"]["tokensPerSecond"] == 118.0

    def test_with_no_running_engine_the_newest_reply_names_the_current_setup(self, db):
        db.many(8, 118.0, fp="A")
        db.many(6, 165.0, fp="B")
        r = db.read(None)
        assert r["setup"] == "B" and r["tokensPerSecond"] == 165.0 and r["previous"]["tokensPerSecond"] == 118.0

    def test_replies_saved_before_setups_were_tracked_are_one_unnamed_setup(self, db):
        db.many(8, 90.0, fp=None)
        r = db.read("A")
        assert r["state"] == "not_enough" and r["previous"] == {"tokensPerSecond": 90.0, "requests": 8}
        assert db.read("")["tokensPerSecond"] == 90.0

    def test_several_models_in_one_read(self, db):
        db.many(6, 100.0)
        db.many(6, 200.0, model="kev-4b")
        out = sq.local_model_speeds(db.path, {MODEL: "A", "kev-4b": "A", "nothing": "A"})
        assert out[MODEL]["tokensPerSecond"] == 100.0 and out["kev-4b"]["tokensPerSecond"] == 200.0 and out["nothing"]["state"] == "not_enough"

    def test_nothing_is_ever_deleted(self, db):
        db.many(60, 100.0)
        db.read()
        with sqlite3.connect(db.path) as c:
            assert c.execute("SELECT COUNT(*) FROM speed_history").fetchone()[0] == 60


class TestFingerprint:
    BASE = dict(eset.DEFAULT_SETTINGS)

    def fp(self, settings=None, override=None, build="b11361", skip=False):
        return eset.setup_fingerprint({**self.BASE, **(settings or {})}, override, build, skip)

    def test_a_setting_that_changes_the_speed_changes_it(self):
        base = self.fp()
        for change in ({"layers": "auto"}, {"ctx": 16384}, {"parallel": 1}, {"flashAttn": "on"}, {"cacheType": "q8_0"}, {"extraArgs": ["--threads", "8"]}, {"fitTargetMb": 3000}):
            assert self.fp(change) != base, change
        assert self.fp(override={"parallel": 1}) != base and self.fp(build="b11400") != base and self.fp(skip=True) != base

    def test_a_label_and_an_override_that_changes_nothing_do_not(self):
        assert self.fp({"preset": "custom"}) == self.fp() and self.fp(override={"parallel": 2}) == self.fp() and self.fp(override={}) == self.fp()
        assert len(self.fp()) == 12

    def test_the_setup_in_plain_words(self):
        assert eset.setup_words(self.BASE, None) == "Default settings · 32,768 memory · 2 at a time"
        assert eset.setup_words({**self.BASE, "preset": "fastest", "parallel": 1}, {"ctx": 16384}) == "Fastest replies · 16,384 memory · 1 at a time"


@pytest.fixture
def svc(tmp_path):
    store = {}
    s = lm.LocalModels(lambda: json.loads(json.dumps(store)), lambda d: (store.clear(), store.update(d)), log, str(tmp_path / "pids.json"),
                       command_builder=lambda exe, m, port, gpu: ["engine", "--port", str(port)], cards_fn=lambda: [])
    s.store = store
    return s


class TestSetupAtLaunch:
    def start(self, svc, tmp_path, monkeypatch, model="m"):
        async def fake_exec(*cmd, **kwargs):
            raise OSError("not a real engine")
        monkeypatch.setattr(lm.hidden_process, "create_subprocess_exec", fake_exec)
        svc.set_folder(str(tmp_path / "models"))
        m = lm.Installed(model, model, False, tmp_path / "m.gguf", None, 1)
        srv = lm.Server(model)
        asyncio.run(svc._launch(srv, m, tmp_path / "llama-server"))
        return srv

    def test_the_engine_remembers_the_setup_it_started_with(self, svc, tmp_path, monkeypatch):
        svc.engine_settings.save("local", {"parallel": 1, "preset": "fastest"}, {"m": {"ctx": 16384}}, lm.LLAMA_CPP_BUILD)
        srv = self.start(svc, tmp_path, monkeypatch)
        assert srv.setup_fp and srv.setup_text == "Fastest replies · 16,384 memory · 1 at a time" and srv.served == 0

    def test_a_save_only_counts_once_the_model_restarts(self, svc, tmp_path, monkeypatch):
        srv = self.start(svc, tmp_path, monkeypatch)
        old = srv.setup_fp
        srv.state = "running"
        svc.servers["m"] = srv
        svc.engine_settings.save("local", {"parallel": 1}, None, lm.LLAMA_CPP_BUILD)
        assert svc.current_setup("m")[0] == old, "still measuring the engine that is running"
        srv.state = "stopped"
        assert svc.current_setup("m")[0] != old, "stopped: what the next start would use"

    def test_the_first_successful_reply_is_cold_and_a_failed_one_does_not_use_it_up(self, svc):
        svc.servers["m"] = lm.Server("m", setup_fp="abc", setup_text="x")
        assert svc.note_request("m", False) == {"setup_fp": "abc", "cold": 1}
        assert svc.note_request("m", True) == {"setup_fp": "abc", "cold": 1}
        assert svc.note_request("m", True) == {"setup_fp": "abc", "cold": 0}
        svc.servers["m"].served = 0
        assert svc.note_request("M", True)["cold"] == 1, "the model name's case does not matter"

    def test_a_model_this_program_did_not_start_gets_no_setup(self, svc):
        assert svc.note_request("nope", True) == {}
        svc.servers["x"] = lm.Server("x")
        assert svc.note_request("x", True) == {}


@pytest.mark.asyncio
class TestRecordedAndShown:
    @pytest.fixture
    def client(self, proxy_module):
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=proxy_module.app), base_url="http://t", timeout=30)

    async def reply(self, pm, tps, model=MODEL, success=True):
        import request_facts
        rec = request_facts.begin("t-" + str(tps), "/v1/chat/completions")
        if tps is not None:
            rec.note_timings({"timings": {"predicted_n": 40, "predicted_ms": 40 / tps * 1000, "prompt_n": 100, "prompt_ms": 50.0}})
        await pm._record_speed(model, 2.0, success, provider="Local", out_tokens=40)

    async def test_every_local_reply_is_saved_with_its_setup_and_cold_flag_and_the_tab_reads_it(self, proxy_module, client):
        pm = proxy_module
        pm.local_svc.servers[MODEL] = lm.Server(MODEL, state="running", setup_fp="fp1", setup_text="Fastest replies · 32,768 memory · 1 at a time")
        pm.local_svc.installed = lambda: [SimpleNamespace(id=MODEL, name="Gemma 4 12B", model_name="local/" + MODEL)]
        await self.reply(pm, 10.0)                              # the cold one
        for _ in range(6):
            await self.reply(pm, 165.0)
        with sqlite3.connect(pm.SPEED_HISTORY_DB) as c:
            rows = c.execute("SELECT setup_fp, cold FROM speed_history WHERE model = ? ORDER BY ts, rowid", (MODEL,)).fetchall()
        assert rows == [("fp1", 1)] + [("fp1", 0)] * 6
        data = (await client.get("/config/local-models/speeds")).json()
        m = data["models"][0]
        assert m["id"] == MODEL and m["name"] == "Gemma 4 12B" and m["state"] == "ok" and m["requests"] == 6 and round(m["tokensPerSecond"]) == 165
        assert m["setupWords"] == "Fastest replies · 32,768 memory · 1 at a time" and m["previous"] is None

    async def test_after_a_settings_change_the_old_number_is_next_to_the_new_one(self, proxy_module, client):
        pm = proxy_module
        pm.local_svc.installed = lambda: [SimpleNamespace(id=MODEL, name="Gemma", model_name="local/" + MODEL)]
        pm.local_svc.servers[MODEL] = lm.Server(MODEL, state="running", setup_fp="old", setup_text="a")
        for _ in range(8):
            await self.reply(pm, 118.0)
        pm.local_svc.servers[MODEL] = lm.Server(MODEL, state="running", setup_fp="new", setup_text="b")
        for _ in range(4):
            await self.reply(pm, 165.0)
        m = (await client.get("/config/local-models/speeds")).json()["models"][0]
        assert m["state"] == "not_enough" and m["previous"]["tokensPerSecond"] == 118.0, "the first of the four was cold: three warm replies is not enough"
        for _ in range(2):
            await self.reply(pm, 165.0)
        m = (await client.get("/config/local-models/speeds")).json()["models"][0]
        assert m["state"] == "ok" and round(m["tokensPerSecond"]) == 165 and m["previous"]["tokensPerSecond"] == 118.0

    async def test_a_server_with_no_timing_block_says_not_reported(self, proxy_module, client):
        pm = proxy_module
        pm.local_svc.installed = lambda: [SimpleNamespace(id=MODEL, name="Gemma", model_name="local/" + MODEL)]
        pm.local_svc.servers[MODEL] = lm.Server(MODEL, state="running", setup_fp="x", setup_text="a")
        for _ in range(8):
            await self.reply(pm, None)
        assert (await client.get("/config/local-models/speeds")).json()["models"][0]["state"] == "not_reported"

    async def test_no_models_installed(self, proxy_module, client):
        proxy_module.local_svc.installed = lambda: []
        assert (await client.get("/config/local-models/speeds")).json() == {"models": []}

    async def test_the_other_providers_rows_carry_no_setup(self, proxy_module):
        import request_facts
        request_facts.begin("t-x", "/v1/chat/completions")
        await proxy_module._record_speed("gpt-x", 1.0, True, provider="OpenAI", out_tokens=3)
        with sqlite3.connect(proxy_module.SPEED_HISTORY_DB) as c:
            assert c.execute("SELECT setup_fp, cold FROM speed_history WHERE model = 'gpt-x'").fetchone() == (None, None)

    async def test_the_largest_prompt_recorder_sees_a_local_model_saved_under_its_bare_name(self, proxy_module):
        import request_facts
        rec = request_facts.begin("t-peak", "/v1/chat/completions")
        rec.tokens_in = 7000
        await proxy_module._record_speed("zz-bare-name", 1.0, True, provider="Local", out_tokens=3)
        assert proxy_module.local_svc.prompt_peaks.peak("zz-bare-name") == 7000

