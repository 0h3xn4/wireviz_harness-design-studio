# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The free pins of each box connector of a folder of harnesses (roadmap R154).

Late in a project a systems engineer must know whether a unit connector has room for one more
signal pair, and AIT which pins stay unused. For each box connector whose pin list is known (the
library device of the block, `hds.mate_sheet.box_pin_lists`, as the *Mate* sheet reads it), a pin
is **free** when no wire of any harness of the folder reaches it (the rows of the connection list,
`hds.connection_list`), of any harness kind: `OBC J4: 9 of 37 pins free`.

- A pin that a harness wires with the sidecar pin role `spare` in every harness connector that
  reaches it, or that no wire reaches and whose library pin data gives the role `spare`, counts
  as free and is named so (`spare: 12, 13`). A pin that one harness uses for a signal is taken,
  whatever the library says.
- A free pin whose library pin data says `not connected on the board` (the KiCad import,
  `hds.library.NOT_CONNECTED`) keeps that note.
- A box connector whose pins are not known says `pins not known` and why
  (`hds.mate_sheet.pins_not_known`): no library, no such device or connector, a device file that
  cannot be read, only the placeholder pin of a port made on a block, or a pin wired that the
  list does not have. The tool never guesses the pins (rule 5).
- A harness connector that names the device (`mates_device`) but not its connector
  (`mates_connector`) wires pins of a box connector that cannot be told: each box connector of
  that device names it as `not counted`, so a pin is not taken as free on trust.

The box connectors listed are those of each block of `system.blocks.yaml` whose library device is
known (also those no harness reaches yet: all their pins are free), and each box connector a
harness names. Each names the harness connectors that reach it, with their kind
(`W101.yml P1 (FM)`), so that two harnesses that claim one pin are seen.

The core (`free_pins`, `FreePins`) is a read-only view for the sheet *Free pins* of the project
`.ods` and the project report, the key `free_pins` of the `hds-interfaces` JSON and the side panel
of a block on the System tab. Nothing is stored and no harness file or sidecar is written; the
block diagram never writes pins (rule 1)."""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from hds.adapter import HarnessView
from hds.connection_list import ConnectionList, ProjectNets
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
    "Harnesses",
    "Notes",
)
FREE_WIDTHS = (35.0, 24.0, 14.0, 14.0, 22.0, 50.0, 60.0, 90.0)  # mm, in the .ods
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
    spare: tuple[str, ...] = ()  # free pins of the role spare (wired as a spare, or never wired)
    not_connected: tuple[str, ...] = ()  # free pins that the board does not connect
    harnesses: tuple[str, ...] = ()  # the harness connectors that reach it: "W101.yml P1 (FM)"
    not_known: str = ""
    not_counted: tuple[str, ...] = ()  # "W102.yml P2": on the device, without mates_connector

    @property
    def known(self) -> bool:
        return not self.not_known

    @property
    def free(self) -> tuple[str, ...]:
        """The free pins, in the order of the pin list (spare pins too)."""
        taken = set(self.wired)
        return tuple(p for p in self.pins if p not in taken)

    @property
    def name(self) -> str:
        """`OBC J4`."""
        return f"{self.device} {self.box_connector}".strip()

    def count_text(self) -> str:
        """`9 of 37 pins free`, `1 of 9 pins free`, or `pins not known`."""
        if not self.known:
            return PINS_NOT_KNOWN
        n = len(self.pins)
        return f"{len(self.free)} of {n} pin{'' if n == 1 else 's'} free"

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


def _reached(
    connections: ConnectionList, project: ProjectNets | None
) -> tuple[dict[tuple[str, str], _Box], dict[str, dict[str, None]]]:
    """The harness connectors and pins on each box connector, and per device the harness
    connectors that give no mates_connector."""
    boxes: dict[tuple[str, str], _Box] = {}
    blind: dict[str, dict[str, None]] = {}
    for r in connections.rows:
        if not r.box_connector:
            blind.setdefault(r.device, {})[r.claimant] = None
            continue
        box = boxes.setdefault((r.device, r.box_connector), _Box({}, {}))
        box.harnesses[r.claimant + (f" ({r.kind})" if r.kind else "")] = None
        c = project.connector(r.harness, r.connector) if project is not None else None
        role = c.pin(r.pin).role if c is not None else None
        box.roles.setdefault(r.pin, []).append(role == SPARE)
    return boxes, blind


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
    boxes, blind = _reached(connections, project)
    devices = {d for d, _ in boxes} | set(blind)
    for b in blocks or ():
        if any(d == b for d, _ in pins):
            devices.add(b)
    keys = {k for k in boxes} | {(d, c) for d, c in pins if d in devices and c}
    for d, c in pins:  # an unreadable device file that no harness names: one row says so
        if not c and d in devices and not any(k[0] == d for k in keys):
            keys.add((d, ""))
    out = [_one(d, c, pins, boxes.get((d, c)), tuple(blind.get(d, ()))) for d, c in keys]
    out.sort(key=lambda f: (natural_key(f.device), natural_key(f.box_connector)))
    return out


def _one(
    device: str,
    connector: str,
    pins: Mapping[tuple[str, str], BoxPins],
    reached: _Box | None,
    not_counted: tuple[str, ...],
) -> FreePins:
    roles = reached.roles if reached is not None else {}
    harnesses = tuple(reached.harnesses) if reached is not None else ()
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
        return FreePins(device, connector, (), used, (), (), harnesses, why, not_counted)
    taken = set(used)
    free = [p for p in box.pins if p not in taken]
    spare = tuple(p for p in free if (all(roles[p]) if p in roles else _meta(box, p, "role")))
    off = tuple(p for p in free if NOT_CONNECTED in (_meta(box, p, "description") or ""))
    ordered = tuple(p for p in box.pins if p in taken)
    return FreePins(device, connector, box.pins, ordered, spare, off, harnesses, "", not_counted)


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


class FreePinsCache:
    """The free pins of a project folder, made again only when the harnesses (`views_key`: what
    the caller read them from), the blocks or the files of the library changed: the side panel
    of the System tab asks at each selected block (R154)."""

    def __init__(self) -> None:
        self._last: tuple[object, list[FreePins]] | None = None

    def of(
        self,
        folder: Path,
        views: Sequence[tuple[str, HarnessView]],
        blocks: Sequence[str],
        views_key: object,
        device: str,
    ) -> list[FreePins]:
        """The box connectors of `device` (see `free_pins`)."""
        from hds.connection_list import connection_list
        from hds.mate_sheet import box_pin_lists

        key = (views_key, tuple(blocks), library_stamp(folder), Path(folder))
        if self._last is None or self._last[0] != key:
            project = ProjectNets(views)  # no harness yet: every pin of the blocks is free
            connections = connection_list(folder, views, project)
            rows = free_pins(connections, box_pin_lists(folder), blocks, project)
            self._last = (key, rows)
        return free_pins_of(self._last[1], device)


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
    unknown = len(rows) - k
    if unknown:
        text += (
            f" {unknown} box connector{' has' if unknown == 1 else 's have'} no known pin list "
            f"({PINS_NOT_KNOWN})."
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
    "block_names",
    "free_pins",
    "free_pins_of",
    "free_pins_sheet",
    "free_pins_summary",
    "library_stamp",
    "pin_runs",
    "read_free_pins",
]
