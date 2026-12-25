# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The rows of the sheets Pin matrix, BOM, Budget, Pinout and Labels."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from hds.adapter import HarnessView, WireView
from hds.budget import MassLine, harness_budget
from hds.ods.odf import (
    Cell,
)
from hds.ods.plan.base import (
    B_END,
    BAND,
    BOM_OPTIONAL_FROM,
    CABLE_BAND,
    CELL,
    COMPLETE,
    CONTACT,
    CONTACTS_BAND,
    DOT,
    FAR,
    FILL,
    GAUGE_BAND,
    HARNESS_KIND,
    MASS_BAND,
    MATRIX_FAR_HEAD,
    MATRIX_FAR_WIDTHS,
    MATRIX_HEAD,
    MATRIX_WIDTHS,
    NOT_WIRED_BAND,
    NOT_WIRED_LINES,
    OPEN_END,
    OPEN_ENDS,
    OPEN_ENDS_BAND,
    RUN_ON,
    SPLICE,
    TO_FILL,
    TOTAL,
    Body,
    Part,
    Value,
    _cell,
    _cells,
    _colour_cells,
    _end_text,
    _not_splices,
    _or_blank,
    _or_fill,
    _parts,
    _wire_key,
    has_emc_class,
    not_wired,
    open_ends,
    wire_ends,
)
from hds.ods.plan.wire_rows import (
    _gauge,
    _length,
    _wire_label,
    connector_heading,
    connector_label,
    harness_kind,
)
from hds.pin_matrix import NOT_CONNECTED
from hds.pin_matrix import blocks as matrix_blocks
from hds.pin_rows import natural_key
from hds.vocabulary import SHIPPED, Types
from wireviz.wv_bom import bom_list


def matrix_head(view: HarnessView) -> tuple[tuple[str, ...], tuple[float, ...]]:
    """The column headings and widths of Pin matrix: the pin columns, then a pair for each far
    connector, as many pairs as the block with the most far connectors has."""
    pairs = max((len(far) for _c, far in matrix_blocks(view)), default=0)
    head = list(MATRIX_HEAD)
    widths = list(MATRIX_WIDTHS)
    for n in range(1, pairs + 1):
        head += [h.format(n=n) for h in MATRIX_FAR_HEAD]
        widths += MATRIX_FAR_WIDTHS
    return tuple(head), tuple(widths)


def pin_matrix_body(view: HarnessView) -> Body:
    """A block for each connector that is the A end of a wire: a heading row, a row with the
    names of the far connectors over their columns, then each pin of the connector in natural
    order. A pin with wires that start there has one row per wire (the pin and its label
    repeat): the wire, its colour, gauge and length, and the pin and pin label at its far end in
    the columns of the far connector. A pin with no wire reads `not connected`; a pin where
    wires only end (B) names them (`B end: W1:2`), and their row is in the block of their A
    end."""
    starts: dict[tuple[str, str], list[WireView]] = {}
    ends_b: dict[tuple[str, str], list[str]] = {}
    for w in sorted(view.wires(), key=_wire_key):
        if w.from_connector is not None and w.from_pin is not None:
            starts.setdefault((w.from_connector, w.from_pin), []).append(w)
        if w.to_connector is not None and w.to_pin is not None:
            ends_b.setdefault((w.to_connector, w.to_pin), []).append(w.id)
    body: Body = []
    fixed = len(MATRIX_HEAD)
    for c, fars in matrix_blocks(view):
        names = [OPEN_END if f is None else f for f in fars]
        kind = SPLICE if c.is_splice else "connector"
        typ = " ".join(x for x in (c.type, c.subtype) if x) or TO_FILL
        heading = DOT.join((c.id, kind, f"type: {typ}", f"far ends: {', '.join(names)}"))
        body.append((Cell(heading, BAND),))
        sub: list[Cell | None] = [None] * fixed
        for name in names:
            sub += [Cell(f"{name}: pin", FAR), Cell(f"{name}: pin label", FAR)]
        body.append(tuple(sub))
        column = {f: fixed + 2 * i for i, f in enumerate(fars)}
        for p in sorted(c.pins, key=natural_key):
            label = c.signals.get(p, "")
            here = starts.get((c.id, p), [])
            if not here:
                arriving = ends_b.get((c.id, p))
                what = B_END + ", ".join(arriving) if arriving else NOT_CONNECTED
                body.append((Cell(p, CELL), Cell(label, CELL), Cell(what, RUN_ON)))
                continue
            for w in here:
                row: list[Cell | None] = [
                    Cell(p, CELL),
                    Cell(label, CELL),
                    Cell(w.id, CELL),
                    *_colour_cells(w.colour),
                    _cell(_gauge(w)),
                    _cell(_length(w)),
                ]
                at = column[w.to_connector]
                row += [None] * (at - len(row))
                if w.to_connector is None:
                    row += [Cell(OPEN_END, CELL), Cell("", CELL)]
                else:
                    far_label = view.signal_of(w.to_connector, w.to_pin) or ""
                    row += [Cell(str(w.to_pin), CELL), Cell(far_label, CELL)]
                body.append(tuple(row))
    return body


# ---- BOM ----------------------------------------------------------------------------------------


def bom_table(view: HarnessView) -> tuple[list[str], list[tuple[Value, ...]]]:
    """The WireViz BOM: its headings and its rows, the Id and Qty as numbers, an empty part
    column (P/N, Manufacturer, MPN, Supplier, SPN) as `to fill in`; a Qty of 0 or less (a cable
    without a length) as `to fill in`."""
    entries = view.harness.bom()
    table = bom_list(entries)
    head = [str(h) for h in table[0]]
    rows: list[tuple[Value, ...]] = []
    for entry, texts in zip(entries, table[1:], strict=True):
        row: list[Value] = []
        for i, (h, text) in enumerate(zip(head, texts, strict=True)):
            if h == "Id":
                row.append(int(entry["id"]))
            elif h == "Qty":  # 0 m or less: a cable without a length (AUD-18)
                row.append(entry["qty"] if entry["qty"] > 0 else TO_FILL)
            elif i >= BOM_OPTIONAL_FROM:
                row.append(_or_fill(text))
            else:
                row.append(str(text))
        rows.append(tuple(row))
    return head, rows


def contact_parts(view: HarnessView) -> list[tuple[str, list[str]]]:
    """Each contact part of the sidecar (in natural order) with the pins that name it."""
    used: dict[str, list[str]] = {}
    for c in sorted(view.connectors(), key=lambda x: natural_key(x.id)):
        for p in c.pins:
            part = c.pin(p).contact_part
            if part:
                used.setdefault(part, []).append(f"{c.id}.{p}")
    return sorted(used.items(), key=lambda kv: natural_key(kv[0]))


def bom_extra(view: HarnessView, head: Sequence[str]) -> Body:
    """The lines under the WireViz BOM: one per contact part, counted, one for the open ends,
    and one for the connectors and one for the cables without a wire, each in the columns
    Description, Qty and Designators."""
    body: Body = []

    def line(description: str, where: list[str]) -> tuple[Cell | None, ...]:
        row: list[Cell | None] = [None] * len(head)
        values: tuple[tuple[str, Value], ...] = (
            ("Description", description),
            ("Qty", len(where)),
            ("Designators", ", ".join(where)),
        )
        for name, v in values:
            if name in head:
                row[head.index(name)] = Cell(v, CELL)
        return tuple(row)

    contacts = contact_parts(view)
    if contacts:
        body.append((Cell(CONTACTS_BAND, BAND),))
        body += [line(CONTACT + part, pins) for part, pins in contacts]
    ends = open_ends(view)
    if ends:
        body.append((Cell(OPEN_ENDS_BAND, BAND),))
        body.append(line(OPEN_ENDS, ends))
    unwired = not_wired(view)
    if unwired:
        body.append((Cell(NOT_WIRED_BAND, BAND),))
        for kind, text in NOT_WIRED_LINES.items():
            names = [name for k, name in unwired if k == kind]
            if names:
                body.append(line(text, names))
    return body


# ---- Budget -------------------------------------------------------------------------------------


def _number(d: Decimal | None) -> Value:
    """An exact decimal as a number cell; `to fill in` for None."""
    if d is None:
        return TO_FILL
    return int(d) if d == d.to_integral_value() else float(d)


def _wires(n: int) -> str:
    return f"{n} wire{'' if n == 1 else 's'}"


def _mass_row(m: MassLine) -> tuple[Value, ...]:
    pieces = m.length_mm is None and m.unit == "g"
    return (
        m.kind,
        m.item,
        _or_fill(m.part),
        _number(m.count) if isinstance(m.count, Decimal) else m.count,
        "" if pieces else _number(m.length_mm),
        _number(m.per_unit) if pieces else "",
        "" if pieces else _number(m.per_unit),
        _number(m.mass_g),
        m.note,
    )


def budget_body(view: HarnessView) -> Body:
    """The length per gauge and per cable, then a mass line per connector, contact part, cable
    part and shield, and the total (`hds.budget`)."""
    budget = harness_budget(view)
    body: Body = []
    if budget.gauges:
        body.append((Cell(GAUGE_BAND, BAND),))
        for g in budget.gauges:
            note = f"{_wires(g.missing)} without a length in mm" if g.missing else ""
            body.append(_cells(("gauge", _or_fill(g.name), "", g.wires, _number(g.wires_mm),
                                "", "", "", note)))  # fmt: skip
        body.append((Cell(CABLE_BAND, BAND),))
        for c in budget.cables:
            body.append(_cells(("cable", c.name or "", "", c.wires, _number(c.cable_mm),
                                "", "", "", "")))  # fmt: skip
    body.append((Cell(MASS_BAND, BAND),))
    body += [_cells(_mass_row(m)) for m in budget.masses]
    missing = budget.missing
    lines = f"{missing} line{'' if missing == 1 else 's'} without a mass"
    body.append(_cells((TOTAL, "", "", "", "", "", "", _number(budget.total_g),
                        f"incomplete: {lines}" if missing else COMPLETE)))  # fmt: skip
    return body


def has_rows(view: HarnessView) -> bool:
    """True when a connector (not a splice) has rows in the sidecar: the Pinout sheet then has
    the column Pin row."""
    return any(c.meta.rows is not None for c in view.connectors() if not c.is_splice)


def crimp_tool(
    parts: dict[str, Part], termination: str | None, contact: str | None, types: Types = SHIPPED
) -> Value:
    """The crimp tool of the contact part of a pin (`parts.json`); empty for a pin whose
    termination is not crimped (`solder`, or one of the project with `crimped: false` in
    `config/types.json`)."""
    if types.crimped(termination) is False:
        return ""
    tool = parts.get(contact or "", {}).get("crimp_tool")
    return _or_fill(tool if isinstance(tool, str) else None)


def pinout_body(view: HarnessView) -> Body:
    at = wire_ends(view)
    rows = has_rows(view)
    parts = _parts(view)
    body: Body = []
    for c in _not_splices(view):
        body.append((Cell(connector_heading(view, c, full=True), BAND),))
        for p in c.pins:
            m = c.pin(p)
            here = sorted({w.id: w for w, _ in at.get((c.id, p), [])}.values(), key=_wire_key)
            ask = _or_fill if here else _or_blank  # a pin without a wire asks for nothing
            values: tuple[Value, ...] = (
                p,
                ask(c.signals.get(p)),
                ask(m.direction),
                ask(m.level),
                ask(m.current_a),
                ask(m.role),
                ask(m.termination),
                ask(m.contact_part),
                (
                    crimp_tool(parts, m.termination, m.contact_part, view.config.types)
                    if here
                    else ask(None)
                ),
                ask(m.function),
                ", ".join(w.id for w in here) or NOT_CONNECTED,
            )
            if rows:
                row = c.meta.rows.row_of(p) if c.meta.rows is not None else None
                values += ("" if row is None else row,)
            body.append(_cells(values))
    return body


@dataclass(frozen=True)
class LabelRow:
    """One row of the sheet Labels: the item (the harness, a connector, a wire), its kind
    (`harness`, `harness kind`, `connector`, `wire`), the end of a wire (A or B, else empty),
    where that end is (`J1.3`, `open end`, else empty), the label (`to fill in` when there is
    none) and the EMC class of a wire (None on the other rows). The label list for a label
    printer (`hds.ods.plan.labels_list`, R142) is made from the same rows, so the two never
    disagree."""

    item: str
    kind: str
    end: str
    at: str
    label: Value
    emc_class: Value | None = None


def label_rows(view: HarnessView) -> list[LabelRow]:
    """A row for the harness and a row for its kind, a row per connector (not a splice), then a
    row per end of each wire."""
    rows = [
        LabelRow(view.name, "harness", "", "", _or_fill(view.meta.harness.label)),
        LabelRow(view.name, HARNESS_KIND, "", "", harness_kind(view)),
    ]
    rows += [
        LabelRow(c.id, "connector", "", "", _or_fill(connector_label(view, c)))
        for c in _not_splices(view)
    ]
    for w in sorted(view.wires(), key=_wire_key):
        label = _wire_label(w)
        for end, cid, pin in (("A", w.from_connector, w.from_pin), ("B", w.to_connector, w.to_pin)):
            rows.append(LabelRow(w.id, "wire", end, _end_text(cid, pin), label, w.meta.emc_class))
    return rows


def labels_body(view: HarnessView) -> Body:
    """The rows of `label_rows`; with the column EMC class when a wire has one (`to fill in`
    for a wire without one, empty on the harness and connector rows). A label that holds
    `to fill in` in part (`EX-DS09S-BS [W101:OBC:to fill in]`) has the style of a cell to fill
    in too (HF9-01, decision D4), as the label list leaves it out."""
    emc = has_emc_class(view)
    body: Body = []
    for r in label_rows(view):
        cls: tuple[Value, ...] = ()
        if emc:
            cls = (_or_fill(r.emc_class),) if r.kind == "wire" else ("",)
        label = _cell(r.label)
        if isinstance(r.label, str) and TO_FILL in r.label:  # a field of it (HF9-01, D4)
            label = Cell(r.label, FILL)
        body.append((*_cells((r.item, r.kind, r.end, r.at)), label, *_cells(cls)))
    return body
