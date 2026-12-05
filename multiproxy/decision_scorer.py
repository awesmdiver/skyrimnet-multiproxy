"""Scores a decision model on benchmarks/decision-testset-v1.json (2026-11-24): accuracy per kind and per difficulty, how often it gave no usable answer, how sure it said it was,
and the median time per request on this PC (a comparison between models only).

Each scenario is sent the way SkyrimNet sends it: `POST <MultiProxy>/v1/systemone` with `{model, state, questions}`, MultiProxy's own decision door, so a local model, a model
on a Courier device and a cloud provider are all asked through the same path (which of them answers is MultiProxy's own order; pin one with `model=local/decisions`, or by
running a copy whose decision order lists only that one). The scorer itself is pure: `score(ask, cases)` takes any `ask(state, questions) -> (status, body, seconds)`.

    py decision_scorer.py --door http://127.0.0.1:8000 --model local/decisions --label kev-4b --out <folder> [--limit N] [--kinds mood,addressee]

Result file `<out>/<label>.json`: {manifest, summary, rows}, the same three-part layout the Benchmarks run files use (manifest = what was run, summary = the numbers, rows = one per
scenario with its answer and time). Never writes the scenario text of a real player (there is none) and never an API key.
"""
import argparse
import json
import statistics
import sys
import time
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path
from typing import Callable, Optional

ROOT = Path(__file__).resolve().parent
TESTSET = ROOT / "benchmarks" / "decision-testset-v1.json"
DIFFICULTIES = ("clear", "subtle", "ambiguous")
FIELDS = ("id", "kind", "difficulty", "state", "question", "expected", "label_method")
SURE_BELOW = 0.6          # the default "ask the next one when less sure than this" line


def load_set(path: Path = TESTSET) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def options_of(question: dict) -> list:
    """The answers a question allows, as the strings a correct answer is written in: choice keys, "yes"/"no", or the level numbers 0..N-1."""
    t = question.get("type")
    if t == "choice":
        return list((question.get("criteria") or {}).keys())
    if t == "noul":
        return ["yes", "no"]
    return list(range(len(question.get("criteria") or [])))


def read_answer(case: dict, answers: Optional[dict]) -> dict:
    """One scenario's reply read the way SkyrimNet reads it: {valid, given, correct, confidence}. A reply with no answer for the question, a choice that is not one of the
    options, or a non-number is not valid (it counts as "no usable answer", never as wrong-but-answered)."""
    q = case["question"]
    a = (answers or {}).get("q") if isinstance(answers, dict) else None
    out = {"valid": False, "given": None, "correct": False, "confidence": None}
    if not isinstance(a, dict):
        return out
    t = q.get("type")
    try:
        if t == "choice":
            given = a.get("choice")
            if given not in options_of(q):
                return out
            conf = a.get("confidence")
            if conf is None:
                conf = (a.get("probabilities") or {}).get(given)
            out.update(valid=True, given=given, confidence=None if conf is None else float(conf))
        elif t == "noul":
            p = float(a["noul"])
            if not 0.0 <= p <= 1.0:
                return out
            out.update(valid=True, given="yes" if p >= 0.5 else "no", confidence=max(p, 1 - p))
        else:
            level = int(round(float(a["score"])))
            if not 0 <= level < len(q.get("criteria") or []):
                return out
            out.update(valid=True, given=level)          # the model reports no confidence on a level
    except (KeyError, TypeError, ValueError):
        return out
    out["correct"] = out["given"] in case["expected"]
    return out


def request_of(case: dict) -> tuple:
    return case["state"], {"q": case["question"]}


def score(ask: Callable, cases: list, progress: Optional[Callable] = None) -> dict:
    """Asks every case and returns {rows, summary}. `ask(state, questions)` returns (status, body-as-dict-or-None, seconds); anything but a 200 with an answers object is a
    scenario the model was handed no usable answer for."""
    rows = []
    for n, case in enumerate(cases, 1):
        state, questions = request_of(case)
        try:
            status, body, seconds = ask(state, questions)
        except Exception as e:          # a dropped connection or a timeout: no usable answer
            status, body, seconds = 0, None, 0.0
            err = e.__class__.__name__
        else:
            err = "" if status == 200 else f"http {status}"
        r = read_answer(case, (body or {}).get("answers") if isinstance(body, dict) else None) if status == 200 else {"valid": False, "given": None, "correct": False, "confidence": None}
        rows.append({"id": case["id"], "kind": case["kind"], "difficulty": case["difficulty"], "status": status, "seconds": round(seconds, 4), "error": err, **r})
        if progress:
            progress(n, len(cases))
    return {"rows": rows, "summary": summarize(rows)}


def _group(rows: list) -> dict:
    n = len(rows)
    valid = [r for r in rows if r["valid"]]
    confs = [r["confidence"] for r in valid if r["confidence"] is not None]
    return {"n": n, "correct": sum(1 for r in rows if r["correct"]), "accuracy": round(sum(1 for r in rows if r["correct"]) / n, 4) if n else None,
            "no_usable_answer": n - len(valid), "wrong": sum(1 for r in valid if not r["correct"]),
            "confidence_mean": round(statistics.fmean(confs), 4) if confs else None, "confidence_when_right": round(statistics.fmean([r["confidence"] for r in valid if r["correct"] and r["confidence"] is not None]), 4)
            if any(r["correct"] and r["confidence"] is not None for r in valid) else None,
            "unsure": sum(1 for c in confs if c < SURE_BELOW)}


def summarize(rows: list) -> dict:
    """The numbers: overall (clear and subtle together: the ones with one right answer), by kind, by difficulty, the ambiguous ones on their own, and the time."""
    firm = [r for r in rows if r["difficulty"] != "ambiguous"]
    by_kind, by_diff = defaultdict(list), defaultdict(list)
    for r in rows:
        by_diff[r["difficulty"]].append(r)
    for r in firm:
        by_kind[r["kind"]].append(r)
    times = [r["seconds"] for r in rows if r["status"] == 200]
    return {"overall": _group(firm), "by_kind": {k: _group(v) for k, v in sorted(by_kind.items())}, "by_difficulty": {d: _group(by_diff[d]) for d in DIFFICULTIES if d in by_diff},
            "ambiguous_separately": _group(by_diff["ambiguous"]) if by_diff.get("ambiguous") else None,
            "seconds_median": round(statistics.median(times), 4) if times else None, "seconds_p90": round(sorted(times)[max(0, int(len(times) * 0.9) - 1)], 4) if times else None,
            "answers_without_confidence": sum(1 for r in rows if r["valid"] and r["confidence"] is None)}


def door_ask(door: str, model: str, timeout: float = 60.0) -> Callable:
    """The ask for a running MultiProxy: SkyrimNet's own call (`POST /v1/systemone`, a JSON body of model, state and questions)."""
    url = door.rstrip("/") + "/v1/systemone"

    def ask(state, questions):
        data = json.dumps({"model": model, "state": state, "questions": questions}).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                status, raw = resp.status, resp.read()
        except urllib.error.HTTPError as e:
            status, raw = e.code, b""
        seconds = time.perf_counter() - t0
        try:
            body = json.loads(raw) if raw else None
        except ValueError:
            body = None
        return status, body, seconds
    return ask


def run(ask: Callable, label: str, out: Optional[Path] = None, model: str = "", limit: int = 0, kinds=None, testset: Path = TESTSET, progress=None) -> dict:
    data = load_set(testset)
    cases = [c for c in data["cases"] if not kinds or c["kind"] in kinds]
    if limit:
        cases = cases[:limit]
    started = time.time()
    result = score(ask, cases, progress)
    doc = {"manifest": {"label": label, "model": model, "testset": "decision-testset-v1", "scenarios": len(cases), "kinds": sorted({c["kind"] for c in cases}), "started": started,
                        "seconds_total": round(time.time() - started, 2), "note": "time is this PC's connection and hardware: compare models only on one PC"},
           "summary": result["summary"], "rows": result["rows"]}
    if out:
        Path(out).mkdir(parents=True, exist_ok=True)
        (Path(out) / f"{label}.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    return doc


def report(doc: dict) -> str:
    s, m = doc["summary"], doc["manifest"]
    pct = lambda g: "n/a" if not g or g["accuracy"] is None else f"{g['correct']}/{g['n']} ({g['accuracy'] * 100:.0f}%)"
    lines = [f"{m['label']}  ({m['model'] or 'default'}, {m['scenarios']} scenarios)", f"  overall (clear + subtle): {pct(s['overall'])}   no usable answer: {s['overall']['no_usable_answer']}   unsure (<{int(SURE_BELOW * 100)}%): {s['overall']['unsure']}"]
    lines += [f"  {k:13} {pct(g)}" for k, g in s["by_kind"].items()]
    lines += [f"  difficulty {d:9} {pct(g)}" for d, g in s["by_difficulty"].items()]
    if s["ambiguous_separately"]:
        lines.append(f"  ambiguous (any reasonable answer counts, separate): {pct(s['ambiguous_separately'])}")
    lines.append(f"  mean confidence when right: {s['overall']['confidence_when_right']}   median time: {s['seconds_median']} s   p90: {s['seconds_p90']} s")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--door", required=True, help="a running MultiProxy, e.g. http://127.0.0.1:18980")
    ap.add_argument("--model", default="local/decisions", help="the model name sent in the request (local/decisions = the local model only)")
    ap.add_argument("--label", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--kinds", default="")
    ap.add_argument("--timeout", type=float, default=60.0)
    a = ap.parse_args(argv)
    doc = run(door_ask(a.door, a.model, a.timeout), a.label, a.out, a.model, a.limit, [k for k in a.kinds.split(",") if k])
    print(report(doc))
    return 0


if __name__ == "__main__":
    sys.exit(main())
