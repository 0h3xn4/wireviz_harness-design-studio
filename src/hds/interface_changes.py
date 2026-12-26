# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The interface changes of a folder of harnesses since a Git revision (`wires --project DIR
--since REV`, R19), for change requests.

The folder is read twice through `hds.interfaces`: as it is now, and as it was at the revision
(a tag such as `v1.0`, a branch or a commit), through the local `git show` of `hds.git_show`
(the same path as `diff --rev`). Then both levels of R16 are compared:

- **Interfaces**, the view of a systems engineer: a row (device pair and interface name) that
  is new is *added*, one that went away is *removed*, and one whose box connectors, harnesses
  or count differ is *changed* ("RS422 data between the OBC and the payload moved from W003.yml
  to W005.yml").
- **Box pins**, the view of AIT, grouped by device: a box pin (device, box connector, pin) that a
  wire now reaches is *added*, one that no wire reaches any more is *removed*, and one whose
  signal, pin data, interface data, harness, connector, wires or far ends differ is *changed*,
  field by field.

A renamed interface is one removed and one added row: the name is all that ties the two
revisions together, and nothing is guessed (rule 5). Everything here reads; nothing is written
next to the harnesses, and Git is only asked for the files of the revision."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from hds.adapter import HarnessView, snapshot
from hds.connection_list import ProjectError, load_views
from hds.files import atomic_write, atomic_write_bytes, same_text
from hds.git_show import git_folder
from hds.interfaces import (
    DEVICE_COLUMNS,
    INTERFACE_COLUMNS,
    INTERFACE_WIDTHS,
    DevicePin,
    InterfaceRow,
    Interfaces,
    interfaces_of,
)
from hds.meta import meta_path_for
from hds.ods import TO_FILL, table_sheet, tables_ods
from hds.pin_rows import natural_key

ADDED, REMOVED, CHANGED = "added", "removed", "changed"
SUFFIXES = (".ods", ".txt")
INTERFACE_CHANGE_COLUMNS = ("Change", *INTERFACE_COLUMNS, "What changed")
INTERFACE_CHANGE_WIDTHS: tuple[float, ...] = (20.0, *INTERFACE_WIDTHS, 80.0)  # mm, in the .ods
PIN_CHANGE_COLUMNS = ("Change", "Device", "Box connector", "Pin", "What", "Before", "After")
PIN_CHANGE_WIDTHS: tuple[float, ...] = (20.0, 30.0, 22.0, 12.0, 26.0, 70.0, 70.0)
PIN_FIELDS = DEVICE_COLUMNS[3:]  # Signal ... Far end: what a box pin carries and where it goes
_INTERFACE_FIELDS: tuple[tuple[str, int], ...] = (
    ("Connectors of A", 1),
    ("Connectors of B", 3),
    ("Harnesses", 5),
    ("Count", 6),
)  # the fields of an interface row that can change, and their cell


@dataclass(frozen=True)
class InterfaceChange:
    """One interface row (device pair and interface name) that was added, removed or changed.
    `row` is the row of now (the row of the revision for a removed one); `fields` are the
    (what, before, after) of a changed row."""

    change: str
    row: InterfaceRow
    fields: tuple[tuple[str, str, str], ...] = ()

    def cells(self) -> tuple[str, ...]:
        what = "; ".join(f"{w}: {b} -> {a}" for w, b, a in self.fields)
        return (self.change, *self.row.cells(), what)

    def text(self) -> str:
        c = self.row.cells()
        line = f"{self.change}: {c[0]} {c[1]} - {c[2]} {c[3]}: {c[4]}"
        if self.change != CHANGED:
            return f"{line} ({c[5]})"
        return "\n".join([line, *(f"    {w}: {b} -> {a}" for w, b, a in self.fields)])


@dataclass(frozen=True)
class PinChange:
    """One box pin (device, box connector, pin) that a wire now reaches (added), no longer
    reaches (removed), or whose data changed. `fields` are (what, before, after): every given
    value of an added or removed pin, the values that differ of a changed one."""

    change: str
    device: str
    box_connector: str  # "" when the sidecar names none
    pin: str
    fields: tuple[tuple[str, str, str], ...]

    @property
    def where(self) -> str:
        return f"{self.box_connector or TO_FILL}:{self.pin}"

    def rows(self) -> list[tuple[str, ...]]:
        """The rows of the sheet *Pin changes*: one for each field."""
        head = (self.change, self.device, self.box_connector or TO_FILL, self.pin)
        return [(*head, w, b, a) for w, b, a in self.fields]

    def text(self) -> str:
        if self.change == CHANGED:
            lines = [f"{self.change}: {self.where}"]
            lines += [f"      {w}: {b} -> {a}" for w, b, a in self.fields]
            return "\n".join(lines)
        given = "; ".join(f"{w.lower()} {a or b}" for w, b, a in self.fields)
        return f"{self.change}: {self.where}: {given}"


@dataclass(frozen=True)
class InterfaceChanges:
    """The interface changes of a folder since a Git revision, at both levels."""

    folder: Path
    rev: str
    harnesses_added: tuple[str, ...]
    harnesses_removed: tuple[str, ...]
    interfaces: tuple[InterfaceChange, ...]
    pins: tuple[PinChange, ...]
    note: str | None = None  # why the revision side is empty, when it is

    @property
    def changed(self) -> bool:
        return bool(self.interfaces or self.pins or self.harnesses_added or self.harnesses_removed)

    @staticmethod
    def _counts(changes: Sequence[InterfaceChange | PinChange]) -> str:
        return ", ".join(
            f"{sum(1 for c in changes if c.change == k)} {k}" for k in (ADDED, REMOVED, CHANGED)
        )

    def text(self) -> str:
        name = self.folder.resolve().name
        lines = [f"Interface changes in {name} since {self.rev}"]
        if self.note:
            lines.append(self.note)
        if not self.changed:
            lines.append(f"No interface or box pin changed since {self.rev}.")
            return "\n".join(lines) + "\n"
        parts = [f"added {', '.join(self.harnesses_added)}"] if self.harnesses_added else []
        if self.harnesses_removed:
            parts.append(f"removed {', '.join(self.harnesses_removed)}")
        if parts:
            lines.append(f"Harnesses: {'; '.join(parts)}")
        lines.append(f"Interfaces: {self._counts(self.interfaces)}")
        lines += [f"  {c.text()}" for c in self.interfaces]
        lines.append(f"Box pins: {self._counts(self.pins)}")
        device = None
        for p in self.pins:
            if p.device != device:
                device = p.device
                lines.append(f"  {device}")
            lines.append(f"    {p.text()}")
        return "\n".join(lines) + "\n"

    def ods(self) -> bytes:
        """The `.ods` bytes: the sheets *Interface changes* and *Pin changes* (one row for each
        changed field of a box pin). The same changes always give the same bytes."""
        title = f"Interface changes in {self.folder.resolve().name} since {self.rev}"
        interfaces = [c.cells() for c in self.interfaces]
        pins = [r for p in self.pins for r in p.rows()]
        return tables_ods(
            title,
            (
                table_sheet(
                    title,
                    "Interface changes",
                    INTERFACE_CHANGE_COLUMNS,
                    interfaces,
                    INTERFACE_CHANGE_WIDTHS,
                ),
                table_sheet(title, "Pin changes", PIN_CHANGE_COLUMNS, pins, PIN_CHANGE_WIDTHS),
            ),
        )


# ---- reading the revision -----------------------------------------------------------------------
def revision_views(
    folder: str | Path,
    rev: str,
    unreadable: dict[str, str] | None = None,
    now: Mapping[str, HarnessView] | None = None,
) -> list[tuple[str, HarnessView]]:
    """Each `.yml` file of `folder` (not of its subfolders) as it was at Git revision `rev`, by
    file name, with its sidecar of that revision; empty when the folder or its `.yml` files did
    not exist then. A harness of the revision that cannot be read is a `ProjectError`, or, when
    `unreadable` is given, goes into it (file name -> why) and the others are read (the project
    diff, CHKG-09); a folder outside a repository, a missing Git or a wrong revision is a
    `GitError` (from `hds.git_show`). The files of the revision are read with one call of Git
    (`git_folder`); `now`: the views of the folder now (the project diff), the same object is
    given for a harness whose `.yml` and sidecar hold the same text then and now, which is not
    read again (PERF-02)."""
    from hds.diff import revision_meta_path, revision_view  # the reader of `diff --rev`

    root = Path(folder)
    if not root.is_dir():
        raise ProjectError(f"There is no folder {root}.")
    files = git_folder(rev, root, (".yml", ".meta.yaml"))
    if files is None:
        return []
    out: list[tuple[str, HarnessView]] = []
    for name in sorted(n for n in files if n.endswith(".yml")):
        path = f"./{name}"
        try:
            text, meta = files[name], files.get(revision_meta_path(path)[2:])
            if text is None:
                raise FileNotFoundError(f"The revision {rev} has no file {path}.")
            view = (now or {}).get(name)
            if view is None or not _same_files(root / name, text, meta):
                meta_text = None if meta is None else meta.decode("utf-8")
                view = snapshot(revision_view(rev, path, text.decode("utf-8"), meta_text, root))
        except (OSError, ValueError) as exc:
            if unreadable is not None:
                unreadable[name] = " ".join(str(exc).split())
                continue
            raise ProjectError(
                f"{rev}:{name}: {exc} No changes were listed: the revision cannot be compared."
            ) from exc
        out.append((name, view))
    return out


def _same_files(yml: Path, text: bytes, meta: bytes | None) -> bool:
    """True when the harness `yml` and its sidecar hold the texts `text` and `meta` (None: no
    sidecar) of a revision now, also with `\\r\\n` line ends (`hds.files.same_text`)."""
    side = meta_path_for(yml)
    try:
        return same_text(yml.read_bytes(), text) and same_text(
            side.read_bytes() if side.is_file() else None, meta
        )
    except OSError:
        return False


# ---- comparing ----------------------------------------------------------------------------------
def _interface_key(r: InterfaceRow) -> tuple[str, str | None, str | None]:
    return (r.device_a, r.device_b, r.interface)


def interface_changes(
    old: Sequence[InterfaceRow], new: Sequence[InterfaceRow]
) -> list[InterfaceChange]:
    """The interface rows added, removed and changed from `old` to `new`, in the order of the
    table (device A, device B, interface)."""
    before = {_interface_key(r): r for r in old}
    after = {_interface_key(r): r for r in new}
    out: list[InterfaceChange] = []
    for key, row in after.items():
        was = before.get(key)
        if was is None:
            out.append(InterfaceChange(ADDED, row))
            continue
        b, a = was.cells(), row.cells()
        fields = tuple((w, b[i], a[i]) for w, i in _INTERFACE_FIELDS if b[i] != a[i])
        if fields:
            out.append(InterfaceChange(CHANGED, row, fields))
    out += [InterfaceChange(REMOVED, r) for k, r in before.items() if k not in after]
    out.sort(
        key=lambda c: (
            natural_key(c.row.device_a),
            c.row.device_b is None,
            natural_key(c.row.device_b or ""),
            natural_key(c.row.interface or ""),
        )
    )
    return out


def _pin_values(rows: Sequence[DevicePin]) -> dict[str, str]:
    """The fields of one box pin; the values of several rows (two harnesses, or a claim) are
    joined with `; ` in the order of the table."""
    cells = [r.cells()[3:] for r in rows]
    return {f: "; ".join(c[i] for c in cells) for i, f in enumerate(PIN_FIELDS)}


def _given(rows: Sequence[DevicePin]) -> list[tuple[str, str]]:
    """The fields of a box pin that have a value (not empty, not `to fill in`)."""
    return [(w, v) for w, v in _pin_values(rows).items() if v and v != TO_FILL]


def _by_pin(pins: Sequence[DevicePin]) -> dict[tuple[str, str, str], list[DevicePin]]:
    out: dict[tuple[str, str, str], list[DevicePin]] = {}
    for p in pins:
        out.setdefault((p.device, p.box_connector or "", p.pin), []).append(p)
    return out


def pin_changes(old: Sequence[DevicePin], new: Sequence[DevicePin]) -> list[PinChange]:
    """The box pins added, removed and changed from `old` to `new`, sorted by device, box
    connector and pin."""
    before, after = _by_pin(old), _by_pin(new)
    out: list[PinChange] = []
    for key in {**before, **after}:
        if key not in before:
            given = _given(after[key])
            out.append(PinChange(ADDED, *key, tuple((w, "", v) for w, v in given)))
        elif key not in after:
            given = _given(before[key])
            out.append(PinChange(REMOVED, *key, tuple((w, v, "") for w, v in given)))
        else:
            b, a = _pin_values(before[key]), _pin_values(after[key])
            fields = tuple((w, b[w], a[w]) for w in PIN_FIELDS if b[w] != a[w])
            if fields:
                out.append(PinChange(CHANGED, *key, fields))
    out.sort(
        key=lambda c: (natural_key(c.device), natural_key(c.box_connector), natural_key(c.pin))
    )
    return out


def compare(
    folder: str | Path, rev: str, old: Interfaces, new: Interfaces, note: str | None = None
) -> InterfaceChanges:
    """The changes from `old` (the folder at `rev`) to `new` (the folder now)."""
    was, now = old.connections.harnesses, new.connections.harnesses
    return InterfaceChanges(
        Path(folder),
        rev,
        tuple(h for h in now if h not in was),
        tuple(h for h in was if h not in now),
        tuple(interface_changes(old.interfaces, new.interfaces)),
        tuple(pin_changes(old.pins, new.pins)),
        note,
    )


def read_changes(folder: str | Path, rev: str) -> InterfaceChanges:
    """The interface changes of the `.yml` files of `folder` since Git revision `rev` (see the
    module). Reads only. `ProjectError` when the folder or a harness of either side cannot be
    read, `GitError` when Git cannot give the revision."""
    new = interfaces_of(folder, load_views(folder))
    views = revision_views(folder, rev)
    note = None
    if not views:
        note = f"{rev} has no .yml file in this folder: every interface is added."
    return compare(folder, rev, interfaces_of(folder, views), new, note)


def write_changes(result: InterfaceChanges, path: str | Path) -> Path:
    """Write the changes to `path`: `.ods` (the sheets *Interface changes* and *Pin changes*)
    or `.txt` (the text that the command prints)."""
    p = Path(path)
    if p.suffix.lower() not in SUFFIXES:
        raise ProjectError(f"{p.name}: write the changes to a .ods or .txt file.")
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.suffix.lower() == ".ods":
        atomic_write_bytes(p, result.ods(), backup=False)
    else:
        atomic_write(p, result.text(), backup=False)
    return p


__all__ = [
    "ADDED",
    "CHANGED",
    "INTERFACE_CHANGE_COLUMNS",
    "PIN_CHANGE_COLUMNS",
    "REMOVED",
    "InterfaceChange",
    "InterfaceChanges",
    "PinChange",
    "compare",
    "interface_changes",
    "pin_changes",
    "read_changes",
    "revision_views",
    "write_changes",
]
