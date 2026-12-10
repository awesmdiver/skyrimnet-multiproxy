"""The Other devices tab (other_pcs_ui.py), 2026-10-01: every device run through its Courier, built to
dashboard-multi-pc-control-mockup.html (Revision 2) and multiproxy-courier-mockup.html.

The screen is drawn in the browser, so these tests run the page's own script under Node with a stand-in page and real-shaped
state (what /config/other-pcs sends), then read the HTML it drew: each row state, the legend, the delete confirm, the device without a
Courier, the Add a device card. The same page is also checked end to end in a real browser (see TECHNICAL.md).
"""
import html as htmllib
import json
import os
import re
import shutil
import subprocess
import tempfile

import pytest

import local_models_ui
import layers_pop_ui
import other_pcs_ui

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node isn't installed")

_LM = local_models_ui.LOCAL_MODELS_JS
# The Local device tab's own screens are drawn for a paired PC too (lmDeviceHtml): everything from esc() down to the graphics-memory card comes along, with this PC's globals stubbed.
HELPERS = ("let lmState = null, lmPickedEngine = null, lmAddOpen = false, lmEngUpdate = null, lmEngUpdateAsked = false, lmSpeeds = {};\n"
           "const lmAddForm = { path: '', mmproj: '' };\nconst LM_OFF = {};\n" +
           _LM[_LM.index("function esc(s) {"):_LM.index("async function lmPost")] +          # (the harness has its own lmPost that records what is sent)
           _LM[_LM.index("function lmOpened()"):_LM.index("// ---------------- Graphics memory card")] +
           layers_pop_ui.JS)          # (the one shared layers popover)

from tests.sh_stub import SH_STUB

HARNESS = SH_STUB + """
const els = { opBody: { innerHTML: '', style: {} }, opBanner: { innerHTML: '' }, opLogModal: { innerHTML: '', style: {} }, opFolderModal: { innerHTML: '', style: {} }, paneOther: { style: { display: 'none' } } };
global.document = { getElementById: id => els[id] || null, activeElement: null };
global.window = { confirm: () => true };
global.PROVIDERS = [];
global.copyModel = () => {};
global.showMainTab = () => {};
const posted = [];
async function lmPost(url, body) { posted.push([url, body || {}]); return {}; }
"""


def run(setup: str) -> dict:
    """Draw the tab with `setup` run first (it sets opState and friends); returns {body, banner, posted}."""
    src = HARNESS + HELPERS + "\n" + other_pcs_ui.OTHER_PCS_JS + "\n" + setup + "\nopRender();\n" + \
        "console.log(JSON.stringify({ body: els.opBody.innerHTML, banner: els.opBanner.innerHTML, modal: els.opLogModal.innerHTML, modalShown: els.opLogModal.style.display, folder: els.opFolderModal.innerHTML, folderShown: els.opFolderModal.style.display, posted }));\n"
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(src)
        path = f.name
    try:
        out = subprocess.run([NODE, path], capture_output=True, timeout=30)
    finally:
        os.unlink(path)
    assert out.returncode == 0, out.stderr.decode("utf-8", "replace")
    got = json.loads(out.stdout.decode("utf-8"))
    # The "Start here" lists are checked on their own (bodyRaw); the rest of the tests read the page without them, so a
    # word like Unload in a step doesn't count as a button.
    got["bodyRaw"] = got["body"]
    got["body"] = re.sub(r'<div class="mp-card"[^>]*>(?:(?!</ol>).)*</ol></div>', "", got["body"], flags=re.S)
    return got


def text(h: str) -> str:
    h = re.sub(r"</?(?:b|code)(?:\s[^>]*)?>", "", h)                       # inline emphasis (and a warning line's chips) doesn't break a sentence
    return re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]*>", " ", h))).strip()


def trow_of(h: str, name: str) -> str:
    """The markup of the one row of the Local device tab's own table (div.lm-trow) that mentions `name`."""
    for piece in h.split('<div class="lm-trow">')[1:]:
        if name in text(piece.split('<div class="lm-trow">')[0])[:200]:
            return piece
    raise AssertionError(f"no table row for {name}")


def row_of(h: str, name: str) -> str:
    """The markup of the one model row (a div.op-m) that mentions `name`."""
    for piece in h.split('<div class="op-m">')[1:]:
        if name in text(piece.split('<div class="op-m">')[0])[:200]:
            return piece
    raise AssertionError(f"no row for {name}")


# ---- state builders (the shapes /config/other-pcs sends) -----------------------------------------------------------
def model(id, name=None, loaded=False, state=None, pct=None, vision=False, error=""):
    return {"id": id, "name": name or id, "size_bytes": 5_000_000_000, "loaded": loaded, "state": state or ("loaded" if loaded else "available"),
            "vision": vision, "on_card_percent": pct, **({"error": error} if error else {})}


def prog(id, name, version, state="ready", models=(), downloads=(), notes=(), available=(), installed=True, engine=None, running=None, error=""):
    caps = {"ollama": dict(load=True, unload=True, delete=True, download=True, start=True, restart=True, stop=True),
            "lmstudio": dict(load=True, unload=True, delete=False, download=True, start=True, restart=True, stop=True),
            "llamacpp": dict(load=True, unload=True, delete=True, download=True, start=False, restart=False)}[id]
    return {"id": id, "name": name, "installed": installed, "running": (state != "stopped") if running is None else running, "version": version,
            "state": state, "error": error, "capabilities": caps, "notes": list(notes), "models": list(models), "downloads": list(downloads),
            "available": list(available), **({"engine": engine} if engine else {})}


def report(programs, gpus=None, power=None, settings=None, uptime=10800):
    return {"courier": {"id": "abc", "name": "S2", "version": "1.0.0", "uptime_seconds": uptime},
            "gpus": gpus if gpus is not None else [{"name": "NVIDIA GeForce RTX 3080", "vendor": "nvidia", "memory_used_mb": 8600, "memory_total_mb": 10240,
                                                      "busy_percent": 64, "temperature_c": 71, "stats_available": True}],
            "pc_memory": {"total_mb": 32768, "used_mb": 11264}, "disk": {"path": "D:", "free_gb": 212.4, "total_gb": 900},
            "power": power or {"has_battery": False, "battery_percent": None, "plugged_in": None},
            "programs": programs,
            "settings": settings or {"keep_awake": True, "keep_awake_active": True, "start_with_windows": True, "start_with_windows_supported": True,
                                     "models_folder": "D:\\m", "firewall": "added"}}


def server(id, rep=None, kind="courier", program="Ollama", online=True, models=(), error="", gpu=None):
    return {"id": id, "kind": kind, "name": id, "address": "http://192.168.1.5:8110", "online": online, "error": error, "gpu": gpu, "program": program,
            "report": rep, "models": [{"id": m, "modelName": f"{id}/{m}", "vision": False, "state": "running"} for m in models]}


def state(servers, found=None):
    return {"newCodeConfirm": {"question": "Make a new pairing code? Your main PC will need the new code to reconnect.", "cancel": "Cancel", "confirm": "Make new code"},
            "servers": servers, "downloadUrl": "https://example.test/MultiProxy-Courier.zip", "linuxCommand": "curl -fsSL https://example.test/install-courier.sh | bash",
            "thisPc": "GAMING", "mainPort": 8000}


def draw(servers, opened=(), extra="", **kw):
    st = state(servers, **kw)
    opens = "".join(f"opPcOpen[{json.dumps(i)}] = true;" for i in opened)
    return run(f"opState = {json.dumps(st)}; {opens} {extra}")


S2_MODELS = [model("gemma4:12b", loaded=True, pct=100, vision=True), model("qwen3:14b", loaded=True, pct=70), model("llama3.1:8b")]
S2 = server("S2", report([prog("ollama", "Ollama", "0.12.3", models=S2_MODELS, downloads=[
    {"model": "gemma4:27b", "state": "running", "done": 9_600_000_000, "total": 16_500_000_000, "percent": 58, "progress_known": True, "bytes": True, "error": ""}])],
    power={"has_battery": True, "battery_percent": 80, "plugged_in": True}), models=["gemma4:12b"])


# ============================================================================================
class TestModelServersCard:
    def test_the_card_is_called_other_pcs_and_has_no_hint_or_legend(self):
        h = draw([])["body"]
        t = text(h)
        assert t.startswith("Other devices 0 None yet. Scroll down to Add a device.")
        assert "Model servers" not in t and "Your other devices. Open one" not in t
        assert "Online / running" not in t and "Sees pictures" not in t and "op-legend" not in h
        assert "📶" not in h and "Wi-Fi" not in h

    def test_start_here_steps_sit_at_the_top_of_the_tab_and_the_help_link_is_gone(self):
        raw = draw([])["bodyRaw"]
        t = text(raw)
        assert t.startswith("Start here Run models on a second device to save your main computer's memory. "
                            'If the list says "None yet", scroll down to Add a device. '
                            "Click a device's name to see its models. "
                            "Press Load next to a model to use it, or Remove to delete the device from the list. "
                            "If a device has a red dot, make sure it is turned on and MultiProxy Courier is running on it. Other devices")
        assert '<ol class="mp-steps">' in raw and raw.count("<li>") >= 5
        assert "How do I set this up?" not in other_pcs_ui.OTHER_PCS_PANE_HTML

    def test_a_closed_pc_is_one_row_dot_nickname_program_card_remove(self):
        h = draw([S2])["body"]
        row = h[h.index('class="op-head'):h.index('class="op-head') + 1400]
        t = text(row)
        assert "▶" in t and "S2" in t and "Running on S2 (1)" in t and "Ollama" in t and "RTX 3080 · 10 GB" in t and "Remove" in t
        assert 'op-dot on' in row and "🔌" not in row and "op-app" not in row, "no plug, no program tag"
        assert 'class="ghost lc-del"' in row, "Remove is muted and turns red on hover"
        assert 'class="op-body"' not in h, "closed: nothing under it"

    def test_the_power_icon_is_gone_from_the_header(self):
        bat = server("S2", report([prog("ollama", "Ollama", "1")], power={"has_battery": True, "battery_percent": 40, "plugged_in": False}))
        assert "🔋" not in draw([bat])["body"] and "🔌" not in draw([S2])["body"]
        desk = draw([server("S2", report([prog("ollama", "Ollama", "1")]))])["body"]
        assert "🔌" not in desk.split("</div></div>", 1)[1] and "op-pw\" title" not in desk

    def test_an_offline_pc_is_dimmed_with_a_red_dot_and_says_why_when_opened(self):
        off = server("den-pc", report([prog("ollama", "Ollama", "1")]), online=False, error="Lost the connection to that device.")
        h = draw([off])["body"]
        assert 'class="op-head op-off"' in h and 'op-dot off' in h
        h2 = draw([off], opened=["den-pc"])["body"]
        assert "Can't reach device · Make sure it's on, on your home network or VPN, and running MultiProxy Courier." in text(h2) and "Unload" not in h2

    def test_several_pcs_each_open_or_closed_on_their_own(self):
        a = server("S1", report([prog("lmstudio", "LM Studio", "0.4.1", state="stopped")]), program="LM Studio")
        h = draw([S2, a], opened=["S2"])["body"]
        assert h.count('class="op-body"') == 1 and "▼" in h and "▶" in h
        assert "Ollama 0.12.3" in text(h)

    def test_clicking_a_row_opens_and_closes_it(self):
        h = run("opState = " + json.dumps(state([S2])) + "; opTogglePc('S2');")["body"]
        assert 'class="op-body"' in h
        h = run("opState = " + json.dumps(state([S2])) + "; opTogglePc('S2'); opTogglePc('S2');")["body"]
        assert 'class="op-body"' not in h


class TestOpenedCourierPc:
    def test_the_stats_line(self):
        t = text(draw([S2], opened=["S2"], extra="opMem.S2 = null;")["body"])          # (no breakdown: the pill stays; the bar is test_other_pcs_memory_bar.py)
        assert "Graphics memory 8.4 / 10 GB System memory 11 / 32 GB Disk 212 GB free" in t
        assert "busy" not in t and "°C" not in t and " Up " not in t, "busy %, temperature and uptime are gone"

    def test_busy_and_temperature_not_available_says_so_never_a_number(self):
        amd = server("S1", report([prog("lmstudio", "LM Studio", "0.4.1")], gpus=[{"name": "AMD Radeon RX 7900 XT", "vendor": "amd", "memory_used_mb": 900,
                                                                                  "memory_total_mb": 20480, "busy_percent": None, "temperature_c": None, "stats_available": False}]),
                     program="LM Studio")
        t = text(draw([amd], opened=["S1"], extra="opMem.S1 = null;")["body"])
        assert "Graphics memory 0.9 / 20 GB" in t and "not available" not in t and "busy" not in t.lower()

    def test_two_cards_each_get_their_own_figures(self):
        two = server("S2", report([prog("ollama", "Ollama", "1")], gpus=[
            {"name": "NVIDIA GeForce RTX 3080", "memory_used_mb": 8000, "memory_total_mb": 10240, "busy_percent": 50, "temperature_c": 60},
            {"name": "NVIDIA GeForce GTX 1060", "memory_used_mb": 900, "memory_total_mb": 6144, "busy_percent": None, "temperature_c": None}]))
        h = draw([two], opened=["S2"])["body"]
        t = text(h)
        assert "RTX 3080 · 10 GB + GTX 1060 · 6 GB" in t and "RTX 3080 Graphics memory 7.8 / 10 GB" in t and "GTX 1060 Graphics memory 0.9 / 6 GB" in t

    def test_a_program_line_has_its_dot_name_version_and_stop(self):
        h = draw([S2], opened=["S2"])["body"]
        prog_line = h[h.index('class="op-prog"'):h.index('class="op-m"')]
        assert "op-dot on" in prog_line and "Ollama 0.12.3" in text(prog_line) and "Shut down" in text(prog_line) and "Shut down Ollama" not in text(prog_line)
        assert "Start Ollama" not in prog_line and "Restart" in prog_line, "a running service has Restart and Shut down (#840)"

    def test_a_stopped_program_says_so_and_offers_start(self):
        s = server("S1", report([prog("lmstudio", "LM Studio", "0.4.1", state="stopped", models=[model("mistral-small-3.2-24b", "Mistral Small 3.2 24B")])]), program="LM Studio")
        h = draw([s], opened=["S1"])["body"]
        line = h[h.index('class="op-prog"'):h.index('class="op-m"')]
        assert "op-dot idle" in line and "LM Studio 0.4.1" in text(line) and "isn't serving models right now" in text(line) and "Start" in text(line) and "Start LM Studio" not in text(line)
        assert "Restart" not in line
        assert "Load" in text(h) and "🗑" not in h, "LM Studio can't delete its models from outside: no bin"

    def test_lm_studio_without_its_tool_says_what_to_click_instead_of_buttons_that_fail(self):
        note = "LM Studio's command-line tool isn't set up. In LM Studio, open Settings and click \"Install CLI\" (or run  lms bootstrap  once), then try again."
        s = server("S1", report([prog("lmstudio", "LM Studio", "0.4.1", state="stopped", notes=[note])]), program="LM Studio")
        t = text(draw([s], opened=["S1"])["body"])
        assert 'click "Install CLI"' in t and "Start LM Studio" not in t and "Restart LM Studio" not in t

    def test_loaded_all_on_the_card_is_a_green_dot_with_unload(self):
        h = draw([S2], opened=["S2"])["body"]
        row = row_of(h, "gemma4:12b")
        assert 'op-dot on' in row and 'title="Loaded, all on the graphics card"' in row and "all on the graphics card" in text(row) and "Unload" in text(row)
        assert 'title="Sees pictures">👁' in row and "S2/gemma4:12b" in text(row)

    def test_loaded_but_spilled_is_a_yellow_dot_with_the_real_share_and_only_when_reported(self):
        h = draw([S2], opened=["S2"])["body"]
        row = row_of(h, "qwen3:14b")
        assert 'op-dot warn' in row and "30% in system memory (slower)" in text(row) and "Partially in system memory · Loaded, with 30% spilled into system memory, so replies may be slower." in row
        unknown = server("S1", report([prog("lmstudio", "LM Studio", "1", models=[model("m", loaded=True, pct=None)])]), program="LM Studio")
        t = text(draw([unknown], opened=["S1"])["body"])
        assert "in system memory" not in t and "all on the graphics card" not in t, "LM Studio doesn't say: no spill text, no claim"
        h2 = draw([unknown], opened=["S1"])["body"]
        assert "op-dot on" in h2.split('class="op-m"', 1)[1]

    def test_downloaded_not_loaded_is_a_grey_dot_with_load_and_a_bin(self):
        h = draw([S2], opened=["S2"])["body"]
        row = row_of(h, "llama3.1:8b")
        assert 'op-dot idle' in row and 'op-dot off' not in row and 'title="Downloaded, not loaded"' in row and "Load" in text(row) and 'title="Delete from S2"' in row and "🗑" in row
        assert "Unload" not in text(row)

    def test_grey_is_off_on_purpose_and_red_is_only_a_real_problem(self):
        assert ".op-dot.idle { background:var(--muted) }" in other_pcs_ui.OTHER_PCS_CSS and ".op-dot.off { background:var(--err) }" in other_pcs_ui.OTHER_PCS_CSS
        bad = server("S1", report([prog("ollama", "Ollama", "1", state="ready", running=True, models=[model("broken", state="error")])]), program="Ollama")
        assert "op-dot off" in row_of(draw([bad], opened=["S1"])["body"], "broken"), "a model with a real problem stays red"
        ok = server("S1", report([prog("ollama", "Ollama", "1", state="ready", running=True, models=[model("here", loaded=True)])]), program="Ollama")
        assert "op-dot on" in row_of(draw([ok], opened=["S1"])["body"], "here")

    def test_a_loading_model_shows_loading_and_no_buttons(self):
        s = server("S2", report([prog("ollama", "Ollama", "1", state="loading", models=[model("m", state="loading")])]))
        t = text(draw([s], opened=["S2"])["body"])
        assert "Loading…" in t and "Unload" not in t and "🗑" not in t

    def test_a_download_in_progress_shows_real_bytes_a_bar_and_cancel(self):
        h = draw([S2], opened=["S2"])["body"]
        row = row_of(h, "gemma4:27b")
        assert "Downloading to S2… 9.6 of 16.5 GB" in text(row) and 'class="lm-bar"' in row and 'width:58%' in row and "Cancel" in text(row)

    def test_a_download_that_cannot_report_progress_is_an_honest_no_bar(self):
        s = server("S1", report([prog("lmstudio", "LM Studio", "1", downloads=[{"model": "qwen/qwen3-4b", "state": "running", "done": 0, "total": 0, "percent": None,
                                                                                 "progress_known": False, "bytes": False, "error": ""}])]), program="LM Studio")
        row = draw([s], opened=["S1"])["body"]
        assert "Downloading to S1…" in text(row) and "lm-bar" not in row.split("op-prog", 1)[1] and "Cancel" in text(row)

    def test_a_percentage_only_download_shows_a_percentage_not_fake_gigabytes(self):
        s = server("S1", report([prog("lmstudio", "LM Studio", "1", downloads=[{"model": "q", "state": "running", "done": 550, "total": 1000, "percent": 55,
                                                                                 "progress_known": True, "bytes": False, "error": ""}])]), program="LM Studio")
        t = text(draw([s], opened=["S1"])["body"])
        assert "Downloading to S1… 55%" in t and "GB" not in t.split("Downloading", 1)[1].split("Cancel")[0]

    def test_a_failed_download_says_why_and_a_finished_one_is_just_a_model(self):
        s = server("S2", report([prog("ollama", "Ollama", "1", downloads=[
            {"model": "nope:1b", "state": "error", "done": 0, "total": 0, "percent": None, "progress_known": True, "bytes": True, "error": "file does not exist"},
            {"model": "done:1b", "state": "done", "done": 1, "total": 1, "percent": 100, "progress_known": True, "bytes": True, "error": ""}])]))
        t = text(draw([s], opened=["S2"])["body"])
        assert "Model not found · Couldn't finish nope:1b: check the spelling or pick from suggestions" in t and "file does not exist" not in t and "done:1b" not in t

    def test_ollama_has_a_get_a_model_box(self):
        closed = draw([S2], opened=["S2"])["body"]
        assert 'placeholder="Type the Ollama model name' not in closed and ">Add a model<" in closed, "the box stays away until the small Add a model button is pressed"
        h = draw([S2], opened=["S2"], extra="opDlToggle('S2');")["body"]
        assert 'placeholder="Type the Ollama model name, like gemma:2b"' in h and "Download" in text(h[h.index('class="op-dl"'):]) and ">Close<" in h and ">Add a model<" not in h
        assert 'placeholder="Type the Ollama model name' not in draw([S2], opened=["S2"], extra="opDlToggle('S2'); opDlToggle('S2');")["body"], "Close puts it away again"
        stopped = server("S2", report([prog("ollama", "Ollama", "1", state="stopped")]))
        assert 'class="op-dl"' not in draw([stopped], opened=["S2"], extra="opDlToggle('S2');")["body"] and ">Add a model<" not in draw([stopped], opened=["S2"])["body"], "nothing to ask while Ollama isn't running"

    def test_the_get_a_model_box_sends_the_download_and_clears(self):
        r = run("opState = " + json.dumps(state([S2])) + "; opPcOpen.S2 = true; opDlText.S2 = '  qwen3:8b '; opOllamaGet('S2');")
        assert ["/config/other-pcs/courier/action", {"id": "S2", "program": "ollama", "action": "download", "model": "qwen3:8b"}] in r["posted"]

    def test_an_empty_get_a_model_box_asks_which_model(self):
        r = run("opState = " + json.dumps(state([S2])) + "; opPcOpen.S2 = true; opRender(); opOllamaGet('S2');")
        assert r["posted"] == []


class TestLlamaCpp:
    CAT = [{"id": "gemma-4-12b", "name": "Gemma 4 12B", "size_bytes": 8_000_000_000, "vision": True, "installed": False, "fit": "fits"},
           {"id": "gemma-4-31b", "name": "Gemma 4 31B", "size_bytes": 19_900_000_000, "vision": True, "installed": False, "fit": "too_big"},
           {"id": "tiny", "name": "Tiny", "size_bytes": 300_000_000, "vision": False, "installed": True, "fit": "fits"}]

    def only_llama(self, **kw):
        return server("S3", report([prog("llamacpp", "llama.cpp", "b11303", state="stopped", running=False, available=self.CAT, installed=False,
                                         engine={"kind": "none"}, **kw)]), program="llama.cpp")

    OPEN = "opLmOpen.S3 = true;"

    def test_the_row_is_closed_at_first_with_a_one_line_summary_and_show_opens_the_local_device_screens(self):
        h = draw([self.only_llama()], opened=["S3"])["body"]
        t = text(h)
        assert "Model engine (llama.cpp) b11303 · 0 models, 0 running Show" in t
        assert "Pick a model" not in t and "Gemma 4 12B" not in t and ">Models<" not in h and "Found on" not in t
        o = draw([self.only_llama()], opened=["S3"], extra="opLmToggle('S3');")["body"]
        assert "Hide" in text(o) and "Pick a model" in text(o) and "Gemma 4 12B" in text(o)
        assert "Pick a model" not in text(draw([self.only_llama()], opened=["S3"], extra="opLmToggle('S3'); opLmToggle('S3');")["body"])

    def test_the_catalog_rows_are_the_local_tabs_table_with_this_pcs_fit_dots(self):
        h = draw([self.only_llama()], opened=["S3"], extra=self.OPEN)["body"]
        assert "Gemma 4 12B" in h and "Gemma 4 31B" in h and 'class="lm-thead"' in h
        big = trow_of(h, "Gemma 4 31B")
        assert "lm-dot" in big and 'title="Too big for this device"' in big and "19.9 GB" in text(big) and "Download" in text(big)
        ok = trow_of(h, "Gemma 4 12B")
        assert "lm-dot" not in ok and "8.0 GB" in text(ok)
        assert "Downloaded" in text(trow_of(h, "Tiny")), "already downloaded: the same Downloaded status the Local device tab shows"
        assert "busiest moment" not in text(h) and "while Skyrim runs" not in h, "no game runs on a model PC: no Skyrim share and no busiest-moment line"

    def test_the_program_line_says_it_is_multiproxys_own_engine(self):
        t = text(draw([self.only_llama()], opened=["S3"])["body"])
        assert "Model engine (llama.cpp)" in t and t.split("Graphics memory", 1)[1].replace("Model engine (llama.cpp)", "").count("llama.cpp") == 0
        assert "the engine downloads the first time" not in t and "MultiProxy built-in" not in t and "Built-in model engine" not in t

    def test_an_existing_install_has_the_same_plain_name(self):
        s = server("S3", report([prog("llamacpp", "llama.cpp", "b4000", state="ready", running=True, installed=True, engine={"kind": "existing"}, available=self.CAT)]), program="llama.cpp")
        t = text(draw([s], opened=["S3"])["body"])
        assert "Model engine (llama.cpp)" in t and "an existing install" not in t

    def test_beside_another_program_the_screens_stay_closed_until_asked(self):
        s = server("S2", report([prog("ollama", "Ollama", "1"), prog("llamacpp", "llama.cpp", "b1", state="stopped", running=False, installed=False,
                                                                     available=self.CAT, engine={"kind": "none"})]))
        t = text(draw([s], opened=["S2"])["body"])
        assert "Show" in t and "Gemma 4 12B" not in t
        assert "Gemma 4 12B" in text(draw([s], opened=["S2"], extra="opLmOpen.S2 = true;")["body"])

    def test_a_catalog_download_goes_to_that_pcs_courier_and_nowhere_else(self):
        r = draw([self.only_llama()], opened=["S3"], extra=self.OPEN)
        assert "lmDo('S3', 'download', 'gemma-4-12b')" in r["body"]
        chosen = self.only_llama()
        chosen["report"]["settings"]["models_folder_chosen"] = True
        r = draw([chosen], opened=["S3"], extra="opLmDo('S3', 'download', 'gemma-4-12b');")
        assert r["posted"] == [["/config/other-pcs/courier/action", {"id": "S3", "program": "llamacpp", "action": "download", "model": "gemma-4-12b"}]]

    def test_a_failed_model_shows_why(self):
        s = server("S3", report([prog("llamacpp", "llama.cpp", "b1", state="error", running=True, models=[model("m", "M", state="error", error="Out of graphics memory.")],
                                       available=self.CAT)]), program="llama.cpp")
        t = text(draw([s], opened=["S3"], extra=self.OPEN)["body"])
        assert "Out of graphics memory." in t and "Problem" in t and "Try again" in t


class TestDeleteConfirm:
    def test_the_bin_asks_first_in_the_agreed_words(self):
        r = draw([S2], opened=["S2"], extra="opAskDelete('S2', 'ollama', 'llama3.1:8b', 'llama3.1:8b');")
        t = text(r["body"])
        assert "Delete llama3.1:8b from S2? This removes the file from that device and can't be undone." in t
        row = row_of(r["body"], "Delete llama3.1:8b")
        assert "Cancel" in text(row) and text(row).endswith("Cancel Delete")
        assert r["posted"] == [], "nothing is deleted until the second click"

    def test_cancel_puts_the_row_back_and_delete_sends_it(self):
        back = draw([S2], opened=["S2"], extra="opAskDelete('S2', 'ollama', 'llama3.1:8b', 'x'); opCancelDelete();")
        assert "can't be undone" not in text(back["body"]) and "🗑" in back["body"]
        done = draw([S2], opened=["S2"], extra="opAskDelete('S2', 'ollama', 'llama3.1:8b', 'x'); opDoDelete();")
        assert ["/config/other-pcs/courier/action", {"id": "S2", "program": "ollama", "action": "delete", "model": "llama3.1:8b"}] in done["posted"]

    def test_only_the_row_being_deleted_asks(self):
        t = text(draw([S2], opened=["S2"], extra="opAskDelete('S2', 'ollama', 'llama3.1:8b', 'x');")["body"])
        assert t.count("can't be undone") == 1


class TestActionsSend:
    def test_load_unload_start_restart_cancel(self):
        for setup, action, model in (("opCAct('S2', 'ollama', 'load', 'llama3.1:8b')", "load", "llama3.1:8b"), ("opCAct('S2', 'ollama', 'unload', 'gemma4:12b')", "unload", "gemma4:12b"),
                                     ("opCAct('S2', 'ollama', 'restart')", "restart", ""), ("opCAct('S2', 'lmstudio', 'start')", "start", ""),
                                     ("opCAct('S2', 'ollama', 'cancel', 'gemma4:27b')", "cancel", "gemma4:27b")):
            r = run("opState = " + json.dumps(state([S2])) + "; " + setup + ";")
            assert r["posted"][0][0] == "/config/other-pcs/courier/action" and r["posted"][0][1]["action"] == action and r["posted"][0][1]["model"] == model

    def test_the_buttons_on_screen_call_those(self):
        h = draw([S2], opened=["S2"])["body"]
        for needle in ("opCAct('S2', 'ollama', 'unload', 'gemma4:12b')", "opCAct('S2', 'ollama', 'load', 'llama3.1:8b')", "opSvcPower('S2', 'ollama', 'stop')",
                       "opCAct('S2', 'ollama', 'cancel', 'gemma4:27b')", "opAskDelete('S2', 'ollama', 'llama3.1:8b', 'llama3.1:8b')"):
            assert needle in h, needle


class TestPcSettings:
    def test_keep_awake_start_with_windows_and_new_code_sit_small_at_the_bottom(self):
        h = draw([S2], opened=["S2"])["body"]
        bar = h[h.index('class="op-set"'):]
        t = text(bar)
        assert "Keep this device awake" in t and "Start with Windows" in t and "Change pairing code…" in t and "Make a new pairing code…" not in t
        assert len(re.findall(r'<input type="checkbox" checked', bar)) == 2

    def test_start_with_windows_is_left_out_where_the_installer_does_that_job(self):
        rep = report([prog("ollama", "Ollama", "1")], settings={"keep_awake": True, "keep_awake_active": True, "start_with_windows": False,
                                                                  "start_with_windows_supported": False, "models_folder": "x", "firewall": "unknown"})
        t = text(draw([server("S2", rep)], opened=["S2"])["body"])
        assert "Keep this device awake" in t and "Start with Windows" not in t

    def test_a_keep_awake_that_could_not_be_done_says_so(self):
        rep = report([prog("ollama", "Ollama", "1")], settings={"keep_awake": True, "keep_awake_active": False, "start_with_windows": True,
                                                                  "start_with_windows_supported": True, "models_folder": "x", "firewall": "unknown"})
        assert "Couldn't keep device awake · Check Windows power settings on this device." in text(draw([server("S2", rep)], opened=["S2"])["body"])

    def test_the_switches_and_the_new_code_button_send_the_right_things(self):
        r = run("opState = " + json.dumps(state([S2])) + "; opCSet('S2', 'keep_awake', false); opCSet('S2', 'start_with_windows', true); opCNewCode('S2', 'S2');")
        assert r["posted"] == [["/config/other-pcs/courier/settings", {"id": "S2", "keep_awake": False}],
                               ["/config/other-pcs/courier/settings", {"id": "S2", "start_with_windows": True}],
                               ["/config/other-pcs/courier/new-code", {"id": "S2"}]]

    def test_after_a_new_code_it_says_this_pc_already_has_it(self):
        t = text(draw([S2], opened=["S2"], extra="opNote = 'Made a new pairing code on S2. This device already has it.';")["body"])
        assert "Made a new pairing code on S2. This device already has it." in t


class TestPcsWithoutACourier:
    def test_a_pc_added_by_address_lists_its_models_read_only_and_says_how_to_manage_it(self):
        s = server("den-box", None, kind="openai", program="Ollama", models=["gemma4:12b", "qwen3:14b"])
        r = draw([s], opened=["den-box"])
        h, raw = r["body"], r["bodyRaw"]
        t = text(h)
        assert "Added by address · Install MultiProxy Courier on den-box to manage it from here. Jump to Add a device" in t
        assert "Press the link to jump to Add a device. Follow the Add a device steps on that device. Remove this old entry after the new one is paired." in text(raw)
        assert "den-box/gemma4:12b" in t and "den-box/qwen3:14b" in t
        for button in ("Load", "Unload", "🗑", "Start", "Restart", "Keep this device awake"):
            assert button not in t.replace("Download", "")
        head = h[h.index('class="op-head'):h.index('class="op-body"')]
        assert "Ollama" in text(head) and "2 models" in text(head)

    def test_an_older_model_server_is_labelled_multiproxy_and_explains_itself(self):
        s = server("den-pc", None, kind="multiproxy", program="MultiProxy", models=["gemma-4-31b"],
                   gpu={"name": "RTX 3080", "memoryGb": 10.0})
        h = draw([s], opened=["den-pc"])["body"]
        assert "MultiProxy" in text(h[h.index('class="op-head'):h.index('class="op-body"')])
        assert "Old version on den-pc · Install MultiProxy Courier on den-pc to manage it from here. Jump to Add a device" in text(h)

    def test_the_add_the_courier_link_scrolls_to_the_add_a_pc_card(self):
        h = draw([server("den-box", None, kind="openai", program="Ollama", models=["m"])], opened=["den-box"])["body"]
        assert 'onclick="opGoAdd()"' in h and 'id="opAddCard"' in h


class TestAddAPcCard:
    def test_the_words(self):
        t = text(draw([], extra="opOpen.code = true;")["body"])
        assert ("Download Courier for the other device. Windows Copies the download link Linux Copies the install command Start here On the other device, download MultiProxy Courier and double-click Set up this PC. "
                'Back here, wait for the device to appear under "Found on your network". '
                "Type the pairing code shown on the other device's window and press Pair. "
                "If it doesn't appear, check that both devices are on the same network and press scan again, or add it manually below. "
                '(Optional) Turn on "Use a backup" so chat and decisions still get an answer if a device goes offline mid-game.') in text(draw([], extra="opOpen.code = true;")["bodyRaw"])
        assert "Windows Copies the download link Linux Copies the install command" in t and "Copies the install command" in t and "Found on your network" in t
        assert "No devices found yet · Make sure the other device is running MultiProxy Courier on the same network." in t
        assert "Not showing up?" not in t and "Put the Courier on the other device" not in t and "Scan again" in t and "Add manually" in t

    def test_the_two_copy_buttons_copy_the_courier_download_and_the_linux_command(self):
        h = draw([], extra="opOpen.code = true;")["body"]
        assert "opCopy(this, 'https://example.test/MultiProxy-Courier.zip')" in h
        assert "opCopy(this, 'curl -fsSL https://example.test/install-courier.sh | bash')" in h

    def test_found_pcs_show_card_and_program_and_pair_by_code(self):
        found = [{"name": "S4", "address": "http://192.168.1.9:8110", "instance": "i4", "paired": False, "courier": "1.0.0",
                  "gpu": {"name": "NVIDIA GeForce RTX 3060", "memoryGb": 11.8}, "programs": [{"id": "ollama", "name": "Ollama", "version": "0.12.3", "running": True},
                                                                                              {"id": "llamacpp", "name": "llama.cpp", "version": None, "running": False}], "models": []},
                 {"name": "old-pc", "address": "http://192.168.1.10:8100", "instance": "i5", "paired": False, "gpu": {"name": "RTX 3080", "memoryGb": 10}, "models": []},
                 {"name": "S6", "address": "http://192.168.1.11:8110", "instance": "i6", "paired": True, "courier": "1.0.0", "gpu": None, "programs": [], "models": []}]
        h = draw([], extra="opOpen.code = true; opFound = " + json.dumps(found) + ";")["body"]
        t = text(h)
        assert "S4 RTX 3060 · 12 GB" in t and "old-pc RTX 3080 · 10 GB" in t, t
        assert "Ollama" not in t.split("Found on your network")[1] and "MultiProxy" not in t.split("Found on your network")[1].split("Scan again")[0]
        assert "S6" in t and "Already added" in t
        assert h.count('placeholder="Code"') == 2 and h.count(">Pair<") == 2

    def test_the_old_way_is_a_small_link_that_opens_and_closes(self):
        t = text(draw([])["body"])
        assert "Have a code instead?" in t and "Found on your network" not in t and "Add manually" not in t
        t = text(draw([], extra="opOpen.code = true;")["body"])
        assert "Hide code option" in t and "Found on your network" in t

    def test_add_a_pc_words(self):
        t = text(draw([])["body"])
        assert "Use another PC at home to run models, voice or Claude. Add a PC Have a code instead?" in t
        live = {"active": True, "url": "http://192.168.1.20:8120/add-a-pc?t=abc", "expiresIn": 800, "seen": False, "warnNetwork": False, "pairedName": ""}
        t = text(draw([], extra="opState.addAPc = " + json.dumps(live) + "; opRender();")["body"])
        assert ("On the other PC, open this address in a web browser: http://192.168.1.20:8120/add-a-pc?t=abc Copy Press Download and run the file. It will appear here by itself. "
                "Waiting for the other PC This address works for 15 minutes. New address") in t and "Not seen yet" not in t
        t = text(draw([], extra="opState.addAPc = " + json.dumps({**live, "warnNetwork": True}) + "; opRender();")["body"])
        assert "Waiting for other PC · Not seen yet—make sure the other PC is on the same home network as this one." in t
        t = text(draw([], extra="opState.addAPc = " + json.dumps({**live, "seen": True, "pairedName": "LAPTOP"}) + "; opRender();")["body"])
        assert "LAPTOP is paired It is now on your Other devices list. Done" in t

    def test_the_own_server_link_reads_add_a_model_running_elsewhere(self):
        h = draw([])["body"]
        assert "Add a model running elsewhere (Advanced)" in h and "Add LM Studio, Ollama or llama.cpp" not in h
        assert "your own AI server" not in h.lower() and "own ai server" not in h.lower()
        opened = draw([], extra="opOpen.own = true;")["body"]
        t = text(opened)
        assert "Cancel" in t and "your own AI server" not in opened.lower()
        assert "Network address (like http://192.168.1.60:8080)" in t and "Nickname" in t and "API Key (if needed)" in t
        assert "Add a connection to an AI provider already running on your network. More in Help." in t and "openHelp('remote')" in opened
        assert "LiteLLM" not in t and "NVIDIA NIM" not in t

    def test_the_by_address_form_reads_plainly(self):
        t = text(draw([], extra="opOpen.code = true; opOpen.address = true;")["body"])
        assert "MultiProxy's address on the other device (like 192.168.1.50)" in t and "Pairing code" in t and "Nickname (optional)" in t

    def test_no_your_own_ai_server_wording_anywhere_on_the_page(self):
        assert "own AI server" not in other_pcs_ui.OTHER_PCS_JS and "Your own AI server" not in other_pcs_ui.OTHER_PCS_JS


class TestOrderAndTheRetiredSharingCard:
    def test_the_cards_come_in_the_mockups_order_and_there_is_no_sharing_card(self):
        t = text(draw([S2])["body"])
        assert t.index("Other devices") < t.index("Add a device")
        assert "Share with my other devices" not in t and "Let my main device use these models" not in t, "retired with the Model Server (2026-10-01)"

    def test_there_is_no_model_server_banner_and_an_old_flag_changes_nothing(self):
        r = draw([], extra="opState.modelServer = true;")
        assert r["banner"] == ""
        t = text(r["body"])
        assert "Add a device" in t and "Other devices" in t

    def test_the_new_pairing_code_button_asks_first_in_the_shared_words(self):
        asked = draw([S2], opened=["S2"], extra="opAskNewCode('S2');")
        t = text(asked["body"])
        assert "Make a new pairing code? Your main PC will need the new code to reconnect." in t
        assert "Cancel Make new code" in t and asked["posted"] == [], "nothing happens until the second click"
        done = draw([S2], opened=["S2"], extra="opAskNewCode('S2'); opCNewCode('S2', 'S2');")
        assert ["/config/other-pcs/courier/new-code", {"id": "S2"}] in done["posted"]
        back = draw([S2], opened=["S2"], extra="opAskNewCode('S2'); opAskNewCode(null);")
        assert "Make a new pairing code?" not in text(back["body"]) and "Change pairing code…" in text(back["body"]) and "Make a new pairing code…" not in text(back["body"])
        # one button: it opens the typed-code box, and the box offers to make a new one (the same question first)
        box = draw([S2], opened=["S2"], extra="opToggleSetCode('S2');")["body"]
        assert "Update code" in text(box) and "Make a new one for me" in text(box) and box.count("opToggleSetCode('S2')") >= 2
        assert "opAskNewCode('S2')" in box and "opCNewCode" not in box.split("Make a new one for me")[0].split("Update code")[0]

    def test_a_pc_with_nothing_yet_says_so(self):
        assert "None yet. Scroll down to Add a device." in text(draw([])["body"])


class TestPolling:
    def test_it_polls_fast_only_while_an_opened_courier_pc_is_busy(self):
        quiet = server("S2", report([prog("ollama", "Ollama", "1", models=[model("m")])]))
        for st, opened, want in ((S2, True, "true"), (S2, False, "false"), (quiet, True, "false")):
            src = HARNESS + HELPERS + other_pcs_ui.OTHER_PCS_JS + f"\nopState = {json.dumps(state([st]))}; opPcOpen.S2 = {str(opened).lower()}; console.log(opBusyNow());"
            with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
                f.write(src)
            try:
                out = subprocess.run([NODE, f.name], capture_output=True, timeout=30).stdout.decode().strip()
            finally:
                os.unlink(f.name)
            assert out == want, (opened, want, out)


class TestTheRealPage:
    def test_the_proxys_page_carries_the_new_tab_script(self, test_client):
        html = test_client.get("/").text
        for needle in ("function opServerRow", "function opCourierBody", "function opModelRow", "id=\"paneOther\"", "Add a model running elsewhere (Advanced)"):
            assert needle in html, needle
        assert "MultiProxy Model Server</b> and double-click" not in html and "own AI server" not in html.replace("Own AI server", "")


class TestBackupCard:
    OPTS = [{"id": "claude-sonnet-5-5", "label": "claude-sonnet-5-5 (Claude)"}, {"id": "local/gemma-4-12b", "label": "local/gemma-4-12b (this device)"}]

    def card(self, backup=None, extra=""):
        st = state([S2])
        st["backup"] = backup or {"enabled": False, "model": "", "active": False}
        return run("opState = " + json.dumps(st) + "; opBackupOptions = " + json.dumps(self.OPTS) + "; " + extra)

    def test_the_words_and_where_it_sits(self):
        t = text(self.card()["body"])
        assert ("When a device doesn't answer Use a backup If a model on another device doesn't answer, this backup model answers that request instead. Chat and decisions only; voice isn't covered. "
                "Backup: claude-sonnet-5-5 (Claude) local/gemma-4-12b (this device)") in t
        assert "Covers every device" not in t and "every 30 seconds" not in t
        assert t.index("Other devices") < t.index("When a device doesn't answer") < t.index("Add a device")

    def test_the_switch_shows_its_state_and_the_picked_model_is_selected(self):
        on = self.card({"enabled": True, "model": "local/gemma-4-12b", "active": True})["body"]
        assert 'class="op-sw on"' in on and '<option value="local/gemma-4-12b" selected>' in on
        assert 'class="op-sw"' in self.card()["body"]

    def test_turning_it_on_picks_the_first_model_when_none_was_chosen_and_keeps_a_chosen_one(self):
        r = self.card(extra="opToggleBackup();")
        assert ["/config/other-pcs/backup", {"enabled": True, "model": "claude-sonnet-5-5"}] in r["posted"]
        r = self.card({"enabled": False, "model": "local/gemma-4-12b", "active": False}, "opToggleBackup();")
        assert ["/config/other-pcs/backup", {"enabled": True, "model": "local/gemma-4-12b"}] in r["posted"]
        r = self.card({"enabled": True, "model": "local/gemma-4-12b", "active": True}, "opToggleBackup();")
        assert ["/config/other-pcs/backup", {"enabled": False, "model": "local/gemma-4-12b"}] in r["posted"]

    def test_picking_a_model_keeps_the_switch_as_it_is(self):
        r = self.card({"enabled": True, "model": "claude-sonnet-5-5", "active": True}, "opPickBackup('local/gemma-4-12b');")
        assert ["/config/other-pcs/backup", {"enabled": True, "model": "local/gemma-4-12b"}] in r["posted"]

    def test_a_pick_that_isnt_ready_any_more_is_still_shown_and_says_so(self):
        h = self.card({"enabled": True, "model": "gemini/gone", "active": True})["body"]
        assert "gemini/gone not ready" in text(h)

    def test_a_covered_pc_says_so_under_its_row_even_when_closed(self):
        covered = dict(S2, online=False, coveredBy="claude-sonnet-5-5")
        h = draw([covered])["body"]
        assert "Covered by claude-sonnet-5-5 until it's back" in text(h)
        assert "Covered by" not in text(draw([S2])["body"])


class TestProblemLineAndLog:
    def test_a_problem_shows_as_one_muted_line_under_the_row_even_when_closed(self):
        row = dict(S2, problem={"program": "Ollama", "message": "Ollama failed to launch. Try starting it again from the Other devices tab.", "agoSeconds": 180})
        t = text(draw([row])["body"])
        assert "Device needs a look · Ollama failed to launch. Try starting it again from the Other devices tab. Try restarting it on that device." in t
        assert "failed to launch" not in text(draw([S2])["body"]), "no problem, no line"

    def test_an_opened_courier_pc_has_a_log_button_and_a_plain_pc_does_not(self):
        assert "opOpenLog('S2')" in draw([S2], opened=["S2"])["body"]
        assert "opOpenLog" not in draw([dict(S2, kind="openai", report=None)], opened=["S2"])["body"]

    def test_the_log_panel_shows_the_lines_newest_at_the_bottom_with_refresh_copy_close(self):
        r = run("opState = " + json.dumps(state([S2])) + "; opLog = { id: 'S2', lines: ['first', 'second <b>'], error: '', loading: false }; opLogDraw();")
        m = r["modal"]
        assert "Technical details for S2" in text(m)
        assert "first" in m and "second &lt;b&gt;" in m and m.index("first") < m.index("second"), "escaped, in order"
        assert all(w in text(m) for w in ("Refresh", "Copy", "Close")) and r["modalShown"] == "flex"

    def test_the_offline_message_and_the_empty_log_are_plain(self):
        r = run("opState = " + json.dumps(state([S2])) + "; opLog = { id: 'S2', lines: null, error: \"S2 is offline, so its details can't be read right now.\", loading: false }; opLogDraw();")
        assert "Couldn't read details · S2 is offline, so its details can't be read right now." in text(r["modal"])
        r = run("opState = " + json.dumps(state([S2])) + "; opLog = { id: 'S2', lines: [], error: '', loading: false }; opLogDraw();")
        assert "Nothing to show yet." in text(r["modal"])
        r = run("opState = " + json.dumps(state([S2])) + "; opLog = { id: 'S2', lines: null, error: '', loading: true }; opLogDraw();")
        assert "Reading details for S2…" in text(r["modal"])

    def test_close_hides_it(self):
        r = run("opState = " + json.dumps(state([S2])) + "; opLog = { id: 'S2', lines: ['x'], error: '', loading: false }; opLogDraw(); opCloseLog();")
        assert r["modal"] == "" and r["modalShown"] == "none"


class TestStopButton:
    def one(self, state_="ready", models=(), caps_off=(), extra=""):
        pr = prog("ollama", "Ollama", "0.12.3", state=state_, models=list(models))
        for c in caps_off:
            pr["capabilities"].pop(c, None)
        return draw([server("S2", report([pr]))], opened=["S2"], extra=extra)

    def test_a_running_program_has_stop_only_a_stopped_one_has_start(self):
        t = text(self.one()["body"])
        assert "Shut down" in t and "Shut down Ollama" not in t and "Restart" in t          # running: Restart and Shut down (#840)
        t = text(self.one("stopped")["body"])
        assert "Start" in t and "Start Ollama" not in t and "Shut down" not in t and "Restart" not in t

    def test_an_older_courier_without_the_ability_shows_no_stop_button(self):
        t = text(self.one(caps_off=("stop",))["body"])
        assert "Restart" in t and "Shut down" not in t

    def test_llama_cpp_has_no_stop(self):
        pr = prog("llamacpp", "llama.cpp", "b1", state="ready", models=[model("x")])
        assert "Shut down llama.cpp" not in text(draw([server("S2", report([pr]))], opened=["S2"])["body"])

    def test_with_models_loaded_it_stops_at_once_and_never_asks(self):
        loaded = [model("gemma4:12b", loaded=True, pct=100)]
        r = self.one(models=loaded, extra="opStop('S2', 'ollama');")
        assert ["/config/other-pcs/courier/action", {"id": "S2", "program": "ollama", "action": "stop", "model": ""}] in r["posted"]
        assert "Its loaded models will be unloaded" not in text(r["body"]) and "opDoStop" not in r["body"]

    def test_with_nothing_loaded_there_is_no_question(self):
        r = self.one(models=[model("gemma4:12b")], extra="opStop('S2', 'ollama');")
        assert ["/config/other-pcs/courier/action", {"id": "S2", "program": "ollama", "action": "stop", "model": ""}] in r["posted"]
        assert "Its loaded models" not in text(r["body"])

    def test_a_program_that_cant_be_stopped_says_why_on_its_line(self):
        pr = prog("ollama", "Ollama", "0.12.3")
        pr["stop_note"] = "Ollama is running as something Courier isn't allowed to stop (a Windows service, or set to restart itself). Close it on that device."
        assert "Couldn't stop program · Restart the other device to stop it." in text(draw([server("S2", report([pr]))], opened=["S2"])["body"])


def test_a_device_with_an_older_courier_says_so_and_a_current_one_says_nothing():
    old = dict(server("MSI", rep={"gpus": [], "courier": {"version": "1.0.0"}}), courierOlder=True, courierBuild=None)
    cur = dict(server("DEN", rep={"gpus": [], "courier": {"version": "1.0.0", "build": 1}}), courierOlder=False, courierBuild=1)
    t = text(draw([old, cur])["body"])
    assert "Courier needs update · Courier on MSI needs an update." in t          # (its link: test_courier_fix_link.py)
    assert "Courier on DEN needs an update" not in t
    assert "Courier on MSI needs an update" not in text(draw([dict(old, online=False)])["body"]), "an offline device says it is offline, not this"


class TestCardsLook:
    """The page as separate cards (mockup-other-devices-page.html, 2026-11-24)."""

    def test_three_cards_with_accent_headings_and_the_device_count(self):
        h = draw([S2, dict(S2, id="S3", name="S3")])["body"]
        for cid, head in (("opDevicesCard", "Other devices"), ("opBackupCard", "When a device doesn't answer"), ("opAddCard", "Add a device")):
            assert f'class="sk-card" id="{cid}"' in h and f'<h3 class="sk-ct">{head}' in h.replace("&#39;", "'").replace("\'", "'"), cid
        assert '<h3 class="sk-ct">Other devices</h3><span class="sk-count">2</span>' in h

    def test_the_layers_pill_counts_only_what_is_running(self):
        rep = report([prog("ollama", "Ollama", "1", state="ready", models=[]), prog("lmstudio", "LM Studio", "1", state="stopped", models=[]),
                      prog("ollama", "Kobold", "1", state="ready", installed=False, models=[])])
        t = text(draw([server("S2", rep)])["body"])
        assert "Running on S2 (1)" in t and "Ollama" in t and "Kobold" not in t.split("Running on")[1].split("Remove")[0]
        none = report([prog("lmstudio", "LM Studio", "1", state="stopped", models=[])])
        assert "Running on" not in text(draw([server("S2", none)])["body"])

    def test_the_layers_pill_is_keyboard_reachable_and_names_its_device(self):
        h = draw([S2])["body"]
        assert 'class="bm-svc" tabindex="0" aria-label="Running on S2 (' in h and 'role="tooltip"' in h

    def test_the_memory_and_disk_stats_are_small_tags_with_their_words_kept(self):
        t = text(draw([S2], opened=["S2"])["body"])
        assert "Graphics memory" in t and "System memory" in t and "Disk" in t
        assert ".op-stats span { display:inline-flex" in other_pcs_ui.OTHER_PCS_CSS and "tabular-nums" in other_pcs_ui.OTHER_PCS_CSS

    def test_service_buttons_use_the_short_words_and_plain_buttons(self):
        h = draw([S2], opened=["S2"])["body"]
        assert ">Shut down</button>" in h and '<button class="ghost" onclick="opSvcPower(' in h
        stopped = draw([server("S1", report([prog("lmstudio", "LM Studio", "0.4", state="stopped", models=[])]))], opened=["S1"])["body"]
        assert '<button class="primary" onclick="opCAct(\'S1\', \'lmstudio\', \'start\')">Start</button>' in stopped
        assert "Start LM Studio" not in text(stopped)

    def test_stopped_rows_are_dimmed_and_full_strength_on_hover(self):
        css = other_pcs_ui.OTHER_PCS_CSS
        assert ".op-prog:has(.op-dot.idle, .op-dot.none) { opacity:0.7" in css and ":hover" in css.split(".op-prog:has(.op-dot.idle, .op-dot.none) {")[1]

    def test_open_decisions_is_a_plain_button_and_uninstall_and_sign_out_are_muted(self):
        import decision_ui, claude_ui
        assert ">Open Decisions</button>" in decision_ui.DECISION_JS and ">Open Decisions</a>" not in decision_ui.DECISION_JS
        assert claude_ui.CLAUDE_JS.count("ghost lc-del") >= 2

    def test_the_footer_is_two_rows_and_the_models_folder_is_a_code_chip(self):
        bar = draw([S2], opened=["S2"])["body"].split('class="op-set"')[1]
        assert bar.count('class="op-line"') == 2
        first, second = bar.split('class="op-line"')[1:3]
        assert "<code>" in first and "Keep this device awake" in first and "Start with Windows" in first
        assert "Change pairing code…" in second and "Other VPN or Tailscale networks…" in second and second.index("Change pairing code") < second.index("Other VPN") < second.index("opOpenLog")

    def test_one_pairing_button_reaches_both_flows_and_the_confirm_words_are_unchanged(self):
        h = draw([S2], opened=["S2"])["body"]
        assert h.count("Change pairing code…") == 1 and "Make a new pairing code…" not in h
        box = draw([S2], opened=["S2"], extra="opToggleSetCode('S2');")
        assert "Make a new one for me" in text(box["body"]) and "Update code" in text(box["body"])
        ask = draw([S2], opened=["S2"], extra="opToggleSetCode('S2'); opAskNewCode('S2');")
        assert "Make a new pairing code? Your main PC will need the new code to reconnect." in text(ask["body"]) and ask["posted"] == []
        done = draw([S2], opened=["S2"], extra="opToggleSetCode('S2'); opAskNewCode('S2'); opCNewCode('S2', 'S2');")
        assert ["/config/other-pcs/courier/new-code", {"id": "S2"}] in done["posted"]

    def test_the_backup_switch_is_in_the_header_and_the_list_dims_while_it_is_off(self):
        st = state([S2])
        off = run("opState = " + json.dumps(dict(st, backup={"enabled": False, "model": "", "active": False})) + "; opBackupOptions = []; opRender();")["body"]
        assert off.index('aria-label="Use a backup"') < off.index("If a model on another device") and 'id="opBackupList"' in off and 'class="op-dim" id="opBackupList"' in off
        on = run("opState = " + json.dumps(dict(st, backup={"enabled": True, "model": "x", "active": True})) + "; opBackupOptions = []; opRender();")["body"]
        assert 'class="" id="opBackupList"' in on and 'aria-checked="true"' in on

    def test_add_a_device_has_the_solid_button_and_two_plain_buttons_no_links(self):
        h = draw([])["body"]
        add = h[h.index('id="opAddCard"'):]
        assert '<button class="primary" onclick="opAddNew()">Add a PC</button>' in add
        assert '<button class="ghost" onclick="opToggleForm(\'code\')">Have a code instead?</button>' in add
        assert '<button class="ghost" onclick="opToggleForm(\'own\')">Add a model running elsewhere (Advanced)</button>' in add
        assert 'class="lm-link" onclick="opToggleForm' not in add
