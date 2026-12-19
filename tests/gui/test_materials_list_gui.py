# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Roadmap R98 in the Workbench: the designer picks a part of the team's materials list instead
of typing a part number. Add connector and Connect pins… list the parts of `parts.json` by
category, the generic ones first and marked; a pick writes the WireViz `pn`, `mpn` and
`manufacturer` (pure WireViz keys) and the sidecar `part_id`. The Config window imports an `.ods`
list and names the columns it read and left out. EXAMPLE data only (the flatsat config)."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import yaml

from hds.gui import strings as S
from hds.gui.add_connector_dialog import AddConnectorDialog
from hds.gui.commands import DocStore, conn_id
from hds.gui.config_dialog import ConfigDialog
from hds.gui.edit_dialogs import ConnectPinsDialog
from hds.gui.main_window import MainWindow
from hds.yaml_writer import HarnessDoc
from wireviz import wireviz

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


def _config(tmp_path: Path) -> Path:
    folder = tmp_path / "config"
    shutil.copytree(FLATSAT / "config", folder)
    return folder


def _ids(box: Any) -> list[str]:
    return [str(box.itemData(i)) for i in range(box.count())]


def _pure(doc: HarnessDoc, tmp_path: Path) -> None:
    """The harness parses with upstream WireViz (rule 3)."""
    path = tmp_path / "pure.yml"
    path.write_text(yaml.safe_dump(doc.data, sort_keys=False), encoding="utf-8")
    assert wireviz.parse(path, return_types=("harness",))


def test_add_connector_lists_generic_parts_first_and_writes_the_part(
    window: MainWindow, tmp_path: Path
) -> None:
    window.set_config_dir(_config(tmp_path))
    dialog = window.add_connector()
    assert isinstance(dialog, AddConnectorDialog)
    ids = _ids(dialog.part)
    assert ids[:3] == ["", "FS-GEN-MD09-F", "FS-GEN-MD15-F"]  # generic first
    assert "FS-GEN-W24-RD" not in ids  # a wire is not a connector part
    assert dialog.part.itemText(1).endswith("(generic)")
    plain = ids.index("FS-MD09-F")
    assert not dialog.part.itemText(plain).endswith("(generic)")
    # a generic pick: the part ID as WireViz pn, no part number invented
    dialog.part.setCurrentIndex(1)
    assert "Generic part" in dialog.part_note.text()
    assert "pn FS-GEN-MD09-F" in dialog.part_note.text()
    dialog.name.setText("J1")
    dialog.pins.setText("9")
    assert dialog.submit() == "J1"
    doc = window.store.doc
    assert doc.meta.connector("J1").part_id == "FS-GEN-MD09-F"
    assert doc.connectors["J1"]["pn"] == "FS-GEN-MD09-F"
    assert "mpn" not in doc.connectors["J1"] and "manufacturer" not in doc.connectors["J1"]
    # an actual part: its part number and maker from the record
    dialog.part.setCurrentIndex(plain)
    dialog.name.setText("J2")
    dialog.pins.setText("9")
    assert dialog.submit() == "J2"
    c = window.store.doc.connectors["J2"]
    assert (c["pn"], c["mpn"], c["manufacturer"]) == ("FS-MD09-F", "EX-MD09S", "EXAMPLE")
    assert "part_id" not in c  # the sidecar, not the .yml
    _pure(window.store.doc, tmp_path)
    window.undo()  # one undo step: the connector and its part go together
    assert "J2" not in window.store.doc.connectors


def _two_connectors(doc: HarnessDoc) -> None:
    doc.add_connector("J1", "1-4")
    doc.add_connector("J2", "1-4")
    doc.add_wire(("J1", "4"), ("J2", "4"), cable="W1")


def test_connect_pins_gives_the_new_wires_and_a_new_cable_the_part(
    qtbot: Any, store: DocStore, tmp_path: Path
) -> None:
    from hds.config import load_config, reviewed_parts

    parts = reviewed_parts(load_config(_config(tmp_path)))
    store.apply("set-up", _two_connectors)
    store.select([conn_id("J1"), conn_id("J2")])
    d = ConnectPinsDialog(store, parts=lambda: parts)
    qtbot.addWidget(d)
    d.present()
    assert d.form.isRowVisible(d.part)
    ids = _ids(d.part)
    assert ids[:3] == ["", "FS-GEN-W24-BK", "FS-GEN-W24-RD"]
    assert "FS-MD09-F" not in ids  # a connector is not a wire part
    d.part.setCurrentIndex(ids.index("FS-GEN-W24-RD"))
    assert d.part.currentText().endswith("(generic)")
    d.from_pins.setText("1-2")
    d.cable.setEditText("W2")
    d.to_pins.setText("1-2")
    made = d.add()
    assert made == [("W2", 1), ("W2", 2)]
    assert all(store.doc.meta.wire("W2", str(n)).part_id == "FS-GEN-W24-RD" for n in (1, 2))
    assert store.doc.cables["W2"]["pn"] == "FS-GEN-W24-RD"
    # wires into a cable that exists: the wires get the part, the cable keeps its own fields
    d.part.setCurrentIndex(ids.index("FS-W26"))
    d.from_pins.setText("3")
    d.cable.setEditText("W1")
    d.to_pins.setText("3")
    assert d.add() == [("W1", 2)]
    assert store.doc.meta.wire("W1", "2").part_id == "FS-W26"
    assert "pn" not in store.doc.cables["W1"] and "mpn" not in store.doc.cables["W1"]
    _pure(store.doc, tmp_path)
    store.undo_stack.undo()  # one undo step for the wires and their part
    assert store.doc.meta.wire("W1", "2").part_id is None


def test_without_parts_the_connect_pins_part_row_is_hidden(qtbot: Any, store: DocStore) -> None:
    store.apply("set-up", _two_connectors)
    d = ConnectPinsDialog(store)
    qtbot.addWidget(d)
    d.present()
    assert not d.form.isRowVisible(d.part)


def test_the_config_window_imports_an_ods_list_and_names_the_columns(
    qtbot: Any, tmp_path: Path
) -> None:
    d = ConfigDialog(tmp_path / "cfg")
    qtbot.addWidget(d)
    d.present()
    d.confirm = lambda *_a: True  # type: ignore[method-assign]
    result = d.import_parts(FLATSAT / "inputs" / "materials-list.ods")
    assert result is not None and result.source_format == "ods"
    text = d.outcome.text()
    assert "Columns read: Item -> id" in text and "Default -> generic" in text
    assert "Columns left out: Remark." in text
    assert "*.ods" in S.PARTS_FILTER
