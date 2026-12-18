# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Sums over the links of a block on the System tab (roadmap R60).

The side panel of a block shows, per number field of an interface type that is added up, the sum
over all links of the block that have the field ("at least ..." while a link has no value), and
follows a typed value at once. **Fields…** of the Types window offers "Add it up over the links
of each block" for an interface type. All values are EXAMPLE data."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from hds.blocks import FILE_NAME
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.block_fields import FieldsDialog
from hds.gui.types_dialog import TypesDialog
from hds.vocabulary import FieldDef, load_types

TYPES = {
    "interface_types": {
        "power": {"fields": [{"name": "Power", "unit": "W", "kind": "number", "sum": True}]},
        "data": {"fields": [{"name": "Data rate", "unit": "Mbit/s", "kind": "number"}]},
    },
}
DIAGRAM = """\
format: 1
blocks:
  PCDU: {type: flight, models: [FM]}
  OBC: {type: flight, models: [FM]}
  TRX: {type: flight, models: [FM]}
  Lone: {type: flight, models: [FM]}
interfaces:
- {id: IF-1, from: PCDU, to: OBC, name: 28 V OBC, type: power, fields: {Power: 12.5}}
- {id: IF-2, from: PCDU, to: TRX, name: 28 V TRX, type: power}
- {id: IF-3, from: OBC, to: TRX, name: TM/TC, type: data, fields: {Data rate: 2}}
"""


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    out = tmp_path / "project"
    (out / "config").mkdir(parents=True)
    (out / FILE_NAME).write_text(DIAGRAM, encoding="utf-8")
    (out / "config" / "types.json").write_text(json.dumps(TYPES), encoding="utf-8")
    return out


def _window(folder: Path, qtbot: object) -> BlockEditor:
    window = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    window.load()
    window.show()
    QApplication.processEvents()
    return window


def _select(w: BlockEditor, key: str) -> None:
    w.canvas.select([key])
    QApplication.processEvents()


def test_the_side_panel_of_a_block_shows_its_link_sums(folder: Path, qtbot: object) -> None:
    w = _window(folder, qtbot)
    p = w.properties
    _select(w, "block:PCDU")
    assert p.block_form.isRowVisible(p.block_link_sums)
    assert p.block_link_sums.text() == "Power: from PCDU at least 12.5 W over 2 links"
    assert p.block_link_sums.toolTip() == S.BLK_LINK_SUMS_TIP
    _select(w, "block:Lone")  # no link: no row
    assert not p.block_form.isRowVisible(p.block_link_sums)
    # a value typed on the link: the sum of the block follows
    _select(w, "interface:IF-2")
    edit = p.if_fields.edits["Power"]
    edit.setText("20")
    edit.editingFinished.emit()
    QApplication.processEvents()
    _select(w, "block:PCDU")
    assert p.block_link_sums.text() == "Power: from PCDU 32.5 W over 2 links"
    _select(w, "block:TRX")
    assert p.block_link_sums.text() == "Power: to TRX 20 W over 1 link"  # the data link has no sum


def test_fields_of_an_interface_type_can_be_added_up(folder: Path, qtbot: object) -> None:
    w = _window(folder, qtbot)
    dialog = w.show_types()
    assert isinstance(dialog, TypesDialog)
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    dialog.confirm = lambda _lines: True  # type: ignore[method-assign]
    dialog.section.setCurrentIndex(dialog.section.findData("interface_types"))
    dialog.select("data")
    fields = dialog.show_fields()
    assert isinstance(fields, FieldsDialog)
    qtbot.addWidget(fields)  # type: ignore[attr-defined]
    fields.table.selectRow(0)
    fields.ask_field = lambda _old: FieldDef("Data rate", "Mbit/s", True, True)  # type: ignore[method-assign]
    assert fields.edit()
    assert load_types(folder / "config").interface_fields("data")[0].sum
    assert fields.table.item(0, 3).text() == S.YES
    _select(w, "block:OBC")  # the side panel follows at once
    assert w.properties.block_link_sums.text() == (
        "Data rate: from OBC 2 Mbit/s over 1 link\nPower: to OBC 12.5 W over 1 link"
    )
