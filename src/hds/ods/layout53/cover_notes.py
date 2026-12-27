# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The sheets *Cover*, *Change_Register* and *Notes* (the legend, the team notes and the pigtail
table), and all front sheets in their order (`front_sheets`)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import replace

from hds import __version__
from hds.adapter import ConnectorView, HarnessView, company_text
from hds.config import (
    cover_texts,
    cover_titles,
    notes_layout,
    plan_notes,
)
from hds.meta import Change, field_value
from hds.ods.fit import PADDING_MM, text_mm
from hds.ods.layout53.base import (
    BIG,
    BIG_FILL,
    BOLD,
    BOX,
    CENTRE,
    COL_B,
    COL_C,
    COL_E,
    COLOUR_LEGEND,
    COVER,
    COVER_LABEL_MAX,
    COVER_LEFT_MIN,
    COVER_WIDTHS,
    FILL,
    HEAD,
    LEAD_LEGEND,
    LEAD_LENGTH_HEAD,
    LEAD_LENGTH_WHAT,
    LEADS_NOT_SPLICED,
    LEGEND,
    LEGEND_HEAD,
    NO_REVISION,
    NOTES,
    NOTES_B_MIN,
    NOTES_BESIDE_A,
    NOTES_BESIDE_GAP,
    NOTES_BESIDE_SPAN,
    NOTES_C_MIN,
    NOTES_E_MIN,
    NOTES_TABLE_SPAN,
    NOTES_WIDTHS,
    NOTICE,
    OVERWRITE_TEXT,
    PIGTAIL_HEADING,
    PIGTAIL_SOURCE_WHAT,
    PIGTAIL_USED_HEAD,
    PIGTAIL_WHAT,
    PLAN_LINE,
    PORTRAIT_WIDTH_MM,
    REGISTER,
    REGISTER_HEAD,
    REGISTER_WIDTHS,
    REGISTER_WRAPPED,
    SEARCH_SHIELD,
    SUB_VERSION,
    TEAM_NOTES,
    TITLE,
    WRAP,
    WRAP_BOX,
    Open,
    _meta_text,
    _mm_up,
    harness_sheet_name,
    latest_revision,
    one_line,
    one_page_scale,
    portrait_scale,
    revisions,
)
from hds.ods.layout53.connector_sheets import _Grid, boxes, con_sheet
from hds.ods.layout53.harness_sheet import _HarnessSheet
from hds.ods.odf import Cell, Page, Sheet, Style
from hds.ods.plan import (
    DOT,
    TO_FILL,
    fitted_heights,
    has_leads,
    print_scale,
)
from hds.pigtail import code_rows, codes_in_use, last_pin
from hds.pin_rows import natural_key
from hds.provenance import TOOL_NAME, wireviz_version
from hds.vocabulary import field_text


def _cover_values(view: HarnessView) -> dict[str, str]:
    """The values of the fields of the cover texts of `plan.json` (`hds.config.COVER_FIELDS`)."""
    return {
        "harness": view.name,
        "kind": view.meta.harness.kind or "",
        "pn": _meta_text(view, "pn"),
        "revision": latest_revision(view) or "",
        "title": _meta_text(view, "title") or view.name,
        "change": latest.version if (latest := view.meta.latest_change) else "",
    }


def cover_texts_of(view: HarnessView) -> dict[str, str | None]:
    """The document number, release, company and contact of the cover (`plan.json`, the keys of
    `hds.config.COVER_KEYS`); the harness's own WireViz `metadata.company` comes first."""
    texts = cover_texts(view.config, _cover_values(view))
    # the text of the harness's company (a logo tag of the HTML page gives none)
    texts["cover_company"] = company_text(_meta_text(view, "company")) or texts["cover_company"]
    return texts


def cover(view: HarnessView) -> tuple[Sheet, list[Open]]:
    g = _Grid(COVER)
    latest = latest_revision(view)
    texts = cover_texts_of(view)
    for r, label, value in (
        (1, "Doc.-No.", texts["cover_document_number"]),
        (2, "Version", latest),
        (3, "Release", texts["cover_release"]),
    ):
        g.put(r, 4, label, BOLD)
        g.given(r, 5, value, label)
    kind = view.meta.harness.kind
    change = view.meta.latest_change
    held = (
        (4, "Part No.", _meta_text(view, "pn")),
        (5, "Harness label", view.meta.harness.label or ""),
        (
            6,
            "Harness kind",
            f"{kind} ({view.config.types.kind_name(kind) or kind})" if kind else "",
        ),
        (7, SUB_VERSION, change.version if change is not None else ""),
    )
    for r, label, value in held:
        if value:
            g.put(r, 4, label, BOLD)
            g.put(r, 5, value)
    last = _cover_fields(g, view)
    # A17 and A19: plan.json cover_title and cover_plan_line, else the title and the plan line
    # (R104 TPL-24)
    titles = cover_titles(view.config, _cover_values(view))
    for r, key, default in (
        (16, "cover_title", _meta_text(view, "title") or view.name),
        (18, "cover_plan_line", PLAN_LINE.format(name=view.name)),
    ):
        text = titles.get(key, default)
        if text:
            g.cells[r, 0] = Cell(text, BIG, span=6)
        else:
            g.cells[r, 0] = Cell(TO_FILL, BIG_FILL, span=6)
            g.open[r, 0] = COVER_TITLE_WHAT[key]
    description = _meta_text(view, "description")
    if description:
        g.cells[19, 0] = Cell(description, CENTRE, span=6)
    company = texts["cover_company"]
    if company:
        g.cells[20, 0] = Cell(company, BIG, span=6)
    else:
        g.cells[20, 0] = Cell(TO_FILL, BIG_FILL, span=6)
        g.open[20, 0] = "Company"
    stamp_line = f"{TOOL_NAME} {__version__}, WireViz {wireviz_version()}"
    g.cells[22, 0] = Cell(stamp_line, CENTRE, span=6)
    g.cells[23, 0] = Cell(OVERWRITE_TEXT, CENTRE, span=6)
    g.cells[24, 0] = Cell(NOTICE, CENTRE, span=6)
    g.put(35, 2, "Contact Information", BOLD)
    g.given(36, 3, texts["cover_contact"], "Contact Information")
    contact = g.cells[36, 3]  # over D to F, wrapped at the page edge
    g.cells[36, 3] = replace(contact, span=3, style=replace(contact.style, wrap=True))
    widths = cover_widths(g)
    for (r, c), cell in list(g.cells.items()):
        if c in (4, 5):  # the labels and the values wrap (VIS4-11)
            g.cells[r, c] = replace(cell, style=replace(cell.style, wrap=True))
    rows = g.rows()
    sheet = Sheet(
        COVER,
        rows,
        widths=widths,
        page=Page("A4", False, portrait_scale(widths), f"{view.name}{DOT}{COVER}"),
        print_range=f"A2:F{max(40, last)}",
        heights=fitted_heights(rows, widths),
    )
    return sheet, g.open_values()


def cover_widths(g: _Grid) -> tuple[float, ...]:
    """The columns of the cover, together one A4 portrait page wide at 100 % (VIS4-11): the
    labels (E) as wide as the longest label up to `COVER_LABEL_MAX`, the values (F) as wide as
    the longest value up to what leaves `COVER_LEFT_MIN` for A to D, and A to D share the rest
    as `COVER_WIDTHS` does. A longer text wraps."""
    labels = [c.value for (r, k), c in g.cells.items() if k == 4 and isinstance(c.value, str)]
    values = [str(c.value) for (r, k), c in g.cells.items() if k == 5]
    label = max([COVER_WIDTHS[4], *(_mm_up(text_mm(t, bold=True) + PADDING_MM) for t in labels)])
    label = min(label, COVER_LABEL_MAX)
    value = max([COVER_WIDTHS[5], *(_mm_up(text_mm(t) + PADDING_MM) for t in values)])
    value = min(value, PORTRAIT_WIDTH_MM - label - COVER_LEFT_MIN)
    rest = PORTRAIT_WIDTH_MM - label - value
    left = [math.floor(rest * w / sum(COVER_WIDTHS[:4]) * 2) / 2 for w in COVER_WIDTHS[:3]]
    return (*left, rest - sum(left), label, value)


COVER_TITLE_WHAT = {
    "cover_title": "Cover title (plan.json cover_title: a field has no value)",
    "cover_plan_line": "Cover plan line (plan.json cover_plan_line: a field has no value)",
}
# The rows of the cover that hold the own fields of the harness (R74): below the harness kind,
# then below the notice, then after the contact information.
COVER_FIELD_ROWS = (*range(8, 16), *range(26, 35))
COVER_MORE_ROW = 38


def _cover_fields(g: _Grid, view: HarnessView) -> int:
    """Put the own fields of the harness on the cover; return the last row used (0: none)."""
    defs = view.config.types.fields_of_kind(view.meta.harness.kind)
    values = view.meta.harness.fields
    listed = {f.name for f in defs}
    # the label carries the unit, `Mass measured [g]`; the value is the bare number (VIS5-19)
    rows = [(f.label, field_text(field_value(values, f.name))) for f in defs]
    rows += [(k, field_text(v)) for k, v in values if k not in listed]
    last = 0
    for n, (label, value) in enumerate(rows):
        r = (
            COVER_FIELD_ROWS[n]
            if n < len(COVER_FIELD_ROWS)
            else (COVER_MORE_ROW + n - len(COVER_FIELD_ROWS))
        )
        g.put(r, 4, label, BOLD)
        g.given(r, 5, value, label)
        last = r + 1
    return last


def register_rows(view: HarnessView, harness_sheet: str) -> list[tuple[str | None, ...]]:
    """The rows of the sheet Change_Register: each WireViz revision (key, "", date, name, the
    harness sheet, change log), followed by the rows of the sidecar change register that belong
    to it (revision, version, date, by, sheets, text; None for a date, name or text that is not
    given), then the rows of the register that belong to no revision of the harness."""

    def change_row(c: Change) -> tuple[str | None, ...]:
        return (
            c.revision or "",
            c.version,
            c.date,
            one_line(c.by) if c.by else None,
            one_line(c.sheets) if c.sheets else harness_sheet,
            one_line(c.text) if c.text else None,
        )

    changes = view.meta.changes
    out: list[tuple[str | None, ...]] = []
    keys: set[str] = set()
    for key, rec in revisions(view):
        keys.add(key)
        out.append(
            (
                key,
                "",
                one_line(rec.get("date")),
                one_line(rec.get("name")),
                harness_sheet,
                one_line(rec.get("changelog")),
            )
        )
        out += [change_row(c) for c in changes if c.revision == key]
    out += [change_row(c) for c in changes if c.revision not in keys]
    return out


def change_register(view: HarnessView, harness_sheet: str) -> tuple[Sheet, list[Open]]:
    g = _Grid(REGISTER)
    g.put(1, COL_B, f"Change register of {view.name}", TITLE)
    heads = ("Version", "Sub-Version", "Date", "Name", "Sheets", "Description")
    for n, text in enumerate(heads):
        g.put(3, COL_B + n, text, REGISTER_HEAD)
    entries = register_rows(view, harness_sheet)
    for n, row in enumerate(entries):
        for k, v in enumerate(row):
            if v is None:  # a value of a row of the change register that nobody typed
                g.given(4 + n, COL_B + k, None, f"{heads[k]} of {row[1]}")
            else:  # Name, Sheets and Description wrap, not cut at the next cell (VIS5-02)
                wrap = COL_B + k in REGISTER_WRAPPED
                g.put(4 + n, COL_B + k, v, WRAP_BOX if wrap else BOX)
    if not entries:
        g.put(4, COL_B, NO_REVISION, Style())
    last = 4 + max(len(entries), 1) - 1
    scale = print_scale(REGISTER_WIDTHS)
    rows = g.rows()
    sheet = Sheet(
        REGISTER,
        rows,
        widths=REGISTER_WIDTHS,
        page=Page("A4", True, scale, f"{view.name}{DOT}{REGISTER}"),
        print_range=f"B4:G{last + 1}",
        heights=fitted_heights(rows, REGISTER_WIDTHS),
    )
    return sheet, g.open_values()


def legend(view: HarnessView) -> tuple[str, ...]:
    """The legend of the Notes sheet: with spliced pigtail leads (TPL-04) also the line of the
    lead columns, and the Shielding search box one column to the right."""
    if not has_leads(view):
        return LEGEND
    out = [line.replace(*SEARCH_SHIELD) for line in LEGEND]
    out.insert(out.index(COLOUR_LEGEND) + 1, LEAD_LEGEND)
    return tuple(out)


def notes(view: HarnessView) -> tuple[Sheet, list[Open]]:
    """The sheet Notes. With pigtail colour codes and plan.json `notes_layout` `beside` (the
    default, roadmap R111) as the team template: the table of each code in column B, the team
    notes (plan.json notes, R103) beside them in column E, the legend under both across B to E.
    Otherwise (`stacked`, or no code) one under the other in column B: the team notes, each
    heading in bold, then the legend under its heading (R104 TPL-26), then the tables; without
    team notes the legend starts in B5. A sheet a little taller than a page prints a little
    smaller on one page (`one_page_scale`, VIS4-18)."""
    g = _Grid(NOTES)
    g.put(1, COL_B, "Notes", TITLE)
    cons = sorted(view.connectors(), key=lambda c: natural_key(c.id))
    codes = codes_in_use(view.meta, (c.id for c in cons))
    team = plan_notes(view.config)
    lines = legend(view)
    if codes and notes_layout(view.config) == "beside":
        right = _team_notes(g, team, 4, COL_E)
        row = 4
        for name, cids in codes.items():
            row = _pigtail_table(g, view, name, cids, row, NOTES_TABLE_SPAN, right) + 1
        row = max(row, right + 1 if team else 0)
        g.put(row, COL_B, LEGEND_HEAD, Style(bold=True, size_pt=14), span=NOTES_BESIDE_SPAN)
        for n, line in enumerate(lines):
            g.put(row + 1 + n, COL_B, line, WRAP, span=NOTES_BESIDE_SPAN)
        widths = beside_widths(view, codes)
    else:
        row = 4
        if team:
            row = _team_notes(g, team, row, COL_B) + 1
            g.put(row, COL_B, LEGEND_HEAD, TITLE)
            row += 1
        for n, line in enumerate(lines):
            g.put(row + n, COL_B, line, WRAP)
        row += len(lines) + 1
        for name, cids in codes.items():
            row = _pigtail_table(g, view, name, cids, row) + 1
        widths = NOTES_WIDTHS
    cells = g.rows()
    heights = fitted_heights(cells, widths)
    page = Page("A4", False, one_page_scale(cells, widths, heights), f"{view.name}{DOT}{NOTES}")
    sheet = Sheet(NOTES, cells, widths=widths, page=page, heights=heights)
    return sheet, g.open_values()


def _team_notes(
    g: _Grid, team: Sequence[tuple[str | None, Sequence[str]]], row: int, col: int
) -> int:
    """The team notes (plan.json notes) from `row` in column `col` under the heading Team notes,
    each heading of a group in bold with an empty row before it (not before the first); the row
    after the last line, `row` itself without notes."""
    if not team:
        return row
    g.put(row, col, TEAM_NOTES, TITLE)
    row += 1
    for n, (heading, said) in enumerate(team):
        if heading is not None:
            if n:
                row += 1
            g.put(row, col, heading, BOLD)
            row += 1
        for line in said:
            g.put(row, col, line, WRAP)
            row += 1
    return row


def beside_widths(view: HarnessView, codes: dict[str, list[str]]) -> tuple[float, ...]:
    """The columns of the Notes sheet with the tables beside the team notes (R111): A, B (Pin
    and the connectors that use a code) and C (Color and the lead lengths) as wide as their
    longest text, a gap D, and E for the team notes up to the width of an A4 portrait page."""
    names = ["Pin", PIGTAIL_USED_HEAD, *(cid for cids in codes.values() for cid in cids)]
    values = [LEAD_LENGTH_HEAD, "Color", TO_FILL, LEADS_NOT_SPLICED]
    for name, cids in codes.items():
        ends = [x for cid in cids if (x := view.connector(cid)) is not None]
        values += [str(x.meta.pigtail_length) for x in ends if x.meta.pigtail_length]
        code = view.config.types.colour_code(name)
        if code is not None:
            pins = [p for x in ends for p in x.pins]
            last = min(last_pin(pins) or len(code.colours), len(code.colours))
            values += [words for _, words in code_rows(code, last)]
    b = max(NOTES_B_MIN, *(_mm_up(text_mm(t, bold=True) + PADDING_MM) for t in names))
    c = max(NOTES_C_MIN, *(_mm_up(text_mm(t, bold=True) + PADDING_MM) for t in values))
    left = NOTES_BESIDE_A + b + c + NOTES_BESIDE_GAP
    return (NOTES_BESIDE_A, b, c, NOTES_BESIDE_GAP, max(NOTES_E_MIN, PORTRAIT_WIDTH_MM - left))


def lead_length_cell(c: ConnectorView | None, cid: str) -> tuple[str | None, str]:
    """The Lead length of a connector in a pigtail table (R111): the typed length (sidecar
    pigtail_length); None (`to fill in`) for spliced leads without one; for leads that are the
    harness wires themselves, `LEADS_NOT_SPLICED`. The second value is what a `to fill in`
    asks for."""
    what = LEAD_LENGTH_WHAT.format(cid=cid)
    if c is None:
        return LEADS_NOT_SPLICED, what
    if c.meta.pigtail_length:
        return str(c.meta.pigtail_length), what
    return (None if c.meta.pigtail_splice else LEADS_NOT_SPLICED), what


def _pigtail_table(
    g: _Grid,
    view: HarnessView,
    name: str,
    cids: list[str],
    row: int,
    span: int = 1,
    free: int | None = None,
) -> int:
    """The table of the pigtail colour code `name` from `row` (R94): its heading, the
    connectors that use it with the length of their leads (R111), the colour of each pin, and
    the source of the code; the row after it. `span`: the columns of the heading and the
    source line (2 beside the team notes); from row `free` on, below the team notes, the
    source line spans B to E."""
    g.put(row, COL_B, PIGTAIL_HEADING.format(code=name), Style(bold=True, wrap=span > 1), span=span)
    g.put(row + 1, COL_B, PIGTAIL_USED_HEAD, HEAD)
    g.put(row + 1, COL_C, LEAD_LENGTH_HEAD, HEAD)
    row += 2
    for cid in cids:
        value, what = lead_length_cell(view.connector(cid), cid)
        g.put(row, COL_B, cid)
        g.given(row, COL_C, value, what)
        row += 1
    code = view.config.types.colour_code(name)
    if code is None:
        g.given(row, COL_B, None, PIGTAIL_WHAT.format(code=name))
        return row + 1
    pins = [p for cid in cids if (c := view.connector(cid)) is not None for p in c.pins]
    last = min(last_pin(pins) or len(code.colours), len(code.colours))
    g.put(row, COL_B, "Pin", HEAD)
    g.put(row, COL_C, "Color", HEAD)
    for k, (n, words) in enumerate(code_rows(code, last)):
        g.put(row + 1 + k, COL_B, n)
        g.put(row + 1 + k, COL_C, words)
    row += 1 + last
    if free is not None and row >= free:
        span = NOTES_BESIDE_SPAN
    if code.source:
        g.put(row, COL_B, code.source, WRAP, span=span)
    else:
        g.put(row, COL_B, TO_FILL, FILL, span=span)
        g.open[row, COL_B] = PIGTAIL_SOURCE_WHAT.format(code=name)
    return row + 1


# ---- the front sheets ----------------------------------------------------------------------------


def front_sheets(
    view: HarnessView, overview: str | None = None, layout: bool = True
) -> list[tuple[Sheet, list[Open]]]:
    """The sheets of the 5.3 layout, each with its `to fill in` cells (sheet, cell, what): Cover,
    Change_Register, the harness sheet, Notes and the `CON_...` sheets (natural order).
    `overview`: the file name of the connection overview PDF written with the plan (R102); the
    harness sheet names it in H7. Without `layout`, the harness sheet has no page breaks and no
    row heights (the values only, PERF-03)."""
    name = harness_sheet_name(view)
    found = boxes(view)
    firsts = {b.sheet: b for b in found.values()}
    cons = {s: con_sheet(view, b) for s, b in firsts.items()}
    harness = _HarnessSheet(view, name, cons, overview).build(layout)
    return [
        cover(view),
        change_register(view, name),
        harness,
        notes(view),
        *((con.sheet, con.open) for con in cons.values()),
    ]


def front_open_count(view: HarnessView) -> int:
    """The number of open values of the sheets of `front_sheets`, without making the harness
    sheet itself (its conditions, wrapped texts and widths only serve the plan file, R231)."""
    name = harness_sheet_name(view)
    found = boxes(view)
    firsts = {b.sheet: b for b in found.values()}
    cons = {s: con_sheet(view, b) for s, b in firsts.items()}
    harness = _HarnessSheet(view, name, cons, None).open_count()
    others = (cover(view), change_register(view, name), notes(view))
    return (
        harness
        + sum(len(opened) for _, opened in others)
        + sum(len(con.open) for con in cons.values())
    )
