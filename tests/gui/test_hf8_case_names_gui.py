# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The Workbench refuses a rename to a name that differs only in case from one of the harness
(HF8-10, D4, R-HFF-59) with the words of the document, which name the name that is there; a
rename of the case of the same connector is taken."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLineEdit

from hds.gui.commands import conn_id
from hds.gui.main_window import MainWindow


def _type_id(window: MainWindow, qtbot: object, text: str) -> None:
    editor = window.inspector.editors["id"]
    assert isinstance(editor, QLineEdit)
    editor.setFocus()
    editor.selectAll()
    editor.insert(text)
    qtbot.keyClick(editor, Qt.Key.Key_Return)  # type: ignore[attr-defined]


def test_the_inspector_refuses_a_case_twin_and_names_it(
    window: MainWindow, qtbot: object, bench_yml: Path
) -> None:
    """Fails before HF8-10: J1 was renamed j2 beside J2."""
    assert window.open_file(bench_yml)
    window.store.select([conn_id("J1")])
    _type_id(window, qtbot, "j2")
    assert "J1" in window.store.doc.connectors and "j2" not in window.store.doc.connectors
    message = window.statusBar().currentMessage()
    assert "J2" in message and "only in case" in message


def test_the_inspector_takes_a_rename_of_the_case_only(
    window: MainWindow, qtbot: object, bench_yml: Path
) -> None:
    assert window.open_file(bench_yml)
    window.store.select([conn_id("J1")])
    _type_id(window, qtbot, "j1")
    assert "j1" in window.store.doc.connectors and "J1" not in window.store.doc.connectors
