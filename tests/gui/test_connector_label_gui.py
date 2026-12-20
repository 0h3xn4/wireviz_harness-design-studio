# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""REQ-LABEL-01 in the Workbench: the sidecar field `label` of a connector is one text field of the
inspector ("Label"). An edit is one undo step; an empty text removes the label. EXAMPLE data
only."""

from __future__ import annotations

from PySide6.QtWidgets import QLineEdit

from hds.gui.commands import DocStore, conn_id
from hds.gui.inspector import Inspector
from hds.gui.inspector_fields import label_of
from hds.yaml_writer import HarnessDoc


def _edit(inspector: Inspector, key: str, text: str) -> None:
    editor = inspector.editors[key]
    assert isinstance(editor, QLineEdit)
    editor.setText(text)
    editor.setModified(True)
    editor.editingFinished.emit()


def test_the_inspector_edits_the_label_of_a_connector(store: DocStore) -> None:
    def edit(doc: HarnessDoc) -> None:
        doc.add_connector("J1", "1-2")
        doc.add_connector("J2", "1-2")
        doc.add_wire(("J1", "1"), ("J2", "1"))

    store.apply("set-up", edit)
    ins = Inspector(store)
    store.select([conn_id("J1")])
    assert label_of("label") == "Label"
    count = store.undo_stack.count()
    _edit(ins, "label", "J1 TO OBC (EXAMPLE)")
    assert store.doc.meta.connector("J1").label == "J1 TO OBC (EXAMPLE)"
    assert store.undo_stack.count() == count + 1
    store.undo_stack.undo()
    assert store.doc.meta.connector("J1").label is None
    store.undo_stack.redo()
    _edit(ins, "label", "")
    assert store.doc.meta.connector("J1").label is None
    assert "J1" not in store.doc.meta.connectors
