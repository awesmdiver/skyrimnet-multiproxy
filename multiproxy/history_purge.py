"""Stored history: how big it is, how long to keep it, and deleting what is older (2026-11-21).

Nothing here runs unless the person turned it on: the default is to keep everything. The history is the reply history file (`speed_history.db`: every table that has a time column `ts`,
found by asking the database, so a table added later is covered without touching this file) and the benchmark runs folder. NEVER touched: settings, keys, saved lists, model files, a run
that is queued or running, and anything newer than the cut-off. The cut-off for a number of months or years is calendar-based: counted back from now by whole calendar months, a day
past the end of the shorter month falling on that month's last day (6 months before 31 August is the last day of February).

Nothing from MultiProxy is imported here (tests use it on its own).
"""
import csv
import datetime
import logging
import os
import re
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from typing import Callable, Optional

log = logging.getLogger("proxy")

UNITS = ("days", "weeks", "months", "years")
MAX_YEARS = 100
# a table name that is safe to put in a statement: the names come from the database's own list, and are still checked
_SAFE_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
BATCH = 5000

KEEP_FOREVER = {"forever": True, "n": 6, "unit": "months"}
REFUSED_LINE = "Number out of range · Enter a whole number from 1 up, and no more than 100 years."


class Refused(ValueError):
    """A keep-for value that is not allowed. The message is the one plain line shown under the box."""


def clean_keep(value) -> dict:
    """The saved choice, made safe to read: anything missing or damaged is 'keep forever'. A number and unit typed earlier are remembered while it is on forever."""
    typed = isinstance(value, dict) and _ok(value.get("n"), value.get("unit"))
    out = dict(KEEP_FOREVER)
    if typed:
        n, unit = validate(value["n"], value["unit"])
        out.update(n=n, unit=unit)
        if value.get("forever") is False:
            out["forever"] = False
    return out


def _ok(n, unit) -> bool:
    try:
        validate(n, unit)
        return True
    except Refused:
        return False


def validate(n, unit) -> tuple:
    """(whole number, unit) or Refused: a blank, zero, negative, fractional or silly (over 100 years) value is refused."""
    if isinstance(n, bool) or unit not in UNITS:
        raise Refused(REFUSED_LINE)
    if isinstance(n, str):
        n = n.strip()
        if not re.fullmatch(r"\d+", n):
            raise Refused(REFUSED_LINE)
        n = int(n)
    if isinstance(n, float):
        if n != int(n):
            raise Refused(REFUSED_LINE)
        n = int(n)
    if not isinstance(n, int) or n < 1:
        raise Refused(REFUSED_LINE)
    limit = {"days": MAX_YEARS * 366, "weeks": MAX_YEARS * 53, "months": MAX_YEARS * 12, "years": MAX_YEARS}[unit]
    if n > limit:
        raise Refused(REFUSED_LINE)
    return n, unit


def _months_back(when: datetime.datetime, months: int) -> datetime.datetime:
    total = when.year * 12 + (when.month - 1) - months
    year, month = divmod(total, 12)
    month += 1
    last = (datetime.date(year + (month == 12), (month % 12) + 1, 1) - datetime.timedelta(days=1)).day
    return when.replace(year=year, month=month, day=min(when.day, last))


def cutoff_ts(now: float, n, unit: str) -> float:
    """The moment before which things are older than 'keep n units': days and weeks are exact; months and years are whole calendar months counted back from now."""
    n, unit = validate(n, unit)
    when = datetime.datetime.fromtimestamp(now)
    if unit == "days":
        back = when - datetime.timedelta(days=n)
    elif unit == "weeks":
        back = when - datetime.timedelta(weeks=n)
    else:
        back = _months_back(when, n * (12 if unit == "years" else 1))
    return back.timestamp()


def period_words(n: int, unit: str) -> str:
    return f"{n} {unit[:-1] if n == 1 else unit}"


# ---- the database ----------------------------------------------------------------------------------------------------------------------------------------

def _connect(path: str) -> sqlite3.Connection:
    return sqlite3.connect(path, timeout=30.0)


def discover(db_path: str) -> list:
    """Every table in the file that has a time column `ts`: [{"table", "rows", "oldest", "newest", "bytes"}]. Asked of the database itself, so a table added later is covered."""
    if not os.path.isfile(db_path):
        return []
    out = []
    with closing(_connect(db_path)) as conn:
        names = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        sizes = {}
        try:
            sizes = {r[0]: r[1] for r in conn.execute("SELECT name, SUM(pgsize) FROM dbstat GROUP BY name")}
        except sqlite3.Error:
            sizes = {}
        file_bytes = os.path.getsize(db_path)
        entries = []
        for name in names:
            if not _SAFE_NAME.match(name):
                continue
            cols = {r[1] for r in conn.execute(f'PRAGMA table_info("{name}")')}
            if "ts" not in cols:
                continue
            rows, oldest, newest = conn.execute(f'SELECT COUNT(*), MIN(ts), MAX(ts) FROM "{name}"').fetchone()
            entries.append({"table": name, "rows": rows, "oldest": oldest, "newest": newest, "bytes": sizes.get(name)})
        total_rows = sum(e["rows"] for e in entries) or 1
        for e in entries:
            if e["bytes"] is None:                          # no per-table sizes in this build of SQLite: the file's size shared by the number of rows (said so by the caller)
                e["bytes"] = int(file_bytes * e["rows"] / total_rows)
                e["estimated"] = True
            out.append(e)
    return out


def count_older(db_path: str, cutoff: float) -> dict:
    """{"tables": {table: rows older than the cut-off}, "rows": total}. Computed from the file, never guessed."""
    tables, total = {}, 0
    for e in discover(db_path):
        if not e["rows"] or e["oldest"] is None or e["oldest"] >= cutoff:
            continue
        with closing(_connect(db_path)) as conn:
            n = conn.execute(f'SELECT COUNT(*) FROM "{e["table"]}" WHERE ts < ?', (cutoff,)).fetchone()[0]
        if n:
            tables[e["table"]] = n
            total += n
    return {"tables": tables, "rows": total}


def bytes_for_rows(db_path: str, older: dict) -> int:
    """About how much of the file those rows take (each table's size shared by its rows)."""
    got = 0
    for e in discover(db_path):
        n = older["tables"].get(e["table"], 0)
        if n and e["rows"]:
            got += int(e["bytes"] * n / e["rows"])
    return got


def purge_rows(db_path: str, cutoff: float, vacuum: bool = True) -> dict:
    """Delete the rows older than the cut-off from every table with a `ts`, in batches, then VACUUM so the file really shrinks. Returns {"rows": n, "tables": {...}, "before": bytes, "after": bytes}."""
    before = os.path.getsize(db_path) if os.path.isfile(db_path) else 0
    deleted, tables = 0, {}
    for e in discover(db_path):
        name = e["table"]
        if not e["rows"] or e["oldest"] is None or e["oldest"] >= cutoff:
            continue
        n = 0
        while True:
            with closing(_connect(db_path)) as conn:
                cur = conn.execute(f'DELETE FROM "{name}" WHERE rowid IN (SELECT rowid FROM "{name}" WHERE ts < ? LIMIT ?)', (cutoff, BATCH))
                conn.commit()
                got = cur.rowcount
            n += got
            if got < BATCH:
                break
            time.sleep(0.01)                                # a short breath between batches: the reply writer is never kept waiting
        if n:
            tables[name] = n
            deleted += n
    if vacuum and deleted:
        try:
            with closing(_connect(db_path)) as conn:
                conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                conn.isolation_level = None
                conn.execute("VACUUM")
        except sqlite3.Error as e:
            log.warning(f"Stored history: couldn't shrink the file now ({e}); it will be reused for new rows")
    return {"rows": deleted, "tables": tables, "before": before, "after": os.path.getsize(db_path) if os.path.isfile(db_path) else 0}


def export_older_csv(db_path: str, cutoff: float, folder: str, stamp: str) -> list:
    """Write what would go, one CSV per table, into `folder` (chosen by the person). Returns the file names written."""
    written = []
    for e in discover(db_path):
        if not e["rows"] or e["oldest"] is None or e["oldest"] >= cutoff:
            continue
        name = e["table"]
        path = Path(folder) / f"history-{name}-older-than-{stamp}.csv"
        with closing(_connect(db_path)) as conn:
            cur = conn.execute(f'SELECT * FROM "{name}" WHERE ts < ? ORDER BY ts', (cutoff,))
            heads = [d[0] for d in cur.description]
            with open(path, "w", encoding="utf-8", newline="") as f:
                w = csv.writer(f)
                w.writerow(heads)
                for row in cur:
                    w.writerow(row)
        written.append(path.name)
    return written


# ---- the benchmark runs ----------------------------------------------------------------------------------------------------------------------------------

def _folder_bytes(folder: Path) -> int:
    total = 0
    for root, _dirs, files in os.walk(folder):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return total


def runs_summary(base, list_runs: Callable, now: float) -> dict:
    """{"runs": n, "bytes": total, "oldest": ts} over the benchmark runs folder (zero when there is none)."""
    runs = _runs(base, list_runs, now)
    return {"runs": len(runs), "bytes": sum(r["bytes"] for r in runs), "oldest": min((r["started"] for r in runs if r["started"]), default=None)}


def _runs(base, list_runs: Callable, now: float) -> list:
    if not base or not os.path.isdir(base):
        return []
    out = []
    for r in list_runs(base, now):
        rid = r.get("run_id")
        if not rid:
            continue
        out.append({"id": rid, "started": r.get("started_epoch_s"), "status": r.get("status"), "bytes": _folder_bytes(Path(base) / rid)})
    return out


# A run that is queued or running, one that could not be read and one from a newer version are never touched.
_FINAL = ("completed", "failed", "interrupted", "cancelled", "invalidated", "stopped_memory", "stopped_time")


def runs_older(base, list_runs: Callable, now: float, cutoff: float, final_states=_FINAL) -> list:
    return [r for r in _runs(base, list_runs, now) if r["started"] is not None and r["started"] < cutoff and r["status"] in final_states]


def purge_runs(base, runs: list, delete_run: Callable) -> dict:
    n = size = 0
    for r in runs:
        try:
            delete_run(base, r["id"])
            n += 1
            size += r["bytes"]
        except (OSError, ValueError) as e:
            log.warning(f"Stored history: couldn't remove benchmark run {r['id']} ({e})")
    return {"runs": n, "bytes": size}


def preview(db_path: str, base, list_runs: Callable, now: float, cutoff: float, final_states=_FINAL) -> dict:
    """What 'delete older' would remove right now, computed first: {"rows", "tables", "runs", "bytes"}."""
    older = count_older(db_path, cutoff)
    runs = runs_older(base, list_runs, now, cutoff, final_states)
    return {"rows": older["rows"], "tables": older["tables"], "runs": len(runs), "bytes": bytes_for_rows(db_path, older) + sum(r["bytes"] for r in runs)}


def purge_all(db_path: str, base, list_runs: Callable, delete_run: Callable, now: float, cutoff: float, final_states=_FINAL) -> dict:
    """Delete everything older than the cut-off: rows, then whole benchmark runs. The one thing both the daily run and the button call."""
    rows = purge_rows(db_path, cutoff)
    runs = purge_runs(base, runs_older(base, list_runs, now, cutoff, final_states), delete_run)
    return {"rows": rows["rows"], "tables": rows["tables"], "runs": runs["runs"], "bytes": max(rows["before"] - rows["after"], 0) + runs["bytes"]}
