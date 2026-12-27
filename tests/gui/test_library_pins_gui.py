# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The free pins of the side panel and Pins of a device follow the Library device of a block
(CHKI-05, roadmap R230): after the Library device of a block changed they still listed the
connectors and pins of the old device, until a harness, a library file or a block name changed.
All values are EXAMPLE data."""

from __future__ import annotations

import shutil
from dataclasses import replace
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from hds.blocks import Diagram
from hds.device_pins import read_project_pins
from hds.free_pins import free_pins_of, read_free_pins
from hds.gui.block_editor import BlockEditor
from hds.gui.main_window import MainWindow

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def flatsat(window: MainWindow, tmp_path: Path) -> tuple[BlockEditor, Path]:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    assert window.open_file(folder / "W106.yml")
    editor = window.show_block_diagram()
    assert editor is not None
    QApplication.processEvents()
    return editor, folder


def _library(editor: BlockEditor, block: str, library: str) -> None:
    def edit(d: Diagram) -> Diagram:
        blocks = tuple(replace(b, library=library) if b.name == block else b for b in d.blocks)
        return replace(d, blocks=blocks)

    editor.apply(edit, "Library device")


def test_the_pins_follow_the_library_device_of_a_block(
    flatsat: tuple[BlockEditor, Path],
) -> None:
    """R-CHKI-05: free pins and Pins of CAMERA are the ones of a fresh read after the Library
    device of CAMERA changed to SCOE, and again after the undo."""
    editor, folder = flatsat
    old_free = editor.free_pins_of("CAMERA")
    old_pins, _ = editor.device_pins_of("CAMERA")
    assert old_free == free_pins_of(read_free_pins(folder), "CAMERA")
    _library(editor, "CAMERA", "SCOE")  # the wrong unit variant corrected (saved at once)
    new_free = editor.free_pins_of("CAMERA")
    assert new_free == free_pins_of(read_free_pins(folder), "CAMERA")
    assert new_free != old_free
    assert editor.device_pins_of("CAMERA")[0] == read_project_pins(folder).of("CAMERA")
    editor.undo_stack.undo()
    assert editor.free_pins_of("CAMERA") == old_free
    assert editor.device_pins_of("CAMERA")[0] == old_pins


def test_the_side_panel_follows_a_renamed_block(flatsat: tuple[BlockEditor, Path]) -> None:
    """R-CHKI-05: with another block selected, TRX is renamed TRXR: the side panel fills again
    inside the rename, before the diagram file is written, and the free pins come from the
    diagram in the window (the file still named TRX: "no library device TRXR")."""
    from hds.gui.block_properties import free_pins_text

    editor, folder = flatsat
    editor.canvas.select(["block:JTAG-PROBE"])
    QApplication.processEvents()
    editor.ask_carry = lambda *_a, **_k: True  # type: ignore[method-assign]
    editor.rename("TRX", "TRXR")
    QApplication.processEvents()
    fresh = free_pins_of(read_free_pins(folder), "TRXR")
    assert fresh and all(f.known for f in fresh)
    assert editor.free_pins_of("TRXR") == fresh
    editor.canvas.select(["block:TRXR"])
    QApplication.processEvents()
    assert editor.properties.block_free.text() == "\n".join(free_pins_text(f) for f in fresh)
