# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The limits of the rules and the paths that say "not checked" (audit 2026-12, AUD-38, AUD-39):
a bundle count equal to a key of the table, power and return pins exactly the required number of
contacts apart, a loaded wire with no gauge or a gauge the table does not list, and the refusal
of a bad ampacity or bundle table. EXAMPLE values only, not engineering values."""

from __future__ import annotations

from pathlib import Path

import pytest
from test_drc_support import check, check_text, hits, pins, reviewed, skipped

from hds.config import CHECKS, gauge_table
from hds.drc.rules import bundle_k

# ---- bundle_k: the listed count, never the next one (AUD-38) -----------------------------------


def test_a_count_equal_to_a_key_takes_that_factor() -> None:
    table = {"4": 0.76, "10": 0.57}
    assert bundle_k(table, 4) == 0.76
    assert bundle_k(table, 5) == 0.57
    assert bundle_k(table, 10) == 0.57
    assert bundle_k(table, 11) is None
    assert bundle_k({"4": 0.5, "10": 0.9}, 4) == 0.5  # the mutant of CODE-02 took 0.9


def test_the_rule_takes_the_factor_of_the_exact_count(tmp_path: Path) -> None:
    derating = {  # lead.yml has 6 wires
        "ampacity_a_by_awg": {"20": 10},
        "bundle_factor_by_count": {"6": 0.5, "10": 0.4},
        "temperature_derating": 1.0,
    }
    r = check(tmp_path, meta=pins(J1={"1": {"current_a": 5.5}}), config=reviewed(derating=derating))
    [f] = hits(r, "current-over-wire")
    assert "allows 5 A" in f.message and "K 0.5" in f.message
    r = check(tmp_path, meta=pins(J1={"1": {"current_a": 5}}), config=reviewed(derating=derating))
    assert hits(r, "current-over-wire") == []


# ---- power-return-adjacent: exactly the required gap (AUD-38) ----------------------------------

POWER = """
connectors:
  J1: {pins: [1, 2, 3], pinlabels: [+28V, %s, RTN]}
  J2: {pins: [1, 2], pinlabels: [+28V, RTN]}
cables:
  W1: {wirecount: 2, gauge: 20 AWG, length: 1}
connections:
  - - J1: [1, 3]
    - W1: [1, 2]
    - J2: [1, 2]
"""
ROLES = {"J1": {"1": {"role": "power"}, "3": {"role": "return"}}}
GAP = reviewed(segregation={"power_return_gap_pins": 1})


def test_exactly_the_required_free_contacts_on_the_face_pass(tmp_path: Path) -> None:
    meta = {**pins(**ROLES), "connectors": {"J1": {"rows": "1:3"}}}
    r = check_text(tmp_path, POWER % '""', meta=meta, config=GAP)
    assert hits(r, "power-return-adjacent") == []


def test_a_used_contact_in_a_gap_of_exactly_the_required_size_is_found(tmp_path: Path) -> None:
    r = check_text(tmp_path, POWER % "SENSE", meta=pins(**ROLES), config=GAP)
    [f] = hits(r, "power-return-adjacent")
    assert f.target == "J1:1+J1:3" and "0 unassigned contact(s)" in f.message
    r = check_text(tmp_path, POWER % '""', meta=pins(**ROLES), config=GAP)
    assert hits(r, "power-return-adjacent") == []


# ---- current-over-wire: what is not checked (AUD-39) -------------------------------------------

DERATING = {
    "ampacity_a_by_awg": {"22": 5},
    "ampacity_a_by_mm2": {"0.5": 5},
    "bundle_derating": 1,
    "temperature_derating": 1,
}


def test_a_loaded_wire_without_a_gauge_is_not_checked(tmp_path: Path) -> None:
    yml = POWER.replace("gauge: 20 AWG, ", "") % '""'
    r = check_text(tmp_path, yml, meta=pins(J1={"1": {"current_a": 1}}),
                   config=reviewed(derating=DERATING))  # fmt: skip
    assert hits(r, "current-over-wire") == []
    assert "Wire current was not checked for W1:1: the wire has no gauge" in skipped(
        r, "current-over-wire"
    )
    assert r.status("current-over-wire") == "not_checked"


def test_a_gauge_that_the_table_does_not_list_is_not_checked(tmp_path: Path) -> None:
    r = check_text(tmp_path, POWER % '""', meta=pins(J1={"1": {"current_a": 1}}),
                   config=reviewed(derating=DERATING))  # fmt: skip
    assert hits(r, "current-over-wire") == []
    assert skipped(r, "current-over-wire") == [
        "Wire current was not checked for W1:1 (20 AWG): config/derating.json ampacity_a_by_awg "
        "has no value for that gauge"
    ]


def test_a_refused_bundle_table_is_named_as_not_checked(tmp_path: Path) -> None:
    derating = {**DERATING, "ampacity_a_by_awg": {"20": 5}, "bundle_factor_by_count": {"2": 1.5}}
    r = check_text(tmp_path, POWER % '""', meta=pins(J1={"1": {"current_a": 9}}),
                   config=reviewed(derating=derating))  # fmt: skip
    assert any("bundle_factor_by_count must be" in s for s in skipped(r, "current-over-wire"))


# ---- the refusal of bad tables in config/derating.json (AUD-39) --------------------------------


@pytest.mark.parametrize(
    ("table", "kind"),
    [
        ({}, "awg"),
        ({"AWG20": 7.5}, "awg"),
        ({"20.5": 7.5}, "awg"),
        ({"41": 1}, "awg"),
        ({"-1": 1}, "awg"),
        ({"20": 0}, "awg"),
        ({"20": -2}, "awg"),
        ({"20": "7.5"}, "awg"),
        ({"20": float("nan")}, "awg"),
        ({"0": 3}, "mm2"),
        ({"-0.5": 3}, "mm2"),
        ([["20", 7.5]], "awg"),
    ],
)
def test_a_bad_ampacity_table_is_refused(table: object, kind: str) -> None:
    assert gauge_table(table, kind) is None
    assert not CHECKS[("derating", f"ampacity_a_by_{kind}")].check(table)


def test_a_good_ampacity_table_is_read() -> None:
    assert gauge_table({"0": 50, "40": 0.5}, "awg") == {0.0: 50, 40.0: 0.5}
    assert gauge_table({"0.25": 3}, "mm2") == {0.25: 3}


@pytest.mark.parametrize(
    "table",
    [{}, {"0": 0.8}, {"4": 1.2}, {"4": 0}, {"4": 0.5, "10": 0.7}, {"four": 0.5}, {"4": None},
     [0.5]],
)  # fmt: skip
def test_a_bad_bundle_table_is_refused(table: object) -> None:
    assert not CHECKS[("derating", "bundle_factor_by_count")].check(table)


def test_a_good_bundle_table_is_accepted() -> None:
    check = CHECKS[("derating", "bundle_factor_by_count")].check
    assert check({"1": 1, "4": 0.76, "10": 0.57}) and check({"4": 0.5, "10": 0.5})
