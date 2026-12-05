"""A small DEV-ONLY command for unique NPC voices, part 1 (no screen, not part of the program's package). Read-only unless you say `restore`.

    python npc_voice_dev.py nearby                      who SkyrimNet says is near, and whether each one may be changed (and why not)
    python npc_voice_dev.py journal                     the operations MultiProxy has recorded
    python npc_voice_dev.py restore <op id>             put one NPC back exactly (asks before overwriting a later edit of yours)

Options: --dashboard http://127.0.0.1:8080 (this PC only), --folder <the npc-voices folder> (default: next to this file, `npc-voices`).
Making a voice and assigning it is `NpcVoiceSwapper.swap(...)` (called from the tests, and from a checked script for the one real run: it needs the voice engine running).
"""
import argparse
import asyncio
import json
import sys
from pathlib import Path

import npc_voice_swap as nvs
from skyrimnet_dashboard import DEFAULT_BASE, Dashboard, DashboardError


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("what", choices=("nearby", "journal", "restore"))
    ap.add_argument("op", nargs="?")
    ap.add_argument("--dashboard", default=DEFAULT_BASE)
    ap.add_argument("--folder", default=str(Path(__file__).resolve().parent / "npc-voices"))
    a = ap.parse_args(argv)
    try:
        dash = Dashboard(a.dashboard)
        swapper = nvs.NpcVoiceSwapper(dash, a.folder, None, None)
        if a.what == "journal":
            for op in swapper.journal.load()["ops"].values():
                print(op["id"], op.get("name"), op.get("state"), op.get("key"))
            return 0
        if a.what == "nearby":
            dash.check_compatible()
            for npc in dash.nearby():
                v = nvs.check_eligibility(dash, npc, None)
                print(f"{npc.name} ({npc.uuid}): " + ("can be given a designed voice" if v.eligible else "kept: " + v.reason))
            return 0
        if not a.op:
            print("Which operation? (see: journal)")
            return 2
        res = asyncio.run(swapper.restore(a.op, ask=lambda m: input(m + " [y/N] ").strip().lower() == "y"))
        print(res.state, *res.notes)
        return 0
    except DashboardError as e:
        print(e.message)
        return 1


if __name__ == "__main__":
    sys.exit(main())
