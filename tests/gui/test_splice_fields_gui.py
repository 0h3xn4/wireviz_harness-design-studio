# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Fields and splices in the Workbench: the Inspector edits the interface of a connector, the
description of a pin and "Shared by design" (sidecar `shared: true`); the pin table has the
columns Description and Shared; a splice shows its termination (crimp splice, solder joint or
not set); "Split wire at a splice" (Edit menu, the menu of a wire on the canvas and of the Wires
tab) cuts a wire at a new splice in one undo step and selects the splice. Each edit is one undo
step; the `.yml` stays pure WireViz. EXAMPLE data only."""

from __future__ import annotations

import copy
import io
from contextlib import redirect_stdout
from pathlib import Path

import yaml
from PySide6.QtWidgets import QApplication, QCheckBox, QComboBox, QLineEdit

from hds.gui import strings as S
from hds.gui.commands import conn_id, pin_id, wire_id
from hds.gui.main_window import MainWindow
from hds.gui.pin_table import PinTableDialog
from hds.yaml_writer import HarnessDoc
from wireviz import wireviz


def _harness(doc: HarnessDoc) -> None:
    doc.add_connector("J1", "1-3", type="EXAMPLE plug")
    doc.add_connector("J2", "1-3")
    doc.add_wire(("J1", "1"), ("J2", "1"), colour="RD", signal="PWR_EX")
    doc.add_wire(("J1", "2"), ("J2", "2"))


def _window(window: MainWindow) -> MainWindow:
    window.store.apply("set-up", _harness)
    window.store.undo_stack.clear()
    return window


def _type(window: MainWindow, key: str, text: str) -> None:
    editor = window.inspector.editors[key]
    assert isinstance(editor, QLineEdit)
    editor.setText(text)
    editor.setModified(True)
    editor.editingFinished.emit()


def _choose(box: QComboBox, value: str) -> None:
    index = box.findData(value)
    assert index >= 0, value
    box.setCurrentIndex(index)
    box.activated.emit(index)


def _upstream(path: Path) -> set[str]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert set(data) <= {"connectors", "cables", "connections", "metadata"}
    with redirect_stdout(io.StringIO()):
        harness = wireviz.parse(copy.deepcopy(data), return_types="harness")
    return set(harness.connectors)


# ---- the Inspector -------------------------------------------------------------------------------
def test_interface_description_and_shared_are_fields(window: MainWindow) -> None:
    store = _window(window).store
    store.select([conn_id("J1")])
    QApplication.processEvents()
    assert window.inspector.editors["interface"].accessibleName() == "Interface"
    _type(window, "interface", "UART1 (EXAMPLE)")
    assert store.doc.meta.connector("J1").interface == "UART1 (EXAMPLE)"
    store.select([pin_id("J1", "1")])
    QApplication.processEvents()
    _type(window, "description", "Power in (EXAMPLE)")
    assert store.doc.meta.pin("J1", "1").description == "Power in (EXAMPLE)"
    check = window.inspector.editors["shared"]
    assert isinstance(check, QCheckBox) and not check.isChecked()
    assert check.text() == S.SHARED_BY_DESIGN and check.accessibleName() == S.SHARED_BY_DESIGN
    check.click()
    assert store.doc.meta.pin("J1", "1").shared is True
    assert store.undo_stack.count() == 3
    side = yaml.safe_load(store.doc.to_meta() or "{}")
    assert side["pins"]["J1"]["1"] == {"description": "Power in (EXAMPLE)", "shared": True}
    check.click()  # not ticked: the key goes
    assert store.doc.meta.pin("J1", "1").shared is None
    store.undo_stack.undo()
    assert check.isChecked()
    store.undo_stack.undo()
    assert not check.isChecked() and store.doc.meta.pin("J1", "1").shared is None


def test_the_pin_table_has_description_and_shared(window: MainWindow) -> None:
    store = _window(window).store
    dialog = window.show_pin_table("J1")
    assert isinstance(dialog, PinTableDialog)
    headers = dialog.model.headers
    assert headers[-3:] == ["Description", S.SHARED_COLUMN, S.NOTES_COLUMN]
    first = headers.index("Description")
    assert dialog.paste_cells(0, first, [["EX one", "true"], ["EX two", "no"]])
    assert store.undo_stack.count() == 1
    assert store.doc.meta.pin("J1", "1").shared is True
    assert store.doc.meta.pin("J1", "2").shared is False
    assert dialog.model.rows[0][first:] == ["EX one", "true", ""]
    assert dialog.model.rows[1][first:] == ["EX two", "false", ""]
    assert not dialog.paste_cells(2, first + 1, [["maybe"]])
    assert "Shared" in dialog.outcome.text() and "true or false" in dialog.outcome.text()
    assert store.undo_stack.count() == 1


# ---- splices -------------------------------------------------------------------------------------
def test_a_new_splice_shows_its_termination(window: MainWindow, tmp_path: Path) -> None:
    store = _window(window).store
    sid = window.add_splice()
    assert sid == "S1" and store.selection == [conn_id("S1")]
    QApplication.processEvents()
    box = window.inspector.editors["splice_termination"]
    assert isinstance(box, QComboBox)
    assert [box.itemText(i) for i in range(box.count())] == [
        S.NOT_SET,
        "crimp splice",
        "solder joint",
        S.ADD_TYPE_ITEM,  # to the Types window (REC-17)
    ]
    assert box.currentIndex() == 0
    _choose(box, "solder")
    assert store.doc.meta.pin("S1", "1").termination == "solder"
    assert store.undo_stack.count() == 2  # add, then set
    _choose(box, "")
    assert "S1" not in store.doc.meta.pins
    store.undo_stack.undo()
    assert box.currentText() == "solder joint"
    store.select([conn_id("J1")])
    QApplication.processEvents()
    assert "splice_termination" not in window.inspector.editors  # only for a splice
    store.apply("wire", lambda d: d.add_wire(("J1", "3"), ("S1", "1")))
    path = tmp_path / "splice.yml"
    store.save(path)
    assert "S1" in _upstream(path)


def test_split_wire_from_the_menu_of_a_wire_on_the_canvas(
    window: MainWindow, tmp_path: Path
) -> None:
    store = _window(window).store
    canvas = window.canvas
    item = canvas.wire_item("W1", 1)
    point = canvas.mapFromScene(item.mapToScene(item.path().pointAtPercent(0.5)))
    assert canvas.wire_menu(canvas.mapFromScene(-90000, -90000)) is None  # no wire there
    menu = canvas.wire_menu(point)
    assert menu is not None and store.selection == [wire_id("W1", 1)]
    assert [a.text() for a in menu.actions()][0] == "Split wire at a splice"
    menu.actions()[0].trigger()
    assert store.undo_stack.count() == 1
    assert store.undo_stack.undoText() == S.UNDO_SPLIT_WIRE.format(cable="W1", wire="1")
    assert store.selection == [conn_id("S1")]
    QApplication.processEvents()
    assert "splice_termination" in window.inspector.editors
    w1 = store.doc.wire("W1", 1)
    assert (w1.from_connector, w1.to_connector) == ("J1", "S1")
    new = [w for w in store.doc.wires() if w.from_connector == "S1"]
    assert [(w.to_connector, str(w.to_pin)) for w in new] == [("J2", "1")]
    assert "S1" in store.doc.meta.layout and "S1" in canvas.blocks
    path = tmp_path / "split.yml"
    store.save(path)
    assert _upstream(path) == {"J1", "J2", "S1"}
    store.undo_stack.undo()
    assert "S1" not in store.doc.connectors and "S1" not in canvas.blocks
    w1 = store.doc.wire("W1", 1)
    assert (w1.from_connector, w1.to_connector) == ("J1", "J2")


def test_split_wire_from_the_wires_tab(window: MainWindow) -> None:
    store = _window(window).store
    action = window.actions_["split_wire"]
    assert action in window.wires.view.actions()
    store.select([wire_id("W2", 1)])
    action.trigger()
    assert store.selection == [conn_id("S1")] and store.undo_stack.count() == 1
    assert store.doc.wire("W2", 1).to_connector == "S1"


def test_split_wire_needs_one_wire(window: MainWindow) -> None:
    store = _window(window).store
    for selection in ([], [conn_id("J1")], [wire_id("W1", 1), wire_id("W2", 1)]):
        store.select(selection)
        assert window.split_wire() is None
        assert window.statusBar().currentMessage() == S.SELECT_ONE_WIRE
    assert store.undo_stack.count() == 0
    window.store.new()
    assert not window.actions_["split_wire"].isEnabled()  # an empty harness has no wire
