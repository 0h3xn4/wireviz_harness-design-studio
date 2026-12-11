# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Group single wires into one cable (or a WireViz bundle) and ungroup a cable again:
`HarnessDoc.group_wires` and `HarnessDoc.ungroup_cable`. Each wire keeps its ends, colour,
signal, gauge, length and sidecar record; an error leaves the document as it was. Each `.yml`
written here parses and renders with upstream WireViz (rule 3).

All values are EXAMPLE values for the tests, not a real design."""

from __future__ import annotations

import io
import shutil
from contextlib import redirect_stdout
from pathlib import Path

import pytest

from hds.adapter import load_harness
from hds.drc import run_drc
from hds.yaml_writer import DocError, HarnessDoc
from wireviz import wireviz

FIX = Path(__file__).parent / "fixtures"
needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")


@pytest.fixture
def bench(tmp_path: Path) -> Path:
    for name in ("bench.yml", "bench.meta.yaml"):
        shutil.copy(FIX / name, tmp_path / name)
    return tmp_path / "bench.yml"


def ends(doc: HarnessDoc, cable: str, wire: int) -> tuple[object, ...]:
    w = doc.wire(cable, wire)
    return (w.from_connector, w.from_pin, w.to_connector, w.to_pin)


def state(doc: HarnessDoc) -> tuple[str, str | None]:
    return doc.to_yaml(), doc.to_meta()


def render(path: Path) -> str:
    with redirect_stdout(io.StringIO()):
        wireviz.parse(path, output_formats=("svg",), output_dir=path.parent)
    return path.with_suffix(".svg").read_text(encoding="utf-8")


def test_group_two_single_wires_into_one_cable(bench: Path) -> None:
    doc = HarnessDoc.load(bench)
    a, b = ends(doc, "W1", 1), ends(doc, "W2", 1)
    name = doc.group_wires([("W1", 1), ("W2", 1)])
    assert name == "W4"
    assert doc.cables["W4"] == {
        "wirecount": 2, "colors": ["RD", "BK"], "gauge": "0.5 mm2", "length": 1.2,
        "length_unit": "m",
    }  # fmt: skip
    assert "W1" not in doc.cables and "W2" not in doc.cables  # left empty: removed
    assert (ends(doc, "W4", 1), ends(doc, "W4", 2)) == (a, b)
    assert doc.meta.wire("W4", 1).to_dict() == {"part_id": "WIRE-EX-01", "label": "W1-1"}
    assert "W1" not in doc.meta.wires
    doc.save(bench)
    assert "W4" in render(bench) if shutil.which("dot") else True
    view = load_harness(bench)
    assert [w.id for w in view.wires() if w.cable == "W4"] == ["W4:1", "W4:2"]
    run_drc(view)  # the rules read the result


def test_group_into_a_bundle_with_a_name(bench: Path) -> None:
    doc = HarnessDoc.load(bench)
    doc.set_wire("W1", 1, signal="+28V")
    assert doc.group_wires([("W2", 1), ("W1", 1)], "B1", bundle=True) == "B1"
    assert doc.cables["B1"]["category"] == "bundle"
    assert doc.cables["B1"]["colors"] == ["BK", "RD"]  # the order given
    assert doc.cables["B1"]["wirelabels"] == ["", "+28V"]
    assert doc.meta.wire("B1", 2).part_id == "WIRE-EX-01"
    doc.save(bench)
    view = load_harness(bench)
    [cable] = [c for c in view.cables() if c.id == "B1"]
    assert cable.category == "bundle" and cable.wirecount == 2


@needs_dot
def test_upstream_wireviz_renders_a_group_and_a_bundle(bench: Path) -> None:
    doc = HarnessDoc.load(bench)
    doc.group_wires([("W1", 1), ("W2", 1)], bundle=True)
    doc.save(bench)
    svg = render(bench)
    assert "W4" in svg and "C1" in svg


def test_a_shielded_cable_moves_whole_with_its_shield(bench: Path) -> None:
    doc = HarnessDoc.load(bench)
    doc.set_shield_meta("C1", "shield_end_a", "pigtail")
    name = doc.group_wires([("C1", 1), ("C1", 2)])
    assert doc.cables[name]["shield"] is True and "C1" not in doc.cables
    assert doc.meta.wire(name, "s").shield_end_a == "pigtail"
    assert {doc.meta.wire(name, n).twisted_group for n in (1, 2)} == {"TP1"}
    assert [w.target for w in doc.meta.waivers] == [f"{name}:1"]  # the waiver follows the wire
    doc.check()


def test_a_shield_cannot_cover_wires_of_other_cables(bench: Path) -> None:
    doc = HarnessDoc.load(bench)
    before = state(doc)
    with pytest.raises(DocError, match="C1 has a shield"):
        doc.group_wires([("C1", 1), ("C1", 2), ("W1", 1)])
    with pytest.raises(DocError, match="a bundle has no shield"):
        doc.group_wires([("C1", 1), ("C1", 2)], bundle=True)
    assert state(doc) == before


def test_a_shielded_cable_that_keeps_wires_keeps_its_shield(tmp_path: Path) -> None:
    doc = HarnessDoc()
    doc.add_connector("J1", "3")
    doc.add_connector("J2", "3")
    for n in ("1", "2", "3"):
        doc.add_wire(("J1", n), ("J2", n), cable="C1")
    doc.set_shield("C1", True)
    name = doc.group_wires([("C1", 1), ("C1", 2)])
    assert doc.cables["C1"]["shield"] is True and "shield" not in doc.cables[name]
    assert [w.id for w in doc.wires() if w.cable == "C1"] == ["C1:3"]


@pytest.mark.parametrize(
    "wires, why",
    [
        ([("W1", 1), ("W3", 1)], "different lengths"),
        ([("W1", 1), ("C1", 1)], "different gauges"),
        ([("W1", 1)], "at least two wires"),
        ([("W1", 1), ("W1", 1)], "named twice"),
        ([("W1", 1), ("W9", 1)], "no wire W9:1"),
    ],
)
def test_bad_groups_say_why_and_change_nothing(
    bench: Path, wires: list[tuple[str, int]], why: str
) -> None:
    doc = HarnessDoc.load(bench)
    before = state(doc)
    with pytest.raises(DocError, match=why):
        doc.group_wires(wires)
    assert state(doc) == before


def test_a_taken_cable_name_is_refused(bench: Path) -> None:
    doc = HarnessDoc.load(bench)
    before = state(doc)
    with pytest.raises(DocError, match="taken"):
        doc.group_wires([("W1", 1), ("W2", 1)], "J1")
    assert state(doc) == before


def test_wires_without_a_colour_come_last() -> None:
    doc = HarnessDoc()
    doc.add_connector("J1", "2")
    doc.add_connector("J2", "2")
    doc.add_wire(("J1", "1"), ("J2", "1"))
    doc.add_wire(("J1", "2"), ("J2", "2"), colour="GN")
    name = doc.group_wires([("W1", 1), ("W2", 1)])
    assert doc.cables[name]["colors"] == ["GN"]
    assert ends(doc, name, 1) == ("J1", "2", "J2", "2")
    doc.set_wire(name, 2, colour="WH")  # the colours stay a list without gaps
    doc.check()


def test_ungroup_a_cable_into_single_wires(bench: Path) -> None:
    doc = HarnessDoc.load(bench)
    with pytest.raises(DocError, match="C1 has a shield"):
        doc.ungroup_cable("C1")
    doc.set_shield("C1", False)
    a, b = ends(doc, "C1", 1), ends(doc, "C1", 2)
    assert doc.ungroup_cable("C1") == [("W4", 1), ("W5", 1)]
    assert "C1" not in doc.cables and "C1" not in doc.meta.wires
    assert doc.cables["W4"] == {
        "wirecount": 1, "colors": ["WH"], "gauge": "0.25 mm2", "length": 1.2, "length_unit": "m",
    }  # fmt: skip
    assert doc.cables["W5"]["colors"] == ["GN"]
    assert (ends(doc, "W4", 1), ends(doc, "W5", 1)) == (a, b)
    assert {doc.meta.wire(c, 1).twisted_group for c in ("W4", "W5")} == {"TP1"}
    assert [w.target for w in doc.meta.waivers] == ["W4:1"]
    doc.save(bench)
    view = load_harness(bench)
    assert {w.id for w in view.wires()} >= {"W4:1", "W5:1"}
    if shutil.which("dot"):
        assert "W5" in render(bench)


def test_ungroup_takes_the_colours_of_a_colour_code() -> None:
    doc = HarnessDoc.from_yaml(
        """
connectors:
  J1: {pins: [1, 2]}
  J2: {pins: [1, 2]}
cables:
  C1: {wirecount: 2, color_code: DIN, wirelabels: [A, B]}
connections:
  - [{J1: [1]}, {C1: [1]}, {J2: [1]}]
  - [{J1: [2]}, {C1: [2]}, {J2: [2]}]
"""
    )
    [(w1, _), (w2, _)] = doc.ungroup_cable("C1")
    assert doc.cables[w1] == {"wirecount": 1, "colors": ["WH"], "wirelabels": ["A"]}
    assert doc.cables[w2] == {"wirecount": 1, "colors": ["BN"], "wirelabels": ["B"]}


def test_bad_ungroups_change_nothing(bench: Path) -> None:
    doc = HarnessDoc.load(bench)
    before = state(doc)
    with pytest.raises(DocError, match="no cable X9"):
        doc.ungroup_cable("X9")
    doc2 = HarnessDoc()
    doc2.add_connector("J1", "1")
    doc2.cables["C9"] = {"wirecount": 2}
    with pytest.raises(DocError, match="no wire to ungroup"):
        doc2.ungroup_cable("C9")
    assert state(doc) == before


def test_group_then_ungroup_keeps_every_wire(bench: Path) -> None:
    doc = HarnessDoc.load(bench)
    before = {ends(doc, w.cable, w.wire) for w in doc.wires()}
    name = doc.group_wires([("W1", 1), ("W2", 1)])
    doc.ungroup_cable(name)
    assert {ends(doc, w.cable, w.wire) for w in doc.wires()} == before
    doc.check()


def test_group_is_undo_friendly(bench: Path) -> None:
    doc = HarnessDoc.load(bench)
    copy = doc.copy()
    before = state(copy)
    doc.group_wires([("W1", 1), ("W2", 1)])
    assert state(copy) == before != state(doc)
