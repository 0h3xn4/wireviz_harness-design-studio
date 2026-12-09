# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""REQ-PERF-01: a large generated harness (`tools/make_large_harness.py`: 200 units, 2,000
interfaces, 20,000 wires) through the adapter, the rules, the plan and its check, and the
Workbench: open, each typical edit (rename a signal, add a wire, delete a wire, change a wire
colour), undo, redo, a change of the selection, and redraw.

The timed tests have the marker `slow`. The default run leaves them out (`-m "not slow"` in
pyproject.toml); CI runs them in the job `performance` with `pytest -m slow`. Each test prints its
times. The limits are generous, about ten times the times measured on a developer computer, so
that a slow CI computer passes but a step that grows with the square of the wires (a plan of 500
wires took 40 s before 6.6.0) fails. The generated data is EXAMPLE data, not a design."""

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

# The limits in seconds. Measured on a developer computer for 20,000 wires (6.6.0): parse 7,
# rules 1.3, plan 34, plan check 60. The Workbench (6.7.0, off screen): open 8, each edit, undo
# and redo 0.3 to 0.8, a change of the selection 0.15, redraw 0.15. In 6.6.0 one edit took 14 s:
# the canvas and the Wires table were made again for each change.
LIMITS = {
    "parse": 90.0,
    "rules": 30.0,
    "plan": 400.0,
    "plan check": 600.0,
    "open": 90.0,
    "edit": 6.0,
    "undo": 6.0,
    "redo": 6.0,
    "select": 2.0,
    "redraw": 2.0,
}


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
    print(f"REQ-PERF-01 {label}: {seconds:.2f} s (limit {LIMITS[name]:.0f} s)")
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
    from hds.gui import main_window

    old = main_window.LOCK_FILES
    main_window.LOCK_FILES = False
    win = main_window.MainWindow()
    win.resize(1440, 900)
    win.show()
    qapp.processEvents()
    yield win
    win.store.undo_stack.setClean()
    win.close()
    main_window.LOCK_FILES = old


@pytest.mark.slow
@pytest.mark.gui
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
