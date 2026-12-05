"""Uninstall of the model engine (llama.cpp) while something else runs on it (2026-12-03): the director pressed Uninstall on MSI's engine row ("0 models, 0 running") while
the decision model ran there on that engine; 13 files were in use and the rest was removed. Now: refused up front while the decision model uses it (this PC, a Courier
device, and on the main side for an older Courier), the row says the decision model is running, and a removal is all or nothing. Stand-ins only."""
import os

import pytest

import local_models as lm
import other_pcs as op
import program_uninstall as pu
from tests.test_courier import env  # noqa: F401  (fixture)
from tests.test_program_uninstall import llama, tree
import local_models_ui
import other_pcs_ui


# ---- all or nothing ----
def program(tmp_path):
    root = tmp_path / "models"
    prog = root / "engine" / "b1-cuda"
    prog.mkdir(parents=True)
    for name in ("llama-server.exe", "ggml.dll", "llama-cli.exe", "LICENSE"):
        (prog / name).write_bytes(b"x" * 10)
    return root, root / "engine"


def test_a_file_another_program_has_open_stops_the_whole_removal_and_nothing_is_deleted(tmp_path, monkeypatch):
    root, eng = program(tmp_path)
    monkeypatch.setattr(pu, "in_use", lambda p: str(p).endswith("ggml.dll"))
    before = tree(root)
    with pytest.raises(pu.UninstallError) as e:
        pu.remove_program(root, eng)
    assert e.value.status == 409 and e.value.message == "Files still in use · Nothing removed from `<PC>`: 1 file is in use. Close what uses it and try again."
    assert tree(root) == before, "not one file went"


@pytest.mark.skipif(os.name != "nt", reason="an open file can be deleted outside Windows")
def test_a_really_open_file_is_found_and_a_closed_folder_goes_whole(tmp_path):
    root, eng = program(tmp_path)
    held = open(eng / "b1-cuda" / "ggml.dll", "rb")
    try:
        assert pu.files_in_use(eng) == [str(eng / "b1-cuda" / "ggml.dll")]
        with pytest.raises(pu.UninstallError):
            pu.remove_program(root, eng)
        assert (eng / "b1-cuda" / "llama-cli.exe").exists()
    finally:
        held.close()
    assert pu.remove_program(root, eng) == 40 and not eng.exists()


# ---- refused while the decision model runs on it ----
def test_the_main_side_knows_from_any_courier_report():
    rep = lambda dec, used=None: {"decisions": {"state": dec}, "programs": [{"id": "llamacpp", "engine": {"usedBy": used} if used is not None else {}}]}
    assert op.engine_users_of(rep("ready")) == ["decision model"], "an older Courier: its running decision model runs on this engine"
    assert op.engine_users_of(rep("getting_ready")) == ["decision model"]
    assert op.engine_users_of(rep("stopped")) == [] and op.engine_users_of(rep("not_installed")) == [] and op.engine_users_of({}) == []
    assert op.engine_users_of(rep("ready", [])) == [], "a newer Courier's own answer wins"


@pytest.mark.asyncio
async def test_a_courier_refuses_while_its_decision_model_runs_and_stops_or_removes_nothing(env):  # noqa: F811
    loc = env.courier.local
    env.courier.decisions.engine.state = "ready"                     # (a stand-in: the state the engine reports while llama-server runs for it)
    rep = await env.call("GET", "/courier/v1/report?fresh=1")
    assert llama(rep)["engine"]["usedBy"] == ["decision model"]
    await env.call("POST", "/courier/v1/programs/llamacpp/models/load", {"model": "den-model", "wait": True})
    before = tree(loc.folder)
    status, msg = await env.err("POST", "/courier/v1/programs/llamacpp/uninstall", {})
    assert status == 409 and msg == "Engine still in use · The decision model on <PC> uses this engine. Shut it down on the **Decisions** tab first."
    assert tree(loc.folder) == before and loc.servers["den-model"].state == "running", "nothing stopped, nothing removed"
    env.courier.decisions.engine.state = "stopped"
    out = await env.call("POST", "/courier/v1/programs/llamacpp/uninstall", {})
    assert out["ok"] is True and not (loc.folder / "engine").exists()


def test_this_pc_says_the_same_and_the_rows_show_it():
    assert lm.ENGINE_USED_LINE.replace("<PC>", "this PC").format(user="decision model") == \
        "Engine still in use · The decision model on this PC uses this engine. Shut it down on the **Decisions** tab first."
    js = other_pcs_ui.OTHER_PCS_JS + local_models_ui.LOCAL_MODELS_JS
    assert "', decision model running'" in js, "the count no longer reads 0 models while the decision model runs on it"
    assert "if (r && opEngUsers(r).length) { opUnRefused[id] = true; opRender(); return; }" in js
    assert "if ((e.usedBy || []).length) { lmEngUnRefused = true; lmRender(); return; }" in js
    assert "mpWarn(OP_ENG_USED(users[0], opName(r)), { cls: 'lm-warn op-note' })" in js          # (the shared warning line)
