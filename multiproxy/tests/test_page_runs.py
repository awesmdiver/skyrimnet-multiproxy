"""The whole dashboard page, actually run (2026-11-22). The existing page tests only check that each script parses; a `let`/`const` used before its line has run ("Cannot access 'x' before
initialization") parses fine and then stops the page: the Overview, Settings and the welcome never draw. This runs the whole assembled script in a stand-in page (Node, a fake `document`
and `fetch`, tests/page_harness.js) through start-up, each tab and the welcome, once per address the page can be opened with (a refresh on #settings was what broke 4.3.1-test5; fixed in test6), and
fails on any ReferenceError or SyntaxError. (Other errors are left alone: the stand-in answers every request with an empty object, which real code is right to complain about.)"""
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node isn't installed")
HARNESS = Path(__file__).resolve().parent / "page_harness.js"


def _run_page(test_client, tmp_path, hash_=""):
    html = test_client.get("/").text
    page = max(re.findall(r"<script[^>]*>(.*?)</script>", html, re.S), key=len)
    f = tmp_path / "page.js"
    f.write_text(page, encoding="utf-8")
    # The whole page defines steps_ui.py's helper itself: run it without the copy conftest.py preloads for one-tab harnesses (NODE_OPTIONS --require steps_prelude.js),
    # or every one of the helper's names is declared twice and the page script stops at its first line ("Identifier ... has already been declared").
    env = {**os.environ, "NODE_OPTIONS": re.sub(r'--require "[^"]*steps_prelude\.js"', "", os.environ.get("NODE_OPTIONS", "")).strip()}
    r = subprocess.run([NODE, str(HARNESS), str(f), hash_], capture_output=True, text=True, timeout=120, encoding="utf-8", env=env)
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(r.stdout.strip().splitlines()[-1])["errors"]


@needs_node
@pytest.mark.parametrize("hash_", ["", "#settings", "#help", "#help/which-ai", "#quick-switch", "#get-started", "#routing", "#voice", "#setup/openai"])
def test_the_whole_page_starts_and_opens_every_tab_and_the_welcome_without_a_reference_error(test_client, tmp_path, hash_):
    errors = _run_page(test_client, tmp_path, hash_)
    assert not errors, "\n".join(errors)
