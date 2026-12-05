"""Where your tokens go (2026-11-21): the Speeds tab's Tokens view, built from the saved request history (design/mockup-tokens-by-task.html).

Two tables from one pass over the window's requests (one request = one original request SkyrimNet made, counted once even when a backup answered after a failed
try): by task and by service. Tokens come from the ANSWERING attempt's row (`tokens_in`, `out_tokens`). A side a service did not report is None, never zero, and is
not in the totals; the coverage line says how many requests the totals rest on. Nothing is guessed and no advice is written here.

"Paid by" is one of PAID_VALUES. It is recorded on each request going forward (`facts_json` -> "paid"); older rows use the provider's CURRENT setup (`paid_of`).
Everything about names and setups is passed in (`task_name`, `service_of`, `paid_of`), so this file imports nothing from MultiProxy and is tested on its own.
"""
import json
import time
from collections import Counter
from typing import Callable, Optional

import speed_record

PAY, SUBSCRIPTION, FREE, UNKNOWN = "pay", "subscription", "free", "unknown"
PAID_VALUES = (PAY, SUBSCRIPTION, FREE, UNKNOWN)
EARLIER = "earlier"                      # the one row for old requests that have no task label
SEVERAL_SHARE = 0.10                     # a second answerer with at least this share of a task's requests makes "Several"
PAID_WORDS = {PAY: "Pay per token", SUBSCRIPTION: "Subscription", FREE: "Free (your PC)", UNKNOWN: "Not known", "several": "Several"}
NOTE_REPORTED = "reported by the AI"     # ai_costs.NOTE_REPORTED (a cost counts only where the AI itself reported it)


def paid_of_row(row: dict, paid_of: Callable[[Optional[str], str], str]) -> str:
    """What the request itself recorded when it was made, else what its provider is set up as now."""
    try:
        v = (json.loads(row["facts_json"]) if row.get("facts_json") else {}).get("paid")
    except (ValueError, TypeError, AttributeError):
        v = None
    if v in PAID_VALUES:
        return v
    try:
        v = paid_of(row.get("provider"), row.get("model") or "")
    except Exception:
        v = UNKNOWN
    return v if v in PAID_VALUES else UNKNOWN


# Services whose own `input_tokens` leaves the cached part of the prompt OUT (Anthropic: total input = input + cache read + cache write). For every other service the cached and
# thinking tokens are already inside the main counts. A later service with the same shape is one more name here.
CACHED_APART = frozenset({"Claude"})


def input_parts(provider: Optional[str], tokens_in, facts_json) -> tuple:
    """(total input, split) for one request. For a service in CACHED_APART the total is the prompt tokens plus the cached read and written counts saved in
    `facts_json.tokens`, and the split is {"prompt", "read", "write"} (None when the row has no cache counts: an old row, or nothing was cached). Everyone else, and an
    old row: `tokens_in` alone, no split. A side not reported is None (never zero)."""
    tin = tokens_in if isinstance(tokens_in, int) and not isinstance(tokens_in, bool) else None
    if provider not in CACHED_APART or not facts_json:
        return tin, None
    try:
        t = (json.loads(facts_json) if isinstance(facts_json, str) else facts_json).get("tokens") or {}
    except (ValueError, TypeError, AttributeError):
        return tin, None
    read, write = (t.get("cache_read") if isinstance(t.get("cache_read"), int) else 0), (t.get("cache_write") if isinstance(t.get("cache_write"), int) else 0)
    if not read and not write:
        return tin, None
    return (tin or 0) + read + write, {"prompt": tin or 0, "read": read, "write": write}


def _task_key(job: Optional[str]) -> str:
    key = str(job or "").split("/")[0].strip()
    return key or EARLIER


def _pct(n: int, d: int) -> Optional[int]:
    return round(n * 100 / d) if d else None


def requests_of(db: str, window: str, now: float, paid_of: Callable, paid: str = "all") -> list:
    """One dict per answered request in the window: task key, the answering provider and model, in, out (None when not reported), cost (only when reported), paid."""
    since = speed_record.window_start(window, now)
    out = []
    for j in speed_record.build_jobs(speed_record.read_rows(db, since)):
        a = j["answerer"]
        if not a:
            continue
        p = paid_of_row(a, paid_of)
        if paid != "all" and p != paid:
            continue
        tin, split = input_parts(a.get("provider"), a.get("tokens_in"), a.get("facts_json"))
        tout = a.get("out_tokens")
        out.append({"task": _task_key(j["job"]), "provider": a.get("provider"), "model": a.get("model") or "", "in": tin, "split": split,
                    "out": tout if isinstance(tout, int) else None, "paid": p,
                    "cost": a.get("cost") if a.get("cost_note") == NOTE_REPORTED and a.get("cost") is not None else None})
    return out


def _sums(reqs: list) -> dict:
    ins = [r["in"] for r in reqs if r["in"] is not None]
    outs = [r["out"] for r in reqs if r["out"] is not None]
    reported = [r for r in reqs if r["in"] is not None or r["out"] is not None]
    tin, tout = (sum(ins) if ins else None), (sum(outs) if outs else None)
    total = (tin or 0) + (tout or 0) if (ins or outs) else None
    splits = [r["split"] for r in reqs if r.get("split")]
    split = {k: sum(x[k] for x in splits) for k in ("prompt", "read", "write")} if splits else None      # only where a request kept its cached tokens apart; prompt = the rest
    if split is not None:
        split["prompt"] += sum(r["in"] for r in reqs if r["in"] is not None and not r.get("split"))
    return {"requests": len(reqs), "in": tin, "out": tout, "total": total, "reported": len(reported), "inN": len(ins), "outN": len(outs), "inSplit": split,
            "noTokens": not reported, "perRequest": round(total / len(reported)) if total is not None and reported else None}


def _by_tokens(t: dict) -> tuple:
    """Highest total first; rows that reported no tokens last, among themselves by requests (never as zero tokens)."""
    return (t["total"] is None, -(t["total"] or 0), -t["requests"], t["name"].lower())


def _paid_of_group(reqs: list) -> str:
    kinds = {r["paid"] for r in reqs}
    return next(iter(kinds)) if len(kinds) == 1 else "several"


def build(db: str, window: str = "7d", now: Optional[float] = None, *, paid_of: Callable[[Optional[str], str], str] = lambda p, m: UNKNOWN,
          task_name: Callable[[str], str] = lambda k: k, service_of: Callable[[Optional[str], str], tuple] = lambda p, m: (p or "", p or "Unknown"), paid: str = "all") -> dict:
    now = time.time() if now is None else now
    paid = paid if paid in PAID_VALUES else "all"
    reqs = requests_of(db, window, now, paid_of, paid)
    by_task: dict = {}
    by_service: dict = {}
    for r in reqs:
        by_task.setdefault(r["task"], []).append(r)
        sid, sname = service_of(r["provider"], r["model"])
        r["sid"], r["sname"] = sid, sname
        by_service.setdefault(sid, []).append(r)
    tasks = []
    for key, rs in by_task.items():
        s = _sums(rs)
        counts = Counter((r["sid"], r["sname"]) for r in rs)
        ranked = counts.most_common()
        top = ranked[0]
        several = len(ranked) > 1 and ranked[1][1] / len(rs) >= SEVERAL_SHARE
        s.update({"key": key, "name": "Earlier history" if key == EARLIER else task_name(key), "earlier": key == EARLIER,
                  "handled": {"name": top[0][1], "several": several, "all": [{"name": n[1], "requests": c} for n, c in ranked]}, "paid": _paid_of_group(rs)})
        tasks.append(s)
    tasks.sort(key=_by_tokens)
    grand = sum(t["total"] or 0 for t in tasks)
    services = []
    for sid, rs in by_service.items():
        s = _sums(rs)
        costs = [r["cost"] for r in rs if r["cost"] is not None]
        s.update({"id": sid, "name": rs[0]["sname"], "paid": _paid_of_group(rs), "share": (s["total"] / grand) if s["total"] is not None and grand else None,
                  "cost": {"amount": round(sum(costs), 4), "n": len(costs), "of": len(rs)} if costs else None})
        services.append(s)
    services.sort(key=_by_tokens)
    n = len(reqs)
    for row in tasks + services:
        row["requestShare"] = (row["requests"] / n) if n else None          # its share of ALL requests in the window (the one figure a service with no counts can be compared by)
    any_n = sum(1 for r in reqs if r["in"] is not None or r["out"] is not None)
    in_n, out_n = sum(1 for r in reqs if r["in"] is not None), sum(1 for r in reqs if r["out"] is not None)
    return {"window": window, "now": now, "paid": paid, "tasks": tasks, "services": services,
            "coverage": {"requests": n, "reported": any_n, "pct": _pct(any_n, n), "inPct": _pct(in_n, n), "outPct": _pct(out_n, n)},
            "scale": max([t["total"] or 0 for t in tasks] + [s["total"] or 0 for s in services] + [0]),
            "requestsScale": max([t["requests"] for t in tasks] + [s["requests"] for s in services] + [0])}


def csv_text(data: dict, show: str) -> str:
    """The table as a file: the same figures, empty where a service did not report (never 0). Quoted, so a name with a comma stays one cell."""
    import csv
    import io
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    cell = lambda v: "" if v is None else v
    if show == "service":
        w.writerow(["Service", "Total", "In", "Out", "Share", "Requests", "Paid by", "Reported cost", "Requests with a reported cost"])
        for s in data["services"]:
            c = s["cost"] or {}
            w.writerow([s["name"], cell(s["total"]), cell(s["in"]), cell(s["out"]), cell(None if s["share"] is None else round(s["share"] * 100, 1)), s["requests"], PAID_WORDS.get(s["paid"], s["paid"]),
                        cell(c.get("amount")), cell(c.get("n"))])
    else:
        w.writerow(["Task", "Total", "In", "Out", "Requests", "Per request", "Handled by", "Paid by"])
        for t in data["tasks"]:
            w.writerow([t["name"], cell(t["total"]), cell(t["in"]), cell(t["out"]), t["requests"], cell(t["perRequest"]), "Several" if t["handled"]["several"] else t["handled"]["name"], PAID_WORDS.get(t["paid"], t["paid"])])
    return buf.getvalue()
