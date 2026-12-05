"""The settings backup before the first start of a new version (settings_backup.py). Every test uses its own throwaway settings folder."""
import json
import os
from pathlib import Path
import sqlite3

import pytest

import overview
import settings_backup as sb

SECRET = "THIS-MUST-NEVER-APPEAR-IN-A-LOG-0001"


def _settings(tmp_path, version="4.3.0"):
    s = tmp_path / "settings"
    s.mkdir()
    (s / "config.json").write_text(json.dumps({"openrouter_api_key": SECRET, "main_port": 8000}), encoding="utf-8")
    (s / "multiproxy.ini").write_text("[General]\nEnableLogging = true\n", encoding="utf-8")
    (s / "courier.json").write_text("{}", encoding="utf-8")
    (s / "task-presets.json").write_text("{}", encoding="utf-8")
    (s / "inworld_voices.json").write_text("{}", encoding="utf-8")
    (s / "endpoint.json").write_text(json.dumps({"url": "http://127.0.0.1:8000", "version": version}), encoding="utf-8")
    (s / "local_models_pids.json").write_text("{}", encoding="utf-8")
    (s / "multiproxy.log").write_text("log", encoding="utf-8")
    (s / "logs").mkdir()
    (s / "logs" / "multiproxy.log").write_text("log", encoding="utf-8")
    (s / "models").mkdir()
    (s / "models" / "big.gguf").write_bytes(b"x" * 1000)
    clips = s / "voice" / "clips"
    (clips / "from-skyrimnet").mkdir(parents=True)
    (clips / "femalenord.wav").write_bytes(b"RIFF")
    (clips / "femalenord.txt").write_text("hello there", encoding="utf-8")
    (clips / "from-skyrimnet" / "malenord.txt").write_text("hi", encoding="utf-8")
    db = sqlite3.connect(s / "speed_history.db")
    db.execute("create table t(a)")
    db.execute("insert into t values (1)")
    db.commit()
    db.close()
    return s


def _backup_dirs(s):
    b = s / "backups"
    return sorted(b.iterdir()) if b.is_dir() else []


def test_first_run_on_a_new_version_copies_the_small_files(tmp_path):
    s, lines = _settings(tmp_path), []
    r = sb.run(s, "5.0.0", lines.append, now=1_700_000_000)
    assert r["state"] == "copied" and r["from"] == "4.3.0" and r["line"] == ""
    (d,) = _backup_dirs(s)
    assert d.name.startswith("4.3.0-")
    names = {p.relative_to(d).as_posix() for p in d.rglob("*") if p.is_file()}
    assert {"config.json", "multiproxy.ini", "courier.json", "task-presets.json", "inworld_voices.json", "speed_history.db",
            "voice-clip-words/femalenord.txt", "voice-clip-words/from-skyrimnet/malenord.txt"} <= names
    assert not names & {"endpoint.json", "local_models_pids.json", "multiproxy.log", "version_seen", "femalenord.wav", "big.gguf"}
    assert (d / "config.json").read_bytes() == (s / "config.json").read_bytes()
    assert sqlite3.connect(d / "speed_history.db").execute("select a from t").fetchone() == (1,)
    assert (s / "version_seen").read_text().splitlines()[0] == "5.0.0"
    assert len(lines) == 1 and SECRET not in lines[0]


def test_the_same_version_again_copies_nothing(tmp_path):
    s = _settings(tmp_path)
    sb.run(s, "5.0.0")
    assert len(_backup_dirs(s)) == 1
    r = sb.run(s, "5.0.0")
    assert r["state"] == "same" and len(_backup_dirs(s)) == 1


def test_a_second_version_change_makes_a_second_folder_and_nothing_is_pruned(tmp_path):
    s = _settings(tmp_path)
    sb.run(s, "5.0.0", now=1_700_000_000)
    sb.run(s, "5.1.0", now=1_700_000_100)
    names = [d.name for d in _backup_dirs(s)]
    assert len(names) == 2 and names[0].startswith("4.3.0-") and names[1].startswith("5.0.0-")
    assert not any((d / "backups").exists() for d in _backup_dirs(s)), "the backups folder is never copied into itself"


def test_going_back_to_an_older_version_is_also_a_change(tmp_path):
    s = _settings(tmp_path)
    sb.run(s, "5.0.0")
    r = sb.run(s, "4.3.0")
    assert r["state"] == "copied" and r["from"] == "5.0.0" and len(_backup_dirs(s)) == 2


def test_a_first_ever_start_has_nothing_to_back_up(tmp_path):
    s = tmp_path / "s"
    s.mkdir()
    r = sb.run(s, "5.0.0")
    assert r["state"] == "fresh" and not (s / "backups").exists() and (s / "version_seen").is_file()


def test_a_missing_settings_folder_never_raises(tmp_path):
    assert sb.run(tmp_path / "nope", "5.0.0")["state"] == "same"


def test_a_missing_file_is_simply_not_there(tmp_path):
    s = _settings(tmp_path)
    os.remove(s / "courier.json")
    r = sb.run(s, "5.0.0")
    assert r["state"] == "copied" and "courier.json" not in r["copied"] and not r["failed"]


def test_a_file_that_cannot_be_copied_is_named_and_the_rest_still_copy(tmp_path, monkeypatch):
    s, lines = _settings(tmp_path), []
    real = sb.shutil.copy2

    def locked(src, dst, *a, **k):
        if os.path.basename(str(src)) == "courier.json":
            raise PermissionError("in use")
        return real(src, dst, *a, **k)

    monkeypatch.setattr(sb.shutil, "copy2", locked)
    r = sb.run(s, "5.0.0", lines.append)
    assert r["state"] == "failed" and r["failed"] == ["courier.json"] and "config.json" in r["copied"]
    assert r["line"] == "Partial settings backup · Couldn't copy `courier.json` before updating (MultiProxy still works as normal)."
    assert SECRET not in " ".join(lines) + r["line"]


def test_a_backup_folder_that_cannot_be_made_is_retried_at_the_next_start(tmp_path, monkeypatch):
    s = _settings(tmp_path)
    monkeypatch.setattr(sb, "_make_folder", lambda *a, **k: None)
    r = sb.run(s, "5.0.0")
    assert r["state"] == "failed" and r["line"] and not (s / "version_seen").exists()
    monkeypatch.undo()
    assert sb.run(s, "5.0.0")["state"] == "copied"


def test_an_unexpected_error_never_stops_a_start(tmp_path, monkeypatch):
    s = _settings(tmp_path)
    monkeypatch.setattr(sb, "settings_files", lambda *_: (_ for _ in ()).throw(RuntimeError("boom")))
    r = sb.run(s, "5.0.0")
    assert r["state"] == "failed" and r["line"]


def test_a_big_speed_history_is_skipped_and_said(tmp_path, monkeypatch):
    s, lines = _settings(tmp_path), []
    monkeypatch.setattr(sb, "HISTORY_MAX_BYTES", 10)
    r = sb.run(s, "5.0.0", lines.append)
    assert "speed_history.db" not in r["copied"] and any("speed_history.db" in x for x in r["skipped"]) and "left out" in lines[0]


def test_the_voice_folder_the_player_chose_is_followed(tmp_path):
    s = _settings(tmp_path)
    other = tmp_path / "elsewhere" / "clips"
    other.mkdir(parents=True)
    (other / "dremora.txt").write_text("words", encoding="utf-8")
    cfg = json.loads((s / "config.json").read_text())
    cfg["voice_folder"] = str(tmp_path / "elsewhere")
    (s / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
    r = sb.run(s, "5.0.0")
    assert "voice-clip-words/dremora.txt" in r["copied"] and "voice-clip-words/femalenord.txt" not in r["copied"]


def test_the_log_line_names_files_and_counts_only(tmp_path):
    s, lines = _settings(tmp_path), []
    sb.run(s, "5.0.0", lines.append)
    assert len(lines) == 1 and SECRET not in lines[0] and "sk-" not in lines[0]


def test_an_old_folder_with_no_note_uses_the_version_in_endpoint_json(tmp_path):
    s = _settings(tmp_path, version="4.2.9")
    assert sb.version_last_run(s) == "4.2.9"
    assert sb.run(s, "5.0.0")["from"] == "4.2.9"


def test_the_amber_line_shows_up_on_the_overview(tmp_path):
    attention = []
    src = open(overview.__file__, encoding="utf-8").read()
    assert "backup_line" in src and '"Settings backup"' in src
    assert sb.line_for({"failed": []}) == "" and "and 2 more" in sb.line_for({"failed": list("abcde")})


def test_no_route_serves_the_settings_folder():
    src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "multiproxy.py"), encoding="utf-8").read()
    assert "StaticFiles" not in src and "settings_backup.BACKUPS_DIRNAME" not in src


# ---- going back (2026-11-23): a downgrade then an upgrade takes a new backup; the installer line knows when it is going down ----
def _rewrite_config_like_an_older_version(s):
    """An older version rewrites config.json (it does not know the version note, so the note stays as it was)."""
    (s / "config.json").write_text(json.dumps({"openrouter_api_key": SECRET, "main_port": 8001}), encoding="utf-8")
    st = (s / "config.json").stat()
    os.utime(s / "config.json", ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))      # (a clock that is coarse could give the same saved time: make it plainly different)


def test_a_downgrade_then_an_upgrade_takes_a_new_backup(tmp_path):
    s = _settings(tmp_path)
    assert sb.run(s, "5.0.0")["state"] == "copied"                  # the first upgrade
    assert sb.run(s, "5.0.0")["state"] == "same"                    # an unchanged restart: nothing
    _rewrite_config_like_an_older_version(s)                        # 4.3.0 ran in between and saved the settings
    r = sb.run(s, "5.0.0", now=1_700_000_100)
    assert r["state"] == "copied" and "config.json" in r["copied"]
    assert len(list((s / "backups").iterdir())) == 2
    assert json.loads((list((s / "backups").glob("*-2023-*"))[0] / "config.json").read_text(encoding="utf-8"))["main_port"] == 8001
    assert sb.run(s, "5.0.0")["state"] == "same"                    # and again an unchanged restart: nothing


def test_this_versions_own_saves_never_cause_a_backup(tmp_path):
    s = _settings(tmp_path)
    sb.run(s, "5.0.0")
    (s / "config.json").write_text("{}", encoding="utf-8")          # this version saves its settings ...
    sb.note_written(s, "5.0.0")                                     # ... and says so (multiproxy._save_config)
    assert sb.run(s, "5.0.0")["state"] == "same"


def test_a_normal_upgrade_takes_one_and_an_older_note_without_a_saved_time_takes_none(tmp_path):
    s = _settings(tmp_path)
    assert sb.run(s, "5.0.0")["state"] == "copied"
    (s / "version_seen").write_text("5.0.0\n", encoding="utf-8")    # a note from before this check: says nothing about the settings
    _rewrite_config_like_an_older_version(s)
    assert sb.run(s, "5.0.0")["state"] == "same"


def test_an_earlier_backup_folder_is_never_overwritten(tmp_path):
    s = _settings(tmp_path)
    sb.run(s, "5.0.0", now=1_700_000_000)
    first = next((s / "backups").iterdir())
    marker = first / "config.json"
    before = marker.read_bytes()
    _rewrite_config_like_an_older_version(s)
    sb.run(s, "5.0.0", now=1_700_000_000)                           # even the very same second: a new folder (-2), the first one is left alone
    assert marker.read_bytes() == before and len(list((s / "backups").iterdir())) == 2


@pytest.mark.parametrize("new,installed,older", [
    ("4.3.0", "5.0.0", True), ("5.0.0", "5.0.0", False), ("5.0.1", "5.0.0", False), ("5.0.0-test1", "5.0.0-test2", True),
    ("5.0.0-test2", "5.0.0-test10", True), ("5.0.0-test10", "5.0.0-test2", False), ("5.0.0-test2", "5.0.0", True), ("5.0.0", "5.0.0-test2", False),
    ("4.3.0", "4.10.0", True), ("5.0.0", "", False)])
def test_the_installer_line_shows_only_when_going_to_an_older_version(new, installed, older):
    assert sb.version_is_older(new, installed) is older


def test_the_installer_has_the_older_version_line_and_the_same_rule():
    t = (Path(__file__).resolve().parent.parent / "installer" / "multiproxy.iss").read_text(encoding="utf-8")
    assert "This is an older version than the one you have now. Your settings are kept. The steps are in Help > Going back to an older version." in t
    assert "CompareVersions('{#AppVersion}', Have) < 0" in t and "function CompareVersions" in t
