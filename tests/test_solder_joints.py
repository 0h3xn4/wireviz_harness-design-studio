# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Solder joints and crimp splices: `HarnessDoc.split_wire` cuts a wire at a new splice, and the
sidecar `termination` of the pin of a splice says whether it is a crimp splice or a solder joint.
The plan shows the termination in the heading of the splice. Each `.yml` written here parses
with upstream `wireviz.parse()` (rule 3).

All values are EXAMPLE values for the tests, not a real design."""

from __future__ import annotations

import io
import shutil
from contextlib import redirect_stdout
from pathlib import Path

import pytest
import yaml
from test_ods_plan import sheets_of

from hds.adapter import load_harness
from hds.drc import run_drc
from hds.ods import verify_plan, write_plan
from hds.ods.plan import plan_bytes
from hds.yaml_writer import DocError, HarnessDoc
from wireviz import wireviz

FIX = Path(__file__).parent / "fixtures"
SIDECAR = {
    "wires": {
        "W1": {"1": {"part_id": "WIRE-EX-01", "label": "W1-1", "strip_a_mm": 4, "strip_b_mm": 5,
                     "emc_class": "EXAMPLE-A", "note": "EXAMPLE"}},
    },
}  # fmt: skip


@pytest.fixture
def bench(tmp_path: Path) -> Path:
    shutil.copy(FIX / "bench.yml", tmp_path / "bench.yml")
    (tmp_path / "bench.meta.yaml").write_text(yaml.safe_dump(SIDECAR), encoding="utf-8")
    return tmp_path / "bench.yml"


def upstream(path: Path) -> object:
    with redirect_stdout(io.StringIO()):
        return wireviz.parse(path, return_types="harness")


def test_split_wire_cuts_a_wire_at_a_new_splice(bench: Path) -> None:
    doc = HarnessDoc.load(bench)
    wires_before = len(doc.wires())
    sid, (cable, wire) = doc.split_wire("W1", 1, termination="solder")
    assert sid == "S2" and (cable, wire) == ("W4", 1)
    assert doc.connectors[sid] == {"style": "simple", "type": "Splice"}
    first, second = doc.wire("W1", 1), doc.wire(cable, wire)
    assert (first.from_connector, first.from_pin, first.to_connector, first.to_pin) == (
        "J1", "1", "S2", "1",
    )  # fmt: skip
    assert (second.from_connector, second.from_pin, second.to_connector, second.to_pin) == (
        "S2", "1", "J2", "1",
    )  # fmt: skip
    assert len(doc.wires()) == wires_before + 1
    # WireViz data: the first part keeps its cable; the second part gets colour and gauge
    assert doc.cables["W1"] == {
        "wirecount": 1, "colors": ["RD"], "gauge": "0.5 mm2", "length": 1.2, "length_unit": "m",
    }  # fmt: skip
    assert doc.cables["W4"] == {"wirecount": 1, "colors": ["RD"], "gauge": "0.5 mm2"}  # no length
    # the sidecar: part and EMC class on both parts, the strip at end B moves, the rest stays
    assert doc.meta.wire("W1", 1).to_dict() == {
        "part_id": "WIRE-EX-01", "strip_a_mm": 4, "label": "W1-1", "note": "EXAMPLE",
        "emc_class": "EXAMPLE-A",
    }  # fmt: skip
    assert doc.meta.wire("W4", 1).to_dict() == {
        "part_id": "WIRE-EX-01", "strip_b_mm": 5, "emc_class": "EXAMPLE-A",
    }  # fmt: skip
    assert doc.meta.pin(sid, "1").termination == "solder"
    doc.save(bench)
    assert set(upstream(bench).connectors) >= {"J1", "J2", "S2"}  # type: ignore[attr-defined]
    view = load_harness(bench)
    assert [w.id for w in view.wires() if "S2" in (w.from_connector, w.to_connector)] == [
        "W1:1", "W4:1",
    ]  # fmt: skip
    report = run_drc(view)
    assert not [f for f in report.findings if f.rule_id.startswith("pin-shared")]


def test_split_wire_in_a_cable_of_several_wires_keeps_the_signal(bench: Path) -> None:
    doc = HarnessDoc.load(bench)
    doc.set_wire("C1", 2, signal="CAN_L")
    sid, (cable, _wire) = doc.split_wire("C1", 2, "SJ1")
    assert sid == "SJ1" and doc.cables["C1"]["wirecount"] == 2  # the cable keeps its wires
    assert doc.cables[cable] == {
        "wirecount": 1, "colors": ["GN"], "wirelabels": ["CAN_L"], "gauge": "0.25 mm2",
    }  # fmt: skip
    assert doc.meta.pin("SJ1", "1").termination is None  # not given: to fill in on the plan
    doc.check()


def test_split_wire_with_an_open_end(bench: Path) -> None:
    doc = HarnessDoc.load(bench)
    cable, wire = doc.add_wire(("J1", "1"), None)
    sid, second = doc.split_wire(cable, wire)
    w = doc.wire(*second)
    assert (w.from_connector, w.to_connector) == (sid, None)
    assert doc.wire(cable, wire).to_connector == sid
    doc.save(bench)
    upstream(bench)


def test_split_wire_is_all_or_nothing(bench: Path) -> None:
    doc = HarnessDoc.load(bench)
    before = doc.to_yaml(), doc.to_meta()
    for args, kwargs, message in (
        (("W1", 1, "J2"), {}, "The name J2 is taken"),
        (("W1", 1, "S 9"), {}, "cannot be a name"),
        (("W1", 1), {"termination": "glue, hot"}, r"pins.S2.1.termination: give a name"),
        (("W1", 7), {}, "There is no wire W1:7"),
        (("W9", 1), {}, "There is no wire W9:1"),
    ):
        with pytest.raises(DocError, match=message):
            doc.split_wire(*args, **kwargs)  # type: ignore[arg-type]
        assert (doc.to_yaml(), doc.to_meta()) == before


def test_a_splice_is_a_crimp_splice_or_a_solder_joint(bench: Path, tmp_path: Path) -> None:
    doc = HarnessDoc.load(bench)
    assert doc.add_splice(termination="crimp") == "S2"
    assert doc.meta.pin("S2", "1").termination == "crimp"
    doc.set_splice_termination("S1", "solder")
    doc.set_splice_termination("S2", None)
    assert "S2" not in doc.meta.pins and doc.meta.pin("S1", "1").termination == "solder"
    with pytest.raises(DocError, match="J1 is not a splice"):
        doc.set_splice_termination("J1", "solder")
    with pytest.raises(DocError, match="termination: give a name"):
        doc.set_splice_termination("S1", "weld\nline")
    doc.set_splice_termination("S1", "weld")  # a termination of the project
    assert doc.meta.pin("S1", "1").termination == "weld"
    doc.set_splice_termination("S1", "solder")
    doc.save(bench)
    view = load_harness(bench)
    heads = [str(r[0]) for r in sheets_of(plan_bytes(view))["Production"] if r]
    assert "S1 · splice · type: Splice · part: to fill in · termination: solder" in heads
    out = write_plan(view, tmp_path / "bench.ods")
    assert verify_plan(out, view) == []
    doc.set_splice_termination("S1", "crimp")
    doc.save(bench)
    problems = verify_plan(out, load_harness(bench))
    assert any("termination: crimp" in p for p in problems), problems
