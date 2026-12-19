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
# the export (the full path of `dot` that WireViz starts, AUD-43) and the provenance (the
# version of `dot`, AUD-44).
GRAPHVIZ_USERS = {"preview_pane.py", "export.py", "provenance.py"}


def test_no_hds_module_holds_a_parallel_renderer_or_model() -> None:
    """Harness diagrams come from WireViz: no hds module writes Graphviz or BOM files itself, and
    none defines its own Connector, Cable or Wire class. The one SVG and PNG that hds draws
    itself is the system block diagram (`hds.block_outputs`, CLAUDE.md rule 1 exception): it
    holds no connector, cable or wire."""
    for path in HDS.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        classes = {n.name for n in ast.walk(tree) if isinstance(n, ast.ClassDef)}
        assert not classes & {"Connector", "Cable", "Harness", "Connection"}, path
        assert "graphviz" not in _imports(path) or path.name in GRAPHVIZ_USERS, path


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
