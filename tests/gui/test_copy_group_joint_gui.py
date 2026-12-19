# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The editing features of wave 10 in the Workbench (EXAMPLE data only):

- Copy, Cut and Paste (Edit menu, Ctrl+C, Ctrl+X, Ctrl+V on the canvas): the selected connectors
  and the wires between them go to the system clipboard as text (`hds.clipboard.copy_items`); Paste
  adds them with free names in ONE undo step where they cover no block, and selects them; Cut
  is a copy and a removal in ONE undo step. In a text field the keys keep their text meaning. A
  text without `CLIPBOARD_MARK`, or with bad data, changes nothing and tells why.
- Group into one cable, Group into a bundle and Ungroup cable (Wires tab and the menu of a wire
  on the canvas), each ONE undo step.
- Add solder joint…: a small dialog with the number of inputs and outputs; the canvas shows the
  pins.
- Connect pins… in the menu of a connector (that connector is From) and in the toolbar.
- The Quantity field of the library window adds that many connectors in ONE undo step."""

from __future__ import annotations

import shutil
from collections.abc import Callable
from pathlib import Path

import pytest
import yaml
from PySide6.QtCore import QPoint
from PySide6.QtGui import QGuiApplication, QKeySequence
from PySide6.QtWidgets import QApplication, QLabel, QLineEdit, QMenu, QToolButton, QWidget

from hds.clipboard import CLIPBOARD_MARK, copy_items
from hds.gui import strings as S
from hds.gui.commands import cable_id, conn_id, wire_id
from hds.gui.edit_dialogs import ConnectPinsDialog, JointDialog
from hds.gui.harness_canvas_items import AddPinItem, free_offset, row_shapes
from hds.gui.library_window import LibraryWindow
from hds.gui.main_window import MainWindow
from hds.meta import Point
from hds.yaml_writer import HarnessDoc
from wireviz import wireviz

EXAMPLE_LIBRARY = Path(__file__).resolve().parents[1] / "fixtures" / "library"


def _harness(doc: HarnessDoc) -> bool:
    doc.add_connector("J1", "1-4", type="EXAMPLE plug")
    doc.add_connector("J2", "1-4", type="EXAMPLE socket")
    doc.add_connector("J3", "1-2")
    doc.add_wire(("J1", "1"), ("J2", "1"), colour="RD", signal="PWR_EX")
    doc.add_wire(("J1", "2"), ("J2", "2"), colour="BK")
    doc.add_wire(("J1", "3"), ("J3", "1"), cable="C1", colour="WH")
    doc.add_wire(("J1", "4"), ("J3", "2"), cable="C1", colour="GN")
    doc.meta.layout["J1"] = Point(0, 0)
    doc.meta.layout["J2"] = Point(400, 0)
    doc.meta.layout["J3"] = Point(0, 300)
    return True


def _filled(window: MainWindow) -> MainWindow:
    assert window.store.apply("set-up", _harness)
    window.store.undo_stack.clear()
    window.tabs.setCurrentWidget(window.harness_page)
    QApplication.processEvents()
    return window


def _overlaps(window: MainWindow, names: list[str]) -> list[tuple[str, str]]:
    blocks = window.canvas.blocks
    return [
        (a, b)
        for a in names
        for b in blocks
        if b not in names
        and blocks[a].sceneBoundingRect().intersects(blocks[b].sceneBoundingRect())
    ]


def _check_pure(tmp_path: Path, doc: HarnessDoc) -> None:
    """The file parses and renders with upstream WireViz."""
    path = tmp_path / "out.yml"
    doc.save(path)
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    harness = wireviz.parse(data, return_types="harness")
    assert harness is not None


# ---- copy, cut and paste -----------------------------------------------------------------------


def test_copy_puts_the_selection_on_the_clipboard(window: MainWindow) -> None:
    store = _filled(window).store
    store.select([conn_id("J1"), conn_id("J2")])
    text = window.copy()
    assert text is not None and text.startswith(CLIPBOARD_MARK)
    assert QGuiApplication.clipboard().text() == text
    assert store.undo_stack.count() == 0  # a copy changes nothing
    store.select([wire_id("W1", 1)])
    assert window.copy() is None
    assert window.statusBar().currentMessage() == S.SELECT_TO_COPY


def test_paste_places_and_selects_the_new_blocks_in_one_undo_step(
    window: MainWindow, tmp_path: Path
) -> None:
    store = _filled(window).store
    store.select([conn_id("J1"), conn_id("J2")])
    window.copy()
    wires = len(store.doc.wires())
    pasted = window.paste()
    assert pasted is not None
    names = [n for n in pasted if n in store.doc.connectors]
    assert len(names) == 2 and not {"J1", "J2", "J3"} & set(names)
    assert store.undo_stack.count() == 1
    assert store.selection == [conn_id(n) for n in names]
    assert len(store.doc.wires()) == wires + 2  # the two wires between J1 and J2
    QApplication.processEvents()
    assert not _overlaps(window, names)
    # near the copied blocks, and in the same arrangement
    a, b = (store.doc.meta.layout[n] for n in names)
    assert b.x - a.x == 400 and b.y == a.y
    assert 0 < a.x < 1000 and 0 < a.y < 1000
    _check_pure(tmp_path, store.doc)
    store.undo_stack.undo()
    assert list(store.doc.connectors) == ["J1", "J2", "J3"]
    # a second paste goes to a new free place
    again = window.paste()
    assert again is not None
    QApplication.processEvents()
    assert not _overlaps(window, [n for n in again if n in store.doc.connectors])


def test_paste_of_another_window_goes_to_the_middle_of_the_view(window: MainWindow) -> None:
    store = _filled(window).store
    text = copy_items(store.doc, ["J3"])
    QGuiApplication.clipboard().setText(text)
    names = window.paste()
    assert names is not None and len(names) == 1
    QApplication.processEvents()
    assert not _overlaps(window, names)
    view = window.canvas.mapToScene(window.canvas.viewport().rect()).boundingRect()
    assert view.intersects(window.canvas.block(names[0]).sceneBoundingRect())


def test_cut_is_a_copy_and_one_undo_step(window: MainWindow) -> None:
    store = _filled(window).store
    store.select([conn_id("J2"), cable_id("C1")])
    assert window.cut()
    assert store.undo_stack.count() == 1
    assert "J2" not in store.doc.connectors and "C1" not in store.doc.cables
    assert not any(w.cable == "C1" for w in store.doc.wires())
    assert QGuiApplication.clipboard().text().startswith(CLIPBOARD_MARK)
    names = window.paste()  # the names are free again
    assert names is not None and "J2" in names and "C1" in names
    store.undo_stack.undo()
    store.undo_stack.undo()
    assert list(store.doc.connectors) == ["J1", "J2", "J3"] and "C1" in store.doc.cables


def test_a_paste_that_is_not_ours_or_bad_changes_nothing(window: MainWindow) -> None:
    store = _filled(window).store
    before = store.doc.to_yaml()
    QGuiApplication.clipboard().setText("J1\tJ2\nno harness here")
    assert window.paste() is None
    assert window.statusBar().currentMessage() == S.CLIPBOARD_NOT_HDS
    QGuiApplication.clipboard().setText(CLIPBOARD_MARK + "\nconnectors: [not, a, mapping\n")
    assert window.paste() is None
    message = window.statusBar().currentMessage()
    assert message.startswith(S.UNDO_PASTE_ITEMS + ":") and len(message) > 30
    assert store.doc.to_yaml() == before and store.undo_stack.count() == 0


def _press(
    qtbot: object, window: MainWindow, widget: QWidget, key: object, done: Callable[[], bool]
) -> None:
    """Give the focus to the widget and press the key until it is done.

    The GUI tests run in parallel on one X server, so a window of another test can take the
    focus between two steps; a key that found no focus changes nothing and is pressed again."""

    def step() -> bool:
        if not done():
            window.activateWindow()
            widget.setFocus()
            if widget.hasFocus():
                qtbot.keySequence(widget, key)  # type: ignore[attr-defined]
        return done()

    qtbot.waitUntil(step)  # type: ignore[attr-defined]


def test_the_keys_act_on_the_canvas_and_keep_their_meaning_in_a_text_field(
    window: MainWindow, qtbot: object
) -> None:
    store = _filled(window).store
    window.activateWindow()
    qtbot.waitActive(window)  # type: ignore[attr-defined]
    canvas = window.canvas
    clipboard = QGuiApplication.clipboard()
    keys = QKeySequence.StandardKey
    clipboard.clear()
    store.select([conn_id("J3")])
    _press(qtbot, window, canvas, keys.Copy, lambda: clipboard.text().startswith(CLIPBOARD_MARK))
    _press(qtbot, window, canvas, keys.Paste, lambda: store.undo_stack.count() == 1)
    assert len(store.doc.connectors) == 4
    new = [i for i in store.selection if i != conn_id("J3")]
    assert len(new) == 1
    _press(qtbot, window, canvas, keys.Cut, lambda: store.undo_stack.count() == 2)
    assert len(store.doc.connectors) == 3
    # a field of the Inspector: the keys copy and paste its text, the harness stays
    store.select([conn_id("J1")])
    QApplication.processEvents()
    field = window.inspector.editors["id"]
    assert isinstance(field, QLineEdit)
    field.selectAll()
    _press(qtbot, window, field, keys.Copy, lambda: clipboard.text() == "J1")
    copied = copy_items(store.doc, ["J3"])
    clipboard.setText(copied)
    field.selectAll()
    _press(qtbot, window, field, keys.Paste, lambda: field.text().startswith(CLIPBOARD_MARK))
    assert store.undo_stack.count() == 2 and len(store.doc.connectors) == 3
    field.setText("J1")
    # the Edit menu entries act on the field that has the focus
    clipboard.setText("J9")

    def menu_paste() -> bool:
        window.activateWindow()
        field.setFocus()
        field.selectAll()
        window.actions_["paste"].trigger()
        return field.text() == "J9"

    qtbot.waitUntil(menu_paste)  # type: ignore[attr-defined]
    assert store.undo_stack.count() == 2


def test_the_wires_table_pastes_copied_connectors_and_keeps_its_rows(window: MainWindow) -> None:
    store = _filled(window).store
    QGuiApplication.clipboard().setText(copy_items(store.doc, ["J3"]))
    window.tabs.setCurrentWidget(window.wires)
    window.wires.view.setFocus()
    window.actions_["paste"].trigger()
    assert len(store.doc.connectors) == 4 and store.undo_stack.count() == 1
    # Copy in the table gives its rows as text
    store.select([wire_id("W1", 1)])
    window.actions_["copy"].trigger()
    assert QGuiApplication.clipboard().text().startswith("From\tTo")


def test_free_offset_finds_a_free_place() -> None:
    from PySide6.QtCore import QPointF, QRectF

    taken = [QRectF(0, 0, 200, 100), QRectF(250, 0, 200, 100)]
    shapes = row_shapes([2, 2])
    offset = free_offset(taken, shapes, QPointF(0, 0))
    assert offset.x() > 0 and offset.x() == offset.y()
    for s in shapes:
        assert not any(s.translated(offset).intersects(r) for r in taken)
    assert free_offset([], shapes, QPointF(5, 7)) == QPointF(5, 7)


# ---- group wires, ungroup a cable --------------------------------------------------------------


@pytest.mark.parametrize("bundle", [False, True], ids=["cable", "bundle"])
def test_group_wires_into_one_cable_is_one_undo_step(
    window: MainWindow, tmp_path: Path, bundle: bool
) -> None:
    store = _filled(window).store
    store.select([wire_id("W1", 1), wire_id("W2", 1)])
    cable = window.actions_["group_bundle" if bundle else "group_cable"]
    cable.trigger()
    assert store.undo_stack.count() == 1
    (new,) = [i for i in store.selection]
    name = new.removeprefix("cable:")
    assert name in store.doc.cables and "W1" not in store.doc.cables
    assert (store.doc.cables[name].get("category") == "bundle") is bundle
    assert sorted(w.wire for w in store.doc.wires() if w.cable == name) == [1, 2]
    _check_pure(tmp_path, store.doc)
    store.undo_stack.undo()
    assert {"W1", "W2"} <= set(store.doc.cables)


def test_group_needs_two_wires_and_ungroup_one_cable(window: MainWindow) -> None:
    store = _filled(window).store
    store.select([wire_id("W1", 1)])
    assert window.group_wires() is None
    assert window.statusBar().currentMessage() == S.SELECT_TWO_WIRES
    store.select([wire_id("W1", 1), wire_id("C1", 1)])
    assert window.ungroup_cable() is None
    assert window.statusBar().currentMessage() == S.SELECT_ONE_CABLE
    assert store.undo_stack.count() == 0


def test_ungroup_cable_is_one_undo_step(window: MainWindow, tmp_path: Path) -> None:
    store = _filled(window).store
    store.select([cable_id("C1")])
    window.actions_["ungroup_cable"].trigger()
    assert store.undo_stack.count() == 1
    assert "C1" not in store.doc.cables
    chosen = store.selection
    assert len(chosen) == 2 and all(i.startswith("wire:") for i in chosen)
    _check_pure(tmp_path, store.doc)


def test_the_menus_of_a_wire_and_the_wires_tab_group_and_ungroup(window: MainWindow) -> None:
    _filled(window)
    texts = [S.ACTIONS[k][0] for k in ("group_cable", "group_bundle", "ungroup_cable")]
    table = [a.text() for a in window.wires.view.actions()]
    assert all(t in table for t in texts)
    canvas = window.canvas
    item = canvas.wire_item("C1", 1)
    pos = canvas.mapFromScene(item.path().pointAtPercent(0.5))
    menu = canvas.wire_menu(pos)
    assert menu is not None
    shown = [a.text() for a in menu.actions()]
    assert shown == [S.ACTIONS["split_wire"][0], *texts]
    menu.deleteLater()


# ---- solder joint -------------------------------------------------------------------------------


def test_add_solder_joint_shows_its_pins_and_is_one_undo_step(
    window: MainWindow, tmp_path: Path
) -> None:
    store = _filled(window).store
    dialog = window.ask_solder_joint()
    assert isinstance(dialog, JointDialog) and dialog.isVisible() and not dialog.isModal()
    assert (dialog.inputs.minimum(), dialog.inputs.maximum(), dialog.inputs.value()) == (1, 64, 2)
    assert (dialog.outputs.minimum(), dialog.outputs.maximum(), dialog.outputs.value()) == (
        1,
        64,
        1,
    )
    dialog.inputs.setValue(4)
    cid = dialog.submit()
    assert cid is not None and not dialog.isVisible()
    assert store.undo_stack.count() == 1 and store.selection == [conn_id(cid)]
    assert store.doc.pins(cid) == ["IN1", "IN2", "IN3", "IN4", "OUT"]
    QApplication.processEvents()
    block = window.canvas.block(cid)
    assert not block.is_splice and block.is_joint
    assert {p for p, _ in block.dots} == {"IN1", "IN2", "IN3", "IN4", "OUT"}
    assert not [c for c in block.rows.childItems() if isinstance(c, AddPinItem)]
    assert not _overlaps(window, [cid])
    assert "1 splices" in window.canvas.accessibleDescription()
    _check_pure(tmp_path, store.doc)
    store.undo_stack.undo()
    assert cid not in store.doc.connectors


def test_the_dialog_asks_inputs_and_outputs_and_the_undo_names_both(
    window: MainWindow, tmp_path: Path
) -> None:
    """R96: 14 inputs and 2 outputs in one joint; the undo text and the message name both."""
    store = _filled(window).store
    dialog = window.ask_solder_joint()
    labels = [w.text() for w in dialog.findChildren(QLabel)]
    assert S.JOINT_INPUTS in labels and S.JOINT_OUTPUTS in labels
    dialog.inputs.setValue(1)
    assert dialog.outputs.value() == 2  # at least 3 pins: one in, one out is a splice
    dialog.inputs.setValue(14)
    cid = dialog.submit()
    assert cid is not None and store.undo_stack.count() == 1
    assert store.doc.pins(cid)[-3:] == ["IN14", "OUT1", "OUT2"]
    assert store.undo_stack.undoText() == S.UNDO_ADD_JOINT.format(n=14, m=2)
    assert window.statusBar().currentMessage() == S.ADDED_JOINT.format(cid=cid, n=14, m=2)
    QApplication.processEvents()
    assert {"OUT1", "OUT2"} <= {p for p, _ in window.canvas.block(cid).dots}
    _check_pure(tmp_path, store.doc)
    # the next time the dialog starts again at 2 inputs and 1 output
    dialog = window.ask_solder_joint()
    assert (dialog.inputs.value(), dialog.outputs.value()) == (2, 1)


def _joint_menu(window: MainWindow, cid: str) -> QMenu:
    canvas = window.canvas
    QApplication.processEvents()
    pos = canvas.mapFromScene(canvas.block(cid).sceneBoundingRect().center())
    menu = canvas.block_menu(pos)
    assert menu is not None and canvas.menu_cid == cid
    return menu


def test_add_output_in_the_menu_of_a_joint_is_one_undo_step(window: MainWindow) -> None:
    store = _filled(window).store
    cid = window.add_solder_joint(2, 1)
    assert cid is not None
    assert store.apply("wire", lambda d: d.add_wire((cid, "OUT"), ("J3", "1")))
    store.undo_stack.clear()
    canvas = window.canvas
    menu = _joint_menu(window, cid)
    actions = canvas.joint_pin_actions
    assert all(a in menu.actions() for a in actions.values())
    assert not actions[("output", False)].isEnabled()  # one output: nothing to remove
    assert not actions[("input", False)].isEnabled()  # 3 pins: the fewest
    actions[("output", True)].trigger()
    canvas.menu_cid = None
    menu.deleteLater()
    assert store.doc.pins(cid) == ["IN1", "IN2", "OUT1", "OUT2"]
    assert [w.to_connector for w in store.doc.wires_at(cid, "OUT1")] == ["J3"]  # it followed
    assert store.undo_stack.count() == 1
    assert store.undo_stack.undoText() == S.UNDO_JOINT_PIN.format(action="Add output", cid=cid)
    message = S.JOINT_PIN_DONE[True].format(pin="OUT2", cid=cid, n=2, m=2)
    assert window.statusBar().currentMessage() == message
    QApplication.processEvents()
    assert {"OUT1", "OUT2"} <= {p for p, _ in canvas.block(cid).dots}
    # remove the output with a wire: refused, the message names the wire
    assert canvas.change_joint(cid, "output", False) == "OUT2"
    assert store.doc.pins(cid) == ["IN1", "IN2", "OUT"]
    store.undo_stack.undo()
    assert store.apply("wire", lambda d: d.add_wire((cid, "OUT2"), ("J3", "2")))
    wire = store.doc.wires_at(cid, "OUT2")[0].id
    assert canvas.change_joint(cid, "output", False) is None
    assert wire in window.statusBar().currentMessage()
    assert store.doc.pins(cid) == ["IN1", "IN2", "OUT1", "OUT2"]
    store.undo_stack.undo()
    store.undo_stack.undo()
    assert store.doc.pins(cid) == ["IN1", "IN2", "OUT"]
    # a connector that is not a joint has no such items
    menu = _joint_menu(window, "J3")
    assert not set(actions.values()) & set(menu.actions())
    canvas.menu_cid = None
    menu.deleteLater()


def test_the_inspector_of_a_joint_adds_an_input(window: MainWindow) -> None:
    store = _filled(window).store
    cid = window.add_solder_joint(3, 2)
    assert cid is not None
    QApplication.processEvents()
    buttons = window.inspector.joint_buttons
    assert set(buttons) == {"input", "output"}
    assert buttons["input"].text() == S.JOINT_PIN_ACTIONS[("input", True)]
    buttons["input"].click()
    assert store.doc.pins(cid) == ["IN1", "IN2", "IN3", "IN4", "OUT1", "OUT2"]
    assert store.undo_stack.undoText() == S.UNDO_JOINT_PIN.format(action="Add input", cid=cid)
    store.select([conn_id("J1")])
    QApplication.processEvents()
    assert not window.inspector.joint_buttons  # a connector has none


def test_the_joint_is_in_the_toolbar_and_the_insert_menu(window: MainWindow) -> None:
    action = window.actions_["add_solder_joint"]
    tools = [b.defaultAction() for b in window.toolbar.findChildren(QToolButton)]
    assert action in tools and action.iconText() == S.JOINT_ICON_TEXT
    insert = next(a.menu() for a in window.menuBar().actions() if a.text() == S.MENU_INSERT)
    keys = [a for a in insert.actions() if not a.isSeparator()]  # type: ignore[union-attr]
    add_splice = keys.index(window.actions_["add_splice"])
    assert keys[add_splice + 1] is action


# ---- connect pins from a connector ---------------------------------------------------------------


def test_the_menu_of_a_connector_connects_its_pins(window: MainWindow) -> None:
    store = _filled(window).store
    store.select([conn_id("J1"), conn_id("J2")])
    canvas = window.canvas
    block = canvas.block("J2")
    pos = canvas.mapFromScene(block.sceneBoundingRect().center())
    menu = canvas.block_menu(pos)
    assert menu is not None and menu.accessibleName() == S.CONNECTOR_MENU
    assert window.actions_["connect_pins"] in menu.actions()
    assert canvas.menu_cid == "J2"
    assert store.selection == [conn_id("J1"), conn_id("J2")]  # it was in the selection
    window.actions_["connect_pins"].trigger()
    dialog = window.dialogs["connect_pins"]
    assert isinstance(dialog, ConnectPinsDialog)
    assert dialog.from_cid.currentText() == "J2" and dialog.to_cid.currentText() != "J2"
    canvas.menu_cid = None
    menu.deleteLater()
    # a block that is not selected is selected first; the toolbar has the button
    pos = canvas.mapFromScene(canvas.block("J3").sceneBoundingRect().center())
    menu = canvas.block_menu(pos)
    assert menu is not None and store.selection == [conn_id("J3")]
    assert window.connect_pins("J3").from_cid.currentText() == "J3"
    canvas.menu_cid = None
    menu.deleteLater()
    tools = [b.defaultAction() for b in window.toolbar.findChildren(QToolButton)]
    assert window.actions_["connect_pins"] in tools
    assert canvas.block_menu(QPoint(-5000, -5000)) is None


# ---- several parts at once ----------------------------------------------------------------------


def test_quantity_adds_connectors_in_a_row_in_one_undo_step(
    window: MainWindow, tmp_path: Path
) -> None:
    folder = tmp_path / "lib"
    shutil.copytree(EXAMPLE_LIBRARY, folder)
    store = window.store
    window.actions_["library"].trigger()
    dialog = window.dialogs["library"]
    assert isinstance(dialog, LibraryWindow)
    dialog.folder.edit.setText(str(folder))
    QApplication.processEvents()
    q = dialog.quantity
    assert (q.minimum(), q.maximum(), q.value()) == (1, 50, 1) and q.isEnabled()
    assert q.accessibleName() == S.QUANTITY
    q.setValue(4)
    first = dialog.add_selected()
    assert first == "J1" and store.undo_stack.count() == 1
    names = ["J1", "J2", "J3", "J4"]
    assert store.selection == [conn_id(n) for n in names]
    points = [store.doc.meta.layout[n] for n in names]
    assert len({p.y for p in points}) == 1
    assert [p.x for p in points] == sorted(p.x for p in points) and len({p.x for p in points}) == 4
    QApplication.processEvents()
    assert not _overlaps(window, names[:1]) and not _overlaps(window, names[1:2])
    assert dialog.outcome.text() == S.ADDED_ENTRIES.format(
        cids=", ".join(names),
        entry=dialog.selected_entry().name,  # type: ignore[union-attr]
    )
    _check_pure(tmp_path, store.doc)
    store.undo_stack.undo()
    assert not store.doc.connectors
    assert dialog.select_entry("terminal_pair", "device")
    assert not q.isEnabled()  # a device: Edit > Devices… adds it


def test_a_group_that_the_core_refuses_shows_why_and_changes_nothing(window: MainWindow) -> None:
    store = _filled(window).store
    assert store.apply("gauge", lambda d: d.set_wire("W1", 1, gauge="0.5 mm2") or True)
    store.undo_stack.clear()
    before = store.doc.to_yaml()
    store.select([wire_id("W1", 1), wire_id("W2", 1)])
    assert window.group_wires() is None
    message = window.statusBar().currentMessage()
    assert message.startswith(S.UNDO_GROUP_CABLE.format(n=2) + ":") and len(message) > 40
    assert store.doc.to_yaml() == before and store.undo_stack.count() == 0


# ---- treat a connector as a solder joint ------------------------------------------------------


def test_treat_as_solder_joint_is_a_check_item_of_the_connector_menu(
    window: MainWindow, tmp_path: Path
) -> None:
    store = _filled(window).store
    canvas = window.canvas
    pos = canvas.mapFromScene(canvas.block("J3").sceneBoundingRect().center())
    menu = canvas.block_menu(pos)
    assert menu is not None and canvas.joint_action in menu.actions()
    assert canvas.joint_action.isCheckable() and not canvas.joint_action.isChecked()
    canvas.joint_action.trigger()  # checks it: J3 is one node now
    canvas.menu_cid = None
    menu.deleteLater()
    assert store.undo_stack.count() == 1 and store.doc.is_joint("J3")
    assert store.undo_stack.undoText() == S.UNDO_SET_JOINT.format(cid="J3")
    assert {store.doc.meta.pin("J3", p).termination for p in ("1", "2")} == {"solder"}
    QApplication.processEvents()
    assert canvas.block("J3").is_joint  # still drawn with its pins
    # the Inspector shows the termination; crimp is chosen there
    store.select([conn_id("J3")])
    QApplication.processEvents()
    assert "splice_termination" in window.inspector.editors
    assert "joint" not in window.inspector.editors
    _check_pure(tmp_path, store.doc)
    # the menu shows it checked; a second click makes J3 a connector again
    menu = canvas.block_menu(pos)
    assert menu is not None and canvas.joint_action.isChecked()
    canvas.joint_action.trigger()
    canvas.menu_cid = None
    menu.deleteLater()
    assert not store.doc.is_joint("J3") and store.undo_stack.count() == 2
    # a `style: simple` splice has no such item: its one pin is one node already
    sid = window.store.apply("splice", lambda d: d.add_splice(None))
    assert sid is not None
    QApplication.processEvents()
    splice = canvas.block(sid)
    menu = canvas.block_menu(canvas.mapFromScene(splice.sceneBoundingRect().center()))
    assert menu is not None and canvas.joint_action not in menu.actions()
    canvas.menu_cid = None
    menu.deleteLater()


def test_a_paste_whose_picture_the_target_lacks_shows_why(
    window: MainWindow, tmp_path: Path
) -> None:
    """A part with a picture, copied in another folder: WireViz does not find the picture next
    to the target harness, and the paste tells so and changes nothing."""
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    (tmp_path / "a" / "part.png").write_bytes(b"EXAMPLE")
    source = tmp_path / "a" / "a.yml"
    source.write_text("connectors:\n  J1:\n    pins: [1, 2]\n    image:\n      src: part.png\n")
    text = copy_items(HarnessDoc.load(source), ["J1"])
    target = tmp_path / "b" / "b.yml"
    target.write_text("connectors:\n  X1:\n    pins: [1]\n")
    assert window.open_file(target)
    before = window.store.doc.to_yaml()
    QGuiApplication.clipboard().setText(text)
    assert window.paste() is None
    message = window.statusBar().currentMessage()
    assert message.startswith(S.UNDO_PASTE_ITEMS + ":") and "part.png was not found" in message
    assert window.store.doc.to_yaml() == before and window.store.undo_stack.count() == 0
