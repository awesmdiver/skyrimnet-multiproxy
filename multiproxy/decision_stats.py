"""The Decisions page's per-model figures (2026-11-21): for each model in "Who answers decisions", how many decisions it gave the final answer to, its share, how sure it said it was
on average, and how often it was asked and passed (too slow, not sure enough, or failed). Read from the two small tables the proxy writes (`decision_answer_log`, `decision_pass_log`):
names, numbers and times only. A window is a query on the row times; nothing is pruned.

    window_start("hour" | "today" | "all", now, day_start) -> the first second that counts (0.0 for all time)
    model_stats(db, since) -> {model id: {"answered", "certainty" (0..1 or None), "passed"}}
    page_figures(db, ids, window, now, day_start) -> {"window", "rows": {id: {...}}} for the ids in the page's list, shares added up to 100
"""
import sqlite3
from contextlib import closing
from typing import Optional

import speed_store

WINDOWS = ("hour", "today", "all")
DEFAULT_WINDOW = "today"
PASS_REASONS = ("slow", "unsure", "failed")


def window_start(window: str, now: float, day_start: float) -> float:
    """"hour" is the last 3600 seconds, "today" is since local midnight (`day_start`), anything else is all time (every row there is)."""
    if window == "hour":
        return now - 3600.0
    if window == "today":
        return day_start
    return 0.0


def model_stats(db: str, since: float) -> dict:
    """Per model id since `since`. A history file from before these tables existed (or one that cannot be read) gives {}: the page shows dashes, never an invented figure."""
    out: dict = {}
    try:
        with closing(speed_store.reader(db)) as conn:
            for model, n, conf_n, conf_sum in conn.execute("SELECT model, COUNT(*), COUNT(confidence), SUM(confidence) FROM decision_answer_log WHERE ts >= ? GROUP BY model", (since,)):
                out[model] = {"answered": int(n), "certainty": (conf_sum / conf_n) if conf_n else None, "passed": 0}
            for model, n in conn.execute("SELECT model, COUNT(*) FROM decision_pass_log WHERE ts >= ? GROUP BY model", (since,)):
                out.setdefault(model, {"answered": 0, "certainty": None, "passed": 0})["passed"] = int(n)
    except sqlite3.Error:
        return {}
    return out


def page_figures(db: str, ids: list, window: Optional[str], now: float, day_start: float) -> dict:
    """The figures for the rows `ids` (the page's list, in its order). Shares are whole numbers over the rows listed and add up to 100 (the Overview's own rounding); a model with nothing
    in the window has all four figures None, which the page draws as dashes."""
    import overview                                                                           # (the one shared rounding; imported here so this file stays light to load)
    window = window if window in WINDOWS else DEFAULT_WINDOW
    stats = model_stats(db, window_start(window, now, day_start))
    answered = [stats.get(i, {}).get("answered", 0) for i in ids]
    shares = overview._whole_shares(answered)
    rows = {}
    for i, n, share in zip(ids, answered, shares):
        s = stats.get(i)
        if not s or not (n or s["passed"]):
            rows[i] = {"answered": None, "share": None, "certainty": None, "passed": None}
            continue
        rows[i] = {"answered": n, "share": share, "certainty": None if s["certainty"] is None else round(100 * s["certainty"]), "passed": s["passed"]}
    return {"window": window, "rows": rows}
