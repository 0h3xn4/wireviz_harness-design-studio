# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Roadmap R20 in the Workbench: the requirement IDs (sidecar `reqs`) of the harness, a connector
and one or more wires are one text field each in the Inspector, the IDs with a comma between
them. An edit is one undo step; an empty text removes the key; the `.yml` stays pure WireViz.
EXAMPLE data only."""

from __future__ import annotations

import yaml
from PySide6.QtWidgets import QLineEdit

from hds.gui import strings as S
from hds.gui.commands import DocStore, conn_id, wire_id
from hds.gui.inspector import Inspector
from hds.gui.inspector_fields import label_of
from hds.yaml_writer import HarnessDoc


def _harness(doc: HarnessDoc) -> None:
    doc.add_connector("J1", "1-2")
    doc.add_connector("J2", "1-2")
    doc.add_wire(("J1", "1"), ("J2", "1"))
    doc.add_wire(("J1", "2"), ("J2", "2"))


def _type(ins: Inspector, key: str, text: str) -> QLineEdit:
    editor = ins.editors[key]
    assert isinstance(editor, QLineEdit)
    editor.setText(text)
    editor.setModified(True)
    editor.editingFinished.emit()
    return editor


def test_the_harness_requirements_are_one_field_when_nothing_is_selected(store: DocStore) -> None:
    store.apply("set-up", _harness)
    ins = Inspector(store)
    assert label_of("harness_reqs") == "Harness requirements"
    assert ins.editors["harness_reqs"].toolTip() == S.REQS_TIP
    count = store.undo_stack.count()
    editor = _type(ins, "harness_reqs", " REQ-HAR-001 ,REQ-HAR-002,, ")
    assert store.doc.meta.harness.reqs == ("REQ-HAR-001", "REQ-HAR-002")
    assert store.undo_stack.count() == count + 1
    assert editor.text() == "REQ-HAR-001, REQ-HAR-002"
    meta = store.doc.to_meta()
    assert meta is not None
    assert yaml.safe_load(meta)["harness"] == {"reqs": ["REQ-HAR-001", "REQ-HAR-002"]}
    assert "reqs" not in store.doc.to_yaml()  # the .yml stays pure WireViz
    store.undo_stack.undo()
    assert store.doc.meta.harness.reqs is None and editor.text() == ""
    store.undo_stack.redo()
    _type(ins, "harness_reqs", "")
    assert store.doc.meta.harness.reqs is None and store.doc.to_meta() is None


def test_a_connector_and_several_wires_take_requirement_ids(store: DocStore) -> None:
    store.apply("set-up", _harness)
    ins = Inspector(store)
    store.select([conn_id("J1")])
    assert label_of("reqs") == "Requirements"
    _type(ins, "reqs", "REQ-PWR-010")
    assert store.doc.meta.connector("J1").reqs == ("REQ-PWR-010",)
    store.select([wire_id("W1", 1), wire_id("W2", 1)])
    _type(ins, "reqs", "REQ-EMC-020, REQ-PWR-010")
    for cable in ("W1", "W2"):
        assert store.doc.meta.wire(cable, 1).reqs == ("REQ-EMC-020", "REQ-PWR-010")
    store.select([wire_id("W1", 1)])
    assert ins.editors["reqs"].text() == "REQ-EMC-020, REQ-PWR-010"  # type: ignore[union-attr]
    count = store.undo_stack.count()
    _type(ins, "reqs", "REQ-1, REQ-1")  # an ID twice is refused: nothing changes
    assert store.undo_stack.count() == count
    assert store.doc.meta.wire("W1", 1).reqs == ("REQ-EMC-020", "REQ-PWR-010")
