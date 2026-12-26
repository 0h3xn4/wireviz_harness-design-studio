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
  counted) and neither has another such twin: nothing is guessed (rule 5). Each changed or
  renamed harness carries the diff of the `diff` command (`hds.diff`): its connectors, pins,
  cables, wires, connections, mates and sidecar records;
- **the block diagram** (`system.blocks.yaml`) changes of `hds.block_changes`: blocks,
  subsystems, interfaces and their renames;
- **the change register rows added** since the revision (sidecar `changes`, roadmap R110), which
  a change board checks against the changes, and **the harnesses changed without a new change
  register row** (a change of places on the canvas only, or of the register only, needs none).

Everything here reads; nothing is written next to the harnesses, no baseline is kept and nothing
is signed off (rule 7). Git is only asked for the files of the revision (rule 6)."""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Sequence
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
from hds.ods import table_sheet, tables_ods
from hds.pin_rows import natural_key

FORMAT = "hds-project-diff"  # the `format` of the JSON (version 1)
VERSION = 1
SUFFIXES = (".ods", ".csv", ".txt")
ADDED, REMOVED, RENAMED, CHANGED = "added", "removed", "renamed", "changed"
HARNESS_CHANGES = (ADDED, REMOVED, RENAMED, CHANGED)  # in the order of the output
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
)
HARNESS_WIDTHS: tuple[float, ...] = (40.0, 22.0, 40.0, 26.0, 26.0, 26.0, 60.0)  # mm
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
    """One harness that is new, removed, renamed or changed. `name` is the file name now (the
    file name at the revision for a removed one); `was` the file name at the revision of a
    renamed one. `diff` is the diff of the `diff` command (every object as added for a new
    harness, as removed for a removed one); `register` the change register rows added."""

    change: str
    name: str
    diff: HarnessDiff
    was: str = ""
    register: tuple[Change, ...] = ()

    @property
    def needs_register_row(self) -> bool:
        """A changed or renamed harness with a change other than places on the canvas or the
        register itself, and no change register row added."""
        if self.change not in (CHANGED, RENAMED) or self.register:
            return False
        return any(c.kind not in NOT_SUGGESTED for c in self.diff.changes)

    def head(self) -> str:
        n = self.diff.counts()
        counts = f"{n['added']} added, {n['removed']} removed, {n['changed']} changed"
        if self.change == RENAMED:
            more = f" ({counts})" if self.diff.changes else " (nothing else changed)"
            return f"{RENAMED}: {self.was} -> {self.name}{more}"
        if self.change == CHANGED:
            return f"{CHANGED}: {self.name}: {counts}"
        return f"{self.change}: {self.name}"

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
        )

    def details(self) -> list[tuple[str, ...]]:
        """One row per changed field: (harness, change, kind, id, field, before, after)."""
        out: list[tuple[str, ...]] = []
        for c in self.diff.changes if self.change in (CHANGED, RENAMED) else ():
            for f in c.fields or ():
                out.append((self.name, c.change, c.kind, c.id, f.name, _cell(f.old), _cell(f.new)))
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

    @property
    def changed(self) -> bool:
        return bool(self.harnesses) or (self.blocks is not None and self.blocks.changed)

    def of(self, change: str) -> tuple[HarnessChange, ...]:
        return tuple(h for h in self.harnesses if h.change == change)

    @property
    def register(self) -> list[tuple[str, Change]]:
        """The change register rows added since the revision, by harness."""
        return [(h.name, c) for h in self.harnesses for c in h.register]

    @property
    def without_register_row(self) -> tuple[str, ...]:
        return tuple(h.name for h in self.harnesses if h.needs_register_row)

    @property
    def title_line(self) -> str:
        return f"Project changes in {self.folder.resolve().name} since {self.rev}"

    def counts_text(self) -> str:
        counts = ", ".join(f"{len(self.of(c))} {c}" for c in HARNESS_CHANGES)
        return f"{counts}, {len(self.unchanged)} unchanged"

    def summary(self) -> list[str]:
        """The short form: the harness counts, the block diagram counts, the register lines."""
        lines = [f"Harnesses: {self.counts_text()}"]
        lines += [f"  {h.head()}" for h in self.harnesses]
        lines.append(self._blocks_line())
        lines += self._register_lines()
        return lines

    def _blocks_line(self) -> str:
        if self.blocks is None:
            return f"Block diagram: there is no {FILE_NAME} in the folder, now or then."
        if not self.blocks.changed:
            return "Block diagram: no subsystem, block or interface changed."
        items = self.blocks.items
        counts = {k: sum(1 for c in items if c.change == k) for k in HARNESS_CHANGES}
        words = ", ".join(f"{n} {k}" for k, n in counts.items() if n)
        return f"Block diagram: {len(items)} item{'' if len(items) == 1 else 's'} ({words})"

    def _register_lines(self) -> list[str]:
        rows = self.register
        lines = [f"Change register rows added since {self.rev}: {len(rows)}"]
        lines += [f"  {name}  {_register_line(c)}" for name, c in rows]
        missing = self.without_register_row
        if missing:
            lines.append(
                f"Changed without a new change register row: {', '.join(missing)} "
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
        return {
            "format": FORMAT,
            "version": VERSION,
            "folder": str(self.folder),
            "rev": self.rev,
            "changed": self.changed,
            "notes": list(self.notes),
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
        harness_rows += [(name, "unchanged", "", "0", "0", "0", "") for name in self.unchanged]
        details = [r for h in self.harnesses for r in h.details()]
        register = [(name, *_register_cells(c)) for name, c in self.register]
        sheets = (
            table_sheet(self.title_line, SHEETS[0], HARNESS_COLUMNS, harness_rows, HARNESS_WIDTHS),
            table_sheet(self.title_line, SHEETS[1], DETAIL_COLUMNS, details, DETAIL_WIDTHS),
            table_sheet(
                self.title_line, SHEETS[2], CHANGE_COLUMNS, self._block_rows(), BLOCK_WIDTHS
            ),
            table_sheet(self.title_line, SHEETS[3], REGISTER_COLUMNS, register, REGISTER_WIDTHS),
        )
        return tables_ods(self.title_line, sheets)

    def csv(self) -> str:
        """One table: a row for each harness, each changed field, each block diagram change and
        each change register row added (column *Part* says which)."""
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(CSV_COLUMNS)
        for h in self.harnesses:
            w.writerow(("harness", h.name, h.change, "", h.was, "", "", ""))
            w.writerows(("harness change", *r) for r in h.details())
        for change, kind, name, about, what, before, after in self._block_rows():
            w.writerow(("block diagram", "", change, kind, name or about, what, before, after))
        for name, c in self.register:
            w.writerow(("change register", name, ADDED, "change", c.version, "text", "", c.text))
        return buf.getvalue()


# ---- small helpers ------------------------------------------------------------------------------
def _cell(v: Any) -> str:
    if v is None:
        return ""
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
def _now_views(folder: Path) -> dict[str, HarnessView]:
    out: dict[str, HarnessView] = {}
    for path in sorted((p for p in folder.glob("*.yml") if p.is_file()), key=lambda p: p.name):
        try:
            out[path.name] = snapshot(load_harness(path))
        except (OSError, ValueError) as exc:
            raise ProjectDiffError(
                f"{path.name}: {exc} No changes were listed: fix or move the file."
            ) from exc
    return out


def _blocks(folder: Path, rev: str) -> BlockChanges | None:
    try:
        return read_block_changes(folder, rev)
    except BlockChangesError:  # no block diagram now nor then: nothing to list
        return None
    except BlocksError as exc:
        raise ProjectDiffError(f"{exc} No changes were listed.") from exc


def compare_views(
    folder: str | Path,
    rev: str,
    old: dict[str, HarnessView],
    new: dict[str, HarnessView],
    blocks: BlockChanges | None = None,
    notes: Sequence[str] = (),
) -> ProjectDiff:
    """The changes from the harnesses `old` (the folder at `rev`, by file name) to `new` (the
    folder now), with the block diagram changes `blocks`."""
    flat_old = {n: flatten(v) for n, v in old.items()}
    flat_new = {n: flatten(v) for n, v in new.items()}
    gone = {n: f for n, f in flat_old.items() if n not in flat_new}
    came = {n: f for n, f in flat_new.items() if n not in flat_old}
    renamed = _renames(gone, came)
    found: list[HarnessChange] = []
    unchanged: list[str] = []
    for name in sorted(flat_new, key=natural_key):
        before = name if name in flat_old else renamed.get(name)
        if before is None:
            diff = compare({}, flat_new[name], f"{rev}:-", name)
            found.append(HarnessChange(ADDED, name, diff, register=_added_rows(None, new[name])))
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
            found.append(HarnessChange(REMOVED, name, diff))
    found.sort(key=lambda h: HARNESS_CHANGES.index(h.change))  # stable: by name in each
    return ProjectDiff(Path(folder), rev, tuple(found), tuple(unchanged), blocks, tuple(notes))


def read_project_diff(folder: str | Path, rev: str) -> ProjectDiff:
    """The changes of the project in `folder` since Git revision `rev` (see the module). Reads
    only. `ProjectDiffError` when the folder is missing or in no Git repository, holds nothing to
    compare, or a side cannot be read; `GitError` (from `hds.git_show`) when Git cannot give the
    revision."""
    root = Path(folder)
    if not root.is_dir():
        raise ProjectDiffError(f"There is no folder {root}.")
    if not git_work_tree(root):
        raise ProjectDiffError(
            f"The folder {root} is not in a Git repository (or Git is not installed), so there "
            "is no revision to compare with."
        )
    new = _now_views(root)
    try:
        old = dict(revision_views(root, rev))
    except ProjectError as exc:
        raise ProjectDiffError(str(exc)) from exc
    blocks = _blocks(root, rev)
    if not new and not old and blocks is None:
        raise ProjectDiffError(
            f"There is no harness (.yml) and no {FILE_NAME} in {root}, neither now nor at {rev}."
        )
    notes = []
    if not old:
        notes.append(f"{rev} has no .yml file in this folder: every harness is added.")
    return compare_views(root, rev, old, new, blocks, notes)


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
    "HarnessChange",
    "ProjectDiff",
    "ProjectDiffError",
    "compare_views",
    "default_name",
    "read_project_diff",
    "write_project_diff",
]
