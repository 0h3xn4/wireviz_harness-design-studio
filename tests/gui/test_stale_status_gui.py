# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The status of the System tab follows a harness file changed outside HDS, also when a side
reader (the free pins of the side panel, Go to…, a Pins window) read the harnesses first (CHKI-01,
roadmap R230): such a reader took the new files without comparing them with the diagram, and the
next refresh saw nothing new, so the tab kept the old status with nothing to show that it was
old. All values are EXAMPLE data."""

from __future__ import annotations

import os
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtWidgets import QApplication

from hds.block_verify import verify
from hds.connection_list import load_views
from hds.gui.block_editor import BlockEditor
from hds.gui.main_window import MainWindow

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def flatsat(window: MainWindow, tmp_path: Path) -> tuple[BlockEditor, Path]:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    # another harness than W106 is open: a change of the open file's sidecar asks to reload it
    assert window.open_file(folder / "W101.yml")
    editor = window.show_block_diagram()
    assert editor is not None and editor is window.system.editor
    QApplication.processEvents()
    return editor, folder


def _mate_elsewhere(folder: Path) -> None:
    """Another program changes the sidecar of W106: its first connector mates the SCOE now."""
    meta = folder / "W106.meta.yaml"
    text = meta.read_text("utf-8")
    assert "mates_device: ADCS\n" in text
    meta.write_text(text.replace("mates_device: ADCS\n", "mates_device: SCOE\n", 1), "utf-8")
    st = meta.stat()
    os.utime(meta, ns=(st.st_atime_ns, st.st_mtime_ns + 2_000_000_000))  # a later time for sure


def _fresh(editor: BlockEditor, folder: Path) -> tuple[int, int]:
    """(done, problems) of the planned links as a fresh read of the folder gives them."""
    result = verify(editor.diagram, load_views(folder))
    states = [s.state for p in result.planned for s in p.shown(None)]
    return states.count("done"), sum(p.problem_count(None) for p in result.planned)


def _shown(editor: BlockEditor) -> tuple[int, int]:
    v = editor.verification
    assert v is not None
    states = [s.state for p in v.planned for s in p.shown(None)]
    return states.count("done"), sum(p.problem_count(None) for p in v.planned)


def _side_panel(editor: BlockEditor) -> None:
    editor.free_pins_of(editor.diagram.blocks[0].name)


def _go_to(editor: BlockEditor) -> None:
    editor.tied_link_ids()


def _pins_window(editor: BlockEditor) -> None:
    editor.project_pins()


def _pins_window_timer(editor: BlockEditor) -> None:
    """An open Pins window looks again on its timer (no click at all)."""
    block = next(b for b in editor.diagram.blocks if b.library)
    window = editor.show_device_pins(block.name)
    assert window is not None
    window.watch.timeout.emit()
    window.close()


@pytest.mark.parametrize("reader", [_side_panel, _go_to, _pins_window, _pins_window_timer])
def test_the_status_follows_a_sidecar_changed_outside_after_a_side_reader(
    flatsat: tuple[BlockEditor, Path], window: MainWindow, reader: Callable[[BlockEditor], Any]
) -> None:
    """R-CHKI-01: after a change outside HDS a side reader reads the harnesses; when the window
    comes back to the front the status is the one of a fresh read, not the old one."""
    editor, folder = flatsat
    before = editor.state_text("IF-9")
    assert "W106" in before and _shown(editor) == _fresh(editor, folder)
    _mate_elsewhere(folder)
    reader(editor)  # a click on a block, Go to…, an open Pins window
    assert not window.check_disk()  # the window came back to the front (`changeEvent`)
    window.system.refresh()
    QApplication.processEvents()
    assert _shown(editor) == _fresh(editor, folder)
    assert editor.state_text("IF-9") != before
    assert not editor.harnesses_on_disk_changed()  # shown: nothing left to read
