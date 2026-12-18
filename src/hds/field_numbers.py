# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The number of an own field as a person writes it, in one place for the field editor of the
System tab (`hds.gui.block_fields.parse_value`) and Import list (`hds.block_import`) (HF5-07):

    read_number("12,5 W", "W")  # 12.5
    read_number("1.200", "W")   # AmbiguousNumber: 1200 or 1.2?

A decimal comma is a point, a whole number stays whole, and the unit of the field may follow. A
text that may be a thousands-grouped number is refused, never guessed: one comma and then three
digits (`1,200`: HF3-07), a comma and a point (`1.200,5`), and one point and then three digits that
end in 0 (`1.200`, `2.000`: a thousands point of a German data sheet far more often than a
decimal written so, HF4-14). `0.125` and `1.125` stay numbers.

No GUI and no wording of a window here: each caller words its own message from the readings."""

from __future__ import annotations

import re

from hds.blocks import number_text

# one comma and then exactly three digits (1,200 or -12,500): a decimal comma or a thousands
# separator, which cannot be told apart (HF3-07)
GROUPED = re.compile(r"[+-]?[1-9]\d{0,2},\d{3}")
# one point and then three digits that end in 0 (1.200, 2.000, -12.500) (HF4-14)
POINT_GROUPED = re.compile(r"[+-]?[1-9]\d{0,2}\.\d\d0")


class AmbiguousNumber(ValueError):
    """A text such as `1,200` or `1.200` that may be 1.2 or 1200: refused. `readings` holds its
    two readings as text (`("1200", "1.2")`), or is empty when one of them is no number."""

    def __init__(self, text: str, readings: tuple[str, str] | tuple[()]) -> None:
        super().__init__(text)
        self.text = text
        self.readings = readings


def strip_unit(text: str, unit: str) -> str:
    """`text` without the unit of the field at its end (`12.5 W` -> `12.5`)."""
    text = text.strip()
    unit = unit.strip()
    if unit and text.endswith(unit) and text[: -len(unit)].strip():
        return text[: -len(unit)].strip()
    return text


def is_ambiguous(text: str) -> bool:
    """True when `text` (without its unit) may be a thousands-grouped number."""
    return bool(GROUPED.fullmatch(text) or POINT_GROUPED.fullmatch(text)) or (
        "," in text and "." in text
    )


def readings(text: str) -> tuple[str, str] | tuple[()]:
    """The two readings of an ambiguous `text`: with the point as thousands mark (and the comma
    as decimal mark), and with the comma as thousands mark; () when one is no number."""
    out: list[str] = []
    for reading in (text.replace(".", "").replace(",", "."), text.replace(",", "")):
        try:
            out.append(number_text(float(reading)))
        except ValueError:
            return ()
    return out[0], out[1]


def read_number(text: str, unit: str = "") -> float | int:
    """The number in `text`, which may end with `unit`. Raises `AmbiguousNumber` for a text that
    may be a thousands-grouped number and `ValueError` for a text that is no finite number."""
    t = strip_unit(text, unit)
    if is_ambiguous(t):
        raise AmbiguousNumber(t, readings(t))
    value = float(t.replace(",", "."))
    if value != value or value in (float("inf"), float("-inf")):
        raise ValueError(text)
    return int(value) if value.is_integer() and abs(value) < 1e15 else value


__all__ = [
    "GROUPED",
    "POINT_GROUPED",
    "AmbiguousNumber",
    "is_ambiguous",
    "read_number",
    "readings",
    "strip_unit",
]
