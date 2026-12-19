# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Solder joints with several inputs and several outputs (roadmap R96, R-SJ-01..R-SJ-10):
`HarnessDoc.add_solder_joint(inputs, outputs)` makes the pins IN1..INn and OUT1..OUTm (one output
stays `OUT`, as before); `add_joint_pin` and `remove_joint_pin` add or remove one input or output
of a joint. The rules, the nets and the plan take all pins of the joint as one node, and upstream
WireViz reads and draws the `.yml`.

All values are EXAMPLE values for the tests, not a real design."""

from __future__ import annotations

import io
import shutil
from contextlib import redirect_stdout
from pathlib import Path

import pytest
from test_ods_plan import sheets_of

from hds.adapter import load_harness, view_of
from hds.drc.context import Ctx
from hds.meta import PinMeta, Waiver
from hds.ods import verify_plan, write_plan
from hds.ods.plan import plan_bytes
from hds.yaml_writer import DocError, HarnessDoc
from wireviz import wireviz

needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")
OUTS = ["OUT1", "OUT2"]


def power_joint() -> HarnessDoc:
    """14 power pins from two connectors (P1, P2: 7 each) into joint S1; its two outputs go to
    two pins of the unit connector P3 (EXAMPLE)."""
    doc = HarnessDoc()
    doc.add_connector("P1", "1-7")
    doc.add_connector("P2", "1-7")
    doc.add_connector("P3", "1-2")
    sid = doc.add_solder_joint(14, 2)
    assert sid == "S1"
    for n in range(1, 15):
        plug, pin = ("P1", n) if n <= 7 else ("P2", n - 7)
        doc.add_wire((plug, str(pin)), (sid, f"IN{n}"))
    doc.add_wire((sid, "OUT1"), ("P3", "1"))
    doc.add_wire((sid, "OUT2"), ("P3", "2"))
    doc.check()
    return doc


def test_a_joint_has_several_inputs_and_several_outputs() -> None:
    doc = HarnessDoc()
    sid = doc.add_solder_joint(14, 2)
    pins = [f"IN{n}" for n in range(1, 15)] + OUTS
    assert doc.connectors[sid] == {"type": "Solder joint", "pins": pins}
    assert doc.is_joint(sid) and set(doc.meta.pins[sid]) == set(pins)
    assert {r.termination for r in doc.meta.pins[sid].values()} == {"solder"}
    assert doc.joint_sides(sid) == (pins[:14], OUTS)
    big = doc.add_solder_joint(32, 16)
    assert len(doc.pins(big)) == 48 and doc.pins(big)[-1] == "OUT16"
    assert doc.add_solder_joint(1, 2) == "S3"  # one input into two outputs
    assert doc.pins("S3") == ["IN1", "OUT1", "OUT2"]
    assert doc.add_solder_joint(64, 64, cid="SJ_MAX") == "SJ_MAX"
    # one output keeps the one pin OUT, as before
    assert doc.pins(doc.add_solder_joint(2)) == ["IN1", "IN2", "OUT"]
    doc.check()


def test_the_joint_is_one_net_from_two_input_connectors_to_two_outputs() -> None:
    doc = power_joint()
    [net] = Ctx(view_of(doc.data, doc.meta)).nets()
    ends = {(c, p) for c, p in net.ends}
    assert ends == {("P1", str(n)) for n in range(1, 8)} | {("P2", str(n)) for n in range(1, 8)} | {
        ("P3", "1"),
        ("P3", "2"),
    }
    assert len(net.wires) == 16
    # without the joint mark, the same connector joins nothing: 16 nets
    doc.meta.connectors.pop("S1")
    assert len(Ctx(view_of(doc.data, doc.meta)).nets()) == 16


def test_the_plan_tests_the_joint_as_one_node(tmp_path: Path) -> None:
    doc = power_joint()
    path = tmp_path / "joint.yml"
    doc.save(path)
    view = load_harness(path)
    s1 = view.connector("S1")
    assert s1 is not None and s1.is_splice and s1.is_joint
    rows = [r for r in sheets_of(plan_bytes(view))["Test"] if r]
    body = [r for r in rows if len(r) > 6 and r[6] == "continuity"]
    assert len(body) == 15  # one continuity test from the first pin to each other pin
    assert {str(r[1]) for r in body} == {"N1"}  # one net, so no isolation test either
    assert {str(r[3]) for r in body} == {"P1.1"} and str(body[-1][4]) == "P3.2"
    assert not [r for r in body if "S1" in f"{r[3]} {r[4]}"]  # the joint is not probed
    assert not [r for r in rows if len(r) > 6 and r[6] == "isolation"]
    assert verify_plan(write_plan(view, tmp_path / "joint.ods"), view) == []


def test_upstream_wireviz_reads_the_many_to_many_joint(tmp_path: Path) -> None:
    doc = power_joint()
    path = tmp_path / "joint.yml"
    doc.save(path)
    with redirect_stdout(io.StringIO()):
        harness = wireviz.parse(path, return_types="harness")
    pins = [str(p) for p in harness.connectors["S1"].pins]  # type: ignore[attr-defined]
    assert pins[-2:] == OUTS and len(pins) == 16
    assert "joint" not in path.read_text(encoding="utf-8").replace("Solder joint", "")


@needs_dot
def test_upstream_wireviz_renders_the_many_to_many_joint(tmp_path: Path) -> None:
    doc = power_joint()
    path = tmp_path / "joint.yml"
    doc.save(path)
    with redirect_stdout(io.StringIO()):
        wireviz.parse(path, output_formats=("svg",), output_dir=tmp_path)
    svg = (tmp_path / "joint.svg").read_text(encoding="utf-8")
    assert all(name in svg for name in ("IN14", "OUT1", "OUT2", "Solder joint"))


# ---- Add input, Add output, Remove input, Remove output --------------------------------------


def one_output() -> HarnessDoc:
    """A joint S1 of the old form (IN1, IN2, OUT) with a wire on each pin, a note on OUT and a
    waiver on OUT."""
    doc = HarnessDoc()
    doc.add_connector("J1", "2")
    doc.add_connector("J2", "1")
    doc.add_solder_joint()
    doc.add_wire(("J1", "1"), ("S1", "IN1"))
    doc.add_wire(("J1", "2"), ("S1", "IN2"))
    doc.add_wire(("S1", "OUT"), ("J2", "1"))
    doc.meta.pins["S1"]["OUT"] = PinMeta(termination="solder", notes="sleeve EXAMPLE")
    doc.meta.waivers.append(Waiver("pin-unused", "S1:OUT", "EXAMPLE reason"))
    return doc


def test_a_second_output_renames_out_and_its_data_follows() -> None:
    doc = one_output()
    assert doc.add_joint_pin("S1", "output") == "OUT2"
    assert doc.pins("S1") == ["IN1", "IN2", "OUT1", "OUT2"]
    assert [(w.from_connector, w.from_pin) for w in doc.wires_at("S1", "OUT1")] == [("S1", "OUT1")]
    assert doc.meta.pin("S1", "OUT1").notes == "sleeve EXAMPLE"
    assert doc.meta.pin("S1", "OUT2") == PinMeta(termination="solder")
    assert [w.target for w in doc.meta.waivers] == ["S1:OUT1"]
    assert "OUT:" not in doc.to_meta() and "[OUT]" not in doc.to_yaml()
    assert doc.add_joint_pin("S1", "output") == "OUT3"
    assert doc.add_joint_pin("S1", "input") == "IN3"
    assert doc.pins("S1") == ["IN1", "IN2", "IN3", "OUT1", "OUT2", "OUT3"]
    doc.check()


def test_add_then_remove_gives_back_the_same_files() -> None:
    doc = one_output()
    before = doc.to_yaml(), doc.to_meta()
    doc.add_joint_pin("S1", "output")
    doc.add_joint_pin("S1", "input")
    assert doc.remove_joint_pin("S1", "input") == "IN3"
    assert doc.remove_joint_pin("S1", "output") == "OUT2"
    assert doc.pins("S1") == ["IN1", "IN2", "OUT"]  # one output is OUT again
    assert (doc.to_yaml(), doc.to_meta()) == before


def test_a_pin_with_wires_is_not_removed_and_the_wires_are_named() -> None:
    doc = power_joint()
    before = doc.to_yaml(), doc.to_meta()
    with pytest.raises(DocError, match=r"OUT2 of S1 has wires \(W16:1\)"):
        doc.remove_joint_pin("S1", "output")
    with pytest.raises(DocError, match=r"IN14 of S1 has wires \(W14:1\)"):
        doc.remove_joint_pin("S1", "input")
    assert (doc.to_yaml(), doc.to_meta()) == before


def test_a_joint_keeps_one_input_one_output_and_3_pins() -> None:
    doc = HarnessDoc()
    doc.add_solder_joint(2, 1)
    with pytest.raises(DocError, match="at least one input, one output and 3 pins"):
        doc.remove_joint_pin("S1", "input")
    with pytest.raises(DocError, match="at least one input"):
        doc.remove_joint_pin("S1", "output")
    doc.add_solder_joint(64, 64, cid="BIG")
    with pytest.raises(DocError, match="64 inputs already"):
        doc.add_joint_pin("BIG", "input")
    with pytest.raises(DocError, match="64 outputs already"):
        doc.add_joint_pin("BIG", "output")
    with pytest.raises(DocError, match="inputs and outputs, not 'middle'"):
        doc.add_joint_pin("S1", "middle")


def test_only_a_joint_of_in_and_out_pins_gets_inputs_and_outputs() -> None:
    doc = HarnessDoc()
    doc.add_connector("J1", "2")
    doc.add_splice()
    assert doc.joint_sides("J1") is None and doc.joint_sides("S1") is None
    doc.set_joint("J1", "solder")  # an imported lap splice: pins 1 and 2
    assert doc.joint_sides("J1") is None
    before = doc.to_yaml(), doc.to_meta()
    with pytest.raises(DocError, match="not a solder joint with the pins IN1"):
        doc.add_joint_pin("J1", "input")
    assert (doc.to_yaml(), doc.to_meta()) == before


def test_a_new_pin_takes_the_termination_and_the_signal_list_of_the_joint() -> None:
    doc = HarnessDoc()
    doc.add_solder_joint(2, 2)
    doc.set_splice_termination("S1", "crimp")
    doc.set_signal("S1", "OUT2", "+28V_EX")
    doc.add_joint_pin("S1", "input")
    assert doc.connectors["S1"]["pinlabels"] == ["", "", "", "", "+28V_EX"]
    assert doc.meta.pin("S1", "IN3").termination == "crimp"
    doc.check()


def test_a_set_of_several_wires_on_out_follows_the_rename() -> None:
    """A file with one connection set of two wires (written by hand): the document splits it
    into one set per wire on load, so the wire on OUT follows it to OUT1."""
    doc = HarnessDoc.from_yaml(
        "connectors:\n"
        "  J1: {pins: [1, 2]}\n"
        "  S1: {type: Solder joint, pins: [IN1, IN2, OUT]}\n"
        "cables:\n"
        "  W1: {wirecount: 2}\n"
        "connections:\n"
        "  - [{J1: [1, 2]}, {W1: [1, 2]}, {S1: [IN1, OUT]}]\n"
    )
    doc.set_joint("S1", "solder")
    assert doc.add_joint_pin("S1", "output") == "OUT2"
    assert [w.id for w in doc.wires_at("S1", "OUT1")] == ["W1:2"]
    assert not doc.wires_at("S1", "OUT")


def test_a_mate_on_out_is_refused_and_nothing_changes() -> None:
    doc = HarnessDoc.from_yaml(
        "connectors:\n  J1: {pins: [1]}\n  S1: {type: Solder joint, pins: [IN1, IN2, OUT]}\n"
    )
    doc.data["connections"] = [[{"S1": ["OUT"]}, "==>", {"J1": [1]}]]
    doc.check()
    doc.set_joint("S1", "solder")
    before = doc.to_yaml(), doc.to_meta()
    with pytest.raises(DocError, match="a mate names pin OUT of S1"):
        doc.add_joint_pin("S1", "output")
    assert (doc.to_yaml(), doc.to_meta()) == before


# ---- old files ---------------------------------------------------------------------------------
OLD_YML = """connectors:
  J1:
    pins: [1, 2]
  J2:
    pins: [1]
  S1:
    type: Solder joint
    pins: [IN1, IN2, OUT]
cables:
  W1:
    wirecount: 1
  W2:
    wirecount: 1
  W3:
    wirecount: 1
connections:
- - J1: [1]
  - W1: [1]
  - S1: [IN1]
- - J1: [2]
  - W2: [1]
  - S1: [IN2]
- - S1: [OUT]
  - W3: [1]
  - J2: [1]
"""


def test_an_old_joint_file_is_the_same_byte_for_byte_after_load_and_save(tmp_path: Path) -> None:
    doc = HarnessDoc()
    doc.add_connector("J1", "2")
    doc.add_connector("J2", "1")
    doc.add_solder_joint(2)
    doc.add_wire(("J1", "1"), ("S1", "IN1"))
    doc.add_wire(("J1", "2"), ("S1", "IN2"))
    doc.add_wire(("S1", "OUT"), ("J2", "1"))
    assert doc.to_yaml() == OLD_YML  # the default joint is written as before R96
    path = tmp_path / "old.yml"
    doc.save(path)
    yml, meta = path.read_bytes(), (tmp_path / "old.meta.yaml").read_bytes()
    again = HarnessDoc.load(path)
    again.save(path)
    assert path.read_bytes() == yml and (tmp_path / "old.meta.yaml").read_bytes() == meta
    assert again.joint_sides("S1") == (["IN1", "IN2"], ["OUT"])


# ---- the workmanship rules (R97) and the pigtail colours (R94) on IN… and OUT… pins ------------


def test_the_workmanship_rules_count_the_wires_on_every_input_and_output(tmp_path: Path) -> None:
    from hds import config
    from hds.drc import run_drc

    doc = power_joint()
    yml = tmp_path / "pj.yml"
    doc.save(yml)
    cfg = tmp_path / "config"
    config.init_config(cfg)
    config.write_json(cfg / "workmanship.json", {"placeholder": False, "max_wires_per_joint": 15})

    def hits(rule: str) -> list[tuple[str, str]]:
        report = run_drc(load_harness(yml, None, cfg))
        return [(f.target, f.message) for f in report.findings if f.rule_id == rule]

    # 14 inputs and 2 outputs: 16 wires, the two on OUT1 and OUT2 counted too
    [(target, text)] = hits("joint-wire-count")
    assert target == "S1" and text.startswith("16 wires end on the joint S1")
    config.write_json(cfg / "workmanship.json", {"placeholder": False, "max_wires_per_joint": 16})
    assert hits("joint-wire-count") == []
    assert hits("splice-undefined") == []  # every pin of the joint has its termination
    doc.add_joint_pin("S1", "output")  # OUT3 takes the termination too
    doc.save(yml)
    assert hits("splice-undefined") == []


def test_a_wire_from_a_pigtail_pin_to_a_joint_output_takes_the_pigtail_colour() -> None:
    from hds.meta import ConnectorMeta
    from hds.pigtail import expected, fill_wire
    from hds.vocabulary import SHIPPED

    doc = HarnessDoc()
    doc.add_connector("J1", "1-9")
    doc.meta.connectors["J1"] = ConnectorMeta(pigtail="MIL-STD-681")
    doc.add_solder_joint(2, 1)
    doc.add_wire(("J1", "1"), ("S1", "IN1"))
    cable, wire = doc.add_wire(("S1", "OUT"), ("J1", "7"))
    assert fill_wire(doc, SHIPPED, cable, wire) == "BU"  # pin 7 of the code
    out2 = doc.add_joint_pin("S1", "output")  # OUT becomes OUT1; its wire keeps its colour
    assert doc.wire_fields(cable, wire)["colour"] == "BU"
    for pin in doc.pins("S1"):  # the pins of a joint are no pigtail pins
        assert expected(SHIPPED, doc.meta, "S1", pin) is None
    new = doc.add_wire(("S1", out2), ("J1", "8"))
    assert fill_wire(doc, SHIPPED, *new) == "VT"
    doc.check()
