# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The header of the CON sheet of a connector in the Inspector (roadmap R103, R-TPL-07): CON
sheet copied from and CON sheet last update are fields of a connector, so a person sets them in
the Workbench, and a day in another form is refused. All values are EXAMPLE values."""

from __future__ import annotations

from hds.gui.commands import DocStore, conn_id
from hds.gui.inspector import Inspector
from hds.gui.inspector_fields import CONNECTOR_FIELDS
from hds.gui.strings import FIELD_LABELS
from hds.yaml_writer import DocError


def test_the_inspector_sets_where_the_con_sheet_came_from_and_its_day(store: DocStore) -> None:
    keys = [f.key for f in CONNECTOR_FIELDS]
    assert keys.index("icd_copied_from") == keys.index("icd_link") + 1
    assert keys.index("icd_updated") == keys.index("icd_copied_from") + 1
    assert FIELD_LABELS["icd_copied_from"] == "CON sheet copied from"
    ins = Inspector(store)
    store.apply("set-up", lambda d: d.add_connector("J1", "1-2"))
    store.select([conn_id("J1")])
    assert ins.set_value("icd_copied_from", "PLAN-EX-0003 (EXAMPLE)")
    assert ins.set_value("icd_updated", "2026-12-18")
    m = store.doc.meta.connector("J1")
    assert (m.icd_copied_from, m.icd_updated) == ("PLAN-EX-0003 (EXAMPLE)", "2026-12-18")


def test_a_day_in_another_form_is_refused(store: DocStore) -> None:
    ins = Inspector(store)
    store.apply("set-up", lambda d: d.add_connector("J1", "1"))
    store.select([conn_id("J1")])
    try:
        ok = ins.set_value("icd_updated", "18.12.2026")
    except DocError:
        ok = False
    assert not ok
    assert store.doc.meta.connector("J1").icd_updated is None
