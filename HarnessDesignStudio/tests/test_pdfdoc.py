# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
# mypy: disable-error-code="no-untyped-def"
"""The flowing-document PDF writer (`core/outputs/pdfdoc.py`) and the font reader (`ttf.py`), 5.3.0:
equal input gives equal bytes, the structure is valid, the text can be read back (also non-Latin
characters), the header row of a table repeats after a page break, the contents give the right
pages, the outline is there, pictures and drawings are placed."""

import re
import struct
import zlib
from pathlib import Path

import pytest

from harness_design_studio.core.outputs import pdfdoc, ttf
from harness_design_studio.core.outputs.canvas import Line, Rect, Sheet, Text
from harness_design_studio.core.outputs.pdfdoc import (
    BulletList,
    Code,
    Document,
    DocumentInfo,
    Figure,
    ListItem,
    Note,
    PageBreak,
    Para,
    Run,
    Table,
    Toc,
)
from harness_design_studio.core.outputs.verify_icd import pdf_problems
from tests.pdf_support import link_targets, outline_titles, page_texts, pdftotext, read

UNICODE = "Ω → ≤ ± µ °"


def _png(width: int, height: int, rgba: bool) -> bytes:
    channels = 4 if rgba else 3
    rows = b"".join(
        b"\0"
        + bytes(v for x in range(width) for v in (x * 40 % 256, y * 60 % 256, 90, 128)[:channels])
        for y in range(height)
    )

    def chunk(kind: bytes, body: bytes) -> bytes:
        return (
            struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
        )

    head = struct.pack(">IIBBBBB", width, height, 8, 6 if rgba else 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", head)
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )


def sample(rows: int = 120) -> Document:
    doc = Document(
        DocumentInfo(
            title="Test document",
            number="DOC-001",
            issue="1",
            subject="harness-design-studio 0.0.0 model 0123456789ab",
            footer="harness-design-studio 0.0.0 model 0123456789ab",
        )
    )
    doc.add(PageBreak("cover"), Para.of("A cover", "bold", size=24), Para.of(UNICODE))
    doc.add(PageBreak(), Toc())
    doc.add(PageBreak())
    doc.heading(1, "Introduction", anchor="intro")
    doc.add(
        Para(
            [
                Run("Plain, "),
                Run("bold", "bold"),
                Run(", italic, ", "italic"),
                Run("mono", "mono"),
                Run(" and a link to the table", link="#sec-tables"),
                Run(" and a web link", link="https://example.org/a b"),
            ]
        )
    )
    doc.heading(2, "A list")
    doc.add(
        BulletList(
            [ListItem("One"), ListItem("Two", BulletList([ListItem("Two A")], ordered=True))]
        )
    )
    doc.add(Note("open", "Open item", ["A note."]), Code("harness-design-studio icd DIR"))
    doc.heading(1, "Tables", anchor="sec-tables")
    body = [[str(i), f"SIG_{i}", "a cell with words that wrap " * 2] for i in range(1, rows + 1)]
    doc.add(Table(["Pin", "Signal", "Words"], body, mono=frozenset({0})))
    sheet = Sheet(
        100.0, 50.0, [Rect(2, 2, 96, 46), Line(5, 5, 95, 45), Text(10, 20, "J01 Ω", bold=True)]
    )
    doc.add(
        Figure(sheet=sheet, caption="A drawing."),
        Figure(png=_png(8, 4, True), caption="A picture."),
    )
    doc.heading(1, "Interface types", annex=True)
    doc.heading(2, "CAN")
    doc.add(Para.of("The end."))
    return doc


@pytest.fixture(scope="module")
def built() -> tuple[Document, bytes]:
    doc = sample()
    return doc, doc.build()


def test_equal_input_gives_equal_bytes(built) -> None:
    _doc, data = built
    assert sample().build() == data
    assert b"CreationDate" not in data and b"ModDate" not in data


def test_the_structure_is_valid(built) -> None:
    _doc, data = built
    assert pdf_problems(data) == []
    assert data.startswith(b"%PDF-1.7\n")
    pdf = read(data)
    assert len(pdf.pages) == built[0].page_count > 3
    assert b"/Subject (harness-design-studio 0.0.0 model 0123456789ab)" in data  # the stamp


def test_a_damaged_file_is_found() -> None:
    data = sample(5).build()
    assert pdf_problems(data[:-20]) != []
    assert pdf_problems(b"x" + data) != []
    moved = data.replace(b"\n3 0 obj\n", b"\n9 0 obj\n", 1)  # the same length, another number
    assert any("object" in p for p in pdf_problems(moved))


def test_the_text_reads_back_with_every_character(built) -> None:
    _doc, data = built
    texts = page_texts(data)
    whole = " ".join(texts)
    assert UNICODE in texts[0]
    for word in (
        "Introduction",
        "Plain,",
        "bold",
        "mono",
        "SIG_120",
        "J01 Ω",
        "Annex A",
        "Page 1 of",
    ):
        assert word in whole, word
    assert "�" not in whole


def test_pdftotext_reads_it_too(built, tmp_path: Path) -> None:
    _doc, data = built
    text = pdftotext(data, tmp_path)
    if text is None:
        pytest.skip("pdftotext is not installed")
    # (poppler drops the spaces of a line of symbols alone; each character is there)
    assert (
        all(ch in text for ch in UNICODE.split()) and "SIG_120" in text and "Test document" in text
    )


def test_the_header_row_repeats_on_every_page_of_the_table(built) -> None:
    doc, data = built
    texts = page_texts(data)
    pages = [t for t in texts if "SIG_" in t]
    assert len(pages) >= 3
    for t in pages:
        assert re.search(r"Pin Signal Words", t), t[:200]


def test_the_contents_give_the_pages_of_the_headings(built) -> None:
    _doc, data = built
    texts = page_texts(data)
    toc = texts[1]
    for title, anchor_word in (("Introduction", "Plain,"), ("Tables", "SIG_1 ")):
        m = re.search(re.escape(title) + r" (\d+)", toc)
        assert m, (title, toc)
        page = int(m.group(1))
        assert anchor_word in texts[page - 1], (title, page)
    assert "Annex A" in toc


def test_the_outline_and_the_links(built) -> None:
    _doc, data = built
    titles = outline_titles(data)
    assert titles[:3] == ["1  Introduction", "1.1  A list", "2  Tables"]
    assert "Annex A  Interface types" in titles and "A.1  CAN" in titles
    assert b"/PageMode /UseOutlines" in data
    internal, web = link_targets(data)
    assert internal >= 5  # the contents and the link of the text
    assert web == ["https://example.org/a%20b"]


def test_the_fonts_are_embedded_subsets_with_a_unicode_map(built) -> None:
    _doc, data = built
    pdf = read(data)
    names = re.findall(rb"/BaseFont /([A-Z]{6})\+([\w-]+)", data)
    assert {n.decode() for _t, n in names} >= {
        "Inter-Regular",
        "Inter-SemiBold",
        "JetBrainsMono-Regular",
    }
    for n in pdf.of_type("FontDescriptor"):
        file_obj = pdf.ref(n, "FontFile2")
        assert file_obj is not None
        sub = ttf.parse("subset", pdf.streams[file_obj])
        assert sub.num_glyphs > 100  # the glyph numbers of the whole font are kept
        full = (
            ttf.load("Inter-Regular")
            if sub.num_glyphs == ttf.load("Inter-Regular").num_glyphs
            else None
        )
        if full is not None:
            assert len(pdf.streams[file_obj]) < len(full.data) / 4  # the unused outlines are gone


def test_the_subset_keeps_the_parts_of_a_composite_glyph() -> None:
    font = ttf.load("Inter-Regular")
    gid = font.glyph(ord("é"))
    parts = font.components(gid)
    assert parts  # é is made of e and the accent
    keep = font.closure({gid})
    assert set(parts) <= keep and 0 in keep
    sub = ttf.parse("subset", font.subset({gid}))
    assert sub.components(gid) == parts
    assert sub.subset({gid}) == sub.subset({gid})  # the same glyphs, the same bytes


def test_the_slanted_face_is_the_regular_font_sheared(built) -> None:
    _doc, data = built
    pdf = read(data)
    content = b"".join(pdf.streams[pdf.ref(p, "Contents") or 0] for p in pdf.pages)
    assert re.search(rb"/F1 [\d.]+ Tf 1 0 0\.2 1 ", content)  # italic: Inter Regular with a shear


def test_a_png_with_alpha_gets_a_soft_mask_and_a_plain_one_keeps_its_stream() -> None:
    rgba = pdfdoc.png_image(_png(3, 2, True))
    assert rgba.mask is not None and "/DeviceRGB" in rgba.entries
    assert zlib.decompress(rgba.mask) == bytes([128] * 6)
    plain = pdfdoc.png_image(_png(3, 2, False))
    assert plain.mask is None and "/Predictor 15" in plain.entries
    with pytest.raises(pdfdoc.ImageError):
        pdfdoc.png_image(b"not a png")


def test_a_word_made_of_several_runs_does_not_break_inside() -> None:
    fonts = pdfdoc.Fonts()
    runs = [Run("a b c d e f ("), Run("logical/file.json", "mono"), Run(").")]
    word = fonts.width("regular", "(", 9) + fonts.width("mono", "logical/file.json", 9)
    width = word + fonts.width("regular", ").", 9) + 2
    lines = pdfdoc.wrap(fonts, runs, width, 9, "#000000")
    texts = ["".join(f.text for f in ln.frags) for ln in lines]
    assert texts[-1] == "(logical/file.json)."


def test_a_long_word_is_cut_to_fit() -> None:
    fonts = pdfdoc.Fonts()
    lines = pdfdoc.wrap(fonts, [Run("X" * 80)], 60.0, 9, "#000000")
    assert len(lines) > 2 and all(ln.width <= 60.0 + 1e-6 for ln in lines)


def _cmap_with(font: ttf.TrueTypeFont, keep: tuple[int, int]) -> bytes:
    """The character map of a font with one of its subtables only."""
    raw = font.table("cmap")
    (count,) = struct.unpack(">H", raw[2:4])
    for i in range(count):
        pid, eid, off = struct.unpack(">HHI", raw[4 + 8 * i : 12 + 8 * i])
        if (pid, eid) == keep:
            return struct.pack(">HHHHI", 0, 1, pid, eid, 12) + raw[off:]
    raise AssertionError(keep)


def test_the_basic_plane_map_reads_as_the_full_one() -> None:
    font = ttf.load("Inter-Regular")
    basic = ttf._cmap(_cmap_with(font, (3, 1)))
    assert basic and all(font.cmap[cp] == gid for cp, gid in basic.items())
    assert {cp for cp in font.cmap if cp < 0x10000} == set(basic)


def test_files_that_are_no_font_are_refused() -> None:
    with pytest.raises(ttf.FontError):
        ttf.parse("x", b"not a font at all")
    with pytest.raises(ttf.FontError):
        ttf.load("No-Such-Font")
    font = ttf.load("JetBrainsMono-Regular")
    assert font.fixed_pitch and font.width("ABC", 10) == pytest.approx(18.0)


def _chunk(kind: bytes, body: bytes) -> bytes:
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))


def test_a_palette_png_with_transparency_and_the_pngs_that_are_refused() -> None:
    head = struct.pack(">IIBBBBB", 2, 1, 8, 3, 0, 0, 0)
    rows = zlib.compress(b"\x00\x00\x01")
    data = (
        b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", head) + _chunk(b"PLTE", b"\xff\x00\x00\x00\x00\xff")
        + _chunk(b"tRNS", b"\x00") + _chunk(b"IDAT", rows) + _chunk(b"IEND", b"")
    )  # fmt: skip
    img = pdfdoc.png_image(data)
    assert "/Indexed" in img.entries and img.mask is not None
    assert zlib.decompress(img.mask) == b"\x00\xff"
    interlaced = data.replace(_chunk(b"IHDR", head), _chunk(b"IHDR", head[:-1] + b"\x01"))
    with pytest.raises(pdfdoc.ImageError, match="interlaced"):
        pdfdoc.png_image(interlaced)
    deep = struct.pack(">IIBBBBB", 1, 1, 16, 6, 0, 0, 0)
    with pytest.raises(pdfdoc.ImageError, match="8 bits"):
        pdfdoc.png_image(
            b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", deep) + _chunk(b"IDAT", zlib.compress(b"\0" * 9))
        )
    with pytest.raises(pdfdoc.ImageError):
        pdfdoc.png_image(b"\x89PNG\r\n\x1a\n" + _chunk(b"IEND", b""))


def test_every_row_filter_of_a_png_is_undone() -> None:
    # two pixels of RGB, rows with the filters None, Sub, Up, Average and Paeth
    raw = bytes([10, 20, 30, 40, 50, 60])
    rows = [bytes([f]) + raw for f in range(5)]
    out = pdfdoc._unfilter(b"".join(rows), 2, 5, 3, 6)
    assert out[:6] == raw  # filter 0
    assert out[6:12] == bytes([10, 20, 30, 50, 70, 90])  # Sub adds the pixel on the left
    with pytest.raises(pdfdoc.ImageError):
        pdfdoc._unfilter(bytes([9]) + raw, 2, 1, 3, 6)


def test_the_check_of_the_structure_names_each_fault() -> None:
    data = sample(3).build()
    assert pdf_problems(b"not a pdf") == ["it does not start with a PDF header"]
    no_eof = data.replace(b"%%EOF", b"%%EOX")
    assert "it does not end with %%EOF" in pdf_problems(no_eof)
    at = data.rindex(b"startxref\n") + len(b"startxref\n")
    wrong = data[:at] + b"1" + data[at + 1 :]
    assert pdf_problems(wrong) != []
    assert pdf_problems(data.replace(b"/Root", b"/Rooo")) == ["the trailer names no catalog"]
