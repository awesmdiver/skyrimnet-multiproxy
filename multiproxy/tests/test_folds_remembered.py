"""Folds stay as the person left them after a reload, a restart or an update (steps_ui.py's one fold store, kept in the browser's localStorage)."""

import json
import shutil
import subprocess

import pytest

import steps_ui

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(not NODE, reason="node is not installed")

# Each "page" is the helper loaded fresh over the same browser storage, which is what a reload is.
HARNESS = """
const saved = {};
const storage = { getItem: k => (k in saved ? saved[k] : null), setItem: (k, v) => { saved[k] = String(v); } };
const load = store => new Function('localStorage', 'document', 'window', %s +
  '\\nreturn { open: mpFoldOpen, set: mpFoldSet, click: mpFoldClick, toggled: mpFoldToggled, attrs: mpFoldAttrs };')(store, {}, {});
"""


def run(body):
    src = HARNESS % json.dumps(steps_ui.JS) + "const out = [];\n" + body + "\nprocess.stdout.write(JSON.stringify(out));"
    done = subprocess.run([NODE, "-"], input=src, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_the_persons_own_choice_comes_back_after_a_reload():
    assert run("""
      let p = load(storage);
      p.click({ preventDefault() {} }, 'a', true);          // closed by hand
      p.set('b', true);                                     // opened by hand
      p = load(storage);
      out.push(p.open('a', true), p.open('b', false), p.open('b'));
    """) == [False, True, True]


def test_a_fold_that_closed_because_the_thing_got_set_up_does_not_open_again():
    assert run("""
      let p = load(storage);
      out.push(p.open('engine', true), p.open('engine', false));          // not set up, then set up
      p = load(storage);
      out.push(p.open('engine', true));                                  // after an update the engine is still starting
      p.set('engine', true);
      out.push(load(storage).open('engine', true));                      // their own click still wins
    """) == [True, False, False, True]


def test_a_fold_never_seen_or_only_seen_open_behaves_as_before():
    assert run("""
      let p = load(storage);
      out.push(p.open('new', true), p.open('plain'), p.open('busy', null));
      p = load(storage);
      out.push(p.open('new', true), p.open('plain', true), p.open('busy', true));          // none of these was a "set up" close
    """) == [True, False, False, True, True, True]


def test_the_toggle_a_newly_drawn_fold_sends_is_not_a_click():
    assert run("""
      let p = load(storage);
      p.open('x', true); p.toggled('x', { open: true });          // drawn open: the browser sends 'toggle' by itself
      out.push(load(storage).open('x', false));
      p.open('y', true); p.toggled('y', { open: false });         // the person closed it
      out.push(load(storage).open('y', true));
      p.toggled('y', { open: true });                             // and opened it again
      out.push(load(storage).open('y', false));
      p.open('z', true); p.toggled('z', { open: false, isConnected: false });          // an element already drawn over
      out.push(load(storage).open('z', true));
    """) == [False, False, True, True]


def test_a_browser_that_will_not_store_still_works_while_the_page_is_open():
    assert run("""
      const p = load({ getItem: () => { throw new Error('blocked'); }, setItem: () => { throw new Error('blocked'); } });
      out.push(p.open('a', true));
      p.set('a', false);
      out.push(p.open('a', true), p.attrs('a', true).indexOf(' open') === 0);
    """) == [True, False, False]
