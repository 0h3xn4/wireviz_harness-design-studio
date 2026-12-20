# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The CON sheet as the ICD gives it, set in the Inspector (R104 TPL-23): ICD pin order, CON
sheet note and Box connector name/part number are fields of a connector; a pin that the
connector does not have is refused at once. All values are EXAMPLE values."""

from __future__ import annotations

import pytest

from hds.gui.commands import DocStore, conn_id
from hds.gui.inspector import Inspector
from hds.gui.inspector_fields import CONNECTOR_FIELDS, FIELD_TIPS
from hds.gui.strings import FIELD_LABELS
from hds.yaml_writer import DocError


def test_the_inspector_sets_the_icd_details_of_a_connector(store: DocStore) -> None:
    keys = [f.key for f in CONNECTOR_FIELDS]
    for key, label in (
        ("icd_order", "ICD pin order"),
        ("icd_note", "CON sheet note"),
        ("box_name", "Box connector name/part number"),
    ):
        assert key in keys and FIELD_LABELS[key] == label and FIELD_TIPS[key]
    ins = Inspector(store)
    store.apply("set-up", lambda d: d.add_connector("J1", "1-4"))
    store.select([conn_id("J1")])
    assert ins.set_value("icd_order", "3, 1, 2")
    assert ins.set_value("icd_note", "no connector ID in the ICD (EXAMPLE)")
    assert ins.set_value("box_name", "EX-DS09-F (EXAMPLE)")
    m = store.doc.meta.connector("J1")
    assert m.icd_order == ("3", "1", "2")
    assert (m.icd_note, m.box_name) == (
        "no connector ID in the ICD (EXAMPLE)",
        "EX-DS09-F (EXAMPLE)",
    )


def test_a_pin_that_the_connector_lacks_is_refused(store: DocStore) -> None:
    ins = Inspector(store)
    store.apply("set-up", lambda d: d.add_connector("J1", "1-4"))
    store.select([conn_id("J1")])
    try:
        ok = ins.set_value("icd_order", "1, 9")
    except DocError as exc:
        assert "has no pin 9" in str(exc)
        ok = False
    assert not ok
    assert store.doc.meta.connector("J1").icd_order is None


@pytest.mark.parametrize("text", ["1, 1"])
def test_a_pin_twice_is_refused(store: DocStore, text: str) -> None:
    ins = Inspector(store)
    store.apply("set-up", lambda d: d.add_connector("J1", "1-4"))
    store.select([conn_id("J1")])
    try:
        ok = ins.set_value("icd_order", text)
    except DocError:
        ok = False
    assert not ok
