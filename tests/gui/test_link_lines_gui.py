# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The lines that a link must carry in the Workbench (roadmap R71): the Types window edits the
`lines` of an interface type, and the side panel of a link on the System tab shows them with
what the harness that builds it has."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.types_dialog import EntryDialog, TypesDialog
from hds.vocabulary import InterfaceType, TypesError, item, load_types

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    out = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, out)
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


def test_the_entry_form_edits_the_lines_of_an_interface_type(qtbot: object) -> None:
    new = EntryDialog("interface_types", None)
    qtbot.addWidget(new)  # type: ignore[attr-defined]
    new.key.setText("optical")
    new.lines_field.setText("FIBRE_TX, FIBRE_RX,")
    got = new.entry(None)
    assert isinstance(got, InterfaceType) and got.lines == ("FIBRE_TX", "FIBRE_RX")
    again = EntryDialog("interface_types", got)  # an edit shows the lines it has
    qtbot.addWidget(again)  # type: ignore[attr-defined]
    assert again.lines_field.text() == "FIBRE_TX, FIBRE_RX"
    again.lines_field.setText("A, a")
    with pytest.raises(TypesError, match="already"):
        again.entry(got)
    block = EntryDialog("block_types", None)  # only an interface type has lines
    qtbot.addWidget(block)  # type: ignore[attr-defined]
    assert not block.lines_field.isVisibleTo(block)


def test_the_types_window_shows_and_writes_the_lines(folder: Path, qtbot: object) -> None:
    dialog = TypesDialog(folder, folder / "config")
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    dialog.confirm = lambda _lines: True  # type: ignore[method-assign]
    dialog.section.setCurrentIndex(dialog.section.findData("interface_types"))
    heads = [dialog.table.horizontalHeaderItem(c).text() for c in range(3)]
    assert heads[2] == S.TYPES_LINES_COLUMN
    rows = {dialog.table.item(r, 0).text(): r for r in range(dialog.table.rowCount())}
    # the flatsat data type asks for shielded pairs too (R145): the column names it after them
    assert (
        dialog.table.item(rows["data"], 2).text()
        == "category signal; TX+, TX-, RX+, RX-, GND; shielded pairs"
    )  # D5
    assert dialog.table.item(rows["rf"], 2).text() == ""
    dialog.select("rf")
    old = item(dialog.types, "interface_types", "rf")
    assert isinstance(old, InterfaceType)
    from dataclasses import replace

    dialog.ask_entry = lambda _e: replace(old, lines=("RF", "SHIELD"))  # type: ignore[method-assign]
    assert dialog.edit()
    assert load_types(folder / "config").interface_lines("rf") == ("RF", "SHIELD")
    data = json.loads((folder / "config" / "types.json").read_text(encoding="utf-8"))
    assert data["interface_types"]["rf"] == {"lines": ["RF", "SHIELD"]}


def test_the_side_panel_of_a_link_shows_its_lines(folder: Path, qtbot: object) -> None:
    w = _window(folder, qtbot)
    p = w.properties
    _select(w, "interface:IF-8")
    assert p.if_lines.isVisibleTo(p) and p.if_form.isRowVisible(p.if_lines)
    assert p.if_lines.text() == "W105: all 5 found (TX+, TX-, RX+, RX-, GND)"
    _select(w, "interface:IF-10")  # spacewire has no lines: the row is hidden
    assert not p.if_form.isRowVisible(p.if_lines)


def test_the_side_panel_names_the_missing_lines(folder: Path, qtbot: object) -> None:
    path = folder / "W101.yml"
    path.write_text(path.read_text(encoding="utf-8").replace("RTN_TRX", "SPARE"), "utf-8")
    types = folder / "config" / "types.json"
    data = json.loads(types.read_text(encoding="utf-8"))
    data["interface_types"]["power"]["lines"] = ["+28V", "RTN"]
    types.write_text(json.dumps(data), encoding="utf-8")
    w = _window(folder, qtbot)
    _select(w, "interface:IF-2")
    assert w.properties.if_lines.text() == "W101: +28V found; missing RTN"
    assert "no wire for RTN in W101" in w.properties.if_status.text()  # the warning too
    _select(w, "interface:IF-12")  # the solar array line is +SA, its return RTN_SA
    assert w.properties.if_lines.text() == "W201: RTN found; missing +28V"


def test_a_link_with_no_harness_yet_lists_the_lines_to_build(folder: Path, qtbot: object) -> None:
    (folder / "W105.yml").unlink()
    (folder / "W105.meta.yaml").unlink()
    w = _window(folder, qtbot)
    _select(w, "interface:IF-8")
    assert w.properties.if_lines.text() == S.BLK_CARRIES_WAITING.format(
        lines="TX+, TX-, RX+, RX-, GND"
    )
