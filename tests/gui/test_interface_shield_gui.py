# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The shield of an interface type in the Workbench (roadmap R145): the Types window edits the
`shield` of an interface type, and the side panel of a link on the System tab says what its
type asks for.

The devices and connectors are EXAMPLE data (the flatsat example), not a real design."""

from __future__ import annotations

import json
import shutil
from dataclasses import replace
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.types_dialog import EntryDialog, TypesDialog
from hds.vocabulary import InterfaceType, item, load_types

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    out = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, out)
    return out


def test_the_form_of_an_interface_type_has_the_shield_choice(qtbot: object) -> None:
    new = EntryDialog("interface_types", None)
    qtbot.addWidget(new)  # type: ignore[attr-defined]
    choice = new.shield_field
    assert [choice.itemText(i) for i in range(choice.count())] == [
        S.TYPES_SHIELD_NONE,
        S.TYPES_SHIELD_WORDS["overall"],
        S.TYPES_SHIELD_WORDS["pairs"],
    ]
    assert choice.currentData() is None and choice.toolTip() == S.TYPES_SHIELD_TIP
    new.key.setText("fibre feed")  # any name of the team
    choice.setCurrentIndex(choice.findData("pairs"))
    got = new.entry(None)
    assert isinstance(got, InterfaceType) and got.shield == "pairs"
    again = EntryDialog("interface_types", got)  # an edit shows the shield it has
    qtbot.addWidget(again)  # type: ignore[attr-defined]
    assert again.shield_field.currentData() == "pairs"
    again.shield_field.setCurrentIndex(0)
    cleared = again.entry(got)
    assert isinstance(cleared, InterfaceType) and cleared.shield is None
    block = EntryDialog("block_types", None)  # only an interface type has a shield
    qtbot.addWidget(block)  # type: ignore[attr-defined]
    assert not block.shield_field.isVisibleTo(block)


def test_the_types_window_shows_and_writes_the_shield(folder: Path, qtbot: object) -> None:
    dialog = TypesDialog(folder, folder / "config")
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    dialog.confirm = lambda _lines: True  # type: ignore[method-assign]
    dialog.section.setCurrentIndex(dialog.section.findData("interface_types"))
    assert dialog.table.horizontalHeaderItem(2).text() == S.TYPES_LINES_COLUMN
    rows = {dialog.table.item(r, 0).text(): r for r in range(dialog.table.rowCount())}
    can = "CAN_H, CAN_L, GND; overall shield; category signal"  # the category: D5
    assert dialog.table.item(rows["can"], 2).text() == can
    assert dialog.table.item(rows["spacewire"], 2).text() == "category signal"
    dialog.select("spacewire")
    old = item(dialog.types, "interface_types", "spacewire")
    assert isinstance(old, InterfaceType)
    dialog.ask_entry = lambda _e: replace(old, shield="overall")  # type: ignore[method-assign]
    assert dialog.edit()
    assert load_types(folder / "config").interface_shield("spacewire") == "overall"
    data = json.loads((folder / "config" / "types.json").read_text(encoding="utf-8"))
    assert data["interface_types"]["spacewire"]["shield"] == "overall"
    rows = {dialog.table.item(r, 0).text(): r for r in range(dialog.table.rowCount())}
    assert dialog.table.item(rows["spacewire"], 2).text() == "overall shield; category signal"


def test_the_side_panel_of_a_link_shows_the_shield(folder: Path, qtbot: object) -> None:
    w = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(w)  # type: ignore[attr-defined]
    w.load()
    w.show()
    QApplication.processEvents()
    p = w.properties
    w.canvas.select(["interface:IF-8"])  # data: shielded pairs
    QApplication.processEvents()
    assert p.if_form.isRowVisible(p.if_shield)
    assert p.if_shield.text() == S.BLK_SHIELD_TEXT["pairs"]
    w.canvas.select(["interface:IF-1"])  # power: no shield asked
    QApplication.processEvents()
    assert not p.if_form.isRowVisible(p.if_shield)
