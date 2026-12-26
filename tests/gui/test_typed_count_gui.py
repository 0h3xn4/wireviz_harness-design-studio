# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The count of a filter field is said once typing pauses (roadmap R203, R-A11Y-96).

On Windows NVDA drops a notification that comes less than about 20 ms after another (P-W8 of
the Windows audit, seen again by R174 and R184): after a quick burst of keys in Find or Go to,
the count that holds, the last one, was the one not heard, and the first count heard was taken
as the result. Now Find, Go to, Find command and Pins of a device say the count about
`TYPED_PAUSE_MS` after the last key, once; what the window shows still follows each key. All
values are EXAMPLE data."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLineEdit

from hds.gui import a11y, command_search, dialogs, edit_dialogs
from hds.gui import go_to as go_to_module
from hds.gui import strings as S
from hds.gui.a11y import TYPED_PAUSE_MS, TypedCount
from hds.gui.main_window import MainWindow

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def fs(tmp_path: Path) -> Path:
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder)
    return folder


def _said(monkeypatch: pytest.MonkeyPatch, *modules: Any) -> list[str]:
    """What the modules ask a screen reader to say, in order."""
    said: list[str] = []
    for module in (a11y, *modules):
        monkeypatch.setattr(module, "announce", lambda _w, text: said.append(text))
    return said


def test_a_burst_of_texts_is_said_once_after_the_pause(
    qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    said = _said(monkeypatch)
    field = QLineEdit()
    qtbot.addWidget(field)
    count = TypedCount(field)
    assert count.timer.interval() == TYPED_PAUSE_MS == 150
    for n in (40, 12, 3):  # three keys, faster than the pause
        count.later(S.N_FOUND.format(n=n))
    assert said == [] and count.pending == "3 found."
    qtbot.waitUntil(lambda: bool(said), timeout=3000)
    assert not count.timer.isActive()  # one shot: nothing more comes
    assert said == ["3 found."]  # only the count that holds
    assert count.pending == ""


def test_cancel_flush_and_an_empty_text(qtbot: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    said = _said(monkeypatch)
    field = QLineEdit()
    qtbot.addWidget(field)
    count = TypedCount(field)
    count.later("5 found.")
    count.cancel()
    assert count.flush() == ""
    count.later("2 found.")
    count.later("  ")  # the field was emptied: nothing waits
    assert count.pending == "" and count.flush() == ""
    count.later("1 found.")
    assert count.flush() == "1 found." and said == ["1 found."]
    assert not count.timer.isActive()  # said once, not again when the pause would end


def test_find_shows_each_key_and_says_the_count_once_typing_pauses(
    window: MainWindow, fs: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Human factors (task: find a signal by ear): the first count heard was taken as the
    result. The note follows each key; the count is said once, for the whole text."""
    assert window.open_file(fs / "W201.yml")
    said = _said(monkeypatch, edit_dialogs)
    finder = window.show_find()
    for letters in ("R", "RT", "RTN"):
        finder.text.setText(letters)  # the person types on, faster than the pause
        assert finder.note.text().startswith(S.N_FOUND.format(n=finder.results.count()))
    assert said == []
    qtbot.waitUntil(lambda: bool(said), timeout=3000)
    assert said == [S.N_FOUND.format(n=finder.results.count())]
    finder.close()


def test_find_says_why_nothing_was_found_after_the_pause_too(
    window: MainWindow, fs: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert window.open_file(fs / "W201.yml")
    said = _said(monkeypatch, edit_dialogs)
    finder = window.show_find()
    finder.text.setText("RT")
    finder.text.setText("RTzz")
    qtbot.waitUntil(lambda: bool(said), timeout=3000)
    assert said == [finder.note.text()]  # why nothing, once; no count of "RT" before it
    finder.text.setText("RT")
    finder.text.clear()  # emptied: nothing waits to be said
    assert finder.count_said.pending == ""
    finder.close()


def test_go_to_says_the_count_of_the_last_key_only(
    window: MainWindow, fs: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert window.open_project(fs)
    said = _said(monkeypatch, command_search)
    go_to = window.show_go_to()
    said.clear()
    QTest.keyClicks(go_to.text, "W20")  # one key at a time, as a person types
    shown = go_to.results.topLevelItemCount()
    assert shown and said == []
    qtbot.waitUntil(lambda: bool(said), timeout=3000)
    assert said == [S.N_FOUND.format(n=go_to.search())]
    go_to.close()


def test_a_row_chosen_with_down_drops_the_count_that_waits(
    window: MainWindow, fs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Down says the row with its place; the count must not come after it and cut it off."""
    assert window.open_project(fs)
    said = _said(monkeypatch, command_search)
    go_to = window.show_go_to()
    said.clear()
    go_to.text.setText("W20")
    assert go_to.count_said.pending
    QTest.keyClick(go_to.text, Qt.Key.Key_Down)
    assert go_to.count_said.pending == ""
    assert len(said) == 1 and said[0].endswith(f" of {go_to.results.topLevelItemCount()})")
    assert not go_to.count_said.timer.isActive()  # no count comes after the row
    go_to.close()


def test_find_command_says_no_count_after_nothing_found(
    window: MainWindow, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    said = _said(monkeypatch, command_search)
    finder = window.show_command_search()
    said.clear()
    finder.text.setText("zoom")
    finder.text.setText("zoom-no-such-command")  # before the pause: nothing found
    assert finder.count_said.pending == "" and not finder.count_said.timer.isActive()
    assert not [s for s in said if s.endswith(" found.")]
    finder.close()


def test_go_to_says_its_cut_note_with_the_count_once_typing_pauses(
    window: MainWindow, fs: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A11Y-107: the note "The first 300 of 428 items are shown" followed each key and was said
    at once: NVDA said it for the first key of a burst, and the list after the burst held 24
    rows. Now the note is said with the count, after the pause, for the state after the burst."""
    monkeypatch.setattr(go_to_module, "MAX_ROWS", 2)
    assert window.open_project(fs)
    said = _said(monkeypatch, command_search, dialogs)
    go_to = window.show_go_to()
    said.clear()
    QTest.keyClicks(go_to.text, "W")
    total = go_to.search()
    assert total > 2
    note = S.GO_TO_MORE.format(n=2, total=total)
    assert go_to.note.text() == note and said == []  # shown at once, not said yet
    qtbot.waitUntil(lambda: bool(said), timeout=3000)
    assert said == [f"{S.N_FOUND.format(n=total)} {note}"]
    said.clear()
    QTest.keyClicks(go_to.text, "QQQ")  # nothing matches: the note alone, after the pause
    assert go_to.note.text() == S.GO_TO_NONE and said == []
    qtbot.waitUntil(lambda: bool(said), timeout=3000)
    assert said == [S.GO_TO_NONE]
    go_to.close()
