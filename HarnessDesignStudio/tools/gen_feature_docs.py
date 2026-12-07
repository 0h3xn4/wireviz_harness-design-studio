# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Write the table *Every feature and its example* of docs/user-manual/examples.md from the registry
of features (`core/features.py`; 5.2.0 part G, REQ-REACH-01), with the columns *In the app* and *On
the command line*. The menu path of an action is read from the menus of the real main window
(offscreen), so the page names each entry by the words the app shows. A test fails if the committed
table is stale (`tests/test_feature_reach.py`). Usage: python -m tools.gen_feature_docs"""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path
from typing import Any

from harness_design_studio.core.features import FEATURES, Feature

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "docs" / "user-manual" / "examples.md"
START = "<!-- feature-table:start (python -m tools.gen_feature_docs) -->"
END = "<!-- feature-table:end -->"
NO_EXAMPLE = "none ([what no example shows](#what-no-example-shows))"


def menu_paths(win: Any) -> dict[str, str]:
    """The object name of every action of the window's menus -> its path (`Design > Generate
    harnesses`), whatever the role hides: the walk does not look at visibility."""
    paths: dict[str, str] = {}

    def clean(text: str) -> str:
        return text.replace("&&", "\x00").replace("&", "").replace("\x00", "&")

    def walk(menu: Any, path: list[str]) -> None:
        for act in menu.actions():
            sub = act.menu()
            if sub is not None:
                walk(sub, [*path, clean(sub.title())])
            elif act.objectName():
                paths.setdefault(act.objectName(), " > ".join([*path, clean(act.text())]))

    for top in win.menuBar().actions():
        walk(top.menu(), [clean(top.menu().title())])
    return paths


def window_menu_paths() -> dict[str, str]:
    """Make a main window offscreen (no project, a scratch settings file) and read its menus."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication

    from harness_design_studio.gui.main_window import MainWindow
    from harness_design_studio.gui.theme import ThemeManager

    MainWindow.start_with_sample = True  # the feature list reads the sample
    MainWindow.workbench_default = False  # (and the full window of 5.3.0)

    _ = QApplication.instance() or QApplication([])  # the reference keeps the application alive
    with tempfile.TemporaryDirectory() as tmp:
        settings = QSettings(str(Path(tmp) / "ui.ini"), QSettings.Format.IniFormat)
        win = MainWindow(settings, ThemeManager(), first_run=False)
        try:
            return menu_paths(win)
        finally:
            win.close()
            win.deleteLater()


def page_title(page: str) -> str:
    """The words of a link to a page: the title of a manual page, or the file name of a page
    outside the manual."""
    if page.startswith("../"):
        return f"`{page.rsplit('/', 1)[-1]}`"
    first = (TARGET.parent / page).read_text(encoding="utf-8").splitlines()[0]
    return first.removeprefix("# ").strip()


def in_the_app(f: Feature, paths: dict[str, str]) -> str:
    parts: list[str] = []
    menus = [f"*{paths[e]}*" for e in f.editor if e.startswith("act-") and e in paths]
    if menus:
        parts.append(", ".join(menus) + ".")
    if f.app:
        parts.append(f.app)
    if f.no_editor:
        parts.append(f.no_editor)
    return " ".join(parts)


def on_the_command_line(f: Feature) -> str:
    parts: list[str] = []
    if f.commands:
        parts.append(", ".join(f"`{c}`" for c in f.commands) + ".")
    if f.no_command:
        parts.append(f.no_command)
    return " ".join(parts)


def row(f: Feature, paths: dict[str, str]) -> str:
    pages = ", ".join(f"[{page_title(p)}]({p})" for p in f.pages)
    cells = (f.title, f.example or NO_EXAMPLE, pages, in_the_app(f, paths), on_the_command_line(f))
    for cell in cells:
        if "|" in cell or "\n" in cell:
            raise ValueError(f"{f.id}: a cell holds '|' or a line break: {cell!r}")
    return "| " + " | ".join(cells) + " |"


def render_table(paths: dict[str, str]) -> str:
    lines = [
        START,
        "",
        "| Feature | Example | Page | In the app | On the command line |",
        "| --- | --- | --- | --- | --- |",
        *(row(f, paths) for f in FEATURES),
        "",
        END,
    ]
    return "\n".join(lines)


def render_page(current: str, paths: dict[str, str]) -> str:
    head, found, rest = current.partition(START)
    if not found:
        raise ValueError(f"{TARGET.name} has no line {START}")
    _, found, tail = rest.partition(END)
    if not found:
        raise ValueError(f"{TARGET.name} has no line {END}")
    return head + render_table(paths) + tail


def table_rows(text: str) -> list[list[str]]:
    """The cells of the rows of the generated table (for the tests)."""
    block = text.partition(START)[2].partition(END)[0]
    return [
        [c.strip() for c in ln.strip().strip("|").split(" | ")]
        for ln in block.splitlines()
        if ln.startswith("| ") and not re.match(r"\| (Feature|---) ", ln)
    ]


def main() -> None:
    TARGET.write_text(
        render_page(TARGET.read_text(encoding="utf-8"), window_menu_paths()), encoding="utf-8"
    )
    print(f"wrote {TARGET}")


if __name__ == "__main__":
    main()
