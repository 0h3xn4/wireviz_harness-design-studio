# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""What one thread prints, kept apart from what the other threads print (WireViz prints its
warnings).

`contextlib.redirect_stdout` swaps `sys.stdout` for the whole program: while the Workbench reads
the harnesses of a big project in a worker (R225), the window thread reads the open harness and
the Preview draws in a thread of its own, and a warning of one harness went into the warnings of
another, or `sys.stdout` stayed a buffer after the two swaps ended in the wrong order. `captured`
keeps what the calling thread prints in a buffer of its own and passes everything else on."""

from __future__ import annotations

import io
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from typing import TextIO


class ThreadOutput(io.TextIOBase):
    """`sys.stdout` that keeps what each capturing thread prints and passes the rest on (to
    nowhere when there was no `sys.stdout`: pythonw, the Start menu entry, has none)."""

    def __init__(self, base: TextIO | None) -> None:
        super().__init__()
        self.base = base
        self.buffers: dict[int, io.StringIO] = {}

    def write(self, s: str) -> int:
        buf = self.buffers.get(threading.get_ident())
        if buf is not None:
            return buf.write(s)
        return len(s) if self.base is None else self.base.write(s)

    def flush(self) -> None:
        if self.base is not None:
            self.base.flush()


_lock = threading.Lock()


def _output() -> ThreadOutput:
    """`sys.stdout`, made a `ThreadOutput` the first time (call it with `_lock` held)."""
    out = sys.stdout
    if not isinstance(out, ThreadOutput):
        out = ThreadOutput(out)
        sys.stdout = out
    return out


def capture() -> tuple[ThreadOutput, io.StringIO]:
    """Start keeping what this thread prints: the output, to take the buffer from again
    (`buffers.pop(threading.get_ident(), None)`), and the buffer."""
    with _lock:
        out = _output()
        buf = out.buffers[threading.get_ident()] = io.StringIO()
        return out, buf


@contextmanager
def captured() -> Iterator[io.StringIO]:
    """What this thread prints inside the block, in the buffer given; after the block the thread
    prints where it printed before (into the buffer of an outer block, or on)."""
    me = threading.get_ident()
    with _lock:
        out = _output()
        outer = out.buffers.get(me)
        buf = out.buffers[me] = io.StringIO()
    try:
        yield buf
    finally:
        if outer is None:
            out.buffers.pop(me, None)
        else:
            out.buffers[me] = outer
