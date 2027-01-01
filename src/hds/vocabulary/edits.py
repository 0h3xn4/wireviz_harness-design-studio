# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The edits of the names of a project: each returns new types (`put`, `remove`, `rename`, the
colours, lines and own fields of a type, the own fields of the harnesses); `hds.types_edit`
carries them through the files."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace

from hds.file_names import device_name_message, windows_device
from hds.vocabulary.base import (
    HARNESS_FIELDS,
    SECTIONS,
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
)
from hds.vocabulary.reading import (
    _label,
    check_name,
    read_category,
    read_colours,
    read_harness_field,
    read_lines,
    read_shield,
)

# ---- edits (each returns new types; `hds.types_edit` carries them through the files) ---------
Item = BlockType | InterfaceType | Named | Termination | ColourCode


def _items(types: Types, section: str) -> tuple[Item, ...]:
    if section == "block_types":
        return types.block_types
    if section == "interface_types":
        return types.interface_types
    if section == "models":
        return types.models
    if section == "harness_kinds":
        return types.own_kinds
    if section == "terminations":
        return types.terminations
    if section == "colour_codes":
        return types.colour_codes
    raise TypesError(f"{section}: not a section; the sections are {', '.join(SECTIONS)}.")


def _with(types: Types, section: str, items: Iterable[Item]) -> Types:
    got = tuple(items)
    if section == "block_types":
        return replace(types, block_types=tuple(x for x in got if isinstance(x, BlockType)))
    if section == "interface_types":
        return replace(types, interface_types=tuple(x for x in got if isinstance(x, InterfaceType)))
    if section == "terminations":
        return replace(types, terminations=tuple(x for x in got if isinstance(x, Termination)))
    if section == "colour_codes":
        return replace(types, colour_codes=tuple(x for x in got if isinstance(x, ColourCode)))
    named = tuple(x for x in got if isinstance(x, Named))
    if section == "models":
        return replace(types, models=named)
    return replace(types, own_kinds=named)


def section_of_kind(types: Types, key: str) -> str:
    """The section that holds the harness kind `key`: `models` for a model (each model is a
    kind), else `harness_kinds`."""
    return "models" if types.model(key) is not None else "harness_kinds"


def item(types: Types, section: str, key: str) -> Item | None:
    return next((x for x in _items(types, section) if x.key == key), None)


def _check_folder_name(section: str, key: str) -> None:
    """A new model or harness kind is also a folder name (`config/kinds/<kind>/`): refuse one
    that Windows keeps for a device. A types.json that holds one already still opens."""
    if section in ("models", "harness_kinds") and windows_device(key) is not None:
        raise TypesError(f"{section}.{key}: {device_name_message(key)}")


def _case_twin(types: Types, section: str, key: str, old: str | None = None) -> None:
    """HF6-19 (D11): refuse a new key that equals an entry of the section apart from case
    (`eqm` beside `EQM`), since models and types are compared exactly. Models and harness kinds
    are one name space. `old` is the entry being renamed (`fm` to `FM` is fine). A types.json
    that holds such a pair already still opens."""
    kinds = ("models", "harness_kinds")
    for s in kinds if section in kinds else (section,):
        for x in _items(types, s):
            if x.key not in (key, old) and x.key.casefold() == key.casefold():
                raise TypesError(
                    f"{section}.{key}: {x.key} is there already ({s}), the same name in other "
                    f"case; use {x.key} or give another name."
                )


def put(types: Types, section: str, new: Item) -> Types:
    """The types with the entry `new` of `section`: in place of the entry of the same key, else
    added at the end. The key is checked as a name of the section."""
    check_name(f"{section}.{new.key}", new.key, kind=section in ("models", "harness_kinds"))
    items = list(_items(types, section))
    keys = [x.key for x in items]
    if new.key not in keys:
        _check_folder_name(section, new.key)
        _case_twin(types, section, new.key)
    if new.key in keys:
        items[keys.index(new.key)] = new
    else:
        items.append(new)
    return _with(types, section, items)


def remove(types: Types, section: str, key: str) -> Types:
    """The types without the entry `key`: a shipped entry is hidden (the tool keeps it), an own
    entry goes."""
    x = item(types, section, key)
    if x is None:
        raise TypesError(f"{key}: {section} has no entry of that name.")
    if x.shipped:
        return put(types, section, replace(x, hidden=True))
    out = _with(types, section, (y for y in _items(types, section) if y.key != key))
    if section in ("models", "harness_kinds") and key not in out.kind_keys():
        out = _rekind_fields(out, key, None)
    return out


def _rekind_fields(types: Types, old: str, new: str | None) -> Types:
    """The types with the harness kind `old` in the `kinds` of the harness fields named `new`
    (None: taken out; a field that had only that kind goes too, as no harness has it now)."""
    out: list[HarnessField] = []
    for f in types.harness_fields:
        if old not in f.kinds:
            out.append(f)
            continue
        named = [new if k == old else k for k in f.kinds]
        kinds = tuple(dict.fromkeys(k for k in named if k is not None))
        if kinds:
            out.append(replace(f, kinds=kinds))
    return replace(types, harness_fields=tuple(out))


def rename(types: Types, section: str, old: str, new: str) -> Types:
    """The types with the entry `old` named `new`, in its place. A shipped entry stays hidden
    and its copy takes the new key (with its text, unless the text was the key). When `new` is
    already an entry, the two become one: `old` goes (hidden when shipped). A model takes its
    harness kind entry of the same key along. A shipped entry that was hidden and takes `old`
    in (a rename back, REC-14) is shown again: the things that used `old` use it now."""
    x = item(types, section, old)
    if x is None:
        raise TypesError(f"{old}: {section} has no entry of that name.")
    check_name(f"{section}.{new}", new, kind=section in ("models", "harness_kinds"))
    if new == old:
        return types
    if item(types, section, new) is None:
        _check_folder_name(section, new)
        _case_twin(types, section, new, old)
    target = item(types, section, new)
    if target is not None:
        out = remove(types, section, old)
        if target.shipped and target.hidden:
            out = put(out, section, replace(target, hidden=False))
    else:
        moved = replace(x, key=new, shipped=False, hidden=False)
        if x.name == old:
            moved = replace(moved, name=new)
        if isinstance(moved, BlockType) and not x.shipped:
            moved = replace(moved, new_name=_new_name(moved.name))
        items = list(_items(types, section))
        at = [y.key for y in items].index(old)
        if x.shipped:
            items[at] = replace(x, hidden=True)
            items.append(moved)
        else:
            items[at] = moved
        out = _with(types, section, items)
    if section == "models" and item(out, "harness_kinds", old) is not None:
        out = rename(out, "harness_kinds", old, new)
    if section in ("models", "harness_kinds"):
        out = _rekind_fields(out, old, new)
    return out


def with_alone_on_box(types: Types, kind: str, alone: bool) -> Types:
    """The types with the harness kind `kind` marked as taking a box connector alone or not
    (roadmap R141, `Types.alone_on_box`), on its `harness_kinds` entry. A model without one
    gets one (with the text of the kind as the tool shows it, "PFM harness"). A value that the
    kind has by default (true for a model, false for another kind) is not written, so the file
    keeps only the team's own choices."""
    if kind not in types.kind_keys():
        raise TypesError(
            f"{kind}: the project has no harness kind of that name (the kinds are "
            f"{', '.join(types.kind_keys())})."
        )
    value = None if alone == (types.model(kind) is not None) else alone
    own = item(types, "harness_kinds", kind)
    if isinstance(own, Named):
        return put(types, "harness_kinds", replace(own, alone_on_box=value))
    if value is None:
        return types  # a model, counted as it is by default
    shown = types.kind(kind)  # a model with no kind entry: its kind as the tool shows it
    assert shown is not None
    return put(types, "harness_kinds", replace(shown, shipped=False, alone_on_box=value))


def with_colours(
    types: Types, key: str, colours: Iterable[str], source: str | None = None
) -> Types:
    """The types with the colours of the pigtail colour code `key` set (R94), pin 1 first; a code
    that is not there is added. `source` (None: kept) says where the list comes from. The colours
    are checked as `read_colours` checks them."""
    x = item(types, "colour_codes", key)
    base = x if isinstance(x, ColourCode) else ColourCode(key, key)
    got = read_colours("colours", list(colours))
    text = base.source if source is None else source.strip()
    if text:
        _label("source", text)
    return put(types, "colour_codes", replace(base, colours=got, source=text))


def with_lines(types: Types, key: str, lines: Iterable[str]) -> Types:
    """The types with the lines of the interface type `key` set (R71; none: not checked). The
    names are checked as `read_lines` checks them."""
    x = item(types, "interface_types", key)
    if not isinstance(x, InterfaceType):
        raise TypesError(f"{key}: interface_types has no entry of that name.")
    return put(types, "interface_types", replace(x, lines=read_lines("lines", list(lines))))


def with_category(types: Types, key: str, category: str | None) -> Types:
    """The types with the category of the links of the interface type `key` set (D5: a name of
    config/segregation.json; None: not said), checked as `read_category` checks it."""
    x = item(types, "interface_types", key)
    if not isinstance(x, InterfaceType):
        raise TypesError(f"{key}: interface_types has no entry of that name.")
    return put(types, "interface_types", replace(x, category=read_category("category", category)))


def with_shield(types: Types, key: str, shield: str | None) -> Types:
    """The types with the shield that a link of the interface type `key` must have set (R145:
    `overall`, `pairs`; None: not checked), checked as `read_shield` checks it."""
    x = item(types, "interface_types", key)
    if not isinstance(x, InterfaceType):
        raise TypesError(f"{key}: interface_types has no entry of that name.")
    return put(types, "interface_types", replace(x, shield=read_shield("shield", shield)))


# ---- the own fields of a type (R48; `hds.types_edit` carries a rename through the diagram) ----
FIELD_SECTIONS = ("block_types", "interface_types")


def _typed(types: Types, section: str, key: str) -> BlockType | InterfaceType:
    if section not in FIELD_SECTIONS:
        raise TypesError(f"{section}: only block types and interface types have fields.")
    x = item(types, section, key)
    if not isinstance(x, (BlockType, InterfaceType)):
        raise TypesError(f"{key}: {section} has no entry of that name.")
    return x


def with_fields(types: Types, section: str, key: str, fields: Iterable[FieldDef]) -> Types:
    """The types with the fields of the type `key` of `section` set to `fields` (checked: names
    of the files, each once, a sum only on a number field)."""
    x = _typed(types, section, key)
    got = tuple(fields)
    for f in got:
        check_name(f"{section}.{key}.fields", f.name)
        if f.unit:
            _label(f"{section}.{key}.fields.{f.name}.unit", f.unit)
        if f.sum and not f.number:
            raise TypesError(f"{f.name}: only a number field can be added up.")
    names = [f.name for f in got]
    twice = next((n for n in names if names.count(n) > 1), None)
    if twice is not None:
        raise TypesError(f"{key}: the type has the field {twice} twice.")
    return put(types, section, replace(x, fields=got))


def rename_field(types: Types, section: str, key: str, old: str, new: str) -> Types:
    """The types with the field `old` of the type `key` named `new`, in its place."""
    x = _typed(types, section, key)
    if not any(f.name == old for f in x.fields):
        raise TypesError(f"{old}: the type {key} has no field of that name.")
    if new != old and any(f.name == new for f in x.fields):
        raise TypesError(f"{new}: the type {key} has a field of that name already.")
    return with_fields(
        types, section, key, (replace(f, name=new) if f.name == old else f for f in x.fields)
    )


def remove_field(types: Types, section: str, key: str, name: str) -> Types:
    x = _typed(types, section, key)
    if not any(f.name == name for f in x.fields):
        raise TypesError(f"{name}: the type {key} has no field of that name.")
    return with_fields(types, section, key, (f for f in x.fields if f.name != name))


def field_text(value: str | int | float | None, unit: str = "") -> str:
    """The value of an own field as a cell: `412.5 g`, `SN-0042`; "" for no value."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    text = f"{round(float(value), 6):.6f}".rstrip("0").rstrip(".")
    text = "0" if text in ("", "-0") else text
    return f"{text} {unit}" if unit else text


# ---- the own fields of the harnesses (R74; `hds.types_edit` carries a rename to the sidecars) --
def with_harness_fields(types: Types, fields: Iterable[HarnessField]) -> Types:
    """The types with the own fields of the harnesses set to `fields` (checked: names of the
    files, each once, no sum, each kind a harness kind of the types)."""
    got = tuple(fields)
    kinds = types.kind_keys()
    for f in got:
        read_harness_field(f"{HARNESS_FIELDS}.{f.name}", f.to_dict(), kinds)
        if f.sum:
            raise TypesError(f"{f.name}: a field of the harnesses is not added up.")
    names = [f.name for f in got]
    twice = next((n for n in names if names.count(n) > 1), None)
    if twice is not None:
        raise TypesError(f"The harnesses have the field {twice} twice.")
    return replace(types, harness_fields=got)


def rename_harness_field(types: Types, old: str, new: str) -> Types:
    """The types with the harness field `old` named `new`, in its place."""
    if types.harness_field(old) is None:
        raise TypesError(f"{old}: the harnesses have no field of that name.")
    if new != old and types.harness_field(new) is not None:
        raise TypesError(f"{new}: the harnesses have a field of that name already.")
    return with_harness_fields(
        types, (replace(f, name=new) if f.name == old else f for f in types.harness_fields)
    )


def remove_harness_field(types: Types, name: str) -> Types:
    if types.harness_field(name) is None:
        raise TypesError(f"{name}: the harnesses have no field of that name.")
    return with_harness_fields(types, (f for f in types.harness_fields if f.name != name))
