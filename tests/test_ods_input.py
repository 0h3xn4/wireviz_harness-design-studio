# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""An `.ods` wire list (roadmap R8): the wire import (`hds.wires_io.read_wires`, `wires --import`)
and the ICD of `verify --against` read the first sheet of an `.ods` file with the one safe reader
of hds (`hds.odf_read`), the reader of the device tables. The same columns and rules as a `.csv`
or `.xlsx` list; a problem names the row of the sheet; an unsafe file changes nothing.

The `.ods` files are made here, with the ODS writer of hds or as raw XML, so that no binary file is
in the repository. All values are EXAMPLE data, not a real design."""

from __future__ import annotations

import ast
import csv
import shutil
import zipfile
from collections.abc import Callable, Sequence
from pathlib import Path

import pytest

import hds.odf_read as odf_read
from hds import cli
from hds.adapter import load_harness
from hds.library import DeviceTableError, read_device_table
from hds.odf_read import OdsError, ods_rows
from hds.ods.odf import Cell, Sheet, Workbook, write_ods
from hds.verify_icd import compare, read_icd, verify
from hds.wires_io import WireRow, WiresError, export_wires, read_wires
from hds.yaml_writer import HarnessDoc

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures"
BENCH = FIX / "bench.yml"
MIMETYPE = b"application/vnd.oasis.opendocument.spreadsheet"
NS = (
    'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
    'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
    'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"'
)
# The ICD of the bench lead (tests/fixtures/bench.yml), as in tests/test_verify_icd.py.
BENCH_ICD = [
    ["From", "To", "Signal"],
    ["J1:1", "J2:1", "+28V"],
    ["J1:2", "J2:2", "RTN"],
    ["J1:3", "J2:3", "CAN_H"],
    ["J1:4", "J2:4", "CAN_L"],
    ["J2:5", "S1", "SHLD"],
]


def ods_of_rows(
    path: Path, rows: Sequence[Sequence[str | int | float]], *more: Sequence[Sequence[str]]
) -> Path:
    """An .ods file made with the writer of hds: `rows` on the first sheet, then `more` sheets."""
    book = Workbook(
        "Wire list (EXAMPLE)",
        tuple(
            Sheet(f"Sheet{i + 1}", tuple(tuple(Cell(v) for v in r) for r in s))
            for i, s in enumerate([rows, *more])
        ),
    )
    path.write_bytes(write_ods(book))
    return path


def ods_of_xml(path: Path, table: str, *, head: str = "") -> Path:
    """An .ods file with `table` (the XML of the rows) as the first sheet."""
    content = (
        f'<?xml version="1.0" encoding="UTF-8"?>{head}<office:document-content {NS}>'
        f'<office:body><office:spreadsheet><table:table table:name="Wires">{table}</table:table>'
        "</office:spreadsheet></office:body></office:document-content>"
    )
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mimetype", MIMETYPE, compress_type=zipfile.ZIP_STORED)
        z.writestr("content.xml", content)
    return path


def row(*cells: str, repeat: int = 1) -> str:
    out = "".join(
        f"<table:table-cell><text:p>{c}</text:p></table:table-cell>" if c else "<table:table-cell/>"
        for c in cells
    )
    attr = f' table:number-rows-repeated="{repeat}"' if repeat != 1 else ""
    return f"<table:table-row{attr}>{out}</table:table-row>"


def csv_rows(path: Path) -> list[list[str]]:
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.reader(fh))


@pytest.fixture
def work(tmp_path: Path) -> Path:
    for name in ("bench.yml", "bench.meta.yaml"):
        shutil.copy(FIX / name, tmp_path / name)
    return tmp_path / "bench.yml"


# ---- R-IO-01: an .ods wire list reads as the same list in .csv ----------------------------------
def test_an_ods_wire_list_reads_as_the_csv_list(tmp_path: Path) -> None:
    out = export_wires(HarnessDoc.load(BENCH), tmp_path / "w.csv")
    ods = ods_of_rows(tmp_path / "w.ods", csv_rows(out))
    assert read_wires(ods) == read_wires(out)
    assert len(read_wires(ods)) == 5


def test_the_first_sheet_is_read_and_numbers_as_shown(tmp_path: Path) -> None:
    ods = ods_of_rows(
        tmp_path / "w.ods",
        [["From", "To", "Cable", "Gauge", "Length"], ["J1:1", "J2:1", "C9", 0.5, 2]],
        [["From", "To"], ["J9:1", "J9:2"]],
    )
    assert read_wires(ods) == [WireRow("J1:1", "J2:1", "C9", gauge="0.5", length="2", line=2)]


# ---- R-IO-02: a problem names the row of the sheet ----------------------------------------------
def test_a_problem_names_the_row_of_the_sheet(tmp_path: Path) -> None:
    table = row("From", "To") + row() + row(repeat=3) + row("J1:1", "J2:1", "extra")
    with pytest.raises(WiresError, match="Row 6: more cells than columns"):
        read_wires(ods_of_xml(tmp_path / "w.ods", table))
    table = row("From", "To") + row("J1:1", "J2:1", repeat=2) + row() + row("J1:3", "J2:3")
    assert [r.line for r in read_wires(ods_of_xml(tmp_path / "r.ods", table))] == [2, 3, 5]


def test_a_bad_row_in_an_ods_list_changes_nothing(
    work: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = work.read_bytes(), (work.parent / "bench.meta.yaml").read_bytes()
    ods = ods_of_rows(
        tmp_path / "w.ods", [["From", "To", "Colour"], ["J1:1", "J2:1", "BU"], [], ["J1:1", "J7:1"]]
    )
    assert cli.main(["wires", str(work), "--import", str(ods)]) == cli.FAIL
    err = capsys.readouterr().err
    assert "Row 4" in err and "J7" in err
    assert (work.read_bytes(), (work.parent / "bench.meta.yaml").read_bytes()) == before


# ---- R-IO-03: an unsafe or broken .ods file is refused and changes nothing ----------------------
@pytest.mark.parametrize(
    ("make", "message"),
    [
        (lambda p: p.write_bytes(b"From,To\nJ1:1,J2:1\n"), "not an .ods file"),
        (
            lambda p: ods_of_xml(p, row("From"), head='<!DOCTYPE x [<!ENTITY e "x">]>'),
            "cannot be read as safe XML",
        ),
        (lambda p: ods_of_xml(p, row("From", repeat=0)), "number-rows-repeated is less than 1"),
        (
            lambda p: ods_of_xml(
                p,
                '<table:table-row><table:table-cell table:number-columns-repeated="5000">'
                "<text:p>x</text:p></table:table-cell></table:table-row>",
            ),
            "the row has more than 1000 cells",
        ),
    ],
)
def test_an_unsafe_ods_is_refused_and_changes_nothing(
    work: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    make: Callable[[Path], object],
    message: str,
) -> None:
    bad = tmp_path / "bad.ods"
    make(bad)
    with pytest.raises(WiresError, match=message):
        read_wires(bad)
    before = work.read_bytes()
    assert cli.main(["wires", str(work), "--import", str(bad)]) == cli.FAIL
    assert message in capsys.readouterr().err
    assert work.read_bytes() == before


def test_a_missing_ods_file_is_a_wires_error(tmp_path: Path) -> None:
    with pytest.raises(WiresError, match=r"none\.ods"):
        read_wires(tmp_path / "none.ods")


# ---- R-IO-04: wires --import takes an .ods list ------------------------------------------------
def test_cli_wires_import_takes_an_ods_list(
    work: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ods = ods_of_rows(
        tmp_path / "w.ods", [["From", "To", "Colour", "Part"], ["J1:2", "J2:2", "BU", "WIRE-EX-02"]]
    )
    assert cli.main(["wires", str(work), "--import", str(ods)]) == cli.OK
    assert "0 wires added, 1 changed" in capsys.readouterr().out
    view = load_harness(work)
    w2 = next(w for w in view.wires() if w.cable == "W2")
    assert w2.colour == "BU" and w2.meta.part_id == "WIRE-EX-02"


def test_an_exported_list_saved_as_ods_imports_without_a_change(work: Path, tmp_path: Path) -> None:
    out = tmp_path / "w.csv"
    assert cli.main(["wires", str(work), "--export", str(out)]) == cli.OK
    ods = ods_of_rows(tmp_path / "w.ods", csv_rows(out))
    before = work.read_bytes()
    assert cli.main(["wires", str(work), "--import", str(ods)]) == cli.OK
    assert work.read_bytes() == before


# ---- R-IO-05: verify --against takes an .ods ICD -----------------------------------------------
def test_read_icd_reads_an_ods_icd(tmp_path: Path) -> None:
    bench = load_harness(BENCH)
    ods = ods_of_rows(tmp_path / "icd.ods", BENCH_ICD)
    icd = read_icd(ods, bench)
    assert icd.name == "icd.ods"
    assert compare(bench, icd).ok


def test_an_ods_icd_finds_what_the_csv_icd_finds(tmp_path: Path) -> None:
    crossed = [r[:] for r in BENCH_ICD]
    crossed[3][1], crossed[4][1] = "J2:4", "J2:3"
    bench = load_harness(BENCH)
    with (tmp_path / "icd.csv").open("w", encoding="utf-8", newline="") as fh:
        csv.writer(fh).writerows(crossed)
    ods = ods_of_rows(tmp_path / "icd.ods", crossed)
    by_csv, by_ods = verify(bench, tmp_path / "icd.csv"), verify(bench, ods)
    assert [f.kind for f in by_ods.findings] == [f.kind for f in by_csv.findings] == ["crossed"]
    assert by_ods.to_dict()["findings"] == by_csv.to_dict()["findings"]


def test_cli_verify_against_an_ods_icd(
    work: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ods = ods_of_rows(tmp_path / "icd.ods", BENCH_ICD)
    before = work.read_bytes(), (work.parent / "bench.meta.yaml").read_bytes()
    assert cli.main(["verify", str(work), "--against", str(ods)]) == cli.OK
    out = capsys.readouterr().out
    assert out.strip() == "bench.yml against icd.ods: the harness matches the ICD (4 connections)."
    assert (work.read_bytes(), (work.parent / "bench.meta.yaml").read_bytes()) == before
    bad = tmp_path / "bad.ods"
    bad.write_bytes(b"not a zip")
    assert cli.main(["verify", str(work), "--against", str(bad)]) == cli.USAGE
    assert "not an .ods file" in capsys.readouterr().err


# ---- R-IO-06: one shared reader ----------------------------------------------------------------
def test_one_reader_reads_every_ods_input() -> None:
    """The device tables, the wire list and the ICD read `.ods` through `hds.odf_read`; no other
    module of hds parses the XML of an `.ods` table. `hds.ods.verify` is the exception on purpose:
    the independent check of the plan that hds writes reads the whole package a second time."""
    src = ROOT / "src" / "hds"
    for name in ("library/device_import.py", "wires_io.py"):
        tree = ast.parse((src / name).read_text(encoding="utf-8"))
        imported = {
            n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module
        } | {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        assert "hds.odf_read" in imported, name
        assert not imported & {"zipfile", "zlib", "defusedxml", "defusedxml.ElementTree"}, name
    texts: dict[str, str] = {}  # the package hds.ods.verify (R108) counts as one holder
    for p in src.rglob("*.py"):
        name = p.relative_to(src).as_posix()
        name = "ods/verify" if name.startswith("ods/verify/") else name
        texts[name] = texts.get(name, "") + p.read_text(encoding="utf-8")
    holders = sorted(
        name
        for name, text in texts.items()
        if "opendocument:xmlns:table" in text and "fromstring" in text
    )
    assert holders == ["odf_read.py", "ods/verify"]


def test_the_device_table_and_the_wire_list_give_the_same_error_texts(tmp_path: Path) -> None:
    bad = tmp_path / "bad.ods"
    bad.write_bytes(b"not a zip")
    with pytest.raises(OdsError) as by_reader:
        list(ods_rows(bad))
    with pytest.raises(DeviceTableError) as by_library:
        read_device_table(bad)
    with pytest.raises(WiresError) as by_wires:
        read_wires(bad)
    assert str(by_reader.value) == str(by_library.value) == str(by_wires.value)


# ---- R-IO-07: a sheet with too many rows is refused ---------------------------------------------
def test_a_sheet_with_too_many_rows_is_refused(tmp_path: Path) -> None:
    table = row("From", "To") + row("J1:1", "J2:1", repeat=10**9)
    path = ods_of_xml(tmp_path / "w.ods", table)
    with pytest.raises(WiresError, match="row 2: the sheet has more than 100000 rows"):
        read_wires(path)
    table = row("connector", "pin") + row("J1", "1", repeat=10**9)
    with pytest.raises(DeviceTableError, match="row 2: the sheet has more than 100000 rows"):
        read_device_table(ods_of_xml(tmp_path / "d.ods", table))


def test_the_row_limit_counts_rows_with_text_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(odf_read, "MAX_TABLE_ROWS", 3)
    empty = (
        '<table:table-row table:number-rows-repeated="1048000"><table:table-cell/>'
        "</table:table-row>"
    )
    table = row("From", "To") + empty + row("J1:1", "J2:1", repeat=2)
    assert [r.line for r in read_wires(ods_of_xml(tmp_path / "w.ods", table))] == [1048002, 1048003]
    table += row("J1:3", "J2:3")
    with pytest.raises(WiresError, match="more than 3 rows"):
        read_wires(ods_of_xml(tmp_path / "x.ods", table))


# ---- R-IO-08: the texts name .ods --------------------------------------------------------------
def test_another_suffix_names_ods(tmp_path: Path) -> None:
    with pytest.raises(WiresError, match=r"read \.csv, \.tsv, \.xlsx or \.ods files"):
        read_wires(tmp_path / "w.xls")


def test_the_help_of_wires_and_verify_names_ods(capsys: pytest.CaptureFixture[str]) -> None:
    for command, option in (("wires", "--import FILE"), ("verify", "--against ICD")):
        assert cli.main([command, "--help"]) == cli.OK
        out = " ".join(capsys.readouterr().out.split())
        assert ".xlsx or .ods" in out.split(option, 2)[2], command
