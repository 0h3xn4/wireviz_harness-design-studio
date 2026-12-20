# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Visual audit 6, batch W5: the table sheets of the project report, the connection list and the
status table (decision D5).

- VIS6-06: a connector name does not break inside the name ("CAMERA_J" / "2"): each column is at
  least as wide as its longest unbroken word, the room taken from the columns with room to spare.
- VIS6-13: the Change_Register heading "Sub-Version" has room in its column.
- VIS6-17: an empty cell has its border (no ragged grid), the body text sits at the top of a row,
  the printed page header names the sheet and the page, and a value that is not given in the
  status table reads `-`, as the Sub-Version of a harness without a register.

All values are EXAMPLE data (the flatsat example)."""

from __future__ import annotations

import re
import shutil
import zipfile
from io import BytesIO
from pathlib import Path

import pytest

from hds.interfaces import DEVICE_COLUMNS, project_sheets, read_interfaces
from hds.ods.fit import PADDING_MM, lines, text_mm, word_mm
from hds.ods.layout53.base import REGISTER_WIDTHS
from hds.ods.table import table_ods, table_sheet
from hds.project_status import NO_REGISTER, read_status, status_sheet

FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"


@pytest.fixture
def flatsat(tmp_path: Path) -> Path:
    folder = tmp_path / "fs"
    shutil.copytree(FLATSAT, folder)
    return folder


# ---- VIS6-06 ------------------------------------------------------------------------------------
def test_no_connector_name_of_the_devices_sheet_breaks(flatsat: Path) -> None:
    """VIS6-06: "BATSIM_O / UT", "CAMERA_J / 2", "JTAG- / PROBE_J1" in a 20 mm column while Far
    end had 70 mm."""
    sheet = project_sheets(read_interfaces(flatsat))[2]
    assert sheet.name == "Devices"
    names = {DEVICE_COLUMNS.index(c) for c in ("Device", "Box connector", "Connector", "Harness")}
    seen = 0
    for row in sheet.rows[1:]:
        for n in names:
            cell = row[n]
            if cell is None or not cell.value:
                continue
            for word in str(cell.value).split():
                seen += 1
                assert text_mm(word) + PADDING_MM <= sheet.widths[n], (word, sheet.widths[n])
    assert seen > 10


def test_every_column_holds_its_longest_word_and_the_page_width_stays() -> None:
    header = ("Name", "Far end")
    rows = [("JTAG-PROBE_J1", "a long text that may wrap over the lines of its wide cell")]
    widths = (12.0, 70.0)
    sheet = table_sheet("T", "S", header, rows, widths)
    assert sheet.widths[0] >= word_mm("JTAG-PROBE_J1")
    assert sum(sheet.widths) == pytest.approx(sum(widths), abs=0.2)  # taken from Far end
    assert lines("JTAG-PROBE_J1", sheet.widths[0]) == 1


def test_a_table_that_fits_keeps_its_widths() -> None:
    sheet = table_sheet("T", "S", ("A", "B"), [("x", "y")], (20.0, 30.0))
    assert sheet.widths == (20.0, 30.0)


# ---- VIS6-13 ------------------------------------------------------------------------------------
def test_the_sub_version_heading_has_room_in_its_column() -> None:
    """VIS6-13: the bold heading ended at the cell border in its 22 mm column."""
    assert REGISTER_WIDTHS[2] >= word_mm("Sub-Version", bold=True) + 2


# ---- VIS6-17 ------------------------------------------------------------------------------------
def _content(data: bytes) -> str:
    return zipfile.ZipFile(BytesIO(data)).read("content.xml").decode("utf-8")


def _styles(data: bytes) -> str:
    return zipfile.ZipFile(BytesIO(data)).read("styles.xml").decode("utf-8")


def test_an_empty_cell_has_its_border_and_the_text_sits_at_the_top() -> None:
    data = table_ods("Report of fs", "Devices", ("A", "B"), [("x", ""), ("", "y")], (20.0, 20.0))
    content = _content(data)
    bare = re.findall(r"<table:table-cell/>", content)
    assert bare == []  # every cell of the table has the style with the border
    assert 'style:vertical-align="top"' in content


def test_the_page_header_names_the_sheet_and_the_page() -> None:
    """VIS6-17: all 28 printed pages said "Project report of fs" and none named its sheet."""
    styles = _styles(table_ods("Project report of fs", "Devices", ("A",), [("x",)], (20.0,)))
    header = re.search(r"<style:header>(.*?)</style:header>", styles)
    assert header is not None
    text = header.group(1)
    assert "Project report of fs · Devices" in text
    assert "<text:page-number" in text
    assert "<text:page-count" not in text  # the count of the whole file, not of the sheet


def test_a_value_that_is_not_given_reads_a_dash_in_the_status_table(flatsat: Path) -> None:
    status = read_status(flatsat)
    sheet = status_sheet(status)
    columns = list(status.columns)
    note = columns.index("Note")
    for row in sheet.rows[1:]:
        for n, cell in enumerate(row):
            if n == note:
                continue
            assert cell is not None and cell.value != "", (columns[n], row[0])
    values = {str(c.value) for row in sheet.rows[1:] for c in row if c is not None}
    assert NO_REGISTER in values or "-" in values
