# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""What WireViz prints for a harness is kept for that harness, also when two threads read
harnesses at the same time (R225: the System tab reads the harnesses of a big project in a worker
while the window thread reads the open harness and the Preview draws in a thread of its own).
`contextlib.redirect_stdout` swapped `sys.stdout` for the whole program: the warning of one
harness went into the warnings of the other, and `sys.stdout` stayed a buffer. All values are
EXAMPLE data."""

from __future__ import annotations

import io
import sys
import threading
from typing import Any

import pytest

import hds.adapter as adapter
from hds.thread_output import ThreadOutput, captured

GATE_S = 20  # a held thread gives up after this long, so a broken test fails instead of hanging

HARNESS = {"connectors": {"X1": {"pincount": 1}}}


def test_two_threads_keep_the_warnings_of_their_own_harness(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """R-PERF-69: thread A starts to read its harness, thread B starts to read its own, A
    prints its warning and ends, then B prints its warning and ends: each gets its own warning
    only, and what the program prints afterwards goes where it went before."""
    real = adapter.wireviz.parse
    a_started, b_started, a_done = threading.Event(), threading.Event(), threading.Event()

    def parse(inp: Any, **kwargs: Any) -> Any:
        me = threading.current_thread().name
        if me == "A":
            a_started.set()
            b_started.wait(GATE_S)
        else:
            b_started.set()
            a_done.wait(GATE_S)
        print(f"Warning: harness of {me}")
        return real(inp, **kwargs)

    monkeypatch.setattr(adapter.wireviz, "parse", parse)
    before = io.StringIO()
    monkeypatch.setattr(sys, "stdout", before)
    got: dict[str, tuple[str, ...]] = {}

    def read() -> None:
        warnings = adapter.parse_harness_warnings(HARNESS)[1]
        got[threading.current_thread().name] = tuple(w for w in warnings if "harness of" in w)
        if threading.current_thread().name == "A":
            a_done.set()

    a = threading.Thread(target=read, name="A")
    a.start()
    assert a_started.wait(GATE_S)
    b = threading.Thread(target=read, name="B")
    b.start()
    a.join(GATE_S)
    b.join(GATE_S)
    print("after the two")
    out = sys.stdout
    assert got == {"A": ("harness of A",), "B": ("harness of B",)}
    assert out is before or (isinstance(out, ThreadOutput) and out.base is before)
    assert before.getvalue() == "after the two\n"


def test_a_block_inside_a_block_keeps_its_own_part(monkeypatch: pytest.MonkeyPatch) -> None:
    """R-PERF-69: a capture inside another one keeps what is printed inside it; the outer
    buffer goes on after it, and nothing reaches the program's output."""
    program = io.StringIO()
    monkeypatch.setattr(sys, "stdout", program)
    with captured() as outer:
        print("one")
        with captured() as inner:
            print("two")
        print("three")
    assert (outer.getvalue(), inner.getvalue()) == ("one\nthree\n", "two\n")
    assert program.getvalue() == ""


def test_without_an_output_what_is_not_kept_goes_nowhere(monkeypatch: pytest.MonkeyPatch) -> None:
    """R-PERF-69: pythonw (the Start menu entry on Windows) has no `sys.stdout`: a capture keeps
    its part, and what other threads print goes nowhere, as before."""
    monkeypatch.setattr(sys, "stdout", None)
    with captured() as buf:
        print("kept")
    print("lost")
    assert buf.getvalue() == "kept\n"
