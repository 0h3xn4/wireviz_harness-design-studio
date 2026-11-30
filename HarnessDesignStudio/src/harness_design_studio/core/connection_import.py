# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Connections between devices from a table: the command `import-connections` (5.2.0, pull request
10; `docs/ait/DESIGN_5.2_EVERY_FEATURE_REACHABLE.md` section 10, owner answer G7). No Qt.

One row is one pair: *From connector*, *From pin*, *To connector*, *To pin* and an optional
*Connection* name. The rows of one pair of connectors (and one name) are one connection, planned by
`links.plan_add_link`, so a pin may stand in several rows of one connection (a junction or a
parallel pair), as in the Link window. With `create_harness` each connection also gets its
harness, as *Create harness* makes it (`links.plan_create_harness`), and a connection with a
junction needs the splice part. All or nothing: the caller applies the ops only when no row is
refused. There is no import record: a kind `connections` would be new in the project format.

    plan = plan_connection_import(project, table, create_harness=True, splice_part="EX-SPLICE-1")
"""

from __future__ import annotations

from dataclasses import dataclass, field

from harness_design_studio.core import links
from harness_design_studio.core.clone import clone_with
from harness_design_studio.core.commands import Op
from harness_design_studio.core.edit import EditError
from harness_design_studio.core.imports import Table
from harness_design_studio.core.model import Project

FIELDS: tuple[tuple[str, str], ...] = (
    ("from_connector", "From connector"),
    ("from_pin", "From pin"),
    ("to_connector", "To connector"),
    ("to_pin", "To pin"),
    ("connection", "Connection"),
)
REQUIRED = ("from_connector", "from_pin", "to_connector", "to_pin")
_ALIASES = {
    "from_connector": ("fromconnector", "connectora", "aconnector"),
    "from_pin": ("frompin", "pina", "apin"),
    "to_connector": ("toconnector", "connectorb", "bconnector"),
    "to_pin": ("topin", "pinb", "bpin"),
    "connection": ("connection", "connectionname", "link", "name"),
}


def _norm(text: str) -> str:
    return "".join(ch for ch in text.lower() if ch.isalnum())


def heading_mapping(header: list[str]) -> tuple[dict[str, int], list[str]]:
    """The columns found by their headings, and the labels of the required fields no heading
    names. A column is never taken by its position."""
    norm = [_norm(h) for h in header]
    found: dict[str, int] = {}
    for key, aliases in _ALIASES.items():
        hit = next(
            (i for i, h in enumerate(norm) if h in aliases and i not in found.values()), None
        )
        if hit is not None:
            found[key] = hit
    missing = [label for key, label in FIELDS if key in REQUIRED and key not in found]
    return found, missing


@dataclass(frozen=True)
class ConnectionRow:
    row_number: int  # 1-based, the headings are row 1
    ok: bool
    message: str  # what the row adds, or why it is refused
    connection: str = ""  # the ID of the connection the row is a pair of


@dataclass
class ConnectionPlan:
    rows: list[ConnectionRow] = field(default_factory=list)
    ops: list[Op] = field(default_factory=list)
    connections: list[str] = field(default_factory=list)  # the IDs of the new connections
    harnesses: list[str] = field(default_factory=list)  # the IDs of the new harnesses

    @property
    def bad_count(self) -> int:
        return sum(not r.ok for r in self.rows)


def _cell(row: list[str], mapping: dict[str, int], key: str) -> str:
    i = mapping.get(key)
    return row[i].strip() if i is not None and i < len(row) else ""


def plan_connection_import(
    project: Project,
    table: Table,
    mapping: dict[str, int],
    *,
    create_harness: bool = False,
    splice_part: str | None = None,
) -> ConnectionPlan:
    """Check every row and plan the connections (and their harnesses) on a scratch copy; the
    project itself is not changed. A refused row refuses its whole connection."""
    plan = ConnectionPlan()
    groups: dict[tuple[str, str, str], list[tuple[int, str, str]]] = {}
    for n, row in enumerate(table[1:], start=2):
        a, ap, b, bp, name = (_cell(row, mapping, k) for k, _ in FIELDS)
        if not any((a, ap, b, bp, name)):
            continue  # an empty line
        empty = [label for (key, label), v in zip(FIELDS[:4], (a, ap, b, bp), strict=True) if not v]
        if empty:
            plan.rows.append(ConnectionRow(n, False, f"No {', '.join(empty).lower()}"))
            continue
        groups.setdefault((a, b, name), []).append((n, ap, bp))
    scratch = project
    for (a, b, name), pairs in groups.items():
        numbers = [n for n, _, _ in pairs]
        try:
            ops, lid = links.plan_add_link(scratch, a, b, [(ap, bp) for _, ap, bp in pairs], name)
            work = clone_with(scratch, ops)
            more: list[Op] = []
            hid = ""
            if create_harness:
                more, hid = links.plan_create_harness(work, lid, splice_part)
                work = clone_with(work, more)
        except EditError as exc:
            plan.rows.extend(ConnectionRow(n, False, str(exc)) for n in numbers)
            continue
        scratch = work
        plan.ops.extend([*ops, *more])
        plan.connections.append(lid)
        if hid:
            plan.harnesses.append(hid)
        what = f"pair of {lid} ({a} to {b})" + (f", harness {hid}" if hid else "")
        plan.rows.extend(ConnectionRow(n, True, what, lid) for n in numbers)
    plan.rows.sort(key=lambda r: r.row_number)
    return plan
