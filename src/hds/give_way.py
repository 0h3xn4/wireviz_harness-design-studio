# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Points in the long loops over the harnesses of a project where a worker of the Workbench can
give way to work that the person waits for (V645-S-01).

The Workbench makes Edit > Go to… ready in a worker after it read the harnesses of a big project
(`hds.gui.go_to_warm`): the pins of every device, the signals and the parts, 1.3 s for 150
harnesses and 4 s for 400 after each save. The drawing of the block diagram and the count of the
values to fill in waited for all of it (one Python worker at a time), so the lines after a drop
came 1-3 s late. Within `giving_way(hook)` each `give_way()` of the loops below calls `hook`,
which may wait there until the other work is done, or raise to call the work off. Outside of it
`give_way()` does nothing, so the command line and the rest of the Workbench run as before.

A `give_way()` stands only where the loop holds no lock and changes nothing shared: at the start
of the work on one harness, one device or one row. What the loops make does not depend on
whether or how long they waited."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar

_HOOK: ContextVar[Callable[[], None] | None] = ContextVar("hds_give_way", default=None)


@contextmanager
def giving_way(hook: Callable[[], None]) -> Iterator[None]:
    """Within this, each `give_way()` of the calling thread calls `hook`."""
    token = _HOOK.set(hook)
    try:
        yield
    finally:
        _HOOK.reset(token)


def give_way() -> None:
    """Call the hook of `giving_way`, when there is one (else nothing)."""
    hook = _HOOK.get()
    if hook is not None:
        hook()


__all__ = ["give_way", "giving_way"]
