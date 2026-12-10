"""One settings file (2026-12-07): the move of the other settings files into config.json, and the one safe writer. Every folder here is the test's own."""
import hashlib
import json
import multiprocessing
import threading

import pytest

import automatic_voices
import benchmarks_remote_page
import benchmarks_tab
import free_memory
import installer_helper
import new_tasks
import npc_voices_card
import one_settings as o
import poll_cache
import routing_move
import routing_store
import task_presets

INI = "[General]\n; my own note\nautoclosewithskyrim = yes\nOpenBrowserOnStart = true\nSkyrimProcess = Mine.exe\n[Concurrency]\nGLM = 3\n"
PRESETS = {"presets": [{"id": "p1", "name": "Mine", "saved": 1, "picture": {}, "labels": {}}], "current": None}
ROUTING = {"format": 1, "presets": [{"id": "r1", "name": "Route", "saved": 1, "tasks": {}}], "current": None}
APP = {"key": "discord", "name": "Discord", "exe_name": "discord.exe"}
OLD = {
    "multiproxy.ini": INI,
    "task-presets.json": PRESETS,
    "routing-presets.json": ROUTING,
    "free-memory.json": {"on": False, "reopen": True, "ticked": {"a": APP}, "hidden": {"b": APP}, "closed": {"a": APP}, "asked": ["a"]},
    "new-tasks.json": {"setups": {"x": {"preset": ["dialogue"]}}},
    "npc-voices/npc-voices-card.json": {"first": {"pc": True, "cloud": False}},
    "npc-voices/automatic-voices.json": {"enabled": True, "where": "cloud", "npcs": {"k": {"name": "Lydia"}}},
    "benchmarks/setup.json": {"files": ["a.gguf"], "ticked": ["a"], "hidden": [], "setup": {}},
    "benchmarks/remote-instance.json": {"id": "0123456789abcdef0123456789abcdef"},
    "tester.json": {"id": "k7Q2mXz9ab", "asked": True, "status": "approved", "name": "Lydia"},
}
CONFIG = {"main_port": 8123, "glm_api_key": "not-a-real-key"}


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.delenv("MULTIPROXY_BENCHMARKS_DIR", raising=False)
    o.detach()
    yield
    o.detach()


def make(folder, files=OLD, config=CONFIG):
    """A settings folder as 5.0.0 left it."""
    folder.mkdir(parents=True, exist_ok=True)
    for name, body in files.items():
        p = folder / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body if isinstance(body, str) else json.dumps(body), encoding="utf-8")
    if config is not None:
        (folder / "config.json").write_text(config if isinstance(config, str) else json.dumps(config), encoding="utf-8")
    return folder


def cfg(folder):
    return json.loads((folder / "config.json").read_text(encoding="utf-8"))


def hashes(folder, names):
    return {n: hashlib.sha256((folder / n).read_bytes()).hexdigest() for n in names}


def backups(folder):
    return sorted((folder / "backups").glob(o.BACKUP_PREFIX + "-*/config.json"))


def test_a_500_folder_moves_every_choice_and_leaves_the_old_files(tmp_path):
    make(tmp_path)
    before = hashes(tmp_path, OLD)
    assert o.move(tmp_path) == set(o.SOURCES)
    c = cfg(tmp_path)
    assert c["main_port"] == 8123 and c["glm_api_key"] == "not-a-real-key"
    assert c["program_options"]["General"] == {"autoclosewithskyrim": True, "OpenBrowserOnStart": True, "SkyrimProcess": "Mine.exe"}
    assert c["program_options"]["Concurrency"] == {"GLM": 3}
    assert c["task_presets"] == PRESETS and c["routing_presets"] == ROUTING
    assert c["free_memory"] == {"on": False, "reopen": True, "ticked": {"a": APP}, "hidden": {"b": APP}}
    assert c["new_tasks"] == OLD["new-tasks.json"]
    assert c["npc_voices_card"] == OLD["npc-voices/npc-voices-card.json"]
    assert c["automatic_voices"] == {"enabled": True, "where": "cloud"}
    assert c["benchmarks_setup"] == OLD["benchmarks/setup.json"]
    assert c["benchmarks_instance"] == OLD["benchmarks/remote-instance.json"]
    assert c["tester"] == OLD["tester.json"]
    assert hashes(tmp_path, OLD) == before
    assert json.loads((tmp_path / "free-memory-closed.json").read_text(encoding="utf-8")) == {"closed": {"a": APP}, "asked": ["a"]}
    [copy] = backups(tmp_path)
    assert json.loads(copy.read_text(encoding="utf-8")) == CONFIG, "copied before anything was merged"


def test_every_store_reads_config_json_and_never_the_old_file_again(tmp_path):
    make(tmp_path)
    o.move(tmp_path)
    for name in OLD:          # whatever the old files say now must never be seen
        if name != "npc-voices/automatic-voices.json":
            (tmp_path / name).write_text('{"presets": [], "id": "ffffffffffffffffffffffffffffffff"}', encoding="utf-8")
    before = hashes(tmp_path, OLD)
    book = task_presets.PresetBook(str(tmp_path / "task-presets.json"))
    assert [p["name"] for p in book.list()] == ["Mine"]
    book.remove("p1")
    assert book.list() == [] and cfg(tmp_path)["task_presets"]["presets"] == []
    routes = routing_store.RoutingPresetBook(str(tmp_path / "routing-presets.json"))
    assert [p["name"] for p in routes.load()["presets"]] == ["Route"]
    routes.save({"presets": [], "current": None})
    assert routes.load()["presets"] == []
    assert new_tasks.NewTasks(str(tmp_path / "new-tasks.json")).preset_keys() == {"dialogue"}
    card = npc_voices_card.NpcVoicesCard(tmp_path / "npc-voices")
    assert card._load()["first"] == {"pc": True, "cloud": False}
    assert card.mark_first("cloud") and cfg(tmp_path)["npc_voices_card"]["first"]["cloud"] is True
    base = tmp_path / "benchmarks"
    assert benchmarks_tab.read_setup(base)["files"] == ["a.gguf"]
    benchmarks_tab.write_setup(base, {"files": [], "ticked": [], "hidden": [], "setup": {}})
    assert benchmarks_tab.read_setup(base)["files"] == []
    assert benchmarks_remote_page.instance_id(base) == "0123456789abcdef0123456789abcdef"
    assert hashes(tmp_path, OLD) == before
    assert o.move(tmp_path) == set(o.SOURCES)
    assert cfg(tmp_path)["task_presets"]["presets"] == [], "a deleted preset does not come back"
    assert len(backups(tmp_path)) == 1


def test_free_memory_keeps_what_was_closed_outside_the_settings_file(tmp_path):
    make(tmp_path)
    o.move(tmp_path)
    old = (tmp_path / "free-memory.json").read_bytes()
    fm = free_memory.FreeMemory(lambda: str(tmp_path / "free-memory.json"), system=object())
    state = fm._load()
    assert state["on"] is False and set(state["hidden"]) == {"b"} and set(state["closed"]) == {"a"} and state["asked"] == ["a"]
    state["closed"].clear()
    fm.set_options(on=True)
    assert cfg(tmp_path)["free_memory"]["on"] is True and "closed" not in cfg(tmp_path)["free_memory"]
    assert json.loads((tmp_path / "free-memory-closed.json").read_text(encoding="utf-8"))["closed"] == {}
    assert (tmp_path / "free-memory.json").read_bytes() == old


def test_automatic_voices_moves_only_the_switches(tmp_path):
    make(tmp_path)
    o.move(tmp_path)
    store = automatic_voices.AutoStore(tmp_path / "npc-voices")
    assert store.enabled and store.where == "cloud" and store.npc("k")["name"] == "Lydia"
    store.set(enabled=False, where="pc")
    store.update_npc("k", locked=True)
    assert cfg(tmp_path)["automatic_voices"] == {"enabled": False, "later": False, "where": "pc", "cloud_if_needed": False, "device": "", "picked": False}
    left = json.loads((tmp_path / "npc-voices" / "automatic-voices.json").read_text(encoding="utf-8"))
    assert left["enabled"] is True and left["where"] == "cloud", "as 5.0.0 knew them"
    assert left["npcs"]["k"]["locked"] is True
    again = automatic_voices.AutoStore(tmp_path / "npc-voices")
    assert again.enabled is False and again.npc("k")["locked"] is True


def test_the_options(tmp_path):
    make(tmp_path)
    o.move(tmp_path)
    ini = tmp_path / "multiproxy.ini"
    cp = o.options(str(ini))
    assert cp.getboolean("General", "AutoCloseWithSkyrim") is True and cp.getint("Concurrency", "GLM") == 3
    o.set_option(str(ini), "General", "AutoCloseWithSkyrim", "false")
    assert o.tray_option_bool(ini, "General", "AutoCloseWithSkyrim", True) is False
    o.tray_set_option(ini, "General", "AutoCloseWithSkyrim", "true")
    assert o.options(str(ini)).getboolean("General", "AutoCloseWithSkyrim") is True
    assert list(cfg(tmp_path)["program_options"]["General"]).count("autoclosewithskyrim") == 1
    assert ini.read_text(encoding="utf-8") == INI
    assert o.parser_from({"General": {"FixNpcTags": "maybe"}}).getboolean("General", "FixNpcTags", fallback=True) is True


def test_a_value_already_in_config_json_wins(tmp_path):
    mine = {"id": "zzzzzzzzzz", "asked": False, "status": "", "name": ""}
    make(tmp_path, config={"tester": mine, "program_options": {"General": {"AutoCloseWithSkyrim": False}}})
    o.move(tmp_path)
    assert cfg(tmp_path)["tester"] == mine
    general = cfg(tmp_path)["program_options"]["General"]
    assert general["AutoCloseWithSkyrim"] is False and "autoclosewithskyrim" not in general and general["OpenBrowserOnStart"] is True


def test_a_damaged_old_file_is_skipped_and_logged(tmp_path):
    make(tmp_path, {**OLD, "task-presets.json": "{nope", "multiproxy.ini": "no section here\n"})
    said = []
    assert o.move(tmp_path, said.append) == set(o.SOURCES)
    assert "task_presets" not in cfg(tmp_path) and "program_options" not in cfg(tmp_path)
    assert cfg(tmp_path)["routing_presets"] == ROUTING
    assert sum("damaged" in m for m in said) == 2
    assert (tmp_path / "task-presets.json").read_text(encoding="utf-8") == "{nope"


def test_a_half_done_move_finishes_at_the_next_start(tmp_path, monkeypatch):
    make(tmp_path)
    real = o._read_source

    def held(name, path):
        if name == "task-presets.json":
            raise PermissionError("in use")
        return real(name, path)
    monkeypatch.setattr(o, "_read_source", held)
    assert o.move(tmp_path) == set(o.SOURCES) - {"task-presets.json"}
    assert "task_presets" not in cfg(tmp_path)
    assert not o.redirected(str(tmp_path / "task-presets.json")), "still used from its file"
    monkeypatch.setattr(o, "_read_source", real)
    o.detach()
    assert o.move(tmp_path) == set(o.SOURCES)
    assert cfg(tmp_path)["task_presets"] == PRESETS


def test_no_backup_means_no_move(tmp_path, monkeypatch):
    make(tmp_path)
    monkeypatch.setattr(o.settings_backup, "_make_folder", lambda *a: None)
    assert o.move(tmp_path) == set()
    assert cfg(tmp_path) == CONFIG


def test_a_damaged_config_json_is_left_alone_and_copied_before_any_save(tmp_path):
    make(tmp_path, config="{damaged")
    assert o.move(tmp_path) == set()
    assert (tmp_path / "config.json").read_text(encoding="utf-8") == "{damaged"
    o.save_whole(tmp_path / "config.json", {"page_width": "wide"})
    [kept] = (tmp_path / "backups").glob("config.damaged-*.json")
    assert kept.read_text(encoding="utf-8") == "{damaged"
    o.move(tmp_path)
    assert cfg(tmp_path)["task_presets"] == PRESETS and cfg(tmp_path)["page_width"] == "wide"


def test_damaged_after_the_move_never_brings_the_old_files_back(tmp_path):
    make(tmp_path)
    o.move(tmp_path)
    o.detach()
    (tmp_path / "config.json").write_text("{damaged", encoding="utf-8")
    assert o.move(tmp_path) == set(o.SOURCES)
    o.save_whole(tmp_path / "config.json", {"page_width": "wide"})
    o.detach()
    o.move(tmp_path)
    assert "task_presets" not in cfg(tmp_path)


def test_a_whole_save_does_not_undo_another_writers_change(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"a": 1, "local_models": {"folder": "x"}}), encoding="utf-8")
    mine = o.loaded(poll_cache.ConfigReader(), str(path))
    o.update(path, lambda c: (c.__setitem__("start_with_windows", True), c.__setitem__("task_presets", PRESETS), c["local_models"].__setitem__("port", 5)))
    mine["a"] = 2
    mine["local_models"]["folder"] = "y"
    o.save_whole(path, mine)
    assert cfg(tmp_path) == {"a": 2, "local_models": {"folder": "y", "port": 5}, "start_with_windows": True, "task_presets": PRESETS}
    o.save_whole(path, {"a": 3})          # a plain dict (a reset) still keeps the moved settings
    assert cfg(tmp_path) == {"a": 3, "task_presets": PRESETS}


def _bump(path, key):
    for i in range(25):
        o.update(path, lambda c: c.__setitem__(key, i + 1))


def test_two_programs_and_two_threads_write_without_losing_a_change(tmp_path):
    path = tmp_path / "config.json"
    path.write_text("{}", encoding="utf-8")
    other = multiprocessing.get_context("spawn").Process(target=_bump, args=(str(path), "program"))
    other.start()
    threads = [threading.Thread(target=_bump, args=(str(path), k)) for k in ("one", "two")]
    for t in threads:
        t.start()
    for t in threads:
        t.join(60)
    other.join(60)
    assert cfg(tmp_path) == {"program": 25, "one": 25, "two": 25}


def test_presets_in_config_json_get_the_old_routing_rules_converted(tmp_path):
    book = {"presets": [{"id": "p", "name": "n", "picture": {"routes": {"dialogue": {"how": "cheapest", "ais": ["claude-sonnet-5-5"]}}}}], "current": None}
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"task_presets": book}), encoding="utf-8")
    changes = routing_move.plan({"config": str(path), "presets": None}, lambda *a: None, lambda a: [a], ())
    new = changes[str(path)]
    assert new["task_presets"]["presets"][0]["picture"]["routes"]["dialogue"]["how"] == "order"
    assert new["routing"]["rules_notice"] == ["dialogue"]


def test_the_installer_leaves_a_damaged_settings_file(tmp_path):
    sett = make(tmp_path / "sett", {}, config="{damaged")
    installer_helper.seed_multiproxy(str(tmp_path), str(sett), models_folder=str(tmp_path / "models"))
    assert (sett / "config.json").read_text(encoding="utf-8") == "{damaged"
