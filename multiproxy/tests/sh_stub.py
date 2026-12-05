"""For the tests that run one tab's script in Node without the whole page: the Start here helpers (start_here_ui.py) stubbed to do nothing,
so a tab's own text can be checked as it was. The real helpers are tested in test_start_here_hide.py. The guides row stub draws only the setup wizard button
(the one thing Settings passes in), so a test can see whether Settings asked for it."""
SH_STUB = ("const SH_HIDDEN = []; function shBox(name, html) { return html; } "
           "function shGuidesRow(wizard) { return wizard ? '<button id=\"stWizard\" onclick=\"stRunGetStarted()\">Run the first-time setup wizard</button>' : ''; }\n")
