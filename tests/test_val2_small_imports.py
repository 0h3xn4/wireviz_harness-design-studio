# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""VAL2-08 to VAL2-10: what the imports of tables say and pick at the start.

VAL2-08: an .xlsx given where an .ods is read (a plan filled in with Excel) got "the file has no
content.xml."; now it says it is an Excel workbook and how to save it as .ods.
VAL2-09: `import-parts` reports the sheet row of a bad row, also below an empty row.
VAL2-10: a KiCad part without a pin (a mounting hole) starts unticked, so that the default
import does not stop on it. All values are EXAMPLE data."""

from __future__ import annotations

from pathlib import Path

import openpyxl
import pytest

from hds.config import KicadSettings
from hds.drc.parts import import_parts
from hds.library.device_import import (
    KicadBoard,
    KicadConnector,
    KicadPin,
    kicad_default_selection,
    kicad_unticked_reason,
)
from hds.odf_read import OdsError, sheet_names


def test_an_excel_workbook_read_as_ods_says_what_to_do(tmp_path: Path) -> None:
    path = tmp_path / "W104-filled.xlsx"
    book = openpyxl.Workbook()
    book.active.append(["Test", "Result"])
    book.save(path)
    with pytest.raises(OdsError) as err:
        sheet_names(path)
    assert "Excel workbook (.xlsx)" in str(err.value)
    assert "OpenDocument spreadsheet (.ods)" in str(err.value)
    assert "content.xml" not in str(err.value)


def _parts_rows() -> list[list[str]]:
    """A parts sheet with an empty row 4; the rows 6, 7 and 8 have no part ID."""
    return [
        ["Part ID", "Manufacturer", "Part number"],
        ["EX-1", "EXAMPLE", "EX-PN-1"],
        ["EX-2", "EXAMPLE", "EX-PN-2"],
        ["", "", ""],
        ["EX-3", "EXAMPLE", "EX-PN-3"],
        ["", "EXAMPLE", "EX-PN-6"],
        ["", "EXAMPLE", "EX-PN-7"],
        ["", "EXAMPLE", "EX-PN-8"],
    ]


@pytest.mark.parametrize("suffix", [".csv", ".xlsx"])
def test_import_parts_names_the_rows_of_the_sheet_below_an_empty_row(
    tmp_path: Path, suffix: str
) -> None:
    rows = _parts_rows()
    path = tmp_path / f"parts{suffix}"
    if suffix == ".csv":
        path.write_text("\n".join(",".join(r) for r in rows) + "\n", encoding="utf-8")
    else:
        book = openpyxl.Workbook()
        for r in rows:
            book.active.append([c or None for c in r])
        book.save(path)
    (tmp_path / "config").mkdir()
    result = import_parts(path, tmp_path / "config")
    assert result.problems == [f"row {n}: no part ID" for n in (6, 7, 8)]


def test_a_quoted_cell_over_two_lines_counts_as_one_row(tmp_path: Path) -> None:
    path = tmp_path / "parts.csv"
    path.write_text(
        'Part ID,Manufacturer,Description\nEX-1,EXAMPLE,"two\nlines"\n,EXAMPLE,x\n',
        encoding="utf-8",
    )
    (tmp_path / "config").mkdir()
    assert import_parts(path, tmp_path / "config").problems == ["row 3: no part ID"]


def test_a_kicad_part_without_a_pin_starts_unticked(tmp_path: Path) -> None:
    """The KiCad demo pic_programmer: P101 to P104 are mounting holes with no pin, and the
    default import stopped on "Connector P101 has no pin."."""
    pin = KicadPin("1", "VBAT", "/VBAT", "passive")
    board = KicadBoard(
        "EXAMPLE board",
        tmp_path / "board.net",
        (
            KicadConnector("J1", "Conn_01x01", "EXAMPLE:Conn", {}, (pin,)),
            KicadConnector("P101", "MountingHole", "EXAMPLE:Hole", {}, ()),
        ),
    )
    assert kicad_default_selection(board, KicadSettings()) == ["J1"]
    assert kicad_unticked_reason(board.connectors[1], KicadSettings()) == "no pin"
