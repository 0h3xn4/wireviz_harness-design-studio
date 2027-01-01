# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R215: a Graphviz `dot` that the time limit stops can be looked at first. The program only
offers the seam `dot_limit.before_stop`; the CI diagnostics (tests/dot_diag.py, on with
HDS_CI_DOT_DIAG=1 in the Windows jobs) write what the hung process does, and the job prints it."""

from __future__ import annotations

import ast
import functools
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import dot_diag
import pytest
import yaml

from hds import dot_limit

ROOT = Path(__file__).resolve().parents[1]
SLEEPER = [sys.executable, "-c", "import time; time.sleep(60)"]
# the same, once it runs: it says `ready` after Python started
READY_SLEEPER = [sys.executable, "-c", "import time; print('ready', flush=True); time.sleep(60)"]


def _no_tools(monkeypatch: pytest.MonkeyPatch) -> None:
    """The outside tools (PowerShell, cdb, ps, gdb) off, for a quick report."""
    monkeypatch.setattr(dot_diag, "_tool_jobs", lambda *_args: {})


# ---- R-DOT-09: the seam ------------------------------------------------------------------------
def test_the_seam_sees_the_running_process_before_the_stop(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[tuple[Any, float, dict[str, Any]]] = []

    def look(proc: Any, seconds: float, kwargs: dict[str, Any]) -> None:
        seen.append((proc.poll(), seconds, dict(kwargs)))

    monkeypatch.setattr(dot_limit, "before_stop", look)
    with pytest.raises(dot_limit.DotStopped):
        dot_limit._run(SLEEPER, {"capture_output": True, "cwd": str(ROOT)}, 1.0)
    assert len(seen) == 1
    alive, seconds, kwargs = seen[0]
    assert alive is None and seconds == 1.0 and kwargs["cwd"] == str(ROOT)


def test_an_error_in_the_seam_does_not_change_the_stop(monkeypatch: pytest.MonkeyPatch) -> None:
    procs: list[Any] = []

    def look(proc: Any, seconds: float, kwargs: dict[str, Any]) -> None:
        procs.append(proc)
        raise RuntimeError("EXAMPLE")

    monkeypatch.setattr(dot_limit, "before_stop", look)
    start = time.monotonic()
    with pytest.raises(dot_limit.DotStopped):
        dot_limit._run(SLEEPER, {"capture_output": True}, 1.0)
    assert time.monotonic() - start < 1.0 + 10
    assert procs and procs[0].poll() is not None  # ended as without the seam


def test_an_answer_in_time_never_calls_the_seam(monkeypatch: pytest.MonkeyPatch) -> None:
    called: list[int] = []
    monkeypatch.setattr(dot_limit, "before_stop", lambda *_args: called.append(1))
    done = dot_limit._run([sys.executable, "-c", "print(1)"], {"capture_output": True}, 30.0)
    assert done.returncode == 0 and called == []


def test_the_program_never_sets_the_seam() -> None:
    """Only the tests set `before_stop` and `before_early_end`: the program stops a hung dot as
    before."""
    for path in sorted((ROOT / "src" / "hds").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            targets = []
            if isinstance(node, ast.Assign):
                targets = node.targets
            elif isinstance(node, ast.AnnAssign):
                targets = [node.target]
            for target in targets:
                name = getattr(target, "attr", None) or getattr(target, "id", None)
                if name in ("before_stop", "before_early_end"):
                    assert path.name == "dot_limit.py" and isinstance(node, ast.AnnAssign), path
                    assert isinstance(node.value, ast.Constant) and node.value.value is None


# ---- R-DOT-10: the report ----------------------------------------------------------------------
def test_the_report_of_a_waiting_process(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _no_tools(monkeypatch)
    (tmp_path / "W001.gv").write_text("digraph {}", encoding="utf-8")
    proc = subprocess.Popen(SLEEPER, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        path = dot_diag.report(
            proc, 60.0, {"cwd": str(tmp_path)}, folder=tmp_path / "out", force=True
        )
    finally:
        proc.kill()
        proc.wait()
    assert path is not None and path.parent == tmp_path / "out"
    text = path.read_text(encoding="utf-8")
    assert f"dot pid {proc.pid}; STILL RUNNING" in text and "limit 60 s" in text
    assert "W001.gv  10 B" in text  # the working folder
    assert "WAITING" in text  # a sleeping process uses no CPU
    assert "== Python threads of this worker" in text and "test_dot_diag.py" in text
    assert dot_diag.written[-1] == path
    dot_diag.written.remove(path)


def test_the_report_of_a_process_already_gone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The other candidate: dot exited, but its output pipe stays open in another process."""
    _no_tools(monkeypatch)
    proc = subprocess.Popen([sys.executable, "-c", "raise SystemExit(3)"])
    proc.wait()
    path = dot_diag.report(proc, 60.0, {}, folder=tmp_path, force=True, sample=lambda _s: None)
    assert path is not None
    assert "ALREADY GONE with code 3" in path.read_text(encoding="utf-8")
    dot_diag.written.remove(path)


def test_the_stand_ins_of_the_tests_get_no_report(tmp_path: Path) -> None:
    """Only a real dot: the stand-ins of tests/test_dot_limit.py start Python."""
    proc = subprocess.Popen([sys.executable, "-c", "pass"])
    proc.wait()
    assert dot_diag.report(proc, 3.0, {}, folder=tmp_path) is None
    assert not tmp_path.joinpath("x").exists() and list(tmp_path.iterdir()) == []
    assert dot_diag.is_real_dot([Path("dot"), "-Tsvg"])
    assert dot_diag.is_real_dot([r"C:\Program Files\Graphviz\bin\dot.exe", "-Tsvg"])
    assert not dot_diag.is_real_dot([sys.executable, "stand_in_dot.py"])


@pytest.mark.skipif(sys.platform != "win32", reason="the Windows tools of the report")
def test_the_windows_report_runs_its_tools(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The PowerShell part runs and names the threads of the process, and cdb attaches (CI
    windows jobs). Under the full parallel suite PowerShell can take more than the 40 s of a
    real report to start, so the test gives the tools 90 s: it checks what they say."""
    monkeypatch.setattr(dot_diag, "TOOL_S", 90.0)
    # the report comes once the process runs, as a real one after the time limit: cdb attached
    # to a process that had not finished starting ("Unable to examine process id ...,
    # HRESULT 0x80004002", windows-2025, PR 960)
    proc = subprocess.Popen(READY_SLEEPER, stdout=subprocess.PIPE, text=True)
    assert proc.stdout is not None and proc.stdout.readline().strip() == "ready"
    try:
        path = dot_diag.report(proc, 60.0, {}, folder=tmp_path, force=True)
    finally:
        proc.kill()
        proc.wait()
    assert path is not None
    text = path.read_text(encoding="utf-8")
    dot_diag.written.remove(path)
    # the quick part of PowerShell comes first, also when a busy runner ends it early
    assert "== its threads" in text and "WaitReason" in text, text
    assert "ntdll!" in text.split("== native stacks (cdb)")[1], text  # cdb attached


def test_the_reports_are_printed_with_a_warning(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert dot_diag.print_reports(tmp_path) == 0
    assert capsys.readouterr().out.strip() == "No Graphviz dot was stopped."
    (tmp_path / "dot-stop-20261226T100304-42.txt").write_text("== dot stop\nEXAMPLE", "utf-8")
    dot_diag.print_reports(tmp_path)
    out = capsys.readouterr().out
    assert out.startswith("::warning::Graphviz dot was stopped 1 time(s)")
    assert "EXAMPLE" in out
    # DOTSTOP-01: a dot ended early with its whole drawing is printed too, with its own warning
    (tmp_path / "dot-early-20261227T100304-43.txt").write_text("== dot early\nLATE", "utf-8")
    dot_diag.print_reports(tmp_path)
    out = capsys.readouterr().out
    assert "::warning::Graphviz dot wrote its whole drawing and did not end 1 time(s)" in out
    assert "EXAMPLE" in out and "LATE" in out


def test_the_diagnostics_are_on_only_with_the_variable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(dot_limit, "before_stop", None)
    monkeypatch.setattr(dot_limit, "before_early_end", None)
    monkeypatch.delenv(dot_diag.ENV_ON, raising=False)
    assert dot_diag.install() is False and dot_limit.before_stop is None
    assert dot_limit.before_early_end is None
    monkeypatch.setenv(dot_diag.ENV_ON, "1")
    assert dot_diag.install() is True and dot_limit.before_stop is dot_diag.report
    early = dot_limit.before_early_end
    assert isinstance(early, functools.partial) and early.keywords == {"early": True}
    monkeypatch.setenv("RUNNER_TEMP", str(Path("EXAMPLE")))
    monkeypatch.delenv(dot_diag.ENV_DIR, raising=False)
    assert dot_diag.out_dir() == Path("EXAMPLE") / "dot-diag"


# ---- R-BLD-59: CI -------------------------------------------------------------------------------
def test_the_windows_ci_jobs_look_at_a_stopped_dot_and_print_it() -> None:
    data = yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
    for job in ("test", "gui-platform"):
        spec = data["jobs"][job]
        assert (
            spec["env"]["HDS_CI_DOT_DIAG"] == "${{ startsWith(matrix.os, 'windows') && '1' || '' }}"
        )
        steps = [s for s in spec["steps"] if "dot_diag.py --print" in s.get("run", "")]
        assert len(steps) == 1, job
        assert steps[0]["if"] == "always() && runner.os == 'Windows'"
