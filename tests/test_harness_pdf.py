# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The harness drawing as a PDF for the cable maker (roadmap R91, `export --pdf`): page 1 holds
the very PNG that WireViz drew, the pages after it the rows of the WireViz BOM (the rows of
`.bom.tsv`), every page a title frame (title, harness, part number, revision, kind, own fields,
Git revision, page n of m, paper and smallest text, logo and company). Off by default. The PDF
is read back here with a small reader of its own objects and text."""

from __future__ import annotations

import io
import re
import shutil
import zlib
from pathlib import Path

import pytest
from PIL import Image

from hds import export as ex
from hds.adapter import load_harness
from hds.cli import main
from hds.cli.harness_export import SHEET_NAMES
from hds.harness_pdf import (
    GRAPHVIZ_FONT_PT,
    SHEETS,
    TitleFrame,
    fill_in_lengths,
    last_revision,
    percent,
    sheet_pdf,
    smallest_font_pt,
    split_note,
    text_by_paper,
    title_frame,
    write_sheet,
)
from hds.print_sheet import OVERLAP_MM, natural_pt, place_drawing
from hds.project_export import export_item, list_project

needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")

HARNESS = """\
metadata:
  title: EXAMPLE sheet harness
  pn: EX-PN-001
  company: <img src="logo/EXAMPLE_logo.png" height="40"> EXAMPLE Team
  revisions:
    A: {date: '2026-12-01'}
    B: {date: '2026-12-18'}
connectors:
  J1: {type: EXAMPLE plug, pincount: 2, pn: EX-J1, mpn: EX-MPN-J1}
  J2: {type: EXAMPLE socket, pincount: 2, pn: EX-J2}
cables:
  W1: {wirecount: 2, length: 1.5, gauge: 0.25 mm2, colors: [RD, BK]}
connections:
  - - J1: [1, 2]
    - W1: [1, 2]
    - J2: [1, 2]
"""
META = """\
harness:
  label: EXAMPLE W1 label
  kind: FM
  fields: {Serial number: EX-SN-0042}
"""
TYPES = '{"harness_fields": [{"name": "Serial number"}, {"name": "Test house"}]}\n'


# ---- a small reader of the PDF that hds writes --------------------------------------------------
class Pdf:
    """The objects, pages, pictures and text of a PDF written by `pdf_document`."""

    def __init__(self, data: bytes) -> None:
        self.data = data
        self.objects: dict[int, bytes] = {}
        for m in re.finditer(rb"(\d+) 0 obj\n", data):
            n = int(m.group(1))
            body = data[m.end() :]
            if b"stream\n" in body.split(b"endobj", 1)[0]:
                length = int(re.search(rb"/Length (\d+)", body).group(1))  # type: ignore[union-attr]
                start = body.index(b"stream\n") + len(b"stream\n")
                self.objects[n] = body[: start + length]
            else:
                self.objects[n] = body.split(b"\nendobj", 1)[0]
        self.pages = [n for n, b in self.objects.items() if b.startswith(b"<< /Type /Page ")]

    def stream(self, n: int) -> bytes:
        body = self.objects[n]
        raw = body.split(b"stream\n", 1)[1]
        return zlib.decompress(raw) if b"/FlateDecode" in body.split(b"stream\n")[0] else raw

    def media_box(self, page: int) -> tuple[float, float]:
        m = re.search(rb"/MediaBox \[0 0 ([\d.]+) ([\d.]+)\]", self.objects[self.pages[page]])
        assert m is not None
        return float(m.group(1)), float(m.group(2))

    def images(self, page: int) -> list[tuple[int, int, bytes]]:
        """(width, height, pixels) of each picture of the page, /Im0 first."""
        refs = re.findall(rb"/Im\d+ (\d+) 0 R", self.objects[self.pages[page]])
        out = []
        for r in refs:
            body = self.objects[int(r)]
            w = int(re.search(rb"/Width (\d+)", body).group(1))  # type: ignore[union-attr]
            h = int(re.search(rb"/Height (\d+)", body).group(1))  # type: ignore[union-attr]
            out.append((w, h, self.stream(int(r))))
        return out

    def texts(self, page: int) -> list[str]:
        content = int(re.search(rb"/Contents (\d+) 0 R", self.objects[self.pages[page]]).group(1))  # type: ignore[union-attr]
        out = []
        for m in re.finditer(rb"<([0-9A-F]*)> Tj", self.stream(content)):
            out.append(bytes.fromhex(m.group(1).decode()).decode("utf-16-be"))
        return out

    def text(self, page: int) -> str:
        return "\n".join(self.texts(page))

    def sized(self, page: int) -> list[tuple[float, str]]:
        """(font size, text) of each text of the page, in their order."""
        content = int(re.search(rb"/Contents (\d+) 0 R", self.objects[self.pages[page]]).group(1))  # type: ignore[union-attr]
        out = []
        pattern = rb"/F\d ([\d.]+) Tf [\d.-]+ [\d.-]+ Td <([0-9A-F]*)> Tj"
        for m in re.finditer(pattern, self.stream(content)):
            text = bytes.fromhex(m.group(2).decode()).decode("utf-16-be")
            out.append((float(m.group(1)), text))
        return out

    def content(self, page: int) -> bytes:
        content = int(re.search(rb"/Contents (\d+) 0 R", self.objects[self.pages[page]]).group(1))  # type: ignore[union-attr]
        return self.stream(content)


def grey_png(size: tuple[int, int] = (24, 8)) -> bytes:
    """A neutral grey placeholder picture, made here (never a real logo)."""
    buf = io.BytesIO()
    Image.new("RGB", size, (128, 128, 128)).save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture
def harness(tmp_path: Path) -> Path:
    yml = tmp_path / "W1.yml"
    yml.write_text(HARNESS, encoding="utf-8")
    yml.with_name("W1.meta.yaml").write_text(META, encoding="utf-8")
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "types.json").write_text(TYPES, encoding="utf-8")
    (tmp_path / "logo").mkdir()
    (tmp_path / "logo" / "EXAMPLE_logo.png").write_bytes(grey_png())
    return yml


def _export(yml: Path, out: Path, **kw: object) -> ex.ExportResult:
    return ex.export_harness(yml, out, config_dir=yml.parent / "config", **kw)  # type: ignore[arg-type]


# ---- the export ---------------------------------------------------------------------------------
@needs_dot
def test_the_pdf_is_off_by_default(harness: Path, tmp_path: Path) -> None:
    result = _export(harness, tmp_path / "out")
    assert not (tmp_path / "out" / "W1.pdf").exists() and result.sheet is None


@needs_dot
def test_the_pdf_holds_the_wireviz_png_the_bom_rows_and_a_title_frame(
    harness: Path, tmp_path: Path
) -> None:
    out = tmp_path / "out"
    result = _export(harness, out, pdf=True)
    path = out / "W1.pdf"
    assert result.ok and path in result.outputs and result.sheet is not None
    pdf = Pdf(path.read_bytes())
    # the drawing and its short BOM on one page (VIS4-25)
    assert len(pdf.pages) == result.sheet.pages == 1
    # page 1: the very picture of WireViz, pixel for pixel
    with Image.open(out / "W1.png") as png:
        drawn = png.convert("RGBA")
    white = Image.alpha_composite(Image.new("RGBA", drawn.size, "white"), drawn).convert("RGB")
    w, h, pixels = pdf.images(0)[0]
    assert (w, h) == drawn.size and pixels == white.tobytes()
    # the BOM under the drawing: every cell of the .bom.tsv, the header first, in WireViz's
    # column order
    rows = [r.split("\t") for r in (out / "W1.bom.tsv").read_text("utf-8").splitlines()]
    texts = pdf.texts(0)
    assert texts[: len(rows[0])] == rows[0]
    for row in rows[1:]:
        for cell in row:
            assert cell in texts, cell
    # the title frame of every page
    for page, n in ((0, 1),):
        text = pdf.text(page)
        for want in (
            "EXAMPLE sheet harness",
            "W1",
            "EXAMPLE W1 label",
            "EX-PN-001",
            "B, 2026-12-18",
            "FM",
            "EX-SN-0042",
            "Test house",
            "to fill in",  # no value of the field: rule 5
            "Git revision",
            "EXAMPLE Team",
            f"{n} of 1",
            "Print: A3 landscape",
            "Print at 100 % (actual size)",  # VIS6-18: the paper at 100 %, the drawing its own
        ):
            assert want in text, (page, want)
        assert re.search(r"drawing text \d+\.\d mm", text)  # VAL2-11: not the frame's
    line = result.sheet.line()
    assert "drawing text" in line and "1 page," in line
    assert re.search(r"drawing at \d+ % of its natural size", line)


@needs_dot
@pytest.mark.parametrize("paper", ["A2", "A3", "A4"])
def test_the_paper_is_landscape_and_the_chosen_size(
    harness: Path, tmp_path: Path, paper: str
) -> None:
    _export(harness, tmp_path / "out", pdf=True, paper=paper)
    pdf = Pdf((tmp_path / "out" / "W1.pdf").read_bytes())
    w_mm, h_mm = SHEETS[paper]
    for page in range(len(pdf.pages)):
        w, h = pdf.media_box(page)
        assert w == pytest.approx(w_mm * 72 / 25.4, abs=0.01)
        assert h == pytest.approx(h_mm * 72 / 25.4, abs=0.01)
    assert f"{paper} landscape" in pdf.text(0)


@needs_dot
def test_another_paper_is_refused_before_anything_is_written(harness: Path, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="A2, A3, A4"):
        _export(harness, tmp_path / "out", pdf=True, paper="Letter")
    assert not (tmp_path / "out").exists()


@needs_dot
def test_the_logo_is_on_every_page_when_the_harness_has_one(harness: Path, tmp_path: Path) -> None:
    _export(harness, tmp_path / "out", pdf=True)
    pdf = Pdf((tmp_path / "out" / "W1.pdf").read_bytes())
    grey = Image.new("RGB", (24, 8), (128, 128, 128)).tobytes()
    assert pdf.images(0)[1] == (24, 8, grey)  # after the drawing
    rows = [["Id", "Description"]] + [[str(n), "EXAMPLE part"] for n in range(400)]
    frame = _frame(logo=Image.new("RGB", (24, 8), (128, 128, 128)))
    pdf = Pdf(sheet_pdf(grey_png((400, 200)), rows, frame, "A4")[0])
    assert len(pdf.pages) > 2 and all(len(pdf.images(p)) >= 1 for p in range(len(pdf.pages)))
    assert pdf.images(1) == [(24, 8, grey)]  # a page of BOM rows


@needs_dot
def test_no_logo_without_one_and_an_svg_logo_is_named(harness: Path, tmp_path: Path) -> None:
    text = harness.read_text("utf-8")
    harness.write_text(text.replace("logo/EXAMPLE_logo.png", "logo/EXAMPLE_logo.svg"), "utf-8")
    (tmp_path / "logo" / "EXAMPLE_logo.svg").write_text("<svg/>", "utf-8")
    result = _export(harness, tmp_path / "out", pdf=True)
    pdf = Pdf((tmp_path / "out" / "W1.pdf").read_bytes())
    assert len(pdf.images(0)) == 1
    assert "EXAMPLE Team" in pdf.text(0)  # the company stays
    assert any("SVG picture" in w for w in result.warnings)
    harness.write_text(
        text.replace(' company: <img src="logo/EXAMPLE_logo.png" height="40">', " company:"),
        "utf-8",
    )
    _export(harness, tmp_path / "out2", pdf=True)
    pdf = Pdf((tmp_path / "out2" / "W1.pdf").read_bytes())
    assert len(pdf.images(0)) == 1


@needs_dot
def test_an_old_pdf_in_the_folder_is_named_by_an_export_without_it(
    harness: Path, tmp_path: Path
) -> None:
    _export(harness, tmp_path / "out", pdf=True)
    result = _export(harness, tmp_path / "out", force=True)
    assert any("W1.pdf" in w and "earlier export" in w for w in result.warnings)
    assert tmp_path / "out" / "W1.pdf" not in result.outputs


@needs_dot
def test_the_pdf_is_in_the_provenance_and_the_project_export_makes_a_missing_one(
    harness: Path, tmp_path: Path
) -> None:
    listing = list_project(tmp_path, tmp_path / "config")
    [item] = listing.items
    export_item(item, config=listing.config)
    [item] = list_project(tmp_path, tmp_path / "config").items
    assert export_item(item, config=listing.config, pdf=True).skipped is False
    assert "W1.pdf" in (tmp_path / "W1.provenance.json").read_text("utf-8")
    [item] = list_project(tmp_path, tmp_path / "config").items
    done = export_item(item, config=listing.config, pdf=True)
    assert done.skipped  # current, with its PDF


# ---- the command line ---------------------------------------------------------------------------
@needs_dot
def test_export_pdf_on_the_command_line(
    harness: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"
    code = main(["export", str(harness), "--config", str(tmp_path / "config"), "-o", str(out)])
    assert code == 0 and not (out / "W1.pdf").exists()
    capsys.readouterr()
    args = ["export", str(harness), "--config", str(tmp_path / "config"), "-o", str(out)]
    assert main([*args, "--pdf", "--paper", "A4", "--force"]) == 0
    said = capsys.readouterr().out
    assert re.search(
        r"wrote .*W1\.pdf \(A4 landscape, \d pages?, drawing at \d+ % of its natural size"
        r"( on \d sheets)?, drawing text \d+\.\d mm\)",
        said,
    )
    assert Pdf((out / "W1.pdf").read_bytes()).media_box(0)[0] == pytest.approx(841.89, abs=0.01)


def test_paper_without_pdf_and_pdf_with_check_are_refused(harness: Path) -> None:
    assert main(["export", str(harness), "--paper", "A4"]) == 2
    assert main(["export", str(harness), "--check", "--pdf"]) == 2


def test_the_papers_of_the_command_line_are_those_of_the_sheet() -> None:
    assert SHEET_NAMES == tuple(SHEETS)


# ---- the sheet itself ---------------------------------------------------------------------------
def _frame(**kw: object) -> TitleFrame:
    base: dict[str, object] = {"title": "EXAMPLE", "cells": (("Harness", "W9"),), "name": "W9"}
    return TitleFrame(**{**base, **kw})  # type: ignore[arg-type]


def test_a_long_bom_goes_on_to_more_pages_with_its_header_on_each() -> None:
    rows = [["Id", "Description", "Qty"]] + [[str(n), f"EXAMPLE part {n}", "1"] for n in range(300)]
    data, texts, missing = sheet_pdf(grey_png((400, 200)), rows, _frame(), "A4")
    pdf = Pdf(data)
    assert len(pdf.pages) == len(texts) > 3 and missing == ""
    count = len(pdf.pages)
    for page in range(1, count):
        assert pdf.texts(page)[:3] == ["Id", "Description", "Qty"]
        assert f"{page + 1} of {count}" in pdf.text(page)
    body = [t for page in range(1, count) for t in pdf.texts(page)]
    assert all(f"EXAMPLE part {n}" in body for n in range(300))


def test_a_wide_bom_keeps_8_pt_and_wraps_at_the_spaces() -> None:
    """VIS4-04: the table text stays at 8 pt; a long text takes more lines, not smaller text."""
    wide = ["word " * 60] * 4
    rows = [["A", "B", "C", "D"], wide]
    pdf = Pdf(sheet_pdf(grey_png(), rows, _frame(), "A4")[0])
    cells = [(size, t) for page in range(len(pdf.pages)) for size, t in pdf.sized(page)]
    table = [(size, t) for size, t in cells if t.startswith("word")]
    assert table and {size for size, _ in table} == {8.0}
    assert all(set(t.split()) == {"word"} for _, t in table)  # never a cut word


def test_the_smallest_text_follows_the_scale_of_the_picture() -> None:
    """A picture shrunk to the team limit gets smaller text, and the frame says so."""
    rows = [["Id"], ["1"]]
    _, small, _ = sheet_pdf(grey_png((400, 200)), rows, _frame(), "A3", min_text_mm=0.1)
    data, large, _ = sheet_pdf(grey_png((8000, 4000)), rows, _frame(), "A3", min_text_mm=0.1)
    assert large[0] < small[0]
    assert Pdf(data).text(0).count(f"drawing text {large[0]:.1f} mm")


def test_a_character_the_fonts_do_not_hold_is_named() -> None:
    # Ω is in the embedded font (VAL2-04); a Chinese character is not
    _, _, missing = sheet_pdf(grey_png(), [["Id", "Value"], ["1", "10 kΩ 中"]], _frame())
    assert missing == "中"


def test_the_same_input_gives_the_same_bytes() -> None:
    rows = [["Id", "Qty"], ["1", "2"]]
    assert sheet_pdf(grey_png(), rows, _frame())[0] == sheet_pdf(grey_png(), rows, _frame())[0]


def test_smallest_font_reads_the_graph() -> None:
    assert smallest_font_pt("graph { node [fontname=arial] }") == GRAPHVIZ_FONT_PT
    assert (
        smallest_font_pt('graph { a [fontsize="9"] b [label=<<font point-size="7">x</font>>] }')
        == 7
    )


def test_the_title_frame_of_a_harness_without_values_says_to_fill_in(tmp_path: Path) -> None:
    yml = tmp_path / "W0.yml"
    yml.write_text("connectors:\n  J1: {pincount: 1}\n", encoding="utf-8")
    frame, warnings = title_frame(load_harness(yml), yml)
    cells = dict(frame.cells)
    assert frame.title == "to fill in" and cells["Part number"] == "to fill in"
    assert cells["Revision"] == "to fill in" and frame.logo is None and warnings == []
    assert last_revision({"revisions": {"A": {}, "B": {"date": "2026-12-18"}}}) == "B, 2026-12-18"


@needs_dot
def test_the_flatsat_w101_pdf_has_its_logo_fields_and_bom(tmp_path: Path) -> None:
    """The example of docs/EXAMPLES.md: `export W101.yml --config config -o out --pdf`."""
    from hds.example_copy import EXAMPLES

    project = tmp_path / "flatsat"
    shutil.copytree(EXAMPLES / "flatsat", project)
    out = tmp_path / "out"
    args = ["export", str(project / "W101.yml"), "--config", str(project / "config")]
    assert main([*args, "-o", str(out), "--pdf"]) == 0
    pdf = Pdf((out / "W101.pdf").read_bytes())
    # the 4 BOM rows fit under the drawing (VIS4-25) as Graphviz of Ubuntu 24.04 draws it; a
    # Graphviz that draws it larger leaves them a page of their own
    pages = len(pdf.pages)
    assert pages in (1, 2)
    with Image.open(project / "logo" / "example-logo.png") as logo:
        assert pdf.images(0)[1][:2] == logo.size == (576, 160)  # the placeholder, not a real logo
    text = pdf.text(0)
    for want in (
        "W101",
        "A, 2026-12-15",
        "Flatsat",
        "Serial number",
        "Cable maker",
        f"1 of {pages}",
    ):
        assert want in text, want
    rows = (out / "W101.bom.tsv").read_text("utf-8").splitlines()
    assert len(rows) - 1 == 4 and all(r.split("\t")[1] in pdf.texts(pages - 1) for r in rows)


# ---- visual audit 4: tall drawings, the BOM table, missing lengths (VIS4-01, 04, 05, 25) -------
NATURAL_MM = GRAPHVIZ_FONT_PT * 25.4 / 72  # the text of WireViz at its natural size


def tall_harness(wires: int = 120, per: int = 30) -> str:
    """A synthetic harness of `wires` wires in cables of `per` wires between pairs of
    connectors: WireViz draws it much taller than wide. Every other cable has no length."""
    lines = ["metadata:", "  title: EXAMPLE tall harness", "connectors:"]
    n = wires // per
    for k in range(1, 2 * n + 1):
        lines.append(
            f"  X{k}: {{type: EXAMPLE D-sub, pincount: {per}, mpn: EX-803-005-07M6-4SN-{k}}}"
        )
    lines.append("cables:")
    for k in range(1, n + 1):
        given = ", length: 1.5, gauge: 0.25 mm2" if k % 2 else ", gauge: 0.5 mm2"
        lines.append(f"  C{k}: {{wirecount: {per}, color_code: DIN{given}}}")
    lines.append("connections:")
    for k in range(1, n + 1):
        lines += [
            f"  - - X{2 * k - 1}: [1-{per}]",
            f"    - C{k}: [1-{per}]",
            f"    - X{2 * k}: [1-{per}]",
        ]
    return "\n".join(lines) + "\n"


@needs_dot
def test_a_tall_harness_prints_portrait_at_its_natural_size_on_several_sheets(
    tmp_path: Path,
) -> None:
    """VIS4-01: a drawing of 120 wires is not shrunk to unreadable text on a landscape sheet: the
    sheet turns to portrait, and the drawing is split over sheets at its natural size, each part
    the very pixels of the WireViz picture, with overlap marks and `sheet n of m`."""
    yml = tmp_path / "T1.yml"
    yml.write_text(tall_harness(), encoding="utf-8")
    out = tmp_path / "out"
    result = ex.export_harness(yml, out, pdf=True, paper="A3")
    sheet = result.sheet
    assert result.ok and sheet is not None
    with Image.open(out / "T1.png") as png:
        drawn = png.convert("RGBA")
    assert drawn.size[1] > 2 * drawn.size[0]  # the drawing is tall
    assert sheet.orientation == "portrait" and sheet.scale == 1.0
    assert sheet.drawing_mm == pytest.approx(NATURAL_MM)  # the natural size of WireViz
    n = sheet.drawing_sheets
    assert n > 1 and n == sheet.across * sheet.down
    pages = sheet.pages  # the BOM under the last part when it fits there, else a page of its own
    assert pages in (n, n + 1)
    pdf = Pdf((out / "T1.pdf").read_bytes())
    w_mm, h_mm = SHEETS["A3"]
    for page in range(len(pdf.pages)):
        w, h = pdf.media_box(page)
        assert (w, h) == (
            pytest.approx(h_mm * 72 / 25.4, abs=0.01),
            pytest.approx(w_mm * 72 / 25.4, abs=0.01),
        )
        assert "Print: A3 portrait" in pdf.text(page)
        assert "Print at 100 % (actual size) · drawing 100 %" in pdf.text(page)
    white = Image.alpha_composite(Image.new("RGBA", drawn.size, "white"), drawn).convert("RGB")
    first_w, first_h, first = pdf.images(0)[0]
    assert first == white.crop((0, 0, first_w, first_h)).tobytes()
    last_w, last_h, last = pdf.images(n - 1)[0]
    W, H = drawn.size
    assert last == white.crop((W - last_w, H - last_h, W, H)).tobytes()
    assert first_w * sheet.across > W and first_h * sheet.down > H  # the parts overlap
    for k in range(n):
        text = pdf.text(k)
        assert f"Drawing sheet {k + 1} of {n}" in text
        assert f"{k + 1} of {pages} (drawing sheet {k + 1} of {n})" in text
        assert b"re f Q" in pdf.content(k)  # the overlap marks in the margin (VIS5-03)
    assert f"A3 portrait, {pages} pages, drawing at 100 % of its natural size on {n} sheets" in (
        sheet.line()
    )
    assert any("split over" in w and "blue ticks" in w for w in result.warnings)
    assert "to fill in" in pdf.texts(pages - 1)  # the BOM: cables without a length (VIS4-05)


@pytest.mark.parametrize("paper", list(SHEETS))
def test_a_drawing_taller_than_wide_turns_every_paper_to_portrait(paper: str) -> None:
    data, _, _ = sheet_pdf(grey_png((300, 900)), [["Id"], ["1"]], _frame(), paper)
    pdf = Pdf(data)
    w_mm, h_mm = SHEETS[paper]
    assert pdf.media_box(0) == (
        pytest.approx(h_mm * 72 / 25.4, abs=0.01),
        pytest.approx(w_mm * 72 / 25.4, abs=0.01),
    )
    assert f"Print: {paper} portrait" in pdf.text(0)
    wide = Pdf(sheet_pdf(grey_png((900, 300)), [["Id"], ["1"]], _frame(), paper)[0])
    assert wide.media_box(0)[0] > wide.media_box(0)[1]  # a wide drawing stays landscape


def test_the_result_line_says_how_far_the_drawing_was_shrunk(tmp_path: Path) -> None:
    """VIS4-01: with a team limit the drawing may shrink down to it, and the line says how far;
    without one it is split at its natural size, and the line says that too."""
    rows = [["Id"], ["1"]]
    big = grey_png((8000, 4000))
    shrunk = write_sheet(tmp_path / "a.pdf", big, rows, _frame(), "A3", min_text_mm=0.1)
    assert shrunk.drawing_sheets == 1 and shrunk.scale < 0.25
    assert f"drawing at {percent(shrunk.scale)} of its natural size, drawing text" in shrunk.line()
    assert split_note(shrunk) is None
    split = write_sheet(tmp_path / "b.pdf", big, rows, _frame(), "A3")
    assert split.drawing_sheets > 1 and split.scale == 1.0
    assert f"drawing at 100 % of its natural size on {split.drawing_sheets} sheets" in split.line()
    note = split_note(split)
    assert note is not None and "below its natural size" in note and "A0 takes it on" in note
    assert percent(0.999) == "99 %" and percent(0.093) == "9 %" and percent(2.0) == "200 %"


def test_the_split_sheets_cover_the_drawing_and_overlap() -> None:
    size = (5000, 9000)
    placement = place_drawing("A4", _frame(), size, None, GRAPHVIZ_FONT_PT)
    assert placement.split and placement.layout.orientation == "portrait"
    px = size[0] / natural_pt(size, None)[0]
    overlap = OVERLAP_MM * 72 / 25.4 * px
    room = placement.layout.sheet_room
    xs = sorted({(b[0], b[2]) for b in placement.boxes})
    ys = sorted({(b[1], b[3]) for b in placement.boxes})
    for spans, total, fits in ((xs, size[0], room.w * px), (ys, size[1], room.h * px)):
        assert spans[0][0] == 0 and spans[-1][1] == total
        assert all(b - a <= fits + 1 for a, b in spans)
        assert all(spans[i][1] - spans[i + 1][0] >= overlap - 1 for i in range(len(spans) - 1))
    # without a limit the text of the drawing is never below its natural size on any paper
    texts = text_by_paper(size, None, GRAPHVIZ_FONT_PT, _frame())
    assert all(t >= NATURAL_MM - 1e-9 for t in texts.values())


def test_bom_columns_keep_their_words_whole_at_8_pt() -> None:
    """VIS4-04: no heading and no part number breaks inside a word; the long Designators wrap
    at their commas; the table stays at 8 pt."""
    header = ["Id", "Description", "Qty", "Unit", "Designators", "Manufacturer", "MPN"]
    designators = ", ".join(f"W{n}" for n in range(1, 120))
    rows = [header] + [
        [
            str(n),
            f"Cable, EXAMPLE AWG24 Black, 1 x 24 AWG {n}",
            "2",
            "m",
            designators,
            "EXAMPLE Connectors Ltd",
            f"EX-803-005-07M6-4SN-{n}",
        ]
        for n in range(1, 5)
    ]
    pdf = Pdf(sheet_pdf(grey_png((900, 300)), rows, _frame(), "A4")[0])
    sized = [(s, t) for page in range(len(pdf.pages)) for s, t in pdf.sized(page)]
    texts = [t for _, t in sized]
    for name in header:
        assert (8.0, name) in sized, name  # each heading whole, on one line, at 8 pt
    for n in range(1, 5):
        assert (8.0, f"EX-803-005-07M6-4SN-{n}") in sized
    lines = [t for t in texts if t.startswith("W") and "," in t]
    assert len(lines) > 4  # the designators take several lines
    joined = " ".join(lines[: len(lines) // 4])
    assert joined == designators  # broken only after a comma, nothing lost or cut


def test_a_missing_length_reads_to_fill_in() -> None:
    rows = [
        ["Id", "Description", "Qty", "Unit", "Designators"],
        ["1", "Cable, 2 x 0.25 mm2", "0", "m", "W1"],
        ["2", "Cable, 2 x 0.5 mm2", "1.5", "m", "W2"],
        ["3", "Connector", "2", "", "J1, J2"],
        ["4", "Sleeve", "0", "", "S1"],
    ]
    out = fill_in_lengths(rows)
    assert [r[2] for r in out[1:]] == ["to fill in", "1.5", "2", "0"]
    assert rows[1][2] == "0"  # the rows given are not changed


@needs_dot
def test_the_pdf_bom_says_to_fill_in_where_the_bom_tsv_says_0(
    harness: Path, tmp_path: Path
) -> None:
    """VIS4-05: a cable without a length is not printed as `0 m` (read as none needed); the
    `.bom.tsv` of WireViz keeps its 0."""
    harness.write_text(harness.read_text("utf-8").replace("length: 1.5, ", ""), "utf-8")
    out = tmp_path / "out"
    _export(harness, out, pdf=True)
    tsv = [r.split("\t") for r in (out / "W1.bom.tsv").read_text("utf-8").splitlines()]
    cable = next(r for r in tsv if r[1].startswith("Cable"))
    assert cable[2] == "0" and cable[3] == "m"
    pdf = Pdf((out / "W1.pdf").read_bytes())
    texts = [t for page in range(len(pdf.pages)) for t in pdf.texts(page)]
    assert "to fill in" in texts[texts.index(cable[1]) :][:3]
    assert "0" not in texts[texts.index(cable[1]) :][:3]


@pytest.mark.parametrize("size", [(900, 300), (300, 900)])
def test_a_short_bom_goes_on_page_1_under_or_beside_the_drawing(size: tuple[int, int]) -> None:
    """VIS4-25: a BOM of 4 rows gets no page of its own; a long one still does."""
    rows = [["Id", "Description", "Qty"]] + [[str(n), f"EXAMPLE part {n}", "1"] for n in range(4)]
    data, texts, _ = sheet_pdf(grey_png(size), rows, _frame(), "A3")
    pdf = Pdf(data)
    assert len(pdf.pages) == len(texts) == 1
    assert all(f"EXAMPLE part {n}" in pdf.texts(0) for n in range(4))
    assert "1 of 1" in pdf.text(0)
    long = [rows[0]] + [[str(n), f"EXAMPLE part {n}", "1"] for n in range(200)]
    assert len(Pdf(sheet_pdf(grey_png(size), long, _frame(), "A3")[0]).pages) > 1


def test_a_short_bom_goes_under_the_last_sheet_of_a_split_drawing() -> None:
    rows = [["Id", "Description", "Qty"]] + [[str(n), f"EXAMPLE part {n}", "1"] for n in range(4)]
    size = (4000, 300)  # wide and low: split across, with room under each part
    placement = place_drawing("A4", _frame(), size, None, GRAPHVIZ_FONT_PT)
    assert placement.split and placement.down == 1
    pdf = Pdf(sheet_pdf(grey_png(size), rows, _frame(), "A4")[0])
    assert len(pdf.pages) == placement.sheets
    assert all(f"EXAMPLE part {n}" in pdf.texts(len(pdf.pages) - 1) for n in range(4))


def test_each_page_carries_the_disclaimer_line_under_the_title_frame() -> None:
    """R-CREDIT-06: every page of the print sheet, also a page of the BOM only, has the short
    disclaimer of DISCLAIMER.md in the margin under the frame."""
    from hds import OUTPUT_NOTICE
    from hds.block_outputs import pdf_string

    rows = [["Id", "Description", "Qty"]] + [[str(n), f"EXAMPLE part {n}", "1"] for n in range(300)]
    pdf = Pdf(sheet_pdf(grey_png((400, 200)), rows, _frame(), "A4")[0])
    assert len(pdf.pages) > 1
    contents = [n for n, b in pdf.objects.items() if b.startswith(b"<<") and b"stream\n" in b]
    notice = pdf_string(OUTPUT_NOTICE)
    found = sum(pdf.stream(n).count(notice) for n in contents)
    assert found == len(pdf.pages)
