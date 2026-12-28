# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The first reading of the harnesses of a big project for the status of the System tab, in a
worker thread (roadmap R225).

When a project opens (also when the Workbench starts with a harness file of it), the System tab
reads every harness of the folder and compares them with the block diagram for the status of its
lines (`connection_list.ViewCache`, `block_verify.VerifyCache`). For a project of 150 harnesses
that took 1.3 s of the 1.8 s that the window did not answer in a Linux container, and 3.7 s on a
Windows runner. With more than `IN_WINDOW` harnesses, or more than `IN_WINDOW_BYTES` of them
(LAG4-02: a few very big harnesses), the System tab now shows the diagram at once without the
status, while a worker reads the harnesses and compares them with the diagram as it was shown;
the status follows when they are read (`done`, in the window thread), and the head says
meanwhile that the harnesses are read. Whatever needs the harnesses at once (a double-click on a
line, the pins of a block) waits for the worker (`take`), as before the worker it waited for the
reading. The worker uses the caches of the editor, which the window thread does not use while
the worker runs; it writes nothing. The views and the comparison are those of the window
thread."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal

from hds.adapter import HarnessView
from hds.block_verify import VerifyCache
from hds.blocks import Diagram
from hds.connection_list import ViewCache
from hds.gui import gc_quiet
from hds.gui.fill_count import _window_first, window_goes_first, window_in_use, window_waits

# A folder of at most this many harnesses is read at once in the window thread, as before (the
# example project has 14; reading and comparing them takes about 0.1 s).
IN_WINDOW = 20
# ... and only when their `.yml` files hold at most this many bytes in all (LAG4-02: 14 harnesses
# of 800 to 2,000 wires, 1.1 MB, held the window 1.6 s in a Linux container and 3.1 s on a
# Windows runner; reading takes about 1.4 s per MB there. The example project has 24 KB).
IN_WINDOW_BYTES = 200_000
# the reader moves what it read out of the passes of the cycle collector after this many
# harnesses (`gc_quiet.freeze_read`)
FREEZE_EVERY = 25

Key = tuple[tuple[str, int, int], ...]  # the files of the folder (`folder_key`)


@dataclass
class Read:
    """What the worker read: the files of the folder when it started (`key`), the views or why
    they cannot be read, and whether it compared them with the diagram (the comparison is in the
    `VerifyCache` then; a later `verify` of the same diagram takes it from there)."""

    key: Key
    views: list[tuple[str, HarnessView]] | None = None
    error: str | None = None
    compared: bool = False


class _Relay(QObject):
    done = Signal(int)  # the number of the reading that ended


class _Job(QRunnable):
    def __init__(
        self,
        relay: _Relay,
        number: int,
        read: Read,
        folder: Path,
        cache: ViewCache,
        verify: VerifyCache,
        diagram: Diagram | None,
    ) -> None:
        super().__init__()
        self.relay, self.number, self.read, self.folder = relay, number, read, folder
        self.cache, self.verify, self.diagram = cache, verify, diagram

    def run(self) -> None:
        read = self.read
        try:
            with _window_first():  # after the window showed the diagram (`start`)
                # between two harnesses the window goes first (LAG3-01: a tab switch soon
                # after a 400-harness project opened took 0.35-0.4 s beside the reading)
                count = sum(1 for name, _, _ in read.key if name.endswith(".yml"))
                done = [0]

                def between() -> None:
                    window_goes_first()
                    done[0] += 1
                    if done[0] % FREEZE_EVERY == 0:
                        gc_quiet.freeze_read(count)

                read.views = self.cache.load(self.folder, between=between)
                gc_quiet.freeze_read(count)
                if self.diagram is not None:
                    self.verify.verify(self.diagram, read.views)
                    read.compared = True
                    gc_quiet.freeze_read(count)
        except (OSError, ValueError) as exc:  # said as the window thread says it
            if read.views is None:
                read.error = str(exc)
        except Exception:  # noqa: BLE001 (the window thread compares again and raises it there)
            pass
        try:
            self.relay.done.emit(self.number)
        except RuntimeError:  # the System tab was closed meanwhile: nobody waits for it
            pass


class HarnessReading(QObject):
    """Reads the harnesses of a folder in a worker; `done` is called in the window thread when
    the reading ended, also when a command took it already (`take`): the status follows then."""

    def __init__(self, done: Callable[[], None], parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._done = done
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._relay = _Relay(self)
        self._relay.done.connect(self._finished, Qt.ConnectionType.QueuedConnection)
        self._read: Read | None = None
        self._number = 0  # the number of the last reading

    @property
    def reading(self) -> bool:
        """True from `start` until the harnesses are taken."""
        return self._read is not None

    def start(
        self,
        key: Key,
        folder: Path,
        cache: ViewCache,
        verify: VerifyCache,
        diagram: Diagram | None,
    ) -> None:
        """Read the harnesses of `folder` (its files are `key` now) with `cache`, and compare
        them with `diagram` with `verify` (None: not compared). The window thread uses neither
        cache until the harnesses are taken."""
        assert self._read is None
        self._read = Read(key)
        self._number += 1
        window_in_use()  # the window shows the diagram first, with the whole lock of Python
        job = _Job(self._relay, self._number, self._read, folder, cache, verify, diagram)
        self._pool.start(job)

    def take(self) -> Read | None:
        """What the worker read, after waiting for it (None: nothing is being read)."""
        read = self._read
        if read is None:
            return None
        window_waits()
        self._pool.waitForDone()
        self._read = None
        return read

    def _finished(self, number: int) -> None:
        if number == self._number:  # not a reading that a newer one replaced
            self._done()


def many_harnesses(key: Key) -> bool:
    """Whether the folder with the files `key` (`folder_key`: path, time, size) has more
    harnesses, or more bytes of harnesses, than are read at once."""
    sizes = [size for name, _, size in key if name.endswith(".yml")]
    return len(sizes) > IN_WINDOW or sum(sizes) > IN_WINDOW_BYTES
