"""Three small fixes from a tester's log (2026-11-19): the Windows user name left out of the log, LM Studio's blocked port in one plain sentence, and no Restart for a
decision model that is not installed."""
import logging

import pytest

import courier_adapters as ca
import decision_ui
import gpu_choice_ui


# ---- 1. the user name in the log ----------------------------------------------------------------------------------------------
class TestUserNameInTheLog:
    def test_a_profile_path_loses_its_user_name(self, proxy_module):
        r = proxy_module._redact_text
        assert r(r"File C:\Users\Alice Doe\AppData\Local\Programs\Python\x.py, line 3") == r"File %USERPROFILE%\AppData\Local\Programs\Python\x.py, line 3"
        assert r("C:/Users/alice/AppData/x") == "%USERPROFILE%/AppData/x"
        assert r("c:\\\\Users\\\\alice\\\\x") == "%USERPROFILE%\\\\x"                    # the doubled backslashes of a path inside JSON
        assert r("opened /home/jane/.config/x and /Users/jane/y") == "opened %USERPROFILE%/.config/x and %USERPROFILE%/y"

    def test_other_paths_and_text_are_untouched(self, proxy_module):
        for text in (r"C:\Program Files\LM Studio\lms.exe", r"D:\Games\x.py", "/usr/lib/python3/x.py", "the Users group", "see /homework/x"):
            assert proxy_module._redact_text(text) == text

    def test_a_traceback_in_the_log_file_carries_no_user_name(self, proxy_module):
        fmt = proxy_module._RedactingFormatter("%(message)s")
        try:
            raise RuntimeError(r"boom in C:\Users\alice\AppData\x.py")
        except RuntimeError:
            import sys
            rec = logging.LogRecord("t", logging.ERROR, __file__, 1, "failed", None, sys.exc_info())
        out = fmt.format(rec)
        assert "jane" not in out and "%USERPROFILE%" in out and "RuntimeError" in out

    def test_a_key_is_still_masked(self, proxy_module):
        assert "sk-abcdefghijklmnop" not in proxy_module._redact_text(r"C:\Users\alice\x sk-abcdefghijklmnop")


# ---- 2. LM Studio's blocked port ----------------------------------------------------------------------------------------------
class TestLmStudioPort:
    SAY = "Port blocked by Windows · Windows won't let LM Studio use port `1234`. Pick another port in LM Studio, then press **Start**."

    def test_the_raw_answer_becomes_one_sentence_with_the_port(self):
        assert ca.lmstudio_port_words("Error: listen EACCES: permission denied 127.0.0.1:1234", "http://localhost:1234") == self.SAY
        assert "port `5001`." in ca.lmstudio_port_words("Error: listen EADDRINUSE: address already in use 127.0.0.1:5001", "http://localhost:1234")
        assert "port `4321`." in ca.lmstudio_port_words("listen EACCES: permission denied", "http://localhost:4321")

    def test_any_other_answer_is_left_alone(self):
        assert ca.lmstudio_port_words("LM Studio's local server failed to start.", "http://localhost:1234") == ""

    @pytest.mark.asyncio
    async def test_start_says_it_in_plain_words(self, monkeypatch):
        a = ca.LmStudioAdapter.__new__(ca.LmStudioAdapter)
        a.base, a.error = "http://localhost:1234", ""

        async def down(): return False

        async def lms(args, timeout=60): raise ca.AdapterError(502, "Error: listen EACCES: permission denied 127.0.0.1:1234")
        monkeypatch.setattr(a, "_server_up", down)
        monkeypatch.setattr(a, "_app_open", lambda: None)
        monkeypatch.setattr(a, "_lms", lms)
        with pytest.raises(ca.AdapterError) as e:
            await a.start()
        assert e.value.message == self.SAY and a.error == self.SAY


# ---- 3. Restart on a model that is not installed ------------------------------------------------------------------------------
class TestRestartNeedsAnInstalledModel:
    def test_the_restart_now_button_is_drawn_only_for_an_installed_model(self):
        js = decision_ui.DECISION_JS
        assert js.count("dcRestart && s.installed ?") == 1 and "dcRestart ? '" not in js          # (one place left: the Local decision model card went, 2026-12-03)

    def test_the_settings_restart_always_names_its_device(self):
        assert "stPost('/config/decisions/restart', { pc: pc.id })" in gpu_choice_ui.JS

    def test_the_server_offers_no_restart_for_a_model_that_is_not_installed(self, proxy_module, test_client, monkeypatch):
        h = proxy_module.decision_handles
        async def no_restart():          # (a model change on a running engine restarts it by itself since #617: never a real engine here)
            return None
        monkeypatch.setattr(h.engine, "restart", no_restart)
        monkeypatch.setattr(h.engine, "state", "ready")
        monkeypatch.setattr(h.engine, "installed", lambda key=None: False)
        r = test_client.post("/config/decisions/settings", json={"model": "kev-4b" if h.settings()["model"] != "kev-4b" else next(k for k in __import__("decision_engine").MODELS if k != "kev-4b")})
        assert r.status_code == 200 and r.json()["restartNeeded"] is False and r.json()["restarting"] is False
        monkeypatch.setattr(h.engine, "installed", lambda key=None: True)
        other = "kev-4b" if h.settings()["model"] != "kev-4b" else next(k for k in __import__("decision_engine").MODELS if k != "kev-4b")
        r = test_client.post("/config/decisions/settings", json={"model": other})
        assert r.status_code == 200 and r.json()["restarting"] is True and r.json()["restartNeeded"] is False          # installed: it restarts for the player (#617)
