# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Highlight on the System tab (roadmap R57): interface types, links not built yet, items with a
field left empty or a requirement ID stay as they are, the rest is drawn faint. A view only: not
saved, not in exported pictures, Find still finds faint items. The devices, requirement IDs and
values are EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QInputDialog

from hds.block_outputs import svg
from hds.blocks import FILE_NAME, load_blocks
from hds.gui import strings as S
from hds.gui.block_canvas_items import FAINT
from hds.gui.block_editor import BlockEditor
from hds.gui.block_highlight import (
    EMPTY_FIELD,
    NOT_BUILT,
    REQUIREMENT,
    TYPES,
    Highlight,
    empty_fields,
    lit,
    toggled,
)
from hds.gui.main_window import MainWindow
from hds.vocabulary import load_types

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "tests" / "fixtures" / "project"
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"

PLAN = """\
format: 1
title: Highlight test (EXAMPLE)
subsystems:
  Avionics: {}
  Power: {}
  Core: {parent: Avionics}
blocks:
  OBC: {type: flight, models: [FM, EM], subsystem: Core, reqs: [REQ-OBC-1]}
  PCDU: {type: flight, models: [FM, EM], subsystem: Power}
  PDU: {type: flight, models: [FM, EM], subsystem: Power}
  Payload: {type: flight, models: [FM]}
  EGSE: {type: egse}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power}
- {id: IF-2, from: OBC, to: PCDU, name: CAN bus, type: data, reqs: [REQ-CAN-7]}
- {id: IF-3, from: OBC, to: Payload, name: RS422 data, type: data}
- {id: IF-4, from: Payload, to: PCDU, name: 28V power, type: power}
- {id: IF-5, from: EGSE, to: OBC, name: Test UART, type: data}
"""


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "project"
    shutil.copytree(PROJECT, folder)
    meta = folder / "W003.meta.yaml"  # W003 builds IF-3 and IF-4 for FM
    meta.write_text(
        "harness: {kind: FM, implements: [IF-3, IF-4]}\n" + meta.read_text(encoding="utf-8"),
        "utf-8",
    )
    (folder / FILE_NAME).write_text(PLAN, encoding="utf-8")
    return folder


def _editor(window: MainWindow, folder: Path) -> BlockEditor:
    assert window.open_project(folder)
    window.tabs.setCurrentWidget(window.system)
    editor = window.system.editor
    assert editor is not None
    return editor


def _faint(editor: BlockEditor) -> set[str]:
    canvas = editor.canvas
    return {k for k in canvas._items if canvas.is_faint(k)}


# ---- R-VIEW-01: interface types, one or several -------------------------------------------------
def test_a_type_highlight_keeps_its_links_and_their_end_blocks(project: Path) -> None:
    d = load_blocks(project / FILE_NAME)
    got = lit(d, Highlight(TYPES, ("power",)))
    assert got.keys == {
        "interface:IF-1",
        "interface:IF-4",
        "block:OBC",
        "block:PCDU",
        "block:Payload",
        # the frames that hold a highlighted block, at any depth
        "subsystem:Core",
        "subsystem:Avionics",
        "subsystem:Power",
    }
    assert (got.links, got.all_links) == (2, 5)
    both = lit(d, Highlight(TYPES, ("power", "data")))
    assert both.links == 5 and "block:EGSE" in both.keys
    assert "block:PDU" not in both.keys  # a block with no link of the types is faint
    assert lit(d, Highlight(TYPES, ("nothing-like-it",))).keys == frozenset()


def test_ticking_types_adds_and_removes_them(project: Path) -> None:
    one = toggled(None, "power")
    assert one == Highlight(TYPES, ("power",))
    two = toggled(one, "data")
    assert two == Highlight(TYPES, ("power", "data"))
    assert toggled(two, "power") == Highlight(TYPES, ("data",))
    assert toggled(Highlight(TYPES, ("data",)), "data") is None  # the last one ends it
    # another kind gives way to a type
    assert toggled(Highlight(NOT_BUILT), "power") == Highlight(TYPES, ("power",))


def test_the_menu_ticks_types_and_the_rest_is_drawn_faint(qapp: QApplication, project: Path):
    window = MainWindow()
    editor = _editor(window, project)
    editor.fill_highlight_menu()
    names = [a.objectName() for a in editor.highlight_menu.actions()]
    for key in ("power", "data"):
        assert f"block_highlight_type_{key}" in names
    power = next(
        a for a in editor.highlight_menu.actions() if a.objectName() == "block_highlight_type_power"
    )
    power.trigger()
    assert editor.highlight == Highlight(TYPES, ("power",))
    assert _faint(editor) == {
        "interface:IF-2",
        "interface:IF-3",
        "interface:IF-5",
        "block:EGSE",
        "block:PDU",
    }
    for item in editor.canvas.items_of("interface:IF-2"):
        assert item.opacity() == pytest.approx(FAINT)
    for item in editor.canvas.items_of("interface:IF-1"):
        assert item.opacity() == pytest.approx(1.0)
    # a port of a highlighted block whose links are all faint is faint too
    assert editor.canvas.port_items  # the box connectors of the built links
    for (block, connector), (item, _pt) in editor.canvas.port_items.items():
        port = next(p for p in editor.canvas.ports[block] if p.connector == connector)
        dim = block in ("EGSE", "PDU") or (
            bool(port.links) and not ({"IF-1", "IF-4"} & set(port.links))
        )
        assert item.opacity() == pytest.approx(FAINT if dim else 1.0), (block, connector)
    editor.fill_highlight_menu()  # the tick shows what the highlight shows
    power = next(
        a for a in editor.highlight_menu.actions() if a.objectName() == "block_highlight_type_power"
    )
    assert power.isChecked()
    window.close()


# ---- R-VIEW-02: the links not built yet, for the model shown ------------------------------------
def test_not_built_follows_the_model_that_show_shows(qapp: QApplication, project: Path) -> None:
    window = MainWindow()
    editor = _editor(window, project)
    editor.show_model.setCurrentIndex(editor.show_model.findData("FM"))
    editor.refresh_status()
    editor.actions_["highlight_not_built"].trigger()
    assert editor.highlight == Highlight(NOT_BUILT)
    faint = _faint(editor)
    # W003 builds IF-3 and IF-4 for FM, W004 builds IF-5 for any model: they are faint
    assert {"interface:IF-3", "interface:IF-4", "interface:IF-5"} <= faint
    assert "interface:IF-1" not in faint and "interface:IF-2" not in faint
    assert S.BLK_HL_STATE_LINKS.format(
        what=S.BLK_HL_NOT_BUILT_SHORT.format(model="FM"), n=2, total=5
    ) in (editor.counts.text())
    # the EM does not need the links of the FM-only payload: they are not "not built yet"
    editor.show_model.setCurrentIndex(editor.show_model.findData("EM"))
    editor.refresh_status()
    assert {"interface:IF-3", "interface:IF-4"} <= _faint(editor)
    assert "interface:IF-1" not in _faint(editor)
    window.close()


def test_not_built_is_not_known_while_the_diagram_has_errors(project: Path) -> None:
    d = load_blocks(project / FILE_NAME)
    got = lit(d, Highlight(NOT_BUILT), None)
    assert got.links == got.all_links and got.blocks == got.all_blocks  # nothing faint


# ---- R-VIEW-03: a field left empty -------------------------------------------------------------
def test_empty_field_finds_the_items_with_a_field_of_their_type_left_empty() -> None:
    d = load_blocks(FLATSAT / FILE_NAME, load_types(FLATSAT / "config"))
    camera = d.block("CAMERA")
    assert camera is not None
    assert "Power" in empty_fields(d, camera)  # the flatsat camera has no Power (EXAMPLE)
    got = lit(d, Highlight(EMPTY_FIELD))
    assert "block:CAMERA" in got.keys
    for b in d.blocks:  # a block with every field filled in, or with none, is faint
        assert (f"block:{b.name}" in got.keys) == bool(empty_fields(d, b))


# ---- R-VIEW-04: a requirement ID ---------------------------------------------------------------
def test_a_requirement_id_highlights_the_items_that_name_it(project: Path) -> None:
    d = load_blocks(project / FILE_NAME)
    assert lit(d, Highlight(REQUIREMENT, requirement="req-obc-1")).keys == {
        "block:OBC",
        "subsystem:Core",
        "subsystem:Avionics",
    }
    got = lit(d, Highlight(REQUIREMENT, requirement="REQ-CAN-7"))
    assert got.keys == {"interface:IF-2"} and got.links == 1 and got.blocks == 0


def test_requirement_id_asks_with_the_ids_offered(
    qapp: QApplication, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = MainWindow()
    editor = _editor(window, project)
    offered: list[list[str]] = []

    def pick(*args: object) -> tuple[str, bool]:
        offered.append(list(args[3]))  # type: ignore[call-overload]
        return "REQ-CAN-7", True

    monkeypatch.setattr(QInputDialog, "getItem", pick)
    editor.actions_["highlight_requirement"].trigger()
    assert offered and {"REQ-OBC-1", "REQ-CAN-7"} <= set(offered[0])
    assert editor.highlight == Highlight(REQUIREMENT, requirement="REQ-CAN-7")
    assert "interface:IF-2" not in _faint(editor) and "block:OBC" in _faint(editor)
    monkeypatch.setattr(QInputDialog, "getItem", lambda *a: ("", False))
    assert not editor.highlight_requirement()  # Cancel keeps the highlight
    assert editor.highlight == Highlight(REQUIREMENT, requirement="REQ-CAN-7")
    window.close()


# ---- R-VIEW-05: the toolbar button and the state line say it is on ------------------------------
def test_the_button_and_the_head_say_that_a_highlight_is_on(
    qapp: QApplication, project: Path
) -> None:
    window = MainWindow()
    editor = _editor(window, project)
    button = editor.highlight_button
    assert not button.isChecked() and button.text() == S.BLK_HL
    editor.toggle_highlight_type("power")
    name = editor.types.interface_type("power").name
    line = S.BLK_HL_STATE_LINKS.format(what=name, n=2, total=5)
    assert line in editor.counts.text()
    assert editor.last_message == line  # the status bar too
    # pressed, with the short text (a longer one pushed New harness off: VIS2-03); the tooltip,
    # the head and the status bar say what it shows
    assert button.isChecked() and button.text() == S.BLK_HL
    assert name in button.toolTip()
    editor.highlight_requirement("REQ-OBC-1")
    assert (
        S.BLK_HL_STATE_ITEMS.format(what="REQ-OBC-1", blocks=1, all_blocks=5, links=0, all_links=5)
        in editor.counts.text()
    )
    window.close()


# ---- R-VIEW-06: Nothing and Esc end it ---------------------------------------------------------
def test_nothing_and_esc_end_the_highlight(qapp: QApplication, project: Path) -> None:
    window = MainWindow()
    editor = _editor(window, project)
    assert not editor.actions_["highlight_off"].isEnabled() or editor.highlight is None
    editor.toggle_highlight_type("data")
    editor.fill_highlight_menu()
    assert editor.actions_["highlight_off"].isEnabled()
    editor.actions_["highlight_off"].trigger()
    assert editor.highlight is None and _faint(editor) == set()
    assert editor.last_message == S.BLK_HL_ENDED
    assert not editor.highlight_button.isChecked()
    # Esc: first the selection goes, then the highlight
    editor.toggle_highlight_type("data")
    editor.canvas.select(["block:OBC"])
    QTest.keyClick(editor.canvas, Qt.Key.Key_Escape)
    assert editor.canvas.selected == [] and editor.highlight is not None
    QTest.keyClick(editor.canvas, Qt.Key.Key_Escape)
    assert editor.highlight is None
    window.close()


# ---- R-VIEW-07: a view only: not saved, not in pictures; it follows edits -----------------------
def test_a_highlight_is_not_saved_and_not_in_exported_pictures(
    qapp: QApplication, project: Path, tmp_path: Path
) -> None:
    window = MainWindow()
    editor = _editor(window, project)
    before = (project / FILE_NAME).read_bytes()
    plain = editor.export_picture(tmp_path / "plain.svg")
    editor.toggle_highlight_type("power")
    assert (project / FILE_NAME).read_bytes() == before
    out = editor.export_picture(tmp_path / "picture.svg")
    assert out is not None and plain is not None
    assert out.read_text(encoding="utf-8") == plain.read_text(encoding="utf-8")
    assert out.read_text(encoding="utf-8") == svg(editor.diagram, editor.status)
    # an edit keeps the highlight: a new power link stays as it is at once
    editor.link("EGSE", "PCDU")
    new = [i for i in editor.diagram.interfaces if {i.from_block, i.to_block} == {"EGSE", "PCDU"}]
    assert new
    key = f"interface:{new[0].id}"
    assert editor.canvas.is_faint(key) == (new[0].type != "power")
    window.close()


# ---- R-VIEW-08: Find still finds and shows a faint item ----------------------------------------
def test_find_still_finds_and_selects_a_faint_item(qapp: QApplication, project: Path) -> None:
    window = MainWindow()
    editor = _editor(window, project)
    editor.toggle_highlight_type("power")
    assert editor.canvas.is_faint("block:EGSE")
    assert "block:EGSE" in [f.item for f in editor.find_text("EGSE")]
    assert editor.show_keys(["block:EGSE"]) == ["block:EGSE"]
    assert editor.canvas.selected == ["block:EGSE"]
    # the selection mark is drawn in full on the faint block
    assert all(item.opacity() == pytest.approx(1.0) for item in editor.canvas.overlay)
    window.close()
