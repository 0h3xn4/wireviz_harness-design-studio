# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The records of the sidecar, one per object of the harness: the harness (`HarnessMeta`), a
connector (`ConnectorMeta`, with `PART_FIELDS` and `ICD_FIELDS`), a pin (`PinMeta`), a wire
(`WireMeta`) and an accessory (`AccessoryMeta`), each read strictly from its mapping."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, fields
from typing import Any, ClassVar

from hds.meta.base import (
    DIRECTIONS,
    LENGTH_TO,
    PLAN_SIDES,
    FieldValues,
    LibrarySections,
    MetaError,
    _bool,
    _choice,
    _date,
    _field_values,
    _harness_name,
    _ids,
    _int,
    _interface,
    _kind_name,
    _lead_length,
    _name,
    _num,
    _pigtail,
    _pin_order,
    _plain,
    _reqs,
    _rows,
    _sections,
    _sha256,
    _short_hash,
    _size,
    _termination,
    _text,
)
from hds.newer_files import newer
from hds.pin_rows import RowLayout


class _Record:
    """A flat record of optional typed fields, read strictly from a mapping."""

    CHECKS: ClassVar[dict[str, Any]] = {}

    @classmethod
    def read(cls, path: str, raw: object) -> Any:
        if raw is None:
            raw = {}
        if not isinstance(raw, Mapping):
            raise MetaError(f"{path}: give a mapping of fields.")
        unknown = sorted(str(k) for k in set(raw) - set(cls.CHECKS))
        if unknown:
            raise MetaError(
                newer(
                    f"{path}.{unknown[0]}: unknown field {unknown[0]!r}; the fields are "
                    f"{', '.join(cls.CHECKS)}."
                )
            )
        # a key with no value (null) is "not given": the field keeps its default
        values = {k: cls.CHECKS[k](f"{path}.{k}", v) for k, v in raw.items() if v is not None}
        return cls(**values)

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for f in fields(self):  # type: ignore[arg-type]
            v = getattr(self, f.name)
            if isinstance(v, RowLayout):
                out[f.name] = v.text
            elif isinstance(v, tuple):
                if v:
                    out[f.name] = list(v)
            elif v is not None:
                out[f.name] = int(v) if isinstance(v, float) and v.is_integer() else v
        return out


@dataclass(frozen=True)
class HarnessMeta(_Record):
    """The data of the harness itself."""

    label: str | None = None  # the label printed on the harness (sheet Labels of the plan)
    # FM, EM, QM, Flatsat, TVAC (`KINDS`) or a kind of the project (`config/types.json`): shown
    # in the plan; it selects the config files of the kind
    kind: str | None = None
    # the interfaces of the block diagram of the project (`system.blocks.yaml`, by id) that this
    # harness implements: the explicit tie that `blocks verify` and the rule interface-tie check
    implements: tuple[str, ...] = ()
    # the requirement IDs that the harness as a whole serves (the trace matrix, roadmap R20)
    reqs: tuple[str, ...] | None = None
    # the own fields of the harness (roadmap R74): (field name, value), in the order of the file
    fields: FieldValues = ()

    CHECKS: ClassVar[dict[str, Any]] = {
        "label": _text,
        "kind": _kind_name,
        "implements": _ids,
        "reqs": _reqs,
        "fields": _field_values,
    }

    def to_dict(self) -> dict[str, Any]:
        out = super().to_dict()
        out.pop("fields", None)
        if self.fields:
            out["fields"] = {k: _plain(v) if isinstance(v, float) else v for k, v in self.fields}
        return out


@dataclass(frozen=True)
class ConnectorMeta(_Record):
    mates_device: str | None = None
    # An inline (or bulkhead, separation) connector: the harness of the same folder, by its file
    # name without `.yml`, whose connector `mates_connector` this one plugs into (roadmap R31).
    # The project views follow a pin through it to the next harness (`hds.inline`). A connector
    # mates a device or a harness, not both.
    mates_harness: str | None = None
    mates_connector: str | None = None
    # The name of the interface of the connector (a device), or the names of several (decision
    # D4 of the harness proposer: the PCDU's J2 feeds both the OBC and the TRX), in the order
    # given. `interface_names` gives them as a tuple, `interface_text` as one text.
    interface: str | tuple[str, ...] | None = None
    icd_doc: str | None = None
    icd_version: str | None = None
    icd_link: str | None = None
    # Where the CON sheet of the plan was copied from (another harness plan, as text) and the
    # day of its last update (roadmap R103: the header of the team template). Only a person
    # types them; the plan shows `to fill in` without them.
    icd_copied_from: str | None = None
    icd_updated: str | None = None
    # The CON sheet as the ICD of the device gives it (R104 TPL-23), all optional: the pins in
    # the order of the ICD pin table (the CON sheet and the near block of the harness sheet list
    # them so, the pins it leaves out after them; without it the pin order of the harness), and a
    # note of the team beside the Connector ID (C2), such as why a default connector ID is used.
    icd_order: tuple[str, ...] | None = None
    icd_note: str | None = None
    # The connector of the device itself (the box side, which the harness connector plugs into):
    # its type and its gender, in the words of the team (no fixed list). A library device entry
    # gives them; the CON sheets of the harness plan show them.
    box_type: str | None = None
    box_gender: str | None = None
    # The Connector Name/Part Number of the CON sheet (B9) as the ICD writes it, such as the MPN
    # of the box connector (R104 TPL-23); without it B9 joins type, pin count and gender.
    box_name: str | None = None
    depth_mm: float | None = None
    length_to: str | None = None
    part_id: str | None = None
    max_mating_cycles: int | None = None
    manufacturer: str | None = None
    label: str | None = None
    rows: RowLayout | None = None
    # The check of the connector against its ICD: who, when, and the hash of what was checked
    # (`hds.drc.connector_hash`). Only a person writes these; no tool sets them.
    checked_by: str | None = None
    checked_on: str | None = None
    checked_sha256: str | None = None
    # true: a joint (a solder joint of inputs and outputs). All its pins are one
    # electrical node for the rules, the nets and the plan, as the one pin of a splice.
    joint: bool | None = None
    # The connector library entry that the connector came from (`NAME` or `NAME:ITEM`): an add
    # from the library writes it, and the rule library-drift compares the two.
    library: str | None = None
    # A short hash (16 hexadecimal characters) of the library entry as it was when the connector
    # was added or last updated from it (`hds.drc.library_rules.side_hash`). The rule
    # library-drift then tells "the library changed" from "changed here" (5.3 REQ-LIB-07). Only
    # the add and the update write it; a sidecar without it works as before.
    library_hash: str | None = None
    # The short hash (8 hexadecimal characters) of each section of the library entry as it was at
    # the add or the last update (roadmap R147, `hds.drc.library_rules.section_hashes`): the
    # part, the interface fields, the pin names and each pin with a label or pin data. With it,
    # each line of a library drift says which side changed it, and the update can take the
    # library's lines and keep the harness's own. Only the add and the update write it; a
    # sidecar with `library_hash` alone works as before.
    library_sections: LibrarySections = ()
    # the requirement IDs that the connector serves (the trace matrix, roadmap R20)
    reqs: tuple[str, ...] | None = None
    # The pigtail colour code of a connector with a factory pigtail (roadmap R94): the name of a
    # code of `config/types.json` `colour_codes` (the shipped `MIL-STD-681`). A wire on its pin
    # n gets the colour n of the code (`hds.pigtail`); the rule pigtail-colour warns about another.
    pigtail: str | None = None
    # true: the factory leads of the pigtail are spliced to the harness wires (R104 TPL-04). The
    # harness wire then has the colour the team gives it (colours.json, rule wire-colour); the
    # plan prints the lead colour of each pin of the code next to it, and the rule
    # pigtail-colour and Apply pigtail colours leave the wire colour at this end alone.
    pigtail_splice: bool | None = None
    # The length that the bench cuts the factory leads of the pigtail to, as typed with its unit
    # (`150 mm`, `18 in`; roadmap R111). Only a person types it; nothing is worked out from it.
    # The plan prints it next to each lead colour and in the pigtail table of the Notes sheet; a
    # connector with spliced leads (pigtail_splice) and no length reads `to fill in` there.
    pigtail_length: str | None = None
    # The end of the harness (`near` or `far`) that the person puts this connector on in the
    # 5.3 harness sheet of the plan and in the connection overview (`hds.harness_sides`); without
    # it the wiring decides (the inputs and the outputs of each solder joint).
    plan_side: str | None = None

    CHECKS: ClassVar[dict[str, Any]] = {
        "mates_device": _text,
        "mates_harness": _harness_name,
        "mates_connector": _text,
        "interface": _interface,
        "icd_doc": _text,
        "icd_version": _text,
        "icd_link": _text,
        "icd_copied_from": _text,
        "icd_updated": _date,
        "icd_order": _pin_order,
        "icd_note": _text,
        "box_type": _text,
        "box_gender": _text,
        "box_name": _text,
        "depth_mm": _size,
        "length_to": _choice(LENGTH_TO),
        "part_id": _text,
        "max_mating_cycles": _int,
        "manufacturer": _text,
        "label": _text,
        "rows": _rows,
        "checked_by": _text,
        "checked_on": _date,
        "checked_sha256": _sha256,
        "joint": _bool,
        "library": _name,
        "library_hash": _short_hash,
        "library_sections": _sections,
        "reqs": _reqs,
        "pigtail": _pigtail,  # a name of config/types.json, checked as one
        "pigtail_splice": _bool,
        "pigtail_length": _lead_length,
        "plan_side": _choice(PLAN_SIDES),
    }

    @classmethod
    def read(cls, path: str, raw: object) -> Any:
        rec = super().read(path, raw)
        if rec.mates_device is not None and rec.mates_harness is not None:
            raise MetaError(
                f"{path}: give mates_device (the connector plugs into a device) or mates_harness "
                "(it plugs into a connector of another harness), not both."
            )
        return rec

    def to_dict(self) -> dict[str, Any]:
        out = super().to_dict()
        out.pop("library_sections", None)
        if self.library_sections:
            at = list(out).index("library_hash") + 1 if "library_hash" in out else len(out)
            items = list(out.items())
            items.insert(at, ("library_sections", dict(self.library_sections)))
            out = dict(items)
        return out

    def sections(self) -> dict[str, str] | None:
        """The hashes of `library_sections` by section name; None when the sidecar has none."""
        return dict(self.library_sections) or None


# The sidecar fields of a connector that describe the part, not its place in one harness: a save
# to the library keeps them, and library-drift compares them with the library entry.
PART_FIELDS = (
    "part_id",
    "manufacturer",
    "depth_mm",
    "length_to",
    "max_mating_cycles",
    "rows",
    "pigtail",
)
# The fields of the interface and of the box side that a library entry (a device) may give: an
# add copies them, and library-drift compares each one that the entry gives.
ICD_FIELDS = ("interface", "icd_doc", "icd_version", "icd_link", "box_type", "box_gender")


@dataclass(frozen=True)
class PinMeta(_Record):
    direction: str | None = None
    level: str | None = None
    current_a: float | None = None
    role: str | None = None
    termination: str | None = None
    contact_part: str | None = None
    function: str | None = None
    description: str | None = None
    # true: several wires on this pin by design (rule pin-shared leaves the pin out)
    shared: bool | None = None
    notes: str | None = None  # free notes on the pin, in words

    CHECKS: ClassVar[dict[str, Any]] = {
        "direction": _choice(DIRECTIONS),
        "level": _text,
        "current_a": _num,
        "role": _text,
        "termination": _termination,
        "contact_part": _text,
        "function": _text,
        "description": _text,
        "shared": _bool,
        "notes": _text,
    }


@dataclass(frozen=True)
class WireMeta(_Record):
    part_id: str | None = None
    strip_a_mm: float | None = None
    strip_b_mm: float | None = None
    shield_end_a: str | None = None
    shield_end_b: str | None = None
    shield_pin_a: str | None = None
    shield_pin_b: str | None = None
    twisted_group: str | None = None
    label: str | None = None
    note: str | None = None
    emc_class: str | None = None  # the EMC class of the wire (rule emc-mixed); optional
    # the requirement IDs that the wire serves (the trace matrix, roadmap R20)
    reqs: tuple[str, ...] | None = None

    CHECKS: ClassVar[dict[str, Any]] = {
        "part_id": _text,
        "strip_a_mm": _size,
        "strip_b_mm": _size,
        "shield_end_a": _text,
        "shield_end_b": _text,
        "shield_pin_a": _text,
        "shield_pin_b": _text,
        "twisted_group": _text,
        "label": _text,
        "note": _text,
        "emc_class": _name,
        "reqs": _reqs,
    }


@dataclass(frozen=True)
class AccessoryMeta(_Record):
    """The sidecar data of one accessory (a WireViz `additional_component` of a connector or a
    cable), keyed by its owner and its row (1, 2, ... in the order of the `.yml`, as the
    Inspector's accessories table shows it; roadmap R146)."""

    part_id: str | None = None  # the part in config/parts.json: its mass counts in the budget

    CHECKS: ClassVar[dict[str, Any]] = {"part_id": _text}
