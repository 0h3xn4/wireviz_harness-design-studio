# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The requirement trace of hds (docs/traceability.csv) names code and tests that exist, covers each
rule of CLAUDE.md and links only rows of the 5.3.0 map; the component page (docs/COMPONENTS.md,
made by tools/components.py) is current and has the inputs and outputs of each module."""

from __future__ import annotations

import ast
import csv
import importlib
import re
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
TRACE = ROOT / "docs" / "traceability.csv"
MAP = ROOT / "docs" / "requirements_5.3_map.csv"
TOOLS = ROOT / "tools"
COLUMNS = ["id", "requirement", "source", "code", "tests", "req_5_3"]


def _components() -> ModuleType:
    if str(TOOLS) not in sys.path:
        sys.path.insert(0, str(TOOLS))
    return importlib.import_module("components")


def _rows() -> list[dict[str, str]]:
    with TRACE.open(encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        assert reader.fieldnames == COLUMNS
        return list(reader)


def _split(cell: str) -> list[str]:
    return [x.strip() for x in cell.split(";") if x.strip()]


def _functions(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}


def test_each_requirement_once_with_its_parts() -> None:
    rows = _rows()
    ids = [r["id"] for r in rows]
    assert len(ids) == len(set(ids))
    for r in rows:
        # R-A11Y-04 too; three digits once a block passed 99 (R-A11Y-100)
        assert re.fullmatch(r"R-[A-Z][A-Z0-9]*-\d{2,3}", r["id"]), r["id"]
        for col in ("requirement", "source", "code", "tests"):
            assert r[col].strip(), f"{r['id']}: no {col}"


def test_the_code_and_the_tests_exist() -> None:
    missing = []
    for r in _rows():
        for code in _split(r["code"]):
            if not (ROOT / code).exists():
                missing.append(f"{r['id']}: {code}")
        for test in _split(r["tests"]):
            file, sep, func = test.partition("::")
            path = ROOT / file
            if not (sep and file.startswith("tests/") and path.is_file()):
                missing.append(f"{r['id']}: {test}")
            elif func not in _functions(path) or not func.startswith("test_"):
                missing.append(f"{r['id']}: {test}")
    assert not missing, "\n".join(missing)


def test_the_5_3_ids_are_rows_of_the_map() -> None:
    with MAP.open(encoding="utf-8", newline="") as fh:
        known = {row["req_id"] for row in csv.DictReader(fh)}
    for r in _rows():
        for rid in _split(r["req_5_3"]):
            assert rid in known, f"{r['id']}: {rid} is not in {MAP.name}"


def test_each_rule_of_claude_md_is_traced() -> None:
    text = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
    rules = re.findall(r"^(\d)\. \*\*", text, re.MULTILINE)
    assert rules == [str(n) for n in range(1, 9)]
    sources = {r["source"] for r in _rows()}
    for n in rules:
        assert f"CLAUDE.md rule {n}" in sources, f"rule {n} of CLAUDE.md is not traced"


def test_the_sources_exist() -> None:
    for r in _rows():
        src = r["source"]
        if src.startswith("CLAUDE.md"):
            continue
        assert (ROOT / src).is_file(), f"{r['id']}: {src}"


# ---- the component page -------------------------------------------------------------------------


@pytest.mark.generated
def test_the_component_page_is_current() -> None:
    c = _components()
    assert c.main(["--check"]) == 0, "type: python tools/components.py"
    assert c.PAGE.read_text(encoding="utf-8") == c.render()


def test_each_module_has_its_inputs_and_outputs() -> None:
    c = _components()
    mods = set(c.modules())
    assert set(c.IO) == mods, (sorted(mods - set(c.IO)), sorted(set(c.IO) - mods))
    for name, (inputs, outputs) in c.IO.items():
        assert inputs and outputs, name


@pytest.mark.generated  # the page is made again in a release PR, so it lists new rows only then
def test_the_page_traces_each_requirement_to_its_components() -> None:
    c = _components()
    page = c.PAGE.read_text(encoding="utf-8")
    for r in _rows():
        line = next(x for x in page.splitlines() if x.startswith(f"| {r['id']} |"))
        for code in _split(r["code"]):
            assert f"`{c.components_of(code)}`" in line, (r["id"], code)
    # The layer number moves when a layer is added below the adapter (R20 added `reqs`).
    assert f"| `hds.adapter` | {c.layer('hds.adapter')} |" in page and "`wireviz.wireviz`" in page


def test_the_purpose_is_the_first_sentence_of_the_docstring() -> None:
    c = _components()
    assert c.purpose(ROOT / "src" / "hds" / "cli" / "__init__.py") == (
        "The command line `harness-design-studio` (short alias: `hds`)."
    )
    assert c.purpose(ROOT / "src" / "hds" / "drc" / "electrical.py").endswith("its sidecar.")


def test_the_counts_table_is_made_from_the_map() -> None:
    c = _components()
    page = (
        "| Status | Count |\n| --- | --- |\n| `met` | 1 | a |\n| `gap-fits` | 9 | b |\n"
        "| Total | 10 | |\n"
    )
    csv_text = "req_id,status\nR1,met\nR2,met\nR3,met\n"
    out = c.render_counts(page, csv_text)
    assert "| `met` | 3 | a |" in out and "| `gap-fits` | 0 | b |" in out
    assert "| Total | 3 | |" in out
    with pytest.raises(SystemExit, match="not-on-core"):
        c.render_counts(page, csv_text + "R4,not-on-core\n")
