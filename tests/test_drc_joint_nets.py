# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Nets through solder joints and splices (R104 TPL-02): a net that joins a pin of role power
with a pin of role return, ground or signal_ground is an error (`power-return-short`), and the
signal names of the box pins of a joint net are compared (`wire-signal-mismatch`). All names are
EXAMPLE names; the rules read only the roles and names stated in the harness."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from test_drc_support import check_text, hits, skipped

from hds.drc import RULES

# Two power pins of a box run into a solder joint; its output goes to a pin of a second box.
JOINT = """\
connectors:
  J1:
    pins: [1, 2, 3]
    pinlabels: [EXAMPLE_PWR, EXAMPLE_PWR, EXAMPLE_RTN]
  J2:
    pins: [7, 8]
    pinlabels: [EXAMPLE_PWR, EXAMPLE_RTN]
  SJ1:
    type: Solder joint
    pins: [IN1, IN2, OUT]
cables:
  W1:
    wirecount: 3
    colors: [RD, RD, RD]
connections:
  - - J1: [1, 2]
    - W1: [1, 2]
    - SJ1: [IN1, IN2]
  - - SJ1: [OUT]
    - W1: [3]
    - J2: [{far}]
"""

ROLES = {
    "J1": {"1": {"role": "power"}, "2": {"role": "power"}, "3": {"role": "return"}},
    "J2": {"7": {"role": "power"}, "8": {"role": "return"}},
}


def meta(roles: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"connectors": {"SJ1": {"joint": True}}, "pins": ROLES if roles is None else roles}


def test_the_rule_is_registered_as_an_error() -> None:
    [rule] = [r for r in RULES if r.id == "power-return-short"]
    assert rule.severity == "error"


def test_a_joint_that_joins_power_and_return_is_an_error(tmp_path: Path) -> None:
    r = check_text(tmp_path, JOINT.format(far=8), meta())  # the slip: 8 (return) for 7 (power)
    [f] = hits(r, "power-return-short")
    assert f.severity == "error" and not r.ok
    assert "pin 8 of J2 (role return" in f.message and "joint SJ1" in f.message
    assert "pin 1 of J1 (role power" in f.message


def test_the_right_pin_passes(tmp_path: Path) -> None:
    r = check_text(tmp_path, JOINT.format(far=7), meta())
    assert hits(r, "power-return-short") == []
    assert r.status("power-return-short") == "pass"


def test_ground_and_signal_ground_count_as_return(tmp_path: Path) -> None:
    for role in ("ground", "Signal_Ground "):
        roles = {"J1": ROLES["J1"], "J2": {"8": {"role": role}}}
        r = check_text(tmp_path, JOINT.format(far=8), meta(roles))
        assert len(hits(r, "power-return-short")) == 1, role


def test_a_direct_wire_from_power_to_return_is_an_error(tmp_path: Path) -> None:
    yml = """\
connectors:
  J1: {pins: [1], pinlabels: [EXAMPLE_PWR]}
  J2: {pins: [8], pinlabels: [EXAMPLE_RTN]}
cables:
  W1: {wirecount: 1, colors: [RD]}
connections:
  - [{J1: [1]}, {W1: [1]}, {J2: [8]}]
"""
    roles = {"J1": {"1": {"role": "power"}}, "J2": {"8": {"role": "return"}}}
    r = check_text(tmp_path, yml, {"pins": roles})
    [f] = hits(r, "power-return-short")
    assert f.target == "W1:1"


def test_without_roles_the_rule_is_not_checked(tmp_path: Path) -> None:
    r = check_text(tmp_path, JOINT.format(far=8), meta({}))
    assert hits(r, "power-return-short") == []
    assert skipped(r, "power-return-short") == [
        "No pin with a wire has the role power (sidecar pins.<connector>.<pin>.role), so no "
        "net was checked for a short of power to return"
    ]


def test_the_error_cannot_be_waived(tmp_path: Path) -> None:
    m = meta()
    m["waivers"] = [{"rule_id": "power-return-short", "target": "W1:1", "reason": "EXAMPLE"}]
    r = check_text(tmp_path, JOINT.format(far=8), m)
    assert len(hits(r, "power-return-short")) == 1 and r.waived == []
    assert [w.why for w in r.ignored_waivers] == [
        "an error cannot be waived; the finding stays open"
    ]


# ---- signal names of a joint net --------------------------------------------------------------


def test_the_names_of_the_box_pins_of_a_joint_net_are_compared(tmp_path: Path) -> None:
    r = check_text(tmp_path, JOINT.format(far=8), meta({}))
    [f] = hits(r, "wire-signal-mismatch")
    assert f.target == "SJ1" and f.severity == "warning"
    assert "EXAMPLE_PWR (J1:1 and J1:2)" in f.message and "EXAMPLE_RTN (J2:8)" in f.message
    assert not any("end on a splice" in s for s in skipped(r, "wire-signal-mismatch"))


def test_one_name_on_a_joint_net_passes(tmp_path: Path) -> None:
    r = check_text(tmp_path, JOINT.format(far=7), meta({}))
    assert hits(r, "wire-signal-mismatch") == []


def test_the_two_ends_of_one_line_on_a_joint_net_pass(tmp_path: Path) -> None:
    yml = (
        JOINT.format(far=7)
        .replace("[EXAMPLE_PWR, EXAMPLE_PWR, EXAMPLE_RTN]", "[EXAMPLE_TX, EXAMPLE_TX, X]")
        .replace("[EXAMPLE_PWR, EXAMPLE_RTN]", "[EXAMPLE_RX, Y]")
    )
    r = check_text(tmp_path, yml, meta({}))
    assert hits(r, "wire-signal-mismatch") == []


def test_a_joint_net_with_an_unnamed_pin_is_listed_as_not_compared(tmp_path: Path) -> None:
    yml = JOINT.format(far=7).replace("[EXAMPLE_PWR, EXAMPLE_RTN]", "['', EXAMPLE_RTN]")
    r = check_text(tmp_path, yml, meta({}))
    assert hits(r, "wire-signal-mismatch") == []
    assert any("through a splice or a joint" in s for s in skipped(r, "wire-signal-mismatch"))


def test_the_warning_on_a_joint_net_can_be_waived(tmp_path: Path) -> None:
    first = check_text(tmp_path, JOINT.format(far=8), meta({}))
    [f] = hits(first, "wire-signal-mismatch")
    m = meta({})
    m["waivers"] = [{"rule_id": f.rule_id, "target": f.target, "reason": "EXAMPLE"}]
    r = check_text(tmp_path, JOINT.format(far=8), m)
    assert hits(r, "wire-signal-mismatch") == [] and len(r.waived) == 1
