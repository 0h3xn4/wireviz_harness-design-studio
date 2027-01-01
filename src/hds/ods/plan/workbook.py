# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The sheets Review, Start here and Provenance, and the whole plan: `plan_workbook`,
`plan_bytes` and `write_plan`."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

from hds.adapter import HarnessView, snapshot
from hds.drc import DrcReport, run_drc
from hds.family_gaps import family_gaps, gaps_line
from hds.files import atomic_write_bytes
from hds.ods.odf import (
    Cell,
    Sheet,
    Workbook,
    cell_runs,
    column,
    write_ods,
)
from hds.ods.plan.base import (
    BOM,
    BOM_SEARCH,
    BOM_WIDTH,
    BOM_WIDTHS,
    BUDGET,
    BUDGET_HEAD,
    BUDGET_NOTE,
    BUDGET_SEARCH,
    BUDGET_WIDTHS,
    CELL,
    CONFIG_SET,
    CUT_HEAD,
    CUT_LIST,
    CUT_NOTE,
    CUT_SEARCHED,
    CUT_WIDTHS,
    DOT,
    EMC_CLASS,
    EMC_CLASS_WIDTH,
    ENDS_NOT_DECIDED,
    FAMILY_GAPS_ROW,
    FAMILY_GAPS_WHERE,
    LABELS,
    LABELS_HEAD,
    LABELS_SEARCH,
    LABELS_WIDTHS,
    LEAD,
    LEAD_AFTER,
    LEAD_WIDTH,
    LENGTH_NOTE,
    MANUFACTURE,
    MATRIX_SEARCH,
    NOT_CHECKED_BY,
    NOT_WIRED,
    NOTE_KIND,
    OPEN_VALUE_SHEETS,
    OTHER_REASONS,
    OTHER_VALUES,
    PIN_MATRIX,
    PIN_ROW,
    PIN_ROW_WIDTH,
    PINOUT,
    PINOUT_HEAD,
    PINOUT_SEARCH,
    PINOUT_WIDTHS,
    PLACEHOLDER,
    PLAN_ENDS_ROW,
    PLAN_ENDS_WHERE,
    PRODUCTION,
    PRODUCTION_HEAD,
    PRODUCTION_SEARCHED,
    PRODUCTION_WIDTHS,
    PROVENANCE,
    PROVENANCE_HEAD,
    PROVENANCE_SEARCH,
    PROVENANCE_WIDTHS,
    REGISTER_CHECK_ROW,
    REGISTER_FIX,
    REGISTER_NO_REVISION,
    REGISTER_NO_SHEET,
    REGISTER_ROW,
    REQUIREMENTS,
    REQUIREMENTS_HEAD,
    REQUIREMENTS_SEARCH,
    REQUIREMENTS_WIDTHS,
    REVIEW,
    REVIEW_HEAD,
    REVIEW_SEARCH,
    REVIEW_WIDTHS,
    RULE_COUNTS,
    SEE_REVIEW,
    SIDECAR_DATA,
    START,
    START_HEAD,
    START_WIDTHS,
    TEST,
    TEST_HEAD,
    TEST_SEARCH,
    TEST_WIDTHS,
    TO_FILL,
    VALUES_FOR_MAKING,
    VALUES_KIND,
    WORKMANSHIP,
    WORKMANSHIP_HEAD,
    WORKMANSHIP_NOTE,
    WORKMANSHIP_SEARCH,
    WORKMANSHIP_WIDTHS,
    WRAP_CELL,
    Body,
    Value,
    _cells,
    _not_splices,
    _parts,
    _sheet,
    has_emc_class,
    has_leads,
    not_wired,
    open_ends,
)
from hds.ods.plan.net_sheets import (
    Carried,
    continuity_body,
    requirements_body,
    with_results,
    workmanship_body,
)
from hds.ods.plan.part_sheets import (
    bom_extra,
    bom_table,
    budget_body,
    contact_parts,
    has_rows,
    labels_body,
    matrix_head,
    pin_matrix_body,
    pinout_body,
)
from hds.ods.plan.wire_rows import config_set, cut_list_body, production_body
from hds.pin_rows import natural_key
from hds.provenance import ROLES, TOOL_NAME, stamp


def open_values(sheets: Sequence[tuple[Sheet, Sequence[str]]]) -> list[tuple[str, str, str]]:
    """Each cell that reads `to fill in` below the column headings, as (sheet, cell, heading)."""
    out = []
    for sh, head in sheets:
        first = (sh.repeat_rows or (0, 0))[1] + 1
        for r in range(first, len(sh.rows)):
            for c, cell in enumerate(sh.rows[r]):
                if cell is not None and cell.value == TO_FILL:
                    out.append((sh.name, f"{column(c)}{r + 1}", head[c]))
    return out


# The sheets whose rows name their item in a block heading row (the connector) and a pin column.
_BLOCK_SHEETS = frozenset({PRODUCTION, PINOUT})


def _item(sheet: str, head: Sequence[str], row: Sequence[Cell | None], block: str) -> str:
    """The item of a row of a work sheet, as the person finds it in the Workbench: the
    connector pin (`P1.3`) on Production and Pinout, the wire on Cut list, the item and end on
    Labels (`W1:1 A`), the line on Budget (`connector P1`), the test on Test, the designators
    on BOM, else the first cell of the row."""

    def at(name: str) -> str:
        if name not in head:
            return ""
        i = head.index(name)
        cell = row[i] if i < len(row) else None
        return "" if cell is None or cell.value is None else str(cell.value).strip()

    first = "" if not row or row[0] is None or row[0].value is None else str(row[0].value)
    if sheet in _BLOCK_SHEETS:
        return f"{block}.{at('Pin')}" if block and at("Pin") else first
    if sheet == LABELS:
        return " ".join(x for x in (at("Item"), at("End")) if x)
    if sheet == BUDGET:
        return " ".join(x for x in (at("Line"), at("Item")) if x)
    if sheet == TEST:
        return f"test {first}" if first else ""
    if sheet == BOM:
        return at("Designators") or at("Description") or first
    return first.strip()


def open_items(
    sheets: Sequence[tuple[Sheet, Sequence[str]]],
) -> list[tuple[str, str, str, str]]:
    """`open_values` with the item of each row (`_item`): (sheet, cell, heading, item)."""
    out = []
    for sh, head in sheets:
        first = (sh.repeat_rows or (0, 0))[1] + 1
        block = ""
        for r in range(first, len(sh.rows)):
            row = sh.rows[r]
            filled = [c for c in row if c is not None and c.value not in (None, "")]
            if len(filled) == 1 and row[0] is filled[0] and isinstance(row[0].value, str):
                block = row[0].value.split(DOT, 1)[0].strip()  # a block heading row
            for c, cell in enumerate(row):
                if cell is not None and cell.value == TO_FILL:
                    out.append(
                        (sh.name, f"{column(c)}{r + 1}", head[c], _item(sh.name, head, row, block))
                    )
    return out


def plan_values(view: HarnessView) -> list[tuple[str, str, str, str]]:
    """Each value that the plan of `view` reads `to fill in` and that its *Start here* counts
    (the cells of the sheets of the 5.3 layout, then of the work sheets), as (sheet, cell,
    heading, item); the item is empty on the sheets of the 5.3 layout. The plan is built in
    memory without its rule report, and nothing is written (roadmap R157)."""
    front, middle, own = _work_sheets(snapshot(view), layout=False)
    out = [(*v, "") for _, opened in front for v in opened]
    return out + open_items([m for m in middle if m[0].name in own])


def sources(view: HarnessView) -> list[tuple[str, str]]:
    """The ICD of each connector (not a splice), then the link of each part the harness names
    (connector, wire and contact parts)."""
    out = []
    for c in _not_splices(view):
        m = c.meta
        icd = f"ICD: {m.icd_doc or TO_FILL} version {m.icd_version or TO_FILL}"
        out.append((c.id, f"{icd}, link: {m.icd_link or TO_FILL}"))
    named = {c.meta.part_id for c in view.connectors()}
    named |= {w.meta.part_id for w in view.wires()}
    named |= {part for part, _ in contact_parts(view)}
    parts = _parts(view)
    for pid in sorted((p for p in named if p), key=natural_key):
        if pid not in parts:
            out.append((pid, "part: not in a reviewed config/parts.json"))
            continue
        link = parts[pid].get("link")
        out.append((pid, f"part link: {link if isinstance(link, str) and link else TO_FILL}"))
    return out


def cells_count(n: int) -> str:
    return f"{n} cell" if n == 1 else f"{n} cells"


def value_groups(values: Sequence[tuple[str, str, str]]) -> list[tuple[str, str, str, int]]:
    """The cells `values` (sheet, cell, heading) grouped by sheet and column heading, in the
    order they first come: (sheet, the cells as runs `E6:E10, E12`, heading, the count). One
    row of *Review* each, as the list *To fill in* of a project groups them (LAG-08)."""
    groups: dict[tuple[str, str], list[str]] = {}
    for sheet, cell, heading in values:
        groups.setdefault((sheet, heading), []).append(cell)
    return [
        (sheet, cell_runs(cells), heading, len(cells)) for (sheet, heading), cells in groups.items()
    ]


def review_body(
    view: HarnessView, report: DrcReport, values: Sequence[tuple[str, str, str]]
) -> Body:
    rows: list[tuple[Value, ...]] = []
    for f in report.findings:
        rows.append((f.severity, f.target, f.rule_id, f.requirement, f.message))
    for f in report.waived:
        text = f"{f.message} Waived because: {f.waiver_reason}"
        rows.append(("waived", f.target, f.rule_id, f.requirement, text))
    for w in report.ignored_waivers:
        text = f"{w.why} (reason given: {w.waiver.reason})"
        rows.append(("waiver without effect", w.waiver.target, w.waiver.rule_id, "", text))
    for n in report.not_checked:
        rows.append(("not checked", "", n.rule_id, n.requirement, n.reason))
    for note in getattr(report, "notes", ()):  # how the rule judged (VAL1-04)
        rows.append((NOTE_KIND, "", note.rule_id, note.requirement, note.text))
    for sheet, cells, heading, count in value_groups(values):
        rows.append((VALUES_KIND, f"{sheet} {cells}", "", "", f"{heading}: {cells_count(count)}"))
    for item, text in sources(view):
        rows.append(("source", item, "", "", text))
    return [tuple(Cell(v, CELL) for v in row) for row in rows]


def not_checked_groups(report: DrcReport) -> list[tuple[str, int]]:
    """The rules not checked, counted by what would let them be checked: the config file that
    the reason names (natural order), then data of the sidecar, then the other reasons."""
    found: dict[str, int] = {}
    for n in report.not_checked:
        m = NOT_CHECKED_BY.search(n.reason)
        key = m.group(0) if m else SIDECAR_DATA if "sidecar" in n.reason else OTHER_REASONS
        found[key] = found.get(key, 0) + 1
    files = sorted((k for k in found if k not in (SIDECAR_DATA, OTHER_REASONS)), key=natural_key)
    return [(k, found[k]) for k in (*files, SIDECAR_DATA, OTHER_REASONS) if k in found]


def harness_revisions(view: HarnessView) -> list[str]:
    """The revisions of the WireViz `metadata.revisions` of `view`, as text, in their order."""
    metadata = view.harness.metadata
    revisions = metadata.get("revisions") if isinstance(metadata, dict) else None
    return [str(k).strip() for k in revisions] if isinstance(revisions, dict) else []


def register_problems(view: HarnessView, sheets: Sequence[str]) -> list[str]:
    """The rows of the change register of `view` that name what the harness and its plan do
    not have (HF7-05): a `revision` that is not a revision of the WireViz metadata, and a sheet
    of `sheets` (separated by commas; `all` is every sheet) that is not one of the sheets of the
    plan `sheets`. One text each; empty when every row is fine."""
    revisions = harness_revisions(view)
    names = {s.casefold() for s in sheets}
    out = []
    for c in view.meta.changes:
        if c.revision is not None and c.revision.strip() not in revisions:
            known = ", ".join(revisions) if revisions else "it has none"
            out.append(REGISTER_NO_REVISION.format(
                version=c.version, revision=c.revision, known=known
            ))  # fmt: skip
        for sheet in (c.sheets or "").split(","):
            name = sheet.strip()
            if name and name.casefold() != "all" and name.casefold() not in names:
                out.append(REGISTER_NO_SHEET.format(version=c.version, sheet=name))
    return out


def start_body(
    view: HarnessView,
    report: DrcReport,
    values: Sequence[tuple[str, str, str]],
    sheets: Sequence[str] = OPEN_VALUE_SHEETS,
    manufacture: frozenset[str] = MANUFACTURE,
    register_note: str = "",
    plan_sheets: Sequence[str] = (),
) -> Body:
    """The open items; `sheets`: the sheets whose `to fill in` cells are counted, in order;
    `manufacture`: the headings of the values that manufacture needs, counted first;
    `register_note`: the warning of an export that the harness changed and its change register
    did not (HF7-01); `plan_sheets`: the sheets of the plan, which the change register may
    name (HF7-05; empty: not checked)."""
    ends = open_ends(view)

    def count(of: Sequence[tuple[str, str, str]]) -> tuple[int, str]:
        per_sheet = [(s, sum(1 for v in of if v[0] == s)) for s in sheets]
        return len(of), ", ".join(f"{s} {n}" for s, n in per_sheet if n)

    making = [v for v in values if v[2] in manufacture]
    other = [v for v in values if v[2] not in manufacture]
    counts = (
        len(report.errors),
        len(report.warnings),
        len(report.waived),
        len(report.ignored_waivers),
        len(report.not_checked),
    )
    unwired = not_wired(view)
    rows: list[tuple[Value, ...]] = [(ENDS_NOT_DECIDED, len(ends), ", ".join(ends))]
    split = [f.target for f in report.findings if f.rule_id == "plan-ends"]
    if split:  # the harness sheet cannot be trusted: said before the values to fill in
        rows.append((PLAN_ENDS_ROW, len(split), PLAN_ENDS_WHERE.format(places=", ".join(split))))
    rows.append((NOT_WIRED, len(unwired), ", ".join(f"{name} ({kind})" for kind, name in unwired)))
    gaps = family_gaps(view)
    if gaps:  # said where the person fills in values (R104 TPL-28)
        rows.append((FAMILY_GAPS_ROW, len(gaps), FAMILY_GAPS_WHERE.format(gaps=gaps_line(gaps))))
    if register_note:  # the Sub-Version on this plan does not tell what changed (HF7-01)
        rows.append((REGISTER_ROW, 1, register_note))
    wrong = register_problems(view, plan_sheets) if plan_sheets else []
    if wrong:
        rows.append((REGISTER_CHECK_ROW, len(wrong), f"{'; '.join(wrong)}: {REGISTER_FIX}"))
    rows += [
        (VALUES_FOR_MAKING, *count(making)),
        (OTHER_VALUES, *count(other)),
    ]
    rows += [(t, n, SEE_REVIEW if n else "") for t, n in zip(RULE_COUNTS, counts, strict=True)]
    if report.not_checked:  # grouped by what would let the rules be checked
        groups = "; ".join(f"{k}: {n}" for k, n in not_checked_groups(report))
        rows[-1] = (RULE_COUNTS[-1], counts[-1], f"{groups}; {SEE_REVIEW}")
    # the texts wrap (Where lists every sheet and file with open values, VIS4-13)
    return [tuple(Cell(v, WRAP_CELL if isinstance(v, str) else CELL) for v in row) for row in rows]


def provenance_body(view: HarnessView) -> Body:
    """The versions, then one row per input file: its role, its name and its SHA-256."""
    st = stamp(view)
    rows: list[tuple[Value, ...]] = [
        ("Made by", f"{TOOL_NAME} {st['tool_version']}", ""),
        ("WireViz", f"WireViz {st['wireviz_version']}", ""),
    ]
    for i in st["inputs"]:
        flag = PLACEHOLDER if i.get("placeholder") else ""
        rows.append((ROLES[i["role"]], f"{i['file']}{flag}", i["sha256"]))
    chosen = config_set(view)
    if chosen is not None:
        rows.append((CONFIG_SET, chosen, ""))
    return [tuple(Cell(v, CELL) for v in row) for row in rows]


# ---- the workbook -------------------------------------------------------------------------------


def with_lead(
    items: tuple[Any, ...], view: HarnessView, head: tuple[str, ...] | None = None
) -> tuple[Any, ...]:
    """The headings (or, with the headings `head`, the widths) of Production or Cut list with
    the column Pigtail lead after Colour name when the harness has spliced leads (HF6-01)."""
    if not has_leads(view):
        return items
    at = (head if head is not None else items).index(LEAD_AFTER) + 1
    return (*items[:at], LEAD_WIDTH if head is not None else LEAD, *items[at:])


def searched(head: Sequence[str], names: Sequence[str]) -> tuple[int, ...]:
    """The columns of `head` with a search box: those named `names`."""
    return tuple(head.index(n) for n in names)


_Sheets = tuple[tuple[Sheet, Sequence[str]], ...]
_Opened = tuple[str, str, str]  # an open value of a sheet of the 5.3 layout: (sheet, cell, what)


#: The cells that only the printed plan can take (HF10-03): the *Location* of a splice or joint
#: on *Workmanship* (WireViz holds no place along the harness), as (sheet, heading). *Start here*
#: counts them; the list of a project and the head of the System tab count them apart, so that a
#: harness with nothing left to give in the Workbench reads 0.
ON_PAPER = frozenset({(WORKMANSHIP, "Location")})


def plan_value_count(view: HarnessView) -> int:
    """`len(plan_values(view))`, made faster for the count of the System tab (R231: 30 to 45 s
    after a project of 400 harnesses opened): only the sheets whose cells count are made, the
    harness sheet without what only the plan file needs, and no item is named for a cell."""
    return sum(plan_value_counts(view))


def plan_value_counts(view: HarnessView) -> tuple[int, int]:
    """The count of `plan_value_count` in two: the values that the Workbench, the sidecar or a
    config file can take, and those that only the printed plan can take (`ON_PAPER`)."""
    from hds.ods.layout53 import front_open_count  # it uses this module

    view = snapshot(view)
    count = front_open_count(view)
    paper = 0
    _front, middle, own = _work_sheets(view, layout=False, front=False, only=_own_sheets(view))
    for sh, head in middle:
        if sh.name in own:
            first = (sh.repeat_rows or (0, 0))[1] + 1
            apart = {c for c, h in enumerate(head) if (sh.name, h) in ON_PAPER}
            for row in sh.rows[first:]:
                for c, cell in enumerate(row):
                    if cell is not None and cell.value == TO_FILL:
                        if c in apart:
                            paper += 1
                        else:
                            count += 1
    return count, paper


def _own_sheets(view: HarnessView) -> tuple[str, ...]:
    """The names of the work sheets of the plan of `view` whose `to fill in` cells count on
    *Start here*."""
    return (*OPEN_VALUE_SHEETS, *((WORKMANSHIP,) if workmanship_body(view) else ()))


def _work_sheets(
    view: HarnessView,
    overview: str | None = None,
    carried: Carried | None = None,
    layout: bool = True,
    front: bool = True,
    only: Sequence[str] | None = None,
) -> tuple[Sequence[tuple[Sheet, Sequence[_Opened]]], _Sheets, tuple[str, ...]]:
    """The sheets of the plan of `view` (a snapshot) that hold values: the sheets of the 5.3
    layout with their open values, the work sheets with their column headings, and the names
    of the work sheets whose `to fill in` cells count on *Start here* (`overview`, `carried`:
    see `plan_workbook`). Without `layout`, the cells only (`_sheet`): the same values, without
    the column widths, page breaks and row heights that only paper needs (PERF-03)."""
    from hds.ods.layout53 import front_sheets  # it uses this module

    front_part = front_sheets(view, overview, layout) if front else []
    middle: list[tuple[Sheet, Sequence[str]]] = []

    def add(
        name: str,
        head: Sequence[str],
        widths: Sequence[float],
        search: Sequence[int],
        body: Callable[[], Body],
        note: str = "",
        breaks: bool = False,
    ) -> None:
        """The sheet `name`, unless `only` leaves it out (then its body is not made either)."""
        if only is None or name in only:
            sheet = _sheet(view, name, head, widths, search, body(), note, breaks, layout=layout)
            middle.append((sheet, head))

    emc = (EMC_CLASS,) if has_emc_class(view) else ()
    emc_width = (EMC_CLASS_WIDTH,) if emc else ()
    production_head = with_lead((*PRODUCTION_HEAD, *emc), view)
    production_widths = with_lead((*PRODUCTION_WIDTHS, *emc_width), view, PRODUCTION_HEAD)
    add(
        PRODUCTION, production_head, production_widths,
        searched(production_head, PRODUCTION_SEARCHED), lambda: production_body(view),
        LENGTH_NOTE, breaks=True,
    )  # fmt: skip
    if only is None or PIN_MATRIX in only:
        matrix, matrix_widths = matrix_head(view)
        add(
            PIN_MATRIX, matrix, matrix_widths, MATRIX_SEARCH, lambda: pin_matrix_body(view),
            LENGTH_NOTE, breaks=True,
        )  # fmt: skip
    cut_head = with_lead(CUT_HEAD, view)
    cut_widths = with_lead(CUT_WIDTHS, view, CUT_HEAD)
    add(
        CUT_LIST, cut_head, cut_widths, searched(cut_head, CUT_SEARCHED),
        lambda: cut_list_body(view), CUT_NOTE,
    )  # fmt: skip
    if only is None or BOM in only:
        head, bom_rows = bom_table(view)
        bom_widths = [BOM_WIDTHS.get(h, BOM_WIDTH) for h in head]
        bom_search = [head.index(h) for h in BOM_SEARCH if h in head]
        add(
            BOM, head, bom_widths, bom_search,
            lambda: [_cells(row) for row in bom_rows] + bom_extra(view, head),
        )  # fmt: skip
    add(BUDGET, BUDGET_HEAD, BUDGET_WIDTHS, BUDGET_SEARCH, lambda: budget_body(view), BUDGET_NOTE)
    pin_row = (PIN_ROW,) if has_rows(view) else ()
    pin_row_width = (PIN_ROW_WIDTH,) if pin_row else ()
    pinout_head = (*PINOUT_HEAD, *pin_row)
    add(
        PINOUT, pinout_head, (*PINOUT_WIDTHS, *pin_row_width), PINOUT_SEARCH,
        lambda: pinout_body(view), breaks=True,
    )  # fmt: skip
    labels_head = (*LABELS_HEAD, *emc)
    add(
        LABELS, labels_head, (*LABELS_WIDTHS, *emc_width), LABELS_SEARCH,
        lambda: labels_body(view),
    )  # fmt: skip
    add(
        TEST, TEST_HEAD, TEST_WIDTHS, TEST_SEARCH,
        lambda: with_results(continuity_body(view), carried),
    )  # fmt: skip
    work = workmanship_body(view)
    if work:  # only with references: the plan of a harness without them keeps its sheets
        add(
            WORKMANSHIP, WORKMANSHIP_HEAD, WORKMANSHIP_WIDTHS, WORKMANSHIP_SEARCH, lambda: work,
            WORKMANSHIP_NOTE, breaks=True,
        )  # fmt: skip
    if only is None or REQUIREMENTS in only:
        reqs = requirements_body(view)
        if reqs:  # only then: the plan of a harness without requirement IDs keeps its sheets
            add(
                REQUIREMENTS, REQUIREMENTS_HEAD, REQUIREMENTS_WIDTHS, REQUIREMENTS_SEARCH,
                lambda: reqs,
            )  # fmt: skip
    own = (*OPEN_VALUE_SHEETS, *((WORKMANSHIP,) if work else ()))
    return front_part, tuple(middle), own


def plan_workbook(
    view: HarnessView,
    overview: str | None = None,
    *,
    register_note: str = "",
    carried: Carried | None = None,
    cells: Mapping[str, Mapping[tuple[int, int], str]] | None = None,
) -> Workbook:
    """The sheets of the plan. `overview`: the file of the connection overview PDF that the
    export writes next to the plan (R102), named on the harness sheet; None for none.
    `register_note`: the warning of the export that the harness changed and its change
    register did not, a row of *Start here* (HF7-01). `carried`: the *Result* and *Checked by*
    of the test rows of the plan that this one replaces, written into its *Test* sheet
    (`hds.ods.results.carried_results`, HF7-04). `cells`: the other cells that people typed into
    that plan, sheet -> (row, column) -> text, each written into its cell (`hds.ods.carry`,
    HF8-08); the open items of *Start here* stay those of the harness."""
    from hds.ods.layout53 import MANUFACTURE_53  # it uses this module

    view = snapshot(view)  # each list of the harness once, not once per row
    front, middle, own = _work_sheets(view, overview, carried)
    report = run_drc(view)
    values = [v for _, opened in front for v in opened]
    values += open_values([m for m in middle if m[0].name in own])
    counted = (*(sh.name for sh, _ in front), *own)
    names = (*(sh.name for sh, _ in front), START, *(sh.name for sh, _ in middle), REVIEW,
             PROVENANCE)  # fmt: skip
    sheets = (
        *(sh for sh, _ in front),
        _sheet(
            view, START, START_HEAD, START_WIDTHS, (),
            start_body(
                view, report, values, counted, MANUFACTURE | MANUFACTURE_53, register_note, names
            ),
        ),
        *(sh for sh, _ in middle),
        _sheet(
            view, REVIEW, REVIEW_HEAD, REVIEW_WIDTHS, REVIEW_SEARCH,
            review_body(view, report, values),
        ),
        _sheet(
            view, PROVENANCE, PROVENANCE_HEAD, PROVENANCE_WIDTHS, PROVENANCE_SEARCH,
            provenance_body(view),
        ),
    )  # fmt: skip
    return Workbook(f"{view.name} harness plan", with_cells(sheets, cells))


def with_cells(
    sheets: Sequence[Sheet], cells: Mapping[str, Mapping[tuple[int, int], str]] | None
) -> tuple[Sheet, ...]:
    """`sheets` with the typed cells `cells` carried over (`hds.ods.carry.PlanCarry.cells`,
    HF8-08): each keeps the style of the cell of the tool."""
    if not cells:
        return tuple(sheets)
    out = []
    for sheet in sheets:
        spots = cells.get(sheet.name)
        if not spots:
            out.append(sheet)
            continue
        rows = [list(r) for r in sheet.rows]
        for (r, c), text in spots.items():
            cell = rows[r][c]
            rows[r][c] = replace(cell, value=text) if cell is not None else Cell(text, CELL)
        out.append(replace(sheet, rows=tuple(tuple(r) for r in rows)))
    return tuple(out)


def plan_bytes(
    view: HarnessView,
    overview: str | None = None,
    *,
    register_note: str = "",
    carried: Carried | None = None,
    cells: Mapping[str, Mapping[tuple[int, int], str]] | None = None,
) -> bytes:
    """The `.ods` bytes of the plan: the same view always gives the same bytes (`overview`,
    `register_note`, `carried`, `cells`: see `plan_workbook`)."""
    book = plan_workbook(view, overview, register_note=register_note, carried=carried, cells=cells)
    return write_ods(book)


def write_plan(
    view: HarnessView,
    out_path: Path,
    overview: str | None = None,
    *,
    register_note: str = "",
    carried: Carried | None = None,
    cells: Mapping[str, Mapping[tuple[int, int], str]] | None = None,
) -> Path:
    """Write the harness plan of `view` to `out_path` (an `.ods`) and return the path
    (`overview`: the file of the connection overview PDF; `register_note`, `carried`, `cells`:
    see `plan_workbook`)."""
    out = Path(out_path)
    data = plan_bytes(view, overview, register_note=register_note, carried=carried, cells=cells)
    out.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_bytes(out, data, backup=False)
    return out
