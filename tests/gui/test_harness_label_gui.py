# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""REQ-LABEL-01 in the Workbench: the label of the harness itself (sidecar `harness.label`) is
one text field of the Inspector ("Harness label"), shown when nothing is selected. An edit is one
undo step; an empty text removes the key from the sidecar. The `.yml` stays pure WireViz. EXAMPLE
data only."""

from __future__ import annotations

from pathlib import Path

import yaml
from PySide6.QtWidgets import QApplication, QLineEdit

from hds.gui import strings as S
from hds.gui.commands import DocStore, conn_id
from hds.gui.inspector import Inspector
from hds.gui.inspector_fields import label_of
from hds.gui.main_window import MainWindow
from hds.yaml_writer import HarnessDoc

LABEL = "W001 BENCH LEAD (EXAMPLE)"


def _harness(doc: HarnessDoc) -> None:
    doc.add_connector("J1", "1-2")
    doc.add_connector("J2", "1-2")
    doc.add_wire(("J1", "1"), ("J2", "1"))


def _field(inspector: Inspector) -> QLineEdit:
    editor = inspector.editors["harness_label"]
    assert isinstance(editor, QLineEdit)
    return editor


def _type(inspector: Inspector, text: str) -> None:
    editor = _field(inspector)
    editor.setText(text)
    editor.setModified(True)
    editor.editingFinished.emit()


def test_the_field_shows_when_nothing_is_selected(store: DocStore) -> None:
    ins = Inspector(store)
    assert ins.editors == {}  # an empty workspace: no field
    store.apply("set-up", _harness)
    assert list(ins.editors)[0] == "harness_label"  # the harness is not empty now
    assert label_of("harness_label") == S.FIELD_LABELS["harness_label"] == "Harness label"
    assert _field(ins).text() == "" and _field(ins).placeholderText() == S.NOT_GIVEN
    store.select([conn_id("J1")])
    assert "harness_label" not in ins.editors
    store.select([])
    assert "harness_label" in ins.editors
    store.new()
    assert ins.editors == {}


def test_an_edit_is_one_undo_step_and_empty_removes_the_key(store: DocStore) -> None:
    store.apply("set-up", _harness)
    ins = Inspector(store)
    count = store.undo_stack.count()
    _type(ins, f"  {LABEL} ")
    assert store.doc.meta.harness.label == LABEL
    assert store.undo_stack.count() == count + 1
    assert store.undo_stack.undoText() == S.UNDO_SET_FIELD.format(label="harness label")
    assert _field(ins).text() == LABEL
    meta = store.doc.to_meta()
    assert meta is not None and yaml.safe_load(meta)["harness"] == {"label": LABEL}
    assert "harness" not in yaml.safe_load(store.doc.to_yaml())  # the .yml stays pure
    store.undo_stack.undo()
    assert store.doc.meta.harness.label is None and _field(ins).text() == ""
    store.undo_stack.redo()
    assert _field(ins).text() == LABEL
    _type(ins, "")
    assert store.doc.meta.harness.label is None
    assert store.undo_stack.count() == count + 2
    assert store.doc.to_meta() is None  # no other sidecar value: no sidecar


def test_the_label_is_saved_and_read_again(tmp_path: Path, window: MainWindow) -> None:
    window.store.apply("set-up", _harness)
    QApplication.processEvents()
    _type(window.inspector, LABEL)
    path = tmp_path / "bench.yml"
    assert window.save_as(path)
    sidecar = yaml.safe_load((tmp_path / "bench.meta.yaml").read_text(encoding="utf-8"))
    assert sidecar == {"harness": {"label": LABEL}}
    assert "harness" not in yaml.safe_load(path.read_text(encoding="utf-8"))
    assert window.open_file(path)
    QApplication.processEvents()
    assert window.store.selection == []
    assert _field(window.inspector).text() == LABEL
