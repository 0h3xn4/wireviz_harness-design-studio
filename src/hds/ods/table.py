# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""One plain table as an `.ods` sheet: a bold heading row, repeated at the top of each printed
page and kept in view when the sheet scrolls, then one row of text cells for each row of the
table. The body cells wrap: a long cell (a list of harnesses, a title) makes its row taller
instead of being cut at the column edge or printed on a page of its own. The same table always
gives the same bytes (`hds.ods.odf`). The connection list of a project (`hds.connection_list`)
writes one; the project file of `hds.interfaces` writes several sheets of this kind in one file."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

from hds.ods.fit import CELL_PAD_MM, height_mm, lines, word_mm
from hds.ods.odf import Cell, Page, Sheet, Style, Workbook, write_ods
from hds.ods.plan import forget_kept_cells, print_scale

# CELL_PAD_MM: mm between the text of a cell and its left and right border: printed, the text
# sat on the grid line ("│0" read as "10" in a narrow column; visual audit 7 VIS7-16, D2)
_HEAD = Style(bold=True, background="#dbe5f1", border=True, wrap=True, padding_mm=CELL_PAD_MM)
# a reader sizes the rows to the wrapped text; the text of a row of several lines starts at the
# top of each cell (a one-line cell sat at the bottom of a two-line row: VIS6-17)
_BODY = Style(border=True, wrap=True, valign="top", padding_mm=CELL_PAD_MM)


def table_sheet(
    title: str,
    sheet: str,
    header: Sequence[str],
    rows: Sequence[Sequence[str]],
    widths: Sequence[float],
) -> Sheet:
    """One sheet named `sheet`: `header`, then `rows` (each as long as the header). `widths` are
    the column widths in mm; a column narrower than its longest word is widened to it, the room
    taken from the columns with room to spare (`fit_widths`). It prints on A4 landscape, one
    page wide (the scale of the plan), with `title`, the sheet name and the page in the page
    header (VIS6-17: the 28 pages of a report named no sheet). An empty cell keeps its border."""
    n = len(header)
    for k, row in enumerate(rows, start=2):
        if len(row) != n:
            raise ValueError(f"Row {k} has {len(row)} cells; the header has {n}.")
    widths = fit_widths(header, rows, widths)
    body: list[tuple[Cell | None, ...]] = [tuple(Cell(h, _HEAD) for h in header)]
    body += [tuple(Cell(v, _BODY) for v in row) for row in rows]
    page = Page(
        landscape=True, scale=print_scale(widths), header=f"{title} · {sheet}", numbered=True
    )
    heights = [_height(header, widths, bold=True)] + [_height(row, widths) for row in rows]
    return Sheet(
        sheet,
        tuple(body),
        tuple(widths),
        page=page,
        repeat_rows=(0, 0),
        freeze_rows=1,
        heights=tuple(heights),
    )


def fit_widths(
    header: Sequence[str], rows: Sequence[Sequence[str]], widths: Sequence[float]
) -> tuple[float, ...]:
    """The column widths in mm so that no word breaks inside (`hds.ods.fit.word_mm`: a connector
    name such as CAMERA_J2 broke into "CAMERA_J" and "2" in a 20 mm column while the far end
    had 70 mm, VIS6-06). A column narrower than its longest word (of the bold heading or a cell)
    is widened to it; the room is taken from the columns with room to spare beyond their own
    longest word, in proportion to it, so the table keeps its width where it can."""
    pad = 2 * CELL_PAD_MM  # the padding of the cell, left and right (VIS7-16)
    need = [word_mm(h, bold=True) + pad for h in header]
    for row in rows:
        for k, value in enumerate(row):
            if value:
                need[k] = max(need[k], word_mm(value) + pad)
    out = [max(float(w), round(n + 0.05, 1)) for w, n in zip(widths, need, strict=True)]
    extra = sum(out) - sum(widths)
    if extra <= 0:
        return tuple(float(w) for w in widths)
    spare = [max(o - n, 0.0) if o == w else 0.0 for o, w, n in zip(out, widths, need, strict=True)]
    total = sum(spare)
    if total <= 0:
        return tuple(out)
    take = min(extra, total)
    return tuple(round(o - take * s / total, 1) for o, s in zip(out, spare, strict=True))


def _height(row: Sequence[str], widths: Sequence[float], bold: bool = False) -> float:
    """The height in mm of a row whose cells wrap over more than one line (`hds.ods.fit`), or 0
    for a row of one line, which a reader sizes itself."""
    pad = 2 * CELL_PAD_MM  # the padding of the cell takes room from the text (VIS7-16)
    cells = zip(row, widths, strict=False)
    n = max((lines(v, w - pad, bold) for v, w in cells if v), default=1)
    return height_mm(n) if n > 1 else 0


def titled_sheet(sheet: Sheet, line: str) -> Sheet:
    """`sheet` (made with `table_sheet`) with one bold line above its heading row, over all the
    columns: what the table holds, where a reader sees it on the screen and on paper (R171: a
    filtered list must not be taken for the whole). The heading row stays the one repeated on
    each page and kept in view."""
    n = len(sheet.widths)
    title = Cell(line, Style(bold=True, wrap=False, padding_mm=CELL_PAD_MM), span=max(n, 1))
    return replace(
        sheet,
        rows=((title,), *sheet.rows),
        repeat_rows=(1, 1),
        freeze_rows=2,
        heights=(0.0, *sheet.heights),
    )


def empty_noted(sheet: Sheet, line: str) -> Sheet:
    """`sheet` (made with `table_sheet`); when it has no row under its heading, one row over all
    the columns that says so in words (`line`): a bare heading row read as "could not be read"
    (visual audit 8 VIS8-09)."""
    if len(sheet.rows) > 1:
        return sheet
    n = len(sheet.widths)
    note = Cell(line, _BODY, span=max(n, 1))
    return replace(sheet, rows=(*sheet.rows, (note,)), heights=(*sheet.heights, 0.0))


def table_ods(
    title: str,
    sheet: str,
    header: Sequence[str],
    rows: Sequence[Sequence[str]],
    widths: Sequence[float],
) -> bytes:
    """The `.ods` bytes of one sheet (`table_sheet`)."""
    return write_ods(Workbook(title, (table_sheet(title, sheet, header, rows, widths),)))


def forget_kept_texts() -> None:
    """Empty the caches of the texts of cells (their widths, lines and elements, the natural
    sort keys, the cells of a plan). A project report fills them with the texts of a whole
    project, and the Workbench held them, and the memory around them, until it closed (SPD-09:
    0.2 GB after a report of 150 harnesses). They fill again with the next plan; the texts and
    files are the same with or without them."""
    from hds.ods import fit, odf
    from hds.pin_rows import natural_key

    for kept in (fit._units, fit.word_mm, fit.lines, odf._kept_paragraphs, natural_key):
        kept.cache_clear()
    forget_kept_cells()


def tables_ods(title: str, sheets: Sequence[Sheet]) -> bytes:
    """The `.ods` bytes of several sheets (each made with `table_sheet`), in the given order."""
    return write_ods(Workbook(title, tuple(sheets)))
