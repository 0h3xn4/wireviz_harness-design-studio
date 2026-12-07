"""Phase 6 end-to-end checks: `hds export` on a real WireViz `.yml` with its `.meta.yaml`, and a
save / reload round trip through the YAML writer. Example data only (EXAMPLE)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
import yaml

from hds.adapter import load_harness, parse_harness
from hds.cli import main
from hds.ods import verify_plan
from hds.yaml_writer import HarnessDoc, harness_connections

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def bench(tmp_path: Path) -> Path:
    for name in ("bench.yml", "bench.meta.yaml"):
        shutil.copy(FIXTURES / name, tmp_path / name)
    return tmp_path / "bench.yml"


@pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is not installed")
def test_export_writes_every_output(bench: Path, tmp_path: Path) -> None:
    out = tmp_path / "export"
    assert main(["export", str(bench), "-o", str(out)]) == 0
    for suffix in (".svg", ".png", ".html", ".bom.tsv", ".ods", ".drc.txt", ".drc.json"):
        path = out / f"bench{suffix}"
        assert path.is_file() and path.stat().st_size > 0, path
    view = load_harness(bench)
    assert verify_plan(out / "bench.ods", view) == []
    report = json.loads((out / "bench.drc.json").read_text(encoding="utf-8"))
    assert isinstance(report, dict)
    # The export reads the files; it never writes the harness.
    assert bench.read_bytes() == (FIXTURES / "bench.yml").read_bytes()


def test_save_and_reload_round_trip(bench: Path, tmp_path: Path) -> None:
    doc = HarnessDoc.load(bench)
    target = tmp_path / "copy.yml"
    yml, meta = doc.save(target)
    assert meta is not None and meta.name == "copy.meta.yaml"
    again = HarnessDoc.load(target)
    assert again.data == doc.data
    assert again.meta == doc.meta
    # The saved file is pure WireViz: only WireViz top keys, and WireViz reads it directly.
    raw = yaml.safe_load(yml.read_text(encoding="utf-8"))
    assert set(raw) <= {
        "metadata",
        "options",
        "tweak",
        "connectors",
        "cables",
        "connections",
        "additional_bom_items",
        "templates",
    }
    parse_harness(raw)
    assert sorted(map(str, harness_connections(again.data))) == sorted(
        map(str, harness_connections(doc.data))
    )
    # A second save gives the same bytes.
    first = (yml.read_bytes(), meta.read_bytes())
    again.save(target)
    assert (yml.read_bytes(), meta.read_bytes()) == first


def test_edit_save_reload_keeps_the_edit(bench: Path, tmp_path: Path) -> None:
    doc = HarnessDoc.load(bench)
    cable, wire = doc.add_wire(("J1", "1"), ("J2", "5"))
    doc.set_wire(cable, wire, signal="EXAMPLE_SIG", colour="BU", strip_a_mm=5)
    target = tmp_path / "edited.yml"
    doc.save(target)
    back = HarnessDoc.load(target)
    fields = back.wire_fields(cable, wire)
    assert fields["signal"] == "EXAMPLE_SIG" and fields["colour"] == "BU"
    assert back.meta.wire(cable, wire).strip_a_mm == 5
    assert len(back.wires()) == len(HarnessDoc.load(bench).wires()) + 1
