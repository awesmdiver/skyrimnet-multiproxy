"""Hover on a quiet control: an accent outline, never an accent fill (director, 2026-12-07: "super hard on the eyes").

The fill belongs to the primary button, the plain `button` with no background of its own. The page's rule for it is `:where(button):hover` (multiproxy.py), which weighs no more than one
class, so ANY button that sets its own background (a class, or a place such as `.x button`) keeps that background on hover without having to say so again. Do not make that rule heavier.

This is the stylesheet's LAST block: the outline for the quiet controls that have no hover look of their own. A new quiet button joins one of the two lists. tests/test_hover_quiet.py."""

CSS = r"""
  /* quiet controls with a border: the border turns accent */
  .rp-btn:hover, button.sk-tag:hover, .wc-sbtn:hover, .key-ico:enabled:hover { border-color:var(--accent) }
  /* quiet controls with no border (icons, switches, link-like buttons): a thin accent line around them, which moves nothing */
  .bm-textact:enabled:hover, .qs-chev:enabled:hover, .op-sw:enabled:hover, .nm-link:enabled:hover, .he-fold:enabled:hover, .rc-x:enabled:hover { outline:1px solid var(--accent); outline-offset:1px }
"""
