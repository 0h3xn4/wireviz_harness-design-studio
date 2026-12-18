# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A plain table sheet (`hds.ods.table`, VIS3-09): its body cells wrap, so that a long cell (the
*Built by* and *Test results* of the trace matrix, a long title) grows its row instead of being
cut at the column edge or printed on an extra page, and its heading row stays in view when the
sheet scrolls. The values stay as they are.

All values are EXAMPLE data, not a real design."""

from __future__ import annotations

import io
import re
import zipfile

import pytest

from hds.ods import fit, table_ods, table_sheet, tables_ods
from hds.ods.odf import Cell, Sheet, Workbook, write_ods

LONG = "W101 (built), W102 (built), W103 (built), W104 (not built yet), W105 (built)"


def entry(data: bytes, name: str) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return z.read(name).decode("utf-8")


def names(data: bytes) -> list[str]:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return z.namelist()


def cell_styles(content: str) -> dict[str, str]:
    """Each automatic cell style name -> its properties."""
    return dict(
        re.findall(
            r'<style:style style:name="(ce\d+)" style:family="table-cell"[^>]*>(.*?)</style:style>',
            content,
        )
    )


def test_body_cells_wrap_and_keep_their_value() -> None:
    data = table_ods("Trace (EXAMPLE)", "Trace", ("Item", "Built by"), [("OBC", LONG)], (30, 40))
    content = entry(data, "content.xml")
    styles = cell_styles(content)
    used = re.findall(
        r'<table:table-cell table:style-name="(ce\d+)"[^>]*>(.*?)</table:table-cell>', content
    )
    body = [(s, v) for s, v in used if "OBC" in v or "W101" in v]
    assert len(body) == 2
    assert all('fo:wrap-option="wrap"' in styles[s] for s, _ in body)
    assert any(LONG in v for _, v in body)


def test_the_heading_row_is_frozen_on_each_table_sheet() -> None:
    first = table_sheet("t", "Trace", ("A", "B"), [("1", "2")], (20, 20))
    second = table_sheet("t", "Connections", ("A",), [("1",)], (20,))
    data = tables_ods("t", [first, second])
    assert names(data) == [
        "mimetype",
        "META-INF/manifest.xml",
        "meta.xml",
        "styles.xml",
        "content.xml",
        "settings.xml",
    ]
    assert 'manifest:full-path="settings.xml"' in entry(data, "META-INF/manifest.xml")
    settings = entry(data, "settings.xml")
    for sheet in ("Trace", "Connections"):
        block = re.search(
            rf'<config:config-item-map-entry config:name="{sheet}">(.*?)'
            r"</config:config-item-map-entry>",
            settings,
        )
        assert block, sheet
        items = dict(re.findall(r'config:name="(\w+)" config:type="\w+">(\d+)<', block.group(1)))
        assert items["VerticalSplitMode"] == "2"  # frozen
        assert items["VerticalSplitPosition"] == "1"  # below row 1
        assert items["PositionBottom"] == "1"
        assert items["HorizontalSplitMode"] == "0"


def test_a_book_without_frozen_rows_has_no_settings() -> None:
    data = write_ods(Workbook("t", (Sheet("S", ((Cell("x"),),)),)))
    assert "settings.xml" not in names(data)
    assert "settings.xml" not in entry(data, "META-INF/manifest.xml")


def test_frozen_rows_are_checked() -> None:
    with pytest.raises(ValueError, match="frozen"):
        write_ods(Workbook("t", (Sheet("S", ((Cell("x"),),), freeze_rows=2),)))


def test_a_table_without_rows_keeps_its_frozen_heading() -> None:
    data = table_ods("t", "Trace", ("A", "B"), [], (20, 20))
    assert 'config:name="Trace"' in entry(data, "settings.xml")


def row_heights(content: str) -> list[str]:
    """The height of each row of the first sheet ("" for a row the reader sizes)."""
    styles = dict(
        re.findall(
            r'style:name="(ro\d+)" style:family="table-row"><style:table-row-properties '
            r'[^>]*?style:row-height="([\d.]+mm)"',
            content,
        )
    )
    rows = re.findall(r"<table:table-row(?: table:style-name=\"(ro\d+)\")?>", content)
    return [styles.get(r, "") for r in rows]


def test_a_row_that_wraps_gets_the_height_of_its_lines() -> None:
    """A reader sizes only the sheet it shows first; the others (a report has a dozen) would
    print a long cell over the rows below it, so a row that wraps carries its height."""
    rows = [("REQ-1", "short"), ("REQ-2", LONG), ("REQ-3", f"{LONG}\\n{LONG}".replace("\\n", "\n"))]
    data = table_ods("t", "Trace", ("Requirement", "Built by"), rows, (30, 40))
    heights = row_heights(entry(data, "content.xml"))
    assert heights[0] == "" and heights[1] == ""  # the heading and a short row: one line
    two, three = float(heights[2][:-2]), float(heights[3][:-2])
    assert two >= fit.height_mm(3)  # LONG takes three lines or more in 40 mm
    assert three >= 2 * two - fit.FIRST_LINE_MM


def test_lines_of_a_cell() -> None:
    assert fit.lines("", 30) == 1
    assert fit.lines("W101", 30) == 1
    assert fit.lines("a\nb", 30) == 2
    assert fit.lines("ICD-FS-ADCS (EXAMPLE)", 26) == 2  # breaks at the space
    assert fit.lines("X" * 60, 20) >= 5  # a long word breaks anywhere
    assert fit.lines("The PCDU supplies each unit from a switched", 80) == 1
    assert fit.text_mm("W", bold=True) > fit.text_mm("W") > fit.text_mm("i")
    assert fit.height_mm(1) == fit.FIRST_LINE_MM and fit.height_mm(3) > fit.height_mm(2)


def test_a_bad_row_height_is_refused() -> None:
    with pytest.raises(ValueError, match="height"):
        write_ods(Workbook("t", (Sheet("S", ((Cell("x"),),), heights=(-1.0,)),)))
