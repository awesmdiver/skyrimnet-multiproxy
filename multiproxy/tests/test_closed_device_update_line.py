"""A closed device on Other devices says when something on it needs an update, and the Overview says the engine one too (2026-11-04). Fake data only."""
import json
import re

import pytest

from tests.test_other_pcs_screen import NODE, draw, prog, report, server, text
from tests.test_update_courier_overview import devs, machine, page, words

pytestmark = pytest.mark.skipif(NODE is None, reason="Node isn't installed")

OFFER = {"available": True, "build": "b11946", "how": "button"}


def dev(courier_build=8, can=True, engine=None, pkg=8, touched=True):
    """The JS that sets the world: the Courier update picture, the engine answer for S3 (already asked: nothing is fetched), and whether the person has touched a card."""
    info = {"package": {"ok": True, "build": pkg}, "devices": {"S3": {"build": courier_build, "canUpdate": can, "online": True, "job": None}}, "eligible": [], "allRunning": False}
    eng = {"installed": True, "at": "b11890", "kind": "cuda-12.8", "build": "b11890", "update": engine or {"available": False}, "options": []}
    return f"ucInfo = {json.dumps(info)}; opEng.S3 = {json.dumps(eng)}; opTouched = {'true' if touched else 'false'};"


def header(body):
    return body.split('class="op-head')[1].split('Remove</button></div>')[0] + 'Remove</button>'          # (the head holds a layers pill with its own tooltip divs now: it ends at its Remove button)


def card():
    return [server("S3", report([prog("llamacpp", "llama.cpp", "b11890", state="ready", installed=True, available=[])]), program="llama.cpp")]


def test_a_closed_card_with_an_older_engine_says_so_in_its_header():
    h = header(draw(card(), extra=dev(engine=OFFER))["body"])
    assert "Engine update available" in text(h) and "Courier update available" not in h and "op-upd" in h


def test_an_older_courier_an_older_one_with_an_engine_too_and_a_courier_too_old_to_update_from_here():
    assert "Courier update available" in text(header(draw(card(), extra=dev(courier_build=7))["body"]))
    both = text(header(draw(card(), extra=dev(courier_build=7, engine=OFFER))["body"]))
    assert "Courier and engine updates" in both
    old = text(header(draw(card(), extra=dev(courier_build=4, can=False, engine=OFFER))["body"]))
    assert "Courier needs manual update" in old and "engine updates" not in old and "Engine update" not in old


def test_nothing_is_said_when_nothing_is_behind_or_the_engine_has_not_answered_yet():
    assert "op-upd" not in draw(card(), extra=dev())["body"]
    pending = dev().replace("opEng.S3 = ", "opEng.S3 = ") + "opEng.S3.loading = true;"
    assert "op-upd" not in draw(card(), extra=pending)["body"]
    failed = dev() + "opEng.S3 = { installed: true, at: 'b11890', failed: true };"
    assert "op-upd" not in draw(card(), extra=failed)["body"]


def test_the_line_is_not_a_button_and_clicking_it_opens_the_card_at_the_engine_row():
    got = draw(card(), extra=dev(engine=OFFER))      # (touched: it stays closed on its own)
    h = header(got["body"])
    assert h.count("<button") == 1 and "Remove" in h.split("<button")[1] and "opOpenAt('S3')" in h and "Update engine" not in got["body"], "only the header's own Remove button; no Update buttons"
    opened = draw(card(), extra=dev(engine=OFFER) + "opOpenAt('S3');")["body"]
    assert 'id="opEngRow_S3"' in opened and "Update engine" in text(opened)


def test_the_card_opens_by_itself_once_unless_the_person_has_touched_a_card_and_stays_closed_after_they_close_it():
    auto = draw(card(), extra=dev(engine=OFFER, touched=False))["body"]
    assert 'id="opEngRow_S3"' in auto and "Newer engine b11946 is available." in text(auto)
    kept_closed = draw(card(), extra=dev(engine=OFFER, touched=True))["body"]
    assert 'id="opEngRow_S3"' not in kept_closed
    closed_by_person = draw(card(), extra=dev(engine=OFFER, touched=False) + "opTogglePc('S3'); opTogglePc('S3');")["body"]      # opened by itself, closed by the person
    assert 'id="opEngRow_S3"' not in closed_by_person and "Engine update available" in text(closed_by_person)


def test_the_engine_is_asked_once_per_build_without_opening_the_card_and_never_for_an_offline_device():
    asked = draw(card(), extra="global.fetch = async (u) => { (global.asked = global.asked || []).push(u); return { ok: true, json: async () => ({ update: { available: false } }) }; };"
                 "ucInfo = { package: { ok: true, build: 8 }, devices: {}, eligible: [], allRunning: false }; opTouched = true;")
    assert asked["body"]
    off = [server("S3", report([prog("llamacpp", "llama.cpp", "b11890")]), program="llama.cpp", online=False)]
    out = draw(off, extra="global.fetch = async (u) => { throw new Error('never asked: ' + u); }; ucInfo = { package: { ok: true, build: 8 }, devices: {}, eligible: [], allRunning: false };")
    assert "op-upd" not in out["body"]


def test_the_overview_says_the_engine_one_beside_the_device():
    m = machine("MSI", "MSI")
    m["engineAt"] = "b11890"
    seed = "opEng.MSI = { installed: true, at: 'b11890', build: 'b11890', update: { available: true, build: 'b11946', how: 'button' } };"
    h = page([m], devs(MSI=8), [], extra=seed)["html"]
    assert "1 update ▾" in words(h) and "Update Courier" not in h          # (the row counts them; its pop-up lists them)
    both = page([m], devs(MSI=7), ["MSI"], extra=seed)["html"]
    assert "2 updates ▾" in words(both)
    plain = machine("MSI", "MSI")
    plain["engineAt"] = "b11890"
    none = page([plain], devs(MSI=8), [], extra="opEng.MSI = { installed: true, at: 'b11890', build: 'b11890', update: { available: false } };")["html"]
    assert "update ▾" not in words(none) and "updates ▾" not in words(none)


def test_the_overview_data_names_the_engine_build_of_an_online_courier():
    import overview
    import other_pcs
    rep = {"programs": [{"id": "llamacpp", "installed": True, "version": "b11890", "models": []}]}
    assert other_pcs.engine_version_of(rep) == "b11890" and other_pcs.engine_version_of({"programs": []}) is None
    from tests.test_overview import base
    pc = {"id": "MSI", "online": True, "gpu": None, "program": "x", "models": [], "engines": [], "problem": None, "coveredBy": None, "usedMb": None, "totalMb": None, "engineAt": "b11890"}
    d = base(pcs=[pc])
    assert next(m for m in d["machines"] if m.get("id") == "MSI")["engineAt"] == "b11890"
    pc_off = {**pc, "online": False}
    assert next(m for m in base(pcs=[pc_off])["machines"] if m.get("id") == "MSI")["engineAt"] is None
