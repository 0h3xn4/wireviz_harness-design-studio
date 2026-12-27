# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A time limit on each Graphviz `dot` call that WireViz makes (roadmap R200).

Every harness picture comes from one call: `wireviz.parse()` asks the `graphviz` package to run
`dot`, and that package waits for it with no time limit. On Windows CI a `dot` render was seen
never to return (its output pipes never closed), and then an export, a script or the Preview
waited for ever. `install()` puts `run_check` of this module in place of the one of
`graphviz.backend.execute`, which `graph.render()` and `graph.pipe()` call (`graph.pipe()` gives
the source line by line; it goes to `dot` at once). It starts `dot` as the package does (the
same command, the hidden console window on Windows), with no standard input of the program
behind it, and waits at most `limit(size)` seconds, where `size` is the size of the Graphviz
source: a usual harness gets half a minute, the largest supported one ten. Then it ends that `dot`
process, and only it, and raises `DotStopped`. It never waits for the pipes again: a pipe that
another process holds open would hang that wait too (on Windows the time limit of
`subprocess.run` waits for the pipes once more after it ended the process).

On Windows, a render whose file name `dot` cannot read (a letter outside the code page) or whose
folder is too long to start a program in gives `dot` the source on its standard input and writes
its drawing to the file (`hds.dot_names`, R217), and a failed `dot` in a folder whose name it
cannot read says so.

`src/wireviz` is not changed (rule 2): the limit is around the Graphviz call, not in WireViz. No
new kind of process is started: it is the same `dot` call (`tests/test_offline.py`)."""

from __future__ import annotations

import contextlib
import errno
import math
import os
import sys
import threading
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from hds import dot_names

# The time limit grows with the size of the Graphviz source, because the render time does, and
# faster than it (measured 2026-12-26 in the development container, one SVG of the harness of
# tools/make_large_harness.py: 2,000 wires 1.7 MB 0.9 s, 6,000 wires 4.8 MB 4.2 s, 10,000
# wires 8.0 MB 10 s, 20,000 wires 16 MB 30 s). The limit is LIMIT_S_AT_REFERENCE for the
# 16 MB source of the 20,000-wire harness of tests/test_performance.py (REQ-PERF-01, the largest
# supported harness), in proportion for other sizes, and never below FLOOR_S:
# - 600 s: about 10 times its slowest render of one picture, times 2 for the slowest runner.
#   Measured, one PNG or SVG: ubuntu-24.04 runner with Graphviz 2.43.0 27.6-28.4 s,
#   windows-2022 and windows-2025 with Graphviz 16.1.2 10.1-16.5 s, the development container
#   29.4-30.2 s. The trace row is R-DOT-02.
# - in proportion: a smaller harness draws faster per byte (above), so its margin is larger
#   still (2,000 wires: 64 s for a render of 0.9 s).
# - 30 s (R226; 60 s before): a usual harness draws in well under a second; the floor also covers
#   a slow start of `dot` (a virus scan of the program, a cold disk), pictures (`image:`) that dot
#   reads, and the first `dot` of a computer, which reads its fonts: 4.9 s on a fresh
#   windows-2022 runner, then 0.04 s (R215), so 30 s is six times that.
# A program setting, not an engineering value: it only ends a `dot` that does not answer. Every
# caller tries a stopped drawing once more by itself (the command line, Export, Export project,
# the Preview and Check), so a person waits at most twice this long for a picture that never
# comes, with no click.
LIMIT_S_AT_REFERENCE = 600.0
REFERENCE_SOURCE_BYTES = 16_000_000
FLOOR_S = 30.0
# After the end of a stopped `dot`: how long to wait for the process to go
_GRACE_S = 5.0

DOT_STOPPED = "Graphviz dot did not finish in {seconds} s and was stopped."
DOT_AGAIN = "Try again; if it happens again, see Troubleshooting in the user manual."
DOT_SECOND = "It was stopped on a second try too; see Troubleshooting in the user manual."

_lock = threading.Lock()
_installed = False

# Called with the `dot` process, its limit and its arguments of `subprocess.Popen` just before a
# stop ends that process (roadmap R215): the CI diagnostics of tests/conftest.py
# (HDS_CI_DOT_DIAG=1) write there what the hung process does. The program never sets it. An error
# in it never changes the stop.
before_stop: Callable[[Any, float, dict[str, Any]], None] | None = None


class DotStopped(RuntimeError):
    """A `dot` call did not finish within its time limit and was ended."""

    def __init__(self, seconds: float) -> None:
        self.seconds = math.ceil(seconds)  # whole seconds, as the message says them
        super().__init__(DOT_STOPPED.format(seconds=self.seconds))


def limit(source_bytes: int = 0) -> float:
    """The time limit in seconds of a `dot` call for a Graphviz source of `source_bytes`."""
    return max(FLOOR_S, LIMIT_S_AT_REFERENCE * source_bytes / REFERENCE_SOURCE_BYTES)


def source_size(cmd: Sequence[Any], kwargs: dict[str, Any]) -> int:
    """The size in bytes of the Graphviz source of a `dot` call: its input (`graph.pipe`), or the
    file named last in the command, in the folder `cwd` (`graph.render`); 0 when unknown."""
    data = kwargs.get("input")
    if data is not None:
        return len(data)
    if not cmd:
        return 0
    path = Path(kwargs.get("cwd") or ".") / os.fspath(cmd[-1])
    try:
        return path.stat().st_size if path.is_file() else 0
    except OSError:
        return 0


def stopped_text(name: str, stopped: DotStopped, tries: int = 1) -> str:
    """`W101.yml: Graphviz dot did not finish in 600 s and was stopped. Try again; ...`."""
    return f"{name}: {stopped} {DOT_AGAIN if tries < 2 else DOT_SECOND}"


def install() -> None:
    """Put the time limit on every `dot` call of the `graphviz` package (once; safe to call
    again, from any thread)."""
    global _installed
    with _lock:
        if _installed:
            return
        from graphviz.backend import execute

        execute.run_check = _run_check_of(execute)
        _installed = True


def _run_check_of(execute: Any) -> Any:
    """`run_check` of `graphviz.backend.execute`, with the time limit (`execute`: that module)."""

    def run_check(
        cmd: Sequence[Any],
        *,
        input_lines: Any = None,
        encoding: str | None = None,
        quiet: bool = False,
        **kwargs: Any,
    ) -> Any:
        if not kwargs.pop("check", True):  # as the package: check must be True
            raise NotImplementedError("check must be True or omitted")
        if encoding is not None:
            kwargs["encoding"] = encoding
        from graphviz import _compat

        kwargs.setdefault("startupinfo", _compat.get_startupinfo())
        if input_lines is not None:  # `graph.pipe()` gives the source line by line
            lines = list(input_lines)
            kwargs["input"] = lines[0][:0].join(lines) if lines else ("" if encoding else b"")
        size = source_size(cmd, kwargs)
        # Windows: a file name that dot cannot read or a folder too long to start dot in: the
        # source on its standard input, the drawing from its standard output (R217)
        piped = dot_names.PipedRender(cmd if encoding is None else [], kwargs.get("cwd"))
        if piped.piped:
            kwargs["input"], kwargs["cwd"] = piped.input, piped.cwd
        try:
            proc = _run(piped.cmd if piped.piped else cmd, kwargs, limit(size))
        except OSError as exc:
            if exc.errno == errno.ENOENT:
                raise execute.ExecutableNotFound(cmd) from exc
            raise
        piped.done(proc)
        proc.args = cmd
        if proc.returncode:
            proc.stderr = _with_folder_problem(cmd, proc.stderr)
        if not quiet and proc.stderr:
            text = proc.stderr
            if isinstance(text, bytes):
                text = text.decode(getattr(sys.stderr, "encoding", None) or "utf-8", "replace")
            sys.stderr.write(text)
            sys.stderr.flush()
        if proc.returncode:
            raise execute.CalledProcessError(proc.returncode, proc.args, proc.stdout, proc.stderr)
        return proc

    return run_check


def _with_folder_problem(cmd: Sequence[Any], err: Any) -> Any:
    """The text of a failed `dot` with the reason when Graphviz cannot read its own folder
    (R217): the Graphviz text alone does not say it."""
    note = dot_names.folder_problem(cmd[0] if cmd else None)
    if note is None:
        return err
    if isinstance(err, bytes):
        return (err or b"") + b"\n" + note.encode("utf-8")
    return (err or "") + "\n" + note


def run_limited(cmd: Sequence[str], seconds: float) -> Any:
    """Run a Graphviz command that is not a drawing (the check of `hds.gui.graphviz_check`) the
    way the drawings run: its output captured, the hidden console window on Windows, at most
    `seconds`, and no second wait for its pipes (CHKH-13: the time limit of `subprocess.run`
    waits for them again on Windows). Returns its completed process; raises `DotStopped` at the
    limit and OSError when it cannot start."""
    from graphviz import _compat

    return _run(cmd, {"capture_output": True, "startupinfo": _compat.get_startupinfo()}, seconds)


def _run(cmd: Sequence[Any], kwargs: dict[str, Any], seconds: float) -> Any:
    """Run `dot` (`cmd`, with the arguments of `subprocess.run` that the package gives) for at
    most `seconds`; return its completed process, or end it and raise `DotStopped`."""
    import subprocess

    data = kwargs.pop("input", None)
    if kwargs.pop("capture_output", False):
        kwargs["stdout"] = kwargs["stderr"] = subprocess.PIPE
    # the source comes as input (graph.pipe) or as a file (graph.render): never the standard
    # input of the program behind it (a terminal, a pipe of a test runner, none in the Workbench)
    kwargs["stdin"] = subprocess.PIPE if data is not None else subprocess.DEVNULL
    proc = subprocess.Popen(cmd, **kwargs)  # noqa: S603 - the dot command of the graphviz package
    try:
        out, err = proc.communicate(data, timeout=seconds)
    except subprocess.TimeoutExpired:
        look = before_stop
        if look is not None:
            with contextlib.suppress(Exception):
                look(proc, seconds, kwargs)
        proc.kill()  # this dot only
        try:
            proc.wait(_GRACE_S)  # the process, not its pipes: they may be held elsewhere
        except subprocess.TimeoutExpired:
            pass
        raise DotStopped(seconds) from None
    return subprocess.CompletedProcess(proc.args, proc.returncode, out, err)


__all__ = [
    "FLOOR_S",
    "LIMIT_S_AT_REFERENCE",
    "REFERENCE_SOURCE_BYTES",
    "DotStopped",
    "install",
    "limit",
    "run_limited",
    "source_size",
    "stopped_text",
]
