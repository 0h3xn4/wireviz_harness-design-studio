# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The WireViz metadata of the harness in the Inspector (`hds.gui.metadata`), shown when nothing
is selected: the texts, the template and its sheet size, and the tables Authors and Revisions.
Each edit is one undo step, an empty value removes its key, the program fills in no name and no
date, and the `.yml` stays pure WireViz: upstream WireViz reads it and writes the values into
its HTML page. EXAMPLE data only."""

from __future__ import annotations

import copy
import datetime
import shutil
from pathlib import Path

import pytest
import yaml
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QComboBox, QLineEdit

from hds.gui import metadata
from hds.gui import strings as S
from hds.gui.commands import DocStore
from hds.gui.inspector import Inspector
from hds.gui.main_window import MainWindow
from hds.yaml_writer import DocError, HarnessDoc
from wireviz import wireviz

TITLE = "Bench lead (EXAMPLE)"


def _harness(doc: HarnessDoc) -> None:
    doc.add_connector("J1", "1-2")
    doc.add_connector("J2", "1-2")
    doc.add_wire(("J1", "1"), ("J2", "1"))


def _type(inspector: Inspector, key: str, text: str) -> None:
    editor = inspector.editors[key]
    assert isinstance(editor, QLineEdit)
    editor.setText(text)
    editor.setModified(True)
    editor.editingFinished.emit()


def _choose(inspector: Inspector, key: str, text: str) -> None:
    box = inspector.editors[key]
    assert isinstance(box, QComboBox)
    box.setCurrentIndex(box.findText(text))
    box.activated.emit(box.currentIndex())


def _cell(inspector: Inspector, item: str, row: int, column: int, text: str) -> bool:
    model = inspector.tables[item].cells
    return model.setData(model.index(row, column), text, Qt.ItemDataRole.EditRole)


def _yml(store: DocStore) -> dict[str, object]:
    data = yaml.safe_load(store.doc.to_yaml())
    assert isinstance(data, dict)
    return data


def test_the_keys_are_those_of_upstream_wireviz() -> None:
    assert metadata.templates() == ("din-6771", "simple")
    assert metadata.sheet_sizes() == ("A4", "A3", "A2")
    html = (Path(wireviz.__file__).parent / "templates" / "din-6771.html").read_text("utf-8")
    for key in (*metadata.TEXT_KEYS, "authors_1_name", "revisions_1_changelog"):
        assert f"<!-- %{key}% -->" in html, key


def test_the_fields_show_when_nothing_is_selected(store: DocStore) -> None:
    ins = Inspector(store)
    store.apply("set-up", _harness)
    assert list(ins.editors) == [
        "harness_label",
        "harness_kind",
        "harness_implements",
        "harness_reqs",
        "title",
        "pn",
        "company",
        "description",
        "notes",
        "template_name",
        "template_sheetsize",
    ]
    assert list(ins.tables) == ["authors", "revisions"]
    names = [ins.editors[k].accessibleName() for k in ("pn", "template_sheetsize")]
    assert names == ["Part number", "Sheet size"]
    assert ins.tables["authors"].accessibleName() == S.AUTHORS
    box = ins.editors["template_name"]
    assert isinstance(box, QComboBox)
    assert [box.itemText(i) for i in range(box.count())] == ["not given", "din-6771", "simple"]
    # nothing is filled in: empty fields, an empty table with one row to add a row
    assert all(not getattr(e, "text", lambda: "")() for e in ins.editors.values())
    assert ins.tables["authors"].cells.rows == [["", "", ""]]
    assert ins.tables["revisions"].cells.rows == [["", "", "", ""]]


def test_a_text_is_one_undo_step_and_empty_removes_it(store: DocStore) -> None:
    store.apply("set-up", _harness)
    ins = Inspector(store)
    count = store.undo_stack.count()
    _type(ins, "title", f"  {TITLE} ")
    _type(ins, "pn", "EX-0001")
    assert _yml(store)["metadata"] == {"title": TITLE, "pn": "EX-0001"}
    assert list(_yml(store))[0] == "metadata"  # the block is the first key of the file
    assert store.undo_stack.count() == count + 2
    assert store.undo_stack.undoText() == S.UNDO_SET_FIELD.format(label="part number")
    store.undo_stack.undo()
    assert _yml(store)["metadata"] == {"title": TITLE}
    assert ins.editors["pn"].text() == ""  # type: ignore[union-attr]
    store.undo_stack.redo()
    assert ins.editors["pn"].text() == "EX-0001"  # type: ignore[union-attr]
    _type(ins, "title", "")
    _type(ins, "pn", "")
    assert "metadata" not in _yml(store)  # an empty block goes
    assert store.doc.to_meta() is None  # nothing in the sidecar


def test_the_template_and_its_sheet_size(store: DocStore) -> None:
    store.apply("set-up", _harness)
    ins = Inspector(store)
    _choose(ins, "template_name", "din-6771")
    _choose(ins, "template_sheetsize", "A3")
    assert _yml(store)["metadata"] == {"template": {"name": "din-6771", "sheetsize": "A3"}}
    _choose(ins, "template_name", "")
    assert _yml(store)["metadata"] == {"template": {"sheetsize": "A3"}}
    _choose(ins, "template_sheetsize", "")
    assert "metadata" not in _yml(store)


def test_a_template_of_the_file_that_is_not_a_choice_shows(store: DocStore) -> None:
    def edit(doc: HarnessDoc) -> None:
        _harness(doc)
        metadata.set_value(doc, ("template", "name"), "EXAMPLE-frame")

    store.apply("set-up", edit)
    ins = Inspector(store)
    box = ins.editors["template_name"]
    assert isinstance(box, QComboBox) and box.currentText() == "EXAMPLE-frame"


def test_the_tables_add_change_and_remove_rows(store: DocStore) -> None:
    store.apply("set-up", _harness)
    ins = Inspector(store)
    count = store.undo_stack.count()
    assert _cell(ins, "authors", 0, 0, "Created")
    assert ins.tables["authors"].cells.rows == [["Created", "", ""], ["", "", ""]]
    assert _yml(store)["metadata"] == {"authors": {"Created": {}}}  # no name, no date added
    assert _cell(ins, "authors", 0, 1, "EXAMPLE person")
    assert _cell(ins, "authors", 0, 2, "2026-01-02")
    assert _cell(ins, "authors", 1, 0, "Approved")
    assert _cell(ins, "revisions", 0, 0, "A")
    assert _cell(ins, "revisions", 0, 3, "First issue (EXAMPLE)")
    assert store.undo_stack.count() == count + 6  # one undo step for each cell
    assert store.undo_stack.undoText() == S.UNDO_SET_ROW.format(
        table="revisions", key="A", column="changes"
    )
    assert _yml(store)["metadata"] == {
        "authors": {"Created": {"name": "EXAMPLE person", "date": "2026-01-02"}, "Approved": {}},
        "revisions": {"A": {"changelog": "First issue (EXAMPLE)"}},
    }
    assert _cell(ins, "authors", 0, 0, "Drawn")  # a new key keeps the place and the values
    assert list(_yml(store)["metadata"]["authors"]) == ["Drawn", "Approved"]  # type: ignore[index]
    assert _cell(ins, "authors", 0, 2, "")  # an empty cell removes its key
    assert _yml(store)["metadata"]["authors"]["Drawn"] == {"name": "EXAMPLE person"}  # type: ignore[index]
    assert _cell(ins, "authors", 0, 0, "")  # an empty first cell removes the row
    assert _cell(ins, "authors", 0, 0, "")
    assert _cell(ins, "revisions", 0, 0, "")
    assert "metadata" not in _yml(store)
    store.undo_stack.undo()
    assert ins.tables["revisions"].cells.rows[0] == ["A", "", "", "First issue (EXAMPLE)"]


def test_a_table_refuses_and_nothing_changes(store: DocStore) -> None:
    store.apply("set-up", _harness)
    ins = Inspector(store)
    messages: list[str] = []
    store.message.connect(messages.append)
    count = store.undo_stack.count()
    assert not _cell(ins, "authors", 0, 1, "EXAMPLE person")  # the role first
    assert S.ENTRY_KEY_FIRST.format(table="Role", column="role") in messages[-1]
    assert _cell(ins, "authors", 0, 0, "Created")
    assert not _cell(ins, "authors", 1, 0, "Created")  # the role is there already
    assert "is there already" in messages[-1]
    assert store.undo_stack.count() == count + 1
    assert ins.tables["authors"].cells.rows == [["Created", "", ""], ["", "", ""]]


def test_a_file_with_metadata_shows_it_and_saves_pure_wireviz(
    tmp_path: Path, window: MainWindow
) -> None:
    src = tmp_path / "lead.yml"
    src.write_text(
        "metadata:\n  title: Lead (EXAMPLE)\n  pn: EX-01\n"
        "  authors:\n    Created: {name: EXAMPLE person, date: 2026-01-02}\n"
        "  revisions:\n    A: {name: EXAMPLE person, date: 2026-01-02, changelog: First}\n"
        "  template: {name: din-6771, sheetsize: A4}\n"
        "connectors:\n  X1: {pins: [1, 2]}\n  X2: {pins: [1, 2]}\n"
        "cables:\n  W1: {wirecount: 1}\n"
        "connections:\n  - [{X1: [1]}, {W1: [1]}, {X2: [1]}]\n",
        encoding="utf-8",
    )
    assert window.open_file(src)
    QApplication.processEvents()
    ins = window.inspector
    assert ins.editors["title"].text() == "Lead (EXAMPLE)"  # type: ignore[union-attr]
    assert ins.editors["template_sheetsize"].currentText() == "A4"  # type: ignore[union-attr]
    assert ins.tables["authors"].cells.rows[0] == ["Created", "EXAMPLE person", "2026-01-02"]
    _type(ins, "company", "EXAMPLE company")
    assert _cell(ins, "revisions", 1, 0, "B")
    assert _cell(ins, "revisions", 1, 3, "Second (EXAMPLE)")
    out = tmp_path / "out" / "lead.yml"
    out.parent.mkdir()
    assert window.save_as(out)
    data = yaml.safe_load(out.read_text(encoding="utf-8"))
    assert set(data) == {"metadata", "connectors", "cables", "connections"}
    assert data["metadata"]["authors"]["Created"]["date"] == datetime.date(2026, 1, 2)
    assert list(data["metadata"]["revisions"]) == ["A", "B"]
    harness = wireviz.parse(copy.deepcopy(data), return_types="harness")  # upstream, no hds
    assert harness.metadata["company"] == "EXAMPLE company"
    if shutil.which("dot") is None:
        pytest.skip("Graphviz dot is missing: the HTML page is not drawn")
    wireviz.parse(out, output_formats=("html",), output_dir=out.parent)
    html = (out.parent / "lead.html").read_text(encoding="utf-8")
    for text in ("Lead (EXAMPLE)", "EX-01", "EXAMPLE company", "Second (EXAMPLE)", 'class="A4"'):
        assert text in html, text


def test_a_value_that_is_not_a_table_is_not_changed(store: DocStore) -> None:
    def edit(doc: HarnessDoc) -> None:
        _harness(doc)
        doc.data = {"metadata": {"authors": "EXAMPLE text", "template": "EXAMPLE"}, **doc.data}

    store.apply("set-up", edit)
    ins = Inspector(store)
    assert ins.tables["authors"].cells.rows == [["", "", ""]]
    count = store.undo_stack.count()
    assert not _cell(ins, "authors", 0, 0, "Created")
    _choose(ins, "template_sheetsize", "A3")
    assert store.undo_stack.count() == count
    assert _yml(store)["metadata"] == {"authors": "EXAMPLE text", "template": "EXAMPLE"}
    with pytest.raises(DocError, match="metadata template is not a WireViz table"):
        metadata.set_value(store.doc.copy(), ("template", "name"), "simple")
