"""A test run must not reach the real Windows startup list (tests/startup_stand_in/sitecustomize.py). Every check here looks for the guard BEFORE it touches anything,
so a broken guard fails the test instead of changing the PC."""
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

import courier_system as cs

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent
windows = pytest.mark.skipif(sys.platform != "win32", reason="the Windows registry")
NAME = "MultiProxy guard check"          # (not a name either program uses)


def stand_in_value(key):
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, f"{os.environ['MULTIPROXY_TEST_STARTUP_KEY']}\\HKCU\\{key}") as k:
            return winreg.QueryValueEx(k, NAME)[0]
    except FileNotFoundError:
        return None


def assert_guarded():
    import winreg
    assert getattr(winreg, "_mp_startup_stand_in", False), "no stand-in for the startup list in this test run: nothing was touched"


@windows
def test_the_programs_own_code_writes_the_stand_in_not_the_real_list():
    assert_guarded()
    import winreg
    entry = cs.StartWithWindows("cmd", name=NAME)          # (the real winreg, as the programs use it)
    assert entry.keep_on() and stand_in_value(cs.RUN_KEY) == "cmd"
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, cs.APPROVED_KEY, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, NAME, 0, winreg.REG_BINARY, bytes([3]) + bytes(11))
    assert stand_in_value(cs.APPROVED_KEY) and not entry.is_on()
    assert entry.set(False) and stand_in_value(cs.RUN_KEY) is None


@windows
def test_a_program_a_test_starts_gets_the_stand_in_too_from_a_venv_as_well(tmp_path):
    assert_guarded()
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(tmp_path / "venv")], check=True, capture_output=True, timeout=120)
    code = ("import sys, winreg\n"
            "if not getattr(winreg, '_mp_startup_stand_in', False):\n    sys.exit('no stand-in: nothing was touched')\n"
            f"sys.path.insert(0, {str(ROOT)!r})\n"
            "import courier_system as cs\n"
            f"assert cs.StartWithWindows('child', name={NAME!r}).set(True)\n")
    r = subprocess.run([str(tmp_path / "venv" / "Scripts" / "python.exe"), "-c", code], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    assert stand_in_value(cs.RUN_KEY) == "child"


@windows
def test_a_way_round_the_stand_in_is_refused():
    assert_guarded()
    import winreg
    real_open = winreg.OpenKey.__closure__[winreg.OpenKey.__code__.co_freevars.index("real")].cell_contents          # the function the guard wraps
    assert real_open.__module__ == "winreg"
    with pytest.raises(RuntimeError, match="real Windows startup list"):
        real_open(winreg.HKEY_CURRENT_USER, cs.RUN_KEY + "\\MultiProxy-guard-check")          # (a key that does not exist: nothing is read either way)


# Programs started this way do not load the stand-in. These files do it for programs that never touch the startup list.
ISOLATED_OK = {"test_courier_update.py", "test_courier_update_sender.py", "test_courier_updater.py",          # courier_updater.py, with a stand-in Courier
               "test_linux_packages.py"}                                                                       # multiproxy_cli.py: port and address


def test_no_test_starts_a_program_that_would_skip_the_stand_in():
    isolated, replaced = [], []
    for f in sorted(TESTS.glob("*.py")):
        if f.name in ("conftest.py", Path(__file__).name):
            continue
        text = f.read_text(encoding="utf-8")
        if f.name not in ISOLATED_OK and re.search(r"""sys\.executable,\s*["']-[IES]["']""", text):
            isolated.append(f.name)
        replaced += [f"{f.name}: {line.strip()}" for line in text.splitlines() if re.search(r"""["']PYTHONPATH["']\s*[:\]]|PYTHONPATH=""", line) and "STARTUP_STAND_IN" not in line]
    assert not isolated, f"-I, -E and -S skip the startup list's stand-in (tests/startup_stand_in): {isolated}"
    assert not replaced, f"PYTHONPATH must keep the startup list's stand-in (STARTUP_STAND_IN): {replaced}"
