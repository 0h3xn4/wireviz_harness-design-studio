# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The electrical rules (archive drc/electrical.py) and link-direction: pairs, shields, levels and
directions. A conflict of stated directions is an error; one read from signal names only is a
warning that a waiver can accept."""

from __future__ import annotations

from pathlib import Path

from test_drc_support import check, hits, pins, reviewed, skipped, targets

from hds.drc.electrical import name_pair

# ---- pair-untwisted ---------------------------------------------------------------------------


def test_names_that_differ_only_by_the_endings_are_a_pair() -> None:
    assert name_pair("CLK+", "CLK-") == "CLK"
    assert name_pair("CAN_H", "CAN_L") == "CAN_"
    assert name_pair("TXP", "TXN") == "TX"
    assert name_pair("+", "-") is None  # nothing in front of the endings
    assert name_pair("CLK+", "DATA-") is None


def test_a_pair_that_is_not_twisted_is_found(tmp_path: Path) -> None:
    r = check(tmp_path)  # C1:3 CLK+ and C1:4 CLK-
    [f] = hits(r, "pair-untwisted")
    assert f.target == "C1:3+C1:4" and f.severity == "warning"


def test_a_twisted_pair_passes(tmp_path: Path) -> None:
    meta = {"wires": {"C1": {"3": {"twisted_group": "TP1"}, "4": {"twisted_group": "TP1"}}}}
    assert hits(check(tmp_path, meta=meta), "pair-untwisted") == []


def test_the_bench_lead_twists_its_can_pair_and_without_the_group_it_is_found(
    tmp_path: Path,
) -> None:
    assert hits(check(tmp_path, "bench.yml"), "pair-untwisted") == []
    assert targets(check(tmp_path, "bench.yml", meta={}), "pair-untwisted") == ["C1:1+C1:2"]


# ---- signal-unshielded --------------------------------------------------------------------------


def test_a_signal_to_shield_in_an_unshielded_cable_is_found(tmp_path: Path) -> None:
    r = check(tmp_path, config=reviewed(emc={"shielded_signals": ["UART_TX", "+28V"]}))
    assert targets(r, "signal-unshielded") == ["W1:1"]  # C1 (UART_TX) has a shield


def test_signals_in_a_shielded_cable_pass(tmp_path: Path) -> None:
    r = check(tmp_path, config=reviewed(emc={"shielded_signals": ["CLK+", "CLK-"]}))
    assert hits(r, "signal-unshielded") == [] and r.status("signal-unshielded") == "pass"


def test_shielded_signals_are_not_checked_without_the_list(tmp_path: Path) -> None:
    r = check(tmp_path, config=reviewed(emc={}))
    assert skipped(r, "signal-unshielded") == ["config/emc.json: shielded_signals is not set"]


# ---- level-conflict ------------------------------------------------------------------------------

LEVELS = reviewed(segregation={"level_pairs_to_separate": [["28V", "3V3"]]})


def test_a_wire_that_joins_two_levels_kept_apart_is_an_error(tmp_path: Path) -> None:
    meta = pins(J1={"1": {"level": "28V"}}, J2={"1": {"level": " 3v3 "}})
    r = check(tmp_path, meta=meta, config=LEVELS)
    [f] = hits(r, "level-conflict")
    assert f.target == "W1:1" and f.severity == "error"


def test_levels_that_may_meet_pass(tmp_path: Path) -> None:
    meta = pins(J1={"1": {"level": "28V"}}, J2={"1": {"level": "28V"}})
    r = check(tmp_path, meta=meta, config=LEVELS)
    assert hits(r, "level-conflict") == []


def test_a_net_through_a_splice_and_a_mate_are_judged(tmp_path: Path) -> None:
    meta = pins(J1={"1": {"level": "28V"}}, J2={"1": {"level": "28V"}}, J3={"1": {"level": "3V3"}})
    [f, g] = hits(check(tmp_path, "fanout.yml", meta=meta, config=LEVELS), "level-conflict")
    assert f.target == g.target == "W1:1" and "The wires W1:1, W1:2 and W1:3 join" in f.message
    meta = pins(J3={"1": {"level": "28V"}}, P3={"1": {"level": "3V3"}})
    assert targets(check(tmp_path, meta=meta, config=LEVELS), "level-conflict") == ["J3:1+P3:1"]


def test_levels_are_not_checked_without_the_table_or_the_levels(tmp_path: Path) -> None:
    meta = pins(J1={"1": {"level": "28V"}})
    r = check(tmp_path, meta=meta)
    assert skipped(r, "level-conflict") == ["config/segregation.json does not exist"]
    r = check(tmp_path, config=LEVELS)
    assert skipped(r, "level-conflict") == [
        "No pin has a level yet (sidecar pins.<connector>.<pin>.level)"
    ]
    r = check(tmp_path, meta=meta, config=LEVELS)
    assert any("a pin at an end has no level" in s for s in skipped(r, "level-conflict"))


# ---- wire-direction ------------------------------------------------------------------------------


def test_directions_read_from_names_give_a_warning(tmp_path: Path) -> None:
    r = check(tmp_path)  # UART_TX at both ends of C1:1, UART_RX at both ends of C1:2
    by = {f.target: f for f in hits(r, "wire-direction")}
    assert set(by) == {"C1:1", "C1:2"}
    assert {f.severity for f in by.values()} == {"warning"}
    assert "read from the name" in by["C1:1"].message and "2 outputs" in by["C1:1"].message
    assert "only inputs" in by["C1:2"].message


def test_stated_directions_that_conflict_are_an_error(tmp_path: Path) -> None:
    meta = pins(J1={"3": {"direction": "out"}}, J2={"3": {"direction": "out"}})
    [f] = [f for f in hits(check(tmp_path, meta=meta), "wire-direction") if f.target == "C1:1"]
    assert f.severity == "error" and "stated" in f.message


def test_a_stated_direction_wins_over_the_name(tmp_path: Path) -> None:
    meta = pins(J1={"3": {"direction": "out"}}, J2={"3": {"direction": "in"}})
    assert "C1:1" not in targets(check(tmp_path, meta=meta), "wire-direction")


def test_a_fan_out_through_a_splice(tmp_path: Path) -> None:
    one = pins(
        J1={"1": {"direction": "out"}}, J2={"1": {"direction": "in"}}, J3={"1": {"direction": "in"}}
    )
    assert hits(check(tmp_path, "fanout.yml", meta=one), "wire-direction") == []
    two = pins(
        J1={"1": {"direction": "out"}},
        J2={"1": {"direction": "out"}},
        J3={"1": {"direction": "in"}},
    )
    [f] = hits(check(tmp_path, "fanout.yml", meta=two), "wire-direction")
    assert f.severity == "error" and f.target == "W1:1" and "2 outputs" in f.message
    none = pins(
        J1={"1": {"direction": "in"}}, J2={"1": {"direction": "in"}}, J3={"1": {"direction": "in"}}
    )
    [f] = hits(check(tmp_path, "fanout.yml", meta=none), "wire-direction")
    assert f.severity == "error" and "only inputs" in f.message


def test_unknown_directions_are_not_checked(tmp_path: Path) -> None:
    r = check(tmp_path, "fanout.yml")
    assert hits(r, "wire-direction") == []
    assert any("1 net(s)" in s for s in skipped(r, "wire-direction"))


def test_a_warning_from_names_can_be_waived_with_its_reason(tmp_path: Path) -> None:
    meta = {
        "waivers": [
            {"rule_id": "wire-direction", "target": "C1:1", "reason": "Named from OBC side"}
        ]
    }
    r = check(tmp_path, meta=meta)
    assert targets(r, "wire-direction") == ["C1:2"]
    [w] = [f for f in r.waived if f.rule_id == "wire-direction"]
    assert w.target == "C1:1" and w.waiver_reason == "Named from OBC side"
    assert "waived because: Named from OBC side" in r.to_text()


def test_an_error_of_stated_directions_cannot_be_waived(tmp_path: Path) -> None:
    meta = pins(J1={"3": {"direction": "out"}}, J2={"3": {"direction": "out"}})
    meta["waivers"] = [{"rule_id": "wire-direction", "target": "C1:1", "reason": "Accepted"}]
    r = check(tmp_path, meta=meta)
    assert "C1:1" in targets(r, "wire-direction") and not r.ok
    assert r.waived == []
    [ig] = r.ignored_waivers
    assert "cannot be waived" in ig.why
    assert "an error cannot be waived" in r.to_text()


# ---- link-direction ------------------------------------------------------------------------------


def test_a_mate_of_two_names_that_transmit_is_a_warning(tmp_path: Path) -> None:
    r = check(tmp_path)  # J3 --> P3: SYNC_TX with SYNC_TX, SYNC_RX with SYNC_RX
    by = {f.target: f for f in hits(r, "link-direction")}
    assert set(by) == {"J3:1+P3:1", "J3:2+P3:2"}
    assert {f.severity for f in by.values()} == {"warning"}


def test_a_mate_of_two_stated_outputs_is_an_error(tmp_path: Path) -> None:
    meta = pins(J3={"1": {"direction": "out"}}, P3={"1": {"direction": "out"}})
    [f] = [f for f in hits(check(tmp_path, meta=meta), "link-direction") if f.target == "J3:1+P3:1"]
    assert f.severity == "error" and "Two outputs drive against each other" in f.message


def test_a_mate_of_an_output_and_an_input_passes(tmp_path: Path) -> None:
    meta = pins(
        J3={"1": {"direction": "out"}, "2": {"direction": "in"}},
        P3={"1": {"direction": "in"}, "2": {"direction": "out"}},
    )
    r = check(tmp_path, meta=meta)
    assert hits(r, "link-direction") == [] and r.status("link-direction") == "pass"


def test_a_bidirectional_pin_fits_any_direction(tmp_path: Path) -> None:
    meta = pins(J3={"1": {"direction": "bidir"}, "2": {"direction": "bidir"}})
    r = check(tmp_path, meta=meta)
    assert hits(r, "link-direction") == []


def test_a_whole_connector_mate_pairs_no_pins_and_is_not_checked(tmp_path: Path) -> None:
    r = check(tmp_path, "fanout.yml")  # J2 ==> J3
    assert hits(r, "link-direction") == []
    assert any("J2 and J3" in s and "==>" in s for s in skipped(r, "link-direction"))
