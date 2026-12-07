# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Your own device and your own harness, typed in one window (design of 5.4.0, part C)."""

import pytest

from harness_design_studio.core import own_design as od
from harness_design_studio.core.commands import apply_ops
from harness_design_studio.core.edit import EditError
from harness_design_studio.core.model import Project
from harness_design_studio.core.model.physical import LOOSE_ROLE
from harness_design_studio.core.samples import start_project


def ids(text: str) -> list[str]:
    return [r.id for r in od.parse_pins(text)[0]]


def test_a_number_a_range_and_a_list() -> None:
    assert ids("4") == ["1", "2", "3", "4"]
    assert ids("A1-A4") == ["A1", "A2", "A3", "A4"]
    assert ids("A1-4") == ids("A1-A4")
    assert ids("1-3") == ["1", "2", "3"]
    assert ids("1, 2, GND") == ["1", "2", "GND"]
    assert ids("1-2; SHIELD\nA1-A2") == ["1", "2", "SHIELD", "A1", "A2"]


def test_a_name_the_pin_rule_does_not_take_becomes_the_signal() -> None:
    rows, notes = od.parse_pins("1, +5V, VCC TEST, 2")
    assert [(r.id, r.signal) for r in rows] == [
        ("1", None),
        ("3", "+5V"),
        ("4", "VCC TEST"),
        ("2", None),
    ]
    assert len(notes) == 2 and "+5V" in notes[0] and "pin 3" in notes[0]


@pytest.mark.parametrize("text", ["", " , ", "0", "1, 1", "A8-A1", "100000"])
def test_what_is_refused_says_why(text: str) -> None:
    with pytest.raises(EditError):
        od.parse_pins(text)


def project() -> Project:
    return start_project()


def test_a_device_with_connectors_of_any_size_in_one_step() -> None:
    p = project()
    specs = [
        od.ConnectorSpec("J1", "37"),
        od.ConnectorSpec("J2", "1, 2, +28V"),
        od.ConnectorSpec("", "37"),
    ]
    ops, uid, notes = od.plan_own_device(p, "Breakout box", specs)
    apply_ops(p, ops)
    assert p.units[uid].name == "Breakout box"
    conns = sorted((c for c in p.connectors.values() if c.unit_id == uid), key=lambda c: c.id)
    assert [len(c.pins) for c in conns] == [37, 3, 37]
    assert conns[0].name == "J1" and conns[1].name == "J2"
    assert conns[0].part_id == conns[2].part_id == "GENERIC-37"  # (made once, used again)
    assert p.parts["GENERIC-37"].unverified and p.parts["GENERIC-37"].approval == "pending"
    assert [(x.id, x.signal) for x in conns[1].pins] == [("1", None), ("2", None), ("3", "+28V")]
    assert notes and "+28V" in notes[0]


def test_a_device_needs_a_name_and_unique_connector_names() -> None:
    with pytest.raises(EditError):
        od.plan_own_device(project(), " ")
    with pytest.raises(EditError, match="Two connectors"):
        od.plan_own_device(
            project(), "DUT", [od.ConnectorSpec("J1", "2"), od.ConnectorSpec("j1", "2")]
        )
    with pytest.raises(EditError, match="J9"):
        od.plan_own_device(project(), "DUT", [od.ConnectorSpec("J9", "")])


def test_a_harness_first_with_its_connectors_needs_no_device() -> None:
    p = project()
    specs = [od.ConnectorSpec("P1", "1-4"), od.ConnectorSpec("P2", "1, 2, GND")]
    ops, hid, _ = od.plan_own_harness(p, "Test lead A", specs)
    apply_ops(p, ops)
    h = p.harnesses[hid]
    assert h.name == "Test lead A" and not p.units
    assert [c.name for c in h.connectors] == ["P1", "P2"]
    assert all(c.role == LOOSE_ROLE for c in h.connectors)
    assert [x.id for x in h.connectors[1].pins] == ["1", "2", "GND"]
