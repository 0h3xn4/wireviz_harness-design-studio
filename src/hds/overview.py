# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The connection overview of one harness (roadmap R102): the second exception of CLAUDE.md
rule 1. The Workbench draws it (View > Connection overview) and `hds.overview_pdf` writes it as
a PDF page; this module holds the model and its places and imports no Qt.

    ov = overview(view)             # the nodes and the grouped lines, from the harness view
    lay = layout(ov, faces=False)   # where each box, joint, line and label sits

**What it shows.** One node per connector (a box) and per splice or solder joint (a circle: all
its pins are one node, as the rules and the plan see it). The wires between the same two nodes
are grouped by their **role class** into one line with a count, `7 x power`, and the signals of
the line under it as a smaller second line (`VBUS`; a long list is cut and ends with `(+n)`;
the tooltip lists every wire). A box carries the connector label of the plan (R100,
`hds.ods.connector_label`: `MPN [Harness:Device:Connector]` by default) and the item number of
its part (the row of *used Connectors* of the 5.3 harness sheet, `hds.ods.item_numbers`). It
never shows a single wire, a pin-to-wire routing, the BOM or the WireViz drawing: those stay
WireViz's.

**The role class of a wire** is that of its electrical net (the wires joined at pins, splices
and joints): the stated roles (sidecar `role`) of the pins of the net on connectors that are not
splices, read as a class: `power` is *power*; `return`, `ground` and `signal_ground` are
*return*; `shield` is *shield*; any other stated role is *signal*. A net whose pins state
classes of more than one kind takes the first of power, return, shield, signal; a net with no
stated role is *unknown*. A shield wire (WireViz wire `s`) is *shield*. So one net keeps one
class (and one colour) along its whole path, through every joint. The classes colour the picture
(power red, return black, signal green, shield grey, unknown indigo and dashed) and are always
named in the label, so colour is never the only cue. **The signal of a wire** is the pin label
(WireViz `pinlabels`) of its end on a connector that is not a splice, the from end first, else
the label of a splice end, else none.

**The layout is deterministic**: the near end of the harness left and the far end right (the
two ends of the 5.3 harness sheet, `hds.harness_sides`: the inputs of a solder joint near, its
outputs far, or the sidecar `plan_side`), the joints in a middle column ordered by the mean place
of the boxes they reach, the far boxes ordered by the mean place of the near boxes they reach
with one weight per wire (fewer crossings), the ports of each box ordered by the ports at the
other ends (`_Builder.place_ports`), the vertical runs of each gap ordered by their crossings
(`channel_order`). The lines run at right angles in channels between the columns; a line that
does not enter a joint keeps a joint radius clear of the joint column, and a joint port takes the
height of the box port at its other end when that lies in its circle. Each line has its label
beside every box it leaves or enters (both ends of a line between two boxes; the box end of a
line to a joint). A line from the near end to the far end that would cross a joint goes round
below the joints. `layout(..., aspect=)` lays the picture out for the room of the page (more room
between the lines and the boxes, or wider gaps between the columns, and the pin faces beside or
under the boxes), so that the PDF fills its sheet. The same harness always gives the same
places. Each pin of a face carries the letter of its class (`CLASS_MARKS`, A11Y-04)."""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from functools import cmp_to_key
from typing import TYPE_CHECKING, Any

from hds.block_outputs import text_width as _paper_width
from hds.harness_sides import harness_sides
from hds.pin_face import Face, default_side, face_places, face_view, insert_of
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
GROUP_TEXT = "{count} x {klass}"
MORE_TEXT = "… (+{n})"
SUB_CHARS = 44  # the longest signal list under a line label before it is cut

# ---- the role classes -------------------------------------------------------------------------
POWER, RETURN, SIGNAL, SHIELD, UNKNOWN = "power", "return", "signal", "shield", "unknown"
CLASSES = (POWER, RETURN, SIGNAL, SHIELD, UNKNOWN)  # the order of the lines and of the legend
PRIORITY = (POWER, RETURN, SHIELD, SIGNAL)  # the class of a net whose pins state several
#: the word of a class in the label of a line and in the legend
CLASS_WORDS = {
    POWER: "power",
    RETURN: "return",
    SIGNAL: "signal",
    SHIELD: "shield",
    UNKNOWN: "no role",
}
#: the class mark beside a pin of a pin face (A11Y-04): colour is never the only cue of a class
CLASS_MARKS = {
    POWER: "P",
    RETURN: "R",
    SIGNAL: "S",
    SHIELD: "SH",
    UNKNOWN: "?",
}
#: the stated roles that are not `signal` (any other stated role is a signal)
ROLE_CLASSES = {
    "power": POWER,
    "return": RETURN,
    "ground": RETURN,
    "signal_ground": RETURN,
    "shield": SHIELD,
}


def role_class(role: str | None) -> str | None:
    """The class of a stated role (see the module text); None for no role."""
    if not role or not role.strip():
        return None
    return ROLE_CLASSES.get(role.strip().casefold(), SIGNAL)


# ---- sizes, in the units of the drawing (a pixel at 100 %) ------------------------------------
LABEL_SIZE = 12.0  # the connector label on a box
ID_SIZE = 13.0  # the connector name on a box (bold)
LINE_SIZE = 11.0  # the label of a line
SUB_SIZE = 9.0  # the signals of a line, under its label
SUB_GAP = 11.0  # from the middle of a label to the middle of its signals
ITEM_SIZE = 11.0  # the item number in its circle
FACE_SIZE = 12.0  # the title of a pin face
BOX_PAD = 10.0
BOX_MIN_W = 150.0
HEAD_H = 46.0  # the two text lines of a box
PORT_GAP = 32.0  # between the lines that leave one side of a box (a label and its signals)
JOINT_GAP = 14.0  # between the lines that leave one side of a joint
JOINT_MIN_R = 12.0
JOINT_HEAD = 18.0  # the name of a joint above its circle
# a line runs straight into a joint when the port at its other end lies at least this far inside
# the circle, the width of a line (R130: before 3 units, and W201 stepped 10.5 units just before
# S1 of radius 12)
JOINT_ENTER = 1.5
NODE_GAP = 30.0  # between two nodes of a column
LABEL_PAD = 10.0  # between a box and the label of a line
CHANNEL_GAP = 12.0  # between two vertical runs in one gap
GAP_MIN = 60.0
MARGIN = 24.0
ITEM_R = 9.0  # the circle of the item number
PITCH = 22.0  # between two pins of a face
FACE_GAP = 24.0  # between a box and its pin face
FACE_HEAD = 36.0  # the two title lines of a face
# room above and under the pins of a face in the PDF (layout `marks`), for the class marks that
# have no room in the pitch and sit beside the face (R130)
FACE_MARK_ROOM = 0.7 * PITCH
MAX_STRETCH = 2.5  # the most that the room between lines grows to fill a page
FILL_ROUNDS = 6  # the most layouts tried to give a picture the shape of its page
LEGEND_ROOM = 90.0  # the legend under the picture, when it is fitted to a page
JOINT_CLEAR = 12.0  # a line that does not enter a joint passes at least this far from its circle
MAX_TRIED_GROUPS = 400  # up to this many lines, two orders of the ports are tried
SWAP_ROUNDS = 50  # the most rounds of neighbour swaps that order the runs of one gap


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
    pins of one node) of one role class (`klass`, see the module text). `signals`: their signal
    names, each once, in wire order ("" for a wire without one). `details`: one line per wire,
    for a tooltip."""

    a: str
    b: str
    klass: str
    signals: tuple[str, ...]
    wires: tuple[str, ...]
    details: tuple[str, ...]

    @property
    def count(self) -> int:
        return len(self.wires)

    @property
    def text(self) -> str:
        """`7 x power`, `2 x no role`."""
        return GROUP_TEXT.format(count=self.count, klass=CLASS_WORDS[self.klass])

    @property
    def sub(self) -> str:
        """The signals under the label: `VBUS`, `TX_P, TX_N`, cut with `… (+n)` when long;
        `(no signal)` when no wire has one."""
        names = [s or NO_SIGNAL for s in self.signals]
        shown: list[str] = []
        for k, name in enumerate(names):
            rest = len(names) - k - 1
            tail = len(MORE_TEXT.format(n=rest)) + 1 if rest else 0
            if shown and len(", ".join([*shown, name])) + tail > SUB_CHARS:
                return f"{', '.join(shown)} {MORE_TEXT.format(n=len(names) - len(shown))}"
            shown.append(name)
        return ", ".join(shown)


@dataclass(frozen=True)
class Overview:
    """The overview of one harness: its nodes (near, middle, far, each in order), its grouped
    lines, the wires with an open end (not drawn; the picture names how many), the role class
    of each pin of a box (connector -> pin -> class: the class of its net when it has a wire,
    else of its own stated role, else unknown) and which pins have a wire."""

    harness: str
    nodes: tuple[Node, ...]
    groups: tuple[WireGroup, ...]
    open_wires: tuple[str, ...]
    pin_classes: dict[str, dict[str, str]]
    wired: frozenset[tuple[str, str]]

    def node(self, nid: str) -> Node | None:
        return next((n for n in self.nodes if n.id == nid), None)

    def groups_of(self, nid: str) -> list[WireGroup]:
        return [g for g in self.groups if nid in (g.a, g.b)]

    def classes(self) -> tuple[str, ...]:
        """The classes that the picture shows (lines and pin faces), in the order of CLASSES.
        A pin with no wire and no role is a grey ring, not a dashed line: it adds no UNKNOWN
        (visual audit 5 VIS5-15); a wired pin with no role does."""
        seen = {g.klass for g in self.groups}
        seen |= {
            k
            for nid, pins in self.pin_classes.items()
            for pin, k in pins.items()
            if k != UNKNOWN or (nid, pin) in self.wired
        }
        return tuple(k for k in CLASSES if k in seen)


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


Pair = tuple[str | None, str | None]  # the connectors at the two ends of a wire


def _mean_order(ids: list[str], place: dict[str, float], links: dict[str, set[str]]) -> list[str]:
    """The nodes by the mean place of the nodes they reach (those that have a place), then by
    name."""

    def key(cid: str) -> tuple[float, object]:
        seen = [place[n] for n in links[cid] if n in place]
        return (sum(seen) / len(seen) if seen else math.inf, natural_key(cid))

    return sorted(ids, key=key)


def _far_keys(
    far: list[str], pairs: list[Pair], near_place: dict[str, float]
) -> dict[str, tuple[float, object]]:
    """The place of each far box: the mean place of the near boxes its wires reach, one weight
    per wire (a wire from a joint counts at the mean place of the near boxes on that joint),
    then its name. One pass over the wires (20,000 wires, REQ-PERF-01)."""
    near_of: dict[str, list[float]] = defaultdict(list)  # a joint -> the near places on it
    for a, b in pairs:
        for x, y in ((a, b), (b, a)):
            if x is not None and y in near_place:
                near_of[x].append(near_place[y])
    wanted = set(far)
    seen: dict[str, list[float]] = defaultdict(list)
    for a, b in pairs:
        for x, y in ((a, b), (b, a)):
            if x not in wanted or y is None:
                continue
            if y in near_place:
                seen[x].append(near_place[y])
            elif near_of.get(y):
                seen[x].append(sum(near_of[y]) / len(near_of[y]))
    return {c: (sum(seen[c]) / len(seen[c]) if seen[c] else math.inf, natural_key(c)) for c in far}


def column_order(
    near: list[str], far: list[str], joints: list[str], pairs: list[Pair]
) -> tuple[list[str], list[str], list[str]]:
    """The three columns of the picture in their order, top to bottom: the near connectors as
    given, the joints and splices by the mean place of the boxes they reach, the far connectors
    by the mean place of the near boxes they reach (fewer crossings, see the module text).
    `pairs`: the two ends of each wire. The Harness tab arranges its blocks in the same order
    (`hds.gui.harness_arrange`)."""
    links: dict[str, set[str]] = defaultdict(set)
    for a, b in pairs:
        if a is not None and b is not None:
            links[a].add(b)
            links[b].add(a)
    near_place = {c: float(n) for n, c in enumerate(near)}
    keys = _far_keys(far, pairs, near_place)
    far_order = sorted(far, key=keys.__getitem__)
    place = near_place | {c: float(n) for n, c in enumerate(far_order)}
    middle = _mean_order(sorted(joints, key=natural_key), place, links)
    return list(near), middle, far_order


def sides(view: HarnessView) -> tuple[list[str], list[str]]:
    """The near and the far end (`hds.harness_sides`, the ends of the 5.3 harness sheet)."""
    found = harness_sides(view)
    return list(found.near), list(found.far)


def _nodes(view: HarnessView, wires: list[WireView]) -> tuple[Node, ...]:
    """The nodes in their order: the near end, the joints, the far end (see the module text)."""
    from hds.ods import connector_label, item_numbers

    cons = view.connectors()
    by_id = {c.id: c for c in cons}
    near, far = sides(view)
    items = item_numbers(view)
    joints = [c.id for c in cons if c.is_splice]
    pairs = [(w.from_connector, w.to_connector) for w in wires]
    near, middle, far_order = column_order(near, far, joints, pairs)
    ordered = [(by_id[c], NEAR) for c in near] + [(by_id[c], MIDDLE) for c in middle]
    ordered += [(by_id[c], FAR) for c in far_order]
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


def _wire_details(ws: list[WireView]) -> tuple[str, ...]:
    return tuple(
        f"{w.id}  {_end_text(w.from_connector, w.from_pin)} – {_end_text(w.to_connector, w.to_pin)}"
        for w in ws
    )


def net_classes(view: HarnessView, wires: list[WireView]) -> dict[str, str]:
    """Wire ID -> its role class: the class of its net (see the module text)."""
    by_id = {c.id: c for c in view.connectors()}
    splices = {cid for cid, c in by_id.items() if c.is_splice}
    parent: dict[tuple[str, str], tuple[str, str]] = {}

    def end(cid: str, pin: str | None) -> tuple[str, str]:
        key = (cid, "") if cid in splices else (cid, str(pin))
        parent.setdefault(key, key)
        return key

    def find(x: tuple[str, str]) -> tuple[str, str]:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    ends: dict[str, list[tuple[str, str]]] = {}
    for w in wires:
        mine = [
            end(cid, pin)
            for cid, pin in ((w.from_connector, w.from_pin), (w.to_connector, w.to_pin))
            if cid is not None
        ]
        ends[w.id] = mine
        if len(mine) == 2:
            ra, rb = find(mine[0]), find(mine[1])
            if ra != rb:
                parent[rb] = ra
    stated: dict[tuple[str, str], set[str]] = defaultdict(set)
    for key in parent:
        cid, pin = key
        if cid in splices:
            continue
        k = role_class(by_id[cid].pin(pin).role) if cid in by_id else None
        if k is not None:
            stated[find(key)].add(k)
    out: dict[str, str] = {}
    for w in wires:
        if w.is_shield:
            out[w.id] = SHIELD
            continue
        found = stated.get(find(ends[w.id][0]), set()) if ends[w.id] else set()
        out[w.id] = next((k for k in PRIORITY if k in found), UNKNOWN)
    return out


def overview(view: HarnessView) -> Overview:
    """The connection overview of the harness `view` (see the module text)."""
    by_id = {c.id: c for c in view.connectors()}
    splices = {cid for cid, c in by_id.items() if c.is_splice}
    wires = sorted(view.wires(), key=_wire_key)
    nodes = _nodes(view, wires)
    pos = {n.id: k for k, n in enumerate(nodes)}
    classes = net_classes(view, wires)
    found: dict[tuple[str, str, str], list[WireView]] = defaultdict(list)
    signals: dict[str, str] = {}
    open_wires: list[str] = []
    wired: dict[tuple[str, str], str] = {}
    for w in wires:
        for cid, pin in ((w.from_connector, w.from_pin), (w.to_connector, w.to_pin)):
            if cid is not None and pin is not None:
                wired.setdefault((cid, pin), classes[w.id])
        if w.from_connector is None or w.to_connector is None:
            open_wires.append(w.id)
            continue
        a, b = sorted((w.from_connector, w.to_connector), key=lambda n: pos.get(n, len(pos)))
        signals[w.id] = wire_signal(w, by_id, splices)[0]
        found[a, b, classes[w.id]].append(w)
    keys = sorted(found, key=lambda k: (pos.get(k[0], 0), pos.get(k[1], 0), CLASSES.index(k[2])))
    groups = tuple(
        WireGroup(
            a=a,
            b=b,
            klass=klass,
            signals=tuple(dict.fromkeys(signals[w.id] for w in found[a, b, klass])),
            wires=tuple(w.id for w in found[a, b, klass]),
            details=_wire_details(found[a, b, klass]),
        )
        for a, b, klass in keys
    )
    pin_classes = {
        n.id: {
            p: wired.get((n.id, p)) or role_class(by_id[n.id].pin(p).role) or UNKNOWN
            for p in n.pins
        }
        for n in nodes
        if not n.joint
    }
    return Overview(view.name, nodes, groups, tuple(open_wires), pin_classes, frozenset(wired))


#: what the number in the circle of a box counts (visual audit 6 VIS6-04, decision D1): the item
#: of the AIT template, which is not the BOM Id of the PDF for print that goes out with it; the
#: list is named in quotes as its head reads on the harness sheet (VIS7-13: it read garbled)
ITEM_NOTE = (
    'number in a circle = No. in the list "used Connectors" of the harness plan {plan} (not the '
    "BOM Id of the PDF for print)"
)


def item_note(ov: Overview) -> str | None:
    """The legend line on the number in the circle of a box, or None when no box has one."""
    if not any(n.item is not None for n in ov.nodes):
        return None
    return ITEM_NOTE.format(plan=f"{ov.harness}.ods")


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
    """A grouped line on the picture: its points (right angles) and its labels, one beside each
    box end (`labels`: the left end of the text and the middle of its first line; the signals
    `group.sub` follow under it, `Layout.sub_gap` lower)."""

    group: WireGroup
    points: tuple[tuple[float, float], ...]
    labels: tuple[tuple[float, float], ...]

    @property
    def label_x(self) -> float:
        return self.labels[0][0]

    @property
    def label_y(self) -> float:
        return self.labels[0][1]


@dataclass(frozen=True)
class Layout:
    overview: Overview
    places: tuple[Place, ...]
    routes: tuple[Route, ...]
    width: float
    height: float
    mark_room: float = 0.0  # above and under the pins of each face (FACE_MARK_ROOM or 0)
    # the size of the signals under the label of a line: SUB_SIZE, or larger on a page where
    # SUB_SIZE would print smaller than the least text (visual audit 7 VIS7-12, decision D3)
    sub_size: float = SUB_SIZE
    # how much larger than on screen each pin face is drawn: 1, or more on a page where the pin
    # numbers would print smaller than the least text (VIS7 follow-up, roadmap R158, D5)
    face_scale: float = 1.0

    @property
    def sub_gap(self) -> float:
        """From the middle of a label to the middle of its signals (SUB_GAP for SUB_SIZE)."""
        return sub_gap(self.sub_size)

    def place_of(self, nid: str) -> Place | None:
        return next((p for p in self.places if p.node.id == nid), None)


def face_title(node: Node) -> tuple[str, str]:
    """The two title lines of the pin face of a connector: the side ("Mating face, socket side":
    the connector's own mating face, from its WireViz subtype, `hds.pin_face.insert_of`) and the
    connector with its pin count. When the subtype gives no insert, the first line says so
    (`INSERT_UNKNOWN`) and names no side: the face is drawn as the rows are written."""
    insert = insert_of(node.subtype)
    count = len(node.pins)
    if insert is None:
        return INSERT_UNKNOWN, f"{node.id} · {count} contact{'s' if count != 1 else ''}"
    side = SIDE_NAMES[default_side(node.subtype) or "pin_face"]
    return side, f"{node.id} · {count} {insert}{'s' if count != 1 else ''}"


# what the sheet shows: the instruction to set the subtype stays in the Workbench and the Check
# (VIS4-24: the printed sheet told its reader to edit the harness)
INSERT_UNKNOWN = "Insert not known"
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
    below: bool = False  # the face under the box (else beside it)

    @property
    def block_h(self) -> float:
        if self.below and self.fh:
            return self.h + FACE_GAP + self.fh
        return max(self.h, self.fh)


@dataclass
class _Plan:
    """How one line runs: `kind` (`same`: both ends on one column; `direct`; `lane`: round
    below the joints), the gaps of its vertical runs, the end that carries the label."""

    kind: str
    gaps: tuple[int, ...]
    # the labels: (end, gap, room) with end 0 at a, 1 at b; room the "left" or "right" part
    labels: tuple[tuple[int, int, str], ...]
    lane_y: tuple[float, ...] = ()


@dataclass(frozen=True)
class _Run:
    """The vertical run of a line in one gap: the heights where it comes in from the left
    (`left`) and goes out to the right (`right`), and the index of its line."""

    left: tuple[float, ...]
    right: tuple[float, ...]
    k: int

    @property
    def lo(self) -> float:
        return min((*self.left, *self.right))

    @property
    def hi(self) -> float:
        return max((*self.left, *self.right))

    def holds(self, y: float) -> bool:
        return self.lo - 0.5 <= y <= self.hi + 0.5


def _crossings(a: _Run, b: _Run) -> int:
    """How often the runs cross when `a` runs left of `b`: a horizontal of `a` that goes out
    right crosses the run of `b`, a horizontal of `b` that comes in from the left crosses the
    run of `a`."""
    return sum(b.holds(y) for y in a.right) + sum(a.holds(y) for y in b.left)


def channel_order(runs: list[_Run]) -> list[_Run]:
    """The runs of one gap from left to right, with as few crossings as the order can give
    (VIS4-08: before, they were in the order of their top end, and two parallel lines going
    down crossed). A sort by pairs, then neighbours swap while that saves a crossing; ties keep
    the order of the top end, so the same lines always give the same order."""
    base = sorted(runs, key=lambda r: (r.lo, r.hi, r.k))

    def compare(a: _Run, b: _Run) -> int:
        return _crossings(a, b) - _crossings(b, a)

    out = sorted(base, key=cmp_to_key(compare))
    for _ in range(min(len(out), SWAP_ROUNDS)):
        swapped = False
        for i in range(len(out) - 1):
            if _crossings(out[i + 1], out[i]) < _crossings(out[i], out[i + 1]):
                out[i], out[i + 1] = out[i + 1], out[i]
                swapped = True
        if not swapped:
            break
    return out


class _Builder:
    """The steps of `layout`: the ports of each node side, the sizes, the places in their
    columns, the plan of each line, the gaps and their channels, then the points of each line.
    Gap i is the room right of column i (gap -1: left of the first column)."""

    def __init__(
        self,
        ov: Overview,
        faces: bool,
        aspect: float | None = None,
        stretch: float = 1.0,
        below: bool = False,
        room: float = LEGEND_ROOM,
        marks: bool = False,
        sub: float = SUB_SIZE,
        face: float = 1.0,
    ) -> None:
        self.ov, self.faces, self.aspect = ov, faces, aspect
        self.sub, self.face = sub, face
        self.below, self.room = below, room
        self.mark_room = FACE_MARK_ROOM if marks else 0.0
        # larger signals (VIS7-12) take their extra height from the next line's label, not
        # from the gap between them: a label and its signals are 1.25 sizes high under the size
        port = PORT_GAP + (sub - SUB_SIZE) * 1.25 if sub > SUB_SIZE else PORT_GAP
        self.port_gap, self.node_gap = port * stretch, NODE_GAP * stretch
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
        size = _Size(w, HEAD_H + max(ports, 1) * self.port_gap + BOX_PAD / 2)
        if not self.faces:
            return size
        size.below = self.below
        k = self.face  # the whole face is drawn k times larger (R158)
        if n.rows is None:
            size.no_rows = True
            size.fw, size.fh = k * text_width(NO_ROWS, FACE_SIZE), k * FACE_HEAD / 2
            return size
        face = face_places(n.rows, *face_view(n.subtype))
        titles = face_title(n)
        size.face = face
        size.fw = k * max((face.width + 1) * PITCH, *(text_width(t, FACE_SIZE) for t in titles))
        size.fh = k * (FACE_HEAD + 2 * self.mark_room + (face.height + 1) * PITCH)
        return size

    def stack(self) -> None:
        """The top of each node: the columns top down, each centred on the tallest."""
        heights = [
            sum(self.sizes[n.id].block_h for n in col) + self.node_gap * (len(col) - 1)
            for col in self.cols
        ]
        tallest = max(heights, default=0.0)
        for col, h in zip(self.cols, heights, strict=True):
            y = MARGIN + (tallest - h) / 2
            for n in col:
                self.top[n.id] = y
                y += self.sizes[n.id].block_h + self.node_gap

    def centre_y(self, nid: str) -> float:
        return self.top[nid] + self.sizes[nid].h / 2

    def joint_centre_y(self, nid: str) -> float:
        return self.top[nid] + JOINT_HEAD + self.sizes[nid].r

    def place_ports(self, sweep: bool = True) -> None:
        """The ports of each node side, top down in the order of the other ends: first all by
        the middle of the other node; then, from left to right, the joints and the far end
        again by the port of the other end, so that two lines between the same two nodes, or a
        line to a joint and one to the box beside it, keep one order on both sides and do not
        cross (VIS4-08: before, a tie kept the order of the groups); without `sweep`, every
        side once more by the first ports of the other ends. Then a joint port takes the
        height of the box port at its other end when that lies in its circle (VIS4-28: no short
        step just before the joint)."""

        def other_node(e: tuple[int, int]) -> tuple[float, tuple[int, int]]:
            g = self.ov.groups[e[0]]
            return (self.centre_y(g.b if e[1] == 0 else g.a), e)

        def other_port(e: tuple[int, int]) -> tuple[Any, ...]:
            return (self.port_y[e[0], 1 - e[1]], *other_node(e))

        self._place_ports(other_node)
        for side in (MIDDLE, FAR) if sweep else (None,):
            self._place_ports(other_port, side)
        self._level_joint_ports()

    def ports_and_plans(self) -> list[_Plan]:
        """The ports (`place_ports`: the sweep from left to right, or, when that gives more
        crossings in the gaps, every side once more by the first ports of the other ends) and
        the plan of each line."""
        best: tuple[int, dict[tuple[int, int], float], list[_Plan]] | None = None
        tries = (True, False) if len(self.ov.groups) <= MAX_TRIED_GROUPS else (True,)
        for sweep in tries:
            self.place_ports(sweep)
            plans = [self.plan(k, g) for k, g in enumerate(self.ov.groups)]
            self.lanes(plans)
            cost = self.gap_crossings(plans) if len(tries) > 1 else 0
            if best is None or cost < best[0]:
                best = (cost, dict(self.port_y), plans)
        assert best is not None
        self.port_y = best[1]
        return best[2]

    def gap_crossings(self, plans: list[_Plan]) -> int:
        """The crossings of the vertical runs in the gaps, each gap in its `channel_order`."""
        runs: dict[int, list[_Run]] = defaultdict(list)
        for k, (g, p) in enumerate(zip(self.ov.groups, plans, strict=True)):
            for gap, run in zip(p.gaps, self.runs(k, g, p), strict=True):
                runs[gap].append(run)
        total = 0
        for used in runs.values():
            order = channel_order(used)
            for i, a in enumerate(order):
                total += sum(_crossings(a, b) for b in order[i + 1 :])
        return total

    def _place_ports(
        self, key: Callable[[tuple[int, int]], tuple[Any, ...]], side: str | None = None
    ) -> None:
        for (nid, _side), here in self.ends.items():
            if side is not None and self.nodes[nid].side != side:
                continue
            here.sort(key=key)
            n = len(here)
            for i, e in enumerate(here):
                if self.nodes[nid].joint:
                    y = self.joint_centre_y(nid) + (i - (n - 1) / 2) * JOINT_GAP
                else:
                    y = self.top[nid] + HEAD_H + (i + 0.5) * self.port_gap
                self.port_y[e] = y

    def _level_joint_ports(self) -> None:
        """A port of a joint moves to the height of the box port at the other end of its line
        when that is inside the circle and stays half a JOINT_GAP from the other ports of the
        side: the line then runs straight into the joint (VIS4-28)."""
        for (nid, _side), here in self.ends.items():
            if not self.nodes[nid].joint:
                continue
            cy, r = self.joint_centre_y(nid), self.sizes[nid].r
            for i, e in enumerate(here):
                g = self.ov.groups[e[0]]
                if self.nodes[g.b if e[1] == 0 else g.a].joint:
                    continue
                want = self.port_y[e[0], 1 - e[1]]
                if abs(want - cy) > r - JOINT_ENTER or abs(want - self.port_y[e]) >= JOINT_GAP:
                    continue
                lo = self.port_y[here[i - 1]] + JOINT_GAP / 2 if i else -math.inf
                hi = self.port_y[here[i + 1]] - JOINT_GAP / 2 if i + 1 < len(here) else math.inf
                if lo <= want <= hi:
                    self.port_y[e] = want

    # -- the plan of each line

    def blocked(self, y: float) -> bool:
        """True when a horizontal run at `y` through the joints would cross a joint."""
        return any(
            abs(y - self.joint_centre_y(n.id)) < self.sizes[n.id].r + JOINT_CLEAR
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
        ends = [e for e, n in ((0, a), (1, b)) if not n.joint] or [0]
        labels = []
        for end in ends:
            node, side = (g.a, sa) if end == 0 else (g.b, sb)
            col = self.col_of[node]
            gap, room = (col, "left") if side == "right" else (col - 1, "right")
            labels.append((end, gap, room))
        return _Plan(kind, gaps, tuple(labels))

    def runs(self, k: int, g: WireGroup, p: _Plan) -> list[_Run]:
        """The vertical run of line `k` in each of its gaps (`p.gaps`), with the heights at
        which it comes in from the left and goes out to the right."""
        ya, yb = self.port_y[k, 0], self.port_y[k, 1]
        if p.kind == "lane":
            lane = p.lane_y[0]
            return [_Run((ya,), (lane,), k), _Run((lane,), (yb,), k)]
        if p.kind == "same":  # both ends on one side of one column: a loop into the gap
            if self.port_side(g.a, g.b) == "right":
                return [_Run((ya, yb), (), k)]
            return [_Run((), (ya, yb), k)]
        return [_Run((ya,), (yb,), k)]

    def touches_joint(self, k: int) -> bool:
        g = self.ov.groups[k]
        return self.nodes[g.a].joint or self.nodes[g.b].joint

    def lanes(self, plans: list[_Plan]) -> None:
        middle = [n for n in self.ov.nodes if n.side == MIDDLE]
        bottom = max((self.top[n.id] + self.sizes[n.id].h for n in middle), default=0.0)
        j = 0
        for p in plans:
            if p.kind == "lane":
                p.lane_y = (bottom + NODE_GAP / 2 + j * CHANNEL_GAP,)
                j += 1

    # -- the columns, the gaps and their channels

    def columns(self, plans: list[_Plan], extra: float = 0.0) -> None:
        """The x of each column and channel; `extra`: more room in each gap between two
        columns (the channels move to its middle)."""
        self.col_x, self.col_w, self.box_w, self.face_room = [], [], [], []
        self.channel_x = {}
        groups = self.ov.groups
        rooms: dict[tuple[int, str], float] = defaultdict(float)
        runs: dict[int, list[_Run]] = defaultdict(list)
        for k, (g, p) in enumerate(zip(groups, plans, strict=True)):
            w = label_width(g, self.sub)
            for _end, gap, part in p.labels:
                rooms[gap, part] = max(rooms[gap, part], w)
            for gap, run in zip(p.gaps, self.runs(k, g, p), strict=True):
                runs[gap].append(run)
        middle = next((c for c, col in enumerate(self.cols) if col[0].side == MIDDLE), None)
        clear = max((self.sizes[n.id].r for n in self.ov.nodes if n.joint), default=0.0)
        last = len(self.cols) - 1
        x = MARGIN
        for gap in range(-1, last + 1):
            if gap >= 0:
                col = self.cols[gap]
                self.col_x.append(x)
                self.box_w.append(max(self.sizes[n.id].w for n in col))
                faces = [self.sizes[n.id].fw for n in col if self.sizes[n.id].fw]
                if self.below:  # the faces under the boxes: the column as wide as the widest
                    self.face_room.append(0.0)
                    self.col_w.append(max([self.box_w[-1], *faces]))
                else:
                    room = max(faces) + FACE_GAP if faces and col[0].side != MIDDLE else 0.0
                    self.face_room.append(room)
                    self.col_w.append(self.box_w[-1] + room)
                x += self.col_w[-1]
            used = runs.get(gap, [])
            left, right = rooms.get((gap, "left"), 0.0), rooms.get((gap, "right"), 0.0)
            between = 0 <= gap < last
            more = extra if between else 0.0
            start = x + LABEL_PAD + (left + LABEL_PAD if left else 0.0) + more / 2
            # the joints left of the gap (after) or right of it (before)
            side = None if middle is None else {middle: "after", middle - 1: "before"}.get(gap)
            end = self.channels(gap, used, x, start, clear if side else 0.0, side)
            need = end - x + LABEL_PAD + more / 2
            need += right + LABEL_PAD if right else 0.0
            if between or used or left or right:
                x += max(need, GAP_MIN + more) if between else need
        self.width = x + MARGIN

    def channels(
        self, gap: int, used: list[_Run], x: float, start: float, clear: float, side: str | None
    ) -> float:
        """The x of each vertical run of gap `gap` (which starts at `x`; the first run at
        `start`), in `channel_order`; returns where the runs end. A run of a line that does not
        enter a joint keeps `clear` (a joint radius) from the joint column on `side` (`after`:
        the joints are left of the gap, `before`: right of it), so that its bends never sit at
        a joint (VIS4-08)."""
        prev, end = -math.inf, start
        for run in channel_order(used):
            free = not self.touches_joint(run.k)
            at = max(start, prev + CHANNEL_GAP)
            if free and side == "after":
                at = max(at, x + clear)
            self.channel_x[run.k, gap] = prev = at
            end = max(end, at + (clear if free and side == "before" else 0.0))
        return end

    def natural_height(self, plans: list[_Plan]) -> float:
        bottoms = [self.top[n.id] + self.sizes[n.id].block_h for n in self.ov.nodes]
        bottoms += [p.lane_y[0] for p in plans if p.lane_y]
        return max(bottoms, default=0.0) + MARGIN + self.room

    # -- the places and the routes

    def box_x(self, n: Node) -> float:
        c = self.col_of[n.id]
        if n.side == MIDDLE:
            return self.col_x[c] + (self.col_w[c] - self.sizes[n.id].w) / 2
        if n.side == NEAR:  # against the gap that its lines go into
            return self.col_x[c] + self.col_w[c] - self.box_w[c]
        return self.col_x[c]

    def place(self, n: Node) -> Place:
        size, c = self.sizes[n.id], self.col_of[n.id]
        x, y = self.box_x(n), self.top[n.id]
        w = size.w if n.joint else self.box_w[c]
        face_box = None
        if size.fw and self.below:  # under the box, on the side of its lines
            fx = x + w - size.fw if n.side == NEAR else x
            face_box = (fx, y + size.h + FACE_GAP, size.fw, size.fh)
        elif size.fw:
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
        w = label_width(g, self.sub)
        labels = []
        for end, _gap, _room in p.labels:
            px, py = pa if end == 0 else pb
            side = sa if end == 0 else sb
            labels.append((px + LABEL_PAD if side == "right" else px - LABEL_PAD - w, py))
        return Route(g, _simplified(points), tuple(labels))

    def build(self) -> Layout:
        ov = self.ov
        for k, g in enumerate(ov.groups):
            self.ends[g.a, self.port_side(g.a, g.b)].append((k, 0))
            self.ends[g.b, self.port_side(g.b, g.a)].append((k, 1))
        self.sizes = {n.id: self.size(n) for n in ov.nodes}
        self.stack()
        plans = self.ports_and_plans()
        self.columns(plans)
        if self.aspect:  # widen the gaps until the picture has the shape of the page
            height = self.natural_height(plans)
            between = max(len(self.cols) - 1, 1)
            extra = (self.aspect * height - self.width) / between
            if extra > 0:
                self.columns(plans, extra)
        places = tuple(self.place(n) for n in ov.nodes)
        by_id = {p.node.id: p for p in places}
        routes = tuple(
            self.route(k, g, p, by_id)
            for k, (g, p) in enumerate(zip(ov.groups, plans, strict=True))
        )
        bottoms = [
            max(p.y + p.height, p.face_box[1] + p.face_box[3] if p.face_box else 0.0)
            for p in places
        ]
        bottoms += [p.lane_y[0] for p in plans if p.lane_y]
        height = max(bottoms, default=0.0) + MARGIN
        return Layout(ov, places, routes, self.width, height, self.mark_room, self.sub, self.face)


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


def layout(
    ov: Overview,
    faces: bool = False,
    aspect: float | None = None,
    room: float = LEGEND_ROOM,
    marks: bool = False,
    sub: float = SUB_SIZE,
    face: float = 1.0,
) -> Layout:
    """The places of the overview (see the module text). `faces`: room for the pin face of each
    connector (the PDF); the Workbench shows the face in the Inspector. `aspect`: the width over
    the height of the page, and `room` the height kept under the picture for its legend. The
    picture is laid out for the room of the page (VIS4-07: before, a wide picture was fitted by
    its width and left a third of the sheet empty): a picture that is wider than the page gets
    more room between its lines and boxes (at most MAX_STRETCH times) until it has the shape of
    the page, and one that is taller gets wider gaps between its columns. With faces, the faces
    sit beside their boxes or under them, whichever lets the picture be printed larger. `marks`:
    room above and under the pins of each face for class marks beside the face (R130). `sub`: the
    size of the signals under the label of a line (`Layout.sub_size`). `face`: how much larger
    each pin face is drawn (`Layout.face_scale`)."""
    if not aspect:
        return _Builder(ov, faces, marks=marks, sub=sub, face=face).build()
    best: tuple[float, Layout] | None = None
    for below in (False, True) if faces else (False,):
        lay = _filled(ov, faces, aspect, below, room, marks, sub, face)
        scale = min(aspect / lay.width, 1.0 / (lay.height + room))  # the size on the page
        if best is None or scale > best[0] * 1.01:
            best = (scale, lay)
    assert best is not None
    return best[1]


def _filled(
    ov: Overview,
    faces: bool,
    aspect: float,
    below: bool,
    room: float,
    marks: bool = False,
    sub: float = SUB_SIZE,
    face: float = 1.0,
) -> Layout:
    """The layout with more room between lines and boxes until it has the shape of the page."""
    stretch = 1.0
    lay = _Builder(ov, faces, aspect, stretch, below, room, marks, sub, face).build()
    for _ in range(FILL_ROUNDS):
        ratio = lay.width / (lay.height + room)
        if ratio <= aspect * 1.02 or stretch >= MAX_STRETCH:
            break
        stretch = min(stretch * ratio / aspect, MAX_STRETCH)
        lay = _Builder(ov, faces, aspect, stretch, below, room, marks, sub, face).build()
    return lay


def label_width(g: WireGroup, sub: float = SUB_SIZE) -> float:
    """The room of the label of a line: its count and class, and its signals under it (at
    the size `sub`)."""
    return max(text_width(g.text, LINE_SIZE), text_width(g.sub, sub))


def sub_gap(sub: float) -> float:
    """From the middle of a label to the middle of its signals at the size `sub`: SUB_GAP,
    and as much lower as larger signals are half higher (their tops keep their gap)."""
    return SUB_GAP + (sub - SUB_SIZE) / 2


__all__ = [
    "CLASSES",
    "CLASS_MARKS",
    "FACE_MARK_ROOM",
    "CLASS_WORDS",
    "FAR",
    "INSERT_UNKNOWN",
    "ITEM_NOTE",
    "MIDDLE",
    "NEAR",
    "NO_ROWS",
    "NO_SIGNAL",
    "POWER",
    "RETURN",
    "SHIELD",
    "SIDE_NAMES",
    "SIGNAL",
    "UNKNOWN",
    "Layout",
    "Node",
    "Overview",
    "Place",
    "Port",
    "Route",
    "WireGroup",
    "face_title",
    "label_width",
    "sub_gap",
    "net_classes",
    "role_class",
    "sides",
    "text_width",
    "item_note",
    "layout",
    "overview",
    "wire_signal",
]
