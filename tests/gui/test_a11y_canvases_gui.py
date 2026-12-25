# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Screen reader announcements and the System canvas by keyboard (accessibility audit R112, fix
batch A3).

- A11Y-03 (R-A11Y-03): the System canvas names the selection in its accessible description and
  sends DescriptionChanged; a new status bar message and a new result in a dialog's note are
  announced (politely) to a screen reader; a note of the main window is not (the canvas and the
  status bar say those).
- A11Y-05 (R-A11Y-05): Tab after the last block or link (Shift+Tab before the first) moves the
  focus on from the System canvas, as on the Harness tab; Esc, then Tab starts again; Show and
  Type of a new link are in the Diagram menu.
- A11Y-15 (R-A11Y-15): a label that a highlight leaves out stays at 2.5:1 or more.

The diagram is the small one of test_block_keys_gui (EXAMPLE data)."""

from __future__ import annotations

import types
from pathlib import Path
from typing import Any

import pytest
from conftest import make_active  # the conftest of tests/gui (its folder is on sys.path)
from PySide6.QtCore import Qt
from PySide6.QtGui import QAccessible, QAccessibleAnnouncementEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMenu, QWidget
from test_block_keys_gui import _open, folder  # noqa: F401  (the fixture of the small diagram)

from hds.gui import a11y
from hds.gui import strings as S
from hds.gui.block_canvas_items import FAINT
from hds.gui.block_editor import BlockEditor
from hds.gui.dialogs import Dialog, note_label
from hds.gui.main_window import MainWindow
from hds.gui.theme.tokens import LIGHT, contrast


def _spy(monkeypatch: pytest.MonkeyPatch, module: Any) -> list[Any]:
    sent: list[Any] = []
    spy = types.SimpleNamespace(
        Event=QAccessible.Event,
        AnnouncementPoliteness=QAccessible.AnnouncementPoliteness,
        updateAccessibility=sent.append,
    )
    monkeypatch.setattr(module, "QAccessible", spy)
    return sent


def _focus(window: BlockEditor, qtbot: Any) -> None:
    window.canvas.setFocus()
    QApplication.processEvents()
    make_active(qtbot, window)  # last: on Windows another test process may take the foreground
    window.canvas.setFocus()


# ---- A11Y-03 ------------------------------------------------------------------------------------


def test_the_system_canvas_says_what_is_selected(
    folder: Path,  # noqa: F811
    qtbot: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    window = _open(folder, qtbot)
    sent = _spy(monkeypatch, a11y)  # the canvas tells it through `a11y.say_description`
    # the description events; the Windows announcement is in test_a11ywin_gui.py (A11YWIN-01)
    monkeypatch.setattr(a11y, "sys", types.SimpleNamespace(platform="linux"))
    canvas = window.canvas
    canvas.select(["block:OBC"])
    text = canvas.accessibleDescription()
    # only the selection: the counts and keys are not read again at each step (A11Y2-01)
    assert text == S.CANVAS_SELECTED.format(what="block OBC").strip()
    assert [e.type() for e in sent] == [QAccessible.Event.DescriptionChanged]
    canvas.select(["interface:IF-1"])
    assert "link 28 V power (OBC to PCDU)" in canvas.accessibleDescription()
    canvas.select(["block:OBC", "block:PCDU"])
    assert canvas.accessibleDescription() == "2 items selected."
    canvas.select([])
    text = canvas.accessibleDescription()
    assert text.startswith("4 blocks, 1 subsystem and 1 link.") and "Tab walks" in text
    canvas.select([])  # the same text again: nothing new to say
    assert len(sent) == 4


def test_a_status_bar_message_is_announced(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent = _spy(monkeypatch, a11y)
    window.statusBar().showMessage("Export refused: the harness has errors.")
    said = [e for e in sent if isinstance(e, QAccessibleAnnouncementEvent)]
    assert [e.message() for e in said] == ["Export refused: the harness has errors."]
    assert said[0].politeness() == QAccessible.AnnouncementPoliteness.Polite
    assert window.statusBar().accessibleDescription() == "Export refused: the harness has errors."


def test_a_result_in_a_dialog_is_announced_a_note_elsewhere_is_not(
    window: MainWindow, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent = _spy(monkeypatch, a11y)
    dialog = Dialog("Export (EXAMPLE)", window)
    qtbot.addWidget(dialog)
    note = note_label()
    dialog.box.addWidget(note)
    dialog.present()
    QApplication.processEvents()
    note.setText("Wrote 7 files.")
    said = [e.message() for e in sent if isinstance(e, QAccessibleAnnouncementEvent)]
    assert said == ["Wrote 7 files."]
    host = QWidget()  # a window that is no dialog, as the main window
    qtbot.addWidget(host)
    host_note = note_label("old")
    host_note.setParent(host)
    host.show()
    QApplication.processEvents()
    sent.clear()
    host_note.setText("new")
    assert [e.type() for e in sent] == [QAccessible.Event.NameChanged]  # no announcement
    dialog.close()


# ---- A11Y-05 ------------------------------------------------------------------------------------


def test_tab_after_the_last_block_moves_on_from_the_system_canvas(
    folder: Path,  # noqa: F811
    qtbot: Any,
) -> None:
    window = _open(folder, qtbot)
    _focus(window, qtbot)
    for _ in range(5):  # the 4 blocks, then the link (HF7-11)
        QTest.keyClick(window.canvas, Qt.Key.Key_Tab)
    assert window.canvas.selected == ["interface:IF-1"] and window.canvas.hasFocus()
    make_active(qtbot, window)
    QTest.keyClick(window.canvas, Qt.Key.Key_Tab)
    QApplication.processEvents()
    assert not window.canvas.hasFocus(), "Tab kept the focus on the canvas"
    assert window.canvas.selected == ["interface:IF-1"]
    link = S.SYS_CANVAS_LINK.format(name="28 V power", a="OBC", b="PCDU")
    assert window.last_message == S.SYS_LEFT_LAST.format(name=link)
    # Esc, then Tab starts again at the first block
    _focus(window, qtbot)
    QTest.keyClick(window.canvas, Qt.Key.Key_Escape)
    QTest.keyClick(window.canvas, Qt.Key.Key_Tab)
    assert window.canvas.selected == ["block:OBC"]
    make_active(qtbot, window)
    QTest.keyClick(window.canvas, Qt.Key.Key_Backtab, Qt.KeyboardModifier.ShiftModifier)
    QApplication.processEvents()
    assert not window.canvas.hasFocus(), "Shift+Tab kept the focus on the canvas"
    assert window.last_message == S.SYS_LEFT_FIRST.format(name="OBC")


def _submenu(menu: QMenu, name: str) -> QMenu:
    for action in menu.actions():
        sub = action.menu()
        if isinstance(sub, QMenu) and sub.objectName() == name:
            return sub
    raise AssertionError(f"no submenu {name}")


def test_show_and_the_type_of_a_new_link_are_in_the_diagram_menu(
    folder: Path,  # noqa: F811
    qtbot: Any,
) -> None:
    window = _open(folder, qtbot)
    menu = QMenu()
    window.fill_menu(menu)
    show = _submenu(menu, "block_menu_show")
    show.aboutToShow.emit()
    texts = [a.text() for a in show.actions()]
    assert texts == [window.show_model.itemText(i) for i in range(window.show_model.count())]
    assert show.actions()[window.show_model.currentIndex()].isChecked()
    refreshed: list[int] = []
    window.show_model.activated.connect(refreshed.append)
    show.actions()[1].trigger()
    assert window.show_model.currentIndex() == 1 and refreshed == [1]
    kinds = _submenu(menu, "block_menu_link_type")
    kinds.aboutToShow.emit()
    last = len(kinds.actions()) - 1
    kinds.actions()[last].trigger()
    assert window.link_type.currentIndex() == last
    assert kinds.title() == S.BLK_MENU_LINK_TYPE and show.title() == S.BLK_MENU_SHOW


# ---- A11Y-15 ------------------------------------------------------------------------------------


def _over(ink: str, ground: str, alpha: float) -> str:
    a = [int(ink[i : i + 2], 16) for i in (1, 3, 5)]
    b = [int(ground[i : i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(
        f"{round(alpha * x + (1 - alpha) * y):02x}" for x, y in zip(a, b, strict=True)
    )


def test_a_faint_label_stays_readable() -> None:
    faint = _over(LIGHT["canvas.ink"], "#FFFFFF", FAINT)
    assert contrast(faint, "#FFFFFF") >= 2.5
    assert FAINT < 0.5  # still faint: a highlight must show what it keeps
