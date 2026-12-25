# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""What the plan must hold (`_expected`) and the plan file read again: the zip package, the
manifest and the tables of its XML (parsed with `defusedxml`)."""

from __future__ import annotations

import io
import math
import re
import zipfile
import zlib
from dataclasses import dataclass, field
from fractions import Fraction
from xml.etree.ElementTree import Element

from hds.adapter import HarnessView
from hds.drc import run_drc
from hds.ods.verify53 import Expect

try:  # defusedxml refuses entity expansion and DTDs
    from defusedxml import ElementTree as _SafeET
except ImportError:  # pragma: no cover - defusedxml is a dependency of hds
    _SafeET = None
from hds.ods.verify.base import (
    B_END,
    BUDGET_NOTE,
    CHAR_MM,
    CUT_NOTE,
    ENTRIES,
    HEADS,
    LINE_MM,
    MAX_REPEAT,
    MIMETYPE,
    NOT_CONNECTED,
    NOTE,
    OPEN_SHEETS,
    PAD_MM,
    PAGE_HEIGHT_MM,
    SEARCH,
    SEARCHED,
    SEP,
    TITLE_PT,
    TO_FILL,
    WORK_NOTE,
    ZIP_DATE,
    Rows,
    Value,
    _col,
    _emc,
    _q,
    _Unreadable,
    _with_lead,
)
from hds.ods.verify.other_sheets import (
    _provenance,
    _requirements,
    _review,
    _start,
    _test,
    _workmanship,
)
from hds.ods.verify.wire_sheets import (
    _bom,
    _budget,
    _cut_list,
    _faced,
    _labels,
    _pin_matrix,
    _pinout,
    _production,
)


@dataclass
class _Want:
    head: tuple[str, ...]
    rows: Rows
    note: str = ""
    searched: tuple[str, ...] = ()

    @property
    def first(self) -> int:
        """The 0-based row of the first data row: after the title, the note, the search boxes
        and the column headings."""
        return 4 if self.note else 3

    @property
    def heading(self) -> tuple[int, int]:
        return (0, self.first - 1)

    def grid(self, sheet: str, title: str) -> dict[tuple[int, int], Value]:
        out: dict[tuple[int, int], Value] = {(0, 0): f"{title}{SEP}{sheet}"}
        if self.note:
            out[1, 0] = self.note
        if any(name in self.head for name in self.searched):
            out[self.first - 2, 0] = SEARCH
        for c, h in enumerate(self.head):
            out[self.first - 1, c] = h
        for r, row in enumerate(self.rows, start=self.first):
            for c, v in enumerate(row):
                if v != "":
                    out[r, c] = v
        return out

    @property
    def last_row(self) -> int:
        """The 1-based number of the last row of the print range and the search formats."""
        return max(self.first + len(self.rows), self.first + 1)


def _open_cells(sheet: str, want: _Want) -> list[tuple[str, str, str]]:
    return [
        (sheet, f"{_col(c)}{r + 1}", want.head[c])
        for r, row in enumerate(want.rows, start=want.first)
        for c, v in enumerate(row)
        if v == TO_FILL
    ]


def _expected(
    view: HarnessView,
    front: list[Expect] | None = None,
    *,
    names: tuple[str, ...] = (),
    register_note: str = "",
    carried: dict[tuple[str, ...], tuple[str, str]] | None = None,
) -> dict[str, _Want]:
    """What each work sheet must hold. `names`: the sheets of the plan, which the change
    register may name (HF7-05); `register_note`, `carried`: what the export added (HF7-01,
    HF7-04)."""
    bom_head, bom_rows = _bom(view)
    pin_row = ("Pin row",) if _faced(view) else ()
    matrix_head, matrix_rows = _pin_matrix(view)
    out = {
        "Production": _Want(
            _with_lead(HEADS["Production"] + (("EMC class",) if _emc(view) else ()), view),
            _production(view),
            NOTE,
        ),
        "Pin matrix": _Want(matrix_head, matrix_rows, NOTE),
        "Cut list": _Want(_with_lead(HEADS["Cut list"], view), _cut_list(view), CUT_NOTE),
        "BOM": _Want(bom_head, bom_rows),
        "Budget": _Want(HEADS["Budget"], _budget(view), BUDGET_NOTE),
        "Pinout": _Want(HEADS["Pinout"] + pin_row, _pinout(view)),
        "Labels": _Want(HEADS["Labels"] + (("EMC class",) if _emc(view) else ()), _labels(view)),
        "Test": _Want(HEADS["Test"], _test(view, carried)),
    }
    front = front or []
    open_cells = [cell for f in front for cell in f.open_cells()]
    work = _workmanship(view)
    if work:
        out["Workmanship"] = _Want(HEADS["Workmanship"], work, WORK_NOTE)
    counted = (*OPEN_SHEETS, *(("Workmanship",) if work else ()))
    open_cells += [cell for s in counted for cell in _open_cells(s, out[s])]
    report = run_drc(view)
    front_names = tuple(f.name for f in front)
    out["Start here"] = _Want(
        HEADS["Start here"],
        _start(view, report, open_cells, front_names, bool(work), register_note, names),
    )
    out["Review"] = _Want(HEADS["Review"], _review(view, report, open_cells))
    out["Provenance"] = _Want(HEADS["Provenance"], _provenance(view))
    reqs = _requirements(view)
    if reqs:
        out["Requirements"] = _Want(HEADS["Requirements"], reqs)
    for name, want in out.items():
        want.searched = SEARCHED[name]
    return out


def _lines(text: str, room: Fraction) -> int:
    """The lines a wrapped text takes in a cell with `room` mm for its text (`row_heights`)."""
    room = max(room, Fraction(1))
    return sum(max(1, math.ceil(len(p) * CHAR_MM / room)) for p in text.split("\n"))


def _heights(want: _Want, mm: list[float]) -> list[Fraction]:
    """The estimated height (mm at 100 %) of each row: the title in proportion to its font; the
    note over the width of the table; a column heading and each text of the body as many lines
    as it takes in its column (CHK-C01); a `to fill in` cell, a
    number and a band row (one cell over the table) one line; the last text of a short row
    (`not connected`) over the columns after it."""
    width = [Fraction(str(w)) for w in mm]
    heights = [LINE_MM * TITLE_PT / 10] + [LINE_MM] * (want.first - 1)
    if want.note:
        heights[1] = LINE_MM * _lines(want.note, sum(width, Fraction(0)) - PAD_MM)
    for row in want.rows:
        lines = 1
        for c, v in enumerate(row):
            if not isinstance(v, str) or v == "":
                continue
            if len(row) == 1 and len(want.head) > 1:  # a band row over the table
                lines = max(lines, _lines(v, sum(width, Fraction(0)) - PAD_MM))
                continue
            if v == TO_FILL or c >= len(width):
                lines = max(lines, v.count("\n") + 1)
                continue
            run_on = c == len(row) - 1 and (v == NOT_CONNECTED or v.startswith(B_END))
            wide = sum(width[c:], Fraction(0)) if run_on else width[c]
            lines = max(lines, _lines(v, wide - PAD_MM))
        heights.append(LINE_MM * lines)
    for c, h in enumerate(want.head):
        room = width[c] - PAD_MM if c < len(width) else Fraction(1)
        heights[want.first - 1] = max(heights[want.first - 1], LINE_MM * _lines(h, room))
    return heights


def _breaks(want: _Want, mm: list[float], scale: int) -> list[int]:
    """The 0-based rows before which a page starts: the first row of a connector block that does
    not fit on what is left of the page (unless the page is empty)."""
    heights = _heights(want, mm)
    starts = [r for r, row in enumerate(want.rows, start=want.first) if len(row) == 1]
    ends = [*starts[1:], len(heights)] if starts else []  # no block without a wire
    block = {s: sum(heights[s:e], Fraction(0)) for s, e in zip(starts, ends, strict=True)}
    page = Fraction(PAGE_HEIGHT_MM * 100, scale) - sum(heights[: want.first])
    out: list[int] = []
    filled = Fraction(0)
    for r in range(want.first, len(heights)):
        if r in block and filled > 0 and filled + block[r] > page:
            out.append(r)
            filled = Fraction(0)
        if filled > 0 and filled + heights[r] > page:
            filled = Fraction(0)
        filled += heights[r]
    return out


# ---- reading the file -----------------------------------------------------------------------


def _parse(name: str, data: bytes) -> Element:
    if _SafeET is not None:
        try:
            root: Element = _SafeET.fromstring(data, forbid_dtd=True)
        except Exception as exc:  # defusedxml raises its own errors and ParseError
            raise _Unreadable(f"{name} cannot be read as safe XML ({type(exc).__name__})") from exc
        return root
    low = data.lower()  # pragma: no cover - the fallback without defusedxml
    if b"<!doctype" in low or b"<!entity" in low:  # pragma: no cover
        raise _Unreadable(f"{name} holds a DOCTYPE or entity declaration")
    from xml.etree import ElementTree  # pragma: no cover

    return ElementTree.fromstring(data)  # pragma: no cover  # noqa: S314


def _package(data: bytes) -> tuple[list[str], dict[str, bytes]]:
    problems: list[str] = []
    entries: dict[str, bytes] = {}
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            infos = z.infolist()
            names = [i.filename for i in infos]
            if names[:1] != ["mimetype"]:
                problems.append("package: mimetype is not the first entry")
            if names != list(ENTRIES):
                problems.append(f"package: the entries are {', '.join(names) or 'none'}")
            for i in infos:
                if i.compress_type != zipfile.ZIP_STORED and i.filename == "mimetype":
                    problems.append("package: mimetype is compressed; it must be stored")
                if i.date_time != ZIP_DATE:
                    problems.append(f"package: {i.filename} is dated {i.date_time}, not 1980-01-01")
            for name in dict.fromkeys(names):
                if name in ENTRIES:
                    entries[name] = z.read(name)
    except (zipfile.BadZipFile, zlib.error, OSError, EOFError, KeyError, ValueError) as exc:
        return [*problems, f"package: not a readable zip ({type(exc).__name__})"], entries
    if entries.get("mimetype", MIMETYPE.encode()) != MIMETYPE.encode():
        problems.append(f"package: the mimetype is not {MIMETYPE}")
    return problems, entries


def _manifest(root: Element) -> list[str]:
    listed = {
        e.get(_q("manifest", "full-path"), "") for e in root.iter(_q("manifest", "file-entry"))
    }
    want = {"/", *ENTRIES[2:]}
    if listed != want:
        return [f"manifest: lists {sorted(listed)}, not {sorted(want)}"]
    return []


@dataclass
class _Got:
    kind: str  # "float", "string" or ""
    value: str | float
    shown: str = ""  # the text of the cell (what a reader that ignores the value sees)
    stored: str = ""  # a number: `office:value` as the file holds it


@dataclass
class _Table:
    name: str
    cells: dict[tuple[int, int], _Got] = field(default_factory=dict)
    maps: dict[tuple[int, int], tuple[tuple[str, str], ...]] = field(default_factory=dict)
    widths: list[str | None] = field(default_factory=list)  # the style name of each column
    heading: tuple[int, int] | None = None
    print_range: str = ""
    style: str = ""
    breaks: list[int] = field(default_factory=list)  # rows with a page break before them
    fills: dict[tuple[int, int], str] = field(default_factory=dict)  # cell -> background
    formulas: dict[tuple[int, int], str] = field(default_factory=dict)  # without "of:="
    # the cells under a cell that spans columns (a band row, the note, `not connected`)
    covered: set[tuple[int, int]] = field(default_factory=set)


def _count(e: Element, attr: str) -> int:
    n = int(e.get(_q("table", attr), "1"))
    if not 1 <= n <= MAX_REPEAT:
        raise _Unreadable(f"a {attr} of {n} is not a count a plan has")
    return n


def _text(p: Element) -> str:
    out = [p.text or ""]
    for child in p:
        if child.tag == _q("text", "s"):
            out.append(" " * int(child.get(_q("text", "c"), "1")))
        elif child.tag == _q("text", "tab"):
            out.append("\t")
        elif child.tag == _q("text", "line-break"):
            out.append("\n")
        else:
            out.append(_text(child))
        out.append(child.tail or "")
    return "".join(out)


def _cell_maps(content: Element) -> dict[str, tuple[tuple[str, str], ...]]:
    out = {}
    for st in content.iter(_q("style", "style")):
        maps = []
        for m in st.findall(_q("style", "map")):
            cond = m.get(_q("style", "condition"), "")
            if cond.startswith("is-true-formula(") and cond.endswith(")"):
                cond = cond[len("is-true-formula(") : -1]
            maps.append((cond, m.get(_q("style", "base-cell-address"), "")))
        if maps:
            out[st.get(_q("style", "name"), "")] = tuple(maps)
    return out


def _cell_fills(content: Element) -> dict[str, str]:
    """Cell style name -> its background colour (`fo:background-color`), for the styles that
    have one."""
    out = {}
    for st in content.iter(_q("style", "style")):
        props = st.find(_q("style", "table-cell-properties"))
        colour = props.get(_q("fo", "background-color"), "") if props is not None else ""
        if st.get(_q("style", "family")) == "table-cell" and colour:
            out[st.get(_q("style", "name"), "")] = colour.lower()
    return out


def _break_styles(content: Element) -> set[str]:
    """The row styles that start a printed page (`fo:break-before="page"`)."""
    out = set()
    for st in content.iter(_q("style", "style")):
        props = st.find(_q("style", "table-row-properties"))
        if st.get(_q("style", "family")) == "table-row" and props is not None:
            if props.get(_q("fo", "break-before")) == "page":
                out.add(st.get(_q("style", "name"), ""))
    return out


def _tables(content: Element) -> list[_Table]:
    maps = _cell_maps(content)
    fills = _cell_fills(content)
    page_rows = _break_styles(content)
    out = []
    for table in content.iter(_q("table", "table")):
        t = _Table(
            table.get(_q("table", "name"), ""),
            print_range=table.get(_q("table", "print-ranges"), ""),
            style=table.get(_q("table", "style-name"), ""),
        )
        for col in table.iter(_q("table", "table-column")):
            t.widths += [col.get(_q("table", "style-name"))] * _count(
                col, "number-columns-repeated"
            )
        r = 0
        for child in table:
            group = child.tag == _q("table", "table-header-rows")
            if not group and child.tag != _q("table", "table-row"):
                continue
            first = r
            for row in child.iter(_q("table", "table-row")) if group else [child]:
                n_rows = _count(row, "number-rows-repeated")
                if row.get(_q("table", "style-name"), "") in page_rows:
                    t.breaks.append(r)
                c = 0
                for cell in row:
                    n = _count(cell, "number-columns-repeated")
                    kind = cell.get(_q("office", "value-type"), "")
                    shown = "\n".join(_text(p) for p in cell.findall(_q("text", "p")))
                    value: str | float = shown
                    stored = ""
                    if kind == "float":
                        stored = cell.get(_q("office", "value"), "")
                        value = float(stored or "nan")
                    formula = cell.get(_q("table", "formula"), "")
                    style_name = cell.get(_q("table", "style-name"), "")
                    style = maps.get(style_name, ())
                    fill = fills.get(style_name, "")
                    covered = cell.tag == _q("table", "covered-table-cell")
                    for rr in range(r, r + n_rows):
                        for cc in range(c, c + n):
                            if covered:
                                t.covered.add((rr, cc))
                            if kind or shown:
                                t.cells[rr, cc] = _Got(kind, value, shown, stored)
                            if style:
                                t.maps[rr, cc] = style
                            if fill:
                                t.fills[rr, cc] = fill
                            if formula:
                                t.formulas[rr, cc] = formula.removeprefix("of:=")
                    c += n
                r += n_rows
            if group and r > first:
                t.heading = (first, r - 1)
        out.append(t)
    return out


def _quoted(sheet: str) -> str:
    if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", sheet):
        return sheet
    return "'" + sheet.replace("'", "''") + "'"
