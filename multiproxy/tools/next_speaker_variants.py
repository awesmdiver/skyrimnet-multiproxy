"""Research tool (2026-11-24): variants of the shipped "next speaker" scenes, one change at a time, to see why local decision models miss them.

    py tools/next_speaker_variants.py --port 18990 --label lev --out <folder>      (asks a running engine's POST /v1/systemone directly; it starts and stops nothing)

The shipped set (benchmarks/decision-testset-v1.json) is read, never changed. Each variant keeps the scene and the right answer and changes one thing:
  base        as shipped
  shuffle1/2  the options in a random order (two seeds)
  asker_first / asker_last   the options of the person who just spoke put first / last
  no_asker    the person who just spoke is not offered as a speaker (SkyrimNet removes the last speaker from its legal pairs)
  real_keys   SkyrimNet's key style: short opaque keys (s1_t2 ...) each with a sentence ("X speaks next, to Y"), `none` for silence
  real_words  SkyrimNet's own instruction paragraph (its dialogue_speaker_selector template, the generic part)
  short       the scene cut to its key sentence (the trailing bystander sentence dropped)
  real_style  no_asker + real_keys + real_words + the scene as `recent_dialogue` and a `last_exchange` line
"""
import argparse
import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import decision_scorer as ds  # noqa: E402

REAL_WORDS = ("Decide who speaks next and to whom, or that no one does. Each option names a speaker and the person they address. `recent_dialogue` is the conversation so far, oldest first; "
              "the last entry is what just happened. `last_exchange` says who was talking to whom a moment ago. Someone who was just addressed, asked a question or given a request, and has not "
              "answered, is the one to choose; they answer whoever addressed them. So is someone directly involved in what just happened (attacked, robbed, handed something), or whose duty it "
              "plainly calls for, such as a guard who just saw a crime. Choose a player target only when the line is genuinely for the player. After two or three exchanges between the same two NPCs "
              "the topic is usually spent; the next line pivots to the player or the scene goes quiet. Choose `none` when the last line closed the exchange (a farewell, thanks, an answered "
              "question, an agreement), when the player was asked a direct question and should answer, when the same two NPCs are looping, or when no one has a concrete reason to speak. Do not "
              "choose `none` when someone was asked a question they have not answered, or when something dramatic, dangerous, funny or unexpected just happened.")
VARIANTS = ("base", "shuffle1", "shuffle2", "asker_first", "asker_last", "no_asker", "real_keys", "real_words", "short", "real_style")


def pairs_of(case: dict) -> list:
    return [k for k in case["question"]["criteria"] if " -> " in k]


def last_speaker(case: dict):
    """Who spoke last: the target of the right answer (the person who just asked); None for a scene that simply ends."""
    exp = [e for e in case["expected"] if " -> " in e]
    return exp[0].split(" -> ")[1] if exp else None


def _q(case, keys, instructions=None, described=None):
    crit = {k: (described or {}).get(k) for k in keys}
    return {"type": "choice", "instructions": instructions or case["question"]["instructions"], "criteria": crit}


def make(case: dict, variant: str, seed: int = 0) -> dict:
    """The variant of one next-speaker case: the same shape as a set case (state, question, expected), expected re-written in the variant's own keys."""
    pairs, last = pairs_of(case), last_speaker(case)
    keys = pairs + ["silence"]
    exp = list(case["expected"])
    state, instructions, described = case["state"], None, None
    if variant.startswith("shuffle"):
        keys = list(keys)
        random.Random(int(variant[-1]) * 1000 + int(case["id"][1:])).shuffle(keys)
    elif variant == "asker_first":
        keys = [p for p in pairs if last and p.startswith(last + " -> ")] + [p for p in pairs if not (last and p.startswith(last + " -> "))] + ["silence"]
    elif variant == "asker_last":
        keys = [p for p in pairs if not (last and p.startswith(last + " -> "))] + [p for p in pairs if last and p.startswith(last + " -> ")] + ["silence"]
    elif variant == "no_asker":
        keys = [p for p in pairs if not (last and p.startswith(last + " -> "))] + ["silence"]
    elif variant == "real_words":
        instructions = REAL_WORDS
    elif variant == "short" and isinstance(state, str) and "ended" not in case["label_method"] and case["expected"] != ["silence"]:
        parts = [s for s in re.split(r"(?<=[.?!])\s+|(?<=[.?!]['\"])\s+", state) if s]
        state = " ".join(parts[:-1]) if len(parts) > 1 else state
    if variant in ("real_keys", "real_style"):
        base = [p for p in pairs if not (variant == "real_style" and last and p.startswith(last + " -> "))]
        names = sorted({n for p in pairs for n in p.split(" -> ")})
        idx = {n: i + 1 for i, n in enumerate(names)}
        mapping, described, keys = {}, {}, []
        for p in base:
            s, t = p.split(" -> ")
            k = f"s{idx[s]}_t{idx[t]}"
            mapping[p] = k
            described[k] = f"{s} speaks next, to {t}"
            keys.append(k)
        mapping["silence"] = "none"
        described["none"] = "No one speaks: nobody has a concrete reason to, or the exchange has run its course."
        keys.append("none")
        exp = [mapping[e] for e in exp if e in mapping]
        if variant == "real_style":
            instructions = REAL_WORDS
            state = {"recent_dialogue": case["state"] if isinstance(case["state"], str) else json.dumps(case["state"], ensure_ascii=False)}
            if last and case["expected"] != ["silence"]:
                state["last_exchange"] = f"{last} was speaking to {case['expected'][0].split(' -> ')[0]}."
    elif variant == "no_asker":
        exp = [e for e in exp if e in keys] or exp
    out = dict(case)
    out.update(state=state, question=_q(case, keys, instructions, described), expected=exp)
    if variant == "no_asker" or variant == "real_style":
        out["expected"] = [e for e in exp if e in out["question"]["criteria"]]
    return out


def cases(variant: str) -> list:
    data = ds.load_set()
    return [make(c, variant) for c in data["cases"] if c["kind"] == "next_speaker"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--label", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--variants", default=",".join(VARIANTS))
    a = ap.parse_args(argv)
    import urllib.request
    import time

    def ask(state, questions):
        data = json.dumps({"state": state, "questions": questions}).encode()
        req = urllib.request.Request(f"http://127.0.0.1:{a.port}/v1/systemone", data=data, headers={"Content-Type": "application/json"})
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.status, json.loads(r.read()), time.perf_counter() - t0
        except Exception:
            return 0, None, time.perf_counter() - t0
    result = {"label": a.label, "variants": {}}
    for v in a.variants.split(","):
        cs = cases(v)
        out = ds.score(ask, cs)
        firm = [r for r, c in zip(out["rows"], cs) if c["difficulty"] != "ambiguous"]
        amb = [r for r, c in zip(out["rows"], cs) if c["difficulty"] == "ambiguous"]
        result["variants"][v] = {"firm_correct": sum(r["correct"] for r in firm), "firm_n": len(firm), "ambiguous_correct": sum(r["correct"] for r in amb), "ambiguous_n": len(amb),
                                 "rows": [{"id": r["id"], "given": r["given"], "valid": r["valid"], "correct": r["correct"], "confidence": r["confidence"]} for r in out["rows"]]}
        print(f"{a.label:8} {v:12} {result['variants'][v]['firm_correct']}/{len(firm)}   ambiguous {result['variants'][v]['ambiguous_correct']}/{len(amb)}", flush=True)
    Path(a.out).mkdir(parents=True, exist_ok=True)
    (Path(a.out) / f"{a.label}.json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
