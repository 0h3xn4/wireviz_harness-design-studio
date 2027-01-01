# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Pictures of block types in the Workbench (roadmap R36): the System tab canvas draws the
picture of each block as `blocks export` does (also in the dark theme), the Types window chooses
a picture of the tool, of `config/icons/` or a new SVG file (checked at once, copied when the
change is written), and the Add menu and the Type box show the pictures."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QGraphicsPathItem

from hds.block_icons import SHIPPED_PICTURES
from hds.block_outputs import Icon, drawing
from hds.blocks import FILE_NAME
from hds.gui import strings as S
from hds.gui.block_canvas_items import KEY, dark_block
from hds.gui.block_editor import BlockEditor
from hds.gui.theme import apply_theme
from hds.gui.types_dialog import EntryDialog, TypesDialog
from hds.vocabulary import load_types

SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{}</svg>'
DIAGRAM = """\
format: 1
blocks:
  OBC: {type: flight, models: [FM], x: 30, y: 60, width: 150, height: 60}
  RW1: {type: wheel, models: [FM], x: 300, y: 60, width: 150, height: 60}
  PCDU: {type: pcdu, models: [FM], x: 30, y: 220, width: 150, height: 60}
interfaces:
- {id: IF-1, from: OBC, to: RW1, name: wheel data, type: data}
- {id: IF-2, from: PCDU, to: OBC, name: 28 V, type: power}
"""
TYPES = {
    "block_types": {
        "wheel": {"name": "reaction wheel", "models": True, "icon": "reaction_wheel"},
        "pcdu": {"name": "power unit", "models": True, "icon": "pcdu.svg"},
    }
}


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    out = tmp_path / "project"
    (out / "config" / "icons").mkdir(parents=True)
    (out / FILE_NAME).write_text(DIAGRAM, encoding="utf-8")
    (out / "config" / "types.json").write_text(json.dumps(TYPES), encoding="utf-8")
    (out / "config" / "icons" / "pcdu.svg").write_text(
        SVG.format('<path d="M13 2 3 14h9l-1 8 10-12h-9l1-8z"/>'), encoding="utf-8"
    )
    return out


def _window(folder: Path, qtbot: object) -> BlockEditor:
    window = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    window.load()
    window.show()
    QApplication.processEvents()
    return window


def _picture_items(w: BlockEditor, key: str) -> list[QGraphicsPathItem]:
    """The path items of `key` that draw its picture (no fill of a block, a round cap)."""
    return [
        i
        for i in w.canvas.items_of(key)
        if isinstance(i, QGraphicsPathItem) and i.pen().capStyle().name == "RoundCap"
    ]


def test_the_canvas_draws_the_picture_of_each_block_as_the_export_does(
    folder: Path, qtbot: object
) -> None:
    """Fails on 6.23: the canvas drew blocks with the colours of their type only."""
    w = _window(folder, qtbot)
    want = {s.key for s in drawing(w.diagram).shapes if isinstance(s, Icon) and s.key}
    assert want == {"block:RW1", "block:PCDU"}
    for key in want:
        (item,) = _picture_items(w, key)
        assert item.data(KEY) == key  # a click on the picture selects the block
    assert not _picture_items(w, "block:OBC")
    stroke = load_types(folder / "config").block_type("wheel").stroke
    (item,) = _picture_items(w, "block:RW1")
    assert item.pen().color().name() == stroke


@pytest.fixture
def dark(qapp: QApplication) -> Iterator[None]:
    apply_theme(qapp, "dark")
    yield
    apply_theme(qapp, "light")


def test_the_picture_keeps_the_block_colour_in_the_dark_theme(
    folder: Path, qtbot: object, dark: None
) -> None:
    del dark
    w = _window(folder, qtbot)
    stroke = load_types(folder / "config").block_type("wheel").stroke
    (item,) = _picture_items(w, "block:RW1")
    # as the outline of the block: the hue of the type, light on the dark fill (VIS10-09)
    assert item.pen().color() == dark_block(stroke, fill=False)


def test_the_type_box_and_the_add_menu_show_the_pictures(folder: Path, qtbot: object) -> None:
    w = _window(folder, qtbot)
    w.canvas.select(["block:RW1"])
    QApplication.processEvents()
    combo = w.properties.block_type
    n = combo.findData("wheel")
    assert n >= 0 and not combo.itemIcon(n).isNull()
    add = {a.text(): a for a in w.add_menu.actions()}
    assert not add["Reaction wheel"].icon().isNull()  # the name without "Add" (VIS10-15)


def test_the_types_window_offers_every_picture_and_shows_them(folder: Path, qtbot: object) -> None:
    w = _window(folder, qtbot)
    dialog = w.show_types()
    assert isinstance(dialog, TypesDialog)
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    row = [dialog.table.item(r, 0).text() for r in range(dialog.table.rowCount())].index("pcdu")
    cell = dialog.table.item(row, 0)
    assert not cell.icon().isNull() and "pcdu.svg" in cell.toolTip()
    form = EntryDialog("block_types", load_types(folder / "config").block_type("pcdu"), dialog,
                       folder / "config")  # fmt: skip
    qtbot.addWidget(form)  # type: ignore[attr-defined]
    data = [form.picture.itemData(i) for i in range(form.picture.count())]
    assert data[0] == "" and data[1 : 1 + len(SHIPPED_PICTURES)] == list(SHIPPED_PICTURES)
    assert "pcdu.svg" in data and data[-1] == EntryDialog.ADD
    assert form.chosen_picture() == "pcdu.svg"
    assert form.picture.toolTip() == S.TYPES_PICTURE_TIP


def test_a_new_svg_file_is_checked_at_once_and_copied_with_the_change(
    folder: Path, tmp_path: Path, qtbot: object
) -> None:
    """Fails on 6.23: a block type had no picture."""
    w = _window(folder, qtbot)
    dialog = w.show_types()
    assert isinstance(dialog, TypesDialog)
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    asked: list[list[str]] = []
    dialog.confirm = lambda lines: asked.append(lines) or True  # type: ignore[method-assign]
    bad = tmp_path / "web.svg"
    bad.write_text(SVG.format('<image href="https://example.invalid/obc.png"/>'), "utf-8")
    good = tmp_path / "obc.svg"
    good.write_text(SVG.format('<rect x="3" y="3" width="18" height="18"/>'), "utf-8")

    def ask(entry: object) -> object:
        form = EntryDialog("block_types", entry, dialog, folder / "config")  # type: ignore[arg-type]
        qtbot.addWidget(form)  # type: ignore[attr-defined]
        form.picture.setCurrentIndex(form.picture.findData("battery"))
        form.picture_chosen()
        form.ask_svg_file = lambda: str(bad)  # type: ignore[method-assign]
        form.picture.setCurrentIndex(form.picture.findData(EntryDialog.ADD))
        form.picture_chosen()
        assert "outside itself" in form.picture_note.text()  # refused, says why
        assert form.chosen_picture() == "battery"  # the choice before stays
        form.ask_svg_file = lambda: str(good)  # type: ignore[method-assign]
        form.picture.setCurrentIndex(form.picture.findData(EntryDialog.ADD))
        form.picture_chosen()
        assert form.chosen_picture() == "obc.svg"
        got = form.entry(entry)  # type: ignore[arg-type]
        dialog.new_pictures = form.pictures
        return got

    dialog.ask_entry = ask  # type: ignore[method-assign]
    dialog.select("flight")
    assert dialog.edit()
    assert "config/icons/obc.svg: added" in asked[-1]
    assert (folder / "config" / "icons" / "obc.svg").read_bytes() == good.read_bytes()
    assert load_types(folder / "config").block_type("flight").icon == "obc.svg"
    QApplication.processEvents()
    assert _picture_items(w, "block:OBC")  # the canvas follows at once
