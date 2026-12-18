# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""HF4-17 in the Workbench: the change list of Diagram > Import list… names the harness that
builds a link the import moves to other blocks.

All values are EXAMPLE data (the flatsat example), not a real design."""

from __future__ import annotations

import csv
import io
import shutil
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from hds.block_import import ListImport
from hds.block_outputs import write_list
from hds.example_copy import EXAMPLES
from hds.gui.block_editor import BlockEditor


def test_the_import_window_names_the_harness_of_a_moved_link(
    tmp_path: Path, qtbot: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "flatsat"
    shutil.copytree(EXAMPLES / "flatsat", folder)
    window = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    window.load()
    QApplication.processEvents()
    path = write_list(window.diagram, tmp_path / "list.csv")
    rows = list(csv.reader(io.StringIO(path.read_text(encoding="utf-8"))))
    head = rows[0]
    next(r for r in rows if r[0] == "IF-8")[head.index("To")] = "Trx"
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerows(rows)
    path.write_text(buf.getvalue(), encoding="utf-8")
    shown: list[ListImport] = []

    def ask(plan):  # type: ignore[no-untyped-def]
        shown.append(plan(False))
        return None

    monkeypatch.setattr(window, "ask_import_list", ask)
    assert not window.import_list(path)
    text = "\n".join(shown[0].lines())
    assert "built by W105" in text and "no longer matches the plan" in text
    assert "check: Trx is added, but the diagram has TRX" in text
