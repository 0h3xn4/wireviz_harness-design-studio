# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""One plain table as an `.ods` sheet: a bold heading row, repeated at the top of each printed
page, then one row of text cells for each row of the table. The same table always gives the same
bytes (`hds.ods.odf`). The connection list of a project (`hds.connection_list`) writes it."""

from __future__ import annotations

from collections.abc import Sequence

from hds.ods.odf import Cell, Page, Sheet, Style, Workbook, write_ods
from hds.ods.plan import print_scale

_HEAD = Style(bold=True, background="#dbe5f1", border=True, wrap=True)
_BODY = Style(border=True)  # no wrap, as the plan: a reader sizes the rows


def table_ods(
    title: str,
    sheet: str,
    header: Sequence[str],
    rows: Sequence[Sequence[str]],
    widths: Sequence[float],
) -> bytes:
    """The `.ods` bytes of one sheet named `sheet`: `header`, then `rows` (each as long as the
        header). `widths` are the column widths in mm. It prints on A4 landscape, one page wide (the
    scale of the plan)."""
    n = len(header)
    for k, row in enumerate(rows, start=2):
        if len(row) != n:
            raise ValueError(f"Row {k} has {len(row)} cells; the header has {n}.")
    body: list[tuple[Cell | None, ...]] = [tuple(Cell(h, _HEAD) for h in header)]
    body += [tuple(Cell(v, _BODY) if v else None for v in row) for row in rows]
    page = Page(landscape=True, scale=print_scale(widths), header=title)
    book = Workbook(
        title,
        (Sheet(sheet, tuple(body), tuple(widths), page=page, repeat_rows=(0, 0)),),
    )
    return write_ods(book)
