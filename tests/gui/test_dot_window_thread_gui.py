# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""CHKH-03 and A11Y-110: Check (Ctrl+R) and Export run no Graphviz `dot` in the window thread.

The rule on the printed text size (`pdf-text-size`) has Graphviz draw the harness. Check drew
it in the window thread, and Export counted the open errors with it before its worker started:
with a `dot` that does not answer, Windows marked the Workbench "not responding" for up to the
time limit of `dot`, and a second key pressed meanwhile closed the Export window. Now Check draws
in a worker and Export counts without the drawing (the rule is a warning). A stand-in `dot` that
never answers takes the place of `dot` (as in tests/test_dot_limit.py); a heartbeat timer
measures the longest time the window thread did not answer."""

from __future__ import annotations

import shutil
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from conftest import make_active  # the conftest of tests/gui (its folder is on sys.path)
from PySide6.QtCore import QTimer

from hds import dot_limit, print_sheet
from hds.export import ExportResult
from hds.gui import a11y, export_dialog
from hds.gui import strings as S
from hds.gui.main_window import MainWindow

ROOT = Path(__file__).resolve().parents[2]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"
needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")
LIMIT = 3.0
# the longest time the window thread may not answer: the rules of W101 without the drawing take
# a fraction of a second; before CHKH-03 it was the whole time limit of `dot`
MOST_BLOCKED_S = 1.5
STAND_IN = """
import os, subprocess, sys, time

if os.environ["HDS_DOT_STAND_IN"] == "hang":
    time.sleep(120)
    sys.exit(0)
sys.exit(subprocess.run(["dot", *sys.argv[1:]]).returncode)
"""


@pytest.fixture
def stand_in(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    from graphviz.backend import dot_command

    script = tmp_path / "stand_in_dot.py"
    script.write_text(STAND_IN, encoding="utf-8")
    real = dot_command.command

    def command(*args: object, **kwargs: object) -> list[str]:
        cmd = real(*args, **kwargs)  # type: ignore[arg-type]
        return [sys.executable, str(script), *map(str, cmd[1:])]

    monkeypatch.setattr(dot_command, "command", command)
    monkeypatch.setattr(dot_limit, "limit", lambda _size=0: LIMIT)  # also in worker threads
    monkeypatch.setattr(print_sheet, "_DRAWINGS", {})  # no drawing of an earlier test
    monkeypatch.setenv("HDS_DOT_STAND_IN", "hang")
    yield


@pytest.fixture
def w101(tmp_path: Path) -> Path:
    """W101 of a copy of the flatsat example: its config sets `pdf_min_text_mm`."""
    root = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, root, ignore=shutil.ignore_patterns("inputs"))
    return root / "W101.yml"


class Heartbeat:
    """The longest gap between two beats of a timer of the window thread while it runs."""

    def __init__(self) -> None:
        self.last = time.monotonic()
        self.longest = 0.0
        self.timer = QTimer()
        self.timer.setInterval(20)
        self.timer.timeout.connect(self._beat)

    def _beat(self) -> None:
        now = time.monotonic()
        self.longest = max(self.longest, now - self.last)
        self.last = now

    def __enter__(self) -> Heartbeat:
        self.last = time.monotonic()
        self.timer.start()
        return self

    def __exit__(self, *_exc: object) -> None:
        self._beat()
        self.timer.stop()


@needs_dot
def test_check_draws_in_a_worker_and_the_window_answers(
    window: MainWindow, w101: Path, stand_in: None, qtbot: Any
) -> None:
    assert window.open_file(w101)
    with Heartbeat() as beat:
        start = time.monotonic()
        dialog = window.show_check()
        assert time.monotonic() - start < MOST_BLOCKED_S  # Ctrl+R returns at once
        assert dialog.drawing and dialog.summary.text() == S.CHECK_DRAWING
        assert dialog.run() is None  # asked again while it draws: once more after it
        qtbot.waitUntil(lambda: not dialog.drawing, timeout=int(4 * LIMIT * 1000) + 20_000)
    assert beat.longest < MOST_BLOCKED_S, beat.longest
    assert dialog.report is not None
    reasons = [n.reason for n in dialog.report.not_checked if n.rule_id == "pdf-text-size"]
    assert reasons == ["the drawing was stopped (Graphviz dot did not finish in 3 s)"]


@needs_dot
def test_check_shows_the_rule_once_the_drawing_is_made(
    window: MainWindow, w101: Path, stand_in: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HDS_DOT_STAND_IN", "dot")
    assert window.open_file(w101)
    dialog = window.show_check()
    assert dialog.drawing
    dialog.wait()
    assert dialog.report is not None
    assert "pdf-text-size" not in {n.rule_id for n in dialog.report.not_checked}
    # the drawing is kept: the next check runs at once, in the window thread
    assert dialog.run() is dialog.report and not dialog.drawing


@needs_dot
def test_export_starts_its_worker_without_waiting_for_dot(
    window: MainWindow, w101: Path, stand_in: None, tmp_path: Path, qtbot: Any
) -> None:
    assert window.open_file(w101)
    dialog = window.show_export()
    dialog.folder.edit.setText(str(tmp_path / "out"))
    with Heartbeat() as beat:
        start = time.monotonic()
        assert dialog.export() is None  # started; the count of the errors drew nothing
        assert time.monotonic() - start < MOST_BLOCKED_S
        qtbot.waitUntil(lambda: not dialog.busy, timeout=int(LIMIT * 1000) + 30_000)
    result = dialog.exported
    assert result is not None and result.dot_stopped
    # the Try again button is read as Try again, not by the name it had first (A11Y-110)
    assert dialog.export_button.text() == S.EXPORT_TRY_AGAIN
    assert dialog.export_button.accessibleName() == "Try again"
    assert beat.longest < MOST_BLOCKED_S, beat.longest  # the worker waited, not the window


def test_the_open_errors_are_counted_without_the_drawing(
    window: MainWindow, w101: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def no_drawing(*_a: object, **_kw: object) -> Any:
        raise AssertionError("the count of the open errors drew the harness")

    monkeypatch.setattr(print_sheet, "_DRAWINGS", {})
    monkeypatch.setattr("hds.adapter.drawing_png", no_drawing)
    assert window.open_file(w101)
    dialog = window.show_export()
    assert dialog._open_errors() >= 0


@pytest.fixture
def slow_export(monkeypatch: pytest.MonkeyPatch) -> threading.Event:
    """The export of the window waits for the returned event (no Graphviz at all)."""
    gate = threading.Event()

    def slow(yml: Path, folder: Path, **_kwargs: object) -> ExportResult:
        assert gate.wait(20)
        return ExportResult(folder, yml.stem)

    monkeypatch.setattr(export_dialog, "export_harness", slow)
    monkeypatch.setattr(export_dialog.ExportDialog, "_open_errors", lambda _self: 0)
    return gate


def test_the_export_button_keeps_the_focus_while_it_runs(
    window: MainWindow, w101: Path, slow_export: threading.Event, tmp_path: Path, qtbot: Any
) -> None:
    """A second Space on Export lands on Export, which does nothing while it runs, not on Close
    (A11Y-110): the window stays open and says the outcome."""
    assert window.open_file(w101)
    dialog = window.show_export()
    dialog.folder.edit.setText(str(tmp_path / "out"))
    dialog.export_button.setFocus()
    # the export window is the active window, as after a click on it: activateWindow() alone
    # may be refused on Windows while a parallel test process holds the foreground, and the
    # button then never had the focus (seen on the runners of PR 872 and PR 879)
    make_active(qtbot, dialog)
    qtbot.waitUntil(dialog.export_button.hasFocus, timeout=5000)
    assert dialog.export() is None
    assert dialog.busy and dialog.export_button.text() == S.EXPORT_BUSY
    assert dialog.export_button.hasFocus() and dialog.export_button.isEnabled()
    assert dialog.export_button.accessibleName() == "Exporting"
    dialog.export_button.click()  # pressed again: nothing
    assert dialog.isVisible() and dialog.busy
    slow_export.set()
    dialog.wait()
    assert not dialog.busy and dialog.export_button.text() == S.EXPORT
    assert dialog.export_button.accessibleName() == "Export"


def test_an_export_whose_window_was_closed_says_its_outcome(
    window: MainWindow, w101: Path, slow_export: threading.Event, tmp_path: Path
) -> None:
    """Closed while it ran, the status bar says the outcome aloud: nothing else does (A11Y-110);
    with the window open, its own line says it and the status bar is quiet (A11Y3-04)."""
    said: list[tuple[str, bool]] = []
    window.store.message.connect(lambda text: said.append((text, a11y.status_said())))
    assert window.open_file(w101)
    dialog = window.show_export()
    dialog.folder.edit.setText(str(tmp_path / "out"))
    assert dialog.export() is None
    dialog.close()
    slow_export.set()
    dialog.wait()
    assert said and said[-1][1] is True, said
    slow_export.clear()
    dialog.show()
    assert dialog.export() is None
    slow_export.set()
    dialog.wait()
    assert said[-1][1] is False, said


def test_the_project_export_button_is_read_with_its_count(window: MainWindow) -> None:
    dialog = window.show_export_project()
    dialog._timer.stop()
    assert dialog.export_button.accessibleName() == a11y._plain(dialog.export_button.text())


def test_a_closed_export_names_the_step_it_did_not_do(
    window: MainWindow, w101: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """NVDA re-check of A11Y-110 (Windows): closed while it ran, an export whose drawing was
    stopped said only "Export: some steps failed."; the person had to open the window again to
    learn that Graphviz was stopped and Try again helps. The line names the first step."""
    step = "diagram and BOM: W101.yml: Graphviz dot did not finish in 8 s and was stopped."
    gate = threading.Event()

    def failed(yml: Path, folder: Path, **_kwargs: object) -> ExportResult:
        assert gate.wait(20)
        return ExportResult(folder, yml.stem, failed=[step, "harness plan: W101.ods"])

    monkeypatch.setattr(export_dialog, "export_harness", failed)
    monkeypatch.setattr(export_dialog.ExportDialog, "_open_errors", lambda _self: 0)
    said: list[str] = []
    window.store.message.connect(said.append)
    assert window.open_file(w101)
    dialog = window.show_export()
    dialog.folder.edit.setText(str(tmp_path / "out"))
    assert dialog.export() is None
    dialog.close()
    gate.set()
    dialog.wait()
    assert said[-1] == f"{S.EXPORT_SOME_FAILED} {S.EXPORT_NOT_DONE.format(step=step)}", said
