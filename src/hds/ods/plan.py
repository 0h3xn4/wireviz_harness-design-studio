# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The harness plan: one `.ods` per harness, from the WireViz harness, the sidecar and the config.

    write_plan(load_harness("bench.yml"), Path("bench_plan.ods"))

Five sheets, each printed on A4 landscape at a fixed scale (the largest whole percent, at most
100, at which the columns fit one page wide) with rows 1 to 3 (the title, the search boxes and the
column headings) repeated at the top of every page:

- *Production*: one block per connector (natural ID order, the splices last) with a heading row,
  then one row per wire end at each pin, so both ends of every wire are listed: where it goes, its
  part, colour, gauge, length (as WireViz holds it) and where the length is measured to at each
  end (`ConnectorMeta.length_to`), the label and the shield end at each end. A run of pins with no
  wire and no signal is one row "3 to 9 (spare)"; a pin with a signal and no wire is "(no wire)".
  When a wire of the harness has an EMC class (sidecar `emc_class`), the last column *EMC class*
  gives the class of each wire row (`to fill in` for a wire without one); else it is not there.
- *BOM*: the WireViz bill of materials (`wireviz.wv_bom`), its own columns and rows.
- *Pinout*: one block per connector that is not a splice, one row per pin with the sidecar pin
  data (direction, level, current, role, termination, contact part, function). When a connector
  of the harness has rows (sidecar `connectors.<c>.rows`), the last column *Pin row* gives the
  row of each pin on the face of its connector (counted from 1); it is empty for a pin in no row
  and for a connector without rows. Without rows the column is not there.
- *Test*: one continuity test per wire, with its two ends; Result and Checked by stay empty for
  the person who tests.
- *Provenance*: the Harness Design Studio and WireViz versions that made the plan, and the name
  and SHA-256 of each input file (`hds.provenance.stamp`): the `.yml`, the `.meta.yaml` and the
  config files. Names are relative to the harness folder; the sheet holds no date.

A value that neither the `.yml`, the `.meta.yaml` nor the config holds reads exactly `to fill in`:
nothing is invented. WireViz stores 0 for a cable without a length, so a length of 0 reads
`to fill in` too.

The search boxes (row 2 above some columns): a text typed there marks the cells of the column below
that contain it, through a conditional format `AND(box<>"";ISNUMBER(SEARCH(box;cell)))`; the
document turns regular expressions and wildcards off, so the text is read as typed.

The independent check of a written plan is `hds.ods.verify`; it imports nothing from here."""

from __future__ import annotations

import math
import os
from collections.abc import Sequence
from itertools import groupby
from pathlib import Path

from hds.adapter import ConnectorView, HarnessView, WireView
from hds.ods.odf import (
    Cell,
    Condition,
    Page,
    Sheet,
    Style,
    Workbook,
    column,
    write_ods,
)
from hds.provenance import ROLES, TOOL_NAME, stamp
from wireviz.wv_bom import bom_list

TO_FILL = "to fill in"
PRODUCTION, BOM, PINOUT, TEST = "Production", "BOM", "Pinout", "Test"
PROVENANCE = "Provenance"
SHEETS = (PRODUCTION, BOM, PINOUT, TEST, PROVENANCE)
DOT = " · "
SPARE = "(spare)"
NO_WIRE = "(no wire)"
OPEN_END = "open end"
NO_SHIELD = "no shield"
SPLICE = "splice"
CONTINUITY = "continuity"
NO_TEST = "no continuity test (open end)"
SEARCH_LABEL = "Search:"
HEADING_ROWS = (0, 2)  # title, search boxes, column headings: repeated on every printed page
FIRST_ROW = 3
PAGE_WIDTH_MM = 276  # A4 landscape less the margins of 10 mm, less 1 mm kept free

PRODUCTION_HEAD = (
    "Pin", "Signal", "Wire", "Goes to", "Wire part", "Colour", "Gauge", "Length", "Unit",
    "Length to (here)", "Length to (far end)", "Label", "Shield end (here)",
    "Shield end (far end)",
)  # fmt: skip
PRODUCTION_WIDTHS = (14, 24, 14, 22, 22, 14, 16, 14, 10, 20, 20, 20, 30, 30)
PRODUCTION_SEARCH = (1, 2, 3, 11)  # Signal, Wire, Goes to, Label
EMC_CLASS, EMC_CLASS_WIDTH = "EMC class", 18  # the last Production column, only when used
PINOUT_HEAD = (
    "Pin", "Signal", "Direction", "Level", "Current [A]", "Role", "Termination", "Contact part",
    "Function", "Wires",
)  # fmt: skip
PINOUT_WIDTHS = (14, 30, 20, 18, 20, 20, 22, 26, 50, 40)
PINOUT_SEARCH = (1, 8, 9)  # Signal, Function, Wires
PIN_ROW, PIN_ROW_WIDTH = "Pin row", 14  # the last Pinout column, only when a connector has rows
TEST_HEAD = ("Test", "Wire", "From", "To", "Signal", "Expected", "Result", "Checked by")
TEST_WIDTHS = (12, 18, 30, 30, 34, 50, 40, 40)
TEST_SEARCH = (1, 4)  # Wire, Signal
PROVENANCE_HEAD = ("Item", "Value", "SHA-256")
PROVENANCE_WIDTHS = (34, 80, 150)
PROVENANCE_SEARCH = (1,)  # Value
PLACEHOLDER = " (placeholder)"
BOM_WIDTHS = {"Id": 10, "Description": 90, "Qty": 14, "Unit": 14, "Designators": 50}
BOM_WIDTH = 30  # every other column of the WireViz BOM
BOM_SEARCH = ("Description", "Designators")
BOM_OPTIONAL_FROM = 5  # the columns after Designators are WireViz's optional part columns

_BLUE, _GREY, _AMBER, _YELLOW, _GREEN = "#9bc2e6", "#eeeeee", "#ffe699", "#ffff99", "#a9d18e"
TITLE = Style(bold=True, size_pt=14)
HEAD = Style(bold=True, background=_BLUE, border=True, wrap=True)
BAND = Style(bold=True, background=_GREY)
CELL = Style(border=True)
FILL = Style(background=_AMBER, border=True)
BOX = Style(background=_YELLOW, border=True)
FOUND = Style(background=_GREEN)

Value = str | int | float


# ---- small helpers ------------------------------------------------------------------------------


def natural(text: str) -> tuple[tuple[int, int | str], ...]:
    """`J2` before `J10`: digits as numbers, the rest as text."""
    out: list[tuple[int, int | str]] = []
    for digits, chars in groupby(text, key=str.isdecimal):
        piece = "".join(chars)
        out.append((1, int(piece)) if digits else (0, piece))
    return tuple(out)


def _figure(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else repr(v)


def _or_fill(v: object) -> Value:
    if v is None or v == "":
        return TO_FILL
    if isinstance(v, int | float) and not isinstance(v, bool):
        return v
    return str(v)


def _cell(v: Value) -> Cell:
    return Cell(v, FILL if v == TO_FILL else CELL)


def _wire_key(w: WireView) -> tuple[object, ...]:
    return (natural(w.cable), w.wire == "s", natural(w.wire))


def print_scale(widths: Sequence[float]) -> int:
    """The largest whole percent, from 10 to 100, at which the columns print one page wide."""
    total = sum(widths)
    if total <= 0:
        return 100
    return min(100, max(10, math.floor(PAGE_WIDTH_MM * 100 / total)))


def search_formula(c: int) -> str:
    """True for a cell of column `c` that holds the text of the search box above it (row 2)."""
    box, first = f"[.${column(c)}$2]", f"[.{column(c)}{FIRST_ROW + 1}]"
    return f'AND({box}<>"";ISNUMBER(SEARCH({box};{first})))'


def _sheet(
    view: HarnessView,
    name: str,
    head: Sequence[str],
    widths: Sequence[float],
    search: Sequence[int],
    body: list[tuple[Cell | None, ...]],
) -> Sheet:
    """A sheet with the three heading rows, the body, the search boxes and the print set-up."""
    title = f"{view.name}{DOT}{name}"
    search_row: list[Cell | None] = [Cell(SEARCH_LABEL, Style(bold=True))]
    search_row += [None] * (len(head) - 1)
    for c in search:
        search_row[c] = Cell("", BOX)
    rows = [(Cell(title, TITLE),), tuple(search_row), tuple(Cell(h, HEAD) for h in head), *body]
    last = max(len(rows), FIRST_ROW + 1)
    conditions = tuple(
        Condition(f"{column(c)}{FIRST_ROW + 1}:{column(c)}{last}", search_formula(c), FOUND)
        for c in search
    )
    return Sheet(
        name=name,
        rows=tuple(rows),
        widths=tuple(widths),
        page=Page("A4", True, print_scale(widths), title),
        print_range=f"A1:{column(len(head) - 1)}{last}",
        conditions=conditions,
        repeat_rows=HEADING_ROWS,
    )


# ---- Production -----------------------------------------------------------------------------


def connector_heading(c: ConnectorView, full: bool = False) -> str:
    """The heading of a connector block; `full` adds the data of the Pinout sheet."""
    m = c.meta
    kind = SPLICE if c.is_splice else "connector"
    typ = " ".join(x for x in (c.type, c.subtype) if x) or TO_FILL
    parts = [c.id, kind, f"type: {typ}", f"part: {m.part_id or TO_FILL}"]
    if not c.is_splice:
        parts.append(f"mates: {m.mates_device or TO_FILL} / {m.mates_connector or TO_FILL}")
        parts.append(f"length to: {m.length_to or TO_FILL}")
    if full:
        depth = TO_FILL if m.depth_mm is None else _figure(m.depth_mm)
        cycles = TO_FILL if m.max_mating_cycles is None else str(m.max_mating_cycles)
        parts += [
            f"manufacturer: {m.manufacturer or TO_FILL}",
            f"ICD: {m.icd_doc or TO_FILL} version {m.icd_version or TO_FILL}",
            f"depth [mm]: {depth}",
            f"max mating cycles: {cycles}",
        ]
    return DOT.join(parts)


def _length_to(c: ConnectorView | None) -> Value:
    if c is None:
        return OPEN_END
    return _or_fill(c.meta.length_to)


def _shield_end(view: HarnessView, w: WireView, end: str) -> Value:
    """How the shield ends at end `a` (from) or `b` (to): the wire's own sidecar record first,
    then the record of the cable's shield (wire `s`)."""
    if not any(c.shield for c in view.cables() if c.id == w.cable):
        return NO_SHIELD
    records = (w.meta, view.meta.wire(w.cable, "s"))
    kind = next(
        (getattr(r, f"shield_end_{end}") for r in records if getattr(r, f"shield_end_{end}")), None
    )
    pin = next(
        (getattr(r, f"shield_pin_{end}") for r in records if getattr(r, f"shield_pin_{end}")), None
    )
    if not kind:
        return TO_FILL
    return f"{kind} (pin {pin})" if pin else str(kind)


def _goes_to(view: HarnessView, cid: str | None, pin: str | None) -> str:
    if cid is None:
        return OPEN_END
    far = view.connector(cid)
    return f"{cid}.{pin} ({SPLICE})" if far is not None and far.is_splice else f"{cid}.{pin}"


def _wire_row(
    view: HarnessView, here: ConnectorView, pin: str, w: WireView, end: str
) -> tuple[Cell, ...]:
    far_cid, far_pin = (w.to_connector, w.to_pin) if end == "a" else (w.from_connector, w.from_pin)
    far = view.connector(far_cid) if far_cid is not None else None
    signal = view.signal_of(here.id, pin) or view.signal_of(far_cid, far_pin)
    given = w.length > 0
    gauge = None
    if w.gauge and not w.is_shield:
        gauge = f"{w.gauge} {w.gauge_unit}" if w.gauge_unit else w.gauge
    values: tuple[Value, ...] = (
        pin,
        _or_fill(signal),
        w.id,
        _goes_to(view, far_cid, far_pin),
        _or_fill(w.meta.part_id),
        _or_fill(w.colour),
        _or_fill(gauge),
        round(w.length, 9) if given else TO_FILL,
        _or_fill(w.length_unit) if given else TO_FILL,
        _length_to(here),
        _length_to(far),
        _or_fill(w.meta.label or w.label),
        _shield_end(view, w, end),
        _shield_end(view, w, "b" if end == "a" else "a"),
    )
    if has_emc_class(view):
        values += (_or_fill(w.meta.emc_class),)
    return tuple(_cell(v) for v in values)


def _plain_row(pin: str, signal: str, what: str) -> tuple[Cell, ...]:
    return (Cell(pin, CELL), Cell(signal, CELL), Cell(what, CELL))


def _close_run(body: list[tuple[Cell | None, ...]], spare: list[str]) -> None:
    """A run of spare pins as one row "3 to 9"; `to` and not a dash: a pin name may hold one."""
    if spare:
        text = spare[0] if len(spare) == 1 else f"{spare[0]} to {spare[-1]}"
        body.append(_plain_row(text, "", SPARE))
        spare.clear()


def production_body(view: HarnessView) -> list[tuple[Cell | None, ...]]:
    wires = view.wires()
    body: list[tuple[Cell | None, ...]] = []
    for c in sorted(view.connectors(), key=lambda x: (x.is_splice, natural(x.id))):
        body.append((Cell(connector_heading(c), BAND),))
        spare: list[str] = []
        for p in c.pins:
            ends = [(w, "a") for w in wires if (w.from_connector, w.from_pin) == (c.id, p)]
            ends += [(w, "b") for w in wires if (w.to_connector, w.to_pin) == (c.id, p)]
            ends.sort(key=lambda e: (_wire_key(e[0]), e[1]))
            signal = c.signals.get(p, "")
            if not ends and not signal:
                spare.append(p)
                continue
            _close_run(body, spare)
            if not ends:
                body.append(_plain_row(p, signal, NO_WIRE))
            for w, end in ends:
                body.append(_wire_row(view, c, p, w, end))
        _close_run(body, spare)
    return body


# ---- BOM, Pinout, Test --------------------------------------------------------------------------


def bom_table(view: HarnessView) -> tuple[list[str], list[tuple[Value, ...]]]:
    """The WireViz BOM: its headings and its rows, the Id and Qty as numbers, an empty part
    column (P/N, Manufacturer, MPN, Supplier, SPN) as `to fill in`."""
    entries = view.harness.bom()
    table = bom_list(entries)
    head = [str(h) for h in table[0]]
    rows: list[tuple[Value, ...]] = []
    for entry, texts in zip(entries, table[1:], strict=True):
        row: list[Value] = []
        for i, (h, text) in enumerate(zip(head, texts, strict=True)):
            if h == "Id":
                row.append(int(entry["id"]))
            elif h == "Qty":
                row.append(entry["qty"])
            elif i >= BOM_OPTIONAL_FROM:
                row.append(_or_fill(text))
            else:
                row.append(str(text))
        rows.append(tuple(row))
    return head, rows


def has_emc_class(view: HarnessView) -> bool:
    """True when a wire has an EMC class in the sidecar: the Production sheet then has the
    column EMC class."""
    return any(w.meta.emc_class for w in view.wires())


def has_rows(view: HarnessView) -> bool:
    """True when a connector (not a splice) has rows in the sidecar: the Pinout sheet then has
    the column Pin row."""
    return any(c.meta.rows is not None for c in view.connectors() if not c.is_splice)


def pinout_body(view: HarnessView) -> list[tuple[Cell | None, ...]]:
    wires = view.wires()
    rows = has_rows(view)
    body: list[tuple[Cell | None, ...]] = []
    for c in sorted((x for x in view.connectors() if not x.is_splice), key=lambda x: natural(x.id)):
        body.append((Cell(connector_heading(c, full=True), BAND),))
        for p in c.pins:
            m = c.pin(p)
            at = (c.id, p)
            here = sorted(
                {
                    w.id: w
                    for w in wires
                    if at in ((w.from_connector, w.from_pin), (w.to_connector, w.to_pin))
                }.values(),
                key=_wire_key,
            )
            values: tuple[Value, ...] = (
                p,
                _or_fill(c.signals.get(p)),
                _or_fill(m.direction),
                _or_fill(m.level),
                _or_fill(m.current_a),
                _or_fill(m.role),
                _or_fill(m.termination),
                _or_fill(m.contact_part),
                _or_fill(m.function),
                ", ".join(w.id for w in here) or NO_WIRE,
            )
            if rows:
                row = c.meta.rows.row_of(p) if c.meta.rows is not None else None
                values += ("" if row is None else row,)
            body.append(tuple(_cell(v) for v in values))
    return body


def _end_text(cid: str | None, pin: str | None) -> str:
    return OPEN_END if cid is None else f"{cid}.{pin}"


def continuity_body(view: HarnessView) -> list[tuple[Cell | None, ...]]:
    body: list[tuple[Cell | None, ...]] = []
    for n, w in enumerate(sorted(view.wires(), key=_wire_key), 1):
        both = w.from_connector is not None and w.to_connector is not None
        signal = view.signal_of(w.from_connector, w.from_pin) or view.signal_of(
            w.to_connector, w.to_pin
        )
        values: tuple[Value, ...] = (
            n,
            w.id,
            _end_text(w.from_connector, w.from_pin),
            _end_text(w.to_connector, w.to_pin),
            _or_fill(signal),
            CONTINUITY if both else NO_TEST,
        )
        body.append((*(_cell(v) for v in values), Cell("", CELL), Cell("", CELL)))
    return body


def provenance_body(view: HarnessView) -> list[tuple[Cell | None, ...]]:
    """The versions, then one row per input file: its role, its name and its SHA-256."""
    st = stamp(view)
    rows: list[tuple[Value, ...]] = [
        ("Made by", f"{TOOL_NAME} {st['tool_version']}", ""),
        ("WireViz", f"WireViz {st['wireviz_version']}", ""),
    ]
    for i in st["inputs"]:
        flag = PLACEHOLDER if i.get("placeholder") else ""
        rows.append((ROLES[i["role"]], f"{i['file']}{flag}", i["sha256"]))
    return [tuple(Cell(v, CELL) for v in row) for row in rows]


# ---- the workbook ---------------------------------------------------------------------------


def plan_workbook(view: HarnessView) -> Workbook:
    head, bom_rows = bom_table(view)
    bom_widths = [BOM_WIDTHS.get(h, BOM_WIDTH) for h in head]
    bom_search = [head.index(h) for h in BOM_SEARCH if h in head]
    pin_row = (PIN_ROW,) if has_rows(view) else ()
    pin_row_width = (PIN_ROW_WIDTH,) if pin_row else ()
    emc = (EMC_CLASS,) if has_emc_class(view) else ()
    emc_width = (EMC_CLASS_WIDTH,) if emc else ()
    sheets = (
        _sheet(
            view, PRODUCTION, (*PRODUCTION_HEAD, *emc), (*PRODUCTION_WIDTHS, *emc_width),
            PRODUCTION_SEARCH, production_body(view),
        ),
        _sheet(
            view, BOM, head, bom_widths, bom_search,
            [tuple(_cell(v) for v in row) for row in bom_rows],
        ),
        _sheet(
            view, PINOUT, (*PINOUT_HEAD, *pin_row), (*PINOUT_WIDTHS, *pin_row_width),
            PINOUT_SEARCH, pinout_body(view),
        ),
        _sheet(view, TEST, TEST_HEAD, TEST_WIDTHS, TEST_SEARCH, continuity_body(view)),
        _sheet(
            view, PROVENANCE, PROVENANCE_HEAD, PROVENANCE_WIDTHS, PROVENANCE_SEARCH,
            provenance_body(view),
        ),
    )  # fmt: skip
    return Workbook(f"{view.name} harness plan", sheets)


def plan_bytes(view: HarnessView) -> bytes:
    """The `.ods` bytes of the plan: the same view always gives the same bytes."""
    return write_ods(plan_workbook(view))


def write_plan(view: HarnessView, out_path: Path) -> Path:
    """Write the harness plan of `view` to `out_path` (an `.ods`) and return the path."""
    out = Path(out_path)
    data = plan_bytes(view)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, out)
    return out
