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
`force` the old plan is kept as `<stem>.results-<date>.ods` (HF3-04), as one export does.

The harnesses are exported one after another; one that fails does not stop the others."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from hds.export import ExportResult, export_harness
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
)
from hds.provenance import check_outputs, provenance_path, read_provenance, view_inputs

if TYPE_CHECKING:
    from hds.adapter import HarnessView

#: the state of a harness that cannot be read (its outputs are not looked at)
CANNOT_READ = "cannot be read"


@dataclass(frozen=True)
class ProjectItem:
    """One harness of the folder: where its outputs go, their state (the words of `drc
    --project`: `current`, `stale`, `modified`, `missing`, `check failed`, `not exported`,
    `unreadable`, or `cannot be read`) and why. `filled` counts the written test results of its
    plan, `changed` the outputs that an export would replace (changed after the last export, or
    the plan with written results), `errors` the open rule errors of the last export (None: not
    known)."""

    yml: Path
    out_dir: Path
    state: str
    notes: tuple[str, ...] = ()
    view: HarnessView | None = None
    filled: int = 0
    changed: tuple[str, ...] = ()
    errors: int | None = None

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

    @property
    def guarded(self) -> bool:
        """True when an export replaces outputs that were changed after the last export or a plan
        with written test results (it needs `force`)."""
        return bool(self.changed)


@dataclass
class ItemDone:
    """What the export of one item did. `result` is None when it was skipped (`skipped`), could
    not be read, or stopped (`error`)."""

    item: ProjectItem
    result: ExportResult | None = None
    skipped: bool = False
    error: str | None = None
    rules: dict[str, int] | None = None  # the counts of a skipped harness, when they were run
    release: Any = None  # the release check of a skipped harness, when it was run

    @property
    def failed(self) -> bool:
        """True when the harness could not be read or exported, the export refused to replace a
        changed output, a step failed or the plan check failed."""
        if self.skipped:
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
        open errors` ... (one line, the file name first)."""
        name = self.item.file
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
        text = f"{name}: wrote {len(r.files)} file{'' if len(r.files) == 1 else 's'}{where}"
        if r.failed:
            text += "; failed: " + "; ".join(r.failed)
        if r.plan_problems:
            text += "; plan check failed: " + "; ".join(r.plan_problems)
        if r.kept is not None:
            text += f"; kept the old plan as {r.kept.name}"
        return text + _errors(self.open_errors)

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
        not_run = [i.file for i in self.items if all(d.item.file != i.file for d in done)]
        not_run = [f for f in not_run if f not in unsaved]
        n = len(self.items)
        parts = [f"Exported {len(wrote)} of {n} harness{'' if n == 1 else 'es'}"]
        if skipped:
            parts.append(f"{len(skipped)} current, skipped")
        if failed:
            parts.append(f"{len(failed)} failed{listed(failed)}")
        if unsaved:
            parts.append(f"{len(unsaved)} not exported, unsaved changes{listed(unsaved)}")
        if not_run:
            parts.append(f"{len(not_run)} not chosen{listed(not_run)}")
        errors = sum(d.open_errors for d in done)
        if errors:
            parts.append(f"{errors} open rule error{'' if errors == 1 else 's'}")
        return "; ".join(parts) + "."


# ---- listing ------------------------------------------------------------------------------------
def _state(view: HarnessView, out_dir: Path) -> tuple[str, tuple[str, ...], tuple[str, ...], int]:
    """The state of the outputs of `view` in `out_dir`, the reasons, the outputs that an export
    would replace, and the written test results of the plan."""
    filled = written_results(plan_path(out_dir, view.name)) or 0
    prov = provenance_path(out_dir, view.name)
    plan_name = plan_path(out_dir, view.name).name
    if not prov.is_file():
        return NOT_EXPORTED, (), ((plan_name,) if filled else ()), filled
    try:
        check = check_outputs(prov, view_inputs(view))
    except (OSError, ValueError) as exc:
        return UNREADABLE, (" ".join(str(exc).split()),), (), filled
    notes = [*check.reasons, *check.failed]
    changed = list(check.modified)
    if filled and plan_name not in changed:
        changed.append(plan_name)  # written results are protected also when the bytes match
    by_hand = [f for f in check.modified if not (f == plan_name and filled)]
    if by_hand:
        notes.append(f"changed after the export: {', '.join(by_hand)}")
    if check.missing:
        notes.append(f"missing: {', '.join(check.missing)}")
    if by_hand:
        state = MODIFIED
    elif check.missing:
        state = MISSING
    elif check.reasons or check.stale:
        state = STALE
    elif check.failed:
        state = FAILED
    else:
        state = CURRENT  # a filled-in plan alone is test records, not a stale output
    return state, tuple(notes), tuple(changed), filled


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
        state, notes, changed, filled = _state(view, out_dir)
        items.append(
            ProjectItem(
                p,
                out_dir,
                state,
                notes,
                view,
                filled,
                changed,
                _errors_at_export(out_dir, p.stem),
            )
        )
    return ProjectListing(root, conf, tuple(items))


# ---- export -------------------------------------------------------------------------------------
def export_item(
    item: ProjectItem,
    *,
    config: Path | None = None,
    force: bool = False,
    every: bool = False,
    rules: bool = False,
    fresh: bool = False,
) -> ItemDone:
    """Export one harness (`hds.export.export_harness`) unless its outputs are current (`every`
    exports it anyway). `force` replaces outputs changed after the last export (a filled-in plan
    is kept as a dated copy). `rules` runs the design rules and the release check of a skipped
    harness too (`--strict`, `--release`). `fresh` reads the harness again (the Workbench: files
    may have changed since the list was made). Never raises for one harness: the problem is in
    `error`."""
    if not item.readable:
        return ItemDone(item, error=f"cannot be read: {'; '.join(item.notes)}")
    if not every and not item.needed:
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
        )
    except Exception as exc:  # one harness that fails does not stop the others
        return ItemDone(item, error=f"failed: {' '.join(str(exc).split())}")
    return ItemDone(item, result=result)


__all__ = [
    "CANNOT_READ",
    "CURRENT",
    "FAILED",
    "MISSING",
    "MODIFIED",
    "NOT_EXPORTED",
    "STALE",
    "UNREADABLE",
    "ItemDone",
    "ProjectError",
    "ProjectItem",
    "ProjectListing",
    "export_item",
    "harness_files",
    "list_project",
]
