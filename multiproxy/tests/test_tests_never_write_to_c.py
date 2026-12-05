"""The tests' temp files stay off Windows' temp folder on C: (2026-12-04: the suite had filled C: with about 55 GB of fake model
files). tests/scratch_space.py points every temp file at one folder per run, on the checkout's own drive; these checks fail
the run if that ever stops being true."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

import scratch_space as ss


def _inside(child, parent) -> bool:
    try:
        Path(os.path.normcase(os.path.abspath(child))).relative_to(Path(os.path.normcase(os.path.abspath(parent))))
        return True
    except ValueError:
        return False


def test_temp_files_go_to_this_runs_folder():
    assert _inside(tempfile.gettempdir(), ss.RUN), f"temp files go to {tempfile.gettempdir()}, not this run's folder {ss.RUN}"
    for name in ("TMP", "TEMP", "TMPDIR"):
        assert os.environ.get(name) == str(ss.RUN), f"{name} must send the programs a test starts to the same folder"


def test_never_under_windows_temp_folder_and_on_the_checkouts_drive():
    if ss.CHOSEN_BY_ENV:
        pytest.skip("MULTIPROXY_TEST_TMP chooses the folder on purpose")
    where = tempfile.gettempdir()
    for windows_temp in (ss.ORIGINAL_TEMP, os.path.join(ss.ORIGINAL_LOCALAPPDATA, "Temp") if ss.ORIGINAL_LOCALAPPDATA else ""):
        if windows_temp:
            assert not _inside(where, windows_temp), f"temp files are going to Windows' temp folder: {where}"
    assert os.path.splitdrive(os.path.abspath(where))[0].lower() == os.path.splitdrive(str(ss.CHECKOUT))[0].lower(), \
        f"temp files are on another drive than the code: {where}"


def test_pytests_own_temp_folders_are_inside_too(tmp_path):
    assert _inside(tmp_path, ss.RUN)


def test_a_child_program_uses_the_same_temp_folder():
    out = subprocess.run([sys.executable, "-c", "import tempfile; print(tempfile.gettempdir())"], capture_output=True, text=True, timeout=60).stdout.strip()
    assert _inside(out, ss.RUN), out


def test_a_model_sized_stand_in_takes_almost_no_room(tmp_path):
    f = ss.sized_file(tmp_path / "m.gguf", 60 * 1024 * 1024, b"GGUF")
    assert ss.size_on_disk(f) < 4 * 1024 * 1024, f"the fake model takes {ss.size_on_disk(f)} bytes of the drive"
    assert f.stat().st_size == 60 * 1024 * 1024
    f.unlink()          # (not read back: on some PCs any read fills a sparse file in completely, which is why the model tests use small files)


def test_old_runs_are_cleaned_and_only_the_newest_failed_run_is_kept(tmp_path, monkeypatch):
    root = tmp_path / "root"
    me = root / f"run-now-{os.getpid()}"
    passed_left, failed_old, failed_new = root / "run-a-0", root / "run-b-0", root / "run-c-0"          # (process id 0: not running)
    for f in (me, passed_left, failed_old, failed_new):
        f.mkdir(parents=True)
    (failed_old / ss.FAILED_MARK).write_text("x")
    (failed_new / ss.FAILED_MARK).write_text("x")
    os.utime(failed_old, (1, 1))
    monkeypatch.setattr(ss, "ROOT", root)
    monkeypatch.setattr(ss, "RUN", me)
    assert sorted(f.name for f in ss._leftovers(keep_failed=True)) == ["run-a-0", "run-b-0"]
    ss.finish(failed=True)
    assert sorted(f.name for f in root.iterdir()) == [me.name], "a failed run keeps only its own folder"
    assert (me / ss.FAILED_MARK).exists()
    ss.finish(failed=False)
    assert not me.exists(), "a passed run removes its folder"


def test_a_program_a_test_left_running_is_stopped_at_the_end(monkeypatch):
    monkeypatch.setattr(ss, "_STARTED", [])          # (only this check's own program: the run's real list is left alone)
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
    try:
        assert ss.stop_leftover_programs() == [p.pid]
        assert p.poll() is not None
    finally:
        if p.poll() is None:
            p.kill()
