"""The Models tab's data (2026-10-26, design/mockup-model-management.html): every downloaded model on each PC, where it is used, what state it is in.

Nothing here is measured or guessed: files and sizes, the running state, and the jobs the Routing settings name. multiproxy.py hands in what it already knows (the Local device
tab's list, the kept models, the decision and voice engines' own state, the paired PCs' last reports, `uses` from the Overview's route reader), so this is tested on its own.
A field a PC did not report is `None` (the page draws a dash).
"""
from pathlib import Path
from typing import Optional

STATUS_WORDS = {"inuse": "In use", "ready": "Ready", "running": "Running", "stopped": "Stopped", "kept": "On disk, not added", "keptfile": "Kept on this PC", "loading": "Loading…", "error": "Problem"}
NOTE_CACHED = "Kept so a reinstall does not download again"
NOTE_UNUSED = "Not used by anything"
READ_ONLY_NOTE = "Remote control unavailable · Models on this PC can't be started or stopped from here yet."          # Gemini's words (2026-12-04): a plain status, its lead-in in bold (models_ui.py)


def fmt_gb(n: Optional[int]) -> Optional[str]:
    if n is None:
        return None
    return f"{n / 1e9:.1f} GB" if n >= 1e8 else f"{n / 1e6:.0f} MB"


def job_names(tags: list) -> list:
    """The jobs behind a `uses` list: 'Memories backup' is the job 'Memories'. Each job once, in the order given."""
    out = []
    for t in tags or []:
        n = str(t)[:-7] if str(t).endswith(" backup") else str(t)
        if n not in out:
            out.append(n)
    return out


def _row(key: str, rid: str, name: str, kind: str, status: str, size: Optional[int], used_by: list, **extra) -> dict:
    return {"key": key, "id": rid, "name": name, "kind": kind, "status": status, "word": STATUS_WORDS.get(status, status), "sizeBytes": size, "sizeText": fmt_gb(size),
            "usedBy": list(used_by), **extra}


def this_pc_rows(installed: list, kept: list, uses: dict, decisions: list, voices: list) -> list:
    """Rows for this PC. `installed` is the Local device tab's own list (id, name, state, sizeBytes, custom, vision), `kept` the removed models whose files are still here,
    `decisions` / `voices`: every installed quick-decisions and voice model, {"id", "name", "sizeBytes", "state", "current"}. Only the current one has a job and can be
    started or shut down."""
    rows = []
    for m in installed:
        st = {"running": "running", "starting": "loading", "failed": "error"}.get(m.get("state"), "stopped")
        rows.append(_row("model:" + m["id"], m["id"], m["name"], "own" if m.get("custom") else "model", st, m.get("sizeBytes"), job_names(uses.get("local:" + m["id"]))))
    for k in kept:
        rows.append(_row("kept:" + k["id"], k["id"], k["name"], "kept", "kept", k.get("sizeBytes"), []))
    for kind, job, models in (("decision", "Quick decisions", decisions), ("voice", "Voice", voices)):
        for m in models:
            rows.append(_row(f"{kind}:{m['id']}", m["id"], m["name"], kind, m["state"], m.get("sizeBytes"), [job] if m["current"] else [], canRun=m["current"]))
    return rows


def _inside(exe: str, folder: Path) -> bool:
    try:
        return folder in Path(exe).resolve().parents
    except OSError:
        return False


def runner_rows(builds: list, chat_models: list, quick_decisions: bool, running: list) -> list:
    """The llama.cpp runner builds on this PC (`LocalModels.engine_builds()`), one row each.
    `running`: the engine processes MultiProxy has alive right now, as {"exe": program path, "chat": a chat model's name or None, "decisions": bool}. A build is "In use" only
    while one of them was started from its folder. `chat_models` (names) and `quick_decisions` (the decision model is installed) are who needs the current build; they can't be
    deleted from here. An older build left after an update is needed only by what still runs from it, otherwise "Kept on this PC"; it can be deleted while nothing runs from it."""
    rows = []
    for b in builds:
        folder = Path(b.get("path") or b["dir"]).resolve()
        here = [p for p in running if _inside(p["exe"], folder)]
        if b["current"]:
            chat, decisions = list(chat_models), bool(quick_decisions)
        else:
            chat, decisions = [p["chat"] for p in here if p.get("chat")], any(p.get("decisions") for p in here)
        status = "inuse" if here else ("ready" if b["current"] else "keptfile")
        rows.append(_row("runner:" + b["dir"], b["dir"], f"Model engine (llama.cpp {b['build']})", "llama-runner", status, b["bytes"], chat + (["Quick decisions"] if decisions else []),
                         dirName=b["dir"], canDelete=not b["current"] and not here, chatModels=len(chat), quickDecisions=decisions))
    return rows


def _block(report: dict, key: str) -> dict:
    b = report.get(key)
    return b if isinstance(b, dict) else {}


def _installed_on(block: dict) -> list:
    """The models a device's voice or decisions block says are installed (an older Courier names only the one it has)."""
    listed = block.get("installedModels")
    if isinstance(listed, list):
        return [k for k in listed if isinstance(k, str)]
    return [str(block.get("model"))] if block.get("installed") and block.get("model") else []


def _voice_size_there(vm, block: dict, current: bool) -> Optional[int]:
    """The size of a voice installed on another device, from the pinned files, or None when the report does not say which file it has: a voice with several quality
    sizes names its size only for the one it is set to, and the second Breeze engine runs other files."""
    if vm is None or (current and block.get("engine") == "breeze-cpp") or (not current and vm.takes):
        return None
    if current:
        vm = vm.with_take(block.get("take"))
    return vm.file.size + sum(f.size for f in vm.extra_files())


def _state_there(state, online: Optional[bool], ready: tuple) -> str:
    if online is False:
        return "stopped"
    return "running" if state in ready else ("loading" if state in ("starting", "getting_ready") else "stopped")


def device_engine_rows(rid: str, online: Optional[bool], report: dict, voices: dict, decisions: dict, voice_used: bool, decision_used: bool) -> list:
    """The voice and decision models of one paired PC, from the `voice` and `decisions` blocks of its report. `voices` / `decisions`: this MultiProxy's own catalogs (names
    and sizes). `voice_used`: that PC is the primary voice or a backup; `decision_used`: quick decisions run there. Only the model a PC is set to can be started or shut
    down (what the Voice and Decisions tabs do), and nothing is removed from here. Kept downloads are listed only when the report lists the files."""
    rows = []
    voice, decision = _block(report, "voice"), _block(report, "decisions")
    have_voice, have_decision = _installed_on(voice), _installed_on(decision)
    can = online is not False
    for key in have_voice:
        vm, current = voices.get(key), key == voice.get("model")
        size = _voice_size_there(vm, voice, current)
        name = vm.name if vm else str((voice.get("modelName") if current else None) or key)
        rows.append(_row(f"remote:{rid}:voice:{key}", key, name, "voice", _state_there(voice.get("state"), online, ("ready", "too_slow")) if current else "stopped", size,
                         ["Voice"] if current and voice_used else [], canRun=current and can))
    picked = decision.get("runningModel") or decision.get("model")
    for key in have_decision:
        spec, current = decisions.get(key), key == picked
        rows.append(_row(f"remote:{rid}:decision:{key}", key, spec.label if spec else key, "decision", _state_there(decision.get("state"), online, ("ready",)) if current else "stopped",
                         spec.total_bytes() if spec else None, ["Quick decisions"] if current and decision_used else [], canRun=current and can))
    files = {}
    for block in (voice, decision):
        for f in _block(block, "downloads").get("files") or []:
            if isinstance(f, dict) and isinstance(f.get("name"), str) and isinstance(f.get("size"), int):
                files[f["name"]] = f["size"]
    if files:
        kept = download_rows(files, [{"key": k, "name": s.label, "names": [f.name for f in s.files()], "installed": k in have_decision} for k, s in decisions.items()],
                             [{"key": k, "name": v.name, "names": [f.name for f in v.model_files() + v.design_files()] + ([v.companion.name] if v.companion else []),
                               "papers": v.paper_names(), "installed": k in have_voice} for k, v in voices.items()], [])
        rows += [{**r, "key": f"remote:{rid}:{r['key']}"} for r in kept if r["kind"] == "kept-dl"]
    return rows


def remote_table(rid: str, name: str, online: Optional[bool], report: Optional[dict], uses: dict, voices: Optional[dict] = None, decisions: Optional[dict] = None,
                 voice_used: bool = False, decision_used: bool = False) -> dict:
    """One paired PC's table, from the last report its Courier sent. Start and Stop are offered only for a program whose report says it can load and unload; there is no
    Remove here (the Other devices tab has it) and no copy to another PC. `unknown`: no report yet, so the page must not say the PC has no models."""
    out = {"id": rid, "name": name, "this": False, "online": online, "rows": [], "folder": None, "usedBytes": None, "freeBytes": None, "drive": None, "readOnly": False, "note": "",
           "unknown": report is None}
    if report is None:
        out["readOnly"] = True
        out["note"] = READ_ONLY_NOTE if online else ""
        return out
    can_any = False
    for p in report.get("programs") or []:
        caps = p.get("capabilities") or {}
        can = bool(caps.get("load") and caps.get("unload"))
        for m in p.get("models") or []:
            loaded = bool(m.get("loaded"))
            st = "running" if loaded else ("loading" if m.get("state") == "loading" else ("error" if m.get("state") == "error" else "stopped"))
            size = m.get("size_bytes") if isinstance(m.get("size_bytes"), int) else None
            can_any = can_any or can
            out["rows"].append(_row(f"remote:{rid}:{p.get('id')}:{m['id']}", m["id"], m.get("name") or m["id"], "own" if m.get("custom") else "remote", st, size,
                                    job_names(uses.get(f"pc:{rid}/{m['id']}")), program=p.get("id"), canRun=can))
    chat = bool(out["rows"])
    extra = device_engine_rows(rid, online, report, voices or {}, decisions or {}, voice_used, decision_used)
    out["rows"] += extra
    out["readOnly"] = not (can_any or any("canRun" in r for r in extra))          # (a voice or decision model there can be started: the note would be wrong)
    out["note"] = READ_ONLY_NOTE if out["readOnly"] and chat else ""
    settings, disk = report.get("settings") or {}, report.get("disk") or {}
    out["folder"] = settings.get("models_folder")
    out["usedBytes"] = sum(r["sizeBytes"] for r in out["rows"] if r["sizeBytes"]) or None
    if isinstance(disk.get("free_gb"), (int, float)):
        out["freeBytes"] = int(disk["free_gb"] * 1024 ** 3)
    path = str(disk.get("path") or settings.get("models_folder") or "")
    out["drive"] = path[:2] if len(path) > 1 and path[1] == ":" else (path or None)
    return out


def this_table(name: str, rows: list, folder: Optional[str], free_bytes: Optional[int], drive: Optional[str], files: Optional[dict] = None) -> dict:
    return {"files": files,"id": "this", "name": name, "this": True, "online": True, "rows": rows, "folder": folder, "drive": drive, "freeBytes": free_bytes, "readOnly": False, "note": "",
            "usedBytes": sum(r["sizeBytes"] for r in rows if r["sizeBytes"]) or None}


def download_rows(files: dict, decisions: list, voices: list, runners: list, cached: tuple = ()) -> list:
    """Rows for what sits in the kept downloads store (`files` = {file name: bytes}) that is not an installed model's own row, so nothing kept is hidden.
    `decisions` / `voices`: [{key, name, names (its files), installed}], `runners`: [{key, name, names, inUse}]. A voice's `names` are its model files (every way it can
    run) and the model that comes with it; its `papers` (license and notice texts) stay while the voice is installed or its model files are kept, and are unused after.
    `cached`: file names MultiProxy would use again that have no model of their own here (speech to text, the second Breeze engine, engine files for another device).
    - a decision or voice model that is not installed but whose files are kept: a "kept download" row (On this PC, Add + Delete); a file an installed voice model also uses
      (the shared words-from-speech model) is left out of the other model's row and never offered for deletion there;
    - a file two voices share, neither installed: in the row of the one voice that is kept, or a row of its own (with the engine files) when both or neither are;
    - a runner build: a row of its own ("In use" while the voice engine is installed from it);
    - any other file in the store (a build left over from an old version): an orphan row named by its file name."""
    rows, claimed = [], set()
    held = {n for v in voices if v["installed"] for n in v["names"] + v.get("papers", [])}
    for d in decisions:
        claimed |= set(d["names"])
        names = [n for n in d["names"] if n in files]
        if names and not d["installed"]:
            rows.append(_row("dl:decision:" + d["key"], "decision:" + d["key"], d["name"], "kept-dl", "kept", sum(files[n] for n in names), [], names=names, what="decision", modelKey=d["key"]))
    every = [n for v in voices for n in set(v["names"])]
    shared = {n for n in every if every.count(n) > 1}
    for v in voices:
        claimed |= set(v["names"])
    kept = [v for v in voices if not v["installed"] and any(n in files and n not in shared for n in v["names"])]          # (the shared file alone is not a kept voice)
    alone = [n for n in sorted(shared) if n in files and n not in held and sum(n in v["names"] for v in kept) != 1]
    for v in voices:
        if v["installed"] or v in kept:
            claimed |= set(v.get("papers", []))
    for v in kept:
        names = [n for n in dict.fromkeys(v["names"] + v.get("papers", [])) if n in files and n not in held and n not in alone]
        rows.append(_row("dl:voice:" + v["key"], "voice:" + v["key"], v["name"], "kept-dl", "kept", sum(files[n] for n in names), [], names=names, what="voice", modelKey=v["key"]))
    for n in alone:          # no single kept voice to count it under: a row of its own, so it is counted once and deleting one voice leaves it
        rows.append(_row("dl:shared:" + n, "shared:" + n, n, "runner", "keptfile", files[n], [], names=[n], note=NOTE_CACHED))
    for r in runners:
        claimed |= set(r["names"])
        names = [n for n in r["names"] if n in files]
        if names:
            rows.append(_row("dl:runner:" + r["key"], "runner:" + r["key"], r["name"], "runner", "inuse" if r["inUse"] else "keptfile", sum(files[n] for n in names),
                             ["Voice"] if r["inUse"] else [], names=names, note=NOTE_CACHED))
    for n in sorted(set(cached)):
        if n in files and n not in claimed:
            claimed.add(n)
            rows.append(_row("dl:cached:" + n, "cached:" + n, n, "runner", "keptfile", files[n], [], names=[n], note=NOTE_CACHED))
    for n in sorted(files):
        if n not in claimed:
            rows.append(_row("dl:orphan:" + n, "orphan:" + n, n, "orphan", "keptfile", files[n], [], names=[n], note=NOTE_UNUSED))
    return rows


def split_downloads(rows: list, folder: Optional[str]) -> tuple:
    """(model rows, the "Engine and download files" section). Engine builds and files nothing claims leave the models list; kept models (Add + Delete) stay in it.
    `unusedNames` is only the orphan files: what "Delete all unused" may delete."""
    files = [r for r in rows if r["kind"] in ("runner", "orphan")]
    models = [r for r in rows if r["kind"] not in ("runner", "orphan")]
    total = sum(r["sizeBytes"] or 0 for r in files)
    unused = [r for r in files if r["kind"] == "orphan"]
    section = {"rows": files, "totalBytes": total, "totalText": fmt_gb(total), "folder": folder,
               "unusedNames": [n for r in unused for n in r["names"]], "unusedBytes": sum(r["sizeBytes"] or 0 for r in unused), "unusedText": fmt_gb(sum(r["sizeBytes"] or 0 for r in unused))}
    return models, section
