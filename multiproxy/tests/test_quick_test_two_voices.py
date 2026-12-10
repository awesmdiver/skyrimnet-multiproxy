"""Quick Test (2026-12-02): a new Scenario, Provider or Model clears the Reply (and a reply still on its way is never drawn), a new decision scenario or "Who answers"
clears the Answers, and a scenario with two speakers gets a voice each: one picker per speaker, each "Name: ..." line spoken in that speaker's voice without the name."""
import json
import os
import shutil
import subprocess
import tempfile

import pytest

import decision_test_ui
import quicktest_ui
import quicktest_voice_ui as qvu

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node isn't installed")

# A small stand-in page: elements with the few things the Quick Test code touches.
DOM = r"""
const made = {};
function el(tag) {
  const e = { tag: tag, children: [], dataset: {}, hidden: false, disabled: false, value: '', textContent: '', className: '', style: {}, options: [],
    appendChild(c) { this.children.push(c); return c; }, append(...cs) { this.children.push(...cs); }, prepend(...cs) { this.children.unshift(...cs); },
    replaceChildren(...cs) { this.children = cs; }, remove() {}, setAttribute() {}, focus() {}, querySelector() { return { textContent: '' }; },
    addEventListener() {}, classList: { toggle() {}, contains() { return false; } },
    querySelectorAll(sel) { const out = []; const walk = n => { for (const c of n.children || []) { if (typeof c === 'object') { if (c.tag === sel) out.push(c); walk(c); } } }; walk(this); return out; } };
  return e;
}
global.document = { createElement: el, addEventListener() {} };
global.$ = id => made[id] || (made[id] = el('div'));
const store = {};
global.window = { localStorage: { getItem: k => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); } } };
global.performance = { now: () => 0 };
global.location = { origin: 'http://127.0.0.1' };
global.URL = { revokeObjectURL() {}, createObjectURL: () => 'blob:x' };
"""


def node(body):
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(DOM + quicktest_ui.JS + qvu.JS + body)
    try:
        done = subprocess.run([NODE, f.name], capture_output=True, text=True, encoding="utf-8", timeout=60)
        assert done.returncode == 0, done.stderr
        return json.loads(done.stdout)
    finally:
        os.unlink(f.name)


@needs_node
def test_a_two_speaker_reply_is_split_by_name_and_the_names_are_not_spoken():
    reply = ("Nazeem: Ah, Carlotta, have you been to the Cloud District?\n"
             "**Carlotta:** [emotion-annoyed]Not interested, Nazeem.\n"
             "[style-whisper]Carlotta Valentia: Move along.\n"
             "*She turns away.*\n"
             "\n"
             "Nazeem: Well, I never.")
    out = node("console.log(JSON.stringify(qtSpeakerParts(%s, ['Nazeem', 'Carlotta Valentia'])));" % json.dumps(reply))
    assert out == [
        {"speaker": "Nazeem", "text": "Ah, Carlotta, have you been to the Cloud District?"},
        {"speaker": "Carlotta Valentia", "text": "[emotion-annoyed]Not interested, Nazeem.\n[style-whisper]Move along."},
        {"speaker": "Nazeem", "text": "*She turns away.*\nWell, I never."},          # (a line with no name goes to the first speaker)
    ]


@needs_node
def test_scenario_four_gets_a_named_picker_per_speaker_and_each_turn_is_asked_for_in_its_own_voice_in_order():
    body = r"""
global.SCENARIOS = { 1: { speakers: undefined }, 4: { speakers: ['Nazeem', 'Carlotta Valentia'] } };
$('testScenario').value = '4';
store['quicktest.speak'] = '1';
store['quicktest.voice'] = 'b';                                   // the single pick: a new speaker starts on it
store['quicktest.voice.4.Carlotta Valentia'] = 'c';               // ...unless that speaker has its own pick for this scenario
const sent = [];
global.Audio = function () { const a = this; a.play = () => { setTimeout(() => a.onended && a.onended(), 1); return Promise.resolve(); }; a.pause = () => {}; };
const wav = Buffer.from('RIFF').toString('base64');
global.atob = s => Buffer.from(s, 'base64').toString('binary');
global.fetch = async (url, o) => {
  const body = o && o.body ? JSON.parse(o.body) : null;
  if (body) sent.push([url, body]);
  const data = url.endsWith('/options') ? { setUp: true, ready: true, program: 'Higgs', device: 'this device', voices: [{ id: 'a', label: 'A' }, { id: 'b', label: 'B' }, { id: 'c', label: 'C' }] }
    : url.endsWith('/hears') ? { ok: true, words: body.text, how: '', takesHow: false, moods: [] } : { wav: wav };
  return { ok: true, headers: { get: () => 'application/json' }, json: async () => data };
};
(async () => {
  await qtVoiceRefresh();
  const pickers = $('qtVoicePicks').children.map(box => [box.children[0].textContent, box.children[1].value]);
  const turn = el('div');
  qtSpeakReply(turn, 'Nazeem: Hello, my dear.\nCarlotta Valentia: Go away.');
  await new Promise(r => setTimeout(r, 80));
  const v = qtSpoken[0];
  console.log(JSON.stringify({ pickers: pickers,
    spoken: sent.filter(x => x[0].endsWith('/speak')).map(x => [x[1].voice, x[1].text]),
    hears: v.hears.parts.map(p => [p.speaker, p.words]), state: v.state, kept: v.urls.length }));
})();
"""
    out = node(body)
    assert out["pickers"] == [["Nazeem", "b"], ["Carlotta Valentia", "c"]]
    assert out["spoken"] == [["b", "Hello, my dear."], ["c", "Go away."]]
    assert out["hears"] == [["Nazeem", "Hello, my dear."], ["Carlotta Valentia", "Go away."]]
    assert out["state"] == "ready" and out["kept"] == 2          # (both turns are kept for Play again)


@needs_node
def test_a_new_scenario_clears_the_reply_and_a_reply_still_on_its_way_is_never_drawn():
    body = r"""
let answer;
global.fetch = (url) => url.endsWith('/options') ? Promise.resolve({ ok: true, json: async () => ({ setUp: false }) })
  : new Promise(r => { answer = r; });
qtModelId = 'm';
qtMessages = [{ role: 'system', content: 's' }];
const sending = qtSendReal('Hi');
(async () => {
  await new Promise(r => setTimeout(r, 10));
  qtResetReply();                                       // the player picks another scenario while the old reply is on its way
  answer({ ok: true, status: 200, json: async () => ({ choices: [{ message: { content: 'Dragons!' } }] }) });
  await sending;
  console.log(JSON.stringify({ transcript: $('qtTranscript').children.length, empty: $('qtEmpty').hidden, composer: $('qtComposer').hidden,
    tags: $('qtTags').children.length, input: $('qtInput').value, busy: qtBusy, send: $('testBtn').textContent, history: qtMessages.length }));
})();
"""
    out = node(body)
    assert out == {"transcript": 0, "empty": False, "composer": True, "tags": 0, "input": "", "busy": False, "send": "Send", "history": 0}


def test_scenario_provider_and_model_changes_clear_the_reply_and_the_decision_card_clears_its_answers(test_client):
    html = test_client.get("/").text
    assert 'onchange="qtScenarioChanged()"' in html and "  qtRlLeave();\n  qtRlDrawList();\n  applyScenario();\n  qtResetReply();\n" in html          # (a ready-made scenario; a Recent line opens its own way: recent_lines_ui.py)
    assert "$('testProvider').onchange = () => { fillTestModels(); qtResetReply(); };" in html
    assert "$('testModel').onchange = () => { toggleCustom(); qtResetReply(); };" in html
    assert "speakers: ['Nazeem', 'Carlotta Valentia']" in html and "Start each line with the speaker's name and a colon" in html
    assert 'onchange="dqShowCost(); dqResetAnswers()"' in decision_test_ui.PANE_HTML and 'onchange="dqShowScenario(); dqResetAnswers()"' in decision_test_ui.PANE_HTML
    assert "function dqResetAnswers() {\n  dqRun++;" in decision_test_ui.JS
