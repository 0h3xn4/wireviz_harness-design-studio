# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Import a parts list into `config/parts.json`, offline: CSV, TSV, JSON (a list of flat records,
or one list inside an object such as a paged export), XLSX and ODS (the first visible sheet, ODS
through `hds.odf_read`), and an InvenTree part export in CSV or JSON. Nothing connects to a
server.

Columns are mapped by their heading (with common aliases). In an InvenTree export (a column `IPN`)
the IPN is the part ID; InvenTree's `ID` column is a database number and is never used as one.
A column headed with the name of a rating (`contact_current_a`, `rated_voltage_v`, ...) is read
into the part's `ratings`, as a plain number; a column `mass_g` or `mass_g_per_m` (also `Mass [g]`,
`Mass [g/m]`, `Weight [g]`, `Weight [g/m]`: the heading names the unit) into the part's mass.
A column `Plan No.` sets the `plan_no` of a part (a whole number of 1 or more, each once: the Cable
/ Type number of the 5.3 harness sheet). A column `Unverified` (also `Example data`) sets the mark
`unverified` of a part: `true`, `yes` or `1` marks it, `false`, `no` or `0` clears it; an empty cell
keeps it as it was. A column `Generic` (also `Default`, `Placeholder`) sets the mark `generic` of a
part the same way: a generic part is a default part of the team's materials list that stands in
until the actual part number is chosen (roadmap R98). A part without the mark is not generic, unless
`parts.json` says `"generic_without_part_number": true`: then a part with no part number is generic
too (`hds.config.reviewed_parts`).

The result names the columns that the import took (heading -> field) and those that it left out,
so that a list with other headings shows at once what was not read.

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
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from hds.config import PLAN_NO_KEY, RATING_KEYS, ConfigError, check_file, write_json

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
# The number of a part in the tables of the 5.3 harness sheet (`plan_no`, R104 TPL-30): a whole
# number of 1 or more, each once in parts.json.
PLAN_NO_ALIASES = ("planno", "plannumber", "plannr")
# The mark `unverified` (example data that nobody has verified, rule `part-unapproved`).
UNVERIFIED_ALIASES = ("unverified", "exampledata")
# The mark `generic` (a default part of the materials list, to be replaced by the actual part).
GENERIC_ALIASES = ("generic", "default", "placeholder", "genericpart", "defaultpart")
_YES = ("true", "yes", "1", "x", "✓", "✔")  # a tick of a team list counts (HF6-20)
_NO = ("false", "no", "0")
_PLAIN = re.compile(r"[0-9]{1,15}(\.[0-9]{1,12})?")


class PartsImportError(ValueError):
    """The file cannot be read as a parts table. Nothing was written."""


@dataclass
class ImportResult:
    path: Path  # the parts.json written
    source_format: str  # csv, tsv, json, xlsx, ods, inventree-csv, inventree-json
    added: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)  # "row N: why" for rows left out
    source: dict[str, str] = field(default_factory=dict)  # the record of `_imports`
    recorded: bool = False  # True when `source` is new in `_imports`
    columns: list[tuple[str, str]] = field(default_factory=list)  # (heading, field) taken
    left_out: list[str] = field(default_factory=list)  # the headings that were not read
    # True when parts.json is still a placeholder after the import: the rules and the plan do
    # not read it until a person sets placeholder false (R104 TPL-12)
    placeholder: bool = False

    @property
    def ok(self) -> bool:
        return not self.problems

    @property
    def rows_left_out(self) -> str:
        """The rows left out for the head line of `import-parts` (HF6-20): ", 3 left out (listed
        below)", or "" when every row was read."""
        return f", {len(self.problems)} left out (listed below)" if self.problems else ""


# ---- reading tables ------------------------------------------------------------------------


def _norm(heading: str) -> str:
    return "".join(ch for ch in heading.casefold() if ch.isalnum())


def parse_delimited(text: str, delimiter: str) -> Table:
    return _numbered_delimited(text, delimiter)[0]


def _numbered_delimited(text: str, delimiter: str) -> tuple[Table, list[int]]:
    """The rows that hold a value, and the row of each as a spreadsheet shows the file (VAL2-09:
    the row numbers of the problems count the empty rows too; a quoted cell over two lines is
    one row)."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    rows: Table = []
    lines: list[int] = []
    reader = csv.reader(io.StringIO(text), delimiter=delimiter, strict=True)
    try:
        for n, r in enumerate(reader, start=1):
            if any(c.strip() for c in r):
                rows.append([c.strip() for c in r])
                lines.append(n)
    except csv.Error as exc:
        raise PartsImportError(f"The file is not valid CSV ({exc}).") from exc
    return rows, lines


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


def _read_xlsx(path: Path) -> tuple[Table, list[int]]:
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
        lines: list[int] = []
        for n, row in enumerate(ws.iter_rows(min_row=1, values_only=True), start=1):
            cells = ["" if c is None else _cell_text(c) for c in row[:MAX_COLUMNS]]
            if any(cells):
                rows.append(cells)
                lines.append(n)
            if len(rows) > MAX_ROWS + 1:
                raise PartsImportError(f"The sheet has more than {MAX_ROWS} rows.")
        return rows, lines
    finally:
        wb.close()


def _read_ods(path: Path) -> tuple[Table, list[int]]:
    """The first visible sheet of an `.ods` file (`hds.odf_read`), as rows of text cells, and
    the sheet row of each."""
    from hds.odf_read import OdsError, ods_rows, visible_sheet

    try:
        name = visible_sheet(path)
        if name is None:
            raise PartsImportError("The table has no visible sheet.")
        rows: Table = []
        lines: list[int] = []
        for n, cells in ods_rows(path, name):
            row = [c.strip() for c in cells[:MAX_COLUMNS]]
            if any(row):
                rows.append(row)
                lines.append(n)
            if len(rows) > MAX_ROWS + 1:
                raise PartsImportError(f"The sheet has more than {MAX_ROWS} rows.")
    except OdsError as exc:
        raise PartsImportError(str(exc)) from exc
    return rows, lines


def _cell_text(v: object) -> str:
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def read_table(path: Path) -> tuple[Table, str]:
    """The rows of a .csv, .tsv, .json, .xlsx or .ods file (first row: the headings) and its
    format."""
    table, _lines, fmt = read_numbered(path)
    return table, fmt


def read_numbered(path: Path) -> tuple[Table, list[int], str]:
    """`read_table`, with the row of the sheet (the line of the file) of each row: empty rows
    are left out of the table but counted (VAL2-09). A JSON record n is row n + 1."""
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
        return (*_read_xlsx(path), "xlsx")
    if suffix == ".ods":
        return (*_read_ods(path), "ods")
    if suffix not in (".csv", ".tsv", ".json"):
        raise PartsImportError("Only .csv, .tsv, .json, .xlsx and .ods files can be imported.")
    try:
        text = path.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise PartsImportError("The file is not UTF-8 text.") from exc
    if suffix == ".json":
        table = parse_json_table(text)
        return table, list(range(1, len(table) + 1)), "json"
    if suffix == ".tsv":
        return (*_numbered_delimited(text, "\t"), "tsv")
    first = next((ln for ln in text.splitlines() if ln.strip()), "")
    delim = max((",", ";", "\t"), key=first.count)
    return (*_numbered_delimited(text, delim if first.count(delim) else ","), "csv")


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
    for key, marks in (
        ("unverified", UNVERIFIED_ALIASES),
        ("generic", GENERIC_ALIASES),
        (PLAN_NO_KEY, PLAN_NO_ALIASES),
    ):
        hit = next((i for i, h in enumerate(norm) if h in marks and i not in used), None)
        if hit is not None:
            mapping[key] = hit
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
    table, lines, fmt = read_numbered(source)
    if len(table) < 2:
        raise PartsImportError("The file has no rows of parts under its headings.")
    if len(table) > MAX_ROWS + 1:
        raise PartsImportError(f"The file has more than {MAX_ROWS} rows.")
    mapping, rating_cols, inventree = map_columns(table[0])
    target = config_dir / "parts.json"
    data, parts = _load_parts(target)
    result = ImportResult(target, f"inventree-{fmt}" if inventree else fmt)
    result.source = {"file": source.name, "sha256": _sha256(source)}
    result.columns, result.left_out = _column_report(table[0], mapping, rating_cols)
    seen: set[str] = set()
    for n, row in zip(lines[1:], table[1:], strict=True):  # the rows of the sheet (VAL2-09)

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
        new, ratings, bad = _row_record(cell, n, mapping, rating_cols)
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
        try:  # a plan_no twice (R104 TPL-30): nothing is written
            check_file("parts", data)
        except ConfigError as exc:
            raise PartsImportError(str(exc)) from None
        write_json(target, data)
    result.placeholder = data.get("placeholder") is True
    return result


def _column_report(
    header: list[str], mapping: dict[str, int], rating_cols: dict[str, int]
) -> tuple[list[tuple[str, str]], list[str]]:
    """The columns read (heading, field) and the headings left out, in the order of the file."""
    taken = {col: key for key, col in mapping.items()}
    taken.update({col: f"ratings.{key}" for key, col in rating_cols.items()})
    columns: list[tuple[str, str]] = []
    left_out: list[str] = []
    for col, heading in enumerate(header):
        if col in taken:
            columns.append((heading, taken[col]))
        elif heading.strip():
            left_out.append(heading)
    return columns, left_out


def _row_record(
    cell: Callable[[int | None], str],
    n: int,
    mapping: dict[str, int],
    rating_cols: dict[str, int],
) -> tuple[dict[str, Any], dict[str, float], str]:
    """The fields, the ratings and the first problem (or "") of row `n`."""
    new: dict[str, Any] = {}
    for key in FIELDS:
        value = cell(mapping.get(key))
        if value:
            new[key] = value  # approval too: copied as written, only when stated
    ratings, bad = _plain_numbers({k: cell(c) for k, c in rating_cols.items()}, n)
    masses, bad_mass = _plain_numbers({k: cell(mapping.get(k)) for k in MASS_ALIASES}, n)
    new.update(masses)
    for key in ("unverified", "generic"):
        mark = cell(mapping.get(key)).casefold()
        if mark in _YES or mark in _NO:
            new[key] = mark in _YES
        elif mark:
            bad_mass = bad_mass or f"row {n}: {key} '{mark}' is not true or false"
    no = cell(mapping.get(PLAN_NO_KEY))
    if re.fullmatch(r"[1-9][0-9]{0,5}", no):
        new[PLAN_NO_KEY] = int(no)
    elif no:
        bad_mass = bad_mass or f"row {n}: {PLAN_NO_KEY} '{no}' is not a whole number of 1 or more"
    return new, ratings, bad or bad_mass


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


# ---- generic parts (roadmap R98) -----------------------------------------------------------


def is_generic(rec: dict[str, Any] | None) -> bool:
    """True when the part record is marked `generic` (a default part of the materials list).
    `hds.config.reviewed_parts` marks the parts without a part number too, when `parts.json`
    says `"generic_without_part_number": true`."""
    return isinstance(rec, dict) and rec.get("generic") is True


def generic_first(parts: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """The parts with the generic ones first, each group by part ID: the designer picks a
    default of the materials list first and replaces it with the actual part later."""
    return dict(sorted(parts.items(), key=lambda kv: (not is_generic(kv[1]), kv[0])))


def generic_numbers(parts: dict[str, dict[str, Any]]) -> tuple[set[str], set[str]]:
    """The part IDs and the part numbers of the generic parts of `parts` (R99: what the parts
    list, the rule `part-generic` and the replacement look for)."""
    ids = {pid for pid, rec in parts.items() if is_generic(rec)}
    numbers = {str(parts[p].get("part_number") or "").strip() for p in ids}
    return ids, numbers - {""}


def wireviz_part(pid: str, rec: dict[str, Any] | None) -> dict[str, str]:
    """The WireViz part fields that a pick of part `pid` writes into a harness: `pn` the part
    ID (the team's own number, as the IPN of InvenTree), `mpn` its part number and
    `manufacturer` its maker, each only when the record gives it. Nothing is filled in."""
    out = {"pn": pid}
    rec = rec or {}
    for key, field_name in (("manufacturer", "manufacturer"), ("mpn", "part_number")):
        value = rec.get(field_name)
        if isinstance(value, str) and value.strip():
            out[key] = value.strip()
    return out


# ---- one part at a time: the part editor of the Config window (REC-06) --------------------------
#: The marks of a part (true or false; left out when not set).
PART_MARKS = ("unverified", "generic")
#: The numbers of a part besides its ratings: the masses and the plan number.
PART_NUMBERS = ("mass_g", "mass_g_per_m", PLAN_NO_KEY)


@dataclass
class PartEdit:
    """The planned change of one part of `parts.json`; nothing is written yet."""

    path: Path  # config/parts.json
    pid: str
    data: dict[str, Any]  # the whole file as it will be
    old: dict[str, Any] | None  # the record before (None: a new part)
    new: dict[str, Any] | None  # the record after (None: removed)
    lines: list[str] = field(default_factory=list)  # what changes, for the question

    @property
    def changed(self) -> bool:
        return bool(self.lines)

    @property
    def placeholder(self) -> bool:
        """True when parts.json stays a placeholder: the rules do not read it yet."""
        return self.data.get("placeholder") is True

    def write(self) -> Path:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        write_json(self.path, self.data)
        return self.path


def part_record_problem(rec: dict[str, Any]) -> str | None:
    """What is wrong with the record of a part that a person typed, or None: the texts of
    `FIELDS` not empty, each rating of `RATING_KEYS` and each mass a number of 0 or more, the
    plan number a whole number of 1 or more, the marks true or false."""
    for key in FIELDS:
        value = rec.get(key)
        if value is not None and (not isinstance(value, str) or not value.strip()):
            return f"{key}: give a text that is not empty, or leave it out"
    ratings = rec.get("ratings")
    if ratings is not None:
        if not isinstance(ratings, dict):
            return "ratings: give a mapping of rating name to a number"
        for key, value in ratings.items():
            if not isinstance(value, int | float) or isinstance(value, bool) or value < 0:
                return f"ratings.{key}: give a number of 0 or more"
    for key in PART_MARKS:
        if key in rec and not isinstance(rec[key], bool):
            return f"{key}: give true or false"
    return None


def plan_part(
    config_dir: Path, pid: str, record: dict[str, Any] | None, source: str | None = None
) -> PartEdit:
    """Plan the change of part `pid` of `config_dir/parts.json`: `record` replaces the fields
    that it names (a field given as None is removed, any other field of the stored record is
    kept: a key of the team's own stays); `record` None removes the part. `source`, where the
    values come from, goes into `_sources.<pid>` ("" removes it, None leaves it). The file is
    checked as the loader checks it, and the first problem raises `ConfigError`. A new
    `parts.json` starts as a placeholder: values typed by hand are not reviewed yet (an import
    copies them from a named file and marks the new file reviewed)."""
    pid = pid.strip()
    if not pid or "." in pid:
        raise ConfigError("Give a part ID with no spaces at its ends and no dot.")
    path = Path(config_dir) / "parts.json"
    if path.is_file():
        data, parts = _load_parts(path)
    else:
        data, parts = {"placeholder": True}, {}
    old = parts.get(pid)
    if record is None and old is None:
        raise ConfigError(f"parts.json has no part {pid}.")
    lines: list[str] = []
    new: dict[str, Any] | None
    if record is None:
        parts.pop(pid)
        new = None
        lines.append(f"remove part {pid}")
    else:
        new = dict(old or {})
        for key, value in record.items():
            if key == "ratings" and isinstance(value, dict):
                ratings = dict(new.get("ratings") or {})
                for rkey, rvalue in value.items():
                    if rvalue is None:
                        ratings.pop(rkey, None)
                    else:
                        ratings[rkey] = rvalue
                if ratings:
                    new["ratings"] = ratings
                else:
                    new.pop("ratings", None)
            elif value is None:
                new.pop(key, None)
            else:
                new[key] = value
        problem = part_record_problem(new)
        if problem:
            raise ConfigError(f"parts.{pid}.{problem}.")
        parts[pid] = new
        if old is None:
            lines.append(f"add part {pid}")
        else:
            changed = sorted(k for k in {*old, *new} if old.get(k) != new.get(k))
            if changed:
                lines.append(f"change {', '.join(changed)} of part {pid}")
    data["parts"] = parts
    sources = dict(data.get("_sources") or {})
    if record is None or source == "":
        if sources.pop(pid, None) is not None:
            lines.append(f"remove the source of {pid}")
    elif source is not None and source.strip() and sources.get(pid) != source.strip():
        sources[pid] = source.strip()
        lines.append(f"source of {pid}: {source.strip()}")
    if sources:
        data["_sources"] = sources
    else:
        data.pop("_sources", None)
    check_file("parts", data)
    return PartEdit(path, pid, data, old, new, lines)


def part_source(config_dir: Path | None, pid: str) -> str:
    """The source of part `pid` in `parts.json` of `config_dir` ("" for none)."""
    if config_dir is None:
        return ""
    path = Path(config_dir) / "parts.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except (OSError, ValueError):
        return ""
    sources = data.get("_sources") if isinstance(data, dict) else None
    value = sources.get(pid) if isinstance(sources, dict) else None
    return value if isinstance(value, str) else ""
