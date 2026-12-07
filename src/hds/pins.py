# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Pins as a person types them: a count (`12`), a range (`A1-A8`, `1-8`) or a list
(`1, 2, 3, GND`). A list item that cannot be a pin name (`+5V`) becomes the signal of the next
free pin number."""

from __future__ import annotations

import re
from dataclasses import dataclass

MAX_PINS = 1000
_SPLIT = re.compile(r"[,;\s]+")
_RANGE = re.compile(r"^([A-Za-z]*)(\d+)-([A-Za-z]*)(\d+)$")
_PIN = re.compile(r"^[A-Za-z0-9_]+$")


class PinSpecError(ValueError):
    pass


@dataclass(frozen=True)
class PinRow:
    id: str
    signal: str | None = None


def _expand(item: str) -> list[str] | None:
    m = _RANGE.match(item)
    if not m:
        return None
    prefix, start, other, end = m.group(1), int(m.group(2)), m.group(3), int(m.group(4))
    if other and other != prefix:
        return None  # `A1-B4` is not a range
    if end < start:
        raise PinSpecError(f"The range '{item}' runs backwards; write it from low to high.")
    if end - start + 1 > MAX_PINS:
        raise PinSpecError(f"The range '{item}' has more than {MAX_PINS} pins.")
    return [f"{prefix}{n}" for n in range(start, end + 1)]


def parse_pins(text: str) -> tuple[list[PinRow], list[str]]:
    """The pins and one note for each name that became a signal. Raises `PinSpecError`."""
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
        expanded = _expand(item)
        if expanded is not None:
            named += [(p, None) for p in expanded]
        elif _PIN.match(item):
            named.append((item, None))
        else:
            named.append((None, item))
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
    if len(rows) > MAX_PINS:
        raise PinSpecError(f"A connector has 1 to {MAX_PINS} pins.")
    return rows, notes
