# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The label and the heading of a connector, and the rows of the sheets Production and Cut list:
a row per wire end, the lengths in mm and the cut length from rear to rear."""

from __future__ import annotations

from decimal import Decimal

from hds.adapter import ConnectorView, HarnessView, WireView
from hds.config import (
    KINDS_DIR,
    LABEL_DEFAULT,
    OUTPUT_FILES,
    connector_label_text,
    label_format,
    label_mpn,
    label_not_connected,
    label_open_roles,
    label_pattern_fields,
    not_connected_text,
)
from hds.meta import ConnectorMeta
from hds.ods.odf import (
    Cell,
)
from hds.ods.plan.base import (
    BAND,
    CELL,
    DOT,
    FILL,
    MM_PER_UNIT,
    NO_SHIELD,
    NOT_LONGER,
    OPEN_END,
    RUN_ON,
    SPLICE,
    TO_FILL,
    Body,
    Value,
    _cells,
    _colour_cells,
    _end_text,
    _figure,
    _lead_cell,
    _or_fill,
    _parts,
    _wire_key,
    has_emc_class,
    has_leads,
    leads_text,
    spliced_end,
    wire_ends,
)
from hds.pin_matrix import NOT_CONNECTED
from hds.pin_rows import natural_key


def connector_label(view: HarnessView, c: ConnectorView) -> str | None:
    """The label of a connector in the label format of the config (`hds.config.label_format`,
    `connector_label_text`): by default the sidecar `label` when one is typed, else
    `MPN [HARNESS:DEVICE:DEVICE CONNECTOR]` (R100); `sidecar`: the sidecar `label` (None when
    there is none); HARNESS:DEVICE:DEVICE CONNECTOR, `to fill in` for the one of the two that is
    missing (an inline connector names the harness it plugs into in place of the device, sidecar
    `mates_harness`), and HARNESS:ID for a connector that plugs into nothing; with
    `type_harness_device_connector` or `mpn_harness_device_connector` the WireViz type or the
    MPN before that in brackets (`CONN-EX-25 [H1:CDH:J3]`, `to fill in` when it is not given);
    or the pattern of the team (`{harness}-{device}/{connector}`), `to fill in` for each field
    without a value. The MPN is the WireViz `mpn`, else the `part_number` of the sidecar
    `part_id` in a reviewed `parts.json`."""
    m = c.meta
    fmt = label_format(view.config)
    no = ""
    if fmt == LABEL_DEFAULT or "no" in (label_pattern_fields(fmt) or ()):
        wired = {
            pin
            for w in view.wires()
            for cid, pin in ((w.from_connector, w.from_pin), (w.to_connector, w.to_pin))
            if cid == c.id and pin is not None
        }
        roles = {p: c.pin(p).role for p in c.pins}
        no = not_connected_text(
            label_not_connected(view.config), c.pins, c.signals, wired, roles,
            label_open_roles(view.config),
        )  # fmt: skip
    wv = view.harness.connectors.get(c.id)
    values = {
        "harness": view.name,
        "device": m.mates_device or m.mates_harness,
        "connector": m.mates_connector,
        "id": c.id,
        "type": c.type,
        "label": m.label,
        "mpn": label_mpn(getattr(wv, "mpn", None), m.part_id, _parts(view)),
        "no": no,
    }
    return connector_label_text(fmt, values)


def mates_text(m: ConnectorMeta) -> str:
    """What a connector plugs into, for the heading of its block: the device, `harness W011`
    for an inline connector (sidecar `mates_harness`, R31), else `to fill in`."""
    if m.mates_device:
        return m.mates_device
    return f"harness {m.mates_harness}" if m.mates_harness else TO_FILL


def _wire_label(w: WireView) -> Value:
    return _or_fill(w.meta.label or w.label)


# ---- Production ---------------------------------------------------------------------------------


def connector_heading(view: HarnessView, c: ConnectorView, full: bool = False) -> str:
    """The heading of a connector block; `full` adds the data of the Pinout sheet."""
    m = c.meta
    kind = SPLICE if c.is_splice else "connector"
    typ = " ".join(x for x in (c.type, c.subtype) if x) or TO_FILL
    parts = [c.id, kind, f"type: {typ}", f"part: {m.part_id or TO_FILL}"]
    if c.is_splice:  # a crimp splice or a solder joint: the termination of its pin
        parts.append(f"termination: {splice_termination(c) or TO_FILL}")
    if not c.is_splice:
        parts.append(f"mates: {mates_text(m)} / {m.mates_connector or TO_FILL}")
        parts.append(f"length to: {m.length_to or TO_FILL}")
        label = connector_label(view, c)
        if label:
            parts.append(f"label: {label}")
    if full:
        depth = TO_FILL if m.depth_mm is None else _figure(m.depth_mm)
        cycles = TO_FILL if m.max_mating_cycles is None else str(m.max_mating_cycles)
        parts += [
            f"manufacturer: {m.manufacturer or TO_FILL}",
            f"ICD: {m.icd_doc or TO_FILL} version {m.icd_version or TO_FILL}",
            f"depth [mm]: {depth}",
            f"max mating cycles: {cycles}",
        ]
    return DOT.join(parts)


def splice_termination(c: ConnectorView) -> str | None:
    """The termination of a splice (`crimp` or `solder`): the sidecar `termination` of its pin."""
    return c.pin(c.pins[0]).termination if c.pins else None


def harness_kind(view: HarnessView) -> Value:
    """The kind of the harness in words (`FM (flight model harness)`), or `to fill in`."""
    kind = view.meta.harness.kind
    return f"{kind} ({view.config.types.kind_name(kind) or kind})" if kind else TO_FILL


def config_set(view: HarnessView) -> str | None:
    """Which config files the kind of the harness chose, in words; None without a folder."""
    if view.config.directory is None:
        return None
    kind = view.config.kind
    if not kind:
        return "the base files (no harness kind)"
    own = [view.config.file(n).source for n in OUTPUT_FILES if view.config.file(n).kind == kind]
    if not own:
        return f"harness kind {kind}: no file in {KINDS_DIR}/{kind}/ used, the base files"
    # 6.48.0: a file of a kind changes the keys that it holds, the base file gives the others
    return f"harness kind {kind}: {', '.join(own)} over the base files (the keys they hold)"


def _length_to(c: ConnectorView | None) -> Value:
    if c is None:
        return OPEN_END
    return _or_fill(c.meta.length_to)


def _shielded(view: HarnessView) -> frozenset[str]:
    """The cables that have a shield."""
    return frozenset(c.id for c in view.cables() if c.shield)


def _shield_end(view: HarnessView, w: WireView, end: str, shielded: frozenset[str]) -> Value:
    """How the shield ends at end `a` (from) or `b` (to): the wire's own sidecar record first,
    then the record of the cable's shield (wire `s`). `shielded`: `_shielded(view)`."""
    if w.cable not in shielded:
        return NO_SHIELD
    records = (w.meta, view.meta.wire(w.cable, "s"))
    kind = next(
        (getattr(r, f"shield_end_{end}") for r in records if getattr(r, f"shield_end_{end}")), None
    )
    pin = next(
        (getattr(r, f"shield_pin_{end}") for r in records if getattr(r, f"shield_pin_{end}")), None
    )
    if not kind:
        return TO_FILL
    return f"{kind} (pin {pin})" if pin else str(kind)


def _goes_to(view: HarnessView, cid: str | None, pin: str | None) -> str:
    if cid is None:
        return OPEN_END
    far = view.connector(cid)
    return f"{cid}.{pin} ({SPLICE})" if far is not None and far.is_splice else f"{cid}.{pin}"


def _gauge(w: WireView) -> Value:
    gauge = None
    if w.gauge and not w.is_shield:
        gauge = f"{w.gauge} {w.gauge_unit}" if w.gauge_unit else w.gauge
    return _or_fill(gauge)


def in_mm(value: Value, unit: str | None) -> Value:
    """A length in `unit` in mm, with exact decimals; a text (`to fill in`) as it is. A unit
    other than mm, cm or m has no mm here: the length is shown as written (`3 ft`)."""
    if isinstance(value, str):
        return value
    per = MM_PER_UNIT.get(unit or "")
    if per is None:
        return f"{_figure(value)} {unit or TO_FILL}"
    mm = Decimal(repr(round(value, 9))) * per
    return int(mm) if mm == mm.to_integral_value() else float(mm)


def _length(w: WireView) -> Value:
    """The length in mm; `to fill in` when WireViz holds no length (0 or less)."""
    return in_mm(round(w.length, 9), w.length_unit) if w.length > 0 else TO_FILL


def _wire_row(
    view: HarnessView,
    here: ConnectorView,
    pin: str,
    w: WireView,
    end: str,
    shielded: frozenset[str],
    emc: bool,
    leads: bool = False,
) -> tuple[Cell, ...]:
    far_cid, far_pin = (w.to_connector, w.to_pin) if end == "a" else (w.from_connector, w.from_pin)
    far = view.connector(far_cid) if far_cid is not None else None
    signal = view.signal_of(here.id, pin) or view.signal_of(far_cid, far_pin)
    strip = w.meta.strip_a_mm if end == "a" else w.meta.strip_b_mm
    first: tuple[Value, ...] = (
        pin,
        _or_fill(signal),
        w.id,
        _goes_to(view, far_cid, far_pin),
        _or_fill(w.meta.part_id),
    )
    rest: tuple[Value, ...] = (
        _gauge(w),
        _length(w),
        _length_to(here),
        _length_to(far),
        _wire_label(w),
        _shield_end(view, w, end, shielded),
        _shield_end(view, w, "b" if end == "a" else "a", shielded),
        _or_fill(strip),
    )
    lead: tuple[Cell, ...] = ()
    if leads:  # the lead of a spliced end here; an empty cell at the other ends (HF6-01)
        lead = (_lead_cell(view, here, pin) if spliced_end(here) else Cell("", CELL),)
    cells = (*_cells(first), *_colour_cells(w.colour), *lead, *_cells(rest))
    cells += (Cell("", CELL),)  # Done: an empty box to tick by hand
    if emc:
        cells += _cells((_or_fill(w.meta.emc_class),))
    return cells


def _plain_row(pin: str, signal: str, what: str) -> tuple[Cell, ...]:
    return (Cell(pin, CELL), Cell(signal, CELL), Cell(what, RUN_ON))


def _close_run(body: Body, spare: list[str]) -> None:
    """A run of spare pins as one row "3 to 9"; `to` and not a dash: a pin name may hold one."""
    if spare:
        text = spare[0] if len(spare) == 1 else f"{spare[0]} to {spare[-1]}"
        body.append(_plain_row(text, "", NOT_CONNECTED))
        spare.clear()


def production_body(view: HarnessView) -> Body:
    at = wire_ends(view)
    shielded = _shielded(view)
    emc = has_emc_class(view)
    leads = has_leads(view)
    body: Body = []
    for c in sorted(view.connectors(), key=lambda x: (x.is_splice, natural_key(x.id))):
        body.append((Cell(connector_heading(view, c), BAND),))
        spare: list[str] = []
        for p in c.pins:
            ends = at.get((c.id, p), [])
            signal = c.signals.get(p, "")
            if not ends and not signal:
                spare.append(p)
                continue
            _close_run(body, spare)
            if not ends:
                body.append(_plain_row(p, signal, NOT_CONNECTED))
            for w, end in ends:
                body.append(_wire_row(view, c, p, w, end, shielded, emc, leads))
        _close_run(body, spare)
    return body


# ---- Cut list -----------------------------------------------------------------------------------


def _taken_off(c: ConnectorView | None) -> Decimal | None:
    """The depth in mm that an end takes off the length: 0 for an open end and a rear end, the
    sidecar `depth_mm` for a face end; None when it is not known."""
    if c is None or c.meta.length_to == "rear":
        return Decimal(0)
    if c.meta.length_to == "face" and c.meta.depth_mm is not None:
        return Decimal(repr(c.meta.depth_mm))
    return None


def cut_length(w: WireView, a: ConnectorView | None, b: ConnectorView | None) -> Value:
    """The length from rear to rear: the WireViz length less the depth of each face end, in the
    unit of the length, with exact decimals (REQ-WIRE-09). `to fill in` when a value is missing
    or a depth is to be taken off a length in a unit other than mm, cm or m."""
    depths = (_taken_off(a), _taken_off(b))
    if w.length <= 0 or depths[0] is None or depths[1] is None:
        return TO_FILL
    depth_mm = depths[0] + depths[1]
    length = Decimal(repr(round(w.length, 9)))
    if depth_mm:
        per_unit = MM_PER_UNIT.get(w.length_unit or "")
        if per_unit is None:
            return TO_FILL
        length -= depth_mm / per_unit
    if length <= 0:
        return NOT_LONGER
    return int(length) if length == length.to_integral_value() else float(length)


def cut_length_mm(w: WireView, a: ConnectorView | None, b: ConnectorView | None) -> Value:
    """The cut length from rear to rear (`cut_length`) in mm; when the unit has no mm and
    nothing is taken off, the length as written (`3 ft`)."""
    return in_mm(cut_length(w, a, b), w.length_unit)


def cut_list_body(view: HarnessView) -> Body:
    leads = has_leads(view)
    body: Body = []
    for w in sorted(view.wires(), key=_wire_key):
        a = view.connector(w.from_connector) if w.from_connector is not None else None
        b = view.connector(w.to_connector) if w.to_connector is not None else None
        values: tuple[Value, ...] = (
            _gauge(w),
            _length(w),
            _length_to(a),
            _length_to(b),
            cut_length_mm(w, a, b),
            _or_fill(w.meta.strip_a_mm),
            _or_fill(w.meta.strip_b_mm),
            _end_text(w.from_connector, w.from_pin),
            _end_text(w.to_connector, w.to_pin),
            _wire_label(w),
        )
        lead: tuple[Cell, ...] = ()
        if leads:  # the leads of its spliced ends, `ADCS_J2.2: Brown (BN)` (HF6-01)
            text, missing = leads_text(view, w)
            lead = (Cell(text, FILL if missing else CELL),)
        body.append((*_cells((w.id, w.cable)), *_colour_cells(w.colour), *lead, *_cells(values)))
    return body
