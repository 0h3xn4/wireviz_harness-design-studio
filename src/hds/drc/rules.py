# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The rules of the archive's `drc/rules.py`: several wires on one pin, mating halves, look-alike
connectors, approved parts, contact and wire current, shield grounding, category and EMC class
separation. Rule IDs are the archive's.

How the archive's data maps onto a WireViz harness:
  device connector / cable connector   a connector of the harness and its sidecar record
  mating halves                        WireViz mates (`-->`, `==>`) and a sidecar `mates_connector`
                                       that names another connector of the same harness
  part, approval, ratings              `config/parts.json` {"parts": {ID: {...}}}
  interface category                   the pin `role` of the sidecar
  pin and wire currents                the pin `current_a` of the sidecar (a wire carries the
                                       largest current stated at its ends)
"""

from __future__ import annotations

from collections import defaultdict
from fnmatch import fnmatchcase
from typing import Any

from hds.adapter import ConnectorView, WireView
from hds.pin_rows import natural_key

from .context import (
    ESCC,
    Ctx,
    E,
    Net,
    Out,
    Part,
    Q,
    Rule,
    and_list,
    exceeds,
    gauge_table,
    number,
    pin_ref,
)
from .electrical import skip_open_nets
from .numbers import exact, text, to_metres

# ---- connectors ---------------------------------------------------------------------------------


def _wire_ends_on_pins(ctx: Ctx, splices: bool = False) -> dict[tuple[str, str], list[str]]:
    """(connector, pin) -> the wire ends on it (a wire with both ends on the pin twice), in the
    order of the wires; the pins of splices only with `splices`. Not sorted: a harness of 20,000
    wires has 40,000 pins, and the rules sort only the pins they name (R119)."""
    on: dict[tuple[str, str], list[str]] = defaultdict(list)
    for w in ctx.wires:
        for cid, pid in ((w.from_connector, w.from_pin), (w.to_connector, w.to_pin)):
            c = ctx.connectors.get(cid or "")
            if c is not None and pid is not None and (splices or not c.is_splice):
                on[(c.id, pid)].append(w.id)
    return on


def _pin_shared(ctx: Ctx, out: Out) -> None:
    """Pins on which more than one wire end lands (the shield too). A splice joins wires by design
    and is left out; so is a pin that the sidecar marks as shared by design (`shared: true`)."""
    shared = [(pin, ids) for pin, ids in _wire_ends_on_pins(ctx).items() if len(ids) > 1]
    shared.sort(key=lambda kv: (natural_key(kv[0][0]), natural_key(kv[0][1])))
    for (cid, pid), ids in shared:
        if ctx.connectors[cid].pin(pid).shared:
            continue
        names = [f"{i} (both ends)" if ids.count(i) > 1 else i for i in dict.fromkeys(ids)]
        out.hit(
            pin_ref(cid, pid),
            f"{len(ids)} wire ends land on pin {pid} of {cid}: {and_list(names)}",
        )


def _pin_shared_mark(ctx: Ctx, out: Out) -> None:
    """Pins that the sidecar marks as shared by design (`shared: true`) but that have fewer than
    two wire ends: the mark is stale."""
    on = _wire_ends_on_pins(ctx, splices=True)
    # from the sidecar: a connector with no wire is not in the WireViz harness
    pins = ctx.view.meta.pins
    marked = [(cid, pid) for cid, ps in pins.items() for pid, m in ps.items() if m.shared]
    for cid, pid in sorted(marked, key=lambda k: (natural_key(k[0]), natural_key(k[1]))):
        n = len(on.get((cid, pid), []))
        if n < 2:
            ends = "no wire end lands" if n == 0 else "only 1 wire end lands"
            out.hit(pin_ref(cid, pid), f"Pin {pid} of {cid} is marked shared, but {ends} on it")


def _mate_mismatch(ctx: Ctx, out: Out) -> None:
    pairs = ctx.mated_connectors()
    for cid in ctx.external_mates():
        c = ctx.connectors[cid]
        out.skip(
            f"{cid} plugs into {c.meta.mates_connector}"
            + (f" of {c.meta.mates_device}" if c.meta.mates_device else "")
            + (f" of {c.meta.mates_harness}.yml" if c.meta.mates_harness else "")
            + ", which is outside this harness: gender, pin count and mating part were not compared"
        )
    if not pairs:
        return
    parts = None
    if any(ctx.connector_part(a) and ctx.connector_part(b) for a, b in pairs):
        parts = ctx.parts(out)
    for a, b in pairs:
        ca, cb = ctx.connectors.get(a), ctx.connectors.get(b)
        if ca is None or cb is None:
            continue
        problems = []
        ga, gb = ctx.gender(a), ctx.gender(b)
        if ga is not None and ga == gb:
            problems.append(f"both are {ga}")
        if len(ca.pins) != len(cb.pins):
            problems.append(f"{len(ca.pins)} pins against {len(cb.pins)}")
        if parts is not None:
            for x, y in ((ca, cb), (cb, ca)):
                part = parts.get(x.meta.part_id or "")
                want = part.get("mates_with") if part else None
                if want and y.meta.part_id and want != y.meta.part_id:
                    problems.append(
                        f"{y.meta.part_id} is not the mating part ({want}) of {x.meta.part_id}"
                    )
                    break
        if ga is None or gb is None:
            out.skip(f"The gender of {a} or {b} is not known (WireViz subtype male or female)")
        if problems:
            out.hit(a, f"{a} does not fit {b}: {'; '.join(problems)}")


def _lookalike(ctx: Ctx, out: Out) -> None:
    if not any(c.meta.mates_device for c in ctx.connectors.values()):
        out.skip(
            "No connector names the device it plugs into (sidecar connectors.<ID>.mates_device), "
            "so connectors that could be swapped at one device were not looked for"
        )
        return
    groups: dict[tuple[str, ...], list[str]] = defaultdict(list)
    for c in ctx.connectors.values():
        if c.is_splice or not c.meta.mates_device:
            continue
        key = (
            c.meta.mates_device.strip().casefold(),
            c.meta.part_id or "",
            (c.type or "").casefold(),
            (c.subtype or "").casefold(),
            str(len(c.pins)),
        )
        groups[key].append(c.id)
    for _key, ids in sorted(groups.items()):
        if len(ids) > 1:
            ids = sorted(ids, key=natural_key)
            device = ctx.connectors[ids[0]].meta.mates_device
            out.hit(
                ids[0],
                f"{and_list(ids)} plug into {device} and are identical (same part, type, gender "
                "and pin count): they could be plugged in the wrong place",
            )


def _part_uses(ctx: Ctx) -> dict[str, list[str]]:
    used: dict[str, list[str]] = defaultdict(list)
    for c in ctx.connectors.values():
        if c.meta.part_id:
            used[c.meta.part_id].append(c.id)
        for p in c.pins:
            contact = c.pin(p).contact_part
            if contact:
                used[contact].append(pin_ref(c.id, p))
    for w in ctx.wires:
        if w.meta.part_id:
            used[w.meta.part_id].append(w.id)
    return used


def _mpn_uses(ctx: Ctx) -> dict[str, list[str]]:
    """The items that name their part only by a manufacturer part number (WireViz `mpn`) and
    have no sidecar `part_id` (HF9-04: a number typed in Replace…): a connector by its `mpn`, a
    wire by the `mpn` of its one-wire cable or its element of a bundle's list (`_wire_mpn`). A
    cable with several wires and one `mpn` is left out: that `mpn` names the cable, and its
    wires name their own parts."""
    harness = ctx.view.harness
    used: dict[str, list[str]] = defaultdict(list)
    for c in ctx.connectors.values():
        mpn = getattr(harness.connectors.get(c.id), "mpn", None)
        if not c.meta.part_id and isinstance(mpn, str) and mpn.strip():
            used[mpn.strip()].append(c.id)
    for w in ctx.conductors():
        cable = harness.cables.get(w.cable)
        mpn = _wire_mpn(cable, w.wire) if cable is not None and not w.meta.part_id else ""
        if mpn and w.id not in used[mpn]:
            used[mpn].append(w.id)
    return {k: v for k, v in used.items() if v}


def _where(places: list[str]) -> str:
    return f"{len(places)} place(s): {and_list(sorted(places, key=natural_key)[:3])}"


def _approval_problem(label: str, part: Part, where: str) -> str | None:
    """The finding text when the record `part` of parts.json is not an approved part (`label`
    names it: `Part FS-DS09-F`), None when it is."""
    status = part.get("approval")
    if status is None or not str(status).strip():
        return f"{label} is used ({where}) but has no approval status recorded"
    if str(status).strip().casefold() != "approved":
        return f"{label} is '{status}', not approved, but is used ({where})"
    if part.get("unverified") is True:
        return f"{label} is marked as unverified example data but is used ({where})"
    return None


def _records_of(parts: dict[str, Part], mpn: str) -> list[str]:
    """The part IDs of parts.json whose record has the part number (or the part ID) `mpn`."""
    return [p for p, rec in parts.items() if p == mpn or _number_of(rec) == mpn]


def _unapproved_numbers(
    out: Out, parts: dict[str, Part], used: dict[str, list[str]], bom: bool = False
) -> None:
    """HF9-04 (D2): an item named only by its `mpn` (`_mpn_uses`) is judged by the records of
    parts.json with that part number (or that part ID): a finding when none of them is an
    approved part, or when there is no such record. With `bom`, the items have a part ID whose
    record names another part number (`_bom_numbers`, CHK-A02): the BOM number is judged by
    itself, so that a waiver of the "two different parts" finding does not waive it."""
    for mpn in sorted(used, key=natural_key):
        where = _where(used[mpn])
        records = _records_of(parts, mpn)
        label = f"Part number {mpn} in the BOM" if bom else f"Part number {mpn}"
        problems = [_approval_problem(f"{label} (part {p})", parts[p], where) for p in records]
        if not records:
            if bom:
                text = (
                    f"Part number {mpn} is in the BOM ({where}) but in no record of "
                    "config/parts.json: the cable maker gets a part that nobody approved; "
                    "correct the part number in the BOM, or add the part to parts.json with "
                    "its approval"
                )
            else:
                text = (
                    f"Part number {mpn} is used ({where}) with no part ID and is in no record "
                    "of config/parts.json: add the part there with its approval, then pick it "
                    "by its part ID (Design > Parts of the project…)"
                )
            out.hit(mpn, text)
        elif all(problems):
            out.hit(mpn, str(problems[0]))


def _bom_number_words(parts: dict[str, Part], mpn: str) -> str:
    """What the BOM number `mpn` of a two-part item is in parts.json (CHK-A02), to add to the
    finding: `the approved part FS-X`, `the part FS-RIB28, which is 'lab use only', not
    approved`, or `in no record of config/parts.json`."""
    records = _records_of(parts, mpn)
    if not records:
        return "in no record of config/parts.json"
    for p in records:
        if _approval_problem("", parts[p], "") is None:
            return f"the approved part {p}"
    p = records[0]
    status = parts[p].get("approval")
    if status is None or not str(status).strip():
        return f"the part {p}, which has no approval status recorded"
    if str(status).strip().casefold() != "approved":
        return f"the part {p}, which is '{status}', not approved"
    return f"the part {p}, which is marked as unverified example data"


def _bom_numbers(ctx: Ctx, parts: dict[str, Part]) -> dict[str, list[str]]:
    """The BOM numbers (WireViz `mpn`) of the items whose sidecar part ID has a record with
    another part number (the two-part items of `_part_number_differs`), with their items."""
    harness = ctx.view.harness
    used: dict[str, list[str]] = defaultdict(list)
    for c in ctx.connectors.values():
        pid = c.meta.part_id
        number = _number_of(parts.get(pid)) if pid else ""
        mpn = getattr(harness.connectors.get(c.id), "mpn", None)
        mpn = mpn.strip() if isinstance(mpn, str) else ""
        if number and mpn and mpn != number:
            used[mpn].append(c.id)
    for w in ctx.conductors():
        pid = w.meta.part_id
        cable = harness.cables.get(w.cable)
        number = _number_of(parts.get(pid)) if pid else ""
        mpn = _wire_mpn(cable, w.wire) if cable is not None and number else ""
        if mpn and mpn != number and w.id not in used[mpn]:
            used[mpn].append(w.id)
    return {k: v for k, v in used.items() if v}


def _unapproved_parts(ctx: Ctx, out: Out) -> None:
    used = _part_uses(ctx)
    if not used:
        out.skip("No connector, contact or wire names a part (sidecar part_id, contact_part)")
        return
    parts = ctx.parts(out)
    if parts is None:
        return
    for pid in sorted(used, key=natural_key):
        where = _where(used[pid])
        part = parts.get(pid)
        if part is None:
            out.hit(pid, f"Part {pid} is used ({where}) but is not in config/parts.json")
            continue
        problem = _approval_problem(f"Part {pid}", part, where)
        if problem is not None:
            out.hit(pid, problem)
    _part_number_differs(ctx, out, parts)


def _unapproved_typed_numbers(ctx: Ctx, out: Out) -> None:
    """`part-number-unapproved` (review list entry 3 of 6.38.0): the typed part numbers (WireViz
    `mpn`) that no approved record of parts.json holds: of an item with no part ID (HF9-04),
    and the BOM number of an item whose part ID names another number (CHK-A02). A warning
    that blocks no release, unless the team lists the rule in `plan.json` `release_blockers`;
    `part-unapproved` judges the parts named by their part ID and blocks, as in 6.37.0.
    Without parts.json, or with no typed number to judge, the rule says nothing."""
    numbers = _mpn_uses(ctx)
    if not numbers and not _typed_beside_id(ctx):
        return
    parts = ctx.parts(out)
    if parts is None:
        return
    _unapproved_numbers(out, parts, numbers)
    _unapproved_numbers(out, parts, _bom_numbers(ctx, parts), bom=True)


def _typed_beside_id(ctx: Ctx) -> bool:
    """True when a connector or wire has a sidecar part ID and a WireViz `mpn` too: its BOM
    number may name another part (`_bom_numbers`)."""
    harness = ctx.view.harness
    for c in ctx.connectors.values():
        mpn = getattr(harness.connectors.get(c.id), "mpn", None)
        if c.meta.part_id and isinstance(mpn, str) and mpn.strip():
            return True
    for w in ctx.conductors():
        cable = harness.cables.get(w.cable)
        if w.meta.part_id and cable is not None and _wire_mpn(cable, w.wire):
            return True
    return False


def _number_of(rec: object) -> str:
    """The part number of a `parts.json` record ("": none)."""
    value = rec.get("part_number") if isinstance(rec, dict) else None
    return value.strip() if isinstance(value, str) else ""


def _wire_mpn(cable: Any, wire: str) -> str:
    """The WireViz `mpn` that names the part of one wire: its element of a bundle's list (or
    the one `mpn` of a bundle), or the `mpn` of a one-wire cable without a shield; "" when the
    cable gives none, or holds one `mpn` for several wires or for a wire and its shield (a
    coax): then it names the cable, not the wire."""
    mpn = getattr(cable, "mpn", None)
    if isinstance(mpn, list):
        n = int(wire) - 1
        value = mpn[n] if 0 <= n < len(mpn) else None
    elif cable.category == "bundle" or (cable.wirecount == 1 and not cable.shield):
        value = mpn
    else:
        value = None
    return str(value).strip() if value not in (None, "") else ""


def _part_number_differs(ctx: Ctx, out: Out, parts: dict[str, Any]) -> None:
    """HF7-03: an item whose sidecar part ID has a record in parts.json with another part number
    than the item's WireViz `mpn` is two parts: the BOM names the `mpn`, the Production sheet
    and this rule the part ID. One finding per connector, and per cable for its wires."""
    harness = ctx.view.harness
    for c in sorted(ctx.connectors.values(), key=lambda x: natural_key(x.id)):
        pid = c.meta.part_id
        number = _number_of(parts.get(pid)) if pid else ""
        wv = harness.connectors.get(c.id)
        mpn = getattr(wv, "mpn", None)
        mpn = mpn.strip() if isinstance(mpn, str) else ""
        if number and mpn and mpn != number:
            out.hit(
                c.id,
                f"{c.id} names the part {pid} (part number {number} in parts.json), but its "
                f"part number in the BOM is {mpn} ({_bom_number_words(parts, mpn)}): the BOM "
                "and the Production sheet name two different parts",
                group=str(pid),
            )
    found: dict[tuple[str, str, str, str], list[str]] = defaultdict(list)
    seen: set[str] = set()
    for w in ctx.conductors():
        pid = w.meta.part_id
        cable = harness.cables.get(w.cable)
        if not pid or cable is None or w.id in seen:
            continue
        seen.add(w.id)
        number = _number_of(parts.get(pid))
        mpn = _wire_mpn(cable, w.wire)
        if number and mpn and mpn != number:
            found[(w.cable, pid, number, mpn)].append(w.id)
    for (cid, pid, number, mpn), ids in sorted(found.items(), key=lambda kv: natural_key(kv[0][0])):
        names = and_list(sorted(ids, key=natural_key))
        which = f"The wire {names} names" if len(ids) == 1 else f"The wires {names} name"
        out.hit(
            cid,
            f"{which} the part {pid} (part number {number} in parts.json), but the part number "
            f"in the BOM is {mpn} ({_bom_number_words(parts, mpn)}): the BOM and the Production "
            "sheet name two different parts",
            group=pid,
        )


# ---- currents ------------------------------------------------------------------------------------


def _contact_names(ctx: Ctx, c: ConnectorView, pin: str) -> list[str]:
    """The names that a family of `parts.json` can match for a pin, in order: the pin's sidecar
    `contact_part`, the connector's WireViz `mpn`, its WireViz `type` and its sidecar `part_id`."""
    wv = ctx.view.harness.connectors.get(c.id)
    names = [c.pin(pin).contact_part, getattr(wv, "mpn", None), c.type, c.meta.part_id]
    return [str(n).strip() for n in names if isinstance(n, str) and n.strip()]


def contact_family(
    families: dict[str, Any], names: list[str], key: str
) -> tuple[str, float, list[str]] | None:
    """The first family (in the order of `parts.json`) that has the rating `key` and a pattern
    (`fnmatch`, case left out) that matches one of `names`: (family, rating, the names of the
    other families that match too). None when no family matches."""
    found: list[tuple[str, float]] = []
    folded = [n.casefold() for n in names]
    for name, rec in families.items():
        rating = number(rec["ratings"].get(key))
        patterns = [str(p).casefold() for p in rec["match"]]
        if rating is not None and any(fnmatchcase(n, p) for n in folded for p in patterns):
            found.append((str(name), rating))
    if not found:
        return None
    return found[0][0], found[0][1], [f for f, _r in found[1:]]


def _current_over_contact(ctx: Ctx, out: Out) -> None:
    """Two levels: above the rating of the contact is an error; above the derated limit (the
    rating x `contact_current_factor`) but not above the rating is a warning. The rating is the
    one of the contact part (sidecar `contact_part`, else the connector `part_id`) in
    `parts.json`, else that of the first family of `parts.json` that matches the pin
    (`contact_family`). Without a usable factor, the rating alone is checked and the report says
    that the derating was not."""
    loaded = [
        (c, p) for c in ctx.connectors.values() for p in c.pins if c.pin(p).current_a is not None
    ]
    if not loaded:
        out.skip("No pin states a current (sidecar pins.<connector>.<pin>.current_a)")
        return
    factor_value = ctx.value("derating", "contact_current_factor")
    factor = float(factor_value.value) if factor_value.ok else None
    if factor is None:
        out.skip(
            f"The derated contact current was not checked ({factor_value.reason}): set "
            "contact_current_factor in config/derating.json; without it only the rating of a "
            "contact is checked"
        )
    parts = ctx.parts(out, families=True)
    if parts is None:
        return
    families = ctx.view.config.file("parts").values().get("families") or {}
    key_value = ctx.value("derating", "contact_rating_key")
    key = str(key_value.value) if key_value.ok else "contact_current_a"
    unrated: list[str] = []
    for c, p in loaded:
        meta = c.pin(p)
        part = meta.contact_part or c.meta.part_id
        rating = ctx.rating(parts, part, key)
        origin = f"part {part}"
        if rating is None:
            family = contact_family(families, _contact_names(ctx, c, p), key)
            if family is None:
                unrated.append(pin_ref(c.id, p))
                continue
            name, rating, others = family
            origin = f"family {name}"
            if others:
                origin += f", the first of the matching families {and_list([name, *others])}"
        current = abs(float(meta.current_a or 0))
        where = f"Pin {p} of {c.id} carries {current:g} A"
        if exceeds(current, rating):
            derated = "" if factor is None else f"; derated limit {rating * factor:g} A"
            out.hit(
                pin_ref(c.id, p),
                f"{where}, more than the rating of its contact: {rating:g} A ({key} of "
                f"{origin}){derated}",
                "error",
            )
        elif factor is not None and exceeds(current, rating * factor):
            out.hit(
                pin_ref(c.id, p),
                f"{where}, more than the derated limit of its contact: {rating * factor:g} A = "
                f"{rating:g} A x {factor:g} ({key} of {origin}); the rating itself is not "
                "exceeded",
                "warning",
            )
    if unrated:
        out.skip(
            f"Contact current was not checked for {and_list(unrated)}: no contact or connector "
            f"part with the rating {key} in config/parts.json, and no family of parts.json "
            "(families) matches its contact part, WireViz mpn, WireViz type or part ID"
        )


def _current_unbalanced(ctx: Ctx, out: Out) -> None:
    """The currents at the ends of a net (pins, splices left out) add up when the largest is the
    sum of the others, exactly (`numbers.exact`). A net in which an end states no current is not
    worked out; a current is never guessed."""
    if not any(c.pin(p).current_a is not None for c in ctx.connectors.values() for p in c.pins):
        out.skip("No pin states a current (sidecar pins.<connector>.<pin>.current_a)")
        return
    unknown: list[str] = []
    skipped: list[Net] = []
    for net in ctx.nets():
        if net.loose or len(net.ends) < 2:
            skipped.append(net)
            continue
        found = [ctx.pin(e).current_a for e in net.ends]
        if any(i is None for i in found):
            unknown.append(net.wires[0])
            continue
        amps = [abs(exact(i)) for i in found if i is not None]
        top = max(amps)
        if top == sum(amps) - top:
            continue
        ends = and_list([f"{pin_ref(*e)} {text(a)} A" for e, a in zip(net.ends, amps, strict=True)])
        out.hit(
            net.wires[0],
            f"The currents at the ends of {_net_text(net.wires)} do not add up ({ends}): one end "
            "must carry the sum of the others",
        )
    if unknown:
        out.skip(
            f"The current balance was not worked out for {len(unknown)} net(s) (first: wire "
            f"{unknown[0]}): a pin at an end states no current"
        )
    skip_open_nets(out, skipped, "The current balance was")


def _net_text(wires: tuple[str, ...]) -> str:
    ids = sorted(wires, key=natural_key)
    return f"wire {ids[0]}" if len(ids) == 1 else f"the net of the wires {and_list(ids)}"


RESISTANCE_KEY = "resistance_ohm_per_km"


def _voltage_drop(ctx: Ctx, out: Out) -> None:
    """The drop over each wire: its current (the largest at its ends) x the resistance of its
    wire part (parts.json `resistance_ohm_per_km`) x its length (WireViz), worked out exactly and
    judged against `derating.json` `max_voltage_drop_v`. A missing value is never replaced."""
    loaded = [(w, i) for w in ctx.conductors() if (i := ctx.wire_current(w)) is not None]
    if not loaded:
        out.skip("No pin at a wire end states a current, so no wire current is known")
        return
    limit = ctx.need(out, "derating", "max_voltage_drop_v")
    parts = ctx.parts(out)
    if limit is None or parts is None:
        return
    most = exact(limit)
    no_part: list[str] = []
    no_length: list[str] = []
    for w, current in loaded:
        ohm = Ctx.rating(parts, w.meta.part_id, RESISTANCE_KEY)
        metres = to_metres(w.length, w.length_unit) if w.length > 0 else None
        if ohm is None or ohm <= 0:
            no_part.append(w.id)
            continue
        if metres is None:
            no_length.append(w.id)
            continue
        drop = exact(current) * exact(ohm) * metres / 1000
        if drop > most:
            out.hit(
                w.id,
                f"Wire {w.id} drops {text(drop)} V ({text(exact(current))} A x "
                f"{text(exact(ohm))} ohm/km of {w.meta.part_id} x {text(metres)} m), more than "
                f"the {text(most)} V limit",
            )
    if no_part:
        out.skip(
            f"Voltage drop was not checked for {and_list(no_part)}: no wire part with a "
            f"resistance above 0 (sidecar part_id, parts.json rating {RESISTANCE_KEY})"
        )
    if no_length:
        out.skip(
            f"Voltage drop was not checked for {and_list(no_length)}: the cable gives no length "
            "in m, cm, mm, km, in or ft"
        )
    out.note(
        "Each wire is judged alone: the drop over the wire that carries the current back is not "
        "added, because the harness does not say which wires make one circuit"
    )


def gauge_limit_table(ctx: Ctx, unit: str | None) -> tuple[str, dict[float, float] | None]:
    """The ampacity table for a gauge unit (`AWG` or `mm²`): its key and the table (None when not
    usable)."""
    key = "ampacity_a_by_awg" if (unit or "").upper() == "AWG" else "ampacity_a_by_mm2"
    v = ctx.value("derating", key)
    return key, (gauge_table(v.value, "awg" if key.endswith("awg") else "mm2") if v.ok else None)


def bundle_k(raw: object, count: int) -> float | None:
    """K of Table 6-41 for `count` wires: the next listed count, never a better factor than the
    table gives; None when the bundle is larger than the table lists."""
    if not isinstance(raw, dict):
        return None
    points = sorted((int(k), float(v)) for k, v in raw.items())
    return next((k for n, k in points if count <= n), None)


def _current_over_wire(ctx: Ctx, out: Out) -> None:
    loaded = [(w, i) for w in ctx.conductors() if (i := ctx.wire_current(w)) is not None]
    if not loaded:
        out.skip("No pin at a wire end states a current, so no wire current is known")
        return
    temp = ctx.need(out, "derating", "temperature_derating")
    by_count = ctx.value("derating", "bundle_factor_by_count")
    n = len(ctx.conductors())
    table = False  # K comes from Table 6-41 (bundle_factor_by_count): bundle-current's limit too
    if by_count.ok:
        bundle = bundle_k(by_count.value, n)
        table = bundle is not None
        if bundle is None:
            out.skip(
                f"The table of bundle factors (config/derating.json: bundle_factor_by_count) has "
                f"no entry for {n} wires"
            )
    else:
        if " must be " in by_count.reason:  # a table that is set but refused is named
            out.skip(by_count.reason)
        bundle = ctx.need(out, "derating", "bundle_derating")
    if temp is None or bundle is None:
        return
    if table:
        # the same limit as bundle-current: one finding with both requirements (VAL1-14)
        factors = (
            f"K {float(bundle):g} for a bundle of {n} wires, Table 6-41 x temperature factor "
            f"{float(temp):g}; also the limit of bundle-current"
        )
        _judge_wires(ctx, out, loaded, float(bundle) * float(temp), factors, BOTH_WIRE_IDS)
        return
    _judge_wires(ctx, out, loaded, float(bundle) * float(temp), f"K {float(bundle):g} x "
                 f"temperature factor {float(temp):g}")  # fmt: skip


# the requirements of one finding on a wire that current-over-wire and bundle-current judge
# against the same limit (K of Table 6-41): the IDs of both rules (VAL1-14)
BOTH_WIRE_IDS = f"{Q}0140217, {Q}0140218"


def _judge_wires(
    ctx: Ctx,
    out: Out,
    loaded: list[tuple[WireView, float]],
    factor: float,
    factors: str,
    requirement: str | None = None,
) -> None:
    no_gauge: list[str] = []
    no_entry: dict[str, list[str]] = defaultdict(list)
    for w, current in loaded:
        g = number(_gauge_value(w.gauge))
        if g is None:
            no_gauge.append(w.id)
            continue
        key, table = gauge_limit_table(ctx, w.gauge_unit)
        if table is None:
            reason = ctx.value("derating", key).reason or f"config/derating.json: {key} unusable"
            out.skip(f"{reason} (needed for wire {w.id}, {w.gauge} {w.gauge_unit or ''})".strip())
            continue
        base = table.get(g)
        if base is None:
            no_entry[key].append(f"{w.id} ({w.gauge} {w.gauge_unit or ''})".replace(" )", ")"))
            continue
        limit = base * factor
        if exceeds(current, limit):
            out.hit(
                w.id,
                f"Wire {w.id} ({w.gauge} {w.gauge_unit or ''}) carries {current:g} A but allows "
                f"{limit:g} A (single wire {base:g} A x {factors})".replace(" )", ")"),
                requirement=requirement,
            )
    if no_gauge:
        out.skip(f"Wire current was not checked for {and_list(no_gauge)}: the wire has no gauge")
    for key, ids in no_entry.items():
        out.skip(
            f"Wire current was not checked for {and_list(ids)}: config/derating.json {key} has "
            "no value for that gauge"
        )


def _gauge_value(gauge: str | None) -> float | None:
    try:
        return float(gauge) if gauge is not None else None
    except ValueError:
        return None


# ---- shields -------------------------------------------------------------------------------------


def shield_ends(ctx: Ctx, cable: str) -> tuple[str | None, str | None, str]:
    """The ends of a cable's shield as the sidecar states them (`shield_end_a`, `shield_end_b` of
    its wires, the shield `s` included): (end a, end b, problem). The wires must agree."""
    metas = list(ctx.view.meta.wires.get(cable, {}).values())
    a = {m.shield_end_a for m in metas if m.shield_end_a}
    b = {m.shield_end_b for m in metas if m.shield_end_b}
    if len(a) > 1 or len(b) > 1:
        return None, None, f"the wires of {cable} state different shield ends"
    return (next(iter(a), None), next(iter(b), None), "")


def _shield_wrong_end(ctx: Ctx, out: Out) -> None:
    cables = ctx.shielded_cables()
    if not cables:
        return
    want_a = ctx.need(out, "emc", "shield_end_a")
    want_b = ctx.need(out, "emc", "shield_end_b")
    if want_a is None or want_b is None:
        return
    unknown = []
    for cid in cables:
        a, b, problem = shield_ends(ctx, cid)
        if problem:
            out.skip(f"Shield of {cid} not checked: {problem}")
        elif a is None or b is None:
            unknown.append(cid)
        elif (a, b) != (want_a, want_b):
            out.hit(
                cid,
                f"The shield of {cid} is {a}/{b} but the grounding concept says {want_a}/{want_b}",
            )
    if unknown:
        out.skip(
            f"Shield ends were not checked for {and_list(unknown)}: the sidecar gives no "
            "shield_end_a and shield_end_b"
        )


# ---- segregation ---------------------------------------------------------------------------------


def _category_mixed(ctx: Ctx, out: Out) -> None:
    pairs = ctx.need(out, "segregation", "category_pairs_to_separate")
    if pairs is None:
        return
    found: dict[str, list[str]] = defaultdict(list)
    for node, role in ctx.roles():
        found[role].append(pin_ref(*node))
    if not found:
        out.skip("No pin with a wire has a role (sidecar pins.<connector>.<pin>.role)")
        return
    for a, b in pairs:
        x, y = a.strip().casefold(), b.strip().casefold()
        if x in found and y in found:
            out.hit(
                f"{a}+{b}",
                f"{ctx.view.name} mixes {a} ({and_list(found[x][:3])}) and {b} "
                f"({and_list(found[y][:3])}), which the project keeps apart",
            )


def _emc_mixed(ctx: Ctx, out: Out) -> None:
    """The EMC classes of the wires (sidecar `emc_class`) against the pairs that the project
    keeps apart (`config/emc.json` `conflicting_class_pairs`). Opt-in: without classes the rule
    is not checked."""
    found: dict[str, list[str]] = defaultdict(list)
    names: dict[str, str] = {}
    without: list[str] = []
    for w in ctx.conductors():
        cls = w.meta.emc_class
        if cls:
            key = cls.strip().casefold()
            found[key].append(w.id)
            names.setdefault(key, cls)
        else:
            without.append(w.id)
    if not found:
        out.skip("No wire has an EMC class (sidecar wires.<cable>.<wire>.emc_class)")
        return
    pairs = ctx.need(out, "emc", "conflicting_class_pairs")
    if pairs is None:
        return
    for a, b in pairs:
        x, y = a.strip().casefold(), b.strip().casefold()
        if x in found and y in found:
            out.hit(
                f"{a}+{b}",
                f"The harness mixes the EMC classes {names[x]} ({and_list(found[x][:3])}) and "
                f"{names[y]} ({and_list(found[y][:3])}), which the project keeps apart",
            )
    if without:
        out.skip(
            f"{len(without)} wire(s) have no EMC class (first: {without[0]}); only the wires with "
            "a class were compared"
        )


RULES: tuple[Rule, ...] = (
    Rule("pin-shared", "warning", "Several wires on one pin", (),
         "Two wires in one contact need a contact that holds both, and a fault on that pin is "
         "harder to find.",
         "Move one wire to a spare pin, or join the wires in a splice; waive the warning with a "
         "reason if the design needs it.", _pin_shared,
         basis="One wire in each contact is good practice for crimp and solder contacts; the "
         "design assessment has no requirement for it."),
    Rule("pin-shared-mark", "warning", "Stale shared mark", (),
         "A pin marked shared by design with fewer than two wires hides a later second wire from "
         "pin-shared, or the design changed and the mark was not removed.",
         "Remove shared from the pin in the sidecar, or add the wires that the design shares on "
         "the pin.", _pin_shared_mark,
         basis="It keeps the mark that turns pin-shared off for a pin true; the design "
         "assessment has no requirement for it."),
    Rule("mate-mismatch", "error", "Mating halves", (Q + "0140054",),
         "Connectors that do not fit, or fit only by force, damage hardware.",
         "Choose the mating part: the opposite gender (WireViz subtype), the same pin count and "
         "the part that parts.json gives as mates_with.", _mate_mismatch),
    Rule("current-over-contact", "error", "Contact current", (Q + "0140050",),
         "An overloaded contact overheats.",
         "Use a contact with a higher current rating, or split the load over more pins. When "
         "the rating is surprising, check where it comes from (the part or the family named in "
         "the finding) in `parts.json`. A warning (above the derated limit, not above the "
         "rating) can be waived with a reason.", _current_over_contact),
    Rule("current-over-wire", "error", "Wire current", (Q + "0140217",),
         "An overloaded wire overheats.", "Choose a larger gauge, or lower the current.",
         _current_over_wire),
    Rule("voltage-drop", "error", "Voltage drop", (),
         "Too much drop over a wire leaves the load with too low a voltage.",
         "Choose a larger gauge or a wire part with a lower resistance, or make the wire shorter.",
         _voltage_drop,
         basis="The project sets the limit (derating.json max_voltage_drop_v); the design "
         "assessment has no requirement for it."),
    Rule("current-unbalanced", "warning", "Net current balance", (),
         "Pin currents that do not add up in a net mean that a current in the data is wrong, and "
         "the wire currents taken from it are wrong too.",
         "Correct current_a of the pins of the net in the sidecar, so that one end carries the "
         "sum of the others.", _current_unbalanced,
         basis="It checks that the pin currents that the current rules read are consistent; the "
         "design assessment has no requirement for it."),
    Rule("shield-wrong-end", "warning", "Shield grounding", (E + "0080041", E + "0080042"),
         "The grounding concept decides which end of a shield is grounded.",
         "Terminate the shield as the grounding concept (emc.json) says, and set shield_end_a "
         "and shield_end_b of the cable in the sidecar to match.", _shield_wrong_end),
    Rule("category-mixed", "warning", "Category separation", (E + "0080034",),
         "Noisy and sensitive interfaces in one bundle couple into each other.",
         "Put the pins of the two roles into separate harnesses.", _category_mixed),
    Rule("emc-mixed", "warning", "EMC classes", (E + "0080034",),
         "EMC classes that must stay apart couple when bundled.",
         "Put the wires of the two EMC classes into separate harnesses.", _emc_mixed),
    Rule("connector-lookalike", "warning", "Look-alike connectors", (Q + "0140054",),
         "Identical connectors on one unit can be swapped by mistake.",
         "Use a different keying, insert or part on one of the connectors.", _lookalike),
    Rule("part-unapproved", "warning", "Approved parts", (ESCC,),
         "Only approved parts may be built into flight hardware.",
         "Approve the part in parts.json, or choose an approved part. When the part ID and the "
         "part number name two parts, replace the part again (Design > Parts of the project…) "
         "or correct the part ID.", _unapproved_parts),
    Rule("part-number-unapproved", "warning", "Approved part numbers", (ESCC,),
         "A part number typed without a part ID names a part that nobody may have approved.",
         "Add the part to parts.json with its approval and pick it by its part ID (Design > "
         "Parts of the project…), or correct the part number. The rule blocks a release only "
         "when plan.json lists it in release_blockers.", _unapproved_typed_numbers),
)  # fmt: skip
