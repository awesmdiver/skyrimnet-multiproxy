"""Nano-GPT subscription: only models the subscription includes are offered and defaulted; no subscription keeps the old behaviour."""
import asyncio

import nano_subscription as ns

OLD_ROWS = [["nano/gpt-4o-mini", "GPT-4o mini", "Fast, cheap baseline"],
            ["nano/qwen/qwen3.8-27b-uncensored", "Qwen3.8 27B (uncensored)", "x"]]
LISTING = {"object": "list", "data": [{"id": "qwen/qwen3-coder-next"}, {"id": "deepseek/deepseek-v4-flash-latest"}, {"id": "z-ai/glm-5.3"}]}


def test_has_subscription():
    assert ns.has_subscription({"active": True, "state": "active"})
    assert ns.has_subscription({"active": False, "state": "grace"})
    assert not ns.has_subscription({"active": False, "state": "inactive"})
    assert not ns.has_subscription(None) and not ns.has_subscription([])


def test_included_ids_odd_answers():
    assert ns.included_ids(LISTING)[1] == "deepseek/deepseek-v4-flash-latest"
    assert ns.included_ids({"data": "x"}) == [] and ns.included_ids(None) == []


def test_default_is_always_in_the_list():
    ids = ns.included_ids(LISTING)
    assert ns.default_model(ids) in ids and ns.default_model(ids) != "gpt-4o-mini"
    other = ["a/b", "c/d"]
    assert ns.default_model(other) == "a/b"


def test_no_subscription_is_the_old_behaviour():
    assert ns.default_model(None) == "gpt-4o-mini"
    assert ns.picker_rows("nano/", None, OLD_ROWS) == OLD_ROWS


def test_picker_leaves_models_outside_the_list_without_a_note():
    rows = ns.picker_rows("nano/", ns.included_ids(LISTING), OLD_ROWS)
    assert rows[0][0] == "nano/deepseek/deepseek-v4-flash-latest" and rows[0][2] == ns.INCLUDED_NOTE
    paid = {r[0]: r[2] for r in rows if r[2] == ""}
    assert set(paid) == {"nano/gpt-4o-mini", "nano/qwen/qwen3.8-27b-uncensored"}
    assert all(r[2] == ns.INCLUDED_NOTE for r in rows if r[0] not in paid)


def test_picker_marks_an_included_old_row():
    rows = ns.picker_rows("nano/", ["gpt-4o-mini", "x/y"], OLD_ROWS)
    assert [r for r in rows if r[0] == "nano/gpt-4o-mini"][0][2] == ns.INCLUDED_NOTE


def test_proxy_reads_the_list_only_for_a_subscriber(proxy_module, monkeypatch):
    monkeypatch.setattr(proxy_module, "nano_api_key", "sk-nano-standin")
    proxy_module._nano_sub_cache.update(key=None, at=0.0, ids=None)

    async def sub():
        return ["a/b"]
    monkeypatch.setattr(proxy_module, "_fetch_nano_included", sub)
    assert asyncio.run(proxy_module._nano_included()) == ["a/b"]

    proxy_module._nano_sub_cache.update(key=None, at=0.0, ids=None)

    async def none():
        return None
    monkeypatch.setattr(proxy_module, "_fetch_nano_included", none)
    assert asyncio.run(proxy_module._nano_included()) is None


def test_proxy_no_key_no_list(proxy_module, monkeypatch):
    monkeypatch.setattr(proxy_module, "nano_api_key", None)
    assert asyncio.run(proxy_module._nano_included()) is None
