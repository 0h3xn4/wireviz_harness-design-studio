# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The keys that the how-to pages give are the keys of the Workbench (roadmap R114, R-DOC-45):
each `**Menu > Command** (Key)` or `**Command** (Key)` of Getting started, Quick start and the
README whose command is an action of the main window names a key that the action has, so a
changed shortcut cannot leave a wrong key in the manual. The commands of the Diagram menu (the
System tab, with keys of its own) and the keys that Qt takes from the system (Close: Ctrl+W on
the Ubuntu desktop and on Windows, Ctrl+F4 without a desktop) are left out."""

from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtGui import QKeySequence

from hds.gui.main_window import MainWindow

ROOT = Path(__file__).resolve().parents[2]
PAGES = [
    ROOT / "README.md",
    ROOT / "docs" / "QUICK_START.md",
    ROOT / "docs" / "GETTING_STARTED.md",
]
#: `**View > Arrange blocks** (Ctrl+Shift+A)`, `**Go to…** (`Ctrl+P`, …)`: the menu, the command,
#: the key
NAMED_KEY = re.compile(
    r"\*\*(?:([^*>]+) > )?([^*>]+)\*\* \(`?((?:Ctrl|Shift|Alt|F\d)[A-Za-z0-9+]*)`?[,;)]"
)
#: the actions whose key is a standard key of the system
SYSTEM_KEYS = {"close"}


def _plain(text: str) -> str:
    return text.replace("&", "").strip()


def test_each_key_of_the_pages_is_the_key_of_its_command(window: MainWindow) -> None:
    keys: dict[str, list[QKeySequence]] = {}
    for name, act in window.actions_.items():
        if act.shortcuts() and name not in SYSTEM_KEYS:
            keys.setdefault(_plain(act.text()), []).extend(act.shortcuts())
    checked, wrong = 0, []
    for page in PAGES:
        for menu, name, key in NAMED_KEY.findall(page.read_text(encoding="utf-8")):
            if menu == "Diagram" or _plain(name) not in keys:
                continue  # not a command of the main window (a button of a window, a tab)
            checked += 1
            if QKeySequence(key) not in keys[_plain(name)]:
                wrong.append((page.name, name, key))
    assert wrong == []
    assert checked >= 8  # the pattern still finds the keys of the pages
