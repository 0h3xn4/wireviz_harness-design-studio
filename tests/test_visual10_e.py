# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Visual audit 10, batch E (the exported documents; Burki's decisions D4 and D5):

- VIS10-20: the harness sheet of the plan printed at 56 % on A4 (about 5 pt) for W104, the layout
  the cable maker builds from. It prints on A3 landscape now, and the plan checker expects that;
- VIS10-21: the connection overview PDF had one grey title line where the PDF for print of the
  same harness has a border and a title frame. It has the same border and title frame now;
- VIS10-25: the example logo was a flat grey box that looked like a picture that failed to load.
  It is an invented placeholder logo now (never a real one)."""

from __future__ import annotations

import re
import zipfile
from datetime import date
from pathlib import Path

import pytest
from PIL import Image

from hds.adapter import load_harness
from hds.ods import verify_plan, write_plan
from hds.overview_pdf import overview_pages, write_overview_pdf

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"
DAY = date(2027, 1, 1)
A3 = 'fo:page-width="420mm" fo:page-height="297mm" style:print-orientation="landscape"'
A4 = 'fo:page-width="297mm" fo:page-height="210mm" style:print-orientation="landscape"'


def _view(name: str):  # type: ignore[no-untyped-def]
    return load_harness(FLATSAT / f"{name}.yml", None, FLATSAT / "config")


def _harness_page(plan: Path, sheet: str) -> str:
    """The page layout properties of the sheet `sheet` of the plan."""
    with zipfile.ZipFile(plan) as z:
        content = z.read("content.xml").decode()
        styles = z.read("styles.xml").decode()
    ta = re.search(
        rf'<table:table table:name="{re.escape(sheet)}" table:style-name="(ta\d+)"', content
    )
    assert ta is not None
    master = re.search(
        rf'style:name="{ta.group(1)}" style:family="table" style:master-page-name="(mp\d+)"',
        content,
    )
    assert master is not None
    layout = re.search(
        rf'style:master-page style:name="{master.group(1)}" style:page-layout-name="(pm\d+)"',
        styles,
    )
    assert layout is not None
    props = re.search(
        rf'style:page-layout style:name="{layout.group(1)}"><style:page-layout-properties '
        r"([^>]*)/>",
        styles,
    )
    assert props is not None
    return props.group(1)


# ---- VIS10-20 (D4) ----------------------------------------------------------------------------
@pytest.mark.parametrize(("name", "least"), [("W104", 80), ("W101", 95)])
def test_the_harness_sheet_prints_on_a3_landscape(tmp_path: Path, name: str, least: int) -> None:
    """Before: A4 landscape at 56 % (W104) and 69 % (W101); the plan checker finds no problem."""
    view = _view(name)
    plan = write_plan(view, tmp_path / f"{name}.ods")
    props = _harness_page(plan, name)
    assert A3 in props
    scale = re.search(r'style:scale-to="(\d+)%"', props)
    assert scale is not None and int(scale.group(1)) >= least
    assert verify_plan(plan, view) == []
    # the other sheets keep their A4 pages
    assert A4 in _harness_page(plan, "Change_Register")


def test_the_plan_checker_finds_a_harness_sheet_put_back_on_a4(tmp_path: Path) -> None:
    view = _view("W104")
    plan = write_plan(view, tmp_path / "W104.ods")
    with zipfile.ZipFile(plan) as z:
        entries = {i.filename: (i, z.read(i.filename)) for i in z.infolist()}
    info, styles = entries["styles.xml"]
    entries["styles.xml"] = (info, styles.replace(A3.encode(), A4.encode()))
    tampered = tmp_path / "tampered.ods"
    with zipfile.ZipFile(tampered, "w") as z:
        for info, data in entries.values():
            z.writestr(info, data)
    problems = verify_plan(tampered, view)
    assert any(p.startswith("W104: the page is 297mm 210mm landscape, not A3") for p in problems)


# ---- VIS10-21 (D5) ----------------------------------------------------------------------------
def test_the_overview_pdf_has_the_title_frame_of_the_pdf_for_print(tmp_path: Path) -> None:
    """Before: one grey line "Connection overview · Harness W104 · Revision A · not in Git ·
    date" and no border, company, title, part number or page."""
    data, text_mm, _title = overview_pages([_view("W104"), _view("W201")], "A3", DAY, "abc1234")
    pages = data.count(b"/Type /Page ")
    assert pages == 2
    # each page: the picture of the overview, then the logo (stored once for both pages)
    assert data.count(b"/Subtype /Image") == 3
    assert b"/MediaBox [0 0 1190.55 841.89]" in data  # A3 landscape in points
    words = _pdf_words(tmp_path, data)
    for want in (
        "Connection overview",
        "W104 CAN bus",
        "Part number",
        "Revision",
        "A, 2026-12-15",
        "Sub-Version",  # W201 has a change register
        "Git revision",
        "abc1234",
        "2027-01-01",
        "1 of 2",
        "2 of 2",
        "Print: A3 landscape",
        "EXAMPLE Flatsat Team",
        "Made with Harness Design Studio",
    ):
        assert want in words, want
    assert 2.0 <= text_mm


def test_the_overview_pdf_on_a4_keeps_its_frame(tmp_path: Path) -> None:
    done = write_overview_pdf([_view("W104")], tmp_path / "W104.overview.pdf", "A4", DAY, None)
    data = done.path.read_bytes()
    assert b"/MediaBox [0 0 841.89 595.28]" in data
    words = _pdf_words(tmp_path, data)
    assert "Print: A4 landscape" in words and "not in Git" in words and "1 of 1" in words


def _pdf_words(tmp_path: Path, data: bytes) -> str:
    """The text of the PDF as pdftotext reads it, or the literal strings of its title frame."""
    import shutil
    import subprocess
    import zlib

    if shutil.which("pdftotext"):
        pdf = tmp_path / "words.pdf"
        pdf.write_bytes(data)
        # UTF-8 both ways: on Windows pdftotext writes the code page by default and Python
        # reads the output as UTF-8 only when told (the separator "·" broke the read)
        done = subprocess.run(
            ["pdftotext", "-enc", "UTF-8", str(pdf), "-"],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            check=True,
        )
        return " ".join(done.stdout.split())
    texts = []
    for stream in re.findall(rb"stream\n(.*?)\nendstream", data, re.S):
        try:
            texts.append(zlib.decompress(stream).decode("latin-1"))
        except zlib.error:
            continue
    return " ".join(re.findall(r"\((.*?)\) Tj", " ".join(texts)))


# ---- VIS10-25 (D5) ----------------------------------------------------------------------------
def test_the_example_logo_reads_as_a_logo_and_says_it_is_none() -> None:
    """Before: 160 x 40 pixels of flat grey with a grey frame."""
    with Image.open(FLATSAT / "logo" / "example-logo.png") as logo:
        assert logo.size == (576, 160)
        rgb = logo.convert("RGB")
    colours = {c for _n, c in rgb.getcolors(maxcolors=16) or []}
    assert len(colours) >= 4  # the paper, the face, the slate words and the blue pins
    dark = sum(n for n, c in rgb.getcolors(maxcolors=16) or [] if max(c) < 100)
    assert dark > 0.05 * 576 * 160  # the ring and the word EXAMPLE, not a pale box
