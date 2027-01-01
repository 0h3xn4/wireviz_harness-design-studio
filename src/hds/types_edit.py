# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Rename, change or remove a block type, model, interface type, harness kind, pin termination or
pigtail colour code of a project, and carry the change through every file that uses it.

The names live in `config/types.json` (`hds.vocabulary`); the files use them: the block diagram
`system.blocks.yaml` (block `type`, `models`, interface `type`), the sidecars of the harnesses
(`harness.kind`, the `termination` of each pin, the `pigtail` of each connector, R94), the
kind folders of the config
(`config/kinds/<KIND>/`) and the `references` of `config/workmanship.json` (a pin termination is
a process there, E2E-H-08). A rename changes
all of them in one go, so that nothing is left behind with the old name:

- `plan_rename(folder, config_dir, section, old, new)`: `old` becomes `new` everywhere. When
  `new` is already a name of the section, the two become one (a merge); a merge of two harness
  kinds that differ in *Takes a box connector alone* says so (HF9-07).
- `plan_remove(folder, config_dir, section, key, replacement)`: the entry goes (a shipped one is
  hidden: the tool keeps it). A name that a file still uses is not removed without a
  `replacement`, which then takes its place everywhere (as a rename onto it).
- `plan_change(config_dir, types, pictures)`: the texts, colours, pictures, `models` and
  `hidden` of the entries, and the joint name prefix (`joint_prefix`, R104 TPL-21):
  `config/types.json` changes, and each new team picture of
  `pictures` (file name -> SVG bytes) is written to `config/icons/` (R36). The plan names each
  changed entry of the file and says when the rest is written again in the standard layout
  (HF9-18), and what a tick or untick of *Takes a box connector alone* does (HF9-03).

- `plan_field_rename(folder, config_dir, section, key, old, new)` and `plan_field_remove(...)`
  (roadmap R48): an own field of a block type or interface type gets a new name, or goes; the
  values under `fields:` of the blocks or interfaces of that type in the block diagram follow
  (a removal of a field that holds values needs `drop_values`, so that no value goes unasked).
- `plan_field_change(folder, config_dir, section, key, new)`: a field is added, or its unit,
  kind or sum changes. No value is converted; the plan names each value whose meaning changes
  (`Unit of Power (pcdu): W -> kW. 1 block holds a value, kept as typed: PCDU 6.5`), HF3-08.
- `plan_harness_field_rename(folder, config_dir, old, new)` and `plan_harness_field_remove(...)`
  (roadmap R74): an own field of the harnesses (`harness_fields`) gets a new name, or goes; the
  values under `harness.fields` of the sidecars follow (a removal of a field that holds values
  needs `drop_values`). A rename changes only the key in the sidecar (its comments stay); a
  removal writes the sidecar again without the value.

A field of the same name may be defined on several types (*Power* on each block type). A rename
or a change acts on the one type, and the plan says which other types keep theirs; with
`all_types` it acts on each type of the section that has the field (`same_field_types`).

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
    blocks_text,
    field_value,
    load_blocks,
    number_text,
)
from hds.config import KINDS_DIR
from hds.files import atomic_write, atomic_write_bytes
from hds.meta import MetaError, dump_meta, meta_from_text
from hds.newer_files import OLDER_CATEGORY
from hds.vocabulary import (
    SECTIONS,
    TYPES_FILE,
    TYPES_LABEL,
    FieldDef,
    Types,
    TypesError,
    dump_types,
    item,
    load_types,
    remove_field,
    remove_harness_field,
    rename_field,
    rename_harness_field,
    section_of_kind,
    with_fields,
)
from hds.vocabulary import remove as remove_entry
from hds.vocabulary import rename as rename_entry

SIDECAR_SUFFIX = ".meta.yaml"
KIND_SECTIONS = ("models", "harness_kinds")  # their names are harness kinds too
SHARED_RULE = "box-connector-shared"  # the rule that counts the kinds that take a box alone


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


def _pigtail_nodes(text: str) -> list[tuple[str, yaml.ScalarNode]]:
    """(connector, node of the value) of each connector `pigtail` in the sidecar text (R94)."""
    try:
        root = yaml.compose(text, Loader=yaml.SafeLoader)
    except yaml.YAMLError:
        return []
    if not isinstance(root, yaml.MappingNode):
        return []
    out: list[tuple[str, yaml.ScalarNode]] = []
    for key, value in root.value:
        if getattr(key, "value", None) != "connectors" or not isinstance(value, yaml.MappingNode):
            continue
        for ck, cv in value.value:
            if not isinstance(cv, yaml.MappingNode):
                continue
            for fk, fv in cv.value:
                if getattr(fk, "value", None) == "pigtail" and isinstance(fv, yaml.ScalarNode):
                    out.append((str(ck.value), fv))
    return out


def sidecar_pigtails(text: str) -> list[tuple[str, str]]:
    """(connector, pigtail colour code) of each connector of the sidecar text that names one."""
    return [(c, str(yaml.safe_load(_value(text, n)))) for c, n in _pigtail_nodes(text)]


def repigtail_text(text: str, old: str, new: str) -> tuple[str, int]:
    """The sidecar text with each connector `pigtail` `old` written as `new` (only those values
    change), and the number of connectors changed."""
    nodes = [n for _c, n in _pigtail_nodes(text) if yaml.safe_load(_value(text, n)) == old]
    for n in sorted(nodes, key=lambda x: x.start_mark.index, reverse=True):
        text = text[: n.start_mark.index] + _scalar(new) + text[n.end_mark.index :]
    return text, len(nodes)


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
    if section == "colour_codes":
        for p in sidecars(Path(folder)):
            try:
                cons = [c for c, k in sidecar_pigtails(p.read_text(encoding="utf-8")) if k == key]
            except (OSError, UnicodeDecodeError, yaml.YAMLError):
                continue
            if cons:
                out.append(f"{p.name}: pigtail of {', '.join(cons)}")
    if section in KIND_SECTIONS:
        for p in sidecars(Path(folder)):
            if _kind_of(p) == key:
                out.append(f"{p.name}: harness.kind")
        if config_dir is not None and (Path(config_dir) / KINDS_DIR / key).is_dir():
            out.append(f"config/{KINDS_DIR}/{key}/")
    return out


#: what a name of each section is, in words (`dropped_names`)
SECTION_WORDS = {
    "block_types": "block type",
    "models": "model",
    "interface_types": "interface type",
    "harness_kinds": "harness kind",
    "terminations": "termination",
    "colour_codes": "pigtail colour code",
}


def _known(types: Types, section: str) -> set[str]:
    if section == "harness_kinds":
        return set(types.kind_keys())  # the models are harness kinds too
    if section == "models":
        return set(types.model_keys())
    if section == "block_types":
        return {x.key for x in types.block_types}
    if section == "interface_types":
        return {x.key for x in types.interface_types}
    if section == "terminations":
        return set(types.termination_keys())
    return set(types.colour_code_keys())


def _count_text(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def used_names(folder: Path, types: Types) -> dict[tuple[str, str], str]:
    """Each name of `config/types.json` that the project folder uses, (section, name) -> where,
    in words (`4 blocks`, `114 pins in 3 sidecars`). The harness kinds of the sidecars are under
    `harness_kinds`, the models of the blocks under `models`. A file that cannot be read is left
    out."""
    counts: dict[tuple[str, str], list[int]] = {}

    def add(section: str, name: str, n: int = 1, files: int = 0) -> None:
        got = counts.setdefault((section, name), [0, 0])
        got[0] += n
        got[1] += files

    try:
        d = _diagram(Path(folder), types)
    except (OSError, ValueError):
        d = None
    if d is not None:
        for b in d.blocks:
            add("block_types", b.type)
            for m in b.models:
                add("models", m)
        for i in d.interfaces:
            add("interface_types", i.type)
    for p in sidecars(Path(folder)):
        try:
            text = p.read_text(encoding="utf-8")
            node = _kind_node(text)
            kind = _value_text(text, node) if node is not None else ""
            terms = sidecar_terminations(text)
            tails = sidecar_pigtails(text)
        except (OSError, UnicodeDecodeError, yaml.YAMLError):
            continue
        if kind:
            add("harness_kinds", kind)
        for name in dict.fromkeys(t for _c, _p, t in terms):
            add("terminations", name, sum(t == name for _c, _p, t in terms), 1)
        for name in dict.fromkeys(k for _c, k in tails):
            add("colour_codes", name, sum(k == name for _c, k in tails), 1)
    words = {
        "block_types": "block",
        "models": "block",
        "interface_types": "interface",
        "terminations": "pin",
        "colour_codes": "connector",
    }
    out: dict[tuple[str, str], str] = {}
    for (section, name), (n, files) in counts.items():
        if section == "harness_kinds":
            out[(section, name)] = _count_text(n, "sidecar")  # harness.kind, one per sidecar
        elif files:
            out[(section, name)] = (
                f"{_count_text(n, words[section])} in {_count_text(files, 'sidecar')}"
            )
        else:
            out[(section, name)] = _count_text(n, words[section])
    return out


def dropped_names(folder: Path, before: Types, after: Types) -> list[tuple[str, str, str]]:
    """The names that the project folder uses, that `before` (the types of now) knows and
    `after` (the types of a file that would replace `config/types.json`, such as the one of a
    team standard) does not: (section word, name, where) each, in the order of `SECTIONS`
    (E2E-H-09: a standard replaced the file without a word, and Check then found unknown
    terminations and kinds)."""
    used = used_names(folder, before)
    out = []
    for section in SECTIONS:
        was, now = _known(before, section), _known(after, section)
        for (s, name), where in used.items():
            if s == section and name in was and name not in now:
                out.append((SECTION_WORDS[section], name, where))
    return out


def _value_text(text: str, node: yaml.ScalarNode) -> str:
    value = yaml.safe_load(_value(text, node))
    return "" if value is None else str(value)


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


MAX_ENTRY_LINES = 8  # the changed entries of config/types.json named one by one (HF9-18)
NOT_SET = "(not set)"


def _leaves(value: object, path: str, out: dict[str, object]) -> None:
    if isinstance(value, dict) and value:
        for k, v in value.items():
            _leaves(v, f"{path}.{k}" if path else str(k), out)
    elif path:  # a file with nothing in it yet (no types.json) is no entry (PRW-24)
        out[path] = value


def _shown(value: object) -> str:
    text = json.dumps(value, ensure_ascii=False)
    return text if len(text) <= 40 else text[:39] + "…"


def changed_entries(before: Types, after: Types) -> list[str]:
    """The entries of `config/types.json` that differ between `before` and `after`, one line
    each, as the file names them (`harness_kinds.Bench.alone_on_box: true -> (not set)`), so
    that a reviewer finds the one change in a file written in full (HF9-18)."""
    a: dict[str, object] = {}
    b: dict[str, object] = {}
    _leaves(json.loads(dump_types(before)), "", a)
    _leaves(json.loads(dump_types(after)), "", b)
    out = []
    for key in dict.fromkeys([*a, *b]):
        old = _shown(a[key]) if key in a else NOT_SET
        new = _shown(b[key]) if key in b else NOT_SET
        if old != new:
            out.append(f"{key}: {old} -> {new}")
    return out


def _entry_lines(plan: Plan, config_dir: Path, before: Types) -> None:
    """Name the changed entries of `config/types.json` (at most MAX_ENTRY_LINES), and say when
    the file is written in the standard layout of the tool, so that a comparison of the file
    shows more lines than the change (HF9-18)."""
    changed = changed_entries(before, plan.types)
    plan.lines += [f"{TYPES_LABEL}: {line}" for line in changed[:MAX_ENTRY_LINES]]
    if len(changed) > MAX_ENTRY_LINES:
        plan.lines.append(f"{TYPES_LABEL}: … and {len(changed) - MAX_ENTRY_LINES} more entries")
    path = Path(config_dir) / TYPES_FILE
    try:
        layout = path.is_file() and path.read_text(encoding="utf-8") != dump_types(before)
    except (OSError, UnicodeDecodeError):
        layout = False
    if layout:
        plan.lines.append(
            f"{TYPES_LABEL}: the other entries are written in the standard layout, with the "
            "same meaning, so a comparison of the file shows more lines than these changes"
        )


def _alone_lines(plan: Plan, before: Types) -> None:
    """What a change of *Takes a box connector alone* on a kind does (HF9-03): the person who
    unticks it reads that the rule box-connector-shared stops for that kind."""
    for k in plan.types.kind_keys():
        if before.kind(k) is None or before.alone_on_box(k) == plan.types.alone_on_box(k):
            continue
        if plan.types.alone_on_box(k):
            effect = f"now give the warning {SHARED_RULE}"
        else:
            effect = (
                f"no longer give the warning {SHARED_RULE} (the rule reports it as not checked)"
            )
        plan.lines.append(f"{k}: two {k} harnesses on one box connector {effect}")


def _merge_alone_line(plan: Plan, folder: Path, before: Types, old: str, new: str) -> None:
    """A kind renamed onto a kind that differs in *Takes a box connector alone* (a merge,
    HF9-07): its harnesses take the tick of the other kind, so the plan says so."""
    was, now = before.alone_on_box(old), plan.types.alone_on_box(new)
    if was == now:
        return
    n = sum(_kind_of(p) == old for p in sidecars(folder))
    harnesses = "1 harness" if n == 1 else f"{n} harnesses"
    if was:
        plan.lines.append(
            f"{old} took a box connector alone and {new} does not: {SHARED_RULE} no longer "
            f"counts its {harnesses} (tick Takes a box connector alone on {new} to keep it)"
        )
    else:
        plan.lines.append(
            f"{new} takes a box connector alone and {old} did not: {SHARED_RULE} now counts its "
            f"{harnesses} too"
        )


def _carry(
    plan: Plan, folder: Path, config_dir: Path | None, section: str, old: str, new: str
) -> None:
    """Add to `plan` the files that use `old` of `section`, with `new` in its place."""
    d = _diagram(folder, plan.types)
    if d is not None:
        after = _renamed_diagram(d, section, old, new)
        if after != d:
            plan.writes[blocks_path(folder)] = blocks_text(after, blocks_path(folder))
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
        _carry_workmanship(plan, config_dir, old, new)
        return
    if section == "colour_codes":
        for p in sidecars(folder):
            retext, n = repigtail_text(p.read_text(encoding="utf-8"), old, new)
            if n:
                plan.writes[p] = retext
                cons = "connector" if n == 1 else "connectors"
                plan.lines.append(f"{p.name}: pigtail {old} -> {new} ({n} {cons})")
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


WORKMANSHIP_FILE = "workmanship.json"  # its `references` are keyed by process (R97)
REFERENCES, SOURCES = "references", "_sources"


def workmanship_files(config_dir: Path | None) -> list[Path]:
    """The `workmanship.json` of the config folder and of each of its kind folders."""
    if config_dir is None:
        return []
    top = Path(config_dir)
    found = [top / WORKMANSHIP_FILE]
    kinds = top / KINDS_DIR
    if kinds.is_dir():
        found += sorted(p / WORKMANSHIP_FILE for p in kinds.iterdir() if p.is_dir())
    return [p for p in found if p.is_file()]


def rereference_text(text: str, old: str, new: str) -> tuple[str | None, str]:
    """The text of a `workmanship.json` with the reference of the process `old` under `new`
    (E2E-H-08: a renamed termination lost its reference, and the Workmanship sheet of the plan
    showed `to fill in`), and what happened in words. The key keeps its place; its source
    (`_sources.references.<old>`) follows. When the file has a reference of `new` already (a
    merge), that one stays and the one of `old` goes. (None, "") when the file has no
    reference of `old`. Raises `ValueError` for a file that is not a JSON object."""
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("the file holds no JSON object")
    refs = data.get(REFERENCES)
    if not isinstance(refs, dict) or old not in refs:
        return None, ""
    merged = new in refs
    if merged:
        what = (
            f"reference of {old} dropped, {new} keeps its own (the same text)"
            if refs[old] == refs[new]
            else f"reference of {old} dropped, {new} keeps its own ({old} had: {refs[old]})"
        )
        data[REFERENCES] = {k: v for k, v in refs.items() if k != old}
    else:
        what = f"reference of {old} -> {new}"
        data[REFERENCES] = {(new if k == old else k): v for k, v in refs.items()}
    sources = data.get(SOURCES)
    was, now = f"{REFERENCES}.{old}", f"{REFERENCES}.{new}"
    if isinstance(sources, dict) and was in sources:
        if merged or now in sources:
            data[SOURCES] = {k: v for k, v in sources.items() if k != was}
        else:
            data[SOURCES] = {(now if k == was else k): v for k, v in sources.items()}
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n", what


def _carry_workmanship(plan: Plan, config_dir: Path | None, old: str, new: str) -> None:
    """Add to `plan` the `workmanship.json` files whose reference of the termination `old`
    goes to `new` (E2E-H-08). A file that cannot be read is named and left as it is."""
    top = Path(config_dir) if config_dir is not None else None
    for path in workmanship_files(config_dir):
        label = f"config/{path.relative_to(top).as_posix()}" if top is not None else path.name
        try:
            text, what = rereference_text(path.read_text(encoding="utf-8"), old, new)
        except (OSError, UnicodeDecodeError, ValueError):
            plan.lines.append(
                f"{label}: not read, left as it is (change the reference of {old} there by hand)"
            )
            continue
        if text is not None:
            plan.writes[path] = text
            plan.lines.append(f"{label}: {what}")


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
        if section in KIND_SECTIONS:
            _merge_alone_line(plan, folder, before, old, new)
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
    if plan.writes and config_dir is not None:
        _entry_lines(plan, config_dir, before)
        _alone_lines(plan, before)
    if types.joint_prefix != before.joint_prefix:  # R104 TPL-21
        old, new = before.joint_prefix, types.joint_prefix
        plan.lines.append(
            f"New solder joints are named {new}1, {new}2, … (before: {old}1, {old}2, …); the "
            "joints of the harnesses keep their names"
        )
    if not any(t.category for t in before.interface_types) and any(
        t.category for t in types.interface_types
    ):  # the first category: say what it does to a colleague on an older seat (UPG-11)
        plan.lines.append(OLDER_CATEGORY)
    if types.splice_prefix != before.splice_prefix:  # R111
        old, new = before.splice_prefix, types.splice_prefix
        plan.lines.append(
            f"New splices are named {new}1, {new}2, … (before: {old}1, {old}2, …); the splices "
            "of the harnesses keep their names"
        )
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


def same_field_types(types: Types, section: str, key: str, name: str) -> list[str]:
    """The other types of `section` (not `key`) that define a field named `name`."""
    items = types.block_types if section == "block_types" else types.interface_types
    return [x.key for x in items if x.key != key and any(f.name == name for f in x.fields)]


def _item_name(x: Block | Interface) -> str:
    return x.name if isinstance(x, Block) else x.id


def _value_lines(
    folder: Path, types: Types, section: str, key: str, old: FieldDef, new: FieldDef
) -> list[str]:
    """The lines that name the values of the field `old` of the items of type `key` whose
    meaning changes with `new` (another unit, or a number that becomes a text or the other way
    round). The values are kept as typed; none is converted (HF3-08)."""
    d = _diagram(folder, types)
    held = [
        (x, v)
        for x in (_typed_items(d, section, key) if d is not None else [])
        if (v := field_value(x.fields, old.name)) is not None
    ]
    what = "block" if section == "block_types" else "interface"
    n = len(held)
    items = ", ".join(
        f"{_item_name(x)} {number_text(v) if isinstance(v, (int, float)) else v}" for x, v in held
    )
    hold = f"{n} {what} holds a value" if n == 1 else f"{n} {what}s hold a value"
    lines = []
    if old.unit != new.unit:
        lines.append(
            f"Unit of {old.name} ({key}): {old.unit or 'none'} -> {new.unit or 'none'}. "
            + (f"{hold}, kept as typed: {items}" if n else f"No {what} holds a value")
        )
    if old.number != new.number and n:
        now = "a number" if new.number else "a text"
        after = (
            "a text value shows as a problem (field-not-number)"
            if new.number
            else "no longer added up"
        )
        lines.append(
            f"{old.name} ({key}) now holds {now}. {hold}, kept as typed ({after}): {items}"
        )
    elif old.sum and not new.sum and n:
        lines.append(f"{old.name} ({key}) is no longer added up per subsystem: {hold}: {items}")
    return lines


def _others_note(plan: Plan, types: Types, section: str, key: str, name: str, what: str) -> None:
    others = same_field_types(types, section, key, name)
    if others:
        kinds = "block types" if section == "block_types" else "interface types"
        plan.lines.append(
            f"Note: {len(others)} other {kinds} have a field {name} ({', '.join(others)}); {what}"
        )


def plan_field_change(
    folder: Path,
    config_dir: Path | None,
    section: str,
    key: str,
    new: FieldDef,
    all_types: bool = False,
) -> Plan:
    """The plan of a new field `new` of the type `key`, or of a change of its unit, kind or sum
    (the field of that name); with `all_types` the field of that name of each other type of
    `section` changes the same way. Each value whose meaning changes is named (HF3-08)."""
    folder = Path(folder)
    before = load_types(config_dir)
    keys = [key, *(same_field_types(before, section, key, new.name) if all_types else [])]
    types = before
    lines: list[str] = []
    try:
        for k in keys:
            x = item(types, section, k)
            if x is None:
                raise TypesError(f"{k}: no {section} entry of that name (types list shows them).")
            now = list(getattr(x, "fields", ()))
            old = next((f for f in now if f.name == new.name), None)
            if old is None:
                got = [*now, new]
            else:
                got = [new if f.name == new.name else f for f in now]
                lines += _value_lines(folder, before, section, k, old, new)
            types = with_fields(types, section, k, got)
    except TypesError as exc:
        raise TypesEditError(str(exc)) from None
    plan = Plan(types)
    _types_write(plan, config_dir, before)
    if plan.writes:
        plan.lines += lines
        if not all_types:
            _others_note(plan, before, section, key, new.name, "they keep theirs as they are.")
    return plan


def _refield(
    plan: Plan, folder: Path, section: str, keys: tuple[str, ...], old: str, new: str | None
) -> None:
    """Add the block diagram to `plan` with the field `old` of the items of the types `keys`
    named `new` (None: taken out)."""
    d = _diagram(folder, plan.types)
    if d is None:
        return

    def change(x: Block | Interface) -> Block | Interface:
        if x.type not in keys or field_value(x.fields, old) is None:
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
        plan.writes[blocks_path(folder)] = blocks_text(after, blocks_path(folder))
        what = "renamed" if new is not None else "taken out"
        values = "value" if n == 1 else "values"
        plan.lines.append(f"{FILE_NAME}: {n} {values} of {old} {what}")


def plan_field_rename(
    folder: Path,
    config_dir: Path | None,
    section: str,
    key: str,
    old: str,
    new: str,
    all_types: bool = False,
) -> Plan:
    """The plan of the rename of the field `old` of the type `key` (`block_types` or
    `interface_types`) to `new`, with the values of the block diagram; with `all_types` the
    field `old` of each other type of `section` is renamed too."""
    folder = Path(folder)
    before = load_types(config_dir)
    keys = (key, *(same_field_types(before, section, key, old) if all_types else ()))
    types = before
    try:
        for k in keys:
            types = rename_field(types, section, k, old, new)
    except TypesError as exc:
        raise TypesEditError(str(exc)) from None
    plan = Plan(types)
    _types_write(plan, config_dir, before)
    if new != old:
        _refield(plan, folder, section, keys, old, new)
        if not all_types:
            _others_note(
                plan,
                before,
                section,
                key,
                old,
                f"they keep the name {old}, so the lists and plans get a column of each name.",
            )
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
    _refield(plan, folder, section, (key,), name, None)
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


def lines_of(plan: Plan, dry_run: bool = False) -> Iterator[str]:
    """The lines of `plan`; with `dry_run` the line of config/types.json says that it would be
    written (DOCS-31: a dry run printed `config/types.json: written`)."""
    written = f"{TYPES_LABEL}: written"
    for line in plan.lines or ["nothing to change"]:
        yield f"{TYPES_LABEL}: would be written" if dry_run and line == written else line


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
