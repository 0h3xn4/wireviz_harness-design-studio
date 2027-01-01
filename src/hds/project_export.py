# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The export of every harness of a project folder in one step (`export --project DIR`, File >
Export project…, roadmap R88).

    listing = list_project(folder, config, output)   # which harnesses need an export, and why
    done = export_item(item, force=...)              # one harness: `hds.export.export_harness`
    listing.summary(done)                            # one line on the whole run

Each `.yml` file of the folder (not of its subfolders, as `drc --project`) is one item, read
through `hds.adapter` with its sidecar and the config folder (the one given, else `config/` in
the folder when it exists). The list starts from the provenance check of `export --check`
(`hds.provenance.check_outputs`), not from memory: a harness whose outputs are current is
skipped and named. A harness needs an export when it was never exported, an input or a version
changed since its export, an output is missing, the plan check of its export failed, or an output
was changed by hand after it. A plan whose *Result* cells people filled in is test records, not a
stale output: with nothing else changed the harness stays current and its plan is not touched.

Each harness is exported by `hds.export.export_harness`, the same code as one export, so the
outputs of a harness are the same either way. Its output folder is the one given (`-o OUT`),
else the folder of its last export (next to it or in a subfolder such as `out/`,
`hds.ods.outputs_folder`, HF3-19); a harness that was never exported goes where the others went
when they all went to one folder, else next to it. An output changed after the last export, and a
plan that holds written test results, is not replaced without `force` (AUD-25, HF3-01); with
`force` the old plan is kept as `<stem>.results-<date>.ods` (HF3-04), as one export does. The
list takes the decision of one export (`hds.export.plan_to_keep`, `plan_to_carry`): a filled plan
that the export keeps (HF6-03) or writes again with its results carried over after a change of
the change register only (HF7-04) needs no `force`.

The harnesses are exported by a few threads at a time (`export_items`, SPD-07: while one harness
waits for Graphviz `dot` or zlib, the next one is read and checked); each harness is written by
its own `export_harness`, as alone, and the results come in the order of the list. One that fails
does not stop the others."""

from __future__ import annotations

import contextvars
import os
import threading
from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import Future, ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from hds.export import (
    DEFAULT_FORMATS,
    KEPT_PLAN_NO_OVERVIEW,
    OVERVIEW_SUFFIX,
    RENDER_FORMATS,
    ExportResult,
    export_harness,
    names_overview,
)
from hds.ods import outputs_folder, plan_path, written_results
from hds.project_status import (
    CONFIG_FOLDER,
    CURRENT,
    FAILED,
    MISSING,
    MODIFIED,
    NOT_EXPORTED,
    STALE,
    UNREADABLE,
    ProjectError,
    output_state,
)
from hds.provenance import provenance_path, read_provenance

if TYPE_CHECKING:
    from hds.adapter import HarnessView

#: the state of a harness that cannot be read (its outputs are not looked at)
CANNOT_READ = "cannot be read"
#: an export of several harnesses (`export --project`, Export project): after this many harnesses
#: whose drawing was stopped on both tries, the rest are tried once only, since a `dot` that never
#: answers would cost two waits for each (CHKH-02, R226)
DOT_RETRY_HARNESSES = 2
#: how many harnesses an export of several harnesses writes at the same time, at most (SPD-07):
#: threads of the one program, no process of its own (`tests/test_offline.py`). About a third of
#: an export waits for Graphviz `dot`, and zlib and the XML parser of the plan check let other
#: threads run meanwhile; measured 2027-01-01 (30 harnesses, 4 cores): 1 thread 30.8 s, 2 threads
#: 20.4 s, 3 threads 17.8 s. More threads gain little and hold more harnesses in memory.
EXPORT_THREADS = 3
#: the ends of the files that WireViz writes in an export (`.svg`, `.png`, `.html`, `.bom.tsv`)
RENDER_SUFFIXES = tuple(RENDER_FORMATS[f] for f in DEFAULT_FORMATS)
#: the line of a harness that an export did not start because it was stopped (V645-S-06)
STOPPED_LINE = "not exported, stopped before its turn"
#: how long the caller of `export_items` waits at a time for the next harness: a Ctrl+C is
#: handled between two waits also on Windows, where a wait without a limit takes none
WAIT_STEP = 0.25


def export_threads() -> int:
    """The threads of an export of several harnesses: `EXPORT_THREADS`, not more than the
    processors of the computer."""
    return max(1, min(EXPORT_THREADS, os.cpu_count() or 1))


@dataclass(frozen=True)
class ProjectItem:
    """One harness of the folder: where its outputs go, their state (the words of `drc
    --project`: `current`, `stale`, `modified`, `missing`, `check failed`, `not exported`,
    `unreadable`, or `cannot be read`) and why. `filled` counts the written test results of its
    plan, `changed` the outputs that an export would replace (changed after the last export, or
    the plan with written results), `errors` the open rule errors of the last export (None: not
    known). `carried`: the written results that an export without `force` keeps in the plan or
    carries over into the plan it writes again (None: it would refuse or there are none; the
    decision of `hds.export`, HF6-03, HF7-04); `typed` the other typed cells of the plan that it
    carries over and `left` those it does not carry (`Workmanship F9`, HF8-08).
    `register_note`: the warning of the export that the harness changed and its change
    register has no new row, while it stands (also the last of `notes`, HF8-18).
    `keeps`: an export without `force` keeps the filled plan as it is (HF6-03, not written
    again); `plan_overview`: that plan names the connection overview of the harness (an export
    that adds the overview leaves a kept plan that does not name it, HF8-24)."""

    yml: Path
    out_dir: Path
    state: str
    notes: tuple[str, ...] = ()
    view: HarnessView | None = None
    filled: int = 0
    changed: tuple[str, ...] = ()
    errors: int | None = None
    carried: int | None = None
    typed: int = 0
    left: str = ""
    register_note: str = ""
    keeps: bool = False
    plan_overview: bool = False

    @property
    def file(self) -> str:
        return self.yml.name

    @property
    def stem(self) -> str:
        return self.yml.stem

    @property
    def readable(self) -> bool:
        return self.view is not None

    @property
    def needed(self) -> bool:
        """True when the outputs are not current (the export list ticks it)."""
        return self.readable and self.state != CURRENT

    def plan_note(self, carries: str) -> str:
        """`plan holds 2 written test results and 1 other typed cell: <carries>; not carried:
        Workmanship F9`, or `...: needs --force` (`export --project --check`, HF5-18, HF7-04,
        HF8-08); `carries` says what the export does with them."""
        held = []
        if self.filled:
            held.append(_results(self.filled))
        if self.typed and not self.guarded:
            other = "other " if self.filled else ""
            held.append(f"{self.typed} {other}typed cell{'' if self.typed == 1 else 's'}")
        text = f"plan holds {' and '.join(held)}: {'needs --force' if self.guarded else carries}"
        if self.left and not self.guarded:
            text += f"; not carried: {self.left}"
        return text

    @property
    def guarded(self) -> bool:
        """True when an export replaces outputs that were changed after the last export or a plan
        with written test results (it needs `force`); not when the export keeps the plan or
        carries its results over (`carried`, HF7-04)."""
        return bool(self.changed) and self.carried is None


@dataclass
class ItemDone:
    """What the export of one item did. `result` is None when it was skipped (`skipped`), could
    not be read, or stopped (`error`). `unnamed_overview`: the connection overview PDF that the
    export wrote while it kept the filled plan, which does not name it (HF8-24); empty when the
    plan names it, was written again, or no overview was written."""

    item: ProjectItem
    result: ExportResult | None = None
    skipped: bool = False
    error: str | None = None
    rules: dict[str, int] | None = None  # the counts of a skipped harness, when they were run
    release: Any = None  # the release check of a skipped harness, when it was run
    unnamed_overview: str = ""
    stopped: bool = False  # not started: the export was stopped before its turn (V645-S-06)

    @property
    def failed(self) -> bool:
        """True when the harness could not be read or exported, the export refused to replace a
        changed output, a step failed or the plan check failed."""
        if self.skipped or self.stopped:
            return False
        return self.error is not None or self.result is None or not self.result.ok

    @property
    def open_errors(self) -> int:
        if self.result is not None and self.result.rules is not None:
            return self.result.open_errors
        if self.rules is not None:
            return self.rules["errors"]
        return self.item.errors or 0

    @property
    def release_check(self) -> Any:
        return self.result.release if self.result is not None else self.release

    def line(self, root: Path) -> str:
        """`W101.yml: wrote 8 files`, `W102.yml: current, skipped`, `W103.yml: wrote 8 files, 2
        open errors`, `W104.yml: wrote 7 files; plan kept as people filled it in (2 written test
        results)` ... (one line, the file name first)."""
        name = self.item.file
        if self.stopped:
            return f"{name}: {STOPPED_LINE}"
        if self.error is not None:
            return f"{name}: {self.error}"
        if self.skipped:
            text = f"{name}: current, skipped"
            if self.item.filled:
                text += f" (its plan holds {_results(self.item.filled)}, kept as it is)"
            return text + _errors(self.open_errors)
        r = self.result
        if r is None:  # pragma: no cover - export_item sets an error or a result
            return f"{name}: not exported"
        if r.refused:
            return f"{name}: nothing written: " + "; ".join(self.refused_lines())
        where = _where(r.folder, root)
        files = r.files
        if r.plan_kept is not None:  # not written again: not counted (CHK-A03)
            files = [p for p in files if p.name != f"{r.stem}.ods"]
        text = f"{name}: wrote {len(files)} file{'' if len(files) == 1 else 's'}{where}"
        if r.plan_kept is not None:
            text += f"; plan kept as people filled it in ({_results(r.plan_kept)})"
        if r.failed:
            text += "; failed: " + "; ".join(r.failed)
        if r.plan_problems:
            text += "; plan check failed: " + "; ".join(r.plan_problems)
        if r.kept is not None:
            text += f"; kept the old plan as {r.kept.name}"
        if r.sheet is not None:
            text += f"; PDF {r.sheet.summary()}"
        if r.overview is not None:  # as the Export window names it (VIS6-08)
            n = r.overview.pages
            text += f"; overview {r.overview.paper}, {n} page{'' if n == 1 else 's'}"
        if r.labels is not None:  # as the Export window names it (HF9-02)
            n = len(r.labels.rows)
            text += f"; label list {n} label{'' if n == 1 else 's'}"
        if self.unnamed_overview:  # the bench must not look for it in the plan (HF8-24)
            text += "; " + KEPT_PLAN_NO_OVERVIEW.format(file=self.unnamed_overview)
        return text + _errors(self.open_errors)

    def label_lines(self) -> list[str]:
        """The warnings of the export on the label list, as the Export window shows them: the
        labels it left out (not filled in) and a list of an earlier export left in the folder
        (HF9-02); and the drawing, BOM and HTML of an earlier export that a stopped drawing left
        (CHKH-04). Empty when there are none."""
        r = self.result
        if r is None:
            return []
        out = []
        if r.labels is not None and r.labels.path is not None:
            note = r.labels.note(r.labels.path.name)
            if note:
                out.append(note)
        if r.old_labels:
            out.append(r.old_labels)
        if r.old_drawing:  # a stopped drawing left the files of the export before (CHKH-04)
            out.append(r.old_drawing)
        return out

    def refused_lines(self) -> list[str]:
        """Why nothing was written: the outputs changed after the last export."""
        r = self.result
        if r is None:
            return []
        out = []
        for name in r.refused:
            written = written_results(r.folder / name) if name == f"{r.stem}.ods" else 0
            if written:
                out.append(f"{name} holds {_results(written)}")
            else:
                out.append(f"{name} was changed after the last export")
        return out


def _results(n: int) -> str:
    return f"{n} written test result{'' if n == 1 else 's'}"


def _errors(n: int) -> str:
    return f", {n} open error{'' if n == 1 else 's'}" if n else ""


def _where(folder: Path, root: Path) -> str:
    """` in out/` when the outputs are not next to the harnesses."""
    try:
        if folder.resolve() == root.resolve():
            return ""
        rel = folder.resolve().relative_to(root.resolve())
        return f" in {rel.as_posix()}/"
    except ValueError:
        return f" in {folder}"


@dataclass(frozen=True)
class ProjectListing:
    """The harnesses of a folder, in the order of their file names."""

    folder: Path
    config: Path | None
    items: tuple[ProjectItem, ...] = field(default_factory=tuple)

    @property
    def needed(self) -> list[ProjectItem]:
        return [i for i in self.items if i.needed]

    def unmoved_note(self) -> str:
        """` (1 with no new change row: W201.yml)`: the current harnesses whose export warned
        that the change register has no new row, while it stands (HF8-18); empty for none."""
        files = [i.file for i in self.items if i.readable and not i.needed and i.register_note]
        return f" ({len(files)} with no new change row: {', '.join(files)})" if files else ""

    def item(self, file: str) -> ProjectItem | None:
        return next((i for i in self.items if i.file == file), None)

    def summary(
        self, done: Sequence[ItemDone], unsaved: Sequence[str] = (), names: bool = True
    ) -> str:
        """`Exported 3 of 14 harnesses; 10 current, skipped; 1 failed: W104.yml.` With `names`
        False only the counts (`1 failed`): the Export project window lists the harnesses in
        its summary box, one line each (VIS3-05)."""

        def listed(files: Sequence[str]) -> str:
            return f": {', '.join(files)}" if names else ""

        wrote = [d for d in done if d.result is not None and d.result.ok]
        skipped = [d for d in done if d.skipped]
        failed = [d.item.file for d in done if d.failed]
        stopped = [d.item.file for d in done if d.stopped]
        not_run = [i.file for i in self.items if all(d.item.file != i.file for d in done)]
        not_run = [f for f in not_run if f not in unsaved]
        n = len(self.items)
        parts = [f"Exported {len(wrote)} of {n} harness{'' if n == 1 else 'es'}"]
        if skipped:
            parts.append(f"{len(skipped)} current, skipped")
        if failed:
            parts.append(f"{len(failed)} failed{listed(failed)}")
        if stopped:
            parts.append(f"{len(stopped)} not exported, stopped{listed(stopped)}")
        if unsaved:
            parts.append(f"{len(unsaved)} not exported, unsaved changes{listed(unsaved)}")
        if not_run:
            parts.append(f"{len(not_run)} not chosen{listed(not_run)}")
        errors = sum(d.open_errors for d in done)
        if errors:
            parts.append(f"{errors} open rule error{'' if errors == 1 else 's'}")
        return "; ".join(parts) + "."


# ---- listing ------------------------------------------------------------------------------------
def _carried(view: HarnessView, out_dir: Path) -> tuple[int | None, int, str, bool]:
    """The written results that `hds.export.export_harness` without `force` keeps in the plan
    (HF6-03) or carries over into the plan it writes again (HF7-04): the same decision, so the
    list and `export --project --check` never ask for `--force` where the export does not.
    None when it would refuse (or nothing would be replaced). Then the other typed cells it
    carries over, the typed cells it does not carry (HF8-08), and True when it keeps the plan
    as it is (HF6-03)."""
    from hds.export import carries_plan, modified_outputs, plan_to_keep

    changed = modified_outputs(out_dir, view.name) if out_dir.is_dir() else []
    if not changed:
        return None, 0, "", False
    kept = plan_to_keep(out_dir, view, changed)
    if kept is not None:
        return kept, 0, "", True
    carry = carries_plan(out_dir, view)
    if carry is None:
        return None, 0, "", False
    return carry.written, carry.typed, carry.left_text(), False


def _errors_at_export(out_dir: Path, stem: str) -> int | None:
    try:
        rules = read_provenance(provenance_path(out_dir, stem)).get("rule_check")
    except (OSError, ValueError):
        return None
    errors = rules.get("errors") if isinstance(rules, dict) else None
    return errors if isinstance(errors, int) else None


def _last_folder(root: Path, stem: str) -> Path | None:
    """The folder of the last export of `stem` (or of its plan); None when there is none."""
    found = outputs_folder(root, stem)
    if provenance_path(found, stem).is_file() or plan_path(found, stem).is_file():
        return found
    return None


def _config(root: Path, config: str | Path | None) -> Path | None:
    if config is None:
        return root / CONFIG_FOLDER if (root / CONFIG_FOLDER).is_dir() else None
    conf = Path(config)
    if not conf.is_dir():
        raise ProjectError(f"There is no config folder {conf}.")
    return conf


def harness_files(folder: str | Path) -> list[Path]:
    """The `.yml` files of `folder` (not of its subfolders), by name. ProjectError when the folder
    does not exist or holds none."""
    root = Path(folder)
    if not root.is_dir():
        raise ProjectError(f"There is no folder {root}.")
    paths = sorted((p for p in root.glob("*.yml") if p.is_file()), key=lambda p: p.name)
    if not paths:
        raise ProjectError(f"There is no .yml file in {root}: give the folder of the harnesses.")
    return paths


def list_project(
    folder: str | Path,
    config: str | Path | None = None,
    output: str | Path | None = None,
) -> ProjectListing:
    """The harnesses of `folder` with the state of their outputs (see the module). `config` is
    the config folder (default: `config/` in `folder` when it exists), `output` the one folder
    of all outputs (default: the folder of the last export of each harness). Reads only. A folder
    that does not exist or holds no `.yml` file, and a `config` folder that does not exist, is a
    `ProjectError`."""
    from hds.adapter import load_harness

    root = Path(folder)
    paths = harness_files(root)
    conf = _config(root, config)
    if output is not None:
        folders: dict[str, Path] = {p.stem: Path(output) for p in paths}
    else:
        last = {p.stem: _last_folder(root, p.stem) for p in paths}
        used = {f.resolve(): f for f in last.values() if f is not None}
        common = next(iter(used.values())) if len(used) == 1 else root
        folders = {stem: f if f is not None else common for stem, f in last.items()}
    items = []
    for p in paths:
        out_dir = folders[p.stem]
        try:
            view = load_harness(p, None, conf)
        except (OSError, ValueError) as exc:
            items.append(ProjectItem(p, out_dir, CANNOT_READ, (" ".join(str(exc).split()),)))
            continue
        found = output_state(view, out_dir)
        carried, typed, left, keeps = (
            _carried(view, out_dir) if found.changed else (None, 0, "", False)
        )
        overview = f"{p.stem}{OVERVIEW_SUFFIX}"
        named = keeps and names_overview(plan_path(out_dir, p.stem), overview)
        items.append(
            ProjectItem(
                p,
                out_dir,
                found.state,
                found.notes,
                view,
                found.filled,
                found.changed,
                _errors_at_export(out_dir, p.stem),
                carried,
                typed,
                left,
                found.register_note,
                keeps,
                named,
            )
        )
    return ProjectListing(root, conf, tuple(items))


# ---- export -------------------------------------------------------------------------------------
def _last_wrote(item: ProjectItem, name: str) -> bool:
    """True when the provenance file of the last export of the harness lists the file `name`."""
    from hds.provenance import provenance_path, read_provenance

    try:
        doc = read_provenance(provenance_path(item.out_dir, item.stem))
    except (OSError, ValueError):
        return False
    return any(o.get("file") == name for o in doc["outputs"])


def has_pdf(item: ProjectItem) -> bool:
    """True when the last export of the harness wrote its PDF for print (R91): its provenance
    file lists `<stem>.pdf`. `export --project --pdf` exports a current harness without one."""
    return _last_wrote(item, f"{item.stem}.pdf")


def has_overview(item: ProjectItem) -> bool:
    """True when the last export of the harness wrote its connection overview (R102): its
    provenance file lists `<stem>.overview.pdf`. `export --project --overview-pdf` exports a
    current harness without one."""
    from hds.export import OVERVIEW_SUFFIX

    return _last_wrote(item, f"{item.stem}{OVERVIEW_SUFFIX}")


def has_labels(item: ProjectItem) -> bool:
    """True when the last export of the harness wrote its label list (R142): its provenance
    file lists `<stem>.labels.csv`. `export --project --labels` exports a current harness
    without one."""
    from hds.export import LABELS_SUFFIX

    return _last_wrote(item, f"{item.stem}{LABELS_SUFFIX}")


def export_item(
    item: ProjectItem,
    *,
    config: Path | None = None,
    force: bool = False,
    every: bool = False,
    rules: bool = False,
    fresh: bool = False,
    overview_pdf: bool = False,
    pdf: bool = False,
    paper: str = "A3",
    overview_paper: str = "A3",
    labels: bool = False,
    dot_retry: bool | Callable[[], bool] = False,
) -> ItemDone:
    """Export one harness (`hds.export.export_harness`) unless its outputs are current (`every`
    exports it anyway). `force` replaces outputs changed after the last export (a filled-in plan
    is kept as a dated copy). `rules` runs the design rules and the release check of a skipped
    harness too (`--strict`, `--release`). `fresh` reads the harness again (the Workbench: files
    may have changed since the list was made). `overview_pdf`: the connection overview PDF too
    (R102), on the sheet `overview_paper`; `pdf`, `paper`: also the PDF for print (R91);
    `labels`: also the label list (R142); `dot_retry`: a drawing whose Graphviz `dot` was stopped
    at its time limit is tried once more (the command line, R200; Export project, R226; a
    callable is asked when it happens, `export_items`). A
    current harness whose last export did not make an asked PDF or label list is exported.
    Never raises for one harness: the problem is in `error`."""
    if not item.readable:
        return ItemDone(item, error=f"cannot be read: {'; '.join(item.notes)}")
    missing = (
        (pdf and not has_pdf(item))
        or (overview_pdf and not has_overview(item))
        or (labels and not has_labels(item))
    )
    if not every and not item.needed and not missing:
        done = ItemDone(item, skipped=True)
        if rules and item.view is not None:
            from hds.drc import release_check, run_drc
            from hds.export import rule_counts

            report = run_drc(item.view)
            done.rules = rule_counts(report)
            done.release = release_check(item.view, report)
        return done
    try:
        result = export_harness(
            item.yml,
            item.out_dir,
            config_dir=config,
            view=None if fresh else item.view,
            force=force,
            overview_pdf=overview_pdf,
            pdf=pdf,
            paper=paper,
            overview_paper=overview_paper,
            labels=labels,
            dot_retry=dot_retry,
        )
    except Exception as exc:  # one harness that fails does not stop the others
        return ItemDone(item, error=f"failed: {' '.join(str(exc).split())}")
    return ItemDone(item, result=result, unnamed_overview=result.unnamed_overview)


class _RetryCount:
    """The second tries of a stopped `dot` in an export of several harnesses, as one after
    another takes them (CHKH-02, R226): a harness tries again while fewer than
    `DOT_RETRY_HARNESSES` harnesses before it were stopped on both tries. A harness whose `dot`
    stops waits for the harnesses before it, so the answer is the one of an export one at a time
    (it waited at least the time limit of `dot` already)."""

    def __init__(self, n: int) -> None:
        self._asked: list[bool | None] = [None] * n  # what each harness was told, if it asked
        self._done: list[ItemDone | None] = [None] * n
        self._changed = threading.Condition()

    def twice_before(self, k: int) -> int:
        """The harnesses before the `k`-th whose drawing was stopped on both tries (all known)."""
        return sum(
            1
            for asked, done in zip(self._asked[:k], self._done[:k], strict=True)
            if asked and done is not None and done.result is not None and done.result.dot_stopped
        )

    def ask(self, k: int) -> bool:
        """Whether the `k`-th harness tries its stopped drawing once more."""
        with self._changed:
            self._changed.wait_for(lambda: all(d is not None for d in self._done[:k]))
            self._asked[k] = self.twice_before(k) < DOT_RETRY_HARNESSES
            return self._asked[k] is True

    def done(self, k: int, item: ItemDone) -> None:
        with self._changed:
            self._done[k] = item
            self._changed.notify_all()

    def tried_again(self, k: int) -> bool:
        """Whether the `k`-th harness was told to try again (it asked, or would have been)."""
        asked = self._asked[k]
        return self.twice_before(k) < DOT_RETRY_HARNESSES if asked is None else asked


@dataclass(frozen=True)
class Exported:
    """One harness of `export_items`: what was done, and whether it was (or would have been)
    told to try a stopped drawing again (the count of `DOT_RETRY_HARNESSES`)."""

    done: ItemDone
    retry: bool


def _wireviz_names(stem: str) -> set[str]:
    """The files that WireViz writes for the harness `stem`, also for a while only (the Graphviz
    sources `<stem>` and `<stem>.tmp`, the drawing `<stem>.tmp.svg` before it is moved), and the
    other outputs of an export."""
    from hds.provenance import OPTIONAL_SUFFIXES

    ends = ("", ".tmp", ".tmp.svg", *RENDER_SUFFIXES, *OPTIONAL_SUFFIXES)
    return {f"{stem}{end}" for end in ends}


def wireviz_clashes(items: Sequence[ProjectItem]) -> dict[int, list[int]]:
    """For each of `items` whose files clash with those of harnesses before it in the same
    output folder (`X.yml` draws through `X.tmp.svg`, the drawing of `X.tmp.yml`, V645-S-04):
    its number and theirs. `export_items` starts such a harness only after those ended."""
    seen: dict[tuple[str, str], list[int]] = {}
    found: dict[int, list[int]] = {}
    for k, item in enumerate(items):
        folder = os.path.normcase(str(item.out_dir.resolve()))
        keys = [(folder, name) for name in _wireviz_names(item.stem)]
        before = sorted({j for key in keys for j in seen.get(key, ())})
        if before:
            found[k] = before
        for key in keys:
            seen.setdefault(key, []).append(k)
    return found


def export_items(
    items: Sequence[ProjectItem],
    *,
    threads: int | None = None,
    started: Callable[[int, ProjectItem], None] | None = None,
    dot_retry: bool = True,
    export: Callable[..., ItemDone] | None = None,
    stop: threading.Event | None = None,
    **options: Any,
) -> Iterator[Exported]:
    """`export(item, **options)` (default `export_item`) of each of `items`, by `threads`
    threads at a time
    (default `export_threads()`), in the order of `items` (SPD-07). Each harness is exported as
    alone: its files and its messages are the ones of an export one after another. A harness
    whose files clash with those of one before it (`wireviz_clashes`, V645-S-04) starts after
    that one ended. With
    `dot_retry`, a stopped drawing is tried once more until `DOT_RETRY_HARNESSES` harnesses
    before it were stopped on both tries (CHKH-02). `started(k, item)` is called from the thread
    that starts the `k`-th harness. The context of the caller (a `folder_run` of the rules) is
    the one of each thread. Once `stop` is set, no other harness starts: each one left is given
    as `stopped` (V645-S-06); the ones that run end as they are. The output folders are locked
    for the whole run (`hds.export.locked_folders`, V645-S-05; one that does not exist yet is
    made first): ExportBusy on the first
    `next()` when another export writes into one. Closing the iterator early waits for the
    harnesses that run."""
    from hds.export import holding_locks, locked_folders

    count = _RetryCount(len(items))
    context = contextvars.copy_context()
    clashes = wireviz_clashes(items)
    ended = [threading.Event() for _ in items]

    def one(k: int, item: ProjectItem) -> ItemDone:
        try:
            for j in clashes.get(k, ()):
                ended[j].wait()
            if stop is not None and stop.is_set():
                done = ItemDone(item, stopped=True)
                count.done(k, done)
                return done
            if started is not None:
                started(k, item)
            retry: bool | Callable[[], bool] = (lambda: count.ask(k)) if dot_retry else False
            try:
                call: Callable[..., ItemDone] = export or export_item
                done = context.copy().run(call, item, dot_retry=retry, **options)
            except BaseException:
                count.done(k, ItemDone(item, error="failed"))  # never leaves the others waiting
                raise
            count.done(k, done)
            return done
        finally:
            ended[k].set()

    n = max(1, threads if threads is not None else export_threads())
    folders = {i.out_dir for i in items if i.readable}
    for folder in folders:  # a new output folder is locked too, before a thread makes it
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass  # the export of each harness names the folder in plain words
    with locked_folders(*folders) as held:
        holding_locks(context, held)
        with ThreadPoolExecutor(n, thread_name_prefix="hds-export") as pool:
            futures: list[Future[ItemDone]] = [
                pool.submit(one, k, item) for k, item in enumerate(items)
            ]
            try:
                for k, future in enumerate(futures):
                    while not future.done():  # a Ctrl+C is handled between two waits
                        wait([future], timeout=WAIT_STEP)
                    done = future.result()
                    yield Exported(done, dot_retry and count.tried_again(k))
            finally:
                for future in futures:
                    future.cancel()


__all__ = [
    "CANNOT_READ",
    "CURRENT",
    "DOT_RETRY_HARNESSES",
    "EXPORT_THREADS",
    "STOPPED_LINE",
    "FAILED",
    "KEPT_PLAN_NO_OVERVIEW",
    "MISSING",
    "MODIFIED",
    "NOT_EXPORTED",
    "STALE",
    "UNREADABLE",
    "Exported",
    "ItemDone",
    "ProjectError",
    "ProjectItem",
    "ProjectListing",
    "export_item",
    "export_items",
    "export_threads",
    "has_labels",
    "has_overview",
    "has_pdf",
    "harness_files",
    "list_project",
    "names_overview",
    "wireviz_clashes",
]
