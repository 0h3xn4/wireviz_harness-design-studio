# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The edits of the connectors of a harness document: add, insert, rename and remove a
connector, its pins and signals, splices and solder joints, a wire split at a splice, the
accessories of a part and the paste of copied items (a layer of
`hds.yaml_writer.HarnessDoc`)."""

from __future__ import annotations

import copy
import re
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

from hds.adapter import pin_key
from hds.meta import AccessoryMeta, ConnectorMeta, Meta, PinMeta
from hds.pins import parse_pins
from hds.vocabulary import TypesError, check_name
from hds.yaml_writer.values import (
    ACCESSORY_COLUMN_KEYS,
    ACCESSORY_PART,
    JOINT_INPUTS,
    JOINT_MIN_PINS,
    JOINT_OUTPUTS,
    DocError,
    _accessory_order,
    _accessory_value,
    _one_wire,
    alone_set,
    check_new_name,
    yaml_pin,
)
from hds.yaml_writer.wires import WireEdits
from wireviz.wv_helper import is_arrow


class ConnectorEdits(WireEdits):
    def add_connector(
        self, cid: str, pins: str, *, type: str | None = None, subtype: str | None = None
    ) -> list[str]:
        """A connector with the pins as typed (`12`, `A1-A8`, `1, 2, GND`). Returns the notes of
        the names that became signals."""
        cid = cid.strip()
        self._new_id(cid)
        rows, notes = parse_pins(pins)
        entry: dict[str, Any] = {}
        if type:
            entry["type"] = type
        if subtype:
            entry["subtype"] = subtype
        entry["pins"] = [yaml_pin(r.id) for r in rows]
        if any(r.signal for r in rows):
            entry["pinlabels"] = [r.signal or "" for r in rows]
        self.connectors[cid] = entry
        return notes

    def insert_connector(
        self,
        attrs: Mapping[str, Any],
        prefix: str,
        *,
        connector_meta: ConnectorMeta | None = None,
        pin_meta: Mapping[str, PinMeta] | None = None,
        base: str | Path | None = None,
    ) -> str:
        """A copy of the WireViz attributes `attrs` of a connector (from a connector library) as
        a new connector with the next free name `<prefix><n>`, with its sidecar record and pin
        data. `base` is the folder of `attrs` (the library file): it holds the pictures of the
        relative `image.src` paths (`new_pictures`; a save copies them next to the harness).
        WireViz checks the result; on an error the document does not change. Returns the new
        name."""
        cid = self.next_id(prefix)
        return self._insert(cid, attrs, connector_meta, pin_meta, base)

    def _insert(
        self,
        cid: str,
        attrs: Mapping[str, Any],
        connector_meta: ConnectorMeta | None,
        pin_meta: Mapping[str, PinMeta] | None,
        base: str | Path | None,
    ) -> str:
        self._new_id(cid)
        entry = copy.deepcopy(dict(attrs))
        part = {"connectors": {cid: entry}, "connections": [[cid]]}
        pictures = self.new_pictures(part, base)
        self.parse(part, pictures)  # WireViz checks it
        self.connectors[cid] = entry
        unknown = sorted(set(pin_meta or {}) - set(self.pins(cid)))
        if unknown:
            del self.connectors[cid]
            raise DocError(f"The pin data names pin {unknown[0]}, which {cid} does not have.")
        self.pictures.update(pictures)
        if connector_meta is not None and connector_meta.to_dict():
            self.meta.connectors[cid] = connector_meta
        if pin_meta:
            self.meta.pins[cid] = {p: r for p, r in pin_meta.items() if r.to_dict()}
        return cid

    def add_splice(
        self, cid: str | None = None, termination: str | None = None, prefix: str = "S"
    ) -> str:
        """A new splice `cid`, else the next free name with `prefix` (the `splice_prefix` of
        config/types.json, roadmap R111; `S<n>` by default)."""
        cid = (cid or self.next_id(prefix.strip() or "S")).strip()
        self._new_id(cid)
        self.connectors[cid] = {"style": "simple", "type": "Splice"}
        if termination is not None:
            self.set_splice_termination(cid, termination)
        return cid

    def set_connector(self, cid: str, **fields: Any) -> None:
        """Set WireViz fields of a connector (type, subtype, ...); None removes one."""
        c = self._connector(cid)
        for k, v in fields.items():
            if k in ("pins", "pinlabels", "pincount", "style"):
                raise DocError(f"Change {k} with the pin edits.")
            if v in (None, ""):
                c.pop(k, None)
            else:
                c[k] = v

    def set_connector_notes(self, cid: str, notes: str | None) -> None:
        """The WireViz `notes` of connector `cid` (WireViz draws them below the connector).
        None or an empty text removes them."""
        c = self._connector(cid)
        text = (notes or "").strip()
        if text:
            c["notes"] = text
        else:
            c.pop("notes", None)

    def set_signal(self, cid: str, pin: str, signal: str | None) -> None:
        c = self._connector(cid)
        pins = self.pins(cid)
        if pin not in pins:
            raise DocError(f"{cid} has no pin {pin}.")
        labels = list(c.get("pinlabels", [])) + [""] * (len(pins) - len(c.get("pinlabels", [])))
        labels[pins.index(pin)] = (signal or "").strip()
        if any(labels):
            c["pinlabels"] = labels
        else:
            c.pop("pinlabels", None)

    def pin_has_data(self, cid: str, pin: str) -> bool:
        """True when pin `pin` of `cid` has a signal name (WireViz `pinlabels`) or pin data in
        the sidecar (`pins.<cid>.<pin>`: role, level, termination, ...)."""
        rec = self.meta.pins.get(cid, {}).get(pin)
        return bool(self.signals(cid).get(pin)) or (rec is not None and bool(rec.to_dict()))

    def move_pin_data(self, cid: str, old: str, new: str) -> None:
        """Move the signal name and the sidecar pin data of pin `old` of `cid` to its pin `new`,
        which has neither (HF10-04: a wire end moved to another pin, and the person chose to
        take its data along). The place of the pins on the face and in the ICD order stay: they
        belong to the pin, not to the signal."""
        pins = self.pins(cid)
        for pin in (old, new):
            if pin not in pins:
                raise DocError(f"{cid} has no pin {pin}.")
        if old == new or self.pin_has_data(cid, new):
            raise DocError(f"{cid}:{new} has a signal name or pin data already.")
        signal = self.signals(cid).get(old)
        if signal:
            self.set_signal(cid, new, signal)
            self.set_signal(cid, old, None)
        pm = self.meta.pins.get(cid)
        if pm and old in pm:
            pm[new] = pm.pop(old)

    def add_pin(self, cid: str, pin: str | None = None) -> str:
        """One more pin at the end (default: the next free number)."""
        c = self._connector(cid)
        if c.get("style") == "simple":
            raise DocError("A splice has one pin.")
        pins = self.pins(cid)
        if pin is None:
            n = len(pins) + 1
            while str(n) in pins:
                n += 1
            pin = str(n)
        if pin in pins:
            raise DocError(f"{cid} already has a pin {pin}.")
        c.pop("pincount", None)
        c["pins"] = [yaml_pin(p) for p in pins] + [yaml_pin(pin)]
        if "pinlabels" in c:
            c["pinlabels"] = list(c["pinlabels"]) + [""]
        return pin

    def rename_pin(self, cid: str, old: str, new: str) -> None:
        c = self._connector(cid)
        pins = self.pins(cid)
        new = new.strip()
        if old not in pins:
            raise DocError(f"{cid} has no pin {old}.")
        if not re.match(r"^[A-Za-z0-9_]+$", new):
            raise DocError(f"'{new}' cannot be a pin name: use letters, digits and _.")
        if new != old and new in pins:
            raise DocError(f"{cid} already has a pin {new}.")
        c.pop("pincount", None)
        c["pins"] = [yaml_pin(new if p == old else p) for p in pins]
        for w in self.wires():
            entry = self.data["connections"][w.index]
            for item in entry:
                if cid in item and pin_key(item[cid][0]) == old:
                    item[cid] = [yaml_pin(new)]
        pm = self.meta.pins.get(cid)
        if pm and old in pm:
            pm[new] = pm.pop(old)
        cm = self.meta.connectors.get(cid)
        if cm is not None and cm.rows is not None:  # the pin keeps its place on the face
            cm = self.meta.connectors[cid] = replace(cm, rows=cm.rows.renamed(old, new))
        if cm is not None and cm.icd_order:  # and its place in the ICD pin order
            order = tuple(new if p == old else p for p in cm.icd_order)
            self.meta.connectors[cid] = replace(cm, icd_order=order)

    def _mated(self, cid: str, pin: str) -> bool:
        """True when a mate (a connection set with an arrow) names pin `pin` of `cid`."""
        for entry in self.data["connections"]:
            if not isinstance(entry, list) or not any(
                isinstance(x, str) and is_arrow(x) for x in entry
            ):
                continue
            for item in entry:
                if isinstance(item, dict) and cid in item:
                    pins = item[cid] if isinstance(item[cid], list) else [item[cid]]
                    if any(pin_key(p) == pin for p in pins):
                        return True
        return False

    def remove_pin(self, cid: str, pin: str, *, with_wires: bool = False) -> int:
        """Remove pin `pin` of `cid`, with its signal and its sidecar data. A pin that has wires
        is removed only `with_wires` (its wires go too); the count of wires removed is returned.
        A splice keeps its one pin; a connector keeps at least one pin; a pin of a mate or of the
        pin rows of the face is not removed (change those first)."""
        c = self._connector(cid)
        pin = pin_key(pin)
        pins = self.pins(cid)
        if pin not in pins:
            raise DocError(f"{cid} has no pin {pin}.")
        if c.get("style") == "simple":
            raise DocError("A splice has one pin; delete the splice instead.")
        if len(pins) == 1:
            raise DocError(f"{pin} is the last pin of {cid}; delete the connector instead.")
        if self._mated(cid, pin):
            raise DocError(f"A mate uses pin {pin} of {cid}; remove the mate first.")
        rows = self.meta.connector(cid).rows
        if rows is not None and pin in rows.names():
            raise DocError(f"Pin {pin} is in the pin rows of {cid}; change the pin rows first.")
        wires = self.wires_at(cid, pin)
        if wires and not with_wires:
            raise DocError(f"Pin {pin} of {cid} has {len(wires)} wires; delete them first.")
        for w in sorted(wires, key=lambda x: x.index, reverse=True):
            self.remove_wire(w.cable, w.wire)
        i = pins.index(pin)
        labels = list(c.get("pinlabels", []))
        c.pop("pincount", None)
        c["pins"] = [yaml_pin(p) for p in pins if p != pin]
        if "pinlabels" in c:
            del labels[i : i + 1]
            if any(labels):
                c["pinlabels"] = labels
            else:
                c.pop("pinlabels", None)
        for key in ("pincolors",):  # a WireViz list with one value per pin
            values = c.get(key)
            if isinstance(values, list) and len(values) > i:
                c[key] = values[:i] + values[i + 1 :]
        pm = self.meta.pins.get(cid)
        if pm is not None:
            pm.pop(pin, None)
            if not pm:
                del self.meta.pins[cid]
        cm = self.meta.connectors.get(cid)
        if cm is not None and cm.icd_order and pin in cm.icd_order:  # the ICD order lists pins
            order = tuple(p for p in cm.icd_order if p != pin) or None
            self.meta.connectors[cid] = replace(cm, icd_order=order)
        return len(wires)

    def rename_connector(self, old: str, new: str) -> None:
        """Give connector `old` the name `new`, in the connections and in the sidecar too."""
        self._connector(old)
        new = new.strip()
        if new == old:
            return
        # a rename that changes only the case of the same connector is fine (SJ1 -> sj1)
        check_new_name(new, [k for k in self.connectors if k != old], self.cables)
        self.data["connectors"] = {(new if k == old else k): v for k, v in self.connectors.items()}
        for entry in self.data["connections"]:
            if not isinstance(entry, list):
                continue
            for i, item in enumerate(entry):
                if isinstance(item, dict) and old in item:
                    entry[i] = {(new if k == old else k): v for k, v in item.items()}
                elif item == old:  # a set that places the connector alone, `- [J1]` (UPG-01)
                    entry[i] = new
        m = self.meta
        for table in (m.connectors, m.pins, m.layout, m.accessories):
            if old in table:
                table[new] = table.pop(old)  # type: ignore[assignment]
        prefix = f"{old}:"
        m.waivers = [
            replace(w, target=new + w.target[len(old) :])
            if w.target == old or w.target.startswith(prefix)
            else w
            for w in m.waivers
        ]

    def remove_connector(self, cid: str) -> None:
        self._connector(cid)
        for w in reversed(self.wires()):
            if cid in (w.from_connector, w.to_connector):
                self.remove_wire(w.cable, w.wire)
        del self.connectors[cid]
        self.data["connections"] = [  # and a set that places it alone, `- [J1]` (UPG-01)
            e for e in self.data["connections"] if not alone_set(e, cid)
        ]
        self.meta.connectors.pop(cid, None)
        self.meta.pins.pop(cid, None)
        self.meta.layout.pop(cid, None)
        self.meta.accessories.pop(cid, None)

    # ---- accessories (WireViz `additional_components`) ---------------------------------------
    def _accessory_owner(self, part: str, name: str) -> dict[str, Any]:
        table = {"connector": self.connectors, "cable": self.cables}.get(part)
        if table is None:
            raise DocError(f"Only a connector or a cable has accessories, not a {part}.")
        if name not in table:
            raise DocError(f"There is no {part} {name}.")
        return table[name]

    def accessories(self, part: str, name: str) -> list[dict[str, Any]]:
        """The accessories (WireViz `additional_components`) of connector or cable `name`
        (`part`: "connector" or "cable"), as the file has them. Read them, do not change them."""
        items = self._accessory_owner(part, name).get("additional_components")
        return [a for a in items if isinstance(a, dict)] if isinstance(items, list) else []

    def accessory_part(self, part: str, name: str, row: int) -> str | None:
        """The sidecar `part_id` of accessory `row` (from 0) of connector or cable `name`."""
        self._accessory_owner(part, name)
        return self.meta.accessory(name, row + 1).part_id

    def _set_accessory_part(self, name: str, row: int, text: str) -> None:
        """The sidecar record `accessories.<name>.<row + 1>`: `part_id` `text` ("" removes it)."""
        records = self.meta.accessories.setdefault(name, {})
        try:
            rec = AccessoryMeta.read(
                f"accessories.{name}.{row + 1}", {ACCESSORY_PART: text or None}
            )
        except ValueError as exc:  # MetaError
            raise DocError(str(exc)) from None
        if rec.to_dict():
            records[str(row + 1)] = rec
        else:
            records.pop(str(row + 1), None)
        if not records:
            del self.meta.accessories[name]

    def _drop_accessory_row(self, name: str, row: int) -> None:
        """Remove the sidecar record of accessory `row` (from 0) of `name`; the records of the
        rows after it move up one row with their accessories."""
        records = self.meta.accessories.get(name)
        if not records:
            return
        kept = {}
        for key, rec in records.items():
            n = int(key)  # from 1
            if n != row + 1:
                kept[str(n if n <= row else n - 1)] = rec
        if kept:
            self.meta.accessories[name] = kept
        else:
            del self.meta.accessories[name]

    def set_accessory(self, part: str, name: str, row: int, key: str, value: object) -> None:
        """Set field `key` (`ACCESSORY_COLUMN_KEYS`) of accessory `row` of connector or cable
        `name`. Row `len(accessories)` is a new accessory: give its type first. An empty type
        removes the accessory (and its sidecar record: the records of the rows after it move up
        with them), an empty other field its key. `qty` is a number above 0; a `qty_multiplier`
        is one of `QTY_MULTIPLIERS[part]`. The list stays WireViz data; `part_id`
        (`ACCESSORY_PART`) goes into the sidecar (`accessories.<name>.<row + 1>`, roadmap
        R146)."""
        owner = self._accessory_owner(part, name)
        items = [dict(a) for a in self.accessories(part, name)]
        if key not in ACCESSORY_COLUMN_KEYS:
            raise DocError(f"An accessory has no field '{key}'.")
        if not 0 <= row <= len(items):
            raise DocError(f"{name} has no accessory {row + 1}.")
        text = "" if value is None else str(value).strip()
        if row == len(items):  # the new row
            if key != "type":
                raise DocError("Give the type of a new accessory first.")
            if not text:
                return
            items.append({})
        if key == ACCESSORY_PART:
            self._set_accessory_part(name, row, text)
            return
        if key == "type" and not text:
            del items[row]
            self._drop_accessory_row(name, row)
        elif not text:
            items[row].pop(key, None)
        else:
            items[row][key] = _accessory_value(part, key, text)
        if items:
            owner["additional_components"] = [_accessory_order(a) for a in items]
        else:
            owner.pop("additional_components", None)

    def set_accessory_cells(
        self, part: str, name: str, row: int, column: int, cells: Sequence[Sequence[str]]
    ) -> None:
        """Set a block of cells (a paste from a spreadsheet) of the accessories of `name`, from
        cell (`row`, `column`); the columns are `ACCESSORY_COLUMN_KEYS`. A row past the last one
        is a new accessory: the block must hold its type. A pasted type may not be empty. Every
        cell is set or, on an error, none (`DocError`)."""
        width = len(ACCESSORY_COLUMN_KEYS)
        if any(column + len(line) > width for line in cells) or column < 0:
            raise DocError(f"The cells reach past the last column ({width}).")

        def edit() -> None:
            for r, line in enumerate(cells):
                for c, text in enumerate(line):
                    key = ACCESSORY_COLUMN_KEYS[column + c]
                    if key == "type" and not text.strip():
                        raise DocError(f"Row {row + r + 1}: an accessory needs a type.")
                    self.set_accessory(part, name, row + r, key, text)

        self._all_or_nothing("paste", edit)

    # ---- solder joints, device connectors (added in one block, see the module) -------------
    def set_splice_termination(self, cid: str, termination: str | None) -> None:
        """A splice is a crimp splice, a solder joint or another termination of the project: the
        sidecar `termination` (`crimp`, `solder`, ...) of its pin 1. For a joint
        (`add_solder_joint`) it is the termination of each of its pins. None removes it."""
        if self._connector(cid).get("style") == "simple":
            pins = ["1"]
        elif self.is_joint(cid):
            pins = self.pins(cid)
        else:
            raise DocError(f"{cid} is not a splice.")
        records = self.meta.pins.setdefault(cid, {})
        for pin in pins:
            old = self.meta.pin(cid, pin)
            try:
                rec = PinMeta.read(
                    f"pins.{cid}.{pin}", {**old.to_dict(), "termination": termination}
                )
            except ValueError as exc:  # MetaError: a value that is not a name
                raise DocError(str(exc)) from None
            if termination is None:
                rec = replace(rec, termination=None)
            if rec.to_dict():
                records[pin] = rec
            else:
                records.pop(pin, None)
        if not records:
            del self.meta.pins[cid]

    def split_wire(
        self,
        cable: str,
        wire: int,
        splice_id: str | None = None,
        *,
        termination: str | None = None,
        prefix: str = "S",
    ) -> tuple[str, tuple[str, int]]:
        """Cut wire `cable:wire` (A to B) at a new splice S: the wire then goes from A to S, and
        a new wire goes from S to B. Returns the splice and the new wire (cable, wire).

        The first part keeps its place: its cable, its wire number, its colour, signal, gauge,
        length and its sidecar record. The second part is a one-wire cable of its own
        (`W<n>`) with the colour, the signal (wire label) and the gauge of the wire. It gets
        no length: WireViz holds one length per cable, and the tool does not divide it (check
        the length of both parts). Of the sidecar record, the second part gets what belongs
        to both parts: `part_id` and `emc_class`; the strip length at end B (`strip_b_mm`)
        moves to it, because end B is now its end. The other fields (label, note, twisted
        group, shield fields) stay on the first part. `termination` (`crimp` or `solder`) is
        the kind of the splice; without `splice_id` the splice is named with `prefix` (R111).
        All or nothing: WireViz checks the result; on an error
        (`DocError`) the document does not change."""
        w = self.wire(cable, wire)
        if w.from_connector is None and w.to_connector is None:
            raise DocError(f"{w.id} has no end on a pin.")
        before = copy.deepcopy(self.data), copy.deepcopy(self.meta)
        try:
            fields = self.wire_fields(cable, wire)
            old = self.meta.wire(cable, wire)
            sid = self.add_splice(splice_id, termination, prefix)
            entry = self.data["connections"][w.index]
            if w.to_connector is not None:
                entry[-1] = {sid: [1]}
            else:
                entry.append({sid: [1]})
            b = None if w.to_connector is None else (w.to_connector, str(w.to_pin))
            keys = ("part_id", "emc_class", "strip_b_mm")
            side = {k: getattr(old, k) for k in keys if getattr(old, k) is not None}
            second = self.add_wire((sid, "1"), b, **side)
            target = self.cables[second[0]]
            if fields.get("colour"):
                target["colors"] = [fields["colour"]]
            if fields.get("signal"):
                target["wirelabels"] = [fields["signal"]]
            for key in ("gauge", "gauge_unit", "show_equiv"):  # as WireViz holds the gauge
                if key in self.cables[cable]:
                    target[key] = copy.deepcopy(self.cables[cable][key])
            if old.strip_b_mm is not None:
                self.meta.wires[cable][str(wire)] = replace(old, strip_b_mm=None)
            self.check()
        except (ValueError, KeyError) as exc:  # DocError, HarnessError, MetaError
            self.data, self.meta = before
            if isinstance(exc, DocError):
                raise
            raise DocError(f"{w.id} cannot be cut: {exc}") from exc
        return sid, second

    def insert_connector_as(
        self,
        cid: str,
        attrs: Mapping[str, Any],
        *,
        connector_meta: ConnectorMeta | None = None,
        pin_meta: Mapping[str, PinMeta] | None = None,
        base: str | Path | None = None,
    ) -> str:
        """As `insert_connector`, but with the name `cid` (a device connector `OBC_J101`). A name
        that is taken, or one that cannot be a name, is a `DocError`: nothing is renamed."""
        return self._insert(cid.strip(), attrs, connector_meta, pin_meta, base)

    def add_wire_at(
        self, a: tuple[str, str] | None, b: tuple[str, str] | None, cable: str, wire: int
    ) -> tuple[str, int]:
        """A wire from pin `a` to pin `b` as wire number `wire` of cable `cable`. A new name
        makes a new cable. When `wire` is above the wire count of the cable, the count becomes
        `wire`. A wire number that a wire of the cable uses is refused."""
        ea, eb = self._end(a, "From"), self._end(b, "To")
        if ea is None and eb is None:
            raise DocError("A wire needs at least one end on a pin.")
        if ea is not None and ea == eb:
            raise DocError("A wire cannot start and end on the same pin.")
        if wire < 1:
            raise DocError(f"{wire} is not a wire number; the first wire is 1.")
        c = self.cables.get(cable)
        if c is None:
            self._new_id(cable)
            c = self.cables[cable] = {"wirecount": 0}
        for entry in self.data["connections"]:
            if isinstance(entry, list) and any(isinstance(x, dict) and cable in x for x in entry):
                w = _one_wire(entry, self.cables)
                if w is not None and (w[0], w[1]) == (cable, wire):
                    raise DocError(f"Wire {wire} of {cable} is in use.")
        count = int(c.get("wirecount", len(c.get("colors", []))))
        if wire > count:
            self._grow(cable, wire)
        entry_new: list[dict[str, list[Any]]] = []
        if ea:
            entry_new.append({ea[0]: [yaml_pin(ea[1])]})
        entry_new.append({cable: [wire]})
        if eb:
            entry_new.append({eb[0]: [yaml_pin(eb[1])]})
        self.data["connections"].append(entry_new)
        return cable, wire

    def add_solder_joint(
        self, inputs: int = 2, outputs: int = 1, cid: str | None = None, prefix: str = "S"
    ) -> str:
        """A new solder joint: a WireViz connector with the pins IN1..IN<inputs> and then
        OUT1..OUT<outputs> (1 to 64 of each, at least 3 pins in all; a joint with one output
        keeps the one pin `OUT`, as before), named `cid` or the next free `<prefix><n>` (the
        `joint_prefix` of config/types.json, R104 TPL-21; `S<n>` by default). WireViz draws
        it as a connector, so that each pin is visible. The sidecar marks it `joint: true` (the
        rules, the nets and the plan take all its pins as one electrical node, as the pin of a
        splice) and gives each pin the termination `solder`. Returns the name."""
        _check_joint_counts(inputs, outputs)
        cid = (cid or self.next_id(prefix.strip() or "S")).strip()
        self._new_id(cid)
        pins = [f"IN{n}" for n in range(1, inputs + 1)] + _outputs(outputs)
        self.connectors[cid] = {"type": "Solder joint", "pins": pins}
        self.meta.connectors[cid] = ConnectorMeta(joint=True)
        self.meta.pins[cid] = {p: PinMeta(termination="solder") for p in pins}
        return cid

    def joint_sides(self, cid: str) -> tuple[list[str], list[str]] | None:
        """The input pins and the output pins of joint `cid` when its pins have the names of
        `add_solder_joint` (IN<n>, then OUT or OUT<n>); None for any other connector (one that
        is not a joint, or a joint with other pin names, such as an imported lap splice)."""
        if not self.is_joint(cid) or self._connector(cid).get("style") == "simple":
            return None
        pins = self.pins(cid)
        ins = [p for p in pins if _JOINT_IN.match(p)]
        outs = [p for p in pins if _JOINT_OUT.match(p)]
        if not ins or not outs or pins != ins + outs:
            return None
        return ins, outs

    def _sides(self, cid: str) -> tuple[list[str], list[str]]:
        sides = self.joint_sides(cid)
        if sides is None:
            raise DocError(
                f"{cid} is not a solder joint with the pins IN1… and OUT…; change its pins in "
                "the pin table."
            )
        return sides

    def add_joint_pin(self, cid: str, side: str) -> str:
        """One more input (`side` "input": IN<n> after the last input) or output ("output":
        OUT<n> at the end) of joint `cid` (`joint_sides`). When a joint with the one pin `OUT`
        gets a second output, `OUT` becomes `OUT1` (its wires, its sidecar data, its waivers
        follow) and the new pin is `OUT2`. The new pin gets the termination of the other pins of
        the joint. All or nothing. Returns the name of the new pin."""

        def edit() -> str:
            if side not in ("input", "output"):
                raise DocError(f"A joint has inputs and outputs, not '{side}'.")
            ins, outs = self._sides(cid)
            group, (_low, high) = (ins, JOINT_INPUTS) if side == "input" else (outs, JOINT_OUTPUTS)
            if len(group) >= high:
                raise DocError(f"{cid} has {high} {side}s already; a joint has at most {high}.")
            if side == "input":
                pin, at = f"IN{_joint_number(ins) + 1}", len(ins)
            else:
                if outs == ["OUT"]:
                    self._rename_joint_pin(cid, "OUT", "OUT1")
                    outs = ["OUT1"]
                pin, at = f"OUT{_joint_number(outs) + 1}", len(ins) + len(outs)
            self._insert_pin(cid, pin, at)
            return pin

        return self._all_or_nothing(f"Add {side} to {cid}", edit)

    def remove_joint_pin(self, cid: str, side: str) -> str:
        """Remove the last input (`side` "input") or the last output ("output") of joint `cid`
        (`joint_sides`), with its sidecar data. A pin that has wires is not removed: the message
        names the wires. A joint keeps at least one input, one output and 3 pins in all. When
        one output is left, `OUT<n>` becomes `OUT` again. All or nothing. Returns the name of the
        pin removed."""

        def edit() -> str:
            if side not in ("input", "output"):
                raise DocError(f"A joint has inputs and outputs, not '{side}'.")
            ins, outs = self._sides(cid)
            group = ins if side == "input" else outs
            if len(group) == 1 or len(ins) + len(outs) <= JOINT_MIN_PINS:
                raise DocError(
                    f"{cid} keeps at least one input, one output and {JOINT_MIN_PINS} pins; "
                    "delete the joint instead."
                )
            pin = group[-1]
            wires = self.wires_at(cid, pin)
            if wires:
                names = ", ".join(w.id for w in wires)
                raise DocError(f"Pin {pin} of {cid} has wires ({names}); delete them first.")
            self.remove_pin(cid, pin)
            if side == "output" and len(outs) == 2:
                self._rename_joint_pin(cid, outs[0], "OUT")
            return pin

        return self._all_or_nothing(f"Remove {side} of {cid}", edit)

    def _insert_pin(self, cid: str, pin: str, at: int) -> None:
        """Pin `pin` at place `at` of joint `cid`, with an empty signal and the termination of
        the other pins (the first one that has one)."""
        c = self._connector(cid)
        pins = self.pins(cid)
        c.pop("pincount", None)
        c["pins"] = [yaml_pin(p) for p in pins[:at]] + [pin] + [yaml_pin(p) for p in pins[at:]]
        for key in ("pinlabels", "pincolors"):  # the WireViz lists of one value per pin
            values = c.get(key)
            if isinstance(values, list) and len(values) >= at:
                c[key] = [*values[:at], "", *values[at:]]
        terms = [self.meta.pin(cid, p).termination for p in pins]
        term = next((t for t in terms if t), None)
        if term is not None:
            self.meta.pins.setdefault(cid, {})[pin] = PinMeta(termination=term)

    def _rename_joint_pin(self, cid: str, old: str, new: str) -> None:
        """`rename_pin`, and the waivers of the pin follow. A connection set that names the pin
        in a way the rename does not follow (a set of several wires, a mate) is refused."""
        self.rename_pin(cid, old, new)
        target = f"{cid}:{old}"
        self.meta.waivers = [
            replace(w, target=f"{cid}:{new}") if w.target == target else w
            for w in self.meta.waivers
        ]
        for entry in self.data["connections"]:
            for item in entry if isinstance(entry, list) else []:
                if isinstance(item, dict) and cid in item:
                    named = item[cid] if isinstance(item[cid], list) else [item[cid]]
                    if any(pin_key(p) == old for p in named):
                        raise DocError(
                            f"A connection set of several wires or a mate names pin {old} of "
                            f"{cid}; write its wires one by one first."
                        )

    def set_joint(self, cid: str, kind: str | None) -> None:
        """Treat the connector `cid` as a joint, or not: `kind` (a pin termination such as
        `solder` or `crimp`, or one of the project) marks it
        `joint: true` in the sidecar and gives each of its pins that termination; all its pins
        are then one electrical node for the rules, the nets and the plan (for a connector that
        is drawn as a part, such as an imported lap splice of 1 or 2 pins). None removes the
        mark; the terminations of the pins stay. The `.yml` does not change."""
        c = self._connector(cid)
        if c.get("style") == "simple":
            raise DocError(f"{cid} is a splice already: its one pin is one node.")
        if kind is None:
            rec = self.meta.connector(cid)
            if rec.joint is not None:
                rec = replace(rec, joint=None)
                if rec.to_dict():
                    self.meta.connectors[cid] = rec
                else:
                    self.meta.connectors.pop(cid, None)
            return
        try:
            check_name("termination", kind)
        except TypesError as exc:
            raise DocError(str(exc)) from None
        self.meta.connectors[cid] = replace(self.meta.connector(cid), joint=True)
        self.set_splice_termination(cid, kind)

    # ---- the clipboard ----------------------------------------------------------------------
    def insert_items(self, clip: Mapping[str, Any], side: Meta) -> list[str]:
        """Insert the connectors, cables and connection sets of `clip` (the WireViz data of a
        clipboard text, `hds.clipboard.read_clipboard`) with their sidecar records `side`. Each
        connector and cable keeps its name when the name is free, else it gets the next free
        name with the same letters (J3 -> J7); the wires and the sidecar records follow the new
        names. Returns the new connector names, then the new cable names, in the order of
        `clip`. All or nothing: when WireViz refuses the result, a `DocError` and the document
        does not change."""
        # free also in other case: no J1 pasted beside j1 (HF8-10)
        taken = {str(k).casefold() for k in (*self.connectors, *self.cables)}
        rename: dict[str, str] = {}
        for old in [*clip["connectors"], *clip["cables"]]:
            new = old
            if new.casefold() in taken:
                prefix = re.sub(r"\d+$", "", old)
                n = 1
                while f"{prefix}{n}".casefold() in taken:
                    n += 1
                new = f"{prefix}{n}"
            taken.add(new.casefold())
            rename[old] = new

        def edit() -> list[str]:
            for cid, attrs in clip["connectors"].items():
                self.connectors[rename[cid]] = attrs
            for cab, attrs in clip["cables"].items():
                self.cables[rename[cab]] = attrs
            for entry in clip["connections"]:
                self.data["connections"].append(
                    [
                        {rename.get(k, k): v for k, v in x.items()} if isinstance(x, dict) else x
                        for x in entry
                    ]
                )
            for cid, rec in side.connectors.items():
                self.meta.connectors[rename[cid]] = rec
            for cid, pins in side.pins.items():
                self.meta.pins[rename[cid]] = pins
            for cab, recs in side.wires.items():
                self.meta.wires[rename[cab]] = recs
            for owner, rows in side.accessories.items():
                self.meta.accessories[rename[owner]] = rows
            return list(rename.values())

        return self._all_or_nothing("The clipboard text cannot be pasted", edit)


_JOINT_IN = re.compile(r"^IN[1-9][0-9]*$")
_JOINT_OUT = re.compile(r"^OUT(?:[1-9][0-9]*)?$")


def _joint_number(pins: Sequence[str]) -> int:
    """The highest number of the pins IN<n> or OUT<n> (0 for none)."""
    return max((int(n) for p in pins if (n := p.lstrip("INOUT"))), default=0)


def _outputs(n: int) -> list[str]:
    """The output pins of a joint: `OUT` for one output (as before R96), else OUT1..OUT<n>."""
    return ["OUT"] if n == 1 else [f"OUT{k}" for k in range(1, n + 1)]


def _check_joint_counts(inputs: object, outputs: object) -> None:
    """Refuse counts of inputs and outputs that a joint cannot have (`JOINT_INPUTS`,
    `JOINT_OUTPUTS`, `JOINT_MIN_PINS`)."""
    for what, n, (low, high) in (
        ("inputs", inputs, JOINT_INPUTS),
        ("outputs", outputs, JOINT_OUTPUTS),
    ):
        if isinstance(n, bool) or not isinstance(n, int) or not low <= n <= high:
            raise DocError(f"A solder joint has {low} to {high} {what}, not {n}.")
    assert isinstance(inputs, int) and isinstance(outputs, int)
    if inputs + outputs < JOINT_MIN_PINS:
        raise DocError(
            f"A solder joint has at least {JOINT_MIN_PINS} pins; one input and one output are "
            "a splice of two wires: use Insert > Add splice."
        )
