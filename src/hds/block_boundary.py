# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The links that cross the boundary of a subsystem of the block diagram (roadmap R170): the
interfaces between the team inside a subsystem and the teams outside it, the ICD that the two
agree on.

A link crosses the boundary of the subsystem `NAME` when one of its blocks is inside `NAME` (at
any depth: a block of a subsystem inside `NAME` is inside too) and the other is not. A link
between two blocks inside, or two blocks outside, does not cross it. The list reads the diagram
and, for the column *Built by*, the harnesses of the folder as `blocks verify` ties them; it
writes nothing into `system.blocks.yaml` or a harness (rule 1: a block diagram never writes wires
or pins).

`blocks list --boundary NAME` prints the list (text, JSON, or `.txt`, `.csv`, `.ods`, `.json`
with `--export`); Diagram > Export list… of the System tab, `blocks list --export FILE.ods` and
the project report add one sheet *Boundary NAME* per subsystem that a link crosses;
Highlight > Across the boundary of… and `blocks export --highlight boundary:NAME` light the same
links (`hds.block_highlight`)."""

from __future__ import annotations

import csv
import io
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from hds.block_outputs import field_cells, list_title, reqs_text
from hds.block_verify import Verification, built_text, verify
from hds.blocks import FILE_NAME, Diagram, Interface, fields_to_dict, value_text
from hds.connection_list import ProjectError, load_views
from hds.files import atomic_write, atomic_write_bytes
from hds.ods import Sheet, table_sheet, tables_ods

BOUNDARY_FORMAT = "hds-blocks-boundary"  # the `format` of the JSON list
BOUNDARY_VERSION = 1
FROM_INSIDE, TO_INSIDE = "from inside", "to inside"  # how the line is drawn
NOT_KNOWN = "not known"  # Built by while the harnesses cannot be checked
SHEET_PREFIX = "Boundary "
BOUNDARY_COLUMNS = (
    "ID",
    "Interface",
    "Interface type",
    "Inside block",
    "Inside at",
    "Outside block",
    "Outside at",
    "Drawn",
    "Lines",
    "Requirements",
    "Built by",
    "Notes",
)
BOUNDARY_WIDTHS = (18.0, 45.0, 22.0, 30.0, 40.0, 30.0, 40.0, 22.0, 35.0, 35.0, 50.0, 50.0)
FIELD_WIDTH = 30.0  # mm, a column of an own field of the interfaces (R48)
TOP = "top level"  # "Outside at" of a block in no subsystem
BOUNDARY_SUFFIXES = (".txt", ".csv", ".ods", ".json")


@dataclass(frozen=True)
class BoundaryLink:
    """One link across the boundary: the interface, its block inside and its block outside,
    and who builds it (`built_text`; `NOT_KNOWN` while the harnesses cannot be checked)."""

    interface: Interface
    inside: str
    outside: str
    built: str

    @property
    def drawn(self) -> str:
        """`FROM_INSIDE` when the line is drawn from the block inside (its `from`), else
        `TO_INSIDE` (a power link drawn from the PCDU outside into the payload)."""
        return FROM_INSIDE if self.interface.from_block == self.inside else TO_INSIDE


@dataclass(frozen=True)
class Boundary:
    """The links that cross the boundary of the subsystem `subsystem` of `diagram`, in the
    order of the file. `why`: why *Built by* is not known ("" when it is)."""

    diagram: Diagram
    subsystem: str
    links: tuple[BoundaryLink, ...]
    why: str = ""

    @property
    def inside(self) -> tuple[str, ...]:
        """The blocks inside the subsystem, at any depth, in the order of the file."""
        held = set(self.diagram.inside(self.subsystem))
        return tuple(b.name for b in self.diagram.blocks if b.name in held)

    def where(self, block: str) -> str:
        """Where `block` is: its subsystems, outermost first (`Flatsat table > Power`), or
        `TOP` for a block in no subsystem."""
        return " > ".join(self.diagram.path(block)) or TOP

    def columns(self) -> tuple[str, ...]:
        """`BOUNDARY_COLUMNS`, then one per own field of the interfaces (R48)."""
        return (*BOUNDARY_COLUMNS, *(f.label for f in self.diagram.field_columns("interface")))

    def rows(self) -> list[tuple[str, ...]]:
        d = self.diagram
        return [
            (
                b.interface.id,
                b.interface.name or "",
                b.interface.type,
                b.inside,
                self.where(b.inside),
                b.outside,
                self.where(b.outside),
                b.drawn,
                ", ".join(d.types.interface_lines(b.interface.type)),
                reqs_text(b.interface.reqs),
                b.built,
                b.interface.notes or "",
                *field_cells(d, b.interface, "interface"),
            )
            for b in self.links
        ]

    def summary(self) -> str:
        """One line: `Boundary of Payload (in Flatsat table): 2 of 16 links cross it; inside:
        CAMERA` (`top level` for a subsystem in no other)."""
        path = self.diagram.path(self.subsystem)
        where = f"in {' > '.join(path)}" if path else TOP
        n, total = len(self.links), len(self.diagram.interfaces)
        inside = ", ".join(self.inside) or "no block"
        verb = "crosses" if n == 1 else "cross"
        return (
            f"Boundary of {self.subsystem} ({where}): {n} of {total} links {verb} it; "
            f"inside: {inside}"
        )

    def text(self) -> str:
        """The list as text: the summary, then one line per link (`IF-5  CAMERA (inside) -
        PCDU (Flatsat table > Power): Camera power (power; drawn to inside; ...)`)."""
        out = [self.summary()]
        if self.why:
            out.append(f"Built by: {NOT_KNOWN} ({self.why})")
        if not self.links:
            out.append(f"No link crosses the boundary of {self.subsystem}.")
        units = {f.name: f.unit for f in self.diagram.field_columns("interface")}
        for b in self.links:
            i = b.interface
            parts = [i.type, f"drawn {b.drawn}"]
            lines = self.diagram.types.interface_lines(i.type)
            if lines:
                parts.append(f"lines {', '.join(lines)}")
            if i.reqs:
                parts.append(f"requirements {reqs_text(i.reqs)}")
            parts += [f"{k} {value_text(v, units.get(k, ''))}" for k, v in i.fields]
            parts.append(f"built by {b.built}")
            out.append(
                f"  {i.id}  {b.inside} (inside) - {b.outside} ({self.where(b.outside)}): "
                f"{i.name or '(no name)'} ({'; '.join(parts)})"
            )
        return "\n".join(out) + "\n"

    def csv(self) -> str:
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(self.columns())
        w.writerows(self.rows())
        return buf.getvalue()

    def sheet(self, title: str) -> Sheet:
        """The sheet *Boundary NAME* (`sheet_name`)."""
        cols = self.columns()
        widths = (*BOUNDARY_WIDTHS, *(FIELD_WIDTH,) * (len(cols) - len(BOUNDARY_COLUMNS)))
        return table_sheet(title, sheet_name(self.subsystem), cols, self.rows(), widths)

    def ods(self) -> bytes:
        title = f"{list_title(self.diagram)}: boundary of {self.subsystem}"
        return tables_ods(title, [self.sheet(title)])

    def data(self) -> dict[str, Any]:
        """The list as data for JSON (`BOUNDARY_FORMAT`; `docs/BLOCKS_FORMAT.md`)."""
        return {
            "format": BOUNDARY_FORMAT,
            "version": BOUNDARY_VERSION,
            "file": FILE_NAME,
            "subsystem": self.subsystem,
            "path": list(self.diagram.path(self.subsystem)),
            "inside": list(self.inside),
            "built_by_known": not self.why,
            "links": [
                {
                    "id": b.interface.id,
                    "name": b.interface.name,
                    "type": b.interface.type,
                    "inside": b.inside,
                    "inside_path": list(self.diagram.path(b.inside)),
                    "outside": b.outside,
                    "outside_path": list(self.diagram.path(b.outside)),
                    "drawn": b.drawn,
                    "lines": list(self.diagram.types.interface_lines(b.interface.type)),
                    "reqs": list(b.interface.reqs),
                    "fields": fields_to_dict(b.interface.fields),
                    "notes": b.interface.notes,
                    "built_by": None if self.why else b.built,
                }
                for b in self.links
            ],
        }

    def json(self) -> str:
        return json.dumps(self.data(), indent=2, ensure_ascii=False) + "\n"

    def write(self, path: str | Path) -> Path:
        """Write the list to `path`; its suffix (`.txt`, `.csv`, `.ods`, `.json`) chooses the
        format."""
        path = Path(path)
        suffix = path.suffix.lower()
        if suffix == ".ods":
            atomic_write_bytes(path, self.ods(), backup=False)
        elif suffix in (".txt", ".csv", ".json"):
            text = {".txt": self.text, ".csv": self.csv, ".json": self.json}[suffix]()
            atomic_write(path, text, backup=False)
        else:
            raise ValueError(
                f"{path.name}: give a file {', '.join(BOUNDARY_SUFFIXES)} for the list."
            )
        return path


def subsystem_key(word: str, subsystems: Sequence[str]) -> str | None:
    """The subsystem of `subsystems` that `word` names: its name, else its name in another case
    of letters; None for none."""
    if word in subsystems:
        return word
    folded = word.casefold()
    return next((s for s in subsystems if s.casefold() == folded), None)


def crossing(diagram: Diagram, subsystem: str) -> tuple[Interface, ...]:
    """The interfaces with one block inside the subsystem `subsystem` (at any depth) and the
    other outside it, in the order of the file; none for a name that is no subsystem."""
    if diagram.subsystem(subsystem) is None:
        return ()
    held = set(diagram.inside(subsystem))
    return tuple(i for i in diagram.interfaces if (i.from_block in held) != (i.to_block in held))


def boundary(
    diagram: Diagram, subsystem: str, verification: Verification | None = None, why: str = ""
) -> Boundary:
    """The boundary of `subsystem` (see the module); *Built by* from `verification` (the
    harnesses of the folder against `diagram`), or `NOT_KNOWN` without it (`why` says why).
    `subsystem` may differ from the name in the case of letters. Raises ValueError for a name
    that is no subsystem of `diagram`, with the subsystems."""
    subsystem = subsystem_key(subsystem.strip(), [s.name for s in diagram.subsystems]) or subsystem
    if diagram.subsystem(subsystem) is None:
        known = ", ".join(s.name for s in diagram.subsystems) or "none"
        raise ValueError(
            f"{subsystem}: {FILE_NAME} has no subsystem of that name (its subsystems: {known})."
        )
    if verification is None and not why:
        why = "the harnesses were not checked"
    held = set(diagram.inside(subsystem))
    links = []
    for i in crossing(diagram, subsystem):
        inside, outside = (
            (i.from_block, i.to_block) if i.from_block in held else (i.to_block, i.from_block)
        )
        built = NOT_KNOWN if verification is None else built_text(verification.planned_of(i.id))
        links.append(BoundaryLink(i, inside, outside, built))
    return Boundary(diagram, subsystem, tuple(links), "" if verification is not None else why)


def boundaries(
    diagram: Diagram, verification: Verification | None = None, why: str = ""
) -> list[Boundary]:
    """The boundary of each subsystem that a link crosses, in the order of the file."""
    return [
        boundary(diagram, s.name, verification, why)
        for s in diagram.subsystems
        if crossing(diagram, s.name)
    ]


def boundary_sheets(
    diagram: Diagram, verification: Verification | None = None, why: str = "", title: str = ""
) -> list[Sheet]:
    """One sheet *Boundary NAME* per subsystem that a link crosses (Export list…, `blocks list
    --export FILE.ods`, the project report); `title`: the title in the page header (default:
    the title of the list)."""
    head = title or list_title(diagram)
    return [b.sheet(head) for b in boundaries(diagram, verification, why)]


def folder_verification(folder: str | Path, diagram: Diagram) -> tuple[Verification | None, str]:
    """The harnesses of `folder` against `diagram`, for *Built by*: None and why not while the
    diagram has errors (`blocks check`) or a harness cannot be read. A folder without a
    harness gives a check with no harness (every link not built yet)."""
    errors = [p for p in diagram.check() if p.severity == "error"]
    if errors:
        return None, f"{FILE_NAME} has errors (blocks check)"
    root = Path(folder)
    try:
        views = load_views(root) if any(root.glob("*.yml")) else []
    except (ProjectError, OSError, ValueError) as exc:
        return None, f"a harness cannot be read: {exc}"
    return verify(diagram, views), ""


def folder_sheets(folder: str | Path, diagram: Diagram) -> tuple[list[Sheet], str]:
    """`boundary_sheets` with *Built by* from the harnesses of `folder`, and why it is not
    known ("" when it is)."""
    verification, why = folder_verification(folder, diagram)
    return boundary_sheets(diagram, verification, why), why


_SHEET_BAD = re.compile(r"[\[\]*?:/\\']+")


def sheet_name(subsystem: str) -> str:
    """The name of the sheet of the boundary of `subsystem`: `Boundary Payload` (the signs a
    spreadsheet does not take in a sheet name, `[ ] * ? : / \\ '`, read as `-`)."""
    return SHEET_PREFIX + (_SHEET_BAD.sub("-", subsystem).strip() or "-")


def boundary_summary(found: Sequence[Boundary]) -> str:
    """The line of the project report: `Flatsat table 5 links, Power 7 links, ...` ("no link
    crosses a subsystem" for none)."""
    if not found:
        return "no link crosses the boundary of a subsystem"
    return ", ".join(
        f"{b.subsystem} {len(b.links)} link{'' if len(b.links) == 1 else 's'}" for b in found
    )


__all__ = [
    "BOUNDARY_COLUMNS",
    "BOUNDARY_FORMAT",
    "FROM_INSIDE",
    "NOT_KNOWN",
    "SHEET_PREFIX",
    "TO_INSIDE",
    "Boundary",
    "BoundaryLink",
    "boundaries",
    "boundary",
    "boundary_sheets",
    "boundary_summary",
    "crossing",
    "folder_sheets",
    "folder_verification",
    "sheet_name",
    "subsystem_key",
]
