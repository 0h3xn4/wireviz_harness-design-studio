# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The block diagram on one landscape PDF page for a review (R63), `write_drawing`, which
writes the drawing as SVG, PNG or PDF by the suffix of the file, and `pdf_document`, a PDF of
several pages with pictures and text (the harness drawing for print of `hds.harness_pdf`, R91;
the connection overview of `hds.overview_pdf`, one `drawing_page` per harness, R102)."""

from __future__ import annotations

import zlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from PIL import Image, ImageDraw

from hds import OUTPUT_NOTICE
from hds.block_outputs.base import (
    FRAME_STROKE,
    MUTED,
    PAPER,
    SEP,
    SMALL_SIZE,
    ChangeMarks,
    Drawing,
    Faint,
    LinkStatus,
    Text,
    _font,
)
from hds.block_outputs.picture import drawing
from hds.block_outputs.render import png, raster, svg
from hds.blocks import FILE_NAME, Diagram
from hds.files import atomic_write, atomic_write_bytes
from hds.git_show import git_revision
from hds.pdf_fonts import text_width_pt

# the PDF (roadmap R63): one landscape sheet, see `write_pdf`
PAPERS: dict[str, tuple[float, float]] = {"A3": (420.0, 297.0), "A4": (297.0, 210.0)}  # mm
DEFAULT_PAPER = "A3"
PDF_DPI = 300
PAGE_MARGIN = 10.0  # mm, around the page
_NOTICE_PT = 7.0  # the disclaimer line (OUTPUT_NOTICE)
# the band at the foot of the drawing room that holds the disclaimer line: inside the margin,
# never in the edge of the paper that many printers do not print (4 to 5 mm, VIS9-05)
NOTICE_MM = 4.0
HEADING_MM = 3.5  # mm, the height of the text of the title line
HEADING_GAP = 4.0  # mm, between the title line and the drawing
MAX_ENLARGE = 2.0  # a small drawing grows to at most twice its size on screen (96 units/inch)


def write_drawing(
    diagram: Diagram,
    path: str | Path,
    status: Mapping[str, LinkStatus] | None = None,
    subsystem: str | None = None,
    paper: str = DEFAULT_PAPER,
    marks: ChangeMarks | None = None,
    faint: Faint | None = None,
) -> Path:
    """Write the drawing to `path`; its suffix (`.svg`, `.png` or `.pdf`) chooses the format
    (`status`, `subsystem`, `marks`, `faint`: see `drawing`; `paper`: the sheet of a PDF, see
    `write_pdf`, which also gives the height of the smallest text)."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".svg":
        atomic_write(path, svg(diagram, status, subsystem, marks, faint), backup=False)
    elif suffix == ".png":
        data = png(diagram, status=status, subsystem=subsystem, marks=marks, faint=faint)
        atomic_write_bytes(path, data, backup=False)
    elif suffix == ".pdf":
        write_pdf(diagram, path, status, subsystem, paper, marks=marks, faint=faint)
    else:
        raise ValueError(f"{path.name}: give a file .svg, .png or .pdf for the drawing.")
    return path


# ---- the PDF (roadmap R63) ----------------------------------------------------------------------
# One landscape page for a review: the title line (project, file, Git revision, date) at the top,
# under it the drawing, fitted to the sheet and painted by `raster` (Pillow) at 300 dpi. It is a
# picture in a PDF (lossless, Flate), so nothing new is needed and nothing leaves the computer.
# Over the picture lies an invisible text layer (text render mode 3, Helvetica): the title line
# and every label of the drawing at its place, so that a reviewer can search the names, copy
# them and have them read aloud (HF7-28). The picture is the same with or without it.

# the key of `Image.info` under which `drawing_page` gives the text of its page (`PageText`)
TEXT_LAYER = "hds.text_layer"
#: the files of the harnesses of a project folder, for the Git state of a highlight that reads
#: them (`page_heading`, HF9-05)
HARNESS_FILES = ("*.yml", "*.meta.yaml")


@dataclass(frozen=True)
class PageText:
    """One line of text of a page painted by `drawing_page`, in pixels at PDF_DPI from the top
    left of the page: the left end, the baseline, the text size and the width of the painted
    text."""

    x: float
    baseline: float
    text: str
    size: float
    width: float


@dataclass(frozen=True)
class PdfPage:
    """A written PDF: where, on which sheet, and how high its smallest text is printed."""

    path: Path
    paper: str
    text_mm: float  # the smallest text of the drawing (a connector or line label), in mm


def page_heading(
    folder: str | Path,
    subsystem: str | None = None,
    today: date | None = None,
    revision: str | None | bool = True,
    harnesses: bool = False,
) -> str:
    """The title line of a PDF of the block diagram of `folder`: the project (the folder name),
    the file (and the subsystem), the Git revision of the file (`hds.git_show.git_revision`;
    "not in Git" without one) and the date. `revision`: True reads it from Git; a text or None
    gives it (the tests). `harnesses`: the picture shows what the harnesses of the folder build
    (a highlight of the links not built yet), so a harness file that differs from the revision
    adds "+ changes not committed" too (HF9-05): the revision must prove what the page shows."""
    folder = Path(folder)
    if revision is True:
        also = HARNESS_FILES if harnesses else ()
        revision = git_revision(folder / FILE_NAME, also)
    what = FILE_NAME if subsystem is None else f"{FILE_NAME}, subsystem {subsystem}"
    rev = f"Git {revision}" if revision else "not in Git"
    day = (today or date.today()).isoformat()
    name = folder.resolve().name or str(folder)
    return SEP.join((f"Project {name}", what, rev, day))


def folded_note(diagram: Diagram, subsystem: str | None = None) -> str:
    """`folded: AOCS, Power` for the subsystems drawn folded on the page (those that no
    folded subsystem holds; in a subsystem picture those inside it), "" for none: a review
    board sees that units and links are not on the page (HF4-24)."""
    names = [
        s.name
        for s in diagram.subsystems
        if s.folded
        and diagram.fold_of(s.name) is None
        and (subsystem is None or subsystem in diagram.path(s.name))
    ]
    return f"folded: {', '.join(names)}" if names else ""


def _with_folds(heading: str, diagram: Diagram, subsystem: str | None) -> str:
    note = folded_note(diagram, subsystem)
    return SEP.join(x for x in (heading, note) if x)


def _mm(v: float) -> int:
    """`v` millimetres in pixels at PDF_DPI."""
    return round(v / 25.4 * PDF_DPI)


def pdf_page(
    diagram: Diagram,
    status: Mapping[str, LinkStatus] | None = None,
    subsystem: str | None = None,
    paper: str = DEFAULT_PAPER,
    heading: str = "",
    marks: ChangeMarks | None = None,
    faint: Faint | None = None,
) -> tuple[Image.Image, float]:
    """The page of the PDF as an image at PDF_DPI, and the height of its smallest text in mm.
    `paper`: a key of PAPERS (landscape); `heading`: the title line (`page_heading`); `marks`,
    `faint`: see `drawing` (the title line then says which revision the marks compare with and
    which highlight the page shows, `with_highlight`)."""
    if marks is not None and heading:
        heading += SEP + f"changes since {marks.rev} marked"
    heading = with_highlight(heading, faint)
    if paper not in PAPERS:
        raise ValueError(f"{paper}: the paper is one of {', '.join(PAPERS)}.")
    return drawing_page(drawing(diagram, status, subsystem, marks, faint), paper, heading)


def with_highlight(heading: str, faint: Faint | None) -> str:
    """The title line of a page with the highlight that it shows named ("highlight: Power",
    R140), so that a printed page says it is not the whole diagram."""
    if faint is None or not heading:
        return heading
    return heading + SEP + f"highlight: {faint.name}"


def _heading_size(heading: str, room: int) -> float:
    """The text size of the title line in pixels: HEADING_MM, smaller when it is longer than
    `room`."""
    size = float(_mm(HEADING_MM))
    return min(size, size * room / max(1.0, float(_font(size).getlength(heading))))


def _room(
    paper: str, heading: str, papers: Mapping[str, tuple[float, float]]
) -> tuple[int, int, int, int]:
    """The page width and height, the margin and the top of the drawing, in pixels at
    PDF_DPI."""
    if paper not in papers:
        raise ValueError(f"{paper}: the paper is one of {', '.join(papers)}.")
    w_mm, h_mm = papers[paper]
    width, height, margin = _mm(w_mm), _mm(h_mm), _mm(PAGE_MARGIN)
    top = margin
    if heading:
        top += round(_heading_size(heading, width - 2 * margin) * 1.3) + _mm(HEADING_GAP)
    return width, height, margin, top


def fit_scale(
    d: Drawing,
    paper: str = DEFAULT_PAPER,
    heading: str = "",
    papers: Mapping[str, tuple[float, float]] = PAPERS,
) -> float:
    """The pixels per canvas unit at which `drawing_page` prints `d` (fitted to the sheet under
    its title line; a small drawing grows to at most MAX_ENLARGE). The connection overview sizes
    its class marks with it (visual audit 5 VIS5-15)."""
    width, height, margin, top = _room(paper, heading, papers)
    room_w, room_h = width - 2 * margin, height - top - margin - _mm(NOTICE_MM)
    return min(room_w / d.width, room_h / d.height, MAX_ENLARGE * PDF_DPI / 96)


def drawing_page(
    d: Drawing,
    paper: str = DEFAULT_PAPER,
    heading: str = "",
    papers: Mapping[str, tuple[float, float]] = PAPERS,
) -> tuple[Image.Image, float]:
    """A drawing on one landscape page at PDF_DPI, under its title line, fitted to the sheet
    (a small drawing grows to at most MAX_ENLARGE), and the height of its smallest text in mm.
    The page of the block diagram and of the connection overview of a harness (R102), whose
    `papers` are those of the harness PDF (A0 to A4, VIS4-07)."""
    width, height, margin, top = _room(paper, heading, papers)
    page = Image.new("RGB", (width, height), PAPER)
    texts: list[PageText] = []
    if heading:
        draw = ImageDraw.Draw(page)
        size = _heading_size(heading, width - 2 * margin)
        draw.text((margin, margin), heading, fill=MUTED, font=_font(size), anchor="lt")
        line = margin + round(size * 1.3)
        draw.line((margin, line, page.width - margin, line), fill=FRAME_STROKE, width=_mm(0.25))
        texts.append(_page_text(margin, margin + size * 0.5, heading, size))
    room_w = page.width - 2 * margin
    scale = fit_scale(d, paper, heading, papers)
    picture = raster(d, scale)
    left = margin + (room_w - picture.width) // 2
    page.paste(picture, (left, top))
    labels = [t for t in d.shapes if isinstance(t, Text)]
    texts += _label_texts(labels, left, top, scale)
    # the disclaimer under the drawing, inside the margin of the page (DISCLAIMER.md,
    # R-CREDIT-06): in the margin itself it was 3 to 6 mm from the edge (VIS9-05)
    draw = ImageDraw.Draw(page)
    size = _NOTICE_PT / 72 * PDF_DPI
    middle = page.height - margin - _mm(NOTICE_MM) / 2
    draw.text((margin, middle), OUTPUT_NOTICE, fill=MUTED, font=_font(size), anchor="lm")
    texts.append(_page_text(margin, middle, OUTPUT_NOTICE, size))
    page.info[TEXT_LAYER] = tuple(x for x in texts if x.text.strip())
    smallest = min((t.size for t in labels), default=SMALL_SIZE)
    return page, smallest * scale / PDF_DPI * 25.4


def _label_texts(labels: Sequence[Text], left: float, top: float, scale: float) -> list[PageText]:
    """The `PageText` of each text of a drawing painted at `scale` with its top left corner at
    (`left`, `top`) pixels."""
    out = []
    for t in labels:
        size = t.size * scale
        x = left + t.x * scale - (_text_length(t.text, size) / 2 if t.anchor == "middle" else 0)
        out.append(_page_text(x, top + t.y * scale, t.text, size))
    return out


def room_picture(d: Drawing, width: int, height: int) -> tuple[Image.Image, float, float]:
    """`d` painted into a room of `width` x `height` pixels at PDF_DPI: fitted to it (a small
    drawing grows to at most MAX_ENLARGE), in the middle of its width and at its top, with its
    invisible text layer (`text_layer`). Also the pixels per canvas unit and the height of the
    smallest text in mm. The connection overview puts it above its title frame (VIS10-21)."""
    scale = min(width / d.width, height / d.height, MAX_ENLARGE * PDF_DPI / 96)
    room = Image.new("RGB", (width, height), PAPER)
    picture = raster(d, scale)
    left = (width - picture.width) // 2
    room.paste(picture, (left, 0))
    labels = [t for t in d.shapes if isinstance(t, Text)]
    room.info[TEXT_LAYER] = tuple(x for x in _label_texts(labels, left, 0, scale) if x.text.strip())
    smallest = min((t.size for t in labels), default=SMALL_SIZE)
    return room, scale, smallest * scale / PDF_DPI * 25.4


def placed_image(image: Image.Image, x_pt: float, y_pt: float) -> bytes:
    """The content that shows the picture /Im0 (`image`, at PDF_DPI) with its bottom left corner
    at (`x_pt`, `y_pt`) points from the bottom left of the page, with its text layer."""
    w_pt, h_pt = (f"{v * 72 / PDF_DPI:.2f}" for v in image.size)
    return b"q 1 0 0 1 %.2f %.2f cm\n%s\nQ" % (x_pt, y_pt, _image_content(image, w_pt, h_pt))


def _text_length(text: str, size: float) -> float:
    return float(_font(size).getlength(text))


def _page_text(x: float, middle: float, text: str, size: float) -> PageText:
    """The `PageText` of a line painted with its left end at `x` and its middle at `middle`."""
    return PageText(x, middle + size * 0.35, text, size, _text_length(text, size))


def text_layer(image: Image.Image) -> bytes:
    """The PDF operators of the invisible text layer of a page painted by `drawing_page`
    (text render mode 3: it is neither filled nor stroked), the font /F1 (Helvetica) stretched
    to the width of each painted line; b"" for an image without text."""
    texts: Sequence[PageText] = image.info.get(TEXT_LAYER, ())
    if not texts:
        return b""
    pt = 72 / PDF_DPI
    height = image.height * pt
    out = [b"BT 3 Tr"]
    for t in texts:
        size = t.size * pt
        # the separator of the title line, periodcentered, is as wide as a period in Helvetica
        natural = text_width_pt(t.text.replace("\u00b7", "."), size)
        stretch = 100 * t.width * pt / natural if natural > 0 else 100
        line = (
            f"/F1 {size:.2f} Tf {stretch:.1f} Tz 1 0 0 1 {t.x * pt:.2f} "
            f"{height - t.baseline * pt:.2f} Tm ".encode()
            + pdf_string(t.text)
            + b" Tj"
        )
        if unprintable(t.text):
            # Helvetica holds no Č or Ω (they are written as `?`): the line carries its whole text
            # as ActualText, which search, copy and reading aloud take instead (R217, PATHS-03)
            line = b"/Span << /ActualText " + _pdf_text(t.text) + b" >> BDC " + line + b" EMC"
        out.append(line)
    out.append(b"ET")
    return b"\n".join(out)


def pdf(
    diagram: Diagram,
    status: Mapping[str, LinkStatus] | None = None,
    subsystem: str | None = None,
    paper: str = DEFAULT_PAPER,
    heading: str = "",
    marks: ChangeMarks | None = None,
    faint: Faint | None = None,
) -> bytes:
    """The PDF bytes of one page (`pdf_page`). The same diagram and title line always give the
    same bytes: the file holds no date of its own (the date is in the title line). The title
    line names the folded subsystems (`folded_note`, HF4-24)."""
    heading = _with_folds(heading, diagram, subsystem)
    page, _ = pdf_page(diagram, status, subsystem, paper, heading, marks, faint)
    return _pdf_bytes(page, with_highlight(heading, faint) or (diagram.title or FILE_NAME))


def write_pdf(
    diagram: Diagram,
    path: str | Path,
    status: Mapping[str, LinkStatus] | None = None,
    subsystem: str | None = None,
    paper: str = DEFAULT_PAPER,
    heading: str | None = None,
    marks: ChangeMarks | None = None,
    faint: Faint | None = None,
) -> PdfPage:
    """Write the PDF to `path`. `heading`: the title line; None makes it for the folder of
    `path`'s diagram (`page_heading` of the folder of `path`); `marks`, `faint`: see `drawing`.
    The title line names the folded subsystems (`folded_note`, HF4-24)."""
    path = Path(path)
    if heading is None:
        reads = faint is not None and faint.harnesses
        heading = page_heading(path.parent, subsystem, harnesses=reads)
    heading = _with_folds(heading, diagram, subsystem)
    page, text_mm = pdf_page(diagram, status, subsystem, paper, heading, marks, faint)
    atomic_write_bytes(path, _pdf_bytes(page, with_highlight(heading, faint)), backup=False)
    return PdfPage(path, paper, text_mm)


def _pdf_text(text: str) -> bytes:
    """A PDF text string (UTF-16 with its byte order mark, in hex): any character fits."""
    return b"<FEFF" + text.encode("utf-16-be").hex().upper().encode() + b">"


def _pdf_bytes(image: Image.Image, title: str) -> bytes:
    """A PDF of one page that shows `image` at PDF_DPI (Flate, lossless), with its invisible
    text layer (`text_layer`, HF7-28) and `title` in its document information."""
    w_pt, h_pt = (f"{v * 72 / PDF_DPI:.2f}" for v in image.size)
    data = zlib.compress(image.tobytes(), 6)
    content = zlib.compress(_image_content(image, w_pt, h_pt), 6)
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {w_pt} {h_pt}] "
        f"/Resources << /Font << /F1 6 0 R >> /XObject << /Im0 4 0 R >> >> "
        f"/Contents 5 0 R >>".encode(),
        _image_object(image, data),
        f"<< /Length {len(content)} /Filter /FlateDecode >>".encode()
        + b"\nstream\n"
        + content
        + b"\nendstream",
        _FONT,
        _info(title),
    ]
    return _assemble(objects)


def _image_content(image: Image.Image, w_pt: str, h_pt: str) -> bytes:
    """The content of a page that shows `image` whole, then its text layer."""
    layer = text_layer(image)
    picture = f"q {w_pt} 0 0 {h_pt} 0 0 cm /Im0 Do Q".encode()
    return picture + (b"\n" + layer if layer else b"")


def _image_object(image: Image.Image, data: bytes | None = None) -> bytes:
    """The image XObject of the RGB picture `image` (Flate, lossless)."""
    if data is None:
        data = zlib.compress(image.tobytes(), 6)
    head = (
        f"<< /Type /XObject /Subtype /Image /Width {image.width} /Height {image.height} "
        f"/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /FlateDecode /Length {len(data)} >>"
    )
    return head.encode() + b"\nstream\n" + data + b"\nendstream"


_FONT = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"


def _info(title: str) -> bytes:
    return b"<< /Title %s /Creator %s >>" % (_pdf_text(title), _pdf_text("Harness Design Studio"))


def _assemble(objects: list[bytes]) -> bytes:
    """The PDF file of `objects` (numbered from 1; the first is the catalog, the last the
    document information) with its cross-reference table."""
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for num, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{num} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    count = len(objects) + 1
    out += f"xref\n0 {count}\n0000000000 65535 f \n".encode()
    out += "".join(f"{at:010d} 00000 n \n" for at in offsets).encode()
    out += (
        f"trailer\n<< /Size {count} /Root 1 0 R /Info {len(objects)} 0 R >>\n"
        f"startxref\n{xref}\n%%EOF\n"
    ).encode()
    return bytes(out)


# ---- a PDF of several pages with text (the harness drawing for print, roadmap R91) --------------
# Each page is a content stream of PDF operators that may show pictures (/Im0, /Im1, ... of its
# `images`) and text in the two standard fonts of every PDF reader, Helvetica (/F1) and
# Helvetica-Bold (/F2). The text stays text: it prints sharp at any size and can be searched. The
# standard fonts hold the characters of Windows-1252 (WinAnsiEncoding); any other character is
# written as `?` (`pdf_string`, `unprintable`).


@dataclass(frozen=True)
class PdfSheet:
    """One page of `pdf_document`: its size in points (1/72 inch), its content stream and the
    pictures (RGB) that the content names /Im0, /Im1, ... in their order."""

    width_pt: float
    height_pt: float
    content: bytes
    images: tuple[Image.Image, ...] = ()


def unprintable(text: str) -> str:
    """The characters of `text` that the standard fonts do not hold (written as `?`)."""
    out = []
    for c in text:
        try:
            c.encode("cp1252")
        except UnicodeEncodeError:
            if c not in out:
                out.append(c)
    return "".join(out)


def pdf_string(text: str) -> bytes:
    """`text` as a PDF literal string in WinAnsiEncoding: `(`, `)` and `\\` escaped, line breaks
    as spaces, a character that the standard fonts do not hold as `?`."""
    one_line = " ".join(text.splitlines()) if "\n" in text or "\r" in text else text
    data = one_line.encode("cp1252", errors="replace")
    data = data.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")
    return b"(" + data + b")"


def image_sheet(image: Image.Image) -> PdfSheet:
    """A page of `pdf_document` that shows the RGB picture `image` whole, at PDF_DPI (a page
    painted by `drawing_page`: the connection overview of a harness, R102), with its invisible
    text layer (HF7-28)."""
    w_pt, h_pt = (v * 72 / PDF_DPI for v in image.size)
    content = _image_content(image, f"{w_pt:.2f}", f"{h_pt:.2f}")
    return PdfSheet(w_pt, h_pt, content, (image,))


def pdf_document(sheets: Sequence[PdfSheet], title: str) -> bytes:
    """The PDF of `sheets` (one page each, in their order), with `title` in its document
    information. A picture that several pages show (the same object) is stored once. The same
    sheets always give the same bytes."""
    if not sheets:
        raise ValueError("a PDF needs at least one page")
    fonts = [
        b"<< /Type /Font /Subtype /Type1 /BaseFont /%s /Encoding /WinAnsiEncoding >>" % name
        for name in (b"Helvetica", b"Helvetica-Bold")
    ]
    objects: list[bytes] = [b"", b"", *fonts]  # 1 the catalog, 2 the pages, 3 and 4 the fonts
    stored: dict[int, int] = {}  # id of a picture -> its object number
    kids = []
    for sheet in sheets:
        names: list[str] = []
        for image in sheet.images:
            if id(image) not in stored:
                objects.append(_image_object(image))
                stored[id(image)] = len(objects)
            names.append(f"/Im{len(names)} {stored[id(image)]} 0 R")
        data = zlib.compress(sheet.content, 6)
        objects.append(
            f"<< /Length {len(data)} /Filter /FlateDecode >>".encode()
            + b"\nstream\n"
            + data
            + b"\nendstream"
        )
        content = len(objects)
        xobjects = f" /XObject << {' '.join(names)} >>" if names else ""
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {sheet.width_pt:.2f} "
            f"{sheet.height_pt:.2f}] /Resources << /Font << /F1 3 0 R /F2 4 0 R >>{xobjects} >> "
            f"/Contents {content} 0 R >>".encode()
        )
        kids.append(f"{len(objects)} 0 R")
    objects[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>".encode()
    objects.append(_info(title))
    return _assemble(objects)
