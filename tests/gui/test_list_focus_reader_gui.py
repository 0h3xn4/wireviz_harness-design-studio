# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R-A11Y-112: on Tab into a list a screen reader reads the current row, in every window.

Qt tells a screen reader the current cell of a list only when it changes while the list has the
focus. On Tab into a tree with sections Orca read the first line instead: "Findings (0)
expanded, not selected" in Check ECSS rules while a waived finding was current, "Part A: the
Workbench collapsed" in the contents of the User manual while another page was. PR 845 fixed
that for Pins of a link and Pins of a device; the style now does it for every list. The fix
calls the cell report of Qt (`currentChanged` of the view) once the list has the focus, so the
current row, the selection and the program's own signals stay as they were."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from PySide6.QtCore import QModelIndex, Qt
from PySide6.QtWidgets import (
    QApplication,
    QLineEdit,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from hds.gui.check_dialog import CheckDialog
from hds.gui.commands import DocStore
from hds.gui.manual_window import ManualWindow

Told = list[tuple[QModelIndex, QModelIndex]]


@pytest.fixture
def told(monkeypatch: pytest.MonkeyPatch) -> Told:
    """The cell reports of every QTreeWidget: (current, previous)."""
    seen: Told = []
    real = QTreeWidget.currentChanged

    def spy(view: QTreeWidget, current: QModelIndex, previous: QModelIndex) -> None:
        seen.append((QModelIndex(current), QModelIndex(previous)))
        real(view, current, previous)

    monkeypatch.setattr(QTreeWidget, "currentChanged", spy)
    return seen


def _form(qtbot: Any) -> tuple[QWidget, QLineEdit, QTreeWidget, QTreeWidgetItem]:
    """A field and a tree of two sections below it; the second row of the second section is
    current and chosen."""
    form = QWidget()
    qtbot.addWidget(form)
    box = QVBoxLayout(form)
    field = QLineEdit()
    tree = QTreeWidget()
    tree.setColumnCount(2)
    for name in ("Errors (0)", "Waived (2)"):
        head = QTreeWidgetItem([name])
        tree.addTopLevelItem(head)
        head.addChildren([QTreeWidgetItem([f"{name} row {k}", "S1"]) for k in (1, 2)])
    tree.expandAll()
    box.addWidget(field)
    box.addWidget(tree)
    second = tree.topLevelItem(1)
    assert second is not None
    row = second.child(1)
    assert row is not None
    tree.setCurrentItem(row)
    form.show()
    qtbot.waitExposed(form)
    form.activateWindow()
    field.setFocus()
    qtbot.waitUntil(field.hasFocus)
    return form, field, tree, row


def test_tab_into_a_tree_tells_the_reader_the_current_row(qtbot: Any, told: Told) -> None:
    _form_, _field, tree, row = _form(qtbot)
    changed: list[object] = []
    tree.currentItemChanged.connect(lambda item, _old: changed.append(item))
    told.clear()
    tree.setFocus(Qt.FocusReason.TabFocusReason)
    qtbot.waitUntil(lambda: told != [])
    current, previous = told[-1]
    assert current == tree.indexFromItem(row) and not previous.isValid()
    assert tree.currentItem() is row and tree.selectedItems() == [row]
    assert changed == []  # no handler of a changed row runs again (another device's pins…)


def test_a_click_into_the_tree_is_left_to_qt(qtbot: Any, told: Told) -> None:
    """The click sets the row itself, and Qt tells the reader that one."""
    _form_, field, tree, _row = _form(qtbot)
    told.clear()
    tree.setFocus(Qt.FocusReason.MouseFocusReason)
    qtbot.waitUntil(tree.hasFocus)
    QApplication.processEvents()  # a report would come on the next turn of the event loop
    QApplication.processEvents()
    assert told == []
    field.setFocus(Qt.FocusReason.TabFocusReason)
    qtbot.waitUntil(field.hasFocus)
    QApplication.processEvents()
    QApplication.processEvents()
    assert told == []  # nor when the focus leaves


def test_check_ecss_rules_reads_the_waived_finding_on_tab(qtbot: Any, told: Told) -> None:
    finding = SimpleNamespace(
        rule_id="wire-signal-mismatch",
        severity="warning",
        target="S1",
        message="the sense line is joined to +SA",
        requirement="EXAMPLE",
    )
    report = SimpleNamespace(findings=[], waived=[finding], not_checked=[])
    d = CheckDialog(DocStore())
    qtbot.addWidget(d)
    d.show()
    qtbot.waitExposed(d)
    d._fill(report)
    groups = [d.tree.topLevelItem(i) for i in range(d.tree.topLevelItemCount())]
    leaf = next(g.child(0) for g in groups if g is not None and g.childCount())
    assert leaf is not None and leaf.parent() is not d.tree.topLevelItem(0)  # not the first
    d.tree.setCurrentItem(leaf)
    d.activateWindow()
    told.clear()
    d.tree.setFocus(Qt.FocusReason.TabFocusReason)
    qtbot.waitUntil(lambda: told != [])
    assert told[-1][0] == d.tree.indexFromItem(leaf)


def test_the_manual_contents_read_the_open_page_on_tab(qtbot: Any, told: Told) -> None:
    w = ManualWindow()
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    tree = w.contents
    page = tree.topLevelItem(3)
    assert page is not None
    tree.setCurrentItem(page)
    w.activateWindow()
    told.clear()
    tree.setFocus(Qt.FocusReason.TabFocusReason)
    qtbot.waitUntil(lambda: told != [])
    assert told[-1][0] == tree.indexFromItem(page)
