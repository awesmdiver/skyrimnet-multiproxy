"""The Overview's second design (2026-11-21, Overview and Speeds part 2): five figures, the amber lines, the Models and services table (health and routing, no speed columns)
and "Which AI handles each task", drawn from the shared record (speed_record.py) and the rows `overview.build` already makes.

Words are the ones in design/words-overview-and-speeds-decided.md: "request" and "task" on these screens (the rest of the application keeps "job"). Nothing from MultiProxy is
imported here (tests use it on its own).

The colour rule (director, 2026-11-21) lives in `failing_state` and nowhere else: a service that is down with a working backup covering it is AMBER ("Failing"); one that is down
with nothing working covering its tasks (no backup set, or the first choice and every backup are down) is RED ("Failed").
A row marked `unused` (nothing can send it work: overview.build) is outside that rule: it stays grey, with its status word, and raises no line and no problem.

The page lists only what is in use (2026-12-07, design/mockup-overview-active-only.html): `listed` marks a row some task can send work to as its first choice or in turns, plus
the voice and the decision model while a task uses them; `tasks` is what its Purpose says; `backups` is the Backups table. All three come from the `plan` (who answers each task).
A failure is over once something newer worked (`recovered`): a reply, a Test, or a changed key.
"""
import re
from typing import Callable, Optional

import speed_record

LEFT_WORD = "No reply in time"          # a row whose unanswered requests are all ones the caller stopped waiting for
FAIL_MIN = 2                    # a service is called out after this many failed attempts in the window (and its latest request failed)
DIALOGUE_AMBER = 0.80           # the share of dialogue lines within the limit under which the figure turns amber

LEGEND = [["ok", "Running or ready"], ["warn", "Down, backup covering"], ["bad", "Down, nothing covering"]]          # (dot level, words)
CREDITS_WORD = "Out of credits"          # instead of "Failing" / "Failed" when the service's own answer said the account has no credits left (failure_reasons.out_of_credits)
HOW_WORDS = {"turns": "Takes turns", "fastest": "Chooses fastest"}          # (the Quick Switch card's own words, task_choices.HOW_WORDS)
WINDOW_WORDS = {"hour": "in the last hour", "today": "today"}
# The status words the old table used, said the new way (the director's words file).
_WORD = {"Not ready": "Offline", "Not set up": "Needs setup", "Failing often": "Failing", "Errors": "Failing", "Not working": "Failing", "In use": "Running", "Slow": "Running slow"}
_FAILING_WORDS = {"Failing often", "Errors", "Not working", "Slow"}


DASH = "-"          # a figure with nothing measured (the same dash the Speeds tiles show)


def chattiest(page: Optional[dict]) -> Optional[dict]:
    """The character with the most lines in game in the Characters counts (characters.CharacterCounts.page), the player and the narrator left out; ties go the way the
    Characters page orders them. None when nobody talked."""
    from characters import YOU, NARRATOR
    best = None
    for p in (page or {}).get("people") or []:
        n = p.get("game") or 0
        if p.get("name") in (YOU, NARRATOR) or n <= 0:
            continue
        if best is None or n > best["lines"]:
            best = {"name": p["name"], "lines": n}
    return best


def failing_state(covered: bool) -> tuple:
    """(level, word) of a service that is down: amber "Failing" when a working backup covers it, red "Failed" when nothing does. The ONE place the rule is written."""
    return ("warn", "Failing") if covered else ("bad", "Failed")


def short_name(name: str) -> str:
    """A name without its bracket words: "Gemini (API key)" -> "Gemini"."""
    return re.sub(r"\s*\([^)]*\)\s*$", "", str(name or "")) or str(name or "")


def last_times(entries: list, match) -> tuple:
    """(last successful reply, last request) of the record entries `match` picks."""
    es = [e for e in entries or [] if e.get("kind") != "voice" and match is not None and _safe(match, e.get("provider"), e.get("model"))]
    got = lambda which: max([v for v in ((e["measures"].get(which) or {}).get("value") for e in es) if v is not None], default=None)
    return got("last_reply"), got("last_request")


def fixed_at(fixed: Optional[list], match) -> Optional[float]:
    """When something last put this row right without a saved reply: `fixed` is [(provider, model or "", time)], a Test that worked or a changed key."""
    return max([t for p, m, t in fixed or [] if match is not None and _safe(match, p, m)], default=None)


def recovered(last_reply: Optional[float], last_request: Optional[float], fixed: Optional[float]) -> bool:
    """Is the newest thing known about a service good? Then its earlier failures are over: no "Failed", whatever the hour's share of errors still says."""
    good = max([t for t in (last_reply, fixed) if t is not None], default=None)
    return good is not None and (last_request is None or good >= last_request)


def _num(n) -> str:
    return f"{n:,}"


def _secs(s: float) -> str:
    return f"{s:.1f} s" if s < 10 else f"{s:.0f} s"


def kind_of_row(key: str) -> str:
    service = key.partition(":")[0]          # ("voice:laptop" is the voice running on a device that is not its first place)
    if service == "voice":
        return "Voice"
    if service == "decisions":
        return "Decisions"
    if key.startswith("engine:"):
        return "Other"
    return "Text"


def location_of(row: dict) -> str:
    """Where a row runs, by name: a device's name, "This device", or the provider's own name with "(cloud)": never just "Cloud"."""
    where = row.get("where") or ""
    if where in ("", "Cloud"):
        key = row.get("key") or ""
        prov = key.partition(":")[2] if key.startswith("provider:") else (row.get("name") or "")
        return f"{prov} (cloud)" if prov else "Cloud"
    return where


def _covered(key: str, routes: list, level_of: dict) -> bool:
    """Does a working service stand behind this one? True when a route that names it also names another service that is up (green)."""
    for r in routes or []:
        ks = [a.get("key") for a in (r.get("ais") or [])]
        if key in ks and any(k != key and level_of.get(k) == "ok" for k in ks):
            return True
    return False


def _ago_text(now: float, at: Optional[float]) -> Optional[str]:
    if at is None:
        return None
    d = max(now - at, 0)
    if d < 60:
        return "just now"
    if d < 3600:
        return f"{int(d // 60)} min ago"
    if d < 86400:
        return f"{int(d // 3600)} h ago"
    return f"{int(d // 86400)} d ago"


def row_tasks(plan: list, names: dict) -> dict:
    """{row key: [{"task", "role": "first" | "turns" | "fastest" | "backup", "note"}]} from the plan [{"task", "how", "ais": [{"key", "name"}]}]. A task is said once per row,
    at the row's earliest place in it. The note is who it takes turns with, or its place in line ("1st, after Claude"; the place only when there are several backups)."""
    out: dict = {}
    for t in plan:
        ais = t.get("ais") or []
        how = t.get("how") if t.get("how") in HOW_WORDS and len(ais) > 1 else "order"
        said: set = set()
        for i, a in enumerate(ais):
            key = a["key"]
            if key in said:
                continue
            said.add(key)
            if how != "order":
                others = list(dict.fromkeys(names.get(b["key"]) or b["name"] for b in ais if b["key"] != key))
                role, note = how, ("with " + ", ".join(others)) if others else ""
            elif not i:
                role, note = "first", ""
            else:
                before = names.get(ais[i - 1]["key"]) or ais[i - 1]["name"]
                place = f"{_ordinal(i)}, " if len(ais) > 2 else ""
                role, note = "backup", f"{place}after {before}"
            out.setdefault(key, []).append({"task": t["task"], "role": role, "note": note})
    return out


def _ordinal(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def _called(row: dict) -> str:
    """What a row is called in the tables: the model it runs when the row says one (the voice and the decision model), else its name without bracket words."""
    return row.get("model") or short_name(row["name"])


def backup_rows(plan: list, by_key: dict) -> list:
    """The Backups table: one row per task that has a backup, problems first (otherwise in the plan's order)."""
    out = []
    for t in plan:
        steps = []
        for a in t.get("ais") or []:
            r = by_key.get(a["key"])
            name = _called(r) if r else short_name(a["name"])
            if r and not a["key"].startswith("provider:"):
                name = f"{name} · {r['location']}"
            step = {"key": a["key"], "name": name, "level": r["level"] if r else "off", "word": r["word"] if r else "", "model": a.get("model") or ""}
            if not any(s["key"] == step["key"] and s["model"] == step["model"] for s in steps):
                steps.append(step)
        if len(steps) < 2:
            continue
        for s in steps:                                  # two models of one service in one row: say which is which
            if s["model"] and sum(1 for x in steps if x["name"] == s["name"]) > 1:
                s["which"] = s["model"].rsplit("/", 1)[-1]
        out.append({"task": t["task"], "how": HOW_WORDS.get(t.get("how") or "", ""), "steps": steps, "problem": any(s["level"] in ("warn", "bad") for s in steps)})
    out.sort(key=lambda x: 0 if x["problem"] else 1)
    return out


def build_v2(*, tokens: Optional[dict] = None, characters: Optional[dict] = None, record: Optional[dict], window: str, rows: list, matchers: dict, routes: list, job_card: Optional[dict], machines: list, now: float,
             plan: Optional[list] = None, fixed: Optional[list] = None) -> dict:
    """The Overview's new blocks. `record` is speed_record.shared_record(..., include_chains=True) (None when speed tracking is off: then no figure is drawn)."""
    level_of = {r["key"]: r["level"] for r in rows}
    row_by_key = {r["key"]: r for r in rows}
    entries = (record or {}).get("entries") or []
    chains = (record or {}).get("chains") or []
    when = WINDOW_WORDS.get(window, WINDOW_WORDS["hour"])

    def match_for(key: str):
        if key == "voice":
            return lambda prov, model: False
        return matchers.get(key)

    # ---- per row: what it did in this window ----
    stats: dict = {}
    for r in rows:
        key = r["key"]
        if key == "voice":
            es = [e for e in entries if e["kind"] == "voice"]
        else:
            m = matchers.get(key)
            es = [e for e in entries if e["kind"] != "voice" and m is not None and _safe(m, e["provider"], e["model"])]
        attempts = sum((e["measures"].get("attempts") or {}).get("value") or 0 for e in es)
        ok = sum((e["measures"].get("succeeded") or {}).get("value") or 0 for e in es)
        last_ok = max([(e["measures"].get("last_reply") or {}).get("value") for e in es if (e["measures"].get("last_reply") or {}).get("value") is not None], default=None)
        last_any = max([(e["measures"].get("last_request") or {}).get("value") for e in es if (e["measures"].get("last_request") or {}).get("value") is not None], default=None)
        m = match_for(key)
        backup_used = sum(1 for c in chains if c["backup"] and m is not None and _first_is(c, m))
        worst = max((e for e in es if e.get("lastFailAt") is not None), key=lambda e: e["lastFailAt"], default=None)
        stats[key] = {"credits": bool(worst and worst.get("lastFailCredits")), "ids": [e["id"] for e in es], "attempts": attempts, "ok": ok, "failed": attempts - ok, "leftSn": sum(e.get("leftBySkyrimNet") or 0 for e in es),
                      "leftTest": sum(e.get("leftByTest") or 0 for e in es), "lastReply": last_ok, "lastRequest": last_any, "backupUsed": backup_used}

    # ---- the status of each row, and the amber and red lines ----
    lines = []
    out_rows = []
    for r in rows:
        key = r["key"]
        st = stats[key]
        level, word = r["level"], _WORD.get(r["word"], r["word"])
        over = recovered(st["lastReply"], st["lastRequest"], fixed_at(fixed, match_for(key)))
        failing = not r.get("unused") and not over and ((r["word"] in _FAILING_WORDS and r["level"] in ("warn", "bad")) or (st["failed"] >= FAIL_MIN and st["lastRequest"] is not None and (st["lastReply"] is None or st["lastRequest"] > st["lastReply"])))
        if failing and r.get("state") in ("running", "other", None) and r["word"] not in ("Offline", "Not ready", "Stopped"):
            covered = _covered(key, routes, level_of)
            level, word = failing_state(covered)
            left = st.get("leftSn", 0) + st.get("leftTest", 0)
            errors = st["failed"] - left
            if left and errors <= 0 and r["word"] != "Not working":          # every one of them is a caller that stopped waiting: the service is not said to have failed
                word = LEFT_WORD
                if st["failed"] >= FAIL_MIN:
                    caller = "SkyrimNet" if st.get("leftSn") else "Quick Test"
                    text = f"Stopped waiting for reply · {caller} gave up waiting for `{r['name']}` {left} time{'s' if left != 1 else ''} {when}."
                    lines.append({"level": level, "text": text, "key": key, "name": r["name"], "count": left,
                                  "link": {"label": "See requests", "tab": {**(r.get("tab") or {"to": "speeds"}), "failures": {"ids": st["ids"], "window": window if window in ("hour", "today") else "hour", "name": r["name"]}}}})
            elif st["failed"] >= FAIL_MIN or r["word"] in _FAILING_WORDS:
                n = st["failed"]
                if st["credits"]:
                    word = CREDITS_WORD
                if n >= 1:
                    name = r["name"]
                    if covered:
                        who = _who_stepped_in(chains, matchers.get(key), rows, matchers, key)
                        text = f"Backup stepped in · `{name}` failed {n} time{'s' if n != 1 else ''} {when}, and `{who}` stepped in." if who else f"Backup stepped in · `{name}` failed {n} time{'s' if n != 1 else ''} {when}, and a backup stepped in."
                        lines.append({"level": "warn", "text": text, "key": key, "name": name, "count": n, "link": {"label": "See requests", "tab": {**(r.get("tab") or {"to": "speeds"}), "failures": {"ids": st["ids"], "window": window if window in ("hour", "today") else "hour", "name": name}}}})
                    else:
                        text = f"Failed with no backup · `{name}` failed {n} time{'s' if n != 1 else ''} {when} with no backup to catch it." if window != "today" else f"Failed with no backup · `{name}` failed {n} time{'s' if n != 1 else ''} today with no backup to catch it."
                        lines.append({"level": "bad", "text": text.replace(" in the last hour with no", " with no"), "key": key, "name": name, "count": n, "noBackup": True,
                                      "link": {"label": "Add a backup", "tab": {"to": "routing"}}})
        problem = level in ("warn", "bad")
        tier = "active" if (st["attempts"] > 0 or problem) else ("setup" if r.get("tier") != "idle" else "all")
        out_rows.append({
            "key": key, "name": r["name"], "purpose": r.get("does") or "", "location": location_of(r), "kind": kind_of_row(key), "level": level, "word": word,
            "requests": st["attempts"] if record is not None else None, "backupUsed": st["backupUsed"] if record is not None else None,
            "lastReplyAt": st["lastReply"], "lastReply": _ago_text(now, st["lastReply"]), "tier": tier, "problem": problem,
            "entryIds": st["ids"], "uses": r.get("uses") or [], "parent": r.get("parent"), "program": r.get("program"), "state": r.get("state"), "action": r.get("action"), "test": r.get("test"), "line": r.get("line"), "tab": r.get("tab"), "failed": st["failed"], "own": r.get("own"), "model": r.get("model"),
        })
    lines.sort(key=lambda x: 0 if x["level"] == "bad" else 1)

    # ---- the ten figures (five and five; a figure with nothing measured is a dash, so the grid never moves) ----
    figures = []
    if record is not None:
        jf = record["jobs"]
        d = jf["dialogue"]
        figures.append({"id": "total", "label": "Total requests", "value": _num(jf["jobsHandled"]), "level": "ok"})
        figures.append({"id": "failed", "label": "Failed for good", "value": _num(jf["jobsFailed"]), "level": "bad" if jf["jobsFailed"] else "ok", "fail": "failed", "n": jf["jobsFailed"]})
        figures.append({"id": "backup", "label": "Saved by backup", "value": _num(jf["jobsNeededBackup"]), "level": "ok", "fail": "saved", "n": jf["jobsNeededBackup"]})
        counted = sum((t.get("total") or 0) for t in (tokens or {}).get("tasks") or [])         # only the tokens services really counted (the Tokens view's own sum), never a guess
        cov = (tokens or {}).get("coverage") or {}
        figures.append({"id": "tokens", "label": "Total tokens", "tokens": counted, "level": "ok", "link": True,
                        **({"hover": "Some calls did not report tokens."} if cov.get("requests") and cov.get("reported", 0) < cov["requests"] else {})})
        dt = (jf.get("decisions") or {}).get("typical") or {}          # the Speeds decisions task page's own typical time
        figures.append({"id": "decisionwait", "label": "Typical decision wait", "level": "ok",
                        **({"value": _secs(dt["value"]), "hover": "From when the decision was asked until it was answered."}
                           if dt.get("enough") and dt.get("value") is not None else {"value": DASH})})
        hover = "From when the request arrived until the reply was finished."
        t = d["typical"]
        figures.append({"id": "wait", "label": "Typical dialogue wait", "level": "ok",
                        **({"value": _secs(t["value"]), "hover": hover} if d["jobs"] and t["enough"] and t["value"] is not None else {"value": DASH})})
        if d["jobs"]:
            share = d["within"] / d["jobs"]
            figures.append({"id": "within", "label": f"Dialogue lines within {d['limitSeconds']:.0f} s", "value": f"{round(100 * share)}%", "level": "warn" if share < DIALOGUE_AMBER else "ok",
                            "hover": f"{_num(d['within'])} of {_num(d['jobs'])} dialogue lines. " + hover})
        else:
            figures.append({"id": "within", "label": f"Dialogue lines within {d['limitSeconds']:.0f} s", "value": DASH, "level": "ok"})
        ve = next((e for e in entries if e["kind"] == "voice"), None)           # (only when a voice service is set up)
        spoken = ((ve or {}).get("measures", {}).get("succeeded") or {}).get("value") if ve else None
        vt = ((record.get("voiceTiles") or {}).get("firstSound") or {}) if ve else {}          # the Speeds voice page's own "Typical wait for the first sound"
        figures.append({"id": "voicewait", "label": "Typical voice wait", "level": "ok",
                        **({"value": _secs(vt["value"]), "hover": "Until the first sound of a line: for Streaming, the first piece; for Standard, the whole line."}
                           if vt.get("enough") and vt.get("value") is not None else {"value": DASH})})
        figures.append({"id": "voice", "label": "Voice lines spoken", "value": _num(spoken) if spoken is not None else DASH, "level": "ok"})
        top = chattiest(characters)
        figures.append({"id": "chattiest", "level": "ok", **({"value": top["name"], "label": f"Chattiest character · {top['lines']:,} line{'s' if top['lines'] != 1 else ''}",
                                                              "hover": top["name"], "chars": True} if top else {"value": DASH, "label": "Chattiest character"})})

    # ---- which AI handles each task ----
    level_now = {r["key"]: r["level"] for r in out_rows}
    tasks = []
    for jr in (job_card or {}).get("rows") or []:
        key = jr["key"]
        mine = [c for c in chains if (c["job"] or "").split("/")[0] == key]
        if key == "voice":
            ve = next((e for e in entries if e["kind"] == "voice"), None)
            handled = (ve["measures"]["attempts"]["value"] if ve else 0) or 0
            worked, stepped = handled, 0
        else:
            handled = len(mine)
            stepped = sum(1 for c in mine if c["backup"])
            worked = sum(1 for c in mine if c["answered"] and not c["backup"])
        steps = [{**s, "level": level_now.get(s.get("key"), s.get("level"))} for s in (jr.get("steps") or [])]       # (a step's dot is the one its row has now, the colour rule applied)
        problem = any(s.get("level") in ("warn", "bad") for s in steps)
        tasks.append({"key": key, "task": jr["job"], "first": steps[0]["name"] if steps else None, "firstLevel": steps[0].get("level") if steps else None,
                      "backups": [{"name": s["name"], "level": s.get("level")} for s in steps[1:]], "handled": handled if record is not None else None,
                      "worked": worked if record is not None else None, "stepped": stepped if record is not None else None, "problem": problem, "used": handled > 0, "tab": jr.get("tab"),
                      "steps": [{"name": s["name"], "key": s.get("key"), "level": s.get("level"), "entryIds": (next((r["entryIds"] for r in out_rows if r["key"] == s.get("key")), []))} for s in steps],
                      "unusable": (not steps) or all(s.get("level") in ("bad", "off") for s in steps)})
    routed_keys = {s.get("key") for t in tasks for s in t["steps"]}
    for r in out_rows:                       # THE rule (model_in_use), the same one the machine page uses: routed to, loaded now, or answered in this window; the voice and decision rows are in use when they exist
        r["routed"] = r["key"] in routed_keys or r["key"] in ("voice", "decisions")
        r["inUse"] = model_in_use(r, r["routed"])
    # ---- only what is in use: what each row is used for, and the Backups table ----
    plan = plan or []
    by_key = {r["key"]: r for r in out_rows}
    uses_of = row_tasks(plan, {k: _called(r) for k, r in by_key.items()})
    for r in out_rows:
        key = r["key"]
        r["tasks"] = uses_of.get(key) or []
        if key.partition(":")[0] in ("voice", "decisions"):          # MultiProxy's own services: listed while a task uses them, and always while they run (they hold memory)
            r["listed"] = (not row_by_key[key].get("unused") and row_by_key[key]["word"] != "Not used") or r["state"] in ("running", "starting")
            if key in ("voice", "decisions"):
                r["purpose"] = "Voices" if key == "voice" else "Decisions"
        else:
            r["listed"] = any(u["role"] != "backup" for u in r["tasks"]) or ((key.startswith("local:") or bool(row_by_key[key].get("holds"))) and r["state"] in ("running", "starting"))          # a model that is loaded holds memory, whatever its place in a task (`holds`: overview.holds_models)
    asked = sorted({k for c in chains for k in (c["job"] or "").split("/") if k})          # every task asked for in this window: Quick Switch's "In use only"
    return {"window": window, "now": now, "legend": LEGEND, "figures": figures, "lines": lines, "models": out_rows, "tasks": tasks, "asked": asked, "tracking": record is not None,
            "backups": backup_rows(plan, by_key),
            "machines": [machine_page(m, out_rows, tasks) for m in machines]}


def cover_if_off(task: dict, machine: str, where_of: dict, level_of: dict) -> list:
    """The names that would still answer this task if the machine were turned off: its other steps, in order, that sit elsewhere and are working (green) right now."""
    return [s["name"] for s in task["steps"] if where_of.get(s.get("key")) != machine and level_of.get(s.get("key")) == "ok"]


LOADED_ENGINES_OFF = ("claude", "copilot", None)       # these answer when asked: "running" says nothing about a model being loaded


def model_in_use(r: dict, routed: bool) -> bool:
    """THE rule for "Models in use here" (Speeds machine page): a model is shown under its service only when MultiProxy routes to it (a first choice or a backup of a task), OR the engine has it
    loaded right now (running or starting, on a service that loads models: not Claude or Copilot, which hold nothing), OR it answered a request in the window the page shows. A model that is merely
    available or installed is never shown."""
    loaded = r.get("state") in ("running", "starting") and (r["key"].startswith("local:") or r.get("program") not in LOADED_ENGINES_OFF)
    return bool(routed or loaded or (r.get("requests") or 0) > 0)


def machine_page(m: dict, rows: list, tasks: list) -> dict:
    """What the machine page shows (Overview and Speeds part 6): the machine itself, and what runs on it: one row per service or engine (and the decision and voice rows), with only the models in
    use nested under it (`model_in_use`), and for each the tasks that depend on it and what covers them if it is off. Built from the very rows and routes the Overview shows, so a backup counts as
    covering only when it is up right now. A service with nothing in use has no children."""
    where_of = {r["key"]: r["location"] for r in rows}
    level_of = {r["key"]: r["level"] for r in rows}
    mine = [r for r in rows if r["location"] == m["name"]]
    keys = {r["key"] for r in mine}

    def entry(r: dict) -> dict:
        deps = []
        for t in tasks:
            if any(s.get("key") == r["key"] for s in t["steps"]):
                deps.append({"key": t["key"], "task": t["task"], "covered": cover_if_off(t, m["name"], where_of, level_of)})
        return {"key": r["key"], "name": r["name"], "kind": r["kind"], "level": r["level"], "word": r["word"], "tasks": deps, "children": []}

    here, by_key = [], {}
    for r in mine:
        if r.get("parent") or r["key"].startswith("local:"):
            continue
        by_key[r["key"]] = entry(r)
        here.append(by_key[r["key"]])
    for r in mine:
        if not (r.get("parent") or r["key"].startswith("local:")):
            continue
        routed = any(s.get("key") == r["key"] for t in tasks for s in t["steps"])
        if not model_in_use(r, routed):
            continue
        child = entry(r)
        parent = by_key.get(r.get("parent") or "")
        if parent is not None and r.get("parent") in keys:
            parent["children"].append(child)
        else:
            here.append(child)                                # (a model whose service has no row of its own stands alone, as on this PC)
    return {"name": m["name"], "sub": m.get("sub") or "", "level": m.get("level"), "word": m.get("word"), "gpu": m.get("gpu"), "memory": m.get("memory"),
            "checked": m.get("checked"), "here": here}


def _safe(match, provider, model) -> bool:
    try:
        return bool(match(provider, model))
    except Exception:
        return False


def _first_is(c: dict, match) -> bool:
    f = c["first"]
    if f.get("model") is None and f.get("provider") is None:
        return False
    return _safe(match, f.get("provider"), f.get("model") or "")


def _who_stepped_in(chains: list, match, rows: list, matchers: dict, key: str) -> Optional[str]:
    """The name of the row that most often answered the requests this row failed in the window."""
    if match is None:
        return None
    count: dict = {}
    for c in chains:
        if not c["answered"] or not c["answeredBy"] or not any(_safe(match, p, m or "") for p, m in c["failedBy"]):
            continue
        for r in rows:
            if r["key"] != key and matchers.get(r["key"]) and _safe(matchers[r["key"]], c["answeredBy"][0], c["answeredBy"][1] or ""):
                count[r["name"]] = count.get(r["name"], 0) + 1
                break
    return max(count, key=count.get) if count else None
