# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The electrical checks of a set-up (design of 5.5.0, `docs/ait/DESIGN_5.5_GSE.md`, section 7,
part D; `core/drc/power.py`, `core/ground.py`): `net-power-return`, `net-outputs`,
`sense-far-end`, the notes `output-no-input`, `sense-local` and `sense-unpaired`, `SENSE_NAMES`
and the electrical columns of a pin table. Each rule fires and stays silent on a small project
made from mini3 (PCDU-J02 plays a bench supply, RW1-J02 and OBC-J03 the devices under test);
every example project stays silent. Example data only, no engineering values."""

from collections.abc import Sequence
from pathlib import Path

import pytest

from harness_design_studio import api
from harness_design_studio.core import drc
from harness_design_studio.core.commands import apply_ops
from harness_design_studio.core.drc import by_rule, power
from harness_design_studio.core.drc.rules import RULES
from harness_design_studio.core.ground import (
    SENSE_NAMES,
    electrical_columns,
    is_sense_name,
    sense_pairs,
    sensed_output,
)
from harness_design_studio.core.io.loader import load_project
from harness_design_studio.core.manual_harness import plan_add_connector, plan_new_harness
from harness_design_studio.core.model import Pin, Project, evolve
from harness_design_studio.core.wires import plan_add_wire
from tests.electrical_support import bare, set_pin

NEW = ("net-power-return", "net-outputs", "sense-far-end")
NOTES = ("output-no-input", "sense-local", "sense-unpaired")
EXAMPLES = Path(__file__).parents[1] / "src/harness_design_studio/resources/examples/projects"


def pins(p: Project, cid: str, rows: Sequence[tuple[str | None, str, str]]) -> None:
    """Pins 1..n of a device connector: (signal, role, direction) each."""
    made = [
        Pin(id=str(k + 1), signal=s, role=r, direction=d)  # type: ignore[arg-type]
        for k, (s, r, d) in enumerate(rows)
    ]
    p.connectors[cid] = evolve(p.connectors[cid], pins=made, carries=[])


def harness(p: Project, name: str, boxes: Sequence[str | None]) -> tuple[str, list[str]]:
    """A harness drawn by hand with one cable connector per box (None: a test plug that plugs into
    nothing, of the part of RW1-J02)."""
    ops, hid = plan_new_harness(p, name)
    apply_ops(p, ops)
    ends = []
    for box in boxes:
        if box is None:
            ops, cid = plan_add_connector(
                p, hid, part_id=p.connectors["RW1-J02"].part_id, role="test"
            )
        else:
            ops, cid = plan_add_connector(p, hid, mates_with=box)
        apply_ops(p, ops)
        ends.append(cid)
    return hid, ends


def wire(p: Project, hid: str, a: tuple[str, str], b: tuple[str, str]) -> None:
    apply_ops(p, plan_add_wire(p, hid, a[0], a[1], b[0], b[1]))


def supply() -> Project:
    """mini3 without harnesses; PCDU-J02 a supply output with remote sense, RW1-J02 a load."""
    p = bare()
    pins(
        p,
        "PCDU-J02",
        [("OUT1+", "power", "out"), ("OUT1-", "return", ""), ("SNS1+", "", ""), ("SNS1-", "", "")],
    )
    pins(p, "RW1-J02", [("PWR", "power", "in"), ("RTN", "return", ""), ("S+", "", ""), ("S-", "", "")])  # fmt: skip
    return p


def found(p: Project, rule: str) -> list[str]:
    r = next(x for x in RULES if x.id == rule)
    return [f.title for f in r.run(p)]


def notes(p: Project) -> dict[str, str]:
    return {h.object_id: h.title for h in power.unchecked(p)}


# ---- registry and names ----------------------------------------------------------------------------


def test_the_three_rules_are_registered_after_the_electrical_rules() -> None:
    ids = [r.id for r in RULES]
    at = ids.index("wire-direction")
    assert len(ids) == 46 and ids[at + 1 : at + 4] == list(NEW)
    assert [r.id for r in api.list_rules()] == ids
    got = {r.id: (r.severity, r.can_waive, r.can_deviate) for r in RULES if r.id in NEW}
    assert got == {
        "net-power-return": ("error", False, True),
        "net-outputs": ("error", False, True),
        "sense-far-end": ("warning", True, False),
    }
    for note in NOTES:
        assert by_rule.NOTES[note][0][0] in NEW


def test_sense_names() -> None:
    assert SENSE_NAMES == (("SNS", "OUT"),)
    assert sensed_output("SNS1+") == "OUT1+" and sensed_output("sns12-") == "OUT12-"
    assert sensed_output("SNS+") == "OUT+"
    assert sensed_output("SENSE1+") is None and sensed_output("SNS1") is None
    assert not is_sense_name("OUT1+") and is_sense_name("SNS2-")
    p = supply()
    pairs = [(s.signal, o.signal if o else None) for s, o in sense_pairs(p.connectors["PCDU-J02"])]
    assert pairs == [("SNS1+", "OUT1+"), ("SNS1-", "OUT1-")]


def test_the_electrical_columns_of_a_pin_table() -> None:
    p = supply()
    assert electrical_columns(p.connectors["PCDU-J02"]) == ("role", "direction")
    set_pin(p, "PCDU-J02", "1", level="28V", current_a=2.0)
    assert electrical_columns(p.connectors["PCDU-J02"]) == ("role", "direction", "level", "current_a")  # fmt: skip
    pins(p, "OBC-J03", [("TX+", "", ""), (None, "", "")])
    assert electrical_columns(p.connectors["OBC-J03"]) == ()


# ---- net-power-return ------------------------------------------------------------------------------


def test_power_to_power_is_silent_and_power_to_return_fires() -> None:
    p = supply()
    hid, (a, b) = harness(p, "Bench", ["PCDU-J02", "RW1-J02"])
    wire(p, hid, (a, "1"), (b, "1"))
    wire(p, hid, (a, "2"), (b, "2"))
    assert found(p, "net-power-return") == []
    p = supply()
    hid, (a, b) = harness(p, "Bench", ["PCDU-J02", "RW1-J02"])
    wire(p, hid, (a, "1"), (b, "2"))  # OUT1+ to the return of the load: reversed polarity
    assert found(p, "net-power-return") == [
        f"Wire {hid}-001 in {hid} joins pin 1 of PCDU-J02 (OUT1+, power) with pin 2 of RW1-J02 "
        "(RTN, return): a short of the supply, or a reversed polarity"
    ]


def test_power_meets_ground_across_two_harnesses() -> None:
    """Two harnesses plug into RW1-J02: the net of the first goes on through the device pin."""
    p = supply()
    set_pin(p, "RW1-J02", "1", role="signal")
    pins(p, "OBC-J03", [("GND", "ground", "")])
    h1, (a, b) = harness(p, "Bench", ["PCDU-J02", "RW1-J02"])
    wire(p, h1, (a, "1"), (b, "1"))
    h2, (c, d) = harness(p, "Tap", ["RW1-J02", "OBC-J03"])
    wire(p, h2, (c, "1"), (d, "1"))
    assert found(p, "net-power-return") == [
        f"The wires {h1}-001 and {h2}-001 in {h1} and {h2} join pin 1 of PCDU-J02 (OUT1+, power) "
        "with pin 1 of OBC-J03 (GND, ground): a short of the supply, or a reversed polarity"
    ]


def test_power_return_can_be_a_deviation() -> None:
    p = supply()
    hid, (a, b) = harness(p, "Bench", ["PCDU-J02", "RW1-J02"])
    wire(p, hid, (a, "1"), (b, "2"))
    f = next(x for x in drc.run(p) if x.rule == "net-power-return")
    assert f.severity == "error" and f.can_deviate and not f.can_waive


# ---- net-outputs -----------------------------------------------------------------------------------


def test_two_supply_outputs_tied_together_across_harnesses() -> None:
    p = supply()
    set_pin(p, "RW1-J02", "1", direction="out")  # a second supply output on the same net
    h1, (a, b) = harness(p, "Bench", ["PCDU-J02", "RW1-J02"])
    wire(p, h1, (a, "1"), (b, "1"))
    assert found(p, "net-outputs") == []  # one harness: wire-direction reports it
    assert any(f.rule == "wire-direction" for f in drc.run(p))
    pins(p, "OBC-J03", [("LOAD", "power", "in")])
    h2, (c, d) = harness(p, "Tap", ["RW1-J02", "OBC-J03"])
    wire(p, h2, (c, "1"), (d, "1"))
    assert found(p, "net-outputs") == [
        f"The wires {h1}-001 and {h2}-001 in {h1} and {h2} join 2 power outputs: pin 1 of "
        "PCDU-J02 (OUT1+, power) and pin 1 of RW1-J02 (PWR, power): two supplies tied together"
    ]


def test_two_outputs_with_a_test_plug_on_the_net() -> None:
    """A net with a pin of a test plug: wire-direction does not judge it, net-outputs does."""
    p = supply()
    pins(p, "OBC-J03", [("TX", "signal", "out")])
    pins(p, "RW1-J02", [("TX", "signal", "out")])
    hid, (a, b, plug) = harness(p, "Bench", ["OBC-J03", "RW1-J02", None])
    wire(p, hid, (a, "1"), (plug, "1"))
    wire(p, hid, (b, "1"), (plug, "1"))
    assert found(p, "net-outputs") == [
        f"The wires {hid}-001 and {hid}-002 in {hid} join 2 outputs: pin 1 of OBC-J03 (TX, signal) "
        "and pin 1 of RW1-J02 (TX, signal): they drive against each other"
    ]


def test_an_output_and_an_input_are_silent() -> None:
    p = supply()
    hid, (a, b) = harness(p, "Bench", ["PCDU-J02", "RW1-J02"])
    wire(p, hid, (a, "1"), (b, "1"))
    assert found(p, "net-outputs") == []
    assert "output-no-input" not in notes(p)


def test_a_power_output_that_reaches_no_input_is_a_note() -> None:
    p = supply()
    set_pin(p, "RW1-J02", "1", direction="")
    hid, (a, b) = harness(p, "Bench", ["PCDU-J02", "RW1-J02"])
    wire(p, hid, (a, "1"), (b, "1"))
    assert notes(p)["output-no-input"] == (
        "1 power output(s) reach no input: OUT1+ of PCDU (PCDU-J02.1) (no pin of the net has the "
        "direction In)"
    )
    assert found(p, "net-outputs") == []
    note = next(f for f in drc.run(p) if f.object_id == "output-no-input")
    assert note.rule == "unchecked-config" and note.severity == "info"


# ---- sense-far-end ---------------------------------------------------------------------------------


def wired_supply(sense_to: str) -> tuple[Project, str]:
    """OUT1+ and OUT1- to the load; SNS1+ and SNS1- to pins 3 and 4 of the load (`load`) or of
    OBC-J03 through a second harness (`other`), to OUT1+ and OUT1- in the supply's own plug
    (`local`), or not wired (`none`)."""
    p = supply()
    hid, (a, b) = harness(p, "Bench", ["PCDU-J02", "RW1-J02"])
    wire(p, hid, (a, "1"), (b, "1"))
    wire(p, hid, (a, "2"), (b, "2"))
    if sense_to == "load":
        wire(p, hid, (a, "3"), (b, "3"))
        wire(p, hid, (a, "4"), (b, "4"))
    elif sense_to == "other":
        pins(p, "OBC-J03", [("TP1", "", ""), ("TP2", "", ""), ("TP3", "", ""), ("TP4", "", "")])
        h2, (c, d) = harness(p, "Sense", ["PCDU-J02", "OBC-J03"])
        wire(p, h2, (c, "3"), (d, "3"))
        wire(p, h2, (c, "4"), (d, "4"))
    elif sense_to == "local":
        wire(p, hid, (a, "3"), (a, "1"))  # a jumper in the supply's own plug
        wire(p, hid, (a, "4"), (a, "2"))
    return p, hid


def test_sense_at_the_load_is_silent() -> None:
    p, _hid = wired_supply("load")
    assert found(p, "sense-far-end") == []
    assert not set(NOTES) & set(notes(p))


def test_sense_at_another_connector_fires() -> None:
    p, _hid = wired_supply("other")
    assert found(p, "sense-far-end") == [
        "SNS1+ of PCDU ends at OBC-J03.3, OUT1+ ends at RW1-J02.1: the sense line does not end "
        "where its output does",
        "SNS1- of PCDU ends at OBC-J03.4, OUT1- ends at RW1-J02.2: the sense line does not end "
        "where its output does",
    ]
    f = next(x for x in drc.run(p) if x.rule == "sense-far-end")
    assert (
        f.severity == "warning" and f.can_waive and drc.locate(p, f.object_id) == ("unit", "PCDU")
    )


def test_local_sensing_is_a_note_and_not_a_finding() -> None:
    p, _hid = wired_supply("local")
    assert found(p, "sense-far-end") == []
    assert notes(p)["sense-local"] == (
        "Local sensing: SNS1+ of PCDU (PCDU-J02.3), SNS1- of PCDU (PCDU-J02.4) end(s) on the "
        "supply itself, so the far end was not checked"
    )


def test_an_unwired_sense_pin_is_silent_and_a_renamed_output_is_a_note() -> None:
    p, _hid = wired_supply("none")
    assert found(p, "sense-far-end") == [] and not set(NOTES) & set(notes(p))
    p, _hid = wired_supply("load")
    set_pin(p, "PCDU-J02", "1", signal="V1+")  # renamed: SNS1+ has no OUT1+ any more
    assert found(p, "sense-far-end") == []
    assert notes(p)["sense-unpaired"] == (
        "Sense pins with no output of their name, so their far end was not checked: SNS1+ of PCDU "
        "(PCDU-J02.3; no pin OUT1+ on PCDU-J02)"
    )


def test_an_output_that_reaches_no_other_device_fires_when_the_sense_line_does() -> None:
    p = supply()
    hid, (a, b) = harness(p, "Bench", ["PCDU-J02", "RW1-J02"])
    wire(p, hid, (a, "3"), (b, "3"))
    assert found(p, "sense-far-end") == [
        "SNS1+ of PCDU ends at RW1-J02.3, but OUT1+ reaches no other device"
    ]


# ---- the examples ----------------------------------------------------------------------------------


@pytest.mark.parametrize("name", sorted(d.name for d in EXAMPLES.iterdir() if d.is_dir()))
def test_no_example_gets_a_finding_or_a_note(name: str) -> None:
    p = load_project(EXAMPLES / name).project
    for rule in NEW:
        assert found(p, rule) == [], rule
    assert notes(p) == {}
