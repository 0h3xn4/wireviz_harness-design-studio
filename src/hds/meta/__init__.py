# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The optional sidecar `<harness>.meta.yaml`: engineering data that WireViz does not hold.

The schema is strict: an unknown key or a value of the wrong kind is an error with its path.
Every field is optional. A missing value is never replaced by a default; the rules list it as
`not checked`, and the harness plan writes `to fill in`.

    harness: {label: "W001 EXAMPLE", kind: FM, implements: [IF-1, IF-3], reqs: [REQ-HAR-001],
              fields: {Serial number: "SN-0042", Mass measured: 412.5}}
    connectors:
      J1: {mates_device: OBC, mates_connector: J5, interface: UART1, icd_doc: ICD-001,
           icd_version: "2",
           icd_link: "ICD-001.pdf", depth_mm: 12.5, length_to: rear, part_id: CONN-001,
           max_mating_cycles: 50, manufacturer: "EXAMPLE", label: "J1 OBC", rows: "1:11 / 12:21",
           checked_by: "EXAMPLE", checked_on: 2026-12-31, checked_sha256: "<64 hex>",
           library: "D38999_26", library_hash: "<16 hex>", reqs: [REQ-PWR-010],
           library_sections: {part: "<8 hex>", fields: "<8 hex>", pins: "<8 hex>",
                              pin 1: "<8 hex>"}}   # R147, written by the add
      S1: {joint: true}
      J7: {pigtail: MIL-STD-681}   # a connector with a factory pigtail (R94, hds.pigtail)
      J8: {pigtail: MIL-STD-681, pigtail_splice: true,   # its leads spliced to the harness wires
           pigtail_length: 150 mm}   # the leads cut to this length at the bench (R111)
      P5: {mates_harness: W011, mates_connector: J5}   # an inline connector to W011.yml
    pins:
      J1:
        "1": {direction: out, level: 28V, current_a: 1.5, role: power, termination: crimp,
              contact_part: C-01, function: "Main power", description: "EXAMPLE",
              shared: true, notes: "EXAMPLE"}
    wires:
      W1:
        "1": {part_id: WIRE-001, strip_a_mm: 5, strip_b_mm: 5, shield_end_a: grounded,
              shield_end_b: floating, shield_pin_a: "4", shield_pin_b: null,
              twisted_group: TP1, label: "W1-1", note: "", emc_class: EXAMPLE-A,
              reqs: [REQ-EMC-020, REQ-PWR-010]}
    accessories:   # the WireViz additional_components of a connector or cable, by row (R146)
      J1:
        "1": {part_id: BACKSHELL-001}
    waivers:
      - {rule_id: wire-direction, target: "W1:1", reason: "Bench test only"}
    changes:   # the change register of the harness (roadmap R110), the oldest first
      - {version: SV001, date: 2026-12-19, by: "EXAMPLE", text: "First issue", revision: A,
         sheets: all}
    layout:
      J1: {x: 0, y: 0}

The package (roadmap R160) is a chain of modules, each built only on the ones before it: `base`
(the words, `MetaError`, the readers of a single value, the schema of a value), `records` (the
harness, a connector, a pin, a wire, an accessory), `changes` (the waivers and the change
register), `document` (`Meta`, its text) and `loading` (the strict YAML reading, the sidecar of a
harness, the check of its keys). It re-exports every public name of its modules; code outside
imports only the package."""

from __future__ import annotations

from hds.meta.base import (
    DIRECTIONS,
    INTERFACE_ID,
    KIND_NAMES,
    KINDS,
    LEAD_UNITS,
    LENGTH_TO,
    PLAN_SIDES,
    QUOTE_HINT,
    REQ_ID_PATTERN,
    SECTION_NAME,
    TERMINATIONS,
    TEXT_OR_NUMBER,
    FieldValue,
    FieldValues,
    LibrarySections,
    MetaError,
    field_schema,
    field_value,
    interface_names,
    interface_text,
    interface_value,
    lead_length,
    with_field_value,
)
from hds.meta.changes import (
    Change,
    Waiver,
    read_changes,
    version_number,
)
from hds.meta.document import (
    ROW_KEY,
    TOP_KEYS,
    Meta,
    Point,
    dump_meta,
    meta_path_for,
)
from hds.meta.loading import (
    StrictLoader,
    check_keys,
    load_meta,
    load_yaml,
    locate,
    located,
    meta_from_text,
    read_utf8,
    safe_load,
    yaml_error,
)
from hds.meta.records import (
    ICD_FIELDS,
    PART_FIELDS,
    AccessoryMeta,
    ConnectorMeta,
    HarnessMeta,
    PinMeta,
    WireMeta,
)

__all__ = [
    "AccessoryMeta",
    "Change",
    "ConnectorMeta",
    "DIRECTIONS",
    "FieldValue",
    "FieldValues",
    "HarnessMeta",
    "ICD_FIELDS",
    "INTERFACE_ID",
    "KINDS",
    "KIND_NAMES",
    "LEAD_UNITS",
    "LENGTH_TO",
    "LibrarySections",
    "Meta",
    "MetaError",
    "PART_FIELDS",
    "PLAN_SIDES",
    "PinMeta",
    "Point",
    "QUOTE_HINT",
    "REQ_ID_PATTERN",
    "ROW_KEY",
    "SECTION_NAME",
    "StrictLoader",
    "TERMINATIONS",
    "TEXT_OR_NUMBER",
    "TOP_KEYS",
    "Waiver",
    "WireMeta",
    "check_keys",
    "dump_meta",
    "field_schema",
    "field_value",
    "interface_names",
    "interface_text",
    "interface_value",
    "lead_length",
    "load_meta",
    "load_yaml",
    "safe_load",
    "locate",
    "located",
    "meta_from_text",
    "meta_path_for",
    "read_changes",
    "read_utf8",
    "version_number",
    "with_field_value",
    "yaml_error",
]
