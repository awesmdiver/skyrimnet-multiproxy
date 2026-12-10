"""The Overview shows a Courier update under its device, and an update line keeps its words beside its button (2026-10-24).

The Overview's Machines table puts the Other devices tab's own update line (ucOverviewLine, built from ucInline) at the end of the device's own row (a row under it on narrow screens) that has an update waiting, and
Update all (N) on the Machines heading from two devices behind. Nothing for a device that is up to date. In every update line the words sit right beside the button.
"""
import json
import os
import re
import subprocess
import tempfile

import pytest

import other_pcs_ui
import overview_ui
from tests.sh_stub import SH_STUB
from tests.test_other_pcs_screen import HELPERS, NODE

pytestmark = pytest.mark.skipif(NODE is None, reason="Node isn't installed")

HARNESS = SH_STUB + """
const els = { paneOverview: { style: { display: '' } }, ovBody: { innerHTML: '', contains: () => false } };
global.document = { getElementById: id => els[id] || null, activeElement: null, hidden: false, addEventListener: () => {} };
global.window = { getSelection: () => null };
const posted = [];
async function lmPost(url, body) { posted.push([url, body || {}]); return {}; }
"""


def machine(id, name):
    return {"id": id, "name": name, "sub": "", "level": "ok", "word": "Online", "gpu": None, "memory": None, "runs": None, "tab": {"to": "other"}}


def devs(**builds):
    return {k: {"build": b, "canUpdate": True, "online": True, "job": None} for k, b in builds.items()}


def page(machines, devices, eligible, pkg=8, extra="", scripts=""):          # (`scripts`: more of the page's own scripts, at its top level)
    data = {"machines": machines, "mcols": {}, "tiles": [], "groups": [], "cols": {}}
    info = {"package": {"ok": True, "build": pkg}, "devices": devices, "eligible": eligible, "allRunning": False}
    src = HARNESS + HELPERS + "\n" + other_pcs_ui.OTHER_PCS_JS + "\n" + scripts + "\n" + overview_ui.JS + \
        "\nglobal.fetch = async () => { throw new Error('offline'); };\n(async () => {\nucInfo = " + json.dumps(info) + ";\n" + extra + \
        "\nconsole.log(JSON.stringify({ html: ovHtml(" + json.dumps(data) + "), posted }));\n})().catch(e => { console.error(e); process.exit(1); });\n"
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(src)
        path = f.name
    try:
        out = subprocess.run([NODE, path], capture_output=True, timeout=30)
    finally:
        os.unlink(path)
    assert out.returncode == 0, out.stderr.decode("utf-8", "replace")
    return json.loads(out.stdout.decode("utf-8"))


def words(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h)).strip()


def device_rows(h):
    """The Machines table's device rows (the narrow-screen fallback rows excluded)."""
    return [r for r in h.split("<tr") if "<b>" in r and 'class="ov-uc"' not in r and "<th" not in r]


def test_a_device_with_an_update_has_the_line_and_button_in_its_own_row():
    got = page([machine("This", "This device"), machine("MSI", "MSI")], devs(MSI=7), ["MSI"])
    h = got["html"]
    rows = device_rows(h)
    assert len(rows) == 2 and "ov-ucwide" not in rows[0] and "ov-ucwide" in rows[1]
    # 5.1 (design/mockup-updates-available-button.html, Revision 2): the Courier's update is the row's one updates button, which opens the pop-up where it is run.
    assert words(rows[1].split('class="ov-ucslot ov-ucwide">')[1]).startswith("1 update ▾") and "MSI" in rows[1].split("</td>")[0]
    assert "Update Courier" not in rows[1] and "uc-note" not in rows[1] and "ovUpToggle('MSI'" in rows[1]
    assert '<th class="ov-ucc"></th>' in h and h.count("ov-ucwide") == 1, "one trailing column, a button for the device that is behind only"
    assert h.count('class="ov-uc"') == 1 and 'id="ovUpB_MSI_n"' in h, "the same button stays as the row under the device for narrow screens"
    assert "Update all" not in h, "Update all shows from two devices behind"
    assert "@media (max-width:760px)" in overview_ui.CSS and "tr.ov-uc { display:none }" in overview_ui.CSS


def test_a_device_that_is_up_to_date_gets_nothing():
    h = page([machine("MSI", "MSI")], devs(MSI=8), [])["html"]
    assert 'class="ov-uc"' not in h and "ov-ucwide" not in h and "available" not in h and "Update Courier" not in h
    assert 'class="ov-ucslot"></div>' in h, "the action cell stays (empty and reserved) so no column appears or goes when an update shows up"


def test_two_devices_behind_get_a_line_each_and_one_update_all_on_the_heading():
    h = page([machine("MSI", "MSI"), machine("Lab", "Lab")], devs(MSI=7, Lab=6), ["MSI", "Lab"])["html"]
    assert h.count("ov-ucwide") == 2 and all("1 update ▾" in r for r in device_rows(h)) and h.count('class="ov-uc"') == 2
    assert h.count("Update all (2)") == 1 and h.index("Update all (2)") < h.index("<table")


def test_the_pop_ups_update_starts_the_same_job_as_the_other_devices_tab():
    data = json.dumps({"machines": [machine("MSI", "MSI")], "mcols": {}, "tiles": [], "groups": [], "cols": {}})
    got = page([machine("MSI", "MSI")], devs(MSI=7), ["MSI"], extra="ovHtml(" + data + "); await ovUpStart('MSI', 'courier'); clearTimeout(ucTimer); clearInterval(ovUpTimer);")          # (with no answer from the page's fetch the press stays held and keeps asking: stop that here)
    assert got["posted"][0] == ["/config/other-pcs/courier/update", {"id": "MSI", "anyway": False}]
    assert "event.stopPropagation(); ucStart(\\'' + jsq(id) + '\\''" in other_pcs_ui.OTHER_PCS_JS, "the tab's own Update Courier button calls the same ucStart"


def _notice_rows(h):
    """A device's Courier warning: a line of its Running here list (2026-12-07), never words on the row or a row of its own."""
    assert 'class="ov-ucn"' not in h and "ov-mwarn" not in h, "no row is added under a device and no warning is on it"
    return re.findall(r'<li[^>]*><i class="bm-pdot bm-amber"></i><span>Courier .*?</li>', h)


def _slot(h):
    return re.search(r'<div class="ov-ucslot[^"]*">(.*?)</div><span class="ov-chev"', h, re.S).group(1)


def test_a_failure_and_a_busy_device_are_said_in_the_pop_up_not_on_the_row():
    d = devs(MSI=7)
    d["MSI"]["job"] = {"state": "failed", "code": "unreachable", "to": 8}
    data = json.dumps({"machines": [machine("MSI", "MSI")], "mcols": {}, "tiles": [], "groups": [], "cols": {}})
    got = page([machine("MSI", "MSI")], d, ["MSI"], extra="ovHtml(" + data + "); posted.push(ovUpPopHtml('MSI'));")
    assert _notice_rows(got["html"]) == [] and words(_slot(got["html"])) == "1 update ▾", "the row keeps only its button"
    pop = got["posted"][0]
    assert "MSI didn't come back · Didn't reconnect after updating. Check that MSI is on and Courier is running." in words(pop).replace("&#39;", "'") and "&amp;" not in pop
    d["MSI"]["job"] = {"state": "busy", "code": "busy", "to": 8}
    got = page([machine("MSI", "MSI")], d, ["MSI"], extra="ovHtml(" + data + "); posted.push(ovUpPopHtml('MSI'));")
    assert "Device busy, waiting · MSI is busy and will update as soon as it's free." in words(got["posted"][0]).replace("&#39;", "'")
    assert ">Updating…</button>" in _slot(got["html"]), "waiting for the device is a run: the muted button"


def test_a_courier_too_old_to_update_says_so_on_the_device_line_with_no_button():
    d = devs(MSI=4)
    d["MSI"]["canUpdate"] = False
    h = page([machine("MSI", "MSI")], d, [])["html"]
    rows = _notice_rows(h)
    assert len(rows) == 1 and words(rows[0]) == "Courier · needs update Update it on that device" and _slot(h) == "" and "Update Courier" not in h
    assert "bm-svc-pin bm-warn" in h and "</svg>0</span>" in h and ">Needs a look</span>" in h


def test_the_css_puts_the_words_right_beside_the_button():
    css = other_pcs_ui.CSS if hasattr(other_pcs_ui, "CSS") else ""
    src = css or open(other_pcs_ui.__file__, encoding="utf-8").read()
    assert ".uc-line > .uc-r, .uc-line > .uc-fail.uc-r { margin-left:auto }" in src and ".uc-line > .uc-r ~ button { margin-left:0 }" in src


def test_other_devices_lines_put_the_words_right_beside_the_button_too():
    s = open(other_pcs_ui.__file__, encoding="utf-8").read()
    assert s.count('<span class="uc-note uc-r">') >= 2
