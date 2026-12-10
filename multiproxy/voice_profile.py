"""A speech model that is NOT on MultiProxy's list (2026-12-08): what the voice engine's own description of its kind says, and what a player may set for it.

The model file names its kind (`voice_own.family_of`) and the engine ships `model_specs/<kind>.json`: display name, tasks, needed files and settings with their type and
limits. Everything here comes from that description; nothing is carried over from a listed voice. A setting is only accepted when the description lists it, and a setting
that names a file, a folder or an address is never accepted, so a pasted snippet can't point the engine anywhere.

The kind and every other string read from a model file are a stranger's: the kind is only used after it matches `_FAMILY`.

Part of the Courier too (courier/courier-files.json): imports nothing from the full MultiProxy.
"""
import json
import re
from pathlib import Path
from typing import Optional

SPECS_FOLDER = "model_specs"
_FAMILY = re.compile(r"^[a-z0-9][a-z0-9_]{0,63}$")
_SPEC_MAX_BYTES = 2 * 1024 * 1024
_TEXT_MAX = 300
SETTINGS_MAX = 2000
NAME_MAX = 60
GROUPS = ("load", "session", "request")
_TASKS = {"tts": "tts", "clone": "clon"}          # the description's word -> server.json's word
_VALUE_TYPES = ("int", "float", "bool", "enum", "string")          # path, audio_path and the list types are never taken
_NOT_SETTABLE = re.compile(r"(path|_file|file_|_dir|_gguf|gguf_|(^|_)lora($|_(?!scale))|host|port$|url|address|voice_samples)", re.I)
_OURS = ("reference_text",)          # MultiProxy sends these itself
_TOKEN = re.compile(r"^[A-Za-z0-9_.\-]{1,40}$")
TOP_LEVEL_REQUEST = ("temperature", "top_p", "seed", "instruct", "guidance_scale")          # the speech request takes these by name; every other one goes in "options"

UNKNOWN_KIND = "Unknown kind · The voice engine doesn't know this model."
NOT_SPEECH = "Not a speech model · `{model}` doesn't turn text into speech."
CANT_FEED = "Can't use this model · `{model}` needs an unsupported file."
UNKNOWN_SETTING = "Unknown setting · This kind doesn't accept `{name}`."
BAD_VALUE = "Setting not accepted · `{name}` can't be set to that."
BAD_LINE = "Setting not accepted · Write each extra setting as `name=value`."


class ProfileError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


def plain_text(v, limit: int = NAME_MAX) -> str:
    """One line of plain text: no control characters, spaces tidied, cut to `limit`."""
    return " ".join("".join(c if c.isprintable() else " " for c in str(v or "")).split())[:limit].strip()


def read_spec(engine_dir: Path, family: str) -> Optional[dict]:
    """The engine's description of a kind, or None when this engine has none (or the kind is not a plain word)."""
    if not _FAMILY.match(str(family or "")) or not Path(engine_dir).is_dir():
        return None
    for p in Path(engine_dir).rglob(f"{family}.json"):
        if p.parent.name != SPECS_FOLDER:
            continue
        try:
            if p.stat().st_size > _SPEC_MAX_BYTES:
                return None
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return d if isinstance(d, dict) and d.get("family") == family else None
    return None


def _settings(spec: dict) -> dict:
    out = {}
    options = spec.get("options") if isinstance(spec.get("options"), dict) else {}
    for group in GROUPS:
        for row in options.get(group) or []:
            if not isinstance(row, dict):
                continue
            name, kind = str(row.get("name") or ""), str(row.get("type") or "")
            if not _TOKEN.match(name) or kind not in _VALUE_TYPES or name in _OURS or _NOT_SETTABLE.search(name):
                continue
            out.setdefault(name, {"group": group, "type": kind, "min": row.get("min"), "max": row.get("max"),
                                  "values": [str(v) for v in row.get("values") or []]})
    return out


def _needed(spec: dict, model: str) -> list:
    """The files this kind has to be given beside the model: [{"id", "label", "option", "scope"}]. Refuses a needed file the engine takes in a way MultiProxy doesn't know."""
    out = []
    for row in spec.get("dependencies") or []:
        if isinstance(row, dict) and row.get("required") is False:
            continue
        option = str(row.get("option") or "") if isinstance(row, dict) else ""
        scope = str(row.get("scope") or "session") if isinstance(row, dict) else ""
        if not _TOKEN.match(option) or scope not in ("load", "session"):
            raise ProfileError(409, CANT_FEED.format(model=model))
        label = plain_text(row.get("name") or row.get("id") or row.get("family") or row.get("kind") or option, 40)
        out.append({"id": option, "label": label, "option": option, "scope": scope})
    return out


def describe(engine_dir: Path, family: str) -> dict:
    """What the form needs to know about a kind. Raises ProfileError with the line for the screen."""
    spec = read_spec(engine_dir, family)
    if spec is None:
        raise ProfileError(409, UNKNOWN_KIND)
    model = plain_text(spec.get("display_name") or family)
    tasks = [str(t) for t in spec.get("tasks") or []]
    if not any(t in _TASKS for t in tasks):
        raise ProfileError(409, NOT_SPEECH.format(model=model))
    caps = spec.get("capabilities") if isinstance(spec.get("capabilities"), dict) else {}
    can_clone = "clone" in tasks or "speaker_reference" in (caps.get("tts") or [])
    request = (spec.get("options") or {}).get("request") or []
    transcript = next((r for r in request if isinstance(r, dict) and r.get("name") == "reference_text"), None)
    return {"family": family, "model": model, "tasks": tasks, "canClone": can_clone, "onlyClones": "tts" not in tasks,
            "takesTranscript": transcript is not None, "needsTranscript": bool(transcript and transcript.get("required")),
            "needs": _needed(spec, model), "settings": _settings(spec)}


def public(desc: dict) -> dict:
    """The description as the page gets it (setting names only)."""
    return {**{k: desc[k] for k in ("family", "model", "canClone", "onlyClones", "takesTranscript", "needsTranscript")},
            "canTranscribe": bool(desc.get("canTranscribe")),          # (added by the device that runs it)
            "needs": [{"id": n["id"], "label": n["label"]} for n in desc["needs"]], "settings": list(desc["settings"])}


def _value(name: str, rule: dict, raw: str):
    bad = ProfileError(400, BAD_VALUE.format(name=name))
    kind = rule["type"]
    if kind == "bool":
        if raw.lower() not in ("true", "false"):
            raise bad
        return raw.lower() == "true"
    if kind in ("int", "float"):
        try:
            v = int(raw) if kind == "int" else float(raw)
        except ValueError:
            raise bad
        if v != v or v in (float("inf"), float("-inf")):
            raise bad
        low, high = rule.get("min"), rule.get("max")
        if (isinstance(low, (int, float)) and v < low) or (isinstance(high, (int, float)) and v > high):
            raise bad
        return v
    if kind == "enum":
        if (rule["values"] and raw not in rule["values"]) or not _TOKEN.match(raw):
            raise bad
        return raw
    if not raw or len(raw) > _TEXT_MAX or "\\" in raw or "://" in raw or raw.startswith(("/", ".", "~")) or re.match(r"^[A-Za-z]:", raw) or not raw.isprintable():
        raise bad
    return raw


def parse_settings(text: str, desc: dict) -> dict:
    """`name=value` lines (or one line split by commas before the next name) -> {"load": {}, "session": {}, "request": {}}. Only names the description lists."""
    out = {g: {} for g in GROUPS}
    text = str(text or "")
    if len(text) > SETTINGS_MAX:
        raise ProfileError(400, BAD_LINE)
    for part in re.split(r"[\r\n;]+|,(?=\s*[A-Za-z0-9_.]+\s*=)", text):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise ProfileError(400, BAD_LINE)
        name, raw = (x.strip() for x in part.split("=", 1))
        short = name[len(desc["family"]) + 1:] if name.startswith(desc["family"] + ".") else name
        rule = desc["settings"].get(short)
        if rule is None:
            raise ProfileError(400, UNKNOWN_SETTING.format(name=plain_text(name, 40)))
        out[rule["group"]][short] = _value(short, rule, raw)
    return out


def engine_options(family: str, parsed: dict, needs: list, files: dict) -> tuple:
    """server.json's `load_options` / `session_options`. Each setting is written bare and with the kind's prefix: the engine reads some one way and some the other, and
    ignores the spelling it doesn't know."""
    groups = {"load": {}, "session": {}}
    for group in groups:
        for name, v in parsed[group].items():
            groups[group][name] = groups[group][f"{family}.{name}"] = v
    for need in needs:
        path = str(files[need["id"]]).replace("\\", "/")
        groups[need["scope"]][need["option"]] = groups[need["scope"]][f"{family}.{need['option']}"] = path
    return tuple((f"{g}_options", d) for g, d in groups.items() if d)


def request_extras(parsed: dict) -> tuple:
    """The player's request settings as (name, value) pairs for the speech body."""
    out = [(n, v) for n, v in parsed["request"].items() if n in TOP_LEVEL_REQUEST]
    rest = {n: v for n, v in parsed["request"].items() if n not in TOP_LEVEL_REQUEST}
    return tuple(out) + ((("options", rest),) if rest else ())


def task_for(desc: dict, clone: bool) -> str:
    """Speech where the kind has it (a clip then makes it copy that voice, as the listed voices do), cloning for a kind that only clones."""
    if desc["onlyClones"]:
        return _TASKS["clone"]
    return _TASKS["tts"]


def suggest_name(model: str, file_name: str, taken) -> str:
    """"<kind's name> (<the file's size tag, else its name>)", numbered when that is already used."""
    stem = Path(file_name).stem
    tag = re.search(r"(?i)(?:^|[-_.])(q\d(?:_[0-9a-z]+)?|bf16|f16|f32)(?=$|[-_.])", stem)
    return unique_name(f"{model} ({tag.group(1) if tag else stem[:24]})", taken)


def unique_name(name: str, taken) -> str:
    used = {str(t).casefold() for t in taken}
    base = plain_text(name) or "My voice"
    out, n = base, 2
    while out.casefold() in used:
        out, n = f"{base[:NAME_MAX - 4]} {n}", n + 1
    return out
