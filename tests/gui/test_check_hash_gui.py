# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The check record of a connector in the Inspector (G10 of the example coverage: each element of
an example is made in the Workbench). "Copy check hash" copies the hash that
`drc --connector-hash` prints; the person pastes it into Check hash with their name and the day,
and the rule connector-check-stale is then quiet until the connector changes. All values are
EXAMPLE values."""

from __future__ import annotations

from PySide6.QtWidgets import QApplication

from hds.adapter import view_of
from hds.drc import connector_hash, run_drc
from hds.gui.commands import DocStore, conn_id
from hds.gui.inspector import Inspector


def test_the_copied_hash_records_the_check_of_a_connector(store: DocStore) -> None:
    ins = Inspector(store)
    store.apply(
        "set-up",
        lambda d: (
            d.add_connector("J1", "1-2"),
            d.add_connector("J2", "1-2"),
            d.add_wire(("J1", "1"), ("J2", "1")),
        ),
    )
    store.select([conn_id("J1")])
    assert ins.hash_button is not None and ins.hash_button.isEnabled()
    doc = store.doc
    want = connector_hash(view_of(doc.wireviz_data(), doc.meta), "J1")
    assert ins.copy_check_hash("J1") == want
    assert QApplication.clipboard().text() == want
    for key, value in (("checked_by", "EXAMPLE"), ("checked_on", "2026-12-17")):
        assert ins.set_value(key, value)
    assert ins.set_value("checked_sha256", QApplication.clipboard().text())
    doc = store.doc
    report = run_drc(view_of(doc.wireviz_data(), doc.meta))
    assert [f for f in report.findings if f.rule_id == "connector-check-stale"] == []
    store.apply("a pin more", lambda d: d.add_pin("J1", "3"))
    doc = store.doc
    report = run_drc(view_of(doc.wireviz_data(), doc.meta))
    assert [f.target for f in report.findings if f.rule_id == "connector-check-stale"] == ["J1"]


def test_several_connectors_show_no_hash_button(store: DocStore) -> None:
    ins = Inspector(store)
    store.apply("set-up", lambda d: (d.add_connector("J1", "1"), d.add_connector("J2", "1")))
    store.select([conn_id("J1"), conn_id("J2")])
    assert ins.hash_button is None
