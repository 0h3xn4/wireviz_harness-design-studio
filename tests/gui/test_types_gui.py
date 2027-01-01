# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Your own types in the Workbench (`hds.gui.types_dialog`, the block diagram editor, the
Inspector): the choices follow `config/types.json`, new types are added, changed, renamed and
removed in the Types window, and a rename reaches every file of the project."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QComboBox

from hds.blocks import FILE_NAME, load_blocks
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.commands import pin_id
from hds.gui.edit_dialogs import NewHarnessDialog
from hds.gui.inspector_fields import ADD_TYPE
from hds.gui.main_window import MainWindow
from hds.gui.types_dialog import TypesDialog
from hds.meta import load_meta
from hds.vocabulary import BlockType, Named, Termination, fallback_block, load_types

FIX = Path(__file__).resolve().parents[1] / "fixtures"

DIAGRAM = """\
format: 1
blocks:
  OBC: {type: flight, models: [PFM, EM], x: 30, y: 60, width: 150, height: 60}
  Optical bench: {type: lab, x: 400, y: 60, width: 150, height: 60}
interfaces:
- {id: IF-1, from: OBC, to: Optical bench, name: Stimulus, type: optical}
"""
TYPES = {
    "block_types": {"lab": {"name": "lab instrument"}, "gse": {"hidden": True}},
    "models": {"PFM": {"name": "protoflight model"}},
    "interface_types": {"optical": {"name": "optical fibre"}},
    "terminations": {"IDC": {"name": "insulation displacement", "crimped": False}},
}


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    out = tmp_path / "project"
    (out / "config").mkdir(parents=True)
    (out / FILE_NAME).write_text(DIAGRAM, encoding="utf-8")
    (out / "config" / "types.json").write_text(json.dumps(TYPES), encoding="utf-8")
    shutil.copy(FIX / "bench.yml", out / "W001.yml")
    side = (FIX / "bench.meta.yaml").read_text(encoding="utf-8")
    (out / "W001.meta.yaml").write_text("harness: {kind: PFM}\n" + side, encoding="utf-8")
    return out


def _window(folder: Path, qtbot: object) -> BlockEditor:
    window = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    window.load()
    window.show()
    QApplication.processEvents()
    return window


def _items(combo: QComboBox) -> list[tuple[str, object]]:
    return [(combo.itemText(i), combo.itemData(i)) for i in range(combo.count())]


def test_the_editor_offers_the_types_of_the_project(folder: Path, qtbot: object) -> None:
    """Fails on 6.18: the type, model and link choices were fixed lists."""
    w = _window(folder, qtbot)
    assert ("optical fibre", "optical") in _items(w.link_type)
    assert "PFM" in [d for _t, d in _items(w.show_model)]
    w.canvas.select(["block:Optical bench"])
    QApplication.processEvents()
    types = _items(w.properties.block_type)
    assert ("lab instrument", "lab") in types and "gse" not in [d for _t, d in types]
    w.canvas.select(["block:OBC"])
    QApplication.processEvents()
    assert list(w.properties.models) == ["FM", "EM", "QM", "Flatsat", "PFM"]
    assert w.properties.models["PFM"].isChecked()
    names = [a.text() for a in w.add_menu.actions()]
    assert "Lab instrument" in names
    assert not w.actions_["add_gse"].isVisible()  # hidden by the project
    made = w.add_block("lab")
    assert made == "Lab instrument" and w.diagram.block(made).type == "lab"  # type: ignore[union-attr]


def test_a_block_can_get_a_type_of_the_project(folder: Path, qtbot: object) -> None:
    w = _window(folder, qtbot)
    w.canvas.select(["block:OBC"])
    QApplication.processEvents()
    p = w.properties
    p.block_type.setCurrentIndex(p.block_type.findData("lab"))
    p._block()
    assert w.diagram.block("OBC").type == "lab"  # type: ignore[union-attr]
    assert w.diagram.block("OBC").models == ()  # type: ignore[union-attr]  # lab serves every model


def test_the_types_window_adds_and_renames_through_the_files(folder: Path, qtbot: object) -> None:
    w = _window(folder, qtbot)
    dialog = w.show_types()
    assert isinstance(dialog, TypesDialog)
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    asked: list[list[str]] = []
    dialog.confirm = lambda lines: asked.append(lines) or True  # type: ignore[method-assign]
    # add a block type with models
    rover = BlockType("rover", "rover unit", True, "#e0f2f1", "#00695c", "Rover unit")
    dialog.ask_entry = lambda _e: rover  # type: ignore[method-assign]
    assert dialog.add()
    assert load_types(folder / "config").block_type("rover").models
    assert "Rover unit" in [a.text() for a in w.add_menu.actions()]
    # rename the model PFM: the diagram and the sidecar follow
    dialog.section.setCurrentIndex(dialog.section.findData("models"))
    dialog.select("PFM")
    dialog.ask_text = lambda *_a: "PFM2"  # type: ignore[method-assign]
    assert dialog.rename()
    assert "W001.meta.yaml: harness.kind PFM -> PFM2" in asked[-1]
    assert load_meta(folder / "W001.meta.yaml").harness.kind == "PFM2"
    assert w.diagram.block("OBC").models == ("PFM2", "EM")  # type: ignore[union-attr]
    assert load_blocks(folder / FILE_NAME).block("OBC").models == ("PFM2", "EM")  # type: ignore[union-attr]


def test_the_types_window_removes_with_a_replacement(folder: Path, qtbot: object) -> None:
    w = _window(folder, qtbot)
    dialog = w.show_types()
    assert isinstance(dialog, TypesDialog)
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    dialog.confirm = lambda _lines: True  # type: ignore[method-assign]
    dialog.select("lab")
    dialog.ask_replacement = lambda *_a: None  # type: ignore[method-assign]
    assert not dialog.remove()  # in use and no replacement: nothing changes
    assert load_types(folder / "config").is_block_type("lab")
    dialog.ask_replacement = lambda *_a: "egse"  # type: ignore[method-assign]
    assert dialog.remove()
    assert w.diagram.block("Optical bench").type == "egse"  # type: ignore[union-attr]
    assert not load_types(folder / "config").is_block_type("lab")
    # edit a shipped one: its text changes, the file keeps only the difference
    dialog.section.setCurrentIndex(dialog.section.findData("harness_kinds"))
    dialog.select("TVAC")
    dialog.ask_entry = lambda _e: Named("TVAC", "thermal test harness")  # type: ignore[method-assign]
    assert dialog.edit()
    own = json.loads((folder / "config" / "types.json").read_text(encoding="utf-8"))
    assert own["harness_kinds"]["TVAC"] == {"name": "thermal test harness"}


def test_every_change_is_in_the_file_before_the_types_change(folder: Path, qtbot: object) -> None:
    """A change is written at once, so the Types window opens with no question; a diagram open
    read-only (another Workbench holds it) gets no Types window."""
    w = _window(folder, qtbot)
    w.add_block("flight")
    assert load_blocks(folder / FILE_NAME).block("Unit") is not None
    assert not w.is_modified()
    dialog = w.show_types()
    assert isinstance(dialog, TypesDialog)
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    dialog.close()
    w.read_only = True
    assert w.show_types() is None
    assert w.last_message == S.TYPES_READ_ONLY


def test_the_workbench_offers_the_kinds_of_the_project(folder: Path, qtbot: object) -> None:
    main = MainWindow()
    qtbot.addWidget(main)  # type: ignore[attr-defined]
    main.set_config_dir(folder / "config")
    assert "PFM" in main.types.kind_keys()
    dialog = NewHarnessDialog(lambda _k: True, main, kinds=lambda: main.types)
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    datas = [dialog.kind.itemData(i) for i in range(dialog.kind.count())]
    assert datas == ["", "FM", "EM", "QM", "Flatsat", "TVAC", "PFM"]
    assert dialog.kind.itemText(6) == S.KIND_ITEM.format(
        kind="PFM", name="protoflight model harness"
    )
    kinds, texts = main.inspector._kinds()
    assert "PFM" in kinds and texts["PFM"] == dialog.kind.itemText(6)
    assert main.open_file(folder / "W001.yml")
    assert main.store.doc.meta.harness.kind == "PFM"
    window = main.show_types()
    assert isinstance(window, TypesDialog) and window.config_dir == folder / "config"


def test_the_inspector_offers_the_terminations_of_the_project(folder: Path, qtbot: object) -> None:
    """Fails on 6.18: the termination of a pin was crimp or solder only."""
    main = MainWindow()
    qtbot.addWidget(main)  # type: ignore[attr-defined]
    main.ask_unsaved = lambda: "discard"  # type: ignore[method-assign]
    main.set_config_dir(folder / "config")
    assert main.open_file(folder / "W001.yml")
    main.store.select([pin_id("J1", "1")])
    QApplication.processEvents()
    box = main.inspector.editors["termination"]
    assert isinstance(box, QComboBox)
    assert _items(box)[1:] == [
        ("crimp", "crimp"),
        ("solder", "solder"),
        (S.TERMINATION_ITEM.format(key="IDC", name="insulation displacement"), "IDC"),
        (S.ADD_TYPE_ITEM, ADD_TYPE),  # to the Types window (REC-17)
    ]
    box.setCurrentIndex(box.findData("IDC"))
    box.activated.emit(box.currentIndex())
    assert main.store.doc.meta.pin("J1", "1").termination == "IDC"
    keys, texts = main.inspector._terminations("splice_termination")
    assert texts["crimp"] == "crimp splice" and texts["IDC"].startswith("IDC")


def test_the_types_window_has_the_pin_terminations(folder: Path, qtbot: object) -> None:
    dialog = TypesDialog(folder, folder / "config")
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    dialog.section.setCurrentIndex(dialog.section.findData("terminations"))
    header = dialog.table.horizontalHeaderItem(2)
    assert header is not None and header.text() == S.TYPES_CRIMPED_COLUMN
    rows = [
        [dialog.table.item(r, c).text() for c in range(3)]  # type: ignore[union-attr]
        for r in range(dialog.table.rowCount())
    ]
    assert rows == [
        ["crimp", "crimp", S.YES],
        ["solder", "solder", S.NO],
        ["IDC", "insulation displacement", S.NO],
    ]
    dialog.confirm = lambda _lines: True  # type: ignore[method-assign]
    dialog.ask_entry = lambda _e: Termination("weld", "resistance weld", False)  # type: ignore[method-assign]
    assert dialog.add()
    assert load_types(folder / "config").crimped("weld") is False


def test_a_fallback_type_reads_as_not_in_the_file() -> None:
    from hds.gui.block_properties import type_text

    assert type_text(fallback_block("rocket")) == "rocket (not in config/types.json)"
    assert type_text(fallback_block("rocket", known=True)) == "rocket"


def test_the_entry_window_sets_every_key_of_types_json(qtbot: object, tmp_path: Path) -> None:
    """Recreatable in the Workbench (examples): the border colour of a block type and the width
    and dashes of an interface type, as the flatsat's config/types.json holds them (G2)."""
    from hds.gui.types_dialog import EntryDialog
    from hds.vocabulary import InterfaceType, Types, TypesError, automatic_dashes, own_entries, put

    d = EntryDialog("block_types", None)
    qtbot.addWidget(d)  # type: ignore[attr-defined]
    d.key.setText("breakout")
    d.colour.setText("#eeeeee")
    d.border.setText("#333333")
    block = d.entry(None)
    assert isinstance(block, BlockType)
    assert (block.fill, block.stroke) == ("#eeeeee", "#333333")
    d.border.setText("dark")
    with pytest.raises(TypesError):
        d.entry(None)
    line = EntryDialog("interface_types", None)
    qtbot.addWidget(line)  # type: ignore[attr-defined]
    line.key.setText("umbilical")
    line.width_field.setText("3")
    line.dashes_field.setText("6 2 1 2")
    t = line.entry(None)
    assert isinstance(t, InterfaceType) and (t.width, t.dashes) == (3.0, (6.0, 2.0, 1.0, 2.0))
    again = EntryDialog("interface_types", t)  # an edit shows the values it has
    qtbot.addWidget(again)  # type: ignore[attr-defined]
    assert (again.width_field.text(), again.dashes_field.text()) == ("3", "6 2 1 2")
    again.dashes_field.setText("solid")
    solid = again.entry(t)
    assert isinstance(solid, InterfaceType) and solid.dashes == () and solid.width == 3.0
    assert EntryDialog("interface_types", solid).dashes_field.text() == "solid"
    # REC-18: an empty field is the automatic pattern of the type, and nothing is written
    again.dashes_field.setText("")
    auto = again.entry(t)
    assert isinstance(auto, InterfaceType) and auto.dashes == automatic_dashes("umbilical")
    assert auto.dashes and "dashes" not in (own_entries(put(Types(), "interface_types", auto)) or {}).get(
        "interface_types", {}
    ).get("umbilical", {})
    assert EntryDialog("interface_types", auto).dashes_field.text() == ""
    for width, dashes in (("0", ""), ("13", ""), ("x", ""), ("2", "6 -1"), ("2", "a")):
        again.width_field.setText(width)
        again.dashes_field.setText(dashes)
        with pytest.raises(TypesError):
            again.entry(t)
