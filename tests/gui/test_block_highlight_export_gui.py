# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Export picture… of the System tab with a highlight on (roadmap R140): it asks first whether
to export the highlighted picture (the default) or the whole diagram, offers a file name that
names the highlight, and writes what the canvas shows. Without a highlight nothing is asked.
The devices are EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from hds.block_outputs import FAINT_LEGEND, svg
from hds.blocks import FILE_NAME
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.block_highlight import NOT_BUILT, TYPES, Highlight
from hds.gui.dialogs import MessageBox
from hds.gui.main_window import MainWindow

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "tests" / "fixtures" / "project"

PLAN = """\
format: 1
title: Highlight export test (EXAMPLE)
subsystems:
  Avionics: {}
blocks:
  OBC: {type: flight, models: [FM, EM], subsystem: Avionics}
  PCDU: {type: flight, models: [FM, EM]}
  Payload: {type: flight, models: [FM]}
interfaces:
- {id: IF-1, from: OBC, to: PCDU, name: 28 V power, type: power}
- {id: IF-2, from: OBC, to: PCDU, name: CAN bus, type: data}
- {id: IF-3, from: OBC, to: Payload, name: RS422 data, type: data}
"""


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "project"
    shutil.copytree(PROJECT, folder)
    (folder / FILE_NAME).write_text(PLAN, encoding="utf-8")
    return folder


def _editor(window: MainWindow, folder: Path) -> BlockEditor:
    assert window.open_project(folder)
    window.tabs.setCurrentWidget(window.system)
    editor = window.system.editor
    assert editor is not None
    return editor


def _save_as(monkeypatch: pytest.MonkeyPatch, target: Path, starts: list[str]) -> None:
    def save(_parent, _title, start, _filter, selected="", *_a, **_k):
        starts.append(start)
        return str(target), selected

    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(save))


def test_with_a_highlight_it_asks_and_writes_the_highlighted_picture(
    qapp: QApplication, project: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = MainWindow()
    editor = _editor(window, project)
    editor.set_highlight(Highlight(TYPES, ("power",)))
    asked: list[str] = []

    def ask(what: str, empty: bool = False) -> bool:
        asked.append(what)
        return True

    monkeypatch.setattr(editor, "ask_highlighted_picture", ask)
    starts: list[str] = []
    _save_as(monkeypatch, tmp_path / "board.svg", starts)
    out = editor.export_picture()
    assert out == tmp_path / "board.svg"
    assert asked == ["power"]
    assert Path(starts[0]).name == "system.blocks.highlight-power.svg"
    text = out.read_text(encoding="utf-8")
    assert "Highlight: power, 1 of 3 links" in text and FAINT_LEGEND in text
    # a PDF names the highlight in its title line too
    pdf = editor.export_picture(tmp_path / "board.pdf", highlighted=True)
    assert pdf is not None and pdf.read_bytes().startswith(b"%PDF")
    # nothing is stored in the diagram file
    assert (project / FILE_NAME).read_text(encoding="utf-8") == PLAN
    window.close()


def test_the_whole_diagram_or_cancel(
    qapp: QApplication, project: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = MainWindow()
    editor = _editor(window, project)
    editor.set_highlight(Highlight(TYPES, ("data",)))
    answers = [False, None]
    monkeypatch.setattr(
        editor, "ask_highlighted_picture", lambda _what, empty=False: answers.pop(0)
    )
    starts: list[str] = []
    _save_as(monkeypatch, tmp_path / "whole.svg", starts)
    out = editor.export_picture()
    assert out is not None and Path(starts[0]).name == "system.blocks.svg"
    assert out.read_text(encoding="utf-8") == svg(editor.diagram, editor.status)
    assert editor.export_picture() is None  # Cancel: no file dialog, nothing written
    assert len(starts) == 1
    # a given path alone writes the whole diagram, as before
    plain = editor.export_picture(tmp_path / "plain.svg")
    assert plain is not None and "Highlight:" not in plain.read_text(encoding="utf-8")
    window.close()


def test_without_a_highlight_nothing_is_asked(
    qapp: QApplication, project: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = MainWindow()
    editor = _editor(window, project)

    def never(_what: str) -> bool:
        raise AssertionError("asked without a highlight")

    monkeypatch.setattr(editor, "ask_highlighted_picture", never)
    starts: list[str] = []
    _save_as(monkeypatch, tmp_path / "plain.svg", starts)
    assert editor.export_picture() == tmp_path / "plain.svg"
    assert Path(starts[0]).name == "system.blocks.svg"
    window.close()


def test_not_built_names_the_model_shown(
    qapp: QApplication, project: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = MainWindow()
    editor = _editor(window, project)
    editor.show_model.setCurrentIndex(editor.show_model.findData("FM"))
    editor.set_highlight(Highlight(NOT_BUILT))
    assert editor.highlight_file_part() == "highlight-not-built-FM"
    monkeypatch.setattr(editor, "ask_highlighted_picture", lambda _what, empty=False: True)
    starts: list[str] = []
    _save_as(monkeypatch, tmp_path / "open.svg", starts)
    out = editor.export_picture()
    assert out is not None and Path(starts[0]).name == "system.blocks.highlight-not-built-FM.svg"
    assert "Highlight: not built yet" in out.read_text(encoding="utf-8")
    window.close()


def test_the_question_offers_the_highlighted_picture_first(
    qapp: QApplication, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = MainWindow()
    editor = _editor(window, project)
    seen: dict[str, object] = {}
    clicks = ["default", "whole", "cancel"]

    def look(box: MessageBox) -> int:
        seen["title"] = box.windowTitle()
        seen["text"] = box.text()
        seen["default"] = box.defaultButton().text()
        buttons = {b.text(): b for b in box.buttons()}
        seen["buttons"] = list(buttons)
        how = clicks.pop(0)
        if how == "default":  # Enter takes the highlighted picture
            box.defaultButton().click()
        elif how == "whole":
            buttons[S.BLK_EXPORT_WHOLE].click()
        else:
            box.button(QMessageBox.StandardButton.Cancel).click()
        return 0

    monkeypatch.setattr(MessageBox, "exec", look)
    assert editor.ask_highlighted_picture("power") is True
    assert seen["title"] == S.BLK_EXPORT_WHICH_TITLE
    assert "power" in str(seen["text"]) and "whole diagram" in str(seen["text"])
    assert seen["default"] == S.BLK_EXPORT_HIGHLIGHTED
    assert S.BLK_EXPORT_WHOLE in seen["buttons"]  # type: ignore[operator]
    assert editor.ask_highlighted_picture("power") is False
    assert editor.ask_highlighted_picture("power") is None
    window.close()
