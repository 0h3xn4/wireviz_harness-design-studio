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


# ---- AUD-23: the warnings of WireViz -------------------------------------------------------------

UNITS = """\
connectors:
  J1: {pins: [1, 2]}
  J2: {pins: [1, 2]}
cables:
  W1: {wirecount: 2, colors: [RD, QQ], gauge: 0.5 mm2, gauge_unit: AWG, length: 1500 mm,
       length_unit: m}
connections:
  - - J1: [1, 2]
    - W1: [1, 2]
    - J2: [1, 2]
"""


def test_the_warnings_of_wireviz_are_kept_and_reported(tmp_path: Path) -> None:
    path = tmp_path / "units.yml"
    path.write_text(UNITS, encoding="utf-8")
    view = load_harness(path)
    assert view.wireviz_warnings == (
        "Cable W1 gauge_unit=AWG is ignored because its gauge contains mm2",
        "Cable W1 length_unit=m is ignored because its length contains mm",
        "Unknown color name: QQ",
    )
    found = [f for f in run_drc(view).findings if f.rule_id == "wireviz-warning"]
    assert [(f.target, f.severity) for f in found] == [
        ("colour QQ", "warning"),
        ("W1", "warning"),
        ("W1", "warning"),
    ]
    assert "WireViz: Unknown color name: QQ" in [f.message for f in found]


def test_a_harness_without_warnings_has_none(tmp_path: Path) -> None:
    path = tmp_path / "sup.yml"
    path.write_text(SUPERSCRIPT, encoding="utf-8")
    assert load_harness(path).wireviz_warnings == ()
