# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Human factors audit 7, HF7-03 in the Workbench: Design > Parts of the project… lists a wire by
its manufacturer part number (the WireViz `mpn`). Replacing it there also takes away the own part
number (WireViz `pn`) and the sidecar part IDs that named the old part through `parts.json`, and
the list of changes names those lines before anything is written. The flatsat parts are EXAMPLE
data."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from hds.gui.main_window import MainWindow
from hds.gui.project_parts_dialog import ProjectPartsDialog

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    out = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, out)
    return out


def test_replace_by_the_mpn_names_and_takes_away_the_old_part_id(
    window: MainWindow, flatsat: Path
) -> None:
    """Fails before the fix: the list named only mpn and manufacturer, pn and part_id stayed."""
    window.open_file(flatsat / "W201.yml")
    window.actions_["project_parts"].trigger()
    QApplication.processEvents()
    dialog = window.dialogs["project_parts"]
    assert isinstance(dialog, ProjectPartsDialog)
    assert dialog.select_part("EX-W075")
    dialog.new.setEditText("EX-W075-NEW")
    dialog.manufacturer.setText("ACME-INV")
    asked: list[str] = []
    dialog.ask = lambda text: asked.append(text) or True  # type: ignore[method-assign]
    assert dialog.replace()
    assert len(asked) == 1
    assert "cable W1: pn FS-W075, FS-W075, FS-W075 -> (removed)" in asked[0]
    assert "wire W1:1: sidecar part_id FS-W075 -> (removed)" in asked[0]
    assert "wire W2:2: sidecar part_id FS-W075 -> (removed)" in asked[0]
    doc = window.store.doc
    assert "pn" not in doc.cables["W1"] and "pn" not in doc.cables["W2"]
    assert doc.cables["W1"]["mpn"] == ["EX-W075-NEW"] * 3
    assert {doc.meta.wire("W1", w).part_id for w in ("1", "2", "3")} == {None}
    assert {doc.meta.wire("W2", w).part_id for w in ("1", "2")} == {None}
