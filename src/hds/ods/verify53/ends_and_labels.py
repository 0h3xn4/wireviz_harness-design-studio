# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The `CON_` sheets, the groups of wires joined at splices, the two ends of the harness and the
label of a connector (`label_of`), worked out again from the view."""

from __future__ import annotations

import re
import string
from collections import defaultdict, deque
from dataclasses import dataclass
from fnmatch import fnmatchcase
from fractions import Fraction
from typing import Any

from hds.adapter import ConnectorView, HarnessView, WireView
from hds.meta import interface_text
from hds.ods.verify53.base import (
    CON_HEAD,
    FIXED_SHEETS,
    MM,
    TO_FILL,
    Expect,
    Value,
    _flat,
    _function,
    _nat,
    _pin_cell,
    _sheet_part,
    _word,
)


@dataclass(frozen=True)
class _Mate:
    device: str
    plug: str
    sheet: str
    source: str  # the harness connector whose data the sheet shows


def _mates(view: HarnessView, harness: str) -> dict[str, _Mate]:
    """Harness connector -> the device connector it mates and the name of its sheet."""
    pairs: dict[tuple[str, str], list[str]] = {}
    for c in view.connectors():
        if c.is_splice or not c.meta.mates_device or not c.meta.mates_connector:
            continue
        pairs.setdefault((str(c.meta.mates_device), str(c.meta.mates_connector)), []).append(c.id)
    taken = {s.casefold() for s in FIXED_SHEETS} | {harness.casefold()}
    out: dict[str, _Mate] = {}
    for dev, plug in sorted(pairs, key=lambda p: (_nat(p[0]), _nat(p[1]))):
        stem = f"CON_{_sheet_part(dev)}-{_sheet_part(plug)}"
        name, n = stem, 2
        while name.casefold() in taken:
            name = f"{stem} ({n})"
            n += 1
        taken.add(name.casefold())
        ids = sorted(pairs[dev, plug], key=_nat)
        out.update({cid: _Mate(dev, plug, name, ids[0]) for cid in ids})
    return out


# ---- CON_ sheets ---------------------------------------------------------------------------------


@dataclass
class _Con:
    want: Expect
    row: dict[str, int]  # pin -> 0-based row
    five: dict[str, tuple[Value, str, str, str, str]]
    face: dict[str, Value] | None
    order: list[str]
    description: str


def _rows_order(c: ConnectorView) -> list[str]:
    if c.meta.rows is None:
        return []
    seen: list[str] = []
    for row in c.meta.rows.rows:
        for p in row:
            if p in c.pins and p not in seen:
                seen.append(p)
    return seen + [p for p in c.pins if p not in seen]


def _icd_order(c: ConnectorView) -> list[str]:
    """The sidecar icd_order of a connector (TPL-23): the pins it names that the connector has,
    then the rest in the order of the harness; [] without it."""
    first: list[str] = []
    for p in c.meta.icd_order or ():
        if p in c.pins and p not in first:
            first.append(p)
    if not c.meta.icd_order:
        return []
    return first + [p for p in c.pins if p not in first]


def _con(view: HarnessView, mate: _Mate) -> _Con:
    c = view.connector(mate.source)
    assert c is not None
    m = c.meta
    e = Expect(mate.sheet, landscape=False)
    for r, text in ((0, "Device"), (1, "Connector ID"), (2, "Interface Name"),
                    (5, "Connector Type"), (6, "Number of Pins"), (7, "Gender"),
                    (8, "Connector Name/Part Number"), (10, "Connector Description"),
                    (12, "Link to ICD"), (13, "ICD version"),
                    (14, "CON sheet copied from"),
                    (15, "This subsheet entry's last update")):  # fmt: skip
        e.set(r, 0, text)
    e.set(0, 1, mate.device)
    e.set(1, 1, mate.plug)
    if m.icd_note:  # the note of the team beside the Connector ID (TPL-23)
        e.set(1, 2, str(m.icd_note))
    e.given(2, 1, interface_text(m.interface), "Interface Name")
    e.given(5, 1, m.box_type, "Connector Type")
    e.set(6, 1, len(c.pins))
    e.given(7, 1, m.box_gender, "Gender")
    if m.box_name:  # typed as the ICD writes it, no formula (TPL-23)
        b9 = str(m.box_name)
        e.set(8, 1, b9)
    else:
        b9 = f"{m.box_type or TO_FILL} {len(c.pins)} {m.box_gender or TO_FILL}"
        e.set(8, 1, b9, '[.B6]&" "&[.B7]&" "&[.B8]')
    desc = f"{mate.device} [{mate.plug}]: {interface_text(m.interface) or TO_FILL}; {b9}"
    e.set(10, 1, desc, '[.B1]&" ["&[.B2]&"]: "&[.B3]&"; "&[.B9]')
    e.given(12, 1, m.icd_doc or m.icd_link, "Link to ICD")  # a link alone in B13 (TPL-22)
    if m.icd_link and m.icd_doc:
        e.set(12, 2, str(m.icd_link))
    e.given(13, 1, m.icd_version, "ICD version")
    e.given(14, 1, m.icd_copied_from, "CON sheet copied from")
    e.given(15, 1, m.icd_updated, "This subsheet entry's last update")
    heads = list(CON_HEAD)
    if m.rows is not None:
        heads.append("Pin row")
    amps = any(c.pin(p).current_a is not None for p in c.pins)
    if amps:
        heads.append("Current [A]")
    for k, h in enumerate(heads):
        e.set(17, k, h)
        e.wrapped.add((17, k))
    row: dict[str, int] = {}
    five: dict[str, tuple[Value, str, str, str, str]] = {}
    face: dict[str, Value] | None = {} if m.rows is not None else None
    icd = _icd_order(c)
    for n, p in enumerate(icd or c.pins):
        r = 18 + n
        pm = c.pin(p)
        five[p] = (_pin_cell(p), _function(c, p), _word(c, p), pm.level or "", pm.description or "")
        row[p] = r
        for k, v in enumerate(five[p]):
            if v != "":
                e.set(r, k, v)
        k = 5
        if face is not None and m.rows is not None:
            at = m.rows.row_of(p)
            face[p] = "" if at is None else at
            if face[p] != "":
                e.set(r, k, face[p])
            k += 1
        if amps and pm.current_a is not None:
            e.set(r, k, pm.current_a)
    return _Con(e, row, five, face, icd or _rows_order(c), desc)


# ---- the two ends --------------------------------------------------------------------------------


def _groups(wires: list[WireView], splices: set[str]) -> dict[str, list[WireView]]:
    """Wire -> its group: the wires that meet at a splice (any pin of it), in wire order."""
    label: dict[str, int] = {}
    at_splice: dict[str, list[str]] = defaultdict(list)
    for w in wires:
        for cid in (w.from_connector, w.to_connector):
            if cid in splices:
                at_splice[cid].append(w.id)
    links: dict[str, set[str]] = defaultdict(set)
    for ids in at_splice.values():
        for x in ids[1:]:
            links[ids[0]].add(x)
            links[x].add(ids[0])
    n = 0
    for w in wires:  # a walk from each wire not yet labelled
        if w.id in label:
            continue
        label[w.id] = n
        todo = [w.id]
        while todo:
            x = todo.pop()
            for y in links[x]:
                if y not in label:
                    label[y] = n
                    todo.append(y)
        n += 1
    members: dict[int, list[WireView]] = defaultdict(list)
    for w in wires:
        members[label[w.id]].append(w)
    return {w.id: members[label[w.id]] for w in wires}


def _wire_at(group: list[WireView], cid: str, pin: str) -> WireView:
    """The first wire of a group with an end on this pin."""
    for v in group:
        if (cid, pin) in ((v.from_connector, v.from_pin), (v.to_connector, v.to_pin)):
            return v
    raise LookupError((cid, pin))


def _pins_of(group: list[WireView], splices: set[str]) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for w in group:
        for cid, pin in ((w.from_connector, w.from_pin), (w.to_connector, w.to_pin)):
            if cid is not None and pin is not None and cid not in splices and (cid, pin) not in out:
                out.append((cid, pin))
    return out


def _joint_kinds(c: ConnectorView) -> dict[str, int] | None:
    """Pin -> 1 (an input `IN<n>`) or 2 (an output `OUT`, `OUT<n>`) of a joint whose pins all
    have these names, any case, with at least one of each; None otherwise."""
    if not c.is_joint:
        return None
    kinds: dict[str, int] = {}
    for p in c.pins:
        word = p.casefold()
        if re.fullmatch(r"in[1-9][0-9]*", word):
            kinds[p] = 1
        elif re.fullmatch(r"out(?:[1-9][0-9]*)?", word):
            kinds[p] = 2
        else:
            return None
    return kinds if set(kinds.values()) == {1, 2} else None


Node = tuple[str, int]


def _apart_nodes(
    view: HarnessView, kinds: dict[str, dict[str, int]], plug_ids: set[str]
) -> dict[Node, set[Node]]:
    """Node -> the nodes that must be on the other end (see `_two_ends`)."""
    cons = view.connectors()
    splice = {c.id for c in cons if c.is_splice and c.id not in kinds}

    def node(cid: str, pin: str | None) -> Node | None:
        if cid in kinds:
            k = kinds[cid].get(str(pin)) if pin is not None else None
            return None if k is None else (cid, k)
        return (cid, 0) if cid in plug_ids else None

    full = [w for w in view.wires() if w.from_connector is not None and w.to_connector is not None]
    label = _splice_labels(splice, full)
    nbr: dict[Node, set[Node]] = defaultdict(set)

    def apart(x: Node, y: Node) -> None:
        nbr[x].add(y)
        nbr[y].add(x)

    for j in kinds:
        apart((j, 1), (j, 2))
    on_splice: dict[str, list[tuple[Node, int]]] = defaultdict(list)
    for w in full:
        x, y = str(w.from_connector), str(w.to_connector)
        nx, ny = node(x, w.from_pin), node(y, w.to_pin)
        if nx is not None and ny is not None:
            if nx != ny:
                apart(nx, ny)
            continue
        if x in splice and ny is not None:  # the wire starts at the splice: an output
            on_splice[label[x]].append((ny, 2))
        if y in splice and nx is not None:  # the wire ends at the splice: an input
            on_splice[label[y]].append((nx, 1))
    for name, members in on_splice.items():
        ins = list(dict.fromkeys(n for n, k in members if k == 1))
        outs = list(dict.fromkeys(n for n, k in members if k == 2))
        if ins and outs:  # directional, as a joint
            apart((name, 1), (name, 2))
            for n in ins:
                apart(n, (name, 1))
            for n in outs:
                apart(n, (name, 2))
            continue
        unique = ins or outs
        for i, one in enumerate(unique):
            for two in unique[i + 1 :]:
                apart(one, two)
    return nbr


def _splice_labels(splice: set[str], full: list[WireView]) -> dict[str, str]:
    """Splice -> the first name (natural order) of the splices that wires join to it."""
    label = {s: s for s in splice}
    changed = True
    while changed:
        changed = False
        for w in full:
            x, y = str(w.from_connector), str(w.to_connector)
            if x in splice and y in splice and label[x] != label[y]:
                keep = min(label[x], label[y], key=_nat)
                gone = max(label[x], label[y], key=_nat)
                for s in label:
                    if label[s] == gone:
                        label[s] = keep
                changed = True
    return label


def _node_order(n: Node) -> tuple[Any, int]:
    return _nat(n[0]), n[1]


def _two_ends(view: HarnessView) -> tuple[list[ConnectorView], list[ConnectorView]]:
    """The near and the far end, stated a second time: a node is a connector (kind 0) or the
    inputs (1) or the outputs (2) of a joint with IN/OUT pin names, or of a splice (the splices
    joined by wires are one) with wires that end there (inputs) and wires that start there
    (outputs); every wire between two nodes, the inputs and outputs of each such joint or
    splice, and every two nodes on a splice whose wires all end there (or all start there) must
    be on opposite ends. A group of nodes starts from the inputs of its first joint with IN/OUT
    pin names (far: their connectors near), then from the connectors with a plan_side (they
    keep it), else from its first connector (near); a walk in breadth with the neighbours in
    natural order; the groups with neither (splices give no near end) are turned over when more
    of their connectors are far."""
    cons = view.connectors()
    plugs = sorted((c for c in cons if not c.is_splice), key=lambda c: _nat(c.id))
    kinds = {c.id: k for c in cons if (k := _joint_kinds(c)) is not None}
    nbr = _apart_nodes(view, kinds, {c.id for c in plugs})
    every = sorted({*((c.id, 0) for c in plugs), *nbr}, key=_node_order)
    stated = {c.id: ("near", "far").index(c.meta.plan_side) for c in plugs if c.meta.plan_side}
    end: dict[Node, int] = {}
    loose: list[Node] = []
    for first in every:
        if first in end:
            continue
        members = _joined(first, nbr)
        ins = [n for n in members if n[1] == 1 and n[0] in kinds]
        start = [(ins[0], 1)] if ins else []
        start += [(n, stated[n[0]]) for n in members if n[1] == 0 and n[0] in stated]
        if not start:
            start = [(members[0], 0)]
            loose += members
        _breadth(start, nbr, end)
    plugs_loose = [n for n in loose if n[1] == 0]
    if 2 * sum(end[n] for n in plugs_loose) > len(plugs_loose):
        for n in loose:
            end[n] = 1 - end[n]
    a = [c for c in plugs if end[c.id, 0] == 0]
    b = [c for c in plugs if end[c.id, 0] == 1]
    return a, b


def _joined(first: Node, nbr: dict[Node, set[Node]]) -> list[Node]:
    """The nodes joined to `first`, in natural order."""
    group, todo = {first}, [first]
    while todo:
        for other in nbr[todo.pop()]:
            if other not in group:
                group.add(other)
                todo.append(other)
    return sorted(group, key=_node_order)


def _breadth(
    start: list[tuple[Node, int]], nbr: dict[Node, set[Node]], end: dict[Node, int]
) -> None:
    queue: deque[Node] = deque()
    for n, e in start:
        end[n] = e
        queue.append(n)
    while queue:
        here = queue.popleft()
        for nxt in sorted(nbr[here], key=_node_order):
            if nxt not in end:
                end[nxt] = 1 - end[here]
                queue.append(nxt)


# ---- the harness sheet ---------------------------------------------------------------------------


def _mm(view: HarnessView, w: WireView) -> Value:
    """The length from rear to rear in mm, with fractions; `to fill in` when it is not known."""
    if not w.length > 0:
        return TO_FILL
    off = Fraction(0)
    for cid in (w.from_connector, w.to_connector):
        c = view.connector(cid) if cid else None
        if c is None or c.meta.length_to == "rear":
            continue
        if c.meta.length_to != "face" or c.meta.depth_mm is None:
            return TO_FILL
        off += Fraction(repr(c.meta.depth_mm))
    unit = MM.get(w.length_unit or "")
    if unit is None:
        return TO_FILL
    rest = Fraction(repr(round(w.length, 9))) * unit - off
    if rest <= 0:
        return "not longer than the depths"
    return int(rest) if rest.denominator == 1 else float(rest)


def _shielding(w: WireView, shielded: set[str]) -> str:
    words = []
    if w.is_shield:
        words.append(f"{w.cable} shield (the shield itself)")
    elif w.cable in shielded:
        words.append(f"{w.cable} shield")
    if w.meta.twisted_group:
        words.append(f"twisted {w.meta.twisted_group}")
    return ", ".join(words)


def _part_of(view: HarnessView, c: ConnectorView) -> str:
    if c.meta.part_id:
        return str(c.meta.part_id)
    pn = getattr(view.harness.connectors[c.id], "pn", None)
    return "" if pn in (None, "") else _flat(pn)


def _description_of(view: HarnessView, part: str) -> str:
    f = view.config.file("parts")
    if not part or not f.present or f.placeholder:
        return ""
    parts = f.data.get("parts")
    entry = parts.get(part) if isinstance(parts, dict) else None
    text = entry.get("description") if isinstance(entry, dict) else None
    return _flat(text) if isinstance(text, str) and text.strip() else ""


def _plan_nos(view: HarnessView) -> dict[str, int]:
    """Part ID -> plan_no of a reviewed parts.json (TPL-30)."""
    f = view.config.file("parts")
    if not f.present or f.placeholder:
        return {}
    parts = f.data.get("parts")
    out: dict[str, int] = {}
    for pid, rec in parts.items() if isinstance(parts, dict) else ():
        no = rec.get("plan_no") if isinstance(rec, dict) else None
        if type(no) is int and no >= 1:
            out[str(pid)] = no
    return out


def _link_of(view: HarnessView, c: ConnectorView) -> str:
    f = view.config.file("parts")
    if not f.present or f.placeholder:
        return ""
    parts = f.data.get("parts")
    entry = parts.get(c.meta.part_id or "") if isinstance(parts, dict) else None
    link = entry.get("link") if isinstance(entry, dict) else None
    return link if isinstance(link, str) else ""


LABEL_FORMATS = (
    "sidecar", "harness_device_connector", "type_harness_device_connector",
    "mpn_harness_device_connector",
)  # fmt: skip
LABEL_FIELDS = ("harness", "device", "connector", "id", "type", "label", "mpn", "no")


def _plan_value(view: HarnessView, key: str) -> Any:
    f = view.config.file("plan")
    return f.data.get(key) if f.present and not f.placeholder else None


def _label_fields(fmt: object) -> list[str] | None:
    """The fields of a pattern of the team, None for anything else (as `plan.json` allows)."""
    if not isinstance(fmt, str) or not fmt.strip() or "\n" in fmt or fmt in LABEL_FORMATS:
        return None
    try:
        parts = list(string.Formatter().parse(fmt))
    except ValueError:
        return None
    names = [n for _t, n, _s, _c in parts if n is not None]
    if not names or any(n not in LABEL_FIELDS for n in names):
        return None
    if any(spec or conv for _t, n, spec, conv in parts if n is not None):
        return None
    return names


def _open_on_purpose(view: HarnessView, c: ConnectorView, roles: bool = True) -> str:
    """The field `no`, for the pins of `c` with no wire, in pin order, once, joined by ", ": the
    short name of the pin role in `label_not_connected_roles` ("no SGND"; without the key
    signal_ground reads SGND), else the signal when `label_not_connected` names it. Without
    `roles` only the signals (the header mark after [no SGND*])."""
    patterns = _plan_value(view, "label_not_connected")
    if not isinstance(patterns, list):
        patterns = []
    named = _plan_value(view, "label_not_connected_roles") if roles else {}
    if not isinstance(named, dict):
        named = {"signal_ground": "SGND"}
    ends = {
        (cid, pin)
        for w in view.wires()
        for cid, pin in ((w.from_connector, w.from_pin), (w.to_connector, w.to_pin))
    }
    seen: list[str] = []
    for pin in c.pins:
        if (c.id, pin) in ends:
            continue
        role, sig = c.pin(pin).role, c.signals.get(pin, "")
        if role and isinstance(named.get(role), str):
            text = str(named[role])
        elif sig and any(isinstance(p, str) and fnmatchcase(sig, p) for p in patterns):
            text = sig
        else:
            continue
        if text not in seen:
            seen.append(text)
    return ", ".join("no " + t for t in seen)


def _mpn_of(view: HarnessView, c: ConnectorView) -> str:
    """The MPN of a connector: its WireViz `mpn`, else the `part_number` of its `part_id` in a
    reviewed `parts.json`, else ""."""
    own = _flat(getattr(view.harness.connectors[c.id], "mpn", None))
    if own:
        return own
    f = view.config.file("parts")
    parts = f.data.get("parts") if f.present and not f.placeholder else None
    entry = parts.get(c.meta.part_id or "") if isinstance(parts, dict) and c.meta.part_id else None
    number = entry.get("part_number") if isinstance(entry, dict) else None
    return _flat(number) if isinstance(number, (str, int, float)) else ""


def label_of(view: HarnessView, c: ConnectorView) -> str:
    """The label of a connector as the plan must show it, "" when its format gives none; worked
    out again from `plan.json` (the check of the Labels sheet, the headings and the harness
    sheet). Without a format: the typed label, else the MPN form (R100) and the field `no`."""
    fmt = _plan_value(view, "label_format")
    names = _label_fields(fmt)
    if names is None and fmt not in LABEL_FORMATS:
        fmt = None  # no format, or one that is not allowed: the default
    m = c.meta
    device, plug = m.mates_device or m.mates_harness, m.mates_connector
    if names is not None:
        assert isinstance(fmt, str)
        values = {
            "harness": view.name, "device": device or TO_FILL, "connector": plug or TO_FILL,
            "id": c.id, "type": c.type or TO_FILL, "label": m.label or TO_FILL,
            "mpn": _mpn_of(view, c) or TO_FILL,
            "no": _open_on_purpose(view, c) if "no" in names else "",
        }  # fmt: skip
        return fmt.format(**values).rstrip()
    if fmt == "sidecar" or (fmt is None and m.label):
        return m.label or ""
    no = _open_on_purpose(view, c) if fmt is None else ""  # the default ends with it (TPL-18)
    if not device and not plug:
        where = f"{view.name}:{c.id}"
    else:
        where = ":".join((view.name, device or TO_FILL, plug or TO_FILL))
    if fmt == "harness_device_connector":
        return where
    front = c.type if fmt == "type_harness_device_connector" else _mpn_of(view, c)
    return f"{front or TO_FILL} [{where}] {no}".rstrip()


def _match_key(v: Value) -> tuple[int, Value]:
    return (0, v.casefold()) if isinstance(v, str) else (1, v)


@dataclass
class _Line:
    """One near pin row: the pin, whether it is a row of the CON_ sheet (boxed), whether it has
    a wire, the wire chosen for it, the joint (the splices of its group, ` + `) and the wire
    after it, and the far end (connector, pin, the wire that ends there)."""

    pin: str
    boxed: bool
    wired: bool
    wire: WireView | None = None
    joint: str = ""
    second: WireView | None = None
    end: tuple[str, str, WireView] | None = None
