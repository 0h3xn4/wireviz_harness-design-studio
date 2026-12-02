# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""CSV, TSV, JSON and XLSX tables, and the import of interfaces. Plans first: nothing changes until the user confirms.

`plan_interface_import` validates every row against the project (and against the rows before it)
and returns per-row results plus the operations for the good rows, applied as one undo step.
"""

import csv
import io
import json
import re
import stat
from dataclasses import dataclass, field
from pathlib import Path

from . import edit, legal_texts
from .commands import Op
from .errors import HarnessError
from .ids import ID_RE
from .model import Project

MAX_ROWS = 20000
MAX_BYTES = 8 * 1024 * 1024
MAX_UNPACKED = 64 * 1024 * 1024  # an .xlsx is a zip; limit what it may unpack to
MAX_SCANNED_ROWS = 5 * MAX_ROWS
MAX_COLUMNS = 200
FIELDS: tuple[tuple[str, str], ...] = (
    ("id", "Interface ID"),
    ("type", "Interface type"),
    ("from", "From device"),
    ("to", "To device"),
    ("redundancy", "Redundancy"),
)
# Read only when a heading names them (never by position), so a file without them reads as before
# (5.3.0, fast and easy): the current and the voltage of the interface, values the ICD states.
OPTIONAL_FIELDS: tuple[tuple[str, str], ...] = (
    ("current", "Max current (A)"),
    ("current_ma", "Max current (mA)"),
    ("voltage", "Voltage (V)"),
)
_ALIASES = {
    "current": ("maxcurrenta", "maxcurrent", "currenta", "current", "imax", "imaxa"),
    "current_ma": ("maxcurrentma", "currentma", "imaxma"),
    "voltage": ("voltagev", "voltage", "maxvoltagev", "maxvoltage", "nominalvoltagev", "vnom"),
    "id": ("interface", "id", "interfaceid", "ifid", "name"),
    "type": ("type", "interfacetype", "kind", "protocol"),
    "from": ("from", "fromdevice", "fromunit", "source", "src", "a"),
    "to": ("to", "todevice", "tounit", "destination", "dest", "target", "b"),
    "redundancy": ("redundancy", "chain", "side", "redundant"),
}


class ImportError_(HarnessError):  # noqa: N801 (avoid shadowing the builtin ImportError)
    """The file cannot be read as a table."""


Table = list[list[str]]


def parse_csv(text: str) -> Table:
    if len(text) > MAX_BYTES:
        raise ImportError_("The file is too large to import (limit 8 MB).")
    text = text.replace("\r\n", "\n").replace("\r", "\n")  # old Mac files use a bare CR
    reader = csv.reader(io.StringIO(text), delimiter=_delimiter(text), strict=True)
    rows: Table = []
    try:
        while True:
            start = reader.line_num  # a record that fails starts on the line after this one
            try:
                r = next(reader)
            except StopIteration:
                break
            if any(c.strip() for c in r):
                rows.append([c.strip() for c in r])
    except csv.Error as exc:  # for example a stray NUL or a quote that never closes
        if "unexpected end of data" not in str(exc) and "expected after" not in str(exc):
            raise ImportError_(f"The file is not valid CSV ({_plain(exc)}).") from exc
        raise ImportError_(
            f'Line {start + 1}: unbalanced quote. A " opens a text that is never closed, or '
            'is followed by other text. Remove the stray quote or write it twice ("") inside '
            "a quoted cell. Nothing was imported."
        ) from exc
    if len(rows) > MAX_ROWS + 1:
        raise ImportError_(f"The file has more than {MAX_ROWS} rows.")
    check_width(rows)
    return rows


# the first line of every CSV the tool writes (core/outputs/stamp.py): "# harness-design-studio
# 1.11.1 model e01643bd29d1"
STAMP_LINE = re.compile(
    r"# harness-design-studio \S+ model [0-9a-f]+\r?\n"
    rf"(?:# harness-design-studio \S+\. {re.escape(legal_texts.OUTPUT_NOTICE.split('. ', 1)[1])}\r?\n)?"
)


def parse_csv_file(text: str) -> Table:
    """`parse_csv` for a file as it is read from disk. A file the tool wrote itself starts with its
    stamp line; that line is skipped and the cells that the tool marked with a leading apostrophe
    (a text that starts with = + - or @, which a spreadsheet would run as a formula) are given back
    as they were, so what the tool exports can be imported again (D-193). Any other file is read
    as it is."""
    stamp = STAMP_LINE.match(text)
    if stamp is None:
        return parse_csv(text)
    from harness_design_studio.core.outputs.stamp import unescape_cell

    return [[unescape_cell(c) for c in row] for row in parse_csv(text[stamp.end() :])]


def parse_json_table(text: str) -> Table:
    """A JSON file that holds a list of flat records (as a parts program exports one) as a table:
    the header is the keys in order of first appearance, an empty cell for a missing or null key.
    Nested lists and records are refused, never flattened by a guess."""
    try:
        data = json.loads(text)
    except (ValueError, RecursionError) as exc:
        raise ImportError_(f"The file is not valid JSON ({_plain(exc)}).") from exc
    if isinstance(data, dict):  # {"results": [...]} as a paged API answer
        lists = [v for v in data.values() if isinstance(v, list)]
        data = lists[0] if len(lists) == 1 else data
    if not isinstance(data, list) or not data or not all(isinstance(r, dict) for r in data):
        raise ImportError_("The JSON file must hold a list of records, one per row.")
    if len(data) > MAX_ROWS:
        raise ImportError_(f"The file has more than {MAX_ROWS} rows.")
    header: list[str] = []
    for rec in data:
        for key in rec:
            if key not in header:
                header.append(str(key))
    if len(header) > MAX_COLUMNS:
        raise ImportError_(f"The file has more than {MAX_COLUMNS} columns.")
    rows: Table = [header]
    for n, rec in enumerate(data, start=1):
        row: list[str] = []
        for key in header:
            value = rec.get(key)
            if isinstance(value, (dict, list)):
                raise ImportError_(
                    f"Record {n}, '{key}': a nested value cannot be a table cell. "
                    "Export the table without nested fields."
                )
            row.append("" if value is None else ("true" if value is True else "false" if value is False else str(value)).strip())  # fmt: skip
        rows.append(row)
    return rows


def _plain(exc: Exception) -> str:
    return (
        "a field is too long, or the quotes do not match"
        if "field larger" in str(exc)
        else str(exc)
    )


def _delimiter(text: str) -> str:
    """Comma, semicolon or tab: whichever the header line uses most (European spreadsheet
    programs write semicolons)."""
    first = next((ln for ln in text.split("\n") if ln.strip()), "")
    counts = {d: first.count(d) for d in (",", ";", "\t")}
    best = max(counts, key=lambda d: counts[d])
    return best if counts[best] > 0 else ","


def check_width(rows: Table) -> None:
    """A row wider than the header usually means a decimal comma that was not quoted
    ("1,5" read as two cells); refuse instead of silently dropping the part after the comma."""
    if not rows:
        return
    width = len(rows[0])
    for n, row in enumerate(rows[1:], start=2):
        if len(row) > width and any(c for c in row[width:]):
            raise ImportError_(
                f"Row {n} has more columns than the header. If a number uses a decimal comma "
                "(1,5), put it in quotes or save the file with semicolons between the columns."
            )


def read_table(path: Path | str) -> Table:
    """Read a .csv or .xlsx file into rows of text. The first row is the header."""
    return read_table_sheet(path)[0]


def read_table_sheet(
    path: Path | str, *, skip_sheets: tuple[str, ...] = ()
) -> tuple[Table, str | None]:
    """Like `read_table`, and also the name of the sheet that was read (None for a CSV file).
    `skip_sheets` names sheets that are passed over (the "About" sheet of the tool's own workbooks);
    by default the first visible sheet is read."""
    path = Path(path)
    try:
        info = path.stat()
    except OSError as exc:
        raise ImportError_(f"The file could not be read ({exc.strerror}).") from exc
    if not stat.S_ISREG(info.st_mode):  # a pipe or device would hang or never end
        raise ImportError_("That is not a regular file.")
    if info.st_size > MAX_BYTES:
        raise ImportError_("The file is too large to import (limit 8 MB).")
    suffix = path.suffix.lower()
    if suffix in (".csv", ".tsv", ".json"):
        try:
            with path.open("rb") as fh:
                raw = fh.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise ImportError_("The file is too large to import (limit 8 MB).")
            text = raw.decode("utf-8-sig")
            return (parse_json_table(text) if suffix == ".json" else parse_csv_file(text)), None
        except UnicodeDecodeError as exc:
            raise ImportError_(
                "The file is not UTF-8 text. Save it as CSV UTF-8 and try again."
            ) from exc
        except OSError as exc:
            raise ImportError_(f"The file could not be read ({exc.strerror}).") from exc
    if suffix in (".xlsx", ".xlsm"):
        return _read_xlsx(path, skip_sheets)
    raise ImportError_("Only .csv, .tsv, .json and .xlsx files can be imported.")


def _read_xlsx(path: Path, skip_sheets: tuple[str, ...] = ()) -> tuple[Table, str]:
    import zipfile

    from harness_design_studio.core.outputs.xlsx_env import load_workbook

    try:
        with zipfile.ZipFile(path) as z:  # refuse zip bombs before parsing anything
            total = sum(i.file_size for i in z.infolist())
            if total > MAX_UNPACKED or len(z.infolist()) > 2000:
                raise ImportError_("The workbook is too large when unpacked to import safely.")
    except (OSError, zipfile.BadZipFile, ValueError) as exc:
        raise ImportError_("The file is not a valid .xlsx workbook.") from exc
    try:
        wb = load_workbook(path, read_only=True, data_only=True)
    except ImportError_:
        raise
    except Exception as exc:  # noqa: BLE001 - any parser failure of a damaged file is "not valid"
        raise ImportError_("The file is not a valid .xlsx workbook.") from exc
    try:
        # the first visible sheet, as documented, not the one that was active when it was saved
        ws = next(
            (w for w in wb.worksheets if w.sheet_state == "visible" and w.title not in skip_sheets),
            None,
        )
        if ws is None:
            raise ImportError_("The workbook has no visible sheet.")
        if hasattr(ws, "reset_dimensions"):  # some exporters declare a one-cell sheet
            ws.reset_dimensions()
        rows: Table = []
        for seen, row in enumerate(ws.iter_rows(values_only=True), start=1):
            if seen > MAX_SCANNED_ROWS:
                raise ImportError_("The sheet has too many (mostly empty) rows to import.")
            cells = ["" if c is None else str(c).strip() for c in row[:MAX_COLUMNS]]
            if any(cells):
                rows.append(cells)
            if len(rows) > MAX_ROWS + 1:
                raise ImportError_(f"The sheet has more than {MAX_ROWS} rows.")
        check_width(rows)
        return rows, ws.title
    except ImportError_:
        raise
    except Exception as exc:  # noqa: BLE001 - a half-written sheet must not show a traceback
        raise ImportError_("The workbook could not be read; it may be damaged.") from exc
    finally:
        wb.close()


def guess_mapping(header: list[str]) -> dict[str, int]:
    """Best column for each field, by header name; unknown fields default to the field's position."""
    norm = ["".join(ch for ch in h.lower() if ch.isalnum()) for h in header]
    for key, _ in FIELDS:
        names = [h for h in norm if h in _ALIASES[key]]
        if len(names) > 1:
            raise ImportError_(f"Two columns of the file are both about '{key}'; keep only one.")
    result: dict[str, int] = {}
    used: set[int] = set()
    for key, _ in FIELDS:
        for alias in _ALIASES[key]:
            hit = next((i for i, h in enumerate(norm) if h == alias and i not in used), None)
            if hit is not None:
                result[key] = hit
                used.add(hit)
                break
    for key, _ in OPTIONAL_FIELDS:  # by heading only, before a field is taken by its position
        hit = next((i for i, h in enumerate(norm) if h in _ALIASES[key] and i not in used), None)
        if hit is not None:
            result[key] = hit
            used.add(hit)
    for pos, (key, _) in enumerate(FIELDS):
        if key not in result and pos < len(header) and pos not in used:
            result[key] = pos
            used.add(pos)
    return result


REQUIRED_HEADINGS = ("id", "type", "from", "to")


def heading_mapping(header: list[str]) -> tuple[dict[str, int], list[str]]:
    """The columns of an interface table found by their headings only (the command
    `import-interfaces`, 5.2.0, design section 5.3), and the names of the required fields that no
    heading names. The wizard may also take a column by its position, which a person sees there;
    the command never does."""
    mapping = guess_mapping(header)
    norm = ["".join(ch for ch in h.lower() if ch.isalnum()) for h in header]
    found = {key: i for key, i in mapping.items() if i < len(norm) and norm[i] in _ALIASES[key]}
    missing = [label for key, label in FIELDS if key in REQUIRED_HEADINGS and key not in found]
    return found, missing


@dataclass(frozen=True)
class RowResult:
    row_number: int  # 1-based, counting the header as row 1
    ok: bool
    message: str
    values: tuple[str, ...]


@dataclass
class ImportPlan:
    rows: list[RowResult] = field(default_factory=list)
    ops: list[Op] = field(default_factory=list)
    # a current read in mA: (row, interface, the cell as written, the amperes stored) (5.3.0)
    milliamps: list[tuple[int, str, str, float]] = field(default_factory=list)

    @property
    def ok_count(self) -> int:
        return sum(r.ok for r in self.rows)

    @property
    def error_count(self) -> int:
        return len(self.rows) - self.ok_count


def _cell(row: list[str], mapping: dict[str, int], key: str) -> str:
    idx = mapping.get(key)
    return row[idx].strip() if idx is not None and idx < len(row) else ""


_VOLTAGE_TEXT = re.compile(r"^\s*(\d+(?:\.\d*)?|\.\d+)\s*v?\s*$", re.IGNORECASE)
MAX_VOLTAGE_V = 100_000.0


def _read_electrical(
    row: list[str], mapping: dict[str, int]
) -> tuple[float | None, float | None, str, str]:
    """(max current in A, voltage in V, the cell of a current given in mA, the reason the row is
    refused) of a row; None where the file gives no value. Never a guessed value."""
    from .devices import read_current

    text, unit = _cell(row, mapping, "current"), "A"
    if not text and _cell(row, mapping, "current_ma"):
        text, unit = _cell(row, mapping, "current_ma"), "mA"
    try:
        amps, said = read_current(text, unit)
    except edit.EditError as exc:
        return None, None, "", f"Max current: {str(exc).rstrip('.')}"
    volts_text = _cell(row, mapping, "voltage")
    volts: float | None = None
    if volts_text:
        m = _VOLTAGE_TEXT.match(volts_text)
        if m is None:
            return None, None, "", f"Voltage '{volts_text}' is not a number of volts (28 or 28 V)"
        volts = float(m.group(1))
        if not 0 < volts <= MAX_VOLTAGE_V:
            return (
                None,
                None,
                "",
                f"Voltage '{volts_text}' must be above 0 V and at most {MAX_VOLTAGE_V:g} V",
            )
    number = text.strip().rstrip("AaMm").strip()  # as written, without its unit (as pinouts do)
    return amps, volts, number if amps is not None and said == "mA" else "", ""


def _match_type(project: Project, text: str) -> str | None:
    low = text.casefold()
    for tid, t in sorted(project.interface_types.items()):
        if tid.casefold() == low or t.name.casefold() == low:
            return tid
    return None


def _match_unit(project: Project, text: str) -> str | None:
    low = text.casefold()
    for uid, u in sorted(project.units.items()):
        if uid.casefold() == low or u.name.casefold() == low:
            return uid
    return None


def plan_interface_import(project: Project, table: Table, mapping: dict[str, int]) -> ImportPlan:
    """Validate each data row; good rows become operations. The project itself is not changed."""
    plan = ImportPlan()
    if not table:
        return plan
    scratch = project
    seen = {i.casefold() for i in project.interfaces}
    for n, row in enumerate(table[1:], start=2):
        vals = tuple(_cell(row, mapping, k) for k, _ in FIELDS)
        iid, ty, a, b, red = vals
        error = ""
        tid = _match_type(project, ty)
        ua, ub = _match_unit(project, a), _match_unit(project, b)
        if not ID_RE.fullmatch(iid) or iid.endswith("."):
            error = f"Invalid interface ID '{iid}'"
        elif iid.casefold() in seen:
            error = f"ID {iid} is already used"
        elif tid is None:
            error = f"Unknown interface type '{ty}'"
        elif ua is None:
            error = f"Device '{a}' does not exist"
        elif ub is None:
            error = f"Device '{b}' does not exist"
        elif ua == ub:
            error = "A device cannot be connected to itself"
        elif red and red.casefold() not in ("nominal", "redundant", "none"):
            error = f"Redundancy must be nominal, redundant or none, not '{red}'"
        amps, volts, ma_text, problem = _read_electrical(row, mapping)
        error = error or problem
        if not error and tid is not None and ua is not None and ub is not None:
            try:
                ops, _ = edit.ops_add_interface(
                    scratch, tid, ua, ub, interface_id=iid, redundancy=red.casefold() or None
                )
            except edit.EditError as exc:
                error = str(exc)
            else:
                if amps is not None or volts is not None:  # values the file states, kept as read
                    ops = [_with_electrical(op, iid, amps, volts) for op in ops]
                scratch = edit.clone_with(scratch, ops)
                plan.ops.extend(ops)
                seen.add(iid.casefold())
                if ma_text and amps is not None:
                    plan.milliamps.append((n, iid, ma_text, amps))
        plan.rows.append(RowResult(n, not error, error, vals))
    return plan


def _with_electrical(op: Op, iid: str, amps: float | None, volts: float | None) -> Op:
    """`op` with the current and the voltage set when it puts the interface `iid`."""
    from .commands import Put
    from .model import InterfaceInstance, evolve

    obj = getattr(op, "obj", None)
    if isinstance(op, Put) and isinstance(obj, InterfaceInstance) and obj.id == iid:
        changes = {
            k: v for k, v in (("max_current_a", amps), ("voltage_v", volts)) if v is not None
        }
        return Put(op.collection, evolve(obj, **changes))
    return op
