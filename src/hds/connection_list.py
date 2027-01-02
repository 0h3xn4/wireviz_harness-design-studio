# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The connection list of a folder of harnesses (`harness-design-studio wires --project DIR`).

Each `.yml` file of the folder (not of its subfolders) is read through `hds.adapter` with its
sidecar. A box connector is a connector whose sidecar names the device it mates
(`mates_device`, and `mates_connector` for the connector of the device): `library add-device`
writes both for each `<DEVICE>_<CONNECTOR>` it adds. Each pin of a box connector that a wire
reaches is one row of the list:

- `Device`, `Box connector` (the sidecar `mates_device` and `mates_connector`), `Pin`;
- `Harness` (the file name) and `Connector` (the connector of the harness, by its normal name);
- `Wire`: the wires on the pin (`cable:wire`);
- `Far end`: the other pins of its net in the harness, also through a splice or a joint (the nets
  of `hds.verify_icd`), each with the device and connector it mates when its sidecar names one.
  A pin reached through a splice or joint is a far end only when it is on the other end of the
  harness (`hds.harness_sides`, the near and far ends of the plan): the connectors on the inputs
  of a joint are not far ends of each other, and the far end names the joints passed (`J2:3
  (Payload J2) via SJ1`, R104 TPL-19). Where the harness gives no clear split there (a conflict
  of `harness_sides`), every pin of the net stays a far end;
  A far end on an inline connector whose pair matches (sidecar `mates_harness`, `hds.inline`)
  is followed into the next harness, pin by pin name, through any number of breaks: the list
  gives the pins reached there, with the harnesses passed (`J1:3 (Payload J1) via W011.yml`);
- `Signal`: the pin label, else the sidecar `function` of the pin, else the wire labels;
- `Also claimed by`: the other harness connectors that reach the same pin of the same box
  connector. A box pin that two harness connectors reach is a claim: the list flags it. Only
  harnesses of the same kind claim one pin against each other (HF5-09, as `box-connector-shared`):
  an FM and a Flatsat harness are for two units. A harness without a kind is for any unit, so it
  is compared with every harness.

A connector that names a device but not its connector is listed, and its pins are not checked for
a second harness (`unchecked`). The list is a derived, read-only view (roadmap R5, decision D-R5):
no device model is stored, and the harness files and sidecars are not written. It is written as
`.tsv`, `.csv` or `.ods`."""

from __future__ import annotations

import csv
import io
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Generic, TypeVar

from hds.adapter import (
    ConnectorView,
    HarnessView,
    config_for,
    file_words,
    load_harness,
    snapshot,
)
from hds.config import Config
from hds.files import atomic_write, atomic_write_bytes
from hds.give_way import give_way
from hds.inline import End as PairEnd
from hds.inline import InlinePairs, inline_pairs
from hds.meta import meta_path_for
from hds.ods import TO_FILL, table_ods
from hds.pin_rows import natural_key
from hds.verify_icd import End, Net, Pin, harness_links, nets, normal_names

T = TypeVar("T")

COLUMNS = (
    "Device",
    "Box connector",
    "Pin",
    "Harness",
    "Connector",
    "Wire",
    "Far end",
    "Signal",
    "Also claimed by",
)
WIDTHS = (40.0, 24.0, 12.0, 30.0, 24.0, 25.0, 70.0, 30.0, 40.0)  # mm, in the .ods
SUFFIXES = (".tsv", ".csv", ".ods")


class ProjectError(ValueError):
    """The folder holds no harness, a harness cannot be read, or the file cannot be written."""


# slots: a project of 400 harnesses has tens of thousands of these, kept while it is open
# (V645-S-03)
@dataclass(frozen=True, slots=True)
class BoxPinRow:
    """One pin of a box connector that a harness connector reaches."""

    device: str
    box_connector: str  # "" when the sidecar gives no mates_connector
    pin: str
    harness: str  # the file name
    connector: str  # the connector of the harness (normal name)
    wires: tuple[str, ...]
    far_ends: tuple[str, ...]
    signal: str
    claimed_by: tuple[str, ...] = ()  # the other harness connectors: "W002.yml P1"
    kind: str | None = None  # the harness kind (`harness.kind`; None: no kind)

    @property
    def claimant(self) -> str:
        return f"{self.harness} {self.connector}"

    def cells(self) -> tuple[str, ...]:
        return (
            self.device,
            self.box_connector,
            self.pin,
            self.harness,
            self.connector,
            ", ".join(self.wires),
            ", ".join(self.far_ends),
            self.signal,
            ", ".join(self.claimed_by),
        )


@dataclass(frozen=True)
class Claim:
    """A pin of a box connector that two or more harness connectors reach."""

    device: str
    box_connector: str
    pin: str
    claimants: tuple[str, ...]  # "W001.yml J1"
    kind: str | None = None  # the kind of the harnesses (None: harnesses without a kind)

    def text(self) -> str:
        who = ", ".join(self.claimants[:-1]) + f" and {self.claimants[-1]}"
        scope = f" ({self.kind})" if self.kind else ""
        return f"{self.device} {self.box_connector}:{self.pin} is reached by {who}{scope}"


@dataclass(frozen=True)
class ConnectionList:
    folder: Path
    harnesses: tuple[str, ...]  # the file names, in the order they were read
    rows: tuple[BoxPinRow, ...]
    claims: tuple[Claim, ...]
    unchecked: tuple[str, ...]  # "W002.yml P2 (Camera)": a device without its connector name

    @property
    def ok(self) -> bool:
        """No box pin is reached by two harness connectors."""
        return not self.claims

    def summary(self) -> str:
        n, k = len(self.rows), len(self.harnesses)
        lines = [
            f"{n} connection{'' if n == 1 else 's'} to box pins in {k} "
            f"harness{'' if k == 1 else 'es'}; "
            + (
                "no box pin is reached by two harness connectors."
                if self.ok
                else f"{len(self.claims)} box pin{' is' if len(self.claims) == 1 else 's are'} "
                "reached by two harness connectors."
            )
        ]
        if not self.rows:
            lines.append("No connector with a wire names a device (sidecar mates_device).")
        lines += [
            f"not checked: {u}: the sidecar gives mates_device but no mates_connector, so a "
            "second harness on its pins is not found."
            for u in self.unchecked
        ]
        return "\n".join(lines)

    def tsv(self) -> str:
        return _delimited(self, "\t")


def _delimited(result: ConnectionList, delimiter: str) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=delimiter, lineterminator="\n")
    w.writerow(COLUMNS)
    for r in result.rows:
        w.writerow(r.cells())
    return buf.getvalue()


# ---- the nets of a folder -----------------------------------------------------------------------
@dataclass(frozen=True)
class Reached:
    """A pin of another harness that a pin reaches through matched inline pairs: the harness
    (file name), its connector (normal name), the pin and the harnesses passed, ending with
    `harness` (`("W011.yml",)` for one break)."""

    harness: str
    connector: str
    pin: str
    via: tuple[str, ...]


@dataclass(frozen=True)
class _Harness:
    by_name: dict[str, ConnectorView]  # by normal name
    names: dict[str, str]  # connector id (and normal name) -> normal name
    nets: tuple[Net, ...]
    net_of: dict[Pin, Net]
    view: HarnessView


@dataclass(frozen=True)
class _Sides:
    """The end of each connector of a harness (normal name -> near or far) and the connectors
    of the places where the wiring gives no clear split (`hds.harness_sides`)."""

    side: dict[str, str]
    unclear: frozenset[str]


def _harness(view: HarnessView) -> _Harness:
    names = normal_names(view)
    found = tuple(nets(harness_links(view)))
    return _Harness(
        {names.get(c.id, c.id): c for c in view.connectors()},
        names,
        found,
        {pin: net for net in found for pin in net.pins},
        view,
    )


class ProjectNets:
    """The nets of each harness of a folder, joined at the matched inline pairs of
    `hds.inline` (roadmap R31). Read once for a folder; the project views ask it for the pins
    beyond an inline connector."""

    def __init__(
        self,
        views: Sequence[tuple[str, HarnessView]],
        pairs: InlinePairs | None = None,
        kept: Mapping[str, _Harness] | None = None,
    ) -> None:
        """`kept`: the nets of harnesses read before (`NetsCache`), taken for a view that is
        the same object."""
        self.pairs = inline_pairs(views) if pairs is None else pairs
        self._of: dict[str, _Harness] = {}
        self._sides: dict[str, _Sides] = {}
        for name, view in views:
            give_way()  # a worker of the Workbench may let other work go first (V645-S-01)
            hit = None if kept is None else kept.get(name)
            self._of[name] = hit if hit is not None and hit.view is view else _harness(view)

    @property
    def harnesses(self) -> tuple[str, ...]:
        """The file names of the harnesses, in the order they were read."""
        return tuple(self._of)

    def __contains__(self, harness: object) -> bool:
        return harness in self._of

    def view(self, harness: str) -> HarnessView:
        return self._of[harness].view

    def nets(self, harness: str) -> tuple[Net, ...]:
        return self._of[harness].nets

    def net_of(self, harness: str, pin: Pin) -> Net | None:
        """The net of `pin` (normal connector name, pin) in `harness`; None without a wire."""
        return self._of[harness].net_of.get(pin)

    def partner(self, harness: str, name: str) -> tuple[str, str] | None:
        """The harness and the connector (normal name) that the connector `name` of `harness`
        plugs into, when it is one half of a matched inline pair of the folder; else None."""
        c = self._of[harness].by_name.get(name)
        found = None if c is None else self.pairs.partner(harness, c.id)
        if found is None or found.harness not in self._of:
            return None
        there = self._of[found.harness]
        return found.harness, there.names.get(found.connector, found.connector)

    def connector(self, harness: str, name: str) -> ConnectorView | None:
        """The connector of `harness` by its normal name."""
        return self._of[harness].by_name.get(name)

    def sides(self, harness: str) -> _Sides:
        """The near and far end of each connector of `harness` (read once, when a net of it
        runs through a splice or a joint)."""
        found = self._sides.get(harness)
        if found is None:
            from hds.harness_sides import harness_sides

            h = self._of[harness]
            got = harness_sides(h.view)
            side = {h.names.get(c, c): "near" for c in got.near}
            side.update({h.names.get(c, c): "far" for c in got.far})
            unclear = {h.names.get(c, c) for k in got.conflicts for c in k.connectors}
            found = self._sides[harness] = _Sides(side, frozenset(unclear))
        return found

    def beyond(
        self,
        harness: str,
        pin: Pin,
        seen: set[tuple[str, Pin]],
        via: tuple[str, ...] = (),
    ) -> list[Reached] | None:
        """The pins that `pin` (normal connector name, pin) of `harness` reaches in the other
        harnesses when its connector is one half of a matched inline pair: the other pins of
        the net of the same pin name in the other harness, and through each further matched
        pair the pins beyond it. None when the connector is no matched inline connector or the
        pin has no wire on the other side (the pin is then a far end not traced). `seen`: the
        pins already reached (each harness pin is followed once); this adds to it."""
        mine = self._of[harness]
        c = mine.by_name.get(pin[0])
        partner = None if c is None else self.pairs.partner(harness, c.id)
        if partner is None or partner.harness not in self._of:
            return None
        there = self._of[partner.harness]
        start = (there.names.get(partner.connector, partner.connector), pin[1])
        net = there.net_of.get(start)
        if net is None:
            return None
        if (partner.harness, start) in seen:
            return []
        seen.update((partner.harness, p) for p in net.pins)
        path = (*via, partner.harness)
        out: list[Reached] = []
        for other in net.pins:
            if other == start:
                continue
            more = self.beyond(partner.harness, other, seen, path)
            if more is None:
                out.append(Reached(partner.harness, other[0], other[1], path))
            else:
                out += more
        return out


class NetsCache:
    """`ProjectNets` of the harnesses of a folder that keeps the nets of each harness whose view
    is the same object (LAG2-02: a saved harness of a project of 150 joined the nets of all of
    them again). The pairs are matched again each time."""

    def __init__(self) -> None:
        self._kept: dict[str, _Harness] = {}

    def project(self, views: Sequence[tuple[str, HarnessView]]) -> ProjectNets:
        made = ProjectNets(views, kept=self._kept)
        self._kept = dict(made._of)
        return made


# what the work of one harness depends on: the views of the harnesses that matched inline pairs
# join to it (`InlinePairs.chain`) and those pairs
_Basis = tuple[tuple[tuple[str, HarnessView], ...], frozenset[tuple[PairEnd, PairEnd]]]


class ChainCache(Generic[T]):
    """The result of `work(project, harness)` for each harness of a folder, worked out again
    only for the harnesses whose result can have changed (LAG2-02). What the nets give for a
    harness (its device pins, its connection list rows) depends on its view and, through matched
    inline pairs (R31), on the views of the harnesses that the pairs join to it and on those
    pairs (`ProjectNets.beyond` follows nothing else): while they are the same objects and pairs,
    its result is kept (the same object). `of` gives the result of each harness as `work` gives
    it."""

    def __init__(self, work: Callable[[ProjectNets, str], T]) -> None:
        self._work = work
        self._kept: dict[str, tuple[_Basis, T]] = {}

    def of(self, project: ProjectNets) -> dict[str, T]:
        pairs = project.pairs
        out: dict[str, T] = {}
        kept: dict[str, tuple[_Basis, T]] = {}
        for name in project.harnesses:
            chain = pairs.chain(name) if pairs.pairs else (name,)
            joined = set(chain)
            basis: _Basis = (
                tuple((h, project.view(h)) for h in chain if h in project),
                frozenset((a, b) for a, b in pairs.pairs.items() if a.harness in joined),
            )
            hit = self._kept.get(name)
            if hit is None or not _same_basis(hit[0], basis):
                hit = (basis, self._work(project, name))
            kept[name] = hit
            out[name] = hit[1]
        self._kept = kept
        return out


def _same_basis(a: _Basis, b: _Basis) -> bool:
    return (
        len(a[0]) == len(b[0])
        and all(x[0] == y[0] and x[1] is y[1] for x, y in zip(a[0], b[0], strict=True))
        and a[1] == b[1]
    )


# ---- reading ------------------------------------------------------------------------------------
def _box(c: ConnectorView | None) -> str | None:
    """The device (and its connector) that `c` mates, or None for a connector that names none."""
    if c is None or c.meta.mates_device is None:
        return None
    m = c.meta
    return m.mates_device if m.mates_connector is None else f"{m.mates_device} {m.mates_connector}"


def pin_signal(c: ConnectorView, pin: str, labels: Sequence[str]) -> str:
    """The signal of a pin: its label, else its sidecar `function`, else the wire labels."""
    return c.signals.get(pin) or c.pin(pin).function or ", ".join(dict.fromkeys(labels))


def route_joints(net: Net, start: Pin) -> dict[Pin, tuple[str, ...]]:
    """For each pin of `net`, the splices and joints on the way from `start` to it, the way with
    the fewest of them first (none for a direct wire); in the order passed."""
    links: dict[End, list[End]] = {}
    for k in net.links:
        if k.a is not None and k.b is not None:
            links.setdefault(k.a, []).append(k.b)
            links.setdefault(k.b, []).append(k.a)
    cost: dict[End, int] = {start: 0}
    path: dict[End, tuple[str, ...]] = {start: ()}
    todo: deque[End] = deque([start])
    while todo:  # 0-1 breadth first: a splice or joint costs 1, a pin 0
        node = todo.popleft()
        for nxt in links.get(node, ()):
            step = 1 if nxt[1] is None else 0
            if nxt in cost and cost[nxt] <= cost[node] + step:
                continue
            cost[nxt] = cost[node] + step
            path[nxt] = path[node] + ((nxt[0],) if step else ())
            if step:
                todo.append(nxt)
            else:
                todo.appendleft(nxt)
    return {(e[0], e[1]): path[e] for e in path if e[1] is not None}


def far_pins(
    project: ProjectNets, harness: str, net: Net, pin: Pin
) -> list[tuple[Pin, Reached | None, tuple[str, ...]]]:
    """The far ends of `pin` on its `net` of `harness`: each other pin of the net (with None),
    and in place of a pin on a matched inline connector the pins reached beyond it (with their
    `Reached`), each with the splices and joints passed in `harness` (`route_joints`). A pin
    reached through a splice or joint on the same end of the harness as `pin` (`harness_sides`)
    is no far end, unless the split is not clear there. An inline pin without a wire on the
    other side stays a far end of its own."""
    seen = {(harness, p) for p in net.pins}
    through = any(e is not None and e[1] is None for k in net.links for e in (k.a, k.b))
    joints = route_joints(net, pin) if through else {}
    out: list[tuple[Pin, Reached | None, tuple[str, ...]]] = []
    for other in net.pins:
        if other == pin:
            continue
        passed = joints.get(other, ())
        if passed:
            sides = project.sides(harness)
            here, there = sides.side.get(pin[0]), sides.side.get(other[0])
            clear = not {pin[0], other[0]} & sides.unclear
            if here is not None and here == there and clear:
                continue  # both on one end of the joint: no far end of each other
        reached = project.beyond(harness, other, seen)
        if reached is None:
            out.append((other, None, passed))
        else:
            out += [((r.connector, r.pin), r, passed) for r in reached]
    return out


def box_rows(project: ProjectNets, harness: str) -> tuple[list[BoxPinRow], list[str]]:
    """The rows of the connection list of `harness` with its kind (without the claims), and
    its connectors that name no box connector."""
    view = project.view(harness)
    kind = view.meta.harness.kind
    rows = [replace(r, kind=kind) for r in _rows_of(project, harness)]
    return rows, _unchecked(view, harness)


def _rows_of(project: ProjectNets, harness: str) -> list[BoxPinRow]:
    out: list[BoxPinRow] = []
    net: Net
    for net in project.nets(harness):
        for pin in net.pins:
            c = project.connector(harness, pin[0])
            if c is None or c.meta.mates_device is None:
                continue
            on_pin = [k for k in net.links if pin in (k.a, k.b)]
            far = []
            for other, reached, passed in far_pins(project, harness, net, pin):
                where = harness if reached is None else reached.harness
                box = _box(project.connector(where, other[0]))
                text = f"{other[0]}:{other[1]}" + ("" if box is None else f" ({box})")
                through = (*passed, *(reached.via if reached is not None else ()))
                if through:
                    text += f" via {', '.join(through)}"
                far.append(text)
            out.append(
                BoxPinRow(
                    device=c.meta.mates_device,
                    box_connector=c.meta.mates_connector or "",
                    pin=pin[1],
                    harness=harness,
                    connector=pin[0],
                    wires=tuple(k.source for k in on_pin),
                    far_ends=tuple(far),
                    signal=pin_signal(c, pin[1], [s for k in on_pin for s in k.signals]),
                )
            )
    return out


def _unchecked(view: HarnessView, harness: str) -> list[str]:
    names = normal_names(view)
    return [
        f"{harness} {names.get(c.id, c.id)} ({c.meta.mates_device})"
        for c in view.connectors()
        if c.meta.mates_device is not None and c.meta.mates_connector is None
    ]


def same_unit(a: str | None, b: str | None) -> bool:
    """Whether harnesses of the kinds `a` and `b` can meet on one box pin: the same kind, or one
    without a kind (it is for any unit). An FM and a Flatsat harness are for two units (HF5-09)."""
    return a is None or b is None or a == b


def _claims(rows: Sequence[BoxPinRow]) -> tuple[list[BoxPinRow], tuple[Claim, ...]]:
    by_pin: dict[tuple[str, str, str], dict[str, str | None]] = {}
    for r in rows:
        give_way()
        if r.box_connector:
            by_pin.setdefault((r.device, r.box_connector, r.pin), {}).setdefault(r.claimant, r.kind)
    claims: list[Claim] = []
    for key, who in by_pin.items():
        kinds: list[str | None] = [*sorted({k for k in who.values() if k is not None})] or [None]
        for kind in kinds:
            group = tuple(c for c, k in who.items() if same_unit(k, kind))
            here = [c for c in claims if (c.device, c.box_connector, c.pin) == key]
            if len(group) > 1 and all(c.claimants != group for c in here):
                claims.append(Claim(*key, group, kind))
    out = []
    for r in rows:
        give_way()
        who = by_pin.get((r.device, r.box_connector, r.pin), {}) if r.box_connector else {}
        others = tuple(x for x, k in who.items() if x != r.claimant and same_unit(k, r.kind))
        out.append(r if not others else replace(r, claimed_by=others))
    return out, tuple(claims)


def _harness_paths(folder: str | Path) -> list[Path]:
    root = Path(folder)
    if not root.is_dir():
        raise ProjectError(f"There is no folder {root}.")
    paths = sorted((p for p in root.glob("*.yml") if p.is_file()), key=lambda p: p.name)
    if not paths:
        raise ProjectError(f"There is no .yml file in {root}: give the folder of the harnesses.")
    return paths


def _read_view(path: Path) -> HarnessView:
    try:
        return snapshot(load_harness(path))
    except (OSError, ValueError) as exc:
        raise ProjectError(
            f"{path.name}: {exc} No connection list was made: fix or move the file."
        ) from exc


def load_views(
    folder: str | Path, read: Mapping[str, HarnessView] | None = None
) -> list[tuple[str, HarnessView]]:
    """Each `.yml` file of `folder` (not of its subfolders), by file name, with its view (read
    through the adapter with its sidecar). A folder without a `.yml` file, or a harness that
    cannot be read, is a `ProjectError`: a project view without one harness could miss a link.
    The project views (`read_project`, `hds.interfaces`) all read a folder with this. `read`:
    the views of the files of `folder` read just before with a config folder, by file name (the
    status table of the project report): such a file is not parsed again; its view is the same
    without the config (`_without_config`, R204)."""
    known = read or {}
    out = []
    for path in _harness_paths(folder):
        view = known.get(path.name)
        if view is not None and view.path == path:
            out.append((path.name, _without_config(view)))
        else:
            out.append((path.name, _read_view(path)))
    return out


def _without_config(view: HarnessView) -> HarnessView:
    """The view that `load_harness` gives for the files of `view` without a config folder: the
    same harness, YAML and sidecar, the config of no folder for its kind (`config_for`). The
    misread words depend on the config only by the own fields of the kind number, which are not
    judged in the sidecar (`hds.adapter.file_words`): when those differ, the words of the
    sidecar are found again (the harness is not parsed again)."""
    config = config_for(None, view.meta)
    words = view.yaml_words
    if _number_fields(config) != _number_fields(view.config) and view.path is not None:
        mine = tuple(w for w in words if w.file == view.path.name)  # of the .yml, as they were
        # the words of the sidecar alone: an empty harness text has none
        words = mine + file_words(view.path, "", view.meta_path, config.types)
    return snapshot(replace(view, config=config, yaml_words=words))


def _number_fields(config: Config) -> set[str]:
    """The own fields of a harness of the kind number (`hds.adapter.file_words`)."""
    types = config.types
    return {f.name for f in (types.harness_fields if types else ()) if f.number}


def readable_views(folder: str | Path) -> tuple[list[tuple[str, HarnessView]], list[str]]:
    """The views of the `.yml` files of `folder` that can be read, and the names of those that
    cannot (each with why: `W103.yml: ...`), for an output that still says what the others
    build (the boundary list, R170). A folder without a `.yml` file gives none of either."""
    root = Path(folder)
    views: list[tuple[str, HarnessView]] = []
    unread: list[str] = []
    for path in sorted((p for p in root.glob("*.yml") if p.is_file()), key=lambda p: p.name):
        try:
            views.append((path.name, snapshot(load_harness(path))))
        except (OSError, ValueError) as exc:
            unread.append(f"{path.name}: {exc}")
    return views, unread


class ViewCache:
    """`load_views` that keeps what it read: a harness is read again only when the text of its
    `.yml` file or of its sidecar changed, so the System tab of a big project reads again only
    the harness that was saved, not all of them (roadmap R55). It gives the views that
    `load_views` gives and raises as it does. A view depends on these two files only (no config
    folder)."""

    def __init__(self) -> None:
        self._last: dict[Path, tuple[tuple[bytes, bytes | None], HarnessView]] = {}

    @staticmethod
    def _texts(path: Path) -> tuple[bytes, bytes | None]:
        side = meta_path_for(path)
        try:
            meta = side.read_bytes()
        except FileNotFoundError:
            meta = None
        return path.read_bytes(), meta

    def load(
        self, folder: str | Path, between: Callable[[], object] | None = None
    ) -> list[tuple[str, HarnessView]]:
        """The views of `folder`; `between` is called before each harness (a reader in the
        background lets the window go first there, LAG3-01)."""
        out: list[tuple[str, HarnessView]] = []
        seen: dict[Path, tuple[tuple[bytes, bytes | None], HarnessView]] = {}
        for path in _harness_paths(folder):
            if between is not None:
                between()
            key = path.resolve()
            try:
                texts = self._texts(path)
            except OSError:
                texts = None
            hit = self._last.get(key)
            if texts is not None and hit is not None and hit[0] == texts:
                view = hit[1]
            else:
                view = _read_view(path)  # raises ProjectError as load_views does
            if texts is not None:
                seen[key] = (texts, view)
            out.append((path.name, view))
        self._last = seen  # a harness that went is forgotten
        return out


def connection_list(
    folder: str | Path,
    views: Sequence[tuple[str, HarnessView]],
    project: ProjectNets | None = None,
) -> ConnectionList:
    """The connection list of `views` (file name, view), the harnesses of `folder`. `project`:
    their nets when the caller has them already."""
    if project is None:
        project = ProjectNets(views)
    rows_of: dict[str, tuple[Sequence[BoxPinRow], Sequence[str]]] = {}
    for name, _view in views:
        give_way()  # a worker of the Workbench may let other work go first (V645-S-01)
        rows_of[name] = box_rows(project, name)
    return joined_list(folder, views, rows_of)


def joined_list(
    folder: str | Path,
    views: Sequence[tuple[str, HarnessView]],
    rows_of: Mapping[str, tuple[Sequence[BoxPinRow], Sequence[str]]],
) -> ConnectionList:
    """The connection list of `views` from the rows of each harness and the connectors that
    name no box connector (`box_rows`)."""
    rows: list[BoxPinRow] = []
    unchecked: list[str] = []
    for name, _view in views:
        mine, blind = rows_of[name]
        rows += mine
        unchecked += blind
    order = {name: n for n, (name, _) in enumerate(views)}
    rows.sort(
        key=lambda r: (
            natural_key(r.device),
            natural_key(r.box_connector),
            natural_key(r.pin),
            order[r.harness],
            natural_key(r.connector),
        )
    )
    rows, claims = _claims(rows)
    harnesses = tuple(name for name, _ in views)
    return ConnectionList(Path(folder), harnesses, tuple(rows), claims, tuple(unchecked))


def read_project(folder: str | Path) -> ConnectionList:
    """The connection list of the `.yml` files of `folder` (see the module). Reads only. A
    folder without a `.yml` file, or a harness that cannot be read, is a `ProjectError`: a
    list without one harness could miss a claim."""
    return connection_list(folder, load_views(folder))


# ---- writing ------------------------------------------------------------------------------------
def connection_list_ods(result: ConnectionList) -> bytes:
    """The `.ods` bytes: one sheet *Connections*; a box connector that the sidecar does not give
    reads `to fill in`. The same list always gives the same bytes."""
    rows = [(r.device, r.box_connector or TO_FILL, *r.cells()[2:]) for r in result.rows]
    title = f"Connection list of {result.folder.resolve().name}"
    return table_ods(title, "Connections", COLUMNS, rows, WIDTHS)


def write_connection_list(result: ConnectionList, path: str | Path) -> Path:
    """Write the list to `path`: `.tsv` (tab), `.csv` (comma) or `.ods`. Returns the path."""
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix not in SUFFIXES:
        raise ProjectError(f"{p.name}: write a .tsv, .csv or .ods file.")
    p.parent.mkdir(parents=True, exist_ok=True)
    if suffix == ".ods":
        atomic_write_bytes(p, connection_list_ods(result), backup=False)
    else:
        atomic_write(p, _delimited(result, "\t" if suffix == ".tsv" else ","), backup=False)
    return p


__all__ = [
    "COLUMNS",
    "BoxPinRow",
    "Claim",
    "ConnectionList",
    "ProjectError",
    "ChainCache",
    "NetsCache",
    "ProjectNets",
    "Reached",
    "connection_list",
    "connection_list_ods",
    "joined_list",
    "box_rows",
    "far_pins",
    "route_joints",
    "load_views",
    "pin_signal",
    "same_unit",
    "read_project",
    "readable_views",
    "write_connection_list",
]
