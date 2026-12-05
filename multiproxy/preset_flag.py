"""SkyrimNet is using the MultiProxy preset but Quick Switch is not set up (director, 2026-11-23): the flag, and the short "put SkyrimNet back" / "import the preset" notes shown when
someone switches between Classic and Quick Switch. Words only plus a little reading; nothing here writes anywhere, and SkyrimNet's presets are never changed.

What can be told about SkyrimNet (facts, read 2026-11-23 from its own files): applying a preset REPLACES the tasks in `config\\OpenRouter.yaml`, and no "active preset" name is kept
anywhere. So the only sign is the model names in that file: a job whose model is `multiproxy` is on the MultiProxy preset. A preset SkyrimNet has imported sits in
`config\\model_presets\\<id>.yaml` (the id is the file name with anything but letters, digits, `_` and `-` turned into `-`), which says whether "Before MultiProxy" is already
imported there.

Marked **like this** in the words = bold on screen (the page escapes everything else).
"""
import os
import re
from typing import Optional

import routing

# Drafts, quoted in the handoff (the design side runs them through a Gemini pass).
WORDS = {
    "line": "Quick Switch not set up · SkyrimNet is using the MultiProxy preset, but **Quick Switch** isn't set up yet.",          # (Gemini, 2026-12-04; one mpWarn line)
    "overview": "Quick Switch not set up · SkyrimNet is using the MultiProxy preset, but Quick Switch isn't set up yet.",          # (Gemini, 2026-12-04; one mpWarn line)
    "fixTitle": "Two ways to fix it:",
    "setUp": "Set up Quick Switch",
    "stepSetUp": "Set up Quick Switch.",
    "stepBack": "Or, in SkyrimNet, open **Model Presets** and choose **Before MultiProxy** again.",
    "stepBackImport": "Or, in SkyrimNet, import **Before MultiProxy.yaml** from this folder, then choose **Before MultiProxy** in **Model Presets**.",
    "stepBackNone": "Or, in SkyrimNet, open **Model Presets** and choose your earlier preset—MultiProxy has no saved copy of it.",          # (Gemini's details; a step, so no lead-in)
    "openFolder": "Open folder",
    "copy": "Copy",
    "managedTitle": "Managed by Quick Switch",
    "managedCaption": "SkyrimNet sends the name multiproxy for these jobs.",
    "gotIt": "Got it",
    "classicTitle": "Back to Classic",
    "classicSteps": ["In SkyrimNet, open **Model Presets**.", "Choose **Before MultiProxy** (your earlier preset)."],
    "classicStepsImport": ["Import **Before MultiProxy.yaml** in SkyrimNet (**Model Presets**, then **Import**). It is in this folder.", "Choose **Before MultiProxy** (your earlier preset)."],
    "classicStepsNone": ["In SkyrimNet, open **Model Presets**.", "Choose the preset you used before—MultiProxy has no saved copy of it."],          # step 2: Gemini's details (2026-12-04); a numbered step has no lead-in
    "quickTitle": "Quick Switch is on",
    "quickSteps": ["Import the **MultiProxy** preset in SkyrimNet (**Model Presets**, then **Import**). It is in this folder.", "Choose **MultiProxy** under **MY PRESETS**."],
}


def preset_id(file_name: str) -> str:
    """The id SkyrimNet gives an imported preset file: its name without the extension, anything but letters, digits, `_` and `-` turned into `-`."""
    return re.sub(r"[^A-Za-z0-9_-]", "-", os.path.splitext(file_name)[0])


def jobs_using_name(table: Optional[dict]) -> list:
    """The jobs whose model name in SkyrimNet is the reserved name (`multiproxy`)."""
    return [k for k, v in (table or {}).items() if any(routing.is_reserved(m) for m in (v or {}).get("models", []))]


def look(preset_dir: str, skyrimnet_dir: Optional[str], file_main: str, file_before: str) -> dict:
    """What is on disk: MultiProxy's own two saved preset files, and whether SkyrimNet has already imported them (`config\\model_presets`). Read only."""
    """`file_before`: the backup that goes with the last build (skyrimnet_import.current_backup): the first one, or a later dated copy."""
    imported = lambda f: bool(skyrimnet_dir) and os.path.isfile(os.path.join(skyrimnet_dir, "config", "model_presets", preset_id(f) + ".yaml"))
    return {"folder": preset_dir, "hasMain": os.path.isfile(os.path.join(preset_dir, file_main)), "hasBefore": os.path.isfile(os.path.join(preset_dir, file_before)),
            "mainImported": imported(file_main), "beforeImported": imported(file_before), "beforeName": os.path.splitext(file_before)[0]}


def _named(line: str, disk: dict) -> str:
    """A going-back line with the backup it means: "Before MultiProxy" in the words becomes the file's own name."""
    return line.replace("Before MultiProxy", disk.get("beforeName") or "Before MultiProxy")


def flag(settings: Optional[dict], table: Optional[dict], disk: dict) -> Optional[dict]:
    """The flag for the Routing tab and the Overview: None unless jobs use the name `multiproxy` while Quick Switch is not set up."""
    jobs = jobs_using_name(table)
    if not jobs or routing.quick_switch_in_use(settings):
        return None
    if disk["hasBefore"]:
        back = _named(WORDS["stepBack"] if disk["beforeImported"] else WORDS["stepBackImport"], disk)
    else:
        back = WORDS["stepBackNone"]
    return {"jobs": jobs, "line": WORDS["line"], "overview": WORDS["overview"], "title": WORDS["fixTitle"], "steps": [WORDS["stepSetUp"], back], "setUp": WORDS["setUp"],
            "folder": disk["folder"] if disk["hasBefore"] and not disk["beforeImported"] else None, "openFolder": WORDS["openFolder"], "copy": WORDS["copy"]}


def notice(mode: str, table: Optional[dict], disk: dict) -> dict:
    """The note shown right after someone switches ("classic" or "quick"): {"show", "title", "steps", "folder", ...}. Shown only when SkyrimNet's own names say its preset does not
    match the mode (Classic while jobs still use `multiproxy`; Quick Switch while none does and the preset file exists). Information only."""
    using = bool(jobs_using_name(table))
    if mode == "classic":
        steps = WORDS["classicStepsNone"] if not disk["hasBefore"] else WORDS["classicSteps"] if disk["beforeImported"] else WORDS["classicStepsImport"]
        show, title, folder = using, WORDS["classicTitle"], (disk["folder"] if disk["hasBefore"] and not disk["beforeImported"] else None)
        steps = [_named(x, disk) for x in steps]
    elif mode == "quick":
        show, title, steps, folder = (not using) and disk["hasMain"], WORDS["quickTitle"], WORDS["quickSteps"], (disk["folder"] if disk["hasMain"] else None)
    else:
        show, title, steps, folder = False, "", [], None
    return {"show": bool(show), "title": title, "steps": steps, "folder": folder, "gotIt": WORDS["gotIt"], "openFolder": WORDS["openFolder"], "copy": WORDS["copy"]}
