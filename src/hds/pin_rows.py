# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The row layout of a connector face: the sidecar field `connectors.<connector>.rows`.

    layout = parse_rows("1:11 / 12:21")      # two rows: pins 1 to 11, then pins 12 to 21
    layout.row_of("12")                      # 2 (counted from 1 at the top of the face)
    layout.text                              # the text as the sidecar holds it

WireViz holds the pins of a connector as a list. It does not hold where a contact sits on the
face. The person who knows the insert writes the rows in the sidecar; nothing here guesses them.

**The text form** (the rules of the row layout of Harness Design Studio 5.3.0):

- Rows are separated by `/`, from the top of the face (or from the outer ring inwards).
- The pins of a row are separated by spaces or commas, in their order along the row.
- A run of whole-number pins is `1:11` or `1–11` (an en dash). It counts up or down (`11:1`).
  A hyphen `-` is part of a pin name, never a run: `1-11` is the pin named `1-11`.
- The mark `(rings)` at the end says that each row is a ring of a circular insert: the last pin
  of a ring is next to its first.
- A row is not empty, a pin is in one row only, and there are at most `MAX_ROWS` rows and
  `MAX_PINS` pins. A pin of the connector can be in no row.

`face_gap` says how two pins of a layout sit on the face, for the rule `power-return-adjacent`.

`natural_key` is the one natural sort of Harness Design Studio (pins, wires, connectors, rule
targets, plan rows, the diff and the sidecar): `1, 2, 10, A, a, B2, b10`.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Collection
from dataclasses import dataclass, field
from functools import lru_cache
from itertools import groupby
from typing import Literal

MAX_ROWS = 64
MAX_PINS = 1000
EN_DASH = "–"
RANGE_MARKS = (EN_DASH, ":")
RINGS_MARK = "(rings)"
_WHOLE = re.compile(r"0|[1-9][0-9]*")
_RANGE = re.compile(rf"\s*[{EN_DASH}:]\s*")
_SEPARATOR = re.compile(r"[\s,]+")


NaturalKey = tuple[tuple[tuple[int, int, str], ...], str]


@lru_cache(maxsize=65536)  # pure; the connection list of a project sorts 150,000 rows by it
def natural_key(text: str) -> NaturalKey:
    """The key of the natural sort: `J2` before `J10`, `J1:2` before `J1:10`. A run of decimal
    digits compares as a number and comes before text at the same place; text compares without
    case (`A` next to `a`). The text itself decides between equal keys (`01` and `1`, `A` and
    `a`), so the order is total. Only decimal digits are numbers: `²` is text, not 2."""
    parts: list[tuple[int, int, str]] = []
    for digits, chars in groupby(text, key=str.isdecimal):
        piece = "".join(chars)
        parts.append((0, int(piece), "") if digits else (1, 0, piece.casefold()))
    return tuple(parts), text


class RowsError(ValueError):
    """A text that is not a row layout. The message is a plain sentence."""


@dataclass(frozen=True)
class RowLayout:
    """The rows of a connector face, each the pin names in order along the row. `source` is the
    text as the sidecar holds it (kept, so that a save writes it back unchanged); two layouts
    with the same rows and rings are equal."""

    rows: tuple[tuple[str, ...], ...]
    rings: bool = False
    source: str = field(default="", compare=False)

    @property
    def text(self) -> str:
        return self.source or layout_text(self)

    def __str__(self) -> str:
        return self.text

    def names(self) -> list[str]:
        """Every pin name of the layout, row by row."""
        return [name for row in self.rows for name in row]

    def row_of(self, pin: object) -> int | None:
        """The row of a pin, counted from 1 at the top of the face (or the outer ring); None for
        a pin in no row."""
        name = str(pin)
        for number, row in enumerate(self.rows, start=1):
            if name in row:
                return number
        return None

    def missing(self, pins: Collection[str]) -> list[str]:
        """The names of the layout that are not pins of the connector, in layout order."""
        return [n for n in self.names() if n not in pins]

    def renamed(self, old: str, new: str) -> RowLayout:
        """The layout with pin `old` named `new` (written again in the text form)."""
        if old not in self.names():
            return self
        rows = tuple(tuple(new if n == old else n for n in row) for row in self.rows)
        return RowLayout(rows, self.rings)


# ---- the text form ---------------------------------------------------------------------------


def _whole(name: str) -> int | None:
    return int(name) if _WHOLE.fullmatch(name) else None


def _run(token: str, row: int) -> list[str]:
    first, last = _RANGE.split(token)
    a, b = _whole(first), _whole(last)
    if a is None or b is None:
        raise RowsError(
            f"row {row}: a run of pins is two whole numbers without a leading zero, such as "
            f"1:11 or 1{EN_DASH}11"
        )
    if abs(b - a) + 1 > MAX_PINS:
        raise RowsError(f"row {row}: a run has more than {MAX_PINS} pins")
    step = 1 if b >= a else -1
    return [str(n) for n in range(a, b + step, step)]


def _row(text: str, row: int) -> list[str]:
    joined = _RANGE.sub(lambda m: m.group(0).strip(), text.strip())
    out: list[str] = []
    for token in (t for t in _SEPARATOR.split(joined) if t):
        marks = sum(token.count(mark) for mark in RANGE_MARKS)
        if marks > 1:
            raise RowsError(f"row {row}: a run of pins has one range mark (: or {EN_DASH})")
        out += _run(token, row) if marks else [token]
        if len(out) > MAX_PINS:
            raise RowsError(f"row {row} names more than {MAX_PINS} pins")
    if not out:
        raise RowsError(f"row {row} is empty; remove it")
    return out


def parse_rows(text: str) -> RowLayout:
    """The layout of a text in the text form. Raises `RowsError` with a plain sentence."""
    body = text.strip()
    rings = body.endswith(RINGS_MARK)
    if rings:
        body = body.removesuffix(RINGS_MARK).strip()
    if RINGS_MARK in body:
        raise RowsError(f"the mark {RINGS_MARK} goes at the end of the rows")
    if not body:
        raise RowsError("give at least one row of pins, such as 1:11 / 12:21")
    parts = body.split("/")
    if len(parts) > MAX_ROWS:
        raise RowsError(f"a row layout has at most {MAX_ROWS} rows; this one has {len(parts)}")
    rows: list[list[str]] = []
    seen: dict[str, int] = {}  # pin name -> its row
    for number, part in enumerate(parts, start=1):
        row = _row(part, number)
        for name in row:
            if name in seen:
                where = (
                    f"two times in row {number}"
                    if seen[name] == number
                    else f"in rows {seen[name]} and {number}"
                )
                raise RowsError(f"pin {name} is {where}; a pin is in one row only")
            seen[name] = number
        rows.append(row)
        if len(seen) > MAX_PINS:
            raise RowsError(f"a row layout names at most {MAX_PINS} pins")
    return RowLayout(tuple(tuple(r) for r in rows), rings, text.strip())


def _row_text(row: tuple[str, ...]) -> str:
    out: list[str] = []
    k = 0
    while k < len(row):
        end = k
        if _whole(row[k]) is not None:
            for step in (1, -1):
                j = k
                while j + 1 < len(row):
                    here, nxt = _whole(row[j]), _whole(row[j + 1])
                    if here is None or nxt != here + step:
                        break
                    j += 1
                if j - k >= 2:
                    end = j
                    break
        if end - k >= 2:
            out.append(f"{row[k]}:{row[end]}")
            k = end + 1
        else:
            out.append(row[k])
            k += 1
    return " ".join(out)


def layout_text(layout: RowLayout) -> str:
    """The layout in the text form: `1:11 / 12:21`, `1:8 / 9:12 (rings)`. A run of three or more
    whole-number pins is written with `:`; `parse_rows(layout_text(x)) == x`."""
    text = " / ".join(_row_text(row) for row in layout.rows)
    return f"{text} {RINGS_MARK}" if layout.rings else text


# ---- neighbours on the face ----------------------------------------------------------------


@dataclass(frozen=True)
class FaceGap:
    """How two pins sit on the face. `way`: `row` (along one row), `ring` (the shorter way round
    one ring), `across` (neighbours in rows next to each other, no contact between them), `apart`
    (more than the gap between them in a row, or not neighbours across rows) or `rings` (in two
    rings: the layout does not say which contacts of two rings face each other). `free` is the
    number of free contacts between them for `row`, `ring` and `across`, else None. `rows` are
    the rows of the two pins."""

    way: Literal["row", "ring", "across", "apart", "rings"]
    rows: tuple[int, int]
    free: int | None = None


def face_gap(
    layout: RowLayout, a: str, b: str, gap: int, is_free: Callable[[str], bool]
) -> FaceGap | None:
    """How the pins `a` and `b` sit on the face of `layout` when `gap` free contacts are
    required between them; None when one of them is in no row. `is_free` tells whether a pin
    is a free contact (no signal, no wire).

    Along a row, only a pair with at most `gap` contacts between them is judged (the same as in
    the pin list). Rows are taken as centred on each other: in a row of n places, with L the
    places of the longest row, place i sits at x = i + (L - n) / 2. Two pins of rows next to each
    other are neighbours when their x differ by 1 or less (the pin straight across and the
    diagonal pins). For two rows of the same length (or two pins apart) this is wider than the
    face that `hds.pin_face` draws, where the lower row sits half a pitch to one side (to the
    left for a high-density D-sub of MIL-DTL-24308, VAL3-04): it also takes the pin half a pitch
    beyond the real neighbour on the other side, so a pair of neighbours is never missed, and
    for rows in line (a two-row header) it is exact (`tests/test_pin_face_mil24308.py`)."""
    ra, rb = layout.row_of(a), layout.row_of(b)
    if ra is None or rb is None:
        return None
    rows = (ra, rb)
    if ra == rb:
        row = layout.rows[ra - 1]
        i, j = sorted((row.index(a), row.index(b)))
        ways = [row[i + 1 : j]]
        if layout.rings:
            ways.append((*row[j + 1 :], *row[:i]))
        between = min(ways, key=lambda w: (len(w), sum(1 for n in w if is_free(n))))
        if len(between) > gap:
            return FaceGap("apart", rows)
        free = sum(1 for n in between if is_free(n))
        return FaceGap("ring" if layout.rings else "row", rows, free)
    if layout.rings:
        return FaceGap("rings", rows)
    if abs(ra - rb) != 1:
        return FaceGap("apart", rows)
    longest = max(len(r) for r in layout.rows)

    def twice_x(r: int, name: str) -> int:  # 2x, so that the half places stay whole numbers
        row = layout.rows[r - 1]
        return 2 * row.index(name) + longest - len(row)

    if abs(twice_x(ra, a) - twice_x(rb, b)) <= 2:
        return FaceGap("across", rows, 0)
    return FaceGap("apart", rows)


__all__ = [
    "MAX_PINS",
    "MAX_ROWS",
    "RINGS_MARK",
    "FaceGap",
    "RowLayout",
    "RowsError",
    "face_gap",
    "layout_text",
    "parse_rows",
]
