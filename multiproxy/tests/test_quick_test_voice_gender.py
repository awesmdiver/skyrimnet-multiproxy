"""Quick Test (2026-12-03): each built-in scenario has a gender, and picking it starts the Voice list on a random voice of that gender (read from the voice's name, the
way SkyrimNet names them). The player's own pick stays until another scenario is picked."""
import json
import os
import re
import shutil
import subprocess
import tempfile

import pytest

import quicktest_ui
import quicktest_voice_ui as qvu
from tests.test_quick_test_two_voices import DOM

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node isn't installed")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

VOICES = [{"id": "voice_femaleeventoned", "label": "Breeze: voice_femaleeventoned"}, {"id": "femalenord", "label": "Breeze: femalenord"},
          {"id": "malenord", "label": "Breeze: malenord"}, {"id": "maleeventoned", "label": "Breeze: maleeventoned"},
          {"id": "lydia_clip", "label": "Breeze: lydia_clip (your clip)"}, {"id": "", "label": "Breeze: built-in voice"},
          {"id": "femalechild", "label": "Breeze: femalechild"}, {"id": "malechild", "label": "Breeze: malechild"}]
FEMALE, MALE = {"voice_femaleeventoned", "femalenord"}, {"malenord", "maleeventoned"}

SETUP = r"""
global.SCENARIOS = { custom: {}, 1: { gender: 'female' }, 2: { gender: 'male' }, 3: { gender: 'any' },
  4: { gender: 'any', genders: { 'Nazeem': 'male', 'Carlotta Valentia': 'female' }, speakers: ['Nazeem', 'Carlotta Valentia'] } };
store['quicktest.speak'] = '1';
qtVoiceOpts = { setUp: true, program: 'Breeze', device: 'this device', voices: %s };
function shown() { qtVoiceDraw(); return $('qtVoicePicks').children.map(box => box.children[1].value); }
function choose(i, id) { const sel = $('qtVoicePicks').children[i].children[1]; sel.value = id; sel.onchange(); }
function scenario(key) { $('testScenario').value = key; return shown(); }
""" % json.dumps(VOICES)


def node(body):
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(DOM + quicktest_ui.JS + qvu.JS + SETUP + body)
    try:
        done = subprocess.run([NODE, f.name], capture_output=True, text=True, encoding="utf-8", timeout=60)
        assert done.returncode == 0, done.stderr
        return json.loads(done.stdout)
    finally:
        os.unlink(f.name)


@needs_node
def test_a_voice_gender_is_read_from_its_name_and_female_is_not_taken_for_male():
    out = node("console.log(JSON.stringify(%s.map(qtVoiceGender)));" % json.dumps(VOICES + [{"id": "FemaleYoungEager"}, {"id": "MaleOrc"}, {"id": "", "label": "x"}]))
    assert out == ["female", "female", "male", "male", "", "", "female", "male", "female", "male", ""]


@needs_node
def test_each_scenario_starts_on_a_random_voice_of_its_gender():
    out = node(r"""
const seen = { 1: new Set(), 2: new Set(), 3: new Set(), 4: new Set() }, nz = new Set(), cv = new Set();
for (let i = 0; i < 60; i++) {
  for (const k of ['1', '2', '3']) seen[k].add(scenario(k)[0]);
  const two = scenario('4'); nz.add(two[0]); cv.add(two[1]);
}
console.log(JSON.stringify({ f: [...seen[1]], m: [...seen[2]], any: [...seen[3]], nazeem: [...nz], carlotta: [...cv] }));
""")
    assert set(out["f"]) == FEMALE                     # (both female voices turn up: it is random, and only female, and no child voice for a grown-up)
    assert set(out["m"]) == MALE
    assert len(out["any"]) > 4                          # (a narrator takes any voice, those that can't be told included)
    assert set(out["nazeem"]) == MALE and set(out["carlotta"]) == FEMALE


@needs_node
def test_no_voice_of_that_gender_uses_one_that_cannot_be_told():
    out = node(r"""
qtVoiceOpts.voices = qtVoiceOpts.voices.filter(v => !qtVoiceGender(v) || qtVoiceGender(v) === 'female');
const got = new Set();
for (let i = 0; i < 40; i++) { scenario('1'); got.add(scenario('2')[0]); }
console.log(JSON.stringify([...got]));
""")
    assert set(out) == {"lydia_clip", ""}


@needs_node
def test_the_players_pick_stays_until_another_scenario_is_picked():
    out = node(r"""
scenario('2');
choose(0, 'voice_femaleeventoned');                  // the player wants a woman's voice for Belethor
qtVoiceRefresh = async () => qtVoiceOpts;
const kept = [shown()[0], (qtVoiceOpts = Object.assign({}, qtVoiceOpts, { voices: qtVoiceOpts.voices.slice() }), shown()[0])];
const later = new Set();
for (let i = 0; i < 20; i++) { scenario('1'); later.add(scenario('2')[0]); }
scenario('custom');
const custom = shown()[0];
console.log(JSON.stringify({ kept: kept, later: [...later], custom: custom, before: store['quicktest.voice'] }));
""")
    assert out["kept"] == ["voice_femaleeventoned", "voice_femaleeventoned"]          # (a redraw or a fresh voice list keeps it)
    assert set(out["later"]) == MALE                    # (picking another scenario and back draws a new male voice)
    assert out["custom"] == out["before"]               # (Custom keeps whatever voice is there)


@needs_node
def test_the_first_draw_after_the_update_keeps_the_voice_already_picked():
    out = node("store['quicktest.voice'] = 'voice_femaleeventoned'; console.log(JSON.stringify([scenario('2')[0], scenario('1')[0] !== undefined]));")
    assert out[0] == "voice_femaleeventoned"


def test_every_built_in_scenario_has_a_gender():
    src = open(os.path.join(ROOT, "multiproxy.py"), encoding="utf-8").read()
    block = src[src.index("const SCENARIOS = {{"):src.index("const SCENARIO_ORDER")]
    genders = dict(re.findall(r"label: ['\"](\d)\..*?['\"],\s*\n\s*gender: '(\w+)'", block))
    assert genders == {"1": "female", "2": "male", "3": "any", "4": "any", "5": "male", "6": "female"}
    assert "genders: {{ 'Nazeem': 'male', 'Carlotta Valentia': 'female' }}" in block
