# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""docs/requirements_5.3_map.csv maps the 187 requirements of Harness Design Studio 5.3.0 onto this
tool. Each row has a known status, and each file and test that a row names as evidence exists, so
that the map cannot claim a requirement that the code no longer meets."""

from __future__ import annotations

import ast
import csv
import re
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MAP = ROOT / "docs" / "requirements_5.3_map.csv"
PAGE = ROOT / "docs" / "REQUIREMENTS_5.3.md"
STATUSES = {"met", "met-wireviz-way", "gap-fits", "not-on-core", "not-applicable"}


def _rows() -> list[dict[str, str]]:
    with MAP.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _functions(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef | ast.ClassDef)}


def test_every_requirement_once_with_a_known_status() -> None:
    rows = _rows()
    ids = [r["req_id"] for r in rows]
    assert len(ids) == 187 and len(set(ids)) == 187
    assert all(re.fullmatch(r"REQ-[A-Z0-9]+-\d{2}", i) for i in ids)
    assert {r["status"] for r in rows} <= STATUSES


def test_met_rows_have_evidence_and_the_rest_a_note() -> None:
    for r in _rows():
        if r["status"] in ("met", "met-wireviz-way"):
            assert r["evidence"].strip(), f"{r['req_id']}: no evidence"
        else:
            assert r["note"].strip(), f"{r['req_id']}: no note"


def test_the_evidence_exists() -> None:
    missing = []
    for r in _rows():
        for item in filter(None, (e.strip() for e in r["evidence"].split(";"))):
            file, _, func = item.partition("::")
            path = ROOT / file
            if not path.exists():
                missing.append(f"{r['req_id']}: {file}")
            elif func and func not in _functions(path):
                missing.append(f"{r['req_id']}: {item}")
    assert not missing, "\n".join(missing)


@pytest.mark.generated
def test_the_page_counts_match_the_table() -> None:
    counts = Counter(r["status"] for r in _rows())
    text = PAGE.read_text(encoding="utf-8")
    for status, n in counts.items():
        assert f"| `{status}` | {n} |" in text, status


def test_each_row_has_exactly_the_five_columns() -> None:
    """An unquoted comma in a note, or text after its closing quote, would add a column that the
    other tests never read (roadmap R34)."""
    with MAP.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.reader(fh))
    wrong = [r[0] for r in rows if len(r) != 5]
    assert not wrong, wrong


def test_no_note_denies_what_the_release_check_does() -> None:
    """The release check (drc --release, roadmap R2) blocks on placeholder config, unapproved
    parts and open wire ends: a note that still says there is no release step would make a reader
    plan a second gate (roadmap R34). Those requirements are met the WireViz way."""
    rows = {r["req_id"]: r for r in _rows()}
    for r in rows.values():
        assert "no release step" not in r["note"].lower(), r["req_id"]
    for rid in ("REQ-CC-04", "REQ-CC-06", "REQ-CC-07", "REQ-CC-10"):
        assert rows[rid]["status"] == "met-wireviz-way", rid
        assert "tests/test_release_check.py::" in rows[rid]["evidence"], rid
