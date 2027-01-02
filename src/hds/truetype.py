# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A TrueType font read and cut down to the glyphs that a document uses (a subset), for the
fonts that the PDFs of Harness Design Studio embed (`hds.pdf_fonts`, VAL2-04). Standard library
only: the font files are those that the package ships (`src/hds/fonts/`), nothing is fetched.

    font = TrueType.read(path)
    font.glyph("Ω")                 # its glyph number, None when the font has none
    font.advance(font.glyph("Ω"))   # its width in font units (`font.units` per em)
    data, new = font.subset({3, 7})  # a font file that holds only these glyphs (and .notdef),
                                     # and the new number of each glyph (new[7] == 2)

The subset numbers its glyphs anew, in the order of the whole font (.notdef stays 0), and says
which new number each glyph has, so that a PDF maps its characters to them. It keeps the tables
that a TrueType font in a PDF needs (glyf, loca, head, hhea, hmtx, maxp, cvt, fpgm, prep) and a
small cmap, OS/2, name and post (version 3, with no glyph names); the tables of layout (GSUB,
GPOS, GDEF) and the rest are left out. The same
font and glyphs always give the same bytes."""

from __future__ import annotations

import struct
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

# the flags of a component of a composite glyph (the `glyf` table)
_ARG_WORDS = 0x0001
_HAS_SCALE = 0x0008
_MORE = 0x0020
_XY_SCALE = 0x0040
_TWO_BY_TWO = 0x0080


class FontError(ValueError):
    """The file is not a TrueType font that this module can read."""


def _checksum(data: bytes) -> int:
    padded = data + b"\0" * (-len(data) % 4)
    return int(sum(struct.unpack(f">{len(padded) // 4}I", padded))) & 0xFFFFFFFF


@dataclass(frozen=True)
class TrueType:
    """A TrueType font (glyph outlines in `glyf`) read from its file."""

    data: bytes
    tables: dict[bytes, tuple[int, int]]  # tag -> (offset, length)

    @classmethod
    def read(cls, path: str | Path) -> TrueType:
        return cls.parse(Path(path).read_bytes())

    @classmethod
    def parse(cls, data: bytes) -> TrueType:
        if len(data) < 12 or data[:4] not in (b"\0\1\0\0", b"true"):
            raise FontError("not a TrueType font (outlines in glyf)")
        (count,) = struct.unpack(">H", data[4:6])
        tables = {}
        for i in range(count):
            tag, _, offset, length = struct.unpack(">4sIII", data[12 + 16 * i : 28 + 16 * i])
            tables[tag] = (offset, length)
        for tag in (b"cmap", b"glyf", b"head", b"hhea", b"hmtx", b"loca", b"maxp"):
            if tag not in tables:
                raise FontError(f"the font has no {tag.decode().strip()} table")
        return cls(data, tables)

    def table(self, tag: bytes) -> bytes:
        offset, length = self.tables[tag]
        return self.data[offset : offset + length]

    # ---- what a PDF needs to know of the font ---------------------------------------------------

    @cached_property
    def units(self) -> int:
        """The font units per em (`head`)."""
        return int(struct.unpack(">H", self.table(b"head")[18:20])[0])

    @cached_property
    def bbox(self) -> tuple[int, int, int, int]:
        """The box around every glyph, in font units (`head`)."""
        x0, y0, x1, y1 = struct.unpack(">4h", self.table(b"head")[36:44])
        return int(x0), int(y0), int(x1), int(y1)

    @cached_property
    def glyph_count(self) -> int:
        return int(struct.unpack(">H", self.table(b"maxp")[4:6])[0])

    @cached_property
    def ascent(self) -> int:
        return int(struct.unpack(">h", self.table(b"hhea")[4:6])[0])

    @cached_property
    def descent(self) -> int:
        return int(struct.unpack(">h", self.table(b"hhea")[6:8])[0])

    @cached_property
    def cap_height(self) -> int:
        """The height of a capital letter (`OS/2` version 2 or later; else the ascent)."""
        if b"OS/2" in self.tables:
            os2 = self.table(b"OS/2")
            if len(os2) >= 90 and struct.unpack(">H", os2[:2])[0] >= 2:
                return int(struct.unpack(">h", os2[88:90])[0])
        return self.ascent

    @cached_property
    def postscript_name(self) -> str:
        """The PostScript name of the font (`name` id 6), only the characters a PDF name takes."""
        name = self.table(b"name") if b"name" in self.tables else b""
        text = ""
        if len(name) >= 6:
            count, start = struct.unpack(">HH", name[2:6])
            for i in range(count):
                platform, _, _, name_id, length, offset = struct.unpack(
                    ">6H", name[6 + 12 * i : 18 + 12 * i]
                )
                if name_id != 6:
                    continue
                raw = name[start + offset : start + offset + length]
                text = raw.decode("utf-16-be" if platform in (0, 3) else "latin-1", "replace")
                break
        clean = "".join(c for c in text if c.isascii() and (c.isalnum() or c in "-_."))
        return clean or "Font"

    @cached_property
    def cmap(self) -> dict[int, int]:
        """The glyph of each character (code point), from the Unicode table of `cmap`
        (format 12 when the font has one, else format 4)."""
        data = self.table(b"cmap")
        (count,) = struct.unpack(">H", data[2:4])
        found: dict[int, int] = {}
        for i in range(count):
            platform, encoding, offset = struct.unpack(">HHI", data[4 + 8 * i : 12 + 8 * i])
            (form,) = struct.unpack(">H", data[offset : offset + 2])
            unicode = platform == 0 or (platform == 3 and encoding in (1, 10))
            if unicode and form in (4, 12) and form not in found:
                found[form] = offset
        if 12 in found:
            return _cmap12(data, found[12])
        if 4 in found:
            return _cmap4(data, found[4])
        raise FontError("the font has no Unicode cmap (format 4 or 12)")

    @cached_property
    def advances(self) -> tuple[int, ...]:
        """The advance width of each glyph in font units (`hmtx`)."""
        return tuple(m[0] for m in self._metrics)

    @cached_property
    def _metrics(self) -> list[tuple[int, int]]:
        (long_count,) = struct.unpack(">H", self.table(b"hhea")[34:36])
        hmtx = self.table(b"hmtx")
        out = [struct.unpack(">Hh", hmtx[4 * i : 4 * i + 4]) for i in range(long_count)]
        last = out[-1][0]
        rest = self.glyph_count - long_count
        base = 4 * long_count
        out += [
            (last, struct.unpack(">h", hmtx[base + 2 * i : base + 2 * i + 2])[0])
            for i in range(rest)
        ]
        return out

    @cached_property
    def _loca(self) -> list[int]:
        (long_format,) = struct.unpack(">h", self.table(b"head")[50:52])
        loca = self.table(b"loca")
        n = self.glyph_count + 1
        if long_format:
            return list(struct.unpack(f">{n}I", loca[: 4 * n]))
        return [2 * v for v in struct.unpack(f">{n}H", loca[: 2 * n])]

    def glyph(self, char: str) -> int | None:
        """The glyph of `char`, None when the font has none."""
        gid = self.cmap.get(ord(char))
        return gid if gid else None

    def advance(self, gid: int) -> int:
        return self.advances[gid]

    def _glyph_data(self, gid: int) -> bytes:
        start, end = self._loca[gid], self._loca[gid + 1]
        offset = self.tables[b"glyf"][0]
        return self.data[offset + start : offset + end]

    def components(self, gid: int) -> list[int]:
        """The glyphs that the composite glyph `gid` is made of ([] for a simple glyph)."""
        data = self._glyph_data(gid)
        return [struct.unpack(">H", data[at : at + 2])[0] for at in _component_places(data)]

    # ---- the subset -----------------------------------------------------------------------------

    def subset(self, gids: set[int] | frozenset[int]) -> tuple[bytes, dict[int, int]]:
        """A font file that holds the glyphs `gids` (and .notdef, and the parts of composite
        glyphs), and the new glyph number of each glyph of the whole font in it; see the module
        text."""
        keep: set[int] = set()
        todo = [0, *(g for g in gids if 0 <= g < self.glyph_count)]
        while todo:
            gid = todo.pop()
            if gid in keep:
                continue
            keep.add(gid)
            todo += [p for p in self.components(gid) if p < self.glyph_count]
        order = sorted(keep)
        new = {gid: n for n, gid in enumerate(order)}
        count = len(order)
        glyf = bytearray()
        loca = []
        for gid in order:
            loca.append(len(glyf))
            glyph = bytearray(self._glyph_data(gid))
            for at in _component_places(glyph):
                (part,) = struct.unpack(">H", glyph[at : at + 2])
                glyph[at : at + 2] = struct.pack(">H", new[part])
            glyf += glyph + b"\0" * (-len(glyph) % 4)
        loca.append(len(glyf))
        metrics = [self._metrics[gid] for gid in order]
        tables = {
            b"glyf": bytes(glyf),
            b"loca": struct.pack(f">{count + 1}I", *loca),
            b"hmtx": b"".join(struct.pack(">Hh", a, lsb) for a, lsb in metrics),
            b"hhea": self.table(b"hhea")[:34] + struct.pack(">H", count),
            b"maxp": self.table(b"maxp")[:4] + struct.pack(">H", count) + self.table(b"maxp")[6:],
            # checkSumAdjustment 0 until the whole file is summed; the long loca format
            b"head": self.table(b"head")[:8]
            + b"\0\0\0\0"
            + self.table(b"head")[12:50]
            + b"\0\1"
            + self.table(b"head")[52:],
            b"cmap": _cmap4_table(
                {c: new[g] for c, g in self.cmap.items() if g in new and c <= 0xFFFF}
            ),
        }
        if b"post" in self.tables:  # version 3: no glyph names
            tables[b"post"] = b"\0\3\0\0" + self.table(b"post")[4:32]
        for tag in (b"OS/2", b"cvt ", b"fpgm", b"name", b"prep"):
            if tag in self.tables:
                tables[tag] = self.table(tag)
        return _font_file(tables), new


def _component_places(glyph: bytes | bytearray) -> list[int]:
    """Where the glyph numbers of the parts of the composite glyph `glyph` are in its data
    ([] for a simple glyph)."""
    if len(glyph) < 10 or struct.unpack(">h", glyph[:2])[0] >= 0:
        return []
    out = []
    at = 10
    while True:
        (flags,) = struct.unpack(">H", glyph[at : at + 2])
        out.append(at + 2)
        at += 4 + (4 if flags & _ARG_WORDS else 2)
        if flags & _HAS_SCALE:
            at += 2
        elif flags & _XY_SCALE:
            at += 4
        elif flags & _TWO_BY_TWO:
            at += 8
        if not flags & _MORE:
            return out


def _cmap4(data: bytes, offset: int) -> dict[int, int]:
    (seg2,) = struct.unpack(">H", data[offset + 6 : offset + 8])
    segs = seg2 // 2
    at = offset + 14
    ends = struct.unpack(f">{segs}H", data[at : at + seg2])
    at += seg2 + 2
    starts = struct.unpack(f">{segs}H", data[at : at + seg2])
    at += seg2
    deltas = struct.unpack(f">{segs}h", data[at : at + seg2])
    at += seg2
    range_at = at
    ranges = struct.unpack(f">{segs}H", data[at : at + seg2])
    out = {}
    for i in range(segs):
        for code in range(starts[i], ends[i] + 1):
            if code == 0xFFFF:
                continue
            if ranges[i] == 0:
                gid = (code + deltas[i]) & 0xFFFF
            else:
                where = range_at + 2 * i + ranges[i] + 2 * (code - starts[i])
                (gid,) = struct.unpack(">H", data[where : where + 2])
                if gid:
                    gid = (gid + deltas[i]) & 0xFFFF
            if gid:
                out[code] = gid
    return out


def _cmap12(data: bytes, offset: int) -> dict[int, int]:
    (groups,) = struct.unpack(">I", data[offset + 12 : offset + 16])
    out = {}
    for i in range(groups):
        start, end, gid = struct.unpack(">III", data[offset + 16 + 12 * i : offset + 28 + 12 * i])
        for code in range(start, end + 1):
            if gid + code - start:
                out[code] = gid + code - start
    return out


def _cmap4_table(mapping: dict[int, int]) -> bytes:
    """A cmap table with one Unicode subtable (platform 3, encoding 1, format 4): one segment
    for each character, and the last segment that the format asks for."""
    codes = sorted(mapping)
    segs = len(codes) + 1
    ends = [*codes, 0xFFFF]
    deltas = [(mapping[c] - c) & 0xFFFF for c in codes] + [1]
    power = 1
    while power * 2 <= segs:
        power *= 2
    body = struct.pack(">HHHH", 2 * segs, 2 * power, power.bit_length() - 1, 2 * segs - 2 * power)
    body += struct.pack(f">{segs}H", *ends) + b"\0\0"
    body += struct.pack(f">{segs}H", *ends)  # one code a segment: start = end
    body += struct.pack(f">{segs}H", *deltas)
    body += b"\0\0" * segs  # no idRangeOffset
    sub = struct.pack(">HHH", 4, 6 + len(body), 0) + body
    return struct.pack(">HHHHI", 0, 1, 3, 1, 12) + sub


def _font_file(tables: dict[bytes, bytes]) -> bytes:
    """The font file of `tables` (table directory sorted by tag, each table on 4 bytes), with
    the checksum of each table and the checkSumAdjustment of `head`."""
    tags = sorted(tables)
    count = len(tags)
    power = 1
    while power * 2 <= count:
        power *= 2
    head = struct.pack(
        ">IHHHH", 0x00010000, count, 16 * power, power.bit_length() - 1, 16 * (count - power)
    )
    offset = 12 + 16 * count
    directory = b""
    body = b""
    for tag in tags:
        data = tables[tag]
        directory += struct.pack(">4sIII", tag, _checksum(data), offset + len(body), len(data))
        body += data + b"\0" * (-len(data) % 4)
    font = bytearray(head + directory + body)
    at = (
        12
        + 16 * count
        + sum(len(tables[t]) + (-len(tables[t]) % 4) for t in tags[: tags.index(b"head")])
    )
    adjust = (0xB1B0AFBA - _checksum(bytes(font))) & 0xFFFFFFFF
    font[at + 8 : at + 12] = struct.pack(">I", adjust)
    return bytes(font)


__all__ = ["FontError", "TrueType"]
