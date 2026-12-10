"""The Courier's log lives in a `logs` folder (2026-11-22): one helper names the place, an old log in the root moves in once, the Log button and the tray's Open log folder use it."""
import logging
import os
from pathlib import Path

import courier
import other_pcs

NEW = courier.own_log_name()


def test_the_file_is_named_for_its_pc_and_is_safe_as_a_file_name():
    assert NEW == other_pcs.courier_log_name(other_pcs.short_hostname()) and NEW.startswith("courier-") and NEW.endswith(".log")
    assert other_pcs.courier_log_name("Den PC") == "courier-Den-PC.log"
    assert other_pcs.courier_log_name('..\\a/b:c*?"<>|') == "courier-a-b-c.log"
    assert other_pcs.courier_log_name("") == other_pcs.courier_log_name("***") == "courier-pc.log"
    assert len(other_pcs.courier_log_name("x" * 200)) == len("courier-.log") + 40


def test_the_one_helper_names_the_place(tmp_path):
    assert courier.courier_log_path(tmp_path) == tmp_path / "logs" / NEW and courier.courier_logs_dir(tmp_path) == tmp_path / "logs"
    assert not (tmp_path / "logs").exists(), "not created unless asked"
    courier.courier_log_path(tmp_path, create=True)
    assert (tmp_path / "logs").is_dir()


def test_the_log_is_written_in_logs_and_nothing_is_left_in_the_root(tmp_path):
    log = courier.setup_logging(tmp_path, console=False)
    log.info("hello logs folder")
    for h in log.handlers:
        h.flush()
    assert "hello logs folder" in (tmp_path / "logs" / NEW).read_text(encoding="utf-8") and not (tmp_path / "courier.log").exists()
    for h in list(log.handlers):
        h.close()
        log.removeHandler(h)


def test_an_old_log_and_its_rotated_copies_move_into_logs_with_their_lines(tmp_path):
    for n, text in (("courier.log", "new\n"), ("courier.log.1", "older\n"), ("courier.log.3", "oldest\n")):
        (tmp_path / n).write_text(text, encoding="utf-8")
    (tmp_path / "token.txt").write_text("keep", encoding="utf-8")
    moved = courier.move_old_courier_log(tmp_path)
    assert sorted(moved) == ["courier.log", "courier.log.1", "courier.log.3"]
    assert (tmp_path / "logs" / NEW).read_text(encoding="utf-8") == "new\n" and (tmp_path / "logs" / (NEW + ".3")).read_text(encoding="utf-8") == "oldest\n"
    assert not (tmp_path / "courier.log").exists() and (tmp_path / "token.txt").exists(), "only the log files move"
    assert courier.move_old_courier_log(tmp_path) == [], "once"


def test_a_log_that_cannot_be_moved_stays_and_one_already_in_logs_is_never_overwritten(tmp_path, monkeypatch):
    (tmp_path / "courier.log").write_text("old\n", encoding="utf-8")
    real = os.replace

    def fail(a, b):
        raise OSError("in use")
    monkeypatch.setattr(os, "replace", fail)
    assert courier.move_old_courier_log(tmp_path) == [] and (tmp_path / "courier.log").read_text(encoding="utf-8") == "old\n", "never lost"
    monkeypatch.setattr(os, "replace", real)
    (tmp_path / "logs").mkdir(exist_ok=True)
    (tmp_path / "logs" / NEW).write_text("already\n", encoding="utf-8")
    assert courier.move_old_courier_log(tmp_path) == [] and (tmp_path / "logs" / NEW).read_text(encoding="utf-8") == "already\n" and (tmp_path / "courier.log").exists()


def test_a_log_already_in_logs_takes_the_pcs_name_with_its_rotated_copies_and_every_line(tmp_path):
    (tmp_path / "logs").mkdir()
    lines = {"courier.log": "newest\n", "courier.log.1": "one\n", "courier.log.2": "two\n", "courier.log.3": "three\n"}
    for n, text in lines.items():
        (tmp_path / "logs" / n).write_text(text, encoding="utf-8")
    (tmp_path / "courier.log").write_text("from before the logs folder\n", encoding="utf-8")
    assert courier.move_old_courier_log(tmp_path) == list(lines)
    assert {p.name: p.read_text(encoding="utf-8") for p in (tmp_path / "logs").iterdir()} == {n.replace("courier.log", NEW): t for n, t in lines.items()}
    assert (tmp_path / "courier.log").read_text(encoding="utf-8") == "from before the logs folder\n", "the name is taken: it stays, nothing is overwritten"


def test_neither_package_builder_would_ship_a_log_under_any_name():
    root = Path(courier.__file__).parent
    for script in ("installer/build.py", "scripts/build_courier_package.py"):
        assert 're.search(r"\\.log(\\.\\d+)?$"' in (root / script).read_text(encoding="utf-8"), script


def test_the_log_button_reads_from_the_new_place():
    src = Path(courier.__file__).read_text(encoding="utf-8")
    assert "read_log_tail(courier_log_path(self.settings.path.parent)" in src
    import courier_ui
    assert "courier_log_path(self.config_dir, create=True).parent" in Path(courier_ui.__file__).read_text(encoding="utf-8"), "the tray opens the logs folder"


def test_the_package_lists_need_no_change_for_a_folder_made_at_run_time():
    import json
    files = json.loads((Path(courier.__file__).parent / "courier" / "courier-files.json").read_text(encoding="utf-8"))
    assert not any("logs" in str(x) for x in files["program"] + list(files["data"])), "the folder is created when the Courier starts, so it is not a packaged file"
