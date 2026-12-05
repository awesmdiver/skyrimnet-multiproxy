"""The Stored history section on the Settings page, drawn under Node with made-up answers: the sizes, the keep-forever switch (on by default), the number box and unit list, the
refusal line under the box, Delete older now, and the confirm text."""
import json
import os
import shutil
import subprocess
import tempfile

import pytest

import history_purge_ui

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node isn't installed")

PRELUDE = """
const els = { stModalBox: { style: {}, innerHTML: '' }, hpDialog: null };
global.$ = id => els[id] || null;
global.esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
global.window = { addEventListener() {} };
global.stRender = () => {};
global.stFetch = async () => { throw new Error('no'); };
global.stPost = async () => { throw new Error('no'); };
"""

DATA = {"keep": {"forever": True, "n": 6, "unit": "months"}, "fileBytes": 5_000_000,
        "tables": [{"table": "speed_history", "rows": 12000, "oldest": 1_760_000_000, "newest": 1_795_000_000, "bytes": 4_000_000},
                   {"table": "voice_log", "rows": 300, "oldest": 1_770_000_000, "newest": 1_795_000_000, "bytes": 50_000, "estimated": True}],
        "benchmarks": {"runs": 7, "bytes": 210_000_000, "oldest": 1_765_000_000}}


def run(body: str, data=DATA) -> str:
    src = PRELUDE + history_purge_ui.JS + "\nhp.data = " + json.dumps(data) + "; hp.n = String(hp.data.keep.n); hp.unit = hp.data.keep.unit;\n" + body
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(src)
        path = f.name
    try:
        out = subprocess.run([NODE, path], capture_output=True, timeout=30)
    finally:
        os.unlink(path)
    assert out.returncode == 0, out.stderr.decode("utf-8", "replace")
    return out.stdout.decode("utf-8")


@needs_node
def test_the_section_shows_real_sizes_the_forever_switch_on_and_a_disabled_number_box():
    h = run("console.log(hpHtml())")
    for t in ("Stored history", "Replies and other history", "12,300 entries", "3.9 MB", "Benchmark runs", "7, 200 MB", "Keep history for", "Keep history forever", "days", "weeks", "months", "years", "Delete older now"):
        assert t in h, t
    assert 'class="op-sw on"' in h and 'id="hpN" class="hp-num" value="6" oninput="hp.n = this.value; hp.msg = null" disabled' in h
    assert ">Save<" not in h, "nothing to save while it keeps everything"


@needs_node
def test_with_forever_off_the_box_and_the_unit_list_work_and_a_refusal_line_sits_under_the_box():
    off = dict(DATA, keep={"forever": False, "n": 90, "unit": "days"})
    h = run("hp.msg = { text: 'Enter a whole number from 1 up, and no more than 100 years.', ok: false }; console.log(hpHtml())", off)
    assert 'class="op-sw"' in h and "disabled" not in h and ">Save<" in h and 'value="90"' in h and '<option value="days" selected>' in h
    assert 'class="mp-wl bad st-err"' in h and "Enter a whole number from 1 up, and no more than 100 years." in h, "the red warning line"


@needs_node
def test_nothing_stored_says_so_and_says_nothing_else():
    h = run("console.log(hpHtml())", dict(DATA, tables=[], benchmarks={"runs": 0, "bytes": 0, "oldest": None}))
    assert "Nothing stored yet." in h and "entries" not in h


@needs_node
def test_the_confirm_says_exactly_what_will_go_in_the_serious_words_with_delete_and_cancel():
    out = run("hp.dlg = { p: { rows: 1204, runs: 3, period: '6 months', bytes: 52428800 }, busy: false, note: '' }; hpDraw(); console.log(els.stModalBox.innerHTML)")
    assert "Permanently deletes 1,204 replies and 3 benchmark runs older than 6 months (about 50 MB). Can't be undone; settings and models stay." in out.replace("&#39;", "'")
    for t in ("Delete older history?", ">Delete<", ">Cancel<", ">Save a copy first<"):
        assert t in out, t


@needs_node
def test_one_reply_and_one_run_read_in_the_singular():
    out = run("hp.dlg = { p: { rows: 1, runs: 1, period: '1 day', bytes: 2048 }, busy: false, note: '' }; hpDraw(); console.log(els.stModalBox.innerHTML)")
    assert "deletes 1 reply and 1 benchmark run older than 1 day (about 2.0 KB)." in out


def test_the_page_words_have_no_icons_or_literal_colours():
    src = history_purge_ui.CSS + history_purge_ui.JS
    assert "#" not in "".join(c for c in history_purge_ui.CSS if c == "#") and "rgb(" not in src
    assert not any(0x1F300 <= ord(c) <= 0x1FAFF or 0x2600 <= ord(c) <= 0x27BF for c in src)
