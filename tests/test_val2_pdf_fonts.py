# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""VAL2-04 of the validation (part 2, rows D-01 and D-02): every PDF that hds writes embeds its
fonts, and characters such as Ω and Č print as they are.

Before the fix the text of the harness sheet, the connection overview and the block diagram PDF
was set in the PDF standard fonts Helvetica and Helvetica-Bold (Type 1, WinAnsiEncoding, not
embedded): a checker of embedded fonts failed all of them, and Ω or Č in a title or a BOM text
printed as `?`. They embed Inter and Inter SemiBold now (the fonts that the package ships, SIL
OFL 1.1), with only the glyphs that the text uses (`hds.truetype`, `hds.pdf_fonts`).
"""

from __future__ import annotations

import io
import re
import shutil
import struct
import subprocess
import zlib
from dataclasses import replace
from pathlib import Path

import pytest
from PIL import Image, ImageFont

from hds.block_outputs import pdf, pdf_string
from hds.blocks import FILE_NAME, load_blocks
from hds.harness_pdf import sheet_pdf
from hds.pdf_fonts import FONT_FILES, font, pdf_hex, text_width_pt, unprintable, used_chars
from hds.print_sheet import TitleFrame
from hds.truetype import TrueType

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"
# the characters of real titles and BOM texts that WinAnsi (the standard fonts) does not hold
BEYOND_WINANSI = "Ω Č Š ř ł µ ≤ ≥ − ↔ Ж Я α β"

needs_poppler = pytest.mark.skipif(
    shutil.which("pdffonts") is None or shutil.which("pdftotext") is None,
    reason="poppler (pdffonts, pdftotext) is missing",
)


def _png(size: tuple[int, int] = (240, 80)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, (200, 200, 200)).save(out, "PNG")
    return out.getvalue()


def _sheet(title: str, rows: list[list[str]] | None = None) -> bytes:
    frame = TitleFrame(title=title, cells=(("Harness", "W9"),), name="W9")
    rows = rows or [["Id", "Description"], ["1", "Resistor 10 kΩ ± 1 %"]]
    return sheet_pdf(_png(), rows, frame)[0]


def _objects(data: bytes) -> dict[int, bytes]:
    return {
        int(m.group(1)): m.group(2)
        for m in re.finditer(rb"(\d+) 0 obj\n(.*?)\nendobj\n", data, re.S)
    }


def _stream(body: bytes) -> bytes:
    length = int(re.search(rb"/Length (\d+)", body).group(1))  # type: ignore[union-attr]
    raw = body.split(b"stream\n", 1)[1][:length]
    return zlib.decompress(raw) if b"/FlateDecode" in body.split(b"stream\n", 1)[0] else raw


def _fonts(data: bytes) -> list[bytes]:
    return [b for b in _objects(data).values() if b.startswith(b"<< /Type /Font")]


def _embedded_fonts(data: bytes) -> list[bytes]:
    """The font files that the PDF embeds (/FontFile2 streams)."""
    objects = _objects(data)
    out = []
    for body in objects.values():
        m = re.search(rb"/FontFile2 (\d+) 0 R", body)
        if m:
            out.append(_stream(objects[int(m.group(1))]))
    return out


# ---- every PDF embeds its fonts -----------------------------------------------------------------
def test_the_harness_sheet_embeds_its_fonts() -> None:
    """Fails before the fix: /Type1 /Helvetica and /Helvetica-Bold, no font file."""
    data = _sheet("W9 power lead 0.1 Ω")
    fonts = _fonts(data)
    assert fonts and not any(b"/Subtype /Type1" in f for f in fonts)
    assert sum(b"/Subtype /Type0" in f for f in fonts) == 2  # Inter and Inter SemiBold
    files = _embedded_fonts(data)
    assert len(files) == 2
    names = {TrueType.parse(f).postscript_name for f in files}
    assert names == {"Inter-Regular", "Inter-SemiBold"}
    assert re.search(rb"/BaseFont /[A-Z]{6}\+Inter-Regular", data)  # a subset, by its name


def test_the_block_diagram_pdf_embeds_its_font() -> None:
    diagram = replace(load_blocks(FLATSAT / FILE_NAME), title="Kabel Č Ω")
    data = pdf(diagram, heading="Project flatsat Ω")
    assert b"/Type1" not in data and b"Helvetica" not in data
    assert len(_embedded_fonts(data)) == 1


def test_the_overview_pdf_embeds_its_fonts() -> None:
    from hds.connection_list import load_views
    from hds.overview_pdf import overview_pages

    views = [v for name, v in load_views(FLATSAT) if name == "W105.yml"]
    data, _, _ = overview_pages(views, revision=None)
    assert b"/Type1" not in data and b"Helvetica" not in data
    assert _embedded_fonts(data)


# ---- Ω and Č print as they are ------------------------------------------------------------------
@pytest.mark.parametrize("char", [c for c in BEYOND_WINANSI if not c.isspace()])
def test_a_character_beyond_winansi_is_printable(char: str) -> None:
    """Fails before the fix: `unprintable` named each of them (written as `?`)."""
    assert unprintable(char) == ""
    assert pdf_hex(char) == b"<%04X>" % ord(char)


def test_the_title_and_bom_keep_omega_and_the_export_names_nothing() -> None:
    data = _sheet("Kabelbaum Č 0.1 Ω", [["Id", "Description"], ["1", "Resistor 10 kΩ"]])
    frame = TitleFrame(title="Kabelbaum Č 0.1 Ω", cells=(("Harness", "W9"),), name="W9")
    assert sheet_pdf(_png(), [["Id", "Description"], ["1", "10 kΩ"]], frame)[2] == ""
    contents = b"\n".join(_stream(b) for b in _objects(data).values() if b"/Length" in b)
    assert pdf_string("Kabelbaum Č 0.1 Ω") + b" Tj" in contents
    assert pdf_string("Resistor 10 kΩ") + b" Tj" in contents


def test_each_shown_character_has_a_glyph_a_width_and_its_unicode() -> None:
    data = _sheet("W9 Ω Č")
    objects = _objects(data)
    contents = [_stream(b) for b in objects.values() if b"/Length" in b and b"/Length1" not in b]
    used = used_chars(contents)
    assert ord("Ω") in used[b"/F1"] or ord("Ω") in used[b"/F2"]
    for body in objects.values():
        if b"/Subtype /CIDFontType2" not in body:
            continue
        widths = {int(c) for c in re.findall(rb"(\d+) \[[\d.]+\]", body)}
        to_gid = _stream(objects[int(re.search(rb"/CIDToGIDMap (\d+)", body).group(1))])  # type: ignore[union-attr]
        for code in widths:
            assert struct.unpack(">H", to_gid[2 * code : 2 * code + 2])[0] > 0, chr(code)
    cmaps = [_stream(b) for b in objects.values() if b"beginbfchar" in _safe(b)]
    assert any(b"<03A9> <03A9>" in c for c in cmaps)


def _safe(body: bytes) -> bytes:
    try:
        return _stream(body) if b"/Length" in body else b""
    except zlib.error:
        return b""


@needs_poppler
def test_pdffonts_says_embedded_and_pdftotext_reads_omega(tmp_path: Path) -> None:
    path = tmp_path / "W9.pdf"
    path.write_bytes(_sheet("Kabelbaum Č 0.1 Ω"))
    fonts = subprocess.run(["pdffonts", str(path)], capture_output=True, text=True, check=True)
    lines = [x for x in fonts.stdout.splitlines()[2:] if x.strip()]
    assert len(lines) == 2
    for line in lines:
        assert "CID TrueType" in line and re.search(r"yes\s+yes\s+yes", line), line
    text = subprocess.run(
        ["pdftotext", "-enc", "UTF-8", str(path), "-"], capture_output=True, check=True
    ).stdout.decode("utf-8")
    assert "Kabelbaum Č 0.1 Ω" in text and "10 kΩ ± 1 %" in text


# ---- the subset font ----------------------------------------------------------------------------
def test_the_subset_is_a_valid_font_that_freetype_draws_alike() -> None:
    whole = font(b"/F1")
    text = "W101 0.1 Ω Č ± µ"
    gids = {g for c in text if (g := whole.glyph(c)) is not None}
    data, new = whole.subset(gids)
    part = TrueType.parse(data)
    assert part.glyph_count < 40 < whole.glyph_count
    # the checksum of the whole file (head.checkSumAdjustment makes it 0xB1B0AFBA)
    padded = data + b"\0" * (-len(data) % 4)
    assert sum(struct.unpack(f">{len(padded) // 4}I", padded)) & 0xFFFFFFFF == 0xB1B0AFBA
    for c in text:
        assert part.cmap[ord(c)] == new[whole.cmap[ord(c)]]
        assert part.advance(part.cmap[ord(c)]) == whole.advance(whole.cmap[ord(c)])
    # FreeType (in Pillow) reads the subset and draws the text as with the whole font (no
    # kerning: the subset has no GPOS table, and the PDF text does not kern either)
    basic = ImageFont.Layout.BASIC
    small = ImageFont.truetype(io.BytesIO(data), 40, layout_engine=basic)
    full = ImageFont.truetype(str(FONT_FILES[b"/F1"]), 40, layout_engine=basic)
    assert small.getlength(text) == full.getlength(text)
    assert small.getmask(text).size == full.getmask(text).size
    assert bytes(small.getmask(text)) == bytes(full.getmask(text))


def test_the_parts_of_a_composite_glyph_are_kept_and_renumbered() -> None:
    whole = font(b"/F1")
    composite = next(
        c for c in "ČŠŽřěÅÄÖÜäöü" if (g := whole.glyph(c)) is not None and whole.components(g)
    )
    gid = whole.glyph(composite)
    assert gid is not None
    data, new = whole.subset({gid})
    part = TrueType.parse(data)
    for old in whole.components(gid):
        assert old in new
    assert part.components(new[gid]) == [new[p] for p in whole.components(gid)]


def test_the_same_text_gives_the_same_bytes() -> None:
    assert _sheet("W9 Ω") == _sheet("W9 Ω")
    diagram = load_blocks(FLATSAT / FILE_NAME)
    assert pdf(diagram, heading="Project x") == pdf(diagram, heading="Project x")


def test_the_fonts_add_little_to_a_pdf() -> None:
    """Only the glyphs that the text uses: far less than the two font files (830 kB)."""
    assert len(_sheet("W9")) - len(_png()) < 60_000


def test_the_widths_are_those_of_the_embedded_fonts() -> None:
    f = font(b"/F1")
    w = f.advance(f.glyph("W")) * 1000 / f.units
    assert text_width_pt("W", 10.0) == pytest.approx(w / 100)
    assert text_width_pt("Ω", 10.0) > 0
    # a character the fonts do not hold is as wide as the `?` printed for it
    assert text_width_pt("中", 10.0) == text_width_pt("?", 10.0)
