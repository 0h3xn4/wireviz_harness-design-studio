# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Edit > Go to… made ready in a worker thread after the System tab read the harnesses of a big
project (SPD-01).

The first Go to… of a project of 400 harnesses read every harness again and worked out the pins
of every device, the signals and the parts in the window thread: the window did not answer for
4-8 s. When the System tab has read the harnesses of a folder of many (`harness_reading`, also
after a save), a worker now makes what Go to… needs (the pins of the project, the harnesses and
the rows of `GoToCache`) with the same caches that the window thread uses; Go to… then takes
them from there. The worker has the lowest priority (`fill_count.low_priority`): it starts only
when the person has not worked in the window for a moment and no other worker (the count of the
head, the drawing of the block diagram, a reader) wants to work, and it gives way to them at each
harness, device or row (`hds.give_way`, V645-S-01/02: it held the one worker lock for 1.3-4 s
after each save, and the lines after a drop and the count waited for it). Go to… does not wait
for a worker that has not started: it calls it off and makes the rows itself, as before; it
waits for one that works (the caches are held by one thread at a time), which then gives way no
more. A newer start, another project or the end of the window calls the work off at its next
point. The rows are those that Go to… makes without the worker; the worker writes nothing."""

from __future__ import annotations

import threading
from collections.abc import Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool

from hds.give_way import giving_way
from hds.gui.fill_count import CalledOff, low_priority, window_needs_low


class _Job(QRunnable):
    def __init__(self, work: Callable[[], None]) -> None:
        super().__init__()
        self.work = work
        self.off = False  # called off: it stops at its next point (it does nothing not started)
        self.working = threading.Event()
        self.done = threading.Event()

    def run(self) -> None:
        try:
            with low_priority(lambda: self.off) as give, giving_way(give):
                self.working.set()  # no other worker wants to work, and the window is quiet
                self.work()
        except CalledOff:
            pass
        except Exception:  # noqa: BLE001 (Go to… makes its rows itself and says why there)
            pass
        finally:
            self.done.set()


class GoToWarm(QObject):
    """One worker that makes Go to… ready (`start`); `wait` before Go to… reads."""

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._job: _Job | None = None

    def start(self, work: Callable[[], None]) -> None:
        """Run `work` in the worker; the job of before is called off (it stops at its next
        point; the window does not wait for it)."""
        if self._job is not None:
            self._job.off = True
        self._job = _Job(work)
        self._job.setAutoDelete(False)
        self._pool.start(self._job)

    def call_off(self) -> None:
        """The job stops at its next point (one that did not start does nothing); the window
        waits until it stopped, so that it writes nothing after this."""
        job, self._job = self._job, None
        if job is None:
            return
        job.off = True
        if job.working.is_set() and not job.done.is_set():
            with window_needs_low():  # it gives way no more: it stops at once
                job.done.wait()

    def wait(self) -> None:
        """Before Go to… reads: a job that works is waited for (what it made is in the caches),
        one that did not start is called off."""
        job, self._job = self._job, None
        if job is None:
            return
        if not job.working.is_set():
            job.off = True
        if job.working.is_set() and not job.done.is_set():
            with window_needs_low():  # it gives way to no other worker meanwhile
                job.done.wait()
        job.off = True  # taken by Go to… (one that worked is done now)

    def shut(self) -> None:
        """The window closes: call the job off and wait for the pool."""
        self.call_off()
        self._pool.waitForDone()
