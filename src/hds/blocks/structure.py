# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The data of the block diagram and what can be asked of it (`_Structure`, the base of
`Diagram`): the file data written, an item looked up, the path and fold of a subsystem, the
models a link needs, the redundant pairs, the own fields and their sums."""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field, replace
from typing import Any

from hds.blocks.base import FORMAT, ID_PREFIX, STRAIGHT, FieldValue, field_value, is_number
from hds.blocks.items import Block, FieldSum, Interface, Subsystem
from hds.vocabulary import SHIPPED, BlockType, FieldDef, InterfaceType, Types


# ---- the diagram --------------------------------------------------------------------------------
@dataclass(frozen=True)
class _Structure:
    """The data of the block diagram and what can be asked of it (roadmap R132): the base of
    `Diagram`, which adds the reading of the file data, the edits and the check."""

    title: str | None = None
    subsystems: tuple[Subsystem, ...] = ()
    blocks: tuple[Block, ...] = ()
    interfaces: tuple[Interface, ...] = ()
    # the block types, models and interface types of the project (`config/types.json`): what a
    # type means (models or not), its name and its look. Not part of the file; edits keep it.
    types: Types = field(default=SHIPPED, compare=False, repr=False)
    lines: str = STRAIGHT  # `LINE_STYLES`: how the interface lines are drawn (a keyword)
    _index: dict[str, Block | Subsystem] = field(
        default_factory=dict, init=False, repr=False, compare=False
    )
    _ids: dict[str, Interface] = field(default_factory=dict, init=False, repr=False, compare=False)
    # `Diagram.check()` of this diagram, once worked out: the head and the commands of the System
    # tab ask it several times per change (LAG2-04)
    _checked: list[Any] = field(default_factory=list, init=False, repr=False, compare=False)
    # what `path`, `children` and `interfaces_of` give, once worked out: a block dropped on a
    # diagram of 400 blocks walked the path of every block for each subsystem, and the links
    # of the diagram for each block (SPD-06, SPD-13)
    _paths: dict[str, tuple[str, ...]] = field(
        default_factory=dict, init=False, repr=False, compare=False
    )
    _held: dict[str | None, tuple[Any, ...]] = field(
        default_factory=dict, init=False, repr=False, compare=False
    )
    _links_of: dict[str, tuple[Interface, ...]] = field(
        default_factory=dict, init=False, repr=False, compare=False
    )

    def __post_init__(self) -> None:
        index: dict[str, Block | Subsystem] = {}
        for s in self.subsystems:
            index.setdefault(s.name, s)
        for b in self.blocks:
            index.setdefault(b.name, b)
        object.__setattr__(self, "_index", index)
        ids: dict[str, Interface] = {}
        for i in self.interfaces:  # the first of an id twice, as the file is read
            ids.setdefault(i.id, i)
        object.__setattr__(self, "_ids", ids)

    # ---- writing --------------------------------------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"format": FORMAT}
        if self.title is not None:
            out["title"] = self.title
        if self.lines != STRAIGHT:
            out["lines"] = self.lines
        if self.subsystems:
            out["subsystems"] = {s.name: s.to_dict() for s in self.subsystems}
        if self.blocks:
            out["blocks"] = {b.name: b.to_dict() for b in self.blocks}
        if self.interfaces:
            out["interfaces"] = [i.to_dict() for i in self.interfaces]
        return out

    # ---- looking things up ----------------------------------------------------------------------
    def block(self, name: str) -> Block | None:
        item = self._index.get(name)
        return item if isinstance(item, Block) else None

    def subsystem(self, name: str) -> Subsystem | None:
        item = self._index.get(name)
        return item if isinstance(item, Subsystem) else None

    def interface(self, iid: str) -> Interface | None:
        return self._ids.get(iid)

    def names(self) -> set[str]:
        """The names of every block and subsystem (one name space)."""
        return {s.name for s in self.subsystems} | {b.name for b in self.blocks}

    def interfaces_of(self, block: str) -> tuple[Interface, ...]:
        """The interfaces of the block, in the order of the file."""
        links = self._links_of
        if not links and self.interfaces:
            by: dict[str, list[Interface]] = {}
            for i in self.interfaces:
                if i.from_block != i.to_block:
                    by.setdefault(i.from_block, []).append(i)
                    by.setdefault(i.to_block, []).append(i)
            links.update({name: tuple(found) for name, found in by.items()})
            links.setdefault("", ())  # worked out (a diagram whose links are all loops)
        return links.get(block, ())

    def between(self, a: str, b: str) -> tuple[Interface, ...]:
        """The interfaces between the blocks `a` and `b` (in either direction)."""
        return tuple(i for i in self.interfaces if i.joins(a, b))

    def partners(self, block: str) -> tuple[str, ...]:
        """The blocks that the block has an interface with, each once, in the order of the file."""
        return tuple(dict.fromkeys(i.other(block) for i in self.interfaces_of(block)))

    def parent_of(self, name: str) -> str | None:
        """The subsystem that holds the block or subsystem `name` (None: at the top, or unknown)."""
        item = self._index.get(name)
        if isinstance(item, Block):
            return item.subsystem
        if isinstance(item, Subsystem):
            return item.parent
        return None

    def in_loop(self, subsystem: str) -> bool:
        """True when the subsystem is inside itself (through its parents)."""
        seen: set[str] = set()
        here = self.parent_of(subsystem)
        while here is not None and self.subsystem(here) is not None and here not in seen:
            if here == subsystem:
                return True
            seen.add(here)
            here = self.parent_of(here)
        return False

    def path(self, name: str) -> tuple[str, ...]:
        """The subsystems that hold `name`, outermost first. An unknown subsystem ends the walk;
        a subsystem in a loop (`check`: subsystem-loop) counts as at the top."""
        done = self._paths.get(name)
        if done is None:
            done = self._paths[name] = self._path(name)
        return done

    def _path(self, name: str) -> tuple[str, ...]:
        if self.subsystem(name) is not None and self.in_loop(name):
            return ()
        out: list[str] = []
        here = self.parent_of(name)
        while here is not None and here not in out and self.subsystem(here) is not None:
            out.append(here)
            if self.in_loop(here):
                break
            here = self.parent_of(here)
        return tuple(reversed(out))

    def fold_of(self, name: str) -> str | None:
        """The outermost folded subsystem that holds the block or subsystem `name` (roadmap
        R59): `name` is not drawn, and the box of that subsystem stands for it. None: `name` is
        drawn (a folded subsystem that no folded subsystem holds is drawn, as its box)."""
        for here in self.path(name):
            sub = self.subsystem(here)
            if sub is not None and sub.folded:
                return here
        return None

    def shown_as(self, name: str) -> str:
        """What the drawing shows for `name`: itself, or the folded subsystem that holds it."""
        return self.fold_of(name) or name

    def children(self, subsystem: str | None) -> tuple[Block | Subsystem, ...]:
        """What the subsystem holds directly (None: the top of the diagram): its subsystems, then
        its blocks, each in the order of the file. A subsystem in a loop, or a block or
        subsystem in an unknown subsystem, is at the top."""

        held = self._held
        if not held:
            by: dict[str | None, list[Block | Subsystem]] = {None: []}
            items: tuple[Block | Subsystem, ...] = (*self.subsystems, *self.blocks)
            for item in items:
                p = self.path(item.name)
                by.setdefault(p[-1] if p else None, []).append(item)
            held.update({name: tuple(items) for name, items in by.items()})
        return held.get(subsystem, ())

    def has_models(self, block: Block) -> bool:
        """Whether the block has models (a flight unit; a type of `config/types.json` with
        `models: true`; a type that no list has when the block lists models)."""
        return self.types.has_models(block.type, block.models)

    def needed_models(self, interface: Interface) -> tuple[str, ...] | None:
        """The models that need a harness for the interface: those that both blocks have, when
        both blocks have models (flight units), in the order of the models of the project. None:
        any one harness will do (one end serves every model: an EGSE, GSE or facility block)."""
        a, b = self.block(interface.from_block), self.block(interface.to_block)
        if a is None or b is None:
            return ()
        if not self.has_models(a) or not self.has_models(b):
            return None
        return self.types.sort_models(m for m in a.models if m in b.models)

    def next_interface_id(self) -> str:
        """The next free id IF-<n> (one above the highest IF-<n> of the diagram)."""
        top = 0
        for i in self.interfaces:
            m = re.fullmatch(rf"{re.escape(ID_PREFIX)}(\d+)", i.id)
            if m:
                top = max(top, int(m.group(1)))
        return f"{ID_PREFIX}{top + 1}"

    def has_layout(self) -> bool:
        """True when every block and every subsystem has its place on the canvas."""
        items: list[Block | Subsystem] = [*self.subsystems, *self.blocks]
        return bool(items) and all(x.box is not None for x in items)

    # ---- redundant pairs (roadmap R72) -----------------------------------------------------
    def redundant_partners(self, iid: str) -> tuple[str, ...]:
        """The ids of the interfaces that form a redundant pair with the interface `iid`, read
        both ways (the key `redundant_with` on either side), each once, in the order of the
        file. An id that names no interface of the diagram is left out (`blocks check` warns)."""
        me = self.interface(iid)
        if me is None:
            return ()
        known = {i.id for i in self.interfaces}
        out = [
            i.id
            for i in self.interfaces
            if i.id != iid and (i.id == me.redundant_with or i.redundant_with == iid)
        ]
        return tuple(x for x in dict.fromkeys(out) if x in known)

    def redundant_pairs(self) -> tuple[tuple[Interface, Interface], ...]:
        """Each redundant pair once, as (the interface that holds `redundant_with`, its
        partner), in the order of the file."""
        out: list[tuple[Interface, Interface]] = []
        seen: set[frozenset[str]] = set()
        for i in self.interfaces:
            other = None if i.redundant_with is None else self.interface(i.redundant_with)
            if other is None or other.id == i.id:
                continue
            key = frozenset((i.id, other.id))
            if key not in seen:
                seen.add(key)
                out.append((i, other))
        return tuple(out)

    # ---- the items, the requirement IDs ---------------------------------------------------------
    def inside(self, subsystem: str) -> tuple[str, ...]:
        """The names of every block and subsystem that the subsystem holds, at any depth (a
        subsystem in a loop holds nothing)."""
        return tuple(
            x.name for x in self.items() if x.name != subsystem and subsystem in self.path(x.name)
        )

    def items(self) -> tuple[Block | Subsystem, ...]:
        """The subsystems, then the blocks, in the order of the file."""
        return (*self.subsystems, *self.blocks)

    def items_with_reqs(self) -> list[tuple[str, str, tuple[str, ...]]]:
        """Each block and interface that names requirement IDs, as (kind, target, IDs): the
        blocks, then the interfaces, each in the order of the file. Kind is `block` or
        `interface`; the target is the block name or the interface id."""
        out: list[tuple[str, str, tuple[str, ...]]] = [
            ("block", b.name, b.reqs) for b in self.blocks if b.reqs
        ]
        out += [("interface", i.id, i.reqs) for i in self.interfaces if i.reqs]
        return out

    # ---- the own fields (R48) -------------------------------------------------------------------
    def fields_of(self, item: Block | Interface) -> tuple[FieldDef, ...]:
        """The fields that the type of `item` gives it (`config/types.json`)."""
        if isinstance(item, Block):
            return self.types.block_fields(item.type)
        return self.types.interface_fields(item.type)

    def field_columns(self, kind: str) -> tuple[FieldDef, ...]:
        """The field columns of the blocks (`kind` `block`) or the interfaces (`interface`): the
        fields of each type that an item uses, in the order of the types, then each value that
        no type of its item lists (as a text field), each name and unit once."""
        items: tuple[Block | Interface, ...] = self.blocks if kind == "block" else self.interfaces
        out: list[FieldDef] = []
        seen: set[tuple[str, str]] = set()
        used = list(dict.fromkeys(x.type for x in items))
        listed = self.types.block_types if kind == "block" else self.types.interface_types
        order = [t.key for t in listed if t.key in used]
        for key in order:
            sample = next(x for x in items if x.type == key)
            for f in self.fields_of(sample):
                if (f.name, f.unit) not in seen:
                    seen.add((f.name, f.unit))
                    out.append(f)
        names = {f.name for f in out}
        for x in items:
            for name, _v in x.fields:
                if name not in names:
                    names.add(name)
                    out.append(FieldDef(name))
        return tuple(out)

    def column_value(self, item: Block | Interface, column: FieldDef) -> FieldValue | None:
        """The value of `item` for the column `column` (None when its type gives the field
        another unit, or it has no value)."""
        own = next((f for f in self.fields_of(item) if f.name == column.name), None)
        if own is not None and own.unit != column.unit:
            return None
        return field_value(item.fields, column.name)

    def field_sums(self, subsystem: str | None = None) -> tuple[FieldSum, ...]:
        """The sums of the number fields with `sum: true` over the blocks of `subsystem` at any
        depth (None: every block of the diagram), one per field name and unit, in the order of
        the block types. A block whose type has the field and that holds no number in it is
        `missing`."""
        if subsystem is None:
            blocks = self.blocks
        else:
            inside = set(self.inside(subsystem))
            blocks = tuple(b for b in self.blocks if b.name in inside)
        return self._add_up(blocks, self.types.block_types)

    def link_sums(self, block: str) -> tuple[FieldSum, ...]:
        """The sums of the number fields with `sum: true` of the interface types over the links of
        `block` (roadmap R60), split by the direction the file draws them in (HF4-11): first the
        links drawn from `block` (`direction` "from"), then the links drawn to it ("to"), each
        only when the block has such a link with the field. So the power a block delivers is
        not added to the power it receives; no physics is guessed, only the file's own `from`
        and `to` are read. One pair per field name and unit, in the order of the interface
        types. A link whose type has the field and that holds no number in it is `missing`;
        `given + missing` is the number of links added up. No limit is checked."""
        links = self.interfaces_of(block)
        listed = self.types.interface_types
        drawn = {
            "from": self._add_up([i for i in links if i.from_block == block], listed),
            "to": self._add_up([i for i in links if i.from_block != block], listed),
        }
        out: list[FieldSum] = []
        for s in self._add_up(links, listed):
            for direction, sums in drawn.items():
                got = next((x for x in sums if (x.name, x.unit) == (s.name, s.unit)), None)
                if got is not None:
                    out.append(replace(got, direction=direction))
        return tuple(out)

    def _add_up(
        self, items: Iterable[Block | Interface], listed: Iterable[BlockType | InterfaceType]
    ) -> tuple[FieldSum, ...]:
        """The sums of the fields with `sum: true` of `items`, in the order of the types
        `listed` (a type that no list has last)."""
        sums: dict[tuple[str, str], list[float]] = {}
        order = {t.key: n for n, t in enumerate(listed)}
        for x in sorted(items, key=lambda x: order.get(x.type, len(order))):
            for f in self.fields_of(x):
                if not f.sum:
                    continue
                acc = sums.setdefault((f.name, f.unit), [0.0, 0, 0])
                v = field_value(x.fields, f.name)
                if is_number(v):
                    acc[0] += float(v)  # type: ignore[arg-type]
                    acc[1] += 1
                else:
                    acc[2] += 1
        return tuple(
            FieldSum(name, unit, total, int(given), int(missing))
            for (name, unit), (total, given, missing) in sums.items()
        )

    def library_links(self) -> list[str]:
        """The `library` names of the blocks, each once, in the order of the file."""
        return list(dict.fromkeys(b.library for b in self.blocks if b.library is not None))

    def walk(self) -> Iterator[tuple[int, Block | Subsystem]]:
        """Each subsystem and block with its depth, as an outline (subsystems before blocks)."""

        def down(parent: str | None, depth: int) -> Iterator[tuple[int, Block | Subsystem]]:
            for item in self.children(parent):
                yield depth, item
                if isinstance(item, Subsystem):
                    yield from down(item.name, depth + 1)

        yield from down(None, 0)
