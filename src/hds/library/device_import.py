# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A device of the connector library made from a table (`read_device_table`: CSV or `.ods`) or
from the connector parts of a KiCad netlist (`read_kicad_netlist`, `import_kicad`)."""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any

from hds.config import KicadSettings
from hds.library.device_data import (
    CONNECTOR_COLUMNS,
    DEVICE_ATTRS,
    DEVICE_COLUMNS,
    DEVICE_FIELDS,
    DEVICE_PIN_FIELDS,
    NEEDED_COLUMNS,
    DeviceConnector,
    DevicePin,
    _device_pin_record,
    save_device,
)
from hds.library.reading import LibraryError, is_excluded
from hds.odf_read import OdsError, ods_rows
from hds.pin_rows import natural_key
from hds.pin_words import (
    DirectionWord,
    WordError,
    column_aliases,
    column_key,
    direction_words,
    is_plain,
    note_with_word,
    read_direction,
)
from hds.sexpr import SexprError, SList, read_sexpr


class DeviceTableError(LibraryError):
    """A device table cannot be read. The message names the file and the row."""


TABLE_SUFFIXES = (".csv", ".ods")  # the device tables that `read_device_table` reads


def _csv_rows(path: Path) -> Iterator[tuple[int, list[str]]]:
    """The rows of a CSV table in UTF-8: (line number, cells)."""
    try:
        text = path.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError:
        raise DeviceTableError(
            f"{path.name}: the file is not UTF-8 text. Save it as UTF-8."
        ) from None
    reader = csv.reader(io.StringIO(text, newline=""))
    for row in reader:
        yield reader.line_num, row


def _ods_rows(path: Path) -> Iterator[tuple[int, list[str]]]:
    """The rows of the first sheet of an `.ods` table (`hds.odf_read.ods_rows`); a problem of the
    file is a `DeviceTableError` with the same text."""
    try:
        yield from ods_rows(path)
    except OdsError as exc:
        raise DeviceTableError(str(exc)) from None


def _device_head(
    cells: list[str],
    where: str,
    aliases: Mapping[str, str] | None = None,
    connector: str | None = None,
) -> list[str]:
    """The columns of the header row of a device table, as their column keys: a column key in
    any case, or a heading of the team (`hds.pin_words`: `Pinout` is `pin`, and `pin_columns` of
    `naming.json`). An unknown column, a column twice or a missing needed column is a
    `DeviceTableError`; the column `connector` may be missing when `connector` gives it."""
    table = column_aliases() if aliases is None else aliases
    head = []
    for c in cells:
        key = column_key(c, DEVICE_COLUMNS, table)
        if key is None:
            raise DeviceTableError(
                f"{where}: unknown column {c.casefold()!r}; the columns are "
                f"{', '.join(DEVICE_COLUMNS)} (or a heading of pin_columns of naming.json)."
            )
        head.append(key)
    twice = [c for c in head if head.count(c) > 1]
    if twice:
        raise DeviceTableError(f"{where}: the column {twice[0]} is there twice.")
    needed = [c for c in NEEDED_COLUMNS if not (c == "connector" and connector)]
    missing = [c for c in needed if c not in head]
    if missing:
        hint = " (or give the connector with --connector)" if missing[0] == "connector" else ""
        raise DeviceTableError(f"{where}: the column {missing[0]} is missing{hint}.")
    return head


@dataclass
class _TableConnector:
    """A connector of a device table while it is read: its pins by name with their row number,
    and the values of its connector columns (`CONNECTOR_COLUMNS`; not there until a row gives
    them)."""

    pins: dict[str, tuple[int, DevicePin]] = field(default_factory=dict)
    values: dict[str, str] = field(default_factory=dict)

    def set_once(self, key: str, given: str | None, connector: str, where: str) -> None:
        """Set a connector column (`key`) from a row; a second, different value of one
        connector is a `DeviceTableError`."""
        if not given:
            return
        have = self.values.get(key)
        if have is not None and have != given:
            raise DeviceTableError(
                f"{where}: connector {connector} has the {key} {have!r} on an earlier row, not "
                f"{given!r}."
            )
        self.values[key] = given


class _DeviceRows:
    """The pin rows of a device table, read one after the other: the connectors in the order of
    their first row. A row without a connector belongs to the connector of the row above."""

    def __init__(
        self, words: Mapping[str, DirectionWord] | None = None, connector: str | None = None
    ) -> None:
        self.found: dict[str, _TableConnector] = {}
        self.current: str | None = connector
        self.words = direction_words() if words is None else words
        self.became: dict[str, list[str]] = {}  # what each direction word became -> its pins

    def add(self, n: int, value: Mapping[str, str], where: str) -> None:
        """Add the row `n` (cells by column) or raise `DeviceTableError` with `where`."""
        connector = value.get("connector") or self.current
        if not connector:
            raise DeviceTableError(f"{where}: give the connector.")
        self.current = connector
        rec = self.found.setdefault(connector, _TableConnector())
        for key in CONNECTOR_COLUMNS:
            rec.set_once(key, value.get(key) or None, connector, where)
        pin = value["pin"]
        if not pin:
            raise DeviceTableError(f"{where}: give the pin.")
        if pin in rec.pins:
            raise DeviceTableError(
                f"{where}: connector {connector} has the pin {pin} on row {rec.pins[pin][0]} "
                "already."
            )
        try:  # the team's word (PWR-IN, I/O, -) through the table of direction words
            word = read_direction(value.get("direction") or "", self.words)
        except WordError as exc:
            raise DeviceTableError(f"{where}: {exc}.") from None
        direction = word.direction if word is not None else None
        given: dict[str, Any] = {
            k: value.get(k) or None for k in DEVICE_PIN_FIELDS if k != "direction"
        }
        if word is not None:
            if word.role and not given.get("role"):  # a role of its own cell comes first
                given["role"] = word.role
            given["notes"] = note_with_word(given.get("notes"), word.word)
            self.became.setdefault(word.became(), []).append(f"{connector}:{pin}")
        device_pin = DevicePin(
            pin,
            direction=direction,
            signal=value.get("signal") or None,
            colour=value.get("colour") or None,
            **given,
        )
        try:  # a number that is not one, a role or colour that is refused: named with the row
            _device_pin_record(connector, device_pin)
        except LibraryError as exc:
            raise DeviceTableError(f"{where}: {exc}") from None
        rec.pins[pin] = (n, device_pin)

    def report(self) -> list[str]:
        """One line per direction word that is not a plain direction: what it became and on
        how many pins (`PWR-IN -> direction in, role power: 2 pins`)."""
        out = []
        for became, pins in self.became.items():
            if is_plain(became.split(" -> ", 1)[0]) and " -> nothing" not in became:
                continue
            out.append(f"{became}: {len(pins)} pin{'' if len(pins) == 1 else 's'}")
        return out

    def connectors(self) -> list[DeviceConnector]:
        out = []
        for cid, rec in self.found.items():
            v = rec.values
            part: dict[str, Any] = {k: v.get(k) for k in DEVICE_ATTRS}
            out.append(
                DeviceConnector(
                    cid,
                    interface=v.get("interface"),
                    pins=tuple(p for _n, p in rec.pins.values()),
                    fields={k: v[k] for k in DEVICE_FIELDS if k in v},
                    **part,
                )
            )
        return out


# A table that gives signal names under `function` (as the example of 6.37.0 did) gives its pins
# no pin labels: the plan lists their signals as to fill in, Rename signal finds no such signal,
# and Pins of a link shows the function (WALKWIN-02). A note, nothing refused.
NO_SIGNAL_COLUMN = (
    "no signal column: the pins get no signal names (pin labels), so the plan, Rename signal "
    "and Pins of a link find no signal on them. Put the signal names under signal; function is "
    "a text about the pin."
)


def read_device_table(
    path: str | Path,
    *,
    words: Mapping[str, DirectionWord] | None = None,
    aliases: Mapping[str, str] | None = None,
    connector: str | None = None,
    report: list[str] | None = None,
    notes: list[str] | None = None,
) -> list[DeviceConnector]:
    """The connectors of a device table: a CSV file in UTF-8, or the first sheet of an `.ods`
    file, with a header row of the columns `DEVICE_COLUMNS` (`connector` and `pin` are needed;
    case and spaces at the ends do not matter) and one row per pin. The connector and its
    connector columns (`CONNECTOR_COLUMNS`: interface, type, ..., rows) can be on each row of a
    connector or only on its first row. Strict: an unknown column, a column twice, a row without
    a pin, a direction word that the table of direction words does not hold, a pin value that
    the sidecar refuses (a current that is not a number), a pin twice in one connector, or two
    different values of one connector column of one connector is a `DeviceTableError` with the
    row; a connector value
    that the sidecar refuses (a depth that is not a number) is a `LibraryError` of `save_device`
    that names the connector. An `.ods` file that is not a zip, or whose content is larger
    than 50 MB, is a `DeviceTableError` too.

    A team's pin table reads as it is (R104 TPL-05): its headings through `aliases`
    (`hds.pin_words.column_aliases`: `Pinout` is `pin`), its direction words through `words`
    (`hds.pin_words.direction_words`: `PWR-IN` is direction `in` and role `power`, `-` is none;
    the word is kept in the pin notes). A table without the column `connector` (one sheet per
    connector) gives its pins to `connector`. `report` (when given) gets one line per direction
    word that is not a plain direction: what it became and on how many pins. `notes` (when
    given) gets `NO_SIGNAL_COLUMN` for a table with a `function` and no `signal` column."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix not in TABLE_SUFFIXES:
        raise DeviceTableError(
            f"{path.name}: give a .csv file (UTF-8) or an .ods file (OpenDocument spreadsheet)."
        )
    rows = _csv_rows(path) if suffix == ".csv" else _ods_rows(path)
    head: list[str] | None = None
    table = _DeviceRows(words, connector)
    for n, row in rows:
        cells = [c.strip() for c in row]
        if not any(cells):
            continue
        where = f"{path.name}, row {n}"
        if head is None:
            head = _device_head(cells, where, aliases, connector)
            continue
        if len(cells) > len(head):
            raise DeviceTableError(f"{where}: the row has more cells than the header.")
        table.add(n, dict(zip(head, cells + [""] * (len(head) - len(cells)), strict=True)), where)
    if head is None:
        raise DeviceTableError(f"{path.name}: the file has no header row.")
    if not table.found:
        raise DeviceTableError(f"{path.name}: the file has no pin rows.")
    if report is not None:
        report += table.report()
    if notes is not None and "function" in head and "signal" not in head:
        notes.append(NO_SIGNAL_COLUMN)
    return table.connectors()


def import_device(
    table: str | Path,
    library_dir: str | Path,
    name: str,
    *,
    replace_device: bool = False,
    words: Mapping[str, DirectionWord] | None = None,
    aliases: Mapping[str, str] | None = None,
    connector: str | None = None,
    report: list[str] | None = None,
    notes: list[str] | None = None,
) -> tuple[Path, Path | None]:
    """Read the device table `table` (`read_device_table`, with `words`, `aliases`, `connector`,
    `report` and `notes`) and write the device `name` into the library folder (`save_device`).
    Nothing is written when a row has a problem."""
    found = read_device_table(
        table, words=words, aliases=aliases, connector=connector, report=report, notes=notes
    )
    return save_device(library_dir, name, found, replace_device=replace_device)


# ---- a device from a KiCad netlist ---------------------------------------------------------------
# The KiCad S-expression netlist (`.net`), version "E" (KiCad 6 to 9) and "D" (KiCad 5). The
# import reads only the pins of the connector parts (`KicadSettings.references`); which of them go
# off the board is a decision of a person: the settings only pre-set the ticks.
KICAD_VERSIONS = ("D", "E")
MAX_NETLIST_BYTES = 50 * 1024 * 1024
KICAD_EXPORT_HINT = (
    "Export the netlist in the KiCad schematic editor (File > Export > Netlist, format KiCad), "
    "or type: kicad-cli sch export netlist -o BOARD.net BOARD.kicad_sch"
)
NOT_CONNECTED = "not connected on the board"
# The fields of a symbol that the netlist gives as `ref`, `value`, `footprint` and `datasheet`.
_KICAD_OWN_FIELDS = ("Reference", "Value", "Footprint", "Datasheet")
# The pin types of KiCad 6 to 9; KiCad 5 writes `BiDi` for a bidirectional pin.
_KICAD_DIRECTIONS = {"input": "in", "output": "out", "bidirectional": "bidir", "BiDi": "bidir"}
_AUTO_NET = re.compile(r"(?:^|/)(?:Net-\(|unconnected-)")
_NETNAME_ESCAPES = {"{slash}": "/", "{backslash}": "\\"}
_NO = ("", "no", "false", "0")
_DEFAULT_KICAD = KicadSettings()


class KicadError(LibraryError):
    """A KiCad netlist cannot be read or used. The message names the file and, where it is known,
    the line."""


@dataclass(frozen=True)
class KicadPin:
    """One pin of a connector part of a netlist."""

    num: str  # the pin number of the symbol ("1", "A3", "SH")
    name: str | None  # the pin name of the symbol; None for "~" or empty
    net: str | None  # the full net name ("/CAN_H", "/Power/VBAT"); None when not connected
    pintype: str | None  # the KiCad pin type ("passive", "input", ...)


@dataclass(frozen=True)
class KicadConnector:
    """One candidate connector part of a netlist."""

    ref: str  # the reference designator ("J101")
    value: str | None
    footprint: str | None
    fields: Mapping[str, str]  # the symbol fields, without Reference, Value, Footprint, Datasheet
    pins: tuple[KicadPin, ...]  # in pin-number order (natural sort: 1, 2, 10, A1)


@dataclass(frozen=True)
class KicadBoard:
    """The candidate connector parts of one netlist (one board)."""

    title: str | None  # the title of the design (title block), else None
    source: Path  # the netlist file
    connectors: tuple[KicadConnector, ...]  # natural order by ref


def _atoms(node: SList) -> list[str]:
    return [x for x in node[1:] if isinstance(x, str)]


def _kicad_text(node: SList, name: str) -> str | None:
    """The text of `(name "text")` in `node`, None when it is missing or empty."""
    value = node.text(name)
    return value if value else None


def _pin_name(value: str | None) -> str | None:
    return None if value in (None, "", "~") else value


def _pin_type(value: str | None) -> str | None:
    """The KiCad pin type without a mark such as `+no_connect` (KiCad 7 and later)."""
    return value.split("+", 1)[0] or None if value else None


def _kicad_fields(comp: SList) -> dict[str, str]:
    """The symbol fields of a part, `(fields (field (name "X") "text") ...)`, without the fields
    that the netlist gives on its own (`_KICAD_OWN_FIELDS`)."""
    out: dict[str, str] = {}
    for group in comp.lists("fields"):
        for f in group.lists("field"):
            name = f.text("name")
            if not name or name in _KICAD_OWN_FIELDS:
                continue
            out.setdefault(name, " ".join(_atoms(f)))
    return out


def _kicad_title(design: SList | None) -> str | None:
    """The title of the title block of the root sheet (else of the first sheet that has one)."""
    if design is None:
        return None
    sheets = design.lists("sheet")
    sheets.sort(key=lambda sh: sh.text("name") != "/")
    for sh in sheets:
        block = sh.first("title_block")
        title = _kicad_text(block, "title") if block is not None else None
        if title and title.strip():
            return title.strip()
    return None


def _netlist_tree(path: Path) -> SList:
    """The S-expression tree of a KiCad netlist file, checked to be `(export (version D|E) ...)`."""
    name = path.name
    if path.stat().st_size > MAX_NETLIST_BYTES:
        raise KicadError(f"{name}: the file is larger than 50 MB.")
    try:
        text = path.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError:
        raise KicadError(f"{name}: the file is not UTF-8 text: not a KiCad netlist.") from None
    start = text.lstrip()[:200]
    if start.startswith("<"):
        raise KicadError(
            f"{name}: this is an XML netlist; give the KiCad netlist (S-expression). "
            f"{KICAD_EXPORT_HINT}."
        )
    if not start.startswith("("):
        raise KicadError(f"{name}: the file is not a KiCad netlist. {KICAD_EXPORT_HINT}.")
    try:
        tree = read_sexpr(text)
    except SexprError as exc:
        raise KicadError(f"{name}, line {exc.line}: {exc.message}.") from None
    if tree.head == "kicad_sch":
        raise KicadError(f"{name}: this is a KiCad schematic, not a netlist. {KICAD_EXPORT_HINT}.")
    if tree.head != "export":
        raise KicadError(f"{name}: the file is not a KiCad netlist. {KICAD_EXPORT_HINT}.")
    version = tree.text("version")
    if version not in KICAD_VERSIONS:
        raise KicadError(
            f"{name}, line {tree.line}: the netlist version is {version or 'not given'}; this "
            f"tool reads the versions {' and '.join(KICAD_VERSIONS)} (KiCad 5 to 9). "
            f"{KICAD_EXPORT_HINT}."
        )
    return tree


def _libparts(tree: SList) -> dict[tuple[str, str], list[tuple[str, str | None, str | None]]]:
    """(lib, part) -> the pins of the symbol (number, name, type); also for each alias."""
    out: dict[tuple[str, str], list[tuple[str, str | None, str | None]]] = {}
    for group in tree.lists("libparts"):
        for lp in group.lists("libpart"):
            lib, part = lp.text("lib") or "", lp.text("part")
            if part is None:
                continue
            pins: list[tuple[str, str | None, str | None]] = []
            for pg in lp.lists("pins"):
                for pin in pg.lists("pin"):
                    num = pin.text("num")
                    if num:
                        pins.append((num, _pin_name(pin.text("name")), pin.text("type")))
            out.setdefault((lib, part), pins)
            for ag in lp.lists("aliases"):
                for alias in ag.lists("alias"):
                    for a in _atoms(alias):
                        out.setdefault((lib, a), pins)
    return out


def read_kicad_netlist(path: str | Path, settings: KicadSettings = _DEFAULT_KICAD) -> KicadBoard:
    """The candidate connector parts of a KiCad netlist (S-expression, version "E" of KiCad 6 to
    9 or "D" of KiCad 5): each part whose reference designator `settings.references` matches,
    with its symbol fields and its pins. The pins of a part are the pins of its symbol (the
    `libpart` of its `libsource`), with the net, pin name and pin type of the nodes of the nets;
    a node pin that the symbol does not list is added. Other parts (resistors, ICs, ...) are
    not read. Raises `KicadError` with the file and the line: a file that is not a KiCad netlist
    (a schematic, an XML or another netlist) gives the way to export one; a file larger than
    50 MB or nested deeper than 64 is refused. Reads only the local file."""
    path = Path(path)
    name = path.name
    tree = _netlist_tree(path)
    parts: dict[str, SList] = {}
    for group in tree.lists("components"):
        for comp in group.lists("comp"):
            ref = comp.text("ref")
            if not ref or not any(fnmatchcase(ref, p) for p in settings.references):
                continue
            if ref in parts:
                raise KicadError(
                    f"{name}, line {comp.line}: the reference {ref} is there twice (also on line "
                    f"{parts[ref].line}). Annotate the schematic and export the netlist again."
                )
            parts[ref] = comp
    nodes: dict[str, dict[str, tuple[str | None, str | None, str | None]]] = {r: {} for r in parts}
    for group in tree.lists("nets"):
        for net in group.lists("net"):
            net_name = net.text("name") or None
            for node in net.lists("node"):
                ref, pin = node.text("ref"), node.text("pin")
                if ref not in nodes or not pin:
                    continue
                if pin in nodes[ref] and nodes[ref][pin][0] != net_name:
                    raise KicadError(
                        f"{name}, line {node.line}: the pin {ref}.{pin} is in two nets "
                        f"({nodes[ref][pin][0]} and {net_name})."
                    )
                function = _pin_name(node.text("pinfunction"))
                nodes[ref][pin] = (net_name, function, _pin_type(node.text("pintype")))
    libparts = _libparts(tree)
    connectors = []
    for ref, comp in parts.items():
        src = comp.first("libsource")
        key = (src.text("lib") or "", src.text("part") or "") if src is not None else ("", "")
        pins: dict[str, KicadPin] = {}
        for num, pin_name, pintype in libparts.get(key, []):
            if num not in pins:
                pins[num] = KicadPin(num, pin_name, None, _pin_type(pintype))
        for num, (net_name, function, pintype) in nodes[ref].items():
            base = pins.get(num, KicadPin(num, None, None, None))
            pins[num] = KicadPin(
                num,
                function or base.name,
                net_name,
                pintype or base.pintype,
            )
        connectors.append(
            KicadConnector(
                ref,
                _kicad_text(comp, "value"),
                _kicad_text(comp, "footprint"),
                _kicad_fields(comp),
                tuple(sorted(pins.values(), key=lambda p: natural_key(p.num))),
            )
        )
    connectors.sort(key=lambda c: natural_key(c.ref))
    return KicadBoard(_kicad_title(tree.first("design")), path, tuple(connectors))


def _field_set(value: str | None) -> bool:
    return value is not None and value.strip().casefold() not in _NO


def kicad_unticked_reason(
    connector: KicadConnector, settings: KicadSettings, exclude: Sequence[str] = ()
) -> str | None:
    """Why `kicad_default_selection` leaves the part unticked, in words, or None when it starts
    ticked: the `exclude` list of `library.json` names it, `exclude_footprints` matches its
    footprint, it has no `select_field`, or it has no pin (a mounting hole: a device connector
    needs a pin, so the default import would stop on it, VAL2-10)."""
    if not connector.pins:
        return "no pin"
    if is_excluded(connector.ref, exclude):
        return "exclude of library.json"
    fp = connector.footprint or ""
    if any(fnmatchcase(fp, p) for p in settings.exclude_footprints):
        return "exclude_footprints of library.json"
    if settings.select_field and not _field_set(connector.fields.get(settings.select_field)):
        return f"the field {settings.select_field} is not set"
    return None


def kicad_default_selection(
    board: KicadBoard, settings: KicadSettings, exclude: Sequence[str] = ()
) -> list[str]:
    """The reference designators of the parts that start ticked, in the order of the board: not
    matched by `exclude` (the `exclude` patterns of `library.json`, matched on the reference),
    not matched by `settings.exclude_footprints`, with a pin, and, when `settings.select_field`
    is set, with that field set (not empty, not no, false or 0; case is ignored). A pre-set only: a person
    decides which connectors go off the board."""
    return [c.ref for c in board.connectors if kicad_unticked_reason(c, settings, exclude) is None]


def net_function(net: str | None) -> str | None:
    """The pin function of a net name: the name without its sheet path (`/Power/VBAT` -> `VBAT`).
    None for no net and for a name that KiCad made (`Net-(...)`, `unconnected-(...)`)."""
    if not net or _AUTO_NET.search(net):
        return None
    return _unescape(net.rsplit("/", 1)[-1]) or None


def _unescape(text: str) -> str:
    for code, char in _NETNAME_ESCAPES.items():
        text = text.replace(code, char)
    return text


def net_functions(board: KicadBoard) -> dict[str, str | None]:
    """The pin function of each net of the connector parts of `board`: the net name without its
    sheet path (`net_function`), but with the path (without the first `/`: `Power/VBAT`) when
    two different nets of the board give the same name (`/Power/VBAT` and `/Payload/VBAT`), so
    that two nets never look like one (AUD-50)."""
    nets = {p.net for c in board.connectors for p in c.pins if p.net}
    short = {net: net_function(net) for net in nets}
    count: dict[str, int] = {}
    for name in short.values():
        if name is not None:
            count[name] = count.get(name, 0) + 1
    return {
        net: (_unescape(net.lstrip("/")) or name) if name and count[name] > 1 else name
        for net, name in short.items()
    }


def _kicad_pin(pin: KicadPin, functions: Mapping[str, str | None]) -> DevicePin:
    notes = []
    if pin.name and pin.name != pin.num:
        notes.append(pin.name)
    if not pin.net or pin.net.rsplit("/", 1)[-1].startswith("unconnected-"):
        notes.append(NOT_CONNECTED)
    return DevicePin(
        pin.num,
        function=functions.get(pin.net) if pin.net else None,
        direction=_KICAD_DIRECTIONS.get(pin.pintype or ""),
        level=None,  # not in a netlist: to fill in
        description="; ".join(notes) or None,
    )


def _kicad_type(connector: KicadConnector, settings: KicadSettings) -> str | None:
    if settings.type_field == "Value":
        return connector.value
    if settings.type_field == "Footprint":
        return connector.footprint
    return connector.fields.get(settings.type_field) or None


def kicad_device_connectors(
    board: KicadBoard, refs: Sequence[str], settings: KicadSettings
) -> list[DeviceConnector]:
    """The chosen parts `refs` of `board` as device connectors, in the order of the board. Pin:
    `function` is the net name without its sheet path, or with it when two nets of the board
    would give the same name (`net_functions`; none for a net that KiCad named),
    `direction` comes from the pin type (input, output, bidirectional; other types give none),
    `level` stays empty, `description` is the pin name when it is not the pin number, and notes
    a pin that is not connected on the board. Connector: `interface` and `pn` from the fields
    `settings.interface_field` and `settings.pn_field`, `type` by `settings.type_field`. Raises
    `KicadError` for no reference or an unknown one."""
    name = board.source.name
    wanted = list(dict.fromkeys(refs))
    if not wanted:
        raise KicadError(f"{name}: choose at least one connector.")
    by_ref = {c.ref: c for c in board.connectors}
    unknown = [r for r in wanted if r not in by_ref]
    if unknown:
        known = ", ".join(by_ref) or "none"
        raise KicadError(
            f"{name}: there is no connector part {unknown[0]}; the connector parts are {known}."
        )
    functions = net_functions(board)
    out = []
    for c in board.connectors:
        if c.ref not in wanted:
            continue
        interface = c.fields.get(settings.interface_field) if settings.interface_field else None
        pn = c.fields.get(settings.pn_field) if settings.pn_field else None
        out.append(
            DeviceConnector(
                c.ref,
                interface=interface or None,
                type=_kicad_type(c, settings),
                pins=tuple(_kicad_pin(p, functions) for p in c.pins),
                pn=pn or None,
            )
        )
    return out


def import_kicad(
    netlist: str | Path,
    library_dir: str | Path,
    name: str,
    *,
    refs: Sequence[str] | None = None,
    settings: KicadSettings = _DEFAULT_KICAD,
    exclude: Sequence[str] = (),
    replace_device: bool = False,
) -> tuple[Path, Path | None]:
    """Read the KiCad netlist `netlist` (`read_kicad_netlist`) and write the connector parts
    `refs` (default: `kicad_default_selection`) as the device `name` into the library folder
    (`save_device`). Nothing is written on an error."""
    board = read_kicad_netlist(netlist, settings)
    chosen = kicad_default_selection(board, settings, exclude) if refs is None else refs
    if refs is None and not chosen:
        raise KicadError(
            f"{board.source.name}: no connector part starts ticked; name the connectors to import."
        )
    connectors = kicad_device_connectors(board, chosen, settings)
    return save_device(library_dir, name, connectors, replace_device=replace_device)
