# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Validation finding VAL3-13: Align left on two linked blocks in one row put them on one place,
and drawing the right-angle line between them raised IndexError in the router
(`block_outputs/routes.py`), so the change (and every later one) was not written. The line is
now drawn, the change is written, and Check warns `blocks-one-place`. The blocks are EXAMPLE
data."""

from __future__ import annotations

from pathlib import Path

import yaml
from PySide6.QtWidgets import QApplication

from hds.blocks import FILE_NAME
from hds.gui.block_editor import BlockEditor

ROW = """\
format: 1
title: One row (EXAMPLE)
lines: right-angle
blocks:
  OBC: {type: flight, models: [FM], x: 330, y: 390, width: 150, height: 70}
  TRX: {type: flight, models: [FM], x: 680, y: 390, width: 150, height: 70}
  PCDU: {type: flight, models: [FM], x: 330, y: 600, width: 150, height: 70}
interfaces:
- {id: IF-1, from: OBC, to: TRX, name: TM/TC, type: data}
- {id: IF-2, from: PCDU, to: TRX, name: 28 V, type: power}
"""


def test_align_onto_one_place_is_drawn_and_written(tmp_path: Path, qtbot: object) -> None:
    folder = tmp_path / "project"
    folder.mkdir()
    (folder / FILE_NAME).write_text(ROW, encoding="utf-8")
    editor = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(editor)  # type: ignore[attr-defined]
    editor.load()
    editor.resize(1300, 800)
    editor.show()
    QApplication.processEvents()
    editor.canvas.select(["block:OBC", "block:TRX"])
    assert editor.align("left")
    QApplication.processEvents()
    blocks = yaml.safe_load((folder / FILE_NAME).read_text(encoding="utf-8"))["blocks"]
    assert blocks["TRX"]["x"] == blocks["OBC"]["x"] == 330  # written
    assert editor.save_error is None
    assert any(p.code == "blocks-one-place" for p in editor.diagram.check())
