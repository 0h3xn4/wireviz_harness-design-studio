# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The rows that the sheets Production, Pin matrix, Cut list, BOM, Budget, Pinout and Labels must
hold, worked out again from the view."""

from __future__ import annotations

from collections.abc import Callable
from fnmatch import fnmatchcase
from fractions import Fraction
from typing import Any

from hds.adapter import AccessoryView, CableView, HarnessView, WireView
from hds.ods.verify53 import label_of
from hds.vocabulary import Types
from wireviz.wv_bom import bom_list, generate_bom

try:  # defusedxml refuses entity expansion and DTDs
    from defusedxml import ElementTree as _SafeET
except ImportError:  # pragma: no cover - defusedxml is a dependency of hds
    _SafeET = None
from hds.ods.verify.base import (
    B_END,
    BOM_PART_COLUMNS,
    BUDGET_MM,
    BUDGET_UNITS,
    HEADS,
    MM,
    NOT_CONNECTED,
    OPEN,
    SEP,
    TO_FILL,
    Rows,
    Value,
    _at,
    _colour_words,
    _emc,
    _end_row,
    _ends,
    _gauge,
    _given,
    _heading,
    _leads,
    _leads_of,
    _length,
    _measured_to,
    _mm_of,
    _nat,
    _parts,
    _plugs,
    _wire_label,
    _wire_order,
)


def _production(view: HarnessView) -> Rows:
    ends = _ends(view)
    shielded = frozenset(c.id for c in view.cables() if c.shield)
    emc = _emc(view)
    leads = _leads(view)
    rows: Rows = []
    order = sorted(view.connectors(), key=lambda c: (c.is_splice, _nat(c.id)))
    for c in order:
        rows.append((_heading(view, c.id, False),))
        run: list[str] = []
        for p in [*c.pins, None]:  # None closes the last run
            here = ends.get((c.id, p), []) if p is not None else []
            signal = c.signals.get(p, "") if p is not None else ""
            if p is not None and not here and not signal:
                run.append(p)
                continue
            if run:
                pins = run[0] if len(run) == 1 else f"{run[0]} to {run[-1]}"
                rows.append((pins, "", NOT_CONNECTED))
                run = []
            if p is None:
                break
            if not here:
                rows.append((p, signal, NOT_CONNECTED))
            rows += [_end_row(view, c.id, p, w, end, shielded, emc, leads) for w, end in here]
    return rows


def _pin_matrix(view: HarnessView) -> tuple[tuple[str, ...], Rows]:
    """The headings and rows of Pin matrix, worked out wire by wire: a block for each connector
    that is the A end of a wire (Production order), its far connectors (natural order, an open
    end last) over their pairs of columns, then each pin in natural order: a row for each wire
    that starts there, `not connected` for a pin with no wire, `B end: <wires>` for a pin where
    wires only end."""
    starts: dict[str, dict[str, list[WireView]]] = {}
    arrive: dict[tuple[str, str], list[str]] = {}
    for w in sorted(view.wires(), key=_wire_order):
        if w.from_connector is not None and w.from_pin is not None:
            starts.setdefault(w.from_connector, {}).setdefault(w.from_pin, []).append(w)
        if w.to_connector is not None and w.to_pin is not None:
            arrive.setdefault((w.to_connector, w.to_pin), []).append(f"{w.cable}:{w.wire}")
    rows: Rows = []
    widest = 0
    base = len(HEADS["Pin matrix"])
    for c in sorted(view.connectors(), key=lambda x: (x.is_splice, _nat(x.id))):
        if c.id not in starts:
            continue
        far = {w.to_connector for ws in starts[c.id].values() for w in ws}
        order = sorted((f for f in far if f is not None), key=_nat) + (
            [None] if None in far else []
        )
        widest = max(widest, len(order))
        names = [OPEN if f is None else f for f in order]
        typ = " ".join(filter(None, (c.type, c.subtype))) or TO_FILL
        kind = "splice" if c.is_splice else "connector"
        rows.append((SEP.join((c.id, kind, f"type: {typ}", f"far ends: {', '.join(names)}")),))
        rows.append(
            ("",) * base + tuple(x for n in names for x in (f"{n}: pin", f"{n}: pin label"))
        )
        for p in sorted(c.pins, key=_nat):
            label = c.signals.get(p, "")
            mine = starts[c.id].get(p, [])
            if not mine:
                came = arrive.get((c.id, p))
                rows.append((p, label, B_END + ", ".join(came) if came else NOT_CONNECTED))
            for w in mine:
                pair: tuple[Value, ...] = (OPEN, "")
                if w.to_connector is not None:
                    pair = (str(w.to_pin), view.signal_of(w.to_connector, w.to_pin) or "")
                gap = ("",) * (2 * order.index(w.to_connector))
                rows.append(
                    (
                        p,
                        label,
                        f"{w.cable}:{w.wire}",
                        _given(w.colour),
                        _colour_words(w.colour),
                        _gauge(w),
                        _length(w),
                        *gap,
                        *pair,
                    )
                )
    head = HEADS["Pin matrix"]
    for n in range(1, widest + 1):
        head += (f"Far end {n}: pin", f"Far end {n}: pin label")
    return head, rows


def _off(view: HarnessView, cid: str | None) -> Fraction | None:
    """What one end takes off the length, in mm: nothing at an open or a rear end, the depth at
    a face end; None when that is not known."""
    c = view.connector(cid) if cid else None
    if c is None or c.meta.length_to == "rear":
        return Fraction(0)
    if c.meta.length_to == "face" and c.meta.depth_mm is not None:
        return Fraction(repr(c.meta.depth_mm))
    return None


def _cut(view: HarnessView, w: WireView) -> Value:
    """The length from rear to rear in mm, worked out with fractions."""
    a, b = _off(view, w.from_connector), _off(view, w.to_connector)
    if not w.length > 0 or a is None or b is None:
        return TO_FILL
    rest = Fraction(repr(round(w.length, 9)))
    if a + b:
        if w.length_unit not in MM:
            return TO_FILL
        rest -= (a + b) / MM[str(w.length_unit)]
    if rest <= 0:
        return "not longer than the depths"
    return _mm_of(rest, w.length_unit)


def _cut_list(view: HarnessView) -> Rows:
    leads = _leads(view)
    return [
        (
            f"{w.cable}:{w.wire}",
            w.cable,
            _given(w.colour),
            _colour_words(w.colour),
            *((_leads_of(view, w),) if leads else ()),
            _gauge(w),
            _length(w),
            _measured_to(view, w.from_connector),
            _measured_to(view, w.to_connector),
            _cut(view, w),
            _given(w.meta.strip_a_mm),
            _given(w.meta.strip_b_mm),
            _at(w.from_connector, w.from_pin),
            _at(w.to_connector, w.to_pin),
            _wire_label(w),
        )
        for w in sorted(view.wires(), key=_wire_order)
    ]


def _open_ends(view: HarnessView) -> list[str]:
    out = []
    for w in sorted(view.wires(), key=_wire_order):
        for end, cid in (("A", w.from_connector), ("B", w.to_connector)):
            if cid is None:
                out.append(f"{w.cable}:{w.wire} end {end}")
    return out


def _unwired(view: HarnessView) -> list[tuple[str, str]]:
    """The connectors, then the cables, of the YAML that no connection set names (neither as
    themselves nor as the template `T` of `T.X1`), each as (kind, name) in natural order."""
    sep = view.harness.options.template_separator
    names: set[str] = set()
    todo: list[object] = [view.yaml_data.get("connections")]
    while todo:
        x = todo.pop()
        if isinstance(x, list):
            todo += x
        elif isinstance(x, dict | str):
            for n in [x] if isinstance(x, str) else map(str, x):
                names |= {n, n.split(sep, 1)[0]}
    out = []
    for section, kind, made in (
        ("connectors", "connector", view.harness.connectors),
        ("cables", "cable", view.harness.cables),
    ):
        raw = view.yaml_data.get(section)
        declared = [str(k) for k in raw] if isinstance(raw, dict) else []
        out += [(kind, n) for n in sorted(declared, key=_nat) if n not in made and n not in names]
    return out


def _no_family(view: HarnessView) -> list[str]:
    """The connectors (no splice, no joint) with a pigtail code, or a WireViz type or subtype
    that holds the letters and digits of a family name before its `(`, that no pattern of any
    family of `parts.json` matches by contact part, mpn, type or part ID (R104 TPL-28), each as
    `J1 (MPN, pigtail CODE)` or `J1 (MPN, type TYPE)` in the order of the harness."""
    fams = view.config.file("parts").data.get("families")
    if not isinstance(fams, dict) or not fams:
        return []

    def bare(t: str) -> str:
        return "".join(ch for ch in t if ch.isalnum()).casefold()

    out = []
    for c in view.connectors():
        if c.is_splice or c.is_joint:
            continue
        mpn = getattr(view.harness.connectors.get(c.id), "mpn", None)
        mpn = mpn.strip() if isinstance(mpn, str) and mpn.strip() else None
        names = [mpn, c.type, c.meta.part_id, *(c.pin(p).contact_part for p in c.pins)]
        texts = [n.strip().casefold() for n in names if isinstance(n, str) and n.strip()]
        pats = [str(x).casefold() for r in fams.values() for x in r.get("match", [])]
        if any(fnmatchcase(t, x) for t in texts for x in pats):
            continue
        typed = " ".join(t.strip() for t in (c.type, c.subtype) if t and t.strip())
        stems = [bare(str(f).split("(")[0]) for f in fams]
        code = (c.meta.pigtail or "").strip()
        if not code and not any(st and st in bare(typed) for st in stems):
            continue
        part = mpn or (c.meta.part_id or "").strip() or "no MPN"
        out.append(f"{c.id} ({part}, {f'pigtail {code}' if code else f'type {typed}'})")
    return out


def _contacts(view: HarnessView) -> list[tuple[str, list[str]]]:
    found: dict[str, list[str]] = {}
    for c in sorted(view.connectors(), key=lambda x: _nat(x.id)):
        for p in c.pins:
            if c.pin(p).contact_part:
                found.setdefault(str(c.pin(p).contact_part), []).append(f"{c.id}.{p}")
    return sorted(found.items(), key=lambda kv: _nat(kv[0]))


def _bom(view: HarnessView) -> tuple[tuple[str, ...], Rows]:
    entries = generate_bom(view.harness)
    table = bom_list(entries)
    head = tuple(str(h) for h in table[0])
    rows: Rows = []
    for entry, texts in zip(entries, table[1:], strict=True):
        row: list[Value] = []
        for h, text in zip(head, texts, strict=True):
            if h == "Id":
                row.append(int(entry["id"]))
            elif h == "Qty":
                row.append(entry["qty"] if entry["qty"] > 0 else TO_FILL)
            elif h in BOM_PART_COLUMNS:
                row.append(text or TO_FILL)
            else:
                row.append(str(text))
        rows.append(tuple(row))

    def line(what: str, where: list[str]) -> tuple[Value, ...]:
        cells: dict[str, Value] = {
            "Description": what,
            "Qty": len(where),
            "Designators": ", ".join(where),
        }
        return tuple(cells.get(h, "") for h in head)

    contacts = _contacts(view)
    if contacts:
        rows.append(("Contact parts of the sidecar (contact_part); not in the WireViz BOM",))
        rows += [line(f"Contact part {part}", pins) for part, pins in contacts]
    loose = _open_ends(view)
    if loose:
        rows.append(("Open ends (a wire end on no connector); not in the WireViz BOM",))
        rows.append(line("Open end", loose))
    unwired = _unwired(view)
    if unwired:
        rows.append(
            (
                "Connectors and cables of the .yml without a wire (in no connection set); not in "
                "the WireViz BOM",
            )
        )
        for kind, what in (("connector", "Connector"), ("cable", "Cable")):
            names = [n for k, n in unwired if k == kind]
            if names:
                rows.append(line(f"{what} without a wire", names))
    return head, rows


# ---- Budget (worked out again with fractions: wire by wire, piece by piece) ----------------------


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def _frac_value(f: Fraction | None) -> Value:
    if f is None:
        return TO_FILL
    return int(f) if f.denominator == 1 else float(f)


def _cable_length(c: CableView) -> Fraction | None:
    unit = (c.length_unit or "").strip()
    if not c.length > 0 or unit not in BUDGET_MM:
        return None
    return Fraction(repr(round(c.length, 9))) * BUDGET_MM[unit]


def _budget_lengths(cables: list[CableView]) -> Rows:
    """The length per gauge (natural order, a cable without a gauge last) and per cable."""
    if not cables:
        return []
    gauges: dict[str, list[CableView]] = {}
    for c in cables:
        g = (f"{c.gauge} {c.gauge_unit}" if c.gauge_unit else c.gauge) if c.gauge else ""
        gauges.setdefault(g, []).append(c)

    def order(g: str) -> tuple[str, int, float, object]:  # by unit, then by number
        c = gauges[g][0]
        try:
            n = float(c.gauge or "")
        except ValueError:
            n = float("nan")
        plain = n == n and abs(n) != float("inf")
        return ((c.gauge_unit or "").casefold(), 0 if plain else 1, n if plain else 0, _nat(g))

    rows: Rows = [("Length per gauge",)]
    for g in sorted((k for k in gauges if k), key=order) + ([""] if "" in gauges else []):
        wires = sum(c.wirecount for c in gauges[g])
        lost = sum(c.wirecount for c in gauges[g] if _cable_length(c) is None)
        total = sum((_cable_length(c) or Fraction(0)) * c.wirecount for c in gauges[g])
        note = f"{_plural(lost, 'wire')} without a length in mm" if lost else ""
        rows.append(("gauge", g or TO_FILL, "", wires, TO_FILL if lost else
                     _frac_value(Fraction(total)), "", "", "", note))  # fmt: skip
    rows.append(("Length per cable",))
    for c in cables:
        rows.append(("cable", c.id, "", c.wirecount, _frac_value(_cable_length(c)),
                     "", "", "", ""))  # fmt: skip
    return rows


def _mass_of(view: HarnessView) -> Callable[[str | None, str, str], tuple[Fraction | None, str]]:
    """(part, key, what) -> (the mass `key` of the part in a reviewed parts.json, "") or (None,
    why not)."""
    f = view.config.file("parts")
    parts = _parts(view)
    problem = (
        "config/parts.json does not exist"
        if not f.present
        else f"{f.label} is a placeholder (not reviewed by a person yet)"
        if f.placeholder
        else ""
    )

    def mass(part: str | None, key: str, what: str) -> tuple[Fraction | None, str]:
        if not part:
            return None, f"no part_id of the {what} in the sidecar"
        if problem:
            return None, problem
        if part not in parts:
            return None, f"{part} is not in config/parts.json"
        v = parts[part].get(key)
        if isinstance(v, bool) or not isinstance(v, int | float) or not v >= 0:
            return None, f"config/parts.json gives no {key} for {part}"
        return Fraction(repr(v)) if isinstance(v, float) else Fraction(v), ""

    return mass


# why an accessory whose part gives only the other mass has none (as `hds.budget` says it)
_OTHER_MASS = {
    "mass_g": ("mass_g_per_m", "it gives mass_g_per_m: the accessory is counted in pieces; give "
               "it the unit mm, cm, m, km, in or ft to count its length"),
    "mass_g_per_m": ("mass_g", "it gives mass_g: the accessory is counted by its length; give "
                     "it no length unit and no length multiplier to count it in pieces"),
}  # fmt: skip


def _accessory_row(
    a: AccessoryView,
    cable: CableView | None,
    mass: Callable[[str | None, str, str], tuple[Fraction | None, str]],
    rows: Rows,
    got: list[Fraction | None],
) -> None:
    """The mass line of one accessory (roadmap R146): a length (multiplier `length` or
    `total_length` of its cable, or the unit mm, cm, m, km, in or ft) times `mass_g_per_m`, else
    its BOM quantity (qty times the multiplier) times `mass_g`."""
    qty = Fraction(repr(round(a.qty, 9)))
    count = qty * Fraction(repr(round(a.multiplier_value, 9)))
    unit = (a.unit or "").strip()
    length: Fraction | None = None
    if a.multiplier in ("length", "total_length") and cable is not None:
        key, one = "mass_g_per_m", _cable_length(cable)
        n = cable.wirecount if a.multiplier == "total_length" else 1
        length = None if one is None else qty * one * n
    elif unit in BUDGET_MM:
        key, length = "mass_g_per_m", count * BUDGET_MM[unit]
    else:
        key = "mass_g"
    per, note = mass(a.meta.part_id, key, "accessory")
    if per is None and note.startswith("config/parts.json gives no "):
        other, hint = _OTHER_MASS[key]
        if mass(a.meta.part_id, other, "accessory")[0] is not None:
            note += f" ({hint})"
    if key == "mass_g":
        got.append(None if per is None else per * count)
        rows.append(("accessory", a.name, a.meta.part_id or TO_FILL, _frac_value(count), "",
                     _frac_value(per), "", _frac_value(got[-1]), note))  # fmt: skip
        return
    if per is not None and length is None and cable is not None:
        note = (
            f"the cable {cable.id} has no length"
            if not cable.length > 0
            else f"the length unit of {cable.id} ({cable.length_unit or 'none'}) is not "
            f"{BUDGET_UNITS}"
        )
    got.append(None if per is None or length is None else per * length / 1000)
    part = a.meta.part_id or TO_FILL
    rows.append(("accessory", a.name, part, _frac_value(count), _frac_value(length), "",
                 _frac_value(per), _frac_value(got[-1]), note))  # fmt: skip


def _budget(view: HarnessView) -> Rows:
    """The rows of Budget: the length per gauge and per cable, then a mass line per connector
    (not a solder joint), contact part, cable and wire part, and shield, and the total."""
    cables = sorted(view.cables(), key=lambda c: _nat(c.id))
    mass = _mass_of(view)
    rows = [*_budget_lengths(cables), ("Mass",)]
    got: list[Fraction | None] = []

    def piece(kind: str, item: str, part: str | None, n: int) -> None:
        each, note = mass(part, "mass_g", kind)
        got.append(None if each is None else each * n)
        rows.append((kind, item, part or TO_FILL, n, "", _frac_value(each), "",
                     _frac_value(got[-1]), note))  # fmt: skip

    def run(kind: str, item: str, part: str | None, n: int, c: CableView) -> None:
        per_m, note = mass(part, "mass_g_per_m", kind)
        one = _cable_length(c)
        length = None if one is None else one * n
        if per_m is not None and length is None:
            note = (
                f"the cable {c.id} has no length"
                if not c.length > 0
                else f"the length unit of {c.id} ({c.length_unit or 'none'}) is not {BUDGET_UNITS}"
            )
        got.append(None if per_m is None or length is None else per_m * length / 1000)
        rows.append((kind, item, part or TO_FILL, n, _frac_value(length), "",
                     _frac_value(per_m), _frac_value(got[-1]), note))  # fmt: skip

    plugs = sorted(view.connectors(), key=lambda c: _nat(c.id))
    for plug in plugs:
        if not plug.is_joint:
            piece("connector", plug.id, plug.meta.part_id, 1)
    contacts: dict[str, list[str]] = {}
    for plug in plugs:
        for p in plug.pins:
            if plug.pin(p).contact_part:
                contacts.setdefault(str(plug.pin(p).contact_part), []).append(plug.id)
    for part in sorted(contacts, key=_nat):
        piece("contact", ", ".join(dict.fromkeys(contacts[part])), part, len(contacts[part]))
    for c in cables:
        own: dict[str, int] = {}
        for n in range(1, c.wirecount + 1):
            pid = view.meta.wire(c.id, str(n)).part_id or ""
            own[pid] = own.get(pid, 0) + 1
        for pid in sorted((k for k in own if k), key=_nat) + ([""] if "" in own else []):
            run("wire", c.id, pid or None, own[pid], c)
        if c.shield:
            run("shield", f"{c.id}:s", view.meta.wire(c.id, "s").part_id, 1, c)
    by_id = {c.id: c for c in cables}
    for a in sorted(view.accessories(), key=lambda a: (a.owner_kind != "connector",
                                                       _nat(a.owner), a.row)):  # fmt: skip
        _accessory_row(a, by_id.get(a.owner) if a.owner_kind == "cable" else None, mass, rows, got)
    lacking = got.count(None)
    total = sum((g for g in got if g is not None), Fraction(0))
    end = f"incomplete: {_plural(lacking, 'line')} without a mass" if lacking else "complete"
    rows.append(("total", "", "", "", "", "", "", _frac_value(total), end))
    return rows


def _faced(view: HarnessView) -> bool:
    """Whether a connector that is not a splice has rows in the sidecar."""
    return any(not c.is_splice and c.meta.rows is not None for c in view.connectors())


def _face_row(rows: tuple[tuple[str, ...], ...], pin: str) -> Value:
    """The row of `pin` (from 1), read here again from the rows; "" for a pin in no row."""
    return next((n for n, row in enumerate(rows, start=1) if pin in row), "")


def _crimp(
    parts: dict[str, dict[str, Any]], termination: str | None, part: str | None, types: Types
) -> Value:
    if types.crimped(termination) is False:  # solder, or crimped: false in config/types.json
        return ""
    tool = (parts.get(part) or {}).get("crimp_tool") if part else None
    return tool if isinstance(tool, str) and tool else TO_FILL


def _pinout(view: HarnessView) -> Rows:
    ends = _ends(view)
    faced = _faced(view)
    parts = _parts(view)
    rows: Rows = []
    for c in _plugs(view):
        face = c.meta.rows.rows if c.meta.rows is not None else ()
        rows.append((_heading(view, c.id, True),))
        for p in c.pins:
            m = c.pin(p)
            ids = list(dict.fromkeys(f"{w.cable}:{w.wire}" for w, _ in ends.get((c.id, p), [])))
            data: tuple[Value, ...] = (
                _given(c.signals.get(p)),
                _given(m.direction),
                _given(m.level),
                _given(m.current_a),
                _given(m.role),
                _given(m.termination),
                _given(m.contact_part),
                # the writer names the crimp tool only for a pin with a wire (E2E-S-12)
                _crimp(parts, m.termination, m.contact_part, view.config.types) if ids else "",
                _given(m.function),
            )
            if not ids:  # a pin without a wire asks for nothing
                data = tuple("" if v == TO_FILL else v for v in data)
            rows.append(
                (
                    p,
                    *data,
                    ", ".join(ids) if ids else NOT_CONNECTED,
                    *((_face_row(face, p),) if faced else ()),
                )
            )
    return rows


def _labels(view: HarnessView) -> Rows:
    emc = _emc(view)
    kind = view.meta.harness.kind
    rows: Rows = [
        (view.name, "harness", "", "", _given(view.meta.harness.label)),
        (
            view.name,
            "harness kind",
            "",
            "",
            f"{kind} ({view.config.types.kind_name(kind) or kind})" if kind else TO_FILL,
        ),
    ]
    rows += [(c.id, "connector", "", "", _given(label_of(view, c))) for c in _plugs(view)]
    for w in sorted(view.wires(), key=_wire_order):
        wid, text = f"{w.cable}:{w.wire}", _wire_label(w)
        cls = (_given(w.meta.emc_class),) if emc else ()  # no class cell on the other rows
        rows.append((wid, "wire", "A", _at(w.from_connector, w.from_pin), text, *cls))
        rows.append((wid, "wire", "B", _at(w.to_connector, w.to_pin), text, *cls))
    return rows
