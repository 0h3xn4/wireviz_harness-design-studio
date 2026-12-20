# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The System tab canvas keeps the line labels off the blocks, as the exported pictures do
(tests/test_block_labels.py): in the flatsat example "Battery line: W202" covered BOB and
BATSIM."""

from __future__ import annotations

import shutil
from pathlib import Path

from PySide6.QtWidgets import QApplication, QGraphicsPathItem

from hds.gui.block_canvas_items import KEY, TextItem
from hds.gui.block_editor import BlockEditor
from hds.gui.block_editor_base import ALL

EXAMPLES = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples"


def test_no_line_label_covers_a_block_on_the_canvas(tmp_path: Path, qtbot: object) -> None:
    folder = tmp_path / "flatsat"
    shutil.copytree(EXAMPLES / "flatsat", folder)
    editor = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(editor)  # type: ignore[attr-defined]
    editor.load()
    editor.resize(1280, 736)
    editor.show()
    names = {i.label for i in editor.diagram.interfaces}
    for index in (editor.show_model.findData(None), editor.show_model.findData(ALL)):
        editor.show_model.setCurrentIndex(index)
        QApplication.processEvents()
        items = editor.canvas.scene().items()
        blocks = [
            i
            for i in items
            if isinstance(i, QGraphicsPathItem) and str(i.data(KEY) or "").startswith("block:")
        ]
        labels = [
            i
            for i in items
            if isinstance(i, TextItem)
            and str(i.data(KEY) or "").startswith("interface:")
            and i.text.split(": ")[0] in names
        ]
        assert any(i.text.startswith("Battery line") for i in labels)
        for label in labels:
            box = label.sceneBoundingRect()
            hit = [str(b.data(KEY)) for b in blocks if b.sceneBoundingRect().intersects(box)]
            assert hit == [], (label.text, hit)
