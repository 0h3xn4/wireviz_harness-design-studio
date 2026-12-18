# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The PDF for a review in the block diagram editor (roadmap R63): Export picture… and Export
subsystem picture… offer "PDF for a review, A3 landscape" and "A4 landscape" beside SVG and PNG;
the page is the one of `blocks export --pdf`, with the title line of the project folder."""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QFileDialog

from hds.block_outputs import page_heading, pdf
from hds.blocks import FILE_NAME, Block
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "src" / "hds" / "examples" / FILE_NAME


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    out = tmp_path / "project"
    out.mkdir()
    (out / FILE_NAME).write_text(EXAMPLE.read_text(encoding="utf-8"), encoding="utf-8")
    return out


def _open(folder: Path, qtbot: object) -> BlockEditor:
    editor = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(editor)  # type: ignore[attr-defined]
    editor.load()
    editor.show()
    QApplication.processEvents()
    return editor


def _width_mm(data: bytes) -> float:
    found = re.search(rb"/MediaBox \[0 0 ([\d.]+) ", data)
    assert found is not None
    return float(found[1]) / 72 * 25.4


def test_the_file_dialog_offers_the_pdf_sheets() -> None:
    filters = S.BLK_EXPORT_FILTER.split(";;")
    assert filters[:2] == ["SVG drawing (*.svg)", "PNG picture (*.png)"]
    assert S.BLK_EXPORT_PDF_A3 in filters and S.BLK_EXPORT_PDF_A4 in filters
    assert "PDF" in S.BLK_ACTIONS["export"][1]  # the tooltip of Export picture…


def test_export_picture_writes_the_pdf_of_the_command(folder: Path, qtbot: object) -> None:
    editor = _open(folder, qtbot)
    before = (folder / FILE_NAME).read_bytes()
    out = editor.export_picture(folder / "review.pdf")
    assert out == folder / "review.pdf"
    heading = page_heading(folder)
    assert out.read_bytes() == pdf(editor.diagram, editor.status, heading=heading)
    assert round(_width_mm(out.read_bytes())) == 420  # A3 unless A4 is chosen
    assert (folder / FILE_NAME).read_bytes() == before and not editor.undo_stack.count()
    a4 = editor.export_picture(folder / "small.pdf", paper="A4")
    assert a4 is not None and round(_width_mm(a4.read_bytes())) == 297


def test_the_chosen_filter_gives_the_sheet(
    folder: Path, qtbot: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    editor = _open(folder, qtbot)
    messages: list[str] = []
    monkeypatch.setattr(editor, "show_message", messages.append)
    target = folder / "chosen.pdf"
    monkeypatch.setattr(
        QFileDialog,
        "getSaveFileName",
        lambda *_a, **_k: (str(target), S.BLK_EXPORT_PDF_A4),
    )
    assert editor.export_picture() == target
    assert round(_width_mm(target.read_bytes())) == 297
    assert "A4 landscape, smallest text" in messages[-1] and str(target) in messages[-1]
    monkeypatch.setattr(
        QFileDialog,
        "getSaveFileName",
        lambda *_a, **_k: (str(target), S.BLK_EXPORT_PDF_A3),
    )
    assert editor.export_subsystem_picture("Power") == target
    assert round(_width_mm(target.read_bytes())) == 420
    assert "A3 landscape" in messages[-1]
    heading = page_heading(folder, "Power")
    assert target.read_bytes() == pdf(
        editor.diagram, editor.status, subsystem="Power", heading=heading
    )


def test_a_diagram_with_an_error_writes_no_pdf(folder: Path, qtbot: object) -> None:
    editor = _open(folder, qtbot)
    name = editor.diagram.subsystems[0].name  # a block of the name of a subsystem: an error
    editor.apply(lambda d: replace(d, blocks=(*d.blocks, Block(name, "flight"))), "x")
    assert editor.export_picture(folder / "bad.pdf") is None
    assert not (folder / "bad.pdf").exists() and "errors" in editor.last_message
