# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The WireViz part fields of a connector and of a cable in the Inspector (G1 of the example
coverage: each element of an example is made in the Workbench): `pn`, `manufacturer` and `mpn`
of a connector, the `type` and the part fields of a cable, one value for each wire of a bundle.
Each edit is one undo step and stays pure WireViz. EXAMPLE data only."""

from __future__ import annotations

import copy

import pytest
import yaml

from hds.gui.commands import DocStore, cable_id, conn_id
from hds.gui.inspector import Inspector
from hds.yaml_writer import DocError, HarnessDoc
from wireviz import wireviz


def _harness(doc: HarnessDoc) -> None:
    doc.add_connector("J1", "1-4")
    doc.add_connector("J2", "1-4")
    doc.add_wire(("J1", "1"), ("J2", "1"), cable="C1", colour="RD")
    doc.add_wire(("J1", "2"), ("J2", "2"), cable="C1", colour="BK")


@pytest.fixture
def ins(store: DocStore) -> Inspector:
    inspector = Inspector(store)
    store.apply("set-up", _harness)
    return inspector


def _data(store: DocStore) -> dict:
    data = yaml.safe_load(store.doc.to_yaml())
    wireviz.parse(copy.deepcopy(data), return_types="harness")  # upstream reads it
    return data


def test_a_connector_takes_the_part_fields_of_the_bom(store: DocStore, ins: Inspector) -> None:
    store.select([conn_id("J1"), conn_id("J2")])
    count = store.undo_stack.count()
    assert ins.set_value("bom_pn", "FS-DS09-F")
    assert ins.set_value("bom_manufacturer", "EXAMPLE")
    assert ins.set_value("bom_mpn", "EX-DS09S-BS")
    assert store.undo_stack.count() == count + 3
    for cid in ("J1", "J2"):
        c = _data(store)["connectors"][cid]
        assert (c["pn"], c["manufacturer"], c["mpn"]) == ("FS-DS09-F", "EXAMPLE", "EX-DS09S-BS")
    assert store.doc.meta.connector("J1").manufacturer is None  # the sidecar field is its own
    store.select([conn_id("J1")])
    assert ins.editors["bom_pn"].text() == "FS-DS09-F"  # type: ignore[union-attr]
    assert ins.set_value("bom_pn", "")
    assert "pn" not in _data(store)["connectors"]["J1"]


def test_a_cable_takes_its_type_and_one_part_for_each_wire_of_a_bundle(
    store: DocStore, ins: Inspector
) -> None:
    store.select([cable_id("C1")])
    assert ins.set_value("cable_type", "Wire bundle")
    assert ins.set_value("bom_pn", "EX-CBL-2")
    c = _data(store)["cables"]["C1"]
    assert (c["type"], c["pn"]) == ("Wire bundle", "EX-CBL-2")
    assert not ins.set_value("bom_pn", "FS-W22, FS-W22")  # a cable is not a bundle
    assert _data(store)["cables"]["C1"]["pn"] == "EX-CBL-2"
    store.apply("bundle", lambda d: d.cables["C1"].__setitem__("category", "bundle"))
    store.select([cable_id("C1")])
    assert ins.set_value("bom_pn", "FS-W22, FS-W22")
    assert ins.set_value("bom_manufacturer", "EXAMPLE, EXAMPLE")
    c = _data(store)["cables"]["C1"]
    assert c["pn"] == ["FS-W22", "FS-W22"] and c["manufacturer"] == ["EXAMPLE", "EXAMPLE"]
    assert ins.editors["bom_pn"].text() == "FS-W22, FS-W22"  # type: ignore[union-attr]


def test_the_cable_edit_refuses_the_keys_of_the_wire_edits() -> None:
    doc = HarnessDoc()
    _harness(doc)
    for key in ("wirecount", "colors", "gauge", "length", "shield", "category"):
        with pytest.raises(DocError):
            doc.set_cable("C1", **{key: "x"})
    with pytest.raises(DocError):
        doc.set_cable("C9", type="x")
