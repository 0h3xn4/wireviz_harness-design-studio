# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The free pins of a block on the System tab (roadmap R154): the side panel of a block has a row
*Free pins* with one line per connector of its library device, `J1 · 7 of 9 pins free: 2, 4 to
9`, counted over all harnesses of the folder. It follows a changed harness, says `pins not known`
where the library gives no pins, and is hidden for a block without a library device. All values
are EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def fs(tmp_path: Path) -> Path:
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder)
    return folder


def _open(folder: Path, qtbot: object) -> BlockEditor:
    editor = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(editor)  # type: ignore[attr-defined]
    editor.load()
    editor.resize(1400, 900)
    editor.show()
    QApplication.processEvents()
    return editor


def _select(editor: BlockEditor, key: str) -> None:
    editor.canvas.select([])
    QApplication.processEvents()
    editor.canvas.select([key])
    QApplication.processEvents()


def test_the_side_panel_of_a_block_lists_the_free_pins_of_each_connector(
    fs: Path, qtbot: object
) -> None:
    editor = _open(fs, qtbot)
    p = editor.properties
    _select(editor, "block:OBC")
    assert p.block_form.isRowVisible(p.block_free)
    assert p.block_free.toolTip() == S.BLK_FREE_PINS_TIP
    lines = p.block_free.text().replace("\u00a0", " ").splitlines()  # no-break runs (CHK-C09)
    assert lines == [
        "DBG · 8 of 15 pins free: 7, 9 to 15",
        "J1 · 7 of 9 pins free: 2, 4 to 9",
        "J2 · 6 of 9 pins free: 1, 4 to 6, 8 to 9",
        "J3 · 4 of 9 pins free: 6 to 9",
        "J4 · 0 of 9 pins free",
        "J5 · 8 of 15 pins free: 5, 9 to 15",
    ]


def test_the_free_pins_follow_a_changed_harness(fs: Path, qtbot: object) -> None:
    editor = _open(fs, qtbot)
    p = editor.properties
    _select(editor, "block:OBC")
    assert "J4 · 0 of 9 pins free" in p.block_free.text().splitlines()
    for name in ("W107.yml", "W107.meta.yaml"):  # the SpaceWire harness goes
        (fs / name).unlink()
    _select(editor, "block:OBC")
    assert "J4 · 9 of 9 pins free: 1 to 9 (no harness reaches it yet)" in (
        p.block_free.text().replace("\u00a0", " ").splitlines()
    )


def test_a_connector_without_a_known_pin_list_says_so(fs: Path, qtbot: object) -> None:
    for name in ("SAS.yml", "SAS.meta.yaml"):
        (fs / "library" / name).unlink()
    editor = _open(fs, qtbot)
    p = editor.properties
    _select(editor, "block:SAS")
    assert p.block_free.text() == "OUT · pins not known"  # nothing is guessed (rule 5)


def test_a_block_without_a_library_device_has_no_row(fs: Path, qtbot: object) -> None:
    editor = _open(fs, qtbot)
    p = editor.properties
    name = editor.add_block("gse", (300, 900))
    assert name is not None
    _select(editor, f"block:{name}")
    assert p.pages.currentWidget() is p.block_page
    assert not p.block_form.isRowVisible(p.block_free)
