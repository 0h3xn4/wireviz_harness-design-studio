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

from PySide6.QtCore import QObject, QTimer

QUIET_MS = 1000  # the window is quiet this long before the objects are moved
FROM_HARNESSES = 50  # a project of more harnesses than this (150: 84 ms a pass, 400: 170 ms)

_timer: list[QTimer] = []  # the one timer, made the first time (in the window thread)
_closing = [False]  # a project closed, and its objects wait for its editor to go
_moved = [False]  # this module moved the objects out of the passes (`gc.freeze`)


def _gone(*_args: object) -> None:
    """The editor of the closed project went: thaw and collect at the next turn of the event
    loop (not inside the destructor)."""
    QTimer.singleShot(0, _thaw_closed)


def _thaw_closed() -> None:
    """Put the objects of the closed project back into the passes and collect them, once."""
    if _closing[0]:
        _closing[0] = False
        _moved[0] = False
        gc.unfreeze()
        gc.collect()


def _freeze() -> None:
    """Move the objects out of the passes (a closed project whose editor has not gone yet is
    collected first, see `thaw_when_gone`)."""
    _thaw_closed()
    gc.freeze()
    _moved[0] = True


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
    """Put every object back into the passes at once (`gc.unfreeze`)."""
    if _timer:
        _timer[0].stop()
    _closing[0] = False
    _moved[0] = False
    gc.unfreeze()


def thaw_when_gone(editor: QObject) -> None:
    """The project of `editor` closes: once the editor is gone (`deleteLater`), its objects go
    back into the passes and are collected, once (`gc.collect`). Thawed while the editor still
    waited, a full pass was rare, and the next project's freeze kept the closed project's
    reference cycles in memory for good (CHKI-02: 20 switches between two projects of 150
    harnesses, 266 MB to 1.5 GB). Collected then, the pass goes through the closed project and
    the little of the next one that is read yet, while the next one opens."""
    if _timer:
        _timer[0].stop()
    if not _moved[0]:
        return
    _closing[0] = True
    editor.destroyed.connect(_gone)


def frozen() -> int:
    """The number of objects out of the collector's passes, 0 when this module moved none (not
    `gc.get_freeze_count()` alone: Python 3.12 also puts the immortal objects that a full pass
    meets there, which are not the project's)."""
    return gc.get_freeze_count() if _moved[0] else 0


def freeze_read(harnesses: int) -> None:
    """For the reader of the harnesses in the background (`hds.gui.harness_reading`), in its
    thread: move what it read so far out of the collector's passes (after a pass over the young
    objects, so that the garbage of the reading is not kept). A full pass while it read held the
    window 160-240 ms after a 400-harness project opened (LAG4-03). Only for a project of more
    than `FROM_HARNESSES` harnesses."""
    if harnesses <= FROM_HARNESSES:
        return
    gc.collect(1)
    gc.freeze()
    _moved[0] = True
