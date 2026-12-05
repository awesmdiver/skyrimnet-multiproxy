"""The labelled decision test set and its scorer (2026-11-24): the set is well formed, and the scorer scores stand-in models the way it should."""
import json
import random
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import decision_scorer as ds

DATA = ds.load_set()
CASES = DATA["cases"]
KEY = lambda state, q: json.dumps([state, q], sort_keys=True)
BY_REQUEST = {KEY(*ds.request_of(c)): c for c in CASES}


def answer_for(case, pick):
    """The reply body for one case where `pick` is the answer to give: an option key, "yes"/"no", or a level number."""
    t = case["question"]["type"]
    if t == "choice":
        return {"q": {"choice": pick, "confidence": 0.9, "probabilities": {pick: 0.9}}}
    if t == "noul":
        return {"q": {"noul": 0.95 if pick == "yes" else 0.05}}
    return {"q": {"score": pick}}


def stand_in(chooser):
    def ask(state, questions):
        case = BY_REQUEST[KEY(state, questions)]
        return 200, {"answers": answer_for(case, chooser(case))}, 0.01
    return ask


def test_every_scenario_has_what_it_needs_and_its_answer_is_one_of_the_options():
    assert len(CASES) >= 120 and len({c["id"] for c in CASES}) == len(CASES)
    for c in CASES:
        assert set(ds.FIELDS) <= set(c), c["id"]
        assert c["difficulty"] in ds.DIFFICULTIES and c["kind"] in DATA["kinds"], c["id"]
        assert c["state"] and c["question"]["type"] in ("choice", "noul", "score") and c["question"]["instructions"], c["id"]
        opts = ds.options_of(c["question"])
        assert isinstance(c["expected"], list) and c["expected"], c["id"]
        assert all(e in opts for e in c["expected"]), (c["id"], c["expected"], opts)
        assert c["label_method"], c["id"]
        if c["difficulty"] != "ambiguous":
            assert len(c["expected"]) == 1, c["id"]          # a clear or subtle scenario has exactly one right answer
        if c["question"]["type"] == "choice":
            assert len(opts) >= 3
    kinds = {c["kind"] for c in CASES}
    assert {"addressee", "next_speaker", "mood", "memory"} <= kinds
    for k in kinds:
        assert sum(1 for c in CASES if c["kind"] == k) >= 12, k
    assert {c["difficulty"] for c in CASES} == set(ds.DIFFICULTIES)


def test_the_set_is_made_of_invented_text_only():
    text = json.dumps(CASES).lower()
    for word in ("lydia", "serana", "whiterun", "nsfw", "http", "@"):
        assert word not in text, word


def test_a_stand_in_that_always_picks_the_first_option_scores_low_and_a_perfect_one_scores_all():
    first = ds.score(stand_in(lambda c: ds.options_of(c["question"])[0]), CASES)["summary"]
    perfect = ds.score(stand_in(lambda c: c["expected"][0]), CASES)["summary"]
    assert perfect["overall"]["accuracy"] == 1.0 and perfect["overall"]["no_usable_answer"] == 0 and perfect["ambiguous_separately"]["accuracy"] == 1.0
    assert all(g["accuracy"] == 1.0 for g in perfect["by_kind"].values())
    assert first["overall"]["accuracy"] < 0.45
    assert first["overall"]["no_usable_answer"] == 0 and first["overall"]["confidence_mean"] is not None


def test_a_random_stand_in_lands_near_chance():
    rnd = random.Random(1)
    s = ds.score(stand_in(lambda c: rnd.choice(ds.options_of(c["question"]))), CASES)["summary"]
    assert 0.1 < s["overall"]["accuracy"] < 0.5
    assert set(s["by_kind"]) == {c["kind"] for c in CASES if c["difficulty"] != "ambiguous"}


def test_no_answer_and_invalid_answers_are_counted_apart_from_wrong_ones():
    case = next(c for c in CASES if c["question"]["type"] == "choice" and c["difficulty"] == "clear")
    right = case["expected"][0]
    wrong = next(o for o in ds.options_of(case["question"]) if o != right)
    assert ds.read_answer(case, answer_for(case, right))["correct"] is True
    r = ds.read_answer(case, answer_for(case, wrong))
    assert r["valid"] and not r["correct"]
    for bad in (None, {}, {"q": None}, {"q": {"choice": "not an option"}}, {"q": {"choice": None}}):
        r = ds.read_answer(case, bad)
        assert not r["valid"] and not r["correct"], bad
    yn = next(c for c in CASES if c["question"]["type"] == "noul")
    assert not ds.read_answer(yn, {"q": {"noul": "high"}})["valid"] and not ds.read_answer(yn, {"q": {"noul": 1.7}})["valid"]
    lv = next(c for c in CASES if c["question"]["type"] == "score")
    assert not ds.read_answer(lv, {"q": {"score": 99}})["valid"] and ds.read_answer(lv, {"q": {"score": lv["expected"][0]}})["correct"]


def test_a_refused_or_failed_request_counts_as_no_usable_answer_and_the_time_is_recorded():
    def ask(state, questions):
        if len(calls) % 2 == 0:
            calls.append(1)
            return 503, None, 0.5
        calls.append(1)
        raise TimeoutError()
    calls = []
    out = ds.score(ask, CASES[:6])
    assert all(not r["valid"] for r in out["rows"]) and out["summary"]["overall"]["no_usable_answer"] == 6
    assert {r["error"] for r in out["rows"]} == {"http 503", "TimeoutError"}


def test_the_door_call_is_skyrimnets_own_shape_and_a_run_writes_one_result_file(tmp_path):
    seen = []

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append((self.path, body))
            case = BY_REQUEST[KEY(body["state"], body["questions"])]
            data = json.dumps({"answers": answer_for(case, case["expected"][0]), "usage": {}}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *a):
            pass
    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        doc = ds.run(ds.door_ask(f"http://127.0.0.1:{srv.server_port}", "local/decisions"), "stand-in", tmp_path, "local/decisions", limit=10)
    finally:
        srv.shutdown()
    assert seen and all(p == "/v1/systemone" and set(b) == {"model", "state", "questions"} and b["model"] == "local/decisions" for p, b in seen)
    assert doc["summary"]["overall"]["accuracy"] == 1.0 and doc["manifest"]["scenarios"] == 10
    saved = json.loads((tmp_path / "stand-in.json").read_text(encoding="utf-8"))
    assert set(saved) == {"manifest", "summary", "rows"} and len(saved["rows"]) == 10
    assert "perfect" not in ds.report(doc) and "stand-in" in ds.report(doc)
