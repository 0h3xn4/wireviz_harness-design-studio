# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Insert subsystem… of the block diagram editor (roadmap R39, 5.3 REQ-LIB-05): the person picks
any `system.blocks.yaml` and one of its subsystems; a window lists every frame and block it adds
with the name it gets here (a name the diagram has is renamed, never merged, and every name can
be changed), the links it adds, the links to blocks outside the subsystem that it leaves out, the
requirement IDs it does not copy and what the check will say after it. Only Insert changes the
diagram: one undo step, written at once, the new items selected. The source file is only read.
The names are EXAMPLE data."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QDialogButtonBox

from hds.block_edit import placed
from hds.blocks import FILE_NAME, Diagram, load_blocks
from hds.gui import strings as S
from hds.gui.block_dialogs import InsertSubsystemDialog
from hds.gui.block_editor import BlockEditor
from hds.gui.main_window import MainWindow

TARGET = """\
format: 1
title: Mission (EXAMPLE)
subsystems:
  Avionics: {x: 0, y: 0, width: 400, height: 200}
blocks:
  OBC: {type: flight, models: [FM], subsystem: Avionics, x: 30, y: 60, width: 150, height: 60}
  PCDU: {type: flight, models: [FM], x: 500, y: 60, width: 150, height: 60}
"""

SOURCE = """\
format: 1
title: Standard EPS (EXAMPLE)
subsystems:
  EPS: {x: 0, y: 0, width: 600, height: 300}
  Batteries: {parent: EPS, x: 20, y: 40, width: 260, height: 200}
  Other: {x: 0, y: 400, width: 300, height: 200}
blocks:
  PCDU: {type: flight, models: [FM, EM], subsystem: EPS, reqs: [EPS-001], x: 350, y: 80,
    width: 150, height: 60}
  BAT1: {type: battery pack, models: [FM], subsystem: Batteries, x: 50, y: 80, width: 150,
    height: 60}
  OBC: {type: flight, models: [FM], subsystem: Other, x: 30, y: 460, width: 150, height: 60}
interfaces:
- {id: IF-1, from: BAT1, to: PCDU, name: Battery line, type: power}
- {id: IF-7, from: PCDU, to: OBC, name: 28 V power, type: power}
"""


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    out = tmp_path / "project"
    out.mkdir()
    (out / FILE_NAME).write_text(TARGET, encoding="utf-8")
    return out


@pytest.fixture
def source(tmp_path: Path) -> Path:
    path = tmp_path / "shared drive" / "eps" / FILE_NAME
    path.parent.mkdir(parents=True)
    path.write_text(SOURCE, encoding="utf-8")
    return path


def _open(folder: Path, qtbot: object, lock: bool = False) -> BlockEditor:
    window = BlockEditor(folder, lock_files=lock)
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    window.load()
    window.resize(1300, 800)
    window.show()
    QApplication.processEvents()
    return window


def _on_disk(folder: Path) -> Diagram:
    return placed(load_blocks(folder / FILE_NAME))


def _insert_button(dialog: InsertSubsystemDialog) -> object:
    return dialog.buttons.button(QDialogButtonBox.StandardButton.Ok)


def test_the_window_lists_what_it_adds_renames_and_leaves_out(
    folder: Path, source: Path, qtbot: object
) -> None:
    window = _open(folder, qtbot)
    dialog = InsertSubsystemDialog(
        window.diagram,
        load_blocks(source, window.diagram.types),
        source,
        lambda d: d.check(),
    )
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    # each subsystem of the file, nested ones too; the first is chosen
    assert [dialog.choice.itemData(i) for i in range(dialog.choice.count())] == [
        "EPS",
        "Batteries",
        "Other",
    ]
    assert dialog.subsystem() == "EPS"
    # every item with the name it gets here: PCDU is taken, so PCDU 2 (never merged)
    rows = [
        tuple(dialog.table.item(r, c).text() for c in range(4))  # type: ignore[union-attr]
        for r in range(dialog.table.rowCount())
    ]
    assert rows == [
        ("EPS", S.BLK_INSERT_KIND_SUBSYSTEM, "EPS", ""),
        ("Batteries", S.BLK_INSERT_KIND_SUBSYSTEM, "Batteries", ""),
        ("PCDU", S.BLK_INSERT_KIND_BLOCK, "PCDU 2", S.BLK_INSERT_RENAMED),
        ("BAT1", S.BLK_INSERT_KIND_BLOCK, "BAT1", ""),
    ]
    assert "IF-1 Battery line (BAT1 – PCDU)" in dialog.links.text()
    assert "IF-7 28 V power (PCDU – OBC)" in dialog.left.text()
    assert dialog.reqs.text() == S.BLK_INSERT_REQS.format(n=1)
    # what the check says after the insert: the type of BAT1 is unknown here
    assert "battery pack" in dialog.after.text() and not dialog.after.isHidden()
    assert _insert_button(dialog).isEnabled()  # type: ignore[attr-defined]
    # a name can be changed; a taken one is said and Insert goes off until it is put right
    dialog.table.item(2, 2).setText("OBC")  # type: ignore[union-attr]
    assert not _insert_button(dialog).isEnabled()  # type: ignore[attr-defined]
    assert "OBC: the diagram already has" in dialog.problem.text()
    dialog.table.item(2, 2).setText("PCDU-B")  # type: ignore[union-attr]
    assert _insert_button(dialog).isEnabled()  # type: ignore[attr-defined]
    assert dialog.renames()["PCDU"] == "PCDU-B" and dialog.problem.isHidden()
    # another subsystem: the list follows
    dialog.choice.setCurrentIndex(dialog.choice.findData("Batteries"))
    assert dialog.table.rowCount() == 2 and dialog.left.text().count("IF-1") == 1


def test_insert_is_one_undo_step_written_at_once_and_reads_the_source_only(
    folder: Path, source: Path, qtbot: object
) -> None:
    window = _open(folder, qtbot)
    before = source.read_bytes()
    window.ask_subsystem_file = lambda: source  # type: ignore[method-assign]
    asked: list[str] = []

    def answer(path: Path, diagram: Diagram) -> tuple[str, dict[str, str]]:
        asked.append(str(path))
        return "EPS", {"PCDU": "PCDU-B"}

    window.ask_insert = answer  # type: ignore[method-assign]
    # in Add of the Diagram menu and in the menu of empty ground
    assert window.actions_["insert_subsystem"] in window.add_menu.actions()
    assert window.actions_["insert_subsystem"] in window.canvas.ground_actions
    assert window.insert_subsystem() == ["EPS", "Batteries", "PCDU-B", "BAT1"]
    assert asked == [str(source)]
    d = window.diagram
    assert d.block("PCDU-B").subsystem == "EPS" and d.block("PCDU") is not None  # type: ignore[union-attr]
    assert d.interface("IF-1").ends == ("BAT1", "PCDU-B")  # type: ignore[union-attr]
    assert d.block("PCDU-B").reqs == ()  # type: ignore[union-attr]
    assert window.canvas.selected == [
        "subsystem:EPS",
        "subsystem:Batteries",
        "block:PCDU-B",
        "block:BAT1",
    ]
    assert window.last_message == S.BLK_INSERTED.format(
        subsystem="EPS", path=source, blocks=2, links=1
    )
    assert not window.is_modified() and _on_disk(folder) == window.diagram
    assert window.undo_stack.undoText() == S.BLK_UNDO_INSERT.format(subsystem="EPS")
    assert source.read_bytes() == before  # the source is only read
    window.undo_stack.undo()
    assert window.diagram.subsystem("EPS") is None and _on_disk(folder) == window.diagram
    # Cancel of the file or of the window adds nothing
    window.ask_insert = lambda _p, _d: None  # type: ignore[method-assign]
    assert window.insert_subsystem() == [] and window.diagram.subsystem("EPS") is None
    window.ask_subsystem_file = lambda: None  # type: ignore[method-assign]
    assert window.insert_subsystem() == []


def test_a_file_that_cannot_be_used_says_why(folder: Path, tmp_path: Path, qtbot: object) -> None:
    window = _open(folder, qtbot)
    bad = tmp_path / "bad.blocks.yaml"
    bad.write_text("format: 1\nblocks: [", encoding="utf-8")
    assert window.insert_subsystem(bad) == []
    assert window.last_message.startswith(S.BLK_INSERT_UNREADABLE.split("{")[0])
    plain = tmp_path / "plain" / FILE_NAME
    plain.parent.mkdir()
    plain.write_text("format: 1\nblocks: {A: {type: flight}}\n", encoding="utf-8")
    assert window.insert_subsystem(plain) == []
    assert window.last_message == S.BLK_INSERT_NO_SUBSYSTEM.format(path=plain)


def test_a_read_only_diagram_inserts_nothing(folder: Path, source: Path, qtbot: object) -> None:
    first = _open(folder, qtbot, lock=True)
    second = _open(folder, qtbot, lock=True)
    assert second.read_only
    second.ask_insert = lambda _p, _d: ("EPS", {})  # type: ignore[method-assign]
    assert second.insert_subsystem(source) == []
    assert _on_disk(folder).subsystem("EPS") is None
    second.close_editor()
    first.close_editor()


def test_ctrl_z_of_the_main_window_takes_the_insert_away(
    folder: Path, source: Path, qtbot: object
) -> None:
    main = MainWindow()
    qtbot.addWidget(main)  # type: ignore[attr-defined]
    editor = main.show_block_diagram(folder)
    assert editor is not None
    editor.ask_insert = lambda _p, _d: ("Batteries", {})  # type: ignore[method-assign]
    assert editor.insert_subsystem(source) == ["Batteries", "BAT1"]
    main.undo()
    assert editor.diagram.subsystem("Batteries") is None
    assert _on_disk(folder).subsystem("Batteries") is None
