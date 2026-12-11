# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The harness plan after the December 2026 audit (fix batch B5): the cable summary of the 5.3
layout, parts without a wire, cables without a length, the Test sheet per net, the direction as
the device sees it, one length unit (mm) with the unit in every length heading, fewer
`to fill in` items, one word for a pin without a wire, and a verifier that reads the shown text
of a number cell. Each test failed before its fix."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from test_ods_plan import sheets_of
from test_ods_verify import rewrite, sub

from hds.adapter import load_harness, load_harness_text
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
