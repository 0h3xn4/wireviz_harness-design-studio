# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The commands on one harness file: render, drc, plan, export, schema, diff, verify and
rename-connector (config and import-parts are in `config_commands`)."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

from hds.cli.base import (
    FAIL,
    OK,
    PROG,
    USAGE,
    UsageError,
    _err,
    _harness_config,
    _input,
    _out,
)
from hds.export import DEFAULT_FORMATS, RENDER_FORMATS, render_files

# the papers of `export --pdf` (`hds.harness_pdf.SHEETS`)
SHEET_NAMES = ("A0", "A1", "A2", "A3", "A4")

if TYPE_CHECKING:
    from hds.adapter import HarnessView


def _formats(text: str) -> tuple[str, ...]:
    out: list[str] = []
    for f in (x.strip().lower() for x in text.split(",")):
        if not f:
            continue
        if f not in RENDER_FORMATS:
            raise UsageError(f"Unknown format '{f}'; use {', '.join(RENDER_FORMATS)}.")
        if f not in out:
            out.append(f)
    if not out:
        raise UsageError("Give at least one format.")
    return tuple(out)


def _config_of(args: argparse.Namespace, say: Callable[[str], None] | None = None) -> Path | None:
    """The config folder of the harness `args.file` (`_harness_config`). With `say`, a folder
    taken by default is named first: "config folder: config (next to the harness; --config
    none for none)"."""
    folder, default = _harness_config(args.config, _input(args.file))
    if default and folder is not None and say is not None:
        say(DEFAULT_CONFIG_LINE.format(folder=folder))
    return folder


DEFAULT_CONFIG_LINE = "config folder: {folder} (next to the harness; --config none for none)"


def _view(args: argparse.Namespace, say: Callable[[str], None] | None = None) -> HarnessView:
    from hds.adapter import load_harness

    meta = args.meta
    if meta is not None and not Path(meta).is_file():
        raise FileNotFoundError(f"There is no meta file {meta}.")
    return load_harness(_input(args.file), meta, _config_of(args, say))


# ---- commands -----------------------------------------------------------------------------------
def cmd_render(args: argparse.Namespace) -> int:
    yml = _input(args.file)
    formats = _formats(args.format)
    out_dir = Path(args.output) if args.output else yml.parent
    for p in render_files(yml, out_dir, formats):
        _out(f"wrote {p}")
    return OK


def cmd_drc(args: argparse.Namespace) -> int:
    from hds.drc import connector_hash, run_drc

    if args.project is not None:
        return drc_project(args)
    if args.file is None:
        raise UsageError("Give the harness file, or --project DIR for the status table.")
    if args.export is not None or args.outputs is not None or args.to_fill_in is not None:
        raise UsageError("--export, --outputs and --to-fill-in go with --project only.")
    if args.since is not None and not args.release:
        raise UsageError("--since goes with --release.")
    if args.connector_hash is not None and args.release:
        raise UsageError("--connector-hash does not go with --release.")
    view = _view(args, _err)
    if args.connector_hash is not None:  # print the hash a person records; run no rule
        cid = args.connector_hash
        try:
            digest = connector_hash(view, cid)
        except KeyError:
            raise UsageError(f"There is no connector {cid} in {view.name}.") from None
        _out(f"connectors.{cid}.checked_sha256: {digest}")
        return OK
    report = run_drc(view)
    if args.release:
        return drc_release(args, view, report)
    if args.json:
        _out(json.dumps(report.to_dict(), indent=2, ensure_ascii=False))
    else:
        _out(report.to_text())
    return OK if report.ok else FAIL


def drc_release(args: argparse.Namespace, view: HarnessView, report: Any) -> int:
    """`drc --release`: the rule report, then the release blockers (and, with `--since REV`,
    what changed since that Git revision). Code 1 while a blocker is open. Writes nothing."""
    from hds.diff import diff_views, load_revision
    from hds.drc import release_check

    rc = release_check(view, report)
    since = None
    if args.since is not None:
        path = Path(args.file)
        folder = path.resolve().parent
        try:
            old = load_revision(args.since, f"./{path.name}", folder, folder)
        except (OSError, ValueError) as exc:
            _err(f"{PROG} drc: {exc}")
            return USAGE
        since = diff_views(old, view, f"{args.since}:{args.file}", args.file)
    if args.json:
        data = {**report.to_dict(), "release": rc.to_dict()}
        if since is not None:
            data["since"] = since.to_dict()
        _out(json.dumps(data, indent=2, ensure_ascii=False))
    else:
        text = report.to_text() + "\n" + rc.to_text()
        if since is not None:
            text += f"\nChanges since {args.since}:\n" + since.to_text()
        _out(text.rstrip("\n"))
    return OK if rc.ready else FAIL


def drc_project(args: argparse.Namespace) -> int:
    """`drc --project DIR`: the status table of the harnesses of a folder (`hds.project_status`),
    as text or JSON, or written with `--export`. Code 1 when a harness has an open error (with
    `--release`: an open release blocker) or cannot be read. Writes nothing next to the
    harnesses."""
    from hds.project_status import read_status, write_status

    if args.file is not None:
        raise UsageError("Give a harness file or --project DIR, not both.")
    for given, name in (
        (args.meta, "--meta"),
        (args.connector_hash, "--connector-hash"),
        (args.since, "--since"),
    ):
        if given is not None:
            raise UsageError(f"{name} does not go with --project.")
    if args.json and args.export is not None:
        raise UsageError("--project prints JSON or writes --export FILE, not both.")
    if args.to_fill_in is not None:
        return drc_to_fill_in(args)
    from hds.block_verify import link_lines, with_redundant

    status = read_status(args.project, args.config, args.outputs, link_lines)
    status = with_redundant(status, status.config)
    if args.export is not None:
        _out(f"wrote {write_status(status, args.export)}")
        _out(status.summary())
        if args.release:
            for r in status.rows:
                for b in r.blockers:
                    _err(f"release check: {r.file}: {b.line()}")
    elif args.json:
        sys.stdout.write(status.json())
    else:
        _out(status.to_text(release=args.release).rstrip("\n"))
    good = status.ready if args.release else status.ok
    return OK if good else FAIL


def drc_to_fill_in(args: argparse.Namespace) -> int:
    """`drc --project DIR --to-fill-in [FILE]`: the values still to fill in of the folder
    (`hds.open_values`, roadmap R157) as text or JSON, or written to FILE. It blocks nothing:
    code 0 with open values; code 1 only when a harness cannot be read (the list misses it)."""
    from hds.open_values import read_open_values, write_open_values

    for given, name in (
        (args.export, "--export"),
        (args.outputs, "--outputs"),
        (args.release or None, "--release"),
    ):
        if given is not None:
            raise UsageError(f"{name} does not go with --to-fill-in.")
    if args.json and args.to_fill_in:
        raise UsageError("--to-fill-in prints JSON or writes FILE, not both.")
    found = read_open_values(args.project, args.config)  # a missing folder: code 1
    if args.to_fill_in:
        _out(f"wrote {write_open_values(found, args.to_fill_in)}")
        _out(found.summary())
    elif args.json:
        sys.stdout.write(found.json())
    else:
        _out(found.to_text().rstrip("\n"))
    return OK if found.ok else FAIL


def _plan(view: HarnessView, out: Path) -> tuple[Path, list[str]]:
    from hds.ods import verify_plan, write_plan

    out.parent.mkdir(parents=True, exist_ok=True)
    path = write_plan(view, out)
    return path, list(verify_plan(path, view))


def cmd_plan(args: argparse.Namespace) -> int:
    from hds.ods import copy_name, keep_old_plan, written_results

    if args.project is not None:
        return plan_retest_project(args)
    if args.file is None:
        raise UsageError("Give the harness file, or --retest --project DIR.")
    if args.write:
        raise UsageError("--write goes with --retest --project only.")
    if args.retest:
        return plan_retest(args)
    if args.plan is not None:
        raise UsageError("--plan goes with --retest only.")
    view = _view(args, _out)
    out = Path(args.output) if args.output else Path(args.file).with_suffix(".ods")
    written = written_results(out)
    if written and not args.force:  # test records are never replaced without a word (HF3-01)
        _err(
            f"{PROG} plan: {out} holds {written} written test result{'' if written == 1 else 's'}; "
            "nothing written."
        )
        _err(
            f"{PROG} plan: give --force to replace it; the old plan with its results is then "
            f"kept as {copy_name(out).name}."
        )
        return FAIL
    kept = keep_old_plan(out)
    path, problems = _plan(view, out)
    if kept is not None:
        _out(f"kept a copy of the old plan as {kept}")
    _out(f"wrote {path}")
    _config_used(view)
    for p in problems:
        _err(f"plan check: {p}")
    return FAIL if problems else OK


def plan_retest(args: argparse.Namespace) -> int:
    """`plan FILE --retest`: the tests to repeat after a change, from the filled-in plan of the
    last export (or `--plan`) against the harness now (R168); writes a new `.ods` file and never
    the plan."""
    from hds.odf_read import OdsError
    from hds.ods import default_plan, outputs_folder, read_retest, retest_name, write_retest

    if args.force:
        raise UsageError("--retest does not go with --force: it writes no plan.")
    view = _view(args, _out)
    yml = Path(args.file)
    if args.plan is not None:
        plan, note = Path(args.plan), ""
    else:
        plan, note = default_plan(view, yml.parent)
    try:
        found = read_retest(view, plan, outputs_folder(yml.parent, view.name))
    except (OSError, OdsError) as exc:
        _err(f"{PROG} plan: {' '.join(str(exc).split())}")
        return FAIL
    _out(f"compared {yml.name} with {plan}" + (f" ({note})" if note else ""))
    for line in found.lines():
        _out(line)
    out = Path(args.output) if args.output else retest_name(plan, view.name)
    try:
        write_retest(found, out)
    except ValueError as exc:
        raise UsageError(str(exc)) from exc
    _out(f"wrote {out}")
    return OK


def plan_retest_project(args: argparse.Namespace) -> int:
    """`plan --retest --project DIR` (R180): the retest of every harness of the folder against
    the filled-in plan of its last export, one line each; `--write` writes the retest list of
    each harness that changed next to its plan. Code 1 when a harness or its plan cannot be
    read."""
    from hds.ods import read_project_retest

    if not args.retest:
        raise UsageError("--project goes with --retest: export --project writes the plans.")
    if args.file is not None:
        raise UsageError("Give a harness file or --project DIR, not both.")
    for given, name in ((args.meta, "--meta"), (args.plan, "--plan"), (args.output, "--output")):
        if given is not None:
            raise UsageError(f"{name} does not go with --project.")
    if args.force:
        raise UsageError("--retest does not go with --force: it writes no plan.")
    none = args.config is not None and args.config.lower() == "none"
    found = read_project_retest(args.project, None if none else args.config, no_config=none)
    for line in found.lines():
        _out(line)
    if args.write:
        for path in found.write():
            _out(f"wrote {path}")
    return FAIL if found.of("cannot be read") else OK


def _config_used(view: HarnessView) -> None:
    """Print which config files the harness used (the base files or those of its kind)."""
    from hds.config import config_lines, config_record

    for line in config_lines(config_record(view.config)):
        _out(line)


def export_check(args: argparse.Namespace) -> int:
    """`export --check`: compare the provenance file of the output folder with the inputs as
    they are now and with the outputs, and name the "no new row" warning (HF8-18). Draws nothing."""
    from hds.adapter import config_for
    from hds.export import check_lines
    from hds.meta import load_meta, meta_path_for
    from hds.provenance import check_outputs, input_files, provenance_path

    yml = _input(args.file)
    if args.meta is not None and not Path(args.meta).is_file():
        raise FileNotFoundError(f"There is no meta file {args.meta}.")
    meta = Path(args.meta) if args.meta is not None else meta_path_for(yml)
    sidecar = load_meta(meta)
    config = config_for(folder := _config_of(args, _out), sidecar)  # the files of its kind
    out_dir = Path(args.output) if args.output else yml.parent
    prov = provenance_path(out_dir, yml.stem)
    if not prov.is_file():
        _out(f"{prov}: there is no provenance file. Export first.")
        return FAIL
    result = check_outputs(prov, input_files(yml, meta, config, meta=sidecar))
    for line in check_lines(result, yml, out_dir, meta, folder, bool(sidecar.changes)):
        _out(line)
    return OK if result.ok else FAIL


def cmd_export(args: argparse.Namespace) -> int:
    from hds.export import export_harness

    _pdf_usage(args)
    if args.project is not None:
        return export_project(args)
    if args.file is None:
        raise UsageError("Give a harness file or --project DIR.")
    if args.all:
        raise UsageError("--all goes with --project only.")
    if args.check:
        if args.strict or args.force or args.release or args.overview_pdf or args.labels:
            raise UsageError(
                "--check does not go with --strict, --release, --force, --overview-pdf or --labels."
            )
        return export_check(args)
    view = _view(args, _out)
    yml = Path(args.file)
    out_dir = Path(args.output) if args.output else yml.parent
    result = export_harness(
        yml,
        out_dir,
        view=view,
        force=args.force,
        overview_pdf=args.overview_pdf,
        pdf=args.pdf,
        paper=_paper(args),
        overview_paper=_paper(args),
        labels=args.labels,
    )
    if result.refused:
        from hds.ods import written_results

        for name in result.refused:
            written = written_results(out_dir / name) if name == f"{yml.stem}.ods" else 0
            if written:
                _err(
                    f"{PROG} export: {out_dir / name} holds {written} written test "
                    f"result{'' if written == 1 else 's'}."
                )
            else:
                _err(f"{PROG} export: {out_dir / name} was changed after the last export.")
        _err(
            f"{PROG} export: nothing written. Export again with --force to replace the changed "
            "file(s); a plan that people filled in is then kept as "
            f"{yml.stem}.results-<date>.ods. Save a copy of any other changed file first."
        )
        if any(name == f"{yml.stem}.ods" for name in result.refused):
            _err(
                f"{PROG} export: `{PROG} plan {yml} --retest` lists the tests to repeat "
                "(new, changed and gone), before or after the export."
            )
        return FAIL
    if result.kept is not None:
        _out(f"kept a copy of the old plan as {result.kept}")
    for line in result.warnings:
        _err(line)
    _wrote_lines(result, yml.stem)
    _config_used(view)
    for problem in result.plan_problems:
        _err(f"plan check: {problem}")
    for f in result.failed:
        _err(f"{PROG} export: {f}")
    if result.rules is not None and result.open_errors:
        n = result.open_errors
        _err(
            f"design rules: {n} open error(s), see {out_dir / (yml.stem + '.drc.txt')}"
            + (" (--strict: code 1)" if args.strict else " (export goes on)")
        )
    if args.release and not export_release(result):
        return FAIL
    if not result.ok:
        return FAIL
    return FAIL if args.strict and result.open_errors else OK


def _pdf_usage(args: argparse.Namespace) -> None:
    """`--paper` goes with `--pdf` or `--overview-pdf`; `--check` writes no PDF (R91, VIS4-07)."""
    if args.paper is not None and not (args.pdf or args.overview_pdf):
        raise UsageError("--paper is the sheet of the PDF: give it with --pdf or --overview-pdf.")
    if args.check and args.pdf:
        raise UsageError("--check writes nothing: it does not go with --pdf.")


def _paper(args: argparse.Namespace) -> str:
    from hds.harness_pdf import DEFAULT_SHEET

    return str(args.paper or DEFAULT_SHEET)


def _wrote_lines(result: Any, stem: str) -> None:
    """`wrote ...` for each output; a plan kept (HF6-03) or rewritten (HF7-04) says so."""
    for p in result.outputs:
        _out(result.plan_line(p) or f"wrote {_wrote(p, result)}")


def _wrote(path: Path, result: Any) -> str:
    """The written file; the PDF for print with its paper, pages and smallest text (R91)."""
    sheet = result.sheet
    return sheet.line() if sheet is not None and path == sheet.path else str(path)


CARRIES = "the export carries them over into the new plan"  # HF7-04


def _project_check(listing: Any) -> int:
    """`export --project DIR --check`: the list only; code 1 when a harness needs an export or
    cannot be read. The harnesses that cannot be read are named apart from those that need an
    export, and a plan with written test results says that the export needs `--force` (HF5-18),
    unless the export carries them over into the new plan (a change of the change register only,
    HF7-04: the decision of `export`)."""
    for item in listing.items:
        notes = list(item.notes)
        if item.needed and (item.filled or item.typed):
            notes.append(item.plan_note(CARRIES))
        why = f" ({'; '.join(notes)})" if notes else ""
        _out(f"{item.file}: {item.state}{why}")
    n = len(listing.items)
    need = [i.file for i in listing.items if i.needed]
    unreadable = [i.file for i in listing.items if not i.readable]
    if not need and not unreadable:
        _out(f"All {n} harness(es) are current{listing.unmoved_note()}.")
        return OK
    parts = []
    if need:
        parts.append(f"{len(need)} of {n} harness(es) need an export: {', '.join(need)}")
    if unreadable:
        parts.append(f"{len(unreadable)} cannot be read: {', '.join(unreadable)}")
    current = n - len(need) - len(unreadable)
    _out("; ".join(parts) + f". {current} of {n} are current{listing.unmoved_note()}.")
    return FAIL


def export_project(args: argparse.Namespace) -> int:
    """`export --project DIR`: export each harness of the folder whose outputs are not current
    (`hds.project_export`), one line each, then a summary. Code 1 when one could not be read or
    exported or refused to replace a changed output (and with `--strict` / `--release` as for
    one file, over every harness of the folder)."""
    from hds.project_export import ProjectError, export_item, list_project

    if args.file is not None:
        raise UsageError("Give a harness file or --project DIR, not both.")
    if args.meta is not None:
        raise UsageError("--meta does not go with --project: each harness has its own sidecar.")
    if args.check and (
        args.strict or args.force or args.release or args.all or args.overview_pdf or args.labels
    ):
        raise UsageError(
            "--check does not go with --strict, --release, --force, --all, --overview-pdf or "
            "--labels."
        )
    try:
        listing = list_project(args.project, args.config, args.output)
    except ProjectError as exc:
        _err(f"{PROG} export: {exc}")
        return USAGE
    if args.check:
        return _project_check(listing)
    _out(f"config folder: {listing.config}" if listing.config else "config folder: none")
    done = []
    for item in listing.items:
        d = export_item(
            item,
            config=listing.config,
            force=args.force,
            every=args.all,
            rules=args.strict or args.release,
            overview_pdf=args.overview_pdf,
            pdf=args.pdf,
            paper=_paper(args),
            overview_paper=_paper(args),
            labels=args.labels,
        )
        done.append(d)
        (_err if d.failed else _out)(d.line(listing.folder))
        if d.result is not None:
            for line in d.result.warnings:
                _err(f"  {line}")
    _out(listing.summary(done))
    if any(d.result is not None and d.result.refused for d in done):
        _err(
            f"{PROG} export: export again with --force to replace the changed file(s); a plan "
            "that people filled in is then kept as <stem>.results-<date>.ods. Save a copy of any "
            "other changed file first."
        )
    bad = any(d.failed for d in done)
    if args.strict and any(d.open_errors for d in done):
        _err("design rules: open errors (--strict: code 1)")
        bad = True
    if args.release and not _project_release(done):
        bad = True
    return FAIL if bad else OK


def _project_release(done: Sequence[Any]) -> bool:
    """`export --project --release`: print the open release blockers of every harness (exported
    or skipped). False while one is open or the rules of an exported harness did not run."""
    good = True
    for d in done:
        rc = d.release_check
        if rc is None and not d.failed:
            _err(f"release check: {d.item.file}: the design rules did not run")
            good = False
        elif rc is not None and not rc.ready:
            for b in rc.blockers:
                _err(f"release check: {d.item.file}: {b.line()}")
            good = False
    return good


def export_release(result: Any) -> bool:
    """`export --release`: print the open release blockers. False while one is open, or when
    the rules could not run."""
    rc = result.release
    if rc is None:
        _err("release check: the design rules did not run, so the release check cannot pass")
        return False
    if not rc.ready:
        _err(f"release check: {len(rc.blockers)} blocker(s) (--release: code 1)")
        for b in rc.blockers:
            _err(f"  {b.line()}")
    return bool(rc.ready)


def cmd_schema(args: argparse.Namespace) -> int:
    from hds.schema import write_schemas

    for p in write_schemas(Path(args.out), Path.cwd()):
        _out(f"wrote {p}")
    return OK


def _diff_side(arg: str) -> tuple[HarnessView, str]:
    """A harness for `diff`: a file, or `REV:PATH` (a file of a Git revision)."""
    from hds.diff import load_file, load_revision, split_rev

    rev = split_rev(arg)
    if rev is None:
        return load_file(Path(arg)), arg
    return load_revision(rev[0], rev[1], Path.cwd()), arg


def _diff_project(args: argparse.Namespace) -> int:
    """`diff --project DIR --rev REV` (R181): what changed in the project since the revision
    (`hds.project_diff`). Code 0 when nothing changed, 1 for changes, 2 as `diff`."""
    from hds.project_diff import SUFFIXES, read_project_diff, write_project_diff

    if args.old is not None or args.new is not None:
        raise UsageError("give --project DIR and --rev REV, without a file.")
    if args.rev is None:
        raise UsageError("--project needs --rev REV (a tag, a branch or a commit).")
    if args.export and Path(args.export).suffix.lower() not in SUFFIXES:
        raise UsageError(f"{Path(args.export).name}: diff writes an .ods, .csv or .txt file.")
    try:
        result = read_project_diff(Path(args.project), args.rev)
        if args.export:  # on stderr with --format json, so that stdout stays JSON
            wrote = f"wrote {write_project_diff(result, args.export)}"
            (_err if args.format == "json" else _out)(wrote)
    except (OSError, ValueError) as exc:  # GitError, ProjectDiffError: 1 means "changed"
        _err(f"{PROG} diff: {exc}")
        return USAGE
    _out(result.json().rstrip("\n") if args.format == "json" else result.text().rstrip("\n"))
    return FAIL if result.changed else OK


def cmd_diff(args: argparse.Namespace) -> int:
    from hds.diff import diff_views, load_file, load_revision

    if args.project is not None:
        return _diff_project(args)
    if args.export is not None:
        raise UsageError("--export goes with --project DIR --rev REV.")
    if args.old is None:
        raise UsageError("give OLD and NEW, --rev REV and one file, or --project DIR --rev REV.")
    if args.rev is not None and args.new is not None:
        raise UsageError("give one file with --rev, or OLD and NEW without --rev.")
    if args.rev is None and args.new is None:
        raise UsageError("give OLD and NEW, or --rev REV and one file.")
    try:
        if args.rev is not None:
            path = Path(args.old)
            new, new_name = load_file(path), args.old
            folder = path.resolve().parent
            old = load_revision(args.rev, f"./{path.name}", folder, folder)
            old_name = f"{args.rev}:{args.old}"
        else:
            old, old_name = _diff_side(args.old)
            new, new_name = _diff_side(args.new)
    except (OSError, ValueError) as exc:  # 1 means "different", so a read error is 2
        _err(f"{PROG} diff: {exc}")
        return USAGE
    result = diff_views(old, new, old_name, new_name)
    if args.format == "json":
        _out(json.dumps(result.to_dict(), indent=2, ensure_ascii=False))
    else:
        _out(result.to_text())
    return OK if result.equal else FAIL


def cmd_verify(args: argparse.Namespace) -> int:
    """`verify --against`: compare the harness with an ICD wire list or a KiCad netlist. Code 0
    when it matches, 1 for differences, 2 for wrong use or a file that it cannot read (as
    `diff`). Writes nothing."""
    from hds.config import library_kicad
    from hds.verify_icd import verify

    try:
        view = _view(args, _err)
        result = verify(view, args.against, library_kicad(_config_of(args)))
    except (OSError, ValueError) as exc:  # 1 means "different", so a read error is 2
        _err(f"{PROG} verify: {exc}")
        return USAGE
    _out(result.to_json() if args.format == "json" else result.to_text())
    return OK if result.ok else FAIL


# ---- the parser ---------------------------------------------------------------------------------
def _harness_args(p: argparse.ArgumentParser, optional: bool = False) -> None:
    p.add_argument("file", nargs="?" if optional else None, help="the WireViz .yml file")
    p.add_argument("--meta", help="the sidecar (default: <file>.meta.yaml next to it)")
    p.add_argument(
        "--config",
        help="the config folder (default: config/ next to the harness when it exists; "
        "--config none: no config folder)",
    )


def add_harness_parsers(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """The commands on one harness file: render, drc, plan and export."""
    p = sub.add_parser("render", help="diagram, BOM and HTML page from wireviz.parse()")
    p.add_argument("file", help="the WireViz .yml file")
    p.add_argument("-o", "--output", help="output folder (default: next to the file)")
    p.add_argument(
        "--format",
        default=",".join(DEFAULT_FORMATS),
        help=f"comma list of {', '.join(RENDER_FORMATS)} (default: %(default)s)",
    )
    p.set_defaults(fn=cmd_render)

    p = sub.add_parser("drc", help="check the design rules; the status table of a folder")
    p.add_argument("file", nargs="?", help="the WireViz .yml file")
    p.add_argument("--meta", help="the sidecar (default: <file>.meta.yaml next to it)")
    p.add_argument(
        "--config",
        help="the config folder (default: config/ next to the harness file, or in DIR with "
        "--project, when it exists; --config none: no config folder)",
    )
    p.add_argument("--json", action="store_true", help="the report as JSON")
    p.add_argument(
        "--connector-hash",
        metavar="ID",
        help="print the hash that a check of connector ID covers (to record it); run no rule",
    )
    p.add_argument(
        "--release",
        action="store_true",
        help="also list the release blockers; exit with code 1 while one is open",
    )
    p.add_argument(
        "--since",
        metavar="REV",
        help="with --release: also list what changed since the file of Git revision REV",
    )
    p.add_argument(
        "--project",
        metavar="DIR",
        help="the status table of the harnesses of this folder (errors, blockers, outputs)",
    )
    p.add_argument(
        "--outputs",
        metavar="DIR",
        help="with --project: the folder of the exported outputs (default: for each harness, the "
        "folder of its last export)",
    )
    p.add_argument(
        "--export", metavar="FILE", help="with --project: write the table to .ods, .csv or .tsv"
    )
    p.add_argument(
        "--to-fill-in",
        metavar="FILE",
        nargs="?",
        const="",
        help="with --project: list the values still to fill in (the plan cells that read "
        "'to fill in' and the rules not checked for a missing value); FILE: write .ods, .csv or "
        ".tsv",
    )
    p.set_defaults(fn=cmd_drc)

    p = sub.add_parser(
        "plan", help="write the harness plan (.ods) and verify it; or the tests to repeat"
    )
    _harness_args(p, optional=True)
    p.add_argument(
        "--project",
        metavar="DIR",
        help="with --retest: the tests to repeat of every harness of the folder, one line each",
    )
    p.add_argument(
        "--write",
        action="store_true",
        help="with --retest --project: write the retest list of each harness that changed next "
        "to its plan",
    )
    p.add_argument(
        "-o",
        "--output",
        help="the .ods file (default: <file>.ods; with --retest <stem>.retest-<date>.ods next "
        "to the plan compared)",
    )
    p.add_argument(
        "--force",
        action="store_true",
        help="replace a plan that holds written test results (a dated copy of it is kept)",
    )
    p.add_argument(
        "--retest",
        action="store_true",
        help="list the tests to repeat after a change: the new, changed and gone tests of the "
        "harness against its filled-in plan, and the unchanged ones with their results; "
        "writes a new .ods file, not the plan",
    )
    p.add_argument(
        "--plan",
        metavar="PLAN",
        help="with --retest: the filled-in plan to compare (default: <stem>.ods of the folder "
        "of the last export, or the copy <stem>.results-<date>.ods that the export kept)",
    )
    p.set_defaults(fn=cmd_plan)

    p = sub.add_parser(
        "export", help="diagram, BOM, harness plan, rule report and provenance in one go"
    )
    p.add_argument("file", nargs="?", help="the WireViz .yml file")
    p.add_argument("--meta", help="the sidecar (default: <file>.meta.yaml next to it)")
    p.add_argument(
        "--config",
        help="the config folder (default: config/ next to the harness file, or in DIR with "
        "--project, when it exists; --config none: no config folder)",
    )
    p.add_argument(
        "-o",
        "--output",
        help="output folder (default: next to the file; with --project: the folder of the last "
        "export of each harness)",
    )
    p.add_argument(
        "--project",
        metavar="DIR",
        help="export every harness of this folder whose outputs are not current",
    )
    p.add_argument(
        "--all",
        action="store_true",
        help="with --project: export the harnesses whose outputs are current too",
    )
    p.add_argument(
        "--check",
        action="store_true",
        help="write nothing; list the outputs that are stale, modified or missing",
    )
    p.add_argument(
        "--strict",
        action="store_true",
        help="exit with code 1 when the design rules have an open error (the outputs are made)",
    )
    p.add_argument(
        "--release",
        action="store_true",
        help="exit with code 1 while a release blocker is open (the outputs are made)",
    )
    p.add_argument(
        "--force",
        action="store_true",
        help="replace outputs that were changed after the last export (a filled-in plan)",
    )
    p.add_argument(
        "--pdf",
        action="store_true",
        help="also write <file>.pdf for the cable maker: the WireViz drawing and BOM on a sheet "
        "with a title frame (landscape, portrait for a tall drawing, split over sheets at its "
        "natural size when it does not fit), page n of m and the smallest text size",
    )
    p.add_argument(
        "--paper",
        choices=SHEET_NAMES,
        help="the sheet of the PDF and of the overview PDF (default: A3; A1 or A0 give a "
        "drawing of many wires larger text)",
    )
    p.add_argument(
        "--overview-pdf",
        action="store_true",
        help="also write the connection overview <file>.overview.pdf (one page, A3 unless "
        "--paper: the wires grouped by end pair and role class, the joints, the connector "
        "labels, item numbers and pin faces); the plan names it",
    )
    p.add_argument(
        "--labels",
        action="store_true",
        help="also write the label list <file>.labels.csv for a label printer: one row per "
        "label of the Labels sheet of the plan (Harness, Item, Kind, End, At, Label, Count); "
        "labels not filled in are left out with a warning",
    )
    p.set_defaults(fn=cmd_export)


def add_compare_parsers(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """The commands that compare a harness: schema, diff and verify."""
    p = sub.add_parser("schema", help="write JSON Schemas of the sidecar and the config files")
    p.add_argument(
        "--out", default="schemas", help="the folder for the schemas (default: %(default)s)"
    )
    p.set_defaults(fn=cmd_schema)

    p = sub.add_parser("diff", help="list what changed between two harnesses and sidecars")
    p.add_argument(
        "old", nargs="?", help="the old .yml file, or REV:PATH (a file of a Git revision)"
    )
    p.add_argument("new", nargs="?", help="the new .yml file, or REV:PATH")
    p.add_argument("--rev", metavar="REV", help="compare the file with its version in Git REV")
    p.add_argument(
        "--project",
        metavar="DIR",
        help="with --rev: what changed in the whole project folder since REV (harnesses, "
        "sidecars, the block diagram, the change register rows added)",
    )
    p.add_argument(
        "--export",
        metavar="FILE",
        help="with --project: also write the list to FILE (.ods, .csv or .txt)",
    )
    p.add_argument(
        "--format", choices=("text", "json"), default="text", help="text (default) or json"
    )
    p.set_defaults(fn=cmd_diff)

    p = sub.add_parser(
        "verify", help="check the harness against an ICD wire list (crossed, missing, extra wires)"
    )
    _harness_args(p)
    p.add_argument(
        "--against",
        required=True,
        metavar="ICD",
        help="the ICD: a .csv, .tsv, .xlsx or .ods wire list, or a KiCad netlist (.net)",
    )
    p.add_argument("--format", choices=("text", "json"), default="text")
    p.set_defaults(fn=cmd_verify)


def cmd_rename_connector(args: argparse.Namespace) -> int:
    """`rename-connector HARNESS OLD NEW`: connector OLD of the harness gets the name NEW (in
    its `.yml` and its sidecar), and each `mates_connector: OLD` of the other sidecars of the
    folder that names this harness (`mates_harness`) with it (not with --only-here). The list
    comes first; --dry-run writes nothing (roadmap R43)."""
    from hds import project_rename
    from hds.yaml_writer import HarnessDoc

    path = Path(args.harness)
    if not path.is_file():
        raise FileNotFoundError(f"There is no harness {path}.")
    doc = HarnessDoc.load(path)
    old, new = args.old, args.new.strip()
    if old not in doc.connectors:
        raise UsageError(f"{path.name} has no connector {old}.")
    doc.rename_connector(old, new)
    if new == old:
        _out("nothing to change")
        return OK
    _out(f"{path.name}: connector {old} -> {new}")
    plan = (
        project_rename.Plan()
        if args.only_here
        else project_rename.plan_connector(path.parent, path.stem, old, new)
    )
    for line in plan.lines:
        _out(line)
    if args.only_here:
        _out("--only-here: the other sidecars are left as they are")
    if args.dry_run:
        _out("dry run: nothing written")
        return OK
    doc.save(path)
    project_rename.apply(plan)
    return OK


def add_rename_connector_parser(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """The command `rename-connector`."""
    p = sub.add_parser(
        "rename-connector",
        help="rename a connector of a harness, and each mates_connector of the other sidecars "
        "of the folder that names it (mates_harness; the list comes first)",
    )
    p.add_argument("harness", metavar="HARNESS", help="the harness .yml")
    p.add_argument("old", metavar="OLD", help="the name of the connector now")
    p.add_argument("new", metavar="NEW", help="its new name")
    p.add_argument(
        "--only-here",
        action="store_true",
        help="rename in this harness only; the other sidecars keep the old name",
    )
    p.add_argument("--dry-run", action="store_true", help="show what would change only")
    p.set_defaults(fn=cmd_rename_connector)
