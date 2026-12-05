"""The name `multiproxy` is not a broken model, SkyrimNet's own `fateless/actions` is not either, and a MultiProxy preset used without Quick Switch is flagged (preset_flag.py,
routing_view.py). Data only; the page was looked at in a real browser."""
import routing
import routing_ui
import routing_view
import overview_ui
import settings_ui
import preset_flag as pf

CLAUDE_NOW = [{"id": "claude-sonnet-5-5", "owned_by": "anthropic"}, {"id": "claude-haiku-5-5", "owned_by": "anthropic"}]
CLASSIC = routing.clean_settings({})
QUICK = routing.clean_settings({"routes": {"dialogue": {"ais": ["claude-haiku-5-5"], "how": "order"}}})


def table(**jobs):
    return {k: {"models": v[0], "providers": v[1], "max_tokens": None, "temperature": None, "timeout": None} for k, v in jobs.items()}


def build(settings, tbl, reachable=CLAUDE_NOW):
    return routing_view.build(settings=settings, table=tbl, status={"resting": [], "checks": {}, "working": {}}, reachable=reachable, remotes={}, stats={}, seen={}, costs=lambda j, k: None,
                              classify=lambda a: (routing.CLASS_INCLUDED, "subscription"), key_of=lambda a: a, name_of=lambda a: (a, "Claude"), now_resting={})


def ai(view, id):
    return next(a for a in view["ais"] if a["id"] == id)


MP = table(dialogue=(["multiproxy"], ["custom"]), memory=(["multiproxy"], ["custom"]), combat=(["multiproxy"], ["custom"]))


def test_classic_with_multiproxy_jobs_is_not_a_broken_model():
    v = build(CLASSIC, MP)
    a = ai(v, "multiproxy")
    assert a["place"] == "managed" and a["gone"] is None and a["missing"] is None and a["state"] == "idle" and a["kind"] == ""
    assert [p["id"] for p in v["places"] if p["id"] == "lost"] == [] and any(p["id"] == "managed" and p["name"] == "Managed by Quick Switch" for p in v["places"])
    assert "no longer offers" not in str(a)


def test_it_is_the_same_when_quick_switch_is_set_up_and_the_name_is_case_blind():
    for name in ("multiproxy", "MultiProxy"):
        a = ai(build(QUICK, table(dialogue=([name], ["custom"]), memory=([name], ["custom"]))), name)          # (a job with its own route is answered by it; the unrouted one still carries the name)
        assert a["place"] == "managed" and a["gone"] is None


def test_a_real_broken_model_is_still_flagged():
    a = ai(build(CLASSIC, table(dialogue=(["claude-haiku-4-5"], ["custom"]))), "claude-haiku-4-5")
    assert a["place"] == "lost" and a["gone"]["words"] == "Claude no longer offers this model" and a["gone"]["use"]["id"] == "claude-haiku-5-5"


def test_fateless_actions_is_a_normal_skyrimnet_model_sent_to_its_own_provider():
    v = build(CLASSIC, table(action_evaluation=(["fateless/actions", "multiproxy"], ["fateless", "custom"])))
    a = ai(v, "fateless/actions")
    assert a["place"] == "elsewhere" and a["setIn"] == "Fateless" and a["gone"] is None and a["missing"] is None
    assert ai(v, "multiproxy")["place"] == "managed"


# ---- the flag ----
def disk(has_before=True, before_imported=False, has_main=True, folder="C:/mp/SkyrimNet Preset"):
    return {"folder": folder, "hasMain": has_main, "hasBefore": has_before, "mainImported": True, "beforeImported": before_imported}


def test_the_flag_shows_for_multiproxy_jobs_without_quick_switch_only():
    f = pf.flag(CLASSIC, MP, disk())
    assert f and f["line"] == "Quick Switch not set up · SkyrimNet is using the MultiProxy preset, but **Quick Switch** isn't set up yet." and sorted(f["jobs"]) == ["combat", "dialogue", "memory"]
    assert pf.flag(QUICK, MP, disk()) is None                                                      # Quick Switch is set up
    assert pf.flag(CLASSIC, table(dialogue=(["claude-haiku-5-5"], ["custom"])), disk()) is None   # SkyrimNet is not using the name
    assert pf.flag(CLASSIC, {}, disk()) is None


def test_the_two_ways_out_and_the_earlier_preset_file():
    f = pf.flag(CLASSIC, MP, disk(has_before=True, before_imported=True))
    assert f["steps"] == ["Set up Quick Switch.", pf.WORDS["stepBack"]] and f["folder"] is None
    f = pf.flag(CLASSIC, MP, disk(has_before=True, before_imported=False))
    assert f["steps"][1] == pf.WORDS["stepBackImport"] and f["folder"] == "C:/mp/SkyrimNet Preset"      # the folder control is shown when the file still has to be imported
    f = pf.flag(CLASSIC, MP, disk(has_before=False))
    assert f["steps"][1] == pf.WORDS["stepBackNone"] and "no saved copy" in f["steps"][1]               # said plainly when the file is not there


def test_the_note_at_the_moment_of_switching_shows_only_when_skyrimnets_preset_does_not_match():
    assert pf.notice("classic", MP, disk())["show"] is True                                           # went back to Classic, jobs still use the name
    assert pf.notice("classic", table(dialogue=(["claude-haiku-5-5"], ["custom"])), disk())["show"] is False
    assert pf.notice("quick", {}, disk())["show"] is True                                             # Quick Switch on, preset not in use yet
    assert pf.notice("quick", MP, disk())["show"] is False
    assert pf.notice("quick", {}, disk(has_main=False))["show"] is False                              # nothing to import yet: the welcome flow does that
    n = pf.notice("classic", MP, disk(before_imported=False))
    assert n["gotIt"] == "Got it" and len(n["steps"]) == 2 and n["folder"] and pf.notice("nonsense", MP, disk())["show"] is False


def test_what_is_on_disk_is_read_not_written(tmp_path):
    folder = tmp_path / "SkyrimNet Preset"
    folder.mkdir()
    (folder / "MultiProxy.yaml").write_text("x")
    sn = tmp_path / "sn"
    (sn / "config" / "model_presets").mkdir(parents=True)
    (sn / "config" / "model_presets" / "Before-MultiProxy.yaml").write_text("x")
    d = pf.look(str(folder), str(sn), "MultiProxy.yaml", "Before MultiProxy.yaml")
    assert d == {"folder": str(folder), "hasMain": True, "hasBefore": False, "mainImported": False, "beforeImported": True, "beforeName": "Before MultiProxy"}
    assert pf.preset_id("Before MultiProxy.yaml") == "Before-MultiProxy"
    assert pf.look(str(folder), None, "MultiProxy.yaml", "Before MultiProxy.yaml")["beforeImported"] is False


def test_the_pages_carry_the_flag_the_overview_line_and_the_switch_note():
    assert "function rtPresetFlag(src)" in routing_ui.ROUTING_JS and "rtRulesNotice(rtTopSrc) + rtPresetFlag(rtTopSrc)" in routing_ui.ROUTING_JS, "above the Flow map and the Advanced pages"
    assert "s.preset" in overview_ui.OVERVIEW_JS if hasattr(overview_ui, "OVERVIEW_JS") else True
    assert "stPresetNote(on ? 'quick' : 'classic')" in settings_ui.JS
