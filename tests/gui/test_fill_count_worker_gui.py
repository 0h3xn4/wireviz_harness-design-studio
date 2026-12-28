# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The count of the values to fill in of the System tab head runs in a worker thread (LAG-03:
6.38.0 counted in the window thread, each harness of a 150-harness project held the window for
50-140 ms, about 10 s of stalls after the project opened). The window answers while a harness is
counted, the count shown is the one the window thread made before, a harness read again while it
is counted is counted again, and the head line alone follows how far the count is. All values
are EXAMPLE data."""

from __future__ import annotations

import shutil
import sys
import threading
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

import hds.gui.fill_count as fc
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.open_values import read_open_values

PROJECT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "project"
GATE_S = 20  # a held count gives up after this long, so a broken test fails instead of hanging


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    out = tmp_path / "project"
    shutil.copytree(PROJECT, out)
    return out


class Held:
    """`count_values_apart` held on a gate: each call says in which thread it ran and waits
    until the test opens the gate (or `GATE_S` passed)."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.real = fc.count_values_apart
        self.gate = threading.Event()
        self.started = threading.Event()
        self.calls: list[tuple[str, threading.Thread, float]] = []
        monkeypatch.setattr(fc, "count_values_apart", self)

    def __call__(self, view: Any) -> tuple[int, int]:
        self.calls.append((view.name, threading.current_thread(), sys.getswitchinterval()))
        self.started.set()
        self.gate.wait(GATE_S)
        return self.real(view)


def _open(folder: Path, qtbot: Any, kept: bool = True) -> BlockEditor:
    """The System tab editor of `folder` with every model shown; `kept`: closed by the test
    run at the end (else the test takes it down)."""
    editor = BlockEditor(folder, lock_files=False)
    if kept:
        qtbot.addWidget(editor)
    editor.load()
    editor.show()
    editor.show_model.setCurrentIndex(editor.show_model.findData(""))
    QApplication.processEvents()
    return editor


def _counted(editor: BlockEditor, qtbot: Any) -> str:
    qtbot.waitUntil(
        lambda: "to fill in" in editor.counts.text() and "counting" not in editor.counts.text(),
        timeout=20000,
    )
    return str(editor.counts.text())


def test_the_window_answers_while_a_harness_is_counted(
    folder: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-40: while a harness is counted, the window thread goes on with its events (here a
    timer fires and the head says how far the count is); the count runs in another thread, and
    the head then shows the count the window thread made before (`drc --to-fill-in`)."""
    held = Held(monkeypatch)
    editor = _open(folder, qtbot)
    qtbot.waitUntil(lambda: bool(held.calls), timeout=5000)  # the first harness is being counted
    fired: list[bool] = []
    QTimer.singleShot(0, lambda: fired.append(True))
    qtbot.waitUntil(lambda: bool(fired), timeout=2000)  # the window is not held by the count
    assert held.calls[0][1] is not threading.main_thread()
    assert editor.counts.text().endswith(" · values to fill in: counting (0 of 3)")
    held.gate.set()
    n = read_open_values(folder).values
    assert _counted(editor, qtbot).endswith(" · " + S.BLK_TO_FILL[1].format(n=n))
    assert n == 359
    assert all(thread is not threading.main_thread() for _, thread, _ in held.calls)
    assert sorted(name for name, _, _ in held.calls) == ["W001", "W002", "W003"]


def test_the_window_gets_python_back_quickly_while_the_worker_counts(
    folder: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-41: while the worker counts, Python hands its lock to the window thread after
    `SWITCH_S` (the window gives it up at each call into Qt and waited 5 ms each time to get it
    back); afterwards the interval is the one of before."""
    before = sys.getswitchinterval()
    assert fc.SWITCH_S < before
    held = Held(monkeypatch)
    held.gate.set()
    editor = _open(folder, qtbot)
    _counted(editor, qtbot)
    # Python keeps the interval in whole microseconds
    assert all(interval == pytest.approx(fc.SWITCH_S) for _, _, interval in held.calls)
    assert held.calls and sys.getswitchinterval() == before


def test_a_harness_read_again_while_it_is_counted_is_counted_again(
    folder: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-40: the count of a harness that was read again while the worker counted it is not
    kept for its new view: the harness is counted again, and the head shows the new count."""
    held = Held(monkeypatch)
    editor = _open(folder, qtbot)
    qtbot.waitUntil(lambda: bool(held.calls), timeout=5000)
    first = held.calls[0][0]
    assert first == "W001"
    side = folder / "W001.meta.yaml"
    text = side.read_text(encoding="utf-8")
    side.write_text(
        text.replace('"1": {twisted_group: TP1}', '"1": {twisted_group: TP1, strip_a_mm: 4}'),
        encoding="utf-8",
    )
    editor.read_harnesses()
    editor._update_head()  # a new view of W001 while its old one is counted
    held.gate.set()
    assert _counted(editor, qtbot).endswith(" · " + S.BLK_TO_FILL[1].format(n=357))
    assert [name for name, _, _ in held.calls].count("W001") == 2
    assert read_open_values(folder).values == 357


def test_finish_takes_the_harness_that_the_worker_counts(
    folder: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-40: `finish` (the tests, a shut-down) waits for the harness in the worker, keeps
    its count and counts the rest at once; the late word of the worker changes nothing."""
    held = Held(monkeypatch)
    editor = _open(folder, qtbot)
    assert held.started.wait(5)
    held.gate.set()
    assert editor._fill is not None
    editor._fill.finish()
    editor._update_head()
    assert editor.counts.text().endswith(" · " + S.BLK_TO_FILL[1].format(n=359))
    QApplication.processEvents()  # the queued word of the worker comes now
    editor._update_head()
    assert editor.counts.text().endswith(" · " + S.BLK_TO_FILL[1].format(n=359))
    assert len(held.calls) == 3


def test_a_tab_closed_while_a_harness_is_counted_waits_for_it(
    folder: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-40: the System tab closed while the worker counts a harness waits for that one
    harness and nothing comes back to the closed tab; the interval of Python is the one of
    before."""
    before = sys.getswitchinterval()
    held = Held(monkeypatch)
    editor = _open(folder, qtbot, kept=False)
    assert held.started.wait(5)
    threading.Timer(0.2, held.gate.set).start()
    editor.close()
    editor.deleteLater()
    qtbot.waitUntil(lambda: sys.getswitchinterval() == before, timeout=5000)
    for _ in range(5):
        QApplication.processEvents()
    assert len(held.calls) == 1


def test_the_progress_line_changes_only_the_head_line(
    folder: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-42: while the values are counted, the head line says how far the count is without
    the whole head refresh (`_update_head` also greys the commands, about 0.1 s on 150
    harnesses); its tooltip says where the list is, as the whole head does."""
    held = Held(monkeypatch)
    editor = _open(folder, qtbot)
    qtbot.waitUntil(lambda: bool(held.calls), timeout=5000)
    whole: list[bool] = []
    monkeypatch.setattr(editor, "_enable_for_content", lambda: whole.append(True))
    editor._fill_progress()
    assert not whole
    assert editor.counts.text().endswith(" · values to fill in: counting (0 of 3)")
    assert S.SYS_TO_FILL_TIP in editor.counts.toolTip()
    assert editor.counts.toolTip().startswith(editor.counts.text() + "\n")
    assert editor._fill is not None and editor._fill._progress == editor._fill_progress
    held.gate.set()
    _counted(editor, qtbot)
