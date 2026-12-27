# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The box connectors and the two ends of the harness, one `CON_<device>-<connector>` sheet per
box connector, and the connector data that the harness sheet lists (lengths, shielding, parts,
item numbers)."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from hds.adapter import ConnectorView, HarnessView, WireView
from hds.harness_sides import harness_sides
from hds.meta import interface_text
from hds.ods.fit import PADDING_MM, text_mm
from hds.ods.layout53.base import (
    BOLD,
    BOX,
    COL_A,
    COL_B,
    COL_C,
    COL_F,
    CON_EXTRA_WIDTH,
    CON_FIRST_PIN_ROW,
    CON_PREFIX,
    CON_WIDTHS,
    CURRENT_HEAD,
    FILL,
    FIXED,
    GREY,
    HEAD,
    LAST_UPDATE,
    LEFT,
    NOTE,
    PIN_HEAD,
    PIN_ROW_HEAD,
    Open,
    Value,
    _addr,
    _mm_up,
    _wire_key,
    cell_value,
    clean_name,
    direction_word,
    harness_sheet_name,
    one_line,
    pin_function,
    portrait_scale,
)
from hds.ods.odf import Cell, Page, Sheet, Style
from hds.ods.plan import (
    DOT,
    MM_PER_UNIT,
    TO_FILL,
    cut_length,
)
from hds.pin_rows import natural_key


@dataclass(frozen=True)
class Box:
    """A box connector: the device and its connector that a harness connector mates, its sheet,
    and the harness connector whose data the sheet shows (the first in natural order)."""

    device: str
    connector: str
    sheet: str
    source: str


def boxes(view: HarnessView) -> dict[str, Box]:
    """Harness connector -> its box connector, for each connector that is not a splice and has
    both `mates_device` and `mates_connector` in the sidecar."""
    mates: dict[tuple[str, str], list[str]] = defaultdict(list)
    for c in sorted(view.connectors(), key=lambda x: natural_key(x.id)):
        m = c.meta
        if not c.is_splice and m.mates_device and m.mates_connector:
            mates[str(m.mates_device), str(m.mates_connector)].append(c.id)
    used = {n.casefold() for n in FIXED} | {harness_sheet_name(view).casefold()}
    out: dict[str, Box] = {}
    for dev, con in sorted(mates, key=lambda k: (natural_key(k[0]), natural_key(k[1]))):
        base = f"{CON_PREFIX}{clean_name(dev)}-{clean_name(con)}"
        name, n = base, 2
        while name.casefold() in used:
            name, n = f"{base} ({n})", n + 1
        used.add(name.casefold())
        ids = mates[dev, con]
        for cid in ids:
            out[cid] = Box(dev, con, name, ids[0])
    return out


# ---- the near and far ends -----------------------------------------------------------------------


@dataclass(frozen=True)
class Sides:
    near: tuple[ConnectorView, ...]
    far: tuple[ConnectorView, ...]


def _ends(w: WireView) -> tuple[tuple[str | None, str | None], tuple[str | None, str | None]]:
    return (w.from_connector, w.from_pin), (w.to_connector, w.to_pin)


def joined_wires(wires: Sequence[WireView], splices: set[str]) -> dict[str, tuple[WireView, ...]]:
    """Wire -> the wires joined to it through splices, itself included, in wire order. All the
    pins of a splice are one node; a pin of another connector joins nothing."""
    order = sorted(wires, key=_wire_key)
    parent = {w.id: w.id for w in order}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    first: dict[str, str] = {}
    for w in order:
        for cid, _pin in _ends(w):
            if cid is not None and cid in splices:
                a, b = find(first.setdefault(cid, w.id)), find(w.id)
                parent[b] = a
    groups: dict[str, list[WireView]] = defaultdict(list)
    for w in order:
        groups[find(w.id)].append(w)
    return {w.id: tuple(groups[find(w.id)]) for w in order}


def reached_pins(group: Sequence[WireView], splices: set[str]) -> list[tuple[str, str]]:
    """The pins of a group of joined wires that are on no splice, each once, in the order met."""
    out: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for w in group:
        for cid, pin in _ends(w):
            if cid is not None and pin is not None and cid not in splices:
                if (cid, pin) not in seen:
                    seen.add((cid, pin))
                    out.append((cid, pin))
    return out


def plan_sides(view: HarnessView) -> Sides:
    """The near and far ends (`hds.harness_sides`, the statement that the connection overview
    and the rule plan-ends share)."""
    sides = harness_sides(view)
    by_id = {c.id: c for c in view.connectors()}
    return Sides(tuple(by_id[c] for c in sides.near), tuple(by_id[c] for c in sides.far))


# ---- a grid of cells -----------------------------------------------------------------------------


class _Grid:
    """Cells by (row, column), both 0-based, and the `to fill in` cells with what they ask for."""

    def __init__(self, sheet: str) -> None:
        self.sheet = sheet
        self.cells: dict[tuple[int, int], Cell] = {}
        self.open: dict[tuple[int, int], str] = {}

    def put(
        self, row: int, col: int, value: Value, style: Style = BOX, formula: str = "", span: int = 1
    ) -> None:
        self.cells[row, col] = Cell(value, style, formula, span)

    def put_cell(self, row: int, col: int, cell: Cell | None) -> None:
        if cell is not None:
            self.cells[row, col] = cell

    def given(self, row: int, col: int, value: object, what: str, style: Style = BOX) -> None:
        """A value of the design, or `to fill in` (asking for `what`) when it is empty or reads
        `to fill in`."""
        if value is None or value == "" or value == TO_FILL:
            self.cells[row, col] = Cell(TO_FILL, FILL)
            self.open[row, col] = what
        elif isinstance(value, int | float) and not isinstance(value, bool):
            self.cells[row, col] = Cell(value, style)
        else:
            self.cells[row, col] = Cell(str(value), style)

    def get(self, row: int, col: int) -> Cell | None:
        return self.cells.get((row, col))

    def rows(self) -> tuple[tuple[Cell | None, ...], ...]:
        if not self.cells:
            return ()
        height = max(r for r, _ in self.cells) + 1
        width: dict[int, int] = defaultdict(int)
        for r, c in self.cells:
            width[r] = max(width[r], c + 1)
        return tuple(tuple(self.cells.get((r, c)) for c in range(width[r])) for r in range(height))

    def open_values(self) -> list[Open]:
        return [(self.sheet, _addr(r, c), what) for (r, c), what in sorted(self.open.items())]


def _copy(value: Value, ref: str, style: Style = BOX) -> Cell | None:
    """A cell that copies `ref`, or no cell while the source is empty."""
    return Cell(value, style, ref) if value != "" else None


# ---- the CON_ sheets -----------------------------------------------------------------------------


@dataclass(frozen=True)
class ConSheet:
    """The sheet of one box connector and where each of its pins is."""

    name: str
    sheet: Sheet
    open: list[Open]
    pins: dict[str, int]  # pin -> 0-based row
    values: dict[str, tuple[Value, str, str, str, str]]  # pin -> the cells A to E
    device: str  # B1
    description: str  # B11
    pin_rows: dict[str, Value] | None = None  # pin -> the cell in F, with a row layout
    # the pins of the near block: in the ICD order (sidecar icd_order), else row by row and then
    # the pins in no row; () for the order of the sheet
    order: tuple[str, ...] = ()


def row_order(c: ConnectorView) -> tuple[str, ...]:
    """The pins of a connector with a row layout: row by row, then the pins in no row."""
    if c.meta.rows is None:
        return ()
    listed = [p for row in c.meta.rows.rows for p in row if p in c.pins]
    listed = list(dict.fromkeys(listed))
    return (*listed, *(p for p in c.pins if p not in listed))


def icd_pins(c: ConnectorView) -> tuple[str, ...]:
    """The pins of a connector in the order of its ICD (sidecar `icd_order`, R104 TPL-23): the
    pins it names that the connector has, then the other pins of the connector; () without
    it."""
    if not c.meta.icd_order:
        return ()
    listed = [p for p in c.meta.icd_order if p in c.pins]
    return (*listed, *(p for p in c.pins if p not in listed))


def con_sheet(view: HarnessView, box: Box) -> ConSheet:
    """The `CON_...` sheet of a box connector, from the harness connector that mates it."""
    c = view.connector(box.source)
    assert c is not None
    m = c.meta
    g = _Grid(box.sheet)
    labels = (
        (0, "Device"), (1, "Connector ID"), (2, "Interface Name"), (5, "Connector Type"),
        (6, "Number of Pins"), (7, "Gender"), (8, "Connector Name/Part Number"),
        (10, "Connector Description"), (12, "Link to ICD"), (13, "ICD version"),
        (14, "CON sheet copied from"), (15, LAST_UPDATE),
    )  # fmt: skip
    for r, label in labels:
        g.put(r, COL_A, label, BOLD)
    g.put(0, COL_B, box.device, Style())
    g.put(1, COL_B, box.connector, Style())
    if m.icd_note:  # the team's note beside the Connector ID (R104 TPL-23)
        g.put(1, COL_C, str(m.icd_note), NOTE)
    g.given(2, COL_B, interface_text(m.interface), "Interface Name", Style())
    g.given(5, COL_B, m.box_type, "Connector Type", Style())  # the device's own connector
    g.put(6, COL_B, len(c.pins), LEFT)  # next to its label, as the texts (VIS4-17)
    g.given(7, COL_B, m.box_gender, "Gender", Style())
    if m.box_name:  # as the ICD writes it (R104 TPL-23)
        part = str(m.box_name)
        g.put(8, COL_B, part, Style())
    else:
        part = f"{m.box_type or TO_FILL} {len(c.pins)} {m.box_gender or TO_FILL}"
        g.put(8, COL_B, part, Style(), '[.B6]&" "&[.B7]&" "&[.B8]')
    interface = interface_text(m.interface) or TO_FILL
    desc = f"{box.device} [{box.connector}]: {interface}; {part}"
    g.put(10, COL_B, desc, Style(), '[.B1]&" ["&[.B2]&"]: "&[.B3]&"; "&[.B9]')
    # B13 the ICD document, else its link (R104 TPL-22: a link alone is no open item); C13 the
    # link next to a named document
    g.given(12, COL_B, m.icd_doc or m.icd_link, "Link to ICD", Style())
    if m.icd_link and m.icd_doc:
        g.put(12, COL_C, str(m.icd_link), Style())
    g.given(13, COL_B, m.icd_version, "ICD version", Style())
    g.given(14, COL_B, m.icd_copied_from, "CON sheet copied from", Style())
    g.given(15, COL_B, m.icd_updated, LAST_UPDATE, Style())
    for n, head in enumerate(PIN_HEAD):
        g.put(CON_FIRST_PIN_ROW - 1, n, head, HEAD)
    listed = icd_pins(c)
    order = listed or row_order(c)
    faced = c.meta.rows is not None
    amps = any(c.pin(p).current_a is not None for p in c.pins)
    extra = COL_F
    if faced:
        g.put(CON_FIRST_PIN_ROW - 1, extra, PIN_ROW_HEAD, HEAD)
        extra += 1
    if amps:
        g.put(CON_FIRST_PIN_ROW - 1, extra, CURRENT_HEAD, HEAD)
    pins: dict[str, int] = {}
    values: dict[str, tuple[Value, str, str, str, str]] = {}
    pin_rows: dict[str, Value] | None = {} if faced else None
    for n, p in enumerate(listed or c.pins):
        r = CON_FIRST_PIN_ROW + n
        pm = c.pin(p)
        row = (
            cell_value(p),
            pin_function(c, p),
            direction_word(c, p),
            pm.level or "",
            pm.description or "",
        )
        pins[p], values[p] = r, row
        g.put(r, COL_A, row[0], GREY)
        for k, v in enumerate(row[1:], start=1):
            g.put(r, k, v)
        if pin_rows is not None and c.meta.rows is not None:
            number = c.meta.rows.row_of(p)
            pin_rows[p] = "" if number is None else number
            g.put(r, COL_F, pin_rows[p])
        if amps:
            g.put(r, COL_F + faced, "" if pm.current_a is None else pm.current_a)
    # column A as wide as its longest label (VIS4-17)
    label_mm = max(_mm_up(text_mm(t, bold=True) + PADDING_MM) for _, t in labels)
    more = (*((CON_EXTRA_WIDTH,) if faced else ()), *((CON_EXTRA_WIDTH,) * amps))
    widths = (max(CON_WIDTHS[0], label_mm), *CON_WIDTHS[1:], *more)
    sheet = Sheet(
        box.sheet,
        g.rows(),
        widths=widths,
        page=Page("A4", False, portrait_scale(widths), f"{view.name}{DOT}{box.sheet}"),
    )
    return ConSheet(
        box.sheet,
        sheet,
        g.open_values(),
        pins,
        values,
        box.device,
        desc,
        pin_rows,
        order,
    )


# ---- the harness sheet ---------------------------------------------------------------------------


def length_mm(view: HarnessView, w: WireView) -> Value:
    """The length of a wire in mm from rear to rear (the cut length of the Cut list in mm), or
    `to fill in`, or the text of a length that is not longer than the depths."""
    a = view.connector(w.from_connector) if w.from_connector is not None else None
    b = view.connector(w.to_connector) if w.to_connector is not None else None
    cut = cut_length(w, a, b)
    if isinstance(cut, str):
        return cut
    per = MM_PER_UNIT.get(w.length_unit or "")
    if per is None:
        return TO_FILL
    mm = Decimal(repr(cut)) * per
    return int(mm) if mm == mm.to_integral_value() else float(mm)


def shielding(w: WireView, shielded: frozenset[str]) -> str:
    """Shielding / (Grouping): the shield of the cable and the twisted group of the wire."""
    parts = []
    if w.is_shield:
        parts.append(f"{w.cable} shield (the shield itself)")
    elif w.cable in shielded:
        parts.append(f"{w.cable} shield")
    if w.meta.twisted_group:
        parts.append(f"twisted {w.meta.twisted_group}")
    return ", ".join(parts)


def connector_part(view: HarnessView, c: ConnectorView) -> str:
    """The part of a connector: the sidecar `part_id`, else the WireViz `pn`, else ""."""
    if c.meta.part_id:
        return str(c.meta.part_id)
    pn = getattr(view.harness.connectors[c.id], "pn", None)
    return one_line(pn) if pn not in (None, "") else ""


def used_connectors(view: HarnessView) -> list[tuple[str, tuple[str, ...]]]:
    """The rows of *used Connectors*, in their order: each part (`connector_part`, "" last) with
    its connectors in natural order. A splice or solder joint is listed only when it names a
    part (a solder sleeve to buy); one without a part is no connector to order. The row number
    (from 1) is the item number of a connector, which the connection overview (R102) writes
    beside it (`item_numbers`)."""
    by_part: dict[str, list[str]] = defaultdict(list)
    for c in view.connectors():
        part = connector_part(view, c)
        if c.is_splice and not part:
            continue
        by_part[part].append(c.id)
    order = sorted(by_part, key=lambda p: (p == "", natural_key(p)))
    return [(part, tuple(sorted(by_part[part], key=natural_key))) for part in order]


def item_numbers(view: HarnessView) -> dict[str, int]:
    """Connector -> its item number: the No. of its row in *used Connectors* (from 1)."""
    return {cid: n for n, (_, ids) in enumerate(used_connectors(view), start=1) for cid in ids}


def connector_type(c: ConnectorView) -> str:
    return " ".join(x for x in (c.type, c.subtype) if x) or TO_FILL


@dataclass
class _Row:
    """One row of a near block: the pin and, when it has one, the wire of the row."""

    connector: ConnectorView
    pin: str
    box_pin: bool  # the connector has a CON_ sheet, so the row has a device side
    wired: bool  # a wire of the harness ends on the pin
    wire: WireView | None = None
    # (far connector, far pin, the wire that ends there) of the far pin the row reaches, if any
    far: tuple[tuple[ConnectorView, str, WireView], ...] = ()
    joint: str = ""  # the joint or splice (or splices, ` + `) that the wire of the row runs into
    second: WireView | None = None  # the wire after the joint, to the far pin


@dataclass(frozen=True)
class _Far:
    connector: ConnectorView
    con: ConSheet | None
    pin_col: int
    group_col: int | None


def type_numbers(parts: set[str], fixed: dict[str, int]) -> dict[str, int]:
    """Cable type (part ID) -> its No. in the harness sheet: the `plan_no` of the part in
    `parts.json` (`fixed`, R104 TPL-30), else the next number that no part takes, in the order
    of the part IDs."""
    out = {p: fixed[p] for p in parts if p in fixed}
    taken = set(out.values())
    n = 0
    for p in sorted(parts - set(out), key=natural_key):
        n += 1
        while n in taken:
            n += 1
        out[p] = n
    return out
