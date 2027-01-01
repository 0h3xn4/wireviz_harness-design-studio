# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Visual audit 9, VIS9-05: the disclaimer line of every PDF sits where a printer prints it.
Under the frame of the harness sheet, and in the bottom margin of the block diagram and the
connection overview, it was 3.3 to 5.5 mm from the edge of the paper; many laser printers leave
about 4.2 mm unprinted, many inkjets more. It is now inside the frame (the harness sheet) or
inside the margin (the drawings), at least `LEAST_MM` from the edge, and never on the drawing.
EXAMPLE data only."""

from __future__ import annotations

import io
import re
import zlib
from pathlib import Path

import pytest
from PIL import Image

from hds import OUTPUT_NOTICE
from hds.block_outputs import PDF_DPI, TEXT_LAYER, pdf_page, pdf_string
from hds.blocks import FILE_NAME, load_blocks
from hds.harness_pdf import sheet_pdf
from hds.print_sheet import MARGIN_MM, TitleFrame, pt

EXAMPLES = Path(__file__).resolve().parents[1] / "src" / "hds" / "examples"

LEAST_MM = 8.0  # from the edge of the paper: well inside what a printer leaves unprinted
NOTICE_PT = 7.0


def grey_png(size: tuple[int, int]) -> bytes:
    """A neutral grey placeholder picture."""
    buf = io.BytesIO()
    Image.new("RGB", size, (128, 128, 128)).save(buf, format="PNG")
    return buf.getvalue()


class Pdf:
    """The page contents of a PDF written by `pdf_document` (as the reader of
    test_harness_pdf)."""

    def __init__(self, data: bytes) -> None:
        self.objects: dict[int, bytes] = {}
        for m in re.finditer(rb"(\d+) 0 obj\n", data):
            body = data[m.end() :]
            if b"stream\n" in body.split(b"endobj", 1)[0]:
                length = int(re.search(rb"/Length (\d+)", body).group(1))  # type: ignore[union-attr]
                start = body.index(b"stream\n") + len(b"stream\n")
                self.objects[int(m.group(1))] = body[: start + length]
            else:
                self.objects[int(m.group(1))] = body.split(b"\nendobj", 1)[0]
        self.pages = [n for n, b in self.objects.items() if b.startswith(b"<< /Type /Page ")]

    def content(self, page: int) -> bytes:
        found = re.search(rb"/Contents (\d+) 0 R", self.objects[self.pages[page]])
        assert found is not None
        body = self.objects[int(found.group(1))]
        raw = body.split(b"stream\n", 1)[1]
        return zlib.decompress(raw) if b"/FlateDecode" in body.split(b"stream\n")[0] else raw


def _frame(**kw: object) -> TitleFrame:
    base: dict[str, object] = {"title": "EXAMPLE", "cells": (("Harness", "W9"),), "name": "W9"}
    return TitleFrame(**{**base, **kw})  # type: ignore[arg-type]


def _notice_y(pdf: Pdf, page: int) -> float:
    found = re.search(
        rb"([\d.]+) Tf ([\d.]+) ([\d.]+) Td " + re.escape(pdf_string(OUTPUT_NOTICE)) + rb" Tj",
        pdf.content(page),
    )
    assert found is not None
    return float(found.group(3))


def _picture_bottom(pdf: Pdf, page: int) -> float | None:
    found = re.search(rb"q [\d.]+ 0 0 [\d.]+ [\d.]+ ([\d.]+) cm /Im0 Do Q", pdf.content(page))
    return None if found is None else float(found.group(1))


@pytest.mark.parametrize("paper", ["A4", "A3"])
@pytest.mark.parametrize("size", [(400, 200), (4000, 300), (300, 3000)])
def test_the_disclaimer_of_the_harness_sheet_is_inside_the_frame(
    paper: str, size: tuple[int, int]
) -> None:
    """Landscape, split across and portrait: the line is inside the frame, at least
    `LEAST_MM` from the bottom edge, and the drawing starts above it."""
    rows = [["Id", "Description", "Qty"], ["1", "EXAMPLE part", "1"]]
    pdf = Pdf(sheet_pdf(grey_png(size), rows, _frame(), paper)[0])
    for page in range(len(pdf.pages)):
        y = _notice_y(pdf, page)
        assert y >= pt(LEAST_MM)
        assert y > pt(MARGIN_MM)  # above the bottom line of the frame
        bottom = _picture_bottom(pdf, page)
        if bottom is not None:
            assert bottom >= y + NOTICE_PT  # the picture never covers the line


def test_the_disclaimer_of_the_block_diagram_is_inside_the_margin() -> None:
    page, _ = pdf_page(load_blocks(EXAMPLES / FILE_NAME), heading="Project P")
    notice = next(t for t in page.info[TEXT_LAYER] if t.text == OUTPUT_NOTICE)
    from_edge_mm = (page.height - notice.baseline) / PDF_DPI * 25.4
    # the baseline at least LEAST_MM from the edge: the descenders too, with room to spare
    assert from_edge_mm >= LEAST_MM + 1
    # the drawing ends above the line: no dark pixel of the drawing in the band of the line
    top_of_line = notice.baseline - notice.size
    grey = page.convert("L")
    band = grey.crop((0, int(top_of_line) - 4, page.width, int(top_of_line)))
    assert band.getextrema()[0] > 200  # paper only (the drawing never reaches the line)
