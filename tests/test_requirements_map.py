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
