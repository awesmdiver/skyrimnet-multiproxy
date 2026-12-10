"""The Other devices tab's "download once" screens (2026-10-01): copy a model from this device instead of downloading it again on the other device.

Since 2026-10-26 the table is the Local device tab's own (one row per model, two button slots): Copy (from this device, faster) sits beside Download.
Run the tab's own script under Node with a stand-in page and real-shaped state, then read what it drew (same harness as the other screens).
"""
import json
import shutil

import pytest

from tests import test_other_pcs_screen as scr
from tests.test_other_pcs_screen import model, prog, run, state, text, trow_of

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="Node isn't installed")

AVAILABLE = [{"id": "gemma-4-12b", "name": "Gemma 4 12B", "size_bytes": 7_556_498_240, "fit": "fits", "vision": True, "installed": False},
             {"id": "gemma-4-31b", "name": "Gemma 4 31B", "size_bytes": 19_887_789_888, "fit": "too_big", "vision": True, "installed": False}]
GAMING = [{"id": "gemma-4-12b", "name": "Gemma 4 12B", "size_bytes": 7_556_498_240, "vision": True, "custom": False},
          {"id": "my-own", "name": "My Own", "size_bytes": 4_000_000_000, "vision": False, "custom": True}]


def llama(receive=True, models=(), downloads=(), available=AVAILABLE):
    p = prog("llamacpp", "llama.cpp", "b1", state="ready", models=list(models), downloads=list(downloads), available=list(available))
    if receive:
        p["capabilities"]["receive"] = True
    return p


def page(p, gaming=GAMING, sends=(), extra="", find=False, folder_chosen=True):
    rep = scr.report([p])
    rep["settings"]["models_folder_chosen"] = folder_chosen
    srv = scr.server("S2", rep)
    srv["sends"] = list(sends)
    st = state([srv])
    st["gamingModels"] = list(gaming)
    return run("opState = " + json.dumps(st) + "; opPcOpen['S2'] = true; opLmOpen['S2'] = true; " + extra)


def test_a_model_this_pc_already_has_offers_copy_as_the_first_button_and_download_beside_it():
    h = page(llama())["body"]
    row = trow_of(h, "Gemma 4 12B")
    assert "lmDo('S2', 'send', 'gemma-4-12b')" in row and 'title="Copy from this device (faster)"' in row and "lmDo('S2', 'download', 'gemma-4-12b')" in row and "7.6 GB" in text(row)
    assert row.index("'send'") < row.index("'download'"), "Copy is the first slot"
    row31 = trow_of(h, "Gemma 4 31B")
    assert "'send'" not in row31 and "Download" in text(row31), "this device doesn't have that one: just Download"


def test_without_the_couriers_ability_or_without_the_model_here_it_is_the_plain_download_button():
    assert "'send'" not in page(llama(receive=False))["body"] and "Download" in text(page(llama(receive=False))["body"])
    assert "'send'" not in page(llama(), gaming=[])["body"]


def test_copy_asks_for_a_copy_and_download_keeps_the_old_route():
    r = page(llama(), extra="opLmDo('S2', 'send', 'gemma-4-12b');")
    assert ["/config/other-pcs/courier/send", {"id": "S2", "model": "gemma-4-12b"}] in r["posted"]
    r = page(llama(), extra="opLmDo('S2', 'download', 'gemma-4-12b');")
    assert ["/config/other-pcs/courier/action", {"id": "S2", "program": "llamacpp", "action": "download", "model": "gemma-4-12b"}] in r["posted"]


def test_a_copy_in_progress_says_copying_with_a_bar_and_can_be_cancelled():
    d = {"model": "gemma-4-12b", "state": "running", "done": 3_200_000_000, "total": 7_556_498_240, "percent": 42, "progress_known": True, "bytes": True,
         "error": "", "source": "gaming-pc", "speed_bps": 94_000_000}
    r = page(llama(downloads=[d]))
    row = trow_of(r["body"], "Gemma 4 12B")
    assert "Copying… 42%" in text(row) and 'style="width:42%"' in row and "Downloading" not in text(row) and "lmDo('S2', 'cancel', 'model:gemma-4-12b')" in row
    assert "'send'" not in row, "no second button while it is copying"
    job = {"model": "gemma-4-12b", "name": "Gemma 4 12B", "state": "sending", "message": "", "done": 3, "total": 10, "percent": 30, "speed_bps": 0}
    r = page(llama(downloads=[d]), sends=[job], extra="opLmDo('S2', 'cancel', 'model:gemma-4-12b');")
    assert ["/config/other-pcs/courier/send/cancel", {"id": "S2", "model": "gemma-4-12b"}] in r["posted"]


def test_the_first_copy_to_a_pc_asks_where_models_should_go_first_like_a_download():
    r = page(llama(), extra="opSend('S2', 'gemma-4-12b');", folder_chosen=False)
    assert r["posted"] == [] and "Where should" in text(r["folder"])


def test_a_real_download_still_says_downloading():
    d = {"model": "gemma-4-12b", "state": "running", "done": 1_000_000_000, "total": 7_556_498_240, "percent": 13, "progress_known": True, "bytes": True, "error": ""}
    assert "Downloading… 13%" in text(trow_of(page(llama(downloads=[d]))["body"], "Gemma 4 12B"))


def test_a_sleeping_other_pc_says_it_will_carry_on_by_itself_on_hover():
    d = {"model": "gemma-4-12b", "state": "running", "done": 100, "total": 1000, "percent": 10, "progress_known": True, "bytes": True, "error": "", "source": "gaming-pc"}
    job = {"model": "gemma-4-12b", "name": "Gemma 4 12B", "state": "paused", "message": "x", "done": 100, "total": 1000, "percent": 10, "speed_bps": 0}
    row = trow_of(page(llama(downloads=[d]), sends=[job])["body"], "Gemma 4 12B")
    assert 'title="Waiting for S2 · The copy will finish on its own once S2 answers."' in row and "Copying… 10%" in text(row)


def test_a_copy_that_has_just_started_shows_before_the_courier_reports_it():
    job = {"model": "gemma-4-12b", "name": "Gemma 4 12B", "state": "sending", "message": "", "done": 0, "total": 7_556_498_240, "percent": 0, "speed_bps": 0}
    assert "Copying… 0%" in text(trow_of(page(llama(), sends=[job])["body"], "Gemma 4 12B"))


def test_a_copy_that_failed_says_why_in_plain_words():
    job = {"model": "gemma-4-12b", "name": "Gemma 4 12B", "state": "error", "message": "S2 doesn't have room for this. It needs 7.6 GB more, but only has 2.1 GB free.", "done": 0, "total": 1, "percent": 0, "speed_bps": 0}
    t = text(trow_of(page(llama(), sends=[job])["body"], "Gemma 4 12B"))
    assert "Copy failed · S2 doesn't have room for this. It needs 7.6 GB more, but only has 2.1 GB free." in t


def test_the_old_copy_from_this_device_list_is_gone_from_the_add_panel():
    t = text(page(llama(), extra="opFindOpen('S2');")["body"])
    assert "Models on this device that S2 doesn't have yet." not in t and "Send to S2" not in t


def test_send_posts_the_model():
    r = page(llama(), extra="opSend('S2', 'my-own');")
    assert ["/config/other-pcs/courier/send", {"id": "S2", "model": "my-own"}] in r["posted"]
