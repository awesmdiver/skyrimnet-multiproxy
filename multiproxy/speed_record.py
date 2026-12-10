"""The shared record the Overview and Speeds screens read (2026-11-21, Overview and Speeds part 1).

One place that turns the saved speed history into:

* JOBS: every attempt of one original request (first choice, then its backups) shares one `chain_id`, so a job is counted once however many AIs were tried.
  A row from before `chain_id` existed counts as a job of its own (one attempt).
* SERVICE ENTRIES: one model on one provider or machine (the same model on two PCs is two entries), each with a stable id, a display name, a kind, where it runs, a
  status and when that was checked, its jobs, and its measures (every measure carries the number of replies it rests on).
* MEASURES: a table of definitions (label, unit, kinds, how it is worked out and from where, lower is better or not, the fewest replies before it is shown).
* WINDOWS: last hour, today (since midnight on this PC's own clock), 7 days, 30 days, all time.

The stages of one reply, additive and without overlap (all in seconds):
    Time in queue          = `queue_wait`          (standing in MultiProxy's request line; ends when the service is handed the request)
    Sending request        = `own_ms` / 1000       (what MultiProxy itself adds: getting the request ready and on its way, plus its own work after the reply)
    Waiting for response   = `first_token`         (from the moment the service was handed the request to its first word; the queue time is NOT in it)
    Receiving the response = `elapsed - first_token`
`elapsed` itself runs from the hand-over to the service's last byte, so queue time and own time are outside it: the whole of one attempt is queue + own + elapsed.
Not measured: `first_token` for a reply sent whole (Codex), for a non-streamed reply and for decision requests; `queue_wait` and `own_ms` for decision requests.

Nothing from MultiProxy is imported here (tests use it on its own).
"""
import datetime
import json
import math
import sqlite3
from contextlib import closing
from typing import Callable, Optional

import failure_reasons
import speed_store

WINDOWS = ("hour", "today", "7d", "30d", "all")
KINDS = ("text", "voice", "decisions", "speech to text", "other")
MIN_TYPICAL = 3          # fewest replies before a typical figure is shown
MIN_P90 = 10             # fewest replies before "9 in 10 finish within" is shown
DIALOGUE_LIMIT_S = 10.0  # SkyrimNet's own limit for a dialogue line

_COLUMNS = ("rowid", "ts", "provider", "model", "elapsed", "success", "first_token", "out_tokens", "out_chars", "fail_reason", "job", "skipped", "queue_wait", "own_ms",
            "cold", "stand_in", "chain_id", "roles_json", "tokens_in", "cost", "cost_note", "reply_repair", "fail_note", "fail_status", "fail_message", "setup_fp", "in_flight", "job_how", "facts_json")


# ---- the table of measure definitions ------------------------------------------------------------------------------------------------------------------------

def _m(id, label, unit, kinds, how, lower_is_better, minimum, source) -> dict:
    return {"id": id, "label": label, "unit": unit, "kinds": list(kinds), "how": how, "source": source, "lowerIsBetter": lower_is_better, "minReplies": minimum}


_TEXT_VOICE = ("text", "voice", "decisions")
MEASURE_DEFINITIONS = [
    _m("attempts", "Attempts", "count", _TEXT_VOICE, "Every time this service was asked, backups included.", None, 0, "speed_history rows"),
    _m("succeeded", "Successful attempts", "count", _TEXT_VOICE, "Attempts that came back with an answer.", False, 0, "speed_history.success"),
    _m("reliability", "Reliable", "percent", _TEXT_VOICE, "Successful attempts divided by attempts.", False, 1, "speed_history.success"),
    _m("answered_jobs", "Jobs it answered", "count", _TEXT_VOICE, "Jobs whose answer came from this service.", None, 0, "speed_history.chain_id"),
    _m("backup_answers", "Jobs it answered as a backup", "count", ("text", "decisions"), "Jobs this service answered after another choice failed or was skipped.", None, 0,
       "speed_history.chain_id, skipped, stand_in"),
    _m("typical_total", "Finished in", "seconds", _TEXT_VOICE, "Median of the service's own time from being handed the request to its last byte, successful replies only, first replies since start left out.",
       True, MIN_TYPICAL, "speed_history.elapsed"),
    _m("p90_total", "9 in 10 finish within", "seconds", _TEXT_VOICE, "90th percentile (nearest rank) of the same time.", True, MIN_P90, "speed_history.elapsed"),
    _m("typical_wait", "Waiting for response", "seconds", ("text",), "Median time from being handed the request to the first word. Not measured for a reply sent whole, a reply that is not streamed, or a decision.",
       True, MIN_TYPICAL, "speed_history.first_token"),
    _m("p90_wait", "9 in 10 wait no longer than", "seconds", ("text",), "90th percentile of the same time.", True, MIN_P90, "speed_history.first_token"),
    _m("stage_queue", "Time in queue", "seconds", ("text",), "Median time standing in MultiProxy's request line before the service was handed the request.", True, MIN_TYPICAL,
       "speed_history.queue_wait"),
    _m("stage_sending", "Sending request", "seconds", ("text",), "Median of what MultiProxy itself adds: getting the request ready and on its way, plus any work it does after the reply.", True, MIN_TYPICAL,
       "speed_history.own_ms"),
    _m("stage_receiving", "Receiving the response", "seconds", ("text",), "Median of the time from the first word to the last byte.", True, MIN_TYPICAL, "speed_history.elapsed - first_token"),
    _m("words_per_second", "Text speed", "words per second", ("text",), "Median of reported output tokens (else characters divided by 4) times 0.75, over the time after the first word. An estimate: shown as 'about'.",
       False, MIN_TYPICAL, "speed_history.out_tokens, out_chars, first_token, elapsed"),
    _m("cold_starts", "First replies since start", "count", ("text", "voice", "decisions"), "Replies that were the first since a local engine started: slow for reasons unrelated to the settings, never averaged.",
       None, 0, "speed_history.cold"),
    _m("tokens_in", "Tokens in", "count", ("text",), "Prompt tokens the service reported.", None, 0, "speed_history.tokens_in"),
    _m("tokens_out", "Tokens out", "count", ("text",), "Output tokens the service reported.", None, 0, "speed_history.out_tokens"),
    _m("cost", "Cost", "dollars", ("text",), "Sum of costs the service or its own prices gave; shown with how many replies reported one.", None, 0, "speed_history.cost, cost_note"),
    _m("voice_wait", "Waiting to speak", "seconds", ("voice",), "Median seconds a spoken line waited in the voice queue before the engine started on it.", True, MIN_TYPICAL, "voice_log.waited"),
    _m("voice_speak", "Speaking", "seconds", ("voice",), "Median seconds the voice engine spent on a spoken line.", True, MIN_TYPICAL, "voice_log.spoke"),
    _m("lines", "Lines", "count", ("voice",), "Spoken lines asked for.", None, 0, "voice_log rows"),
    _m("certainty", "Average certainty", "percent", ("decisions",), "Average of how sure the model said it was, over the decisions it answered (when it reports one).", False, MIN_TYPICAL, "decision_answer_log.confidence"),
    _m("answered", "Decisions answered", "count", ("decisions",), "Decisions this model gave the final answer to.", None, 0, "decision_answer_log"),
    _m("passed", "Passed on", "count", ("decisions",), "Times it was asked and did not give the final answer (too slow, not sure enough, or it failed).", None, 0, "decision_pass_log"),
    _m("last_request", "Last request", "time", _TEXT_VOICE, "When this service was last asked.", None, 0, "speed_history.ts"),
    _m("last_reply", "Last successful reply", "time", _TEXT_VOICE, "When this service last answered.", None, 0, "speed_history.ts where success"),
]
_BY_ID = {d["id"]: d for d in MEASURE_DEFINITIONS}

# Which measures are columns of a kind's table on the Speeds tab, with the words and the order: {measure id: {kind: (label, order)}}. A kind with no entry here (a service kind added later)
# gets the "*" columns, so it still appears as a table of its own. The words are in design/words-overview-and-speeds-decided.md.
TABLE_COLUMNS = {
    "succeeded": {"text": ("Successes", 1), "*": ("Successes", 1)},
    "typical_wait": {"text": ("Waiting for response", 2)},
    "typical_total": {"text": ("Finished in", 3), "decisions": ("Finished in", 1), "*": ("Finished in", 2)},
    "p90_total": {"text": ("9 in 10 finish within", 4), "*": ("9 in 10 finish within", 3)},
    "words_per_second": {"text": ("Words per sec", 5)},
    "voice_wait": {"voice": ("Wait to speak", 1)},
    "voice_speak": {"voice": ("Speak time", 2)},
    "lines": {"voice": ("Lines", 3)},
    "certainty": {"decisions": ("Certainty", 2)},
    "answered": {"decisions": ("Answered", 3)},
}
for _id, _cols in TABLE_COLUMNS.items():
    _BY_ID[_id]["columns"] = {k: {"label": v[0], "order": v[1]} for k, v in _cols.items()}
# What a kind the definitions do not name may show (so it never comes up empty).
GENERIC_IDS = ("attempts", "succeeded", "reliability", "answered_jobs", "typical_total", "p90_total", "cold_starts", "last_request", "last_reply")

# What the Overview's job figures are, so the screens quote one definition.
JOB_MEASURE_DEFINITIONS = [
    _m("jobs_handled", "Jobs handled", "count", ("all",), "Original requests, however many AIs were tried for each (rows sharing one chain_id).", None, 0, "speed_history.chain_id"),
    _m("jobs_failed", "Jobs failed after backups", "count", ("all",), "Jobs where no attempt answered.", True, 0, "speed_history.success per chain"),
    _m("jobs_backup", "Jobs that needed a backup", "count", ("all",), "Jobs answered after the first choice failed or was skipped.", True, 0, "speed_history.success, skipped, stand_in per chain"),
    _m("typical_job_wait", "Typical wait", "seconds", ("all",), "Median of a job's whole time: every attempt's queue time and service time, plus MultiProxy's own time.", True, MIN_TYPICAL,
       "speed_history.queue_wait + elapsed per attempt, own_ms of the last"),
    _m("dialogue_within_limit", "Dialogue lines within 10 s", "percent", ("all",), "Answered dialogue jobs whose whole time (as above) was 10 seconds or less.", False, 1, "as above"),
]


def definitions() -> dict:
    return {"measures": MEASURE_DEFINITIONS, "jobMeasures": JOB_MEASURE_DEFINITIONS, "windows": list(WINDOWS), "kinds": list(KINDS)}


# ---- windows ---------------------------------------------------------------------------------------------------------------------------------------------------

def window_start(name: str, now: float) -> Optional[float]:
    """Where a window begins (None = all time). "today" is since midnight on this PC's own clock."""
    if name == "hour":
        return now - 3600.0
    if name == "today":
        return datetime.datetime.fromtimestamp(now).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    if name == "7d":
        return now - 7 * 86400.0
    if name == "30d":
        return now - 30 * 86400.0
    if name == "all":
        return None
    raise ValueError(f"unknown window {name!r}")


# ---- small maths -----------------------------------------------------------------------------------------------------------------------------------------------

def median(values: list) -> Optional[float]:
    if not values:
        return None
    s = sorted(values)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2.0


def percentile(values: list, p: float) -> Optional[float]:
    """Nearest-rank percentile: a real observed value, so '9 in 10 finish within X' is literally true of the replies counted."""
    if not values:
        return None
    s = sorted(values)
    return s[max(math.ceil(p * len(s)) - 1, 0)]


def _measure(values: list, minimum: int) -> dict:
    return {"value": None, "n": len(values), "enough": len(values) >= max(minimum, 1)}


def _typical(values: list, minimum: int) -> dict:
    out = _measure(values, minimum)
    if out["enough"]:
        out["value"] = median(values)
    return out


def _p90(values: list, minimum: int = MIN_P90) -> dict:
    out = _measure(values, minimum)
    if out["enough"]:
        out["value"] = percentile(values, 0.9)
    return out


# ---- reading rows ----------------------------------------------------------------------------------------------------------------------------------------------

def read_rows(db: str, since: Optional[float]) -> list:
    """The window's rows as dicts, oldest first. A column an old file lacks is read as missing (None)."""
    with closing(speed_store.reader(db)) as conn:
        have = {r[1] for r in conn.execute("PRAGMA table_info(speed_history)")}
        cols = [c for c in _COLUMNS if c == "rowid" or c in have]
        sql = "SELECT " + ", ".join(cols) + " FROM speed_history" + (" WHERE ts >= ?" if since is not None else "") + " ORDER BY ts, rowid"
        cur = conn.execute(sql, (since,) if since is not None else ())
        rows = [dict(zip(cols, r)) for r in cur.fetchall()]
    for r in rows:
        for c in _COLUMNS:
            r.setdefault(c, None)
    return rows


def _skipped(raw) -> list:
    try:
        v = json.loads(raw) if raw else []
    except (ValueError, TypeError):
        return []
    return [x for x in v if isinstance(x, (list, tuple)) and x] if isinstance(v, list) else []


# ---- jobs ------------------------------------------------------------------------------------------------------------------------------------------------------

def sent_on_row(row: dict, chain_rows: list) -> bool:
    """True for the row that only counts a broken reply which was sent on as it was (FixBrokenReplies off): the same model's answer is saved just before it."""
    if row["success"] or row["fail_reason"] != "broken reply" or row["elapsed"]:
        return False
    return any(r["success"] and (r["provider"], r["model"]) == (row["provider"], row["model"]) and (r["ts"], r["rowid"]) < (row["ts"], row["rowid"]) for r in chain_rows)


def stepped_in(row: dict, chain_rows: list, answerer: Optional[dict]) -> tuple:
    """(who answered instead or None, the "What stepped in" words) for one failed attempt. Another model is only said to have stepped in when it answered the same request after
    this attempt, which only MultiProxy's own route or backup does (a caller that asks again makes a new request)."""
    if sent_on_row(row, chain_rows):
        return None, failure_reasons.STEP_SENT_ON
    at = next((i for i, r in enumerate(chain_rows) if r["rowid"] == row["rowid"]), 0)
    later = [r for r in chain_rows[at + 1:] if not sent_on_row(r, chain_rows)]
    if answerer and any(r["rowid"] == answerer["rowid"] for r in later):
        who = answerer.get("provider") or answerer.get("model")
        return who, failure_reasons.STEP_ANSWERED.format(who=who)
    mine = failure_reasons.describe(row)
    if mine["left"]:
        return None, failure_reasons.left_step(mine["caller"], bool(at or _skipped(row["skipped"])))
    if later:
        last = failure_reasons.describe(later[-1])
        if last["left"]:
            return None, failure_reasons.STEP_NEXT_LEFT.format(who=failure_reasons.CALLERS.get(last["caller"] or "") or "The caller")
        return None, failure_reasons.STEP_NEXT_FAILED
    return None, failure_reasons.STEP_NONE


def _chains(rows: list) -> dict:
    out: dict = {}
    for r in rows:
        out.setdefault(r["chain_id"] or f"row{r['rowid']}", []).append(r)
    return out


def _finish_groups(groups: dict, window: str, total: int, extra: dict) -> dict:
    """The grouped failures, newest first, each with its shown words (the reason and what was really waited), and the summary's counts by reason."""
    out = []
    for g in groups.values():
        g["times"].sort(reverse=True)
        out.append({**g, "what": failure_reasons.with_wait(g["reason"], g.pop("waits")), "n": len(g["times"]), "ts": g["times"][0]})
    out.sort(key=lambda x: -x["ts"])
    counts: dict = {}
    left: dict = {}
    for g in out:
        counts[g["reason"]] = counts.get(g["reason"], 0) + g["n"]
        left[g["reason"]] = g["left"]
    reasons = [{"reason": r, "n": n, "left": left[r]} for r, n in sorted(counts.items(), key=lambda kv: -kv[1])]
    return {"window": window, **extra, "total": total, "reasons": reasons, "groups": out}


def build_jobs(rows: list) -> list:
    """One dict per original request. Fields: attempts, answered (bool), answerer (the row that answered), first_choice ({"ai", "provider", "model"}), needed_backup,
    kind_of_job (the job key), total_s (every attempt's queue time and service time plus MultiProxy's own time), partial (an attempt left no row, so total_s is a
    lower bound: a first choice given up on as too slow writes no row), ts (when the last row was saved)."""
    chains: dict = {}
    order: list = []
    for r in rows:
        key = r["chain_id"] or f"row{r['rowid']}"
        if key not in chains:
            chains[key] = []
            order.append(key)
        chains[key].append(r)
    jobs = []
    for key in order:
        rs = chains[key]
        ok_rows = [r for r in rs if r["success"]]
        answerer = ok_rows[-1] if ok_rows else None
        last = rs[-1]
        skipped = _skipped(last["skipped"])
        failed_before = [r for r in rs if not r["success"] and not sent_on_row(r, rs)]
        rows_missing = max(len(skipped) + (0 if answerer else 1) - len(failed_before), 0)      # attempts passed over or given up on that left no row
        first = rs[0]
        if rows_missing and skipped:
            first_choice = {"ai": str(skipped[0][0]), "provider": None, "model": None}       # the first choice left no row
        else:
            first_choice = {"ai": None, "provider": first["provider"], "model": first["model"]}
        needed = bool(answerer) and bool(failed_before or skipped or (answerer["stand_in"] if answerer else None))
        total = sum((r["queue_wait"] or 0.0) + (r["elapsed"] or 0.0) for r in rs) + ((last["own_ms"] or 0.0) / 1000.0)
        jobs.append({
            "chain": key, "attempts": len(rs), "answered": answerer is not None, "answerer": answerer, "first_choice": first_choice, "needed_backup": needed,
            "job": next((r["job"] for r in rs if r["job"]), None) or ("decisions" if any(r["provider"] == "Local decision model" or (r["roles_json"] and '"Decisions"' in r["roles_json"]) for r in rs) else None),
            "how": next((r["job_how"] for r in rs if r["job_how"]), None), "total_s": total, "partial": rows_missing > 0, "ts": last["ts"],
            "cold": any(r["cold"] for r in rs),
            "failed_by": [(r["provider"], r["model"]) for r in failed_before],
        })
    return jobs


def chain_summary(j: dict) -> dict:
    """A job without its rows: what the Overview needs (who was asked first, who answered, who failed, whether a backup stepped in, how long it took)."""
    a = j["answerer"]
    return {"job": j["job"], "answered": j["answered"], "backup": j["needed_backup"], "first": j["first_choice"], "answeredBy": (a["provider"], a["model"]) if a else None,
            "failedBy": j["failed_by"], "total": j["total_s"], "partial": j["partial"], "cold": j["cold"], "ts": j["ts"]}


def _is_dialogue(job: Optional[str]) -> bool:
    return bool(job) and str(job).split("/")[0] == "dialogue"


def job_figures(jobs: list, limit_s: float = DIALOGUE_LIMIT_S) -> dict:
    """The Overview's job figures for a set of jobs (the window's)."""
    answered = [j for j in jobs if j["answered"]]
    times = [j["total_s"] for j in answered if not j["cold"]]
    dialogue = [j for j in answered if _is_dialogue(j["job"])]
    within = [j for j in dialogue if j["total_s"] <= limit_s]
    return {
        "jobsHandled": len(jobs),
        "jobsFailed": len(jobs) - len(answered),
        "jobsNeededBackup": sum(1 for j in jobs if j["needed_backup"]),
        "typicalWait": _typical(times, MIN_TYPICAL),
        "p90Wait": _p90(times),
        "dialogue": {"jobs": len(dialogue), "within": len(within), "limitSeconds": limit_s, "partial": sum(1 for j in dialogue if j["partial"]),
                     "typical": _typical([j["total_s"] for j in dialogue if not j["cold"]], MIN_TYPICAL)},
        "coldStarts": sum(1 for j in jobs if j["cold"]),
        "decisions": {"jobs": sum(1 for j in answered if (j["job"] or "").split("/")[0] == "decisions"),          # the Overview's Typical decision wait: the decisions task page's own typical
                      "typical": _typical([j["total_s"] for j in answered if (j["job"] or "").split("/")[0] == "decisions" and not j["cold"]], MIN_TYPICAL)},
    }


# ---- service entries -------------------------------------------------------------------------------------------------------------------------------------------

def entry_id(provider: Optional[str], model: str) -> str:
    return f"{(provider or '').strip().lower()}|{model}".strip("|")


def kind_of_entry(rows: list) -> str:
    """text, decisions, voice, speech to text or other, from what the rows say (a decision model's rows carry the Decisions role or the local decision provider)."""
    for r in rows:
        if r["provider"] == "Local decision model" or (r["roles_json"] and '"Decisions"' in r["roles_json"]) or (r["job"] and str(r["job"]).split("/")[0] == "decisions"):
            return "decisions"
    return "text"


def _words_per_second(r: dict) -> Optional[tuple]:
    ft, el = r["first_token"], r["elapsed"]
    if ft is None or el is None or el - ft < 0.5:
        return None
    if r["out_tokens"]:
        return (r["out_tokens"] / (el - ft)) * 0.75, False
    if r["out_chars"]:
        return (r["out_chars"] / 4.0 / (el - ft)) * 0.75, True
    return None


def build_entry(provider: Optional[str], model: str, rows: list, jobs_by_chain: dict, context: Optional[dict] = None, decision: Optional[dict] = None) -> dict:
    ok = [r for r in rows if r["success"]]
    warm = [r for r in ok if not r["cold"]]
    kind = (context or {}).get("kind") or kind_of_entry(rows)
    stages_all = [r for r in warm if r["first_token"] is not None and r["queue_wait"] is not None and r["own_ms"] is not None]
    wps = [w for w in (_words_per_second(r) for r in warm) if w]
    roles: list = []
    for r in reversed(rows):
        try:
            roles = json.loads(r["roles_json"]) if r["roles_json"] else []
        except (ValueError, TypeError):
            roles = []
        if roles:
            break
    answered_jobs = [j for j in jobs_by_chain.values() if j["answerer"] is not None and (j["answerer"]["provider"], j["answerer"]["model"]) == (provider, model)]
    context = context or {}
    costs = [r for r in ok if r["cost"] is not None]
    left = {c: sum(1 for r in rows if not r["success"] and r["fail_reason"] == c) for c in failure_reasons.LEFT}          # failed attempts where the caller stopped waiting
    worst = next((r for r in reversed(rows) if not r["success"] and r["fail_reason"] not in failure_reasons.LEFT), None)          # the newest failure of the service's own
    measures = {
        "attempts": {"value": len(rows), "n": len(rows), "enough": True},
        "succeeded": {"value": len(ok), "n": len(rows), "enough": True},
        "reliability": {"value": (len(ok) / len(rows)) if rows else None, "n": len(rows), "enough": bool(rows)},
        "answered_jobs": {"value": len(answered_jobs), "n": len(answered_jobs), "enough": True},
        "backup_answers": {"value": sum(1 for j in answered_jobs if j["needed_backup"]), "n": len(answered_jobs), "enough": True},
        "typical_total": _typical([r["elapsed"] for r in warm], MIN_TYPICAL),
        "p90_total": _p90([r["elapsed"] for r in warm]),
        "typical_wait": _typical([r["first_token"] for r in warm if r["first_token"] is not None], MIN_TYPICAL),
        "p90_wait": _p90([r["first_token"] for r in warm if r["first_token"] is not None]),
        "stage_queue": _typical([r["queue_wait"] for r in stages_all], MIN_TYPICAL),
        "stage_sending": _typical([r["own_ms"] / 1000.0 for r in stages_all], MIN_TYPICAL),
        "stage_receiving": _typical([r["elapsed"] - r["first_token"] for r in stages_all], MIN_TYPICAL),
        "words_per_second": {**_typical([w[0] for w in wps], MIN_TYPICAL), "estimated": any(w[1] for w in wps)},
        "cold_starts": {"value": sum(1 for r in rows if r["cold"]), "n": len(rows), "enough": True},
        "tokens_in": {"value": sum(r["tokens_in"] or 0 for r in ok) if any(r["tokens_in"] is not None for r in ok) else None, "n": sum(1 for r in ok if r["tokens_in"] is not None), "enough": True},
        "tokens_out": {"value": sum(r["out_tokens"] or 0 for r in ok) if any(r["out_tokens"] is not None for r in ok) else None, "n": sum(1 for r in ok if r["out_tokens"] is not None), "enough": True},
        "cost": {"value": sum(r["cost"] for r in costs) if costs else None, "n": len(costs), "of": len(ok), "enough": True},
        "last_request": {"value": max((r["ts"] for r in rows), default=None), "n": len(rows), "enough": True},
        "last_reply": {"value": max((r["ts"] for r in ok), default=None), "n": len(ok), "enough": True},
    }
    if decision:                                            # a decision model's own figures (the Decisions page's: answered, and how sure it said it was)
        measures["certainty"] = {"value": decision.get("certainty"), "n": decision.get("answered") or 0, "enough": decision.get("certainty") is not None and (decision.get("answered") or 0) >= MIN_TYPICAL}
        measures["answered"] = {"value": decision.get("answered"), "n": decision.get("answered") or 0, "enough": True}
        measures["passed"] = {"value": decision.get("passed"), "n": decision.get("passed") or 0, "enough": True}
    known_kinds = {k for d in MEASURE_DEFINITIONS for k in d["kinds"]}
    allowed = {d["id"] for d in MEASURE_DEFINITIONS if kind in d["kinds"]} if kind in known_kinds else set(GENERIC_IDS)
    return {"leftBySkyrimNet": left[failure_reasons.GAVE_UP], "leftByTest": left[failure_reasons.TEST_LEFT],
        "lastFailAt": worst["ts"] if worst else None, "lastFailCredits": failure_reasons.out_of_credits(worst) if worst else False,
        "id": entry_id(provider, model), "model": model, "name": context.get("name") or model, "kind": kind, "provider": provider, "where": context.get("where") or provider,
        "status": context.get("status"), "checkedAt": context.get("checkedAt"), "jobs": context.get("jobs") if context.get("jobs") is not None else roles,
        "measures": {k: v for k, v in measures.items() if k in allowed},
    }


def shared_record(db: str, window: str = "hour", now: Optional[float] = None, context_for: Optional[Callable[[Optional[str], str], dict]] = None,
                  extra_entries: Optional[list] = None, limit_s: float = DIALOGUE_LIMIT_S, include_chains: bool = False,
                  decision_step_of: Optional[Callable[[Optional[str]], Optional[str]]] = None) -> dict:
    """The one record the screens draw from: {"window", "since", "jobs": job figures, "entries": [...], "definitions": ...}. `context_for(provider, model)` may give
    {"name", "where", "status", "checkedAt", "jobs"} for an entry; `extra_entries` are entries built elsewhere (a voice or speech-to-text service that has no model rows here)."""
    import time as _time
    now = _time.time() if now is None else now
    since = window_start(window, now)
    rows = read_rows(db, since)
    jobs = build_jobs(rows)
    by_chain = {j["chain"]: j for j in jobs}
    groups: dict = {}
    for r in rows:
        groups.setdefault((r["provider"], r["model"]), []).append(r)
    dstats: dict = {}
    if decision_step_of is not None:
        try:
            import decision_stats
            dstats = decision_stats.model_stats(db, since if since is not None else 0.0)
        except Exception:
            dstats = {}
    entries = []
    for (p, m), rs in sorted(groups.items(), key=lambda kv: (kv[0][1], kv[0][0] or "")):
        e = build_entry(p, m, rs, by_chain, context_for(p, m) if context_for else None)
        if e["kind"] == "decisions" and dstats:
            step = decision_step_of(p)
            if step in dstats:
                e = build_entry(p, m, rs, by_chain, context_for(p, m) if context_for else None, dstats[step])
        entries.append(e)
    entries.extend(extra_entries or [])
    out = {"window": window, "since": since, "now": now, "jobs": job_figures(jobs, limit_s), "entries": entries, "definitions": definitions()}
    if include_chains:
        out["chains"] = [chain_summary(j) for j in jobs]
    return out


def _not_skipped(have: set) -> str:
    """The voice_log rows that count as asked of the voice: a line SkyrimNet hung up on (result `skipped`, saved since 2026-12-03) is neither a success nor a failure."""
    return "(result IS NULL OR result != 'skipped')" if "result" in have else "1=1"


def voice_entry(db: str, since: Optional[float], name: str, where: str, status: Optional[str] = None, checked_at: Optional[float] = None) -> dict:
    """The voice service's entry, from the one small row saved per spoken line (voice_log: seconds from asking to the finished line, and whether it worked)."""
    with closing(speed_store.reader(db)) as conn:
        have = {r[1] for r in conn.execute("PRAGMA table_info(voice_log)")}
        cols = "ts, seconds, ok" + (", waited, spoke" if {"waited", "spoke"} <= have else ", NULL, NULL")
        rows = conn.execute("SELECT " + cols + " FROM voice_log WHERE " + _not_skipped(have) + (" AND ts >= ?" if since is not None else "") + " ORDER BY ts",
                            (since,) if since is not None else ()).fetchall()
    ok = [r for r in rows if r[2]]
    secs = [r[1] for r in ok]
    measures = {
        "attempts": {"value": len(rows), "n": len(rows), "enough": True},
        "succeeded": {"value": len(ok), "n": len(rows), "enough": True},
        "reliability": {"value": (len(ok) / len(rows)) if rows else None, "n": len(rows), "enough": bool(rows)},
        "typical_total": _typical(secs, MIN_TYPICAL),
        "p90_total": _p90(secs),
        "voice_wait": _typical([r[3] for r in ok if r[3] is not None], MIN_TYPICAL),
        "voice_speak": _typical([r[4] for r in ok if r[4] is not None], MIN_TYPICAL),
        "lines": {"value": len(rows), "n": len(rows), "enough": True},
        "last_request": {"value": max((r[0] for r in rows), default=None), "n": len(rows), "enough": True},
        "last_reply": {"value": max((r[0] for r in ok), default=None), "n": len(ok), "enough": True},
    }
    return {"id": "voice|" + name, "name": name, "kind": "voice", "provider": None, "where": where, "status": status, "checkedAt": checked_at, "jobs": ["Voice"], "measures": measures}


# ---- the model page ---------------------------------------------------------------------------------------------------------------------------------------------

STAGE_DEFS = (("stage_queue", "Time in queue", "Waiting in line for its turn."),
              ("stage_sending", "Sending request", "MultiProxy getting the request ready and on its way, plus any work it does after the reply."),
              ("typical_wait", "Waiting for response", "Waiting for the AI to think."),
              ("stage_receiving", "Receiving the response", "Downloading the reply."))
LAST_REPLIES = 40
TOP_TASKS = 5


def _axis(rows: list) -> float:
    """The one scale every model's last replies are drawn on: the slowest reply in the window, rounded up to a whole 5 seconds (at least 5)."""
    top = max((r["elapsed"] for r in rows if r["success"] and r["elapsed"]), default=0.0)
    return float(max(5, math.ceil(top / 5.0) * 5))


def failures_page(db: str, ids: list, window: str = "hour", now: Optional[float] = None, job_label: Optional[Callable[[str], str]] = None) -> dict:
    """The failed requests of one service (all its entries `ids` from the shared record) in a window, for that service's own page: a one-line summary of why, then the failures
    grouped (same task, same reason, same "What stepped in" = one line with a count and the times). Each carries the plain reason (failure_reasons.describe), the service's own
    cleaned words when it gave any, and what stepped in (stepped_in). Counts, times, names and the service's own error words only: never a prompt, a reply or a key."""
    import time as _time
    now = _time.time() if now is None else now
    window = window if window in WINDOWS else "hour"
    since = window_start(window, now)
    rows = read_rows(db, since)
    chains = _chains(rows)
    by_chain = {j["chain"]: j for j in build_jobs(rows)}
    wanted = set(ids or [])
    groups: dict = {}
    total = 0
    for row in rows:
        if row["success"] or entry_id(row["provider"], row["model"]) not in wanted:
            continue
        total += 1
        said = failure_reasons.describe(row)
        key = row["chain_id"] or f"row{row['rowid']}"
        who, step = stepped_in(row, chains[key], by_chain[key]["answerer"])
        task = (job_label(row["job"]) if (job_label and row["job"]) else None) or (row["job"] or "Not named")
        g = groups.setdefault((task, said["reason"], step), {"task": task, "reason": said["reason"], "left": said["left"], "coveredBy": who, "stepped": step, "details": None,
                                                           "status": row.get("fail_status"), "times": [], "waits": []})
        g["times"].append(row["ts"])
        g["waits"].append(said["after"])
        g["details"] = said["said"] or g["details"]
    return _finish_groups(groups, window, total, {})


def requests_failures_page(db: str, kind: str = "failed", window: str = "hour", now: Optional[float] = None, job_label: Optional[Callable[[str], str]] = None,
                           keep: Optional[Callable[[Optional[str], Optional[str]], bool]] = None) -> dict:
    """The Speeds "Failures" view: one item per ORIGINAL REQUEST (a chain), counted exactly as the Overview's tiles count them (job_figures): kind "failed" is the requests no backup
    rescued (`jobsFailed`), kind "saved" the requests a backup rescued (`jobsNeededBackup`), so a tile and this page always agree (with no `keep` filter). The row shown for a request is
    the attempt that matters: the last failure for a request that failed for good, the first failure for one a backup saved (a request whose first choice was passed over leaves no row: it is
    shown as timed out, with the model it named). Identical items (task, service, model, reason, who stepped in) are grouped with a count and their times. Names, plain reasons and the
    service's own cleaned words only: never a prompt, a reply or a key. `keep(provider, model)` narrows to one place (the Where filter)."""
    import time as _time
    now = _time.time() if now is None else now
    window = window if window in WINDOWS else "hour"
    kind = "saved" if kind == "saved" else "failed"
    rows = read_rows(db, window_start(window, now))
    by_chain = _chains(rows)
    groups: dict = {}
    total = 0
    for j in build_jobs(rows):
        if (kind == "failed" and j["answered"]) or (kind == "saved" and not j["needed_backup"]):
            continue
        chain = by_chain.get(j["chain"], [])
        fails = [r for r in chain if not r["success"] and not sent_on_row(r, chain)]
        row = (fails[-1] if kind == "failed" else fails[0]) if fails else None
        provider, model = (row["provider"], row["model"]) if row else (None, (j["first_choice"] or {}).get("ai"))
        if keep is not None and not keep(provider, model):
            continue
        total += 1
        a = j["answerer"]
        if row:
            said = failure_reasons.describe(row)
            who, step = stepped_in(row, chain, a)
        else:                                  # the first choice left no row: what MultiProxy's route noted when it moved on
            skipped = _skipped(a["skipped"]) if a else []
            why = str(skipped[0][1]) if skipped and len(skipped[0]) > 1 else ""
            said = {"reason": failure_reasons.skipped_words(why), "after": None, "said": None, "left": False}
            who = (a.get("provider") or a.get("model")) if a else None
            step = failure_reasons.STEP_ANSWERED.format(who=who) if a else failure_reasons.STEP_NONE
        task = (job_label(j["job"]) if (job_label and j["job"]) else None) or (j["job"] or "Not named")
        g = groups.setdefault((task, provider, model, said["reason"], step), {"task": task, "service": provider, "model": model, "entry": entry_id(provider, model) if provider or model else None,
                                                                             "reason": said["reason"], "left": said["left"], "coveredBy": who, "stepped": step, "details": None,
                                                                             "times": [], "waits": []})
        g["times"].append(j["ts"])
        g["waits"].append(said["after"])
        g["details"] = said["said"] or g["details"]
    return _finish_groups(groups, window, total, {"kind": kind})


def model_page(db: str, wanted: str, window: str = "today", now: Optional[float] = None, decision_step_of: Optional[Callable] = None) -> Optional[dict]:
    """Everything the model page shows for one service entry (its `id` from the shared record), or None when the window has no replies for it. Plain data: the page draws it."""
    import time as _time
    now = _time.time() if now is None else now
    since = window_start(window, now)
    rows = read_rows(db, since)
    jobs = build_jobs(rows)
    by_chain = {j["chain"]: j for j in jobs}
    mine = [r for r in rows if entry_id(r["provider"], r["model"]) == wanted]
    if not mine:
        return None
    provider, model = mine[0]["provider"], mine[0]["model"]
    decision = None
    entry = build_entry(provider, model, mine, by_chain)
    if entry["kind"] == "decisions" and decision_step_of is not None:
        try:
            import decision_stats
            decision = decision_stats.model_stats(db, since if since is not None else 0.0).get(decision_step_of(provider))
        except Exception:
            decision = None
        if decision:
            entry = build_entry(provider, model, mine, by_chain, None, decision)
    ok = [r for r in mine if r["success"]]
    warm = [r for r in ok if not r["cold"]]
    # what went wrong, and what covered it
    problems = []
    chains = _chains(rows)
    for row in mine:
        if row["success"]:
            continue
        chain = by_chain[row["chain_id"] or f"row{row['rowid']}"]
        a = chain["answerer"]
        said = failure_reasons.describe(row)
        who, step = stepped_in(row, chains[row["chain_id"] or f"row{row['rowid']}"], a)
        a = a if who else None
        problems.append({"ts": row["ts"], "job": row["job"], "why": failure_reasons.with_wait(said["reason"], [said["after"]]), "said": said["said"], "stepped": step,
                         "coveredBy": ({"provider": a["provider"], "model": a["model"], "id": entry_id(a["provider"], a["model"])} if a else None),
                         "extraWait": ((row["elapsed"] or 0.0) + (row["queue_wait"] or 0.0)) if a else None})
    problems.sort(key=lambda x: -x["ts"])
    # where the time goes: the four stage typicals, their shares of the whole, and the whole
    m = entry["measures"]
    stages = [{"id": i, "label": lbl, "hover": hov, "seconds": (m.get(i) or {}).get("value"), "n": (m.get(i) or {}).get("n", 0)} for i, lbl, hov in STAGE_DEFS if i in m]
    known = [x for x in stages if x["seconds"] is not None]
    total = sum(x["seconds"] for x in known)
    for x in stages:
        x["share"] = (x["seconds"] / total) if (x["seconds"] is not None and total > 0) else None
    whole = (m.get("typical_total") or {}).get("value")
    # last replies on one shared scale
    last = [{"s": r["elapsed"], "ok": bool(r["success"])} for r in mine[-LAST_REPLIES:]]
    # tasks it serves: configured (from its snapshot of the roles) and actually used
    by_job: dict = {}
    for r in mine:
        k = (r["job"] or "").split("/")[0] or None
        if k is None:
            continue
        d = by_job.setdefault(k, {"job": k, "handled": 0, "secs": []})
        d["handled"] += 1
        if r["success"] and not r["cold"] and r["elapsed"] is not None:
            d["secs"].append(r["elapsed"])
    tasks = sorted(({"job": d["job"], "handled": d["handled"], "finished": median(d["secs"])} for d in by_job.values()), key=lambda t: -t["handled"])
    # the rest
    checked = [r for r in ok if r["reply_repair"]]
    costs = [r for r in ok if r["cost"] is not None]
    tins = [r["tokens_in"] for r in ok if r["tokens_in"] is not None]
    busy_one = [r["elapsed"] for r in warm if r["in_flight"] == 1]
    busy_more = [r["elapsed"] for r in warm if (r["in_flight"] or 0) > 1]
    extras = {
        "cold": sum(1 for r in mine if r["cold"]),
        "repaired": sum(1 for r in checked if r["reply_repair"] == "repaired"), "askedAgain": sum(1 for r in checked if r["reply_repair"] == "asked_again"), "checked": len(checked),
        "promptTypical": median(tins) if tins else None, "promptLargest": max(tins) if tins else None, "promptN": len(tins),
        "tokensIn": (m.get("tokens_in") or {}).get("value"), "tokensOut": (m.get("tokens_out") or {}).get("value"),
        "cost": {"amount": sum(r["cost"] for r in costs) if costs else None, "n": len(costs), "of": len(ok)},
        "settings": len({r["setup_fp"] for r in mine if r["setup_fp"]}),
        "busyAloneSeconds": median(busy_one) if len(busy_one) >= MIN_TYPICAL else None, "busyOthersSeconds": median(busy_more) if len(busy_more) >= MIN_TYPICAL else None,
    }
    return {"entry": entry, "window": window, "now": now, "problems": problems, "stages": stages, "whole": whole, "last": last, "axisMax": _axis(rows), "tasks": tasks, "extras": extras,
            "decision": ({"answered": decision.get("answered"), "certainty": decision.get("certainty"), "passed": decision.get("passed")} if decision else None)}


# The voice's own page (2026-12-03): every voice line, newest first. The words a Result says, from what was saved with the line (voice_service.voice_line_row). Never guessed:
# a line saved before the reasons were kept says so.
VOICE_LINE_REASONS = {          # (Gemini, 2026-12-04: the lead-in, then what comes after "Not made: ")
    "stuck": ("Voice stuck busy", "the voice was stuck busy"),
    "queue": ("Waited too long for turn", "waited too long for its turn"),
    "timeout": ("No reply in time", "took too long"),
    "stopped": ("Voice engine stopped", "the voice engine stopped"),
    "unreachable": ("Can't reach voice device", "the PC running the voice didn't answer"),
    "unfinished": ("Voice couldn't finish", "the voice couldn't finish it"),
    "no_words": ("No words in clip", "the voice clip has no words"),
    "partway": ("Stopped partway through", "it stopped partway through"),
}
VOICE_LINE_SHOWS = ("all", "notplayed", "stream", "standard")          # the filter chips: All / Not played / Streaming / Standard
VOICE_LINES_FIRST = 50                                                   # rows the table shows first; Show more adds as many again
_VOICE_LINE_COLS = ("ts", "voice", "words", "waited", "first_chunk", "spoke", "audio", "mode", "result", "reason", "said", "new_voice", "dry", "ok", "seconds", "who")


def voice_line_result(result: Optional[str], ok, reason: Optional[str], said: Optional[str], dry: Optional[int]) -> dict:
    """What the Result column says for one line, and its dot: {kind, text, level} (level ok = green, warn = amber, off = grey)."""
    kind = result or ("played" if ok else "not_made")
    if kind == "played":
        if dry:
            n = int(dry)
            return {"kind": kind, "text": f"Played with gaps · Played with {n} short gap" + ("" if n == 1 else "s") + ".", "level": "warn"}          # (the sound would have run out before the next piece came: voice_inworld.DryWatch)
        return {"kind": kind, "text": "Played", "level": "ok"}
    if kind == "skipped":
        return {"kind": kind, "text": "Skipped: SkyrimNet moved on", "level": "off"}
    if result is None:
        lead, why = "Reason not saved", "reason wasn't saved (older line)"
    elif reason in VOICE_LINE_REASONS:
        lead, why = VOICE_LINE_REASONS[reason]
    else:
        said = str(said or "").strip().rstrip(".")          # (the message the line got, as it was shown)
        lead, why = ("Voice line not made", said) if said else ("Reason not saved", "reason wasn't saved")
    return {"kind": "not_made", "text": f"{lead} · Not made: {why}.", "level": "warn"}


def voice_lines(db: str, since: Optional[float], show: str = "all", limit: int = VOICE_LINES_FIRST) -> dict:
    """The table of voice lines: {rows (newest first, at most `limit`), total (lines matching `show`), shown}. Names, numbers and times only: the words of a line are never saved."""
    show = show if show in VOICE_LINE_SHOWS else "all"
    with closing(speed_store.reader(db)) as conn:
        have = {r[1] for r in conn.execute("PRAGMA table_info(voice_log)")}
        cols = ", ".join(c if c in have else "NULL" for c in _VOICE_LINE_COLS)
        where = ["ts >= ?"] if since is not None else []
        args: list = [since] if since is not None else []
        if show == "notplayed":
            where.append("ok = 0")
        elif show == "stream":
            where.append("mode = 'stream'" if "mode" in have else "0")
        elif show == "standard":
            where.append("(mode IS NULL OR mode != 'stream')" if "mode" in have else "1=1")
        cond = (" WHERE " + " AND ".join(where)) if where else ""
        total = conn.execute("SELECT COUNT(*) FROM voice_log" + cond, args).fetchone()[0]
        got = conn.execute("SELECT " + cols + " FROM voice_log" + cond + " ORDER BY ts DESC, rowid DESC LIMIT ?", args + [max(1, int(limit))]).fetchall()
        longest = (conn.execute("SELECT MAX(LENGTH(voice)) FROM voice_log" + (" WHERE ts >= ?" if since is not None else ""), (since,) if since is not None else ()).fetchone()[0]
                   if "voice" in have else None)          # (the longest voice name in the whole window, whatever the filter: the Voice column is sized once and never moves)
        longest_who = (conn.execute("SELECT MAX(LENGTH(who)) FROM voice_log" + (" WHERE ts >= ?" if since is not None else ""), (since,) if since is not None else ()).fetchone()[0]
                       if "who" in have else None)          # (the same for the Who column: the speaker's name SkyrimNet's log gave, 2026-12-04)
    rows = []
    for ts, voice, words, waited, first, spoke, audio, mode, result, reason, said, new_voice, dry, ok, seconds, who in got:
        stream = mode == "stream"
        res = voice_line_result(result, ok, reason, said, dry)
        rows.append({"ts": ts, "who": who, "voice": voice, "words": words, "waited": waited, "first": first if stream else None, "made": spoke,
                     "speech": audio if res["kind"] == "played" else None, "how": "Streaming" if stream else "Standard", "result": res, "newVoice": bool(new_voice)})
    return {"rows": rows, "total": total, "show": show, "limit": int(limit), "voiceChars": int(longest or 0), "whoChars": int(longest_who or 0)}


def voice_tiles(db: str, since: Optional[float]) -> dict:
    """The voice page's four tiles. Typical = the median (the same `_typical` as every other figure on these pages, with its minimum number of lines). The wait for the first
    sound is the first piece's time for a Streaming line and the whole line's time for a Standard one (its sound comes all at once)."""
    with closing(speed_store.reader(db)) as conn:
        have = {r[1] for r in conn.execute("PRAGMA table_info(voice_log)")}
        cols = ", ".join(c if c in have else "NULL" for c in ("ok", "seconds", "spoke", "mode", "first_chunk"))
        got = conn.execute("SELECT " + cols + " FROM voice_log" + (" WHERE ts >= ?" if since is not None else ""), (since,) if since is not None else ()).fetchall()
    played = [r for r in got if r[0]]
    first = [(r[4] if r[3] == "stream" else r[1]) for r in played]
    return {"lines": len(got), "played": len(played), "notPlayed": len(got) - len(played),
            "firstSound": _typical([x for x in first if x is not None], MIN_TYPICAL), "made": _typical([r[2] for r in played if r[2] is not None], MIN_TYPICAL)}


def voice_page(db: str, name: str, window: str = "today", now: Optional[float] = None, where: str = "", status: Optional[str] = None, show: str = "all",
               limit: int = VOICE_LINES_FIRST) -> dict:
    """The voice service's model page: its own figures and tiles, the two parts of a spoken line (waiting in the voice queue, then speaking), the last lines, and every voice line
    (newest first, `show` = one of VOICE_LINE_SHOWS, at most `limit`)."""
    import time as _time
    now = _time.time() if now is None else now
    since = window_start(window, now)
    entry = voice_entry(db, since, name, where, status)
    with closing(speed_store.reader(db)) as conn:
        have = {r[1] for r in conn.execute("PRAGMA table_info(voice_log)")}
        cols = "ts, seconds, ok" + (", waited, spoke" if {"waited", "spoke"} <= have else ", NULL, NULL")
        rows = conn.execute("SELECT " + cols + " FROM voice_log WHERE " + _not_skipped(have) + (" AND ts >= ?" if since is not None else "") + " ORDER BY ts",
                            (since,) if since is not None else ()).fetchall()
    m = entry["measures"]
    stages = [{"id": i, "label": lbl, "hover": hov, "seconds": (m.get(i) or {}).get("value"), "n": (m.get(i) or {}).get("n", 0)}
              for i, lbl, hov in (("voice_wait", "Wait to speak", "Waiting in the voice queue for its turn."), ("voice_speak", "Speak time", "The voice engine making the sound."))]
    total = sum(x["seconds"] for x in stages if x["seconds"] is not None)
    for x in stages:
        x["share"] = (x["seconds"] / total) if (x["seconds"] is not None and total > 0) else None
    top = max((r[1] for r in rows if r[2]), default=0.0)
    return {"entry": entry, "window": window, "now": now, "problems": [], "voiceLines": voice_lines(db, since, show, limit), "voiceTiles": voice_tiles(db, since),
            "stages": stages, "whole": (m.get("typical_total") or {}).get("value"), "last": [{"s": r[1], "ok": bool(r[2])} for r in rows[-LAST_REPLIES:]], "axisMax": float(max(5, math.ceil(top / 5.0) * 5)),
            "tasks": [{"job": "voice", "handled": len(rows), "finished": (m.get("typical_total") or {}).get("value")}] if rows else [],
            "extras": {"cold": 0, "repaired": 0, "askedAgain": 0, "checked": 0, "promptTypical": None, "promptLargest": None, "promptN": 0, "tokensIn": None, "tokensOut": None,
                       "cost": {"amount": None, "n": 0, "of": 0}, "settings": 0, "busyAloneSeconds": None, "busyOthersSeconds": None}, "decision": None}


# ---- the task page ----------------------------------------------------------------------------------------------------------------------------------------------

def job_page(db: str, key: str, window: str = "today", now: Optional[float] = None) -> dict:
    """What the task page shows for one task (SkyrimNet's key, e.g. "dialogue"): the summary of its requests, and per service that answered or was tried for it: how many requests it answered,
    its successful attempts, its typical time and when it last answered. The ORDER (first choice, backups) is not here: it is the player's route, which the page takes from the Overview's task list."""
    import time as _time
    now = _time.time() if now is None else now
    since = window_start(window, now)
    rows = read_rows(db, since)
    jobs = [j for j in build_jobs(rows) if (j["job"] or "").split("/")[0] == key]
    chains = {j["chain"] for j in jobs}
    mine = [r for r in rows if (r["chain_id"] or f"row{r['rowid']}") in chains]
    answered = [j for j in jobs if j["answered"]]
    times = [j["total_s"] for j in answered if not j["cold"]]
    by_entry: dict = {}
    for r in mine:
        d = by_entry.setdefault(entry_id(r["provider"], r["model"]), {"id": entry_id(r["provider"], r["model"]), "provider": r["provider"], "model": r["model"], "attempts": 0, "ok": 0, "secs": [], "answered": 0, "last": None})
        d["attempts"] += 1
        if r["success"]:
            d["ok"] += 1
            if not r["cold"] and r["elapsed"] is not None:
                d["secs"].append(r["elapsed"])
            d["last"] = max(d["last"] or 0, r["ts"])
    for j in answered:
        a = j["answerer"]
        by_entry[entry_id(a["provider"], a["model"])]["answered"] += 1
    services = [{"id": d["id"], "provider": d["provider"], "model": d["model"], "answered": d["answered"], "attempts": d["attempts"], "ok": d["ok"],
                 "finished": median(d["secs"]) if len(d["secs"]) >= MIN_TYPICAL else None, "finishedN": len(d["secs"]), "lastReply": d["last"]} for d in by_entry.values()]
    hows = {j["how"] for j in jobs if j["how"]}
    return {"job": key, "window": window, "now": now,
            "summary": {"handled": len(jobs), "byFirstChoice": sum(1 for j in answered if not j["needed_backup"]), "neededBackup": sum(1 for j in jobs if j["needed_backup"]),
                        "failed": len(jobs) - len(answered), "typical": _typical(times, MIN_TYPICAL), "p90": _p90(times), "partial": sum(1 for j in jobs if j["partial"])},
            "services": services, "matchedByDefault": bool(jobs) and "recognised" in hows and not ({"name", "hint"} & hows)}
