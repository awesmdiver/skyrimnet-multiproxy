"""One dashboard tab after an install or upgrade, opened only when the page will load (2026-11-23)."""
import re
from pathlib import Path

import dashboard_open as do
import installer_helper as ih

ISS = (Path(__file__).resolve().parent.parent / "installer" / "multiproxy.iss").read_text(encoding="utf-8")


def test_one_opener_is_chosen():
    assert do.choose_opener(True, True) == "program"          # MultiProxy opens it; Setup's step is not offered
    assert do.choose_opener(True, False) == "program"
    assert do.choose_opener(False, True) == "setup"           # nothing else will open it: the checkbox is offered
    assert do.choose_opener(False, False) == "nobody"


def test_it_waits_until_the_address_answers_then_opens_once():
    answers = iter([False, False, True])
    opened, t = [], [0.0]
    ok = do.open_when_ready("http://127.0.0.1:8000/", 20, probe=lambda u: next(answers), opener=opened.append,
                            sleep=lambda s: t.__setitem__(0, t[0] + s), clock=lambda: t[0])
    assert ok and opened == ["http://127.0.0.1:8000/"]


def test_it_never_opens_a_page_that_does_not_load():
    opened, t = [], [0.0]
    ok = do.open_when_ready("http://127.0.0.1:8000/", 20, probe=lambda u: False, opener=opened.append,
                            sleep=lambda s: t.__setitem__(0, t[0] + s), clock=lambda: t[0])
    assert not ok and opened == [] and t[0] >= 20


def test_the_helper_has_an_open_dashboard_command(monkeypatch, capsys):
    seen = []
    monkeypatch.setattr(do, "open_when_ready", lambda url, seconds=20, **k: seen.append((url, seconds)) or True)          # (no --settings-dir: still works)
    assert ih.main(["open-dashboard", "--url", "http://127.0.0.1:8000/", "--wait", "5"]) == 0
    assert seen == [("http://127.0.0.1:8000/", 5.0)] and '"opened": true' in capsys.readouterr().out


def test_the_installer_never_opens_the_dashboard_unconditionally():
    run = ISS[ISS.index("[Run]"):ISS.index('#include "common.iss"')]
    assert "shellexec" not in run and "{code:DashboardUrl}" not in run          # no direct open of the address
    line = next(l for l in run.splitlines() if "Open the dashboard now" in l)
    assert "Check: ProgramWillNotOpenDashboard" in line and "{code:OpenDashboardArgs}" in line and "postinstall" in line
    assert "open-dashboard" in ISS and "openbrowseronstart" in ISS.lower()
    assert re.search(r"--wait 20", ISS)


def test_on_start_a_page_that_checks_in_means_no_second_window_and_none_means_open(monkeypatch):
    """(2026-12-05) A restart with the dashboard still open: the open page asks /alive within the wait, so no second window; with no page, it opens as before."""
    for checks_in_after, should_open in ((1.5, False), (None, True)):
        monkeypatch.setattr(do, "_page_seen_at", None)
        opened, said, t = [], [], [100.0]

        def sleep(s, after=checks_in_after):
            t[0] += s
            if after is not None and t[0] >= 100.0 + after and do._page_seen_at is None:
                do.page_seen(clock=lambda: t[0])          # the open page's next /alive

        ok = do.open_when_ready("http://127.0.0.1:8000/", 20, probe=lambda u: True, opener=opened.append, sleep=sleep, clock=lambda: t[0],
                                check_in=do.CHECK_IN_SECONDS, log=said.append)
        assert ok is should_open and opened == (["http://127.0.0.1:8000/"] if should_open else [])
        assert said == [do.OPENED if should_open else do.ALREADY_OPEN]
        assert t[0] - 100.0 <= do.CHECK_IN_SECONDS + do.POLL_SECONDS, "waits no longer than the check-in time"
    monkeypatch.setattr(do, "_page_seen_at", 50.0)          # a page seen BEFORE the address answered (an old one) does not count
    t = [100.0]
    opened = []
    assert do.open_when_ready("http://x/", 20, probe=lambda u: True, opener=opened.append, sleep=lambda s: t.__setitem__(0, t[0] + s), clock=lambda: t[0], check_in=4.0)


def test_alive_tells_the_opening_a_page_is_open(test_client, monkeypatch):
    monkeypatch.setattr(do, "_page_seen_at", None)
    assert test_client.get("/alive").json()["ok"] is True and do._page_seen_at is not None


def test_a_page_seen_lately_is_remembered_across_programs(tmp_path, monkeypatch):
    """(2026-12-06) The memory file: written by /alive (at most every 10 s), read by the next program and the installer's step."""
    f = tmp_path / do.MEMORY_FILE_NAME
    monkeypatch.setattr(do, "memory_file", str(f))
    monkeypatch.setattr(do, "_saved_at", 0.0)
    do.page_seen(wall=lambda: 1000.0)
    assert do.page_open_recently(str(f), wall=lambda: 1100.0)
    assert not do.page_open_recently(str(f), wall=lambda: 1000.0 + do.RECENT_SECONDS + 1)          # an old one does not count
    assert not do.page_open_recently(str(tmp_path / "nope.txt")) and not do.page_open_recently(None)
    f.write_text("junk")
    assert not do.page_open_recently(str(f))


def test_a_tab_that_was_open_gets_longer_to_come_back_before_a_window_opens(tmp_path, monkeypatch):
    """The cause: a background tab checked in too slowly for the 4 s wait, so the restart opened a second window next to it."""
    f = tmp_path / "seen.txt"
    f.write_text("1000.0")
    for tab_returns_after, should_open in ((30.0, False), (None, True)):
        monkeypatch.setattr(do, "_page_seen_at", None)
        opened, t = [], [100.0]

        def sleep(s, after=tab_returns_after):
            t[0] += s
            if after is not None and t[0] >= 100.0 + after and do._page_seen_at is None:
                do.page_seen(clock=lambda: t[0])

        ok = do.open_when_ready("http://x/", 20, probe=lambda u: True, opener=opened.append, sleep=sleep, clock=lambda: t[0], check_in=do.CHECK_IN_SECONDS,
                                recent_file=str(f), wall=lambda: 1100.0)
        assert ok is should_open and len(opened) == int(should_open)
    f.write_text("0.0")                                   # no page seen lately: only the short wait
    t, opened = [100.0], []
    assert do.open_when_ready("http://x/", 20, probe=lambda u: True, opener=opened.append, sleep=lambda s: t.__setitem__(0, t[0] + s), clock=lambda: t[0],
                              check_in=do.CHECK_IN_SECONDS, recent_file=str(f), wall=lambda: 1100.0) and t[0] - 100.0 <= do.CHECK_IN_SECONDS + do.POLL_SECONDS


def test_the_installer_step_opens_nothing_when_a_tab_was_open_but_opens_on_a_fresh_install(tmp_path, monkeypatch, capsys):
    f = tmp_path / do.MEMORY_FILE_NAME
    opened = []
    monkeypatch.setattr(do, "webbrowser", type("W", (), {"open": staticmethod(opened.append)}))
    monkeypatch.setattr(do, "answers", lambda url, timeout=1.5: True)
    f.write_text(repr(__import__("time").time() - 20))                     # a tab checked in 20 s ago
    assert ih.main(["open-dashboard", "--url", "http://x/", "--wait", "1", "--settings-dir", str(tmp_path)]) == 0
    assert '"opened": false' in capsys.readouterr().out and opened == []
    f.unlink()                                                             # a fresh install: nothing was ever open
    assert ih.main(["open-dashboard", "--url", "http://x/", "--wait", "1", "--settings-dir", str(tmp_path)]) == 0
    assert '"opened": true' in capsys.readouterr().out and opened == ["http://x/"]


def test_the_installer_passes_the_settings_folder_to_the_step():
    assert "--settings-dir ' + Quoted(SettingsFolder)" in ISS
