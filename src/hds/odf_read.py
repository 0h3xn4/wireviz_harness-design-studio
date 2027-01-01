# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Read the first sheet of an OpenDocument spreadsheet (`.ods`) as rows of text cells.

One reader for every `.ods` input of hds: the device tables of the library
(`hds.library.read_device_table`), the wire list import (`hds.wires_io.read_wires`), the ICD
of `verify --against` (`hds.verify_icd.read_icd`), the *Test* sheet of a filled-in plan
(`hds.plan_results`, roadmap R49) and the first visible sheet of a parts list (`hds.drc.parts`,
roadmap R98). It reads offline with the standard library and
`defusedxml` only. A cell gives the text that LibreOffice shows (a number as shown, not its value).

The read is safe for a file from elsewhere: the file must be a zip, its `content.xml` at most
`MAX_TABLE_BYTES` uncompressed, the XML has no DOCTYPE or entity declaration, a row has at most
`MAX_TABLE_CELLS` cells (empty cells at its end are not counted), the sheet gives at most
`MAX_TABLE_ROWS` rows with text (repeated rows counted), and the text of a cell is nested at most
64 deep. Every problem is an `OdsError` whose text names the file and, where there is one, the
row."""

from __future__ import annotations

import contextlib
import functools
import html
import re
import zipfile
import zlib
from collections.abc import Iterator
from contextvars import ContextVar
from pathlib import Path
from xml.etree.ElementTree import Element

MAX_TABLE_BYTES = 50 * 1024 * 1024  # the largest `content.xml` of an .ods table, uncompressed
MAX_TABLE_CELLS = 1000  # the most cells of one row of an .ods table (before empty cells at its end)
MAX_TABLE_ROWS = 100_000  # the most rows with text of one sheet, repeated rows counted
_MIMETYPE = b"application/vnd.oasis.opendocument.spreadsheet"
_NS = {
    "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
    "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
}


class OdsError(ValueError):
    """An `.ods` file that cannot be read safely, with the file name (and the row) in its text."""


def _odf(prefix: str, name: str) -> str:
    return f"{{{_NS[prefix]}}}{name}"


def _one_sheet(data: bytes, name: str) -> bytes | None:
    """`content.xml` cut down to its root element and the one sheet `name`, so that a reader of
    one sheet does not parse the whole book: the *Test* sheet of a plan is a tenth of its
    content, and `drc --project` and the System tab read it for each harness of a project
    (roadmap R55). None when the cut is not sure to give the sheet as the whole file has it:
    the file has a comment, a CDATA section or a declaration (`<!`), the root or the sheet does
    not start as this module expects (`<table:table table:name="..."` first), or the name needs
    escaping. The caller then parses the whole file, which also refuses a declaration."""
    if b"<!" in data or any(c in name for c in "<>&\"'"):
        return None
    head = data.find(b"<office:document-content")
    start = data.find(f'<table:table table:name="{name}"'.encode())
    if head < 0 or start < 0:
        return None
    head_end = data.find(b">", head)
    end = data.find(b"</table:table>", start)
    if head_end < 0 or end < 0 or head_end > start:
        return None
    return (
        data[head : head_end + 1]
        + b"<office:body><office:spreadsheet>"
        + data[start : end + len(b"</table:table>")]
        + b"</office:spreadsheet></office:body></office:document-content>"
    )


def _content_data(path: Path) -> bytes:
    """The bytes of `content.xml` of an `.ods` file: a zip with at most `MAX_TABLE_BYTES` of
    content. Raises `OdsError`. The bytes of the last files read are kept while the file stays
    the same (its size and time), so that the reads of one plan (its *Test* sheet, its cover and
    its sheet names) unpack it once."""
    try:
        st = path.stat()
    except OSError:
        return _read_data(path)
    return _cached_data(path.resolve(), st.st_size, st.st_mtime_ns)


@functools.lru_cache(maxsize=4)
def _cached_data(path: Path, size: int, mtime_ns: int) -> bytes:
    """`_read_data` of `path` as it is at `size` and `mtime_ns` (the key of the cache)."""
    return _read_data(path)


def _read_data(path: Path) -> bytes:
    try:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            if "mimetype" in names and (
                z.getinfo("mimetype").file_size > 1024 or z.read("mimetype").strip() != _MIMETYPE
            ):
                raise OdsError(f"{path.name}: the file is not an OpenDocument spreadsheet.")
            if "content.xml" not in names and "xl/workbook.xml" in names:  # VAL2-08
                raise OdsError(
                    f"{path.name}: the file is an Excel workbook (.xlsx). Save it as "
                    "OpenDocument spreadsheet (.ods), in Excel with File > Save As, and read "
                    "the .ods file."
                )
            if "content.xml" not in names:
                raise OdsError(f"{path.name}: the file has no content.xml.")
            if z.getinfo("content.xml").file_size > MAX_TABLE_BYTES:
                raise OdsError(f"{path.name}: the table is larger than 50 MB.")
            with z.open("content.xml") as fh:
                data = fh.read(MAX_TABLE_BYTES + 1)
    except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError, RuntimeError):
        raise OdsError(
            f"{path.name}: the file is not an .ods file (not a readable zip). Save the table as "
            "OpenDocument spreadsheet (.ods)."
        ) from None
    if len(data) > MAX_TABLE_BYTES:
        raise OdsError(f"{path.name}: the table is larger than 50 MB.")
    return data


def _content(path: Path, sheet_name: str | None = None) -> Element:
    """The parsed `content.xml` of an `.ods` file (`_content_data`), read with `defusedxml` (a
    DOCTYPE or an entity declaration is refused). With `sheet_name`, only that sheet when the cut
    is sure (`_one_sheet`); else the whole file."""
    from defusedxml import ElementTree as SafeET

    data = _content_data(path)
    part = _one_sheet(data, sheet_name) if sheet_name is not None else None
    if part is not None:
        try:
            return SafeET.fromstring(part, forbid_dtd=True)  # type: ignore[no-any-return]
        except Exception:  # noqa: S110 (a sheet that nests a table: read the whole file)
            pass
    try:
        root: Element = SafeET.fromstring(data, forbid_dtd=True)
    except Exception as exc:  # defusedxml raises its own errors and ParseError
        raise OdsError(
            f"{path.name}: content.xml cannot be read as safe XML ({type(exc).__name__})."
        ) from None
    return root


def _text(e: Element, where: str, depth: int = 0) -> str:
    """The text of a `text:p` element: its spans, spaces (`text:s`), tabs and line breaks."""
    if depth > 64:
        raise OdsError(f"{where}: the text of a cell is nested deeper than 64.")
    out = [e.text or ""]
    for child in e:
        if child.tag == _odf("text", "s"):
            try:
                n = int(child.get(_odf("text", "c"), "1"))
            except ValueError:
                n = 1
            out.append(" " * max(1, min(n, 1000)))
        elif child.tag == _odf("text", "tab"):
            out.append("\t")
        elif child.tag == _odf("text", "line-break"):
            out.append("\n")
        else:
            out.append(_text(child, where, depth + 1))
        out.append(child.tail or "")
    return "".join(out)


def _repeat(e: Element, attr: str, where: str) -> int:
    try:
        n = int(e.get(_odf("table", attr), "1"))
    except ValueError:
        raise OdsError(f"{where}: table:{attr} is not a whole number.") from None
    if n < 1:
        raise OdsError(f"{where}: table:{attr} is less than 1.")
    return n


# the name in the start tag of a sheet (`table:name="Test (2)"`), as LibreOffice writes it
_SHEET_NAME = re.compile(rb'\btable:name="([^"]*)"')


def ods_sheet_names(path: str | Path) -> list[str]:
    """The names of the sheets of an `.ods` table, in the order of the file. Raises
    `OdsError`. Only the start tags of the sheets are looked for, so that a big plan is not
    parsed whole for its sheet names (the status of a project asks for each plan); a file whose
    sheets are not written that way is parsed."""
    path = Path(path)
    data = _content_data(path)
    head = data.find(b"<office:")  # a DOCTYPE (and its entities) comes before the root
    prologue = data[:head] if head >= 0 else data
    if b"<!DOCTYPE" in prologue or b"<!ENTITY" in prologue:
        raise OdsError(f"{path.name}: content.xml cannot be read as safe XML (a DOCTYPE).")
    names: list[str] = []
    at = data.find(b"<table:table ")
    while at >= 0:
        end = data.find(b">", at)
        m = _SHEET_NAME.search(data, at, end) if end >= 0 else None
        if m is None:
            names = []
            break
        names.append(html.unescape(m.group(1).decode("utf-8", "replace")))
        at = data.find(b"<table:table ", end)
    if names:
        return names
    root = _content(path)
    return [t.get(_odf("table", "name")) or "" for t in root.iter(_odf("table", "table"))]


def visible_sheet(path: str | Path) -> str | None:
    """The name of the first sheet of an `.ods` table that is not hidden, or None when every
    sheet is hidden. A sheet is hidden when its table style says `table:display="false"` (as
    LibreOffice writes Format > Sheet > Hide). Raises `OdsError`."""
    path = Path(path)
    root = _content(path)
    style_tag, props_tag = _odf_style("style"), _odf_style("table-properties")
    hidden = {
        s.get(_odf_style("name"))
        for s in root.iter(style_tag)
        if s.get(_odf_style("family")) == "table"
        and any(t.get(_odf("table", "display")) == "false" for t in s.iter(props_tag))
    }
    hidden.discard(None)
    for t in root.iter(_odf("table", "table")):
        if t.get(_odf("table", "style-name")) not in hidden:
            return t.get(_odf("table", "name")) or ""
    return None


def _odf_style(name: str) -> str:
    return f"{{urn:oasis:names:tc:opendocument:xmlns:style:1.0}}{name}"


def sheet_names(path: str | Path) -> list[str]:
    """The names of the sheets of an `.ods` table, in their order. Raises `OdsError`."""
    return ods_sheet_names(path)


# The sheets read within `reading_once`, by the file (its full path, size and time) and the sheet
# name: the rows and the error that ended the read (None: the sheet was read to its end).
_Read = tuple[list[tuple[int, list[str]]], "OdsError | None"]
_ONCE: ContextVar[dict[tuple[Path, str | None, int, int], _Read] | None] = ContextVar(
    "hds_ods_rows_once", default=None
)


@contextlib.contextmanager
def reading_once() -> Iterator[None]:
    """Within it, `ods_rows` parses each sheet of a file once while the file stays the same (its
    size and time) and gives the rows it read again to the next reader of that sheet, with the
    same error at the same place. The project report reads the plan of each harness for the
    status table, for the values to fill in and for the retest (R204). A nested use keeps the
    rows of the outer one; the rows are dropped at its end. Only the thread that entered it
    reads this way."""
    token = _ONCE.set({}) if _ONCE.get() is None else None
    try:
        yield
    finally:
        if token is not None:
            _ONCE.reset(token)


def ods_rows(path: str | Path, sheet_name: str | None = None) -> Iterator[tuple[int, list[str]]]:
    """The rows of the first sheet of an `.ods` table, or of the sheet named `sheet_name`: (row
    number in the sheet, cells). Repeated cells and rows are expanded; empty cells at the end of a
    row and empty rows give no cells, so an empty row is not yielded (the row numbers still count
    it). Raises `OdsError` (also when there is no sheet of that name). Within `reading_once` a
    sheet read before is not parsed again."""
    path = Path(path)
    once = _ONCE.get()
    key = None
    if once is not None:
        try:
            st = path.stat()
        except OSError:
            pass
        else:
            key = (path.resolve(), sheet_name, st.st_size, st.st_mtime_ns)
    if once is None or key is None:
        yield from _ods_rows(path, sheet_name)
        return
    read = once.get(key)
    if read is None:
        rows: list[tuple[int, list[str]]] = []
        error = None
        try:
            rows.extend(_ods_rows(path, sheet_name))
        except OdsError as exc:
            error = exc
        read = once[key] = (rows, error)
    for n, cells in read[0]:
        yield n, list(cells)
    if read[1] is not None:
        raise OdsError(*read[1].args)


def _ods_rows(path: Path, sheet_name: str | None) -> Iterator[tuple[int, list[str]]]:
    """`ods_rows`, read from the file."""
    root = _content(path, sheet_name)
    tables = root.iter(_odf("table", "table"))
    if sheet_name is None:
        sheet = next(tables, None)
    else:
        sheet = next((t for t in tables if t.get(_odf("table", "name")) == sheet_name), None)
    if sheet is None:
        if sheet_name is not None:
            raise OdsError(f"{path.name}: the file has no sheet {sheet_name}.")
        raise OdsError(f"{path.name}: the file has no sheet.")
    row_tag = _odf("table", "table-row")
    cell_tags = (_odf("table", "table-cell"), _odf("table", "covered-table-cell"))
    n = 0
    given = 0  # the rows with text yielded so far
    for row in sheet.iter(row_tag):
        where = f"{path.name}, row {n + 1}"
        times = _repeat(row, "number-rows-repeated", where)
        cells: list[str] = []
        empty = 0  # empty cells not yet added: added only when a cell with text follows
        for cell in row:
            if cell.tag not in cell_tags:
                continue
            count = _repeat(cell, "number-columns-repeated", where)
            text = "\n".join(_text(p, where) for p in cell.findall(_odf("text", "p")))
            if not text:
                empty += count
                continue
            if len(cells) + empty + count > MAX_TABLE_CELLS:
                raise OdsError(f"{where}: the row has more than {MAX_TABLE_CELLS} cells.")
            cells += [""] * empty + [text] * count
            empty = 0
        if cells:
            if given + times > MAX_TABLE_ROWS:
                raise OdsError(f"{where}: the sheet has more than {MAX_TABLE_ROWS} rows.")
            given += times
            for k in range(times):
                yield n + k + 1, list(cells)
        n += times
