# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Where each pin of a connector sits on a picture of its face: the geometry of the pin face view
(roadmap R101; the Inspector draws it, the connection overview of R102 draws it into a PDF).

    face = face_places(parse_rows("1:5 / 6:9"), "socket_face")
    [(p.pin, p.x, p.y) for p in face.places]   # in pitches, (0, 0) at the top left

It reads only the rows that the person who knows the insert wrote (`hds.pin_rows`); nothing here
guesses a layout, and a connector without rows has no face.

**The convention of the rows.** The rows of the sidecar (`connectors.<c>.rows`) are read as the
**mating face of the pin (male) insert**, seen from the front: row 1 is at the top, and the pins
of a row run from left to right in the order that the row lists them (for `(rings)`: ring 1 is
the outer ring, and its pins run clockwise from the top).

**The three sides** (`SIDES`):

- `pin_face`: the mating face of the pin insert, as the rows are written;
- `socket_face`: the mating face of the socket (female) insert. It faces the pin face, so it is
  the pin face mirrored left to right;
- `wire_side`: the rear of the insert of THIS connector, where the wires go in. It is the mirror
  of the connector's own mating face: for a pin insert the mirror of the pin face; for a socket
  insert the mirror of the socket face, which is the pin face again.

The one place that decides about the mirror is `is_mirrored(side, insert)`; `mirror()` is the one
function that mirrors. Nothing else turns a face.

**The layout.** The rows are one pitch apart. A row is centred on the longest row, and each next
row is offset by half a pitch to the row above (the staggered rows of a D-type insert: 5 over 4,
19 over 18, 17, 16 and 17). When centring does not give that offset (a row as long as the row
above, or two pins shorter), the row moves half a pitch. For the rows of a high-density D-sub
insert of MIL-DTL-24308 (arrangement 2, exactly 5, 5 and 5; 9, 9 and 8; 15, 15 and 14; or 21, 21
and 20 pins: `HD_DSUB_ROWS`) it moves to the **left**, so that row 2 is half a pitch left of row 1
and row 3 starts under pin 1 on the pin face (VAL3-04; `tests/test_pin_face_mil24308.py` holds
the figures of the standard). Any other such layout (a two-row header of 5 and 5, say) moves to
the right, as in 6.45 and before: the rows text cannot say whether such rows are staggered at all
or in line, and no reference tells it, so HDS keeps what it drew before. Rings are concentric
circles, at least one pitch apart along a ring and between rings; a ring of one pin is the
centre.

**The colours.** `group_of` gives the colour group of a pin: the role class of its net, as the
connection overview of R102 reads it (`hds.overview.role_class`: power, return, signal, shield),
else its signal name, else none. A role class always has the colour of that class (the same as
in the overview, whatever the order of the pins), so a colour means the same on every connector.
`group_slots` gives the signal names a place in the face palette, in the order they first appear
on the face, and never a place twice: the names past the end of the palette get none (a neutral
fill with a second mark; the legend and the tooltip name them). The groups only colour the
picture; they say nothing about engineering values (rule 5).
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Literal

from hds.pin_rows import RowLayout

Side = Literal["pin_face", "socket_face", "wire_side"]
Insert = Literal["pin", "socket"]
SIDES: tuple[Side, ...] = ("pin_face", "socket_face", "wire_side")
INSERTS: tuple[Insert, ...] = ("pin", "socket")
ROW_PITCH = 1.0  # the distance between two rows, in pitches
STAGGER = 0.5  # the offset of each next row, in pitches
#: the pins per row of the high-density D-sub inserts of MIL-DTL-24308K Appendix A, arrangement
#: 2, shells 1 to 4 (DE-15, DA-26, DB-44, DC-62): row 2 sits half a pitch LEFT of row 1 on the
#: pin face, and row 3 starts under pin 1 (VAL3-04). Only rows with exactly these counts are
#: drawn so; every other layout keeps the stagger of before (see the module text).
HD_DSUB_ROWS: frozenset[tuple[int, ...]] = frozenset(
    {(5, 5, 5), (9, 9, 8), (15, 15, 14), (21, 21, 20)}
)


@dataclass(frozen=True)
class PinPlace:
    """One pin on the face: its name, its row (from 1 at the top, or the outer ring), its place
    in the row as the rows list it (from 0), and its centre in pitches from the top left of the
    face."""

    pin: str
    row: int
    index: int
    x: float
    y: float


@dataclass(frozen=True)
class Face:
    """The pins of a face, seen from `side`. `width` and `height` (in pitches) hold the centres of
    all pins: every centre is in [0, width] x [0, height]. `mirrored` is true when the picture is
    the rows mirrored left to right."""

    places: tuple[PinPlace, ...]
    side: Side
    insert: Insert
    rings: bool
    mirrored: bool
    width: float
    height: float

    def place_of(self, pin: str) -> PinPlace | None:
        return next((p for p in self.places if p.pin == pin), None)


#: the words of a WireViz subtype (without regard to case) that name the insert. As in
#: MIL-DTL-83513, a receptacle carries sockets and a plug carries pins; a connector whose
#: receptacle carries pins is given the subtype `male` or `pin`.
INSERT_WORDS: dict[str, Insert] = {
    "female": "socket",
    "socket": "socket",
    "receptacle": "socket",
    "f": "socket",
    "male": "pin",
    "pin": "pin",
    "plug": "pin",
    "m": "pin",
}


def insert_of(subtype: object) -> Insert | None:
    """The insert of a connector from its WireViz `subtype` (WireViz has no gender field):
    `socket` for female, socket, receptacle or F; `pin` for male, pin, plug or M (any case);
    None when the subtype says neither: the insert is not known, and no side is named."""
    return INSERT_WORDS.get(str(subtype or "").strip().casefold())


def default_side(subtype: object) -> Side | None:
    """The side shown first: the mating face of the connector's own insert (None when the
    insert is not known)."""
    insert = insert_of(subtype)
    return None if insert is None else "socket_face" if insert == "socket" else "pin_face"


def face_view(subtype: object) -> tuple[Side, Insert]:
    """The side and the insert that a face is drawn with: the connector's own mating face, or,
    when the insert is not known, the rows as they are written (the pin face; the title then
    says that the insert is not known)."""
    return default_side(subtype) or "pin_face", insert_of(subtype) or "pin"


def is_mirrored(side: Side, insert: Insert = "pin") -> bool:
    """True when `side` shows the rows mirrored left to right (see the module text): the socket
    face always; the wire side of a pin insert; never the pin face or the wire side of a socket
    insert. The one place that decides it."""
    if side == "pin_face":
        return False
    if side == "socket_face":
        return True
    return insert == "pin"


def mirror(places: Iterable[PinPlace], width: float) -> tuple[PinPlace, ...]:
    """The places mirrored left to right inside a face `width` pitches wide. The one function
    that mirrors."""
    return tuple(replace(p, x=width - p.x) for p in places)


def _row_places(layout: RowLayout) -> list[PinPlace]:
    longest = max(len(r) for r in layout.rows)
    # a high-density D-sub of MIL-DTL-24308 moves such a row to the left (VAL3-04); any other
    # layout to the right, as before: no reference tells its stagger, so it does not change
    step = -STAGGER if tuple(len(r) for r in layout.rows) in HD_DSUB_ROWS else STAGGER
    out: list[PinPlace] = []
    for r, row in enumerate(layout.rows):
        offset = (longest - len(row)) / 2  # centred on the longest row
        if (offset - r * STAGGER) % 1:  # not half a pitch from the row above: shift it
            offset += step
        out += [PinPlace(name, r + 1, i, offset + i, r * ROW_PITCH) for i, name in enumerate(row)]
    left = min(p.x for p in out)
    return [replace(p, x=p.x - left) for p in out]


def _ring_radius(n: int) -> float:
    """The least radius of a ring of `n` pins with one pitch between two pins next to each
    other (0 for one pin: the centre)."""
    return 0.0 if n <= 1 else 1 / (2 * math.sin(math.pi / n))


def _ring_places(layout: RowLayout) -> list[PinPlace]:
    radii: list[float] = []
    for row in reversed(layout.rows):  # from the inner ring outwards
        least = _ring_radius(len(row))
        radii.append(max(least, radii[-1] + ROW_PITCH) if radii else least)
    radii.reverse()  # ring 1 is the outer ring
    outer = radii[0]
    out: list[PinPlace] = []
    for r, (row, radius) in enumerate(zip(layout.rows, radii, strict=True)):
        for i, name in enumerate(row):
            angle = 2 * math.pi * i / len(row)  # clockwise from the top
            x = outer + radius * math.sin(angle)
            y = outer - radius * math.cos(angle)
            out.append(PinPlace(name, r + 1, i, round(x, 9), round(y, 9)))
    return out


def face_places(layout: RowLayout, side: Side = "pin_face", insert: Insert = "pin") -> Face:
    """The face of `layout` seen from `side`, for a connector with the insert `insert`."""
    if side not in SIDES:
        raise ValueError(f"side is one of {', '.join(SIDES)}, not {side!r}")
    if insert not in INSERTS:
        raise ValueError(f"insert is one of {', '.join(INSERTS)}, not {insert!r}")
    places = _ring_places(layout) if layout.rings else _row_places(layout)
    width = max(p.x for p in places)
    height = max(p.y for p in places)
    mirrored = is_mirrored(side, insert)
    if mirrored:
        places = list(mirror(places, width))
    return Face(tuple(places), side, insert, layout.rings, mirrored, width, height)


# ---- colour groups ---------------------------------------------------------------------------

#: the role classes that have a colour of their own, in the order of the legend (those of the
#: connection overview, `hds.overview.CLASSES`, without `unknown`)
ROLE_CLASSES: tuple[str, ...] = ("power", "return", "signal", "shield")


@dataclass(frozen=True, order=True)
class Group:
    """The colour group of a pin: `kind` is `role` (`name` is a role class of `ROLE_CLASSES`)
    or `signal` (`name` is the signal name as the harness writes it)."""

    kind: Literal["role", "signal"]
    name: str


def group_of(klass: str | None, signal: str | None) -> Group | None:
    """The colour group of a pin: the role class of its net (one of `ROLE_CLASSES`; `unknown`
    or None is no class), else its signal name, else None (no group)."""
    if klass and klass.strip() in ROLE_CLASSES:
        return Group("role", klass.strip())
    if signal and signal.strip():
        return Group("signal", signal.strip())
    return None


def group_slots(groups: Iterable[Group | None], size: int) -> dict[Group, int | None]:
    """The palette place (0 to size - 1) of each signal-name group, in the order of first
    appearance (the order of the pins on the face). A place is never given twice: the groups
    past the end of the palette get None (no colour of their own). Role groups are not in the
    result: they have the colour of their class."""
    if size < 1:
        raise ValueError("a palette has at least one colour")
    out: dict[Group, int | None] = {}
    for g in groups:
        if g is not None and g.kind == "signal" and g not in out:
            out[g] = len(out) if len(out) < size else None
    return out


def pin_groups(
    layout: RowLayout, classes: Mapping[str, str | None], signals: Mapping[str, str | None]
) -> dict[str, Group | None]:
    """The group of each pin of the layout, in layout order, from the role class and the
    signal name of each pin."""
    return {name: group_of(classes.get(name), signals.get(name)) for name in layout.names()}


__all__ = [
    "INSERTS",
    "ROLE_CLASSES",
    "SIDES",
    "Face",
    "Group",
    "Insert",
    "PinPlace",
    "Side",
    "INSERT_WORDS",
    "default_side",
    "face_places",
    "face_view",
    "group_of",
    "group_slots",
    "insert_of",
    "is_mirrored",
    "mirror",
    "pin_groups",
]
