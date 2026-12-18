# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Ports and bend points made by hand on the System tab: everything an example holds can be made
again in the tool (Burki, 2026-12-17).

- Add port… (the menu of a block, the Add menu) writes a connector into the block's device in
  the connector library, makes the device, and the library when the project has none; Edit
  port… (a double-click on a port) renames it or changes its interface; Remove port takes it
  away. A port that harnesses plug into asks first. Each is one undo step that writes the
  device files back.
- The bend points of the selected link have handles: drag to move, drag the link to add one,
  double-click to take one away, Straighten link for all; each one undo step.

The devices and names are EXAMPLE data."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from hds.block_ports import Port
from hds.blocks import FILE_NAME, load_blocks
from hds.gui.block_dialogs import PortDialog
from hds.gui.block_editor import BlockEditor
from hds.gui.main_window import MainWindow
from hds.library import find_device, load_library

PLAN = """\
format: 1
title: Hand-made ports (EXAMPLE)
blocks:
  OBC: {type: flight, models: [FM], x: 0, y: 0, width: 200, height: 80}
  Battery simulator: {type: egse, x: 400, y: 0, width: 200, height: 80}
interfaces:
- {id: IF-1, from: Battery simulator, to: OBC, name: 28 V power (EXAMPLE), type: power}
"""


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "project"
    folder.mkdir()
    (folder / FILE_NAME).write_text(PLAN, encoding="utf-8")
    return folder


def _editor(window: MainWindow, project: Path) -> BlockEditor:
    blocks = window.show_block_diagram(project)
    assert blocks is not None
    QApplication.processEvents()
    return blocks


def _ports(blocks: BlockEditor, block: str) -> list[tuple[str, str | None]]:
    return [(p.connector, p.interface) for p in blocks.canvas.ports.get(block, ())]


def test_add_a_port_to_a_block_without_library(window: MainWindow, project: Path) -> None:
    blocks = _editor(window, project)
    asked: list[Path] = []
    blocks.ask_make_library = lambda folder: asked.append(folder) or True  # type: ignore[method-assign]
    blocks.canvas.select(["block:OBC"])
    assert blocks.actions_["add_port"].isEnabled()
    assert blocks.actions_["add_port"] in blocks.canvas.block_actions
    assert blocks.add_port("OBC", "J1", "28 V power (EXAMPLE)") == "J1"
    assert asked == [project / "library"]
    config = json.loads((project / "config" / "library.json").read_text("utf-8"))
    assert config["folder"] == "../library"
    assert find_device(load_library(project / "library"), "OBC").connectors == ["J1"]
    # the port is on the block at once and serves the link of its interface name
    assert _ports(blocks, "OBC") == [("J1", "28 V power (EXAMPLE)")]
    assert ("OBC", "J1") in blocks.canvas.port_items
    assert [p.links for p in blocks.canvas.ports["OBC"]] == [("IF-1",)]
    assert "J1" not in (project / FILE_NAME).read_text("utf-8")  # rule 1: no connector there
    assert "Added port J1 to OBC" in blocks.last_message
    # one undo step: the device file goes, redo writes it again
    blocks.undo_stack.undo()
    assert not (project / "library" / "OBC.yml").exists() and _ports(blocks, "OBC") == []
    blocks.undo_stack.redo()
    assert _ports(blocks, "OBC") == [("J1", "28 V power (EXAMPLE)")]


def test_a_block_whose_name_is_no_file_name_gets_a_device(
    window: MainWindow, project: Path
) -> None:
    blocks = _editor(window, project)
    blocks.ask_make_library = lambda _f: True  # type: ignore[method-assign]
    assert blocks.add_port("Battery simulator", "J1", "28 V power (EXAMPLE)") == "J1"
    assert (project / "library" / "Battery_simulator.yml").is_file()
    block = load_blocks(project / FILE_NAME).block("Battery simulator")
    assert block is not None and block.library == "Battery_simulator"
    assert _ports(blocks, "Battery simulator") == [("J1", "28 V power (EXAMPLE)")]
    blocks.undo_stack.undo()  # the library device of the block goes with the port
    assert load_blocks(project / FILE_NAME).block("Battery simulator").library is None  # type: ignore[union-attr]


def test_no_library_no_port(window: MainWindow, project: Path) -> None:
    blocks = _editor(window, project)
    blocks.ask_make_library = lambda _f: False  # type: ignore[method-assign]
    assert blocks.add_port("OBC", "J1", None) is None
    assert not (project / "config").exists()
    assert "no connector library" in blocks.last_message


def test_the_dialog_proposes_a_free_name_and_the_open_link(
    window: MainWindow, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    blocks = _editor(window, project)
    blocks.ask_make_library = lambda _f: True  # type: ignore[method-assign]
    blocks.add_port("OBC", "J1", None)
    seen: list[PortDialog] = []

    def run(dialog: PortDialog) -> int:
        seen.append(dialog)
        return PortDialog.DialogCode.Accepted

    monkeypatch.setattr(PortDialog, "exec", run)
    blocks.canvas.select(["block:OBC"])
    assert blocks.add_port() == "J2"
    dialog = seen[0]
    assert dialog.values() == ("J2", "28 V power (EXAMPLE)")
    dialog.name.setText("J1")  # a name the device has: Add is off and the window says why
    assert not dialog.problem.isHidden() and "J1 already" in dialog.problem.text()


def test_edit_and_remove_a_port(window: MainWindow, project: Path) -> None:
    blocks = _editor(window, project)
    blocks.ask_make_library = lambda _f: True  # type: ignore[method-assign]
    blocks.add_port("OBC", "J1", None)
    assert blocks.edit_port("OBC", "J1", name="J5", interface="28 V power (EXAMPLE)") == "J5"
    assert _ports(blocks, "OBC") == [("J5", "28 V power (EXAMPLE)")]
    blocks.undo_stack.undo()
    assert _ports(blocks, "OBC") == [("J1", None)]
    blocks.undo_stack.redo()
    asked: list[str] = []
    blocks.ask_remove_device = lambda b, d, c: asked.append(d) or True  # type: ignore[method-assign]
    assert blocks.remove_port("OBC", "J5")
    assert asked == ["OBC"]  # the last port: the device file goes too, so it asks (HF2-21)
    assert _ports(blocks, "OBC") == [] and not (project / "library" / "OBC.yml").exists()
    assert (project / "library" / "OBC.yml.bak").is_file()
    assert "OBC.yml.bak kept" in blocks.last_message
    blocks.undo_stack.undo()
    assert _ports(blocks, "OBC") == [("J5", "28 V power (EXAMPLE)")]


def test_a_double_click_on_a_port_asks_for_it(window: MainWindow, project: Path) -> None:
    blocks = _editor(window, project)
    blocks.ask_make_library = lambda _f: True  # type: ignore[method-assign]
    blocks.add_port("OBC", "J1", "28 V power (EXAMPLE)")
    got: list[tuple[str, str]] = []
    blocks.canvas.port_edit_requested.disconnect()
    blocks.canvas.port_edit_requested.connect(lambda b, c: got.append((b, c)))
    canvas = blocks.canvas
    canvas.resize(900, 600)
    canvas.fit()
    QApplication.processEvents()
    _item, at = canvas.port_items[("OBC", "J1")]
    QTest.mouseDClick(
        canvas.viewport(),
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        canvas.mapFromScene(at),
    )
    assert got == [("OBC", "J1")]


def test_a_port_that_harnesses_use_asks_first(window: MainWindow, project: Path) -> None:
    blocks = _editor(window, project)
    blocks.ask_make_library = lambda _f: True  # type: ignore[method-assign]
    blocks.add_port("OBC", "J1", None)
    real = blocks.canvas.ports
    built = Port("OBC", "J1", None, ("IF-1",), ("IF-1",), ("W001.yml",))
    blocks.canvas.ports = {"OBC": (built,)}
    asked: list[str] = []
    blocks.ask_port_built = lambda port, what: asked.append(what) or False  # type: ignore[method-assign]
    assert not blocks.remove_port("OBC", "J1")
    assert asked and "unchanged" in blocks.last_message
    assert (project / "library" / "OBC.yml").exists()
    blocks.canvas.ports = real


def test_bend_points_of_a_link(window: MainWindow, project: Path) -> None:
    blocks = _editor(window, project)
    canvas = blocks.canvas
    canvas.resize(900, 600)
    canvas.fit()
    canvas.select(["interface:IF-1"])
    assert canvas.bend_items == {}  # no bend points yet
    for key in ("add_bend", "straighten"):
        assert blocks.actions_[key] in canvas.link_actions
    canvas.add_bend("IF-1", (300.0, 160.0))
    assert blocks.diagram.interface("IF-1").route == ((300.0, 160.0),)  # type: ignore[union-attr]
    assert "route" in (project / FILE_NAME).read_text("utf-8")  # written at once
    assert list(canvas.bend_items) == [("IF-1", 0)]
    # drag the handle: it moves (one undo step)
    vp = canvas.viewport()
    start = canvas.mapFromScene(QPointF(300.0, 160.0))
    end = canvas.mapFromScene(QPointF(300.0, 220.0))
    QTest.mousePress(vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
    QTest.mouseMove(vp, end)
    QTest.mouseRelease(vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end)
    route = blocks.diagram.interface("IF-1").route  # type: ignore[union-attr]
    assert len(route) == 1 and route[0][1] == pytest.approx(220.0, abs=10)
    blocks.undo_stack.undo()
    assert blocks.diagram.interface("IF-1").route == ((300.0, 160.0),)  # type: ignore[union-attr]
    # a double-click on the handle takes it away
    canvas.select(["interface:IF-1"])
    QTest.mouseDClick(vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
    assert blocks.diagram.interface("IF-1").route == ()  # type: ignore[union-attr]
    blocks.undo_stack.undo()
    canvas.select(["interface:IF-1"])
    assert blocks.actions_["straighten"].isEnabled()
    blocks.straighten_selected()
    assert blocks.diagram.interface("IF-1").route == ()  # type: ignore[union-attr]
    assert "route" not in (project / FILE_NAME).read_text("utf-8")
