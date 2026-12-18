# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The look on screen: the bundled fonts load and are the application font, every action has an
icon, the window shows the logo, light and dark follow the tokens, and the theme loads no
network module of Qt."""

from __future__ import annotations

import sys
from collections.abc import Iterator

import pytest
from PySide6.QtGui import QFont, QFontInfo, QGuiApplication, QIcon, QPalette
from PySide6.QtWidgets import QApplication, QToolButton

from hds.gui import icons
from hds.gui.appicon import SIZES, app_icon
from hds.gui.main_window import MainWindow
from hds.gui.theme import apply_theme, current_theme, fonts
from hds.gui.theme.tokens import BRAND, DARK, FONT_MONO, FONT_UI, LIGHT, WEIGHTS
from hds.gui.window_actions import ACTION_ICONS


@pytest.fixture
def dark(qapp: QApplication) -> Iterator[None]:
    apply_theme(qapp, "dark")
    yield
    apply_theme(qapp, "light")


def test_the_bundled_fonts_load_and_the_ui_uses_inter(qapp: QApplication) -> None:
    assert {FONT_UI, FONT_MONO} <= set(fonts.load_fonts())
    assert fonts.ui_family() == FONT_UI and fonts.mono_family() == FONT_MONO
    assert QGuiApplication.font().family() == FONT_UI
    assert QFontInfo(QGuiApplication.font()).family() == FONT_UI


def test_the_three_weights_of_the_design_exist(qapp: QApplication) -> None:
    for weight in WEIGHTS:
        f = QFont(current_theme().font())
        f.setWeight(fonts.weight(weight))
        info = QFontInfo(f)
        assert info.family() == FONT_UI and info.weight() == weight
    mono = current_theme().font(mono=True)
    assert QFontInfo(mono).family() == FONT_MONO and QFontInfo(mono).fixedPitch()


def test_a_heading_is_larger_than_the_body(qapp: QApplication) -> None:
    theme = current_theme()
    assert theme.font("section").pointSizeF() > theme.font().pointSizeF()
    assert theme.font().pointSizeF() == pytest.approx(QGuiApplication.font().pointSizeF())


def test_every_action_and_tab_has_an_icon(window: MainWindow) -> None:
    for key, action in window.actions_.items():
        assert key in ACTION_ICONS, key
        assert not action.icon().isNull(), key
        assert not action.icon().pixmap(16, 16).isNull(), key
    buttons = [b for b in window.toolbar.findChildren(QToolButton) if b.defaultAction()]
    assert len(buttons) == 10
    for b in buttons:
        assert not b.icon().isNull(), b.text()
        wanted = (
            "ToolButtonIconOnly" if b.text() in ("Undo", "Redo") else "ToolButtonTextBesideIcon"
        )
        assert b.toolButtonStyle().name == wanted, b.text()
    for i in range(window.tabs.count()):
        assert not window.tabs.tabIcon(i).isNull(), window.tabs.tabText(i)


@pytest.mark.parametrize("name", icons.ICONS)
def test_every_icon_paints(qapp: QApplication, name: str) -> None:
    image = icons.icon(name).pixmap(24, 24).toImage()
    painted = sum(
        image.pixelColor(x, y).alpha() > 0 for x in range(image.width()) for y in range(24)
    )
    assert painted > 10, name


def test_icons_follow_the_theme(qapp: QApplication, dark: None) -> None:
    del dark
    image = icons.icon("info").pixmap(48, 48).toImage()
    seen = {image.pixelColor(x, 24).name().upper() for x in range(48)}
    assert DARK["text.primary"] in seen
    disabled = icons.icon("info").pixmap(48, 48, QIcon.Mode.Disabled).toImage()
    assert DARK["text.primary"] not in {
        disabled.pixelColor(x, 24).name().upper() for x in range(48)
    }


def test_the_window_shows_the_logo(window: MainWindow) -> None:
    icon = window.windowIcon()
    assert not icon.isNull()
    assert {s.width() for s in app_icon().availableSizes()} == set(SIZES)
    img = icon.pixmap(64, 64).toImage()
    assert img.pixelColor(0, 0).alpha() == 0  # rounded corner
    assert img.pixelColor(32, 6).name() == BRAND["purple"]  # the tile
    assert img.pixelColor(32, 1).name() == BRAND["rim"]  # the rim, seen on dark panels
    assert img.pixelColor(13, 47).name() == BRAND["amber"]  # the check badge
    assert img.pixelColor(8, 28).name() == "#ffffff"  # the device connector


def test_light_and_dark_set_the_palette_from_the_tokens(
    window: MainWindow, qapp: QApplication
) -> None:
    pal = QApplication.palette()
    assert pal.color(QPalette.ColorRole.Window).name().upper() == LIGHT["bg.canvas"]
    assert pal.color(QPalette.ColorRole.Highlight).name().upper() == LIGHT["accent"]
    apply_theme(qapp, "dark")
    try:
        assert current_theme().name == "dark"
        pal = QApplication.palette()
        assert pal.color(QPalette.ColorRole.Window).name().upper() == DARK["bg.canvas"]
        assert pal.color(QPalette.ColorRole.WindowText).name().upper() == DARK["text.primary"]
    finally:
        apply_theme(qapp, "light")
    assert current_theme().name == "light"


def test_the_system_scheme_is_followed_while_the_program_runs(
    window: MainWindow, qapp: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hds.gui.theme import manager

    apply_theme(qapp, "system")
    try:
        assert current_theme().name == manager.os_scheme()
        monkeypatch.setattr(manager, "os_scheme", lambda: "dark")
        current_theme()._os_changed()  # what the system signal calls
        assert current_theme().name == "dark"
        pal = QApplication.palette()
        assert pal.color(QPalette.ColorRole.Window).name().upper() == DARK["bg.canvas"]
        apply_theme(qapp, "light")  # a fixed choice does not follow the system
        current_theme()._os_changed()
        assert current_theme().name == "light"
    finally:
        apply_theme(qapp, "light")


def test_the_canvas_is_drawn_again_in_the_new_theme(window: MainWindow, qapp: QApplication) -> None:
    window.store.apply("add", lambda d: d.add_connector("J1", "1-2"))
    block = window.canvas.block("J1")
    assert block.brush().color().name().upper() == LIGHT["canvas.block"]
    apply_theme(qapp, "dark")
    try:
        block = window.canvas.block("J1")
        assert block.brush().color().name().upper() == DARK["canvas.block"]
    finally:
        apply_theme(qapp, "light")


def test_the_primary_button_of_the_start_card(window: MainWindow) -> None:
    assert window.start_card.new_button.property("primary") is True
    others = (window.start_card.open_button, window.start_card.blocks_button)
    assert not any(b.property("primary") for b in others)  # one primary action
    assert window.file_label.property("heading") is True


def test_the_theme_loads_no_network_module(window: MainWindow) -> None:
    assert window.isVisible()
    assert not [
        m for m in sys.modules if m.startswith(("PySide6.QtNetwork", "PySide6.QtWebEngine"))
    ]


def test_changing_numbers_use_tabular_figures(qapp: QApplication) -> None:
    """POL-04: `font(numbers=True)` has tabular figures (a value does not jitter as it
    changes); the body text keeps Inter's own figures, so IDs such as IF-1 stay tight."""
    from PySide6.QtGui import QFontMetricsF

    def widths(f: QFont) -> set[float]:
        m = QFontMetricsF(f)
        return {round(m.horizontalAdvance(d * 4), 3) for d in "0123456789"}

    assert len(widths(current_theme().font(numbers=True))) == 1
    assert len(widths(QGuiApplication.font())) > 1


def test_layout_gaps_are_on_the_grid(qapp: QApplication) -> None:
    """POL-03: a layout that sets no gaps gets the grid's, not Fusion's 9 px and 6 px."""
    from PySide6.QtWidgets import QHBoxLayout, QStyle, QWidget

    from hds.gui.theme.tokens import LAYOUT_MARGIN, LAYOUT_SPACING, SPACING

    assert LAYOUT_MARGIN in SPACING and LAYOUT_SPACING in SPACING
    w = QWidget()
    box = QHBoxLayout(w)
    m = box.contentsMargins()
    assert (m.left(), m.top(), m.right(), m.bottom()) == (LAYOUT_MARGIN,) * 4
    assert box.spacing() == LAYOUT_SPACING
    style = qapp.style()
    assert style.pixelMetric(QStyle.PixelMetric.PM_LayoutVerticalSpacing) == LAYOUT_SPACING
