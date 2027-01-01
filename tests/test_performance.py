# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""REQ-PERF-01: a large generated harness (`tools/make_large_harness.py`: 200 units, 2,000
interfaces, 20,000 wires) through the adapter, the rules, the plan and its check, and the
Workbench: open, each typical edit (rename a signal, add a wire, delete a wire, change a wire
colour), undo, redo, a change of the selection, and redraw.

The timed tests have the marker `slow`. The default run leaves them out (addopts in
pyproject.toml); CI runs them in the job `performance` with `pytest -m slow`. Each test prints its
times, and in CI also writes them to the job summary, so that a trend shows. The limits are about
twice the slower of two runs of the CI job `performance` (ubuntu-24.04, 6.11.0), with at least 1 s,
so that a slow runner passes but a step that becomes twice as slow fails (AUD-72).

Each short Workbench step (an edit, undo, redo, a selection, the redraw) is timed `REPEAT` times
and its fastest time is held against its limit, with all times in the output. One time alone was
noise: a full run of Python's garbage collector over the objects of 20,000 wires (about 0.3 s)
falls into a step or into the next one by chance, and the GitHub runners differ by up to 1.4
times. A step that really becomes slower makes every time slower, so its fastest time still fails.

The runners of the job are not equally fast (R-PERF-12): on the slowest seen, every step took about
1.65 times its time on the usual runner, and steps near their limit failed with nothing changed.
So the job first times a fixed piece of work of the standard library alone (`runner_speed.py`, no
line of HDS in it) and compares it with the time of that work on the usual runner
(`SPEED_REFERENCE`). On a slower runner each limit grows by the same factor, at most
`MAX_ALLOWANCE` times, never shrinks, and the row says so; a step that passes only with this
allowance also gives a warning on the job. A step that really becomes slower is slower than the
runner itself, so it still fails: twice as slow fails on every runner, as before. A step over its
limit times the work again before it fails, in case the runner became slower during the job.
The generated data is EXAMPLE data, not a design."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import contextlib  # noqa: E402
import importlib  # noqa: E402
import io  # noqa: E402
import re  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
from collections.abc import Callable, Iterator  # noqa: E402
from dataclasses import dataclass  # noqa: E402
from functools import cache  # noqa: E402
from pathlib import Path  # noqa: E402
from types import ModuleType  # noqa: E402
from typing import Any, TypeVar  # noqa: E402

import pytest  # noqa: E402
import yaml  # noqa: E402

from hds.adapter import HarnessView, load_harness  # noqa: E402
from hds.drc import run_drc  # noqa: E402
from hds.odf_read import ods_sheet_names  # noqa: E402
from hds.ods import verify_plan, write_plan  # noqa: E402
from wireviz import wireviz  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import runner_speed  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
T = TypeVar("T")

# The times in seconds of the CI job `performance` on ubuntu-24.04 for 20,000 wires: the slower of
# two runs on master at 6.11.0 (the other run was about 1.3 times faster). The limits are about
# twice these, with at least 1 s for the short Workbench steps (the timer of a shared runner jitters
# by tenths of a second). Change a baseline only with the times of a new CI run.
BASELINE = {
    "parse": 6.2,
    "rules": 1.8,
    "plan": 50.6,
    "plan check": 73.6,
    "open": 9.0,
    "edit": 0.63,
    "undo": 0.83,
    "redo": 0.81,
    "select": 0.46,
    "redraw": 0.18,
}
LIMITS = {
    "parse": 13.0,
    "rules": 3.6,
    "plan": 100.0,
    "plan check": 150.0,
    "open": 18.0,
    "edit": 1.3,
    "undo": 1.7,
    "redo": 1.7,
    "select": 1.0,
    "redraw": 1.0,
}
# The short Workbench steps are timed this many times; the fastest time counts (see above).
REPEAT = 3
# The time in seconds of `runner_speed.measure()` on the usual runner of the CI job `performance`
# (ubuntu-24.04, Python 3.14, an Intel Xeon 6975P-C), the runner of the baselines above (parse
# about 6.1 s). Probes of 43 runners (2026-12-25) found the work to slow down with the steps of
# HDS: Xeon 6975P-C 0.35-0.36 s (parse 6.0-6.1 s), EPYC 9V74 0.44 s (6.8 s), Xeon 8370C 0.54 s
# (9.1 s), EPYC 7763 0.57 s (10.1 s), EPYC 9V45 0.32 s (4.7 s). Measure it again from the job
# summary of a few CI runs when the work of runner_speed.py or the Python of the job changes
# (`RUNNER_WORK_SUM` notices a change of the work).
SPEED_REFERENCE = 0.36
RUNNER_WORK_SUM = 677_130
# A limit grows with a slower runner by at most this factor: a runner even slower than that is
# not a runner on which a time says anything.
MAX_ALLOWANCE = 2.0
# pytest-timeout (pyproject.toml: 120 s per test) would stop the rules, plan and check of 20,000
# wires before their own limits; the timed tests get the sum of their limits and a margin.
SLOW_TIMEOUT = 900


def _summary(row: str, title: str = "REQ-PERF-01: 20,000 wires") -> None:
    """Add a row to the table `title` of times in the GitHub job summary (only in GitHub
    Actions)."""
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not path:
        return
    head = f"### {title}"
    new = not os.path.exists(path) or head not in Path(path).read_text(encoding="utf-8")
    with open(path, "a", encoding="utf-8") as fh:
        if new:
            fh.write(f"\n{head}\n\n")
            fh.write("| Step | Seconds | Limit |\n| --- | --- | --- |\n")
        fh.write(row + "\n")


@dataclass(frozen=True)
class Runner:
    """The speed of this runner: the time of the fixed work and how much the limits grow."""

    seconds: float
    cpu: str = ""

    @property
    def allowance(self) -> float:
        """The factor of the limits: how much slower than the usual runner this one is, at least
        1 (a fast runner keeps the limits) and at most `MAX_ALLOWANCE`."""
        return min(max(self.seconds / SPEED_REFERENCE, 1.0), MAX_ALLOWANCE)

    def text(self) -> str:
        cpu = f" on {self.cpu}" if self.cpu else ""
        return (
            f"fixed work {self.seconds:.3f} s{cpu}, {self.seconds / SPEED_REFERENCE:.2f} times the "
            f"usual runner ({SPEED_REFERENCE:g} s); limits x{self.allowance:.2f} "
            f"(at most x{MAX_ALLOWANCE:g})"
        )


def measure_runner() -> Runner:
    """Time the fixed work of `runner_speed.py` now."""
    return Runner(runner_speed.measure(), runner_speed.cpu())


@cache
def _runner_once() -> Runner:
    found = measure_runner()
    print(f"Runner speed: {found.text()}")
    _note(f"Runner speed: {found.text()}.")
    return found


def runner() -> Runner:
    """The speed of this runner, timed once per test process before the first timed step, and
    printed and written to the job summary."""
    return _runner_once()


def _note(text: str) -> None:
    """Add a line of text to the GitHub job summary (only in GitHub Actions)."""
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(f"\n{text}\n")


def _generator() -> ModuleType:
    if str(TOOLS) not in sys.path:
        sys.path.insert(0, str(TOOLS))
    return importlib.import_module("make_large_harness")


def timed(
    name: str,
    step: Callable[[], T],
    what: str = "",
    limits: dict[str, float] | None = None,
    title: str = "REQ-PERF-01: 20,000 wires",
    repeat: int = 1,
    between: Callable[[], object] | None = None,
) -> T:
    """Run `step`, print its time and fail when it takes longer than its limit (`name` in
    `limits`, default `LIMITS`) times the allowance of a slow runner (`runner`). With `repeat`,
    run it that many times and call `between` (not timed) before each run after the first, to
    take back what the step did; the fastest time counts, and all times are printed. Returns the
    result of the last run."""
    limit = (LIMITS if limits is None else limits)[name]
    times: list[float] = []
    result: T
    for run in range(repeat):
        if run and between is not None:
            between()
        start = time.perf_counter()
        result = step()
        times.append(time.perf_counter() - start)
    seconds = min(times)
    label = f"{name} ({what})" if what else name
    runs = f" (runs {', '.join(f'{t:.2f}' for t in times)})" if repeat > 1 else ""
    speed = runner()
    if seconds >= limit * speed.allowance:
        # before a failure: is the runner slower now than at the start of the job?
        again = measure_runner()
        print(f"Runner speed again before a failure of {label}: {again.text()}")
        if again.allowance > speed.allowance:
            speed = again
    allowed = limit * speed.allowance
    shown = (
        f"{allowed:.1f} ({limit:g} x {speed.allowance:.2f})"
        if speed.allowance > 1
        else f"{limit:g}"
    )
    print(f"{title.split(':')[0]} {label}: {seconds:.2f} s{runs} (limit {shown} s)")
    _summary(f"| {label} | {seconds:.2f}{runs} | {shown} |", title)
    assert seconds < allowed, (
        f"{label} took {seconds:.1f} s{runs}; the limit is {shown} s. Runner: {speed.text()}"
    )
    if seconds >= limit:
        warning = (
            f"{label} took {seconds:.1f} s, over its limit of {limit:g} s; it passed only because "
            f"this runner is slower ({speed.text()})"
        )
        print(f"::warning title=Slow runner::{warning}")
        _note(f"Warning: {warning}.")
    return result


# ---- the runner speed (in the default run) ------------------------------------------------------


@pytest.fixture(autouse=True)
def _usual_runner(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """The tests of the default run time nothing real: they see the usual runner and time no
    fixed work (a test that wants another runner sets its own)."""
    if request.node.get_closest_marker("slow") is None:
        usual = Runner(SPEED_REFERENCE)
        monkeypatch.setattr(sys.modules[__name__], "runner", lambda: usual)
        monkeypatch.setattr(sys.modules[__name__], "measure_runner", lambda: usual)


def _runner_of(monkeypatch: pytest.MonkeyPatch, *speeds: float) -> None:
    """The runner times the fixed work in `speeds` times the reference: first at the start of
    the job, then again before each failure (the last speed stays)."""
    found = [Runner(SPEED_REFERENCE * f, "Example CPU") for f in speeds]
    monkeypatch.setattr(sys.modules[__name__], "runner", lambda: found[0])
    monkeypatch.setattr(
        sys.modules[__name__],
        "measure_runner",
        lambda: found.pop(1) if len(found) > 1 else found[0],
    )


def test_the_allowance_follows_the_runner_between_one_and_the_most() -> None:
    """R-PERF-12: a slower runner gets limits as much larger as it is slower; a faster runner
    keeps the limits; no runner gets more than `MAX_ALLOWANCE`, and that is at most 2."""
    assert Runner(SPEED_REFERENCE).allowance == 1.0
    assert Runner(SPEED_REFERENCE * 0.8).allowance == 1.0
    assert Runner(SPEED_REFERENCE * 1.65).allowance == pytest.approx(1.65)
    assert Runner(SPEED_REFERENCE * 3).allowance == MAX_ALLOWANCE
    assert 1.0 < MAX_ALLOWANCE <= 2.0


def test_a_slow_runner_passes_a_step_that_is_slow_only_by_the_runner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """R-PERF-12: `wires --project` took 27.39 s against 27 s on a runner where the parse of
    20,000 wires took 10.16 s (about 6.1 s on the usual runner) (PR 794, 2026-12-25). Timed with
    that runner's allowance it passes, the row shows the limit and its factor, and the job gets
    a warning that it passed only because of the runner."""
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    _runner_of(monkeypatch, 1.65)
    monkeypatch.setattr(time, "perf_counter", _Clock([27.39]))
    timed("wires --project", lambda: None, limits=PROJECT_LIMITS, title=PROJECT_TITLE)
    out = capsys.readouterr().out
    assert "R55 wires --project: 27.39 s (limit 44.5 (27 x 1.65) s)" in out
    assert "::warning title=Slow runner::wires --project took 27.4 s, over its limit of 27 s" in out
    text = summary.read_text(encoding="utf-8")
    assert "| wires --project | 27.39 | 44.5 (27 x 1.65) |" in text
    assert "passed only because this runner is slower" in text


def test_a_real_slowdown_fails_also_on_a_slow_runner(monkeypatch: pytest.MonkeyPatch) -> None:
    """R-PERF-12: a step that became 2.5 times slower fails on a runner 1.65 times slower too:
    the runner lifts the limit as much as it slows the step, so the step stands to its limit as
    on the usual runner (wires --project: 2.5 x 1.65 x 13.2 s = 54.4 s against 27 x 1.65 s)."""
    _runner_of(monkeypatch, 1.65)
    slow = 2.5 * 1.65 * PROJECT_BASELINE["wires --project"]
    monkeypatch.setattr(time, "perf_counter", _Clock([slow]))
    with pytest.raises(AssertionError, match=r"took 54\.4 s; the limit is 44\.5 \(27 x 1\.65\)"):
        timed("wires --project", lambda: None, limits=PROJECT_LIMITS, title=PROJECT_TITLE)


def test_a_fast_runner_does_not_lift_the_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    _runner_of(monkeypatch, 0.8)
    monkeypatch.setattr(time, "perf_counter", _Clock([13.1]))
    with pytest.raises(AssertionError, match=r"took 13\.1 s; the limit is 13 s"):
        timed("parse", lambda: None)


def test_a_runner_slower_than_the_most_is_held_to_the_most(monkeypatch: pytest.MonkeyPatch) -> None:
    _runner_of(monkeypatch, 3.0)
    monkeypatch.setattr(time, "perf_counter", _Clock([26.5]))
    with pytest.raises(AssertionError, match=r"the limit is 26\.0 \(13 x 2\.00\)"):
        timed("parse", lambda: None)


def test_a_step_over_its_limit_times_the_runner_again(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """R-PERF-12: the runner was as fast as usual at the start of the job and became 1.6 times
    slower; a step over its plain limit times the work again and is held to the new allowance.
    A runner that became faster again does not lower the allowance it had."""
    _runner_of(monkeypatch, 1.0, 1.6)
    monkeypatch.setattr(time, "perf_counter", _Clock([16.0]))
    timed("parse", lambda: None)
    out = capsys.readouterr().out
    assert "Runner speed again before a failure of parse: fixed work" in out
    assert "parse: 16.00 s (limit 20.8 (13 x 1.60) s)" in out
    _runner_of(monkeypatch, 1.5, 1.2)
    monkeypatch.setattr(time, "perf_counter", _Clock([19.0]))
    timed("parse", lambda: None)
    assert "parse: 19.00 s (limit 19.5 (13 x 1.50) s)" in capsys.readouterr().out


def test_the_fixed_work_holds_no_line_of_hds_or_wireviz() -> None:
    """R-PERF-12: the work that times the runner imports only the standard library, so a slower
    HDS cannot make the runner look slower and lift its own limits; and it is still the work of
    `SPEED_REFERENCE` (its check sum)."""
    import ast

    tree = ast.parse(Path(runner_speed.__file__).read_text(encoding="utf-8"))
    names = {
        a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names
    }
    names |= {
        (n.module or "").split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)
    }
    assert names <= set(sys.stdlib_module_names) | {"__future__"}, names
    assert runner_speed.work() == RUNNER_WORK_SUM


def test_the_runner_speed_goes_to_the_job_summary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The speed is timed once per process, printed and written to the job summary."""
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.setattr(
        sys.modules[__name__],
        "measure_runner",
        lambda: Runner(SPEED_REFERENCE * 1.5, "Example CPU"),
    )
    _runner_once.cache_clear()
    try:
        assert _runner_once() is _runner_once()
    finally:
        _runner_once.cache_clear()
    line = f"on Example CPU, 1.50 times the usual runner ({SPEED_REFERENCE:g} s); limits x1.50"
    assert capsys.readouterr().out.count(line) == 1
    assert summary.read_text(encoding="utf-8").count(line) == 1


# ---- the generator (in the default run) ---------------------------------------------------------


def test_the_generator_writes_a_pure_wireviz_harness(tmp_path: Path) -> None:
    gen = _generator()
    assert gen.main([str(tmp_path / "h.yml"), "--units", "4", "--cables", "6", "--meta"]) == 0
    view = load_harness(tmp_path / "h.yml")
    assert len(view.connectors()) == 4 and len(view.cables()) == 6
    wires = view.wires()
    assert len(wires) == 6 * gen.WIRES
    ends = [(w.from_connector, w.from_pin) for w in wires]
    ends += [(w.to_connector, w.to_pin) for w in wires]
    assert len(set(ends)) == len(ends)  # each wire end has its own pin
    assert all(w.from_connector != w.to_connector for w in wires)
    assert view.meta.connector("X4").length_to == "face"
    assert "EXAMPLE" in (tmp_path / "h.yml").read_text(encoding="utf-8")
    first = [(tmp_path / n).read_bytes() for n in ("h.yml", "h.meta.yaml")]
    gen.write(tmp_path / "h.yml", 4, 6, meta=True)
    assert [(tmp_path / n).read_bytes() for n in ("h.yml", "h.meta.yaml")] == first


def test_the_generator_refuses_too_small_a_harness(tmp_path: Path) -> None:
    assert _generator().main([str(tmp_path / "h.yml"), "--units", "1"]) == 2
    assert not (tmp_path / "h.yml").exists()


def test_the_default_size_is_the_size_of_the_requirement() -> None:
    gen = _generator()
    data = gen.harness()
    assert len(data["connectors"]) == 200 and len(data["cables"]) == 2000
    assert sum(c["wirecount"] for c in data["cables"].values()) == 20_000


def test_the_limits_catch_a_step_that_becomes_twice_as_slow() -> None:
    """AUD-72: each limit is at most about twice the CI time of its step (at least 1 s), so a
    regression of 2.5 times fails; before, the limits were ten times the time."""
    assert set(LIMITS) == set(BASELINE)
    for step, limit in LIMITS.items():
        assert BASELINE[step] < limit <= max(2.2 * BASELINE[step], 1.0), step
    assert SLOW_TIMEOUT > LIMITS["rules"] + LIMITS["plan"] + LIMITS["plan check"] + LIMITS["parse"]


def test_the_times_go_to_the_job_summary(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    assert timed("redraw", lambda: 7) == 7
    timed("select", lambda: None, "one wire")
    text = summary.read_text(encoding="utf-8")
    assert text.count("| Step | Seconds | Limit |") == 1
    assert "| redraw | " in text and "| select (one wire) | " in text


class _Clock:
    """A `time.perf_counter` that moves by the given seconds between a start and a stop."""

    def __init__(self, seconds: list[float]) -> None:
        self.seconds = seconds
        self.now = 0.0
        self.started = False

    def __call__(self) -> float:
        if self.started:
            self.now += self.seconds.pop(0)
        self.started = not self.started
        return self.now


def test_the_fastest_of_the_repeated_runs_counts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A garbage collector pause in one run of a short step no longer fails it (the run of 1.47 s
    against 1.3 s of the CI job performance of 2026-12-18); `between` takes back each run but the
    last, and is not timed."""
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    calls: list[str] = []
    clock = _Clock([1.47, 0.91, 1.02])
    monkeypatch.setattr(time, "perf_counter", clock)

    def step() -> int:
        calls.append("step")
        return len(calls)

    def between() -> None:
        calls.append("between")

    result = timed("edit", step, "rename a signal", repeat=3, between=between)
    assert calls == ["step", "between", "step", "between", "step"] and result == 5
    assert "edit (rename a signal): 0.91 s (runs 1.47, 0.91, 1.02)" in capsys.readouterr().out
    assert "| edit (rename a signal) | 0.91 (runs 1.47, 0.91, 1.02) | 1.3 |" in summary.read_text(
        encoding="utf-8"
    )


def test_a_step_that_is_slow_in_every_run_still_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    """A real slowdown makes every run slow, so the fastest run fails too."""
    monkeypatch.setattr(time, "perf_counter", _Clock([1.4, 1.35, 1.5]))
    with pytest.raises(AssertionError, match=r"took 1\.4 s \(runs 1\.40, 1\.35, 1\.50\)"):
        timed("edit", lambda: None, "rename a signal", repeat=3, between=lambda: None)


# ---- the timed steps (marker slow) --------------------------------------------------------------


@pytest.fixture(scope="module")
def large(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("perf") / "large.yml"
    _generator().write(out, meta=True)
    return out


@pytest.fixture(scope="module")
def large_view(large: Path) -> HarnessView:
    return timed("parse", lambda: load_harness(large))


@pytest.mark.slow
@pytest.mark.timeout(SLOW_TIMEOUT)
def test_the_rules_plan_and_check_of_20000_wires(large_view: HarnessView, large: Path) -> None:
    assert len(large_view.wires()) == 20_000
    report = timed("rules", lambda: run_drc(large_view))
    assert report.errors == []
    out = timed("plan", lambda: write_plan(large_view, large.with_suffix(".ods")))
    problems = timed("plan check", lambda: verify_plan(out, large_view))
    assert problems == []


@pytest.fixture
def window(qapp: Any) -> Iterator[Any]:
    pytest.importorskip("PySide6")
    from hds.gui import main_window, window_base

    old = window_base.LOCK_FILES
    window_base.LOCK_FILES = False
    win = main_window.MainWindow()
    win.resize(1440, 900)
    win.show()
    qapp.processEvents()
    yield win
    win.store.undo_stack.setClean()
    win.close()
    window_base.LOCK_FILES = old


@pytest.mark.slow
@pytest.mark.gui
@pytest.mark.timeout(SLOW_TIMEOUT)
def test_the_workbench_opens_edits_and_redraws_20000_wires(
    large: Path, window: Any, qapp: Any
) -> None:
    store = window.store

    def open_file() -> bool:
        done = bool(window.open_file(large))
        qapp.processEvents()
        return done

    def run(step: Callable[[], object]) -> Callable[[], None]:
        def go() -> None:
            step()
            qapp.processEvents()  # the canvas, the table and the panel follow, and paint

        return go

    def apply(text: str, edit: Callable[[Any], object]) -> Callable[[], None]:
        return run(lambda: store.apply(text, edit))

    assert timed("open", open_file)
    assert len(store.wires()) == 20_000
    edits = [
        ("rename a signal", lambda d: d.set_signal("X1", "1", "SIG_EXAMPLE")),
        ("add a wire", lambda d: d.add_wire(("X1", "5"), ("X3", "7"))),
        ("delete a wire", lambda d: d.remove_wire("W2", 1)),
        ("change a wire colour", lambda d: d.set_wire("W1", 1, colour="VT")),
    ]
    undo, redo = run(store.undo_stack.undo), run(store.undo_stack.redo)
    for what, edit in edits:
        # each run is the same edit on the same document: Undo (not timed) between the runs
        timed("edit", apply(what, edit), what, repeat=REPEAT, between=undo)
    assert store.undo_stack.count() == len(edits)
    assert store.doc.data["cables"]["W1"]["colors"][0] == "VT"
    after = store.doc.to_yaml()
    for what, _ in reversed(edits):
        timed("undo", undo, what, repeat=REPEAT, between=redo)
    assert store.doc.data["cables"]["W1"]["colors"][0] == "BK"
    for what, _ in edits:
        timed("redo", redo, what, repeat=REPEAT, between=undo)
    assert store.doc.to_yaml() == after
    selections = [("one wire", ["wire:W5:1"]), ("one connector", ["conn:X7"]), ("nothing", [])]
    before = store.selection
    for what, ids in selections:
        back = run(lambda before=before: store.select(before))
        timed("select", run(lambda ids=ids: store.select(ids)), what, repeat=REPEAT, between=back)
        assert store.selection == ids
        before = ids
    timed("redraw", run(window.canvas.viewport().repaint), repeat=REPEAT)


# ---- a big project (roadmap R55) ----------------------------------------------------------------
# `tests/project_generator.py`: 80 blocks in 8 subsystems, 150 harnesses of 20 to 200 wires (about
# 15,000 wires), 10 inline pairs, 10 open interfaces and a requirement list, with the plan of each
# harness exported next to it (the System tab and `drc --project` read its written test results).
# The baselines are the times of the first run of the CI job `performance` (ubuntu-24.04, PR 613);
# the limits are about twice these, with at least 1 s, as above. The steps that were too slow in
# the first measurement were fixed in R55: `drc --project` parsed every sidecar of the folder once
# per harness (31 s -> 14 s in a container), the System tab read all harnesses again after one was
# saved, and the test results parsed the whole plan for its Test sheet (20 s -> 3 s, 150 plans).
# LAG-02 (speed audit R220) added opening a harness of the project: it redrew the whole System
# tab twice (5.6 s in a container, 6.7-10.5 s on Windows); its baseline is its time in the first
# CI job `performance` with it (PR 857, 0.48 s on a runner that took 1.29 times the fixed work of
# the usual runner), divided by 1.29. LAG-01 added moving a block and changing a field of a block
# on the System tab: each drew the whole diagram in 3.7 s (in a container; 3.2-5.5 s on Windows),
# now about 0.3 s; their baselines are the local times in a container, about those of the usual
# runner, until the first CI job `performance` with them.
PROJECT_BASELINE = {
    "drc --project": 17.0,
    "test results": 3.1,
    "blocks verify": 8.8,
    "wires --project": 13.2,
    "rename plan": 0.12,
    "System tab": 13.2,
    "System tab again": 2.6,
    "find": 0.01,
    "open a harness": 0.37,
    "move a block": 0.3,
    "change a field": 0.3,
}
PROJECT_LIMITS = {
    "drc --project": 34.0,
    "test results": 6.2,
    "blocks verify": 18.0,
    "wires --project": 27.0,
    "rename plan": 1.0,
    "System tab": 27.0,
    "System tab again": 5.2,
    "find": 1.0,
    "open a harness": 1.0,
    "move a block": 1.0,
    "change a field": 1.0,
}
PROJECT_TITLE = "R55: a project of 80 blocks and 150 harnesses"


def _project_generator() -> ModuleType:
    here = str(ROOT / "tests")
    if here not in sys.path:
        sys.path.insert(0, here)
    return importlib.import_module("project_generator")


def timed_project(name: str, step: Callable[[], T], what: str = "") -> T:
    """`timed` for a step of the big project (`PROJECT_LIMITS`)."""
    return timed(name, step, what, PROJECT_LIMITS, PROJECT_TITLE)


def test_the_project_generator_writes_a_clean_project(tmp_path: Path) -> None:
    """R-PERF-03: a small project of the generator: pure WireViz harnesses, every link of the
    diagram built (an inline pair builds one together) or open, no finding, no claimed box pin,
    and the same bytes from the same size."""
    from hds.block_verify import verify
    from hds.blocks import load_blocks
    from hds.connection_list import load_views
    from hds.interfaces import read_interfaces

    gen = _project_generator()
    size = gen.Size(blocks=6, subsystems=2, harnesses=7, pairs=2, open=1)
    written = gen.write(tmp_path, size)
    assert len(list(tmp_path.glob("*.yml"))) == 7
    assert size.interfaces == 6
    diagram = load_blocks(tmp_path / "system.blocks.yaml")
    assert len(diagram.blocks) == 6 and len(diagram.subsystems) == 2
    assert [p.text() for p in diagram.check()] == []
    for yml in sorted(tmp_path.glob("*.yml")):
        data = yaml.safe_load(yml.read_text(encoding="utf-8"))
        assert set(data) == {"metadata", "connectors", "cables", "connections"}
        wireviz.parse(yml.read_text(encoding="utf-8"), return_types="harness")  # rule 3
    views = load_views(tmp_path)
    assert all(gen.MIN_WIRES <= len(v.wires()) <= gen.MAX_WIRES for _, v in views)
    result = verify(diagram, views)
    assert result.errors == () and result.findings == ()
    states = [s.state for p in result.planned for s in p.states]
    assert states.count("done") == 5 and states.count("open") == 1
    assert read_interfaces(tmp_path).connections.claims == ()
    assert "REQ-P-001" in (tmp_path / "config" / "requirements.csv").read_text(encoding="utf-8")
    first = [p.read_bytes() for p in written]
    assert [p.read_bytes() for p in gen.write(tmp_path, size)] == first


def test_the_project_generator_refuses_a_size_it_cannot_make(tmp_path: Path) -> None:
    gen = _project_generator()
    with pytest.raises(ValueError):
        gen.Size(blocks=1)
    with pytest.raises(ValueError):
        gen.Size(harnesses=4, pairs=2)
    assert gen.main([str(tmp_path / "p"), "--blocks", "1"]) == 2
    assert not (tmp_path / "p").exists()


def test_the_default_project_is_the_size_of_the_roadmap() -> None:
    gen = _project_generator()
    files = gen.files()
    diagram = files["system.blocks.yaml"]
    assert len(diagram["blocks"]) == 80 and len(diagram["subsystems"]) == 8
    harnesses = [n for n in files if n.endswith(".yml")]
    assert len(harnesses) == 150
    wires = [sum(c["wirecount"] for c in files[n]["cables"].values()) for n in harnesses]
    assert min(wires) == 20 and max(wires) == 200
    inline = [n for n in files if n.endswith(".meta.yaml") and "mates_harness" in str(files[n])]
    assert len(inline) == 20  # 10 pairs
    # R190: one signal in 30 harnesses, a part number on each connector and bundle
    shared = [n for n in harnesses if gen.SHARED in str(files[n]["connectors"])]
    assert len(shared) == SHARED_IN
    items = [i for n in harnesses for k in ("connectors", "cables") for i in files[n][k].values()]
    assert all(i["mpn"].startswith(("EX-CIRC-", "EX-BUNDLE-")) for i in items)


def test_the_project_limits_catch_a_step_that_becomes_twice_as_slow() -> None:
    assert set(PROJECT_LIMITS) == set(PROJECT_BASELINE)
    for step, limit in PROJECT_LIMITS.items():
        assert PROJECT_BASELINE[step] < limit <= max(2.2 * PROJECT_BASELINE[step], 1.0), step


def test_the_limits_of_the_steps_since_6_37_catch_a_step_that_becomes_twice_as_slow() -> None:
    """R-PERF-13: the same rule for the steps of R190."""
    assert set(CHANGES_LIMITS) == set(CHANGES_BASELINE)
    for step, limit in CHANGES_LIMITS.items():
        assert CHANGES_BASELINE[step] < limit <= max(2.2 * CHANGES_BASELINE[step], 1.0), step
    whole = sum(CHANGES_LIMITS[s] for s in CHANGES_LIMITS if not s.startswith(("go to", "head")))
    assert CHANGES_TIMEOUT > MAX_ALLOWANCE * whole + 300


@pytest.fixture(scope="module")
def big_project(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The default project, with the plan of each harness exported next to it (not timed)."""
    folder = tmp_path_factory.mktemp("project")
    _project_generator().write(folder)
    for yml in sorted(folder.glob("*.yml")):
        write_plan(load_harness(yml, config_dir=folder / "config"), yml.with_suffix(".ods"))
    return folder


@pytest.mark.slow
@pytest.mark.timeout(SLOW_TIMEOUT)
def test_the_project_commands_of_150_harnesses(big_project: Path) -> None:
    """R-PERF-04 to R-PERF-06: `drc --project` (with the test results of the plans), the test
    results alone, `blocks verify`, `wires --project` with its `.ods` export and the plan of
    `blocks rename` on the big project."""
    from hds import project_rename
    from hds.block_verify import verify
    from hds.blocks import load_blocks
    from hds.connection_list import load_views
    from hds.interfaces import read_interfaces, write_project
    from hds.ods import plan_results
    from hds.project_status import read_status

    status = timed_project("drc --project", lambda: read_status(big_project))
    assert len(status.rows) == 150
    counted = r"Test results: 0 of \d+ rows filled in, in 150 of 150 plans\."
    assert re.search(counted, status.summary())  # all 150 plans counted
    views = load_views(big_project)
    results = timed_project(
        "test results", lambda: [plan_results(v, big_project) for _, v in views]
    )
    assert all(r.state == "written" and r.total > 0 for r in results)
    diagram = load_blocks(big_project / "system.blocks.yaml")
    result = timed_project("blocks verify", lambda: verify(diagram, load_views(big_project)))
    assert result.errors == () and result.findings == ()

    def wires() -> Path:
        return write_project(read_interfaces(big_project), big_project.parent / "wires.ods")

    assert timed_project("wires --project", wires).is_file()
    plan = timed_project(
        "rename plan", lambda: project_rename.plan_device(big_project, "U01", "U01-NEW")
    )
    assert plan.files and not plan.empty


def _status_shown(window: Any, qapp: Any) -> None:
    """Wait until the System tab shows the status of its lines: a big project reads and compares
    its harnesses in a worker (LAG2-01), each step comes back as an event."""
    from PySide6.QtCore import QEventLoop

    editor = window.system.editor
    while editor is not None and editor.reading_harnesses():
        qapp.processEvents(QEventLoop.ProcessEventsFlag.WaitForMoreEvents)
    qapp.processEvents()


@pytest.mark.slow
@pytest.mark.gui
@pytest.mark.timeout(SLOW_TIMEOUT)
def test_the_system_tab_of_150_harnesses(big_project: Path, window: Any, qapp: Any) -> None:
    """R-PERF-07: the System tab shows the status of all links of the big project, shows it
    again after one harness was saved, and finds links by a part of a name. R-PERF-43: a
    harness of the project opens without a redraw of the System tab (LAG-02). R-PERF-44: a
    block moves and a field of a block changes in well under a second (LAG-01)."""

    def run(step: Callable[[], T]) -> Callable[[], T]:
        def go() -> T:
            out = step()
            qapp.processEvents()
            return out

        return go

    def opened() -> bool:  # until the lines show their status (read in a worker, LAG2-01)
        done = window.open_project(big_project)
        _status_shown(window, qapp)
        return done

    assert timed_project("System tab", opened)
    editor = window.system.editor
    assert editor is not None and editor.status is not None
    assert len(editor.views) == 150
    before = dict(editor.views)
    side = big_project / "H120.meta.yaml"
    side.write_text(side.read_text(encoding="utf-8") + "# saved again\n", encoding="utf-8")

    def again() -> None:  # until the lines show the new status (read in a worker, LAG4-04)
        window.system.refresh()
        assert editor.reading_harnesses()
        _status_shown(window, qapp)

    timed_project("System tab again", again, "one harness saved")
    after = dict(editor.views)
    assert after["H120.yml"] is not before["H120.yml"]
    assert all(after[n] is before[n] for n in before if n != "H120.yml")  # read once (R55)
    found = timed_project("find", run(lambda: window.find_in_diagram("power")), "power")
    assert len(found) == 75
    found = timed_project("find", run(lambda: window.find_in_diagram("H120")), "a harness")
    assert [f.item for f in found] == ["interface:IF-110"]
    # LAG-02: only the halo of the opened harness changes on the System tab, no redraw
    assert timed_project(
        "open a harness", run(lambda: window.open_file(big_project / "H120.yml")), "H120"
    )
    assert editor.open_harness == "H120.yml" and editor.status["IF-110"].highlight
    # LAG-01: a change on the System tab draws the diagram again with the places kept around
    # the blocks that did not move, and without verifying the harnesses again for a move
    name = editor.diagram.blocks[40].name
    box = editor.diagram.blocks[40].box
    editor.canvas.select([f"block:{name}"])
    qapp.processEvents()

    def move() -> None:
        editor.canvas.move_selection(40, 20)
        editor.canvas.finish_drawing()  # a drawing made in the worker counts too

    timed_project("move a block", run(move), name)
    moved = editor.diagram.block(name)
    assert box is not None and moved is not None and moved.box is not None
    assert (moved.box.x, moved.box.y) == (box.x + 40, box.y + 20)
    notes = editor.properties.block_notes

    def change_notes() -> None:
        notes.setText("checked in the big project")
        notes.editingFinished.emit()
        editor.canvas.finish_drawing()

    timed_project("change a field", run(change_notes), name)
    changed = editor.diagram.block(name)
    assert changed is not None and changed.notes == "checked in the big project"


# ---- the project steps since 6.37.0 (roadmap R190) -------------------------------------------
# The project-wide commands and windows that came after R55 (6.38.0): the values to fill in, the
# project report, Go to with the pins, signals and parts, the project retest, the project changes
# since a revision, a signal rename, a part's uses, the block list with its boundary sheets,
# export --project and the count of the values to fill in in the head of the System tab. They run
# on a copy of the big project in a local Git repository (`reworked_project`): tagged `v1` with
# the plans of 20 harnesses filled in, then a commit that reworks 10 of them. The baselines are the
# times of the first run of the CI job `performance` with these steps (ubuntu-24.04, PR 825, on a
# Xeon Platinum 8573C that took 1.21 times the fixed work of the usual runner), divided by 1.21, so
# that they are times of the usual runner as the baselines above; the limits are about twice these,
# with at least 1 s, as above. The speed fixes of R194 (PERF-01 to PERF-04) lowered the baselines
# of the values to fill in, the project report, the project diff and the head count to their times
# in the first CI job `performance` after the fixes (PR 829, on an EPYC 9V74 that took 1.54 times
# the fixed work of the usual runner), divided by 1.54, and the limits with them. R204 lowered the
# project report again to its time in the first CI job `performance` after it (PR 833, on an EPYC
# 9V45 that took 1.05 times the fixed work of the usual runner: 29.7 s), divided by 1.05.
CHANGES_BASELINE = {
    "drc --to-fill-in": 19.9,
    "project report": 28.3,
    "plan --retest --project": 5.2,
    "diff --project": 5.2,
    "parts used": 6.7,
    "blocks list --export": 7.7,
    "rename-signal --dry-run": 5.6,
    "rename-signal": 6.9,
    "export --project": 182.7,
    "head count": 7.0,
    "head count tick": 0.07,
    "go to (open)": 3.7,
    "go to (type)": 0.12,
}
CHANGES_LIMITS = {
    "drc --to-fill-in": 35.0,
    "project report": 57.0,
    "plan --retest --project": 10.4,
    "diff --project": 11.0,
    "parts used": 13.4,
    "blocks list --export": 15.4,
    "rename-signal --dry-run": 11.2,
    "rename-signal": 13.8,
    "export --project": 365.0,
    "head count": 12.0,
    "head count tick": 1.0,
    "go to (open)": 7.4,
    "go to (type)": 1.0,
}
# the steps of R190 together take longer than one test of REQ-PERF-01; with the allowance of the
# slowest runner too, and the making of the big project when the test runs alone
CHANGES_TIMEOUT = 1800
CHANGES_TITLE = "R190: the project steps since 6.37.0 on 150 harnesses"
FILLED = 20  # the harnesses whose plans hold test results
REWORKED = 10  # the first of them change after the tag
SHARED_IN = 30  # the harnesses whose pin 1 carries the shared signal of the generator


def timed_changes(name: str, step: Callable[[], T], what: str = "", repeat: int = 1) -> T:
    """`timed` for a step since 6.37.0 on the big project (`CHANGES_LIMITS`)."""
    return timed(name, step, what, CHANGES_LIMITS, CHANGES_TITLE, repeat)


def command(*args: str) -> tuple[int, str]:
    """Run `harness-design-studio ARGS` in this process; its exit code and its output (standard
    output and errors), which is not printed."""
    from hds.cli import main

    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = main(list(args))
    return code, out.getvalue()


def git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=EXAMPLE", "-c", "user.email=example@example.invalid", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


def _rework(yml: Path) -> None:
    """A rework of the harness `yml` as the generator wrote it: wires 1 and 2 of its first bundle
    swap their far-end pins, and its first connector gets another part number."""
    gen = _project_generator()
    data = yaml.safe_load(yml.read_text(encoding="utf-8"))
    first = data["connections"][0]
    far = first[2]
    end = next(iter(far))
    far[end][0], far[end][1] = far[end][1], far[end][0]
    connector = next(iter(data["connectors"].values()))
    connector["mpn"] += "-B"
    text = yaml.safe_dump(data, **gen.DUMP)
    yml.write_text(f"# {gen.NOTE}\n{text}", encoding="utf-8", newline="\n")


@pytest.fixture(scope="module")
def reworked_project(big_project: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A copy of the big project with its plans in `repo/harnesses`, a Git repository: the plans of
    the first `FILLED` harnesses hold a result in each test, the folder is committed and tagged
    `v1`, then the first `REWORKED` harnesses are reworked (`_rework`) and committed (not timed)."""
    from test_plan_results import edit_test_sheet

    from hds.ods import plan_results

    if shutil.which("git") is None:
        pytest.skip("Git is not installed")
    repo = tmp_path_factory.mktemp("repo")
    folder = repo / "harnesses"
    shutil.copytree(big_project, folder)
    ymls = sorted(folder.glob("*.yml"))
    for yml in ymls[:FILLED]:
        total = plan_results(load_harness(yml), folder).total
        edit_test_sheet(yml.with_suffix(".ods"), ["PASS"] * total)
    git(repo, "init", "-q")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "v1 (EXAMPLE)")
    git(repo, "tag", "v1")
    for yml in ymls[:REWORKED]:
        _rework(yml)
    git(repo, "commit", "-q", "-a", "-m", "rework (EXAMPLE)")
    return folder


@pytest.mark.slow
@pytest.mark.gui
@pytest.mark.timeout(SLOW_TIMEOUT)
def test_the_head_count_and_go_to_of_150_harnesses(
    reworked_project: Path, window: Any, qapp: Any
) -> None:
    """R-PERF-22 to R-PERF-24: the System tab of the big project counts the values to fill in of
    its 150 harnesses in idle time until the head shows the count; Go to… then lists every
    harness, link, connector, device pin, signal wire and part use, and filters them while a word
    is typed key by key. Before the test that writes into the project."""
    from PySide6.QtCore import QEventLoop
    from PySide6.QtTest import QTest

    from hds.gui.go_to import go_to_matches
    from hds.open_values import count_values

    assert window.open_project(reworked_project)
    _status_shown(window, qapp)
    editor = window.system.editor
    assert editor is not None and editor.verification is not None

    def settle() -> str:
        """The head once it shows the count: the window waits for the worker (each harness
        counted comes back as an event and the head says how far it is, PERF-04) until then."""
        while not re.search(r"\d+ values? to fill in", editor.counts.text()):
            qapp.processEvents(QEventLoop.ProcessEventsFlag.WaitForMoreEvents)
        return str(editor.counts.text())

    head = timed_changes("head count", settle, "until the head shows it")
    assert re.search(r"\d+ values to fill in", head), head
    # one job of the worker counts the biggest harness
    biggest = max(editor.views, key=lambda v: len(v[1].wires()))[0]
    view = load_harness(reworked_project / biggest, config_dir=reworked_project / "config")
    n = timed_changes(
        "head count tick", lambda: count_values(view), f"{biggest}, the biggest", repeat=REPEAT
    )
    assert n > 0

    def open_go_to() -> Any:
        dialog = window.show_go_to()
        qapp.processEvents()
        return dialog

    dialog = timed_changes("go to (open)", open_go_to, "pins, signals and parts")
    kinds = {t.kind for t in dialog.all}
    assert {"pin", "signal", "part"} <= kinds, kinds

    def type_word() -> int:
        dialog.text.clear()
        QTest.keyClicks(dialog.text, "S12_5")
        qapp.processEvents()
        return len(go_to_matches(dialog.all, dialog.text.text()))

    found = timed_changes("go to (type)", type_word, "S12_5, key by key", repeat=REPEAT)
    assert found > 0
    dialog.close()


@pytest.mark.slow
@pytest.mark.timeout(CHANGES_TIMEOUT)
def test_the_project_steps_since_6_37_of_150_harnesses(reworked_project: Path) -> None:
    """R-PERF-13 to R-PERF-21: the commands since 6.37.0 on the big project, the reading ones
    first, then those that write (a signal rename in 30 harnesses, export --project)."""
    from hds.project_report import read_report, write_report

    folder = reworked_project
    out = folder.parent / "out"
    gen = _project_generator()

    code, text = timed_changes(
        "drc --to-fill-in", lambda: command("drc", "--project", str(folder), "--to-fill-in")
    )
    assert code == 0, text
    assert re.search(r"\d+ values? to fill in", text), text

    def report() -> Path:
        return write_report(read_report(folder), out / "report.ods")

    assert timed_changes("project report", report).is_file()

    code, text = timed_changes(
        "plan --retest --project", lambda: command("plan", "--retest", "--project", str(folder))
    )
    assert code == 0, text
    assert f"retest: {REWORKED} of 150 harnesses changed since the filled-in plan" in text, text

    code, text = timed_changes(
        "diff --project",
        lambda: command(
            "diff", "--project", str(folder), "--rev", "v1", "--export", str(out / "diff.ods")
        ),
    )
    assert code == 1, text  # changes
    assert f"{REWORKED} changed, {150 - REWORKED} unchanged" in text, text
    assert (out / "diff.ods").is_file()

    code, text = timed_changes(
        "parts used", lambda: command("parts", "used", "EX-BUNDLE-20", "--project", str(folder))
    )
    assert code == 0, text
    assert text.count("EX-BUNDLE-20") > 100, text

    code, text = timed_changes(
        "blocks list --export",
        lambda: command("blocks", "list", str(folder), "--export", str(out / "blocks.ods")),
    )
    assert code == 0, text
    assert "Boundary" in "".join(ods_sheet_names(out / "blocks.ods"))

    new = "BUS_28V_MAIN_A"
    code, text = timed_changes(
        "rename-signal --dry-run",
        lambda: command("rename-signal", gen.SHARED, new, "--project", str(folder), "--dry-run"),
    )
    assert code == 0 and f"in {SHARED_IN} harnesses" in text, text
    code, text = timed_changes(
        "rename-signal", lambda: command("rename-signal", gen.SHARED, new, "--project", str(folder))
    )
    assert code == 0, text
    changed = [p for p in folder.glob("*.yml") if new in p.read_text(encoding="utf-8")]
    assert len(changed) == SHARED_IN

    code, text = timed_changes(
        "export --project", lambda: command("export", "--project", str(folder))
    )
    assert code == 1, text  # the filled-in plans are not replaced
    assert text.count("nothing written") == FILLED, text
    assert text.count("wrote 7 files") == 150 - FILLED, text


# ---- the fixes of R55 (in the default run) ------------------------------------------------------


@pytest.fixture
def small_project(tmp_path: Path) -> Path:
    gen = _project_generator()
    gen.write(tmp_path, gen.Size(blocks=6, subsystems=2, harnesses=7, pairs=2, open=1))
    return tmp_path


def test_the_tie_rule_parses_each_sidecar_once_for_a_folder(
    small_project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-08: the rule `interface-tie` of each harness of a folder reads the sidecars of the
    other harnesses, but parses each one once while its text stays; an edit is seen at once,
    also one that keeps the size and the time of the file."""
    from hds.drc import diagram_rules

    parsed: list[str] = []
    real = diagram_rules.meta_from_text

    def counting(path: Path, text: str) -> Any:
        parsed.append(path.name)
        return real(path, text)

    monkeypatch.setattr(diagram_rules, "meta_from_text", counting)
    ymls = sorted(small_project.glob("*.yml"))
    for yml in ymls:
        report = run_drc(load_harness(yml))
        assert not [f for f in report.findings if f.rule_id == "interface-tie"], yml.name
    assert sorted(parsed) == sorted(f"{y.stem}.meta.yaml" for y in ymls)  # each once
    # H007 now claims IF-4, the interface of H006, too (same kind): H006 sees it at once
    side = small_project / "H007.meta.yaml"
    stat = side.stat()
    text = side.read_text(encoding="utf-8")
    side.write_text(text.replace("IF-5", "IF-4"), encoding="utf-8")
    os.utime(side, ns=(stat.st_atime_ns, stat.st_mtime_ns))  # same size and time
    report = run_drc(load_harness(small_project / "H006.yml"))
    assert any(f.rule_id == "interface-tie" and "H007" in f.message for f in report.findings), (
        report.findings
    )


def test_the_view_cache_reads_again_only_the_changed_harnesses(small_project: Path) -> None:
    """R-PERF-08: the System tab reads the harnesses of the folder through `ViewCache`: the views
    of `load_views`, and after a save only the saved harness (its `.yml` or its sidecar) is read
    again; a new harness is read, one that went is gone, and one that cannot be read raises as
    `load_views` does."""
    from hds.connection_list import ProjectError, ViewCache, load_views

    cache = ViewCache()
    first = dict(cache.load(small_project))
    plain = dict(load_views(small_project))
    assert list(first) == list(plain)
    assert all(first[n].yaml_data == plain[n].yaml_data for n in plain)
    assert all(first[n].meta == plain[n].meta for n in plain)
    again = dict(cache.load(small_project))
    assert all(again[n] is first[n] for n in first)
    side = small_project / "H003.meta.yaml"
    side.write_text(side.read_text(encoding="utf-8").replace("kind: EM", "kind: FM"), "utf-8")
    (small_project / "H005.yml").unlink()
    shutil.copy(small_project / "H004.yml", small_project / "H099.yml")
    after = dict(cache.load(small_project))
    assert after["H003.yml"].meta.harness.kind == "FM"
    assert "H005.yml" not in after and "H099.yml" in after
    assert all(after[n] is first[n] for n in first if n not in ("H003.yml", "H005.yml"))
    (small_project / "H002.yml").write_text("connectors: [", encoding="utf-8")
    with pytest.raises(ProjectError, match="H002.yml"):
        cache.load(small_project)


# ---- the library of a project on each change (LAG-05) ----------------------------------------
# The check of the box connectors (`port-not-on-device`) runs in the comparison of every change on
# the System tab. Before LAG-05 it read `library.json` and listed the library folder once for each
# box connector of each harness (30 times in the example project: +100 ms on each change with a
# library of 312 devices, more with a company library). The baseline is a local time (a container,
# Python 3.13) until the first CI run of the job `performance` with it; the limit is at least 1 s,
# as above.
LIBRARY_BASELINE = {"box connectors": 0.01}
LIBRARY_LIMITS = {"box connectors": 1.0}
LIBRARY_TITLE = "LAG-05: the example project with a library of 312 devices"
LIBRARY_DEVICES = 300  # added to the 12 of the example


@pytest.fixture
def big_library_project(tmp_path: Path) -> Path:
    """The example project with `LIBRARY_DEVICES` more devices in its library (copies of one of
    its devices under EXAMPLE names)."""
    folder = tmp_path / "flatsat"
    shutil.copytree(ROOT / "src" / "hds" / "examples" / "flatsat", folder)
    library = folder / "library"
    first = sorted(library.glob("*.yml"))[0]
    for k in range(LIBRARY_DEVICES):
        shutil.copy(first, library / f"EXAMPLE-DEV{k:03d}.yml")
    return folder


def test_the_library_limits_catch_a_step_that_becomes_twice_as_slow() -> None:
    assert set(LIBRARY_LIMITS) == set(LIBRARY_BASELINE)
    for step, limit in LIBRARY_LIMITS.items():
        assert LIBRARY_BASELINE[step] < limit <= max(2.2 * LIBRARY_BASELINE[step], 1.0), step


def test_the_box_connector_check_lists_the_library_folder_once(
    big_library_project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-50: the check of the box connectors of all harnesses of a folder lists the library
    folder once and looks each device up once, however many box connectors name it; it finds
    what a lookup for each box connector finds; a device added afterwards is seen by the next
    check."""
    from hds.block_verify import port_not_on_device
    from hds.blocks import load_blocks
    from hds.config import library_config
    from hds.connection_list import load_views
    from hds.drc import diagram_rules

    folder = big_library_project
    library = (folder / "library").resolve()
    side = folder / "W101.meta.yaml"  # J2 of the PCDU -> J9, a connector the PCDU does not have
    side.write_text(
        side.read_text(encoding="utf-8").replace("mates_connector: J2", "mates_connector: J9"),
        encoding="utf-8",
    )
    diagram = load_blocks(folder / "system.blocks.yaml")
    views = load_views(folder)
    listed: list[Path] = []
    real_scandir = library_config.os.scandir

    def counting(path: Any) -> Any:
        if Path(path).resolve() == library:
            listed.append(Path(path))
        return real_scandir(path)

    looked: list[str] = []
    real_lookup = diagram_rules.device_connectors

    def lookup(config: Path | None, device: str) -> Any:
        looked.append(device)
        return real_lookup(config, device)

    monkeypatch.setattr(library_config.os, "scandir", counting)
    monkeypatch.setattr("hds.block_verify.device_connectors", lookup)
    uses = [(d, b) for _, v in views for d, b, _c in diagram_rules.box_uses(v)]
    found = port_not_on_device(diagram, views)
    assert len(listed) == 1, listed
    assert sorted(looked) == sorted({d for d, _ in uses if diagram.block(d) is not None})
    assert len(uses) > len(looked) > 1  # several box connectors name the same device
    assert [f.target for f in found] == ["PCDU J9"]
    # a lookup for each box connector, outside a check, lists the folder each time and finds
    # the same
    listed.clear()
    missing = set()
    for device, b in uses:
        block = diagram.block(device)
        got = real_lookup(folder / "config", block.library or device) if block else None
        if got and b not in got:
            missing.add(f"{device} {b}")
    assert missing == {"PCDU J9"} and len(listed) == len(uses)
    # the PCDU gets a connector J9 in its library file: the next check sees it
    pcdu = folder / "library" / "PCDU.yml"
    pcdu.write_text(
        pcdu.read_text(encoding="utf-8").replace("connectors:\n", "connectors:\n  J9: {}\n", 1),
        encoding="utf-8",
    )
    assert port_not_on_device(diagram, views) == []


@pytest.mark.slow
@pytest.mark.timeout(SLOW_TIMEOUT)
def test_the_box_connector_check_of_a_library_of_312_devices(big_library_project: Path) -> None:
    """R-PERF-50: the check of the box connectors of the example project, which runs on each
    change on its System tab, with a library of 312 devices."""
    from hds.block_verify import port_not_on_device
    from hds.blocks import load_blocks
    from hds.connection_list import load_views

    diagram = load_blocks(big_library_project / "system.blocks.yaml")
    views = load_views(big_library_project)
    found = timed(
        "box connectors",
        lambda: port_not_on_device(diagram, views),
        "312 devices",
        LIBRARY_LIMITS,
        LIBRARY_TITLE,
        repeat=REPEAT,
    )
    assert found == []


# ---- opening a project beside its plans (LAG-04) ---------------------------------------------
# Opening the big project read the plan of each harness in the window thread for the test results
# of the head (about half of the 8-12 s the window was frozen). The plans are now read in a worker
# while the System tab shows: "open" is the time the window is held, "plans" the time until the
# head shows the results of all 150 plans. The baselines are local times (a container, Python
# 3.13) until the first CI run of the job `performance` with them; the limits are about twice
# these, as above.
OPEN_BASELINE = {"open": 3.3, "plans": 8.4}
OPEN_LIMITS = {"open": 7.0, "plans": 18.0}
OPEN_TITLE = "LAG-04: opening a project of 150 harnesses with plans"


def test_the_open_limits_catch_a_step_that_becomes_twice_as_slow() -> None:
    assert set(OPEN_LIMITS) == set(OPEN_BASELINE)
    for step, limit in OPEN_LIMITS.items():
        assert OPEN_BASELINE[step] < limit <= max(2.2 * OPEN_BASELINE[step], 1.0), step


@pytest.mark.slow
@pytest.mark.gui
@pytest.mark.timeout(SLOW_TIMEOUT)
def test_the_system_tab_opens_beside_the_plans_of_150_harnesses(
    big_project: Path, window: Any, qapp: Any, tmp_path: Path
) -> None:
    """R-PERF-51: the System tab of the big project shows before its plans are read (the head
    says that they are read), and then shows the test results of all 150 plans, the same as
    `plan_results` of each harness gives."""
    from hds.connection_list import load_views
    from hds.gui import strings as S
    from hds.ods import plan_results, results_short

    folder = tmp_path / "project"
    shutil.copytree(big_project, folder)

    def opened() -> Any:
        window.open_project(folder)
        qapp.processEvents()
        return window.system.editor

    editor = timed("open", opened, "the window held", OPEN_LIMITS, OPEN_TITLE)
    _status_shown(window, qapp)  # the harnesses are read and compared beside it (LAG2-01)
    assert editor is not None and editor.status is not None and len(editor.views) == 150
    assert editor.tests_head == S.SYS_TESTS_READING_HEAD  # read beside the window

    def plans_read() -> str:
        """The head once it shows the results: the window waits for the worker (each plan read
        comes back as an event) until then."""
        from PySide6.QtCore import QEventLoop

        while editor._plans.reading:
            qapp.processEvents(QEventLoop.ProcessEventsFlag.WaitForMoreEvents)
        return str(editor.tests_head)

    head = timed("plans", plans_read, "until the head shows them", OPEN_LIMITS, OPEN_TITLE)
    results = [plan_results(v, folder) for _, v in load_views(folder)]
    # the head short (VIS10-19), the plans counted in the tooltip line
    assert head == results_short(results) and "in 150 of 150 plans" in editor.tests_line
    assert head in editor.counts.text()


# ---- the Preview of a harness with pictures (LAG-06) -----------------------------------------
# WireViz embeds each picture of a connector or cable once per use, so 12 uses of a 4.9 MB photo
# give an SVG of about 80 MB. Qt read it for the picture in the window thread: about 2 s with the
# window held after each change. It is now read beside the window. "hold" is the longest time the
# window did not answer from a change to the new picture. The baseline is a local time (a
# container, Python 3.13) until the first CI run of the job `performance` with it; the limit is
# at least 1 s, as above (2 s before LAG-06 fails it).
PICTURE_BASELINE = {"hold": 0.12}
PICTURE_LIMITS = {"hold": 1.0}
PICTURE_TITLE = "LAG-06: the Preview of a harness with 12 uses of a 4.9 MB photo"


def test_the_picture_limits_catch_a_step_that_becomes_twice_as_slow() -> None:
    assert set(PICTURE_LIMITS) == set(PICTURE_BASELINE)
    for step, limit in PICTURE_LIMITS.items():
        assert PICTURE_BASELINE[step] < limit <= max(2.2 * PICTURE_BASELINE[step], 1.0), step


def _photo_harness(folder: Path) -> Path:
    """12 connectors with the same EXAMPLE photo (1500 x 1100 noise, about 4.9 MB as PNG), joined
    in pairs by 6 cables: a pure WireViz harness."""
    import random

    from PIL import Image

    noise = random.Random(1).randbytes(1500 * 1100 * 3)
    Image.frombytes("RGB", (1500, 1100), noise).save(folder / "photo.png")
    data: dict[str, Any] = {"connectors": {}, "cables": {}, "connections": []}
    for k in range(1, 13):
        data["connectors"][f"X{k}"] = {"pinlabels": ["A", "B"], "image": {"src": "photo.png"}}
    for k in range(1, 7):
        data["cables"][f"W{k}"] = {"wirecount": 2, "colors": ["RD", "BK"]}
        data["connections"].append(
            [{f"X{2 * k - 1}": [1, 2]}, {f"W{k}": [1, 2]}, {f"X{2 * k}": [1, 2]}]
        )
    path = folder / "photos.yml"
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return path


@pytest.mark.slow
@pytest.mark.gui
@pytest.mark.timeout(SLOW_TIMEOUT)
def test_the_preview_of_a_harness_with_pictures_keeps_the_window_answering(
    window: Any, qapp: Any, tmp_path: Path
) -> None:
    """R-PERF-52: after a change of a harness whose SVG holds 12 uses of a 4.9 MB photo, the
    window keeps answering until the new picture shows (it was held for about 2 s): the longest
    time between two ticks of a 5 ms timer of the window is held against the limit."""
    from PySide6.QtCore import QTimer

    path = _photo_harness(tmp_path)
    assert window.open_file(path)
    pane = window.preview
    window.tabs.setCurrentIndex(window.tabs.indexOf(pane))

    def settle(until: Callable[[], bool]) -> None:
        """Run the window until `until()`: each drawing and reading comes back as an event."""
        from PySide6.QtCore import QEventLoop

        while not until():
            qapp.processEvents(QEventLoop.ProcessEventsFlag.WaitForMoreEvents)

    settle(lambda: bool(pane.last_svg) and not pane.busy)
    assert len(pane.last_svg) > 50_000_000  # the photo is in the SVG once per use
    gaps: list[float] = []
    last = [time.perf_counter()]

    def beat() -> None:
        now = time.perf_counter()
        gaps.append(now - last[0])
        last[0] = now

    timer = QTimer()
    timer.timeout.connect(beat)
    holds = []
    for colour in ("VT", "RD", "BU"):  # the shortest of three counts, as the steps above
        before = pane.last_svg
        last[0] = time.perf_counter()
        gaps.clear()
        timer.start(5)
        window.store.apply("colour", lambda d, c=colour: d.set_wire("W1", 1, colour=c))
        settle(lambda b=before: pane.last_svg is not b and not pane.busy)  # type: ignore[misc]
        timer.stop()
        assert pane.last_svg is not before and pane.svg_widget.renderer().isValid()
        holds.append(max(gaps))
    hold = min(holds)
    speed = runner()
    allowed = PICTURE_LIMITS["hold"] * speed.allowance
    runs = ", ".join(f"{h:.2f}" for h in holds)
    print(
        f"LAG-06 hold (change to new picture): {hold:.2f} s (runs {runs}) (limit {allowed:.1f} s)"
    )
    _summary(
        f"| hold (change to new picture) | {hold:.2f} (runs {runs}) | {allowed:.1f} |",
        PICTURE_TITLE,
    )
    assert hold < allowed, f"the window was held {hold:.2f} s (runs {runs}); limit {allowed:.1f} s"


# ---- an edit of a harness of a big project --------------------------------------------------
# The inspector shows the interfaces the harness implements after each edit; it read and parsed
# the block diagram of the project twice each time (80 blocks: 25-35 ms of each edit, more with
# an antivirus that looks at each opened file). Now the diagram is read again only when it changed.
EDIT_BASELINE = {"harness edit": 0.0015}
EDIT_LIMITS = {"harness edit": 0.01}
EDIT_TITLE = "An edit of a harness of the big project (80 blocks)"


def test_the_edit_limits_catch_a_step_that_becomes_twice_as_slow() -> None:
    assert set(EDIT_LIMITS) == set(EDIT_BASELINE)
    for step, limit in EDIT_LIMITS.items():
        assert EDIT_BASELINE[step] < limit <= max(2.2 * EDIT_BASELINE[step], 1.0), step


@pytest.mark.slow
@pytest.mark.gui
@pytest.mark.timeout(SLOW_TIMEOUT)
def test_an_edit_of_a_harness_of_the_big_project(window: Any, big_project: Path) -> None:
    """R-PERF-54: an edit of a harness of the big project (a wire colour) takes the window
    thread a few ms: the block diagram is not read again for the inspector."""
    path = sorted(big_project.glob("*.yml"))[0]
    assert window.open_file(path)
    window.store.select([])
    cable = next(iter(window.store.doc.data["cables"]))
    times = []
    for colour in ("VT", "RD", "BU", "GN"):
        start = time.perf_counter()
        window.store.apply("colour", lambda d, c=colour: d.set_wire(cable, 1, colour=c))
        times.append(time.perf_counter() - start)
    window.store.undo_stack.setClean()
    best = min(times[1:])  # the first edit reads the diagram once
    allowed = EDIT_LIMITS["harness edit"] * runner().allowance
    shown = ", ".join(f"{t * 1000:.0f}" for t in times)
    print(f"harness edit: {best * 1000:.1f} ms (runs {shown}) (limit {allowed * 1000:.0f} ms)")
    _summary(f"| harness edit | {best:.3f} (runs {shown} ms) | {allowed:.3f} |", EDIT_TITLE)
    assert best < allowed, f"an edit took {best * 1000:.0f} ms (runs {shown}); limit {allowed:.3f}"


# LAG2-03: Enter in the Name field of the Inspector (a connector rename). The rename parsed the
# sidecar of every harness of the folder to find the partners that name the connector, and the
# Inspector was built twice (for the change and for the new selection): 0.17-0.26 s on each
# Enter in a harness of the big project here, 0.3-1.5 s on Windows. Now only the sidecars whose
# text can name the harness are parsed, and the panel is built once (0.04 s).
RENAME_BASELINE = {"rename": 0.04}
RENAME_LIMITS = {"rename": 0.1}
RENAME_TITLE = "LAG2-03: Enter in the Name field of a connector of the big project"


def test_the_rename_limits_catch_a_step_that_becomes_twice_as_slow() -> None:
    assert set(RENAME_LIMITS) == set(RENAME_BASELINE)
    for step, limit in RENAME_LIMITS.items():
        assert RENAME_BASELINE[step] < limit <= max(2.2 * RENAME_BASELINE[step], 1.0), step


@pytest.mark.slow
@pytest.mark.gui
@pytest.mark.timeout(SLOW_TIMEOUT)
def test_enter_in_the_name_of_a_connector_of_the_big_project(
    window: Any, big_project: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-80: Enter in the Name field of the Inspector renames the connector (with the
    check of the 150 sidecars of the folder for partners that name it) in the window thread in
    a fraction of the time it took."""
    from PySide6.QtWidgets import QLineEdit

    from hds.gui.commands import conn_id

    folder = tmp_path / "project"
    shutil.copytree(big_project, folder)
    asked: list[str] = []
    monkeypatch.setattr(window, "ask_carry", lambda plan, *a, **k: asked.append(a[0]) or False)
    path = sorted(folder.glob("*.yml"))[0]
    assert window.open_file(path)
    old = next(iter(window.store.doc.connectors))
    times = []
    for n in range(4):
        new = f"{old}_N{n}"
        window.store.select([conn_id(old)])
        editor = window.inspector.editors["id"]
        assert isinstance(editor, QLineEdit)
        editor.setText(new)
        editor.setModified(True)
        start = time.perf_counter()
        editor.editingFinished.emit()
        times.append(time.perf_counter() - start)
        assert new in window.store.doc.connectors and window.store.selection == [conn_id(new)]
        old = new
    window.store.undo_stack.setClean()
    best = min(times)
    allowed = RENAME_LIMITS["rename"] * runner().allowance
    shown = ", ".join(f"{t * 1000:.0f}" for t in times)
    print(f"rename: {best * 1000:.0f} ms (runs {shown}) (limit {allowed * 1000:.0f} ms)")
    _summary(f"| rename | {best:.3f} (runs {shown} ms) | {allowed:.3f} |", RENAME_TITLE)
    assert best < allowed, f"a rename took {best * 1000:.0f} ms (runs {shown}); limit {allowed:.3f}"


# LAG-07: the Preview of a big harness (1,200 wires, an SVG of some MB). Each paint of the
# fitted picture drew the whole SVG in the window thread (100-200 ms): the item kept its drawing
# only up to 1024 x 768, and the first paint of each new picture drew it too. Now the item keeps
# its drawing while the whole picture fits, and the reader draws a new picture for the fitted view.
BIG_PREVIEW_BASELINE = {"paint": 0.005}
BIG_PREVIEW_LIMITS = {"paint": 0.05}
BIG_PREVIEW_TITLE = "LAG-07: the Preview of a harness of 1,200 wires"


def test_the_big_preview_limits_catch_a_step_that_becomes_twice_as_slow() -> None:
    assert set(BIG_PREVIEW_LIMITS) == set(BIG_PREVIEW_BASELINE)
    for step, limit in BIG_PREVIEW_LIMITS.items():
        baseline = BIG_PREVIEW_BASELINE[step]
        assert baseline < limit <= max(2.2 * baseline, 1.0), step


@pytest.mark.slow
@pytest.mark.gui
@pytest.mark.timeout(SLOW_TIMEOUT)
def test_the_preview_of_a_big_harness_paints_without_drawing_the_svg_again(
    window: Any, qapp: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-53: the Preview of a harness of 1,200 wires in a window of 1600 x 1000: from a
    change to the new picture, the longest paint of the picture (the "out of date" line shown
    over it, the first paint of the new picture) takes the window thread a few ms, not the
    100-200 ms of drawing the whole SVG again."""
    from PySide6.QtCore import QEventLoop
    from PySide6.QtWidgets import QGraphicsView

    from hds.gui import preview_pane

    paints: list[float] = []

    def paint_event(view: Any, event: Any) -> None:
        start = time.perf_counter()
        QGraphicsView.paintEvent(view, event)
        paints.append(time.perf_counter() - start)

    monkeypatch.setattr(preview_pane.SvgView, "paintEvent", paint_event, raising=False)
    gen = _project_generator()
    path = tmp_path / "BIG.yml"
    data = gen.harness_yaml("BIG", 1, 1200, "X1", "X2")
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    window.resize(1600, 1000)
    assert window.open_file(path)
    pane = window.preview
    window.tabs.setCurrentIndex(window.tabs.indexOf(pane))

    def settle(until: Callable[[], bool]) -> None:
        while not until():
            qapp.processEvents(QEventLoop.ProcessEventsFlag.WaitForMoreEvents)

    def calm() -> None:
        """Run the events that wait (the paints after the picture)."""
        for _ in range(3):
            qapp.processEvents()

    settle(lambda: bool(pane.last_svg) and not pane.busy)
    calm()
    assert len(pane.last_svg) > 1_000_000 and paints  # the first picture was painted
    longest = []
    for colour in ("VT", "RD", "BU"):  # the shortest of three counts, as the steps above
        before = pane.last_svg
        paints.clear()
        window.store.apply("colour", lambda d, c=colour: d.set_wire("W1", 1, colour=c))
        settle(lambda b=before: pane.last_svg is not b and not pane.busy)  # type: ignore[misc]
        calm()
        assert paints, "the new picture was not painted"
        longest.append(max(paints))
    best = min(longest)
    allowed = BIG_PREVIEW_LIMITS["paint"] * runner().allowance
    shown = ", ".join(f"{s * 1000:.0f}" for s in longest)
    print(f"LAG-07 paint: {best * 1000:.0f} ms (runs {shown}) (limit {allowed * 1000:.0f} ms)")
    _summary(f"| longest paint | {best:.3f} (runs {shown} ms) | {allowed:.3f} |", BIG_PREVIEW_TITLE)
    assert best < allowed, f"a paint took {best * 1000:.0f} ms (runs {shown}); limit {allowed:.3f}"


# LAG2-07: a switch to the Preview tab of a harness of 1,200 wires. Each switch drew the whole
# diagram again (its WireViz parse beside the window slowed the switch), and from the System tab,
# whose page has no Inspector beside it, the view changed its size twice and the SVG item drew the
# whole SVG in the window thread each time (about 0.3 s here, 98-192 ms on Windows with smaller
# harnesses). Now an up-to-date picture shows as it is, and a new size is drawn beside the window.
PREVIEW_SWITCH_BASELINE = {"switch": 0.03}
PREVIEW_SWITCH_LIMITS = {"switch": 0.1}
PREVIEW_SWITCH_TITLE = "LAG2-07: a switch to the Preview tab of a harness of 1,200 wires"


def test_the_preview_switch_limits_catch_a_step_that_becomes_twice_as_slow() -> None:
    assert set(PREVIEW_SWITCH_LIMITS) == set(PREVIEW_SWITCH_BASELINE)
    for step, limit in PREVIEW_SWITCH_LIMITS.items():
        baseline = PREVIEW_SWITCH_BASELINE[step]
        assert baseline < limit <= max(2.2 * baseline, 1.0), step


# LAG2-06: the Pin matrix tab of a harness of 1,200 wires. Each switch to the tab after a change
# parsed the harness in the window thread (0.15-0.25 s here, 163-223 ms on Windows), and the first
# one sized each column over 1,000 rows (1.1-1.4 s in all). Now a big harness is read in a worker
# after the tab is painted, and a column is sized from its widest texts (the same widths).
PIN_MATRIX_BASELINE = {"switch": 0.04}
PIN_MATRIX_LIMITS = {"switch": 0.1}
PIN_MATRIX_TITLE = "LAG2-06: the Pin matrix tab of a harness of 1,200 wires"


def test_the_pin_matrix_limits_catch_a_step_that_becomes_twice_as_slow() -> None:
    assert set(PIN_MATRIX_LIMITS) == set(PIN_MATRIX_BASELINE)
    for step, limit in PIN_MATRIX_LIMITS.items():
        assert PIN_MATRIX_BASELINE[step] < limit <= max(2.2 * PIN_MATRIX_BASELINE[step], 1.0), step


@pytest.mark.slow
@pytest.mark.gui
@pytest.mark.timeout(SLOW_TIMEOUT)
def test_a_switch_to_the_preview_of_a_big_harness(
    window: Any, qapp: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-82: a switch from the System tab to the Preview tab of a harness of 1,200 wires,
    whose picture is up to date, holds the window thread a few tens of ms: the diagram is not
    drawn again, and the view of its new size shows the picture drawn beside the window."""
    from PySide6.QtCore import QEventLoop

    from hds.gui import preview_pane

    starts: list[int] = []
    real = preview_pane.PreviewPane._start

    def counted(pane: Any) -> None:
        starts.append(1)
        real(pane)

    monkeypatch.setattr(preview_pane.PreviewPane, "_start", counted)
    gen = _project_generator()
    path = tmp_path / "BIG.yml"
    data = gen.harness_yaml("BIG", 1, 1200, "X1", "X2")
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    window.resize(1600, 1000)
    assert window.open_file(path)
    pane = window.preview
    preview = window.tabs.indexOf(pane)

    def settle(until: Callable[[], bool]) -> None:
        while not until():
            qapp.processEvents(QEventLoop.ProcessEventsFlag.WaitForMoreEvents)

    def calm() -> None:
        settle(lambda: not pane.busy and not pane._redrawing)
        for _ in range(3):
            qapp.processEvents()

    window.tabs.setCurrentIndex(preview)
    settle(lambda: bool(pane.last_svg) and not pane.busy)
    calm()
    drawn = len(starts)
    times = []
    for _ in range(4):
        window.tabs.setCurrentIndex(0)  # the System tab
        calm()
        start = time.perf_counter()
        window.tabs.setCurrentIndex(preview)
        qapp.processEvents()
        times.append(time.perf_counter() - start)
        calm()
        assert pane.svg_widget.has_drawing  # the picture drawn beside the window shows
    assert len(starts) == drawn  # not drawn again
    best = min(times)
    allowed = PREVIEW_SWITCH_LIMITS["switch"] * runner().allowance
    shown = ", ".join(f"{t * 1000:.0f}" for t in times)
    print(f"Preview switch: {best * 1000:.0f} ms (runs {shown}) (limit {allowed * 1000:.0f} ms)")
    row = f"| Preview switch | {best:.3f} (runs {shown} ms) | {allowed:.3f} |"
    _summary(row, PREVIEW_SWITCH_TITLE)
    assert best < allowed, f"a switch took {best * 1000:.0f} ms (runs {shown}); limit {allowed:.3f}"


@pytest.mark.slow
@pytest.mark.gui
@pytest.mark.timeout(SLOW_TIMEOUT)
def test_a_switch_to_the_pin_matrix_of_a_big_harness(
    window: Any, qapp: Any, tmp_path: Path
) -> None:
    """R-PERF-81: a switch to the Pin matrix tab of a harness of 1,200 wires after a change
    holds the window thread a few tens of ms (the tab, its paint); the rows of the change come
    from the worker and are the same as `pin_matrix` gives."""
    from hds.adapter import view_of
    from hds.gui.pin_matrix_tab import without_pictures
    from hds.pin_matrix import pin_matrix

    gen = _project_generator()
    path = tmp_path / "BIG.yml"
    path.write_text(
        yaml.safe_dump(gen.harness_yaml("BIG", 1, 1200, "X1", "X2"), sort_keys=False),
        encoding="utf-8",
    )
    window.resize(1600, 1000)
    assert window.open_file(path)
    tab = window.pin_matrix
    home = 0  # the System tab
    times = []
    for colour in ("VT", "RD", "BU", "GN"):
        window.tabs.setCurrentIndex(home)
        qapp.processEvents()
        window.store.apply("colour", lambda d, c=colour: d.set_wire("W1", 1, colour=c))
        qapp.processEvents()
        start = time.perf_counter()
        window.tabs.setCurrentIndex(window.tabs.indexOf(tab))
        qapp.processEvents()
        times.append(time.perf_counter() - start)
        tab.wait()
        doc = window.store.doc
        assert tab.model.matrix == pin_matrix(view_of(without_pictures(doc.data), doc.meta))
    window.store.undo_stack.setClean()
    best = min(times[1:])  # the first switch also sizes the columns
    allowed = PIN_MATRIX_LIMITS["switch"] * runner().allowance
    shown = ", ".join(f"{t * 1000:.0f}" for t in times)
    print(f"Pin matrix switch: {best * 1000:.0f} ms (runs {shown}) (limit {allowed * 1000:.0f} ms)")
    row = f"| Pin matrix switch | {best:.3f} (runs {shown} ms) | {allowed:.3f} |"
    _summary(row, PIN_MATRIX_TITLE)
    assert best < allowed, f"a switch took {best * 1000:.0f} ms (runs {shown}); limit {allowed:.3f}"


# LAG2-06: the Harness tab of a harness of 1,200 wires with a connector selected. Each switch to
# the tab laid out the Inspector, whose pin table measured every pin row of the connector for its
# width (72,648 calls of `CellTable.data`, 286-595 ms on Windows, 180-360 ms here before). The
# table measures its widest texts only since R-PERF-80; the canvas paint itself takes 13 ms.
HARNESS_TAB_BASELINE = {"switch": 0.045}
HARNESS_TAB_LIMITS = {"switch": 0.1}
HARNESS_TAB_TITLE = "LAG2-06: the Harness tab of a harness of 1,200 wires, a connector selected"


def test_the_harness_tab_limits_catch_a_step_that_becomes_twice_as_slow() -> None:
    assert set(HARNESS_TAB_LIMITS) == set(HARNESS_TAB_BASELINE)
    for step, limit in HARNESS_TAB_LIMITS.items():
        baseline = HARNESS_TAB_BASELINE[step]
        assert baseline < limit <= max(2.2 * baseline, 1.0), step


@pytest.mark.slow
@pytest.mark.gui
@pytest.mark.timeout(SLOW_TIMEOUT)
def test_a_switch_to_the_harness_tab_of_a_big_harness(
    window: Any, qapp: Any, tmp_path: Path
) -> None:
    """R-PERF-84: a switch from the System tab to the Harness tab of a harness of 1,200 wires,
    with a connector of 1,200 pins selected in the Inspector, holds the window thread well under
    0.1 s: the pin table of the Inspector is not measured row by row."""
    gen = _project_generator()
    path = tmp_path / "BIG.yml"
    path.write_text(
        yaml.safe_dump(gen.harness_yaml("BIG", 1, 1200, "X1", "X2"), sort_keys=False),
        encoding="utf-8",
    )
    window.resize(1600, 1000)
    assert window.open_file(path)
    harness = window.tabs.indexOf(window.harness_page)
    window.tabs.setCurrentIndex(harness)
    window.store.select(["conn:X1"])
    qapp.processEvents()
    from hds.gui.cell_table import CellTable

    tables = [t for t in window.inspector.findChildren(CellTable) if t.isVisible()]
    assert max(t.model().rowCount() for t in tables) == 1200  # the pin table of X1
    times = []
    for _ in range(4):
        window.tabs.setCurrentIndex(0)  # the System tab
        for _ in range(3):
            qapp.processEvents()
        start = time.perf_counter()
        window.tabs.setCurrentIndex(harness)
        qapp.processEvents()
        times.append(time.perf_counter() - start)
    assert window.store.selection == ["conn:X1"]
    best = min(times)
    allowed = HARNESS_TAB_LIMITS["switch"] * runner().allowance
    shown = ", ".join(f"{t * 1000:.0f}" for t in times)
    print(
        f"Harness tab switch: {best * 1000:.0f} ms (runs {shown}) (limit {allowed * 1000:.0f} ms)"
    )
    row = f"| Harness tab switch | {best:.3f} (runs {shown} ms) | {allowed:.3f} |"
    _summary(row, HARNESS_TAB_TITLE)
    assert best < allowed, f"a switch took {best * 1000:.0f} ms (runs {shown}); limit {allowed:.3f}"


# R232: a connector of 1,200 pins. Enter in its Name field made its block on the canvas again,
# routed its 1,200 wires again and made the pin table of the Inspector again (570-630 ms here,
# 0.3-0.4 s on Windows after R-PERF-80); the block and the table now take the new name. The
# opening of the harness measured every Wires table cell of 1,000 rows by Qt and read the
# harness with WireViz three times (2.0-2.1 s here, 1.2-1.8 s on Windows). LAG3-03: the label
# of the block names the connector, so the block was made again all the same, and the Inspector
# made its fields again (0.21 s here, 0.46 s on Windows); the block and the fields stay (0.09 s).
BIG_CONNECTOR_BASELINE = {"rename": 0.09, "open": 0.7}
BIG_CONNECTOR_LIMITS = {"rename": 0.2, "open": 1.5}
BIG_CONNECTOR_TITLE = "R232: a harness of 1,200 wires, its connector of 1,200 pins"


def test_the_big_connector_limits_catch_a_step_that_becomes_twice_as_slow() -> None:
    assert set(BIG_CONNECTOR_LIMITS) == set(BIG_CONNECTOR_BASELINE)
    for step, limit in BIG_CONNECTOR_LIMITS.items():
        baseline = BIG_CONNECTOR_BASELINE[step]
        assert baseline < limit <= max(2.2 * baseline, 1.0), step


@pytest.mark.slow
@pytest.mark.gui
@pytest.mark.timeout(SLOW_TIMEOUT)
def test_a_big_connector_opens_and_takes_a_new_name(window: Any, qapp: Any, tmp_path: Path) -> None:
    """R-PERF-86, R-PERF-92: the opening of a harness of 1,200 wires, and Enter in the Name field
    of its connector of 1,200 pins in the Inspector, each well under the time they took: the
    canvas block (also of another width) and the fields of the Inspector take the new name, the
    Wires table measures its widest texts."""
    from PySide6.QtWidgets import QLineEdit

    from hds.gui.commands import conn_id

    gen = _project_generator()
    paths = [tmp_path / f"BIG{n}.yml" for n in (1, 2)]
    for path in paths:
        path.write_text(
            yaml.safe_dump(gen.harness_yaml(path.stem, 1, 1200, "X1", "X2"), sort_keys=False),
            encoding="utf-8",
        )
    window.resize(1600, 1000)
    window.tabs.setCurrentIndex(window.tabs.indexOf(window.harness_page))
    opened = []
    for n in range(4):
        start = time.perf_counter()
        assert window.open_file(paths[n % 2])
        qapp.processEvents()
        opened.append(time.perf_counter() - start)
    assert len(window.store.wires()) == 1200
    renamed = []
    old = "X1"
    for n in range(4):
        new = f"X1_N{n}"
        window.store.select([conn_id(old)])
        qapp.processEvents()
        editor = window.inspector.editors["id"]
        assert isinstance(editor, QLineEdit)
        editor.setText(new)
        editor.setModified(True)
        start = time.perf_counter()
        editor.editingFinished.emit()
        qapp.processEvents()
        renamed.append(time.perf_counter() - start)
        assert window.store.selection == [conn_id(new)]
        assert window.inspector.pin_panel is not None
        assert window.inspector.pin_panel.model.rowCount() == 1200
        old = new
    window.store.undo_stack.setClean()
    for step, times in (("open", opened), ("rename", renamed)):
        best = min(times)
        allowed = BIG_CONNECTOR_LIMITS[step] * runner().allowance
        shown = ", ".join(f"{t * 1000:.0f}" for t in times)
        print(f"big connector {step}: {best * 1000:.0f} ms (runs {shown}) (limit {allowed:.3f})")
        _summary(f"| {step} | {best:.3f} (runs {shown} ms) | {allowed:.3f} |", BIG_CONNECTOR_TITLE)
        assert best < allowed, (
            f"{step} took {best * 1000:.0f} ms (runs {shown}); limit {allowed:.3f}"
        )
