# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The look of the Workbench (the design of HDS 5.3), checked without a display.

- One token source: every colour, type size and gap of `hds.gui` comes from
  `hds/gui/theme/tokens.py`; no other GUI module writes a colour, a font family or a font size.
- WCAG 2.2 AA in the light and the dark theme: text and icon colours 4.5:1 on every surface,
  outlines and canvas marks 3:1; the severities stay apart for colour-blind people; the category
  colours of the canvas stay CIEDE2000 20 apart for normal sight and in the simulated protan,
  deutan and tritan colour blindness (REQ-UX-01).
- Gaps come from the spacing scale of the tokens (REQ-UX-04).
- The logo: one SVG, in the brand colours, with a rim that stays visible on dark panels.
- The bundled fonts, the logo and the licence texts are package data of the wheel, have REUSE
  statements and are listed by tools/collect_licences.py."""

from __future__ import annotations

import ast
import importlib
import itertools
import math
import re
import sys
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

pytest.importorskip("PySide6")  # hds.gui.theme imports Qt; tokens.py itself does not

from hds.gui.theme.tokens import (  # noqa: E402
    BRAND,
    CATEGORY_DELTA_E,
    CATEGORY_TOKENS,
    CONTROL_HEIGHT,
    DARK,
    DISTINCT_TOKENS,
    FACE_APART_FROM,
    FACE_TOKENS,
    FONT_MONO,
    FONT_UI,
    GRAPHIC_TOKENS,
    LIGHT,
    SPACING,
    SURFACES,
    TEXT_TOKENS,
    TYPE_SCALE,
    WEIGHTS,
    _lin,
    contrast,
)

ROOT = Path(__file__).resolve().parents[1]
GUI = ROOT / "src" / "hds" / "gui"
THEME = GUI / "theme"
RESOURCES = GUI / "resources"
SVG = RESOURCES / "harness-design-studio.svg"
THEMES = {"light": LIGHT, "dark": DARK}

# ---- WCAG 2.2 AA ---------------------------------------------------------------------------------


def test_the_contrast_formula() -> None:
    assert contrast("#000000", "#FFFFFF") == pytest.approx(21.0)
    assert contrast("#777777", "#777777") == pytest.approx(1.0)


def test_both_themes_have_the_same_tokens() -> None:
    assert set(LIGHT) == set(DARK)
    assert all(re.fullmatch(r"#[0-9A-F]{6}", v) for t in THEMES.values() for v in t.values())


@pytest.mark.parametrize("theme", THEMES)
def test_text_and_status_colours_meet_aa_for_text(theme: str) -> None:
    t = THEMES[theme]
    for token in TEXT_TOKENS:
        for surface in SURFACES:
            assert contrast(t[token], t[surface]) >= 4.5, (theme, token, surface)
    assert contrast(t["accent.text"], t["accent"]) >= 4.5
    assert contrast(t["accent.text"], t["accent.hover"]) >= 4.5
    for tint in ("diff.removed", "diff.changed", "bg.selected"):  # rows with a tinted ground
        assert contrast(t["text.primary"], t[tint]) >= 4.5, (theme, tint)


@pytest.mark.parametrize("theme", THEMES)
def test_outlines_focus_and_canvas_marks_meet_aa_for_graphics(theme: str) -> None:
    t = THEMES[theme]
    for token in GRAPHIC_TOKENS:
        for surface in SURFACES:
            assert contrast(t[token], t[surface]) >= 3.0, (theme, token, surface)
    # a pin dot without a wire is the block colour inside an outline in the ink colour
    assert contrast(t["canvas.ink"], t["canvas.block"]) >= 4.5


# The published colour-vision-deficiency simulation matrices (2009), full severity, linear RGB.
CVD = {
    "protan": [
        [0.152286, 1.052583, -0.204868],
        [0.114503, 0.786281, 0.099216],
        [-0.003882, -0.048116, 1.051998],
    ],
    "deutan": [
        [0.367322, 0.860646, -0.227968],
        [0.280085, 0.672501, 0.047413],
        [-0.011820, 0.042940, 0.968881],
    ],
    "tritan": [
        [1.255528, -0.076749, -0.178779],
        [-0.078411, 0.930809, 0.147602],
        [0.004733, 0.691367, 0.303900],
    ],
}


def _lab(rgb: list[float]) -> tuple[float, float, float]:
    r, g, b = rgb
    x = 0.4124 * r + 0.3576 * g + 0.1805 * b
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = 0.0193 * r + 0.1192 * g + 0.9505 * b

    def f(v: float) -> float:
        return v ** (1 / 3) if v > 0.008856 else 7.787 * v + 16 / 116

    fx, fy, fz = f(x / 0.95047), f(y), f(z / 1.08883)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def _views(hex_colour: str) -> list[tuple[float, float, float]]:
    """The colour in CIELAB for normal sight and for the three kinds of colour blindness."""
    lin = [_lin(int(hex_colour[i : i + 2], 16)) for i in (1, 3, 5)]
    views = [lin]
    for m in CVD.values():
        views.append(
            [max(0.0, min(1.0, sum(m[r][c] * lin[c] for c in range(3)))) for r in range(3)]
        )
    return [_lab(v) for v in views]


@pytest.mark.parametrize("theme", THEMES)
def test_severities_and_selection_stay_apart_for_colour_blind_people(theme: str) -> None:
    """Error, warning, pass and the selection stay apart: 20 (CIELAB distance) for normal sight
    and 6 in the worst simulated colour blindness (protan, deutan, tritan). Red and amber come
    close for protanopia, so two colours that come closer than 12 there must belong to findings
    with icons of different shapes (octagon, triangle, circle) and the word of the severity is
    in the row as well."""
    from hds.gui.check_dialog import SEVERITY_ICONS

    icon_of = {token: name for name, token in SEVERITY_ICONS.values()}
    icon_of["status.normal"] = "pass"  # a waived finding
    t = THEMES[theme]
    views = {c: _views(t[c]) for c in DISTINCT_TOKENS}
    for a, b in itertools.combinations(DISTINCT_TOKENS, 2):
        dist = [math.dist(views[a][i], views[b][i]) for i in range(4)]
        assert dist[0] >= 20, f"{theme}: {a} and {b} look alike (dE {dist[0]:.1f})"
        assert min(dist) >= 6, f"{theme}: {a} and {b} (dE {min(dist):.1f}, colour blindness)"
        if min(dist) < 12:
            assert a in icon_of and b in icon_of and icon_of[a] != icon_of[b], (theme, a, b)


def _de2000(lab1: tuple[float, float, float], lab2: tuple[float, float, float]) -> float:
    """The CIEDE2000 colour difference (CIE 142-2001; Sharma, Wu and Dalal, 2005)."""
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


# Pairs of the test data of Sharma, Wu and Dalal (2005): L*a*b* 1, L*a*b* 2, CIEDE2000.
SHARMA = [
    ((50.0, 2.6772, -79.7751), (50.0, 0.0, -82.7485), 2.0425),
    ((50.0, -1.0, 2.0), (50.0, 0.0, 0.0), 2.3669),
    ((50.0, 2.5, 0.0), (73.0, 25.0, -18.0), 27.1492),
    ((50.0, 2.5, 0.0), (50.0, 3.2592, 0.335), 1.0),
    ((60.2574, -34.0099, 36.2677), (60.4626, -34.1751, 39.4387), 1.2644),
    ((22.7233, 20.0904, -46.694), (23.0331, 14.973, -42.5619), 2.0373),
    ((2.0776, 0.0795, -1.135), (0.9033, -0.0636, -0.5514), 0.9082),
]


@pytest.mark.parametrize(("lab1", "lab2", "want"), SHARMA)
def test_the_ciede2000_formula(
    lab1: tuple[float, float, float], lab2: tuple[float, float, float], want: float
) -> None:
    assert _de2000(lab1, lab2) == pytest.approx(want, abs=1e-4)
    assert _de2000(lab2, lab1) == pytest.approx(want, abs=1e-4)


def test_the_simulation_keeps_grey_and_merges_red_and_green_for_protans() -> None:
    grey = _views("#777777")
    assert all(_de2000(grey[0], v) < 1 for v in grey[1:])  # grey stays grey
    red, green = _views("#D00000"), _views("#00A000")
    assert _de2000(red[0], green[0]) > 50 and _de2000(red[1], green[1]) < _de2000(red[0], green[0])


@pytest.mark.parametrize("theme", THEMES)
def test_category_colours_stay_apart_for_colour_blind_people(theme: str) -> None:
    """The fills of a pin dot (no wire, wired, a valid drop, the drop under the pointer,
    selected) differ by CIEDE2000 20 or more for normal sight and for protan, deutan and tritan
    colour blindness (full severity). The WireViz wire colours are data and are not checked."""
    t = THEMES[theme]
    views = {c: _views(t[c]) for c in CATEGORY_TOKENS}
    sights = ("normal", *CVD)
    for a, b in itertools.combinations(CATEGORY_TOKENS, 2):
        for i, sight in enumerate(sights):
            d = _de2000(views[a][i], views[b][i])
            assert d >= CATEGORY_DELTA_E, f"{theme}, {sight}: {a} and {b} (dE00 {d:.1f})"


def test_the_canvas_paints_the_pin_states_in_the_category_colours() -> None:
    """Each category token is painted by the canvas, so the set is the one on the screen."""
    # the canvas and its layers and items (R108)
    text = "".join(p.read_text(encoding="utf-8") for p in sorted(GUI.glob("harness_canvas*.py")))
    for token in CATEGORY_TOKENS:
        assert f'"{token}"' in text, token
    assert CATEGORY_DELTA_E == 20.0


@pytest.mark.parametrize("theme", THEMES)
def test_the_face_groups_differ_and_carry_a_readable_pin_number(theme: str) -> None:
    """The colour groups of the pin face view (R101) differ by CIEDE2000 20 or more for normal
    sight, and a pin number reaches 4.5:1 on each fill in the ink or the block colour."""
    t = THEMES[theme]
    views = {c: _views(t[c]) for c in FACE_TOKENS}
    for a, b in itertools.combinations(FACE_TOKENS, 2):
        d = _de2000(views[a][0], views[b][0])
        assert d >= CATEGORY_DELTA_E, f"{theme}: {a} and {b} (dE00 {d:.1f})"
    for token in FACE_TOKENS:
        best = max(contrast(t[token], t["canvas.ink"]), contrast(t[token], t["canvas.block"]))
        assert best >= 4.5, (theme, token)
    assert (GUI / "pin_face_view.py").read_text(encoding="utf-8").count("FACE_TOKENS") >= 1


@pytest.mark.parametrize("theme", THEMES)
def test_the_face_palette_stays_apart_from_the_role_classes(theme: str) -> None:
    """VIS4-03: the face paints the roles in the class colours of the overview and the signal
    names in the face palette. A palette colour near a class colour (the old bluish green next
    to the green of `signal`, sky blue next to the grey of `shield`) would mean a role that the
    pin does not have; a class colour carries a readable pin number too."""
    t = THEMES[theme]
    for face in FACE_TOKENS:
        for other in FACE_APART_FROM:
            d = _de2000(_views(t[face])[0], _views(t[other])[0])
            assert d >= CATEGORY_DELTA_E, f"{theme}: {face} and {other} (dE00 {d:.1f})"
    for k in ("power", "return", "signal", "shield"):
        token = t[f"class.{k}"]
        best = max(contrast(token, t["canvas.ink"]), contrast(token, t["canvas.block"]))
        assert best >= 4.5, (theme, k)


@pytest.mark.parametrize("theme", THEMES)
def test_a_drop_target_under_the_pointer_differs_from_the_others(theme: str) -> None:
    t = THEMES[theme]
    assert t["canvas.drop"] != t["canvas.target"]
    assert t["accent"] not in (t["canvas.drop"], t["canvas.target"])


def test_type_spacing_and_weights_are_the_scales_of_the_design() -> None:
    assert tuple(TYPE_SCALE.values()) == (11, 12, 13, 15, 18, 22)
    assert SPACING == (4, 8, 12, 16, 24, 32)
    assert all(s % 4 == 0 for s in SPACING) and CONTROL_HEIGHT in SPACING
    assert WEIGHTS == (400, 500, 600)
    assert (FONT_UI, FONT_MONO) == ("Inter", "JetBrains Mono")


# ---- one token source ----------------------------------------------------------------------------

HEX = re.compile(r"#[0-9a-fA-F]{3,8}\b")
FAMILIES = {
    "Inter", "JetBrains Mono", "Segoe UI", "Consolas", "Arial", "Helvetica", "Courier",
    "Courier New", "Times New Roman", "monospace", "sans-serif", "system-ui",
}  # fmt: skip
SIZE_SETTERS = {"setPixelSize", "setPointSize", "setPointSizeF"}
GAP_SETTERS = {
    "setSpacing", "setContentsMargins", "addSpacing", "setHorizontalSpacing",
    "setVerticalSpacing", "insertSpacing",
}  # fmt: skip


def _is_number(node: ast.expr) -> bool:
    return isinstance(node, ast.Constant) and isinstance(node.value, int | float)


def _is_gap_number(node: ast.expr) -> bool:
    """A gap written as a number other than 0 (a gap is `theme.space(n)` or 0)."""
    return _is_number(node) and isinstance(node, ast.Constant) and node.value != 0


def _violations(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docstrings = {
        id(n.body[0].value)
        for n in ast.walk(tree)
        if isinstance(n, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef)
        and n.body
        and isinstance(n.body[0], ast.Expr)
        and isinstance(n.body[0].value, ast.Constant)
    }
    found: list[str] = []
    for node in ast.walk(tree):
        where = f"{path.relative_to(GUI)}:{getattr(node, 'lineno', 0)}"
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if id(node) in docstrings:
                continue
            if HEX.search(node.value):
                found.append(f"{where}: colour {node.value!r}")
            if node.value in FAMILIES or "font-family" in node.value or "font-size" in node.value:
                found.append(f"{where}: font {node.value!r}")
        elif isinstance(node, ast.Call):
            f = node.func
            name = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")
            if name == "QColor" and (
                sum(_is_number(a) for a in node.args) >= 3
                or any(isinstance(a, ast.Constant) and isinstance(a.value, str) for a in node.args)
            ):
                found.append(f"{where}: QColor with a literal")
            if name in SIZE_SETTERS and node.args and _is_number(node.args[0]):
                found.append(f"{where}: {name} with a number")
            if (
                name in ("QFont", "setFamily")
                and node.args
                and isinstance(node.args[0], ast.Constant)
            ):
                found.append(f"{where}: {name} with a literal")
            if name == "setStyleSheet":
                found.append(f"{where}: setStyleSheet outside the theme")
            if name in GAP_SETTERS and any(_is_gap_number(a) for a in node.args):
                found.append(f"{where}: {name} with a number (use theme.space(n))")
    return found


def test_the_gap_check_finds_a_number() -> None:
    tree = ast.parse("box.setSpacing(6)\nbox.setContentsMargins(0, 0, 0, 0)\n")
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)]
    assert [any(_is_gap_number(a) for a in c.args) for c in calls] == [True, False]


def test_no_colour_font_or_style_sheet_outside_the_theme_package() -> None:
    files = sorted(p for p in GUI.rglob("*.py") if THEME not in p.parents)
    assert files
    found = [v for p in files for v in _violations(p)]
    assert not found, "use the tokens of hds/gui/theme/tokens.py:\n" + "\n".join(found)


# ---- the logo ------------------------------------------------------------------------------------

PANELS = {
    "dark taskbar": "#1C1C1C", "dark window": "#202020", "dark dock": "#2B2B2B",
    "dark header bar": "#303030", "light taskbar": "#F3F3F3", "light window": "#FAFAFA",
    "white": "#FFFFFF",
}  # fmt: skip


@pytest.mark.parametrize("panel", PANELS)
def test_the_rim_of_the_logo_stays_visible_on_light_and_dark_panels(panel: str) -> None:
    assert contrast(BRAND["rim"], PANELS[panel]) >= 3.0, panel


def test_the_logo_svg_is_drawn_in_the_brand_colours() -> None:
    root = ET.fromstring(SVG.read_bytes())  # noqa: S314 (our own file)
    assert root.get("viewBox") == "0 0 64 64"
    colours = {
        v.lower()
        for el in root.iter()
        for k in ("fill", "stroke")
        if (v := el.get(k)) and v.startswith("#")
    }
    brand = {c.lower() for c in BRAND.values()} | {"#fff"}
    assert colours <= brand, colours - brand
    assert {BRAND["purple"], BRAND["rim"], BRAND["amber"]} <= colours
    # REUSE-IgnoreStart (the text below is a check, not the licence of this file)
    assert "SPDX-License-Identifier: GPL-3.0-only" in SVG.read_text(encoding="utf-8")
    # REUSE-IgnoreEnd


# ---- package data, REUSE, licences ---------------------------------------------------------------

FONT_FILES = {
    "Inter-Regular.ttf", "Inter-Medium.ttf", "Inter-SemiBold.ttf", "JetBrainsMono-Regular.ttf",
    "JetBrainsMono-Medium.ttf",
}  # fmt: skip
FONT_LICENCES = {"OFL-1.1-Inter.txt", "OFL-1.1-JetBrains-Mono.txt"}
# the fonts are package data of hds, not of hds.gui: the pictures of hds.block_outputs draw with
# Inter too (R217, PATHS-03), and the core reads nothing of the GUI
FONTS = ROOT / "src" / "hds" / "fonts"


def test_the_fonts_and_their_licences_are_in_the_source_tree() -> None:
    names = {p.name for p in FONTS.iterdir()}
    assert FONT_FILES | FONT_LICENCES == names
    for name in FONT_FILES:
        assert (FONTS / name).read_bytes()[:4] == b"\x00\x01\x00\x00"  # TrueType
    for name in FONT_LICENCES:
        text = (FONTS / name).read_text(encoding="utf-8")
        assert "SIL OPEN FONT LICENSE Version 1.1" in text
    icons = (RESOURCES / "LICENSE-icons.txt").read_text(encoding="utf-8")
    assert "ISC License" in icons and "The MIT License" in icons


def _package_data(package: str = "hds.gui") -> list[str]:
    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return list(config["tool"]["setuptools"]["package-data"][package])


def test_the_wheel_package_data_holds_the_fonts_the_logo_and_the_licences() -> None:
    patterns = _package_data()
    base = GUI
    shipped = {p.relative_to(base).as_posix() for pat in patterns for p in base.glob(pat)}
    wanted = {
        "resources/harness-design-studio.svg",
        "resources/harness-design-studio.ico",
        "resources/LICENSE-icons.txt",
    }
    assert wanted <= shipped, wanted - shipped
    every = {p.relative_to(base).as_posix() for p in RESOURCES.rglob("*") if p.is_file()}
    assert every == shipped, every ^ shipped  # nothing in resources/ is left out of the wheel
    core = ROOT / "src" / "hds"
    fonts = {p.relative_to(core).as_posix() for pat in _package_data("hds") for p in core.glob(pat)}
    assert {f"fonts/{n}" for n in FONT_FILES | FONT_LICENCES} <= fonts


def test_every_resource_has_a_reuse_statement() -> None:
    reuse = tomllib.loads((ROOT / "REUSE.toml").read_text(encoding="utf-8"))
    covered: set[Path] = set()
    for note in reuse["annotations"]:
        assert note["SPDX-License-Identifier"] and note["SPDX-FileCopyrightText"]
        for pattern in note["path"]:
            covered |= set(ROOT.glob(pattern))
    for path in [*RESOURCES.rglob("*"), *FONTS.rglob("*")]:
        if not path.is_file():
            continue
        text = path.read_bytes()
        assert path in covered or b"SPDX-License-Identifier" in text, path


def test_the_licence_tool_lists_the_bundled_works() -> None:
    tools = str(ROOT / "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    cl = importlib.import_module("collect_licences")
    rows = cl.bundled()
    assert {r["licence"] for r in rows} == {"OFL-1.1", "ISC AND MIT"}
    assert all(r["verdict"] == "allowed" for r in rows), rows
    files = {Path(r["files"][0]).name for r in rows}
    assert FONT_LICENCES | {"LICENSE-icons.txt"} == files
