# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The own fields of the harnesses in the Workbench (roadmap R74, `hds.gui.harness_fields`).

With nothing selected, the Inspector shows one row per field of the kind of the harness; a typed
value goes into the sidecar `harness.fields` as one undo step; a number field refuses a text and
says why; a change of the kind changes the rows; a value of a field that the kind does not have
shows marked. **Fields…** of the Types window with *Harness kinds* chosen adds a field (for some
kinds), renames it with the values of the sidecars and removes it after asking. Each test fails
on 6.28.0 (no harness fields). All values are EXAMPLE data."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from hds.gui import strings as S
from hds.gui.harness_fields import HarnessFieldForm, HarnessFieldsDialog
from hds.gui.main_window import MainWindow
from hds.gui.types_dialog import TypesDialog
from hds.meta import load_meta
from hds.vocabulary import HarnessField, load_types

TYPES = {
    "harness_fields": [
        {"name": "Serial number"},
        {"name": "Test house", "kinds": ["FM"]},
        {"name": "Mass measured", "unit": "g", "kind": "number"},
    ]
}
YML = """\
connectors:
  J1: {pincount: 2}
  J2: {pincount: 2}
cables:
  W1: {wirecount: 1}
connections:
  - [{J1: [1]}, {W1: [1]}, {J2: [1]}]
"""


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    out = tmp_path / "project"
    (out / "config").mkdir(parents=True)
    (out / "config" / "types.json").write_text(json.dumps(TYPES), encoding="utf-8")
    (out / "W1.yml").write_text(YML, encoding="utf-8")
    (out / "W1.meta.yaml").write_text(
        "# EXAMPLE\nharness: {kind: EM, fields: {Serial number: SN-1, Batch: B7}}\n",
        encoding="utf-8",
    )
    return out


def _open(window: MainWindow, folder: Path) -> None:
    assert window.open_file(folder / "W1.yml")
    window.store.select([])
    QApplication.processEvents()


def _type(window: MainWindow, name: str, text: str) -> None:
    rows = window.inspector.harness_rows
    assert rows is not None
    edit = rows.edits[name]
    edit.setText(text)
    edit.editingFinished.emit()
    QApplication.processEvents()


def test_the_inspector_shows_the_fields_of_the_kind(window: MainWindow, folder: Path) -> None:
    _open(window, folder)
    rows = window.inspector.harness_rows
    assert rows is not None
    # EM: no Test house; Batch is no field of the project: marked, so nothing is hidden
    assert rows.labels() == [
        "Serial number",
        "Mass measured [g]",
        S.HFIELD_UNKNOWN.format(name="Batch"),
    ]
    assert rows.edits["Serial number"].text() == "SN-1"
    assert rows.edits["Batch"].toolTip() == S.HFIELD_UNKNOWN_TIP
    assert rows.edits["Serial number"].toolTip() == S.HFIELD_TIP
    # the kind FM has the Test house too
    box = window.inspector.editors["harness_kind"]
    index = box.findData("FM")  # type: ignore[union-attr]
    box.setCurrentIndex(index)  # type: ignore[union-attr]
    box.activated.emit(index)  # type: ignore[union-attr]
    QApplication.processEvents()
    rows = window.inspector.harness_rows
    assert rows is not None and "Test house" in rows.labels()


def test_a_typed_value_is_one_undo_step_and_goes_into_the_sidecar(
    window: MainWindow, folder: Path
) -> None:
    _open(window, folder)
    store = window.store
    store.undo_stack.clear()
    _type(window, "Mass measured", "412,5")  # a decimal comma
    assert store.doc.meta.harness.fields == (
        ("Serial number", "SN-1"),
        ("Batch", "B7"),
        ("Mass measured", 412.5),
    )
    assert store.undo_stack.count() == 1
    assert store.undo_stack.undoText() == S.UNDO_SET_FIELD.format(label="Mass measured")
    _type(window, "Batch", "")  # clearing takes the value out
    assert dict(store.doc.meta.harness.fields).get("Batch") is None
    store.undo_stack.undo()
    store.undo_stack.undo()
    assert store.doc.meta.harness.fields == (("Serial number", "SN-1"), ("Batch", "B7"))
    store.undo_stack.redo()
    assert window.save()
    saved = load_meta(folder / "W1.meta.yaml").harness.fields
    assert saved == (("Serial number", "SN-1"), ("Batch", "B7"), ("Mass measured", 412.5))
    assert "fields" not in (folder / "W1.yml").read_text(encoding="utf-8")  # rule 3


def test_a_number_field_refuses_a_text_and_says_why(window: MainWindow, folder: Path) -> None:
    _open(window, folder)
    said: list[str] = []
    window.store.message.connect(said.append)
    window.store.undo_stack.clear()
    _type(window, "Mass measured", "heavy")
    assert window.store.undo_stack.count() == 0
    assert said and said[-1].startswith("Not changed: Mass measured")


def test_the_types_window_edits_the_harness_fields(
    window: MainWindow, folder: Path, qtbot: object
) -> None:
    dialog = TypesDialog(folder, folder / "config")
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    asked: list[list[str]] = []
    dialog.confirm = lambda lines: asked.append(lines) or True  # type: ignore[method-assign]
    dialog.section.setCurrentIndex(dialog.section.findData("harness_kinds"))
    assert dialog.fields_button.isEnabled()
    assert dialog.fields_button.toolTip() == S.TYPES_HARNESS_FIELDS_TIP
    fields = dialog.show_fields()
    assert isinstance(fields, HarnessFieldsDialog)
    qtbot.addWidget(fields)  # type: ignore[attr-defined]
    assert fields.table.rowCount() == 3
    assert fields.table.item(0, 3).text() == S.HFIELD_ALL_KINDS
    assert fields.table.item(1, 3).text() == "FM"
    # add a field for two kinds
    fields.ask_field = lambda _old: HarnessField("Cable maker", kinds=("FM", "QM"))  # type: ignore[method-assign]
    assert fields.add()
    assert load_types(folder / "config").harness_fields[-1].kinds == ("FM", "QM")
    # rename: the value of the sidecar follows, its comment stays
    fields.table.selectRow(0)
    fields.ask_text = lambda *_a: "Serial No."  # type: ignore[method-assign]
    assert fields.rename()
    assert "W1.meta.yaml: harness.fields Serial number -> Serial No." in asked[-1]
    body = (folder / "W1.meta.yaml").read_text(encoding="utf-8")
    assert body.startswith("# EXAMPLE") and "Serial No.: SN-1" in body
    # remove: asks first when a sidecar holds a value
    fields.table.selectRow(0)
    fields.ask_drop = lambda _n, _used: False  # type: ignore[method-assign]
    assert not fields.remove()
    fields.ask_drop = lambda _n, _used: True  # type: ignore[method-assign]
    assert fields.remove()
    assert load_meta(folder / "W1.meta.yaml").harness.fields == (("Batch", "B7"),)
    assert [f.name for f in load_types(folder / "config").harness_fields] == [
        "Test house",
        "Mass measured",
        "Cable maker",
    ]


def test_the_form_asks_the_kinds_and_none_ticked_is_every_kind(qtbot: object) -> None:
    form = HarnessFieldForm(None, ("FM", "EM", "TVAC"))
    qtbot.addWidget(form)  # type: ignore[attr-defined]
    assert form.sum.isHidden()  # a harness field is never added up
    form.name.setText("Serial number")
    assert form.harness_field() == HarnessField("Serial number")
    form.tick(("EM", "TVAC"))
    form.unit.setText("g")
    form.number.setChecked(True)
    assert form.harness_field() == HarnessField("Serial number", "g", True, kinds=("EM", "TVAC"))
    old = HarnessField("Test house", kinds=("PFM",))  # a kind that is no longer offered
    again = HarnessFieldForm(old, ("FM",))
    qtbot.addWidget(again)  # type: ignore[attr-defined]
    assert again.ticked() == ("PFM",)
