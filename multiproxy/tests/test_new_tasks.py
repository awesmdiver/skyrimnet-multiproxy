"""Welcome 3 (2026-11-22): a new SkyrimNet task appears: detect it, check it, tell the player once (new_tasks.py, new_tasks_ui.py).

Masked copies of SkyrimNet's files in scratch folders only; nothing of the real SkyrimNet folder or the running copy is touched.
"""
import hashlib
import json
import os
import shutil
import subprocess
import tempfile

import pytest

import new_tasks as nt
import new_tasks_ui
import steps_ui
import skyrimnet_import as si
import task_choices

FIX = os.path.join(os.path.dirname(__file__), "fixtures", "skyrimnet_welcome")
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node isn't installed")


def task(key, multi=False, model="gpt-x"):
    return {"key": key, "alreadyMultiproxy": multi, "models": [{"name": model}]}


BASE = [task("dialogue"), task("memory"), task("combat")]


def names(pub):
    return [(t["task"], t["name"]) for g in pub["notice"]["groups"] for t in g["tasks"]]


class Rig:
    def __init__(self, tmp_path):
        self.nt = nt.NewTasks(str(tmp_path / "new-tasks.json"))
        self.seen = {}

    def review(self, tasks, folder="C:/SkyrimNet-A", known=()):
        return self.nt.review(folder, tasks, set(known), lambda k: self.seen.get(k))


# ---- detect, check, say ----------------------------------------------------------------------------------------------------------------------------
def test_the_first_look_at_a_setup_is_silent_whatever_it_lists(tmp_path):
    r = Rig(tmp_path)
    assert r.review(BASE + [task("mod_scene")]) == {"pending": [], "left": [], "unnamed": []}


def test_a_new_task_already_sending_multiproxy_is_silent_and_learned(tmp_path):
    r = Rig(tmp_path)
    r.review(BASE)
    out = r.review(BASE + [task("mod_scene", multi=True, model="multiproxy")])
    assert out["pending"] == [] and out["left"] == []
    assert "mod_scene" in json.load(open(tmp_path / "new-tasks.json"))["setups"][nt.setup_id("C:/SkyrimNet-A")]["known"]


def test_a_new_task_seen_sending_its_own_name_is_silent_too_and_a_plain_one_is_not(tmp_path):
    r = Rig(tmp_path)
    r.review(BASE)
    r.seen["mod_scene"] = {"model": "MultiProxy", "at": 5}          # plain: not a name of its own
    assert [p["key"] for p in r.review(BASE + [task("mod_scene")])["pending"]] == ["mod_scene"]
    r.seen["mod_scene"] = {"model": "MultiProxy/mod_scene", "at": 6}
    assert r.review(BASE + [task("mod_scene")])["pending"] == []


def test_a_new_task_sending_another_name_is_one_pending_task_with_what_it_sends(tmp_path):
    r = Rig(tmp_path)
    r.review(BASE)
    out = r.review(BASE + [task("mod_scene", model="claude-haiku-5-5")])
    assert [p["key"] for p in out["pending"]] == ["mod_scene"] and out["pending"][0]["sends"] == "claude-haiku-5-5"
    pub = nt.public(out, "found")
    assert pub["notice"]["head"] == "SkyrimNet has a new task that can be imported into MultiProxy: mod_scene"
    assert pub["notice"]["fix"] == "In SkyrimNet, open **AI > Models**, find this task, pick **MultiProxy** and type its name below as the model:"
    assert pub["notice"]["leave"] == "Leave it as it is" and names(pub) == [("mod_scene", "multiproxy/mod-scene")]


def test_nothing_is_said_when_there_is_nothing_new_and_a_known_or_routed_task_is_never_new(tmp_path):
    r = Rig(tmp_path)
    r.review(BASE)
    assert nt.public(r.review(BASE), "found")["notice"] is None
    out = r.review(BASE + [task("mod_scene")], known={"mod_scene"})              # (it has a route or was seen: MultiProxy already knows it)
    assert out["pending"] == []


def test_a_task_left_alone_is_silent_next_time_and_listed_for_reconsidering(tmp_path):
    r = Rig(tmp_path)
    tasks = BASE + [task("mod_scene")]
    r.review(BASE)
    assert len(r.review(tasks)["pending"]) == 1
    r.nt.leave("C:/SkyrimNet-A", ["mod_scene"])
    again = r.review(tasks)
    assert again["pending"] == [] and again["left"] == [{"key": "mod_scene", "name": "mod_scene"}]
    assert nt.public(again, "found")["notice"] is None
    fresh = nt.NewTasks(str(tmp_path / "new-tasks.json"))                          # (it is remembered across a restart)
    assert fresh.review("C:/SkyrimNet-A", tasks, set(), lambda k: None)["pending"] == []
    r.nt.reconsider("C:/SkyrimNet-A", "mod_scene")
    assert [p["key"] for p in r.review(tasks)["pending"]] == ["mod_scene"], "the choice can be reconsidered"


def test_a_task_left_alone_that_later_sends_multiproxy_is_simply_managed(tmp_path):
    r = Rig(tmp_path)
    r.review(BASE)
    r.review(BASE + [task("mod_scene")])
    r.nt.leave("C:/SkyrimNet-A", ["mod_scene"])
    out = r.review(BASE + [task("mod_scene", multi=True, model="multiproxy")])
    assert out == {"pending": [], "left": [], "unnamed": []}


def test_several_new_tasks_are_one_review_and_one_leave_covers_them_all(tmp_path):
    r = Rig(tmp_path)
    r.review(BASE)
    tasks = BASE + [task("mod_a"), task("mod_b"), task("mod_c", multi=True, model="multiproxy")]
    out = r.review(tasks)
    assert [p["key"] for p in out["pending"]] == ["mod_a", "mod_b"], "the one already on multiproxy is not counted"
    pub = nt.public(out, "found")
    assert pub["notice"]["head"] == "SkyrimNet has 2 new tasks that can be imported into MultiProxy."
    assert names(pub) == [("mod_a", "multiproxy/mod-a"), ("mod_b", "multiproxy/mod-b")], "each task with its own name to type"
    assert pub["notice"]["fix"] == "In SkyrimNet, open **AI > Models**, find the task, pick **MultiProxy** and type its name below as the model:"
    assert pub["notice"]["leave"] == "Leave them as they are"
    r.nt.leave("C:/SkyrimNet-A", [p["key"] for p in out["pending"]])
    assert r.review(tasks)["pending"] == []


def test_the_memory_is_per_skyrimnet_setup(tmp_path):
    r = Rig(tmp_path)
    r.review(BASE)
    r.review(BASE + [task("mod_scene")])
    r.nt.leave("C:/SkyrimNet-A", ["mod_scene"])
    assert r.review(BASE, folder="C:/SkyrimNet-B")["pending"] == [], "another setup's first look is silent"
    assert [p["key"] for p in r.review(BASE + [task("mod_scene")], folder="C:/SkyrimNet-B")["pending"]] == ["mod_scene"], "and the choice made for A is not B's"


def test_decisions_and_the_default_are_never_new_tasks(tmp_path):
    r = Rig(tmp_path)
    r.review(BASE)
    assert r.review(BASE + [task("decisions"), task("default")])["pending"] == []


def test_the_exact_words():
    assert nt.WORDS["one"] == "SkyrimNet has a new task that can be imported into MultiProxy: {name}"
    assert nt.WORDS["rowNew"] == "New task" and nt.WORDS["left"] == "You left this task as it is." and nt.WORDS["again"] == "Ask me again"
    assert nt.WORDS["many"] == "SkyrimNet has {n} new tasks that can be imported into MultiProxy."
    assert not any("type multiproxy" in w for w in nt.WORDS.values()), "a task is never told to type the plain name"


def test_a_task_that_was_left_and_has_been_seen_sending_its_name_stops_being_listed_even_though_the_program_now_knows_it(tmp_path):
    r = Rig(tmp_path)
    r.review(BASE)
    r.review(BASE + [task("mod_scene")])
    r.nt.leave("C:/SkyrimNet-A", ["mod_scene"])
    r.seen["mod_scene"] = {"model": "multiproxy/mod_scene", "at": 5}
    assert r.review(BASE + [task("mod_scene")], known={"mod_scene"}) == {"pending": [], "left": [], "unnamed": []}          # (the program counts every task it has seen as known)


# ---- reading SkyrimNet's real shape, and writing nothing into it ------------------------------------------------------------------------------------
def _net(tmp_path):
    folder = tmp_path / "SkyrimNet"
    (folder / "config").mkdir(parents=True)
    for f in ("OpenRouter.yaml", "Providers.yaml"):
        shutil.copy(os.path.join(FIX, f), folder / "config" / f)
    return str(folder)


def _hash_tree(folder):
    h = hashlib.sha1()
    for root, _dirs, files in sorted(os.walk(folder)):
        for f in sorted(files):
            h.update(f.encode())
            h.update(open(os.path.join(root, f), "rb").read())
    return h.hexdigest()


def _add_variant(net, key, model):
    p = os.path.join(net, "config", "OpenRouter.yaml")
    text = open(p, encoding="utf-8").read()
    text = text.replace("    decisions:", f"    {key}:\n      model_name: {model}\n    decisions:", 1)
    open(p, "w", encoding="utf-8").write(text)


def test_a_task_added_to_skyrimnets_file_is_detected_and_skyrimnets_folder_is_never_written(tmp_path):
    net = _net(tmp_path)
    book = nt.NewTasks(str(tmp_path / "data-new-tasks.json"))

    def look():
        s = si.read_setup(net)
        return book.review(s.folder, [dict(t) for t in s.tasks[1:]], set(), lambda k: None)

    assert look()["pending"] == [], "the first look is silent"
    _add_variant(net, "mod_scene_writer", "claude-haiku-5-5")
    before = _hash_tree(net)
    out = look()
    assert [p["key"] for p in out["pending"]] == ["mod_scene_writer"] and out["pending"][0]["sends"] == "claude-haiku-5-5"
    book.leave(net, ["mod_scene_writer"])
    assert look()["pending"] == []
    assert _hash_tree(net) == before, "nothing was written into SkyrimNet's folder"
    _add_variant(net, "mod_two", "multiproxy")
    assert look()["pending"] == [], "a new task that already sends multiproxy says nothing"


# ---- the endpoints ---------------------------------------------------------------------------------------------------------------------------------
def test_the_endpoints_review_leave_and_reconsider(proxy_module, test_client, tmp_path, monkeypatch):
    net = _net(tmp_path)
    monkeypatch.setattr(proxy_module, "_NEW_TASKS", nt.NewTasks(str(tmp_path / "nt.json")))
    monkeypatch.setattr(proxy_module, "_read_skyrimnet_setup", lambda folder="": si.read_setup(net))
    monkeypatch.setitem(proxy_module._new_tasks_read, "setup", None)
    h = {"X-MultiProxy": "1"}
    first = test_client.get("/config/new-tasks").json()
    assert first["status"] == "found" and first["pending"] == [] and first["notice"] is None
    _add_variant(net, "mod_scene_writer", "claude-haiku-5-5")
    monkeypatch.setitem(proxy_module._new_tasks_read, "setup", None)
    got = test_client.get("/config/new-tasks").json()
    assert [p["key"] for p in got["pending"]] == ["mod_scene_writer"] and got["notice"]["leave"] == "Leave it as it is"
    after = test_client.post("/config/new-tasks/leave", json={"keys": ["mod_scene_writer"]}, headers=h).json()
    assert after["pending"] == [] and [p["key"] for p in after["left"]] == ["mod_scene_writer"] and after["notice"] is None
    back = test_client.post("/config/new-tasks/reconsider", json={"key": "mod_scene_writer"}, headers=h).json()
    assert [p["key"] for p in back["pending"]] == ["mod_scene_writer"]
    assert test_client.post("/config/new-tasks/nonsense", json={}, headers=h).status_code == 404


def test_a_setup_that_is_not_found_says_so_plainly_and_notices_nothing(proxy_module, test_client, tmp_path, monkeypatch):
    monkeypatch.setattr(proxy_module, "_read_skyrimnet_setup", lambda folder="": si.read_setup(skyrim_path=str(tmp_path / "nothing")))
    monkeypatch.setitem(proxy_module._new_tasks_read, "setup", None)
    got = test_client.get("/config/new-tasks").json()
    assert got["status"] == "not-found" and got["pending"] == [] and got["notice"] is None


# ---- the page --------------------------------------------------------------------------------------------------------------------------------------
def _pill_js():
    """The app's own copy pill (steps_ui.mpPill and its click), as the page has it."""
    src = steps_ui.JS
    start = src.index("function mpPill(")
    return src[start:src.index("// The key icon button", start)]


def _run(body):
    src = ("const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/\"/g, '&quot;');\n"
           "const box = { innerHTML: '' }; let repaints = 0; const ovRepaint = () => { repaints++; }; const posts = [];\n"
           "const document = { getElementById: id => id === 'qsNewTasks' ? box : null };\n"
           "const MP_COPY_SVG = '<svg></svg>'; const mpEsc = esc;\n" + _pill_js() + "\n"
           "let ANSWER = null; globalThis.fetch = async (url, init) => { if (init && init.method === 'POST') posts.push({ url, body: JSON.parse(init.body) }); return { ok: true, json: async () => ANSWER }; };\n"
           + new_tasks_ui.JS + "\n(async () => { const out = {};\n" + body + "\nconsole.log(JSON.stringify(out)); })();\n")
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(src)
        path = f.name
    try:
        proc = subprocess.run([NODE, path], capture_output=True, timeout=30)
    finally:
        os.unlink(path)
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")
    return json.loads(proc.stdout.decode("utf-8"))


@needs_node
def test_the_notice_the_row_words_and_one_repaint_per_change():
    one = nt.public({"pending": [{"key": "mod_scene", "name": "mod_scene"}], "left": [{"key": "old", "name": "old"}]}, "found")
    many = nt.public({"pending": [{"key": "a", "name": "a"}, {"key": "b", "name": "b"}], "left": []}, "found")
    r = _run(f"""
ANSWER = {json.dumps(one)}; await ntDraw(true); out.one = box.innerHTML; out.repaints1 = repaints;
await ntDraw(true); out.repaints2 = repaints;
out.pendingRow = ntRowNote({{ key: 'mod_scene' }}); out.leftRow = ntRowNote({{ key: 'old' }}); out.plainRow = ntRowNote({{ key: 'dialogue' }});
ntManual(); out.oneNames = box.innerHTML; ntManual();
ANSWER = {json.dumps(many)}; await ntDraw(true); out.many = box.innerHTML; ntManual(); out.manyNames = box.innerHTML;
ntLeave(); await new Promise(r => setTimeout(r, 20)); out.posts = posts;
""")
    assert "SkyrimNet has a new task that can be imported into MultiProxy: mod_scene" in r["one"] and "Leave it as it is" in r["one"]
    assert "MultiProxy can create a new SkyrimNet preset with this task added. It copies your existing SkyrimNet model settings and adds only the new task—everything else stays as-is, and your earlier presets are not changed." in r["one"] and "<code>mod_scene</code>" in r["one"] and "mp-cp" not in r["one"]
    assert "Make a preset" in r["one"] and "Type them yourself" in r["one"] and "Hide the names" not in r["one"]
    assert "In SkyrimNet, open <b>AI &gt; Models</b>, find this task" in r["oneNames"] and "Hide the names" in r["oneNames"]
    assert 'data-copy="multiproxy/mod-scene"' in r["oneNames"] and r["oneNames"].count('class="mp-cp"') == 1 and 'tabindex="0"' in r["oneNames"], "its name copies when clicked, with the keyboard too"
    assert r["repaints1"] == 1 and r["repaints2"] == 1, "the rows are redrawn once per change, not at every look"
    assert r["pendingRow"] == ' <span class="soft">New task</span>', "the small word, for a task waiting for a decision"
    assert "You left this task as it is." in r["leftRow"] and "Ask me again" in r["leftRow"] and r["plainRow"] == ""
    assert "<code>a</code><code>b</code>" in r["many"] and "Other tasks" in r["many"] and "multiproxy/" not in r["many"], "the MultiProxy names show only after Type them yourself"
    assert 'data-copy="multiproxy/a"' in r["manyNames"] and 'data-copy="multiproxy/b"' in r["manyNames"]
    assert "Leave them as they are" in r["many"] and r["many"].count('class="nt-card"') == 1 and r["manyNames"].index("type its name below") < r["manyNames"].index("nt-grid"), "the sentence, then the names"
    assert r["posts"][0]["url"] == "/config/new-tasks/leave" and r["posts"][0]["body"] == {"keys": ["a", "b"]}


def test_the_page_carries_the_notice_and_the_row_hook(proxy_module, test_client):
    h = test_client.get("/").text
    assert 'id="qsNewTasks"' in h and "function ntDraw(" in h and "ntRowNote(t)" in h and ".nt-card" in h
    assert "if (typeof ntDraw === 'function') ntDraw();" in h
    import slow_page_ui
    assert ["/config/new-tasks", "Quick Switch tab"] in slow_page_ui.PARTS


@needs_node
def test_a_new_task_that_needs_a_decision_is_shown_first_in_the_quick_switch_card():
    from tests.test_quick_switch_card import ai, data, entry, node, script
    tasks = [entry(k, k.title(), ai("m", "DeepSeek")) for k in ("dialogue", "memory", "combat", "vision", "mod_scene")]
    out = node(script("function ntPending(k) { return k === 'mod_scene'; }\nconsole.log(JSON.stringify(qsOrdered().map(t => t.key)));", data(tasks)))
    assert out[0] == "mod_scene" and out[1:] == ["dialogue", "memory", "combat", "vision"], "the short list (4 rows) would otherwise hide it"
    plain = node(script("console.log(JSON.stringify(qsOrdered().map(t => t.key)));", data(tasks)))
    assert plain == ["dialogue", "memory", "combat", "vision", "mod_scene"], "with nothing pending the order is unchanged"


def test_the_notice_says_the_name_the_player_gave_their_own_provider():
    one = nt.public({"pending": [{"key": "mod_scene", "name": "mod_scene", "sends": "x"}], "left": []}, "found", "My local router")
    assert one["notice"]["fix"] == "In SkyrimNet, open **AI > Models**, find this task, pick **My local router** and type its name below as the model:"
    many = nt.public({"pending": [{"key": "a", "name": "a", "sends": "x"}, {"key": "b", "name": "b", "sends": "x"}], "left": []}, "found", "My local router")
    assert many["notice"]["fix"] == "In SkyrimNet, open **AI > Models**, find the task, pick **My local router** and type its name below as the model:"
    assert "My local router" not in nt.public({"pending": [{"key": "a", "name": "a", "sends": "x"}], "left": []}, "found")["notice"]["fix"]
