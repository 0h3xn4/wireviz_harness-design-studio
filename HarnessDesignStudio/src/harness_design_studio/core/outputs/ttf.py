# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A small reader of TrueType fonts for the PDF documents (`pdfdoc.py`): the metrics, the character
map and a subset that keeps only the glyphs a document uses.

Only the standard library. It reads the bundled fonts (Inter, JetBrains Mono; SIL OFL 1.1, in
`resources/fonts/`), which have TrueType outlines (`glyf`), and nothing else is promised.

    font = load("Inter-Regular")
    gid = font.glyph(ord("Ω"))                 # 0 when the font has no such character
    width = font.advance(gid)                  # in font units (`font.units_per_em` to the em)
    data = font.subset({0, gid})               # a TrueType file with only these glyphs drawn

The subset keeps every glyph number (so a document can use the glyph numbers of the full font,
Identity mapping), empties the outlines of the glyphs it does not need, keeps the parts of a
composite glyph, and drops the tables a PDF reader does not read (the layout tables, the names, the
character map). The same glyphs give the same bytes: nothing depends on a clock or on the order in
which the glyphs were asked for.
"""

from __future__ import annotations

import functools
import struct
from collections.abc import Iterable
from dataclasses import dataclass, field

from harness_design_studio.resources import fonts_path

# the tables a PDF reader needs from an embedded TrueType font (ISO 32000-1, 9.9), in tag order
KEEP_TABLES = (
    "OS/2",
    "cvt ",
    "fpgm",
    "glyf",
    "head",
    "hhea",
    "hmtx",
    "loca",
    "maxp",
    "post",
    "prep",
)

# composite glyph flags (OpenType `glyf`)
_ARG_WORDS = 0x0001
_HAVE_SCALE = 0x0008
_MORE = 0x0020
_XY_SCALE = 0x0040
_TWO_BY_TWO = 0x0080


class FontError(ValueError):
    """The font file is not a TrueType font this reader can use."""


@dataclass
class TrueTypeFont:
    """The parts of a TrueType font that a PDF writer needs."""

    name: str  # the file stem, `Inter-Regular`
    data: bytes
    tables: dict[str, tuple[int, int]]  # tag -> (offset, length)
    units_per_em: int = 1000
    ascent: int = 0
    descent: int = 0
    cap_height: int = 0
    bbox: tuple[int, int, int, int] = (0, 0, 0, 0)
    italic_angle: float = 0.0
    fixed_pitch: bool = False
    weight: int = 400
    ps_name: str = ""
    num_glyphs: int = 0
    long_loca: bool = False
    advances: list[int] = field(default_factory=list)
    cmap: dict[int, int] = field(default_factory=dict)

    # ---- reading -------------------------------------------------------------------------------

    def table(self, tag: str) -> bytes:
        off, length = self.tables[tag]
        return self.data[off : off + length]

    def glyph(self, codepoint: int) -> int:
        """The glyph number of a character, 0 (the missing glyph) when the font has none."""
        return self.cmap.get(codepoint, 0)

    def has(self, codepoint: int) -> bool:
        return codepoint in self.cmap

    def advance(self, gid: int) -> int:
        if not self.advances:
            return 0
        return self.advances[gid] if gid < len(self.advances) else self.advances[-1]

    def width(self, text: str, size: float) -> float:
        """The advance width of `text` at `size` (same unit as the size), without kerning."""
        total = sum(self.advance(self.glyph(ord(ch))) for ch in text)
        return total * size / self.units_per_em

    # ---- the subset ----------------------------------------------------------------------------

    def _loca(self) -> list[int]:
        raw = self.table("loca")
        n = self.num_glyphs + 1
        if self.long_loca:
            return list(struct.unpack(f">{n}I", raw[: 4 * n]))
        return [v * 2 for v in struct.unpack(f">{n}H", raw[: 2 * n])]

    def components(self, gid: int) -> list[int]:
        """The glyphs a composite glyph is made of (none for a simple glyph)."""
        loca = self._loca()
        glyf = self.table("glyf")
        start, end = loca[gid], loca[gid + 1]
        if end - start < 10:
            return []
        (contours,) = struct.unpack(">h", glyf[start : start + 2])
        if contours >= 0:
            return []
        out: list[int] = []
        pos = start + 10
        while True:
            flags, sub = struct.unpack(">HH", glyf[pos : pos + 4])
            out.append(sub)
            pos += 4 + (4 if flags & _ARG_WORDS else 2)
            if flags & _HAVE_SCALE:
                pos += 2
            elif flags & _XY_SCALE:
                pos += 4
            elif flags & _TWO_BY_TWO:
                pos += 8
            if not flags & _MORE:
                return out

    def closure(self, gids: Iterable[int]) -> set[int]:
        """The glyphs and every glyph their composites are made of, with glyph 0."""
        todo = [0, *gids]
        seen: set[int] = set()
        while todo:
            g = todo.pop()
            if g in seen or not 0 <= g < self.num_glyphs:
                continue
            seen.add(g)
            todo.extend(self.components(g))
        return seen

    def subset(self, gids: Iterable[int]) -> bytes:
        """A TrueType file with the outlines of `gids` (and of what they are made of) and every
        other glyph empty; the glyph numbers stay those of the full font."""
        keep = self.closure(gids)
        loca = self._loca()
        glyf = self.table("glyf")
        new_glyf = bytearray()
        offsets = [0]
        for g in range(self.num_glyphs):
            if g in keep:
                new_glyf += glyf[loca[g] : loca[g + 1]]
                if len(new_glyf) % 4:
                    new_glyf += b"\0" * (4 - len(new_glyf) % 4)
            offsets.append(len(new_glyf))
        new_loca = struct.pack(f">{len(offsets)}I", *offsets)
        head = bytearray(self.table("head"))
        head[8:12] = b"\0\0\0\0"  # checkSumAdjustment, set below
        head[50:52] = struct.pack(">h", 1)  # indexToLocFormat: long offsets
        tables: dict[str, bytes] = {}
        for tag in KEEP_TABLES:
            if tag not in self.tables:
                continue
            if tag == "glyf":
                tables[tag] = bytes(new_glyf)
            elif tag == "loca":
                tables[tag] = new_loca
            elif tag == "head":
                tables[tag] = bytes(head)
            elif tag == "post":  # version 3: no glyph names (they are not needed)
                tables[tag] = b"\x00\x03\x00\x00" + self.table("post")[4:32]
            else:
                tables[tag] = self.table(tag)
        out = _sfnt(tables)
        adjust = (0xB1B0AFBA - _checksum(out)) & 0xFFFFFFFF
        pos = _table_offset(out, "head") + 8
        return out[:pos] + struct.pack(">I", adjust) + out[pos + 4 :]


def _checksum(data: bytes) -> int:
    padded = data + b"\0" * (-len(data) % 4)
    return int(sum(struct.unpack(f">{len(padded) // 4}I", padded))) & 0xFFFFFFFF


def _table_offset(font: bytes, tag: str) -> int:
    (n,) = struct.unpack(">H", font[4:6])
    for i in range(n):
        rec = font[12 + 16 * i : 28 + 16 * i]
        if rec[:4].decode("latin-1") == tag:
            return int(struct.unpack(">I", rec[8:12])[0])
    raise FontError(f"no table {tag}")


def _sfnt(tables: dict[str, bytes]) -> bytes:
    """A font file from its tables (tags sorted, each table on a four-byte boundary)."""
    tags = sorted(tables)
    n = len(tags)
    power = 1
    while power * 2 <= n:
        power *= 2
    search = power * 16
    head = struct.pack(">IHHHH", 0x00010000, n, search, power.bit_length() - 1, n * 16 - search)
    directory = bytearray()
    body = bytearray()
    offset = 12 + 16 * n
    for tag in tags:
        data = tables[tag]
        directory += tag.encode("latin-1") + struct.pack(
            ">III", _checksum(data), offset + len(body), len(data)
        )
        body += data + b"\0" * (-len(data) % 4)
    return head + bytes(directory) + bytes(body)


def parse(name: str, data: bytes) -> TrueTypeFont:
    """Read a TrueType font file. `FontError` for a file that is not one this reader can use."""
    if len(data) < 12 or data[:4] not in (b"\x00\x01\x00\x00", b"true"):
        raise FontError(f"{name} is not a TrueType font with glyf outlines")
    (n,) = struct.unpack(">H", data[4:6])
    tables: dict[str, tuple[int, int]] = {}
    for i in range(n):
        rec = data[12 + 16 * i : 28 + 16 * i]
        tag = rec[:4].decode("latin-1")
        _check, off, length = struct.unpack(">III", rec[4:16])
        if off + length > len(data):
            raise FontError(f"{name}: the table {tag} lies outside the file")
        tables[tag] = (off, length)
    for tag in ("head", "hhea", "hmtx", "maxp", "loca", "glyf"):
        if tag not in tables:
            raise FontError(f"{name} has no table {tag}")
    font = TrueTypeFont(name, data, tables)
    head = font.table("head")
    font.units_per_em = struct.unpack(">H", head[18:20])[0]
    font.bbox = struct.unpack(">hhhh", head[36:44])
    font.long_loca = struct.unpack(">h", head[50:52])[0] == 1
    font.num_glyphs = struct.unpack(">H", font.table("maxp")[4:6])[0]
    hhea = font.table("hhea")
    font.ascent, font.descent = struct.unpack(">hh", hhea[4:8])
    (n_metrics,) = struct.unpack(">H", hhea[34:36])
    hmtx = font.table("hmtx")
    advances = [struct.unpack(">H", hmtx[4 * i : 4 * i + 2])[0] for i in range(n_metrics)]
    font.advances = advances + [advances[-1]] * (font.num_glyphs - n_metrics)
    if "OS/2" in tables:
        os2 = font.table("OS/2")
        font.weight = struct.unpack(">H", os2[4:6])[0]
        if len(os2) >= 90:
            font.cap_height = struct.unpack(">h", os2[88:90])[0]
        typo_asc, typo_desc = struct.unpack(">hh", os2[68:72])
        font.ascent, font.descent = typo_asc or font.ascent, typo_desc or font.descent
    if not font.cap_height:
        font.cap_height = round(font.ascent * 0.7)
    if "post" in tables:
        post = font.table("post")
        whole, frac = struct.unpack(">hH", post[4:8])
        font.italic_angle = whole + frac / 65536
        font.fixed_pitch = struct.unpack(">I", post[12:16])[0] != 0
    font.ps_name = _ps_name(font) or name.replace(" ", "")
    font.cmap = _cmap(font.table("cmap")) if "cmap" in tables else {}  # (a subset has none)
    return font


def _ps_name(font: TrueTypeFont) -> str:
    if "name" not in font.tables:
        return ""
    raw = font.table("name")
    count, string_off = struct.unpack(">HH", raw[2:6])
    for i in range(count):
        pid, eid, _lang, nid, length, off = struct.unpack(">HHHHHH", raw[6 + 12 * i : 18 + 12 * i])
        if nid != 6:
            continue
        text = raw[string_off + off : string_off + off + length]
        value = text.decode("utf-16-be") if pid in (0, 3) else text.decode("latin-1")
        clean = "".join(ch for ch in value if ch.isascii() and ch.isalnum() or ch == "-")
        if clean and eid in (0, 1, 3, 4, 10):
            return clean
    return ""


def _cmap(raw: bytes) -> dict[int, int]:
    """The character map: Unicode (full, format 12) where the font has it, else the basic plane
    (format 4)."""
    (count,) = struct.unpack(">H", raw[2:4])
    subtables: dict[tuple[int, int], int] = {}
    for i in range(count):
        pid, eid, off = struct.unpack(">HHI", raw[4 + 8 * i : 12 + 8 * i])
        subtables[(pid, eid)] = off
    for key in ((3, 10), (0, 4), (0, 6), (3, 1), (0, 3), (0, 1), (0, 0)):
        if key not in subtables:
            continue
        off = subtables[key]
        (fmt,) = struct.unpack(">H", raw[off : off + 2])
        if fmt == 12:
            return _cmap12(raw, off)
        if fmt == 4:
            return _cmap4(raw, off)
    raise FontError("the font has no Unicode character map of format 4 or 12")


def _cmap12(raw: bytes, off: int) -> dict[int, int]:
    (groups,) = struct.unpack(">I", raw[off + 12 : off + 16])
    out: dict[int, int] = {}
    for i in range(groups):
        start, end, gid = struct.unpack(">III", raw[off + 16 + 12 * i : off + 28 + 12 * i])
        for cp in range(start, end + 1):
            out[cp] = gid + cp - start
    return out


def _cmap4(raw: bytes, off: int) -> dict[int, int]:
    (seg2,) = struct.unpack(">H", raw[off + 6 : off + 8])
    segs = seg2 // 2
    ends = struct.unpack(f">{segs}H", raw[off + 14 : off + 14 + seg2])
    base = off + 16 + seg2
    starts = struct.unpack(f">{segs}H", raw[base : base + seg2])
    deltas = struct.unpack(f">{segs}h", raw[base + seg2 : base + 2 * seg2])
    range_pos = base + 2 * seg2
    ranges = struct.unpack(f">{segs}H", raw[range_pos : range_pos + seg2])
    out: dict[int, int] = {}
    for i in range(segs):
        for cp in range(starts[i], ends[i] + 1):
            if cp == 0xFFFF:
                continue
            if ranges[i] == 0:
                gid = (cp + deltas[i]) & 0xFFFF
            else:
                at = range_pos + 2 * i + ranges[i] + 2 * (cp - starts[i])
                (gid,) = struct.unpack(">H", raw[at : at + 2])
                if gid:
                    gid = (gid + deltas[i]) & 0xFFFF
            if gid:
                out[cp] = gid
    return out


@functools.cache
def load(name: str) -> TrueTypeFont:
    """A bundled font by its file stem (`Inter-Regular`, `JetBrainsMono-Regular`)."""
    folder = fonts_path()
    if folder is None or not (folder / f"{name}.ttf").is_file():
        raise FontError(f"the bundled font {name} is missing")
    return parse(name, (folder / f"{name}.ttf").read_bytes())


__all__ = ["FontError", "TrueTypeFont", "load", "parse"]
