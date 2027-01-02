# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The electrical rules of the archive (`drc/electrical.py`) and its link rules, on a WireViz
harness and its sidecar. A link of the archive is, here, the WireViz pin mates (`-->`) between two
connectors; a whole-connector mate (`==>`) pairs no pins and is not checked.

  pair-untwisted     two wires that join the same two connectors and carry the two signals of a
                     pair (names that differ only by the endings + and -, P and N, H and L) and
                     have no common sidecar `twisted_group`
  signal-unshielded  a wire whose signal `config/emc.json` `shielded_signals` names, in a cable
                     with no shield
  level-conflict     a net, or a pin mate, that joins two pin levels the project keeps apart
                     (`config/segregation.json` `level_pairs_to_separate`)
  power-return-short  a net (through pins, splices and joints) that joins a pin of role power
                     with a pin of role return, ground or signal_ground (sidecar roles only)
  joint-unmarked     a box connector that looks like a solder joint (a WireViz type or subtype
                     with "solder joint" or "splice", or pins that are all IN<n> and OUT<n>)
                     without the sidecar `joint`: its nets stop at its pins, so
                     power-return-short lists it as not checked (HF6-05)
  wire-direction     a net that joins two outputs, or only inputs; a passive pin (sidecar
                     direction `passive`, a contact of a switch or a loop) never drives, so it
                     is no output and a net with one is never "only inputs" (R104 TPL-14). The
                     pins of one box connector with the same signal name are one output (two
                     contacts of a supply in parallel), and a net with a pin of role return,
                     ground or signal_ground is not judged for two outputs (HF6-02). A net
                     whose pins all carry the name of one line of a link the harness builds
                     (`diagram_rules.link_line_pins`: New harness… names the pins after the
                     lines), with no direction stated, is not checked: the name is the line's,
                     not the pin's direction
  wire-signal-mismatch  a wire whose two end pins both have a signal name, and the names are
                     neither the same nor the two ends of one line (UART_TX and UART_RX): a
                     crossed pair or a row shifted by one; and a net through a splice or a
                     joint whose box pins carry names that are not all one line (the same
                     name, or the two ends of one line). Names are compared as
                     `hds.signal_names` reads them, with the naming of the project
                     (`config/naming.json`) and the partner name (`mates_device`); also a
                     key of `devices` in naming.json that names no device of the project
                     (a saved harness only: no block of its folder's diagram, no
                     `mates_device` of a sidecar there; HF3-21)
  wire-end-open      a wire with an end on no connector (a flying lead, or an end not wired yet)
  link-unpaired         a pin with a signal (not of role spare) on a connector with pin mates,
                        that no pin mate pairs
  link-direction        a WireViz pin mate (`-->`) that joins two outputs or two inputs
  link-signal-mismatch  a pin mate that pairs a named pin with a pin without a name, or two
                        names that are neither the same nor the two ends of one line (TX, RX)
  link-power-return     the pin mates of two connectors that pair power (pin role) but no
                        return or ground; two power signals of a pair (HTR+, HTR-) are a loop

Directions: a direction the sidecar states (`direction` of a pin) is a fact, and a conflict of
stated directions is an ERROR. Where a pin states none, a transmit or receive word of its signal
name (TX, RX, DOUT, DIN, MOSI, MISO ...) is read as out or in; a conflict that rests on such a
reading is a WARNING, which a waiver can accept.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Sequence

from hds.adapter import ConnectorView, WireView
from hds.pin_rows import natural_key
from hds.signal_names import device_key, naming_hint, partner_relation

from .context import (
    PAIR_SUFFIXES,
    Ctx,
    Direction,
    Net,
    Node,
    Out,
    Rule,
    and_list,
    level_voltage,
    level_word,
    pin_ref,
    signal_relation,
)
from .diagram_rules import link_line_pins

# ---- pair-untwisted ------------------------------------------------------------------------------


def name_pair(a: str, b: str) -> str | None:
    """The name two signals share when they differ only by the two endings of a row (`TX+` and
    `TX-` give `TX`), compared exactly; None when they do not, or nothing is left in front."""
    for x, y in PAIR_SUFFIXES:
        for p, q in ((x, y), (y, x)):
            if a.endswith(p) and b.endswith(q):
                base = a[: -len(p)]
                if base and base == b[: -len(q)]:
                    return base
    return None


# each ending of `PAIR_SUFFIXES` and the other ending of its row
_OTHER_END: dict[str, str] = {p: q for x, y in PAIR_SUFFIXES for p, q in ((x, y), (y, x))}
assert all(len(e) == 1 for e in _OTHER_END) and len(_OTHER_END) == 2 * len(PAIR_SUFFIXES), (
    "the endings of a pair are single, distinct characters (partner_name relies on it)"
)


def partner_name(signal: str) -> str | None:
    """The one signal name that `name_pair` pairs with `signal` (`TX+` -> `TX-`, `CANH` ->
    `CANL`); None when it pairs with none (no ending of a row, or nothing in front of it)."""
    other = _OTHER_END.get(signal[-1:])
    if other is None or len(signal) < 2:
        return None
    return signal[:-1] + other


def _pair_names(
    ctx: Ctx, ends: frozenset[str], group: Sequence[WireView]
) -> tuple[dict[str, dict[str, str]], dict[str, set[tuple[str, str]]], dict[str, dict[str, int]]]:
    """For each of the two connectors of a group of wires: the signal of each wire there, the
    pairs of wires whose signals there are the two signals of a pair, and how many such
    partners each wire has there."""
    at: dict[str, dict[str, str]] = {c: {} for c in ends}
    for w in group:
        for cid, pid in ((w.from_connector, w.from_pin), (w.to_connector, w.to_pin)):
            sig = ctx.signal_of(cid, pid)
            if cid is not None and sig:
                at[cid][w.id] = sig
    found: dict[str, set[tuple[str, str]]] = {c: set() for c in ends}
    partners: dict[str, dict[str, int]] = {c: defaultdict(int) for c in ends}
    for c in ends:
        here = [w.id for w in group if w.id in at[c]]
        # SPD-03: by an index of the signals, not every two wires (`name_pair`): each ending is
        # one character of one row, so a signal has at most one partner name (`partner_name`)
        where: dict[str, list[int]] = defaultdict(list)
        for i, a in enumerate(here):
            where[at[c][a]].append(i)
        for i, a in enumerate(here):
            want = partner_name(at[c][a])
            if want is None:
                continue
            for j in where.get(want, ()):
                if j > i:  # each two wires once, in the order of `group`, as `name_pair` did
                    b = here[j]
                    found[c].add((a, b))
                    partners[c][a] += 1
                    partners[c][b] += 1
    return at, found, partners


def _group_pairs(
    ctx: Ctx, ends: frozenset[str], group: Sequence[WireView]
) -> list[tuple[WireView, WireView, str, str]]:
    """The pairs of a group of wires between the same two connectors (see `signal_pairs`)."""
    at, found, partners = _pair_names(ctx, ends, group)
    wire = {w.id: w for w in group}
    conns = sorted(ends, key=natural_key)
    out = []
    for a, b in sorted({k for c in conns for k in found[c]}):
        both = [c for c in conns if a in at[c] and b in at[c]]
        if all((a, b) in found[c] and partners[c][a] == 1 and partners[c][b] == 1 for c in both):
            first = both[0]
            out.append((wire[a], wire[b], at[first][a], at[first][b]))
    return out


def signal_pairs(ctx: Ctx) -> list[tuple[WireView, WireView, str, str]]:
    """Two wires that join the same two connectors and, at each end where both have a signal,
    carry the two signals of a pair; a wire that could pair with two others at one connector is in
    no pair. (wire a, wire b, signal a, signal b), by wire."""
    by_ends: dict[frozenset[str], list[WireView]] = defaultdict(list)
    for w in ctx.conductors():
        if w.from_connector and w.to_connector and w.from_connector != w.to_connector:
            by_ends[frozenset((w.from_connector, w.to_connector))].append(w)
    out = []
    for ends, group in by_ends.items():
        if len(group) >= 2:
            out += _group_pairs(ctx, ends, sorted(group, key=lambda w: natural_key(w.id)))
    return sorted(out, key=lambda p: (natural_key(p[0].id), natural_key(p[1].id)))


def _pair_untwisted(ctx: Ctx, out: Out) -> None:
    for a, b, sa, sb in signal_pairs(ctx):
        ga, gb = a.meta.twisted_group, b.meta.twisted_group
        if ga and ga == gb:
            continue
        out.hit(
            f"{a.id}+{b.id}",
            f"Wires {a.id} ({sa}) and {b.id} ({sb}) are a pair by their names but are not twisted "
            "together (no common twisted_group in the sidecar)",
        )


# ---- signal-unshielded ---------------------------------------------------------------------------


def _signal_unshielded(ctx: Ctx, out: Out) -> None:
    names = ctx.need(out, "emc", "shielded_signals")
    if names is None:
        return
    wanted = {n.strip().casefold() for n in names}
    for w in ctx.conductors():
        cable = ctx.cables.get(w.cable)
        if cable is None or cable.shield:
            continue
        signals = [
            s
            for cid, pid in ((w.from_connector, w.from_pin), (w.to_connector, w.to_pin))
            if (s := ctx.signal_of(cid, pid))
        ]
        hit = next((s for s in signals if s.strip().casefold() in wanted), None)
        if hit is not None:
            group = w.meta.twisted_group
            twisted = f" (it is in twisted group {group})" if group else ""
            out.hit(
                w.id,
                f"Wire {w.id} carries {hit}, which config/emc.json shielded_signals asks to "
                f"shield, but cable {w.cable} has no shield{twisted}",
            )


# ---- nets and their ends -------------------------------------------------------------------------


def _wires_text(net: Net, verb: str) -> str:
    ids = sorted(net.wires, key=natural_key)
    if len(ids) == 1:
        return f"Wire {ids[0]} {verb}s"
    return f"The wires {and_list(ids)} {verb}"


def _pin_text(ctx: Ctx, node: Node) -> str:
    return f"pin {node[1]} of {node[0]}"


# ---- level-conflict ------------------------------------------------------------------------------


def _level_text(ctx: Ctx, node: Node) -> str:
    return f"{_pin_text(ctx, node)} (level {(ctx.pin(node).level or '').strip()})"


class LevelWords:
    """The levels of `config/segregation.json` `level_pairs_to_separate` and what each pin level
    is among them: the same word (case and outer spaces left out), or the same plain voltage
    (`+28 V`, `28VDC` and `28V` are all 28 V; `level_voltage`). A pin level that is neither a
    word of the pairs nor a plain voltage cannot be compared: it is not guessed."""

    def __init__(self, raw: list[list[str]]) -> None:
        self.pairs = {frozenset(level_word(x) for x in p) for p in raw}
        words = sorted({level_word(x) for p in raw for x in p})
        self.voltages = [(w, v) for w in words if (v := level_voltage(w)) is not None]
        self.words = set(words)

    def of(self, level: str | None) -> set[str] | None:
        """The words of the pairs that `level` is; None when it can be compared with none."""
        word = level_word(level)
        found = {word} if word in self.words else set()
        v = level_voltage(level)
        found |= {w for w, x in self.voltages if v is not None and v.same(x)}
        return found if found or v is not None else None

    def conflict(self, a: str | None, b: str | None) -> bool:
        wa, wb = self.of(a) or set(), self.of(b) or set()
        return any(frozenset((x, y)) in self.pairs for x in wa for y in wb)


def _level_conflict(ctx: Ctx, out: Out) -> None:
    raw = ctx.need(out, "segregation", "level_pairs_to_separate")
    if raw is None:
        return
    words = LevelWords(raw)
    with_level = [
        (c.id, p) for c in ctx.connectors.values() for p in c.pins if level_word(c.pin(p).level)
    ]
    if not with_level:
        out.skip("No pin has a level yet (sidecar pins.<connector>.<pin>.level)")
        return
    unknown: list[str] = []
    unread: dict[Node, None] = {}  # pins whose level is no word of the pairs and no voltage

    def level(node: Node) -> str | None:
        text = ctx.pin(node).level
        if level_word(text) and words.of(text) is None:
            unread[node] = None
        return text

    for net in ctx.nets():
        ends = list(net.ends)
        if any(not level_word(ctx.pin(e).level) for e in ends) and len(ends) >= 2:
            unknown.append(net.wires[0])
        if len(ends) < 2:
            continue
        for i, x in enumerate(ends):
            for y in ends[i + 1 :]:
                if words.conflict(level(x), level(y)):
                    out.hit(
                        net.wires[0],
                        f"{_wires_text(net, 'join')} {_level_text(ctx, x)} and "
                        f"{_level_text(ctx, y)}, two levels the project keeps apart",
                    )
    for x, y in ctx.mate_pins():
        if words.conflict(level(x), level(y)):
            out.hit(
                f"{pin_ref(*x)}+{pin_ref(*y)}",
                f"The mate of {x[0]} and {y[0]} joins {_level_text(ctx, x)} and "
                f"{_level_text(ctx, y)}, two levels the project keeps apart",
            )
    if unknown:
        out.skip(
            f"Signal levels were not checked for {len(unknown)} net(s) (first: wire {unknown[0]}): "
            "a pin at an end has no level"
        )
    if unread:
        shown = [f"{pin_ref(*n)} ({(ctx.pin(n).level or '').strip()})" for n in unread]
        more = f" and {len(shown) - 3} more" if len(shown) > 3 else ""
        out.skip(
            f"Signal levels were not compared for {len(shown)} pin(s) ({', '.join(shown[:3])}"
            f"{more}): the level is no word of config/segregation.json level_pairs_to_separate "
            "and no plain voltage such as 28V, +28 V or 5VDC"
        )


# ---- power-return-short --------------------------------------------------------------------------

# The roles that a power pin must never share a net with (sidecar `pins.<c>.<p>.role`).
SHORT_ROLES = ("return", "ground", "signal_ground")


def splice_text(ctx: Ctx, splices: list[str]) -> str:
    """`joint SJ1`, `splice S1`, `joints SJ1 and SJ2`: the word as the harness states it."""
    kinds = {ctx.connectors[s].is_joint for s in splices}
    word = "joint" if kinds == {True} else "splice" if kinds == {False} else "splice or joint"
    if len(splices) > 1:
        word = "splices and joints" if len(kinds) > 1 else f"{word}s"
    return f"{word} {and_list(splices)}"


def _some(items: list[str], most: int = 3) -> str:
    if len(items) <= most:
        return and_list(items)
    return f"{', '.join(items[:most])} and {len(items) - most} more"


def _role_pins(ctx: Ctx, nodes: list[Node]) -> str:
    shown = []
    for n in nodes:
        sig = ctx.signal(n)
        shown.append(f"{_pin_text(ctx, n)} (role {_role(ctx, n)}{', ' + sig if sig else ''})")
    return _some(shown)


# A box connector that looks like a solder joint (HF6-05): a WireViz type or subtype that names a
# solder joint or a splice, or pins that are all IN<n> and OUT<n> (at least one of each).
_JOINT_WORDS = re.compile(r"solder\s*joint|splice", re.IGNORECASE)
_JOINT_PIN = re.compile(r"(IN|OUT)\d*", re.IGNORECASE)


def looks_like_joint(c: ConnectorView) -> bool:
    """True when the box connector `c` (not a splice, not a joint) looks like a solder joint by
    its WireViz type or subtype, or by its pin names (IN1, IN2, OUT1 ...), but has no sidecar
    `joint`: the rules then take it for a box connector and stop its nets at its pins."""
    if c.is_splice or c.meta.joint is not None:
        return False
    if any(_JOINT_WORDS.search(t or "") for t in (c.type, c.subtype)):
        return True
    names = [str(p).strip() for p in c.pins]
    if len(names) < 2 or not all(_JOINT_PIN.fullmatch(n) for n in names):
        return False
    kinds = {n.upper().startswith("IN") for n in names}
    return kinds == {True, False}


def unmarked_joints(ctx: Ctx) -> list[str]:
    """The box connectors that look like a solder joint and are not marked as one (natural
    order)."""
    return sorted(
        (cid for cid, c in ctx.connectors.items() if looks_like_joint(c)), key=natural_key
    )


def _power_return_short(ctx: Ctx, out: Out) -> None:
    unmarked = unmarked_joints(ctx)
    if unmarked:  # the nets stop at their pins: a short through one is not seen (HF6-05)
        one = len(unmarked) == 1
        out.skip(
            f"{and_list(unmarked)} "
            + ("looks like a solder joint but is not marked as one" if one else
               "look like solder joints but are not marked as joints")
            + " (sidecar joint: true; Inspector: Treat as solder joint), so no net through "
            + ("it" if one else "them") + " was checked (see joint-unmarked)"
        )  # fmt: skip
    any_power = False
    for net in ctx.nets():
        power = [e for e in net.ends if _role(ctx, e) == "power"]
        back = [e for e in net.ends if _role(ctx, e) in SHORT_ROLES]
        any_power = any_power or bool(power)
        if not power or not back:
            continue
        splices = list(net.splices)
        through = f" through {splice_text(ctx, splices)}" if splices else ""
        roles = and_list(sorted({_role(ctx, e) for e in back}))
        out.hit(
            net.wires[0],
            f"{_role_pins(ctx, power)} and {_role_pins(ctx, back)} are on one net{through} "
            f"({len(net.wires)} wire(s)): power is shorted to {roles}",
        )
    if not any_power:
        out.skip(
            "No pin with a wire has the role power (sidecar pins.<connector>.<pin>.role), so no "
            "net was checked for a short of power to return"
        )


# ---- wire-direction and link-direction -----------------------------------------------------------

_WORDS = {"out": "an output", "in": "an input", "passive": "a passive pin"}


def _dir_text(ctx: Ctx, node: Node, d: Direction) -> str:
    sig = ctx.signal(node)
    how = "stated" if d.stated else "read from the name"
    words = [x for x in (sig, f"{_WORDS.get(d.value, d.value)}, {how}") if x]
    return f"{_pin_text(ctx, node)} ({', '.join(words)})"


def skip_open_nets(out: Out, skipped: list[Net], what: str) -> None:
    """Say which nets a rule on the ends of a net did not judge: a net with an open wire end, or
    with fewer than two pins at its ends (the rest of it on splices)."""
    if skipped:
        out.skip(
            f"{what} not checked for {len(skipped)} net(s) with an open wire end or fewer than "
            f"two pins at its ends (first: wire {skipped[0].wires[0]})"
        )


def _output_key(ctx: Ctx, node: Node) -> tuple[str, str]:
    """What counts as one output: the pins of one box connector with the same signal name are
    one output wired in parallel (two contacts of one supply, HF6-02); else each pin."""
    cid, pin = node
    sig = ctx.signal(node)
    return (str(cid), f"signal {sig}") if sig else (str(cid), f"pin {pin}")


def _return_net(ctx: Ctx, net: Net) -> bool:
    """A net with a pin of role return, ground or signal_ground: a return is meant to collect
    the returns of many loads, so its pins are not judged as outputs (HF6-02)."""
    return any(_role(ctx, e) in SHORT_ROLES for e in net.ends)


def _one_link_line(ctx: Ctx, net: Net) -> tuple[str, str] | None:
    """(line, link id) when every pin at the ends of `net` carries the name of one line of a
    link that the harness builds and the pins are at both blocks of the link
    (`link_line_pins`): the name says which line of the link the wire is, not which way a pin
    drives."""
    lines = link_line_pins(ctx)
    found = [lines.get(e) for e in net.ends]
    if any(f is None for f in found):
        return None
    if len({(f[0], f[1]) for f in found if f}) != 1 or len({f[2] for f in found if f}) != 2:
        return None
    first = found[0]
    return (first[0], first[1]) if first else None


def _wire_direction(ctx: Ctx, out: Out) -> None:
    unknown: list[str] = []
    skipped: list[Net] = []
    line_named: list[tuple[str, tuple[str, str]]] = []  # (first wire, (line, link id))
    for net in ctx.nets():
        if net.loose or len(net.ends) < 2:
            skipped.append(net)
            continue
        dirs = [(e, ctx.direction(e)) for e in net.ends]
        judged = any(d.value for _e, d in dirs)  # a name that says no direction: as before
        if judged and not any(d.stated for _e, d in dirs) and (of_link := _one_link_line(ctx, net)):
            # both ends carry the name of one line of the link (New harness… names the pins
            # after the lines): the name gives no direction, so nothing is judged
            line_named.append((net.wires[0], of_link))
            continue
        values = [d.value for _e, d in dirs]
        outs = [(e, d) for e, d in dirs if d.value == "out"]
        if len(outs) >= 2 and (
            len({_output_key(ctx, e) for e, _d in outs}) < 2 or _return_net(ctx, net)
        ):
            outs = []  # one output in parallel, or the returns of the loads meet (HF6-02)
        if len(outs) >= 2:
            severity = "error" if sum(d.stated for _e, d in outs) >= 2 else "warning"
            what = and_list([_dir_text(ctx, e, d) for e, d in outs])
            out.hit(
                net.wires[0],
                f"{_wires_text(net, 'join')} {len(outs)} outputs: {what}. Two outputs drive "
                "against each other",
                severity,
            )
        elif "" in values:
            unknown.append(net.wires[0])
        elif all(v == "in" for v in values):
            severity = "error" if all(d.stated for _e, d in dirs) else "warning"
            what = and_list([_dir_text(ctx, e, d) for e, d in dirs])
            out.hit(
                net.wires[0],
                f"{_wires_text(net, 'join')} only inputs: {what}. Nothing drives the wire",
                severity,
            )
    if unknown:
        out.skip(
            f"Directions were not checked for {len(unknown)} net(s) (first: wire {unknown[0]}): "
            "a pin at an end has no stated direction and its signal name says none"
        )
    if line_named:
        wire, (line, link) = line_named[0]
        out.skip(
            f"Directions were not checked for {len(line_named)} net(s) (first: wire {wire}, "
            f"line {line} of {link}): direction not stated. Both ends carry the name of the "
            "same line of the link, which names the line, not which way a pin drives. Set "
            "Direction of the pins in the Inspector (sidecar pins.<connector>.<pin>.direction) "
            "to check them"
        )
    skip_open_nets(out, skipped, "Directions were")


def _joint_unmarked(ctx: Ctx, out: Out) -> None:
    for cid in unmarked_joints(ctx):
        c = ctx.connectors[cid]
        why = (
            f"its type {c.type or c.subtype}"
            if _JOINT_WORDS.search(f"{c.type or ''} {c.subtype or ''}")
            else f"its pins {_some([str(p) for p in c.pins])}"
        )
        out.hit(
            cid,
            f"{cid} looks like a solder joint ({why}) but is not marked as one (sidecar joint: "
            "true; Inspector: Treat as solder joint). The rules take it for a box connector: "
            "power-return-short and wire-direction do not see the nets through it, and the plan "
            "puts it on an end",
        )


def _whole_mates(ctx: Ctx, out: Out, what: str) -> None:
    """Say that a whole-connector mate (`==>`) was not checked: it pairs no pins."""
    if ctx.component_mates():
        names = and_list([f"{a} and {b}" for a, b in ctx.component_mates()])
        out.skip(
            f"{what} across the mate of {names} were not checked: a whole-connector mate "
            "(==>) pairs no pins; use a pin mate (-->)"
        )


def _link_direction(ctx: Ctx, out: Out) -> None:
    _whole_mates(ctx, out, "Directions")
    unknown: list[str] = []
    for x, y in ctx.mate_pins():
        dx, dy = ctx.direction(x), ctx.direction(y)
        target = f"{pin_ref(*x)}+{pin_ref(*y)}"
        if dx.value == dy.value and dx.value in ("out", "in"):
            severity = "error" if dx.stated and dy.stated else "warning"
            fight = (
                "Two outputs drive against each other."
                if dx.value == "out"
                else "Nothing drives the pair."
            )
            out.hit(
                target,
                f"The mate of {x[0]} and {y[0]} pairs {_dir_text(ctx, x, dx)} with "
                f"{_dir_text(ctx, y, dy)}. {fight}",
                severity,
            )
        elif not dx.value or not dy.value:
            unknown.append(target)
    if unknown:
        out.skip(
            f"Directions were not checked for {len(unknown)} mated pin pair(s) (first: "
            f"{unknown[0]}): a pin has no stated direction and its signal name says none"
        )


GOOD_PRACTICE = (
    "Good practice of electrical design; the design assessment has no requirement for it."
)


# ---- wire-signal-mismatch ----------------------------------------------------------------------


def _end_text(ctx: Ctx, cid: str, pid: str) -> str:
    sig = ctx.signal((cid, pid))
    return f"pin {pid} of {cid}" + (f" ({sig})" if sig else "")


def names_pair(ctx: Ctx, x: Node, y: Node) -> bool:
    """True when the signal names of the pins `x` and `y` are the same line or the two ends of
    one line, as the project writes them (`Ctx.naming`), also once the name of the far device is
    taken off (`partner_relation`, as Connect by signal names reads it)."""
    sx, sy = ctx.signal(x), ctx.signal(y)
    dx, dy = ctx.device(x[0]), ctx.device(y[0])
    naming = ctx.naming.at(dx, dy)  # with the endings of these devices only (HF2-20)
    return bool(signal_relation(sx, sy, naming) or partner_relation(sx, sy, dx, dy, naming))


# The hint of a finding for which naming.json offers nothing to add (R104 TPL-15).
NAMING_KEYS_HINT = (
    ". Check the wire for a crossed pair or a row shifted by one. If both ICDs mean the same "
    "line, name it in config/naming.json: line_ends for two words that are the two ends of one "
    "line (such as CMD and RSP), same_endings for two endings of one line, prefixes for the "
    "words in front of a name that the other end leaves out, devices for the endings and "
    "prefixes of one device only"
)


def _hint(ctx: Ctx, x: Node, y: Node) -> str:
    """`. If both ICDs mean the same line, add ...` when `naming.json` could pair the names:
    for the device that writes its names its own way, when the pins name their devices; else
    the keys of naming.json that pair two names (TPL-15: every finding says how to fix it)."""
    dx, dy = ctx.device(x[0]), ctx.device(y[0])
    hint = naming_hint(ctx.signal(x), ctx.signal(y), ctx.naming.at(dx, dy), dx, dy)
    return f". If both ICDs mean the same line, {hint}" if hint else NAMING_KEYS_HINT


def _unknown_device_keys(ctx: Ctx, out: Out) -> None:
    """A key of `devices` of naming.json that names no device of the project: its endings and
    prefixes count for no pin, which reads as warnings on wires that did not change (HF3-21).
    Only for a saved harness: the project is its folder."""
    from .diagram_rules import project_devices

    devices = ctx.naming.values.get("devices")
    if not isinstance(devices, dict) or not devices or ctx.view.path is None:
        return
    known = {device_key(d) for d in project_devices(ctx.view.path.parent)}
    known |= {device_key(ctx.device(cid)) for cid in ctx.connectors if ctx.device(cid)}
    for name in devices:
        if device_key(str(name)) not in known:
            out.hit(
                f"naming.json devices.{name}",
                f"config/naming.json gives the endings and prefixes of the device {name}, "
                "which names no device of the project (no block or subsystem of the block "
                "diagram, no mates_device of a harness of the folder): they count for no pin. "
                "Correct the name to the device's name, or remove it",
            )


def _wire_signal_mismatch(ctx: Ctx, out: Out) -> None:
    _unknown_device_keys(ctx, out)
    unnamed: list[str] = []
    splice: list[str] = []
    for w in ctx.conductors():
        if w.from_connector is None or w.to_connector is None:
            continue  # wire-end-open
        if w.from_pin is None or w.to_pin is None:
            continue
        a, b = ctx.connectors.get(w.from_connector), ctx.connectors.get(w.to_connector)
        if a is None or b is None:
            continue
        if a.is_splice or b.is_splice:
            splice.append(w.id)
            continue
        x, y = (a.id, w.from_pin), (b.id, w.to_pin)
        if not ctx.signal(x) or not ctx.signal(y):
            unnamed.append(w.id)
            continue
        if not names_pair(ctx, x, y):
            out.hit(
                w.id,
                f"Wire {w.id} joins {_end_text(ctx, a.id, w.from_pin)} and "
                f"{_end_text(ctx, b.id, w.to_pin)}: the names are neither the same nor the two "
                f"ends of one line (TX and RX){_hint(ctx, x, y)}",
            )
    if unnamed:
        out.skip(
            f"Signal names were not compared for {len(unnamed)} wire(s) (first: {unnamed[0]}): "
            "a pin at an end has no signal name (WireViz pinlabels)"
        )
    if splice:
        _joint_net_names(ctx, out)


def name_groups(ctx: Ctx, nodes: list[Node]) -> list[list[Node]]:
    """The pins of `nodes` in groups whose names are one line: two pins are in one group when
    their names are the same line or the two ends of one line (`names_pair`), also through a
    third pin. In the order of the first pin of each group."""
    groups: list[list[Node]] = []
    for n in nodes:
        joined = [g for g in groups if any(names_pair(ctx, n, m) for m in g)]
        merged = [x for g in joined for x in g] + [n]
        groups = [g for g in groups if g not in joined]
        groups.append(merged)
    first = {n: i for i, n in enumerate(nodes)}
    return sorted((sorted(g, key=first.__getitem__) for g in groups), key=lambda g: first[g[0]])


def _joint_net_names(ctx: Ctx, out: Out) -> None:
    """The box pins of each net through a splice or a joint carry names of one line: the same
    name, or the two ends of one line (R104 TPL-02). The pins are compared all with all, so a
    wire moved to a neighbouring pin behind a joint shows."""
    unnamed: list[str] = []
    for net in ctx.nets():
        splices = list(net.splices)
        if not splices:
            continue
        named = [e for e in net.ends if ctx.signal(e)]
        if len(named) < len(net.ends):
            unnamed.append(splices[0])
        groups = name_groups(ctx, named)
        if len(groups) < 2:
            continue
        shown = [f"{ctx.signal(g[0])} ({_some([pin_ref(*n) for n in g])})" for g in groups[:4]]
        more = f" and {len(groups) - 4} more" if len(groups) > 4 else ""
        out.hit(
            splices[0],
            f"The net through {splice_text(ctx, splices)} joins box pins whose names are neither "
            f"the same nor the two ends of one line: {'; '.join(shown)}{more}",
        )
    if unnamed:
        out.skip(
            f"Signal names were not compared for all pins of {len(unnamed)} net(s) through a "
            f"splice or a joint (first: {unnamed[0]}): a box pin of the net has no signal name "
            "(WireViz pinlabels)"
        )


# ---- wire-end-open -----------------------------------------------------------------------------


def _open_text(w: WireView) -> str:
    if w.from_connector is None and w.to_connector is None:
        return f"Wire {w.id} ends on no connector at either end"
    cid, pid = (
        (w.to_connector, w.to_pin) if w.from_connector is None else (w.from_connector, w.from_pin)
    )
    where = f"pin {pid} of {cid}" if pid is not None else str(cid)
    return f"Wire {w.id} runs from {where} to no connector: the other end is open"


def _wire_end_open(ctx: Ctx, out: Out) -> None:
    for w in ctx.conductors():
        if w.from_connector is None or w.to_connector is None:
            out.hit(w.id, _open_text(w))


# ---- link-unpaired, link-signal-mismatch and link-power-return -----------------------------------
# A "link" of the archive is, on a WireViz harness, the pin mates (-->) between two connectors.


def mate_groups(ctx: Ctx) -> dict[tuple[str, str], list[tuple[Node, Node]]]:
    """The pin mates of the harness by the two connectors they join, in order."""
    groups: dict[tuple[str, str], list[tuple[Node, Node]]] = {}
    for x, y in ctx.mate_pins():
        groups.setdefault((x[0], y[0]), []).append((x, y))
    return groups


def _role(ctx: Ctx, node: Node) -> str:
    return (ctx.pin(node).role or "").strip().casefold()


def _link_unpaired(ctx: Ctx, out: Out) -> None:
    _whole_mates(ctx, out, "Unpaired pins")
    partners: dict[str, set[str]] = defaultdict(set)
    mated: set[Node] = set()
    for x, y in ctx.mate_pins():
        partners[x[0]].add(y[0])
        partners[y[0]].add(x[0])
        mated.update((x, y))
    for cid in sorted(partners, key=natural_key):
        c = ctx.connectors.get(cid)
        if c is None:
            continue
        others = and_list(sorted(partners[cid], key=natural_key))
        for p in c.pins:
            sig = c.signals.get(p)
            if sig and (cid, p) not in mated and _role(ctx, (cid, p)) != "spare":
                out.hit(
                    pin_ref(cid, p),
                    f"Pin {p} of {cid} is named {sig}, but no pin mate of {cid} with {others} "
                    "pairs it",
                )


def _link_signal_mismatch(ctx: Ctx, out: Out) -> None:
    _whole_mates(ctx, out, "Signal names")
    for x, y in ctx.mate_pins():
        sx, sy = ctx.signal(x), ctx.signal(y)
        where = (
            f"The mate of {x[0]} and {y[0]} pairs pin {x[1]} of {x[0]} with pin {y[1]} of {y[0]}"
        )
        target = f"{pin_ref(*x)}+{pin_ref(*y)}"
        if bool(sx) != bool(sy):
            bare, named = (x, sy) if not sx else (y, sx)
            out.hit(
                target,
                f"{where}, but pin {bare[1]} of {bare[0]} has no signal while the other is named "
                f"{named}",
            )
        elif sx and sy and not names_pair(ctx, x, y):
            out.hit(target, f"{where}, but their signals differ ({sx} and {sy}){_hint(ctx, x, y)}")


RETURN_ROLES = ("return", "ground")


def _link_power_return(ctx: Ctx, out: Out) -> None:
    _whole_mates(ctx, out, "Power and return")
    groups = mate_groups(ctx)
    no_role: list[str] = []
    for (a, b), pairs in groups.items():
        roles = [{_role(ctx, x), _role(ctx, y)} - {""} for x, y in pairs]
        if not any(roles):
            no_role.append(f"{a} and {b}")
            continue
        powered = [pair for pair, r in zip(pairs, roles, strict=True) if "power" in r]
        if not powered or any(r & set(RETURN_ROLES) for r in roles):
            continue
        signals = [s for x, y in powered if (s := ctx.signal(x) or ctx.signal(y))]
        if any(name_pair(s, t) for i, s in enumerate(signals) for t in signals[i + 1 :]):
            continue  # a two-wire loop (HTR+ and HTR-) has its own return
        shown = and_list([f"{x[1]}-{y[1]}" for x, y in powered[:4]])
        out.hit(
            f"{a}+{b}",
            f"The mate of {a} and {b} pairs power (pins {shown}) but no return or ground pin",
        )
    if no_role:
        out.skip(
            f"Power and return across the mate of {and_list(no_role)} were not checked: no mated "
            "pin has a role (sidecar pins.<connector>.<pin>.role)"
        )


ELECTRICAL_RULES: tuple[Rule, ...] = (
    Rule("pair-untwisted", "warning", "Twisted pairs", (),
         "Two wires of a signal pair that are not twisted together pick up noise and radiate it.",
         "Twist the two wires together: give them the same twisted_group in the sidecar, or use "
         "a twisted pair.", _pair_untwisted, basis=GOOD_PRACTICE),
    Rule("signal-unshielded", "warning", "Shielded signals", (),
         "A signal that the project shields picks up and radiates noise when its wire runs "
         "without a shield.",
         "Put the wire into a cable with a shield (WireViz shield), or take the signal off "
         "emc.json shielded_signals if it needs no shield.", _signal_unshielded,
         basis="It applies the project's own list of signals to shield (emc.json); the design "
         "assessment has no requirement for it."),
    Rule("level-conflict", "error", "Signal levels", (),
         "A wire that joins two signal levels the project keeps apart can damage the device on "
         "the lower level.",
         "Move the wire or the mate to a pin of a level that fits, or correct the level of the "
         "pin in the sidecar.", _level_conflict, basis=GOOD_PRACTICE),
    Rule("power-return-short", "error", "Power shorted to return", (),
         "A net that joins a power pin with a return or ground pin shorts the supply at the "
         "first power-on. A wire moved to the neighbouring pin, often hidden in a joint with many "
         "wires, is enough.",
         "Move the wire to the pin of the right role, or correct the role of the pin in the "
         "sidecar (pins.<connector>.<pin>.role).", _power_return_short, basis=GOOD_PRACTICE),
    Rule("joint-unmarked", "warning", "Solder joints not marked as joints", (),
         "A solder joint written in plain WireViz without the sidecar flag is taken for a box "
         "connector: a short of power to return through it passes, and the plan treats it as "
         "a connector at an end.",
         "Mark the connector as a solder joint (sidecar joint: true; Inspector: Treat as solder "
         "joint), or set joint: false in the sidecar when it really is a connector; waive the "
         "warning with a reason otherwise.", _joint_unmarked, basis=GOOD_PRACTICE),
    Rule("wire-direction", "error", "Directions of wires", (),
         "Two outputs on one wire drive against each other, and two inputs have nothing to drive "
         "them.",
         "Move the wire to a pin that fits, or correct the direction of the pin in the sidecar "
         "(passive for a contact of a switch or a loop, which never drives).",
         _wire_direction, basis=GOOD_PRACTICE),
    Rule("wire-signal-mismatch", "warning", "Signal names at the ends of a wire", (),
         "A wire between two pins whose signal names differ is often a crossed pair, a "
         "neighbouring pin or a pasted row shifted by one. The harness is built and tested as "
         "drawn, so the mistake is found only at integration.",
         "Move the wire to the pin with the matching signal, or rename a signal so that the two "
         "names are the same or the two ends of one line (TX and RX); when the two devices write "
         "names in two styles (TXA and RX_P), add their endings and prefixes to "
         "config/naming.json; waive the warning with a reason when the two devices name the "
         "line differently.",
         _wire_signal_mismatch, basis=GOOD_PRACTICE),
    Rule("wire-end-open", "warning", "Open wire ends", (),
         "A wire end on no connector is either a flying lead or an end that was not wired yet.",
         "Connect the end to a pin, a splice or a ferrule (a connector of style simple); waive "
         "the warning with a reason for a flying lead.", _wire_end_open, basis=GOOD_PRACTICE),
)  # fmt: skip

LINK_RULES: tuple[Rule, ...] = (
    Rule("link-unpaired", "warning", "Unpaired pins of a mate", (),
         "A pin with a signal that no pin mate uses looks connected in the pinout but carries "
         "nothing across the mate.",
         "Mate the pin in the .yml (-->), or set its role to spare in the sidecar if it is not "
         "used.", _link_unpaired, basis=GOOD_PRACTICE),
    Rule("link-direction", "error", "Directions across a link", (),
         "Two outputs on one pair drive against each other, and two inputs have nothing to drive "
         "them.",
         "Mate the pin with a pin that fits, or correct the direction or the signal of a pin.",
         _link_direction, basis=GOOD_PRACTICE),
    Rule("link-signal-mismatch", "warning", "Signal names across a mate", (),
         "A pair whose two signal names differ may join the wrong pins.",
         "Check the pin mate, or rename a signal so that the two names are the same or the two "
         "ends of one line (TX and RX); when the two devices write names in two styles (TXA and "
         "RX_P), add their endings and prefixes to config/naming.json.", _link_signal_mismatch,
         basis=GOOD_PRACTICE),
    Rule("link-power-return", "warning", "Power and return of a mate", (),
         "A power pin mated with no return pin on the same mate leaves the current no path back.",
         "Mate the return pin too, or set the role of the return pin to return in the sidecar.",
         _link_power_return, basis=GOOD_PRACTICE),
)  # fmt: skip
