# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""File > Open example… with the flatsat project (src/hds/examples/flatsat): the whole project is
copied, with its library and kind folder, and its block diagram opens with every link done."""

from __future__ import annotations

from pathlib import Path

from hds.block_outputs import DONE
from hds.blocks import FILE_NAME
from hds.gui.block_editor_base import ALL
from hds.gui.main_window import MainWindow


def test_open_example_copies_the_flatsat_and_shows_every_link_done(
    window: MainWindow, tmp_path: Path
) -> None:
    dialog = window.show_examples()
    rows = [dialog.list.item(n).text() for n in range(dialog.list.count())]
    row = next(n for n, text in enumerate(rows) if text.startswith("flatsat/: "))
    dialog.list.setCurrentRow(row)
    target = tmp_path / "flatsat"
    dialog.folder.edit.setText(str(target))
    assert dialog.copy() == target / FILE_NAME
    assert len(list(target.glob("W*.yml"))) == 14
    assert (target / "library" / "PCDU.yml").is_file()
    assert (target / "config" / "kinds" / "Bench" / "plan.json").is_file()
    assert window.config_dir == target / "config"
    assert window.tabs.currentWidget() is window.system
    assert window.system.folder == target.resolve()
    editor = window.system.editor
    assert editor is not None and editor.isVisible() and editor.model() == ALL
    status = editor.status
    assert status is not None
    assert {k: v.state for k, v in status.items()} == {f"IF-{n}": DONE for n in range(1, 17)}
