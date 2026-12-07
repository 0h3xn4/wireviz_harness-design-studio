# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The electrical checks of a set-up: power against return, outputs on one net, remote sense
(design of 5.5.0, `docs/ait/DESIGN_5.5_GSE.md`, section 7.2, part D).

  net-power-return  a net that joins a pin of role power with a pin of role return or ground
                    (a short of a supply, or a reversed polarity)
  net-outputs       a net with two pins whose direction is set to `out` (two supply outputs tied
                    together, or two drivers), across the harnesses that meet at a device pin;
                    a net with a wire made for an interface is left to `direction-conflict`
  sense-far-end     a sense pin (`SNSn+`, `core/ground.py`) whose net does not end on the same
                    device connector as the net of its output (`OUTn+`)

They judge **set-up nets**: the nets of every harness (`core/nets.py`), joined where their ends plug
into the same device pin. An end that plugs into nothing is the harness connector's own pin (a test
plug). The pass-through of a flange or a breakout box (part C of the design) is not in this module:
a set-up net stops at a device pin. The rules run on flight and ground items alike and read only
fields of format 5: the role of a pin (`links.effective_role`: the role set, else the one read
from the signal), the direction *set* on a pin (`Pin.direction`; never guessed from a name or a
type, so a project whose pins carry no direction gets no finding of `net-outputs`), and the pin
names. They change nothing.

`unchecked` gives the notes of the design (an output that reaches no input, local sensing, a sense
pin with no output of its name); `rules._unchecked` calls it. The rules are `POWER_RULES`, spliced
into `rules.RULES` after the electrical rules of 4.2.0.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from harness_design_studio.core.ground import pin_name, sense_pairs, sensed_output
from harness_design_studio.core.model import Connector, Pin, Project
from harness_design_studio.core.model.physical import SPLICE_ROLE
from harness_design_studio.core.ports import natural_key

from .base import Hit, Rule
from .electrical import drawn_nets

POWER = "power"
RETURNS = ("return", "ground", "signal_ground")  # `signal_ground` is treated as `ground` (D-242)
OUT, IN = "out", "in"
SHOWN = 5  # how many pins a note names: no result depends on it

Node = tuple[str, ...]


@dataclass(frozen=True)
class SetupEnd:
    """An end of a set-up net: a pin of a device connector, or the pin of a harness connector that
    plugs into nothing (`device` False)."""

    connector: Connector
    pin: Pin
    device: bool

    @property
    def ref(self) -> str:
        return f"{self.connector.id}.{self.pin.id}"

    @property
    def unit(self) -> str:
        return self.connector.unit_id or ""

    def text(self, role: str = "") -> str:
        words = [x for x in (self.pin.signal, role) if x]
        tail = f" ({', '.join(words)})" if words else ""
        return f"pin {self.pin.id} of {self.connector.id}{tail}"


@dataclass(frozen=True)
class SetupNet:
    """A net across harnesses: its ends (sorted by connector and pin) and its wires as (harness,
    wire) pairs (sorted)."""

    ends: tuple[SetupEnd, ...]
    wires: tuple[tuple[str, str], ...]

    @property
    def harnesses(self) -> tuple[str, ...]:
        return tuple(sorted({h for h, _w in self.wires}, key=natural_key))

    @property
    def first(self) -> tuple[str, str]:
        return self.wires[0]

    def where(self) -> str:
        """`Wire W001-002 in W001 joins`, or `The wires W001-001 and W002-003 in W001 and W002
        join`."""
        ids = sorted((w for _h, w in self.wires), key=natural_key)
        if len(ids) == 1:
            return f"Wire {ids[0]} in {self.wires[0][0]} joins"
        shown = ids if len(ids) <= SHOWN else [*ids[:SHOWN], f"{len(ids) - SHOWN} more"]
        return f"The wires {_and(shown)} in {_and(list(self.harnesses))} join"


def _and(items: Sequence[str]) -> str:
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def setup_nets(project: Project) -> list[SetupNet]:
    """Every set-up net of the project (see the module), in the order of its first wire. The pins
    of a harness are joined as `nets.harness_nets` joins them (a wire joins its two pins, a pin
    joins every wire on it; a pin of a splice is a node, any other pin an end), worked out here in
    one pass over all harnesses so that a large project stays fast."""
    parent: dict[Node, Node] = {}

    def find(x: Node) -> Node:
        root = parent.setdefault(x, x)
        if root == x:
            return x
        path = [x]
        while parent[root] != root:
            path.append(root)
            root = parent[root]
        for y in path:
            parent[y] = root
        return root

    def union(a: Node, b: Node) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)

    keys: dict[str, tuple[object, ...]] = {}

    def nk(text: str) -> tuple[object, ...]:
        k = keys.get(text)
        if k is None:
            k = keys[text] = natural_key(text)
        return k

    box_pins: dict[str, dict[str, Pin]] = {}

    def box_pin(box: Connector, pin_id: str) -> Pin | None:
        found = box_pins.get(box.id)
        if found is None:
            found = box_pins[box.id] = {p.id: p for p in box.pins}
        return found.get(pin_id)

    ends: dict[Node, SetupEnd] = {}
    wires: list[tuple[Node, tuple[str, str]]] = []
    for h in sorted(project.harnesses.values(), key=lambda x: x.id):
        connectors = {c.id: c for c in h.connectors}
        cable_pins: dict[str, dict[str, Pin]] = {}
        for w in h.wires:
            here: Node = ("h", h.id, w.from_connector, w.from_pin)
            union(here, ("h", h.id, w.to_connector, w.to_pin))
            wires.append((here, (h.id, w.id)))
            for cid, pid in ((w.from_connector, w.from_pin), (w.to_connector, w.to_pin)):
                node: Node = ("h", h.id, cid, pid)
                cable = connectors.get(cid)
                if cable is None or cable.role == SPLICE_ROLE:
                    continue  # a splice pin is a node; a missing connector is wire-dangling's
                if cable.mates_with:
                    box = project.connectors.get(cable.mates_with)
                    pin = box_pin(box, pid) if box is not None else None
                    if box is not None and pin is not None:
                        dev: Node = ("d", box.id, pid)
                        union(node, dev)
                        ends.setdefault(dev, SetupEnd(box, pin, True))
                    continue  # else: plugs into a connector that is not there, or a pin it has not
                own = cable_pins.setdefault(cid, {p.id: p for p in cable.pins}).get(pid)
                if own is not None:
                    ends.setdefault(node, SetupEnd(cable, own, False))
    grouped_ends: dict[Node, list[SetupEnd]] = {}
    grouped_wires: dict[Node, list[tuple[str, str]]] = {}
    for node, e in ends.items():
        grouped_ends.setdefault(find(node), []).append(e)
    for node, hw in wires:
        grouped_wires.setdefault(find(node), []).append(hw)

    def end_order(e: SetupEnd) -> tuple[object, ...]:
        return (nk(e.connector.id), nk(e.pin.id))

    def wire_order(x: tuple[str, str]) -> tuple[object, ...]:
        return (nk(x[0]), nk(x[1]))

    out = [
        SetupNet(
            tuple(sorted(grouped_ends.get(root, []), key=end_order)),
            tuple(sorted(ws, key=wire_order)),
        )
        for root, ws in grouped_wires.items()
    ]
    return sorted(out, key=lambda n: wire_order(n.first))


class _Roles:
    """The role of each pin (`links.effective_role`), with the signal index made once."""

    def __init__(self, project: Project) -> None:
        from harness_design_studio.core.links import signal_index  # local: links reaches the rules

        self.project = project
        self.index = signal_index(project)

    def __call__(self, e: SetupEnd) -> str:
        from harness_design_studio.core.links import effective_role

        return effective_role(e.pin, self.project, e.connector, self.index)


# ---- net-power-return ------------------------------------------------------------------------------


def _net_power_return(project: Project) -> Iterator[Hit]:
    role = _Roles(project)
    for net in setup_nets(project):
        roles = {e.ref: role(e) for e in net.ends}
        powers = [e for e in net.ends if roles[e.ref] == POWER]
        backs = [e for e in net.ends if roles[e.ref] in RETURNS]
        if not powers or not backs:
            continue
        a, b = powers[0], backs[0]
        more = len(powers) + len(backs) - 2
        tail = f" (and {more} more pin{'s' if more > 1 else ''} of these roles)" if more else ""
        h, w = net.first
        yield Hit(
            w,
            f"{net.where()} {a.text(POWER)} with {b.text(roles[b.ref])}{tail}: a short of the "
            "supply, or a reversed polarity",
            key=f"{h}.{w}.{a.ref}+{b.ref}",
        )


# ---- net-outputs -----------------------------------------------------------------------------------


def _left_to_wire_direction(project: Project) -> set[frozenset[tuple[str, str]]]:
    """The wires of each net that `wire-direction` already reports as two outputs on one harness:
    `net-outputs` does not report the same fault twice."""
    return {
        frozenset((n.harness.id, w) for w in n.net.wires)
        for n in drawn_nets(project)
        if n.verdict == "outputs"
    }


def _with_interface(project: Project) -> set[tuple[str, str]]:
    """The (harness, wire) of every wire made for an interface: the directions of such a wire are
    judged by `direction-conflict` and the independent verifier from the interface types."""
    return {
        (h.id, w.id)
        for h in project.harnesses.values()
        for w in h.wires
        if w.interface_id and w.interface_id in project.interfaces
    }


def _outputs_set(project: Project) -> int:
    """How many pins of device connectors and of harness connectors have the direction Out set."""
    boxes = sum(p.direction == OUT for c in project.connectors.values() for p in c.pins)
    cables = sum(
        p.direction == OUT for h in project.harnesses.values() for c in h.connectors for p in c.pins
    )
    return boxes + cables


def _net_outputs(project: Project) -> Iterator[Hit]:
    if _outputs_set(project) < 2:
        return  # no net can hold two outputs: nothing to work out
    reported = _left_to_wire_direction(project)
    typed = _with_interface(project)
    role = _Roles(project)
    for net in setup_nets(project):
        outs = [e for e in net.ends if e.pin.direction == OUT]
        if len(outs) < 2 or frozenset(net.wires) in reported:
            continue
        if any(w in typed for w in net.wires):
            continue
        roles = [role(e) for e in outs]
        power = all(r == POWER for r in roles)
        what = "power outputs" if power else "outputs"
        why = "two supplies tied together" if power else "they drive against each other"
        h, w = net.first
        shown = [e.text(r) for e, r in zip(outs, roles, strict=True)]
        yield Hit(
            w,
            f"{net.where()} {len(outs)} {what}: {_and(shown)}: {why}",
            key=f"{h}.{w}.{'+'.join(e.ref for e in outs)}",
        )


# ---- sense-far-end ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Sense:
    """A sense pin of a device connector, the output pin it senses (None: no pin of that name),
    and the far ends of their nets: the ends on another device than the supply (None: the pin is
    not wired). `local` is local sensing: the sense net ends on the supply itself, or it is the
    net of its output (a jumper at the supply)."""

    connector: Connector
    sense: Pin
    output: Pin | None
    sense_far: tuple[SetupEnd, ...] | None
    output_far: tuple[SetupEnd, ...] | None
    same_net: bool = False

    @property
    def local(self) -> bool:
        return self.sense_far is not None and (not self.sense_far or self.same_net)

    @property
    def key(self) -> str:
        return f"{self.connector.id}.{self.sense.id}"

    def name(self, pin: Pin) -> str:
        return f"{pin_name(pin)} of {self.connector.unit_id or self.connector.id}"


def senses(project: Project) -> list[Sense]:
    """Every sense pin of a device connector, in the order of connectors and pins."""
    with_sense = [
        c
        for c in sorted(project.connectors.values(), key=lambda x: natural_key(x.id))
        if c.unit_id and sense_pairs(c)
    ]
    if not with_sense:
        return []
    nets = setup_nets(project)
    net_of = {e.ref: n for n in nets for e in n.ends if e.device}
    out = []

    def far(c: Connector, pin: Pin | None) -> tuple[SetupEnd, ...] | None:
        net = net_of.get(f"{c.id}.{pin.id}") if pin is not None else None
        if net is None:
            return None
        return tuple(e for e in net.ends if e.unit != (c.unit_id or "") or not e.device)

    for c in with_sense:
        for s, o in sense_pairs(c):
            ns = net_of.get(f"{c.id}.{s.id}")
            same = o is not None and ns is not None and ns is net_of.get(f"{c.id}.{o.id}")
            out.append(Sense(c, s, o, far(c, s), far(c, o), same))
    return out


def _refs(ends: Sequence[SetupEnd]) -> str:
    refs = [e.ref for e in ends]
    shown = refs if len(refs) <= SHOWN else [*refs[:SHOWN], f"{len(refs) - SHOWN} more"]
    return _and(shown)


def _sense_far_end(project: Project) -> Iterator[Hit]:
    for s in senses(project):
        if s.output is None or not s.sense_far or s.local:
            continue  # not paired, not wired, or local sensing: a note, not a finding
        if not s.output_far:
            title = (
                f"{s.name(s.sense)} ends at {_refs(s.sense_far)}, but {pin_name(s.output)} reaches "
                "no other device"
            )
        elif {e.connector.id for e in s.sense_far} & {e.connector.id for e in s.output_far}:
            continue
        else:
            title = (
                f"{s.name(s.sense)} ends at {_refs(s.sense_far)}, {pin_name(s.output)} ends at "
                f"{_refs(s.output_far)}: the sense line does not end where its output does"
            )
        yield Hit(s.connector.id, title, key=s.key)


# ---- the notes -------------------------------------------------------------------------------------


def _listed(items: Sequence[str]) -> str:
    more = len(items) - SHOWN
    return ", ".join(items[:SHOWN]) + (f" and {more} more" if more > 0 else "")


def _output_notes(project: Project) -> Iterator[Hit]:
    if not any(p.direction == OUT for c in project.connectors.values() for p in c.pins):
        return
    role = _Roles(project)
    lonely = []
    for net in setup_nets(project):
        if any(e.pin.direction == IN for e in net.ends):
            continue
        for e in net.ends:
            if e.device and e.pin.direction == OUT and role(e) == POWER:
                lonely.append(f"{pin_name(e.pin)} of {e.unit or e.connector.id} ({e.ref})")
    if lonely:
        yield Hit(
            "output-no-input",
            f"{len(lonely)} power output(s) reach no input: {_listed(lonely)} (no pin of the net "
            "has the direction In)",
        )


def _sense_notes(project: Project) -> Iterator[Hit]:
    local, unpaired = [], []
    for s in senses(project):
        if s.sense_far is None:
            continue  # the sense pin is not wired: nothing to judge
        if s.output is None:
            target = sensed_output(pin_name(s.sense)) or ""
            unpaired.append(f"{s.name(s.sense)} ({s.key}; no pin {target} on {s.connector.id})")
        elif s.local:
            local.append(f"{s.name(s.sense)} ({s.key})")
    if local:
        yield Hit(
            "sense-local",
            f"Local sensing: {_listed(local)} end(s) on the supply itself, so the far end was not "
            "checked",
        )
    if unpaired:
        yield Hit(
            "sense-unpaired",
            f"Sense pins with no output of their name, so their far end was not checked: "
            f"{_listed(unpaired)}",
        )


def unchecked(project: Project) -> Iterator[Hit]:
    """The notes of `unchecked-config` for the rules of this module (object IDs `output-no-input`,
    `sense-local`, `sense-unpaired`): only where pins carry a set direction or a sense name, so
    that a project without such data keeps its written files."""
    yield from _output_notes(project)
    yield from _sense_notes(project)


# ---- the rules -------------------------------------------------------------------------------------

POWER_RULES: tuple[Rule, ...] = (
    Rule("net-power-return", "error", "Power against return",
         "A net that joins a power pin with a return or ground pin shorts the supply, or reverses its polarity.",
         "Move the wire to a pin that fits, or correct the role of the pin (Devices tab).",
         _net_power_return, deviation=True),
    Rule("net-outputs", "error", "Outputs on one net",
         "Two outputs on one net drive against each other; two supply outputs tied together can damage both supplies.",
         "Move a wire so that the net has one output, or correct the direction of the pin (Devices tab).",
         _net_outputs, deviation=True),
    Rule("sense-far-end", "warning", "Remote sense lines",
         "A sense line that does not end where its output ends makes the supply regulate the voltage at the wrong point.",
         "Wire the sense pin to the same connector as its output at the load (SNS1+ next to OUT1+), or waive the finding with a reason.",
         _sense_far_end),
)  # fmt: skip
