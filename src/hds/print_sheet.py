# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The sheet of the PDF for print (roadmap R91, R104 TPL-17) without its drawing: the papers, the
title frame of a harness, the place of the picture and the height of its smallest text, and the
size of the WireViz drawing of a harness.

`hds.harness_pdf` draws the PDF on these places; the rule `pdf-text-size` (`hds.drc`) and the
export compare the smallest text with the team limit (`plan.json` `pdf_min_text_mm`,
`small_text_warning`). No limit is built in.

    frame, warnings = title_frame(view)
    size, dpi, font = drawing_size(view)          # WireViz draws it (Graphviz dot), kept
    text_by_paper(size, dpi, font, frame)        # {"A0": 2.1, ..., "A4": 0.6} mm

The drawing is made as the export makes it: `wireviz.parse()` with the revision of the harness
on the drawing (`drawing_revision`, `with_revision_label`, AUD-12)."""

from __future__ import annotations

import hashlib
import html
import io
import json
import math
import re
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from PIL import Image, UnidentifiedImageError

from hds.git_show import git_revision
from hds.pdf_fonts import text_width_pt
from hds.vocabulary import field_text

if TYPE_CHECKING:
    from hds.adapter import HarnessView
    from hds.dot_limit import DotStopped

SHEETS: dict[str, tuple[float, float]] = {
    "A0": (1189.0, 841.0),
    "A1": (841.0, 594.0),
    "A2": (594.0, 420.0),
    "A3": (420.0, 297.0),
    "A4": (297.0, 210.0),
}  # mm, landscape (a drawing taller than wide turns the sheet to portrait, VIS4-01)
DEFAULT_SHEET = "A3"
TO_FILL = "to fill in"
SUB_VERSION = "Sub-Version"  # the cell of the latest change of the register (R110)
# Graphviz draws a text at 14 pt when nothing sets its size, and WireViz sets none; a `tweak` of
# the harness may (`smallest_font_pt` reads the graph).
GRAPHVIZ_FONT_PT = 14.0
GRAPHVIZ_DPI = 96.0  # the PNG of Graphviz, when the file names no resolution of its own
MAX_ENLARGE = 2.0  # a small picture grows to at most twice its size: a PNG gets blurred

# the layout of the sheet (mm): a frame inside the paper edge, the title frame at its foot
MARGIN_MM = 10.0
PAD_MM = 1.5
CELL_MM = 9.0  # the height of a cell of the title frame
TITLE_MM = 11.0  # the height of the title row
CELL_MIN_MM = 85.0  # the narrowest column of the title frame
# the narrowest column of the title frame of a drawing split over several sheets (VIS6-07: on A4
# two columns and six rows took 65 mm, a third of each sheet); a long value takes two columns
CELL_NARROW_MM = 55.0
CELL_FIT_PT = 7.0  # a value of the narrow frame fits its column at this size, else it takes two
# the frame of a split sheet holds the page as "12 of 12 (drawing sheet 12 of 12)" at the most
PAGE_SAMPLE = "99 of 99 (drawing sheet 99 of 99)"
# a drawing shrinks to keep its tables on sheet 1 (VIS6-19), its smallest text never below this
# nor below the team limit (`plan.json` `pdf_min_text_mm`)
LEAST_TEXT_MM = 3.0
LOGO_MM = 50.0  # the width of the cell of the logo and the company
# a drawing split over several sheets (VIS4-01): the band that two neighbouring sheets share, so
# that they can be laid together, the two lines above the drawing that name the sheet, and the
# margin around its part of the picture that holds the overlap marks (VIS5-03: never on the
# picture, and at least one line height between the heading and the picture)
OVERLAP_MM = 10.0
SHEET_HEAD_MM = 9.5
SHEET_MARGIN_MM = 4.0
# the line of the disclaimer inside the frame, right above the title frame: under the frame, in
# the margin, it was 3 to 6 mm from the edge of the paper, which many printers do not print
# (VIS9-05); the room of the drawing starts above it
NOTICE_MM = 3.5

PT_PER_MM = 72 / 25.4


def mm(pt: float) -> float:
    return pt / PT_PER_MM


def pt(mm: float) -> float:
    return mm * PT_PER_MM


# ---- the data of the title frame ----------------------------------------------------------------
@dataclass(frozen=True)
class TitleFrame:
    """What the title frame of every page shows. `cells` are (name, value) in their order after
    the title; `logo` the picture of `metadata.company` (RGB) or None."""

    title: str
    cells: tuple[tuple[str, str], ...]
    company: str = ""
    logo: Image.Image | None = None
    name: str = "harness"


def _given(value: Any) -> bool:
    return value is not None and str(value).strip() != ""


def last_revision(metadata: Any) -> str | None:
    """The last entry of the WireViz `metadata.revisions` with its date (`B, 2026-12-18`), in the
    order of the file (as `hds.export.drawing_revision`); None without one."""
    revisions = metadata.get("revisions") if isinstance(metadata, dict) else None
    if not isinstance(revisions, dict) or not revisions:
        return None
    key, entry = list(revisions.items())[-1]
    date = entry.get("date") if isinstance(entry, dict) else None
    return f"{key}, {date}" if _given(date) else str(key)


def company_logo(folder: Path, company: Any) -> tuple[Image.Image | None, list[str]]:
    """The first picture of `metadata.company` that Pillow can read, as RGB on white, and the
    warnings on the ones it cannot (an SVG picture, a missing file)."""
    from hds.adapter import company_logos, logo_path

    warnings: list[str] = []
    for attrs in company_logos(company):
        rel = logo_path(attrs.get("src", ""))
        if rel is None:
            continue
        path = folder / rel
        if not path.is_file():
            warnings.append(f"The logo {rel} is not there: the PDF shows no logo.")
            continue
        if path.suffix.lower() == ".svg":
            warnings.append(
                f"The logo {rel} is an SVG picture: the PDF takes a PNG or JPEG logo "
                "(Logo… in the Inspector). The PDF shows the company without it."
            )
            continue
        try:
            with Image.open(path) as img:
                img.load()
                rgba = img.convert("RGBA")
        except (OSError, UnidentifiedImageError, ValueError) as exc:
            warnings.append(f"The logo {rel} cannot be read ({exc}): the PDF shows no logo.")
            continue
        white = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        return Image.alpha_composite(white, rgba).convert("RGB"), warnings
    return None, warnings


def title_frame(view: HarnessView, yml: Path | None = None) -> tuple[TitleFrame, list[str]]:
    """The title frame of the harness `view` (its file `yml`, default `view.path`), and the
    warnings on its logo. The Git revision is that of the file (`hds.git_show.git_revision`)."""
    from hds.adapter import company_text

    yml = Path(yml) if yml is not None else view.path
    metadata = view.yaml_data.get("metadata")
    metadata = metadata if isinstance(metadata, dict) else {}
    meta = view.meta.harness
    types = view.config.types
    name = yml.stem if yml is not None else view.name
    cells: list[tuple[str, str]] = [("Harness", name)]
    if _given(meta.label):
        cells.append(("Label", str(meta.label)))
    pn = metadata.get("pn")
    cells.append(("Part number", str(pn) if _given(pn) else TO_FILL))
    cells.append(("Revision", last_revision(metadata) or TO_FILL))
    # the latest row of the change register (R110), only when the register has one: the export
    # stamps no version that was not typed
    change = view.meta.latest_change
    if change is not None:
        cells.append((SUB_VERSION, change.line))
    if meta.kind:
        kind_name = types.kind_name(meta.kind)
        shown = f"{meta.kind} ({kind_name})" if kind_name and kind_name != meta.kind else meta.kind
        cells.append(("Kind", shown))
    values = dict(meta.fields)
    for f in types.fields_of_kind(meta.kind):
        text = field_text(values.get(f.name), f.unit)
        cells.append((f.name, text or TO_FILL))
    revision = git_revision(yml) if yml is not None else None
    cells.append(("Git revision", revision or "not in Git"))
    title = metadata.get("title")
    folder = yml.parent if yml is not None else Path.cwd()
    logo, warnings = company_logo(folder, metadata.get("company"))
    frame = TitleFrame(
        title=str(title) if _given(title) else TO_FILL,
        cells=tuple(cells),
        company=company_text(metadata.get("company")),
        logo=logo,
        name=name,
    )
    return frame, warnings


def smallest_font_pt(graph_source: str) -> float:
    """The smallest font size of a WireViz graph (Graphviz source): 14 pt, the size of Graphviz
    when nothing sets one, or a smaller `fontsize` or `point-size` that a `tweak` sets."""
    sizes = [
        float(m.group(1))
        for m in re.finditer(
            r"""(?:fontsize|point-size)\s*=\s*["']?([0-9]*\.?[0-9]+)""", graph_source
        )
    ]
    return min([GRAPHVIZ_FONT_PT, *(s for s in sizes if s > 0)])


# ---- the places on a paper ------------------------------------------------------------------
@dataclass(frozen=True)
class Box:
    x: float
    y: float
    w: float
    h: float


class SheetLayout:
    """The places on one paper: the frame, the title frame at its foot and the room above it
    (the picture of the harness goes into `room`). The paper is landscape unless `portrait`.
    `narrow`: the title frame of a drawing split over several sheets, with columns of at least
    `CELL_NARROW_MM`, a value too long for one of them over two (VIS6-07). `places` holds the
    column, the row and the columns taken of each cell of the frame (its cells, the page, the
    print line)."""

    def __init__(
        self, paper: str, frame: TitleFrame, portrait: bool = False, narrow: bool = False
    ) -> None:
        if paper not in SHEETS:
            raise ValueError(f"{paper}: the paper is one of {', '.join(SHEETS)}.")
        w_mm, h_mm = SHEETS[paper]
        if portrait:
            w_mm, h_mm = h_mm, w_mm
        self.paper, self.frame = paper, frame
        self.orientation = "portrait" if portrait else "landscape"
        self.width, self.height = pt(w_mm), pt(h_mm)
        m = pt(MARGIN_MM)
        self.inner = Box(m, m, self.width - 2 * m, self.height - 2 * m)
        has_logo = frame.logo is not None or bool(frame.company)
        self.logo_w = pt(LOGO_MM) if has_logo else 0.0
        cells_w = self.inner.w - self.logo_w
        self.narrow = narrow
        self.cols = max(2, int(mm(cells_w) // (CELL_NARROW_MM if narrow else CELL_MIN_MM)))
        self.col_w = cells_w / self.cols
        values = [v for _, v in frame.cells] + [PAGE_SAMPLE]
        spans = [self._span(v) for v in values] + [min(2, self.cols) if narrow else 1]
        self.places = _pack(spans, self.cols, stretch=narrow)
        self.rows = max(row for _, row, _ in self.places) + 1
        self.strip_h = pt(TITLE_MM) + self.rows * pt(CELL_MM)
        pad = pt(PAD_MM) * 2
        top = self.inner.y + self.strip_h + pt(NOTICE_MM)
        self.room = Box(
            self.inner.x + pad,
            top + pad,
            self.inner.w - 2 * pad,
            self.inner.h - self.strip_h - pt(NOTICE_MM) - 2 * pad,
        )

    def _span(self, value: str) -> int:
        """The columns a value takes: one, or in the narrow frame as many as it needs to fit at
        `CELL_FIT_PT` (at most all)."""
        if not self.narrow:
            return 1
        need = text_width_pt(value, CELL_FIT_PT) + 2 * pt(PAD_MM)
        return min(self.cols, max(1, math.ceil(need / self.col_w)))

    @property
    def sheet_room(self) -> Box:
        """The room of the part of the drawing on a sheet of a split drawing: under the lines
        that name the sheet, inside a margin for the overlap marks (VIS5-03)."""
        r, m = self.room, pt(SHEET_MARGIN_MM)
        return Box(r.x + m, r.y + m, r.w - 2 * m, r.h - pt(SHEET_HEAD_MM) - 2 * m)


def _pack(spans: list[int], cols: int, stretch: bool) -> list[tuple[int, int, int]]:
    """(column, row, columns taken) of cells of `spans` columns, row by row in their order. A
    cell that does not fit the rest of its row starts the next one; with `stretch` the cell
    before it then takes the rest of the row, so that no row has a hole."""
    places: list[tuple[int, int, int]] = []
    col = row = 0
    for span in spans:
        if col + span > cols:
            if stretch and places:
                c, r, s = places[-1]
                places[-1] = (c, r, cols - c)
            col, row = 0, row + 1
        places.append((col, row, span))
        col += span
    return places


@dataclass(frozen=True)
class Placement:
    """How the drawing goes on the paper (VIS4-01): the layout of its pages (landscape, or
    portrait for a drawing taller than wide), its scale (1.0 = the natural size of WireViz, 100
    %), and, for a drawing split over several sheets at its natural size, the pixel box (left,
    top, right, bottom) of each sheet, row by row. One sheet when `boxes` is empty."""

    layout: SheetLayout
    scale: float
    font_pt: float
    boxes: tuple[tuple[int, int, int, int], ...] = ()
    across: int = 1
    down: int = 1

    @property
    def sheets(self) -> int:
        return max(1, len(self.boxes))

    @property
    def split(self) -> bool:
        return bool(self.boxes)

    @property
    def text_mm(self) -> float:
        """The height of the smallest text of the drawing on the paper."""
        return mm(self.font_pt * self.scale)


def _spans(total: int, room: int, overlap: int) -> list[tuple[int, int]]:
    """The pixel spans of `total` pixels cut into the fewest pieces of at most `room`, all of
    the same size, each sharing `overlap` pixels with the next one."""
    if total <= room:
        return [(0, total)]
    step_most = max(1, room - overlap)
    n = math.ceil((total - overlap) / step_most)
    size = min(room, math.ceil((total + (n - 1) * overlap) / n))
    step = size - overlap
    return [(k * step, min(total, k * step + size)) for k in range(n - 1)] + [
        (max(0, total - size), total)
    ]


def place_drawing(
    paper: str,
    frame: TitleFrame,
    size: tuple[int, int],
    dpi: Any,
    font_pt: float,
    min_text_mm: float | None = None,
) -> Placement:
    """The drawing of `size` pixels (at `dpi`, smallest font `font_pt`) on `paper` (VIS4-01): a
    sheet turned to portrait when the drawing is taller than wide; the drawing fitted to one
    sheet (enlarged up to `MAX_ENLARGE`) unless that shrinks it below its natural size, or below
    the team limit `min_text_mm` (`plan.json` `pdf_min_text_mm`) when the team gives one; then
    it is split over several sheets at its natural size, each sharing `OVERLAP_MM` with its
    neighbours. No height of its own is built in."""
    nat_w, nat_h = natural_pt(size, dpi)
    portrait = nat_h > nat_w
    layout = SheetLayout(paper, frame, portrait=portrait)
    room = layout.room
    fit = min(room.w / nat_w, room.h / nat_h)
    floor = 1.0
    if min_text_mm is not None and font_pt > 0:
        floor = min(1.0, min_text_mm / mm(font_pt))
    if fit >= floor:
        return Placement(layout, min(fit, MAX_ENLARGE), font_pt)
    # a drawing that is split gets the narrow frame (VIS6-07); with its room the drawing may fit
    # on one sheet after all
    layout = SheetLayout(paper, frame, portrait=portrait, narrow=True)
    room = layout.room
    fit = min(room.w / nat_w, room.h / nat_h)
    if fit >= floor:
        return Placement(layout, min(fit, MAX_ENLARGE), font_pt)
    px_per_pt = size[0] / nat_w if nat_w else GRAPHVIZ_DPI / 72
    area = layout.sheet_room
    overlap = round(pt(OVERLAP_MM) * px_per_pt)
    xs = _spans(size[0], int(area.w * px_per_pt), overlap)
    ys = _spans(size[1], int(area.h * px_per_pt), overlap)
    boxes = tuple((x0, y0, x1, y1) for y0, y1 in ys for x0, x1 in xs)
    return Placement(layout, 1.0, font_pt, boxes, len(xs), len(ys))


def px_dpi(dpi: Any) -> float:
    """The pixels per inch of a PNG: its `dpi`, else `GRAPHVIZ_DPI`."""
    return float(dpi[0]) if dpi and dpi[0] and float(dpi[0]) > 1 else GRAPHVIZ_DPI


def natural_pt(size: tuple[int, int], dpi: Any) -> tuple[float, float]:
    px = px_dpi(dpi)
    return size[0] * 72 / px, size[1] * 72 / px


# `<svg width="596pt" height="32592pt"`: the size of the drawing that Graphviz laid out
_SVG_SIZE = re.compile(
    r"<svg\b[^>]*?\bwidth=\"([0-9]*\.?[0-9]+)pt\"[^>]*?\bheight=\"([0-9]*\.?[0-9]+)pt\"", re.S
)
# the largest PNG side of Graphviz (cairo): a larger picture is drawn shrunk to fit (VAL2-02)
CAIRO_MAX_PX = 32767


def svg_size_pt(svg: str) -> tuple[float, float] | None:
    """The width and height in pt of the SVG that Graphviz wrote (its natural size), or None
    when the text names none."""
    m = _SVG_SIZE.search(svg[:8192])
    if m is None:
        return None
    w, h = float(m.group(1)), float(m.group(2))
    return (w, h) if w > 0 and h > 0 else None


def drawn_dpi(size: tuple[int, int], dpi: Any, natural: tuple[float, float] | None) -> Any:
    """The resolution to read the PNG by, so that `natural_pt` gives the true natural size:
    `dpi` as it is, unless Graphviz drew the PNG smaller than that (it makes no PNG side over
    `CAIRO_MAX_PX` pixels and shrinks the whole picture, VAL2-02), which the SVG of the same
    layout (`natural`, in pt; `svg_size_pt`) shows. Then the pixels per inch of the PNG."""
    if natural is None:
        return dpi
    side = 0 if size[0] >= size[1] else 1  # the longer side: the finer ratio
    if not natural[side]:
        return dpi
    got = size[side] * 72 / natural[side]
    # a pixel of rounding is no shrink: only a PNG clearly smaller than its resolution says
    if got >= px_dpi(dpi) * 0.99:
        return dpi
    return (got, got)


def graphviz_shrink(dpi: Any, drawn: Any) -> float:
    """How much smaller Graphviz drew the PNG than its resolution `dpi` (`drawn`: `drawn_dpi`):
    1.0 when it did not shrink it, 0.59 for a picture drawn at 59 % of its pixels."""
    return min(1.0, px_dpi(drawn) / px_dpi(dpi))


def png_size(png: bytes) -> tuple[tuple[int, int], Any]:
    """The size in pixels and the resolution (the PNG `dpi`, or None) of a picture."""
    with Image.open(io.BytesIO(png)) as img:
        return img.size, img.info.get("dpi")


def text_by_paper(
    size: tuple[int, int],
    dpi: Any,
    font_pt: float,
    frame: TitleFrame,
    min_text_mm: float | None = None,
) -> dict[str, float]:
    """The height in mm of the smallest text of the picture (`size` in pixels at `dpi`, smallest
    font `font_pt`) on each paper of `SHEETS`, with the title `frame` of the harness, placed as
    `place_drawing` places it (split at its natural size rather than shrunk below it, or below
    the team limit `min_text_mm`)."""
    return {p: place_drawing(p, frame, size, dpi, font_pt, min_text_mm).text_mm for p in SHEETS}


def sheets_by_paper(
    size: tuple[int, int],
    dpi: Any,
    font_pt: float,
    frame: TitleFrame,
    min_text_mm: float | None = None,
) -> dict[str, int]:
    """The number of sheets that the drawing takes on each paper of `SHEETS` (`place_drawing`)."""
    return {p: place_drawing(p, frame, size, dpi, font_pt, min_text_mm).sheets for p in SHEETS}


def below_text(text_mm: float, limit_mm: float) -> str:
    """A height below the limit as text that reads below it (HF6-04): one decimal when that
    is below the limit, else two decimals rounded down (1.96 against 2: `1.96`, never `2.0`)."""
    shown = f"{text_mm:.1f}"
    if float(shown) < limit_mm:
        return shown
    return f"{math.floor(text_mm * 100) / 100:.2f}"


def small_text_warning(
    name: str, paper: str, text_mm: float, limit_mm: float, by_paper: dict[str, float]
) -> str | None:
    """The warning when the smallest text `text_mm` of the drawing on `paper` is below the team
    limit `limit_mm` (`plan.json` `pdf_min_text_mm`), else None. It names the larger papers that
    reach the limit (from `by_paper`) and the grouping of wires that makes the drawing smaller."""
    if text_mm >= limit_mm:
        return None
    shown = below_text(text_mm, limit_mm)
    larger = [p for p in SHEETS if SHEETS[p][0] > SHEETS[paper][0]]
    enough = [p for p in larger if by_paper.get(p, 0.0) >= limit_mm]
    if enough:
        least = enough[-1]  # the smallest paper that reaches the limit
        papers = f"Print on {least} ({by_paper[least]:.1f} mm) or larger, or group"
    else:
        best = larger[0] if larger else paper
        papers = f"Even {best} gives {by_paper.get(best, text_mm):.1f} mm: group"
    return (
        f"{name}: the smallest text of the drawing is {shown} mm on {paper}, below the "
        f"team limit of {limit_mm:g} mm (plan.json pdf_min_text_mm). {papers} the wires that "
        "run between the same two connectors into one cable or bundle (one WireViz cable with "
        "several wires): WireViz then draws one block for them, and the drawing gets smaller."
    )


# ---- the drawing of WireViz ---------------------------------------------------------------------
def drawing_revision(metadata: Any) -> str | None:
    """The line that the drawing shows: the last entry of the WireViz `metadata.revisions` (in
    the order of the file, as the change register of the plan), with its date and the part
    number (`metadata.pn`) when they are given. None when the metadata has no revision."""
    if not isinstance(metadata, dict):
        return None
    revisions = metadata.get("revisions")
    if not isinstance(revisions, dict) or not revisions:
        return None
    key, entry = list(revisions.items())[-1]
    line = f"Revision {key}"
    date = entry.get("date") if isinstance(entry, dict) else None
    if _given(date):
        line += f" ({date})"
    pn = metadata.get("pn")
    if _given(pn):
        line += f", P/N {pn}"
    return " ".join(line.split())  # one line


# a graph label in a Graphviz text of `tweak.append`: `graph [label=<...>]` or `label = "..."`
_OWN_LABEL = re.compile(r"\bgraph\s*\[[^\]]*\blabel\s*=|(?:^|[;{])\s*label\s*=", re.M)


def own_graph_label(data: Any) -> bool:
    """True when the WireViz data gives the drawing a graph label of its own (`tweak.append`
    or `tweak.override.graph.label`): the revision line is then not added, so that no
    attribute of that label changes (VAL2-05)."""
    tweak = data.get("tweak") if isinstance(data, dict) else None
    if not isinstance(tweak, dict):
        return False
    override = tweak.get("override")
    graph = override.get("graph") if isinstance(override, dict) else None
    if isinstance(graph, dict) and "label" in graph:
        return True
    own = tweak.get("append")
    texts = [own] if isinstance(own, str) else own if isinstance(own, list) else []
    return any(isinstance(t, str) and _OWN_LABEL.search(t) for t in texts)


def with_revision_label(data: dict[str, Any], line: str) -> dict[str, Any]:
    """A copy of the WireViz data whose drawing shows `line` at its bottom right: a Graphviz
    graph label, through the `tweak.append` of WireViz. A harness with a graph label of its own
    (`own_graph_label`) is returned unchanged: its label and where it stands stay as WireViz
    draws them (VAL2-05). Data with a `tweak` that WireViz would refuse is returned unchanged
    (WireViz reports it)."""
    if own_graph_label(data):
        return data
    tweak = data.get("tweak")
    if tweak is None:
        tweak = {}
    if not isinstance(tweak, dict):
        return data
    own = tweak.get("append")
    if own is None:
        own = []
    elif isinstance(own, str):
        own = [own]
    elif not isinstance(own, list):
        return data
    label = f"\tgraph [label=<{html.escape(line)}> labelloc=b labeljust=r]\n"
    return {**data, "tweak": {**tweak, "append": [label, *own]}}


# the size of the drawings already made in this process (`drawing_size`): Check and the plan ask
# again for the same harness, and Graphviz takes long on a large one
_DRAWINGS: dict[str, tuple[tuple[int, int], Any, float]] = {}
_DRAWINGS_KEPT = 32
# the drawings whose Graphviz `dot` was stopped at its time limit within one export
# (`one_wait_per_drawing`, CHKH-02): key -> the stop
_STOPPED: ContextVar[dict[str, DotStopped] | None] = ContextVar(
    "hds_drawings_stopped", default=None
)


@contextmanager
def one_wait_per_drawing() -> Iterator[None]:
    """Within it (one export, in its thread), a drawing whose Graphviz `dot` was stopped at its
    time limit (`hds.dot_limit`, R200) is not drawn again: `drawing_size` raises the same stop at
    once, and the rule `pdf-text-size` says it is not checked. So a `dot` that never answers is
    waited for once per try of the export, not once more for each rule run (CHKH-02). Outside
    it, each call draws again: the next Check or export is a new try. Nested: the outer one."""
    if _STOPPED.get() is not None:
        yield
        return
    token = _STOPPED.set({})
    try:
        yield
    finally:
        _STOPPED.reset(token)


def drawing_stopped(view: HarnessView, stopped: DotStopped) -> None:
    """Remember within `one_wait_per_drawing` that `dot` was stopped on the drawing of `view`
    (the export drew it and the drawing was stopped there; nothing outside it)."""
    memo = _STOPPED.get()
    if memo is not None:
        memo[_drawing_input(view)[2]] = stopped


def _drawing_input(view: HarnessView) -> tuple[Any, Path, str]:
    """The WireViz input of the drawing of `view` (with the revision on it), its folder and the
    key of the two."""
    data = view.yaml_data
    line = drawing_revision(data.get("metadata")) if isinstance(data, dict) else None
    inp = with_revision_label(data, line) if line is not None else data
    folder = view.path.parent if view.path is not None else Path.cwd()
    text = json.dumps([inp, str(folder)], sort_keys=True, default=str)
    return inp, folder, hashlib.sha256(text.encode("utf-8")).hexdigest()


def drawing_kept(view: HarnessView) -> bool:
    """Whether `drawing_size` of `view` answers at once: its drawing is kept in this process, or
    its stop is remembered within `one_wait_per_drawing`."""
    key = _drawing_input(view)[2]
    memo = _STOPPED.get()
    return key in _DRAWINGS or (memo is not None and key in memo)


def drawing_size(view: HarnessView) -> tuple[tuple[int, int], Any, float]:
    """The drawing of `view` as `export --pdf` makes it (`wireviz.parse()` with the revision on
    the drawing, Graphviz `dot`, `hds.adapter.drawing_png`): its size in pixels, its resolution
    (the PNG `dpi`, or None) and its smallest font in pt (`smallest_font_pt`). Kept for the same
    input in this process. Raises HarnessError when WireViz cannot draw it (`RenderStopped` when
    `dot` was stopped at its time limit, at once when it was within `one_wait_per_drawing`)."""
    from hds.adapter import RenderStopped, drawing_png

    inp, folder, key = _drawing_input(view)
    found = _DRAWINGS.get(key)
    if found is not None:
        return found
    memo = _STOPPED.get()
    if memo is not None and key in memo:
        raise RenderStopped("the harness", memo[key])
    try:
        png, source = drawing_png(inp, folder)
    except RenderStopped as stopped:
        if memo is not None:
            memo[key] = stopped.stopped
        raise
    size, dpi = png_size(png)
    found = (size, dpi, smallest_font_pt(source))
    if len(_DRAWINGS) >= _DRAWINGS_KEPT:
        _DRAWINGS.pop(next(iter(_DRAWINGS)))
    _DRAWINGS[key] = found
    return found


__all__ = [
    "CAIRO_MAX_PX",
    "DEFAULT_SHEET",
    "GRAPHVIZ_FONT_PT",
    "SHEETS",
    "Box",
    "Placement",
    "SheetLayout",
    "TitleFrame",
    "company_logo",
    "drawing_revision",
    "drawing_kept",
    "drawing_size",
    "drawn_dpi",
    "drawing_stopped",
    "graphviz_shrink",
    "last_revision",
    "mm",
    "natural_pt",
    "one_wait_per_drawing",
    "own_graph_label",
    "place_drawing",
    "png_size",
    "pt",
    "px_dpi",
    "small_text_warning",
    "smallest_font_pt",
    "sheets_by_paper",
    "svg_size_pt",
    "text_by_paper",
    "title_frame",
    "with_revision_label",
]
