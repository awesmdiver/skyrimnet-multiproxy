"""Overview shows the voice (and the decision model) on every device where it is running, not only on its first place (2026-12-08): a row each with Shut down, and a line in that
device's Running here list. A backup says Backup N as Routing numbers it; one nothing sends work to is grey."""
from types import SimpleNamespace

import overview
from tests.test_overview import base

LAPTOP = {"id": "laptop", "name": "Laptop", "online": True, "gpu": None, "program": None, "kind": "courier", "models": [], "engines": [], "problem": None, "coveredBy": None,
          "usedMb": None, "totalMb": None}


def spare(pc="", backup=None, state="ready"):
    return {"pc": pc, "state": state, "label": "Ready", "model": "higgs", "take": "", "backup": backup}


def voice(*also, **kw):
    return {"state": "ready", "label": "Ready", "pc": "laptop", "installed": True, "model": "higgs", "also": list(also), **kw}


def page(**kw):
    kw.setdefault("pcs", [LAPTOP])
    return base(**kw)


def rows(d, service="voice"):
    return {r["key"]: r for r in d["v2"]["models"] if r["key"].partition(":")[0] == service and r["listed"]}


def here(d, name="This device"):
    return [(t["name"], t["running"], t["level"]) for t in next(m for m in d["machines"] if m["name"] == name)["things"] if t["id"] in ("voice", "decisions")]


def test_a_backup_voice_running_here_has_its_own_row_and_counts_on_this_device():
    d = page(voice=voice(spare(backup=1)))
    got = rows(d)
    assert (got["voice"]["location"], got["voice"]["purpose"]) == ("Laptop", "Voices")
    b = got["voice:this"]
    assert (b["location"], b["purpose"], b["level"], b["word"], b["kind"]) == ("This device", "Backup 1", "ok", "Ready", "Voice")
    assert b["action"]["label"] == "Shut down" and b["action"]["url"] == "/config/voice/stop" and not b["problem"]
    assert here(d) == [("Voice", True, "ok")] and here(d, "Laptop") == [("Voice", True, "ok")]
    assert d["attention"] == []


def test_a_voice_nothing_sends_work_to_is_grey_listed_and_can_be_shut_down():
    d = page(voice=voice(spare()))
    r = rows(d)["voice:this"]
    assert (r["level"], r["purpose"]) == ("off", "Not in use") and r["action"]["url"] == "/config/voice/stop"
    assert here(d) == [("Voice", True, "off")]
    other = page(voice=voice(spare("laptop"), pc=""))
    assert rows(other)["voice:laptop"]["action"] == {**rows(other)["voice:laptop"]["action"], "url": "/config/voice/pc/stop", "body": {"id": "laptop"}}


def test_when_skyrimnet_speaks_by_itself_every_running_voice_is_still_listed_grey():
    d = page(voice=voice(spare(backup=1)), in_use_keys={"provider:Claude"}, skyrimnet_voice={"use": "own", "engine": "xtts"})
    got = rows(d)
    assert set(got) == {"voice", "voice:this"} and {r["level"] for r in got.values()} == {"off"}


def test_a_stopped_configured_backup_voice_stays_listed_with_start():
    d = page(voice=voice(spare(backup=1, state="stopped")))
    r = rows(d)["voice:this"]
    assert (r["word"], r["purpose"], r["level"], r["action"]["label"], r["action"]["url"]) == ("Stopped", "Backup 1", "off", "Start", "/config/voice/start")
    assert here(d) == [("Voice", False, "off")]


def test_a_stopped_voice_that_is_not_configured_is_hidden():
    assert "voice:this" not in rows(page(voice=voice(spare(state="stopped"))))


def _chat_page(models, routes):
    pc = {"id": "laptop", "name": "Laptop", "online": True, "gpu": None, "program": "LM Studio", "kind": "courier", "engines": [], "problem": None, "coveredBy": None,
          "usedMb": None, "totalMb": None, "models": models}
    return base(pcs=[pc], routes=routes)


def _chat_rows(d):
    return {r["name"]: r for r in d["v2"]["models"] if r["key"].startswith("pc:")}


def test_a_running_chat_model_is_listed_even_when_no_task_uses_it_and_a_stopped_one_is_not():
    d = _chat_page([{"id": "qwen", "name": "Qwen3-8B", "state": "running", "program": "lmstudio"}, {"id": "llama", "name": "Llama", "state": "available", "program": "lmstudio"}], [])
    got = _chat_rows(d)
    assert got["Qwen3-8B"]["listed"] and got["Qwen3-8B"]["purpose"] == "Not in use"
    assert not got.get("Llama", {"listed": False})["listed"]


def _subscription_models():
    return [{"id": f"{who}-{n}", "name": f"{who.title()} {n}", "state": "running", "program": who} for who in ("claude", "copilot") for n in (1, 2)]


def test_a_programs_models_are_listed_only_when_in_use_and_never_counted_as_loaded():
    loaded = {"id": "qwen", "name": "Qwen3-8B", "state": "running", "program": "lmstudio"}
    d = _chat_page(_subscription_models() + [loaded], [])
    assert [n for n, r in _chat_rows(d).items() if r["listed"]] == ["Qwen3-8B"]
    running = [t["name"] for t in next(m for m in d["machines"] if m["name"] == "Laptop")["things"] if t["running"]]
    assert running == ["1 model"]
    only = _chat_page(_subscription_models(), [])
    assert [t["name"] for t in next(m for m in only["machines"] if m["name"] == "Laptop")["things"] if t["id"] == "models"] == []
    used = page(pcs=[{**LAPTOP, "models": _subscription_models()}], plan=[{"task": "Dialogue", "how": "order", "ais": [{"key": "pc:laptop/claude-2", "name": "Claude 2"}]}])
    assert [n for n, r in _chat_rows(used).items() if r["listed"]] == ["Claude 2"]


def test_a_server_added_by_address_only_lists_names_so_an_unused_one_is_not_listed():
    pc = {**LAPTOP, "kind": "openai", "program": "LM Studio", "models": [{"id": "a", "name": "A", "state": "running", "program": None}]}
    assert not any(r["listed"] for r in _chat_rows(page(pcs=[pc])).values())


def test_a_covering_backup_leaves_the_amber_on_the_first_place():
    d = page(voice=voice(spare(backup=1), state="stopped", label="Stopped", backups=True, fallback="Higgs on this device"))
    got = rows(d)
    assert got["voice"]["level"] == "warn" and got["voice:this"]["level"] == "ok"


def test_the_cloud_voice_counts_on_no_device_and_the_one_running_here_is_listed():
    d = page(voice=voice(spare(backup=1), pc="", model="inworld", cloud=True))
    got = rows(d)
    assert got["voice"]["location"] == "Inworld (cloud)" and got["voice"]["action"] is None
    assert got["voice:this"]["action"]["url"] == "/config/voice/stop" and here(d) == [("Voice", True, "ok")]


def test_a_decision_model_running_on_a_second_device_is_listed_too():
    decisions = {"state": "ready", "label": "Ready", "pc": "", "installed": True, "also": [spare("laptop")]}
    d = page(decisions=decisions)
    r = rows(d, "decisions")["decisions:laptop"]
    assert (r["level"], r["purpose"], r["location"]) == ("off", "Not in use", "Laptop") and r["action"]["body"] == {"pc": "laptop"}
    assert here(d, "Laptop") == [("Decision model", True, "off")]


def test_where_else_it_runs_comes_from_this_engine_and_each_couriers_report(monkeypatch):
    import multiproxy
    report = lambda state: {"voice": {"state": state, "model": "higgs"}}
    pcs = [SimpleNamespace(id="laptop", kind="courier", online=True, report=report("ready")), SimpleNamespace(id="old", kind="courier", online=False, report=report("ready")),
           SimpleNamespace(id="desk", kind="courier", online=True, report=report("stopped"))]
    monkeypatch.setattr(multiproxy.remote_svc, "all", lambda: pcs)
    local = SimpleNamespace(status=lambda: {"state": "ready", "model": "higgs"})
    got = multiproxy._overview_also_running(local, "voice", "laptop", ("inworld", "this"))
    assert [(a["pc"], a["backup"]) for a in got] == [("", 2)]
    assert [a["pc"] for a in multiproxy._overview_also_running(local, "voice", "this")] == ["laptop"]
