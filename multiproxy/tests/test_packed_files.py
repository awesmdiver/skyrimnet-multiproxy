"""No build packs a file that doesn't belong (scripts/packed_files.py), checked with planted leftovers in scratch folders."""
import importlib.util
import json
import shutil
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def load(rel, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ib = load("installer/build.py", "packed_ib")
blp = load("scripts/build_linux_packages.py", "packed_blp")
pf = ib.packed_files
LEFTOVER = "Lib/site-packages/aiohttp/__pycache__/web.cpython-314.pyc"


def put(folder: Path, name: str, data: bytes = b"x"):
    p = folder / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)


@pytest.fixture
def saved(tmp_path, monkeypatch):
    """A saved bundled Python as a real build leaves it (stand-in files), and how often it was built."""
    built = []

    def fake_build(name, dest):
        if dest.exists():
            shutil.rmtree(dest)
        for n in ("python.exe", f"python{ib.PY_TAG}.zip", "Lib/site-packages/aiohttp/web.py"):
            put(dest, n)
        put(dest, ib.RUNTIME_PIN_FILE, ib.runtime_pin().encode())
        built.append(dest)

    monkeypatch.setattr(ib, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(ib, "build_runtime", fake_build)
    return ib.runtime_for("courier"), built


def test_a_leftover_in_the_saved_python_is_left_behind_named_and_not_deleted(saved, tmp_path, capsys):
    runtime, built = saved
    put(runtime, LEFTOVER)
    put(runtime, "Lib/site-packages/stray.txt")
    assert ib.runtime_for("courier") == runtime and len(built) == 1
    staged = ib.stage_runtime(runtime, tmp_path / "stage-python")
    assert pf.files_in(staged) == set(ib.recorded_files(runtime)) and not (staged / LEFTOVER).exists()
    out = capsys.readouterr().out
    assert LEFTOVER in out and "stray.txt" in out
    assert (runtime / LEFTOVER).exists(), "nothing is deleted from the saved copy"
    assert not any("runtime-lists" in n for n in pf.files_in(runtime)), "the list is never packed"


@pytest.mark.parametrize("planted", [LEFTOVER, "Lib/site-packages/stray.txt"])
def test_the_guard_fails_the_build_on_a_planted_file_and_names_it(saved, tmp_path, planted):
    runtime, _ = saved
    staged = ib.stage_runtime(runtime, tmp_path / "stage-python")
    program = tmp_path / "stage"
    put(program, "courier.py")
    ib.check_stage(program, ["courier.py"], staged, runtime)
    for where in (staged, program):
        put(where, planted)
        with pytest.raises(ib.BuildError) as e:
            ib.check_stage(program, ["courier.py"], staged, runtime)
        assert planted in str(e.value) and "should not be there" in str(e.value)
        (where / planted).unlink()


def test_a_compiled_file_fails_even_when_it_is_on_the_list():
    with pytest.raises(pf.Refused) as e:
        pf.check_names(["a.pyc"], ["a.pyc"], "The package")
    assert "a.pyc" in str(e.value)


def test_missing_and_changed_files_fail_the_guard(saved, tmp_path):
    runtime, _ = saved
    staged = ib.stage_runtime(runtime, tmp_path / "stage-python")
    (staged / "python.exe").write_bytes(b"other")
    with pytest.raises(pf.Refused, match="changed files: python.exe"):
        pf.check_folder(staged, ib.recorded_files(runtime), "It")
    (staged / "python.exe").unlink()
    with pytest.raises(pf.Refused, match="missing files: python.exe"):
        pf.check_folder(staged, ib.recorded_files(runtime), "It")


@pytest.mark.parametrize("damage", ["changed", "gone", "no list"])
def test_a_saved_python_that_cannot_be_checked_is_built_again(saved, damage):
    runtime, built = saved
    if damage == "changed":
        (runtime / "Lib/site-packages/aiohttp/web.py").write_bytes(b"edited")
    elif damage == "gone":
        (runtime / "Lib/site-packages/aiohttp/web.py").unlink()
    else:
        ib.runtime_list(runtime).unlink()
    ib.runtime_for("courier")
    assert len(built) == 2 and ib.runtime_is_intact(runtime)


def test_a_stray_sound_clip_stops_the_build(tmp_path):
    folder = tmp_path / "voice-samples"
    shutil.copytree(ROOT / "voice-samples", folder)
    ib.check_sample_clips(folder)
    put(folder, "audio/trial_take.ogg")
    with pytest.raises(ib.BuildError, match="trial_take.ogg"):
        ib.check_sample_clips(folder)


def courier_update(tmp_path, change: str = "", crlf: bool = False) -> Path:
    """A zip holding this checkout's own Courier files with a manifest naming them (not signed: only the content check reads it)."""
    sources = {n: n for n in ib.courier_files.program()}
    sources.update(ib.courier_files.data())
    path = tmp_path / "update.zip"
    with zipfile.ZipFile(path, "w") as z:
        for n, src in sources.items():
            data = (ROOT / src).read_bytes().replace(b"\r\n", b"\n")
            if crlf:
                data = data.replace(b"\n", b"\r\n")
            z.writestr(n, data + (b"# older\n" if n == change else b""))
        z.writestr("manifest.json", json.dumps({"files": [{"name": n} for n in [*sources, ib.courier_files.STAMP_NAME]]}))
    return path


@pytest.mark.parametrize("crlf", [False, True])
def test_a_courier_update_made_from_this_code_passes_whatever_its_line_endings(tmp_path, crlf):
    ib.check_courier_files(courier_update(tmp_path, crlf=crlf))


def test_a_courier_update_with_the_right_number_but_older_code_stops_the_build(tmp_path):
    with pytest.raises(ib.BuildError) as e:
        ib.check_courier_files(courier_update(tmp_path, change="courier.py"))
    assert "courier.py" in str(e.value) and "move that file out of dist" in str(e.value)


def test_the_courier_zip_and_linux_packages_hold_exactly_their_lists(tmp_path):
    cp = load("scripts/build_courier_package.py", "packed_cp")
    names = cp.build(tmp_path / "c.zip")
    with zipfile.ZipFile(tmp_path / "c.zip") as z:
        assert sorted(z.namelist()) == sorted(names)
    assert blp.build("courier", tmp_path).is_file()
    assert not any(pf.is_compiled(d) for _, d in blp.collect("courier"))
