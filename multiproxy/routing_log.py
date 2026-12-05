"""The routing history (Routing 5.0 step 2, design/routing-5-0-spec.md sections 4, 5 and 6): one small row per request a saved flow answered, and the counts the flow map reads.

It is its own table (`routing_log`) in the Speeds history file, made by speed_store.prepare and written by its background writer, so a request never waits for it. What 4.x
never recorded is not made up: the table starts empty and `routing_meta.since` says when it began. A row holds names, reasons and times only, never a prompt, a reply or a key:

    ts, request_id
    task       the flow that answered (a task's key, or "everything_else");  asked: the task the request was recognised as ("a/b" when two cannot be told apart)
    version    the saved setup it used (routing_store.setup_version);  how: its rule;  flow: its models in saved order (JSON)
    answered   the model that answered (NULL when none did);  result: "ok", "failed" or "gave up" (SkyrimNet stopped waiting)
    moves      JSON [[from, to, why]]: every real move from one model to the next ("failed (503)", "busy", "empty reply", "too slow", "device didn't answer")
    rested     JSON [model]: passed by while resting, ahead of the one that answered
    slow       JSON [[model, seconds]]: attempts cancelled by the "no first word after" limit
    test       1 for a test run: kept, and never counted

A test writes nothing else anywhere in the history, so no other page can count it by mistake. Nothing from MultiProxy is imported here.
"""
import json
import time
from contextlib import closing
from typing import Optional

import speed_store

TABLE = "routing_log"
COLUMNS = ("ts", "request_id", "task", "asked", "version", "how", "flow", "answered", "result", "moves", "rested", "slow", "test")
WEEK_S = 168 * 3600.0                   # "7 days" is the last 168 hours


def _json(value) -> str:
    return json.dumps(value, separators=(",", ":"))


def write(db: str, *, ts: float, request_id: str, task: str, asked: Optional[str], version: str, how: str, flow: list, answered: Optional[str], result: str,
          moves: list, rested: list, slow: list, test: bool) -> None:
    """Queue one row; returns at once."""
    speed_store.enqueue_row(db, COLUMNS, (ts, request_id, task, asked, version, how, _json(flow), answered, result, _json([list(m) for m in moves]), _json(rested),
                                          _json([list(s) for s in slow]), 1 if test else 0), table=TABLE)


def midnight(now: float) -> float:
    """The start of today on this PC's own clock."""
    t = time.localtime(now)
    return time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 0, 0, 0, 0, 0, -1))


# One read for the whole page: rows that differ only in time are added together in the database, so what comes back is a handful of lines however long the history is. The
# index `idx_routing_log_counts` holds every column it needs, so the table itself is not read.
_COUNT_SQL = ("SELECT task, how, answered, result, moves, rested, COUNT(*), SUM(ts >= ?) FROM routing_log INDEXED BY idx_routing_log_counts "
              "WHERE ts >= ? AND test = 0 GROUP BY task, how, answered, result, moves, rested")


def read(db: str, now: Optional[float] = None) -> dict:
    """{"since": when these counts began (None when not known), "midnight", "weekStart", "rows": [(task, how, answered, result, moves, rested, in 7 days, today)]}.
    Raises on a read error."""
    now = time.time() if now is None else now
    day, week = midnight(now), now - WEEK_S
    with closing(speed_store.reader(db)) as conn:
        rows = conn.execute(_COUNT_SQL, (day, min(week, day))).fetchall()
        began = conn.execute("SELECT MIN(since) FROM routing_meta").fetchone()
    return {"since": began[0] if began else None, "midnight": day, "weekStart": week, "rows": rows}


def _blank() -> dict:
    return {"answered": {}, "passedOn": {}, "moves": [], "total": 0, "unanswered": 0}


def summarize(rows: list, keys) -> dict:
    """The counts of one entry (every task it covers): {"today": {...}, "week": {...}, "backupUsedToday": bool}. Each period: `answered` {model: requests it answered}, each
    request once; `passedOn` {model: real moves away from it}; `moves` [{"from", "to", "n"}], only between the two models named; `total` requests answered; `unanswered`."""
    keys = set(keys)
    out = {"today": _blank(), "week": _blank(), "backupUsedToday": False}
    pairs = {"today": {}, "week": {}}
    for task, how, answered, result, moves, rested, week_n, today_n in rows:
        if task not in keys:
            continue
        try:
            moves, rested = json.loads(moves or "[]"), json.loads(rested or "[]")
        except ValueError:
            continue
        for period, n in (("week", week_n), ("today", today_n or 0)):
            if not n:
                continue
            got = out[period]
            if answered and result == "ok":
                got["answered"][answered] = got["answered"].get(answered, 0) + n
                got["total"] += n
            else:
                got["unanswered"] += n
            for move in moves:
                a, b = move[0], move[1]
                got["passedOn"][a] = got["passedOn"].get(a, 0) + n
                pairs[period][(a, b)] = pairs[period].get((a, b), 0) + n
        if today_n and result == "ok" and (moves or (how == "order" and rested)):
            out["backupUsedToday"] = True
    for period, found in pairs.items():
        out[period]["moves"] = [{"from": a, "to": b, "n": n} for (a, b), n in sorted(found.items())]
    return out
