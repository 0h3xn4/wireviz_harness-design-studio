# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The mouse wheel scrolls the window and never changes a value (AIT-01, HF10-01, HF6-09).

A closed drop-down, a number field, a date field or a slider changes its value on a wheel step
in Qt, without a word. In the Inspector a person who scrolls to a field low in the panel rests
the pointer on whatever box the panel puts there: one notch turned a connector from socket to
plug, gave a wire another part number and changed the length reference, the plan side, the
drawing template and the sheet size, and the next Ctrl+S wrote it. Here every such control,
in every tab, window and table cell, hands the wheel on to the widget under it, as a label
does: the panel, the table or the window scrolls, and the value stays.

`guard` is called for every widget the style polishes (`hds.gui.theme.style.ThemeStyle`), so a
control made anywhere later is guarded too; nothing has to be called by the code that makes it.
A guarded control also no longer takes the focus from the wheel (`Qt.StrongFocus` instead of
`Qt.WheelFocus`), so scrolling over the panel does not move the focus frame from box to box.

What stays as before: the keys (the arrows, Page Up/Down, typed letters, Alt+Down), a click,
the arrow buttons of a number field, and the wheel inside an open list (that list is its own
widget, not the closed box). A scroll bar is not guarded: its wheel is scrolling.
"""

from __future__ import annotations

from typing import Final

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import (
    QAbstractSlider,
    QAbstractSpinBox,
    QComboBox,
    QScrollBar,
    QWidget,
)

# The controls whose value a wheel step changes: drop-downs (QFontComboBox too), number, date
# and time fields (QSpinBox, QDoubleSpinBox, QDateEdit, QTimeEdit, QDateTimeEdit) and sliders
# and dials. `tests/test_wheel_guard.py` fails when the Workbench uses another such control.
GUARDED: Final = (QComboBox, QAbstractSpinBox, QAbstractSlider)
# the scroll bars are sliders whose wheel only scrolls
NOT_GUARDED: Final = (QScrollBar,)
_PROPERTY: Final = "hds_wheel_guard"  # the property of a control that has the filter below


def is_guarded_kind(widget: QObject) -> bool:
    """True for a control whose value a wheel step would change (see `GUARDED`)."""
    return isinstance(widget, GUARDED) and not isinstance(widget, NOT_GUARDED)


class _WheelGuard(QObject):
    """The one filter of all guarded controls: a wheel event is left unaccepted and not given
    to the control, so Qt hands it to the widget under it (the panel scrolls)."""

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 (Qt name)
        if event.type() == QEvent.Type.Wheel and is_guarded_kind(watched):
            event.ignore()  # the parent gets it: the Inspector, the table, the window scrolls
            return True  # the control never sees it: its value stays
        return False


_GUARD: Final = _WheelGuard()


def guard(widget: QWidget) -> None:
    """Called for every widget the style polishes: a control of `GUARDED` ignores the wheel and
    takes no focus from it. Each control gets the filter once (a theme change polishes again)."""
    if not is_guarded_kind(widget) or widget.property(_PROPERTY):
        return
    widget.setProperty(_PROPERTY, True)
    widget.installEventFilter(_GUARD)
    if widget.focusPolicy() == Qt.FocusPolicy.WheelFocus:
        widget.setFocusPolicy(Qt.FocusPolicy.StrongFocus)  # a click or Tab still focuses it


def is_guarded(widget: QWidget) -> bool:
    """True when `widget` has the wheel guard (the tests ask)."""
    return bool(widget.property(_PROPERTY))
