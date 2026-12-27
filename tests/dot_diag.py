# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""What a hung Graphviz `dot` does, written just before `hds.dot_limit` stops it (roadmap R215).

On Windows CI a `dot` render of a small harness now and then does not finish (about one full
windows-2022 suite in 16); since R200 it is stopped after the 60 s floor, but nobody has seen
inside the hung process. With `HDS_CI_DOT_DIAG=1` (set in the Windows jobs of
.github/workflows/ci.yml) tests/conftest.py puts `report` on `dot_limit.before_stop`. For a real
`dot` (not the Python stand-ins of the tests) it writes one text file into `HDS_CI_DOT_DIAG_DIR`
(default: `$RUNNER_TEMP/dot-diag`), which the CI job prints at its end, and the test report gets
it as a section. It tells apart the candidates of R215:

- dot still alive, or gone while its pipes stay open (then: which processes of this worker hold
  them);
- spinning (CPU time grows) or waiting (its threads, their wait reasons and native stacks from
  the Windows debugger `cdb`, if the runner has it);
- crashed and held by Windows Error Reporting (WerFault processes, the Application event log);
- a font cache lock (the fontconfig cache folder, the Windows font cache services);
- what dot wrote so far, and the files in its working folder.

Test code only: the program never sets the hook, and nothing here goes to the network (`cdb` gets
the local Graphviz folder as its only symbol path)."""

from __future__ import annotations

import contextlib
import ctypes
import datetime
import functools
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from collections.abc import Callable, Sequence
from pathlib import Path, PureWindowsPath
from typing import Any

ENV_ON = "HDS_CI_DOT_DIAG"
ENV_DIR = "HDS_CI_DOT_DIAG_DIR"

# How long each outside tool may take; they run side by side, so the whole report takes about
# TOOL_S + CPU_SAMPLE_S. With the 60 s floor it stays below faulthandler_timeout (110 s) and the
# pytest timeout (120 s), so the report is written before pytest ends the worker.
TOOL_S = 40.0
CPU_SAMPLE_S = 2.0

# the files written in this process, for the report section of the current test
written: list[Path] = []

PS_SCRIPT = Path(__file__).with_name("dot_diag.ps1")


def enabled(environ: dict[str, str] | os._Environ[str] = os.environ) -> bool:
    """Whether the CI diagnostics are on."""
    return environ.get(ENV_ON) == "1"


def out_dir(environ: dict[str, str] | os._Environ[str] = os.environ) -> Path:
    """The folder of the reports."""
    if environ.get(ENV_DIR):
        return Path(environ[ENV_DIR])
    base = environ.get("RUNNER_TEMP") or tempfile.gettempdir()
    return Path(base) / "dot-diag"


def is_real_dot(cmd: Sequence[Any]) -> bool:
    """The command starts Graphviz `dot` itself (the stand-ins of the tests start Python)."""
    if not cmd:
        return False
    name = PureWindowsPath(os.fspath(cmd[0])).name.lower()  # also splits at /
    return name in ("dot", "dot.exe")


def cpu_seconds(proc: Any) -> float | None:
    """The CPU time (user + kernel) of the process so far, or None when unknown."""
    if sys.platform == "win32":
        handle = getattr(proc, "_handle", None)
        if handle is None:
            return None
        ft = [ctypes.c_ulonglong() for _ in range(4)]
        ok = ctypes.windll.kernel32.GetProcessTimes(  # type: ignore[attr-defined]
            ctypes.c_void_p(int(handle)), *(ctypes.byref(x) for x in ft)
        )
        return (ft[2].value + ft[3].value) / 1e7 if ok else None
    try:
        fields = Path(f"/proc/{proc.pid}/stat").read_text().rsplit(")", 1)[1].split()
        return (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")
    except (OSError, IndexError, ValueError):
        return None


def _bytes_so_far(proc: Any) -> str:
    """What `communicate` has read from dot's output pipes so far."""
    parts = []
    for name in ("stdout", "stderr"):
        buff = getattr(proc, f"_{name}_buff", None)  # Windows: the reader threads
        if buff is None:
            fileobj = getattr(proc, name, None)
            buff = getattr(proc, "_fileobj2output", {}).get(fileobj)  # POSIX
        size = sum(len(b) for b in buff) if buff is not None else None
        tail = b"".join(buff)[-400:] if name == "stderr" and buff else b""
        parts.append(f"{name}: {size} bytes" + (f", ends with {tail!r}" if tail else ""))
    return "; ".join(parts)


def _folder(cwd: Any) -> str:
    folder = Path(cwd or ".")
    now = time.time()
    try:
        rows = [
            f"  {f.name}  {f.stat().st_size} B  {now - f.stat().st_mtime:.1f} s old"
            for f in sorted(folder.iterdir())
            if f.is_file()
        ]
    except OSError as error:
        rows = [f"  cannot list: {error}"]
    return f"{folder}:\n" + "\n".join(rows[:40])


def _python_threads() -> str:
    names = {t.ident: t.name for t in threading.enumerate()}
    out = []
    for ident, frame in sys._current_frames().items():
        out.append(f"-- thread {names.get(ident, '?')} ({ident})")
        out.append("".join(traceback.format_stack(frame, limit=12)))
    return "\n".join(out)


def _cdb() -> str | None:
    """The 64-bit Windows debugger of the runner's Windows SDK, if there is one."""
    for root in (r"C:\Program Files (x86)\Windows Kits\10\Debuggers\x64",
                 r"C:\Program Files\Windows Kits\10\Debuggers\x64"):  # fmt: skip
        path = Path(root) / "cdb.exe"
        if path.is_file():
            return str(path)
    return shutil.which("cdb")


class _Job:
    """An outside tool whose output goes to a file, so that a tool that runs out of time still
    gives what it wrote so far (PowerShell on a busy runner)."""

    def __init__(self, cmd: list[str]) -> None:
        self.out = tempfile.TemporaryFile()  # noqa: SIM115 - closed in finish()
        self.proc = subprocess.Popen(  # noqa: S603 - CI diagnostics, local tools only
            cmd, stdin=subprocess.DEVNULL, stdout=self.out, stderr=subprocess.STDOUT
        )
        self.start = time.monotonic()

    def finish(self, until: float) -> str:
        note = ""
        try:
            self.proc.wait(timeout=max(1.0, until - time.monotonic()))
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
            note = "\n(no end in time; ended here)"
        self.out.seek(0)
        text = self.out.read().decode("utf-8", "replace")
        self.out.close()
        return f"{text.rstrip()}{note}\n(took {time.monotonic() - self.start:.1f} s)"


def _start(cmd: list[str]) -> _Job | str:
    try:
        return _Job(cmd)
    except OSError as error:
        return f"cannot start {cmd[0]}: {error}"


def _finish(job: _Job | str, until: float) -> str:
    return job if isinstance(job, str) else job.finish(until)


def _tool_jobs(pid: int, alive: bool, dot: str) -> dict[str, _Job | str]:
    """The outside tools, started side by side."""
    jobs: dict[str, _Job | str] = {}
    if sys.platform == "win32":
        jobs["Windows (PowerShell)"] = _start(
            ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-File", str(PS_SCRIPT), "-DotPid", str(pid), "-Worker", str(os.getpid())]
        )  # fmt: skip
        cdb = _cdb()
        if not alive:
            jobs["native stacks (cdb)"] = "dot is gone: no stacks"
        elif cdb is None:
            jobs["native stacks (cdb)"] = "no cdb.exe on this runner"
        else:
            found = shutil.which(dot)  # its folder is the only symbol path: no symbol server
            symbols = str(Path(found).parent) if found else "."
            jobs["native stacks (cdb)"] = _start(
                [cdb, "-pv", "-p", str(pid), "-y", symbols, "-c", "~*kn 40; q"]
            )
    else:
        jobs["processes (ps)"] = _start(
            ["ps", "-eo", "pid,ppid,stat,wchan:32,etime,time,args", "--sort=start_time"]
        )
        if alive and shutil.which("gdb"):
            jobs["native stacks (gdb)"] = _start(
                ["gdb", "-p", str(pid), "-batch", "-ex", "thread apply all bt 30"]
            )
    return jobs


def _linux_tasks(pid: int) -> str:
    rows = []
    for task in sorted(Path(f"/proc/{pid}/task").glob("*")):
        with contextlib.suppress(OSError):
            state = (task / "stat").read_text().rsplit(")", 1)[1].split()[0]
            rows.append(f"  task {task.name}: state {state}, wchan {(task / 'wchan').read_text()}")
    return "\n".join(rows) or "  (none)"


def report(
    proc: Any,
    seconds: float,
    kwargs: dict[str, Any],
    *,
    folder: Path | None = None,
    force: bool = False,
    sample: Callable[[float], None] = time.sleep,
    early: bool = False,
) -> Path | None:
    """Write what the hung `dot` process `proc` does into a new file; return its path. Only for a
    real `dot` (or with `force`, for the tests of this module). `early`: the `dot` wrote its whole
    drawing and did not end, and `hds.dot_limit` ends it early and uses the drawing
    (DOTSTOP-01)."""
    cmd = list(proc.args) if isinstance(proc.args, (list, tuple)) else [proc.args]
    if not force and not is_real_dot(cmd):
        return None
    target = folder or out_dir()
    target.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now(datetime.UTC)
    kind = "early" if early else "stop"
    path = target / f"dot-{kind}-{stamp:%Y%m%dT%H%M%S}-{proc.pid}.txt"
    lines: list[str] = []

    def add(title: str, body: str) -> None:
        lines.append(f"== {title}\n{body.rstrip()}\n")
        path.write_text("\n".join(lines), encoding="utf-8")  # kept if a later step hangs

    alive = proc.poll() is None
    add(
        "dot early end (its whole drawing is written, it did not end)" if early else "dot stop",
        f"time {stamp:%Y-%m-%d %H:%M:%S} UTC; limit {seconds:g} s\n"
        f"test {os.environ.get('PYTEST_CURRENT_TEST', '?')}\n"
        f"worker {os.environ.get('PYTEST_XDIST_WORKER', '-')} pid {os.getpid()}; "
        f"threads {threading.active_count()}\n"
        f"dot pid {proc.pid}; "
        + ("STILL RUNNING" if alive else f"ALREADY GONE with code {proc.returncode}")
        + f"\ncommand {cmd}\n{_bytes_so_far(proc)}",
    )
    add("working folder", _folder(kwargs.get("cwd")))
    first = cpu_seconds(proc)
    sample(CPU_SAMPLE_S)
    second = cpu_seconds(proc)
    if first is not None and second is not None:
        verdict = "SPINNING" if second - first > 0.2 * CPU_SAMPLE_S else "WAITING"
        add("CPU time", f"{first:.2f} s, {second:.2f} s after {CPU_SAMPLE_S:g} s: {verdict}")
    else:
        add("CPU time", f"unknown ({first}, {second})")
    if sys.platform != "win32":
        add("threads (/proc)", _linux_tasks(proc.pid))
    until = time.monotonic() + TOOL_S
    jobs = _tool_jobs(proc.pid, alive, os.fspath(cmd[0]))
    for title, job in jobs.items():
        add(title, _finish(job, until))
    add("Python threads of this worker", _python_threads())
    written.append(path)
    return path


def install() -> bool:
    """Put `report` on the hook of `hds.dot_limit` when the CI diagnostics are on."""
    if not enabled():
        return False
    from hds import dot_limit

    dot_limit.before_stop = report
    dot_limit.before_early_end = functools.partial(report, early=True)
    return True


def print_reports(folder: Path | None = None) -> int:
    """Print every report of the folder (the last step of a Windows CI job); a stop also gets a
    warning on the run's summary page, since a stopped drawing does not always fail a test."""
    folder = folder or out_dir()
    files = sorted(folder.glob("dot-stop-*.txt"))
    early = sorted(folder.glob("dot-early-*.txt"))
    if not files and not early:
        print("No Graphviz dot was stopped.")
        return 0
    if files:
        print(f"::warning::Graphviz dot was stopped {len(files)} time(s); see this step (R215)")
    if early:
        print(
            f"::warning::Graphviz dot wrote its whole drawing and did not end {len(early)} "
            "time(s); it was ended and its drawing used; see this step (DOTSTOP-01)"
        )
    for path in files + early:
        print(f"\n######## {path.name}\n{path.read_text(encoding='utf-8', errors='replace')}")
    return 0


if __name__ == "__main__":
    sys.exit(print_reports() if sys.argv[1:] == ["--print"] else 2)
