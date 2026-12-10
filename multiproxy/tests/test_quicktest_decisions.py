"""Quick Test for Quick decisions (Jev) (queue: quick-test-can-test-quick-decisions, 2026-10-05). Stand-ins on 127.0.0.1 or in memory only: no real key is used or printed.
Each choice goes through the real function SkyrimNet's request goes through, says who answered and how long it took, an unavailable choice says why, and nothing is saved."""
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

import decision_test
import decision_test_ui
from tests.test_decision_order import StubEngine, deepseek, local      # noqa: F401  (local is a fixture)
from tests.test_nano_decisions import FAKE_KEY, StandIn, nano, not_installed      # noqa: F401  (nano is a fixture)

COMBAT_ANSWERS = {
    "action_choice": {"type": "choice", "choice": "flee", "confidence": 0.8, "probabilities": {"attack": 0.1, "flee": 0.8, "surrender": 0.1}},
    "fear_score": {"type": "score", "score": 7.2, "legend": {}, "probabilities": {}, "confidence": 0.6},
}


def run(test_client, who, scenario="combat"):
    r = test_client.post("/quicktest/decision", json={"who": who, "scenario": scenario})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture
def no_keys(proxy_module, monkeypatch):
    monkeypatch.setattr(proxy_module, "typesafe_api_key", None)
    monkeypatch.setattr(proxy_module, "nano_api_key", None)
    monkeypatch.setattr(proxy_module, "auth", MagicMock(session=None, is_ready=False))


class StatusStub(StubEngine):
    def status(self):
        return {"ready": True, "installed": True}


@pytest.fixture
def local_ready(proxy_module, local, monkeypatch):      # noqa: F811
    stub = local()
    stub.__class__ = StatusStub
    return stub


# ---- the scenarios and how they become real questions -------------------------------------------------------------------------------------------------
def test_there_are_four_scenarios_in_the_directors_words_in_order():
    assert [s[1] for s in decision_test.SCENARIOS] == ["Combat Survival Decision", "Stealth and Detection Routing", "Dynamic Dialogue and Bounty Check", "Stolen Goods Merchant Check"]
    state, questions = decision_test.request("combat")
    assert state.startswith("The NPC, a Whiterun Guard, currently has 15% health remaining.")
    assert questions["action_choice"] == {"type": "choice", "instructions": "Based on the state, does the guard 'attack', 'flee', or 'surrender'?",
                                          "criteria": {"attack": None, "flee": None, "surrender": None}}
    assert questions["fear_score"] == {"type": "score", "instructions": "Rate the guard's fear level from 1 to 10.", "criteria": [str(i) for i in range(1, 11)]}


def test_the_one_to_a_hundred_scale_is_sent_as_ten_bands_and_yes_no_is_a_noul():
    _, q = decision_test.request("stealth")
    assert q["alertness_score"]["criteria"] == ["1-10", "11-20", "21-30", "31-40", "41-50", "51-60", "61-70", "71-80", "81-90", "91-100"]
    assert list(q["reaction_choice"]["criteria"]) == ["ignore", "search_area", "warn_others"]
    _, m = decision_test.request("merchant")
    assert m == {"will_buy_stolen_goods": {"type": "noul", "instructions": "Answer strictly 'yes' or 'no': Will the merchant purchase this item from the player?"}}
    assert decision_test.request("nope") is None


def test_answers_read_the_way_a_person_reads_them():
    _, q = decision_test.request("combat")
    got = decision_test.read_answers(q, COMBAT_ANSWERS)
    assert got == [{"name": "action_choice", "text": "flee", "confidence": 0.8}, {"name": "fear_score", "text": "8", "confidence": 0.6}]
    _, m = decision_test.request("merchant")
    assert decision_test.read_answers(m, {"will_buy_stolen_goods": {"type": "noul", "noul": 0.9}}) == [{"name": "will_buy_stolen_goods", "text": "Yes", "confidence": 0.9}]
    assert decision_test.read_answers(m, {"will_buy_stolen_goods": {"type": "noul", "noul": 0.2}})[0]["text"] == "No"
    assert decision_test.read_answers(m, {})[0]["text"] == "No answer"


# ---- who can answer ---------------------------------------------------------------------------------------------------------------------------
def test_unavailable_choices_say_why_and_a_press_does_nothing(proxy_module, test_client, no_keys):
    o = test_client.get("/quicktest/decision/options").json()
    by = {c["id"]: c for c in o["choices"]}
    assert [c["id"] for c in o["choices"]] == ["local", "typesafe", "nanogpt", "ollama", "perplexity", "google", "inworld", "qwen", "setup"] and len(o["scenarios"]) == 4
    assert by["google"]["reason"] == "Google key needed · No Google (Gemini) key is added, so this choice is turned off."
    assert by["typesafe"]["reason"] == "TypeSafe key needed · No TypeSafe key is added, so this choice is turned off."
    assert by["nanogpt"]["reason"] == "Nano-GPT key needed · No Nano-GPT key is added, so this choice is turned off."
    assert by["local"]["reason"] in ("Model not installed · The local model isn't installed, so this choice is off.", "Model not running · The local model isn't running, so this choice is off.")
    assert by["setup"]["reason"] == "" and by["typesafe"]["paid"] and by["nanogpt"]["paid"] and not by["local"]["paid"]
    with patch.object(proxy_module, "call_typesafe_systemone", AsyncMock()) as ts:
        r = run(test_client, "typesafe")
    assert r == {"ok": False, "error": "TypeSafe key needed · No TypeSafe key is added, so this choice is turned off."} and ts.await_count == 0


def test_a_bad_request_is_refused(test_client):
    assert test_client.post("/quicktest/decision", json={"who": "magic", "scenario": "combat"}).status_code == 400
    assert test_client.post("/quicktest/decision", json={"who": "local", "scenario": "x"}).status_code == 400


# ---- each way of answering, through its real function ------------------------------------------------------------------------------------------
def test_nano_gpt_gets_the_typed_questions_and_the_line_names_it(proxy_module, test_client, nano, monkeypatch):
    not_installed(proxy_module, monkeypatch)
    nano.body = {"model": "typesafe/jev-latest", "answers": COMBAT_ANSWERS, "usage": {"input_tokens": 5, "output_tokens": 0}}
    seen = []
    real = proxy_module._record_speed

    async def spy(*a, **k):
        seen.append(k.get("provider"))
        return await real(*a, **k)
    monkeypatch.setattr(proxy_module, "_record_speed", spy)
    proxy_module.decision_handles.nano_line = "kept"
    r = run(test_client, "nanogpt")
    assert r["ok"] and len(nano.calls) == 1 and nano.calls[0]["body"]["questions"] == decision_test.request("combat")[1]
    assert r["line"].startswith("Answered by Nano-GPT (jev-latest) in ") and r["line"].endswith(" s")
    assert [a["text"] for a in r["answers"]] == ["flee", "8"] and r["asked"][0]["name"] == "action_choice"
    assert seen == ["Nano-GPT"], "recorded in Speeds under the real provider"
    assert proxy_module.decision_handles.nano_line == "kept", "the card's own line is put back"


def test_a_nano_gpt_refusal_says_so_plainly_and_names_the_next_step(proxy_module, test_client, nano, monkeypatch):
    not_installed(proxy_module, monkeypatch)
    nano.status, nano.body = 401, {"error": {"message": "bad key"}}
    r = run(test_client, "nanogpt")
    assert r["ok"] is False and r["error"] == "Key not accepted · Nano-GPT said no (your key may not be right)." and r["next"] == "Next in line: another AI standing in."
    nano.status = 402
    assert run(test_client, "nanogpt")["error"] == "No Nano-GPT balance · Nano-GPT said no (your balance may be empty)."


def test_typesafe_goes_through_its_real_call(proxy_module, test_client, no_keys, monkeypatch):
    monkeypatch.setattr(proxy_module, "typesafe_api_key", "ts-FAKE")
    not_installed(proxy_module, monkeypatch)
    ok = AsyncMock(return_value=(200, json.dumps({"answers": COMBAT_ANSWERS, "usage": {}}).encode(), "application/json"))
    with patch.object(proxy_module, "call_typesafe_systemone", ok):
        r = run(test_client, "typesafe")
    assert r["ok"] and r["line"].startswith("Answered by TypeSafe in ")
    assert ok.await_args.args[2] == decision_test.request("combat")[1]
    bad = AsyncMock(return_value=(401, json.dumps({"error": {"message": "Invalid API key"}}).encode(), "application/json"))
    with patch.object(proxy_module, "call_typesafe_systemone", bad):
        r = run(test_client, "typesafe")
    assert r["ok"] is False and r["error"] == "TypeSafe refused request · TypeSafe said no (Invalid API key)." and r["next"] == "No backup AI · Nothing else is set up to answer.", "with a TypeSafe key and no local model nothing follows it, as for SkyrimNet"


def test_the_local_model_answers_through_the_real_handler(proxy_module, test_client, no_keys, local_ready):
    local_ready.answer = AsyncMock(return_value={"answers": COMBAT_ANSWERS, "usage": {"input_tokens": 9, "output_tokens": 1}})
    r = run(test_client, "local")
    assert r["ok"] and r["line"].startswith("Answered by Kev-4B on this device in ") and local_ready.answer.await_count == 1
    local_ready.answer = AsyncMock(side_effect=proxy_module.decision_wiring.de.DecisionNotReady())
    r = run(test_client, "local")
    assert r["ok"] is False and "Local model didn't answer" in r["error"]


def test_as_set_up_follows_the_real_order_and_a_stand_in_is_never_called_jev(proxy_module, test_client, no_keys, monkeypatch):
    not_installed(proxy_module, monkeypatch)
    dseek = AsyncMock(return_value=(json.dumps({"action_choice": "flee", "fear_score": 7}), {"prompt_tokens": 30, "completion_tokens": 4}))
    monkeypatch.setattr(proxy_module, "deepseek_api_key", "k")
    with patch.object(proxy_module, "call_deepseek_direct", dseek):
        r = run(test_client, "setup")
    assert r["ok"] and r["line"].startswith("A stand-in AI answered: DeepSeek in ") and "Jev" not in r["line"] and dseek.await_count == 1


def test_as_set_up_through_nano_gpt_names_it(proxy_module, test_client, nano, monkeypatch):
    not_installed(proxy_module, monkeypatch)
    nano.body = {"model": "x", "answers": COMBAT_ANSWERS, "usage": {}}
    r = run(test_client, "setup")
    assert r["ok"] and r["line"].startswith("Answered by Nano-GPT (jev-latest) in ")


def test_it_changes_no_setting_and_saves_nothing(proxy_module, test_client, nano, monkeypatch):
    not_installed(proxy_module, monkeypatch)
    nano.body = {"model": "x", "answers": COMBAT_ANSWERS, "usage": {}}
    before = (json.dumps(proxy_module._load_config(), sort_keys=True), proxy_module.decision_handles.settings())
    proxy_module.decision_handles.last_answer = {"by": "x"}
    run(test_client, "nanogpt")
    assert (json.dumps(proxy_module._load_config(), sort_keys=True), proxy_module.decision_handles.settings()) == before
    assert proxy_module.decision_handles.last_answer == {"by": "x"}


# ---- the page ---------------------------------------------------------------------------------------------------------------------------------------
def test_the_card_is_on_the_quick_test_tab_with_its_words_and_the_cost_line(test_client):
    h = test_client.get("/").text
    pane = h[h.index('<div id="paneQuick"'):h.index('<div id="paneSpeeds"')]
    assert "sendQuickTest()" in pane and 'id="dqWho"' in pane and "Try Quick decisions" not in pane, "the chat test is still there; the card title replaces the old heading"
    for w in (">Who answers<", ">Scenario<", ">Answers<", "The answers show here."):
        assert w in decision_test_ui.PANE_HTML, w
    assert "Start here" not in decision_test_ui.PANE_HTML and "dqWhoHint" not in decision_test_ui.PANE_HTML
    assert "const DQ_COST = 'This sends one real request.';" in decision_test_ui.JS
    assert "if (which === 'quick') dqOpened();" in h
    assert "innerHTML" not in decision_test_ui.JS, "what the server sent goes in as text"


# ---- Custom (write your own) (5.1) ------------------------------------------------------------------------------------------------------------------
def custom(**k):
    base = {"scene": "A wolf blocks the road at dusk.", "question": "What does the courier do?", "kind": "choice", "choices": " run , fight,hide ", "from": "1", "to": "10"}
    base.update(k)
    return base


def test_a_custom_pick_one_score_and_yes_or_no_build_the_right_typed_question():
    state, q, asked = decision_test.custom_request(custom())
    assert state == "A wolf blocks the road at dusk." and asked == [{"name": "your_question", "text": "What does the courier do?"}]
    assert q == {"your_question": {"type": "choice", "instructions": "What does the courier do?", "criteria": {"run": None, "fight": None, "hide": None}}}, "choices as typed, trimmed"
    _, q, _ = decision_test.custom_request(custom(kind="score", **{"from": "1", "to": "5"}))
    assert q["your_question"] == {"type": "score", "instructions": "What does the courier do?", "criteria": ["1", "2", "3", "4", "5"]}
    _, q, _ = decision_test.custom_request(custom(kind="score", **{"from": "1", "to": "25"}))
    assert len(q["your_question"]["criteria"]) == 10 and q["your_question"]["criteria"][0] == "1-2" and q["your_question"]["criteria"][-1] == "23-25", "banded, and the top numbers are kept"
    assert decision_test.levels(1, 100) == decision_test.request("stealth")[1]["alertness_score"]["criteria"] == [f"{i}-{i + 9}" for i in range(1, 100, 10)], "1 to 100 is unchanged"
    _, q, _ = decision_test.custom_request(custom(kind="noul"))
    assert q == {"your_question": {"type": "noul", "instructions": "What does the courier do?"}}


BAD = [
    (dict(scene="  "), "Scene missing · Write the scene."),
    (dict(scene="x" * 4001), "Scene too long · Keep the scene under 4,000 characters."),
    (dict(question=""), "Question missing · Write the question."),
    (dict(question="x" * 301), "Question too long · Keep the question under 300 characters."),
    (dict(kind="poem"), "Answer type not valid · Pick an answer type."),
    (dict(choices="run"), "Choices not valid · Give 2 to 10 different choices, separated by commas."),
    (dict(choices="run, Run"), "Choices not valid · Give 2 to 10 different choices, separated by commas."),
    (dict(choices=",".join(f"c{i}" for i in range(11))), "Choices not valid · Give 2 to 10 different choices, separated by commas."),
    (dict(choices="run, " + "x" * 41), "Choice too long · Keep each choice under 40 characters."),
    (dict(kind="score", **{"from": "5", "to": "5"}), "Score range not valid · Use whole numbers from -1000 to 1000, with From smaller than To."),
    (dict(kind="score", **{"from": "1.5", "to": "9"}), "Score range not valid · Use whole numbers from -1000 to 1000, with From smaller than To."),
    (dict(kind="score", **{"from": "1", "to": "1001"}), "Score range not valid · Use whole numbers from -1000 to 1000, with From smaller than To."),
]


@pytest.mark.parametrize("change,line", BAD)
def test_each_bad_custom_input_is_refused_with_its_line(change, line):
    assert decision_test.custom_request(custom(**change)) == (None, line, None)


def test_the_route_sends_a_custom_question_down_the_same_path_and_refuses_a_bad_one(proxy_module, test_client, nano, monkeypatch):
    not_installed(proxy_module, monkeypatch)
    nano.body = {"model": "x", "answers": {"your_question": {"type": "choice", "choice": "hide", "confidence": 0.7}}, "usage": {}}
    r = test_client.post("/quicktest/decision", json={"who": "nanogpt", "scenario": "custom", "custom": custom()}).json()
    sent = nano.calls[0]["body"]
    assert r["ok"] and sent["state"] == "A wolf blocks the road at dusk." and sent["questions"] == decision_test.custom_request(custom())[1]
    assert r["asked"] == [{"name": "your_question", "text": "What does the courier do?"}] and r["answers"] == [{"name": "your_question", "text": "hide", "confidence": 0.7}]
    bad = test_client.post("/quicktest/decision", json={"who": "nanogpt", "scenario": "custom", "custom": custom(choices="run")})
    assert bad.status_code == 400 and bad.json()["error"]["message"] == "Choices not valid · Give 2 to 10 different choices, separated by commas." and len(nano.calls) == 1
    nano.body = {"model": "x", "answers": COMBAT_ANSWERS, "usage": {}}
    assert run(test_client, "nanogpt")["ok"] and nano.calls[1]["body"]["questions"] == decision_test.request("combat")[1], "a canned scene still works"


def test_the_card_offers_custom_last_with_the_chat_cards_fields_and_lines_up_with_the_answers(test_client):
    o = test_client.get("/quicktest/decision/options").json()
    assert o["custom"]["name"] == "Custom (write your own)" and o["custom"]["purpose"] == "Tests your own scene and question." and o["custom"]["words"] == decision_test.CHECK_WORDS
    assert "dqData.scenarios.concat(dqData.custom ? [dqData.custom] : [])" in decision_test_ui.JS, "Custom comes last"
    p = decision_test_ui.PANE_HTML
    for w in ('>Scene</label><textarea id="dqScene" rows="3">', '>Question</label><input id="dqQuestion" type="text">', ">Answer type</label>",
              '<option value="choice">Pick one</option><option value="score">Score</option><option value="noul">Yes or no</option>',
              '>Choices <span class="dq-note">(comma-separated)</span>', 'placeholder="attack, flee, surrender"', 'id="dqFrom" type="number" step="1" value="1"',
              'id="dqTo" type="number" step="1" value="10"', 'class="qc-row r2 dq-pick"'):
        assert w in p, w
    assert ".qc-row.r2.dq-pick { grid-template-columns:minmax(0, 1fr) minmax(0, 1fr); column-gap:14px; margin-bottom:20px }" in decision_test_ui.CSS, "20 px under the pickers"
    assert "dqPurpose" not in p and "qsPurpose('decision', custom ? dqData.custom.purpose : '')" in decision_test_ui.JS


def test_the_decision_page_has_the_scene_box_the_questions_table_and_the_answers_table():
    p = decision_test_ui.PANE_HTML
    assert p.index('id="dqSceneField"') < p.index('id="dqState"') < p.index('id="dqQsField"') < p.index('>Questions<') < p.index('id="dqQs"') < p.index('id="dqBtn"')
    assert 'class="qc-actions dq-acts"' in p and ".dq-acts { justify-content:flex-end; margin-top:auto; padding-top:10px; border-top:1px solid var(--line) }" in decision_test_ui.CSS, \
        "Send at the right, in Try a provider's actions row with the thin line above it"
    assert "min-height:360px" not in decision_test_ui.CSS and "dq-ans { min-height" not in decision_test_ui.CSS, "no fixed height on Answers: both panes stretch to the taller one"
    assert p.index('id="dqOut"') < p.index('id="dqBy"') and ".qt-timing.dq-by { margin-top:auto;" in decision_test_ui.CSS, "the answered-by line at the bottom of the pane"
    assert "min-height:200px" in decision_test_ui.CSS and "#dqScene { min-height:160px }" in decision_test_ui.CSS
    js = decision_test_ui.JS
    assert "(s && s.questions) || []).flatMap(q => [dqCell('name', q.name), dqCell('', q.text)])" in js
    assert "dqCell('name', name), dqCell('ans', text), dqCell('conf'" in js and "'% sure'" in js and ".dq-row .ans { color:var(--text); font-weight:700 }" in decision_test_ui.CSS
    assert "What was asked" not in js


@pytest.mark.skipif(__import__("tests.test_other_pcs_screen", fromlist=["NODE"]).NODE is None, reason="Node isn't installed")
def test_the_page_checks_the_same_as_the_server():
    import subprocess
    import tempfile
    import os
    from tests.test_other_pcs_screen import NODE
    js = ("const dqData = { custom: " + json.dumps(decision_test.custom_info()) + " };\n" + decision_test_ui.JS.split("// The same checks as the server")[1].split("// A check that didn't pass")[0].split("\n", 1)[1]
          + "\nconsole.log(JSON.stringify(" + json.dumps([custom(**c) for c, _ in BAD] + [custom(), custom(kind="noul"), custom(kind="score")]) + ".map(dqCheck)));\n")
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(js)
    try:
        out = subprocess.run([NODE, f.name], capture_output=True, timeout=30)
    finally:
        os.unlink(f.name)
    assert out.returncode == 0, out.stderr.decode("utf-8", "replace")
    assert json.loads(out.stdout.decode("utf-8")) == [line for _, line in BAD] + ["", "", ""]


def test_the_answers_header_holds_the_time_and_the_bottom_line_only_who_answered(proxy_module, test_client, nano, monkeypatch):
    """(2026-12-05) As Try a provider's Reply header: the measured time is a small tag at the right of the Answers header; the line at the bottom says who answered."""
    p = decision_test_ui.PANE_HTML
    assert '<div class="qc-rh"><span>Answers</span><span class="qc-tags" id="dqTags"></span></div>' in p
    js = decision_test_ui.JS
    assert "$('dqBy').textContent = r.by || r.line || '';" in js and "dqSetTime(typeof r.seconds === 'number' ? r.seconds.toFixed(1) + ' s' : '');" in js
    assert "tag.className = 'qc-tag'" in js and "$('dqBy').textContent = ''; dqSetTime('');" in js, "the time goes with the answers"
    not_installed(proxy_module, monkeypatch)
    nano.body = {"model": "typesafe/jev-latest", "answers": COMBAT_ANSWERS, "usage": {"input_tokens": 5, "output_tokens": 0}}
    r = run(test_client, "nanogpt")
    assert r["ok"] and r["by"] == "Answered by Nano-GPT (jev-latest)" and r["line"] == r["by"] + " in " + str(r["seconds"]) + " s"


def test_the_tests_line_sits_under_the_pickers_on_both_cards(test_client):
    """(2026-12-05) "Tests ..." just under the pickers, above the panes, on Try a provider and on Try a Quick decision."""
    h = test_client.get("/").text
    prov = h[h.index('<div id="qsBody-provider">'):]
    assert prov.index('class="qc-row r4"') < prov.index('<div class="qc-purp-line" id="qsPurp-provider" hidden></div>') < prov.index('class="qc-split"')
    p = decision_test_ui.PANE_HTML
    assert p.index('class="qc-row r2 dq-pick"') < p.index('<div class="qc-purp-line" id="qsPurp-decision" hidden></div>') < p.index('class="qc-split"')
