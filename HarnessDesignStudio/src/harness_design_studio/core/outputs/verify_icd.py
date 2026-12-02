# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The check of the interface control document of an output set (`system/icd.pdf`, 5.3.0).

Two checks, both from the model and the file alone:

- **the structure of the file**, read on its own here (`pdf_problems`): the header, every offset of
  the cross-reference table pointing at its object, `startxref` pointing at the table, the trailer;
- **the content**: the ICD is a document made from the model, so the check makes it again from the
  model with the same options as `export` (none: the number, issue and date are `TBD` unless the
  release records give a date) and compares the bytes; where they differ, it compares the objects
  with their streams decompressed, so that a zlib of another version does not count as a change.
  A file that differs was changed by hand or made from another model.

Codes: `out_icd` (the structure or the content). The stamp is checked by `verify._stamp`, as for
every PDF.
"""

from __future__ import annotations

import re
import zlib
from collections.abc import Callable

from harness_design_studio.core.model import Project

ICD_FILE = "system/icd.pdf"

_OBJ = re.compile(rb"(\d+) 0 obj\b")


def pdf_problems(data: bytes) -> list[str]:
    """What is wrong with the structure of a PDF written with one classic cross-reference table
    (empty when nothing is)."""
    out: list[str] = []
    if not data.startswith(b"%PDF-1."):
        return ["it does not start with a PDF header"]
    if not data.rstrip().endswith(b"%%EOF"):
        out.append("it does not end with %%EOF")
    m = re.search(rb"startxref\s+(\d+)\s+%%EOF\s*$", data)
    if m is None:
        return [*out, "it has no startxref"]
    xref = int(m.group(1))
    if data[xref : xref + 4] != b"xref":
        return [*out, "startxref does not point at the cross-reference table"]
    head = re.match(rb"xref\s+0\s+(\d+)\s+", data[xref:])
    if head is None:
        return [*out, "the cross-reference table has no section from object 0"]
    count = int(head.group(1))
    pos = xref + head.end()
    for n in range(count):
        entry = data[pos + 20 * n : pos + 20 * n + 20]
        if len(entry) < 18:
            out.append("the cross-reference table is cut short")
            break
        offset, kind = int(entry[:10]), entry[17:18]
        if n == 0 or kind != b"n":
            continue
        found = _OBJ.match(data, offset)
        if found is None or int(found.group(1)) != n:
            out.append(f"the cross-reference entry of object {n} does not point at it")
            if len(out) > 5:
                break
    trailer = data.find(b"trailer", pos + 20 * count)
    if trailer < 0 or f"/Size {count}".encode() not in data[trailer:]:
        out.append("the trailer does not give the size of the table")
    if b"/Root" not in data[max(trailer, 0) :]:
        out.append("the trailer names no catalog")
    return out


_BODY = re.compile(rb"(\d+) 0 obj\n(.*?)\nendobj\n", re.S)
_STREAM = re.compile(rb"^<<(.*?)>>\nstream\n(.*)\nendstream$", re.S)


def _content(data: bytes) -> list[tuple[bytes, bytes]] | None:
    """The objects of the file with every compressed stream decompressed and its length and filter
    left out: what a reader sees, whatever zlib compressed it (a zlib of another version may
    compress the same data to other bytes). None for a file that cannot be read so."""
    out: list[tuple[bytes, bytes]] = []
    try:
        for m in _BODY.finditer(data):
            body = m.group(2)
            stream = _STREAM.match(body)
            if stream is None:
                out.append((body, b""))
                continue
            head, raw = stream.group(1), stream.group(2)
            if b"/FlateDecode" in head and b"/Subtype /Image" not in head:
                raw = zlib.decompress(raw)
            head = re.sub(rb"/Length1? \d+|/Filter /FlateDecode", b"", head)
            out.append((head, raw))
    except zlib.error:
        return None
    return out


def check_icd(
    project: Project, files: dict[str, bytes], error: Callable[[str, str, str], None]
) -> None:
    """Report `out_icd` through `error(code, message, object)` for a damaged or changed ICD."""
    data = files.get(ICD_FILE)
    if data is None:
        return
    problems = pdf_problems(data)
    for problem in problems:
        error("out_icd", f"{ICD_FILE} is damaged: {problem}.", ICD_FILE)
    if problems:
        return
    from . import icd  # the document is made again by the tool's own builder (see the module)

    made = icd.icd_pdf(project)
    if made != data and _content(made) != _content(data):
        error(
            "out_icd",
            f"{ICD_FILE} is not the document the model gives: it was changed after the export or "
            "made from another model or with other options. Export it again.",
            ICD_FILE,
        )


__all__ = ["ICD_FILE", "check_icd", "pdf_problems"]
