# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""How far apart two colours look, for normal sight and in simulated colour blindness.

No Qt import (like tokens.py). The simulation is the published one of Machado, Oliveira and
Fernandes (2009) at full severity, in linear RGB; the distance is CIEDE2000 (CIE 142-2001, with
the test data of Sharma, Wu and Dalal, 2005, in tests/test_theme_tokens.py). The Types window
uses it to warn about an interface type that would look like another one (A11Y-18): a colour
blind reader tells two lines apart by their dashes when their colours merge."""

from __future__ import annotations

import math
from typing import Final

from hds.gui.theme.tokens import _lin

Lab = tuple[float, float, float]

CVD: Final[dict[str, tuple[tuple[float, float, float], ...]]] = {
    "protan": (
        (0.152286, 1.052583, -0.204868),
        (0.114503, 0.786281, 0.099216),
        (-0.003882, -0.048116, 1.051998),
    ),
    "deutan": (
        (0.367322, 0.860646, -0.227968),
        (0.280085, 0.672501, 0.047413),
        (-0.011820, 0.042940, 0.968881),
    ),
    "tritan": (
        (1.255528, -0.076749, -0.178779),
        (-0.078411, 0.930809, 0.147602),
        (0.004733, 0.691367, 0.303900),
    ),
}

# below this CIEDE2000 distance two thin lines are hard to tell apart (the threshold of the
# accessibility audit, A11Y findings)
LOOK_ALIKE: Final = 20.0


def _lab(rgb: tuple[float, float, float]) -> Lab:
    r, g, b = rgb
    x = 0.4124 * r + 0.3576 * g + 0.1805 * b
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = 0.0193 * r + 0.1192 * g + 0.9505 * b

    def f(v: float) -> float:
        return v ** (1 / 3) if v > 0.008856 else 7.787 * v + 16 / 116

    fx, fy, fz = f(x / 0.95047), f(y), f(z / 1.08883)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def is_hex(colour: str) -> bool:
    """True for a colour written as #rrggbb."""
    return (
        len(colour) == 7
        and colour.startswith("#")
        and all(c in "0123456789abcdefABCDEF" for c in colour[1:])
    )


def seen(colour: str, kind: str | None = None) -> Lab:
    """The #rrggbb `colour` in CIELAB as normal sight (`kind` None) or a colour blind eye
    (`kind`: protan, deutan or tritan) sees it."""
    lin = tuple(_lin(int(colour[i : i + 2], 16)) for i in (1, 3, 5))
    if kind is not None:
        m = CVD[kind]
        lin = tuple(max(0.0, min(1.0, sum(m[r][c] * lin[c] for c in range(3)))) for r in range(3))
    return _lab((lin[0], lin[1], lin[2]))


def de2000(lab1: Lab, lab2: Lab) -> float:
    """The CIEDE2000 colour difference."""
    l1, a1, b1 = lab1
    l2, a2, b2 = lab2
    c_bar = (math.hypot(a1, b1) + math.hypot(a2, b2)) / 2
    g = 0.5 * (1 - math.sqrt(c_bar**7 / (c_bar**7 + 25**7)))
    a1p, a2p = (1 + g) * a1, (1 + g) * a2
    c1p, c2p = math.hypot(a1p, b1), math.hypot(a2p, b2)
    h1p = math.degrees(math.atan2(b1, a1p)) % 360 if c1p else 0.0
    h2p = math.degrees(math.atan2(b2, a2p)) % 360 if c2p else 0.0
    dh = 0.0
    if c1p * c2p:
        dh = h2p - h1p
        dh = dh - 360 if dh > 180 else dh + 360 if dh < -180 else dh
    d_l, d_c = l2 - l1, c2p - c1p
    d_h = 2 * math.sqrt(c1p * c2p) * math.sin(math.radians(dh / 2))
    l_bar, cp_bar = (l1 + l2) / 2, (c1p + c2p) / 2
    if not c1p * c2p:
        h_bar = h1p + h2p
    elif abs(h1p - h2p) <= 180:
        h_bar = (h1p + h2p) / 2
    else:
        h_bar = (h1p + h2p + (360 if h1p + h2p < 360 else -360)) / 2
    t = (
        1
        - 0.17 * math.cos(math.radians(h_bar - 30))
        + 0.24 * math.cos(math.radians(2 * h_bar))
        + 0.32 * math.cos(math.radians(3 * h_bar + 6))
        - 0.20 * math.cos(math.radians(4 * h_bar - 63))
    )
    s_l = 1 + 0.015 * (l_bar - 50) ** 2 / math.sqrt(20 + (l_bar - 50) ** 2)
    s_c = 1 + 0.045 * cp_bar
    s_h = 1 + 0.015 * cp_bar * t
    r_c = 2 * math.sqrt(cp_bar**7 / (cp_bar**7 + 25**7))
    r_t = -math.sin(math.radians(60 * math.exp(-(((h_bar - 275) / 25) ** 2)))) * r_c
    return math.sqrt(
        (d_l / s_l) ** 2 + (d_c / s_c) ** 2 + (d_h / s_h) ** 2 + r_t * (d_c / s_c) * (d_h / s_h)
    )


def red_green_distance(a: str, b: str) -> float:
    """The smallest distance of two #rrggbb colours for a red-green colour blind eye (protan or
    deutan: about 8 % of men)."""
    return min(de2000(seen(a, k), seen(b, k)) for k in ("protan", "deutan"))
