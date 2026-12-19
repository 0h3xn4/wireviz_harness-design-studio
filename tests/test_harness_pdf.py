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
from hds.cli.harness_commands import SHEET_NAMES
from hds.harness_pdf import (
    GRAPHVIZ_FONT_PT,
    SHEETS,
    TitleFrame,
    last_revision,
    sheet_pdf,
    smallest_font_pt,
    title_frame,
)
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
        for m in re.finditer(rb"\(((?:\\.|[^\\)])*)\) Tj", self.stream(content)):
            raw = re.sub(rb"\\(.)", rb"\1", m.group(1))
            out.append(raw.decode("cp1252"))
        return out

    def text(self, page: int) -> str:
        return "\n".join(self.texts(page))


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
    assert len(pdf.pages) == result.sheet.pages == 2  # the drawing, one page of BOM rows
    # page 1: the very picture of WireViz, pixel for pixel
    with Image.open(out / "W1.png") as png:
        drawn = png.convert("RGBA")
    white = Image.alpha_composite(Image.new("RGBA", drawn.size, "white"), drawn).convert("RGB")
    w, h, pixels = pdf.images(0)[0]
    assert (w, h) == drawn.size and pixels == white.tobytes()
    # the BOM pages: every cell of the .bom.tsv, the header first, in WireViz's column order
    rows = [r.split("\t") for r in (out / "W1.bom.tsv").read_text("utf-8").splitlines()]
    texts = pdf.texts(1)
    assert texts[: len(rows[0])] == rows[0]
    for row in rows[1:]:
        for cell in row:
            assert cell in texts, cell
    # the title frame of every page
    for page, n in ((0, 1), (1, 2)):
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
            f"{n} of 2",
            "A3 landscape at 100 %",
        ):
            assert want in text, (page, want)
        assert re.search(r"smallest text \d+\.\d mm", text)
    assert "smallest text" in result.sheet.line() and "2 pages" in result.sheet.line()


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
    assert pdf.images(1) == [(24, 8, grey)]


@needs_dot
def test_no_logo_without_one_and_an_svg_logo_is_named(harness: Path, tmp_path: Path) -> None:
    text = harness.read_text("utf-8")
    harness.write_text(text.replace("logo/EXAMPLE_logo.png", "logo/EXAMPLE_logo.svg"), "utf-8")
    (tmp_path / "logo" / "EXAMPLE_logo.svg").write_text("<svg/>", "utf-8")
    result = _export(harness, tmp_path / "out", pdf=True)
    pdf = Pdf((tmp_path / "out" / "W1.pdf").read_bytes())
    assert len(pdf.images(0)) == 1 and pdf.images(1) == []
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
    assert re.search(r"wrote .*W1\.pdf \(A4 landscape, 2 pages, smallest text \d+\.\d mm\)", said)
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


def test_a_wide_bom_gets_smaller_text_then_wraps_and_says_so() -> None:
    wide = ["word " * 60] * 4
    rows = [["A", "B", "C", "D"], wide]
    _, texts, _ = sheet_pdf(grey_png(), rows, _frame(), "A4")
    assert texts[1] == pytest.approx(6 * 25.4 / 72, abs=0.01)  # the smallest table text


def test_the_smallest_text_follows_the_scale_of_the_picture() -> None:
    """A large picture is shrunk to the sheet: its text gets smaller, and the frame says so."""
    rows = [["Id"], ["1"]]
    _, small, _ = sheet_pdf(grey_png((400, 200)), rows, _frame(), "A3")
    _, large, _ = sheet_pdf(grey_png((8000, 4000)), rows, _frame(), "A3")
    assert large[0] < small[0]
    assert (
        Pdf(sheet_pdf(grey_png((8000, 4000)), rows, _frame(), "A3")[0])
        .text(0)
        .count(f"smallest text {large[0]:.1f} mm")
    )


def test_a_character_the_fonts_do_not_hold_is_named() -> None:
    _, _, missing = sheet_pdf(grey_png(), [["Id", "Value"], ["1", "10 kΩ"]], _frame())
    assert missing == "Ω"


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
    assert len(pdf.pages) == 2
    with Image.open(project / "logo" / "example-logo.png") as logo:
        assert pdf.images(0)[1][:2] == logo.size == (160, 40)  # the placeholder, not a real logo
    text = pdf.text(0)
    for want in ("W101", "A, 2026-12-15", "Flatsat", "Serial number", "Cable maker", "1 of 2"):
        assert want in text, want
    rows = (out / "W101.bom.tsv").read_text("utf-8").splitlines()
    assert len(rows) - 1 == 4 and all(r.split("\t")[1] in pdf.texts(1) for r in rows)
