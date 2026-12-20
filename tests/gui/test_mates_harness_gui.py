# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The Inspector field *Mates harness* of a connector (sidecar `mates_harness`, roadmap R31): the
harness of the same folder that an inline connector plugs into. It stands right after *Mates
device*, has a tip, writes the sidecar in one undo step, and an edit that would give a connector
both a device and a harness is refused with the reason. EXAMPLE data only."""

from __future__ import annotations

import yaml
from PySide6.QtWidgets import QLineEdit

from hds.gui import strings as S
from hds.gui.commands import DocStore, conn_id
from hds.gui.inspector import Inspector
from hds.gui.inspector_fields import label_of
from hds.yaml_writer import HarnessDoc


def _harness(doc: HarnessDoc) -> None:
    doc.add_connector("J2", "1-3")
    doc.add_connector("P5", "1-3")
    doc.add_wire(("J2", "1"), ("P5", "1"))


def _type(inspector: Inspector, key: str, text: str) -> None:
    editor = inspector.editors[key]
    assert isinstance(editor, QLineEdit)
    editor.setText(text)
    editor.setModified(True)
    editor.editingFinished.emit()


def test_the_field_follows_mates_device_with_a_tip(store: DocStore) -> None:
    store.apply("set-up", _harness)
    store.select([conn_id("P5")])
    ins = Inspector(store)
    keys = list(ins.editors)
    assert keys.index("mates_harness") == keys.index("mates_device") + 1
    assert label_of("mates_harness") == "Mates harness"
    assert ins.editors["mates_harness"].toolTip() == S.MATES_HARNESS_TIP


def test_the_field_writes_the_sidecar_in_one_undo_step(store: DocStore) -> None:
    store.apply("set-up", _harness)
    store.select([conn_id("P5")])
    ins = Inspector(store)
    count = store.undo_stack.count()
    _type(ins, "mates_harness", "W011")
    _type(ins, "mates_connector", "J5")
    assert store.undo_stack.count() == count + 2
    meta = store.doc.to_meta()
    assert meta is not None
    assert yaml.safe_load(meta)["connectors"]["P5"] == {
        "mates_harness": "W011",
        "mates_connector": "J5",
    }
    assert "mates_harness" not in store.doc.to_yaml()  # the .yml stays pure WireViz
    store.undo_stack.undo()
    store.undo_stack.undo()
    assert store.doc.meta.connector("P5").mates_harness is None


def test_a_device_and_a_harness_together_are_refused(store: DocStore) -> None:
    store.apply("set-up", _harness)
    store.select([conn_id("P5")])
    ins = Inspector(store)
    _type(ins, "mates_device", "OBC")
    failed: list[str] = []
    store.failed.connect(failed.append)
    _type(ins, "mates_harness", "W011")
    assert store.doc.meta.connector("P5").mates_harness is None
    assert failed and "not both" in failed[0]
    _type(ins, "mates_harness", "W011.yml")
    assert "without .yml" in failed[-1]
