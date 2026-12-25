# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The System tab of the Workbench: the block diagram of the project, edited in place. It
follows the project of the open harness, shows the status of each link, opens the harness of a
link or starts it with a double-click, maps a drag between two blocks to their planned link, and
writes every change of the diagram at once (no Save). A diagram is made only by the click on
Create diagram. The devices and values are EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QFileDialog

from hds.block_harness import EndChoice
from hds.block_outputs import DONE, OPEN
from hds.blocks import FILE_NAME, blocks_path
from hds.files import FileLock, backup_path
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.main_window import MainWindow
from hds.gui.system_tab import SystemTab

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "tests" / "fixtures" / "project"

PLAN = """\
format: 1
title: System tab test (EXAMPLE)
blocks:
  OBC: {type: flight, models: [FM, EM]}
  PCDU: {type: flight, models: [FM, EM]}
  Payload: {type: flight, models: [FM]}
  EGSE: {type: egse}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power}
- {id: IF-2, from: OBC, to: PCDU, name: CAN bus, type: data}
- {id: IF-3, from: OBC, to: Payload, name: RS422 data, type: data}
- {id: IF-4, from: Payload, to: PCDU, name: 28V power, type: power}
- {id: IF-5, from: EGSE, to: OBC, name: Test UART, type: data}
"""


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "project"
    shutil.copytree(PROJECT, folder)
    for name, head in (
        ("W001", "harness: {kind: FM}"),
        ("W003", "harness: {kind: FM, implements: [IF-3, IF-4]}"),
        ("W004", "harness: {kind: EM}"),
    ):
        meta = folder / f"{name}.meta.yaml"
        meta.write_text(head + "\n" + meta.read_text(encoding="utf-8"), "utf-8")
    (folder / FILE_NAME).write_text(PLAN, encoding="utf-8")
    return folder


def _files(folder: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in sorted(folder.iterdir()) if p.is_file()}


def _editor(window: MainWindow) -> BlockEditor:
    editor = window.system.editor
    assert editor is not None
    return editor


def test_with_no_project_the_tab_offers_to_choose_one(
    window: MainWindow, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tab = window.system
    assert tab.folder is None and not tab.has_diagram and tab.editor is None
    assert tab.pages.currentWidget() is tab.note
    assert tab.note_label.text() == S.SYS_NO_PROJECT
    assert tab.note_button.text() == S.SYS_CHOOSE
    assert tab.second_button.isVisibleTo(tab) and tab.second_button.text() == S.SYS_CREATE_IN
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a, **k: str(project))
    tab.note_button.click()
    assert tab.folder == project.resolve() and tab.pages.currentWidget() is tab.editor
    assert window.tabs.currentWidget() is tab
    # with no harness open the folder is the project of the next new harness
    assert window.new_folder == project.resolve()
    assert window.config_dir is None  # the fixture project has no config folder


def test_the_tab_follows_the_open_harness_and_shows_the_status(
    window: MainWindow, project: Path
) -> None:
    before = _files(project)
    assert window.open_file(project / "W003.yml")
    tab = window.system
    assert tab.folder == project.resolve() and tab.open_harness == "W003.yml"
    assert window.tabs.currentWidget() is window.harness_page  # the harness shows
    assert S.HAS_BLOCKS in window.statusBar().currentMessage()
    editor = _editor(window)
    status = editor.status
    assert status is not None
    assert status["IF-3"].state == DONE and status["IF-3"].highlight
    assert status["IF-1"].state == OPEN  # FM built, EM not: open for all models
    assert "System tab test (EXAMPLE)" in editor.title.text()
    assert editor.counts.text().startswith(S.SYS_STATE_SAVED)
    models = [editor.show_model.itemData(i) for i in range(editor.show_model.count())]
    assert models[:4] == [None, "", "FM", "EM"]  # the plan, all models, each model
    editor.show_model.setCurrentIndex(editor.show_model.findData("FM"))
    editor.show_model.activated.emit(editor.show_model.currentIndex())
    assert editor.status is not None and editor.status["IF-1"].state == DONE
    assert editor.harnesses_of("IF-1") == ["W001.yml"]
    assert _files(project) == before  # showing the diagram writes no file


def test_a_double_click_on_a_built_link_opens_its_harness(
    window: MainWindow, project: Path
) -> None:
    assert window.open_project(project)
    editor = _editor(window)
    editor.canvas.select(["interface:IF-3"])
    assert editor.actions_["open_harness"].isEnabled()
    assert editor.actions_["new_harness"].isEnabled()
    editor.canvas.name_requested.emit("interface:IF-3")  # what a double-click sends
    assert window.store.path == project / "W003.yml"
    assert window.tabs.currentWidget() is window.harness_page
    # the Open harness button does the same
    window.tabs.setCurrentWidget(window.system)
    editor.canvas.select(["interface:IF-3"])
    editor.actions_["open_harness"].trigger()
    assert window.store.path == project / "W003.yml"


def test_several_harnesses_of_a_link_ask_which_one(window: MainWindow, project: Path) -> None:
    assert window.open_project(project)
    editor = _editor(window)
    asked: list[list[str]] = []

    def choose(iid: str, names: list[str]) -> str:
        asked.append(names)
        return names[-1]

    editor.choose_harness = choose  # type: ignore[method-assign]
    assert editor.open_harness_of("IF-1", ["W001.yml", "W004.yml"])
    assert asked == [["W001.yml", "W004.yml"]]
    assert window.store.path == project / "W004.yml"


def test_a_double_click_on_an_open_link_starts_its_harness(
    window: MainWindow, project: Path
) -> None:
    assert window.open_project(project)
    editor = _editor(window)
    editor.show_model.setCurrentIndex(editor.show_model.findData("EM"))
    editor.show_model.activated.emit(editor.show_model.currentIndex())
    asked: list[tuple[list[str], list[str]]] = []

    def answer(
        ids: list[str], kinds: list[str], ends: list[EndChoice]
    ) -> tuple[str, list[EndChoice]]:
        asked.append((ids, kinds))
        return "EM", ends

    editor.ask_new_harness = answer  # type: ignore[method-assign]
    assert editor.is_open("IF-1") and editor.harnesses_of("IF-1") == []
    editor.canvas.name_requested.emit("interface:IF-1")
    assert asked == [(["IF-1"], ["FM", "EM"])]
    doc = window.store.doc
    assert doc.meta.harness.implements == ("IF-1",) and doc.meta.harness.kind == "EM"
    assert len(doc.connectors) == 2  # only its end connectors, one per block
    assert window.store.path is None and window.new_folder == project.resolve()
    assert window.tabs.currentWidget() is window.harness_page


def test_a_cancelled_new_harness_changes_nothing(window: MainWindow, project: Path) -> None:
    assert window.open_project(project)
    editor = _editor(window)
    editor.ask_new_harness = lambda *_a: None  # type: ignore[method-assign]
    assert editor.new_harness(["IF-2"]) is None
    assert window.store.is_empty and window.tabs.currentWidget() is window.system


def test_a_drag_between_blocks_takes_their_planned_link(window: MainWindow, project: Path) -> None:
    assert window.open_project(project)
    editor = _editor(window)
    plan = (project / FILE_NAME).read_text(encoding="utf-8")
    # one link: as a double-click on it
    assert editor.link_between("Payload", "OBC") == ["IF-3"]
    assert window.store.path == project / "W003.yml"
    # two links: both selected, the person picks one
    window.tabs.setCurrentWidget(window.system)
    assert editor.link_between("OBC", "PCDU") == ["IF-1", "IF-2"]
    assert editor.selected_interfaces() == ["IF-1", "IF-2"]
    assert "several links" in window.statusBar().currentMessage()
    # none: the tab says so and adds nothing
    assert editor.link_between("EGSE", "Payload") == []
    assert "No planned link between EGSE and Payload" in window.statusBar().currentMessage()
    assert (project / FILE_NAME).read_text(encoding="utf-8") == plan


def test_the_canvas_of_the_tab_is_editable_and_writes_at_once(
    window: MainWindow, project: Path
) -> None:
    path = project / FILE_NAME
    opened = path.read_bytes()
    assert window.open_project(project)
    editor = _editor(window)
    canvas = editor.canvas
    assert canvas.editable and not editor.read_only
    canvas.select(["block:OBC"])
    assert canvas.handle_rect() is not None  # the resize square
    # a double-click on empty ground adds a block: in the file at once, no Save
    canvas.add_requested.emit(800.0, 800.0)
    added = [
        b.name for b in editor.diagram.blocks if b.name not in ("OBC", "PCDU", "Payload", "EGSE")
    ]
    assert len(added) == 1
    assert added[0] in path.read_text(encoding="utf-8")
    assert backup_path(path).read_bytes() == opened  # .bak: the file as opened
    assert editor.counts.text().startswith(S.SYS_STATE_SAVED) and not editor.is_modified()
    # Undo of the Workbench (Ctrl+Z) with the System tab current takes it back in the file too
    assert window.tabs.currentWidget() is window.system
    assert window.actions_["undo"].isEnabled()
    window.undo()
    assert added[0] not in path.read_text(encoding="utf-8")
    assert added[0] not in editor.diagram.names()
    window.redo()
    assert added[0] in path.read_text(encoding="utf-8")
    assert backup_path(path).read_bytes() == opened  # the .bak is written once a session
    # a link between two blocks is added too
    iid = editor.link("EGSE", "PCDU")
    assert iid is not None and f"id: {iid}" in path.read_text(encoding="utf-8")


def test_undo_acts_on_the_harness_on_the_harness_tab_and_on_the_diagram_on_the_system_tab(
    window: MainWindow, project: Path
) -> None:
    assert window.open_file(project / "W001.yml")
    assert window.open_project(project)
    editor = _editor(window)
    name = editor.add_block("flight")
    assert name is not None
    window.tabs.setCurrentWidget(window.harness_page)
    assert window.diagram_editor() is None
    splice = window.add_splice()
    assert splice is not None and splice in window.store.doc.connectors
    # the Harness tab: Ctrl+Z takes back the harness change, the diagram stays
    window.undo()
    assert splice not in window.store.doc.connectors
    assert name in editor.diagram.names()
    # the System tab: Ctrl+Z takes back the diagram change, the harness stays
    window.redo()
    assert splice in window.store.doc.connectors
    window.tabs.setCurrentWidget(window.system)
    assert window.diagram_editor() is editor
    window.undo()
    assert name not in editor.diagram.names()
    assert name not in (project / FILE_NAME).read_text(encoding="utf-8")
    assert splice in window.store.doc.connectors


def test_deleting_a_link_that_a_harness_builds_asks_first(
    window: MainWindow, project: Path
) -> None:
    path = project / FILE_NAME
    assert window.open_project(project)
    editor = _editor(window)
    plan = path.read_text(encoding="utf-8")
    asked: list[dict[str, list[str]]] = []

    def keep(built: dict[str, list[str]], *_more: object, **_kw: object) -> bool:
        asked.append(built)
        return False

    editor.ask_delete_built = keep  # type: ignore[method-assign]
    editor.canvas.select(["interface:IF-3"])
    window.actions_["delete"].trigger()  # Delete of the Workbench acts on the diagram
    assert asked == [{"IF-3": ["W003.yml"]}]
    assert editor.diagram.interface("IF-3") is not None
    assert path.read_text(encoding="utf-8") == plan
    assert editor.last_message == S.SYS_DELETE_KEPT
    # the person deletes it: gone from the file at once
    editor.ask_delete_built = lambda built, *_a, **_k: True  # type: ignore[method-assign]
    editor.canvas.select(["interface:IF-3"])
    assert editor.delete_selection() == 1
    assert editor.diagram.interface("IF-3") is None
    assert "IF-3" not in path.read_text(encoding="utf-8")
    # a link that no harness builds goes without a question
    editor.ask_delete_built = lambda *_a, **_k: pytest.fail("asked")  # type: ignore[method-assign]
    iid = editor.link("EGSE", "Payload")
    assert iid is not None and f"id: {iid}" in path.read_text(encoding="utf-8")
    editor.canvas.select([f"interface:{iid}"])
    assert editor.delete_selection() == 1
    assert f"id: {iid}" not in path.read_text(encoding="utf-8")


def test_the_inspector_hides_on_the_system_tab(window: MainWindow, project: Path) -> None:
    assert window.open_file(project / "W001.yml")
    assert window.inspector.isVisibleTo(window)
    assert window.open_project(project)
    assert window.tabs.currentWidget() is window.system
    assert not window.inspector.isVisibleTo(window)
    window.tabs.setCurrentWidget(window.harness_page)
    assert window.inspector.isVisibleTo(window)


def test_the_diagram_has_no_window_of_its_own_and_a_diagram_menu(
    window: MainWindow, project: Path
) -> None:
    assert not window.diagram_menu.menuAction().isVisible()  # no diagram yet: no menu
    editor = window.show_block_diagram(project)
    assert editor is not None and editor.window() is window  # inside the Workbench
    assert not editor.isWindow()
    assert editor.parentWidget() is window.system.pages  # a page of the tab, not a window
    assert window.diagram_menu.menuAction().isVisible()
    window.diagram_menu.aboutToShow.emit()
    texts = [a.text() for a in window.diagram_menu.actions() if not a.isSeparator()]
    assert "New harness…" in texts and "Export picture…" in texts
    assert "Undo" not in texts  # the Edit menu holds it and acts on the diagram (VIS7-03)
    # the keys of the Workbench act on the diagram while the System tab shows
    assert window.diagram_editor() is editor
    window.actions_["select_all"].trigger()
    assert len(editor.canvas.selected) == len(editor.diagram.blocks)
    window.tabs.setCurrentWidget(window.harness_page)
    assert window.diagram_editor() is None


def test_create_diagram_writes_the_file_only_on_the_click(
    window: MainWindow, project: Path
) -> None:
    (project / FILE_NAME).unlink()
    before = _files(project)
    assert window.show_block_diagram(project) is None
    tab = window.system
    assert tab.folder == project.resolve() and not tab.has_diagram
    assert tab.pages.currentWidget() is tab.note
    assert tab.note_label.text() == S.SYS_NO_DIAGRAM.format(folder=project.resolve())
    assert tab.note_button.text() == S.SYS_CREATE and not tab.second_button.isVisibleTo(tab)
    # neither the open nor a refresh nor the Block diagram button makes a diagram
    tab.refresh()
    window.open_project_diagram()
    assert not tab.has_diagram and _files(project) == before
    tab.note_button.click()  # Create diagram
    assert (project / FILE_NAME).is_file() and tab.has_diagram
    assert tab.pages.currentWidget() is tab.editor
    assert _editor(window).diagram.blocks == ()
    assert window.recent.files()[0] == (project / FILE_NAME).resolve()


def test_a_project_without_a_diagram_offers_to_start_one(window: MainWindow, project: Path) -> None:
    (project / FILE_NAME).unlink()
    assert window.open_file(project / "W001.yml")
    tab = window.system
    assert tab.folder == project.resolve() and not tab.has_diagram
    assert "has no block diagram" in tab.note_label.text()
    assert tab.note_button.text() == S.SYS_CREATE
    assert S.HAS_BLOCKS not in window.statusBar().currentMessage()
    assert not (project / FILE_NAME).exists()
    tab.note_button.click()  # Create diagram: the diagram starts on the tab, written at once
    assert tab.has_diagram and (project / FILE_NAME).is_file()
    assert tab.editor is not None and tab.editor.open_harness == "W001.yml"


def test_an_unreadable_diagram_says_why(window: MainWindow, project: Path) -> None:
    (project / FILE_NAME).write_text("format: 1\nblocks: [oops\n", encoding="utf-8")
    assert window.open_project(project)
    tab = window.system
    assert tab.pages.currentWidget() is tab.note and tab.editor is None
    assert tab.note_label.text().startswith("The block diagram cannot be read")
    assert tab.note_button.text() == S.SYS_READ_AGAIN
    (project / FILE_NAME).write_text(PLAN, encoding="utf-8")  # fixed
    tab.note_button.click()  # Read again
    assert tab.has_diagram and tab.pages.currentWidget() is tab.editor


def test_a_saved_diagram_and_harness_show_on_the_tab(window: MainWindow, project: Path) -> None:
    assert window.open_project(project)
    tab = window.system
    editor = _editor(window)
    assert editor.add_block("flight") is not None
    assert editor.undo_stack.canUndo()
    assert len(tab.diagram.interfaces) == 5  # type: ignore[union-attr]
    # another program changes the file: refresh() reads it again
    extra = "- {id: IF-6, from: EGSE, to: PCDU, name: Bench power, type: power}\n"
    (project / FILE_NAME).write_text(PLAN + extra, encoding="utf-8")
    assert editor.changed_on_disk()
    tab.refresh()
    assert tab.editor is editor and len(tab.diagram.interfaces) == 6  # type: ignore[union-attr]
    assert editor.last_message == S.SYS_RELOADED
    assert not editor.undo_stack.canUndo()  # the undo steps held the old file
    assert not editor.changed_on_disk()


def test_a_locked_diagram_is_read_only_until_edit_anyway(window: MainWindow, project: Path) -> None:
    path = blocks_path(project)
    other = FileLock(path)  # the lock of another Workbench
    assert other.acquire()
    try:
        window.system.lock_files = True
        assert window.open_project(project)
        editor = _editor(window)
        plan = path.read_bytes()
        assert editor.read_only and editor.lock_row.isVisibleTo(editor)
        assert editor.edit_anyway_button.isVisibleTo(editor)
        assert editor.counts.text().startswith(S.SYS_STATE_READ_ONLY)
        assert not editor.canvas.editable
        assert not editor.actions_["delete"].isEnabled()
        assert editor.add_block("flight") is None  # refused
        assert editor.last_message == S.SYS_READ_ONLY.format(holder=editor.holder)
        assert path.read_bytes() == plan
        editor.edit_anyway_button.click()  # Edit anyway
        assert not editor.read_only and not editor.lock_row.isVisibleTo(editor)
        assert editor.canvas.editable
        name = editor.add_block("flight")
        assert name is not None and name in path.read_text(encoding="utf-8")
    finally:
        window.system.close_project()
        other.release()


def test_the_tab_alone(qtbot: object, project: Path) -> None:
    tab = SystemTab()
    qtbot.addWidget(tab)  # type: ignore[attr-defined]
    tab.set_folder(project)
    assert tab.has_diagram and tab.editor is not None and tab.editor.status is not None
    assert FileLock(blocks_path(project)).holder() is not None  # the tab holds the lock
    tab.set_folder(None)
    assert tab.pages.currentWidget() is tab.note and tab.editor is None
    assert FileLock(blocks_path(project)).holder() is None  # and lets it go
    QApplication.processEvents()
