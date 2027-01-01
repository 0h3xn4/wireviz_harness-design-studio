# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The project report of a folder of harnesses: one `.ods` file for a systems engineer, written by
*File > Project report…* of the Workbench (roadmap R22). It puts together what the command line
writes one by one, from the same modules, and adds nothing of its own:

- *Report*: what the folder is, one line per part (the summaries below) and what each sheet
  holds;
- *Status*: the status table of `drc --project DIR` (`hds.project_status`), with a column per
  own field of the harnesses (roadmap R74);
- *Test results*: each distinct *Result* text of the plan of each harness with its count (the
  plans next to the harnesses or in the folder of their last export), when a plan holds one;
  the tool does not judge them (HF3-06), unless the team gives its words for a passed and a
  failed test (`plan.json` `result_words`, roadmap R143): then the column *Plan* gives the
  counts (`6 passed, 1 failed, 2 not written of 9`) and a column *Counts as* says what each text
  counts as;
- *Retest*: per harness, the tests to repeat since the filled-in plan of its last export, as
  `plan --retest --project DIR` lists them (`hds.ods.retest`, roadmap R180): the new, changed,
  gone and unchanged tests and the plan read, one row for every harness (also those without a
  plan with results and those whose plan is up to date), when a harness has a plan with a
  written result; nothing is carried over;
- *To fill in*: the values still to fill in of the harnesses (`drc --project DIR --to-fill-in`,
  `hds.open_values`, roadmap R157): the plan cells that read `to fill in`, grouped per harness,
  sheet and heading, and the rules not checked for a missing value; a plain list that blocks
  nothing and suggests no value;
- *Interfaces*, *Devices*, *Connections*, *Mate*, *Chain test* and *Free pins*: the project file
  of `wires --project DIR` (`hds.interfaces`, the bench sheets of `hds.mate_sheet`, the free pins
  of each box connector of `hds.free_pins`, roadmap R154);
- *Parts*: the parts list of `wires --project DIR --parts FILE` (`hds.project_parts`, roadmap
  R99): the WireViz BOM rows of all harnesses added up per part number, with *Generic*;
- *Trace matrix*: the requirement trace matrix of `wires --project DIR --trace FILE`
  (`hds.trace`), with the rows of the block diagram and the columns *Built by* and *Test
  results* (roadmap R90), when an item names a requirement ID or the project has
  `config/requirements.csv`;
- *Planned interfaces* and *Diagram findings*: `blocks verify DIR` (`hds.block_verify`), when the
  folder has its block diagram `system.blocks.yaml` without errors;
- *Boundary NAME*: one sheet per subsystem that a link crosses, the links with one block inside
  it and one outside and who builds them (`blocks list DIR --boundary NAME`,
  `hds.block_boundary`, roadmap R170), with the planned interfaces;
- *Block fields*, *Interface fields*, *Field sums* and *Link sums*: the own fields of the block
  diagram (roadmap R48, R60), the sheets of `blocks list --export FILE.ods`
  (`hds.block_outputs`), when it has some.

The config folder is `config/` in the folder when it exists, as the commands find it. A harness
that cannot be read is a row of *Status*; the parts that need every harness (the interfaces, the
trace matrix, the block diagram check) are then left out and *Report* says why. A part that
cannot be made for another reason (a block diagram with errors, a requirement list that cannot be
read) is left out the same way. The report is read only: it writes only the file that the person
names, and the same project always gives the same bytes."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from hds.adapter import HarnessView
from hds.block_boundary import SHEET_PREFIX, boundaries, boundary_sheets, boundary_summary
from hds.block_outputs import field_sheets
from hds.block_verify import Verification, link_lines, verify
from hds.blocks import FILE_NAME, BlocksError, Diagram, blocks_path, load_blocks
from hds.connection_list import ProjectError, load_views
from hds.drc import DrcReport, folder_run
from hds.files import atomic_write_bytes
from hds.free_pins import free_pins_summary
from hds.interfaces import Interfaces, bench_sheets, free_sheet, interfaces_of, project_sheets
from hds.mate_sheet import MateRow, chain_summary, mate_summary, unknown_mates
from hds.odf_read import reading_once
from hds.ods import ProjectRetest, Sheet, read_project_retest, table_sheet, tables_ods
from hds.open_values import OpenValues, read_open_values
from hds.project_parts import ProjectParts, parts_of
from hds.project_status import ProjectError as StatusError
from hds.project_status import ProjectStatus, read_status, status_sheet
from hds.reqs import LABEL, RequirementsError, load_requirements
from hds.trace import Trace, trace_of

SUFFIX = ".ods"
REPORT_COLUMNS = ("Part", "Result")
REPORT_WIDTHS = (45.0, 230.0)  # mm
PLANNED_COLUMNS = (
    "ID", "From", "To", "Interface", "Type", "Model", "State", "Harnesses", "Box connectors",
)  # fmt: skip
PLANNED_WIDTHS = (20.0, 35.0, 35.0, 50.0, 18.0, 16.0, 16.0, 60.0, 70.0)
FINDING_COLUMNS = ("Severity", "Code", "Target", "Message")
FINDING_WIDTHS = (18.0, 26.0, 50.0, 180.0)
RESULT_COLUMNS = ("Harness", "Plan", "Result text", "Rows")
RESULT_WIDTHS = (40.0, 50.0, 140.0, 16.0)
COUNTS_AS = ("Counts as", 22.0)  # the column of the team's words (R143), only when they are set
NO_MODEL = "no model in common"

# What each sheet holds, in the order of the file (the rows of *Report* under the summary).
SHEETS = (
    ("Status", "the rules, release blockers, outputs and mass of each harness (drc --project)"),
    ("Test results", "each Result text written in the plans, with its count (not judged)"),
    (
        "Retest",
        "per harness, the tests to repeat since its filled-in plan: new, changed, gone and "
        "unchanged, with the plan read; every harness listed (plan --retest --project)",
    ),
    (
        "To fill in",
        "the plan cells that read to fill in, per harness, sheet and heading, with where each is "
        "filled in, and the rules not checked for a missing value (drc --project --to-fill-in)",
    ),
    ("Interfaces", "the interfaces between devices, for systems engineers (wires --project)"),
    ("Devices", "the box pins of each device and the wire that reaches them, for AIT"),
    ("Connections", "the connection list: each box pin and the harness connectors on it"),
    (
        "Mate",
        "safe-to-mate: each box pin to measure before mating, also those without a wire, "
        "Expected to fill in",
    ),
    ("Chain test", "continuity and isolation tests of the nets through inline pairs"),
    (
        "Free pins",
        "the pins of each box connector that no wire of any harness reaches, from the library "
        "pin lists, with the harnesses on it (pins not known where the library does not say)",
    ),
    ("Parts", "the WireViz BOM rows of all harnesses added up per part number, generic marked"),
    (
        "Trace matrix",
        f"the requirement IDs of the sidecars and {FILE_NAME}, with the harness and model that "
        "build each and the Result texts of their plans",
    ),
    ("Planned interfaces", f"the interfaces of {FILE_NAME}, done or open per model"),
    ("Diagram findings", f"what does not match between the harnesses and {FILE_NAME}"),
    (
        SHEET_PREFIX + "…",
        "the links with one block inside the subsystem and one outside it (the ICD between the "
        "teams), with their lines, requirements and harnesses (blocks list --boundary NAME)",
    ),
    ("Block fields", f"the own fields of each block of {FILE_NAME} (config/types.json)"),
    ("Interface fields", f"the own fields of each interface of {FILE_NAME}"),
    ("Field sums", "the number fields added up per subsystem ('at least' while one is missing)"),
    ("Link sums", "the interface fields added up over the links of each block, from it and to it"),
)


def default_name(folder: str | Path) -> str:
    """The file name that the Workbench offers: `<folder name>-project-report.ods`."""
    return f"{Path(folder).resolve().name}-project-report{SUFFIX}"


@dataclass(frozen=True)
class ProjectReport:
    """The parts of the report. A part is None when it was not made; `missing` says why (part
    name, reason)."""

    folder: Path
    status: ProjectStatus
    interfaces: Interfaces | None = None
    trace: Trace | None = None
    verification: Verification | None = None
    missing: tuple[tuple[str, str], ...] = ()
    diagram: Diagram | None = None  # the block diagram, for the sheets of its own fields (R48)
    unknown_mates: tuple[str, ...] = ()  # mates_device that is no block: on no Mate (HF4-20)
    parts: ProjectParts | None = None  # the parts list of the project (R99)
    open_values: OpenValues | None = None  # the values still to fill in (R157)
    retest: ProjectRetest | None = None  # the tests to repeat of each harness (R180)

    @property
    def title(self) -> str:
        return f"Project report of {self.folder.resolve().name}"

    def sheet_names(self) -> tuple[str, ...]:
        return tuple(s.name for s in self.sheets())

    def lines(self) -> list[tuple[str, str]]:
        """The summary (part, result): what *Report* and the Workbench show."""
        st = self.status
        config = st.config.name + "/" if st.config is not None else "none (no config/ folder)"
        out = [
            ("Folder", self.folder.resolve().name),
            ("Config folder", config),
            ("Harnesses", st.summary()),
        ]
        if self.retest is not None:
            text = self.retest.summary()
            if self.retest.any_plan:
                text += "; see the sheet Retest"
            out.append(("Retest", text))
        if self.open_values is not None:
            out.append(("To fill in", self.open_values.summary()))
        if self.interfaces is not None:
            i = self.interfaces
            unnamed = sum(1 for r in i.interfaces if r.interface is None)
            text = (
                f"{len(i.interfaces)} interfaces between {len(i.devices)} devices; "
                f"{unnamed} without an interface name"
            )
            out.append(("Interfaces", text))
            out.append(("Connections", i.connections.summary().splitlines()[0]))
            out.append(("Mate", mate_summary(i.mate).removeprefix("Mate: ")))
            out += [("Mate", line) for line in self.unknown_mates]
            out.append(("Chain test", chain_summary(i.chain).removeprefix("Chain test: ")))
            out.append(("Free pins", free_pins_summary(i.free).removeprefix("Free pins: ")))
        if self.parts is not None:
            out.append(("Parts", self.parts.summary()))
        if self.trace is not None:
            out.append(("Requirements", self.trace.summary()))
        if self.verification is not None:
            v = self.verification
            done, opened = v.counts()
            text = (
                f"{len(v.planned)} planned interfaces; {done} done and {opened} open over all "
                f"models; {len(v.findings)} findings"
            )
            out.append(("Block diagram", text))
            if self.diagram is not None and self.diagram.subsystems:
                found = boundaries(self.diagram, self.verification)
                out.append(("Boundaries", boundary_summary(found)))
        out += [(part, f"not in this report: {why}") for part, why in self.missing]
        return out

    def sheets(self) -> tuple[Sheet, ...]:
        title = self.title
        out: list[Sheet] = [status_sheet(self.status, title)]
        results = result_rows(self.status)
        if results:
            columns: tuple[str, ...] = RESULT_COLUMNS
            widths: tuple[float, ...] = RESULT_WIDTHS
            if len(results[0]) > len(columns):  # the team's words (R143)
                columns, widths = (*columns, COUNTS_AS[0]), (*widths, COUNTS_AS[1])
            out.append(table_sheet(title, "Test results", columns, results, widths))
        if self.retest is not None and self.retest.any_plan:
            out.append(self.retest.sheet(title))
        if self.open_values is not None:
            out.append(self.open_values.sheet(title))
        if self.interfaces is not None:
            connections, interfaces, devices = project_sheets(self.interfaces, title)
            out += [interfaces, devices, connections, *bench_sheets(self.interfaces, title)]
            out.append(free_sheet(self.interfaces, title))
        if self.parts is not None:
            out.append(self.parts.sheet(title))
        if self.trace is not None:
            out.append(self.trace.sheet(title))
        if self.verification is not None:
            out.append(table_sheet(title, "Planned interfaces", PLANNED_COLUMNS,
                                   planned_rows(self.verification), PLANNED_WIDTHS))  # fmt: skip
            if self.verification.findings:
                rows = [
                    (f.severity, f.code, f.target, f.message) for f in self.verification.findings
                ]
                out.append(
                    table_sheet(title, "Diagram findings", FINDING_COLUMNS, rows, FINDING_WIDTHS)
                )
            if self.diagram is not None:  # the ICD of each subsystem (R170)
                out += boundary_sheets(self.diagram, self.verification, title=title)
        if self.diagram is not None:
            out += field_sheets(self.diagram, title)
        names = {s.name for s in out}
        about = [(f"Sheet {name}", what) for name, what in SHEETS if name in names]
        for s in out:  # the boundary sheets are named by their subsystem (R170)
            if s.name.startswith(SHEET_PREFIX):
                about.append((f"Sheet {s.name}", dict(SHEETS)[SHEET_PREFIX + "…"]))
        report = table_sheet(
            title, "Report", REPORT_COLUMNS, [*self.lines(), *about], REPORT_WIDTHS
        )
        return (report, *out)

    def ods(self) -> bytes:
        """The `.ods` bytes. The same project always gives the same bytes."""
        return tables_ods(self.title, self.sheets())


def result_rows(status: ProjectStatus) -> list[tuple[str, ...]]:
    """One row per harness and distinct *Result* text of its plan: the harness, the state of
    the plan (`written`, `plan changed since export`, ...), the text and how many test rows hold
    it. When a plan is counted by the team's words (`plan.json` `result_words`, R143), every row
    gets a fifth cell, what the text counts as (`passed`, `failed`, `other`), and the state of a
    counted plan is its counts."""
    tests = [(r.file, r.tests) for r in status.rows if r.tests is not None]
    words = any(t.words is not None for _, t in tests)
    rows: list[tuple[str, ...]] = []
    for file, t in tests:
        for text, n in t.texts:
            if t.counted:
                plan = t.counts_text() or f"{t.written} of {t.total} written"
            else:
                plan = t.state
            row: tuple[str, ...] = (file, plan, text, str(n))
            rows.append((*row, t.kind(text)) if words else row)
    return rows


def planned_rows(v: Verification) -> list[tuple[str, ...]]:
    """One row per planned interface and model (`any` for a link to an EGSE, GSE or facility
    block); a planned interface between blocks without a model in common is one row. *Box
    connectors*: the box connectors at both ends of a built link (`OBC J2 - Payload J1`)."""
    rows: list[tuple[str, ...]] = []
    for p in v.planned:
        i = p.interface
        head = (i.id, i.from_block, i.to_block, i.label, i.type)
        if not p.states:
            rows.append((*head, "", NO_MODEL, "", ""))
        for s in p.states:
            rows.append((*head, s.model, s.state, ", ".join(s.harnesses), s.ends_text(i)))
    return rows


def _trace(
    folder: Path,
    views: Sequence[tuple[str, HarnessView]],
    status: ProjectStatus,
    diagram: Diagram | None,
    verification: Verification | None,
) -> tuple[Trace | None, str]:
    """The trace matrix, with *Built by* from the diagram check of the report and *Test
    results* from the plans that the status table read (R90)."""
    config = status.config
    try:
        known = load_requirements(config) if config is not None else None
    except RequirementsError as exc:
        return None, str(exc)
    results = {r.file: r.tests for r in status.rows}
    trace = trace_of(folder, views, known, diagram, verification, results)
    if not trace.rows and known is None:
        return None, f"no item names a requirement ID and there is no {LABEL}"
    return trace, ""


def _diagram(folder: Path) -> tuple[Diagram | None, str]:
    """The block diagram of the folder, or None and why not."""
    path = blocks_path(folder)
    if not path.is_file():
        return None, f"the folder has no block diagram {FILE_NAME}"
    try:
        return load_blocks(path), ""
    except (BlocksError, OSError) as exc:
        return None, f"{FILE_NAME} cannot be read: {exc}"


def _verification(
    diagram: Diagram | None, why: str, views: Sequence[tuple[str, HarnessView]]
) -> tuple[Verification | None, str]:
    if diagram is None:
        return None, why
    errors = [p for p in diagram.check() if p.severity == "error"]
    if errors:
        return None, f"{FILE_NAME} has {len(errors)} errors (blocks check): {errors[0].text()}"
    return verify(diagram, views), ""


# The parts of the report in the order that `read_report` reads them, each said to its `step`:
# the status table and the values to fill in harness by harness (k of n), the others at once (0
# of 0). The project report of 150 harnesses takes most of a minute (PERF-01).
STEPS = ("status", "diagram", "interfaces", "to fill in", "retest")
Step = Callable[[str, int, int], None]


def _no_step(part: str, k: int, n: int) -> None:
    """A `Step` that says nothing."""


def read_report(folder: str | Path, step: Step | None = None) -> ProjectReport:
    """The report of the `.yml` files of `folder` (see the module). Reads only. Raises
    `ProjectError` for a folder that does not exist or holds no `.yml` file. `step(part, k, n)`
    is called as each part of `STEPS` is read (the window shows it). The rules of each harness
    run once, for the status table and the values to fill in (PERF-01); each harness is parsed
    once and each sheet of a plan read once, for all parts (R204)."""
    with reading_once(), folder_run():  # each other harness read once by the rules (SPD-04)
        return _read_report(Path(folder), step or _no_step)


def _read_report(root: Path, say: Step) -> ProjectReport:
    """`read_report` (within `reading_once`)."""
    reports: dict[str, DrcReport] = {}
    read: dict[str, HarnessView] = {}  # with the config folder of the status table
    try:
        status = read_status(
            root,
            link_lines=link_lines,
            reports=reports,
            step=lambda k, n: say("status", k, n),
            views=read,
        )
    except StatusError as exc:
        raise ProjectError(str(exc)) from exc

    def open_values(
        views: Sequence[tuple[str, HarnessView]] | None = None,
        mate: Sequence[MateRow] | None = None,
    ) -> OpenValues:
        """The values to fill in, with the rule reports of the status table."""
        return read_open_values(
            root, None, views, mate, reports, lambda k, n: say("to fill in", k, n)
        )

    say("diagram", 0, 0)
    try:
        views = load_views(root, read)
    except ProjectError as exc:
        why = f"a harness cannot be read ({exc})"
        parts = ["Interfaces", "Parts", "Requirements"]
        if blocks_path(root).is_file():
            parts.append("Block diagram")
        found = open_values()
        say("retest", 0, 0)
        return ProjectReport(
            root,
            status,
            missing=tuple((part, why) for part in parts),
            open_values=found,
            retest=_retest(root, status, read),
        )
    missing: list[tuple[str, str]] = []
    diagram, diagram_why = _diagram(root)
    verification, verify_why = _verification(diagram, diagram_why, views)
    trace, why = _trace(root, views, status, diagram, verification)
    if trace is None:
        missing.append(("Requirements", why))
    if verification is None:
        missing.append(("Block diagram", verify_why))
    unknown: tuple[str, ...] = ()
    if diagram is not None:
        unknown = tuple(unknown_mates(root, views, {b.name for b in diagram.blocks}))
    say("interfaces", 0, 0)
    interfaces = interfaces_of(root, views)
    used = parts_of(root, views)
    found = open_values(views=views, mate=interfaces.mate)  # its Mate rows (CHK-01)
    say("retest", 0, 0)
    return ProjectReport(
        root,
        status,
        interfaces,
        trace,
        verification,
        tuple(missing),
        diagram,
        unknown,
        used,
        found,
        _retest(root, status, read),
    )


def _retest(root: Path, status: ProjectStatus, read: dict[str, HarnessView]) -> ProjectRetest:
    """The retest of each harness, with the config folder of the status table (R180) and the
    views that it read (`read`, R204)."""
    return read_project_retest(root, status.config, no_config=status.config is None, views=read)


def write_report(report: ProjectReport, path: str | Path, force: bool = False) -> Path:
    """Write the report to `path` (`.ods`). Returns the path. A report whose *Mate* or *Chain
    test* sheet holds written cells is not replaced without `force`; with it the old file is kept
    as `<stem>.results-<date>.ods` (`hds.mate_sheet.keep_bench_records`, HF4-01)."""
    from hds.mate_sheet import keep_bench_records

    p = Path(path)
    if p.suffix.lower() != SUFFIX:
        raise ProjectError(f"{p.name}: write the project report to a {SUFFIX} file.")
    p.parent.mkdir(parents=True, exist_ok=True)
    keep_bench_records(p, force)
    try:
        atomic_write_bytes(p, report.ods(), backup=False)
    finally:
        forget_kept_texts()
    return p


def forget_kept_texts() -> None:
    """Empty the caches of the texts of cells (their widths, lines and elements, the natural
    sort keys, the cells of a plan): they fill up with the texts of a whole project in a report,
    and the Workbench held them, and the memory around them, until it closed (SPD-09: 0.2 GB
    after a report of 150 harnesses). They fill again with the next plan; the texts are the same
    with or without them."""
    from hds.ods import fit, odf
    from hds.ods.plan import base
    from hds.pin_rows import natural_key

    for kept in (fit._units, fit.word_mm, fit.lines, odf._kept_paragraphs, base._cell, natural_key):
        kept.cache_clear()


__all__ = [
    "ProjectError",
    "ProjectReport",
    "STEPS",
    "Step",
    "default_name",
    "forget_kept_texts",
    "planned_rows",
    "read_report",
    "result_rows",
    "write_report",
]
