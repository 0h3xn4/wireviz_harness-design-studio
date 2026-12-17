# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Each entry of the menus of the Workbench and of the System tab has a row in
docs/example_coverage.csv: the example that shows what it makes, or `-` for an entry that makes
no element (Undo, Zoom, ...). A new entry without a row fails here (tests/test_example_coverage.py
checks the files and the commands)."""

from __future__ import annotations

import csv
from pathlib import Path

from hds.gui import strings as S
from hds.gui.main_window import MainWindow

LIST = Path(__file__).resolve().parents[2] / "docs" / "example_coverage.csv"


def listed(kind: str) -> set[str]:
    rows = csv.DictReader(LIST.read_text(encoding="utf-8").splitlines())
    return {r["element"].split(":", 1)[1] for r in rows if r["element"].startswith(kind + ":")}


def test_each_menu_entry_has_a_row(window: MainWindow) -> None:
    assert set(window.actions_) == listed("menu")


def test_each_entry_of_the_system_tab_has_a_row() -> None:
    assert set(S.BLK_ACTIONS) == listed("system")
