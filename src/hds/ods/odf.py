# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A small writer of OpenDocument spreadsheets (`.ods`, ODF 1.3), standard library only.

The caller fills a frozen model (`Workbook` of `Sheet`s of rows of `Cell`s, styles by value) and
`write_ods` turns it into bytes. The same model always gives the same bytes:

- the entries `mimetype`, `META-INF/manifest.xml`, `meta.xml`, `styles.xml`, `content.xml` in
  that order (then `settings.xml` when a sheet freezes rows, `Sheet.freeze_rows`), all stored
  (not compressed), each dated 1980-01-01 with `create_system` 3 and the mode 0o644;
  `mimetype` is first, so a reader finds it at a fixed offset;
- the XML is written here, UTF-8, with a fixed attribute order and no pretty printing;
- automatic styles are numbered in the order of one walk of the sheets;
- numbers are written without an exponent; `meta.xml` holds the title and the generator only
  (no date, no random ID).

`content.xml` turns regular expressions and wildcards off (`CALCULATION_SETTINGS`), so that a
search text and a formula compare text as typed. Each sheet prints on A4 at a fixed scale with
its heading rows (`Sheet.repeat_rows`) repeated at the top of every printed page, and a page
starts before each row of `Sheet.breaks` (a row style with `fo:break-before="page"`). Ported from
the writer of HDS 5.3 (`core/outputs/ods.py`) without links. A cell can span columns
(`Cell.span`: the cells it covers are written as covered cells) and hold a formula
(`Cell.formula`, OpenFormula as LibreOffice writes it, such as `[.B1]&" "&[.B2]`): the cell then
holds the formula and its value, which the caller works out, so a reader that does not calculate
shows the same value. The heading rows hold no formula: LibreOffice shows 0 for a formula there,
on screen and on paper (VIS4-02). A run of empty cells without a style is written once with a
repeat count."""

from __future__ import annotations

import io
import math
import re
import zipfile
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from decimal import Decimal
from functools import cache, lru_cache

from hds import __version__

MIMETYPE = "application/vnd.oasis.opendocument.spreadsheet"
ZIP_DATE = (1980, 1, 1, 0, 0, 0)
CALCULATION_SETTINGS = (
    '<table:calculation-settings table:use-regular-expressions="false" '
    'table:use-wildcards="false"/>'
)
PAPERS = {"A4": (210, 297), "A3": (297, 420)}  # mm, portrait
SCALES = (10, 400)  # the fixed scales a reader takes, in percent
MARGIN_MM = 10
ALIGNS = ("", "start", "center", "end")
VALIGNS = ("", "top", "middle", "bottom")
# the end of a numbered page header: the page, a field of the reader. LibreOffice counts the
# pages of each sheet from 1, but its page count is that of the whole file ("Devices · page 2
# of 29"), so the count is left out
PAGE_FIELDS = " · page <text:page-number>1</text:page-number>"
# The row style of a row before which a page starts (ODF 1.3, fo:break-before); the row keeps the
# height a reader gives a row without a style.
BREAK_ROW = (
    '<style:table-row-properties fo:break-before="page" style:use-optimal-row-height="true"/>'
)

_NS = {
    "office": 'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"',
    "style": 'xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0"',
    "text": 'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"',
    "table": 'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0"',
    "fo": 'xmlns:fo="urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0"',
    "of": 'xmlns:of="urn:oasis:names:tc:opendocument:xmlns:of:1.2"',
    "meta": 'xmlns:meta="urn:oasis:names:tc:opendocument:xmlns:meta:1.0"',
    "dc": 'xmlns:dc="http://purl.org/dc/elements/1.1/"',
}
_HEAD = '<?xml version="1.0" encoding="UTF-8"?>\n'


@dataclass(frozen=True, slots=True)
class Style:
    """The look of a cell, by value: equal styles share one automatic style."""

    bold: bool = False
    italic: bool = False
    colour: str = ""  # text colour, "#rrggbb"
    background: str = ""  # "#rrggbb"
    size_pt: float = 0  # 0: the reader's default size
    wrap: bool = False
    align: str = ""
    border: bool = False
    valign: str = ""  # "top", "middle" or "bottom"; "": the reader's default (the bottom)
    # mm of room between the text and the left and the right border; 0: the reader's default
    padding_mm: float = 0


PLAIN = Style()


@dataclass(frozen=True, slots=True)
class Cell:
    """One cell: a text or a number. `formula` (without the `=`) makes it a formula cell whose
    stored result is `value`; `span` is the number of columns it covers (from 1)."""

    value: str | int | float = ""
    style: Style = PLAIN
    formula: str = ""
    span: int = 1


@dataclass(frozen=True, slots=True)
class Condition:
    """A conditional format: over `cells` ("B4:B20"), `style` applies where `formula` is true.
    References in the formula are relative to the first cell of the range."""

    cells: str
    formula: str
    style: Style


@dataclass(frozen=True, slots=True)
class Page:
    """The printed page of a sheet: paper, orientation, a fixed scale in percent and a header."""

    paper: str = "A4"
    landscape: bool = True
    scale: int = 100
    header: str = ""
    numbered: bool = False  # the header ends with "page n" (a field of the reader)


@dataclass(frozen=True, slots=True)
class Sheet:
    """One sheet: `rows[0]` is row 1 and each row starts at column A; None is an empty cell.
    `widths` are column widths in mm from column A. `repeat_rows` (first, last), 0-based, are
    printed at the top of every page. `print_range` is "A1:N40" or empty for the whole sheet.
    `breaks`, 0-based and rising, are the rows before which a printed page starts; a break is
    never inside the heading rows. `freeze_rows` rows at the top stay in view when the sheet
    scrolls (0: none); they are written in `settings.xml`, the view settings of a reader.
    `heights` are row heights in mm from row 1; 0 or a missing height: the reader sizes the row."""

    name: str
    rows: tuple[tuple[Cell | None, ...], ...] = ()
    widths: tuple[float, ...] = ()
    page: Page = Page()
    print_range: str = ""
    conditions: tuple[Condition, ...] = ()
    repeat_rows: tuple[int, int] | None = None
    breaks: tuple[int, ...] = ()
    freeze_rows: int = 0
    heights: tuple[float, ...] = ()


@dataclass(frozen=True, slots=True)
class Workbook:
    title: str
    sheets: tuple[Sheet, ...]
    generator: str = f"Harness Design Studio {__version__}"


# ---- text, numbers, names -------------------------------------------------------------------

_ILLEGAL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff￾￿]")


def escape(s: str) -> str:
    """`&`, `<` and `>` as XML entities. Not xml.sax.saxutils: that module loads urllib, http,
    socket and ssl, and hds loads no network module."""
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _clean(s: str) -> str:
    return _ILLEGAL.sub("", s.replace("\r\n", "\n").replace("\r", "\n"))


def attr(s: str) -> str:
    """Escape for an attribute value in double quotes."""
    s = escape(_clean(s)).replace('"', "&quot;")
    return s.replace("\t", "&#9;").replace("\n", "&#10;")


def _space_run(n: int) -> str:
    return "" if n == 0 else "<text:s/>" if n == 1 else f'<text:s text:c="{n}"/>'


def _spaces(m: re.Match[str]) -> str:
    n = len(m.group())
    middle = m.start() > 0 and m.end() < len(m.string)
    return (" " if middle else "") + _space_run(n - 1 if middle else n)


# A text of up to this many characters is kept with its elements (`paragraphs`): the words that a
# plan repeats (`to fill in`, `rear`) are short, and a long cell (a list of harnesses in a project
# report) seldom comes twice. Keeping the long ones too held 160 MB after a project report of 150
# harnesses, for the whole session (SPD-09).
_KEEP_CHARS = 64


def paragraphs(text: str) -> str:
    """`text:p` elements of a text, one per line; spaces a reader would collapse as elements."""
    return _kept_paragraphs(text) if len(text) <= _KEEP_CHARS else _paragraphs(text)


@lru_cache(maxsize=65536)  # a plan repeats its words (`to fill in`, `rear`) many times
def _kept_paragraphs(text: str) -> str:
    return _paragraphs(text)


def _paragraphs(text: str) -> str:
    out = []
    for line in _clean(text).split("\n"):
        parts = [re.sub(r"^ +| +$| {2,}", _spaces, escape(p)) for p in line.split("\t")]
        body = "<text:tab/>".join(parts)
        out.append(f"<text:p>{body}</text:p>" if body else "<text:p/>")
    return "".join(out)


def number(v: int | float) -> str:
    """A number as text without an exponent: 12, 12.5, 0.0001."""
    if isinstance(v, bool) or not isinstance(v, int | float):
        raise ValueError(f"{v!r} is not a number")
    if isinstance(v, float) and not math.isfinite(v):
        raise ValueError(f"{v!r} is not a finite number")
    s = format(Decimal(repr(v)), "f")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return "0" if s == "-0" else s


@cache
def column(c: int) -> str:
    """Column letters of a 0-based column index: 0 A, 25 Z, 26 AA (kept: a plan names the same
    few columns hundreds of thousands of times)."""
    name = ""
    c += 1
    while c:
        c, r = divmod(c - 1, 26)
        name = chr(65 + r) + name
    return name


_ADDR = re.compile(r"([A-Z]{1,3})([1-9][0-9]{0,6})")


def cell_runs(cells: Sequence[str]) -> str:
    """`E6:E10, E12` for the cells `cells` (addresses such as `E6`, in their order): the cells
    of each column in the order the columns first come, a run of rows that follow each other as
    one range. A text that is not an address is kept as it is (the list *To fill in*, R157, and
    the rows of values to fill in of the sheet *Review* of a plan, LAG-08)."""
    by_col: dict[str, list[int]] = {}
    for cell in cells:
        m = re.fullmatch(r"([A-Z]+)(\d+)", cell)
        if m is None:
            by_col.setdefault(cell, [])
            continue
        by_col.setdefault(m.group(1), []).append(int(m.group(2)))
    out: list[str] = []
    for col, rows in by_col.items():
        if not rows:
            out.append(col)
            continue
        start = prev = rows[0]
        for r in [*rows[1:], None]:
            if r is not None and r == prev + 1:
                prev = r
                continue
            out.append(f"{col}{start}" if start == prev else f"{col}{start}:{col}{prev}")
            if r is not None:
                start = prev = r
    return ", ".join(out)


def parse_address(a: str) -> tuple[int, int]:
    """(row, column), 0-based, of an address such as B34."""
    m = _ADDR.fullmatch(a)
    if m is None:
        raise ValueError(f"{a!r} is not a cell address such as B34")
    c = 0
    for ch in m.group(1):
        c = c * 26 + ord(ch) - 64
    return int(m.group(2)) - 1, c - 1


def parse_range(r: str) -> tuple[tuple[int, int], tuple[int, int]]:
    first, sep, last = r.partition(":")
    a, b = parse_address(first), parse_address(last if sep else first)
    if b[0] < a[0] or b[1] < a[1]:
        raise ValueError(f"{r!r} is not a range from its top left to its bottom right cell")
    return a, b


_PLAIN_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


@lru_cache(maxsize=1024)
def sheet_ref(name: str) -> str:
    """A sheet name as ODF addresses write it: quoted unless a plain name."""
    if _PLAIN_NAME.fullmatch(name):
        return name
    return "'" + name.replace("'", "''") + "'"


# ---- styles -----------------------------------------------------------------------------------


class _Styles:
    """Automatic style names, numbered in the order the walk of the sheets first asks for them."""

    def __init__(self) -> None:
        self.cells: dict[tuple[Style, tuple[tuple[str, str, str], ...]], str] = {}
        self.columns: dict[float, str] = {}
        self.pages: dict[Page, int] = {}
        self.conditions: dict[Style, str] = {}
        self.rows: dict[str, str] = {}

    def row(self, props: str) -> str:
        return self.rows.setdefault(props, f"ro{len(self.rows) + 1}")

    def page(self, p: Page) -> int:
        return self.pages.setdefault(p, len(self.pages) + 1)

    def column(self, width: float) -> str:
        return self.columns.setdefault(width, f"co{len(self.columns) + 1}")

    def condition(self, s: Style) -> str:
        return self.conditions.setdefault(s, f"Condition{len(self.conditions) + 1}")

    def cell(self, s: Style, maps: tuple[tuple[str, str, str], ...]) -> str:
        if s == PLAIN and not maps:
            return ""
        return self.cells.setdefault((s, maps), f"ce{len(self.cells) + 1}")


def _check_style(s: Style) -> None:
    for c in (s.colour, s.background):
        if c and not re.fullmatch(r"#[0-9a-f]{6}", c):
            raise ValueError(f"{c!r} is not a colour written #rrggbb in lower case")
    if s.align not in ALIGNS:
        raise ValueError(f"{s.align!r} is not an alignment")
    if s.valign not in VALIGNS:
        raise ValueError(f"{s.valign!r} is not a vertical alignment")
    if not 0 <= s.size_pt <= 400:
        raise ValueError(f"{s.size_pt!r} is not a font size from 0 to 400 pt")


def _check_page(p: Page) -> None:
    if p.paper not in PAPERS:
        raise ValueError(f"{p.paper!r} is not a paper size ({', '.join(PAPERS)})")
    if isinstance(p.scale, bool) or not isinstance(p.scale, int):
        raise ValueError(f"the scale {p.scale!r} is not a whole percent")
    if not SCALES[0] <= p.scale <= SCALES[1]:
        raise ValueError(f"the scale {p.scale} % is not from {SCALES[0]} to {SCALES[1]} %")


def _properties(s: Style) -> str:
    cell = [f'fo:background-color="{s.background}"'] if s.background else []
    if s.border:
        cell.append('fo:border="0.06pt solid #000000"')
    if s.wrap:
        cell.append('fo:wrap-option="wrap"')
    if s.align:
        cell.append('style:text-align-source="fix"')
    if s.valign:
        cell.append(f'style:vertical-align="{s.valign}"')
    if s.padding_mm:
        pad = number(s.padding_mm)
        cell.append(f'fo:padding-left="{pad}mm" fo:padding-right="{pad}mm"')
    out = f"<style:table-cell-properties {' '.join(cell)}/>" if cell else ""
    if s.align:
        out += f'<style:paragraph-properties fo:text-align="{s.align}"/>'
    text = [f'fo:color="{s.colour}"'] if s.colour else []
    if s.size_pt:
        text.append(f'fo:font-size="{number(s.size_pt)}pt"')
    if s.italic:
        text.append('fo:font-style="italic"')
    if s.bold:
        text.append(
            'fo:font-weight="bold" style:font-weight-asian="bold" style:font-weight-complex="bold"'
        )
    return out + (f"<style:text-properties {' '.join(text)}/>" if text else "")


# ---- the sheets -------------------------------------------------------------------------------


def _cell_xml(c: Cell, style: str, where: str) -> str:
    out = ["<table:table-cell"]
    if style:
        out.append(f' table:style-name="{style}"')
    if c.span != 1:
        out.append(f' table:number-columns-spanned="{c.span}" table:number-rows-spanned="1"')
    if c.formula:
        out.append(f' table:formula="of:={attr(c.formula)}"')
    if isinstance(c.value, str):
        shown = c.value
        if shown:
            out.append(' office:value-type="string"')
        elif c.formula:  # a formula whose result is an empty text
            out.append(' office:value-type="string" office:string-value=""')
    else:
        try:
            shown = number(c.value)
        except ValueError as exc:
            raise ValueError(f"{where}: {exc}") from None
        out.append(f' office:value-type="float" office:value="{shown}"')
    if not shown:
        return "".join(out) + "/>"
    return "".join(out) + ">" + paragraphs(shown) + "</table:table-cell>"


EMPTY_CELL = "<table:table-cell/>"


def _empty_run(n: int) -> str:
    """`n` empty cells without a style, as one element with a repeat count."""
    return EMPTY_CELL if n == 1 else f'<table:table-cell table:number-columns-repeated="{n}"/>'


def _condition_maps(
    sh: Sheet, styles: _Styles, name: str
) -> dict[tuple[int, int], tuple[tuple[str, str, str], ...]]:
    """The conditional formats of each cell: (formula, style, base cell) in the sheet's order."""
    maps: dict[tuple[int, int], tuple[tuple[str, str, str], ...]] = {}
    for cond in sh.conditions:
        _check_style(cond.style)
        try:
            (r0, c0), (r1, c1) = parse_range(cond.cells)
        except ValueError as exc:
            raise ValueError(f"{name}, conditional format: {exc}") from None
        entry = (
            cond.formula,
            styles.condition(cond.style),
            f"{sheet_ref(sh.name)}.{column(c0)}{r0 + 1}",
        )
        for r in range(r0, r1 + 1):
            for c in range(c0, c1 + 1):
                maps[r, c] = (*maps.get((r, c), ()), entry)
    return maps


def _check_print_and_page(sh: Sheet, name: str) -> None:
    if sh.print_range:
        try:
            parse_range(sh.print_range)
        except ValueError as exc:
            raise ValueError(f"{name}, print range: {exc}") from None
    try:
        _check_page(sh.page)
    except ValueError as exc:
        raise ValueError(f"{name}, page: {exc}") from None


def _check_heading_and_breaks(sh: Sheet, name: str, n: int) -> None:
    """The heading rows and the page breaks are rows of a sheet of `n` rows; no break inside
    the heading."""
    head = sh.repeat_rows
    if head is not None and not (0 <= head[0] <= head[1] < n):
        raise ValueError(f"{name}: the heading rows {head!r} are not rows of the sheet")
    if list(sh.breaks) != sorted(set(sh.breaks)) or any(
        isinstance(b, bool) or not isinstance(b, int) or not 1 <= b < n for b in sh.breaks
    ):
        raise ValueError(f"{name}: the page breaks {sh.breaks!r} are not rising rows of the sheet")
    if head is not None and any(head[0] < b <= head[1] for b in sh.breaks):
        raise ValueError(f"{name}: a page break {sh.breaks!r} is inside the heading rows")
    for r in range(head[0], head[1] + 1) if head is not None else ():
        for c, cell in enumerate(sh.rows[r] if r < len(sh.rows) else ()):
            if cell is not None and cell.formula:
                raise ValueError(
                    f"{name}, cell {column(c)}{r + 1}: a formula in the heading rows, which "
                    "LibreOffice shows as 0; write its value"
                )
    f = sh.freeze_rows
    if isinstance(f, bool) or not isinstance(f, int) or not 0 <= f <= n:
        raise ValueError(f"{name}: {f!r} frozen rows are not rows of the sheet")


def _columns_xml(sh: Sheet, styles: _Styles, name: str, width: int) -> list[str]:
    out = []
    for c in range(width):
        w = sh.widths[c] if c < len(sh.widths) else 0
        if w < 0 or not math.isfinite(w):
            raise ValueError(f"{name}, column {column(c)}: {w!r} is not a width in mm")
        out.append(
            f'<table:table-column table:style-name="{styles.column(w)}"/>'
            if w
            else "<table:table-column/>"
        )
    return out


def _row_xml(
    sh: Sheet,
    styles: _Styles,
    name: str,
    r: int,
    maps: dict[tuple[int, int], tuple[tuple[str, str, str], ...]],
    mapped_to: int,
) -> str:
    """Row `r` of the sheet, at least up to the column `mapped_to` of its last conditional
    format: a run of empty cells without a style is one element, a cell that spans columns
    covers the cells after it."""
    row = sh.rows[r] if r < len(sh.rows) else ()
    length = max(len(row), mapped_to)
    items = []
    empty = 0  # the empty cells without a style not yet written
    covered = 0  # the cells still covered by a cell that spans columns
    for c in range(length):
        cell = row[c] if c < len(row) else None
        where = f"{name}, cell {column(c)}{r + 1}"
        if covered:
            if cell is not None:
                raise ValueError(f"{where}: the cell is covered by a cell that spans it")
            covered -= 1
            items.append("<table:covered-table-cell/>")
            continue
        cell = cell if cell is not None else Cell()
        _check_style(cell.style)
        style = styles.cell(cell.style, maps.get((r, c), ()))
        if not style and cell.value == "" and not cell.formula and cell.span == 1:
            empty += 1
            continue
        if empty:
            items.append(_empty_run(empty))
            empty = 0
        if isinstance(cell.span, bool) or not isinstance(cell.span, int) or cell.span < 1:
            raise ValueError(f"{where}: {cell.span!r} is not a number of columns")
        covered = cell.span - 1
        items.append(_cell_xml(cell, style, where))
    items += ["<table:covered-table-cell/>"] * covered  # a span past the last cell
    cells = "".join(items) or EMPTY_CELL
    h = sh.heights[r] if r < len(sh.heights) else 0
    if isinstance(h, bool) or not isinstance(h, int | float) or h < 0 or not math.isfinite(h):
        raise ValueError(f"{name}, row {r + 1}: {h!r} is not a height in mm")
    props = BREAK_ROW if r in sh.breaks else ""
    if h:
        brk = 'fo:break-before="page" ' if props else ""
        props = (
            f'<style:table-row-properties {brk}style:row-height="{number(h)}mm" '
            'style:use-optimal-row-height="false"/>'
        )
    style = f' table:style-name="{styles.row(props)}"' if props else ""
    return f"<table:table-row{style}>{cells}</table:table-row>"


def _table_xml(sh: Sheet, styles: _Styles) -> list[str]:
    """The XML of the sheet `sh`, in pieces (one row each) that give the text of the table when
    joined: the package writes them as they are, not as one text (SPD-09)."""
    name = f"sheet {sh.name!r}"
    maps = _condition_maps(sh, styles, name)
    _check_print_and_page(sh, name)
    width = max(
        [len(sh.widths), *(len(row) for row in sh.rows), *(c + 1 for _, c in maps)], default=0
    )
    n = max([len(sh.rows), *(r + 1 for r, _ in maps)], default=0)
    _check_heading_and_breaks(sh, name, n)
    out = [f'<table:table table:name="{attr(sh.name)}" table:style-name="ta{styles.page(sh.page)}"']
    if sh.print_range:
        first, _, last = sh.print_range.partition(":")
        ref = attr(sheet_ref(sh.name))
        out.append(f' table:print-ranges="{ref}.{first}:{ref}.{last or first}"')
    out.append(">")
    out += _columns_xml(sh, styles, name, width)
    mapped: dict[int, int] = {}  # row -> the columns up to its last conditional format
    for r, c in maps:
        mapped[r] = max(mapped.get(r, 0), c + 1)
    rows = [_row_xml(sh, styles, name, r, maps, mapped.get(r, 0)) for r in range(n)]
    head = sh.repeat_rows
    if head is None:
        out.extend(rows)
    else:
        out.extend(rows[: head[0]])
        out.append("<table:table-header-rows>")
        out.extend(rows[head[0] : head[1] + 1])
        out.append("</table:table-header-rows>")
        out.extend(rows[head[1] + 1 :])
    out.append("</table:table>")
    return out


# ---- the package ------------------------------------------------------------------------------


def _content(book: Workbook, styles: _Styles) -> list[str]:
    """`content.xml` in pieces that give its text when joined (`_table_xml`)."""
    names = [sh.name for sh in book.sheets]
    if not names:
        raise ValueError("a workbook needs at least one sheet")
    for n in names:
        if not n or n != n.strip() or re.search(r"[\[\]*?:/\\\x00-\x1f']", n):
            raise ValueError(f"{n!r} is not a sheet name")
        if names.count(n) > 1:
            raise ValueError(f"the sheet name {n!r} is used twice")
    body = [piece for sh in book.sheets for piece in _table_xml(sh, styles)]
    auto = [
        f'<style:style style:name="co{i}" style:family="table-column">'
        f'<style:table-column-properties style:column-width="{number(w)}mm"/></style:style>'
        for i, w in enumerate(styles.columns, 1)
    ]
    auto += [
        f'<style:style style:name="{name}" style:family="table-row">{props}</style:style>'
        for props, name in styles.rows.items()
    ]
    auto += [
        f'<style:style style:name="ta{n}" style:family="table" style:master-page-name="mp{n}">'
        '<style:table-properties table:display="true"/></style:style>'
        for n in styles.pages.values()
    ]
    for (style, maps), name in styles.cells.items():
        conds = "".join(
            f'<style:map style:condition="is-true-formula({attr(f)})" '
            f'style:apply-style-name="{target}" style:base-cell-address="{attr(base)}"/>'
            for f, target, base in maps
        )
        auto.append(
            f'<style:style style:name="{name}" style:family="table-cell" '
            f'style:parent-style-name="Default">{_properties(style)}{conds}</style:style>'
        )
    ns = " ".join(_NS[k] for k in ("office", "style", "text", "table", "fo", "of"))
    return [
        f'{_HEAD}<office:document-content {ns} office:version="1.3">'
        f"<office:automatic-styles>{''.join(auto)}</office:automatic-styles>"
        f"<office:body><office:spreadsheet>{CALCULATION_SETTINGS}",
        *body,
        "</office:spreadsheet></office:body></office:document-content>",
    ]


def _styles(styles: _Styles) -> str:
    named = "".join(
        f'<style:style style:name="{name}" style:family="table-cell" '
        f'style:parent-style-name="Default">{_properties(s)}</style:style>'
        for s, name in styles.conditions.items()
    )
    layouts, masters = [], []
    for page, n in styles.pages.items():
        w, h = PAPERS[page.paper]
        if page.landscape:
            w, h = h, w
        layouts.append(
            f'<style:page-layout style:name="pm{n}"><style:page-layout-properties '
            f'fo:page-width="{w}mm" fo:page-height="{h}mm" '
            f'style:print-orientation="{"landscape" if page.landscape else "portrait"}" '
            f'fo:margin-top="{MARGIN_MM}mm" fo:margin-bottom="{MARGIN_MM}mm" '
            f'fo:margin-left="{MARGIN_MM}mm" fo:margin-right="{MARGIN_MM}mm" '
            f'style:scale-to="{page.scale}%"/>'
            '<style:header-style><style:header-footer-properties fo:min-height="7.5mm" '
            'fo:margin-bottom="2.5mm"/></style:header-style></style:page-layout>'
        )
        text = paragraphs(page.header)
        if page.numbered and text.endswith("</text:p>"):  # the page and the count of pages
            text = text[: -len("</text:p>")] + PAGE_FIELDS + "</text:p>"
        head = (
            f"<style:header>{text}</style:header>"
            if page.header
            else '<style:header style:display="false"/>'
        )
        masters.append(
            f'<style:master-page style:name="mp{n}" style:page-layout-name="pm{n}">{head}'
            '<style:footer style:display="false"/></style:master-page>'
        )
    ns = " ".join(_NS[k] for k in ("office", "style", "text", "table", "fo"))
    return (
        f'{_HEAD}<office:document-styles {ns} office:version="1.3"><office:styles>'
        f'<style:style style:name="Default" style:family="table-cell"/>{named}</office:styles>'
        f"<office:automatic-styles>{''.join(layouts)}</office:automatic-styles>"
        f"<office:master-styles>{''.join(masters)}</office:master-styles>"
        "</office:document-styles>"
    )


def _meta(book: Workbook) -> str:
    ns = " ".join(_NS[k] for k in ("office", "meta", "dc"))
    return (
        f'{_HEAD}<office:document-meta {ns} office:version="1.3"><office:meta>'
        f"<meta:generator>{escape(_clean(book.generator))}</meta:generator>"
        f"<dc:title>{escape(_clean(book.title))}</dc:title>"
        "</office:meta></office:document-meta>"
    )


def _settings(book: Workbook) -> str:
    """The view settings of a reader (`settings.xml`): the frozen rows of each sheet that has any
    (`Sheet.freeze_rows`), written as LibreOffice writes a freeze below a row."""

    def item(name: str, kind: str, value: int | str) -> str:
        return (
            f'<config:config-item config:name="{name}" config:type="{kind}">{value}'
            "</config:config-item>"
        )

    tables = "".join(
        f'<config:config-item-map-entry config:name="{attr(sh.name)}">'
        + item("HorizontalSplitMode", "short", 0)
        + item("VerticalSplitMode", "short", 2)
        + item("HorizontalSplitPosition", "int", 0)
        + item("VerticalSplitPosition", "int", sh.freeze_rows)
        + item("ActiveSplitRange", "short", 2)
        + item("PositionLeft", "int", 0)
        + item("PositionRight", "int", 0)
        + item("PositionTop", "int", 0)
        + item("PositionBottom", "int", sh.freeze_rows)
        + "</config:config-item-map-entry>"
        for sh in book.sheets
        if sh.freeze_rows
    )
    ns = (
        'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
        'xmlns:config="urn:oasis:names:tc:opendocument:xmlns:config:1.0"'
    )
    return (
        f'{_HEAD}<office:document-settings {ns} office:version="1.3"><office:settings>'
        '<config:config-item-set config:name="ooo:view-settings">'
        '<config:config-item-map-indexed config:name="Views"><config:config-item-map-entry>'
        + item("ViewId", "string", "view1")
        + f'<config:config-item-map-named config:name="Tables">{tables}'
        "</config:config-item-map-named></config:config-item-map-entry>"
        "</config:config-item-map-indexed></config:config-item-set>"
        "</office:settings></office:document-settings>"
    )


def _manifest(names: list[str]) -> str:
    files = "".join(
        f'<manifest:file-entry manifest:full-path="{n}" manifest:media-type="text/xml"/>'
        for n in names
    )
    return (
        f"{_HEAD}<manifest:manifest "
        'xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0" '
        'manifest:version="1.3"><manifest:file-entry manifest:full-path="/" '
        f'manifest:version="1.3" manifest:media-type="{MIMETYPE}"/>{files}</manifest:manifest>'
    )


# the text of a part of the package goes into the file in pieces of about this many characters:
# the whole `content.xml` of a big project report as one text, then as bytes, held the memory of
# the report several times over (SPD-09: a peak of 0.9 GB for 150 harnesses)
_PIECE_CHARS = 1 << 20


def _pieces(texts: Sequence[str]) -> Iterator[str]:
    """`texts` joined into pieces of about `_PIECE_CHARS` characters (the same text)."""
    run: list[str] = []
    size = 0
    for text in texts:
        run.append(text)
        size += len(text)
        if size >= _PIECE_CHARS:
            yield "".join(run)
            run, size = [], 0
    if run:
        yield "".join(run)


def write_ods(book: Workbook) -> bytes:
    """The `.ods` package of a workbook. Raises `ValueError` for a model the writer refuses.
    Each part is written into the package piece by piece: the same bytes as the whole text at
    once, with a fraction of the memory (SPD-09)."""
    styles = _Styles()
    content = _content(book, styles)  # first: the walk of the sheets numbers the styles
    parts = {"meta.xml": [_meta(book)], "styles.xml": [_styles(styles)], "content.xml": content}
    if any(sh.freeze_rows for sh in book.sheets):
        parts["settings.xml"] = [_settings(book)]
    entries = {
        "mimetype": [MIMETYPE],
        "META-INF/manifest.xml": [_manifest(list(parts))],
        **parts,
    }
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        for name, texts in entries.items():
            info = zipfile.ZipInfo(name, date_time=ZIP_DATE)
            info.compress_type = zipfile.ZIP_STORED
            info.create_system = 3  # ZipInfo takes it from the platform (0 on Windows)
            info.external_attr = 0o644 << 16
            with z.open(info, "w") as part:
                for piece in _pieces(texts):
                    part.write(piece.encode("utf-8"))
    return out.getvalue()
