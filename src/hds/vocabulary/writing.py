# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The writing of `config/types.json`: its text (`dump_types`: the same types always give the
same text) and the JSON schema of the file (`types_json_schema`)."""

from __future__ import annotations

import json
from typing import Any

from hds.block_icons import FILE_PATTERN, SHIPPED_PICTURES
from hds.vocabulary.base import (
    ALONE_ON_BOX,
    CATEGORY,
    COLOUR_PATTERN,
    FIELD_KINDS,
    HARNESS_FIELDS,
    JOINT_PREFIX,
    JOINT_PREFIX_PATTERN,
    KIND_PATTERN,
    MAX_WIDTH,
    NAME_PATTERN,
    SHIELD,
    SHIELDS,
    SPLICE_PREFIX,
    WIREVIZ_COLOUR_PATTERN,
    Types,
    own_entries,
)


def dump_types(types: Types) -> str:
    """The text of `config/types.json` for `types` (the same types always give the same text)."""
    return json.dumps(own_entries(types), indent=2, ensure_ascii=False) + "\n"


def types_json_schema() -> dict[str, Any]:
    """The JSON Schema (draft 2020-12) of the optional `config/types.json`."""
    hidden = {"type": "boolean", "description": "true: not offered in the Workbench choices."}
    label = {"type": "string", "description": "The text a person reads (default: the key)."}
    colour = {"type": "string", "pattern": COLOUR_PATTERN}
    named = {
        "type": "object",
        "additionalProperties": False,
        "properties": {"name": label, "hidden": hidden},
    }
    kind = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "name": label,
            "hidden": hidden,
            ALONE_ON_BOX: {
                "type": "boolean",
                "description": "true: its harnesses take a box connector alone, so two of them "
                "on one box connector give box-connector-shared; default true for a model, "
                "false for another kind.",
            },
        },
    }
    field_props: dict[str, Any] = {
        "name": {"type": "string", "pattern": NAME_PATTERN},
        "unit": {"type": "string", "description": "The unit of the value (W, kg, ...)."},
        "kind": {"enum": list(FIELD_KINDS), "description": "text (default) or number."},
    }

    def fields_of(what: str, summed: str) -> dict[str, Any]:
        props = dict(field_props)
        props["sum"] = {
            "type": "boolean",
            "description": f"A number field added up {summed} in the outputs.",
        }
        return {
            "type": "array",
            "description": f"The own fields of its {what} (fields: in system.blocks.yaml); none "
            "is built in and no value is checked.",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["name"],
                "properties": props,
            },
        }

    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "Harness Design Studio config/types.json",
        "description": "The block types, models, interface types, harness kinds, pin "
        "terminations and pigtail colour codes of a project "
        "(added to the shipped ones, which an entry of the same key renames, recolours or hides).",
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "block_types": {
                "type": "object",
                "propertyNames": {"pattern": NAME_PATTERN},
                "additionalProperties": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "name": label,
                        "models": {
                            "type": "boolean",
                            "description": "true: its blocks have models (one harness per "
                            "common model); false: it serves every model.",
                        },
                        "fill": colour,
                        "stroke": colour,
                        "icon": {
                            "type": "string",
                            "description": "The picture of its blocks: a picture of the tool, "
                            "or the file name of an SVG picture in config/icons/.",
                            "anyOf": [
                                {"enum": list(SHIPPED_PICTURES)},
                                {"pattern": FILE_PATTERN},
                            ],
                        },
                        "fields": fields_of("blocks", "per subsystem"),
                        "hidden": hidden,
                    },
                },
            },
            "models": {
                "type": "object",
                "propertyNames": {"pattern": KIND_PATTERN},
                "additionalProperties": named,
            },
            "interface_types": {
                "type": "object",
                "propertyNames": {"pattern": NAME_PATTERN},
                "additionalProperties": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "name": label,
                        "colour": colour,
                        "width": {"type": "number", "exclusiveMinimum": 0, "maximum": MAX_WIDTH},
                        "dashes": {
                            "type": "array",
                            "items": {"type": "number", "exclusiveMinimum": 0, "maximum": 50},
                        },
                        "fields": fields_of("interfaces", "over the links of each block"),
                        "lines": {
                            "type": "array",
                            "description": "The lines that a link of the type must carry, as "
                            "the team names them (blocks verify: link-line-missing); none is "
                            "built in.",
                            "items": {"type": "string", "pattern": NAME_PATTERN},
                            "uniqueItems": True,
                        },
                        SHIELD: {
                            "enum": list(SHIELDS),
                            "description": "The shield that a link of the type must have: "
                            "overall (each cable of its wires has a shield) or pairs (each "
                            "twisted group of its wires runs in a shielded cable); the rule "
                            "interface-shield-missing. None is built in.",
                        },
                        CATEGORY: {
                            "type": "string",
                            "pattern": NAME_PATTERN,
                            "description": "The category of the links of the type, as "
                            "config/segregation.json category_pairs_to_separate names it (power, "
                            "signal): Propose harnesses keeps the categories apart by it. None "
                            "is built in.",
                        },
                        "hidden": hidden,
                    },
                },
            },
            "harness_kinds": {
                "type": "object",
                "propertyNames": {"pattern": KIND_PATTERN},
                "additionalProperties": kind,
            },
            JOINT_PREFIX: {
                "type": "string",
                "pattern": JOINT_PREFIX_PATTERN,
                "description": "The first letters of the name of a new solder joint (SJ gives "
                "SJ1, SJ2, ...; default S). The joints of a file keep their names.",
            },
            SPLICE_PREFIX: {
                "type": "string",
                "pattern": JOINT_PREFIX_PATTERN,
                "description": "The first letters of the name of a new splice (SP gives SP1, "
                "SP2, ...; default S). The splices of a file keep their names.",
            },
            HARNESS_FIELDS: {
                "type": "array",
                "description": "The own fields of the harnesses (harness.fields in the sidecar); "
                "none is built in and no value is checked.",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["name"],
                    "properties": {
                        **field_props,
                        "kinds": {
                            "type": "array",
                            "items": {"type": "string", "pattern": KIND_PATTERN},
                            "uniqueItems": True,
                            "description": "The harness kinds that have the field (none: every "
                            "kind).",
                        },
                    },
                },
            },
            "terminations": {
                "type": "object",
                "propertyNames": {"pattern": NAME_PATTERN},
                "additionalProperties": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "name": label,
                        "crimped": {
                            "type": "boolean",
                            "description": "true (the default): crimped, the plan shows the "
                            "crimp tool of the contact part; false: no crimp tool (as solder).",
                        },
                        "hidden": hidden,
                    },
                },
            },
            "colour_codes": {
                "type": "object",
                "description": "Pigtail colour codes (R94): the WireViz colour code of the lead "
                "of each pin, pin 1 first; a connector names its code in the sidecar "
                "(connectors.<c>.pigtail). The shipped MIL-STD-681 (Table I in order) and "
                "MIL-DTL-83513/3 (note 5: cavity number minus 1, repeating every 10) give pins "
                "1 to 100.",
                "propertyNames": {"pattern": NAME_PATTERN},
                "additionalProperties": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "name": label,
                        "colours": {
                            "type": "array",
                            "minItems": 1,
                            "description": "The WireViz colour code of each pin, pin 1 first "
                            "(WHBKBN: white with black and brown stripes).",
                            "items": {"type": "string", "pattern": WIREVIZ_COLOUR_PATTERN},
                        },
                        "source": {
                            "type": "string",
                            "description": "Where the list comes from (a standard, a data sheet).",
                        },
                        "hidden": hidden,
                    },
                },
            },
        },
    }
