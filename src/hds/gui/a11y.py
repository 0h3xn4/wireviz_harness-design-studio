# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Accessible names: each control of the Workbench has one, for screen readers.

A control is a widget that a person clicks or types into (`CONTROLS`). `name_controls(root)`
gives each control below `root` that has no accessible name the name that a person sees next to
it: the text of a button (without the `&` of the shortcut and the `…`), or the text of its label
(a `QFormLayout` row or a label with a buddy). Controls without such a text (lists, tables, the
canvas, a field without a label) get a name from `hds.gui.strings` where they are made. The
parts of a composite control (the line edit of a combo box, the scroll buttons of a tab bar, the
clear button of a line edit) and the internal widgets of Qt are not controls of their own.

`tests/gui/test_accessibility.py` walks every widget of the main window and of each dialog and
fails on a control without a name."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractItemView,
    QAbstractSlider,
    QAbstractSpinBox,
    QComboBox,
    QFormLayout,
    QGraphicsView,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenuBar,
    QPlainTextEdit,
    QScrollBar,
    QTabBar,
    QTextEdit,
    QToolButton,
    QWidget,
)

CONTROLS: tuple[type[QWidget], ...] = (
    QAbstractButton,
    QLineEdit,
    QComboBox,
    QAbstractSpinBox,
    QAbstractSlider,
    QAbstractItemView,
    QTabBar,
    QGraphicsView,
    QTextEdit,
    QPlainTextEdit,
    QMenuBar,
)
# a widget inside one of these is a part of it, not a control of its own
_COMPOSITE: tuple[type[QWidget], ...] = (
    QComboBox,
    QAbstractSpinBox,
    QTabBar,
    QLineEdit,
    QAbstractItemView,
)


def is_control(widget: QWidget) -> bool:
    """True for a control that needs a name of its own."""
    if not isinstance(widget, CONTROLS) or isinstance(widget, QScrollBar | QHeaderView):
        return False
    # internal widgets of Qt (the toolbar extension button, ...); the tab bar of a tab widget is
    # one too by its name, but it is a control
    if widget.objectName().startswith("qt_") and not isinstance(widget, QTabBar):
        return False
    parent = widget.parentWidget()
    while parent is not None:
        if isinstance(parent, _COMPOSITE):
            return False
        parent = parent.parentWidget()
    return True


def controls(root: QWidget) -> list[QWidget]:
    """The controls of `root` and of its children (hidden ones too)."""
    found = [root] if is_control(root) else []
    return found + [w for w in root.findChildren(QWidget) if is_control(w)]


def _plain(text: str) -> str:
    """A visible text as a name: no `&` of a shortcut, no `…`, no line break."""
    return " ".join(text.replace("&&", "\0").replace("&", "").replace("\0", "&").split()).rstrip(
        "…"
    )


def _label_texts(root: QWidget) -> dict[int, str]:
    """The texts of the labels of `root` by the id of the widget they label."""
    out: dict[int, str] = {}
    for label in root.findChildren(QLabel):
        buddy = label.buddy()
        if buddy is not None and label.text():
            out[id(buddy)] = label.text()
    for form in root.findChildren(QFormLayout):
        for row in range(form.rowCount()):
            item = form.itemAt(row, QFormLayout.ItemRole.FieldRole)
            field = item.widget() if item is not None else None
            row_label = form.labelForField(field) if field is not None else None
            if isinstance(row_label, QLabel) and row_label.text():
                out[id(field)] = row_label.text()
    return out


def visible_name(widget: QWidget, labels: dict[int, str] | None = None) -> str:
    """The name a person sees for `widget`: its own text, or the text of its label."""
    if isinstance(widget, QToolButton) and widget.defaultAction() is not None:
        action = widget.defaultAction()
        return _plain(action.iconText() or action.text())
    if isinstance(widget, QAbstractButton) and widget.text():
        return _plain(widget.text())
    text = (labels or {}).get(id(widget), "")
    return _plain(text)


def name_controls(root: QWidget) -> int:
    """Give each control of `root` without an accessible name its visible name. Returns how many
    controls got a name."""
    labels = _label_texts(root)
    named = 0
    for widget in controls(root):
        if widget.accessibleName():
            continue
        name = visible_name(widget, labels)
        if name:
            widget.setAccessibleName(name)
            named += 1
    return named


def unnamed(root: QWidget) -> list[QWidget]:
    """The controls of `root` that have no accessible name."""
    return [w for w in controls(root) if not w.accessibleName().strip()]
