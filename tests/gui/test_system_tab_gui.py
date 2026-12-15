# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The System tab of the Workbench: the block diagram of the project is the canvas of the AIT
engineer. It follows the project of the open harness, shows the status of each link, opens the
harness of a link or starts it with a double-click, maps a drag between two blocks to their
planned link (and never adds one), and changes no file. The devices and values are EXAMPLE
data."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QFileDialog

from hds.block_harness import EndChoice
from hds.block_outputs import DONE, OPEN
from hds.blocks import FILE_NAME
from hds.gui import strings as S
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


def test_with_no_project_the_tab_offers_to_choose_one(
    window: MainWindow, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tab = window.system
    assert tab.folder is None and not tab.has_diagram
    assert tab.pages.currentWidget() is tab.note
    assert tab.note_label.text() == S.SYS_NO_PROJECT
    assert tab.note_button.text() == S.SYS_CHOOSE
    assert not tab.new_button.isEnabled() and not tab.open_button.isEnabled()
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a, **k: str(project))
    tab.note_button.click()
    assert tab.folder == project.resolve() and tab.pages.currentWidget() is tab.canvas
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
    status = tab.status
    assert status is not None
    assert status["IF-3"].state == DONE and status["IF-3"].highlight
    assert status["IF-1"].state == OPEN  # FM built, EM not: open for all models
    assert "System tab test (EXAMPLE)" in tab.title.text()
    models = [tab.show_model.itemData(i) for i in range(tab.show_model.count())]
    assert models[:3] == ["", "FM", "EM"]
    tab.show_model.setCurrentIndex(tab.show_model.findData("FM"))
    tab.show_model.activated.emit(tab.show_model.currentIndex())
    assert tab.status is not None and tab.status["IF-1"].state == DONE
    assert tab.harnesses_of("IF-1") == ["W001.yml"]
    assert _files(project) == before  # the tab changes no file


def test_a_double_click_on_a_built_link_opens_its_harness(
    window: MainWindow, project: Path
) -> None:
    assert window.open_project(project)
    tab = window.system
    tab.canvas.select(["interface:IF-3"])
    assert tab.open_button.isEnabled() and tab.new_button.isEnabled()
    tab.canvas.name_requested.emit("interface:IF-3")  # what a double-click sends
    assert window.store.path == project / "W003.yml"
    assert window.tabs.currentWidget() is window.harness_page
    # the Open harness button does the same
    window.tabs.setCurrentWidget(tab)
    tab.canvas.select(["interface:IF-3"])
    tab.open_button.click()
    assert window.store.path == project / "W003.yml"


def test_several_harnesses_of_a_link_ask_which_one(window: MainWindow, project: Path) -> None:
    assert window.open_project(project)
    tab = window.system
    asked: list[list[str]] = []

    def choose(iid: str, names: list[str]) -> str:
        asked.append(names)
        return names[-1]

    tab.choose_harness = choose  # type: ignore[method-assign]
    assert tab.open_harness_of("IF-1", ["W001.yml", "W004.yml"])
    assert asked == [["W001.yml", "W004.yml"]]
    assert window.store.path == project / "W004.yml"


def test_a_double_click_on_an_open_link_starts_its_harness(
    window: MainWindow, project: Path
) -> None:
    assert window.open_project(project)
    tab = window.system
    tab.show_model.setCurrentIndex(tab.show_model.findData("EM"))
    tab.show_model.activated.emit(tab.show_model.currentIndex())
    asked: list[tuple[list[str], list[str]]] = []

    def answer(
        ids: list[str], kinds: list[str], ends: list[EndChoice]
    ) -> tuple[str, list[EndChoice]]:
        asked.append((ids, kinds))
        return "EM", ends

    tab.ask_new_harness = answer  # type: ignore[method-assign]
    assert tab.is_open("IF-1") and tab.harnesses_of("IF-1") == []
    tab.canvas.name_requested.emit("interface:IF-1")
    assert asked == [(["IF-1"], ["FM", "EM"])]
    doc = window.store.doc
    assert doc.meta.harness.implements == ("IF-1",) and doc.meta.harness.kind == "EM"
    assert len(doc.connectors) == 2  # only its end connectors, one per block
    assert window.store.path is None and window.new_folder == project.resolve()
    assert window.tabs.currentWidget() is window.harness_page


def test_a_cancelled_new_harness_changes_nothing(window: MainWindow, project: Path) -> None:
    assert window.open_project(project)
    tab = window.system
    tab.ask_new_harness = lambda *_a: None  # type: ignore[method-assign]
    assert tab.new_harness(["IF-2"]) is None
    assert window.store.is_empty and window.tabs.currentWidget() is tab


def test_a_drag_between_blocks_takes_their_planned_link(window: MainWindow, project: Path) -> None:
    assert window.open_project(project)
    tab = window.system
    plan = (project / FILE_NAME).read_text(encoding="utf-8")
    # one link: as a double-click on it
    assert tab.link_between("Payload", "OBC") == ["IF-3"]
    assert window.store.path == project / "W003.yml"
    # two links: both selected, the person picks one
    window.tabs.setCurrentWidget(tab)
    assert tab.link_between("OBC", "PCDU") == ["IF-1", "IF-2"]
    assert tab.selected_interfaces() == ["IF-1", "IF-2"]
    assert "several links" in window.statusBar().currentMessage()
    # none: the tab says so and adds nothing
    assert tab.link_between("EGSE", "Payload") == []
    assert "No planned link between EGSE and Payload" in window.statusBar().currentMessage()
    assert (project / FILE_NAME).read_text(encoding="utf-8") == plan


def test_the_canvas_of_the_tab_moves_and_adds_nothing(window: MainWindow, project: Path) -> None:
    assert window.open_project(project)
    canvas = window.system.canvas
    assert not canvas.editable
    added: list[tuple[float, float]] = []
    canvas.add_requested.connect(lambda x, y: added.append((x, y)))
    canvas.select(["block:OBC"])
    assert canvas.handle_rect() is None  # no resize square


def test_a_project_without_a_diagram_offers_to_start_one(window: MainWindow, project: Path) -> None:
    (project / FILE_NAME).unlink()
    assert window.open_file(project / "W001.yml")
    tab = window.system
    assert tab.folder == project.resolve() and not tab.has_diagram
    assert "has no block diagram" in tab.note_label.text()
    assert tab.note_button.text() == S.SYS_START
    assert S.HAS_BLOCKS not in window.statusBar().currentMessage()
    tab.note_button.click()  # opens the editor of the folder
    blocks = window.block_windows.get(project.resolve())
    assert blocks is not None
    blocks.ask_unsaved = lambda: "discard"  # type: ignore[method-assign]
    blocks.close()


def test_an_unreadable_diagram_says_why(window: MainWindow, project: Path) -> None:
    (project / FILE_NAME).write_text("format: 1\nblocks: [oops\n", encoding="utf-8")
    assert window.open_project(project)
    tab = window.system
    assert tab.pages.currentWidget() is tab.note
    assert tab.note_label.text().startswith("The block diagram cannot be read")


def test_a_saved_diagram_and_harness_show_on_the_tab(window: MainWindow, project: Path) -> None:
    assert window.open_project(project)
    tab = window.system
    assert len(tab.diagram.interfaces) == 5  # type: ignore[union-attr]
    text = (project / FILE_NAME).read_text(encoding="utf-8")
    extra = "- {id: IF-6, from: EGSE, to: PCDU, name: Bench power, type: power}\n"
    (project / FILE_NAME).write_text(text + extra, encoding="utf-8")
    tab.refresh()
    assert len(tab.diagram.interfaces) == 6  # type: ignore[union-attr]


def test_the_tab_alone(qtbot: object, project: Path) -> None:
    tab = SystemTab()
    qtbot.addWidget(tab)  # type: ignore[attr-defined]
    tab.set_folder(project)
    assert tab.has_diagram and tab.status is not None
    tab.set_folder(None)
    assert tab.pages.currentWidget() is tab.note
    QApplication.processEvents()
