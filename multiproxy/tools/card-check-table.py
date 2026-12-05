#!/usr/bin/env python3
"""Reads many `multiproxy-card-check.txt` files (what the card check kit writes) and makes the coverage and speed table for docs/HARDWARE-SUPPORT.md: one row per card and system,
with how many reports it is built from. Timings are the range over those reports ("1.2 to 1.6"), never an average of different PCs.

  py tools/card-check-table.py results-folder-or-files... [--out table.md]
"""
import argparse
import re
import sys
from pathlib import Path


def parse(text: str) -> dict:
    r = {"checks": [], "speed": {}}
    m = re.search(r"^Card: (.+?)(   \[STAND-IN.*)?$", text, re.M)
    r["card"] = m.group(1).strip() if m else "(no card)"
    r["stand_in"] = bool(m and m.group(2))
    r["maker"] = (re.search(r"^Maker: (\w+)( \(integrated\))?", text, re.M) or [None, "", ""])[1]
    r["integrated"] = bool(re.search(r"^Maker: \w+ \(integrated\)", text, re.M))
    r["memory_mb"] = int((re.search(r"^Memory: (\d+) MB", text, re.M) or [None, 0])[1] or 0)
    r["driver"] = (re.search(r"^Driver: (\S+)", text, re.M) or [None, ""])[1]
    r["os"] = ((re.search(r"^System: (\w+)", text, re.M) or [None, "?"])[1])
    r["path"] = (re.search(r"^How the test programs were run: (\w+)", text, re.M) or [None, ""])[1]
    r["voice_build"] = (re.search(r"^Voice build MultiProxy would choose: (.+)$", text, re.M) or [None, ""])[1].strip()
    r["chat_engine"] = (re.search(r"^Chat engine MultiProxy would choose: (.+)$", text, re.M) or [None, ""])[1].strip()
    r["processor"] = (re.search(r"^Processor: (.+?) \(", text, re.M) or [None, ""])[1]
    for m in re.finditer(r"^\[(pass|fail|skipped)\] (.+?)(?: - (.*))?$", text, re.M):
        r["checks"].append((m.group(2), m.group(1), m.group(3) or ""))
    m = re.search(r"^Decision model answer: ([\d.]+) s", text, re.M)
    if m:
        r["speed"]["decision_s"] = float(m.group(1))
    for m in re.finditer(r"^(MOSS-TTS Nano|Pocket TTS): median ([\d.]+)x, worst line ([\d.]+)x", text, re.M):
        r["speed"][m.group(1)] = float(m.group(2))
    m = re.search(r"^Speech to text: a ([\d.]+) s clip in ([\d.]+) s", text, re.M)
    if m:
        r["speed"]["stt_s"] = float(m.group(2))
    return r


def rng(values, digits=2) -> str:
    v = [x for x in values if x is not None]
    if not v:
        return "-"
    lo, hi = min(v), max(v)
    return f"{lo:.{digits}f}" if lo == hi else f"{lo:.{digits}f} to {hi:.{digits}f}"


def table(reports: list) -> str:
    groups = {}
    for r in reports:
        groups.setdefault((r["card"], r["os"]), []).append(r)
    head = ("| Card | Memory (MB) | System | Driver | Reports | How run | Voice build | Chat engine | Checks passed | Failed | MOSS Nano speed | Pocket TTS speed | Decision answer (s) | Speech to text (s) |\n"
            "| :-- | --: | :-- | :-- | --: | :-- | :-- | :-- | :-- | :-- | --: | --: | --: | --: |\n")
    rows = []
    for (card, osn), rs in sorted(groups.items()):
        passed = [sum(1 for c in r["checks"] if c[1] == "pass") for r in rs]
        total = [sum(1 for c in r["checks"] if c[1] != "skipped") for r in rs]
        failed = sorted({c[0] for r in rs for c in r["checks"] if c[1] == "fail"})
        mem = max(r["memory_mb"] for r in rs)
        rows.append("| {card} | {mem} | {os} | {drv} | {n}{si} | {path} | {vb} | {ce} | {p} | {f} | {m} | {pk} | {d} | {s} |".format(
            card=card + (" (integrated)" if rs[0]["integrated"] else ""), mem=mem or "-", os=osn, drv=", ".join(sorted({r["driver"] for r in rs if r["driver"]})) or "-", n=len(rs),
            si=" (stand-in)" if any(r["stand_in"] for r in rs) else "", path=", ".join(sorted({r["path"] for r in rs})), vb=", ".join(sorted({r["voice_build"] for r in rs})),
            ce=", ".join(sorted({r["chat_engine"] for r in rs})), p=f"{min(passed)} of {max(total)}" if len(rs) == 1 else f"{min(passed)} to {max(passed)} of {max(total)}",
            f="; ".join(failed) or "none", m=rng([r["speed"].get("MOSS-TTS Nano") for r in rs]), pk=rng([r["speed"].get("Pocket TTS") for r in rs]),
            d=rng([r["speed"].get("decision_s") for r in rs]), s=rng([r["speed"].get("stt_s") for r in rs])))
    note = ("\nSpeed is the time to make a line divided by the length of the speech (under 1.0 keeps up); each cell is the range over the reports in that row, labelled with their number. "
            "Reports run with a forced path (processor, Vulkan) are different rows' worth of information: the `How run` column says which.\n")
    return head + "\n".join(rows) + "\n" + note


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("inputs", nargs="+")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    files = []
    for i in a.inputs:
        p = Path(i)
        files += sorted(p.glob("*.txt")) if p.is_dir() else [p]
    reports = [parse(f.read_text(encoding="utf-8", errors="replace")) for f in files if f.is_file()]
    out = table(reports) if reports else "No results found.\n"
    if a.out:
        Path(a.out).write_text(out, encoding="utf-8")
    else:
        sys.stdout.write(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
