# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The drawing of a big block diagram in a worker thread (speed audit R220, LAG-01 and LAG-10).

A change on the System tab draws the whole diagram again (`hds.block_outputs.drawing`). With
the label places and lines kept (LAG-01) that is about 0.1 s for 150 links, but a diagram of
300 to 400 links, or one with right-angle lines, still takes 1 to 10 s, and the window did not
answer meanwhile. The canvas (`BlockCanvasBase.show_diagram`) asks `DrawingJobs` for such a
drawing: it is made in a worker while the window answers, and the canvas shows it when it comes,
in the window thread. While a drawing is made, a newer request waits and replaces any older one
that waits: only the drawing of the newest state is shown, and the drawing that is being made
for an older state stops at the next line or label (`stop`, `hds.block_outputs.stopped_when`).
The worker reads the diagram and the status (immutable) and writes nothing; while it works,
Python hands its lock to the window thread after 0.2 ms (`hds.gui.fill_count`, LAG-10). The
drawing is the one `drawing` gives in the window thread, the same shapes."""

from __future__ import annotations

import threading
import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal

from hds.block_outputs import (
    ChangeMarks,
    Drawing,
    DrawingStopped,
    LinkStatus,
    drawing,
    drawing_inputs,
    stopped_when,
)
from hds.blocks import Diagram
from hds.gui.fill_count import _window_first, after_window, window_in_use, window_waits


@dataclass(frozen=True, eq=False)
class DrawingRequest:
    """What one drawing of the canvas is made of (`drawing(diagram, status, marks=marks,
    boundary=boundary)`); requests compare by identity."""

    diagram: Diagram
    status: Mapping[str, LinkStatus] | None
    marks: ChangeMarks | None
    boundary: str

    _inputs: list[tuple[Any, ...]] = field(default_factory=list, init=False, repr=False)

    def draw(self) -> Drawing:
        return drawing(self.diagram, self.status, marks=self.marks, boundary=self.boundary)

    def inputs(self) -> tuple[Any, ...]:
        """`drawing_inputs` of the diagram, worked out once."""
        if not self._inputs:
            self._inputs.append(drawing_inputs(self.diagram))
        return self._inputs[0]

    def same(self, other: DrawingRequest) -> bool:
        """Whether `other` gives the same drawing: the same status, marks, boundary and
        `drawing_inputs` (a change of the notes of a block draws nothing again, LAG3-04)."""
        if self.boundary != other.boundary or self.marks != other.marks:
            return False
        return self.status == other.status and self.inputs() == other.inputs()


class _Relay(QObject):
    done = Signal(object)  # the request that was drawn (its drawing is in `DrawingJobs._made`)


Made = list[tuple[DrawingRequest, object, float]]  # each request, its Drawing or error, seconds


STOP_WAIT_MS = 100  # the longest wait of the window for a stopped drawing to end
STOPPED = DrawingStopped()  # the result of a drawing stopped for a newer change


class _Job(QRunnable):
    def __init__(self, relay: _Relay, made: Made, request: DrawingRequest) -> None:
        super().__init__()
        self.relay, self.made, self.request = relay, made, request
        self.stop = threading.Event()

    def _wanted_no_more(self) -> bool:
        return after_window(self.stop.is_set)

    def run(self) -> None:
        start = time.perf_counter()
        try:
            # between two lines or labels the drawing lets the window paint first (LAG3-01)
            with _window_first(waits=False), stopped_when(self._wanted_no_more):
                result: object = self.request.draw()
                window_in_use()  # the window shows it next: the readers wait until it has
        except DrawingStopped:
            result = STOPPED
        except Exception as exc:  # raised again in the window thread, as before the worker
            result = exc
        self.made.append((self.request, result, time.perf_counter() - start))
        try:
            self.relay.done.emit(self.request)
        except RuntimeError:  # the canvas was closed meanwhile: nobody waits for it
            pass


class DrawingJobs(QObject):
    """Makes the drawings of the canvas one at a time in a worker; `drawn(request, drawing,
    seconds)` comes in the window thread for the newest request only."""

    drawn = Signal(object, object, float)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._relay = _Relay(self)
        self._relay.done.connect(self._done, Qt.ConnectionType.QueuedConnection)
        self._made: Made = []
        self._running: DrawingRequest | None = None
        self._job: _Job | None = None
        self._waiting: DrawingRequest | None = None

    def ask(self, request: DrawingRequest) -> None:
        """Draw `request` in the worker, after the drawing that is being made (the request that
        waited for it is dropped)."""
        if self._running is None:
            self._start(request)
        else:
            self._waiting = request

    def stop(self) -> None:
        """Stop the drawing that is being made, between two lines or labels: a newer change
        replaced its state (it took the time of the window for nothing, LAG-10). The window
        waits up to STOP_WAIT_MS for it, so that the rest of the change does not share the time
        of the window with it."""
        if self._job is not None and not self._job.stop.is_set():
            self._job.stop.set()
            self._pool.waitForDone(STOP_WAIT_MS)

    def busy(self) -> bool:
        """True while a drawing is made or waits."""
        return self._running is not None or self._waiting is not None

    def finish(self) -> None:
        """Wait until the newest drawing is made and shown (for a test, a picture of the canvas
        or a shut-down)."""
        if self._running is not None:
            window_waits()  # the worker no longer lets the window thread go first
        while self._running is not None:
            self._pool.waitForDone()
            self._done(self._running)

    def _start(self, request: DrawingRequest) -> None:
        self._running = request
        self._job = _Job(self._relay, self._made, request)
        self._pool.start(self._job)

    def _done(self, request: DrawingRequest) -> None:
        if request is not self._running:  # taken by `finish` already
            return
        found = next((m for m in self._made if m[0] is request), None)
        if found is None:  # (not made yet: cannot happen, the job says it when it is done)
            return
        self._made.remove(found)
        self._running, self._job = None, None
        if self._waiting is not None:
            waiting, self._waiting = self._waiting, None
            self._start(waiting)
            return
        _, result, seconds = found
        if result is STOPPED:  # a newer change is drawn in the window thread
            return
        if isinstance(result, BaseException):
            raise result
        self.drawn.emit(request, result, seconds)
