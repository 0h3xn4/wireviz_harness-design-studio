# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Electrical rules after human factors audit 6 (HF6-02, HF6-05; R-HF-93, R-HF-94):
`wire-direction` counts the pins of one box connector with the same signal name as one output
and does not judge a return or ground net for two outputs, while two different outputs on one net
stay an error; a box connector that looks like a solder joint without the sidecar `joint` is the
warning `joint-unmarked`, and `power-return-short` lists the nets through it as not checked
instead of "pass". All names are EXAMPLE names."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from test_drc_support import check_text, hits, skipped

from hds.drc import RULES

# A supply with two contacts in parallel into a power joint, two loads; the load returns into a
# return joint that runs back to two return contacts of the supply (the flatsat directions: load
# returns stated out).
BENCH = """\
connectors:
  PSU_J1:
    pins: [1, 2, 6, 7]
    pinlabels: [EX_28V, EX_28V, EX_RTN, EX_RTN]
  SJ1:
    type: Solder joint
    pins: [IN1, IN2, OUT1, OUT2]
  SJ2:
    type: Solder joint
    pins: [IN1, IN2, OUT1, OUT2]
  LDA_J1:
    pins: [1, 2]
    pinlabels: [EX_28V_A, EX_RTN_A]
  LDB_J1:
    pins: [1, 2]
    pinlabels: [EX_28V_B, EX_RTN_B]
cables:
  W1: {wirecount: 2, colors: [RD, RD]}
  W2: {wirecount: 2, colors: [RD, RD]}
  W3: {wirecount: 2, colors: [BK, BK]}
  W4: {wirecount: 2, colors: [BK, BK]}
connections:
  - - PSU_J1: [1, 2]
    - W1: [1, 2]
    - SJ1: [IN1, IN2]
  - - SJ1: [OUT1, OUT2]
    - W2: [1, 2]
  - - LDA_J1: [1]
    - W2: [1]
  - - LDB_J1: [1]
    - W2: [2]
  - - LDA_J1: [2]
    - W3: [1]
    - SJ2: [IN1]
  - - LDB_J1: [2]
    - W3: [2]
    - SJ2: [IN2]
  - - SJ2: [OUT1, OUT2]
    - W4: [1, 2]
    - PSU_J1: [6, 7]
"""

PINS: dict[str, Any] = {
    "PSU_J1": {
        "1": {"role": "power", "direction": "out"},
        "2": {"role": "power", "direction": "out"},
        "6": {"role": "return", "direction": "in"},
        "7": {"role": "return", "direction": "in"},
    },
    "LDA_J1": {
        "1": {"role": "power", "direction": "in"},
        "2": {"role": "return", "direction": "out"},
    },
    "LDB_J1": {
        "1": {"role": "power", "direction": "in"},
        "2": {"role": "return", "direction": "out"},
    },
}
JOINTS = {"SJ1": {"joint": True}, "SJ2": {"joint": True}}


def meta(pins: dict[str, Any] | None = None, joints: bool = True) -> dict[str, Any]:
    return {"connectors": JOINTS if joints else {}, "pins": PINS if pins is None else pins}


# ---- R-HF-93: wire-direction -------------------------------------------------------------------
def test_parallel_supply_contacts_and_a_return_joint_are_no_error(tmp_path: Path) -> None:
    r = check_text(tmp_path, BENCH, meta())
    assert hits(r, "wire-direction") == []
    assert r.status("wire-direction") == "pass"


def test_two_different_outputs_of_two_boxes_on_one_net_stay_an_error(tmp_path: Path) -> None:
    # LDB's power pin becomes a second supply output with its own name: a real out+out
    pins = {**PINS, "LDB_J1": {"1": {"role": "power", "direction": "out"}}}
    r = check_text(tmp_path, BENCH, meta(pins))
    [f] = hits(r, "wire-direction")
    assert f.severity == "error"
    assert "pin 1 of PSU_J1" in f.message and "pin 1 of LDB_J1" in f.message


def test_two_outputs_of_one_box_with_different_names_stay_an_error(tmp_path: Path) -> None:
    yml = BENCH.replace("pinlabels: [EX_28V, EX_28V,", "pinlabels: [EX_28V_1, EX_28V_2,")
    r = check_text(tmp_path, yml, meta())
    [f] = hits(r, "wire-direction")
    assert f.severity == "error"


def test_a_net_of_only_inputs_is_still_judged(tmp_path: Path) -> None:
    pins = {**PINS, "PSU_J1": {**PINS["PSU_J1"], "1": {"role": "power", "direction": "in"}}}
    pins["PSU_J1"]["2"] = {"role": "power", "direction": "in"}
    r = check_text(tmp_path, BENCH, meta(pins))
    assert any("only inputs" in f.message for f in hits(r, "wire-direction"))


# ---- R-HF-94: joint-unmarked ------------------------------------------------------------------
def test_the_new_rule_is_a_warning() -> None:
    [rule] = [r for r in RULES if r.id == "joint-unmarked"]
    assert rule.severity == "warning"


def test_a_solder_joint_without_the_flag_is_named(tmp_path: Path) -> None:
    r = check_text(tmp_path, BENCH, meta(joints=False))
    found = hits(r, "joint-unmarked")
    assert [f.target for f in found] == ["SJ1", "SJ2"]
    assert all(f.severity == "warning" for f in found)
    assert "Treat as solder joint" in found[0].message


def test_a_short_through_an_unmarked_joint_is_not_a_pass(tmp_path: Path) -> None:
    # LDB's return pin wired into the power joint: a short of power to return through SJ1
    yml = BENCH.replace("  - - LDB_J1: [2]\n    - W3: [2]\n    - SJ2: [IN2]\n", "")
    yml = yml.replace("pins: [IN1, IN2, OUT1, OUT2]", "pins: [IN1, IN2, IN3, OUT1, OUT2]", 1)
    yml += "  - - LDB_J1: [2]\n    - W3: [2]\n    - SJ1: [IN3]\n"
    marked = check_text(tmp_path, yml, meta())
    assert len(hits(marked, "power-return-short")) == 1
    bare = check_text(tmp_path, yml, meta(joints=False))
    assert hits(bare, "power-return-short") == []
    assert bare.status("power-return-short") != "pass"
    assert any(
        "SJ1 and SJ2 look like solder joints" in s for s in skipped(bare, "power-return-short")
    )


def test_pin_names_alone_mark_a_joint_and_joint_false_silences_it(tmp_path: Path) -> None:
    yml = BENCH.replace("    type: Solder joint\n", "")
    r = check_text(tmp_path, yml, meta(joints=False))
    assert [f.target for f in hits(r, "joint-unmarked")] == ["SJ1", "SJ2"]
    no = {"connectors": {"SJ1": {"joint": False}, "SJ2": {"joint": False}}, "pins": PINS}
    assert hits(check_text(tmp_path, yml, no), "joint-unmarked") == []


def test_a_box_with_only_input_pins_is_no_joint(tmp_path: Path) -> None:
    yml = BENCH.replace(
        "    type: Solder joint\n    pins: [IN1, IN2, OUT1, OUT2]",
        "    pins: [IN1, IN2, OUT1, OUT2]",
        1,
    )
    yml = yml.replace("pins: [IN1, IN2, OUT1, OUT2]", "pins: [IN1, IN2, IN3, IN4]", 1)
    yml = yml.replace("SJ1: [OUT1, OUT2]", "SJ1: [IN3, IN4]")
    r = check_text(tmp_path, yml, meta(joints=False))
    assert [f.target for f in hits(r, "joint-unmarked")] == ["SJ2"]


def test_a_marked_joint_is_quiet(tmp_path: Path) -> None:
    r = check_text(tmp_path, BENCH, meta())
    assert hits(r, "joint-unmarked") == []
    assert r.status("joint-unmarked") == "pass"
