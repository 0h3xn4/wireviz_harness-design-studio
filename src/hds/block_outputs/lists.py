# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The list of the blocks and interfaces of the block diagram as text, `.csv`, `.ods` or JSON,
with the sheets of the own fields and their sums (R48, R60)."""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from hds.blocks import (
    FILE_NAME,
    Block,
    Diagram,
    FieldSum,
    Interface,
    Subsystem,
    fields_to_dict,
    value_text,
)
from hds.files import atomic_write, atomic_write_bytes
from hds.ods import Sheet, table_sheet, tables_ods

LIST_SUFFIXES = (".txt", ".csv", ".ods", ".json")
LIST_FORMAT = "hds-blocks-list"  # the `format` of the JSON list
LIST_VERSION = 1


# ---- the list -----------------------------------------------------------------------------------
LIST_COLUMNS = (
    "ID",
    "From",
    "From type",
    "From subsystem",
    "To",
    "To type",
    "To subsystem",
    "Interface",
    "Interface type",
    "Harness per model",
    "Requirements",
    "Notes",
)
# mm, in the .ods
LIST_WIDTHS = (18.0, 40.0, 20.0, 40.0, 40.0, 20.0, 40.0, 50.0, 22.0, 30.0, 40.0, 60.0)
ANY_MODEL = "one, of any kind"  # a link to an EGSE, GSE or facility block


def _where(diagram: Diagram, name: str) -> str:
    return " > ".join(diagram.path(name))


def _type_of(diagram: Diagram, name: str) -> str:
    b = diagram.block(name)
    return diagram.types.block_type(b.type).name if b is not None else ""


def models_text(diagram: Diagram, interface: Interface) -> str:
    """The harnesses that the interface needs: one per model, or one of any kind."""
    need = diagram.needed_models(interface)
    if need is None:
        return ANY_MODEL
    return ", ".join(need) if need else "none: no model in common"


def reqs_text(reqs: Sequence[str]) -> str:
    """The requirement IDs of a block or an interface as one cell: `REQ-1, REQ-2`."""
    return ", ".join(reqs)


FIELD_WIDTH = 30.0  # mm, a column of an own field in the .ods (R48)
BLOCK_FIELD_HEAD = ("Block", "Type", "Subsystem")
SUM_HEAD = ("Subsystem",)
WHOLE = "whole diagram"  # the row of the sums over every block


def list_columns(diagram: Diagram) -> tuple[str, ...]:
    """The columns of the list: `LIST_COLUMNS`, then one per own field of the interfaces (R48:
    `Data rate [Mbit/s]`), so that a diagram without fields keeps the columns it had."""
    return (*LIST_COLUMNS, *(f.label for f in diagram.field_columns("interface")))


def field_cells(diagram: Diagram, item: Block | Interface, kind: str) -> tuple[str, ...]:
    """The cells of the own fields of `item` under the columns of `kind` (`field_columns`)."""
    return tuple(
        value_text(diagram.column_value(item, c), c.unit) for c in diagram.field_columns(kind)
    )


def block_field_columns(diagram: Diagram) -> tuple[str, ...]:
    return (*BLOCK_FIELD_HEAD, *(f.label for f in diagram.field_columns("block")))


def block_field_rows(diagram: Diagram) -> list[tuple[str, ...]]:
    """One row per block (in the order of the file): its name, type, subsystem path and the
    values of its own fields ("" for no value)."""
    return [
        (
            b.name,
            diagram.types.block_type(b.type).name,
            _where(diagram, b.name),
            *field_cells(diagram, b, "block"),
        )
        for b in diagram.blocks
    ]


def sum_columns(diagram: Diagram) -> tuple[str, ...]:
    return (*SUM_HEAD, *(s.label for s in diagram.field_sums()))


def sum_rows(diagram: Diagram) -> list[tuple[str, ...]]:
    """The sums of the number fields with `sum: true`: one row per subsystem (its path, in the
    order of the file), then the whole diagram. Empty when no type adds a field up."""
    heads = diagram.field_sums()
    if not heads:
        return []

    def row(name: str, subsystem: str | None) -> tuple[str, ...]:
        got = {(s.name, s.unit): s.text for s in diagram.field_sums(subsystem)}
        return (name, *(got.get((h.name, h.unit), "") for h in heads))

    rows = [row(" > ".join((*diagram.path(s.name), s.name)), s.name) for s in diagram.subsystems]
    return [*rows, row(WHOLE, None)]


def sums_text(diagram: Diagram, subsystem: str | None) -> str:
    """The sums of a subsystem in one line: `Power at least 25 W; Mass 3.2 kg` ("" for none)."""
    return "; ".join(f"{s.name} {s.text}" for s in diagram.field_sums(subsystem))


def link_sum_text(s: FieldSum, block: str = "") -> str:
    """One sum over the links of a block (R60): `at least 30.7 W over 5 links`, with the
    direction the links are drawn in first when `block` is given (HF4-11): `from PCDU at least
    30.7 W over 5 links`."""
    text = f"{s.text} over {_count(s.count, 'link')}"
    return f"{s.direction} {block} {text}" if block and s.direction else text


def _link_sums_by_field(diagram: Diagram, block: str) -> dict[tuple[str, str], str]:
    """(field name, unit) -> the sums over the links of `block` in one text, the links drawn
    from it and those drawn to it: `from PCDU 30.7 W over 5 links; to PCDU 100 W over 2 links`."""
    out: dict[tuple[str, str], list[str]] = {}
    for s in diagram.link_sums(block):
        out.setdefault((s.name, s.unit), []).append(link_sum_text(s, block))
    return {k: "; ".join(v) for k, v in out.items()}


def link_sums_lines(diagram: Diagram, block: str) -> list[str]:
    """The sums over the links of `block`, one line per field, split by the drawn direction:
    `Power: from PCDU 30.7 W over 5 links; to PCDU 100 W over 2 links` (none when no interface
    type of its links adds a field up)."""
    names = {(s.name, s.unit): s.name for s in diagram.link_sums(block)}
    return [f"{names[k]}: {text}" for k, text in _link_sums_by_field(diagram, block).items()]


def link_sum_heads(diagram: Diagram) -> list[tuple[str, str]]:
    """The fields added up over the links of the blocks (name, unit), each once, in the order
    in which the blocks of the file first have them."""
    return list(
        dict.fromkeys((s.name, s.unit) for b in diagram.blocks for s in diagram.link_sums(b.name))
    )


def link_sum_columns(diagram: Diagram) -> tuple[str, ...]:
    labels = (f"{n} [{u}]" if u else n for n, u in link_sum_heads(diagram))
    return (*BLOCK_FIELD_HEAD, *labels)


def link_sum_rows(diagram: Diagram) -> list[tuple[str, ...]]:
    """The sheet *Link sums* (R60): one row per block that has a link with a field added up
    (in the order of the file): its name, type, subsystem path, then per field the sums over its
    links by the drawn direction (`from PCDU 30.7 W over 5 links; to PCDU 100 W over 2 links`,
    "" when none of its links has the field; HF4-11)."""
    heads = link_sum_heads(diagram)
    rows: list[tuple[str, ...]] = []
    for b in diagram.blocks:
        got = _link_sums_by_field(diagram, b.name)
        if got:
            rows.append(
                (
                    b.name,
                    diagram.types.block_type(b.type).name,
                    _where(diagram, b.name),
                    *(got.get(h, "") for h in heads),
                )
            )
    return rows


def _fields_line(diagram: Diagram, item: Block | Interface) -> str:
    """The own fields of an item in a line of the text list: `Power 12.5 W, Part number OBC-1`."""
    units = {f.name: f.unit for f in diagram.fields_of(item)}
    return ", ".join(f"{k} {value_text(v, units.get(k, ''))}" for k, v in item.fields)


def field_sheets(diagram: Diagram, title: str) -> list[Sheet]:
    """The sheets of the own fields (R48): *Block fields*, *Interface fields*, *Field sums* and
    *Link sums* (R60), each only when the diagram has such a column. The list and the project
    report write them."""
    out: list[Sheet] = []
    if diagram.field_columns("block"):
        head = block_field_columns(diagram)
        widths = (40.0, 25.0, 40.0, *(FIELD_WIDTH,) * (len(head) - 3))
        out.append(table_sheet(title, "Block fields", head, block_field_rows(diagram), widths))
    if diagram.field_columns("interface"):
        cols = diagram.field_columns("interface")
        head = ("ID", "From", "To", "Interface", "Interface type", *(f.label for f in cols))
        rows = [
            (i.id, i.from_block, i.to_block, i.name or "", i.type,
             *field_cells(diagram, i, "interface"))
            for i in diagram.interfaces
        ]  # fmt: skip
        widths = (18.0, 35.0, 35.0, 45.0, 22.0, *(FIELD_WIDTH,) * len(cols))
        out.append(table_sheet(title, "Interface fields", head, rows, widths))
    if diagram.field_sums():
        head = sum_columns(diagram)
        widths = (50.0, *(FIELD_WIDTH + 10,) * (len(head) - 1))
        out.append(table_sheet(title, "Field sums", head, sum_rows(diagram), widths))
    links = link_sum_rows(diagram)
    if links:
        head = link_sum_columns(diagram)
        widths = (40.0, 25.0, 40.0, *(FIELD_WIDTH + 20,) * (len(head) - 3))
        out.append(table_sheet(title, "Link sums", head, links, widths))
    return out


def list_rows(diagram: Diagram) -> list[tuple[str, ...]]:
    """One row per interface (in the order of the file), then one row per block that has no
    interface (with only its From cells and its requirement IDs). The column Requirements of an
    interface row holds the IDs of the interface; those of a block are in the text and the JSON
    list. The columns of the own fields of the interfaces follow (`list_columns`)."""
    rows: list[tuple[str, ...]] = []
    n_fields = len(diagram.field_columns("interface"))
    for i in diagram.interfaces:
        rows.append(
            (
                i.id,
                i.from_block,
                _type_of(diagram, i.from_block),
                _where(diagram, i.from_block),
                i.to_block,
                _type_of(diagram, i.to_block),
                _where(diagram, i.to_block),
                i.name or "",
                i.type,
                models_text(diagram, i),
                reqs_text(i.reqs),
                i.notes or "",
                *field_cells(diagram, i, "interface"),
            )
        )
    for b in diagram.blocks:
        if not diagram.interfaces_of(b.name):
            rows.append(
                (
                    "",
                    b.name,
                    diagram.types.block_type(b.type).name,
                    _where(diagram, b.name),
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    reqs_text(b.reqs),
                    "",
                    *("",) * n_fields,
                )
            )
    return rows


def _count(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def list_text(diagram: Diagram) -> str:
    """The blocks as an outline (with their type, models and interfaces), then the interfaces."""
    out: list[str] = []
    if diagram.title:
        out += [diagram.title, ""]
    out.append(f"Blocks ({len(diagram.blocks)}) and subsystems ({len(diagram.subsystems)}):")
    for depth, item in diagram.walk():
        pad = "  " * (depth + 1)
        if isinstance(item, Subsystem):
            sums = sums_text(diagram, item.name)
            out.append(f"{pad}[{item.name}]" + (f" ({sums})" if sums else ""))
            continue
        parts = [diagram.types.block_type(item.type).name]
        if diagram.has_models(item):
            parts.append(", ".join(item.models) if item.models else "models: to fill in")
        if item.library:
            parts.append(f"library {item.library}")
        if item.reqs:
            parts.append(f"requirements {reqs_text(item.reqs)}")
        if item.fields:
            parts.append(_fields_line(diagram, item))
        link_sums = link_sums_lines(diagram, item.name)
        if link_sums:
            parts.append(f"link sums {', '.join(link_sums)}")
        n_if, n_partners = len(diagram.interfaces_of(item.name)), len(diagram.partners(item.name))
        parts.append(f"{_count(n_if, 'interface')}, {_count(n_partners, 'partner')}")
        out.append(f"{pad}{item.name} ({'; '.join(parts)})")
    out += ["", f"Interfaces ({len(diagram.interfaces)}):"]
    for i in diagram.interfaces:
        name = i.name or "(no name)"
        reqs = f"; requirements {reqs_text(i.reqs)}" if i.reqs else ""
        fields = f"; {_fields_line(diagram, i)}" if i.fields else ""
        out.append(
            f"  {i.id}  {i.from_block} - {i.to_block}: {name} ({i.type}; harness per model: "
            f"{models_text(diagram, i)}{reqs}{fields})"
        )
    sums = sums_text(diagram, None)
    if sums:
        out += ["", f"Sums of the {WHOLE}: {sums}"]
    return "\n".join(out) + "\n"


def list_csv(diagram: Diagram) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(list_columns(diagram))
    w.writerows(list_rows(diagram))
    return buf.getvalue()


def list_title(diagram: Diagram) -> str:
    """The title of the list in the page header of its sheets: `Flatsat: interfaces`."""
    return f"{diagram.title or 'Block diagram'}: interfaces"


def list_ods(diagram: Diagram, more: Sequence[Sheet] = ()) -> bytes:
    """The list as `.ods`: the sheet *Interfaces*, then the sheets of the own fields
    (`field_sheets`) when the diagram has some, then `more` (the sheets *Boundary NAME* of
    `hds.block_boundary`, R170, which read the harnesses)."""
    title = list_title(diagram)
    cols = list_columns(diagram)
    widths = (*LIST_WIDTHS, *(FIELD_WIDTH,) * (len(cols) - len(LIST_COLUMNS)))
    first = table_sheet(title, "Interfaces", cols, list_rows(diagram), widths)
    return tables_ods(title, [first, *field_sheets(diagram, title), *more])


def list_data(diagram: Diagram) -> dict[str, Any]:
    """The list as data for JSON (`LIST_FORMAT`; `docs/BLOCKS_FORMAT.md`)."""
    return {
        "format": LIST_FORMAT,
        "version": LIST_VERSION,
        "file": FILE_NAME,
        "title": diagram.title,
        "subsystems": [
            {
                "name": s.name,
                "parent": s.parent,
                "path": list(diagram.path(s.name)),
                "notes": s.notes,
                "sums": [x.to_dict() for x in diagram.field_sums(s.name)],
            }
            for s in diagram.subsystems
        ],
        "blocks": [
            {
                "name": b.name,
                "type": b.type,
                "models": list(b.models),
                "subsystem": b.subsystem,
                "path": list(diagram.path(b.name)),
                "library": b.library,
                "reqs": list(b.reqs),
                "fields": fields_to_dict(b.fields),
                "notes": b.notes,
                "interfaces": [i.id for i in diagram.interfaces_of(b.name)],
                "partners": list(diagram.partners(b.name)),
                "link_sums": [
                    {**x.to_dict(), "links": x.count, "direction": x.direction}
                    for x in diagram.link_sums(b.name)
                ],
            }
            for b in diagram.blocks
        ],
        "interfaces": [
            {
                "id": i.id,
                "from": i.from_block,
                "to": i.to_block,
                "name": i.name,
                "type": i.type,
                "reqs": list(i.reqs),
                "fields": fields_to_dict(i.fields),
                "notes": i.notes,
                "models": None if (m := diagram.needed_models(i)) is None else list(m),
            }
            for i in diagram.interfaces
        ],
        "fields": {
            kind: [f.to_dict() for f in diagram.field_columns(kind[:-1])]
            for kind in ("blocks", "interfaces")
        },
        "sums": [x.to_dict() for x in diagram.field_sums()],
    }


def list_json(diagram: Diagram) -> str:
    return json.dumps(list_data(diagram), indent=2, ensure_ascii=False) + "\n"


def write_list(diagram: Diagram, path: str | Path, more: Sequence[Sheet] = ()) -> Path:
    """Write the list to `path`; its suffix (`.txt`, `.csv`, `.ods`, `.json`) chooses the format.
    `more`: sheets that a `.ods` adds after its own (`list_ods`)."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".ods":
        atomic_write_bytes(path, list_ods(diagram, more), backup=False)
    elif suffix in (".txt", ".csv", ".json"):
        text = {".txt": list_text, ".csv": list_csv, ".json": list_json}[suffix](diagram)
        atomic_write(path, text, backup=False)
    else:
        raise ValueError(f"{path.name}: give a file {', '.join(LIST_SUFFIXES)} for the list.")
    return path
