# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Read back a block list that was changed in a spreadsheet (roadmap R62): Diagram > Import
list… and `blocks import-list FILE [DIR]`.

Systems engineers keep their unit and interface lists in spreadsheets. Export list… writes the
blocks and interfaces of `system.blocks.yaml` as `.ods` or `.csv`; this module reads such a file
back, **in the layout of Export list only** (`hds.block_outputs.list_columns`), so that a change
made there does not have to be typed again. It is no drawing import: no layout of another tool
is read.

What is read:

- the sheet *Interfaces* (the first sheet of the `.ods`, or the `.csv`): one row per interface
  (`ID`, `From`, `To`, `Interface`, `Interface type`, `Requirements`, `Notes` and the own fields
  of the interfaces), the type and the subsystem path of both blocks (`From type`, `From
  subsystem`, ...), and one row per block that has no interface (only its `From` cells and its
  requirement IDs);
- the sheets *Block fields* (the own fields of the blocks, with their type and subsystem) and
  *Interface fields* of the `.ods`, when the file has them. The sheets of sums are worked out
  and not read.

How a row changes the diagram:

- a block name that the diagram does not have adds a block of the type of its row, in its
  subsystem (a subsystem that the diagram does not have is added too). On a canvas with places,
  the new block gets a free place in its frame (or in a free column right of the drawing);
- a changed cell changes the type or the subsystem of a block, or the ends, name, type,
  requirement IDs, notes or own fields of an interface. Where a block is in several rows, the
  rows that change a value must agree; else nothing changes and the list says why;
- a row with an `ID` that the diagram has is that interface (IDs are compared without case);
  a row without one adds an interface (with the next free id); a row with an `ID` the diagram
  does not have adds the interface under that id. A row without a known `ID` that joins the
  same blocks with the same name as one link of the diagram adds nothing ("same as IF-1"), so
  a cleared ID column does not double every link (HF4-18);
- a column of Export list that the file does not have changes nothing; an empty cell of a
  present column clears, and the clearings are listed first (HF4-06). Number cells are read as
  the field editor reads them (`hds.field_numbers`): `1,200` and `1.200` are refused, never
  guessed (HF4-15, HF5-07); a row that swaps From and To of a link turns its direction: the
  harnesses still match it, and the link sums count it the other way (HF5-31);
- a block name is renamed only through rows that keep their `ID`: when every row of an
  interface of block `OBC` gives `OBC-A` in its place and no row names `OBC` any more. A block
  that harness sidecars name (`mates_device`) is renamed only with `carry` (*Rename and change
  the sidecars too* in the Import list window, `--carry-renames`), which changes those
  sidecars with the step, as Rename on the System tab and `blocks rename` do (HF6-11); without
  it the rename is held back and offered (`ListImport.held`), and the old block stays;
- a block or an interface that the file does not list stays, unless *Remove what the file does
  not list* (`--remove`) is chosen (off by default: an old copy of the list must not take newer
  blocks away). Subsystems are never removed;
- an unknown block type, interface type or field is reported, not added (rule 5: the types of
  the project are in `config/types.json`). The `Harness per model` column is worked out from
  the models of the blocks; a change there is reported, as the models are not in the list.

Nothing is written here: `plan_import` gives the diagram after the import and the list of the
changes (`ListImport.lines`), which the person sees first; the caller writes the file (the old
one stays in `.bak`) and the editor makes it one undo step. Nothing reads or writes a harness."""

from __future__ import annotations

import csv
import io
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING

from hds.block_changes import ItemChange, compare
from hds.block_edit import COPY_GAP, fit_frames, free_place, snap
from hds.block_outputs import (
    BLOCK_H,
    BLOCK_W,
    FRAME_HEAD,
    FRAME_PAD,
    LIST_COLUMNS,
    block_size,
    models_text,
)
from hds.blocks import (
    Block,
    BlocksError,
    Box,
    Diagram,
    FieldValue,
    FieldValues,
    Interface,
    Subsystem,
    block_name,
    reqs_from_text,
    with_field,
)
from hds.field_numbers import AmbiguousNumber, read_number
from hds.odf_read import OdsError, ods_rows, sheet_names
from hds.vocabulary import FieldDef

if TYPE_CHECKING:
    from hds.project_rename import Plan

SUFFIXES = (".ods", ".csv")
INTERFACES, BLOCK_FIELDS, INTERFACE_FIELDS = "Interfaces", "Block fields", "Interface fields"
BLOCK_FIELD_KEYS = ("Block", "Type", "Subsystem")
INTERFACE_FIELD_KEYS = ("ID", "From", "To", "Interface", "Interface type")
PATH_SEP = " > "  # between the subsystems of a path cell ("Flatsat table > Power")
MAX_NAMES = 8  # the names of what stays, listed before "and N more"
# how the sidecars of a carried rename come back: Undo in the Workbench, the `.bak` files that
# `project_rename.apply` keeps on the command line (HF7-27)
UNDO_BACK = "Undo writes them back"
BAK_BACK = "the old files are kept as .bak"


class ListImportError(ValueError):
    """The list cannot be read: not an `.ods` or `.csv`, or not in the layout of Export list.
    The message names the file and says why."""


@dataclass(frozen=True)
class Row:
    """One row of a sheet: its sheet, its number in the sheet and its cells by column head."""

    sheet: str
    number: int
    cells: Mapping[str, str]

    def get(self, column: str) -> str:
        return self.cells.get(column, "").strip()

    @property
    def where(self) -> str:
        return f"{self.sheet}, row {self.number}"


@dataclass(frozen=True)
class ListRows:
    """The rows of a list file, by sheet (the sheets that the import reads), and the columns of
    each sheet that are neither a column of Export list nor an own field (`unknown_columns`)."""

    path: Path
    sheets: Mapping[str, tuple[Row, ...]]
    heads: Mapping[str, tuple[str, ...]]


@dataclass(frozen=True)
class ListImport:
    """What an import of a list changes: the diagram before and after, the renamed blocks, the
    changes (as `blocks diff` lists them), what the file does not list and stays (`kept`) and
    the cells or rows that were not used (`notes`, each with its sheet and row)."""

    source: Path
    before: Diagram
    after: Diagram
    renames: tuple[tuple[str, str], ...] = ()
    changes: tuple[ItemChange, ...] = ()
    kept: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()
    remove: bool = False
    added: tuple[str, ...] = field(default=(), compare=False)  # the new blocks, to select
    # the moved or removed links that harnesses of the folder build, with those harnesses
    built: tuple[tuple[str, tuple[str, ...]], ...] = ()
    checks: tuple[str, ...] = ()  # read, but worth a look: a near-twin block name (HF4-17)
    # the links whose From and To the file swaps: the harnesses still match them (they join the
    # same two blocks), and the link sums count them the other way (HF5-31)
    swapped: tuple[str, ...] = ()
    # renames held back because harness sidecars name the block (old, new, sidecar files): an
    # import with `carry` makes them and changes those sidecars too (HF6-11)
    held: tuple[tuple[str, str, tuple[str, ...]], ...] = ()
    # the sidecar changes of the renames made with `carry`, written with the step
    files: Plan | None = field(default=None, compare=False)

    @property
    def to_fill(self) -> tuple[str, ...]:
        """The new blocks whose type has models: the list holds no models (to fill in)."""
        return tuple(
            n for n in self.added if (b := self.after.block(n)) and self.after.has_models(b)
        )

    @property
    def changed(self) -> bool:
        return self.after != self.before

    def lines(self, way_back: str = UNDO_BACK) -> list[str]:
        """The list of the changes as the person reads it before anything changes. `way_back`:
        how the sidecars of a carried rename come back (the Workbench: Undo; the command line:
        `BAK_BACK`, HF7-27)."""
        out: list[str] = []
        carried = self.files.lines if self.files is not None else []
        for old, new in self.renames:
            out.append(f"renamed: block {old} -> {new}")
        if carried:  # the sidecars that a carried rename changes (HF6-11)
            out.append(f"  and in the sidecars ({way_back}):")
            out += [f"    {line}" for line in carried]
        for old, new, files in self.held:
            out.append(
                f"rename offered: block {old} -> {new}; {', '.join(files)} name {old} "
                "(mates_device). Rename and change the sidecars too (or --carry-renames) renames "
                f"it there too; else {new} is not added and {old} stays"
            )
        built = dict(self.built)
        cleared = [c for c in self.changes if c.change == "changed" and _clears(c)]
        if cleared:  # values that the file takes away, before the other changes (HF4-06)
            out.append(f"cleared ({len(cleared)}): an empty cell of the file takes the value away")
            out += ["  " + _cleared_text(c) for c in cleared]
        swapped = set(self.swapped)
        for c in self.changes:
            out.append(c.text())
            if c.kind == "interface" and c.name in swapped:
                now = self.after.interface(c.name)
                if now is not None:
                    out.append(
                        f"      From and To swapped ({now.from_block} -> {now.to_block}): the "
                        f"harnesses still match; the link sums count {c.name} the other way now"
                    )
            if c.kind == "interface" and c.name in built:
                harnesses = ", ".join(built[c.name])
                out.append(
                    f"      built by {harnesses}: the harness no longer matches the plan "
                    "(blocks verify reports it)"
                )
        if not out:
            out.append("Nothing in the diagram changes.")
        if self.checks:
            out += [f"check: {c}" for c in self.checks]
        if self.to_fill:
            out.append(f"models to fill in on the System tab: {_names(self.to_fill)}")
        if self.kept:
            out.append(f"stays, not in the file ({len(self.kept)}): {_names(self.kept)}")
        if self.notes:
            out += ["", f"Not read ({len(self.notes)}):"]
            out += [f"  {n}" for n in self.notes]
        return out

    def counts(self) -> str:
        """`2 added, 1 removed, 3 changed, 1 renamed` (only the kinds that occur)."""
        tally: dict[str, int] = {}
        for c in self.changes:
            tally[c.change] = tally.get(c.change, 0) + 1
        if self.renames:
            tally["renamed"] = len(self.renames)
        return ", ".join(f"{n} {k}" for k, n in tally.items()) or "no change"

    def text(self, way_back: str = UNDO_BACK) -> str:
        head = f"Import of {self.source.name} into the block diagram: {self.counts()}"
        return "\n".join([head, *self.lines(way_back)]) + "\n"


def _clears(c: ItemChange) -> bool:
    return any(b and not a for _w, b, a in c.fields)


def _cleared_text(c: ItemChange) -> str:
    gone = ", ".join(f"{w} {b}" for w, b, a in c.fields if b and not a)
    return f"{c.head}: {gone}"


def _names(names: Sequence[str]) -> str:
    shown = ", ".join(names[:MAX_NAMES])
    more = len(names) - MAX_NAMES
    return f"{shown} and {more} more" if more > 0 else shown


# ---- reading the file ---------------------------------------------------------------------------
def _padded(cells: list[str], heads: Sequence[str]) -> list[str]:
    return [*cells, *[""] * (len(heads) - len(cells))][: len(heads)]


def _table(
    rows: list[tuple[int, list[str]]], sheet: str, keys: Sequence[str], name: str
) -> tuple[tuple[str, ...], tuple[Row, ...]]:
    """The column heads and the rows of one sheet: the head is the first row that holds every
    column of `keys` (Export list writes it first); the rows below it are read."""
    for k, (_n, cells) in enumerate(rows):
        heads = tuple(c.strip() for c in cells)
        if all(key in heads for key in keys):
            body = tuple(
                Row(sheet, n, {h: c for h, c in zip(heads, _padded(got, heads), strict=True) if h})
                for n, got in rows[k + 1 :]
            )
            return heads, body
    raise ListImportError(
        f"{name}: the sheet {sheet} has no row with the columns {', '.join(keys)}. Read a list "
        "that Export list wrote (Diagram > Export list… or blocks list --export)."
    )


def read_list(path: str | Path) -> ListRows:
    """The rows of a list in the layout of Export list (`.ods` or `.csv`). Raises
    `ListImportError` (and `OSError` for a file that cannot be read)."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix not in SUFFIXES:
        raise ListImportError(
            f"{path.name}: give an .ods or .csv file in the layout of Export list."
        )
    need = ("ID", "From", "To")
    sheets: dict[str, tuple[Row, ...]] = {}
    heads: dict[str, tuple[str, ...]] = {}
    if suffix == ".csv":
        try:
            text = path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError as exc:  # Excel's plain "CSV" on Windows (HF4-22)
            raise ListImportError(
                f"{path.name} is not a UTF-8 text (byte {exc.start + 1} cannot be read): save "
                'it as "CSV UTF-8", or as .ods, and import it again.'
            ) from exc
        sample = text.split("\n", 1)[0]
        delimiter = ";" if sample.count(";") > sample.count(",") else ","
        reader = csv.reader(io.StringIO(text), delimiter=delimiter)
        raw = [(n, row) for n, row in enumerate(reader, 1) if any(c.strip() for c in row)]
        heads[INTERFACES], sheets[INTERFACES] = _table(raw, INTERFACES, need, path.name)
        return ListRows(path, sheets, heads)
    try:
        names = sheet_names(path)
        first = list(ods_rows(path))
        heads[INTERFACES], sheets[INTERFACES] = _table(first, INTERFACES, need, path.name)
        for sheet, keys in (
            (BLOCK_FIELDS, BLOCK_FIELD_KEYS),
            (INTERFACE_FIELDS, INTERFACE_FIELD_KEYS),
        ):
            if sheet in names:
                heads[sheet], sheets[sheet] = _table(
                    list(ods_rows(path, sheet)), sheet, keys, path.name
                )
    except OdsError as exc:
        raise ListImportError(str(exc)) from exc
    return ListRows(path, sheets, heads)


# ---- values of the cells ------------------------------------------------------------------------
def _number(text: str, unit: str) -> float | int:
    """The number of a cell of a number field: `6.5 W` or `6,5` (the unit of the field may
    follow), read by the rule of the field editor of the System tab (`hds.field_numbers`,
    HF5-07). A text that may be a thousands-grouped number (`1,200`, `1.200`, `1.200,5`) is
    refused, not guessed (`AmbiguousNumber`, its message says what to write). Raises
    `ValueError`."""
    try:
        return read_number(text, unit)
    except AmbiguousNumber as exc:
        if not exc.readings:
            raise AmbiguousNumber(
                f"{text}: the comma may be a decimal mark or a thousands separator; write "
                "the number with a point and no grouping",
                (),
            ) from None
        a, b = exc.readings
        raise AmbiguousNumber(f"{text}: is it {a} or {b}? Write {a} or {b}", exc.readings) from None


def _cell_value(text: str, f: FieldDef) -> FieldValue | None:
    """The value of an own field in a cell: None for an empty cell. Raises `ValueError`."""
    t = text.strip()
    if not t:
        return None
    if "\n" in t:
        raise ValueError("a field holds no line break")
    return _number(t, f.unit) if f.number else t


def _path(text: str) -> tuple[str, ...]:
    return tuple(p.strip() for p in text.split(PATH_SEP.strip()) if p.strip())


# ---- the import ---------------------------------------------------------------------------------
class _Proposals:
    """The values that the rows give for one value of one item (a block's type, an interface's
    name ...): a value equal to the current one changes nothing; the rows that change it must
    agree."""

    def __init__(self) -> None:
        self.given: dict[tuple[str, str], list[tuple[object, str]]] = {}

    def add(self, item: str, what: str, value: object, where: str) -> None:
        self.given.setdefault((item, what), []).append((value, where))

    def changed(
        self, item: str, what: str, now: object, notes: list[str], label: str
    ) -> tuple[bool, object]:
        """(True, value) when the rows change the value and agree; else (False, now)."""
        got = [(v, w) for v, w in self.given.get((item, what), []) if v != now]
        values = list(dict.fromkeys(repr(v) for v, _w in got))
        if not got:
            return False, now
        if len(values) > 1:
            shown = "; ".join(f"{_show(v)} ({w})" for v, w in got)
            notes.append(
                f"{label}: the rows give different values ({shown}); it stays {_show(now)}"
            )
            return False, now
        return True, got[0][0]


def _show(v: object) -> str:
    if v is None or v == () or v == "":
        return "(none)"
    if isinstance(v, tuple):
        return ", ".join(str(x) for x in v)
    return str(v)


@dataclass
class _Work:
    """The state of one import while it is planned."""

    before: Diagram
    rows: ListRows
    folder: Path | None
    remove: bool
    notes: list[str] = field(default_factory=list)
    props: _Proposals = field(default_factory=_Proposals)
    block_types: dict[str, str] = field(default_factory=dict)  # a cell -> the type key
    listed: set[str] = field(default_factory=set)  # the block names of the file
    ids: set[str] = field(default_factory=set)  # the interface ids of the file
    bad_types: set[str] = field(default_factory=set)  # blocks of a row with an unknown type
    row_iface: dict[int, str] = field(default_factory=dict)  # a row number -> its interface
    checks: list[str] = field(default_factory=list)  # read, but worth a look (HF4-17)
    carry: bool = False  # a rename changes the sidecars that name the block (HF6-11)
    carried: list[Plan] = field(default_factory=list)
    held: list[tuple[str, str, tuple[str, ...]]] = field(default_factory=list)

    def __post_init__(self) -> None:
        for t in self.before.types.block_types:
            self.block_types.setdefault(t.key.casefold(), t.key)
            self.block_types.setdefault(t.name.casefold(), t.key)

    def note(self, row: Row | None, text: str) -> None:
        self.notes.append(f"{row.where}: {text}" if row is not None else text)

    def block_type(self, row: Row, cell: str) -> str | None:
        key = self.block_types.get(cell.strip().casefold())
        if key is None:
            self.note(row, f"{cell} is not a block type of the project (Types…); not read")
        return key

    def interface_type(self, row: Row, cell: str) -> str | None:
        keys = {t.key.casefold(): t.key for t in self.before.types.interface_types}
        keys.update({t.name.casefold(): t.key for t in self.before.types.interface_types})
        key = keys.get(cell.strip().casefold())
        if key is None:
            self.note(row, f"{cell} is not an interface type of the project (Types…); not read")
        return key


def _end_cells(row: Row, end: str) -> tuple[str, str, str]:
    """The name, type and subsystem cells of the end `From` or `To` of a row."""
    return row.get(end), row.get(f"{end} type"), row.get(f"{end} subsystem")


def _block_cells(w: _Work, row: Row, name: str, kind: str, where: str) -> None:
    """Note what a row gives for the block `name`: its type and its subsystem path."""
    if not name:
        return
    try:
        block_name("name", name)
    except BlocksError as exc:
        w.note(row, f"{name}: {exc}")
        return
    w.listed.add(name)
    if kind:
        key = w.block_type(row, kind)
        if key is not None:
            w.props.add(name, "type", key, row.where)
        else:
            w.bad_types.add(name)
    w.props.add(name, "subsystem", _path(where), row.where)


def _interface_rows(w: _Work) -> list[Row]:
    """The rows of the sheet *Interfaces* that are interfaces (with a `To`), each id once."""
    out: list[Row] = []
    seen: dict[str, str] = {}
    for row in w.rows.sheets.get(INTERFACES, ()):
        iid, to = row.get("ID"), row.get("To")
        if iid:
            w.ids.add(iid)  # a row that is not read never removes its interface
        for end in ("From", "To"):
            name, kind, where = _end_cells(row, end)
            _block_cells(w, row, name, kind, where)
        if not to:
            if iid:
                w.note(row, f"{iid} has no To; not read")
            elif row.get("From") and "Requirements" in w.rows.heads.get(INTERFACES, ()):
                req = row.get("Requirements")  # a column the file lacks changes nothing (HF4-06)
                w.props.add(row.get("From"), "reqs", req, row.where)
            continue
        if not row.get("From"):
            w.note(row, "the row has a To but no From; not read")
            continue
        if iid in seen:
            w.note(row, f"{iid} is in the list twice (also {seen[iid]}); not read")
            continue
        if iid:
            seen[iid] = row.where
        out.append(row)
    for row in w.rows.sheets.get(BLOCK_FIELDS, ()):
        _block_cells(w, row, row.get("Block"), row.get("Type"), row.get("Subsystem"))
    return out


def _renames(w: _Work, rows: list[Row]) -> list[tuple[str, str]]:
    """The blocks renamed through rows that keep their `ID` (see the module text). The row is
    read as a pair of ends: the name beside the other block of the link is the new name, also
    when the row gives From and To the other way round (HF6-11)."""
    gone = [b.name for b in w.before.blocks if b.name not in w.listed]
    out: list[tuple[str, str]] = []
    for old in gone:
        new_names: set[str] = set()
        for row in rows:
            iface = w.before.interface(row.get("ID"))
            if iface is None or old not in iface.ends:
                continue
            other = iface.to_block if iface.from_block == old else iface.from_block
            ends = [row.get("From"), row.get("To")]
            if other in ends:  # the name beside the other block, either way round
                ends.remove(other)
                new_names.update(ends)
            else:  # both ends renamed: by place, as the row gives them
                new_names.add(row.get("From" if iface.from_block == old else "To"))
        if len(new_names) != 1:
            continue
        new = new_names.pop()
        if not new or new in w.before.names() or new in (n for _o, n in out):
            continue
        if w.folder is not None:
            from hds import project_rename

            try:
                plan = project_rename.plan_device(w.folder, old, new)
            except (OSError, ValueError):
                plan = None
            taken = {p for c in w.carried for p in c.writes}
            if plan is not None and not plan.empty and w.carry and not taken & set(plan.writes):
                w.carried.append(plan)  # the sidecars change with the step (HF6-11)
            elif plan is None or not plan.empty:
                files = ", ".join(plan.files) if plan is not None else "the sidecars"
                if plan is not None and not w.carry:
                    w.held.append((old, new, tuple(plan.files)))
                else:
                    w.note(
                        None,
                        f"{old} -> {new} is not renamed: {files} name {old} (mates_device); "
                        "rename it on the System tab or with blocks rename, which changes them "
                        "too",
                    )
                w.listed.add(old)  # it stays, with its interfaces
                w.listed.discard(new)
                w.props.given = {
                    k: v for k, v in w.props.given.items() if k[0] != new
                }  # the rows of the new name change nothing
                continue
        out.append((old, new))
    return out


def _subsystem(
    w: _Work, d: Diagram, path: tuple[str, ...], row_where: str
) -> tuple[Diagram, str | None]:
    """The diagram with the subsystems of `path` (added when the diagram has none of that name),
    and the innermost one (None: the top)."""
    parent: str | None = None
    for name in path:
        sub = d.subsystem(name)
        if sub is None:
            if d.block(name) is not None:
                w.note(None, f"{row_where}: {name} is a block, not a subsystem; not read")
                return d, None
            d = d.add_subsystem(Subsystem(name, parent))
        elif sub.parent != parent and name == path[-1]:
            where = " > ".join(d.path(name)) or "the top"
            w.note(
                None,
                f"{row_where}: the subsystem {name} is in {where}, not in "
                f"{' > '.join(path[:-1]) or 'the top'}; subsystems are moved on the System tab",
            )
        parent = name
    return d, parent


def _blocks(w: _Work, d: Diagram) -> tuple[Diagram, list[str]]:
    """The diagram with the new blocks and the changed types and subsystems."""
    added: list[str] = []
    for name in sorted(w.listed, key=_order(w)):
        b = d.block(name)
        if b is None and name in d.names():
            w.note(None, f"{name} is a subsystem of the diagram; a block of that name is not added")
            continue
        if b is None:
            types = [v for v, _w in w.props.given.get((name, "type"), [])]
            kinds = list(dict.fromkeys(str(t) for t in types))
            where = w.props.given.get((name, "type"), [("", "")])[0][1]
            if len(kinds) != 1 and not (not kinds and name in w.bad_types):
                why = "no row gives its type" if not kinds else f"the rows give {', '.join(kinds)}"
                w.note(None, f"{name} is not added: {why}")
            if len(kinds) != 1:
                continue
            given = w.props.given.get((name, "subsystem"), [])
            paths = list(dict.fromkeys(v for v, _w in given if v)) or [()]
            path = paths[0] if len(paths) == 1 else ()
            if len(paths) > 1:
                w.note(None, f"{name}: the rows give different subsystems; it goes to the top")
            d, sub = _subsystem(w, d, tuple(path), where)  # type: ignore[arg-type]
            twin = next((n for n in d.names() if _squash(n) == _squash(name)), None)
            if twin is not None:  # a case typo adds a near-twin block (HF4-17)
                w.checks.append(
                    f"{name} is added, but the diagram has {twin}: only the case or spaces "
                    f"differ. If it is the same unit, write {twin} in the file, or rename or "
                    "delete it on the System tab"
                )
            b = Block(name, kinds[0], (), sub)
            d = d.add_block(b)
            added.append(name)
        else:
            ok, kind = w.props.changed(name, "type", b.type, w.notes, f"{name} type")
            if ok:
                b = replace(b, type=str(kind))
            now = d.path(name) if b.subsystem is not None else ()
            given = w.props.given.get((name, "subsystem"), [])
            w.props.given[(name, "subsystem")] = [g for g in given if g[0]]  # empty: no change
            ok, path = w.props.changed(name, "subsystem", now, w.notes, f"{name} subsystem")
            if ok:
                d, sub = _subsystem(w, d, tuple(path), name)  # type: ignore[arg-type]
                b = replace(b, subsystem=sub)
        ok, reqs = w.props.changed(name, "reqs", ", ".join(b.reqs), w.notes, f"{name} requirements")
        if ok:
            try:
                b = replace(b, reqs=reqs_from_text(f"{name} requirements", str(reqs)))
            except BlocksError as exc:
                w.note(None, f"{exc}; not read")
        d = d.update_block(b)
    return d, added


def _squash(name: str) -> str:
    return "".join(name.split()).casefold()


def _order(w: _Work) -> Callable[[str], tuple[int, str]]:
    """Blocks in the order of the diagram, then the new ones in the order of the file."""
    known = {b.name: n for n, b in enumerate(w.before.blocks)}
    first: dict[str, int] = {}
    for rows in w.rows.sheets.values():
        for row in rows:
            for col in ("From", "To", "Block"):
                first.setdefault(row.get(col), len(first))
    return lambda n: (known.get(n, len(known) + first.get(n, 0)), n)


def _field_columns(
    w: _Work, sheet: str, kind: str, keys: Sequence[str]
) -> dict[str, list[FieldDef]]:
    """The field columns of a sheet: column head -> the fields of the types with that label
    (or a field that no type lists, which items of the diagram hold). A column that is neither
    a column of the list nor a field is reported."""
    types = w.before.types.block_types if kind == "block" else w.before.types.interface_types
    by_label: dict[str, list[FieldDef]] = {}
    for t in types:
        for f in t.fields:
            by_label.setdefault(f.label, []).append(f)
    for f in w.before.field_columns(kind):
        by_label.setdefault(f.label, []).append(f)
    out: dict[str, list[FieldDef]] = {}
    for head in w.rows.heads.get(sheet, ()):
        if not head or head in keys:
            continue
        if head in by_label:
            out[head] = by_label[head]
        else:
            w.note(
                None,
                f"{sheet}: the column {head} is neither a column of Export list nor a field of "
                "the project (Types…, Fields…); not read",
            )
    return out


def _fields_of(
    w: _Work, row: Row, item: Block | Interface, d: Diagram, columns: Mapping[str, list[FieldDef]]
) -> None:
    """Note what the field cells of a row give for `item` (a block or an interface)."""
    key = item.name if isinstance(item, Block) else f"#{item.id}"
    label = item.name if isinstance(item, Block) else item.id
    own = d.fields_of(item)
    for head, defs in columns.items():
        cell = row.get(head)
        f = next((x for x in own if x in defs), None)
        if f is None:
            free = next(
                (x for x in defs if not x.unit and any(k == x.name for k, _v in item.fields)), None
            )
            if free is None:
                if cell:
                    w.note(
                        row,
                        f"{head} is not a field of the type of {label}; not read",
                    )
                continue
            f = free
        try:
            value = _cell_value(cell, f)
        except AmbiguousNumber as exc:
            w.note(row, f"{head}: {exc}; not read")
            continue
        except ValueError:
            w.note(row, f"{head}: {cell} is not a number; not read")
            continue
        w.props.add(key, f"fields.{f.name}", value, row.where)


def _set_fields(w: _Work, item_key: str, label: str, fields: FieldValues) -> FieldValues:
    out = fields
    for (k, what), _given in list(w.props.given.items()):
        if k != item_key or not what.startswith("fields."):
            continue
        name = what.removeprefix("fields.")
        now = next((v for n, v in fields if n == name), None)
        ok, value = w.props.changed(item_key, what, now, w.notes, f"{label} {name}")
        if ok:
            out = with_field(out, name, value)  # type: ignore[arg-type]
    return out


def _new_interface(w: _Work, d: Diagram, row: Row) -> tuple[Diagram, Interface | None]:
    """The diagram with the interface of a row that the diagram does not have (None: the row
    cannot add one; the list says why)."""
    iid, kind_cell = row.get("ID"), row.get("Interface type")
    ends = [n if d.block(n) is not None else "" for n in (row.get("From"), row.get("To"))]
    if not all(ends):
        w.note(row, "a block of the row is not in the diagram; the interface is not added")
        return d, None
    if ends[0] == ends[1]:
        w.note(row, "an interface joins two different blocks; not added")
        return d, None
    if not kind_cell:
        w.note(row, "the row gives no Interface type; the interface is not added")
        return d, None
    kind = w.interface_type(row, kind_cell)
    if kind is None:
        return d, None
    if not iid:
        return d.add_interface(ends[0], ends[1], None, kind)
    try:
        new = Interface.read(0, {"id": iid, "from": ends[0], "to": ends[1], "type": kind})
    except BlocksError as exc:
        w.note(row, f"{iid}: {str(exc).removeprefix('interfaces[0].id: ')}; not added")
        return d, None
    return replace(d, interfaces=(*d.interfaces, new)), new


def _changed_interface(w: _Work, d: Diagram, row: Row, iface: Interface) -> Interface:
    """The ends and the type of a known interface as its row gives them."""
    label = iface.id
    got = []
    for end, now in (("From", iface.from_block), ("To", iface.to_block)):
        cell = row.get(end)
        if cell and cell != now and d.block(cell) is None:
            w.note(row, f"{label} {end}: {cell} is not in the diagram; it stays {now}")
            cell = now
        got.append(cell or now)
    if got[0] == got[1]:
        w.note(row, f"{label}: an interface joins two different blocks; its ends stay")
    elif (got[0], got[1]) != iface.ends:  # the bend points were for the old ends
        iface = replace(iface, from_block=got[0], to_block=got[1], route=())
    kind_cell = row.get("Interface type")
    if kind_cell and kind_cell != iface.type:
        kind = w.interface_type(row, kind_cell)
        if kind is not None:
            iface = replace(iface, type=kind)
    return iface


# the columns of Export list whose absence would otherwise clear a value of every interface
MISSING_MEANS = (
    ("Interface", "the interface names"),
    ("Requirements", "the requirement IDs of the interfaces"),
    ("Notes", "the notes of the interfaces"),
)


def _same_link(w: _Work, row: Row, heads: set[str]) -> Interface | None:
    """The interface of the diagram before the import that joins the blocks of a row without a
    known `ID` and has its name (when the file has the column `Interface`), if exactly one does
    and no other row names it by its `ID`."""
    ends = {row.get("From"), row.get("To")}
    name = row.get("Interface") or None
    found = [
        i
        for i in w.before.interfaces
        if set(i.ends) == ends
        and ("Interface" not in heads or i.name == name)
        and i.id not in w.row_iface.values()
    ]
    return found[0] if len(found) == 1 else None


def _interfaces(w: _Work, d: Diagram, rows: list[Row]) -> Diagram:
    """The diagram with the interfaces of the rows: changed ones and new ones."""
    columns = _field_columns(w, INTERFACES, "interface", LIST_COLUMNS)
    extra = (
        _field_columns(w, INTERFACE_FIELDS, "interface", INTERFACE_FIELD_KEYS)
        if INTERFACE_FIELDS in w.rows.sheets
        else {}
    )
    extra_rows = {r.get("ID"): r for r in w.rows.sheets.get(INTERFACE_FIELDS, ()) if r.get("ID")}
    heads = set(w.rows.heads.get(INTERFACES, ()))
    for col, what in MISSING_MEANS:
        if col not in heads:  # a deleted or renamed column clears nothing (HF4-06)
            w.note(None, f"{INTERFACES}: the file has no column {col}: {what} stay as they are")
    for row in rows:
        iid = row.get("ID")
        known = d.interface(iid) if iid else None
        if iid and known is None:  # IDs are compared without case (HF4-18)
            folded = [i for i in w.before.interfaces if i.id.casefold() == iid.casefold()]
            if len(folded) == 1 and d.interface(folded[0].id) is not None:
                known = d.interface(folded[0].id)
                w.ids.add(folded[0].id)
                w.note(row, f"{iid} is read as {folded[0].id} (IDs are compared without case)")
        if known is None:
            twin = _same_link(w, row, heads)
            if twin is not None:  # a cleared or retyped ID adds no second link (HF4-18)
                w.ids.add(twin.id)
                w.row_iface[row.number] = twin.id
                w.note(
                    row,
                    f"same as {twin.id} ({twin.from_block} - {twin.to_block}"
                    f"{': ' + twin.name if twin.name else ''}); not added (give it the ID "
                    f"{twin.id} to change {twin.id})",
                )
                continue
            d, iface = _new_interface(w, d, row)
            if iface is None:
                continue
        else:
            iface = _changed_interface(w, d, row, known)
        w.row_iface[row.number] = iface.id
        label = iface.id
        if "Interface" in heads:
            iface = replace(iface, name=row.get("Interface") or None)
        if "Notes" in heads:
            iface = replace(iface, notes=row.get("Notes") or None)
        if "Requirements" in heads:
            try:
                iface = replace(
                    iface,
                    reqs=reqs_from_text(
                        f"{row.where}: {label} requirements", row.get("Requirements")
                    ),
                )
            except BlocksError as exc:
                w.note(None, f"{exc}; not read")
        _fields_of(w, row, iface, d, columns)
        if iface.id in extra_rows:
            _fields_of(w, extra_rows[iface.id], iface, d, extra)
        iface = replace(iface, fields=_set_fields(w, f"#{iface.id}", label, iface.fields))
        d = d.update_interface(iface)
    return d


def _block_fields(w: _Work, d: Diagram) -> Diagram:
    columns = (
        _field_columns(w, BLOCK_FIELDS, "block", BLOCK_FIELD_KEYS)
        if BLOCK_FIELDS in w.rows.sheets
        else {}
    )
    for row in w.rows.sheets.get(BLOCK_FIELDS, ()):
        b = d.block(row.get("Block"))
        if b is not None:
            _fields_of(w, row, b, d, columns)
    for b in d.blocks:
        fields = _set_fields(w, b.name, b.name, b.fields)
        if fields != b.fields:
            d = d.update_block(replace(b, fields=fields))
    return d


def _harness_cells(w: _Work, before: Diagram, after: Diagram, rows: list[Row]) -> None:
    """Report a `Harness per model` cell that the person changed: it is worked out."""
    for row in rows:
        cell = row.get("Harness per model")
        old = before.interface(row.get("ID"))
        if not cell or (old is not None and cell == models_text(before, old)):
            continue
        # the interface that the row is after the import: by its ID, or the one it added or
        # matched (a row without an ID), so that an unchanged cell is no note (HF4-23)
        iid = w.row_iface.get(row.number) or row.get("ID")
        new = after.interface(iid) if iid else None
        if new is not None and cell == models_text(after, new):
            continue
        w.note(
            row,
            "Harness per model is worked out from the models of the two blocks, which the list "
            "does not hold; give the models on the System tab",
        )


def _place(before: Diagram, d: Diagram, added: Sequence[str]) -> Diagram:
    """New subsystems and blocks get a place when the diagram has a layout: next to what their
    frame holds (`free_place`), else in their frame, else in a free column right of the
    drawing. A frame grows round what it holds (`fit_frames`)."""
    if not before.has_layout():
        return d
    boxes = [x.box for x in d.items() if x.box is not None]
    column = [
        snap(max((b.x + b.width for b in boxes), default=0.0) + 2 * COPY_GAP),
        snap(min((b.y for b in boxes), default=0.0)),
    ]

    def spot(d: Diagram, name: str, parent: str | None, width: float, height: float) -> Box:
        mates = [x.box for x in d.children(parent) if x.box is not None and x.name != name]
        frame = d.subsystem(parent) if parent is not None else None
        if mates:
            return free_place(d, Box(mates[-1].x, mates[-1].y, width, height), parent)
        if frame is not None and frame.box is not None:
            return Box(frame.box.x + FRAME_PAD, frame.box.y + FRAME_HEAD, width, height)
        box = Box(column[0], column[1], width, height)
        column[1] = snap(column[1] + height + COPY_GAP)
        return box

    for s in d.subsystems:
        if s.box is None:
            box = spot(
                d, s.name, s.parent, BLOCK_W + 2 * FRAME_PAD, BLOCK_H + FRAME_HEAD + FRAME_PAD
            )
            d = fit_frames(d.with_boxes({s.name: box}))
    for name in added:
        b = d.block(name)
        if b is not None:
            w_, h = block_size(b, types=d.types)
            box = spot(d, name, b.subsystem, snap(max(w_, BLOCK_W) + 5), max(h, BLOCK_H))
            d = fit_frames(d.with_boxes({name: box}))
    return d


# the interfaces of `ids` that harnesses build, with those harnesses (`hds.block_verify.built_by`
# for the command line, the status of the System tab in the Workbench): the import names them
BuiltBy = Callable[[Diagram, Sequence[str]], Mapping[str, tuple[str, ...]]]


def plan_import(
    diagram: Diagram,
    rows: ListRows,
    folder: str | Path | None = None,
    remove: bool = False,
    built_by: BuiltBy | None = None,
    carry: bool = False,
) -> ListImport:
    """What importing `rows` into `diagram` changes (nothing is written). `folder` is the
    project folder, to hold back a rename that sidecars follow (or, with `carry`, to change
    those sidecars too: `ListImport.files`, written by the caller); `remove` removes the blocks
    and interfaces that the file does not list; `built_by` names the harnesses of a link that
    the import moves or removes (HF4-17)."""
    w = _Work(diagram, rows, None if folder is None else Path(folder), remove, carry=carry)
    if_rows = _interface_rows(w)
    renames = _renames(w, if_rows)
    d = diagram
    for old, new in renames:
        d = d.rename(old, new)
    d, added = _blocks(w, d)
    d = _interfaces(w, d, if_rows)
    d = _block_fields(w, d)
    kept: list[str] = []
    gone_blocks = [b.name for b in d.blocks if b.name not in w.listed]
    gone_ifs = [
        i.id
        for i in d.interfaces
        if i.id not in w.ids and i.id in {x.id for x in diagram.interfaces}
    ]
    if remove:
        for iid in gone_ifs:
            d = d.remove(iid)
        for name in gone_blocks:
            d = d.remove(name)
    else:
        kept = [*gone_blocks, *(i for i in gone_ifs if d.interface(i) is not None)]
    _harness_cells(w, diagram, d, if_rows)
    d = _place(diagram, d, added)
    base = diagram
    for old, new in renames:
        base = base.rename(old, new)
    changes = compare(".", "", base, d).items
    moved: list[str] = []
    swapped: list[str] = []
    for i in base.interfaces:
        now = d.interface(i.id)
        if now is None or set(now.ends) != set(i.ends):
            moved.append(i.id)  # a harness that builds it no longer matches
        elif now.ends != i.ends:
            swapped.append(i.id)  # the same two blocks the other way round
    built = dict(built_by(base, moved)) if moved and built_by is not None else {}
    return ListImport(
        rows.path,
        diagram,
        d,
        tuple(renames),
        changes,
        tuple(kept),
        tuple(w.notes),
        remove,
        tuple(added),
        tuple(built.items()),
        tuple(w.checks),
        tuple(swapped),
        tuple(w.held),
        _joined(w.carried),
    )


def _joined(plans: Sequence[Plan]) -> Plan | None:
    """The sidecar changes of the carried renames as one plan (they write different files)."""
    if not plans:
        return None
    from hds.project_rename import Plan

    out = Plan()
    for p in plans:
        out.changes += p.changes
        out.writes.update(p.writes)
        out.before.update(p.before)
        out.unreadable += p.unreadable
        out.kept += p.kept
    return out


def import_list(
    diagram: Diagram,
    path: str | Path,
    folder: str | Path | None = None,
    remove: bool = False,
    built_by: BuiltBy | None = None,
    carry: bool = False,
) -> ListImport:
    """`plan_import` of the list file `path` (`read_list`)."""
    return plan_import(diagram, read_list(path), folder, remove, built_by, carry)


__all__ = [
    "AmbiguousNumber",
    "BuiltBy",
    "ListImport",
    "ListImportError",
    "ListRows",
    "Row",
    "SUFFIXES",
    "import_list",
    "plan_import",
    "read_list",
]
