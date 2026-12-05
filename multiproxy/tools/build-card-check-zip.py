"""Packs the card check kit into one zip a player can download: py tools/build-card-check-zip.py [--out DIR]  ->  MultiProxy-card-check.zip
It rebuilds card-check-data.json first, so the downloads in the zip are the ones MultiProxy installs today."""
import argparse
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILES = ["card-check.bat", "card-check.py", "card-check-data.json", "card-check-README.txt"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "dist"))
    a = ap.parse_args(argv)
    subprocess.run([sys.executable, str(ROOT / "tools" / "build-card-check-data.py")], check=True, cwd=str(ROOT))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    dest = out / "MultiProxy-card-check.zip"
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        for f in FILES:
            z.write(ROOT / "tools" / f, f"MultiProxy-card-check/{f}")
    print("written", dest)
    return 0


if __name__ == "__main__":
    sys.exit(main())
