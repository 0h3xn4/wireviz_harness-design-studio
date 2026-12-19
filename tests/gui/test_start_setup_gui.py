# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The setup lines of the start card (roadmap R75): for the folder of the selected recent file,
whether it has a config folder, a connector library and a block diagram, with one button for what
is missing; one line when it has all three; read only when a row is selected, never in the
background, and never so tall that a low window loses the start actions."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from PySide6.QtWidgets import QApplication

from hds.blocks import FILE_NAME as BLOCKS_FILE
from hds.gui import strings as S
from hds.gui.config_dialog import ConfigDialog
from hds.gui.main_window import MainWindow
from hds.gui.recent import MAX_RECENT, RecentFiles
from hds.gui.start_card import setup_of

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def _bench(folder: Path, name: str = "bench") -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copy(FIXTURES / "bench.yml", folder / f"{name}.yml")
    shutil.copy(FIXTURES / "bench.meta.yaml", folder / f"{name}.meta.yaml")
    return folder / f"{name}.yml"


def _complete(folder: Path) -> Path:
    """A project folder with a config folder, a library that is there and a block diagram."""
    harness = _bench(folder)
    (folder / "config").mkdir()
    (folder / "library").mkdir()
    (folder / "config" / "library.json").write_text(
        json.dumps({"folder": "../library"}), encoding="utf-8"
    )
    (folder / BLOCKS_FILE).write_text("blocks: []\n", encoding="utf-8")
    return harness


def _window(qtbot: object, height: int = 900) -> MainWindow:
    win = MainWindow()
    qtbot.addWidget(win)  # type: ignore[attr-defined]
    win.resize(1440, height)
    win.show()
    QApplication.processEvents()
    return win


def _shown(win: MainWindow) -> dict[str, tuple[str, bool]]:
    """The visible lines: key -> (text, whether its button shows)."""
    out = {}
    for key, (_sign, label, button) in win.start_card.setup_rows.items():
        if label.parentWidget().isVisibleTo(win.start_card):  # type: ignore[union-attr]
            out[key] = (label.text(), button is not None and button.isVisibleTo(win.start_card))
    return out


def test_setup_of_reads_the_three_things(tmp_path: Path) -> None:
    empty = tmp_path / "empty"
    empty.mkdir()
    assert setup_of(empty) == (False, "none", "", False, "")
    full = tmp_path / "full"
    _complete(full)
    state = setup_of(full)
    assert state.complete and state.library_text == "library"
    shutil.rmtree(full / "library")
    assert setup_of(full).library == "gone"
    (full / "config" / "library.json").write_text('{"folder": 3}', encoding="utf-8")
    bad = setup_of(full)
    assert bad.library == "bad" and "folder" in bad.library_text
    (full / "config" / "library.json").unlink()
    assert setup_of(full).library == "none"
    assert not list(empty.iterdir())  # nothing was written


def test_a_complete_folder_is_one_line(tmp_path: Path, qtbot: object) -> None:
    RecentFiles().add(_complete(tmp_path / "proj"))
    win = _window(qtbot)
    card = win.start_card
    assert card.setup_box.isVisibleTo(card)
    assert _shown(win) == {"all": (S.START_SETUP_ALL.format(folder="proj"), False)}
    assert not card.setup_head.isVisibleTo(card)


def test_what_is_missing_has_one_button_each(tmp_path: Path, qtbot: object) -> None:
    RecentFiles().add(_complete(tmp_path / "proj"))
    RecentFiles().add(_bench(tmp_path / "bare"))  # the newest: the first row
    win = _window(qtbot)
    card = win.start_card
    assert card.setup_head.text() == S.START_SETUP_HEAD.format(folder="bare")
    assert _shown(win) == {
        "config": (S.START_SETUP_NO_CONFIG, True),
        "library": (S.START_SETUP_NO_LIBRARY, True),
        "diagram": (S.START_SETUP_NO_DIAGRAM, True),
    }
    card.recent_list.setCurrentRow(1)  # the arrow keys: the lines follow the selected row
    assert "all" in _shown(win)
    (tmp_path / "proj" / "config" / "library.json").write_text(
        json.dumps({"folder": "../nowhere"}), encoding="utf-8"
    )
    card.recent_list.setCurrentRow(0)
    card.recent_list.setCurrentRow(1)  # read again when the row is selected again
    assert _shown(win) == {
        "config": (S.START_SETUP_CONFIG, False),
        "library": (S.START_SETUP_LIBRARY_GONE.format(folder="nowhere"), True),
        "diagram": (S.START_SETUP_DIAGRAM, False),
    }


def test_the_buttons_open_the_config_window_or_create_the_diagram(
    tmp_path: Path, qtbot: object
) -> None:
    folder = tmp_path / "bare"
    RecentFiles().add(_bench(folder))
    win = _window(qtbot)
    card = win.start_card
    card.setup_rows["config"][2].click()  # type: ignore[union-attr]
    config = win.dialogs["config"]
    assert isinstance(config, ConfigDialog)
    assert config.folder.edit.text() == str(folder / "config")
    assert not (folder / "config").exists()  # nothing written until the person sets a value
    card.setup_rows["library"][2].click()  # type: ignore[union-attr]
    assert win.dialogs["config"] is config and config.key.currentText() == "library.folder"
    card.setup_rows["diagram"][2].click()  # type: ignore[union-attr]
    assert (folder / BLOCKS_FILE).is_file()
    assert win.tabs.currentWidget() is win.system and win.system.editor is not None
    assert _shown(win)["diagram"] == (S.START_SETUP_DIAGRAM, False)


def test_no_lines_at_first_start_or_for_a_file_that_is_gone(tmp_path: Path, qtbot: object) -> None:
    win = _window(qtbot)
    assert not win.start_card.setup_box.isVisibleTo(win.start_card)  # the example shows
    gone = tmp_path / "gone" / "old.yml"
    RecentFiles().add(gone)
    win.start_card.set_recent([gone])
    assert not win.start_card.setup_box.isVisibleTo(win.start_card)


def test_a_low_window_keeps_the_recent_files_and_the_start_actions(
    tmp_path: Path, qtbot: object
) -> None:
    """A laptop at 150 %: the lines step aside, the window does not grow; with room they come
    back."""
    recent = RecentFiles()
    for i in range(MAX_RECENT):
        recent.add(_bench(tmp_path / f"p{i}", f"h{i}"))
    win = _window(qtbot)
    card = win.start_card
    assert card.setup_box.isVisibleTo(card)
    win.resize(910, 512)
    QApplication.processEvents()
    assert win.height() <= 512 + 1
    assert not card.setup_box.isVisibleTo(card)
    bottom = card.new_button.mapTo(card, card.new_button.rect().bottomLeft()).y()
    assert bottom <= card.height()
    win.resize(1440, 900)
    QApplication.processEvents()
    assert card.setup_box.isVisibleTo(card)


def test_a_wrapped_line_keeps_its_full_height(tmp_path: Path, qtbot: object) -> None:
    """A long folder name wraps the line onto two rows: the card gives it both, not one row cut
    in half (the 6.30 screenshot of the start card, window 1200 x 700)."""
    RecentFiles().add(_complete(tmp_path / ("hds-example-flatsat-" * 3).rstrip("-")))
    win = _window(qtbot, 700)
    win.resize(1200, 700)
    QApplication.processEvents()
    card = win.start_card
    assert card.setup_box.isVisibleTo(card)
    label = card.setup_rows["all"][1]
    assert label.heightForWidth(label.width()) > label.fontMetrics().height()  # it wraps
    assert label.height() >= label.heightForWidth(label.width())
    box = card.setup_box
    assert box.height() >= box.heightForWidth(box.width())
