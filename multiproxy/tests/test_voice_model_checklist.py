"""Every voice model is listed in every place that lists voices (2026-12-09; Fish Audio was left out of the Which voice? pop-up).

The single source: the listed rows of `voice_engine.VOICE_MODELS` (a player's own voice files are not in it). Each test below is one place that must know every voice; a miss
fails with ONE line naming the voice and the place, and pointing at docs/ADDING-A-VOICE-MODEL.md. Where a place legitimately does not list a voice (or a gap is waiting for its
owner), the voice is in that test's allow dict with the reason -- never a skip. An entry that is no longer needed fails too, so it gets removed.
"""
import json
import re
from pathlib import Path

import pytest

import notices
import npc_voices_ui
import voice_engine as ve
import voice_inworld
import voice_service
import voice_ui
import voice_which

ROOT = Path(__file__).resolve().parent.parent
GUIDE = "docs/ADDING-A-VOICE-MODEL.md"
VOICES = {k: ve.VOICE_MODELS[k] for k in dict.keys(ve.VOICE_MODELS)}

RETIRED = {k: "no longer offered to a device that does not have it" for k, vm in VOICES.items() if vm.retired}


def _text(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def _check(place, ok, allow=None, voices=None):
    allow = allow or {}
    voices = list(VOICES if voices is None else voices)
    bad = [k for k in voices if k not in allow and not ok(k)]
    assert not bad, "\n".join(f"voice '{k}' is missing from {place} -- see {GUIDE}" for k in bad)
    stale = [k for k in allow if k not in voices or ok(k)]
    assert not stale, f"'{place}' allow-list entry {stale} is stale (the voice is gone, or the place now lists it): remove it from the allow-list"


def _rows(key):
    """The pop-up's rows of a voice that can be played (a head row, like Breeze's, only introduces its takes)."""
    return [r for r in voice_which.ROWS if r["model"] == key and not r.get("head")]


def _notice(key):
    label = VOICES[key].label
    return next((n for n in notices.NOTICES if n["name"] == label or n["name"].startswith(label + " ")), None)


# ---- the engine's row ------------------------------------------------------------------------------------------------------------------
def test_every_file_is_pinned_and_the_licence_is_named():
    def ok(k):
        vm = VOICES[k]
        files = vm.model_files() + vm.extra_files()
        pinned = all("/resolve/main/" not in f.url and re.fullmatch(r"[0-9a-f]{64}", f.sha256) and f.size > 0 for f in files)
        return bool(pinned and vm.license_version and vm.license_who and vm.license_url.startswith("https://") and (not vm.needs_words or vm.companion))
    _check("its VOICE_MODELS row in voice_engine.py (pinned files by commit, size and SHA-256; license_version, license_who, license_url; a companion when it needs_words)", ok)


def test_a_voice_that_keeps_clips_prepared_says_how_many():
    def slots(k):
        return [v for name, v in dict(VOICES[k].options).get("session_options", {}).items() if name.endswith("cache_slots")]
    keeping = [k for k in VOICES if slots(k)]
    _check("CLIP_PLACES in voice_service.py (the same number as its cache slots)", lambda k: voice_service.CLIP_PLACES.get(k) == slots(k)[0], voices=keeping)
    _check("PREPARE_MODELS in voice_service.py (each clip prepared in the background)", lambda k: k in voice_service.PREPARE_MODELS and voice_service.PREPARE_MODELS[k][1] == slots(k)[0],
           allow={"chatterbox": "left as it is on purpose (the comment above PREPARE_MODELS)"}, voices=keeping)


def test_the_languages_are_decided():
    _check("VOICE_LANGUAGES in voice_service.py (a line in a language it can't speak is refused)", lambda k: k in voice_service.VOICE_LANGUAGES,
           allow={"higgs": "works the language out from the text: never refused", "voxcpm2": "never refused for a language", "mossnano": "never refused for a language",
                  "fish": "says 83 languages, none clearly good: nothing is promised or blocked"})


def test_the_streaming_words_name_every_voice_that_streams():
    js = voice_ui.VOICE_JS
    keys = re.findall(r"'([a-z0-9-]+)'", re.search(r"const VC_STREAM_KEYS = \[([^\]]*)\]", js).group(1))
    _check("VC_STREAM_KEYS in voice_ui.py", lambda k: k in keys, voices=ve.STREAMING_VOICES)
    places = {"NOT_BREEZE in voice_inworld.py": voice_inworld.NOT_BREEZE,
              "VC_SW_NO_VOICE in voice_ui.py": re.search(r"const VC_SW_NO_VOICE = '(.*?)';", js).group(1),
              "vcStrWhy in voice_ui.py": re.search(r"return why === 'voice' \? (.*)", js).group(1)}
    for place, words in places.items():
        _check(place + " (the words naming the voices that stream)", lambda k: VOICES[k].label in words, voices=ve.STREAMING_VOICES)


# ---- the Voice tab and the Which voice? pop-up -----------------------------------------------------------------------------------------
def test_every_voice_says_whether_it_can_make_new_npc_voices():
    _check("its VOICE_MODELS row's `design` (how it invents a voice from a description, tried on the real engine first)", lambda k: bool(ve.design_way(VOICES[k])),
           allow={"higgs": "reads the description aloud", "mossnano": "no way to take a description, and not repeatable", "chatterbox": "no way to take a description"})
    makers = [k for k in VOICES if ve.design_way(VOICES[k])]
    card = re.search(r"cantDesign: (.*)", npc_voices_ui.JS).group(1)
    _check("the words naming the voices that can make new ones (CANT_DESIGN in voice_engine.py and cantDesign in npc_voices_ui.py)",
           lambda k: VOICES[k].label in ve.CANT_DESIGN and VOICES[k].label in card, voices=makers)


def test_the_voice_tabs_description_names_every_voice():
    line = re.search(r'<div class="vc-csub">Choose Higgs, [^<]*</div>', voice_ui.VOICE_JS).group(0)
    _check("the Voice tab's description in voice_ui.py (vc-csub, \"Choose ...\")", lambda k: VOICES[k].label in line, allow=RETIRED)


def test_the_pop_up_has_a_row_for_every_voice():
    def ok(k):
        rows = [r for r in voice_which.ROWS if r["model"] == k]
        return bool(rows and rows[0]["name"] and rows[0]["by"] and rows[0]["sound"] and rows[0]["langs"])
    _check("ROWS in voice_which.py (the Which voice? pop-up: name, by, how it sounds, languages)", ok)
    for k, vm in VOICES.items():
        takes = {r["take"] for r in voice_which.ROWS if r["model"] == k and r["take"]}
        assert takes == {t.key for t in vm.takes}, f"voice '{k}': ROWS in voice_which.py needs one row per take -- see {GUIDE}"


def test_every_voice_has_its_attribution_and_licence_entries():
    _check("ATTRIBUTION in voice_which.py", lambda k: bool(voice_which.ATTRIBUTION.get(k)))
    _check("LICENCE_NAMES in voice_which.py", lambda k: bool(voice_which.LICENCE_NAMES.get(k)))
    listed = {l["model"]: l for l in voice_which.table()["licences"]}
    _check("the licences list in voice_which.table() (its tuple of voice keys), with a link", lambda k: k in listed and listed[k]["url"].startswith("https://"))


def test_the_pop_ups_foot_line_names_every_non_commercial_voice():
    restricted = [k for k, vm in VOICES.items() if "non-commercial" in vm.license_note]
    _check("WORDS['foot'] in voice_which.py (free for personal, non-commercial use only)", lambda k: VOICES[k].label in voice_which.WORDS["foot"], voices=restricted)


def test_every_pop_up_row_has_its_samples_and_measurements():
    data = json.loads(_text("voice-samples/samples.json"))
    files = {f["file"]: f for f in data["files"]}

    def sampled(k):
        names = [f"audio/{r['prefix']}__{who}__{line}.ogg" for r in _rows(k) for who in ("man", "woman") for line in ("short", "long")]
        return bool(names) and all((ROOT / "voice-samples" / n).is_file() and "makeSeconds" in files.get(n, {}) for n in names)
    _check("voice-samples/ (a man and a woman, short and long, listed with makeSeconds in samples.json)", sampled)
    _check("the measurements in voice-samples/samples.json", lambda k: all(r["measure"] in data["measurements"] for r in _rows(k)))


def test_the_note_that_ships_with_the_clips_credits_every_voice():
    note = _text("voice-samples/SAMPLES-LICENSE.md")
    _check("voice-samples/SAMPLES-LICENSE.md (a row with the voice's ATTRIBUTION line)", lambda k: voice_which.ATTRIBUTION.get(k, "\0") in note)


# ---- credits, Help, README, the listening page -----------------------------------------------------------------------------------------
def test_every_voice_is_in_the_notices():
    def ok(k):
        n = _notice(k)
        return bool(n) and voice_which.ATTRIBUTION.get(k, "\0") in n["text"] + " " + n["notice"] and f"## {n['name']}" in _text("THIRD-PARTY-NOTICES.md")
    _check("notices.py and THIRD-PARTY-NOTICES.md (an entry carrying the voice's credit line)", ok)


def test_readme_credits_every_voice():
    credits = _text("README.md").split("## 🤝 Credits", 1)[1]
    _check("README.md's Credits section", lambda k: VOICES[k].label in credits)


def test_readme_lists_every_voice():
    line = next(l for l in _text("README.md").splitlines() if l.startswith("* **Voices on your own hardware:**"))
    _check('README.md\'s "Voices on your own hardware" line', lambda k: VOICES[k].label in line)


def test_help_lists_every_voice():
    section = _text("docs/help/help-content.md").split("### Which voice?", 1)[1].split("\n---", 1)[0].split("\n### ", 1)[0]
    _check('the "Which voice?" page in docs/help/help-content.md', lambda k: VOICES[k].label in section)


def test_the_listening_page_manifest_has_every_voice():
    manifest = ROOT / "docs" / "experiments" / "data" / "listening-page" / "manifest.json"
    if not manifest.is_file():                                                  # (the public source does not carry the experiments)
        return
    keys = {v.get("engineKey") for v in json.loads(manifest.read_text(encoding="utf-8"))["voices"]}
    _check("docs/experiments/data/listening-page/manifest.json (and make_manifest.py)", lambda k: k in keys, allow=RETIRED)
