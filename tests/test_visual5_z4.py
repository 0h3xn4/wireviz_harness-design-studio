# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Visual audit 5, batch Z4: the PDF of the connection overview (decisions D2 and D5).

- VIS5-09: the title line said "Revision A" only, although the change register of the sidecar
  had SV002: it says "Revision A, SV002" (the latest Sub-Version); an empty register leaves it as
  it was.
- VIS5-15: the class mark letters beside the pins were about 1.5 mm high on A4: on the chosen
  paper they are at least 2 mm high (as far as the room of a pin allows); and the legend named
  "no role stated (dashed)" with no dashed line, because the hollow pins with no role counted:
  only a line or a wired pin with no role counts.

EXAMPLE data only (flatsat)."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from hds.adapter import load_harness
from hds.block_outputs import PAPER, PDF_DPI, Rect, Text, raster
from hds.block_outputs.base import _font
from hds.overview import CLASS_MARKS, POWER, UNKNOWN, overview
from hds.overview_pdf import (
    CLASS_COLOURS,
    MARK_MIN_MM,
    overview_drawing,
    overview_frame,
    page_drawing,
)

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"
DAY = date(2026, 12, 19)
INK_MAX = 90  # a pixel of the letter: dark in all three channels (the frame of P is red)


def _view(name: str):  # type: ignore[no-untyped-def]
    return load_harness(FLATSAT / name, None, FLATSAT / "config")


# ---- VIS5-09 (D2), in the title frame since VIS10-21 ------------------------------------------
def test_the_title_frame_names_the_latest_sub_version() -> None:
    cells = dict(overview_frame(_view("W201.yml"), DAY, None).cells)
    assert cells["Revision"] == "A, 2026-12-15" and cells["Sub-Version"].startswith("SV002")


def test_an_empty_change_register_leaves_the_title_frame_as_it_was() -> None:
    view = _view("W202.yml")
    assert view.meta.latest_change is None
    cells = dict(overview_frame(view, DAY, None).cells)
    assert "Sub-Version" not in cells and cells["Revision"].startswith("A")


# ---- VIS5-15 (D5): the legend -------------------------------------------------------------------
def test_hollow_pins_with_no_role_add_no_legend_entry() -> None:
    ov = overview(_view("W201.yml"))
    assert all(g.klass != UNKNOWN for g in ov.groups)  # every line of W201 has a role
    assert UNKNOWN in {k for pins in ov.pin_classes.values() for k in pins.values()}
    assert UNKNOWN not in ov.classes()
    words = {s.text for s in overview_drawing(ov).shapes if isinstance(s, Text)}
    assert "no role stated (dashed)" not in words and "power" in words


def test_a_wired_pin_with_no_role_still_counts() -> None:
    for name in sorted(p.name for p in FLATSAT.glob("W*.yml")):
        ov = overview(_view(name))
        wired_unknown = any(
            k == UNKNOWN and (nid, pin) in ov.wired
            for nid, pins in ov.pin_classes.items()
            for pin, k in pins.items()
        )
        lines_unknown = any(g.klass == UNKNOWN for g in ov.groups)
        assert (UNKNOWN in ov.classes()) == (wired_unknown or lines_unknown), name


# ---- VIS5-15 (D5): the size of the class marks --------------------------------------------------
def _letter_rows(image, frame: Rect, scale: float) -> int:  # type: ignore[no-untyped-def]
    """The pixel rows inside the frame of a mark that hold ink of its letter."""
    inset = 2
    left, top = int(frame.x * scale) + inset, int(frame.y * scale) + inset
    right = int((frame.x + frame.width) * scale) - inset
    bottom = int((frame.y + frame.height) * scale) - inset
    rows = 0
    for y in range(top, bottom):
        if any(max(image.getpixel((x, y))) < INK_MAX for x in range(left, right)):
            rows += 1
    return rows


def _marks(d) -> list[tuple[Rect, Text]]:  # type: ignore[no-untyped-def]
    shapes = list(d.shapes)
    return [
        (shapes[k - 1], s)
        for k, s in enumerate(shapes)
        if isinstance(s, Text) and s.bold and s.text in CLASS_MARKS.values()
        and isinstance(shapes[k - 1], Rect) and shapes[k - 1].fill == PAPER
    ]  # fmt: skip


def test_the_class_marks_are_at_least_2_mm_high_on_a4() -> None:
    """W101 on A4 printed the mark letters at 1.6 mm (cap height): now at least 2 mm."""
    ov = overview(_view("W101.yml"))
    d, scale = page_drawing(ov, "A4", overview_frame(_view("W101.yml"), DAY, None))
    marks = _marks(d)
    assert marks
    left, top, right, bottom = _font(100.0).getbbox("P", anchor="ls")
    cap = (bottom - top) / 100.0  # the cap height of the font, in parts of its size
    for _frame, text in marks:
        assert text.size * scale * cap / PDF_DPI * 25.4 >= MARK_MIN_MM - 0.01
    # and on the raster of the page: the rows of ink of a P (red frame, ink letter)
    image = raster(d, scale)
    power = [(f, t) for f, t in marks if t.text == CLASS_MARKS[POWER]]
    assert power and power[0][0].stroke == CLASS_COLOURS[POWER]
    need = MARK_MIN_MM / 25.4 * PDF_DPI
    for frame, _text in power:
        assert _letter_rows(image, frame, scale) >= need - 1.5


def test_a_mark_stays_as_it_was_where_it_is_large_enough() -> None:
    ov = overview(_view("W101.yml"))
    small = {t.size for _f, t in _marks(overview_drawing(ov))}
    a0, _ = page_drawing(ov, "A0")
    # A0: large enough as it was, but one step smaller where a mark of that size touched the
    # rim of the next pin (R130): one size for the face, at most half a unit smaller
    [size] = {t.size for _f, t in _marks(a0)}
    assert max(small) - 0.5 <= size <= max(small)
    a4, _ = page_drawing(ov, "A4")
    assert min(t.size for _f, t in _marks(a4)) > max(small)
