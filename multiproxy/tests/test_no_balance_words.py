"""No page says a model bills the player's balance (director, 2026-11-29: "let's remove the 'billed from your balance'").

Every text the program can put on a page comes from a string in one of its Python files (the page scripts are strings too), from the Help file or from a shipped data
file. So those are what is read here, comments and docstrings aside, plus the dashboard as served and the answers that build the model lists."""
import ast
import io
import re
import tokenize
from pathlib import Path

import nano_subscription
import task_choices

ROOT = Path(__file__).resolve().parent.parent
GONE = re.compile(r"billed\s+(from|to)\b|(from|uses?|spends?)\s+(your|the)\s+(paid\s+)?balance|spend your balance|these count against your account", re.I)


def page_strings(path: Path):
    """(line, text) for every string in a Python file, docstrings and the comment lines inside page scripts left out."""
    source = path.read_text(encoding="utf-8")
    docs = set()
    for n in ast.walk(ast.parse(source)):
        if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.body and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant):
            docs.add(n.body[0].value.lineno)
    kinds = {tokenize.STRING, getattr(tokenize, "FSTRING_MIDDLE", tokenize.STRING)}
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type in kinds and token.start[0] not in docs:
            for k, line in enumerate(token.string.split("\n")):
                if not line.strip().startswith(("//", "/*")):
                    yield token.start[0] + k, line


def test_the_words_are_in_no_string_the_program_can_show():
    files = [p for p in ROOT.glob("*.py")] + [ROOT / "courier" / p.name for p in (ROOT / "courier").glob("*.py")]
    assert len(files) > 100
    hits = [f"{p.name}:{line}: {text.strip()[:120]}" for p in files if p.is_file() for line, text in page_strings(p) if GONE.search(text)]
    assert hits == []


def test_the_words_are_in_no_help_page_or_shipped_data_file():
    files = [ROOT / "docs" / "help" / "help-content.md", ROOT / "README.md", ROOT / "settings_presets.json", ROOT / "config.example.json"]
    assert [p.name for p in files if GONE.search(p.read_text(encoding="utf-8"))] == []


def test_the_served_dashboard_does_not_hold_them(test_client):
    page = test_client.get("/")
    assert page.status_code == 200 and not GONE.search(page.text)
    assert "mark-dot paid" not in page.text and ".mark-dot.paid" not in page.text, "the dot that stood for the words is gone with them"


def test_what_builds_the_model_lists_sends_no_such_words():
    assert task_choices.PAYMENT_WORDS == {"subscription": "Included in your subscription", "balance": "", "unknown": "Cost unknown", "free": "Free"}
    old = [["nano/gpt-4o-mini", "GPT-4o mini", "Fast, cheap baseline"]]
    rows = nano_subscription.picker_rows("nano/", ["x/y"], old) + nano_subscription.mark_rows("nano/", ["x/y"], [["nano/x/y", "Y", ""], ["nano/z", "Z", ""]])
    assert [r[2] for r in rows] == [nano_subscription.INCLUDED_NOTE, "", nano_subscription.INCLUDED_NOTE, ""]
