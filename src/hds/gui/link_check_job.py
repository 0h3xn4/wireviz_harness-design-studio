# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The check of the harnesses for Pins of a link in a worker thread (CHKH-11).

While Pins of IF-5… is open, the window reads the pins again when a harness of the folder was
saved. The check behind it (`hds.link_pins.LinkCheck`: the device pins of every harness and the
check of the whole project against the diagram) took about 1 s on 150 harnesses, in the window
thread, after every save: keys typed in that second landed late. `LinkCheckJobs` makes it in a
worker and gives it back in the window thread with the state of the harnesses that it was made
for, so the caller keeps it only while that state is still the one of now. The check reads the
diagram (immutable) and the read-only views of the harnesses that it is given; it writes
nothing."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal

from hds.adapter import HarnessView
from hds.blocks import Diagram
from hds.link_pins import LinkCheck


class _Relay(QObject):
    done = Signal(object, object)  # the key, the LinkCheck or the exception that stopped it


class _Job(QRunnable):
    def __init__(
        self,
        relay: _Relay,
        key: object,
        diagram: Diagram,
        folder: Path | None,
        error: str | None,
        views: tuple[tuple[str, HarnessView], ...],
    ) -> None:
        super().__init__()
        self.relay, self.key = relay, key
        self.diagram, self.folder, self.error, self.views = diagram, folder, error, views

    def run(self) -> None:
        try:
            result: object = LinkCheck.of(self.diagram, self.folder, self.error, self.views)
        except Exception as exc:  # the caller checks in the window thread and says why
            result = exc
        try:
            self.relay.done.emit(self.key, result)
        except RuntimeError:  # the editor was closed meanwhile: nobody waits for it
            pass


class LinkCheckJobs(QObject):
    """Makes `LinkCheck`s one at a time in a worker; `done(key, check or exception)` comes in
    the window thread."""

    done = Signal(object, object)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._relay = _Relay(self)
        self._relay.done.connect(self._done, Qt.ConnectionType.QueuedConnection)
        self._waiting: list[object] = []  # the keys of the checks not given back yet

    def running(self, key: object) -> bool:
        return key in self._waiting

    def start(
        self,
        key: object,
        diagram: Diagram,
        folder: Path | None,
        error: str | None,
        views: Sequence[tuple[str, HarnessView]],
    ) -> None:
        """Make the check of `views` for `key`, unless one for it is on its way."""
        if self.running(key):
            return
        self._waiting.append(key)
        self._pool.start(_Job(self._relay, key, diagram, folder, error, tuple(views)))

    def _done(self, key: object, result: object) -> None:
        if key in self._waiting:
            self._waiting.remove(key)
        self.done.emit(key, result)

    def wait(self) -> None:
        """Wait for the checks on their way (the tests; the end of the program)."""
        self._pool.waitForDone()
