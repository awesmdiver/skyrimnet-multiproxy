"""installer/build.py stops when the Skyrim mod's code changed but MOD_NEEDED_VERSION / MOD_NEEDED_COMMIT weren't raised (2026-12-04)."""
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "installer"))
import build  # noqa: E402


def _repo(tmp_path: Path) -> tuple:
    """A throwaway git repo with one commit, its master as origin/master (no network)."""
    r = tmp_path / "mod"
    r.mkdir()
    git = lambda *a: subprocess.run(["git", "-C", str(r), *a], check=True, capture_output=True, text=True).stdout.strip()
    git("init", "-q", "-b", "master")
    (r / "a.txt").write_text("1")
    git("add", "a.txt")
    git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "one")
    head = git("rev-parse", "HEAD")
    git("update-ref", "refs/remotes/origin/master", head)
    return r, head


def _src(version: str, commit: str) -> str:
    return f'PROXY_VERSION = "5.0.1"\nMOD_NEEDED_VERSION = "{version}"\nMOD_NEEDED_COMMIT = "{commit}"\n'


def test_the_recorded_commit_passes(tmp_path):
    repo, head = _repo(tmp_path)
    assert build.check_mod_needed(_src("5.0.0", head), repo) == ("5.0.0", head)
    assert build.check_mod_needed(_src("5.0.0", head[:7]), repo)[0] == "5.0.0"


def test_a_mod_repo_that_moved_on_stops_the_build_and_says_what_to_set(tmp_path):
    repo, head = _repo(tmp_path)
    with pytest.raises(build.BuildError) as e:
        build.check_mod_needed(_src("5.0.0", "0123456789abcdef0123456789abcdef01234567"), repo)
    assert "Skyrim mod's code changed" in str(e.value) and head in str(e.value) and "MOD_NEEDED_VERSION" in str(e.value)


def test_no_value_or_no_repo_stops_the_build(tmp_path):
    repo, head = _repo(tmp_path)
    with pytest.raises(build.BuildError):
        build.check_mod_needed('PROXY_VERSION = "5.0.1"\n', repo)
    with pytest.raises(build.BuildError):
        build.check_mod_needed(_src("5.0.0", head), tmp_path / "nowhere")


def test_the_real_values_are_read_from_multiproxy_py():
    src = (Path(build.ROOT) / "multiproxy.py").read_text(encoding="utf-8")
    assert 'MOD_NEEDED_VERSION = "' in src and 'MOD_NEEDED_COMMIT = "' in src
