# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A flowing-document PDF writer: pages of text, tables, notes and drawings with embedded fonts.

The drawings of `canvas.py` are sheets placed by coordinates. This module is for documents that are
read like a book: an interface control document (`icd.py`), and later the manuals. It needs only
the standard library and the bundled fonts (`ttf.py`), and the same document gives the same bytes:
no clock, no random number, every object in a fixed order, the streams compressed with zlib at
level 9.

    doc = Document(DocumentInfo(title="Interface Control Document", number="ICD-001", issue="1"))
    doc.add(PageBreak("cover"), Para.of("A title", size=24, font="bold"))
    doc.add(PageBreak(), Toc())
    doc.heading(1, "Introduction")
    doc.add(Para([Run("Plain, "), Run("bold", font="bold"), Run(" and a link", link="#sec-1")]))
    doc.add(Table(["Pin", "Signal"], [["1", "PWR"], ["2", "RTN"]]))
    data = doc.build()

What it does: A4 pages (portrait, and landscape pages for wide figures), a running header and
footer (title, document number, issue, *Page X of Y*), numbered headings (1, 1.1, 1.1.1 and the
annexes A, A.1), a table of contents with page numbers and links, the PDF outline (bookmarks),
paragraphs with bold, italic, monospace and links (to a place in the document or to a web page),
lists (nested, bulleted or numbered), tables (column widths from the content, words wrapped in the
cells, the header row repeated after a page break, a row kept on one page, zebra rows), notes in a
box, code blocks, a heading kept with what follows it, drawings of `canvas.Sheet` scaled into the
page, and PNG pictures. Lines are broken greedily and set ragged right; there is no hyphenation and
no kerning. The fonts are Inter (text, its SemiBold for bold, a slanted Regular for italic) and
JetBrains Mono (code, IDs and the texts of the drawings), embedded as subsets (CIDFontType2,
Identity-H) with a ToUnicode map, so the text can be searched and copied.
"""

from __future__ import annotations

import hashlib
import re
import struct
import zlib
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field

from . import ttf
from .canvas import Curve, Line, Rect, Shape, Sheet, Text

MM = 72.0 / 25.4
A4 = (595.276, 841.89)  # portrait, points
A4_LANDSCAPE = (A4[1], A4[0])

# The faces of the document: the key a run names, the bundled font file and whether it is slanted
FACES: dict[str, tuple[str, bool]] = {
    "regular": ("Inter-Regular", False),
    "bold": ("Inter-SemiBold", False),
    "italic": ("Inter-Regular", True),
    "bold_italic": ("Inter-SemiBold", True),
    "mono": ("JetBrainsMono-Regular", False),
    "mono_bold": ("JetBrainsMono-Medium", False),
}
FONT_FILES = ("Inter-Regular", "Inter-SemiBold", "JetBrainsMono-Regular", "JetBrainsMono-Medium")
SLANT = 0.2  # the shear of the slanted (italic) face: about 11 degrees
SUBSTITUTE = "?"  # what is written for a character the font does not have


def _n(v: float) -> str:
    """A number for a content stream: at most three decimals, no exponent, no minus zero."""
    s = f"{v:.3f}".rstrip("0").rstrip(".")
    return "0" if s in ("", "-0") else s


def rgb(colour: str) -> str:
    h = colour.lstrip("#")
    return " ".join(_n(int(h[i : i + 2], 16) / 255) for i in (0, 2, 4))


# ---- the look -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Theme:
    """Sizes in points, colours as #RRGGBB, margins in millimetres."""

    body_size: float = 9.5
    body_leading: float = 13.4
    table_size: float = 7.6
    table_leading: float = 9.6
    code_size: float = 7.6
    text: str = "#1B1F24"
    muted: str = "#5B6573"
    accent: str = "#1F4E79"
    link: str = "#1B5FAA"
    rule: str = "#C3CBD5"
    head_fill: str = "#E1E8F0"
    zebra: str = "#F4F6F9"
    code_fill: str = "#F2F4F7"
    margin_left: float = 22.0
    margin_right: float = 20.0
    margin_top: float = 25.0
    margin_bottom: float = 22.0
    heading_sizes: tuple[float, float, float, float] = (15.0, 12.0, 10.5, 9.5)


NOTE_COLOURS: dict[str, tuple[str, str]] = {  # kind -> (bar, fill)
    "info": ("#2F6B8A", "#EDF4F8"),
    "open": ("#B25E00", "#FFF4E2"),
    "example": ("#6A3D9A", "#F3EFF8"),
    "warning": ("#B42318", "#FDEFED"),
    "ok": ("#1E7A46", "#EAF6EF"),
}


# ---- fonts in use ------------------------------------------------------------------------------------


class Fonts:
    """The bundled fonts and the glyphs a document uses of each (for the subsets)."""

    def __init__(self) -> None:
        self.files = {name: ttf.load(name) for name in FONT_FILES}
        self.used: dict[str, dict[int, int]] = {name: {} for name in FONT_FILES}  # gid -> char
        self._adv: dict[tuple[str, str], float] = {}

    def font(self, face: str) -> ttf.TrueTypeFont:
        return self.files[FACES[face][0]]

    def _char(self, font: ttf.TrueTypeFont, ch: str) -> str:
        if ch in "\t\n\r":
            return " "
        return ch if font.has(ord(ch)) else SUBSTITUTE

    def width(self, face: str, text: str, size: float) -> float:
        font = self.font(face)
        total = 0.0
        for ch in text:
            key = (face, ch)
            adv = self._adv.get(key)
            if adv is None:
                c = self._char(font, ch)
                adv = self._adv[key] = font.advance(font.glyph(ord(c))) / font.units_per_em
            total += adv
        return total * size

    def encode(self, face: str, text: str) -> str:
        """The text as hexadecimal glyph numbers (Identity-H); the glyphs are noted as used."""
        name = FACES[face][0]
        font = self.files[name]
        used = self.used[name]
        out = []
        for ch in text:
            c = self._char(font, ch)
            gid = font.glyph(ord(c))
            if gid not in used or ord(c) < used[gid]:
                used[gid] = ord(c)
            out.append(f"{gid:04X}")
        return "".join(out)


# ---- a page being drawn -------------------------------------------------------------------------------


@dataclass
class LinkArea:
    rect: tuple[float, float, float, float]  # x0, y0, x1, y1 in PDF points (origin bottom left)
    target: str  # "#anchor" or a web link


class PageCanvas:
    """The content of one page. Coordinates are points from the top left corner, y down."""

    def __init__(self, fonts: Fonts, size: tuple[float, float], images: ImageStore) -> None:
        self.fonts = fonts
        self.width, self.height = size
        self.images = images
        self.ops: list[str] = []
        self.links: list[LinkArea] = []
        self.xobjects: set[str] = set()

    def _y(self, y: float) -> float:
        return self.height - y

    def fill_rect(self, x: float, y: float, w: float, h: float, colour: str) -> None:
        self.ops.append(f"{rgb(colour)} rg {_n(x)} {_n(self._y(y + h))} {_n(w)} {_n(h)} re f")

    def stroke_rect(
        self, x: float, y: float, w: float, h: float, colour: str, width: float = 0.5
    ) -> None:
        self.ops.append(
            f"{rgb(colour)} RG {_n(width)} w [] 0 d "
            f"{_n(x)} {_n(self._y(y + h))} {_n(w)} {_n(h)} re S"
        )

    def line(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        colour: str,
        width: float = 0.5,
        dash: tuple[float, float] | None = None,
    ) -> None:
        d = f"[{_n(dash[0])} {_n(dash[1])}] 0 d" if dash else "[] 0 d"
        self.ops.append(
            f"{rgb(colour)} RG {_n(width)} w {d} 0 J "
            f"{_n(x1)} {_n(self._y(y1))} m {_n(x2)} {_n(self._y(y2))} l S"
        )

    def text(self, x: float, y: float, text: str, face: str, size: float, colour: str) -> None:
        """`text` on the baseline `y`, starting at `x`."""
        if not text:
            return
        glyphs = self.fonts.encode(face, text)
        slant = _n(SLANT) if FACES[face][1] else "0"
        res = font_resource(face)
        self.ops.append(
            f"BT {rgb(colour)} rg /{res} {_n(size)} Tf 1 0 {slant} 1 {_n(x)} {_n(self._y(y))} Tm "
            f"<{glyphs}> Tj ET"
        )

    def link(self, x: float, y: float, w: float, h: float, target: str) -> None:
        if target:
            self.links.append(LinkArea((x, self._y(y + h), x + w, self._y(y)), target))

    def image(self, name: str, x: float, y: float, w: float, h: float) -> None:
        self.xobjects.add(name)
        self.ops.append(f"q {_n(w)} 0 0 {_n(h)} {_n(x)} {_n(self._y(y + h))} cm /{name} Do Q")

    def sheet(self, sheet: Sheet, x: float, y: float, scale: float) -> None:
        """A drawing of `canvas.py` with its top left corner at (x, y), `scale` points to the mm.
        The texts are set in JetBrains Mono, whose characters are 0.6 em wide like the Courier the
        drawings are laid out for."""
        k = scale
        ops = [f"q {_n(k)} 0 0 {_n(-k)} {_n(x)} {_n(self._y(y))} cm"]
        ops.append(f"0 0 {_n(sheet.width)} {_n(sheet.height)} re W n")
        ops.append(f"1 1 1 rg 0 0 {_n(sheet.width)} {_n(sheet.height)} re f")
        for it in sheet.items:
            ops.append(self._sheet_item(it))
        ops.append("Q")
        self.ops.append("\n".join(o for o in ops if o))

    def _sheet_item(self, it: object) -> str:
        if isinstance(it, Line):
            d = f"[{_n(it.dash[0])} {_n(it.dash[1])}] 0 d" if it.dash else "[] 0 d"
            return (
                f"{rgb(it.color)} RG {_n(it.width)} w {d} {_n(it.x1)} {_n(it.y1)} m "
                f"{_n(it.x2)} {_n(it.y2)} l S"
            )
        if isinstance(it, Curve):
            xm = (it.x1 + it.x2) / 2
            return (
                f"{rgb(it.color)} RG {_n(it.width)} w [] 0 d {_n(it.x1)} {_n(it.y1)} m "
                f"{_n(xm)} {_n(it.y1)} {_n(xm)} {_n(it.y2)} {_n(it.x2)} {_n(it.y2)} c S"
            )
        if isinstance(it, Shape):
            ops = {"M": "m", "L": "l", "C": "c", "Z": "h"}
            body = " ".join(
                " ".join(_n(v) for v in pts) + (" " if pts else "") + ops[op] for op, pts in it.path
            )
            colours = (f"{rgb(it.stroke)} RG " if it.stroke else "") + (
                f"{rgb(it.fill)} rg " if it.fill else ""
            )
            line = f"{_n(it.width)} w 1 J 1 j [] 0 d " if it.stroke else ""
            paint = "B" if it.fill and it.stroke else "f" if it.fill else "S"
            return f"q {colours}{line}{body} {paint} Q"
        if isinstance(it, Rect):
            d = f"[{_n(it.dash[0])} {_n(it.dash[1])}] 0 d" if it.dash else "[] 0 d"
            fill = f"{rgb(it.fill)} rg " if it.fill else ""
            paint = "B" if it.fill else "S"
            return (
                f"{rgb(it.color)} RG {fill}{_n(it.width)} w {d} "
                f"{_n(it.x)} {_n(it.y)} {_n(it.w)} {_n(it.h)} re {paint}"
            )
        if isinstance(it, Text):
            face = "mono_bold" if it.bold else "mono"
            glyphs = self.fonts.encode(face, it.s)
            return (
                f"BT {rgb(it.color)} rg /{font_resource(face)} 1 Tf {_n(it.size)} 0 0 "
                f"{_n(-it.size)} {_n(it.left)} {_n(it.y)} Tm <{glyphs}> Tj ET"
            )
        return ""


def font_resource(face: str) -> str:
    return f"F{FONT_FILES.index(FACES[face][0]) + 1}"


# ---- pictures ---------------------------------------------------------------------------------------------


class ImageError(ValueError):
    """A picture this writer cannot embed (it says why)."""


@dataclass(frozen=True)
class PdfImage:
    """An image XObject: its dictionary entries, its stream, and an optional soft mask."""

    width: int
    height: int
    entries: str
    stream: bytes
    mask: bytes | None = None
    mask_entries: str = ""


_PNG_SIG = b"\x89PNG\r\n\x1a\n"


def _unfilter(raw: bytes, width: int, height: int, bpp: int, row_bytes: int) -> bytes:
    out = bytearray()
    prev = bytearray(row_bytes)
    pos = 0
    for _ in range(height):
        ftype = raw[pos]
        line = bytearray(raw[pos + 1 : pos + 1 + row_bytes])
        pos += 1 + row_bytes
        for i in range(row_bytes):
            a = line[i - bpp] if i >= bpp else 0
            b = prev[i]
            c = prev[i - bpp] if i >= bpp else 0
            if ftype == 1:
                line[i] = (line[i] + a) & 0xFF
            elif ftype == 2:
                line[i] = (line[i] + b) & 0xFF
            elif ftype == 3:
                line[i] = (line[i] + (a + b) // 2) & 0xFF
            elif ftype == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pred = a if pa <= pb and pa <= pc else b if pb <= pc else c
                line[i] = (line[i] + pred) & 0xFF
            elif ftype != 0:
                raise ImageError(f"the PNG has an unknown row filter {ftype}")
        out += line
        prev = line
    return bytes(out)


def png_image(data: bytes) -> PdfImage:
    """A PNG file as a PDF image: grey, colour or palette, 8 bits (1, 2 and 4 bits for grey and
    palette without transparency); an alpha channel becomes a soft mask. Not interlaced."""
    if not data.startswith(_PNG_SIG):
        raise ImageError("the file is not a PNG picture")
    pos, idat, palette, trns = 8, bytearray(), b"", b""
    width = height = depth = ctype = 0
    interlace = 0
    while pos + 8 <= len(data):
        (length,) = struct.unpack(">I", data[pos : pos + 4])
        kind = data[pos + 4 : pos + 8]
        body = data[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if kind == b"IHDR":
            width, height, depth, ctype, _comp, _filt, interlace = struct.unpack(">IIBBBBB", body)
        elif kind == b"PLTE":
            palette = body
        elif kind == b"tRNS":
            trns = body
        elif kind == b"IDAT":
            idat += body
        elif kind == b"IEND":
            break
    if not width or not height:
        raise ImageError("the PNG has no image header")
    if interlace:
        raise ImageError("an interlaced PNG cannot be embedded; save it without interlacing")
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(ctype)
    if channels is None:
        raise ImageError(f"the PNG has an unknown colour type {ctype}")
    space = {0: "/DeviceGray", 4: "/DeviceGray", 2: "/DeviceRGB", 6: "/DeviceRGB"}.get(ctype, "")
    if ctype == 3:
        if not palette:
            raise ImageError("the PNG has a palette colour type but no palette")
        space = f"[/Indexed /DeviceRGB {len(palette) // 3 - 1} <{palette.hex().upper()}>]"
    alpha = ctype in (4, 6) or (ctype == 3 and trns)
    if not alpha:
        entries = (
            f"/Width {width} /Height {height} /ColorSpace {space} /BitsPerComponent {depth} "
            f"/Filter /FlateDecode /DecodeParms << /Predictor 15 /Colors {channels} "
            f"/BitsPerComponent {depth} /Columns {width} >>"
        )
        return PdfImage(width, height, entries, bytes(idat))
    if depth != 8:
        raise ImageError("a PNG with transparency must have 8 bits per channel")
    raw = _unfilter(zlib.decompress(bytes(idat)), width, height, channels, width * channels)
    if ctype == 3:
        alphas = trns + b"\xff" * (256 - len(trns))
        colour, mask = raw, bytes(alphas[i] for i in raw)
    else:
        n = channels - 1
        colour = b"".join(raw[i : i + n] for i in range(0, len(raw), channels))
        mask = raw[n::channels]
    entries = (
        f"/Width {width} /Height {height} /ColorSpace {space} /BitsPerComponent 8 "
        "/Filter /FlateDecode"
    )
    mask_entries = (
        f"/Width {width} /Height {height} /ColorSpace /DeviceGray /BitsPerComponent 8 "
        "/Filter /FlateDecode"
    )
    return PdfImage(
        width, height, entries, zlib.compress(colour, 9), zlib.compress(mask, 9), mask_entries
    )


class ImageStore:
    """The pictures of a document, each once, by the hash of its file."""

    def __init__(self) -> None:
        self.images: dict[str, PdfImage] = {}

    def add(self, data: bytes) -> str:
        name = "Im" + hashlib.sha256(data).hexdigest()[:10]
        if name not in self.images:
            self.images[name] = png_image(data)
        return name


# ---- text: runs and lines -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Run:
    """A piece of text in one face. `link` is "#anchor" (a place in the document) or a web link."""

    text: str
    font: str = "regular"
    link: str = ""
    colour: str = ""


Inline = str | Run | Sequence[Run | str]


def runs_of(value: Inline, font: str = "regular") -> list[Run]:
    if isinstance(value, str):
        return [Run(value, font)]
    if isinstance(value, Run):
        return [value]
    return [Run(v, font) if isinstance(v, str) else v for v in value]


@dataclass
class Frag:
    text: str
    font: str
    size: float
    colour: str
    link: str
    x: float = 0.0
    width: float = 0.0


@dataclass
class TextLine:
    frags: list[Frag]
    width: float


_TOKEN = re.compile(r"\n|[ \t]+|[^ \t\n]+")
_BREAK_AFTER = "-/_.:;,|)]"


def _split_word(fonts: Fonts, word: str, face: str, size: float, room: float) -> tuple[str, str]:
    """The longest head of `word` that fits `room`, cut after a punctuation mark if one is in the
    second half of it, else after the last character that fits (at least one character)."""
    n = 1
    while n < len(word) and fonts.width(face, word[: n + 1], size) <= room:
        n += 1
    head = word[:n]
    for i in range(len(head) - 1, len(head) // 2, -1):
        if head[i] in _BREAK_AFTER:
            return word[: i + 1], word[i + 1 :]
    return head, word[n:]


def wrap(
    fonts: Fonts,
    runs: Sequence[Run],
    width: float,
    size: float,
    colour: str,
    first_width: float | None = None,
    link_colour: str = "#1B5FAA",
) -> list[TextLine]:
    """Greedy line breaking of runs into lines of at most `width` points (`first_width` for the
    first line). A word longer than a line is cut. A line feed in the text ends a line."""
    # a word may be made of pieces of several runs ("(" and a monospace name): no break inside it
    items: list[tuple[str, list[tuple[str, Run]]]] = []  # ("nl" | "space" | "word", pieces)
    for run in runs:
        for t in _TOKEN.findall(run.text):
            if t == "\n":
                items.append(("nl", []))
            elif t[0] in " \t":
                items.append(("space", [(" ", run)]))
            elif items and items[-1][0] == "word":
                items[-1][1].append((t, run))
            else:
                items.append(("word", [(t, run)]))
    lines: list[TextLine] = []
    cur: list[Frag] = []
    x = 0.0
    room = first_width if first_width is not None else width

    def push(text: str, run: Run, w: float) -> None:
        nonlocal x
        col = run.colour or (link_colour if run.link else colour)
        last = cur[-1] if cur else None
        if last and last.font == run.font and last.link == run.link and last.colour == col:
            last.text += text
            last.width += w
        else:
            cur.append(Frag(text, run.font, size, col, run.link, x, w))
        x += w

    def end_line() -> None:
        nonlocal cur, x, room
        while cur and cur[-1].text.endswith(" "):  # no space at the end of a line
            f = cur[-1]
            stripped = f.text.rstrip(" ")
            f.width = fonts.width(f.font, stripped, size)
            f.text = stripped
            if not f.text:
                cur.pop()
        lines.append(TextLine(cur, sum(f.width for f in cur)))
        cur, x, room = [], 0.0, width

    pending = list(items)
    while pending:
        kind, pieces = pending.pop(0)
        if kind == "nl":
            end_line()
            continue
        if kind == "space":
            if cur:  # a space at the start of a line is dropped
                run = pieces[0][1]
                push(" ", run, fonts.width(run.font, " ", size))
            continue
        widths = [fonts.width(run.font, text, size) for text, run in pieces]
        w = sum(widths)
        if x + w <= room + 1e-6:
            for (text, run), pw in zip(pieces, widths, strict=True):
                push(text, run, pw)
            continue
        if cur and w <= width:
            end_line()
            pending.insert(0, (kind, pieces))
            continue
        if len(pieces) > 1:  # too long for a line: its pieces may break apart
            pending[0:0] = [("word", [pc]) for pc in pieces]
            continue
        text, run = pieces[0]
        head, rest = _split_word(fonts, text, run.font, size, room - x if cur else room)
        if cur and fonts.width(run.font, head, size) > room - x:
            end_line()
            pending.insert(0, (kind, pieces))
            continue
        push(head, run, fonts.width(run.font, head, size))
        end_line()
        if rest:
            pending.insert(0, ("word", [(rest, run)]))
    if cur or not lines:
        end_line()
    return lines


def draw_line(
    canvas: PageCanvas, line: TextLine, x: float, baseline: float, align: str, width: float
) -> None:
    shift = (
        (width - line.width)
        if align == "right"
        else (width - line.width) / 2
        if align == "center"
        else 0.0
    )
    for f in line.frags:
        canvas.text(x + shift + f.x, baseline, f.text, f.font, f.size, f.colour)
        if f.link:
            canvas.link(x + shift + f.x, baseline - f.size * 0.95, f.width, f.size * 1.25, f.link)


# ---- blocks: the atoms of a page -------------------------------------------------------------------------------


Draw = Callable[[PageCanvas, float, float, float], None]  # canvas, x, y (top), width


@dataclass
class Block:
    """A piece of a page that is never split: a line of text, a row of a table, a figure."""

    height: float
    draw: Draw | None = None
    keep_with_next: bool = False
    discardable: bool = False  # space that is dropped at the top of a page
    header: Block | None = None  # the header row to repeat when this row starts a page
    anchors: tuple[str, ...] = ()
    outline: tuple[int, str, str] | None = None  # (level, title, anchor)
    page_break: str = ""  # a template name: this block starts a page of that template


@dataclass
class Context:
    fonts: Fonts
    theme: Theme
    images: ImageStore
    pages: dict[str, int]  # anchor -> page number (from the previous pass; empty in the first)
    headings: list[Heading]
    figure_count: int = 0
    table_count: int = 0


class Flowable:
    def blocks(self, ctx: Context, width: float) -> list[Block]:  # pragma: no cover - abstract
        raise NotImplementedError


def _space(h: float) -> Block:
    return Block(h, discardable=True)


@dataclass
class Spacer(Flowable):
    height: float  # points
    discardable: bool = True

    def blocks(self, ctx: Context, width: float) -> list[Block]:
        return [Block(self.height, discardable=self.discardable)]


@dataclass
class PageBreak(Flowable):
    template: str = "body"

    def blocks(self, ctx: Context, width: float) -> list[Block]:
        return [Block(0.0, page_break=self.template)]


@dataclass
class Anchor(Flowable):
    """A place a link can point to, at the top of what follows."""

    name: str

    def blocks(self, ctx: Context, width: float) -> list[Block]:
        return [Block(0.0, anchors=(self.name,), keep_with_next=True)]


@dataclass
class Para(Flowable):
    runs: list[Run]
    size: float = 0.0  # 0: the body size of the theme
    leading: float = 0.0
    colour: str = ""
    align: str = "left"  # left, center, right
    space_before: float = 0.0
    space_after: float = 5.0
    indent: float = 0.0  # points from the left of the frame
    keep_with_next: bool = False
    bullet: str = ""  # drawn left of the first line, in the indent
    bullet_font: str = "regular"
    anchor: str = ""

    @classmethod
    def of(cls, value: Inline, font: str = "regular", **kw: object) -> Para:
        return cls(runs_of(value, font), **kw)  # type: ignore[arg-type]

    def blocks(self, ctx: Context, width: float) -> list[Block]:
        size = self.size or ctx.theme.body_size
        leading = self.leading or (ctx.theme.body_leading * size / ctx.theme.body_size)
        colour = self.colour or ctx.theme.text
        lines = wrap(ctx.fonts, self.runs, width - self.indent, size, colour)
        out: list[Block] = []
        if self.space_before:
            out.append(_space(self.space_before))
        n = len(lines)
        for k, ln in enumerate(lines):

            def draw(
                c: PageCanvas, x: float, y: float, w: float, ln: TextLine = ln, k: int = k
            ) -> None:
                base = y + leading * 0.76
                if k == 0 and self.bullet:
                    c.text(
                        x + self.indent - 11.0, base, self.bullet, self.bullet_font, size, colour
                    )
                draw_line(c, ln, x + self.indent, base, self.align, w - self.indent)

            keep = self.keep_with_next or (n <= 3) or k == 0 or k == n - 2
            out.append(
                Block(
                    leading,
                    draw,
                    keep_with_next=keep if k < n - 1 else self.keep_with_next,
                    anchors=(self.anchor,) if k == 0 and self.anchor else (),
                )
            )
        if self.space_after:
            out.append(_space(self.space_after))
            if self.keep_with_next:
                out[-1].keep_with_next = True
        return out


@dataclass
class Heading(Flowable):
    level: int
    title: str
    number: str = ""
    anchor: str = ""
    toc: bool = True
    outline: bool = True

    @property
    def label(self) -> str:
        return f"{self.number}  {self.title}" if self.number else self.title

    def blocks(self, ctx: Context, width: float) -> list[Block]:
        t = ctx.theme
        size = t.heading_sizes[min(self.level, 4) - 1]
        before = {1: 14.0, 2: 11.0, 3: 8.0}.get(self.level, 6.0)
        after = {1: 7.0, 2: 4.5, 3: 3.0}.get(self.level, 2.0)
        leading = size * 1.3
        colour = t.accent if self.level <= 2 else t.text
        num_w = ctx.fonts.width("bold", self.number + "  ", size) if self.number else 0.0
        num_w = max(num_w, size * 2.4) if self.number else 0.0
        lines = wrap(ctx.fonts, [Run(self.title, "bold")], width - num_w, size, colour)
        out = [_space(before)]
        out[0].keep_with_next = True
        for k, ln in enumerate(lines):

            def draw(
                c: PageCanvas, x: float, y: float, w: float, ln: TextLine = ln, k: int = k
            ) -> None:
                base = y + leading * 0.78
                if k == 0 and self.number:
                    c.text(x, base, self.number, "bold", size, colour)
                draw_line(c, ln, x + num_w, base, "left", w - num_w)

            out.append(
                Block(
                    leading,
                    draw,
                    keep_with_next=True,
                    anchors=(self.anchor,) if k == 0 and self.anchor else (),
                    outline=(self.level, self.label, self.anchor)
                    if k == 0 and self.outline
                    else None,
                )
            )
        if self.level == 1:

            def rule(c: PageCanvas, x: float, y: float, w: float) -> None:
                c.line(x, y + 2.0, x + w, y + 2.0, t.accent, 0.8)

            out.append(Block(4.0, rule, keep_with_next=True))
        out.append(Block(after, keep_with_next=True, discardable=True))
        return out


@dataclass
class Toc(Flowable):
    """The table of contents: every heading of `depth` levels or less that asks for it."""

    depth: int = 2

    def blocks(self, ctx: Context, width: float) -> list[Block]:
        t = ctx.theme
        out: list[Block] = []
        for h in ctx.headings:
            if not h.toc or h.level > self.depth:
                continue
            size = 9.5 if h.level == 1 else 9.0
            face = "bold" if h.level == 1 else "regular"
            indent = 0.0 if h.level == 1 else 22.0 * (h.level - 1)
            num_w = max(22.0, ctx.fonts.width(face, h.number, size) + 8.0) if h.number else 0.0
            page = str(ctx.pages.get(h.anchor, 0) or "")
            page_w = 24.0
            lines = wrap(
                ctx.fonts, [Run(h.title, face)], width - indent - num_w - page_w, size, t.text
            )
            if h.level == 1:
                out.append(_space(5.0))
            for k, ln in enumerate(lines):

                def draw(
                    c: PageCanvas,
                    x: float,
                    y: float,
                    w: float,
                    ln: TextLine = ln,
                    k: int = k,
                    h: Heading = h,
                    indent: float = indent,
                    num_w: float = num_w,
                    page: str = page,
                    face: str = face,
                    size: float = size,
                    last: bool = k == len(lines) - 1,
                ) -> None:
                    base = y + size * 1.05
                    if k == 0 and h.number:
                        c.text(x + indent, base, h.number, face, size, t.text)
                    draw_line(c, ln, x + indent + num_w, base, "left", w)
                    if last:
                        end = x + indent + num_w + ln.width + 3.0
                        pw = c.fonts.width(face, page, size)
                        dots_to = x + w - pw - 3.0
                        if dots_to > end:
                            c.line(end, base, dots_to, base, t.rule, 0.6, (0.6, 2.4))
                        c.text(x + w - pw, base, page, face, size, t.text)
                    c.link(x + indent, y, w - indent, size * 1.35, "#" + h.anchor)

                out.append(Block(size * 1.45, draw))
        return out


@dataclass
class ListItem:
    content: Inline
    children: BulletList | None = None


@dataclass
class BulletList(Flowable):
    items: list[ListItem]
    ordered: bool = False
    start: int = 1
    level: int = 0
    space_after: float = 5.0

    MARKS = ("•", "–", "◦")

    def _mark(self, k: int) -> str:
        if not self.ordered:
            return self.MARKS[self.level % len(self.MARKS)]
        n = self.start + k
        if self.level % 2 == 1:
            return f"{chr(ord('a') + (n - 1) % 26)})"
        return f"{n}."

    def blocks(self, ctx: Context, width: float) -> list[Block]:
        out: list[Block] = []
        indent = 14.0 * (self.level + 1)
        for k, item in enumerate(self.items):
            para = Para(
                runs_of(item.content),
                indent=indent,
                bullet=self._mark(k),
                space_after=2.0,
            )
            out += para.blocks(ctx, width)
            if item.children is not None:
                child = BulletList(
                    item.children.items,
                    item.children.ordered,
                    item.children.start,
                    self.level + 1,
                    0.0,
                )
                out += child.blocks(ctx, width)
        if self.space_after and out:
            out.append(_space(self.space_after))
        return out


@dataclass
class Note(Flowable):
    """A box with a coloured bar: `kind` is info, open, example, warning or ok."""

    kind: str
    title: str
    body: list[Inline] = field(default_factory=list)
    space_after: float = 7.0

    def blocks(self, ctx: Context, width: float) -> list[Block]:
        bar, fill = NOTE_COLOURS.get(self.kind, NOTE_COLOURS["info"])
        t = ctx.theme
        pad, inner = 8.0, width - 8.0 - 12.0
        size = t.body_size - 0.5
        leading = size * 1.38
        lines: list[tuple[TextLine, float]] = []
        if self.title:
            for ln in wrap(ctx.fonts, [Run(self.title, "bold", colour=bar)], inner, size, bar):
                lines.append((ln, 0.0))
        for k, part in enumerate(self.body):
            if k or self.title:
                lines.append((TextLine([], 0.0), -leading * 0.6))
            for ln in wrap(ctx.fonts, runs_of(part), inner, size, t.text):
                lines.append((ln, 0.0))

        def strip(h: float) -> Draw:
            def draw(c: PageCanvas, x: float, y: float, w: float) -> None:
                c.fill_rect(x, y, w, h + 0.05, fill)
                c.fill_rect(x, y, 2.4, h + 0.05, bar)

            return draw

        out = [Block(pad * 0.8, strip(pad * 0.8), keep_with_next=True)]
        for ln, delta in lines:
            h = leading + delta
            base_draw = strip(h)

            def draw(
                c: PageCanvas, x: float, y: float, w: float, ln: TextLine = ln, bd: Draw = base_draw
            ) -> None:
                bd(c, x, y, w)
                draw_line(c, ln, x + pad + 2.4, y + leading * 0.74, "left", inner)

            out.append(Block(h, draw, keep_with_next=True))
        out.append(Block(pad * 0.8, strip(pad * 0.8)))
        total = sum(b.height for b in out)
        if total > 400:  # a long note may break: keep only a few lines together
            for b in out[3:-3]:
                b.keep_with_next = False
        if self.space_after:
            out.append(_space(self.space_after))
        return out


@dataclass
class Code(Flowable):
    text: str
    space_after: float = 6.0

    def blocks(self, ctx: Context, width: float) -> list[Block]:
        t = ctx.theme
        size = t.code_size
        leading = size * 1.45
        pad = 6.0
        lines: list[TextLine] = []
        for raw in self.text.split("\n"):
            lines += wrap(ctx.fonts, [Run(raw or " ", "mono")], width - 2 * pad, size, t.text)
        out = [
            Block(
                pad * 0.7,
                lambda c, x, y, w: c.fill_rect(x, y, w, pad * 0.7 + 0.05, t.code_fill),
                keep_with_next=True,
            )
        ]
        for ln in lines:

            def draw(c: PageCanvas, x: float, y: float, w: float, ln: TextLine = ln) -> None:
                c.fill_rect(x, y, w, leading + 0.05, t.code_fill)
                draw_line(c, ln, x + pad, y + leading * 0.75, "left", w - 2 * pad)

            out.append(Block(leading, draw, keep_with_next=len(lines) <= 12))
        out.append(
            Block(pad * 0.7, lambda c, x, y, w: c.fill_rect(x, y, w, pad * 0.7, t.code_fill))
        )
        out.append(_space(self.space_after))
        return out


Cell = Inline


@dataclass
class Table(Flowable):
    """A table: `header` (None for a table without one) and rows of cells. `align` gives each
    column l, r or c; `mono` the columns set in JetBrains Mono; `max_share` the largest part of the
    width that one column takes before its words are wrapped."""

    header: list[str] | None
    rows: Sequence[Sequence[Cell]]
    align: str = ""
    mono: frozenset[int] = frozenset()
    bold_first: bool = False
    zebra: bool = True
    size: float = 0.0
    space_after: float = 8.0
    widths: list[float] | None = None  # fixed shares of the width (sum 1), else from the content
    max_share: float = 0.42
    header_fill: str = ""
    anchor: str = ""
    keep: bool = False  # keep the whole table on one page when it fits on one
    row_anchors: list[str] | None = None  # an anchor for each row, so a link can point to it
    min_row_height: float = 0.0  # points; a row to write in by hand (an approval table)
    bold_cols: frozenset[int] = frozenset()  # columns set in the bold face (names of properties)
    spans: set[int] | frozenset[int] = (
        frozenset()
    )  # rows whose second cell takes the rest of the row
    keep_with_next: bool = False  # keep the last row with what follows (a table of properties)

    def _cell_runs(self, cell: Cell, col: int) -> list[Run]:
        bold = col in self.bold_cols or (self.bold_first and col == 0)
        face = "mono" if col in self.mono else "bold" if bold else "regular"
        return runs_of(cell, face)

    def _widths(
        self, ctx: Context, width: float, cols: int, size: float, pad: float
    ) -> list[float]:
        if self.widths:
            return [width * s for s in self.widths]
        fonts = ctx.fonts
        mins = [0.0] * cols
        maxs = [0.0] * cols
        rows: list[list[list[Run]]] = []
        if self.header:
            rows.append([[Run(h, "bold")] for h in self.header])
        rows += [[self._cell_runs(c, k) for k, c in enumerate(r)] for r in self.rows]
        for r_i, row in enumerate(rows):
            for k, runs in enumerate(row[:cols]):
                full = 0.0
                line = 0.0
                for run in runs:
                    for tok in _TOKEN.findall(run.text):
                        if tok == "\n":
                            full, line = max(full, line), 0.0
                            continue
                        w = fonts.width(run.font, tok, size)
                        line += w
                        if tok[0] not in " \t":
                            head = self.header is not None and r_i == 0
                            mins[k] = max(
                                mins[k], min(w, width * (0.18 if head else self.max_share))
                            )
                full = max(full, line)
                maxs[k] = max(maxs[k], full)
        mins = [m + 2 * pad for m in mins]
        maxs = [max(m + 2 * pad, lo) for m, lo in zip(maxs, mins, strict=True)]
        if sum(maxs) <= width:
            extra = width - sum(maxs)
            total = sum(maxs) or 1.0
            return [m + extra * m / total for m in maxs]
        if sum(mins) >= width:
            return [m * width / sum(mins) for m in mins]
        room = width - sum(mins)
        give = [mx - mn for mx, mn in zip(maxs, mins, strict=True)]
        # a column that needs little more than its minimum gets it all; the rest is shared
        widths = list(mins)
        order = sorted(range(cols), key=lambda k: give[k])
        left = cols
        for k in order:
            share = room / left
            add = min(give[k], share)
            widths[k] += add
            room -= add
            left -= 1
        return widths

    def blocks(self, ctx: Context, width: float) -> list[Block]:
        t = ctx.theme
        size = self.size or t.table_size
        leading = size * 1.26
        pad, vpad = 2.9, 2.6
        cols = max([len(self.header or [])] + [len(r) for r in self.rows] + [1])
        widths = self._widths(ctx, width, cols, size, pad)
        aligns = (self.align or "l" * cols).ljust(cols, "l")
        frame_h = 700.0

        spanned = [widths[0], sum(widths[1:])] if cols > 1 else widths

        def lay(cells: Sequence[list[Run]], ws: Sequence[float]) -> list[list[TextLine]]:
            return [
                wrap(ctx.fonts, cells[k] if k < len(cells) else [], ws[k] - 2 * pad, size, t.text)
                for k in range(len(ws))
            ]

        def row_block(
            lines: list[list[TextLine]],
            ws: Sequence[float],
            fill: str,
            rule: str,
            rule_w: float,
            low: float = 0.0,
        ) -> Block:
            h = max(max(len(c) for c in lines) * leading + 2 * vpad, low)

            def draw(c: PageCanvas, x: float, y: float, w: float) -> None:
                if fill:
                    c.fill_rect(x, y, w, h, fill)
                cx = x
                for k, cell in enumerate(lines):
                    a = {"r": "right", "c": "center"}.get(aligns[k], "left")
                    for j, ln in enumerate(cell):
                        base = y + vpad + leading * j + size * 0.98
                        draw_line(c, ln, cx + pad, base, a, ws[k] - 2 * pad)
                    cx += ws[k]
                c.line(x, y + h, x + w, y + h, rule, rule_w)

            return Block(h, draw)

        out: list[Block] = []
        header: Block | None = None
        if self.header:
            head_lines = lay([[Run(h, "bold")] for h in self.header], widths)
            header = row_block(head_lines, widths, self.header_fill or t.head_fill, t.accent, 0.8)
            header.keep_with_next = True
            if self.anchor:
                header.anchors = (self.anchor,)
            out.append(header)
        for i, row in enumerate(self.rows):
            ws = spanned if i in self.spans else widths
            lines = lay([self._cell_runs(c, k) for k, c in enumerate(row)][: len(ws)], ws)
            fill = t.zebra if self.zebra and i % 2 == 1 else ""
            height = max(len(c) for c in lines) * leading + 2 * vpad
            anchors = (
                (self.row_anchors[i],) if self.row_anchors and i < len(self.row_anchors) else ()
            )
            if height <= frame_h:
                b = row_block(lines, ws, fill, t.rule, 0.4, self.min_row_height)
                b.header = header
                b.anchors = anchors
                out.append(b)
                continue
            per = int((frame_h - 2 * vpad) // leading)  # a row taller than a page: in pieces
            most = max(len(c) for c in lines)
            for start in range(0, most, per):
                part = [c[start : start + per] or [TextLine([], 0.0)] for c in lines]
                b = row_block(part, ws, fill, t.rule, 0.4)
                b.header = header
                b.anchors = anchors if start == 0 else ()
                out.append(b)
        if not self.header and out and self.anchor:
            out[0].anchors = (self.anchor,)
        rows = [b for b in out if b is not header]
        if len(rows) >= 3:  # the last row never alone on a page
            rows[-2].keep_with_next = True
        small = self.header is None and len(self.rows) <= 16  # a table of properties: one piece
        if (self.keep or small) and len(out) > 1 and sum(b.height for b in out) < frame_h * 0.6:
            for b in out[:-1]:
                b.keep_with_next = True
        if self.keep_with_next and out:
            out[-1].keep_with_next = True
        if self.space_after:
            out.append(_space(self.space_after))
            out[-1].keep_with_next = self.keep_with_next
        return out


@dataclass
class Figure(Flowable):
    """A drawing (`canvas.Sheet`) or a PNG picture, scaled to fit the width (and `max_height`
    points), with a caption under it."""

    sheet: Sheet | None = None
    png: bytes = b""
    caption: str = ""
    max_height: float = 0.0
    anchor: str = ""
    border: bool = True

    def blocks(self, ctx: Context, width: float) -> list[Block]:
        t = ctx.theme
        if self.sheet is not None:
            w_mm, h_mm = self.sheet.width, self.sheet.height
            natural = (w_mm * MM, h_mm * MM)
        else:
            name = ctx.images.add(self.png)
            img = ctx.images.images[name]
            natural = (img.width * 0.75, img.height * 0.75)  # 96 pixels to the inch
        limit_h = self.max_height or 560.0
        scale = min(width / natural[0], limit_h / natural[1], 1.0 if self.sheet is None else 10.0)
        w, h = natural[0] * scale, natural[1] * scale

        def draw(c: PageCanvas, x: float, y: float, fw: float) -> None:
            left = x + (fw - w) / 2
            if self.sheet is not None:
                c.sheet(self.sheet, left, y, scale * MM)
            else:
                c.image(name, left, y, w, h)
            if self.border:
                c.stroke_rect(left, y, w, h, t.rule, 0.5)

        out = [
            Block(
                h + 4.0,
                draw,
                keep_with_next=bool(self.caption),
                anchors=(self.anchor,) if self.anchor else (),
            )
        ]
        if self.caption:
            ctx.figure_count += 1
            cap = Para(
                [Run(f"Figure {ctx.figure_count}. ", "bold"), Run(self.caption)],
                size=t.body_size - 1.0,
                colour=t.muted,
                align="center",
                space_after=8.0,
            )
            out += cap.blocks(ctx, width)
        return out


# ---- the document --------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class DocumentInfo:
    title: str
    number: str = ""
    issue: str = ""
    subject: str = ""  # the /Subject of the file (the stamp line goes here)
    producer: str = "harness-design-studio"
    header: str = ""  # the left text of the running header (default: the title)
    footer: str = ""  # the left text of the running footer (the stamp)
    keywords: str = ""
    language: str = "en-GB"


@dataclass
class _Placed:
    block: Block
    y: float


@dataclass
class _Page:
    template: str
    placed: list[_Placed] = field(default_factory=list)


TEMPLATES = {"cover": A4, "body": A4, "landscape": A4_LANDSCAPE}


class Document:
    """A document: flowables added in order, `build()` gives the bytes of the PDF."""

    def __init__(self, info: DocumentInfo, theme: Theme | None = None) -> None:
        self.info = info
        self.theme = theme or Theme()
        self.flowables: list[Flowable] = []
        self.headings: list[Heading] = []
        self._numbers = [0, 0, 0, 0]
        self._annex = 0
        self._in_annex = False
        self.page_count = 0

    def add(self, *items: Flowable) -> None:
        self.flowables.extend(items)

    def heading(
        self,
        level: int,
        title: str,
        *,
        anchor: str = "",
        numbered: bool = True,
        annex: bool = False,
        toc: bool = True,
    ) -> Heading:
        """Add a heading with its number: 1, 1.1, 1.1.1; with `annex` (a level 1 heading) the
        annexes A, B and their headings A.1, A.1.1."""
        number = ""
        if numbered:
            if annex and level == 1:
                self._in_annex = True
                self._annex += 1
                self._numbers = [0, 0, 0, 0]
            if level == 1 and not annex:
                self._in_annex = False
            self._numbers[level - 1] += 1
            for k in range(level, 4):
                self._numbers[k] = 0
            parts = [str(v) for v in self._numbers[:level]]
            if self._in_annex:
                parts[0] = chr(ord("A") + self._annex - 1)
                number = f"Annex {parts[0]}" if level == 1 else ".".join(parts)
            else:
                number = ".".join(parts)
        anchor = anchor or f"sec-{len(self.headings) + 1}"
        h = Heading(level, title, number, anchor, toc=toc)
        self.headings.append(h)
        self.flowables.append(h)
        return h

    # ---- layout ----

    def _frame(self, template: str) -> tuple[float, float, float, float]:
        """(x, y top, width, height) of the frame of a page of the template, in points."""
        w, h = TEMPLATES[template]
        t = self.theme
        x = t.margin_left * MM
        top = (t.margin_top + (8.0 if template == "cover" else 0.0)) * MM
        return x, top, w - x - t.margin_right * MM, h - top - t.margin_bottom * MM

    def _paginate(self, blocks: list[Block]) -> list[_Page]:
        pages: list[_Page] = []
        template = "body"
        page: _Page | None = None
        y = 0.0
        bottom = 0.0

        def new_page(tpl: str) -> _Page:
            nonlocal y, bottom
            p = _Page(tpl)
            pages.append(p)
            _x, top, _w, height = self._frame(tpl)
            y, bottom = top, top + height
            return p

        i = 0
        while i < len(blocks):
            b = blocks[i]
            if b.page_break:
                template = b.page_break
                if page is None or page.placed or page.template != template:
                    if page is not None and not page.placed:
                        pages.pop()
                    page = new_page(template)
                i += 1
                continue
            if page is None:
                page = new_page(template)
            if b.discardable and not page.placed:
                i += 1
                continue
            need = b.height
            if b.keep_with_next:  # the chain of blocks that must stay together
                j, chain = i, 0.0
                while j < len(blocks):
                    chain += blocks[j].height
                    if not blocks[j].keep_with_next or blocks[j].page_break:
                        break
                    j += 1
                _x, top, _w, height = self._frame(template)
                if chain <= height:
                    need = chain
            if y + need > bottom + 0.01 and page.placed:
                page = new_page(template)
                if b.discardable:
                    i += 1
                    continue
            if not page.placed and b.header is not None:
                page.placed.append(_Placed(b.header, y))
                y += b.header.height
            page.placed.append(_Placed(b, y))
            y += b.height
            i += 1
        return [p for p in pages if p.placed or p is pages[0]]

    def _layout(self, numbers: dict[str, int]) -> tuple[list[_Page], dict[str, int], Context]:
        ctx = Context(Fonts(), self.theme, ImageStore(), numbers, self.headings)
        blocks: list[Block] = []
        template = "body"
        for f in self.flowables:
            if isinstance(f, PageBreak):
                template = f.template
            _x, _top, width, _h = self._frame(template)
            blocks += f.blocks(ctx, width)
        pages = self._paginate(blocks)
        found: dict[str, int] = {}
        for n, p in enumerate(pages, start=1):
            for pl in p.placed:
                for a in pl.block.anchors:
                    found.setdefault(a, n)
        return pages, found, ctx

    def build(self) -> bytes:
        numbers: dict[str, int] = {}
        for _ in range(5):  # the contents change the page numbers they show at most a few times
            pages, found, ctx = self._layout(numbers)
            if found == numbers:
                break
            numbers = found
        self.page_count = len(pages)
        return self._render(pages, ctx)

    # ---- drawing ----

    def decorate(self, c: PageCanvas, number: int, total: int, template: str) -> None:
        """The running header and footer of a page."""
        t = self.theme
        left, right = t.margin_left * MM, c.width - t.margin_right * MM
        size = 7.4
        foot_y = c.height - 12.0 * MM
        if template == "cover":
            c.fill_rect(0, 0, c.width, 7.0 * MM, t.accent)
            c.fill_rect(left, 7.0 * MM, 40.0 * MM, 1.6 * MM, t.link)
        else:
            head_y = 14.0 * MM
            c.text(left, head_y, self.info.header or self.info.title, "bold", size, t.muted)
            ident = "  ·  ".join(
                v
                for v in (
                    f"Document {self.info.number}" if self.info.number else "",
                    f"Issue {self.info.issue}" if self.info.issue else "",
                )
                if v
            )
            c.text(
                right - c.fonts.width("regular", ident, size),
                head_y,
                ident,
                "regular",
                size,
                t.muted,
            )
            c.line(left, head_y + 3.2, right, head_y + 3.2, t.rule, 0.6)
        c.line(left, foot_y - 9.0, right, foot_y - 9.0, t.rule, 0.6)
        if self.info.footer:
            c.text(left, foot_y, self.info.footer, "regular", size - 0.6, t.muted)
        page = f"Page {number} of {total}"
        c.text(right - c.fonts.width("regular", page, size), foot_y, page, "regular", size, t.muted)

    def _render(self, pages: list[_Page], ctx: Context) -> bytes:
        canvases: list[PageCanvas] = []
        anchors: dict[str, tuple[int, float]] = {}  # anchor -> (page index, y in PDF points)
        outline: list[tuple[int, str, str]] = []
        for n, p in enumerate(pages):
            size = TEMPLATES[p.template]
            c = PageCanvas(ctx.fonts, size, ctx.images)
            x, _top, width, _h = self._frame(p.template)
            self.decorate(c, n + 1, len(pages), p.template)
            for pl in p.placed:
                for a in pl.block.anchors:
                    anchors.setdefault(a, (n, size[1] - pl.y + 6.0))
                if pl.block.outline is not None:
                    outline.append(pl.block.outline)
                if pl.block.draw is not None:
                    pl.block.draw(c, x, pl.y, width)
            canvases.append(c)
        return _write_pdf(self.info, canvases, ctx, anchors, outline)


# ---- the file -------------------------------------------------------------------------------------------------


def pdf_string(text: str) -> str:
    """A PDF text string: a literal for printable ASCII, else UTF-16 with a byte order mark."""
    if all(32 <= ord(ch) < 127 for ch in text):
        return "(" + text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ")"
    return "<FEFF" + text.encode("utf-16-be").hex().upper() + ">"


def _uri(link: str) -> str:
    out = []
    for ch in link:
        if 33 <= ord(ch) < 127 and ch not in "()\\":
            out.append(ch)
        else:
            out.append("".join(f"%{b:02X}" for b in ch.encode("utf-8")))
    return "".join(out)


def _tag(name: str, gids: Iterable[int]) -> str:
    digest = hashlib.sha256((name + ":" + ",".join(map(str, sorted(gids)))).encode()).digest()
    return "".join(chr(ord("A") + b % 26) for b in digest[:6])


def _utf16(cp: int) -> str:
    return chr(cp).encode("utf-16-be").hex().upper()


def _to_unicode(used: dict[int, int]) -> bytes:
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
    items = sorted(used.items())
    for start in range(0, len(items), 100):
        chunk = items[start : start + 100]
        lines.append(f"{len(chunk)} beginbfchar")
        lines += [f"<{gid:04X}> <{_utf16(cp)}>" for gid, cp in chunk]
        lines.append("endbfchar")
    lines += ["endcmap", "CMapName currentdict /CMap defineresource pop", "end", "end"]
    return ("\n".join(lines) + "\n").encode("ascii")


def _widths(font: ttf.TrueTypeFont, gids: list[int]) -> str:
    groups: list[str] = []
    run: list[int] = []
    for g in gids:
        if run and g != run[-1] + 1:
            groups.append(
                f"{run[0]} [{' '.join(_n(font.advance(x) * 1000 / font.units_per_em) for x in run)}]"
            )
            run = []
        run.append(g)
    if run:
        groups.append(
            f"{run[0]} [{' '.join(_n(font.advance(x) * 1000 / font.units_per_em) for x in run)}]"
        )
    return "[" + " ".join(groups) + "]"


class _Writer:
    def __init__(self) -> None:
        self.objs: list[bytes] = []

    def reserve(self) -> int:
        self.objs.append(b"")
        return len(self.objs)

    def put(self, n: int, body: str | bytes) -> int:
        self.objs[n - 1] = body.encode("latin-1") if isinstance(body, str) else body
        return n

    def add(self, body: str | bytes) -> int:
        return self.put(self.reserve(), body)

    def stream(self, entries: str, data: bytes, compress: bool = True) -> int:
        if compress:
            data = zlib.compress(data, 9)
            entries = f"{entries} /Filter /FlateDecode".strip()
        head = f"<< {entries} /Length {len(data)} >>\nstream\n".encode("latin-1")
        return self.add(head + data + b"\nendstream")

    def bytes(self, root: int, info: int) -> bytes:
        out = bytearray(b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n")
        offsets = []
        for n, body in enumerate(self.objs, start=1):
            offsets.append(len(out))
            out += f"{n} 0 obj\n".encode() + body + b"\nendobj\n"
        xref = len(out)
        out += f"xref\n0 {len(self.objs) + 1}\n0000000000 65535 f \n".encode()
        for off in offsets:
            out += f"{off:010d} 00000 n \n".encode()
        ident = hashlib.md5(bytes(out), usedforsecurity=False).hexdigest().upper()
        out += (
            f"trailer\n<< /Size {len(self.objs) + 1} /Root {root} 0 R /Info {info} 0 R "
            f"/ID [<{ident}> <{ident}>] >>\nstartxref\n{xref}\n%%EOF\n"
        ).encode()
        return bytes(out)


def _write_pdf(
    info: DocumentInfo,
    canvases: list[PageCanvas],
    ctx: Context,
    anchors: dict[str, tuple[int, float]],
    outline: list[tuple[int, str, str]],
) -> bytes:
    w = _Writer()
    catalog = w.reserve()
    pages_obj = w.reserve()
    info_obj = w.add(
        "<< "
        + " ".join(
            f"/{k} {pdf_string(v)}"
            for k, v in (
                ("Title", info.title),
                ("Subject", info.subject),
                ("Keywords", info.keywords),
                ("Producer", info.producer),
                ("Creator", info.producer),
            )
            if v
        )
        + " >>"
    )
    # fonts: the ones a page used, in the fixed order of FONT_FILES
    font_objs: dict[str, int] = {}
    for k, name in enumerate(FONT_FILES, start=1):
        used = ctx.fonts.used[name]
        if not used:
            continue
        font = ctx.fonts.files[name]
        gids = sorted(set(used) | {0})
        sub = font.subset(gids)
        base = f"{_tag(name, gids)}+{font.ps_name}"
        file_obj = w.stream(f"/Length1 {len(sub)}", sub)
        scale = 1000 / font.units_per_em
        bbox = " ".join(_n(v * scale) for v in font.bbox)
        flags = 32 + (1 if font.fixed_pitch else 0)
        desc = w.add(
            f"<< /Type /FontDescriptor /FontName /{base} /Flags {flags} /FontBBox [{bbox}] "
            f"/ItalicAngle 0 /Ascent {_n(font.ascent * scale)} /Descent {_n(font.descent * scale)} "
            f"/CapHeight {_n(font.cap_height * scale)} /StemV {80 if font.weight < 550 else 120} "
            f"/FontFile2 {file_obj} 0 R >>"
        )
        cid = w.add(
            f"<< /Type /Font /Subtype /CIDFontType2 /BaseFont /{base} /CIDSystemInfo << "
            f"/Registry (Adobe) /Ordering (Identity) /Supplement 0 >> /FontDescriptor {desc} 0 R "
            f"/DW {_n(font.advance(0) * scale)} /W {_widths(font, gids)} /CIDToGIDMap /Identity >>"
        )
        tounicode = w.stream("", _to_unicode({g: used[g] for g in sorted(used)}))
        font_objs[f"F{k}"] = w.add(
            f"<< /Type /Font /Subtype /Type0 /BaseFont /{base} /Encoding /Identity-H "
            f"/DescendantFonts [{cid} 0 R] /ToUnicode {tounicode} 0 R >>"
        )
    images: dict[str, int] = {}
    for name in sorted(ctx.images.images):
        img = ctx.images.images[name]
        smask = ""
        if img.mask is not None:
            m = w.stream(img.mask_entries, img.mask, compress=False)
            smask = f" /SMask {m} 0 R"
        images[name] = w.stream(
            f"/Type /XObject /Subtype /Image {img.entries}{smask}", img.stream, compress=False
        )
    page_ids = [w.reserve() for _ in canvases]
    fonts_dict = " ".join(f"/{k} {v} 0 R" for k, v in font_objs.items())
    for n, c in enumerate(canvases):
        content = w.stream("", ("\n".join(c.ops) + "\n").encode("latin-1"))
        annots = []
        for link in c.links:
            rect = " ".join(_n(v) for v in link.rect)
            if link.target.startswith("#"):
                where = anchors.get(link.target[1:])
                if where is None:
                    continue
                action = f"/Dest [{page_ids[where[0]]} 0 R /XYZ 0 {_n(where[1])} 0]"
            else:
                action = f"/A << /S /URI /URI {pdf_string(_uri(link.target))} >>"
            annots.append(
                w.add(f"<< /Type /Annot /Subtype /Link /Rect [{rect}] /Border [0 0 0] {action} >>")
            )
        xobj = ""
        if c.xobjects:
            xobj = (
                " /XObject << "
                + " ".join(f"/{x} {images[x]} 0 R" for x in sorted(c.xobjects))
                + " >>"
            )
        annot_text = f" /Annots [{' '.join(f'{a} 0 R' for a in annots)}]" if annots else ""
        w.put(
            page_ids[n],
            f"<< /Type /Page /Parent {pages_obj} 0 R /MediaBox [0 0 {_n(c.width)} {_n(c.height)}] "
            f"/Contents {content} 0 R /Resources << /Font << {fonts_dict} >>{xobj} >>{annot_text} >>",
        )
    w.put(
        pages_obj,
        f"<< /Type /Pages /Count {len(page_ids)} /Kids [{' '.join(f'{p} 0 R' for p in page_ids)}] >>",
    )
    outlines = _outline(w, outline, anchors, page_ids)
    extra = f" /Outlines {outlines} 0 R /PageMode /UseOutlines" if outlines else ""
    w.put(
        catalog,
        f"<< /Type /Catalog /Pages {pages_obj} 0 R{extra} /Lang {pdf_string(info.language)} "
        "/ViewerPreferences << /DisplayDocTitle true >> >>",
    )
    return w.bytes(catalog, info_obj)


@dataclass
class _Item:
    level: int
    title: str
    anchor: str
    children: list[_Item] = field(default_factory=list)
    obj: int = 0


def _outline(
    w: _Writer,
    entries: list[tuple[int, str, str]],
    anchors: dict[str, tuple[int, float]],
    page_ids: list[int],
) -> int:
    root = _Item(0, "", "")
    stack = [root]
    for level, title, anchor in entries:
        if anchor not in anchors:
            continue
        while stack[-1].level >= level:
            stack.pop()
        item = _Item(level, title, anchor)
        stack[-1].children.append(item)
        stack.append(item)
    if not root.children:
        return 0
    top = w.reserve()

    def reserve(item: _Item) -> None:
        for ch in item.children:
            ch.obj = w.reserve()
            reserve(ch)

    reserve(root)

    def fill(item: _Item, parent: int) -> None:
        kids = item.children
        for k, ch in enumerate(kids):
            page, y = anchors[ch.anchor]
            parts = [f"/Title {pdf_string(ch.title)}", f"/Parent {parent} 0 R"]
            if k:
                parts.append(f"/Prev {kids[k - 1].obj} 0 R")
            if k + 1 < len(kids):
                parts.append(f"/Next {kids[k + 1].obj} 0 R")
            if ch.children:
                parts.append(f"/First {ch.children[0].obj} 0 R /Last {ch.children[-1].obj} 0 R")
                parts.append(f"/Count {-len(ch.children)}")
            parts.append(f"/Dest [{page_ids[page]} 0 R /XYZ 0 {_n(y)} 0]")
            w.put(ch.obj, "<< " + " ".join(parts) + " >>")
            fill(ch, ch.obj)

    fill(root, top)
    w.put(
        top,
        f"<< /Type /Outlines /First {root.children[0].obj} 0 R /Last {root.children[-1].obj} 0 R "
        f"/Count {len(root.children)} >>",
    )
    return top


__all__ = [
    "A4",
    "A4_LANDSCAPE",
    "Anchor",
    "Block",
    "BulletList",
    "Code",
    "Document",
    "DocumentInfo",
    "Figure",
    "Flowable",
    "Heading",
    "ImageError",
    "ListItem",
    "Note",
    "PageBreak",
    "Para",
    "Run",
    "Spacer",
    "Table",
    "Theme",
    "Toc",
    "png_image",
    "runs_of",
    "wrap",
]
