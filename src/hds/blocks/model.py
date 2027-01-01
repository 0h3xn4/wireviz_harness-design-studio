# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The block diagram of a project (`Diagram`): read from the file data, each edit as a new
diagram, and the check."""

from __future__ import annotations

import re
from collections.abc import Collection, Mapping
from dataclasses import replace

from hds.blocks.base import (
    FORMAT,
    ID_PATTERN,
    LINE_STYLES,
    SEVERITIES,
    STRAIGHT,
    TOP_KEYS,
    BlocksError,
    _keys,
    _mapping,
    _name,
    _text,
    _type_name,
    _what,
)
from hds.blocks.items import Block, Box, Interface, Problem, Subsystem
from hds.blocks.problems import (
    _block_problems,
    _field_problems,
    _interface_problems,
    _library_problems,
    _open_points,
    _picture_problems,
    _requirement_problems,
    _subsystem_problems,
    _touching_blocks,
    _unknown_names,
)
from hds.blocks.structure import _Structure


class Diagram(_Structure):
    """The block diagram of a project. Immutable: each edit returns a new diagram."""

    # ---- reading --------------------------------------------------------------------------------
    @classmethod
    def from_dict(cls, raw: object) -> Diagram:
        """The diagram of the parsed file `raw`. Raises `BlocksError` with the path of a value
        that is not correct; what the values mean together is the work of `check`."""
        if raw is None:
            raise BlocksError(f"format: the file is empty; give at least format: {FORMAT}.")
        if not isinstance(raw, Mapping):
            raise BlocksError(f"format: give a mapping with the keys {', '.join(TOP_KEYS)}.")
        _keys("", raw, TOP_KEYS)
        if raw.get("format") != FORMAT or isinstance(raw.get("format"), bool):
            raise BlocksError(
                f"format: give format: {FORMAT} (this version of Harness Design Studio reads "
                f"block diagrams of format {FORMAT})."
            )
        title = raw.get("title")
        subsystems = tuple(
            Subsystem.read(k, v) for k, v in _mapping("subsystems", raw.get("subsystems")).items()
        )
        blocks = tuple(Block.read(k, v) for k, v in _mapping("blocks", raw.get("blocks")).items())
        raw_ifs = raw.get("interfaces")
        if raw_ifs is not None and not isinstance(raw_ifs, list):
            raise BlocksError(f"interfaces: give a list of interfaces, not {_what(raw_ifs)}.")
        interfaces = tuple(Interface.read(i, v) for i, v in enumerate(raw_ifs or ()))
        lines = raw.get("lines", STRAIGHT)
        if lines not in LINE_STYLES:
            raise BlocksError(f"lines: give {' or '.join(LINE_STYLES)}.")
        return cls(
            None if title is None else _text("title", title),
            subsystems,
            blocks,
            interfaces,
            lines=lines,
        )

    # ---- edits (each returns a new diagram) -----------------------------------------------------
    def _free(self, name: str) -> str:
        n = _name("name", name)
        if n in self.names():
            raise BlocksError(f"{n}: the diagram already has a block or subsystem of that name.")
        return n

    def _known_subsystem(self, name: str | None) -> None:
        if name is not None and self.subsystem(name) is None:
            raise BlocksError(f"{name}: the diagram has no subsystem of that name.")

    def add_block(self, block: Block) -> Diagram:
        self._free(block.name)
        self._known_subsystem(block.subsystem)
        return replace(self, blocks=(*self.blocks, block))

    def add_subsystem(self, subsystem: Subsystem) -> Diagram:
        self._free(subsystem.name)
        self._known_subsystem(subsystem.parent)
        return replace(self, subsystems=(*self.subsystems, subsystem))

    def add_interface(
        self, from_block: str, to_block: str, name: str | None = None, type: str = "other"
    ) -> tuple[Diagram, Interface]:
        """The diagram with a new interface (with the next free id), and the interface."""
        for end in (from_block, to_block):
            if self.block(end) is None:
                raise BlocksError(f"{end}: the diagram has no block of that name.")
        if from_block == to_block:
            raise BlocksError(f"{from_block}: an interface joins two different blocks.")
        _type_name("type", type)
        new = Interface(self.next_interface_id(), from_block, to_block, name, type)
        return replace(self, interfaces=(*self.interfaces, new)), new

    def mark_redundant(self, a: str, b: str) -> Diagram:
        """The diagram with the interfaces `a` and `b` marked as a redundant pair: the key
        `redundant_with` goes on the one of the two that has none (`a` first). The other pairs
        of the two stay. Refused when both already name another partner."""
        ia, ib = self.interface(a), self.interface(b)
        for iid, i in ((a, ia), (b, ib)):
            if i is None:
                raise BlocksError(f"{iid}: the diagram has no interface of that id.")
        assert ia is not None and ib is not None
        if a == b:
            raise BlocksError(f"{a}: a redundant pair is two different links.")
        if b in self.redundant_partners(a):
            return self
        holder = ia if ia.redundant_with is None else ib if ib.redundant_with is None else None
        if holder is None:
            raise BlocksError(
                f"{a} is already redundant with {ia.redundant_with} and {b} with "
                f"{ib.redundant_with}: take one of these pairs apart first."
            )
        return self.update_interface(replace(holder, redundant_with=b if holder is ia else a))

    def unmark_redundant(self, a: str, b: str | None = None) -> Diagram:
        """The diagram without the redundant pair of `a` and `b` (None: without every pair of
        `a`)."""
        if self.interface(a) is None:
            raise BlocksError(f"{a}: the diagram has no interface of that id.")

        def keep(i: Interface) -> Interface:
            if i.id == a and i.redundant_with is not None and b in (None, i.redundant_with):
                return replace(i, redundant_with=None)
            if i.redundant_with == a and b in (None, i.id):
                return replace(i, redundant_with=None)
            return i

        return replace(self, interfaces=tuple(keep(i) for i in self.interfaces))

    def _without_pairs_to(self, gone: Collection[str]) -> Diagram:
        """The diagram whose interfaces no longer name the removed interfaces `gone` as their
        redundant partner."""
        lost = set(gone)
        if not lost:
            return self
        return replace(
            self,
            interfaces=tuple(
                replace(i, redundant_with=None) if i.redundant_with in lost else i
                for i in self.interfaces
            ),
        )

    def update_block(self, block: Block) -> Diagram:
        """The diagram with the block of the same name replaced by `block` (rename: `rename`)."""
        if self.block(block.name) is None:
            raise BlocksError(f"{block.name}: the diagram has no block of that name.")
        self._known_subsystem(block.subsystem)
        return replace(
            self, blocks=tuple(block if b.name == block.name else b for b in self.blocks)
        )

    def update_subsystem(self, subsystem: Subsystem) -> Diagram:
        if self.subsystem(subsystem.name) is None:
            raise BlocksError(f"{subsystem.name}: the diagram has no subsystem of that name.")
        self._known_subsystem(subsystem.parent)
        if subsystem.parent is not None and (
            subsystem.parent == subsystem.name or subsystem.name in self.path(subsystem.parent)
        ):
            raise BlocksError(f"{subsystem.name}: a subsystem cannot be inside itself.")
        subs = tuple(subsystem if s.name == subsystem.name else s for s in self.subsystems)
        return replace(self, subsystems=subs)

    def update_interface(self, interface: Interface) -> Diagram:
        """The diagram with the interface of the same id replaced by `interface`."""
        if self.interface(interface.id) is None:
            raise BlocksError(f"{interface.id}: the diagram has no interface of that id.")
        ifs = tuple(interface if i.id == interface.id else i for i in self.interfaces)
        return replace(self, interfaces=ifs)

    def set_interface_id(self, old: str, new: str) -> Diagram:
        """The diagram with the interface `old` under the id `new` (REC-09: the ids of an ICD
        kept after a redraw, a typo corrected); the redundant pairs that name it follow. `new`
        is checked as the file checks an id and is refused when another interface has it (or a
        block or a subsystem has it as its name: a removal by id would not know which)."""
        me = self.interface(old)
        if me is None:
            raise BlocksError(f"{old}: the diagram has no interface of that id.")
        iid = new.strip()
        if iid == old:
            return self
        if not re.fullmatch(ID_PATTERN, iid):
            raise BlocksError(
                f"{iid or '(empty)'}: give an id of letters, digits, '-', '_', '.' and ':', such "
                "as IF-1."
            )
        other = self.interface(iid)
        if other is not None:
            raise BlocksError(
                f"{iid} is the id of the link {other.from_block} - {other.to_block}; give "
                "another id."
            )
        if iid in self.names():
            raise BlocksError(f"{iid} is the name of a block or a subsystem; give another id.")

        def moved(i: Interface) -> Interface:
            if i.id == old:
                i = replace(i, id=iid)
            return replace(i, redundant_with=iid) if i.redundant_with == old else i

        return replace(self, interfaces=tuple(moved(i) for i in self.interfaces))

    def rename(self, old: str, new: str) -> Diagram:
        """Rename a block or a subsystem; its interfaces and what it holds follow."""
        if old not in self.names():
            raise BlocksError(f"{old}: the diagram has no block or subsystem of that name.")
        if new == old:
            return self
        self._free(new)

        def sub(name: str | None) -> str | None:
            return new if name == old else name

        return replace(
            self,
            subsystems=tuple(
                replace(s, name=new if s.name == old else s.name, parent=sub(s.parent))
                for s in self.subsystems
            ),
            blocks=tuple(
                replace(b, name=new if b.name == old else b.name, subsystem=sub(b.subsystem))
                for b in self.blocks
            ),
            interfaces=tuple(
                replace(i, from_block=sub(i.from_block) or old, to_block=sub(i.to_block) or old)
                for i in self.interfaces
            ),
        )

    def remove(self, name: str) -> Diagram:
        """Remove a block (with its interfaces), a subsystem (what it held moves to its parent)
        or an interface (by its id)."""
        if self.interface(name) is not None and name not in self.names():
            return replace(
                self, interfaces=tuple(i for i in self.interfaces if i.id != name)
            )._without_pairs_to([name])
        if self.block(name) is not None:
            cut = [i.id for i in self.interfaces if name in i.ends]
            return replace(
                self,
                blocks=tuple(b for b in self.blocks if b.name != name),
                interfaces=tuple(i for i in self.interfaces if name not in i.ends),
            )._without_pairs_to(cut)
        gone = self.subsystem(name)
        if gone is None:
            raise BlocksError(
                f"{name}: the diagram has no block, subsystem or interface of that name."
            )
        return replace(
            self,
            subsystems=tuple(
                replace(s, parent=gone.parent if s.parent == name else s.parent)
                for s in self.subsystems
                if s.name != name
            ),
            blocks=tuple(
                replace(b, subsystem=gone.parent if b.subsystem == name else b.subsystem)
                for b in self.blocks
            ),
        )

    def with_boxes(self, boxes: Mapping[str, Box]) -> Diagram:
        """The diagram with the places `boxes` (by name) for its blocks and subsystems; the
        others keep theirs."""
        return replace(
            self,
            subsystems=tuple(replace(s, box=boxes.get(s.name, s.box)) for s in self.subsystems),
            blocks=tuple(replace(b, box=boxes.get(b.name, b.box)) for b in self.blocks),
        )

    def move(self, names: Collection[str], dx: float, dy: float) -> Diagram:
        """The diagram with the blocks and subsystems `names` moved by (dx, dy), each subsystem
        with all it holds, and the bend points of each line whose two blocks both move. An item
        without a place does not move."""
        moving = set(names) & self.names()
        for n in list(moving):
            if self.subsystem(n) is not None:
                moving.update(self.inside(n))

        def shift(box: Box | None) -> Box | None:
            return None if box is None else Box(box.x + dx, box.y + dy, box.width, box.height)

        return replace(
            self,
            subsystems=tuple(
                replace(s, box=shift(s.box)) if s.name in moving else s for s in self.subsystems
            ),
            blocks=tuple(
                replace(b, box=shift(b.box)) if b.name in moving else b for b in self.blocks
            ),
            interfaces=tuple(
                replace(i, route=tuple((x + dx, y + dy) for x, y in i.route))
                if i.route and i.from_block in moving and i.to_block in moving
                else i
                for i in self.interfaces
            ),
        )

    def set_parent(self, name: str, parent: str | None) -> Diagram:
        """Put the block or subsystem `name` into the subsystem `parent` (None: at the top)."""
        block = self.block(name)
        if block is not None:
            return self.update_block(replace(block, subsystem=parent))
        sub = self.subsystem(name)
        if sub is None:
            raise BlocksError(f"{name}: the diagram has no block or subsystem of that name.")
        return self.update_subsystem(replace(sub, parent=parent))

    def free_name(self, base: str) -> str:
        """`base`, or `base 2`, `base 3`, ... : the first that no block or subsystem has."""
        names = self.names()
        if base not in names:
            return base
        n = 2
        while f"{base} {n}" in names:
            n += 1
        return f"{base} {n}"

    def part(self, names: Collection[str]) -> Diagram:
        """The part of the diagram that copy takes: the blocks and subsystems `names` with all
        that the subsystems hold, and the interfaces between two blocks of the part. A parent
        that is not in the part is left out."""
        keep = set(names) & self.names()
        for n in list(keep):
            if self.subsystem(n) is not None:
                keep.update(self.inside(n))
        return Diagram(
            None,
            tuple(
                replace(s, parent=s.parent if s.parent in keep else None)
                for s in self.subsystems
                if s.name in keep
            ),
            tuple(
                replace(b, subsystem=b.subsystem if b.subsystem in keep else None)
                for b in self.blocks
                if b.name in keep
            ),
            tuple(i for i in self.interfaces if i.from_block in keep and i.to_block in keep),
            self.types,
            lines=self.lines,
        )

    def paste(
        self, part: Diagram, dx: float = 0.0, dy: float = 0.0, into: str | None = None
    ) -> tuple[Diagram, list[str]]:
        """The diagram with a copy of `part` (`Diagram.part`) moved by (dx, dy): each block and
        subsystem gets a free name (`free_name`), each interface a new id; what has no parent in
        the part goes into `into`. Returns the new diagram and the new names."""
        self._known_subsystem(into)
        taken = set(self.names())
        new: dict[str, str] = {}
        for x in part.items():
            name = x.name
            if name in taken:
                n = 2
                while f"{x.name} {n}" in taken:
                    n += 1
                name = f"{x.name} {n}"
            taken.add(name)
            new[x.name] = name

        def box(b: Box | None) -> Box | None:
            return None if b is None else Box(b.x + dx, b.y + dy, b.width, b.height)

        out = replace(
            self,
            subsystems=(
                *self.subsystems,
                *(
                    replace(
                        s,
                        name=new[s.name],
                        parent=new[s.parent] if s.parent in new else into,
                        box=box(s.box),
                    )
                    for s in part.subsystems
                ),
            ),
            blocks=(
                *self.blocks,
                *(
                    replace(
                        b,
                        name=new[b.name],
                        subsystem=new[b.subsystem] if b.subsystem in new else into,
                        box=box(b.box),
                    )
                    for b in part.blocks
                ),
            ),
        )
        new_ids: dict[str, str] = {}
        first = len(out.interfaces)
        for i in part.interfaces:
            if i.from_block not in new or i.to_block not in new:
                continue
            iid = out.next_interface_id()
            new_ids[i.id] = iid
            out = replace(
                out,
                interfaces=(
                    *out.interfaces,
                    replace(
                        i,
                        id=iid,
                        from_block=new[i.from_block],
                        to_block=new[i.to_block],
                        route=tuple((x + dx, y + dy) for x, y in i.route),
                    ),
                ),
            )
        # a copied pair stays a pair of the copies; a copy is not paired with an original
        pasted = tuple(
            replace(i, redundant_with=new_ids.get(i.redundant_with or ""))
            for i in out.interfaces[first:]
        )
        out = replace(out, interfaces=(*out.interfaces[:first], *pasted))
        return out, list(new.values())

    # ---- the check ------------------------------------------------------------------------------
    def check(
        self,
        library: Collection[str] | None = None,
        requirements: Collection[str] | None = None,
    ) -> list[Problem]:
        """What the values of the diagram mean together, errors first. `library`: the device names
        of the connector library, to check the `library` of each block (None: not checked).
        `requirements`: the known requirement IDs of `config/requirements.csv`, to check the
        `reqs` of each block and interface (None: not checked). The check without a library and
        requirements is worked out once per diagram (each edit makes a new one, LAG2-04), but for
        the team pictures, which are files: they are looked at each time (CHKI-07: the warning
        stayed after the person fixed the file)."""
        plain = library is None and requirements is None
        if plain and self._checked:
            before, after = self._checked[0]
        else:
            before = (
                *_subsystem_problems(self),
                *_block_problems(self),
                *_interface_problems(self),
                *_library_problems(self, library),
                *_open_points(self),
                *_touching_blocks(self),
                *_unknown_names(self),
            )
            after = (*_requirement_problems(self, requirements), *_field_problems(self))
            if plain:
                self._checked.append((before, after))
        out = [*before, *_picture_problems(self), *after]
        out.sort(key=lambda p: SEVERITIES.index(p.severity))
        return out
