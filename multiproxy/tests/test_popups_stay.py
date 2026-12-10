"""Pop-ups that stay until you close them, and Make a voice showing its takes again after Close. The page scripts run under Node with a tiny stand-in for the browser; no SkyrimNet."""
import decision_ui
import fix_voice_ui
import other_pcs_ui
import voice_emotions
import voice_ui

from test_custom_voice import World, run, w  # noqa: F401  (the Custom voice stand-ins and their fixture)
from test_npc_voices_card import pytestmark, run_js  # noqa: F401


def test_the_takes_are_shown_again_after_close_until_their_hour_is_up(w):
    assert w.cv.record("00AB12")["last"] is None
    job = run(w.make(2, accent="en-GB"))
    last = w.cv.record("00AB12")["last"]
    assert [t["id"] for t in last["takes"]] == [t["id"] for t in job["takes"]] and [t["state"] for t in last["takes"]] == ["ready", "ready"]
    assert last["job"] in w.cv.jobs and last["nTakes"] == 2 and last["accent"] == "en-GB" and last["description"] and "British" not in last["description"]
    assert w.cv.last_takes("00AB77") is None          # (another NPC)
    w.now += 3700
    assert w.cv.record("00AB12")["last"] is None


def test_only_the_pop_ups_holding_work_ignore_a_click_outside(tmp_path):
    out = run_js("""
      const handlers = {}; const box = { style: {}, innerHTML: '', addEventListener: (n, f) => { handlers[n] = f; }, toggleAttribute: (n, on) => { box.stay = on; } };
      document.createElement = () => box;
      nvA = A; nvS = S;
      const click = d => { nvDlg = d; nvBoxDraw(); const stay = box.stay; handlers.click({ target: box }); return [stay, nvDlg === d]; };
      const make = { kind: 'make', uuid: 'a', name: 'Hulda', description: '', line: '', accent: 'Default', accents: ['Default'], nTakes: 3, blocked: '', warn: '', max: 500, takes: [] };
      OUT.make = click(make);
      OUT.set = click({ kind: 'set', row: M.rows[0], from: 'x', choose: false, strength: 4, opt: false, warn: '', busy: false });
      OUT.replace = click({ kind: 'confirm', who: 'Hulda', title: 'Replace?', body: 'x', ok: 'Replace', back: make });
      OUT.plain = click({ kind: 'confirm', who: 'Hulda', title: 'Delete?', body: 'x', ok: 'Delete' });
    """, tmp_path)
    assert out["make"] == [True, True] and out["set"] == [True, True] and out["replace"] == [True, True]
    assert out["plain"] == [False, False]


def test_opening_an_npc_again_brings_back_its_takes_and_carries_on_watching(tmp_path):
    out = run_js("""
      (async () => {
        const last = { job: 'j1', description: 'A gruff voice.', line: 'Halt.', accent: 'Default', nTakes: 2, takes: [{ id: 't1', state: 'ready', detail: '' }, { id: 't2', state: 'making', detail: '' }] };
        const asked = [];
        global.fetch = async url => { asked.push(url); return { ok: true, json: async () => url.includes('/job') ? { state: 'done', takes: [{ id: 't1', state: 'ready' }, { id: 't2', state: 'ready' }] } :
          { name: 'Hulda', description: 'From her race.', line: 'Default line.', accents: ['Default'], takes: 3, last: last } }; };
        nvA = A; nvS = S;
        await nvOpenMake('a'); await new Promise(r => setTimeout(r, 30));
        OUT.d = [nvDlg.description, nvDlg.line, nvDlg.nTakes, nvDlg.job, nvDlg.takes.map(t => t.state)]; OUT.asked = asked.length;
        console.log(JSON.stringify(OUT));
      })();
    """, tmp_path)
    assert out["d"] == ["A gruff voice.", "Halt.", 2, "j1", ["ready", "ready"]] and out["asked"] == 2


def test_the_other_pop_ups_that_hold_work_are_wired_the_same_way():
    assert "fv && fv.ask !== undefined) fvClose()" in fix_voice_ui.JS and "toggleAttribute('data-stay', fv.ask === undefined)" in fix_voice_ui.JS
    assert 'id="heModal" class="op-modal" data-stay' in voice_emotions.PANE_HTML and "!heData) heClose()" in voice_emotions.PANE_HTML
    assert "!vcStays()) vcCloseModal()" in voice_ui.VOICE_PANE_HTML and "vcModal.type === 'clip'" in voice_ui.VOICE_JS
    assert "!dcStays()) dcCloseModal()" in decision_ui.DECISION_PANE_HTML and "dcModal.type === 'limit'" in decision_ui.DECISION_JS
    assert 'id="opFolderModal" class="op-modal" data-stay style="display:none"></div>' in other_pcs_ui.OTHER_PCS_PANE_HTML


def test_the_page_carries_the_focus_script(proxy_module, test_client):
    page = test_client.get("/").text
    assert page.count("function psRestore()") == 1 and "new MutationObserver(psRestore)" in page
