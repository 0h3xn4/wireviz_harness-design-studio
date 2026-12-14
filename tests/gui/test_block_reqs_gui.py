# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Roadmap R27 in the block diagram editor: the Properties of a block and of an interface have
the field Requirements (the IDs with a comma between them); a change is one undo step, a refused
list changes nothing, and Check warns about an ID that config/requirements.csv does not list.
EXAMPLE data only."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from hds.blocks import FILE_NAME, load_blocks
from hds.gui.block_window import BlockWindow

SMALL = """\
format: 1
title: Small (EXAMPLE)
blocks:
  OBC: {type: flight, models: [FM], x: 30, y: 60, width: 150, height: 60}
  PCDU: {type: flight, models: [FM], x: 600, y: 60, width: 150, height: 60}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power, reqs: [REQ-PWR-010]}
"""


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    out = tmp_path / "project"
    out.mkdir()
    (out / FILE_NAME).write_text(SMALL, encoding="utf-8")
    (out / "config").mkdir()
    (out / "config" / "requirements.csv").write_text(
        "id,title\nREQ-PWR-010,Power (EXAMPLE)\nREQ-OBC-001,OBC (EXAMPLE)\n", encoding="utf-8"
    )
    return out


def _open(folder: Path, qtbot: object) -> BlockWindow:
    window = BlockWindow(folder, lock_files=False)
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    window.ask_unsaved = lambda: "discard"  # type: ignore[method-assign]
    window.load()
    window.show()
    QApplication.processEvents()
    return window


def test_the_properties_edit_the_requirement_ids(folder: Path, qtbot: object) -> None:
    window = _open(folder, qtbot)
    props = window.properties
    window.canvas.select(["interface:IF-1"])
    assert props.if_reqs.text() == "REQ-PWR-010"
    props.if_reqs.setText("REQ-PWR-010, REQ-PWR-011")
    props.if_reqs.editingFinished.emit()
    iface = window.diagram.interface("IF-1")
    assert iface is not None and iface.reqs == ("REQ-PWR-010", "REQ-PWR-011")
    window.canvas.select(["block:OBC"])
    assert props.block_reqs.text() == ""
    props.block_reqs.setText(" REQ-OBC-001 ,")
    props.block_reqs.editingFinished.emit()
    assert window.diagram.block("OBC").reqs == ("REQ-OBC-001",)  # type: ignore[union-attr]
    assert props.block_reqs.text() == "REQ-OBC-001"
    # each change is one undo step
    window.undo_stack.undo()
    assert window.diagram.block("OBC").reqs == ()  # type: ignore[union-attr]
    window.undo_stack.redo()
    # a refused list changes nothing and the status bar says why
    steps = window.undo_stack.count()
    props.block_reqs.setText("REQ-OBC-001, REQ-OBC-001")
    props.block_reqs.editingFinished.emit()
    assert window.undo_stack.count() == steps
    assert window.diagram.block("OBC").reqs == ("REQ-OBC-001",)  # type: ignore[union-attr]
    assert props.block_reqs.text() == "REQ-OBC-001"
    assert "in the list twice" in window.statusBar().currentMessage()
    # an empty field takes the IDs away; Save writes the file
    props.block_reqs.setText("")
    props.block_reqs.editingFinished.emit()
    assert window.diagram.block("OBC").reqs == ()  # type: ignore[union-attr]
    assert window.save()
    saved = load_blocks(folder / FILE_NAME)
    assert saved.interface("IF-1").reqs == ("REQ-PWR-010", "REQ-PWR-011")  # type: ignore[union-attr]
    assert saved.block("OBC").reqs == ()  # type: ignore[union-attr]


def test_check_warns_about_an_unknown_requirement_id(folder: Path, qtbot: object) -> None:
    window = _open(folder, qtbot)
    assert "req-unknown" not in window.check_text()
    window.canvas.select(["interface:IF-1"])
    window.properties.if_reqs.setText("REQ-PWR-010, REQ-XXX-999")
    window.properties.if_reqs.editingFinished.emit()
    text = window.check_text()
    assert "WARNING req-unknown IF-1: the interface names the requirement ID REQ-XXX-999" in text
