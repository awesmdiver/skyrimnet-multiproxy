"""The Quick decisions card (Local decisions, step 2): it is in the page on the Local models tab with its exact wording, the status it draws from carries what it
needs (the address to copy, the models, who answered last), the plain download-failure message, and what the SkyrimNet steps say."""
import logging

import pytest

import decision_engine as de
import decision_ui
from tests.test_decision_order import LOCAL_ANSWER, StubEngine, deepseek, lines, local, post, ts_session      # noqa: F401  (local is a fixture)

JS = decision_ui.DECISION_JS

# Gemini's wording and the item's own lines, exactly as they must appear on the page
WORDING = [
    "SkyrimNet asks dozens of tiny background questions while you play, such as \"who is speaking next?\". MultiProxy answers them with a small model on your own device. It never writes dialogue; it only directs the flow of the game.",
    "title: 'Start here', tag: 'h3'",
    "const DC_CONNECT = 'How to connect SkyrimNet';",
    "'In SkyrimNet, open <b>AI</b> &gt; <b>Providers</b> and press <b>+ Add Custom Provider</b>.'",
    "'Type ' + mpPill(s.providerName) + ' into <b>Name</b> and paste the address above into <b>API Endpoint</b>.'",
    "'Set <b>API Style</b> to <b>' + DC_API_STYLE + '</b> and type ' + mpPill(s.apiKeyWord) + ' into <b>API Key</b>.'",
    "'Open <b>AI</b> &gt; <b>Models</b> &gt; <b>Decisions</b>, pick <b>' + esc(s.providerName) + '</b> and type ' + mpPill(s.localName) + ' into the model name.'",
    "'Press <b>Save</b>.'",
    "chip: mpChip('dcAddr', s.address)",
    "'Model to install'", "<span class=\"dc-lab\">Model</span>", "Run on</label>", "Takes effect next time it starts.", ">Install</button>", ">Cancel</button>",
    "Ready. Using system memory because your graphics card is full. Answers will be slower.",
    "Ready. Using system memory.",
    "Who answers decisions", "Drag a row", "Order", "Add a key",
    "Try the next model down if the current one takes longer than ", " seconds or is less than ", " % sure.",
    "Skip the local model if it hasn\\'t answered in",
    "Start when MultiProxy starts", "Waiting limit…", "Uninstall (frees about ",
    "Getting the engine software (one time)…", "Getting ready: doing a quick test.", "Installing, step ' + b.step + ' of ' + b.of",
    "Courier needs update",
    "Try starting with 0.8 seconds for a graphics card, or 6 seconds if you\\'re using system memory. If your PC needs a little more breathing room, you can always bump this up! If skipped, your next available provider will answer.",
    "Removes it from this PC; downloaded files",
    "Other providers aren\\'t affected.",
]


class TestThePage:
    def test_the_tab_sits_right_after_voice_and_before_routing(self, test_client):
        html = test_client.get("/").text
        assert html.index('id="tabVoice"') < html.index('id="tabDecisions"') < html.index('id="tabRouting"')
        assert 'id="paneDecisions" style="display:none"' in html and html.index('id="paneVoice"') < html.index('id="paneDecisions"') < html.index('id="paneRouting"')
        assert "function dcRender()" in html and "dcOpened()" in html and "dcClosed()" in html
        assert ">Decisions</div>" in html

    def test_local_models_has_no_card_only_a_line_pointing_at_the_tab(self, test_client):
        html = test_client.get("/").text
        pane = html[html.index('<div id="paneLocal"'):html.index('<div id="paneQuick"')]
        assert 'id="dcCard"' not in pane and 'id="dcBody"' not in pane and "Decision engine" not in pane
        assert "Quick decisions have their own tab. <a class=\"lm-link\" onclick=\"dcGoRow()\">Open Decisions</a>" in pane
        assert 'id="dcBody"' in html[html.index('<div id="paneDecisions"'):html.index('<div id="paneRouting"')]

    def test_a_link_standing_in_a_row_uses_the_button_size(self, test_client):
        html = test_client.get("/").text
        assert ".op-prog .lm-link { font-size:0.85rem }" in html
        assert "button {" in html and "font-size:0.85rem" in html[html.index("  button {"):][:200]

    @pytest.mark.parametrize("text", WORDING)
    def test_the_wording_is_exact(self, text):
        assert text in JS, text

    def test_no_jargon_and_no_jev_on_screen_except_where_it_says_what_this_replaces(self):
        visible = JS.lower().replace("ask jev when the local model isn" + chr(92) + "'t sure", "")        # the one place the director's own wording says Jev (queue: ask-jev-when-the-local-model-is-not-sure)
        for bad in ("plugin", "jev ", "typesafe's product", "llama-server", "gguf", "lora"):
            assert bad not in visible, bad

    def test_the_hint_names_the_provider_and_the_pinned_model_name(self):
        import decision_wiring as dw
        assert dw.PROVIDER_NAME == "MultiProxy Decisions" and dw.API_KEY_WORD == "multiproxy" and dw.LOCAL_NAME == "local/decisions" and dw.ORDER_NAME == "multiproxy/decisions"


class TestStatusForTheCard:
    def test_it_carries_the_address_to_copy_the_models_and_the_words(self, test_client, proxy_module, monkeypatch):
        monkeypatch.setattr(proxy_module.decision_handles, "last_answer", None)      # (an earlier test in a full run leaves a last answer behind)
        d = test_client.get("/config/decisions/status").json()
        assert d["address"] == f"http://127.0.0.1:{proxy_module.MAIN_PORT}/v1/systemone"
        assert d["providerName"] == "MultiProxy Decisions" and d["apiKeyWord"] == "multiproxy" and d["localName"] == "multiproxy/decisions"
        assert [m["key"] for m in d["models"]] == ["kev-4b", "laya", "lev", "d3-nano", "d1-3b"] and d["models"][0]["label"] == "Kev-4B" and d["models"][0]["blurb"] == "Accurate and quick."
        assert d["models"][1]["label"] == "Laya (small)" and d["models"][1]["blurb"] == "For devices with little graphics memory. Gets more questions wrong."
        assert d["models"][0]["graphicsBytes"] > 3 * 1024 ** 3 and 2.8e9 < d["models"][0]["diskBytes"] < 3.3e9
        assert d["models"][1]["graphicsBytes"] < 2 * 1024 ** 3 and d["models"][1]["diskBytes"] < 0.5e9
        assert d["installedModels"] == [] and d["typesafeKey"] is False and d["lastAnswer"] is None and d["answerOrder"] is None

    def test_it_knows_whether_a_typesafe_key_is_saved(self, test_client, proxy_module, monkeypatch):
        monkeypatch.setattr(proxy_module, "typesafe_api_key", "ts-fake")
        assert test_client.get("/config/decisions/status").json()["typesafeKey"] is True


class TestInstallFailureIsPlain:
    @pytest.mark.parametrize("raw", ["Couldn't reach the download site for Kev-4B-Q4_K_M.gguf (ClientConnectorError). Check your internet and try again; what was already downloaded is kept.",
                                     "The download site answered 404 for Kev-4B-Q4_K_M.gguf.",
                                     "Kev-4B-Q4_K_M.gguf isn't in D:\\somewhere.",
                                     "The download was interrupted. Press Download to pick up where it left off."])
    def test_a_download_that_could_not_be_made_says_so_without_an_address_or_a_folder(self, raw):
        assert de.plain_install_error(raw) == "Download failed · Couldn't download the decision model's files. Check your internet connection and try again."

    def test_other_reasons_keep_their_words(self):
        assert "safety check" in de.plain_install_error("x.gguf didn't pass its safety check (the download was damaged). Press Download to start it again.")
        assert de.plain_install_error("Press Download to start") == "Press Install to start"
        assert de.plain_install_error("Download failed safety check · `x.gguf` was damaged during download. Press **Download** to start again.") == \
            "Download failed safety check · `x.gguf` was damaged during download. Press Install to start again."          # (the lead-in and chip stay: the tab draws the warning line, 2026-12-04)
        assert de.plain_install_error("Download interrupted · Press **Download** to pick up where it left off.") == de.DOWNLOAD_FAILED

    @pytest.mark.asyncio
    async def test_an_install_that_cannot_download_ends_with_that_message(self, tmp_path):
        from tests.decision_helpers import make_engine
        engine, _, src = make_engine(tmp_path)
        (src / "model-kev-4b.gguf").unlink()
        job = engine.start_install()
        await job.task
        assert job.state == "error" and job.error == de.DOWNLOAD_FAILED and str(src) not in job.error
        await engine.close()


class TestWhoAnsweredLast:
    def test_a_local_answer_is_noted_as_the_first_choice(self, proxy_module, test_client, local):
        local()
        post(proxy_module, test_client)
        la = proxy_module.decision_handles.last_answer
        assert la["by"] == "local" and la["first"] == "local" and la["miss"] == ""

    def test_when_the_local_model_was_too_slow_and_typesafe_answered_the_card_can_say_why(self, proxy_module, test_client, local):
        local("too_slow")
        post(proxy_module, test_client, key=True, session=ts_session())
        la = proxy_module.decision_handles.last_answer
        assert la["by"] == "TypeSafe" and la["first"] == "local" and la["miss"] == "too_slow"
        assert test_client.get("/config/decisions/status").json()["lastAnswer"]["by"] == "TypeSafe"

    def test_a_stopped_model_and_a_stand_in(self, proxy_module, test_client, local):
        local("stopped")
        post(proxy_module, test_client, deepseek=deepseek())
        la = proxy_module.decision_handles.last_answer
        assert la["by"] == "DeepSeek" and la["miss"] == "not_running"

    def test_typesafe_first_and_it_failed_so_the_local_model_answered(self, proxy_module, test_client, local):
        local(answer_first="typesafe")
        post(proxy_module, test_client, key=True, session=ts_session(429, b'{"error":"x"}'))
        la = proxy_module.decision_handles.last_answer
        assert la["by"] == "local" and la["first"] == "typesafe" and la["miss"] == "typesafe"


def test_the_old_intro_and_first_step_are_gone_from_every_script():
    import local_models_ui, voice_ui, other_pcs_ui
    for mod in (decision_ui, local_models_ui, voice_ui, other_pcs_ui):
        text = "".join(v for v in vars(mod).values() if isinstance(v, str))
        for old in ("save you money", "answers them instantly on your device", "check the \"needs about", "Leave the defaults exactly as they are"):
            assert old not in text, (mod.__name__, old)
    assert "Select the recommended Kev-4B model" not in decision_ui.DECISION_JS
    # (the old first step is gone; "Press <b>Install</b>" is back only in the one-line "is not installed yet" warning, #818)
    assert decision_ui.DECISION_JS.count("Press <b>Install</b>") == 1 and " installed yet. Press <b>Install</b> to download it." in decision_ui.DECISION_JS


class TestTheNumberedList:
    """The "Who answers decisions" card: the numbered list, the sentence under it, and the lines about whoever could not answer. The card's functions run in Node against a
    stand-in page (every name the card calls but does not define is a stub that answers an empty string; esc, jsq and opDot are real here)."""

    HARNESS = r"""
const vm = require('vm');
const ghost = new Proxy({}, { has: () => true, get: (t, k) => (k in t ? t[k] : (k === Symbol.unscopables ? undefined : (k in globalThis ? globalThis[k] : () => ''))), set: (t, k, v) => { t[k] = v; return true; } });
vm.createContext(ghost);
const noop = () => new Proxy(function () {}, { get: () => noop(), apply: () => noop() });
for (const n of ['document', 'window', 'localStorage', 'navigator', 'history', 'location']) ghost[n] = noop();
ghost.esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;');
ghost.jsq = s => String(s).replace(/'/g, "\\'");
ghost.opDot = (c, t) => '<span class="op-dot ' + c + '"></span>';
ghost.lmPost = async (u, b) => { ghost.__posts.push([u, b]); return {}; };
ghost.__posts = [];
vm.runInContext(process.env.DC_JS, ghost);
const S = JSON.parse(process.env.DC_STATUS);
vm.runInContext("dcSt = " + JSON.stringify(S), ghost);
if (process.env.DC_STATS) vm.runInContext("dcStats = " + process.env.DC_STATS, ghost);
const out = {};
out.switchHtml = vm.runInContext("dcWindowSwitch()", ghost);
out.card = vm.runInContext("dcWhoCard({ installed: true, state: 'stopped', settings: dcSt.settings })", ghost);
out.cardReady = vm.runInContext("dcWhoCard({ installed: true, state: 'ready', settings: dcSt.settings })", ghost);
out.cardNone = vm.runInContext("dcWhoCard({ installed: false, state: 'not_installed', settings: dcSt.settings })", ghost);
vm.runInContext("dcDo = async fn => { await fn(); }; dcLoad = async () => {}; dcRender = () => {}", ghost);
vm.runInContext("dcOrdMove(0, 2)", ghost);
out.afterDrag = vm.runInContext("dcSt.settings.decision_order", ghost);
vm.runInContext("dcOrdKey({ key: 'ArrowUp', preventDefault() {} }, 2)", ghost);
out.afterKey = vm.runInContext("dcSt.settings.decision_order", ghost);
out.focus = vm.runInContext("dcOrdFocus", ghost);
setTimeout(() => { out.posts = ghost.__posts; console.log(JSON.stringify(out)); }, 20);
"""

    STATUS = {
        "settings": {"model": "kev-4b", "decision_order": ["perplexity", "local", "typesafe", "nano"], "ask_when_unsure": True, "sure_percent": 60, "paid_limit_seconds": 6},
        "location": "this", "thisPc": {"name": "Area-51"}, "pcs": [], "models": [{"key": "kev-4b", "label": "Kev-4B"}], "typesafeKey": False, "nanoKey": True,
        "providers": [{"id": "perplexity", "label": "My Perplexity key", "ready": True, "keyOk": True, "models": ["a", "b"], "model": "a", "labels": {"a": "Cheaper and faster"}},
                      {"id": "nano", "label": "My Nano-GPT key", "ready": True, "keyOk": True, "models": ["m1", "m2"], "model": "m1"},
                      {"id": "ollama", "label": "My Ollama decision model", "ready": False, "keyOk": True, "models": []}],
        "answerLines": {"nano": "Nano-GPT said no (your balance may be empty). Another AI answered instead."}, "lastAnswer": None,
    }

    def run(self, status=None, stats=None):
        import json, os, shutil, subprocess
        node = shutil.which("node")
        if node is None:
            pytest.skip("Node isn't installed")
        r = subprocess.run([node, "-e", self.HARNESS], capture_output=True, text=True, encoding="utf-8",
                           env=dict(os.environ, DC_JS=JS, DC_STATUS=json.dumps(status or self.STATUS), **({"DC_STATS": json.dumps(stats)} if stats else {})), timeout=60)
        assert r.returncode == 0, r.stderr[:1500]
        return json.loads(r.stdout)

    @staticmethod
    def rows(html):
        return [r for r in html.split('<tr class="dc-ord-row')[1:]]

    def test_one_numbered_row_per_service_in_the_saved_order_with_the_right_dot_and_word(self):
        h = self.run()["card"]
        rows = self.rows(h)
        assert len(rows) == 4
        names = [r.split("<b>")[1].split("</b>")[0] for r in rows]
        assert names == ["Perplexity", "Decision model", "TypeSafe", "Nano-GPT"], names
        assert [r.split('class="dc-n">')[1].split("<")[0] for r in rows] == ["1", "2", "3", "4"]
        assert "op-dot on" in rows[0] and "Ready" in rows[0] and "Cheaper and faster" in rows[0] and "<select" in rows[0]
        assert "op-dot idle" in rows[1] and "Stopped" in rows[1] and "Decision model" in rows[1] and "Kev-4B" in rows[1] and "on Area-51" not in rows[1], "the row says Decision model (MSI is another device, not a local model; director 2026-12-03); the device is in Where decisions run"
        assert "op-dot idle" in rows[2] and "No key" in rows[2] and "goProviderKey('typesafe')" in rows[2] and 'title="Add a key" aria-label="Add a key"' in rows[2] and ">Add a key<" not in rows[2] and 'class="key-ico"' in rows[2], "a service with no key stays in the list, greyed, with a key icon (no repeated text link)"
        assert "op-dot on" in rows[3] and "Ready" in rows[3] and "<select" in rows[3] and "key-ico" not in rows[3] and "key-ico" not in rows[0], "a ready row has no key icon"
        assert "<th>Order</th><th>Model</th><th>Status</th>" in h

    def test_the_four_figure_columns_sit_right_of_status_and_the_model_drop_downs_stay(self):
        stats = {"window": "today", "rows": {"perplexity": {"answered": 61, "share": 65, "certainty": 78, "passed": 12}, "local": {"answered": 0, "share": 0, "certainty": None, "passed": 3},
                                             "typesafe": {"answered": None, "share": None, "certainty": None, "passed": None}, "nano": {"answered": 9, "share": 35, "certainty": 88, "passed": 0}}}
        r = self.run(stats=stats)
        h, rows = r["card"], self.rows(r["card"])
        for head, tip in (("Answered", "Decisions this model gave the final answer to."), ("Share", "Its part of all the answers."), ("Average certainty", "How sure it said it was, on average."),
                          ("Passed on", "Times it was asked and the next model took over because it was too slow or not sure enough.")):
            assert f'<th class="dc-fig" title="{tip}">{head}</th>' in h, head
        assert h.index(">Status</th>") < h.index(">Answered</th>") < h.index(">Share</th>") < h.index(">Average certainty</th>") < h.index(">Passed on</th>")
        assert '<td class="dc-fig">61</td><td class="dc-fig dc-soft">65%</td><td class="dc-fig">78%</td><td class="dc-fig">12</td>' in rows[0]
        assert '<td class="dc-fig">0</td><td class="dc-fig dc-soft">0%</td><td class="dc-fig dc-soft">-</td><td class="dc-fig">3</td>' in rows[1], "no certainty reported: a dash; passes still show"
        assert rows[2].count('<td class="dc-fig dc-soft">-</td>') == 4, "nothing in the window: a dash in all four"
        assert "<select" in rows[0] and "<select" in rows[3], "the model drop-downs are untouched"
        assert "colspan=\"8\"" in h and all(f"<col class=\"{c}\">" in h for c in ("c-an", "c-sh", "c-ac", "c-po"))

    def test_no_figures_yet_draws_dashes_and_the_window_switch_has_the_three_windows_with_today_chosen(self):
        r = self.run()
        assert all(row.count('<td class="dc-fig dc-soft">-</td>') == 4 for row in self.rows(r["card"]))
        assert r["switchHtml"].count("range-opt") == 3 and ">Last hour<" in r["switchHtml"] and ">Today<" in r["switchHtml"] and ">All time<" in r["switchHtml"]
        assert "range-opt active\" onclick=\"dcPickWindow('today')\"" in r["switchHtml"]
        assert "dcWindowSwitch() + '</div>' +\n    dcOrdTable" in decision_ui.DECISION_JS, "the switch sits in the card header, above the list"

    def test_the_local_model_row_is_ready_stopped_or_not_installed(self):
        r = self.run()
        assert "op-dot on" in self.rows(r["cardReady"])[1] and "Ready" in self.rows(r["cardReady"])[1]
        none = self.rows(r["cardNone"])[1]
        assert "op-dot idle" in none and "Not installed" in none

    def test_a_service_that_failed_on_the_last_decision_has_one_amber_line_under_its_row(self):
        h = self.run()["card"]
        assert h.count('<tr class="dc-ord-note">') == 1
        assert "Nano-GPT said no (your balance may be empty). Another AI answered instead." in h.split('<tr class="dc-ord-note">')[1]

    def test_every_row_can_be_dragged_and_its_handle_takes_the_arrow_keys(self):
        h = self.run()["card"]
        assert h.count('draggable="true"') == 4 and h.count('role="button"') == 4 and h.count("onkeydown=\"dcOrdKey(event,") == 4
        assert "ondrop=\"dcOrdDrop(event, 3)\"" in h and "Up and Down arrow keys" in h

    def test_dragging_and_the_arrow_keys_reorder_and_save_the_list(self):
        r = self.run()
        assert r["afterDrag"] == ["local", "typesafe", "perplexity", "nano"], "row 1 dragged to place 3: the numbers follow"
        assert r["afterKey"] == ["local", "perplexity", "typesafe", "nano"] and r["focus"] == "perplexity", "Up on row 3 moves it up one and keeps the handle focused"
        assert [p for p in r["posts"] if p[0] == "/config/decisions/settings"][-1][1] == {"decisionOrder": ["local", "perplexity", "typesafe", "nano"]}

    def test_the_one_sentence_is_the_directors_and_its_numbers_are_disabled_while_unticked(self):
        r = self.run()
        h = r["card"]
        sentence = "Try the next model down if the current one takes longer than <input type=\"text\" class=\"dc-num\" id=\"dcPaidLimit\""
        assert sentence in h and "seconds or is less than <input" in h and "% sure.</label>" in h
        assert 'id="dcAskUnsure" checked' in h and 'value="60"' in h and 'value="6"' in h and " disabled" not in h.split('<label class="dc-sentence">')[1].split('</label>')[0]
        off = self.run({**self.STATUS, "settings": {**self.STATUS["settings"], "ask_when_unsure": False}})["card"].split('<label class="dc-sentence">')[1].split('</label>')[0]
        assert 'id="dcAskUnsure" checked' not in off and off.count(" disabled") == 2

    def test_none_of_the_old_texts_is_left_on_the_page(self):
        for old in ("The other one takes over", "Answer decisions with", "Ask a stronger AI when", "Your local model must be at least", "Move on if a paid answer takes longer than",
                    "so that choice is off", "so those choices are off", "Already have a TypeSafe key?", "Don't have one?", "dcAnswerWith", "dcSelFirst"):
            assert old not in JS, old
        assert "answer_first" not in JS


def test_the_card_warns_when_the_player_chose_the_local_model_first_and_it_is_off():
    src = JS.replace("\r\n", "\n")
    assert "(dcSt.settings.decision_order || [])[0] || 'local') === 'local' && canStart" in src
    assert "Decision model off · Decisions are going to another AI for now. Press <b>Start</b>." in src
