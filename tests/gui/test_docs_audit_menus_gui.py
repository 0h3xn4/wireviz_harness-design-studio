# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The menu entries that the how-to pages name are the entries of the Workbench (the docs audit
of the manuals against the app, R150: DOCS-07, DOCS-16, DOCS-35). Each `**Menu > Entry**` (and
`**Menu > Submenu > Entry**`) of Getting started, Quick start and the README is in that menu of
a live main window with the flatsat example open (so that the Diagram menu is filled), with the
text the menu shows. An entry named as "also in the **Menu** menu" is in that menu. The menus of
other programs that the pages name (KiCad, the settings of the system) are left out."""

from __future__ import annotations

import re
import shutil
from pathlib import Path

from PySide6.QtWidgets import QApplication, QMenu

from hds.gui.main_window import MainWindow

ROOT = Path(__file__).resolve().parents[2]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"
PAGES = [
    ROOT / "README.md",
    ROOT / "docs" / "QUICK_START.md",
    ROOT / "docs" / "GETTING_STARTED.md",
]
#: `**Design > Types of the project…**`, `**Diagram > Fold > Fold**`
MENU_PATH = re.compile(r"\*\*((?:[^*>\n]+ > )+[^*>\n]+)\*\*")
#: `select **Split wire at a splice** (also in the **Insert** menu)`
ALSO_IN = re.compile(r"\*\*([^*\n]+)\*\* \(also in the \*\*(\w+)\*\* menu\)")
#: menus of other programs that the pages name: KiCad's netlist export
OTHER_PROGRAMS = {("File", "Export", "Netlist")}


def _plain(text: str) -> str:
    return text.replace("&", "").split("\t")[0].strip()


def _walk(menu: QMenu, path: tuple[str, ...], out: set[tuple[str, ...]]) -> None:
    menu.aboutToShow.emit()  # the menus that are filled when they open (Diagram, Highlight)
    for action in menu.actions():
        if action.isSeparator():
            continue
        entry = (*path, _plain(action.text()))
        out.add(entry)
        sub = action.menu()
        if isinstance(sub, QMenu):
            _walk(sub, entry, out)


def _entries(window: MainWindow) -> set[tuple[str, ...]]:
    out: set[tuple[str, ...]] = set()
    for action in window.menuBar().actions():
        menu = action.menu()
        if isinstance(menu, QMenu):
            _walk(menu, (_plain(action.text()),), out)
    return out


def test_each_menu_entry_of_the_pages_is_in_its_menu(window: MainWindow, tmp_path: Path) -> None:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    assert window.open_project(folder)
    QApplication.processEvents()
    entries = _entries(window)
    menus = {e[0] for e in entries}
    checked, wrong = 0, []
    for page in PAGES:
        text = page.read_text(encoding="utf-8")
        for found in MENU_PATH.findall(text):
            path = tuple(part.strip() for part in found.split(" > "))
            if path[0] not in menus or path in OTHER_PROGRAMS:
                continue  # a field of the Inspector, the settings of the system
            checked += 1
            if path not in entries:
                wrong.append((page.name, " > ".join(path)))
        for entry, menu in ALSO_IN.findall(text):
            checked += 1
            if (menu, entry) not in entries:
                wrong.append((page.name, f"{entry} (also in {menu})"))
    assert wrong == []
    assert checked >= 80  # the patterns still find the entries of the pages


def test_the_group_and_zoom_entries_are_in_the_menu_the_guide_names(
    window: MainWindow,
) -> None:
    entries = _entries(window)
    guide = (ROOT / "docs" / "GETTING_STARTED.md").read_text(encoding="utf-8")
    group = re.search(r"The same entries are in the \*\*(\w+)\*\* menu", guide)
    assert group
    for entry in ("Group into one cable", "Group into a bundle", "Ungroup cable"):
        assert (group.group(1), entry) in entries, entry
    zoom = re.search(r"the zoom entries of the \*\*(\w+)\*\* menu", guide)
    assert zoom and (zoom.group(1), "Zoom in") in entries
