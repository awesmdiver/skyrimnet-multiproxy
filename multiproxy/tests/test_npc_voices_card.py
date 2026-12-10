"""The NPC voices card (npc_voices_ui.py, npc_voices_card.py): the logic that needs no screen (status from the snapshot, the switched-off Cloud voice choice, the first-time dialog), the
card's words and the routes. The page script runs under Node with a tiny stand-in for the browser; no SkyrimNet, no voice engine."""
import json
import shutil
import subprocess

import pytest

import npc_voices_card
import npc_voices_ui

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node isn't installed")

PRELUDE = r"""
const esc = s => String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const mpJsq = s => esc(String(s == null ? '' : s).replace(/[\\']/g, ''));
const opDot = (c, t) => '<span class="op-dot ' + c + '"></span>';
const mpWarn = (t, o) => '<span class="mp-wl">⚠️ ' + esc(t) + '</span>';
const mpWarnText = t => esc(t);
const document = { getElementById: () => null, activeElement: null, createElement: () => ({ style: {}, addEventListener() {} }), body: { appendChild() {} } };
async function fetchWithin() { return { ok: false }; }
async function lmPost() { return {}; }
"""

AUTO = {"enabled": True, "where": "pc", "sight": "ok", "ready": 4, "total": 7, "trouble": None, "made": 24,
        "rows": [{"uuid": "u1", "name": "Hod", "form_id": "000A1B2C", "race": "Nord", "gender": "male", "based_on": "profile_bio", "status": "Getting ready", "locked": False, "strength": None, "game_voice": "malenord"},
                 {"uuid": "u2", "name": "Poacher", "form_id": "FF001234", "race": "Nord", "gender": "female", "based_on": "job", "status": "Designing...", "locked": False, "strength": 3, "game_voice": "femalenord"},
                 {"uuid": "u3", "name": "Poacher", "form_id": "", "race": "Wood elf", "gender": "male", "based_on": None, "status": "Waiting", "locked": False, "strength": None, "game_voice": None}]}
MADE = {"notice": "", "rows": [
    {"uuid": "m1", "key": "faida_1", "name": "Faida", "form_id": "000133A1", "race": "Nord", "gender": "female", "voice": "femalecommoner", "made_at": 300, "where": "pc", "status": "ready", "locked": True, "saved": True,
     "strength": None, "description": "A woman's voice.", "sound": ["mid-high pitch", "clear", "brisk pace"], "mood": ["calm presence", "soft, well-bred way of speaking"], "based_on": "profile", "plugin": None, "failed": None},
    {"uuid": "m2", "key": "poacher_a", "name": "Poacher", "form_id": "FF000001", "race": "Nord", "gender": "male", "voice": "malebandit", "made_at": 200, "where": "cloud", "status": "failed", "locked": False, "saved": False,
     "strength": 3, "description": "", "sound": None, "mood": None, "based_on": None, "plugin": "Mod.esp", "failed": {"summary": "Voice engine didn't answer", "why": "Voice engine did not answer."}},
    {"uuid": "m3", "key": "poacher_b", "name": "Poacher", "form_id": "5D61C805", "race": "Nord", "gender": "male", "voice": "malenord", "made_at": 100, "where": None, "status": "excluded", "locked": False, "saved": False,
     "strength": None, "description": "", "sound": None, "mood": None, "based_on": None, "plugin": None, "failed": None},
    {"uuid": "m4", "key": "gerda_1", "name": "Gerda", "form_id": "", "race": "Nord", "gender": "female", "voice": "", "made_at": 50, "where": "pc", "status": "getting", "locked": False, "saved": True,
     "strength": None, "description": "", "sound": None, "mood": None, "based_on": None, "plugin": None, "failed": None}]}
STATE = {"cloudReady": True, "cloudOff": "In cloud is off until a cloud provider is set up and checked in Providers.", "makers": [{"id": "breeze", "name": "Breeze", "ready": True}],
         "canDesign": True, "voiceName": "Breeze", "first": {"pc": False, "cloud": False}}


def run_js(snippet, tmp_path):
    f = tmp_path / "nv_test.js"
    f.write_text(PRELUDE + npc_voices_ui.JS + "\nconst OUT = {}; const A = " + json.dumps(AUTO) + ", S = " + json.dumps(STATE) + ", M = " + json.dumps(MADE) + ";\n" + snippet + "\nconsole.log(JSON.stringify(OUT));\n", encoding="utf-8")
    r = subprocess.run([NODE, str(f)], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(r.stdout.strip().splitlines()[-1])


def text_of(html):
    import re
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


def test_cloud_voice_stays_off_until_a_cloud_provider_is_checked(tmp_path):
    out = run_js("""
      OUT.off = nvWhere(Object.assign({}, A, { where: 'cloud' }), Object.assign({}, S, { cloudReady: false }));
      OUT.on = nvWhere(Object.assign({}, A, { where: 'cloud' }), S);
      nvA = A; nvS = Object.assign({}, S, { cloudReady: false }); OUT.html = nvCardHtml();
    """, tmp_path)
    assert out["off"]["where"] == "pc" and out["off"]["cloudOff"] and out["off"]["stale"] and out["off"]["line"] == STATE["cloudOff"]
    assert out["on"]["where"] == "cloud" and not out["on"]["cloudOff"] and out["on"]["line"] == ""
    t = text_of(out["html"])
    assert "In cloud is off until" not in t and "nv-off" not in out["html"]          # (no line under the choice: the words are the hover's)
    assert 'class="nv-tip" tabindex="0" data-tip="' + STATE["cloudOff"] + '"' in out["html"] and "disabled onclick" in out["html"] and "Breeze cloud" not in t
    assert "graphics card" not in t.lower() and "Uses Breeze" not in t and "Uses your Breeze" not in t        # (no other hint under the choice; nothing about waiting for the card)
    assert "By game voice" not in t


def test_three_places_and_the_one_line_when_nothing_can_make_them(tmp_path):
    off = "Voice not running here · Start voice on the local device to make voices here."
    line = "No voice running · Start a voice, or pick In cloud."
    out = run_js("""
      const P = { location: 'MSI', pc: { off: """ + json.dumps(off) + """ }, device: { off: '', tip: 'Voices are made on MSI.' } };
      nvA = Object.assign({}, A, { where: 'device' }); nvS = Object.assign({}, S, { places: P, line: '' }); OUT.html = nvCardHtml();
      OUT.first = nvFirstFor(nvA, nvS).items[0];
      OUT.waiting = nvStatus(nvA, Object.assign({}, nvS, { line: """ + json.dumps(line) + """ }));
    """, tmp_path)
    t = text_of(out["html"])
    assert "On local device" in t and "On other devices" in t and "In cloud" in t and "On this PC" not in t
    assert 'data-tip="' + off + '"' in out["html"] and 'title="Voices are made on MSI."' in out["html"]
    assert "with Breeze on MSI" in out["first"]
    assert out["waiting"] == {"l1": None, "l2": line}


def test_use_in_cloud_if_needed_shows_only_for_a_local_choice_and_keeps_its_space(tmp_path):
    out = run_js("""
      nvS = S; nvA = A; OUT.local = nvCardHtml();
      nvA = Object.assign({}, A, { cloudIfNeeded: true }); OUT.ticked = nvCardHtml();
      nvA = Object.assign({}, A, { where: 'cloud' }); OUT.cloud = nvCardHtml();
      nvA = A; nvS = Object.assign({}, S, { cloudReady: false }); OUT.none = nvCardHtml();
      OUT.covered = nvStatus(Object.assign({}, A, { covered: true }), Object.assign({}, S, { line: 'No voice running.' })).l2;
    """, tmp_path)
    assert 'class="nv-cloud"><input type="checkbox" id="nvCloudBox" onchange' in out["local"] and "Use in cloud if needed" in text_of(out["local"])
    assert 'id="nvCloudBox" checked' in out["ticked"]
    assert 'class="nv-cloud hide"' in out["cloud"] and 'class="nv-cloud hide"' in out["none"]
    assert out["covered"] == ""


def test_the_status_line_for_every_state_in_the_mockup(tmp_path):
    out = run_js("""
      const st = (patch, s2) => nvStatus(Object.assign({}, A, patch), s2 || S);
      OUT.ok = st({}); OUT.off = st({ enabled: false }); OUT.credits = st({ where: 'cloud', trouble: 'credits' }); OUT.net = st({ where: 'cloud', trouble: 'net' });
      OUT.key = st({ where: 'cloud', trouble: 'key' }); OUT.sn = st({ sight: 'cant_see' }); OUT.notBreeze = st({}, Object.assign({}, S, { canDesign: false, voiceName: 'Higgs' }));
      OUT.nobody = st({ total: 0 }); OUT.holding = st({ holding: true }); OUT.checking = st({ total: 0, checking: true }); OUT.silent = st({ total: 0, unanswered: true }); OUT.some = st({ unanswered: true });
    """, tmp_path)
    assert out["ok"] == {"l1": {"dot": "on", "text": "Working in the background: 4 of 7 new voices ready"}, "l2": ""}
    assert out["off"] == {"l1": None, "l2": ""}
    assert out["holding"] == {"l1": {"dot": "idle", "text": "Waiting for a quiet moment."}, "l2": ""}
    assert out["credits"]["l1"]["text"] == "Waiting for tomorrow's free credits" and out["credits"]["l2"].startswith("⚠️ Breeze's free credits for today are used up.")
    assert out["net"]["l1"] == {"dot": "off", "text": "Can't reach Breeze right now. Voices carry on when it's back."}
    assert out["key"]["l1"]["text"] == "Breeze says the key doesn't work. Check it in Providers."
    assert out["sn"]["l1"]["text"].startswith("Waiting for SkyrimNet.") and out["sn"]["l2"] == ""          # (one message, not two)
    assert out["notBreeze"] == {"l1": None, "l2": "⚠️ Higgs can't make new voices. Choose Breeze, Fish Audio, VoxCPM2 or Qwen3-TTS, or use In cloud."}
    assert out["nobody"]["l1"] == {"dot": "idle", "text": "Nobody near you needs a new voice."}
    assert out["checking"]["l1"]["text"] == "Looking at who is near you."
    assert out["silent"]["l1"] == {"dot": "warn", "text": "SkyrimNet didn't answer."} and out["some"]["l2"] == "SkyrimNet didn't answer."


def test_the_first_time_dialog_is_for_the_maker_in_use_and_only_once(tmp_path):
    out = run_js("""
      OUT.pc = nvFirstFor(A, S); OUT.cloud = nvFirstFor(Object.assign({}, A, { where: 'cloud' }), S);
      OUT.seen = nvFirstFor(A, Object.assign({}, S, { first: { pc: true, cloud: false } }));
      OUT.seenCloudOnly = nvFirstFor(Object.assign({}, A, { where: 'cloud' }), Object.assign({}, S, { first: { pc: true, cloud: false } }));
    """, tmp_path)
    assert out["pc"]["title"] == "Give NPCs their own voices?" and "on the local device" in out["pc"]["items"][0]
    assert out["cloud"]["title"] == "Make NPC voices in Breeze's cloud?" and out["cloud"]["items"][0].startswith("**Send** Breeze a short description")
    assert not any("credit" in i.lower() or "slot" in i.lower() for i in out["cloud"]["items"])          # (nothing promising about credits or slots)
    assert out["seen"] is None and out["seenCloudOnly"]["title"].startswith("Make NPC voices in")


def test_the_automatic_list_has_exclude_as_its_only_button(tmp_path):
    out = run_js("nvA = A; nvS = S; OUT.html = nvCardHtml();", tmp_path)
    html, t = out["html"], text_of(out["html"])
    assert "Who gets a voice and what it's based on." in t.replace("&#39;", "'") and "Game ID" in t and "Voices made 24" in t
    assert "000A1B2C" in t and "Spawned NPC: ID may change" in html and "Profile and bio" in t and "Race, sex and job" in t
    assert html.count("nvExclude(") == 3 and "nvExclude('u2')" in html and "nvExclude('u3')" in html
    assert "nvPlay(" not in html and "nvOpenSet(" not in html and "Skip this NPC and add them to Excluded" in html
    assert '<span class="op-dot idle"></span>Waiting' in html and "Working in the background: 4 of 7 new voices ready" in t


def test_the_switch_is_on_the_make_voices_line_with_a_hover_for_each_choice(tmp_path):
    out = run_js("""
      nvS = S; nvA = Object.assign({}, A, { enabled: false, mode: 'later' }); OUT.html = nvCardHtml();
    """, tmp_path)
    html = out["html"]
    top = html[html.index('class="nv-top"'):html.index('class="nv-tabs"')]
    assert "Automatic voices" in top and top.count('class="nv-hov" data-tip="') == 3 and 'id="nvMode_later" role="radio" aria-checked="true"' in top
    assert 'data-tip="Tracks NPCs you meet so you can generate voices when Skyrim is closed."' in top
    assert 'data-tip="Stops automatic voices. NPCs keep their current voices."' in top and "Makes a voice for each nearby NPC in the background." in top
    assert "One switch for all your devices" not in html and 'class="nv-opt' not in html and ":focus::after" not in npc_voices_ui.CSS


def test_make_and_retry_buttons_the_progress_line_and_the_new_states(tmp_path):
    out = run_js("""
      const row = (u, status) => Object.assign({}, M.rows[1], { uuid: u, name: u, status: status, failed: status === 'failed' ? M.rows[1].failed : null });
      nvA = A; nvS = S; nvTab = 'made';
      nvMade = { rows: [row('f1', 'failed'), row('f2', 'failed'), row('n1', 'not_made'), row('w1', 'waiting')], notice: '', batch: null, stopped: null }; OUT.idle = nvCardHtml();
      nvMade = Object.assign({}, nvMade, { batch: { n: 2, of: 4, name: 'Olda' } }); OUT.busy = nvCardHtml();
      nvMade = { rows: [row('w1', 'waiting')], notice: '', batch: null, stopped: { code: 'credits', detail: '' } }; OUT.done = nvCardHtml();
    """, tmp_path)
    idle, t = out["idle"], text_of(out["idle"])
    assert "Retry 2 failed" in t and "Make 1 voice" in t and "All Failed (2) Locked (0) Excluded (0)" in t and "Not made yet" in t and "Added when you play" in t
    assert '<span class="op-dot idle"></span>Added when you play' in idle and '<span class="op-dot idle"></span>Not made yet' in idle
    assert "nvPlay('w1')" in idle and "nvPlay('n1')" not in idle and "nvAct('remake', 'n1')" in idle and "Make this voice now" in idle
    assert "Making 2 of 4: Olda" in text_of(out["busy"]) and "nvBatchStop()" in out["busy"] and "nvBatch('make')" not in out["busy"]
    assert 'id="nvRetryAll" class="ghost" disabled>Retry failed' in out["done"] and 'id="nvMakeAll" class="primary" disabled>Make voices' in out["done"]
    assert "free credits for today are used up" in out["done"]


def test_voices_made_rows_states_buttons_and_details(tmp_path):
    out = run_js("""
      nvA = A; nvS = S; nvTab = 'made'; nvMade = M; OUT.html = nvCardHtml();
      nvOpenRow = 'm2'; OUT.open = nvCardHtml(); nvOpenRow = 'm1'; OUT.first = nvCardHtml();
      const ids = (q, f, col, dir) => nvMadeRows(M.rows, q, f, { col: col || 'when', dir: dir || -1 }).map(r => r.uuid);
      OUT.sorted = ids('', 'all'); OUT.byName = ids('', 'all', 'name', 1); OUT.locked = ids('', 'locked'); OUT.excluded = ids('', 'excluded');
      OUT.byId = ids('5d61', 'all'); OUT.byVoice = ids('malebandit', 'all'); OUT.byNameQ = ids('poacher', 'all');
    """, tmp_path)
    html, t = out["html"], text_of(out["html"]).replace("&#39;", "'")
    assert out["sorted"] == ["m1", "m2", "m3", "m4"] and out["byName"][0] == "m1" and out["locked"] == ["m1"] and out["excluded"] == ["m3"]
    assert out["byId"] == ["m3"] and out["byVoice"] == ["m2"] and out["byNameQ"] == ["m2", "m3"]
    assert "Locked (1)" in t and "Excluded (1)" in t and "Ready · Locked" in t and "Getting ready" in t and "Voices made 4" in t and "Made ▾" in t
    assert "nvPlay('m1')" in html and "nvPlay('m2')" not in html and "nvPlay('m4')" not in html and "nvAct(\'remake\', 'm4')" not in html and "nvAct('remake', 'm4')" not in html
    assert "nvAct('remake', 'm2')" in html and "Try making this voice again" in html and "Make a new voice (keeps it locked)" in html and "Voice is not ready" in html
    assert "nvAct('include', 'm3')" in html and "nvExclude('m3')" not in html and "nvOpenSet('m3')" not in html and html.count("nvAskDelete(") == 4
    assert "Put the custom voice back" not in html and "MultiProxy may make a voice for them" in html          # (nothing was saved for m3)
    assert "event.stopPropagation(); nvPick('femalecommoner')" in html and 'tabindex="0"' in html and 'aria-expanded="false"' in html
    opened, first = text_of(out["open"]).replace("&#39;", "'"), text_of(out["first"]).replace("&#39;", "'")
    assert "Why it failed Voice engine did not answer." in opened and "Source plugin Mod.esp" in opened and "How expressive i 3 of 10" in opened
    assert "Mid-high pitch · clear · brisk pace" in first and "Calm presence · soft, well-bred way of speaking" in first and "General setting" in first
    assert "Source plugin" not in first and "SkyrimNet name faida_1" in first and "Based on Profile" in first


def test_the_opened_row_of_a_voice_from_the_players_words(tmp_path):
    out = run_js("""
      const r = Object.assign({}, M.rows[0], { sound: null, mood: null, based_on: 'edited', description: 'A woman. About them, as written: Loud.' });
      OUT.open = nvDetails(r);
      OUT.excluded = nvDetails(Object.assign({}, r, { status: 'excluded' }));
      nvFromOpen[r.uuid] = true; OUT.more = nvDetails(r);
    """, tmp_path)
    t = text_of(out["open"])
    assert "Sound" not in t and "Mood" not in t and "Based on Custom prompt (edited by you)" in t
    assert 'data-tip="To set a custom expression level for Faida, click ⚙ on their row."' in out["open"] and "help-q" not in out["excluded"]
    assert '<div>A woman.</div><div class="nm-about">About them, as written: Loud.</div>' in out["open"]
    assert "nm-words nm-clamp" in out["open"] and "hidden aria-expanded" in out["open"]          # (no link until it is measured as long)
    assert "nm-clamp" not in out["more"] and "Show less" in out["more"] and " hidden " not in out["more"]


def test_the_questions_and_the_gear(tmp_path):
    out = run_js("""
      nvA = A; nvS = S; nvMade = M;
      const box = { style: {}, innerHTML: '', addEventListener() {} };
      let vcOv = null; const HE_DEFAULT = 4;          // (the Voice tab's own, from voice_ui.py and voice_emotions.py)
      document.getElementById = id => id === 'nvModalBox' ? box : null;
      nvExclude('m1'); OUT.exclude = box.innerHTML; nvClose();
      nvAskDelete('m3'); OUT.del = box.innerHTML; nvClose();
      nvNear = [{ uuid: 'z', name: 'Hulda', form_id: '00013BA0', voice: { kind: 'ours', opId: 'op', locked: true } }]; nvPutBack('z'); OUT.back = box.innerHTML; nvClose();
      nvDlg = { kind: 'make', uuid: 'z', name: 'Hulda', form_id: '00013BA0', locked: true, takes: [], busy: false }; nvSaveFields = () => {}; nvMakeHtml = () => 'TAKES';
      nvKeep('t1'); OUT.replace = box.innerHTML; nvClose(); OUT.after = box.innerHTML;
      nvOpenSet('m1'); OUT.gear = box.innerHTML; nvClose();
      nvOpenSet('m4'); OUT.getting = box.innerHTML;
      OUT.unread = nvDlg.strength; vcOv = { emotionStrength: 8 }; nvOpenSet('m1'); OUT.general = nvDlg.strength; nvSetChoose(true); OUT.slider = box.innerHTML;
      nvOpenSet('m2'); OUT.own = nvDlg.strength;
    """, tmp_path)
    assert out["unread"] == 4 and out["general"] == 8 and out["own"] == 3 and 'id="nvStr" value="8"' in out["slider"]          # (a first choice starts at the general setting)
    t = {k: text_of(v).replace("&#39;", "'") for k, v in out.items() if isinstance(v, str)}
    assert "Faida · 000133A1" in t["exclude"] and "Exclude this locked voice?" in t["exclude"] and "<b>Include again</b> brings it back." in out["exclude"] and 'class="danger-subtle"' in out["exclude"]
    assert "Poacher · 5D61C805" in t["del"] and "Remove from this list?" in t["del"] and "Poacher has no custom voice. Removing them also ends the exclusion." in t["del"]
    assert "Hulda · 00013BA0" in t["back"] and "Put the old voice back?" in t["back"] and "This puts their original Skyrim voice back." in t["back"]
    assert "Replace this locked voice?" in t["replace"] and "The new take replaces it and stays locked." in t["replace"] and out["after"] == "TAKES"
    assert "Made from" in t["gear"] and "Save &amp; remake" in t["gear"] and "Edit the voice prompt to change the pitch, pace, or tone." in t["gear"] and "Keep this custom voice instead of replacing it automatically." in t["gear"]
    assert "Use the general setting Custom When Custom, a 1–10 slider tunes calmness vs. drama for Faida only." in t["gear"]
    assert "disabled" not in out["gear"] and 'disabled title="Voice is not ready"' in out["getting"]


def test_delete_on_a_row_with_no_custom_voice_asks_to_remove_it_from_the_list(tmp_path):
    out = run_js("""
      const box = { style: {}, innerHTML: '', addEventListener() {} };
      document.getElementById = id => id === 'nvModalBox' ? box : null;
      nvS = S; nvMade = { rows: [Object.assign({}, M.rows[1], { uuid: 'n1', name: 'Olda', status: 'not_made' }), M.rows[1], M.rows[0]] };
      const ask = (u, mode) => { nvA = Object.assign({}, A, { enabled: mode === 'on', mode: mode }); nvAskDelete(u); const h = box.innerHTML; nvClose(); return h; };
      OUT.on = ask('n1', 'on'); OUT.later = ask('n1', 'later'); OUT.off = ask('n1', 'off'); OUT.failed = ask('m2', 'on'); OUT.ready = ask('m1', 'on');
    """, tmp_path)
    t = {k: text_of(v).replace("&#39;", "'") for k, v in out.items()}
    again = "They'll be listed again the next time they're near you."
    for k, name in (("on", "Olda"), ("later", "Olda"), ("failed", "Poacher")):
        assert "Remove from this list?" in t[k] and name + " has no custom voice yet. " + again in t[k] and "Delete" not in t[k] and t[k].endswith("Remove")
    assert "Olda has no custom voice yet." in t["off"] and "listed again" not in t["off"]
    assert "Delete this voice?" in t["ready"] and "Removes Faida's custom voice" in t["ready"]


def test_delete_on_an_excluded_row_says_the_exclusion_ends_only_when_no_voice_is_saved(tmp_path):
    out = run_js("""
      const box = { style: {}, innerHTML: '', addEventListener() {} };
      document.getElementById = id => id === 'nvModalBox' ? box : null;
      nvS = S; nvA = A; nvMade = { rows: [Object.assign({}, M.rows[0], { uuid: 'x1', name: 'Horm', status: 'excluded', saved: false }),
                                          Object.assign({}, M.rows[0], { uuid: 'x2', name: 'Saga', status: 'excluded', saved: true })] };
      nvAskDelete('x1'); OUT.none = box.innerHTML; nvClose();
      nvAskDelete('x2'); OUT.saved = box.innerHTML; nvClose();
    """, tmp_path)
    t = {k: text_of(v).replace("&#39;", "'") for k, v in out.items()}
    assert "Remove from this list?" in t["none"] and "Horm has no custom voice. Removing them also ends the exclusion." in t["none"] and "Delete" not in t["none"] and t["none"].endswith("Remove")
    assert "Delete this voice?" in t["saved"] and "Removes Saga's custom voice" in t["saved"]


def test_the_custom_voice_table(tmp_path):
    out = run_js("""
      nvA = A; nvS = S; nvTab = 'custom';
      nvNear = [{ uuid: 'a', name: 'Hulda', form_id: '00013BA0', voice: { kind: 'game', label: 'Game voice femalecommoner', opId: null } },
                { uuid: 'b', name: 'Gerdur', form_id: '', voice: { kind: 'ours', label: 'Designed by MultiProxy', opId: 'op1', locked: true } },
                { uuid: 'c', name: 'Saga', form_id: 'FF00000A', voice: { kind: 'theirs', label: 'Custom voice in SkyrimNet', opId: null } },
                { uuid: 'd', name: 'Horm', form_id: '00019A2B', voice: { kind: 'excluded', label: 'Excluded', opId: null } }];
      OUT.html = nvCardHtml();
      nvSaved = { uuid: 'b', until: Date.now() + 5000 }; OUT.saved = nvCardHtml();
    """, tmp_path)
    html, t = out["html"], text_of(out["html"])
    assert "Find an NPC" in t and "Near you" in t and "Game voice femalecommoner" in t and "Designed by MultiProxy · Locked" in t and "Custom voice in SkyrimNet" in t
    assert "Search by name or ID" in html and "00013BA0" in t and "Excluded" in t and "Voices made 24" in t
    assert html.count("Make a voice") == 4 and "nvPutBack('b')" in html and html.count("nvPutBack(") == 1
    assert "View in Voices made" not in t and "Saved · View in Voices made" in text_of(out["saved"]) and "nvViewMade('b')" in out["saved"]


def test_the_details_dialog_words(tmp_path):
    out = run_js("""
      nvA = A; nvS = Object.assign({}, S);
      nvDlg = { kind: 'make', cloud: false, uuid: 'a', name: 'Hulda', description: 'A warm Nord innkeeper.', line: 'What can I get you?', accent: 'Default', accents: ['Default', 'en-GB'], nTakes: 3, blocked: '', warn: '', max: 500,
                job: 'j1', takes: [{ id: 't1', state: 'ready' }, { id: 't2', state: 'ready' }, { id: 't3', state: 'making' }] };
      OUT.pc = nvMakeHtml(nvDlg); OUT.has = nvMakeHtml(Object.assign({}, nvDlg, { hasClip: true }));
      nvA = Object.assign({}, A, { where: 'cloud' }); OUT.cardcloud = nvMakeHtml(nvDlg); nvDlg.cloud = true; OUT.cloud = nvMakeHtml(nvDlg);
    """, tmp_path)
    t, c = text_of(out["pc"]), text_of(out["cloud"])
    assert "credits" not in text_of(out["cardcloud"])          # (the card's choice alone does not show it: only takes that really go to the cloud do)
    assert "Make a voice for Hulda" in t and "What Hulda's voice is like" in t and "Write from bio" in t and "Sample line" in t and "Aim for 250–350 characters." in t
    assert "Accent" in t and "Takes" in t and "Take 1" in t and "Take 3 Generating…" in t and t.count("Keep this one") == 2
    assert "Saving a take sets Hulda's custom voice clip. Unused takes are cleared." in t and "replaces" not in t
    assert "Saving a take replaces Hulda's current voice clip. Click the trash icon on their row to restore their original." in text_of(out["has"])
    assert "Describe age, pitch, pace, texture, accent, and mood—write your own, fill from the bio, or let AI expand it." in t
    assert out["pc"].count('class="ql-ring"') == 1          # (the take being made has the spinner)
    assert "credits" not in t and "Longer lines use more of Breeze's credits." in c                  # (the credits note shows only when Cloud voice is chosen)
    assert out["pc"].count('class="primary') == 2 and "Generating takes…" in t            # (a running batch of takes: the make button is busy; the first ready take is the primary one)


# ---- the routes ----
def test_the_state_and_the_first_time_note(tmp_path):
    ready = {"on": False}

    class Maker:
        id, name = "breeze", "Breeze"

        def ready(self):
            return ready["on"]
    card = npc_voices_card.NpcVoicesCard(tmp_path, model_fn=lambda: ("higgs", "Higgs"), makers_fn=lambda: [Maker()])
    s = card.state()
    assert s["cloudReady"] is False and s["canDesign"] is False and s["voiceName"] == "Higgs" and s["first"] == {"pc": False, "cloud": False}
    assert s["cloudOff"] == "In cloud is off until a cloud provider is set up and checked in Providers."
    ready["on"] = True
    assert card.state()["cloudReady"] is True and card.state()["makers"] == [{"id": "breeze", "name": "Breeze", "ready": True}]
    assert card.mark_first("cloud") and not card.mark_first("moon")
    assert npc_voices_card.NpcVoicesCard(tmp_path).state()["first"] == {"pc": False, "cloud": True}          # (kept on disk)


def test_the_routes(tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    class Store:
        def by_uuid(self, uuid):
            return "hod_1" if uuid == "u1" else None

        def npc(self, key):
            return {"voice": "npc_hod"}

    class Auto:
        store = Store()

        def kept_clip(self, key):
            return None

    async def speak(voice):
        assert voice == "npc_hod"
        return b"RIFFwav"
    app = FastAPI()
    npc_voices_card.setup(app, npc_voices_card.NpcVoicesCard(tmp_path, model_fn=lambda: ("breeze", "Breeze"), makers_fn=lambda: []), Auto(), speak)
    c = TestClient(app)
    assert c.get("/config/npc-voices/state").json()["canDesign"] is True
    assert c.post("/config/npc-voices/first", json={"where": "pc"}).json()["first"]["pc"] is True and c.post("/config/npc-voices/first", json={"where": "x"}).status_code == 400
    assert c.post("/config/npc-voices/play", json={"uuid": "u1"}).content == b"RIFFwav"
    assert c.post("/config/npc-voices/play", json={"uuid": "nobody"}).status_code == 404


def test_the_by_game_voice_list(tmp_path):
    out = run_js("""
      nvA = A; nvS = S; nvTab = 'custom'; nvFindBy = 'voice';
      const npc = (u, n, st) => ({ uuid: u, name: n, form_id: '000' + u.toUpperCase() + '0000', race: 'Nord', gender: 'female', location: 'Whiterun', status: st || 'game' });
      const voices = [{ voice: 'femalecommoner', group: 'Female', count: 3, npcs: [npc('a', 'Abelone'), npc('b', 'Bodil', 'ours'), npc('c', 'Brelas')] },
                      { voice: 'malenord', group: 'Male', count: 1, npcs: [npc('d', 'Hod')] }];
      nvGV = { state: 'reading', done: 5, total: 20, skipped: 0, error: '', voices: [] }; OUT.reading = nvCardHtml();
      nvGV = { state: 'done', done: 4, total: 4, skipped: 0, error: '', voices: voices }; OUT.done = nvCardHtml();
      nvGVOpen = 'femalecommoner'; OUT.open = nvCardHtml();
      nvGV = { state: 'stopped', done: 2, total: 9, skipped: 0, error: '', voices: [] }; OUT.stopped = nvCardHtml();
      nvGV = { state: 'done', done: 0, total: 0, skipped: 0, error: '', voices: [] }; OUT.none = nvCardHtml();
      nvGV = { state: 'failed', done: 0, total: 0, skipped: 0, error: "Can't reach SkyrimNet · Couldn't reach SkyrimNet's dashboard. Check that SkyrimNet is running.", voices: [] }; OUT.failed = nvCardHtml();
    """, tmp_path)
    t = {k: text_of(v) for k, v in out.items()}
    assert "By game voice" in t["done"] and "Standard Skyrim NPCs only. Mods and Creation Club are left out." in t["done"]
    assert "Reading voices..." in t["reading"] and "5 of 20 NPCs" in t["reading"] and "Cancel" in t["reading"]
    assert "4 NPCs on 2 voices" in t["done"] and "Read again" in t["done"] and "femalecommoner" in t["done"] and "Only Hod" in t["done"] and "Abelone, Bodil" in t["done"] and "+1" in t["done"]
    assert t["done"].index("Female") < t["done"].index("Male")
    assert "The 3 NPCs on femalecommoner" in t["open"] and t["open"].count("Make a voice") == 3 and "Designed by MultiProxy" in t["open"] and "Game voice" in t["open"] and "Hide" in t["open"]
    assert "000B0000" in t["open"]
    assert "Stopped after 2 of 9 NPCs." in t["stopped"] and "No standard Skyrim NPCs found." in t["none"] and "Can't reach SkyrimNet" in t["failed"]


def test_a_set_up_cloud_voice_has_no_hover_and_the_bin_is_drawn(tmp_path):
    out = run_js("nvA = A; nvS = S; nvTab = 'made'; nvMade = M; OUT.html = nvCardHtml();", tmp_path)
    assert "nv-tip" not in out["html"] and "🗑" not in out["html"] and 'width="13" height="13"' in out["html"] and 'stroke="currentColor"' in out["html"]
    assert ".nv-find { display:flex; gap:10px; align-items:center; flex-wrap:wrap }" in npc_voices_ui.CSS


def test_a_blocked_pop_up_disables_everything_it_cannot_use(tmp_path):
    out = run_js("""
      nvA = A; nvS = S;
      OUT.html = nvMakeHtml({ kind: 'make', uuid: 'a', name: 'Poacher', description: '', line: '', accent: 'Default', accents: ['Default'], nTakes: 3, blocked: 'Nope · No.', warn: '', max: 500, takes: [] });
    """, tmp_path)
    import re
    for tag in re.findall(r"<(?:textarea|select|button)[^>]*>", out["html"]):
        assert (" disabled" in tag) != ("nvClose()" in tag), tag


def test_the_pop_up_keeps_what_we_fill_in_and_what_the_person_types(tmp_path):
    out = run_js(r"""
      // a box whose fields hold whatever was last drawn into it, like a browser's
      const fields = {};
      const unesc = s => s.replace(/&quot;/g, '"').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&');
      const box = { style: {}, set innerHTML(h) { for (const k in fields) delete fields[k]; for (const m of h.matchAll(/<textarea id="(\w+)"[^>]*>([\s\S]*?)<\/textarea>/g)) fields[m[1]] = { value: unesc(m[2]) }; } };
      nvBox = () => box; document.getElementById = id => fields[id] || null; nvA = A; nvS = S;
      let bio = { detail: '', description: 'From the bio.' };
      nvPost = async () => bio;
      globalThis.fetch = async () => ({ json: async () => ({ name: 'Faida', description: 'Race and sex.', line: 'My name is Faida.' }) });
      (async () => {
        await nvOpenMake('a'); OUT.opened = [fields.nvDesc.value, fields.nvLine.value];
        fields.nvLine.value = 'Typed line.'; await nvBio(); OUT.filled = [fields.nvDesc.value, fields.nvLine.value];
        fields.nvDesc.value = 'My own words.'; bio = { detail: 'SkyrimNet has no bio for Faida yet.', description: '' }; await nvBio();
        OUT.none = [fields.nvDesc.value, nvDlg.warn];
        console.log(JSON.stringify(OUT)); process.exit(0);
      })();
    """, tmp_path)
    assert out["opened"] == ["Race and sex.", "My name is Faida."]
    assert out["filled"] == ["From the bio.", "Typed line."]
    assert out["none"] == ["My own words.", "SkyrimNet has no bio for Faida yet."]


def test_a_failed_cloud_take_says_why_without_promising_a_retry(tmp_path):
    out = run_js("""
      const t = trouble => nvTakeTrouble({ state: 'failed', detail: 'Plain.', trouble: trouble });
      OUT.w = [t('credits'), t('net'), t('key'), t('')]; OUT.known = [NV_W.takeCredits('On local device'), NV_W.takeNet, NV_W.key, 'Plain.'];
    """, tmp_path)
    assert out["w"] == out["known"]


def test_a_game_voice_name_opens_by_game_voice_and_the_row_toggles(tmp_path):
    out = run_js("""
      nvA = A; nvS = S; nvTab = 'custom'; nvNear = [{ uuid: 'a', name: 'Hulda', voice: { kind: 'game', label: 'Game voice FemaleCommoner' } }];
      OUT.near = nvCardHtml();
      const n = (u, name) => ({ uuid: u, name: name, race: 'Nord', gender: 'female', location: '', status: 'game' });
      nvGV = { state: 'done', done: 3, total: 3, voices: [{ voice: 'femalecommoner', group: 'Female', count: 2, npcs: [n('a', 'Hulda'), n('b', 'Gerdur')] }] };
      nvLoad = async () => {};
      nvGoVoice('FemaleCommoner'); OUT.by = nvFindBy; OUT.open = nvCardHtml();
      nvGVToggle('femalecommoner'); OUT.shut = nvCardHtml();
      nvGoVoice('nosuchvoice'); OUT.other = nvCardHtml();
    """, tmp_path)
    assert "nvGoVoice('FemaleCommoner')" in out["near"] and out["by"] == "voice"
    assert 'aria-expanded="true"' in out["open"] and "The 2 NPCs on" in text_of(out["open"])
    assert 'class="nv-count">+' not in out["shut"] and 'aria-expanded="false"' in out["shut"] and "onclick=\"nvGVToggle('femalecommoner')\"><td>" in out["shut"] and 'data-gv="femalecommoner"' in out["shut"]          # (two names in full, never +0; the row is the control)
    assert "femalecommoner" in out["other"] and 'aria-expanded="true"' not in out["other"]


def test_skyrimnet_not_running_is_said_once_and_never_reads_as_no_results(tmp_path):
    out = run_js("""
      (async () => {
        const down = { ok: false, json: async () => ({ detail: "Can't reach SkyrimNet · x", code: 'unreachable' }) };
        const other = { ok: false, json: async () => ({ detail: 'Unexpected SkyrimNet reply · y', code: 'incompatible' }) };
        const empty = { ok: true, json: async () => ({ rows: [] }) };
        let answer = down;
        global.fetch = async () => answer;
        const search = async () => { nvSearchTyped('hod'); await new Promise(r => setTimeout(r, 400)); return nvCardHtml(); };
        nvA = A; nvS = S; nvTab = 'custom';
        OUT.down = await search();
        answer = other; OUT.other = await search();
        answer = empty; OUT.empty = await search();
        nvQ = ''; nvFound = null; nvNear = []; fetchWithin = async url => url === '/config/custom-voice/near' ? down : { ok: false };
        nvNearAt = 0; await nvLoad(); OUT.near = nvCardHtml();
        nvFindBy = 'voice'; nvGV = { state: 'failed', done: 0, total: 0, skipped: 0, error: "Can't reach SkyrimNet · x", code: 'unreachable', voices: [] }; OUT.voice = nvCardHtml();
        console.log(JSON.stringify(OUT));
      })();
    """, tmp_path)
    t = {k: text_of(v) for k, v in out.items()}
    line = "SkyrimNet isn't running · Start SkyrimNet (or the game) to search for NPCs."
    for k in ("down", "near", "voice"):
        assert t[k].count(line) == 1 and "Can't reach" not in t[k] and "🛑" not in t[k], k
        assert "No NPC matches that." not in t[k] and "Nobody is near you" not in t[k], k
    assert "Unexpected SkyrimNet reply" in t["other"] and line not in t["other"] and "No NPC matches that." not in t["other"]
    assert "No NPC matches that." in t["empty"] and line not in t["empty"]
    assert "Read again" in t["voice"]


def test_the_search_and_near_you_routes_say_when_skyrimnet_cannot_be_reached(tmp_path):
    import logging
    import types

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    import custom_voice
    app = FastAPI()
    fv = types.SimpleNamespace(register=None, idle=None)
    custom_voice.setup(app, fv, types.SimpleNamespace(engine=None), None, lambda: str(tmp_path), logging.getLogger("t"), base_url="http://127.0.0.1:1")          # (nothing listens there)
    c = TestClient(app)
    for url in ("/config/custom-voice/search?q=hod", "/config/custom-voice/near"):
        r = c.get(url)
        assert r.status_code == 409 and r.json()["code"] == "unreachable", url


def test_the_skyrimnet_line_clears_by_itself_and_the_trying_stops(tmp_path):
    out = run_js("""
      (async () => {
        const wait = ms => new Promise(r => setTimeout(r, ms));
        const res = (ok, body) => ({ ok: ok, json: async () => body });
        const card = { offsetParent: {}, html: '', set outerHTML(v) { this.html = v; } };
        document.getElementById = id => id === 'nvCard' ? card : null;
        let up = false, asked = [], posted = [], most = 0, open = 0;
        const gv = { state: 'done', done: 1, total: 1, skipped: 0, error: '', code: '', voices: [] };
        fetchWithin = async url => {
          asked.push(url); most = Math.max(most, ++open); await wait(30); open--;
          if (url === '/config/game-voices') return res(true, gv);
          return up ? res(true, { rows: [{ uuid: 'u', name: 'Hod', form_id: '', voice: {} }] }) : res(false, { detail: 'x', code: 'unreachable' });
        };
        lmPost = async url => { posted.push(url); return Object.assign({}, gv, { state: 'reading' }); };
        nvA = A; nvS = S; nvTab = 'custom'; nvRetryMs = 10;
        // a typed search
        nvQ = 'hod'; nvDown = true; nvCardHtml(); await wait(100);
        OUT.stillDown = { drawn: card.html, tries: asked.length };
        up = true; await wait(100);
        OUT.search = card.html; const n = asked.length; await wait(80); OUT.stopped = asked.length === n; OUT.url = asked[0];
        // Near you
        asked = []; nvQ = ''; nvFound = null; nvDown = true; nvCardHtml(); await wait(100); OUT.near = card.html;
        // By game voice: no read until SkyrimNet answers
        up = false; asked = []; card.html = ''; nvFindBy = 'voice'; nvGV = Object.assign({}, gv, { state: 'failed', code: 'unreachable' }); nvCardHtml(); await wait(100);
        OUT.readWhileDown = posted.length; up = true; await wait(200); OUT.voice = card.html; OUT.posted = posted;
        // not on screen, another tab of the card, an error in the line's place: nothing is asked
        up = false; nvFindBy = 'near'; await wait(60); asked = [];
        card.offsetParent = null; nvDown = true; nvCardHtml(); await wait(60);
        card.offsetParent = {}; nvCardHtml(); nvTab = 'made'; await wait(60);
        nvTab = 'custom'; nvDown = false; await wait(60);
        OUT.quiet = asked.length; OUT.most = most;
        console.log(JSON.stringify(OUT));
      })();
    """, tmp_path)
    line = "SkyrimNet isn't running"
    assert out["stillDown"]["drawn"] == "" and out["stillDown"]["tries"] >= 1          # (still down: the page is not drawn again)
    assert out["url"] == "/config/custom-voice/search?q=hod" and out["stopped"]
    for k in ("search", "near"):
        assert "Hod" in text_of(out[k]) and line not in text_of(out[k]), k
    assert out["readWhileDown"] == 0 and out["posted"] == ["/config/game-voices/read"]
    assert "Reading voices" not in text_of(out["voice"]) and "Read again" in text_of(out["voice"]) and line not in text_of(out["voice"])
    assert out["quiet"] == 0 and out["most"] == 1


def test_draft_with_ai_rewrite_line_and_undo_in_the_pop_up(tmp_path):
    out = run_js("""
      (async () => {
        const els = {};
        const box = { style: {}, addEventListener() {}, set innerHTML(h) { this.h = h; for (const k of Object.keys(els)) delete els[k];
          const val = id => { const m = h.match(new RegExp('<textarea id="' + id + '"[^>]*>([^<]*)</textarea>')); if (m) els[id] = { value: m[1].replace(/&#39;|&apos;/g, "'") }; };
          val('nvDesc'); val('nvLine'); }, get innerHTML() { return this.h; } };
        document.getElementById = id => id === 'nvModalBox' ? box : els[id] || null;
        let answer, sent = [];
        lmPost = async (url, body) => { sent.push([url, body]); if (url.endsWith('/draft')) return await new Promise(r => { answer = r; }); return { description: 'From the bio.' }; };
        const open = ai => { nvDlg = { kind: 'make', uuid: 'u', loading: false, name: 'Hulda', form_id: '', description: 'Start.', line: 'Line.', descAuto: 'Start.', lineAuto: 'Line.', accent: 'Default', accents: ['Default'], nTakes: 3, takes: [], blocked: '', warn: '', max: 500, ai: ai, fresh: true }; nvBoxDraw(); };
        nvS = S;
        open(false); OUT.off = box.h;
        open(true); OUT.ready = box.h;
        // the player's own words, then Draft with AI
        els.nvDesc.value = 'My words.'; let p = nvDraft('desc'); OUT.busy = box.h; nvBio(); answer({ text: 'Drafted.', reason: '' }); await p;
        OUT.done = box.h; OUT.sent = sent.slice();
        nvUndo('desc'); OUT.undone = [els.nvDesc.value, box.h.includes('nvUndo')];
        // untouched text: nothing to undo
        open(true); p = nvDraft('desc'); answer({ text: 'Drafted.', reason: '' }); await p; OUT.untouched = box.h.includes('nvUndo');
        // a failure leaves the words alone
        open(true); p = nvDraft('desc'); answer({ text: '', reason: "The model didn't answer" }); await p; OUT.failed = box.h;
        p = nvDraft('line'); OUT.lineBusy = box.h; answer({ text: '', reason: "The model didn't answer" }); await p; OUT.lineFailed = box.h;
        els.nvLine.value = 'Mine.'; p = nvDraft('line'); answer({ text: 'A new line.', reason: '' }); await p; OUT.lineDone = [els.nvLine.value, box.h]; nvUndo('line'); OUT.lineUndone = els.nvLine.value;
        // Write from bio keeps the player's words for Undo too
        open(true); els.nvDesc.value = 'Typed.'; await nvBio(); OUT.bio = [els.nvDesc.value, box.h.includes("nvUndo('desc')")];
        // closed while drafting: nothing comes back
        open(true); p = nvDraft('desc'); nvClose(); answer({ text: 'Late.', reason: '' }); await p; OUT.closed = nvDlg;
        console.log(JSON.stringify(OUT));
      })();
    """, tmp_path)
    def button(html, what):
        import re
        return re.search(r'<button id="nvAi_' + what + r'".*?</button>', html).group(0)
    tip = "Set up a Dialogue model on Quick Switch to use Draft with AI"
    for what in ("desc", "line"):
        assert " disabled" in button(out["off"], what) and " disabled" not in button(out["ready"], what), what
    assert out["off"].count('class="nv-aitip" tabindex="0" data-tip="' + tip + '"') == 2 and "nv-aitip" not in out["ready"]
    t = text_of(out["ready"])
    assert t.index("✨ Draft with AI") < t.index("Write from bio") < t.index("Sample line") < t.index("✨ Rewrite line")
    assert t.count("✨") == 2 and out["ready"].index("<svg", out["ready"].index('onclick="nvBio()"')) < out["ready"].index("Write from bio</button>")          # (the book is Write from bio's)
    assert "Drafting…" in button(out["busy"], "desc") and "ql-ring" in button(out["busy"], "desc") and 'disabled onclick="nvBio()"' in out["busy"]
    assert "Drafting…" not in button(out["busy"], "line")
    assert "Drafted.</textarea>" in out["done"] and "nvUndo('desc')" in out["done"] and out["sent"] == [["/config/custom-voice/draft", {"uuid": "u", "what": "description", "description": "My words."}]]
    assert out["undone"] == ["My words.", False] and out["untouched"] is False
    assert "Start.</textarea>" in out["failed"]
    assert "draft a voice description · The model didn" in text_of(out["failed"]) and "You can still use Write from bio or type your own." in out["failed"]
    assert "let AI expand it." not in out["failed"]          # (the warning takes the hint's place)
    assert "Drafting…" in button(out["lineBusy"], "line") and "rewrite the line · The model didn" in text_of(out["lineFailed"]) and "Line.</textarea>" in out["lineFailed"]
    assert out["lineDone"][0] == "A new line." and "nvUndo('line')" in out["lineDone"][1] and out["lineUndone"] == "Mine."
    assert out["bio"] == ["From the bio.", True] and out["closed"] is None
