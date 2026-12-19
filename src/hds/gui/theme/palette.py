# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The token-to-palette table and the `QPalette` built from it.

The application style sheet holds no colour: it names palette roles (`palette(base)`,
`palette(highlight)` ...). A switch between light and dark therefore only sets another palette
and repolishes the widgets; the style sheet is not parsed again. Every token a rule needs has a
role of its own (`ROLES`); Fusion's own drawing is covered by the style sheet, so the borrowed
meaning of a role (`light` is the secondary text colour) never shows.
"""

from __future__ import annotations

from typing import Final

from PySide6.QtGui import QColor, QPalette

R = QPalette.ColorRole
# token -> (role name as the style sheet spells it, the QPalette role)
ROLES: Final[dict[str, tuple[str, QPalette.ColorRole]]] = {
    "bg.canvas": ("window", R.Window),
    "bg.surface": ("base", R.Base),
    "bg.raised": ("button", R.Button),
    "bg.hover": ("alternate-base", R.AlternateBase),
    "bg.selected": ("midlight", R.Midlight),
    "border.subtle": ("mid", R.Mid),
    "border.strong": ("dark", R.Dark),
    "border.control": ("shadow", R.Shadow),
    "text.primary": ("window-text", R.WindowText),
    "text.secondary": ("light", R.Light),
    "text.muted": ("placeholder-text", R.PlaceholderText),
    "accent": ("highlight", R.Highlight),
    "accent.hover": ("accent", R.Accent),
    "accent.text": ("highlighted-text", R.HighlightedText),
    "focus": ("link-visited", R.LinkVisited),
    "status.critical": ("bright-text", R.BrightText),
    "status.standby": ("link", R.Link),
}
# roles that repeat a token for the parts of Qt that read them: plain text, and the tooltip pair,
# which must stay readable for anything that paints a tooltip or a "What's this" from the
# palette (A11Y-17: the caution and serious colours were parked there, 1.0:1). The other status
# colours have no role: painters ask the theme (`theme.color("status.caution")`).
_ALSO: Final[dict[str, tuple[QPalette.ColorRole, ...]]] = {
    "text.primary": (R.Text, R.ButtonText, R.ToolTipText),
    "bg.raised": (R.ToolTipBase,),
}


def role(token: str) -> str:
    """The style sheet's spelling of a token's colour: `palette(base)`."""
    return f"palette({ROLES[token][0]})"


def build_palette(t: dict[str, str]) -> QPalette:
    """A `QPalette` from the tokens, so every widget (also the native file dialogs and the
    custom-painted canvas) uses the theme's colours."""
    pal = QPalette()
    for token, (_, qt_role) in ROLES.items():
        pal.setColor(qt_role, QColor(t[token]))
        for extra in _ALSO.get(token, ()):
            pal.setColor(extra, QColor(t[token]))
    for qt_role in (R.WindowText, R.Text, R.ButtonText):
        pal.setColor(QPalette.ColorGroup.Disabled, qt_role, QColor(t["text.muted"]))
    return pal
