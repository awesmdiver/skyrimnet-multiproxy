"""2026-10-26: the Model engine (llama.cpp) row on Other devices opens into the SAME screens as the Local device tab, scoped to one PC and fed by that PC's Courier.

One set of code draws both (lmDeviceHtml in local_models_ui.py); other_pcs_ui.py only builds that PC's state from its report and sends the buttons to that PC's routes.
"""
import re
from unittest.mock import AsyncMock

import pytest

import local_models_ui
import other_pcs
import other_pcs_ui
from tests import test_other_pcs_screen as scr
from tests.test_other_pcs_screen import NODE, draw, model, prog, report, server, text, trow_of

needs_node = pytest.mark.skipif(NODE is None, reason="Node isn't installed")
LM = local_models_ui.LOCAL_MODELS_JS
OP = other_pcs_ui.OTHER_PCS_JS


# ---- one set of code, two scopes ----
def _body(src: str, start: str, end: str) -> str:
    return src[src.index(start):src.index(end, src.index(start))]


def test_both_tabs_draw_through_the_same_functions():
    assert "lmDeviceHtml(s, { addOpen: lmAddOpen" in _body(LM, "function lmRender() {", "// ---------------- Graphics memory card")
    assert "lmDeviceHtml(opLmState(r, p)" in _body(OP, "function opLmBlock(", "// What the Local device tab's buttons do here")
    for name in ("lmModelRow", "lmDlBlock", "lmIcons", "lmLegend", "lmEngineUpdateInline", "lmInstalledEngineExtras", "lmDeviceHtml"):
        assert f"function {name}(" in LM and f"function {name}(" not in OP, f"{name} lives only in the Local device tab's file: the other PC uses it, never a copy"


def test_the_newer_engine_warning_is_the_warning_class_at_the_size_of_the_muted_line_beside_it():
    line = _body(LM, "function lmEngineUpdateInline(", "function lmPickEngine(")
    assert "{ tag: 'span', cls: 'lm-warn' }" in line and "font-size" not in line, "the class carries the look (the shared warning line); no inline size"
    css = local_models_ui.LOCAL_MODELS_CSS if hasattr(local_models_ui, "LOCAL_MODELS_CSS") else open(local_models_ui.__file__, encoding="utf-8").read()
    assert ".lm-statusline .lm-warn { font-size:0.8rem }" in css and ".lm-muted { color:var(--muted); font-size:0.8rem }" in css


def test_every_button_of_the_shared_screens_goes_through_lmDo_never_straight_to_this_pcs_functions():
    shared = _body(LM, "function lmModelRow(", "function lmRender() {") + _body(LM, "function lmEngineUpdateInline(", "function lmPickEngine(")
    shared += _body(LM, "function lmDlBlock(", "const LM_TABLE_WORDS")
    for direct in ("lmStart(", "lmStop(", "lmDownloadModel(", "lmCancel(", "lmPause(", "lmResume(", "lmRemove(", "lmAddKept(", "lmDeleteKept(", "lmUpdateEngine(", "lmUseEngine("):
        assert direct not in shared.replace("function " + direct, ""), f"{direct} is called straight from the shared screens: it would reach this PC from another PC's row"


def test_every_verb_the_screens_send_is_handled_for_another_pc_or_deliberately_not_drawn_there():
    verbs = set(re.findall(r"lmDo\(\\\\'' \+ \w+(?: \+ '\\\\')?, \\\\'(\w+)\\\\'", LM)) | set(re.findall(r"go\('(\w+)'", LM)) | set(re.findall(r"lmDo\(\\\\'' \+ [^,]+, \\\\'(\w+)\\\\'", LM))
    handled = set(re.findall(r"verb === '(\w+)'", OP))
    hidden_on_another_pc = {"pause", "resume", "addKept", "deleteKept"}      # the Courier has no pause and no kept-files list
    assert verbs, "found the verbs"
    assert verbs - handled <= hidden_on_another_pc, verbs - handled - hidden_on_another_pc


@needs_node
def test_the_other_pcs_state_has_the_same_shape_the_local_screens_read():
    keys = {"scope", "supported", "modelServer", "hasGame", "folder", "gpu", "modelsOff", "engine", "engineUpdate", "catalog", "installed", "caps"}
    src = _body(OP, "function opLmState(", "function opLmBlock(")
    for k in keys:
        assert re.search(rf"\b{k}\b", src), k
    assert "hasGame: false" in src and "modelServer: true" in src, "no game runs on a model PC: no Skyrim share, no busiest-moment line"


# ---- every action reaches that PC's route and never this PC's ----
@needs_node
@pytest.mark.parametrize("call, route, body", [
    ("opLmDo('S3', 'download', 'gemma-4-12b')", "/config/other-pcs/courier/action", {"id": "S3", "program": "llamacpp", "action": "download", "model": "gemma-4-12b"}),
    ("opLmDo('S3', 'start', 'tiny')", "/config/other-pcs/courier/action", {"id": "S3", "program": "llamacpp", "action": "load", "model": "tiny"}),
    ("opLmDo('S3', 'stop', 'tiny')", "/config/other-pcs/courier/action", {"id": "S3", "program": "llamacpp", "action": "unload", "model": "tiny"}),
    ("opLmDo('S3', 'cancel', 'model:gemma-4-12b')", "/config/other-pcs/courier/action", {"id": "S3", "program": "llamacpp", "action": "cancel", "model": "gemma-4-12b"}),
    ("opLmDo('S3', 'updateEngine')", "/config/other-pcs/courier/engine", {"id": "S3", "action": "update", "build": ""}),
    ("opLmDo('S3', 'useEngine', 'vulkan')", "/config/other-pcs/courier/engine", {"id": "S3", "action": "use", "kind": "vulkan"}),
    ("lmDo('S3', 'download', 'gemma-4-12b')", "/config/other-pcs/courier/action", {"id": "S3", "program": "llamacpp", "action": "download", "model": "gemma-4-12b"}),
])
def test_each_button_posts_to_that_pcs_courier_route_and_not_to_this_pcs(call, route, body):
    p = prog("llamacpp", "llama.cpp", "b1", state="ready", installed=True, models=[model("tiny", "Tiny")], available=[
        {"id": "gemma-4-12b", "name": "Gemma 4 12B", "size_bytes": 8_000_000_000, "vision": False, "installed": False, "fit": "fits"}])
    rep = report([p])
    rep["settings"]["models_folder_chosen"] = True
    r = draw([server("S3", rep, program="llama.cpp")], opened=["S3"], extra=call + ";")
    assert [route, body] in r["posted"]
    assert not any(u.startswith("/config/local-models") for u, _ in r["posted"]), "never this PC's routes"


@needs_node
def test_the_fit_dots_use_that_pcs_card_not_this_pcs():
    cat = [{"id": "big", "name": "Big", "size_bytes": 30_000_000_000, "vision": False, "installed": False, "fit": "too_big"},
           {"id": "snug", "name": "Snug", "size_bytes": 9_000_000_000, "vision": False, "installed": False, "fit": "tight"},
           {"id": "small", "name": "Small", "size_bytes": 2_000_000_000, "vision": False, "installed": False, "fit": "fits"}]
    p = prog("llamacpp", "llama.cpp", "b1", state="ready", installed=True, available=cat)
    h = draw([server("S3", report([p]), program="llama.cpp")], opened=["S3"], extra="opLmOpen.S3 = true; lmState = { modelsOff: true, scope: 'this' };")["body"]
    assert 'title="Too big for this device"' in trow_of(h, "Big")
    assert 'title="Tight fit on this device"' in trow_of(h, "Snug") and "Skyrim" not in trow_of(h, "Snug")
    assert "lm-dot" not in trow_of(h, "Small")


@needs_node
def test_the_model_name_to_paste_is_written_in_the_other_pc_form():
    p = prog("llamacpp", "llama.cpp", "b1", state="ready", installed=True, models=[model("tiny", "Tiny")], available=[])
    h = draw([server("S3", report([p]), program="llama.cpp")], opened=["S3"], extra="opLmOpen.S3 = true;")["body"]
    assert "Paste this into SkyrimNet's model box: S3/tiny" in text(h) and "copyModel(this, 'S3/tiny')" in h


# ---- the Courier's engine, through the main PC ----
def test_the_main_pc_asks_a_couriers_engine_and_adds_the_plain_label(test_client, proxy_module, monkeypatch):
    got = {}

    async def fake_engine(rid):
        got["id"] = rid
        return {"installed": True, "kind": "cuda-12.8", "build": "b8000", "update": {"available": False}, "options": []}

    monkeypatch.setattr(proxy_module.remote_svc, "courier_engine", fake_engine)
    d = test_client.get("/config/other-pcs/courier/engine?id=s3").json()
    assert got["id"] == "s3" and d["kind"] == "cuda-12.8" and d["label"] == "NVIDIA version"


def test_updating_or_switching_the_engine_only_goes_to_the_named_pc_and_only_for_the_two_actions(test_client, proxy_module, monkeypatch):
    post = AsyncMock(return_value={"ok": True})
    monkeypatch.setattr(proxy_module.remote_svc, "courier_engine_post", post)
    assert test_client.post("/config/other-pcs/courier/engine", json={"id": "s3", "action": "update"}).status_code == 200
    post.assert_awaited_with("s3", {"action": "update"})
    assert test_client.post("/config/other-pcs/courier/engine", json={"id": "s3", "action": "use", "kind": "vulkan"}).status_code == 200
    post.assert_awaited_with("s3", {"action": "use", "kind": "vulkan"})
    n = post.await_count
    assert test_client.post("/config/other-pcs/courier/engine", json={"id": "s3", "action": "uninstall"}).status_code == 400
    assert post.await_count == n


def test_a_pc_that_is_not_paired_is_refused(test_client):
    assert test_client.get("/config/other-pcs/courier/engine?id=nobody").status_code in (400, 404)
    assert test_client.post("/config/other-pcs/courier/engine", json={"id": "nobody", "action": "update"}).status_code in (400, 404)


# ---- nothing happens without a press ----
def test_nothing_is_asked_of_the_other_pc_until_the_row_is_opened_and_nothing_is_installed_by_opening_it():
    assert "if (!opEng[id] || opEng[id].installed !== !!p.installed || opEng[id].at !== (p.version || '')) opEngLoad(id" in _body(OP, "function opLmBlock(", "// What the Local device tab's buttons do here"), "the engine question is asked only inside the open block"
    assert "/config/other-pcs/courier/engine?id=" in OP
    assert "lmPost('/config/other-pcs/courier/engine'" in OP and OP.count("lmPost('/config/other-pcs/courier/engine'") == 2, "only the Update and Use-this-one buttons send to it"


# ---- the engine route with a real paired Courier entry (the route once failed with a 500 that a fake device hid, 2026-11-04) ----
def _paired(proxy_module, rid, can_update):
    r = other_pcs.Remote(id=rid, kind="courier", name=rid, base="http://127.0.0.1:1")
    r.client = object()                       # (the engine answer is faked below; the route only needs a paired Courier entry)
    r.report = {"capabilities": {"update": True} if can_update else {}}
    proxy_module.remote_svc._load()
    proxy_module.remote_svc._remotes[rid] = r
    return r


def _engine(monkeypatch, proxy_module, **info):
    async def fake(rid):
        return {"installed": True, "kind": "cuda-12.8", "build": "b11890", "update": {"available": False}, "options": [], **info}
    monkeypatch.setattr(proxy_module.remote_svc, "courier_engine", fake)


def test_the_engine_route_offers_the_pinned_build_with_a_button_for_a_courier_that_can_take_it(test_client, proxy_module, monkeypatch):
    _paired(proxy_module, "msi", True)
    _engine(monkeypatch, proxy_module, capabilities=["engine-exact-update.v3"])
    resp = test_client.get("/config/other-pcs/courier/engine?id=msi")
    d = resp.json()
    assert resp.status_code == 200 and d["update"]["available"] is True and d["update"]["how"] == "button" and d["update"]["build"] == d["pinnedBuild"]


def test_the_engine_route_says_update_the_courier_first_or_the_plain_line_for_an_old_courier(test_client, proxy_module, monkeypatch):
    _paired(proxy_module, "old-can", True)
    _paired(proxy_module, "old-cannot", False)
    _engine(monkeypatch, proxy_module)
    assert test_client.get("/config/other-pcs/courier/engine?id=old-can").json()["update"]["how"] == "courierFirst"
    assert test_client.get("/config/other-pcs/courier/engine?id=old-cannot").json()["update"]["how"] == "plain"


def test_the_engine_route_for_a_device_that_does_not_exist_is_the_usual_error_not_a_500(test_client):
    assert test_client.get("/config/other-pcs/courier/engine?id=nobody").status_code in (400, 404)
