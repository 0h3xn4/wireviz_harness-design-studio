# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""UX audit of the canvas, the Inspector and the keys of the Workbench (UX-CANVAS-01..10): the
focus stays where the next key is meant to go, wire mode stays until Esc and says what it did,
Ctrl+Z and Delete in a field never surprise, several connectors or pins change together."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtGui import QFocusEvent, QKeyEvent
from PySide6.QtWidgets import QApplication, QComboBox, QLineEdit

from hds.gui import strings as S
from hds.gui.main_window import MainWindow
from hds.yaml_writer import HarnessDoc


def _two(window: MainWindow, qtbot: Any) -> None:
    def build(d: HarnessDoc) -> None:
        d.add_connector("J1", "1-4", type="D-sub")
        d.add_connector("J2", "1-4")

    window.store.apply("Set up", build)
    window.store.undo_stack.clear()
    window.activateWindow()
    _try_active(window, qtbot)


def _try_active(window: MainWindow, qtbot: Any) -> bool:
    """Wait a little for the window to be active. On a real display without a window manager
    (xvfb) it may never be: the tests then check the same path without the window shortcut."""
    try:
        qtbot.waitUntil(window.isActiveWindow, timeout=1000)
    except Exception:  # pytestqt's TimeoutError
        pass
    QApplication.processEvents()
    return window.isActiveWindow()


def _ctrl_z(window: MainWindow, qtbot: Any, field: QLineEdit) -> None:
    """Ctrl+Z in `field` as a person types it. Without an active window the window shortcut
    cannot fire: then the field must still let the key through (ShortcutOverride ignored when it
    has nothing of its own to undo), and the shortcut's action runs as the window would run it."""
    if window.isActiveWindow():
        qtbot.keyClick(field, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
        return
    override = QKeyEvent(
        QEvent.Type.ShortcutOverride, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier, "z"
    )
    QApplication.sendEvent(field, override)
    if override.isAccepted():  # the field's own undo
        qtbot.keyClick(field, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    else:
        window.actions_["undo"].trigger()


def _dot(window: MainWindow, cid: str, pin: str, side: int) -> QPoint:
    c = window.canvas
    return c.mapFromScene(c.pin_dot(cid, pin, side).scenePos())


def test_the_canvas_has_the_focus_after_a_dialog_so_w_works(qtbot: Any, window: MainWindow) -> None:
    """UX-CANVAS-01: after Add connector (or New, Open) W starts wire mode without a click."""
    window.activateWindow()
    dialog = window.add_connector()
    dialog.pins.setText("1-4")
    dialog.submit()
    dialog.close()
    window.activateWindow()
    QApplication.processEvents()
    assert window.focusWidget() is window.canvas
    if _try_active(window, qtbot):
        qtbot.keyClick(window.canvas, Qt.Key.Key_W)
    # xvfb without a window manager: no window shortcut can fire (as in _ctrl_z). On Windows
    # the pytest workers share one desktop: another worker's window can take the foreground
    # between the check and the key, and the window shortcut then misses W (CHKH-14)
    if not window.canvas.wire_mode and not window.isActiveWindow():
        override = QKeyEvent(
            QEvent.Type.ShortcutOverride, Qt.Key.Key_W, Qt.KeyboardModifier(0), "w"
        )
        QApplication.sendEvent(window.canvas, override)
        assert not override.isAccepted()  # the canvas lets W through to the window action
        window.actions_["wire"].trigger()
    assert window.canvas.wire_mode


def test_wire_mode_stays_and_says_what_it_added(qtbot: Any, window: MainWindow) -> None:
    """UX-CANVAS-03: wire after wire until Esc; the Wire button shows the mode."""
    _two(window, qtbot)
    window.start_wire()
    act = window.actions_["wire"]
    assert act.isChecked()
    vp = window.canvas.viewport()
    for pin in ("1", "2"):
        qtbot.mouseClick(vp, Qt.MouseButton.LeftButton, pos=_dot(window, "J1", pin, 1))
        qtbot.mouseClick(vp, Qt.MouseButton.LeftButton, pos=_dot(window, "J2", pin, -1))
        assert window.canvas.wire_mode
        message = window.statusBar().currentMessage()
        assert message.startswith("Added wire") and f"J1:{pin} - J2:{pin}" in message
        assert "Esc" in message
    assert len(window.store.wires()) == 2
    qtbot.keyClick(window.canvas, Qt.Key.Key_Escape)
    assert not window.canvas.wire_mode and not act.isChecked()
    assert window.statusBar().currentMessage() == S.WIRE_STOPPED
    act.trigger()  # the button: on, then off
    assert window.canvas.wire_mode
    act.trigger()
    assert not window.canvas.wire_mode
    window.start_wire()
    window.tabs.setCurrentWidget(window.wires)  # no wire mode out of sight
    assert not window.canvas.wire_mode and not act.isChecked()


def test_tab_after_a_rename_keeps_the_focus_in_the_next_field(
    qtbot: Any, window: MainWindow
) -> None:
    """UX-CANVAS-02: the rebuild of the panel does not throw the focus to the tab bar."""
    _two(window, qtbot)
    window.activateWindow()
    active = _try_active(window, qtbot)
    window.store.select(["conn:J1"])
    name = window.inspector.editors["id"]
    assert isinstance(name, QLineEdit)
    name.setFocus()
    name.selectAll()
    qtbot.keyClicks(name, "X1")
    qtbot.keyClick(name, Qt.Key.Key_Tab)
    if not active and window.store.selection == ["conn:J1"]:
        # xvfb without a window manager: Tab moves the focus but sends no focus-out
        out = QFocusEvent(QEvent.Type.FocusOut, Qt.FocusReason.TabFocusReason)
        QApplication.sendEvent(name, out)  # as Qt sends it to an active window
    assert window.store.selection == ["conn:X1"]
    focus = window.focusWidget()  # the focus of the window, active or not (xvfb)
    assert focus is window.inspector.editors["type"]
    qtbot.keyClicks(focus, "M8")
    qtbot.keyClick(focus, Qt.Key.Key_Return)
    assert window.store.doc.connectors["X1"]["type"] == "M8"


def test_ctrl_z_in_a_field_undoes_the_harness_when_the_value_is_taken(
    qtbot: Any, window: MainWindow
) -> None:
    """UX-CANVAS-05 and -07: Ctrl+Z in a field whose value was taken undoes it, with a message;
    typing that is not taken is undone in the field first."""
    _two(window, qtbot)
    window.store.select(["conn:J2"])
    field = window.inspector.editors["type"]
    assert isinstance(field, QLineEdit)
    field.setFocus()
    qtbot.keyClicks(field, "M12")
    qtbot.keyClick(field, Qt.Key.Key_Return)
    assert window.store.doc.connectors["J2"]["type"] == "M12"
    _ctrl_z(window, qtbot, field)
    assert window.store.doc.connectors["J2"].get("type") is None
    assert window.statusBar().currentMessage() == S.UNDONE.format(what="Set type")
    qtbot.keyClicks(field, "abc")  # typing of its own: Ctrl+Z is the field's
    _ctrl_z(window, qtbot, field)
    assert window.store.undo_stack.canRedo() and field.text() == ""


def test_delete_in_a_choice_field_clears_it_and_deletes_nothing(
    qtbot: Any, window: MainWindow
) -> None:
    """UX-CANVAS-06 and -10: Delete in a choice field or in the Show box is no Edit > Delete."""
    _two(window, qtbot)
    window.store.select(["pin:J1:1"])
    box = window.inspector.editors["direction"]
    assert isinstance(box, QComboBox)
    box.setCurrentIndex(1)
    window.inspector._commit_choice("direction")
    box = window.inspector.editors["direction"]
    assert isinstance(box, QComboBox)
    box.setFocus()
    qtbot.keyClick(box, Qt.Key.Key_Delete)
    assert window.store.doc.pins("J1") == ["1", "2", "3", "4"]
    assert window.store.doc.meta.pin("J1", "1").direction is None
    window.store.select(["conn:J1"])
    window.show_filter.setFocus()
    qtbot.keyClick(window.show_filter, Qt.Key.Key_Delete)
    assert list(window.store.doc.connectors) == ["J1", "J2"]


def test_several_connectors_and_pins_change_together(qtbot: Any, window: MainWindow) -> None:
    """UX-CANVAS-04: one value for every selected connector (or pin), one undo step."""
    _two(window, qtbot)
    window.store.select(["conn:J1", "conn:J2"])
    ins = window.inspector
    assert ins.title.text() == S.INSPECTOR_CONNECTORS.format(n=2)
    assert "id" not in ins.editors  # one name cannot go to two connectors
    assert ins.set_value("type", "M8")
    assert [window.store.doc.connectors[c]["type"] for c in ("J1", "J2")] == ["M8", "M8"]
    assert window.store.undo_stack.count() == 1
    window.store.select(["pin:J1:1", "pin:J2:3"])
    assert ins.title.text() == S.INSPECTOR_PINS.format(n=2)
    assert ins.set_value("role", "power")
    meta = window.store.doc.meta
    assert meta.pin("J1", "1").role == meta.pin("J2", "3").role == "power"


def test_one_item_is_counted_in_the_singular_and_esc_clears_the_selection(
    qtbot: Any, window: MainWindow
) -> None:
    """UX-CANVAS-08 and -09."""
    _two(window, qtbot)
    window.store.select(["conn:J2"])
    assert window.delete_selection()
    assert window.statusBar().currentMessage() == "Deleted 1 connector."
    window.store.select(["conn:J1"])
    window.canvas.setFocus()
    qtbot.keyClick(window.canvas, Qt.Key.Key_Escape)
    assert window.store.selection == []
