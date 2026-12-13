# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Wire lists in and out (CSV, TSV, pasted text, XLSX): all or nothing, never invent a value.
The .ods input is in tests/test_ods_input.py."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
import yaml

from hds.adapter import parse_harness
from hds.wires_io import (
    COLUMNS,
    READ_ONLY_COLUMNS,
    WireRow,
    WiresError,
    apply_rows,
    doc_to_rows,
    export_wires,
    header,
    parse_wire_text,
    read_wires,
    rows_from_table,
    rows_to_doc,
    wires_text,
)
from hds.yaml_writer import HarnessDoc

FIX = Path(__file__).parent / "fixtures"


def bench() -> HarnessDoc:
    return HarnessDoc.load(FIX / "bench.yml")


def empty_bench() -> HarnessDoc:
    """The bench connectors without wires."""
    d = bench()
    for w in reversed(d.wires()):
        d.remove_wire(w.cable, w.wire)
    assert d.wires() == []
    return d


def snapshot(d: HarnessDoc) -> list[list[str]]:
    return [r.cells() for r in doc_to_rows(d)]


# ---- reading ----------------------------------------------------------------------------------
def test_columns_are_the_wires_table() -> None:
    assert COLUMNS == ("From", "To", "Cable", "Signal", "Colour", "Gauge", "Length", "Part", "Note")


def test_csv_with_aliases_and_any_case(tmp_path: Path) -> None:
    f = tmp_path / "w.csv"
    f.write_text("FROM,to,Color,Part ID\nJ1:1,J2:1,rd,WIRE-EX-01\n", encoding="utf-8")
    rows = read_wires(f)
    assert rows == [WireRow("J1:1", "J2:1", colour="rd", part="WIRE-EX-01", line=2)]
    assert rows[0].gauge is None  # absent column: not touched


def test_semicolon_csv_and_bom(tmp_path: Path) -> None:
    f = tmp_path / "w.csv"
    f.write_text("﻿From;To;Gauge\nJ1:1;J2:1;0,5\n", encoding="utf-8")
    assert read_wires(f)[0].gauge == "0,5"


def test_tsv_file_and_pasted_text(tmp_path: Path) -> None:
    f = tmp_path / "w.tsv"
    f.write_text("From\tTo\tNote\nJ1:1\tJ2:1\ta, b\n", encoding="utf-8")
    assert read_wires(f)[0].note == "a, b"
    pasted = "J1:1\tJ2:1\tW1\t+28V\tRD\n\n"  # no header: the COLUMNS order
    rows = parse_wire_text(pasted)
    assert rows == [WireRow("J1:1", "J2:1", "W1", "+28V", "RD", "", "", "", "", line=1)]
    assert parse_wire_text("  \n") == []


def test_xlsx(tmp_path: Path) -> None:
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["From", "To", "Cable", "Gauge", "Length"])
    ws.append(["J1:1", "J2:1", "C9", 0.5, 2.0])
    ws.append([None, None, None, None, None])
    f = tmp_path / "w.xlsx"
    wb.save(f)
    assert read_wires(f) == [WireRow("J1:1", "J2:1", "C9", gauge="0.5", length="2", line=2)]


def test_bad_xlsx_and_unknown_suffix(tmp_path: Path) -> None:
    f = tmp_path / "w.xlsx"
    f.write_text("not a workbook", encoding="utf-8")
    with pytest.raises(WiresError, match="xlsx"):
        read_wires(f)
    with pytest.raises(WiresError, match=r"read \.csv, \.tsv, \.xlsx or \.ods files"):
        read_wires(tmp_path / "w.xls")


@pytest.mark.parametrize(
    "table, msg",
    [
        ([["From", "To", "Wire ID"], ["J1:1", "J2:1", "x"]], "Unknown column"),
        ([["From", "Colour", "Color"]], "twice"),
        ([["Cable", "Signal"], ["W1", "x"]], "no From"),
        ([["From", "To"], ["J1:1", "J2:1", "extra"]], "more cells"),
    ],
)
def test_bad_headers_say_why(table: list[list[str]], msg: str) -> None:
    with pytest.raises(WiresError, match=msg):
        rows_from_table(table)


# ---- applying ---------------------------------------------------------------------------------
def test_import_adds_wires_and_writes_pure_wireviz(tmp_path: Path) -> None:
    d = empty_bench()
    rows = parse_wire_text(
        "From,To,Cable,Signal,Colour,Gauge,Length,Part,Note\n"
        "J1:1,J2:1,,+28V,RD,0.5 mm2,1.5,WIRE-EX-01,EXAMPLE\n"
        "J2:5,S1,,,GNYE,24 AWG,0.3 m,,\n"
    )
    res = apply_rows(d, rows)
    assert res.ok and (res.added, res.updated) == (2, 0)
    yml, meta = d.save(tmp_path / "h.yml")
    h = parse_harness(yml)
    w1 = h.cables["W1"]
    assert [str(c) for c in w1.colors] == ["RD"] and w1.wirelabels == ["+28V"]
    assert w1.gauge_unit == "mm²" and w1.length == 1.5
    assert h.cables["W2"].gauge_unit == "AWG"
    keys = {"metadata", "connectors", "cables", "connections"}
    assert set(yaml.safe_load(yml.read_text())) <= keys
    assert meta is not None and "WIRE-EX-01" in meta.read_text()
    assert d.meta.wire("W1", "1").note == "EXAMPLE"


def test_matching_row_updates_and_absent_columns_stay() -> None:
    d = bench()
    res = apply_rows(d, parse_wire_text("From,To,Colour\nJ2:1,J1:1,YE\n"))  # reversed ends
    assert res.ok and (res.added, res.updated) == (0, 1)
    assert d.cables["W1"]["colors"] == ["YE"]
    assert d.cables["W1"]["gauge"] == "0.5 mm2"  # no Gauge column: kept
    assert d.meta.wire("W1", "1").part_id == "WIRE-EX-01"


def test_empty_cell_clears_a_value() -> None:
    d = bench()
    assert rows_to_doc(d, parse_wire_text("From,To,Part\nJ1:1,J2:1,\n")) == []
    assert d.meta.wire("W1", "1").part_id is None


def test_same_values_change_nothing() -> None:
    d = bench()
    before = d.to_yaml(), d.to_meta()
    res = apply_rows(d, doc_to_rows(d))
    assert res.ok and (res.added, res.updated) == (0, 0)
    assert (d.to_yaml(), d.to_meta()) == before


@pytest.mark.parametrize(
    "line, msg",
    [
        ("J9:1,J2:1,,", "no connector J9"),
        ("J1:9,J2:1,,", "J1 has no pin 9"),
        ("J1,J2:1,,", "connector:pin"),
        (",,BK,", "give From or To"),
        ("J1:1,J2:1,XX,", "not a colour"),
        ("J1:1,J2:1,,thick", "not a gauge"),
        ("J1:1,J1:1,,", "same pin"),
    ],
)
def test_bad_rows_are_problems_and_change_nothing(line: str, msg: str) -> None:
    d = empty_bench()
    before = d.to_yaml()
    text = "From,To,Colour,Gauge\nJ1:2,J2:2,BK,0.5 mm2\n" + line + "\n"
    problems = rows_to_doc(d, parse_wire_text(text))
    assert len(problems) == 1 and msg in problems[0] and problems[0].startswith("Row 3:")
    assert d.to_yaml() == before and d.wires() == []  # all or nothing: row 2 is not applied


@pytest.mark.parametrize("length", ["-1", "1.2 ft", "long"])
def test_bad_length(length: str) -> None:
    d = empty_bench()
    problems = rows_to_doc(d, [WireRow("J1:1", "J2:1", length=length, line=2)])
    assert problems and "length" in problems[0]
    assert d.wires() == []


def test_one_cable_has_one_gauge() -> None:
    d = empty_bench()
    text = "From,To,Cable,Gauge\nJ1:3,J2:3,C1,0.25 mm2\nJ1:4,J2:4,C1,0.5 mm2\n"
    problems = rows_to_doc(d, parse_wire_text(text))
    assert len(problems) == 1 and "gauge of cable C1" in problems[0]
    assert d.wires() == []


def test_cable_name_taken_by_a_connector() -> None:
    d = empty_bench()
    problems = rows_to_doc(d, [WireRow("J1:1", "J2:1", cable="J1", line=2)])
    assert problems and "taken" in problems[0]


def test_wireviz_refusal_is_a_problem() -> None:
    d = empty_bench()
    # C1 is shielded: WireViz refuses "s" as a wire label there
    problems = rows_to_doc(d, [WireRow("J1:3", "J2:3", cable="C1", signal="s", line=2)])
    assert len(problems) == 1 and problems[0].startswith("WireViz refuses")
    assert d.wires() == []


# ---- round trip -------------------------------------------------------------------------------
@pytest.mark.parametrize("suffix", [".csv", ".tsv"])
def test_export_then_import_round_trip(tmp_path: Path, suffix: str) -> None:
    src = bench()
    f = export_wires(src, tmp_path / f"w{suffix}")
    names = [header(c) for c in (*COLUMNS, *READ_ONLY_COLUMNS)]  # Signal is the Wire label
    assert names[3] == "Wire label"
    assert f.read_text(encoding="utf-8").splitlines()[0] == (
        ",".join(names) if suffix == ".csv" else "\t".join(names)
    )
    d = empty_bench()
    rows = read_wires(f)
    problems = rows_to_doc(d, rows)
    assert len(problems) == 1 and "the wire list does not set it" in problems[0].lower()
    # the printed label is read only (sidecar): a new harness takes the list without it
    assert rows_to_doc(d, [replace(r, printed_label=None) for r in rows]) == []
    assert snapshot(d) == snapshot(src)
    d.check()


def test_clipboard_text_round_trip() -> None:
    src = bench()
    d = empty_bench()
    assert rows_to_doc(d, parse_wire_text(wires_text(src))) == []
    assert snapshot(d) == snapshot(src)


def test_export_keeps_units_it_cannot_import(tmp_path: Path) -> None:
    d = HarnessDoc.from_yaml(
        "connectors: {A: {pins: [1]}, B: {pins: [1]}}\n"
        "cables: {W1: {wirecount: 1, gauge: 24, gauge_unit: AWG, length: 3, length_unit: ft}}\n"
        "connections: [[{A: [1]}, {W1: [1]}, {B: [1]}]]\n"
    )
    row = doc_to_rows(d)[0]
    assert (row.gauge, row.length) == ("24 AWG", "3 ft")  # never turned into mm2 or metres
    assert apply_rows(d, [row]).ok  # the same values: nothing to change
    with pytest.raises(WiresError):
        export_wires(d, tmp_path / "w.xlsx")
