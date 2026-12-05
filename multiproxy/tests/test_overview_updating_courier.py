"""Overview: the table keeps its shape while a device restarts for a Courier update (2026-11-24)."""
import courier_update_sender as cus
import other_pcs
import overview
from tests.test_overview import base
from tests.test_overview_every_device import _report


def _pc(online=True, updating=False):
    rep = _report()
    rep["claude"]["models"] = [{"id": f"claude-m{i}", "name": f"Claude M{i}"} for i in range(15)]          # the director's laptop reports 15 Claude models
    return {"id": "MSI", "name": "MSI", "online": online, "gpu": "RTX 4060", "program": other_pcs.courier_program_label(rep), "kind": "courier", "models": other_pcs.models_from_report(rep),
            "engines": other_pcs.engines_of(rep), "problem": None, "coveredBy": None, "usedMb": None, "totalMb": None, "updating": updating}


def _d(**pc):
    return base(pcs=[_pc(**pc)], uses={}, routes=[], tracking=False, figures=None)


def _msi(d):
    return [m for m in d["v2"]["models"] if m["location"] == "MSI"]


def _short_list(d):
    return [m["key"] for m in d["v2"]["models"] if m["tier"] in ("active", "setup")]


def test_a_device_that_goes_offline_keeps_the_same_short_list_and_the_same_row_order():
    on, off = _d(online=True), _d(online=False)
    assert [m["key"] for m in off["v2"]["models"]] == [m["key"] for m in on["v2"]["models"]], "same rows, same order"
    assert _short_list(off) == _short_list(on), "none of the 15 unused models climbs into the short list"
    unused = [m for m in _msi(off) if m["key"].startswith("pc:MSI/claude-m")]
    assert len(unused) == 15 and all(m["level"] == "off" and m["word"] == "Offline" and m["tier"] == "all" for m in unused)


def test_a_routed_model_on_an_offline_device_is_still_a_problem_as_before():
    d = base(pcs=[_pc(online=False)], uses={"pc:MSI/gemma3": ["Dialogue"]}, routes=[{"job": "Dialogue", "ais": [{"key": "pc:MSI/gemma3", "pc": "MSI", "name": "gemma3"}]}], tracking=False, figures=None)
    row = next(m for m in d["v2"]["models"] if m["key"] == "pc:MSI/gemma3")
    assert row["level"] in ("warn", "bad") and row["word"] == "Offline"


def test_a_device_in_its_update_window_says_updating_courier_in_grey_and_needs_no_look():
    d = _d(online=False, updating=True)
    m = next(x for x in d["machines"] if x["name"] == "MSI")
    assert m["word"] == "Updating Courier" and m["level"] == "off" and m["updating"] is True
    assert m["runs"], "the last known list stays instead of becoming a dash"
    assert not [a for a in d["attention"] if a["name"] == "MSI"] and not d["attention"], "nothing needs a look while it restarts"
    rows = _msi(d)
    assert rows and all(r["level"] == "off" and r["word"] == "Updating Courier" for r in rows if r["key"].startswith(("pc:MSI", "engine:MSI")))
    assert [r["key"] for r in d["v2"]["models"]] == [r["key"] for r in _d(online=True)["v2"]["models"]], "the same rows and order as when it was online"


def test_an_online_device_is_unchanged_and_an_offline_one_outside_the_window_is_plain_offline():
    on = _d(online=True)
    assert next(m for m in on["machines"] if m["name"] == "MSI")["word"] == "Online" and "updating" not in next(m for m in on["machines"] if m["name"] == "MSI")
    off = _d(online=False)
    m = next(x for x in off["machines"] if x["name"] == "MSI")
    assert m["word"] == "Offline" and m["level"] in ("warn", "bad") and "updating" not in m
    assert any(a["name"] == "MSI" for a in off["attention"]), "plain Offline still says so"


def test_the_update_window_opens_when_the_update_is_applied_and_ends_after_the_timeout():
    s = cus.UpdateSender.__new__(cus.UpdateSender)
    j = cus.UpdateJob("MSI", "MSI", 26, 27)
    s.jobs = {"MSI": j}
    j.state, j.installing_at = "sending", 0.0
    assert s.updating_ids(1000.0) == set(), "still sending: the device is online, nothing to say yet"
    j.state, j.installing_at = "installing", 1000.0
    assert s.updating_ids(1000.0 + cus.UPDATING_WINDOW_SECONDS - 1) == {"MSI"}
    assert s.updating_ids(1000.0 + cus.UPDATING_WINDOW_SECONDS + 1) == set(), "back to the normal Offline after the timeout"
    j.state = "done"
    assert s.updating_ids(1001.0) == set(), "answered again: normal"
    assert cus.UPDATING_WINDOW_SECONDS == 180.0
