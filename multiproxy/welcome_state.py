"""What the welcome pop-up remembers (2026-11-22, Welcome part 2): whether it was shown, which step the player is on, and whether Quick switch is turned on.

Two settings in config.json, nothing else:
  * `quick_switch` (a Settings switch too): absent means ON, so nothing changes for anyone who upgrades. The welcome flow writes it: "Keep my current setup" and "Not now" turn it off, and
    saving the choices in the welcome steps turns it on. Off only hides the Quick switch card (the tab shows a short "turn it on" panel instead); it changes nothing in SkyrimNet and
    no saved route, preset or choice.
  * `welcome`: {seen: true once the pop-up was shown and answered, step, folder, fingerprint, picks} so a half-finished walk-through resumes (SkyrimNet is read again before it goes on).
No key, no path of SkyrimNet's beyond the folder the player picked.
"""
from typing import Optional

STEPS = (1, 2, 3, 4, 5, 6, 7, 8)          # 1 the choice, 2 what to switch, 3 what SkyrimNet uses, 4 review, 5 import, 6 check, 7 connect voice / speech (2026-11-24: step 2 is new),
                                          # 8 install the Skyrim mod (2026-12-04: shown right after step 2; numbered 8 so a saved walk-through still lands on the right step)
KINDS = ("tasks", "decisions", "voice", "stt")          # what Quick Switch can switch: AI models for the tasks, Quick decisions, Voice, Speech to text


def starting_kinds(remembered: Optional[dict], points: dict) -> dict:
    """Which of the four kinds start ticked on the "What should MultiProxy switch for you?" step. `points[kind]` is True when SkyrimNet already points that kind at MultiProxy, False when it
    uses something else, None when it cannot be known (never guessed: unticked).
      * remembered ticks (the player's last run) win, except a kind SkyrimNet now points at MultiProxy is ticked again;
      * a first run: the kinds that point at MultiProxy; when none does, the usual Quick Switch use (tasks and decisions)."""
    if isinstance(remembered, dict) and any(remembered.get(k) is True for k in KINDS):
        out = {k: remembered.get(k) is True for k in KINDS}
        for k in KINDS:
            if points.get(k) is True:
                out[k] = True
        return out
    out = {k: points.get(k) is True for k in KINDS}
    if not any(out.values()):
        out["tasks"] = out["decisions"] = True
    return out


def mod_step(plugin_version: Optional[str], proxy_version: str, package: Optional[str], release_url: str, core, disk: Optional[dict] = None,
             needed: Optional[str] = None, needs_update=None) -> dict:
    """What the "Install the Skyrim mod" step needs (2026-12-04). `core` turns a version into comparable numbers (skyrim_mod_check.version_key: the full version, a test suffix included).
    The version is the game's report when there is one, else what the disk read found (skyrim_mod_disk.look(): {"state", "version"}, the same result the
    mod warning uses), since the welcome usually runs before Skyrim has started.
      * current: this very version, so the step is skipped (success is silence);
      * older: an older one, so the step's warning line names both versions;
      * missing, unknown, or a file whose version can't be read: the step shows, with no warning;
      * package / releaseUrl: the file card's path, or the release page when there is no file (a zip install).
    needed / needs_update: the oldest mod MultiProxy still needs (MOD_NEEDED_VERSION) and skyrim_mod_check.needs_update, 2026-12-04: given, a mod that isn't older than
    it counts as current (its number may only have been re-stamped), and only an older one is "older"."""
    d = disk if isinstance(disk, dict) else {}
    have = str(plugin_version or (d.get("version") if d.get("state") == "found" else "") or "")
    if needed and needs_update:
        older = bool(have) and needs_update(have, needed)
        current = bool(have) and not older
    else:
        current = bool(have) and core(have) == core(proxy_version)
        older = bool(have) and not current and core(have) < core(proxy_version)
    return {"version": have, "want": proxy_version, "current": current, "older": older, "package": package or "", "releaseUrl": release_url or ""}


def quick_switch_on(cfg: dict) -> bool:
    return (cfg or {}).get("quick_switch") is not False


def set_quick_switch(cfg: dict, on: bool) -> None:
    if on:
        cfg.pop("quick_switch", None)
    else:
        cfg["quick_switch"] = False


def read(cfg: dict) -> dict:
    w = (cfg or {}).get("welcome") if isinstance((cfg or {}).get("welcome"), dict) else {}
    step = w.get("step") if w.get("step") in STEPS else 1
    return {"quickSwitch": quick_switch_on(cfg), "seen": bool(w.get("seen")), "step": step, "folder": str(w.get("folder") or ""), "fingerprint": str(w.get("fingerprint") or ""),
            "choices": w.get("choices") if isinstance(w.get("choices"), dict) else {}, "savedAt": w.get("savedAt"),
            "kinds": {k: w["kinds"].get(k) is True for k in KINDS} if isinstance(w.get("kinds"), dict) else None}


def write(cfg: dict, body: dict) -> dict:
    """Apply what the page sent ({quickSwitch, seen, step, folder, fingerprint, choices, savedAt, reset}); anything else is ignored. Returns the new state."""
    w = dict(cfg.get("welcome") or {}) if isinstance(cfg.get("welcome"), dict) else {}
    if isinstance(body.get("quickSwitch"), bool):
        set_quick_switch(cfg, body["quickSwitch"])
    if isinstance(body.get("seen"), bool):
        w["seen"] = body["seen"]
    if body.get("step") in STEPS:
        w["step"] = body["step"]
    for k in ("folder", "fingerprint"):
        if isinstance(body.get(k), str):
            w[k] = body[k][:500]
    if isinstance(body.get("choices"), dict):
        w["choices"] = {k: [str(x) for x in v][:200] if isinstance(v, list) else v for k, v in body["choices"].items() if k in ("move", "leave", "tick", "pick", "everythingElse", "onlyFirst")}
    if isinstance(body.get("kinds"), dict):
        w["kinds"] = {k: body["kinds"].get(k) is True for k in KINDS}          # what the player ticked on "What should MultiProxy switch for you?", remembered for the next run
    if isinstance(body.get("savedAt"), (int, float)):
        w["savedAt"] = float(body["savedAt"])
    if body.get("reset") is True:
        w = {"seen": w.get("seen", False)}
    cfg["welcome"] = w
    return read(cfg)
