# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The home screen (the start card), after Burki's review of 2026-12-16: the recent files first
(name, date, folder; pins; Enter opens the last work), one primary action, the example at first
start, a row to learn that can be hidden, what can stop the work, and File > Close back to it."""

from __future__ import annotations

import shutil
import subprocess
from datetime import datetime
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from hds.gui import graphviz_check, untitled, window_base
from hds.gui import strings as S
from hds.gui.main_window import MainWindow
from hds.gui.recent import MAX_RECENT, RecentFiles
from hds.gui.start_card import (
    FOLDER_ROLE,
    GONE_ROLE,
    NAME_ROLE,
    PINNED_ROLE,
    WHEN_ROLE,
    changed_text,
    recent_item,
)

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def _bench(folder: Path, name: str = "bench") -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copy(FIXTURES / "bench.yml", folder / f"{name}.yml")
    shutil.copy(FIXTURES / "bench.meta.yaml", folder / f"{name}.meta.yaml")
    return folder / f"{name}.yml"


def _window(qtbot: object) -> MainWindow:
    win = MainWindow()
    qtbot.addWidget(win)  # type: ignore[attr-defined]
    win.resize(1280, 800)
    win.show()
    QApplication.processEvents()
    return win


# ---- the recent list: pins ------------------------------------------------------------------
def test_pinned_files_stay_on_top_and_a_clear_keeps_them(tmp_path: Path, qtbot: object) -> None:
    recent = RecentFiles()
    files = [tmp_path / f"h{i}.yml" for i in range(MAX_RECENT + 3)]
    for f in files:
        recent.add(f)
    recent.pin(files[0])  # the oldest one: it fell off the list, a pin brings it back
    assert recent.files()[0] == files[0]
    assert len(recent.files()) == MAX_RECENT + 1  # the pins come on top of the 8
    recent.add(tmp_path / "new.yml")
    assert recent.files()[:2] == [files[0], tmp_path / "new.yml"]
    recent.add(files[0])  # opening a pinned file keeps its place
    assert recent.pinned() == [files[0]] and recent.files()[0] == files[0]
    recent.clear()
    assert recent.files() == [files[0]]
    recent.pin(files[0], False)  # unpinned: first of the others
    assert recent.pinned() == [] and recent.files() == [files[0]]
    recent.pin(files[0])
    recent.remove(files[0])
    assert recent.files() == [] and recent.pinned() == []


# ---- a row: name, date, folder ----------------------------------------------------------------
def test_changed_text_says_today_yesterday_or_the_date() -> None:
    now = datetime(2026, 12, 16, 11, 0)
    assert changed_text(datetime(2026, 12, 16, 9, 5), now) == "changed today 09:05"
    assert changed_text(datetime(2026, 12, 15, 16, 2), now) == "changed yesterday 16:02"
    assert changed_text(datetime(2026, 11, 3, 8, 0), now) == "changed 2026-11-03"


def test_a_row_names_the_file_its_date_and_folder(tmp_path: Path, qtbot: object) -> None:
    yml = _bench(tmp_path / "flatsat")
    item = recent_item(yml)
    assert item.data(NAME_ROLE) == "bench.yml"
    assert item.data(FOLDER_ROLE) == str(yml.parent)
    assert str(item.data(WHEN_ROLE)).startswith("changed today")
    assert item.toolTip() == str(yml)
    # a block diagram by its project, a pinned row says so
    blocks = tmp_path / "flatsat" / "system.blocks.yaml"
    blocks.write_text("blocks: {}\n", encoding="utf-8")
    item = recent_item(blocks, pinned=True)
    assert item.data(NAME_ROLE) == "Block diagram: flatsat" and item.data(PINNED_ROLE)
    assert str(item.data(WHEN_ROLE)).startswith(S.RECENT_PINNED)


def test_a_row_tells_of_kept_changes_and_of_a_file_that_is_gone(tmp_path: Path) -> None:
    yml = _bench(tmp_path)
    (tmp_path / "bench.yml.autosave").write_text("x", encoding="utf-8")
    assert S.RECENT_AUTOSAVED in str(recent_item(yml).data(WHEN_ROLE))
    gone = recent_item(tmp_path / "gone.yml")
    assert gone.data(GONE_ROLE) and gone.data(WHEN_ROLE) == S.RECENT_NOT_FOUND


# ---- back into the last work --------------------------------------------------------------------
def test_enter_opens_the_last_work(tmp_path: Path, qtbot: object) -> None:
    """A regular user: start, Enter, and the harness of last time is open."""
    older, last = _bench(tmp_path / "a", "older"), _bench(tmp_path / "b", "last")
    recent = RecentFiles()
    recent.add(older)
    recent.add(last)
    win = _window(qtbot)
    card = win.start_card
    qtbot.waitUntil(lambda: win.focusWidget() is card.recent_list)  # type: ignore[attr-defined]
    assert card.recent_list.currentRow() == 0
    QTest.keyClick(card.recent_list, Qt.Key.Key_Return)
    assert win.store.path == last.resolve()


def test_one_click_opens_a_row(tmp_path: Path, qtbot: object) -> None:
    yml = _bench(tmp_path)
    RecentFiles().add(yml)
    win = _window(qtbot)
    lst = win.start_card.recent_list
    rect = lst.visualItemRect(lst.item(0))
    QTest.mouseClick(lst.viewport(), Qt.MouseButton.LeftButton, pos=rect.center())
    assert win.store.path == yml.resolve()


def test_the_menu_of_a_row_pins_unpins_and_removes(
    window: MainWindow, tmp_path: Path, qtbot: object
) -> None:
    a, b = _bench(tmp_path / "a", "a"), _bench(tmp_path / "b", "b")
    window.recent.add(a)
    window.recent.add(b)
    card = window.start_card
    menu = card.row_menu(1)  # a: the older one
    assert menu is not None
    texts = [x.text() for x in menu.actions() if not x.isSeparator()]
    assert texts == [S.RECENT_PIN, S.RECENT_REMOVE, S.CLEAR_LIST_KEEP_PINS]
    menu.actions()[0].trigger()
    assert window.recent.pinned() == [a.resolve()]
    assert card.recent_list.item(0).data(NAME_ROLE) == "a.yml"  # on top now
    assert "Pinned a.yml" in window.statusBar().currentMessage()
    menu = card.row_menu(0)
    assert menu is not None and menu.actions()[0].text() == S.RECENT_UNPIN
    menu.actions()[0].trigger()
    assert window.recent.pinned() == []
    menu = card.row_menu(0)
    assert menu is not None
    menu.actions()[1].trigger()  # Remove from list: the file stays
    assert a.resolve() not in window.recent.files() and a.is_file()


def test_a_pinned_file_that_is_gone_stays_pinned(window: MainWindow, tmp_path: Path) -> None:
    """A drive that is away must not cost the pin; a file that is not pinned leaves the list."""
    gone = tmp_path / "away.yml"
    window.recent.add(gone)
    window.recent.pin(gone.resolve())
    assert not window.open_recent(gone.resolve())
    assert window.recent.pinned() == [gone.resolve()]
    assert "stays pinned" in window.statusBar().currentMessage()


# ---- the start actions ---------------------------------------------------------------------------
def test_one_primary_action_with_the_texts_and_keys_of_the_file_menu(window: MainWindow) -> None:
    card = window.start_card
    buttons = (card.new_button, card.open_button, card.blocks_button)
    assert [b.property("primary") is True for b in buttons] == [True, False, False]
    assert [b.accessibleName() for b in buttons] == ["New harness…", "Open…", "Block diagram…"]
    assert card.new_button.text().endswith("Ctrl+N")
    assert card.open_button.text().endswith("Ctrl+O")
    # the File menu names them the same and has the same keys
    assert window.actions_["open"].text() == card.open_button.accessibleName()
    assert window.actions_["block_diagram"].text() == card.blocks_button.accessibleName()
    assert window.actions_["new"].shortcut().toString() == "Ctrl+N"


def test_the_inspector_steps_aside_on_the_home_screen(window: MainWindow, tmp_path: Path) -> None:
    assert not window.inspector.isVisibleTo(window)
    assert window.open_file(_bench(tmp_path))
    assert window.inspector.isVisibleTo(window)
    assert window.close_harness()
    assert window.harness_page.currentWidget() is window.start_card
    assert not window.inspector.isVisibleTo(window)


# ---- first start -------------------------------------------------------------------------------
def test_the_first_start_shows_one_instruction_and_the_example(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A new user: no empty list, one instruction, an example that opens with one click."""
    card = window.start_card
    assert not card.recent_list.isVisibleTo(window)
    assert card.intro.isVisibleTo(window) and card.intro.text() == S.START_FIRST
    assert card.sample_box.isVisibleTo(window) and "flatsat" in card.sample_label.text()
    assert not card.example_button.isVisibleTo(window)  # one way to the example
    monkeypatch.setattr(window_base, "documents_folder", lambda: tmp_path)
    card.sample_button.click()
    copy = tmp_path / S.EXAMPLES_FOLDER / "flatsat"
    assert (copy / "system.blocks.yaml").is_file()
    assert window.tabs.currentWidget() is window.system
    assert window.system.folder == copy.resolve()
    # from now on the work is on the list and the example steps back
    window.tabs.setCurrentWidget(window.harness_page)
    assert card.recent_list.item(0).data(NAME_ROLE) == "Block diagram: flatsat"
    assert not card.intro.isVisibleTo(window) and not card.sample_box.isVisibleTo(window)
    assert card.example_button.isVisibleTo(window)


def test_the_example_into_a_changed_copy_says_why(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(window_base, "documents_folder", lambda: tmp_path)
    copy = tmp_path / S.EXAMPLES_FOLDER / "flatsat"
    copy.mkdir(parents=True)
    (copy / "system.blocks.yaml").write_text("# my own work\n", encoding="utf-8")
    assert not window.open_sample()
    dialog = window.dialogs["examples"]
    assert dialog.isVisible() and "is there already" in dialog.outcome.text()  # type: ignore[attr-defined]
    assert (copy / "system.blocks.yaml").read_text(encoding="utf-8") == "# my own work\n"
    dialog.close()


# ---- the row to learn ------------------------------------------------------------------------
def test_the_row_to_learn_hides_and_stays_hidden(
    window: MainWindow, qtbot: object, tmp_path: Path
) -> None:
    card = window.start_card
    assert card.learn_box.isVisibleTo(window)
    assert not card.hide_learn_button.isVisibleTo(window)  # a new user keeps it
    window.recent.add(tmp_path / "a.yml")
    card.help_button.click()
    assert window.dialogs["help"].isVisible()
    window.dialogs["help"].close()
    card.hide_learn_button.click()
    assert not card.learn_box.isVisibleTo(window)
    assert not _window(qtbot).start_card.learn_box.isVisibleTo(window)  # remembered
    # both stay in the menus
    assert window.actions_["open_example"].isEnabled() and window.actions_["help"].isEnabled()


# ---- what can stop the work, recovered work ------------------------------------------------------
def test_a_missing_graphviz_is_said_on_the_home_screen(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    status = window.start_card.status_box
    monkeypatch.setattr(graphviz_check, "state", lambda timeout=5.0: graphviz_check.READY)
    assert window.check_graphviz() and not status.isVisibleTo(window)
    monkeypatch.setattr(graphviz_check, "state", lambda timeout=5.0: graphviz_check.MISSING)
    assert not window.check_graphviz()
    assert status.isVisibleTo(window) and "Graphviz" in window.start_card.status_label.text()


def test_a_graphviz_that_did_not_answer_is_not_called_missing(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-DOT-14 (DOTSTOP-04): on Windows a dot that has done its work can hang while it exits.
    The start check asks it once more; when it is stopped again, the home screen says that
    Graphviz did not answer, not that it is missing, and the drawings still try it."""
    from hds import dot_limit

    asked: list[float] = []

    def stopped_once(_cmd: list[str], seconds: float) -> subprocess.CompletedProcess[bytes]:
        asked.append(seconds)
        if len(asked) == 1:
            raise dot_limit.DotStopped(seconds)
        return subprocess.CompletedProcess(_cmd, 0, b"", b"")

    monkeypatch.setattr(graphviz_check.shutil, "which", lambda _name: "/opt/dot")
    monkeypatch.setattr(dot_limit, "run_limited", stopped_once)
    status = window.start_card.status_box
    assert window.check_graphviz() and not status.isVisibleTo(window)
    assert asked == [2.0, 2.0]  # the second try answered

    def stopped(_cmd: list[str], seconds: float) -> object:
        raise dot_limit.DotStopped(seconds)

    monkeypatch.setattr(dot_limit, "run_limited", stopped)
    assert not window.check_graphviz() and status.isVisibleTo(window)
    text = window.start_card.status_label.text()
    assert text == S.START_DOT_NO_ANSWER.format(seconds="2")
    assert "did not answer within 2 s" in text and "not installed" not in text


def test_a_graphviz_folder_it_cannot_read_is_named_on_the_home_screen(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """R-PATH-04 (PATHS-02): installed under an account name such as Łukasz without a short
    folder name, dot runs but finds no plug-ins. The card says that the folder name is the
    cause, not that Graphviz is missing; when it draws again the usual text is back."""
    from hds import dot_names

    dot = tmp_path / "Bez Ł Ω" / "graphviz" / "bin" / "dot.exe"
    monkeypatch.setattr(dot_names, "codepage", lambda: "cp1252")
    monkeypatch.setattr(graphviz_check.shutil, "which", lambda _name: str(dot))
    monkeypatch.setattr(graphviz_check, "state", lambda timeout=5.0: graphviz_check.MISSING)
    status = window.start_card.status_box
    assert not window.check_graphviz() and status.isVisibleTo(window)
    text = window.start_card.status_label.text()
    assert text.startswith("Graphviz cannot read the name of its folder") and "Ł Ω" in text
    monkeypatch.setattr(graphviz_check.shutil, "which", lambda _name: None)
    assert not window.check_graphviz()
    assert window.start_card.status_label.text() == S.START_NO_DOT


def test_the_window_asks_for_graphviz_after_it_shows(
    tmp_path: Path, qtbot: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[bool] = []
    real = MainWindow.check_graphviz_later

    def check(self: MainWindow) -> None:
        asked.append(True)
        real(self)  # in a worker (WIN42-02)

    monkeypatch.setattr(MainWindow, "check_graphviz_later", check)
    monkeypatch.setattr(graphviz_check, "state", lambda timeout=5.0: graphviz_check.MISSING)
    win = MainWindow()
    qtbot.addWidget(win)  # type: ignore[attr-defined]
    assert not asked  # the window is made without waiting for `dot`
    win.show()
    qtbot.waitUntil(lambda: bool(asked))  # type: ignore[attr-defined]
    qtbot.waitUntil(lambda: win.graphviz_checked is not None)  # type: ignore[attr-defined]
    assert win.start_card.status_box.isVisibleTo(win)


def test_kept_work_comes_before_the_recent_files(
    window: MainWindow, tmp_path: Path, qtbot: object
) -> None:
    window.store.apply("add", lambda d: d.add_connector("J1", "1-3"))
    assert window.autosave_now()
    window.untitled.release()
    RecentFiles().add(_bench(tmp_path))
    second = _window(qtbot)
    card = second.start_card
    assert card.kept_box.isVisibleTo(second) and card.recent_list.isVisibleTo(second)
    assert card.kept_box.y() < card.recent_label.y()
    second.ask_delete_kept = lambda _k: True  # type: ignore[method-assign]
    card.delete_kept_button.click()
    assert untitled.kept_copies() == []


# ---- back to the home screen -------------------------------------------------------------------
def test_close_goes_back_to_the_home_screen(window: MainWindow, tmp_path: Path) -> None:
    yml = _bench(tmp_path)
    assert window.open_file(yml)
    close = window.actions_["close"]
    assert close.shortcut().toString() in ("Ctrl+W", "Ctrl+F4")
    window.store.apply("add", lambda d: d.add_connector("J9", "1-2"))
    window.ask_unsaved = lambda: "cancel"  # type: ignore[method-assign]
    close.trigger()  # unsaved work: asked first, Cancel keeps it
    assert window.store.path == yml.resolve() and "J9" in window.store.doc.connectors
    window.ask_unsaved = lambda: "discard"  # type: ignore[method-assign]
    close.trigger()
    assert window.store.is_empty and window.store.path is None
    assert window.harness_page.currentWidget() is window.start_card
    assert window.tabs.currentWidget() is window.harness_page
    assert window.lock is None  # the lock file of the closed harness goes
    assert window.start_card.recent_list.item(0).data(NAME_ROLE) == "bench.yml"
    assert window.focusWidget() is window.start_card.recent_list  # Enter opens it again


def test_a_low_window_keeps_the_start_actions_on_the_screen(tmp_path: Path, qtbot: object) -> None:
    """A laptop at 150 %: the recent list gets shorter (two rows at least), not the window
    taller, and New harness… stays in sight."""
    recent = RecentFiles()
    for i in range(MAX_RECENT):
        recent.add(_bench(tmp_path / f"p{i}", f"h{i}"))
    win = _window(qtbot)
    win.resize(910, 512)
    QApplication.processEvents()
    card = win.start_card
    assert win.height() <= 512 + 1
    row = card.recent_list.sizeHintForRow(0)
    assert row * 2 <= card.recent_list.height() < row * 6
    bottom = card.new_button.mapTo(card, card.new_button.rect().bottomLeft()).y()
    assert bottom <= card.height()
    win.resize(1280, 900)  # with room, six rows show
    QApplication.processEvents()
    assert card.recent_list.height() >= row * 6
