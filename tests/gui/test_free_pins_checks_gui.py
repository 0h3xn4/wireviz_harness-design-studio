# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The fixes of the checks of free pins and Pins of a device (R161 batches G1 and G2): the window
Pins of OBC… follows a changed harness (CHK-02), the side panel names a spare wire apart from the
free pins (CHK-03) and a name that differs only in case (CHK-04), says why nothing is counted
while a harness cannot be read (CHK-05), names its button as it reads (CHK-C05) and never breaks
a run of pins over two lines (CHK-C09). All values are EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication

from hds.device_pins import SPARE_WIRE
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.block_properties import NBSP, unbroken
from hds.gui.device_pins_window import WATCH_MS

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def fs(tmp_path: Path) -> Path:
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder)
    return folder


def _open(folder: Path, qtbot: Any) -> BlockEditor:
    editor = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(editor)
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


def _edit(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def _lines(editor: BlockEditor) -> list[str]:
    return editor.properties.block_free.text().replace(NBSP, " ").splitlines()


def test_the_window_follows_a_harness_saved_while_it_is_open(fs: Path, qtbot: Any) -> None:
    """Human factors (CHK-02): the AIT engineer keeps Pins of OBC… open beside the harness, moves
    a wire and looks back. A far end that is no longer true must not stay on the screen."""
    editor = _open(fs, qtbot)
    win = editor.show_device_pins("OBC", ("J4", "3"))
    assert win is not None and win.watch.isActive() and win.watch.interval() == WATCH_MS
    assert not win.follow()  # nothing changed: the list, selection and scroll stay
    for name in ("W107.yml", "W107.meta.yaml"):
        (fs / name).unlink()
    assert win.follow()
    row = win.current_row()
    assert row is not None and (row.box_connector, row.pin, row.wired) == ("J4", "3", False)


def test_the_window_reads_again_when_it_comes_to_the_front(fs: Path, qtbot: Any) -> None:
    editor = _open(fs, qtbot)
    win = editor.show_device_pins("OBC", ("J4", "3"))
    assert win is not None
    for name in ("W107.yml", "W107.meta.yaml"):
        (fs / name).unlink()
    win.isActiveWindow = lambda: True  # type: ignore[method-assign]  # offscreen: no focus
    win.changeEvent(QEvent(QEvent.Type.ActivationChange))
    row = win.current_row()
    assert row is not None and (row.box_connector, row.pin, row.wired) == ("J4", "3", False)


def test_the_window_stops_looking_when_it_is_closed(fs: Path, qtbot: Any) -> None:
    editor = _open(fs, qtbot)
    win = editor.show_device_pins("OBC")
    assert win is not None and win.watch.isActive()
    win.close()
    QApplication.processEvents()
    assert not win.watch.isActive()
    assert not win.follow()


def test_a_spare_wire_is_named_apart_in_the_side_panel_and_the_window(fs: Path, qtbot: Any) -> None:
    """Human factors (CHK-03): a pin wired as a spare is not free; the panel says where its wire
    goes, so that a late signal is not put on a pin with a contact and a wire to CAMERA."""
    _edit(
        fs / "W107.meta.yaml",
        "    '7': {direction: in, level: LVDS, current_a: 0.004, role: signal,",
        "    '7': {direction: in, level: LVDS, current_a: 0.004, role: spare,",
    )
    editor = _open(fs, qtbot)
    _select(editor, "block:OBC")
    assert "J4 · 0 of 9 pins free, 1 spare wire (7 → CAMERA_J2:4 (CAMERA J2))" in _lines(editor)
    win = editor.show_device_pins("OBC", ("J4", "7"))
    assert win is not None
    row = win.current_row()
    assert row is not None and row.state == SPARE_WIRE


def test_a_name_that_differs_only_in_case_is_named_in_the_side_panel(fs: Path, qtbot: Any) -> None:
    """Human factors (CHK-04): `mates_device: obc` must not make OBC J4 read 9 of 9 free while
    W107 wires all nine pins."""
    _edit(fs / "W107.meta.yaml", "mates_device: OBC\n", "mates_device: obc\n")
    editor = _open(fs, qtbot)
    _select(editor, "block:OBC")
    line = "J4 · 0 of 9 pins free · not counted: W107.yml OBC_J4 names obc (did you mean OBC?)"
    assert line in _lines(editor)


def test_an_unreadable_harness_is_said_and_the_button_stays(fs: Path, qtbot: Any) -> None:
    """Human factors (CHK-05): a hidden row reads as "nothing to count"; the panel says which
    harness stops the count, and Pins of OBC… still opens to say the same."""
    (fs / "W107.yml").write_text("connectors: [\n", encoding="utf-8")
    editor = _open(fs, qtbot)
    p = editor.properties
    _select(editor, "block:OBC")
    assert p.block_form.isRowVisible(p.block_free)
    problem = editor.free_pins_problem()
    assert problem and "W107.yml" in problem
    assert p.block_free.text() == S.BLK_FREE_PINS_UNREADABLE.format(error=problem)
    assert p.block_form.isRowVisible(p.block_pins)


def test_an_unreadable_harness_keeps_a_block_without_ports_quiet(fs: Path, qtbot: Any) -> None:
    (fs / "W107.yml").write_text("connectors: [\n", encoding="utf-8")
    editor = _open(fs, qtbot)
    p = editor.properties
    name = editor.add_block("gse", (300, 900))
    assert name is not None
    _select(editor, f"block:{name}")
    assert not p.block_form.isRowVisible(p.block_free)


def test_the_button_is_named_as_it_reads(fs: Path, qtbot: Any) -> None:
    """CHK-C05 (WCAG 2.5.3): a voice user says "click Pins of OBC"; the name holds the words
    shown, without the ellipsis."""
    editor = _open(fs, qtbot)
    p = editor.properties
    _select(editor, "block:OBC")
    assert p.block_pins.text() == "Pins of OBC…"
    assert p.block_pins.accessibleName() == "Pins of OBC"
    assert p.block_pins.text().startswith(p.block_pins.accessibleName())


def test_a_run_of_pins_is_never_broken_over_two_lines(fs: Path, qtbot: Any) -> None:
    """CHK-C09: the wrapped side panel at 200 % keeps `8 to 9` on one line."""
    assert unbroken("1, 4 to 6, 8 to 9") == f"1, 4{NBSP}to{NBSP}6, 8{NBSP}to{NBSP}9"
    assert unbroken("") == ""
    editor = _open(fs, qtbot)
    _select(editor, "block:OBC")
    text = editor.properties.block_free.text()
    assert f"J2 · 6 of 9 pins free: 1, 4{NBSP}to{NBSP}6, 8{NBSP}to{NBSP}9" in text.splitlines()
    assert "J2 · 6 of 9 pins free" in text  # the count itself may wrap at its spaces
