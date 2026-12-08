# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The metrics tool (tools/metrics.py): its counts are right on a small tree and match the code,
and the same code gives the same bytes."""

from __future__ import annotations

import ast
import importlib
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest

from hds import cli
from hds.drc import ANALYSES, RULES

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"


def _metrics() -> ModuleType:
    if str(TOOLS) not in sys.path:
        sys.path.insert(0, str(TOOLS))
    return importlib.import_module("metrics")


def test_complexity_and_lines_of_a_small_tree(tmp_path: Path) -> None:
    m = _metrics()
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "a.py").write_text(
        "# a comment\n"
        "\n"
        "def f(x):\n"
        "    if x and x > 1:\n"
        "        return [y for y in x if y]\n"
        "    def inner():\n"
        "        while True:\n"
        "            pass\n"
        "    return (\n"
        "        1\n"
        "    )\n",
        encoding="utf-8",
    )
    got = m.part_metrics(tmp_path / "pkg", tmp_path)
    # f: 1 + if + and + comprehension with one if (2) = 5; inner: 1 + while = 2
    assert got == {
        "files": 1,
        "lines": 11,
        "code_lines": 9,
        "functions": 2,
        "complexity_max": 5,
        "complexity_mean": 3.5,
        "functions_above_10": [],
    }
    tree = ast.parse("def g(v):\n    match v:\n        case 1: pass\n        case _: pass\n")
    assert m.complexity(tree.body[0]) == 3


def test_the_counts_match_the_code() -> None:
    data = _metrics().collect()
    product = data["product"]
    assert product["rules"] == len(RULES)
    assert product["checks_never_done"] == len(ANALYSES)
    parser = cli.build_parser()
    sub = next(a for a in parser._actions if a.__class__.__name__ == "_SubParsersAction")
    assert product["commands"] == len(sub.choices) == 8  # type: ignore[attr-defined]
    assert product["traced_requirements"] > 20
    assert data["src/hds"]["files"] == len(list((ROOT / "src" / "hds").rglob("*.py")))
    assert data["tests"]["test_functions"] > 400
    assert data["src/hds"]["code_lines"] < data["src/hds"]["lines"]
    for part in ("src/hds", "tests", "tools"):
        assert data[part]["functions"] > 0 and data[part]["complexity_max"] >= 1


def test_the_metrics_are_deterministic(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    m = _metrics()
    assert m.main(["-o", str(tmp_path / "a.json")]) == 0
    assert m.main(["-o", str(tmp_path / "b.json")]) == 0
    a = (tmp_path / "a.json").read_bytes()
    assert a == (tmp_path / "b.json").read_bytes()
    assert m.main([]) == 0
    assert capsys.readouterr().out.encode("utf-8") == a
    assert list(json.loads(a)) == sorted(json.loads(a))


def test_coverage_from_a_coverage_report(tmp_path: Path) -> None:
    report = tmp_path / "coverage.json"
    report.write_text(json.dumps({"totals": {"percent_covered": 87.456}}), encoding="utf-8")
    out = tmp_path / "m.json"
    assert _metrics().main(["--coverage", str(report), "-o", str(out)]) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["coverage"] == {
        "line_coverage_percent": 87.46
    }
