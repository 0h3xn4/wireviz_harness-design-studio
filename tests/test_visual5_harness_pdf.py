# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Visual audit 5, batch Z3 (the harness PDF of `export --pdf`):

- VIS5-03 (decision D4): on a drawing split over several sheets, dark dashed overlap lines ran
  across the picture and struck through its text ("P/N: FS-W075" looked crossed out), and the
  tiles of the second row touched the heading. The overlap is marked in the margin outside the
  picture (short ticks and a light tinted band), and the tile keeps at least one line height
  away from the heading.
- VIS5-04 (decision D3): the BOM and the table of spliced pigtail leads each started a page of
  their own (W104 on A3: two nearly empty pages). The tables flow one after the other (BOM, a
  gap, the leads), under or beside the drawing when they fit there, and a new page starts only
  when the next table does not fit.
- VIS5-20: `export --help` called the PDF "a fixed landscape sheet".

The tests draw grey placeholder pictures and EXAMPLE rows; no page count depends on Graphviz."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest
from PIL import Image
from test_harness_pdf import Pdf, _frame, grey_png

from hds.block_outputs import pdf_string
from hds.cli import main
from hds.harness_pdf import LEADS_HEAD, MARK, TINT, VALUE_PT, sheet_pdf, split_note, write_sheet
from hds.print_sheet import GRAPHVIZ_FONT_PT, SheetLayout, place_drawing

BOM = [["Id", "Description", "Qty"]] + [[str(n), f"EXAMPLE part {n}", "1"] for n in range(1, 4)]
LEADS = [
    ("J1", "2", "Brown (BN), 150 mm", "W1:2", "Red (RD)"),
    ("J1", "3", "Red (RD), 150 mm", "W1:3", "Black (BK)"),
    ("J1", "7", "Blue (BU), 150 mm", "W1:1", "White (WH)"),
]
NUM = r"(-?[\d.]+)"


def _page_of(pdf: Pdf, text: str) -> list[int]:
    return [p for p in range(len(pdf.pages)) if text in pdf.texts(p)]


def _full_page_png(paper: str) -> bytes:
    """A picture of the shape of the room of the sheet: shrunk to it (with a small team limit)
    it fills the room, so no table goes under or beside it."""
    room = SheetLayout(paper, _frame()).room
    return grey_png((int(room.w * 4), int(room.h * 4)))


def _rows_per_page(paper: str) -> int:
    """How many BOM rows a page of tables holds on `paper` (read from the PDF itself)."""
    long = [BOM[0]] + [[str(n), f"EXAMPLE part {n}", "1"] for n in range(400)]
    pdf = Pdf(sheet_pdf(grey_png((400, 200)), long, _frame(), paper)[0])
    return sum(t.startswith("EXAMPLE part ") for t in pdf.texts(1))


# ---- VIS5-04: the tables flow on one page -------------------------------------------------------
def test_the_leads_table_follows_the_bom_on_its_page() -> None:
    """W104 on A3: the drawing fills page 1, so the BOM goes on page 2, and the 3 leads follow
    it there instead of taking page 3."""
    data, texts, _ = sheet_pdf(
        _full_page_png("A3"), BOM, _frame(), "A3", leads=LEADS, min_text_mm=0.1
    )
    pdf = Pdf(data)
    assert len(pdf.pages) == len(texts) == 2
    assert _page_of(pdf, "EXAMPLE part 3") == _page_of(pdf, LEADS_HEAD[0]) == [1]
    assert _page_of(pdf, "Brown (BN), 150 mm") == [1]
    assert "2 of 2" in pdf.text(1)


def test_a_short_bom_and_its_leads_go_under_the_drawing() -> None:
    data, texts, _ = sheet_pdf(grey_png((400, 200)), BOM, _frame(), "A3", leads=LEADS)
    pdf = Pdf(data)
    assert len(pdf.pages) == len(texts) == 1
    assert _page_of(pdf, LEADS_HEAD[0]) == _page_of(pdf, "EXAMPLE part 3") == [0]
    # the leads table comes after the BOM: under it
    texts0 = pdf.texts(0)
    assert texts0.index("EXAMPLE part 3") < texts0.index(LEADS_HEAD[0])


def test_the_leads_follow_the_end_of_a_long_bom_on_its_last_page() -> None:
    per = _rows_per_page("A4")
    rows = [BOM[0]] + [[str(n), f"EXAMPLE part {n}", "1"] for n in range(per + 3)]
    pdf = Pdf(sheet_pdf(grey_png((400, 200)), rows, _frame(), "A4", leads=LEADS)[0])
    last = _page_of(pdf, f"EXAMPLE part {per + 2}")
    assert len(last) == 1 and _page_of(pdf, LEADS_HEAD[0]) == last
    assert len(pdf.pages) == last[0] + 1


def test_a_leads_table_that_does_not_fit_the_rest_of_a_page_starts_a_new_one_whole() -> None:
    per = _rows_per_page("A4")
    rows = [BOM[0]] + [[str(n), f"EXAMPLE part {n}", "1"] for n in range(2 * per - 1)]
    pdf = Pdf(sheet_pdf(grey_png((400, 200)), rows, _frame(), "A4", leads=LEADS)[0])
    head = _page_of(pdf, LEADS_HEAD[0])
    assert len(head) == 1  # the short table is not split over two pages
    assert all(_page_of(pdf, lead[2]) == head for lead in LEADS)
    assert head[0] == len(pdf.pages) - 1


def test_the_leads_go_under_the_bom_below_the_last_sheet_of_a_split_drawing() -> None:
    size = (4000, 300)  # wide and low: split across, with room under each part
    placement = place_drawing("A4", _frame(), size, None, GRAPHVIZ_FONT_PT)
    assert placement.split and placement.down == 1
    pdf = Pdf(sheet_pdf(grey_png(size), BOM, _frame(), "A4", leads=LEADS)[0])
    assert len(pdf.pages) == placement.sheets
    assert _page_of(pdf, LEADS_HEAD[0]) == _page_of(pdf, "EXAMPLE part 3") == [placement.sheets - 1]


# ---- VIS5-03: overlap marks in the margin, never across the picture ----------------------------
def _picture_rect(content: bytes) -> tuple[float, float, float, float]:
    m = re.search(rb"q %s 0 0 %s %s %s cm /Im0 Do Q" % ((NUM.encode(),) * 4), content)
    assert m is not None
    w, h, x, y = (float(v) for v in m.groups())
    return x, y, x + w, y + h


def _marks(content: bytes) -> tuple[list[tuple[float, ...]], list[tuple[float, ...]]]:
    """The ticks (x1, y1, x2, y2, width) and the tinted bands (x, y, w, h) of a page."""
    n = NUM.encode()
    ticks = [
        tuple(float(v) for v in m.groups())
        for m in re.finditer(
            rb"%s RG %s w %s %s m %s %s l S" % (re.escape(MARK.encode()), n, n, n, n, n), content
        )
    ]
    ticks = [(t[1], t[2], t[3], t[4], t[0]) for t in ticks]
    bands = [
        tuple(float(v) for v in m.groups())
        for m in re.finditer(
            rb"%s rg %s %s %s %s re f" % (re.escape(TINT.encode()), n, n, n, n), content
        )
    ]
    return ticks, bands


def _pixels(img: Image.Image) -> list[tuple[int, ...]]:
    data = img.tobytes()
    return [tuple(data[i : i + 3]) for i in range(0, len(data), 3)]


def _overlaps(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> bool:
    """Whether the two boxes (x0, y0, x1, y1) share an area (touching edges do not count)."""
    return a[0] < b[2] - 0.01 and b[0] < a[2] - 0.01 and a[1] < b[3] - 0.01 and b[1] < a[3] - 0.01


def test_the_overlap_marks_stay_in_the_margin_outside_the_picture() -> None:
    data, _, _ = sheet_pdf(grey_png((8000, 4000)), [["Id"], ["1"]], _frame(), "A3")
    pdf = Pdf(data)
    placement = place_drawing("A3", _frame(), (8000, 4000), None, GRAPHVIZ_FONT_PT)
    assert placement.split and placement.across > 1 and placement.down > 1
    for k in range(placement.sheets):
        content = pdf.content(k)
        pic = _picture_rect(content)
        ticks, bands = _marks(content)
        assert b"] 0 d" not in content  # no dashed line at all
        r, c = divmod(k, placement.across)
        sides = (c > 0) + (c < placement.across - 1) + (r > 0) + (r < placement.down - 1)
        assert len(ticks) == 2 * sides and len(bands) == 2 * sides
        for x1, y1, x2, y2, w in ticks:
            box = (
                min(x1, x2) - w / 2,
                min(y1, y2) - w / 2,
                max(x1, x2) + w / 2,
                max(y1, y2) + w / 2,
            )
            assert not _overlaps(box, pic), (k, box, pic)
        for x, y, w, h in bands:
            assert not _overlaps((x, y, x + w, y + h), pic), (k, (x, y, w, h), pic)


def test_the_tile_keeps_a_line_height_away_from_the_heading() -> None:
    data, _, _ = sheet_pdf(grey_png((8000, 4000)), [["Id"], ["1"]], _frame(), "A3")
    pdf = Pdf(data)
    for k in range(len(pdf.pages) - 1):
        content = pdf.content(k)
        pic = _picture_rect(content)
        heads = [
            (float(m.group(1)), float(m.group(2)))
            for m in re.finditer(
                rb"/F\d %s Tf [\d.-]+ %s Td (?:%s|%s)"
                % (
                    NUM.encode(),
                    NUM.encode(),
                    pdf_string("Next to it")[:-1],
                    pdf_string("Drawing sheet")[:-1],
                ),
                content,
            )
        ]
        assert len(heads) == 2, k
        size, baseline = min(heads, key=lambda h: h[1])
        # the descenders of the last heading line, then one line height of white
        assert baseline - 0.25 * size - pic[3] >= VALUE_PT * 1.25, k
        ticks, bands = _marks(content)
        assert all(max(t[1], t[3]) < baseline - 0.25 * size for t in ticks), k


@pytest.mark.skipif(shutil.which("pdftoppm") is None, reason="pdftoppm (Poppler) is missing")
def test_no_pixel_of_the_mark_colour_inside_the_picture(tmp_path: Path) -> None:
    """The printed page itself: no blue of the marks on the (grey) picture of any sheet."""
    pdf_path = tmp_path / "split.pdf"
    write_sheet(pdf_path, grey_png((8000, 4000)), [["Id"], ["1"]], _frame(), "A4")
    data = pdf_path.read_bytes()
    pdf = Pdf(data)
    dpi = 50
    subprocess.run(
        ["pdftoppm", "-r", str(dpi), "-png", str(pdf_path), str(tmp_path / "p")], check=True
    )
    mark = tuple(round(float(v) * 255) for v in MARK.split())
    pages = sorted(tmp_path.glob("p-*.png"))
    assert len(pages) == len(pdf.pages) > 1
    checked = 0
    for k, png in enumerate(pages):
        content = pdf.content(k)
        if b"/Im0 Do" not in content:
            continue
        x0, y0, x1, y1 = _picture_rect(content)
        _w, page_h = pdf.media_box(k)
        s = dpi / 72
        with Image.open(png) as img:
            rgb = img.convert("RGB")
            inside = rgb.crop(
                (
                    int(x0 * s) + 1,
                    int((page_h - y1) * s) + 1,
                    int(x1 * s) - 1,
                    int((page_h - y0) * s) - 1,
                )
            )
            blue = [
                p
                for p in _pixels(inside)
                if sum(abs(a - b) for a, b in zip(p, mark, strict=True)) < 90
            ]
            assert not blue, (k, len(blue))
            # and the marks are printed: blue pixels in the margin of the page
            assert any(
                sum(abs(a - b) for a, b in zip(p, mark, strict=True)) < 90 for p in _pixels(rgb)
            ), k
        checked += 1
    assert checked > 1


def test_the_heading_and_the_split_note_name_the_ticks(tmp_path: Path) -> None:
    result = write_sheet(
        tmp_path / "s.pdf", grey_png((8000, 4000)), [["Id"], ["1"]], _frame(), "A3"
    )
    note = split_note(result)
    assert note is not None and "dashed" not in note and "ticks" in note
    pdf = Pdf((tmp_path / "s.pdf").read_bytes())
    heading = next(t for t in pdf.texts(0) if t.startswith("Next to it"))
    assert "dashed" not in heading and "ticks" in heading and "10 mm" in heading
    # whole on every sheet, also on a narrow A4 portrait sheet with neighbours on four sides
    tall = Pdf(sheet_pdf(grey_png((5000, 9000)), [["Id"], ["1"]], _frame(), "A4")[0])
    for pages in (pdf, tall):
        for k in range(len(pages.pages)):
            heads = [t for t in pages.texts(k) if t.startswith(("Next to it", "Drawing sheet"))]
            assert all("…" not in t for t in heads), heads
    assert any(t.startswith("Next to it") and t.count("sheet ") == 4 for t in tall.texts(10))


# ---- VIS5-20: the help of --pdf ----------------------------------------------------------------
def test_the_help_of_pdf_names_portrait_and_split_sheets(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["export", "--help"]) == 0
    text = " ".join(capsys.readouterr().out.split())
    assert "fixed landscape" not in text
    assert "portrait for a tall drawing" in text and "split over" in text
