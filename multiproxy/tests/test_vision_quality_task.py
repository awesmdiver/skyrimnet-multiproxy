"""SkyrimNet's new Vision - Quality task (2026-12-04): known like Vision in Quick Switch, Routing, the welcome's reading of SkyrimNet's setup and the saved MultiProxy.yaml preset.
SkyrimNet sends it as the `vision_quality` variant (model `multiproxy/vision_quality` in a setup made before 2026-12-03's names), with pictures, like Vision.
A stand-in SkyrimNet folder in the test's own temp folder; nothing real is read or written."""
import os

import yaml

import job_names
import quick_stats
import routing
import skyrimnet_import as si
import task_choices
from tests.test_skyrimnet_import import W, build, load

VQ_BLOCK = """    vision_quality:
      model_name: claude-haiku-5-5
      default_params:
        temperature: 0.3
      model_params:
        - provider_id: custom
"""


def w_with_vision_quality(tmp_path):
    w = W(tmp_path)
    f = os.path.join(w.net, "config", "OpenRouter.yaml")
    text = open(f, encoding="utf-8").read()
    assert text.count("    mod_new_task:\n") == 1
    open(f, "w", encoding="utf-8").write(text.replace("    mod_new_task:\n", VQ_BLOCK + "    mod_new_task:\n"))
    return w


def test_its_name_and_description_are_skyrimnets_own():
    assert job_names.BUILTIN["vision_quality"][0] == "Vision - Quality"
    assert routing.label("vision_quality") == "Vision - Quality"
    assert "vision_quality" in routing.JOB_ORDER and routing.JOB_ORDER.index("vision_quality") == routing.JOB_ORDER.index("vision") + 1


def test_quick_switch_lists_it_with_its_own_name():
    rows = task_choices.task_names({"vision": {}, "vision_quality": {}}, {}, {})
    assert {"key": "vision_quality", "label": "Vision - Quality", "name": "multiproxy/vision-quality"} in rows
    assert [r["key"] for r in rows] == ["vision", "vision_quality"], "right after Vision"
    for asked in ("multiproxy/vision-quality", "multiproxy/vision_quality", "MultiProxy/Vision_Quality"):
        assert routing.job_from_name(asked) == "vision_quality", asked


def test_routing_takes_it_as_a_picture_task_like_vision_and_voice_goes_before_it():
    assert "vision_quality" in routing.IMAGE_JOBS
    table = {"dialogue": {"max_tokens": 4000, "temperature": 0.8}, "vision": {"max_tokens": 4000, "temperature": 0.7},
             "vision_quality": {"max_tokens": 4000, "temperature": 0.3}}
    f = routing.make_features(stream=False, images=1, questions=False, messages=2, max_tokens=4000, temperature=0.3)
    assert routing.recognise(f, table).keys == ("vision_quality",)
    f = routing.make_features(stream=False, images=1, questions=False, messages=2, max_tokens=4000, temperature=0.7)
    assert routing.recognise(f, table).keys == ("vision",)
    assert not routing.is_talking(["vision_quality"]), "background, as Vision is"
    p = list(routing.DEFAULT_PRIORITY)
    assert p.index("vision_quality") == p.index("vision") + 1
    assert quick_stats.kind_of("vision_quality") == "Vision", "the Overview and Speeds count it with Vision"


def test_the_welcome_reads_it_and_the_saved_preset_switches_it(tmp_path):
    w = w_with_vision_quality(tmp_path)
    keys = [t["key"] for t in w.setup().tasks]
    assert "vision_quality" in keys
    r = build(w)
    main = yaml.safe_load(load(r["folder"], "MultiProxy.yaml"))["variants"]
    before = yaml.safe_load(load(r["folder"], "Before MultiProxy.yaml"))["variants"]
    assert before["vision_quality"]["model_name"] == "claude-haiku-5-5"
    assert main["vision_quality"]["model_name"] == "multiproxy/vision-quality" and [p["provider_id"] for p in main["vision_quality"]["model_params"]] == ["custom"]
    assert main["vision_quality"]["default_params"] == before["vision_quality"]["default_params"], "only the model and provider change"
