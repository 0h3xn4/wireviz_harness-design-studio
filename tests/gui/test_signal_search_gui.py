# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Find a signal in the whole project (R169) and Export… of Pins of OBC… (R171) in the
Workbench: Edit > Go to… lists one row per wire that carries a signal once a word is typed, and
Enter opens its harness with the wire selected; Export… writes the rows shown with a title line
that names the filter. All values are EXAMPLE data."""

from __future__ import annotations

import csv
import io
import shutil
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtWidgets import QApplication, QFileDialog

from hds.device_pins import EXPORT_COLUMNS
from hds.gui import device_pins_window
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.gui.go_to import SIGNAL, go_to_matches
from hds.gui.main_window import MainWindow

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def fs(tmp_path: Path) -> Path:
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder)
    return folder


def _files(folder: Path) -> dict[str, bytes]:
    return {
        p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()
    }


def _open(folder: Path, qtbot: Any) -> BlockEditor:
    editor = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(editor)
    editor.load()
    editor.resize(1400, 900)
    editor.show()
    QApplication.processEvents()
    return editor


def _said(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    said: list[str] = []
    monkeypatch.setattr(device_pins_window, "announce", lambda _w, text: said.append(text))
    return said


# ---- R169: signal rows in Go to… --------------------------------------------------------------
def test_go_to_lists_every_wire_of_a_signal_once_a_word_is_typed(
    window: MainWindow, fs: Path
) -> None:
    """Human factors (R169): a supply named in each harness on its own is found in every
    harness from one box; the rows name the harness, its kind and both ends."""
    assert window.open_file(fs / "W104.yml")
    folder, targets = window.go_to_index()
    assert folder == fs.resolve()
    assert not [t for t in go_to_matches(targets, "") if t.kind == SIGNAL]
    found = [t for t in go_to_matches(targets, "+28v") if t.kind == SIGNAL]
    assert [t.name for t in found] == ["+28V_ADCS", "+28V_CAM", "+28V_OBC", "+28V_RW1", "+28V_TRX"]
    obc = next(t for t in found if t.name == "+28V_OBC")
    assert obc.text == "Signal +28V_OBC · W101 (Flatsat) W1:1 · PCDU J2 1 → OBC J1 1"
    assert obc.where == "W101.yml" and obc.items == ("wire:W1:1",)
    first = go_to_matches(targets, "+28V_OBC")[0]
    assert first.kind == SIGNAL and first.name == "+28V_OBC"  # named as typed: first


def test_enter_on_a_signal_row_opens_its_harness_with_the_wire_selected(
    window: MainWindow, fs: Path
) -> None:
    before = _files(fs)
    assert window.open_file(fs / "W104.yml")
    folder, targets = window.go_to_index()
    row = next(t for t in targets if t.kind == SIGNAL and t.name == "+28V_OBC")
    assert window.go_to_target(folder, row)
    assert window.store.path == fs / "W101.yml"
    assert set(window.store.selection) == {"wire:W1:1"}
    assert _files(fs) == before


def test_the_go_to_texts_name_the_signals(window: MainWindow) -> None:
    assert "signals" in S.GO_TO_LIST
    assert "signal" in S.GO_TO_NONE and "without a signal name" in S.GO_TO_NONE


# ---- R171: Export… of Pins of OBC… ------------------------------------------------------------
def test_export_writes_the_rows_shown_with_the_filter_in_the_title_line(
    fs: Path, tmp_path: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Human factors (R171): a filtered list handed on as a pin-out says it is filtered: in the
    outcome line and the file name that Export… suggests; a CSV starts with its heading row
    (R175, CHKF-10), so its title is in the outcome line only."""
    said = _said(monkeypatch)
    editor = _open(fs, qtbot)
    win = editor.show_device_pins("OBC")
    assert win is not None and win.export_button.isEnabled()
    assert win.export_button.accessibleName() == "Export"
    assert win.export_button.toolTip() == f"<qt>{S.DEVPINS_EXPORT_TIP}</qt>"  # wraps (VIS8-13)
    assert win.export_button.accessibleDescription() == S.DEVPINS_EXPORT_TIP
    win.text.setText("J4")
    shown = len(win.rows_shown())
    out = win.export(tmp_path / "obc.csv")
    assert out == tmp_path / "obc.csv"
    lines = list(csv.reader(io.StringIO(out.read_text(encoding="utf-8"))))
    # J4 names a connector of OBC: that connector only (R175, CHKF-14)
    title = f"Pins of OBC (fs): {shown} of {len(win.rows)} rows, only the connector J4"
    assert lines[0] == list(EXPORT_COLUMNS) and len(lines) == 1 + shown
    assert all(r[0] == "J4" for r in lines[1:])
    assert said[-1] == S.DEVPINS_EXPORTED.format(name="obc.csv", title=win.export_title())
    assert win.export_title().startswith(title)
    assert win.note.text() == said[-1]


def test_export_starts_in_the_project_folder_and_adds_the_suffix(
    fs: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    _said(monkeypatch)
    editor = _open(fs, qtbot)
    win = editor.show_device_pins("OBC")
    assert win is not None
    asked: list[str] = []

    def fake(_parent: object, _title: str, start: str, _filter: str) -> tuple[str, str]:
        asked.append(start)
        return str(fs / "OBC-pinout"), "Tab-separated (*.tsv)"

    monkeypatch.setattr(QFileDialog, "getSaveFileName", fake)
    out = win.export()
    assert asked == [str(fs / "OBC-pins.ods")]
    assert out == fs / "OBC-pinout.tsv"
    assert out.read_text(encoding="utf-8").startswith("Connector\tPin\t")
    win.text.setText("J4")  # the filter goes into the name suggested (CHKF-10)
    asked.clear()
    win.export()
    assert asked == [str(fs / "OBC-J4-pins.ods")]


def test_export_does_not_replace_a_file_the_dialog_did_not_ask_about(
    fs: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    said = _said(monkeypatch)
    (fs / "OBC-pinout.ods").write_bytes(b"keep")
    editor = _open(fs, qtbot)
    win = editor.show_device_pins("OBC")
    assert win is not None
    monkeypatch.setattr(
        QFileDialog, "getSaveFileName", lambda *_a: (str(fs / "OBC-pinout"), "Spreadsheet (*.ods)")
    )
    assert win.export() is None
    assert (fs / "OBC-pinout.ods").read_bytes() == b"keep"
    assert said[-1] == S.DEVPINS_EXPORT_EXISTS.format(name="OBC-pinout.ods")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_a: ("", ""))
    assert win.export() is None and said[-1] == S.DEVPINS_EXPORT_CANCELLED


def test_export_is_off_while_no_row_is_shown_and_says_a_failed_write(
    fs: Path, tmp_path: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    said = _said(monkeypatch)
    editor = _open(fs, qtbot)
    win = editor.show_device_pins("OBC")
    assert win is not None
    win.text.setText("no such words")
    assert not win.export_button.isEnabled() and win.export(tmp_path / "x.csv") is None
    win.text.clear()
    assert win.export_button.isEnabled()
    assert win.export(tmp_path / "x.xlsx") is None
    assert said[-1].startswith("x.xlsx was not written: ")
