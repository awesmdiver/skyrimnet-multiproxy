"""Quick Switch, Decisions row (2026-11-22): the local decision model's service is named by the device it really runs on (MSI), never the bare words "This device"; this PC shows its own
name. The Decisions tab's "Who answers decisions" row says the same ("Local model · MSI")."""
from types import SimpleNamespace

import pytest

import decision_ui
import multiproxy as proxy
import other_pcs


def _where(monkeypatch, loc):
    monkeypatch.setattr(proxy.decision_handles, "location", lambda: loc, raising=False)
    monkeypatch.setattr(proxy.remote_svc, "get", lambda where: None)          # no real device of this PC's own is called MSI or Laptop: the name is shown as given


def test_the_row_names_the_device_the_decision_model_runs_on(monkeypatch):
    _where(monkeypatch, "MSI")
    assert proxy._DecisionsPort._name("local") == "MSI"
    row = proxy._DecisionsPort()._row("local", "lev")
    assert row["service"] == "MSI" and row["model"] == "lev"


def test_it_follows_the_decision_model_when_it_moves_to_another_device(monkeypatch):
    port = proxy._DecisionsPort()
    _where(monkeypatch, "MSI")
    assert port._row("local", "lev")["service"] == "MSI"
    _where(monkeypatch, "Laptop")
    assert port._row("local", "lev")["service"] == "Laptop", "read fresh each time: no restart of the page"


def test_a_single_pc_shows_its_own_name_never_the_bare_words_this_device(monkeypatch):
    _where(monkeypatch, "this")
    name = proxy._DecisionsPort._name("local")
    assert name == other_pcs.short_hostname() + " (this PC)" and name != "This device"


def test_other_services_keep_their_names(monkeypatch):
    _where(monkeypatch, "MSI")
    assert proxy._DecisionsPort._name("typesafe") == "TypeSafe"


def test_the_service_list_offers_the_decision_model_by_its_device_name(test_client, monkeypatch):
    _where(monkeypatch, "MSI")
    monkeypatch.setattr(proxy._DecisionsPort, "_state", staticmethod(lambda i: "running"))          # the program runs there and has the models: not whatever this PC really has installed
    monkeypatch.setattr(proxy.decision_handles, "active", lambda: SimpleNamespace(installed=lambda k: True), raising=False)
    services = test_client.get("/config/task-choices/options", params={"task": "decisions"}).json()["services"]
    local = next(s for s in services if s["service"] == "local")
    assert local["shown"] == "MSI" and local["models"], "named by the device, still holding the decision models"
    assert services[0]["service"] == "local", "the device that runs it comes first"


def test_the_decisions_tab_row_says_decision_model_and_the_device():
    js = decision_ui.JS if hasattr(decision_ui, "JS") else decision_ui.DECISION_JS
    assert "name: 'Decision model', sub: '\u00b7 ' + dcWhere(loc)" in js
    assert "function dcWhere(k) { return k === 'this' ? (((dcSt && dcSt.thisPc) || {}).name || 'This PC') + ' (this PC)' : dcShowPc(k); }" in js
