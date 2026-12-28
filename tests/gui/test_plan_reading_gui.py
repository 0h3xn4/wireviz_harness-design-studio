# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The written test results of the plans for the System tab head are read in a worker thread
when there are many (LAG-04: opening a project of 150 harnesses with plans spent about half of
its 8-12 s reading them in the window thread). The window answers while a plan is read, the head
says that the plans are read until the last one is, then shows what the window thread read
before; a few plans are read at once as before; a plan saved while it is read is read again; one
worker at a time does its Python work. All values are EXAMPLE data."""

from __future__ import annotations

import shutil
import threading
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

import hds.gui.fill_count as fc
import hds.gui.plan_reading as pr
from hds.adapter import load_harness
from hds.connection_list import load_views
from hds.gui import strings as S
from hds.gui.block_editor import BlockEditor
from hds.ods import plan_results, results_head, results_summary, write_plan

PROJECT = Path(__file__).resolve().parents[2] / "src" / "hds" / "examples" / "project"
GATE_S = 20  # a held reading gives up after this long, so a broken test fails instead of hanging


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    """The example project with the plan of each harness exported next to it."""
    out = tmp_path / "project"
    shutil.copytree(PROJECT, out)
    for yml in sorted(out.glob("*.yml")):
        write_plan(load_harness(yml, config_dir=out / "config"), yml.with_suffix(".ods"))
    return out


class Held:
    """`plan_results` of `hds.gui.plan_reading` held on a gate: each call says in which thread
    it ran and waits until the test opens the gate (or `GATE_S` passed)."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.real = pr.plan_results
        self.gate = threading.Event()
        self.started = threading.Event()
        self.calls: list[tuple[str, threading.Thread]] = []
        monkeypatch.setattr(pr, "plan_results", self)

    def __call__(self, view: Any, folder: Any, config: Any = None) -> Any:
        self.calls.append((view.name, threading.current_thread()))
        self.started.set()
        self.gate.wait(GATE_S)
        return self.real(view, folder, config)


def _open(folder: Path, qtbot: Any) -> BlockEditor:
    editor = BlockEditor(folder, lock_files=False)
    qtbot.addWidget(editor)
    editor.load()
    editor.show()
    editor.show_model.setCurrentIndex(editor.show_model.findData(""))
    QApplication.processEvents()
    return editor


def _expected(folder: Path) -> tuple[str, str]:
    """The head and the tooltip line of the plans of `folder`, read here at once."""
    results = [plan_results(v, folder) for _, v in load_views(folder)]
    return results_head(results), results_summary(results)


def _read(editor: BlockEditor, qtbot: Any) -> str:
    qtbot.waitUntil(
        lambda: (
            "Tests: " in editor.counts.text()
            and S.SYS_TESTS_READING_HEAD not in editor.counts.text()
        ),
        timeout=20000,
    )
    return str(editor.counts.text())


def test_many_plans_are_read_beside_the_window(
    folder: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-51: with more plans to read than `IN_WINDOW`, the System tab shows at once and the
    plans are read in another thread while the window goes on with its events; the head says
    that the plans are read (the tooltip how far), never a count of part of them, then shows
    what the window thread read before."""
    monkeypatch.setattr(pr, "IN_WINDOW", 0)
    held = Held(monkeypatch)
    editor = _open(folder, qtbot)
    qtbot.waitUntil(lambda: bool(held.calls), timeout=5000)  # the first plan is being read
    fired: list[bool] = []
    QTimer.singleShot(0, lambda: fired.append(True))
    qtbot.waitUntil(lambda: bool(fired), timeout=2000)  # the window is not held by the reading
    assert held.calls[0][1] is not threading.main_thread()
    assert " · " + S.SYS_TESTS_READING_HEAD in editor.counts.text()
    assert S.SYS_TESTS_READING.format(k=0, n=3) in editor.counts.toolTip()
    assert editor.status is not None  # the status of the links is there already
    held.gate.set()
    head, line = _expected(folder)
    assert " · " + head + " · " in _read(editor, qtbot) + " · "
    assert line in editor.counts.toolTip()
    assert sorted(name for name, _ in held.calls) == ["W001", "W002", "W003"]
    assert all(thread is not threading.main_thread() for _, thread in held.calls)


def test_a_few_plans_are_read_at_once_as_before(
    folder: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-51: with at most `IN_WINDOW` plans to read (a small project, a plan saved since),
    they are read at once in the window thread: the head shows the results when the tab shows."""
    assert pr.IN_WINDOW >= 14  # the example project of the Workbench has 14 harnesses
    held = Held(monkeypatch)
    held.gate.set()
    editor = _open(folder, qtbot)
    head, line = _expected(folder)
    assert " · " + head + " · " in editor.counts.text() + " · "
    assert line in editor.counts.toolTip()
    assert all(thread is threading.main_thread() for _, thread in held.calls)
    # nothing changed: nothing is read again
    held.calls.clear()
    editor.read_harnesses(force=True)
    assert editor.tests_head == head and held.calls == []


def test_a_plan_saved_while_it_is_read_is_read_again(
    folder: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-51: the reading of a plan that was saved again while the worker read it is not
    kept for the new file: the plan is read again, and the head shows the new results."""
    monkeypatch.setattr(pr, "IN_WINDOW", 0)
    held = Held(monkeypatch)
    editor = _open(folder, qtbot)
    qtbot.waitUntil(lambda: bool(held.calls), timeout=5000)
    assert held.calls[0][0] == "W001"
    (folder / "W001.ods").unlink()  # the plan of W001 goes while it is read
    editor.read_harnesses()
    held.gate.set()
    head, line = _expected(folder)
    assert "not exported" in line
    assert " · " + head + " · " in _read(editor, qtbot) + " · "
    assert line in editor.counts.toolTip()
    assert [name for name, _ in held.calls].count("W001") == 2


def test_finish_takes_the_plan_that_the_worker_reads(
    folder: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-51: `finish` (the tests, a shut-down) waits for the plan in the worker and reads
    the rest at once; a plan that cannot be read raises in the window thread, as before."""
    monkeypatch.setattr(pr, "IN_WINDOW", 0)
    held = Held(monkeypatch)
    editor = _open(folder, qtbot)
    assert held.started.wait(5)
    held.gate.set()
    assert editor._plans is not None
    editor._plans.finish()
    editor.read_harnesses(force=True)
    assert editor.tests_head == _expected(folder)[0]
    assert len(held.calls) == 3

    def broken(view: Any, folder: Any, config: Any = None) -> Any:
        raise ValueError(f"{view.name}: EXAMPLE broken plan")

    monkeypatch.setattr(pr, "plan_results", broken)
    reading = pr.PlanReading(lambda: None)
    views = load_views(folder)
    assert reading.results(views, folder, lambda _kind: None) is None
    with pytest.raises(ValueError, match="EXAMPLE broken plan"):
        reading.finish()


def test_one_worker_at_a_time_does_its_python_work(
    folder: Path, qtbot: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-51: the reading of a plan and the count of the values to fill in never run at the
    same time in their workers (two workers at once took Python from the window thread twice as
    often): while a plan is held in its worker, no count goes on; both end."""
    monkeypatch.setattr(pr, "IN_WINDOW", 0)
    held = Held(monkeypatch)
    running: list[str] = []
    overlaps: list[list[str]] = []
    real_plan, real_count = held.real, fc.count_values_apart

    def plan(view: Any, folder: Any, config: Any = None) -> Any:
        running.append("plan")
        overlaps.append(list(running))
        try:
            held.calls.append((view.name, threading.current_thread()))
            held.started.set()
            held.gate.wait(GATE_S)
            return real_plan(view, folder, config)
        finally:
            running.remove("plan")

    def count(view: Any) -> tuple[int, int]:
        running.append("count")
        overlaps.append(list(running))
        try:
            return real_count(view)
        finally:
            running.remove("count")

    monkeypatch.setattr(pr, "plan_results", plan)
    monkeypatch.setattr(fc, "count_values_apart", count)
    editor = _open(folder, qtbot)
    assert held.started.wait(5)
    for _ in range(20):
        QApplication.processEvents()
        threading.Event().wait(0.01)
    assert running == ["plan"]  # the count waits for the plan in the worker
    held.gate.set()
    _read(editor, qtbot)
    qtbot.waitUntil(
        lambda: (
            "values to fill in" in editor.counts.text() and "counting" not in editor.counts.text()
        ),
        timeout=20000,
    )
    assert all(len(now) == 1 for now in overlaps), overlaps
    assert overlaps.count(["plan"]) == 3 and overlaps.count(["count"]) == 3
