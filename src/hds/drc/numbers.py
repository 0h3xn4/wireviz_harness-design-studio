# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Exact arithmetic for the rules that add and multiply values: the net current balance and the
voltage drop. A value that a person wrote in a file (`0.1` in YAML or JSON) is read as the decimal
number that was written, not as the nearest binary fraction, so `0.1 + 0.2` is `0.3` and a value
at its limit passes.

This module holds definitions only, never an engineering value: the length units (the metre and
its parts, and the foot and the inch as defined since 1959) and the American Wire Gauge (AWG),
whose diameter is defined as 0.127 mm x 92 ** ((36 - n) / 39) (n = 0 for gauge 0; gauge 00, 000
and 0000 are n = -1, -2 and -3)."""

from __future__ import annotations

from decimal import Decimal, localcontext

# The length units of a WireViz cable, in metres (definitions).
METRES: dict[str, Decimal] = {
    "m": Decimal(1),
    "cm": Decimal("0.01"),
    "mm": Decimal("0.001"),
    "km": Decimal(1000),
    "in": Decimal("0.0254"),
    "ft": Decimal("0.3048"),
}

# Pi to 50 places, for the area of a round conductor (a mathematical constant).
PI = Decimal("3.14159265358979323846264338327950288419716939937510")

AWG_MIN, AWG_MAX = -3, 40  # 0000 AWG to 40 AWG


def exact(value: float | int) -> Decimal:
    """The decimal number that a person wrote: a float is read through its shortest text form
    (`0.1` gives Decimal("0.1")). Raises ValueError for a value that is not finite."""
    d = Decimal(repr(value)) if isinstance(value, float) else Decimal(value)
    if not d.is_finite():
        raise ValueError(f"{value!r} is not a finite number")
    return d


def to_metres(length: float | int, unit: object) -> Decimal | None:
    """`length` in `unit` as metres, exactly; None for a unit that is not in `METRES`, also for
    one that is not a text (`length_unit: 2` of a hand-written file, V645-E-05)."""
    factor = METRES.get(unit.strip()) if isinstance(unit, str) else None
    return None if factor is None else exact(length) * factor


def text(value: Decimal) -> str:
    """A decimal number as plain text, with no exponent and no zeros at the end (`0.00399`)."""
    t = format(value, "f")
    return t.rstrip("0").rstrip(".") if "." in t else t


def _diameter(n: int) -> Decimal:
    """The AWG diameter in mm, worked out in the current context."""
    if isinstance(n, bool) or not isinstance(n, int) or not AWG_MIN <= n <= AWG_MAX:
        raise ValueError(f"{n!r} is not an AWG gauge from {AWG_MIN} to {AWG_MAX}")
    return Decimal("0.127") * Decimal(92) ** (Decimal(36 - n) / Decimal(39))


def awg_diameter_mm(n: int) -> Decimal:
    """The diameter of a solid round conductor of `n` AWG, in millimetres, to 28 significant
    places: 0.127 x 92 ** ((36 - n) / 39). Exact where the power is whole (36 AWG is 0.127 mm,
    0000 AWG, n = -3, is 11.684 mm). Raises ValueError for a gauge outside -3 to 40."""
    with localcontext() as ctx:
        ctx.prec = 50
        d = _diameter(n)
    return +d  # rounded to the 28 places of the default context


def awg_area_mm2(n: int) -> Decimal:
    """The cross-section of a solid round conductor of `n` AWG, in square millimetres:
    pi / 4 x d ** 2, to 28 significant places."""
    with localcontext() as ctx:
        ctx.prec = 50
        d = _diameter(n)
        area = PI / 4 * d * d
    return +area
