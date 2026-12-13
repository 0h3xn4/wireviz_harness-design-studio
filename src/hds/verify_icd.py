# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Verify a harness against an ICD wire list (`harness-design-studio verify --against`).

The ICD (interface control document) is a from/to pin list: a `.csv`, `.tsv`, `.xlsx` or `.ods`
table read with the reader of the wire import (`hds.wires_io.read_wires`), or a KiCad netlist
(`.net`) of the interconnect schematic, read with the netlist reader of the library
(`hds.library.read_kicad_netlist`). The harness is read through `hds.adapter`, so a wire that the
`.yml` writes in two connection sets is one wire (the lesson of AUD-01). The ICD is an input of
this one check: it is read, compared and dropped. Nothing is stored, and the `.yml` and the
sidecar are not written (roadmap R3, decision D-R3).

Both sides become nets: the connector pins that the wires (the rows, the nets of the netlist) join,
also through a splice. All pins of a splice or a joint are one node, and so is an end that names a
splice alone (`S1`). A net of the ICD that the harness has with the same pins matches. Every
other net is in one of these findings:

- `missing`: the ICD joins pins that the harness joins to no other pin.
- `extra`: the harness joins pins that the ICD does not join.
- `crossed`: the harness joins the pins of nets of the ICD in other groups, with no pin more or
  less (J1:3 to J2:4 and J1:4 to J2:3 for J1:3 to J2:3 and J1:4 to J2:4).
- `miswired`: any other mix (a pin wired to the wrong pin, a net split in two or two nets joined).
- `duplicated`: a matched net with more wires between two pins than the rows of the ICD list.
  Fewer wires than rows is `missing`. A netlist gives no wire count, so it is not counted.
- `signal`: a signal name of the ICD (the `Signal` / `Wire label` cell, the name of a net of the
  netlist) that the harness does not give the matched net (as a wire label or as the pin label of
  one of its pins), and a `From signal` or `To signal` cell that is not the pin label.

With a reviewed `naming.json` in the config folder, the signal names of the ICD are renamed with
its `signal_map` (team name -> project name) first, as the wire import does. The other columns of
a wire list (cable, colour, gauge, length, part, note) are not compared."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from hds.adapter import HarnessView, snapshot
from hds.config import KicadSettings, signal_map
from hds.library import net_function as _net_function
from hds.library import read_kicad_netlist
from hds.wires_io import WireRow, read_wires
from hds.yaml_writer import _designator

# (connector, pin) for a connector pin; (connector, None) for a splice (all its pins are one node)
End = tuple[str, "str | None"]
Pin = tuple[str, str]

KINDS = ("missing", "crossed", "miswired", "extra", "duplicated", "signal")
_MAX_NAMED = 6  # the wires or rows that one finding names; more are counted


class IcdError(ValueError):
    """The ICD cannot be read or holds rows that cannot be read. The message says why."""


@dataclass(frozen=True)
class Link:
    """One row of the ICD, one net of a netlist (`direct=False`) or one wire of the harness."""

    a: End | None
    b: End | None
    source: str  # "row 4", "net /CAN_H", "W1:2"
    signals: tuple[str, ...] = ()  # the names that count as its signal; the first is shown
    direct: bool = True  # a wire or row between its two ends (counted for `duplicated`)
    order: int = 0


@dataclass(frozen=True)
class PinSignal:
    """A `From signal` or `To signal` cell of the ICD: the pin label that `pin` must have."""

    pin: Pin
    value: str
    source: str  # "row 4"
    column: str  # "From signal"


@dataclass(frozen=True)
class Icd:
    """What the ICD says: its links, the pins it names without a link (an open end, a pin that
    no net reaches) and its pin signal cells."""

    name: str
    links: tuple[Link, ...]
    pin_signals: tuple[PinSignal, ...] = ()


@dataclass(frozen=True)
class Finding:
    kind: str  # one of KINDS
    message: str
    icd: tuple[str, ...] = ()  # the rows (or nets) of the ICD that it is about
    harness: tuple[str, ...] = ()  # the wires of the harness that it is about
    order: tuple[int, int] = (0, 0)

    def to_dict(self) -> dict[str, object]:
        return {
            "kind": self.kind,
            "message": self.message,
            "icd": list(self.icd),
            "harness": list(self.harness),
        }


@dataclass(frozen=True)
class Verification:
    harness: str
    icd: str
    connections: int  # the nets of the ICD that join two or more pins
    findings: tuple[Finding, ...]
    renamed: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        return not self.findings

    def counts(self) -> dict[str, int]:
        n = Counter(f.kind for f in self.findings)
        return {k: n[k] for k in KINDS if n[k]}

    def to_text(self) -> str:
        lines = [f"renamed: {r}" for r in self.renamed]
        head = f"{self.harness} against {self.icd}"
        if self.ok:
            lines.append(f"{head}: the harness matches the ICD ({_count(self.connections)}).")
            return "\n".join(lines)
        n = len(self.findings)
        counts = ", ".join(f"{v} {k}" for k, v in self.counts().items())
        lines.append(
            f"{head}: {n} difference{'' if n == 1 else 's'} ({counts}) in "
            f"{_count(self.connections)} of the ICD"
        )
        lines += [f"  {f.kind}: {f.message}" for f in self.findings]
        return "\n".join(lines)

    def to_dict(self) -> dict[str, object]:
        return {
            "harness": self.harness,
            "icd": self.icd,
            "match": self.ok,
            "connections": self.connections,
            "counts": self.counts(),
            "findings": [f.to_dict() for f in self.findings],
            "renamed": list(self.renamed),
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, ensure_ascii=False)


def _count(n: int) -> str:
    return f"{n} connection{'' if n == 1 else 's'}"


# ---- names ---------------------------------------------------------------------------------------
def normal_names(view: HarnessView) -> dict[str, str]:
    """The name of each connector in the normal form of `hds.yaml_writer`: a part that WireViz
    made from a template (`__F_1` for the first `F.`) is `F1`, as the Workbench and the wire
    export name it; every other name stays. Also maps the normal name to itself."""
    harness = view.harness
    out: dict[str, str] = {}
    given: set[str] = set()
    for name in harness.connectors:
        new = _designator(
            name, lambda n: n in harness.connectors or n in harness.cables or n in given
        )
        given.add(new)
        out[name] = new
    out.update({new: new for new in given})
    return out


def _splices(view: HarnessView, names: Mapping[str, str]) -> set[str]:
    return {names.get(c.id, c.id) for c in view.connectors() if c.is_splice}


# ---- reading the ICD ----------------------------------------------------------------------------
def _icd_end(text: str | None, splices: set[str], names: Mapping[str, str]) -> End | None:
    """An end of a row: `connector:pin`, or a splice named alone. Raises `IcdError`."""
    t = (text or "").strip()
    if not t:
        return None
    cid, sep, pin = t.partition(":")
    cid, pin = cid.strip(), pin.strip()
    if not cid or (sep and not pin):
        raise IcdError(f"'{t}' is not connector:pin (such as J1:3) or a splice name.")
    cid = names.get(cid, cid)
    if cid in splices:
        return cid, None
    if not sep:
        if cid in names:
            raise IcdError(f"'{t}': write connector:pin, such as {cid}:1.")
        return cid, None  # a splice of the ICD that the harness does not have
    return cid, pin


def icd_from_rows(name: str, rows: Sequence[WireRow], view: HarnessView) -> Icd:
    """The ICD of the rows of a wire list. A row with one end names a pin that is joined to
    nothing. Raises `IcdError` with every row that cannot be read."""
    names = normal_names(view)
    splices = _splices(view, names)
    links: list[Link] = []
    pin_signals: list[PinSignal] = []
    problems: list[str] = []
    for n, row in enumerate(rows):
        where = f"row {row.line}" if row.line else f"row {n + 1}"
        try:
            a = _icd_end(row.from_end, splices, names)
            b = _icd_end(row.to_end, splices, names)
        except IcdError as exc:
            problems.append(f"{where}: {exc}")
            continue
        if a is None and b is None:
            problems.append(f"{where}: give From or To (connector:pin).")
            continue
        signal = (row.signal or "").strip()
        links.append(Link(a, b, where, (signal,) if signal else (), order=n))
        for end, cell, column in ((a, row.from_signal, "From"), (b, row.to_signal, "To")):
            value = (cell or "").strip()
            if value and end is not None and end[1] is not None:
                pin_signals.append(PinSignal((end[0], end[1]), value, where, f"{column} signal"))
    if problems:
        raise IcdError(f"{name}: " + " ".join(problems))
    if not links:
        raise IcdError(f"{name}: the list holds no row.")
    return Icd(name, tuple(links), tuple(pin_signals))


def icd_from_netlist(path: Path, view: HarnessView, settings: KicadSettings) -> Icd:
    """The ICD of a KiCad netlist: each net joins the pins of the connector parts on it (the
    reference designator is the connector name of the harness). A pin on no net, or alone on its
    net, is joined to nothing. The name of a net (with or without its sheet path) is its signal;
    a name that KiCad made (`Net-(...)`) is none."""
    board = read_kicad_netlist(path, settings)
    names = normal_names(view)
    splices = _splices(view, names)
    nets: dict[str, list[End]] = {}
    links: list[Link] = []
    for c in board.connectors:
        ref = names.get(c.ref, c.ref)
        for p in c.pins:
            end: End = (ref, None) if ref in splices else (ref, p.num)
            if p.net is None:
                links.append(Link(end, None, f"{c.ref}:{p.num}", direct=False))
            else:
                nets.setdefault(p.net, []).append(end)
    for net, ends in sorted(nets.items()):
        function = _net_function(net)
        signals = tuple(dict.fromkeys(s for s in (function, net) if s)) if function else ()
        first = ends[0]
        links += [Link(first, e, f"net {net}", signals, direct=False) for e in ends[1:]]
        if len(ends) == 1:
            links.append(Link(first, None, f"net {net}", signals, direct=False))
    if not links:
        raise IcdError(f"{path.name}: the netlist has no connector part.")
    numbered = (Link(k.a, k.b, k.source, k.signals, k.direct, n) for n, k in enumerate(links))
    return Icd(path.name, tuple(numbered))


def read_icd(path: str | Path, view: HarnessView, settings: KicadSettings | None = None) -> Icd:
    """The ICD of a `.csv`, `.tsv`, `.txt`, `.xlsx`, `.xlsm` or `.ods` wire list or of a KiCad
    `.net` netlist. Raises `IcdError` (or `WiresError`, `KicadError`: all are `ValueError`)."""
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"There is no ICD file {p}.")
    if p.suffix.lower() == ".net":
        return icd_from_netlist(p, view, settings or KicadSettings())
    return icd_from_rows(p.name, read_wires(p), view)


def rename(icd: Icd, names: Mapping[str, str]) -> tuple[Icd, list[str]]:
    """The ICD with each signal name that is a team name of `names` set to its project name, and
    one line for each rename (`row 3: signal TX_A -> UART1_TX`)."""
    if not names:
        return icd, []
    lines: list[str] = []
    links = []
    for k in icd.links:
        new = tuple(names.get(s, s) for s in k.signals)
        if new and new[0] != k.signals[0]:
            lines.append(f"{k.source}: signal {k.signals[0]} -> {new[0]}")
        links.append(Link(k.a, k.b, k.source, new, k.direct, k.order))
    return Icd(icd.name, tuple(links), icd.pin_signals), list(dict.fromkeys(lines))


# ---- nets ---------------------------------------------------------------------------------------
@dataclass
class Net:
    """The connector pins that links join (also through a splice) and those links."""

    pins: list[Pin] = field(default_factory=list)  # the connector pins, in order of first use
    links: list[Link] = field(default_factory=list)

    @property
    def key(self) -> frozenset[Pin]:
        return frozenset(self.pins)


def nets(links: Iterable[Link]) -> list[Net]:
    """The nets of `links`: the groups of connector pins that they join, through splices."""
    parent: dict[End, End] = {}

    def find(x: End) -> End:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    links = list(links)
    for k in links:
        for e in (k.a, k.b):
            if e is not None and e not in parent:
                parent[e] = e
        if k.a is not None and k.b is not None:
            ra, rb = find(k.a), find(k.b)
            if ra != rb:
                parent[rb] = ra
    groups: dict[End, Net] = {}
    for node in parent:  # in order of first use
        net = groups.setdefault(find(node), Net())
        if node[1] is not None:
            net.pins.append((node[0], node[1]))
    for k in links:
        end = k.a if k.a is not None else k.b
        assert end is not None
        groups[find(end)].links.append(k)
    return [n for n in groups.values() if n.pins]


def harness_links(view: HarnessView) -> list[Link]:
    """One link for each wire (and each connected shield) of the harness, a splice as one node,
    each connector by its normal name (`normal_names`)."""
    names = normal_names(view)
    splices = _splices(view, names)

    def end(cid: str | None, pin: str | None) -> End | None:
        if cid is None:
            return None
        cid = names.get(cid, cid)
        return (cid, None) if cid in splices or pin is None else (cid, pin)

    out = []
    for n, w in enumerate(view.wires()):
        a, b = end(w.from_connector, w.from_pin), end(w.to_connector, w.to_pin)
        if a is None and b is None:
            continue
        out.append(Link(a, b, w.id, (w.label,) if w.label else (), order=n))
    return out


# ---- the comparison -----------------------------------------------------------------------------
def _pin_text(p: Pin) -> str:
    return f"{p[0]}:{p[1]}"


def _join_text(pins: Sequence[Pin]) -> str:
    texts = [_pin_text(p) for p in pins]
    if len(texts) == 2:
        return f"{texts[0]} to {texts[1]}"
    return ", ".join(texts[:-1]) + f" and {texts[-1]}" if len(texts) > 2 else texts[0]


def _names(sources: Sequence[str]) -> str:
    """`row 2`, `rows 2, 6`, `W1:1, W4:1`; past `_MAX_NAMED`, the rest is counted."""
    unique = list(dict.fromkeys(sources))
    rows = len(unique) > 1 and all(s.startswith("row ") for s in unique)
    shown = [s[4:] for s in unique] if rows else unique
    text = ", ".join(shown[:_MAX_NAMED])
    if len(shown) > _MAX_NAMED:
        text += f" and {len(shown) - _MAX_NAMED} more"
    return f"rows {text}" if rows else text


def _sources(net: Net) -> tuple[str, ...]:
    return tuple(dict.fromkeys(k.source for k in net.links))


def _net_text(net: Net) -> str:
    return f"{_join_text(net.pins)} ({_names(_sources(net))})"


def _first(net: Net) -> int:
    return min((k.order for k in net.links), default=0)


class _Compare:
    def __init__(self, view: HarnessView, icd: Icd) -> None:
        self.view = snapshot(view)
        self.icd = icd
        names = normal_names(self.view)
        self.pins_of = {names.get(c.id, c.id): set(c.pins) for c in self.view.connectors()}
        self.labels = {names.get(c.id, c.id): c.signals for c in self.view.connectors()}
        self.icd_nets = nets(icd.links)
        self.h_nets = nets(harness_links(self.view))
        self.findings: list[Finding] = []

    def _add(
        self,
        kind: str,
        message: str,
        icd: Sequence[Net] = (),
        harness: Sequence[Net] = (),
        icd_sources: Sequence[str] | None = None,
        wires: Sequence[str] | None = None,
    ) -> None:
        i_src = tuple(icd_sources) if icd_sources is not None else _all(icd)
        h_src = tuple(wires) if wires is not None else _all(harness)
        order = (
            min((_first(n) for n in icd), default=1 << 30),
            min((_first(n) for n in harness), default=1 << 30),
        )
        self.findings.append(Finding(kind, message, i_src, h_src, order))

    def _pin_note(self, p: Pin) -> str | None:
        cid, pin = p
        if cid not in self.pins_of:
            return f"the harness has no connector {cid}"
        if pin not in self.pins_of[cid]:
            return f"{cid} has no pin {pin}"
        return None

    def run(self) -> Verification:
        icd_multi = [n for n in self.icd_nets if len(n.pins) > 1]
        h_multi = [n for n in self.h_nets if len(n.pins) > 1]
        h_by_key = {n.key: n for n in h_multi}
        matched: list[tuple[Net, Net]] = []
        open_icd: list[Net] = []
        for n in icd_multi:
            h = h_by_key.get(n.key)
            if h is None:
                open_icd.append(n)
            else:
                matched.append((n, h))
        taken = {id(h) for _, h in matched}
        open_h = [h for h in h_multi if id(h) not in taken]
        self._differences(open_icd, open_h)
        for n, h in matched:
            self._wire_counts(n, h)
            self._signals(n, h)
        self._pin_signals()
        kinds = {k: i for i, k in enumerate(KINDS)}
        found = sorted(self.findings, key=lambda f: (kinds[f.kind], f.order))
        name = self.view.path.name if self.view.path is not None else self.view.name
        return Verification(name, self.icd.name, len(icd_multi), tuple(found))

    def _differences(self, open_icd: list[Net], open_h: list[Net]) -> None:
        """Group the nets that do not match by the pins they share, and name each group."""
        nets = [*open_icd, *open_h]
        parent = list(range(len(nets)))

        def find(i: int) -> int:
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        h_of = {p: len(open_icd) + i for i, h in enumerate(open_h) for p in h.pins}
        for i, n in enumerate(open_icd):
            for p in n.pins:
                if p in h_of:
                    parent[find(h_of[p])] = find(i)
        groups: dict[int, tuple[list[Net], list[Net]]] = {}
        for i, n in enumerate(nets):
            group = groups.setdefault(find(i), ([], []))
            group[0 if i < len(open_icd) else 1].append(n)
        for icd_nets, h_nets in groups.values():
            self._group(icd_nets, h_nets)

    def _group(self, icd_nets: list[Net], h_nets: list[Net]) -> None:
        if not h_nets:
            (n,) = icd_nets
            notes = [x for x in (self._pin_note(p) for p in n.pins) if x]
            tail = f"; {'; '.join(notes)}" if notes else ""
            self._add(
                "missing",
                f"{_net_text(n)}: the harness does not join these pins{tail}.",
                icd=icd_nets,
            )
            return
        if not icd_nets:
            (h,) = h_nets
            self._add("extra", f"{_net_text(h)} is not in the ICD.", harness=h_nets)
            return
        icd_pins = {p for n in icd_nets for p in n.pins}
        h_pins = {p for h in h_nets for p in h.pins}
        icd_text = " and ".join(_net_text(n) for n in icd_nets)
        h_text = " and ".join(_net_text(h) for h in h_nets)
        if icd_pins == h_pins and len(icd_nets) == len(h_nets):
            self._add(
                "crossed",
                f"the ICD joins {icd_text}, but the harness joins {h_text}.",
                icd_nets,
                h_nets,
            )
            return
        notes = [
            f"{_pin_text(p)} is not joined to another pin"
            if self._pin_note(p) is None
            else str(self._pin_note(p))
            for n in icd_nets
            for p in n.pins
            if p not in h_pins
        ]
        notes += [f"the ICD does not join {_pin_text(p)}" for p in sorted(h_pins - icd_pins)]
        tail = f"; {'; '.join(notes)}" if notes else ""
        self._add(
            "miswired",
            f"the ICD joins {icd_text}, but the harness joins {h_text}{tail}.",
            icd_nets,
            h_nets,
        )

    def _wire_counts(self, n: Net, h: Net) -> None:
        """More (or fewer) wires between two pins of a matched net than the ICD rows list."""
        icd_edges = _edges(n.links)
        if icd_edges is None:  # a netlist: no wire count
            return
        h_edges = _edges(h.links) or {}
        for pair in dict.fromkeys([*icd_edges, *h_edges]):
            rows, wires = icd_edges.get(pair, []), h_edges.get(pair, [])
            if not rows or not wires or len(rows) == len(wires):
                continue
            pins = sorted(pair, key=lambda p: n.pins.index(p))
            text = _join_text(pins)
            kind = "duplicated" if len(wires) > len(rows) else "missing"
            self._add(
                kind,
                f"{text}: the harness has {_wires(len(wires))} ({_names(wires)}), the ICD lists "
                f"{_wires(len(rows))} ({_names(rows)}).",
                [n],
                [h],
                icd_sources=rows,
                wires=wires,
            )

    def _signals(self, n: Net, h: Net) -> None:
        names = {s for k in h.links for s in k.signals}
        for p in h.pins:
            label = self.labels.get(p[0], {}).get(p[1])
            if label:
                names.add(label)
        wanted: dict[str, list[Link]] = {}
        for k in n.links:
            if k.signals and not names.intersection(k.signals):
                wanted.setdefault(k.signals[0], []).append(k)
        for signal, links in wanted.items():
            given = ", ".join(sorted(names)) if names else "no signal"
            rows = [k.source for k in links]
            self._add(
                "signal",
                f"{_join_text(n.pins)}: the ICD names {signal} ({_names(rows)}), the harness "
                f"names {given}.",
                [n],
                [h],
                icd_sources=rows,
            )

    def _pin_signals(self) -> None:
        for s in self.icd.pin_signals:
            if self._pin_note(s.pin) is not None:
                continue  # the pin is not in the harness: its net is a finding already
            label = self.labels.get(s.pin[0], {}).get(s.pin[1])
            if label == s.value:
                continue
            has = f"the pin label {label}" if label else "no pin label"
            line = int(s.source.split()[-1]) if s.source.split()[-1].isdigit() else 0
            self.findings.append(
                Finding(
                    "signal",
                    f"{_pin_text(s.pin)}: the {s.column} of {s.source} is {s.value}, the harness "
                    f"has {has}.",
                    (s.source,),
                    (),
                    (line, 1 << 30),
                )
            )


def _all(nets: Sequence[Net]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(s for n in nets for s in _sources(n)))


def _wires(n: int) -> str:
    return f"{n} wire{'' if n == 1 else 's'}"


def _edges(links: Sequence[Link]) -> dict[frozenset[Pin], list[str]] | None:
    """The sources of the direct links between two connector pins, by pair; None when a link of
    the net is not direct (a net of a netlist)."""
    out: dict[frozenset[Pin], list[str]] = {}
    for k in links:
        if not k.direct:
            return None
        if k.a is None or k.b is None or k.a[1] is None or k.b[1] is None or k.a == k.b:
            continue
        pair = frozenset({(k.a[0], k.a[1]), (k.b[0], k.b[1])})
        out.setdefault(pair, []).append(k.source)
    return out


def compare(view: HarnessView, icd: Icd) -> Verification:
    """Compare the harness of `view` with `icd` (see the module). Reads only."""
    return _Compare(view, icd).run()


def verify(
    view: HarnessView, icd_path: str | Path, settings: KicadSettings | None = None
) -> Verification:
    """Read the ICD file, rename its signals with the signal map of the config of `view`, and
    compare. Writes nothing."""
    icd, renamed = rename(read_icd(icd_path, view, settings), signal_map(view.config))
    result = compare(view, icd)
    return Verification(
        result.harness, result.icd, result.connections, result.findings, tuple(renamed)
    )


__all__ = [
    "KINDS",
    "Finding",
    "Icd",
    "IcdError",
    "Link",
    "Net",
    "PinSignal",
    "Verification",
    "compare",
    "harness_links",
    "icd_from_netlist",
    "icd_from_rows",
    "nets",
    "normal_names",
    "read_icd",
    "rename",
    "verify",
]
