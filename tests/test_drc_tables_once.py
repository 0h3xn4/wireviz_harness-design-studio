# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The rules read a table of the harness once per check, not once per item (roadmap R119,
R-BLD-50): the rule time of 20,000 wires (REQ-PERF-01) had crept up to its 3.6 s limit on CI
runners. gauge-unit-missing and length-missing looked up the template of each cable by making the
table of the cables of the .yml and walking the connection sets again for each cable (2,000 times
2,000 on the big harness), and pin-shared and pin-shared-mark sorted all 40,000 pins in natural
order where only the pins they name need it."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path
from typing import Any

import pytest

from hds.adapter import load_harness
from hds.drc import review_rules as rr
from hds.drc import rules, run_drc
from hds.drc.context import Ctx

TOOLS = Path(__file__).resolve().parents[1] / "tools"


def _big(tmp_path: Path) -> Path:
    if str(TOOLS) not in sys.path:
        sys.path.insert(0, str(TOOLS))
    gen = importlib.import_module("make_large_harness")
    out = tmp_path / "big.yml"
    gen.write(out, units=20, cables=60, wires=4, meta=True)
    return out


def test_the_cables_of_the_yml_are_read_once_per_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    view = load_harness(_big(tmp_path))
    assert len(view.cables()) == 60
    calls: list[str] = []
    real = rr.declared

    def counted(ctx: Ctx, section: str) -> dict[str, dict[str, Any]]:
        calls.append(section)
        return real(ctx, section)

    monkeypatch.setattr(rr, "declared", counted)
    run_drc(view)
    assert calls.count("cables") <= 2, calls.count("cables")  # part-unused, the template table


def test_a_cable_made_from_a_template_still_finds_its_entry(tmp_path: Path) -> None:
    yml = tmp_path / "t.yml"
    yml.write_text(
        "connectors:\n"
        "  X1: {pincount: 2}\n"
        "  X2: {pincount: 2}\n"
        "cables:\n"
        "  T: {wirecount: 1, gauge: 24}\n"
        "connections:\n"
        "  - - X1: [1]\n"
        "    - T.W7: [1]\n"
        "    - X2: [1]\n",
        encoding="utf-8",
    )
    ctx = Ctx(load_harness(yml))
    assert rr.template_of(ctx, "cables", "W7") == {"wirecount": 1, "gauge": 24}
    assert rr.template_of(ctx, "cables", "W8") is None
    assert rr.template_of(ctx, "cables", "T") == {"wirecount": 1, "gauge": 24}


def test_the_shared_pins_are_named_in_natural_order(tmp_path: Path) -> None:
    yml = tmp_path / "s.yml"
    yml.write_text(
        "connectors:\n"
        "  X10: {pincount: 2}\n"
        "  X2: {pincount: 12}\n"
        "cables:\n"
        "  W1: {wirecount: 6}\n"
        "connections:\n"
        "  - - X10: [1, 1, 2, 2]\n"
        "    - W1: [1, 2, 3, 4]\n"
        "    - X2: [10, 10, 2, 2]\n",
        encoding="utf-8",
    )
    found = [f.target for f in run_drc(load_harness(yml)).findings if f.rule_id == "pin-shared"]
    assert found == ["X2:2", "X2:10", "X10:1", "X10:2"]
    on = rules._wire_ends_on_pins(Ctx(load_harness(yml)))
    assert on[("X2", "10")] == ["W1:1", "W1:2"]
