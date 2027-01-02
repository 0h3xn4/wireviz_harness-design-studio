# SPDX-FileCopyrightText: 2027 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Batch F3 of the check of 6.45.0 in the Workbench: the Go to… warm-up and memory.

- V645-S-01: the Go to… warm-up (SPD-01) held the one worker lock for all its work (1.3 s after
  each save of a 150-harness project, 4 s with 400): the lines after a drop waited for it. It now
  has the lowest priority and gives way at each harness, device or row (`hds.give_way`): a
  drawing starts at once, and the warm-up goes on after it.
- V645-S-02 and the rest of SPD-14: the count of the values to fill in waited for it too, so the
  head said "counting" 1-3 s longer after each save; the count now goes first.
- A newer start (the next save) or another project calls the warm-up off at its next point; the
  window does not wait for the whole of it. Go to… waits for a warm-up that works, which then
  gives way no more (not for a drawing as well).
- V645-S-03: closing the project (another project, or none) drops what Go to… kept of it, and the
  rows share one path per harness and have no `__dict__` each (about 130,000 rows with 400
  harnesses); the rows are the same.

Human factors: an SE saves a harness and goes back to tidy the diagram; the old lines stayed for
1-3 s after a drop, so the block was dragged again or the drop undone. An AIT engineer glances at
the head for the open count after a save. A long day with a big project made the PC page.

The projects are copies of the flatsat example: EXAMPLE data."""

from __future__ import annotations

import gc
import shutil
import threading
import time
import weakref
from pathlib import Path
from typing import Any

import pytest

import hds.gui.go_to as go_to
from hds.connection_list import load_views
from hds.give_way import give_way
from hds.gui import fill_count
from hds.gui.fill_count import FillCount
from hds.gui.main_window import MainWindow

ROOT = Path(__file__).resolve().parents[2]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"
LONG_S = 60.0  # a stand-in warm-up that is never let go ends after this long (never in a pass)


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    return folder


class _LongWarmUp:
    """A stand-in for the work of the warm-up: it gives way at each step, as the real one does at
    each harness, until `let_go` is set."""

    def __init__(self) -> None:
        self.let_go = threading.Event()
        self.steps = 0
        self.ended = False

    def __call__(self) -> None:
        while not self.let_go.wait(0.001):
            give_way()
            self.steps += 1
            if self.steps > LONG_S * 1000:
                return
        self.ended = True


def _quiet_project(window: MainWindow, folder: Path, qtbot: Any) -> None:
    """The project open, its status and count done, and no worker busy."""
    assert window.open_project(folder)
    editor = window.system.editor
    assert editor is not None
    qtbot.waitUntil(
        lambda: not editor.reading_harnesses() and editor.verification is not None, timeout=30000
    )
    job = window._go_to_warm._job
    if job is not None:
        qtbot.waitUntil(job.done.is_set, timeout=30000)
    fill_count.window_waits()


def _working(window: MainWindow, work: Any, qtbot: Any) -> Any:
    window._go_to_warm.start(work)
    job = window._go_to_warm._job
    assert job is not None
    fill_count.window_waits()  # the person does nothing in the window
    qtbot.waitUntil(job.working.is_set, timeout=30000)
    return job


def test_a_drawing_does_not_wait_for_the_go_to_warm_up(
    window: MainWindow, flatsat: Path, qtbot: Any
) -> None:
    _quiet_project(window, flatsat, qtbot)
    work = _LongWarmUp()
    job = _working(window, work, qtbot)
    drawn = threading.Event()

    def drawing() -> None:
        with fill_count._window_first(waits=False):  # as the drawing of the block diagram
            drawn.set()

    thread = threading.Thread(target=drawing)
    thread.start()
    try:
        assert drawn.wait(10), "the drawing waited for the warm-up"
        assert not job.done.is_set()  # the warm-up is still there
    finally:
        work.let_go.set()
        thread.join(30)
    qtbot.waitUntil(job.done.is_set, timeout=30000)
    assert work.ended  # it went on after the drawing and did all its work


def test_the_count_of_the_head_does_not_wait_for_the_go_to_warm_up(
    window: MainWindow, flatsat: Path, qtbot: Any
) -> None:
    _quiet_project(window, flatsat, qtbot)
    work = _LongWarmUp()
    job = _working(window, work, qtbot)
    done: list[int] = []
    count = FillCount(lambda: done.append(1), window)
    views = load_views(flatsat)
    try:
        assert count.total(views, lambda _kind: None, ("key",)) is None  # counted in the worker
        qtbot.waitUntil(lambda: bool(done), timeout=20000)
        assert not job.done.is_set()
        assert count.total(views, lambda _kind: None, ("key",)) is not None
    finally:
        work.let_go.set()
        count.wait()
    qtbot.waitUntil(job.done.is_set, timeout=30000)


def test_the_warm_up_starts_after_the_count(window: MainWindow, flatsat: Path, qtbot: Any) -> None:
    """A warm-up that did not start yet starts only once no other worker wants to work."""
    _quiet_project(window, flatsat, qtbot)
    hold = threading.Event()
    held = threading.Event()

    def other() -> None:
        with fill_count._window_first(waits=False):
            held.set()
            hold.wait(LONG_S)

    thread = threading.Thread(target=other)
    thread.start()
    assert held.wait(10)
    ran = threading.Event()
    window._go_to_warm.start(ran.set)
    job = window._go_to_warm._job
    assert job is not None
    try:
        assert not ran.wait(0.3)  # the other worker works: the warm-up waits
        assert not job.working.is_set()
    finally:
        hold.set()
        thread.join(30)
    fill_count.window_waits()
    assert ran.wait(20)
    qtbot.waitUntil(job.done.is_set, timeout=30000)


def test_a_newer_start_calls_the_warm_up_off_at_its_next_point(
    window: MainWindow, flatsat: Path, qtbot: Any
) -> None:
    _quiet_project(window, flatsat, qtbot)
    first = _LongWarmUp()
    job = _working(window, first, qtbot)
    second = threading.Event()
    asked = time.monotonic()
    window._go_to_warm.start(second.set)  # the next save: the window does not wait
    try:
        assert time.monotonic() - asked < 5, "the window waited for the warm-up of before"
        assert job.done.wait(10), "the first warm-up went on"
        assert not first.ended
        fill_count.window_waits()
        assert second.wait(20)
    finally:
        first.let_go.set()


def test_go_to_waits_for_the_warm_up_but_not_for_a_drawing(
    window: MainWindow, flatsat: Path, qtbot: Any
) -> None:
    _quiet_project(window, flatsat, qtbot)
    steps = 200
    made: list[int] = []

    hold = threading.Event()
    held = threading.Event()

    def work() -> None:
        while not held.wait(0.001):  # until the drawing came: it gives way to it here
            give_way()
        for _ in range(steps):
            give_way()
            made.append(1)

    window._go_to_warm.start(work)
    job = window._go_to_warm._job
    assert job is not None
    fill_count.window_waits()
    qtbot.waitUntil(job.working.is_set, timeout=30000)

    def drawing() -> None:
        with fill_count._window_first(waits=False):
            held.set()  # the warm-up gave way to the drawing and waits for it
            hold.wait(LONG_S)

    thread = threading.Thread(target=drawing)
    thread.start()
    try:
        assert held.wait(10)
        window._go_to_warm.wait()  # Go to… opens: the warm-up ends without the drawing
        assert job.done.is_set()
        assert len(made) == steps
        assert not hold.is_set()
    finally:
        hold.set()
        thread.join(30)


def test_closing_the_project_drops_what_go_to_kept(
    window: MainWindow, flatsat: Path, tmp_path: Path, qtbot: Any
) -> None:
    _quiet_project(window, flatsat, qtbot)
    folder, rows = window.go_to_index()
    assert folder is not None and rows
    kept = window._go_to_cache._pins
    assert kept is not None
    pins = weakref.ref(kept[0])
    del kept, rows
    other = tmp_path / "other"
    other.mkdir()
    assert window.open_project(other)  # another project (with no block diagram)
    assert window._go_to_cache._folder is None
    assert window._go_to_cache._known == {}
    assert window._go_to_cache._pins is None

    def gone() -> bool:  # once Qt deleted the editor of before (it kept the pins as well)
        gc.collect()
        return pins() is None

    qtbot.waitUntil(gone, timeout=10000)


def test_go_to_rows_share_one_path_per_harness_and_are_small(
    window: MainWindow, flatsat: Path, qtbot: Any
) -> None:
    _quiet_project(window, flatsat, qtbot)
    folder, rows = window.go_to_index()
    assert folder is not None
    harnesses = {t.path for t in rows if t.path is not None}
    # one for the harness and connector rows, one each for the pin, signal and part rows
    assert len({id(t.path) for t in rows if t.path is not None}) <= 4 * len(harnesses)
    assert not hasattr(rows[0], "__dict__")
    window._go_to_cache = go_to.GoToCache()
    assert window.go_to_index()[1] == rows  # the same rows, read again
