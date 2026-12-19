# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The 5.3 plan sheets print readably in LibreOffice (visual audit 4, batch Y2: R-VISF-02,
R-VISF-11, R-VISF-12, R-VISF-13, R-VISF-17).

- VIS4-02: no formula in the heading rows that print on every page (LibreOffice shows 0 for it):
  H8 of the harness sheet is the title as text, and LibreOffice itself reads it so.
- VIS4-11: the cover is one A4 portrait page wide at 100 %, its title wraps over the page width
  and its value column is as wide as its longest value.
- VIS4-12: the harness sheet: each column as wide as the longest word of its headings, a colour
  on one line, a text with a value to its right wraps and its row has the height.
- VIS4-13: the Where cells of *Start here* wrap and their rows have the height.
- VIS4-17: column A of a CON sheet as wide as its longest label, the pin count left aligned.

The data is the flatsat example (`src/hds/examples/flatsat`, EXAMPLE values)."""

from __future__ import annotations

import csv
import io
import os
import re
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest

from hds.adapter import HarnessView, load_harness
from hds.ods.fit import PADDING_MM, height_mm, lines, text_mm, word_mm
from hds.ods.layout53 import COVER, HARNESS_HEADING, LAST_UPDATE, PORTRAIT_WIDTH_MM, TITLE
from hds.ods.odf import Cell, Sheet, Workbook, parse_address, write_ods
from hds.ods.plan import START, plan_bytes, plan_workbook

FLATSAT = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples" / "flatsat"
HARNESSES = sorted(p.stem for p in FLATSAT.glob("W*.yml"))


def flatsat(name: str, config: bool = True) -> HarnessView:
    return load_harness(FLATSAT / f"{name}.yml", None, FLATSAT / "config" if config else None)


def sheet(book: Workbook, name: str) -> Sheet:
    return next(s for s in book.sheets if s.name == name)


def at(sh: Sheet, address: str) -> Cell | None:
    r, c = parse_address(address)
    row = sh.rows[r] if r < len(sh.rows) else ()
    return row[c] if c < len(row) else None


def height(sh: Sheet, r: int) -> float:
    return sh.heights[r] if r < len(sh.heights) else 0


# ---- VIS4-02: H8 and the heading rows -----------------------------------------------------------


@pytest.mark.parametrize("name", HARNESSES)
def test_no_formula_stands_in_the_heading_rows_of_a_plan(name: str) -> None:
    for sh in plan_workbook(flatsat(name)).sheets:
        if sh.repeat_rows is None:
            continue
        first, last = sh.repeat_rows
        for r in range(first, min(last + 1, len(sh.rows))):
            for c, cell in enumerate(sh.rows[r]):
                assert cell is None or not cell.formula, (sh.name, r + 1, c + 1, cell)


def test_h8_is_the_title_as_text() -> None:
    book = plan_workbook(flatsat("W104"))
    h8 = at(book.sheets[2], "H8")
    assert h8 is not None and h8.formula == "" and h8.style == TITLE
    assert h8.value == (
        "Harness W104 CAN bus: OBC to PCDU to ADCS (daisy chain) (EXAMPLE)-W104: "
        "ADCS_J2 + OBC_J2 <–> PCDU_J5 + PCDU_J6"
    )


def test_the_writer_refuses_a_formula_in_the_heading_rows() -> None:
    rows = ((Cell("Title"),), (Cell("x", formula='"x"'),), (Cell(1),))
    with pytest.raises(ValueError, match="B2|A2"):
        write_ods(Workbook("t", (Sheet("S", rows, repeat_rows=(0, 1)),)))
    write_ods(Workbook("t", (Sheet("S", rows, repeat_rows=(0, 0)),)))  # below them it may


SOFFICE = shutil.which("soffice") or shutil.which("libreoffice")


@pytest.mark.skipif(SOFFICE is None, reason="LibreOffice (soffice) is not installed here")
def test_libreoffice_shows_the_title_in_h8(tmp_path: Path) -> None:
    """VIS4-02 as the person sees it: LibreOffice calculates the plan and writes sheet 3 (the
    harness sheet) as CSV; H8 is the title, not 0."""
    assert SOFFICE is not None
    plan = tmp_path / "W104.ods"
    plan.write_bytes(plan_bytes(flatsat("W104")))
    out = tmp_path / "csv"
    profile = (tmp_path / "profile").as_uri()  # its own profile: no lock with another run
    subprocess.run(
        [SOFFICE, f"-env:UserInstallation={profile}", "--headless", "--convert-to",
         "csv:Text - txt - csv (StarCalc):44,34,76,1,,0,false,true,false,false,false,3",
         str(plan), "--outdir", str(out)],
        check=True, capture_output=True, timeout=300, env={**os.environ, "HOME": str(tmp_path)},
    )  # fmt: skip
    found = list(out.glob("*.csv"))
    assert len(found) == 1, found
    rows = list(csv.reader(io.StringIO(found[0].read_text(encoding="utf-8"))))
    assert rows[7][7] == (
        "Harness W104 CAN bus: OBC to PCDU to ADCS (daisy chain) (EXAMPLE)-W104: "
        "ADCS_J2 + OBC_J2 <–> PCDU_J5 + PCDU_J6"
    )


# ---- VIS4-11: the cover -------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["W101", "W104"])
def test_the_cover_is_one_portrait_page_wide_and_its_title_wraps(name: str) -> None:
    cover = sheet(plan_workbook(flatsat(name)), COVER)
    assert sum(cover.widths) <= PORTRAIT_WIDTH_MM
    assert cover.page.scale == 100 and not cover.page.landscape
    title = at(cover, "A17")
    assert title is not None and title.span == 6 and title.style.wrap
    assert isinstance(title.value, str)
    n = lines(title.value, sum(cover.widths), bold=True, size_pt=20)
    if n > 1:
        assert height(cover, 16) >= height_mm(n, 20)
    for r, row in enumerate(cover.rows):  # every value fits its column or wraps with a height
        value = row[5] if len(row) > 5 else None
        if value is None or value.value == "":
            continue
        assert value.style.wrap
        k = lines(str(value.value), cover.widths[5])
        assert k == 1 or height(cover, r) >= height_mm(k), (r + 1, value.value)


def test_the_value_column_of_the_cover_is_as_wide_as_its_longest_value() -> None:
    cover = sheet(plan_workbook(flatsat("W104")), COVER)
    values = [str(row[5].value) for row in cover.rows if len(row) > 5 and row[5] is not None]
    assert "Released for flatsat integration (EXAMPLE)" in values
    assert cover.widths[5] >= max(text_mm(v) for v in values) + PADDING_MM
    contact = at(cover, "D37")
    assert contact is not None and contact.span == 3 and contact.style.wrap


# ---- VIS4-12: the harness sheet -----------------------------------------------------------------


def test_no_heading_of_the_harness_sheet_breaks_inside_a_word() -> None:
    sh = plan_workbook(flatsat("W104")).sheets[2]
    heads = 0
    for row in sh.rows:
        for c, cell in enumerate(row):
            if cell is not None and cell.style.background == "#9bc2e6":  # a column heading
                heads += 1
                assert word_mm(str(cell.value), bold=True) <= sh.widths[c], cell.value
    assert heads > 30


def test_a_colour_of_the_harness_sheet_stays_on_one_line() -> None:
    sh = plan_workbook(flatsat("W104")).sheets[2]
    seen = set()
    for row in sh.rows[HARNESS_HEADING[1] + 1 :]:
        for c, cell in enumerate(row):
            if cell is not None and re.fullmatch(r"[A-Z][a-z]+ \([A-Z]{2}\)", str(cell.value)):
                assert lines(str(cell.value), sh.widths[c]) == 1, cell.value
                seen.add(cell.value)
    assert {"Brown (BN)", "Blue (BU)", "Black (BK)"} <= seen


def test_a_cut_text_of_the_harness_sheet_wraps_and_its_row_has_the_height() -> None:
    sh = plan_workbook(flatsat("W104")).sheets[2]
    tall = 0
    for r, row in enumerate(sh.rows):
        if r <= HARNESS_HEADING[1]:
            continue
        for c, cell in enumerate(row):
            if cell is None or not isinstance(cell.value, str) or not cell.value:
                continue
            right = row[c + 1] if c + 1 < len(row) else None
            if right is not None and right.value != "":
                assert cell.style.wrap, (r + 1, c + 1, cell.value)
            if cell.style.wrap:
                n = lines(cell.value, sh.widths[c], cell.style.bold)
                if n > 1:
                    tall += 1
                    assert height(sh, r) >= height_mm(n), (r + 1, cell.value)
    assert tall  # "Micro-D 9 socket connector ..." and "C2 shield, twisted TP1" take two lines
    content = zipfile.ZipFile(io.BytesIO(write_ods(Workbook("t", (sh,))))).read("content.xml")
    assert b'style:use-optimal-row-height="false"' in content


# ---- VIS4-13: Start here ------------------------------------------------------------------------


def test_the_where_cells_of_start_here_wrap_and_have_the_height() -> None:
    start = sheet(plan_workbook(flatsat("W104", config=False)), START)
    longest = 0
    for r, row in enumerate(start.rows):
        where = row[2] if len(row) > 2 else None
        if r < 2 or where is None or not where.value:
            continue
        assert where.style.wrap, where.value
        n = lines(str(where.value), start.widths[2])
        longest = max(longest, n)
        assert n == 1 or height(start, r) >= height_mm(n), (r + 1, where.value)
    assert longest > 1  # without the config, Not checked names many files


# ---- VIS4-17: the CON sheets --------------------------------------------------------------------


def test_column_a_of_a_con_sheet_fits_its_labels_and_the_pin_count_is_left_aligned() -> None:
    book = plan_workbook(flatsat("W104"))
    cons = [s for s in book.sheets if s.name.startswith("CON_")]
    assert cons
    for con in cons:
        labels = [str(row[0].value) for row in con.rows[:16] if row and row[0] is not None]
        assert LAST_UPDATE in labels and "Connector Name/Part Number" in labels
        assert con.widths[0] >= max(text_mm(t, bold=True) for t in labels) + PADDING_MM
        count = at(con, "B7")
        assert count is not None and isinstance(count.value, int)
        assert count.style.align == "start"
