# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R200: a Graphviz `dot` that never answers is stopped at its time limit (`hds.dot_limit`).

A stand-in `dot` (a Python script that the `graphviz` package starts in place of `dot`) never
answers, or exits while a process it started still holds its output pipe, or answers only on
its second run. The export names the harness and says what to do, the command line tries once
more, and `export --project` goes on with the next harness."""

from __future__ import annotations

import shutil
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from hds import dot_limit
from hds.adapter import HarnessError, RenderStopped, drawing_png
from hds.cli import main
from hds.export import render_files

EXAMPLES = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples"
needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")

# The time limit in the tests: a Python stand-in starts well within it, also on a busy runner
LIMIT = 3.0

STAND_IN = """
import os, subprocess, sys, time
from pathlib import Path

mode = os.environ["HDS_DOT_STAND_IN"]
marker = Path(os.environ["HDS_DOT_STAND_IN_MARK"])
# each start of `dot` leaves its own file, for the count (CHKH-02): a project export runs up to
# three harnesses at once (SPD-07), and appends to one file from several processes can lose a
# line on Windows
calls = marker.with_name("stand_in_calls")
calls.mkdir(exist_ok=True)
call = calls / f"{os.getpid()}-{time.perf_counter_ns()}"
call.write_text(" ".join(sys.argv[1:]), encoding="utf-8")
if mode == "hold":
    # exit at once, but leave a process that holds the output pipes open
    subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(30)"],
        stdin=subprocess.DEVNULL, stdout=1, stderr=2,
    )
    sys.exit(0)
if mode == "hang" or (mode == "once" and not marker.exists()):
    marker.write_text("started", encoding="utf-8")
    time.sleep(120)
    sys.exit(0)
if mode in ("linger", "busy", "error", "cut"):
    # DOTSTOP-01: draws as dot, then does not end (as dot hanging while its process exits)
    marker.write_text("started", encoding="utf-8")
    to_file = "-O" in sys.argv
    done = subprocess.run(["dot", *sys.argv[1:]], stdout=None if to_file else subprocess.PIPE)
    if mode == "cut":  # only the first half of the drawing
        if to_file:
            fmt = [a[2:] for a in sys.argv if a.startswith("-T")][0]
            path = Path(sys.argv[-1] + "." + fmt)
            path.write_bytes(path.read_bytes()[: path.stat().st_size // 2])
        else:
            sys.stdout.buffer.write(done.stdout[: len(done.stdout) // 2])
    elif not to_file:
        sys.stdout.buffer.write(done.stdout)
    if mode == "error":
        sys.stderr.write("Error: EXAMPLE of an error line\\n")
    sys.stdout.flush()
    sys.stderr.flush()
    end = time.monotonic() + 120
    while time.monotonic() < end:
        if mode != "busy":
            time.sleep(1)  # waits, as the hung dot
sys.exit(subprocess.run(["dot", *sys.argv[1:]]).returncode)
"""


@pytest.fixture
def stand_in(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """The `graphviz` package starts the stand-in in place of `dot`; the time limit is `LIMIT`.
    Set the mode with the environment variable HDS_DOT_STAND_IN (hang, hold, once, dot; for
    DOTSTOP-01 linger, busy, error, cut: draws, then does not end)."""
    from graphviz.backend import dot_command

    script = tmp_path / "stand_in_dot.py"
    script.write_text(STAND_IN, encoding="utf-8")
    real = dot_command.command

    def command(*args: object, **kwargs: object) -> list[str]:
        cmd = real(*args, **kwargs)  # type: ignore[arg-type]
        return [sys.executable, str(script), *map(str, cmd[1:])]

    monkeypatch.setattr(dot_command, "command", command)
    monkeypatch.setattr(dot_limit, "limit", lambda _size=0: LIMIT)
    monkeypatch.setenv("HDS_DOT_STAND_IN", "dot")
    monkeypatch.setenv("HDS_DOT_STAND_IN_MARK", str(tmp_path / "stand_in_started"))
    yield tmp_path / "stand_in_started"


def dot_calls(stand_in: Path) -> int:
    """How many times the stand-in was started."""
    calls = stand_in.with_name("stand_in_calls")
    return len(list(calls.iterdir())) if calls.is_dir() else 0


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    """W101 of a copy of the flatsat example: its config has `pdf_min_text_mm`, so the rule
    `pdf-text-size` draws the harness too (CHKH-02)."""
    folder = tmp_path / "flatsat"
    shutil.copytree(EXAMPLES / "flatsat", folder)
    return folder / "W101.yml"


@pytest.fixture
def harness(tmp_path: Path) -> Path:
    folder = tmp_path / "work"
    folder.mkdir()
    for name in ("signal_pair.yml", "signal_pair.meta.yaml"):
        shutil.copy(EXAMPLES / name, folder / name)
    return folder / "signal_pair.yml"


# ---- the limit itself ---------------------------------------------------------------------------
def test_a_process_that_never_answers_is_ended_at_the_limit() -> None:
    cmd = [sys.executable, "-c", "import time; time.sleep(60)"]
    start = time.monotonic()
    with pytest.raises(dot_limit.DotStopped) as caught:
        dot_limit._run(cmd, {"capture_output": True}, 1.0)
    took = time.monotonic() - start
    assert 1.0 <= took < 1.0 + 10  # the limit, the end of the process, no wait on the pipes
    assert caught.value.seconds == 1.0
    assert str(caught.value) == "Graphviz dot did not finish in 1 s and was stopped."


def test_a_pipe_held_by_another_process_does_not_hang_the_wait() -> None:
    """The case of Windows CI: the `dot` process is gone, its pipes are not closed."""
    script = (
        "import subprocess, sys; subprocess.Popen([sys.executable, '-c', "
        "'import time; time.sleep(30)'], stdin=subprocess.DEVNULL, stdout=1, stderr=2)"
    )
    start = time.monotonic()
    with pytest.raises(dot_limit.DotStopped):
        dot_limit._run([sys.executable, "-c", script], {"capture_output": True}, 2.0)
    assert time.monotonic() - start < 2.0 + 10


def test_an_answer_within_the_limit_is_the_result() -> None:
    cmd = [sys.executable, "-c", "import sys; sys.stdout.write(sys.stdin.read().upper())"]
    done = dot_limit._run(cmd, {"capture_output": True, "input": b"digraph"}, 30.0)
    assert done.returncode == 0 and done.stdout == b"DIGRAPH"


def test_dot_never_gets_the_standard_input_of_the_program() -> None:
    cmd = [sys.executable, "-c", "import sys; print(repr(sys.stdin.read()))"]
    done = dot_limit._run(cmd, {"capture_output": True}, 30.0)
    assert done.stdout.strip() == b"''"  # an empty input, not the terminal or the test runner


def test_the_limit_grows_with_the_source_from_a_floor_of_half_a_minute() -> None:
    """R-DOT-02, R-DOT-11: a usual harness waits at most half a minute per try (60 s before
    R226), the 20,000-wire harness ten minutes."""
    assert dot_limit.FLOOR_S == 30
    assert dot_limit.limit(0) == dot_limit.limit(7_000) == 30  # signal_pair: 4.5 kB of source
    assert round(dot_limit.limit(1_680_064), 1) == 63.0  # 2,000 wires: rendered in 0.9 s
    assert dot_limit.limit(16_000_000) == 600  # 20,000 wires: rendered in 28-30 s at most
    assert dot_limit.limit(32_000_000) == 1200  # beyond the largest supported harness: more
    sizes = [0, 10**5, 10**6, 4 * 10**6, 8 * 10**6, 16 * 10**6]
    assert [dot_limit.limit(n) for n in sizes] == sorted(dot_limit.limit(n) for n in sizes)


def test_the_size_of_the_source_of_a_render_and_of_a_pipe(tmp_path: Path) -> None:
    (tmp_path / "W1.gv").write_text("digraph { a -> b }", encoding="utf-8")
    render = ["dot", "-Kdot", "-Tsvg", "-O", "W1.gv"]
    assert dot_limit.source_size(render, {"cwd": tmp_path}) == 18
    assert dot_limit.source_size(render, {"cwd": tmp_path / "gone"}) == 0
    assert dot_limit.source_size(["dot", "-Tpng"], {"input": b"digraph {}"}) == 10
    assert dot_limit.source_size([], {}) == 0


def test_install_puts_the_limit_on_the_graphviz_package_once() -> None:
    from graphviz.backend import execute

    dot_limit.install()
    first = execute.run_check
    dot_limit.install()
    assert execute.run_check is first
    assert first.__module__ == "hds.dot_limit"


def test_the_errors_of_the_graphviz_package_stay_as_they_were(tmp_path: Path) -> None:
    from graphviz.backend import execute

    dot_limit.install()
    with pytest.raises(execute.ExecutableNotFound):
        execute.run_check([str(tmp_path / "no-dot-here")], capture_output=True)
    with pytest.raises(execute.CalledProcessError) as caught:
        execute.run_check(
            [sys.executable, "-c", "import sys; sys.stderr.write('bad'); sys.exit(3)"],
            capture_output=True,
            quiet=True,
        )
    assert caught.value.returncode == 3 and caught.value.stderr == b"bad"


def test_the_text_names_the_harness_and_what_to_do() -> None:
    stopped = dot_limit.DotStopped(600)
    assert dot_limit.stopped_text("W101.yml", stopped) == (
        "W101.yml: Graphviz dot did not finish in 600 s and was stopped. Try again; if it "
        "happens again, see Troubleshooting in the user manual."
    )
    assert dot_limit.stopped_text("W101.yml", stopped, tries=2).endswith(
        "It was stopped on a second try too; see Troubleshooting in the user manual."
    )


def test_the_message_says_whole_seconds() -> None:
    assert str(dot_limit.DotStopped(63.0024)) == (
        "Graphviz dot did not finish in 64 s and was stopped."
    )


# ---- the drawing and the export -----------------------------------------------------------------
@needs_dot
def test_a_drawing_that_never_comes_names_the_harness(
    stand_in: Path, harness: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HDS_DOT_STAND_IN", "hang")
    with pytest.raises(RenderStopped) as caught:
        render_files(harness, harness.parent / "out", ["svg"])
    assert isinstance(caught.value, HarnessError)
    assert str(caught.value).startswith(
        "signal_pair.yml: Graphviz dot did not finish in 3 s and was stopped. Try again"
    )


@needs_dot
def test_the_drawing_for_the_print_sheet_is_stopped_too(
    stand_in: Path, harness: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import yaml

    monkeypatch.setenv("HDS_DOT_STAND_IN", "hold")
    data = yaml.safe_load(harness.read_text(encoding="utf-8"))
    with pytest.raises(RenderStopped):
        drawing_png(data, harness.parent)


@needs_dot
def test_the_stand_in_draws_as_dot_when_it_answers(stand_in: Path, harness: Path) -> None:
    written = render_files(harness, harness.parent / "out", ["svg"])
    assert [p.name for p in written] == ["signal_pair.svg"]


@needs_dot
def test_the_command_line_tries_once_more_and_then_succeeds(
    stand_in: Path,
    harness: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("HDS_DOT_STAND_IN", "once")
    out = harness.parent / "out"
    assert main(["export", str(harness), "-o", str(out)]) == 0
    assert stand_in.exists()  # the first run did not answer
    err = capsys.readouterr().err
    assert (
        "Graphviz dot did not finish in 3 s and was stopped. Trying signal_pair.yml once more."
        in err
    )
    assert (out / "signal_pair.svg").is_file() and (out / "signal_pair.png").is_file()


@needs_dot
def test_the_command_line_fails_the_render_after_the_second_try(
    stand_in: Path,
    harness: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("HDS_DOT_STAND_IN", "hang")
    out = harness.parent / "out"
    assert main(["export", str(harness), "-o", str(out)]) == 1
    err = capsys.readouterr().err
    assert (
        "diagram and BOM: signal_pair.yml: Graphviz dot did not finish in 3 s and was stopped. "
        "It was stopped on a second try too; see Troubleshooting in the user manual." in err
    )
    assert (out / "signal_pair.drc.txt").is_file()  # the other steps are made


@needs_dot
def test_an_export_without_a_retry_tries_once_and_says_so(
    stand_in: Path, harness: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hds.export import export_harness

    monkeypatch.setenv("HDS_DOT_STAND_IN", "hang")
    out = harness.parent / "out"
    result = export_harness(harness, out)  # no dot_retry: the library call tries once
    assert result.dot_stopped and not result.ok
    assert result.failed == [
        "diagram and BOM: signal_pair.yml: Graphviz dot did not finish in 3 s and was stopped. "
        "Try again; if it happens again, see Troubleshooting in the user manual."
    ]
    # no provenance vouches for a folder without its drawing: the harness is not current, so a
    # later `export --project` (without --all) exports it again
    assert not (out / "signal_pair.provenance.json").exists()
    from hds.project_export import list_project

    item = next(i for i in list_project(harness.parent, None, out).items if i.file == harness.name)
    assert item.needed
    monkeypatch.setenv("HDS_DOT_STAND_IN", "dot")
    again = export_harness(harness, out)
    assert again.ok and not again.dot_stopped
    assert (out / "signal_pair.provenance.json").is_file()


@needs_dot
def test_a_project_export_goes_on_with_the_next_harness(
    stand_in: Path,
    harness: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    folder = harness.parent
    for name in ("power_lead.yml", "power_lead.meta.yaml", "waived_lead.yml",
                 "waived_lead.meta.yaml"):  # fmt: skip
        shutil.copy(EXAMPLES / name, folder / name)
    monkeypatch.setenv("HDS_DOT_STAND_IN", "hang")
    assert main(["export", "--project", str(folder)]) == 1
    captured = capsys.readouterr()
    lines = captured.err.splitlines()
    for name in ("power_lead.yml", "signal_pair.yml"):  # both tried twice, each named
        at = next(
            n for n, line in enumerate(lines)
            if line.startswith(f"{name}: ") and "stopped on a second try too" in line
        )  # fmt: skip
        # the try before the line of the harness, not after it (CHKH-12)
        assert lines[at - 1] == (
            f"Graphviz dot did not finish in 3 s and was stopped. Trying {name} once more."
        )
        assert not any("Trying" in line for line in lines[at + 1 : at + 4] if line[:2] == "  ")
    # after two harnesses stopped twice, the rest are tried once (CHKH-02)
    assert (
        "Graphviz dot was stopped on both tries for 2 harnesses: the drawing of each of the rest "
        "is tried once only." in lines
    )
    assert any(
        line.startswith("waived_lead.yml: ") and "Try again; if it happens again" in line
        for line in lines
    ), lines
    assert dot_calls(stand_in) == 5


# ---- one wait per try of an export (CHKH-02) ----------------------------------------------------
@needs_dot
def test_the_command_line_waits_twice_for_a_drawing_that_never_comes(
    stand_in: Path,
    flatsat: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The try and the second try; the plan and the rules do not draw it again (they did three
    more times before CHKH-02), and `pdf-text-size` says why it is not checked."""
    monkeypatch.setenv("HDS_DOT_STAND_IN", "hang")
    out = flatsat.parent / "out"
    assert main(["export", str(flatsat), "-o", str(out)]) == 1
    assert dot_calls(stand_in) == 2
    capsys.readouterr()
    report = (out / "W101.drc.txt").read_text(encoding="utf-8")
    assert "the drawing was stopped (Graphviz dot did not finish in 3 s)" in report


@needs_dot
def test_an_export_without_a_retry_waits_once(
    stand_in: Path, flatsat: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hds.adapter import load_harness
    from hds.drc import run_drc
    from hds.export import export_harness

    monkeypatch.setenv("HDS_DOT_STAND_IN", "hang")
    config = flatsat.parent / "config"
    result = export_harness(flatsat, flatsat.parent / "out", config_dir=config)
    assert result.dot_stopped and dot_calls(stand_in) == 1
    # outside an export each call is a new try: the next Check draws again
    report = run_drc(load_harness(flatsat, None, config))
    assert dot_calls(stand_in) == 2
    skipped = [n.reason for n in report.not_checked if n.rule_id == "pdf-text-size"]
    assert skipped == ["the drawing was stopped (Graphviz dot did not finish in 3 s)"]


# ---- the files of the export before a stopped drawing (CHKH-04) ---------------------------------
@needs_dot
def test_a_stopped_drawing_names_the_old_files_and_leaves_no_stray_file(
    stand_in: Path, harness: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import os

    from hds.export import export_harness

    out = harness.parent / "out"
    assert export_harness(harness, out).ok  # the stand-in draws as dot
    old = ["signal_pair.svg", "signal_pair.png", "signal_pair.html", "signal_pair.bom.tsv"]
    when = time.mktime((2026, 12, 1, 9, 30, 0, 0, 0, -1))
    for name in old:
        os.utime(out / name, (when, when))
    monkeypatch.setenv("HDS_DOT_STAND_IN", "hang")
    result = export_harness(harness, out)
    assert result.dot_stopped
    assert result.old_drawing == (
        "signal_pair.svg, signal_pair.png, signal_pair.html and signal_pair.bom.tsv in "
        f"{out} are from an earlier export (2026-12-01 09:30): they do not show this harness, "
        "because its drawing was not made. Export again, or delete them before the folder is "
        "sent."
    )
    assert result.old_drawing in result.warnings
    assert not (out / "signal_pair.tmp").exists()  # the Graphviz source of the stopped dot
    assert not (out / "signal_pair").exists()
    for name in old:
        assert (out / name).is_file()  # named, not removed


@needs_dot
def test_a_stopped_first_drawing_names_no_old_file(
    stand_in: Path, harness: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hds.export import export_harness

    monkeypatch.setenv("HDS_DOT_STAND_IN", "hang")
    out = harness.parent / "out"
    result = export_harness(harness, out)
    assert result.dot_stopped and result.old_drawing == ""
    assert sorted(p.name for p in out.iterdir() if p.name.startswith("signal_pair.tmp")) == []


def test_a_file_that_was_there_before_and_did_not_change_is_not_a_stray(tmp_path: Path) -> None:
    from hds import export

    (tmp_path / "W1").write_text("a file of the person", encoding="utf-8")
    before = export._stray_files(tmp_path, "W1")
    (tmp_path / "W1.tmp").write_text("digraph {}", encoding="utf-8")
    export._remove_strays(before)
    assert (tmp_path / "W1").is_file() and not (tmp_path / "W1.tmp").exists()


# ---- `dot -V` of the Workbench (CHKH-13) --------------------------------------------------------
def test_dot_v_runs_with_the_limit_of_the_drawings(monkeypatch: pytest.MonkeyPatch) -> None:
    """Also R-DOT-14 (DOTSTOP-04): a check stopped twice is "no answer", not "missing"."""
    from hds.gui import graphviz_check

    asked: list[tuple[list[str], float]] = []

    def stopped(cmd: list[str], seconds: float) -> object:
        asked.append((cmd, seconds))
        raise dot_limit.DotStopped(seconds)

    monkeypatch.setattr(graphviz_check.shutil, "which", lambda _name: "/opt/dot")
    monkeypatch.setattr(dot_limit, "run_limited", stopped)
    assert graphviz_check.state(2.0) == graphviz_check.NO_ANSWER
    assert asked == [(["/opt/dot", "-Tsvg"], 2.0)] * 2  # a format: the plug-ins load (R217)
    assert graphviz_check.dot_available(2.0) is True  # the drawings try it with their own limit


def test_run_limited_does_not_wait_for_a_held_pipe() -> None:
    script = (
        "import subprocess, sys; subprocess.Popen([sys.executable, '-c', "
        "'import time; time.sleep(30)'], stdin=subprocess.DEVNULL, stdout=1, stderr=2)"
    )
    start = time.monotonic()
    with pytest.raises(dot_limit.DotStopped):
        dot_limit.run_limited([sys.executable, "-c", script], 2.0)
    assert time.monotonic() - start < 2.0 + 10
    done = dot_limit.run_limited([sys.executable, "-V"], 30.0)
    assert done.returncode == 0 and b"Python" in done.stdout + done.stderr


# ---- DOTSTOP-01: a dot that drew its whole picture and then does not end ------------------------
@pytest.fixture
def lingering(stand_in: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The stand-in draws as dot and then does not end. A short quiet time and a long limit, so
    that an early end and a stop at the limit are told apart on a busy runner too."""
    from hds import dot_output

    monkeypatch.setattr(dot_output, "QUIET_S", 0.5)
    monkeypatch.setattr(dot_limit, "limit", lambda _size=0: 20.0)
    monkeypatch.setenv("HDS_DOT_STAND_IN", "linger")
    return stand_in


def _drawings(folder: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in sorted(folder.iterdir())}


@needs_dot
def test_a_whole_drawing_of_a_dot_that_does_not_end_is_used_as_it_is(
    lingering: Path, harness: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """R-DOT-15: the SVG and the PNG (written by dot into files, `-O`) come after the quiet time,
    with no stop and no second try, byte for byte as a dot that ends writes them."""
    early: list[float] = []
    monkeypatch.setattr(dot_limit, "before_early_end", lambda _p, seconds, _k: early.append(1))
    start = time.monotonic()
    written = render_files(harness, tmp_path / "early", ["svg", "png"])
    took = time.monotonic() - start
    assert [p.name for p in written] == ["signal_pair.svg", "signal_pair.png"]
    assert len(early) == dot_calls(lingering) == 2 and took < 15  # not 2 x 20 s, not 4 calls
    monkeypatch.setenv("HDS_DOT_STAND_IN", "dot")
    render_files(harness, tmp_path / "normal", ["svg", "png"])
    assert _drawings(tmp_path / "early") == _drawings(tmp_path / "normal")


@needs_dot
def test_a_whole_drawing_on_standard_output_is_used_as_it_is(
    lingering: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-DOT-15: `graph.pipe()` (the Preview, and a name dot cannot read, R217)."""
    import graphviz

    dot_limit.install()
    source = graphviz.Digraph(node_attr={"shape": "box"})
    source.edge("OBC", "PCDU", label="W101")
    got = {fmt: source.pipe(format=fmt) for fmt in ("svg", "png")}
    assert dot_calls(lingering) == 2
    monkeypatch.setenv("HDS_DOT_STAND_IN", "dot")
    assert got == {fmt: source.pipe(format=fmt) for fmt in ("svg", "png")}
    assert got["svg"].rstrip().endswith(b"</svg>") and got["png"].startswith(b"\x89PNG")


@needs_dot
@pytest.mark.parametrize("mode", ["cut", "busy", "error"])
@pytest.mark.parametrize("to", ["file", "pipe"])
def test_a_cut_drawing_a_working_dot_or_an_error_line_is_never_taken(
    stand_in: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, mode: str, to: str
) -> None:
    """R-DOT-15: half a drawing, a dot that still uses CPU time after a whole drawing, and an
    error line of dot (its exit code would fail) are stopped at the limit, as before."""
    import graphviz

    from hds import dot_output

    monkeypatch.setattr(dot_output, "QUIET_S", 0.5)
    monkeypatch.setenv("HDS_DOT_STAND_IN", mode)
    dot_limit.install()
    source = graphviz.Digraph()
    source.edge("OBC", "PCDU")
    start = time.monotonic()
    with pytest.raises(dot_limit.DotStopped):
        if to == "file":
            source.render(tmp_path / "g", format="svg")
        else:
            source.pipe(format="svg")
    assert time.monotonic() - start >= LIMIT


@needs_dot
def test_a_drawing_of_an_earlier_run_is_never_taken(
    stand_in: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """R-DOT-15: a whole SVG that was there before the call (an earlier export) is not the
    drawing of a dot that writes nothing."""
    import graphviz

    from hds import dot_output

    monkeypatch.setattr(dot_output, "QUIET_S", 0.5)
    dot_limit.install()
    source = graphviz.Digraph()
    source.edge("OBC", "PCDU")
    old = Path(source.render(tmp_path / "g", format="svg"))  # a real drawing, by the stand-in
    assert dot_output.complete(old.read_bytes(), "svg")
    monkeypatch.setenv("HDS_DOT_STAND_IN", "hang")
    with pytest.raises(dot_limit.DotStopped):
        source.render(tmp_path / "g", format="svg")
