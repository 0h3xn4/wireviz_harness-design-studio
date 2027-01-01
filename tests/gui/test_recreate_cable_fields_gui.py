# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Cable and part fields that a blank project could not make in the Workbench (the recreate
audit, batches E and G): the part of a shield (REC-10), the name of a cable and the offer to
remove a cable that moved wires left empty (REC-11), the fields the cable maker reads: supplier,
supplier part number, colour, cable notes and the parts list lines of the harness (REC-12), a
one-wire bundle (REC-15) and "Add…" at the end of Termination and Harness kind (REC-17). Each
edit is one undo step and the file stays pure WireViz. EXAMPLE data only."""

from __future__ import annotations

import copy
import shutil
from pathlib import Path

import pytest
import yaml
from PySide6.QtWidgets import QApplication, QComboBox

from hds.gui import empty_cables
from hds.gui import strings as S
from hds.gui.commands import DocStore, cable_id, conn_id, pin_id, wire_id
from hds.gui.inspector import Inspector
from hds.gui.inspector_fields import ADD_TYPE
from hds.gui.main_window import MainWindow
from hds.meta import Waiver
from hds.yaml_writer import HarnessDoc
from wireviz import wireviz

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"
PARTS = {
    "FS-SPW-S": {"category": "shield", "description": "Overall shield (EXAMPLE)"},
    "FS-W22": {"category": "wire", "description": "Wire 22 AWG (EXAMPLE)"},
    "FS-DS09-F": {"category": "connector", "description": "D-sub 9 female (EXAMPLE)"},
}


def _harness(doc: HarnessDoc) -> None:
    doc.add_connector("J1", "1-4")
    doc.add_connector("J2", "1-4")
    for n, colour in ((1, "RD"), (2, "BK"), (3, "WH")):
        doc.add_wire(("J1", str(n)), ("J2", str(n)), cable="C1", colour=colour)
    doc.set_shield("C1", True)
    doc.set_shield_meta("C1", "shield_end_a", "360")
    doc.set_accessory("cable", "C1", 0, "type", "Heat shrink (EXAMPLE)")
    doc.set_accessory("cable", "C1", 0, "part_id", "FS-HS-MARK")
    doc.meta.waivers = [Waiver("wire-gauge", "C1:2", "EXAMPLE reason"), Waiver("x", "C1", "y")]


@pytest.fixture
def ins(store: DocStore) -> Inspector:
    inspector = Inspector(store, parts=lambda: copy.deepcopy(PARTS))
    store.apply("set-up", _harness)
    store.undo_stack.clear()
    return inspector


def _data(store: DocStore) -> dict:
    data = yaml.safe_load(store.doc.to_yaml())
    wireviz.parse(copy.deepcopy(data), return_types="harness")  # upstream reads it
    return data


# ---- REC-10: the part of the shield -------------------------------------------------------------
def test_the_shield_part_is_picked_on_the_cable(store: DocStore, ins: Inspector) -> None:
    store.select([cable_id("C1")])
    box = ins.editors["shield_part_id"]
    assert isinstance(box, QComboBox) and box.isEditable()
    listed = [box.itemText(i) for i in range(box.count())]
    assert "FS-SPW-S" in listed and "FS-W22" not in listed  # the shields of parts.json
    assert ins.set_value("shield_part_id", "FS-SPW-S")
    assert store.doc.meta.wire("C1", "s").part_id == "FS-SPW-S"
    assert store.doc.meta.wire("C1", "s").shield_end_a == "360"  # the ends stay
    assert store.undo_stack.count() == 1
    assert ins.part_notes["shield_part_id"].isVisibleTo(ins)
    assert "Overall shield" in ins.part_notes["shield_part_id"].text()
    side = store.doc.meta.to_dict()
    assert side["wires"]["C1"]["s"]["part_id"] == "FS-SPW-S"
    assert "part_id" not in _data(store)["cables"]["C1"]  # the sidecar, not the .yml
    store.undo_stack.undo()
    assert store.doc.meta.wire("C1", "s").part_id is None


def test_the_shield_part_needs_a_shield(store: DocStore, ins: Inspector) -> None:
    store.apply("no shield", lambda d: d.set_shield("C1", False))
    store.select([cable_id("C1")])
    assert not ins.set_value("shield_part_id", "FS-SPW-S")
    assert store.doc.meta.wires.get("C1", {}).get("s") is None


# ---- REC-11: the name of a cable ----------------------------------------------------------------
def test_a_cable_is_renamed_with_its_sidecar_and_waivers(store: DocStore, ins: Inspector) -> None:
    store.select([cable_id("C1")])
    assert ins.editors["cable_id"].text() == "C1"  # type: ignore[union-attr]
    assert ins.set_value("cable_id", "W1")
    assert store.selection == [cable_id("W1")]
    assert ins.editors["cable_id"].text() == "W1"  # type: ignore[union-attr]
    assert store.undo_stack.count() == 1
    assert store.undo_stack.undoText() == S.UNDO_RENAME.format(old="C1", new="W1")
    data = _data(store)
    assert list(data["cables"]) == ["W1"] and data["cables"]["W1"]["shield"] is True
    assert all("C1" not in item for entry in data["connections"] for item in entry)
    doc = store.doc
    assert doc.meta.wire("W1", "s").shield_end_a == "360"
    assert doc.accessory_part("cable", "W1", 0) == "FS-HS-MARK"
    assert [w.target for w in doc.meta.waivers] == ["W1:2", "W1"]
    store.undo_stack.undo()
    assert "C1" in store.doc.cables and store.doc.meta.waivers[0].target == "C1:2"


def test_a_cable_name_that_is_taken_or_empty_is_refused(store: DocStore, ins: Inspector) -> None:
    store.select([cable_id("C1")])
    assert not ins.set_value("cable_id", "J1")  # a connector has it
    assert not ins.set_value("cable_id", "")
    assert not ins.set_value("cable_id", "C 1")
    assert "C1" in store.doc.cables and store.undo_stack.count() == 0
    assert ins.set_value("cable_id", "c1")  # only the case: the same cable
    assert list(store.doc.cables) == ["c1"]


# ---- REC-11: a cable that moved wires left empty ------------------------------------------------
def test_moving_the_last_wire_offers_to_remove_the_empty_cable(
    store: DocStore, ins: Inspector, monkeypatch: pytest.MonkeyPatch
) -> None:
    store.apply("no shield", lambda d: d.set_shield("C1", False))
    asked: list[list[str]] = []
    answers = iter([False, True])

    def ask(_parent: object, cables: list[str]) -> bool:
        asked.append(list(cables))
        return next(answers)

    monkeypatch.setattr(empty_cables, "ask_remove", ask)
    store.select([wire_id("C1", 1), wire_id("C1", 2)])
    assert ins.set_value("cable", "W9")
    assert asked == []  # C1 keeps a wire: no question
    store.select([wire_id("C1", 3)])
    assert ins.set_value("cable", "W9")
    assert asked == [["C1"]]  # Keep: it stays, and the status line says so
    assert "C1" in store.doc.cables and store.doc.empty_cables() == ["C1"]
    store.undo_stack.undo()  # the move again, and this time Remove
    store.select([wire_id("C1", 3)])
    assert ins.set_value("cable", "W9")
    assert asked == [["C1"], ["C1"]]
    assert "C1" not in store.doc.cables
    assert "C1" not in store.doc.meta.accessories
    assert store.undo_stack.undoText() == S.UNDO_REMOVE_EMPTY_CABLES.format(cables="C1")
    store.undo_stack.undo()  # the removal is a step of its own
    assert "C1" in store.doc.cables and store.doc.wire("W9", 3).from_connector == "J1"


def test_the_wires_tab_offers_to_remove_the_empty_cable(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = window.store
    store.apply("set-up", _harness)
    store.apply("no shield", lambda d: d.set_shield("C1", False))
    store.apply("two wires", lambda d: [d.remove_wire("C1", 3), d.remove_wire("C1", 2)])
    monkeypatch.setattr(empty_cables, "ask_remove", lambda _p, cables: cables == ["C1"])
    assert window.wires.edit_wire(("C1", 1), "Cable", "W5")
    assert "C1" not in store.doc.cables and "W5" in store.doc.cables


def test_a_cable_that_never_had_wires_is_not_asked_about(store: DocStore) -> None:
    doc = HarnessDoc()
    _harness(doc)
    doc.cables["L1"] = {"wirecount": 2}  # a cable of the library, wires to come
    assert empty_cables.left_empty(doc, ["C1", "L1"]) == ["L1"]
    assert empty_cables.left_empty(doc, ["C1"]) == []


# ---- REC-15: a one-wire bundle ------------------------------------------------------------------
def test_group_into_a_bundle_takes_one_wire(window: MainWindow) -> None:
    store = window.store

    def set_up(doc: HarnessDoc) -> None:
        _harness(doc)
        doc.add_wire(("J1", "4"), ("J2", "4"), cable="W2", colour="GN")
        doc.set_cable("W2", type="Single wire (EXAMPLE)", pn="FS-W26")
        doc.set_accessory("cable", "W2", 0, "type", "Marker (EXAMPLE)")

    store.apply("set-up", set_up)
    store.select([wire_id("W2", 1)])
    QApplication.processEvents()
    window.actions_["group_bundle"].trigger()
    c = _data(store)["cables"]["W2"]  # its own name and all its data
    assert c["category"] == "bundle" and c["pn"] == "FS-W26" and c["additional_components"]
    assert store.selection == [cable_id("W2")]
    assert store.undo_stack.undoText() == S.UNDO_BUNDLE_ONE.format(wire="W2:1")
    window.actions_["group_bundle"].trigger()  # the cable is selected: already a bundle
    assert window.statusBar().currentMessage() == S.BUNDLE_ALREADY.format(cable="W2")
    # one wire of a bigger cable: a new one-wire bundle
    store.apply("no shield", lambda d: d.set_shield("C1", False))
    store.select([wire_id("C1", 1)])
    window.actions_["group_bundle"].trigger()
    new = store.selection[0].split(":", 1)[1]
    assert new not in ("C1", "W2")
    assert _data(store)["cables"][new]["category"] == "bundle"
    assert store.doc.wire(new, 1).from_connector == "J1"


def test_a_shielded_one_wire_cable_is_no_bundle() -> None:
    doc = HarnessDoc()
    doc.add_connector("J1", "1-2")
    doc.add_connector("J2", "1-2")
    doc.add_wire(("J1", "1"), ("J2", "1"), cable="W1")
    doc.set_shield("W1", True)
    with pytest.raises(ValueError, match="bundle has no shield"):
        doc.group_wires([("W1", 1)], bundle=True)
    with pytest.raises(ValueError, match="two wires"):
        doc.group_wires([("W1", 1)])  # one cable of one wire: not without a bundle


# ---- REC-12: the fields the cable maker reads ---------------------------------------------------
def test_the_supplier_and_colour_of_a_connector(store: DocStore, ins: Inspector) -> None:
    store.select([conn_id("J1")])
    assert ins.set_value("bom_supplier", "EXAMPLE supplier")
    assert ins.set_value("bom_spn", "0123-45")  # a text, also with a leading 0
    assert ins.set_value("body_colour", "bk")
    assert not ins.set_value("body_colour", "black")  # no colour code
    c = _data(store)["connectors"]["J1"]
    assert (c["supplier"], c["spn"], c["color"]) == ("EXAMPLE supplier", "0123-45", "BK")
    assert "body_colour" in ins.refused  # the refused text stays in its field (HF8-30)
    store.select([conn_id("J2")])
    store.select([conn_id("J1")])
    assert ins.editors["body_colour"].text() == "BK"  # type: ignore[union-attr]
    assert ins.set_value("body_colour", "")
    assert "color" not in _data(store)["connectors"]["J1"]


def test_the_supplier_colour_and_notes_of_a_cable(store: DocStore, ins: Inspector) -> None:
    store.select([cable_id("C1")])
    assert ins.set_value("bom_supplier", "EXAMPLE supplier")
    assert ins.set_value("bom_spn", "SPN-1")
    assert ins.set_value("body_colour", "GNYE")
    assert ins.set_value("cable_notes", "Route away from the heater (EXAMPLE)")
    c = _data(store)["cables"]["C1"]
    assert c["supplier"] == "EXAMPLE supplier" and c["spn"] == "SPN-1"
    assert c["color"] == "GNYE" and c["notes"] == "Route away from the heater (EXAMPLE)"
    assert store.undo_stack.count() == 4


def test_the_parts_list_lines_of_the_harness(store: DocStore, ins: Inspector) -> None:
    store.select([])
    table = ins.bom_items
    assert table is not None and table.objectName() == "inspector_bom_items"
    assert ins.set_bom_item_cell(0, 0, "Cable tie (EXAMPLE)")
    assert ins.set_bom_item_cell(0, 1, "12")
    assert ins.set_bom_item_cell(0, 3, "C1, J1")
    assert ins.set_bom_item_cell(0, 7, "EXAMPLE supplier")
    assert not ins.set_bom_item_cell(0, 1, "many")  # no number: refused
    assert not ins.set_bom_item_cell(1, 1, "2")  # a new line: its description first
    assert ins.paste_bom_items(1, 0, [["Label (EXAMPLE)", "2", "pcs"]])
    data = _data(store)
    assert data["additional_bom_items"] == [
        {
            "description": "Cable tie (EXAMPLE)",
            "qty": 12,
            "designators": ["C1", "J1"],
            "supplier": "EXAMPLE supplier",
        },
        {"description": "Label (EXAMPLE)", "qty": 2, "unit": "pcs"},
    ]
    harness = wireviz.parse(copy.deepcopy(data), return_types="harness")
    assert len(harness.additional_bom_items) == 2  # WireViz puts them into its BOM
    assert table.cells.rows[0][3] == "C1, J1"
    assert ins.set_bom_item_cell(0, 0, "")  # an empty description removes the line
    assert [a["description"] for a in store.doc.bom_items()] == ["Label (EXAMPLE)"]
    assert store.undo_stack.count() == 6


# ---- REC-17: a way from Termination and Harness kind to the Types window -----------------------
def test_add_in_termination_opens_the_types_window_at_its_list(
    window: MainWindow, tmp_path: Path
) -> None:
    root = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, root, ignore=shutil.ignore_patterns("inputs"))
    assert window.open_file(root / "W201.yml")
    store = window.store
    cid = next(iter(store.doc.connectors))
    pin = store.doc.pins(cid)[0]
    store.select([pin_id(cid, pin)])
    QApplication.processEvents()
    box = window.inspector.editors["termination"]
    assert isinstance(box, QComboBox)
    assert box.itemData(box.count() - 1) == ADD_TYPE
    assert box.itemText(box.count() - 1) == S.ADD_TYPE_ITEM
    before = box.currentData()
    steps = store.undo_stack.count()
    box.setCurrentIndex(box.count() - 1)
    box.activated.emit(box.count() - 1)
    QApplication.processEvents()
    types = window.dialogs.get("types")
    assert types is not None and types.isVisible()
    assert types.section.currentData() == "terminations"  # type: ignore[attr-defined]
    assert store.undo_stack.count() == steps  # no value was written
    assert box.currentData() == before
    types.close()
