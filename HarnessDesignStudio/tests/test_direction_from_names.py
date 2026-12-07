# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Directions read from names are a warning (design of 5.4.0, 7.3). `link-direction`,
`wire-direction` and `direction-conflict` stay errors when a person set the directions on the pins
(`Pin.direction`); when a direction is only read from a signal name through the interface types,
the finding is a warning that a waiver can clear. On a test bench, TX of the device under test to
TX of a breakout box is often on purpose."""

from harness_design_studio.core.checks import Finding
from harness_design_studio.core.drc.rules import RULES
from harness_design_studio.core.model import Project
from tests.electrical_support import hand_made, set_pin
from tests.test_drc import pos_direction_conflict, pos_link_direction


def fire(rule_id: str, p: Project) -> list[Finding]:
    return next(r for r in RULES if r.id == rule_id).run(p)


def weights(found: list[Finding]) -> set[tuple[str, bool, bool]]:
    return {(f.severity, f.can_waive, f.can_deviate) for f in found}


WARNING = {("warning", True, False)}
ERROR = {("error", False, False)}


def test_link_direction() -> None:
    p = pos_link_direction()  # TX+ paired with TX+: both read as outputs from the name
    assert weights(fire("link-direction", p)) == WARNING
    set_pin(p, "OBC-J01", "1", direction="out")
    assert weights(fire("link-direction", p)) == WARNING  # one side set is not enough
    set_pin(p, "RW1-J02", "1", direction="out")
    assert weights(fire("link-direction", p)) >= ERROR


def test_wire_direction() -> None:
    p, _hid = hand_made(["TX+"], ["TX+"], [("1", "1")])
    assert weights(fire("wire-direction", p)) == WARNING
    set_pin(p, "OBC-J03", "1", direction="out")
    assert weights(fire("wire-direction", p)) == WARNING
    set_pin(p, "RW1-J02", "1", direction="out")
    assert weights(fire("wire-direction", p)) == ERROR
    set_pin(p, "OBC-J03", "1", direction="in")  # an input to an output: no finding
    assert fire("wire-direction", p) == []


def test_wire_direction_two_inputs() -> None:
    p, _hid = hand_made(["RX+"], ["RX+"], [("1", "1")])
    assert weights(fire("wire-direction", p)) == WARNING
    set_pin(p, "OBC-J03", "1", direction="in")
    set_pin(p, "RW1-J02", "1", direction="in")
    assert weights(fire("wire-direction", p)) == ERROR


def test_direction_conflict() -> None:
    p = pos_direction_conflict()
    found = fire("direction-conflict", p)
    assert found and weights(found) == WARNING
    wire = found[0].object_id
    h = next(x for x in p.harnesses.values() if any(w.id == wire for w in x.wires))
    w = next(w for w in h.wires if w.id == wire)
    for cid, pin in ((w.from_connector, w.from_pin), (w.to_connector, w.to_pin)):
        box = next(c for c in h.connectors if c.id == cid).mates_with or ""
        set_pin(p, box, pin, direction="out")
    assert weights([f for f in fire("direction-conflict", p) if f.object_id == wire]) >= ERROR


def test_the_title_does_not_change() -> None:
    """Only the weight changes: the text of the finding is the one of 5.3.0."""
    p = pos_link_direction()
    (first, *_rest) = fire("link-direction", p)
    assert "both are outputs" in first.title and "Pair the pin" in first.title
