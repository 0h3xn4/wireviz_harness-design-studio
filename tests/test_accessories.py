# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The accessories of a connector or a cable (roadmap R6, REQ-ACC-01): the WireViz
`additional_components` list, edited by `HarnessDoc.set_accessory` and
`HarnessDoc.set_accessory_cells`. The `.yml` stays pure WireViz and upstream WireViz puts each
accessory in its BOM. EXAMPLE data only."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from hds.adapter import parse_harness
from hds.yaml_writer import (
    ACCESSORY_COLUMN_KEYS,
    ACCESSORY_KEYS,
    QTY_MULTIPLIERS,
    DocError,
    HarnessDoc,
)
from wireviz.DataClasses import AdditionalComponent, Cable, Connector


def bench() -> HarnessDoc:
    d = HarnessDoc()
    d.add_connector("J1", "1-4")
    d.add_connector("J2", "1-4")
    d.add_wire(("J1", "1"), ("J2", "1"), cable="C1", colour="WH")
    d.add_wire(("J1", "2"), ("J2", "2"), cable="C1", colour="GN")
    d.set_wire("C1", 1, length="1.5 m")
    return d


def test_the_columns_and_multipliers_are_those_of_upstream_wireviz() -> None:
    fields = set(AdditionalComponent.__dataclass_fields__)
    assert set(ACCESSORY_KEYS) <= fields
    assert set(fields) - set(ACCESSORY_KEYS) == {"bgcolor"}  # a colour: kept, not edited
    connector = Connector("X", pins=[1, 2])
    for word in QTY_MULTIPLIERS["connector"]:
        connector.get_qty_multiplier(word)  # upstream knows each word
    cable = Cable("W", wirecount=1, length=1)
    for word in QTY_MULTIPLIERS["cable"]:
        cable.get_qty_multiplier(word)


def test_a_new_accessory_starts_with_its_type() -> None:
    d = bench()
    assert d.accessories("connector", "J1") == []
    d.set_accessory("connector", "J1", 0, "type", "Backshell")
    d.set_accessory("connector", "J1", 0, "mpn", "BS-EX-9")
    d.set_accessory("connector", "J1", 0, "qty", "1")
    assert d.connectors["J1"]["additional_components"] == [
        {"type": "Backshell", "qty": 1, "mpn": "BS-EX-9"}
    ]
    with pytest.raises(DocError, match="type"):
        d.set_accessory("connector", "J1", 1, "mpn", "X")  # the new row: the type first
    assert len(d.accessories("connector", "J1")) == 1


def test_an_empty_type_removes_the_accessory_and_an_empty_cell_its_key() -> None:
    d = bench()
    d.set_accessory("cable", "C1", 0, "type", "Sleeve")
    d.set_accessory("cable", "C1", 0, "subtype", "braided")
    d.set_accessory("cable", "C1", 1, "type", "Label")
    d.set_accessory("cable", "C1", 0, "subtype", "")
    assert d.accessories("cable", "C1") == [{"type": "Sleeve"}, {"type": "Label"}]
    d.set_accessory("cable", "C1", 0, "type", None)
    assert d.accessories("cable", "C1") == [{"type": "Label"}]
    d.set_accessory("cable", "C1", 0, "type", "")
    assert "additional_components" not in d.cables["C1"]  # no empty list in the file


def test_quantity_and_multiplier_are_checked() -> None:
    d = bench()
    d.set_accessory("cable", "C1", 0, "type", "Heat shrink")
    d.set_accessory("cable", "C1", 0, "qty", "0.25")
    d.set_accessory("cable", "C1", 0, "unit", "m")
    d.set_accessory("cable", "C1", 0, "qty_multiplier", "length")
    assert d.accessories("cable", "C1") == [
        {"type": "Heat shrink", "qty": 0.25, "unit": "m", "qty_multiplier": "length"}
    ]
    for text in ("two", "0", "-1", "nan", "inf"):
        with pytest.raises(DocError, match="quantity"):
            d.set_accessory("cable", "C1", 0, "qty", text)
    with pytest.raises(DocError, match="wirecount"):  # a connector word on a cable
        d.set_accessory("cable", "C1", 0, "qty_multiplier", "pincount")
    d.set_accessory("connector", "J1", 0, "type", "Contact")
    with pytest.raises(DocError, match="pincount"):
        d.set_accessory("connector", "J1", 0, "qty_multiplier", "length")
    d.set_accessory("connector", "J1", 0, "qty_multiplier", "populated")
    assert d.accessories("connector", "J1")[0]["qty_multiplier"] == "populated"


def test_a_number_like_part_number_stays_text(tmp_path: Path) -> None:
    d = bench()
    d.set_accessory("connector", "J1", 0, "type", "Label")
    d.set_accessory("connector", "J1", 0, "pn", "0042")
    yml, _ = d.save(tmp_path / "h.yml")
    data = yaml.safe_load(yml.read_text("utf-8"))
    assert data["connectors"]["J1"]["additional_components"] == [{"type": "Label", "pn": "0042"}]


def test_unknown_names_and_keys_are_refused() -> None:
    d = bench()
    with pytest.raises(DocError, match="J9"):
        d.set_accessory("connector", "J9", 0, "type", "Backshell")
    with pytest.raises(DocError, match="C9"):
        d.set_accessory("cable", "C9", 0, "type", "Sleeve")
    d.set_accessory("connector", "J1", 0, "type", "Backshell")
    with pytest.raises(DocError):
        d.set_accessory("connector", "J1", 0, "bgcolor", "RD")
    with pytest.raises(DocError):
        d.set_accessory("connector", "J1", 5, "type", "Backshell")  # no such row


def test_a_colour_of_the_file_is_kept() -> None:
    d = HarnessDoc.from_yaml(
        "connectors:\n"
        "  J1:\n"
        "    pins: [1]\n"
        "    additional_components:\n"
        "      - type: Boot\n"
        "        bgcolor: RD\n"
        "connections:\n"
        "  - [J1]\n"
    )
    d.set_accessory("connector", "J1", 0, "type", "Strain relief boot")
    assert d.accessories("connector", "J1") == [{"type": "Strain relief boot", "bgcolor": "RD"}]


def test_a_paste_sets_a_block_of_cells_and_adds_rows() -> None:
    d = bench()
    d.set_accessory("cable", "C1", 0, "type", "Sleeve")
    d.set_accessory_cells(
        "cable",
        "C1",
        0,
        0,
        [["Sleeve", "braided", "1", "", "length"], ["Label", "", "2", "pcs"]],
    )
    assert d.accessories("cable", "C1") == [
        {"type": "Sleeve", "subtype": "braided", "qty": 1, "qty_multiplier": "length"},
        {"type": "Label", "qty": 2, "unit": "pcs"},
    ]
    with pytest.raises(DocError, match="type"):  # a pasted row needs a type
        d.set_accessory_cells("cable", "C1", 0, 0, [["", "x"]])
    with pytest.raises(DocError, match="column"):  # wider than the table (with the Part, R146)
        d.set_accessory_cells("cable", "C1", 0, len(ACCESSORY_COLUMN_KEYS) - 1, [["a", "b"]])


def test_the_accessories_reach_the_wireviz_bom(tmp_path: Path) -> None:
    d = bench()
    d.set_accessory("connector", "J1", 0, "type", "Backshell")
    d.set_accessory("connector", "J1", 0, "mpn", "BS-EX-9")
    d.set_accessory("connector", "J1", 1, "type", "Contact")
    d.set_accessory("connector", "J1", 1, "qty_multiplier", "pincount")
    d.set_accessory("cable", "C1", 0, "type", "Sleeve")
    d.set_accessory("cable", "C1", 0, "qty_multiplier", "length")
    d.check()  # upstream WireViz reads it
    yml, meta = d.save(tmp_path / "h.yml")
    assert meta is None  # all of it is WireViz data
    harness = parse_harness(yml)
    rows = {(e["description"], e["mpn"]): e["qty"] for e in harness.bom()}
    assert rows[("Backshell", "BS-EX-9")] == 1
    assert rows[("Contact", None)] == 4  # J1 has 4 pins
    assert rows[("Sleeve", None)] == 1.5  # 1 x the length of C1
