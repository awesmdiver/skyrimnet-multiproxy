"""A missing or old Skyrim mod is flagged where you'll see it (2026-12-04): skyrim_mod_check.py, and its one warning line on the Voice tab's Ready voices card and the Overview.
Two "missing" wordings by whether Skyrim is running, and an Open button after the warning (steps_ui.py mpModOpenBtn): the mod zip in Explorer, or the release page without one."""
import json
import os
import subprocess
import tempfile
from pathlib import Path

import pytest

import ready_voices_ui
import skyrim_mod_check as smc
import steps_ui
from tests.test_check_everything_answer import NODE, run as ov_run
from tests.test_ready_voices import BASE, _card

NOW = 1_000_000.0


NOT_INSTALLED = ("⚠️ Mod not installed · The SkyrimNet MultiProxy mod isn't installed in your mod manager yet—some features won't work until you install or enable it in your mod manager "
                 "and restart the game.")          # the director's final wording (2026-12-04), after a short lead-in (DESIGN.md "A warning line has a short lead-in, then the details")
NOT_ACTIVE = ("⚠️ Mod not active · Skyrim is running, but the SkyrimNet MultiProxy mod isn't active—some features won't work until you install or enable it in your mod manager and "
              "restart the game.")


def drawn(line: str) -> str:
    """The details as the page draws them after the lead-in (steps_ui.py mpWarn): `values` become chips, ' stays as is."""
    rest = line.split(" · ", 1)[1]
    return __import__("re").sub(r"`([^`]*)`", r'<code class="mp-wl-v">\1</code>', rest.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;"))
MISSING_DISK = {"state": "missing", "version": ""}


def test_missing_when_skyrimnet_talks_and_no_mod_reported():
    r = smc.check(NOW - 10, NOW - smc.GRACE_S - 5, "", "5.0.0-test33", NOW)
    assert r == {"state": "missing", "line": NOT_ACTIVE}                 # SkyrimNet talking means the game is running


def test_not_on_disk_and_skyrim_not_running_says_not_installed():
    assert smc.check(None, None, "", "5.0.0", NOW, disk=MISSING_DISK) == {"state": "missing", "line": NOT_INSTALLED}


@pytest.mark.parametrize("running, seen", [(True, None), (False, NOW - 10)])
def test_not_on_disk_while_skyrim_runs_says_not_active(running, seen):
    r = smc.check(seen, None if seen is None else seen - 600, "", "5.0.0", NOW, disk=MISSING_DISK, game_running=running)
    assert r == {"state": "missing", "line": NOT_ACTIVE}


def test_the_mod_gets_a_fair_moment_after_skyrimnets_first_request():
    assert smc.check(NOW - 1, NOW - smc.GRACE_S + 5, None, "5.0.0", NOW)["state"] == ""


def test_out_of_date_names_both_versions():
    r = smc.check(NOW - 10, NOW - 600, "4.2.1", "5.0.0-test33", NOW)
    assert r["state"] == "old"
    assert r["line"] == "⚠️ Mod version mismatch · Mod `4.2.1`, MultiProxy `5.0.0-test33`. Install the mod from this download."


def test_a_matching_mod_shows_nothing():
    assert smc.check(NOW - 10, NOW - 600, "5.0.0-test33", "5.0.0-test33", NOW) == {"state": "", "line": ""}
    assert smc.check(NOW - 10, NOW - 600, "5.0.0", "5.0.0", NOW) == {"state": "", "line": ""}          # a release, and a mod that reports plain X.Y.Z


@pytest.mark.parametrize("mod", ["5.0.0", "5.0.0-test39", "5.0.0-test38", "v5.0.0-test40", "5.0.1", "5.1.0-test2"])
def test_a_mod_as_new_as_the_one_needed_shows_nothing_whatever_its_test_tag(mod):
    """Director, 2026-12-04: test40 said "Mod version mismatch" for a test39 mod whose code hadn't changed. Only a mod older than MOD_NEEDED_VERSION is flagged; the same
    release, a test tag of it, or a newer one says nothing (game report and disk alike)."""
    assert smc.check(NOW - 10, NOW - 600, mod, "5.0.0-test40", NOW, needed="5.0.0") == {"state": "", "line": ""}
    assert smc.check(None, None, "", "5.0.0-test40", NOW, disk={"state": "found", "version": mod}, needed="5.0.0") == {"state": "", "line": ""}


def test_a_mod_older_than_the_one_needed_shows_the_same_warning():
    r = smc.check(NOW - 10, NOW - 600, "4.3.0", "5.0.0-test40", NOW, needed="5.0.0")
    assert r["state"] == "old"
    assert r["line"] == "⚠️ Mod version mismatch · Mod `4.3.0`, MultiProxy `5.0.0-test40`. Install the mod from this download."          # (the words are unchanged)
    assert smc.check(None, None, "", "5.0.1", NOW, disk={"state": "found", "version": "5.0.0-test40"}, needed="5.0.1")["state"] == "old"          # the mod's code changed in 5.0.1
    assert smc.needs_update("4.3.0", "5.0.0") and not smc.needs_update("5.0.0-test38", "5.0.0") and not smc.needs_update("5.0.1", "5.0.0")


def test_not_installed_is_unchanged_by_the_needed_version():
    assert smc.check(None, None, "", "5.0.0-test40", NOW, disk=MISSING_DISK, needed="5.0.0")["line"] == NOT_INSTALLED
    assert smc.check(NOW - 10, NOW - 600, "", "5.0.0-test40", NOW, needed="5.0.0")["line"] == NOT_ACTIVE


def test_multiproxy_states_the_mod_it_needs_and_its_commit_and_uses_it_everywhere():
    import re
    src = (Path(smc.__file__).parent / "multiproxy.py").read_text(encoding="utf-8")
    assert re.search(r'^MOD_NEEDED_VERSION = "5\.1\.0"$', src, re.M) and re.search(r'^MOD_NEEDED_COMMIT = "07f89ffb75908d6c518038f067eec41a95eaf290"', src, re.M)
    assert src.count("needed=MOD_NEEDED_VERSION") == 2 and "skyrim_mod_check.needs_update(PLUGIN_VERSION, MOD_NEEDED_VERSION)" in src          # the warning, the welcome step, Settings


def _mod_repo_moved(tmp_path, changed: dict) -> tuple:
    """A throwaway mod repo: a first commit (the recorded one), then a commit that writes `changed` ({path: text}) as origin/master. No network."""
    import sys
    sys.path.insert(0, str(Path(smc.__file__).parent / "installer"))
    import build
    r = tmp_path / "mod"
    r.mkdir()
    git = lambda *a: subprocess.run(["git", "-C", str(r), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *a], check=True, capture_output=True, text=True).stdout.strip()
    git("init", "-q", "-b", "master")
    for p in ("src/main.cpp", "CMakeLists.txt", "README.md", "multiproxy/proxy.py"):
        (r / p).parent.mkdir(parents=True, exist_ok=True)
        (r / p).write_text("1")
    git("add", "-A")
    git("commit", "-q", "-m", "one")
    first = git("rev-parse", "HEAD")
    for p, text in changed.items():
        (r / p).parent.mkdir(parents=True, exist_ok=True)
        (r / p).write_text(text)
    git("add", "-A")
    git("commit", "-q", "-m", "two")
    git("update-ref", "refs/remotes/origin/master", git("rev-parse", "HEAD"))
    return build, r, f'MOD_NEEDED_VERSION = "5.0.0"\nMOD_NEEDED_COMMIT = "{first}"\n', first


def test_a_mod_repo_move_that_only_touches_its_readme_and_public_copy_passes_the_build(tmp_path, capsys):
    """2026-12-05: ddf6e08 changed only multiproxy/, the README, release notes and a banner, and stopped every build from main."""
    build, repo, src, first = _mod_repo_moved(tmp_path, {"README.md": "2", "RELEASE_NOTES.md": "2", "assets/banner.png": "2", "multiproxy/proxy.py": "2",
                                                         "docs/x.md": "2", "multiproxy/new/y.py": "2"})
    assert build.check_mod_needed(src, repo) == ("5.0.0", first)
    assert "but only outside the mod's code (6 files" in capsys.readouterr().out


@pytest.mark.parametrize("path", ["src/main.cpp", "CMakeLists.txt", "skse-project.json", "scripts/build.ps1"])
def test_a_mod_code_change_still_stops_the_build(tmp_path, path):
    build, repo, src, _ = _mod_repo_moved(tmp_path, {"README.md": "2", path: "2"})
    with pytest.raises(build.BuildError) as e:
        build.check_mod_needed(src, repo)
    assert "Skyrim mod's code changed" in str(e.value)


def test_the_welcome_step_counts_a_re_stamped_mod_as_current():
    import welcome_state
    step = lambda have: welcome_state.mod_step(have, "5.0.0-test40", "", "", smc.version_key, needed="5.0.0", needs_update=smc.needs_update)
    assert step("5.0.0-test39")["current"] and not step("5.0.0-test39")["older"]
    assert step("4.3.0")["older"] and not step("4.3.0")["current"]


@pytest.mark.parametrize("seen", [None, NOW - smc.TALKING_S - 1])
def test_nothing_while_skyrimnet_is_quiet(seen):
    assert smc.check(seen, None if seen is None else seen - 600, "", "5.0.0", NOW)["state"] == ""
    assert smc.check(seen, None if seen is None else seen - 600, "4.0.0", "5.0.0", NOW)["state"] == ""


# ---- on the page ----
@pytest.mark.skipif(not NODE, reason="node is needed")
def test_the_voice_tabs_ready_voices_line_says_it_first_and_keeps_its_place():
    line = smc.WORDS["missing"]
    h = _card(dict(BASE, sight="no_game", around=[], mod={"state": "missing", "line": line}))
    assert 'class="mp-wl rv-line rv-warn"' in h and '<b class="mp-wl-lead">Mod not installed</b>' in h and drawn(line) in h
    assert "Start Skyrim to ready nearby voices" not in h                 # one reserved line: the mod's warning wins it
    assert drawn(line) not in _card(dict(BASE, mod={"state": "", "line": ""}))


@pytest.mark.skipif(not NODE, reason="node is needed")
def test_the_overview_puts_it_on_its_own_line_in_the_skyrimnet_card():
    line = smc.check(NOW - 10, NOW - 600, "4.2.1", "5.0.0", NOW)["line"]
    sn = {"connected": True, "line": "Connected in-game", "preset": ""}
    o = ov_run("console.log(JSON.stringify({ on: ovSkyrimNet({ skyrimnet: %s, skyrimMod: { state: 'old', line: %s } }), off: ovSkyrimNet({ skyrimnet: %s, skyrimMod: { state: '', line: '' } }) }));"
               % (json.dumps(sn), json.dumps(line), json.dumps(sn)))
    on = o["on"]
    assert "ov-modwarn" in on and 'Mod <code class="mp-wl-v">4.2.1</code>, MultiProxy <code class="mp-wl-v">5.0.0</code>' in on
    first = on[:on.index('<div class="ov-warns">')]
    assert "ov-modwarn" not in first and 'class="ghost ov-ck"' in first        # the status and Check everything stay on the first line
    assert "ov-warns" not in o["off"] and "ov-modwarn" not in o["off"]        # the second line only while a warning shows


# ---- the Open button (steps_ui.py), on both pages ----
MOD_JS = "function mpEsc(s) { return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/\"/g, '&quot;'); }\n" + \
    steps_ui.JS[steps_ui.JS.index("// The Skyrim mod warning's Open button"):]
REL = "https://fateless.ai/example"


def _node(src: str):
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(src)
        path = f.name
    try:
        out = subprocess.run([NODE, path], capture_output=True, timeout=30)
    finally:
        os.unlink(path)
    assert out.returncode == 0, out.stderr.decode("utf-8", "replace")
    return json.loads(out.stdout.decode("utf-8"))


@pytest.mark.skipif(not NODE, reason="node is needed")
@pytest.mark.parametrize("line", [NOT_INSTALLED, NOT_ACTIVE, smc.WORDS["old"].format(mod="4.2.1", proxy="5.0.0")])
def test_the_overview_has_the_open_button_right_after_the_warning(line):
    sn = {"connected": False, "line": "Waiting for SkyrimNet", "preset": ""}
    mod = {"state": "missing", "line": line, "package": True, "releaseUrl": REL}
    o = ov_run(MOD_JS + "console.log(JSON.stringify({ on: ovSkyrimNet({ skyrimnet: %s, skyrimMod: %s }), off: ovSkyrimNet({ skyrimnet: %s, skyrimMod: { state: '', line: '' } }) }));"
               % (json.dumps(sn), json.dumps(mod), json.dumps(sn)))
    on = o["on"]
    assert '<div class="ov-top">' in on and on.count('class="ov-sn"') == 1          # the same card
    assert on.index('class="ghost ov-ck"') < on.index('<div class="ov-warns">') < on.index("ov-modwarn") < on.index("mp-modopen")   # its own line, after the first, Open after the words
    assert drawn(line) in on                                                          # the whole details (cut on screen by the line's ellipsis only) ...
    assert 'title="' + line.split(" ", 1)[1].replace("`", "").replace('"', "&quot;") + '"' in on      # ... and every word on hover
    assert 'data-pkg="1"' in on and ">Open</button>" in on
    assert "mp-modopen" not in o["off"]


@pytest.mark.skipif(not NODE, reason="node is needed")
def test_the_overview_has_no_blank_line_under_the_skyrimnet_row():
    sn = {"connected": True, "line": "Connected in-game", "preset": ""}
    o = ov_run("console.log(JSON.stringify({ match: ovAttention({ voiceMatch: { level: 'warn', name: 'Voice', line: '', tab: { to: 'voice' } } }),"
               " row: ovSkyrimNet({ skyrimnet: %s, voiceMatch: { level: 'warn', name: 'Voice', line: 'SkyrimNet is still set to Standard voice.', tab: { to: 'voice' } } }) }));"
               % json.dumps(sn))
    assert o["match"] == ""                                              # no invisible reserved line any more
    assert "ov-vm" in o["row"] and "still set to Standard voice" in o["row"]  # the voice-way warning is in the SkyrimNet card instead
    assert o["row"].index('class="ghost ov-ck"') < o["row"].index('<div class="ov-warns">') < o["row"].index("ov-vm")   # on the second line, not cut


@pytest.mark.skipif(not NODE, reason="node is needed")
def test_both_warnings_show_one_under_the_other():
    sn = {"connected": False, "line": "Waiting for SkyrimNet", "preset": ""}
    mod = {"state": "missing", "line": NOT_INSTALLED, "package": True, "releaseUrl": REL}
    o = ov_run(MOD_JS + "console.log(JSON.stringify({ row: ovSkyrimNet({ skyrimnet: %s, skyrimMod: %s, voiceMatch: { level: 'warn', name: 'Voice', line: 'SkyrimNet is still set to Streaming voice.', tab: { to: 'voice' } } }) }));"
               % (json.dumps(sn), json.dumps(mod)))
    row = o["row"]
    assert row.count('<div class="ov-warns">') == 1 and row.count(' ov-wline') == 2
    assert row.index("ov-modwarn") < row.index("mp-modopen") < row.index("ov-vm")


@pytest.mark.skipif(not NODE, reason="node is needed")
def test_the_voice_tab_has_the_open_button_on_its_reserved_line(monkeypatch):
    monkeypatch.setattr(ready_voices_ui, "JS", MOD_JS + ready_voices_ui.JS)
    h = _card(dict(BASE, sight="no_game", around=[], mod={"state": "missing", "line": NOT_INSTALLED, "package": True, "releaseUrl": REL}))
    assert 'class="mp-wl rv-line rv-warn rv-modline"' in h and drawn(NOT_INSTALLED) in h
    assert h.index(drawn(NOT_INSTALLED)) < h.index("mp-modopen")
    assert "mp-modopen" not in _card(dict(BASE, mod={"state": "", "line": ""}))


@pytest.mark.skipif(not NODE, reason="node is needed")
def test_no_zip_opens_the_release_page_and_a_zip_opens_explorer():
    o = _node(MOD_JS + """
const calls = [];
global.window = { open: (u) => calls.push(['page', u]) };
global.fetch = async (u, o) => { calls.push(['post', u, JSON.parse(o.body)]); return { ok: true }; };
const btn = html => { const m = {}; html.replace(/data-(pkg|url)="([^"]*)"/g, (_, k, v) => { m[k] = v.replace(/&amp;/g, '&'); }); return { dataset: m }; };
(async () => {
  const zip = mpModOpenBtn({ line: 'x', package: true, releaseUrl: '%(rel)s' }), nozip = mpModOpenBtn({ line: 'x', package: false, releaseUrl: '%(rel)s' });
  await mpModOpen(btn(zip)); const a = calls.splice(0);
  await mpModOpen(btn(nozip)); const b = calls.splice(0);
  console.log(JSON.stringify({ a, b, none: mpModOpenBtn({ line: 'x', package: false, releaseUrl: '' }), quiet: mpModOpenBtn({ line: '', package: true, releaseUrl: '%(rel)s' }) }));
})();
""" % {"rel": REL})
    assert o["a"] == [["post", "/config/settings/open-folder", {"what": "mod"}]]   # the Settings page's own route: Explorer with the zip selected
    assert o["b"] == [["page", REL]]                                              # a zip install: the release page, as Settings does
    assert o["none"] == "" and o["quiet"] == ""


# ---- the warning line's shape (steps_ui.py mpWarn, 2026-12-04: a short amber lead-in, then the details, values in chips) ----
@pytest.mark.skipif(not NODE, reason="node is needed")
def test_the_out_of_date_line_is_the_approved_one_line_shape():
    line = smc.check(NOW - 10, NOW - 600, "5.0.0", "5.0.0-test38", NOW, needed="5.0.1")["line"]          # (a mod older than the one needed)
    o = _node(steps_ui.JS + "\nconsole.log(JSON.stringify({ w: mpWarn(%s, { after: '<button>Open</button>' }), e: mpWarn('🛑 Could not save · Try again.'), short: mpWarn('⚠️ No model picked'),"
              " long: mpWarn('A long warning with no lead-in that goes on and on for a while, longer than the short limit.'), none: mpWarn('') }));" % json.dumps(line))
    assert o["w"] == ('<div class="mp-wl" title="Mod version mismatch · Mod 5.0.0, MultiProxy 5.0.0-test38. Install the mod from this download.">'
                      '<span class="mp-wl-sign">⚠️</span><span class="mp-wl-text"><b class="mp-wl-lead">Mod version mismatch</b><span class="mp-wl-sep"> · </span>'
                      'Mod <code class="mp-wl-v">5.0.0</code>, MultiProxy <code class="mp-wl-v">5.0.0-test38</code>. Install the mod from this download.</span>'
                      '<span class="mp-wl-after"><button>Open</button></span></div>')
    assert o["e"].startswith('<div class="mp-wl bad"') and '<span class="mp-wl-sign">🛑</span>' in o["e"]          # an error: red, the stop sign
    assert '<b class="mp-wl-lead">No model picked</b></span>' in o["short"]                                         # a short warning stays one piece, all lead-in
    assert "mp-wl-lead" not in o["long"] and "A long warning" in o["long"]                                            # a long one with no lead-in: all details, never all amber
    assert o["none"] == ""
    css = steps_ui.CSS.split(".mp-wl > .mp-wl-text {")[1].split("}")[0]
    assert "white-space:nowrap" in css and "text-overflow:ellipsis" in css and "color:var(--text)" in css         # one line, cut with an ellipsis, details in normal text
    assert "color:var(--warn-text)" in steps_ui.CSS.split(".mp-wl .mp-wl-lead {")[1].split("}")[0]
    assert "background:var(--bg)" in steps_ui.CSS.split("code.mp-wl-v {")[1].split("}")[0]
