# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The plan compared with what it must hold: cells, search, colours, print pages, coverage and the
front sheets (`verify_plan`)."""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Iterable, Mapping
from pathlib import Path
from xml.etree.ElementTree import Element

from hds import __version__ as HDS_VERSION
from hds.adapter import HarnessView, snapshot
from hds.ods.verify.base import (
    A3_LANDSCAPE,
    A4_LANDSCAPE,
    BREAK_SHEETS,
    COLOUR_SHEETS,
    MAX_MESSAGES,
    PAGE_MM,
    SEARCHED,
    SEP,
    TO_FILL,
    Value,
    _col,
    _colour_fill,
    _q,
    _Unreadable,
)
from hds.ods.verify.other_sheets import _sheets
from hds.ods.verify.reading import (
    _breaks,
    _expected,
    _Got,
    _manifest,
    _package,
    _parse,
    _quoted,
    _Table,
    _tables,
    _Want,
)
from hds.ods.verify53 import Expect, front_expected
from wireviz import __version__ as WIREVIZ_VERSION


def _show(v: object) -> str:
    return "nothing" if v is None else repr(v)


def _same(want: Value, got: _Got | None) -> bool:
    if got is None:
        return False
    if isinstance(want, str):
        return got.kind == "string" and got.value == want
    return (
        got.kind == "float"
        and isinstance(got.value, float)
        and math.isclose(got.value, float(want), rel_tol=0, abs_tol=1e-9)
    )


def _shown_text(sheet: str, at: str, got: _Got | None) -> Iterable[str]:
    """A number cell shows its number as the file stores it (`office:value`): a program that
    reads the text, not the value, must see the same number."""
    if got is not None and got.kind == "float" and got.shown != got.stored:
        yield f"{sheet} {at}: shows {got.shown!r}, but holds the number {got.stored}"


def _check_cells(sheet: str, t: _Table, want: dict[tuple[int, int], Value]) -> Iterable[str]:
    for r, c in sorted({*want, *t.cells}):
        w, g = want.get((r, c)), t.cells.get((r, c))
        if w is None:
            if g is not None and g.value != "":
                yield f"{sheet} {_col(c)}{r + 1}: holds {g.value!r}, where the plan has nothing"
        elif not _same(w, g):
            yield f"{sheet} {_col(c)}{r + 1}: expected {w!r}, found {_show(g and g.value)}"
        else:
            yield from _shown_text(sheet, f"{_col(c)}{r + 1}", g)


def _check_search(sheet: str, t: _Table, want: _Want) -> Iterable[str]:
    box, first = want.first - 1, want.first + 1  # 1-based rows of the boxes and the first data
    for name in SEARCHED[sheet]:
        if name not in want.head:
            continue
        c = want.head.index(name)
        L = _col(c)
        formula = f'AND([.${L}${box}]<>"";ISNUMBER(SEARCH([.${L}${box}];[.{L}{first}])))'
        base = f"{_quoted(sheet)}.{L}{first}"
        if (box - 1, c) in t.cells:
            yield f"{sheet} {L}{box}: the search box of {name} is not empty"
        missing = [
            r
            for r in range(want.first, want.last_row)
            if (formula, base) not in t.maps.get((r, c), ()) and (r, c) not in t.covered
        ]
        if missing:
            yield (
                f"{sheet} column {L} ({name}): {len(missing)} cell(s) from {L}{missing[0] + 1} "
                'lack the search format AND(box<>"";ISNUMBER(SEARCH(box;cell)))'
            )


def _check_colours(sheet: str, t: _Table, want: _Want) -> Iterable[str]:
    """Each colour name cell has the WireViz colour of its code as its background (none when the
    code is `to fill in`)."""
    if "Colour name" not in want.head:
        return
    code_col, name_col = want.head.index("Colour"), want.head.index("Colour name")
    for r, row in enumerate(want.rows, start=want.first):
        code = row[code_col] if len(row) > name_col else ""
        if code == "" or not isinstance(code, str):
            continue
        need = "" if code == TO_FILL else _colour_fill(code)
        got = t.fills.get((r, name_col), "")
        if got != need:
            yield (
                f"{sheet} {_col(name_col)}{r + 1}: the background is {got or 'none'}, not "
                f"{need or 'none'} (the WireViz colour of {code})"
            )


def _pages(content: Element, styles: Element) -> tuple[dict[str, str], dict[str, Element | None]]:
    """Column widths by column style; page-layout properties by table style."""
    widths: dict[str, str] = {}
    masters: dict[str, str] = {}
    for st in content.iter(_q("style", "style")):
        name, family = st.get(_q("style", "name"), ""), st.get(_q("style", "family"), "")
        if family == "table-column":
            props = st.find(_q("style", "table-column-properties"))
            widths[name] = props.get(_q("style", "column-width"), "") if props is not None else ""
        elif family == "table":
            masters[name] = st.get(_q("style", "master-page-name"), "")
    layouts = {
        lay.get(_q("style", "name"), ""): lay.find(_q("style", "page-layout-properties"))
        for lay in styles.iter(_q("style", "page-layout"))
    }
    pages = {
        m.get(_q("style", "name"), ""): layouts.get(m.get(_q("style", "page-layout-name"), ""))
        for m in styles.iter(_q("style", "master-page"))
    }
    return widths, {t: pages.get(mp) for t, mp in masters.items()}


def _check_print(
    sheet: str,
    t: _Table,
    want: _Want,
    widths: dict[str, str],
    pages: dict[str, Element | None],
) -> Iterable[str]:
    last_col = _col(len(want.head) - 1)
    q = _quoted(sheet)
    rng = f"{q}.A1:{q}.{last_col}{want.last_row}"
    if t.print_range != rng:
        yield f"{sheet}: prints the range {t.print_range or 'of the whole sheet'!r}, not {rng!r}"
    if t.heading != want.heading:
        got = f"rows {t.heading[0] + 1} to {t.heading[1] + 1}" if t.heading else "no rows"
        yield f"{sheet}: repeats {got} on every printed page, not rows 1 to {want.first}"
    page = pages.get(t.style)
    if page is None:
        yield f"{sheet}: has no page layout"
        return
    got_page = tuple(
        page.get(_q(*a), "")
        for a in (("fo", "page-width"), ("fo", "page-height"), ("style", "print-orientation"))
    )
    if got_page != A4_LANDSCAPE:
        yield f"{sheet}: the page is {' '.join(got_page)}, not A4 landscape"
    if page.get(_q("style", "scale-to-pages")) is not None:
        yield f"{sheet}: is fitted to pages; the plan prints at a fixed scale"
    mm: list[float] = []
    for c in range(len(want.head)):
        style = t.widths[c] if c < len(t.widths) else None
        m = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)mm", widths.get(style or "", ""))
        if m is None:
            yield f"{sheet}: column {_col(c)} has no width in mm"
            return
        mm.append(float(m.group(1)))
    total = sum(mm)
    scale = 100 if total <= 0 else min(100, max(10, math.floor(PAGE_MM * 100 / total)))
    if page.get(_q("style", "scale-to")) != f"{scale}%":
        found = page.get(_q("style", "scale-to")) or "no fixed scale"
        yield f"{sheet}: prints at {found}, not {scale}% (one page wide at its column widths)"
    breaks = _breaks(want, mm, scale) if sheet in BREAK_SHEETS else []
    if t.breaks != breaks:
        shown = ", ".join(str(r + 1) for r in t.breaks) or "none"
        need = ", ".join(str(r + 1) for r in breaks) or "none"
        yield f"{sheet}: starts a page before the rows {shown}, not before the rows {need}"


def _check_coverage(
    view: HarnessView, tables: dict[str, _Table], expected: dict[str, _Want]
) -> Iterable[str]:
    """Read from the sheets themselves: every connector, pin and wire is where it belongs."""

    def column_texts(sheet: str, c: int) -> Counter[str]:
        t = tables.get(sheet)
        if t is None:
            return Counter()
        first = expected[sheet].first
        return Counter(str(g.value) for (r, cc), g in t.cells.items() if cc == c and r >= first)

    bands = {b.split(SEP, 1)[0] for b in column_texts("Production", 0) if SEP in b}
    pin_bands = {b.split(SEP, 1)[0] for b in column_texts("Pinout", 0) if SEP in b}
    label_items = column_texts("Labels", 0)
    for c in view.connectors():
        if c.id not in bands:
            yield f"Production: connector {c.id} has no block"
        if not c.is_splice and c.id not in pin_bands:
            yield f"Pinout: connector {c.id} has no block"
        if not c.is_splice and label_items[c.id] != 1:
            yield f"Labels: connector {c.id} is in {label_items[c.id]} row(s), not 1"
    if label_items[view.name] < 1:
        yield f"Labels: the harness {view.name} has no row"
    if "Workmanship" in expected:
        yield from _work_coverage(view, column_texts("Workmanship", 0))
    wires_prod = column_texts("Production", 2)
    wires_matrix = column_texts("Pin matrix", 2)
    wires_cut = column_texts("Cut list", 0)
    tested = column_texts("Test", 3) + column_texts("Test", 4)
    for w in view.wires():
        wid = f"{w.cable}:{w.wire}"
        n = (w.from_connector is not None) + (w.to_connector is not None)
        if wires_prod[wid] != n:
            found = wires_prod[wid]
            yield f"Production: wire {wid} is in {found} row(s), not {n} (one per end)"
        if wires_cut[wid] != 1:
            yield f"Cut list: wire {wid} is in {wires_cut[wid]} row(s), not 1"
        for cid, pin in ((w.from_connector, w.from_pin), (w.to_connector, w.to_pin)):
            plug = view.connector(cid) if cid is not None else None
            if plug is not None and not plug.is_splice and not tested[f"{cid}.{pin}"]:
                yield f"Test: pin {cid}.{pin} of wire {wid} is in no test"
        if w.from_connector is not None and wires_matrix[wid] != 1:
            yield f"Pin matrix: wire {wid} is in {wires_matrix[wid]} row(s), not 1"
        if label_items[wid] != 2:
            yield f"Labels: wire {wid} is in {label_items[wid]} row(s), not 2 (one per end)"


def _work_coverage(view: HarnessView, items: Counter[str]) -> Iterable[str]:
    """Each splice and joint has its block and its row with the location on *Workmanship*."""
    bands = {b.split(SEP, 1)[0] for b in items if SEP in b}
    for c in view.connectors():
        kind = "joint" if c.is_joint else "splice"
        if c.is_splice and c.id not in bands:
            yield f"Workmanship: the {kind} {c.id} has no block"
        elif c.is_splice and items[c.id] < 1:
            yield f"Workmanship: the {kind} {c.id} has no row with its location"


def _front_cells(t: _Table, want: Expect) -> Iterable[str]:
    """Each cell of a 5.3 sheet: its value, its shown text and its formula."""
    sheet = want.name
    for r, c in sorted({*want.cells, *t.cells, *t.formulas}):
        at = f"{sheet} {_col(c)}{r + 1}"
        w, g, f = want.cells.get((r, c)), t.cells.get((r, c)), t.formulas.get((r, c), "")
        if w is None:
            if (g is not None and g.value != "") or f:
                kind = " (a formula)" if f else ""
                yield (f"{at}: holds {_show(g and g.value)}{kind}, where the plan has nothing")
            continue
        value, formula = w
        if value == "" and (g is None or g.value == ""):
            pass
        elif not _same(value, g):
            yield f"{at}: expected {value!r}, found {_show(g and g.value)}"
        else:
            yield from _shown_text(sheet, f"{_col(c)}{r + 1}", g)
        if f != formula:
            yield f"{at}: the formula is {f or 'none'!r}, not {formula or 'none'!r}"


def _front_print_rows(t: _Table, want: Expect) -> Iterable[str]:
    """The conditional formats, the print range and the heading rows of a 5.3 sheet."""
    sheet = want.name
    for (r, c), maps_needed in sorted(want.conditions.items()):
        lacking = maps_needed - set(t.maps.get((r, c), ()))
        if lacking:
            yield f"{sheet} {_col(c)}{r + 1}: lacks the conditional format {sorted(lacking)[0][0]}"
    q = _quoted(sheet)
    if want.print_range:
        first, _, last = want.print_range.partition(":")
        rng = f"{q}.{first}:{q}.{last}"
        if t.print_range != rng:
            got_range = t.print_range or "of the whole sheet"
            yield f"{sheet}: prints the range {got_range!r}, not {rng!r}"
    elif t.print_range:
        yield f"{sheet}: prints the range {t.print_range!r}, not the whole sheet"
    if t.heading != want.heading:
        got_rows = f"rows {t.heading[0] + 1} to {t.heading[1] + 1}" if t.heading else "no rows"
        need = f"rows {want.heading[0] + 1} to {want.heading[1] + 1}" if want.heading else "no rows"
        yield f"{sheet}: repeats {got_rows} on every printed page, not {need}"


def _front_page(
    t: _Table, want: Expect, widths: dict[str, str], pages: dict[str, Element | None]
) -> Iterable[str]:
    """The page of a 5.3 sheet: A4 in its orientation (the harness sheet: A3 landscape,
    VIS10-20), a fixed scale that fits the scale columns on one page width, and the page breaks
    before the blocks that do not fit."""
    sheet = want.name
    page = pages.get(t.style)
    if page is None:
        yield f"{sheet}: has no page layout"
        return
    if want.paper == "A3":
        need_page = A3_LANDSCAPE
    else:
        need_page = A4_LANDSCAPE if want.landscape else ("210mm", "297mm", "portrait")
    got_page = tuple(
        page.get(_q(*a), "")
        for a in (("fo", "page-width"), ("fo", "page-height"), ("style", "print-orientation"))
    )
    if got_page != need_page:
        yield f"{sheet}: the page is {' '.join(got_page)}, not {want.paper} {need_page[2]}"
    if page.get(_q("style", "scale-to-pages")) is not None:
        yield f"{sheet}: is fitted to pages; the plan prints at a fixed scale"
    mm: list[float] = []
    for style in t.widths:
        m = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)mm", widths.get(style or "", ""))
        mm.append(float(m.group(1)) if m else 0.0)
    lo, hi = want.scale_columns or (0, len(mm) - 1)
    total = sum(mm[lo : hi + 1])
    scale = 100 if total <= 0 else min(100, max(10, math.floor(want.page_mm() * 100 / total)))
    got = page.get(_q("style", "scale-to")) or ""
    m = re.fullmatch(r"([0-9]+)%", got)
    least = want.least_scale if want.least_scale is not None else scale
    if m is None or not min(least, scale) <= int(m.group(1)) <= scale:
        found = got or "no fixed scale"
        need = f"{scale}%" if least >= scale else f"{least}% to {scale}%"
        yield f"{sheet}: prints at {found}, not {need} (one page wide at its column widths)"
    else:
        scale = int(m.group(1))  # the page breaks at the scale it prints at
    breaks = want.breaks(mm, scale)
    if t.breaks != breaks:
        shown = ", ".join(str(r + 1) for r in t.breaks) or "none"
        need = ", ".join(str(r + 1) for r in breaks) or "none"
        yield f"{sheet}: starts a page before the rows {shown}, not before the rows {need}"


def _check_front(
    t: _Table,
    want: Expect,
    widths: dict[str, str],
    pages: dict[str, Element | None],
) -> Iterable[str]:
    """A sheet of the 5.3 layout: each cell (value and formula), the conditional formats, the
    print set-up (page, scale, print range, heading rows, page breaks)."""
    yield from _front_cells(t, want)
    yield from _front_print_rows(t, want)
    yield from _front_page(t, want, widths, pages)


def _check(
    path: Path,
    view: HarnessView,
    overview: str | None = None,
    register_note: str = "",
    carried: dict[tuple[str, ...], tuple[str, str]] | None = None,
    cells: Mapping[str, Mapping[tuple[int, int], str]] | None = None,
) -> list[str]:
    view = snapshot(view)
    cells = cells or {}  # each list of the harness once, not once per row
    try:
        data = Path(path).read_bytes()
    except OSError as exc:
        return [f"the plan cannot be read ({type(exc).__name__})"]
    problems, entries = _package(data)
    if any(name not in entries for name in ("META-INF/manifest.xml", "styles.xml", "content.xml")):
        return [*problems, "package: the manifest, styles.xml or content.xml is missing"]
    try:
        problems += _manifest(_parse("META-INF/manifest.xml", entries["META-INF/manifest.xml"]))
        content = _parse("content.xml", entries["content.xml"])
        styles = _parse("styles.xml", entries["styles.xml"])
        tables = _tables(content)
    except (_Unreadable, ValueError) as exc:
        return [*problems, str(exc)]
    sheet_el = content.find(f"{_q('office', 'body')}/{_q('office', 'spreadsheet')}")
    calc = None if sheet_el is None else sheet_el.find(_q("table", "calculation-settings"))
    for a in ("use-regular-expressions", "use-wildcards"):
        if calc is None or calc.get(_q("table", a)) != "false":
            problems.append(f"content.xml: table:calculation-settings does not set table:{a}=false")
    tool_line = f"Harness Design Studio {HDS_VERSION}, WireViz {WIREVIZ_VERSION}"
    front = front_expected(view, tool_line, overview)
    sheets = _sheets(view)
    order = (*(f.name for f in front), *sheets)
    names = tuple(t.name for t in tables)
    if names != order:
        problems.append(f"the sheets are {', '.join(names) or 'none'}, not {', '.join(order)}")
    by_name = {t.name: t for t in tables}
    expected = _expected(view, front, names=order, register_note=register_note, carried=carried)
    widths, pages = _pages(content, styles)
    for want_front in front:
        for (r, c), text in cells.get(want_front.name, {}).items():
            want_front.set(r, c, text)  # typed into the plan it replaced (HF8-08)
        t = by_name.get(want_front.name)
        if t is not None:
            problems += _check_front(t, want_front, widths, pages)
    for sheet in sheets:
        t = by_name.get(sheet)
        if t is None:
            continue
        want = expected[sheet]
        grid = want.grid(sheet, view.name)
        grid.update(cells.get(sheet, {}))  # typed into the plan it replaced (HF8-08)
        problems += _check_cells(sheet, t, grid)
        problems += _check_search(sheet, t, want)
        if sheet in COLOUR_SHEETS:
            problems += _check_colours(sheet, t, want)
        problems += _check_print(sheet, t, want, widths, pages)
    problems += _check_coverage(view, by_name, expected)
    return problems


def verify_plan(
    path: Path,
    view: HarnessView,
    overview: str | None = None,
    *,
    register_note: str = "",
    carried: dict[tuple[str, ...], tuple[str, str]] | None = None,
    cells: Mapping[str, Mapping[tuple[int, int], str]] | None = None,
) -> list[str]:
    """The problems of the plan at `path` against `view`, one sentence each; [] when it holds
    exactly what the view says. At most `MAX_MESSAGES` are listed, then a count of the rest.
    `overview`: the file of the connection overview PDF that the plan names (R102);
    `register_note`: the row of *Start here* of an export whose harness changed while its
    change register did not (HF7-01); `carried`: the Result and Checked by that the export
    carried over from the plan it replaced (HF7-04); `cells`: the other cells typed into that
    plan that the export carried over, sheet -> (row, column) -> text (HF8-08)."""
    problems = list(dict.fromkeys(_check(path, view, overview, register_note, carried, cells)))
    if len(problems) > MAX_MESSAGES:
        rest = len(problems) - MAX_MESSAGES
        problems = [*problems[:MAX_MESSAGES], f"... and {rest} more problem(s)"]
    return problems
