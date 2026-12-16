# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The pictures of the block types of the block diagram (roadmap R36, 5.3 REQ-GUI-20): a block
type of `config/types.json` may carry `icon`, and each of its blocks then shows the picture in
front of its name, in the editor, on the System tab and in `blocks export` (SVG and PNG).

`icon` is one of two things:

- the name of a picture that ships with the tool (`SHIPPED_PICTURES`: `computer`, `battery`,
  `reaction_wheel`, `test_rack` …), simple line pictures drawn for HDS (the pictograms of
  HDS 5.3, plus three for test equipment), or
- the file name of an SVG picture of the team in the folder `config/icons/` of the project
  (`"icon": "pcdu.svg"` is `config/icons/pcdu.svg`), so that a team standard carries it with the
  rest of the config.

Every picture becomes a set of polylines (`Picture.strokes`) in a box of 1 x 1, which the block
diagram draws as lines in the outline colour of the block, the same way in the canvas, the SVG
and the PNG. A team picture is read as a line drawing: the outlines of its `path`, `line`,
`polyline`, `polygon`, `rect`, `circle` and `ellipse` elements (with their `transform`), fitted
into the box by its `viewBox`. Its own colours, fills, texts and embedded images are not drawn,
so every picture of a diagram looks alike and stays readable in the light and the dark theme.

**Offline (rule 6):** a team picture is read as a local file and never handed to a renderer.
A file that refers to anything outside itself (an `href` to a URL or another file, `@import`,
`url(...)` that is not a `#fragment`), that holds a script, a DOCTYPE or an entity, that is
larger than `MAX_BYTES` or that has nothing to draw is refused with the reason
(`PictureError`); the blocks of its type are then drawn without a picture, and `blocks check`
says why (warning `picture-unusable`). Standard library and `defusedxml` only; every number is
rounded when it is made, so the same picture gives the same bytes on every computer."""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Final
from xml.etree.ElementTree import Element

Point = tuple[float, float]
Stroke = tuple[Point, ...]

ICONS_DIR: Final = "icons"  # the team pictures: config/icons/<name>.svg
ICONS_LABEL: Final = f"config/{ICONS_DIR}"
SVG_SUFFIX: Final = ".svg"
MAX_BYTES: Final = 256 * 1024  # the largest team picture
MAX_POINTS: Final = 20_000  # the most points of a team picture (a line drawing, not a photo)
BOX: Final = 16.0  # the shipped pictures are drawn in a box of 16 x 16
DECIMALS: Final = 4  # every coordinate is rounded to this many decimals when it is made
CURVE_STEPS: Final = 8  # the straight runs of one curve
# a file name of a team picture: a plain name that ends in .svg (no folder, no dot first)
FILE_PATTERN: Final = r"^[^./\\:*?\"<>|,\s][^/\\:*?\"<>|,\n\r]*\.[sS][vV][gG]$"


class PictureError(ValueError):
    """A picture cannot be used. The message says why, in words a person can act on."""


@dataclass(frozen=True)
class Picture:
    """A picture as polylines in a box of 1 x 1 (x to the right, y down). `filled`: the strokes
    are closed shapes drawn solid (a line drawing of a star is too thin to read)."""

    name: str
    strokes: tuple[Stroke, ...]
    filled: bool = False


def _r(v: float) -> float:
    return round(v, DECIMALS) + 0.0  # (+ 0.0 turns a negative zero into zero)


# ---- drawing in a box ----------------------------------------------------------------------------
class Pen:
    """Collects the polylines of one picture; curves and arcs become straight runs."""

    def __init__(self) -> None:
        self.strokes: list[list[Point]] = []
        self.at: Point = (0.0, 0.0)
        self.start: Point = (0.0, 0.0)

    def move(self, x: float, y: float) -> None:
        self.at = self.start = (x, y)
        self.strokes.append([(x, y)])

    def to(self, x: float, y: float) -> None:
        if not self.strokes:
            self.move(*self.at)
        self.strokes[-1].append((x, y))
        self.at = (x, y)

    def cubic(self, x1: float, y1: float, x2: float, y2: float, x: float, y: float) -> None:
        x0, y0 = self.at
        for k in range(1, CURVE_STEPS + 1):
            t = k / CURVE_STEPS
            u = 1 - t
            self.to(
                u**3 * x0 + 3 * u * u * t * x1 + 3 * u * t * t * x2 + t**3 * x,
                u**3 * y0 + 3 * u * u * t * y1 + 3 * u * t * t * y2 + t**3 * y,
            )

    def quad(self, x1: float, y1: float, x: float, y: float) -> None:
        x0, y0 = self.at
        for k in range(1, CURVE_STEPS + 1):
            t = k / CURVE_STEPS
            u = 1 - t
            self.to(
                u * u * x0 + 2 * u * t * x1 + t * t * x, u * u * y0 + 2 * u * t * y1 + t * t * y
            )

    def close(self) -> None:
        if self.strokes and len(self.strokes[-1]) > 1:
            self.to(*self.start)
        self.at = self.start

    # -- shapes (each starts a polyline of its own)
    def line(self, x1: float, y1: float, x2: float, y2: float) -> None:
        self.move(x1, y1)
        self.to(x2, y2)

    def poly(self, pts: Sequence[Point]) -> None:
        self.move(*pts[0])
        for x, y in pts[1:]:
            self.to(x, y)
        self.close()

    def rect(self, x: float, y: float, w: float, h: float) -> None:
        self.poly([(x, y), (x + w, y), (x + w, y + h), (x, y + h)])

    def rrect(self, x: float, y: float, w: float, h: float, r: float) -> None:
        """A rectangle with round corners of radius `r`."""
        r = max(0.0, min(r, w / 2, h / 2))
        if not r:
            self.rect(x, y, w, h)
            return
        self.move(x + r, y)
        self.to(x + w - r, y)
        self.arc(x + w - r, y + r, r, r, 90, -90, move=False)
        self.to(x + w, y + h - r)
        self.arc(x + w - r, y + h - r, r, r, 0, -90, move=False)
        self.to(x + r, y + h)
        self.arc(x + r, y + h - r, r, r, 270, -90, move=False)
        self.to(x, y + r)
        self.arc(x + r, y + r, r, r, 180, -90, move=False)
        self.close()

    def arc(
        self, cx: float, cy: float, rx: float, ry: float, start: float, span: float, *, move: bool
    ) -> None:
        """An elliptical arc from `start` degrees, turning `span` degrees counter-clockwise on the
        screen (0 is three o'clock); `move` starts a polyline there."""
        n = max(2, math.ceil(abs(span) / 15.0))
        a = math.radians(start)
        step = math.radians(span) / n
        if move:
            self.move(cx + rx * math.cos(a), cy - ry * math.sin(a))
        for k in range(1, n + 1):
            t = a + k * step
            self.to(cx + rx * math.cos(t), cy - ry * math.sin(t))

    def ellipse(self, cx: float, cy: float, rx: float, ry: float) -> None:
        self.arc(cx, cy, rx, ry, 0.0, 360.0, move=True)

    def dot(self, cx: float, cy: float, r: float) -> None:
        self.ellipse(cx, cy, r, r)

    def curve(
        self, x0: float, y0: float, c: tuple[float, float, float, float], x1: float, y1: float
    ) -> None:
        self.move(x0, y0)
        self.cubic(c[0], c[1], c[2], c[3], x1, y1)

    def done(self) -> list[list[Point]]:
        return [s for s in self.strokes if len(s) > 1]


def _polar(p: Pen, cx: float, cy: float, r1: float, r2: float, deg: float) -> None:
    a = math.radians(deg)
    p.line(
        cx + r1 * math.cos(a), cy + r1 * math.sin(a), cx + r2 * math.cos(a), cy + r2 * math.sin(a)
    )


def _star(p: Pen, cx: float, cy: float, r_out: float, r_in: float, n: int) -> None:
    pts: list[Point] = []
    for k in range(2 * n):
        r = r_out if k % 2 == 0 else r_in
        a = math.radians(-90 + k * 180 / n)
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    p.poly(pts)


# ---- the shipped pictures, in a box of 16 x 16 (the pictograms of HDS 5.3, REQ-GUI-20, and three
# for test equipment) -----------------------------------------------------------------------------
def _computer(p: Pen) -> None:  # a chip: a body with pins on every side
    p.rrect(3.5, 3.5, 9, 9, 1.2)
    for v in (6, 8, 10):
        p.line(v, 1.5, v, 3.5)
        p.line(v, 12.5, v, 14.5)
        p.line(1.5, v, 3.5, v)
        p.line(12.5, v, 14.5, v)


def _interface_unit(p: Pen) -> None:  # one input fanning out to three outputs
    p.rrect(1.5, 4, 5, 8, 1)
    for y in (3.5, 8, 12.5):
        p.line(6.5, 8, 11.5, y)
        p.dot(13, y, 1.3)


def _battery(p: Pen) -> None:  # a cell with its terminal, a plus and a minus
    p.rrect(1.5, 4.5, 11.5, 7, 1.2)
    p.rect(13, 6.5, 1.8, 3)
    p.line(3.6, 8, 6.6, 8)
    p.line(5.1, 6.5, 5.1, 9.5)
    p.line(8.8, 8, 10.8, 8)


def _solar_array(p: Pen) -> None:  # a tilted panel of cells on a stem
    p.poly([(1.5, 10.5), (4.5, 3.5), (14.5, 3.5), (11.5, 10.5)])
    p.line(3, 7, 13, 7)
    p.line(7.8, 3.5, 4.8, 10.5)
    p.line(11.2, 3.5, 8.2, 10.5)
    p.line(6.5, 10.5, 6.5, 14.5)


def _power_unit(p: Pen) -> None:  # one input, a bus and three outputs
    p.line(1.5, 8, 5, 8)
    p.line(5, 3, 5, 13)
    for y in (3, 8, 13):
        p.line(5, y, 11.5, y)
        p.rect(11.5, y - 1.3, 2.6, 2.6)


def _reaction_wheel(p: Pen) -> None:  # a rim, a hub and three spokes
    p.dot(8, 8, 6.3)
    p.dot(8, 8, 1.4)
    for k in range(3):
        _polar(p, 8, 8, 1.4, 6.3, 90 + k * 120)


def _magnetorquer(p: Pen) -> None:  # a rod wound with a coil
    p.rect(1.5, 6, 13, 4)
    for x in (3.5, 6.5, 9.5, 12.5):
        p.line(x - 1, 3.5, x + 1, 12.5)


def _thruster(p: Pen) -> None:  # a chamber, a bell and a plume
    p.rect(5.5, 1.5, 5, 4)
    p.poly([(5.5, 5.5), (10.5, 5.5), (13, 10), (3, 10)])
    for x in (5.5, 8, 10.5):
        p.line(x, 11.5, x, 14.5)


def _star_tracker(p: Pen) -> None:  # a five-pointed star (drawn solid)
    _star(p, 8, 8.5, 6.8, 2.8, 5)


def _sun_sensor(p: Pen) -> None:  # the sun: a disc with rays
    p.dot(8, 8, 3)
    for k in range(8):
        _polar(p, 8, 8, 4.8, 6.9, k * 45)


def _gyro(p: Pen) -> None:  # three axes from one point
    p.line(8, 8, 14.5, 8)
    p.line(8, 8, 8, 1.5)
    p.line(8, 8, 3, 13)
    for x, y in ((14.5, 8), (8, 1.5), (3, 13)):
        p.dot(x, y, 1.1)
    p.dot(8, 8, 1.1)


def _sensor(p: Pen) -> None:  # a target
    p.dot(8, 8, 4.8)
    p.dot(8, 8, 1.1)
    for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
        p.line(8 + dx * 4.8, 8 + dy * 4.8, 8 + dx * 7.2, 8 + dy * 7.2)


def _transceiver(p: Pen) -> None:  # a radio box that sends waves
    p.rrect(2.5, 9, 11, 5.5, 1.2)
    p.line(8, 9, 8, 6.6)
    p.dot(8, 5.6, 1)
    for r in (2.9, 5):  # (5.3 drew the outer wave above its box)
        p.arc(8, 5.6, r, r, 35, 110, move=True)


def _antenna(p: Pen) -> None:  # a dish on a stem
    p.arc(8, 5, 6, 6, 190, 160, move=True)
    p.line(8, 11, 8, 14.5)
    p.line(5, 14.5, 11, 14.5)
    p.line(8, 9, 8, 4.5)
    p.dot(8, 4, 0.9)


def _payload(p: Pen) -> None:  # a camera
    p.rrect(1.5, 4.5, 13, 9, 1.5)
    p.dot(8, 9, 3)
    p.rect(10.5, 2.5, 3, 2)


def _heater(p: Pen) -> None:  # a plate with three rising curls of heat
    p.rect(2, 11.5, 12, 3)
    for x in (4.5, 8, 11.5):
        p.curve(x, 10, (x - 2.2, 8, x + 2.2, 6), x, 4)


def _pyro(p: Pen) -> None:  # a spark (drawn solid)
    _star(p, 8, 8, 7, 2.6, 8)


def _mechanism(p: Pen) -> None:  # a gear
    p.dot(8, 8, 3.2)
    for k in range(8):
        _polar(p, 8, 8, 4.6, 6.9, k * 45)
    p.dot(8, 8, 5)


def _ground_support(p: Pen) -> None:  # a terminal with a prompt
    p.rrect(1.5, 2.5, 13, 8.5, 1.2)
    p.line(8, 11, 8, 13.5)
    p.line(5, 13.5, 11, 13.5)
    p.line(4.2, 5, 6.4, 6.8)
    p.line(6.4, 6.8, 4.2, 8.6)
    p.line(8, 8.6, 10.8, 8.6)


def _device(p: Pen) -> None:  # a plain equipment box
    p.rrect(2, 2.5, 12, 11, 1.8)
    p.line(2, 6.2, 14, 6.2)


def _power_supply(p: Pen) -> None:  # a bench supply: a display and two terminals
    p.rrect(1.5, 3, 13, 10, 1.2)
    p.rect(3.5, 5, 5.5, 3.5)
    p.dot(11.6, 6.6, 1.2)
    p.dot(11.6, 10.6, 1.2)
    p.line(3.5, 10.8, 9, 10.8)


def _test_rack(p: Pen) -> None:  # a rack of three units with their front panels
    p.rrect(3, 1.5, 10, 13, 1)
    for y in (5.5, 9.5):
        p.line(3, y, 13, y)
    for y in (3.5, 7.5, 11.8):
        p.line(5, y, 8.5, y)
        p.dot(11, y, 0.7)


def _chamber(p: Pen) -> None:  # a test chamber: a vessel with a round door on two feet
    p.rrect(1.5, 2.5, 13, 9.5, 2.5)
    p.dot(8, 7.25, 3)
    p.line(4, 12, 4, 14.5)
    p.line(12, 12, 12, 14.5)


_DRAW: Final[dict[str, Callable[[Pen], None]]] = {
    "computer": _computer,
    "interface_unit": _interface_unit,
    "battery": _battery,
    "solar_array": _solar_array,
    "power_unit": _power_unit,
    "reaction_wheel": _reaction_wheel,
    "magnetorquer": _magnetorquer,
    "thruster": _thruster,
    "star_tracker": _star_tracker,
    "sun_sensor": _sun_sensor,
    "gyro": _gyro,
    "sensor": _sensor,
    "transceiver": _transceiver,
    "antenna": _antenna,
    "payload": _payload,
    "heater": _heater,
    "pyro": _pyro,
    "mechanism": _mechanism,
    "ground_support": _ground_support,
    "device": _device,
    "power_supply": _power_supply,
    "test_rack": _test_rack,
    "chamber": _chamber,
}
_FILLED: Final = ("star_tracker", "pyro")
# the text a person reads for a shipped picture (default: the name with spaces)
_TEXTS: Final = {
    "payload": "payload (camera)",
    "ground_support": "ground support (terminal)",
    "pyro": "pyrotechnic",
    "mechanism": "mechanism (gear)",
    "chamber": "test chamber",
}


def _boxed(name: str, strokes: Iterable[Sequence[Point]], filled: bool = False) -> Picture:
    """The picture of `strokes` drawn in a box of `BOX` x `BOX`, in the box of 1 x 1."""
    return Picture(
        name,
        tuple(tuple((_r(x / BOX), _r(y / BOX)) for x, y in s) for s in strokes),
        filled,
    )


def _build() -> dict[str, Picture]:
    out: dict[str, Picture] = {}
    for key, draw in _DRAW.items():
        p = Pen()
        draw(p)
        out[key] = _boxed(key, p.done(), key in _FILLED)
    return out


SHIPPED_PICTURES: Final[dict[str, Picture]] = _build()


def picture_text(icon: str) -> str:
    """The text a person reads for the picture `icon`: `reaction wheel`, or the file name."""
    if icon in SHIPPED_PICTURES:
        return _TEXTS.get(icon, icon.replace("_", " "))
    return icon


def is_file_name(icon: str) -> bool:
    """Whether `icon` names a team picture (a file in `config/icons/`), not a shipped one."""
    return icon.lower().endswith(SVG_SUFFIX)


def check_icon(icon: str) -> str | None:
    """None when `icon` can be the `icon` of a block type (a shipped picture, or a plain file
    name that ends in .svg); else what is wrong with it."""
    if icon in SHIPPED_PICTURES:
        return None
    if is_file_name(icon):
        if re.fullmatch(FILE_PATTERN, icon):
            return None
        return (
            f"give the file name of a picture in {ICONS_LABEL}/ (such as pcdu.svg): no folder, "
            'none of / \\ : * ? " < > | or a comma, and not starting with a dot.'
        )
    return (
        f"{icon} is no picture of the tool; give one of {', '.join(SHIPPED_PICTURES)}, or the "
        f"file name of an SVG picture in {ICONS_LABEL}/ (such as pcdu.svg)."
    )


# ---- the team pictures (SVG) -------------------------------------------------------------------
_SVG_NS = "{http://www.w3.org/2000/svg}"
_XLINK = "{http://www.w3.org/1999/xlink}href"
_SKIPPED = {
    "defs", "symbol", "clipPath", "mask", "pattern", "marker", "metadata", "title", "desc",
    "linearGradient", "radialGradient", "filter", "style", "text", "image", "use", "switch",
}  # fmt: skip
_REFUSED = {"script": "holds a script", "foreignObject": "holds a foreign object (HTML)"}
_URL = re.compile(r"url\(\s*['\"]?\s*([^)'\"\s]*)", re.IGNORECASE)
_NUMBER = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
_TRANSFORM = re.compile(r"(matrix|translate|scale|rotate|skewX|skewY)\s*\(([^)]*)\)")
Matrix = tuple[float, float, float, float, float, float]  # a b c d e f, as in SVG
IDENTITY: Final[Matrix] = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if tag.startswith("{") else tag


def _outside(el: Element) -> str | None:
    """Why the element refers to something outside the file (None: it does not)."""
    for k, v in el.attrib.items():
        if _local(k) == "href" or k == _XLINK:
            if not v.strip().startswith("#"):
                return f"refers to {v.strip()[:60] or 'an empty link'} outside itself"
        for target in _URL.findall(v):
            if not target.startswith("#"):
                return f"refers to {target[:60]} outside itself (url)"
        if "@import" in v:
            return "imports a style sheet (@import)"
    text = el.text or ""
    if _local(el.tag) == "style":
        if "@import" in text:
            return "imports a style sheet (@import)"
        for target in _URL.findall(text):
            if not target.startswith("#"):
                return f"refers to {target[:60]} outside itself (url)"
    return None


def _numbers(text: str | None) -> list[float]:
    return [float(v) for v in _NUMBER.findall(text or "")]


def _length(el: Element, name: str, default: float = 0.0) -> float:
    found = _NUMBER.match((el.get(name) or "").strip())
    return float(found.group()) if found else default


def _times(m: Matrix, n: Matrix) -> Matrix:
    a, b, c, d, e, f = m
    a2, b2, c2, d2, e2, f2 = n
    return (
        a * a2 + c * b2,
        b * a2 + d * b2,
        a * c2 + c * d2,
        b * c2 + d * d2,
        a * e2 + c * f2 + e,
        b * e2 + d * f2 + f,
    )


def _transform(text: str | None) -> Matrix:
    out = IDENTITY
    for kind, args in _TRANSFORM.findall(text or ""):
        v = _numbers(args)
        m = IDENTITY
        if kind == "matrix" and len(v) == 6:
            m = (v[0], v[1], v[2], v[3], v[4], v[5])
        elif kind == "translate" and v:
            m = (1.0, 0.0, 0.0, 1.0, v[0], v[1] if len(v) > 1 else 0.0)
        elif kind == "scale" and v:
            m = (v[0], 0.0, 0.0, v[1] if len(v) > 1 else v[0], 0.0, 0.0)
        elif kind == "rotate" and v:
            a = math.radians(v[0])
            cos, sin = math.cos(a), math.sin(a)
            m = (cos, sin, -sin, cos, 0.0, 0.0)
            if len(v) == 3:
                m = _times(_times((1.0, 0.0, 0.0, 1.0, v[1], v[2]), m), (1, 0, 0, 1, -v[1], -v[2]))
        elif kind == "skewX" and v:
            m = (1.0, 0.0, math.tan(math.radians(v[0])), 1.0, 0.0, 0.0)
        elif kind == "skewY" and v:
            m = (1.0, math.tan(math.radians(v[0])), 0.0, 1.0, 0.0, 0.0)
        out = _times(out, m)
    return out


def _arc_to(
    p: Pen, rx: float, ry: float, rot: float, large: bool, sweep: bool, x: float, y: float
) -> None:
    """The SVG elliptical arc from the pen to (x, y) (SVG 1.1, F.6.5)."""
    x1, y1 = p.at
    if (x1, y1) == (x, y):
        return
    rx, ry = abs(rx), abs(ry)
    if not rx or not ry:
        p.to(x, y)
        return
    phi = math.radians(rot)
    cos, sin = math.cos(phi), math.sin(phi)
    dx, dy = (x1 - x) / 2, (y1 - y) / 2
    xp, yp = cos * dx + sin * dy, -sin * dx + cos * dy
    lam = (xp * xp) / (rx * rx) + (yp * yp) / (ry * ry)
    if lam > 1:
        rx, ry = rx * math.sqrt(lam), ry * math.sqrt(lam)
    num = rx * rx * ry * ry - rx * rx * yp * yp - ry * ry * xp * xp
    den = rx * rx * yp * yp + ry * ry * xp * xp
    k = math.sqrt(max(0.0, num / den)) if den else 0.0
    if large == sweep:
        k = -k
    cxp, cyp = k * rx * yp / ry, -k * ry * xp / rx
    cx = cos * cxp - sin * cyp + (x1 + x) / 2
    cy = sin * cxp + cos * cyp + (y1 + y) / 2

    def angle(ux: float, uy: float, vx: float, vy: float) -> float:
        return math.atan2(ux * vy - uy * vx, ux * vx + uy * vy)

    t1 = angle(1, 0, (xp - cxp) / rx, (yp - cyp) / ry)
    dt = angle((xp - cxp) / rx, (yp - cyp) / ry, (-xp - cxp) / rx, (-yp - cyp) / ry)
    if not sweep and dt > 0:
        dt -= 2 * math.pi
    elif sweep and dt < 0:
        dt += 2 * math.pi
    n = max(2, math.ceil(abs(math.degrees(dt)) / 15.0))
    for i in range(1, n + 1):
        t = t1 + dt * i / n
        ex, ey = rx * math.cos(t), ry * math.sin(t)
        p.to(cos * ex - sin * ey + cx, sin * ex + cos * ey + cy)


_PATH_TOKEN = re.compile(r"([MmLlHhVvCcSsQqTtAaZz])|([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)")


def path_strokes(d: str) -> list[list[Point]]:
    """The polylines of SVG path data `d` (curves and arcs as straight runs). Raises
    `PictureError` for data it cannot read."""
    tokens = [m.group(0) for m in _PATH_TOKEN.finditer(d)]
    p = Pen()
    i, cmd = 0, ""
    last_c: Point | None = None  # the last control point of a C/S (for S) or Q/T (for T)
    last_q: Point | None = None

    def num() -> float:
        nonlocal i
        if i >= len(tokens) or tokens[i].isalpha():
            raise PictureError("has path data that cannot be read")
        v = float(tokens[i])
        i += 1
        return v

    def flag() -> bool:
        nonlocal i
        if i >= len(tokens) or tokens[i].isalpha():
            raise PictureError("has path data that cannot be read")
        t = tokens[i]
        if t[0] in "01" and len(t) > 1 and t[1] != ".":
            tokens[i] = t[1:]  # a flag glued to the next number (`a1 1 0 011 1`)
            return t[0] == "1"
        i += 1
        return float(t) != 0

    while i < len(tokens):
        if tokens[i].isalpha():
            cmd = tokens[i]
            i += 1
        elif not cmd:
            raise PictureError("has path data that does not start with a command")
        up = cmd.upper()
        rel = cmd != up
        ox, oy = p.at if rel else (0.0, 0.0)
        if up == "Z":
            p.close()
            last_c = last_q = None
            continue
        if up == "M":
            p.move(num() + ox, num() + oy)
            cmd = "l" if rel else "L"
            last_c = last_q = None
        elif up == "L":
            p.to(num() + ox, num() + oy)
            last_c = last_q = None
        elif up == "H":
            p.to(num() + ox, p.at[1])
            last_c = last_q = None
        elif up == "V":
            p.to(p.at[0], num() + (p.at[1] if rel else 0.0))
            last_c = last_q = None
        elif up in "CS":
            if up == "C":
                x1, y1 = num() + ox, num() + oy
            else:
                x1, y1 = (2 * p.at[0] - last_c[0], 2 * p.at[1] - last_c[1]) if last_c else p.at
            x2, y2, x, y = num() + ox, num() + oy, num() + ox, num() + oy
            p.cubic(x1, y1, x2, y2, x, y)
            last_c, last_q = (x2, y2), None
        elif up in "QT":
            if up == "Q":
                x1, y1 = num() + ox, num() + oy
            else:
                x1, y1 = (2 * p.at[0] - last_q[0], 2 * p.at[1] - last_q[1]) if last_q else p.at
            x, y = num() + ox, num() + oy
            p.quad(x1, y1, x, y)
            last_q, last_c = (x1, y1), None
        else:  # A
            rx, ry, rot = num(), num(), num()
            large, sweep = flag(), flag()
            _arc_to(p, rx, ry, rot, large, sweep, num() + ox, num() + oy)
            last_c = last_q = None
    return p.done()


def _element_strokes(el: Element, tag: str) -> list[list[Point]]:
    p = Pen()
    if tag == "path":
        return path_strokes(el.get("d") or "")
    if tag == "line":
        p.line(_length(el, "x1"), _length(el, "y1"), _length(el, "x2"), _length(el, "y2"))
    elif tag in ("polyline", "polygon"):
        v = _numbers(el.get("points"))
        pts = list(zip(v[0::2], v[1::2], strict=False))
        if len(pts) >= 2:
            if tag == "polygon":
                p.poly(pts)
            else:
                p.move(*pts[0])
                for q in pts[1:]:
                    p.to(*q)
    elif tag == "rect":
        w, h = _length(el, "width"), _length(el, "height")
        if w > 0 and h > 0:
            r = _length(el, "rx", _length(el, "ry"))
            p.rrect(_length(el, "x"), _length(el, "y"), w, h, r)
    elif tag == "circle":
        r = _length(el, "r")
        if r > 0:
            p.dot(_length(el, "cx"), _length(el, "cy"), r)
    elif tag == "ellipse":
        rx, ry = _length(el, "rx"), _length(el, "ry")
        if rx > 0 and ry > 0:
            p.ellipse(_length(el, "cx"), _length(el, "cy"), rx, ry)
    return p.done()


def _walk(el: Element, m: Matrix, out: list[list[Point]]) -> None:
    tag = _local(el.tag)
    if tag in _REFUSED:
        raise PictureError(_REFUSED[tag])
    why = _outside(el)
    if why is not None:
        raise PictureError(why)
    if tag in _SKIPPED:
        for child in el.iter():  # what is not drawn still may not refer outside
            if _local(child.tag) in _REFUSED:
                raise PictureError(_REFUSED[_local(child.tag)])
            why = _outside(child)
            if why is not None:
                raise PictureError(why)
        return
    if (el.get("display") or "").strip() == "none":
        return
    m = _times(m, _transform(el.get("transform")))
    a, b, c, d, e, f = m
    for s in _element_strokes(el, tag):
        out.append([(a * x + c * y + e, b * x + d * y + f) for x, y in s])
    for child in el:
        _walk(child, m, out)


def read_svg(data: bytes, name: str = "picture.svg") -> Picture:
    """The picture of the SVG file content `data` (see the module). Raises `PictureError`."""
    from defusedxml import DefusedXmlException
    from defusedxml import ElementTree as SafeET

    if len(data) > MAX_BYTES:
        raise PictureError(f"is larger than {MAX_BYTES // 1024} KB")
    try:
        root = SafeET.fromstring(data, forbid_dtd=True)
    except DefusedXmlException:
        raise PictureError("holds a DOCTYPE or an entity") from None
    except Exception:  # noqa: BLE001  (ParseError and the errors of the parser)
        raise PictureError("is not an SVG file that can be read (not valid XML)") from None
    if root.tag not in ("svg", f"{_SVG_NS}svg"):
        raise PictureError("is not an SVG picture (its first element is not svg)")
    strokes: list[list[Point]] = []
    _walk(root, IDENTITY, strokes)
    if not strokes:
        raise PictureError(
            "has nothing to draw as lines (path, line, polyline, polygon, rect, circle, ellipse)"
        )
    if sum(len(s) for s in strokes) > MAX_POINTS:
        raise PictureError("is too detailed for a small line picture (more than 20,000 points)")
    view = _numbers(root.get("viewBox"))
    if len(view) == 4 and view[2] > 0 and view[3] > 0:
        x0, y0, w, h = view
    elif _length(root, "width") > 0 and _length(root, "height") > 0:
        x0, y0, w, h = 0.0, 0.0, _length(root, "width"), _length(root, "height")
    else:
        xs = [x for s in strokes for x, _ in s]
        ys = [y for s in strokes for _, y in s]
        x0, y0 = min(xs), min(ys)
        w, h = max(max(xs) - x0, 1e-9), max(max(ys) - y0, 1e-9)
    side = max(w, h)
    ox, oy = (side - w) / 2, (side - h) / 2  # the shorter side is centred
    return Picture(
        name,
        tuple(tuple((_r((x - x0 + ox) / side), _r((y - y0 + oy) / side)) for x, y in s)
              for s in strokes),
    )  # fmt: skip


@lru_cache(maxsize=64)
def _read_file(path: str, _mtime: int, _size: int) -> Picture | str:
    """The picture of the file, or why it cannot be used (cached by its time and size)."""
    try:
        data = Path(path).read_bytes()
    except OSError as exc:
        return f"cannot be read ({exc.strerror or exc})"
    try:
        return read_svg(data, Path(path).name)
    except PictureError as exc:
        return str(exc)


def icon_path(icon: str, config_dir: str | Path | None) -> Path | None:
    """The file of the team picture `icon` (None: a shipped picture, or no config folder)."""
    if not is_file_name(icon) or config_dir is None:
        return None
    return Path(config_dir) / ICONS_DIR / icon


def load_picture(icon: str, config_dir: str | Path | None) -> Picture:
    """The picture `icon` of a block type: a shipped one, or the team picture
    `config/icons/<icon>` of the config folder `config_dir`. Raises `PictureError`."""
    if icon in SHIPPED_PICTURES:
        return SHIPPED_PICTURES[icon]
    bad = check_icon(icon)
    if bad is not None:
        raise PictureError(bad)
    path = icon_path(icon, config_dir)
    if path is None:
        raise PictureError(f"there is no config folder, so there is no {ICONS_LABEL}/{icon}")
    try:
        st = path.stat()
    except OSError:
        raise PictureError(f"there is no file {ICONS_LABEL}/{icon}") from None
    if not path.is_file():
        raise PictureError(f"{ICONS_LABEL}/{icon} is not a file")
    got = _read_file(str(path), st.st_mtime_ns, st.st_size)
    if isinstance(got, str):
        raise PictureError(f"{ICONS_LABEL}/{icon} {got}")
    return got


def team_pictures(config_dir: str | Path | None) -> list[str]:
    """The file names of the team pictures in `config/icons/`, sorted."""
    if config_dir is None:
        return []
    folder = Path(config_dir) / ICONS_DIR
    if not folder.is_dir():
        return []
    return sorted(
        p.name for p in folder.iterdir() if p.is_file() and re.fullmatch(FILE_PATTERN, p.name)
    )


def placed(picture: Picture, x: float, y: float, size: float) -> tuple[Stroke, ...]:
    """The strokes of `picture` in the square (x, y, size, size), rounded to 2 decimals."""
    return tuple(
        tuple((round(x + px * size, 2) + 0.0, round(y + py * size, 2) + 0.0) for px, py in s)
        for s in picture.strokes
    )
