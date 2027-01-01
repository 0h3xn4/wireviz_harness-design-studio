# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The JSON Schemas (draft 2020-12) of the sidecar, of each config file and of the block diagram
`system.blocks.yaml` of a project, for an editor, and of the JSON of the interfaces between the
devices of a project (`wires --project DIR --format json`).

They are made from the code that reads the files: the field checks of `hds.meta`, the keys and
value checks of `hds.config`, the part fields of `hds.drc.parts` and the keys of `hds.blocks`.
So they cannot drift from it. `write_schemas` writes them with a settings fragment for VS Code
(`yaml.schemas`, `json.schemas`) that names them by relative paths. Nothing is downloaded:
`$schema` is the identifier of the draft, and no tool fetches it."""

from __future__ import annotations

import dataclasses
import json
import os
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from hds import blocks, config, meta
from hds.config import RATING_KEYS
from hds.drc.parts import FIELDS
from hds.files import atomic_write
from hds.vocabulary import KIND_PATTERN, NAME_PATTERN, TYPES_FILE, types_json_schema

META_FILE = "hds-meta.schema.json"
BLOCKS_FILE = "hds-blocks.schema.json"  # the block diagram `system.blocks.yaml` (`hds.blocks`)
# The JSON of the interfaces between the devices of a project (`wires --project DIR --format json`,
# `hds.interfaces`): its format name, its version and the file of its schema.
INTERFACES_FORMAT = "hds-interfaces"
INTERFACES_VERSION = 1
INTERFACES_FILE = "hds-interfaces.schema.json"
SETTINGS_FILE = "vscode-settings.json"
META_GLOB = "*.meta.yaml"
NULL: dict[str, Any] = {"type": "null"}


# The optional config/library.json (the connector library folder): not one of CONFIG_FILES.
LIBRARY = config.LIBRARY_FILE.removesuffix(".json")
TYPES = TYPES_FILE.removesuffix(".json")  # config/types.json (`hds.vocabulary`)
PROPOSAL = "proposal"  # config/proposal.json, the goals of the team (`hds.proposal`, D7)


def config_file(name: str) -> str:
    """The file name of the schema of `config/<name>.json`."""
    return f"hds-config-{name}.schema.json"


def _or_null(schema: dict[str, Any]) -> dict[str, Any]:
    return {"anyOf": [schema, NULL]}


def _record(cls: Any) -> dict[str, Any]:
    """A record of optional fields (`meta._Record`): each field may also be null."""
    return {
        "type": ["object", "null"],
        "properties": {k: _or_null(meta.field_schema(c)) for k, c in cls.CHECKS.items()},
        "additionalProperties": False,
    }


def _table(of: dict[str, Any]) -> dict[str, Any]:
    return {"type": ["object", "null"], "additionalProperties": of}


def meta_schema() -> dict[str, Any]:
    """The schema of the sidecar `<harness>.meta.yaml` (`hds.meta.Meta`)."""
    text = {**meta.TEXT_OR_NUMBER, "pattern": r"\S"}
    waiver = {
        "type": "object",
        "properties": {
            f.name: meta.field_schema(meta.Waiver.CHECKS[f.name])
            if f.name in meta.Waiver.CHECKS
            else text
            for f in dataclasses.fields(meta.Waiver)
        },
        "required": list(meta.Waiver.REQUIRED),
        "additionalProperties": False,
    }
    change = {
        "type": "object",
        "properties": {
            f.name: meta.field_schema(meta.Change.CHECKS[f.name])
            for f in dataclasses.fields(meta.Change)
        },
        "required": list(meta.Change.REQUIRED),
        "additionalProperties": False,
    }
    point = {
        "type": "object",
        "properties": {f.name: {"type": "number"} for f in dataclasses.fields(meta.Point)},
        "required": [f.name for f in dataclasses.fields(meta.Point)],
        "additionalProperties": False,
    }
    props: dict[str, Any] = {
        "harness": _record(meta.HarnessMeta),
        "connectors": _table(_record(meta.ConnectorMeta)),
        "pins": _table(_table(_record(meta.PinMeta))),
        "wires": _table(_table(_record(meta.WireMeta))),
        "accessories": {
            **_table(
                {
                    "type": ["object", "null"],
                    "propertyNames": {"pattern": f"^{meta.ROW_KEY.pattern}$"},
                    "additionalProperties": _record(meta.AccessoryMeta),
                }
            ),
            "description": "The accessories (WireViz additional_components) of a connector or "
            "a cable, by its name and the row of the accessory (1 is the first in the .yml).",
        },
        "waivers": {"type": ["array", "null"], "items": waiver},
        "changes": {
            "type": ["array", "null"],
            "items": change,
            "description": "The change register of the harness, the oldest first; each version "
            "once.",
        },
        "layout": _table(point),
    }
    if list(props) != list(meta.TOP_KEYS):  # a new top key needs its schema here
        raise AssertionError(f"meta_schema: {sorted(set(meta.TOP_KEYS) ^ set(props))}")
    return {
        "$schema": config.SCHEMA_DIALECT,
        "title": "Harness Design Studio sidecar <harness>.meta.yaml",
        "type": ["object", "null"],
        "properties": props,
        "additionalProperties": False,
    }


def part_schema() -> dict[str, Any]:
    """One part of `parts.json`. The keys of a part are free (`docs/META_FORMAT.md`); the schema
    types the keys that the tools read."""
    props: dict[str, Any] = {key: {"type": "string"} for key in FIELDS}
    props["crimp_tool"] = _or_null(config.TEXT)
    props["unverified"] = {"type": "boolean"}
    props["generic"] = {"type": "boolean"}  # a default part of the materials list (R98)
    # the Cable / Type number of the part in the 5.3 harness sheet (R104 TPL-30)
    props[config.PLAN_NO_KEY] = {"type": "integer", "minimum": 1, "maximum": 10**6}
    for key in config.PART_MASS_KEYS:  # g per piece, g per metre (`hds.budget`)
        props[key] = {"anyOf": [{"type": "number", "minimum": 0}, {"type": "null"}]}
    props["ratings"] = {
        "type": "object",
        "properties": {key: {"type": "number"} for key in RATING_KEYS},
    }
    return {"type": "object", "properties": props}


def config_schema(name: str) -> dict[str, Any]:
    """The schema of `config/<name>.json`."""
    return config.json_schema(name, part_schema() if name == "parts" else None)


def interfaces_schema() -> dict[str, Any]:
    """The schema of the JSON that `wires --project DIR --format json` writes (`hds.interfaces`).
    Every key is always written, except `via` of a far end (only for a far end beyond an inline
    pair, roadmap R31) and `joints` of a far end and of an interface (only for a link through a
    splice or joint, R104 TPL-19); a value that the sidecar does not give is null."""
    text = {"type": "string"}
    text_or_null = {"type": ["string", "null"]}
    texts = {"type": "array", "items": text}

    def record(props: dict[str, Any]) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": props,
            "required": list(props),
            "additionalProperties": False,
        }

    far_end = record(
        {
            "device": {**text_or_null, "description": "null: the end mates no box (inline)"},
            "box_connector": text_or_null,
            "pin": text,
            "harness_connector": text,
            "interface": text_or_null,
            "traced": {"type": "boolean"},
        }
    )
    far_end["properties"]["via"] = {
        **texts,
        "minItems": 1,
        "description": "The harnesses passed through matched inline pairs, ending with the one "
        "of harness_connector; left out for a far end in the same harness",
    }
    joints = {
        **texts,
        "minItems": 1,
        "description": "The splices and joints passed in the harness; left out for a direct wire",
    }
    far_end["properties"]["joints"] = joints
    interface = record(
        {
            "device_a": text,
            "connectors_a": {"type": "array", "items": text_or_null},
            "device_b": {**text_or_null, "description": "null: the link ends inline, not traced"},
            "connectors_b": {"type": "array", "items": text_or_null},
            "interface": {**text_or_null, "description": "null: no connector names it"},
            "harnesses": texts,
            "count": {"type": "integer", "minimum": 1},
            "traced": {"type": "boolean"},
        }
    )
    interface["properties"]["joints"] = joints
    pin = record(
        {
            "device": text,
            "box_connector": text_or_null,
            "pin": text,
            "signal": text,
            "direction": text_or_null,
            "level": text_or_null,
            "current_a": {"type": ["number", "null"]},
            "function": text_or_null,
            "interface": text_or_null,
            "icd_doc": text_or_null,
            "icd_version": text_or_null,
            "harness": text,
            "connector": text,
            "wires": texts,
            "far_ends": {"type": "array", "items": far_end},
        }
    )
    claim = record({"device": text, "box_connector": text, "pin": text, "claimants": texts})
    texts_or_null = {"type": ["array", "null"], "items": text}
    free = record(  # the free pins of a box connector (hds.free_pins, roadmap R154)
        {
            "device": text,
            "box_connector": {
                **text_or_null,
                "description": "null: a library device file that cannot be read",
            },
            "pins": {**texts_or_null, "description": "null: the pins are not known"},
            "wired": texts,
            "free": {**texts_or_null, "description": "null: the pins are not known"},
            "spare": texts,
            "not_connected": texts,
            "harnesses": texts,
            "not_known": {**text_or_null, "description": "why the pins are not known"},
            "not_counted": texts,
            "spare_wired": {**texts, "description": "pins every harness on them wires as a spare"},
            "case_only": {
                **texts,
                "description": "harness connectors that name it only by a difference of case",
            },
        }
    )
    return {
        "$schema": config.SCHEMA_DIALECT,
        "title": "Harness Design Studio interfaces between the devices of a project",
        **record(
            {
                "format": {"const": INTERFACES_FORMAT},
                "version": {"const": INTERFACES_VERSION},
                "folder": text,
                "harnesses": texts,
                "devices": texts,
                "interfaces": {"type": "array", "items": interface},
                "pins": {"type": "array", "items": pin},
                "claims": {"type": "array", "items": claim},
                "unchecked": texts,
                "free_pins": {"type": "array", "items": free},
            }
        ),
    }


def blocks_schema() -> dict[str, Any]:
    """The schema of the block diagram `system.blocks.yaml` (`hds.blocks`). What the values mean
    together (an interface to a missing block, a subsystem in itself) is `blocks check`."""
    name = {"type": "string", "pattern": r"^\S([\s\S]*\S)?$"}
    text = {"type": ["string", "number"]}
    number = {"type": "number"}
    box = {k: number for k in blocks.BOX_KEYS}
    size_rule: dict[str, Any] = {
        "dependentRequired": {k: list(blocks.BOX_KEYS) for k in blocks.BOX_KEYS}
    }
    reqs = {  # the requirement IDs of a block or an interface (roadmap R27), as the sidecar's
        "type": "array",
        "items": {
            "anyOf": [{"type": "string", "pattern": meta.REQ_ID_PATTERN}, {"type": "number"}]
        },
        "uniqueItems": True,
        "description": "Requirement IDs, such as [REQ-COM-012].",
    }
    fields = {  # the own fields of a block or an interface (roadmap R48)
        "type": "object",
        "propertyNames": {"pattern": NAME_PATTERN},
        "additionalProperties": {
            "anyOf": [{"type": "string", "pattern": r"^[^\n]*\S[^\n]*$"}, {"type": "number"}]
        },
        "description": "The own fields of the item: field name -> text or number; the fields "
        "come from its type in config/types.json.",
    }

    def record(props: dict[str, Any], required: Sequence[str] = ()) -> dict[str, Any]:
        out: dict[str, Any] = {
            "type": "object",
            "properties": {k: _or_null(v) for k, v in props.items()},
            "additionalProperties": False,
        }
        if required:
            out["required"] = list(required)
        return out

    block_type = {
        "type": "string",
        "pattern": NAME_PATTERN,
        "description": "A block type: a shipped one or one of config/types.json.",
    }
    folded = {
        "type": "boolean",
        "description": "true: the frame is drawn as one box; its place is that of the box.",
    }
    subsystem = record({"parent": name, "notes": text, "folded": folded, **box}) | size_rule
    subsystem["type"] = ["object", "null"]
    block: dict[str, Any] = (
        record(
            {
                "type": block_type,
                "models": {
                    "type": "array",
                    "items": {
                        "type": "string",
                        "pattern": KIND_PATTERN,
                    },
                    "uniqueItems": True,
                },
                "subsystem": name,
                "library": name,
                "reqs": reqs,
                "fields": fields,
                "notes": text,
                **box,
            },
            required=("type",),
        )
        | size_rule
    )
    block["properties"]["type"] = block_type
    point = {"type": "array", "items": number, "minItems": 2, "maxItems": 2}
    interface = record(
        {
            "id": {"type": "string", "pattern": blocks.ID_PATTERN},
            "from": name,
            "to": name,
            "name": text,
            "type": {
                "type": "string",
                "pattern": NAME_PATTERN,
                "description": "An interface type: a shipped one or one of config/types.json.",
            },
            "redundant_with": {
                "type": "string",
                "pattern": blocks.ID_PATTERN,
                "description": "The id of the other link of a redundant pair (roadmap R72).",
            },
            "reqs": reqs,
            "fields": fields,
            "notes": text,
            "route": {"type": "array", "items": point},
        },
        required=("id", "from", "to", "type"),
    )
    for key in ("id", "from", "to", "type"):
        interface["properties"][key] = interface["properties"][key]["anyOf"][0]
    props: dict[str, Any] = {
        "format": {"const": blocks.FORMAT},
        "title": text,
        "lines": {
            "enum": list(blocks.LINE_STYLES),
            "description": "How the interface lines are drawn; straight when not given.",
        },
        "subsystems": _table(subsystem),
        "blocks": _table(block),
        "interfaces": {"type": ["array", "null"], "items": interface},
    }
    if list(props) != list(blocks.TOP_KEYS):  # a new top key needs its schema here
        raise AssertionError(f"blocks_schema: {sorted(set(blocks.TOP_KEYS) ^ set(props))}")
    return {
        "$schema": config.SCHEMA_DIALECT,
        "title": f"Harness Design Studio block diagram {blocks.FILE_NAME}",
        "type": "object",
        "properties": props,
        "required": ["format"],
        "additionalProperties": False,
    }


# The goal ids of Propose harnesses (`hds.proposal.GOALS`, a higher layer than this module; a
# test keeps the two the same).
PROPOSAL_GOALS = ("fewest", "apart", "plugs", "one-type", "subsystem")


def team_goals_schema() -> dict[str, Any]:
    """The schema of `config/proposal.json`, the goals of the team (decision D7; PRW-17). The
    goal `plugs` needs `max_plugs`: the reader says so, the small set of keywords cannot."""
    return {
        "$schema": config.SCHEMA_DIALECT,
        "title": f"Harness Design Studio config/{PROPOSAL}.json (the goals of the team)",
        "type": "object",
        "properties": {
            "_sources": {
                "description": "Where the values come from: key -> text (kept, not used).",
                "type": "object",
                "additionalProperties": {"type": "string"},
            },
            "goals": {
                "type": "array",
                "items": {"enum": list(PROPOSAL_GOALS)},
                "uniqueItems": True,
                "description": "The goals of Propose harnesses, the first counting most.",
            },
            "max_plugs": {
                "type": "integer",
                "minimum": 1,
                "description": "The most plugs of a harness for the goal plugs (needed with it).",
            },
        },
        "required": ["goals"],
        "additionalProperties": False,
    }


def schemas() -> dict[str, dict[str, Any]]:
    """Each schema by its file name: the sidecar, the config files, the block diagram, then the
    JSON of the interfaces between the devices of a project."""
    out = {META_FILE: meta_schema()}
    out.update({config_file(n): config_schema(n) for n in config.CONFIG_FILES})
    out[config_file(LIBRARY)] = config.library_json_schema()
    out[config_file(TYPES)] = types_json_schema()
    out[config_file(PROPOSAL)] = team_goals_schema()
    out[BLOCKS_FILE] = blocks_schema()
    out[INTERFACES_FILE] = interfaces_schema()
    return out


def _relative(path: Path, base: Path) -> str:
    """`path` relative to `base`, with `/`, as VS Code reads a path of a workspace setting."""
    try:
        rel = Path(os.path.relpath(Path(path).resolve(), Path(base).resolve())).as_posix()
    except ValueError:  # another drive on Windows: there is no relative path
        return Path(path).resolve().as_posix()
    return rel if rel.startswith(".") else f"./{rel}"


def vscode_settings(out: Path, base: Path) -> dict[str, Any]:
    """The settings of VS Code that give the schemas to the files of the project folder `base`:
    `yaml.schemas` (the YAML extension) for the sidecars and the block diagram, and
    `json.schemas` for the config files
    in a folder `config` and in its kind folders `config/kinds/<KIND>`."""
    rel = _relative(out, base)

    def match(n: str) -> list[str]:
        if n in (LIBRARY, TYPES, PROPOSAL):  # not files of a kind
            return [f"**/config/{n}.json"]
        return [f"**/config/{n}.json", f"**/config/{config.KINDS_DIR}/*/{n}.json"]

    return {
        "yaml.schemas": {
            f"{rel}/{META_FILE}": [META_GLOB],
            f"{rel}/{BLOCKS_FILE}": [f"**/{blocks.FILE_NAME}"],
        },
        "json.schemas": [
            {"fileMatch": match(n), "url": f"{rel}/{config_file(n)}"}
            for n in (*config.CONFIG_FILES, LIBRARY, TYPES, PROPOSAL)
        ],
    }


def _text(data: dict[str, Any]) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def write_schemas(out: Path, base: Path) -> list[Path]:
    """Write the schemas and `vscode-settings.json` into the folder `out` (made when it does not
    exist); the paths of the settings are relative to `base`. Returns the files, in order."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    files = {**schemas(), SETTINGS_FILE: vscode_settings(out, base)}
    written = []
    for name, data in files.items():
        path = out / name
        atomic_write(path, _text(data), backup=False)
        written.append(path)
    return written
