"""No test run reaches the real Windows startup list (HKCU/HKLM ...\\Run and ...\\StartupApproved).

A Courier or MultiProxy that starts writes, removes or switches on its own startup entry, so a test that starts a real one changed the player's own PC. This file makes
every `winreg` call for those keys go to a throwaway key instead (HKCU\\Software\\MultiProxy-Test-Startup-<run>), and refuses anything that gets past that.

* In pytest: conftest.py loads it before anything else is imported.
* In every Python program a test starts (a venv's too): this folder is on PYTHONPATH, and Python imports a `sitecustomize` it finds there by itself.
  A program started with -I, -E or -S, or with PYTHONPATH replaced, does not: tests/test_real_startup_list_guard.py watches for tests doing that.

Not covered: PowerShell and installers. The only test script that reads the list (installer/prefill.ps1) is given its own key (-RunKey).
"""
import os
import sys

ENV = "MULTIPROXY_TEST_STARTUP_KEY"          # the stand-in's key under HKCU; the test run names it, so its programs share it
HERE = os.path.dirname(os.path.abspath(__file__))
PREFIX = "Software\\MultiProxy-Test-Startup-"
RUN_KEY = "Software\\Microsoft\\Windows\\CurrentVersion\\Run"
APPROVED_KEY = "Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\StartupApproved\\Run"
_REAL = tuple(k.lower() for k in (
    RUN_KEY, RUN_KEY + "Once", "Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\StartupApproved",
    "Software\\WOW6432Node\\Microsoft\\Windows\\CurrentVersion\\Run", "Software\\WOW6432Node\\Microsoft\\Windows\\CurrentVersion\\RunOnce"))


class RealStartupList(RuntimeError):
    """Not an OSError on purpose: the programs treat an OSError as "Windows said no" and carry on, which would hide this."""


def is_real(sub_key) -> bool:
    s = str(sub_key or "").strip("\\").lower()
    return any(s == k or s.startswith(k + "\\") for k in _REAL)


def root() -> str:
    """The stand-in's key. A name that is not ours is never used (it could point anywhere)."""
    named = os.environ.get(ENV, "")
    return named if named.startswith(PREFIX) and "\\" not in named[len(PREFIX):] else PREFIX + "unnamed"


def install() -> None:
    if sys.platform != "win32":
        return
    import winreg
    if getattr(winreg, "_mp_startup_stand_in", False):
        return
    low = 0xFFFFFFFF          # (the audit hook is given HKEY_CURRENT_USER as a negative number: compare the low 32 bits, which both forms share)
    hives = {winreg.HKEY_CURRENT_USER & low: "HKCU", winreg.HKEY_LOCAL_MACHINE & low: "HKLM"}
    create = winreg.CreateKey

    def moved(key, sub_key):
        if not (isinstance(key, int) and key & low in hives and is_real(sub_key)):
            return key, sub_key
        for standard in (RUN_KEY, APPROVED_KEY):          # (Windows always has these two: a program opens them without making them)
            winreg.CloseKey(create(winreg.HKEY_CURRENT_USER, f"{root()}\\HKCU\\{standard}"))
        return winreg.HKEY_CURRENT_USER, f"{root()}\\{hives[key & low]}\\{str(sub_key).strip(chr(92))}"

    def guarded(real):
        def call(key, sub_key, *args, **kwargs):
            return real(*moved(key, sub_key), *args, **kwargs)
        return call

    for name in ("OpenKey", "OpenKeyEx", "CreateKey", "CreateKeyEx", "DeleteKey", "DeleteKeyEx"):
        setattr(winreg, name, guarded(getattr(winreg, name)))

    def refuse(event, args):          # a way in that skipped the above (a function kept from before): stopped before Windows opens anything
        if event in ("winreg.OpenKey", "winreg.CreateKey", "winreg.DeleteKey") and isinstance(args[0], int) and args[0] & low in hives and is_real(args[1]):
            raise RealStartupList(f"A test reached the real Windows startup list ({args[1]}).")

    sys.addaudithook(refuse)
    winreg._mp_startup_stand_in = True


def remove(key: str) -> None:
    """Delete one stand-in key and everything under it. Only ever a key of ours."""
    if sys.platform != "win32" or not key.startswith(PREFIX):
        return
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
            children = [winreg.EnumKey(k, i) for i in range(winreg.QueryInfoKey(k)[0])]
        for child in children:
            remove(key + "\\" + child)
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key)
    except FileNotFoundError:
        pass


install()
