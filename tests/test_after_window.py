# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""`hds.gui.fill_count.after_window`: a drawing in the worker waits between two lines or labels
while the main window handles an event (its paint), for at most BUSY_CAP_S of one event, and a
moment after each use of the window (LAG3-01: soon after a 400-harness project opened the window
stopped for 0.7-1.1 s while the worker drew the status)."""

from __future__ import annotations

import threading
import time
from collections.abc import Iterator

import pytest

from hds.gui import fill_count


@pytest.fixture(autouse=True)
def _window_idle() -> Iterator[None]:
    fill_count.window_waits()
    while fill_count._busy[0]:
        fill_count.window_free()
    yield
    while fill_count._busy[0]:
        fill_count.window_free()
    fill_count.window_waits()


def _waiter(stopped: threading.Event) -> tuple[threading.Event, list[bool]]:
    done, out = threading.Event(), []

    def run() -> None:
        out.append(fill_count.after_window(stopped.is_set))
        done.set()

    threading.Thread(target=run, daemon=True).start()
    return done, out


def test_the_drawing_waits_while_the_window_paints(monkeypatch: pytest.MonkeyPatch) -> None:
    """R-PERF-90: while the window handles an event the drawing waits; it goes on when the
    event is done, still wanted."""
    monkeypatch.setattr(fill_count, "BUSY_CAP_S", 60.0)
    fill_count.window_busy()
    done, out = _waiter(threading.Event())
    assert not done.wait(0.2)
    fill_count.window_free()
    assert done.wait(10), _state()
    assert out == [False]


def _state() -> str:
    """What `after_window` waits for, in the message of a failed wait (a wait of 10 s on a
    Windows runner stopped a release gate once, with no trace of the cause)."""
    now = time.monotonic()
    return (
        f"busy {fill_count._busy[0]} for {now - fill_count._busy[1]:.2f} s, "
        f"awake {now - fill_count._awake[0] if fill_count._awake[0] else 0:.2f} s, "
        f"used {now - fill_count._used_at[0]:.2f} s ago, "
        f"threads {[t.name for t in threading.enumerate()]}"
    )


def test_an_event_in_another_thread_does_not_hold_the_drawing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An event of the window that runs in another thread neither paints the window nor counts
    (and cannot race the count of the window thread): the drawing goes on at once."""
    monkeypatch.setattr(fill_count, "BUSY_CAP_S", 60.0)
    entered, leave = threading.Event(), threading.Event()

    def other() -> None:
        fill_count.window_busy()
        entered.set()
        leave.wait(10)
        fill_count.window_free()

    thread = threading.Thread(target=other, daemon=True)
    thread.start()
    try:
        assert entered.wait(10)
        assert fill_count._busy[0] == 0
        done, out = _waiter(threading.Event())
        assert done.wait(10), _state()
        assert out == [False]
    finally:
        leave.set()
        thread.join(10)
    assert fill_count._busy[0] == 0


def test_a_stop_ends_the_wait_at_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """R-PERF-90: a newer change stops the drawing also while the window paints."""
    monkeypatch.setattr(fill_count, "BUSY_CAP_S", 60.0)
    fill_count.window_busy()
    stopped = threading.Event()
    done, out = _waiter(stopped)
    assert not done.wait(0.1)
    stopped.set()
    assert done.wait(10)
    assert out == [True]


def test_a_long_event_holds_the_drawing_for_a_while_only() -> None:
    """R-PERF-90: an event that lasts (a box it opens, a wait of the window for the worker)
    holds the drawing for BUSY_CAP_S at most: the worker never waits for a window that waits
    for it."""
    fill_count.window_busy()
    done, out = _waiter(threading.Event())
    assert done.wait(fill_count.BUSY_CAP_S + 10)
    assert out == [False]


def test_a_use_of_the_window_holds_the_drawing_a_moment() -> None:
    """R-PERF-90: after a tab, a click or a drag (`window_in_use`) the drawing waits YIELD_S."""
    fill_count.window_in_use()
    done, out = _waiter(threading.Event())
    assert done.wait(fill_count.YIELD_S + 10)
    assert out == [False]
