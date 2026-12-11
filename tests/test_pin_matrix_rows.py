# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The Pin matrix rows of the Workbench (`hds.pin_matrix`) are the cells of the sheet *Pin
matrix* of the harness plan (`hds.ods.plan`), for the example harnesses, the bench fixture, a
harness with open ends, a pin with two wires and a solder joint, and a generated harness of
2,000 wires (also timed). All harness data is EXAMPLE data."""

from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest
from test_pin_matrix import MULTI

from hds.adapter import HarnessView, load_harness, view_of
from hds.ods.plan import matrix_head, pin_matrix_body
from hds.pin_matrix import NOT_CONNECTED, TO_FILL, colour_name, number_text, pin_matrix
from hds.yaml_writer import HarnessDoc

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = sorted((ROOT / "src" / "hds" / "examples").glob("*.yml"))
BENCH = ROOT / "tests" / "fixtures" / "bench.yml"


def _text(value: object) -> str:
    if isinstance(value, float | int) and not isinstance(value, bool):
        return number_text(float(value))
    return str(value)


def _plan_rows(view: HarnessView) -> tuple[tuple[str, ...], list[tuple[str, ...]]]:
    """The heading and the rows of the plan's Pin matrix sheet as texts, each row as wide as
    the heading."""
    head, _widths = matrix_head(view)
    rows = []
    for row in pin_matrix_body(view):
        cells = ["" if c is None else _text(c.value) for c in row]
        if len(row) == 1:  # the heading row of a block: one cell
            rows.append(tuple(cells))
            continue
        rows.append(tuple(cells + [""] * (len(head) - len(cells))))
    return head, rows


def _same_as_plan(view: HarnessView) -> None:
    matrix = pin_matrix(view)
    head, rows = _plan_rows(view)
    assert matrix.head == head
    assert [r.cells for r in matrix.rows] == rows


@pytest.mark.parametrize("path", [*EXAMPLES, BENCH], ids=lambda p: p.stem)
def test_the_rows_are_the_plan_sheet_of_each_example(path: Path) -> None:
    view = load_harness(path)
    _same_as_plan(view)
    assert pin_matrix(view).rows  # every example has a wire


def test_open_ends_two_wires_at_a_pin_and_a_pin_without_wire() -> None:
    view = view_of(MULTI)
    _same_as_plan(view)
    matrix = pin_matrix(view)
    j1 = [r for r in matrix.rows if r.connector == "J1" and r.kind == "pin"]
    assert [r.cells[0] for r in j1] == ["1", "1", "2", "3", "4"]  # pin 1 has two wires
    assert j1[3].cells[2] == NOT_CONNECTED and j1[3].wire is None
    assert j1[0].wire == ("W1", "1") and j1[1].wire == ("W2", "1")
    assert TO_FILL in j1[1].cells  # W2 has no colour: not invented
    assert "open end" in j1[4].cells  # J1:4 -> W1:3 ends on no connector
    heading = next(r for r in matrix.rows if r.kind == "heading")
    assert heading.cells[0].startswith("J1 · connector · type: D-sub")


def test_a_solder_joint_and_a_splice_are_blocks_after_the_connectors() -> None:
    doc = HarnessDoc()
    doc.add_connector("J1", "1-3")
    doc.add_connector("J2", "1-2")
    joint = doc.add_solder_joint(2)
    doc.add_wire(("J1", "1"), (joint, "IN1"))
    doc.add_wire(("J1", "2"), (joint, "IN2"))
    doc.add_wire((joint, "OUT"), ("J2", "1"))
    view = view_of(doc.data, doc.meta)
    _same_as_plan(view)
    blocks = [r.connector for r in pin_matrix(view).rows if r.kind == "heading"]
    assert blocks == ["J1", joint]


def test_an_empty_harness_has_no_rows() -> None:
    matrix = pin_matrix(view_of(HarnessDoc().data))
    assert matrix.rows == () and len(matrix.head) == 7


def test_colour_names_and_numbers() -> None:
    assert colour_name("GNYE") == "green/yellow"
    assert colour_name("#ff0000") == "#ff0000" and colour_name(None) == ""
    assert number_text(2.0) == "2" and number_text(0.25) == "0.25"


def test_2000_wires_are_the_plan_and_fast(tmp_path: Path) -> None:
    sys.path.insert(0, str(ROOT / "tools"))
    try:
        import make_large_harness as gen
    finally:
        sys.path.remove(str(ROOT / "tools"))
    out = tmp_path / "h.yml"
    gen.write(out, 20, 200, meta=True)
    doc = HarnessDoc.load(out)
    start = time.perf_counter()
    matrix = pin_matrix(view_of(doc.data, doc.meta))
    seconds = time.perf_counter() - start
    print(f"Pin matrix of 2,000 wires: {seconds:.2f} s")
    assert sum(r.wire is not None for r in matrix.rows) == 2000
    assert seconds < 5.0  # about 0.1 s on a developer computer
    _same_as_plan(load_harness(out))
