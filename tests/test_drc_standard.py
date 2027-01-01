# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The standard rules (archive drc/standard_rules.py): ECSS-Q-ST-30-11C, ECSS-E-ST-20-07C and ESCC
3901. All numbers are EXAMPLE values for the tests, not values of a programme."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from test_drc_support import check, hits, pins, reviewed, skipped, targets


def parts(**ratings_by_part: dict[str, Any]) -> dict[str, Any]:
    return {"parts": {pid: {"approval": "approved", **p} for pid, p in ratings_by_part.items()}}


# ---- connector-voltage -----------------------------------------------------------------------

VOLT_META = {
    "connectors": {"J1": {"part_id": "CONN-A"}},
    "pins": {"J1": {"1": {"level": "28V"}}},
}
VOLT_FACTORS = {"connector_voltage_factor_withstand": 0.25, "connector_voltage_factor_rated": 0.75}


def test_connector_voltage_uses_the_lower_of_the_two_limits(tmp_path: Path) -> None:
    p = parts(**{"CONN-A": {"ratings": {"rated_voltage_v": 30, "dielectric_withstand_v": 200}}})
    r = check(tmp_path, meta=VOLT_META, config=reviewed(derating=VOLT_FACTORS, parts=p))
    [f] = hits(r, "connector-voltage")
    assert f.target == "J1:1" and "allows 22.5 V" in f.message
    assert f.requirement == "ECSS-Q-ST-30-11_0140051, ECSS-Q-ST-30-11_0140058"


def test_connector_voltage_within_the_limit_passes(tmp_path: Path) -> None:
    p = parts(**{"CONN-A": {"ratings": {"rated_voltage_v": 40, "dielectric_withstand_v": 200}}})
    r = check(tmp_path, meta=VOLT_META, config=reviewed(derating=VOLT_FACTORS, parts=p))
    assert hits(r, "connector-voltage") == [] and r.status("connector-voltage") == "pass"


def test_a_level_word_is_not_read_as_a_voltage(tmp_path: Path) -> None:
    meta = {"pins": {"J1": {"1": {"level": "3V3"}}}}
    r = check(tmp_path, meta=meta, config=reviewed(derating=VOLT_FACTORS))
    assert skipped(r, "connector-voltage") == [
        "No pin states a voltage as its level (for example 28V)"
    ]


def test_a_connector_part_without_ratings_is_not_checked(tmp_path: Path) -> None:
    r = check(tmp_path, meta=VOLT_META, config=reviewed(derating=VOLT_FACTORS, parts=parts()))
    assert any("CONN-A" in s for s in skipped(r, "connector-voltage"))


# ---- wire-voltage -----------------------------------------------------------------------------


def _wire_meta(level: str = "28V") -> dict[str, Any]:
    return {
        "pins": {"J1": {"1": {"level": level}}},
        "wires": {"W1": {"1": {"part_id": "WIRE-A"}}},
    }


def test_wire_voltage_over_the_derated_rating_is_an_error(tmp_path: Path) -> None:
    p = parts(**{"WIRE-A": {"ratings": {"rated_voltage_v": 50}}})
    r = check(
        tmp_path, meta=_wire_meta(), config=reviewed(derating={"wire_voltage_factor": 0.5}, parts=p)
    )
    assert targets(r, "wire-voltage") == ["W1:1"]


def test_wire_voltage_within_the_rating_passes(tmp_path: Path) -> None:
    p = parts(**{"WIRE-A": {"ratings": {"rated_voltage_v": 60}}})
    r = check(
        tmp_path, meta=_wire_meta(), config=reviewed(derating={"wire_voltage_factor": 0.5}, parts=p)
    )
    assert hits(r, "wire-voltage") == []


def test_wire_voltage_needs_the_factor(tmp_path: Path) -> None:
    r = check(tmp_path, meta=_wire_meta(), config=None)
    assert "config/derating.json does not exist" in skipped(r, "wire-voltage")


# ---- temperature-margin ------------------------------------------------------------------------

TEMP = {"max_ambient_temperature_c": 100, "connector_temperature_margin_c": 30}


def test_a_connector_part_too_close_to_its_maximum_temperature(tmp_path: Path) -> None:
    meta = {"connectors": {"J1": {"part_id": "CONN-A"}}}
    p = parts(**{"CONN-A": {"ratings": {"max_temp_c": 125}}})
    r = check(tmp_path, meta=meta, config=reviewed(derating=TEMP, parts=p))
    [f] = hits(r, "temperature-margin")
    assert f.target == "J1" and "95 degC" in f.message


def test_temperature_exactly_at_the_limit_passes(tmp_path: Path) -> None:
    meta = {"connectors": {"J1": {"part_id": "CONN-A"}}}
    p = parts(**{"CONN-A": {"ratings": {"max_temp_c": 130}}})
    r = check(tmp_path, meta=meta, config=reviewed(derating=TEMP, parts=p))
    assert hits(r, "temperature-margin") == []


def test_a_wire_margin_that_is_not_set_is_named(tmp_path: Path) -> None:
    meta = {"wires": {"W1": {"1": {"part_id": "WIRE-A"}}}}
    p = parts(**{"WIRE-A": {"ratings": {"max_temp_c": 200}}})
    r = check(tmp_path, meta=meta, config=reviewed(derating=TEMP, parts=p))
    assert any(
        "wire_temperature_margin_c is not set" in s for s in skipped(r, "temperature-margin")
    )


# ---- mating-cycles ------------------------------------------------------------------------------


def test_a_connector_rated_for_fewer_cycles_is_found(tmp_path: Path) -> None:
    meta = {"connectors": {c: {"max_mating_cycles": 500} for c in ("J1", "J2", "J3", "P3")}}
    meta["connectors"]["J1"]["max_mating_cycles"] = 20
    r = check(tmp_path, meta=meta, config=reviewed(derating={"max_mating_cycles": 50}))
    assert targets(r, "mating-cycles") == ["J1"]


def test_connectors_rated_for_enough_cycles_pass(tmp_path: Path) -> None:
    meta = {"connectors": {c: {"max_mating_cycles": 50} for c in ("J1", "J2", "J3", "P3")}}
    r = check(tmp_path, meta=meta, config=reviewed(derating={"max_mating_cycles": 50}))
    assert hits(r, "mating-cycles") == [] and r.status("mating-cycles") == "pass"


def test_mating_cycles_from_the_part_rating_and_unknown_ones_named(tmp_path: Path) -> None:
    meta = {"connectors": {"J1": {"part_id": "CONN-A"}}}
    p = parts(**{"CONN-A": {"ratings": {"mating_cycles": 10}}})
    r = check(tmp_path, meta=meta, config=reviewed(derating={"max_mating_cycles": 50}, parts=p))
    assert targets(r, "mating-cycles") == ["J1"]
    assert any("J2" in s for s in skipped(r, "mating-cycles"))


# ---- connector-manufacturer ---------------------------------------------------------------------


def test_mating_halves_of_two_manufacturers_are_found(tmp_path: Path) -> None:
    meta = {
        "connectors": {"J3": {"manufacturer": "EXAMPLE-A"}, "P3": {"manufacturer": "EXAMPLE-B"}}
    }
    r = check(tmp_path, meta=meta)
    [f] = hits(r, "connector-manufacturer")
    assert f.target == "J3" and f.requirement == "ECSS-Q-ST-30-11_0140055"


def test_mating_halves_of_one_manufacturer_pass(tmp_path: Path) -> None:
    meta = {
        "connectors": {"J3": {"manufacturer": "EXAMPLE-A"}, "P3": {"manufacturer": "example-a "}}
    }
    r = check(tmp_path, meta=meta)
    assert hits(r, "connector-manufacturer") == [] and r.status("connector-manufacturer") == "pass"


def test_an_unknown_manufacturer_is_not_checked(tmp_path: Path) -> None:
    assert skipped(check(tmp_path), "connector-manufacturer")


# ---- wire-specification --------------------------------------------------------------------------


def test_an_approved_wire_without_a_specification_is_found(tmp_path: Path) -> None:
    meta = {"wires": {"W1": {"1": {"part_id": "WIRE-A"}}}}
    r = check(tmp_path, meta=meta, config=reviewed(parts=parts(**{"WIRE-A": {}})))
    assert targets(r, "wire-specification") == ["WIRE-A"]


def test_a_wire_with_a_specification_passes(tmp_path: Path) -> None:
    meta = {"wires": {"W1": {"1": {"part_id": "WIRE-A"}}}}
    p = parts(**{"WIRE-A": {"specification": "ESCC 3901/EXAMPLE"}})
    r = check(tmp_path, meta=meta, config=reviewed(parts=p))
    assert hits(r, "wire-specification") == []


# ---- shield-bonding and shield-parts -------------------------------------------------------------

BONDING = {"shield_bonding": "both_ends_backshell"}


def _ends(a: str, b: str, part: str | None = None) -> dict[str, Any]:
    wire: dict[str, Any] = {"shield_end_a": a, "shield_end_b": b}
    meta: dict[str, Any] = {"wires": {"C1": {"s": wire}}}
    if part:
        meta["wires"]["C1"]["1"] = {"part_id": part}
        meta["connectors"] = {"J1": {"part_id": "CONN-A"}}
    return meta


def test_a_shield_not_bonded_at_both_ends_is_found(tmp_path: Path) -> None:
    r = check(tmp_path, meta=_ends("backshell_360", "pigtail"), config=reviewed(emc=BONDING))
    assert targets(r, "shield-bonding") == ["C1"]


def test_a_shield_bonded_at_both_ends_passes(tmp_path: Path) -> None:
    r = check(tmp_path, meta=_ends("backshell_360", "backshell_360"), config=reviewed(emc=BONDING))
    assert hits(r, "shield-bonding") == [] and r.status("shield-bonding") == "pass"


def test_shield_parts_without_finish_or_sheath_are_found(tmp_path: Path) -> None:
    p = parts(
        **{
            "CONN-A": {"ratings": {"conductive_finish": 0}},
            "WIRE-S": {"ratings": {"shield_insulated": 1}},
        }
    )
    meta = _ends("backshell_360", "backshell_360", part="WIRE-S")
    r = check(tmp_path, meta=meta, config=reviewed(emc=BONDING, parts=p))
    assert targets(r, "shield-parts") == ["CONN-A"]


def test_shield_parts_with_finish_and_sheath_pass_and_unknown_is_named(tmp_path: Path) -> None:
    p = parts(**{"CONN-A": {"ratings": {"conductive_finish": 1}}, "WIRE-S": {}})
    meta = _ends("backshell_360", "backshell_360", part="WIRE-S")
    r = check(tmp_path, meta=meta, config=reviewed(emc=BONDING, parts=p))
    assert hits(r, "shield-parts") == []
    assert any("WIRE-S" in s for s in skipped(r, "shield-parts"))


def test_shield_rules_are_not_checked_without_the_bonding_concept(tmp_path: Path) -> None:
    r = check(tmp_path, config=reviewed(emc={}))
    assert skipped(r, "shield-bonding") == ["config/emc.json: shield_bonding is not set"]
    assert skipped(r, "shield-parts") == ["config/emc.json: shield_bonding is not set"]


# ---- emc-class-split -----------------------------------------------------------------------------


def test_emc_class_split_is_always_not_checked(tmp_path: Path) -> None:
    r = check(tmp_path, config=reviewed(emc={"same_class_one_bundle": True}))
    assert r.status("emc-class-split") == "not_checked" and hits(r, "emc-class-split") == []


# ---- power-return-adjacent -----------------------------------------------------------------------

ROLES = pins(J1={"1": {"role": "power"}, "3": {"role": "return"}})


def test_power_and_return_with_a_spare_contact_between_pass(tmp_path: Path) -> None:
    seg = {"power_return_gap_pins": 1}
    r = check(tmp_path, "power.yml", meta=ROLES, config=reviewed(segregation=seg))
    assert hits(r, "power-return-adjacent") == []


def test_power_and_return_with_too_few_spare_contacts_are_found(tmp_path: Path) -> None:
    seg = {"power_return_gap_pins": 2}
    r = check(tmp_path, "power.yml", meta=ROLES, config=reviewed(segregation=seg))
    [f] = hits(r, "power-return-adjacent")
    assert f.target == "J1:1+J1:3" and "1 unassigned contact(s)" in f.message


def test_adjacent_power_and_return_on_the_bench_lead(tmp_path: Path) -> None:
    r = check(tmp_path, "bench.yml", config=reviewed(segregation={"power_return_gap_pins": 1}))
    assert targets(r, "power-return-adjacent") == ["J1:1+J1:2"]


def test_power_return_is_not_checked_without_the_gap(tmp_path: Path) -> None:
    r = check(
        tmp_path, "power.yml", meta=ROLES, config=reviewed(segregation={"power_return_gap_pins": 0})
    )
    assert any(
        "must be a whole number from 1 to 1000" in s for s in skipped(r, "power-return-adjacent")
    )


# ---- bundle-current ------------------------------------------------------------------------------

BUNDLE = {
    "ampacity_a_by_awg": {"20": 7.5},
    "bundle_factor_by_count": {"4": 0.76, "10": 0.57},
    "temperature_derating": 1.0,
}


def test_bundle_current_is_not_checked_without_a_temperature_factor(tmp_path: Path) -> None:
    meta = pins(J1={"1": {"current_a": 5}})
    cfg = reviewed(derating={k: v for k, v in BUNDLE.items() if k != "temperature_derating"})
    r = check(tmp_path, meta=meta, config=cfg)
    assert hits(r, "bundle-current") == []
    assert any("temperature_derating is not set" in s for s in skipped(r, "bundle-current"))


def test_bundle_factor_takes_the_next_listed_count(tmp_path: Path) -> None:
    """The overload is one finding, of current-over-wire with the requirements of both rules
    (VAL1-14); bundle-current fails all the same."""
    meta = pins(J1={"1": {"current_a": 5}})  # 6 wires: K of 10 wires, 7.5 x 0.57 = 4.275 A
    r = check(tmp_path, meta=meta, config=reviewed(derating=BUNDLE))
    assert hits(r, "bundle-current") == [] and r.status("bundle-current") == "fail"
    [f] = hits(r, "current-over-wire")
    assert f.target == "W1:1" and "4.275 A" in f.message and "K 0.57" in f.message
    assert f.requirement == "ECSS-Q-ST-30-11_0140217, ECSS-Q-ST-30-11_0140218"


def test_bundle_current_at_the_limit_passes(tmp_path: Path) -> None:
    meta = pins(J1={"1": {"current_a": 4.275}})
    r = check(tmp_path, meta=meta, config=reviewed(derating=BUNDLE))
    assert hits(r, "bundle-current") == [] and r.status("bundle-current") == "pass"
    assert any("Table 6-42" in n.text for n in r.notes if n.rule_id == "bundle-current")


def test_a_bundle_larger_than_the_table_is_not_checked(tmp_path: Path) -> None:
    meta = pins(J1={"1": {"current_a": 5}})
    cfg = reviewed(
        derating={"ampacity_a_by_awg": {"20": 7.5}, "bundle_factor_by_count": {"4": 0.76}}
    )
    r = check(tmp_path, meta=meta, config=cfg)
    assert any("no entry for 6 wires" in s for s in skipped(r, "bundle-current"))


def test_a_rising_bundle_table_is_refused(tmp_path: Path) -> None:
    meta = pins(J1={"1": {"current_a": 5}})
    cfg = reviewed(
        derating={"ampacity_a_by_awg": {"20": 7.5}, "bundle_factor_by_count": {"4": 0.5, "10": 0.9}}
    )
    r = check(tmp_path, meta=meta, config=cfg)
    assert hits(r, "bundle-current") == []
    assert any("must be a table" in s for s in skipped(r, "bundle-current"))
