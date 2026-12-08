# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The independent check of a harness plan (`.ods`) against the harness it was written from.

    problems = verify_plan(Path("bench_plan.ods"), load_harness("bench.yml"))   # [] = OK

It imports neither the writer (`hds.ods.odf`) nor the layout (`hds.ods.plan`): the words, the
columns and the rows of the plan are stated here a second time and worked out again from the view
(the WireViz harness, the sidecar and the config), wire by wire rather than pin by pin. It reads
the bytes of the file and checks:

1. the package: a zip with `mimetype` first and stored, the five entries in order, each stored with
   the date 1980-01-01, and a manifest that lists them;
2. the XML, parsed with `defusedxml` (a DOCTYPE or entity declaration is refused);
3. `table:calculation-settings` with regular expressions and wildcards off;
4. the sheets *Production*, *BOM*, *Pinout*, *Test* and *Provenance* in that order, and every cell
   of each: the value, its kind (text or number) and `to fill in` wherever the view holds no value;
   nothing more and nothing less. When a connector has rows in the sidecar, *Pinout* has the last
   column *Pin row*: the row of each pin on the face, empty for a pin in no row. When a wire has
   an EMC class in the sidecar, *Production* has the last column *EMC class*. On *Provenance*,
   the versions of Harness Design Studio and WireViz, and the name and SHA-256 of each input
   file, hashed here again from the files. Then, read from the sheets themselves: each connector
   has its block, each pin its row, each wire a row at each connected end on *Production* and one
   row on *Test*;
5. the search boxes: on each searched column, every data cell carries the conditional format
   `AND(box<>"";ISNUMBER(SEARCH(box;cell)))` with its base cell;
6. the print set-up of each sheet: A4 landscape, the fixed scale worked out here from the column
   widths of the file (the largest whole percent, at most 100, at which they print one page wide),
   no fit to pages, rows 1 to 3 repeated on every page, and the print range.

Not checked: the cell styles and how a program shows the file."""

from __future__ import annotations

import hashlib
import io
import math
import re
import zipfile
import zlib
from collections.abc import Iterable
from dataclasses import dataclass, field
from itertools import groupby
from pathlib import Path
from xml.etree.ElementTree import Element

from hds import __version__ as HDS_VERSION
from hds.adapter import HarnessView, WireView
from wireviz import __version__ as WIREVIZ_VERSION
from wireviz.wv_bom import bom_list, generate_bom

try:  # defusedxml refuses entity expansion and DTDs
    from defusedxml import ElementTree as _SafeET
except ImportError:  # pragma: no cover - defusedxml is a dependency of hds
    _SafeET = None

# ---- the words of the plan, stated here a second time -------------------------------------------

MIMETYPE = "application/vnd.oasis.opendocument.spreadsheet"
ENTRIES = ("mimetype", "META-INF/manifest.xml", "meta.xml", "styles.xml", "content.xml")
ZIP_DATE = (1980, 1, 1, 0, 0, 0)
TO_FILL = "to fill in"
SHEETS = ("Production", "BOM", "Pinout", "Test", "Provenance")
SEP = " · "
SEARCH = "Search:"
PAGE_MM = 276  # the printable width of A4 landscape, as the plan states it
A4_LANDSCAPE = ("297mm", "210mm", "landscape")
HEAD_ROWS = (0, 2)
DATA_ROW = 3
MAX_MESSAGES = 50
MAX_REPEAT = 100_000

HEADS = {
    "Production": (
        "Pin", "Signal", "Wire", "Goes to", "Wire part", "Colour", "Gauge", "Length", "Unit",
        "Length to (here)", "Length to (far end)", "Label", "Shield end (here)",
        "Shield end (far end)",
    ),
    "Pinout": (
        "Pin", "Signal", "Direction", "Level", "Current [A]", "Role", "Termination",
        "Contact part", "Function", "Wires",
    ),
    "Test": ("Test", "Wire", "From", "To", "Signal", "Expected", "Result", "Checked by"),
    "Provenance": ("Item", "Value", "SHA-256"),
}  # fmt: skip
SEARCHED = {
    "Production": ("Signal", "Wire", "Goes to", "Label"),
    "BOM": ("Description", "Designators"),
    "Pinout": ("Signal", "Function", "Wires"),
    "Test": ("Wire", "Signal"),
    "Provenance": ("Value",),
}
BOM_PART_COLUMNS = ("P/N", "Manufacturer", "MPN", "Supplier", "SPN")

Value = str | int | float
Rows = list[tuple[Value, ...]]

_NS = {
    "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
    "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
    "style": "urn:oasis:names:tc:opendocument:xmlns:style:1.0",
    "fo": "urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0",
    "manifest": "urn:oasis:names:tc:opendocument:xmlns:manifest:1.0",
}


def _q(prefix: str, name: str) -> str:
    return f"{{{_NS[prefix]}}}{name}"


class _Unreadable(ValueError):
    pass


# ---- what the plan must hold, worked out from the view ------------------------------------------


def _nat(text: str) -> tuple[tuple[int, int | str], ...]:
    return tuple(
        (1, int(s)) if d else (0, s)
        for d, s in ((d, "".join(g)) for d, g in groupby(text, key=str.isdecimal))
    )


def _wire_order(w: WireView) -> tuple[object, ...]:
    return (_nat(w.cable), w.wire == "s", _nat(w.wire))


def _given(v: object) -> Value:
    if v is None or v == "":
        return TO_FILL
    if isinstance(v, int | float) and not isinstance(v, bool):
        return v
    return str(v)


def _num_text(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else repr(v)


def _heading(view: HarnessView, cid: str, pinout: bool) -> str:
    c = view.connector(cid)
    assert c is not None
    m = c.meta
    words = [
        cid,
        "splice" if c.is_splice else "connector",
        "type: " + (" ".join(filter(None, (c.type, c.subtype))) or TO_FILL),
        "part: " + (m.part_id or TO_FILL),
    ]
    if not c.is_splice:
        words += [
            f"mates: {m.mates_device or TO_FILL} / {m.mates_connector or TO_FILL}",
            "length to: " + (m.length_to or TO_FILL),
        ]
    if pinout:
        words += [
            "manufacturer: " + (m.manufacturer or TO_FILL),
            f"ICD: {m.icd_doc or TO_FILL} version {m.icd_version or TO_FILL}",
            "depth [mm]: " + (TO_FILL if m.depth_mm is None else _num_text(m.depth_mm)),
            "max mating cycles: "
            + (TO_FILL if m.max_mating_cycles is None else str(m.max_mating_cycles)),
        ]
    return SEP.join(words)


def _ends(view: HarnessView) -> dict[tuple[str, str], list[tuple[WireView, str]]]:
    """(connector, pin) -> the wire ends there, end "a" (from) or "b" (to)."""
    out: dict[tuple[str, str], list[tuple[WireView, str]]] = {}
    for w in view.wires():
        if w.from_connector is not None and w.from_pin is not None:
            out.setdefault((w.from_connector, w.from_pin), []).append((w, "a"))
        if w.to_connector is not None and w.to_pin is not None:
            out.setdefault((w.to_connector, w.to_pin), []).append((w, "b"))
    for ends in out.values():
        ends.sort(key=lambda e: (_wire_order(e[0]), e[1]))
    return out


def _shield(view: HarnessView, w: WireView, end: str) -> Value:
    shielded = {c.id: c.shield for c in view.cables()}
    if not shielded.get(w.cable):
        return "no shield"
    s = view.meta.wire(w.cable, "s")
    if end == "a":
        kind, pin = w.meta.shield_end_a or s.shield_end_a, w.meta.shield_pin_a or s.shield_pin_a
    else:
        kind, pin = w.meta.shield_end_b or s.shield_end_b, w.meta.shield_pin_b or s.shield_pin_b
    if not kind:
        return TO_FILL
    return kind + (f" (pin {pin})" if pin else "")


def _end_row(view: HarnessView, cid: str, pin: str, w: WireView, end: str) -> tuple[Value, ...]:
    if end == "a":
        far, far_pin = w.to_connector, w.to_pin
    else:
        far, far_pin = w.from_connector, w.from_pin
    far_view = view.connector(far) if far else None
    here_view = view.connector(cid)
    goes = "open end"
    if far is not None:
        goes = f"{far}.{far_pin}" + (" (splice)" if far_view and far_view.is_splice else "")
    gauge: str | None = None
    if not w.is_shield and w.gauge:
        gauge = w.gauge + (f" {w.gauge_unit}" if w.gauge_unit else "")
    length: Value = TO_FILL if not w.length > 0 else round(w.length, 9)
    unit: Value = TO_FILL if not w.length > 0 else _given(w.length_unit)
    return (
        pin,
        _given(view.signal_of(cid, pin) or view.signal_of(far, far_pin)),
        f"{w.cable}:{w.wire}",
        goes,
        _given(w.meta.part_id),
        _given(w.colour),
        _given(gauge),
        length,
        unit,
        _given(here_view.meta.length_to) if here_view else TO_FILL,
        "open end" if far_view is None else _given(far_view.meta.length_to),
        _given(w.meta.label or w.label),
        _shield(view, w, end),
        _shield(view, w, {"a": "b", "b": "a"}[end]),
        *((_given(w.meta.emc_class),) if _emc(view) else ()),
    )


def _emc(view: HarnessView) -> bool:
    """Whether a wire has an EMC class in the sidecar (then Production has the last column)."""
    return any(w.meta.emc_class for w in view.wires())


def _production(view: HarnessView) -> Rows:
    ends = _ends(view)
    rows: Rows = []
    order = sorted(view.connectors(), key=lambda c: (c.is_splice, _nat(c.id)))
    for c in order:
        rows.append((_heading(view, c.id, False),))
        run: list[str] = []
        for p in [*c.pins, None]:  # None closes the last run
            here = ends.get((c.id, p), []) if p is not None else []
            signal = c.signals.get(p, "") if p is not None else ""
            if p is not None and not here and not signal:
                run.append(p)
                continue
            if run:
                rows.append((run[0] if len(run) == 1 else f"{run[0]} to {run[-1]}", "", "(spare)"))
                run = []
            if p is None:
                break
            if not here:
                rows.append((p, signal, "(no wire)"))
            rows += [_end_row(view, c.id, p, w, end) for w, end in here]
    return rows


def _bom(view: HarnessView) -> tuple[tuple[str, ...], Rows]:
    entries = generate_bom(view.harness)
    table = bom_list(entries)
    head = tuple(str(h) for h in table[0])
    rows: Rows = []
    for entry, texts in zip(entries, table[1:], strict=True):
        row: list[Value] = []
        for h, text in zip(head, texts, strict=True):
            if h == "Id":
                row.append(int(entry["id"]))
            elif h == "Qty":
                row.append(entry["qty"])
            elif h in BOM_PART_COLUMNS:
                row.append(text or TO_FILL)
            else:
                row.append(str(text))
        rows.append(tuple(row))
    return head, rows


def _faced(view: HarnessView) -> bool:
    """Whether a connector that is not a splice has rows in the sidecar."""
    return any(not c.is_splice and c.meta.rows is not None for c in view.connectors())


def _face_row(rows: tuple[tuple[str, ...], ...], pin: str) -> Value:
    """The row of `pin` (from 1), read here again from the rows; "" for a pin in no row."""
    return next((n for n, row in enumerate(rows, start=1) if pin in row), "")


def _pinout(view: HarnessView) -> Rows:
    ends = _ends(view)
    faced = _faced(view)
    rows: Rows = []
    for c in sorted(view.connectors(), key=lambda x: _nat(x.id)):
        if c.is_splice:
            continue
        face = c.meta.rows.rows if c.meta.rows is not None else ()
        rows.append((_heading(view, c.id, True),))
        for p in c.pins:
            m = c.pin(p)
            ids = list(dict.fromkeys(f"{w.cable}:{w.wire}" for w, _ in ends.get((c.id, p), [])))
            rows.append(
                (
                    p,
                    _given(c.signals.get(p)),
                    _given(m.direction),
                    _given(m.level),
                    _given(m.current_a),
                    _given(m.role),
                    _given(m.termination),
                    _given(m.contact_part),
                    _given(m.function),
                    ", ".join(ids) if ids else "(no wire)",
                    *((_face_row(face, p),) if faced else ()),
                )
            )
    return rows


def _test(view: HarnessView) -> Rows:
    rows: Rows = []
    for n, w in enumerate(sorted(view.wires(), key=_wire_order), start=1):
        a = "open end" if w.from_connector is None else f"{w.from_connector}.{w.from_pin}"
        b = "open end" if w.to_connector is None else f"{w.to_connector}.{w.to_pin}"
        signal = view.signal_of(w.from_connector, w.from_pin) or view.signal_of(
            w.to_connector, w.to_pin
        )
        open_end = w.from_connector is None or w.to_connector is None
        expected = "no continuity test (open end)" if open_end else "continuity"
        rows.append((n, f"{w.cable}:{w.wire}", a, b, _given(signal), expected))
    return rows


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _name(path: Path, folder: Path | None) -> str:
    """The name of an input: relative to the harness folder, else its file name."""
    if folder is not None:
        try:
            return path.resolve().relative_to(folder.resolve()).as_posix()
        except ValueError:
            pass
    return path.name


def _provenance(view: HarnessView) -> Rows:
    rows: Rows = [
        ("Made by", f"Harness Design Studio {HDS_VERSION}", ""),
        ("WireViz", f"WireViz {WIREVIZ_VERSION}", ""),
    ]
    folder = view.path.parent if view.path is not None else None
    if view.path is not None:
        rows.append(("Harness file", _name(view.path, folder), _sha256(view.path)))
    if view.meta_path is not None and view.meta_path.is_file():
        rows.append(("Sidecar", _name(view.meta_path, folder), _sha256(view.meta_path)))
    directory = view.config.directory
    for name in ("derating", "emc", "segregation", "parts"):
        f = view.config.files.get(name)
        path = directory / f"{name}.json" if directory is not None else None
        if f is None or not f.present or path is None or not path.is_file():
            continue
        flag = " (placeholder)" if f.placeholder else ""
        rows.append(("Config file", _name(path, folder) + flag, _sha256(path)))
    return rows


@dataclass
class _Want:
    head: tuple[str, ...]
    rows: Rows

    def grid(self, sheet: str, title: str) -> dict[tuple[int, int], Value]:
        out: dict[tuple[int, int], Value] = {(0, 0): f"{title}{SEP}{sheet}", (1, 0): SEARCH}
        for c, h in enumerate(self.head):
            out[2, c] = h
        for r, row in enumerate(self.rows, start=DATA_ROW):
            for c, v in enumerate(row):
                if v != "":
                    out[r, c] = v
        return out

    @property
    def last_row(self) -> int:
        """The 1-based number of the last row of the print range and the search formats."""
        return max(DATA_ROW + len(self.rows), DATA_ROW + 1)


def _expected(view: HarnessView) -> dict[str, _Want]:
    bom_head, bom_rows = _bom(view)
    return {
        "Production": _Want(
            HEADS["Production"] + (("EMC class",) if _emc(view) else ()), _production(view)
        ),
        "BOM": _Want(bom_head, bom_rows),
        "Pinout": _Want(HEADS["Pinout"] + (("Pin row",) if _faced(view) else ()), _pinout(view)),
        "Test": _Want(HEADS["Test"], _test(view)),
        "Provenance": _Want(HEADS["Provenance"], _provenance(view)),
    }


# ---- reading the file -----------------------------------------------------------------------


def _parse(name: str, data: bytes) -> Element:
    if _SafeET is not None:
        try:
            root: Element = _SafeET.fromstring(data, forbid_dtd=True)
        except Exception as exc:  # defusedxml raises its own errors and ParseError
            raise _Unreadable(f"{name} cannot be read as safe XML ({type(exc).__name__})") from exc
        return root
    low = data.lower()  # pragma: no cover - the fallback without defusedxml
    if b"<!doctype" in low or b"<!entity" in low:  # pragma: no cover
        raise _Unreadable(f"{name} holds a DOCTYPE or entity declaration")
    from xml.etree import ElementTree  # pragma: no cover

    return ElementTree.fromstring(data)  # pragma: no cover  # noqa: S314


def _package(data: bytes) -> tuple[list[str], dict[str, bytes]]:
    problems: list[str] = []
    entries: dict[str, bytes] = {}
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            infos = z.infolist()
            names = [i.filename for i in infos]
            if names[:1] != ["mimetype"]:
                problems.append("package: mimetype is not the first entry")
            if names != list(ENTRIES):
                problems.append(f"package: the entries are {', '.join(names) or 'none'}")
            for i in infos:
                if i.compress_type != zipfile.ZIP_STORED and i.filename == "mimetype":
                    problems.append("package: mimetype is compressed; it must be stored")
                if i.date_time != ZIP_DATE:
                    problems.append(f"package: {i.filename} is dated {i.date_time}, not 1980-01-01")
            for name in dict.fromkeys(names):
                if name in ENTRIES:
                    entries[name] = z.read(name)
    except (zipfile.BadZipFile, zlib.error, OSError, EOFError, KeyError, ValueError) as exc:
        return [*problems, f"package: not a readable zip ({type(exc).__name__})"], entries
    if entries.get("mimetype", MIMETYPE.encode()) != MIMETYPE.encode():
        problems.append(f"package: the mimetype is not {MIMETYPE}")
    return problems, entries


def _manifest(root: Element) -> list[str]:
    listed = {
        e.get(_q("manifest", "full-path"), "") for e in root.iter(_q("manifest", "file-entry"))
    }
    want = {"/", *ENTRIES[2:]}
    if listed != want:
        return [f"manifest: lists {sorted(listed)}, not {sorted(want)}"]
    return []


@dataclass
class _Got:
    kind: str  # "float", "string" or ""
    value: str | float


@dataclass
class _Table:
    name: str
    cells: dict[tuple[int, int], _Got] = field(default_factory=dict)
    maps: dict[tuple[int, int], tuple[tuple[str, str], ...]] = field(default_factory=dict)
    widths: list[str | None] = field(default_factory=list)  # the style name of each column
    heading: tuple[int, int] | None = None
    print_range: str = ""
    style: str = ""


def _count(e: Element, attr: str) -> int:
    n = int(e.get(_q("table", attr), "1"))
    if not 1 <= n <= MAX_REPEAT:
        raise _Unreadable(f"a {attr} of {n} is not a count a plan has")
    return n


def _text(p: Element) -> str:
    out = [p.text or ""]
    for child in p:
        if child.tag == _q("text", "s"):
            out.append(" " * int(child.get(_q("text", "c"), "1")))
        elif child.tag == _q("text", "tab"):
            out.append("\t")
        elif child.tag == _q("text", "line-break"):
            out.append("\n")
        else:
            out.append(_text(child))
        out.append(child.tail or "")
    return "".join(out)


def _cell_maps(content: Element) -> dict[str, tuple[tuple[str, str], ...]]:
    out = {}
    for st in content.iter(_q("style", "style")):
        maps = []
        for m in st.findall(_q("style", "map")):
            cond = m.get(_q("style", "condition"), "")
            if cond.startswith("is-true-formula(") and cond.endswith(")"):
                cond = cond[len("is-true-formula(") : -1]
            maps.append((cond, m.get(_q("style", "base-cell-address"), "")))
        if maps:
            out[st.get(_q("style", "name"), "")] = tuple(maps)
    return out


def _tables(content: Element) -> list[_Table]:
    maps = _cell_maps(content)
    out = []
    for table in content.iter(_q("table", "table")):
        t = _Table(
            table.get(_q("table", "name"), ""),
            print_range=table.get(_q("table", "print-ranges"), ""),
            style=table.get(_q("table", "style-name"), ""),
        )
        for col in table.iter(_q("table", "table-column")):
            t.widths += [col.get(_q("table", "style-name"))] * _count(
                col, "number-columns-repeated"
            )
        r = 0
        for child in table:
            group = child.tag == _q("table", "table-header-rows")
            if not group and child.tag != _q("table", "table-row"):
                continue
            first = r
            for row in child.iter(_q("table", "table-row")) if group else [child]:
                n_rows = _count(row, "number-rows-repeated")
                c = 0
                for cell in row:
                    n = _count(cell, "number-columns-repeated")
                    kind = cell.get(_q("office", "value-type"), "")
                    shown = "\n".join(_text(p) for p in cell.findall(_q("text", "p")))
                    value: str | float = shown
                    if kind == "float":
                        value = float(cell.get(_q("office", "value"), "nan"))
                    style = maps.get(cell.get(_q("table", "style-name"), ""), ())
                    for rr in range(r, r + n_rows):
                        for cc in range(c, c + n):
                            if kind or shown:
                                t.cells[rr, cc] = _Got(kind, value)
                            if style:
                                t.maps[rr, cc] = style
                    c += n
                r += n_rows
            if group and r > first:
                t.heading = (first, r - 1)
        out.append(t)
    return out


def _col(c: int) -> str:
    name = ""
    c += 1
    while c:
        c, rest = divmod(c - 1, 26)
        name = chr(65 + rest) + name
    return name


def _quoted(sheet: str) -> str:
    if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", sheet):
        return sheet
    return "'" + sheet.replace("'", "''") + "'"


# ---- the checks -------------------------------------------------------------------------------


def _show(v: object) -> str:
    return "nothing" if v is None else repr(v)


def _same(want: Value, got: _Got | None) -> bool:
    if got is None:
        return False
    if isinstance(want, str):
        return got.kind == "string" and got.value == want
    return (
        got.kind == "float"
        and isinstance(got.value, float)
        and math.isclose(got.value, float(want), rel_tol=0, abs_tol=1e-9)
    )


def _check_cells(sheet: str, t: _Table, want: dict[tuple[int, int], Value]) -> Iterable[str]:
    for r, c in sorted({*want, *t.cells}):
        w, g = want.get((r, c)), t.cells.get((r, c))
        if w is None:
            if g is not None and g.value != "":
                yield f"{sheet} {_col(c)}{r + 1}: holds {g.value!r}, where the plan has nothing"
        elif not _same(w, g):
            yield f"{sheet} {_col(c)}{r + 1}: expected {w!r}, found {_show(g and g.value)}"


def _check_search(sheet: str, t: _Table, want: _Want) -> Iterable[str]:
    for name in SEARCHED[sheet]:
        if name not in want.head:
            continue
        c = want.head.index(name)
        L = _col(c)
        formula = f'AND([.${L}$2]<>"";ISNUMBER(SEARCH([.${L}$2];[.{L}{DATA_ROW + 1}])))'
        base = f"{_quoted(sheet)}.{L}{DATA_ROW + 1}"
        if (1, c) in t.cells:
            yield f"{sheet} {L}2: the search box of {name} is not empty"
        missing = [
            r
            for r in range(DATA_ROW, want.last_row)
            if (formula, base) not in t.maps.get((r, c), ())
        ]
        if missing:
            yield (
                f"{sheet} column {L} ({name}): {len(missing)} cell(s) from {L}{missing[0] + 1} "
                'lack the search format AND(box<>"";ISNUMBER(SEARCH(box;cell)))'
            )


def _pages(content: Element, styles: Element) -> tuple[dict[str, str], dict[str, Element | None]]:
    """Column widths by column style; page-layout properties by table style."""
    widths: dict[str, str] = {}
    masters: dict[str, str] = {}
    for st in content.iter(_q("style", "style")):
        name, family = st.get(_q("style", "name"), ""), st.get(_q("style", "family"), "")
        if family == "table-column":
            props = st.find(_q("style", "table-column-properties"))
            widths[name] = props.get(_q("style", "column-width"), "") if props is not None else ""
        elif family == "table":
            masters[name] = st.get(_q("style", "master-page-name"), "")
    layouts = {
        lay.get(_q("style", "name"), ""): lay.find(_q("style", "page-layout-properties"))
        for lay in styles.iter(_q("style", "page-layout"))
    }
    pages = {
        m.get(_q("style", "name"), ""): layouts.get(m.get(_q("style", "page-layout-name"), ""))
        for m in styles.iter(_q("style", "master-page"))
    }
    return widths, {t: pages.get(mp) for t, mp in masters.items()}


def _check_print(
    sheet: str,
    t: _Table,
    want: _Want,
    widths: dict[str, str],
    pages: dict[str, Element | None],
) -> Iterable[str]:
    last_col = _col(len(want.head) - 1)
    q = _quoted(sheet)
    rng = f"{q}.A1:{q}.{last_col}{want.last_row}"
    if t.print_range != rng:
        yield f"{sheet}: prints the range {t.print_range or 'of the whole sheet'!r}, not {rng!r}"
    if t.heading != HEAD_ROWS:
        got = f"rows {t.heading[0] + 1} to {t.heading[1] + 1}" if t.heading else "no rows"
        yield f"{sheet}: repeats {got} on every printed page, not rows 1 to 3"
    page = pages.get(t.style)
    if page is None:
        yield f"{sheet}: has no page layout"
        return
    got_page = tuple(
        page.get(_q(*a), "")
        for a in (("fo", "page-width"), ("fo", "page-height"), ("style", "print-orientation"))
    )
    if got_page != A4_LANDSCAPE:
        yield f"{sheet}: the page is {' '.join(got_page)}, not A4 landscape"
    if page.get(_q("style", "scale-to-pages")) is not None:
        yield f"{sheet}: is fitted to pages; the plan prints at a fixed scale"
    mm: list[float] = []
    for c in range(len(want.head)):
        style = t.widths[c] if c < len(t.widths) else None
        m = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)mm", widths.get(style or "", ""))
        if m is None:
            yield f"{sheet}: column {_col(c)} has no width in mm"
            return
        mm.append(float(m.group(1)))
    total = sum(mm)
    scale = 100 if total <= 0 else min(100, max(10, math.floor(PAGE_MM * 100 / total)))
    if page.get(_q("style", "scale-to")) != f"{scale}%":
        found = page.get(_q("style", "scale-to")) or "no fixed scale"
        yield f"{sheet}: prints at {found}, not {scale}% (one page wide at its column widths)"


def _check_coverage(view: HarnessView, tables: dict[str, _Table]) -> Iterable[str]:
    """Read from the sheets themselves: every connector, pin and wire is where it belongs."""

    def column_texts(sheet: str, c: int) -> list[str]:
        t = tables.get(sheet)
        if t is None:
            return []
        return [str(g.value) for (r, cc), g in sorted(t.cells.items()) if cc == c and r >= DATA_ROW]

    bands = column_texts("Production", 0)
    pin_bands = column_texts("Pinout", 0)
    for c in view.connectors():
        if not any(b.startswith(c.id + SEP) for b in bands):
            yield f"Production: connector {c.id} has no block"
        if not c.is_splice and not any(b.startswith(c.id + SEP) for b in pin_bands):
            yield f"Pinout: connector {c.id} has no block"
    wires_prod = column_texts("Production", 2)
    wires_test = column_texts("Test", 1)
    for w in view.wires():
        wid = f"{w.cable}:{w.wire}"
        n = (w.from_connector is not None) + (w.to_connector is not None)
        if wires_prod.count(wid) != n:
            found = wires_prod.count(wid)
            yield f"Production: wire {wid} is in {found} row(s), not {n} (one per end)"
        if wires_test.count(wid) != 1:
            yield f"Test: wire {wid} is in {wires_test.count(wid)} row(s), not 1"


def _check(path: Path, view: HarnessView) -> list[str]:
    try:
        data = Path(path).read_bytes()
    except OSError as exc:
        return [f"the plan cannot be read ({type(exc).__name__})"]
    problems, entries = _package(data)
    if any(name not in entries for name in ("META-INF/manifest.xml", "styles.xml", "content.xml")):
        return [*problems, "package: the manifest, styles.xml or content.xml is missing"]
    try:
        problems += _manifest(_parse("META-INF/manifest.xml", entries["META-INF/manifest.xml"]))
        content = _parse("content.xml", entries["content.xml"])
        styles = _parse("styles.xml", entries["styles.xml"])
        tables = _tables(content)
    except (_Unreadable, ValueError) as exc:
        return [*problems, str(exc)]
    sheet_el = content.find(f"{_q('office', 'body')}/{_q('office', 'spreadsheet')}")
    calc = None if sheet_el is None else sheet_el.find(_q("table", "calculation-settings"))
    for a in ("use-regular-expressions", "use-wildcards"):
        if calc is None or calc.get(_q("table", a)) != "false":
            problems.append(f"content.xml: table:calculation-settings does not set table:{a}=false")
    names = tuple(t.name for t in tables)
    if names != SHEETS:
        problems.append(f"the sheets are {', '.join(names) or 'none'}, not {', '.join(SHEETS)}")
    by_name = {t.name: t for t in tables}
    expected = _expected(view)
    widths, pages = _pages(content, styles)
    for sheet in SHEETS:
        t = by_name.get(sheet)
        if t is None:
            continue
        want = expected[sheet]
        problems += _check_cells(sheet, t, want.grid(sheet, view.name))
        problems += _check_search(sheet, t, want)
        problems += _check_print(sheet, t, want, widths, pages)
    problems += _check_coverage(view, by_name)
    return problems


def verify_plan(path: Path, view: HarnessView) -> list[str]:
    """The problems of the plan at `path` against `view`, one sentence each; [] when it holds
    exactly what the view says. At most `MAX_MESSAGES` are listed, then a count of the rest."""
    problems = list(dict.fromkeys(_check(path, view)))
    if len(problems) > MAX_MESSAGES:
        rest = len(problems) - MAX_MESSAGES
        problems = [*problems[:MAX_MESSAGES], f"... and {rest} more problem(s)"]
    return problems


__all__ = ["verify_plan"]
