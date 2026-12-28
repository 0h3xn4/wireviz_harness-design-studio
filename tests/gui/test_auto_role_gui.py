# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""REQ-GUI-19: the (auto) pin role. With a reviewed `role_map` in `config/naming.json`, the
Inspector and the Role column of the pin table show the role that the map gives a signal name,
as `return? (proposed, not stated)` (HF10-09: `return (auto)` read as a value), for a pin with
no stated role. It is a hint: nothing is written until the person types the role. EXAMPLE data
only."""

from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QGuiApplication, QKeyEvent, QKeySequence
from PySide6.QtWidgets import QLineEdit

from hds.gui import strings as S
from hds.gui.commands import DocStore, pin_id
from hds.gui.inspector import Inspector
from hds.gui.main_window import MainWindow
from hds.gui.pin_table import PinTableDialog, pin_table_columns
from hds.yaml_writer import HarnessDoc

TABLE = {"*_RTN": "return", "PWR_*": "power"}
ROLE = 1 + [c.key for c in pin_table_columns()].index("role")


def _harness(doc: HarnessDoc) -> None:
    doc.add_connector("J1", "3")
    doc.set_signal("J1", "1", "PWR_EX")
    doc.set_signal("J1", "2", "PWR_EX_RTN")  # two patterns, two roles: no guess
    doc.set_signal("J1", "3", "CAN_RTN")


def _role_line(inspector: Inspector) -> QLineEdit:
    line = inspector.editors["role"]
    assert isinstance(line, QLineEdit)
    return line


def test_the_inspector_shows_the_role_as_auto(store: DocStore) -> None:
    store.apply("set-up", _harness)
    inspector = Inspector(store, roles=lambda: TABLE)
    store.select([pin_id("J1", "1")])
    line = _role_line(inspector)
    assert line.text() == "" and line.placeholderText() == "power? (proposed, not stated)"
    assert line.toolTip() == S.AUTO_ROLE_TIP
    assert store.doc.meta.pin("J1", "1").role is None  # not written
    store.select([pin_id("J1", "2")])
    assert _role_line(inspector).placeholderText() == S.NOT_GIVEN
    store.select([pin_id("J1", "3")])
    assert _role_line(inspector).placeholderText() == "return? (proposed, not stated)"
    assert inspector.set_value("role", "shield")  # the person states a role
    assert store.doc.meta.pin("J1", "3").role == "shield"
    assert _role_line(inspector).text() == "shield"


def test_no_role_map_shows_no_auto_role(store: DocStore) -> None:
    store.apply("set-up", _harness)
    inspector = Inspector(store)
    store.select([pin_id("J1", "1")])
    assert _role_line(inspector).placeholderText() == S.NOT_GIVEN


def test_the_pin_table_shows_the_role_as_a_hint(qtbot: object, store: DocStore) -> None:
    store.apply("set-up", _harness)
    d = PinTableDialog(store, "J1", roles=lambda: TABLE)
    qtbot.addWidget(d)  # type: ignore[attr-defined]
    m = d.model
    cell = m.index(0, ROLE)
    assert m.data(cell, Qt.ItemDataRole.DisplayRole) == "power? (proposed, not stated)"
    assert m.data(cell, Qt.ItemDataRole.EditRole) == ""  # an edit starts empty
    assert m.data(cell, Qt.ItemDataRole.ToolTipRole) == S.AUTO_ROLE_TIP
    assert m.data(cell, Qt.ItemDataRole.ForegroundRole) is not None
    assert m.data(m.index(1, ROLE), Qt.ItemDataRole.DisplayRole) == ""
    assert m.text(0, ROLE) == ""
    d.table.setCurrentIndex(cell)  # a copy takes the value, never the hint
    QGuiApplication.clipboard().setText("x")
    d.table.keyPressEvent(_copy_key())
    assert QGuiApplication.clipboard().text() == ""
    assert d.edit_cell(0, ROLE, "power")  # the person states it
    assert store.doc.meta.pin("J1", "1").role == "power"
    assert m.data(cell, Qt.ItemDataRole.DisplayRole) == "power"
    assert m.data(cell, Qt.ItemDataRole.ForegroundRole) is None
    store.undo_stack.undo()
    assert m.data(cell, Qt.ItemDataRole.DisplayRole) == "power? (proposed, not stated)"


def _copy_key() -> QKeyEvent:
    seq = QKeySequence(QKeySequence.StandardKey.Copy)[0]
    return QKeyEvent(QEvent.Type.KeyPress, seq.key(), seq.keyboardModifiers())


def test_the_window_reads_the_reviewed_role_map(window: MainWindow, tmp_path: Path) -> None:
    folder = tmp_path / "config"
    folder.mkdir()
    naming = {"placeholder": True, "role_map": TABLE}
    (folder / "naming.json").write_text(json.dumps(naming), encoding="utf-8")
    window.set_config_dir(folder)
    assert window.roles == {}  # a placeholder: nobody reviewed it
    naming["placeholder"] = False
    (folder / "naming.json").write_text(json.dumps(naming), encoding="utf-8")
    window.set_config_dir(folder)
    assert window.roles == TABLE
    window.store.apply("set-up", _harness)
    window.store.select([pin_id("J1", "3")])
    assert window.inspector.auto_role() == "return"
    dialog = window.show_pin_table("J1")
    assert dialog.model.data(dialog.model.index(2, ROLE)) == "return? (proposed, not stated)"
