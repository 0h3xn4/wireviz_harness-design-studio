# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Dialogs, menus and focus order by keyboard and screen reader (accessibility audit R112, fix
batches A5 and A6).

- A11Y-09 (R-A11Y-09, decision D2): Enter presses the focused button of a dialog; Enter in a
  field presses none; a text window closes on Enter.
- A11Y-11 (R-A11Y-11, decision D3): the menus of the menu bar have different Alt letters (the
  Diagram menu is Alt+G).
- A11Y-12 (R-A11Y-12): Tab goes down the System Properties from top to bottom, also through the
  model ticks; the Show box comes before the canvas.
- A11Y-13 (R-A11Y-13): typing the start of an item in an open menu goes to it.
- A11Y-14 (R-A11Y-14): a refused field value shows a warning sign besides the red frame, and the
  reason is the field's accessible description.
- A11Y-18 (R-A11Y-18): the Types window draws the line of an interface type and names the types
  it would look like for a red-green colour blind reader.
- A11Y-19 (R-A11Y-19): a row of the Check window reads as one sentence.

All names and values are EXAMPLE data (the flatsat example, invented harnesses)."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from conftest import make_active  # the conftest of tests/gui (its folder is on sys.path)
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QFormLayout,
    QLineEdit,
    QMenu,
    QPushButton,
    QTreeWidgetItem,
    QWidget,
)
from test_check_groups_gui import _harness

from hds.example_copy import EXAMPLES
from hds.gui import strings as S
from hds.gui.block_fields import FieldRows
from hds.gui.dialogs import Dialog, _button_row
from hds.gui.main_window import MainWindow
from hds.gui.theme.vision import de2000, red_green_distance, seen
from hds.gui.types_dialog import EntryDialog
from hds.vocabulary import FieldDef, InterfaceType

# ---- A11Y-09: Enter in a dialog ------------------------------------------------------------------


def test_enter_presses_the_focused_button_not_from_a_field(qtbot: Any) -> None:
    dialog = Dialog("Export (EXAMPLE)")
    qtbot.addWidget(dialog)
    field = QLineEdit()
    pressed: list[str] = []
    export, close = QPushButton("Export"), QPushButton("Close")
    export.clicked.connect(lambda: pressed.append("export"))
    close.clicked.connect(lambda: pressed.append("close"))
    dialog.box.addWidget(field)
    dialog.box.addLayout(_button_row(export, close))
    dialog.present()
    make_active(qtbot, dialog)
    field.setFocus()
    QTest.keyClick(field, Qt.Key.Key_Return)
    assert pressed == []  # Enter in a field presses no button: no accidental write
    export.setFocus()
    QTest.keyClick(export, Qt.Key.Key_Return)
    QTest.keyClick(export, Qt.Key.Key_Enter, Qt.KeyboardModifier.KeypadModifier)
    assert pressed == ["export", "export"]
    export.setEnabled(False)
    close.setFocus()
    QTest.keyClick(close, Qt.Key.Key_Return)
    assert pressed == ["export", "export", "close"]


def test_a_text_window_closes_on_enter(window: MainWindow, qtbot: Any) -> None:
    about = window.show_about()
    QApplication.processEvents()
    assert about.close_button.isDefault()
    make_active(qtbot, about)
    about.area.setFocus()
    QTest.keyClick(about.area, Qt.Key.Key_Return)
    QApplication.processEvents()
    assert not about.isVisible()


# ---- A11Y-11 and A11Y-13: menus ----------------------------------------------------------------


def test_the_menus_of_the_menu_bar_have_different_alt_letters(window: MainWindow) -> None:
    letters = [
        QKeySequence.mnemonic(a.text()).toString()
        for a in window.menuBar().actions()
        if a.menu() is not None
    ]
    assert len(letters) == len(set(letters)), letters
    assert QKeySequence.mnemonic(S.MENU_DIAGRAM).toString() == "Alt+G"


def test_typing_in_an_open_menu_goes_to_the_item(window: MainWindow, qtbot: Any) -> None:
    # the type-ahead of hds.gui.menu_search (HF7-12) replaced Qt's search hint: it goes to the
    # entry that starts with the letters ("Ex" to Export…, not to Open example…)
    menu = QMenu()
    qtbot.addWidget(menu)
    for text in ("Open example…", "Export…", "Exit"):
        menu.addAction(text)
    menu.popup(QPoint(10, 10))
    qtbot.waitUntil(menu.isVisible)
    QTest.keyClicks(menu, "exp")
    assert menu.activeAction() is menu.actions()[1]
    menu.close()


# ---- A11Y-12: Tab order follows the rows -------------------------------------------------------


def _chain_from(start: QWidget, inside: QWidget) -> list[QWidget]:
    out: list[QWidget] = []
    w = start
    for _ in range(400):
        if (
            inside.isAncestorOf(w)
            and w.isVisible()
            and w.isEnabled()
            and w.focusPolicy() & Qt.FocusPolicy.TabFocus
            and w not in out
        ):
            out.append(w)
        nxt = w.nextInFocusChain()
        if nxt is None or nxt is start:
            break
        w = nxt
    return out


def test_tab_goes_down_the_system_properties(window: MainWindow, tmp_path: Path) -> None:
    root = tmp_path / "flatsat"
    shutil.copytree(EXAMPLES / "flatsat", root)
    assert window.open_project(root)
    editor = window.system.editor
    assert editor is not None
    window.tabs.setCurrentWidget(window.system)
    editor.canvas.select(["block:OBC"])
    QApplication.processEvents()
    props = editor.properties
    page = props.block_name.parentWidget()
    assert page is not None
    chain = _chain_from(props.block_name, page)
    ys = [w.mapTo(page, w.rect().topLeft()).y() for w in chain]
    assert len(chain) > 5
    where = [(type(w).__name__, w.accessibleName(), y) for w, y in zip(chain, ys, strict=True)]
    assert ys == sorted(ys), where
    assert any(w in props.models.values() for w in chain)


def test_the_show_box_comes_before_the_canvas(window: MainWindow) -> None:
    bar = window.tabs.tabBar()
    w: QWidget | None = bar
    seen_filter = False
    for _ in range(200):
        assert w is not None
        w = w.nextInFocusChain()
        if w is window.show_filter:
            seen_filter = True
        if w is window.canvas:
            break
    assert seen_filter, "the canvas came before the Show box"


# ---- A11Y-14: a refused value ------------------------------------------------------------------


def test_a_refused_value_has_a_sign_and_says_why(qtbot: Any) -> None:
    host = QWidget()
    qtbot.addWidget(host)
    form = QFormLayout(host)
    anchor = QLineEdit()
    form.addRow("Notes", anchor)
    refused: list[str] = []
    rows = FieldRows(form, anchor, lambda _n, _v: None, refused.append)
    rows.show((FieldDef("power", unit="W", number=True),), (), owner="EXAMPLE")
    edit = rows.edits["power"]
    edit.setText("1,200,5")
    edit.editingFinished.emit()
    assert refused and edit.property("refused")
    assert edit.accessibleDescription() == refused[-1]
    assert len(edit.actions()) == 1  # the warning sign
    edit.setText("12")
    edit.editingFinished.emit()
    assert not edit.actions() and edit.accessibleDescription() == ""


# ---- A11Y-18: Types window ---------------------------------------------------------------------

POWER = InterfaceType(key="power", name="power (EXAMPLE)", colour="#C8102E", width=2.0, dashes=())


def test_the_types_window_names_a_look_alike_line(qtbot: Any) -> None:
    form = EntryDialog("interface_types", None, others=[POWER])
    qtbot.addWidget(form)
    assert not form.preview.pixmap().isNull()
    form.dashes_field.setText("solid")  # the dashes of power (empty: a pattern of its own)
    form.colour.setText("#1B7F3B")  # green: close to the red of power for a deutan eye
    assert form.look_alikes() == ["power (EXAMPLE)"]
    assert not form.look_alike.isHidden() and "power (EXAMPLE)" in form.look_alike.text()
    form.dashes_field.setText("6 3")  # other dashes: a colour blind reader tells them apart
    assert form.look_alikes() == [] and form.look_alike.isHidden()
    form.dashes_field.setText("solid")
    form.colour.setText("#0B6DB2")  # blue: far from red for every eye
    assert form.look_alikes() == []


def test_the_vision_helpers() -> None:
    # pairs of the test data of Sharma, Wu and Dalal (2005), as in tests/test_theme_tokens.py
    sharma = [
        ((50.0, 2.6772, -79.7751), (50.0, 0.0, -82.7485), 2.0425),
        ((50.0, 2.5, 0.0), (73.0, 25.0, -18.0), 27.1492),
        ((22.7233, 20.0904, -46.694), (23.0331, 14.973, -42.5619), 2.0373),
    ]
    for lab1, lab2, want in sharma:
        assert abs(de2000(lab1, lab2) - want) < 1e-4
    assert de2000(seen("#777777"), seen("#777777", "deutan")) < 1  # grey stays grey
    assert red_green_distance("#C8102E", "#1B7F3B") < 20
    assert red_green_distance("#C8102E", "#0B6DB2") > 20


# ---- A11Y-19: the Check window -----------------------------------------------------------------


def _rows(item: QTreeWidgetItem) -> list[QTreeWidgetItem]:
    out = []
    for i in range(item.childCount()):
        child = item.child(i)
        out += [child, *_rows(child)]
    return out


def test_a_check_row_reads_as_one_sentence(window: MainWindow, tmp_path: Path) -> None:
    assert window.open_file(_harness(tmp_path))
    dialog = window.show_check()
    role = Qt.ItemDataRole.AccessibleTextRole
    top = [dialog.tree.topLevelItem(i) for i in range(dialog.tree.topLevelItemCount())]
    rows = [r for t in top if t is not None for r in _rows(t)]
    assert rows
    for r in rows:
        spoken = str(r.data(0, role) or "")
        assert spoken.endswith(r.text(2)), spoken
        assert spoken.startswith((r.parent() or r).text(0) + ". ")
