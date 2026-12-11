# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The core after the December 2026 audit (fix batch B7): one natural sort, WireViz warnings kept,
the save of the `.yml` and the `.meta.yaml` as one step, stricter input (colliding pins, KiCad
sheet paths, designators, misaligned tool lists, header-less pasted rows, YAML alias bombs), one
atomic write and a file lock that cannot be taken twice. Each test failed before its fix."""

from __future__ import annotations

from pathlib import Path

from hds.adapter import load_harness
from hds.drc import run_drc
from hds.ods import verify_plan, write_plan
from hds.pin_rows import natural_key

# ---- AUD-41: one natural sort -------------------------------------------------------------------


def test_the_natural_sort_puts_numbers_first_and_ignores_case() -> None:
    items = ["²", "a", "10", "A", "2", "1", "B2", "b10", "B1"]
    assert sorted(items, key=natural_key) == ["1", "2", "10", "A", "a", "B1", "B2", "b10", "²"]


def test_the_natural_sort_is_the_same_in_every_module() -> None:
    from hds import diff, library, meta, pin_matrix
    from hds.drc import report
    from hds.ods import plan

    items = ["²", "a", "10", "A", "2", "1", "J1:10", "J1:2", "x01", "x1"]
    want = sorted(items, key=natural_key)
    for key in (
        report.natural_key,
        library.natural_key,
        plan.natural_key,
        pin_matrix.natural_key,
        diff.natural_key,
        meta.natural_key,
    ):
        assert sorted(items, key=key) == want


SUPERSCRIPT = """\
connectors:
  X1:
    pins: [1, ², 10]
  X2:
    pins: [1, 2, 3]
cables:
  W1:
    wirecount: 3
    length: 1 m
connections:
  - - X1: [1, ², 10]
    - W1: [1, 2, 3]
    - X2: [1, 2, 3]
"""


def test_a_pin_named_superscript_two_is_checked_and_planned(tmp_path: Path) -> None:
    path = tmp_path / "sup.yml"
    path.write_text(SUPERSCRIPT, encoding="utf-8")
    view = load_harness(path)
    run_drc(view)  # stopped with "invalid literal for int()" before
    plan = write_plan(view, tmp_path / "sup.ods")
    assert verify_plan(plan, view) == []
