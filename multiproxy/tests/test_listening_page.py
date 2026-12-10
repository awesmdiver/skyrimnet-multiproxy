"""The public listening page (docs/experiments/data/listening-page): the generator's rules (a voice is held back without a checked licence, a setting that was not recorded is
left out, a sample is made again only when something that makes it changed), the colour codes taken from the link, manifest text never written as HTML, and the page itself
opened from a local folder in a real Chrome and clicked. Stand-in sounds only: no engine, nothing posted."""
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
LP_DIR = ROOT / "docs" / "experiments" / "data" / "listening-page"
if not LP_DIR.is_dir():                                                        # (the public source does not carry the experiments)
    pytest.skip("the listening page's generator is not in this copy", allow_module_level=True)
sys.path.insert(0, str(LP_DIR))
import build_bundle as bb          # noqa: E402
import listening_page as lp        # noqa: E402
import voice_engine as ve          # noqa: E402

NODE = shutil.which("node")
CHROME = next((p for p in (r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe") if os.path.isfile(p)), None)
needs_browser = pytest.mark.skipif(not (NODE and CHROME), reason="needs node and Chrome")


# ---- a small manifest with stand-in sounds ------------------------------------------------------------------------------------------
def tone(path: Path, seconds: float = 1.5, rate: int = 24000, seed: int = 1) -> Path:
    import soundfile as sf
    rng = np.random.default_rng(seed)
    data = lp.normalise(rng.normal(0, 0.1, int(seconds * rate)).astype("float32"), rate)
    sf.write(str(path), data, rate, subtype="PCM_16")
    return path


def sample(path: Path, who, line, build="", **kw):
    s = {"who": who, "line": line, "build": build, "status": "ok", "source": str(path), "engine": "audio.cpp v0.9.8 (CUDA 13.3), MultiProxy's pinned engine", "engineVersion": "v0.9.8",
         "hardware": "desktop, RTX 5090", "madeOn": "2026-12-09", "settings": {"seed": 2026}, "text": "x"}
    s.update(kw)
    return s


def voice(vid, name, key, samples=(), **kw):
    v = {"id": vid, "name": name, "engineKey": key, "model": {"text": f"{name} model", "url": "https://example.org/model"}, "by": {"text": "A maker", "url": "https://example.org"},
         "inMultiProxy": f"Voice tab, {name}", "voiceClip": "A clip", "licence": "A licence", "quirks": "A quirk.", "notice": "A credit line.",
         "licenceChecked": True, "creditChecked": True, "samples": list(samples)}
    v.update(kw)
    return v


def small_manifest(tmp_path: Path) -> dict:
    snd = {n: tone(tmp_path / f"{n}.wav", seed=i) for i, n in enumerate(("a", "b", "c", "d", "e", "f", "g", "h"), 1)}
    pairs = lambda vid, build="": [sample(snd["a"], "woman", "short", build), sample(snd["b"], "man", "short", build), sample(snd["c"], "woman", "long", build), sample(snd["d"], "man", "long", build)]
    return {"seed": 2026, "lines": {"short": "Stay close to the fire tonight.", "long": "Travelers pass through this village every week."},
            "references": {"woman": {"file": str(snd["e"]), "madeWith": "a stand-in", "described": "A calm woman.", "seconds": 1.5, "said": "same words", "meant": "same words", "words": "same words"},
                           "man": {"file": str(snd["f"]), "madeWith": "a stand-in", "described": "A steady man.", "seconds": 1.5, "said": "a gray man", "meant": "a grey man", "words": "a grey man"}},
            "voices": [
                voice("higgs-tts-3", "Higgs TTS 3", "higgs", pairs("h")),
                voice("breeze-tts-2", "Breeze TTS 2", "breeze", pairs("b", "standard") + pairs("b", "quickest"),
                      builds=[{"id": "quickest", "name": "Quickest", "note": "Q4_K file."}, {"id": "standard", "name": "Standard", "note": "Q8_0 file."}]),
                voice("fish-audio-s2-pro", "Fish Audio S2 Pro", "fish", pairs("f")),
                voice("voxcpm2", "VoxCPM2", "voxcpm2"),
                voice("omnivoice", "OmniVoice", "omnivoice", licenceChecked=False, creditChecked=False, heldReason="licence", licence="SECRET LICENCE TEXT"),
                voice("inworld", "Inworld", None, licenceChecked=False, creditChecked=False, heldReason="terms"),
            ]}


def build_it(tmp_path: Path, manifest: dict, name="bundle"):
    out = tmp_path / name
    rep = bb.build(manifest, out, streaming=tuple(ve.STREAMING_VOICES), current=ve.ENGINE_VERSION)
    return out, rep


def public(out: Path) -> dict:
    return json.loads((out / "manifest.json").read_text("utf-8"))


# ---- the generator's rules ------------------------------------------------------------------------------------------------------------
def test_a_voice_without_a_checked_licence_and_credit_line_is_held_back(tmp_path):
    m = small_manifest(tmp_path)
    m["voices"][2]["creditChecked"] = False                  # Fish: licence checked, credit line not
    out, rep = build_it(tmp_path, m)
    pub = {v["id"]: v for v in public(out)["voices"]}
    assert pub["fish-audio-s2-pro"] == {"id": "fish-audio-s2-pro", "name": "Fish Audio S2 Pro", "status": "held", "heldReason": "licence"}
    assert pub["omnivoice"]["status"] == "held" and pub["inworld"] == {"id": "inworld", "name": "Inworld", "status": "held", "heldReason": "terms"}
    assert "SECRET LICENCE TEXT" not in (out / "manifest.js").read_text("utf-8")
    assert not list(out.glob("audio/fish*")) and not list(out.glob("audio/omni*"))
    assert sorted(rep["held"]) == ["fish-audio-s2-pro", "inworld", "omnivoice"]


def test_a_game_voice_or_a_real_person_never_goes_in_even_when_checked(tmp_path):
    m = small_manifest(tmp_path)
    m["voices"][0]["gameVoice"] = True
    m["voices"][1]["realPerson"] = True
    out, _ = build_it(tmp_path, m)
    held = {v["id"] for v in public(out)["voices"] if v["status"] == "held"}
    assert {"higgs-tts-3", "breeze-tts-2"} <= held and not list(out.glob("audio/higgs*")) and not list(out.glob("audio/breeze*"))


def test_the_real_manifest_holds_omnivoice_and_inworld_and_checks_the_rest():
    m = lp.load_manifest()
    ids = [v["id"] for v in m["voices"]]
    assert len(ids) == len(set(ids))
    by = {v["id"]: v for v in m["voices"]}
    assert not lp.is_publishable(by["omnivoice"]) and not lp.is_publishable(by["inworld"])
    assert all(lp.is_publishable(v) for k, v in by.items() if k not in ("omnivoice", "inworld"))
    assert by["fish-audio-s2-pro"]["notice"] == "Built with Fish Audio."
    assert set(m["references"]) == {"woman", "man"} and all(not v.get("gameVoice") and not v.get("realPerson") for v in m["voices"])
    assert all(s["who"] in lp.WHO and s["line"] in lp.LINES for v in m["voices"] for s in v["samples"])


def test_a_setting_that_was_not_recorded_is_left_out_not_guessed(tmp_path):
    m = small_manifest(tmp_path)
    m["voices"][0]["samples"] = [sample(tmp_path / "a.wav", "woman", "short", settings={})]          # nothing recorded
    m["voices"][1]["samples"] = [sample(tmp_path / "a.wav", "woman", "short", "standard", settings={"seed": 2026, "emotionStrength": 4, "emotionStrengthIsDefault": True})]
    out, _ = build_it(tmp_path, m)
    pub = {v["id"]: v for v in public(out)["voices"]}
    assert "seed" not in pub["higgs-tts-3"] and "strength" not in pub["higgs-tts-3"]
    assert pub["breeze-tts-2"]["seed"] == "2026" and pub["breeze-tts-2"]["strength"] == "4 (the default)"
    assert "strength" not in pub["fish-audio-s2-pro"] and pub["fish-audio-s2-pro"]["seed"] == "2026"


def test_the_mode_pill_comes_from_the_programs_own_list_of_streaming_voices(tmp_path, monkeypatch):
    out, _ = build_it(tmp_path, small_manifest(tmp_path))
    pub = {v["id"]: v for v in public(out)["voices"]}
    assert lp.streaming_keys() == tuple(ve.STREAMING_VOICES) and ("fish" in ve.STREAMING_VOICES) and ("breeze" in ve.STREAMING_VOICES)
    assert pub["fish-audio-s2-pro"]["streaming"] is True and pub["breeze-tts-2"]["streaming"] is True and pub["higgs-tts-3"]["streaming"] is False
    monkeypatch.setattr(ve, "STREAMING_VOICES", ("higgs",))                       # change the program's list: the page follows, nothing is copied
    out2, _ = build_it(tmp_path, small_manifest(tmp_path), "bundle2")
    after = {v["id"]: v for v in public(out2)["voices"]}
    assert after["higgs-tts-3"]["streaming"] is True and after["fish-audio-s2-pro"]["streaming"] is False
    assert "breeze" not in (LP_DIR / "page" / "page.js").read_text("utf-8").lower().replace("breeze tts 2", "")


def test_a_failed_take_is_recorded_and_shown_as_failed_and_a_voice_with_no_samples_is_coming(tmp_path):
    m = small_manifest(tmp_path)
    m["voices"][0]["samples"][0] = {"who": "woman", "line": "short", "build": "", "status": "failed", "error": "VoiceEngineError: x"}
    out, _ = build_it(tmp_path, m)
    pub = {v["id"]: v for v in public(out)["voices"]}
    assert {"who": "woman", "line": "short", "build": "", "status": "failed"} in pub["higgs-tts-3"]["samples"]
    assert pub["voxcpm2"]["samples"] == [] and pub["voxcpm2"]["status"] == "ready" and "made" not in pub["voxcpm2"] and "engine" not in pub["voxcpm2"]


def test_the_page_marks_samples_made_with_an_older_engine(tmp_path):
    m = small_manifest(tmp_path)
    for s in m["voices"][0]["samples"]:
        s["engineVersion"] = "v0.9.5"
    out, _ = build_it(tmp_path, m)
    pub = {v["id"]: v for v in public(out)["voices"]}
    assert pub["higgs-tts-3"]["olderEngine"] is True and "olderEngine" not in pub["fish-audio-s2-pro"] or pub["fish-audio-s2-pro"]["olderEngine"] is False
    assert lp.old_engine("v0.9.5", "v0.9.8") and not lp.old_engine("v0.9.8", "v0.9.8") and not lp.old_engine("v0.10.0", "v0.9.8")


def test_a_clips_words_are_shown_only_when_what_was_said_differs_from_what_was_meant(tmp_path):
    out, _ = build_it(tmp_path, small_manifest(tmp_path))
    refs = public(out)["references"]
    assert "said" not in refs["woman"] and "meant" not in refs["woman"]
    assert refs["man"]["said"] == "a gray man" and refs["man"]["meant"] == "a grey man"


def test_the_served_files_are_mp3_at_minus_23_lufs_with_peaks_under_the_limit(tmp_path):
    out, rep = build_it(tmp_path, small_manifest(tmp_path))
    assert not rep["problems"] and rep["served"] and all(f["file"].endswith(".mp3") for f in rep["served"])
    data, rate = lp.read_sound(out / rep["served"][0]["file"])
    m = lp.measure(data, rate)
    assert abs(m["lufs"] + 23) <= 0.5 and m["peakDb"] < -1.5
    assert public(out)["voices"][0]["file"] == "MP3; brought to -23 LUFS, peaks under -1.5 dBFS"
    loud = tmp_path / "loud.wav"
    import soundfile as sf
    sf.write(str(loud), np.random.default_rng(3).normal(0, 0.3, 36000).clip(-1, 1).astype("float32"), 24000, subtype="PCM_16")          # too loud: reported, never repaired
    m2 = small_manifest(tmp_path)
    m2["voices"][0]["samples"][0]["source"] = str(loud)
    _, rep2 = build_it(tmp_path, m2, "bundle3")
    assert any("LUFS" in p for p in rep2["problems"])


def test_a_sample_is_made_again_only_when_something_that_makes_it_changed():
    base = dict(engine_version="v0.9.8", model_sha256="aa", text="hello", settings={"seed": 2026}, clip_sha256="cc")
    k = lp.sample_key(**base)
    assert lp.sample_key(**base) == k
    for change in (dict(engine_version="v0.9.9"), dict(model_sha256="bb"), dict(text="hello."), dict(settings={"seed": 2027}), dict(clip_sha256="dd")):
        assert lp.sample_key(**{**base, **change}) != k


def test_the_made_and_file_rows_say_what_really_happened():
    ok = lambda hw, d: {"status": "ok", "hardware": hw, "madeOn": d}
    assert lp.made_text([ok("desktop, RTX 5090", "2026-11-18/19")]) == "2026-11-18 and 19, desktop, RTX 5090"
    assert lp.made_text([ok("desktop, RTX 5090", "2026-12-09"), ok("MSI laptop, RTX 4090", "2026-12-10")]) == "2026-12-09, desktop, RTX 5090; 2026-12-10, MSI laptop, RTX 4090"
    assert lp.made_text([{"status": "failed"}]) == ""
    assert lp.file_text({"mp3"}) == "MP3; brought to -23 LUFS, peaks under -1.5 dBFS"


def test_no_timing_figures_are_in_the_page_or_its_manifest():
    text = (LP_DIR / "manifest.json").read_text("utf-8")
    samples = [json.loads(text)]
    flat = json.dumps([{k: v for k, v in s.items() if k not in ("measured", "text", "heard")} for v in samples[0]["voices"] for s in v["samples"]])
    assert not re.search(r"makeSeconds|seconds_to|wall|rtf|firstSound", flat, re.I)


# ---- the page's own rules ---------------------------------------------------------------------------------------------------------------
def test_the_page_loads_nothing_from_outside_and_never_writes_html():
    files = {n: (LP_DIR / "page" / n).read_text("utf-8") for n in ("index.html", "page.css", "page.js", "theme.js")}
    for n, t in files.items():
        assert not re.search(r"(?<![\w:])https?://(?!example)", t.replace("^https:\\/\\/", "").replace("/^https:\\/\\/[^\\s\"'<>]+$/", "")) or n == "page.js", n
    for banned in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function", "fetch(", "XMLHttpRequest", "import("):
        assert banned not in files["page.js"] and banned not in files["theme.js"], banned
    csp = re.search(r'Content-Security-Policy" content="([^"]+)"', files["index.html"]).group(1)
    assert "default-src 'none'" in csp and "script-src 'self'" in csp and "unsafe-inline" not in csp and "unsafe-eval" not in csp and "connect-src 'none'" in csp
    assert "@import" not in files["page.css"] and "url(" not in files["page.css"]
    assert 'preload = \'none\'' in files["page.js"]


def run_node(code: str):
    r = subprocess.run([NODE, "-e", code], capture_output=True, text=True, timeout=60, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@pytest.mark.skipif(not NODE, reason="needs node")
def test_colour_codes_from_the_link_are_taken_only_as_plain_six_digit_codes():
    t = str(LP_DIR / "page" / "theme.js").replace("\\", "/")
    got = run_node("const T=require(%s);console.log(JSON.stringify([%s].map(q=>T.fromQuery(q))))" % (json.dumps(t), ",".join(json.dumps(q) for q in [
        "?accent=c9a444&bg=17181d&text=e9e6dc", "?accent=%23c9a444", "?accent=#c9a444", "?accent=c9a44", "?accent=c9a4444", "?accent=red", "?accent=rgb(1,2,3)", "?bg=ZZZZZZ",
        "?accent=C9A444", "?accent=c9a444;color:red", "?accent=url(x)&bg=17181d", "?other=c9a444", "", "?accent=c9a444&accent=ffffff"])))
    neutral = {"accent": "4a6fa5", "bg": "f6f6f4", "text": "1d1d1b"}
    assert got[0] == {"accent": "c9a444", "bg": "17181d", "text": "e9e6dc", "asked": True}
    assert got[8]["accent"] == "c9a444"                                                  # (case does not matter)
    for i in (1, 2, 3, 4, 5, 6, 7, 9, 11, 12):
        assert {k: got[i][k] for k in neutral} == neutral and got[i]["asked"] is False, i
    assert got[10]["accent"] == "4a6fa5" and got[10]["bg"] == "17181d"
    assert got[13]["accent"] == "ffffff"                                                  # (the last one wins; still a plain code)


@pytest.mark.skipif(not NODE, reason="needs node")
def test_links_and_buttons_stay_readable_on_light_and_dark_backgrounds():
    t = str(LP_DIR / "page" / "theme.js").replace("\\", "/")
    cases = [("ffee00", "ffffff", "000000"), ("202020", "17181d", "e9e6dc"), ("c9a444", "17181d", "e9e6dc"), ("4a6fa5", "f6f6f4", "1d1d1b"), ("808080", "808080", "818181"), ("ff0000", "000000", "000000")]
    got = run_node("const T=require(%s);console.log(JSON.stringify(%s.map(([a,b,t])=>{const v=T.derive({accent:a,bg:b,text:t,asked:true});const h=s=>s.slice(1);return [T.contrast(h(v['--accent']),h(v['--bg'])),T.contrast(h(v['--accent']),h(v['--panel'])),T.contrast(h(v['--text']),h(v['--bg'])),T.contrast(h(v['--muted']),h(v['--panel']))]})))" % (json.dumps(t), json.dumps(cases)))
    for row in got:
        assert all(x >= 4.5 for x in row), row


# ---- the page, opened from a local folder, in a real Chrome -----------------------------------------------------------------------------
@needs_browser
def test_the_page_works_in_a_real_browser_opened_from_a_local_folder(tmp_path):
    m = small_manifest(tmp_path)
    out, _ = build_it(tmp_path, m)
    bad = small_manifest(tmp_path)
    bad["voices"] = [voice("evil", "<img src=x onerror=\"window.__pwned=true\">Evil", "higgs", bad["voices"][0]["samples"], quirks="<b>bold</b><script>window.__pwned=true</script>",
                           model={"text": "<i>m</i>", "url": "javascript:window.__pwned=true"}, by={"text": "x", "url": "http://insecure.example"}, licence="<script>1</script>", notice="<b>n</b>")]
    out2, _ = build_it(tmp_path, bad, "hostile")
    profile = tmp_path / "chrome-profile"
    r = subprocess.run([NODE, str(ROOT / "tests" / "listening_page_browser.js"), CHROME, str(profile), "19333", str(out / "index.html"), str(out2 / "index.html")],
                       capture_output=True, text=True, timeout=240, encoding="utf-8")
    assert r.returncode == 0, r.stderr[-1500:]
    o = json.loads(r.stdout.strip().splitlines()[-1])
    n = o["neutral"]
    assert n["title"] == "Hear the voices" and n["cards"] == 6 and n["problems"] == []
    assert n["ids"] == ["higgs-tts-3", "breeze-tts-2", "fish-audio-s2-pro", "voxcpm2", "omnivoice", "inworld"]
    assert n["requestsBeforePlay"] and all(u.startswith(("file:", "data:")) for u in n["requestsBeforePlay"]) and not [u for u in n["requestsBeforePlay"] if u.endswith(".mp3")]
    assert n["preloads"] == ["none"] and n["accent"] == "#4a6fa5" and n["bodyBg"] == "rgb(246, 246, 244)"
    pills = {p[0]: p for p in n["pills"]}
    assert pills["fish-audio-s2-pro"][1:3] == ["Standard & Streaming", "Supports both Standard (plays when finished) and Streaming (starts speaking while generating) on MultiProxy's Voice tab."]
    assert pills["higgs-tts-3"][1:3] == ["Standard only", "Supports Standard only (plays each line once finished); does not stream while generating."] and pills["higgs-tts-3"][3] == 0
    assert pills["omnivoice"][1] is None and "Samples coming" in " ".join(n["statuses"]) and n["statuses"].count("Samples unavailable") == 2
    assert n["lineBefore"] == "\u201cStay close to the fire tonight.\u201d" and n["srcBefore"].endswith("fish-audio-s2-pro__woman__short.mp3")
    assert o["longLine"]["line"] == "\u201cTravelers pass through this village every week.\u201d" and o["longLine"]["src"].endswith("__woman__long.mp3")
    assert o["longLine"]["pressed"] == ["false:", "true:on"] and o["shortAgain"]["pressed"] == ["true", "false"] and o["shortAgain"]["line"].startswith("\u201cStay close")
    assert o["keyboard"]["focused"] == "Long line" and o["keyboard"]["line"].startswith("\u201cTravelers")
    assert o["players"]["firstPlaying"] == 1 and o["players"]["secondPlaying"] == 1 and o["players"]["requestsAfterPlay"]          # (starting one stopped the other; the sound was fetched only on Play)
    assert o["anchor"]["scrolled"] and 0 <= o["anchor"]["top"] < 600 and o["anchor"]["href"] == "#fish-audio-s2-pro" and o["anchor"]["title"] == "Link to this voice"
    assert o["themed"]["accent"] == "#c9a444" and o["themed"]["bodyBg"] == "rgb(23, 24, 29)" and o["themed"]["linkContrast"] >= 4.5 and o["themed"]["problems"] == []
    assert o["badTheme"]["accent"] == "#4a6fa5" and o["badTheme"]["bodyBg"] == "rgb(255, 255, 255)" or o["badTheme"]["bodyBg"] == "rgb(246, 246, 244)"
    assert o["pale"]["contrast"] >= 4.5
    h = o["hostile"]
    assert h["title"] == "Hear the voices" and h["pwned"] is False and h["images"] == 0 and h["bold"] == 0 and "<img" in h["name"] and h["badLink"] == [] and h["problems"] == []
