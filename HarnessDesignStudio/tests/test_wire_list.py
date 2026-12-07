# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A wire list typed or pasted into a harness (design of 5.4.0, part D2)."""

from harness_design_studio.core.commands import apply_ops
from harness_design_studio.core.model import Project
from harness_design_studio.core.own_design import (
    ConnectorSpec,
    parse_wire_list,
    plan_own_harness,
    plan_wire_list,
)
from harness_design_studio.core.samples import start_project


def lead() -> tuple[Project, str]:
    p = start_project()
    ops, hid, _ = plan_own_harness(
        p, "Lead", [ConnectorSpec("P1", "1-4"), ConnectorSpec("P2", "1, 2, 3, GND")]
    )
    apply_ops(p, ops)
    return p, hid


def test_ends_in_every_form() -> None:
    p, hid = lead()
    h = p.harnesses[hid]
    c1, c2 = (c.id for c in h.connectors)
    text = "From\tTo\tSignal\nP1.1 P2.1 28V\nP1:2, P2:2\nP2\tGND\tP1\t3\n# a note\n\np1.4 P1.3 LOOP"
    ends, problems = parse_wire_list(p, hid, text)
    assert problems == []
    assert ends == [
        (c1, "1", c2, "1", "28V"),
        (c1, "2", c2, "2", None),
        (c2, "GND", c1, "3", None),
        (c1, "4", c1, "3", "LOOP"),
    ]


def test_problems_name_the_line() -> None:
    p, hid = lead()
    ends, problems = parse_wire_list(p, hid, "P1.1 P2.1\nP9.1 P2.2\nP1.7 P2.2\nP1.1 P1.1\nP1.1")
    assert len(ends) == 1
    assert problems == [
        f"Line 2: {hid} has no connector 'P9'.",
        "Line 3: connector P1 has no pin '7'.",
        "Line 4: a wire cannot start and end on the same pin.",
        "Line 5: give two ends, for example P1.3 P2.5.",
    ]


def test_the_list_is_one_step_and_only_when_clean() -> None:
    p, hid = lead()
    ops, problems = plan_wire_list(p, hid, "P1.1 P2.1 28V\nP1.2 P2.GND RTN")
    assert problems == [] and ops
    apply_ops(p, ops)
    wires = p.harnesses[hid].wires
    assert [w.from_pin for w in wires] == ["1", "2"] and [w.to_pin for w in wires] == ["1", "GND"]
    ops, problems = plan_wire_list(p, hid, "P1.3 P2.3\nP1.9 P2.2")
    assert ops == [] and problems == ["Line 2: connector P1 has no pin '9'."]
