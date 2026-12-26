# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Rename signal runs in the background (roadmap R203, R-PERF-31 to R-PERF-33).

On 150 harnesses, 30 of which change, the list and the rename took about 11 s in the window's
thread (R190 note), near the 10 s criterion; Windows marks a window that does not answer for 5 s
"Not responding". Now both run in a worker thread with a progress line that is not said aloud;
List places and Rename are greyed while one runs; a window closed while the rename runs still
ends it, and the status bar says the outcome. Human factors (task: rename a signal across a big
project): a window that looks hung is closed, and the rename is half seen. All values are
EXAMPLE data."""

from __future__ import annotations

import shutil
import threading
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtWidgets import QApplication

from hds import signal_rename
from hds.gui import dialogs
from hds.gui import signal_rename_dialog as srd
from hds.gui import strings as S
from hds.gui.main_window import MainWindow
from hds.gui.signal_rename_dialog import SignalRenameDialog
from hds.library_users import harness_files

FLATSAT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def fs(tmp_path: Path) -> Path:
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder)
    return folder


def _dialog(window: MainWindow, fs: Path) -> SignalRenameDialog:
    assert window.open_project(fs)
    dialog = window.show_rename_signal()
    assert isinstance(dialog, SignalRenameDialog)
    dialog.old.setText("+BAT")
    dialog.new.setText("+28V_BAT")
    return dialog


class _Held:
    """Holds the worker inside `plan_rename` (or `write_rename`) after its first step, until
    `go`: the test looks at the window while the work runs."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, name: str) -> None:
        self.reached = threading.Event()
        self.release = threading.Event()
        real = getattr(srd, name)

        def held(*args: Any) -> Any:
            step = args[-1]

            def first(k: int, n: int) -> None:
                step(k, n)
                if k == 1:
                    self.reached.set()
                    assert self.release.wait(30)

            return real(*args[:-1], first)

        monkeypatch.setattr(srd, name, held)

    def wait_reached(self) -> None:
        assert self.reached.wait(30)

    def go(self) -> None:
        self.release.set()


def test_list_places_runs_in_the_background_with_a_progress_line(
    window: MainWindow, fs: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    said: list[str] = []
    monkeypatch.setattr(dialogs, "announce", lambda _w, text: said.append(text))
    dialog = _dialog(window, fs)
    held = _Held(monkeypatch, "plan_rename")
    n = len(harness_files(fs))
    assert dialog.list_places(wait=False) is None  # it returns at once
    held.wait_reached()
    assert dialog.busy
    assert not dialog.list_button.isEnabled() and not dialog.rename_button.isEnabled()
    assert dialog.outcome.text() == S.SIGREN_LISTING.format(old="+BAT")
    step = S.SIGREN_STEPS["read"].format(k=1, n=n)
    qtbot.waitUntil(lambda: dialog.progress.text() == step, timeout=5000)  # the window answers
    assert step not in said  # the progress line is not said aloud (PR 829's rule)
    assert dialog.list_places() is None  # Enter again while it runs: nothing new starts
    held.go()
    plan = dialog.wait()
    assert isinstance(plan, signal_rename.RenamePlan) and plan.count() == 4
    assert not dialog.busy and dialog.progress.text() == ""
    assert dialog.list_button.isEnabled() and dialog.rename_button.isEnabled()
    assert "+BAT -> +28V_BAT: 4 labels in 2 harnesses" in dialog.outcome.text()
    dialog.close()


def test_names_typed_over_while_it_lists_keep_rename_greyed(
    window: MainWindow, fs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dialog = _dialog(window, fs)
    held = _Held(monkeypatch, "plan_rename")
    dialog.list_places(wait=False)
    held.wait_reached()
    dialog.new.setText("+28V_BATT")  # the field can be typed in while it runs
    held.go()
    dialog.wait()
    assert dialog.outcome.text() == S.SIGREN_RELIST
    assert not dialog.rename_button.isEnabled()  # the list is of the names before
    dialog.close()


def test_rename_writes_in_the_background_and_says_each_harness_read_again(
    window: MainWindow, fs: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    dialog = _dialog(window, fs)
    assert dialog.list_places() is not None
    before = (fs / "W202.yml").read_text(encoding="utf-8")
    held = _Held(monkeypatch, "write_rename")
    assert dialog.rename(wait=False) is False  # the outcome comes when it is done
    held.wait_reached()
    assert dialog.outcome.text() == S.SIGREN_RENAMING.format(old="+BAT", new="+28V_BAT")
    step = S.SIGREN_STEPS["write"].format(k=1, n=2)
    qtbot.waitUntil(lambda: dialog.progress.text() == step, timeout=5000)
    assert not dialog.rename_button.isEnabled() and not dialog.list_button.isEnabled()
    assert (fs / "W202.yml").read_text(encoding="utf-8") == before  # all or none: not yet
    held.go()
    assert dialog.wait() is True
    assert dialog.outcome.text().startswith("Renamed +BAT to +28V_BAT in W202, W203.")
    for name in ("W202", "W203"):
        assert "+28V_BAT" in (fs / f"{name}.yml").read_text(encoding="utf-8"), name
    assert dialog.list_button.isEnabled() and not dialog.rename_button.isEnabled()
    dialog.close()


def test_a_window_closed_while_it_renames_ends_the_rename_and_the_status_bar_says_it(
    window: MainWindow, fs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dialog = _dialog(window, fs)
    assert dialog.list_places() is not None
    held = _Held(monkeypatch, "write_rename")
    dialog.rename(wait=False)
    held.wait_reached()
    dialog.close()  # it looked hung, or the person is done with it
    held.go()
    assert dialog.wait() is True
    QApplication.processEvents()
    message = window.statusBar().currentMessage()
    assert message.startswith("Renamed +BAT to +28V_BAT in W202, W203."), message
    assert "+28V_BAT" in (fs / "W203.yml").read_text(encoding="utf-8")


def test_a_failed_write_is_shown_and_rename_can_be_tried_again(
    window: MainWindow, fs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dialog = _dialog(window, fs)
    assert dialog.list_places() is not None

    def refuse(*_args: Any) -> list[Path]:
        raise signal_rename.RenameError("W203.yml changed since the list was made.")

    monkeypatch.setattr(srd, "write_rename", refuse)
    assert dialog.rename() is False
    assert dialog.outcome.text() == S.SIGREN_FAILED.format(
        why="W203.yml changed since the list was made."
    )
    assert dialog.rename_button.isEnabled() and not dialog.busy
    dialog.close()
