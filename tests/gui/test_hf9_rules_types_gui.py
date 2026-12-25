# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Human factors audit 9, batch P2, in the Workbench: the question of Replace… in Parts of the
project… says when the typed part number is in no record of the parts list (HF9-04, D2), and
the change list of the Types window names what an untick of *Takes a box connector alone* does
and which entry of the file changes (HF9-03, D1; HF9-18). EXAMPLE data (the flatsat example,
invented part numbers)."""

from __future__ import annotations

import shutil
from dataclasses import replace
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from hds.gui import strings as S
from hds.gui.main_window import MainWindow
from hds.gui.project_parts_dialog import ProjectPartsDialog
from hds.gui.types_dialog import TypesDialog
from hds.vocabulary import Named, item

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    out = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, out)
    return out


def _parts(window: MainWindow, path: Path) -> ProjectPartsDialog:
    window.open_file(path)
    window.actions_["project_parts"].trigger()
    QApplication.processEvents()
    dialog = window.dialogs["project_parts"]
    assert isinstance(dialog, ProjectPartsDialog)
    return dialog


def test_replace_by_a_number_in_no_record_says_so(window: MainWindow, folder: Path) -> None:
    dialog = _parts(window, folder / "W101.yml")
    asked: list[str] = []
    dialog.ask = lambda text: asked.append(text) or False  # type: ignore[method-assign]
    assert dialog.select_part("EX-DS09S-BS")
    dialog.new.setEditText("INV-DS09S-X")
    dialog.manufacturer.setText("INVENT-CO")
    assert not dialog.replace()
    [text] = asked
    note = S.PPARTS_UNLISTED.format(new="INV-DS09S-X", harnesses="W101, W102, W103")
    assert note in text


def test_replace_by_a_part_id_has_no_such_line(window: MainWindow, folder: Path) -> None:
    dialog = _parts(window, folder / "W101.yml")
    asked: list[str] = []
    dialog.ask = lambda text: asked.append(text) or False  # type: ignore[method-assign]
    assert dialog.select_part("EX-DS09S-BS")
    dialog.new.setEditText("FS-DS15-F")
    dialog.replace()
    assert asked and "part-unapproved" not in asked[0]


def test_the_untick_in_the_types_window_names_its_effect(folder: Path, qtbot: object) -> None:
    dialog = TypesDialog(folder, folder / "config")
    qtbot.addWidget(dialog)  # type: ignore[attr-defined]
    confirmed: list[list[str]] = []
    dialog.confirm = lambda lines: confirmed.append(lines) or True  # type: ignore[method-assign]
    dialog.section.setCurrentIndex(dialog.section.findData("harness_kinds"))
    dialog.select("Flatsat")
    old = item(dialog.types, "harness_kinds", "Flatsat")
    assert isinstance(old, Named)
    dialog.ask_entry = lambda _e: replace(old, alone_on_box=False)  # type: ignore[method-assign]
    assert dialog.edit()
    [lines] = confirmed
    assert "config/types.json: harness_kinds.Flatsat.alone_on_box: (not set) -> false" in lines
    assert any(
        line.startswith("Flatsat: two Flatsat harnesses on one box connector no longer give")
        for line in lines
    ), lines
