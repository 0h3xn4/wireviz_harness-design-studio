# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The reading of `config/types.json`: each value checked as strictly as the other config files
(`check_name`, `read_field`, `read_lines`, `read_colours`, `from_dict`), the prefixes of new
joints and splices (`check_joint_prefix`, `prefix_case_twin`) and the file of a project
(`types_path`, `load_types`)."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

from hds.block_icons import check_icon
from hds.colours import COLOUR_HEX
from hds.newer_files import newer, newer_if_nested
from hds.vocabulary.base import (
    ALONE_ON_BOX,
    BLOCK_TYPE_KEYS,
    CATEGORY,
    COLOUR_CODE_KEYS,
    COLOUR_PATTERN,
    FIELD_KEYS,
    FIELD_KINDS,
    HARNESS_FIELD_KEYS,
    HARNESS_FIELDS,
    INTERFACE_TYPE_KEYS,
    JOINT_PREFIX,
    JOINT_PREFIX_PATTERN,
    KIND_KEYS,
    KIND_PATTERN,
    MAX_WIDTH,
    NAME_PATTERN,
    NAMED_KEYS,
    NUMBER,
    SHIELD,
    SHIELDS,
    SHIPPED,
    SHIPPED_BLOCK_TYPES,
    SHIPPED_COLOUR_CODES,
    SHIPPED_INTERFACE_TYPES,
    SHIPPED_KINDS,
    SHIPPED_MODELS,
    SHIPPED_TERMINATIONS,
    SPLICE_PREFIX,
    TERMINATION_KEYS,
    TEXT,
    TOP_KEYS,
    TYPES_FILE,
    WIREVIZ_COLOUR_PATTERN,
    BlockType,
    ColourCode,
    FieldDef,
    HarnessField,
    InterfaceType,
    Named,
    Termination,
    Types,
    TypesError,
    _new_name,
    fallback_block,
    fallback_interface,
)


def _what(v: object) -> str:
    if v is None:
        return "nothing"
    if isinstance(v, bool):
        return "true or false"
    if isinstance(v, (int, float)):
        return "a number"
    if isinstance(v, str):
        return "a text"
    if isinstance(v, Mapping):
        return "an object"
    if isinstance(v, list):
        return "a list"
    return "a value of another kind"


def check_name(path: str, v: object, kind: bool = False) -> str:
    """A name of the files (`NAME_PATTERN`; a model or harness kind: `KIND_PATTERN`). Raises
    `TypesError` with `path`."""
    if not isinstance(v, str):
        raise TypesError(newer_if_nested(f"{path}: give a name as a text, not {_what(v)}.", v))
    if kind:
        if not re.fullmatch(KIND_PATTERN, v):
            raise TypesError(
                f"{path}: give a name that is not empty, with no spaces at the ends, no comma, "
                'no line break and none of / \\ : * ? " < > | (it is also a folder name), and '
                "that does not start with a dot."
            )
    elif not re.fullmatch(NAME_PATTERN, v):
        raise TypesError(
            f"{path}: give a name that is not empty, with no spaces at the ends, no comma and no "
            "line break."
        )
    return v


def _object(path: str, v: object, keys: tuple[str, ...]) -> Mapping[str, Any]:
    if not isinstance(v, Mapping):
        raise TypesError(f"{path}: give an object, not {_what(v)}.")
    for k in v:
        if k not in keys:
            raise TypesError(newer(f"{path}.{k}: unknown key; the keys are {', '.join(keys)}."))
    return v


def _bool(path: str, v: object) -> bool:
    if not isinstance(v, bool):
        raise TypesError(f"{path}: give true or false.")
    return v


def _colour(path: str, v: object) -> str:
    if not isinstance(v, str) or not re.fullmatch(COLOUR_PATTERN, v):
        raise TypesError(f"{path}: give a colour as #rrggbb, for example #2f5d8a.")
    return v.lower()


def _icon(path: str, v: object) -> str:
    if not isinstance(v, str):
        raise TypesError(f"{path}: give the name of a picture as a text, not {_what(v)}.")
    bad = check_icon(v)
    if bad is not None:
        raise TypesError(f"{path}: {bad}")
    return v


def _number(path: str, v: object, top: float) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 < v <= top:
        raise TypesError(f"{path}: give a number above 0 and at most {top:g}.")
    return float(v)


def _label(path: str, v: object) -> str:
    if not isinstance(v, str) or not v.strip() or v != v.strip() or "\n" in v:
        raise TypesError(
            f"{path}: give a text that is not empty, with no spaces at the ends and no line break."
        )
    return v


def read_field(path: str, v: object, sums: bool = True) -> FieldDef:
    """One field definition of `fields` (`FIELD_KEYS`; without `sum` when not `sums`, as for an
    own field of the harnesses). Raises `TypesError` with `path`."""
    e = _object(path, v, FIELD_KEYS if sums else tuple(k for k in FIELD_KEYS if k != "sum"))
    if "name" not in e:
        raise TypesError(f"{path}.name: give the name of the field, such as Power.")
    name = check_name(f"{path}.name", e["name"])
    unit = _label(f"{path}.unit", e["unit"]) if "unit" in e else ""
    kind = e.get("kind", TEXT)
    if kind not in FIELD_KINDS:
        raise TypesError(f"{path}.kind: give {' or '.join(FIELD_KINDS)}.")
    total = _bool(f"{path}.sum", e["sum"]) if "sum" in e else False
    if total and kind != NUMBER:
        raise TypesError(f"{path}.sum: only a number field (kind: number) can be added up.")
    return FieldDef(name, unit, kind == NUMBER, total)


def _fields(path: str, v: object) -> tuple[FieldDef, ...]:
    if not isinstance(v, list):
        raise TypesError(f'{path}: give a list of fields, such as [{{"name": "Power"}}].')
    out: list[FieldDef] = []
    for i, entry in enumerate(v):
        f = read_field(f"{path}[{i}]", entry)
        if any(x.name == f.name for x in out):
            raise TypesError(f"{path}[{i}].name: the type has a field {f.name} already.")
        out.append(f)
    return tuple(out)


def read_harness_field(path: str, v: object, kinds: Iterable[str]) -> HarnessField:
    """One entry of `harness_fields` (`HARNESS_FIELD_KEYS`); each of its `kinds` must be a
    harness kind of `kinds`. Raises `TypesError` with `path`."""
    e = _object(path, v, HARNESS_FIELD_KEYS)
    f = read_field(path, {k: x for k, x in e.items() if k != "kinds"}, False)
    known = tuple(kinds)
    got: list[str] = []
    if "kinds" in e:
        if not isinstance(e["kinds"], list):
            raise TypesError(f'{path}.kinds: give a list of harness kinds, such as ["FM"].')
        for i, k in enumerate(e["kinds"]):
            name = check_name(f"{path}.kinds[{i}]", k, kind=True)
            if name not in known:
                raise TypesError(
                    f"{path}.kinds[{i}]: {name} is no harness kind of the project; the kinds "
                    f"are {', '.join(known)}."
                )
            if name in got:
                raise TypesError(f"{path}.kinds[{i}]: the kind {name} is in the list twice.")
            got.append(name)
    return HarnessField(f.name, f.unit, f.number, kinds=tuple(got))


def _harness_fields(data: Mapping[str, Any], kinds: Iterable[str]) -> tuple[HarnessField, ...]:
    v = data.get(HARNESS_FIELDS)
    if v is None:
        return ()
    path = f"{TYPES_FILE}: {HARNESS_FIELDS}"
    if not isinstance(v, list):
        raise TypesError(f'{path}: give a list of fields, such as [{{"name": "Serial number"}}].')
    known = tuple(kinds)
    out: list[HarnessField] = []
    for i, entry in enumerate(v):
        f = read_harness_field(f"{path}[{i}]", entry, known)
        if any(x.name == f.name for x in out):
            raise TypesError(f"{path}[{i}].name: the harnesses have a field {f.name} already.")
        out.append(f)
    return tuple(out)


def _section(data: Mapping[str, Any], name: str) -> Mapping[str, Any]:
    v = data.get(name)
    if v is None:
        return {}
    if not isinstance(v, Mapping):
        raise TypesError(f"{TYPES_FILE}: {name}: give an object of names, not {_what(v)}.")
    return v


def _block_type(key: object, entry: object, shipped: Mapping[str, BlockType]) -> BlockType:
    path = f"{TYPES_FILE}: block_types.{key}"
    k = check_name(path, key)
    e = _object(path, entry, BLOCK_TYPE_KEYS)
    base = shipped.get(k) or fallback_block(k, known=True)
    name = _label(f"{path}.name", e["name"]) if "name" in e else base.name
    return replace(
        base,
        name=name,
        models=_bool(f"{path}.models", e["models"]) if "models" in e else base.models,
        fill=_colour(f"{path}.fill", e["fill"]) if "fill" in e else base.fill,
        stroke=_colour(f"{path}.stroke", e["stroke"]) if "stroke" in e else base.stroke,
        icon=_icon(f"{path}.icon", e["icon"]) if "icon" in e else base.icon,
        fields=_fields(f"{path}.fields", e["fields"]) if "fields" in e else base.fields,
        new_name=base.new_name if base.shipped else _new_name(name),
        hidden=_bool(f"{path}.hidden", e["hidden"]) if "hidden" in e else base.hidden,
        known=True,
    )


def _dashes(path: str, v: object) -> tuple[float, ...]:
    if not isinstance(v, list):
        raise TypesError(f"{path}: give a list of lengths, such as [6, 3] ([] is a solid line).")
    return tuple(_number(f"{path}[{i}]", d, 50.0) for i, d in enumerate(v))


def read_lines(path: str, v: object) -> tuple[str, ...]:
    """The `lines` of an interface type (R71): a list of names (`NAME_PATTERN`), each once
    (case left out). Raises `TypesError` with `path`."""
    if not isinstance(v, list):
        raise TypesError(f'{path}: give a list of line names, such as ["TX+", "TX-", "GND"].')
    out: list[str] = []
    for i, name in enumerate(v):
        line = check_name(f"{path}[{i}]", name)
        if any(x.casefold() == line.casefold() for x in out):
            raise TypesError(f"{path}[{i}]: the type has a line {line} already.")
        out.append(line)
    return tuple(out)


def lines_from_text(text: str) -> tuple[str, ...]:
    """The lines that a person types in one box, separated by commas (`TX+, TX-, GND`); an
    empty text is no line, and an empty place between two commas is left out. Raises
    `TypesError`."""
    return read_lines("lines", [t.strip() for t in text.split(",") if t.strip()])


def read_shield(path: str, v: object) -> str | None:
    """The `shield` of an interface type (R145): `overall` or `pairs`; None (JSON null) or an
    empty text is none. Raises `TypesError` with `path`."""
    if v is None or v == "":
        return None
    if not isinstance(v, str) or v.strip() not in SHIELDS:
        raise TypesError(
            f'{path}: give "overall" (a shield over the wires of the link) or "pairs" (a '
            "shield on each twisted group of the link)."
        )
    return v.strip()


def read_category(path: str, v: object) -> str | None:
    """The `category` of an interface type (D5): a name as config/segregation.json names it
    (power, signal); None (JSON null) or an empty text is none. Raises `TypesError` with
    `path`."""
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    if not isinstance(v, str) or not re.fullmatch(NAME_PATTERN, v.strip()):
        raise TypesError(
            f"{path}: give the name of a category as config/segregation.json names it, such as "
            "power or signal (no comma)."
        )
    return v.strip()


def _interface_type(
    key: object, entry: object, shipped: Mapping[str, InterfaceType]
) -> InterfaceType:
    path = f"{TYPES_FILE}: interface_types.{key}"
    k = check_name(path, key)
    e = _object(path, entry, INTERFACE_TYPE_KEYS)
    base = shipped.get(k) or fallback_interface(k, known=True)
    return replace(
        base,
        name=_label(f"{path}.name", e["name"]) if "name" in e else base.name,
        colour=_colour(f"{path}.colour", e["colour"]) if "colour" in e else base.colour,
        width=_number(f"{path}.width", e["width"], MAX_WIDTH) if "width" in e else base.width,
        dashes=_dashes(f"{path}.dashes", e["dashes"]) if "dashes" in e else base.dashes,
        fields=_fields(f"{path}.fields", e["fields"]) if "fields" in e else base.fields,
        lines=read_lines(f"{path}.lines", e["lines"]) if "lines" in e else base.lines,
        shield=read_shield(f"{path}.{SHIELD}", e[SHIELD]) if SHIELD in e else base.shield,
        category=(
            read_category(f"{path}.{CATEGORY}", e[CATEGORY]) if CATEGORY in e else base.category
        ),
        hidden=_bool(f"{path}.hidden", e["hidden"]) if "hidden" in e else base.hidden,
        known=True,
    )


def _named(
    data: Mapping[str, Any], name: str, shipped: tuple[Named, ...], keys: tuple[str, ...]
) -> tuple[Named, ...]:
    out = {n.key: n for n in shipped}
    for key, entry in _section(data, name).items():
        path = f"{TYPES_FILE}: {name}.{key}"
        k = check_name(path, key, kind=True)
        if name == "models" and isinstance(entry, Mapping) and ALONE_ON_BOX in entry:
            raise TypesError(  # HF9-19: say where the key goes
                f"{path}.{ALONE_ON_BOX}: the key belongs to the harness kind of the model: put "
                f"it under harness_kinds.{k}, or set Takes a box connector alone in Types of the "
                "project…."
            )
        e = _object(path, entry, keys)
        base = out.get(k) or Named(k, k)
        out[k] = replace(
            base,
            name=_label(f"{path}.name", e["name"]) if "name" in e else base.name,
            hidden=_bool(f"{path}.hidden", e["hidden"]) if "hidden" in e else base.hidden,
            alone_on_box=_bool(f"{path}.{ALONE_ON_BOX}", e[ALONE_ON_BOX])
            if ALONE_ON_BOX in e
            else base.alone_on_box,
        )
    return tuple(out.values())


def _terminations(data: Mapping[str, Any]) -> tuple[Termination, ...]:
    out = {t.key: t for t in SHIPPED_TERMINATIONS}
    for key, entry in _section(data, "terminations").items():
        path = f"{TYPES_FILE}: terminations.{key}"
        k = check_name(path, key)
        e = _object(path, entry, TERMINATION_KEYS)
        base = out.get(k) or Termination(k, k)
        out[k] = replace(
            base,
            name=_label(f"{path}.name", e["name"]) if "name" in e else base.name,
            crimped=_bool(f"{path}.crimped", e["crimped"]) if "crimped" in e else base.crimped,
            hidden=_bool(f"{path}.hidden", e["hidden"]) if "hidden" in e else base.hidden,
        )
    return tuple(out.values())


def read_colours(path: str, v: object) -> tuple[str, ...]:
    """The `colours` of a pigtail colour code (R94): a list of one or more WireViz colour codes
    (`BK`, `WHBKBN`), pin 1 first. Raises `TypesError` with `path`."""
    if not isinstance(v, list) or not v:
        raise TypesError(
            f'{path}: give a list of WireViz colour codes, pin 1 first, such as ["BK", "BN", "RD"].'
        )
    out: list[str] = []
    for i, c in enumerate(v):
        if (
            not isinstance(c, str)
            or not re.fullmatch(WIREVIZ_COLOUR_PATTERN, c)
            or any(c[j : j + 2] not in COLOUR_HEX for j in range(0, len(c), 2))
        ):
            raise TypesError(
                f"{path}[{i}] (pin {i + 1}): give a WireViz colour code such as BK, WH or WHBKBN "
                "(two capital letters for each colour, base colour first)."
            )
        out.append(c)
    return tuple(out)


def colours_from_text(text: str) -> tuple[str, ...]:
    """The colours of a code as a person types them in one box, pin 1 first, separated by commas
    or spaces (`BK, BN, RD` or `BK BN RD`); lower case is read as upper case. Raises
    `TypesError`."""
    return read_colours("colours", [t.upper() for t in re.split(r"[\s,;]+", text) if t])


def _colour_codes(data: Mapping[str, Any]) -> tuple[ColourCode, ...]:
    out = {c.key: c for c in SHIPPED_COLOUR_CODES}
    for key, entry in _section(data, "colour_codes").items():
        path = f"{TYPES_FILE}: colour_codes.{key}"
        k = check_name(path, key)
        e = _object(path, entry, COLOUR_CODE_KEYS)
        base = out.get(k)
        if base is None and "colours" not in e:
            raise TypesError(f'{path}.colours: give the colours of the pins, such as ["BK", "BN"].')
        base = base or ColourCode(k, k)
        out[k] = replace(
            base,
            name=_label(f"{path}.name", e["name"]) if "name" in e else base.name,
            colours=read_colours(f"{path}.colours", e["colours"])
            if "colours" in e
            else (base.colours),
            source=_label(f"{path}.source", e["source"]) if "source" in e else base.source,
            hidden=_bool(f"{path}.hidden", e["hidden"]) if "hidden" in e else base.hidden,
        )
    return tuple(out.values())


def from_dict(raw: object, source: Path | None = None) -> Types:
    """The types of the parsed content of `config/types.json`: the shipped ones with the entries
    of `raw` added or applied. Raises `TypesError` with the path of a value that is not correct."""
    data = _object(TYPES_FILE, raw, TOP_KEYS)
    blocks = {t.key: t for t in SHIPPED_BLOCK_TYPES}
    for key, entry in _section(data, "block_types").items():
        t = _block_type(key, entry, blocks)
        blocks[t.key] = t
    lines = {t.key: t for t in SHIPPED_INTERFACE_TYPES}
    for key, entry in _section(data, "interface_types").items():
        it = _interface_type(key, entry, lines)
        lines[it.key] = it
    out = Types(
        tuple(blocks.values()),
        _named(data, "models", SHIPPED_MODELS, NAMED_KEYS),
        tuple(lines.values()),
        _named(data, "harness_kinds", SHIPPED_KINDS, KIND_KEYS),
        _terminations(data),
        source,
        colour_codes=_colour_codes(data),
    )
    fields = _harness_fields(data, out.kind_keys())
    if fields:
        out = replace(out, harness_fields=fields)
    if JOINT_PREFIX in data:
        out = replace(out, joint_prefix=check_joint_prefix(data[JOINT_PREFIX]))
    if SPLICE_PREFIX in data:
        out = replace(
            out,
            splice_prefix=check_joint_prefix(
                data[SPLICE_PREFIX], f"{TYPES_FILE}: {SPLICE_PREFIX}", "splice"
            ),
        )
    return out


def check_joint_prefix(
    v: object, path: str = f"{TYPES_FILE}: {JOINT_PREFIX}", what: str = "joint"
) -> str:
    """`v` as the first letters of the name of a new solder joint (R104 TPL-21) or, with `what`
    "splice", of a new splice (R111): a letter first, then letters, digits, `_`, `+` or `-`, and
    no digit at the end. Raises `TypesError` that names `path`."""
    if not isinstance(v, str) or not re.match(JOINT_PREFIX_PATTERN, v):
        example = "SJ" if what == "joint" else "SP"
        raise TypesError(
            f"{path}: give the first letters of a {what} name, such as {example} (a letter "
            "first, then "
            f"letters, digits, _ + or -, no digit at the end), not "
            f"{repr(v) if isinstance(v, str) else _what(v)}"
        )
    return v


def with_joint_prefix(types: Types, prefix: str) -> Types:
    """The types with the joint name prefix `prefix` (checked; R104 TPL-21)."""
    return replace(types, joint_prefix=check_joint_prefix(prefix.strip(), JOINT_PREFIX))


def with_splice_prefix(types: Types, prefix: str) -> Types:
    """The types with the splice name prefix `prefix` (checked; roadmap R111)."""
    return replace(types, splice_prefix=check_joint_prefix(prefix.strip(), SPLICE_PREFIX, "splice"))


def prefix_case_twin(before: Types, after: Types, what: str) -> str | None:
    """A warning when the new joint (`what` "joint") or splice prefix of `after` equals, apart
    from case, the prefix before it or the other prefix (`sj` over `SJ`, HF8-10, D4); None when
    it does not. The harnesses keep their names; a new name never differs from one of the
    harness only in case (`HarnessDoc.next_id`)."""
    if what == "joint":
        new, old, other, other_what = (
            after.joint_prefix,
            before.joint_prefix,
            after.splice_prefix,
            "splice",
        )
    else:
        new, old, other, other_what = (
            after.splice_prefix,
            before.splice_prefix,
            after.joint_prefix,
            "joint",
        )
    for there, which in ((old, f"the {what} prefix before"), (other, f"the {other_what} prefix")):
        if there != new and there.casefold() == new.casefold():
            return (
                f"{new} differs from {there} ({which}) only in case. A new {what} takes a "
                f"number that is free in either case, so no harness holds {new}1 beside "
                f"{there}1, but labels read in capitals show {new}<n> and {there}<n> alike. "
                f"Use {there}, or give other letters."
            )
    return None


def types_path(config_dir: Path | None) -> Path | None:
    return None if config_dir is None else Path(config_dir) / TYPES_FILE


def load_types(config_dir: str | Path | None) -> Types:
    """The types of the config folder `config_dir`: the shipped ones when there is no folder or
    no `types.json` in it. Raises `TypesError` for a file that cannot be read."""
    if config_dir is None:
        return SHIPPED
    path = Path(config_dir) / TYPES_FILE
    if not path.is_file():
        return SHIPPED
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise TypesError(
            f"{TYPES_FILE}, line {exc.lineno}, column {exc.colno}: not valid JSON: {exc.msg}."
        ) from exc
    except UnicodeDecodeError as exc:
        raise TypesError(f"{TYPES_FILE}: the file is not UTF-8 text. Save it as UTF-8.") from exc
    except OSError as exc:
        raise TypesError(f"{TYPES_FILE}: cannot be read ({exc.strerror or exc}).") from exc
    return from_dict(raw, path)
