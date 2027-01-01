# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The fonts of the text of the PDFs that Harness Design Studio writes, embedded in each PDF
(VAL2-04): Inter Regular (/F1) and Inter SemiBold (/F2), the fonts that the package ships
(`src/hds/fonts/`, SIL Open Font License 1.1) and that the pictures already draw with. Each PDF
holds only the glyphs that its text uses (a subset, `hds.truetype`), so it prints the same on any
computer and Ω, Č or µ print as they are. Standard library only: the PDF of the block diagram
(`hds.block_outputs`) and the title frame of the PDF for print (`hds.print_sheet`,
`hds.harness_pdf`) measure and write their text with it.

    text_width_pt("W201", 9.0)   # the width in points
    pdf_hex("0.1 Ω")             # the text as a PDF string for the embedded fonts

A text is written in the characters' code points (CID = Unicode, Identity-H); a map from code
point to glyph in the PDF (CIDToGIDMap) finds the glyph of each. A character that neither font
holds is written as `?` (`unprintable`). The same text always gives the same bytes."""

from __future__ import annotations

import hashlib
import re
import zlib
from collections.abc import Iterable
from functools import cache
from pathlib import Path

from hds.truetype import TrueType

FONTS = Path(__file__).resolve().parent / "fonts"
#: the font of each font resource of a PDF page: /F1 the text, /F2 the bold text
FONT_FILES = {b"/F1": FONTS / "Inter-Regular.ttf", b"/F2": FONTS / "Inter-SemiBold.ttf"}
REPLACEMENT = "?"  # written for a character that the fonts do not hold
_LAST_CID = 0xFFFF  # a code point above the Basic Multilingual Plane has no CID here
_TEXT_SHOWN = re.compile(rb"(/F[12]) [0-9.]+ Tf|<([0-9A-F]*)> Tj")


@cache
def font(resource: bytes) -> TrueType:
    """The font of the resource /F1 or /F2."""
    return TrueType.read(FONT_FILES[resource])


@cache
def _widths(resource: bytes) -> dict[str, float]:
    """The advance width of each character of the font in 1/1000 of the font size."""
    f = font(resource)
    scale = 1000 / f.units
    return {chr(c): f.advance(g) * scale for c, g in f.cmap.items() if c <= _LAST_CID}


def _resource(bold: bool) -> bytes:
    return b"/F2" if bold else b"/F1"


def holds(char: str) -> bool:
    """Whether both fonts hold `char`."""
    return all(char in _widths(r) for r in FONT_FILES)


def unprintable(text: str) -> str:
    """The characters of `text` (line breaks and tabs aside) that the fonts do not hold,
    each once: they are written as `?`."""
    out: list[str] = []
    for c in text:
        if c not in "\r\n\t" and not holds(c) and c not in out:
            out.append(c)
    return "".join(out)


def printable(text: str) -> str:
    """`text` as the PDF writes it: on one line (a line break or a tab is a space), a character
    that the fonts do not hold as `?`."""
    if "\n" in text or "\r" in text:
        text = " ".join(text.splitlines())
    text = text.replace("\t", " ")
    return "".join(c if holds(c) else REPLACEMENT for c in text)


def text_width_pt(text: str, size_pt: float, bold: bool = False) -> float:
    """The width of `text` in points, set in Inter (or Inter SemiBold) at `size_pt`, as the
    PDF prints it (a character the fonts do not hold is as wide as `?`)."""
    widths = _widths(_resource(bold))
    other = widths[REPLACEMENT]
    return sum(widths.get(c, other) for c in text) * size_pt / 1000


def pdf_hex(text: str) -> bytes:
    """`text` (`printable`) as a PDF hex string of two bytes a character (its code point), for
    the embedded fonts /F1 and /F2."""
    return b"<" + printable(text).encode("utf-16-be").hex().upper().encode() + b">"


def used_chars(contents: Iterable[bytes]) -> dict[bytes, set[int]]:
    """The code points that the content streams `contents` show in each font resource (/F1,
    /F2): the text of each `<...> Tj` in the font of the `Tf` before it."""
    used: dict[bytes, set[int]] = {}
    for content in contents:
        current = b"/F1"
        for m in _TEXT_SHOWN.finditer(content):
            if m.group(1):
                current = m.group(1)
            else:
                data = bytes.fromhex(m.group(2).decode())
                used.setdefault(current, set()).update(
                    int.from_bytes(data[i : i + 2], "big") for i in range(0, len(data) - 1, 2)
                )
    return used


def _tag(name: str, codes: Iterable[int]) -> str:
    """The six capital letters before the name of a subset font (`ABCDEF+Inter-Regular`), the
    same for the same glyphs (the PDF stays the same for the same text)."""
    digest = hashlib.sha256((name + "," + ",".join(map(str, sorted(codes)))).encode()).digest()
    return "".join(chr(65 + b % 26) for b in digest[:6])


def _stream(data: bytes, extra: str = "") -> bytes:
    packed = zlib.compress(data, 6)
    head = f"<< /Length {len(packed)} /Filter /FlateDecode{extra} >>"
    return head.encode() + b"\nstream\n" + packed + b"\nendstream"


def _to_unicode(codes: list[int]) -> bytes:
    """The ToUnicode CMap: each CID is the character of its code point."""
    lines = [
        "/CIDInit /ProcSet findresource begin",
        "12 dict begin",
        "begincmap",
        "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def",
        "/CMapName /Adobe-Identity-UCS def",
        "/CMapType 2 def",
        "1 begincodespacerange",
        "<0000> <FFFF>",
        "endcodespacerange",
    ]
    for start in range(0, len(codes), 100):
        block = codes[start : start + 100]
        lines.append(f"{len(block)} beginbfchar")
        lines += [f"<{c:04X}> <{c:04X}>" for c in block]
        lines.append("endbfchar")
    lines += ["endcmap", "CMapName currentdict /CMap defineresource pop", "end", "end"]
    return ("\n".join(lines) + "\n").encode()


def font_objects(resource: bytes, codes: Iterable[int], first: int) -> list[bytes]:
    """The six PDF objects of the font of `resource` (/F1 or /F2) that shows the code points
    `codes`, numbered from `first`: the font (Type0, Identity-H; the object that the page's
    resources name), its CIDFont, its descriptor, the subset font file, the ToUnicode CMap and
    the CIDToGIDMap."""
    f = font(resource)
    cmap = f.cmap
    shown = sorted({c for c in codes if c <= _LAST_CID and c in cmap} | {32})
    name = f"{_tag(f.postscript_name, shown)}+{f.postscript_name}"
    scale = 1000 / f.units
    gids = {c: cmap[c] for c in shown}
    widths = " ".join(f"{c} [{_num(f.advance(gids[c]) * scale)}]" for c in shown)
    data, new = f.subset(set(gids.values()))
    to_gid = bytearray(2 * (shown[-1] + 1))
    for c, g in gids.items():
        to_gid[2 * c : 2 * c + 2] = new[g].to_bytes(2, "big")
    x0, y0, x1, y1 = (round(v * scale) for v in f.bbox)
    return [
        f"<< /Type /Font /Subtype /Type0 /BaseFont /{name} /Encoding /Identity-H "
        f"/DescendantFonts [{first + 1} 0 R] /ToUnicode {first + 4} 0 R >>".encode(),
        f"<< /Type /Font /Subtype /CIDFontType2 /BaseFont /{name} "
        f"/CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> "
        f"/FontDescriptor {first + 2} 0 R /DW 0 /W [{widths}] "
        f"/CIDToGIDMap {first + 5} 0 R >>".encode(),
        f"<< /Type /FontDescriptor /FontName /{name} /Flags 4 /FontBBox [{x0} {y0} {x1} {y1}] "
        f"/ItalicAngle 0 /Ascent {round(f.ascent * scale)} /Descent {round(f.descent * scale)} "
        f"/CapHeight {round(f.cap_height * scale)} /StemV 80 "
        f"/FontFile2 {first + 3} 0 R >>".encode(),
        _stream(data, f" /Length1 {len(data)}"),
        _stream(_to_unicode(shown)),
        _stream(bytes(to_gid)),
    ]


def _num(v: float) -> str:
    """A number for a PDF: at most two decimals, no trailing zeros."""
    text = f"{v:.2f}".rstrip("0").rstrip(".")
    return text or "0"


__all__ = [
    "FONTS",
    "FONT_FILES",
    "font_objects",
    "holds",
    "pdf_hex",
    "printable",
    "text_width_pt",
    "unprintable",
    "used_chars",
]
