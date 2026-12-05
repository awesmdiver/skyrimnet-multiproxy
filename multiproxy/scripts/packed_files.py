"""What may go into a package: the one check every build uses (installer/build.py, scripts/build_linux_packages.py, scripts/build_courier_package.py).

A build never packs "whatever is in that folder". It names the files, and anything else fails the build or is left behind:

  * The bundled Python is saved between builds, so it can pick up files after it was made (running its python.exe writes compiled files beside everything it imports).
    The build writes down every file right after making the copy (`snapshot`), copies ONLY those into a staged folder (`copy_listed`), and checks the staged folder
    again just before packing it (`check_folder`). Nothing is deleted from the saved copy.
  * Archives are checked after they are written (`check_names`).
"""
import hashlib
import shutil
from pathlib import Path, PurePosixPath

SHOWN = 12          # how many names a message lists before "and N more"


class Refused(Exception):
    """A plain reason the package may not be made."""


def is_compiled(name: str) -> bool:
    """A compiled Python file or its folder. No package ever holds one."""
    p = PurePosixPath(name.replace("\\", "/"))
    return p.suffix.lower() in (".pyc", ".pyo") or "__pycache__" in p.parts


def listed(names) -> str:
    names = sorted(names)
    return ", ".join(names[:SHOWN]) + (f" and {len(names) - SHOWN} more" if len(names) > SHOWN else "")


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def files_in(folder: Path) -> set:
    """Every file under `folder`, as names relative to it with forward slashes."""
    return {p.relative_to(folder).as_posix() for p in Path(folder).rglob("*") if p.is_file()}


def snapshot(folder: Path) -> dict:
    """{name: SHA-256} of every file under `folder`."""
    return {n: sha256_of(Path(folder) / n) for n in sorted(files_in(folder))}


def missing_or_changed(folder: Path, expected: dict) -> list:
    """The names in `expected` ({name: SHA-256}) that `folder` no longer holds unchanged."""
    return sorted(n for n, h in expected.items() if not (Path(folder) / n).is_file() or sha256_of(Path(folder) / n) != h)


def copy_listed(source: Path, dest: Path, expected: dict) -> list:
    """Copy exactly the `expected` files from `source` into `dest` (which must not exist yet). Returns the names `source` holds beyond those: they are left where they are."""
    dest = Path(dest)
    dest.mkdir(parents=True)
    for n in expected:
        (dest / n).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(Path(source) / n, dest / n)
    return sorted(files_in(source) - set(expected))


def check_names(found, expected, what: str) -> None:
    """Fails, naming the files, unless `found` is exactly `expected` and none of it is compiled Python."""
    found, expected = set(found), set(expected)
    bad = (found - expected) | {n for n in found if is_compiled(n)}
    if bad:
        raise Refused(f"{what} holds files that should not be there: {listed(bad)}")
    if expected - found:
        raise Refused(f"{what} is missing files: {listed(expected - found)}")


def check_folder(folder: Path, expected, what: str) -> None:
    """`check_names` for a folder; when `expected` is {name: SHA-256}, the contents have to match too."""
    check_names(files_in(folder), expected, what)
    if isinstance(expected, dict):
        changed = missing_or_changed(folder, expected)
        if changed:
            raise Refused(f"{what} holds changed files: {listed(changed)}")
