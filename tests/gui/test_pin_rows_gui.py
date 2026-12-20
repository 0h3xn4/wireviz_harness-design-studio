# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""REQ-PIN-05 in the Workbench: the sidecar field `rows` of a connector is one text field of the
inspector ("Pin rows"). A text that is not a row layout, or that names a pin the connector does
not have, changes nothing. EXAMPLE data only."""

from __future__ import annotations

from PySide6.QtWidgets import QLineEdit

from hds.gui.commands import DocStore, conn_id
from hds.gui.inspector import Inspector
from hds.gui.inspector_fields import label_of
from hds.pin_rows import parse_rows
from hds.yaml_writer import HarnessDoc


def _edit(inspector: Inspector, key: str, text: str) -> None:
    editor = inspector.editors[key]
    assert isinstance(editor, QLineEdit)
    editor.setText(text)
    editor.setModified(True)
    editor.editingFinished.emit()


def test_the_inspector_edits_the_pin_rows_of_a_connector(store: DocStore) -> None:
    def edit(doc: HarnessDoc) -> None:
        doc.add_connector("J1", "1-4")
        doc.add_connector("J2", "1-4")
        doc.add_wire(("J1", "1"), ("J2", "1"))

    store.apply("set-up", edit)
    ins = Inspector(store)
    store.select([conn_id("J1")])
    assert label_of("rows") == "Pin rows"
    count = store.undo_stack.count()
    _edit(ins, "rows", "1:2 / 3 4")
    assert store.doc.meta.connector("J1").rows == parse_rows("1 2 / 3 4")
    assert store.undo_stack.count() == count + 1
    _edit(ins, "rows", "1:2 / 5")  # J1 has no pin 5
    _edit(ins, "rows", "1 / 1")  # a pin in two rows
    assert store.doc.meta.connector("J1").rows == parse_rows("1 2 / 3 4")
    assert store.undo_stack.count() == count + 1
    store.doc.check()
    _edit(ins, "rows", "")
    assert store.doc.meta.connector("J1").rows is None
