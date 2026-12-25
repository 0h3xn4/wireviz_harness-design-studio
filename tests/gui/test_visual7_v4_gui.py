# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Visual audit 7, batch V4: the part note names the ratings in words and units (VIS7-08), the
Types window shows no empty Colour column and Fields in view (VIS7-09), and the change register
paste question names the columns in quotes (VIS7-14).

All values are EXAMPLE data (the flatsat example)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtWidgets import QApplication

from hds.gui import strings as S
from hds.gui.change_register_dialog import _heads
from hds.gui.dialogs import part_details, rating_text
from hds.gui.types_dialog import COLOUR_COLUMN, TypesDialog

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


def _pump(times: int = 10) -> None:
    for _ in range(times):
        QApplication.processEvents()


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


# ---- VIS7-08 ------------------------------------------------------------------------------------
def test_the_part_note_names_the_ratings_in_words_and_units() -> None:
    """VIS7-08: "Ratings: max_temp_c 200.0, rated_voltage_v 600.0, resistance_ohm_per_km
    26.0." read as codes."""
    parts = json.loads((FLATSAT / "config" / "parts.json").read_text(encoding="utf-8"))["parts"]
    note = part_details("FS-W075", parts["FS-W075"])
    assert "Ratings: max temp 200 °C, rated voltage 600 V, resistance 26 Ω/km." in note
    assert "_" not in note.split("Ratings:")[1]


def test_a_rating_of_the_team_and_a_tick_stay_readable() -> None:
    """VIS7-08: a key that the program does not know stays as the team wrote it; a tick reads
    yes or no; a number with decimals keeps them."""
    assert rating_text("bend_radius_mm", 12.5) == "bend_radius_mm 12.5"
    assert rating_text("shield_insulated", True) == "shield insulated yes"
    assert rating_text("conductive_finish", False) == "conductive finish no"
    assert rating_text("contact_current_a", 7.5) == "contact current 7.5 A"
    assert rating_text("mating_cycles", 500) == "mating cycles 500"
    assert rating_text("rated_voltage_v", "to fill in") == "rated voltage to fill in"


# ---- VIS7-09 ------------------------------------------------------------------------------------
def _kinds(dialog: TypesDialog) -> None:
    dialog.section.setCurrentIndex(dialog.section.findData("harness_kinds"))
    _pump()


def test_harness_kinds_show_no_empty_colour_column(flatsat: Path, qtbot: Any) -> None:
    """VIS7-09: the Colour column stood empty in every row of Harness kinds."""
    dialog = TypesDialog(flatsat, flatsat / "config")
    qtbot.addWidget(dialog)
    dialog.present()
    _pump()
    _kinds(dialog)
    t = dialog.table
    assert t.isColumnHidden(COLOUR_COLUMN)
    for c in range(t.columnCount()):
        if t.isColumnHidden(c) or c in (4, 5):  # Shipped and Hidden: yes or empty (no)
            continue
        texts = [t.item(r, c).text() for r in range(t.rowCount()) if t.item(r, c) is not None]
        assert any(texts), t.horizontalHeaderItem(c).text()
    dialog.section.setCurrentIndex(dialog.section.findData("block_types"))
    _pump()
    assert not t.isColumnHidden(COLOUR_COLUMN)  # block types have colours


def test_harness_kinds_show_the_fields_without_a_scroll_bar(flatsat: Path, qtbot: Any) -> None:
    """VIS7-09: Fields was cut at the right edge above a scroll bar; the window widens up to
    nine tenths of the screen for it."""
    dialog = TypesDialog(flatsat, flatsat / "config")
    qtbot.addWidget(dialog)
    dialog.present()
    _pump()
    _kinds(dialog)
    screen = dialog.screen()
    assert screen is not None
    most = int(screen.availableGeometry().width() * 0.9)
    bar = dialog.table.horizontalScrollBar()
    assert bar.maximum() == 0 or dialog.width() >= most


def test_the_column_head_says_what_the_tick_says() -> None:
    """VIS7-09: the head read "Alone on box", the tick "Takes a box connector alone"."""
    assert S.TYPES_ALONE_COLUMN.lower() in S.TYPES_ALONE.lower().replace("takes a ", "")


# ---- VIS7-14 ------------------------------------------------------------------------------------
def test_the_paste_question_names_the_columns_in_quotes() -> None:
    """VIS7-14: "The paste would replace the what changed of SV001 and SV002." """
    text = S.CHG_PASTE_OVER_TEXT.format(
        columns=_heads(["What changed"]), versions="SV001 and SV002"
    )
    assert text.startswith('The paste would replace the "What changed" text of SV001 and SV002.')
    assert _heads(["Date", "By", "What changed"]) == '"Date", "By" and "What changed"'
