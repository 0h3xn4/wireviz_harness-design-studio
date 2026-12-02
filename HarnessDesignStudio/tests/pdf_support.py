# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The tests' own reader of the PDF files that `core/outputs/pdfdoc.py` writes: the objects, the
pages, the text of each page through the ToUnicode maps of the fonts, the outline and the links.

It reads only what that writer writes (one classic cross-reference table, every stream compressed
with zlib or an image), and nothing of the writer is imported, so the tests read the file as a PDF
reader would. `pdftotext` (poppler) is used as a second reader where it is installed.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import zlib
from dataclasses import dataclass, field
from pathlib import Path

_OBJ = re.compile(rb"(\d+) 0 obj\n(.*?)\nendobj\n", re.S)
_STREAM = re.compile(rb"^(<<.*?>>)\nstream\n(.*)\nendstream$", re.S)


@dataclass
class Pdf:
    objects: dict[int, bytes]
    streams: dict[int, bytes] = field(default_factory=dict)  # decompressed

    def dict_of(self, n: int) -> bytes:
        body = self.objects[n]
        m = _STREAM.match(body)
        return m.group(1) if m else body

    def ref(self, n: int, key: str) -> int | None:
        m = re.search(rb"/" + key.encode() + rb" (\d+) 0 R", self.dict_of(n))
        return int(m.group(1)) if m else None

    def of_type(self, kind: str) -> list[int]:
        return [
            n
            for n in sorted(self.objects)
            if re.search(rb"/Type /" + kind.encode() + rb"\b", self.dict_of(n))
        ]

    @property
    def pages(self) -> list[int]:
        root = self.trailer_ref("Root")
        kids_of = self.ref(root, "Pages")
        assert kids_of is not None
        kids = re.search(rb"/Kids \[([^\]]*)\]", self.dict_of(kids_of))
        assert kids is not None
        return [int(x) for x in re.findall(rb"(\d+) 0 R", kids.group(1))]

    trailer: bytes = b""

    def trailer_ref(self, key: str) -> int:
        m = re.search(rb"/" + key.encode() + rb" (\d+) 0 R", self.trailer)
        assert m is not None, key
        return int(m.group(1))


def read(data: bytes) -> Pdf:
    objects = {int(m.group(1)): m.group(2) for m in _OBJ.finditer(data)}
    pdf = Pdf(objects)
    pdf.trailer = data[data.rindex(b"trailer") :]
    for n, body in objects.items():
        m = _STREAM.match(body)
        if m and b"/FlateDecode" in m.group(1) and b"/Subtype /Image" not in m.group(1):
            pdf.streams[n] = zlib.decompress(m.group(2))
    return pdf


def _cmap(text: bytes) -> dict[int, str]:
    out: dict[int, str] = {}
    for block in re.findall(rb"beginbfchar\n(.*?)endbfchar", text, re.S):
        for src, dst in re.findall(rb"<([0-9A-F]+)> <([0-9A-F]+)>", block):
            out[int(src, 16)] = bytes.fromhex(dst.decode()).decode("utf-16-be")
    return out


def page_texts(data: bytes) -> list[str]:
    """The text of each page, in the order it is drawn, a space between two pieces."""
    pdf = read(data)
    maps: dict[bytes, dict[int, str]] = {}
    out = []
    for page in pdf.pages:
        res = pdf.dict_of(page)
        fonts = dict(re.findall(rb"/(F\d) (\d+) 0 R", res))
        for name, obj in fonts.items():
            if name not in maps:
                tu = pdf.ref(int(obj), "ToUnicode")
                maps[name] = _cmap(pdf.streams[tu]) if tu else {}
        content = pdf.ref(page, "Contents")
        assert content is not None
        stream = pdf.streams[content]
        pieces = []
        for font, hexes in re.findall(rb"/(F\d) [\d.]+ Tf[^<]*<([0-9A-F]*)> Tj", stream):
            cmap = maps.get(font, {})
            codes = [int(hexes[i : i + 4], 16) for i in range(0, len(hexes), 4)]
            pieces.append("".join(cmap.get(c, "�") for c in codes))
        out.append(" ".join(pieces))
    return out


def outline_titles(data: bytes) -> list[str]:
    pdf = read(data)
    out = []
    for n in sorted(pdf.objects):
        d = pdf.dict_of(n)
        if b"/Parent" in d and b"/Title" in d and b"/Dest" in d:
            m = re.search(rb"/Title (\((?:\\.|[^\\)])*\)|<[0-9A-F]+>)", d)
            assert m is not None
            raw = m.group(1)
            if raw.startswith(b"<"):
                out.append(bytes.fromhex(raw[1:-1].decode())[2:].decode("utf-16-be"))
            else:
                out.append(raw[1:-1].replace(rb"\(", b"(").replace(rb"\)", b")").decode())
    return out


def link_targets(data: bytes) -> tuple[int, list[str]]:
    """How many internal links the file has, and its web links."""
    pdf = read(data)
    internal, web = 0, []
    for n in sorted(pdf.objects):
        d = pdf.dict_of(n)
        if b"/Subtype /Link" in d:
            if b"/Dest [" in d:
                internal += 1
            m = re.search(rb"/URI \(([^)]*)\)", d)
            if m:
                web.append(m.group(1).decode())
    return internal, web


def pdftotext(data: bytes, tmp: Path) -> str | None:
    """The text poppler's `pdftotext` reads, or None where it is not installed."""
    tool = shutil.which("pdftotext")
    if tool is None:
        return None
    src = tmp / "in.pdf"
    src.write_bytes(data)
    # -enc: the default output encoding is Latin-1 on Windows and the locale elsewhere
    cmd = [tool, "-enc", "UTF-8", "-layout", str(src), "-"]
    done = subprocess.run(cmd, capture_output=True, check=True)
    return done.stdout.decode("utf-8")
