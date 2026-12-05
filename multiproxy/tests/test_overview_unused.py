"""A service or model that nothing is using shows a grey dot (2026-12-01): its word stays, and it raises no warning line and no problem. A used one is coloured as before, and
when what is in use can't be told, so is everything."""
import overview
from tests.test_overview import base

GROK = {"id": "grok", "name": "Grok", "short": "Grok", "state": "warn", "status": "Installed, but not signed in", "cloud": True, "where": "Cloud"}
CLAUDE = {"id": "claude", "name": "Claude (Anthropic)", "short": "Claude", "state": "ok", "status": "Ready", "cloud": True, "where": "Cloud"}
MSI = {"id": "msi", "name": "MSI", "online": False, "gpu": None, "program": "llama.cpp", "kind": "courier", "models": [{"id": "qwen", "name": "Qwen3-8B", "state": "running", "program": "llamacpp"}],
       "engines": [{"id": "llamacpp", "name": "llama.cpp"}], "problem": None, "coveredBy": None, "usedMb": None, "totalMb": None}
DECIDER = {"state": "unreachable", "label": "Not ready", "pc": "msi", "installed": True, "fallback": "TypeSafe"}
USED = {"local:gemma", "provider:Claude"}
QWEN = "pc:msi/qwen"


def page(**kw):
    kw.setdefault("pcs", [MSI])
    kw.setdefault("providers", [CLAUDE, GROK])
    kw.setdefault("uses", {"local:gemma": ["Dialogue"]})
    kw.setdefault("routes", [])
    return base(**kw)


def model(d, key):
    return next(r for r in d["v2"]["models"] if r["key"] == key)


def device(d):
    return next(m for m in d["machines"] if m["name"] == "MSI")


def said(d):
    """Every warning the page carries about anything: the attention lines, the amber and red lines, and the notes under the machines."""
    return [a["name"] for a in d["attention"]] + [x["name"] for x in d["v2"]["lines"]] + [n for m in d["machines"] for n in m.get("notes") or []]


def test_an_unused_cloud_service_that_is_not_signed_in_is_grey_with_its_word_and_says_nothing():
    d = page(in_use_keys=USED)
    r = model(d, "provider:Grok")
    assert (r["level"], r["word"], r["problem"]) == ("off", "Installed, but not signed in", False)
    assert "Grok" not in said(d)
    grok = next(r for g in d["groups"] for r in g["rows"] if r["key"] == "provider:Grok")
    assert grok["level"] == "off", "still listed where it was, with the services, not moved to Not in use"


def test_an_unused_failing_service_raises_no_line_and_is_not_a_problem():
    record = {"since": 0, "jobs": {"jobsHandled": 3, "jobsFailed": 3, "jobsNeededBackup": 0, "dialogue": {"jobs": 0, "within": 0, "limitSeconds": 5, "typical": {"enough": False, "value": None}}},
              "chains": [], "entries": [{"id": "g", "kind": "text", "provider": "Grok", "model": "grok-4", "measures": {"attempts": {"value": 3}, "succeeded": {"value": 0}, "last_request": {"value": 100.0}}}]}
    used = model(page(record=record, in_use_keys=USED | {"provider:Grok"}), "provider:Grok")
    d = page(record=record, in_use_keys=USED)
    assert used["level"] == "bad" and used["problem"], "the same record on a used service is the rule as before"
    assert model(d, "provider:Grok")["level"] == "off" and not model(d, "provider:Grok")["problem"] and d["v2"]["lines"] == []


def test_an_unused_model_and_decision_model_on_an_offline_device_leave_everything_there_grey():
    d = page(decisions={**DECIDER, "fallback": None}, voice={"state": "unreachable", "label": "Not ready", "pc": "msi", "installed": True}, in_use_keys=USED)
    assert (device(d)["level"], device(d)["word"]) == ("off", "Offline") and not device(d).get("notes")
    for key in (QWEN, "engine:msi/llamacpp", "decisions", "voice"):
        r = model(d, key)
        assert r["level"] == "off" and r["word"] == "Offline" and not r["problem"], (key, r["word"])
    assert said(d) == []


def test_a_used_backup_that_is_down_is_amber_as_before():
    routes = [{"job": "Memories", "ais": [{"key": "provider:Claude", "pc": None, "name": "Claude"}, {"key": QWEN, "pc": "msi", "name": "qwen"}]}]
    kw = {"routes": routes, "uses": {"provider:Claude": ["Memories"], QWEN: ["Memories backup"]}}
    before, now = page(**kw), page(in_use_keys={"provider:Claude", QWEN}, **kw)
    for d in (before, now):
        assert (device(d)["level"], model(d, QWEN)["level"], model(d, "engine:msi/llamacpp")["level"]) == ("warn", "warn", "warn")
        assert "MSI" in [a["name"] for a in d["attention"]]


def test_a_used_one_with_nothing_covering_it_is_red():
    routes = [{"job": "Memories", "ais": [{"key": QWEN, "pc": "msi", "name": "qwen"}]}]
    d = page(routes=routes, uses={QWEN: ["Memories"]}, in_use_keys={QWEN})
    assert (device(d)["level"], model(d, QWEN)["level"], model(d, "engine:msi/llamacpp")["level"]) == ("bad", "bad", "bad")


def test_an_unused_voice_does_not_make_a_device_red_that_only_runs_something_covered():
    routes = [{"job": "Memories", "ais": [{"key": QWEN, "pc": "msi", "name": "qwen"}, {"key": "provider:Claude", "pc": None, "name": "Claude"}]}]
    d = page(routes=routes, voice={"state": "unreachable", "label": "Not ready", "pc": "msi", "installed": True}, in_use_keys={QWEN, "provider:Claude"})
    assert device(d)["level"] == "warn" and model(d, "voice")["level"] == "off"
    assert "voice" not in next(a for a in d["attention"] if a["name"] == "MSI")["line"].lower()


def test_when_it_cannot_be_told_everything_keeps_its_colour():
    kw = {"decisions": {**DECIDER, "fallback": None}}
    d = page(in_use_keys=None, **kw)
    assert model(d, "provider:Grok")["level"] == "warn" and model(d, "decisions")["level"] == "bad" and device(d)["level"] == "bad"


def test_what_a_device_runs_in_use():
    assert overview.pc_in_use("msi", None) and overview.pc_in_use("msi", {QWEN})
    assert not overview.pc_in_use("msi", {"decisions", "voice"}) and overview.pc_in_use("msi", {"decisions"}, "msi") and overview.pc_in_use("msi", {"voice"}, None, "msi")
    assert not overview.pc_in_use("msi", {"provider:Claude"}, "msi", "msi")


# ---- what is in use, from what the program routes with ----------------------------------------------------------------------------------------------
def program(pm, monkeypatch, block, table, order=("typesafe", "standin"), decisions_use=None, voice_use=None):
    pm._save_routing_block(block)
    monkeypatch.setattr(pm, "_skyrimnet_job_table", lambda: table)
    monkeypatch.setattr(pm, "_refresh_job_names", lambda force=False: None)
    monkeypatch.setattr(pm.decision_handles, "order", lambda sent, ts, nano: ["local"] if str(sent or "").startswith("local/") else (list(order) if order is not None else None))
    monkeypatch.setattr(pm, "_stand_in_first_ready", lambda: "deepseek")
    monkeypatch.setattr(pm, "_skyrimnet_decisions_use", lambda: {"use": decisions_use})
    monkeypatch.setattr(pm, "_skyrimnet_voice_use", lambda: {"use": voice_use})
    return pm._overview_in_use()


def test_the_program_counts_choices_backups_everything_else_and_the_decision_order(proxy_module, monkeypatch):
    table = {"dialogue": {"models": ["multiproxy/dialogue"], "providers": [None]}, "decisions": {"models": ["typesafe/jev"], "providers": ["multiproxy-decisions"]}}
    got = program(proxy_module, monkeypatch, {"routes": {"dialogue": {"ais": ["lmstudio/a", "msi/qwen"]}}, "everything_else": {"ais": ["ollama/e"]}}, table)
    assert {"provider:LM Studio", "provider:Ollama", "provider:TypeSafe", "provider:DeepSeek", "voice"} <= got
    assert "decisions" not in got, "the local decision model is not in the order, whatever SkyrimNet's provider is called"
    assert "provider:Grok" not in got and "provider:Claude" not in got


def test_the_local_decision_model_is_used_when_the_order_or_skyrimnets_name_reaches_it(proxy_module, monkeypatch):
    dialogue = {"models": ["ollama/x"], "providers": [None]}
    run = lambda sent, **kw: program(proxy_module, monkeypatch, {}, {"dialogue": dialogue, "decisions": {"models": [sent], "providers": [None]}}, **kw)
    assert "decisions" in run("typesafe/jev", order=("typesafe", "local", "standin")), "as a backup"
    only = run("local/decisions")
    assert "decisions" in only and "provider:TypeSafe" not in only and "provider:DeepSeek" not in only
    own = run("local/decisions", decisions_use="own", voice_use="own")
    assert "decisions" not in own and "voice" not in own


def test_the_usual_order_counts_only_while_it_is_in_force(proxy_module, monkeypatch):
    table = {"dialogue": {"models": ["multiproxy"], "providers": [None]}}
    assert "provider:Claude" in program(proxy_module, monkeypatch, {}, table, order=("typesafe",))
    assert "provider:Claude" not in program(proxy_module, monkeypatch, {"everything_else": {"ais": ["ollama/e"]}}, table, order=("typesafe",))


def test_with_skyrimnets_settings_unread_it_cannot_be_told(proxy_module, monkeypatch):
    assert program(proxy_module, monkeypatch, {"routes": {"dialogue": {"ais": ["ollama/a"]}}}, {}) is None


def test_the_other_devices_card_says_which_offline_device_is_unused(test_client, proxy_module):
    h = test_client.get("/").text
    assert "r.unused ? 'idle' : 'off'" in h
    assert test_client.get("/config/other-pcs").json()["servers"] == []
