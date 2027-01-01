# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The parts of the check of a block diagram (`Diagram.check`): each finds one kind of problem
(subsystems, blocks, interfaces, library devices, open points, unknown types, pictures,
requirement IDs, own fields) in the data of the diagram; and why a link of two flight blocks
needs no harness (`no_common_model_text`)."""

from __future__ import annotations

from collections.abc import Collection, Iterable, Iterator, Mapping

from hds.block_icons import PictureError, load_picture
from hds.blocks.base import is_number
from hds.blocks.items import Block, Interface, Problem
from hds.blocks.structure import _Structure
from hds.reqs import LABEL as REQS_LABEL
from hds.vocabulary import TYPES_LABEL


def no_common_model_text(d: _Structure, i: Interface) -> str:
    """Why no model needs a harness for the interface `i` of two flight blocks: the blocks that
    have no model ticked yet ("OBC and PL have no models yet: tick them in the Properties"), or
    two model lists with nothing in common (HF5-17)."""
    empty = [n for n in (i.from_block, i.to_block) if (b := d.block(n)) and not b.models]
    if len(empty) == 2:
        return f"{empty[0]} and {empty[1]} have no models yet: tick them in the Properties"
    if empty:
        return f"{empty[0]} has no models yet: tick them in the Properties"
    return (
        "the two flight blocks have no model in common, so no harness can implement the interface"
    )


# ---- the parts of the check ---------------------------------------------------------------------
def _subsystem_problems(d: _Structure) -> Iterator[Problem]:
    subs = {s.name for s in d.subsystems}
    for b in d.blocks:
        if b.name in subs:
            yield Problem(
                "error",
                "name-twice",
                b.name,
                "a block and a subsystem have this name; give each its own name.",
            )
    for s in d.subsystems:
        if s.parent is not None and s.parent not in subs:
            yield Problem(
                "error",
                "unknown-subsystem",
                s.name,
                "its parent is not a subsystem of the diagram.",
            )
        seen = [s.name]
        here = s.parent
        while here is not None and here in subs and here not in seen:
            seen.append(here)
            here = d.parent_of(here)
        if here == s.name:
            loop = " > ".join([*seen, s.name])
            yield Problem(
                "error", "subsystem-loop", s.name, f"the subsystem is inside itself ({loop})."
            )


def _block_problems(d: _Structure) -> Iterator[Problem]:
    subs = {s.name for s in d.subsystems}
    for b in d.blocks:
        if b.subsystem is not None and b.subsystem not in subs:
            yield Problem(
                "error",
                "unknown-subsystem",
                b.name,
                "its subsystem is not a subsystem of the diagram.",
            )
        if b.models and d.types.is_block_type(b.type) and not d.has_models(b):
            yield Problem(
                "error",
                "models-not-flight",
                b.name,
                f"a {d.types.block_type(b.type).name} block serves every model; leave its models "
                "out.",
            )


def _interface_problems(d: _Structure) -> Iterator[Problem]:
    subs = {s.name for s in d.subsystems}
    ids: set[str] = set()
    for i in d.interfaces:
        if i.id in ids:
            yield Problem(
                "error", "id-twice", i.id, "two interfaces have this id; give each its own id."
            )
        ids.add(i.id)
        for end, key in ((i.from_block, "from"), (i.to_block, "to")):
            if d.block(end) is None:
                why = (
                    "it names a subsystem; an interface joins two blocks, so link one of its blocks"
                    if end in subs
                    else "it names no block of the diagram"
                )
                yield Problem("error", "unknown-block", i.id, f"{key}: {why}.")
        if i.from_block == i.to_block:
            yield Problem("error", "self-link", i.id, "from and to are the same block.")
        if i.redundant_with is not None:
            if i.redundant_with == i.id:
                yield Problem(
                    "warning",
                    "redundant-unknown",
                    i.id,
                    "redundant_with names the link itself; name the other link of the pair.",
                )
            elif d.interface(i.redundant_with) is None:
                yield Problem(
                    "warning",
                    "redundant-unknown",
                    i.id,
                    f"redundant_with names {i.redundant_with}, which is no interface of the "
                    "diagram.",
                )


class DeviceNames(list[str]):
    """The device names of a connector library, in its order, and the devices whose file is
    there but cannot be read, with the reason (`unreadable`): the check then says that file
    cannot be read, not that the library has no such device (UPG-12: a person looked for a
    missing file, found it, and might make the device again with New device…)."""

    unreadable: dict[str, str]

    def __init__(
        self, names: Iterable[str] = (), unreadable: Mapping[str, str] | None = None
    ) -> None:
        super().__init__(names)
        self.unreadable = dict(unreadable or {})

    def __bool__(self) -> bool:
        """A library whose only device files cannot be read is still a library to check."""
        return bool(len(self) or self.unreadable)


def _library_problems(d: _Structure, library: Collection[str] | None) -> Iterator[Problem]:
    if library is None:
        return
    known = set(library)
    unreadable = getattr(library, "unreadable", {})
    for b in d.blocks:
        if b.library is None or b.library in known:
            continue
        why = unreadable.get(b.library)
        text = (
            "its library names no device of the connector library."
            if why is None
            else f"the file of its library device {b.library} cannot be read: {why}"
        )
        yield Problem("error", "unknown-device", b.name, text)


def _open_points(d: _Structure) -> Iterator[Problem]:
    """The warnings: what the systems engineer has still to fill in."""
    for b in d.blocks:
        if not b.models and d.has_models(b):
            yield Problem(
                "warning",
                "no-models",
                b.name,
                f"give the models of the device ({', '.join(d.types.offered_models())}); until "
                "then, no harness need per model is known.",
            )
        if not d.interfaces_of(b.name):
            yield Problem("warning", "no-interface", b.name, "the block has no interface.")
    for i in d.interfaces:
        if i.name is None or not i.name.strip():
            yield Problem("warning", "no-name", i.id, "the interface has no name.")
        joined = i.from_block != i.to_block and d.block(i.from_block) and d.block(i.to_block)
        if joined and d.needed_models(i) == ():
            yield Problem("warning", "no-common-model", i.id, no_common_model_text(d, i) + ".")


def _touching_blocks(d: _Structure) -> Iterator[Problem]:
    """The warning `blocks-touch`: two drawn blocks at the places of the file that touch or
    overlap (`blocks-one-place` when they have the very same box, VAL3-13). A line to a block
    between them, or around them, then has no way around and passes behind a block, where it
    reads as a link to it (VAL3-03). Only when the drawing uses the places of the file (every
    block and subsystem has one)."""
    if not d.has_layout():
        return
    drawn = sorted(
        (b for b in d.blocks if b.box is not None and d.fold_of(b.name) is None),
        key=lambda b: (b.box.x, b.box.y, b.name) if b.box is not None else (0.0, 0.0, b.name),
    )
    for n, a in enumerate(drawn):
        ra = a.box
        assert ra is not None
        for b in drawn[n + 1 :]:
            rb = b.box
            assert rb is not None
            if rb.x > ra.x + ra.width:
                break  # sorted by x: no later block reaches back to `a`
            if rb.y > ra.y + ra.height or ra.y > rb.y + rb.height:
                continue
            if (ra.x, ra.y, ra.width, ra.height) == (rb.x, rb.y, rb.width, rb.height):
                yield Problem(
                    "warning",
                    "blocks-one-place",
                    f"{a.name} / {b.name}",
                    f"the blocks {a.name} and {b.name} are on one place: they look like one "
                    "block, and a link between them cannot be seen; move one of them.",
                )
                continue
            over = min(ra.x + ra.width, rb.x + rb.width) > max(ra.x, rb.x) and min(
                ra.y + ra.height, rb.y + rb.height
            ) > max(ra.y, rb.y)
            what = "overlap" if over else "touch"
            yield Problem(
                "warning",
                "blocks-touch",
                f"{a.name} / {b.name}",
                f"the blocks {a.name} and {b.name} {what}: a line can pass behind a block there "
                "and read as a link to it; leave a gap between them.",
            )


def _unknown_names(d: _Structure) -> Iterator[Problem]:
    """The warnings about a block type, model or interface type that no list of the project has
    (shipped or `config/types.json`): a new name works, and a typing mistake shows."""
    t = d.types
    for b in d.blocks:
        if not t.is_block_type(b.type):
            yield Problem(
                "warning",
                "unknown-type",
                b.name,
                f"the block type {b.type} is not a block type of the project; add it to "
                f"{TYPES_LABEL} to give it a name, a colour and whether its blocks have models "
                "(until then its blocks have models when they list some).",
            )
        unknown = [m for m in b.models if t.model(m) is None]
        if unknown:
            word = "model" if len(unknown) == 1 else "models"
            yield Problem(
                "warning",
                "unknown-model",
                b.name,
                f"the {word} {_and(unknown)} {'is' if len(unknown) == 1 else 'are'} not a model "
                f"of the project; add {'it' if len(unknown) == 1 else 'them'} to {TYPES_LABEL} "
                "(models), so that a harness can have that kind.",
            )
    for i in d.interfaces:
        if not t.is_interface_type(i.type):
            yield Problem(
                "warning",
                "unknown-interface-type",
                i.id,
                f"the interface type {i.type} is not an interface type of the project; add it to "
                f"{TYPES_LABEL} to give it a name and the look of its line.",
            )


def _picture_problems(d: _Structure) -> Iterator[Problem]:
    """The warning picture-unusable (roadmap R36): the picture of a block type that the diagram
    uses cannot be used (a team SVG file that is missing or refused); its blocks are drawn
    without a picture. One warning per type, on its first block."""
    t = d.types
    config_dir = t.source.parent if t.source is not None else None
    seen: set[str] = set()
    for b in d.blocks:
        look = t.block_type(b.type)
        if b.type in seen or not look.icon:
            continue
        seen.add(b.type)
        try:
            load_picture(look.icon, config_dir)
        except PictureError as exc:
            yield Problem(
                "warning",
                "picture-unusable",
                b.name,
                f"the picture {look.icon} of the block type {look.name} cannot be used: {exc}; "
                "its blocks are drawn without a picture until the file is fixed (see "
                f"{TYPES_LABEL}, icon).",
            )


def _requirement_problems(d: _Structure, known: Collection[str] | None) -> Iterator[Problem]:
    """The warning req-unknown: a block or interface names a requirement ID that the known list
    of the project does not have (the text of the harness rule of the same name)."""
    if known is None:
        return
    ids = set(known)
    for kind, target, reqs in d.items_with_reqs():
        unknown = [r for r in reqs if r not in ids]
        if not unknown:
            continue
        word = "ID" if len(unknown) == 1 else "IDs"
        yield Problem(
            "warning",
            "req-unknown",
            target,
            f"the {kind} names the requirement {word} {_and(unknown)}, not in {REQS_LABEL}.",
        )


def _field_problems(d: _Structure) -> Iterator[Problem]:
    """The warnings about the own fields (R48): a value of a field that the type of its block or
    interface does not list (a typing mistake, or a field that was taken out of the type), and a
    text in a number field. Nothing is judged about a value itself (rule 5)."""
    items: list[tuple[str, Block | Interface]] = [
        *(("block", b) for b in d.blocks),
        *(("interface", i) for i in d.interfaces),
    ]
    for kind, x in items:
        if not x.fields:
            continue
        target = x.name if isinstance(x, Block) else x.id
        defs = {f.name: f for f in d.fields_of(x)}
        unknown = [k for k, _v in x.fields if k not in defs]
        if unknown:
            word = "field" if len(unknown) == 1 else "fields"
            yield Problem(
                "warning",
                "unknown-field",
                target,
                f"the {kind} has a value of the {word} {_and(unknown)}, which its type "
                f"{x.type} does not list; add the {word} to the type ({TYPES_LABEL}, fields) or "
                "take the value out.",
            )
        texts = [k for k, v in x.fields if k in defs and defs[k].number and not is_number(v)]
        if texts:
            word = "field" if len(texts) == 1 else "fields"
            yield Problem(
                "warning",
                "field-not-number",
                target,
                f"the number {word} {_and(texts)} of the {kind} "
                f"{'holds' if len(texts) == 1 else 'hold'} a text; give a number (a sum leaves "
                "it out).",
            )


def _and(items: list[str]) -> str:
    """`A`, `A and B`, `A, B and C`."""
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"
