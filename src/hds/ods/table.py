# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""One plain table as an `.ods` sheet: a bold heading row, repeated at the top of each printed
page, then one row of text cells for each row of the table. The same table always gives the same
bytes (`hds.ods.odf`). The connection list of a project (`hds.connection_list`) writes one; the
project file of `hds.interfaces` writes several sheets of this kind in one file."""

from __future__ import annotations

from collections.abc import Sequence

from hds.ods.odf import Cell, Page, Sheet, Style, Workbook, write_ods
from hds.ods.plan import print_scale

_HEAD = Style(bold=True, background="#dbe5f1", border=True, wrap=True)
_BODY = Style(border=True)  # no wrap, as the plan: a reader sizes the rows


def table_sheet(
    title: str,
    sheet: str,
    header: Sequence[str],
    rows: Sequence[Sequence[str]],
    widths: Sequence[float],
) -> Sheet:
    """One sheet named `sheet`: `header`, then `rows` (each as long as the header). `widths` are
    the column widths in mm. It prints on A4 landscape, one page wide (the scale of the plan),
    with `title` in the page header."""
    n = len(header)
    for k, row in enumerate(rows, start=2):
        if len(row) != n:
            raise ValueError(f"Row {k} has {len(row)} cells; the header has {n}.")
    body: list[tuple[Cell | None, ...]] = [tuple(Cell(h, _HEAD) for h in header)]
    body += [tuple(Cell(v, _BODY) if v else None for v in row) for row in rows]
    page = Page(landscape=True, scale=print_scale(widths), header=title)
    return Sheet(sheet, tuple(body), tuple(widths), page=page, repeat_rows=(0, 0))


def table_ods(
    title: str,
    sheet: str,
    header: Sequence[str],
    rows: Sequence[Sequence[str]],
    widths: Sequence[float],
) -> bytes:
    """The `.ods` bytes of one sheet (`table_sheet`)."""
    return write_ods(Workbook(title, (table_sheet(title, sheet, header, rows, widths),)))


def tables_ods(title: str, sheets: Sequence[Sheet]) -> bytes:
    """The `.ods` bytes of several sheets (each made with `table_sheet`), in the given order."""
    return write_ods(Workbook(title, tuple(sheets)))
