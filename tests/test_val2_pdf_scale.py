# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""VAL2-02: a drawing whose PNG Graphviz shrank prints at its true scale.

Graphviz makes no PNG side over 32767 pixels: a larger drawing is drawn smaller as a whole
("graph is too large for cairo-renderer bitmaps. Scaling by 0.59 to fit"). HDS read every PNG
at 96 dpi and so placed such a drawing at 59.5 % while the PDF said 100 %, with its text below the
team limit and no warning (validation part 2, checked with MuPDF). Now the natural size is the
one of the SVG of the same layout: the PDF prints the drawing at its true size (the scale, the
text height and the team limit are the true ones) and warns that the picture is coarse."""

from __future__ import annotations

import io
import shutil
from pathlib import Path

import pytest
from PIL import Image

from hds import export as ex
from hds.harness_pdf import TitleFrame, coarse_warning, write_sheet
from hds.print_sheet import drawn_dpi, graphviz_shrink, mm, svg_size_pt

needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")

FRAME = TitleFrame("EXAMPLE title", (("Harness", "W1"),), name="W1")


def _png(w: int, h: int) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (w, h), "white").save(buf, "PNG")
    return buf.getvalue()


def test_the_size_of_the_svg_of_graphviz_is_read() -> None:
    head = '<?xml version="1.0"?>\n<svg width="596pt" height="32592pt"\n viewBox="0 0 596 32592">'
    assert svg_size_pt(head) == (596.0, 32592.0)
    assert svg_size_pt("<svg viewBox='0 0 1 1'>") is None


def test_a_png_at_its_resolution_keeps_it() -> None:
    # 96 dpi: 750 pt are 1000 px; a pixel of rounding is no shrink
    assert drawn_dpi((1001, 200), None, (750.0, 150.0)) is None
    assert drawn_dpi((1000, 200), None, None) is None


def test_a_png_that_graphviz_drew_smaller_is_read_at_its_true_resolution() -> None:
    dpi = drawn_dpi((599, 32767), None, (596.0, 32592.0))
    assert dpi is not None and dpi[0] == pytest.approx(72.39, abs=0.01)
    assert graphviz_shrink(None, dpi) == pytest.approx(0.754, abs=0.001)


def test_the_pdf_prints_a_shrunk_png_at_its_true_size_and_says_so(tmp_path: Path) -> None:
    # a PNG that Graphviz drew at 60 % of its pixels: 14 pt text is 4.94 mm at its true size
    png = _png(480, 4800)  # 800 x 8000 px at 96 dpi = 600 x 6000 pt natural
    natural = (600.0, 6000.0)
    shrunk = write_sheet(tmp_path / "W1.pdf", png, [], FRAME, "A3", 14.0, natural=natural)
    plain = write_sheet(tmp_path / "W0.pdf", png, [], FRAME, "A3", 14.0)
    assert shrunk.scale == 1.0 and shrunk.drawing_mm == pytest.approx(mm(14.0))
    assert shrunk.shrink == pytest.approx(0.6)
    assert shrunk.drawing_sheets > plain.drawing_sheets  # the true size takes more paper
    note = coarse_warning(shrunk)
    assert note is not None and "60 %" in note and "true size" in note
    assert coarse_warning(plain) is None


def test_the_team_limit_is_kept_by_the_true_text_height(tmp_path: Path) -> None:
    png = _png(480, 4800)
    done = write_sheet(
        tmp_path / "W1.pdf", png, [], FRAME, "A3", 14.0, min_text_mm=3.0, natural=(600.0, 6000.0)
    )
    assert done.drawing_mm is not None and done.drawing_mm >= 3.0


BIG = 1000  # pins: Graphviz lays the drawing out over 32767 px high at 96 dpi


@needs_dot
def test_export_of_a_drawing_over_32767_pixels_prints_at_its_true_size(tmp_path: Path) -> None:
    yml = tmp_path / "BIG.yml"
    yml.write_text(
        f"connectors:\n  X1: {{pincount: {BIG}}}\n  X2: {{pincount: {BIG}}}\n"
        f"cables:\n  W1: {{wirecount: {BIG}}}\n"
        f"connections:\n  - [X1: [1-{BIG}], W1: [1-{BIG}], X2: [1-{BIG}]]\n",
        encoding="utf-8",
    )
    warnings: list[str] = []
    pdf = ex.PdfRequest(FRAME, "A3", min_text_mm=3.0)
    ex.render_files(yml, tmp_path / "out", ("svg", "png"), warnings, pdf)
    done = pdf.done
    assert done is not None
    with Image.open(tmp_path / "out" / "BIG.png") as img:
        assert max(img.size) <= 32767
    assert done.shrink < 1.0 and done.scale == 1.0
    assert done.drawing_mm == pytest.approx(mm(14.0))  # not 0.6 x 4.94 mm
    assert any("Graphviz drew the picture" in w for w in warnings)
