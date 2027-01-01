# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Edit > Go to… (Ctrl+P): one box that finds a harness, a block, a link, a subsystem, a
connector of a harness or a requirement ID of the project and opens it (roadmap R76).

The project is the folder of the open harness, else the folder that the System tab shows. The
list is made each time the window opens, from the files of that folder only (nothing outside the
folder is read; a harness whose file and sidecar did not change since the last time is not read
again, `GoToCache`, SPD-01):

- the harnesses: the `.yml` files of the folder (not its subfolders, as a rename reads them), by
  file name, the title of the drawing (`metadata.title`), the kind and the links that the
  sidecar ties them to (`harness.implements`); a harness whose sidecar cannot be read says so
  on its row, with the reason (HF5-15);
- the connectors of each harness, by name and by what they plug into (`mates_device`,
  `mates_connector`): Enter opens the harness with the connector selected (HF5-25);
- the pins of each device (R155): one row per pin of each box connector, by device, connector,
  pin, signal and harness (`OBC J4 3`), with the harnesses that reach it or `free`
  (`hds.device_pins`): Enter opens **Pins of OBC…** on the System tab with that pin chosen (the
  harness of the pin, with its wire selected, when the folder has no block diagram);
- the signals (R169): one row per wire of each harness that carries a signal name, by the
  signal, the harness and its kind, the wire and both ends (through matched inline pairs, as
  `hds.signal_rows` gives them: `+28V_OBC · W101 W1:1 · PCDU J2 1 → OBC J1 1`): Enter opens the
  harness with the wire selected. A wire without a signal name is not listed (Edit > Find in the
  open harness), and the note says so;
- the parts (R182): one row per item of each harness that holds a part, by its part numbers
  (`mpn`, `pn`, `spn`, the sidecar `part_id`), manufacturer, description, harness and item, as
  `hds.part_uses` gives them (`Part EX-DS09S-BS · W101 OBC_J1 (connector)`): every BOM row and
  sidecar part of the folder, also a part typed as a bare `mpn`. Enter opens the harness with the
  item selected (the harness alone for a row that names no item);
- the block diagram (`system.blocks.yaml`): its links by id, name, type and end blocks (and the
  harnesses that build them), its blocks by name, type, subsystem and library device, its
  subsystems by name; and, once a word is typed, one row **Pins of IF-5** per link (R202):
  Enter selects the link on the System tab and opens **Pins of IF-5…**;
- the requirement IDs: one row for each item that names one (a block, a link, a harness, a
  connector or a wire, as the trace matrix lists them), and one row `not traced` for each ID of
  `config/requirements.csv` that no item names (`not traced in the files that can be read` when
  a sidecar cannot be read: it may name the ID).

Each row says where the item is, as a path under the project folder (`W117.yml`,
`system.blocks.yaml`), and the window names the folder: a W117 of an old copy of the project is
never offered in place of the W117 of this one (the human-factors case of R76). The words of the
filter must all be in a row, in any order and case; a row whose name is the text comes first.
On the System tab the links, blocks and subsystems come before the harnesses when they rank the
same, so that Enter on the first row stays on the tab (HF5-24).

Enter (or a click) closes the window and goes there: a harness opens (after the question about
unsaved work, as File > Open asks it), with the connector or wire of a requirement selected; a
block, link or subsystem is selected and shown on the System tab; a requirement that is not
traced opens Design > Requirements…. The window only reads files."""

from __future__ import annotations

import hashlib
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path

import yaml
from PySide6.QtCore import QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QTreeWidgetItem, QWidget

from hds.block_outputs import item_key
from hds.blocks import FILE_NAME as BLOCKS_FILE
from hds.blocks import Diagram
from hds.device_pins import DevicePin, ProjectPins
from hds.drc import items_with_reqs
from hds.give_way import give_way
from hds.gui import strings as S
from hds.gui.command_search import ListSearch
from hds.gui.dialogs import NoteLabel, note_label
from hds.gui.icons import icon
from hds.meta import Meta, MetaError, load_meta, load_yaml, meta_path_for
from hds.part_uses import PartUse
from hds.pin_rows import natural_key
from hds.reqs import KnownRequirements
from hds.signal_rows import SignalRow

HARNESS = "harness"
LINK = "link"
BLOCK = "block"
SUBSYSTEM = "subsystem"
CONNECTOR = "connector"
PIN = "pin"  # a pin of a device (R155)
SIGNAL = "signal"  # a wire that carries a signal (R169)
PART = "part"  # an item of a harness that holds a part (R182)
LINK_PINS = "link_pins"  # the pins of a link (R202)
REQUIREMENT = "requirement"
#: the order of the kinds in the list when the rows rank the same
KINDS = (HARNESS, LINK, LINK_PINS, BLOCK, SUBSYSTEM, CONNECTOR, PIN, SIGNAL, PART, REQUIREMENT)
#: the order on the System tab: the items of the diagram before the harnesses, so that Enter on
#: the first row stays on the tab (HF5-24)
DIAGRAM_KINDS = (
    LINK, LINK_PINS, BLOCK, SUBSYSTEM, HARNESS, CONNECTOR, PIN, SIGNAL, PART, REQUIREMENT,
)  # fmt: skip
#: the kinds that come once a word is typed: hundreds of them would push the requirements out of
#: the list that shows when the window opens (R155, R169, R182); a second row per link (R202)
TYPED_KINDS = (PIN, SIGNAL, PART, LINK_PINS)
KIND_ICONS = {
    HARNESS: "harness",
    LINK: "link",
    LINK_PINS: "link-pins",  # as Pins of link…
    BLOCK: "blocks",
    SUBSYSTEM: "frame",
    CONNECTOR: "connector",
    PIN: "device-pins",  # a pin of a device, as Pins of device… (VIS8-12)
    SIGNAL: "wire",
    PART: "parts",
    REQUIREMENT: "requirements",
}
MAX_ROWS = 300  # a longer list is cut; the note says to type more


# slots: a project of 400 harnesses has about 130,000 rows, kept while it is open (V645-S-03)
@dataclass(frozen=True, slots=True)
class Target:
    """One row of Go to…: what it is, the one line that the list shows, where it is (a path
    under the project folder) and where Enter goes."""

    kind: str  # one of KINDS
    name: str  # W117, IF-23, OBC, Power, REQ-PWR-010
    text: str  # the row
    where: str  # `W117.yml`, `system.blocks.yaml`, `config/requirements.csv`
    words: str  # what the filter looks in (case folded)
    path: Path | None = None  # the harness to open
    keys: tuple[str, ...] = ()  # the items of the block diagram to show (`block:OBC`)
    items: tuple[str, ...] = ()  # the items to select in the harness (`conn:J1`)
    pin: tuple[str, ...] = ()  # a device pin (R155): device, box connector, pin
    link: str = ""  # the link whose Pins of IF-5… Enter opens (R202)
    said: str = ""  # what is said when the row was gone to (a signal row, A11Y-85)


@dataclass(frozen=True)
class HarnessFile:
    """What the list needs of one harness file of the folder."""

    path: Path
    title: str
    kind: str
    implements: tuple[str, ...]
    meta: Meta | None  # None: no sidecar, or one that cannot be read
    connectors: tuple[str, ...] = ()  # the connectors of the harness (`connectors` of WireViz)
    error: str = ""  # why its sidecar cannot be read ("" when it can, or there is none)


def harness_files(folder: Path) -> list[Path]:
    """The harnesses of the project folder: its `.yml` files, in natural order of the name."""
    files = (p for p in folder.glob("*.yml") if p.is_file())
    return sorted(files, key=lambda p: natural_key(p.name))


def _title_and_connectors(path: Path) -> tuple[str, tuple[str, ...]]:
    """The title of the drawing (`metadata.title`) and the names of the connectors; "" and ()
    when there are none or the file cannot be read (the harness is still listed by its
    name)."""
    try:
        data = load_yaml(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError):
        return "", ()
    if not isinstance(data, dict):
        return "", ()
    metadata = data.get("metadata")
    title = metadata.get("title") if isinstance(metadata, dict) else None
    connectors = data.get("connectors")
    names = tuple(str(c) for c in connectors) if isinstance(connectors, dict) else ()
    return (str(title).strip() if title not in (None, "") else ""), names


def read_harness(path: Path) -> HarnessFile:
    """The title, the kind, the links and the connectors of the harness `path` (its sidecar is
    read as the rules read it; one that cannot be read gives none, and `error` says why:
    HF5-15)."""
    meta: Meta | None = None
    error = ""
    sidecar = meta_path_for(path)
    try:
        meta = load_meta(sidecar)
    except (MetaError, OSError) as exc:
        error = " ".join(str(exc).split()) or type(exc).__name__
    harness = meta.harness if meta is not None else None
    title, connectors = _title_and_connectors(path)
    return HarnessFile(
        path,
        title,
        (harness.kind or "") if harness is not None else "",
        tuple(harness.implements) if harness is not None else (),
        meta,
        connectors,
        error,
    )


def _digest(path: Path) -> bytes | None:
    """A digest of the bytes of the file `path` (None: it cannot be read)."""
    try:
        return hashlib.blake2b(path.read_bytes(), digest_size=16).digest()
    except OSError:
        return None


class GoToCache:
    """What Go to… worked out for one project folder, made again only when it changed (SPD-01:
    Go to… read every harness and made every row of the pins, signals and parts each time it
    opened, 1-4 s at 400 harnesses): `read_harness` of each harness, read again when the bytes
    of the harness or of its sidecar changed (reading the bytes is cheap, the YAML is not), and
    the rows of the pins, signals and parts of one `ProjectPins` (the same object while its
    harnesses did not change, `ProjectPinsCache`). Only the folder of the last call is kept.
    A worker may fill it before the window opens (`hds.gui.go_to_warm`): one thread at a time."""

    def __init__(self) -> None:
        self._folder: Path | None = None
        self._known: dict[Path, tuple[tuple[bytes | None, bytes | None], HarnessFile]] = {}
        self._pins: tuple[ProjectPins, Path, list[Target]] | None = None
        self._lock = threading.Lock()

    def clear(self) -> None:
        """Forget everything (the project was closed, V645-S-03)."""
        with self._lock:
            self._folder, self._known, self._pins = None, {}, None

    def _for(self, folder: Path) -> None:
        if folder != self._folder:
            self._folder, self._known, self._pins = folder, {}, None

    def harnesses(
        self, folder: Path, paths: Sequence[Path], between: Callable[[], None] | None = None
    ) -> list[HarnessFile]:
        """`read_harness` of each of `paths` (the harnesses of `folder`), in their order;
        `between`: called after each harness read again (a worker lets the window go first)."""
        with self._lock:
            self._for(folder)
            kept: dict[Path, tuple[tuple[bytes | None, bytes | None], HarnessFile]] = {}
            out: list[HarnessFile] = []
            for path in paths:
                key = (_digest(path), _digest(meta_path_for(path)))
                hit = self._known.get(path)
                if hit is None or hit[0] != key:
                    hit = (key, read_harness(path))
                    if between is not None:
                        between()
                kept[path] = hit
                out.append(hit[1])
            self._known = kept
            return out

    def pin_rows(self, folder: Path, pins: ProjectPins) -> list[Target]:
        """The rows of the pins, the signals and the parts of `pins` (of `folder`)."""
        with self._lock:
            self._for(folder)
            last = self._pins
            if last is None or last[0] is not pins or last[1] != folder:
                rows = pin_targets(pins)
                rows += signal_targets(pins.signals, folder)
                rows += part_targets(pins.parts, folder)
                last = self._pins = (pins, folder, rows)
            return list(last[2])


def _words(*values: object) -> str:
    return " ".join(str(v) for v in values if v not in (None, "")).casefold()


def _harness_target(h: HarnessFile, open_path: Path | None) -> Target:
    name = h.path.name.removesuffix(".yml")
    more = S.GO_TO_KIND.format(kind=h.kind) if h.kind else ""
    if h.implements:
        more += S.GO_TO_BUILDS.format(ids=", ".join(h.implements))
    if open_path is not None and h.path.resolve() == open_path.resolve():
        more += S.GO_TO_OPEN_NOW
    if h.error:
        more += S.GO_TO_SIDECAR_BROKEN.format(error=h.error)
    title = S.GO_TO_TITLE_PART.format(title=h.title) if h.title else ""
    text = S.GO_TO_HARNESS.format(name=name, title=title, more=more)
    words = _words(name, h.path.name, h.title, h.kind, *h.implements)
    return Target(HARNESS, name, text, h.path.name, words, path=h.path)


def _connector_targets(h: HarnessFile) -> list[Target]:
    """One row per connector of the harness `h`: its name and what it plugs into (the sidecar's
    `mates_device` and `mates_connector`); Enter opens the harness with it selected (HF5-25)."""
    name = h.path.name.removesuffix(".yml")
    out: list[Target] = []
    for cid in h.connectors:
        rec = h.meta.connectors.get(cid) if h.meta is not None else None
        device = (rec.mates_device or "") if rec is not None else ""
        partner = (rec.mates_connector or "") if rec is not None else ""
        mates = " ".join(x for x in (device, partner) if x)
        more = S.GO_TO_MATES.format(mates=mates) if mates else ""
        text = S.GO_TO_CONNECTOR.format(cid=cid, harness=name, more=more)
        words = _words(cid, name, device, partner)
        out.append(
            Target(CONNECTOR, cid, text, h.path.name, words, path=h.path, items=(f"conn:{cid}",))
        )
    return out


def pin_targets(pins: ProjectPins) -> list[Target]:
    """One row per pin of each box connector of each device (R155), named `OBC J4 3`: its
    signal and the harnesses that reach it, or `free`. Enter opens Pins of OBC… with the pin
    chosen; `path` and `items` are its first harness and wires, for a folder without a block
    diagram."""
    out: list[Target] = []
    paths = _Paths(pins.connections.folder)
    for device in pins.devices():
        give_way()  # the worker that makes Go to… ready lets other work go first (V645-S-01)
        by_pin: dict[tuple[str, str], list[DevicePin]] = {}
        for row in pins.of(device):
            if row.box_connector and row.pin:
                by_pin.setdefault((row.box_connector, row.pin), []).append(row)
        for (connector, pin), rows in by_pin.items():
            signal = next((r.signal for r in rows if r.signal), "")
            wired = [r for r in rows if r.wired]
            harnesses = list(dict.fromkeys(r.harness for r in wired))
            what = ", ".join(r.harness_text() for r in wired) or S.GO_TO_PIN_FREE
            shown = S.GO_TO_PIN_SIGNAL.format(signal=signal) if signal else ""
            text = S.GO_TO_PIN.format(
                connector=connector, pin=pin, device=device, signal=shown, what=what
            )
            words = _words(device, connector, pin, signal, *harnesses, what)
            first = wired[0] if wired else None
            out.append(
                Target(
                    PIN,
                    f"{device} {connector} {pin}",
                    text,
                    paths.text(", ".join(harnesses) or S.GO_TO_PIN_LIBRARY),
                    words,
                    path=paths.of(first.harness) if first is not None else None,
                    items=first.items() if first is not None else (),
                    pin=(device, connector, pin),
                )
            )
    return out


def signal_targets(rows: Sequence[SignalRow], folder: Path) -> list[Target]:
    """One row per wire that carries a signal name (R169), named by its signal: Enter opens its
    harness with the wire selected. A wire without a name is left out (Edit > Find)."""
    out: list[Target] = []
    paths = _Paths(folder)
    for r in rows:
        give_way()  # the worker that makes Go to… ready lets other work go first (V645-S-01)
        if not r.names:
            continue
        said = S.GO_TO_SIGNAL_SAID.format(
            signal=r.signal,
            wire=r.wire,
            harness=r.harness.removesuffix(".yml"),
            start=r.start,
            end=r.end,
        )
        words = _words(*r.names, r.harness, r.kind or "", r.wire, r.start, r.end)
        text = S.GO_TO_SIGNAL.format(row=r.text())
        path = paths.of(r.harness)
        items = r.items()
        out.append(Target(SIGNAL, r.signal, text, r.harness, words, path, items=items, said=said))
    return out


def part_targets(rows: Sequence[PartUse], folder: Path) -> list[Target]:
    """One row per item of a harness that holds a part (R182), named by its part: Enter opens
    its harness with the item selected (the harness alone for a row that names no item)."""
    out: list[Target] = []
    paths = _Paths(folder)
    for r in rows:
        give_way()  # the worker that makes Go to… ready lets other work go first (V645-S-01)
        said = (S.GO_TO_PART_SAID if r.item else S.GO_TO_PART_SAID_NONE).format(
            part=r.part, item=r.item_text(), harness=r.harness.removesuffix(".yml")
        )
        text = S.GO_TO_PART.format(row=r.text())
        path = paths.of(r.harness)
        words = _words(*r.words())
        out.append(Target(PART, r.part, text, r.harness, words, path, items=r.select, said=said))
    return out


class _Paths:
    """One `Path` object per harness of the rows, and one text per `where` of the rows: a Path
    and a text made again for each of the 130,000 rows of a project of 400 harnesses took
    about 40 MB (V645-S-03); the rows are the same."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self._paths: dict[str, Path] = {}
        self._texts: dict[str, str] = {}

    def of(self, harness: str) -> Path:
        found = self._paths.get(harness)
        if found is None:
            found = self._paths[harness] = self.folder / harness
        return found

    def text(self, text: str) -> str:
        return self._texts.setdefault(text, text)


def _diagram_targets(diagram: Diagram, built: Mapping[str, Sequence[str]]) -> list[Target]:
    out: list[Target] = []
    for i in diagram.interfaces:
        type_name = diagram.types.interface_type(i.type).name
        harnesses = list(built.get(i.id, ()))
        more = S.GO_TO_BUILT.format(harnesses=", ".join(harnesses)) if harnesses else ""
        text = S.GO_TO_LINK.format(title=i.title, type=type_name, more=more)
        words = _words(i.id, i.name, i.type, type_name, i.from_block, i.to_block, *harnesses)
        keys = (item_key("interface", i.id),)
        out.append(Target(LINK, i.id, text, BLOCKS_FILE, words, keys=keys))
        text = S.GO_TO_LINK_PINS.format(title=i.title)
        words = _words(S.GO_TO_LINK_PINS_WORD, words)
        out.append(Target(LINK_PINS, i.id, text, BLOCKS_FILE, words, keys=keys, link=i.id))
    for b in diagram.blocks:
        type_name = diagram.types.block_type(b.type).name
        more = S.GO_TO_IN.format(subsystem=b.subsystem) if b.subsystem else ""
        text = S.GO_TO_BLOCK.format(name=b.name, type=type_name, more=more)
        words = _words(b.name, b.type, type_name, b.subsystem, b.library)
        keys = (item_key("block", b.name),)
        out.append(Target(BLOCK, b.name, text, BLOCKS_FILE, words, keys=keys))
    for sub in diagram.subsystems:
        text = S.GO_TO_SUBSYSTEM.format(name=sub.name)
        keys = (item_key("subsystem", sub.name),)
        out.append(Target(SUBSYSTEM, sub.name, text, BLOCKS_FILE, _words(sub.name), keys=keys))
    return out


def _req_target(
    rid: str,
    title: str,
    item: str,
    where: str,
    path: Path | None = None,
    keys: tuple[str, ...] = (),
    items: tuple[str, ...] = (),
) -> Target:
    shown = S.GO_TO_TITLE_PART.format(title=title) if title else ""
    text = S.GO_TO_REQUIREMENT.format(id=rid, title=shown, item=item)
    words = _words(rid, title, item)
    return Target(REQUIREMENT, rid, text, where, words, path=path, keys=keys, items=items)


def _harness_req_item(kind: str, target: str) -> tuple[str, tuple[str, ...]]:
    """The row words and the selection ids of an item of a harness that names a requirement."""
    if kind == "connector":
        return S.GO_TO_REQ_CONNECTOR.format(cid=target), (f"conn:{target}",)
    if kind == "wire":
        return S.GO_TO_REQ_WIRE.format(wire=target), (f"wire:{target}",)
    return "", ()  # the harness itself


def _requirement_targets(
    folder: Path,
    diagram: Diagram | None,
    harnesses: Sequence[HarnessFile],
    known: KnownRequirements | None,
) -> list[Target]:
    def title(rid: str) -> str:
        return known.title(rid) if known is not None else ""

    out: list[Target] = []
    if diagram is not None:
        for kind, target, reqs in diagram.items_with_reqs():
            iface = diagram.interface(target) if kind == "interface" else None
            item = (
                S.GO_TO_REQ_LINK.format(title=iface.title)
                if iface is not None
                else S.GO_TO_REQ_BLOCK.format(name=target)
            )
            keys = (item_key(kind, target),)
            out += [_req_target(r, title(r), item, BLOCKS_FILE, keys=keys) for r in reqs]
    for h in harnesses:
        if h.meta is None:
            continue
        name = h.path.name.removesuffix(".yml")
        for kind, target, reqs in items_with_reqs(h.meta):
            words, items = _harness_req_item(kind, target)
            item = (
                S.GO_TO_REQ_IN.format(item=words, harness=name)
                if items
                else S.GO_TO_REQ_HARNESS.format(harness=name)
            )
            out += [
                _req_target(r, title(r), item, h.path.name, path=h.path, items=items) for r in reqs
            ]
    if known is not None:
        named = {t.name for t in out}
        where = relative(known.path, folder)
        # a sidecar that cannot be read may name it: never say "no item names it" then (HF5-15)
        broken = ", ".join(meta_path_for(h.path).name for h in harnesses if h.error)
        untraced = S.GO_TO_NOT_TRACED_SOME.format(files=broken) if broken else S.GO_TO_NOT_TRACED
        out += [
            _req_target(r, known.title(r), untraced, where) for r in known.ids if r not in named
        ]
    return sorted(out, key=lambda t: natural_key(t.name))  # stable: the items stay in order


def relative(path: Path, folder: Path) -> str:
    """`path` under `folder` (`config/requirements.csv`), else the whole path."""
    try:
        return path.resolve().relative_to(folder.resolve()).as_posix()
    except ValueError:
        return str(path)


def project_targets(
    folder: Path,
    diagram: Diagram | None = None,
    known: KnownRequirements | None = None,
    built: Mapping[str, Sequence[str]] | None = None,
    open_path: Path | None = None,
    pins: ProjectPins | None = None,
    cache: GoToCache | None = None,
) -> list[Target]:
    """Every row of Go to… for the project folder `folder`: the harnesses, then the links,
    blocks and subsystems of `diagram` (its block diagram; None: none), the connectors, the
    pins of the devices, the wires that carry a signal and the items that hold a part (`pins`:
    None, none) and the
    requirement IDs (`known`: the list of `config/requirements.csv`, None: none). `built` adds
    the harnesses that build a link (interface id -> file names) to those whose sidecar ties
    them to it; `open_path` is the open harness (its row says so). `cache`: what Go to… read
    and made the last time (None: all of it is read and made again)."""
    paths = harness_files(folder)
    if cache is not None:
        harnesses = cache.harnesses(folder, paths)
    else:
        harnesses = [read_harness(p) for p in paths]
    links: dict[str, list[str]] = {}
    for h in harnesses:
        for iid in h.implements:
            links.setdefault(iid, []).append(h.path.name.removesuffix(".yml"))
    for iid, names in (built or {}).items():
        have = links.setdefault(iid, [])
        have += [short for n in names if (short := n.removesuffix(".yml")) not in have]
    out = [_harness_target(h, open_path) for h in harnesses]
    if diagram is not None:
        out += _diagram_targets(diagram, links)
    for h in harnesses:
        out += _connector_targets(h)
    if pins is not None and cache is not None:
        out += cache.pin_rows(folder, pins)
    elif pins is not None:
        out += pin_targets(pins)
        out += signal_targets(pins.signals, folder)
        out += part_targets(pins.parts, folder)
    return out + _requirement_targets(folder, diagram, harnesses, known)


def _rank(
    t: Target, whole: str, words: Sequence[str], kinds: Sequence[str] = KINDS
) -> tuple[int, int]:
    name = t.name.casefold()
    if name == whole:
        rank = 0
    elif name in words:
        rank = 1
    elif name.startswith(whole):
        rank = 2
    else:
        rank = 3
    return rank, kinds.index(t.kind)


def go_to_matches(
    targets: Sequence[Target], text: str, diagram_first: bool = False
) -> list[Target]:
    """The rows that hold every word of `text` (any order and case): a row named as the text
    first, then a row named as one of the words (`W117 IF-23`), then a row whose name begins with
    the text, then the rest; within each, harnesses, links, blocks, subsystems, connectors,
    requirements (`diagram_first`, on the System tab: links, blocks and subsystems before the
    harnesses, HF5-24). An empty text keeps every row but the device pins, the signals and the
    parts in that order."""
    words = text.casefold().split()
    whole = " ".join(words)
    kinds = DIAGRAM_KINDS if diagram_first else KINDS
    found = [
        t
        for t in targets
        if all(_has(t, w) for w in words) and (words or t.kind not in TYPED_KINDS)
    ]
    return sorted(found, key=lambda t: _rank(t, whole, words, kinds))


def _has(t: Target, word: str) -> bool:
    """Whether the row `t` holds the case-folded `word`: a part of its words, or, for a word
    with `*` (any text) or `?` (one character), its name or one of its words whole, as
    `wires --signal` reads a pattern (CHKF-08: `+28V*` found nothing here)."""
    if "*" not in word and "?" not in word:
        return word in t.words
    want = word.replace("[", "[[]")
    return fnmatchcase(t.name.casefold(), want) or any(
        fnmatchcase(part, want) for part in t.words.split()
    )


class GoToDialog(ListSearch):
    """The window of Go to…: a filter field over the harnesses, blocks, links, subsystems and
    requirement IDs of the project. `index` gives the project folder and its rows (None: no
    project); `go` goes to a row of that folder and says whether it could."""

    NAME = "go_to"

    def __init__(
        self,
        index: Callable[[], tuple[Path | None, list[Target]]],
        go: Callable[[Path, Target], bool],
        parent: QWidget | None = None,
        ways: Sequence[QAction] = (),
        diagram_first: Callable[[], bool] | None = None,
    ) -> None:
        super().__init__(
            S.GO_TO_WINDOW,
            S.GO_TO_PLACEHOLDER,
            S.GO_TO_LIST,
            (S.GO_TO_ITEM, S.GO_TO_WHERE),
            parent,
        )
        self.index = index
        self.go = go
        self.diagram_first = diagram_first  # the System tab shows: its items first (HF5-24)
        self.folder: Path | None = None
        self.all: list[Target] = []
        # the note follows each key on screen and is said with the count, once typing pauses
        # (A11Y-107): said at once, the "first 300 of …" of the first key of a burst was heard
        # and the state after the burst was not
        if isinstance(self.note, NoteLabel):
            self.note.say = False
        self.folder_label = note_label()  # the path can be selected and copied
        self.folder_label.setObjectName("go_to_folder")
        self.box.insertWidget(0, self.folder_label)
        # with no project: the ways in (File > Open…, File > Block diagram…) as buttons, the
        # field and the list greyed out, so that nothing invites typing (VIS3-13)
        self.ways_box = QWidget()
        self.ways_box.setObjectName("go_to_ways")
        row = QHBoxLayout(self.ways_box)
        row.setContentsMargins(0, 0, 0, 0)
        self.way_buttons: list[QPushButton] = []
        for act in ways:
            button = QPushButton(act.icon(), act.text().replace("&", ""))
            button.setObjectName(f"go_to_way_{act.objectName() or len(self.way_buttons)}")
            button.clicked.connect(lambda _c=False, a=act: self._take_way(a))
            row.addWidget(button)
            self.way_buttons.append(button)
        row.addStretch(1)
        self.ways_box.setVisible(False)
        self.box.insertWidget(1, self.ways_box)

    def present(self) -> None:
        """Read the project folder again, clear the filter and show."""
        self.folder, self.all = self.index()
        none = self.folder is None
        if none:
            self.folder_label.setText(S.GO_TO_NO_PROJECT)
        else:
            self.folder_label.setText(S.GO_TO_FOLDER.format(folder=self.folder))
        self.text.setEnabled(not none)
        self.results.setEnabled(not none)
        self.ways_box.setVisible(none and bool(self.way_buttons))
        self.text.clear()
        self.search()
        super().present()
        if none and self.way_buttons:
            self.way_buttons[0].setFocus()
        else:
            self.text.setFocus()

    def _take_way(self, act: QAction) -> None:
        """Close and run File > Open… or File > Block diagram… (no project yet)."""
        self.close()
        QTimer.singleShot(0, act.trigger)

    def typed(self) -> int:
        """Filter again after a key; once typing pauses, say the count, with the note when the
        list is cut, or the note alone when nothing matches: one text that waits, so that only
        the state after a burst of keys is said (A11Y-107, as R-A11Y-96 for the count)."""
        n = self.search()
        note = self.note.text()
        if self.folder is None or not note:
            self.count_said.cancel()
        elif not n:
            self.count_said.later(note)
        elif n > MAX_ROWS:
            self.count_said.later(f"{S.N_FOUND.format(n=n)} {note}")
        else:
            self.count_said.later(S.N_FOUND.format(n=n))
        return n

    def search(self) -> int:
        """List the rows that match the filter. Returns how many match (also those cut)."""
        self.results.clear()
        first = self.diagram_first() if self.diagram_first is not None else False
        found = go_to_matches(self.all, self.text.text(), first)
        for t in found[:MAX_ROWS]:
            item = QTreeWidgetItem([t.text, t.where])
            item.setIcon(0, icon(KIND_ICONS[t.kind]))
            item.setData(0, self.ROLE, t)
            item.setToolTip(0, t.text)
            item.setToolTip(1, str(self.folder / t.where) if self.folder else t.where)
            self.results.addTopLevelItem(item)
        self.select_first()
        if self.folder is None:
            self.note.setText("")
        elif not found:
            self.note.setText(S.GO_TO_NONE)
        elif len(found) > MAX_ROWS:
            self.note.setText(S.GO_TO_MORE.format(n=MAX_ROWS, total=len(found)))
        else:
            self.note.setText(S.GO_TO_HINT)
        return len(found)

    def run_item(self, item: QTreeWidgetItem | None) -> bool:
        """Close and go to the row of `item` (False: no row)."""
        if item is None or self.folder is None:
            return False
        target = item.data(0, self.ROLE)
        if not isinstance(target, Target):
            return False
        folder = self.folder
        self.close()
        # after the window closed, so that the question about unsaved work comes to the front
        QTimer.singleShot(0, lambda: self.go(folder, target))
        return True
