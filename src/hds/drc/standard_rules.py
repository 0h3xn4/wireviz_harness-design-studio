# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The rules of the archive's `drc/standard_rules.py`: requirements of ECSS-Q-ST-30-11C,
ECSS-E-ST-20-07C and ESCC 3901. Each rule is silent until its values exist (the opt-in profile
`ecss-q-st-30-11c`, or the team's own numbers in `config/`) and the parts carry the ratings it
needs; what it could not check is listed, so silence never looks like a pass.

Part ratings are keys of `ratings` of a part in `config/parts.json`:

  rated_voltage_v, dielectric_withstand_v   connector and wire working-voltage limits
  max_temp_c                                maximum rated temperature
  mating_cycles                             rated mating and de-mating cycles of a connector
  shield_insulated, conductive_finish       1 for yes (wire shield sheath, connector finish)

The working voltage of a pin is read from its sidecar `level` only when that is a plain voltage
(`28V`, `+28 V`, `5VDC`); a level word such as `3V3` is not read as a number.
"""

from __future__ import annotations

from collections import defaultdict

from hds.adapter import ConnectorView
from hds.pin_rows import face_gap, natural_key

from .context import (
    ESCC,
    POWER_ROLES,
    Ctx,
    E,
    Out,
    Part,
    Q,
    Rule,
    and_list,
    exceeds,
    level_volts,
    pin_ref,
)
from .rules import _judge_wires, bundle_k, shield_ends


def _connector_parts(ctx: Ctx) -> dict[str, list[str]]:
    """Part ID -> the connectors of this harness that use it."""
    out: dict[str, list[str]] = defaultdict(list)
    for c in ctx.connectors.values():
        if c.meta.part_id and not c.is_splice:
            out[c.meta.part_id].append(c.id)
    return out


def _wire_parts(ctx: Ctx) -> dict[str, list[str]]:
    out: dict[str, list[str]] = defaultdict(list)
    for w in ctx.wires:
        if w.meta.part_id:
            out[w.meta.part_id].append(w.id)
    return out


def connector_voltage_limit(
    parts: dict[str, Part], part_id: str | None, f_withstand: float | None, f_rated: float | None
) -> float | None:
    """Working voltage allowed by Table 6-10: the lower of the two limits that are known."""
    limits = []
    dwv = Ctx.rating(parts, part_id, "dielectric_withstand_v")
    rated = Ctx.rating(parts, part_id, "rated_voltage_v")
    if f_withstand is not None and dwv is not None:
        limits.append(f_withstand * dwv)
    if f_rated is not None and rated is not None:
        limits.append(f_rated * rated)
    return min(limits) if limits else None


def _connector_voltage(ctx: Ctx, out: Out) -> None:
    pins = [
        (c, p, v)
        for c in ctx.connectors.values()
        if not c.is_splice
        for p in c.pins
        if (v := level_volts(c.pin(p).level)) is not None
    ]
    if not pins:
        out.skip("No pin states a voltage as its level (for example 28V)")
        return
    fw = ctx.value("derating", "connector_voltage_factor_withstand")
    fr = ctx.value("derating", "connector_voltage_factor_rated")
    if not fw.ok and not fr.ok:
        out.skip(fw.reason)
        out.skip(fr.reason)
        return
    parts = ctx.parts(out)
    if parts is None:
        return
    unrated: set[str] = set()
    for c, p, volts in pins:
        limit = connector_voltage_limit(
            parts,
            c.meta.part_id,
            float(fw.value) if fw.ok else None,
            float(fr.value) if fr.ok else None,
        )
        if limit is None:
            unrated.add(c.meta.part_id or f"{c.id} (no part)")
        elif exceeds(volts, limit):
            out.hit(
                pin_ref(c.id, p),
                f"Pin {p} of {c.id} works at {volts:g} V but {c.meta.part_id} allows {limit:g} V "
                "after derating",
            )
    if unrated:
        out.skip(
            f"Connector working voltage was not checked for {and_list(sorted(unrated))}: the part "
            "has no rated or withstand voltage"
        )


def _wire_voltage(ctx: Ctx, out: Out) -> None:
    wires = [(w, v) for w in ctx.conductors() if (v := ctx.wire_volts(w)) is not None]
    if not wires:
        out.skip("No pin at a wire end states a voltage as its level (for example 28V)")
        return
    factor = ctx.need(out, "derating", "wire_voltage_factor")
    parts = ctx.parts(out)
    if factor is None or parts is None:
        return
    unrated: list[str] = []
    for w, volts in wires:
        rated = Ctx.rating(parts, w.meta.part_id, "rated_voltage_v")
        if rated is None:
            unrated.append(w.id)
        elif exceeds(volts, float(factor) * rated):
            out.hit(
                w.id,
                f"Wire {w.id} works at {volts:g} V but {w.meta.part_id} allows "
                f"{float(factor) * rated:g} V after derating",
            )
    if unrated:
        out.skip(
            f"Wire voltage was not checked for {and_list(unrated)}: no wire part with a rated "
            "voltage (sidecar part_id, parts.json rated_voltage_v)"
        )


def _temperature(ctx: Ctx, out: Out) -> None:
    users = {"connector": _connector_parts(ctx), "wire": _wire_parts(ctx)}
    if not users["connector"] and not users["wire"]:
        out.skip("No connector or wire names a part, so no maximum temperature is known")
        return
    ambient = ctx.need(out, "derating", "max_ambient_temperature_c")
    margins = {
        "connector": ctx.value("derating", "connector_temperature_margin_c"),
        "wire": ctx.value("derating", "wire_temperature_margin_c"),
    }
    parts = ctx.parts(out)
    if ambient is None or parts is None:
        return
    for what in ("connector", "wire"):
        if not users[what]:
            continue
        margin = margins[what]
        if not margin.ok:
            out.skip(f"{what.capitalize()} temperature margin not checked: {margin.reason}")
            continue
        no_rating = []
        for pid, objs in sorted(users[what].items()):
            top = Ctx.rating(parts, pid, "max_temp_c")
            if top is None:
                no_rating.append(pid)
                continue
            limit = top - float(margin.value)
            if exceeds(float(ambient), limit):
                for oid in sorted(objs, key=natural_key):
                    out.hit(
                        oid,
                        f"The hottest ambient temperature ({float(ambient):g} degC) is above "
                        f"{limit:g} degC, the limit for {what} part {pid} used by {oid} (maximum "
                        f"{top:g} degC, margin {float(margin.value):g} degC), before any "
                        "self-heating of the conductor",
                    )
        if no_rating:
            out.skip(
                f"Temperature margin was not checked for {what} part(s) {and_list(no_rating)}: "
                "the part has no max_temp_c rating"
            )


def _mating_cycles(ctx: Ctx, out: Out) -> None:
    conns = [c for c in ctx.connectors.values() if not c.is_splice]
    if not conns:
        return
    limit = ctx.need(out, "derating", "max_mating_cycles")
    if limit is None:
        return
    parts_needed = any(c.meta.max_mating_cycles is None for c in conns)
    parts = ctx.parts(out) if parts_needed else {}
    unknown = []
    for c in conns:
        rated: float | None = c.meta.max_mating_cycles
        if rated is None and parts is not None:
            rated = Ctx.rating(parts, c.meta.part_id, "mating_cycles")
        if rated is None:
            unknown.append(c.id)
        elif rated < float(limit):
            out.hit(
                c.id,
                f"{c.id} is rated for {rated:g} mating cycles, fewer than the {float(limit):g} "
                "that the programme may use",
            )
    if unknown:
        out.skip(
            f"Mating cycles were not checked for {and_list(unknown)}: no rated cycles (sidecar "
            "max_mating_cycles or part rating mating_cycles). The number of times a connector "
            "is really mated is a record kept by people"
        )


def _manufacturer(ctx: Ctx, out: Out) -> None:
    for cid in ctx.external_mates():
        c = ctx.connectors[cid]
        out.skip(
            f"{cid} plugs into {c.meta.mates_connector}"
            + (f" of {c.meta.mates_harness}.yml" if c.meta.mates_harness else "")
            + ", which is outside this harness: its "
            "manufacturer is not known here"
        )
    pairs = ctx.mated_connectors()
    if not pairs:
        return
    v = ctx.view.config.file("parts")
    parts: dict[str, Part] | None = None
    if v.usable:
        parts = ctx.parts(out)
    for a, b in pairs:
        ma, mb = ctx.manufacturer(a, parts), ctx.manufacturer(b, parts)
        if ma is None or mb is None:
            out.skip(f"The manufacturer of {a} or {b} is not known")
        elif ma.strip().casefold() != mb.strip().casefold():
            out.hit(
                a,
                f"{a} ({ma}) mates with {b} ({mb}): a connector and its mate should come from one "
                "manufacturer",
            )


def _wire_specification(ctx: Ctx, out: Out) -> None:
    used = _wire_parts(ctx)
    if not used:
        out.skip("No wire names a part (sidecar wires.<cable>.<wire>.part_id)")
        return
    parts = ctx.parts(out)
    if parts is None:
        return
    for pid in sorted(used, key=natural_key):
        p = parts.get(pid)
        approved = p is not None and str(p.get("approval") or "").strip().casefold() == "approved"
        if p is not None and approved and not str(p.get("specification") or "").strip():
            out.hit(
                pid,
                f"The approved wire part {pid} cites no specification, so its qualification "
                "cannot be traced",
            )


def _shield_bonding(ctx: Ctx, out: Out) -> None:
    cables = ctx.shielded_cables()
    if not cables:
        return
    if ctx.need(out, "emc", "shield_bonding") is None:
        return
    unknown = []
    for cid in cables:
        a, b, problem = shield_ends(ctx, cid)
        if problem:
            out.skip(f"Shield of {cid} not checked: {problem}")
        elif a is None or b is None:
            unknown.append(cid)
        elif (a, b) != ("backshell_360", "backshell_360"):
            out.hit(
                cid,
                f"The shield of {cid} is {a}/{b}; it must be bonded at both ends through the "
                "connector body or backshell (backshell_360)",
            )
    if unknown:
        out.skip(
            f"Shield bonding was not checked for {and_list(unknown)}: the sidecar gives no "
            "shield_end_a and shield_end_b"
        )


def _shield_parts(ctx: Ctx, out: Out) -> None:
    cables = ctx.shielded_cables()
    if not cables:
        return
    if ctx.need(out, "emc", "shield_bonding") is None:
        return
    parts = ctx.parts(out)
    if parts is None:
        return
    checks: list[tuple[str, str, str]] = []  # (kind, part, rating)
    for pid in sorted(_connector_parts(ctx)):
        checks.append(("connector", pid, "conductive_finish"))
    wire_parts = sorted({w.meta.part_id for w in ctx.wires if w.cable in cables and w.meta.part_id})
    for pid in wire_parts:
        checks.append(("wire", pid, "shield_insulated"))
    unknown = []
    for kind, pid, key in checks:
        value = Ctx.rating(parts, pid, key)
        if value is None:
            unknown.append(pid)
        elif value == 0:
            what = (
                "has no conductive finish"
                if kind == "connector"
                else "has no insulating sheath over the shield"
            )
            out.hit(pid, f"{pid} in {ctx.view.name} {what}")
    if unknown:
        out.skip(
            f"Shield finish and sheath were not checked for {and_list(sorted(set(unknown)))}: the "
            "part has no conductive_finish or shield_insulated rating"
        )


def _emc_class_split(ctx: Ctx, out: Out) -> None:
    out.skip(
        "One bundle per EMC class was not checked: it compares all harnesses between two units, "
        "and hds checks one harness at a time"
    )


def _is_power(c: ConnectorView, pin: str) -> bool:
    role = (c.pin(pin).role or "").strip().casefold()
    return role in POWER_ROLES and bool(c.signals.get(pin))


def _adjacent_power_return(ctx: Ctx, out: Out) -> None:
    """Power and return pins side by side (30-11C 6.11.3 a). On a connector with rows in the
    sidecar (`connectors.<c>.rows`), two pins that are both in rows are judged on the face
    (`hds.pin_rows.face_gap`); any other pair is judged in the order of the pin list. The face of
    a connector without rows is not guessed."""
    gap = ctx.need(out, "segregation", "power_return_gap_pins")
    if gap is None:
        return
    need = int(gap)
    used = ctx.used_pins()
    any_role = False
    no_rows: list[str] = []
    for c in ctx.connectors.values():
        if c.is_splice:
            continue
        order = list(c.pins)
        power = [p for p in order if _is_power(c, p)]
        any_role = any_role or bool(power)
        if len({c.signals[p] for p in power}) < 2:
            continue
        layout = c.meta.rows
        if layout is None:
            no_rows.append(c.id)
        _power_pairs(ctx, out, c, order, need, used)
    if not any_role:
        out.skip(
            "No named pin has the role power, return or ground (sidecar pins.<connector>.<pin>"
            ".role), so no power and return pins were compared"
        )
    elif no_rows:
        names = and_list(sorted(no_rows, key=natural_key))
        out.skip(
            f"Neighbours across the rows of the face of {names} were not checked: the sidecar "
            "gives no rows of the face (connectors.<connector>.rows), so only the order of the "
            "pin list was used"
        )


def _power_pairs(
    ctx: Ctx, out: Out, c: ConnectorView, order: list[str], need: int, used: set[tuple[str, str]]
) -> None:
    """The pairs of power or ground pins of different signals with fewer than `need` free
    contacts between them, in the order of the pin list."""
    layout = c.meta.rows
    placed = set(layout.names()) if layout is not None else set()

    def free(x: str) -> bool:
        return not c.signals.get(x) and (c.id, x) not in used

    found: list[tuple[tuple[int, int], str, str]] = []
    rings: list[str] = []
    outside: set[str] = set()
    for k, p in enumerate(order):
        if not _is_power(c, p):
            continue
        for m in range(k + 1, len(order)):
            q = order[m]
            if not _is_power(c, q) or c.signals[q] == c.signals[p]:
                continue
            pair = f"{c.signals[p]} (pin {p}) and {c.signals[q]} (pin {q})"
            target = f"{pin_ref(c.id, p)}+{pin_ref(c.id, q)}"
            if p in placed and q in placed:
                assert layout is not None
                g = face_gap(layout, p, q, need, free)
                if g is None or g.free is None or g.free >= need:
                    if g is not None and g.way == "rings":
                        rings.append(f"pins {p} and {q}")
                    continue
                if g.way == "across":
                    lo, hi = sorted(g.rows)
                    text = (
                        f"{c.id}: {pair} are neighbours on the face of the connector (rows {lo} "
                        f"and {hi}), with no unassigned contact between them"
                    )
                else:
                    text = (
                        f"{c.id}: {pair} have {g.free} unassigned contact(s) between them along "
                        f"{g.way} {g.rows[0]} of the face, fewer than the {need} required"
                    )
                found.append(((k, m), target, text))
                continue
            if m > k + 1 + need:  # more than `need` contacts between them in the list
                continue
            if layout is not None:
                outside.update(x for x in (p, q) if x not in placed)
            n_free = sum(1 for x in order[k + 1 : m] if free(x))
            if n_free < need:
                text = (
                    f"{c.id}: {pair} have {n_free} unassigned contact(s) between them, fewer than "
                    f"the {need} required"
                )
                found.append(((k, m), target, text))
    for _key, target, text in sorted(found):
        out.hit(target, text)
    if rings:
        out.skip(
            f"{c.id}: {and_list(rings)} are in different rings of the face; the rows do not say "
            "which contacts of two rings face each other, so these pairs were not checked"
        )
    if outside:
        names = and_list(sorted(outside, key=natural_key))
        out.skip(
            f"{c.id}: pin(s) {names} are in no row of connectors.{c.id}.rows; their neighbours "
            "on the face were not checked, only the order of the pin list"
        )


def _bundle_current(ctx: Ctx, out: Out) -> None:
    """IBW = ISW x K (30-11C 6.32.5.1): the bundle is every wire of the harness (conservative; L of
    Table 6-42 is not applied). Without a temperature factor the rule is not checked."""
    loaded = [(w, i) for w in ctx.conductors() if (i := ctx.wire_current(w)) is not None]
    if not loaded:
        out.skip("No pin at a wire end states a current, so no wire current is known")
        return
    raw = ctx.need(out, "derating", "bundle_factor_by_count")
    if raw is None:
        return
    n = len(ctx.conductors())
    k = bundle_k(raw, n)
    if k is None:
        out.skip(
            f"Bundle current was not checked: config/derating.json bundle_factor_by_count has no "
            f"entry for {n} wires"
        )
        return
    temp = ctx.need(out, "derating", "temperature_derating")
    if temp is None:
        return
    t = float(temp)
    factors = f"K {k:g} for a bundle of {n} wires x temperature factor {t:g}"
    # current-over-wire judges each wire against this same limit (K of the same table and the
    # same temperature factor) and its finding names both requirements: one finding for one
    # overloaded wire (VAL1-14). The wires are judged here all the same, so this rule fails too,
    # and what could not be judged is listed.
    mine = Out(out.rule)
    _judge_wires(ctx, mine, loaded, k * t, factors)
    out.elsewhere += [f.target for f in mine.hits]
    for skipped in mine.skips:
        out.skip(skipped.reason)
    out.note(
        "The extra factor L for partially loaded bundles (Table 6-42) is not applied: the harness "
        "does not say which wires carry current at the same time. The check is the conservative "
        "one (L = 1)"
    )


STANDARD_RULES: tuple[Rule, ...] = (
    Rule("connector-voltage", "error", "Connector working voltage", (Q + "0140051", Q + "0140058"),
         "A connector worked close to its voltage rating can arc or break down.",
         "Use a connector with a higher voltage rating, or lower the working voltage.",
         _connector_voltage),
    Rule("wire-voltage", "error", "Wire working voltage", (Q + "0140213",),
         "A wire worked close to its voltage rating can break down.",
         "Use a wire with a higher voltage rating, or lower the working voltage.", _wire_voltage),
    Rule("temperature-margin", "error", "Temperature margin", (Q + "0140051", Q + "0140213"),
         "A part used close to its maximum temperature ages faster and fails earlier.",
         "Use a part with a higher temperature rating, or lower the ambient temperature.",
         _temperature),
    Rule("mating-cycles", "warning", "Mating cycles", (Q + "0140056", Q + "0140061"),
         "A connector mated more often than it is rated for wears out.",
         "Choose a connector rated for at least the permitted number of mating cycles.",
         _mating_cycles),
    Rule("connector-manufacturer", "warning", "One manufacturer per connector pair",
         (Q + "0140055",),
         "Halves from different manufacturers may not mate within the specified tolerances.",
         "Use mating halves from the same manufacturer.", _manufacturer),
    Rule("wire-specification", "warning", "Wire specification", (ESCC,),
         "An approved wire that cites no specification cannot be traced to a qualification.",
         "Enter in parts.json the detail specification that the wire is bought to.",
         _wire_specification),
    Rule("shield-bonding", "warning", "Shield bonding", (E + "0080041", E + "0080042"),
         "A shield that is not bonded to the housing at both ends through the connector does not "
         "shield reliably.",
         "Terminate the shield with a 360 degree backshell at both ends (backshell_360).",
         _shield_bonding),
    Rule("shield-parts", "warning", "Shield parts", (E + "0080039", E + "0080040"),
         "A connector without a conductive finish cannot bond a shield, and a shield without an "
         "insulating sheath can ground uncontrolled.",
         "Choose a connector with a conductive finish and a wire with an insulated shield.",
         _shield_parts),
    Rule("emc-class-split", "warning", "One bundle per EMC class", (E + "0080035",),
         "Wires of one EMC category spread over several bundles make the segregation of "
         "categories harder to keep.",
         "Carry the wires of one EMC class between two units in one harness.", _emc_class_split),
    Rule("power-return-adjacent", "warning", "Power and return pins", (Q + "0140052",),
         "Power and return on neighbouring contacts raise the risk of a short circuit.",
         "Move one of the two pins, so that the required number of unassigned contacts is "
         "between them.", _adjacent_power_return),
    Rule("bundle-current", "error", "Bundle current", (Q + "0140217", Q + "0140218"),
         "A wire in a large bundle heats more than a single wire and must carry less.",
         "Choose a larger gauge, or split the bundle.", _bundle_current),
)  # fmt: skip
