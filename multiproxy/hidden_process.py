"""The one way this program starts another program (2026-10-01).

Real problem (the director's laptop): a Courier runs with no console window (a tray icon), and on Windows every helper program it
started (nvidia-smi, tasklist, typeperf, lms, ollama...) got a console window of its own for a split second, so something flashed
on the screen every few seconds. Starting a program with CREATE_NO_WINDOW gives it no window at all.

So nothing in the Courier or MultiProxy calls `subprocess.run`, `subprocess.Popen` or `asyncio.create_subprocess_exec` directly:
they all go through `run`, `popen` and `create_subprocess_exec` here, which add the flag (and keep any flags the caller passes).
A test (tests/test_no_flashing_windows.py) fails if any module bypasses this, so a new call can't forget.
Only CREATE_NO_WINDOW is used, not a hidden start-up window, so a program that is meant to show its own window (LM Studio's
own app, the Courier's "This device is ready" window) still can.
"""
import asyncio
import os
import subprocess

CREATE_NO_WINDOW = 0x08000000
CREATE_NEW_CONSOLE = 0x00000010          # the one deliberate window: the tray's "Watch activity live" (Windows ignores NO_WINDOW beside it; checked 2026-11-05)


def _with_flags(kw: dict) -> dict:
    if os.name == "nt":
        kw = dict(kw)
        flags = int(kw.get("creationflags") or 0)
        kw["creationflags"] = flags if flags & CREATE_NEW_CONSOLE else flags | CREATE_NO_WINDOW          # a window the caller asked for is never mixed with "no window"
    return kw


def run(*args, **kwargs) -> "subprocess.CompletedProcess":
    return subprocess.run(*args, **_with_flags(kwargs))


def popen(*args, **kwargs) -> "subprocess.Popen":
    return subprocess.Popen(*args, **_with_flags(kwargs))


async def create_subprocess_exec(*args, **kwargs):
    return await asyncio.create_subprocess_exec(*args, **_with_flags(kwargs))


# ---- an engine ends with the program that started it (2026-12-03) ----
# Real problem (the director's second PC): the decision model ran twice. One copy had lost its parent: a Courier that ended (killed, crashed or replaced by an update)
# left its engine running, and the next Courier started another one beside it (2.7 GB of graphics memory each). On Windows every engine the Courier starts is put in one
# "job" that Windows closes when the Courier's process ends, whatever the way it ends, and closing it ends every program in it. The Courier switches this on at start
# (`TIE_ENGINES`); MultiProxy on the main device leaves it off (its own quit stops its engines).
TIE_ENGINES = False
_job = None


def _engine_job():
    global _job
    if _job is not None:
        return _job
    import ctypes
    from ctypes import wintypes

    class _Basic(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64), ("LimitFlags", wintypes.DWORD),
                    ("MinimumWorkingSetSize", ctypes.c_size_t), ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD)]

    class _Io(ctypes.Structure):
        _fields_ = [(n, ctypes.c_uint64) for n in ("ReadOperationCount", "WriteOperationCount", "OtherOperationCount", "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

    class _Extended(ctypes.Structure):
        _fields_ = [("BasicLimitInformation", _Basic), ("IoInfo", _Io), ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                    ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateJobObjectW.restype = wintypes.HANDLE
    k32.CreateJobObjectW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR)
    k32.SetInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)
    job = k32.CreateJobObjectW(None, None)
    if not job:
        return None
    info = _Extended()
    info.BasicLimitInformation.LimitFlags = 0x2000                 # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not k32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)):          # 9: JobObjectExtendedLimitInformation
        k32.CloseHandle(job)
        return None
    _job = (k32, job)                                                  # (the handle is kept open for as long as this program runs: closing it is what ends the engines)
    return _job


def tie_to_this_process(proc) -> bool:
    """Windows, with TIE_ENGINES on: put a just-started engine in the job that ends with this program. True when it was put there. Never raises."""
    if os.name != "nt" or not TIE_ENGINES or proc is None:
        return False
    try:
        import ctypes
        from ctypes import wintypes
        j = _engine_job()
        if j is None:
            return False
        k32, job = j
        k32.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
        return bool(k32.AssignProcessToJobObject(job, int(proc._handle)))
    except Exception:
        return False
