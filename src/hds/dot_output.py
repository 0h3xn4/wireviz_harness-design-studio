# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Whether a Graphviz `dot` that has not ended has finished its drawing (DOTSTOP-01).

On Windows a `dot` now and then writes its whole drawing and then hangs while its process exits
(in the shutdown of the Windows loader, R234), so it never ends by itself and the time limit of
`hds.dot_limit` stops it. `Watch` tells `hds.dot_limit` when such a `dot` may be ended and its
drawing used, so the drawing comes after a few seconds instead of a stop and a second try. It
says so only when all of these hold:

- the call makes one SVG or PNG (`-Tsvg`, `-Tpng`) into a file (`-O`, `-o`) or onto standard
  output, and the drawing there is complete: an SVG ends with the end of its root element, a PNG
  is a chain of whole chunks that ends with `IEND`;
- the file was written by this `dot` (not a file of an earlier run), and nothing changed in the
  drawing for `QUIET_S`;
- `dot` used no CPU time in that time (a `dot` that still works, for example on a second graph
  of the same source, uses it);
- for a file: `dot` used CPU time in the `WORK_S` before the whole drawing first showed there.
  A `dot` makes its drawing just before it writes it; a `dot` that sat idle all that time (for
  example blocked on a slow network folder) did not write the drawing that another program
  (a second export of the same harness) put at the same path (WA-02);
- `dot` wrote nothing to its error output except Graphviz warnings (an error line would make its
  exit code fail).

`hds.dot_limit` checks the whole drawing and the whole error output once more after the end of
the process, and else stops it as before. The drawing is used as `dot` wrote it: not a byte is
changed. No process is started here."""

from __future__ import annotations

import os
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

# How long a complete drawing must stay as it is, with a `dot` that uses no CPU time, before
# that `dot` is ended: a `dot` that has finished ends within milliseconds (R234: the four hung
# ones had written their drawing 30 to 60 s before they were stopped).
QUIET_S = 2.0
# CPU time that an idle `dot` may still show in QUIET_S (the clock of Windows counts in steps of
# 15.6 ms; a `dot` that works uses about QUIET_S of it)
IDLE_CPU_S = 0.1
# How far back before a whole drawing first shows in its file `dot` must have used CPU time
# (WA-02): it lays the graph out and renders it right before it writes the file
WORK_S = 2.0

FORMATS = ("svg", "png")
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PNG_END = b"\x00\x00\x00\x00IEND\xaeB`\x82"  # the empty IEND chunk with its CRC
SVG_END = b"</svg>"


def output_format(cmd: Sequence[Any]) -> str | None:
    """The format of a `dot` command that makes exactly one SVG or PNG; else None."""
    found = [str(os.fspath(a))[2:] for a in cmd[1:] if str(os.fspath(a)).startswith("-T")]
    return found[0] if len(found) == 1 and found[0] in FORMATS else None


def output_file(cmd: Sequence[Any], fmt: str, cwd: Any = None) -> Path | None:
    """The file that the `dot` command writes (`-O`: its input file name with the format added,
    as `graph.render()` asks for it; `-o FILE`); None when it writes to standard output."""
    args = [str(os.fspath(arg)) for arg in cmd[1:]]
    folder = Path(cwd or ".")
    if "-O" in args:
        return folder / f"{args[-1]}.{fmt}" if args[-1] != "-O" else None
    for i, arg in enumerate(args):
        if arg == "-o" and i + 1 < len(args):
            return folder / args[i + 1]
        if arg.startswith("-o") and len(arg) > 2:
            return folder / arg[2:]
    return None


def complete(data: bytes, fmt: str) -> bool:
    """Whether `data` is a whole drawing of `fmt` (not cut off in the middle)."""
    if fmt == "svg":
        head = data.lstrip()[:5]
        return (
            head in (b"<?xml", b"<!DOC", b"<svg ", b"<svg\n")
            and data.rstrip().endswith(SVG_END)
            and data.count(b"<svg") == data.count(SVG_END)
        )
    if fmt == "png":
        return _whole_png(data)
    return False


def _whole_png(data: bytes) -> bool:
    if not data.startswith(PNG_SIGNATURE):
        return False
    at = len(PNG_SIGNATURE)
    while at + 12 <= len(data):
        size = int.from_bytes(data[at : at + 4], "big")
        kind = data[at + 4 : at + 8]
        end = at + 12 + size
        if end > len(data):
            return False
        if kind == b"IEND":
            return end == len(data)
        at = end
    return False


def tail_done(tail: bytes, fmt: str) -> bool:
    """A quick look at the last bytes of a drawing: they could end a whole drawing of `fmt`."""
    if fmt == "svg":
        return tail.rstrip().endswith(SVG_END)
    return fmt == "png" and tail.endswith(PNG_END)


def only_warnings(err: bytes | str | None) -> bool:
    """Whether the error output of `dot` holds nothing but Graphviz warnings (then its exit code
    is 0)."""
    if not err:
        return True
    text = err.decode("utf-8", "replace") if isinstance(err, bytes) else err
    return all(line.startswith("Warning:") for line in text.splitlines() if line.strip())


def file_mark(path: Path | None) -> tuple[int, int] | None:
    """The size and change time of a file, or None when there is none."""
    if path is None:
        return None
    try:
        st = path.stat()
    except OSError:
        return None
    return (st.st_size, st.st_mtime_ns)


def cpu_seconds(proc: Any) -> float | None:
    """The CPU time (user and kernel) of the running process `proc` (a `subprocess.Popen`) so
    far, or None when it cannot be read (then no `dot` is ended early)."""
    if sys.platform == "win32":
        handle = getattr(proc, "_handle", None)
        if handle is None:
            return None
        import ctypes

        times = [ctypes.c_ulonglong() for _ in range(4)]
        ok = ctypes.windll.kernel32.GetProcessTimes(
            ctypes.c_void_p(int(handle)), *(ctypes.byref(t) for t in times)
        )
        return (times[2].value + times[3].value) / 1e7 if ok else None
    try:
        fields = Path(f"/proc/{proc.pid}/stat").read_text().rsplit(")", 1)[1].split()
        return (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")
    except (OSError, IndexError, ValueError, AttributeError):
        return None


class Watch:
    """The drawing of one `dot` call while it runs: `settled` says when its `dot` may be ended
    and the drawing used; `whole` checks the whole drawing after that end."""

    def __init__(self, fmt: str, file: Path | None) -> None:
        self.fmt = fmt
        self.file = file
        self.before = file_mark(file)  # a file of an earlier run is never taken for the drawing
        self._since: tuple[object, float, float] | None = None  # (state, time, CPU time)
        # (time, CPU time) of the looks of the last WORK_S, and whether `dot` worked just
        # before the drawing of `_since` showed (WA-02; always so for standard output)
        self._looks: list[tuple[float, float]] = []
        self._worked = file is None

    @classmethod
    def of(cls, cmd: Sequence[Any], kwargs: dict[str, Any]) -> Watch | None:
        """The watch of a `dot` call with the arguments `kwargs` of `subprocess.Popen`, or None
        when its drawing cannot be watched (another format, text output, no captured output)."""
        if any(kwargs.get(key) for key in ("encoding", "errors", "text", "universal_newlines")):
            return None
        fmt = output_format(cmd)
        if fmt is None:
            return None
        file = output_file(cmd, fmt, kwargs.get("cwd"))
        if file is None and kwargs.get("stdout") is None:
            return None  # standard output not captured: nothing to look at
        return cls(fmt, file)

    def _state(self, out: list[bytes]) -> object | None:
        """What the drawing is now, when its end looks like the end of a whole drawing."""
        if self.file is None:
            size = sum(len(chunk) for chunk in out)
            tail = b"".join(out[-2:])[-64:]
            return size if size and tail_done(tail, self.fmt) else None
        mark = file_mark(self.file)
        if mark is None or mark == self.before or not mark[0]:
            return None
        try:
            with self.file.open("rb") as fh:
                fh.seek(max(0, mark[0] - 64))
                tail = fh.read()
        except OSError:
            return None
        return mark if tail_done(tail, self.fmt) else None

    def settled(self, out: list[bytes], cpu: float | None, now: float) -> bool:
        """Whether the drawing looks whole and stayed so for QUIET_S while `dot` used no CPU
        time (`out`: the chunks of standard output so far; `cpu`: the CPU time of `dot`)."""
        state = self._state(out)
        worked = self._worked_until(cpu, now)
        if state is None or cpu is None:
            self._since = None
            return False
        if self._since is None or self._since[0] != state:
            self._since = (state, now, cpu)
            self._worked = self.file is None or worked
            return False
        _, when, cpu_then = self._since
        if cpu - cpu_then > IDLE_CPU_S:
            self._since = (state, now, cpu)  # it still works: look again from now
            self._worked = True
            return False
        return self._worked and now - when >= QUIET_S

    def _worked_until(self, cpu: float | None, now: float) -> bool:
        """Whether `dot` used CPU time in the WORK_S up to `now`: against the last look at least
        WORK_S old, else against the start of `dot` (no CPU time). Keeps the looks of WORK_S."""
        if cpu is None:
            self._looks.clear()
            return False
        old = [look for look in self._looks if look[0] <= now - WORK_S]
        then = old[-1][1] if old else 0.0
        self._looks = [look for look in self._looks if look[0] > now - WORK_S]
        if old:
            self._looks.insert(0, old[-1])
        self._looks.append((now, cpu))
        return cpu > then

    def whole(self, out: bytes) -> bool:
        """Whether the whole drawing (standard output `out`, or the file) is complete."""
        if self.file is None:
            return complete(out, self.fmt)
        if file_mark(self.file) in (None, self.before):
            return False
        try:
            return complete(self.file.read_bytes(), self.fmt)
        except OSError:
            return False


__all__ = [
    "IDLE_CPU_S",
    "QUIET_S",
    "WORK_S",
    "Watch",
    "complete",
    "cpu_seconds",
    "only_warnings",
    "output_file",
    "output_format",
]
