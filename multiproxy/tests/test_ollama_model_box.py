"""The Ollama model-name box on a device card: suggestions from that device, "Already installed", and plain answers to a wrong name (2026-10-07)."""
import json

import pytest

import local_models
import model_matches
from tests.test_other_pcs_screen import NODE, draw, model, prog, report, run, server, state, text  # noqa: F401

CATALOG = model_matches.ollama_names(local_models.CATALOG)
INSTALLED = [model("gemma4:latest"), model("gemma4:26b"), model("qwen3:30b")]


def dl_err(name, err):
    return {"model": name, "state": "error", "done": 0, "total": 0, "percent": None, "progress_known": True, "bytes": True, "error": err}


def box(models=INSTALLED, downloads=(), version="0.35.1", typed="", extra="", catalog=CATALOG):
    s = server("MSI", report([prog("ollama", "Ollama", version, models=models, downloads=downloads)]))
    st = state([s])
    st["ollamaCatalog"] = list(catalog)
    return run(f"opState = {json.dumps(st)}; opPcOpen.MSI = true; opDlOpen.MSI = true; opDlText.MSI = {json.dumps(typed)}; {extra}")["body"]


def test_installed_names_are_suggested_first_and_marked_installed():
    h = box()
    lst = h[h.index("<datalist"):h.index("</datalist>")]
    assert 'list="opDlList_MSI"' in h
    for n in ("gemma4:latest", "gemma4:26b", "qwen3:30b"):
        assert f'<option value="{n}" label="installed">' in lst
    assert lst.index("gemma4:latest") < lst.index("easy to get")


def test_catalog_names_come_below_and_skip_what_is_installed():
    assert CATALOG and all(n.startswith("gemma4:") for n in CATALOG)
    h = box()
    lst = h[h.index("<datalist"):h.index("</datalist>")]
    assert 'value="gemma4:26b" label="easy to get"' not in lst
    other = [n for n in CATALOG if n != "gemma4:26b"]
    assert other and all(f'value="{n}" label="easy to get"' in lst for n in other)


def test_an_unreachable_ollama_is_a_plain_box():
    h = box(models=[], catalog=[])
    assert h[h.index("<datalist"):h.index("</datalist>")].endswith('">') and ">Download<" in h and "Already installed" not in h


def test_an_installed_name_says_already_installed_and_sends_nothing():
    assert ">Already installed<" in box(typed="gemma4:latest")
    assert ">Already installed<" in box(typed="gemma4")                      # "gemma4" is gemma4:latest
    assert ">Download<" in box(typed="gemma4:31b")
    s = server("MSI", report([prog("ollama", "Ollama", "0.35.1", models=INSTALLED)]))
    r = run("opState = " + json.dumps(state([s])) + "; opDlText.MSI = 'ollama/gemma4:latest'; opOllamaGet('MSI');")
    assert r["posted"] == []


def test_the_routing_prefix_is_stripped_and_said_quietly():
    h = box(typed="ollama/gemma4:31b")
    assert "Using gemma4:31b" in text(h)
    s = server("MSI", report([prog("ollama", "Ollama", "0.35.1", models=INSTALLED)]))
    r = run("opState = " + json.dumps(state([s])) + "; opDlText.MSI = 'ollama run gemma4:31b'; opOllamaGet('MSI');")
    assert ["/config/other-pcs/courier/action", {"id": "MSI", "program": "ollama", "action": "download", "model": "gemma4:31b"}] in r["posted"]
    assert "Using" not in text(box(typed="gemma4:31b"))


@pytest.mark.parametrize("name,raw,lead,sentence", [
    ("gemma4:31b", "pull model manifest: 412: The model you are attempting to pull requires a newer version of Ollama.", "Ollama update needed", "Couldn't finish gemma4:31b: it needs a newer Ollama than MSI has (0.35.1)."),
    ("google/gemma-4-31b-it", "pull model manifest: file does not exist", "Not an Ollama name", "Couldn't finish google/gemma-4-31b-it: that looks like a Hugging Face name, not an Ollama one."),
    ("gemma-4-31b-it", "pull model manifest: file does not exist", "Model not found", "Couldn't finish gemma-4-31b-it: check the spelling or pick from suggestions (MSI runs Ollama 0.35.1)."),
    ("gemma4:31b", "write /root/.ollama/blobs/x: no space left on device", "Not enough disk space", "Couldn't finish gemma4:31b: MSI is out of room. Free some space and try again."),
    ("gemma4:31b", "pull model manifest: Get \"https://registry.ollama.ai/v2\": dial tcp: lookup registry.ollama.ai: no such host", "No internet on MSI", "Couldn't finish gemma4:31b: MSI couldn't reach the internet. Check its connection and try again."),
    ("gemma4:31b", "Download failed: Cannot connect to host 127.0.0.1:11434 ssl:default", "Ollama not answering", "Couldn't finish gemma4:31b: Ollama on MSI isn't answering. Start it and try again."),
    ("gemma4:31b", "something odd 0x80070005", "Download didn't finish", "Ollama couldn't download gemma4:31b. Check the name and try again."),
])
def test_each_ollama_answer_gets_its_plain_sentence(name, raw, lead, sentence):
    t = text(box(downloads=[dl_err(name, raw)]))
    assert f"{lead} · {sentence}" in t
    for bad in ("manifest", "file does not exist", "0x8007", "/root/", "dial tcp"):
        assert bad not in t.split(lead + " · ", 1)[1]


def test_the_old_red_lines_clear_when_typing_or_closing():
    d = [dl_err("google/gemma-4-31b-it", "pull model manifest: file does not exist")]
    assert "Couldn't finish" in text(box(downloads=d))
    assert "Couldn't finish" not in text(box(downloads=d, extra="opDlInput('MSI', 'g');"))
    assert "Couldn't finish" not in text(box(downloads=d, extra="opDlToggle('MSI'); opDlToggle('MSI');"))
    assert "Couldn't finish" in text(box(downloads=d, extra="opDlInput('MSI', 'g'); delete opDlHide['MSI|google/gemma-4-31b-it'];"))
