# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The harness drawing as a PDF for the cable maker (roadmap R91): `export --pdf`.

WireViz 0.4.1 writes no PDF, and a browser prints its HTML page at a scale of its own, often on
two sheets and without the BOM. This module puts WireViz's own outputs on a fixed print sheet:

- page 1: the PNG that WireViz drew of the harness, fitted to the sheet, but never below its
  natural size (or the team limit `pdf_min_text_mm`): a drawing that would be is split over
  several sheets at 100 %, with `drawing sheet n of m` and overlap marks in the margin outside
  the picture, ticks and a tinted band, never a line across its text (VIS4-01, VIS5-03);
- the rows of the WireViz BOM (the rows of `<stem>.bom.tsv`, in WireViz's column order), as a
  table at 8 pt whose columns are at least as wide as their longest word and whose part numbers
  never break (VIS4-04), a quantity of 0 with a unit read as `to fill in` (VIS4-05): under or
  beside the drawing when it fits there (VIS4-25), else on the pages after it, its header
  repeated on each;
- when a connector's factory pigtail leads are spliced to the harness wires (sidecar pigtail and
  pigtail_splice), then a table of those leads (`LEADS_HEAD`): connector, pin, lead colour, the
  harness wire and its colour, so that the bench does not match a lead to a wire by colour
  (HF6-01). It follows the BOM after a gap, on the same page when it fits there, under or
  beside the drawing too; a new page starts only when the next table does not fit (VIS5-04);
- on every page a title frame: the title (WireViz `metadata.title`), the harness (file name and
  sidecar label), the part number, the last revision and its date, the latest version of the
  change register and its date (`Sub-Version`, R110; only when the register has a row), the
  kind and the own fields of its kind (R74), the Git revision of the file, the page (`1 of
  3`), the paper with "Print at 100 % (actual size)", the scale of the drawing and the height
  of the smallest text on the page (VIS6-18; a lower frame on the sheets of a split drawing,
  VIS6-07), and the logo and company of the WireViz `metadata.company` (the local picture of
  the HTML page).

It draws nothing of the harness (CLAUDE.md rule 1): the picture and the rows come from WireViz
(`hds.export.render_files` gets them from `wireviz.parse()`); this module imports no WireViz and
no Graphviz. The writer of the PDF file is `hds.block_outputs.pdf_document`.

    frame, warnings = title_frame(view, yml)
    sheet = write_sheet(path, png, rows, frame, paper="A3", font_pt=14.0)
    sheet.line()    # W101.pdf (A3 landscape, 1 page, drawing at 93 % of its natural size, ...)

The paper is A3 unless chosen (`SHEETS`, A0 to A4), landscape, or portrait for a drawing taller
than wide: A3 is the common sheet of a harness drawing, large enough for the picture and the
table, and most offices print it; a drawing of many wires takes fewer sheets on A1 or A0 (R104
TPL-17). A missing value of the title frame reads `to fill in` (rule 5).

`text_by_paper` gives the smallest text of the picture on each paper, so that the export and the
rule `pdf-text-size` can compare it with the team limit (`plan.json` `pdf_min_text_mm`,
`small_text_warning`); no limit is built in."""

from __future__ import annotations

import io
import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from hds import OUTPUT_NOTICE
from hds.block_outputs import PdfSheet, pdf_document, pdf_string, unprintable
from hds.files import atomic_write_bytes
from hds.pdf_fonts import text_width_pt
from hds.print_sheet import (
    CAIRO_MAX_PX,
    CELL_MM,
    DEFAULT_SHEET,
    GRAPHVIZ_FONT_PT,
    LEAST_TEXT_MM,
    OVERLAP_MM,
    PAD_MM,
    SHEETS,
    TITLE_MM,
    TO_FILL,
    Box,
    Placement,
    SheetLayout,
    TitleFrame,
    drawn_dpi,
    graphviz_shrink,
    last_revision,
    natural_pt,
    place_drawing,
    png_size,
    px_dpi,
    sheets_by_paper,
    small_text_warning,
    smallest_font_pt,
    text_by_paper,
    title_frame,
)
from hds.print_sheet import mm as _mm
from hds.print_sheet import pt as _pt

SUFFIX = ".pdf"

# the layout of the sheet (mm and pt): a frame inside the paper edge, the title frame at its foot
FRAME_LINE_MM = 0.35
CELL_LINE_MM = 0.18
LABEL_PT = 7.0  # the name of a cell
VALUE_PT = 9.0  # the value of a cell
TITLE_PT = 11.0
TABLE_PT = 8.0  # the BOM table
TABLE_MIN_PT = 6.0  # only when the longest words of the columns do not fit side by side
LINE = 1.25  # the line height for a font size
GAP_MM = 6.0  # between the drawing and a BOM table on the same page

INK = "0 0 0"
# the table of spliced pigtail leads after the BOM (HF6-01)
LEADS_HEAD = (
    "Pigtail leads: connector", "Pin", "Lead colour", "Spliced to wire", "Wire colour",
)  # fmt: skip
GREY = "0.45 0.45 0.45"
HEAD_FILL = "0.9 0.9 0.9"
# the overlap of a split drawing (VIS5-03): short ticks in the colour of the marks and a light
# tinted band, both in the margin outside the picture, so that no mark crosses its text
MARK = "0.1 0.35 0.8"
TINT = "0.8 0.88 1"
MARK_GAP_MM = 0.5  # between the picture and a mark
MARK_LEN_MM = 3.0  # the length of a tick and the depth of a band, in the margin
SPLIT_GAP_MM = 5.0  # between the part of the last sheet and a table under it, beyond the ticks

# the columns of the WireViz BOM (`wireviz.wv_bom.bom_list`) that are read by their name: the
# quantity and its unit (VIS4-05), and those that never wrap (VIS4-04): an Id, a quantity, a
# unit and the part numbers (`HEADER_PN`, `HEADER_MPN`, `HEADER_SPN` of WireViz)
QTY, UNIT = "Qty", "Unit"
NO_WRAP = frozenset({"Id", QTY, UNIT, "P/N", "MPN", "SPN"})


# ---- the layout ---------------------------------------------------------------------------------
@dataclass(frozen=True)
class SheetResult:
    """A written PDF: where, on which paper and in which orientation, how many pages, the
    height of the smallest text of each page in mm (`text_mm` the smallest of them), the scale
    of the drawing (1.0 = its natural size) and the number of sheets it is split over."""

    path: Path
    paper: str
    pages: int
    page_text_mm: tuple[float, ...]
    unprintable: str = ""  # characters the embedded fonts (Inter) do not hold (written as `?`)
    # the smallest text of the drawing (page 1, without the title frame) on each paper, in mm
    drawing_by_paper: tuple[tuple[str, float], ...] = ()
    orientation: str = "landscape"
    scale: float = 1.0
    drawing_sheets: int = 1
    across: int = 1
    down: int = 1
    # the number of sheets the drawing takes on each paper, and the team limit it was placed by
    sheets_by_paper: tuple[tuple[str, int], ...] = ()
    min_text_mm: float | None = None
    # how much smaller Graphviz drew the PNG than its natural size (1.0: not), and the pixels
    # per inch of the drawing at 100 % (VAL2-02: no PNG side over 32767 pixels)
    shrink: float = 1.0
    ppi: float = 96.0

    @property
    def text_mm(self) -> float:
        return min(self.page_text_mm)

    @property
    def drawing_mm(self) -> float | None:
        """The smallest text of the drawing on the paper of the PDF, in mm."""
        return dict(self.drawing_by_paper).get(self.paper)

    def drawing(self) -> str:
        """`drawing at 94 % of its natural size` (`on 12 sheets` when it is split)."""
        text = f"drawing at {percent(self.scale)} of its natural size"
        if self.drawing_sheets > 1:
            text += f" on {self.drawing_sheets} sheets"
        return text

    def summary(self) -> str:
        """`A3 landscape, 1 page, drawing at 94 % of its natural size, drawing text 4.6 mm`: the
        text of the drawing as it prints, not the fixed 7 pt of the title frame (VAL2-11)."""
        s = "" if self.pages == 1 else "s"
        drawing = self.drawing_mm
        text = self.text_mm if drawing is None else drawing
        words = "smallest text" if drawing is None else "drawing text"
        return (
            f"{self.paper} {self.orientation}, {self.pages} page{s}, {self.drawing()}, "
            f"{words} {text:.1f} mm"
        )

    def line(self) -> str:
        """`W101.pdf (A3 landscape, 1 page, drawing at 94 % of its natural size, drawing text
        4.6 mm)`."""
        return f"{self.path} ({self.summary()})"


def percent(scale: float) -> str:
    """The scale of a drawing as a percentage: rounded down while it is shrunk, so that a
    drawing below its natural size never reads `100 %`."""
    value = math.floor(scale * 100 + 1e-9) if scale < 1 else round(scale * 100)
    return f"{value} %"


class PageContent:
    """The content stream of one page, in points from the bottom left of the paper."""

    def __init__(self) -> None:
        self.ops: list[bytes] = []

    def text(
        self, x: float, y: float, text: str, size: float, bold: bool = False, colour: str = INK
    ) -> None:
        font = b"/F2" if bold else b"/F1"
        self.ops.append(
            b"BT %s rg %s %.2f Tf %.2f %.2f Td %s Tj ET"
            % (colour.encode(), font, size, x, y, pdf_string(text))
        )

    def rect(
        self, x: float, y: float, w: float, h: float, line: float, fill: str | None = None
    ) -> None:
        if fill is not None:
            self.ops.append(b"%s rg %.2f %.2f %.2f %.2f re f" % (fill.encode(), x, y, w, h))
        self.ops.append(b"%s RG %.2f w %.2f %.2f %.2f %.2f re S" % (INK.encode(), line, x, y, w, h))

    def line(self, x1: float, y1: float, x2: float, y2: float, width: float) -> None:
        self.ops.append(
            b"%s RG %.2f w %.2f %.2f m %.2f %.2f l S" % (GREY.encode(), width, x1, y1, x2, y2)
        )

    def tick(self, x1: float, y1: float, x2: float, y2: float, width: float) -> None:
        """A short solid line in the colour of the marks, in the margin of a split sheet: where
        the part of a neighbour ends."""
        self.ops.append(
            b"q %s RG %.2f w %.2f %.2f m %.2f %.2f l S Q" % (MARK.encode(), width, x1, y1, x2, y2)
        )

    def tint(self, x: float, y: float, w: float, h: float) -> None:
        """A light band in the margin of a split sheet: the part that two sheets share."""
        self.ops.append(b"q %s rg %.2f %.2f %.2f %.2f re f Q" % (TINT.encode(), x, y, w, h))

    def image(self, n: int, x: float, y: float, w: float, h: float) -> None:
        self.ops.append(b"q %.2f 0 0 %.2f %.2f %.2f cm /Im%d Do Q" % (w, h, x, y, n))

    def content(self) -> bytes:
        return b"\n".join(self.ops) + b"\n"


def fit_text(
    text: str, width: float, size: float, low: float, bold: bool = False
) -> tuple[str, float]:
    """`text` at `size` or smaller (not below `low`) to fit `width` pt; cut with `…` when even
    `low` is too wide."""
    w = text_width_pt(text, size, bold)
    if w <= width:
        return text, size
    size = max(low, size * width / w)
    if text_width_pt(text, size, bold) <= width + 1e-6:  # it fits smaller: nothing is cut
        return text, size
    while text and text_width_pt(text + "…", size, bold) > width:
        text = text[:-1]
    return text + "…", size


def _pieces(text: str, commas: bool) -> list[str]:
    """`text` cut after each space (and after each comma when `commas`): the places where a
    line may break. Joined, the pieces give `text` again."""
    pattern = r"(?<=[ ,])" if commas else r"(?<= )"
    return [p for p in re.split(pattern, text) if p]


def _longest_piece(text: str, size: float, bold: bool, commas: bool) -> float:
    return max((text_width_pt(p.strip(), size, bold) for p in _pieces(text, commas)), default=0.0)


def _wrap(
    text: str, width: float, size: float, bold: bool = False, commas: bool = True
) -> list[str]:
    """`text` in lines of at most `width` pt, broken after a space (or a comma when `commas`).
    A piece wider than `width` is cut only when nothing else fits: the table gives each column
    at least its longest piece (VIS4-04), so a part number is never cut on a sheet it fits."""
    lines: list[str] = []
    line = ""
    for piece in _pieces(text, commas):
        candidate = line + piece if line else piece.lstrip()
        if text_width_pt(candidate.rstrip(), size, bold) <= width:
            line = candidate
            continue
        if line.strip():
            lines.append(line.rstrip())
        word = piece.strip()
        while text_width_pt(word, size, bold) > width and len(word) > 1:
            n = len(word)
            while n > 1 and text_width_pt(word[:n], size, bold) > width:
                n -= 1
            lines.append(word[:n])
            word = word[n:]
        line = word + (" " if piece.endswith(" ") else "")
    lines.append(line.rstrip())
    return lines


def draw_frame(
    layout: SheetLayout,
    page: PageContent,
    number: int,
    count: int,
    text_mm: float,
    logo: int = 0,
    sheet: str = "",
    scale: float = 1.0,
    print_text: str | None = None,
    drawing_text: bool = False,
) -> None:
    """The border and the title frame of page `number` of `count`; `logo`: the number of the
    logo picture of the page (/Im1 is /Im`logo`); `sheet`: the sheet of a split drawing that
    the page holds (`drawing sheet 2 of 12`); `print_text`: the value of the print cell, else
    `print_words` of the drawing; `drawing_text`: `text_mm` is the text of the drawing on the
    page (VAL2-11), else the smallest text of the page. The connection overview draws its title
    strip with it too (VIS10-21: one frame on the PDFs of a harness)."""
    f, inner = layout.frame, layout.inner
    page.rect(inner.x, inner.y, inner.w, inner.h, _pt(FRAME_LINE_MM))
    x0 = inner.x + layout.logo_w
    pad = _pt(PAD_MM)
    line = _pt(CELL_LINE_MM)
    page.rect(inner.x, inner.y, inner.w, layout.strip_h, line)
    if layout.logo_w:
        page.rect(inner.x, inner.y, layout.logo_w, layout.strip_h, line)
        _draw_logo(layout, page, pad, logo)
    # the title row at the top of the strip
    ty = inner.y + layout.rows * _pt(CELL_MM)
    page.rect(x0, ty, inner.w - layout.logo_w, _pt(TITLE_MM), line)
    page.text(x0 + pad, ty + _pt(TITLE_MM) - pad - LABEL_PT, "Title", LABEL_PT, colour=GREY)
    title, size = fit_text(f.title, inner.w - layout.logo_w - 2 * pad, TITLE_PT, LABEL_PT, True)
    page.text(x0 + pad, ty + pad, title, size, bold=True)
    where = f"{number} of {count}" + (f" ({sheet})" if sheet else "")
    cells = [*f.cells, ("Page", where), (f"Print: {layout.paper} {layout.orientation}", "")]
    # one wording for the scale: the paper at 100 %, the drawing at its own scale (VIS6-18: "at
    # 100 %" stood beside a result line that said the drawing was at 57 %)
    words = print_words(scale, text_mm, drawing_text) if print_text is None else print_text
    cells[-1] = (cells[-1][0], words)
    for (name, value), (col, row, span) in zip(cells, layout.places, strict=True):
        cx = x0 + col * layout.col_w
        cy = ty - (row + 1) * _pt(CELL_MM)
        width = span * layout.col_w
        page.rect(cx, cy, width, _pt(CELL_MM), line)
        page.text(cx + pad, cy + _pt(CELL_MM) - pad - LABEL_PT, name, LABEL_PT, colour=GREY)
        text, size = fit_text(value, width - 2 * pad, VALUE_PT, LABEL_PT)
        page.text(cx + pad, cy + pad, text, size)
    # the disclaimer inside the frame, right above the title frame (DISCLAIMER.md,
    # R-CREDIT-06): in the margin under the frame, 3 to 6 mm from the edge of the paper, many
    # printers left it out (VIS9-05)
    notice_y = inner.y + layout.strip_h + pad
    page.text(inner.x + pad, notice_y, OUTPUT_NOTICE, LABEL_PT, colour=GREY)


def print_words(scale: float, text_mm: float, drawing_text: bool = False) -> str:
    """The print line of the title frame: `Print at 100 % (actual size) · drawing 57 % ·
    drawing text 2.8 mm` on a page of the drawing (VIS6-18, VAL2-11), `... · smallest text
    2.5 mm` on a page of tables only."""
    words = "drawing text" if drawing_text else "smallest text"
    return f"Print at 100 % (actual size) · drawing {percent(scale)} · {words} {text_mm:.1f} mm"


def _draw_logo(layout: SheetLayout, page: PageContent, pad: float, n: int) -> None:
    f, inner = layout.frame, layout.inner
    x, w = inner.x + pad, layout.logo_w - 2 * pad
    bottom = inner.y + pad
    if f.company:
        text, size = fit_text(f.company, w, VALUE_PT, LABEL_PT)
        page.text(x, bottom, text, size)
        bottom += size * LINE + pad
    if f.logo is not None:
        room_h = inner.y + layout.strip_h - pad - bottom
        scale = min(w / f.logo.width, room_h / f.logo.height)
        lw, lh = f.logo.width * scale, f.logo.height * scale
        page.image(n, x, inner.y + layout.strip_h - pad - lh, lw, lh)


# ---- the BOM table ------------------------------------------------------------------------------
def fill_in_lengths(rows: Sequence[Sequence[str]]) -> list[list[str]]:
    """The BOM `rows` (the header first) for the PDF (VIS4-05): a quantity of 0 with a unit is
    a length that the harness does not give (a cable or wire without `length`, or a part counted
    by it): it reads `to fill in`, as in the plan. The `.bom.tsv` keeps WireViz's 0."""
    out = [list(r) for r in rows]
    if not out:
        return out
    header = out[0]
    if QTY not in header or UNIT not in header:
        return out
    q, u = header.index(QTY), header.index(UNIT)
    for row in out[1:]:
        if len(row) <= max(q, u) or not row[u].strip():
            continue
        try:
            zero = float(row[q]) == 0
        except ValueError:
            continue
        if zero:
            row[q] = TO_FILL
    return out


@dataclass
class _Table:
    """The BOM table laid out for one width: the column widths, the font size, the lines of the
    header and of each row and their heights."""

    widths: list[float]
    size: float
    head: tuple[list[list[str]], float]
    body: list[tuple[list[list[str]], float]]
    # the longest words did not fit side by side even at the smallest size: words and numbers
    # are cut letter by letter ("1.5" over three lines, VAL2-03)
    cut: bool = False

    @property
    def width(self) -> float:
        return sum(self.widths)

    @property
    def rows(self) -> list[tuple[list[list[str]], float]]:
        """The header and all the rows, for a table on one page."""
        return [self.head, *self.body]

    @property
    def height(self) -> float:
        return self.head[1] + sum(h for _, h in self.body)

    def pages(
        self, room_h: float, first_h: float | None = None
    ) -> list[list[tuple[list[list[str]], float]]]:
        """The rows split into pages of `room_h` (the first of `first_h`, the rest of a page
        that holds other tables), the header repeated on each."""
        pages: list[list[tuple[list[list[str]], float]]] = []
        page = [self.head]
        used = self.head[1]
        limit = room_h if first_h is None else first_h
        for lines, h in self.body:
            if used + h > limit and len(page) > 1:
                limit = room_h
                pages.append(page)
                page, used = [self.head], self.head[1]
            page.append((lines, h))
            used += h
        pages.append(page)
        return pages


def _table(rows: Sequence[Sequence[str]], width: float) -> _Table:
    """The BOM table of `rows` (the header first) laid out in `width` pt (VIS4-04): each column
    gets at least its longest word (of the heading and its cells) and its whole cells when they
    fit; the rest of the width goes to the text columns, which wrap at spaces and commas. A part
    number, an MPN, an Id, a quantity and a unit never wrap. The text stays at 8 pt; a long
    table takes more rows and pages. Only when the longest words of all the columns do not fit
    side by side does the text get smaller (down to 6 pt) and, beyond that, a word is cut."""
    header, body = list(rows[0]), [list(r) for r in rows[1:]]
    pad = _pt(PAD_MM)
    n = len(header)
    whole = [header[c] in NO_WRAP for c in range(n)]

    def cell(r: Sequence[str], c: int) -> str:
        return r[c] if c < len(r) else ""

    def measure(size: float) -> tuple[list[float], list[float]]:
        nat, least = [], []
        for c in range(n):
            texts = [cell(r, c) for r in body]
            full = max(
                [text_width_pt(header[c], size, True)] + [text_width_pt(t, size) for t in texts]
            )
            words = [_longest_piece(header[c], size, True, False)] + [
                text_width_pt(t, size) if whole[c] else _longest_piece(t, size, False, True)
                for t in texts
            ]
            extra = 2 * pad + 0.01  # a text that fits does not wrap on a rounding
            nat.append(full + extra)
            least.append(max(words) + extra)
        return nat, least

    size = TABLE_PT
    nat, least = measure(size)
    while sum(least) > width and size > TABLE_MIN_PT:
        size = max(TABLE_MIN_PT, size - 0.5)
        nat, least = measure(size)
    if sum(nat) <= width:
        widths = nat
    elif sum(least) <= width:
        want = [a - b for a, b in zip(nat, least, strict=True)]
        share = (width - sum(least)) / sum(want)
        widths = [b + w * share for b, w in zip(least, want, strict=True)]
    else:  # even the longest words do not fit side by side: they are cut
        widths = [b * width / sum(least) for b in least]
    cut = sum(least) > width + 1e-6
    line_h = size * LINE

    def lines_of(row: Sequence[str], is_head: bool) -> list[list[str]]:
        return [
            _wrap(
                cell(row, c),
                widths[c] - 2 * pad,
                size,
                bold=is_head,
                commas=not is_head and not whole[c],
            )
            if is_head or not whole[c] or text_width_pt(cell(row, c), size) > widths[c] - 2 * pad
            else [cell(row, c)]
            for c in range(n)
        ]

    def height(lines: list[list[str]]) -> float:
        return max(len(x) for x in lines) * line_h + pad

    head = lines_of(header, True)
    rows_out = [(lines, height(lines)) for lines in (lines_of(r, False) for r in body)]
    return _Table(widths, size, (head, height(head)), rows_out, cut)


def _draw_table(
    page: PageContent,
    x: float,
    top: float,
    rows: list[tuple[list[list[str]], float]],
    widths: list[float],
    size: float,
) -> None:
    """The rows of a table (the header first) from the top left corner `x`, `top`."""
    pad = _pt(PAD_MM)
    line_h = size * LINE
    y = top
    total = sum(widths)
    for k, (cells, h) in enumerate(rows):
        y -= h
        page.rect(x, y, total, h, _pt(CELL_LINE_MM), HEAD_FILL if k == 0 else None)
        cx = x
        for c, lines in enumerate(cells):
            if c:
                page.line(cx, y, cx, y + h, _pt(CELL_LINE_MM))
            for i, text in enumerate(lines):
                ty = y + h - pad / 2 - (i + 1) * line_h + (line_h - size) / 2 + size * 0.2
                page.text(cx + pad, ty, text, size, bold=k == 0)
            cx += widths[c]


# ---- the sheet ----------------------------------------------------------------------------------
@dataclass(frozen=True)
class _Built:
    data: bytes
    texts: tuple[float, ...]
    missing: str
    placement: Placement
    scale: float


_Rows = list[tuple[list[list[str]], float]]


def _stack_height(tables: Sequence[_Table]) -> float:
    """The height of tables drawn one under the other, a gap between them (VIS5-04)."""
    return sum(t.height for t in tables) + _pt(GAP_MM) * (len(tables) - 1)


def _draw_stack(page: PageContent, x: float, top: float, tables: Sequence[_Table]) -> float:
    """The tables one under the other from the top left corner `x`, `top`, a gap between
    them; returns the size of their smallest text in pt."""
    for t in tables:
        _draw_table(page, x, top, t.rows, t.widths, t.size)
        top -= t.height + _pt(GAP_MM)
    return min(t.size for t in tables)


def _first_page_tables(
    groups: Sequence[Sequence[Sequence[str]]],
    room: Box,
    nat_w: float,
    nat_h: float,
    scale: float,
    floor: float = 1.0,
) -> tuple[str, float, list[_Table]] | None:
    """Where all the tables of `groups` (the BOM, then the spliced leads; each its rows, the
    header first) go on page 1, one under the other (VIS4-25, VIS5-04): `below` or `beside` the
    drawing, with the scale of the drawing and the tables; None when they fit on neither side.
    The drawing keeps its scale; only a drawing enlarged beyond its natural size gives back
    room, down to 100 %, or down to `floor` when that is lower (VIS6-19: shrink the drawing to
    keep the tables on page 1). A side where a table would cut its words or numbers letter by
    letter is no option (VAL2-03: a quantity "1.5" over three lines reads as 1 or 5): the
    tables then go on the pages after the drawing, at the full width."""
    gap = _pt(GAP_MM)
    least = min(1.0, scale, floor) - 1e-9
    options: list[tuple[float, int, str, list[_Table]]] = []
    below = [_table(g, room.w) for g in groups]
    height = _stack_height(below)
    s = min(scale, (room.h - height - gap) / nat_h)
    if s >= least and height <= room.h and not any(t.cut for t in below):
        options.append((s, 1, "below", below))
    beside = [_table(g, max(1.0, room.w - nat_w * min(1.0, scale) - gap)) for g in groups]
    width = max(t.width for t in beside)
    s = min(scale, (room.w - width - gap) / nat_w, room.h / nat_h)
    if s >= least and _stack_height(beside) <= room.h and not any(t.cut for t in beside):
        options.append((s, 0, "beside", beside))
    if not options:
        return None
    s, _, where, tables = max(options, key=lambda o: (o[0], o[1]))
    return where, s, tables


def _table_pages(
    tables: Sequence[_Table], room_h: float
) -> list[list[tuple[float, _Rows, _Table]]]:
    """The pages after the drawing that hold `tables` (VIS5-04): each table follows the one
    before it on the same page, after a gap, and a new page starts only when it does not fit
    there. A table that fits on one page is never split; a longer one starts on the page when
    its header and a row fit, its header repeated on each page. Each page: the tables on it,
    each with its distance from the top of the room and its rows."""
    gap = _pt(GAP_MM)
    pages: list[list[tuple[float, _Rows, _Table]]] = []
    page: list[tuple[float, _Rows, _Table]] = []
    used = 0.0
    for t in tables:
        top = used + gap if page else 0.0
        first = t.head[1] + (t.body[0][1] if t.body else 0.0)
        whole = t.height <= room_h
        if page and room_h - top < (t.height if whole else first):
            pages.append(page)
            page, top = [], 0.0
        for k, rows in enumerate(t.pages(room_h, room_h - top)):
            if k:
                pages.append(page)
                page, top = [], 0.0
            page.append((top, rows, t))
            used = top + sum(h for _, h in rows)
    if page:
        pages.append(page)
    return pages


_Drawn = tuple[PageContent, tuple[Image.Image, ...], float, str]  # a drawing page


def _first_page(
    picture: Image.Image,
    logo: tuple[Image.Image, ...],
    groups: Sequence[Sequence[Sequence[str]]],
    placement: Placement,
    nat_w: float,
    nat_h: float,
    font_pt: float,
    min_text_mm: float | None = None,
) -> tuple[_Drawn, int, float]:
    """Page 1 of a drawing on one sheet, with as many of the tables `groups` as fit under or
    beside it, all of them else fewer, in their order (VIS4-25, VIS5-04): the page, the number
    of tables on it and the scale of the drawing."""
    room, scale = placement.layout.room, placement.scale
    # all the tables on page 1 when the drawing may shrink to the smallest text the team allows,
    # never under LEAST_TEXT_MM (VIS6-19, D4); else as many as fit at the drawing's own scale
    floor = max(LEAST_TEXT_MM, min_text_mm or 0.0) / _mm(font_pt)
    where = _first_page_tables(groups, room, nat_w, nat_h, scale, floor) if groups else None
    placed = len(groups) if where is not None else 0
    if where is not None:
        scale = where[1]
    else:
        for n in range(len(groups), 0, -1):
            where = _first_page_tables(groups[:n], room, nat_w, nat_h, scale)
            if where is not None:
                placed, scale = n, where[1]
                break
    w, h = nat_w * scale, nat_h * scale
    page = PageContent()
    beside = where is not None and where[0] == "beside"
    x = room.x if beside else room.x + (room.w - w) / 2
    page.image(0, x, room.y + room.h - h, w, h)
    text = _mm(font_pt * scale)
    if where is not None:
        gap = _pt(GAP_MM)
        if beside:
            tx, top = room.x + w + gap, room.y + room.h
        else:
            tx, top = room.x, room.y + room.h - h - gap
        text = min(text, _mm(_draw_stack(page, tx, top, where[2])))
    return (page, (picture, *logo), min(text, _mm(LABEL_PT)), ""), placed, scale


def _under_last_part(
    drawn: list[_Drawn],
    groups: Sequence[Sequence[Sequence[str]]],
    placement: Placement,
    px: float,
) -> int:
    """The tables `groups` under the part of the last sheet of a split drawing, as many as fit
    there in their order (VIS5-04); returns how many. `px`: pixels of the picture per pt."""
    layout = placement.layout
    room, area = layout.room, layout.sheet_room
    _x0, y0, _x1, y1 = placement.boxes[-1]
    top = area.y + area.h - (y1 - y0) / px - _pt(SPLIT_GAP_MM)
    for n in range(len(groups), 0, -1):
        tables = [_table(g, room.w) for g in groups[:n]]
        if _stack_height(tables) <= top - room.y:
            page, images, text, sheet = drawn[-1]
            size = _draw_stack(page, room.x, top, tables)
            drawn[-1] = (page, images, min(text, _mm(size)), sheet)
            return n
    return 0


def _build(
    png: bytes,
    rows: Sequence[Sequence[str]],
    frame: TitleFrame,
    paper: str,
    font_pt: float,
    min_text_mm: float | None,
    leads: Sequence[Sequence[str]] = (),
    natural: tuple[float, float] | None = None,
) -> _Built:
    with Image.open(io.BytesIO(png)) as img:
        img.load()
        # the size that Graphviz laid out (its SVG), also when it drew the PNG smaller (VAL2-02)
        dpi = drawn_dpi(img.size, img.info.get("dpi"), natural)
        rgba = img.convert("RGBA")
    picture = Image.alpha_composite(Image.new("RGBA", rgba.size, (255, 255, 255, 255)), rgba)
    picture = picture.convert("RGB")
    nat_w, nat_h = natural_pt(picture.size, dpi)  # in pt
    placement = place_drawing(paper, frame, picture.size, dpi, font_pt, min_text_mm)
    layout = placement.layout
    room = layout.room
    frame_mm = _mm(LABEL_PT)
    bom_rows = fill_in_lengths(rows) if rows and rows[0] else []
    # the tables after the drawing: the BOM, then the spliced leads (HF6-01)
    groups: list[list[list[str]]] = [bom_rows] if bom_rows else []
    if leads:
        groups.append([list(LEADS_HEAD), *(list(r) for r in leads)])
    logo = (frame.logo,) if frame.logo is not None else ()
    if not placement.split:
        first, placed, scale = _first_page(
            picture, logo, groups, placement, nat_w, nat_h, font_pt, min_text_mm
        )
        drawn = [first]
    else:
        scale = placement.scale
        drawn = _split_pages(picture, nat_w, placement, frame_mm, logo)
        placed = _under_last_part(drawn, groups, placement, picture.size[0] / nat_w)
    # the pages of the tables that are on no drawing page, one after the other (VIS5-04)
    rest = [_table(g, room.w) for g in groups[placed:]]
    table_pages = _table_pages(rest, room.h) if rest else []
    count = len(drawn) + len(table_pages)
    texts = [t for _, _, t, _ in drawn] + [
        min([frame_mm, *(_mm(t.size) for _, _, t in on_page)]) for on_page in table_pages
    ]
    sheets = []
    drawing_mm = _mm(font_pt * scale)  # the text of the drawing as it prints (VAL2-11)
    for n, (page, images, _text, sheet) in enumerate(drawn, start=1):
        draw_frame(
            layout,
            page,
            n,
            count,
            drawing_mm,
            logo=len(images) - len(logo),
            sheet=sheet,
            scale=scale,
            drawing_text=True,
        )
        sheets.append(PdfSheet(layout.width, layout.height, page.content(), images))
    for n, on_page in enumerate(table_pages, start=len(drawn) + 1):
        page = PageContent()
        for down, page_rows, t in on_page:
            _draw_table(page, room.x, room.y + room.h - down, page_rows, t.widths, t.size)
        draw_frame(layout, page, n, count, texts[n - 1], logo=0, scale=scale)
        sheets.append(PdfSheet(layout.width, layout.height, page.content(), logo))
    all_text = " ".join([frame.title, frame.company, *(v for c in frame.cells for v in c)])
    all_text += " " + " ".join(" ".join(r) for r in (*rows, *leads))
    title = f"{frame.name}: {frame.title}" if frame.title != TO_FILL else frame.name
    return _Built(
        pdf_document(sheets, title), tuple(texts), unprintable(all_text), placement, scale
    )


def _split_pages(
    picture: Image.Image,
    nat_w: float,
    placement: Placement,
    frame_mm: float,
    logo: tuple[Image.Image, ...],
) -> list[_Drawn]:
    """The pages of a drawing split over several sheets at its natural size (VIS4-01): each
    sheet its part of the picture at the top left of its room, two lines above it that name the
    sheet and its neighbours, and the overlap marks in the margin around the part (VIS5-03): on
    each side that has a neighbour, a light tinted band beside the picture over the band that
    both sheets hold, and a short tick at both ends where the part of the neighbour ends. No
    mark is drawn on the picture, so none can strike through its text."""
    layout = placement.layout
    area, room = layout.sheet_room, layout.room
    px = picture.size[0] / nat_w  # pixels per pt
    across, down, n = placement.across, placement.down, placement.sheets
    boxes = placement.boxes
    mark = _pt(CELL_LINE_MM) * 2
    near_gap, depth = _pt(MARK_GAP_MM), _pt(MARK_LEN_MM)
    pages = []
    for k, (x0, y0, x1, y1) in enumerate(boxes):
        r, c = divmod(k, across)
        w, h = (x1 - x0) / px, (y1 - y0) / px
        left, top = area.x, area.y + area.h
        right, bottom = left + w, top - h
        page = PageContent()
        page.image(0, left, bottom, w, h)
        near: list[str] = []
        for name, dr, dc in (("left", 0, -1), ("right", 0, 1), ("above", -1, 0), ("below", 1, 0)):
            if not (0 <= r + dr < down and 0 <= c + dc < across):
                continue
            m = (r + dr) * across + (c + dc)
            near.append(f"sheet {m + 1} ({name})")
            nx0, ny0, nx1, ny1 = boxes[m]
            if dc:  # in the margins above and below the part
                x = left + ((nx1 if dc < 0 else nx0) - x0) / px
                a, b = (left, x) if dc < 0 else (x, right)
                for y in (top + near_gap, bottom - near_gap - depth):
                    page.tint(a, y, b - a, depth)
                    page.tick(x, y, x, y + depth, mark)
            else:  # in the margins left and right of the part
                y = top - ((ny1 if dr < 0 else ny0) - y0) / px
                a, b = (y, top) if dr < 0 else (bottom, y)
                for x in (left - near_gap - depth, right + near_gap):
                    page.tint(x, a, depth, b - a)
                    page.tick(x, y, x + depth, y, mark)
        heads = [
            (
                f"Drawing sheet {k + 1} of {n}: row {r + 1} of {down}, column {c + 1} of "
                f"{across}, at 100 % of its natural size",
                True,
            ),
            (
                f"Next to it: {', '.join(near)}. Put the edge of each part on the blue ticks of "
                f"its neighbour ({OVERLAP_MM:g} mm overlap, tinted).",
                False,
            ),
        ]
        sizes = []
        for i, (text, bold) in enumerate(heads):
            line, size = fit_text(text, room.w, VALUE_PT, LABEL_PT, bold)
            page.text(room.x, room.y + room.h - (i + 1) * VALUE_PT * LINE, line, size, bold)
            sizes.append(size)
        text_mm = min(placement.text_mm, frame_mm, *(_mm(z) for z in sizes))
        part = picture.crop((x0, y0, x1, y1))
        pages.append((page, (part, *logo), text_mm, f"drawing sheet {k + 1} of {n}"))
    return pages


def sheet_pdf(
    png: bytes,
    rows: Sequence[Sequence[str]],
    frame: TitleFrame,
    paper: str = DEFAULT_SHEET,
    font_pt: float = GRAPHVIZ_FONT_PT,
    leads: Sequence[Sequence[str]] = (),
    min_text_mm: float | None = None,
    natural: tuple[float, float] | None = None,
) -> tuple[bytes, tuple[float, ...], str]:
    """The PDF of the harness: the WireViz `png` on the sheet (`place_drawing`: portrait for a
    drawing taller than wide; split over several sheets at its natural size rather than shrunk
    below it, or below the team limit `min_text_mm`), then the BOM `rows` (the header first)
    and the table of the spliced pigtail `leads` (HF6-01), one after the other: under or beside
    the drawing when they fit there, else on the pages after it, a new page only when the next
    table does not fit (VIS5-04); with the title `frame` on each page. `font_pt` is the
    smallest font of the picture (`smallest_font_pt`). `natural`: the size in pt of the SVG of
    the same drawing (`svg_size_pt`); it gives the natural size when Graphviz drew the PNG
    smaller than its resolution says (VAL2-02). Returns the bytes, the smallest text of each
    page in mm and the characters that the embedded fonts (Inter) do not hold. The same input gives
    the same bytes."""
    built = _build(png, rows, frame, paper, font_pt, min_text_mm, leads, natural)
    return built.data, built.texts, built.missing


def write_sheet(
    path: str | Path,
    png: bytes,
    rows: Sequence[Sequence[str]],
    frame: TitleFrame,
    paper: str = DEFAULT_SHEET,
    font_pt: float = GRAPHVIZ_FONT_PT,
    leads: Sequence[Sequence[str]] = (),
    min_text_mm: float | None = None,
    natural: tuple[float, float] | None = None,
) -> SheetResult:
    """Write the PDF of `sheet_pdf` to `path`."""
    path = Path(path)
    built = _build(png, rows, frame, paper, font_pt, min_text_mm, leads, natural)
    atomic_write_bytes(path, built.data, backup=False)
    size, png_dpi = png_size(png)
    dpi = drawn_dpi(size, png_dpi, natural)
    texts = text_by_paper(size, dpi, font_pt, frame, min_text_mm)
    # the paper of the PDF: the drawing as it is printed, also when it shrank to keep the tables
    # on page 1 (VIS6-19)
    texts[paper] = _mm(font_pt * built.scale)
    by_paper = tuple(texts.items())
    sheets = tuple(sheets_by_paper(size, dpi, font_pt, frame, min_text_mm).items())
    p = built.placement
    return SheetResult(
        path,
        paper,
        len(built.texts),
        built.texts,
        built.missing,
        by_paper,
        orientation=p.layout.orientation,
        scale=built.scale,
        drawing_sheets=p.sheets,
        across=p.across,
        down=p.down,
        sheets_by_paper=sheets,
        min_text_mm=min_text_mm,
        shrink=graphviz_shrink(png_dpi, dpi),
        ppi=px_dpi(dpi),
    )


def split_note(result: SheetResult) -> str | None:
    """The note on a drawing split over several sheets (VIS4-01), else None: why, how many
    sheets, and the paper that takes it on fewer."""
    if result.drawing_sheets <= 1:
        return None
    why = (
        f"below the team limit of {result.min_text_mm:g} mm (plan.json pdf_min_text_mm)"
        if result.min_text_mm is not None
        else "below its natural size"
    )
    counts = dict(result.sheets_by_paper)
    larger = [p for p in SHEETS if SHEETS[p][0] > SHEETS[result.paper][0] and p in counts]
    one = [p for p in larger if counts[p] == 1]
    if one:
        hint = f" {one[-1]} takes it on one sheet."
    elif larger:
        hint = f" {larger[0]} takes it on {counts[larger[0]]} sheets."
    else:
        hint = ""
    return (
        f"{result.path.name}: on one {result.paper} sheet the drawing would print {why}, so it "
        f"is split over {result.drawing_sheets} sheets ({result.across} across, {result.down} "
        f"down) at {percent(result.scale)} of its natural size; lay the edge of each part on the "
        f"blue ticks in the margin of its neighbour ({OVERLAP_MM:g} mm overlap, tinted).{hint}"
    )


def coarse_warning(result: SheetResult) -> str | None:
    """The warning when Graphviz drew the PNG of the drawing smaller than its natural size (it
    makes no PNG side over 32767 pixels, VAL2-02), else None: the PDF still prints the drawing
    at its true scale, but with fewer dots per inch."""
    if result.shrink >= 1.0:
        return None
    return (
        f"{result.path.name}: Graphviz drew the picture of this harness at "
        f"{percent(result.shrink)} of its size (it makes no PNG over {CAIRO_MAX_PX} pixels). The "
        f"PDF prints the drawing at its true size, but coarse ({result.ppi:.0f} dots per inch): "
        "for sharp text print the SVG, or split the harness."
    )


def unprintable_warning(result: SheetResult) -> str | None:
    """A warning when the PDF wrote characters as `?`, else None."""
    if not result.unprintable:
        return None
    return (
        f"{result.path.name}: the characters {' '.join(result.unprintable)} are not in the fonts "
        "of the PDF and are printed as ?. Check the drawing and the BOM in the SVG or HTML."
    )


__all__ = [
    "DEFAULT_SHEET",
    "GRAPHVIZ_FONT_PT",
    "LEADS_HEAD",
    "PageContent",
    "SHEETS",
    "SUFFIX",
    "SheetResult",
    "TitleFrame",
    "last_revision",
    "png_size",
    "coarse_warning",
    "draw_frame",
    "fill_in_lengths",
    "fit_text",
    "percent",
    "sheet_pdf",
    "small_text_warning",
    "smallest_font_pt",
    "split_note",
    "text_by_paper",
    "title_frame",
    "unprintable_warning",
    "write_sheet",
]
