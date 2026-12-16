# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Undo and Redo bring the selection back (UX-CANVAS-07, the part left open in PR #562).

After Undo of a delete the items that come back are selected again, on the harness canvas and
in the block diagram of the System tab, and scrolled into view when they are off screen: the
person sees what the Undo brought back and can act on it at once. Redo gives the selection there
was before the Undo. The Workbench windows that make harness changes (Devices, Library, Add
connector, Connect, Connect pins, Solder joint) take Ctrl+Z and Ctrl+Shift+Z (Ctrl+Y) as the main
window does, with the same note in the status bar; the windows whose changes are no harness edits
(Types, Config, Standards) do not, so that Ctrl+Z there never takes back a harness edit unseen.

The device `OBC` and all values here are EXAMPLE data, not a real design."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import QPointF
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QWidget

from hds.blocks import FILE_NAME
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.commands import DocStore, conn_id, wire_id
from hds.gui.main_window import MainWindow
from hds.library import import_device
from hds.yaml_writer import HarnessDoc

ROOT = Path(__file__).resolve().parents[2]
TABLE = ROOT / "tests" / "fixtures" / "devices" / "obc_example.csv"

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


def _harness(store: DocStore) -> None:
    """J1 and J2 with one wire between them; no undo steps."""

    def build(d: HarnessDoc) -> None:
        d.add_connector("J1", "1-4")
        d.add_connector("J2", "1-4")
        assert d.add_wire(("J1", "1"), ("J2", "1")) == ("W1", 1)

    store.apply("Set up", build)
    store.undo_stack.clear()


# ---- the harness ---------------------------------------------------------------------------
def test_undo_of_a_delete_selects_what_came_back_and_redo_gives_the_selection_after(
    window: MainWindow,
) -> None:
    store = window.store
    _harness(store)
    gone = [conn_id("J2"), wire_id("W1", 1)]
    store.select(gone)
    assert window.delete_selection()
    assert "J2" not in store.doc.connectors and store.selection == []
    window.undo()
    assert "J2" in store.doc.connectors
    assert store.selection == gone
    QApplication.processEvents()
    assert window.canvas.blocks["J2"].isSelected()  # the canvas shows it too
    assert all(w.isSelected() for w in window.canvas._wire_items("W1", 1))
    window.redo()
    assert "J2" not in store.doc.connectors and store.selection == []
    window.undo()
    assert store.selection == gone


def test_undo_of_an_add_gives_back_the_selection_before_it(window: MainWindow) -> None:
    store = window.store
    _harness(store)
    store.select([conn_id("J1")])
    store.apply("Add J3", lambda d: d.add_connector("J3", "1-2"))
    store.select([conn_id("J3")])  # the new connector is selected, as the Workbench does
    window.undo()
    assert store.selection == [conn_id("J1")]
    window.redo()
    assert store.selection == [conn_id("J3")]


def test_each_undo_gives_the_selection_of_its_own_step(window: MainWindow) -> None:
    """Undo after Undo steps back through the selection that each step had before it."""
    store = window.store
    _harness(store)
    store.select([conn_id("J1"), conn_id("J2")])
    store.apply("Rename", lambda d: d.rename_connector("J2", "J9"))
    store.select([conn_id("J9")])
    store.apply("Delete J9", lambda d: d.remove_connector("J9"))
    window.undo()
    assert store.selection == [conn_id("J9")]
    window.undo()
    assert store.selection == [conn_id("J1"), conn_id("J2")]


def test_undo_scrolls_the_canvas_to_what_came_back(window: MainWindow) -> None:
    store = window.store
    _harness(store)
    QApplication.processEvents()
    canvas = window.canvas
    store.select([conn_id("J2")])
    assert window.delete_selection()
    canvas.centerOn(QPointF(50_000, 50_000))  # far away from every block
    QApplication.processEvents()
    seen = canvas.mapToScene(canvas.viewport().rect()).boundingRect()
    assert not seen.intersects(canvas.items_rect([conn_id("J2")]))
    window.undo()
    QApplication.processEvents()
    seen = canvas.mapToScene(canvas.viewport().rect()).boundingRect()
    assert seen.contains(canvas.items_rect([conn_id("J2")]))


def test_undo_does_not_move_the_view_when_the_items_are_in_view(window: MainWindow) -> None:
    store = window.store
    _harness(store)
    QApplication.processEvents()
    canvas = window.canvas
    canvas.show_items([conn_id("J1"), conn_id("J2")])
    QApplication.processEvents()
    store.select([conn_id("J2")])
    assert window.delete_selection()
    QApplication.processEvents()
    before = (canvas.horizontalScrollBar().value(), canvas.verticalScrollBar().value())
    window.undo()
    QApplication.processEvents()
    assert (canvas.horizontalScrollBar().value(), canvas.verticalScrollBar().value()) == before


# ---- the block diagram on the System tab -------------------------------------------------
@pytest.fixture
def editor(tmp_path: Path, qtbot: Any) -> BlockEditor:
    folder = tmp_path / "project"
    folder.mkdir()
    (folder / FILE_NAME).write_text(SMALL, encoding="utf-8")
    window = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(window)
    window.load()
    window.resize(1300, 800)
    window.show()
    QApplication.processEvents()
    return window


def test_undo_of_a_delete_in_the_diagram_selects_what_came_back(editor: BlockEditor) -> None:
    keys = ["block:Payload", "interface:IF-1"]
    editor.canvas.select(keys)
    assert editor.delete_selection() == 2
    assert editor.diagram.block("Payload") is None and editor.canvas.selected == []
    editor.undo_stack.undo()
    assert editor.diagram.block("Payload") is not None
    assert editor.canvas.selected == keys
    editor.undo_stack.redo()
    assert editor.diagram.block("Payload") is None and editor.canvas.selected == []
    editor.undo_stack.undo()
    assert editor.canvas.selected == keys


def test_undo_of_a_move_in_the_diagram_selects_the_moved_block(editor: BlockEditor) -> None:
    editor.canvas.select(["block:PCDU"])
    assert editor.apply(lambda d: d.move(["PCDU"], 10.0, 0.0), "Move PCDU", ["block:PCDU"])
    editor.canvas.select([])  # the person clicks on empty ground
    editor.undo_stack.undo()
    assert editor.canvas.selected == ["block:PCDU"]


def test_undo_scrolls_the_diagram_to_what_came_back(editor: BlockEditor) -> None:
    canvas = editor.canvas
    canvas.select(["block:Payload"])
    assert editor.delete_selection() == 1
    canvas.centerOn(QPointF(-40_000, -40_000))
    QApplication.processEvents()
    editor.undo_stack.undo()
    QApplication.processEvents()
    seen = canvas.mapToScene(canvas.viewport().rect()).boundingRect()
    box = canvas.box_of("block:Payload")
    assert box is not None
    assert seen.contains(QPointF(box.x + box.width / 2, box.y + box.height / 2))


# ---- the windows of the Workbench ---------------------------------------------------------
def _shortcut(widget: QWidget, standard: QKeySequence.StandardKey) -> QShortcut:
    keys = QKeySequence.keyBindings(standard)
    found = [s for s in widget.findChildren(QShortcut) if s.key() in keys]
    assert found, f"no {standard} key in {type(widget).__name__}"
    return found[0]


def test_ctrl_z_in_the_devices_window_undoes_the_add(window: MainWindow, tmp_path: Path) -> None:
    import_device(TABLE, tmp_path / "lib", "OBC")
    config = tmp_path / "config"
    config.mkdir()
    (config / "library.json").write_text(json.dumps({"folder": "../lib"}), encoding="utf-8")
    window.set_config_dir(config)
    devices = window.show_devices()
    QApplication.processEvents()
    devices.device_list.setCurrentItem(devices.device_list.topLevelItem(0))
    added = devices.add_selected()
    assert added and set(window.store.doc.connectors) == set(added)
    what = window.store.undo_stack.undoText()
    # a key press needs an active window, which offscreen and xvfb may not give
    _shortcut(devices, QKeySequence.StandardKey.Undo).activated.emit()
    assert not window.store.doc.connectors
    assert window.statusBar().currentMessage() == S.UNDONE.format(what=what)
    _shortcut(devices, QKeySequence.StandardKey.Redo).activated.emit()
    assert set(window.store.doc.connectors) == set(added)
    assert window.store.selection == [conn_id(c) for c in added]


@pytest.mark.parametrize(
    "open_it",
    [
        lambda w: w.show_devices(),
        lambda w: w.show_library(),
        lambda w: w.add_connector(),
        lambda w: w.connect_pins(),
        lambda w: w.ask_solder_joint(),
        lambda w: (w.store.select([conn_id("J1"), conn_id("J2")]), w.connect_by_signals())[1],
    ],
    ids=["devices", "library", "add_connector", "connect_pins", "solder_joint", "connect"],
)
def test_the_harness_windows_take_undo_and_redo(window: MainWindow, open_it: Any) -> None:
    _harness(window.store)
    window.store.apply("Add J3", lambda d: d.add_connector("J3", "1-2"))
    dialog = open_it(window)
    QApplication.processEvents()
    _shortcut(dialog, QKeySequence.StandardKey.Undo).activated.emit()
    assert "J3" not in window.store.doc.connectors
    _shortcut(dialog, QKeySequence.StandardKey.Redo).activated.emit()
    assert "J3" in window.store.doc.connectors


def test_undo_in_a_harness_window_undoes_the_harness_also_on_the_system_tab(
    window: MainWindow,
) -> None:
    """The Devices window adds to the harness: its Ctrl+Z takes back the harness, never the
    block diagram, whichever tab the main window shows."""
    _harness(window.store)
    window.store.apply("Add J3", lambda d: d.add_connector("J3", "1-2"))
    dialog = window.show_devices()
    window.tabs.setCurrentWidget(window.system)
    QApplication.processEvents()
    _shortcut(dialog, QKeySequence.StandardKey.Undo).activated.emit()
    assert "J3" not in window.store.doc.connectors
