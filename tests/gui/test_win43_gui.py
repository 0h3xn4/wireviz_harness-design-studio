# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The last small findings of the Windows pass on 6.42.0 (WIN42-03 .. WIN42-06).

WIN42-06: a setup that runs without its windows (an IT push) gives up after about 5 s when the
Workbench asks about unsaved work, and leaves the old program. The question still said that a
setup *wants* to close the Workbench, and after the answer nothing said that the program was not
updated. Now the sentence says that a setup *asked*, and a Workbench that still runs some seconds
after the answer says in its status line that it was not closed, and that a setup that stopped
did not update the program.

WIN42-05: NVDA said the line above again for a blank line of About (Down after "WireViz 0.4.1"):
Qt's UI Automation gives the line before an empty line, with it, as the line at the caret (the
Windows probe of this thread: line='WireViz 0.4.1\\n\\n' on the blank line). Each empty line of a
text window now holds one space, a line of its own that NVDA says as "blank" (the probe:
line=' \\n')."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from PySide6.QtCore import QTimer

from hds.gui import file_commands, main_window
from hds.gui import strings as S
from hds.gui.dialogs import TextDialog, about_text
from hds.gui.main_window import MainWindow
from hds.gui.text_view import WINDOWS, TextView, shown_text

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


def test_win42_05_each_empty_line_of_a_text_window_holds_a_space(qtbot: object) -> None:
    text = about_text()
    assert "\n\n" in text  # About has blank lines between its parts
    d = TextDialog("About hds", text)
    qtbot.addWidget(d)  # type: ignore[attr-defined]
    view = d.text
    doc = view.document()
    blocks = [doc.findBlockByNumber(i).text() for i in range(doc.blockCount())]
    if WINDOWS:  # on Windows only (W422-03): Orca says nothing for a line of one space
        assert all(b for b in blocks[:-1]), blocks  # no empty line before the last one
    else:
        assert blocks == text.split("\n")  # the text as it is
    assert "".join("".join(b.split()) for b in blocks) == "".join(text.split())
    assert view.text() == text  # the text as given, for whoever asks the window


def test_win42_05_shown_text_fills_only_the_empty_lines_between_lines() -> None:
    assert shown_text("a\n\nb", windows=True) == "a\n \nb"
    assert shown_text("a\n\n\nb\n", windows=True) == "a\n \n \nb\n"  # the end stays
    assert shown_text("a", windows=True) == "a"
    assert shown_text("", windows=True) == ""
    assert shown_text("  x\n\ty", windows=True) == "  x\n\ty"  # other lines stay as they are
    assert shown_text("a\n\nb", windows=False) == "a\n\nb"  # Linux: as it is (W422-03)
    v = TextView("t", "a\n\nb")
    v.setText("c\n\nd")
    assert v.toPlainText() == ("c\n \nd" if WINDOWS else "c\n\nd") and v.text() == "c\n\nd"
