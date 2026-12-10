"""Hover never fills a quiet control with the accent (hover_ui.py). These read the stylesheet of the page as it is served.

The rule that makes it hold for a NEW button: the page's filled hover weighs no more than one class and comes before every other block, so a button with its own background keeps it.
Any other rule that paints the accent behind a button on hover has to be named here."""
import re

import pytest

# Rules that fill on purpose: the page's own (primary), Quick Test's send button, the Providers "Use" button, and chosen segments that are already solid before the pointer arrives.
FILLS_ON_PURPOSE = {
    ":where(button):hover",
    ".qt-composer button:hover",
    "button.pg-use:hover",
    '.qt-seg button[aria-pressed="true"]:hover',
    ".qt-edit button.qt-pre.on.qt-s1:hover",
    ".qt-edit button.qt-tk.on.qt-s1:hover",
    '.fm-seg > button[aria-pressed="true"]:hover',
}
SOLID_ACCENT = re.compile(r"background(?:-color)?\s*:\s*var\(--accent(?:-hover)?\)")


@pytest.fixture
def css(proxy_module, test_client):
    page = test_client.get("/").text
    return re.sub(r"/\*.*?\*/", "", page[page.index("<style>") + len("<style>"):page.index("</style></head>")], flags=re.S)


def rules(css):
    for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        for one in selectors.split(","):
            yield one.strip(), body


def test_the_pages_filled_hover_is_as_light_as_one_class(css):
    found = [(s, b) for s, b in rules(css) if s in ("button:hover", ":where(button):hover")]
    assert [s for s, _ in found] == [":where(button):hover"], "a plain `button:hover` outweighs a button's own class and fills it"
    assert "var(--accent-hover)" in found[0][1]
    order = [s for s, _ in rules(css)]
    first_class_button = next(i for i, s in enumerate(order) if re.search(r"(^|\s)(button)?\.[a-z][\w-]*", s) and "button" in s)
    assert order.index(":where(button):hover") < first_class_button, "a rule written above it would lose to it"


def test_nothing_else_fills_with_the_accent_on_hover(css):
    filling = {s for s, body in rules(css) if ":hover" in s and SOLID_ACCENT.search(body) and re.search(r"button|btn|seg", s)}
    assert filling - FILLS_ON_PURPOSE == set(), "a quiet control shows an accent outline on hover, not a fill (see hover_ui.py)"


def test_quiet_buttons_get_an_accent_outline(css):
    ghost = [b for s, b in rules(css) if s == "button.ghost:hover"]
    assert ghost and "border-color:var(--accent)" in ghost[0]
    hovered = {s for s, body in rules(css) if ":hover" in s and ("border-color:var(--accent)" in body or "outline:1px solid var(--accent)" in body)}
    for cls in ("rp-btn", "sk-tag", "wc-sbtn", "key-ico", "bm-textact", "qs-chev", "op-sw", "nm-link", "he-fold", "rc-x"):
        assert any(re.search(r"\." + cls + r"(?![\w-])", s) for s in hovered), cls
