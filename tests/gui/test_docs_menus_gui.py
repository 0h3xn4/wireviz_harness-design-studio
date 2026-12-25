# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The menus that the pages describe are the menus of the Workbench (roadmap R152, R-DOC-64):
the sentence of the block diagram format that lists the Diagram menu names only entries that the
menu or one of its submenus has, and every entry of the menu itself and of its Fold, Port and
Link submenus (R164, R-DOC-75: Pins of device…), so that an entry moved to another menu (Undo,
Cut, Paste went to the Edit menu) cannot stay in the list and a new one cannot be missing.
Getting started says when the Diagram menu is there: only while the System tab holds a
project."""

from __future__ import annotations

import re
import shutil
from pathlib import Path

from PySide6.QtWidgets import QMenu

from hds.gui.main_window import MainWindow

ROOT = Path(__file__).resolve().parents[2]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"
BOLD = re.compile(r"\*\*([^*]+)\*\*")


def _plain(text: str) -> str:
    return text.replace("&", "").strip()


def _entries(menu: QMenu) -> tuple[set[str], set[str]]:
    """The entries of the menu itself and those of the whole tree (submenus and their entries)."""
    menu.aboutToShow.emit()  # the Diagram menu fills itself when it opens
    top: set[str] = set()
    tree: set[str] = set()
    for act in menu.actions():
        if act.isSeparator() or not act.isVisible():
            continue
        top.add(_plain(act.text()))
        tree.add(_plain(act.text()))
        if act.menu() is not None:
            tree |= _entries(act.menu())[1]
    return top, tree


def test_the_diagram_menu_sentence_lists_the_entries_of_the_menu(
    window: MainWindow, tmp_path: Path
) -> None:
    assert not window.diagram_menu.menuAction().isVisible()  # empty window: six menus
    project = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, project)
    assert window.show_block_diagram(project) is not None
    assert window.diagram_menu.menuAction().isVisible()
    top, tree = _entries(window.diagram_menu)
    text = (ROOT / "docs" / "BLOCKS_FORMAT.md").read_text(encoding="utf-8")
    start = "The **Diagram** menu of the Workbench holds"
    line = next(x for x in text.splitlines() if start in x)
    line = line[line.index(start) + len(start) :]  # the sentences before it name the Edit menu
    named = {_plain(n) for n in BOLD.findall(line)} - {"Diagram"}
    # the menu holds each block type as Add > <type> and the subsystem, link and Add entries
    assert named - tree == set(), "named in the page, not in the Diagram menu"
    # the sentence names each submenu by its title and each other entry of the menu itself
    assert top - named == set(), "in the Diagram menu, not named in the page"
    # and every entry of the Fold, Port and Link submenus (Align has its own table row)
    for act in window.diagram_menu.actions():
        if act.menu() is not None and _plain(act.text()) in {"Fold", "Port", "Link"}:
            entries = _entries(act.menu())[0]
            assert entries - named == set(), _plain(act.text())


def test_getting_started_says_when_the_diagram_menu_is_there() -> None:
    text = (ROOT / "docs" / "GETTING_STARTED.md").read_text(encoding="utf-8")
    assert "**Diagram** is there only while the System tab holds a project" in text
