# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The fields of the Inspector (`hds.gui.inspector`) and what an edit of one does: the field of
each key (`Field`, its choices, number or list), the fields of a connector, pin, wire, cable,
splice and the harness with their tips, and the writes of a value into the sidecar
(`set_connector_meta`, `set_harness_meta`, `set_pin_meta`) or the `.yml` (`_EDITS`, by kind of
selection). No widget: the pin table and the Workbench windows use them too (roadmap R132)."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, fields
from typing import Any

from hds.gui import metadata
from hds.gui import strings as S
from hds.gui.commands import length_entry
from hds.meta import (
    DIRECTIONS,
    KIND_NAMES,
    KINDS,
    LENGTH_TO,
    PLAN_SIDES,
    TERMINATIONS,
    ConnectorMeta,
    HarnessMeta,
    PinMeta,
    WireMeta,
    interface_names,
)
from hds.yaml_writer import SHIELD_FIELDS, SHIELD_PART, DocError, HarnessDoc, check_colour

CHOICES: dict[str, tuple[str, ...]] = {
    "direction": DIRECTIONS,
    "termination": TERMINATIONS,
    "length_to": LENGTH_TO,
    "plan_side": PLAN_SIDES,
}
LABELS = S.FIELD_LABELS
MIXED = S.MIXED
AUTO = S.AUTO
YES_NO = (S.YES, S.NO)
TRUE_WORDS = ("true", "yes")
FALSE_WORDS = ("false", "no")
#: The item data of the last entry of the Termination and Harness kind lists: "Add… (Types of
#: the project)" opens the Types window at that list (REC-17); it is no value.
ADD_TYPE = "\x00add-type"
#: The section of the Types window that each such list comes from.
TYPE_SECTIONS = {
    "termination": "terminations",
    "splice_termination": "terminations",
    "harness_kind": "harness_kinds",
}
#: The text of each harness kind in its choice box.
KIND_TEXTS = {k: S.KIND_ITEM.format(kind=k, name=KIND_NAMES[k]) for k in KINDS}


def label_of(key: str) -> str:
    return LABELS.get(key, key.replace("_", " ").capitalize())


@dataclass(frozen=True)
class Field:
    key: str
    choices: tuple[str, ...] | None = None
    number: type | None = None  # float or int: the text is read as a number
    texts: dict[str, str] | None = None  # the text shown for a choice (default: the choice)
    empty: str = S.NOT_GIVEN  # the text of the empty choice (AUD-61: never an empty box)
    boolean: bool = False  # true or false: a check box (the text "true" or "false" in a table)
    listed: bool = False  # a list of texts (the requirement IDs `reqs`), typed as "A, B"

    def value(self, text: str) -> Any:
        """The value of the text typed; None for an empty field."""
        text = text.strip()
        if not text:
            return None
        if self.listed:  # "REQ-1, REQ-2" -> ["REQ-1", "REQ-2"]
            return [t.strip() for t in text.split(",") if t.strip()] or None
        if self.boolean:
            word = text.casefold()
            if word in TRUE_WORDS or word in FALSE_WORDS:
                return word in TRUE_WORDS
            raise DocError(S.NOT_TRUE_FALSE.format(label=label_of(self.key), text=text))
        if self.number is not None:
            try:
                return self.number(text)
            except ValueError:
                kind = S.A_WHOLE_NUMBER if self.number is int else S.A_NUMBER
                raise DocError(
                    S.NOT_A_NUMBER.format(label=label_of(self.key), text=text, kind=kind)
                ) from None
        return text


def split_name_note(old: object, new: object) -> str:
    """When a typed interface splits a name that held a comma into several names (commas
    separate the names of a connector, decision D4): what happened, in words; "" otherwise
    (PRW-15)."""
    was = interface_names(_names_value(old))
    now = interface_names(_names_value(new))
    for name in was:
        if "," in name and name not in now:
            parts = [t.strip() for t in name.split(",") if t.strip()]
            return S.INTERFACE_NAME_SPLIT.format(name=name, n=len(parts), names="; ".join(parts))
    return ""


def became_list(old: object, new: object) -> bool:
    """Whether a connector that held at most one interface name holds several now (UPG-11): a
    file that HDS 6.40 and older refuse."""
    return len(interface_names(_names_value(new))) > 1 >= len(interface_names(_names_value(old)))


def _names_value(value: object) -> str | tuple[str, ...] | None:
    if isinstance(value, list | tuple):
        return tuple(str(v) for v in value)
    return None if value is None else str(value)


def _meta_fields(cls: type) -> list[Field]:
    out = []
    for f in fields(cls):
        kind = str(f.type)
        number: type | None = (
            int if kind.startswith("int") else (float if kind.startswith("float") else None)
        )
        out.append(
            Field(
                f.name,
                CHOICES.get(f.name),
                number,
                boolean=kind.startswith("bool"),
                # several interface names of a connector (decision D4) are typed as "A, B" too
                listed=kind.startswith("tuple") or f.name == "interface",
            )
        )
    return out


# `joint` is not a field: "Add solder joint…" and "Treat as solder joint" (the menu of a block)
# set it, and a joint shows the termination field of a splice
# The WireViz part fields of a connector and of a cable (the drawing and the BOM): field key ->
# WireViz key. The sidecar has its own `manufacturer` and `part_id` (G1: an example is made in
# the Workbench, every field of it).
# `supplier` and `spn` are the supplier and its part number (REC-12, the fields the cable maker
# reads).
PART_KEYS = {
    "bom_pn": "pn",
    "bom_manufacturer": "manufacturer",
    "bom_mpn": "mpn",
    "bom_supplier": "supplier",
    "bom_spn": "spn",
}
# The other WireViz fields of a connector or a cable that the Inspector edits (REC-12): field key
# -> WireViz key. `color` is the colour of the connector body or the cable jacket that WireViz
# draws beside the name; `notes` of a cable are drawn below it.
BODY_KEYS = {"body_colour": "color"}
CABLE_TEXT_KEYS = {"cable_notes": "notes"}
CONNECTOR_FIELDS = [
    Field("id"),
    Field("type"),
    Field("subtype"),
    Field("pins", number=int),  # the pin count: a larger one adds pins (V645-B-01)
    *(Field(k) for k in PART_KEYS),
    *(Field(k) for k in BODY_KEYS),
    Field("connector_notes"),  # the WireViz `notes` of the connector
    *(f for f in _meta_fields(ConnectorMeta) if f.key not in ("joint", "library_sections")),
]
# the pin table in the panel shows all its rows: the panel scrolls, the table never scrolls inside
# it (a wheel over the table scrolled the table, not the panel, and showed one row: VIS4-26)
PIN_ROWS = 100_000
PIN_FIELDS = [Field("signal"), *_meta_fields(PinMeta)]
WIRE_FIELDS = [
    Field("cable"),
    Field("signal"),
    Field("colour"),
    Field("gauge"),
    Field("length"),
    *_meta_fields(WireMeta),
]
CABLE_FIELDS = [
    Field("cable_id"),  # its name (REC-11)
    Field("cable_type"),
    *(Field(k, listed=True) for k in PART_KEYS),  # a bundle: one value for each wire, "A, B"
    *(Field(k) for k in BODY_KEYS),
    *(Field(k) for k in CABLE_TEXT_KEYS),
    Field("shield", YES_NO),
    Field("shield_part_id"),  # the sidecar part of the shield itself (REC-10)
    *(Field(k) for k in SHIELD_FIELDS),
]
# The fields of a wire that belong to its whole cable (WireViz `gauge` and `length`).
CABLE_KEYS = ("gauge", "length")
# The fields of the harness itself: field key -> key of `HarnessMeta`.
HARNESS_KEYS = {
    "harness_label": "label",
    "harness_kind": "kind",
    "harness_implements": "implements",
    "harness_reqs": "reqs",
}
# The WireViz metadata of the harness: field key -> path in `metadata` (`hds.gui.metadata`).
METADATA_KEYS: dict[str, tuple[str, ...]] = {
    **{k: (k,) for k in metadata.TEXT_KEYS},
    "template_name": ("template", "name"),
    "template_sheetsize": ("template", "sheetsize"),
}
HARNESS_FIELDS = [
    Field("harness_label"),
    Field("harness_kind", KINDS, texts=KIND_TEXTS, empty=S.NOT_SET),
    Field("harness_implements"),
    Field("harness_reqs", listed=True),
    *(Field(k) for k in metadata.TEXT_KEYS),
    Field("template_name", metadata.templates()),
    Field("template_sheetsize", metadata.sheet_sizes()),
]
# The termination of a splice (the sidecar `termination` of its pin 1), after its subtype.
SPLICE_FIELD = Field(
    "splice_termination", TERMINATIONS, texts=dict(S.SPLICE_TERMINATIONS), empty=S.NOT_SET
)
# a splice or joint is no end of the harness: it has no Plan side; its pins are fixed (a
# splice) or changed with Add input and Add output (a joint), not with Pins
SPLICE_FIELDS = [
    *CONNECTOR_FIELDS[:3],
    SPLICE_FIELD,
    *(f for f in CONNECTOR_FIELDS[3:] if f.key not in ("plan_side", "pins")),
]
#: The columns of the accessories table: the headers of `ACCESSORY_COLUMN_KEYS`.
ACCESSORY_COLUMNS = S.ACCESSORY_COLUMNS
ACCESSORY_ROWS = 4  # the rows of the accessories table before it scrolls
FIELD_TIPS = {
    "template_name": S.TEMPLATE_TIP,
    "template_sheetsize": S.SHEETSIZE_TIP,
    "harness_kind": S.KIND_TIP,
    "harness_implements": S.IMPLEMENTS_TIP,
    "mates_harness": S.MATES_HARNESS_TIP,
    "splice_termination": S.SPLICE_TERMINATION_TIP,
    "shared": S.SHARED_TIP,
    "connector_notes": S.CONNECTOR_NOTES_TIP,
    **{k: S.BOM_PART_TIP for k in PART_KEYS},
    "body_colour": S.BODY_COLOUR_TIP,
    "cable_id": S.CABLE_ID_TIP,
    "cable_type": S.CABLE_TYPE_TIP,
    "cable_notes": S.CABLE_NOTES_TIP,
    "shield_part_id": S.SHIELD_PART_TIP,
    "reqs": S.REQS_TIP,
    "harness_reqs": S.REQS_TIP,
    "pigtail": S.PIGTAIL_TIP,
    "pigtail_splice": S.PIGTAIL_SPLICE_TIP,
    "pigtail_length": S.PIGTAIL_LENGTH_TIP,
    "plan_side": S.PLAN_SIDE_TIP,
    "pins": S.PIN_COUNT_TIP,
    "icd_order": S.ICD_ORDER_TIP,
    "icd_note": S.ICD_NOTE_TIP,
    "box_name": S.BOX_NAME_TIP,
    "interface": S.INTERFACE_FIELD_TIP,
}


def _record(cls: Any, path: str, old: Any, key: str, value: Any) -> Any:
    raw = old.to_dict()
    if value is None:
        raw.pop(key, None)
    else:
        raw[key] = value
    return cls.read(path, raw)


# the place of a value in the sidecar file in front of a `MetaError` (`connectors.J1.rows: `,
# `wires.W1.2.strip_b_mm: `, `harness.kind: `): no word for people in the Inspector (HF7-18)
_META_PATH = re.compile(r"^(?:harness|connectors|pins|wires)(?:\.[^:]+)?: ")


def without_path(message: str) -> str:
    """`message` of a `MetaError` without the sidecar path in front (`connectors.J1.rows: give
    …` becomes `give …`); another message stays as it is."""
    return _META_PATH.sub("", message, count=1)


def set_connector_meta(doc: HarnessDoc, cid: str, key: str, value: Any) -> None:
    if cid not in doc.connectors:
        raise DocError(S.NO_CONNECTOR.format(cid=cid))
    rec = _record(ConnectorMeta, f"connectors.{cid}", doc.meta.connector(cid), key, value)
    missing = rec.rows.missing(doc.pins(cid)) if rec.rows is not None else []
    if missing:
        raise DocError(S.PIN_ROWS_NO_PIN.format(cid=cid, pin=missing[0]))
    unknown = [p for p in rec.icd_order or () if p not in doc.pins(cid)]
    if key == "icd_order" and unknown:  # R104 TPL-23: a typing error shows at once
        raise DocError(S.ICD_ORDER_NO_PIN.format(cid=cid, pin=unknown[0]))
    if rec.to_dict():
        doc.meta.connectors[cid] = rec
    else:
        doc.meta.connectors.pop(cid, None)


def set_harness_meta(doc: HarnessDoc, key: str, value: Any) -> None:
    """Set one sidecar field of the harness (`harness.<key>`); None removes it. `implements`
    also takes a text of ids separated by commas or spaces."""
    if key == "implements" and isinstance(value, str):
        value = [v for v in re.split(r"[,;\s]+", value) if v] or None
    doc.meta.harness = _record(HarnessMeta, "harness", doc.meta.harness, key, value)


def implements_text(ids: Any) -> str | None:
    """The ids of `harness.implements` as the field shows them: `IF-1, IF-3`."""
    return ", ".join(ids) if ids else None


def set_pin_meta(doc: HarnessDoc, cid: str, pin: str, key: str, value: Any) -> None:
    if cid not in doc.connectors or pin not in doc.pins(cid):
        raise DocError(S.NO_PIN.format(cid=cid, pin=pin))
    rec = _record(PinMeta, f"pins.{cid}.{pin}", doc.meta.pin(cid, pin), key, value)
    pins = doc.meta.pins.setdefault(cid, {})
    if rec.to_dict():
        pins[pin] = rec
    else:
        pins.pop(pin, None)
        if not pins:
            doc.meta.pins.pop(cid, None)


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list | tuple):  # the requirement IDs: "REQ-1, REQ-2"
        return ", ".join(str(v) for v in value)
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _edit_conn(doc: HarnessDoc, t: tuple[str, ...], key: str, value: Any) -> None:
    cid = t[1]
    if key == "id":
        if value is None:
            raise DocError(S.NAME_THE_CONNECTOR)
        doc.rename_connector(cid, value)
    elif key in ("type", "subtype"):
        doc.set_connector(cid, **{key: value})
    elif key == "pins":
        set_pin_count(doc, cid, value)
    elif key in PART_KEYS:
        doc.set_connector(cid, **{PART_KEYS[key]: value})
    elif key in BODY_KEYS:
        doc.set_connector(cid, **{BODY_KEYS[key]: _colour(value)})
    elif key == "connector_notes":
        doc.set_connector_notes(cid, value)
    elif key == "splice_termination":
        doc.set_splice_termination(cid, value)
    else:
        set_connector_meta(doc, cid, key, value)


def set_pin_count(doc: HarnessDoc, cid: str, count: int | None) -> int:
    """Give `cid` `count` pins: the pins missing are added at the end, with the next free
    numbers, as "+ pin" adds them (V645-B-01); the count of pins added. A smaller count is
    refused: a pin is removed with Delete, which asks about its wires."""
    have = len(doc.pins(cid))
    if count is None:
        raise DocError(S.PIN_COUNT_EMPTY)
    if count < have:
        raise DocError(S.PIN_COUNT_FEWER.format(cid=cid, n=have))
    for _ in range(count - have):
        doc.add_pin(cid)
    return count - have


def _edit_pin(doc: HarnessDoc, t: tuple[str, ...], key: str, value: Any) -> None:
    _, cid, pin = t
    if key == "signal":
        doc.set_signal(cid, pin, value)
    else:
        set_pin_meta(doc, cid, pin, key, value)


def _edit_wire(doc: HarnessDoc, t: tuple[str, ...], key: str, value: Any) -> None:
    if key == "length":
        value = length_entry(doc, t[1], value)
    doc.set_wire(t[1], int(t[2]), **{key: value})


def _colour(value: Any) -> str | None:
    """A typed colour of a connector body or a cable jacket as WireViz reads it (`bk` -> `BK`);
    `DocError` for a text that is no colour code."""
    return None if value is None else check_colour(str(value))


def _edit_cable(doc: HarnessDoc, t: tuple[str, ...], key: str, value: Any) -> None:
    if key == "cable_id":
        if value is None:
            raise DocError(S.NAME_THE_CABLE)
        doc.rename_cable(t[1], value)
    elif key in BODY_KEYS:
        doc.set_cable(t[1], **{BODY_KEYS[key]: _colour(value)})
    elif key in CABLE_TEXT_KEYS:
        doc.set_cable(t[1], **{CABLE_TEXT_KEYS[key]: value})
    elif key == "shield_part_id":
        doc.set_shield_meta(t[1], SHIELD_PART, value)
    elif key == "shield":
        doc.set_shield(t[1], value == S.YES)
    elif key == "cable_type":
        doc.set_cable(t[1], type=value)
    elif key in PART_KEYS:  # one value, or one for each wire of a bundle
        if isinstance(value, list | tuple) and len(value) == 1:
            value = value[0]
        doc.set_cable(t[1], **{PART_KEYS[key]: value})
    else:
        doc.set_shield_meta(t[1], key, value)


def _edit_harness(doc: HarnessDoc, t: tuple[str, ...], key: str, value: Any) -> None:
    if key == "company":  # the text; the logo tags stay (VIS6-16)
        metadata.set_company(doc, value)
    elif key in METADATA_KEYS:
        metadata.set_value(doc, METADATA_KEYS[key], value)
    else:
        set_harness_meta(doc, HARNESS_KEYS[key], value)


_EDITS: dict[str, Callable[[HarnessDoc, tuple[str, ...], str, Any], None]] = {
    "harness": _edit_harness,
    "conn": _edit_conn,
    "pin": _edit_pin,
    "wire": _edit_wire,
    "cable": _edit_cable,
}
