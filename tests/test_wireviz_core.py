# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Guardrails: `hds` runs on `src/wireviz`, does not change it, and writes pure WireViz YAML."""

from __future__ import annotations

import ast
import hashlib
from pathlib import Path

import pytest
import yaml

from hds.adapter import parse_harness

ROOT = Path(__file__).resolve().parents[1]
WIREVIZ = ROOT / "src" / "wireviz"
HDS = ROOT / "src" / "hds"
FIXTURES = sorted((ROOT / "tests" / "fixtures").glob("*.yml"))
EXAMPLES = sorted((ROOT / "examples").glob("*.yml")) + sorted((ROOT / "tutorial").glob("*.yml"))


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            out.add(node.module)
    return out


def test_the_adapter_imports_wireviz_directly() -> None:
    mods = _imports(HDS / "adapter.py")
    assert any(m == "wireviz" or m.startswith("wireviz.") for m in mods)
    source = (HDS / "adapter.py").read_text(encoding="utf-8")
    assert "wireviz.parse(" in source


# The modules that may import the graphviz package; none of them draws a diagram: the preview,
# the export (the full path of `dot` that WireViz starts, AUD-43), the provenance (the
# version of `dot`, AUD-44) and the time limit on each `dot` call of WireViz (R200).
GRAPHVIZ_USERS = {"preview_pane.py", "export.py", "provenance.py", "dot_limit.py"}


# The modules that draw a picture themselves (Pillow): the two exceptions of CLAUDE.md rule 1.
# The system block diagram (`hds.block_outputs`, SVG, PNG and PDF; it reads no harness) and the
# connection overview of a harness (`hds.overview_pdf`, PDF only, roadmap R102: grouped lines,
# joints, labels and pin faces, never a single wire, the BOM or the WireViz drawing). The
# Workbench draws both with Qt.
DRAWING_MODULES = {"block_outputs", "overview_pdf.py"}
# The model of the second exception: the nodes and grouped lines of a harness, read from the view
OVERVIEW_MODEL = "overview.py"


# The painters of `hds.block_outputs`: only the exceptions use them. Its PDF writer
# (`pdf_document`) also serves the PDF for print (`hds.harness_pdf`, R91), which paints nothing.
PAINTERS = {"raster", "drawing_page", "image_sheet", "Drawing"}
# The modules that open a picture with Pillow without drawing one: the PDF for print (R91) puts
# WireViz's own PNG and the company logo on its sheet; its sheet module (`hds.print_sheet`, R104
# TPL-17) reads the size of that PNG and the logo of the title frame.
PICTURE_READERS = {"harness_pdf.py", "print_sheet.py"}


def _painters(tree: ast.AST) -> set[str]:
    return {
        a.name
        for n in ast.walk(tree)
        if isinstance(n, ast.ImportFrom) and (n.module or "").startswith("hds.block_outputs")
        for a in n.names
        if a.name in PAINTERS
    }


def test_no_hds_module_holds_a_parallel_renderer_or_model() -> None:
    """Harness diagrams come from WireViz: no hds module writes Graphviz or BOM files itself, and
    none defines its own Connector, Cable or Wire class. The pictures that hds draws itself are
    the two exceptions of CLAUDE.md rule 1: the system block diagram (`hds.block_outputs`), which
    holds no connector, cable or wire, and the connection overview of a harness
    (`hds.overview`, `hds.overview_pdf`), which reads the harness view and draws grouped lines,
    never a single wire, the BOM or the WireViz drawing."""
    for path in HDS.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        classes = {n.name for n in ast.walk(tree) if isinstance(n, ast.ClassDef)}
        assert not classes & {"Connector", "Cable", "Harness", "Connection"}, path
        assert "graphviz" not in _imports(path) or path.name in GRAPHVIZ_USERS, path
        if "gui" in path.parts or path.parent.name in DRAWING_MODULES:
            continue
        if path.name not in PICTURE_READERS:
            assert not any(m == "PIL" or m.startswith("PIL.") for m in _imports(path)), path
        if path.name not in DRAWING_MODULES:
            assert not _painters(tree), f"{path} paints a picture: {sorted(_painters(tree))}"


def test_the_connection_overview_reads_the_harness_only_through_the_adapter() -> None:
    """The second exception of rule 1 reads the view of `hds.adapter`; it imports no WireViz,
    no writer of a harness and draws through the PDF writer of the block diagram."""
    for name in (OVERVIEW_MODEL, "overview_pdf.py"):
        mods = _imports(HDS / name)
        assert not any(m == "wireviz" or m.startswith("wireviz.") for m in mods), name
        assert not any(m.startswith("hds.yaml_writer") for m in mods), name
    assert "hds.block_outputs" in _imports(HDS / "overview_pdf.py")


def test_the_harness_pdf_draws_nothing_of_the_harness() -> None:
    """The PDF for print (`export --pdf`, R91, CLAUDE.md rule 1) puts WireViz's own PNG and BOM
    rows on a sheet: its module imports neither WireViz nor Graphviz and has no drawing of its
    own of connectors, cables or wires. Only `hds.export` hands it what `wireviz.parse()` made."""
    path = HDS / "harness_pdf.py"
    mods = _imports(path)
    assert not {m for m in mods if m.split(".")[0] in ("wireviz", "graphviz")}, mods
    calls = {
        n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
        for n in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(n, ast.Call)
    }
    assert not calls & {"parse", "Graph", "Digraph", "pipe", "render"}, calls
    export = (HDS / "export.py").read_text(encoding="utf-8")
    assert '("png", "harness")' in export  # the picture and the rows of the same parse() call
    assert "bom_list(harness.bom())" in export and "tuplelist2tsv" in export


def test_src_wireviz_is_unchanged() -> None:
    want = {}
    for line in (ROOT / "tests" / "wireviz_upstream.sha256").read_text().splitlines():
        digest, name = line.split(maxsplit=1)
        want[name.removeprefix("./")] = digest
    have = {
        str(p.relative_to(WIREVIZ)).replace("\\", "/"): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in WIREVIZ.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts
    }
    assert have == want, "src/wireviz is upstream code: do not change it"


@pytest.mark.parametrize("path", FIXTURES + EXAMPLES, ids=lambda p: p.name)
def test_every_fixture_and_example_parses_with_wireviz(path: Path) -> None:
    parse_harness(path)


@pytest.mark.parametrize("path", FIXTURES, ids=lambda p: p.name)
def test_fixtures_hold_only_wireviz_keys(path: Path) -> None:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    allowed = {
        "metadata",
        "options",
        "tweak",
        "connectors",
        "cables",
        "connections",
        "additional_bom_items",
    }
    assert set(data) <= allowed
