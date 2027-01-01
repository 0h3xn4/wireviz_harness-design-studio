# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The values still to fill in of a project: one list for the folder of its harnesses
(`harness-design-studio drc --project DIR --to-fill-in`, the sheet *To fill in* of the project
report, the count in the head of the System tab; roadmap R157).

Harness Design Studio never invents a value (rule 5), so a young project has many cells that read
`to fill in` and rules that are `not checked`. They are spread over the plans, the sheets and the
Check window; this list puts them in one place, read only:

- **Values:** each cell that the plan of a harness reads `to fill in` and that its sheet *Start
  here* counts (`hds.ods.plan_values`: the sheets of the 5.3 layout, then Production, Cut
  list, BOM, Budget, Pinout, Labels, Test and Workmanship). They are grouped per harness, sheet
  and column heading into one row: what is missing (the heading), how many cells, the items of
  their rows as the Workbench names them (`P1.3`, `W1:2 A`, `connector P1`), the cells, which
  output waits on them (the sheet, and `manufacture` for the values that manufacture needs, as
  *Start here* splits them) and where they are filled in (the Inspector field and the sidecar
  key, the config file, else the sheet of the plan). The count of a harness is the count of its
  *Start here* (both rows of values to fill in), without the cells that only the printed plan
  can take (`ON_PAPER`: the *Location* of a splice or joint on *Workmanship*, which WireViz holds
  no place for). Those stay in the list and are counted apart (`on_paper`, HF10-03): a harness
  with nothing left to give in the Workbench counts 0, and the list says how many cells are
  written on paper only (`0 values to fill in; 3 values only on the printed plan`).
- **Rules not checked:** each rule of the harness that did not run for a missing value or a
  missing or placeholder config file, with its reason and the config file that the reason names,
  or the sidecar. The analyses outside the tool, which every harness lists, are left out, as the
  status table leaves them out; so are the rules that no value of the harness can let run
  (`NO_VALUE`: the other end is outside this harness, the rule needs all harnesses, the harness
  cannot say which wires make one circuit), which are only counted: the Check window lists
  them. So are the rules that only apply when the harness has an element of their kind, while
  no pin of it has one (`NOT_FOR_HARNESS`: no pin with the role power, no named power, return
  or ground pin, no pin with a voltage as its level, CHK-06): a data harness or a coax has none,
  and a person must not give its pins a role or a level only to make a row go.

- **Not counted, always said:** the *Expected* values of the sheet *Mate* (the safe-to-mate
  check of `wires --project` and the project report, roadmap R52). The tool stores no expected
  value, so the person writes them on the bench sheet from the procedure, and a count of them
  would never fall; the list, its sheet, its JSON (`mate_expected`) and the head of the System
  tab say that they are left out and where they are, with the number of pins (CHK-01).

The tool counts what the team has not given. It suggests no value and judges none: a value that
is open does not block an export, a check or a release (the release check has its own
blockers). A harness that cannot be read is listed with its problem; the others are still listed.
Nothing is written next to the harnesses: the list is printed as text or JSON, or written as
`.ods`, `.csv` or `.tsv`."""

from __future__ import annotations

import csv
import io
import json
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Literal

from hds.adapter import HarnessView, config_for, load_harness
from hds.connection_list import ProjectNets, connection_list
from hds.drc import ANALYSES, DrcReport, folder_run, run_drc
from hds.files import atomic_write, atomic_write_bytes
from hds.mate_sheet import PINS_NOT_KNOWN, MateRow, box_pin_lists, mate_rows
from hds.ods import (
    MANUFACTURE,
    MANUFACTURE_53,
    ON_PAPER,
    Sheet,
    cell_runs,
    plan_value_counts,
    plan_values,
    table_sheet,
    tables_ods,
)
from hds.pin_rows import natural_key

FORMAT = "hds-to-fill-in"
FORMAT_VERSION = 1
COLUMNS = ("Place", "Sheet", "Missing", "Count", "Items", "Cells", "Waits on", "Fill in at")
# mm, in .ods: Missing is mostly one word ("Location"), but the reason of a rule not checked can
# be long (CHK-C07); Waits on and Fill in at, which wrapped to 2 or 3 lines, take part of its room
# (VIS8-07), in the same width of the page
WIDTHS = (34.0, 28.0, 64.0, 14.0, 40.0, 40.0, 66.0, 100.0)
SUFFIXES = (".ods", ".csv", ".tsv")
SHEET = "To fill in"  # the sheet of the list in its own file and in the project report
CONFIG_FOLDER = "config"  # the config folder of a project: next to its harnesses
RULES = "Rules"  # the Sheet of a rule not checked (the Check window, the sheet Review)
SHOWN_ITEMS = 6  # the text names this many items of a row, then counts the rest
ANALYSIS_RULES = frozenset(a.rule_id for a in ANALYSES)
NAMED_FILE = re.compile(r"config/[\w./-]+?\.(?:json|csv)")  # as the plan groups them
# The reasons of a rule not checked that no value of this harness can change: the other end is
# in another harness or device, the rule needs all harnesses, the harness cannot say which
# wires make one circuit or carry current together, a whole-connector mate, a net with an open
# end, or a project without a block diagram. They stay in the Check window and the status table;
# the list leaves them out and counts them.
NO_VALUE = re.compile(
    r"outside this harness|one harness at a time|does not say which wires|"
    r"whole-connector mate|open wire end or fewer than two pins|has no block diagram|"
    r"record kept by people"
)
# The reasons of a rule not checked that say that no pin of the harness has an element of the kind
# the rule checks (CHK-06): the rule applies only to a harness with power pins or voltage levels.
NOT_FOR_HARNESS = re.compile(
    r"^No pin with a wire has the role power\b|^No named pin has the role power, return or "
    r"ground\b|^No pin (?:at a wire end )?states a voltage as its level\b"
)
# The reasons that name a value of the pin data of a connector, or the part and its ratings
# (CHK-C07): where it is given when the reason names no file.
PIN_FIELD = re.compile(r"\b(?:states? (?:a|no) (?:current|voltage)|level|role|direction|current)\b")
PART_FIELD = re.compile(r"\b(?:names? a part|no part|rated|withstand|maximum temperature)\b")
MATE = "Mate"
MATE_EXPECTED = "Expected"
MATE_WAITS = "the safe-to-mate check at the bench; not counted"
MATE_WHERE = (
    # plain hyphens, so that the command copied from the sheet runs (REVIEW-6.38.0 entry 8);
    # no-break hyphens (VIS8-07) kept the print from breaking after "--" but failed in a terminal
    "written on the sheet Mate of the project report (wires --project) from your "
    "procedure: the tool stores no expected value"
)

# Where a person fills in the value of each column heading of the plan. A heading that is not
# here is filled in where the sheet of the plan shows it (`fill_in_at`).
_PIN_DATA = "Inspector of the connector: Pin data, {what} (sidecar connectors.<c>.pins.<p>.{key})"
_PARTS = "config/parts.json: {what} of the part (Config and parts…)"
FILL_IN: dict[str, str] = {
    "Wire part": "Inspector of the wire: Part (sidecar wires.<cable>.<wire>.part_id)",
    "Part No.": "Inspector: Part (sidecar part_id of the connector or the wire)",
    "Cable / Type": "Inspector of the wire: Part (sidecar wires.<cable>.<wire>.part_id)",
    "Length [mm] (end to end)": "Inspector of the cable: Length (WireViz length)",
    "Qty": "Inspector of the cable: Length (WireViz length)",
    "Length to (here)": "Inspector of the connector: Length measured to (sidecar length_to)",
    "Length to (far end)": "Inspector of the connector: Length measured to (sidecar length_to)",
    "Length to (A)": "Inspector of the connector: Length measured to (sidecar length_to)",
    "Length to (B)": "Inspector of the connector: Length measured to (sidecar length_to)",
    "Cut length [mm] (rear to rear)": (
        "Inspector: the cable Length, and Length measured to and Depth (mm) of its connectors"
    ),
    "Length [mm] rear to rear": (
        "Inspector: the cable Length, and Length measured to and Depth (mm) of its connectors"
    ),
    "Strip (here) [mm]": "Inspector of the wire: Strip A (mm), Strip B (mm) (sidecar strip_a_mm, "
    "strip_b_mm)",
    "Strip A [mm]": "Inspector of the wire: Strip A (mm) (sidecar strip_a_mm)",
    "Strip B [mm]": "Inspector of the wire: Strip B (mm) (sidecar strip_b_mm)",
    "Label": "Inspector: Harness label, the connector label or the Wire label (sidecar label)",
    "EMC class": "Inspector of the wire: EMC class (sidecar emc_class)",
    "Pigtail lead": "Inspector of the connector: Pigtail code (sidecar pigtail)",
    "Signal": "Inspector of the connector: the pin label (WireViz pinlabels)",
    "Direction": _PIN_DATA.format(what="Direction", key="direction"),
    "Level": _PIN_DATA.format(what="Level", key="level"),
    "Current [A]": _PIN_DATA.format(what="Current (A)", key="current_a"),
    "Role": _PIN_DATA.format(what="Role", key="role"),
    "Termination": _PIN_DATA.format(what="Termination", key="termination"),
    "Contact part": _PIN_DATA.format(what="Contact part", key="contact_part"),
    "Function": _PIN_DATA.format(what="Function", key="function"),
    "Crimp tool": _PARTS.format(what="the crimp tool"),
    "Part": "Inspector: Part (sidecar part_id), then its mass in config/parts.json",
    "Mass per piece [g]": _PARTS.format(what="mass_g"),
    "Mass per metre [g/m]": _PARTS.format(what="mass_g_per_m"),
    "Mass [g]": _PARTS.format(what="mass_g or mass_g_per_m"),
    "Reference": "config/workmanship.json: references (Config and parts…)",
    "Location": "by hand on the printed plan (WireViz holds no place along the harness)",
    "Doc.-No.": "config/plan.json: cover_document_number (Config and parts…)",
    "Release": "config/plan.json: cover_release (Config and parts…)",
    "Company": "config/plan.json: cover_company, or the Company of the WireViz metadata",
    "Contact Information": "config/plan.json: cover_contact (Config and parts…)",
    "Version": "Inspector with nothing selected: Revisions (WireViz metadata.revisions)",
    "Connector Type": "Inspector of the connector: Box connector type (sidecar box_type)",
    "Gender": "Inspector of the connector: Box connector gender (sidecar box_gender)",
    "Connector Name/Part Number": (
        "Inspector of the connector: Box connector name/part number (sidecar box_name)"
    ),
    "Link to ICD": "Inspector of the connector: ICD link (sidecar icd_link)",
    "ICD version": "Inspector of the connector: ICD version (sidecar icd_version)",
    "CON sheet copied from": "Inspector of the connector: CON sheet copied from (sidecar "
    "icd_copied_from)",
    "This subsheet entry's last update": (
        "Inspector of the connector: CON sheet last update (sidecar icd_updated)"
    ),
}


class OpenValuesError(ValueError):
    """The folder (or its config folder) does not exist, holds no harness, or the list cannot
    be written."""


def fill_in_at(heading: str, sheet: str) -> str:
    """Where the value of the column `heading` of the plan sheet `sheet` is filled in."""
    return FILL_IN.get(heading) or f"the sheet {sheet} of the plan shows where it comes from"


def rule_fill_in(reason: str) -> str:
    """Where the value that a rule waits for is given: the config file that its reason names,
    else the sidecar when the reason names it, else what the reason says."""
    found = NAMED_FILE.search(reason)
    if found:
        return f"{found.group(0)} (Config and parts…)"
    if PART_FIELD.search(reason):
        return "Inspector: Part (sidecar part_id), its ratings in config/parts.json"
    if PIN_FIELD.search(reason):
        return "Inspector of the connector: Pin data (sidecar connectors.<c>.pins.<p>)"
    if "sidecar" in reason:
        return "the sidecar (Inspector)"
    if "WireViz" in reason:
        return "the harness in the Workbench (WireViz .yml)"
    return "as the reason says"


@dataclass(frozen=True)
class OpenValue:
    """One row of the list: `kind` `value` (cells of the plan that read `to fill in`, grouped
    by sheet and heading) or `rule` (a rule not checked)."""

    place: str  # the harness file
    sheet: str  # the sheet of the plan, or RULES
    missing: str  # the column heading, or the reason of the rule
    count: int
    items: tuple[str, ...] = ()
    cells: tuple[str, ...] = ()
    waits_on: str = ""
    fill_in: str = ""
    kind: Literal["value", "rule"] = "value"
    rule: str = ""  # the rule ID of a rule not checked

    @property
    def on_paper(self) -> bool:
        """Cells that only the printed plan can take (`ON_PAPER`), counted apart (HF10-03)."""
        return self.kind == "value" and (self.sheet, self.missing) in ON_PAPER

    def cells_text(self) -> str:
        return cell_runs(self.cells)

    def items_text(self, shown: int | None = None) -> str:
        items = list(self.items)
        if shown is None or len(items) <= shown:
            return ", ".join(items)
        return f"{', '.join(items[:shown])} and {len(items) - shown} more"

    def row(self) -> tuple[str, ...]:
        return (
            self.place,
            self.sheet,
            self.missing,
            str(self.count),
            self.items_text(),
            self.cells_text(),
            self.waits_on,
            self.fill_in,
        )

    def line(self) -> str:
        """One line of the text list."""
        if self.kind == "rule":
            return f"{self.waits_on}: {self.missing.rstrip('.')}. Fill in at: {self.fill_in}."
        items = self.items_text(SHOWN_ITEMS)
        what = f"{self.sheet}: {self.missing}, {self.count}"
        where = f" ({items})" if items else f" ({self.cells_text()})"
        return f"{what}{where}; waits: {self.waits_on}. Fill in at: {self.fill_in}."

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"kind": self.kind, "sheet": self.sheet, "missing": self.missing}
        if self.kind == "rule":
            return {**out, "rule": self.rule, "fill_in": self.fill_in}
        return {
            **out,
            "count": self.count,
            "items": list(self.items),
            "cells": list(self.cells),
            "waits_on": self.waits_on,
            "fill_in": self.fill_in,
        }


@dataclass(frozen=True)
class HarnessValues:
    """The open values of one harness, or why it cannot be read (`problem`)."""

    file: str
    rows: tuple[OpenValue, ...] = ()
    problem: str | None = None
    left_out: int = 0  # the rules not checked that no value of the harness can let run
    not_for: int = 0  # the rules that apply only to harnesses with power pins or levels

    @property
    def values(self) -> int:
        """The cells to fill in: the count of the *Start here* of its plan, without the cells
        that only the printed plan can take (`on_paper`)."""
        return sum(r.count for r in self.rows if r.kind == "value" and not r.on_paper)

    @property
    def on_paper(self) -> int:
        """The cells that only the printed plan can take (HF10-03), counted apart."""
        return sum(r.count for r in self.rows if r.on_paper)

    @property
    def rules(self) -> int:
        return sum(1 for r in self.rows if r.kind == "rule")

    def to_dict(self) -> dict[str, Any]:
        if self.problem is not None:
            return {"file": self.file, "problem": self.problem}
        return {
            "file": self.file,
            "values": self.values,
            "values_on_paper": self.on_paper,
            "rules_not_checked": self.rules,
            "rules_left_out": self.left_out,
            "rules_not_for_this_harness": self.not_for,
            "rows": [r.to_dict() for r in self.rows],
        }


def _grouped(place: str, cells: Iterable[tuple[str, str, str, str]]) -> list[OpenValue]:
    """The cells of one harness, one row per sheet and heading, in the order of the plan."""
    groups: dict[tuple[str, str], list[tuple[str, str]]] = {}
    for sheet, cell, heading, item in cells:
        groups.setdefault((sheet, heading), []).append((cell, item))
    making = MANUFACTURE | MANUFACTURE_53
    out = []
    for (sheet, heading), found in groups.items():
        items = tuple(dict.fromkeys(i for _, i in found if i))
        waits = f"{sheet} of the plan" + (", for manufacture" if heading in making else "")
        out.append(
            OpenValue(
                place,
                sheet,
                heading,
                len(found),
                items,
                tuple(c for c, _ in found),
                waits,
                fill_in_at(heading, sheet),
            )
        )
    return out


def harness_values(
    view: HarnessView, place: str | None = None, report: DrcReport | None = None
) -> HarnessValues:
    """The open values of `view` (its config chosen): the cells of its plan, grouped, then the
    rules not checked; `report`: its rule report when the caller ran the rules on the same view
    already (None: they run here)."""
    place = place or (view.path.name if view.path is not None else f"{view.name}.yml")
    rows = _grouped(place, plan_values(view))
    seen: set[tuple[str, str]] = set()
    left_out = not_for = 0
    if report is None:
        report = run_drc(view)
    for n in report.not_checked:
        if n.rule_id in ANALYSIS_RULES or (n.rule_id, n.reason) in seen:
            continue
        seen.add((n.rule_id, n.reason))
        if NO_VALUE.search(n.reason):
            left_out += 1
            continue
        if NOT_FOR_HARNESS.search(n.reason):
            not_for += 1
            continue
        rows.append(
            OpenValue(
                place,
                RULES,
                n.reason,
                1,
                waits_on=f"rule {n.rule_id} not checked",
                fill_in=rule_fill_in(n.reason),
                kind="rule",
                rule=n.rule_id,
            )
        )
    return HarnessValues(place, tuple(rows), left_out=left_out, not_for=not_for)


def count_values(view: HarnessView) -> int:
    """The cells to fill in of the plan of `view` (no rule is run): the count of the head of the
    System tab and of each harness of the list, without the cells that only the printed plan
    can take (HF10-03); counted without making the whole plan (R231)."""
    return count_values_apart(view)[0]


def count_values_apart(view: HarnessView) -> tuple[int, int]:
    """The cells to fill in of the plan of `view`, and apart from them the cells that only the
    printed plan can take (`ON_PAPER`, HF10-03)."""
    return plan_value_counts(view)


@dataclass(frozen=True)
class MateExpected:
    """The *Expected* cells of the sheet *Mate*, which the list does not count (CHK-01): the
    pins to measure before mating and the matings; `count` None when a harness cannot be read
    (the sheet is then not made)."""

    count: int | None
    matings: int = 0

    def line(self) -> str:
        if self.count is None:
            what = "not known while a harness cannot be read"
        else:
            n, k = self.count, self.matings
            what = f"{n} pin{'' if n == 1 else 's'} at {k} mating{'' if k == 1 else 's'}"
        return (
            f"Not counted: the {MATE_EXPECTED} values of the sheet {MATE} ({what}), which you "
            "write on the bench sheet from your procedure."
        )

    def row(self, place: str) -> tuple[str, ...]:
        count = "" if self.count is None else str(self.count)
        return (place, MATE, MATE_EXPECTED, count, "", "", MATE_WAITS, MATE_WHERE)

    def to_dict(self) -> dict[str, Any]:
        return {"count": self.count, "matings": self.matings, "counted": False}


def mate_expected(
    folder: Path, views: Sequence[tuple[str, HarnessView]] | None, rows: Sequence[MateRow] | None
) -> MateExpected:
    """The Expected cells of the sheet *Mate* of `views` (all harnesses of `folder`; None when
    one cannot be read), or of its rows `rows` when the caller has them."""
    if rows is None:
        if views is None:
            return MateExpected(None)
        project = ProjectNets(views)
        rows = mate_rows(
            connection_list(folder, views, project), project, pins=box_pin_lists(folder)
        )
    asked = [m for m in rows if m.state != PINS_NOT_KNOWN]  # that row asks for no value
    matings = {(m.device, m.box_connector, m.harness, m.connector) for m in rows}
    return MateExpected(len(asked), len(matings))


@dataclass(frozen=True)
class OpenValues:
    """The list of a folder: one `HarnessValues` per `.yml` file, in natural order."""

    folder: Path
    config: Path | None
    harnesses: tuple[HarnessValues, ...] = field(default_factory=tuple)
    mate: MateExpected = field(default_factory=lambda: MateExpected(None))

    @property
    def rows(self) -> tuple[OpenValue, ...]:
        return tuple(r for h in self.harnesses for r in h.rows)

    @property
    def values(self) -> int:
        return sum(h.values for h in self.harnesses)

    @property
    def on_paper(self) -> int:
        return sum(h.on_paper for h in self.harnesses)

    @property
    def rules(self) -> int:
        return sum(h.rules for h in self.harnesses)

    @property
    def left_out(self) -> int:
        return sum(h.left_out for h in self.harnesses)

    @property
    def not_for(self) -> int:
        return sum(h.not_for for h in self.harnesses)

    @property
    def unread(self) -> tuple[HarnessValues, ...]:
        return tuple(h for h in self.harnesses if h.problem is not None)

    @property
    def ok(self) -> bool:
        """Every harness can be read (open values are no error: the list blocks nothing)."""
        return not self.unread

    def summary(self) -> str:
        """`181 values to fill in, in 3 of 3 harnesses (W001.yml 140, ...); 3 values only on
        the printed plan (W001.yml 1, ...); 12 rules not checked.`, with the harnesses that
        cannot be read. The cells that only the printed plan can take are counted apart
        (HF10-03), so a project with nothing left to give in the Workbench reads 0."""
        read = [h for h in self.harnesses if h.problem is None]
        open_ = [h for h in read if h.values]
        n = self.values
        line = f"{n} value{'' if n == 1 else 's'} to fill in"
        if open_:
            each = ", ".join(f"{h.file} {h.values}" for h in open_)
            line += f", in {len(open_)} of {len(read)} harness{'' if len(read) == 1 else 'es'}"
            line += f" ({each})"
        p = self.on_paper
        if p:
            each = ", ".join(f"{h.file} {h.on_paper}" for h in read if h.on_paper)
            line += f"; {p} value{'' if p == 1 else 's'} only on the printed plan ({each})"
        k = self.rules
        line += f"; {k} rule{' is' if k == 1 else 's are'} not checked for a missing value"
        left, other = self.left_out, self.not_for
        why = []
        if left:
            why.append(f"{left} more need data outside the harness")
        if other:
            verb = "applies" if other == 1 else "apply"
            why.append(
                f"{other} {verb} only to a harness with power pins or voltage levels, which it has "
                "none of"
            )
        if why:
            line += f" ({'; '.join(why)}: left out, the Check window lists them)"
        if self.unread:
            u = len(self.unread)
            verb = "is" if u == 1 else "are"
            line += f"; {u} harness{'' if u == 1 else 'es'} cannot be read and {verb} not counted"
        return f"{line}. {self.mate.line()}"

    def to_text(self) -> str:
        where = str(self.config) if self.config is not None else "none"
        lines = [f"Values to fill in of the harnesses in {self.folder} (config: {where})"]
        for h in self.harnesses:
            lines.append("")
            if h.problem is not None:
                lines.append(f"{h.file}: cannot be read: {h.problem}")
                continue
            if not h.rows:
                lines.append(f"{h.file}: nothing to fill in.")
                continue
            v, k, p = h.values, h.rules, h.on_paper
            paper = f", {p} only on the printed plan" if p else ""
            lines.append(
                f"{h.file}: {v} value{'' if v == 1 else 's'} to fill in{paper}, {k} rule"
                f"{'' if k == 1 else 's'} not checked for a missing value"
            )
            lines += [f"  {r.line()}" for r in h.rows]
        lines += ["", self.summary()]
        return "\n".join(lines) + "\n"

    def to_dict(self) -> dict[str, Any]:
        return {
            "format": FORMAT,
            "format_version": FORMAT_VERSION,
            "folder": self.folder.resolve().name,
            "summary": self.summary(),
            "values": self.values,
            "values_on_paper": self.on_paper,
            "rules_not_checked": self.rules,
            "rules_left_out": self.left_out,
            "rules_not_for_this_harness": self.not_for,
            "mate_expected": self.mate.to_dict(),
            "harnesses": [h.to_dict() for h in self.harnesses],
        }

    def json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, ensure_ascii=False) + "\n"

    def table(self) -> list[tuple[str, ...]]:
        """The rows of the sheet: each row of the list; a harness that cannot be read is one
        row with its problem."""
        out: list[tuple[str, ...]] = []
        for h in self.harnesses:
            if h.problem is not None:
                out.append((h.file, "", f"cannot be read: {h.problem}", "", "", "", "", ""))
            out += [r.row() for r in h.rows]
        out.append(self.mate.row(self.folder.resolve().name))  # not counted, always said
        return out

    def sheet(self, title: str | None = None) -> Sheet:
        """The sheet *To fill in*; `title` is the page header (default: the title of the list)."""
        title = title or f"Values to fill in of {self.folder.resolve().name}"
        return table_sheet(title, SHEET, COLUMNS, self.table(), WIDTHS)


def with_config(
    views: Sequence[tuple[str, HarnessView]], config: Path | None
) -> list[tuple[str, HarnessView | str]]:
    """`views` with the config folder `config` chosen for the kind of each harness (each kind
    read once); a config that cannot be read is the problem of the harness, as text."""
    kinds: dict[str | None, Any] = {}
    out: list[tuple[str, HarnessView | str]] = []
    for name, view in views:
        kind = view.meta.harness.kind
        if kind not in kinds:
            try:
                kinds[kind] = config_for(config, view.meta)
            except (OSError, ValueError) as exc:
                kinds[kind] = " ".join(str(exc).split())
        found = kinds[kind]
        out.append((name, found if isinstance(found, str) else replace(view, config=found)))
    return out


def read_open_values(
    folder: str | Path,
    config: str | Path | None = None,
    views: Sequence[tuple[str, HarnessView]] | None = None,
    mate: Sequence[MateRow] | None = None,
    reports: Mapping[str, DrcReport] | None = None,
    step: Callable[[int, int], None] | None = None,
) -> OpenValues:
    """The list of the `.yml` files of `folder` (see the module). `config` is the config folder
    (default: `config/` in `folder` when it exists); `views` the harnesses already read without a
    config (`hds.connection_list.load_views`; None: each is read here); `mate` the rows of the
    sheet *Mate* when the caller has them (the report); `reports` the rule reports of the
    harnesses with this config, by file name, when the caller has them (the report, from its
    status table: PERF-01); `step(k, n)` is called before harness k of n is counted (the progress
    of the project report). Reads only. The rules of all harnesses read the folder once
    (`folder_run`, SPD-04)."""
    with folder_run():
        return _read_open_values(folder, config, views, mate, reports, step)


def _read_open_values(
    folder: str | Path,
    config: str | Path | None,
    views: Sequence[tuple[str, HarnessView]] | None,
    mate: Sequence[MateRow] | None,
    reports: Mapping[str, DrcReport] | None,
    step: Callable[[int, int], None] | None,
) -> OpenValues:
    """`read_open_values` (within `folder_run`)."""
    root = Path(folder)
    if not root.is_dir():
        raise OpenValuesError(f"There is no folder {root}.")
    if config is None:
        conf = root / CONFIG_FOLDER if (root / CONFIG_FOLDER).is_dir() else None
    else:
        conf = Path(config)
        if not conf.is_dir():
            raise OpenValuesError(f"There is no config folder {conf}.")
    read: list[tuple[str, HarnessView | str]]
    if views is not None:
        read = with_config(views, conf)
    else:
        paths = sorted((p for p in root.glob("*.yml") if p.is_file()), key=lambda p: p.name)
        if not paths:
            raise OpenValuesError(
                f"There is no .yml file in {root}: give the folder of the harnesses."
            )
        read = []
        for p in paths:
            try:
                read.append((p.name, load_harness(p, None, conf)))
            except (OSError, ValueError) as exc:
                read.append((p.name, " ".join(str(exc).split())))
    out = []
    readable: list[tuple[str, HarnessView]] | None = []
    for k, (name, got) in enumerate(sorted(read, key=lambda r: natural_key(r[0])), 1):
        if step is not None:
            step(k, len(read))
        if isinstance(got, str):
            out.append(HarnessValues(name, problem=got))
            readable = None
        else:
            out.append(harness_values(got, name, (reports or {}).get(name)))
            if readable is not None:
                readable.append((name, got))
    return OpenValues(root, conf, tuple(out), mate_expected(root, readable, mate))


def _delimited(found: OpenValues, delimiter: str) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=delimiter, lineterminator="\n")
    w.writerow(COLUMNS)
    w.writerows(found.table())
    return buf.getvalue()


def write_open_values(found: OpenValues, path: str | Path) -> Path:
    """Write the list to `path`: `.ods` (the sheet *To fill in*), `.csv` or `.tsv`."""
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix not in SUFFIXES:
        raise OpenValuesError(f"{p.name}: write a .ods, .csv or .tsv file.")
    p.parent.mkdir(parents=True, exist_ok=True)
    if suffix == ".ods":
        title = f"Values to fill in of {found.folder.resolve().name}"
        atomic_write_bytes(p, tables_ods(title, (found.sheet(title),)), backup=False)
    else:
        atomic_write(p, _delimited(found, "\t" if suffix == ".tsv" else ","), backup=False)
    return p


__all__ = [
    "COLUMNS",
    "FORMAT",
    "FORMAT_VERSION",
    "HarnessValues",
    "OpenValue",
    "OpenValues",
    "OpenValuesError",
    "count_values",
    "fill_in_at",
    "harness_values",
    "read_open_values",
    "write_open_values",
]
