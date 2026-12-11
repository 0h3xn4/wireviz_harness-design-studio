# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""REQ-OUT-12 and REQ-PIN-07: the rows of a connector face in the outputs. The Pinout sheet of the
harness plan and the wire list (`harness-design-studio wires`) show the row of each pin only when
a connector has rows; the verifier checks the column; an import of the wire list never loses or
invents rows.

All connectors, pins and numbers are EXAMPLE values for the tests, not a real design."""

from __future__ import annotations

import csv
import io
import shutil
from pathlib import Path

import pytest
from test_ods_plan import sheets_of

from hds.adapter import load_harness
from hds.cli import main
from hds.meta import Meta
from hds.ods.plan import plan_bytes, write_plan
from hds.ods.verify import verify_plan
from hds.wires_io import (
    COLUMNS,
    READ_ONLY_COLUMNS,
    ROW_COLUMNS,
    apply_rows,
    doc_to_rows,
    export_wires,
    header,
    parse_wire_text,
    wires_text,
)
from hds.yaml_writer import HarnessDoc

FIX = Path(__file__).parent / "fixtures"
ROWS = 'connectors:\n  J1: {rows: "1 3 / 2"}\n'  # J1 of the bench lead without pin 4: no row


@pytest.fixture
def bench(tmp_path: Path) -> Path:
    """The bench lead (EXAMPLE) with its sidecar; the test sets the rows."""
    for name in ("bench.yml", "bench.meta.yaml"):
        shutil.copy(FIX / name, tmp_path / name)
    return tmp_path / "bench.yml"


# ---- the harness plan ----------------------------------------------------------------------------


def pinout(data: bytes) -> list[list[object]]:
    return sheets_of(data)["Pinout"]


def test_without_rows_the_pinout_has_no_pin_row_column(bench: Path) -> None:
    head = pinout(plan_bytes(load_harness(bench)))[2]
    assert "Pin row" not in head and head[-1] == "Wires"


def test_the_pinout_gives_the_row_of_each_pin(bench: Path, tmp_path: Path) -> None:
    bench.with_name("bench.meta.yaml").write_text(ROWS, encoding="utf-8")
    view = load_harness(bench)
    rows = pinout(plan_bytes(view))
    assert rows[2][-1] == "Pin row" and len(rows[2]) == 12
    j1 = rows.index(next(r for r in rows if str(r[0]).startswith("J1 · ")))
    got = {r[0]: (r[11] if len(r) > 11 else "") for r in rows[j1 + 1 : j1 + 5]}
    assert got == {"1": 1.0, "2": 2.0, "3": 1.0, "4": ""}  # pin 4 is in no row
    j2 = rows.index(next(r for r in rows if str(r[0]).startswith("J2 · ")))
    assert all(len(r) <= 11 for r in rows[j2 + 1 : j2 + 6])  # J2 has no rows: empty cells
    out = write_plan(view, tmp_path / "bench.ods")
    assert verify_plan(out, view) == []


def test_the_verifier_finds_a_wrong_or_a_missing_pin_row(bench: Path, tmp_path: Path) -> None:
    mp = bench.with_name("bench.meta.yaml")
    mp.write_text(ROWS, encoding="utf-8")
    out = write_plan(load_harness(bench), tmp_path / "bench.ods")
    mp.write_text('connectors:\n  J1: {rows: "1 2 / 3"}\n', encoding="utf-8")
    problems = verify_plan(out, load_harness(bench))
    assert any("Pinout L" in p and "expected 2" in p for p in problems), problems
    mp.write_text("", encoding="utf-8")
    problems = verify_plan(out, load_harness(bench))
    assert any("Pinout L" in p and "where the plan has nothing" in p for p in problems), problems


# ---- the wire list -----------------------------------------------------------------------------


def table(text: str) -> list[list[str]]:
    return list(csv.reader(io.StringIO(text)))


def test_without_rows_the_wire_list_has_no_row_columns(bench: Path, tmp_path: Path) -> None:
    out = export_wires(HarnessDoc.load(bench), tmp_path / "w.csv")
    assert tuple(table(out.read_text(encoding="utf-8"))[0]) == tuple(
        header(c) for c in (*COLUMNS, *READ_ONLY_COLUMNS)
    )


def test_the_export_gives_the_row_of_each_end(bench: Path, tmp_path: Path) -> None:
    bench.with_name("bench.meta.yaml").write_text(ROWS, encoding="utf-8")
    doc = HarnessDoc.load(bench)
    out = export_wires(doc, tmp_path / "w.csv")
    lines = table(out.read_text(encoding="utf-8"))
    assert tuple(lines[0]) == (
        *tuple(header(c) for c in (*COLUMNS, *READ_ONLY_COLUMNS)),
        *ROW_COLUMNS,
    )
    ends = {(r[0], r[1]): (r[-2], r[-1]) for r in lines[1:]}
    assert ends[("J1:1", "J2:1")] == ("1", "")
    assert ends[("J1:2", "J2:2")] == ("2", "")
    assert ends[("J1:4", "J2:4")] == ("", "")  # pin 4 is in no row
    assert wires_text(doc).splitlines()[0] == "\t".join(map(header, COLUMNS))  # the Workbench


def test_an_export_imports_back_without_a_change(bench: Path, tmp_path: Path) -> None:
    mp = bench.with_name("bench.meta.yaml")
    mp.write_text(ROWS, encoding="utf-8")
    before = (bench.read_bytes(), mp.read_bytes())
    out = tmp_path / "w.tsv"
    assert main(["wires", str(bench), "--export", str(out)]) == 0
    assert main(["wires", str(bench), "--import", str(out)]) == 0
    assert (bench.read_bytes(), mp.read_bytes()) == before
    doc = HarnessDoc.load(bench)
    result = apply_rows(doc, doc_to_rows(doc))
    assert result.ok and (result.added, result.updated) == (0, 0)
    assert doc.meta.connector("J1").rows is not None
    assert doc.meta.connector("J1").rows.text == "1 3 / 2"


@pytest.mark.parametrize(
    ("cells", "words"),
    [
        ("J1:1,J2:1,2,", "From pin row: J1:1 is in row 1 of the sidecar connectors.J1.rows, not"),
        ("J1:4,J2:4,1,", "From pin row: J1:4 is in no row of the sidecar connectors.J1.rows"),
        ("J1:1,J2:1,,1", "To pin row: connector J2 has no rows in the sidecar"),
    ],
)
def test_an_import_never_changes_or_invents_rows(bench: Path, cells: str, words: str) -> None:
    bench.with_name("bench.meta.yaml").write_text(ROWS, encoding="utf-8")
    doc = HarnessDoc.load(bench)
    before = (doc.to_yaml(), doc.to_meta())
    rows = parse_wire_text(f"From,To,From pin row,To pin row\n{cells}\n")
    result = apply_rows(doc, rows)
    assert not result.ok and words in result.problems[0], result.problems
    assert (doc.to_yaml(), doc.to_meta()) == before


def test_an_empty_row_cell_is_not_checked_and_a_new_wire_gets_no_rows(bench: Path) -> None:
    bench.with_name("bench.meta.yaml").write_text(ROWS, encoding="utf-8")
    doc = HarnessDoc.load(bench)
    rows = parse_wire_text("From,To,Cable,From pin row,To pin row\nJ1:3,J2:5,W9,1,\n")
    result = apply_rows(doc, rows)
    assert result.ok and result.added == 1
    assert doc.meta.connector("J1").rows is not None
    assert doc.meta.connector("J1").rows.text == "1 3 / 2"
    assert doc.meta.connector("J2").rows is None


def test_rows_of_a_harness_without_a_sidecar_stay_absent(bench: Path) -> None:
    doc = HarnessDoc.load(bench)
    doc.meta = Meta()
    rows = parse_wire_text("From,To,From row,To row\nJ1:1,J2:1,,\n")
    assert apply_rows(doc, rows).ok and doc.meta.is_empty()
