"""Is the SkyrimNet MultiProxy Skyrim mod running, and is it the right version? (2026-12-04)

The mod tells MultiProxy the game started (POST /local/skyrim/started, with its version). SkyrimNet talks to MultiProxy on its own. So:
  - SkyrimNet asked something in the last few minutes, but no mod has said the game started  -> "missing" (not installed, or too old to report)
  - a mod reported a version older than the one MultiProxy needs (MOD_NEEDED_VERSION)       -> "old" (its code is out of date)
  - SkyrimNet quiet, or the right mod reported                                              -> "" (nothing shown)
A second source (2026-12-04): the mod's file on disk (skyrim_mod_disk.py, Vortex's Data folder or Mod Organizer 2's mods), so it can warn before Skyrim starts; the game's
report wins while the game runs. See check().
The mod is given GRACE_S after SkyrimNet's first request of this run before "missing" is said: it reports when the game starts, normally before SkyrimNet's first request.

Shown as one warning line on the Voice tab (Ready voices' reserved line, ready_voices_ui.py) and the Overview (the SkyrimNet line, overview_ui.py). The Providers tab keeps its own lines.
Pure: the tests call check() with made-up times.
"""
import re
from typing import Optional

TALKING_S = 5 * 60        # SkyrimNet asked something this recently: the game is being played
GRACE_S = 60              # how long after SkyrimNet's first request this run the mod has to report in

# "missing" has two wordings, by whether Skyrim is running (director, 2026-12-04: "I don't have Skyrim running"): the file isn't on disk, or the game runs and the mod never reported in.
WORDS = {
    "missing": "⚠️ Mod not installed · The SkyrimNet MultiProxy mod isn't installed in your mod manager yet—some features won't work until you install or enable it in your mod manager and restart the game.",
    "missing_running": "⚠️ Mod not active · Skyrim is running, but the SkyrimNet MultiProxy mod isn't active—some features won't work until you install or enable it in your mod manager and restart the game.",
    "old": "⚠️ Mod version mismatch · Mod `{mod}`, MultiProxy `{proxy}`. Install the mod from this download.",
}
# Each line is "⚠️ Lead-in · details" with `values` as code chips (2026-12-04, DESIGN.md "A warning line has a short lead-in, then the details"); the page draws it with steps_ui.py's
# mpWarn (the hover shows the words without the marks).


def version_core(v: str) -> tuple:
    """The release number without any beta tail: "4.0.0-beta.1" and "v4.0.0" are both (4, 0, 0). (The same rule as multiproxy.py's _version_core.)"""
    m = re.match(r"\s*[vV]?(\d+(?:\.\d+)*)", v or "")
    nums = [int(p) for p in m.group(1).split(".")] if m else [0]
    return tuple((nums + [0, 0, 0])[:max(3, len(nums))])


def version_key(v: str) -> tuple:
    """The FULL version, comparable and sortable, a test build's suffix included (2026-12-04): "5.0.0-test37" < "5.0.0-test38" < "5.0.0", and "v5.0.0" is "5.0.0".
    (The same rule as multiproxy.py's _version_tuple.) The mod carries MultiProxy's full version since 2026-12-04, so a test build's mod is caught when it is older
    than the test build of MultiProxy; a mod that reports plain "5.0.0" equals a 5.0.0 release and differs from any 5.0.0 test build."""
    core = version_core(v)
    tail = re.sub(r"^\s*[vV]?\d+(?:\.\d+)*", "", v or "").strip().lstrip("-+. ")
    if not tail:
        return core + (1,)
    return core + (0,) + tuple(int(p) for p in re.findall(r"\d+", tail)) + (0,)


def same_version(a: str, b: str) -> bool:
    return version_key(a) == version_key(b)


def _plain(v: str) -> str:
    """The version as shown: the full one, without a leading "v" or spaces."""
    return re.sub(r"^[vV]", "", (v or "").strip()) or "?"


def needs_update(mod_version: str, needed: str) -> bool:
    """True when the mod is older than the one MultiProxy needs (multiproxy.py's MOD_NEEDED_VERSION, 2026-12-04: the app version in which the mod's code last changed).
    Release numbers only: a test tag counts as its release ("5.0.0-test39" is 5.0.0), so a mod whose number was only re-stamped by a later build is never flagged,
    and a newer mod is fine (director: "the warning needs to show only when the mod needs to be actually updated")."""
    return version_core(mod_version) < version_core(needed)


def _compare(version: str, proxy_version: str, needed: Optional[str] = None) -> dict:
    if needs_update(version, needed or proxy_version):
        return {"state": "old", "line": WORDS["old"].format(mod=_plain(version), proxy=_plain(proxy_version))}
    return {"state": "", "line": ""}


def check(seen_at: Optional[float], first_seen_at: Optional[float], mod_version: Optional[str], proxy_version: str, now: float,
          disk: Optional[dict] = None, game_running: bool = False, needed: Optional[str] = None) -> dict:
    """{"state": "" | "missing" | "old", "line": the words to show ("" when nothing)}.

    disk: what skyrim_mod_disk.look() found on disk ({"state": "found" | "missing" | "unknown", "version"}), so the warning shows before Skyrim starts (2026-12-04).
    While the game runs (game_running, or SkyrimNet talking) the game's own report wins. Without one, the disk decides: the right version there shows nothing (also after
    MultiProxy restarted mid-game, when the mod hasn't reported again). An unknown disk, or a file whose version can't be read, leaves it to the game's report as before.
    needed: the oldest mod MultiProxy still needs (MOD_NEEDED_VERSION; proxy_version's release when not given): only an older mod is "old" (needs_update)."""
    talking = seen_at is not None and now - seen_at <= TALKING_S
    live = talking or game_running
    if live and mod_version:
        return _compare(mod_version, proxy_version, needed)          # the game's own report beats the disk
    d = disk or {}
    if d.get("state") == "missing":
        return {"state": "missing", "line": WORDS["missing_running" if live else "missing"]}
    if d.get("state") == "found" and d.get("version"):
        return _compare(d["version"], proxy_version, needed)
    if not talking:
        return {"state": "", "line": ""}                      # SkyrimNet isn't talking: Skyrim is most likely not running, nothing to say
    start = first_seen_at if first_seen_at is not None else seen_at
    if now - start < GRACE_S:
        return {"state": "", "line": ""}                      # the mod's fair moment to report in
    return {"state": "missing", "line": WORDS["missing_running"]}          # SkyrimNet is talking, so the game is running
