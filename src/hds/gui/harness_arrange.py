# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Arrange of the Harness tab (R104 TPL-20): where each block of the canvas goes, in three
columns, as the connection overview places its boxes.

    places = arrange(doc, sizes)   # connector -> (x, y), the top left corner of its block

- **Left**: the connectors of the near end, **middle**: the splices and solder joints,
  **right**: the connectors of the far end. The ends are those of the 5.3 harness sheet and the
  connection overview (`hds.harness_sides`: the inputs of a joint near, its outputs far, or the
  sidecar `plan_side`). A harness without splices or joints has two columns.
- **Order** (top to bottom): that of the connection overview (`hds.overview.column_order`): the
  near connectors in natural order, the joints by the mean place of the blocks they reach, the
  far connectors by the mean place of the near blocks they reach. Fewer wires cross.
- **Height**: the near column stands from the top; a joint and a far block go as near as they
  can to the middle of the blocks they are wired to, never over the block above them.
- The near blocks stand flush right and the far blocks flush left, so that the wires leave and
  enter the columns at one line; the channels between the columns are `CHANNEL` wide.

`walk_order` is the order that Tab walks the blocks (R109): the columns of Arrange, near,
middle, far, each top to bottom as the blocks stand on the canvas now (left to right on one
height), so that the walk follows Arrange and a block moved by hand where it is drawn.

`room_below` makes room for a block that grows (V645-B-02): "+ pin" or the Pins field of the
Inspector adds rows to a block, and the blocks under it move down as far as the new rows need,
so that the block never grows over the block below it (where the next click on "+ pin" would
select the other connector).

It imports no Qt: the canvas gives the size of each block. It reads the document in the editor
(the unsaved edits too) through a light view with what `harness_sides` reads, so that a harness
of 20,000 wires is arranged without a WireViz parse (REQ-PERF-01). It writes nothing; the canvas
saves the places in the sidecar `layout`, as a move by hand does."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from hds.harness_sides import SideConnector, SideWire, harness_sides
from hds.overview import column_order

if TYPE_CHECKING:
    from hds.meta import ConnectorMeta
    from hds.yaml_writer import HarnessDoc

CHANNEL = 240.0  # the room for the wires between two columns
ROW_GAP = 30.0  # the space between two blocks of a column
Size = tuple[float, float]  # width, height


@dataclass(frozen=True)
class _Connector:
    id: str
    is_splice: bool
    is_joint: bool
    pins: tuple[str, ...]
    meta: ConnectorMeta


@dataclass(frozen=True)
class _Wire:
    id: str
    from_connector: str | None
    from_pin: str | None
    to_connector: str | None
    to_pin: str | None


class DocumentSides:
    """The document in the editor as `harness_sides` reads it: a joint is a connector with the
    sidecar `joint: true` and a splice one with `style: simple`, as in `hds.adapter`; a wire
    written in two connection sets is one wire (`HarnessDoc.joined_wires`)."""

    def __init__(self, doc: HarnessDoc) -> None:
        self._connectors: list[SideConnector] = []
        for cid, c in doc.connectors.items():
            joint = doc.is_joint(cid)
            self._connectors.append(
                _Connector(
                    cid,
                    c.get("style") == "simple" or joint,
                    joint,
                    tuple(doc.pins(cid)),
                    doc.meta.connector(cid),
                )
            )
        self._wires: list[SideWire] = [
            _Wire(w.id, w.from_connector, w.from_pin, w.to_connector, w.to_pin)
            for w in doc.joined_wires()
        ]

    def connectors(self) -> Sequence[SideConnector]:
        return self._connectors

    def wires(self) -> Sequence[SideWire]:
        return self._wires


def columns(view: DocumentSides) -> tuple[list[str], list[str], list[str]]:
    """The connectors of the left, middle and right column, each top to bottom."""
    sides = harness_sides(view)
    joints = [c.id for c in view.connectors() if c.is_splice]
    pairs = [(w.from_connector, w.to_connector) for w in view.wires()]
    return column_order(list(sides.near), list(sides.far), joints, pairs)


def _stack(
    ids: list[str],
    sizes: Mapping[str, Size],
    want: Mapping[str, float],
    top: float = 0.0,
) -> dict[str, float]:
    """The top of each block of a column, in order: at the wanted middle `want` (else right
    under the block above), never over the block above."""
    out: dict[str, float] = {}
    y = top
    for cid in ids:
        h = sizes[cid][1]
        at = want[cid] - h / 2 if cid in want else y
        out[cid] = max(at, y)
        y = out[cid] + h + ROW_GAP
    return out


def arrange(doc: HarnessDoc, sizes: Mapping[str, Size]) -> dict[str, tuple[float, float]]:
    """The top left corner of the block of each connector of `doc` (see the module text).
    `sizes`: the width and height of each block."""
    if not doc.connectors:
        return {}
    view = DocumentSides(doc)
    left, middle, right = columns(view)
    links: dict[str, list[str]] = defaultdict(list)  # one entry per wire: more wires, more pull
    for w in view.wires():
        a, b = w.from_connector, w.to_connector
        if a is not None and b is not None and a != b:
            links[a].append(b)
            links[b].append(a)
    tops = _stack(left, sizes, {})
    mids: dict[str, float] = {cid: tops[cid] + sizes[cid][1] / 2 for cid in left}

    def wanted(ids: list[str]) -> dict[str, float]:
        out = {}
        for cid in ids:
            seen = [mids[n] for n in links[cid] if n in mids]
            if seen:
                out[cid] = sum(seen) / len(seen)
        return out

    tops |= _stack(middle, sizes, wanted(middle))
    mids |= {cid: tops[cid] + sizes[cid][1] / 2 for cid in middle}
    tops |= _stack(right, sizes, wanted(right))
    width = [max((sizes[c][0] for c in ids), default=0.0) for ids in (left, middle, right)]
    x_mid = width[0] + CHANNEL
    x_right = x_mid + (width[1] + CHANNEL if middle else 0.0)
    out: dict[str, tuple[float, float]] = {}
    for cid in left:
        out[cid] = (width[0] - sizes[cid][0], tops[cid])
    for cid in middle:
        out[cid] = (x_mid + (width[1] - sizes[cid][0]) / 2, tops[cid])
    for cid in right:
        out[cid] = (x_right, tops[cid])
    return out


Rect = tuple[float, float, float, float]  # x, y of the top left corner, width, height


def room_below(rects: Mapping[str, Rect], grow: Mapping[str, float]) -> dict[str, float]:
    """The new top of each block that must move down when the blocks of `grow` grow that much
    higher (V645-B-02). A block under a grown or moved block (side by side with it, below its
    bottom edge) keeps its distance to it up to `ROW_GAP`: one nearer than the growth moves
    down, and so do the blocks under that one, in turn. A block far enough below, one beside
    the column and one that overlapped the block already does not move. `rects`: the place and
    size of each block."""
    grow = {c: g for c, g in grow.items() if g > 0 and c in rects}
    if not grow:
        return {}
    first = min(rects[c][1] for c in grow)
    moved: list[tuple[Rect, Rect]] = []  # (where the block was, where it is now)
    out: dict[str, float] = {}
    for cid in sorted((c for c in rects if rects[c][1] >= first), key=lambda c: rects[c][1]):
        x, y, w, h = rects[cid]
        top = y
        for (_, wy, _, wh), (nx, ny, nw, nh) in moved:
            beside = x < nx + nw and nx < x + w
            if beside and y >= wy + wh:  # under it, not over it already
                top = max(top, ny + nh + min(ROW_GAP, y - (wy + wh)))
        if top > y:
            out[cid] = top
        if top > y or cid in grow:
            moved.append(((x, y, w, h), (x, top, w, h + grow.get(cid, 0.0))))
    return out


SIDES = ("near", "middle", "far")  # the columns of Arrange, left to right


def walk_order(
    cols: tuple[list[str], list[str], list[str]], places: Mapping[str, tuple[float, float]]
) -> list[tuple[str, str | None]]:
    """The stops of Tab on the Harness tab (R109): (connector, column) for each connector of
    `places` (its top left corner now), the columns `cols` (`columns`) in the order near,
    middle, far, each top to bottom and then left to right; a connector that no column holds
    comes last, with the column None."""
    out: list[tuple[str, str | None]] = []
    seen: set[str] = set()

    def by_place(cid: str) -> tuple[float, float, str]:
        x, y = places[cid]
        return (y, x, cid)

    for side, ids in zip(SIDES, cols, strict=True):
        here = sorted((c for c in ids if c in places and c not in seen), key=by_place)
        seen.update(here)
        out += [(c, side) for c in here]
    rest = sorted((c for c in places if c not in seen), key=by_place)
    return out + [(c, None) for c in rest]


__all__ = [
    "CHANNEL",
    "ROW_GAP",
    "SIDES",
    "DocumentSides",
    "Rect",
    "arrange",
    "columns",
    "room_below",
    "walk_order",
]
