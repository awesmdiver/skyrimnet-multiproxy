"""Every button that stops a running service or program says "Shut down" (2026-11-20).

The rule: a button, menu item or tray line that stops a RUNNING SERVICE OR PROGRAM (a voice, a decision model, a chat model, an engine, MultiProxy itself) reads "Shut down" (or
"Shut down <program>"), never "Stop". "Stop" stays only where it means ending a test or a run (Stop benchmark, Stop and run, the clip player's Stop, the drive scan's Stop) and
"Cancel" stays for a download or install. If this test fails, a service button was given the word "Stop" again: use "Shut down".
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE_FILES = ["voice_ui.py", "decision_ui.py", "local_models_ui.py", "models_ui.py", "other_pcs_ui.py", "overview_ui.py", "lmstudio_ui.py", "multiproxy_tray.py"]
# The button words that stop a test, a play or a scan rather than a service: allowed to say Stop.
NOT_A_SERVICE = ("opScanStop", "■ Stop")


def test_no_service_button_says_stop():
    bad = []
    for name in PAGE_FILES:
        path = ROOT / name
        if not path.exists():
            continue
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if any(w in line for w in NOT_A_SERVICE):
                continue
            if re.search(r"""(>|'|")Stop( [A-Za-z]|<|'|")""", line) and not re.match(r'\s*(#|//|""")', line) and "Stopped" not in line:
                bad.append(f"{name}:{n}: {line.strip()[:140]}")
    assert not bad, "A service button says Stop: use \"Shut down\" instead.\n" + "\n".join(bad)
