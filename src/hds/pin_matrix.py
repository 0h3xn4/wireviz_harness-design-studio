# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The Pin matrix of a harness as rows of text: the quick review table of the Workbench.

    matrix = pin_matrix(view)        # view: a `HarnessView` (hds.adapter)
    matrix.head                      # the column headings
    for row in matrix.rows: ...      # row.kind: "heading", "far" or "pin"; row.cells: texts

It is the content of the sheet *Pin matrix* of the harness plan (`hds.ods`), cell for cell, as
text: one block per connector or splice that is the A end (from) of a wire, in the order of the
plan (natural ID order, the splices last). A block is a heading row, a row with the names of the
far connectors over their column pairs, then a row per wire at each pin where the wire starts:
pin, pin label, wire, colour, colour name, gauge, length in mm, and the pin and pin label at its
far end in the column pair of that far end. A pin with no wire reads `not connected`; a pin
where wires only end (B) names them (`B end: W1:2`). A value that the harness does not hold
reads `to fill in`, as in the plan; nothing is invented.

The plan writes its sheet from `hds.ods.plan`; this module is below it (the Workbench reads it
and must not import the plan). `tests/test_pin_matrix_rows.py` checks that both give the same
cells for the example harnesses."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from itertools import groupby
from typing import Literal

from hds.adapter import ConnectorView, HarnessView, WireView, snapshot
from wireviz.wv_colors import _color_full

TO_FILL = "to fill in"
OPEN_END = "open end"
NOT_CONNECTED = "not connected"
B_END = "B end: "
SPLICE = "splice"
DOT = " · "
HEAD = (
    "Pin",
    "Pin label",
    "Wire",
    "Colour",
    "Colour name",
    "Gauge",
    "Length [mm] (end to end)",
)
MM_PER_UNIT = {"mm": 1, "cm": 10, "m": 1000}  # by definition
FAR_HEAD = ("Far end {n}: pin", "Far end {n}: pin label")

RowKind = Literal["heading", "far", "pin"]


@dataclass(frozen=True)
class MatrixRow:
    """One row of the Pin matrix. `cells` are the texts from the first column ("" for an empty
    cell; a heading row has one cell). `connector` is the connector of the block; `wire` is
    (cable, wire) for a row of a wire, else None."""

    kind: RowKind
    connector: str
    cells: tuple[str, ...]
    wire: tuple[str, str] | None = None


@dataclass(frozen=True)
class PinMatrix:
    head: tuple[str, ...]
    rows: tuple[MatrixRow, ...]


def natural(text: str) -> tuple[tuple[int, int | str], ...]:
    """`J2` before `J10`: digits as numbers, the rest as text (the order of the plan)."""
    out: list[tuple[int, int | str]] = []
    for digits, chars in groupby(text, key=str.isdecimal):
        piece = "".join(chars)
        out.append((1, int(piece)) if digits else (0, piece))
    return tuple(out)


def colour_name(code: str | None) -> str:
    """The name of a WireViz colour code in the words of WireViz: `RD` -> `red`, `GNYE` ->
    `green/yellow`. A code that WireViz does not know (or a hex colour) is given as it is."""
    code = (code or "").strip()
    if not code or code.startswith("#") or len(code) % 2:
        return code
    parts = [code[i : i + 2] for i in range(0, len(code), 2)]
    if not all(x in _color_full for x in parts):
        return code
    return "/".join(_color_full[x] for x in parts)


def number_text(value: float) -> str:
    """A number as the plan shows it: `2` for 2.0, else the shortest exact text."""
    v = round(float(value), 9)
    return str(int(v)) if v.is_integer() else repr(v)


def _or_fill(value: object) -> str:
    return TO_FILL if value is None or value == "" else str(value)


def _gauge(w: WireView) -> str:
    gauge = None
    if w.gauge and not w.is_shield:
        gauge = f"{w.gauge} {w.gauge_unit}" if w.gauge_unit else w.gauge
    return _or_fill(gauge)


def length_mm(length: float, unit: str | None) -> str:
    """A length (more than 0) in mm, as the plan shows it: `1200` for 1.2 m; a length in a unit
    other than mm, cm or m as written, with its unit (`3 ft`)."""
    per = MM_PER_UNIT.get(unit or "")
    if per is None:
        return f"{number_text(length)} {unit or TO_FILL}"
    mm = Decimal(repr(round(float(length), 9))) * per
    return number_text(float(mm))


def _length(w: WireView) -> str:
    return length_mm(w.length, w.length_unit) if w.length > 0 else TO_FILL


def _wire_key(w: WireView) -> tuple[object, ...]:
    return (natural(w.cable), w.wire == "s", natural(w.wire))


def _far_key(cid: str | None) -> tuple[int, tuple[tuple[int, int | str], ...]]:
    return (1, ()) if cid is None else (0, natural(cid))


def blocks(view: HarnessView) -> list[tuple[ConnectorView, list[str | None]]]:
    """The connectors that are the A end of a wire, in the order of the plan, each with its far
    connectors (None for an open end) in natural order."""
    far: dict[str, set[str | None]] = {}
    for w in view.wires():
        if w.from_connector is not None:
            far.setdefault(w.from_connector, set()).add(w.to_connector)
    out = []
    for c in sorted(view.connectors(), key=lambda x: (x.is_splice, natural(x.id))):
        if c.id in far:
            out.append((c, sorted(far[c.id], key=_far_key)))
    return out


def head(pairs: int) -> tuple[str, ...]:
    """The column headings for `pairs` far-end column pairs."""
    out = list(HEAD)
    for n in range(1, pairs + 1):
        out += [h.format(n=n) for h in FAR_HEAD]
    return tuple(out)


def _pad(cells: Sequence[str], width: int) -> tuple[str, ...]:
    return (*cells, *([""] * (width - len(cells))))


def pin_matrix(view: HarnessView) -> PinMatrix:
    """The Pin matrix of `view` (see the module text)."""
    view = snapshot(view)  # each list once: fast for 2,000 wires and more
    found = blocks(view)
    columns = head(max((len(f) for _c, f in found), default=0))
    starts: dict[tuple[str, str], list[WireView]] = {}
    ends_b: dict[tuple[str, str], list[str]] = {}
    for w in sorted(view.wires(), key=_wire_key):
        if w.from_connector is not None and w.from_pin is not None:
            starts.setdefault((w.from_connector, w.from_pin), []).append(w)
        if w.to_connector is not None and w.to_pin is not None:
            ends_b.setdefault((w.to_connector, w.to_pin), []).append(w.id)
    rows: list[MatrixRow] = []
    fixed = len(HEAD)
    for c, fars in found:
        names = [OPEN_END if f is None else f for f in fars]
        kind = SPLICE if c.is_splice else "connector"
        typ = " ".join(x for x in (c.type, c.subtype) if x) or TO_FILL
        heading = DOT.join((c.id, kind, f"type: {typ}", f"far ends: {', '.join(names)}"))
        rows.append(MatrixRow("heading", c.id, (heading,)))
        sub = [""] * fixed
        for name in names:
            sub += [f"{name}: pin", f"{name}: pin label"]
        rows.append(MatrixRow("far", c.id, _pad(sub, len(columns))))
        column = {f: fixed + 2 * i for i, f in enumerate(fars)}
        for p in sorted(c.pins, key=natural):
            label = c.signals.get(p, "")
            here = starts.get((c.id, p), [])
            if not here:
                arriving = ends_b.get((c.id, p))
                what = B_END + ", ".join(arriving) if arriving else NOT_CONNECTED
                rows.append(MatrixRow("pin", c.id, _pad((p, label, what), len(columns))))
                continue
            for w in here:
                cells = [
                    p,
                    label,
                    w.id,
                    _or_fill(w.colour),
                    colour_name(w.colour),
                    _gauge(w),
                    _length(w),
                ]
                cells += [""] * (column[w.to_connector] - len(cells))
                if w.to_connector is None:
                    cells += [OPEN_END, ""]
                else:
                    cells += [str(w.to_pin), view.signal_of(w.to_connector, w.to_pin) or ""]
                rows.append(
                    MatrixRow("pin", c.id, _pad(cells, len(columns)), (w.cable, str(w.wire)))
                )
    return PinMatrix(columns, tuple(rows))
