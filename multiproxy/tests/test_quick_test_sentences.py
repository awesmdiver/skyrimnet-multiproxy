"""Quick Test speaks a reply sentence by sentence, like the game (2026-12-02): the server's one rule for cutting a reply into short lines (`reply_pieces`, the
/quicktest/voice/pieces route), and the page asking for one piece at a time, keeping each for Play again, and saying so when one piece failed."""
import json

import pytest

import quicktest_voice as qv
from test_quick_test_two_voices import needs_node, node

LONG = ("Ah, the dragon who would be king. [emotion-pride]I have watched the world turn for longer than your kind has had words for it. "
        "Yes. Speak, Dovahkiin! What would you ask of me?\n[style-whisper]Do not keep an old one waiting… the Thu'um grows restless, as do I, "
        "and the mountain has long memories.")


def test_a_reply_is_cut_into_sentences_short_ones_joined_and_tags_kept_with_their_words():
    pieces = qv.reply_pieces(LONG)
    assert pieces == [
        "Ah, the dragon who would be king.",
        "[emotion-pride]I have watched the world turn for longer than your kind has had words for it.",
        "Yes. Speak, Dovahkiin! What would you ask of me?",            # ("Yes." and "Speak, Dovahkiin!" are too short to be requests of their own)
        "[style-whisper]Do not keep an old one waiting…",               # (a line break ends a piece too; the tag stays with its words)
        "the Thu'um grows restless, as do I, and the mountain has long memories.",
    ]
    assert " ".join(pieces).split() == LONG.split()                     # (nothing lost, nothing added)


def test_short_replies_stay_whole_and_a_very_long_sentence_is_cut_at_a_comma():
    assert qv.reply_pieces("Hm.") == ["Hm."]
    assert qv.reply_pieces("Fine. Go.") == ["Fine. Go."]
    assert qv.reply_pieces("[emotion-fear]  ") == ["[emotion-fear]"]
    assert qv.reply_pieces("") == []
    long = ", ".join(["the wind over the Throat of the World carries old songs"] * 12) + "."
    pieces = qv.reply_pieces(long)
    assert len(pieces) > 1 and all(len(p) <= qv.PIECE_MAX for p in pieces) and " ".join(pieces) == long


def test_the_pieces_route_cuts_each_text(test_client):
    r = test_client.post("/quicktest/voice/pieces", json={"texts": [LONG, "Go away."]})
    assert r.status_code == 200 and r.json()["pieces"] == [qv.reply_pieces(LONG), ["Go away."]]
    assert test_client.post("/quicktest/voice/pieces", json={"texts": "x"}).json() == {"pieces": []}


# The stand-in voice: answers each piece after a few milliseconds, or fails the one asked to.
PAGE = r"""
store['quicktest.speak'] = '1';
global.SCENARIOS = { 1: {} };
$('testScenario').value = '1';
const sent = [];
let failOn = %s, inFlight = 0, most = 0;
global.Audio = function () { const a = this; a.play = () => { setTimeout(() => a.onended && a.onended(), 1); return Promise.resolve(); }; a.pause = () => {}; };
global.atob = s => Buffer.from(s, 'base64').toString('binary');
const wav = Buffer.from('RIFF').toString('base64');
global.fetch = async (url, o) => {
  const body = o && o.body ? JSON.parse(o.body) : null;
  if (body) sent.push([url, body]);
  if (url.endsWith('/options')) return { ok: true, headers: { get: () => 'application/json' }, json: async () => ({ setUp: true, ready: true, program: 'Breeze', device: 'MSI', voices: [{ id: 'a', label: 'A' }] }) };
  if (url.endsWith('/hears')) return { ok: true, headers: { get: () => 'application/json' }, json: async () => ({ ok: true, words: body.text, how: '', takesHow: false, moods: [] }) };
  if (url.indexOf('/config/') === 0) return { ok: false, status: 404, headers: { get: () => 'application/json' }, json: async () => ({}) };          // (the saved strengths: not a spoken piece)
  if (url.endsWith('/sentences')) return { ok: false, status: 404, headers: { get: () => 'application/json' }, json: async () => ({}) };          // (the sentence experiment's own route: not a spoken piece)
  if (url.endsWith('/pieces')) return { ok: true, headers: { get: () => 'application/json' }, json: async () => ({ pieces: body.texts.map(t => t.split(/(?<=[.!?])\s+/)) }) };
  inFlight++; most = Math.max(most, inFlight);
  await new Promise(r => setTimeout(r, 5));
  inFlight--;
  const bad = body.text === failOn;
  return { ok: !bad, status: bad ? 504 : 200, headers: { get: () => 'application/json' }, json: async () => (bad ? { detail: 'The voice took too long to speak that line.' } : { wav: wav }) };
};
(async () => {
  await qtVoiceRefresh();
  qtSpeakReply(el('div'), 'One line here. Two lines here. Three lines here.');
  await new Promise(r => setTimeout(r, 150));
  const v = qtSpoken[0], spokenBefore = sent.filter(x => x[0].endsWith('/speak')).length;
  qtPlayAgain(v);
  await new Promise(r => setTimeout(r, 50));
  console.log(JSON.stringify({ spoken: sent.filter(x => x[0].endsWith('/speak')).map(x => x[1].text), most: most, kept: v.urls.length, state: v.state,
    warn: v.warn, again: sent.filter(x => x[0].endsWith('/speak')).length - spokenBefore, whole: v.times && v.times.whole !== undefined }));
})();
"""


@needs_node
def test_each_piece_is_its_own_request_one_at_a_time_and_play_again_asks_for_nothing():
    out = node(PAGE % "null")
    assert out["spoken"] == ["One line here.", "Two lines here.", "Three lines here."]
    assert out["most"] == 1                                  # (one piece at a time: the next is asked for once the one before is made)
    assert out["kept"] == 3 and out["state"] == "ready" and out["warn"] == "" and out["whole"]
    assert out["again"] == 0                                 # (Play again replays what was made)


@needs_node
def test_a_piece_that_fails_is_named_and_the_rest_still_play():
    out = node(PAGE % json.dumps("Two lines here."))
    assert out["spoken"] == ["One line here.", "Two lines here.", "Three lines here."]
    assert out["kept"] == 2 and out["state"] == "ready" and out["warn"] == "Partial reply spoken · The voice couldn't speak part of the reply."
