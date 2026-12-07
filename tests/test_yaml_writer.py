# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The YAML writer: edits make pure WireViz YAML that round-trips through `wireviz.parse()`."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from hds.adapter import load_harness, parse_harness
from hds.pins import PinSpecError, parse_pins
from hds.yaml_writer import DocError, HarnessDoc, normalise

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = sorted((ROOT / "examples").glob("*.yml")) + sorted((ROOT / "tutorial").glob("*.yml"))


@pytest.mark.parametrize(
    "text, ids, signals",
    [
        ("12", [str(n) for n in range(1, 13)], {}),
        ("A1-A8", [f"A{n}" for n in range(1, 9)], {}),
        ("1-3", ["1", "2", "3"], {}),
        ("1, 2, 3, GND", ["1", "2", "3", "GND"], {}),
        ("+5V, GND", ["1", "GND"], {"1": "+5V"}),
    ],
)
def test_pins_as_typed(text: str, ids: list[str], signals: dict[str, str]) -> None:
    rows, _notes = parse_pins(text)
    assert [r.id for r in rows] == ids
    assert {r.id: r.signal for r in rows if r.signal} == signals


@pytest.mark.parametrize("text", ["", "A8-A1", "1, 1", "0"])
def test_bad_pins_say_why(text: str) -> None:
    with pytest.raises(PinSpecError):
        parse_pins(text)


def bench() -> HarnessDoc:
    d = HarnessDoc()
    d.add_connector("J1", "12", type="Micro-D")
    d.add_connector("J2", "A1-A8")
    d.add_connector("J3", "1, 2, 3, GND")
    s = d.add_splice()
    d.add_wire(("J1", "1"), ("J2", "A1"), signal="+28V", colour="RD", gauge="0.5", length=1.5)
    d.add_wire(("J1", "1"), ("J3", "1"), colour="RD")  # fan-out from J1.1
    d.add_wire(("J1", "2"), (s, "1"), colour="BK")
    d.add_wire(("J3", "GND"), (s, "1"), colour="BK")
    d.add_wire(("J1", "3"), ("J2", "A3"), cable="C1", colour="WH")
    d.add_wire(("J1", "4"), ("J2", "A4"), cable="C1", colour="GN")
    return d


def test_edits_make_pure_wireviz_yaml_that_parses(tmp_path: Path) -> None:
    d = bench()
    d.check()
    yml, meta = d.save(tmp_path / "h.yml")
    assert meta is None  # no extra data: no sidecar
    data = yaml.safe_load(yml.read_text())
    assert set(data) <= {"connectors", "cables", "connections"}
    h = parse_harness(yml)
    assert set(h.connectors) == {"J1", "J2", "J3", "S1"}
    assert h.connectors["S1"].style == "simple"
    assert h.cables["C1"].wirecount == 2 and [str(c) for c in h.cables["C1"].colors] == ["WH", "GN"]
    assert h.cables["W1"].gauge_unit == "mm²" and h.cables["W1"].length == 1.5
    assert h.connectors["J3"].pins == [1, 2, 3, "GND"]
    ends = sorted(
        (c.from_name, str(c.from_pin)) for cab in h.cables.values() for c in cab.connections
    )
    assert ends.count(("J1", "1")) == 2  # fan-out


def test_extra_fields_go_to_the_sidecar_only(tmp_path: Path) -> None:
    d = bench()
    d.set_wire("W1", 1, part_id="WIRE-EX-01", strip_a_mm=5, twisted_group="TP1")
    d.meta.layout["J1"] = __import__("hds.meta", fromlist=["Point"]).Point(10, 20)
    yml, meta = d.save(tmp_path / "h.yml")
    assert meta is not None and "part_id" not in yml.read_text()
    v = load_harness(yml)
    w = next(x for x in v.wires() if x.id == "W1:1")
    assert w.meta.part_id == "WIRE-EX-01" and w.meta.strip_a_mm == 5
    d.set_wire("W1", 1, part_id=None, strip_a_mm=None, twisted_group=None)
    d.meta.layout.clear()
    _yml, meta2 = d.save(tmp_path / "h.yml")
    assert meta2 is None and not (tmp_path / "h.meta.yaml").exists()


def test_output_is_deterministic(tmp_path: Path) -> None:
    a, b = bench(), bench()
    assert a.to_yaml() == b.to_yaml()
    a.save(tmp_path / "a.yml")
    again = HarnessDoc.load(tmp_path / "a.yml")
    assert again.to_yaml() == a.to_yaml()  # load and save change nothing


def test_bad_edits_say_why() -> None:
    d = bench()
    with pytest.raises(DocError, match="taken"):
        d.add_connector("J1", "2")
    with pytest.raises(DocError, match="no pin 99"):
        d.add_wire(("J1", "99"), ("J2", "A1"))
    with pytest.raises(DocError, match="same pin"):
        d.add_wire(("J1", "5"), ("J1", "5"))
    with pytest.raises(DocError, match="colour code"):
        d.set_wire("W1", 1, colour="purple-ish")
    with pytest.raises(DocError, match="gauge"):
        d.set_wire("W1", 1, gauge="thick")


def test_remove_and_rename() -> None:
    d = bench()
    d.rename_pin("J1", "1", "PWR")
    assert {w.from_pin for w in d.wires() if w.from_connector == "J1"} >= {"PWR"}
    d.remove_wire("W1", 1)
    assert "W1" not in d.cables
    d.remove_connector("J3")
    assert all("J3" not in (w.from_connector, w.to_connector) for w in d.wires())
    d.check()


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.name)
def test_every_wireviz_example_round_trips(path: Path, tmp_path: Path) -> None:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    n = normalise(raw, path.parent)
    h1, h2 = parse_harness(raw, path.parent), parse_harness(n, path.parent)
    assert len(h1.connectors) == len(h2.connectors) and len(h1.mates) == len(h2.mates)
    assert sorted(len(c.connections) for c in h1.cables.values()) == sorted(
        len(c.connections) for c in h2.cables.values()
    )
    assert normalise(n, path.parent) == n  # the normal form is stable


def test_rename_connector_moves_connections_meta_and_waivers() -> None:
    doc = HarnessDoc.load(Path(__file__).parent / "fixtures" / "bench.yml")
    before = {(w.from_connector, w.from_pin, w.to_connector, w.to_pin) for w in doc.wires()}
    had_meta = "J1" in doc.meta.connectors
    doc.rename_connector("J1", "J7")
    assert "J1" not in doc.connectors and "J7" in doc.connectors
    after = {(w.from_connector, w.from_pin, w.to_connector, w.to_pin) for w in doc.wires()}
    assert after == {tuple("J7" if v == "J1" else v for v in t) for t in before}
    assert ("J7" in doc.meta.connectors) == had_meta and "J1" not in doc.meta.connectors
    assert all(not w.target.startswith("J1:") and w.target != "J1" for w in doc.meta.waivers)
    doc.check()  # WireViz still accepts the document


def test_rename_connector_refuses_a_name_in_use() -> None:
    doc = HarnessDoc.load(Path(__file__).parent / "fixtures" / "bench.yml")
    with pytest.raises(DocError):
        doc.rename_connector("J1", "J2")
    with pytest.raises(DocError):
        doc.rename_connector("J9", "J10")
