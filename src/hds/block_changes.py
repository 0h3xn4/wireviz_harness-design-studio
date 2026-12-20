# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The changes of the block diagram of a project since a Git revision (`blocks diff DIR --since
REV`, roadmap R28), for a change request or a review board: "what changed in the plan since
baseline v2".

The block diagram `system.blocks.yaml` is read twice: as it is in the folder now, and as it was
at the revision (a tag such as `v2`, a branch or a commit), through the local `git show` of
`hds.git_show` (the same path as `diff --rev` and `wires --project --since`). Then the title,
the subsystems, the blocks and the interfaces are compared:

- a **subsystem** or a **block** is the same item when it has the same name; an **interface**
  when it has the same `id`;
- an item that is new is *added*, one that went away is *removed*, and one whose values differ
  is *changed*, field by field (`models: FM, EM -> FM, EM, QM`);
- every field of the file is compared except the places on the canvas (`x`, `y`, `width`,
  `height` and the `route` of an interface): moving a box is not a change of the plan. A field
  that a later version adds to the file is compared too, as nothing here names the fields.

A block that went away and a block that is new are one *renamed* block ("renamed: TRX ->
TRX-A", HF7-26) when every interface of the old one ends on the new one now, at the same end
(and each changes its `from` or `to`, listed as a change of the interface). The link ends decide
(HF8-22, D9): a block renamed and edited in one go (a new letter and a note) is one renamed
block, and the fields that changed with the name are listed under the rename. A block without
any interface tells nothing by its ends: it pairs only when it is the same except its name. In
the same way an interface that went away and one that is new are one renamed interface when
they are the same except their `id`. Only a pair without a twin counts: when two items that went
away or two new ones would fit, they stay removed and added, as nothing is guessed (rule 5). A
subsystem is never paired (its blocks change their `subsystem`).
Everything here reads; nothing is written next to the diagram, and Git is only asked for the one
file of the revision. The module reads no harness.

The same changes mark a picture for a review board (`blocks export --mark-changes REV`, roadmap
R73: `change_marks` gives the `ChangeMarks` of `hds.block_outputs`) and keep the changed items
as they are on the System tab while the rest is faint (Highlight > Changed since…, `changed_keys`
and `removed_words`)."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import yaml

from hds.block_outputs import ChangeMarks, item_key
from hds.blocks import BOX_KEYS, FILE_NAME, BlocksError, Diagram, blocks_path, load_blocks
from hds.files import atomic_write, atomic_write_bytes
from hds.git_show import git_show
from hds.meta import load_yaml, located, yaml_error
from hds.ods import table_sheet, tables_ods
from hds.pin_rows import natural_key

ADDED, REMOVED, CHANGED, RENAMED = "added", "removed", "changed", "renamed"
TITLE, SUBSYSTEM, BLOCK, INTERFACE = "title", "subsystem", "block", "interface"
KINDS = (SUBSYSTEM, BLOCK, INTERFACE)  # in the order of the output
# the places on the canvas and how a subsystem is drawn (folded, R59): never compared
PLACE_KEYS = (*BOX_KEYS, "route", "folded")
SUFFIXES = (".ods", ".txt")
CHANGE_COLUMNS = ("Change", "Item", "Name or ID", "Interface", "What", "Before", "After")
CHANGE_WIDTHS: tuple[float, ...] = (20.0, 22.0, 34.0, 60.0, 24.0, 55.0, 55.0)  # mm, in the .ods
SHEET = "Block diagram changes"
_PLURAL = {SUBSYSTEM: "Subsystems", BLOCK: "Blocks", INTERFACE: "Interfaces"}


class BlockChangesError(ValueError):
    """The changes cannot be listed: there is no block diagram now nor at the revision, or the
    diagram of one side cannot be read. The message says which side and why."""


@dataclass(frozen=True)
class ItemChange:
    """One title, subsystem, block or interface that was added, removed or changed.

    `name` is the name of a subsystem or block, the id of an interface, "" for the title.
    `fields` are (what, before, after): every given field of an added or removed item, the
    fields that differ of a changed one. `about` says which blocks an interface joins and its
    name ("OBC - Payload: RS422 data nominal"), as it is now (as it was, for a removed one).
    A renamed block or interface has the field (`name` or `id`, old, new) first and `name` is
    the new one (HF7-26); the fields that changed with the name follow it (HF8-22)."""

    change: str
    kind: str
    name: str
    fields: tuple[tuple[str, str, str], ...]
    about: str = ""

    @property
    def head(self) -> str:
        if self.kind == TITLE:
            return "title"
        return f"{self.name} ({self.about})" if self.about else self.name

    def rows(self) -> list[tuple[str, ...]]:
        """The rows of the sheet: one for each field (one with no field for an item without
        one, such as a subsystem at the top with no notes)."""
        head = (self.change, self.kind, self.name, self.about)
        return [(*head, w, b, a) for w, b, a in self.fields] or [(*head, "", "", "")]

    @property
    def old_name(self) -> str:
        """The name (or id) before a rename; `name` for any other change."""
        return self.fields[0][1] if self.change == RENAMED and self.fields else self.name

    @property
    def also_changed(self) -> tuple[tuple[str, str, str], ...]:
        """The fields that changed together with the name of a renamed item (HF8-22); ()
        for any other change."""
        return self.fields[1:] if self.change == RENAMED else ()

    def text(self) -> str:
        if self.change in (RENAMED, CHANGED):
            if self.change == RENAMED:
                lines, more = [f"{self.change}: {self.old_name} -> {self.head}"], self.also_changed
            else:
                lines, more = [f"{self.change}: {self.head}"], self.fields
            lines += [f"      {w}: {b or '(none)'} -> {a or '(none)'}" for w, b, a in more]
            return "\n".join(lines)
        given = "; ".join(f"{w} {a or b}" for w, b, a in self.fields)
        return f"{self.change}: {self.head}" + (f": {given}" if given else "")


@dataclass(frozen=True)
class BlockChanges:
    """The changes of the block diagram of a folder since a Git revision."""

    folder: Path
    rev: str
    items: tuple[ItemChange, ...]
    note: str | None = None  # why one side is empty, when it is
    old_missing: bool = False  # the folder had no block diagram at `rev` (HF5-27)

    @property
    def changed(self) -> bool:
        return bool(self.items)

    def of(self, kind: str) -> tuple[ItemChange, ...]:
        return tuple(c for c in self.items if c.kind == kind)

    @property
    def title_line(self) -> str:
        return f"Block diagram changes in {self.folder.resolve().name} since {self.rev}"

    def text(self) -> str:
        lines = [self.title_line, "(canvas places and line routes are not compared)"]
        if self.note:
            lines.append(self.note)
        if not self.changed:
            lines.append(f"No subsystem, block or interface changed since {self.rev}.")
            return "\n".join(lines) + "\n"
        for c in self.of(TITLE):
            lines.append(f"Title: {c.fields[0][1] or '(none)'} -> {c.fields[0][2] or '(none)'}")
        for kind in KINDS:
            changes = self.of(kind)
            counts = ", ".join(
                f"{sum(1 for c in changes if c.change == k)} {k}" for k in (ADDED, REMOVED, CHANGED)
            )
            renamed = sum(1 for c in changes if c.change == RENAMED)
            counts += f", {renamed} {RENAMED}" if renamed else ""
            lines.append(f"{_PLURAL[kind]}: {counts}")
            lines += [f"  {c.text()}" for c in changes]
        return "\n".join(lines) + "\n"

    def ods(self) -> bytes:
        """The `.ods` bytes: one sheet *Block diagram changes*, one row for each changed field.
        The same changes always give the same bytes."""
        rows = [r for c in self.items for r in c.rows()]
        sheet = table_sheet(self.title_line, SHEET, CHANGE_COLUMNS, rows, CHANGE_WIDTHS)
        return tables_ods(self.title_line, (sheet,))


# ---- comparing ----------------------------------------------------------------------------------
def _value(v: Any) -> str:
    if isinstance(v, (list, tuple)):
        return ", ".join(_value(x) for x in v)
    return "" if v is None else str(v)


def _fields(raw: Mapping[str, Any], skip: Sequence[str] = ()) -> dict[str, str]:
    """The fields of one item of the file (its `to_dict`), as text, without the places. Each own
    field (R48) is a field of its own: `fields.Power`."""
    out: dict[str, str] = {}
    for k, v in raw.items():
        if k in PLACE_KEYS or k in skip:
            continue
        if k == "fields" and isinstance(v, Mapping):
            out.update({f"fields.{name}": _value(value) for name, value in v.items()})
        else:
            out[k] = _value(v)
    return out


def _renames(
    old: Mapping[str, dict[str, str]],
    new: Mapping[str, dict[str, str]],
    fits: Callable[[str, str], bool],
) -> dict[str, str]:
    """The renames among the items that went away and the new ones (old name: new name): the
    two `fits`, and neither has a twin that would fit too (HF7-26)."""
    gone = [n for n in old if n not in new]
    came = [n for n in new if n not in old]
    out: dict[str, str] = {}
    for g in gone:
        twins = [c for c in came if fits(g, c)]
        if len(twins) != 1:
            continue
        back = [x for x in gone if fits(x, twins[0])]
        if back == [g]:
            out[g] = twins[0]
    return out


def _differ(b: Mapping[str, str], a: Mapping[str, str]) -> tuple[tuple[str, str, str], ...]:
    """The fields (what, before, after) whose values differ, in the order of the file (now
    first)."""
    keys = dict.fromkeys([*a, *b])
    return tuple((w, b.get(w, ""), a.get(w, "")) for w in keys if b.get(w) != a.get(w))


def _ends(d: Diagram, block: str) -> frozenset[tuple[str, bool]]:
    """The interfaces of `block`: (id, whether it is the `from` end)."""
    return frozenset(
        (i.id, i.from_block == block) for i in d.interfaces if block in (i.from_block, i.to_block)
    )


def _compare(
    kind: str,
    old: Mapping[str, dict[str, str]],
    new: Mapping[str, dict[str, str]],
    about: Mapping[str, str],
    renames: Mapping[str, str] | None = None,
    key: str = "name",
) -> list[ItemChange]:
    out: list[ItemChange] = []
    renamed = dict(renames or {})
    newer = {b: a for a, b in renamed.items()}
    for name in {**old, **new}:
        if name in renamed:
            continue  # reported with its new name
        if name in newer:
            fields: tuple[tuple[str, str, str], ...] = ((key, newer[name], name),)
            fields += _differ(old[newer[name]], new[name])  # changed with the name (HF8-22)
            out.append(ItemChange(RENAMED, kind, name, fields, about.get(name, "")))
        elif name not in old:
            given = tuple((w, "", v) for w, v in new[name].items() if v)
            out.append(ItemChange(ADDED, kind, name, given, about.get(name, "")))
        elif name not in new:
            given = tuple((w, v, "") for w, v in old[name].items() if v)
            out.append(ItemChange(REMOVED, kind, name, given, about.get(name, "")))
        else:
            fields = _differ(old[name], new[name])
            if fields:
                out.append(ItemChange(CHANGED, kind, name, fields, about.get(name, "")))
    out.sort(key=lambda c: (natural_key(c.name), c.change))
    return out


def _about(d: Diagram) -> dict[str, str]:
    return {
        i.id: f"{i.from_block} - {i.to_block}" + (f": {i.name}" if i.name else "")
        for i in d.interfaces
    }


def compare(
    folder: str | Path, rev: str, old: Diagram, new: Diagram, note: str | None = None
) -> BlockChanges:
    """The changes from `old` (the diagram at `rev`) to `new` (the diagram now)."""
    items: list[ItemChange] = []
    if old.title != new.title:
        change = ADDED if old.title is None else REMOVED if new.title is None else CHANGED
        items.append(ItemChange(change, TITLE, "", (("title", old.title or "", new.title or ""),)))
    items += _compare(
        SUBSYSTEM,
        {x.name: _fields(x.to_dict()) for x in old.subsystems},
        {x.name: _fields(x.to_dict()) for x in new.subsystems},
        {},
    )
    before = {x.name: _fields(x.to_dict()) for x in old.blocks}
    after = {x.name: _fields(x.to_dict()) for x in new.blocks}
    ends_old = {x.name: _ends(old, x.name) for x in old.blocks}
    ends_new = {x.name: _ends(new, x.name) for x in new.blocks}

    def same_block(g: str, c: str) -> bool:
        """The link ends decide (HF8-22, D9); a block without links only by equal fields."""
        if ends_old[g] != ends_new[c]:
            return False
        return bool(ends_old[g]) or before[g] == after[c]

    moved = _renames(before, after, same_block)
    items += _compare(BLOCK, before, after, {}, moved)
    old_ifs = {i.id: _fields(i.to_dict(), ("id",)) for i in old.interfaces}
    new_ifs = {i.id: _fields(i.to_dict(), ("id",)) for i in new.interfaces}
    renumbered = _renames(old_ifs, new_ifs, lambda g, c: old_ifs[g] == new_ifs[c])
    about = {**_about(old), **_about(new)}
    items += _compare(INTERFACE, old_ifs, new_ifs, about, renumbered, "id")
    return BlockChanges(Path(folder), rev, tuple(items), note)


# ---- the changes as marks on a picture or the System tab (roadmap R73) --------------------------
def changed_keys(changes: BlockChanges) -> frozenset[str]:
    """The `item_key` of each subsystem, block and interface that was added, changed or renamed
    (what is still there to be drawn)."""
    return frozenset(
        item_key(c.kind, c.name) for c in changes.items if c.change != REMOVED and c.kind != TITLE
    )


def removed_words(changes: BlockChanges) -> tuple[str, ...]:
    """What was removed, in words for a status line or a legend: "IF-9 (OBC - STR)", "block
    STR", "subsystem AOCS"; interfaces first, as a reviewer looks for a lost link first."""
    out: list[str] = []
    for kind in (INTERFACE, BLOCK, SUBSYSTEM):
        for c in changes.of(kind):
            if c.change != REMOVED:
                continue
            if kind == INTERFACE:
                given = {w: b for w, b, _a in c.fields}
                ends = " - ".join(x for x in (given.get("from", ""), given.get("to", "")) if x)
                out.append(f"{c.name} ({ends})" if ends else c.name)
            else:
                out.append(f"{kind} {c.name}")
    return tuple(out)


def renamed_words(changes: BlockChanges) -> tuple[str, ...]:
    """What was renamed, in words for a status line or a legend: "TRX -> TRX-A", blocks first,
    then interfaces (HF7-26); with the fields that changed with the name: "OBC -> OBC-B (notes
    changed)" (HF8-22)."""
    out: list[str] = []
    for kind in (BLOCK, INTERFACE):
        for c in changes.of(kind):
            if c.change != RENAMED:
                continue
            also = ", ".join(w for w, _b, _a in c.also_changed)
            out.append(f"{c.old_name} -> {c.name}" + (f" ({also} changed)" if also else ""))
    return tuple(out)


def change_marks(changes: BlockChanges) -> ChangeMarks:
    """The marks of `changes` for a drawing (`hds.block_outputs.drawing`)."""
    return ChangeMarks(
        changes.rev,
        changed_keys(changes),
        removed_words(changes),
        any(c.kind == TITLE for c in changes.items),
        changes.old_missing,
        renamed_words(changes),
    )


# ---- reading both sides -------------------------------------------------------------------------
def parse_blocks(text: str, name: str) -> Diagram:
    """The block diagram in `text`, the file `name` (for the messages), with the checks and the
    messages of `hds.blocks.load_blocks`. Raises `BlocksError`."""
    try:
        data = load_yaml(text)
    except yaml.YAMLError as exc:
        raise BlocksError(yaml_error(name, exc, text)) from exc
    try:
        return Diagram.from_dict(data)
    except BlocksError as exc:
        raise BlocksError(located(name, text, str(exc), key=": unknown " in str(exc))) from exc


def revision_blocks(folder: str | Path, rev: str) -> Diagram | None:
    """The block diagram of `folder` as it was at Git revision `rev`; None when the revision has
    no such file. A file of the revision that cannot be read is a `BlocksError` (its messages
    name `REV:system.blocks.yaml`); a folder outside a repository, a missing Git or a wrong
    revision is a `GitError` (from `hds.git_show`)."""
    root = Path(folder)
    if not root.is_dir():
        raise BlockChangesError(f"There is no folder {root}.")
    text = git_show(rev, f"./{FILE_NAME}", root)
    if text is None:
        return None
    return parse_blocks(text, f"{rev}:{FILE_NAME}")


def read_changes(folder: str | Path, rev: str) -> BlockChanges:
    """The changes of the block diagram of `folder` since Git revision `rev` (see the module).
    Reads only. `BlockChangesError` or `BlocksError` when a side cannot be read or neither side
    has the file, `GitError` when Git cannot give the revision."""
    old = revision_blocks(folder, rev)
    path = blocks_path(folder)
    new = load_blocks(path) if path.is_file() else None
    if old is None and new is None:
        raise BlockChangesError(
            f"There is no block diagram {FILE_NAME} in {Path(folder)}, neither now nor at {rev}."
        )
    note = None
    if old is None:
        note = f"{rev} has no {FILE_NAME} in this folder: every item is added."
    elif new is None:
        note = f"There is no {FILE_NAME} in this folder now: every item is removed."
    result = compare(folder, rev, old or Diagram(), new or Diagram(), note)
    return replace(result, old_missing=True) if old is None else result


def write_changes(result: BlockChanges, path: str | Path) -> Path:
    """Write the changes to `path`: `.ods` (the sheet *Block diagram changes*) or `.txt` (the
    text that the command prints)."""
    p = Path(path)
    if p.suffix.lower() not in SUFFIXES:
        raise BlockChangesError(f"{p.name}: write the changes to a .ods or .txt file.")
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.suffix.lower() == ".ods":
        atomic_write_bytes(p, result.ods(), backup=False)
    else:
        atomic_write(p, result.text(), backup=False)
    return p


__all__ = [
    "ADDED",
    "BLOCK",
    "CHANGED",
    "CHANGE_COLUMNS",
    "INTERFACE",
    "REMOVED",
    "RENAMED",
    "SUBSYSTEM",
    "TITLE",
    "BlockChanges",
    "BlockChangesError",
    "ItemChange",
    "change_marks",
    "changed_keys",
    "compare",
    "parse_blocks",
    "read_changes",
    "removed_words",
    "renamed_words",
    "revision_blocks",
    "write_changes",
]
