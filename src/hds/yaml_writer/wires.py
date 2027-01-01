# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The edits of the wires and cables of a harness document: add, change, move and remove a
wire, the cable values, shields, and the grouping of wires into one cable or bundle (a layer of
`hds.yaml_writer.HarnessDoc`)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace
from decimal import Decimal
from typing import Any

from hds.meta import WireMeta
from hds.yaml_writer.document import DocBase, grouped_part_data, ungrouped_part_data
from hds.yaml_writer.values import (
    CABLE_SHAPE_KEYS,
    GAUGE_KEYS,
    LENGTH_KEYS,
    LENGTH_UNITS,
    SHIELD_FIELDS,
    SHIELD_PART,
    WIRE_META_FIELDS,
    DocError,
    Wire,
    cable_length,
    check_colour,
    check_gauge,
    check_new_name,
    copy_data,
    parse_length,
    yaml_pin,
)


def _metres(value: Mapping[str, Any]) -> Decimal | None:
    """The length of the WireViz `length` and `length_unit` of `value` in metres, or None when
    it has none or its unit is not mm, cm or m (ft, in: compared as written)."""
    if "length" not in value:
        return None
    try:
        number, unit = parse_length(value["length"])
    except DocError:
        return None
    unit = unit or str(value.get("length_unit") or "m")
    return number * LENGTH_UNITS[unit] if unit in LENGTH_UNITS else None


class WireEdits(DocBase):
    def set_cable(self, cable: str, **fields: Any) -> None:
        """Set WireViz part fields of a cable (`type`, `pn`, `mpn`, `manufacturer`, ...); None
        or an empty text removes one. A bundle may give a list with one value for each wire
        (WireViz reads a list of a bundle per wire); another list length is refused. The
        wires, colours, gauge, length and shield have their own edits."""
        c = self.cables.get(cable)
        if c is None:
            raise DocError(f"There is no cable {cable}.")
        for k, v in fields.items():
            if k in CABLE_SHAPE_KEYS:
                raise DocError(f"Change {k} with the wire edits.")
            if isinstance(v, list | tuple):
                count = int(c.get("wirecount") or len(c.get("colors") or ()))
                if c.get("category") != "bundle" or len(v) != count:
                    raise DocError(
                        f"{cable}: a list of {k} needs a bundle with one value for each wire "
                        f"({count}); give one value for the whole cable."
                    )
                v = [str(x) for x in v]
            if v in (None, "", []):
                c.pop(k, None)
            else:
                c[k] = v

    def add_wire(
        self,
        a: tuple[str, str] | None,
        b: tuple[str, str] | None,
        *,
        cable: str | None = None,
        **fields: Any,
    ) -> tuple[str, int]:
        """A wire from pin `a` to pin `b` (a pin may have many wires: fan-out). Without `cable`
        the wire is a one-wire cable of its own. `fields`: see `set_wire`."""
        ea, eb = self._end(a, "From"), self._end(b, "To")
        if ea is None and eb is None:
            raise DocError("A wire needs at least one end on a pin.")
        if ea is not None and ea == eb:
            raise DocError("A wire cannot start and end on the same pin.")
        if cable is None:
            cable = self.next_id("W")
            self.cables[cable] = {"wirecount": 1}
            wire = 1
        else:
            c = self.cables.get(cable)
            if c is None:
                self._new_id(cable)
                c = self.cables[cable] = {"wirecount": 0}
            used = {w.wire for w in self.wires() if w.cable == cable}
            count = int(c.get("wirecount", len(c.get("colors", []))))
            wire = next((n for n in range(1, count + 1) if n not in used), count + 1)
            if wire > count:
                self._grow(cable, wire)
        entry: list[dict[str, list[Any]]] = []
        if ea:
            entry.append({ea[0]: [yaml_pin(ea[1])]})
        entry.append({cable: [wire]})
        if eb:
            entry.append({eb[0]: [yaml_pin(eb[1])]})
        self.data["connections"].append(entry)
        if fields:
            self.set_wire(cable, wire, **fields)
        return cable, wire

    def _grow(self, cable: str, count: int) -> None:
        """Set the wire count of a cable to `count`. A full `colors` list gets "" for the new
        wires, so that WireViz does not repeat the list on them (AUD-05)."""
        c = self.cables[cable]
        colours = c.get("colors")
        old = int(c.get("wirecount") or len(colours or []))
        if isinstance(colours, list) and "color_code" not in c and len(colours) == old > 0:
            c["colors"] = list(colours) + [""] * (count - old)
        c["wirecount"] = count

    def set_wire(self, cable: str, wire: int, **fields: Any) -> None:
        """Set values of one wire. `signal` (WireViz wire label), `colour` (code), `gauge` and
        `length` are WireViz fields; gauge and length belong to the whole cable. A gauge needs
        its unit (`check_gauge`); a length may give mm, cm or m and keeps the unit of the cable
        (`cable_length`). A colour writes the full list of colours that WireViz draws, so the
        other wires keep theirs (a `color_code` becomes that list, D5). The sidecar fields
        (`hds.meta.WireMeta`) go to the meta file. None or "" clears a value."""
        self.wire(cable, wire)
        c = self.cables[cable]
        n = wire - 1
        side: dict[str, Any] = {}
        for k, v in fields.items():
            empty = v is None or v == ""
            if k == "signal":
                self._slot(c, "wirelabels", n, "" if empty else str(v).strip())
            elif k == "colour":
                colours = self.wire_colours(cable)
                colours += [""] * (n + 1 - len(colours))
                colours[n] = "" if empty else check_colour(str(v))
                c.pop("color_code", None)
                if any(colours):
                    c["colors"] = colours
                else:
                    c.pop("colors", None)
            elif k == "gauge":
                if empty:
                    c.pop("gauge", None)
                else:
                    c["gauge"] = check_gauge(v)
            elif k == "length":
                if empty:
                    c.pop("length", None)
                    c.pop("length_unit", None)
                else:
                    c["length"], c["length_unit"] = cable_length(c, v)
            elif k in WIRE_META_FIELDS:
                side[k] = None if empty else v
            else:
                raise DocError(f"A wire has no field '{k}'.")
        if side:
            old = self.meta.wire(cable, wire)
            rec = WireMeta.read(f"wires.{cable}.{wire}", {**old.to_dict(), **side})
            rec = replace(rec, **{k: None for k, v in side.items() if v is None})
            self.meta.wires.setdefault(cable, {})[str(wire)] = rec

    def set_wire_label(self, cable: str, wire: int, label: str | None) -> None:
        """Set the WireViz wire label (`wirelabels`) of wire `wire` of `cable`, also of a wire
        that no connection set uses yet (a spare wire of a cable): a signal rename (R179) changes
        every label that names the signal. None or "" clears it."""
        if cable not in self.cables:
            raise DocError(f"There is no cable {cable}.")
        if wire < 1:
            raise DocError(f"There is no wire {cable}:{wire}.")
        self._slot(self.cables[cable], "wirelabels", wire - 1, (label or "").strip())

    def remove_wire(self, cable: str, wire: int) -> None:
        w = self.wire(cable, wire)
        del self.data["connections"][w.index]
        c = self.cables[cable]
        if int(c.get("wirecount", 0)) <= 1 and not any(x.cable == cable for x in self.wires()):
            del self.cables[cable]
            self.meta.wires.pop(cable, None)
            self.meta.accessories.pop(cable, None)
        else:
            self.meta.wires.get(cable, {}).pop(str(wire), None)

    def move_wire(self, cable: str, wire: int, new: str | None) -> tuple[str, int]:
        """Make wire `cable:wire` again in cable `new` (None: a one-wire cable of its own), with
        its signal, colour and sidecar data. Gauge and length belong to a cable: a wire that
        goes into a cable that exists takes the gauge and length of that cable. Returns the new
        (cable, wire)."""
        w = self.wire(cable, wire)
        if new is not None:
            new = new.strip() or None
        if new == cable:
            return cable, wire
        a = None if w.from_connector is None else (w.from_connector, str(w.from_pin))
        b = None if w.to_connector is None else (w.to_connector, str(w.to_pin))
        fields = {k: v for k, v in self.wire_fields(cable, wire).items() if v not in (None, "")}
        fields.pop("gauge", None)
        fields.pop("length", None)
        old = self.cables[cable]
        # gauge and length belong to a cable: a new cable takes them as WireViz holds them
        carry = {k: copy_data(old[k]) for k in (*GAUGE_KEYS, *LENGTH_KEYS) if k in old}
        if new is not None and new in self.cables:
            carry = {}
        if new is not None and new in self.connectors:
            raise DocError(f"{new} is a connector, not a cable.")
        self.remove_wire(cable, wire)
        result = self.add_wire(a, b, cable=new, **fields)
        self.cables[result[0]].update(carry)
        return result

    def set_shield(self, cable: str, on: bool) -> None:
        """Give cable `cable` an overall shield (WireViz `shield: true`) or take it away. A
        shield that a connection uses stays; taking a shield away removes the data of its ends
        in the sidecar (`wires.<cable>.s`)."""
        c = self.cables.get(cable)
        if c is None:
            raise DocError(f"There is no cable {cable}.")
        if on:
            c["shield"] = True
            return
        for entry in self.data["connections"]:
            for item in entry if isinstance(entry, list) else []:
                if isinstance(item, dict) and cable in item:
                    via = item[cable] if isinstance(item[cable], list) else [item[cable]]
                    if any(str(v) == "s" for v in via):
                        raise DocError(f"A connection uses the shield of {cable}; remove it first.")
        c.pop("shield", None)
        records = self.meta.wires.get(cable)
        if records is not None:
            records.pop("s", None)
            if not records:
                del self.meta.wires[cable]

    def set_shield_meta(self, cable: str, key: str, value: Any) -> None:
        """Set one sidecar field of the shield of `cable` (`wires.<cable>.s`: `shield_end_a`,
        `shield_end_b`, `shield_pin_a`, `shield_pin_b`, and the part of the shield itself,
        `part_id`, REC-10); None removes it."""
        c = self.cables.get(cable)
        if c is None:
            raise DocError(f"There is no cable {cable}.")
        if not c.get("shield"):
            raise DocError(f"{cable} has no shield. Set Shield to yes first.")
        if key not in (*SHIELD_FIELDS, SHIELD_PART):
            raise DocError(f"A shield has no field '{key}'.")
        raw = self.meta.wire(cable, "s").to_dict()
        if value is None or value == "":
            raw.pop(key, None)
        else:
            raw[key] = value
        rec = WireMeta.read(f"wires.{cable}.s", raw)
        records = self.meta.wires.setdefault(cable, {})
        if rec.to_dict():
            records["s"] = rec
        else:
            records.pop("s", None)
            if not records:
                del self.meta.wires[cable]

    def rename_cable(self, old: str, new: str) -> None:
        """Give cable `old` the name `new` (REC-11): in the connection sets (its wires and its
        shield), in the sidecar (`wires.<cable>`, `accessories.<cable>`) and in the waivers
        that name it (`W1`, `W1:2`, `W1:s/a`). The place of the cable in the file stays."""
        if old not in self.cables:
            raise DocError(f"There is no cable {old}.")
        new = new.strip()
        if new == old:
            return
        if not new:
            raise DocError("Give the cable a name.")
        # a rename that changes only the case of the same cable is fine (w1 -> W1)
        check_new_name(new, self.connectors, [k for k in self.cables if k != old])
        self.data["cables"] = {(new if k == old else k): v for k, v in self.cables.items()}
        for entry in self.data["connections"]:
            for i, item in enumerate(entry if isinstance(entry, list) else []):
                if isinstance(item, dict) and old in item:
                    entry[i] = {(new if k == old else k): v for k, v in item.items()}
        m = self.meta
        for table in (m.wires, m.accessories):
            if old in table:
                table[new] = table.pop(old)  # type: ignore[assignment]

        def one(part: str) -> str:
            head, sep, tail = part.partition(":")
            return new + sep + tail if head == old else part

        m.waivers = [
            replace(w, target="+".join(one(p) for p in w.target.split("+"))) for w in m.waivers
        ]

    def empty_cables(self) -> list[str]:
        """The cables that no connection set names (no wire, no shield end), in file order. A
        cable of the library made for wires to come is one too; `remove_cable` removes one."""
        return [c for c in self.cables if not self._named(c)]

    def remove_cable(self, cable: str) -> None:
        """Remove cable `cable` and its sidecar data (wires, shield, accessories). Its wires go
        with it."""
        if cable not in self.cables:
            raise DocError(f"There is no cable {cable}.")
        for w in reversed(self.wires()):
            if w.cable == cable:
                self.remove_wire(w.cable, w.wire)
        self.data["connections"] = [
            e
            for e in self.data["connections"]
            if not (isinstance(e, list) and any(isinstance(x, dict) and cable in x for x in e))
        ]
        self.cables.pop(cable, None)
        self.meta.wires.pop(cable, None)
        self.meta.accessories.pop(cable, None)

    def _wire_values(self, wires: Sequence[Wire]) -> list[tuple[str, str]]:
        """(colour, signal) of each wire, as WireViz reads them (also from a `color_code`)."""
        harness = self.parse()
        out = []
        for w in wires:
            n = w.wire - 1
            colours = harness.cables[w.cable].colors if w.cable in harness.cables else []
            labels = self.cables[w.cable].get("wirelabels", [])
            colour = str(colours[n]) if n < len(colours) and colours[n] else ""
            label = str(labels[n]) if n < len(labels) and labels[n] else ""
            out.append((colour, label))
        return out

    def _same_cable_value(
        self, sources: Sequence[str], keys: Sequence[str], what: str
    ) -> dict[str, Any]:
        """The WireViz `keys` (gauge or length) that all `sources` share; `DocError` when they
        differ: one cable holds one gauge and one length. Two lengths that are equal in other
        units (1500 mm and 1.5 m) are the same: the cable takes the first (VAL2-06)."""
        values = {s: {k: self.cables[s][k] for k in keys if k in self.cables[s]} for s in sources}
        first = values[sources[0]]

        def same(v: dict[str, Any]) -> bool:
            if v == first:
                return True
            metres = _metres(v) if what == "length" else None
            return metres is not None and metres == _metres(first)

        other = next((s for s in sources if not same(values[s])), None)
        if other is not None:

            def show(v: dict[str, Any]) -> str:
                return " ".join(str(x) for x in v.values()) or "none"

            raise DocError(
                f"The wires have different {what}s ({sources[0]}: {show(first)}, {other}: "
                f"{show(values[other])}). A cable has one {what}: give the wires the same "
                f"{what} first."
            )
        return copy_data(first)

    def _place_wire(self, w: Wire, cable: str, wire: int) -> None:
        """Make the connection set of wire `w` name wire `wire` of `cable`."""
        entry = self.data["connections"][w.index]
        for i, item in enumerate(entry):
            if isinstance(item, dict) and w.cable in item:
                entry[i] = {cable: [wire]}
                return

    def _rename_targets(self, moves: Mapping[str, str]) -> None:
        """Waiver targets that name a moved wire (`W1:1`, `W1:1+W2:1`) or a moved shield end
        (`C1:s/a`) name its new place."""

        def one(part: str) -> str:
            head, sep, tail = part.partition("/")
            return moves.get(part) or (moves[head] + sep + tail if head in moves else part)

        self.meta.waivers = [
            replace(w, target="+".join(one(p) for p in w.target.split("+")))
            for w in self.meta.waivers
        ]

    def group_wires(
        self, wires: Sequence[tuple[str, int]], cable: str | None = None, *, bundle: bool = False
    ) -> str:
        """Move the wires (cable, wire number; at least 2, or 1 for a bundle) into ONE new
        cable, named `cable` or the next free `W<n>`. Returns its name. All or nothing. One
        wire that is the only wire of its cable makes that cable a bundle under its own name,
        with all its data (REC-15).

        Each wire keeps its ends, its colour, its signal and its sidecar record (which moves to
        the new cable and wire number); the twisted groups are names in the sidecar and keep
        their meaning. The wires get the numbers 1, 2, ... in the order given, but the wires
        without a colour come last (the WireViz colours are a list without gaps). WireViz holds
        one gauge and one length per cable: the wires must have the same gauge and length (or
        none), else `DocError`. `bundle=True` makes a WireViz bundle (`category: bundle`); wires
        that all come from bundles stay in a bundle. The part data of the old cables (WireViz
        `type`, `pn`, `manufacturer`, ...) goes to the new cable when all wires share it, and in
        a bundle as the list of the part of each wire (`grouped_part_data`, HF2-14); what the
        wires do not share is left out. Old cables left with no connection are removed. Waivers
        that name a moved wire name it at its new place.

        Shields: a shielded cable that keeps wires keeps its shield. When all wires of a
        shielded cable move, the new cable takes its shield (with the shield connections and
        the sidecar `wires.<cable>.s`) only if the wires come from that cable alone and the new
        cable is not a bundle; else `DocError` (set Shield to no first)."""
        keys = [(str(c), int(n)) for c, n in wires]
        if len(keys) < (1 if bundle else 2):
            raise DocError(
                "Select a wire to make a bundle."
                if bundle
                else "Select at least two wires to group into one cable."
            )
        twice = next((k for k in keys if keys.count(k) > 1), None)
        if twice is not None:
            raise DocError(f"The wire {twice[0]}:{twice[1]} is named twice.")
        found = [self.wire(c, n) for c, n in keys]
        if len(found) == 1 and cable is None and self._alone_in_cable(found[0]):
            return self._make_bundle(found[0].cable)
        if all(self.cables.get(w.cable, {}).get("category") == "bundle" for w in found):
            bundle = True  # wires of bundles stay in a bundle (HF2-14)
        name = (cable or self.next_id("W")).strip()
        self._new_id(name)
        sources = list(dict.fromkeys(w.cable for w in found))
        moving = set(keys)
        emptied = [
            s
            for s in sources
            if all((x.cable, x.wire) in moving for x in self.wires() if x.cable == s)
        ]
        shield: Any = None
        for s in sources:
            if not self.cables[s].get("shield") or s not in emptied:
                continue
            if bundle or len(sources) > 1:
                why = "a bundle has no shield" if bundle else "the other wires are not in it"
                raise DocError(
                    f"{s} has a shield, and the shield cannot go to the new cable: {why}. "
                    f"Set Shield of {s} to no first, or group the wires of {s} alone."
                )
            shield = self.cables[s]["shield"]
        gauge = self._same_cable_value(sources, GAUGE_KEYS, "gauge")
        length = self._same_cable_value(sources, LENGTH_KEYS, "length")
        values = self._wire_values(found)
        order = sorted(range(len(found)), key=lambda i: not values[i][0])  # stable
        part = grouped_part_data(self, [keys[i] for i in order], bundle=bundle)

        def edit() -> str:
            attrs: dict[str, Any] = {"wirecount": len(found)}
            attrs.update(copy_data(part.attrs))
            colours = [values[i][0] for i in order if values[i][0]]
            labels = [values[i][1] for i in order]
            if colours:
                attrs["colors"] = colours
            if any(labels):
                attrs["wirelabels"] = labels
            attrs.update(gauge)
            attrs.update(length)
            if bundle:
                attrs["category"] = "bundle"
            if shield is not None:
                attrs["shield"] = shield
            self.cables[name] = attrs
            moves: dict[str, str] = {}
            records: dict[str, WireMeta] = {}
            for number, i in enumerate(order, start=1):
                w = found[i]
                self._place_wire(w, name, number)
                rec = self.meta.wires.get(w.cable, {}).pop(str(w.wire), None)
                if rec is not None:
                    records[str(number)] = rec
                moves[w.id] = f"{name}:{number}"
            if shield is not None:  # the one source: its shield connections and record move
                src = sources[0]
                for entry in self.data["connections"]:
                    for k, item in enumerate(entry if isinstance(entry, list) else []):
                        if isinstance(item, dict) and src in item:
                            entry[k] = {name: item[src]}
                rec = self.meta.wires.get(src, {}).pop("s", None)
                if rec is not None:
                    records["s"] = rec
                moves[f"{src}:s"] = f"{name}:s"
            for s in sources:
                if not self._named(s):
                    del self.cables[s]
                    self.meta.wires.pop(s, None)
                    self.meta.accessories.pop(s, None)
                elif s in self.meta.wires and not self.meta.wires[s]:
                    del self.meta.wires[s]
            if records:
                self.meta.wires[name] = records
            self._rename_targets(moves)
            return name

        return self._all_or_nothing(f"The wires cannot be grouped into {name}", edit)

    def _alone_in_cable(self, w: Wire) -> bool:
        """True when wire `w` is the one wire of its cable (a wire count of 1, no other wire)."""
        c = self.cables[w.cable]
        count = int(c.get("wirecount") or len(c.get("colors") or ()))
        return count == 1 and not any(x.cable == w.cable and x != w for x in self.wires())

    def _make_bundle(self, cable: str) -> str:
        """The one-wire cable `cable` becomes a one-wire bundle (`category: bundle`) under its
        own name, with all its data (REC-15). A bundle has no shield: a shielded cable is a
        `DocError`."""
        c = self.cables[cable]
        if c.get("shield"):
            raise DocError(
                f"{cable} has a shield, and a bundle has no shield. Set Shield of {cable} to no "
                "first."
            )
        c["category"] = "bundle"
        return cable

    def ungroup_cable(self, cable: str) -> list[tuple[str, int]]:
        """Make each wire of `cable` a one-wire cable of its own (the next free names `W<n>`, in
        the order of the wire numbers) and remove `cable`. Each wire keeps its ends, colour,
        signal, the gauge and length of the cable, its part data (`ungrouped_part_data`: its
        item of each list; in a bundle also the shared `type`, part values and `category`,
        HF3-10) and its sidecar record. A shield cannot be split over single wires: a shielded
        cable is a `DocError` (set Shield to no first). Returns the new (cable, 1) pairs. All or
        nothing."""
        c = self.cables.get(cable)
        if c is None:
            raise DocError(f"There is no cable {cable}.")
        if c.get("shield"):
            raise DocError(
                f"{cable} has a shield, and a shield cannot be split over single wires. "
                f"Set Shield of {cable} to no first."
            )
        found = sorted((w for w in self.wires() if w.cable == cable), key=lambda w: w.wire)
        if not found:
            raise DocError(f"{cable} has no wire to ungroup.")
        values = self._wire_values(found)
        keep = {k: copy_data(c[k]) for k in (*GAUGE_KEYS, *LENGTH_KEYS) if k in c}
        part = ungrouped_part_data(self, cable)

        def edit() -> list[tuple[str, int]]:
            out: list[tuple[str, int]] = []
            moves: dict[str, str] = {}
            for w, (colour, label), parts in zip(found, values, part.wires, strict=True):
                name = self.next_id("W")
                attrs: dict[str, Any] = {"wirecount": 1, **copy_data(parts)}
                if colour:
                    attrs["colors"] = [colour]
                if label:
                    attrs["wirelabels"] = [label]
                attrs.update(copy_data(keep))
                self.cables[name] = attrs
                self._place_wire(w, name, 1)
                rec = self.meta.wires.get(cable, {}).get(str(w.wire))
                if rec is not None:
                    self.meta.wires[name] = {"1": rec}
                moves[w.id] = f"{name}:1"
                out.append((name, 1))
            del self.cables[cable]
            self.meta.wires.pop(cable, None)
            self.meta.accessories.pop(cable, None)
            self._rename_targets(moves)
            return out

        return self._all_or_nothing(f"{cable} cannot be ungrouped", edit)
