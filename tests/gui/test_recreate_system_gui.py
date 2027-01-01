# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The System tab from a blank project (recreate-from-blank audit, batch D): a link's id can be
given and corrected (REC-09), a new frame that lands inside another one says so (REC-13), and a
shipped type renamed and renamed back is shown again (REC-14)."""

from __future__ import annotations

from pathlib import Path

import yaml
from PySide6.QtWidgets import QApplication

from hds.blocks import FILE_NAME
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.main_window import MainWindow


def pe() -> None:
    QApplication.processEvents()


def type_in(edit, text: str) -> None:  # type: ignore[no-untyped-def]
    edit.setText(text)
    edit.editingFinished.emit()
    pe()


def blank(window: MainWindow, tmp_path: Path) -> tuple[BlockEditor, Path]:
    folder = tmp_path / "blank"
    folder.mkdir()
    editor = window.create_project_diagram(folder)
    assert editor is not None
    return editor, folder


def data(folder: Path) -> dict:  # type: ignore[type-arg]
    return yaml.safe_load((folder / FILE_NAME).read_text("utf-8"))


# ---- REC-13 -----------------------------------------------------------------------------------
def test_a_new_frame_inside_another_one_says_so(window: MainWindow, tmp_path: Path) -> None:
    """A second frame added with nothing selected lands in the frame under the middle of the
    view; the status bar names that frame and the way to the top of the diagram."""
    e, folder = blank(window, tmp_path)
    e.canvas.select([])
    e.actions_["add_subsystem"].trigger()
    pe()
    type_in(e.properties.sub_name, "Payload")
    e.canvas.select([])
    pe()
    e.actions_["add_subsystem"].trigger()
    pe()
    assert data(folder)["subsystems"]["Subsystem"]["parent"] == "Payload"
    assert e.last_message == S.BLK_FRAME_INSIDE.format(name="Subsystem", parent="Payload")
    assert S.BLK_TOP in e.last_message and S.BLK_PARENT in e.last_message
    # the way the message names: Inside = (top of the diagram)
    combo = e.properties.sub_parent
    combo.setCurrentIndex(combo.findData(None))
    combo.activated.emit(combo.currentIndex())
    pe()
    assert "parent" not in data(folder)["subsystems"]["Subsystem"]


def test_a_frame_at_the_top_or_round_the_selection_says_nothing_more(
    window: MainWindow, tmp_path: Path
) -> None:
    e, _folder = blank(window, tmp_path)
    e.canvas.select([])
    e.actions_["add_subsystem"].trigger()
    pe()
    assert "inside" not in e.last_message
    # a frame round the selected frame holds it, as asked: no note
    e.canvas.select(["subsystem:Subsystem"])
    pe()
    e.actions_["add_subsystem"].trigger()
    pe()
    assert e.diagram.subsystem("Subsystem").parent == "Subsystem 2"  # type: ignore[union-attr]
    assert "inside" not in e.last_message
