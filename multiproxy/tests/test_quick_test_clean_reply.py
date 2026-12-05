"""Quick Test shows a spoken reply without its voice tags (2026-11-28), while the voice, the editor and the chat sent back to the AI keep it exactly as written."""
import json
import os
import shutil
import subprocess
import tempfile

import pytest

import quicktest_ui
import quicktest_voice_ui as qvu
import voice_service

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node isn't installed")


def node(body):
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(qvu.JS + body)
    try:
        return json.loads(subprocess.run([NODE, f.name], capture_output=True, text=True, encoding="utf-8", check=True).stdout)
    finally:
        os.unlink(f.name)


def shown(*replies):
    return node("console.log(JSON.stringify(%s.map(qtShownText)));" % json.dumps(list(replies)))


@needs_node
def test_the_tags_the_voice_knows_are_hidden_in_both_forms_and_the_spaces_tidied():
    got = shown("[emotion-determination]By the Nine, no.", "<|emotion:fear|>Run. [style-whispering] Quietly now.", "Wait, [prosody-pause], fine.",
                "Hello.[emotion-awe]Look at it.", "A [emotion-made_up] word.", "Line one [emotion-joy]\n[style-shouting]Line two")
    assert got == ["By the Nine, no.", "Run. Quietly now.", "Wait, fine.", "Hello. Look at it.", "A word.", "Line one\nLine two"]


@needs_node
def test_a_sound_tag_takes_its_written_sound_but_never_a_real_word():
    got = shown("[sfx-sigh]Haah, I suppose.", "[sfx-laughter]Haha! That's rich.", "<|sfx:cough|>Ahem. My lord.", "Fine. [sfx-sigh]Uh... fine.", "[sfx-sniff]Sniff", "[sfx-sigh]Well then.",
                "[sfx-sigh] Haah is what I said.", "[sfx-sigh]Hang on.")
    assert got == ["I suppose.", "That's rich.", "My lord.", "Fine. fine.", "[sfx-sniff]Sniff", "Well then.", "Haah is what I said.", "Hang on."]


@needs_node
def test_ordinary_brackets_and_asterisks_stay_and_a_reply_with_no_tag_is_untouched():
    plain = ["See [1] and [the door], *quietly*.", "[sad] I cannot.  Two  spaces stay.", "(emotion anger) and [emotion anger]", "  leading and trailing  ", "a <|b| c"]
    assert shown(*plain) == plain


@needs_node
def test_a_reply_that_is_only_tags_is_shown_as_written_never_empty():
    only = ["[emotion-awe]", "<|sfx:sigh|>[sfx-sigh]Haah!", "[emotion-fear] [style-whispering] ..."]
    assert shown(*only) == only


def test_what_is_shown_is_chosen_only_for_a_spoken_reply_and_everything_else_gets_the_reply_as_written():
    js = quicktest_ui.JS
    assert "qtAddTurn('assistant', speak && qtWantsSpeech() ? qtShownText(reply) : reply)" in js
    assert "qtMessages.push({role: 'assistant', content: reply});" in js and "qtSpeakReply(div, reply)" in js
    assert "qtAddCopy" not in js and "navigator.clipboard" not in js, "the reply has no Copy button (director, 2026-12-03)"
    assert "qtShownText" not in qvu.JS.split("// ---- one spoken reply ----")[1], "nothing that talks to the voice or the editor uses the shown text"


@needs_node
def test_the_text_sent_to_the_voice_and_to_the_editor_is_byte_for_byte_the_reply_the_ai_wrote():
    reply = "<|emotion:fear|>[sfx-sigh]Haah, [emotion-determination]By the Nine... [1] *x*"
    body = """
const sent = [];
const el = () => ({ append() {}, appendChild() {}, replaceChildren() {}, setAttribute() {}, prepend() {}, set textContent(v) {}, className: '', value: '', hidden: false, dataset: {} });
global.document = { createElement: el };
global.$ = id => ({ value: 'Brenuin', dataset: {} });
global.window = { localStorage: { getItem: () => '1', setItem() {} } };
global.performance = { now: () => 0 };
global.URL = { revokeObjectURL() {}, createObjectURL: () => 'blob:x' };
global.fetch = async (url, o) => { if (o && o.body) sent.push([url, o.body]); return { ok: true, headers: { get: () => '' }, json: async () => (url.endsWith('/options') ? { setUp: true, ready: true, voices: [{ id: 'a', label: 'a' }] } : { ok: false, why: 'x' }) }; };
qtDrawBar = () => {}; qtDrawHears = () => {}; qtShowSpoken = () => {}; qtAudioCtx = null;
(async () => { qtSpeakReply({ appendChild() {} }, %s); await new Promise(r => setTimeout(r, 30)); console.log(JSON.stringify(sent.map(x => [x[0], JSON.parse(x[1]).text || JSON.parse(x[1]).texts[0]]))); })();
""" % json.dumps(reply)
    sent = node(body)
    assert sorted(set(u for u, _ in sent)) == ["/quicktest/voice/hears", "/quicktest/voice/pieces", "/quicktest/voice/speak"] and all(t == reply for _, t in sent), sent


def test_the_server_side_voice_conversion_is_not_changed_and_agrees_on_what_is_a_tag():
    converted, _dropped = voice_service.convert_tags("[emotion-fear]Run. [sfx-sigh]Haah, go.", sounds=True)
    assert converted == "<|emotion:fear|>Run. <|sfx:sigh|>Haah, go.", "the voice still gets the tags and the written sound"
