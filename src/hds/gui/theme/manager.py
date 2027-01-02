# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The theme manager: light or dark (following the system), the fonts and the units.

Every colour, font and gap of the Workbench comes from here: `theme.color(token)`,
`theme.font(role)` (caption, small, base, section, title, display; Inter, or JetBrains Mono with
`mono=True`), `theme.space(n)` (4, 8, 12, 16, 24 or 32 px). Widgets pick up the rules of the style
sheet with properties (`primary`, `ghost`, `mono`, `muted`, `heading`) instead of calling
`setStyleSheet` themselves.

The theme follows the colour scheme of the system, also while the program runs. A switch between
light and dark does not touch the style sheet (see palette.py): it sets the other palette and
repolishes the widgets; widgets that paint themselves listen to `changed`.
"""

from __future__ import annotations

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication
from PySide6.QtWidgets import QApplication, QWidget

from hds.gui.theme import fonts
from hds.gui.theme.palette import build_palette
from hds.gui.theme.qss import stylesheet
from hds.gui.theme.style import ThemeStyle
from hds.gui.theme.tokens import DARK, LIGHT, NUMBER_FEATURES, PX_PER_PT, SPACING, TYPE_SCALE

MODES = ("system", "light", "dark")  # "system" follows the colour scheme of the system
#: The text sizes of Edit > Preferences, as a share of the base size (1.0: 13 px at 100 %).
TEXT_SCALES = (1.0, 1.15, 1.3, 1.5, 1.75, 2.0)

_current: ThemeManager | None = None


def current_theme() -> ThemeManager:
    """The theme manager that was applied last (a light one before any), for widgets built
    without a reference to it. Connect to its `changed` signal to follow it."""
    global _current
    if _current is None:
        _current = ThemeManager()
    return _current


def apply_theme(app: QApplication, mode: str | None = None) -> ThemeManager:
    """Apply the theme to the application (`mode`: "system", "light" or "dark"; None keeps the
    current choice, "system" at first) and return the manager."""
    theme = current_theme()
    theme.apply(app, mode)
    return theme


def os_scheme() -> str:
    """The colour scheme the system asks for: "dark" or "light" (also when it says nothing, as
    the offscreen platform does)."""
    if QGuiApplication.instance() is None:
        return "light"
    hints = QGuiApplication.styleHints()
    return "dark" if hints.colorScheme() == Qt.ColorScheme.Dark else "light"


def tabular(font: QFont) -> QFont:
    """Turn on the tabular figures of `font` (in place; also returned). Only for numbers: in
    Inter they widen the hyphen and the 1 too, which would space out IDs such as IF-1."""
    for tag, value in NUMBER_FEATURES.items():
        font.setFeature(QFont.Tag(tag), value)
    return font


def mark(widget: QWidget, prop: str, value: object = True) -> None:
    """Set a style property (`primary`, `ghost`, `mono`, `muted`, `heading`) and repolish."""
    widget.setProperty(prop, value)
    widget.style().unpolish(widget)
    widget.style().polish(widget)


class ThemeManager(QObject):
    """Holds the current theme; widgets that paint themselves listen to `changed`.

    `mode` is the choice ("system", "light" or "dark"); `name` is what is shown ("light" or
    "dark")."""

    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.mode = "system"
        self.name = "light"
        self.text_scale = 1.0  # Edit > Preferences > Text size (one of TEXT_SCALES)
        self._app: QApplication | None = None
        self._watching = False
        self._style: ThemeStyle | None = None
        self._sheet = False

    # ---- tokens and units -----------------------------------------------------------------------
    @property
    def tokens(self) -> dict[str, str]:
        return DARK if self.name == "dark" else LIGHT

    def color(self, token: str) -> QColor:
        return QColor(self.tokens[token])

    @staticmethod
    def space(n: int) -> int:
        """A gap in px: n must be on the spacing scale (4, 8, 12, 16, 24 or 32)."""
        if n not in SPACING:
            raise ValueError(f"{n} px is not on the spacing scale {SPACING}")
        return n

    # ---- fonts ----------------------------------------------------------------------------------
    def base_font(self) -> QFont:
        """The application font: Inter at the base size (13 px at 100 %), in points so that it
        follows the display scaling of the system (and the text scale of the Ubuntu desktop,
        which reaches Qt as the logical DPI). The Windows text size (Settings > Accessibility >
        Text size) does not reach Qt 6.12: on Windows Server 2022 and 2025, at 100 to 225 %,
        Qt reported Segoe UI 9 pt as its default and system font every time, before the start
        and while running (R123, A11Y-16). The display scaling of Windows covers that case, and
        so does the text size of Edit > Preferences (`text_scale`)."""
        f = QFont()
        f.setFamily(fonts.ui_family())
        f.setPointSizeF(TYPE_SCALE["base"] / PX_PER_PT * self.text_scale)
        f.setWeight(fonts.weight(400))
        return f

    def font(
        self, role: str = "base", *, mono: bool = False, weight: int = 400, numbers: bool = False
    ) -> QFont:
        """A font at a step of the type scale, relative to the application font (so a larger
        system font makes every step larger), in one of the weights 400, 500 and 600.
        `numbers=True`: tabular figures, for a number that changes (the selection count and the
        zoom of the status bar), so that it does not jitter (POL-04)."""
        app = QGuiApplication.instance()
        base = QGuiApplication.font() if app is not None else self.base_font()
        f = QFont(base)
        if mono:
            f.setFamily(fonts.mono_family())
            f.setStyleHint(QFont.StyleHint.Monospace)
        size = base.pointSizeF() if base.pointSizeF() > 0 else TYPE_SCALE["base"] / PX_PER_PT
        f.setPointSizeF(size * TYPE_SCALE[role] / TYPE_SCALE["base"])
        f.setWeight(fonts.weight(weight))
        if numbers:
            tabular(f)
        return f

    # ---- applying -------------------------------------------------------------------------------
    def apply(self, app: QApplication, mode: str | None = None) -> None:
        """Set the mode ("system", "light" or "dark"; None keeps it). The first call installs
        the fonts, the widget style and the style sheet; later calls only set the palette."""
        global _current
        _current = self
        self._app = app
        if mode is not None:
            self.mode = mode if mode in MODES else "system"
        self.name = os_scheme() if self.mode == "system" else self.mode
        if not self._watching:
            self._watching = True
            QGuiApplication.styleHints().colorSchemeChanged.connect(self._os_changed)
        if self._style is None:
            self._style = ThemeStyle()
            app.setStyle(self._style)
            app.setFont(self.base_font())
        app.setPalette(build_palette(self.tokens))
        if not self._sheet:
            app.setStyleSheet(stylesheet(fonts.mono_family()))
            self._sheet = True
        else:
            self._repolish(app)
        self.changed.emit()

    def set_text_scale(self, app: QApplication, scale: float) -> None:
        """Make the text of the Workbench `scale` times the base size (one of `TEXT_SCALES`;
        another value takes the nearest), at once: the application font changes, and a widget
        with a font of its own (a heading, the title of a window) grows by the same share."""
        scale = min(TEXT_SCALES, key=lambda s: abs(s - scale))
        old, self.text_scale = self.text_scale, scale
        if self._style is None or scale == old:  # not applied yet: `apply` uses the scale
            return
        app.setFont(self.base_font())
        # the style sheet style keeps the font that each widget had when it was polished: the
        # same sheet set again polishes every widget with the new application font
        app.setStyleSheet(app.styleSheet())
        for w in app.allWidgets():
            if w.testAttribute(Qt.WidgetAttribute.WA_SetFont):
                f = QFont(w.font())
                if f.pointSizeF() > 0:
                    f.setPointSizeF(f.pointSizeF() * scale / old)
                    w.setFont(f)
        self.changed.emit()

    @staticmethod
    def _repolish(app: QApplication) -> None:
        """Make the widgets read the new palette (the style sheet names palette roles). Hidden
        widgets are only marked, so Qt polishes them when they are shown."""
        for w in app.allWidgets():
            style = w.style()
            style.unpolish(w)
            if w.isVisible():
                style.polish(w)
                w.update()
            else:
                w.setAttribute(Qt.WidgetAttribute.WA_WState_Polished, False)

    def _os_changed(self, _scheme: object = None) -> None:
        if self.mode == "system" and self._app is not None and os_scheme() != self.name:
            self.apply(self._app)
