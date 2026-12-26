# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""INST-02 and INST-03 (R201, fixed by R206), review list entry 4 of 6.38.0: Windows ends the
Workbench (a sign-out, a restart, or the Restart Manager of a setup, silent or with its wizard).
Qt says so with `commitDataRequest`. A silent setup ended the Workbench while its "Unsaved
changes" box waited (the edits since the last autosave were lost). Now the window writes the
autosave copy at once, as a safety net, and then asks as at every close (Burki, 2026-12-26:
"no, ask please"): Save writes the file, Discard drops the copy, Cancel calls the session end
off. Only when the session manager allows no question does the close ask nothing: the person's
file is not written then, and the copy is offered at the next start (the start card row, then
the question when the file is opened)."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import SIGNAL, QEvent, QPointF, Qt
from PySide6.QtGui import QKeyEvent, QMouseEvent
from PySide6.QtWidgets import QApplication

from hds.files import autosave_paths, lock_path
from hds.gui import strings as S
from hds.gui import untitled, window_base
from hds.gui.main_window import MainWindow
from hds.gui.start_card import has_autosave, recent_item

FIX = Path(__file__).resolve().parents[1] / "fixtures"
SESSION_END = SIGNAL("commitDataRequest(QSessionManager&)")


@pytest.fixture
def bench(tmp_path: Path) -> Path:
    shutil.copy(FIX / "bench.yml", tmp_path / "bench.yml")
    shutil.copy(FIX / "bench.meta.yaml", tmp_path / "bench.meta.yaml")
    return tmp_path / "bench.yml"


@pytest.fixture
def locks(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(window_base, "LOCK_FILES", True)


def _copy(path: Path) -> Path:
    return autosave_paths(path, path.with_name(f"{path.stem}.meta.yaml"))[0]


def _no_questions(window: MainWindow) -> list[str]:
    asked: list[str] = []

    def ask() -> str:
        asked.append("unsaved")
        return "cancel"

    window.ask_unsaved = ask  # type: ignore[method-assign]
    return asked


class _Manager:
    """A stand-in for the QSessionManager of a session end: whether it allows a question, and
    what the window did with it."""

    def __init__(self, interaction: bool) -> None:
        self.interaction = interaction
        self.cancelled = False
        self.released = False

    def allowsInteraction(self) -> bool:  # noqa: N802 (Qt name)
        return self.interaction

    def cancel(self) -> None:
        self.cancelled = True

    def release(self) -> None:
        self.released = True


def _nobody() -> Any:
    """The session manager of a session end that allows no question."""
    return _Manager(False)


def test_inst02_the_window_listens_for_the_end_of_the_session(qtbot: object) -> None:
    app = QApplication.instance()
    assert isinstance(app, QApplication)
    before = app.receivers(SESSION_END)
    win = MainWindow()
    assert app.receivers(SESSION_END) == before + 1
    win.close()


def test_inst02_a_session_end_that_allows_no_question_keeps_the_edit_in_a_copy(
    window: MainWindow, bench: Path, locks: None, qtbot: object
) -> None:
    assert window.open_file(bench)
    on_disk = bench.read_bytes()
    window.store.apply("Rename", lambda d: d.rename_connector("J1", "J10"))
    asked = _no_questions(window)
    assert window.session_end(_nobody())
    copy = _copy(bench)
    assert copy.is_file() and "J10" in copy.read_text(encoding="utf-8")
    assert window.close()  # no question: the close goes on at once
    assert asked == []
    assert bench.read_bytes() == on_disk  # the person's file is not written
    assert copy.is_file()  # the copy stays for the next start
    assert not lock_path(bench).exists()
    # the next start: the start card row says so, and opening the file offers the copy
    assert has_autosave(bench)
    assert "unsaved changes kept" in recent_item(bench).text()
    nxt = MainWindow()
    offered: list[str] = []

    def restore(path: Path, when: str) -> str:
        offered.append(path.name)
        return "restore"

    nxt.ask_restore = restore  # type: ignore[method-assign]
    assert nxt.store.is_empty  # the window starts empty (rule 7)
    assert nxt.open_file(bench)
    assert offered == ["bench.yml"] and "J10" in nxt.store.doc.connectors
    nxt.ask_unsaved = lambda: "discard"  # type: ignore[method-assign]
    nxt.close()


def test_inst02_a_harness_without_a_file_name_is_kept_for_the_start_card(
    window: MainWindow, qtbot: object
) -> None:
    window.add_splice()
    assert untitled.kept_copies() == []
    asked = _no_questions(window)
    assert window.session_end(_nobody())
    assert window.close()
    assert asked == []
    kept = untitled.kept_copies()  # no running Workbench holds it: the start card offers it
    assert len(kept) == 1 and kept[0].load().connectors


def test_inst02_a_read_only_file_is_kept_in_the_settings_folder(
    window: MainWindow, bench: Path, qtbot: object
) -> None:
    assert window.open_file(bench)
    window.store.apply("Rename", lambda d: d.rename_connector("J1", "J10"))
    window.store._read_only = True  # a folder that takes no copy next to the file
    assert window.session_end(_nobody())
    assert not _copy(bench).exists()
    assert window.close()
    kept = untitled.kept_copies()
    assert len(kept) == 1 and "J10" in kept[0].load().connectors


def test_inst02_saved_work_leaves_no_copy(window: MainWindow, bench: Path, qtbot: object) -> None:
    assert window.open_file(bench)
    asked = _no_questions(window)
    assert window.session_end(_nobody())
    assert window.close() and asked == []
    assert not _copy(bench).exists() and untitled.kept_copies() == []


def test_inst02_an_edit_after_a_called_off_session_end_asks_again(
    window: MainWindow, bench: Path, qtbot: object
) -> None:
    """Another program called the sign-out off: the Workbench runs on, and the next close asks
    as before."""
    assert window.open_file(bench)
    window.store.apply("Rename", lambda d: d.rename_connector("J1", "J10"))
    assert window.session_end(_nobody())
    window.store.apply("Rename", lambda d: d.rename_connector("J2", "J20"))
    asked = _no_questions(window)
    assert not window.close()  # the person chose Cancel
    assert asked == ["unsaved"]


def test_chkh06_a_key_after_a_called_off_session_end_makes_the_close_ask_again(
    window: MainWindow, bench: Path, qtbot: object
) -> None:
    """CHKH-06: the sign-out was called off and the person works on without changing the
    harness (a look, a menu, the X). The close asked nothing: the typed text of other windows
    went without a word. A key or mouse press of a person means that the session goes on."""
    assert window.open_file(bench)
    window.store.apply("Rename", lambda d: d.rename_connector("J1", "J10"))
    assert window.session_end(_nobody())
    press = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Down, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(window.canvas, press)  # the person works on
    asked = _no_questions(window)
    assert not window.close()  # the person chose Cancel
    assert asked == ["unsaved"]


def test_chkh06_the_window_becoming_active_alone_does_not_make_the_close_ask(
    window: MainWindow, bench: Path, qtbot: object
) -> None:
    """A setup that closes other programs can make the Workbench active while the session ends:
    only a person's input counts, else the question blocks the setup again (INST-02)."""
    assert window.open_file(bench)
    window.store.apply("Rename", lambda d: d.rename_connector("J1", "J10"))
    assert window.session_end(_nobody())
    QApplication.sendEvent(window, QEvent(QEvent.Type.WindowActivate))
    asked = _no_questions(window)
    assert window.close()
    assert asked == []


def test_chkh06_the_next_start_card_names_the_windows_whose_typed_text_was_dropped(
    window: MainWindow, bench: Path, qtbot: object
) -> None:
    """The typed text of the windows (here a Config value not set) has no copy: the start card
    of the next Workbench names the window, once, so that the person does not believe it was
    kept as the harness was."""
    assert window.open_file(bench)
    config = window.show_config()
    config.key.setCurrentText("emc.shield_end_a")
    config.value.setText("pigtail")
    assert window.typed_drafts() == [config.windowTitle()]
    assert window.session_end(_nobody())
    assert window.close()
    nxt = MainWindow()
    label = nxt.start_card.dropped_label
    assert not label.isHidden()
    assert label.text() == S.SESSION_DROPPED.format(names=config.windowTitle())
    nxt.close()
    again = MainWindow()  # said once
    assert again.start_card.dropped_label.isHidden()
    again.close()


def test_chkh06_a_called_off_session_end_names_no_window_next_time(
    window: MainWindow, bench: Path, qtbot: object
) -> None:
    assert window.open_file(bench)
    config = window.show_config()
    config.key.setCurrentText("emc.shield_end_a")
    config.value.setText("pigtail")
    assert window.session_end(_nobody())
    press = QMouseEvent(
        QEvent.Type.MouseButtonPress,
        QPointF(5, 5),
        QPointF(5, 5),
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    QApplication.sendEvent(window.canvas.viewport(), press)
    window.ask_unsaved = lambda: "discard"  # type: ignore[method-assign]
    config.ask_typed = lambda _key: "discard"  # type: ignore[method-assign]
    assert window.close()
    nxt = MainWindow()
    assert nxt.start_card.dropped_label.isHidden()
    nxt.close()


# ---- review list entry 4 of 6.38.0: a session end asks, behind the safety copy ---------------
def test_entry4_a_session_end_asks_with_the_copy_written_and_cancel_calls_it_off(
    window: MainWindow, bench: Path, qtbot: object
) -> None:
    assert window.open_file(bench)
    on_disk = bench.read_bytes()
    window.store.apply("Rename", lambda d: d.rename_connector("J1", "J10"))
    asked: list[bool] = []

    def ask() -> str:  # Windows may end the program while this waits: the copy is there
        asked.append(_copy(bench).is_file() and "J10" in _copy(bench).read_text("utf-8"))
        return "cancel"

    window.ask_unsaved = ask  # type: ignore[method-assign]
    manager = _Manager(True)
    assert not window.session_end(manager)
    assert asked == [True]
    assert manager.cancelled and manager.released  # the sign-out is called off
    assert bench.read_bytes() == on_disk
    assert window.autosave_timer.isActive()  # the work goes on, with its autosave
    assert not window.close()  # a later close asks again (Cancel once more)
    assert asked == [True, True]
    window.ask_unsaved = lambda: "discard"  # type: ignore[method-assign]


def test_entry4_save_at_a_session_end_writes_the_file_and_the_close_asks_nothing(
    window: MainWindow, bench: Path, qtbot: object
) -> None:
    assert window.open_file(bench)
    window.store.apply("Rename", lambda d: d.rename_connector("J1", "J10"))
    window.ask_unsaved = lambda: "save"  # type: ignore[method-assign]
    manager = _Manager(True)
    assert window.session_end(manager)
    assert not manager.cancelled and manager.released
    assert "J10" in bench.read_text(encoding="utf-8")
    assert not _copy(bench).exists()
    asked = _no_questions(window)
    assert window.close() and asked == []
    assert not has_autosave(bench)


def test_entry4_discard_at_a_session_end_drops_the_copy(
    window: MainWindow, bench: Path, qtbot: object
) -> None:
    assert window.open_file(bench)
    on_disk = bench.read_bytes()
    window.store.apply("Rename", lambda d: d.rename_connector("J1", "J10"))
    window.ask_unsaved = lambda: "discard"  # type: ignore[method-assign]
    assert window.session_end(_Manager(True))
    assert bench.read_bytes() == on_disk  # the person discarded the change
    assert not _copy(bench).exists() and untitled.kept_copies() == []
    asked = _no_questions(window)
    assert window.close() and asked == []


def test_entry4_a_session_end_asks_about_typed_text_of_other_windows(
    window: MainWindow, bench: Path, qtbot: object
) -> None:
    """The typed text of the other windows is asked about too, so the next start card names no
    dropped window."""
    assert window.open_file(bench)
    config = window.show_config()
    config.key.setCurrentText("emc.shield_end_a")
    config.value.setText("pigtail")
    typed: list[str] = []

    def ask_typed(_key: str) -> str:
        typed.append(_key)
        return "discard"

    config.ask_typed = ask_typed  # type: ignore[method-assign]
    assert window.session_end(_Manager(True))
    assert typed
    assert window.close()
    nxt = MainWindow()
    assert nxt.start_card.dropped_label.isHidden()
    nxt.close()
