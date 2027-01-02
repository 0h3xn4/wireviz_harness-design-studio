# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Every pin of a device and where it goes through the harnesses of a folder (roadmap R155).

At the bench AIT measures a pin of a unit and must know where it goes: which harness, which wire,
and which pin of which other unit at the far end, through inline connectors. The sheet *Devices*
of the project `.ods` has the far ends, but only in a spreadsheet. This module gives the same
answer per device, for the window **Pins of OBC…** of the System tab and the rows of
**Edit > Go to…**:

- one row per pin of each box connector of the device, in the order of its library pin list
  (`hds.free_pins`, R154), and one row more for each further harness connector on the same pin
  (an FM and a Flatsat harness on one unit pin are two rows);
- a wired pin names its harness (the file name), the harness connector, the wires and the far
  ends of the connection list (`hds.connection_list`): the far end pins of its net, with the device
  and connector they mate, the splices and joints passed and the harnesses passed through matched
  inline pairs (`J1:3 (Payload J1) via W011.yml`), so that every harness on the way is named;
- a pin that no wire reaches reads `free`, or `spare` (its library role), with the library signal
  name when the library gives one and the note `not connected on the board` where the library
  says so; a pin that every harness on it wires as a spare reads `spare wire` with its harness,
  wire and far end, and is not free (CHK-03);
- a pin that a harness connector wires under a name that differs from the device or connector
  only in case (`obc` for `OBC`) reads `not counted`, with that name (CHK-04);
- a box connector whose pins are not known reads `pins not known` and why (rule 5): its wired pins
  are still listed, and nothing is guessed;
- a harness connector that names the device (`mates_device`) but not its connector
  (`mates_connector`) is listed apart, `not counted`: its box connector cannot be told.

It is a read-only view: no harness file or sidecar is written and nothing is stored; the block
diagram never writes pins (rule 1)."""

from __future__ import annotations

import csv
import io
import re
import threading
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from hds.adapter import HarnessView
from hds.connection_list import (
    BoxPinRow,
    ConnectionList,
    ProjectError,
    ProjectNets,
    connection_list,
)
from hds.files import atomic_write, atomic_write_bytes
from hds.free_pins import (
    NOT_COUNTED,
    SPARE,
    FreePins,
    block_names,
    blocks_stamp,
    free_pins,
    free_pins_of,
    library_stamp,
)
from hds.library import NOT_CONNECTED
from hds.mate_sheet import PINS_NOT_KNOWN, BoxPins
from hds.part_uses import PartUse, part_uses
from hds.pin_rows import natural_key
from hds.signal_rows import SignalRow, signal_rows

FREE = "free"  # the state of a pin that no wire of any harness reaches
WIRED = ""  # the state of a pin that a wire reaches for a signal
SPARE_WIRE = "spare wire"  # the state of a pin that every harness on it wires as a spare
COLUMNS = ("Connector", "Pin", "Signal", "Harness", "Wire", "Far end", "Notes")
#: the columns of the file that Export… and `wires --project DIR --device OBC` write (R171)
EXPORT_COLUMNS = (
    "Connector",
    "Pin",
    "Signal",
    "Harness",
    "Harness connector",
    "Wire",
    "Far end",
    "State",
    "Notes",
)
EXPORT_WIDTHS = (20.0, 10.0, 30.0, 26.0, 26.0, 18.0, 56.0, 20.0, 40.0)  # mm, A4 landscape
EXPORT_SUFFIXES = (".ods", ".csv", ".tsv")
WIRED_WORD = "wired"  # the State cell of a wired pin in the file (the window shows none)


# slots: a project of 400 harnesses has tens of thousands of these, kept while it is open
# (V645-S-03)
@dataclass(frozen=True, slots=True)
class DevicePin:
    """One row of the pins of a device: a pin of a box connector and one harness connector on
    it, or the pin alone when no wire reaches it. `state`: `WIRED` (""), `FREE`, `SPARE`,
    `SPARE_WIRE`, `PINS_NOT_KNOWN` (a row that says why, `pin` empty, or a wired pin of such a
    connector) or `NOT_COUNTED` (a harness connector without `mates_connector`, or with a name
    that differs only in case)."""

    device: str
    box_connector: str  # "" for a row `not counted`
    pin: str  # "" for the row that says why the pins of a connector are not known
    state: str = WIRED
    signal: str = ""
    harness: str = ""  # the file name of the harness, "" when no wire reaches the pin
    connector: str = ""  # the connector of the harness (normal name)
    wires: tuple[str, ...] = ()  # "W1:2"
    far_ends: tuple[str, ...] = ()  # as the connection list gives them
    kind: str | None = None  # the harness kind
    notes: tuple[str, ...] = ()

    @property
    def wired(self) -> bool:
        return bool(self.harness)

    @property
    def place(self) -> str:
        """`J4 3`, `J4`, or the device for a row without a connector."""
        return " ".join(x for x in (self.box_connector, self.pin) if x) or self.device

    def harness_text(self) -> str:
        """`W101.yml P1 (FM)`, or ""."""
        if not self.harness:
            return ""
        kind = f" ({self.kind})" if self.kind else ""
        return f"{self.harness} {self.connector}{kind}"

    def notes_text(self) -> str:
        words = [self.state] if self.state and self.state != WIRED else []
        return "; ".join([*words, *self.notes])

    def cells(self) -> tuple[str, ...]:
        """The cells of the row (`COLUMNS`)."""
        return (
            self.box_connector,
            self.pin,
            self.signal,
            self.harness_text(),
            ", ".join(self.wires),
            ", ".join(self.far_ends),
            self.notes_text(),
        )

    def sentence(self) -> str:
        """The row as one sentence, for a screen reader: `J4 pin 3, CAN_H: W101.yml P1
        (Flatsat), wire W1:2, far end PCDU_J3:1 (PCDU J3).` or `J4 pin 5: free.`"""
        where = (
            f"{self.box_connector} pin {self.pin}"
            if self.box_connector and self.pin
            else self.box_connector or f"{self.device}, connector not known"
        )
        if self.signal:
            where += f", {self.signal}"
        parts: list[str] = []
        if self.wired:
            parts.append(self.harness_text())
            if self.wires:
                parts.append(f"wire{'s' if len(self.wires) > 1 else ''} {', '.join(self.wires)}")
            if self.far_ends:
                many = "s" if len(self.far_ends) > 1 else ""
                parts.append(f"far end{many} {', '.join(self.far_ends)}")
            else:
                parts.append("no far end")
        if (notes := self.notes_text()) != "":
            parts.append(notes)
        return f"{where}: {', '.join(parts)}."

    def export_cells(self) -> tuple[str, ...]:
        """The cells of the row in the file (`EXPORT_COLUMNS`): the harness and its connector
        apart, the state in a column of its own (`wired`, `free`, `spare`, `spare wire`, `pins
        not known`, `not counted`)."""
        harness = ""
        if self.harness:
            harness = f"{self.harness} ({self.kind})" if self.kind else self.harness
        return (
            self.box_connector,
            self.pin,
            self.signal,
            harness,
            self.connector,
            ", ".join(self.wires),
            ", ".join(self.far_ends),
            self.state or WIRED_WORD,
            "; ".join(self.notes),
        )

    def words(self) -> str:
        """What a filter looks in (case folded)."""
        return " ".join((self.device, *self.cells())).casefold()

    def items(self) -> tuple[str, ...]:
        """The items to select in the harness when the row is opened: its wires, else its
        connector (`hds.gui.commands` ids); () without a harness."""
        if not self.harness:
            return ()
        wires = tuple(f"wire:{w}" for w in self.wires if ":" in w)
        return wires or (f"conn:{self.connector}",)


def _wired(r: BoxPinRow, state: str, notes: tuple[str, ...] = ()) -> DevicePin:
    claimed = (f"also on {', '.join(r.claimed_by)}",) if r.claimed_by else ()
    return DevicePin(
        r.device,
        r.box_connector,
        r.pin,
        state,
        r.signal,
        r.harness,
        r.connector,
        r.wires,
        r.far_ends,
        r.kind,
        (*notes, *claimed),
    )


def _connector_rows(
    f: FreePins, rows: Sequence[BoxPinRow], box: BoxPins | None, near: Sequence[BoxPinRow] = ()
) -> list[DevicePin]:
    by_pin: dict[str, list[BoxPinRow]] = {}
    for r in rows:
        by_pin.setdefault(r.pin, []).append(r)
    near_by_pin: dict[str, list[BoxPinRow]] = {}
    for r in near:
        near_by_pin.setdefault(r.pin, []).append(r)
    if not f.known:
        why = DevicePin(f.device, f.box_connector, "", PINS_NOT_KNOWN, notes=(f.not_known,))
        wired = sorted(by_pin, key=natural_key)
        return [why, *(_wired(r, PINS_NOT_KNOWN) for p in wired for r in by_pin[p])]
    spare, off, spare_wired = set(f.spare), set(f.not_connected), set(f.spare_wired)
    out: list[DevicePin] = []
    for pin in f.pins:
        note = (NOT_CONNECTED,) if pin in off else ()
        if pin in by_pin:
            state = SPARE_WIRE if pin in spare_wired else WIRED
            out += [_wired(r, state, note) for r in by_pin[pin]]
            continue
        if pin in near_by_pin and pin in f.near_pins:
            out += [_wired(r, NOT_COUNTED, (*note, *f.near)) for r in near_by_pin[pin]]
            continue
        signal = box.signals.get(pin, "") if box is not None else ""
        state = SPARE if pin in spare else FREE
        out.append(DevicePin(f.device, f.box_connector, pin, state, signal, notes=note))
    return out


def device_pins(
    connections: ConnectionList,
    free: Sequence[FreePins],
    pins: Mapping[tuple[str, str], BoxPins],
    device: str,
) -> list[DevicePin]:
    """Every pin of `device` and where it goes (see the module), by box connector (as `free`
    sorts them), each in the order of its pin list. `connections`: the connection list of the
    folder; `free`: its free pins (`hds.free_pins.free_pins`); `pins`: its pin lists
    (`hds.mate_sheet.box_pin_lists`), for the library signal names of the free pins."""
    rows = [r for r in connections.rows if r.device == device]
    # the harness connectors that name the device or one of its connectors only by case (CHK-04)
    alike = [
        r for r in connections.rows if r.device.casefold() == device.casefold() and r.box_connector
    ]
    return _device_pins(rows, alike, free_pins_of(free, device), pins, device)


def _device_pins(
    rows: Sequence[BoxPinRow],
    alike: Sequence[BoxPinRow],
    connectors: Sequence[FreePins],
    pins: Mapping[tuple[str, str], BoxPins],
    device: str,
) -> list[DevicePin]:
    """`device_pins` of the rows of the connection list that name `device` (`rows`) and that
    name it or one of its connectors only by case (`alike`, with a box connector), and of its
    box connectors (`connectors`), each in the order of the connection list and of `free`."""
    out: list[DevicePin] = []
    for f in connectors:
        here = [r for r in rows if r.box_connector == f.box_connector and r.box_connector]
        near = [
            r
            for r in alike
            if r.box_connector.casefold() == f.box_connector.casefold()
            and (r.device, r.box_connector) != (device, f.box_connector)
        ]
        out += _connector_rows(f, here, pins.get((f.device, f.box_connector)), near)
    blind = (f"{NOT_COUNTED}: the sidecar names {device} but no mates_connector",)
    out += [_wired(r, NOT_COUNTED, blind) for r in rows if not r.box_connector]
    if any(f.known for f in connectors):  # a near name of the device, of none of its connectors
        names = {f.box_connector.casefold() for f in connectors}
        stray = [r for r in alike if r.device != device and r.box_connector.casefold() not in names]
        texts = tuple(dict.fromkeys(t for f in connectors for t in f.near))
        out += [_wired(r, NOT_COUNTED, texts) for r in stray]
    return out


@dataclass(frozen=True)
class _DeviceIndex:
    """The rows of a connection list and the box connectors of its free pins by device, each
    in its order (`ProjectPins.of` of every device of a project of 200 devices went through
    the whole connection list for each one: Go to… held the window for seconds, SPD-01)."""

    rows: dict[str, list[BoxPinRow]]
    alike: dict[str, list[BoxPinRow]]  # by the casefold of the device, with a box connector
    free: dict[str, list[FreePins]]

    @classmethod
    def of(cls, connections: ConnectionList, free: Sequence[FreePins]) -> _DeviceIndex:
        rows: dict[str, list[BoxPinRow]] = {}
        alike: dict[str, list[BoxPinRow]] = {}
        for r in connections.rows:
            rows.setdefault(r.device, []).append(r)
            if r.box_connector:
                alike.setdefault(r.device.casefold(), []).append(r)
        by_device: dict[str, list[FreePins]] = {}
        for f in free:
            by_device.setdefault(f.device, []).append(f)
        return cls(rows, alike, by_device)


def device_pins_summary(device: str, rows: Sequence[DevicePin]) -> str:
    """`OBC: 3 connectors, 27 pins: 9 wired, 18 free (2 spare).`, with the connectors whose pins
    are not known and the harness connectors not counted; that the device has no known
    connector when `rows` is empty."""
    if not rows:
        return (
            f"{device}: no connector known. Give the block a library device with its connectors "
            "(Diagram > Port > Add port…), or name it as mates_device in a harness sidecar."
        )
    connectors = list(dict.fromkeys(r.box_connector for r in rows if r.box_connector))
    pins = {(r.box_connector, r.pin) for r in rows if r.pin and r.state != PINS_NOT_KNOWN}
    pins.difference_update({("", r.pin) for r in rows if not r.box_connector})
    wired = {(r.box_connector, r.pin) for r in rows if r.state == WIRED}
    free = {(r.box_connector, r.pin) for r in rows if r.state in (FREE, SPARE)}
    spare = {(r.box_connector, r.pin) for r in rows if r.state == SPARE}
    spare_wires = {(r.box_connector, r.pin) for r in rows if r.state == SPARE_WIRE}
    k, n = len(connectors), len(pins)
    text = (
        f"{device}: {k} connector{'' if k == 1 else 's'}, {n} pin{'' if n == 1 else 's'}: "
        f"{len(wired)} wired, {len(free)} free"
    )
    text += f" ({len(spare)} {SPARE})" if spare else ""
    if w := len(spare_wires):
        text += f", {w} {SPARE_WIRE}{'' if w == 1 else 's'}"
    return text + "." + _summary_notes(rows)


def _summary_notes(rows: Sequence[DevicePin]) -> str:
    """What the summary of a device adds after its count: the connectors whose pins are not
    known, the harness connectors without a mates_connector and the names that differ only in
    case (CHK-04)."""
    text = ""
    unknown = [r.box_connector for r in rows if r.state == PINS_NOT_KNOWN and not r.pin]
    if unknown:
        text += f" {', '.join(unknown)}: {PINS_NOT_KNOWN}."
    blind = [r for r in rows if r.state == NOT_COUNTED and not r.box_connector]
    if blind:
        names = list(dict.fromkeys(r.harness_text() for r in blind))
        text += f" {NOT_COUNTED}: {', '.join(names)} (no mates_connector)."
    near = [n for n in dict.fromkeys(n for r in rows for n in r.notes) if "(did you mean " in n]
    if near:
        text += f" {NOT_COUNTED}: {'; '.join(near)}."
    return text


def device_pins_file_name(device: str, text: str = "", suffix: str = ".ods") -> str:
    """The file name that Export… suggests: `OBC-pins.ods`, or with the filter of the window
    `OBC-J4-pins.ods`, so that a filtered list is not taken for the whole pin-out (CHKF-10)."""
    part = re.sub(r"[^\w.+-]+", "_", text.strip()).strip("_.")
    return f"{device}-{part}-pins{suffix}" if part else f"{device}-pins{suffix}"


def device_pins_title(
    device: str, folder: str, shown: int, total: int, text: str = "", connector: str = ""
) -> str:
    """The title line of the file of the pins of a device (R171): `Pins of OBC (flatsat): all
    66 rows`, or with the filter of the window `Pins of OBC (flatsat): 12 of 66 rows, only those
    with "J4" (the filter of the window)`, so that a filtered list is never taken for the whole
    pin-out. With `connector` (a filter that names one connector of the device, R175 CHKF-14):
    `Pins of OBC (flatsat): 9 of 66 rows, only the connector J1`."""
    head = f"Pins of {device} ({folder}): "
    if connector:
        return head + f"{shown} of {total} rows, only the connector {connector}"
    if not text.strip():
        return head + f"all {total} row{'' if total == 1 else 's'}"
    return head + (
        f'{shown} of {total} rows, only those with "{text.strip()}" (the filter of the window)'
    )


def device_pins_text(rows: Sequence[DevicePin], delimiter: str = "\t") -> str:
    """The rows as TSV (or CSV with `delimiter=","`): the heading row, then one line per row
    (`EXPORT_COLUMNS`). No title line: a tool that reads the first row as the headings gets
    them (CHKF-10); the file name and the outcome line name the filter."""
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=delimiter, lineterminator="\n")
    w.writerow(EXPORT_COLUMNS)
    for r in rows:
        w.writerow(r.export_cells())
    return buf.getvalue()


def device_pins_ods(rows: Sequence[DevicePin], title: str, device: str) -> bytes:
    """The `.ods` bytes: one sheet *Pins of OBC*, the title line above its heading row. The
    same rows always give the same bytes."""
    from hds.ods import table_sheet, tables_ods, titled_sheet

    cells = [r.export_cells() for r in rows]
    sheet = table_sheet(title, f"Pins of {device}"[:31], EXPORT_COLUMNS, cells, EXPORT_WIDTHS)
    return tables_ods(title, (titled_sheet(sheet, title),))


def write_device_pins(rows: Sequence[DevicePin], title: str, device: str, path: str | Path) -> Path:
    """Write the rows to `path` (`.ods`, `.csv` or `.tsv`; `title` goes above the heading row
    of the `.ods` only). Returns the path."""
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix not in EXPORT_SUFFIXES:
        raise ProjectError(f"{p.name}: the pins of a device are written to .ods, .csv or .tsv.")
    p.parent.mkdir(parents=True, exist_ok=True)
    if suffix == ".ods":
        atomic_write_bytes(p, device_pins_ods(rows, title, device), backup=False)
    else:
        text = device_pins_text(rows, "\t" if suffix == ".tsv" else ",")
        atomic_write(p, text, backup=False)
    return p


def pin_rows_of(rows: Sequence[DevicePin], box_connector: str, pin: str) -> list[DevicePin]:
    """The rows of one pin of a box connector (one per harness connector on it)."""
    return [r for r in rows if (r.box_connector, r.pin) == (box_connector, pin)]


@dataclass(frozen=True)
class ProjectPins:
    """What the pins of every device of a folder are read from: its connection list, its free
    pins and its pin lists; with the wires of its harnesses and their signals (`hds.signal_rows`,
    R169), read from the same nets, and the items that hold a part (`hds.part_uses`, R182) for
    Edit > Go to…."""

    connections: ConnectionList
    free: tuple[FreePins, ...]
    pins: Mapping[tuple[str, str], BoxPins]
    signals: tuple[SignalRow, ...] = ()
    parts: tuple[PartUse, ...] = ()  # every item that holds a part (`hds.part_uses`, R182)
    # what `of` worked out (the pins never change while this object lives, SPD-01)
    _of: dict[str, list[DevicePin]] = field(
        default_factory=dict, init=False, repr=False, compare=False
    )
    _index: list[_DeviceIndex] = field(default_factory=list, init=False, repr=False, compare=False)

    def devices(self) -> list[str]:
        """The devices with a known connector or a harness connector on them, in natural
        order."""
        names = {f.device for f in self.free} | {r.device for r in self.connections.rows}
        return sorted(names, key=natural_key)

    def of(self, device: str) -> list[DevicePin]:
        """Every pin of `device` (`device_pins`), worked out once per device: Go to… and the
        Pins window ask again while the same pins live (SPD-01)."""
        done = self._of.get(device)
        if done is None:
            index = self._index
            if not index:
                index.append(_DeviceIndex.of(self.connections, self.free))
            at = index[0]
            alike = at.alike.get(device.casefold(), [])
            done = _device_pins(
                at.rows.get(device, []), alike, at.free.get(device, []), self.pins, device
            )
            self._of[device] = done
        return list(done)


def project_pins(
    folder: str | Path,
    views: Sequence[tuple[str, HarnessView]],
    blocks: Sequence[str] | None,
    libraries: Sequence[tuple[str, str]] | None = None,
) -> ProjectPins:
    """The pins of the harnesses `views` (file name, view) of `folder`; `blocks`: the block names
    of its diagram (None: none); `libraries`: the (name, Library device) of each block of the
    diagram in the window (None: read from the file; CHKI-05)."""
    from hds.mate_sheet import box_pin_lists

    project = ProjectNets(views)
    connections = connection_list(folder, views, project)
    pins = box_pin_lists(folder, libraries)
    free = tuple(free_pins(connections, pins, blocks, project))
    signals = tuple(signal_rows(views, project))
    return ProjectPins(connections, free, pins, signals, tuple(part_uses(views)))


def read_project_pins(folder: str | Path) -> ProjectPins:
    """The pins of the harnesses of `folder` (reads only; raises `ProjectError` as
    `hds.connection_list.load_views`)."""
    from hds.connection_list import load_views

    return project_pins(folder, load_views(folder), block_names(folder))


class ProjectPinsCache:
    """The pins of a project folder, made again only when the harnesses (`views_key`: what the
    caller read them from), the block diagram file or the files of the library changed: the
    window of the System tab and Go to… ask each time they show."""

    def __init__(self) -> None:
        self._last: tuple[object, ProjectPins] | None = None
        # a worker may make them before Go to… asks (`hds.gui.go_to_warm`, SPD-01): the one
        # that comes second waits and takes them
        self._lock = threading.Lock()

    def of(
        self,
        folder: Path,
        views: Sequence[tuple[str, HarnessView]],
        blocks: Sequence[str] | None,
        views_key: object,
        libraries: Sequence[tuple[str, str]] | None = None,
    ) -> ProjectPins:
        """As `project_pins`; made again when its inputs changed, the Library device of each
        block too (`libraries`, else the digest of the diagram file; CHKI-05)."""
        given = None if libraries is None else tuple(libraries)
        stamp = blocks_stamp(folder) if given is None else given
        key = (views_key, tuple(blocks or ()), library_stamp(folder), stamp, Path(folder))
        with self._lock:
            if self._last is None or self._last[0] != key:
                self._last = (key, project_pins(folder, views, blocks, given))
            return self._last[1]


__all__ = [
    "COLUMNS",
    "EXPORT_COLUMNS",
    "EXPORT_SUFFIXES",
    "FREE",
    "SPARE_WIRE",
    "WIRED",
    "DevicePin",
    "ProjectPins",
    "ProjectPinsCache",
    "device_pins",
    "device_pins_ods",
    "device_pins_summary",
    "device_pins_file_name",
    "device_pins_text",
    "device_pins_title",
    "pin_rows_of",
    "project_pins",
    "read_project_pins",
    "write_device_pins",
]
