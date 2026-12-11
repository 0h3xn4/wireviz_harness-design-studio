# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The rules on what the wiring says or leaves out (audit 2026-12, batch B2): wire-signal-mismatch
(AUD-02), wire-end-open and the open nets of the net rules (AUD-17), part-unused (AUD-11),
length-missing (AUD-18) and gauge-unit-missing (AUD-04). Each one is a warning that a waiver can
accept. All values are EXAMPLE values for the tests."""

from __future__ import annotations

from pathlib import Path

import pytest
from test_drc_support import check, check_text, hits, pins, skipped, targets

from hds.drc import rule

TWO = """
connectors:
  J1: {pins: [1, 2, 3], pinlabels: [CAN_H, CAN_L, GND]}
  J2: {pins: [1, 2, 3], pinlabels: [CAN_H, CAN_L, GND]}
cables:
  C1: {wirecount: 3, gauge: 0.25 mm2, length: 1}
connections:
  - - J1: [1, 2, 3]
    - C1: [1, 2, 3]
    - J2: [%s]
"""


@pytest.mark.parametrize(
    "rule_id",
    ["wire-signal-mismatch", "wire-end-open", "part-unused", "length-missing",
     "gauge-unit-missing"],
)  # fmt: skip
def test_the_new_rules_are_warnings_with_a_reason_and_a_fix(rule_id: str) -> None:
    r = rule(rule_id)
    assert r.severity == "warning" and r.requirements == () and r.basis
    assert r.why.endswith(".") and r.fix.endswith(".")


# ---- wire-signal-mismatch (AUD-02) -----------------------------------------------------------


def test_a_crossed_pair_is_found(tmp_path: Path) -> None:
    r = check_text(tmp_path, TWO % "2, 1, 3")
    assert targets(r, "wire-signal-mismatch") == ["C1:1", "C1:2"]
    f = hits(r, "wire-signal-mismatch")[0]
    assert f.severity == "warning"
    assert "pin 1 of J1 (CAN_H) and pin 2 of J2 (CAN_L)" in f.message


def test_the_same_names_and_tx_to_rx_pass(tmp_path: Path) -> None:
    assert hits(check_text(tmp_path, TWO % "1, 2, 3"), "wire-signal-mismatch") == []
    r = check(tmp_path)  # lead.yml: the same names at both ends
    assert hits(r, "wire-signal-mismatch") == []
    uart = """
connectors:
  J1: {pins: [1, 2], pinlabels: [UART_TX, UART_RX]}
  J2: {pins: [1, 2], pinlabels: [uart_rx, UART_TX]}
cables:
  W1: {wirecount: 2, gauge: 24 AWG, length: 1}
connections:
  - - J1: [1, 2]
    - W1: [1, 2]
    - J2: [1, 2]
"""
    r = check_text(tmp_path, uart)
    assert hits(r, "wire-signal-mismatch") == []
    assert r.status("wire-signal-mismatch") == "pass"


def test_a_wire_with_an_unnamed_end_is_listed_as_not_checked(tmp_path: Path) -> None:
    r = check(tmp_path, "power.yml")  # J1:2 has no name, but no wire on it; all named: pass
    assert hits(r, "wire-signal-mismatch") == []
    unnamed = TWO.replace("[CAN_H, CAN_L, GND]}\ncables", "[CAN_H, '', GND]}\ncables")
    r = check_text(tmp_path, unnamed % "1, 2, 3")
    assert skipped(r, "wire-signal-mismatch") == [
        "Signal names were not compared for 1 wire(s) (first: C1:2): a pin at an end has no "
        "signal name (WireViz pinlabels)"
    ]


def test_a_signal_mismatch_can_be_waived(tmp_path: Path) -> None:
    waiver = {"rule_id": "wire-signal-mismatch", "target": "C1:1", "reason": "EXAMPLE"}
    r = check_text(tmp_path, TWO % "2, 1, 3", meta={"waivers": [waiver]})
    assert targets(r, "wire-signal-mismatch") == ["C1:2"]
    assert [f.target for f in r.waived] == ["C1:1"]


# ---- wire-end-open and the open nets (AUD-17) ------------------------------------------------

FLYING = """
connectors:
  J1: {pins: [1, 2], pinlabels: [PWR, RTN]}
cables:
  W1: {wirecount: 2, gauge: 20 AWG, length: 1}
connections:
  - - J1: [1, 2]
    - W1: [1, 2]
"""


def test_an_open_wire_end_is_found(tmp_path: Path) -> None:
    r = check_text(tmp_path, FLYING)
    assert targets(r, "wire-end-open") == ["W1:1", "W1:2"]
    f = hits(r, "wire-end-open")[0]
    assert f.severity == "warning"
    assert f.message == "Wire W1:1 runs from pin 1 of J1 to no connector: the other end is open"
    assert hits(check(tmp_path), "wire-end-open") == []


def test_the_net_rules_list_the_nets_they_skip(tmp_path: Path) -> None:
    meta = pins(J1={"1": {"direction": "out", "current_a": 1}, "2": {"current_a": 1}})
    r = check_text(tmp_path, FLYING, meta=meta)
    want = "not checked for 2 net(s) with an open wire end or fewer than two pins at its ends"
    assert any(want in s for s in skipped(r, "wire-direction"))
    assert any(want in s for s in skipped(r, "current-unbalanced"))


# ---- part-unused (AUD-11) --------------------------------------------------------------------

UNWIRED = """
connectors:
  J1: {pins: [1, 2], type: D-sub}
  J2: {pins: [1, 2], type: D-sub}
  J3: {pins: [1, 2, 3], type: Micro-D, pinlabels: [CAN_H, CAN_L, GND]}
cables:
  W1: {wirecount: 2, length: 1, gauge: 24 AWG}
  W2: {wirecount: 3, length: 2, gauge: 24 AWG}
connections:
  - - J1: [1, 2]
    - W1: [1, 2]
    - J2: [1, 2]
"""


def test_a_declared_connector_or_cable_with_no_wire_is_found(tmp_path: Path) -> None:
    meta = {"connectors": {"J3": {"part_id": "X-MICROD", "mates_device": "OBC"}}}
    r = check_text(tmp_path, UNWIRED, meta=meta)
    assert targets(r, "part-unused") == ["J3", "W2"]
    first = hits(r, "part-unused")[0].message
    assert first.startswith("Connector J3 is in the .yml but in no connection set")


def test_a_template_is_not_an_unused_part(tmp_path: Path) -> None:
    yml = """
connectors:
  X: {pins: [1, 2]}
  F: {style: simple, type: Ferrule}
cables:
  W: {wirecount: 2, gauge: 24 AWG, length: 1}
connections:
  - - X.J1: [1, 2]
    - W.W1: [1, 2]
    - X.J2: [1, 2]
  - - F.
    - W.W2: [1]
    - X.J3: [1]
"""
    r = check_text(tmp_path, yml)
    assert hits(r, "part-unused") == []
    assert r.status("part-unused") == "pass"


# ---- length-missing (AUD-18) -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("length", "text"),
    [("", "has no length"), ("length: 0, ", "has the length 0 m"),
     ("length: -3, ", "has the length -3 m")],
)  # fmt: skip
def test_a_cable_without_a_length_above_zero_is_found(
    tmp_path: Path, length: str, text: str
) -> None:
    yml = TWO.replace("gauge: 0.25 mm2, length: 1}", f"{length}gauge: 0.25 mm2}}")
    r = check_text(tmp_path, yml % "1, 2, 3")
    [f] = hits(r, "length-missing")
    assert f.target == "C1" and f.message.startswith(f"Cable C1 {text}:")
    assert hits(check(tmp_path), "length-missing") == []


# ---- gauge-unit-missing (AUD-04) -------------------------------------------------------------


@pytest.mark.parametrize("gauge", ["24", "0.5"])
def test_a_gauge_without_a_unit_is_found(tmp_path: Path, gauge: str) -> None:
    yml = TWO.replace("gauge: 0.25 mm2", f"gauge: {gauge}")
    r = check_text(tmp_path, yml % "1, 2, 3")
    [f] = hits(r, "gauge-unit-missing")
    g = gauge
    assert f.target == "C1"
    assert f.message == (
        f"Cable C1 gives the gauge {g} with no unit: WireViz reads it as {g} mm². Write {g} AWG "
        f"or {g} mm2, whichever is meant"
    )


def test_a_gauge_with_a_unit_passes(tmp_path: Path) -> None:
    for gauge in ("24 AWG", "0.5 mm2", "24, gauge_unit: AWG"):
        yml = TWO.replace("gauge: 0.25 mm2", f"gauge: {gauge}")
        r = check_text(tmp_path, yml % "1, 2, 3")
        assert hits(r, "gauge-unit-missing") == [], gauge
    assert check(tmp_path).status("gauge-unit-missing") == "pass"


def test_the_gauge_of_a_template_cable_is_read_from_the_template(tmp_path: Path) -> None:
    yml = """
connectors:
  J1: {pins: [1]}
  J2: {pins: [1]}
cables:
  W: {wirecount: 1, gauge: 22, length: 1}
connections:
  - - J1: [1]
    - W.: [1]
    - J2: [1]
"""
    r = check_text(tmp_path, yml)
    assert targets(r, "gauge-unit-missing") == ["__W_1"]
    assert skipped(r, "gauge-unit-missing") == []
