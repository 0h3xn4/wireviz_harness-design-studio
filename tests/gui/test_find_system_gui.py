# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Edit > Find on the System tab (roadmap R44): one Find that follows the shown tab. On the System
tab it searches the block diagram: block and subsystem names, interface ids, names and types,
requirement IDs and the harnesses that build a link. Show selects the item on the diagram and
scrolls it into view. The devices, requirement IDs and values are EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from hds.blocks import FILE_NAME, Diagram, load_blocks
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.commands import conn_id
from hds.gui.edit_dialogs import FindDialog
from hds.gui.lookup import find_in_diagram
from hds.gui.main_window import MainWindow

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "tests" / "fixtures" / "project"
ENTER = Qt.Key.Key_Return

PLAN = """\
format: 1
title: Find test (EXAMPLE)
subsystems:
  Avionics: {}
  Power: {}
blocks:
  OBC: {type: flight, models: [FM, EM], subsystem: Avionics, reqs: [REQ-OBC-1]}
  PCDU: {type: flight, models: [FM, EM], subsystem: Power}
  PDU: {type: flight, models: [FM, EM], subsystem: Power}
  Payload: {type: flight, models: [FM]}
  EGSE: {type: egse}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power}
- {id: IF-2, from: OBC, to: PCDU, name: CAN bus, type: data, reqs: [REQ-CAN-7]}
- {id: IF-3, from: OBC, to: Payload, name: RS422 data, type: data}
- {id: IF-4, from: Payload, to: PDU, name: 28V power, type: power}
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


def _diagram(project: Path) -> Diagram:
    return load_blocks(project / FILE_NAME)


def _keys(diagram: Diagram, text: str, built: dict[str, tuple[str, ...]] | None = None) -> list:
    return [f.item for f in find_in_diagram(diagram, text, built or {})]


def _editor(window: MainWindow) -> BlockEditor:
    editor = window.system.editor
    assert editor is not None
    return editor


def _find_on_system(window: MainWindow, project: Path) -> tuple[BlockEditor, FindDialog]:
    assert window.open_project(project)
    window.tabs.setCurrentWidget(window.system)
    editor = _editor(window)
    window.activateWindow()
    dialog = window.show_find()
    return editor, dialog


# ---- R-UX-53: blocks and subsystems by name ------------------------------------------------------
def test_find_in_diagram_finds_blocks_and_subsystems_by_name(project: Path) -> None:
    d = _diagram(project)
    assert _keys(d, "pcdu") == ["block:PCDU"]  # case is not compared
    # of the two similar boxes, the exact name finds only its own box (the human-factors case);
    # a shorter text lists both, each with its own name
    assert _keys(d, "PDU") == ["block:PDU"]
    assert _keys(d, "DU") == ["block:PCDU", "block:PDU"]
    assert _keys(d, "power") == [
        "subsystem:Power",
        "interface:IF-1",
        "interface:IF-4",
    ]
    assert _keys(d, "") == [] and _keys(d, "   ") == []
    assert _keys(d, "nothing like it") == []


def test_a_found_block_names_its_type_and_its_subsystem(project: Path) -> None:
    d = _diagram(project)
    first = find_in_diagram(d, "PCDU", {})[0]
    assert first.item == "block:PCDU"
    assert first.text == S.FOUND_BLOCK.format(
        name="PCDU",
        type=d.types.block_type("flight").name,
        more=S.FOUND_IN.format(subsystem="Power"),
    )
    subsystem = find_in_diagram(_diagram(project), "Avionics", {})
    assert [f.item for f in subsystem][0] == "subsystem:Avionics"
    assert subsystem[0].text == S.FOUND_SUBSYSTEM.format(name="Avionics")


# ---- R-UX-54: interfaces by id, name and type; requirement IDs; harnesses -----------------------
def test_find_in_diagram_finds_interfaces_by_id_name_and_type(project: Path) -> None:
    d = _diagram(project)
    assert _keys(d, "IF-3") == ["interface:IF-3"]
    assert _keys(d, "can bus") == ["interface:IF-2"]
    # the type by its key and by the name a person reads
    assert _keys(d, "data") == ["interface:IF-2", "interface:IF-3", "interface:IF-5"]
    line = find_in_diagram(d, "IF-3", {})[0].text
    assert "IF-3" in line and "OBC" in line and "Payload" in line and "RS422 data" in line


def test_find_in_diagram_finds_requirement_ids_of_blocks_and_links(project: Path) -> None:
    d = _diagram(project)
    assert _keys(d, "REQ-OBC-1") == ["block:OBC"]
    assert _keys(d, "req-can") == ["interface:IF-2"]
    assert _keys(d, "REQ-") == ["block:OBC", "interface:IF-2"]
    assert "REQ-CAN-7" in find_in_diagram(d, "REQ-CAN", {})[0].text


def test_find_in_diagram_finds_the_links_that_a_harness_builds(project: Path) -> None:
    built = {"IF-1": ("W001.yml", "W004.yml"), "IF-3": ("W003.yml",), "IF-4": ("W003.yml",)}
    d = _diagram(project)
    assert _keys(d, "W003", built) == ["interface:IF-3", "interface:IF-4"]
    assert _keys(d, "w004", built) == ["interface:IF-1"]
    assert "W003.yml" in find_in_diagram(d, "W003", built)[0].text


# ---- R-UX-55: Show selects the item on the diagram and scrolls it into view ---------------------
def test_find_on_the_system_tab_searches_the_diagram(window: MainWindow, project: Path) -> None:
    _editor_, dialog = _find_on_system(window, project)
    assert dialog.windowTitle() == S.FIND_DIAGRAM_TITLE
    assert dialog.text.placeholderText() == S.FIND_DIAGRAM_PLACEHOLDER
    dialog.text.setText("W001")  # the links that the harness W001 of the folder builds
    items = [dialog.results.item(i).data(Qt.ItemDataRole.UserRole) for i in range(2)]
    assert dialog.results.count() == 2 and items == ["interface:IF-1", "interface:IF-2"]
    assert dialog.note.text() == S.N_FOUND.format(n=2) + S.FIND_KEYS  # with the keys (HF9-12)


def test_show_selects_the_found_block_and_scrolls_to_it(window: MainWindow, project: Path) -> None:
    editor, dialog = _find_on_system(window, project)
    canvas = editor.canvas
    QApplication.processEvents()  # the first fit of the diagram
    canvas.resetTransform()
    canvas.scale(4.0, 4.0)  # zoomed in: most of the diagram is out of view
    canvas.centerOn(canvas.items_of("block:EGSE")[0])
    QApplication.processEvents()
    pcdu = canvas.items_of("block:PCDU")[0].sceneBoundingRect()
    assert not canvas.mapToScene(canvas.viewport().rect()).boundingRect().intersects(pcdu)
    dialog.text.setText("DU")
    qtbot_enter(dialog)
    assert canvas.selected == ["block:PCDU"]
    assert window.tabs.currentWidget() is window.system  # the harness tab does not come up
    view = canvas.mapToScene(canvas.viewport().rect()).boundingRect()
    assert view.intersects(canvas.items_of("block:PCDU")[0].sceneBoundingRect())
    qtbot_enter(dialog)  # Enter again: the next match
    assert canvas.selected == ["block:PDU"]
    assert editor.properties.key() == "block:PDU"  # the Properties show the found block
    assert window.statusBar().currentMessage() == S.SELECTED.format(what="PDU", more="")


def test_show_of_a_link_and_of_a_subsystem(window: MainWindow, project: Path) -> None:
    editor, dialog = _find_on_system(window, project)
    dialog.text.setText("CAN bus")
    assert dialog.show_current() is None  # nothing current yet
    dialog.results.setCurrentRow(0)
    assert dialog.show_current() == "interface:IF-2"
    assert editor.canvas.selected == ["interface:IF-2"]
    dialog.text.setText("Avionics")
    dialog.results.setCurrentRow(0)
    dialog.show_current()
    assert editor.canvas.selected == ["subsystem:Avionics"]


def qtbot_enter(dialog: FindDialog) -> None:
    QTest.keyClick(dialog.text, ENTER)


# ---- R-UX-56: one Find that follows the shown tab -----------------------------------------------
def test_find_follows_the_shown_tab(window: MainWindow, project: Path, qtbot: Any) -> None:
    editor, dialog = _find_on_system(window, project)
    window.open_file(project / "W001.yml")
    window.tabs.setCurrentWidget(window.system)
    dialog.text.setText("X1")
    on_system = dialog.results.count()
    assert all(
        str(dialog.results.item(i).data(Qt.ItemDataRole.UserRole)).startswith(
            ("block:", "subsystem:", "interface:")
        )
        for i in range(on_system)
    )
    window.tabs.setCurrentWidget(window.harness_page)  # the same window now finds in the harness
    assert dialog.windowTitle() == S.FIND_TITLE
    assert dialog.text.placeholderText() == S.FIND_PLACEHOLDER
    assert dialog.text.text() == "X1"  # what the person typed stays
    found = [dialog.results.item(i).data(Qt.ItemDataRole.UserRole) for i in range(3)]
    assert conn_id("X1") in found
    window.tabs.setCurrentWidget(window.system)
    assert dialog.windowTitle() == S.FIND_DIAGRAM_TITLE
    assert window.show_find() is dialog  # one dialog, no second one


def test_ctrl_f_works_on_the_system_tab_with_no_harness_open(
    window: MainWindow, project: Path
) -> None:
    assert window.store.is_empty
    find = window.actions_["find"]
    window.tabs.setCurrentWidget(window.system)
    assert not find.isEnabled()  # no diagram yet: nothing to find
    assert window.open_project(project)
    window.tabs.setCurrentWidget(window.system)
    assert window.diagram_editor() is not None
    assert find.isEnabled()
    window.tabs.setCurrentWidget(window.harness_page)
    assert not find.isEnabled()  # the empty harness has nothing to find (as before)


def test_on_the_system_tab_of_a_project_with_no_diagram_find_says_so(
    window: MainWindow, project: Path
) -> None:
    (project / FILE_NAME).unlink()
    window.open_file(project / "W001.yml")
    window.activateWindow()
    dialog = window.show_find()
    dialog.text.setText("X1")
    assert dialog.results.count() > 0  # the harness
    window.tabs.setCurrentWidget(window.system)
    assert window.diagram_editor() is None
    assert dialog.results.count() == 0 and not dialog.show_button.isEnabled()
    assert dialog.note.text() == S.FIND_NO_DIAGRAM


# ---- R-UX-57: the list follows the diagram ------------------------------------------------------
def test_the_list_follows_an_edit_of_the_diagram_and_keeps_the_current_row(
    window: MainWindow, project: Path
) -> None:
    editor, dialog = _find_on_system(window, project)
    dialog.text.setText("power")
    dialog.results.setCurrentRow(1)  # IF-1
    assert dialog.show_current() == "interface:IF-1"
    editor.apply(lambda d: d.rename("Power", "Electrical power"), "Rename", ["subsystem:Power"])
    # still three, with the new name, and the link that was current stays current
    texts = [dialog.results.item(i).text() for i in range(dialog.results.count())]
    assert any("Electrical power" in t for t in texts)
    assert dialog.results.currentItem().data(Qt.ItemDataRole.UserRole) == "interface:IF-1"


def test_show_of_an_item_that_is_gone_says_so(window: MainWindow, project: Path) -> None:
    editor, dialog = _find_on_system(window, project)
    assert not window.show_diagram_items(["block:Nothing"])
    assert window.statusBar().currentMessage() == S.NOT_IN_DIAGRAM
    assert editor.canvas.selected == []
