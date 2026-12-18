# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Rename, change or remove a block type, model, interface type, harness kind or pin termination
of a project, and carry the change through every file that uses it.

The names live in `config/types.json` (`hds.vocabulary`); the files use them: the block diagram
`system.blocks.yaml` (block `type`, `models`, interface `type`), the sidecars of the harnesses
(`harness.kind`, the `termination` of each pin) and the kind folders of the config
(`config/kinds/<KIND>/`). A rename changes
all of them in one go, so that nothing is left behind with the old name:

- `plan_rename(folder, config_dir, section, old, new)`: `old` becomes `new` everywhere. When
  `new` is already a name of the section, the two become one (a merge).
- `plan_remove(folder, config_dir, section, key, replacement)`: the entry goes (a shipped one is
  hidden: the tool keeps it). A name that a file still uses is not removed without a
  `replacement`, which then takes its place everywhere (as a rename onto it).
- `plan_change(config_dir, types, pictures)`: the texts, colours, pictures, `models` and
  `hidden` of the entries: `config/types.json` changes, and each new team picture of
  `pictures` (file name -> SVG bytes) is written to `config/icons/` (R36).

- `plan_field_rename(folder, config_dir, section, key, old, new)` and `plan_field_remove(...)`
  (roadmap R48): an own field of a block type or interface type gets a new name, or goes; the
  values under `fields:` of the blocks or interfaces of that type in the block diagram follow
  (a removal of a field that holds values needs `drop_values`, so that no value goes unasked).
  Adding a field or changing its unit, kind or sum is `plan_change`.
- `plan_harness_field_rename(folder, config_dir, old, new)` and `plan_harness_field_remove(...)`
  (roadmap R74): an own field of the harnesses (`harness_fields`) gets a new name, or goes; the
  values under `harness.fields` of the sidecars follow (a removal of a field that holds values
  needs `drop_values`). A rename changes only the key in the sidecar (its comments stay); a
  removal writes the sidecar again without the value.

A plan lists what it will do (`Plan.lines`) before `apply` writes it, so that the command line
and the Workbench can show it first. Each file is written atomically with its `.bak` copy; a
sidecar changes only in the values of its `harness.kind` or of its pin `termination` (its
comments and its layout stay). The
harness `.yml` files never change (rule 3): WireViz holds none of these names. Only the project
folder and its config folder are changed: another folder that shares the config folder keeps the
old name (`Plan.lines` says so)."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path

import yaml

from hds.block_icons import (
    ICONS_DIR,
    ICONS_LABEL,
    PictureError,
    check_icon,
    is_file_name,
    read_svg,
)
from hds.blocks import (
    FILE_NAME,
    Block,
    Diagram,
    Interface,
    blocks_path,
    dump_blocks,
    field_value,
    load_blocks,
)
from hds.config import KINDS_DIR
from hds.files import atomic_write, atomic_write_bytes
from hds.meta import MetaError, dump_meta, meta_from_text
from hds.vocabulary import (
    SECTIONS,
    TYPES_FILE,
    TYPES_LABEL,
    Types,
    TypesError,
    dump_types,
    load_types,
    remove_field,
    remove_harness_field,
    rename_field,
    rename_harness_field,
    section_of_kind,
)
from hds.vocabulary import remove as remove_entry
from hds.vocabulary import rename as rename_entry

SIDECAR_SUFFIX = ".meta.yaml"
KIND_SECTIONS = ("models", "harness_kinds")  # their names are harness kinds too


class TypesEditError(ValueError):
    """The change cannot be made (an unknown name, a name in use, two kind folders)."""


@dataclass
class Plan:
    """What a change writes: the new types, the texts of the files (path -> text; the bytes of
    a picture), the kind folders to rename (old, new), and the lines that tell a person what
    happens."""

    types: Types
    writes: dict[Path, str | bytes] = field(default_factory=dict)
    moves: list[tuple[Path, Path]] = field(default_factory=list)
    lines: list[str] = field(default_factory=list)

    @property
    def empty(self) -> bool:
        return not self.writes and not self.moves


# ---- where a name is used ---------------------------------------------------------------------
def sidecars(folder: Path) -> list[Path]:
    """The sidecars of the harnesses of the folder, by name."""
    return sorted(p for p in Path(folder).glob(f"*{SIDECAR_SUFFIX}") if p.is_file())


def _kind_node(text: str) -> yaml.ScalarNode | None:
    """The YAML node of the value of `harness.kind` in the sidecar text (None: no such value)."""
    try:
        root = yaml.compose(text, Loader=yaml.SafeLoader)
    except yaml.YAMLError:
        return None
    if not isinstance(root, yaml.MappingNode):
        return None
    for key, value in root.value:
        if getattr(key, "value", None) == "harness" and isinstance(value, yaml.MappingNode):
            for k, v in value.value:
                if getattr(k, "value", None) == "kind" and isinstance(v, yaml.ScalarNode):
                    return v
    return None


def _termination_nodes(text: str) -> list[tuple[str, str, yaml.ScalarNode]]:
    """(connector, pin, node of the value) of each pin `termination` in the sidecar text."""
    try:
        root = yaml.compose(text, Loader=yaml.SafeLoader)
    except yaml.YAMLError:
        return []
    if not isinstance(root, yaml.MappingNode):
        return []
    out: list[tuple[str, str, yaml.ScalarNode]] = []
    for key, value in root.value:
        if getattr(key, "value", None) != "pins" or not isinstance(value, yaml.MappingNode):
            continue
        for ck, cv in value.value:
            if not isinstance(cv, yaml.MappingNode):
                continue
            for pk, pv in cv.value:
                if not isinstance(pv, yaml.MappingNode):
                    continue
                for fk, fv in pv.value:
                    if getattr(fk, "value", None) == "termination" and isinstance(
                        fv, yaml.ScalarNode
                    ):
                        out.append((str(ck.value), str(pk.value), fv))
    return out


def sidecar_terminations(text: str) -> list[tuple[str, str, str]]:
    """(connector, pin, termination) of each pin of the sidecar text that states one."""
    return [(c, p, str(yaml.safe_load(_value(text, n)))) for c, p, n in _termination_nodes(text)]


def retermination_text(text: str, old: str, new: str) -> tuple[str, int]:
    """The sidecar text with each pin `termination` `old` written as `new` (only those values
    change), and the number of pins changed."""
    nodes = [n for _c, _p, n in _termination_nodes(text) if yaml.safe_load(_value(text, n)) == old]
    for n in sorted(nodes, key=lambda x: x.start_mark.index, reverse=True):
        text = text[: n.start_mark.index] + _scalar(new) + text[n.end_mark.index :]
    return text, len(nodes)


def sidecar_kind(path: Path) -> str | None:
    """The `harness.kind` of the sidecar at `path` (None: none)."""
    text = path.read_text(encoding="utf-8")
    node = _kind_node(text)
    return None if node is None else str(yaml.safe_load(_value(text, node)))


def _value(text: str, node: yaml.ScalarNode) -> str:
    return text[node.start_mark.index : node.end_mark.index]


def _diagram(folder: Path, types: Types) -> Diagram | None:
    path = blocks_path(folder)
    return load_blocks(path, types) if path.is_file() else None


def uses(folder: Path, config_dir: Path | None, section: str, key: str) -> list[str]:
    """Where the project folder uses the name `key` of `section`, one line each (block, model,
    interface, harness, kind folder). Empty when nothing uses it."""
    types = load_types(config_dir)
    out: list[str] = []
    d = _diagram(Path(folder), types)
    if d is not None:
        if section == "block_types":
            out += [f"{FILE_NAME}: block {b.name}" for b in d.blocks if b.type == key]
        if section == "interface_types":
            out += [f"{FILE_NAME}: interface {i.id}" for i in d.interfaces if i.type == key]
        if section in KIND_SECTIONS:
            out += [f"{FILE_NAME}: models of block {b.name}" for b in d.blocks if key in b.models]
    if section == "terminations":
        for p in sidecars(Path(folder)):
            try:
                found = sidecar_terminations(p.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, yaml.YAMLError):
                continue
            pins = [f"{c}:{pin}" for c, pin, t in found if t == key]
            if pins:
                out.append(f"{p.name}: termination of {', '.join(pins)}")
    if section in KIND_SECTIONS:
        for p in sidecars(Path(folder)):
            if _kind_of(p) == key:
                out.append(f"{p.name}: harness.kind")
        if config_dir is not None and (Path(config_dir) / KINDS_DIR / key).is_dir():
            out.append(f"config/{KINDS_DIR}/{key}/")
    return out


def _kind_of(path: Path) -> str | None:
    try:
        return sidecar_kind(path)
    except (OSError, UnicodeDecodeError, yaml.YAMLError):
        return None


# ---- the changes ------------------------------------------------------------------------------
def _scalar(value: str) -> str:
    """`value` as a YAML scalar that reads back as the same text, in a block or a flow."""
    try:
        plain_ok = yaml.safe_load(f"k: {value}") == {"k": value} and yaml.safe_load(
            f"[{value}]"
        ) == [value]
    except yaml.YAMLError:
        plain_ok = False
    return (
        value
        if plain_ok and not re.search(r"[#{}\[\],&*!|>'\"%@`]", value)
        else (json.dumps(value, ensure_ascii=False))
    )


def rekind_text(text: str, old: str, new: str) -> str | None:
    """The sidecar text with `harness.kind` `old` written as `new` (only that value changes);
    None when its kind is not `old`."""
    node = _kind_node(text)
    if node is None or yaml.safe_load(_value(text, node)) != old:
        return None
    return text[: node.start_mark.index] + _scalar(new) + text[node.end_mark.index :]


def _renamed_diagram(d: Diagram, section: str, old: str, new: str) -> Diagram:
    def block(b: Block) -> Block:
        if section == "block_types" and b.type == old:
            return replace(b, type=new)
        if section in KIND_SECTIONS and old in b.models:
            return replace(b, models=tuple(dict.fromkeys(new if m == old else m for m in b.models)))
        return b

    def iface(i: Interface) -> Interface:
        return replace(i, type=new) if section == "interface_types" and i.type == old else i

    return replace(
        d,
        blocks=tuple(block(b) for b in d.blocks),
        interfaces=tuple(iface(i) for i in d.interfaces),
    )


def _check_section(section: str) -> None:
    if section not in SECTIONS:
        raise TypesEditError(f"{section}: not a section; the sections are {', '.join(SECTIONS)}.")


def _types_write(plan: Plan, config_dir: Path | None, before: Types) -> None:
    if config_dir is None:
        raise TypesEditError(
            f"There is no config folder, so there is no {TYPES_LABEL} to write. Choose or make "
            "the config folder of the project first."
        )
    if plan.types != before:
        path = Path(config_dir) / TYPES_FILE
        plan.writes[path] = dump_types(plan.types)
        plan.lines.append(f"{TYPES_LABEL}: written")


def _carry(
    plan: Plan, folder: Path, config_dir: Path | None, section: str, old: str, new: str
) -> None:
    """Add to `plan` the files that use `old` of `section`, with `new` in its place."""
    d = _diagram(folder, plan.types)
    if d is not None:
        after = _renamed_diagram(d, section, old, new)
        if after != d:
            plan.writes[blocks_path(folder)] = dump_blocks(after)
            n = sum(a != b for a, b in zip(d.blocks, after.blocks, strict=True)) + sum(
                a != b for a, b in zip(d.interfaces, after.interfaces, strict=True)
            )
            plan.lines.append(f"{FILE_NAME}: {n} {'item' if n == 1 else 'items'} changed")
    if section == "terminations":
        for p in sidecars(folder):
            retext, n = retermination_text(p.read_text(encoding="utf-8"), old, new)
            if n:
                plan.writes[p] = retext
                pins = "pin" if n == 1 else "pins"
                plan.lines.append(f"{p.name}: termination {old} -> {new} ({n} {pins})")
        return
    if section not in KIND_SECTIONS:
        return
    for p in sidecars(folder):
        text = p.read_text(encoding="utf-8")
        changed = rekind_text(text, old, new)
        if changed is not None:
            plan.writes[p] = changed
            plan.lines.append(f"{p.name}: harness.kind {old} -> {new}")
    if config_dir is not None:
        src = Path(config_dir) / KINDS_DIR / old
        dst = Path(config_dir) / KINDS_DIR / new
        if src.is_dir():
            if dst.exists():
                raise TypesEditError(
                    f"config/{KINDS_DIR}/{old}/ and config/{KINDS_DIR}/{new}/ both exist; merge "
                    "their files by hand first, then try again."
                )
            plan.moves.append((src, dst))
            plan.lines.append(f"config/{KINDS_DIR}/{old}/ -> config/{KINDS_DIR}/{new}/")


def _shared_note(plan: Plan, folder: Path, config_dir: Path | None) -> None:
    if config_dir is not None and Path(config_dir).resolve() != (folder / "config").resolve():
        plan.lines.append(
            "Note: only this project folder was changed; another folder that uses the same "
            "config folder keeps the old name."
        )


def plan_rename(folder: Path, config_dir: Path | None, section: str, old: str, new: str) -> Plan:
    """The plan of the rename of `old` (of `section`) to `new`, through the project folder and
    its config folder (see the module)."""
    _check_section(section)
    folder = Path(folder)
    before = load_types(config_dir)
    if section == "harness_kinds":
        section = section_of_kind(before, old)
    try:
        types = rename_entry(before, section, old, new)
    except TypesError as exc:
        raise TypesEditError(str(exc)) from None
    plan = Plan(types)
    _types_write(plan, config_dir, before)
    if new != old:
        _carry(plan, folder, config_dir, section, old, new)
        _shared_note(plan, folder, config_dir)
    return plan


def plan_remove(
    folder: Path,
    config_dir: Path | None,
    section: str,
    key: str,
    replacement: str | None = None,
) -> Plan:
    """The plan of the removal of `key` (of `section`). A name in use needs a `replacement`,
    which takes its place in the files."""
    _check_section(section)
    folder = Path(folder)
    before = load_types(config_dir)
    if section == "harness_kinds":
        section = section_of_kind(before, key)
    used = uses(folder, config_dir, section, key)
    if replacement is not None and replacement != key:
        return plan_rename(folder, config_dir, section, key, replacement)
    if used:
        raise TypesEditError(
            f"{key} is still used ({'; '.join(used)}); give the name that takes its place."
        )
    try:
        types = remove_entry(before, section, key)
    except TypesError as exc:
        raise TypesEditError(str(exc)) from None
    plan = Plan(types)
    _types_write(plan, config_dir, before)
    return plan


def plan_change(
    config_dir: Path | None, types: Types, pictures: Mapping[str, bytes] | None = None
) -> Plan:
    """The plan of a change of texts, colours, pictures, `models` or `hidden` (no name changes):
    `config/types.json` is written, and each picture of `pictures` (file name -> the bytes of an
    SVG file) goes to `config/icons/`. A picture is checked first (`hds.block_icons`); another
    file of the same name in `config/icons/` is never replaced."""
    before = load_types(config_dir)
    plan = Plan(types)
    _types_write(plan, config_dir, before)
    for name, data in (pictures or {}).items():
        if config_dir is None:
            raise TypesEditError("There is no config folder, so there is no config/icons/.")
        bad = check_icon(name)
        if bad is not None or not is_file_name(name):
            raise TypesEditError(f"{name}: {bad or 'give the file name of an SVG picture'}")
        try:
            read_svg(data, name)
        except PictureError as exc:
            raise TypesEditError(f"{name} cannot be used: {exc}.") from None
        path = Path(config_dir) / ICONS_DIR / name
        if path.is_file():
            if path.read_bytes() == data:
                continue
            raise TypesEditError(
                f"{ICONS_LABEL}/ has another picture named {name}; rename the file, or choose "
                "that picture."
            )
        plan.writes[path] = data
        plan.lines.append(f"{ICONS_LABEL}/{name}: added")
    return plan


# ---- the own fields of a type (R48) -----------------------------------------------------------
def _typed_items(d: Diagram, section: str, key: str) -> list[Block | Interface]:
    items: tuple[Block | Interface, ...] = d.blocks if section == "block_types" else d.interfaces
    return [x for x in items if x.type == key]


def field_uses(
    folder: Path, config_dir: Path | None, section: str, key: str, name: str
) -> list[str]:
    """The blocks or interfaces of the type `key` that hold a value of the field `name`, one
    line each (empty: none)."""
    d = _diagram(Path(folder), load_types(config_dir))
    if d is None:
        return []
    return [
        f"{FILE_NAME}: {'block' if isinstance(x, Block) else 'interface'} "
        f"{x.name if isinstance(x, Block) else x.id}"
        for x in _typed_items(d, section, key)
        if field_value(x.fields, name) is not None
    ]


def _refield(plan: Plan, folder: Path, section: str, key: str, old: str, new: str | None) -> None:
    """Add the block diagram to `plan` with the field `old` of the items of type `key` named
    `new` (None: taken out)."""
    d = _diagram(folder, plan.types)
    if d is None:
        return

    def change(x: Block | Interface) -> Block | Interface:
        if x.type != key or field_value(x.fields, old) is None:
            return x
        if new is None:
            return replace(x, fields=tuple((k, v) for k, v in x.fields if k != old))
        if field_value(x.fields, new) is not None:
            raise TypesEditError(
                f"{x.name if isinstance(x, Block) else x.id} has values of both {old} and {new}; "
                "take one of them out first."
            )
        return replace(x, fields=tuple((new if k == old else k, v) for k, v in x.fields))

    blocks = tuple(change(b) for b in d.blocks)
    ifaces = tuple(change(i) for i in d.interfaces)
    after = replace(d, blocks=blocks, interfaces=ifaces)  # type: ignore[arg-type]
    n = sum(a != b for a, b in zip((*d.blocks, *d.interfaces), (*blocks, *ifaces), strict=True))
    if n:
        plan.writes[blocks_path(folder)] = dump_blocks(after)
        what = "renamed" if new is not None else "taken out"
        values = "value" if n == 1 else "values"
        plan.lines.append(f"{FILE_NAME}: {n} {values} of {old} {what}")


def plan_field_rename(
    folder: Path, config_dir: Path | None, section: str, key: str, old: str, new: str
) -> Plan:
    """The plan of the rename of the field `old` of the type `key` (`block_types` or
    `interface_types`) to `new`, with the values of the block diagram."""
    folder = Path(folder)
    before = load_types(config_dir)
    try:
        types = rename_field(before, section, key, old, new)
    except TypesError as exc:
        raise TypesEditError(str(exc)) from None
    plan = Plan(types)
    _types_write(plan, config_dir, before)
    if new != old:
        _refield(plan, folder, section, key, old, new)
        _shared_note(plan, folder, config_dir)
    return plan


def plan_field_remove(
    folder: Path,
    config_dir: Path | None,
    section: str,
    key: str,
    name: str,
    drop_values: bool = False,
) -> Plan:
    """The plan of the removal of the field `name` of the type `key`. When blocks or interfaces
    hold values of it, `drop_values` must say that they go too."""
    folder = Path(folder)
    before = load_types(config_dir)
    try:
        types = remove_field(before, section, key, name)
    except TypesError as exc:
        raise TypesEditError(str(exc)) from None
    used = field_uses(folder, config_dir, section, key, name)
    if used and not drop_values:
        raise TypesEditError(
            f"{name} holds values ({'; '.join(used)}); say that they go too, or keep the field."
        )
    plan = Plan(types)
    _types_write(plan, config_dir, before)
    _refield(plan, folder, section, key, name, None)
    return plan


def apply(plan: Plan) -> list[Path]:
    """Write the plan: the files (atomically, each with its `.bak`), then the kind folders.
    Returns the files written and the new kind folders."""
    done: list[Path] = []
    for path, text in plan.writes.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(text, bytes):
            atomic_write_bytes(path, text)
        else:
            atomic_write(path, text)
        done.append(path)
    for src, dst in plan.moves:
        src.rename(dst)
        done.append(dst)
    return done


def lines_of(plan: Plan) -> Iterator[str]:
    yield from plan.lines or ["nothing to change"]


# ---- the own fields of the harnesses (R74) ------------------------------------------------------
def _harness_fields_node(text: str) -> yaml.MappingNode | None:
    """The YAML node of `harness.fields` in the sidecar text (None: no such mapping)."""
    try:
        root = yaml.compose(text, Loader=yaml.SafeLoader)
    except yaml.YAMLError:
        return None
    if not isinstance(root, yaml.MappingNode):
        return None
    for key, value in root.value:
        if getattr(key, "value", None) == "harness" and isinstance(value, yaml.MappingNode):
            for k, v in value.value:
                if getattr(k, "value", None) == "fields" and isinstance(v, yaml.MappingNode):
                    return v
    return None


def _sidecar_fields(path: Path) -> tuple[str, ...]:
    """The names of the own fields that the sidecar at `path` holds a value of."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ()
    node = _harness_fields_node(text)
    if node is None:
        return ()
    return tuple(str(k.value) for k, _v in node.value if isinstance(k, yaml.ScalarNode))


def harness_field_uses(folder: Path, name: str) -> list[str]:
    """The sidecars of the project folder that hold a value of the harness field `name`, one
    line each (empty: none)."""
    return [
        f"{p.name}: harness.fields.{name}"
        for p in sidecars(Path(folder))
        if name in _sidecar_fields(p)
    ]


def rename_field_key_text(text: str, old: str, new: str) -> str | None:
    """The sidecar text with the key `old` of `harness.fields` written as `new` (only that key
    changes); None when it holds no value of `old`. Raises `TypesEditError` when it holds both."""
    node = _harness_fields_node(text)
    if node is None:
        return None
    keys = [k for k, _v in node.value if isinstance(k, yaml.ScalarNode)]
    if any(k.value == new for k in keys):
        if any(k.value == old for k in keys):
            raise TypesEditError(
                f"harness.fields has values of both {old} and {new}; take one of them out first."
            )
        return None
    key = next((k for k in keys if k.value == old), None)
    if key is None:
        return None
    return text[: key.start_mark.index] + _scalar(new) + text[key.end_mark.index :]


def _harness_refield(plan: Plan, folder: Path, old: str, new: str | None) -> None:
    for p in sidecars(folder):
        if old not in _sidecar_fields(p):
            continue
        text = p.read_text(encoding="utf-8")
        if new is not None:
            changed = rename_field_key_text(text, old, new)
            if changed is not None:
                plan.writes[p] = changed
                plan.lines.append(f"{p.name}: harness.fields {old} -> {new}")
            continue
        try:
            meta = meta_from_text(p, text)
        except (MetaError, ValueError) as exc:
            raise TypesEditError(f"{p.name} cannot be read: {exc}") from None
        values = tuple((k, v) for k, v in meta.harness.fields if k != old)
        meta.harness = replace(meta.harness, fields=values)
        plan.writes[p] = dump_meta(meta)
        plan.lines.append(f"{p.name}: harness.fields.{old} taken out")


def plan_harness_field_rename(folder: Path, config_dir: Path | None, old: str, new: str) -> Plan:
    """The plan of the rename of the harness field `old` to `new`, with the values of the
    sidecars of the project folder."""
    folder = Path(folder)
    before = load_types(config_dir)
    try:
        types = rename_harness_field(before, old, new)
    except TypesError as exc:
        raise TypesEditError(str(exc)) from None
    plan = Plan(types)
    _types_write(plan, config_dir, before)
    if new != old:
        _harness_refield(plan, folder, old, new)
        _shared_note(plan, folder, config_dir)
    return plan


def plan_harness_field_remove(
    folder: Path, config_dir: Path | None, name: str, drop_values: bool = False
) -> Plan:
    """The plan of the removal of the harness field `name`. When sidecars hold values of it,
    `drop_values` must say that they go too."""
    folder = Path(folder)
    before = load_types(config_dir)
    try:
        types = remove_harness_field(before, name)
    except TypesError as exc:
        raise TypesEditError(str(exc)) from None
    used = harness_field_uses(folder, name)
    if used and not drop_values:
        raise TypesEditError(
            f"{name} holds values ({'; '.join(used)}); say that they go too, or keep the field."
        )
    plan = Plan(types)
    _types_write(plan, config_dir, before)
    _harness_refield(plan, folder, name, None)
    return plan
