# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The free pins of each box connector of a folder of harnesses (roadmap R154).

Late in a project a systems engineer must know whether a unit connector has room for one more
signal pair, and AIT which pins stay unused. For each box connector whose pin list is known (the
library device of the block, `hds.mate_sheet.box_pin_lists`, as the *Mate* sheet reads it), a pin
is **free** when no wire of any harness of the folder reaches it (the rows of the connection list,
`hds.connection_list`), of any harness kind: `OBC J4: 9 of 37 pins free`.

- A pin that no wire reaches and whose library pin data gives the role `spare` counts as free
  and is named so (`spare: 12, 13`). A pin that a harness wires with the sidecar pin role
  `spare` in every harness connector that reaches it is **not free**: it carries a contact and a
  wire to another unit. It is counted apart as a spare wire, with its far end (`1 spare wire
  (9 → CAMERA_J2:1 (CAMERA J2))`, CHK-03): room for a late signal only by re-using that wire. A
  pin that one harness uses for a signal is taken, whatever the library says.
- A free pin whose library pin data says `not connected on the board` (the KiCad import,
  `hds.library.NOT_CONNECTED`) keeps that note.
- A box connector whose pins are not known says `pins not known` and why
  (`hds.mate_sheet.pins_not_known`): no library, no such device or connector, a device file that
  cannot be read, only the placeholder pin of a port made on a block, or a pin wired that the
  list does not have. The tool never guesses the pins (rule 5).
- A harness connector that names the device (`mates_device`) but not its connector
  (`mates_connector`) wires pins of a box connector that cannot be told: each box connector of
  that device names it as `not counted`, so a pin is not taken as free on trust.
- A harness connector whose `mates_device` (or `mates_connector`) differs from a block or a
  connector of its library device only in case (`obc` for `OBC`) is `not counted` on that box
  connector, with the name it gives (`W107.yml OBC_J4 names obc (did you mean OBC?)`), and its
  pins are not free (CHK-04), as the rule `box-connector-unknown` names such near matches. The row
  of the name as written says the same.

The box connectors listed are those of each block of `system.blocks.yaml` whose library device is
known (also those no harness reaches yet: all their pins are free), and each box connector a
harness names. Each names the harness connectors that reach it, with their kind
(`W101.yml P1 (FM)`), so that two harnesses that claim one pin are seen.

The core (`free_pins`, `FreePins`) is a read-only view for the sheet *Free pins* of the project
`.ods` and the project report, the key `free_pins` of the `hds-interfaces` JSON and the side panel
of a block on the System tab. Nothing is stored and no harness file or sidecar is written; the
block diagram never writes pins (rule 1)."""

from __future__ import annotations

import hashlib
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from hds.adapter import HarnessView
from hds.connection_list import (
    BoxPinRow,
    ChainCache,
    ConnectionList,
    NetsCache,
    ProjectNets,
    box_rows,
)
from hds.give_way import give_way
from hds.library import NOT_CONNECTED
from hds.mate_sheet import PINS_NOT_KNOWN, BoxPins, pins_not_known
from hds.ods import Sheet, table_sheet
from hds.pin_rows import natural_key

FREE_PINS = "Free pins"  # the name of the sheet
FREE_COLUMNS = (
    "Device",
    "Box connector",
    "Pins",
    "Wired",
    "Free",
    "Free pins",
    "Spare wires",
    "Harnesses",
    "Notes",
)
FREE_WIDTHS = (35.0, 24.0, 14.0, 14.0, 22.0, 50.0, 50.0, 60.0, 90.0)  # mm, in the .ods
SPARE = "spare"  # the sidecar pin role of a pin kept free on purpose
NOT_COUNTED = "not counted"


@dataclass(frozen=True)
class FreePins:
    """One box connector: its pins (library order), those a wire reaches and those that are free.
    `not_known`: why its pins are not known ("" when they are; `pins` is then empty)."""

    device: str
    box_connector: str  # "" only for a device file that cannot be read and that no harness names
    pins: tuple[str, ...] = ()
    wired: tuple[str, ...] = ()  # the pins a wire reaches for a signal (not as a spare)
    spare: tuple[str, ...] = ()  # free pins whose library role is spare (no wire on them)
    not_connected: tuple[str, ...] = ()  # free pins that the board does not connect
    harnesses: tuple[str, ...] = ()  # the harness connectors that reach it: "W101.yml P1 (FM)"
    not_known: str = ""
    not_counted: tuple[str, ...] = ()  # "W102.yml P2": on the device, without mates_connector
    spare_wired: tuple[str, ...] = ()  # pins every harness on them wires as a spare (CHK-03)
    spare_far: tuple[str, ...] = ()  # "9 → CAMERA_J2:1 (CAMERA J2)", one per spare wired pin
    near: tuple[str, ...] = ()  # "W107.yml OBC_J4 names obc (did you mean OBC?)" (CHK-04)
    near_pins: tuple[str, ...] = ()  # the pins those harness connectors wire: not counted

    @property
    def known(self) -> bool:
        return not self.not_known

    @property
    def free(self) -> tuple[str, ...]:
        """The free pins, in the order of the pin list: no wire of any harness on them (pins of
        the library role spare too, a spare wire or a pin not counted not)."""
        taken = {*self.wired, *self.spare_wired, *self.near_pins}
        return tuple(p for p in self.pins if p not in taken)

    @property
    def name(self) -> str:
        """`OBC J4`."""
        return f"{self.device} {self.box_connector}".strip()

    def count_text(self) -> str:
        """`9 of 37 pins free`, `0 of 9 pins free, 1 spare wire`, or `pins not known`."""
        if not self.known:
            return PINS_NOT_KNOWN
        n = len(self.pins)
        text = f"{len(self.free)} of {n} pin{'' if n == 1 else 's'} free"
        if k := len(self.spare_wired):
            text += f", {k} spare wire{'' if k == 1 else 's'}"
        return text

    def runs(self) -> str:
        """The free pins as runs of the pin list: `3 to 9, 14` (`to`, not a dash: a pin name may
        hold one); empty when none is free or the pins are not known."""
        return pin_runs(self.pins, self.free)

    def notes(self) -> list[str]:
        out = []
        if self.spare:
            out.append(f"{SPARE}: {pin_runs(self.pins, self.spare)}")
        if self.not_connected:
            out.append(f"{NOT_CONNECTED}: {pin_runs(self.pins, self.not_connected)}")
        if self.not_known:
            out.append(self.not_known)
        if self.not_counted:
            out.append(
                f"{NOT_COUNTED}: the pins of {', '.join(self.not_counted)}, whose sidecar names "
                f"{self.device} but no mates_connector: a pin taken there may read as free here"
            )
        out += [f"{NOT_COUNTED}: {text}" for text in self.near]
        return out

    def cells(self) -> tuple[str, ...]:
        known = self.known
        return (
            self.device,
            self.box_connector,
            str(len(self.pins)) if known else "",
            str(len(self.wired)) if known else "",
            str(len(self.free)) if known else PINS_NOT_KNOWN,
            self.runs(),
            "; ".join(self.spare_far),
            ", ".join(self.harnesses),
            "; ".join(self.notes()),
        )

    def data(self) -> dict[str, Any]:
        """The entry of `free_pins` in the `hds-interfaces` JSON (`hds.schema`)."""
        known = self.known
        return {
            "device": self.device,
            "box_connector": self.box_connector or None,
            "pins": list(self.pins) if known else None,
            "wired": list(self.wired),
            "free": list(self.free) if known else None,
            "spare": list(self.spare),
            "not_connected": list(self.not_connected),
            "harnesses": list(self.harnesses),
            "not_known": self.not_known or None,
            "not_counted": list(self.not_counted),
            "spare_wired": list(self.spare_wired),
            "case_only": list(self.near),
        }


def pin_runs(pins: Sequence[str], chosen: Collection[str]) -> str:
    """The pins of `chosen` as runs of consecutive pins of the list `pins`: `3 to 9, 14`."""
    want = set(chosen)
    out: list[str] = []
    run: list[str] = []
    for p in (*pins, None):
        if p is not None and p in want:
            run.append(p)
            continue
        if run:
            out.append(run[0] if len(run) == 1 else f"{run[0]} to {run[-1]}")
            run = []
    return ", ".join(out)


def block_names(folder: str | Path) -> tuple[str, ...] | None:
    """The block names of `system.blocks.yaml` of `folder`; None when there is none or it cannot
    be read (then only the box connectors that a harness names are listed)."""
    from hds.blocks import BlocksError, blocks_path, load_blocks

    path = blocks_path(folder)
    if not path.is_file():
        return None
    try:
        return tuple(b.name for b in load_blocks(path).blocks)
    except (BlocksError, OSError):
        return None


@dataclass
class _Box:
    harnesses: dict[str, None]
    roles: dict[str, list[bool]]  # pin -> for each harness connector on it: is it a spare
    far: dict[str, list[str]] = field(default_factory=dict)  # pin -> its far ends
    near: dict[str, None] = field(default_factory=dict)  # case-only names (CHK-04)
    near_pins: dict[str, None] = field(default_factory=dict)


def case_only(name: str, known: Collection[str]) -> str | None:
    """The one name of `known` that `name` matches only by case (`obc` -> `OBC`); None when it
    is one of them as written, matches none or more than one."""
    if name in known:
        return None
    found = [k for k in known if k.casefold() == name.casefold()]
    return found[0] if len(found) == 1 else None


def near_name(
    device: str,
    connector: str,
    devices: Collection[str],
    pins: Mapping[tuple[str, str], BoxPins],
) -> tuple[str, str] | None:
    """The box connector (device, connector) that a sidecar names only by a difference of case,
    of the device or of the connector (connector "" when the device matches but the connector
    does not); None when it names one as written, or none."""
    to = case_only(device, devices)
    dev = to or device
    if dev not in devices:
        return None
    if (dev, connector) in pins:
        return (dev, connector) if to else None
    near = case_only(connector, [c for d, c in pins if d == dev and c]) if connector else None
    return (dev, near) if near else ((dev, "") if to else None)


def _reached(
    connections: ConnectionList,
    project: ProjectNets | None,
    devices: Collection[str],
    pins: Mapping[tuple[str, str], BoxPins],
) -> tuple[dict[tuple[str, str], _Box], dict[str, dict[str, None]], dict[str, dict[str, None]]]:
    """The harness connectors and pins on each box connector, per device the harness
    connectors that give no mates_connector, and per device the case-only names of it whose
    connector is none of its connectors."""
    boxes: dict[tuple[str, str], _Box] = {}
    blind: dict[str, dict[str, None]] = {}
    near_device: dict[str, dict[str, None]] = {}
    for r in connections.rows:
        give_way()  # a worker of the Workbench may let other work go first (V645-S-01)
        near = near_name(r.device, r.box_connector, devices, pins) if r.box_connector else None
        if near is not None:
            given = (r.device, r.box_connector)
            # only the part that differs: `names obc (did you mean OBC?)`
            parts = [i for i in (0, 1) if near[i] and given[i] != near[i]]
            written = " ".join(given[i] for i in parts)
            meant = " ".join(near[i] for i in parts)
            text = f"{r.claimant} names {written} (did you mean {meant}?)"
            here = boxes.setdefault(near, _Box({}, {})) if near[1] else None
            if here is not None:
                here.near[text] = None
                here.near_pins[r.pin] = None
            else:
                near_device.setdefault(near[0], {})[text] = None
            # the row of the name as written says it too
            boxes.setdefault((r.device, r.box_connector), _Box({}, {})).near[text] = None
        if not r.box_connector:
            blind.setdefault(r.device, {})[r.claimant] = None
            continue
        box = boxes.setdefault((r.device, r.box_connector), _Box({}, {}))
        box.harnesses[r.claimant + (f" ({r.kind})" if r.kind else "")] = None
        c = project.connector(r.harness, r.connector) if project is not None else None
        role = c.pin(r.pin).role if c is not None else None
        box.roles.setdefault(r.pin, []).append(role == SPARE)
        box.far.setdefault(r.pin, []).extend(r.far_ends)
    return boxes, blind, near_device


def free_pins(
    connections: ConnectionList,
    pins: Mapping[tuple[str, str], BoxPins],
    blocks: Collection[str] | None = None,
    project: ProjectNets | None = None,
) -> list[FreePins]:
    """The free pins of each box connector (see the module), sorted by device and connector.
    `connections`: the connection list of the folder; `pins`: its pin lists
    (`hds.mate_sheet.box_pin_lists`); `blocks`: the block names of the diagram (None: none);
    `project`: the nets of the folder, for the sidecar pin role (None: no pin counts as a spare
    wire)."""
    named = {d for d, _ in pins} | set(blocks or ())
    boxes, blind, near_device = _reached(connections, project, named, pins)
    devices = {d for d, _ in boxes} | set(blind) | set(near_device)
    for b in blocks or ():
        if any(d == b for d, _ in pins):
            devices.add(b)
    keys = {k for k in boxes} | {(d, c) for d, c in pins if d in devices and c}
    for d, c in pins:  # an unreadable device file that no harness names: one row says so
        if not c and d in devices and not any(k[0] == d for k in keys):
            keys.add((d, ""))
    out = [
        _one(d, c, pins, boxes.get((d, c)), tuple(blind.get(d, ())), tuple(near_device.get(d, ())))
        for d, c in keys
    ]
    out.sort(key=lambda f: (natural_key(f.device), natural_key(f.box_connector)))
    return out


def _one(
    device: str,
    connector: str,
    pins: Mapping[tuple[str, str], BoxPins],
    reached: _Box | None,
    not_counted: tuple[str, ...],
    near_device: tuple[str, ...] = (),
) -> FreePins:
    roles = reached.roles if reached is not None else {}
    harnesses = tuple(reached.harnesses) if reached is not None else ()
    near = (*(reached.near if reached is not None else ()), *near_device)
    near_pins = set(reached.near_pins) if reached is not None else set()
    used = tuple(sorted((p for p, spare in roles.items() if not all(spare)), key=natural_key))
    box = pins.get((device, connector)) if connector else None
    unread = pins.get((device, ""))
    why = pins_not_known(
        connector or "?",  # "" only for an unreadable device file: its problem is the reason
        device,
        box,
        roles,
        bool(pins),
        unread.problem if unread is not None else "",
        "a harness of the folder wires",
    )
    if why or box is None:
        return FreePins(device, connector, (), used, (), (), harnesses, why, not_counted, near=near)
    taken = set(used)
    spare_wired = tuple(p for p in box.pins if p in roles and p not in taken)
    gone = taken | set(spare_wired) | near_pins
    free = [p for p in box.pins if p not in gone]
    spare = tuple(p for p in free if _meta(box, p, "role"))
    off = tuple(p for p in free if NOT_CONNECTED in (_meta(box, p, "description") or ""))
    ordered = tuple(p for p in box.pins if p in taken)
    far = reached.far if reached is not None else {}
    spare_far = tuple(f"{p} → {', '.join(far.get(p, ())) or 'no far end'}" for p in spare_wired)
    return FreePins(
        device,
        connector,
        box.pins,
        ordered,
        spare,
        off,
        harnesses,
        "",
        not_counted,
        spare_wired,
        spare_far,
        near,
        tuple(p for p in box.pins if p in near_pins),
    )


def _meta(box: BoxPins, pin: str, key: str) -> str | None:
    """The library pin data `key` of `pin`; for the role only `spare` (else None)."""
    m = box.pin_meta.get(pin)
    value = getattr(m, key) if m is not None else None
    return value if key != "role" or value == SPARE else None


def free_pins_of(rows: Sequence[FreePins], device: str) -> list[FreePins]:
    """The box connectors of one device (the side panel of its block)."""
    return [f for f in rows if f.device == device]


def read_free_pins(folder: str | Path) -> list[FreePins]:
    """The free pins of the harnesses of `folder` (reads only; raises `ProjectError` as
    `hds.connection_list.load_views`)."""
    from hds.connection_list import connection_list, load_views
    from hds.mate_sheet import box_pin_lists

    views = load_views(folder)
    project = ProjectNets(views)
    connections = connection_list(folder, views, project)
    return free_pins(connections, box_pin_lists(folder), block_names(folder), project)


def library_stamp(folder: str | Path) -> tuple[tuple[str, int, int], ...]:
    """The name, time and size of each file of the connector library of the project folder
    (`config/library.json`): what its pin lists are read from. Empty without a library."""
    from hds.config import ConfigError, library_folder

    config = Path(folder) / "config"
    out: list[tuple[str, int, int]] = []
    try:
        where = library_folder(config) if config.is_dir() else None
        for path in sorted(where.glob("*")) if where is not None and where.is_dir() else ():
            st = path.stat()
            out.append((path.name, st.st_mtime_ns, st.st_size))
    except (ConfigError, OSError):
        return tuple(out)
    return tuple(out)


def blocks_stamp(folder: str | Path) -> bytes:
    """A digest of the block diagram file of the project folder (`system.blocks.yaml`; empty
    without one): the pin lists of the box connectors follow the Library device of each block
    in it (`mate_sheet.box_pin_lists`), so a cache of them is made again when it changed
    (CHKI-05: the free pins kept the old device after the Library device of a block changed)."""
    from hds.blocks import blocks_path

    try:
        return hashlib.blake2b(blocks_path(folder).read_bytes(), digest_size=16).digest()
    except OSError:
        return b""


class FreePinsCache:
    """The free pins of a project folder, made again only when the harnesses (`views_key`: what
    the caller read them from), the block diagram file or the files of the library changed: the
    side panel of the System tab asks at each selected block (R154). Only the device asked for
    is worked out (LAG3-02: after each save the side panel joined the rows of all harnesses, 37 %
    of a save of 400 harnesses), with the same result as `free_pins_of` of all free pins."""

    def __init__(self) -> None:
        # the key, the nets, the rows of each harness, the pin lists and the rows per device
        self._last: tuple[object, _Inputs, dict[str, list[FreePins]]] | None = None
        # the nets and the rows of each harness that did not change are kept (LAG2-02)
        self._nets = NetsCache()
        self._rows: ChainCache[tuple[list[BoxPinRow], list[str]]] = ChainCache(box_rows)

    def of(
        self,
        folder: Path,
        views: Sequence[tuple[str, HarnessView]],
        blocks: Sequence[str],
        views_key: object,
        device: str,
        libraries: Sequence[tuple[str, str]] | None = None,
    ) -> list[FreePins]:
        """The box connectors of `device` (see `free_pins`). `libraries`: the (name, Library
        device) of each block of the diagram in the window (None: read from the file, whose
        digest is then in the key; CHKI-05)."""
        from hds.mate_sheet import box_pin_lists

        given = None if libraries is None else tuple(libraries)
        stamp = blocks_stamp(folder) if given is None else given
        key = (views_key, tuple(blocks), library_stamp(folder), stamp, Path(folder))
        if self._last is None or self._last[0] != key:
            project = self._nets.project(views)  # no harness yet: every pin of the blocks is free
            rows = self._rows.of(project)
            inputs = _Inputs(
                Path(folder), tuple(views), rows, box_pin_lists(folder, given), project
            )
            self._last = (key, inputs, {})
        _key, inputs, done = self._last
        if device not in done:
            done[device] = _device_pins(inputs, tuple(blocks), device)
        return list(done[device])


@dataclass(frozen=True)
class _Inputs:
    """What the free pins of the devices of a folder are worked out from (`FreePinsCache`)."""

    folder: Path
    views: tuple[tuple[str, HarnessView], ...]
    rows_of: Mapping[str, tuple[Sequence[BoxPinRow], Sequence[str]]]
    pins: Mapping[tuple[str, str], BoxPins]
    project: ProjectNets


def _device_pins(inputs: _Inputs, blocks: tuple[str, ...], device: str) -> list[FreePins]:
    """`free_pins_of(free_pins(joined_list(...), ...), device)` from only the rows that can count
    for `device`: those whose device is `device` but for case (`near_name` matches a device only
    by case), in the order of the joined list (the same sort key, a stable sort). The claims of
    the joined list are not read by `free_pins`."""
    fold = device.casefold()
    rows = [
        r
        for name, _view in inputs.views
        for r in inputs.rows_of[name][0]
        if r.device.casefold() == fold
    ]
    order = {name: n for n, (name, _) in enumerate(inputs.views)}
    rows.sort(
        key=lambda r: (
            natural_key(r.device),
            natural_key(r.box_connector),
            natural_key(r.pin),
            order[r.harness],
            natural_key(r.connector),
        )
    )
    harnesses = tuple(name for name, _ in inputs.views)
    connections = ConnectionList(inputs.folder, harnesses, tuple(rows), (), ())
    return free_pins_of(free_pins(connections, inputs.pins, blocks, inputs.project), device)


def free_pins_summary(rows: Sequence[FreePins]) -> str:
    """`Free pins: 120 of 300 pins free at 30 box connectors.`, and a sentence each for the box
    connectors whose pins are not known and the harness connectors not counted."""
    known = [f for f in rows if f.known]
    n = sum(len(f.pins) for f in known)
    free = sum(len(f.free) for f in known)
    k = len(known)
    text = (
        f"Free pins: {free} of {n} pin{'' if n == 1 else 's'} free at {k} box connector"
        f"{'' if k == 1 else 's'}."
    )
    spare = sum(len(f.spare_wired) for f in known)
    if spare:
        text = text[:-1] + f", {spare} spare wire{'' if spare == 1 else 's'} apart."
    unknown = len(rows) - k
    if unknown:
        text += (
            f" {unknown} box connector{' has' if unknown == 1 else 's have'} no known pin list "
            f"({PINS_NOT_KNOWN})."
        )
    near = {t for f in rows for t in f.near}
    if near:
        k = len(near)
        text += (
            f" {k} harness connector{' names' if k == 1 else 's name'} a device or connector that "
            f"differs only in case: {NOT_COUNTED}."
        )
    blind = {(f.device, c) for f in rows for c in f.not_counted}
    if blind:
        b = len(blind)
        text += (
            f" {b} harness connector{'' if b == 1 else 's'} name{'s' if b == 1 else ''} a device "
            f"but no mates_connector: {NOT_COUNTED}."
        )
    return text


def free_pins_sheet(rows: Sequence[FreePins], title: str) -> Sheet:
    return table_sheet(title, FREE_PINS, FREE_COLUMNS, [f.cells() for f in rows], FREE_WIDTHS)


__all__ = [
    "FREE_COLUMNS",
    "FREE_PINS",
    "NOT_CONNECTED",
    "NOT_COUNTED",
    "SPARE",
    "FreePins",
    "FreePinsCache",
    "blocks_stamp",
    "block_names",
    "case_only",
    "free_pins",
    "free_pins_of",
    "free_pins_sheet",
    "free_pins_summary",
    "blocks_stamp",
    "library_stamp",
    "near_name",
    "pin_runs",
    "read_free_pins",
]
