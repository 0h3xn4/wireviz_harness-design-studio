# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Pins as a person types them: a count (`12`), a range (`A1-A8`, `1-8`, `8-1` from high to
low) or a list (`1, 2, 3, GND`). A list item that cannot be a pin name (`+5V`) becomes the
signal of the next free pin number.

One range rule for *Add connector* (`parse_pins`) and *Connect pins* (`hds.wires_io.parse_list`):
`range_items` expands a range, and `check_dashes` and `range_items` refuse a dash typo with the
reason: a range with an en dash, an em dash or a minus sign (`1–8`), a range with spaces
(`1 - 8`), a range with one end (`-3`, `1-`), a range of two prefixes (`A1-B3`) and a decimal
number (`5.5`). A dash that is part of a signal name (`-12V`, `CAN-H`) is not a range."""

from __future__ import annotations

import re
from dataclasses import dataclass

MAX_PINS = 1000
_SPLIT = re.compile(r"[,;\s]+")
_RANGE = re.compile(r"^([A-Za-z_]*)(\d+)-([A-Za-z_]*)(\d+)$")
_PIN = re.compile(r"^[A-Za-z0-9_]+$")
_DASHES = "-‐‑‒–—−"  # hyphen-minus, hyphen, non-breaking hyphen, figure dash, en, em, minus
_END = r"[A-Za-z_]*\d+"
# two pin names with a dash between them, and spaces or another dash than "-"
_SPACED = re.compile(
    rf"(?<![\w.+{_DASHES}])({_END})(\s*)([{_DASHES}])(\s*)({_END})(?![\w.{_DASHES}])"
)
# an item of a dash and pin-name parts with a digit next to the dash: meant as a range
_RANGE_LIKE = re.compile(r"^[A-Za-z_]*\d*-[A-Za-z_]*\d*$")
_DECIMAL = re.compile(r"^\d+[.]\d+$")


class PinSpecError(ValueError):
    pass


@dataclass(frozen=True)
class PinRow:
    id: str
    signal: str | None = None


def check_dashes(text: str) -> None:
    """Raise `PinSpecError` for a range typed with spaces around the dash or with another dash
    than `-` (`1 - 8`, `1–8`), with the range as it must be written."""
    for m in _SPACED.finditer(text or ""):
        first, before, dash, after, last = m.groups()
        if before or after or dash != "-":
            raise PinSpecError(
                f"'{m.group(0)}' is not a range: write it as {first}-{last}, with a plain "
                "hyphen and no spaces."
            )


def range_items(item: str, limit: int = MAX_PINS) -> list[str] | None:
    """The pins of a range item (`1-4`, `A1-A4`, `24-19` from high to low, `01-03` keeps the
    zeros), or None when the item is no range. Raises `PinSpecError` for an item that is meant
    as a range but is not one (`-3`, `1-`, `A1-B3`, `5.5`) or for more than `limit` pins."""
    if _DECIMAL.match(item):
        raise PinSpecError(f"'{item}' is not a pin name: a pin name has letters, digits and _.")
    m = _RANGE.match(item)
    if m is None:
        if _RANGE_LIKE.match(item) and re.search(r"\d-|-\d", item):
            raise PinSpecError(
                f"'{item}' is not a range: a range has a first and a last pin, such as 1-8."
            )
        return None
    prefix, first, other, last = m.groups()
    if other and other != prefix:
        raise PinSpecError(f"'{item}' is not a range: the two ends have different prefixes.")
    a, b = int(first), int(last)
    if abs(b - a) + 1 > limit:
        raise PinSpecError(f"The range '{item}' has more than {limit} items.")
    width = len(first) if first.startswith("0") and len(first) == len(last) else 0
    step = 1 if b >= a else -1
    return [f"{prefix}{n:0{width}d}" for n in range(a, b + step, step)]


def parse_pins(text: str) -> tuple[list[PinRow], list[str]]:
    """The pins and one note for each name that became a signal. Raises `PinSpecError`."""
    check_dashes(text)
    items = [t.strip() for t in _SPLIT.split(text or "") if t.strip()]
    if not items:
        raise PinSpecError("Type the pins: a number (12), a range (A1-A8) or a list (1, 2, GND).")
    if len(items) == 1 and items[0].isdigit():
        count = int(items[0])
        if not 1 <= count <= MAX_PINS:
            raise PinSpecError(f"A connector has 1 to {MAX_PINS} pins.")
        return [PinRow(str(n)) for n in range(1, count + 1)], []
    named: list[tuple[str | None, str | None]] = []
    for item in items:
        expanded = range_items(item)
        if expanded is not None:
            named += [(p, None) for p in expanded]
        elif _PIN.match(item):
            named.append((item, None))
        else:
            named.append((None, item))
        if len(named) > MAX_PINS:
            raise PinSpecError(f"A connector has 1 to {MAX_PINS} pins.")
    taken = {p.casefold() for p, _ in named if p}
    rows: list[PinRow] = []
    notes: list[str] = []
    n = 0
    for pid, signal in named:
        if pid is None:
            n += 1
            while str(n) in taken:
                n += 1
            pid = str(n)
            taken.add(pid)
            notes.append(f"'{signal}' is not a pin name; it is the signal of pin {pid}.")
        rows.append(PinRow(pid, signal))
    seen: set[str] = set()
    for row in rows:
        if row.id.casefold() in seen:
            raise PinSpecError(f"The pin '{row.id}' is listed twice.")
        seen.add(row.id.casefold())
    return rows, notes
