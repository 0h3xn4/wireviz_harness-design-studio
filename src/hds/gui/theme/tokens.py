# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Design tokens: the one source of every colour, type size, gap and radius of the Workbench.

No Qt import on purpose: the style sheet (`qss.py`), the palette (`palette.py`) and every painter
read these values, and the tests read them without a display. Nothing else in `hds.gui` names a
colour, a font family or a font size (tests/gui/test_theme.py fails if it does).

The values are the look of HDS 5.3: the text-like colours reach 4.5:1 (WCAG 2.2 AA) on every
surface (`bg.canvas`, `bg.surface`, `bg.raised`, `bg.hover`) in both themes; the dark accent takes
dark text. The status colours are named by severity (critical, serious, caution, normal,
standby, off). Colour is never the only carrier of meaning: a finding also has an icon and a word.
The category colours of the canvas (`CATEGORY_TOKENS`, the states of a pin dot) stay CIEDE2000 20
apart for normal sight and for protan, deutan and tritan colour blindness.
"""

from __future__ import annotations

from typing import Final

# ---- colours ------------------------------------------------------------------------------------

LIGHT: Final[dict[str, str]] = {
    "bg.canvas": "#F7F7F8",
    "bg.surface": "#FFFFFF",
    "bg.raised": "#FFFFFF",  # lifted by its border, not by a colour
    "bg.hover": "#F0F1F3",
    "bg.selected": "#E9EFFD",  # the accent at 10 % over the surface
    "border.subtle": "#E4E5E9",
    "border.strong": "#D0D3D9",
    "border.control": "#838B95",  # outline of an input or a check box (3:1, WCAG 1.4.11)
    "text.primary": "#16181D",
    "text.secondary": "#50565F",
    "text.muted": "#646A72",
    "accent": "#1E5EEA",
    "accent.text": "#FFFFFF",  # text and icons on an accent fill
    "accent.hover": "#1A52D0",  # an accent fill under the pointer or pressed
    "focus": "#1E5EEA",
    "status.critical": "#D40002",
    "status.serious": "#B24700",
    "status.caution": "#8D6007",
    "status.normal": "#19784A",
    "status.standby": "#0B6DB2",
    "status.off": "#646A72",
    "state.notchecked": "#5C626F",
    "diff.removed": "#F9DBDC",  # tinted rows: the status colour at 14 % over the surface
    "diff.changed": "#EFE9DC",
    # the Harness canvas
    "canvas.ink": "#16181D",  # block outline, block title, a wired pin dot
    "canvas.block": "#FFFFFF",
    "canvas.splice": "#F0F1F3",
    "canvas.signal": "#0B6DB2",  # the signal name of a pin
    "canvas.target": "#005A1E",  # a pin you can drop a wire on
    "canvas.drop": "#AE8400",  # the drop target under the pointer
    "wire.casing": "#16181D",  # the thin outline that keeps a white or yellow wire visible
    "wire.none": "#646A72",  # a wire without a colour code
    # the signal names of the pin face view (R101): fills, not meanings; kept apart from the
    # role classes below, which colour the roles on the face (VIS4-03)
    "face.1": "#E69F00",
    "face.2": "#1BBBBB",
    "face.3": "#A040C8",
    "face.4": "#F0E442",
    "face.5": "#CC79A7",
    "face.6": "#8A6328",
    # the role classes of the connection overview (R102, TPL-07): the bench convention; the
    # label of each line names its class, and an unknown class is dashed
    "class.power": "#C8102E",
    "class.return": "#16181D",
    "class.signal": "#1B7F3B",
    "class.shield": "#646A72",
    # indigo, not the grey of shield: an unknown role must not pass for a shield (A11Y-04)
    "class.unknown": "#2B1CA8",
}

DARK: Final[dict[str, str]] = {
    "bg.canvas": "#0B0D10",
    "bg.surface": "#111418",
    "bg.raised": "#171B21",
    "bg.hover": "#1D222A",
    "bg.selected": "#1A273D",  # the accent at 16 % over the surface
    "border.subtle": "#222832",
    "border.strong": "#2E3540",
    "border.control": "#6B7380",
    "text.primary": "#E7E9EC",
    "text.secondary": "#A1A8B3",
    "text.muted": "#868E99",
    "accent": "#4C8DFF",
    "accent.text": "#0B0D10",
    "accent.hover": "#78A3FF",
    "focus": "#4C8DFF",
    "status.critical": "#FF4D4F",
    "status.serious": "#FF8A3D",
    "status.caution": "#F5B83D",
    "status.normal": "#3DD68C",
    "status.standby": "#56B4F5",
    "status.off": "#868E99",
    "state.notchecked": "#C1C7CD",
    "diff.removed": "#321C20",
    "diff.changed": "#312B1D",
    "canvas.ink": "#E7E9EC",
    "canvas.block": "#171B21",
    "canvas.splice": "#1D222A",
    "canvas.signal": "#56B4F5",
    "canvas.target": "#42EA90",
    "canvas.drop": "#8A6600",
    "wire.casing": "#A1A8B3",
    "wire.none": "#868E99",
    "face.1": "#E69F00",
    "face.2": "#1BBBBB",
    "face.3": "#6A3FD0",
    "face.4": "#F0E442",
    "face.5": "#D58AB4",
    "face.6": "#8A5928",
    "class.power": "#FF5C5E",
    "class.return": "#E7E9EC",  # "black" on a dark canvas: the ink
    "class.signal": "#3DD68C",
    "class.shield": "#A1A8B3",
    "class.unknown": "#D24DFF",  # violet, apart from the grey of shield (A11Y-04)
}

# The colours of the logo (resources/harness-design-studio.svg); the same in both themes.
BRAND: Final[dict[str, str]] = {
    "purple": "#4a1fb8",
    "amber": "#f2b04a",
    "white": "#ffffff",
    "lavender": "#b8a4ff",  # the third wire
    "orbit": "#6b45d6",  # the orbit line behind the harness
    "rim": "#8f75ec",  # the tile edge: at least 3:1 on light and dark panels
}

# Tokens that carry text or icons (4.5:1 on every surface) and the surfaces they sit on.
SURFACES: Final[tuple[str, ...]] = ("bg.canvas", "bg.surface", "bg.raised", "bg.hover")
TEXT_TOKENS: Final[tuple[str, ...]] = (
    "text.primary",
    "text.secondary",
    "text.muted",
    "accent",
    "status.critical",
    "status.serious",
    "status.caution",
    "status.normal",
    "status.standby",
    "status.off",
    "state.notchecked",
    "canvas.ink",
    "canvas.signal",
)
# Graphics (3:1 on every surface, WCAG 1.4.11): outlines, the focus ring and the canvas marks.
GRAPHIC_TOKENS: Final[tuple[str, ...]] = (
    "border.control",
    "focus",
    "canvas.target",
    "canvas.drop",
    "wire.casing",
    "wire.none",
    *(f"class.{k}" for k in ("power", "return", "signal", "shield", "unknown")),
)
# Colours that are shown side by side and must stay apart for colour-blind people too: the
# severities of the rule check and the selection.
DISTINCT_TOKENS: Final[tuple[str, ...]] = (
    "status.critical",
    "status.caution",
    "status.normal",
    "accent",
)
# The category colours: the fills of a pin dot on the canvas, which tell its state (no wire,
# wired, a valid drop, the drop under the pointer, selected). They are shown side by side and
# stay apart by CIEDE2000 20 or more for normal sight and in the simulated protan, deutan and
# tritan colour blindness (tests/test_theme_tokens.py). The WireViz wire colours are data, not
# categories of the Workbench, and are not in this set.
CATEGORY_TOKENS: Final[tuple[str, ...]] = (
    "canvas.block",
    "canvas.ink",
    "canvas.target",
    "canvas.drop",
    "accent",
)
CATEGORY_DELTA_E: Final[float] = 20.0  # the least CIEDE2000 distance between two categories
# The face palette of the pin face view (R101): the fill of a pin by its signal name, when its net
# has no role class, in the order the names first appear on the face; a role class has its own
# colour (`class.*`, as in the connection overview: VIS4-03), and a name past the sixth gets the
# neutral fill with a dashed outline, so that no colour stands for two groups. The palette colours
# stay CIEDE2000 20 or more apart from each other and from the role classes, the neutral fill, the
# block and the accent (normal sight); the legend and the tooltip name each group, so colour is
# never the only carrier. A pin number on a fill is drawn in `canvas.ink` or `canvas.block`,
# whichever reaches 4.5:1 (tests/test_theme_tokens.py). They carry no engineering meaning.
FACE_TOKENS: Final[tuple[str, ...]] = tuple(f"face.{n}" for n in range(1, 7))
# the colours a face palette colour must stay apart from (see above)
FACE_APART_FROM: Final[tuple[str, ...]] = (
    *(f"class.{k}" for k in ("power", "return", "signal", "shield", "unknown")),
    "canvas.splice",
    "canvas.block",
    "accent",
)

# ---- type, space, shape -------------------------------------------------------------------------

FONT_UI: Final[str] = "Inter"  # bundled (resources/fonts), registered by theme/fonts.py
FONT_MONO: Final[str] = "JetBrains Mono"  # IDs, pin numbers, part numbers, paths
# Sizes in px at 100 %: caption, small and table cells, body (the base), section title, page
# title, display. Weights are 400, 500 and 600 only. Code asks the theme (`theme.font(name)`).
TYPE_SCALE: Final[dict[str, int]] = {
    "caption": 11,
    "small": 12,
    "base": 13,
    "section": 15,
    "title": 18,
    "display": 22,
}
WEIGHTS: Final[tuple[int, ...]] = (400, 500, 600)
SPACING: Final[tuple[int, ...]] = (4, 8, 12, 16, 24, 32)  # the 4 px grid; `theme.space(n)`
# The gaps of a layout that sets none of its own (the style hands them out instead of Fusion's
# 9 px margins and 6 px spacing, which are off the grid: POL-03).
LAYOUT_MARGIN: Final[int] = 12
LAYOUT_SPACING: Final[int] = 8
# OpenType features of a number that changes (the selection count, the zoom): tabular figures,
# so that it does not jitter (POL-04). Not for the whole interface: Inter's tabular forms
# widen the hyphen and the 1 too, and IDs such as IF-1 or REQ-EX-001 would look spaced out.
NUMBER_FEATURES: Final[dict[str, int]] = {"tnum": 1}
CONTROL_HEIGHT: Final[int] = 32  # buttons, combo boxes and line edits at 100 %
ICON_SIZE: Final[int] = 16  # icons in buttons, menus, tabs and the toolbar
LOGO_SIZE: Final[int] = 64  # the logo on the empty Harness tab
RADIUS_CONTROL: Final[int] = 6
FOCUS_RING: Final[int] = 2
PX_PER_PT: Final[float] = 96 / 72  # Qt's logical px per point


# ---- contrast helpers ---------------------------------------------------------------------------


def _lin(c: int) -> float:
    s = c / 255
    return s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4


def luminance(hex_colour: str) -> float:
    """WCAG 2.x relative luminance of `#RRGGBB`."""
    r, g, b = (int(hex_colour[i : i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def contrast(a: str, b: str) -> float:
    """WCAG 2.x contrast ratio between two #RRGGBB colours."""
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)
