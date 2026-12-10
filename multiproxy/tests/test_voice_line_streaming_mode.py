"""The speaking device's row names how SkyrimNet talks to MultiProxy (director 2026-12-03): under "Breeze · Most natural", "Switching to Streaming…" while the voice restarts for
that choice, then "Streaming" (or "Standard"). A failed switch shows the old mode again, the card's failure line as before.

Page script under Node, with the same overviews as the take-name tests.
"""
from tests.test_voice_steps import needs_node, plain, run
from tests.test_voice_take_name import FIT_MSI, msi, name_line
from tests.test_voice_takes import FIT_OFF, breeze_card


def card(choice="standard", state="standard", error=""):
    return {"visible": True, "choice": choice, "state": state, "available": True, "why": "", "voice": "breeze", "applied": choice == "streaming",
            "words": [], "error": error}


def here(**kw):
    ov = breeze_card(chosen="most", on_disk=("most",))
    ov["streaming"] = card(**kw)
    return run(ov, FIT_OFF + "vcRender()")["html"]


def on_msi(**kw):
    ov = msi("most")
    ov["streaming"] = card(**kw)
    return run(ov, FIT_MSI + "vcRender()")["html"]


@needs_node
class TestTheModeOnTheEngineLine:
    def test_switching_to_streaming_and_to_standard(self):
        for choice, word in (("streaming", "Streaming"), ("standard", "Standard")):
            h = on_msi(choice=choice, state="switching")
            assert '<span class="vc-dvmode">Switching to ' + word + '…</span>' in name_line(h)
            assert '<span class="op-dot warn"></span>Switching…' in h                         # amber while it switches
            assert "Restarting the voice service" not in h                                   # said once, on the row

    def test_this_pc_says_it_too(self):
        assert '<span class="vc-dvmode">Switching to Streaming…</span>' in name_line(here(choice="streaming", state="switching"))

    def test_done_names_the_voice_then_the_mode(self):
        for h, mode in ((on_msi(choice="streaming", state="ready"), "Streaming"), (on_msi(choice="standard", state="standard"), "Standard"), (here(choice="streaming", state="ready"), "Streaming")):
            assert "Breeze · Most natural<" in name_line(h) and '<span class="vc-dvmode">' + mode + "</span>" in name_line(h)

    def test_a_failed_switch_shows_the_old_mode_and_the_failure_line(self):
        h = here(choice="standard", state="standard", error="boom.")                         # the server put Standard back
        assert '<span class="vc-dvmode">Standard</span>' in name_line(h) and "Switching" not in h
        assert "Voice couldn't restart" in plain(h) and "Couldn't restart: boom. Your previous choice is still in use." in plain(h)

    def test_no_mode_when_streaming_cannot_be_chosen(self):
        ov = breeze_card(chosen="most", on_disk=("most",))
        ov["streaming"] = {**card(), "available": False, "why": "old"}
        n = name_line(run(ov, FIT_OFF + "vcRender()")["html"])
        assert "vc-dvmode" not in n and "Breeze · Most natural<" in n
