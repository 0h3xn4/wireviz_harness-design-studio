# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Visual audit 7, batch V7: the printed table sheets (status table, project report, connection
list, ...) keep the text of each cell off its left and right border (VIS7-16, decision D2).

All values are EXAMPLE data."""

from __future__ import annotations

import io
import re
import zipfile

from hds.ods import table_ods
from hds.ods.fit import PADDING_MM, lines, text_mm, word_mm
from hds.ods.table import CELL_PAD_MM, fit_widths, table_sheet

HEADER = ("Harness", "Revision", "Errors")
ROWS = (("W101.yml", "A", "0"), ("W102.yml", "B", "10"))


def _content(data: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return z.read("content.xml").decode("utf-8")


def test_every_cell_style_of_a_table_sheet_has_a_padding() -> None:
    """VIS7-16: printed, every value started on the left grid line ("│A", "│0")."""
    xml = _content(table_ods("EXAMPLE status", "Status", HEADER, ROWS, (30, 20, 15)))
    styles = re.findall(r"<style:table-cell-properties [^>]*/>", xml)
    assert styles
    pad = f'fo:padding-left="{CELL_PAD_MM:g}mm" fo:padding-right="{CELL_PAD_MM:g}mm"'
    for style in styles:
        assert pad in style, style
    assert CELL_PAD_MM >= 1.0


def test_a_column_is_wide_enough_for_its_longest_word_and_the_padding() -> None:
    """VIS7-16: the padding takes room from the text, so the column widens for it."""
    widths = fit_widths(("A",), (("FS-W101-001",),), (5.0,))
    assert widths[0] >= word_mm("FS-W101-001") + 2 * CELL_PAD_MM - 0.05


def test_a_row_is_as_high_as_its_text_wrapped_inside_the_padding() -> None:
    """VIS7-16: a cell whose text just fits the column without padding wraps with it."""
    text = "EXAMPLE cable shop"
    width = text_mm(text) + PADDING_MM + 0.5  # one line without padding, too narrow with it
    assert lines(text, width) == 1
    sheet = table_sheet("EXAMPLE", "Status", ("Maker",), ((text,),), (width,))
    assert sheet.heights[1] > 0  # two lines: the reader is told the height
