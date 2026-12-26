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
sys.exit(subprocess.run(["dot", *sys.argv[1:]]).returncode)
"""


@pytest.fixture
def stand_in(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """The `graphviz` package starts the stand-in in place of `dot`; the time limit is `LIMIT`.
    Set the mode with the environment variable HDS_DOT_STAND_IN (hang, hold, once, dot)."""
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


def test_the_limit_grows_with_the_source_from_a_floor_of_one_minute() -> None:
    """R-DOT-02: a usual harness waits at most a minute, the 20,000-wire harness ten."""
    assert dot_limit.limit(0) == dot_limit.limit(7_000) == 60  # signal_pair: 4.5 kB of source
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
def test_the_workbench_export_tries_once_and_says_so(
    stand_in: Path, harness: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hds.export import export_harness

    monkeypatch.setenv("HDS_DOT_STAND_IN", "hang")
    out = harness.parent / "out"
    result = export_harness(harness, out)  # no dot_retry: the windows have Try again instead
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
    for name in ("power_lead.yml", "power_lead.meta.yaml"):
        shutil.copy(EXAMPLES / name, folder / name)
    monkeypatch.setenv("HDS_DOT_STAND_IN", "hang")
    assert main(["export", "--project", str(folder)]) == 1
    captured = capsys.readouterr()
    lines = (captured.out + captured.err).splitlines()
    for name in ("power_lead.yml", "signal_pair.yml"):  # both tried, each named
        assert any(
            line.startswith(f"{name}: ") and "stopped on a second try too" in line for line in lines
        ), lines
