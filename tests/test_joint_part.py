# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The solder joint part: `HarnessDoc.add_solder_joint` makes a WireViz connector with the pins
IN1..INn and OUT and the sidecar mark `joint: true`. Upstream WireViz parses it and draws each
pin; the rules, the nets and the plan take all its pins as one electrical node, as a splice.

All values are EXAMPLE values for the tests, not a real design."""

from __future__ import annotations

import io
import json
import shutil
from contextlib import redirect_stdout
from pathlib import Path

import pytest
import yaml
from test_ods_plan import sheets_of

from hds.adapter import load_harness, view_of
from hds.drc import run_drc
from hds.drc.context import Ctx
from hds.meta import Meta, MetaError, PinMeta
from hds.ods import verify_plan, write_plan
from hds.ods.plan import connector_heading, plan_bytes
from hds.yaml_writer import DocError, HarnessDoc
from wireviz import wireviz

FIX = Path(__file__).parent / "fixtures"
needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")
LEVELS = {"placeholder": False, "level_pairs_to_separate": [["28V", "3V3"]]}


def joined() -> HarnessDoc:
    """J1:1 and J1:2 go into the joint S1 (IN1, IN2); its output goes to J2:1."""
    doc = HarnessDoc()
    doc.add_connector("J1", "2")
    doc.add_connector("J2", "1")
    sid = doc.add_solder_joint()
    assert sid == "S1"
    doc.add_wire(("J1", "1"), (sid, "IN1"))
    doc.add_wire(("J1", "2"), (sid, "IN2"))
    doc.add_wire((sid, "OUT"), ("J2", "1"))
    doc.check()
    return doc


def upstream(path: Path) -> object:
    with redirect_stdout(io.StringIO()):
        return wireviz.parse(path, return_types="harness")


def test_a_joint_has_inputs_and_one_output() -> None:
    doc = HarnessDoc()
    sid = doc.add_solder_joint(3)
    assert doc.connectors[sid] == {"type": "Solder joint", "pins": ["IN1", "IN2", "IN3", "OUT"]}
    assert doc.is_joint(sid) and doc.meta.connector(sid).joint is True
    assert {p: r.termination for p, r in doc.meta.pins[sid].items()} == dict.fromkeys(
        ["IN1", "IN2", "IN3", "OUT"], "solder"
    )
    assert doc.add_solder_joint(16, cid="SJ_A") == "SJ_A"
    assert len(doc.pins("SJ_A")) == 17
    assert doc.add_solder_joint() == "S2"  # the next free S<n>
    doc.check()


@pytest.mark.parametrize(
    ("inputs", "outputs", "message"),
    [
        (0, 2, "1 to 64 inputs"),
        (65, 1, "1 to 64 inputs"),
        (True, 2, "1 to 64 inputs"),
        (2.5, 1, "1 to 64 inputs"),
        (2, 0, "1 to 64 outputs"),
        (2, 65, "1 to 64 outputs"),
        (1, 1, "use Insert > Add splice"),
    ],
)
def test_a_joint_has_1_to_64_inputs_and_outputs_and_3_pins(
    inputs: object, outputs: object, message: str
) -> None:
    doc = joined()
    before = doc.to_yaml(), doc.to_meta()
    with pytest.raises(DocError, match=message):
        doc.add_solder_joint(inputs, outputs)  # type: ignore[arg-type]
    assert (doc.to_yaml(), doc.to_meta()) == before


def test_a_taken_name_is_refused() -> None:
    doc = joined()
    before = doc.to_yaml(), doc.to_meta()
    with pytest.raises(DocError, match="taken"):
        doc.add_solder_joint(cid="J1")
    assert (doc.to_yaml(), doc.to_meta()) == before


def test_the_joint_is_a_splice_in_the_view() -> None:
    doc = joined()
    doc.add_splice()
    view = view_of(doc.data, doc.meta)
    s1 = view.connector("S1")
    assert s1 is not None and s1.is_splice and s1.is_joint
    assert s1.pins == ("IN1", "IN2", "OUT")
    j1 = view.connector("J1")
    assert j1 is not None and not j1.is_splice and not j1.is_joint


def test_the_sidecar_mark_is_strict() -> None:
    with pytest.raises(MetaError, match=r"connectors\.S1\.joint: give true or false"):
        Meta.from_dict({"connectors": {"S1": {"joint": "yes"}}})


def test_a_net_through_a_joint_is_one_net() -> None:
    doc = joined()
    [net] = Ctx(view_of(doc.data, doc.meta)).nets()
    assert net.ends == (("J1", "1"), ("J1", "2"), ("J2", "1"))
    assert sorted(net.wires) == ["W1:1", "W2:1", "W3:1"]
    # without the mark, the same connector joins nothing: three nets
    doc.meta.connectors.pop("S1")
    assert len(Ctx(view_of(doc.data, doc.meta)).nets()) == 3


def test_the_rules_follow_a_net_through_a_joint(tmp_path: Path) -> None:
    doc = joined()
    doc.meta.pins["J1"] = {"1": PinMeta(level="28V")}
    doc.meta.pins["J2"] = {"1": PinMeta(level="3V3")}
    doc.add_connector("J3", "1")
    doc.add_wire(("J3", "1"), ("S1", "IN1"))  # two wires on one input: by design
    path = tmp_path / "joint.yml"
    doc.save(path)
    config = tmp_path / "config"
    config.mkdir()
    (config / "segregation.json").write_text(json.dumps(LEVELS), encoding="utf-8")
    report = run_drc(load_harness(path, config_dir=config))
    conflicts = [f for f in report.findings if f.rule_id == "level-conflict"]
    assert conflicts and all(f.severity == "error" for f in conflicts)
    assert not [f for f in report.findings if f.rule_id.startswith("pin-shared")]
    assert not [f for f in report.findings if f.target == "S1"]  # not a connector to fill in


def test_the_plan_heads_the_joint_as_a_splice(tmp_path: Path) -> None:
    doc = joined()
    path = tmp_path / "joint.yml"
    doc.save(path)
    view = load_harness(path)
    s1 = view.connector("S1")
    assert s1 is not None
    heading = connector_heading(view, s1)
    assert "S1 · splice" in heading and "termination: solder" in heading
    heads = [str(r[0]) for r in sheets_of(plan_bytes(view))["Production"] if r]
    assert any(h.startswith("S1 · splice") for h in heads)
    out = write_plan(view, tmp_path / "joint.ods")
    assert verify_plan(out, view) == []


def test_the_termination_of_a_joint_is_on_each_pin() -> None:
    doc = joined()
    doc.set_splice_termination("S1", "crimp")
    assert {r.termination for r in doc.meta.pins["S1"].values()} == {"crimp"}
    doc.set_splice_termination("S1", None)
    assert "S1" not in doc.meta.pins
    with pytest.raises(DocError, match="not a splice"):
        doc.set_splice_termination("J1", "solder")


def test_upstream_wireviz_reads_and_draws_the_joint(tmp_path: Path) -> None:
    doc = joined()
    path = tmp_path / "joint.yml"
    doc.save(path)
    assert "joint" not in path.read_text(encoding="utf-8").replace("Solder joint", "")
    side = yaml.safe_load((tmp_path / "joint.meta.yaml").read_text(encoding="utf-8"))
    assert side["connectors"] == {"S1": {"joint": True}}
    harness = upstream(path)
    assert [str(p) for p in harness.connectors["S1"].pins] == ["IN1", "IN2", "OUT"]  # type: ignore[attr-defined]
    again = HarnessDoc.load(path)
    assert again.is_joint("S1") and again.to_yaml() == doc.to_yaml()


@needs_dot
def test_upstream_wireviz_renders_the_joint(tmp_path: Path) -> None:
    doc = joined()
    path = tmp_path / "joint.yml"
    doc.save(path)
    with redirect_stdout(io.StringIO()):
        wireviz.parse(path, output_formats=("svg",), output_dir=tmp_path)
    svg = (tmp_path / "joint.svg").read_text(encoding="utf-8")
    assert all(name in svg for name in ("IN1", "IN2", "OUT", "Solder joint"))


def test_a_joint_edit_is_undo_friendly() -> None:
    doc = joined()
    before = doc.copy()
    doc.add_solder_joint(4)
    assert before.to_yaml() != doc.to_yaml()
    assert before.to_yaml() == joined().to_yaml() and before.to_meta() == joined().to_meta()


def test_the_bench_lead_with_a_joint(tmp_path: Path) -> None:
    shutil.copy(FIX / "bench.yml", tmp_path / "bench.yml")
    doc = HarnessDoc.load(tmp_path / "bench.yml")
    sid = doc.add_solder_joint()
    assert sid == "S2"  # S1 is a splice of the bench lead
    doc.save(tmp_path / "bench.yml")
    assert HarnessDoc.load(tmp_path / "bench.yml").is_joint("S2")


# ---- an existing connector as a joint (set_joint) --------------------------------------------
LAP = """
connectors:
  J1: {pins: [1, 2]}
  J2: {pins: [1]}
  LS1: {type: lap-splice EXAMPLE, pincount: 1}
  LT1: {type: lap-splice-tht EXAMPLE, pincount: 2}
connections:
  - [{J1: [1]}, {W1: [1]}, {LS1: [1]}]
  - [{J1: [2]}, {W2: [1]}, {LS1: [1]}]
  - [{LS1: [1]}, {W3: [1]}, {LT1: [1]}]
  - [{LT1: [2]}, {W4: [1]}, {J2: [1]}]
cables:
  W1: {wirecount: 1}
  W2: {wirecount: 1}
  W3: {wirecount: 1}
  W4: {wirecount: 1}
"""


def test_a_drawn_lap_splice_becomes_one_node() -> None:
    doc = HarnessDoc.from_yaml(LAP)
    yml = doc.to_yaml()
    assert len(Ctx(view_of(doc.data, doc.meta)).nets()) == 2  # LT1 pins 1 and 2 are apart
    doc.set_joint("LS1", "crimp")
    doc.set_joint("LT1", "solder")
    assert doc.to_yaml() == yml  # only the sidecar changes
    assert doc.is_joint("LT1") and doc.meta.pin("LT1", "2").termination == "solder"
    view = view_of(doc.data, doc.meta)
    [net] = Ctx(view).nets()
    assert net.ends == (("J1", "1"), ("J1", "2"), ("J2", "1"))
    lt1 = view.connector("LT1")
    assert lt1 is not None and lt1.is_splice and lt1.is_joint
    doc.check()
    doc.set_joint("LT1", None)
    assert not doc.is_joint("LT1") and doc.meta.pin("LT1", "1").termination == "solder"
    assert len(Ctx(view_of(doc.data, doc.meta)).nets()) == 2


def test_set_joint_refuses_a_splice_and_a_bad_kind() -> None:
    doc = joined()
    doc.add_splice("S9")
    before = doc.to_yaml(), doc.to_meta()
    with pytest.raises(DocError, match="a splice already"):
        doc.set_joint("S9", "solder")
    with pytest.raises(DocError, match="termination: give a name"):
        doc.set_joint("J1", " glue")  # any name of the project is a kind, but not a bad name
    with pytest.raises(DocError, match="no connector X9"):
        doc.set_joint("X9", "solder")
    assert (doc.to_yaml(), doc.to_meta()) == before
