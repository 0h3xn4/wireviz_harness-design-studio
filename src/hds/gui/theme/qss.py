# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
# ruff: noqa: E501  (one style rule per line)
"""The application style sheet, generated from the tokens.

It holds no colour: every colour is a palette role (`palette(base)`, see palette.py), so the same
sheet serves the light and the dark theme and a theme switch does not parse it again. It sets no
font size either: the application font (Inter at the base size, theme/manager.py) follows the
display and text scale of the system, and headings ask the theme for a larger font. Widgets pick
up rules with dynamic properties (`primary`, `ghost`, `mono`, `muted`, `heading`, `refused`) instead of
calling `setStyleSheet` themselves.

The arrows of combo boxes and spin boxes are the two chevron SVGs of the package (one mid grey
that reads on both themes): a style sheet that styles these boxes leaves Fusion a 5 px wide rect
for the spin box arrows (VIS-08) and draws a square drop-down edge into the round combo box frame
(VIS-12).
"""

from __future__ import annotations

from importlib import resources

from hds.gui.theme.palette import role
from hds.gui.theme.tokens import CONTROL_HEIGHT, FOCUS_RING, RADIUS_CONTROL


def _resource(name: str) -> str:
    """The path of a file of `hds/gui/resources` for `url()` (forward slashes on Windows too)."""
    return str(resources.files("hds.gui").joinpath("resources").joinpath(name)).replace("\\", "/")


def stylesheet(mono: str = "monospace") -> str:
    """The sheet; `mono` is the family of the monospace font (JetBrains Mono when bundled)."""

    def px(v: float) -> str:
        return f"{max(1, round(v))}px"

    c = role
    s4, s8, s12, s16 = px(4), px(8), px(12), px(16)
    r_ctl = px(RADIUS_CONTROL)
    ring = px(FOCUS_RING)
    inner = px(CONTROL_HEIGHT - 2)  # the box is min-height plus its 1 px borders
    bar = px(10)
    # the frame of a checked icon (`QMenu::icon:checked`) holds the icon and its left padding
    # (s8) from the left edge of the item; the label starts at the left padding of the item
    # plus the icon column (the icon + 4 px). A left padding of s8 plus the ring width plus 2 px
    # leaves that room between frame and label: they touched (VIS5-18)
    label = px(8 + FOCUS_RING + 2)
    # the entry the keyboard (or the pointer) is on gets a frame of the ring width in the accent
    # colour, 3:1 against the menu in both themes: the soft hover fill alone was 1.13:1 (light)
    # and 1.09:1 (dark), so the entry that type-ahead or the arrows reached could not be seen
    # (VIS6-02). The padding gives back the width of the frame: the label and the icon stay put
    on = f"{px(4 - FOCUS_RING)} {px(16 - FOCUS_RING)} {px(4 - FOCUS_RING)} {px(8 + 2)}"
    down, up = _resource("chevron-down.svg"), _resource("chevron-up.svg")
    # a table, list, tree or canvas with the focus gets a 1 px frame in the focus colour (3:1,
    # tokens.GRAPHIC_TOKENS) and its current cell the 2 px ring: two 2 px accent frames at once
    # read as two focus marks, the window opened with the table and an empty cell both framed
    # (VIS10-06). How this works of a window header is 24 px high (WCAG 2.5.8), not 32: the
    # title row stays low (VIS10-04)
    return f"""
QWidget {{ color: {c("text.primary")}; }}
QWidget[mono="true"] {{ font-family: "{mono}"; }}
QMainWindow, QDialog {{ background: {c("bg.canvas")}; }}
QToolBar {{ background: {c("bg.surface")}; border: none; border-bottom: 1px solid {c("border.subtle")}; spacing: {s4}; padding: {s4} {s8}; }}
QToolBar::separator {{ background: {c("border.subtle")}; width: 1px; margin: {s4} {s8}; }}
QToolBar QToolButton {{ background: transparent; border-color: transparent; }}
QToolBar QToolButton:hover:enabled {{ background: {c("bg.hover")}; border-color: {c("border.subtle")}; }}
QToolBar QToolButton:disabled {{ background: transparent; border-color: transparent; }}
QMenuBar {{ background: {c("bg.canvas")}; }}
QMenuBar::item {{ padding: {s4} {s8}; border-radius: {r_ctl}; background: transparent; }}
QMenuBar::item:selected {{ background: {c("bg.hover")}; }}
QMenu {{ background: {c("bg.raised")}; border: 1px solid {c("border.strong")}; padding: {s4}; }}
QMenu::item {{ padding: {s4} {s16} {s4} {label}; border-radius: {r_ctl}; }}
QMenu::item:selected {{ background: {c("bg.selected")}; border: {ring} solid {c("accent")}; padding: {on}; }}
QMenu::item:disabled {{ color: {c("text.muted")}; }}
QMenu::item:selected:disabled {{ background: {c("bg.hover")}; border-color: {c("border.strong")}; }}
QMenu::icon {{ padding-left: {s8}; }}
QMenu::icon:checked {{ background: {c("bg.selected")}; border: 1px solid {c("accent")}; border-radius: {px(3)}; }}
QMenu::separator {{ height: 1px; background: {c("border.subtle")}; margin: {s4} {s8}; }}
QStatusBar {{ background: {c("bg.surface")}; color: {c("text.secondary")}; border-top: 1px solid {c("border.subtle")}; }}
QStatusBar::item {{ border: none; }}
QSplitter::handle {{ background: {c("border.subtle")}; }}
QSplitter::handle:horizontal {{ width: 1px; }}
QPushButton, QToolButton {{ background: {c("bg.raised")}; border: 1px solid {c("border.strong")}; border-radius: {r_ctl}; padding: 0 {s12}; min-height: {inner}; }}
QToolButton {{ padding: 0 {s8}; }}
QPushButton:hover:enabled, QToolButton:hover:enabled {{ background: {c("bg.hover")}; }}
QPushButton:pressed:enabled, QToolButton:pressed:enabled {{ background: {c("bg.selected")}; }}
QPushButton:disabled, QToolButton:disabled {{ color: {c("text.muted")}; border-color: {c("border.subtle")}; }}
QPushButton[primary="true"] {{ background: {c("accent")}; color: {c("accent.text")}; border-color: {c("accent")}; font-weight: 600; }}
QPushButton[primary="true"]:hover:enabled, QPushButton[primary="true"]:pressed:enabled {{ background: {c("accent.hover")}; border-color: {c("accent.hover")}; }}
QPushButton[primary="true"]:disabled {{ background: {c("bg.raised")}; color: {c("text.muted")}; border-color: {c("border.subtle")}; }}
QPushButton[ghost="true"], QToolButton[ghost="true"] {{ background: transparent; border-color: transparent; }}
QPushButton[ghost="true"]:hover:enabled, QToolButton[ghost="true"]:hover:enabled {{ background: {c("bg.hover")}; }}
QToolButton#window_header_help {{ min-height: {px(22)}; padding: 0 {s4}; }}
QToolButton:checked, QPushButton:checked {{ background: {c("bg.selected")}; border: 1px solid {c("accent")}; }}
QPushButton:focus, QToolButton:focus, QLineEdit:focus, QComboBox:focus, QTextEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {{ border: {ring} solid {c("focus")}; }}
QPushButton[primary="true"]:focus {{ border: {ring} solid {c("text.primary")}; }}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{ background: {c("bg.surface")}; border: 1px solid {c("border.control")}; border-radius: {r_ctl}; padding: 0 {s8}; min-height: {inner}; selection-background-color: {c("accent")}; selection-color: {c("accent.text")}; }}
QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: center right; width: {px(20)}; border: none; }}
QComboBox::down-arrow {{ image: url("{down}"); width: {px(12)}; height: {px(12)}; }}
QSpinBox::up-button, QDoubleSpinBox::up-button {{ subcontrol-origin: border; subcontrol-position: top right; width: {px(20)}; border: none; border-top-right-radius: {r_ctl}; }}
QSpinBox::down-button, QDoubleSpinBox::down-button {{ subcontrol-origin: border; subcontrol-position: bottom right; width: {px(20)}; border: none; border-bottom-right-radius: {r_ctl}; }}
QSpinBox::up-button:hover:enabled, QDoubleSpinBox::up-button:hover:enabled, QSpinBox::down-button:hover:enabled, QDoubleSpinBox::down-button:hover:enabled {{ background: {c("bg.hover")}; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url("{up}"); width: {px(10)}; height: {px(10)}; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url("{down}"); width: {px(10)}; height: {px(10)}; }}
QToolButton::menu-button {{ border: none; background: transparent; width: {px(16)}; }}
QToolButton::menu-arrow {{ image: url("{down}"); width: {px(10)}; height: {px(10)}; }}
QToolButton[popupMode="2"] {{ padding-right: {px(22)}; }}
QToolButton::menu-indicator {{ image: url("{down}"); subcontrol-origin: padding; subcontrol-position: center right; width: {px(10)}; height: {px(10)}; right: {px(6)}; }}
QToolButton::menu-indicator:pressed, QToolButton::menu-indicator:open {{ position: relative; top: 0; left: 0; }}
QLineEdit QToolButton {{ background: transparent; border: none; padding: 0; min-height: 0; }}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {{ background: {c("bg.canvas")}; color: {c("text.muted")}; border-color: {c("border.subtle")}; }}
QLineEdit[refused="true"] {{ border: {ring} solid {c("status.critical")}; }}
QTextEdit, QPlainTextEdit {{ background: {c("bg.surface")}; border: 1px solid {c("border.control")}; border-radius: {r_ctl}; padding: {s4} {s8}; selection-background-color: {c("accent")}; selection-color: {c("accent.text")}; }}

QTabWidget::pane {{ background: {c("bg.surface")}; border: none; border-top: 1px solid {c("border.subtle")}; }}
QTabBar {{ qproperty-drawBase: 0; }}
QTabBar::tab {{ background: transparent; color: {c("text.secondary")}; padding: {s8} {s16}; border: {ring} solid transparent; border-radius: {r_ctl}; }}
QTabBar::tab:hover:!selected {{ background: {c("bg.hover")}; color: {c("text.primary")}; }}
QTabBar::tab:selected {{ color: {c("text.primary")}; font-weight: 600; border-bottom-color: {c("accent")}; border-bottom-left-radius: 0; border-bottom-right-radius: 0; }}
QTabBar::tab:focus {{ border-color: {c("focus")}; border-radius: {r_ctl}; }}
QTableView, QTreeView, QListView, QListWidget {{ background: {c("bg.surface")}; alternate-background-color: {c("bg.surface")}; gridline-color: {c("border.subtle")}; selection-background-color: {c("bg.selected")}; selection-color: {c("text.primary")}; border: 1px solid {c("border.subtle")}; border-radius: {r_ctl}; }}
QTableView:focus, QTreeView:focus, QListView:focus, QListWidget:focus {{ border-color: {c("focus")}; }}
QTableView::item, QTreeView::item, QListView::item {{ border: {ring} solid transparent; }}
QTableView::item:focus, QTreeView::item:focus, QListView::item:focus {{ border: {ring} solid {c("focus")}; }}
QComboBox QAbstractItemView {{ background: {c("bg.raised")}; border: 1px solid {c("border.strong")}; selection-background-color: {c("bg.selected")}; selection-color: {c("text.primary")}; }}
QComboBox QAbstractItemView:focus {{ border: 1px solid {c("border.strong")}; }}
QComboBox QAbstractItemView::item, QComboBox QAbstractItemView::item:focus {{ border: none; }}
QTableView::item:hover, QTreeView::item:hover, QListView::item:hover {{ background: {c("bg.hover")}; }}
QTableView::item:selected, QTreeView::item:selected, QListView::item:selected {{ background: {c("bg.selected")}; color: {c("text.primary")}; }}
QHeaderView::section {{ background: {c("bg.surface")}; color: {c("text.secondary")}; border: 0; border-bottom: 1px solid {c("border.subtle")}; border-right: 1px solid {c("border.subtle")}; padding: {s4} {s8}; font-weight: 500; }}
QTableCornerButton::section {{ background: {c("bg.surface")}; border: 0; }}
QGraphicsView {{ background: {c("bg.canvas")}; border: 1px solid transparent; }}
QGraphicsView:focus {{ border-color: {c("focus")}; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: {bar}; margin: 0; }}
QScrollBar:horizontal {{ background: transparent; height: {bar}; margin: 0; }}
QScrollBar::handle:vertical {{ background: {c("border.strong")}; border-radius: {px(4)}; min-height: {px(24)}; margin: {px(1)}; }}
QScrollBar::handle:horizontal {{ background: {c("border.strong")}; border-radius: {px(4)}; min-width: {px(24)}; margin: {px(1)}; }}
QScrollBar::handle:hover {{ background: {c("border.control")}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; background: none; border: none; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QCheckBox, QRadioButton {{ spacing: {s8}; border: {ring} solid transparent; padding: 1px; }}
QCheckBox:focus, QRadioButton:focus {{ border: {ring} solid {c("focus")}; }}
QLabel {{ background: transparent; }}
QLabel[muted="true"] {{ color: {c("text.secondary")}; }}
QLabel[error="true"] {{ color: {c("status.critical")}; }}
QLabel[heading="true"] {{ font-weight: 600; }}
QWidget#inspector {{ background: {c("bg.surface")}; }}
QWidget#start-card {{ background: {c("bg.canvas")}; }}
QToolTip {{ background: {c("bg.raised")}; color: {c("text.primary")}; border: 1px solid {c("border.strong")}; padding: {s4} {s8}; }}
QProgressBar {{ background: {c("bg.hover")}; border: none; border-radius: {px(4)}; text-align: center; }}
QProgressBar::chunk {{ background: {c("accent")}; border-radius: {px(4)}; }}
QMessageBox QLabel {{ background: transparent; }}
"""
