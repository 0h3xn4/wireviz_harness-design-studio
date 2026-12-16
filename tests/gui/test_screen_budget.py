# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The empty main window at 1440 x 900 shows at most 26 interactive controls (25 until the Edit
menu was split into Edit, Insert and View, Burki's choice of 2026-12-16: two more menu titles).

The counting rule: a control is a thing a person can click or type into that is visible on the
screen (`isVisibleTo(window)`), enabled or not:
- each visible QAbstractButton (push buttons, tool buttons; one toolbar action = one tool
  button, so toolbar actions are counted through their buttons), except the hidden toolbar
  extension and tab scroll buttons, which are not visible;
- each visible QLineEdit (not the editor inside a combo box, which is counted with it),
  QComboBox, QAbstractSpinBox, QAbstractSlider (not scroll bars) and QAbstractItemView;
- each tab of a visible QTabBar;
- each top-level menu title of the menu bar (the actions inside a closed menu are not on the
  screen);
- a QToolBar action with no tool button (a widget action) counts as the widget it shows.
Labels, splitter handles, scroll bars, the size grip and the status bar text are not counted."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractItemView,
    QAbstractSlider,
    QAbstractSpinBox,
    QComboBox,
    QLineEdit,
    QScrollBar,
    QTabBar,
    QWidget,
)

from hds.gui.main_window import MainWindow

BUDGET = 26


def count_controls(window: MainWindow) -> dict[str, int]:
    counts: dict[str, int] = {}

    def add(kind: str, n: int = 1) -> None:
        counts[kind] = counts.get(kind, 0) + n

    def shown(w: QWidget) -> bool:
        return w.isVisibleTo(window) and w.width() > 0 and w.height() > 0

    for b in window.findChildren(QAbstractButton):
        if shown(b):
            add("buttons")
    for e in window.findChildren(QLineEdit):
        if shown(e) and not isinstance(e.parent(), QComboBox):
            add("line edits")
    for kind, cls in (
        ("combo boxes", QComboBox),
        ("spin boxes", QAbstractSpinBox),
        ("item views", QAbstractItemView),
    ):
        for w in window.findChildren(cls):
            if shown(w):
                add(kind)
    for s in window.findChildren(QAbstractSlider):
        if shown(s) and not isinstance(s, QScrollBar):
            add("sliders")
    for bar in window.findChildren(QTabBar):
        if shown(bar):
            add("tabs", bar.count())
    add("menu titles", len([a for a in window.menuBar().actions() if a.isVisible()]))
    return counts


def test_empty_window_control_budget(window: MainWindow) -> None:
    assert window.store.is_empty
    counts = count_controls(window)
    total = sum(counts.values())
    print(f"\nscreen budget: {total} controls of {BUDGET} ({counts})")
    assert total <= BUDGET, counts
    # the parts the spec asks for are there
    assert counts["menu titles"] == 6  # File, Edit, Insert, View, Design, Help (POL-09)
    assert counts["tabs"] == 5
    assert window.start_card.add_button.isVisibleTo(window)
    assert window.start_card.open_button.isVisibleTo(window)
