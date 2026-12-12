# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Greyscale legibility of the drawing (REQ-OUT-03): a wire stays identifiable when the drawing is
printed or copied without colour.

hds draws nothing itself: WireViz draws each wire between two black lines and writes its colour
code next to it. These tests guard that promise for the drawing that hds makes
(`hds.export.render_files`, the path of `export` and `render`). The fixture
`tests/fixtures/greyscale.yml` holds colours that come out at nearly the same grey (GN, GY, OG
and PK; RD and VT), so a reader of a greyscale print can only tell those wires apart by the
written code.

The checks:

- WireViz reads the fixture as expected (the colour code IEC gives BN, RD, OG, YE);
- the cable table writes `<wire>:<code>` for every wire, in black text;
- every wire line between a connector and a cable is a black line, the wire colour, a black line;
- in the `.png` converted to greyscale, every wire band of the cable table lies between two dark
  lines, and the look-alike colours really do come out at nearly the same grey there.

The `.png` is sampled at places taken from the `.svg` of the same render, so the test does not
depend on how a Graphviz version anti-aliases or lays out the drawing."""

from __future__ import annotations

import html
import re
import shutil
import statistics
from collections import Counter
from pathlib import Path

import pytest
from PIL import Image

from hds.adapter import parse_harness
from hds.export import render_files

FIXTURE = Path(__file__).parent / "fixtures" / "greyscale.yml"

# The wires of the fixture, written out here so that the test does not take them from WireViz
WIRES = {
    "W1": ["GN", "GY", "OG", "PK", "RD", "VT", "BU", "BN", "WH", "BK", "GNYE"],
    "W2": ["BN", "RD", "OG", "YE"],  # color_code: IEC, wirecount: 4
}
# The fills that WireViz gives these colour names (src/wireviz/wv_colors.py)
HEX = {
    "BK": "#000000",
    "WH": "#ffffff",
    "GY": "#999999",
    "PK": "#ff66cc",
    "RD": "#ff0000",
    "OG": "#ff8000",
    "YE": "#ffff00",
    "GN": "#00ff00",
    "BU": "#0066ff",
    "VT": "#8000ff",
    "BN": "#895956",
}
BLACK = "#000000"
# Colours that differ in hue but hardly in grey
LOOK_ALIKE = (("GN", "GY", "OG", "PK"), ("RD", "VT"))
LOOK_ALIKE_SPREAD = 12  # grey levels (0 to 255) between the lightest and the darkest of a group
DARK = 64  # a grey level at or below this counts as a dark line
FILL_TOLERANCE = 30  # grey levels between a sampled wire fill and the grey of its colour

pytestmark = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")


# ---- reading the drawing -------------------------------------------------------------------------
def _hexes(code: str) -> list[str]:
    """The fills of a wire as WireViz draws them in a harness with a three-colour wire: one colour
    three times, two colours striped a-b-a."""
    names = [code[i : i + 2] for i in range(0, len(code), 2)]
    fills = [HEX[n] for n in names]
    if len(fills) == 1:
        return fills * 3
    if len(fills) == 2:
        return [fills[0], fills[1], fills[0]]
    return fills


def _grey(hex_colour: str) -> float:
    """The grey level that Pillow's convert("L") gives this colour (ITU-R 601-2 luma)."""
    r, g, b = (int(hex_colour[i : i + 2], 16) for i in (1, 3, 5))
    return r * 299 / 1000 + g * 587 / 1000 + b * 114 / 1000


def _groups(svg: str, kind: str) -> list[tuple[str, str]]:
    """(title, body) of each `<g class="node">` or `<g class="edge">` of the drawing."""
    out = []
    for body in re.findall(rf'<g id="[^"]*" class="{kind}">(.*?)</g>', svg, re.S):
        title = re.search(r"<title>(.*?)</title>", body, re.S)
        assert title, body[:200]
        out.append((html.unescape(title.group(1)), body))
    return out


def _node(svg: str, name: str) -> str:
    bodies = [body for title, body in _groups(svg, "node") if title == name]
    assert len(bodies) == 1, f"{name}: {len(bodies)} nodes in the drawing"
    return bodies[0]


def _attr(tag: str, name: str) -> str | None:
    found = re.search(rf'\s{name}="([^"]*)"', tag)
    return found.group(1).lower() if found else None


def _texts(body: str) -> list[str]:
    return [
        html.unescape(re.sub(r"<[^>]+>", "", t)).replace("\xa0", " ").strip()
        for t in re.findall(r"<text[^>]*>(.*?)</text>", body, re.S)
    ]


class Stripe:
    """A filled 2 pt stripe of the wire table of a cable, in drawing units."""

    def __init__(self, fill: str, points: str) -> None:
        xs, ys = zip(*((float(a) for a in p.split(",")) for p in points.split()), strict=True)
        self.fill = fill
        self.x0, self.x1, self.y0, self.y1 = min(xs), max(xs), min(ys), max(ys)


def _bands(body: str) -> list[list[Stripe]]:
    """The wire bands of a cable node: runs of thin filled stripes that touch each other."""
    stripes = []
    for tag in re.findall(r"<polygon[^>]*>", body):
        fill, points = _attr(tag, "fill"), _attr(tag, "points")
        if fill and points and fill.startswith("#"):
            s = Stripe(fill, points)
            if s.y1 - s.y0 <= 3 and s.x1 - s.x0 > 10:  # a stripe, not a cell or the background
                stripes.append(s)
    stripes.sort(key=lambda s: s.y0)
    bands: list[list[Stripe]] = []
    for s in stripes:
        if bands and abs(bands[-1][-1].y1 - s.y0) < 0.01:
            bands[-1].append(s)
        else:
            bands.append([s])
    return bands


class Page:
    """The greyscale `.png` with the mapping from the drawing units of the `.svg`."""

    def __init__(self, svg: str, png: Path) -> None:
        with Image.open(png) as im:
            self.grey = im.convert("L")
        view = re.search(r'viewBox="([-\d.]+) ([-\d.]+) ([\d.]+) ([\d.]+)"', svg)
        move = re.search(r'class="graph" transform="[^"]*translate\(([-\d.]+) ([-\d.]+)\)"', svg)
        assert view and move, "the drawing has no viewBox or graph transform"
        self.scale_x = self.grey.width / float(view.group(3))
        self.scale_y = self.grey.height / float(view.group(4))
        self.dx, self.dy = float(move.group(1)), float(move.group(2))

    def median(self, s: Stripe) -> float:
        """The median grey of the middle of a stripe: the pixels whose centre lies inside it."""
        x_mid = (s.x0 + s.x1) / 2
        x0 = int((x_mid + self.dx) * self.scale_x) - 5
        top, bottom = ((s.y0 + self.dy) * self.scale_y, (s.y1 + self.dy) * self.scale_y)
        rows = [y for y in range(int(top), int(bottom) + 1) if top <= y + 0.5 <= bottom]
        rows = rows or [int((top + bottom) / 2)]
        values = [int(self.grey.getpixel((x, y))) for y in rows for x in range(x0, x0 + 11)]  # type: ignore[arg-type]
        return float(statistics.median(values))


@pytest.fixture(scope="module")
def drawing(tmp_path_factory: pytest.TempPathFactory) -> tuple[str, Page]:
    out = tmp_path_factory.mktemp("greyscale")
    warnings: list[str] = []  # the fixture has no revision: that warning is expected here
    made = render_files(FIXTURE, out, ["svg", "png"], warnings)
    assert [p.name for p in made] == ["greyscale.svg", "greyscale.png"]
    assert not [w for w in warnings if "no revision" not in w], warnings
    svg = (out / "greyscale.svg").read_text(encoding="utf-8")
    return svg, Page(svg, out / "greyscale.png")


# ---- the tests -----------------------------------------------------------------------------------
def test_wireviz_reads_the_fixture_as_expected() -> None:
    harness = parse_harness(FIXTURE)
    assert {name: list(c.colors) for name, c in harness.cables.items()} == WIRES


def test_every_wire_has_its_colour_code_written_in_black(drawing: tuple[str, Page]) -> None:
    svg, _ = drawing
    for cable, codes in WIRES.items():
        body = _node(svg, cable)
        texts = "\n".join(_texts(body))
        missing = [
            f"{i}:{code}"
            for i, code in enumerate(codes, 1)
            if not re.search(rf"(?<![0-9]){i}:{code}(?![A-Z])", texts)
        ]
        assert not missing, f"{cable}: no colour code written for {missing}"
        for tag in re.findall(r"<text[^>]*>", body):
            assert _attr(tag, "fill") in (None, "black", BLACK), f"{cable}: {tag}"


def test_every_wire_line_is_drawn_between_black_lines(drawing: tuple[str, Page]) -> None:
    svg, _ = drawing
    drawn: Counter[tuple[str | None, ...]] = Counter()
    for title, body in _groups(svg, "edge"):
        strokes = [_attr(tag, "stroke") for tag in re.findall(r"<path[^>]*>", body)]
        assert len(strokes) >= 3, f"{title}: {strokes}"
        assert strokes[0] == strokes[-1] == BLACK, f"{title}: {strokes}"
        drawn[tuple(strokes[1:-1])] += 1
    # each wire runs from a connector to the cable and from the cable to the other connector
    ends = ("connector to cable", "cable to connector")
    wanted = Counter(tuple(_hexes(c)) for codes in WIRES.values() for c in codes for _ in ends)
    assert drawn == wanted


def test_in_greyscale_every_wire_band_lies_between_dark_lines(drawing: tuple[str, Page]) -> None:
    svg, page = drawing
    for cable, codes in WIRES.items():
        bands = _bands(_node(svg, cable))
        assert [[s.fill for s in band] for band in bands] == [
            [BLACK, *_hexes(code), BLACK] for code in codes
        ], cable
        for code, band in zip(codes, bands, strict=True):
            edges = [page.median(band[0]), page.median(band[-1])]
            assert max(edges) <= DARK, f"{cable} {code}: outline greys {edges}"
            for s in band[1:-1]:
                got = page.median(s)
                assert abs(got - _grey(s.fill)) <= FILL_TOLERANCE, f"{cable} {code}: {got}"


def test_the_look_alike_colours_are_hard_to_tell_apart_in_grey(drawing: tuple[str, Page]) -> None:
    """The fixture is a real test: without the written code, these wires look the same."""
    svg, page = drawing
    greys: dict[str, list[float]] = {}
    for cable, codes in WIRES.items():
        for code, band in zip(codes, _bands(_node(svg, cable)), strict=True):
            if code in HEX:
                greys.setdefault(code, []).extend(page.median(s) for s in band[1:-1])
    for group in LOOK_ALIKE:
        levels = [statistics.median(greys[code]) for code in group]
        assert max(levels) - min(levels) <= LOOK_ALIKE_SPREAD, dict(zip(group, levels, strict=True))
