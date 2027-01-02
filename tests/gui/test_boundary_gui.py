# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Highlight > Across the boundary of… on the System tab and the sheets Boundary NAME of Export
list… (roadmap R170): the links with one block inside a subsystem and one outside light up with
their ends and the frame, the head counts them, a right-click on a frame offers it, Export
picture… offers the picture named after the subsystem. A view only: nothing is saved. The devices
are EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QFileDialog, QInputDialog

from hds.block_outputs import item_key
from hds.blocks import FILE_NAME
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.block_highlight import BOUNDARY, Highlight
from hds.gui.main_window import MainWindow
from hds.odf_read import ods_rows, sheet_names

ROOT = Path(__file__).resolve().parents[2]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


def _editor(window: MainWindow, folder: Path) -> BlockEditor:
    assert window.open_project(folder)
    window.tabs.setCurrentWidget(window.system)
    editor = window.system.editor
    assert editor is not None
    return editor


def _frame_pen(editor: BlockEditor, name: str) -> float:
    """The pen width of the frame of the subsystem `name` on the canvas, once the drawing is
    shown: on a slow runner the first drawing of the flatsat takes longer than
    BACKGROUND_AFTER_S, so the canvas draws the next state in its worker and the frame of the
    highlight came after the assert (seen on the system Python 3.12 job)."""
    editor.canvas.finish_drawing()
    frame = editor.canvas._items[item_key("subsystem", name)][0]
    return float(frame.pen().widthF())  # type: ignore[attr-defined]


# ---- R-BOUND-08: Highlight > Across the boundary of… ------------------------------------------
def test_the_menu_asks_for_the_subsystem_and_lights_its_boundary(
    qapp: QApplication, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = MainWindow()
    editor = _editor(window, project)
    before = (project / FILE_NAME).read_bytes()
    editor.highlight_menu.aboutToShow.emit()
    act = editor.actions_["highlight_boundary"]
    assert act in editor.highlight_menu.actions()
    assert act.text() == S.BLK_ACTIONS["highlight_boundary"][0]
    asked: list[list[str]] = []

    def pick(_parent, _title, _label, items, _index=0, _editable=True, *_a, **_k):
        asked.append(list(items))
        return "Payload", True

    monkeypatch.setattr(QInputDialog, "getItem", staticmethod(pick))
    act.trigger()
    assert asked == [["Flatsat table", "Power", "AOCS", "Avionics", "Payload", "EGSE bench"]]
    assert editor.highlight == Highlight(BOUNDARY, subsystem="Payload")
    assert editor.highlight_text() == "Highlight: across the boundary of Payload, 2 of 16 links"
    assert editor.highlight_button.isChecked()
    for key in ("interface:IF-5", "interface:IF-10", "block:CAMERA", "subsystem:Payload"):
        kind, name = key.split(":")
        assert not editor.canvas.is_faint(item_key(kind, name)), key
    assert editor.canvas.is_faint(item_key("interface", "IF-1"))
    assert _frame_pen(editor, "Payload") == 3.0  # the boundary frame is marked (CHKF-18)
    assert _frame_pen(editor, "Avionics") == 1.0
    editor.highlight_menu.aboutToShow.emit()
    assert act.isChecked()
    editor.set_highlight(None)
    assert not editor.canvas.is_faint(item_key("interface", "IF-1"))
    assert _frame_pen(editor, "Payload") == 1.0
    assert (project / FILE_NAME).read_bytes() == before  # a view only
    window.close()


def test_a_selected_frame_is_taken_without_a_question(
    qapp: QApplication, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = MainWindow()
    editor = _editor(window, project)
    assert editor.actions_["highlight_boundary"] in editor.canvas.frame_actions  # right-click

    def never(*_a: object, **_k: object) -> tuple[str, bool]:
        raise AssertionError("no question with one frame selected")

    monkeypatch.setattr(QInputDialog, "getItem", staticmethod(never))
    editor.canvas.select([item_key("subsystem", "Flatsat table")])
    assert editor.highlight_boundary()
    assert editor.highlight_text() == (
        "Highlight: across the boundary of Flatsat table, 5 of 16 links"
    )
    window.close()


def test_the_picture_and_the_list_of_the_system_tab(
    qapp: QApplication, project: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = MainWindow()
    editor = _editor(window, project)
    assert editor.highlight_boundary("Payload")
    starts: list[str] = []

    def save(_parent, _title, start, _filter, selected="", *_a, **_k):
        starts.append(start)
        return str(tmp_path / "payload.svg"), selected

    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(save))
    monkeypatch.setattr(editor, "ask_highlighted_picture", lambda what, empty=False: True)
    editor.export_picture()
    assert starts and starts[0].endswith("system.blocks.highlight-boundary-Payload.svg")
    text = (tmp_path / "payload.svg").read_text(encoding="utf-8")
    assert "across the boundary of Payload, 2 of 16 links" in text
    out = editor.export_list(tmp_path / "list.ods")
    assert out is not None
    assert "Boundary Payload" in sheet_names(out)
    rows = [cells for _n, cells in ods_rows(out, "Boundary Payload")]
    assert any("Flatsat W103" in r for r in rows)
    window.close()


def test_a_diagram_without_a_subsystem_says_so(qapp: QApplication, tmp_path: Path) -> None:
    folder = tmp_path / "flat"
    folder.mkdir()
    (folder / FILE_NAME).write_text(
        "format: 1\nblocks:\n  OBC: {type: obc, models: [FM]}\n", encoding="utf-8"
    )
    window = MainWindow()
    editor = _editor(window, folder)
    assert not editor.highlight_boundary()
    assert editor.highlight is None
    window.close()
