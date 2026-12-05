"""Where the tests' temporary files go, and the clean-up after a run (2026-12-04).

The real case: the suite wrote about 55 GB of fake model files into Windows' temp folder on C: in one afternoon and never removed
them; C: had 15 GB left. Now every test's temp files go to ONE folder per run:

* `MULTIPROXY_TEST_TMP` when it is set, otherwise `.test-tmp\\` inside the checkout being tested (gitignored), so it sits on the
  same drive as the code and works on anyone's PC;
* one subfolder per run (`run-<time>-<pid>`), set as `tempfile.tempdir` and as TMP / TEMP / TMPDIR (so programs a test starts
  follow it) before anything makes a temp file; pytest's own `--basetemp` goes inside it too;
* at the end the run's folder is removed; a failed run's folder is kept (for looking at) until a later run fails or starts.
  Only the most recent failed run's folder is ever kept. Leftovers of runs that are no longer running are removed at the start.

`start_tracking_programs()` remembers every program a test starts (subprocess.Popen, which asyncio's subprocesses use too);
`stop_leftover_programs()` stops the ones still running at the end of the run, with their own children, and nothing else.
"""
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

CHECKOUT = Path(__file__).resolve().parent.parent
FAILED_MARK = "FAILED-RUN"                 # a file in a run's folder: that run failed, keep it for looking at
ORIGINAL_TEMP = os.environ.get("TEMP") or os.environ.get("TMP") or ""          # Windows' own temp folder, before this run moved it (for the guard test)
ORIGINAL_LOCALAPPDATA = os.environ.get("LOCALAPPDATA", "")
CHOSEN_BY_ENV = bool(os.environ.get("MULTIPROXY_TEST_TMP"))

ROOT: Path = Path()
RUN: Path = Path()


def _pid_running(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        k = ctypes.WinDLL("kernel32")          # (its own copy: the argument types set here never change the program's shared one)
        k.OpenProcess.restype = ctypes.c_void_p
        k.CloseHandle.argtypes = [ctypes.c_void_p]
        k.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        h = k.OpenProcess(0x1000, False, pid)          # PROCESS_QUERY_LIMITED_INFORMATION; never os.kill(pid, 0) on Windows (it ends the program)
        if not h:
            return False
        try:
            code = ctypes.c_ulong()
            return bool(k.GetExitCodeProcess(h, ctypes.byref(code))) and code.value == 259          # STILL_ACTIVE
        finally:
            k.CloseHandle(h)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _pid_of(folder: Path) -> int:
    try:
        return int(folder.name.rsplit("-", 1)[1])
    except (IndexError, ValueError):
        return 0


def _remove(folder: Path) -> None:
    def again(func, path, _exc):
        try:
            os.chmod(path, stat.S_IWRITE)          # a read-only file (git objects, an extracted archive) can't be removed on Windows otherwise
            func(path)
        except OSError:
            pass                                   # in use by a program that is still running: the next run removes it
    shutil.rmtree(folder, onerror=again) if sys.version_info < (3, 12) else shutil.rmtree(folder, onexc=again)


def _leftovers(keep_failed: bool):
    """Run folders whose run has ended (not this run's, and not one still running in another terminal)."""
    gone = [f for f in ROOT.glob("run-*") if f.is_dir() and f != RUN and not _pid_running(_pid_of(f))]
    failed = sorted((f for f in gone if (f / FAILED_MARK).exists()), key=lambda f: f.stat().st_mtime)
    keep = failed[-1:] if keep_failed else []
    return [f for f in gone if f not in keep]


def set_up() -> Path:
    """Make this run's temp folder and point everything at it. Called first thing in conftest.py, before any temp file is made."""
    global ROOT, RUN
    if RUN.name:
        return RUN          # already set up: conftest.py is loaded a second time when a test imports it as tests.conftest (a new folder mid-run broke the Node page tests)
    ROOT = Path(os.environ.get("MULTIPROXY_TEST_TMP") or CHECKOUT / ".test-tmp").resolve()
    ROOT.mkdir(parents=True, exist_ok=True)
    RUN = ROOT / f"run-{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}"
    RUN.mkdir(parents=True, exist_ok=True)
    for f in _leftovers(keep_failed=True):
        _remove(f)
    _remove_outside_runs(this_run_too=False)
    for name in ("TMP", "TEMP", "TMPDIR"):
        os.environ[name] = str(RUN)
    tempfile.tempdir = str(RUN)
    return RUN


def finish(failed: bool) -> None:
    """End of the run: a passed run's folder goes; a failed one stays (and only the newest failed one is kept)."""
    if not RUN.name:
        return
    _remove_outside_runs(this_run_too=True)          # (outside every repository, so never kept for looking at: it holds nothing but a test's scratch key)
    if failed:
        try:
            (RUN / FAILED_MARK).write_text("This test run failed; its temp files are kept until a later run.\n", encoding="utf-8")
        except OSError:
            pass
        for f in _leftovers(keep_failed=False):
            _remove(f)
    else:
        _remove(RUN)


def folder_size(path: Path) -> int:
    total = 0
    for dirpath, _dirs, files in os.walk(path):
        for n in files:
            try:
                total += os.path.getsize(os.path.join(dirpath, n))
            except OSError:
                pass
    return total


# ---- programs a test started -----------------------------------------------------------------------------------------------------
_STARTED: list = []
_real_init = subprocess.Popen.__init__


def _tracking_init(self, *args, **kwargs):
    _real_init(self, *args, **kwargs)
    _STARTED.append(self)          # (held, so Windows keeps its process id for it: the id stopped at the end is always this program's)


def start_tracking_programs() -> None:
    subprocess.Popen.__init__ = _tracking_init


def stop_leftover_programs() -> list:
    """Stop every program a test started that is still running, with its own children. Returns their process ids."""
    stopped = []
    for p in list(_STARTED):
        try:
            if p.poll() is not None:
                continue
        except Exception:
            continue
        stopped.append(p.pid)
        try:
            if os.name == "nt":
                _real_run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True, timeout=20,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            else:
                p.kill()
            p.wait(timeout=10)
        except Exception:
            pass
    _STARTED.clear()
    return stopped


def _real_run(args, **kw):
    """subprocess.run without being tracked (taskkill itself)."""
    subprocess.Popen.__init__ = _real_init
    try:
        return subprocess.run(args, **kw)
    finally:
        subprocess.Popen.__init__ = _tracking_init


# ---- fake model files stay small ------------------------------------------------------------------------------------------------------
# A model file is anything over courier_models.MIN_MODEL_BYTES (50 MB), so the model tests used to write 60-100 MB stand-ins, many per
# test. Those tests now count in FAKE_MB (1 KB) and the `small_fake_models` fixture (conftest.py) lowers the limit to 50 * FAKE_MB, so
# every "60 MB model" is 60 KB. (Sparse files alone did not help: on the director's PC any read of one fills it in completely.)
FAKE_MB = 1024


# ---- model-sized files that take no room ---------------------------------------------------------------------------------------------
def sized_file(path, size: int, head: bytes = b"") -> Path:
    """A file that reports `size` bytes (a stand-in for a model or an archive) but takes almost no disk room: sparse on Windows
    (NTFS), and a plain truncate elsewhere (Linux and macOS make that sparse already). Only `head` is real data."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        if os.name == "nt":
            _make_sparse(f)
        if head:
            f.write(head)
        f.truncate(size)
    return path


def _make_sparse(f) -> None:
    try:
        import ctypes
        import msvcrt
        from ctypes import wintypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                                      ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]          # (declared: a 64-bit handle is cut short otherwise and nothing happens)
        k.DeviceIoControl.restype = wintypes.BOOL
        done = wintypes.DWORD()
        k.DeviceIoControl(msvcrt.get_osfhandle(f.fileno()), 0x000900C4, None, 0, None, 0, ctypes.byref(done), None)   # FSCTL_SET_SPARSE
    except Exception:
        pass                                       # a drive that can't hold sparse files (FAT): a normal file, as before


def size_on_disk(path) -> int:
    """How much of the drive a file really takes (for the tests that check sized_file)."""
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        high = wintypes.DWORD()
        fn = ctypes.WinDLL("kernel32").GetCompressedFileSizeW
        fn.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(wintypes.DWORD)]
        fn.restype = wintypes.DWORD
        low = fn(str(path), ctypes.byref(high))
        return (high.value << 32) + low
    return os.stat(path).st_blocks * 512


def _in_a_git_tree(path: Path) -> bool:
    return any((d / ".git").exists() for d in [path, *path.parents])


def _outside_base() -> Path:
    if not _in_a_git_tree(RUN):
        return RUN / "outside"
    top = CHECKOUT
    for d in CHECKOUT.parents:
        if (d / ".git").exists():
            top = d
    return top.parent / ".multiproxy-test-outside" / RUN.name


def _remove_outside_runs(this_run_too: bool) -> None:
    """The outside folders (outside_repos) of runs that have ended, and of this run at its end; the shared parent too once it is empty."""
    base = _outside_base()
    if base.parent.name != ".multiproxy-test-outside" or not base.parent.is_dir():
        return
    for f in base.parent.glob("run-*"):
        if (f == base and this_run_too) or (f != base and not _pid_running(_pid_of(f))):
            _remove(f)
    try:
        base.parent.rmdir()
    except OSError:
        pass


def outside_repos(name: str) -> Path:
    """A new, empty folder outside every git working tree, for a test of a tool that refuses repositories (the Courier's signing key must never be in one:
    scripts/sign_courier_package.py). The run's own folder is inside the checkout, so it can't be used (2026-12-04, regression top-up: every signing test
    stopped with "That folder is inside a repository" after the move off C:). It is MULTIPROXY_TEST_TMP's run folder when that is outside every repository,
    else `.multiproxy-test-outside` beside the outermost repository that holds the checkout, on the same drive. The caller removes it (remove_outside)."""
    base = _outside_base()
    base.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=f"{name[:40]}-", dir=base))


def remove_outside(folder: Path) -> None:
    """Remove a folder outside_repos() made, at the end of its test. A file still open then (the speed history a fixture points there) stays
    until finish() removes this run's outside folder, after the history is closed."""
    _remove(folder)
