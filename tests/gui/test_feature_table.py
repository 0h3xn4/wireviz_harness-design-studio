# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The feature table of docs/EXAMPLES.md names each menu entry of the Workbench (each action of
`MainWindow.actions_`, also those of a submenu such as File > Import), with its command or the
reason that it has none, and names only menu entries that exist."""

from __future__ import annotations

import re
from pathlib import Path

from hds.gui.main_window import MainWindow

PAGE = Path(__file__).resolve().parents[2] / "docs" / "EXAMPLES.md"
HEADING = "## Every Workbench entry and its command"
COMMANDS = "## Every command and its Workbench entry"


def _menu_paths(window: MainWindow) -> dict[str, str]:
    """`Menu > Entry` of each menu action, to the key of the action in `actions_`."""
    keys = {id(act): key for key, act in window.actions_.items()}
    out: dict[str, str] = {}
    for top in window.menuBar().actions():
        menu = top.menu()
        assert menu is not None
        for act in menu.actions():
            if act.isSeparator():
                continue
            path = f"{top.text().replace('&', '')} > {act.text()}"
            out[path] = keys[id(act)]
            sub = act.menu()
            # a submenu of actions (File > Import), not one of files (File > Open recent)
            if sub is not None and all(id(a) in keys for a in sub.actions()):
                for inner in sub.actions():
                    out[f"{path} > {inner.text()}"] = keys[id(inner)]
    return out


def _section(heading: str) -> str:
    return PAGE.read_text(encoding="utf-8").split(f"\n{heading}\n", 1)[1].split("\n## ", 1)[0]


def test_the_table_lists_every_menu_entry(window: MainWindow) -> None:
    entries = re.findall(r"^\| \*\*([^*]+)\*\* \|", _section(HEADING), re.MULTILINE)
    paths = _menu_paths(window)
    assert entries == list(paths)
    assert set(paths.values()) == set(window.actions_), "an action is in no menu"


def test_the_command_table_names_real_menu_entries(window: MainWindow) -> None:
    paths = set(_menu_paths(window))
    named = re.findall(r"\*\*([A-Z][a-z]+ > [^*]+)\*\*", _section(COMMANDS))
    assert named
    for path in named:
        assert path in paths, f"{path} is not a menu entry of the Workbench"
