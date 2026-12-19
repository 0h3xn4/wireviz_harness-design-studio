# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The harness drawing as a PDF for the cable maker (roadmap R91): `export --pdf`.

WireViz 0.4.1 writes no PDF, and a browser prints its HTML page at a scale of its own, often on
two sheets and without the BOM. This module puts WireViz's own outputs on a fixed print sheet:

- page 1: the PNG that WireViz drew of the harness, fitted to the sheet;
- the pages after it: the rows of the WireViz BOM (the rows of `<stem>.bom.tsv`, in WireViz's
  column order), as a table that repeats its header on each page;
- on every page a title frame: the title (WireViz `metadata.title`), the harness (file name and
  sidecar label), the part number, the last revision and its date, the kind and the own fields of
  its kind (R74), the Git revision of the file, the page (`1 of 3`), the paper with "print at
  100 %" and the height of the smallest text on the page, and the logo and company of the
  WireViz `metadata.company` (the local picture of the HTML page).

It draws nothing of the harness (CLAUDE.md rule 1): the picture and the rows come from WireViz
(`hds.export.render_files` gets them from `wireviz.parse()`); this module imports no WireViz and
no Graphviz. The writer of the PDF file is `hds.block_outputs.pdf_document`.

    frame, warnings = title_frame(view, yml)
    sheet = write_sheet(path, png, rows, frame, paper="A3", font_pt=14.0)
    sheet.pages, sheet.text_mm      # 3 pages, smallest text 2.1 mm

The paper is landscape, A3 unless chosen (`SHEETS`): A3 is the common sheet of a harness
drawing, large enough for the picture and the table, and most offices print it. A missing value
of the title frame reads `to fill in` (rule 5)."""

from __future__ import annotations

import io
import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from PIL import Image, UnidentifiedImageError

from hds.block_outputs import PdfSheet, pdf_document, pdf_string, text_width_pt, unprintable
from hds.files import atomic_write_bytes
from hds.git_show import git_revision
from hds.vocabulary import field_text

if TYPE_CHECKING:
    from hds.adapter import HarnessView

SHEETS: dict[str, tuple[float, float]] = {
    "A2": (594.0, 420.0),
    "A3": (420.0, 297.0),
    "A4": (297.0, 210.0),
}  # mm, landscape
DEFAULT_SHEET = "A3"
TO_FILL = "to fill in"
SUFFIX = ".pdf"

# Graphviz draws a text at 14 pt when nothing sets its size, and WireViz sets none; a `tweak` of
# the harness may (`smallest_font_pt` reads the graph).
GRAPHVIZ_FONT_PT = 14.0
GRAPHVIZ_DPI = 96.0  # the PNG of Graphviz, when the file names no resolution of its own
MAX_ENLARGE = 2.0  # a small picture grows to at most twice its size: a PNG gets blurred

# the layout of the sheet (mm and pt): a frame inside the paper edge, the title frame at its foot
MARGIN_MM = 10.0
PAD_MM = 1.5
FRAME_LINE_MM = 0.35
CELL_LINE_MM = 0.18
CELL_MM = 9.0  # the height of a cell of the title frame
TITLE_MM = 11.0  # the height of the title row
CELL_MIN_MM = 85.0  # the narrowest column of the title frame
LOGO_MM = 50.0  # the width of the cell of the logo and the company
LABEL_PT = 7.0  # the name of a cell
VALUE_PT = 9.0  # the value of a cell
TITLE_PT = 11.0
TABLE_PT = 8.0  # the BOM table
TABLE_MIN_PT = 6.0  # a wide table gets smaller text down to this size, then its cells wrap
LINE = 1.25  # the line height for a font size

PT_PER_MM = 72 / 25.4
INK = "0 0 0"
GREY = "0.45 0.45 0.45"
HEAD_FILL = "0.9 0.9 0.9"


def _mm(pt: float) -> float:
    return pt / PT_PER_MM


def _pt(mm: float) -> float:
    return mm * PT_PER_MM


# ---- the data of the title frame ----------------------------------------------------------------
@dataclass(frozen=True)
class TitleFrame:
    """What the title frame of every page shows. `cells` are (name, value) in their order after
    the title; `logo` the picture of `metadata.company` (RGB) or None."""

    title: str
    cells: tuple[tuple[str, str], ...]
    company: str = ""
    logo: Image.Image | None = None
    name: str = "harness"


def _given(value: Any) -> bool:
    return value is not None and str(value).strip() != ""


def last_revision(metadata: Any) -> str | None:
    """The last entry of the WireViz `metadata.revisions` with its date (`B, 2026-12-18`), in the
    order of the file (as `hds.export.drawing_revision`); None without one."""
    revisions = metadata.get("revisions") if isinstance(metadata, dict) else None
    if not isinstance(revisions, dict) or not revisions:
        return None
    key, entry = list(revisions.items())[-1]
    date = entry.get("date") if isinstance(entry, dict) else None
    return f"{key}, {date}" if _given(date) else str(key)


def _logo(folder: Path, company: Any) -> tuple[Image.Image | None, list[str]]:
    """The first picture of `metadata.company` that Pillow can read, as RGB on white, and the
    warnings on the ones it cannot (an SVG picture, a missing file)."""
    from hds.adapter import company_logos, logo_path

    warnings: list[str] = []
    for attrs in company_logos(company):
        rel = logo_path(attrs.get("src", ""))
        if rel is None:
            continue
        path = folder / rel
        if not path.is_file():
            warnings.append(f"The logo {rel} is not there: the PDF shows no logo.")
            continue
        if path.suffix.lower() == ".svg":
            warnings.append(
                f"The logo {rel} is an SVG picture: the PDF takes a PNG or JPEG logo "
                "(Logo… in the Inspector). The PDF shows the company without it."
            )
            continue
        try:
            with Image.open(path) as img:
                img.load()
                rgba = img.convert("RGBA")
        except (OSError, UnidentifiedImageError, ValueError) as exc:
            warnings.append(f"The logo {rel} cannot be read ({exc}): the PDF shows no logo.")
            continue
        white = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        return Image.alpha_composite(white, rgba).convert("RGB"), warnings
    return None, warnings


def title_frame(view: HarnessView, yml: Path | None = None) -> tuple[TitleFrame, list[str]]:
    """The title frame of the harness `view` (its file `yml`, default `view.path`), and the
    warnings on its logo. The Git revision is that of the file (`hds.git_show.git_revision`)."""
    from hds.adapter import company_text

    yml = Path(yml) if yml is not None else view.path
    metadata = view.yaml_data.get("metadata")
    metadata = metadata if isinstance(metadata, dict) else {}
    meta = view.meta.harness
    types = view.config.types
    name = yml.stem if yml is not None else view.name
    cells: list[tuple[str, str]] = [("Harness", name)]
    if _given(meta.label):
        cells.append(("Label", str(meta.label)))
    pn = metadata.get("pn")
    cells.append(("Part number", str(pn) if _given(pn) else TO_FILL))
    cells.append(("Revision", last_revision(metadata) or TO_FILL))
    if meta.kind:
        kind_name = types.kind_name(meta.kind)
        shown = f"{meta.kind} ({kind_name})" if kind_name and kind_name != meta.kind else meta.kind
        cells.append(("Kind", shown))
    values = dict(meta.fields)
    for f in types.fields_of_kind(meta.kind):
        text = field_text(values.get(f.name), f.unit)
        cells.append((f.name, text or TO_FILL))
    revision = git_revision(yml) if yml is not None else None
    cells.append(("Git revision", revision or "not in Git"))
    title = metadata.get("title")
    folder = yml.parent if yml is not None else Path.cwd()
    logo, warnings = _logo(folder, metadata.get("company"))
    frame = TitleFrame(
        title=str(title) if _given(title) else TO_FILL,
        cells=tuple(cells),
        company=company_text(metadata.get("company")),
        logo=logo,
        name=name,
    )
    return frame, warnings


def smallest_font_pt(graph_source: str) -> float:
    """The smallest font size of a WireViz graph (Graphviz source): 14 pt, the size of Graphviz
    when nothing sets one, or a smaller `fontsize` or `point-size` that a `tweak` sets."""
    sizes = [
        float(m.group(1))
        for m in re.finditer(
            r"""(?:fontsize|point-size)\s*=\s*["']?([0-9]*\.?[0-9]+)""", graph_source
        )
    ]
    return min([GRAPHVIZ_FONT_PT, *(s for s in sizes if s > 0)])


# ---- the layout ---------------------------------------------------------------------------------
@dataclass(frozen=True)
class SheetResult:
    """A written PDF: where, on which paper, how many pages, and the height of the smallest text
    of each page in mm (`text_mm` the smallest of them)."""

    path: Path
    paper: str
    pages: int
    page_text_mm: tuple[float, ...]
    unprintable: str = ""  # characters the standard fonts do not hold (written as `?`)

    @property
    def text_mm(self) -> float:
        return min(self.page_text_mm)

    def line(self) -> str:
        """`W101.pdf (A3 landscape, 2 pages, smallest text 2.1 mm)`."""
        s = "" if self.pages == 1 else "s"
        return (
            f"{self.path} ({self.paper} landscape, {self.pages} page{s}, smallest text "
            f"{self.text_mm:.1f} mm)"
        )


class _Page:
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

    def image(self, n: int, x: float, y: float, w: float, h: float) -> None:
        self.ops.append(b"q %.2f 0 0 %.2f %.2f %.2f cm /Im%d Do Q" % (w, h, x, y, n))

    def content(self) -> bytes:
        return b"\n".join(self.ops) + b"\n"


def _fit(text: str, width: float, size: float, low: float, bold: bool = False) -> tuple[str, float]:
    """`text` at `size` or smaller (not below `low`) to fit `width` pt; cut with `…` when even
    `low` is too wide."""
    w = text_width_pt(text, size, bold)
    if w <= width:
        return text, size
    size = max(low, size * width / w)
    while text and text_width_pt(text + "…", size, bold) > width:
        text = text[:-1]
    return text + "…", size


def _wrap(text: str, width: float, size: float, bold: bool = False) -> list[str]:
    """`text` in lines of at most `width` pt (at the spaces; a longer word is cut)."""
    lines: list[str] = []
    line = ""
    for word in text.split(" "):
        candidate = f"{line} {word}" if line else word
        if text_width_pt(candidate, size, bold) <= width:
            line = candidate
            continue
        if line:
            lines.append(line)
        line = ""
        while text_width_pt(word, size, bold) > width and len(word) > 1:
            n = len(word)
            while n > 1 and text_width_pt(word[:n], size, bold) > width:
                n -= 1
            lines.append(word[:n])
            word = word[n:]
        line = word
    lines.append(line)
    return lines


@dataclass(frozen=True)
class _Box:
    x: float
    y: float
    w: float
    h: float


class _Layout:
    """The places on one paper: the frame, the title frame at its foot and the room above it."""

    def __init__(self, paper: str, frame: TitleFrame) -> None:
        if paper not in SHEETS:
            raise ValueError(f"{paper}: the paper is one of {', '.join(SHEETS)}.")
        w_mm, h_mm = SHEETS[paper]
        self.paper, self.frame = paper, frame
        self.width, self.height = _pt(w_mm), _pt(h_mm)
        m = _pt(MARGIN_MM)
        self.inner = _Box(m, m, self.width - 2 * m, self.height - 2 * m)
        has_logo = frame.logo is not None or bool(frame.company)
        self.logo_w = _pt(LOGO_MM) if has_logo else 0.0
        cells_w = self.inner.w - self.logo_w
        self.cols = max(2, int(_mm(cells_w) // CELL_MIN_MM))
        self.col_w = cells_w / self.cols
        n = len(frame.cells) + 2  # and the page, and the print line
        self.rows = math.ceil(n / self.cols)
        self.strip_h = _pt(TITLE_MM) + self.rows * _pt(CELL_MM)
        pad = _pt(PAD_MM) * 2
        top = self.inner.y + self.strip_h
        self.room = _Box(
            self.inner.x + pad,
            top + pad,
            self.inner.w - 2 * pad,
            self.inner.h - self.strip_h - 2 * pad,
        )

    def draw_frame(
        self, page: _Page, number: int, count: int, text_mm: float, logo: int = 0
    ) -> None:
        """The border and the title frame of page `number` of `count`; `logo`: the number of
        the logo picture of the page (/Im1 is /Im`logo`)."""
        f, inner = self.frame, self.inner
        page.rect(inner.x, inner.y, inner.w, inner.h, _pt(FRAME_LINE_MM))
        x0 = inner.x + self.logo_w
        pad = _pt(PAD_MM)
        line = _pt(CELL_LINE_MM)
        page.rect(inner.x, inner.y, inner.w, self.strip_h, line)
        if self.logo_w:
            page.rect(inner.x, inner.y, self.logo_w, self.strip_h, line)
            self._logo(page, pad, logo)
        # the title row at the top of the strip
        ty = inner.y + self.rows * _pt(CELL_MM)
        page.rect(x0, ty, inner.w - self.logo_w, _pt(TITLE_MM), line)
        page.text(x0 + pad, ty + _pt(TITLE_MM) - pad - LABEL_PT, "Title", LABEL_PT, colour=GREY)
        title, size = _fit(f.title, inner.w - self.logo_w - 2 * pad, TITLE_PT, LABEL_PT, True)
        page.text(x0 + pad, ty + pad, title, size, bold=True)
        cells = [
            *f.cells,
            ("Page", f"{number} of {count}"),
            ("Print", f"{self.paper} landscape at 100 %; smallest text {text_mm:.1f} mm"),
        ]
        for k, (name, value) in enumerate(cells):
            col, row = k % self.cols, k // self.cols
            cx = x0 + col * self.col_w
            cy = ty - (row + 1) * _pt(CELL_MM)
            page.rect(cx, cy, self.col_w, _pt(CELL_MM), line)
            page.text(cx + pad, cy + _pt(CELL_MM) - pad - LABEL_PT, name, LABEL_PT, colour=GREY)
            text, size = _fit(value, self.col_w - 2 * pad, VALUE_PT, LABEL_PT)
            page.text(cx + pad, cy + pad, text, size)

    def _logo(self, page: _Page, pad: float, n: int) -> None:
        f, inner = self.frame, self.inner
        x, w = inner.x + pad, self.logo_w - 2 * pad
        bottom = inner.y + pad
        if f.company:
            text, size = _fit(f.company, w, VALUE_PT, LABEL_PT)
            page.text(x, bottom, text, size)
            bottom += size * LINE + pad
        if f.logo is not None:
            room_h = inner.y + self.strip_h - pad - bottom
            scale = min(w / f.logo.width, room_h / f.logo.height)
            lw, lh = f.logo.width * scale, f.logo.height * scale
            page.image(n, x, inner.y + self.strip_h - pad - lh, lw, lh)

    @property
    def smallest_frame_pt(self) -> float:
        return LABEL_PT


def _bom_pages(
    rows: Sequence[Sequence[str]], room: _Box
) -> tuple[list[list[tuple[list[list[str]], float]]], list[float], float]:
    """The table of `rows` (the first is the header) split into pages: for each page its rows
    (the lines of each cell, the row height); the column widths and the font size."""
    header, body = list(rows[0]), [list(r) for r in rows[1:]]
    pad = _pt(PAD_MM)
    n = len(header)

    def natural(size: float) -> list[float]:
        return [
            max(
                [text_width_pt(header[c], size, True)]
                + [text_width_pt(r[c] if c < len(r) else "", size) for r in body]
            )
            + 2 * pad
            + 0.01  # a text that fits does not wrap on a rounding
            for c in range(n)
        ]

    widths = natural(TABLE_PT)
    size = TABLE_PT
    if sum(widths) > room.w:
        size = max(TABLE_MIN_PT, TABLE_PT * room.w / sum(widths))
        widths = natural(size)
    if sum(widths) > room.w:  # the cells wrap
        widths = [w * room.w / sum(widths) for w in widths]
    line_h = size * LINE

    def cell_lines(row: Sequence[str], bold: bool) -> list[list[str]]:
        return [
            _wrap(row[c] if c < len(row) else "", widths[c] - 2 * pad, size, bold) for c in range(n)
        ]

    def height(lines: list[list[str]]) -> float:
        return max(len(x) for x in lines) * line_h + pad

    head = cell_lines(header, True)
    head_h = height(head)
    pages: list[list[tuple[list[list[str]], float]]] = []
    page: list[tuple[list[list[str]], float]] = [(head, head_h)]
    used = head_h
    for r in body:
        lines = cell_lines(r, False)
        h = height(lines)
        if used + h > room.h and len(page) > 1:
            pages.append(page)
            page, used = [(head, head_h)], head_h
        page.append((lines, h))
        used += h
    pages.append(page)
    return pages, widths, size


def _draw_table(
    page: _Page,
    room: _Box,
    rows: list[tuple[list[list[str]], float]],
    widths: list[float],
    size: float,
) -> None:
    pad = _pt(PAD_MM)
    line_h = size * LINE
    y = room.y + room.h
    total = sum(widths)
    for k, (cells, h) in enumerate(rows):
        y -= h
        page.rect(room.x, y, total, h, _pt(CELL_LINE_MM), HEAD_FILL if k == 0 else None)
        x = room.x
        for c, lines in enumerate(cells):
            if c:
                page.line(x, y, x, y + h, _pt(CELL_LINE_MM))
            for i, text in enumerate(lines):
                ty = y + h - pad / 2 - (i + 1) * line_h + (line_h - size) / 2 + size * 0.2
                page.text(x + pad, ty, text, size, bold=k == 0)
            x += widths[c]


def sheet_pdf(
    png: bytes,
    rows: Sequence[Sequence[str]],
    frame: TitleFrame,
    paper: str = DEFAULT_SHEET,
    font_pt: float = GRAPHVIZ_FONT_PT,
) -> tuple[bytes, tuple[float, ...], str]:
    """The PDF of the harness: page 1 the WireViz `png` fitted to the sheet, then the BOM `rows`
    (the header first), with the title `frame` on each page. `font_pt` is the smallest font of
    the picture (`smallest_font_pt`). Returns the bytes, the smallest text of each page in mm
    and the characters that the standard fonts do not hold. The same input gives the same bytes."""
    layout = _Layout(paper, frame)
    with Image.open(io.BytesIO(png)) as img:
        img.load()
        dpi = img.info.get("dpi")
        rgba = img.convert("RGBA")
    picture = Image.alpha_composite(Image.new("RGBA", rgba.size, (255, 255, 255, 255)), rgba)
    picture = picture.convert("RGB")
    px_dpi = float(dpi[0]) if dpi and dpi[0] and float(dpi[0]) > 1 else GRAPHVIZ_DPI
    nat_w, nat_h = picture.width * 72 / px_dpi, picture.height * 72 / px_dpi  # in pt
    room = layout.room
    scale = min(room.w / nat_w, room.h / nat_h, MAX_ENLARGE)
    w, h = nat_w * scale, nat_h * scale
    frame_mm = _mm(layout.smallest_frame_pt)
    picture_mm = _mm(font_pt * scale)
    bom, widths, size = _bom_pages(rows, room) if rows and rows[0] else ([], [], TABLE_PT)
    count = 1 + len(bom)
    texts = [min(picture_mm, frame_mm), *(min(_mm(size), frame_mm) for _ in bom)]
    images = (picture,) + ((frame.logo,) if frame.logo is not None else ())
    sheets = []
    first = _Page()
    first.image(0, room.x + (room.w - w) / 2, room.y + room.h - h, w, h)
    layout.draw_frame(first, 1, count, texts[0], logo=1)
    sheets.append(PdfSheet(layout.width, layout.height, first.content(), images))
    for n, page_rows in enumerate(bom, start=2):
        page = _Page()
        _draw_table(page, room, page_rows, widths, size)
        layout.draw_frame(page, n, count, texts[n - 1], logo=0)
        sheets.append(PdfSheet(layout.width, layout.height, page.content(), images[1:]))
    all_text = " ".join([frame.title, frame.company, *(v for c in frame.cells for v in c)])
    all_text += " " + " ".join(" ".join(r) for r in rows)
    title = f"{frame.name}: {frame.title}" if frame.title != TO_FILL else frame.name
    return pdf_document(sheets, title), tuple(texts), unprintable(all_text)


def write_sheet(
    path: str | Path,
    png: bytes,
    rows: Sequence[Sequence[str]],
    frame: TitleFrame,
    paper: str = DEFAULT_SHEET,
    font_pt: float = GRAPHVIZ_FONT_PT,
) -> SheetResult:
    """Write the PDF of `sheet_pdf` to `path`."""
    path = Path(path)
    data, texts, missing = sheet_pdf(png, rows, frame, paper, font_pt)
    atomic_write_bytes(path, data, backup=False)
    return SheetResult(path, paper, len(texts), texts, missing)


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
    "SHEETS",
    "SUFFIX",
    "SheetResult",
    "TitleFrame",
    "last_revision",
    "sheet_pdf",
    "smallest_font_pt",
    "title_frame",
    "unprintable_warning",
    "write_sheet",
]
