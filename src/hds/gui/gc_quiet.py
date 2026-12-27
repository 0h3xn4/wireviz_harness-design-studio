# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Python's cycle collector and the data of a big project (LAG2-05, roadmap R225).

Python collects reference cycles in generations; now and then a collection goes through every
object that it tracks, in whichever thread allocates at that moment, and holds the lock of the
interpreter meanwhile. With the views, plans and drawings of a project of 400 harnesses (about
670,000 objects) such a pass took 160-220 ms, mostly started by the readers in the background,
and the window stopped with it (the "190 ms pause" after an Enter on Windows). The data of an open
project lives as long as the project: once the window has been quiet for `QUIET_MS` after the
System tab of a big project changed its head (the harnesses, plans or counts are in), the objects
that exist then are moved out of the collector's passes (`gc.freeze`), so a later full pass looks
only at what came after. When the project closes they go back (`gc.unfreeze`) and are collected
as before. Only for a project of more than `FROM_HARNESSES` harnesses; nothing else changes."""

from __future__ import annotations

import gc

from PySide6.QtCore import QTimer

QUIET_MS = 1000  # the window is quiet this long before the objects are moved
FROM_HARNESSES = 50  # a project of more harnesses than this (150: 84 ms a pass, 400: 170 ms)

_timer: list[QTimer] = []  # the one timer, made the first time (in the window thread)


def _freeze() -> None:
    gc.freeze()


def freeze_soon(harnesses: int) -> None:
    """The System tab of a project of `harnesses` harnesses changed its head: move the objects
    out of the collector's passes once the window has been quiet for `QUIET_MS`."""
    if harnesses <= FROM_HARNESSES:
        return
    if not _timer:
        timer = QTimer()
        timer.setSingleShot(True)
        timer.setInterval(QUIET_MS)
        timer.timeout.connect(_freeze)
        _timer.append(timer)
    _timer[0].start()  # again from now: the person still works, or a reader still reads


def thaw() -> None:
    """The project closes: its objects are collected as before (`gc.unfreeze`)."""
    if _timer:
        _timer[0].stop()
    gc.unfreeze()


def frozen() -> int:
    """The number of objects out of the collector's passes."""
    return gc.get_freeze_count()
