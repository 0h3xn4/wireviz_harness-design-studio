# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The pictures of `hds.block_outputs` (the block diagram PNG and PDF, the connection overview
PDF) draw every letter of a name, not an empty box (R217, PATHS-03 of the real-paths audit R216).

Before the fix they drew with Pillow's own font, which holds ASCII only: `Prüfgerät`, `ß`, `µA`,
`–`, `Č`, `Ω` came out as boxes on paper while the Workbench showed them. They draw with Inter now
(`PICTURE_FONT`, package data of hds, SIL OFL 1.1). The invisible text layer of those PDFs is
Inter too, embedded (VAL2-04; Helvetica before), so search and copy find `Č Ω`; a line with a
character that Inter does not hold carries its whole text as ActualText, so that search and copy
find it, not `?`.
"""

from __future__ import annotations

import ast
import re
import shutil
import subprocess
import zlib
from dataclasses import replace
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from hds.block_outputs import PICTURE_FONT, pdf, pdf_string, png
from hds.block_outputs.base import _font
from hds.blocks import FILE_NAME, load_blocks

ROOT = Path(__file__).resolve().parents[1]
FLATSAT = ROOT / "src" / "hds" / "examples" / "flatsat"
# letters that real names hold (German, French, Nordic, Czech, Polish, Greek, Cyrillic, units)
LETTERS = "ÄÖÜäöüß éèàçñøåÆ ČŠŽłŁřěΩ µ² –— ↔ € ЖДЯ"
NOT_A_LETTER = "\ue000"  # a private use point: no font has a glyph, so it shows the empty box


def _ink(text: str, size: float = 40.0) -> bytes:
    """The pixels of `text` drawn in the picture font."""
    image = Image.new("L", (int(size * 2), int(size * 2)), 255)
    ImageDraw.Draw(image).text((size / 2, size / 2), text, fill=0, font=_font(size))
    return image.tobytes()


def test_the_picture_font_is_the_bundled_inter() -> None:
    assert PICTURE_FONT == ROOT / "src" / "hds" / "fonts" / "Inter-Regular.ttf"
    assert PICTURE_FONT.read_bytes()[:4] == b"\x00\x01\x00\x00"
    assert _font(12.0).getname() == ("Inter", "Regular")


@pytest.mark.parametrize("letter", [c for c in LETTERS if not c.isspace()])
def test_every_letter_of_a_real_name_is_drawn_not_a_box(letter: str) -> None:
    """Fails before the fix: Pillow's font drew each of them as the same empty box."""
    box = _ink(NOT_A_LETTER)
    assert _ink(letter) != box, letter
    assert _ink(letter) != _ink("?"), letter


def test_the_block_png_draws_a_title_with_umlauts() -> None:
    diagram = load_blocks(FLATSAT / FILE_NAME)
    names = replace(diagram, title="Prüfgerät für Wärme – 5 µA")
    boxes = replace(diagram, title="Pr" + NOT_A_LETTER + "fger" + NOT_A_LETTER + "t")
    assert png(names) != png(boxes)


def _contents(data: bytes) -> bytes:
    out = []
    for m in re.finditer(rb"<< /Length (\d+) /Filter /FlateDecode >>\nstream\n", data):
        out.append(zlib.decompress(data[m.end() : m.end() + int(m[1])]))
    return b"\n".join(out)


def _utf16(text: str) -> bytes:
    return b"<FEFF" + text.encode("utf-16-be").hex().upper().encode() + b">"


def test_a_line_with_a_character_beyond_inter_carries_its_text_as_actualtext() -> None:
    diagram = replace(load_blocks(FLATSAT / FILE_NAME), title="Kabel Č Ω 中")
    content = _contents(pdf(diagram, heading="Project Prüfstand Č Ω"))
    # umlauts, Č and Ω are in the embedded font: written as they are, with no ActualText
    assert pdf_string("Project Prüfstand Č Ω")[:-1] in content  # the start of the title line
    assert content.count(b"/ActualText") == 1
    assert b"/Span << /ActualText " + _utf16("Kabel Č Ω 中") + b" >> BDC " in content
    assert pdf_string("Kabel Č Ω ?") + b" Tj EMC" in content
    # a page of ASCII names has no marked content: its bytes are as before
    plain = _contents(pdf(load_blocks(FLATSAT / FILE_NAME), heading="Project flatsat"))
    assert b"BDC" not in plain and b"/ActualText" not in plain


@pytest.mark.skipif(shutil.which("pdftotext") is None, reason="poppler (pdftotext) is missing")
def test_pdftotext_finds_the_letters_beyond_windows_1252(tmp_path: Path) -> None:
    diagram = replace(load_blocks(FLATSAT / FILE_NAME), title="Prüfgerät Kabel Č Ω")
    path = tmp_path / "blocks.pdf"
    path.write_bytes(pdf(diagram, heading="Project Prüfstand Kabelbäume Č Ω"))
    # UTF-8 by name: poppler on Windows writes Latin-1 by default
    data = subprocess.run(
        ["pdftotext", "-enc", "UTF-8", str(path), "-"], capture_output=True, check=True
    ).stdout
    text = data.decode("utf-8")
    assert "Prüfgerät Kabel Č Ω" in text
    assert "Project Prüfstand Kabelbäume Č Ω" in text


def test_the_overview_pdf_draws_with_the_picture_font_too() -> None:
    """The connection overview PDF paints its page with `drawing_page` and measures with
    `text_width`: both use `_font`, and nothing in it loads Pillow's own font."""
    for name in ("overview_pdf.py", "overview.py", "block_outputs"):
        path = ROOT / "src" / "hds" / name
        for file in [path] if path.is_file() else sorted(path.glob("*.py")):
            tree = ast.parse(file.read_text(encoding="utf-8"))
            calls = {
                n.func.attr
                for n in ast.walk(tree)
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
            }
            assert "load_default" not in calls, file
