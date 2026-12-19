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
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from PIL import Image, UnidentifiedImageError

from hds.git_show import git_revision
from hds.vocabulary import field_text

if TYPE_CHECKING:
    from hds.adapter import HarnessView

SHEETS: dict[str, tuple[float, float]] = {
    "A0": (1189.0, 841.0),
    "A1": (841.0, 594.0),
    "A2": (594.0, 420.0),
    "A3": (420.0, 297.0),
    "A4": (297.0, 210.0),
}  # mm, landscape
DEFAULT_SHEET = "A3"
TO_FILL = "to fill in"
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
LOGO_MM = 50.0  # the width of the cell of the logo and the company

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


def _logo(folder: Path, company: Any) -> tuple[Image.Image | None, list[str]]:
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
    logo, warnings = _logo(folder, metadata.get("company"))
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
    (the picture of the harness goes into `room`)."""

    def __init__(self, paper: str, frame: TitleFrame) -> None:
        if paper not in SHEETS:
            raise ValueError(f"{paper}: the paper is one of {', '.join(SHEETS)}.")
        w_mm, h_mm = SHEETS[paper]
        self.paper, self.frame = paper, frame
        self.width, self.height = pt(w_mm), pt(h_mm)
        m = pt(MARGIN_MM)
        self.inner = Box(m, m, self.width - 2 * m, self.height - 2 * m)
        has_logo = frame.logo is not None or bool(frame.company)
        self.logo_w = pt(LOGO_MM) if has_logo else 0.0
        cells_w = self.inner.w - self.logo_w
        self.cols = max(2, int(mm(cells_w) // CELL_MIN_MM))
        self.col_w = cells_w / self.cols
        n = len(frame.cells) + 2  # and the page, and the print line
        self.rows = math.ceil(n / self.cols)
        self.strip_h = pt(TITLE_MM) + self.rows * pt(CELL_MM)
        pad = pt(PAD_MM) * 2
        top = self.inner.y + self.strip_h
        self.room = Box(
            self.inner.x + pad,
            top + pad,
            self.inner.w - 2 * pad,
            self.inner.h - self.strip_h - 2 * pad,
        )


def picture_mm(
    layout: SheetLayout, nat_w: float, nat_h: float, font_pt: float
) -> tuple[float, float, float]:
    """The picture of `nat_w` x `nat_h` pt fitted to the room of `layout`: its width and height
    in pt and the height of its smallest text in mm (`font_pt` at the scale)."""
    room = layout.room
    scale = min(room.w / nat_w, room.h / nat_h, MAX_ENLARGE)
    return nat_w * scale, nat_h * scale, mm(font_pt * scale)


def natural_pt(size: tuple[int, int], dpi: Any) -> tuple[float, float]:
    px_dpi = float(dpi[0]) if dpi and dpi[0] and float(dpi[0]) > 1 else GRAPHVIZ_DPI
    return size[0] * 72 / px_dpi, size[1] * 72 / px_dpi


def png_size(png: bytes) -> tuple[tuple[int, int], Any]:
    """The size in pixels and the resolution (the PNG `dpi`, or None) of a picture."""
    with Image.open(io.BytesIO(png)) as img:
        return img.size, img.info.get("dpi")


def text_by_paper(
    size: tuple[int, int], dpi: Any, font_pt: float, frame: TitleFrame
) -> dict[str, float]:
    """The height in mm of the smallest text of the picture (`size` in pixels at `dpi`, smallest
    font `font_pt`) on page 1 of each paper of `SHEETS`, with the title `frame` of the harness."""
    nat_w, nat_h = natural_pt(size, dpi)
    return {p: picture_mm(SheetLayout(p, frame), nat_w, nat_h, font_pt)[2] for p in SHEETS}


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


def with_revision_label(data: dict[str, Any], line: str) -> dict[str, Any]:
    """A copy of the WireViz data whose drawing shows `line` at its bottom right: a Graphviz
    graph label, through the `tweak.append` of WireViz. An `append` of the harness comes after
    it, so a label of its own wins. Data with a `tweak` that WireViz would refuse is returned
    unchanged (WireViz reports it)."""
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


def drawing_size(view: HarnessView) -> tuple[tuple[int, int], Any, float]:
    """The drawing of `view` as `export --pdf` makes it (`wireviz.parse()` with the revision on
    the drawing, Graphviz `dot`, `hds.adapter.drawing_png`): its size in pixels, its resolution
    (the PNG `dpi`, or None) and its smallest font in pt (`smallest_font_pt`). Kept for the same
    input in this process. Raises HarnessError when WireViz cannot draw it."""
    from hds.adapter import drawing_png

    data = view.yaml_data
    line = drawing_revision(data.get("metadata")) if isinstance(data, dict) else None
    inp = with_revision_label(data, line) if line is not None else data
    folder = view.path.parent if view.path is not None else Path.cwd()
    text = json.dumps([inp, str(folder)], sort_keys=True, default=str)
    key = hashlib.sha256(text.encode("utf-8")).hexdigest()
    found = _DRAWINGS.get(key)
    if found is not None:
        return found
    png, source = drawing_png(inp, folder)
    size, dpi = png_size(png)
    found = (size, dpi, smallest_font_pt(source))
    if len(_DRAWINGS) >= _DRAWINGS_KEPT:
        _DRAWINGS.pop(next(iter(_DRAWINGS)))
    _DRAWINGS[key] = found
    return found


__all__ = [
    "DEFAULT_SHEET",
    "GRAPHVIZ_FONT_PT",
    "SHEETS",
    "Box",
    "SheetLayout",
    "TitleFrame",
    "drawing_revision",
    "drawing_size",
    "last_revision",
    "mm",
    "natural_pt",
    "picture_mm",
    "png_size",
    "pt",
    "small_text_warning",
    "smallest_font_pt",
    "text_by_paper",
    "title_frame",
    "with_revision_label",
]
