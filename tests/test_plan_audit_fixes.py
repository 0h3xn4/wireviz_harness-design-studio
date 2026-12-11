# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The harness plan after the December 2026 audit (fix batch B5): the cable summary of the 5.3
layout, parts without a wire, cables without a length, the Test sheet per net, the direction as
the device sees it, one length unit (mm) with the unit in every length heading, fewer
`to fill in` items, one word for a pin without a wire, and a verifier that reads the shown text
of a number cell. Each test failed before its fix."""

from __future__ import annotations

from pathlib import Path

from test_ods_plan import sheets_of
from test_ods_verify import rewrite, sub

from hds.adapter import load_harness
from hds.ods import verify_plan, write_plan

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / "tests" / "fixtures" / "bench.yml"


# ---- AUD-85: the verifier reads the shown text of a number cell ----------------------------------


def test_a_changed_shown_text_of_a_number_is_found(tmp_path: Path) -> None:
    view = load_harness(BENCH)
    plan = write_plan(view, tmp_path / "bench.ods")
    rewrite(
        plan,
        "content.xml",
        sub(
            r'(office:value-type="float" office:value="(\d+)"><text:p>)\2<',
            r"\g<1>\g<2>X<",
            count=0,
        ),
    )
    problems = verify_plan(plan, view)
    for sheet in ("bench ", "Start here ", "Test "):  # a sheet of the 5.3 layout and work sheets
        assert any(p.startswith(sheet) and "shows" in p and "X'" in p for p in problems), sheet


def _write(tmp_path: Path, name: str, yml: str, meta: str = "") -> Path:
    path = tmp_path / f"{name}.yml"
    path.write_text(yml, encoding="utf-8")
    if meta:
        (tmp_path / f"{name}.meta.yaml").write_text(meta, encoding="utf-8")
    return path


Sheets = dict[str, list[list[str | float]]]


def _plan(tmp_path: Path, name: str, yml: str, meta: str = "") -> Sheets:
    """The sheets of the plan of a harness written to `tmp_path`; the plan passes the check."""
    view = load_harness(_write(tmp_path, name, yml, meta))
    plan = write_plan(view, tmp_path / f"{name}.ods")
    assert verify_plan(plan, view) == []
    return sheets_of(plan.read_bytes())


# ---- AUD-81: the plan takes the Pin matrix helpers from hds.pin_matrix ---------------------------


def test_the_plan_uses_the_pin_matrix_helpers() -> None:
    from hds import pin_matrix
    from hds.ods import plan

    assert plan.colour_name is pin_matrix.colour_name
    assert plan.matrix_blocks is pin_matrix.blocks


# ---- AUD-54: one word for a pin without a wire ---------------------------------------------------

UNWIRED = """\
connectors:
  J1: {pins: [1, 2, 3, 4], pinlabels: [A, B, C]}
  J2: {pins: [1, 2]}
cables:
  W1: {wirecount: 2, length: 1, length_unit: m}
connections:
  - - J1: [1, 2]
    - W1: [1, 2]
    - J2: [1, 2]
"""


def test_a_pin_without_a_wire_reads_not_connected_on_every_sheet(tmp_path: Path) -> None:
    sheets = _plan(tmp_path, "unwired", UNWIRED)
    words = {
        str(v)
        for name in ("Production", "Pinout", "Pin matrix")
        for row in sheets[name]
        for v in row
    }
    assert "not connected" in words
    assert not words & {"(spare)", "(no wire)"}
    production = sheets["Production"]
    assert ["3", "C", "not connected"] in production  # a pin with a signal and no wire
    assert ["4", "", "not connected"] in production  # a spare pin
