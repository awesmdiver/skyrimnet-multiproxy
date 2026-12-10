"""The Courier log's lines for the voice, the decision model and speech to text (courier_events.py). Fake things only: nothing real is started."""
import asyncio

import courier_events as ce


class Lines:
    def __init__(self):
        self.out = []

    def info(self, m):
        self.out.append(("info", m))

    def warning(self, m):
        self.out.append(("warning", m))

    @property
    def text(self):
        return [m for _, m in self.out]


class Clock:
    t = 1000.0

    def __call__(self):
        return self.t


def make():
    log, clock, state = Lines(), Clock(), {"s": "stopped", "d": "", "x": None}
    ev = ce.CourierEvents(log, {"voice": lambda: {"label": "The voice (Higgs)", "state": state["s"], "detail": state["d"], "exit": state["x"]}}, clock)
    ev.poll()          # the first pass only remembers
    return ev, log, clock, state


def step(ev, state, s, d="", x=None):
    state.update(s=s, d=d, x=x)
    ev.poll()


def test_first_pass_writes_nothing_and_no_change_writes_nothing():
    ev, log, clock, state = make()
    ev.poll()
    ev.poll()
    assert log.text == []


def test_start_ready_stop_each_write_exactly_one_line_and_say_who_asked():
    ev, log, clock, state = make()
    ev.asked("voice", "start", "autostart")
    step(ev, state, "starting")
    clock.t += 12
    step(ev, state, "getting_ready")          # still starting: no line
    step(ev, state, "ready")
    ev.asked("voice", "stop")
    step(ev, state, "stopped")
    assert log.text == ["The voice (Higgs) is starting (started by itself when the device came online).",
                        "The voice (Higgs) is ready (took 12 s).",
                        "The voice (Higgs) stopped (asked by the main device)."]


def test_stop_nobody_asked_for_and_a_restart():
    ev, log, clock, state = make()
    step(ev, state, "ready")
    step(ev, state, "stopped")
    ev.asked("voice", "restart")
    step(ev, state, "starting")
    assert any("stopped without being asked to" in t for t in log.text)
    assert "restart asked by the main device" in log.text[-1]


def test_failed_to_start_and_crash_with_reason_and_exit_code_and_a_repeat_is_written_once():
    ev, log, clock, state = make()
    step(ev, state, "starting")
    step(ev, state, "died", "Out of memory · Close other programs.", 3)
    assert log.out[-1] == ("warning", "The voice (Higgs) failed to start, exit code 3: Out of memory · Close other programs..")
    for _ in range(3):          # tried again by itself, failing the same way
        step(ev, state, "starting")
        step(ev, state, "died", "Out of memory · Close other programs.", 3)
    assert len([m for m in log.text if "failed to start" in m]) == 1
    assert len([m for m in log.text if "is starting" in m]) == 1
    step(ev, state, "ready")          # it worked: the next failure is news again
    step(ev, state, "died", "Out of memory · Close other programs.", 3)
    assert "stopped by itself (it crashed, exit code 3)" in log.text[-1]


def test_lines_never_carry_a_path_or_a_key():
    ev, log, clock, state = make()
    step(ev, state, "starting")
    step(ev, state, "error", "Couldn't start `Higgs` (C:\\Users\\Someone\\AppData\\voice\\engine.exe) /home/me/models/x.gguf sk-abcdef1234567890XYZ", None)
    line = log.text[-1]
    assert "Users" not in line and "/home/me" not in line and "sk-abcdef" not in line and "(a file)" in line
    assert len(ce.clean_reason("x" * 500)) <= 160


def test_the_main_device_can_say_why_nothing_started_and_it_is_written_once():
    ev, log, clock, state = make()
    assert ev.note("voice", "off_for_device") is True
    assert ev.note("voice", "off_for_device") is True
    assert log.text == ["The voice (Higgs) was not started by itself: starting by itself is switched off for this device."]
    assert ev.note("voice", "not a reason") is False and ev.note("nothing", "running") is False


def test_every_skipped_reason_writes_its_own_line():
    seen = set()
    for code in ce.SKIPPED:
        ev, log, _, _ = make()
        ev.note("voice", code)
        assert len(log.text) == 1
        seen.add(log.text[0])
    assert len(seen) == len(ce.SKIPPED)


def test_the_main_pcs_own_log_says_only_what_happened():
    log, state = Lines(), {"s": "stopped"}
    ev = ce.CourierEvents(log, {"voice": lambda: {"label": "The voice (Higgs)", "state": state["s"]}}, Clock(), own=True)
    ev.poll()
    state["s"] = "starting"
    ev.poll()
    state["s"] = "ready"
    ev.poll()
    state["s"] = "stopped"
    ev.poll()
    assert log.text[0] == "The voice (Higgs) is starting (on this PC)." and log.text[-1] == "The voice (Higgs) stopped."


def test_tell_skipped_writes_the_main_line_and_sends_the_same_reason_to_the_device():
    sent, log = [], Lines()

    class Client:
        async def events_note(self, thing, reason):
            sent.append((thing, reason))

    class Remote:
        label, client = "Laptop", Client()

    asyncio.run(ce.tell_skipped(log, Remote(), "voice", "no_licence", "the voice"))
    asyncio.run(ce.tell_skipped(log, Remote(), "voice", "made-up", "the voice"))
    assert sent == [("voice", "no_licence")]
    assert log.text == ["Not starting the voice on Laptop by itself: its licence has not been accepted on this device."]


def test_the_ask_header_is_only_sent_for_a_known_reason():
    import courier_client
    c = courier_client.CourierClient.__new__(courier_client.CourierClient)
    c.code, c.name = "x", "y"
    assert ce.ASKED_HEADER not in c._headers()

    async def go(why):
        return await ce.asked_as(why, _headers(c))

    async def _headers(c):
        return c._headers()
    assert asyncio.run(go("autostart"))[ce.ASKED_HEADER] == "autostart"
    assert ce.ASKED_HEADER not in asyncio.run(go("made up"))
