"""The Overview page's data (2026-10-05): one look at every machine, model and service, its status and its current numbers.

Pure: multiproxy.py gathers what it already knows (the local models, the other devices' reports, the providers' states, the routes, the last hour of the saved replies)
and hands it to `build`, which returns exactly what overview_ui.py draws. Nothing here reads a file or asks a program.

The rule for every number: it is shown only if something really measured it. A figure with nothing behind it is None and its tile / column / row part is left out
(never drawn as a zero, never estimated). `docs`: the figure-by-figure table is in the handoff for this page, and TECHNICAL.md names each source.

Levels: `ok` (running or ready), `warn` (slow, or needs a look), `bad` (not working), `off` (off, not set up, or not in use).

Not in use (2026-12-01): a service or model that nothing can send work to is grey (`off`) whatever its state, keeps its status word, and raises no warning. `build` is told what is in
use (`in_use_keys`, made by multiproxy._overview_in_use from what the program routes with); None means it could not be told, and everything is coloured as if it were in use. A device
that is offline and runs nothing in use is grey too (`pc_in_use`).
"""
import courier_restarts
import preset_flag
import logging
import time
from typing import Optional

import overview_v2
import skyrimnet_voice_use
import quick_stats

ERRORS_MIN_CALLS = 4          # a model with at least this many replies in the hour ...
ERRORS_BELOW = 0.8            # ... of which fewer than this share worked is called out
# The quick stats' colours, in one place: a share under the first is amber, under the second red (a normal number is never coloured).
SUCCESS_AMBER, SUCCESS_RED = 0.90, 0.50
DIALOGUE_AMBER = 0.80
DIALOGUE_FAILED_MIN = 3        # the Dialogue AI is called out when it did not answer at least this many requests in the hour, and more than it did answer
UPDATING_WORD = "Updating Courier"          # a device whose Courier is restarting after Update Courier (courier_update_sender.UPDATING_WINDOW_SECONDS): grey, never a warning
NOTE_HOLD_SECONDS = 10          # a device's warning on its Machines line shows once it has held this long (two Overview polls): a start, a reconnect or a Courier update that fixes itself never blinks one on
IN_USE_SECONDS = 60         # an online provider that handled a request this recently reads "In use"
WORDS = {1: "One", 2: "Two", 3: "Three", 4: "Four", 5: "Five"}


def _num(n: float) -> str:
    return f"{n:,.0f}"


def _secs(s: float) -> str:
    return f"{s:.1f} s"


def _row_n(figures: Optional[dict], match) -> int:
    if not figures:
        return 0
    return sum(v["n"] for k, v in figures["rows"].items() if match(k[0], k[1]))


def _failed_n(figures: Optional[dict], match) -> Optional[int]:
    """Replies that failed in the matching rows (the Requests count minus the ones that worked), or None when none did: a row says so only when something went wrong."""
    if not figures:
        return None
    n = sum(v["n"] - v["ok"] for k, v in figures["rows"].items() if match(k[0], k[1]))
    return n or None


def _avg_text(figures: Optional[dict], match) -> Optional[str]:
    """The average seconds of the successful replies in the matching rows: the very rows the Requests count adds up (`_row_n`), so the two always agree. None for none."""
    if not figures:
        return None
    ok = sum(v["ok"] for k, v in figures["rows"].items() if match(k[0], k[1]) and v.get("avg") is not None)
    if not ok:
        return None
    return _secs(sum(v["avg"] * v["ok"] for k, v in figures["rows"].items() if match(k[0], k[1]) and v.get("avg") is not None) / ok)


def _decision_parts(figures: Optional[dict], local_where: str = "this device") -> list:
    """Who answered the decisions of the last hour: [(name, decisions, seconds they took)], from the saved rows (one row per answer a provider gave). The local model's rows also include the
    decisions it answered and a stronger AI then took over; that decision is the stronger AI's, so those (`stepped`) are taken off the local count. Only names and numbers, never the scene text."""
    da = (figures or {}).get("decisionAnswers") or {}
    stepped = int(((figures or {}).get("decisions") or {}).get("stepped") or 0)
    parts = []
    for prov, v in da.items():
        n, secs = int(v["n"]), float(v["sum"])
        if prov == "Local decision model":
            kept = max(0, n - stepped)
            secs, n = (secs * kept / n if n else 0.0), kept
        if n:
            parts.append((f"Quick decisions on {local_where}" if prov == "Local decision model" else prov, n, secs))
    return parts


def decision_split(figures: Optional[dict], local_where: str = "this device") -> Optional[dict]:
    """THE count of decisions answered in the last hour, whoever answered, and how it divides (2026-11-19): {"total", "local" (the local model on its own), "passed" (the local model was
    asked first and a stronger AI took over), "straight" (never involved the local model: cloud only, or a cloud model first)}. `local + passed + straight == total`, always. The Overview's Decisions row
    (`decision_answers`) and the Quick decisions card (`_decision_cells`) both read this one function, so they cannot differ. None when nothing was answered.
    A stepped-in decision has one saved row for the local model and one for the AI that took over, so `passed` is capped by the other AIs' rows and `straight` is what is left of them."""
    parts = _decision_parts(figures, local_where)
    total = sum(p[1] for p in parts)
    if not total:
        return None
    local = sum(p[1] for p in parts if p[0].startswith("Quick decisions on "))
    others = total - local
    passed = min(int(((figures or {}).get("decisions") or {}).get("stepped") or 0), others)
    return {"total": total, "local": local, "passed": passed, "straight": others - passed}


def _whole_shares(counts: list) -> list:
    """Whole-number percentages of `counts` that add up to exactly 100 (largest remainder); all 0 when the counts are all 0."""
    total = sum(counts)
    if not total:
        return [0] * len(counts)
    raw = [100 * c / total for c in counts]
    out = [int(r) for r in raw]
    for i in sorted(range(len(counts)), key=lambda i: (-(raw[i] - out[i]), i))[: 100 - sum(out)]:
        out[i] += 1
    return out


def _decision_cells(figures: Optional[dict]) -> Optional[list]:
    """The Quick decisions row's figures for the last hour (None when nothing was answered): Total decisions (every decision answered, whoever answered it: `decision_split`, the same number
    the Overview's Decisions row shows) and Average certainty (the average confidence of the answers that report one: the local model's and any other answerer's, e.g. Google Decisions'; a dash
    when none did). Who answered is not shown here (the Decisions page will); `decision_split` keeps the data."""
    sp = decision_split(figures)
    if not sp:
        return None
    conf = ((figures or {}).get("decisions") or {}).get("avgConfidence")
    return [["Total decisions", _num(sp["total"])], ["Average certainty", f"{round(100 * conf)}%" if conf is not None else "-"]]


def decision_answers(figures: Optional[dict], local_where: str = "this device") -> Optional[dict]:
    """Every decision answered in the last hour, whoever answered it: {"n", "avg" (mean seconds, text), "hover" ("Google Decisions 31, Perplexity 9, ..." most first)}, None when
    there were none. `n` is `decision_split`'s total. Never the scene text: only names and numbers."""
    parts = _decision_parts(figures, local_where)
    sp = decision_split(figures, local_where)
    if not sp:
        return None
    parts.sort(key=lambda p: -p[1])
    return {"n": sp["total"], "avg": sum(p[2] for p in parts) / sp["total"], "hover": ", ".join(f"{p[0]} {_num(p[1])}" for p in parts)}


def _service_requests(key: str, figures: Optional[dict], match) -> Optional[str]:
    """The Requests cell of the Quick decisions row (its saved replies) and of the Voice row (its saved spoken lines). None when nothing was ever saved for it."""
    if key == "decisions":
        return _num(_row_n(figures, match))
    v = (figures or {}).get("voice")
    return _num(v["n"]) if v else None


def _service_avg(key: str, figures: Optional[dict], match) -> Optional[str]:
    if key == "decisions":
        return _avg_text(figures, match)
    v = (figures or {}).get("voice")
    return _secs(v["avg"]) if v and v.get("avg") is not None else None


def _service_failed(key: str, figures: Optional[dict], match) -> Optional[int]:
    if key == "decisions":
        return _failed_n(figures, match)
    v = (figures or {}).get("voice")
    return (v["n"] - v["ok"]) or None if v else None


def pick_test_models(chat: list, routed: list, recent: list) -> list:
    """The models to try for a provider's Test button, best first: a chat model a job route already uses, then one that answered a request in the last day, then the rest in
    the order listed. `chat` is the models that can chat (a non-chat model is never in it); `routed` and `recent` may name models by the provider's own prefix or without it."""
    def bare(x: str) -> str:
        return x[len("ollama/"):] if x.lower().startswith("ollama/") else x
    out: list = []
    for group in (routed, recent, chat):
        for name in group:
            for c in chat:
                if c not in out and (c == name or bare(c) == bare(name)):
                    out.append(c)
    return out


def _compact(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 10_000:
        return f"{n / 1000:.0f}k"
    if n >= 1000:
        return f"{n / 1000:.1f}k"
    return str(n)


def _at(ts: float) -> str:
    return time.strftime("%H:%M", time.localtime(ts))


def _level(share: float, amber: float, red: Optional[float] = None) -> str:
    return "bad" if red is not None and share < red else "warn" if share < amber else "ok"


def quick_block(q: Optional[dict], names: dict) -> Optional[dict]:
    """The Overview's quick stats for the last hour, only from the saved replies (`q` is quick_stats.QuickFigures.result): the six headline tiles, the by-kind table and the
    tokens table. A tile with nothing behind it is left out. `names` maps the short name the saved replies use to the name the page shows. None when nothing was asked in the hour."""
    if not q:
        return None
    tiles = []
    share = q["ok"] / q["n"]
    tiles.append({"id": "success", "value": f"{round(100 * share)}%", "label": "answered" + (f", {_num(q['failed'])} failed" if q["failed"] else ""),
                  "hover": f"{_num(q['ok'])} of {_num(q['n'])} requests were answered in the last hour.", "level": _level(share, SUCCESS_AMBER, SUCCESS_RED)})
    tiles.append({"id": "backups", "value": _num(q["backups"]), "label": "Backups used",
                  "hover": "Times a backup stepped in because your first choice was slow, busy, or down in the last hour.", "level": "ok"})
    if q.get("peak"):
        tiles.append({"id": "peak", "value": _num(q["peak"]["n"]), "label": "Most at once", "hover": f"Most requests handled at once in the last hour, at {_at(q['peak']['at'])}.",
                      "level": "ok"})
    d = q.get("dialogue")
    if d:
        within = d["within"] / d["n"]
        tiles.append({"id": "dialogue", "value": f"{round(100 * within)}%", "label": f"of dialogue lines within {quick_stats.DIALOGUE_LIMIT_SECONDS:.0f} s",
                      "hover": f"{_num(d['within'])} of {_num(d['n'])} dialogue lines came back in {quick_stats.DIALOGUE_LIMIT_SECONDS:.0f} seconds or less in the last hour.",
                      "level": _level(within, DIALOGUE_AMBER)})
    s = q.get("slowest")
    if s:
        who = names.get(s["provider"]) or s["provider"] or s["model"]
        tiles.append({"id": "slowest", "value": _secs(s["seconds"]), "label": f"Slowest: {who}", "hover": f"Slowest reply in the last hour: {s['model']}, at {_at(s['at'])}.", "level": "ok"})
    tok = [t for t in q.get("tokens") or [] if t["in"] is not None or t["out"] is not None]
    if tok:
        tin, tout = sum(t["in"] or 0 for t in tok), sum(t["out"] or 0 for t in tok)
        tiles.append({"id": "tokens", "value": _compact(tin + tout), "label": "Tokens used",
                      "hover": f"In the last hour: {_num(tin)} in and {_num(tout)} out, from what each AI reported.", "level": "ok"})
    kinds = [{"kind": k, "requests": _num(q["kinds"][k]["n"]) if k in q["kinds"] else None,
              "avg": _secs(q["kinds"][k]["avg"]) if k in q["kinds"] and q["kinds"][k]["avg"] is not None else None} for k in quick_stats.KINDS]
    tokens = [{"name": names.get(t["name"]) or t["name"], "in": _num(t["in"]) if t["in"] is not None else None, "out": _num(t["out"]) if t["out"] is not None else None}
              for t in q.get("tokens") or []]
    return {"tiles": tiles, "kinds": kinds, "tokens": tokens if tok else []}


def _typical(figures: Optional[dict], match) -> Optional[float]:
    """The middle reply time of the matching rows (weighted by nothing: the median of each row's own typical, which is exact when one row matches)."""
    if not figures:
        return None
    vals = sorted(v["typical"] for k, v in figures["rows"].items() if match(k[0], k[1]) and v["typical"] is not None)
    if not vals:
        return None
    mid = len(vals) // 2
    return vals[mid] if len(vals) % 2 else (vals[mid - 1] + vals[mid]) / 2


def _failing_often(figures: Optional[dict], match) -> bool:
    if not figures:
        return False
    n = ok = 0
    for k, v in figures["rows"].items():
        if match(k[0], k[1]):
            n += v["n"]
            ok += v["ok"]
    return n >= ERRORS_MIN_CALLS and ok / n < ERRORS_BELOW


def _ai_match(ai: dict, local_models: list):
    """A test for the saved-reply rows (provider, model) of one AI in a route, or None when its row cannot be told (an unknown kind of key)."""
    key = ai.get("key") or ""
    kind, _, rest = key.partition(":")
    if kind == "provider":
        return lambda prov, model, s=rest: prov == s
    if kind == "pc":
        return lambda prov, model, full=rest: model == full
    if kind == "local":
        names = {rest} | {m.get("modelName") for m in local_models if m["id"] == rest}
        return lambda prov, model, ids=names: prov == "Local" and model in ids
    return None


def _counts(figures: Optional[dict], match) -> tuple:
    """(requests, answered) in the last hour for the rows `match` picks."""
    if not figures or match is None:
        return 0, 0
    n = ok = 0
    for k, v in figures["rows"].items():
        if match(k[0], k[1]):
            n += v["n"]
            ok += v["ok"]
    return n, ok


def _join(names: list) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def warn_line(lead: str, details: str = "") -> str:
    """One warning line in the shared shape (DESIGN.md "A warning line has a short lead-in, then the details"; the page draws it with steps_ui.mpWarn): "Lead · details",
    `values` in backticks become small code chips. No details: the lead-in alone."""
    return f"{lead} · {details}" if details else lead


def _details(line: str) -> str:
    """The details of a warn_line (its words after the lead-in), for a line that follows another one's lead-in."""
    return line.partition(" · ")[2] or line


def join_lines(lines: list) -> str:
    """Several warn_lines as one: the first keeps its lead-in, the rest add only their details (one lead-in per line, never two)."""
    lines = [x for x in lines if x]
    return " ".join([lines[0]] + [_details(x) for x in lines[1:]]) if lines else ""


def meanwhile_parts(routes: list, is_down, suffix: str) -> tuple:
    """(lead-in, details) of `meanwhile`, or ("", "") when no route uses it."""
    covers: dict = {}
    alone = []
    for r in routes:
        ais = r.get("ais") or []
        if not any(is_down(a) for a in ais):
            continue
        nxt = next((a for a in ais if not is_down(a)), None)
        if nxt is None:
            alone.append(r["job"])
        else:
            covers.setdefault(nxt["name"], []).append(r["job"])
    parts = [f"`{name}` is covering {_join(jobs)}{suffix}." for name, jobs in covers.items()]
    if alone:
        parts.append(f"{_join(alone)} {'has' if len(alone) == 1 else 'have'} no backup AI.")
    if not parts:
        return "", ""
    return ("No backup AI" if alone else "Backup covering"), " ".join(parts)


def meanwhile(routes: list, is_down, suffix: str, nothing: str) -> str:
    """What happens meanwhile, from the real routes. `routes` is [{"job": "Memories", "ais": [{"key", "pc", "name"}, ...]}] in each job's order; `is_down(ai)` says
    whether an AI is the one that is not working. For every job whose route uses a down AI, the first AI in its route that is not down takes over; a job with no other
    AI says so. Jobs that share the same stand-in read as one sentence. `nothing` is the line when no route uses it. One warn_line: "Backup covering · ..." or, when a
    job has nothing behind it, "No backup AI · ..." (Gemini's words, 2026-12-04)."""
    lead, details = meanwhile_parts(routes, is_down, suffix)
    return warn_line(lead, details) if lead else nothing


def _model_note(name: str, line: str) -> str:
    """A model's sentence on its machine's line: what covers its jobs meanwhile (a `meanwhile` line), or that it isn't working."""
    if line:
        return warn_line(line.partition(" · ")[0], f"`{name}` isn't working; {_details(line)}")
    return warn_line("Model not working", f"`{name}` isn't working right now.")


def machine_thing(tid: str, name: str, state: str = "", why: str = "", level: str = "ok", running: bool = False, action: Optional[dict] = None, key: str = "", row_state: str = "") -> dict:
    """One line of a machine's Running here list: "`name` · `state`" with `why`, a short muted line under it. `level` is its dot; only a `running` line is counted on the icon.
    `action` (a Start) is the very call the row of the same thing makes, with that row's `key` and `row_state` so a press shows and fails the same way."""
    return {"id": tid, "name": name, "state": state, "why": why, "level": level, "running": running, "action": action, "key": key, "rowState": row_state}


def _models_thing(n: int) -> dict:
    return machine_thing("models", f"{n} model{'s' if n != 1 else ''}", running=True)


def _program_things(p: dict) -> list:
    """A device's programs for its Running here list: the running ones as one line ("LM Studio + Claude"), each installed one that is not running on a grey line of its own.
    MultiProxy's own llama.cpp only runs while it holds a model, so it is named only while it runs and nothing else does. A device with no Courier has no per-program report:
    the app that answers is its line."""
    if p.get("kind") != "courier":
        return [machine_thing("programs", p["program"], running=True)] if p.get("program") else []
    engines = p.get("engines") or []
    up = [e for e in engines if e.get("running") and e["id"] != "llamacpp"] or [e for e in engines if e.get("running")]
    out = [machine_thing("programs", " + ".join(e["name"] for e in up), running=True)] if up else []
    return out + [machine_thing(f"program:{e['id']}", e["name"], "off", level="off") for e in engines if not e.get("running") and e["id"] != "llamacpp"]


def _put_thing(things: list, new: dict) -> list:
    """A warning takes the place of the line about the same thing (a program's line is matched by its name too), else it is added at the end."""
    for i, t in enumerate(things):
        if t["id"] == new["id"] or (new["id"].startswith("program:") and t["id"].startswith("program:") and t["name"] == new["name"]):
            if t.get("action") and not new.get("action"):
                new = {**new, "action": t["action"], "key": t["key"], "rowState": t["rowState"]}
            return things[:i] + [new] + things[i + 1:]
    return things + [new]


def cover_words(routes: list, is_down) -> str:
    """The short fact under a failing thing's line: who covers its jobs, or which have no backup ("Sonnet covering Dialogue"). Empty when no job uses it."""
    covers: dict = {}
    alone = []
    for r in routes:
        ais = r.get("ais") or []
        if any(is_down(a) for a in ais):
            nxt = next((a for a in ais if not is_down(a)), None)
            if nxt is None:
                alone.append(r["job"])
            else:
                covers.setdefault(nxt["name"], []).append(r["job"])
    parts = [f"{name} covering {_join(jobs)}" for name, jobs in covers.items()]
    if alone:
        parts.append(f"No backup for {_join(alone)}")
    return ". ".join(parts)


def _model_thing(key: str, name: str, word: str, level: str, routes: list, action: Optional[dict]) -> dict:
    """A failing model's line."""
    return machine_thing(key, name, word.lower(), cover_words(routes, lambda a, k=key: a.get("key") == k), level="bad" if uncovered(routes, lambda a, k=key: a.get("key") == k) else level,
                         running=word == "Failing often", action=action if action and action["kind"] == "start" else None, key=key, row_state="stopped")


# A provider status that is plain news, not a problem: shown with a grey dot, never amber (Gemini, 2026-12-04: "Downloaded, not running" is a status).
PLAIN_STATUS = {"Downloaded, not running"}


def uncovered(routes: list, is_down) -> bool:
    """True when some job's whole route is down, so nothing covers it. A job with another AI that is up is covered; an AI that is in no route has no job to lose."""
    for r in routes:
        ais = r.get("ais") or []
        if any(is_down(a) for a in ais) and all(is_down(a) for a in ais):
            return True
    return False


def _pc_uncovered(p: dict, routes: list, decisions: Optional[dict], voice: Optional[dict]) -> bool:
    """Does anything an offline device hosts have no cover? A routed job with no other AI, the voice service (never has a backup), the decision model with no stand-in."""
    if uncovered(routes, lambda a, pid=p["id"]: a.get("pc") == pid):
        return True
    if voice and voice.get("pc") == p["id"] and (voice.get("installed") or voice.get("state") == "unreachable") and not voice.get("fallback"):
        return True
    return bool(decisions and decisions.get("pc") == p["id"] and decisions.get("installed") and not decisions.get("fallback"))


def pc_in_use(pc_id: str, in_use_keys: Optional[set], decisions_pc: Optional[str] = None, voice_pc: Optional[str] = None) -> bool:
    """Is anything this device runs in use? One of its models, the decision model (`decisions_pc`: where it is installed) or the voice (`voice_pc`: where it runs). True when it can't be told."""
    if in_use_keys is None or any(k.startswith(f"pc:{pc_id}/") for k in in_use_keys):
        return True
    return ("decisions" in in_use_keys and decisions_pc == pc_id) or ("voice" in in_use_keys and voice_pc == pc_id)


RUNNING_STATES = ("ready", "too_slow", "starting", "getting_ready")          # a voice or decision model that is holding memory right now
CLOUD_VOICE_WHERE = "Inworld (cloud)"

SKYRIMNET_TALKING_S = 2 * 60          # a request from SkyrimNet this recently: connected
SKYRIMNET_GAME_RUNNING_S = 10 * 60    # the mod says Skyrim is running: a quiet moment or a loading screen this long still counts as connected


def skyrimnet_status(seen_at: Optional[float], game_running: bool, now: float) -> dict:
    """{"connected", "line"} for the Overview row. Connected = SkyrimNet asked something in the last 2 minutes, or the mod says Skyrim is running and it asked in the last 10.
    Otherwise grey: how long ago it was last seen, or that we are still waiting if it never has been this run."""
    if seen_at is None:
        return {"connected": False, "line": "Waiting for SkyrimNet"}
    age = max(0.0, now - seen_at)
    if age <= SKYRIMNET_TALKING_S or (game_running and age <= SKYRIMNET_GAME_RUNNING_S):
        return {"connected": True, "line": "Connected in-game"}
    if age < 3600:
        ago = f"{int(age // 60)} min ago"
    elif age < 12 * 3600:
        ago = f"{int(age // 3600)} h ago"
    else:
        ago = "earlier today"
    return {"connected": False, "line": "last seen " + ago}


def update_entry(what: str, version: str, tab: dict) -> dict:
    """One update waiting, for a Machines row: what it is ("llama.cpp"), the version on offer, and where its own Update button lives (overview_ui.py ovUpdates draws the words)."""
    return {"what": str(what), "version": str(version or ""), "tab": dict(tab)}


def tool_updates(pc_id: str, report: Optional[dict]) -> list:
    """Claude and Copilot on another device with a newer version waiting, as that device's Courier reports them (the Other devices tab's Update button)."""
    out = []
    for key, name in (("claude", "Claude"), ("copilot", "Copilot")):
        s = (report or {}).get(key)
        if isinstance(s, dict) and s.get("updateAvailable") and s.get("latestVersion"):
            out.append(update_entry(name, s["latestVersion"], {"to": "other", "openPc": pc_id}))
    return out


def holds_models(kind: Optional[str], program: Optional[str]) -> bool:
    """Whether another device's "running" for a model means it is loaded in that device's memory. Claude and Copilot there are programs that answer when asked: every model they
    offer says "running" and none is loaded. An AI server added by address ("openai") only lists names, and MultiProxy marks them all "running" (other_pcs), so nothing is known."""
    return kind != "openai" and program not in ("claude", "copilot")


def build(*, tracking: bool, figures: Optional[dict], this_pc: dict, local_models: list, local_speeds: dict, pcs: list, providers: list, health: dict,
          uses: dict, routes: list, decisions: Optional[dict], voice: Optional[dict], setup: dict, skyrimnet: Optional[dict] = None, models_off: bool = False, skyrim_folder_lost: bool = False, backup_line: str = "", move_line: str = "",
          jobs: Optional[list] = None, gpu: Optional[dict] = None, set_me_up: Optional[dict] = None, record: Optional[dict] = None, window: str = "hour", now: Optional[float] = None, tokens: Optional[dict] = None, skyrimnet_voice: Optional[dict] = None, skyrimnet_decisions: Optional[dict] = None, in_use_keys: Optional[set] = None, note_seen: Optional[dict] = None, voice_match: Optional[dict] = None, characters: Optional[dict] = None, plan: Optional[list] = None, fixed: Optional[list] = None, waiting: Optional[list] = None) -> dict:
    """The whole page. See the module comment. Inputs (all plain data):
      this_pc        {"name", "host", "gpu" (name or None), "usedMb", "totalMb", and for the CPU, Memory and GPU temp columns "cpuPct", "ramUsedMb", "ramTotalMb", "temps"
                     ([{"name", "c"}], one per card that gives its temperature); a figure that can't be read is left out, never guessed}
      local_models   [{"id", "name", "modelName", "state" (stopped|starting|running|failed)}]            local_speeds {id: {"state", "tokensPerSecond"}}
      pcs            [{"id", "online" (True|False|None), "gpu", "program", "models": [{"id", "name", "state"}], "problem" (str|None), "coveredBy", "usedMb", "totalMb"}]
      providers      [{"id", "name", "short" (the name the saved replies use), "state" (ok|warn|off), "status", "cloud" (bool)}]     health {short: {"level"}}
      uses           {row key: ["Dialogue", "Memories backup"]}      routes  [{"job", "ais": [{"key", "pc", "name"}]}]
      decisions      {"state", "label", "pc", "installed", "fallback"} or None        voice {"state", "label", "pc", "installed"} or None
                     Each may carry "also": [{"pc" ("" is this device), "state", "label", "model", "take", "backup" (its number on Routing, or None)}], every OTHER device it is
                     running on. A voice may carry "cloud": the first place is the cloud voice, which runs on no device of ours.
      setup          {"done": bool, "left": ["Add a provider", ...]}
      skyrimnet      {"connected": bool} or None when it was not measured (the row is then left out)
      jobs           [{"key", "job" (its name), "ais": [{"key", "pc", "name"}, ...]}] every job in the Routing tab's order, its steps in route order (expanded and shared exactly as that tab shows them)
      in_use_keys    the row keys something can send work to now (a task's first choice or backup, Everything else, SkyrimNet's Decisions or Voice), or None when it can't be told
      note_seen      {(host, note): first seen}, kept by the caller between polls: a device's warning shows once it has held NOTE_HOLD_SECONDS (None: every warning at once)
      plan           [{"task", "how" (order|turns|fastest), "ais": [{"key", "pc", "name", "model"}]}] who answers each task, Everything else and Decisions included: what the page lists
                     and its Backups table (None: taken from `jobs`)
      fixed          [(provider, model or "", time)] a Test that worked or a changed key: earlier failures are over (overview_v2.recovered)
      gpu            {device name ("This device" or a nickname): {"cards": real cards, "choices": {"local:<id>" | "decisions" | "voice": card id or None (Automatic)}}}"""
    track = bool(tracking and figures is not None)
    rows_pcs, rows_online, rows_idle, rows_unused, attention, machines = [], [], [], [], [], []
    matchers: dict = {}                                   # row key -> the test that says which saved replies (provider, model) are that row's: the new Overview counts them over its window
    now = time.time() if now is None else now
    # (a route names this device's model by its model name; its row goes by its id)
    local_ids = {"local:" + str(m.get("modelName") or m["id"]).removeprefix("local/"): f"local:{m['id']}" for m in local_models}
    plan = [{"task": t.get("task") or t.get("job"), "how": t.get("how") or "order", "ais": [{**a, "key": local_ids.get(a["key"], a["key"])} for a in t.get("ais") or [] if not a.get("elsewhere")]}
            for t in (plan if plan is not None else jobs or [])]
    planned = {a["key"] for t in plan for a in t["ais"]}
    record_entries = ((record or {}).get("entries") or []) if tracking else []

    def over(match) -> bool:
        """Something newer than the last failure worked (a reply, a Test, a changed key)."""
        reply, request = overview_v2.last_times(record_entries, match)
        return overview_v2.recovered(reply, request, overview_v2.fixed_at(fixed, match))

    def does_of(key: str) -> str:
        jobs = uses.get(key) or []
        return ", ".join(jobs[:3]) + (f" and {len(jobs) - 3} more" if len(jobs) > 3 else "")

    def speed_text(tps, typ) -> Optional[str]:
        if tps:
            return f"{tps:,.0f} tokens/s"
        if typ is not None:
            return f"{_secs(typ)} typical"
        return None

    def idle(*keys: str) -> bool:
        """Nothing can send this row work (any of its keys): it is grey and raises no warning. Never True when what is in use can't be told."""
        return in_use_keys is not None and not any(k in in_use_keys for k in keys)

    things: dict = {}                                     # "this" or a device's id -> the lines of its Running here list, each with its real state
    # (what an offline device's colour and sentence may speak of: only the services in use)
    used_voice = None if idle("voice") else voice
    used_decisions = None if idle("decisions") else decisions

    def add_attention(level: str, name: str, line: str, tab: dict, action: Optional[dict] = None, host: Optional[str] = None, note: Optional[str] = None, quiet: bool = False, thing: Optional[dict] = None) -> None:
        """`host` ("this" or a device's id) says the line is about a service on that machine: that machine's Running here list shows it (`note`, the full sentence, which is also what the
        hold is counted on; `thing`, the short line of the list: `machine_thing`; `quiet`: the machine is offline, its row already says so) and the page does not list it again. Lines
        with no host stay in the list of other things that need a look."""
        attention.append({"level": level, "name": name, "line": line, "tab": tab, **({"action": action, "key": "local:" + action["body"].get("id", "")} if action else {}),
                          **({"host": host, "note": None if quiet else (note if note is not None else line)} if host else {}), **({"thing": thing} if thing else {})})

    # ---- this device ----
    runs = ["MultiProxy"]
    running = [m for m in local_models if m["state"] == "running"]
    if models_off:                                        # the Settings switch: this PC runs no models (muted words, never amber or red)
        runs.append("Models off here")
    elif running:
        things["this"] = [_models_thing(len(running))]
    old_driver = this_pc.get("driverNotice")
    this_memory = _memory(this_pc.get("usedMb"), this_pc.get("totalMb"))
    if old_driver and not this_memory and this_pc.get("cardMb"):          # the card was read, only its live use wasn't: show its size, so the person sees it was found
        this_memory = f"{this_pc['cardMb'] / 1024:.0f} GB"
    machines.append({"name": "This device", "sub": this_pc.get("host") or "", "level": "ok", "word": "Online", "gpu": this_pc.get("gpu"),
                     "memory": this_memory, "memPct": _mem_pct(this_pc.get("usedMb"), this_pc.get("totalMb")), "runs": None, "tab": {"to": "local"}, "checkedAt": now,
                     "updates": list(this_pc.get("updates") or []),          # (an update waiting is not a fault: shown on the row, the dot stays as it is)
                     **machine_figures(this_pc)})
    if old_driver:
        attention.append({"level": "warn", "name": "NVIDIA driver too old", "line": old_driver["sentence"], "steps": old_driver["steps"], "link": old_driver["link"], "tab": {"to": "local"}})

    # ---- other devices ----
    offline_pcs = {p["id"] for p in pcs if p["online"] is False}
    updating_pcs = {p["id"] for p in pcs if p["online"] is False and p.get("updating")}          # every row on these says "Updating Courier", whatever kind of row it is
    checking_pcs = {p["id"] for p in pcs if p["online"] is None}          # not answered yet: every row on them says "Checking"
    pc_names = {p["id"]: p.get("name") or p["id"] for p in pcs}
    for p in pcs:
        online = p["online"]
        ready = [m for m in p["models"] if m["state"] == "running" and (p.get("kind") == "openai" or holds_models(p.get("kind"), m.get("program")))]          # (an address-only server keeps its count)
        updating = online is False and bool(p.get("updating"))          # its Courier was told to update and is restarting: grey "Updating Courier", nothing needs a look
        pc_used = pc_in_use(p["id"], in_use_keys, decisions.get("pc") if decisions and decisions.get("installed") else None,
                            voice.get("pc") if voice and (voice.get("installed") or voice.get("state") == "unreachable") else None)
        restart = p.get("restart") or None          # what starts again after its Courier update (courier_restarts.py): said on the same line as "Updating Courier"
        upd_note = courier_restarts.note_text(restart) if restart and (updating or online) else ""
        if updating:
            level, word = "off", UPDATING_WORD
        elif upd_note:                                # back, and its services are starting again: still "Updating Courier" until they run
            level, word = "off", UPDATING_WORD
        elif online is False:
            if p.get("codeChanged"):                      # reachable, only its code changed: amber, and the Other devices tab asks for the new code
                level, word = "warn", "Needs pairing code"
            else:
                level, word = ("bad" if _pc_uncovered(p, routes, used_decisions, used_voice) else "warn"), "Offline"
            if not pc_used:                               # offline, and nothing it runs is in use: grey, with the same word
                level = "off"
        elif online is None:
            level, word = "off", "Checking"
        elif p.get("problem"):
            level, word = "warn", "Needs a look"
        elif p.get("courierOlder"):
            level, word = "warn", "Courier needs update"
        else:
            level, word = "ok", "Online"
        if online or updating:          # (while it restarts the last known list stays, greyed, instead of turning into a dash)
            things[p["id"]] = _program_things(p) + ([_models_thing(len(ready))] if ready else [])
        machines.append({"id": p["id"], "name": p.get("name") or p["id"], "sub": "", "level": level, "word": word, "gpu": p.get("gpu"),
                         "memory": _memory(p.get("usedMb"), p.get("totalMb")) if online else None, "memPct": _mem_pct(p.get("usedMb"), p.get("totalMb")) if online else None,
                         **machine_figures(p if online else {}),
                         "runs": None, "tab": {"to": "other"}, **({"courierOlder": True} if online and p.get("courierOlder") and not updating and not upd_note else {}), "engineAt": p.get("engineAt") if online else None,
                         "updates": list(p.get("updates") or []) if online and not updating and not upd_note else [], "checkedAt": p.get("checkedAt"), **({"updating": True} if updating else {}), **({"inUpdate": True} if p.get("inUpdate") or updating else {}),
                         **({"updNote": upd_note} if upd_note else {})})
        if online is False and not updating and pc_used:
            add_attention(level, p.get("name") or p["id"], _hosted_line(p, routes, used_decisions, used_voice), {"to": "other"}, host=p["id"], quiet=True)
        elif p.get("problem"):
            _line = meanwhile(routes, lambda a, pid=p["id"]: a.get("pc") == pid, " until it is fixed", "")
            prog = p.get("problemProgram") or ""
            add_attention("warn", p.get("name") or p["id"], _line, {"to": "other"}, host=p["id"], note=_line or warn_line("Program problem", str(p["problem"])),
                          thing=machine_thing(f"program:{prog}" if prog else "problem", prog or "A program", "problem",
                                              cover_words(routes, lambda a, pid=p["id"]: a.get("pc") == pid) or "See Other devices", level="warn"))
        for m in p["models"]:
            key = f"pc:{p['id']}/{m['id']}"
            name_match = lambda prov, model, full=f"{p['id']}/{m['id']}": model == full
            state, action, test = "other", None, None
            courier = p.get("kind") == "courier" and m.get("program") and m.get("program") not in ("claude", "copilot")      # Claude and Copilot on that device have no load / unload: they answer when asked
            if updating:
                lv, wd, state = "off", UPDATING_WORD, "offline"
            elif online is False:
                lv, wd, state = ("bad" if not p.get("codeChanged") and uncovered([r for r in routes if any(a.get("key") == key for a in r["ais"])], lambda a, pid=p["id"]: a.get("pc") == pid) else "warn"), "Not ready", "offline"
            elif online is None:
                lv, wd = "off", "Checking"
            elif m["state"] == "running":
                lv, wd, state = "ok", "Running", "running"
                action = _action("stop", "/config/other-pcs/courier/action", {"id": p["id"], "program": m.get("program"), "action": "unload", "model": m["id"]},
                                 ("/config/other-pcs/courier/action", {"id": p["id"], "program": m.get("program"), "action": "load", "model": m["id"]})) if courier else None
                test = {"model": f"{p['id']}/{m['id']}"}
            elif m["state"] == "starting":
                lv, wd, state = "off", "Starting…", "starting"
            else:
                bad_state = m["state"] == "error"
                lv, wd, state = ("warn", "Not working", "stopped") if bad_state else ("off", "Stopped", "stopped")      # a crashed model on an online device needs a look (amber); a plain stop is on purpose (grey)
                action = _action("start", "/config/other-pcs/courier/action", {"id": p["id"], "program": m.get("program"), "action": "load", "model": m["id"]}) if courier else None
            if lv in ("ok",) and track and _failing_often(figures, name_match) and not over(name_match):
                lv, wd = "warn", "Failing often"
            n_req = _row_n(figures, name_match) if track else 0
            loaded = (m["state"] in ("running", "starting")) and m.get("program") not in (None, "claude", "copilot")      # loaded in Ollama / LM Studio / llama.cpp right now (Claude and Copilot are always 'ready': they only count when used)
            in_use = bool(uses.get(key)) or n_req > 0 or bool(loaded)            # routed, named by SkyrimNet, loaded now, or it answered / failed in the last hour; anything else goes in the closed "Not in use" section
            if online is False and not updating and not uses.get(key) and n_req == 0:
                lv, wd = "off", "Offline"          # a model nothing is routed to, on a device that is off, is just grey: it is not a problem (and it keeps the row it had, in the same place)
            if idle(key):
                lv = "off"
            if in_use and ((state == "stopped" and lv in ("bad", "warn")) or (lv == "warn" and wd == "Failing often")):
                _line = meanwhile(routes, lambda a, k=key: a.get("key") == k, " until it works again", "")
                add_attention(lv, m.get("name") or m["id"], _line, {"to": "other"}, host=p["id"], note=_model_note(m.get("name") or m["id"], _line),
                              thing=_model_thing(key, m.get("name") or m["id"], wd, lv, routes, action))
            matchers[key] = name_match
            (rows_pcs if in_use else rows_unused).append({"key": key, "name": m.get("name") or m["id"], "does": does_of(key), "where": p.get("name") or p["id"], "level": lv, "word": wd,
                             "speed": speed_text(None, _typical(figures, name_match)) if track and online else None,
                             "requests": _num(_row_n(figures, name_match)) if track else None, "avg": _avg_text(figures, name_match) if track else None, "failed": _failed_n(figures, name_match) if track else None, "tab": {"to": "other"}, "state": state, "action": action, "test": test,
                             "inUse": _in_use(figures, name_match) if track else False, "engine": m.get("program") not in ("claude", "copilot"),
                             "program": m.get("program"), "holds": holds_models(p.get("kind"), m.get("program")), "parent": f"engine:{p['id']}/{m['program']}" if m.get("program") else None, "unused": idle(key)})

        # the programs that device runs: one row each (Ollama, LM Studio, Claude ...), so the table names what the card says it runs. Requests and time add up the program's own models.
        listed = {f"pc:{p['id']}/{m['id']}" for m in p["models"]}
        unplaced = any(k.startswith(f"pc:{p['id']}/") and k not in listed for k in in_use_keys or ())          # a model in use that the device's list doesn't name: whose it is can't be told
        for e in p.get("engines") or []:
            fulls = {f"{p['id']}/{m['id']}" for m in p["models"] if m.get("program") == e["id"]}
            match = lambda prov, model, fulls=fulls: model in fulls
            if updating:
                lv, wd, state = "off", UPDATING_WORD, "offline"
            elif online is False:
                lv, wd, state = "warn" if p.get("codeChanged") else ("bad" if _pc_uncovered(p, routes, used_decisions, used_voice) else "warn"), "Not ready", "offline"
            elif online is None:
                lv, wd, state = "off", "Checking", "other"
            elif e["id"] in ("claude", "copilot"):
                lv, wd, state = "ok", "Ready", "running"
            elif e.get("running"):
                lv, wd, state = "ok", "Running", "running"
            else:
                lv, wd, state = "off", "Stopped", "stopped"
            engine_idle = not unplaced and idle(*(f"pc:{full}" for full in fulls))
            if engine_idle:
                lv = "off"
            call = {"id": p["id"], "program": e["id"], "model": ""}            # the very call Other devices makes for its Start / Stop buttons
            can = e.get("can") or {}
            action = None
            if online and p.get("kind") == "courier" and e["id"] not in ("claude", "copilot"):
                url = "/config/other-pcs/courier/action"
                if state == "stopped" and can.get("start"):
                    action = _action("start", url, {**call, "action": "start"})
                elif state == "running" and can.get("stop"):
                    action = _action("stop", url, {**call, "action": "stop"}, (url, {**call, "action": "start"}))
            if action and action["kind"] == "start":
                for t in things.get(p["id"]) or []:
                    if t["id"] == f"program:{e['id']}":
                        t.update({"action": action, "key": f"engine:{p['id']}/{e['id']}", "rowState": state})
            matchers[f"engine:{p['id']}/{e['id']}"] = match
            rows_pcs.append({"key": f"engine:{p['id']}/{e['id']}", "name": ENGINE_NAMES.get(e["id"]) or e.get("name") or "", "does": "", "where": p.get("name") or p["id"], "level": lv, "word": wd,
                             "speed": None, "requests": _num(_row_n(figures, match)) if track else None, "avg": _avg_text(figures, match) if track else None,
                             "failed": _failed_n(figures, match) if track else None, "tab": {"to": "other"}, "state": state, "action": action, "test": None,
                             "inUse": _in_use(figures, match) if track else False, "unused": engine_idle})

    # ---- the voice, speech to text or decision model waiting for graphics memory (gpu_guard.waiting_services) ----
    for w in waiting or []:
        import gpu_guard
        add_attention("warn", "Graphics memory", gpu_guard.plain(w["line"]), {"to": "local" if w["key"] == "decisions" else "voice"})
        attention[-1]["help"] = "memory-guard"

    # ---- models on this device ----
    for m in local_models:
        key = f"local:{m['id']}"
        match = lambda prov, model, ids=(m["id"], m.get("modelName")): prov == "Local" and model in ids
        model_idle = idle(key, "local:" + str(m.get("modelName") or m["id"]).removeprefix("local/"))
        if m.get("guardNote") and not model_idle:      # the graphics memory guard stopped it to protect Skyrim: said once, with the same Start the row has (it never starts itself while the game runs)
            import gpu_guard                            # (the row's words are a marked warning line; this list names the problem itself and shows them plain)
            add_attention("warn", "Graphics memory", gpu_guard.plain((m["guardNote"] + " " + m["guardWait"]).strip() if m.get("guardWait") else m["guardNote"]), {"to": "local"}, _action("start", "/config/local-models/start", {"id": m["id"]}))
            attention[-1]["help"] = "memory-guard"
        lv, wd = {"running": ("ok", "Running"), "starting": ("off", "Starting…"), "failed": ("warn", "Not working")}.get(m["state"], ("off", "Stopped"))
        state = "running" if m["state"] == "running" else "starting" if m["state"] == "starting" else "stopped"
        test = {"model": m.get("modelName") or f"local/{m['id']}"} if state == "running" else None
        action = (_action("stop", "/config/local-models/stop", {"id": m["id"]}, ("/config/local-models/start", {"id": m["id"]})) if state == "running" else _action("start", "/config/local-models/start", {"id": m["id"]}) if state == "stopped" else None)
        if lv == "ok" and track and _failing_often(figures, match) and not over(match):
            lv, wd = "warn", "Failing often"
        if model_idle:
            lv = "off"
        in_use = bool(uses.get(key)) or (track and _row_n(figures, match) > 0)
        if in_use and lv in ("bad", "warn"):
            _line = meanwhile(routes, lambda a, k=key: a.get("key") == k, " until it works again", "")
            add_attention(lv, m["name"], _line, {"to": "local"}, host="this", note=_model_note(m["name"], _line), thing=_model_thing(key, m["name"], wd, lv, routes, action))
        sp = local_speeds.get(m["id"]) or {}
        tps = sp.get("tokensPerSecond") if sp.get("state") == "ok" and m["state"] == "running" else None
        matchers[key] = match
        (rows_pcs if in_use else rows_unused).append({"key": key, "name": m.get("name") or m.get("modelName") or m["id"], "does": does_of(key), "where": "This device", "level": lv, "word": wd,
                         "speed": speed_text(tps, None) if m["state"] == "running" else None,
                         "requests": _num(_row_n(figures, match)) if track else None, "avg": _avg_text(figures, match) if track else None, "failed": _failed_n(figures, match) if track else None, "tab": {"to": "local"}, "tps": tps, "state": state, "action": action, "test": test,
                         "inUse": _in_use(figures, match) if track else False, "unused": model_idle})

    def also_running(key: str, svc: dict, title: str, tab: dict) -> None:
        """The decision model or the voice running on a device that is not its first place (a backup, or nothing sends it work): a row and a Running here line of its own,
        each with its Shut down. Green only for a backup that is in use; otherwise grey. Never a warning: the first place's row says what is wrong."""
        for a in svc.get("also") or []:
            pid, st = a.get("pc") or "", a.get("state") or ""
            stopped = st in ("stopped", "died", "error") and bool(a.get("backup"))          # a configured backup that is off: still listed, with Start
            if (st not in RUNNING_STATES and not stopped) or pid in offline_pcs or pid in checking_pcs or (pid and pid not in pc_names):
                continue
            n = a.get("backup")
            host, up = pid or "this", st in ("ready", "too_slow")
            used = bool(n) and not idle(key)
            call = {"pc": host} if key == "decisions" else ({"id": pid} if pid else {})
            url = "/config/decisions/%s" if key == "decisions" else ("/config/voice/pc/%s" if pid else "/config/voice/%s")
            action = _action("stop", url % "stop", call, (url % "start", call)) if up else (_action("start", url % "start", call) if stopped else None)
            word = "Stopped" if stopped else ((a.get("label") or "Running") if up else "Starting…")
            own = None
            if key == "voice" and (skyrimnet_voice or {}).get("use") == "own":
                own = skyrimnet_voice_use.own_voice_words(skyrimnet_voice.get("engine"))
            elif key == "decisions" and (skyrimnet_decisions or {}).get("use") == "own":
                own = skyrimnet_voice_use.own_decisions_words(skyrimnet_decisions.get("provider"))
            rid = f"{key}:{host}"
            rows_pcs.append({"key": rid, "name": voice_title(a) if key == "voice" else title, "does": f"Backup {n}" if n else "Not in use", "where": pc_names.get(pid, pid) or "This device",
                             "level": "ok" if up and used and not own else "off", "word": own or word, "speed": None, "requests": None, "avg": None, "failed": None, "line": None, "details": None,
                             "tab": {"to": "decisions", "row": host} if key == "decisions" else tab, "state": "running" if up else ("stopped" if stopped else "starting"), "action": action, "test": None,
                             "inUse": False, "own": own, "unused": not used, "model": set_up_model_name(key, a)})
            things.setdefault(host, []).append(machine_thing(key, "Voice" if key == "voice" else "Decision model", "" if up else ("off" if stopped else "starting"), running=up, level="ok" if up and used else "off",
                                                             action=action if stopped else None, key=rid, row_state="running" if up else ("stopped" if stopped else "starting")))

    # ---- the decision model and voice ----
    for key, svc, title, does, tab in (("decisions", decisions, "Quick decisions", "Quick decisions", {"to": "decisions", "row": (decisions or {}).get("pc") or "this"}),
                                        ("voice", voice, "Voice", "Voices", {"to": "voice"})):
        if svc:
            also_running(key, svc, title, tab)
        if key == "decisions" and svc and svc.get("cloudOnly"):
            rows_pcs.append({"key": key, "name": title, "does": does, "where": pc_names.get(svc.get("pc") or "", svc.get("pc")) or "This device", "level": "off", "word": "Not used",
                             "speed": None, "requests": None, "avg": None, "failed": None, "line": None, "details": None, "tab": tab, "state": "other", "action": None, "test": None, "inUse": False})
            continue
        if not svc or not (svc.get("installed") or svc.get("state") == "unreachable"):
            continue
        st = svc.get("state") or ""
        cover_lv = "warn" if svc.get("fallback") else "bad"          # (only for a device that is offline) covered by a voice backup, or the decision model's stand-in
        pc_id = svc.get("pc") or ""
        can = bool(svc.get("installed"))
        url = "/config/decisions/%s" if key == "decisions" else ("/config/voice/pc/%s" if pc_id else "/config/voice/%s")
        body = ({"pc": pc_id or "this"} if key == "decisions" else ({"id": pc_id} if pc_id else {}))
        state, action = "other", None
        if st in ("ready", "too_slow"):
            lv, wd, state = "ok", svc.get("label") or "Running", "running"
            action = _action("stop", url % "stop", body, (url % "start", body)) if can else None
        elif st == "unreachable":
            lv, wd, state = cover_lv, "Not ready", "offline"
        elif st in ("died", "error", "stopped"):
            lv, wd, state = ("off" if st == "stopped" else "warn"), "Stopped" if st == "stopped" else (svc.get("label") or "Service stopped"), "stopped"      # stopped on purpose: grey; crashed with its device up: amber
            action = _action("start", url % "start", body) if can else None
            if key == "decisions" and svc.get("localFirst") and can:         # the player chose it to answer first and it is off: decisions are quietly going somewhere else
                lv = "warn"
        elif st in ("starting", "getting_ready", "installing"):
            lv, wd, state = "off", "Starting…" if st != "installing" else (svc.get("label") or "Installing"), "starting"
        else:
            lv, wd = "off", svc.get("label") or "Stopped"
        if key == "voice" and svc.get("backups") and st in ("died", "error", "stopped", "unreachable"):          # with voice backups: amber while one covers it, red when nothing does
            lv = "warn" if svc.get("fallback") else "bad"
        if pc_id in updating_pcs:
            lv, wd, state, action = "off", UPDATING_WORD, "offline", None          # (the device's own word, the same as its Machines row)
        elif pc_id in checking_pcs:
            lv, wd, state, action = "off", "Checking", "other", None
        where = pc_names.get(svc.get("pc") or "", svc.get("pc")) or "This device"           # (the id is only the key: the page shows the name)
        cloud = key == "voice" and bool(svc.get("cloud"))
        if cloud:                                      # the cloud voice runs on no device: nothing here to shut down (this device's own voice, if it runs, has its own row)
            where, action = CLOUD_VOICE_WHERE, None
        own_voice = None
        if key == "voice" and (skyrimnet_voice or {}).get("use") == "own" and st in ("ready", "too_slow", "starting", "getting_ready"):          # SkyrimNet speaks with its own engine: the row says so (grey), our voice is only available
            own_voice = skyrimnet_voice_use.own_voice_words(skyrimnet_voice.get("engine"))
            lv, wd = "off", own_voice
        if key == "decisions" and (skyrimnet_decisions or {}).get("use") == "own" and st in ("ready", "too_slow", "starting", "getting_ready"):          # SkyrimNet's Decisions job goes to a provider of its own: the row says so (grey), our decision model is only available
            own_voice = skyrimnet_voice_use.own_decisions_words(skyrimnet_decisions.get("provider"))
            lv, wd = "off", own_voice
        if idle(key):                                                # nothing is sent to it: grey, whatever its state
            lv = "off"
        match = (lambda prov, model: prov == "Local decision model") if key == "decisions" else (lambda prov, model: False)
        matchers[key] = match
        typ = _typical(figures, match) if track else None
        details = None
        if key == "voice" and track:
            v = (figures or {}).get("voice") or {}
            typ = v.get("typical")                                              # the middle SPEAKING time of the hour's lines (None under 5 lines with it)
            if v.get("waiting") is not None and v.get("speaking") is not None:
                details = [["Waiting", _secs(v["waiting"])], ["Speaking", _secs(v["speaking"])]]      # (averages of the hour's lines that have both times)
        rows_pcs.append({"key": key, "name": voice_title(svc) if key == "voice" else title, "does": does, "where": where, "level": lv, "word": wd, "speed": speed_text(None, typ) if st == "ready" else None,
                         "requests": _service_requests(key, figures, match) if track else None,
                         "avg": _service_avg(key, figures, match) if track else None,
                         "failed": _service_failed(key, figures, match) if track else None,
                         "line": None, "details": _decision_cells(figures) if track and key == "decisions" else details, "tab": tab, "state": state, "action": action, "test": None,
                         "inUse": (own_voice is None) if key == "voice" else (_in_use(figures, match) if track and own_voice is None else False), "own": own_voice, "unused": idle(key),
                         "model": set_up_model_name(key, svc)})       # (voice leaves no per-service trace: the question is always asked)
        host = "this" if pc_id in ("", this_pc["name"]) else pc_id
        label = "Voice" if key == "voice" else "Decision model"
        if svc.get("installed") and not cloud and pc_id not in offline_pcs - updating_pcs and pc_id not in checking_pcs:
            up = st in ("ready", "too_slow") and pc_id not in updating_pcs
            word = "" if up or pc_id in updating_pcs else "starting" if state == "starting" else "off" if st == "stopped" else "not working"
            things.setdefault(host, []).append(machine_thing(key, label, word, running=up, level="ok" if up and not idle(key) else "off",
                                                             action=action if action and action["kind"] == "start" else None, key=key, row_state=state))
        if lv in ("bad", "warn") and svc.get("pc") not in offline_pcs:          # (on an offline device the device's own line already names it)
            fb = svc.get("fallback")
            word = "off" if st == "stopped" else "not working" if st in ("died", "error", "unreachable") else wd.lower()
            why = f"Routed to {fb}" if fb else "Not being answered" if key == "decisions" else "No voices"
            add_attention(lv, title, _service_line(key, svc) if not (key == "decisions" and svc.get("localFirst") and st in ("stopped", "died", "error")) else _local_off_line(svc), tab, host=host,
                          thing=machine_thing(key, label, word, why, level="bad" if not fb else lv, running=state == "running",
                                              action=action if action and action["kind"] == "start" else None, key=key, row_state=state))

    # ---- providers ----
    for p in providers:
        key = f"provider:{p['short']}"
        used = bool(uses.get(key)) or key in planned
        n_req = _row_n(figures, lambda prov, model, s=p["short"]: prov == s) if track else 0
        if p["state"] == "off" and not used and not n_req:
            continue                                   # never set up and nothing points at it: not worth a row
        h = (health.get(p["short"]) or {}).get("level") if track else None
        if h == "bad" and over(lambda prov, model, s=p["short"]: prov == s):
            h = None                                      # the hour's errors are still counted, but it works again
        if p["state"] == "ok":
            ago = ((figures or {}).get("lastReplyAgo") or {}).get(p["short"]) if track else None
            lv, wd = ("warn", "Errors") if h == "bad" else ("warn", "Slow") if h == "warn" else ("ok", "In use" if ago is not None and ago <= IN_USE_SECONDS else "Ready")
        elif p["state"] == "warn":
            lv, wd = ("off" if p.get("status") in PLAIN_STATUS else "warn"), p.get("status") or "Needs a look"
        else:
            lv, wd = "off", p.get("status") or "Not set up"
        # (a provider has no line above the tiles: its row in the Models and services table says it)
        typ = _typical(figures, lambda prov, model, s=p["short"]: prov == s) if track else None
        matchers[key] = lambda prov, model, s=p["short"]: prov == s
        row = {"key": key, "name": p.get("name") or "", "does": does_of(key), "where": p.get("where") or "Cloud", "level": lv, "word": wd,
               "speed": speed_text(None, typ), "requests": _num(n_req) if track else None, "avg": _avg_text(figures, lambda prov, model, s=p["short"]: prov == s) if track else None,
               "failed": _failed_n(figures, lambda prov, model, s=p["short"]: prov == s) if track else None, "tab": {"to": "setup", "provider": p["id"]},
               "test": ({"model": p["testModel"], **({"next": list(p["testNext"])} if p.get("testNext") else {})} if p.get("testModel") and p["state"] == "ok" else None),
               "unused": idle(key)}
        if row["unused"]:
            row["level"] = "off"          # (where the row is listed still follows its state, `lv`)
        if not p.get("cloud", True):
            rows_pcs.append(row)
        elif used or n_req or lv in ("warn", "bad"):
            rows_online.append(row)                    # in a route, the decision backup, asked in the last hour, or not healthy: a problem is never hidden
        else:
            rows_idle.append(row)                      # ready but not used yet: one closed section

    # ---- something a task is set to use that no list above names (a model its program no longer lists, a device or a model that was removed): it stays on the page ----
    have = {r["key"] for r in rows_pcs + rows_online + rows_idle + rows_unused}
    pc_by_id = {p["id"]: p for p in pcs}
    for t in plan:
        for a in t["ais"]:
            key = a["key"]
            kind, _, rest = key.partition(":")
            if key in have or kind not in ("pc", "local"):
                continue
            have.add(key)
            if kind == "pc":
                pid, _, model = rest.partition("/")
                p = pc_by_id.get(pid)
                where, tab = (p.get("name") or pid) if p else pid, {"to": "other"}
                if p and p["online"] is None:
                    lv, wd, state = "off", "Checking", "other"
                elif p and p["online"]:
                    lv, wd, state = "off", "Not listed", "other"
                elif pid in updating_pcs:
                    lv, wd, state = "off", UPDATING_WORD, "offline"
                else:
                    lv, wd, state = ("bad" if uncovered(routes, lambda x, k=key: x.get("key") == k) else "warn"), "Not ready", "offline"
                matchers[key] = lambda prov, model_, full=rest: model_ == full
            else:
                model, where, tab = rest, "This device", {"to": "local"}
                lv, wd, state = ("bad" if uncovered(routes, lambda x, k=key: x.get("key") == k) else "warn"), "Not installed", "stopped"
                matchers[key] = lambda prov, model_, m_=rest: prov == "Local" and model_ == m_
            rows_pcs.append({"key": key, "name": model, "does": does_of(key), "where": where, "level": lv, "word": wd, "speed": None, "requests": None, "avg": None, "failed": None,
                             "tab": tab, "state": state, "action": None, "test": None, "inUse": False, "unused": False})

    # ---- a model its own engine says is failing (couldn't load, answered with nothing...): one line with the reason; a route with nothing behind it says so ----
    for r in routes:
        ais_in = r.get("ais") or []
        for a in ais_in:
            note = a.get("trouble")
            if not note:
                continue
            if len(ais_in) == 1:
                add_attention("bad", a["name"], warn_line("Model failing, no backup", f"{r['job']} has no backup and its model is failing. {note}."), {"to": "routing"})
            elif not any(x["name"] == a["name"] for x in attention):
                add_attention("warn", a["name"], warn_line("Backup covering", f"{r['job']} is using its backup. {note}."), {"to": "routing"})

    # ---- the Dialogue AI that was asked and mostly did not answer: NPCs go quiet, so it gets its own plain line ----
    if track:
        for r in routes:
            if r.get("job") != "Dialogue":
                continue
            for a in r.get("ais") or []:
                match = _ai_match(a, local_models)
                n, ok = _counts(figures, match)
                failed = n - ok
                if match is None or failed < DIALOGUE_FAILED_MIN or failed <= ok:
                    continue
                backup = any(b is not a and (b.get("key") != a.get("key")) for b in r["ais"])
                line = warn_line("NPCs may stay quiet", f"`{a['name']}` missed {failed} of {n} Dialogue requests in the last hour.")
                same = next((x for x in attention if x["name"] == a["name"]), None)
                if same:                                         # that AI already has a line: this one leads it
                    same["line"] = join_lines([line, same["line"]])
                    if not backup:
                        same["level"] = "bad"
                else:
                    add_attention("warn" if backup else "bad", a["name"], line, {"to": {"local": "local", "pc": "other"}.get((a.get("key") or "").partition(":")[0], "setup")})

    # ---- columns: a column that is empty for most rows is left out ----
    rows_idle = rows_unused + rows_idle                  # the models nobody uses come first, then the ready online providers: one closed section
    for r in rows_idle:
        r["tier"] = "idle"
    all_rows = rows_pcs + rows_online + rows_idle
    shown_rows = rows_pcs + rows_online or all_rows      # (the closed section never decides which columns exist)

    def mostly_empty(field: str) -> bool:
        return not shown_rows or sum(1 for r in shown_rows if r.get(field)) * 2 < len(shown_rows)

    for r in all_rows:
        _name_the_row(r)
        r["uses"] = list(uses.get(r.get("key")) or [])          # (every job the row serves, whole: the Overview's "+N tasks" pill and its backup-only card read it)

    cols = {"actions": any(r.get("action") or r.get("test") for r in all_rows), "does": not mostly_empty("does"), "speed": track and not mostly_empty("speed"), "requests": track, "avg": track, "result": track or any(r.get("action") or r.get("test") for r in all_rows), "details": track and any(r.get("key") in ("decisions", "voice") for r in all_rows)}
    if cols["does"]:
        for r in all_rows:
            if not r.get("does"):
                r["does"] = _what_it_is(r) if not uses.get(r.get("key")) else ""
    groups = [g for g in ({"title": "On your devices", "rows": rows_pcs}, {"title": "Online providers", "rows": rows_online}) if g["rows"]]
    job_card, card_lines = _job_card(jobs or [], all_rows, figures if track else None, decisions, voice, pc_names, providers, gpu or {})

    # ---- the tiles: only what can really be measured ----
    tiles = []
    if track:
        tiles.append({"id": "rate", "value": f"{figures['perMinute']:.0f} / min" if figures["perMinute"] >= 10 else f"{figures['perMinute']:.1f} / min", "label": "Requests per minute"})
        if figures.get("typical") is not None:
            tiles.append({"id": "wait", "value": _secs(figures["typical"]), "label": "Typical wait for a reply"})
        tps = sorted(r["tps"] for r in rows_pcs if r.get("tps"))
        if tps:
            tiles.append({"id": "tps", "value": f"{tps[len(tps) // 2]:,.0f}", "label": "Tokens per second (local)"})
        tiles.append({"id": "failed", "value": _num(figures["failuresToday"]), "label": "Failures today"})
    if pcs:
        tiles.append({"id": "pcs", "value": f"{1 + sum(1 for p in pcs if p['online'])} of {1 + len(pcs)}", "label": "Devices online"})

    # ---- setup ----
    left = [] if setup.get("done") else list(setup.get("left") or [])
    setup_box = {"show": bool(left), "left": len(left),
                 "title": "Just two setup steps left." if len(left) == 2 else f"{WORDS.get(len(left), str(len(left)))} setup step{'s' if len(left) != 1 else ''} left.",
                 "line": (_join(left)[0].upper() + _join(left)[1:] + ".") if left else ""}

    quick = quick_block((figures or {}).get("quick"), {p["short"]: p["name"] for p in providers}) if track else None

    if skyrim_folder_lost:       # silent while the folder is fine; one warning line (opens Settings > folders) when it is not set, gone or unreadable
        add_attention("warn", "Skyrim folder", warn_line("SkyrimNet folder not found", "MultiProxy couldn't find your SkyrimNet folder. Pick it in Settings."), {"to": "settings", "section": "folders"})

    if backup_line:              # silent when the settings were backed up (or there was nothing to back up); one amber line when some file was not copied (settings_backup.py)
        add_attention("warn", "Settings backup", backup_line, {"to": "settings", "section": "folders"})

    if move_line:                # the saved Routing settings could not be moved to the new version (routing_move.py)
        add_attention("warn", "Routing settings", move_line, {"to": "settings", "section": "folders"})

    order = {"bad": 0, "warn": 1}
    attention.sort(key=lambda a: order.get(a["level"], 2))
    for m in machines:
        m["checked"] = overview_v2._ago_text(now, m.get("checkedAt"))
    current = set()
    for m in machines:                                   # something failing on an ONLINE machine: its line in that machine's Running here list says so, and the dot is amber "Needs a look"
        host = m.get("id") or "this"
        mine = sorted(things.get(host) or [], key=lambda t: {"voice": 1, "decisions": 2}.get(t["id"], 0))          # programs and models, then the voice, then the decision model
        if m.get("updating"):                            # the last known list, greyed
            mine = [{**t, "level": "off", "action": None} for t in mine]
        warned = [a for a in attention if a.get("host") == host and a.get("note")]
        if warned and m.get("word") not in ("Offline", "Not ready") and not m.get("inUpdate"):          # while its Courier updates, everything the update stops is expected to be off: no warning, no amber dot
            notes = list(dict.fromkeys(a["note"] for a in warned))
            if note_seen is not None:                    # a warning shows once it has held for NOTE_HOLD_SECONDS: a device starting, reconnecting or just back from a Courier update fixes itself without a blink
                current.update((host, n) for n in notes)
                notes = [n for n in notes if now - note_seen.setdefault((host, n), now) >= NOTE_HOLD_SECONDS]
            if notes:
                m["notes"] = notes
                for a in warned:
                    if a["note"] in notes and a.get("thing"):
                        mine = _put_thing(mine, a["thing"])
                if m["level"] == "ok":
                    m["level"] = "warn"
                    if m["word"] == "Online":
                        m["word"] = "Needs a look"
        if m.get("courierOlder"):                        # the device itself: its Courier is behind (the page says how to update it)
            mine = [machine_thing("courier", "Courier", "needs update", level="warn")] + mine
        m["things"] = mine
        names = [t["name"] for t in mine if t["running"]]
        base = ["MultiProxy"] + (["Models off here"] if models_off else []) if host == "this" else []
        m["runs"] = ", ".join(base + names) or None
    if note_seen is not None:                            # a note that went away starts its wait again when it comes back
        for k in [k for k in note_seen if k not in current]:
            del note_seen[k]
    mcols = {"gpu": any(m.get("gpu") for m in machines), "memory": any(m.get("memory") for m in machines), "runs": any(m.get("runs") for m in machines)}
    v2 = overview_v2.build_v2(tokens=tokens, characters=characters, record=record if track else None, window=window, rows=all_rows, matchers=matchers, routes=routes, job_card=job_card, machines=machines, now=now, plan=plan, fixed=fixed)
    return {"v2": v2, "tracking": track, "tiles": tiles, "quick": quick, "machines": machines, "mcols": mcols, "groups": groups, "jobCard": job_card, "cardLines": card_lines, "cols": cols, "attention": attention, "voiceMatch": _voice_match(voice_match), "setup": setup_box, "setMeUp": set_me_up or {"show": False}, "skyrimnet": ({"connected": bool(skyrimnet.get("connected")), "line": str(skyrimnet.get("line") or ""), "preset": preset_flag.WORDS["overview"] if skyrimnet.get("preset") else ""} if isinstance(skyrimnet, dict) else None),
            "idle": {"title": f"Not in use ({len(rows_idle)} model{'s' if len(rows_idle) != 1 else ''} on {len({r['where'] for r in rows_idle})} device{'s' if len({r['where'] for r in rows_idle}) != 1 else ''})", "rows": rows_idle} if rows_idle else None}


def _voice_match(voice_match: Optional[dict]) -> Optional[dict]:
    """The Overview's line when SkyrimNet does not send its speech the way the Voice tab's Standard | Streaming switch says (voice_streaming.MISMATCH_WORDS), in the
    SkyrimNet row (overview_ui.py ovSkyrimNet; 2026-12-04, its own reserved line was a blank gap), opening the Voice tab. None when that choice can't be made here (no Breeze);
    an empty line while they match or it is not known."""
    if not isinstance(voice_match, dict) or not voice_match.get("watch"):
        return None
    return {"level": "warn", "name": "Voice", "line": str(voice_match.get("line") or ""), "tab": {"to": "voice"}}


def _decision_chain(decisions: dict, fallback_steps: list, step) -> list:
    """Who answers decisions, in the order of Who answers decisions: the local model (when it is installed), then each answerer with a key, as the other job rows list their steps.
    `decisions["chain"]` is that order (multiproxy builds it from decision_handles.order); without it the old one or two steps stand."""
    chain = decisions.get("chain") or []
    if not chain:
        return fallback_steps
    local = fallback_steps[0] if fallback_steps and fallback_steps[0].get("key") == "decisions" else next((s for s in fallback_steps if s.get("key") == "decisions"), None)
    out = []
    for i, c in enumerate(chain):
        if c["key"] == "local":
            out.append({**(local or step(i + 1, {"key": "decisions", "name": "Quick decisions", "pc": decisions.get("pc") or None})), "n": i + 1})
        else:
            s = step(i + 1, {"key": f"provider:{c['name']}", "name": c["name"], "pc": None})
            out.append({**s, "n": i + 1, "level": s["level"] if s["level"] != "off" else "ok"})            # (it is in the chain only because it has a key: ready to answer)
    return out


def voice_title(voice: Optional[dict]) -> str:
    """The Voice row's name: "Voice (Breeze, Most natural)", or "Voice (Higgs)" for a voice with no takes, or plain "Voice" when no voice model is set or known. The words are the
    ones the Voice tab already uses (a model's short name, a take's name: voice_engine's `label`s), so the Overview never names a voice differently."""
    import voice_engine
    vm = voice_engine.VOICE_MODELS.get(str((voice or {}).get("model") or ""))
    if vm is None:
        return "Voice"
    take = vm.take((voice or {}).get("take")) if vm.takes else None
    return f"Voice ({vm.label}, {take.label})" if take is not None else f"Voice ({vm.label})"


def set_up_model_name(key: str, svc: Optional[dict]) -> Optional[str]:
    """The model set up for the voice or the decision model on that device, by its own tab's name for it ("Breeze", "Kev-4B"): the Name those rows show on the Overview, running
    or not, as a chat row shows its model. None unless MultiProxy knows it: the cloud voice, or no model or one it has no name for (the row then keeps its service's name)."""
    if not svc or svc.get("cloud"):
        return None
    if key == "voice":
        import voice_engine as engine
        models = engine.VOICE_MODELS
    else:
        import decision_engine as engine
        models = engine.MODELS
    spec = models.get(str(svc.get("model") or ""))
    return spec.label if spec is not None else None


def _job_card(jobs: list, all_rows: list, figures: Optional[dict], decisions: Optional[dict], voice: Optional[dict], pc_names: dict, providers: list, gpu: dict) -> tuple:
    """The "Where each job runs" card and the shared-graphics-card lines. Built from the routes themselves (the very list the Routing tab shows), so the first choice here is the
    first choice there. A step's dot and device are those of its row in Models and services. -> (card or None, [lines])"""
    import routing
    lookup = {r["key"]: r for r in all_rows}
    local_providers = {f"provider:{p['short']}" for p in providers if not p.get("cloud", True)}

    def step(n: int, t: dict) -> dict:
        if t.get("elsewhere"):                         # SkyrimNet sends this model to a provider MultiProxy does not carry: nothing is wrong, MultiProxy just never sees it
            return {"n": n, "name": t["name"], "where": "SkyrimNet", "level": "off", "key": t["key"]}
        row = lookup.get(t["key"])
        if t["key"] == "decisions" and not row and decisions:      # the Quick decisions model, on the device it runs on, whether or not it is installed yet
            return {"n": n, "name": "Quick decisions", "where": pc_names.get(decisions.get("pc") or "", decisions.get("pc")) or "This device", "level": "off", "key": "decisions"}
        where = row["where"] if row else ("Cloud" if t["key"].startswith("provider:") else (t.get("pc") or "This device"))
        return {"n": n, "name": row["name"] if row else t["name"], "where": where, "level": row["level"] if row else "off", "key": t["key"]}

    def job_figs(key: str) -> tuple:
        j = ((figures or {}).get("jobs") or {}).get(key)
        return (_num(j["n"]) if j and j["n"] else None, _secs(j["avg"]) if j and j.get("avg") is not None else None)

    rows = []
    for j in jobs:
        n, avg = job_figs(j["key"])
        row = {"key": j["key"], "job": j["job"], "steps": [step(i + 1, t) for i, t in enumerate(j["ais"])], "requests": n, "avg": avg, "tab": {"to": "routing", "job": j["key"]}}
        if j["key"] == "decisions" and decisions:
            # The Routing tab's own "decisions" job is the Quick decisions row: it lists every answerer of Who answers decisions and counts every decision answered, whoever answered it
            # (the saved route names the local model alone, and the speed log has no "decisions" job figure, so it used to show one step and two dashes).
            row["steps"] = _decision_chain(decisions, row["steps"], step)
            where = pc_names.get(decisions.get("pc") or "", decisions.get("pc")) or "this device"
            da = decision_answers(figures, where)
            row.update({"requests": _num(da["n"]) if da else None, "avg": _secs(da["avg"]) if da else None, "requestsHover": da["hover"] if da else None})
        rows.append(row)
    extra = []
    if decisions and decisions.get("installed") and not any(j["key"] == "decisions" for j in jobs):
        local = step(1, {"key": "decisions", "name": "Quick decisions", "pc": decisions.get("pc") or None})
        local["where"] = pc_names.get(decisions.get("pc") or "", decisions.get("pc")) or "This device"
        steps = [local]
        fb = decisions.get("fallback")
        if fb:
            fbs = step(2, {"key": f"provider:{fb}", "name": fb, "pc": None})
            steps = [local, fbs] if decisions.get("localFirst") else [fbs, local]
            steps = [{**s, "n": i + 1} for i, s in enumerate(steps)]
        steps = _decision_chain(decisions, steps, step)
        da = decision_answers(figures, str(local["where"]).lower() if local["where"] == "This device" else local["where"])
        extra.append({"key": "decisions", "job": "Quick decisions", "steps": steps, "requests": _num(da["n"]) if da else None, "avg": _secs(da["avg"]) if da else None,
                      "requestsHover": da["hover"] if da else None, "tab": {"to": "decisions", "row": decisions.get("pc") or "this"}})
    if voice and voice.get("installed"):
        vs = step(1, {"key": "voice", "name": voice_title(voice), "pc": voice.get("pc") or None})
        vs["where"] = CLOUD_VOICE_WHERE if voice.get("cloud") else pc_names.get(voice.get("pc") or "", voice.get("pc")) or "This device"
        v = (figures or {}).get("voice")
        extra.append({"key": "voice", "job": "Voice", "steps": [vs], "requests": _num(v["n"]) if v and v.get("n") else None, "avg": _secs(v["avg"]) if v and v.get("avg") is not None else None,
                      "tab": {"to": "voice"}})
    # Quick decisions and Voice sit where the Routing tab lists "decisions": after the jobs that come before it, then the rest
    dec_at = routing.order_of("decisions")
    at = next((i for i, r in enumerate(rows) if routing.order_of(r["key"]) > dec_at), len(rows))
    rows = rows[:at] + extra + rows[at:]

    # ---- one line when a local first choice and the voice (or the decision model) run on the same device and the same card ----
    lines = []
    if voice and voice.get("installed") and not voice.get("cloud"):
        dev = pc_names.get(voice.get("pc") or "", voice.get("pc")) or "This device"
        info = gpu.get(dev) or {}

        def same_card(choice_key: Optional[str]) -> bool:
            cards = info.get("cards") or 0
            if cards <= 1:
                return cards == 1                      # (one real card: they are on it. No card information: nothing is claimed)
            ch = info.get("choices") or {}
            return bool(choice_key and ch.get(choice_key) and ch.get(choice_key) == ch.get("voice"))      # (several cards: only when both were put on the same one)

        users = []
        for r in rows:
            if r["key"] == "voice" or not r["steps"]:
                continue
            first = r["steps"][0]
            k = first["key"]
            if k == "decisions":
                on, ck = first["where"], "decisions"
            elif k.startswith("local:"):
                on, ck = "This device", k
            elif k.startswith("pc:"):
                row = next((x for x in all_rows if x["key"] == k), None)
                if not row or not row.get("engine"):
                    continue                           # (Claude and Copilot on that device answer from the cloud)
                on, ck = first["where"], None
            elif k in local_providers:
                on, ck = "This device", None
            else:
                continue                               # an online model never uses the card
            if on == dev and same_card(ck):
                users.append(r["job"])
        if users:
            jobs = ", ".join(users)
            lines.append(f"Shared graphics card · {jobs} and Voice both use `{dev}`'s graphics card and may slow each other down.")          # Gemini's words (2026-12-04)
    return ({"title": "Where each job runs", "rows": rows} if rows else None), lines


ENGINE_NAMES = {"llamacpp": "Model engine (llama.cpp)"}          # the director's name for the llama.cpp engine, wherever it is listed
_LOGGED_NAMELESS: set = set()                                        # row keys already reported, so the log says each once per run


def _name_the_row(r: dict) -> None:
    """No row has an empty name: the first non-empty of its own name, then the last part of its key in plain words (an engine id gets its known name). A fallback is logged once per key."""
    if str(r.get("name") or "").strip():
        return
    key = str(r.get("key") or "")
    tail = key.rsplit("/", 1)[-1].rsplit(":", 1)[-1].strip()
    kind = key.partition(":")[0]
    fb = ENGINE_NAMES.get(tail) if kind == "engine" else None
    fb = fb or tail.replace("_", " ").replace("-", " ").strip() or "Unnamed"
    r["name"] = fb
    if key not in _LOGGED_NAMELESS:
        _LOGGED_NAMELESS.add(key)
        logging.getLogger("overview").warning("overview: row %s had no name, showing %s", key or "(no key)", fb)


def _what_it_is(r: dict) -> str:
    """The words for a row's empty 'What it does' cell, only when true: a program on a device is an Engine; a model or provider no job uses is not in use. Anything else stays empty."""
    kind = str(r.get("key") or "").partition(":")[0]
    if kind == "engine":
        return "Engine"
    if kind in ("local", "pc", "provider"):
        return "Not in use"
    return ""


def _mem_pct(used, total) -> Optional[int]:
    """How full the graphics memory is, whole percent, only from the two figures the page already measures."""
    if not total or used is None:
        return None
    return max(0, min(100, round(100 * used / total)))


def machine_figures(pc: dict) -> dict:
    """The Machines card's CPU, Memory and GPU temp cells (2026-12-04, design/mockup-overview-card-look.html, the last revision), only from what was measured:
    "cpu" "38%" and "cpuPct" (the whole processor, smoothed where it is read); "ram" "30 of 64 GB" and "ramPct" (system memory); "temp" "54 °C" (the hottest card) and "tempTip"
    (every card's, for the hover, when there are two or more). A figure that wasn't measured is None: the cell stays empty (an offline or updating device passes {})."""
    cpu = pc.get("cpuPct")
    cpu = max(0, min(100, round(cpu))) if isinstance(cpu, (int, float)) and not isinstance(cpu, bool) else None
    temps = [t for t in (pc.get("temps") or []) if isinstance(t, dict) and isinstance(t.get("c"), (int, float)) and not isinstance(t.get("c"), bool)]
    hot = max(temps, key=lambda t: t["c"]) if temps else None
    return {"cpu": f"{cpu}%" if cpu is not None else None, "cpuPct": cpu,
            "ram": _memory(pc.get("ramUsedMb"), pc.get("ramTotalMb")), "ramPct": _mem_pct(pc.get("ramUsedMb"), pc.get("ramTotalMb")),
            "temp": f"{round(hot['c'])} °C" if hot else None,
            "tempTip": " · ".join(f"{t.get('name') or 'Graphics card'}: {round(t['c'])} °C" for t in temps) if len(temps) > 1 else None}


def _memory(used, total) -> Optional[str]:
    if not total or used is None:
        return None
    return f"{used / 1024:.0f} of {total / 1024:.0f} GB"


def _local_off_line(svc: dict) -> str:
    """The local decision model is the player's first choice and it is not running."""
    fb = svc.get("fallback")
    return warn_line("Decision model off", f"Decisions are going to {fb or 'another AI'} for now. Press Start." if fb else "Decisions aren't being answered right now. Press Start.")


def _service_line(key: str, svc: dict) -> str:
    if key == "voice":
        if svc.get("fallback"):
            return warn_line("Backup covering voice", f"`{svc['fallback']}` is speaking until it comes back.")
        return warn_line("Voice not answering", "The voice service isn't answering right now.")
    fb = svc.get("fallback")
    return warn_line("Backup covering decisions", f"`{fb}` is answering decisions until it comes back.") if fb else warn_line("Decisions not answering", "Quick decisions aren't answering right now.")


def _hosted_line(p: dict, routes: list, decisions: Optional[dict], voice: Optional[dict]) -> str:
    """What an offline device was doing, from every kind of service it hosts: the routed AIs (with the backup that takes over), the voice service and the decision model. Empty when
    nothing uses it: the Machines table already says it is offline, and a sentence is never made up."""
    parts = []
    routed = meanwhile(routes, lambda a, pid=p["id"]: a.get("pc") == pid, " until it comes back", "")
    if routed:
        parts.append(routed)
    elif p.get("coveredBy") and p["models"]:
        parts.append(warn_line("Backup covering", f"`{p['coveredBy']}` is covering for it until it comes back."))
    if voice and voice.get("pc") == p["id"] and (voice.get("installed") or voice.get("state") == "unreachable"):
        parts.append(_service_line("voice", voice))
    if decisions and decisions.get("pc") == p["id"] and decisions.get("installed"):
        parts.append(_service_line("decisions", decisions))
    return join_lines(parts)


def _action(kind: str, url: str, body: dict, start: Optional[tuple] = None) -> dict:
    """The button on a row: the very call the owning tab makes (Local models, Voice, Quick decisions, Other devices), so there is one way to start or stop anything.
    A stop also carries `restart` (2026-10-05): the same stop, then the same start, called in that order. `start` is that (url, body)."""
    a = {"kind": kind, "label": "Start" if kind == "start" else "Shut down", "url": url, "body": body}
    if kind == "stop" and start:
        a["restart"] = {"label": "Restart", "calls": [{"url": url, "body": body}, {"url": start[0], "body": start[1]}]}
    return a


def _ago(figures: Optional[dict], match) -> Optional[float]:
    """Seconds since the newest reply in the hour from the matching rows, or None. 'Is SkyrimNet using it right now' for the Restart question."""
    if not figures:
        return None
    vals = [v["ago"] for k, v in figures["rows"].items() if match(k[0], k[1]) and v.get("ago") is not None]
    return min(vals) if vals else None


def _in_use(figures: Optional[dict], match) -> bool:
    ago = _ago(figures, match)
    return ago is not None and ago <= IN_USE_SECONDS

