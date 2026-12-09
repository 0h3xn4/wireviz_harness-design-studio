# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Edit > Connect pins… (`hds.gui.edit_dialogs.ConnectPinsDialog`): From connector and pins, a
cable and its wires, To connector and pins, as lists and ranges. The list shows the wires before
they are added; "Add wires" adds them all in ONE undo step; a problem shows its reason and
nothing is added. The window is also in the menu of the Wires tab. EXAMPLE data only."""

from __future__ import annotations

import copy
from pathlib import Path

import pytest
import yaml
from PySide6.QtWidgets import QApplication, QTreeWidgetItem

from hds.gui import strings as S
from hds.gui.commands import DocStore, conn_id, wire_id
from hds.gui.edit_dialogs import ConnectPinsDialog
from hds.gui.main_window import MainWindow
from hds.yaml_writer import HarnessDoc
from wireviz import wireviz


def _harness(doc: HarnessDoc) -> None:
    doc.add_connector("J1", "1-24", type="EXAMPLE plug")
    doc.add_connector("J2", "1-24", type="EXAMPLE socket")
    doc.add_wire(("J1", "20"), ("J2", "20"), cable="C1")


@pytest.fixture
def dialog(qtbot: object, store: DocStore) -> ConnectPinsDialog:
    store.apply("set-up", _harness)
    store.undo_stack.clear()
    store.select([conn_id("J1"), conn_id("J2")])
    d = ConnectPinsDialog(store)
    qtbot.addWidget(d)  # type: ignore[attr-defined]
    d.present()
    return d


def _rows(d: ConnectPinsDialog) -> list[list[str]]:
    out = []
    for i in range(d.preview.topLevelItemCount()):
        item = d.preview.topLevelItem(i)
        assert isinstance(item, QTreeWidgetItem)
        out.append([item.text(c) for c in range(d.preview.columnCount())])
    return out


def _fill(d: ConnectPinsDialog, a: str, cable: str, wires: str, b: str) -> None:
    d.from_pins.setText(a)
    d.cable.setEditText(cable)
    d.wires.setText(wires)
    d.to_pins.setText(b)


def test_the_menu_opens_it_with_the_selected_connectors(window: MainWindow) -> None:
    window.store.apply("set-up", _harness)
    window.store.select([conn_id("J2"), conn_id("J1")])
    window.actions_["connect_pins"].trigger()
    d = window.dialogs["connect_pins"]
    assert isinstance(d, ConnectPinsDialog) and d.isVisible()
    assert (d.from_cid.currentText(), d.to_cid.currentText()) == ("J2", "J1")
    assert d.outcome.text() == S.TYPE_THE_PINS and not d.add_button.isEnabled()
    assert window.actions_["connect_pins"] in window.wires.view.actions()  # the Wires tab menu
    assert window.connect_pins() is d  # one window


def test_the_preview_shows_the_wires_before_ok(dialog: ConnectPinsDialog, store: DocStore) -> None:
    _fill(dialog, "1-4", "", "", "24-21")
    assert _rows(dialog) == [
        ["J1:1", "W1 (new)", "1", "J2:24"],
        ["J1:2", "W2 (new)", "1", "J2:23"],
        ["J1:3", "W3 (new)", "1", "J2:22"],
        ["J1:4", "W4 (new)", "1", "J2:21"],
    ]
    assert dialog.outcome.text() == S.N_WIRES_TO_ADD.format(n=4)
    assert dialog.add_button.isEnabled()
    assert store.undo_stack.count() == 0  # the preview changes nothing
    _fill(dialog, "1-3,7", "C1", "", "5-8")
    assert [r[1:3] for r in _rows(dialog)] == [["C1", "2"], ["C1", "3"], ["C1", "4"], ["C1", "5"]]


def test_ok_adds_all_wires_in_one_undo_step(dialog: ConnectPinsDialog, store: DocStore) -> None:
    _fill(dialog, "1-3", "C1", "9,5,2", "24-22")
    made = dialog.add()
    assert made == [("C1", 9), ("C1", 5), ("C1", 2)]
    assert store.undo_stack.count() == 1
    assert store.undo_stack.undoText() == S.UNDO_CONNECT_PINS.format(a="J1", b="J2", n=3)
    assert store.selection == [wire_id("C1", 9), wire_id("C1", 5), wire_id("C1", 2)]
    assert dialog.from_pins.text() == "" and _rows(dialog) == []  # ready for the next lines
    assert dialog.outcome.text().startswith(S.ADDED_WIRES.format(n=3))
    ends = {(w.cable, w.wire): (w.from_pin, w.to_pin) for w in store.wires()}
    assert ends[("C1", 5)] == ("2", "23")
    store.undo_stack.undo()
    assert [(w.cable, w.wire) for w in store.wires()] == [("C1", 1)]
    store.undo_stack.redo()
    assert len(store.wires()) == 4


def test_a_single_to_pin_takes_all_wires(dialog: ConnectPinsDialog, store: DocStore) -> None:
    _fill(dialog, "1-3", "", "", "24")
    assert [r[3] for r in _rows(dialog)] == ["J2:24"] * 3
    assert len(dialog.add()) == 3
    assert len(store.doc.wires_at("J2", "24")) == 3


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        (("1-3", "", "", "1-2"), "3 From pins and 2 To pins"),
        (("1,99", "", "", "1-2"), "J1 has no pin 99"),
        (("1-2", "C1", "1,2", "1-2"), "Wire 1 of C1 is in use"),
        (("1-2", "", "3,4", "1-2"), "need a cable"),
        (("1-3,2", "", "", "1-4"), "twice"),
        (("A1-B2", "", "", "1-2"), "different prefixes"),
    ],
    ids=["count", "unknown-pin", "used-wire", "no-cable", "twice", "bad-range"],
)
def test_a_problem_shows_its_reason_and_adds_nothing(
    dialog: ConnectPinsDialog, store: DocStore, fields: tuple[str, str, str, str], message: str
) -> None:
    _fill(dialog, *fields)
    assert message in dialog.outcome.text()
    assert _rows(dialog) == [] and not dialog.add_button.isEnabled()
    assert dialog.add() == []
    assert store.undo_stack.count() == 0


def test_the_boxes_follow_the_document(dialog: ConnectPinsDialog, store: DocStore) -> None:
    _fill(dialog, "1-2", "C1", "", "1-2")
    store.apply("k", lambda d: d.add_connector("P9", "1-2"))
    assert dialog.to_cid.findText("P9") >= 0
    assert dialog.cable.currentText() == "C1" and dialog.from_cid.currentText() == "J1"
    assert len(_rows(dialog)) == 2


def test_the_saved_file_parses_with_upstream_wireviz(
    dialog: ConnectPinsDialog, store: DocStore, tmp_path: Path
) -> None:
    _fill(dialog, "1-4", "C7", "", "24-21")
    assert len(dialog.add()) == 4
    _fill(dialog, "5", "", "", "5")
    assert len(dialog.add()) == 1
    path = tmp_path / "connected.yml"
    store.save(path)
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert set(data) == {"connectors", "cables", "connections"}
    harness = wireviz.parse(copy.deepcopy(data), return_types="harness")  # upstream, no hds
    assert harness.cables["C7"].wirecount == 4
    assert len(harness.cables["C7"].connections) == 4
    QApplication.processEvents()
