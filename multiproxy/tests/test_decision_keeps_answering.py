"""A running decision model keeps answering until the one picked is downloaded and takes over. Stand-in engines only."""
import asyncio

import pytest

import decision_wiring as dw
from tests.decision_helpers import installed_engine

QUESTION = {"q": {"type": "noul", "instructions": "Is someone standing at a gate?"}}


class _Log:
    def info(self, *a):
        pass

    warning = info


def handles(engine, settings):
    return dw.DecisionHandles(engine, lambda: {**settings, "decision_order": ["local"], "cloud_only": False, "ask_when_unsure": False}, _Log())


async def answers(h):
    return await h.try_local("A guard at a gate.", QUESTION, "t")


@pytest.mark.asyncio
async def test_a_pick_that_is_not_downloaded_leaves_the_running_model_answering(tmp_path):
    engine, settings, _ = await installed_engine(tmp_path, port_range=(29600, 29619))
    try:
        settings["model"] = "lev"
        h = handles(engine, settings)
        assert not engine.installed() and h.order(None, False)[0] == "local"
        assert await answers(h) and engine.model_label() == "fake kev-4b"
        await engine.restart()
        assert engine.state == "ready" and engine.loaded_model == "kev-4b", "Restart brings back the one that was running"
        await engine.stop()
        assert h.order(None, False) is None, "nothing running and the pick not downloaded: as before"
    finally:
        await engine.close()


@pytest.mark.asyncio
async def test_it_answers_during_the_download_and_the_new_one_takes_over(tmp_path):
    engine, settings, _ = await installed_engine(tmp_path, port_range=(29620, 29639))
    try:
        h = handles(engine, settings)
        settings["model"] = "lev"
        gate, real = asyncio.Event(), engine.store.get

        async def held(*a, **k):
            await gate.wait()
            return await real(*a, **k)
        engine.store.get = held
        job = engine.start_install()
        await asyncio.sleep(0.2)
        assert job.state == "running" and engine.state == "ready" and await answers(h)
        engine.cancel_install()
        await asyncio.gather(job.task, return_exceptions=True)
        assert engine.state == "ready" and await answers(h), "a cancelled download leaves it running"
        job = engine.start_install()
        await asyncio.sleep(0.1)
        gate.set()
        await job.task
        assert job.state == "done" and engine.loaded_model == "lev" and engine.state == "ready"
    finally:
        await engine.close()


@pytest.mark.asyncio
async def test_uninstall_frees_what_it_says(tmp_path):
    engine, _, _ = await installed_engine(tmp_path, port_range=(29640, 29659))
    try:
        said = engine.status()["uninstallFreesBytes"]
        assert await engine.uninstall() == said
    finally:
        await engine.close()
