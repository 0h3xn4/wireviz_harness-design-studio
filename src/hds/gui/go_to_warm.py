# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Edit > Go to… made ready in a worker thread after the System tab read the harnesses of a big
project (SPD-01).

The first Go to… of a project of 400 harnesses read every harness again and worked out the pins
of every device, the signals and the parts in the window thread: the window did not answer for
4-8 s. When the System tab has read the harnesses of a folder of many (`harness_reading`, also
after a save), a worker now makes what Go to… needs (the pins of the project, the harnesses and
the rows of `GoToCache`) with the same caches that the window thread uses; Go to… then takes
them from there. The worker starts only when the person has not worked in the window for a
moment and lets the window go first between two harnesses (`fill_count`). Go to… does not wait
for a worker that has not started: it calls it off and makes the rows itself, as before; it
waits for one that works (the caches are held by one thread at a time). The rows are those that
Go to… makes without the worker; the worker writes nothing."""

from __future__ import annotations

import threading
from collections.abc import Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool

from hds.gui.fill_count import _window_first, window_waits


class _Job(QRunnable):
    def __init__(self, work: Callable[[], None]) -> None:
        super().__init__()
        self.work = work
        self.off = False  # called off: it does nothing when it starts
        self.working = threading.Event()
        self.done = threading.Event()

    def run(self) -> None:
        try:
            if not self.off:
                with _window_first():  # after the window showed the status
                    if not self.off:
                        self.working.set()
                        self.work()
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
        """Run `work` in the worker (a job that did not start yet is called off)."""
        self.call_off()
        self._job = _Job(work)
        self._job.setAutoDelete(False)
        self._pool.start(self._job)

    def call_off(self) -> None:
        """A job that did not start does nothing; wait for one that works."""
        job, self._job = self._job, None
        if job is None:
            return
        job.off = True
        if job.working.is_set() and not job.done.is_set():
            window_waits()  # it lets the window go first no more
            job.done.wait()

    def wait(self) -> None:
        """Before Go to… reads: as `call_off` (what the job made is in the caches)."""
        self.call_off()

    def shut(self) -> None:
        """The window closes: call off what did not start and wait for the rest."""
        self.call_off()
        window_waits()
        self._pool.waitForDone()
