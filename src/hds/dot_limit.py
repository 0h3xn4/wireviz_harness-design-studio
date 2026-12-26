# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A time limit on each Graphviz `dot` call that WireViz makes (roadmap R200).

Every harness picture comes from one call: `wireviz.parse()` asks the `graphviz` package to run
`dot`, and that package waits for it with no time limit. On Windows CI a `dot` render was seen
never to return (its output pipes never closed), and then an export, a script or the Preview
waited for ever. `install()` puts `run_check` of this module in place of the one of
`graphviz.backend.execute`, which `graph.render()` and `graph.pipe()` call (`graph.pipe()` gives
the source line by line; it is given to `dot` at once). It starts `dot` as
the package does (the same command, the hidden console window on Windows), with no standard
input of the program behind it, and waits at most `limit()` seconds. Then it ends that `dot`
process, and only it, and raises `DotStopped`; it never waits for the pipes again, because a
pipe that another process holds open would hang that wait too (on Windows the time limit of
`subprocess.run` waits for the pipes once more after it ended the process).

`src/wireviz` is not changed (rule 2): the limit is around the Graphviz call, not in WireViz. No
new kind of process is started: it is the same `dot` call (`tests/test_offline.py`)."""

from __future__ import annotations

import errno
import sys
import threading
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import Any

# The longest that one `dot` call may take, in seconds: about 10 times the slowest render of the
# 20,000-wire harness of tests/test_performance.py (REQ-PERF-01, the largest supported harness).
# Measured 2026-12-26 (R200, trace row R-DOT-02), one picture (PNG or SVG): ubuntu-24.04 runner
# with Graphviz 2.43.0 27.6-28.4 s, windows-2022 and windows-2025 with Graphviz 16.1.2 10.1-16.5 s,
# the cloud development container 29.4-30.2 s; times 2 for the slowest runner (MAX_ALLOWANCE of
# the timed tests) and 10 for the margin. A program setting, not an engineering value: it only
# ends a `dot` that does not answer.
DOT_LIMIT_S = 600
# After the end of a stopped `dot`: how long to wait for the process to go
_GRACE_S = 5.0

DOT_STOPPED = "Graphviz dot did not finish in {seconds} s and was stopped."
DOT_AGAIN = "Try again; if it happens again, see Troubleshooting in the user manual."
DOT_SECOND = "It was stopped on a second try too; see Troubleshooting in the user manual."

_local = threading.local()
_lock = threading.Lock()
_installed = False


class DotStopped(RuntimeError):
    """A `dot` call did not finish within its time limit and was ended."""

    def __init__(self, seconds: float) -> None:
        self.seconds = seconds
        super().__init__(DOT_STOPPED.format(seconds=f"{seconds:g}"))


def limit() -> float:
    """The time limit of a `dot` call in this thread, in seconds."""
    seconds: float | None = getattr(_local, "seconds", None)
    return DOT_LIMIT_S if seconds is None else seconds


@contextmanager
def time_limit(seconds: float) -> Iterator[None]:
    """The `dot` calls of this thread get `seconds` as their time limit while inside."""
    before = getattr(_local, "seconds", None)
    _local.seconds = seconds
    try:
        yield
    finally:
        _local.seconds = before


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
        try:
            proc = _run(cmd, kwargs, limit())
        except OSError as exc:
            if exc.errno == errno.ENOENT:
                raise execute.ExecutableNotFound(cmd) from exc
            raise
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
        proc.kill()  # this dot only
        try:
            proc.wait(_GRACE_S)  # the process, not its pipes: they may be held elsewhere
        except subprocess.TimeoutExpired:
            pass
        raise DotStopped(seconds) from None
    return subprocess.CompletedProcess(proc.args, proc.returncode, out, err)


__all__ = [
    "DOT_LIMIT_S",
    "DotStopped",
    "install",
    "limit",
    "stopped_text",
    "time_limit",
]
