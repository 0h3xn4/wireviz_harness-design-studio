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
so that a slow runner passes but a step that becomes twice as slow fails (AUD-72). The generated
data is EXAMPLE data, not a design."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import importlib  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
from collections.abc import Callable, Iterator  # noqa: E402
from pathlib import Path  # noqa: E402
from types import ModuleType  # noqa: E402
from typing import Any, TypeVar  # noqa: E402

import pytest  # noqa: E402

from hds.adapter import HarnessView, load_harness  # noqa: E402
from hds.drc import run_drc  # noqa: E402
from hds.ods import verify_plan, write_plan  # noqa: E402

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
# pytest-timeout (pyproject.toml: 120 s per test) would stop the rules, plan and check of 20,000
# wires before their own limits; the timed tests get the sum of their limits and a margin.
SLOW_TIMEOUT = 900


def _summary(row: str) -> None:
    """Add a row to the table of times in the GitHub job summary (only in GitHub Actions)."""
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not path:
        return
    new = not os.path.exists(path) or "| Step | Seconds | Limit |" not in Path(path).read_text(
        encoding="utf-8"
    )
    with open(path, "a", encoding="utf-8") as fh:
        if new:
            fh.write("\n### REQ-PERF-01: 20,000 wires\n\n")
            fh.write("| Step | Seconds | Limit |\n| --- | --- | --- |\n")
        fh.write(row + "\n")


def _generator() -> ModuleType:
    if str(TOOLS) not in sys.path:
        sys.path.insert(0, str(TOOLS))
    return importlib.import_module("make_large_harness")


def timed(name: str, step: Callable[[], T], what: str = "") -> T:
    """Run `step`, print its time and fail when it takes longer than its limit (`name`)."""
    start = time.perf_counter()
    result = step()
    seconds = time.perf_counter() - start
    label = f"{name} ({what})" if what else name
    line = f"REQ-PERF-01 {label}: {seconds:.2f} s (limit {LIMITS[name]:g} s)"
    print(line)
    _summary(f"| {label} | {seconds:.2f} | {LIMITS[name]:g} |")
    assert seconds < LIMITS[name], f"{label} took {seconds:.1f} s; the limit is {LIMITS[name]} s"
    return result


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
    for what, edit in edits:
        timed("edit", apply(what, edit), what)
    assert store.doc.data["cables"]["W1"]["colors"][0] == "VT"
    after = store.doc.to_yaml()
    for what, _ in reversed(edits):
        timed("undo", run(store.undo_stack.undo), what)
    assert store.doc.data["cables"]["W1"]["colors"][0] == "BK"
    for what, _ in edits:
        timed("redo", run(store.undo_stack.redo), what)
    assert store.doc.to_yaml() == after
    timed("select", run(lambda: store.select(["wire:W5:1"])), "one wire")
    timed("select", run(lambda: store.select(["conn:X7"])), "one connector")
    timed("select", run(lambda: store.select([])), "nothing")
    timed("redraw", run(window.canvas.viewport().repaint))
