# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The net current balance (current-unbalanced), the voltage drop (voltage-drop) and the exact
arithmetic under them (hds.drc.numbers): WIRE-10 and NUM-01. All currents, resistances, lengths
and limits here are EXAMPLE values for the tests, not engineering values."""

from __future__ import annotations

import json
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest
import yaml
from test_drc_support import check, hits, pins, reviewed, skipped

from hds.adapter import load_harness
from hds.drc import DrcReport, run_drc
from hds.drc.numbers import awg_area_mm2, awg_diameter_mm, exact, text, to_metres

# ---- exact numbers -------------------------------------------------------------------------------


def test_a_written_value_is_read_as_the_decimal_number_written() -> None:
    assert exact(0.1) + exact(0.2) == exact(0.3)  # 0.1 + 0.2 != 0.3 in binary floating point
    assert 0.1 + 0.2 != 0.3
    assert exact(2) == Decimal(2) and exact(1e-07) == Decimal("1E-7")
    assert text(exact(0.1) * exact(13.3) * exact(3) / 1000) == "0.00399"
    with pytest.raises(ValueError):
        exact(float("inf"))


def test_lengths_convert_to_metres_exactly() -> None:
    assert to_metres(300, "cm") == Decimal(3) and to_metres(1500, "mm") == Decimal("1.5")
    assert to_metres(10, "ft") == Decimal("3.048") and to_metres(1, "in") == Decimal("0.0254")
    assert to_metres(1, "furlong") is None and to_metres(1, None) is None


def test_awg_follows_its_definition() -> None:
    """d = 0.127 mm x 92 ** ((36 - n) / 39): exact where the power is whole."""
    assert awg_diameter_mm(36) == Decimal("0.127")
    assert awg_diameter_mm(-3) == Decimal("11.684")  # 0000 AWG: 0.46 inch
    assert awg_diameter_mm(-3) == Decimal("0.46") * Decimal("25.4")
    for n in range(-2, 41):  # each gauge is 92 ** (1/39) times the next smaller one
        ratio = Fraction(awg_diameter_mm(n - 1)) / Fraction(awg_diameter_mm(n))
        assert abs(ratio**39 - 92) < Fraction(1, 10**20)
    assert awg_diameter_mm(0).quantize(Decimal("0.001")) == Decimal("8.251")
    d = awg_diameter_mm(20)
    pi = Decimal("3.14159265358979323846264338327950288419716939937510")
    assert abs(awg_area_mm2(20) - pi / 4 * d * d) < Decimal("1e-26")
    assert awg_area_mm2(20).quantize(Decimal("0.001")) == Decimal("0.518")
    for bad in (-4, 41, 1.5, True):
        with pytest.raises(ValueError):
            awg_diameter_mm(bad)  # type: ignore[arg-type]


# ---- current-unbalanced (WIRE-10) ----------------------------------------------------------------


def test_currents_that_add_up_pass_exactly(tmp_path: Path) -> None:
    """J1:1 to S1 to J2:1 and J3:1 (fanout.yml): 0.3 A in, 0.1 A and 0.2 A out."""
    meta = pins(
        J1={"1": {"current_a": 0.3}}, J2={"1": {"current_a": 0.1}}, J3={"1": {"current_a": 0.2}}
    )
    r = check(tmp_path, "fanout.yml", meta=meta)
    assert hits(r, "current-unbalanced") == [] and r.status("current-unbalanced") == "pass"


def test_currents_that_do_not_add_up_are_reported(tmp_path: Path) -> None:
    meta = pins(
        J1={"1": {"current_a": 0.3}}, J2={"1": {"current_a": 0.1}}, J3={"1": {"current_a": 0.1}}
    )
    r = check(tmp_path, "fanout.yml", meta=meta)
    [f] = hits(r, "current-unbalanced")
    assert f.target == "W1:1" and f.severity == "warning"
    assert f.message == (
        "The currents at the ends of the net of the wires W1:1, W1:2 and W1:3 do not add up "
        "(J1:1 0.3 A, J2:1 0.1 A and J3:1 0.1 A): one end must carry the sum of the others"
    )


def test_a_two_ended_wire_needs_the_same_current_at_both_ends(tmp_path: Path) -> None:
    meta = pins(J1={"1": {"current_a": 1.5}}, J2={"1": {"current_a": -1.5}})
    assert hits(check(tmp_path, "power.yml", meta=meta), "current-unbalanced") == []
    meta = pins(J1={"1": {"current_a": 1.5}}, J2={"1": {"current_a": 1}})
    r = check(tmp_path, "power.yml", meta=meta)
    assert [f.target for f in hits(r, "current-unbalanced")] == ["W1:1"]


def test_a_net_with_an_unknown_current_is_not_worked_out(tmp_path: Path) -> None:
    r = check(tmp_path, "power.yml", meta=pins(J1={"1": {"current_a": 1.5}}))
    assert hits(r, "current-unbalanced") == []
    assert skipped(r, "current-unbalanced") == [
        "The current balance was not worked out for 2 net(s) (first: wire W1:1): a pin at an end "
        "states no current"
    ]


def test_without_any_current_the_balance_is_not_checked(tmp_path: Path) -> None:
    r = check(tmp_path, "power.yml")
    assert skipped(r, "current-unbalanced") == [
        "No pin states a current (sidecar pins.<connector>.<pin>.current_a)"
    ]


# ---- voltage-drop (WIRE-10, NUM-01) -------------------------------------------------------------

LEAD = {
    "metadata": {"title": "Power lead (EXAMPLE)"},
    "connectors": {"J1": {"pins": [1, 2]}, "J2": {"pins": [1, 2]}},
    "cables": {"W1": {"wirecount": 2, "colors": ["RD", "BK"], "length": 3, "length_unit": "m"}},
    "connections": [[{"J1": [1, 2]}, {"W1": [1, 2]}, {"J2": [1, 2]}]],
}
SIDE = {
    "pins": {"J1": {"1": {"current_a": 0.1}}},
    "wires": {"W1": {"1": {"part_id": "WIRE-EXAMPLE"}, "2": {"part_id": "WIRE-EXAMPLE"}}},
}
PARTS = {"parts": {"WIRE-EXAMPLE": {"ratings": {"resistance_ohm_per_km": 13.3}}}}


def drop(
    tmp_path: Path,
    limit: object,
    harness: dict[str, Any] = LEAD,
    meta: dict[str, Any] = SIDE,
    parts: dict[str, Any] = PARTS,
) -> DrcReport:
    yml = tmp_path / "lead.yml"
    yml.write_text(yaml.safe_dump(harness, sort_keys=False), encoding="utf-8")
    side = tmp_path / "lead.meta.yaml"
    side.write_text(yaml.safe_dump(meta), encoding="utf-8")
    cfg = tmp_path / "config"
    cfg.mkdir(exist_ok=True)
    files = reviewed(derating={} if limit is None else {"max_voltage_drop_v": limit}, parts=parts)
    for name, data in files.items():
        (cfg / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")
    return run_drc(load_harness(yml, meta_path=side, config_dir=cfg))


def test_a_drop_at_the_limit_passes_exactly(tmp_path: Path) -> None:
    """0.1 A x 13.3 ohm/km x 3 m = 0.00399 V; in binary floating point it is a bit more."""
    assert 0.1 * 13.3 * 3 / 1000 > 0.00399
    r = drop(tmp_path, 0.00399)
    assert hits(r, "voltage-drop") == []


def test_a_drop_over_the_limit_is_an_error(tmp_path: Path) -> None:
    r = drop(tmp_path, 0.003989)
    [f] = hits(r, "voltage-drop")
    assert f.target == "W1:1" and f.severity == "error"
    assert f.message == (
        "Wire W1:1 drops 0.00399 V (0.1 A x 13.3 ohm/km of WIRE-EXAMPLE x 3 m), more than the "
        "0.003989 V limit"
    )
    assert not r.ok


def test_an_error_of_the_drop_cannot_be_waived(tmp_path: Path) -> None:
    meta = {**SIDE, "waivers": [{"rule_id": "voltage-drop", "target": "W1:1", "reason": "X"}]}
    r = drop(tmp_path, 0.001, meta=meta)
    assert [f.target for f in hits(r, "voltage-drop")] == ["W1:1"]
    assert [w.why for w in r.ignored_waivers] == [
        "an error cannot be waived; the finding stays open"
    ]


def test_the_length_unit_of_the_cable_is_used(tmp_path: Path) -> None:
    cm = {**LEAD, "cables": {"W1": {**LEAD["cables"]["W1"], "length": 300, "length_unit": "cm"}}}
    assert hits(drop(tmp_path, 0.00399, harness=cm), "voltage-drop") == []
    assert [f.target for f in hits(drop(tmp_path, 0.003989, harness=cm), "voltage-drop")] == [
        "W1:1"
    ]


def test_without_a_limit_or_a_resistance_the_drop_is_not_checked(tmp_path: Path) -> None:
    r = drop(tmp_path, None)
    assert hits(r, "voltage-drop") == []
    assert "config/derating.json: max_voltage_drop_v is not set" in skipped(r, "voltage-drop")
    r = drop(tmp_path, 0)
    assert "config/derating.json: max_voltage_drop_v must be a voltage in V above 0, not 0" in (
        skipped(r, "voltage-drop")
    )
    r = drop(tmp_path, 0.001, parts={"parts": {"WIRE-EXAMPLE": {"ratings": {}}}})
    assert hits(r, "voltage-drop") == []
    assert (
        "Voltage drop was not checked for W1:1: no wire part with a resistance above 0 (sidecar "
        "part_id, parts.json rating resistance_ohm_per_km)"
    ) in skipped(r, "voltage-drop")


def test_a_cable_without_a_length_is_not_checked(tmp_path: Path) -> None:
    short = {**LEAD, "cables": {"W1": {"wirecount": 2, "colors": ["RD", "BK"]}}}
    r = drop(tmp_path, 0.001, harness=short)
    assert hits(r, "voltage-drop") == []
    assert (
        "Voltage drop was not checked for W1:1: the cable gives no length in m, cm, mm, km, in or "
        "ft"
    ) in skipped(r, "voltage-drop")


def test_the_drop_says_that_the_return_wire_is_not_added(tmp_path: Path) -> None:
    """A note on the method, not a not-checked entry: every wire was judged, so the rule passes
    (VAL1-04)."""
    r = drop(tmp_path, 1)
    assert hits(r, "voltage-drop") == [] and r.status("voltage-drop") == "pass"
    assert skipped(r, "voltage-drop") == []
    [note] = [n for n in r.notes if n.rule_id == "voltage-drop"]
    assert note.text.startswith("Each wire is judged alone")


def test_without_a_current_the_drop_is_not_checked(tmp_path: Path) -> None:
    r = check(tmp_path, "power.yml")
    assert skipped(r, "voltage-drop") == [
        "No pin at a wire end states a current, so no wire current is known"
    ]
