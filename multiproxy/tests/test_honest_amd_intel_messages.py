"""Two honest messages on AMD and Intel cards (2026-11-21): the memory guard's switch and Decisions on Automatic. Stand-in cards only."""
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

import decision_engine as de
import decision_ui
import gpu_guard as gg
import settings_ui
from local_models import GpuInfo
from tests.decision_helpers import hardware

NODE = shutil.which("node")
SAY = "Memory guard inactive · Guard can't read this card, so it isn't protecting your graphics memory."
AMD, INTEL, NVIDIA = GpuInfo("AMD Radeon RX 7800 XT", 16384, "amd"), GpuInfo("Intel Arc A770", 16384, "intel"), GpuInfo("NVIDIA GeForce RTX 5090", 32768, "nvidia")


# ---- the guard -------------------------------------------------------------------------------------------------------------------------------
def test_the_guard_reads_nvidia_only_and_says_so_for_other_makes():
    assert gg.WORDS["unreadable"] == SAY
    assert gg.can_read(NVIDIA) and gg.can_read(None) and gg.can_read(None, [])
    assert not gg.can_read(AMD, []) and not gg.can_read(INTEL, [INTEL])
    assert gg.can_read(AMD, [AMD, NVIDIA]), "a mixed PC has an NVIDIA card the guard can read"


@pytest.mark.parametrize("gpu, readable", [(AMD, False), (INTEL, False), (NVIDIA, True), (None, True)])
def test_the_settings_answer_follows_the_card(proxy_module, test_client, monkeypatch, gpu, readable):
    monkeypatch.setattr(proxy_module.local_svc, "_gpu", gpu, raising=False)
    monkeypatch.setattr(proxy_module.gpu_choice, "cached_cards", lambda *a, **k: [gpu] if gpu else [])
    s = test_client.get("/config/settings").json()
    assert s["graphicsGuardReadable"] is readable
    assert s["graphicsGuard"] is readable, "never 'On' when it cannot read the card"
    assert s["graphicsGuardWords"]["unreadable"] == SAY
    assert proxy_module._load_config().get("graphics_guard") is not False, "the saved choice is not touched"


NODE_RUN = r"""
const esc = s => String(s);
let stNoteCalls = 0; const stNote = () => '';
function stToggle(key, on, title, hint, disabled) { return '<toggle ' + key + ' on=' + on + ' disabled=' + !!disabled + '>'; }
%(js)s
const s = %(s)s;
let h = '';
%(piece)s
console.log(JSON.stringify({ h }));
"""


def _piece():
    js = settings_ui.__dict__.get("JS") or settings_ui.SETTINGS_JS
    a = js.index("  if (s.graphicsGuardWords)")
    b = js.index("  // ---- Fixing AI replies")
    return js[a:b]


@pytest.mark.skipif(NODE is None, reason="Node isn't installed")
@pytest.mark.parametrize("readable, expect_on, line", [(False, "on=false disabled=true", True), (True, "on=true disabled=false", False)])
def test_the_switch_shows_not_available_with_one_warning_line_only_when_it_cannot_read(readable, expect_on, line):
    s = {"graphicsGuard": readable, "graphicsGuardReadable": readable, "graphicsGuardWords": {"title": "T", "hint": "H", "unreadable": SAY}}
    src = NODE_RUN % {"js": "", "s": json.dumps(s), "piece": _piece()}
    f = Path(tempfile.mkdtemp(prefix="guard-ui-")) / "run.js"
    f.write_text(src, encoding="utf-8")
    try:
        r = subprocess.run([NODE, str(f)], capture_output=True, text=True, timeout=30, encoding="utf-8")
    finally:
        shutil.rmtree(f.parent, ignore_errors=True)
    assert r.returncode == 0, r.stderr
    h = json.loads(r.stdout.strip().splitlines()[-1])["h"]
    one = '<b class="mp-wl-lead">Memory guard inactive</b>' in h and "Guard can't read this card" in h and h.count('class="mp-wl ') == 1          # (the shared warning line)
    assert expect_on in h and (one if line else ("Memory guard inactive" not in h)), h


# ---- Decisions on Automatic ------------------------------------------------------------------------------------------------------------------
NEED = int(3.1 * de.GIB)
READ_FAIL = "MultiProxy can't read this card's free memory, so it runs on system memory. Choose Graphics card to use the card."


@pytest.mark.parametrize("vendor", ["amd", "intel", "nvidia"])
def test_when_free_memory_cannot_be_read_the_reason_says_so(vendor):
    mode, why = de.choose_run_on("automatic", hardware(free_vram_gb=None, vendor=vendor), NEED)
    assert (mode, why) == ("cpu", READ_FAIL)
    assert "leave your graphics card free" not in why


def test_every_other_reason_and_the_choice_itself_are_unchanged():
    assert de.choose_run_on("automatic", hardware(free_vram_gb=10), NEED)[0] == "gpu"
    assert de.choose_run_on("automatic", hardware(free_vram_gb=10), NEED)[1] == "10.0 GB of graphics memory is free. You have room to spare." or "room to spare" in de.choose_run_on("automatic", hardware(free_vram_gb=10), NEED)[1]
    assert de.choose_run_on("automatic", hardware(free_vram_gb=4.0), NEED) == ("cpu", "Running on system memory (the graphics card is too full).")
    assert de.choose_run_on("gpu", hardware(free_vram_gb=None, vendor="amd"), NEED) == ("gpu", "You chose the graphics card.")
    assert de.choose_run_on("cpu", hardware(free_vram_gb=None, vendor="amd"), NEED) == ("cpu", "You chose system memory.")
    assert de.choose_run_on("automatic", hardware(gpu=False), NEED) == ("cpu", "Running on system memory (no graphics card found).")


def test_the_choice_is_still_called_graphics_card_on_the_screen():
    assert "['gpu', 'Graphics card']" in decision_ui.DECISION_JS
