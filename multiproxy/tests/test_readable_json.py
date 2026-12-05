"""Settings and saved-choices files read properly in an editor (readable_json): indented, non-English letters kept, the same data back, the safe write kept."""
import json
import os
import re
from pathlib import Path

import pytest

import readable_json
import task_presets as tp

ROOT = Path(__file__).resolve().parent.parent
DATA = {"name": "Soirée à Faillaise 夜", "keys": {"a": [1, 2]}, "on": True, "none": None}


def check_readable(path, expect):
    body = path.read_bytes().decode("utf-8")
    lines = body.splitlines()
    assert len(lines) > 3 and lines[0] in "{[" and lines[1].startswith("  ") and not lines[1].startswith("   ") and body.endswith("\n")
    assert json.loads(body) == expect
    return body


def test_a_saved_settings_file_is_indented_and_reads_back_the_same(tmp_path):
    (tmp_path / "s").mkdir()
    p = tmp_path / "s" / "config.json"
    p.write_text(json.dumps(DATA), encoding="utf-8")           # an old one-line file: readable the next time it is saved
    readable_json.write_private(p, DATA)
    assert "Soirée à Faillaise 夜" in check_readable(p, DATA)
    assert os.listdir(p.parent) == ["config.json"]


def test_the_presets_file_is_indented_and_reads_back_the_same(tmp_path):
    path = tmp_path / "task-presets.json"
    book = tp.PresetBook(str(path))
    saved = book.add("Soirée 夜", {"routes": {"memory": {"ais": ["lmstudio/a-1"], "how": "order"}}}, {})
    body = check_readable(path, {"presets": [saved], "current": None})
    assert '"name": "Soirée 夜"' in body and tp.PresetBook(str(path)).list() == [saved]


def test_a_save_that_cannot_be_made_leaves_the_old_file(tmp_path):
    (tmp_path / "s").mkdir()
    p = tmp_path / "s" / "config.json"
    readable_json.write_private(p, {"keep": 1})
    with pytest.raises(TypeError):
        readable_json.write_private(p, {"bad": object()})
    assert json.loads(p.read_text(encoding="utf-8")) == {"keep": 1} and os.listdir(p.parent) == ["config.json"]


def test_a_damaged_name_still_saves_and_reads_back(tmp_path):
    p = tmp_path / "x.json"
    readable_json.write_private(p, {"name": "half \udc80"})
    assert json.loads(p.read_text(encoding="utf-8")) == {"name": "half \udc80"}


# Files that keep their own `json.dump`: what each one writes is not a settings or saved-choices file.
OWN_WRITER = {"provider_model_lists.py": "a cache of the services' model lists",
              "multiproxy.py": "captured prompts (already indented) and endpoint.json, which the Skyrim mod reads",
              "local_channel.py": "install-info.json (already indented), which the Skyrim mod reads",
              "stt_local.py": "stt-server.json (already indented), which the speech engine reads",
              "voice_breezecpp.py": "a process-id note, not a settings file",
              "decision_scorer.py": "a test report (already indented), not a settings file",
              "characters.py": "the Characters page's per-playthrough counts (one number a minute), rewritten often, not a settings file",
              "playthroughs.py": "what the Skyrim mod reports about each playthrough (place, companions, followers), not a settings file"}


def test_no_other_multiproxy_file_writes_json_its_own_way():
    courier = json.loads((ROOT / "courier" / "courier-files.json").read_text(encoding="utf-8"))
    skip = set(courier["program"]) | set(courier["installer_only"]) | set(OWN_WRITER) | {"readable_json.py"}
    bad = []
    for f in sorted(ROOT.glob("*.py")):
        if f.name in skip:
            continue
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"\bjson\.dump\(|write_text\(\s*_?json\.dumps\(|write_private_json\(|settings_files\.write_json\(", line):
                bad.append(f"{f.name}:{n}")
    assert not bad,"save settings files through readable_json: " + ", ".join(bad)
