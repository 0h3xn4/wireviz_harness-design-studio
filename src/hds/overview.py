# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The connection overview of one harness (roadmap R102): the second exception of CLAUDE.md
rule 1. The Workbench draws it (View > Connection overview) and `hds.overview_pdf` writes it as
a PDF page; this module holds the model and its places and imports no Qt.

    ov = overview(view)             # the nodes and the grouped lines, from the harness view
    lay = layout(ov, faces=False)   # where each box, joint, line and label sits

**What it shows.** One node per connector (a box) and per splice or solder joint (a circle: all
its pins are one node, as the rules and the plan see it). The wires between the same two nodes
are grouped by signal into one line with a count, `7 x VBUS`; the wires without a signal of
such a pair are one line `2 x (no signal)`. A box carries the connector label of the plan
(R100, `hds.ods.connector_label`: `MPN [Harness:Device:Connector]` by default) and the item
number of its part (the row of *used Connectors* of the 5.3 harness sheet,
`hds.ods.item_numbers`). It never shows a single wire, a pin-to-wire routing, the BOM or the
WireViz drawing: those stay WireViz's.

**The signal of a wire** is the pin label (WireViz `pinlabels`) of its end on a connector that
is not a splice, the from end first, else the label of a splice end, else none. **Its colour
group** is that of the pin face view (`hds.pin_face.group_of`): the stated role of the pin
(sidecar), else the signal name. The groups only colour the picture; `slots` gives each group
its place in a palette, in the order of first appearance (lines first, then the pins of the
faces), so a group has the same colour on a line and on a pin face.

**The layout is deterministic**: the near end of the harness left and the far end right (the
two ends of the 5.3 harness sheet, with the inputs and the outputs of a solder joint on opposite
ends: `sides`), the joints in a middle column ordered
by the mean place of the boxes they reach, the lines at right angles in channels between the
columns, each with its label `7 x VBUS` beside the box it leaves (or enters, for a line from a
joint). A line from the near end to the far end that would cross a joint goes round below the
joints. The same harness always gives the same places."""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from hds.block_outputs import text_width as _paper_width
from hds.pin_face import Face, Group, default_side, face_places, group_of, insert_of
from hds.pin_rows import RowLayout, natural_key

if TYPE_CHECKING:
    from hds.adapter import ConnectorView, HarnessView, WireView

NEAR, MIDDLE, FAR = "near", "middle", "far"
# The widths come from the font of the PDF (Pillow); the font of the Workbench runs up to a tenth
# wider, so the places leave that much room.
TEXT_SLACK = 1.1


def text_width(text: str, size: float) -> float:
    """The room for `text` at `size`, in the units of the drawing (see TEXT_SLACK)."""
    return _paper_width(text, size) * TEXT_SLACK


NO_SIGNAL = "(no signal)"
GROUP_TEXT = "{count} x {signal}"

# ---- sizes, in the units of the drawing (a pixel at 100 %) ------------------------------------
LABEL_SIZE = 12.0  # the connector label on a box
ID_SIZE = 13.0  # the connector name on a box (bold)
LINE_SIZE = 11.0  # the label of a line
ITEM_SIZE = 11.0  # the item number in its circle
FACE_SIZE = 10.0  # the title of a pin face
BOX_PAD = 10.0
BOX_MIN_W = 150.0
HEAD_H = 46.0  # the two text lines of a box
PORT_GAP = 26.0  # between the lines that leave one side of a box
JOINT_GAP = 14.0  # between the lines that leave one side of a joint
JOINT_MIN_R = 12.0
JOINT_HEAD = 18.0  # the name of a joint above its circle
NODE_GAP = 30.0  # between two nodes of a column
LABEL_PAD = 10.0  # between a box and the label of a line
CHANNEL_GAP = 12.0  # between two vertical runs in one gap
GAP_MIN = 60.0
MARGIN = 24.0
ITEM_R = 9.0  # the circle of the item number
PITCH = 16.0  # between two pins of a face
FACE_GAP = 24.0  # between a box and its pin face
FACE_HEAD = 30.0  # the two title lines of a face


@dataclass(frozen=True)
class Node:
    """A connector (a box) or a splice or solder joint (`joint`: a circle). `side` is `near`,
    `middle` (the joints) or `far`; `label` the connector label of the plan ("" for none);
    `item` the item number of its part (None for none); `rows` the face rows of the sidecar."""

    id: str
    joint: bool
    side: str
    label: str
    item: int | None
    subtype: str | None
    rows: RowLayout | None
    pins: tuple[str, ...]


@dataclass(frozen=True)
class WireGroup:
    """The wires between the nodes `a` and `b` (a is the left one; a == b for wires between two
    pins of one node) that carry one signal ("" for none). `details`: one line per wire, for a
    tooltip. `group`: the colour group (`hds.pin_face.group_of`)."""

    a: str
    b: str
    signal: str
    wires: tuple[str, ...]
    details: tuple[str, ...]
    group: Group | None

    @property
    def count(self) -> int:
        return len(self.wires)

    @property
    def text(self) -> str:
        """`7 x VBUS`, `2 x (no signal)`."""
        return GROUP_TEXT.format(count=self.count, signal=self.signal or NO_SIGNAL)


@dataclass(frozen=True)
class Overview:
    """The overview of one harness: its nodes (near, middle, far, each in order), its grouped
    lines, the wires with an open end (not drawn; the picture names how many), the colour
    group of each pin (connector -> pin -> group), which pins have a wire, and the palette place
    of each group (`slots`)."""

    harness: str
    nodes: tuple[Node, ...]
    groups: tuple[WireGroup, ...]
    open_wires: tuple[str, ...]
    pin_groups: dict[str, dict[str, Group | None]]
    wired: frozenset[tuple[str, str]]
    slots: dict[Group, int]

    def node(self, nid: str) -> Node | None:
        return next((n for n in self.nodes if n.id == nid), None)

    def groups_of(self, nid: str) -> list[WireGroup]:
        return [g for g in self.groups if nid in (g.a, g.b)]


PALETTE_SIZE = 6  # the colour groups of the pin face view (R101): six fills, then they repeat


def _wire_key(w: WireView) -> tuple[object, ...]:
    return (natural_key(w.cable), w.wire == "s", natural_key(w.wire))


def _end_text(cid: str | None, pin: str | None) -> str:
    return "open end" if cid is None else f"{cid}.{pin}"


def wire_signal(
    w: WireView, by_id: dict[str, ConnectorView], splices: set[str]
) -> tuple[str, str | None]:
    """The signal of a wire and the stated role of the pin it comes from (see the module text):
    the ends on a connector that is not a splice first, the from end first."""
    ends = [(w.from_connector, w.from_pin), (w.to_connector, w.to_pin)]
    ordered = [e for e in ends if e[0] is not None and e[0] not in splices]
    ordered += [e for e in ends if e[0] is not None and e[0] in splices]
    signal, role = "", None
    for cid, pin in ordered:
        c = by_id.get(str(cid))
        if c is None or pin is None:
            continue
        if not signal:
            signal = (c.signals.get(pin) or "").strip()
        if role is None:
            role = c.pin(pin).role or None
    return signal, role


def _joint_order(
    joints: list[ConnectorView], place: dict[str, int], links: dict[str, set[str]]
) -> list[ConnectorView]:
    """The joints by the mean place of the boxes they reach (near and far), then by name."""

    def key(c: ConnectorView) -> tuple[float, object]:
        seen = [place[n] for n in links[c.id] if n in place]
        return (sum(seen) / len(seen) if seen else math.inf, natural_key(c.id))

    return sorted(joints, key=key)


def _is_input(pin: str) -> bool:
    return pin.casefold().startswith("in")


def sides(view: HarnessView, wires: list[WireView]) -> tuple[list[str], list[str]]:
    """The near and the far end: the connectors that are not splices, coloured in two by a walk
    in breadth in natural order, the end with more connectors near, as the 5.3 harness sheet
    does (`hds.ods.plan_sides`). Two connectors are on opposite ends when a wire joins them
    directly, or when one is wired to an input pin (`IN…`) and the other to an output pin of
    one solder joint; the connectors on the inputs of a joint stay on one end (the plan joins
    every connector of a joint, and its two EGSE plugs could land on two ends). A splice with no
    such pins puts the connectors it joins on opposite ends, as the plan."""
    order = sorted((c.id for c in view.connectors() if not c.is_splice), key=natural_key)
    links = _end_links(view, wires)
    end: dict[str, int] = {}
    for start in order:
        if start in end:
            continue
        end[start] = 0
        queue = [start]
        while queue:
            here = queue.pop(0)
            for nxt in sorted(links[here], key=natural_key):
                if nxt not in end:
                    end[nxt] = 1 - end[here]
                    queue.append(nxt)
    first = [c for c in order if end.get(c) == 0]
    second = [c for c in order if end.get(c) == 1]
    return (first, second) if len(first) >= len(second) else (second, first)


def _end_links(view: HarnessView, wires: list[WireView]) -> dict[str, set[str]]:
    """Connector -> the connectors that are on the other end (see `sides`)."""
    cons = view.connectors()
    by_id = {c.id: c for c in cons}
    splices = {c.id for c in cons if c.is_splice}
    links: dict[str, set[str]] = defaultdict(set)
    at_joint: dict[str, tuple[set[str], set[str]]] = defaultdict(lambda: (set(), set()))
    for w in wires:
        a, b = w.from_connector, w.to_connector
        if a is None or b is None:
            continue
        if a not in splices and b not in splices:
            links[a].add(b)
            links[b].add(a)
            continue
        for s, pin, box in ((a, w.from_pin, b), (b, w.to_pin, a)):
            if s in splices and box not in splices:
                named = by_id[s].is_joint and pin is not None
                at_joint[s][0 if named and _is_input(str(pin)) else 1].add(box)
    for s, (ins, outs) in at_joint.items():
        pairs = [(x, y) for x in ins for y in outs]
        if not ins or not by_id[s].is_joint:  # a splice: as the plan, every pair
            every = sorted(ins | outs, key=natural_key)
            pairs = [(x, y) for x in every for y in every if x != y]
        for x, y in pairs:
            links[x].add(y)
            links[y].add(x)
    return links


def _nodes(view: HarnessView, wires: list[WireView]) -> tuple[Node, ...]:
    """The nodes in their order: the near end, the joints, the far end."""
    from hds.ods import connector_label, item_numbers

    cons = view.connectors()
    by_id = {c.id: c for c in cons}
    near, far = sides(view, wires)
    items = item_numbers(view)
    links: dict[str, set[str]] = defaultdict(set)
    for w in wires:
        if w.from_connector is not None and w.to_connector is not None:
            links[w.from_connector].add(w.to_connector)
            links[w.to_connector].add(w.from_connector)
    place = {c: n for n, c in enumerate(near)}
    place |= {c: n for n, c in enumerate(far)}
    joints = _joint_order(
        sorted((c for c in cons if c.is_splice), key=lambda c: natural_key(c.id)), place, links
    )
    ordered = [(by_id[c], NEAR) for c in near] + [(c, MIDDLE) for c in joints]
    ordered += [(by_id[c], FAR) for c in far]
    return tuple(
        Node(
            id=c.id,
            joint=c.is_splice,
            side=side,
            label="" if c.is_splice else (connector_label(view, c) or ""),
            item=items.get(c.id),
            subtype=c.subtype,
            rows=c.meta.rows,
            pins=c.pins,
        )
        for c, side in ordered
    )


def _wire_details(ws: list[tuple[WireView, Group | None]]) -> tuple[str, ...]:
    return tuple(
        f"{w.id}  {_end_text(w.from_connector, w.from_pin)} – {_end_text(w.to_connector, w.to_pin)}"
        for w, _ in ws
    )


def overview(view: HarnessView) -> Overview:
    """The connection overview of the harness `view` (see the module text)."""
    by_id = {c.id: c for c in view.connectors()}
    splices = {cid for cid, c in by_id.items() if c.is_splice}
    wires = sorted(view.wires(), key=_wire_key)
    nodes = _nodes(view, wires)
    pos = {n.id: k for k, n in enumerate(nodes)}
    found: dict[tuple[str, str, str], list[tuple[WireView, Group | None]]] = defaultdict(list)
    open_wires: list[str] = []
    wired: set[tuple[str, str]] = set()
    for w in wires:
        for cid, pin in ((w.from_connector, w.from_pin), (w.to_connector, w.to_pin)):
            if cid is not None and pin is not None:
                wired.add((cid, pin))
        if w.from_connector is None or w.to_connector is None:
            open_wires.append(w.id)
            continue
        a, b = sorted((w.from_connector, w.to_connector), key=lambda n: pos.get(n, len(pos)))
        signal, role = wire_signal(w, by_id, splices)
        found[a, b, signal].append((w, group_of(role, signal)))
    keys = sorted(found, key=lambda k: (pos.get(k[0], 0), pos.get(k[1], 0), natural_key(k[2])))
    groups = tuple(
        WireGroup(
            a=a,
            b=b,
            signal=signal,
            wires=tuple(w.id for w, _ in found[a, b, signal]),
            details=_wire_details(found[a, b, signal]),
            group=found[a, b, signal][0][1],
        )
        for a, b, signal in keys
    )
    pin_groups = {
        n.id: {p: group_of(by_id[n.id].pin(p).role, by_id[n.id].signals.get(p)) for p in n.pins}
        for n in nodes
        if not n.joint
    }
    slots = _slots([g.group for g in groups], pin_groups, nodes)
    return Overview(
        view.name, nodes, groups, tuple(open_wires), pin_groups, frozenset(wired), slots
    )


def _slots(
    lines: Iterable[Group | None],
    pin_groups: dict[str, dict[str, Group | None]],
    nodes: Iterable[Node],
) -> dict[Group, int]:
    out: dict[Group, int] = {}
    order = list(lines)
    for n in nodes:
        if n.rows is not None:
            order += [pin_groups.get(n.id, {}).get(p) for p in n.rows.names()]
    for g in order:
        if g is not None and g not in out:
            out[g] = len(out) % PALETTE_SIZE
    return out


# ---- the layout -------------------------------------------------------------------------------


@dataclass(frozen=True)
class Port:
    """Where one end of a line meets its node: the point, and the side of the node."""

    x: float
    y: float
    side: str  # "left" or "right"


@dataclass(frozen=True)
class Place:
    """A node on the picture: its box (a joint: the square around its circle), and its pin face
    (`face`, `face_box` = x, y, width, height) when the layout draws faces and the node has
    rows; `no_rows` when it draws faces and the connector has no rows."""

    node: Node
    x: float
    y: float
    width: float
    height: float
    face: Face | None = None
    face_box: tuple[float, float, float, float] | None = None
    no_rows: bool = False

    @property
    def centre(self) -> tuple[float, float]:
        return self.x + self.width / 2, self.y + self.height / 2


@dataclass(frozen=True)
class Route:
    """A grouped line on the picture: its points (right angles) and its label (`label_x` is the
    left end of the text, `label_y` its middle)."""

    group: WireGroup
    points: tuple[tuple[float, float], ...]
    label_x: float
    label_y: float


@dataclass(frozen=True)
class Layout:
    overview: Overview
    places: tuple[Place, ...]
    routes: tuple[Route, ...]
    width: float
    height: float

    def place_of(self, nid: str) -> Place | None:
        return next((p for p in self.places if p.node.id == nid), None)


def face_title(node: Node) -> tuple[str, str]:
    """The two title lines of the pin face of a connector: the side ("Mating face, pin side")
    and the connector with its pin count."""
    side = SIDE_NAMES[default_side(node.subtype)]
    insert = "socket" if insert_of(node.subtype) == "socket" else "pin"
    return side, f"{node.id} · {len(node.pins)} {insert}{'s' if len(node.pins) != 1 else ''}"


SIDE_NAMES = {
    "pin_face": "Mating face, pin side",
    "socket_face": "Mating face, socket side",
    "wire_side": "Wire side",
}
NO_ROWS = "Pin face: rows not given"


@dataclass
class _Size:
    """The natural size of a node: its box (a joint: the square of its circle and its name
    above), its pin face and the height of the whole node in its column."""

    w: float
    h: float
    r: float = 0.0  # the radius of a joint
    face: Face | None = None
    fw: float = 0.0
    fh: float = 0.0
    no_rows: bool = False

    @property
    def block_h(self) -> float:
        return max(self.h, self.fh)


@dataclass
class _Plan:
    """How one line runs: `kind` (`same`: both ends on one column; `direct`; `lane`: round
    below the joints), the gaps of its vertical runs, the end that carries the label."""

    kind: str
    gaps: tuple[int, ...]
    label_end: int  # 0: at a, 1: at b
    label_gap: int
    label_room: str  # "left" or "right" part of the gap
    lane_y: tuple[float, ...] = ()


class _Builder:
    """The steps of `layout`: the ports of each node side, the sizes, the places in their
    columns, the plan of each line, the gaps and their channels, then the points of each line.
    Gap i is the room right of column i (gap -1: left of the first column)."""

    def __init__(self, ov: Overview, faces: bool) -> None:
        self.ov, self.faces = ov, faces
        cols = [[n for n in ov.nodes if n.side == s] for s in (NEAR, MIDDLE, FAR)]
        self.cols = [c for c in cols if c]
        self.col_of = {n.id: k for k, col in enumerate(self.cols) for n in col}
        self.nodes = {n.id: n for n in ov.nodes}
        self.ends: dict[tuple[str, str], list[tuple[int, int]]] = defaultdict(list)
        self.port_y: dict[tuple[int, int], float] = {}
        self.sizes: dict[str, _Size] = {}
        self.top: dict[str, float] = {}
        self.col_x: list[float] = []
        self.col_w: list[float] = []
        self.box_w: list[float] = []
        self.face_room: list[float] = []
        self.channel_x: dict[tuple[int, int], float] = {}
        self.width = 0.0

    # -- ports and sizes

    def port_side(self, nid: str, other: str) -> str:
        n = self.nodes[nid]
        if n.side == NEAR:
            return "right"
        if n.side == FAR:
            return "left"
        return "left" if self.nodes[other].side == NEAR else "right"

    def _ports(self, nid: str) -> int:
        return max(len(self.ends.get((nid, "left"), [])), len(self.ends.get((nid, "right"), [])))

    def size(self, n: Node) -> _Size:
        ports = self._ports(n.id)
        if n.joint:
            r = max(JOINT_MIN_R, (ports - 1) * JOINT_GAP / 2 + 8.0)
            return _Size(max(2 * r, text_width(n.id, LABEL_SIZE)), 2 * r + JOINT_HEAD, r)
        badge = 2 * ITEM_R + 6.0 if n.item is not None else 0.0
        w = max(
            BOX_MIN_W,
            text_width(n.label, LABEL_SIZE) + 2 * BOX_PAD,
            text_width(n.id, ID_SIZE) + badge + 2 * BOX_PAD,
        )
        size = _Size(w, HEAD_H + max(ports, 1) * PORT_GAP + BOX_PAD / 2)
        if not self.faces:
            return size
        if n.rows is None:
            size.no_rows = True
            size.fw, size.fh = text_width(NO_ROWS, FACE_SIZE), FACE_HEAD / 2
            return size
        face = face_places(n.rows, default_side(n.subtype), insert_of(n.subtype))
        titles = face_title(n)
        size.face = face
        size.fw = max((face.width + 1) * PITCH, *(text_width(t, FACE_SIZE) for t in titles))
        size.fh = FACE_HEAD + (face.height + 1) * PITCH
        return size

    def stack(self) -> None:
        """The top of each node: the columns top down, each centred on the tallest."""
        heights = [
            sum(self.sizes[n.id].block_h for n in col) + NODE_GAP * (len(col) - 1)
            for col in self.cols
        ]
        tallest = max(heights, default=0.0)
        for col, h in zip(self.cols, heights, strict=True):
            y = MARGIN + (tallest - h) / 2
            for n in col:
                self.top[n.id] = y
                y += self.sizes[n.id].block_h + NODE_GAP

    def centre_y(self, nid: str) -> float:
        return self.top[nid] + self.sizes[nid].h / 2

    def joint_centre_y(self, nid: str) -> float:
        return self.top[nid] + JOINT_HEAD + self.sizes[nid].r

    def place_ports(self) -> None:
        for (nid, _side), here in self.ends.items():

            def other(e: tuple[int, int]) -> tuple[float, tuple[int, int]]:
                g = self.ov.groups[e[0]]
                return (self.centre_y(g.b if e[1] == 0 else g.a), e)

            here.sort(key=other)
            n = len(here)
            for i, e in enumerate(here):
                if self.nodes[nid].joint:
                    y = self.joint_centre_y(nid) + (i - (n - 1) / 2) * JOINT_GAP
                else:
                    y = self.top[nid] + HEAD_H + (i + 0.5) * PORT_GAP
                self.port_y[e] = y

    # -- the plan of each line

    def blocked(self, y: float) -> bool:
        """True when a horizontal run at `y` through the joints would cross a joint."""
        return any(
            abs(y - self.joint_centre_y(n.id)) < self.sizes[n.id].r + 4.0
            for n in self.ov.nodes
            if n.side == MIDDLE
        )

    def plan(self, k: int, g: WireGroup) -> _Plan:
        a, b = self.nodes[g.a], self.nodes[g.b]
        ca, cb = self.col_of[g.a], self.col_of[g.b]
        sa, sb = self.port_side(g.a, g.b), self.port_side(g.b, g.a)
        ya, yb = self.port_y[k, 0], self.port_y[k, 1]
        gaps: tuple[int, ...]
        if ca == cb:
            kind, gaps = "same", (ca if sa == "right" else ca - 1,)
        elif cb == ca + 1:
            kind, gaps = "direct", (ca,)
        elif not self.blocked(ya):
            kind, gaps = "direct", (cb - 1,)
        elif not self.blocked(yb):
            kind, gaps = "direct", (ca,)
        else:
            kind, gaps = "lane", (ca, cb - 1)
        end = 0 if not a.joint or b.joint else 1
        node, side = (g.a, sa) if end == 0 else (g.b, sb)
        col = self.col_of[node]
        gap, room = (col, "left") if side == "right" else (col - 1, "right")
        return _Plan(kind, gaps, end, gap, room)

    def lanes(self, plans: list[_Plan]) -> None:
        middle = [n for n in self.ov.nodes if n.side == MIDDLE]
        bottom = max((self.top[n.id] + self.sizes[n.id].h for n in middle), default=0.0)
        j = 0
        for p in plans:
            if p.kind == "lane":
                p.lane_y = (bottom + NODE_GAP / 2 + j * CHANNEL_GAP,)
                j += 1

    # -- the columns, the gaps and their channels

    def columns(self, plans: list[_Plan]) -> None:
        groups = self.ov.groups
        rooms: dict[tuple[int, str], float] = defaultdict(float)
        runs: dict[int, list[tuple[float, float, int]]] = defaultdict(list)
        for k, (g, p) in enumerate(zip(groups, plans, strict=True)):
            w = text_width(g.text, LINE_SIZE)
            rooms[p.label_gap, p.label_room] = max(rooms[p.label_gap, p.label_room], w)
            ya, yb = self.port_y[k, 0], self.port_y[k, 1]
            ys = (ya, p.lane_y[0]) if p.kind == "lane" else (ya, yb)
            for n, gap in enumerate(p.gaps):
                pair = ys if n == 0 else ((p.lane_y[0], yb) if p.kind == "lane" else ys)
                runs[gap].append((min(pair), max(pair), k))
        last = len(self.cols) - 1
        x = MARGIN
        for gap in range(-1, last + 1):
            if gap >= 0:
                col = self.cols[gap]
                self.col_x.append(x)
                self.box_w.append(max(self.sizes[n.id].w for n in col))
                faces = [self.sizes[n.id].fw for n in col if self.sizes[n.id].fw]
                room = max(faces) + FACE_GAP if faces and col[0].side != MIDDLE else 0.0
                self.face_room.append(room)
                self.col_w.append(self.box_w[-1] + room)
                x += self.col_w[-1]
            used = runs.get(gap, [])
            left, right = rooms.get((gap, "left"), 0.0), rooms.get((gap, "right"), 0.0)
            start = x + LABEL_PAD + (left + LABEL_PAD if left else 0.0)
            for j, (_lo, _hi, k) in enumerate(sorted(used)):
                self.channel_x[k, gap] = start + j * CHANNEL_GAP
            need = start - x + max(len(used) - 1, 0) * CHANNEL_GAP + LABEL_PAD
            need += right + LABEL_PAD if right else 0.0
            between = 0 <= gap < last
            if between or used or left or right:
                x += max(need, GAP_MIN) if between else need
        self.width = x + MARGIN

    # -- the places and the routes

    def box_x(self, n: Node) -> float:
        c = self.col_of[n.id]
        if n.side == MIDDLE:
            return self.col_x[c] + (self.col_w[c] - self.sizes[n.id].w) / 2
        if n.side == NEAR:
            return self.col_x[c] + self.face_room[c]
        return self.col_x[c]

    def place(self, n: Node) -> Place:
        size, c = self.sizes[n.id], self.col_of[n.id]
        x, y = self.box_x(n), self.top[n.id]
        w = size.w if n.joint else self.box_w[c]
        face_box = None
        if size.fw:
            fx = x - FACE_GAP - size.fw if n.side == NEAR else x + w + FACE_GAP
            face_box = (fx, y, size.fw, size.fh)
        return Place(n, x, y, w, size.h, size.face, face_box, size.no_rows)

    def port_x(self, place: Place, side: str, y: float) -> float:
        if not place.node.joint:
            return place.x + place.width if side == "right" else place.x
        r = self.sizes[place.node.id].r
        cx = place.x + place.width / 2
        dy = y - self.joint_centre_y(place.node.id)
        dx = math.sqrt(max(r * r - dy * dy, 0.0))
        return cx + dx if side == "right" else cx - dx

    def route(self, k: int, g: WireGroup, p: _Plan, places: dict[str, Place]) -> Route:
        sa, sb = self.port_side(g.a, g.b), self.port_side(g.b, g.a)
        ya, yb = self.port_y[k, 0], self.port_y[k, 1]
        pa = (self.port_x(places[g.a], sa, ya), ya)
        pb = (self.port_x(places[g.b], sb, yb), yb)
        if p.kind == "lane":
            c1, c2 = (self.channel_x[k, gap] for gap in p.gaps)
            ly = p.lane_y[0]
            points = [pa, (c1, ya), (c1, ly), (c2, ly), (c2, yb), pb]
        else:
            cx = self.channel_x[k, p.gaps[0]]
            points = [pa, (cx, ya), (cx, yb), pb]
        px, py = pa if p.label_end == 0 else pb
        side = sa if p.label_end == 0 else sb
        w = text_width(g.text, LINE_SIZE)
        lx = px + LABEL_PAD if side == "right" else px - LABEL_PAD - w
        return Route(g, _simplified(points), lx, py)

    def build(self) -> Layout:
        ov = self.ov
        for k, g in enumerate(ov.groups):
            self.ends[g.a, self.port_side(g.a, g.b)].append((k, 0))
            self.ends[g.b, self.port_side(g.b, g.a)].append((k, 1))
        self.sizes = {n.id: self.size(n) for n in ov.nodes}
        self.stack()
        self.place_ports()
        plans = [self.plan(k, g) for k, g in enumerate(ov.groups)]
        self.lanes(plans)
        self.columns(plans)
        places = tuple(self.place(n) for n in ov.nodes)
        by_id = {p.node.id: p for p in places}
        routes = tuple(
            self.route(k, g, p, by_id)
            for k, (g, p) in enumerate(zip(ov.groups, plans, strict=True))
        )
        bottoms = [p.y + max(p.height, p.face_box[3] if p.face_box else 0.0) for p in places]
        bottoms += [p.lane_y[0] for p in plans if p.lane_y]
        return Layout(ov, places, routes, self.width, max(bottoms, default=0.0) + MARGIN)


def _simplified(points: list[tuple[float, float]]) -> tuple[tuple[float, float], ...]:
    """The points without repeats and without a middle point of a straight run."""
    out: list[tuple[float, float]] = []
    for pt in points:
        if out and math.isclose(out[-1][0], pt[0]) and math.isclose(out[-1][1], pt[1]):
            continue
        if len(out) >= 2:
            (x0, y0), (x1, y1) = out[-2], out[-1]
            if (math.isclose(x0, x1) and math.isclose(x1, pt[0])) or (
                math.isclose(y0, y1) and math.isclose(y1, pt[1])
            ):
                out[-1] = pt
                continue
        out.append(pt)
    return tuple(out)


def layout(ov: Overview, faces: bool = False) -> Layout:
    """The places of the overview (see the module text). `faces`: room for the pin face of each
    connector beside its box (the PDF); the Workbench shows the face in the Inspector."""
    return _Builder(ov, faces).build()


__all__ = [
    "FAR",
    "MIDDLE",
    "NEAR",
    "NO_ROWS",
    "NO_SIGNAL",
    "SIDE_NAMES",
    "Layout",
    "Node",
    "Overview",
    "Place",
    "Port",
    "Route",
    "WireGroup",
    "face_title",
    "sides",
    "text_width",
    "layout",
    "overview",
    "wire_signal",
]
