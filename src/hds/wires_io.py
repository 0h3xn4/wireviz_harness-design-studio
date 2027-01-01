# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Wire lists in and out: CSV, TSV (also pasted text), XLSX and ODS in; CSV and TSV out.

One row is one wire. The columns are `COLUMNS` (the same as the Wires table of the Workbench);
the header is matched without case, and a few other names are accepted (`Color`, `Part ID`, ...).
A file names a column with `header` (`HEADERS`): the column `Signal` is written `Wire label`,
the WireViz wire label, so that it is not taken for the signal of a pin; `Signal` is still read.
`From` and `To` are `connector:pin` (`J1:3`); a splice may be named alone (`S1`). A wire that the
`.yml` writes in two connection sets is one row (`HarnessDoc.joined_wires`).

The Colour column holds the colour that WireViz draws (also from a `color_code`). The Length
column holds the length of the cable with its unit (`1.5 m`, `1500 mm`). A length cell may give
mm, cm or m; it is converted into the unit of the cable. A cell without a unit is in the unit of
the cable; for a cable that is not in m, it is a problem (write the unit). A gauge cell needs its
unit (`0.5 mm2`, `24 AWG`).

The export adds the read-only columns `READ_ONLY_COLUMNS`: the signal (pin label) of the From
pin and of the To pin, and the printed label of the wire (sidecar `label`). On import, a cell of
these columns must hold the value of the document (an empty cell is not checked), else the row
has a problem: the wire list does not set them.

When a connector has rows in the sidecar (`connectors.<c>.rows`), the export adds the columns
`ROW_COLUMNS`: the row of the From pin and of the To pin on the face of its connector, empty for a
pin in no row. The wire list does not set rows: on import, a cell of these columns must hold the
row that the sidecar gives (an empty cell is not checked), else the row has a problem. So an
import never loses rows and never makes rows up.

When a wire has an EMC class in the sidecar (`wires.<cable>.<wire>.emc_class`), the export adds
the column `EMC_COLUMN`. An import sets the class from it, as it sets Part and Note.

Applying a list is all or nothing: the rows go into a copy of the document, and the document
changes only when no row has a problem and WireViz accepts the result. A row that matches a wire
of the document (same ends, and the same cable when one is given) updates that wire; any other
row adds a wire. A column that is not in the file leaves its values as they are; an empty cell
clears the value. Nothing is filled in that the list does not hold, with one exception: given
the types of the project (`types`), a wire that has no colour after its row and ends on a pin of
a connector with a pigtail colour code (sidecar `pigtail`, roadmap R94) gets the colour of that
pin from the code (`hds.pigtail.fill_wire`); a colour that the row gives is kept.

`rename_signals` applies the project signal map (`config/naming.json` `signal_map`, team name ->
project name) to the rows before they are applied, and lists each rename. Without the file (or
with a placeholder file) nothing is renamed."""

from __future__ import annotations

import copy
import csv
import io
import re
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from hds.adapter import HarnessError
from hds.config import colour_code
from hds.drawn_texts import new_text_problems
from hds.meta import MetaError
from hds.odf_read import OdsError, ods_rows
from hds.pigtail import fill_wire
from hds.pins import PinSpecError, check_dashes, range_items
from hds.vocabulary import Types
from hds.yaml_writer import (
    DocError,
    HarnessDoc,
    Wire,
    cable_length,
    cable_length_unit,
    check_colour,
    check_gauge,
    length_number,
    parse_length,
)

COLUMNS = ("From", "To", "Cable", "Signal", "Colour", "Gauge", "Length", "Part", "Note")
ROW_COLUMNS = ("From pin row", "To pin row")  # read only: the rows are in the sidecar
EMC_COLUMN = "EMC class"  # the sidecar emc_class of the wire: exported only when a wire has one
# read only: the pin labels of the two ends and the sidecar label of the wire (AUD-22)
READ_ONLY_COLUMNS = ("From signal", "To signal", "Printed label")
# the text that a file and a table show for a column, where it is not the name of the column
HEADERS = {"Signal": "Wire label"}

# column -> WireRow attribute
_ATTR = {
    "From": "from_end",
    "To": "to_end",
    "Cable": "cable",
    "Signal": "signal",
    "Colour": "colour",
    "Gauge": "gauge",
    "Length": "length",
    "Part": "part",
    "Note": "note",
    "EMC class": "emc_class",
    "From pin row": "from_row",
    "To pin row": "to_row",
    "From signal": "from_signal",
    "To signal": "to_signal",
    "Printed label": "printed_label",
}

_ALIASES = {
    "From": ("from", "a", "end a", "from pin", "source"),
    "To": ("to", "b", "end b", "to pin", "destination", "target"),
    "Cable": ("cable", "cable id", "bundle"),
    "Signal": ("signal", "wire label", "wirelabel", "net"),
    "Colour": ("colour", "color", "colour code", "color code"),
    "Gauge": ("gauge", "cross section", "size"),
    "Length": ("length", "length m", "length (m)"),
    "Part": ("part", "part id", "part no", "part number", "pn"),
    "Note": ("note", "notes", "comment", "remark"),
    "EMC class": ("emc class", "emc"),
    "From pin row": ("from pin row", "from row"),
    "To pin row": ("to pin row", "to row"),
    "From signal": ("from signal", "from pin signal"),
    "To signal": ("to signal", "to pin signal"),
    "Printed label": ("printed label", "wire marker"),
}
_HEADER = {alias: col for col, names in _ALIASES.items() for alias in names}


def header(column: str) -> str:
    """The text of the header of `column` in a file or a table (`HEADERS`)."""
    return HEADERS.get(column, column)


class WiresError(ValueError):
    """The wire list cannot be read at all (file, format or header). The message says why."""


@dataclass(frozen=True)
class WireRow:
    """One row of a wire list. `None`: the column is not in the list; `""`: an empty cell."""

    from_end: str | None = None
    to_end: str | None = None
    cable: str | None = None
    signal: str | None = None
    colour: str | None = None
    gauge: str | None = None
    length: str | None = None
    part: str | None = None
    note: str | None = None
    emc_class: str | None = None
    from_row: str | None = None
    to_row: str | None = None
    from_signal: str | None = None
    to_signal: str | None = None
    printed_label: str | None = None
    line: int = 0  # row number in the source (1 = the first line), for the messages

    def cells(self) -> list[str]:
        """The values in `COLUMNS` order, an absent value as ""."""
        return self.cells_of(COLUMNS)

    def cells_of(self, columns: Sequence[str]) -> list[str]:
        """The values of `columns` (names of `COLUMNS`, `EMC_COLUMN`, `READ_ONLY_COLUMNS` and
        `ROW_COLUMNS`), an absent one as ""."""
        return [getattr(self, _ATTR[c]) or "" for c in columns]


@dataclass(frozen=True)
class WireImport:
    problems: list[str]
    added: int = 0
    updated: int = 0
    filled: int = 0  # wires that got the colour of their pigtail pin (R94)
    # the gauge or length of a cable that the rows changed: `C1: length 0.8 m -> 0.9 m`. Each
    # wire of the cable takes it, but only the first row is counted as changed (CHK-B11)
    cables: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        return not self.problems


# ---- reading ----------------------------------------------------------------------------------
def _key(cell: str) -> str:
    return re.sub(r"[\s_\-.]+", " ", cell.strip().lower()).strip()


def _cell(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def rows_from_table(table: Iterable[Sequence[object]]) -> list[WireRow]:
    """Rows from a table of cells. The first non-empty line is the header when one of its cells
    is a known column name; else the columns are taken in `COLUMNS` order."""
    return _rows_from_lines(enumerate(table, start=1))


def _rows_from_lines(table: Iterable[tuple[int, Sequence[object]]]) -> list[WireRow]:
    """`rows_from_table` of numbered lines (line number, cells), for a reader that skips empty
    lines but keeps their numbers (`hds.odf_read.ods_rows`)."""
    lines = [(n, [_cell(v) for v in row]) for n, row in table]
    lines = [(n, cells) for n, cells in lines if any(cells)]
    if not lines:
        return []
    first = lines[0][1]
    if any(_key(c) in _HEADER for c in first):
        unknown = [c for c in first if c and _key(c) not in _HEADER]
        if unknown:
            names = ", ".join(repr(c) for c in unknown)
            known = ", ".join(
                header(c) for c in (*COLUMNS, EMC_COLUMN, *READ_ONLY_COLUMNS, *ROW_COLUMNS)
            )
            raise WiresError(f"Unknown column {names}; the columns are {known}.")
        cols = [_HEADER.get(_key(c)) for c in first]
        named = [c for c in cols if c]
        twice = sorted({c for c in named if named.count(c) > 1})
        if twice:
            raise WiresError(f"The column {', '.join(twice)} is given twice.")
        if "From" not in named and "To" not in named:
            raise WiresError("The list has no From and no To column.")
        body = lines[1:]
    else:
        cols = list(COLUMNS)
        body = lines
        for n, cells in body:
            _check_headerless(n, cells)
    out = []
    for n, cells in body:
        extra = [c for c in cells[len(cols) :] if c]
        if extra:
            raise WiresError(f"Row {n}: more cells than columns.")
        values: dict[str, Any] = {}
        for i, col in enumerate(cols):
            if col:
                values[_ATTR[col]] = cells[i] if i < len(cells) else ""
        out.append(WireRow(**values, line=n))
    return out


_END = re.compile(r"^[^:\s]+(:\S+)?$")  # connector:pin, or a splice by its name
_AMOUNT = re.compile(r"^\d+([.,]\d+)?(\s*\S+)?$")  # a number, with or without a unit


def _fits(column: str, cell: str) -> bool:
    """Whether `cell` can be a value of `column` (an empty cell always can)."""
    if not cell:
        return True
    if column in ("From", "To"):
        return bool(_END.match(cell))
    if column == "Cable":
        return ":" not in cell
    if column == "Colour":
        return colour_code(cell)
    if column in ("Gauge", "Length"):
        return bool(_AMOUNT.match(cell))
    return True


def _check_headerless(n: int, cells: Sequence[str]) -> None:
    """Rows without a header row are read in the order of `COLUMNS`. A row whose cells do not
    fit that order (a pin end in the Cable column, a name in the Colour column) is refused with
    the ask for a header row, rather than read into the wrong columns (AUD-53)."""
    for col, cell in zip(COLUMNS, cells, strict=False):
        if not _fits(col, cell):
            order = ", ".join(header(c) for c in COLUMNS)
            raise WiresError(
                f"Row {n}: the rows have no header row, so they are read in the order {order}; "
                f"but {cell!r} cannot be the {header(col)}. Copy the header row with the rows, "
                "so that each column is read as what it is."
            )


def _delimiter(text: str) -> str:
    sample = "\n".join(text.splitlines()[:20])
    try:
        return csv.Sniffer().sniff(sample, delimiters="\t,;").delimiter
    except csv.Error:
        first = sample.split("\n", 1)[0]
        if "\t" in first:
            return "\t"
        return ";" if first.count(";") > first.count(",") else ","


def parse_wire_text(text: str, delimiter: str | None = None) -> list[WireRow]:
    """Rows from CSV or TSV text (also text pasted from a spreadsheet); the delimiter is found
    when it is not given."""
    text = text.lstrip("﻿")
    if not text.strip():
        return []
    reader = csv.reader(io.StringIO(text), delimiter=delimiter or _delimiter(text))
    return rows_from_table(reader)


def _read_xlsx(path: Path) -> list[WireRow]:
    import openpyxl  # lazy: only for .xlsx

    try:
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    except Exception as exc:  # openpyxl raises many kinds for a bad file
        raise WiresError(f"{path.name}: not a readable .xlsx file ({exc}).") from exc
    try:
        ws = wb.active
        if ws is None:
            raise WiresError(f"{path.name}: the workbook has no sheet.")
        return rows_from_table(ws.iter_rows(values_only=True))
    finally:
        wb.close()


def _read_ods(path: Path) -> list[WireRow]:
    """Rows from the first sheet of an `.ods` file, read with the safe reader of the library
    (`hds.odf_read`); a row number of a problem is the row of the sheet."""
    try:
        return _rows_from_lines(ods_rows(path))
    except OdsError as exc:
        raise WiresError(str(exc)) from None
    except OSError as exc:
        raise WiresError(f"{path.name}: {exc}") from exc


def read_wires(path: str | Path) -> list[WireRow]:
    """Rows from a `.csv`, `.tsv` / `.txt`, `.xlsx` / `.xlsm` or `.ods` file (the first sheet of a
    workbook)."""
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix in (".xlsx", ".xlsm"):
        return _read_xlsx(p)
    if suffix == ".ods":
        return _read_ods(p)
    if suffix not in (".csv", ".tsv", ".txt"):
        raise WiresError(f"{p.name}: read .csv, .tsv, .xlsx or .ods files.")
    try:
        text = p.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        raise WiresError(f"{p.name}: {exc}") from exc
    return parse_wire_text(text, "\t" if suffix == ".tsv" else None)


# ---- writing ----------------------------------------------------------------------------------
def _num(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else str(v)


def _gauge_text(c: dict[str, Any]) -> str:
    g = c.get("gauge")
    if g is None or g == "":
        return ""
    if isinstance(g, str):
        return g
    unit = str(c.get("gauge_unit") or "mm2")
    return f"{_num(g)} {unit}"


def _length_text(c: dict[str, Any]) -> str:
    """The length of a cable with its unit (`1.5 m`, `1500 mm`), as WireViz reads it."""
    v = c.get("length")
    if v is None or v == "":
        return ""
    if isinstance(v, str):
        return v.strip() if " " in v.strip() else f"{v.strip()} m"
    return f"{_num(v)} {c.get('length_unit') or 'm'}"


def _end_text(cid: str | None, pin: str | None) -> str:
    return "" if cid is None else f"{cid}:{pin}"


def has_rows(doc: HarnessDoc) -> bool:
    """True when a connector of the document has rows in the sidecar."""
    return any(rec.rows is not None for rec in doc.meta.connectors.values())


def has_emc_class(doc: HarnessDoc) -> bool:
    """True when a wire of the document has an EMC class in the sidecar."""
    return any(rec.emc_class for wires in doc.meta.wires.values() for rec in wires.values())


def export_columns(doc: HarnessDoc) -> tuple[str, ...]:
    """The columns of an export: `COLUMNS`, `READ_ONLY_COLUMNS`, `EMC_COLUMN` when a wire has
    an EMC class, and `ROW_COLUMNS` when a connector has rows."""
    emc = (EMC_COLUMN,) if has_emc_class(doc) else ()
    return (*COLUMNS, *READ_ONLY_COLUMNS, *emc, *(ROW_COLUMNS if has_rows(doc) else ()))


def _meta_cell(value: object) -> str:
    """A sidecar value as `WireMeta.to_dict` gives it, as cell text ("" for none)."""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value or "")


def doc_to_rows(doc: HarnessDoc, wires: Sequence[Wire] | None = None) -> list[WireRow]:
    """Every wire of the document as a row (in the order of the document): one row for each of
    `wires`, by default `doc.joined_wires()` (a wire of two connection sets is one row). The
    values of a cable and the rows of a connector are read once, not once per wire (a harness
    of 20,000 wires, REQ-PERF-01)."""
    rows_of: dict[str, Any] = {}  # connector -> its pin rows (None: none)

    def pin_row(cid: str | None, pin: str | None) -> str:
        if cid is None:
            return ""
        if cid not in rows_of:
            rows_of[cid] = doc.meta.connector(cid).rows
        layout = rows_of[cid]
        row = layout.row_of(pin) if layout is not None else None
        return "" if row is None else str(row)

    signals_of: dict[str, dict[str, str]] = {}  # connector -> pin -> pin label

    def pin_signal(cid: str | None, pin: str | None) -> str:
        if cid is None or pin is None:
            return ""
        if cid not in signals_of:
            signals_of[cid] = doc.signals(cid)
        return signals_of[cid].get(pin, "")

    cable_text: dict[str, tuple[str, str, list[str]]] = {}  # cable -> (gauge, length, colours)
    out = []
    for n, w in enumerate(doc.joined_wires() if wires is None else wires, start=2):
        c = doc.cables[w.cable]
        if w.cable not in cable_text:
            cable_text[w.cable] = (_gauge_text(c), _length_text(c), doc.wire_colours(w.cable))
        gauge, length, colours = cable_text[w.cable]
        i = w.wire - 1
        labels = c.get("wirelabels", [])
        signal = labels[i] if i < len(labels) and labels[i] else None
        colour = colours[i] if i < len(colours) and colours[i] else None
        rec = doc.meta.wires.get(w.cable, {}).get(str(w.wire))  # WireMeta or None
        out.append(
            WireRow(
                from_end=_end_text(w.from_connector, w.from_pin),
                to_end=_end_text(w.to_connector, w.to_pin),
                cable=w.cable,
                signal=str(signal or ""),
                colour=str(colour or ""),
                gauge=gauge,
                length=length,
                part=_meta_cell(rec.part_id) if rec is not None else "",
                note=_meta_cell(rec.note) if rec is not None else "",
                emc_class=_meta_cell(rec.emc_class) if rec is not None else "",
                from_row=pin_row(w.from_connector, w.from_pin),
                to_row=pin_row(w.to_connector, w.to_pin),
                from_signal=pin_signal(w.from_connector, w.from_pin),
                to_signal=pin_signal(w.to_connector, w.to_pin),
                printed_label=_meta_cell(rec.label) if rec is not None else "",
                line=n,
            )
        )
    return out


def export_wires(doc: HarnessDoc, path: str | Path) -> Path:
    """Write the wires as `.csv` (comma) or `.tsv` (tab), with the header of
    `export_columns`."""
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix not in (".csv", ".tsv"):
        raise WiresError(f"{p.name}: write .csv or .tsv files.")
    buf = io.StringIO()
    w = csv.writer(buf, delimiter="\t" if suffix == ".tsv" else ",", lineterminator="\n")
    columns = export_columns(doc)
    w.writerow([header(c) for c in columns])
    for row in doc_to_rows(doc):
        w.writerow(row.cells_of(columns))
    p.write_text(buf.getvalue(), encoding="utf-8", newline="")
    return p


def wires_text(doc: HarnessDoc) -> str:
    """The wires as TSV text with the header (for the clipboard)."""
    lines = ["\t".join(header(c) for c in COLUMNS)]
    lines += ["\t".join(r.cells()) for r in doc_to_rows(doc)]
    return "\n".join(lines) + "\n"


# ---- applying ---------------------------------------------------------------------------------
def _parse_end(doc: HarnessDoc, text: str | None, what: str) -> tuple[str, str] | None:
    t = (text or "").strip()
    if not t:
        return None
    cid, sep, pin = t.partition(":")
    cid, pin = cid.strip(), pin.strip()
    if cid not in doc.connectors:
        raise DocError(f"{what}: there is no connector {cid}.")
    if not sep:
        if doc.connectors[cid].get("style") != "simple":
            raise DocError(f"{what}: write connector:pin, such as {cid}:1.")
        pin = "1"
    if pin not in doc.pins(cid):
        raise DocError(f"{what}: {cid} has no pin {pin}.")
    return cid, pin


def _check_row(doc: HarnessDoc, end: tuple[str, str] | None, cell: str | None, what: str) -> None:
    """A Pin row cell must hold the row that the sidecar gives; an empty cell is not checked.
    The wire list never sets or clears rows."""
    text = (cell or "").strip()
    if not text:
        return
    if end is None:
        raise DocError(f"{what}: the wire has no pin at this end; leave the cell empty.")
    cid, pin = end
    layout = doc.meta.connector(cid).rows
    row = layout.row_of(pin) if layout is not None else None
    if row is None:
        if layout is None:
            why = f"connector {cid} has no rows in the sidecar (connectors.{cid}.rows)"
        else:
            why = f"{cid}:{pin} is in no row of the sidecar connectors.{cid}.rows"
        raise DocError(
            f"{what}: {why}. The wire list does not set rows: leave the cell empty, or give the "
            "rows in the sidecar."
        )
    if text != str(row):
        raise DocError(
            f"{what}: {cid}:{pin} is in row {row} of the sidecar connectors.{cid}.rows, not in "
            f"row {text}. The wire list does not change rows: change them in the sidecar."
        )


def _check_same(end: tuple[str, str] | None, cell: str | None, what: str, value: str) -> None:
    """A cell of a read-only column (`READ_ONLY_COLUMNS`) must hold `value`, the value of the
    document; an empty cell is not checked."""
    text = (cell or "").strip()
    if not text or text == value:
        return
    if what == "Printed label":
        raise DocError(
            f"{what}: the wire has the printed label {value or 'none'}, not {text}. The wire "
            "list does not set it: change it in the sidecar (wires.<cable>.<wire>.label)."
        )
    if end is None:
        raise DocError(f"{what}: the wire has no pin at this end; leave the cell empty.")
    raise DocError(
        f"{what}: {end[0]}:{end[1]} has the signal {value or 'none'}, not {text}. The wire list "
        "does not set pin labels: change them on the connector."
    )


def _length(text: str) -> str:
    """A length cell in its checked form: `1.5 m`, `450 mm`, or a number without a unit."""
    number, unit = parse_length(text)
    value = _num(length_number(number))
    return f"{value} {unit}" if unit else value


def _same_length(c: dict[str, Any], text: str) -> bool:
    """True when the length cell `text` gives the cable `c` the length that it has."""
    current = _length_text(c)
    if not text or not current:
        return text == current
    return _same_lengths(c, text, current)


def _check_unit(c: dict[str, Any] | None, cable: str, text: str | None) -> None:
    """A length cell without a unit is refused for a cable whose length is not in m (D3)."""
    t = (text or "").strip()
    unit = cable_length_unit(c) if c is not None else None
    if not t or unit in (None, "m") or parse_length(t)[1] is not None:
        return
    raise DocError(
        f"the length '{t}' has no unit and cable {cable} is in {unit}; write {t} {unit}, or the "
        "unit you mean (mm, cm or m)."
    )


def _wanted(row: WireRow, old: dict[str, str] | None = None) -> dict[str, str]:
    """The checked values of the columns the row holds ("" clears a value). A cell that holds
    the text the wire has already (`old`, as `doc_to_rows` writes it) is left out unchecked: a
    list made by `export_wires` applies to its own document without a change."""
    out: dict[str, str] = {}
    checks: dict[str, tuple[str, Any]] = {
        "signal": ("signal", str.strip),
        "colour": ("colour", check_colour),
        "gauge": ("gauge", check_gauge),
        "length": ("length", _length),
        "part": ("part_id", str.strip),
        "note": ("note", str.strip),
        "emc_class": ("emc_class", str.strip),
    }
    for attr, (key, check) in checks.items():
        cell: str | None = getattr(row, attr)
        if cell is None or (old is not None and cell.strip() == old[key]):
            continue
        out[key] = check(cell) if cell.strip() else ""
    return out


def _texts(doc: HarnessDoc, cable: str, wire: int) -> dict[str, str]:
    """The values of a wire as `doc_to_rows` writes them."""
    c = doc.cables[cable]
    f = doc.wire_fields(cable, wire)
    return {
        "signal": str(f["signal"] or ""),
        "colour": str(f["colour"] or ""),
        "gauge": _gauge_text(c),
        "length": _length_text(c),
        "part_id": str(f.get("part_id") or ""),
        "note": str(f.get("note") or ""),
        "emc_class": str(f.get("emc_class") or ""),
    }


def _norm(check: Any, text: str) -> str:
    """A gauge or length in its checked form, or the text when it is not one (units WireViz
    holds but the list cannot set, such as ft)."""
    t = text.strip()
    try:
        return str(check(t)) if t else ""
    except DocError:
        return t


def _current(doc: HarnessDoc, cable: str, wire: int) -> dict[str, str]:
    """The values of a wire in the checked form, to compare with the wanted ones."""
    out = _texts(doc, cable, wire)
    out["colour"] = out["colour"].upper()
    out["gauge"] = _norm(check_gauge, out["gauge"])
    out["length"] = _norm(_length, out["length"])
    return out


def _same(key: str, new: str, old: str) -> bool:
    return new == old


def _same_lengths(c: dict[str, Any], first: str, second: str) -> bool:
    """True when two length cells give the cable `c` the same length."""
    if first == second:
        return True
    try:
        return cable_length(c, first) == cable_length(c, second)
    except DocError:
        return False


def _pin_signal(doc: HarnessDoc, end: tuple[str, str] | None) -> str:
    return "" if end is None else doc.signals(end[0]).get(end[1], "")


def _match(
    doc: HarnessDoc,
    a: tuple[str, str] | None,
    b: tuple[str, str] | None,
    cable: str,
    taken: set[tuple[str, int]],
) -> tuple[str, int] | None:
    for w in doc.joined_wires():
        if (w.cable, w.wire) in taken or (cable and w.cable != cable):
            continue
        ends = (
            None if w.from_connector is None else (w.from_connector, str(w.from_pin)),
            None if w.to_connector is None else (w.to_connector, str(w.to_pin)),
        )
        if ends in ((a, b), (b, a)):
            return w.cable, w.wire
    return None


def _row_ends(work: HarnessDoc, row: WireRow) -> tuple[tuple[str, str] | None, ...]:
    """The From and To ends of a row, checked against the pin rows and signals that it gives."""
    a = _parse_end(work, row.from_end, "From")
    b = _parse_end(work, row.to_end, "To")
    if a is None and b is None:
        raise DocError("give From or To (connector:pin).")
    _check_row(work, a, row.from_row, "From pin row")
    _check_row(work, b, row.to_row, "To pin row")
    _check_same(a, row.from_signal, "From signal", _pin_signal(work, a))
    _check_same(b, row.to_signal, "To signal", _pin_signal(work, b))
    return a, b


class _RowApply:
    """The rows applied one after the other to `work`, a copy of the document: the wires that
    rows have matched or added, the gauge and length that rows gave each cable, the counts."""

    def __init__(self, work: HarnessDoc, types: Types | None = None) -> None:
        self.work = work
        self.types = types  # the pigtail colour codes of the project (R94); None: no fill
        self.seen: dict[tuple[str, str], tuple[str, int]] = {}  # (cable, key) -> (value, row)
        self.taken: set[tuple[str, int]] = set()
        self.added = self.updated = self.filled = 0

    def apply(self, row: WireRow) -> None:
        """Match the row to a wire (by its ends, and its cable when given) and change that wire,
        or add a new one. `DocError` or `MetaError` with the problem of the row."""
        work = self.work
        a, b = _row_ends(work, row)
        cable = (row.cable or "").strip()
        found = _match(work, a, b, cable, self.taken)
        label = "" if found is None else str(work.meta.wire(*found).label or "")
        _check_same(None, row.printed_label, "Printed label", label)
        wanted = _wanted(row, None if found is None else _texts(work, *found))
        if "length" in wanted:
            name = found[0] if found is not None else cable
            _check_unit(work.cables.get(name), name, wanted["length"])
        if found is not None:
            self._update(found, wanted)
            target = found
        else:
            given = {k: v for k, v in wanted.items() if v}
            target = work.add_wire(a, b, cable=cable or None, **given)
            self.added += 1
        self.taken.add(target)
        self._one_value_per_cable(row, target[0])
        if self.types is not None and fill_wire(work, self.types, *target) is not None:
            self.filled += 1

    def _update(self, found: tuple[str, int], wanted: Mapping[str, str]) -> None:
        """Set the values of the matched wire that differ from the wanted ones."""
        work = self.work
        old = _current(work, *found)
        change: dict[str, Any] = {
            k: v
            for k, v in wanted.items()
            if not (
                _same_length(work.cables[found[0]], v) if k == "length" else _same(k, v, old[k])
            )
        }
        if change:
            work.set_wire(found[0], found[1], **change)
            self.updated += 1

    def _one_value_per_cable(self, row: WireRow, cable: str) -> None:
        """A cable has one gauge and one length: a row that gives another one than an earlier
        row of the same cable is a `DocError`."""
        for key, check in (("gauge", check_gauge), ("length", _length)):
            cell: str | None = getattr(row, key)
            if cell is None:
                continue
            value = _norm(check, cell)
            prev = self.seen.setdefault((cable, key), (value, row.line))
            if key == "length" and prev[0] and value:
                same = _same_lengths(self.work.cables[cable], prev[0], value)
            else:
                same = prev[0] == value
            if not same:
                raise DocError(
                    f"the {key} of cable {cable} is '{prev[0] or 'empty'}' in row "
                    f"{prev[1]} and '{value or 'empty'}' here; a cable has one {key}."
                )


def apply_rows(doc: HarnessDoc, rows: Sequence[WireRow], types: Types | None = None) -> WireImport:
    """Apply the rows to `doc`, all or nothing (see the module). The result names every problem;
    `doc` changes only when there is none. With `types`, a wire without a colour on a pigtail pin
    gets the colour of its code (R94)."""
    run = _RowApply(doc.copy(), types)
    problems: list[str] = []
    for row in rows:
        try:
            run.apply(row)
        except (DocError, MetaError) as exc:
            where = f"Row {row.line}" if row.line else "Row"
            problems.append(f"{where}: {exc}")
    if not problems:
        try:
            run.work.check()
        except HarnessError as exc:
            problems.append(f"WireViz refuses the result: {exc}")
    if not problems:  # a text that Graphviz cannot draw, as the Workbench refuses it (VAL2-01)
        problems += _undrawable(doc.data, run.work.data, rows)
    if problems:
        return WireImport(problems)
    cables = tuple(_cable_changes(doc, run.work))
    doc.data = run.work.data
    doc.meta = run.work.meta
    return WireImport([], run.added, run.updated, run.filled, cables)


def _undrawable(
    before: dict[str, Any], after: dict[str, Any], rows: Sequence[WireRow]
) -> list[str]:
    """One problem for each text that the rows add and that Graphviz cannot draw (`A & B`,
    `hds.drawn_texts`): upstream WireViz could no longer draw the harness. It names the first
    row with a cell of that text."""
    out = []
    for problem in new_text_problems(before, after):
        text = problem.text.strip()
        line = next((r.line for r in rows if text in (c.strip() for c in r.cells()) and r.line), 0)
        out.append(f"{f'Row {line}: ' if line else ''}{problem.message()}.")
    return out


def _cable_changes(before: HarnessDoc, after: HarnessDoc) -> Iterator[str]:
    """`C1: length 0.8 m -> 0.9 m` for each gauge and length of a cable that was there before
    and changed (a new cable: its wires are counted as added)."""
    for name, c in after.cables.items():
        old = before.cables.get(name)
        if old is None:
            continue
        for key, text in (("gauge", _gauge_text), ("length", _length_text)):
            was, now = text(old), text(c)
            if was != now:
                yield f"{name}: {key} {was or 'none'} -> {now or 'none'}"


def rename_signals(
    rows: Sequence[WireRow], names: Mapping[str, str]
) -> tuple[list[WireRow], list[str]]:
    """The rows with each Signal cell that is a team name of `names` (the whole cell, outer spaces
    left out) set to its project name, and one line for each rename (`Row 3: signal TX_A ->
    UART1_TX`). Each name is renamed once: the map has no chains (`hds.config`)."""
    out: list[WireRow] = []
    renames: list[str] = []
    for row in rows:
        cell = (row.signal or "").strip()
        new = names.get(cell) if cell else None
        if new is None:
            out.append(row)
            continue
        out.append(replace(row, signal=new))
        where = f"Row {row.line}" if row.line else "Row"
        renames.append(f"{where}: signal {cell} -> {new}")
    return out, renames


def rows_to_doc(doc: HarnessDoc, rows: Sequence[WireRow]) -> list[str]:
    """Apply the rows to `doc` (all or nothing); the problems, an empty list when applied."""
    return apply_rows(doc, rows).problems


# ---- connect pins with lists and ranges ---------------------------------------------------------
MAX_ITEMS = 1000  # the most pins or wires that one list can give
_LIST_SPLIT = re.compile(r"[,;\s]+")
_LIST_ITEM = re.compile(r"^[A-Za-z0-9_]+$")


def parse_list(text: str) -> list[str]:
    """The items of a list as a person types it for pins or wires, in the order typed: a list
    (`1,2,5`), a range (`1-4`, `A1-A4`), a range from high to low (`24-19`) or a mixture
    (`1-3,7`). Commas, semicolons and spaces separate the items. A range keeps the leading
    zeros of its numbers (`01-03`). An empty text gives no item. The ranges follow the one rule
    of *Add connector* (`hds.pins.range_items`). Raises `DocError` for an item that is not a
    name, a dash typo (`1–4`, `1 - 4`, `-3`), a range of two prefixes (`A1-B3`), an item listed
    twice, or a list of more than `MAX_ITEMS` items. Pure function: no document, no Qt."""
    out: list[str] = []
    try:
        check_dashes(text or "")
        for item in (t for t in _LIST_SPLIT.split(text or "") if t):
            expanded = range_items(item, MAX_ITEMS)
            if expanded is not None:
                out += expanded
            elif _LIST_ITEM.match(item):
                out.append(item)
            else:
                raise DocError(f"'{item}' is not a name, a list or a range (1,2,5 or 1-4).")
            if len(out) > MAX_ITEMS:
                raise DocError(f"The list has more than {MAX_ITEMS} items.")
    except PinSpecError as exc:
        raise DocError(str(exc)) from None
    seen: set[str] = set()
    for item in out:
        if item in seen:
            raise DocError(f"'{item}' is in the list twice.")
        seen.add(item)
    return out


def parse_wire_numbers(text: str) -> list[int]:
    """The wire numbers of a list (`parse_list`): whole numbers from 1."""
    out: list[int] = []
    for item in parse_list(text):
        if not item.isdigit() or int(item) < 1:
            raise DocError(f"'{item}' is not a wire number; write whole numbers from 1.")
        n = int(item)
        if n in out:
            raise DocError(f"Wire {n} is in the list twice.")
        out.append(n)
    return out


@dataclass(frozen=True)
class PinLink:
    """One wire that `plan_links` proposes: From pin, cable and wire number, To pin."""

    from_end: tuple[str, str]
    cable: str
    wire: int
    to_end: tuple[str, str]
    new_cable: bool = False  # the cable is not in the document yet


def _pins_of(doc: HarnessDoc, cid: str, text: str, what: str) -> list[str]:
    if not cid:
        raise DocError(f"{what}: choose a connector.")
    if cid not in doc.connectors:
        raise DocError(f"{what}: there is no connector {cid}.")
    pins = parse_list(text)
    if not pins:
        raise DocError(f"{what}: type the pins of {cid}, for example 1-4 or 1,2,5.")
    have = set(doc.pins(cid))
    unknown = [p for p in pins if p not in have]
    if unknown:
        raise DocError(f"{what}: {cid} has no pin {', '.join(unknown)}.")
    return pins


def _free_names(doc: HarnessDoc, n: int) -> list[str]:
    """The names that `n` new one-wire cables get (`W<n>`, as `HarnessDoc.add_wire`)."""
    taken = set(doc.connectors) | set(doc.cables)
    out: list[str] = []
    k = 1
    while len(out) < n:
        if f"W{k}" not in taken:
            out.append(f"W{k}")
        k += 1
    return out


def plan_links(
    doc: HarnessDoc,
    from_cid: str,
    from_pins: str,
    cable: str,
    wires: str,
    to_cid: str,
    to_pins: str,
) -> list[PinLink]:
    """The wires that connect the pins `from_pins` of `from_cid` to the pins `to_pins` of
    `to_cid`, in the order of the lists (see `parse_list`). The document does not change.

    - The counts of the two lists are the same, or one list has one pin: all the wires then
      start (or end) at that pin.
    - `cable` empty: each wire is a one-wire cable of its own (`W<n>`), and `wires` must be
      empty. `cable` the name of a cable: the wires go into it; a new name makes a new cable.
    - `wires` gives the wire numbers in the cable, one for each wire; empty: the first free
      numbers of the cable.

    Raises `DocError` with the reason: an unknown connector or pin, a wire number in use, a
    count that does not match."""
    a = _pins_of(doc, from_cid.strip(), from_pins, "From")
    b = _pins_of(doc, to_cid.strip(), to_pins, "To")
    n = max(len(a), len(b))
    if len(a) != len(b) and 1 not in (len(a), len(b)):
        raise DocError(
            f"{len(a)} From pins and {len(b)} To pins: give the same count, or one pin on a side."
        )
    if len(a) == 1:
        a = a * n
    if len(b) == 1:
        b = b * n
    for p, q in zip(a, b, strict=True):
        if from_cid.strip() == to_cid.strip() and p == q:
            raise DocError(f"A wire cannot start and end on the same pin ({from_cid}:{p}).")
    cable = cable.strip()
    numbers = parse_wire_numbers(wires)
    if not cable:
        if numbers:
            raise DocError("Wire numbers need a cable: type the cable name.")
        names = _free_names(doc, n)
        return [
            PinLink((from_cid.strip(), p), name, 1, (to_cid.strip(), q), new_cable=True)
            for p, q, name in zip(a, b, names, strict=True)
        ]
    if cable in doc.connectors:
        raise DocError(f"{cable} is a connector, not a cable.")
    new = cable not in doc.cables
    if new:
        HarnessDoc().add_splice(cable)  # a name that a new cable can have, else DocError
    used = {w.wire for w in doc.wires() if w.cable == cable}
    if numbers:
        if len(numbers) != n:
            raise DocError(f"{n} wires and {len(numbers)} wire numbers: give one number a wire.")
        busy = [str(w) for w in numbers if w in used]
        if busy:
            raise DocError(f"Wire {', '.join(busy)} of {cable} is in use.")
    else:
        numbers = []
        k = 1
        while len(numbers) < n:
            if k not in used:
                numbers.append(k)
            k += 1
    return [
        PinLink((from_cid.strip(), p), cable, w, (to_cid.strip(), q), new_cable=new)
        for p, q, w in zip(a, b, numbers, strict=True)
    ]


def add_links(doc: HarnessDoc, links: Sequence[PinLink]) -> list[tuple[str, int]]:
    """Add the wires of `plan_links` to `doc`. Returns (cable, wire) of each new wire. WireViz
    reads each cable that got wires (a cable with a part number for each wire, for example,
    cannot get more wires)."""
    out = [doc.add_wire_at(k.from_end, k.to_end, k.cable, k.wire) for k in links]
    for cable in dict.fromkeys(c for c, _ in out):
        try:
            doc.parse(
                {"cables": {cable: copy.deepcopy(doc.cables[cable])}, "connections": [[cable]]}
            )
        except HarnessError as exc:
            raise DocError(f"WireViz refuses cable {cable}: {exc}") from exc
    return out


__all__ = [
    "COLUMNS",
    "EMC_COLUMN",
    "HEADERS",
    "READ_ONLY_COLUMNS",
    "MAX_ITEMS",
    "ROW_COLUMNS",
    "PinLink",
    "WireImport",
    "WireRow",
    "WiresError",
    "add_links",
    "apply_rows",
    "doc_to_rows",
    "export_columns",
    "export_wires",
    "header",
    "parse_list",
    "parse_wire_numbers",
    "parse_wire_text",
    "plan_links",
    "read_wires",
    "rename_signals",
    "rows_from_table",
    "rows_to_doc",
    "wires_text",
]
