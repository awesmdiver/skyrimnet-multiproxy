"""Fix this voice (fix_voice.py, fix_voice_ui.py): who gets the button, the dialog's two tabs, the Use button, the empty states, and a swap and a restore against the stand-in dashboard
of #635 (no real SkyrimNet: tests/fake_skyrimnet_dashboard.py)."""
import asyncio
import io
import json
import re
import shutil
import sqlite3
import subprocess
import wave

import pytest

import fix_voice
import fix_voice_ui
import skyrimnet_dashboard as sd
from tests.fake_skyrimnet_dashboard import FakeSkyrimNet


def wav(seconds=0.5):
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes(b"\x00\x01" * int(24000 * seconds))
    return b.getvalue()


class FakeEngine:
    def __init__(self):
        self.calls = []

    async def design_clip(self, description, sentence, seed):
        self.calls.append((description, seed))
        return wav(0.3 + (seed % 5) / 100)


class World:
    def __init__(self, tmp_path):
        self.fake = FakeSkyrimNet()
        self.key = self.fake.add_npc("00AB12", "Gisli", race="Nord", gender="female", **{"class": "Scholar"})
        self.fake.add_npc("00AB99", "Player", key=None, isPlayer=True)
        self.registered = []
        self.clips = {"nord_innkeeper": (wav(0.4), "Welcome, traveller.")}
        self.engine = FakeEngine()
        self.fv = fix_voice.FixVoice(tmp_path / "npc-voices", lambda: sd.Dashboard("http://127.0.0.1:8080", self.fake), self.engine, self.register,
                                     idle=lambda: True, clip_of=lambda v: self.clips.get(v), wait_idle_s=0.2)

    def register(self, title, clip, words):
        self.registered.append((title, len(clip), words))
        return "npc_" + str(len(self.registered))

    @staticmethod
    def run(coro):
        return asyncio.new_event_loop().run_until_complete(coro)

    def writes(self):
        return [c for c in self.fake.calls if c[0] in ("POST", "DELETE")]


@pytest.fixture
def w(tmp_path):
    return World(tmp_path)


# ---- the button: only with a known speaker ----
def test_the_button_shows_only_with_a_known_speaker(w):
    rows = [{"who": "Gisli"}, {"who": "You"}, {"who": "Narrator"}, {"who": None}, {"who": "-"}, {"who": ""}]
    fix_voice.annotate(rows, w.fv.journal)
    assert [r["fix"] for r in rows] == ["fix", None, None, None, None, None]


# ---- opening the dialog ----
def test_open_says_who_and_starts_from_what_skyrimnet_knows(w, tmp_path):
    db = tmp_path / "speed.db"
    with sqlite3.connect(db) as c:
        c.execute("CREATE TABLE voice_log (ts REAL, voice TEXT, who TEXT)")
        c.executemany("INSERT INTO voice_log VALUES (1, ?, ?)", [("femaleeventoned", n) for n in ("Gisli", "Gisli", "Ysolda", "Carlotta", "Narrator", "You")] + [("malenord", "Hulda")])
    w.fv.db = str(db)
    d = w.fv.open("Gisli", "femaleeventoned")
    assert d["blocked"] == "" and d["others"] == 2
    assert d["description"].startswith("A woman's voice: a Nord") and "Their trade: Scholar." in d["description"]
    assert "About them" not in d["description"], "a background is never put in the description box"
    assert w.writes() == []


def test_open_without_the_character_nearby_or_with_two_says_so(w):
    assert w.fv.open("Hulda", "malenord")["blocked"] == "Move closer to Hulda · Stand near `Hulda` in-game to give them a new voice."
    w.fake.add_npc("00CC01", "Gisli")
    assert w.fv.open("Gisli", "femaleeventoned")["blocked"] == "Multiple matches nearby · More than one `Gisli` is near you, so MultiProxy can't tell which one to change."


# ---- takes ----
def test_make_takes_gives_two_different_takes_with_sound(w):
    takes = w.run(w.fv.make_takes("Nord woman,   warm, a little weary"))
    assert len(takes) == 2 and takes[0]["description"] == "Nord woman, warm, a little weary"
    assert w.engine.calls[0][1] != w.engine.calls[1][1]
    assert all(w.fv.take_audio(t["id"]) for t in takes)


# ---- use and put back ----
def test_a_take_is_swapped_in_and_put_back_exactly(w):
    before = (json.dumps(w.fake.overrides, sort_keys=True), dict(w.fake.recordings))
    t = w.run(w.fv.make_takes("Nord woman, warm"))[0]
    out = w.run(w.fv.use("Gisli", "femaleeventoned", {"kind": "take", "id": t["id"]}))
    assert out["ok"] and out["state"] == "done", out
    assert w.fake.overrides[w.key]["Entity.yaml"]["voice_id"] == "npc_1"
    assert w.fake.file_of(w.key) in w.fake.recordings
    op = w.fv.journal.get(out["opId"])
    assert op["who"] == "Gisli" and op["voiceWas"] == "femaleeventoned" and op["source"] == "take" and op["playthrough"] is None
    rows = fix_voice.annotate([{"who": "Gisli"}, {"who": "Ysolda"}], w.fv.journal)
    assert rows[0]["fix"] == "undo" and rows[0]["fixOp"] == out["opId"] and rows[1]["fix"] == "fix"
    back = w.run(w.fv.restore(out["opId"]))
    assert back["state"] == "restored", back
    assert (json.dumps(w.fake.overrides, sort_keys=True), dict(w.fake.recordings)) == before
    assert fix_voice.annotate([{"who": "Gisli"}], w.fv.journal)[0]["fix"] == "fix"


def test_one_of_the_players_clips_is_swapped_in_with_its_words(w):
    out = w.run(w.fv.use("Gisli", "femaleeventoned", {"kind": "clip", "voice": "nord_innkeeper"}))
    assert out["ok"], out
    assert w.fake.recordings[w.fake.file_of(w.key)]["transcript"] == "Welcome, traveller."
    assert w.fv.journal.get(out["opId"])["clip"] == "nord_innkeeper"


def test_a_voice_the_player_chose_is_kept(w):
    w.fake.overrides[w.key] = {"Entity.yaml": {"voice_id": "femalenord"}}
    assert w.fv.open("Gisli", "femalenord")["blocked"] == "Chosen voice kept · `Gisli` already has a chosen voice, so MultiProxy kept it."
    out = w.run(w.fv.use("Gisli", "femalenord", {"kind": "clip", "voice": "nord_innkeeper"}))
    assert (out["ok"], out["detail"]) == (False, "Chosen voice kept · `Gisli` already has a chosen voice, so MultiProxy kept it.")
    assert w.writes() == [] and w.fake.overrides[w.key] == {"Entity.yaml": {"voice_id": "femalenord"}}


def test_an_unknown_reply_stops_with_nothing_written(w):
    w.fake.shape = "v2"
    out = w.run(w.fv.use("Gisli", "femaleeventoned", {"kind": "clip", "voice": "nord_innkeeper"}))
    assert out["ok"] is False and out["detail"] == sd.WORDS["incompatible"]
    assert w.writes() == [] and w.registered == []


def test_put_back_asks_first_when_the_voice_was_changed_since(w):
    out = w.run(w.fv.use("Gisli", "femaleeventoned", {"kind": "clip", "voice": "nord_innkeeper"}))
    w.fake.overrides[w.key]["Entity.yaml"]["voice_id"] = "malebrute"          # the player changed it in SkyrimNet afterwards
    ask = w.run(w.fv.restore(out["opId"]))
    assert ask["state"] == "needs-answer" and ask["detail"] == "This voice was changed after MultiProxy set it. Put the earlier voice back anyway?"
    assert w.fake.overrides[w.key]["Entity.yaml"]["voice_id"] == "malebrute"
    assert w.run(w.fv.restore(out["opId"], anyway=True))["state"] == "restored"


# ---- Make voice (Ready voices' Around you): one exact character, by SkyrimNet's uuid ----
def test_make_voice_writes_for_that_uuid_and_put_back_leaves_no_voice(w):
    other = w.fake.add_npc("00CC01", "Gisli")                       # two characters called Gisli: by name it can't tell, by uuid it can
    assert w.fv.open("Gisli", "")["blocked"] == "Multiple matches nearby · More than one `Gisli` is near you, so MultiProxy can't tell which one to change."
    assert w.fv.open("Gisli", "", "00CC01")["blocked"] == ""
    told = []
    w.fv.on_changed = told.append
    dash = sd.Dashboard("http://127.0.0.1:8080", w.fake)
    npc = next(n for n in dash.nearby() if n.uuid == "00CC01")
    assert w.fv.owner(dash, npc) == {"kind": "none"}
    out = w.run(w.fv.use("Gisli", None, {"kind": "clip", "voice": "nord_innkeeper"}, "00CC01"))
    assert out["ok"], out
    assert other in w.fake.overrides and w.key not in w.fake.overrides, "only that character"
    assert told == ["00CC01"] and w.fv.owner(dash, npc) == {"kind": "ours", "voice": "npc_1"}
    back = w.run(w.fv.restore(out["opId"]))
    assert back["state"] == "restored" and other not in w.fake.overrides and w.fake.file_of(other) not in w.fake.recordings, "back to no custom voice"
    assert told[-1] is None and w.fv.owner(dash, npc) == {"kind": "none"}
    w.fake.overrides[other] = {"Entity.yaml": {"voice_id": "malebrute"}}
    assert w.fv.owner(dash, npc) == {"kind": "skyrimnet"}, "a voice set in SkyrimNet is the player's: never replaced"


@pytest.mark.skipif(shutil.which("node") is None, reason="Node isn't installed")
def test_the_make_voice_window(tmp_path):
    out = run_js(r"""
      answers['/config/fix-voice/open'] = { others: null, description: 'A voice.', blocked: '' };
      await fvOpen('Brenuin', '', 'u2');
      OUT.html = box();
      answers['/config/fix-voice/takes'] = { takes: [{ id: 't1', description: 'Old Nord beggar' }, { id: 't2', description: 'Old Nord beggar' }] };
      await fvMakeTakes(); fvPick('take', 't1');
      answers['/config/fix-voice/use'] = { ok: true, state: 'done' };
      const real = fetch; let sent = null;
      fetch = async (url, opts) => { if (url === '/config/fix-voice/use') sent = JSON.parse(opts.body); return real(url, opts); };
      await fvUse();
      OUT.sent = sent; OUT.calls = calls;
    """, tmp_path)
    t = text_of(out["html"])
    assert "A voice for Brenuin" in t and "A new voice for" not in t
    assert "MultiProxy hasn't heard Brenuin speak yet. The voice you pick is used from Brenuin's first line." in t
    assert "Now" not in t, "no Now row: there's no voice to play yet"
    assert "Describe a voice" in t and "Pick one of your clips" in t and "You can put the old voice back from Brenuin's voice lines." in t and "Cancel" in t
    assert ["/config/fix-voice/open?who=Brenuin&voice=&uuid=u2", "GET"] in out["calls"]
    assert out["sent"] == {"who": "Brenuin", "voice": "", "uuid": "u2", "pick": {"kind": "take", "id": "t1"}}


# ---- the dialog (the page script in Node, with a tiny stand-in for the browser) ----
NODE = shutil.which("node")
PRELUDE = r"""
const elements = {};
function el(id) { return { id, style: {}, innerHTML: '', value: '', addEventListener() {}, focus() {}, setSelectionRange() {} }; }
function byId(id) { const b = elements.fvModalBox; return elements[id] || (b && b.innerHTML.includes('id="' + id + '"') ? (elements[id] = el(id)) : null); }          // (an element the dialog drew)
const document = { getElementById: byId, createElement: () => el(''), body: { appendChild(e) { elements[e.id] = e; } }, addEventListener() {}, activeElement: null };
const calls = [];
let answers = {};
async function fetch(url, opts) { calls.push([url, opts && opts.method || 'GET']); const a = answers[url.split('?')[0]] || {}; return { ok: true, status: 200, json: async () => a, blob: async () => ({}) }; }
function skLoadPage() { calls.push(['reload']); }
"""


def run_js(snippet, tmp_path):
    f = tmp_path / "fv_test.js"
    f.write_text(PRELUDE + fix_voice_ui.JS + "\n(async () => { const OUT = {}; const box = () => elements.fvModalBox.innerHTML + (elements.fvList ? elements.fvList.innerHTML : '');\n" + snippet +
                 "\nconsole.log(JSON.stringify(OUT)); })().catch(e => { console.error(e.stack); process.exit(1); });\n", encoding="utf-8")
    r = subprocess.run([NODE, str(f)], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(r.stdout.strip().splitlines()[-1])


def text_of(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.replace("&#39;", "'").replace("&quot;", '"').replace("&amp;", "&"))).strip()


@pytest.mark.skipif(NODE is None, reason="Node isn't installed")
def test_the_dialog_tabs_use_button_and_empty_states(tmp_path):
    out = run_js(r"""
      OUT.cells = [fvCell({ fix: 'fix', who: 'Gisli', voice: 'femaleeventoned' }), fvCell({ fix: 'undo', fixOp: 'abc' }), fvCell({ fix: null, who: 'Narrator' })];
      answers['/config/fix-voice/open'] = { others: 23, description: "A woman's voice: a Nord.", blocked: '' };
      await fvOpen('Gisli', 'femaleeventoned');
      OUT.describe = box();
      answers['/config/fix-voice/takes'] = { takes: [{ id: 't1', description: 'Nord woman, warm' }, { id: 't2', description: 'Nord woman, warm' }] };
      await fvMakeTakes();
      OUT.takes = box();
      fvPick('take', 't1');
      OUT.picked = box();
      answers['/config/voice/clips'] = { clips: [] };
      fvTab('clips'); await new Promise(r => globalThis.setImmediate ? setImmediate(r) : r());
      OUT.noClips = box();
      fv.clips = [{ voice: 'nord_innkeeper', file: 'nord_innkeeper.wav', seconds: 4.8, source: 'yours', supported: true }, { voice: 'lydia_warm', file: 'lydia_warm.wav', seconds: 6.2, source: 'yours', supported: true }];
      fv.pick = null; fvDraw();
      OUT.clipsHtml = box();
      fvFind('zzz'); OUT.noMatch = elements.fvList.innerHTML;
      fvFind(''); fvPick('clip', 'nord_innkeeper'); OUT.clipPicked = box();
      answers['/config/fix-voice/use'] = { ok: true, state: 'done' };
      await fvUse();
      OUT.afterUse = { open: fv !== null, calls };
      answers['/config/fix-voice/open'] = { others: 0, description: 'x', blocked: 'Chosen voice kept · `Gisli` already has a chosen voice, so MultiProxy kept it.' };
      await fvOpen('Gisli', 'femalenord'); fvPick('take', 't9');
      OUT.blocked = box();
    """, tmp_path)
    assert ">Fix voice<" in out["cells"][0] and ">Put back the old voice<" in out["cells"][1] and out["cells"][2] == ""
    d = text_of(out["describe"])
    assert "A new voice for Gisli" in d and "Gisli shares femaleeventoned with 23 others. This changes only Gisli." in d
    assert "Now femaleeventoned ▶ Play" in d and "Describe a voice" in d and "Pick one of your clips" in d and "Generate takes" in d
    assert re.search(r'id="fvUseBtn" disabled[^>]*>Use<', out["describe"]), "greyed out until a take or a clip is picked; Now can't be picked"
    assert "Take 1" in text_of(out["takes"]) and "Take 2" in text_of(out["takes"]) and re.search(r'id="fvUseBtn" disabled', out["takes"])
    assert re.search(r'id="fvUseBtn" onclick="fvUse\(\)">Use Take 1<', out["picked"])
    assert "No voice clips found yet. Add clips on the Voice tab, or describe a voice instead. Describe a voice" in text_of(out["noClips"])
    assert "nord_innkeeper.wav 4.8 s ▶ Play" in text_of(out["clipsHtml"]) and 'class="fv-slug"' in out["clipsHtml"]
    assert text_of(out["noMatch"]) == 'No clips match "zzz". Clear search'
    assert ">Use nord_innkeeper.wav<" in out["clipPicked"]
    assert out["afterUse"]["open"] is False and ["reload"] in out["afterUse"]["calls"]
    assert ["/config/fix-voice/use", "POST"] in out["afterUse"]["calls"]
    assert "Chosen voice kept" in text_of(out["blocked"]) and "already has a chosen voice, so MultiProxy kept it." in text_of(out["blocked"]) and re.search(r'id="fvUseBtn" disabled', out["blocked"])


def test_the_warning_line_keeps_its_space():
    assert "min-height:1.45em" in fix_voice_ui.CSS and "'&nbsp;') + '</div></div>'" in fix_voice_ui.JS


def test_the_dialog_is_in_the_page_and_its_routes_answer(proxy_module, test_client):
    html = test_client.get("/").text
    assert "function fvOpen" in html and ".fv-dialog" in html and "fvCell(r)" in html
    assert "/config/fix-voice/open" in {getattr(r, "path", "") for r in proxy_module.app.routes}
