# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Visual audit 3, batch X1: on the System tab a second Paste never lands on the first one
(VIS3-01), the Paste after Cut puts the items back at their old places (VIS3-22), and the status
line says "1 item" (VIS3-16).

All values are EXAMPLE data (the flatsat example), not a real design."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from hds.block_edit.base import _overlap
from hds.example_copy import EXAMPLES
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.main_window import MainWindow


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    root = tmp_path / "flatsat"
    shutil.copytree(EXAMPLES / "flatsat", root)
    return root


def _editor(window: MainWindow, folder: Path) -> BlockEditor:
    assert window.open_project(folder)
    editor = window.system.editor
    assert editor is not None
    return editor


def test_copy_paste_paste_gives_blocks_on_no_other_block(window: MainWindow, flatsat: Path) -> None:
    editor = _editor(window, flatsat)
    editor.canvas.select(["block:BOB"])
    assert editor.copy() == 1
    assert editor.paste() == ["BOB 2"]
    assert editor.last_message == "Pasted 1 item."
    assert editor.paste() == ["BOB 3"]
    d = editor.diagram
    new = [d.block(n).box for n in ("BOB 2", "BOB 3")]  # type: ignore[union-attr]
    others = [b.box for b in d.blocks if b.box is not None and b.name not in ("BOB 2", "BOB 3")]
    for box in new:
        assert box is not None
        assert not any(_overlap(box, o) for o in others)
    assert not _overlap(new[0], new[1])  # type: ignore[arg-type]


def test_cut_paste_paste_of_a_frame_moves_back_then_copies_beside(
    window: MainWindow, flatsat: Path
) -> None:
    editor = _editor(window, flatsat)
    editor.ask_delete_built = lambda *_a, **_k: True  # type: ignore[method-assign]
    before = editor.diagram
    frame = "EGSE bench"
    inside = before.inside(frame)
    editor.canvas.select([f"subsystem:{frame}"])
    assert editor.cut() == 1 + len(inside)
    editor.paste()
    d = editor.diagram
    # the move puts every block back at its old place (VIS3-22); the frame grows round them as
    # after any edit (fit_frames)
    for name in inside:
        was, now = before.block(name), d.block(name)
        if was is not None:
            assert now is not None and now.box == was.box
    editor.paste()
    copy = editor.diagram.subsystem(f"{frame} 2")
    assert copy is not None and copy.box is not None
    held = d.subsystem(frame)
    assert held is not None and held.box is not None
    assert not _overlap(copy.box, held.box)  # VIS3-01: not on the moved frame
    assert editor.last_message == S.BLK_PASTED.format(n=1 + len(inside), s="s")
