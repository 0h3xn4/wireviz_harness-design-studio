# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The near and the far end of a harness: the one statement that the 5.3 harness sheet of the
plan (`hds.ods.layout53`), the connection overview (`hds.overview`) and the rule `plan-ends`
use. The independent check of the plan (`hds.ods.verify53`) states the same rules again on its
own and imports nothing from here.

    sides = harness_sides(view)
    sides.near, sides.far        # connector IDs, natural order
    sides.conflicts              # where the wiring gives no clear split (may be empty)

**The rules.** Every connector that is not a splice or a joint is on the near or the far end.

- A wire between two connectors puts them on opposite ends.
- A solder joint whose pins are named as `Add solder joint…` names them (`IN1` … and `OUT` or
  `OUT1` …, without regard to case) is directional: the connectors wired to its inputs are on one
  end, the connectors wired to its outputs on the other. A wire from an output of one joint to an
  input of the next keeps the direction: the inputs of both are on the near end.
- A splice (WireViz `style: simple`), or a joint with other pin names, takes its direction from
  its wires: WireViz reads a connection set from left to right, so the connectors on the wires
  that end at the splice are its inputs and those on the wires that start there its outputs (a
  fan-out `J1 -> S1`, `S1 -> J2`, `S1 -> J3` puts J1 on one end, J2 and J3 on the other; which
  end is near, the walk below decides). The splices joined by
  wires between them are one. A splice whose wires all end there (or all start there) gives no
  direction: the connectors that it joins are on opposite ends, two by two (two connectors are
  a wire through it; with three or more, the split is not clear).
- The person decides: a connector with the sidecar `plan_side` (`near` or `far`) is on that
  end, whatever the wiring says.

**The walk.** The connectors and the two sides of each joint (and directional splice) are the
nodes; each rule above is an edge between two nodes that must be on opposite ends (the input side
and the output side of one joint too). The nodes are walked in breadth, each group of joined nodes
from its seeds: the input side of its first joint with IN/OUT pin names (natural order: its
connectors are near), then the connectors with a `plan_side` (they keep their end), else its first
connector (near). Neighbours are walked in natural order (a connector before the sides of a joint
of the same name). A group with no `plan_side` and no such joint (splices only give which
connectors are apart, not which end is near) is turned over when it has more connectors far than
near (all such groups together), so that a harness without named joints reads as before: the end
with more connectors is near.

**A split that cannot be made.** An edge whose two nodes end on the same end is a conflict (an
odd ring of connectors on a splice, a connector both on an input and on an output, two
`plan_side` that the wiring contradicts). The conflicts are grouped by their place (the joint or
splice, or the wire) with the connectors there; a place whose connectors all have a `plan_side`
is no conflict: the person decided."""

from __future__ import annotations

import re
from collections import defaultdict, deque
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from hds.meta import PLAN_SIDES
from hds.pin_rows import natural_key

if TYPE_CHECKING:
    from hds.meta import ConnectorMeta

NEAR, FAR = PLAN_SIDES  # the values of the sidecar `plan_side`
_IN = re.compile(r"^in[1-9][0-9]*$", re.IGNORECASE)
_OUT = re.compile(r"^out(?:[1-9][0-9]*)?$", re.IGNORECASE)
_INPUT, _OUTPUT = "\x00in", "\x00out"  # the two sides of a joint, after its ID


class SideConnector(Protocol):
    """What the rules read of a connector: `hds.adapter.ConnectorView` has it, and so has the
    light view of the document in the editor that the Harness tab arranges its blocks by."""

    @property
    def id(self) -> str: ...
    @property
    def is_splice(self) -> bool: ...  # `style: simple`, or a joint
    @property
    def is_joint(self) -> bool: ...
    @property
    def pins(self) -> Sequence[str]: ...
    @property
    def meta(self) -> ConnectorMeta: ...


class SideWire(Protocol):
    """What the rules read of a wire (`hds.adapter.WireView` has it)."""

    @property
    def id(self) -> str: ...
    @property
    def from_connector(self) -> str | None: ...
    @property
    def from_pin(self) -> str | None: ...
    @property
    def to_connector(self) -> str | None: ...
    @property
    def to_pin(self) -> str | None: ...


class SideSource(Protocol):
    """A harness as the rules read it (`hds.adapter.HarnessView` is one)."""

    def connectors(self) -> Sequence[SideConnector]: ...
    def wires(self) -> Sequence[SideWire]: ...


@dataclass(frozen=True)
class Conflict:
    """Where the wiring gives no clear split: the joint, splice or wire (`place`) and the
    connectors wired there that have no `plan_side` (`open`) and all of them (`connectors`)."""

    place: str
    connectors: tuple[str, ...]
    open: tuple[str, ...]

    @property
    def text(self) -> str:
        """`SJ1 (EX_A, EX_B, EX_C)`."""
        return f"{self.place} ({', '.join(self.connectors)})"


@dataclass(frozen=True)
class HarnessSides:
    near: tuple[str, ...]
    far: tuple[str, ...]
    conflicts: tuple[Conflict, ...]
    chosen: frozenset[str]  # the connectors whose end the sidecar `plan_side` gives

    def side_of(self, cid: str) -> str | None:
        return NEAR if cid in self.near else FAR if cid in self.far else None


def joint_pins(c: SideConnector) -> dict[str, str] | None:
    """Pin -> `in` or `out` for a joint whose pins are all named `IN<n>` and `OUT`/`OUT<n>`
    (at least one of each, any case); None for any other connector."""
    if not c.is_joint:
        return None
    out = {p: "in" if _IN.match(p) else "out" if _OUT.match(p) else "" for p in c.pins}
    if "" in out.values() or set(out.values()) != {"in", "out"}:
        return None
    return out


def _node_key(node: str) -> tuple[object, int]:
    name, _, side = node.partition("\x00")
    return (natural_key(name), 0 if not side else 1 if side == "in" else 2)


def _splice_roots(plain: set[str], wires: Iterable[SideWire]) -> dict[str, str]:
    """Splice -> the splice that names it: the splices joined by wires between them are one
    splice, named by the first of them (natural order)."""
    parent = {x: x for x in plain}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for w in wires:
        a, b = str(w.from_connector), str(w.to_connector)
        if a in plain and b in plain:
            ra, rb = sorted((find(a), find(b)), key=natural_key)
            parent[rb] = ra
    return {x: find(x) for x in plain}


class _Graph:
    """The nodes, the edges (pairs that must be on opposite ends) and the place of each edge."""

    def __init__(self, view: SideSource) -> None:
        cons = view.connectors()
        self.connectors = sorted(
            (c.id for c in cons if not c.is_splice), key=lambda x: _node_key(x)
        )
        self.directional = {c.id: p for c in cons if (p := joint_pins(c)) is not None}
        plain = {c.id for c in cons if c.is_splice and c.id not in self.directional}
        self.edges: list[tuple[str, str, str]] = []
        self.at: dict[str, set[str]] = defaultdict(set)  # place -> the connectors wired there
        self.terminals: set[str] = set()  # the input and output sides of joints and splices
        for j in sorted(self.directional, key=natural_key):
            self._sides_apart(j)
        wires = [w for w in view.wires() if w.from_connector and w.to_connector]
        root = _splice_roots(plain, wires)
        attached: dict[str, list[tuple[str, str]]] = defaultdict(list)
        for w in wires:
            ends = [(str(w.from_connector), w.from_pin), (str(w.to_connector), w.to_pin)]
            nodes = [self.node(cid, pin) for cid, pin in ends]
            x, y = nodes
            if x is not None and y is not None:
                if x != y:
                    place = next((c for c, _ in ends if c in self.directional), w.id)
                    self.edges.append((x, y, place))
                    self._note(place, (x, y))
                continue
            # WireViz reads a connection set from left to right: the other end of a wire that
            # ends at the splice is an input of it, of a wire that starts there an output
            for (cid, _pin), other, way in ((ends[0], y, "out"), (ends[1], x, "in")):
                if cid in plain and other is not None and (other, way) not in attached[root[cid]]:
                    attached[root[cid]].append((other, way))
        self._splice_edges(attached)
        self.links: dict[str, set[str]] = defaultdict(set)
        for x, y, _ in self.edges:
            self.links[x].add(y)
            self.links[y].add(x)

    def _sides_apart(self, name: str) -> None:
        self.terminals |= {name + _INPUT, name + _OUTPUT}
        self.edges.append((name + _INPUT, name + _OUTPUT, name))

    def _splice_edges(self, attached: dict[str, list[tuple[str, str]]]) -> None:
        """A splice with inputs and outputs is directional, as a joint; on a splice whose wires
        all end there (or all start there), every two nodes are on opposite ends."""
        for name in sorted(attached, key=natural_key):
            ins = sorted({x for x, way in attached[name] if way == "in"}, key=_node_key)
            outs = sorted({x for x, way in attached[name] if way == "out"}, key=_node_key)
            self._note(name, (*ins, *outs))
            if ins and outs:
                self._sides_apart(name)
                self.edges += [(x, name + _INPUT, name) for x in ins]
                self.edges += [(x, name + _OUTPUT, name) for x in outs]
                continue
            group = ins or outs
            for i, x in enumerate(group):
                for y in group[i + 1 :]:
                    self.edges.append((x, y, name))

    def node(self, cid: str, pin: str | None) -> str | None:
        """The node of a wire end: the connector, the side of a directional joint, or None for
        a splice (or a joint end without a pin)."""
        if cid in self.directional:
            side = self.directional[cid].get(str(pin)) if pin is not None else None
            return None if side is None else cid + (_INPUT if side == "in" else _OUTPUT)
        return cid if cid in self.connectors else None

    def _note(self, place: str, nodes: Iterable[str]) -> None:
        self.at[place].update(n for n in nodes if "\x00" not in n)


def harness_sides(view: SideSource) -> HarnessSides:
    """The near and the far end of the harness `view` (see the module text)."""
    g = _Graph(view)
    by_id = {c.id: c for c in view.connectors()}
    chosen = {
        cid: (0 if by_id[cid].meta.plan_side == NEAR else 1)
        for cid in g.connectors
        if by_id[cid].meta.plan_side in PLAN_SIDES
    }
    nodes = sorted({*g.connectors, *g.terminals}, key=_node_key)
    side: dict[str, int] = {}
    free: list[list[str]] = []  # the groups with no plan_side and no joint
    for start in nodes:
        if start in side:
            continue
        group = _group(start, g.links)
        seeds = [n for n in group if n in chosen]
        joints = [n for n in group if n.endswith(_INPUT) and n[: -len(_INPUT)] in g.directional]
        # the input side of the first joint first (its connectors near), then the connectors
        # that the person put on an end: they keep it, and the wiring decides the others
        starts = [(joints[0], 1)] if joints else []
        starts += [(n, chosen[n]) for n in seeds]
        if not starts:
            starts = [(group[0], 0)]
            free.append(group)
        _walk(starts, g.links, side)
    cons = [n for grp in free for n in grp if "\x00" not in n]
    if sum(side[c] for c in cons) * 2 > len(cons):  # more far than near: turn them over
        for c in (n for grp in free for n in grp):
            side[c] = 1 - side[c]
    near = tuple(c for c in g.connectors if side[c] == 0)
    far = tuple(c for c in g.connectors if side[c] == 1)
    return HarnessSides(near, far, _conflicts(g, side, set(chosen)), frozenset(chosen))


def _group(start: str, links: dict[str, set[str]]) -> list[str]:
    """The nodes joined to `start`, in natural order."""
    seen = {start}
    queue = deque([start])
    while queue:
        for nxt in links[queue.popleft()]:
            if nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    return sorted(seen, key=_node_key)


def _walk(starts: list[tuple[str, int]], links: dict[str, set[str]], side: dict[str, int]) -> None:
    queue: deque[str] = deque()
    for n, s in starts:
        side[n] = s
        queue.append(n)
    while queue:
        here = queue.popleft()
        for nxt in sorted(links[here], key=_node_key):
            if nxt not in side:
                side[nxt] = 1 - side[here]
                queue.append(nxt)


def _conflicts(g: _Graph, side: dict[str, int], chosen: set[str]) -> tuple[Conflict, ...]:
    places: list[str] = []
    for x, y, place in g.edges:
        if side[x] == side[y] and place not in places:
            places.append(place)
    out = []
    for place in sorted(places, key=natural_key):
        cons = tuple(sorted(g.at.get(place, set()), key=natural_key))
        opened = tuple(c for c in cons if c not in chosen)
        if opened or not cons:
            out.append(Conflict(place, cons, opened))
    return tuple(out)


__all__ = [
    "FAR",
    "NEAR",
    "PLAN_SIDES",
    "Conflict",
    "HarnessSides",
    "SideConnector",
    "SideSource",
    "SideWire",
    "harness_sides",
    "joint_pins",
]
