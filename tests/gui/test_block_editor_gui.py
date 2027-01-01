# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The block diagram editor of the Workbench (roadmap R25, `hds.gui.block_editor` and
`hds.gui.block_canvas`), edited in place on the System tab: Block diagram… shows the one diagram
of the project folder; the canvas shows the drawing of `blocks export`; blocks, frames and links
are made with the mouse and the toolbar; the Properties edit names, types, models and subsystems;
every change (undo and redo too) is written at once, the first write keeps a `.bak`; lock with
Edit anyway, export and the check of the harnesses against the diagram."""

from __future__ import annotations

import shutil
from dataclasses import replace
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QGuiApplication, QUndoCommand
from PySide6.QtWidgets import QApplication, QToolButton

from hds.block_edit import placed
from hds.block_outputs import drawing, svg
from hds.blocks import FILE_NAME, RIGHT_ANGLE, Block, Diagram, load_blocks
from hds.files import lock_path
from hds.gui import strings as S
from hds.gui.block_canvas import BlockCanvas
from hds.gui.block_editor import BlockEditor
from hds.gui.main_window import MainWindow

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "src" / "hds" / "examples" / FILE_NAME
PROJECT = ROOT / "tests" / "fixtures" / "project"

SMALL = """\
format: 1
title: Small (EXAMPLE)
subsystems:
  Avionics: {x: 0, y: 0, width: 400, height: 200}
blocks:
  OBC: {type: flight, models: [FM, EM], subsystem: Avionics, x: 30, y: 60, width: 150, height: 60}
  PCDU: {type: flight, models: [FM], x: 600, y: 60, width: 150, height: 60}
  Payload: {type: flight, models: [FM], x: 600, y: 300, width: 150, height: 60}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power}
"""


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    out = tmp_path / "project"
    out.mkdir()
    (out / FILE_NAME).write_text(SMALL, encoding="utf-8")
    return out


def _place(window: BlockEditor) -> BlockEditor:
    window.resize(1300, 800)
    window.show()
    window.canvas.resetTransform()
    window.canvas.centerOn(375, 200)
    QApplication.processEvents()
    return window


def _open(folder: Path, qtbot: object, lock: bool = False) -> BlockEditor:
    window = BlockEditor(folder, lock_files=lock)
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    window.load()
    return _place(window)


def _vp(window: BlockEditor, x: float, y: float) -> QPoint:
    return window.canvas.mapFromScene(QPointF(x, y))


def _drag(
    qtbot: object, window: BlockEditor, a: tuple[float, float], b: tuple[float, float]
) -> None:
    vp = window.canvas.viewport()
    start, end = _vp(window, *a), _vp(window, *b)
    qtbot.mousePress(vp, Qt.MouseButton.LeftButton, pos=start)  # type: ignore[attr-defined]
    for i in range(1, 6):
        qtbot.mouseMove(vp, start + (end - start) * (i / 5))  # type: ignore[attr-defined]
    qtbot.mouseRelease(vp, Qt.MouseButton.LeftButton, pos=end)  # type: ignore[attr-defined]


def _on_disk(folder: Path) -> Diagram:
    return placed(load_blocks(folder / FILE_NAME))


# ---- opening -----------------------------------------------------------------------------------
def test_file_block_diagram_opens_the_diagram_of_the_folder_of_the_harness(
    tmp_path: Path, qtbot: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    shutil.copy(EXAMPLE, project / FILE_NAME)
    main = MainWindow()
    qtbot.addWidget(main)  # type: ignore[attr-defined]
    assert main.actions_["block_diagram"].text() == "Block diagram…"
    # no harness open: the person chooses the folder (Cancel: nothing opens)
    monkeypatch.setattr(main, "ask_project_folder", lambda: None)
    main.actions_["block_diagram"].trigger()
    assert main.system.folder is None and main.system.editor is None
    assert main.open_file(project / "W001.yml")
    window = main.show_block_diagram()
    assert window is not None and window is main.system.editor
    assert window.folder == project.resolve() and main.tabs.currentWidget() is main.system
    assert window.diagram == placed(load_blocks(project / FILE_NAME))
    assert not window.is_modified() and window.title.text().endswith(f"({project.resolve()})")
    assert window.counts.text().startswith(S.SYS_STATE_SAVED)
    # the diagram is edited in the tab itself: no second window, the same editor again
    assert main.show_block_diagram(project) is window
    assert main.diagram_editor() is window


def test_an_unreadable_diagram_opens_no_window(
    folder: Path, qtbot: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    (folder / FILE_NAME).write_text("format: 1\nblocks:\n  OBC: {type: [rocket]}\n", "utf-8")
    main = MainWindow()
    qtbot.addWidget(main)  # type: ignore[attr-defined]
    errors: list[str] = []
    monkeypatch.setattr(main, "show_error", errors.append)
    assert main.show_block_diagram(folder) is None
    # no error box: the System tab says why and offers to read the file again
    system = main.system
    assert errors == [] and system.editor is None
    assert system.pages.currentWidget() is system.note
    assert "blocks.OBC.type" in system.note_label.text()
    assert system.note_button.text() == S.SYS_READ_AGAIN
    (folder / FILE_NAME).write_text(SMALL, "utf-8")
    system.note_button.click()
    assert system.editor is not None and system.diagram == _on_disk(folder)
    # a folder without the file: nothing is made until the person clicks Create diagram
    blank = folder.parent / "blank"
    blank.mkdir()
    assert main.show_block_diagram(blank) is None
    assert not (blank / FILE_NAME).exists()
    assert system.note_button.text() == S.SYS_CREATE and not system.second_button.isVisible()
    system.note_button.click()
    window = system.editor
    # a new diagram draws right-angle lines
    assert window is not None and window.diagram == Diagram(lines=RIGHT_ANGLE)
    assert load_blocks(blank / FILE_NAME) == Diagram(lines=RIGHT_ANGLE)  # written at the click
    window.add_block("flight")
    assert load_blocks(blank / FILE_NAME).block("Unit") is not None  # no Save needed


def test_the_canvas_shows_the_drawing_of_blocks_export(folder: Path, qtbot: object) -> None:
    window = _open(folder, qtbot)
    keyed = [s for s in drawing(window.diagram).shapes if s.key is not None]
    canvas = window.canvas
    assert sum(len(canvas.items_of(k)) for k in {s.key for s in keyed if s.key}) == len(keyed)
    centre = canvas.items_of("block:OBC")[0].sceneBoundingRect().center()
    assert (centre.x(), centre.y()) == pytest.approx((105, 90), abs=2)
    # what is exported is what is shown
    out = window.export_picture(folder / "drawing.svg")
    assert out is not None and out.read_text(encoding="utf-8") == svg(window.diagram)
    png = window.export_picture(folder / "drawing.png")
    assert png is not None and png.read_bytes().startswith(b"\x89PNG")
    lst = window.export_list(folder / "list.csv")
    assert lst is not None and "28 V power" in lst.read_text(encoding="utf-8")


# ---- the mouse ---------------------------------------------------------------------------------
def test_click_selects_and_the_properties_follow(folder: Path, qtbot: object) -> None:
    window = _open(folder, qtbot)
    vp = window.canvas.viewport()
    qtbot.mouseClick(vp, Qt.MouseButton.LeftButton, pos=_vp(window, 675, 90))  # type: ignore[attr-defined]
    assert window.canvas.selected == ["block:PCDU"]
    props = window.properties
    assert props.pages.currentWidget() is props.block_page
    assert props.block_name.text() == "PCDU" and props.models["FM"].isChecked()
    assert "IF-1 OBC: 28 V power (power)" in props.block_links.text()
    qtbot.mouseClick(  # type: ignore[attr-defined]
        vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ControlModifier, _vp(window, 675, 330)
    )
    assert window.canvas.selected == ["block:PCDU", "block:Payload"]
    assert props.pages.currentWidget() is props.several_page
    qtbot.mouseClick(vp, Qt.MouseButton.LeftButton, pos=_vp(window, 1100, 600))  # type: ignore[attr-defined]
    assert window.canvas.selected == [] and props.pages.currentWidget() is props.diagram_page
    # a rubber band selects what lies fully inside it
    _drag(qtbot, window, (550, 20), (800, 400))
    assert set(window.canvas.selected) == {"block:PCDU", "block:Payload"}
    # the line of an interface
    window.canvas.select([])
    qtbot.mouseClick(vp, Qt.MouseButton.LeftButton, pos=_vp(window, 400, 88))  # type: ignore[attr-defined]
    assert window.canvas.selected == ["interface:IF-1"]
    assert props.pages.currentWidget() is props.if_page
    assert props.needs.text() == "FM"


def test_drag_moves_a_block_into_a_frame_in_one_undo_step(folder: Path, qtbot: object) -> None:
    window = _open(folder, qtbot)
    first = _on_disk(folder)
    _drag(qtbot, window, (675, 330), (255, 120))  # Payload into Avionics
    payload = window.diagram.block("Payload")
    assert payload is not None and payload.subsystem == "Avionics"
    assert payload.box is not None and (payload.box.x, payload.box.y) == (180, 90)
    frame = window.diagram.subsystem("Avionics")
    assert frame is not None and frame.box is not None
    assert frame.box.y + frame.box.height >= payload.box.y + payload.box.height
    # written at once, undo too
    assert _on_disk(folder) == window.diagram and not window.is_modified()
    window.undo_stack.undo()
    assert window.diagram.block("Payload").subsystem is None  # type: ignore[union-attr]
    assert _on_disk(folder) == first
    # a frame moves with what it holds
    window.undo_stack.redo()
    _drag(qtbot, window, (200, 15), (200, 515))
    assert window.diagram.block("OBC").box.y == 560  # type: ignore[union-attr]
    assert _on_disk(folder).block("OBC").box.y == 560  # type: ignore[union-attr]


def test_drag_from_the_edge_of_a_block_adds_a_typed_interface(folder: Path, qtbot: object) -> None:
    window = _open(folder, qtbot)
    window.link_type.setCurrentIndex(window.link_type.findData("rf"))
    _drag(qtbot, window, (675, 117), (675, 330))  # from the bottom edge of PCDU to Payload
    iface = window.diagram.interface("IF-2")
    assert iface is not None and iface.ends == ("PCDU", "Payload") and iface.type == "rf"
    assert window.canvas.selected == ["interface:IF-2"]
    props = window.properties
    assert props.pages.currentWidget() is props.if_page
    props.if_name.setText("S-band")
    props.if_name.editingFinished.emit()
    assert window.diagram.interface("IF-2").name == "S-band"  # type: ignore[union-attr]
    # Link mode (L): from anywhere on a block; several lines between one pair
    window.actions_["link"].setChecked(True)
    _drag(qtbot, window, (675, 90), (675, 330))
    assert window.diagram.interface("IF-3") is not None
    window.actions_["link"].setChecked(False)
    # a drag that ends on the same block adds nothing (on empty ground it adds a block with the
    # link: tests/gui/test_block_loose_end_gui.py)
    _drag(qtbot, window, (675, 117), (680, 95))
    assert len(window.diagram.interfaces) == 3
    assert len(_on_disk(folder).interfaces) == 3


def test_a_blank_folder_goes_to_a_saved_interface_with_the_mouse_alone(
    tmp_path: Path, qtbot: object
) -> None:
    """REQ-GUI-16 of 5.3: a systems engineer goes from a blank project to a connection between
    two units on the System tab alone: no harness, no connector and no device list."""
    blank = tmp_path / "blank"
    blank.mkdir()
    main = MainWindow()
    qtbot.addWidget(main)  # type: ignore[attr-defined]
    assert main.show_block_diagram(blank) is None  # nothing is made by itself
    main.system.note_button.click()  # Create diagram
    window = main.system.editor
    assert window is not None and window.diagram == Diagram(lines=RIGHT_ANGLE)
    main.resize(1300, 800)
    main.show()
    window.canvas.resetTransform()
    window.canvas.centerOn(375, 200)
    QApplication.processEvents()
    vp = window.canvas.viewport()
    for name, at in (("OBC", (150, 150)), ("Payload", (550, 150))):
        qtbot.mouseDClick(vp, Qt.MouseButton.LeftButton, pos=_vp(window, *at))  # type: ignore[attr-defined]
        window.properties.block_name.setText(name)
        window.properties.block_name.editingFinished.emit()
    assert [b.name for b in window.diagram.blocks] == ["OBC", "Payload"]
    window.link_type.setCurrentIndex(window.link_type.findData("data"))
    window.actions_["link"].setChecked(True)
    _drag(qtbot, window, (150, 150), (550, 150))
    window.actions_["link"].setChecked(False)
    window.properties.if_name.setText("RS422 data")
    window.properties.if_name.editingFinished.emit()
    saved = load_blocks(blank / FILE_NAME)  # no Save: every change is written at once
    iface = saved.interface("IF-1")
    assert iface is not None and iface.ends == ("OBC", "Payload")
    assert (iface.name, iface.type) == ("RS422 data", "data")
    # no harness was needed (the first write keeps the file as it was opened in the .bak)
    assert sorted(p.name for p in blank.iterdir() if p.suffix != ".bak") == [FILE_NAME]


def test_double_click_adds_a_block_and_the_name_field_takes_the_name(
    folder: Path, qtbot: object
) -> None:
    window = _open(folder, qtbot)
    vp = window.canvas.viewport()
    qtbot.mouseDClick(vp, Qt.MouseButton.LeftButton, pos=_vp(window, 300, 450))  # type: ignore[attr-defined]
    unit = window.diagram.block("Unit")
    assert unit is not None and unit.type == "flight" and unit.subsystem is None
    assert unit.box is not None and unit.box.centre == pytest.approx((300, 450), abs=10)
    assert unit.library is None  # a plain named box until a device is chosen
    props = window.properties
    assert window.canvas.selected == ["block:Unit"]
    props.block_name.setText("Star tracker")
    props.block_name.editingFinished.emit()
    assert window.diagram.block("Star tracker") is not None
    assert window.canvas.selected == ["block:Star tracker"]
    # a name that is taken changes nothing and the status bar tells why
    props.block_name.setText("OBC")
    props.block_name.editingFinished.emit()
    assert window.diagram.block("Star tracker") is not None
    assert "already has" in window.last_message
    assert props.block_name.text() == "Star tracker"
    # double-click inside a frame: the new block is in it
    qtbot.mouseDClick(vp, Qt.MouseButton.LeftButton, pos=_vp(window, 300, 150))  # type: ignore[attr-defined]
    assert window.diagram.block("Unit").subsystem == "Avionics"  # type: ignore[union-attr]


def test_the_resize_square_resizes_the_selected_block(folder: Path, qtbot: object) -> None:
    window = _open(folder, qtbot)
    window.canvas.select(["block:PCDU"])
    handle = window.canvas.handle_rect()
    assert handle is not None
    corner = handle.center()
    _drag(qtbot, window, (corner.x(), corner.y()), (corner.x() + 50, corner.y() + 40))
    box = window.diagram.block("PCDU").box  # type: ignore[union-attr]
    assert box is not None and (box.width, box.height) == (200, 100)


# ---- the toolbar and the Properties -------------------------------------------------------------
def test_toolbar_adds_blocks_frames_and_deletes(folder: Path, qtbot: object) -> None:
    window = _open(folder, qtbot)
    first = _on_disk(folder)
    window.actions_["add_egse"].trigger()
    window.actions_["add_egse"].trigger()
    assert window.diagram.block("EGSE") is not None and window.diagram.block("EGSE 2") is not None
    assert window.diagram.block("EGSE").box != window.diagram.block("EGSE 2").box  # type: ignore[union-attr]
    window.canvas.select(["block:PCDU", "block:Payload"])
    window.actions_["add_subsystem"].trigger()
    assert window.diagram.path("PCDU") == ("Subsystem",)
    assert window.canvas.selected == ["subsystem:Subsystem"]
    window.properties.sub_name.setText("Power")
    window.properties.sub_name.editingFinished.emit()
    assert window.diagram.path("Payload") == ("Power",)
    # Inside: Avionics
    props = window.properties
    props.sub_parent.setCurrentIndex(props.sub_parent.findData("Avionics"))
    props.sub_parent.activated.emit(props.sub_parent.currentIndex())
    assert window.diagram.path("PCDU") == ("Avionics", "Power")
    # delete a block: its interfaces go too; a frame: what it held moves up
    window.canvas.select(["block:PCDU"])
    window.actions_["delete"].trigger()
    assert window.diagram.block("PCDU") is None and window.diagram.interfaces == ()
    window.canvas.select(["subsystem:Power"])
    window.delete_selection()
    assert window.diagram.path("Payload") == ("Avionics",)
    assert window.undo_stack.count() == 7
    while window.undo_stack.canUndo():
        window.undo_stack.undo()
    assert window.diagram == first and _on_disk(folder) == first


def test_the_properties_edit_type_models_library_and_notes(folder: Path, qtbot: object) -> None:
    window = _open(folder, qtbot)
    props = window.properties
    window.canvas.select(["block:OBC"])
    props.models["QM"].click()
    assert window.diagram.block("OBC").models == ("FM", "EM", "QM")  # type: ignore[union-attr]
    props.block_type.setCurrentIndex(props.block_type.findData("egse"))
    props.block_type.activated.emit(props.block_type.currentIndex())
    obc = window.diagram.block("OBC")
    assert obc is not None and obc.type == "egse" and obc.models == ()  # an EGSE has no models
    assert not props.models["FM"].isEnabled()
    props.library.setEditText("OBC_board")
    props.library.lineEdit().editingFinished.emit()  # type: ignore[union-attr]
    props.block_notes.setText("from the ICD")
    props.block_notes.editingFinished.emit()
    obc = window.diagram.block("OBC")
    assert obc is not None and (obc.library, obc.notes) == ("OBC_board", "from the ICD")
    props.block_parent.setCurrentIndex(0)
    props.block_parent.activated.emit(0)
    assert window.diagram.block("OBC").subsystem is None  # type: ignore[union-attr]
    # the title of the diagram, when nothing is selected
    window.canvas.select([])
    props.title.setText("New title")
    props.title.editingFinished.emit()
    assert window.diagram.title == "New title" and window.title.text().startswith("New title")
    # the interface: type, notes and swapped ends
    window.canvas.select(["interface:IF-1"])
    props.if_type.setCurrentIndex(props.if_type.findData("discrete"))
    props.if_type.activated.emit(props.if_type.currentIndex())
    props.swap.click()
    iface = window.diagram.interface("IF-1")
    assert iface is not None and iface.type == "discrete" and iface.ends == ("PCDU", "OBC")
    assert _on_disk(folder) == window.diagram


def test_copy_paste_cut_and_align(folder: Path, qtbot: object) -> None:
    window = _open(folder, qtbot)
    window.canvas.select(["block:PCDU", "block:Payload"])
    assert window.copy() == 2
    assert QGuiApplication.clipboard().text().startswith("#hds-blocks-part")
    made = window.paste()
    assert made == ["PCDU 2", "Payload 2"]
    assert set(window.canvas.selected) == {"block:PCDU 2", "block:Payload 2"}
    window.align("left")
    assert window.diagram.block("Payload 2").box.x == window.diagram.block("PCDU 2").box.x  # type: ignore[union-attr]
    window.canvas.select(["block:Payload 2"])
    assert window.cut() == 1 and window.diagram.block("Payload 2") is None
    QGuiApplication.clipboard().setText("not a diagram")
    assert window.paste() == []
    assert window.last_message == "The clipboard holds no blocks."
    window.select_all()
    assert len(window.canvas.selected) == 5


# ---- the file ----------------------------------------------------------------------------------
def test_save_writes_the_file_and_export_matches_the_command(
    folder: Path, qtbot: object, capsys: pytest.CaptureFixture[str]
) -> None:
    from hds.cli import main

    window = _open(folder, qtbot)
    window.add_block("gse", (300, 600))
    window.link("GSE", "Payload", "power")
    back = load_blocks(folder / FILE_NAME)  # written at once, without Save
    assert back == window.diagram and back.interface("IF-2").ends == ("GSE", "Payload")  # type: ignore[union-attr]
    assert window.save() and not window.is_modified()
    shown = window.export_picture(folder / "shown.svg")
    assert main(["blocks", "export", str(folder), "--svg"]) == 0
    capsys.readouterr()
    assert shown is not None
    assert (folder / "system.blocks.svg").read_text("utf-8") == shown.read_text("utf-8")
    # a diagram with an error is not drawn
    window.apply(lambda d: replace(d, blocks=(*d.blocks, Block("Avionics", "flight"))), "x")
    assert window.export_picture(folder / "bad.svg") is None and not (folder / "bad.svg").exists()
    assert "errors" in window.last_message


def test_every_change_is_written_at_once_with_a_backup(folder: Path, qtbot: object) -> None:
    """No Save, no autosave copy and no question on close: each change (undo and redo too) is
    in system.blocks.yaml at once; the first write keeps the file as it was opened in .bak."""
    window = _open(folder, qtbot)
    bak = folder / (FILE_NAME + ".bak")
    assert not bak.exists()  # opening writes nothing
    window.add_block("facility", (300, 600))
    assert _on_disk(folder).block("Facility") is not None
    assert bak.read_text("utf-8") == SMALL
    assert window.counts.text().startswith(S.SYS_STATE_SAVED)
    window.add_block("facility", (500, 600))
    assert bak.read_text("utf-8") == SMALL  # still the file as opened
    window.undo_stack.undo()
    window.undo_stack.undo()
    assert _on_disk(folder).block("Facility") is None
    window.undo_stack.redo()
    assert _on_disk(folder).block("Facility") is not None
    # another program changed the file: it is read again (no undo steps of the other file)
    (folder / FILE_NAME).write_text(SMALL.replace("title: Small", "title: Kept"), "utf-8")
    assert window.changed_on_disk() and window.reload()
    assert window.diagram.title == "Kept (EXAMPLE)" and not window.undo_stack.canUndo()
    assert window.last_message == S.SYS_RELOADED


def test_a_diagram_that_did_not_change_is_not_written_again(
    folder: Path, qtbot: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An undo step that leaves the diagram as written last writes nothing, and neither does
    the undo stack that empties itself when Qt deletes an editor that was not closed: that
    write came after the change of another Workbench (Edit anyway) and undid it. A real change,
    and an Undo back to the file as opened, are still written; the .bak stays the file as
    opened."""
    from shiboken6 import delete

    from hds.gui import block_file_commands

    writes: list[str] = []
    real = block_file_commands.atomic_write

    def counted(path: Path, text: str, **kw: bool) -> bool:
        writes.append(text)
        return bool(real(path, text, **kw))

    monkeypatch.setattr(block_file_commands, "atomic_write", counted)
    window = BlockEditor(folder, lock_files=False)  # not given to qtbot: deleted below
    window.load()
    path = folder / FILE_NAME
    bak = folder / (FILE_NAME + ".bak")
    window.add_block("facility", (300, 600))
    assert len(writes) == 1 and _on_disk(folder).block("Facility") is not None
    window.undo_stack.undo()  # back to the file as opened: written
    assert len(writes) == 2 and _on_disk(folder).block("Facility") is None
    window.undo_stack.redo()
    assert len(writes) == 3 and bak.read_text("utf-8") == SMALL
    # a step that changes nothing in the diagram (the selection is not in the file)
    window.undo_stack.push(QUndoCommand("nothing"))
    assert len(writes) == 3 and window.counts.text().startswith(S.SYS_STATE_SAVED)
    # another Workbench writes the file; this editor is deleted without close_editor()
    other = path.read_text("utf-8").replace("title: Small", "title: Other")
    path.write_text(other, "utf-8")
    window.canvas.fit = lambda *a: None  # type: ignore[method-assign]
    delete(window)
    QApplication.processEvents()
    assert len(writes) == 3
    assert path.read_text("utf-8") == other and bak.read_text("utf-8") == SMALL


def test_a_second_workbench_opens_the_diagram_read_only(folder: Path, qtbot: object) -> None:
    first = _open(folder, qtbot, lock=True)
    assert first.lock is not None and lock_path(first.path).is_file()
    assert not first.read_only and first.lock_row.isHidden()
    second = _open(folder, qtbot, lock=True)
    # this process holds the lock: the second editor of the same process is a second holder
    assert second.read_only and second.lock_row.isVisible()
    assert second.counts.text().startswith(S.SYS_STATE_READ_ONLY)
    assert not second.save() and second.add_block("flight") is None
    assert second.diagram.block("Unit") is None and _on_disk(folder).block("Unit") is None
    assert not second.actions_["add_flight"].isEnabled() and not second.canvas.editable
    # Edit anyway: the changes here are written (the last one written wins)
    second.edit_anyway_button.click()
    assert not second.read_only and second.lock_row.isHidden()
    assert second.add_block("flight") == "Unit" and _on_disk(folder).block("Unit") is not None
    second.close_editor()
    first.close_editor()
    assert not lock_path(first.path).exists()


def test_the_check_shows_the_diagram_and_the_harnesses_of_the_folder(
    tmp_path: Path, qtbot: object
) -> None:
    project = tmp_path / "project"
    shutil.copytree(PROJECT, project)
    shutil.copy(EXAMPLE, project / FILE_NAME)
    window = _open(project, qtbot)
    dialog = window.show_check()
    text = dialog.text.text()
    # the first line counts the findings of the harnesses (VIS3-08), then the parts follow; the
    # first line is the summary above the field, not its first line too (VIS10-13)
    head, rest = dialog.summary.text(), text
    assert head.startswith("Found ") and "not-in-diagram EGSE" in head
    assert rest.startswith(f"The block diagram:\n{S.BLK_CHECK_DIAGRAM_CLEAN}")
    assert "IF-4  PCDU - OBC: 28 V power (power): FM: open" in text
    assert "not-in-diagram EGSE" in text and "not-planned OBC - PCDU" in text
    assert not dialog.isModal()
    # an error of the diagram: the harnesses are not compared
    window.apply(lambda d: replace(d, blocks=(*d.blocks, Block("Avionics", "flight"))), "x")
    text = window.show_check().text.text()
    assert "name-twice" in text and "not compared until the errors are fixed" in text
    dialog.close()


def test_the_window_fits_a_small_screen_at_200_percent(
    folder: Path, qtbot: object, qapp: QApplication
) -> None:
    old = qapp.font()
    font = qapp.font()
    font.setPointSizeF(old.pointSizeF() * 2)
    qapp.setFont(font)
    try:
        main = MainWindow()
        qtbot.addWidget(main)  # type: ignore[attr-defined]
        main.resize(1440, 900)
        main.show()
        window = main.show_block_diagram(folder)
        assert window is not None
        window.canvas.select(["block:OBC"])
        QApplication.processEvents()
        bar = window.toolbar
        for action in bar.actions():
            widget = bar.widgetForAction(action)
            assert widget is not None and widget.isVisible(), action.text()
        extension = bar.findChild(QToolButton, "qt_toolbar_ext_button")
        assert extension is None or not extension.isVisible()
        assert main.minimumSizeHint().width() <= 1440
    finally:
        qapp.setFont(old)


def test_every_control_has_a_name(folder: Path, qtbot: object) -> None:
    from hds.gui.a11y import unnamed

    window = _open(folder, qtbot)
    for key in ([], ["block:OBC"], ["subsystem:Avionics"], ["interface:IF-1"]):
        window.canvas.select(key)
        assert not unnamed(window), [w.objectName() for w in unnamed(window)]
    assert isinstance(window.canvas, BlockCanvas)
