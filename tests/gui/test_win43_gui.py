# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The last small findings of the Windows pass on 6.42.0 (WIN42-03 .. WIN42-06).

WIN42-06: a setup that runs without its windows (an IT push) gives up after about 5 s when the
Workbench asks about unsaved work, and leaves the old program. The question still said that a
setup *wants* to close the Workbench, and after the answer nothing said that the program was not
updated. Now the sentence says that a setup *asked*, and a Workbench that still runs some seconds
after the answer says in its status line that it was not closed, and that a setup that stopped
did not update the program."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtCore import QTimer

from hds.gui import file_commands, main_window
from hds.gui import strings as S
from hds.gui.main_window import MainWindow

FIX = Path(__file__).resolve().parents[1] / "fixtures"


@pytest.fixture
def bench(tmp_path: Path) -> Path:
    shutil.copy(FIX / "bench.yml", tmp_path / "bench.yml")
    shutil.copy(FIX / "bench.meta.yaml", tmp_path / "bench.meta.yaml")
    return tmp_path / "bench.yml"


class _Manager:
    """A stand-in for the QSessionManager of a session end that allows a question."""

    cancelled = released = False

    def allowsInteraction(self) -> bool:  # noqa: N802 (Qt name)
        return True

    def cancel(self) -> None:
        self.cancelled = True

    def release(self) -> None:
        self.released = True


def _status(window: MainWindow) -> str:
    return window.statusBar().currentMessage()


@pytest.mark.parametrize("answer", ["save", "discard"])
def test_win42_06_a_workbench_still_running_after_the_answer_says_it_was_not_closed(
    window: MainWindow, bench: Path, qtbot: object, monkeypatch: pytest.MonkeyPatch, answer: str
) -> None:
    monkeypatch.setattr(main_window, "SESSION_GONE_MS", 50)
    assert window.open_file(bench)
    window.store.apply("Rename", lambda d: d.rename_connector("J1", "J10"))
    window.ask_unsaved = lambda: answer  # type: ignore[method-assign]
    assert window.session_end(_Manager())
    assert _status(window) != file_commands.session_gone_text()
    qtbot.waitUntil(lambda: _status(window) == file_commands.session_gone_text(), timeout=3000)  # type: ignore[attr-defined]


def test_win42_06_cancel_at_a_session_end_says_nothing_more(
    window: MainWindow, bench: Path, qtbot: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(main_window, "SESSION_GONE_MS", 50)
    assert window.open_file(bench)
    window.store.apply("Rename", lambda d: d.rename_connector("J1", "J10"))
    window.ask_unsaved = lambda: "cancel"  # type: ignore[method-assign]
    manager = _Manager()
    assert not window.session_end(manager)
    assert manager.cancelled
    later: list[bool] = []  # a timer due after the shortened wait has passed
    QTimer.singleShot(300, lambda: later.append(True))
    qtbot.waitUntil(lambda: bool(later), timeout=3000)  # type: ignore[attr-defined]
    assert _status(window) != file_commands.session_gone_text()
    window.ask_unsaved = lambda: "discard"  # type: ignore[method-assign]


def test_win42_06_the_question_says_that_the_close_was_asked_for() -> None:
    assert S.SESSION_END_WINDOWS == "Windows or a setup asked to close Harness Design Studio."
    assert "asked to close" in S.SESSION_END_DESKTOP
    assert "run the setup again" in S.SESSION_GONE_WINDOWS
    assert "not closed" in S.SESSION_GONE_DESKTOP
