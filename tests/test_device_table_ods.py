# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A device table as an `.ods` file (`hds.library.read_device_table`): the first sheet, the same
columns and rules as the CSV table, repeated cells and rows, and the limits of a safe read (a zip,
at most 50 MB of content, no DOCTYPE). The tables are made here, with the ODS writer of hds or as
raw XML, so that no binary file is in the repository.

All values are EXAMPLE data, not a real design."""

from __future__ import annotations

import zipfile
from collections.abc import Callable
from pathlib import Path

import pytest
import yaml

import hds.odf_read as odf_read
from hds.cli import main
from hds.library import (
    DEVICE_COLUMNS,
    DeviceConnector,
    DevicePin,
    DeviceTableError,
    import_device,
    read_device_table,
)
from hds.ods.odf import Cell, Sheet, Workbook, write_ods

FIX = Path(__file__).parent / "fixtures"
CSV = FIX / "devices" / "obc_example.csv"
MIMETYPE = b"application/vnd.oasis.opendocument.spreadsheet"
NS = (
    'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
    'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
    'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"'
)


def ods_of_rows(path: Path, rows: list[list[str | int]], *sheets: list[list[str]]) -> Path:
    """An .ods file made with the writer of hds: `rows` on the first sheet, then `sheets`."""
    book = Workbook(
        "Device table (EXAMPLE)",
        tuple(
            Sheet(f"Sheet{i + 1}", tuple(tuple(Cell(v) for v in r) for r in s))
            for i, s in enumerate([rows, *sheets])
        ),
    )
    path.write_bytes(write_ods(book))
    return path


def ods_of_xml(path: Path, table: str, *, mimetype: bytes = MIMETYPE, head: str = "") -> Path:
    """An .ods file with `table` (the XML of the rows) as the first sheet."""
    content = (
        f'<?xml version="1.0" encoding="UTF-8"?>{head}<office:document-content {NS}>'
        f'<office:body><office:spreadsheet><table:table table:name="Pins">{table}</table:table>'
        "</office:spreadsheet></office:body></office:document-content>"
    )
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mimetype", mimetype, compress_type=zipfile.ZIP_STORED)
        z.writestr("content.xml", content)
    return path


def row(*cells: str, repeat: int = 1) -> str:
    out = "".join(
        f"<table:table-cell><text:p>{c}</text:p></table:table-cell>" if c else "<table:table-cell/>"
        for c in cells
    )
    attr = f' table:number-rows-repeated="{repeat}"' if repeat != 1 else ""
    return f"<table:table-row{attr}>{out}</table:table-row>"


def csv_rows() -> list[list[str]]:
    return [line.split(",") for line in CSV.read_text(encoding="utf-8").splitlines()]


def test_an_ods_table_reads_as_the_csv_table(tmp_path: Path) -> None:
    ods = ods_of_rows(tmp_path / "obc.ods", csv_rows(), [["not", "read"]])
    assert read_device_table(ods) == read_device_table(CSV)


def test_import_device_takes_an_ods_table(tmp_path: Path) -> None:
    ods = ods_of_rows(tmp_path / "OBC.ODS", csv_rows())
    import_device(ods, tmp_path / "lib_ods", "OBC")
    import_device(CSV, tmp_path / "lib_csv", "OBC")
    for name in ("OBC.yml", "OBC.meta.yaml"):
        got = (tmp_path / "lib_ods" / name).read_text(encoding="utf-8")
        assert got == (tmp_path / "lib_csv" / name).read_text(encoding="utf-8")
    data = yaml.safe_load((tmp_path / "lib_ods" / "OBC.yml").read_text(encoding="utf-8"))
    assert set(data) == {"connectors", "connections"}
    assert "pn" not in data["connectors"]["J101"]  # a table gives no part number


def test_numbers_are_read_as_shown_and_columns_are_optional(tmp_path: Path) -> None:
    ods = ods_of_rows(tmp_path / "t.ods", [[" Pin ", "CONNECTOR"], [1, "J5"], [10, ""]])
    assert read_device_table(ods) == [
        DeviceConnector("J5", None, None, (DevicePin("1"), DevicePin("10")))
    ]


def test_repeated_cells_and_rows_are_expanded(tmp_path: Path) -> None:
    head = row(*DEVICE_COLUMNS[:4], "function")
    rep = (
        "<table:table-row><table:table-cell><text:p>J9</text:p></table:table-cell>"
        '<table:table-cell table:number-columns-repeated="2"><text:p>X (EXAMPLE)</text:p>'
        "</table:table-cell><table:table-cell><text:p>1</text:p></table:table-cell>"
        '<table:table-cell><text:p>A<text:s text:c="2"/>B<text:span>C</text:span></text:p>'
        "<text:p>D</text:p></table:table-cell>"
        '<table:table-cell table:number-columns-repeated="16000"/></table:table-row>'
    )
    empty = (
        '<table:table-row table:number-rows-repeated="1048000"><table:table-cell/>'
        "</table:table-row>"
    )
    table = head + row() + rep + empty + row("", "", "", "2")
    [j9] = read_device_table(ods_of_xml(tmp_path / "t.ods", table))
    assert j9.interface == j9.type == "X (EXAMPLE)"
    assert j9.pins == (DevicePin("1", function="A  BC\nD"), DevicePin("2"))


def test_a_problem_names_the_row_of_the_sheet(tmp_path: Path) -> None:
    table = row("connector", "pin") + row() + row("J1", "1") + row("J1", "1")
    with pytest.raises(
        DeviceTableError, match=r"t\.ods, row 4: connector J1 has the pin 1 on row 3"
    ):
        read_device_table(ods_of_xml(tmp_path / "t.ods", table))
    table = row("connector", "pin") + row("J1", "1", repeat=3)
    with pytest.raises(DeviceTableError, match="row 3: connector J1 has the pin 1 on row 2"):
        read_device_table(ods_of_xml(tmp_path / "r.ods", table))
    with pytest.raises(DeviceTableError, match="row 1: unknown column 'colour'"):
        read_device_table(ods_of_rows(tmp_path / "c.ods", [["connector", "pin", "colour"]]))
    with pytest.raises(DeviceTableError, match="the file has no header row"):
        read_device_table(ods_of_xml(tmp_path / "e.ods", row()))


@pytest.mark.parametrize(
    ("make", "message"),
    [
        (lambda p: p.write_bytes(b"connector,pin\nJ1,1\n"), "not an .ods file"),
        (lambda p: ods_of_xml(p, row("a"), mimetype=b"application/zip"), "not an OpenDocument"),
        (
            lambda p: ods_of_xml(p, row("a"), head='<!DOCTYPE x [<!ENTITY e "x">]>'),
            "cannot be read as safe XML",
        ),
        (lambda p: ods_of_xml(p, row("a", repeat=0)), "number-rows-repeated is less than 1"),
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
def test_a_file_that_is_not_a_safe_ods_is_refused(
    tmp_path: Path, make: Callable[[Path], object], message: str
) -> None:
    path = tmp_path / "bad.ods"
    make(path)
    with pytest.raises(DeviceTableError, match=message):
        import_device(path, tmp_path / "lib", "BAD")
    assert not (tmp_path / "lib").exists()


def test_a_large_or_empty_ods_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = ods_of_rows(tmp_path / "big.ods", csv_rows())
    monkeypatch.setattr(odf_read, "MAX_TABLE_BYTES", 100)
    with pytest.raises(DeviceTableError, match="larger than 50 MB"):
        read_device_table(path)
    monkeypatch.undo()
    with zipfile.ZipFile(tmp_path / "none.ods", "w") as z:
        z.writestr("mimetype", MIMETYPE)
    with pytest.raises(DeviceTableError, match="has no content.xml"):
        read_device_table(tmp_path / "none.ods")
    no_sheet = tmp_path / "nosheet.ods"
    with zipfile.ZipFile(no_sheet, "w") as z:
        z.writestr("content.xml", f"<office:document-content {NS}/>")
    with pytest.raises(DeviceTableError, match="has no sheet"):
        read_device_table(no_sheet)


def test_another_suffix_names_csv_and_ods(tmp_path: Path) -> None:
    with pytest.raises(DeviceTableError, match=r"give a \.csv file \(UTF-8\) or an \.ods file"):
        read_device_table(tmp_path / "t.xlsx")


def test_cli_import_device_takes_an_ods_table(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ods = ods_of_rows(tmp_path / "obc.ods", csv_rows())
    assert (
        main(["library", "import-device", str(ods), "--name", "OBC", "--dir", str(tmp_path)]) == 0
    )
    assert "OBC.yml" in capsys.readouterr().out
