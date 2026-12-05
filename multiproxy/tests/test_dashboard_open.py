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
    monkeypatch.setattr(do, "open_when_ready", lambda url, seconds=20, **k: seen.append((url, seconds)) or True)
    assert ih.main(["open-dashboard", "--url", "http://127.0.0.1:8000/", "--wait", "5"]) == 0
    assert seen == [("http://127.0.0.1:8000/", 5.0)] and '"opened": true' in capsys.readouterr().out


def test_the_installer_never_opens_the_dashboard_unconditionally():
    run = ISS[ISS.index("[Run]"):ISS.index('#include "common.iss"')]
    assert "shellexec" not in run and "{code:DashboardUrl}" not in run          # no direct open of the address
    line = next(l for l in run.splitlines() if "Open the dashboard now" in l)
    assert "Check: ProgramWillNotOpenDashboard" in line and "{code:OpenDashboardArgs}" in line and "postinstall" in line
    assert "open-dashboard" in ISS and "openbrowseronstart" in ISS.lower()
    assert re.search(r"--wait 20", ISS)
