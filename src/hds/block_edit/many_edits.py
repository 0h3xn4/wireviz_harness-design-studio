# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""One change on several items of the block diagram at once (roadmap R69, `edit_many`): a type, a
model, a subsystem, a requirement ID, a field or the notes, on each selected block or link
that it fits."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

from hds.blocks import (
    Block,
    BlocksError,
    Diagram,
    FieldValue,
    Interface,
    Subsystem,
    with_field,
)

# ---- several items at once (roadmap R69) ---------------------------------------------------
Item = Block | Interface | Subsystem
# One change of `edit_many`: the item changed (the same item: it has it already), or None when
# the change does not fit the item (a model on a block whose type has no models, a requirement ID
# on a subsystem).
Change = Callable[[Diagram, Item], Item | None]


@dataclass(frozen=True)
class Edited:
    """The result of `edit_many`: the new diagram, the items that changed and those that the
    change does not fit (block names, interface ids, subsystem names, in the given order)."""

    diagram: Diagram
    changed: tuple[str, ...]
    skipped: tuple[str, ...]


def _item(diagram: Diagram, kind: str, name: str) -> Item:
    item: Item | None = {
        "block": diagram.block,
        "interface": diagram.interface,
        "subsystem": diagram.subsystem,
    }[kind](name)
    if item is None:
        raise BlocksError(f"{name}: the diagram has no {kind} of that name.")
    return item


def edit_many(diagram: Diagram, items: Sequence[tuple[str, str]], change: Change) -> Edited:
    """`change` on each of `items` ((kind, name): kind `block`, `interface` or `subsystem`), in
    one new diagram. An item that the change does not fit is left as it is and named in
    `skipped`; an item that has the value already is in neither list."""
    out = diagram
    changed: list[str] = []
    skipped: list[str] = []
    for kind, name in items:
        old = _item(out, kind, name)
        new = change(out, old)
        if new is None:
            skipped.append(name)
            continue
        if new == old:
            continue
        if isinstance(new, Block):
            out = out.update_block(new)
        elif isinstance(new, Interface):
            out = out.update_interface(new)
        else:
            out = out.update_subsystem(new)
        changed.append(name)
    return Edited(out, tuple(changed), tuple(skipped))


def set_type(key: str) -> Change:
    """The type `key` on each block (or each link): a block whose new type has no models loses
    its models, as in the Properties of one block. A subsystem has no type."""

    def change(d: Diagram, item: Item) -> Item | None:
        if isinstance(item, Block):
            types = d.types
            keep = types.has_models(key, item.models) if types.is_block_type(key) else True
            return replace(item, type=key, models=item.models if keep else ())
        if isinstance(item, Interface):
            return replace(item, type=key)
        return None

    return change


def set_model(model: str, on: bool) -> Change:
    """Add the model `model` to each block (`on`) or take it away. A block whose type has no
    models (an EGSE, GSE or facility type) does not get one: it is skipped."""

    def change(d: Diagram, item: Item) -> Item | None:
        if not isinstance(item, Block):
            return None
        if not on:
            return replace(item, models=tuple(m for m in item.models if m != model))
        if model in item.models:
            return item
        if d.types.is_block_type(item.type) and not d.types.has_models(item.type):
            return None
        return replace(item, models=d.types.sort_models((*item.models, model)))

    return change


def set_subsystem(subsystem: str | None) -> Change:
    """Move each block into the subsystem `subsystem` (None: the top of the diagram)."""

    def change(d: Diagram, item: Item) -> Item | None:
        return replace(item, subsystem=subsystem) if isinstance(item, Block) else None

    return change


def set_req(rid: str, on: bool) -> Change:
    """Add the requirement ID `rid` to each block and link (`on`, at the end of its list) or
    take it away. A subsystem has no requirement IDs."""

    def change(d: Diagram, item: Item) -> Item | None:
        if isinstance(item, Subsystem):
            return None
        if on:
            return item if rid in item.reqs else replace(item, reqs=(*item.reqs, rid))
        return replace(item, reqs=tuple(r for r in item.reqs if r != rid))

    return change


def set_field(name: str, value: FieldValue | None) -> Change:
    """The own field `name` of each block or link set to `value` (None: taken away)."""

    def change(d: Diagram, item: Item) -> Item | None:
        if isinstance(item, Subsystem):
            return None
        return replace(item, fields=with_field(item.fields, name, value))

    return change


def set_notes(notes: str | None) -> Change:
    """The notes of each block, link and subsystem set to `notes` (None: no notes)."""

    def change(d: Diagram, item: Item) -> Item | None:
        return replace(item, notes=notes)

    return change
