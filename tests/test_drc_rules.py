# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The DRC rules of connectors, parts, currents, shields and segregation (archive drc/rules.py).
All numbers are EXAMPLE values for the tests."""

from __future__ import annotations

from pathlib import Path

from test_drc_support import check, hits, pins, reviewed, skipped, targets

PARTS = {
    "parts": {
        "CONN-A": {"approval": "approved", "ratings": {"contact_current_a": 7.5}},
        "WIRE-A": {"approval": "pending"},
        "WIRE-B": {"manufacturer": "EXAMPLE"},
        "CT-A": {"approval": "approved", "ratings": {"contact_current_a": 7.5}},
        "CIRC-M": {"approval": "approved", "mates_with": "CIRC-F"},
        "CIRC-X": {"approval": "approved"},
        "EX-1": {"approval": "approved", "unverified": True},
    }
}


# ---- mate-mismatch ---------------------------------------------------------------------------


def test_mate_mismatch_passes_for_a_male_and_female_pair_of_equal_size(tmp_path: Path) -> None:
    r = check(tmp_path)  # J3 (male, 2 pins) --> P3 (female, 2 pins)
    assert hits(r, "mate-mismatch") == []
    assert r.status("mate-mismatch") == "pass"


def test_mate_mismatch_finds_two_males_and_a_pin_count_difference(tmp_path: Path) -> None:
    r = check(tmp_path, meta={"connectors": {"J2": {"mates_connector": "J3"}}})
    [f] = hits(r, "mate-mismatch")
    assert f.target == "J2" and f.severity == "error"
    assert "both are male" in f.message and "6 pins against 2" in f.message
    assert f.requirement == "ECSS-Q-ST-30-11_0140054"


def test_mate_mismatch_compares_the_mating_part(tmp_path: Path) -> None:
    meta = {"connectors": {"J3": {"part_id": "CIRC-M"}, "P3": {"part_id": "CIRC-X"}}}
    r = check(tmp_path, meta=meta, config=reviewed(parts=PARTS))
    [f] = hits(r, "mate-mismatch")
    assert "CIRC-X is not the mating part (CIRC-F) of CIRC-M" in f.message
    meta["connectors"]["P3"]["part_id"] = "CIRC-F"
    assert hits(check(tmp_path, meta=meta, config=reviewed(parts=PARTS)), "mate-mismatch") == []


def test_a_mate_outside_the_harness_is_not_checked(tmp_path: Path) -> None:
    r = check(tmp_path, "bench.yml")
    assert any("J1 plugs into J5" in s for s in skipped(r, "mate-mismatch"))
    assert r.status("mate-mismatch") == "not_checked"


# ---- connector-lookalike -------------------------------------------------------------------


def test_lookalike_connectors_at_one_device_are_found(tmp_path: Path) -> None:
    meta = {"connectors": {"J2": {"mates_device": "PCDU"}, "J3": {"mates_device": "PCDU"}}}
    r = check(tmp_path, "fanout.yml", meta=meta)
    [f] = hits(r, "connector-lookalike")
    assert f.target == "J2" and "J2 and J3 plug into PCDU" in f.message


def test_lookalike_connectors_at_different_devices_pass(tmp_path: Path) -> None:
    meta = {"connectors": {"J2": {"mates_device": "PCDU"}, "J3": {"mates_device": "OBC"}}}
    r = check(tmp_path, "fanout.yml", meta=meta)
    assert hits(r, "connector-lookalike") == []
    assert r.status("connector-lookalike") == "pass"


def test_lookalike_is_not_checked_without_devices(tmp_path: Path) -> None:
    assert skipped(check(tmp_path, "fanout.yml"), "connector-lookalike")


# ---- part-unapproved ------------------------------------------------------------------------


def test_unapproved_missing_and_unverified_parts_are_found(tmp_path: Path) -> None:
    meta = {
        "connectors": {"J1": {"part_id": "CONN-A"}, "J2": {"part_id": "EX-1"}},
        "pins": {"J1": {"1": {"contact_part": "CT-MISSING"}}},
        "wires": {"W1": {"1": {"part_id": "WIRE-A"}, "2": {"part_id": "WIRE-B"}}},
    }
    r = check(tmp_path, meta=meta, config=reviewed(parts=PARTS))
    by = {f.target: f.message for f in hits(r, "part-unapproved")}
    assert set(by) == {"CT-MISSING", "EX-1", "WIRE-A", "WIRE-B"}
    assert "not in config/parts.json" in by["CT-MISSING"]
    assert "'pending', not approved" in by["WIRE-A"]
    assert "no approval status recorded" in by["WIRE-B"]
    assert "unverified" in by["EX-1"]
    assert hits(r, "part-unapproved")[0].requirement == "ESCC3901-4.4"


def test_approved_parts_pass(tmp_path: Path) -> None:
    meta = {"connectors": {"J1": {"part_id": "CONN-A"}}}
    r = check(tmp_path, meta=meta, config=reviewed(parts=PARTS))
    assert hits(r, "part-unapproved") == [] and r.status("part-unapproved") == "pass"


def test_parts_are_not_checked_without_a_reviewed_parts_file(tmp_path: Path) -> None:
    meta = {"connectors": {"J1": {"part_id": "CONN-A"}}}
    r = check(tmp_path, meta=meta, config={"parts": {"placeholder": True, **PARTS}})
    assert hits(r, "part-unapproved") == []
    assert any("placeholder" in s for s in skipped(r, "part-unapproved"))


# ---- current-over-contact -------------------------------------------------------------------


def _contact(current: float) -> dict[str, object]:
    return {
        "connectors": {"J1": {"part_id": "CONN-A"}},
        "pins": {"J1": {"1": {"current_a": current, "contact_part": "CT-A"}}},
    }


def test_contact_current_over_the_derated_rating_is_a_warning(tmp_path: Path) -> None:
    cfg = reviewed(derating={"contact_current_factor": 0.5}, parts=PARTS)
    r = check(tmp_path, meta=_contact(5), config=cfg)
    [f] = hits(r, "current-over-contact")
    assert f.target == "J1:1" and f.severity == "warning"
    assert "derated limit of its contact: 3.75 A = 7.5 A x 0.5" in f.message
    assert "part CT-A" in f.message


def test_contact_current_over_the_rating_is_an_error(tmp_path: Path) -> None:
    cfg = reviewed(derating={"contact_current_factor": 0.5}, parts=PARTS)
    r = check(tmp_path, meta=_contact(8), config=cfg)
    [f] = hits(r, "current-over-contact")
    assert f.target == "J1:1" and f.severity == "error"
    assert "rating of its contact: 7.5 A (contact_current_a of part CT-A)" in f.message


def test_contact_current_at_the_limit_passes(tmp_path: Path) -> None:
    cfg = reviewed(derating={"contact_current_factor": 0.5}, parts=PARTS)
    assert hits(check(tmp_path, meta=_contact(3.75), config=cfg), "current-over-contact") == []


def test_contact_derating_and_unrated_pins_are_not_checked(tmp_path: Path) -> None:
    r = check(tmp_path, meta=_contact(5), config=reviewed(derating={}, parts=PARTS))
    assert any("contact_current_factor is not set" in s for s in skipped(r, "current-over-contact"))
    meta = {"pins": {"J1": {"1": {"current_a": 5}}}}
    cfg = reviewed(derating={"contact_current_factor": 0.5}, parts=PARTS)
    r = check(tmp_path, meta=meta, config=cfg)
    assert any("J1:1" in s for s in skipped(r, "current-over-contact"))


# ---- current-over-wire -----------------------------------------------------------------------

WIRE_DERATING = {
    "ampacity_a_by_awg": {"20": 7.5},
    "bundle_derating": 0.8,
    "temperature_derating": 0.9,
}


def test_wire_current_over_the_derated_ampacity_is_an_error(tmp_path: Path) -> None:
    meta = pins(J1={"1": {"current_a": 6}})
    r = check(tmp_path, meta=meta, config=reviewed(derating=WIRE_DERATING))
    [f] = hits(r, "current-over-wire")
    assert f.target == "W1:1" and "allows 5.4 A" in f.message


def test_wire_current_within_the_limit_passes(tmp_path: Path) -> None:
    meta = pins(J1={"1": {"current_a": 5.4}})
    r = check(tmp_path, meta=meta, config=reviewed(derating=WIRE_DERATING))
    assert hits(r, "current-over-wire") == []
    assert r.status("current-over-wire") == "pass"


def test_a_gauge_without_a_table_is_not_checked(tmp_path: Path) -> None:
    meta = pins(J1={"3": {"current_a": 1}})  # C1 is 0.25 mm2: no mm2 table given
    r = check(tmp_path, meta=meta, config=reviewed(derating=WIRE_DERATING))
    assert any("ampacity_a_by_mm2 is not set" in s for s in skipped(r, "current-over-wire"))


def test_wire_current_needs_its_factors(tmp_path: Path) -> None:
    meta = pins(J1={"1": {"current_a": 6}})
    r = check(tmp_path, meta=meta, config=reviewed(derating={"ampacity_a_by_awg": {"20": 7.5}}))
    assert hits(r, "current-over-wire") == []
    assert any("temperature_derating" in s for s in skipped(r, "current-over-wire"))


# ---- shield-wrong-end ------------------------------------------------------------------------

CONCEPT = {"shield_end_a": "backshell_360", "shield_end_b": "floating"}


def _shield(a: str, b: str) -> dict[str, object]:
    return {"wires": {"C1": {"s": {"shield_end_a": a, "shield_end_b": b}}}}


def test_a_shield_against_the_grounding_concept_is_found(tmp_path: Path) -> None:
    r = check(
        tmp_path, meta=_shield("backshell_360", "backshell_360"), config=reviewed(emc=CONCEPT)
    )
    [f] = hits(r, "shield-wrong-end")
    assert f.target == "C1" and "grounding concept says backshell_360/floating" in f.message


def test_a_shield_as_the_concept_says_passes(tmp_path: Path) -> None:
    r = check(tmp_path, meta=_shield("backshell_360", "floating"), config=reviewed(emc=CONCEPT))
    assert hits(r, "shield-wrong-end") == [] and r.status("shield-wrong-end") == "pass"


def test_shield_ends_that_are_not_stated_are_not_checked(tmp_path: Path) -> None:
    r = check(tmp_path, config=reviewed(emc=CONCEPT))
    assert any("C1" in s for s in skipped(r, "shield-wrong-end"))


# ---- category-mixed ---------------------------------------------------------------------------


def test_roles_the_project_keeps_apart_are_found(tmp_path: Path) -> None:
    meta = pins(J1={"1": {"role": "power"}, "3": {"role": "signal"}})
    seg = {"category_pairs_to_separate": [["power", "signal"]]}
    r = check(tmp_path, meta=meta, config=reviewed(segregation=seg))
    assert targets(r, "category-mixed") == ["power+signal"]


def test_roles_that_may_mix_pass(tmp_path: Path) -> None:
    meta = pins(J1={"1": {"role": "power"}, "2": {"role": "return"}})
    seg = {"category_pairs_to_separate": [["power", "signal"]]}
    r = check(tmp_path, meta=meta, config=reviewed(segregation=seg))
    assert hits(r, "category-mixed") == []


def test_categories_are_not_checked_without_pairs(tmp_path: Path) -> None:
    r = check(tmp_path, config=reviewed(segregation={}))
    assert skipped(r, "category-mixed") == [
        "config/segregation.json: category_pairs_to_separate is not set"
    ]


# ---- emc-mixed: see test_drc_emc.py ---------------------------------------------------------
