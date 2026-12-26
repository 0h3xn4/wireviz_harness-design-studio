# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The shapes of the block diagram drawn as SVG (`svg`) and as PNG (`png`, `raster`)."""

from __future__ import annotations

import html
import io
import math
from collections.abc import Mapping, Sequence

from PIL import Image, ImageDraw

from hds.block_outputs.base import (
    PAPER,
    ChangeMarks,
    Drawing,
    Faint,
    Icon,
    Line,
    LinkStatus,
    Rect,
    _font,
    text_width,
)
from hds.block_outputs.picture import drawing
from hds.block_outputs.placement import subsystem_view
from hds.blocks import Diagram

DRAWING_SUFFIXES = (".svg", ".png", ".pdf")


PNG_SCALE = 2  # PNG pixels per canvas unit


# ---- SVG ----------------------------------------------------------------------------------------
def _n(v: float) -> str:
    return f"{v:.1f}".rstrip("0").rstrip(".")


def _esc(text: str) -> str:
    return html.escape(text, quote=True)


def svg(
    diagram: Diagram,
    status: Mapping[str, LinkStatus] | None = None,
    subsystem: str | None = None,
    marks: ChangeMarks | None = None,
    faint: Faint | None = None,
) -> str:
    """The drawing as an SVG document (`status`, `subsystem`, `marks`, `faint`: see
    `drawing`)."""
    d = drawing(diagram, status, subsystem, marks, faint)
    if subsystem is not None:
        diagram = subsystem_view(diagram, subsystem).diagram
    out = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{_n(d.width)}" height="{_n(d.height)}" '
        f'viewBox="0 0 {_n(d.width)} {_n(d.height)}" '
        "font-family=\"Inter, 'DejaVu Sans', Arial, sans-serif\">",
        f"<title>{_esc(diagram.title or 'Block diagram')}</title>",
        f'<rect width="100%" height="100%" fill="{PAPER}"/>',
    ]
    for s in d.shapes:
        if isinstance(s, Rect):
            out.append(
                f'<rect x="{_n(s.x)}" y="{_n(s.y)}" width="{_n(s.width)}" height="{_n(s.height)}" '
                f'rx="{_n(s.radius)}" fill="{s.fill}" stroke="{s.stroke}" '
                f'stroke-width="{_n(s.stroke_width)}"/>'
            )
        elif isinstance(s, Icon):
            path = " ".join("M" + " L".join(f"{_n(x)},{_n(y)}" for x, y in st) for st in s.strokes)
            fill = s.colour if s.filled else "none"
            out.append(
                f'<path d="{path}" fill="{fill}" stroke="{s.colour}" stroke-width="{_n(s.width)}" '
                'stroke-linecap="round" stroke-linejoin="round"/>'
            )
        elif isinstance(s, Line):
            pts = " ".join(f"{_n(x)},{_n(y)}" for x, y in s.points)
            dash = f' stroke-dasharray="{" ".join(_n(v) for v in s.dashes)}"' if s.dashes else ""
            out.append(
                f'<polyline points="{pts}" fill="none" stroke="{s.colour}" '
                f'stroke-width="{_n(s.width)}"{dash}/>'
            )
        else:
            if s.back is not None:
                w = text_width(s.text, s.size) + 6.0
                x0 = s.x - w / 2 if s.anchor == "middle" else s.x - 3.0
                out.append(
                    f'<rect x="{_n(x0)}" y="{_n(s.y - s.size * 0.75)}" width="{_n(w)}" '
                    f'height="{_n(s.size * 1.5)}" fill="{s.back}" fill-opacity="0.9"/>'
                )
            weight = ' font-weight="bold"' if s.bold else ""
            out.append(
                f'<text x="{_n(s.x)}" y="{_n(s.y)}" font-size="{_n(s.size)}" fill="{s.colour}" '
                f'text-anchor="{s.anchor}" dominant-baseline="central"{weight}>'
                f"{_esc(s.text)}</text>"
            )
    out.append("</svg>")
    return "\n".join(out) + "\n"


# ---- PNG ----------------------------------------------------------------------------------------
def _dashed(
    points: Sequence[tuple[float, float]], dashes: Sequence[float]
) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """The drawn pieces of a dashed polyline."""
    pieces: list[tuple[tuple[float, float], tuple[float, float]]] = []
    k, left, on = 0, dashes[0], True
    for p, q in zip(points, points[1:], strict=False):
        length = math.dist(p, q)
        pos = 0.0
        while pos < length:
            step = min(left, length - pos)
            if on:
                a, b = pos / length, (pos + step) / length
                pieces.append(
                    (
                        (p[0] + (q[0] - p[0]) * a, p[1] + (q[1] - p[1]) * a),
                        (p[0] + (q[0] - p[0]) * b, p[1] + (q[1] - p[1]) * b),
                    )
                )
            pos += step
            left -= step
            if left <= 1e-9:
                k = (k + 1) % len(dashes)
                left, on = dashes[k], not on
    return pieces


def _png_icon(draw: ImageDraw.ImageDraw, s: Icon, scale: float) -> None:
    """A picture in the PNG: solid shapes, or lines with round ends and joins."""
    w = max(1, round(s.width * scale))
    for st in s.strokes:
        pts = [(x * scale, y * scale) for x, y in st]
        if s.filled:
            draw.polygon(pts, fill=s.colour)
            continue
        draw.line(pts, fill=s.colour, width=w, joint="curve")
        r = w / 2
        for x, y in (pts[0], pts[-1]):
            draw.ellipse((x - r, y - r, x + r, y + r), fill=s.colour)


def png(
    diagram: Diagram,
    scale: int = PNG_SCALE,
    status: Mapping[str, LinkStatus] | None = None,
    subsystem: str | None = None,
    marks: ChangeMarks | None = None,
    faint: Faint | None = None,
) -> bytes:
    """The drawing as PNG bytes, `scale` pixels per canvas unit (`status`, `subsystem`,
    `marks`, `faint`: see `drawing`)."""
    buf = io.BytesIO()
    raster(drawing(diagram, status, subsystem, marks, faint), scale).save(buf, format="PNG")
    return buf.getvalue()


def raster(d: Drawing, scale: float) -> Image.Image:
    """The shapes of a drawing painted on an RGB image, `scale` pixels per canvas unit (the PNG,
    and the page of the PDF at its own scale)."""
    image = Image.new("RGB", (int(d.width * scale), int(d.height * scale)), PAPER)
    draw = ImageDraw.Draw(image)

    def xy(p: tuple[float, float]) -> tuple[float, float]:
        return p[0] * scale, p[1] * scale

    for s in d.shapes:
        if isinstance(s, Rect):
            draw.rounded_rectangle(
                (s.x * scale, s.y * scale, (s.x + s.width) * scale, (s.y + s.height) * scale),
                radius=s.radius * scale,
                fill=s.fill,
                outline=s.stroke,
                width=max(1, round(s.stroke_width * scale)),
            )
        elif isinstance(s, Icon):
            _png_icon(draw, s, scale)
        elif isinstance(s, Line):
            w = max(1, round(s.width * scale))
            if s.dashes:
                for a, b in _dashed(s.points, s.dashes):
                    draw.line((xy(a), xy(b)), fill=s.colour, width=w)
            else:
                draw.line([xy(p) for p in s.points], fill=s.colour, width=w, joint="curve")
        else:
            font = _font(s.size * scale)
            anchor = "mm" if s.anchor == "middle" else "lm"
            if s.back is not None:
                left, top, right, bottom = draw.textbbox(xy((s.x, s.y)), s.text, font, anchor)
                pad = 3 * scale
                draw.rectangle((left - pad, top - pad, right + pad, bottom + pad), fill=s.back)
            # the picture font is the regular face only: bold is a thin outline (1 pixel in the PNG)
            stroke = max(1, round(scale / 2)) if s.bold else 0
            draw.text(
                xy((s.x, s.y)),
                s.text,
                fill=s.colour,
                font=font,
                anchor=anchor,
                stroke_width=stroke,
                stroke_fill=s.colour,
            )
    return image
