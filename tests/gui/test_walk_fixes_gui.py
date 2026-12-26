# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The findings of the first-time user walk (R189, WALK-01 to WALK-11, A11Y-100): the first-start
instruction is shown whole, new blocks never cover each other, a link name typed after a refused
link or into the Requirement ID of several items changes nothing, the library chosen in the
Devices window can become that of the project, a config folder next to the harness is named,
the System-tab Check speaks a summary, and small words and outcome lines."""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import make_active  # the conftest of tests/gui (its folder is on sys.path)
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog

from hds.blocks import FILE_NAME, Box, Diagram, load_blocks
from hds.gui import strings as S
from hds.gui import window_base
from hds.gui.block_editor import BlockEditor
from hds.gui.main_window import MainWindow

SMALL = """\
format: 1
title: Small (EXAMPLE)
subsystems:
  Avionics: {x: 0, y: 0, width: 400, height: 200}
blocks:
  OBC: {type: flight, models: [FM], subsystem: Avionics, x: 30, y: 60, width: 150, height: 60}
  PCDU: {type: flight, models: [FM], x: 600, y: 60, width: 150, height: 60}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power}
"""

EMPTY = "format: 1\ntitle: New (EXAMPLE)\n"


def _project(tmp_path: Path, text: str = SMALL) -> Path:
    out = tmp_path / "project"
    out.mkdir()
    (out / FILE_NAME).write_text(text, encoding="utf-8")
    return out


def _open(folder: Path, qtbot: object) -> BlockEditor:
    window = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    window.load()
    window.resize(1300, 800)
    window.show()
    QApplication.processEvents()
    return window


def _focus_canvas(window: BlockEditor, qtbot: object) -> None:
    make_active(qtbot, window)
    window.canvas.setFocus()
    QApplication.processEvents()


def _boxes(d: Diagram) -> dict[str, Box]:
    return {b.name: b.box for b in d.blocks if b.box is not None}


def _overlap(a: Box, b: Box) -> bool:
    return (
        a.x < b.x + b.width
        and b.x < a.x + a.width
        and a.y < b.y + b.height
        and b.y < a.y + a.height
    )


# ---- R-WALK-01: the first-start instruction is shown whole ----------------------------------
@pytest.mark.parametrize("size", [(1280, 800), (1600, 900), (1024, 700)])
def test_the_first_start_instruction_has_the_height_of_its_text(
    window: MainWindow, size: tuple[int, int]
) -> None:
    window.resize(*size)
    QApplication.processEvents()
    intro = window.start_card.intro
    assert intro.isVisibleTo(window) and intro.text() == S.START_FIRST
    assert intro.height() >= intro.heightForWidth(intro.width())
    # two lines at the width of the card, not one line cut off
    assert intro.height() > intro.fontMetrics().height() * 1.5


# ---- R-WALK-12: Block diagram… does not start in the working folder ---------------------------
def test_the_project_folder_dialog_starts_where_open_starts(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    docs = tmp_path / "Documents"
    docs.mkdir()
    monkeypatch.setattr(window_base, "documents_folder", lambda: docs)
    monkeypatch.chdir(tmp_path)
    seen: list[str] = []

    def chosen(_parent: object, _title: str, start: str) -> str:
        seen.append(start)
        return ""

    monkeypatch.setattr(QFileDialog, "getExistingDirectory", chosen)
    assert window.ask_project_folder() is None
    assert seen == [str(window.start_folder())]
    assert Path(seen[0]) != Path.cwd()


# ---- R-WALK-02: blocks added by keyboard never cover each other --------------------------------
def test_blocks_added_one_after_another_make_a_row(tmp_path: Path, qtbot: object) -> None:
    folder = _project(tmp_path, EMPTY)
    window = _open(folder, qtbot)
    names = []
    for _ in range(5):
        name = window.add_block(window.first_type())
        assert name is not None
        names.append(name)
    boxes = _boxes(window.diagram)
    assert len(boxes) == 5
    for i, a in enumerate(names):
        for b in names[i + 1 :]:
            assert not _overlap(boxes[a], boxes[b]), (a, b)
    # each next to the one before, to its right, while it is in view: a row
    for a, b in zip(names[:3], names[1:3], strict=False):
        assert boxes[b].x > boxes[a].x and boxes[b].y == boxes[a].y
    view = window.canvas.mapToScene(window.canvas.viewport().rect()).boundingRect()
    assert view.contains(*boxes[names[-1]].centre)  # past the edge: the next row, in view
    # and the same in the file
    on_disk = {b.name: b.box for b in load_blocks(folder / FILE_NAME).blocks}
    assert set(on_disk) == set(names)


def test_a_new_block_takes_no_place_in_a_frame_that_does_not_hold_it(
    tmp_path: Path, qtbot: object
) -> None:
    folder = _project(tmp_path)
    window = _open(folder, qtbot)
    window.canvas.select(["block:PCDU"])
    name = window.add_block(window.first_type())
    assert name is not None
    d = window.diagram
    new = d.block(name)
    assert new is not None and new.box is not None and new.subsystem is None
    frame = d.subsystem("Avionics")
    assert frame is not None and frame.box is not None
    for other in d.blocks:
        if other.name != name and other.box is not None:
            assert not _overlap(new.box, other.box), other.name
    assert not _overlap(new.box, frame.box)
    # next to the block in a frame: in its frame, and the frame holds it
    window.canvas.select(["block:OBC"])
    inner = window.add_block(window.first_type())
    assert inner is not None
    assert window.diagram.block(inner).subsystem == "Avionics"  # type: ignore[union-attr]


# ---- R-WALK-03: a name typed after a refused link makes no block --------------------------------
def test_text_typed_after_a_refused_link_is_not_a_command(tmp_path: Path, qtbot: object) -> None:
    folder = _project(tmp_path)
    window = _open(folder, qtbot)
    window.canvas.select(["block:PCDU"])  # one block only: the link is refused
    _focus_canvas(window, qtbot)
    QTest.keyClick(
        window.canvas,
        Qt.Key.Key_L,
        Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier,
    )
    assert window.last_message == S.BLK_LINK_SELECTED_WHY.format(selected="1 block")
    before = [b.name for b in window.diagram.blocks]
    QTest.keyClicks(window.canvas, "Bench power")
    assert [b.name for b in window.diagram.blocks] == before  # B added no block
    assert window.last_message == S.BLK_TYPED_NOT_LINKED
    assert window.undo_stack.count() == 0
    # another key ends the guard: B adds a block again
    QTest.keyClick(window.canvas, Qt.Key.Key_Escape)
    QTest.keyClick(window.canvas, Qt.Key.Key_B)
    assert len(window.diagram.blocks) == len(before) + 1


def test_enter_in_the_requirement_id_of_several_items_adds_nothing(
    tmp_path: Path, qtbot: object
) -> None:
    folder = _project(tmp_path)
    window = _open(folder, qtbot)
    window.canvas.select(["block:PCDU", "interface:IF-1"])
    page = window.properties.several_page
    page.req_id.setText("28V PL")
    QTest.keyClick(page.req_id, Qt.Key.Key_Return)
    assert window.diagram.block("PCDU").reqs == ()  # type: ignore[union-attr]
    assert window.diagram.interface("IF-1").reqs == ()  # type: ignore[union-attr]
    assert window.last_message == S.MULTI_REQ_ENTER.format(ids="28V PL", n=2)
    assert page.req_id.text() == "28V PL"  # kept, for the button
    page.req_add.click()
    assert window.diagram.block("PCDU").reqs == ("28V PL",)  # type: ignore[union-attr]
