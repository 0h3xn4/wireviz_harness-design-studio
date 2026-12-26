# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""What changed in a project since a Git revision (`diff --project DIR --rev REV`, File >
Changes in the project since…, roadmap R181), for a review board, a delivery note to the bench
or a change note: "what changed since tag `CDR`?".

The folder is read twice: as it is now, and as it was at the revision (a tag, a branch or a
commit), through the local `git show` of `hds.git_show` (the same path as `diff --rev`,
`wires --project --since` and `blocks diff --since`). One list then holds:

- **the harnesses** (the `.yml` files of the folder, not of its subfolders) that are new,
  removed, renamed or changed. A harness is the same when it has the same file name. A harness
  that went away and a new one are one *renamed* harness when they hold mostly the same objects
  (at least half of the objects of `hds.diff` of both are the same, places on the canvas not
  counted) and neither has another such twin: nothing is guessed (rule 5). A removed and an
  added harness that hold less in common but are each other's closest match stay removed and
  added, and both are named as *possibly renamed* with their share (CHKG-08). Each changed or
  renamed harness carries the diff of the `diff` command (`hds.diff`): its connectors, pins,
  cables, wires, connections, mates and sidecar records. A harness that cannot be read at the
  revision or now is one row that says why, and the others are still listed (CHKG-09);
- **the block diagram** (`system.blocks.yaml`) changes of `hds.block_changes`: blocks,
  subsystems, interfaces and their renames;
- **the change register rows added** since the revision (sidecar `changes`, roadmap R110), which
  a change board checks against the changes, and **the harnesses changed without a new change
  register row** (a change of places on the canvas only, or of the register only, needs none),
  with the removed harnesses and the added ones that are possibly renamed (CHKG-08).

Everything here reads; nothing is written next to the harnesses, no baseline is kept and nothing
is signed off (rule 7). Git is only asked for the files of the revision (rule 6)."""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from hds.adapter import HarnessView, load_harness, snapshot
from hds.block_changes import CHANGE_COLUMNS, BlockChanges, BlockChangesError, ItemChange
from hds.block_changes import read_changes as read_block_changes
from hds.blocks import FILE_NAME, BlocksError
from hds.change_register import NOT_SUGGESTED
from hds.connection_list import ProjectError
from hds.diff import Flat, HarnessDiff, compare, flatten
from hds.files import atomic_write, atomic_write_bytes
from hds.git_show import git_work_tree
from hds.interface_changes import revision_views
from hds.meta import Change
from hds.ods import empty_noted, table_sheet, tables_ods
from hds.pin_rows import natural_key

FORMAT = "hds-project-diff"  # the `format` of the JSON (version 1)
VERSION = 1
SUFFIXES = (".ods", ".csv", ".txt")
ADDED, REMOVED, RENAMED, CHANGED = "added", "removed", "renamed", "changed"
UNREADABLE = "cannot be read"  # at the revision or now: named, the others listed (CHKG-09)
HARNESS_CHANGES = (ADDED, REMOVED, RENAMED, CHANGED)  # in the order of the output
_ORDER = (*HARNESS_CHANGES, UNREADABLE)
SAME_SHARE = 0.5  # a renamed harness: at least this share of the objects of both is the same
_NOT_COMPARED_FOR_RENAME = frozenset({"layout"})  # places on the canvas tell nothing of a rename

HARNESS_COLUMNS = (
    "Harness",
    "Change",
    "Was",
    "Objects added",
    "Objects removed",
    "Objects changed",
    "Change register rows added",
    "Note",
)
HARNESS_WIDTHS: tuple[float, ...] = (40.0, 22.0, 40.0, 26.0, 26.0, 26.0, 60.0, 90.0)  # mm
DETAIL_COLUMNS = ("Harness", "Change", "Kind", "ID", "Field", "Before", "After")
DETAIL_WIDTHS: tuple[float, ...] = (34.0, 20.0, 30.0, 40.0, 34.0, 60.0, 60.0)
REGISTER_COLUMNS = ("Harness", "Version", "Date", "By", "Text", "Revision", "Sheets")
REGISTER_WIDTHS: tuple[float, ...] = (34.0, 22.0, 24.0, 26.0, 90.0, 22.0, 30.0)
BLOCK_WIDTHS: tuple[float, ...] = (20.0, 22.0, 34.0, 60.0, 24.0, 55.0, 55.0)
#: the one table of the CSV: what part of the project, then the columns of a change
CSV_COLUMNS = ("Part", "Harness", "Change", "Kind", "Name or ID", "Field", "Before", "After")
SHEETS = ("Harnesses", "Harness changes", "Block diagram changes", "Change register")


class ProjectDiffError(ValueError):
    """The changes cannot be listed: the folder is missing or not in a Git repository, it holds
    nothing to compare, or a harness or the block diagram of one side cannot be read. The message
    says which and why."""


@dataclass(frozen=True)
class HarnessChange:
    """One harness that is new, removed, renamed, changed or cannot be read. `name` is the file
    name now (the file name at the revision for a removed one); `was` the file name at the
    revision of a renamed one. `diff` is the diff of the `diff` command (every object as added
    for a new harness, as removed for a removed one; empty for one that cannot be read);
    `register` the change register rows added. `maybe` names the closest removed harness of an
    added one, or the closest added harness of a removed one, when the two are possibly one
    renamed harness (CHKG-08): `share` is the share of their objects that are the same and
    `maybe_diff` the diff between them. `note` says why a harness cannot be read."""

    change: str
    name: str
    diff: HarnessDiff
    was: str = ""
    register: tuple[Change, ...] = ()
    maybe: str = ""
    share: float = 0.0
    maybe_diff: HarnessDiff | None = None
    note: str = ""

    @property
    def needs_register_row(self) -> bool:
        """A changed or renamed harness with a change other than places on the canvas or the
        register itself, and no change register row added; a removed harness (its register went
        with it); an added harness that is possibly a renamed one, without a register row
        (CHKG-08). An added harness with no counterpart is never flagged."""
        if self.register:
            return False
        if self.change == REMOVED:
            return True
        if self.change == ADDED:
            return bool(self.maybe)
        if self.change not in (CHANGED, RENAMED):
            return False
        return any(c.kind not in NOT_SUGGESTED for c in self.diff.changes)

    def maybe_text(self) -> str:
        """`possibly W207.yml renamed, 40 % the same` (an added harness) or `possibly renamed
        to W209.yml, 40 % the same` (a removed one); empty when there is no counterpart."""
        if not self.maybe:
            return ""
        share = f"{round(self.share * 100)} % the same"
        if self.change == ADDED:
            return f"possibly {self.maybe} renamed, {share}"
        return f"possibly renamed to {self.maybe}, {share}"

    def head(self) -> str:
        n = self.diff.counts()
        counts = f"{n['added']} added, {n['removed']} removed, {n['changed']} changed"
        if self.change == RENAMED:
            more = f" ({counts})" if self.diff.changes else " (nothing else changed)"
            return f"{RENAMED}: {self.was} -> {self.name}{more}"
        if self.change == CHANGED:
            return f"{CHANGED}: {self.name}: {counts}"
        if self.change == UNREADABLE:
            return f"{UNREADABLE}: {self.name}: {self.note}"
        if self.maybe:
            return f"{self.change}: {self.name} ({self.maybe_text()})"
        return f"{self.change}: {self.name}"

    def register_name(self) -> str:
        """The harness in the line of those without a register row: `W207.yml (removed)`."""
        if self.change == REMOVED:
            return f"{self.name} (removed)"
        if self.change == ADDED:
            return f"{self.name} (new, possibly {self.maybe} renamed)"
        return self.name

    def cell_note(self) -> str:
        return self.note or self.maybe_text()

    def cells(self) -> tuple[str, ...]:
        n = self.diff.counts()
        rows = ", ".join(c.version for c in self.register)
        return (
            self.name,
            self.change,
            self.was,
            str(n["added"]),
            str(n["removed"]),
            str(n["changed"]),
            rows,
            self.cell_note(),
        )

    def details(self) -> list[tuple[str, ...]]:
        """One row per changed field: (harness, change, kind, id, field, before, after)."""
        out: list[tuple[str, ...]] = []
        for c in self.diff.changes if self.change in (CHANGED, RENAMED) else ():
            for f in c.fields or ():
                old, new = _cell(f.old, f.name), _cell(f.new, f.name)
                out.append((self.name, c.change, c.kind, c.id, f.name, old, new))
            if not c.fields:
                out.append((self.name, c.change, c.kind, c.id, "", "", ""))
        return out

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {"name": self.name, "change": self.change, "was": self.was or None}
        data["counts"] = self.diff.counts()
        data["changes"] = (
            [c.to_dict() for c in self.diff.changes] if self.change in (CHANGED, RENAMED) else []
        )
        data["register"] = [_register_dict(c) for c in self.register]
        data["possibly"] = (
            {"name": self.maybe, "share": round(self.share, 3)} if self.maybe else None
        )
        data["note"] = self.note or None
        return data


@dataclass(frozen=True)
class ProjectDiff:
    """The changes of a project folder since a Git revision (see the module)."""

    folder: Path
    rev: str
    harnesses: tuple[HarnessChange, ...]
    unchanged: tuple[str, ...]
    blocks: BlockChanges | None  # None: no block diagram now nor at the revision
    notes: tuple[str, ...] = field(default=())
    blocks_error: str = ""  # why the block diagram cannot be read (CHKG-09)

    @property
    def changed(self) -> bool:
        """True when anything changed, or a harness or the block diagram cannot be read (then
        it is not known that nothing changed)."""
        blocks = self.blocks is not None and self.blocks.changed
        return bool(self.harnesses) or blocks or bool(self.blocks_error)

    @property
    def complete(self) -> bool:
        """True when every harness and the block diagram could be read on both sides."""
        return not self.of(UNREADABLE) and not self.blocks_error

    def of(self, change: str) -> tuple[HarnessChange, ...]:
        return tuple(h for h in self.harnesses if h.change == change)

    @property
    def register(self) -> list[tuple[str, Change]]:
        """The change register rows added since the revision, by harness."""
        return [(h.name, c) for h in self.harnesses for c in h.register]

    @property
    def without_register_row(self) -> tuple[str, ...]:
        """The harnesses that a change board should see and that hold no new register row: the
        changed and renamed ones, then the removed ones and the added ones that are possibly
        renamed (CHKG-08)."""
        return tuple(h.name for h in self._flagged())

    def _flagged(self) -> list[HarnessChange]:
        return [h for h in self.harnesses if h.needs_register_row]

    @property
    def title_line(self) -> str:
        return f"Project changes in {self.folder.resolve().name} since {self.rev}"

    def counts_text(self) -> str:
        counts = ", ".join(f"{len(self.of(c))} {c}" for c in HARNESS_CHANGES)
        text = f"{counts}, {len(self.unchanged)} unchanged"
        if bad := len(self.of(UNREADABLE)):
            text += f", {bad} cannot be read"
        return text

    def summary(self) -> list[str]:
        """The short form: the harness counts, the block diagram counts, the register lines."""
        lines = [f"Harnesses: {self.counts_text()}"]
        lines += [f"  {h.head()}" for h in self.harnesses]
        lines.append(self._blocks_line())
        lines += self._register_lines()
        return lines

    def _blocks_line(self) -> str:
        if self.blocks_error:
            return f"Block diagram: cannot be read: {self.blocks_error}"
        if self.blocks is None:
            return f"Block diagram: there is no {FILE_NAME} in the folder, now or then."
        if not self.blocks.changed:
            return "Block diagram: no subsystem, block or interface changed."
        items = self.blocks.items
        counts = {k: sum(1 for c in items if c.change == k) for k in HARNESS_CHANGES}
        words = ", ".join(f"{n} {k}" for k, n in counts.items() if n)
        return f"Block diagram: {len(items)} item{'' if len(items) == 1 else 's'} ({words})"

    def _blocks_empty(self) -> str:
        """The sentence of an empty sheet *Block diagram changes*, as the window says it."""
        if self.blocks_error:
            return f"The block diagram cannot be read: {self.blocks_error}"
        if self.blocks is None:
            return f"There is no {FILE_NAME} in the folder, now or at {self.rev}."
        return f"No subsystem, block or interface changed since {self.rev}."

    def _register_lines(self) -> list[str]:
        rows = self.register
        lines = [f"Change register rows added since {self.rev}: {len(rows)}"]
        lines += [f"  {name}  {_register_line(c)}" for name, c in rows]
        flagged = self._flagged()
        changed = [h.name for h in flagged if h.change in (CHANGED, RENAMED)]
        other = [h.register_name() for h in flagged if h.change not in (CHANGED, RENAMED)]
        if changed:
            lines.append(
                f"Changed without a new change register row: {', '.join(changed)} "
                "(check that the change board saw them)"
            )
        if other:
            lines.append(
                f"Removed or new without a change register row: {', '.join(other)} "
                "(check that the change board saw them)"
            )
        return lines

    def text(self) -> str:
        lines = [self.title_line, *self.notes]
        if not self.changed:
            lines.append(f"Nothing changed since {self.rev}.")
        lines.append(f"Harnesses: {self.counts_text()}")
        for h in self.harnesses:
            lines.append(f"  {h.head()}")
            if h.change in (CHANGED, RENAMED):
                detail = h.diff.to_text().splitlines()[2:]  # past the head and the counts
                lines += [f"    {line}" if line else "" for line in detail]
            elif h.change == ADDED and h.maybe_diff is not None:
                lines.append(f"    if {h.maybe} was renamed to {h.name}, this changed:")
                detail = h.maybe_diff.to_text().splitlines()[2:]
                lines += [f"      {line}" if line else "" for line in detail]
        lines.append(self._blocks_line())
        if self.blocks is not None and self.blocks.changed:
            lines += [f"  {line}" for line in self.blocks.text().splitlines()[2:]]
        lines += self._register_lines()
        return "\n".join(lines) + "\n"

    def to_dict(self) -> dict[str, Any]:
        blocks: dict[str, Any] | None = None
        if self.blocks is not None:
            blocks = {
                "note": self.blocks.note,
                "changes": [_item_dict(c) for c in self.blocks.items],
            }
        elif self.blocks_error:
            blocks = {"note": f"cannot be read: {self.blocks_error}", "changes": []}
        return {
            "format": FORMAT,
            "version": VERSION,
            "folder": str(self.folder),
            "rev": self.rev,
            "changed": self.changed,
            "notes": list(self.notes),
            "complete": self.complete,
            "harnesses": [h.to_dict() for h in self.harnesses],
            "unchanged": list(self.unchanged),
            "block_diagram": blocks,
            "change_register": [
                {"harness": name, **_register_dict(c)} for name, c in self.register
            ],
            "without_register_row": list(self.without_register_row),
        }

    def json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, ensure_ascii=False) + "\n"

    def _block_rows(self) -> list[tuple[str, ...]]:
        return [r for c in self.blocks.items for r in c.rows()] if self.blocks else []

    def ods(self) -> bytes:
        """The `.ods` bytes: the sheets *Harnesses*, *Harness changes*, *Block diagram changes*
        and *Change register*. The same changes always give the same bytes."""
        harness_rows = [h.cells() for h in self.harnesses]
        harness_rows += [(name, "unchanged", "", "0", "0", "0", "", "") for name in self.unchanged]
        details = [r for h in self.harnesses for r in h.details()]
        register = [(name, *_register_cells(c)) for name, c in self.register]
        title = self.title_line
        # an empty sheet says in words what the window says (VIS8-09)
        sheets = (
            empty_noted(
                table_sheet(title, SHEETS[0], HARNESS_COLUMNS, harness_rows, HARNESS_WIDTHS),
                f"No harness in the folder, now or at {self.rev}.",
            ),
            empty_noted(
                table_sheet(title, SHEETS[1], DETAIL_COLUMNS, details, DETAIL_WIDTHS),
                f"No field of a harness changed since {self.rev}.",
            ),
            empty_noted(
                table_sheet(title, SHEETS[2], CHANGE_COLUMNS, self._block_rows(), BLOCK_WIDTHS),
                self._blocks_empty(),
            ),
            empty_noted(
                table_sheet(title, SHEETS[3], REGISTER_COLUMNS, register, REGISTER_WIDTHS),
                f"No change register row added since {self.rev}.",
            ),
        )
        return tables_ods(self.title_line, sheets)

    def csv(self) -> str:
        """One table: a row for each harness, each changed field, each block diagram change and
        each change register row added (column *Part* says which)."""
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(CSV_COLUMNS)
        for h in self.harnesses:
            note = h.cell_note()
            w.writerow(("harness", h.name, h.change, "", h.was, "note" if note else "", "", note))
            w.writerows(("harness change", *r) for r in h.details())
        for change, kind, name, about, what, before, after in self._block_rows():
            w.writerow(("block diagram", "", change, kind, name or about, what, before, after))
        for name, c in self.register:
            w.writerow(("change register", name, ADDED, "change", c.version, "text", "", c.text))
        return buf.getvalue()


# ---- small helpers ------------------------------------------------------------------------------
def _cell(v: Any, field: str = "") -> str:
    """A value of a field as a cell: a list of texts joined by "; " (not the list text
    `["PCDU_J6:2 -> ADCS_J2:2"]`), the ends of a connection with an arrow as the window shows
    them (VIS8-09); another value as JSON."""
    if v is None:
        return ""
    if isinstance(v, list) and all(isinstance(x, str) for x in v):
        items = [x.replace(" -> ", " \u2192 ") if field == "ends" else x for x in v]
        return "; ".join(items)
    return v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)


def _register_cells(c: Change) -> tuple[str, ...]:
    return (c.version, c.date or "", c.by or "", c.text or "", c.revision or "", c.sheets or "")


def _register_dict(c: Change) -> dict[str, Any]:
    keys = ("version", "date", "by", "text", "revision", "sheets")
    return {k: getattr(c, k) for k in keys}


def _register_line(c: Change) -> str:
    words = [c.version, c.date or "(no date)", c.by or "(no name)", c.text or "(no text)"]
    return "  ".join(words)


def _item_dict(c: ItemChange) -> dict[str, Any]:
    return {
        "change": c.change,
        "kind": c.kind,
        "name": c.name,
        "about": c.about,
        "fields": [{"what": w, "before": b, "after": a} for w, b, a in c.fields],
    }


def _objects(flat: Flat) -> set[str]:
    """The objects of a harness as words, for the rename test (places not counted)."""
    return {
        json.dumps([kind, oid, rec], sort_keys=True, ensure_ascii=False)
        for (kind, oid), rec in flat.items()
        if kind not in _NOT_COMPARED_FOR_RENAME
    }


def _same_share(a: set[str], b: set[str]) -> float:
    union = a | b
    return len(a & b) / len(union) if union else 0.0


def _maybe_renames(old: dict[str, Flat], new: dict[str, Flat]) -> dict[str, tuple[str, float]]:
    """The removed harnesses `old` and the added ones `new` that are not renamed but are each
    other's closest match (some objects the same, and no other harness as close on either
    side): new name -> (old name, share). Named as *possibly renamed*, never taken as renamed
    (CHKG-08)."""
    words = {("old", n): _objects(f) for n, f in old.items()}
    words |= {("new", n): _objects(f) for n, f in new.items()}
    share = {(o, n): _same_share(words[("old", o)], words[("new", n)]) for o in old for n in new}

    def best(pairs: list[tuple[tuple[str, str], float]]) -> tuple[str, str] | None:
        top = max((s for _, s in pairs), default=0.0)
        hits = [p for p, s in pairs if s == top]
        return hits[0] if top > 0 and len(hits) == 1 else None

    out: dict[str, tuple[str, float]] = {}
    for (o, n), s in share.items():
        if best([(p, v) for p, v in share.items() if p[0] == o]) == (o, n) and best(
            [(p, v) for p, v in share.items() if p[1] == n]
        ) == (o, n):
            out[n] = (o, s)
    return out


def _renames(old: dict[str, Flat], new: dict[str, Flat]) -> dict[str, str]:
    """The harnesses that went away (`old`) paired with new ones (`new`), new name -> old name:
    a pair holds at least `SAME_SHARE` of the same objects, and neither has another such twin."""
    words = {("old", n): _objects(f) for n, f in old.items()}
    words |= {("new", n): _objects(f) for n, f in new.items()}
    fits = {
        (o, n)
        for o in old
        for n in new
        if _same_share(words[("old", o)], words[("new", n)]) >= SAME_SHARE
    }
    out: dict[str, str] = {}
    for o, n in fits:
        if sum(1 for x, _ in fits if x == o) == 1 and sum(1 for _, y in fits if y == n) == 1:
            out[n] = o
    return out


def _added_rows(old: HarnessView | None, new: HarnessView) -> tuple[Change, ...]:
    known = {c.version for c in old.meta.changes} if old is not None else set()
    return tuple(c for c in new.meta.changes if c.version not in known)


# ---- reading ------------------------------------------------------------------------------------
def _now_views(
    folder: Path, bad: dict[str, str], step: Callable[[int, int], None]
) -> dict[str, HarnessView]:
    """The harnesses of the folder now; one that cannot be read goes into `bad` with why.
    `step(k, n)` before harness k of n is read."""
    out: dict[str, HarnessView] = {}
    paths = sorted((p for p in folder.glob("*.yml") if p.is_file()), key=lambda p: p.name)
    for k, path in enumerate(paths, 1):
        step(k, len(paths))
        try:
            out[path.name] = snapshot(load_harness(path))
        except (OSError, ValueError) as exc:
            bad[path.name] = _why(str(exc), path.name)
    return out


def _why(text: str, name: str, rev: str = "") -> str:
    """The reason of a read error, without the file name (and revision) it starts with."""
    text = " ".join(text.split())
    heads = [f"{name}: ", f"./{name}: "]
    heads = [f"{rev}:{h}" for h in heads] + heads if rev else heads
    for head in heads:
        if text.startswith(head):
            return text[len(head) :]
    return text


def _blocks(folder: Path, rev: str) -> tuple[BlockChanges | None, str]:
    """The block diagram changes, or why the block diagram cannot be read (CHKG-09)."""
    try:
        return read_block_changes(folder, rev), ""
    except BlockChangesError:  # no block diagram now nor then: nothing to list
        return None, ""
    except BlocksError as exc:
        return None, " ".join(str(exc).split())


def _unreadable(rev: str, then: dict[str, str], now: dict[str, str]) -> list[HarnessChange]:
    """One row for each harness that cannot be read at the revision or now (CHKG-09)."""
    out = []
    for name in sorted(then.keys() | now.keys(), key=natural_key):
        why = [f"at {rev}: {then[name]}"] if name in then else []
        why += [f"now: {now[name]}"] if name in now else []
        empty = compare({}, {}, f"{rev}:{name}", name)
        out.append(HarnessChange(UNREADABLE, name, empty, note="; ".join(why)))
    return out


def compare_views(
    folder: str | Path,
    rev: str,
    old: dict[str, HarnessView],
    new: dict[str, HarnessView],
    blocks: BlockChanges | None = None,
    notes: Sequence[str] = (),
    unreadable: Sequence[HarnessChange] = (),
    blocks_error: str = "",
) -> ProjectDiff:
    """The changes from the harnesses `old` (the folder at `rev`, by file name) to `new` (the
    folder now), with the block diagram changes `blocks`. `unreadable`: the rows of the
    harnesses that cannot be read on one side; they are left out of `old` and `new`. A harness
    that is the same view object in `old` and `new` (its files hold the same text then and now:
    `revision_views`) is unchanged without a comparison (PERF-02)."""
    skip = {h.name for h in unreadable}
    old = {n: v for n, v in old.items() if n not in skip}
    new = {n: v for n, v in new.items() if n not in skip}
    same = {n for n, v in new.items() if old.get(n) is v}
    flat_old = {n: flatten(v) for n, v in old.items() if n not in same}
    flat_new = {n: flatten(v) for n, v in new.items() if n not in same}
    gone = {n: f for n, f in flat_old.items() if n not in flat_new}
    came = {n: f for n, f in flat_new.items() if n not in flat_old}
    renamed = _renames(gone, came)
    maybe = _maybe_renames(
        {n: f for n, f in gone.items() if n not in renamed.values()},
        {n: f for n, f in came.items() if n not in renamed},
    )
    maybe_now = {o: (n, s) for n, (o, s) in maybe.items()}
    found: list[HarnessChange] = []
    unchanged: list[str] = []
    for name in sorted(new, key=natural_key):
        if name in same:
            unchanged.append(name)
            continue
        before = name if name in flat_old else renamed.get(name)
        if before is None:
            diff = compare({}, flat_new[name], f"{rev}:-", name)
            rows = _added_rows(None, new[name])
            if name in maybe:
                was, share = maybe[name]
                between = compare(flat_old[was], flat_new[name], f"{rev}:{was}", name)
                found.append(HarnessChange(ADDED, name, diff, "", rows, was, share, between))
            else:
                found.append(HarnessChange(ADDED, name, diff, register=rows))
            continue
        diff = compare(flat_old[before], flat_new[name], f"{rev}:{before}", name)
        rows = _added_rows(old[before], new[name])
        if before != name:
            found.append(HarnessChange(RENAMED, name, diff, before, rows))
        elif not diff.equal:
            found.append(HarnessChange(CHANGED, name, diff, register=rows))
        else:
            unchanged.append(name)
    for name in sorted(gone, key=natural_key):
        if name not in renamed.values():
            diff = compare(flat_old[name], {}, f"{rev}:{name}", "-")
            now_name, share = maybe_now.get(name, ("", 0.0))
            found.append(HarnessChange(REMOVED, name, diff, maybe=now_name, share=share))
    found += unreadable
    found.sort(key=lambda h: _ORDER.index(h.change))  # stable: by name in each
    return ProjectDiff(
        Path(folder), rev, tuple(found), tuple(unchanged), blocks, tuple(notes), blocks_error
    )


# The parts of the project diff in the order that `read_project_diff` reads them, each said to its
# `step`: the harnesses now one by one (k of n), the revision and the comparison at once (0 of 0)
STEPS = ("now", "then", "compare")


def read_project_diff(
    folder: str | Path, rev: str, step: Callable[[str, int, int], None] | None = None
) -> ProjectDiff:
    """The changes of the project in `folder` since Git revision `rev` (see the module). Reads
    only. A harness or the block diagram that cannot be read on one side is named, and the rest
    is listed (CHKG-09). `ProjectDiffError` when the folder is missing or in no Git repository,
    or holds nothing to compare; `GitError` (from `hds.git_show`) when Git cannot give the
    revision. `step(part, k, n)` is called as each part of `STEPS` is read (the window shows
    it). Git is called a fixed few times for any number of harnesses, and a harness with the same
    files then and now is not read twice (PERF-02)."""

    def say(part: str, k: int, n: int) -> None:
        if step is not None:
            step(part, k, n)

    root = Path(folder)
    if not root.is_dir():
        raise ProjectDiffError(f"There is no folder {root}.")
    if not git_work_tree(root):
        raise ProjectDiffError(
            f"The folder {root} is not in a Git repository (or Git is not installed), so there "
            "is no revision to compare with."
        )
    bad_now: dict[str, str] = {}
    bad_then: dict[str, str] = {}
    new = _now_views(root, bad_now, lambda k, n: say("now", k, n))
    say("then", 0, 0)
    try:
        old = dict(revision_views(root, rev, bad_then, now=new))
    except ProjectError as exc:
        raise ProjectDiffError(str(exc)) from exc
    blocks, blocks_error = _blocks(root, rev)
    bad_then = {n: _why(why, n, rev) for n, why in bad_then.items()}
    unreadable = _unreadable(rev, bad_then, bad_now)
    if not new and not old and blocks is None and not unreadable and not blocks_error:
        raise ProjectDiffError(
            f"There is no harness (.yml) and no {FILE_NAME} in {root}, neither now nor at {rev}."
        )
    notes = []
    if not old and not bad_then:
        notes.append(f"{rev} has no .yml file in this folder: every harness is added.")
    say("compare", 0, 0)
    return compare_views(root, rev, old, new, blocks, notes, unreadable, blocks_error)


def write_project_diff(result: ProjectDiff, path: str | Path) -> Path:
    """Write the changes to `path`: `.ods` (four sheets), `.csv` (one table) or `.txt` (the text
    that the command prints)."""
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix not in SUFFIXES:
        raise ProjectDiffError(f"{p.name}: write the changes to a .ods, .csv or .txt file.")
    p.parent.mkdir(parents=True, exist_ok=True)
    if suffix == ".ods":
        atomic_write_bytes(p, result.ods(), backup=False)
    elif suffix == ".csv":
        atomic_write(p, result.csv(), backup=False)
    else:
        atomic_write(p, result.text(), backup=False)
    return p


def default_name(folder: str | Path, rev: str) -> str:
    """The file name that the Workbench offers: `<folder>-changes-since-<rev>.ods` (a `/` or
    another character that a file name cannot hold becomes `-`)."""
    safe = "".join(ch if ch.isalnum() or ch in "._-" else "-" for ch in rev) or "rev"
    return f"{Path(folder).resolve().name}-changes-since-{safe}.ods"


__all__ = [
    "ADDED",
    "CHANGED",
    "CSV_COLUMNS",
    "FORMAT",
    "REMOVED",
    "RENAMED",
    "SHEETS",
    "STEPS",
    "UNREADABLE",
    "HarnessChange",
    "ProjectDiff",
    "ProjectDiffError",
    "compare_views",
    "default_name",
    "read_project_diff",
    "write_project_diff",
]
