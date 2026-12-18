# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Import a parts list into `config/parts.json`, offline: CSV, TSV, JSON (a list of flat records,
or one list inside an object such as a paged export) and XLSX (the first visible sheet), and an
InvenTree part export in CSV or JSON. Nothing connects to a server.

Columns are mapped by their heading (with common aliases). In an InvenTree export (a column `IPN`)
the IPN is the part ID; InvenTree's `ID` column is a database number and is never used as one.
A column headed with the name of a rating (`contact_current_a`, `rated_voltage_v`, ...) is read
into the part's `ratings`, as a plain number; a column `mass_g` or `mass_g_per_m` (also `Mass [g]`,
`Mass [g/m]`, `Weight [g]`, `Weight [g/m]`: the heading names the unit) into the part's mass.
A column `Unverified` (also `Example data`) sets the mark `unverified` of a part: `true`, `yes`
or `1` marks it, `false`, `no` or `0` clears it; an empty cell keeps it as it was.

`config/parts.json` holds `{"placeholder": ..., "parts": {ID: {field: value}}}`. Rows are merged by
part ID: a field the file gives replaces the stored one, a field the file leaves empty keeps the
stored one. The approval status is never guessed: it is copied, as written, only when a column
(Approval, Status, EPPL, Approved, Qualification) states it for that row, else it is left as it
was (absent for a new part). A new `parts.json` is written with `"placeholder": false`, because
every value in it is copied from the named source; an existing file keeps its flag.

Each import adds the record `{"file": <name>, "sha256": <hash of its bytes>}` to `_imports` of
`parts.json` (once: the same file with the same content is not added again). The import never
writes `_library`: a person types it (`config --set parts._library.name ...`)."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import stat
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from hds.config import ConfigError, check_file, write_json

Table = list[list[str]]

MAX_BYTES = 8 * 1024 * 1024
MAX_UNPACKED = 64 * 1024 * 1024  # an .xlsx is a zip: limit what it may unpack to
MAX_ROWS = 20000
MAX_COLUMNS = 200

FIELDS = (
    "category",
    "manufacturer",
    "part_number",
    "description",
    "specification",
    "approval",
    "mates_with",
    "link",
    "crimp_tool",
)
_ALIASES: dict[str, tuple[str, ...]] = {
    "id": ("ipn", "partipn", "internalpartnumber", "id", "partid", "part", "item", "ref"),
    "category": ("category", "categoryname", "type", "class", "kind"),
    "manufacturer": ("manufacturer", "manufacturername", "mfr", "vendor", "maker"),
    "part_number": ("partnumber", "pn", "mpn", "partno", "number"),
    "description": ("description", "desc", "name", "title"),
    "specification": ("specification", "spec", "standard"),
    "approval": ("approval", "status", "approvalstatus", "eppl", "approved", "qualification"),
    "mates_with": ("mateswith", "mate", "mating", "matingpart"),
    "link": ("link", "url", "weblink", "partlink", "parturl"),
    "crimp_tool": ("crimptool", "crimpingtool"),
}
# The mass of a part (`hds.budget`): only a heading that names the unit, gram or gram per metre.
MASS_ALIASES: dict[str, tuple[str, ...]] = {
    "mass_g": ("massg", "weightg", "massgrams", "weightgrams"),
    "mass_g_per_m": ("massgperm", "massgm", "weightgperm", "weightgm"),
}
# The mark `unverified` (example data that nobody has verified, rule `part-unapproved`).
UNVERIFIED_ALIASES = ("unverified", "exampledata")
_YES = ("true", "yes", "1")
_NO = ("false", "no", "0")
RATING_KEYS = (
    "contact_current_a",
    "rated_voltage_v",
    "dielectric_withstand_v",
    "max_temp_c",
    "mating_cycles",
    "shield_insulated",
    "conductive_finish",
    "resistance_ohm_per_km",
)
_PLAIN = re.compile(r"[0-9]{1,15}(\.[0-9]{1,12})?")


class PartsImportError(ValueError):
    """The file cannot be read as a parts table. Nothing was written."""


@dataclass
class ImportResult:
    path: Path  # the parts.json written
    source_format: str  # csv, tsv, json, xlsx, inventree-csv, inventree-json
    added: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)  # "row N: why" for rows left out
    source: dict[str, str] = field(default_factory=dict)  # the record of `_imports`
    recorded: bool = False  # True when `source` is new in `_imports`

    @property
    def ok(self) -> bool:
        return not self.problems


# ---- reading tables ------------------------------------------------------------------------


def _norm(heading: str) -> str:
    return "".join(ch for ch in heading.casefold() if ch.isalnum())


def parse_delimited(text: str, delimiter: str) -> Table:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    try:
        rows = [
            [c.strip() for c in r]
            for r in csv.reader(io.StringIO(text), delimiter=delimiter, strict=True)
            if any(c.strip() for c in r)
        ]
    except csv.Error as exc:
        raise PartsImportError(f"The file is not valid CSV ({exc}).") from exc
    return rows


def parse_json_table(text: str) -> Table:
    """A JSON list of flat records (or one list inside an object, as a paged export) as a table;
    nested values are refused, never flattened by a guess."""
    try:
        data = json.loads(text)
    except (ValueError, RecursionError) as exc:
        raise PartsImportError(f"The file is not valid JSON ({exc}).") from exc
    if isinstance(data, dict):
        lists = [v for v in data.values() if isinstance(v, list)]
        data = lists[0] if len(lists) == 1 else data
    if not isinstance(data, list) or not data or not all(isinstance(r, dict) for r in data):
        raise PartsImportError("The JSON file must hold a list of records, one per part.")
    header: list[str] = []
    for rec in data:
        for key in rec:
            if str(key) not in header:
                header.append(str(key))
    rows: Table = [header]
    for n, rec in enumerate(data, start=1):
        row = []
        for key in header:
            v = rec.get(key)
            if isinstance(v, (dict, list)):
                raise PartsImportError(f"Record {n}, '{key}': a nested value cannot be a cell.")
            row.append(
                "" if v is None else "true" if v is True else "false" if v is False else str(v)
            )
        rows.append([c.strip() for c in row])
    return rows


def _read_xlsx(path: Path) -> Table:
    import openpyxl.xml

    if not openpyxl.xml.DEFUSEDXML:  # the XML of a workbook is parsed with defusedxml only
        raise PartsImportError("Reading .xlsx needs the package defusedxml; install it.")
    from openpyxl import load_workbook

    try:
        with zipfile.ZipFile(path) as z:  # refuse zip bombs before parsing anything
            infos = z.infolist()
            if sum(i.file_size for i in infos) > MAX_UNPACKED or len(infos) > 2000:
                raise PartsImportError("The workbook is too large when unpacked.")
    except (OSError, zipfile.BadZipFile) as exc:
        raise PartsImportError("The file is not a valid .xlsx workbook.") from exc
    try:
        wb = load_workbook(path, read_only=True, data_only=True)
    except Exception as exc:  # any parser failure of a damaged file is "not valid"
        raise PartsImportError("The file is not a valid .xlsx workbook.") from exc
    try:
        ws = next((w for w in wb.worksheets if w.sheet_state == "visible"), None)
        if ws is None:
            raise PartsImportError("The workbook has no visible sheet.")
        rows: Table = []
        for row in ws.iter_rows(values_only=True):
            cells = ["" if c is None else _cell_text(c) for c in row[:MAX_COLUMNS]]
            if any(cells):
                rows.append(cells)
            if len(rows) > MAX_ROWS + 1:
                raise PartsImportError(f"The sheet has more than {MAX_ROWS} rows.")
        return rows
    finally:
        wb.close()


def _cell_text(v: object) -> str:
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def read_table(path: Path) -> tuple[Table, str]:
    """The rows of a .csv, .tsv, .json or .xlsx file (first row: the headings) and its format."""
    try:
        info = path.stat()
    except OSError as exc:
        raise PartsImportError(f"The file could not be read ({exc.strerror}).") from exc
    if not stat.S_ISREG(info.st_mode):
        raise PartsImportError("That is not a regular file.")
    if info.st_size > MAX_BYTES:
        raise PartsImportError("The file is too large to import (limit 8 MB).")
    suffix = path.suffix.lower()
    if suffix in (".xlsx", ".xlsm"):
        return _read_xlsx(path), "xlsx"
    if suffix not in (".csv", ".tsv", ".json"):
        raise PartsImportError("Only .csv, .tsv, .json and .xlsx files can be imported.")
    try:
        text = path.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise PartsImportError("The file is not UTF-8 text.") from exc
    if suffix == ".json":
        return parse_json_table(text), "json"
    if suffix == ".tsv":
        return parse_delimited(text, "\t"), "tsv"
    first = next((ln for ln in text.splitlines() if ln.strip()), "")
    delim = max((",", ";", "\t"), key=first.count)
    return parse_delimited(text, delim if first.count(delim) else ","), "csv"


# ---- mapping and merging -------------------------------------------------------------------


def map_columns(header: list[str]) -> tuple[dict[str, int], dict[str, int], bool]:
    """(field -> column, rating -> column, is an InvenTree export)."""
    norm = [_norm(h) for h in header]
    if sum(h in _ALIASES["approval"] for h in norm) > 1:
        raise PartsImportError("Two columns are both about the approval status; keep only one.")
    inventree = "ipn" in norm
    mapping: dict[str, int] = {}
    used: set[int] = set()
    for key in ("id", *FIELDS):
        aliases = ("ipn",) if key == "id" and inventree else _ALIASES[key]
        for alias in aliases:
            hit = next((i for i, h in enumerate(norm) if h == alias and i not in used), None)
            if hit is not None:
                mapping[key] = hit
                used.add(hit)
                break
    if inventree and "id" in norm:
        used.add(norm.index("id"))  # InvenTree's database number: never a part ID
    ratings: dict[str, int] = {}
    for i, h in enumerate(header):
        name = re.sub(r"^ratings?_", "", re.sub(r"[^a-z0-9]+", "_", h.casefold()).strip("_"))
        if i not in used and name in RATING_KEYS and name not in ratings:
            ratings[name] = i
    for key, aliases in MASS_ALIASES.items():
        hit = next((i for i, h in enumerate(norm) if h in aliases and i not in used), None)
        if hit is not None:
            mapping[key] = hit
            used.add(hit)
    hit = next((i for i, h in enumerate(norm) if h in UNVERIFIED_ALIASES and i not in used), None)
    if hit is not None:
        mapping["unverified"] = hit
        used.add(hit)
    if "id" not in mapping:
        raise PartsImportError(
            "No column holds the part ID (headings such as IPN, Part ID, Part or ID)."
        )
    return mapping, ratings, inventree


def _load_parts(path: Path) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    if not path.is_file():
        return {"placeholder": False}, {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigError(f"{path.name}: {exc}") from exc
    check_file("parts", data)
    parts = data.get("parts") or {}
    if not isinstance(parts, dict) or not all(isinstance(p, dict) for p in parts.values()):
        raise ConfigError(f'{path.name}: "parts" must map part IDs to records.')
    return data, {str(k): dict(v) for k, v in parts.items()}


def import_parts(source: Path, config_dir: Path) -> ImportResult:
    """Merge the parts of `source` into `config_dir/parts.json` (see the module text). Rows that
    cannot be read are listed in `problems` and left out; the others are written."""
    source, config_dir = Path(source), Path(config_dir)
    table, fmt = read_table(source)
    if len(table) < 2:
        raise PartsImportError("The file has no rows of parts under its headings.")
    if len(table) > MAX_ROWS + 1:
        raise PartsImportError(f"The file has more than {MAX_ROWS} rows.")
    mapping, rating_cols, inventree = map_columns(table[0])
    target = config_dir / "parts.json"
    data, parts = _load_parts(target)
    result = ImportResult(target, f"inventree-{fmt}" if inventree else fmt)
    result.source = {"file": source.name, "sha256": _sha256(source)}
    seen: set[str] = set()
    for n, row in enumerate(table[1:], start=2):

        def cell(col: int | None, row: list[str] = row) -> str:
            return row[col].strip() if col is not None and col < len(row) else ""

        pid = cell(mapping["id"])
        if not pid:
            result.problems.append(f"row {n}: no part ID")
            continue
        if pid in seen:
            result.problems.append(f"row {n}: part {pid} is in the file twice; the first is kept")
            continue
        seen.add(pid)
        new: dict[str, Any] = {}
        for key in FIELDS:
            value = cell(mapping.get(key))
            if value:
                new[key] = value  # approval too: copied as written, only when stated
        ratings, bad = _plain_numbers({k: cell(c) for k, c in rating_cols.items()}, n)
        masses, bad_mass = _plain_numbers({k: cell(mapping.get(k)) for k in MASS_ALIASES}, n)
        new.update(masses)
        mark = cell(mapping.get("unverified")).casefold()
        if mark in _YES or mark in _NO:
            new["unverified"] = mark in _YES
        elif mark:
            bad_mass = bad_mass or f"row {n}: unverified '{mark}' is not true or false"
        bad = bad or bad_mass
        if bad:
            result.problems.append(bad)
            continue
        old = parts.get(pid)
        merged = dict(old or {})
        merged.update(new)
        if ratings:
            merged["ratings"] = {**(merged.get("ratings") or {}), **ratings}
        if old is None:
            result.added.append(pid)
        elif merged != old:
            result.updated.append(pid)
        else:
            result.unchanged.append(pid)
        parts[pid] = merged
    imports = list(data.get("_imports") or [])
    result.recorded = result.source not in imports
    if result.recorded:
        data["_imports"] = [*imports, result.source]
    if result.added or result.updated or result.recorded or not target.exists():
        config_dir.mkdir(parents=True, exist_ok=True)
        data["parts"] = {k: parts[k] for k in sorted(parts)}
        write_json(target, data)
    return result


def _plain_numbers(cells: dict[str, str], row: int) -> tuple[dict[str, float], str]:
    """The cells that are not empty as numbers, and the first that is not a plain number
    (`row N: NAME 'TEXT' is not a plain number`, else "")."""
    out: dict[str, float] = {}
    bad = ""
    for name, text in cells.items():
        if text and _PLAIN.fullmatch(text):
            out[name] = float(text)
        elif text:
            bad = bad or f"row {row}: {name} '{text}' is not a plain number"
    return out, bad


def _sha256(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError as exc:
        raise PartsImportError(f"The file could not be read ({exc.strerror}).") from exc
