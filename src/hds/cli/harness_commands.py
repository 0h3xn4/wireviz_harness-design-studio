# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The commands on one harness file: render, drc, plan, export, config, import-parts, schema,
diff and verify."""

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
    if args.export is not None or args.outputs is not None:
        raise UsageError("--export and --outputs go with --project only.")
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


def _plan(view: HarnessView, out: Path) -> tuple[Path, list[str]]:
    from hds.ods import verify_plan, write_plan

    out.parent.mkdir(parents=True, exist_ok=True)
    path = write_plan(view, out)
    return path, list(verify_plan(path, view))


def cmd_plan(args: argparse.Namespace) -> int:
    from hds.ods import copy_name, keep_old_plan, written_results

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


def cmd_config(args: argparse.Namespace) -> int:
    from hds import config
    from hds.reqs import REQUIREMENTS_FILE, load_requirements

    if args.edits:
        return config_edit(args)
    if args.family_patterns and args.reviewed:
        raise UsageError("--add-family-pattern does not go with --reviewed.")
    if args.reviewed and not args.apply_profile:
        raise UsageError("--reviewed goes with --apply-profile.")
    if args.apply_profile and args.apply_profile not in config.PROFILES:
        known = ", ".join(config.PROFILES)
        raise UsageError(f"Unknown profile '{args.apply_profile}'; known: {known}.")
    directory = Path(args.dir)
    written, notes = list(config.init_config(directory)), []
    if args.apply_profile:
        before = config.reviewed_files(directory, args.apply_profile)
        profiled = config.write_profile(directory, args.apply_profile, args.reviewed)
        written += profiled
        if not args.reviewed:  # HF6-13: a reviewed file made a placeholder again is named
            notes = config.profile_lines(directory, args.apply_profile, before, profiled)
    if args.family_patterns:
        written += config_family_patterns(directory, args.family_patterns)
    for line in [f"wrote {p}" for p in dict.fromkeys(written)] + notes:
        _out(line)
    if not written:
        _out(f"{directory}: nothing to write")
    if args.apply_profile or args.family_patterns:
        config_family_notes(directory)
    for p in config.check_config(directory):  # every file, of the kind folders too
        kind = p.parent.name
        _out(
            f"checked {config.KINDS_DIR}/{kind}/{p.name}: replaces {p.name} for harness kind {kind}"
        )
    if (directory / config.LIBRARY_FILE).is_file():
        config.library_kicad(directory)  # the whole file is strict: folder, exclude and kicad
        _out(f"checked {config.LIBRARY_FILE}")
    listed = load_requirements(directory)  # strict too; a RequirementsError names the line
    if listed is not None:
        _out(f"checked {REQUIREMENTS_FILE}: {len(listed.ids)} requirement IDs")
    return OK


def config_family_patterns(directory: Path, pairs: Sequence[Sequence[str]]) -> list[Path]:
    """`config DIR --add-family-pattern FAMILY PATTERN`: add each pattern to the `match` list of
    its family of `parts.json` (R104 TPL-28); the checks of `config --set`, all or nothing. A
    family that the file does not have is refused: no rating is made up here."""
    from hds.config import ConfigError
    from hds.family_gaps import plan_add_patterns

    adding: dict[str, list[str]] = {}
    for family, pattern in pairs:
        if not pattern.strip():
            raise UsageError("--add-family-pattern: give a pattern that is not empty.")
        adding.setdefault(family.strip(), []).append(pattern.strip())
    try:
        plan = plan_add_patterns(directory, adding)
    except ConfigError as exc:
        raise UsageError(str(exc)) from None
    for family, patterns in adding.items():
        _out(f"family {family}: match {', '.join(patterns)} added")
    return list(plan.write())


def config_family_notes(directory: Path) -> None:
    """After `--apply-profile` or `--add-family-pattern`: one note per connector of the project
    folder (the folder of the config folder) with a pigtail or a family-like type that no
    family of `parts.json` matches, with the command that adds its MPN (R104 TPL-28)."""
    from hds.family_gaps import project_gaps

    def quoted(text: str) -> str:
        return f'"{text}"' if any(ch.isspace() or ch in "()" for ch in text) else text

    for g in project_gaps(directory.resolve().parent, directory):
        where = (
            f"note: {g.text()} matches no family of parts.json; its contact current is not checked"
        )
        if g.pattern is None:
            _out(f"{where}. Give it a WireViz mpn (or a part ID) to add it to a family.")
            continue
        family = quoted(g.family) if g.family else "FAMILY"
        _out(
            f"{where}. To add it: harness-design-studio config {quoted(str(directory))} "
            f"--add-family-pattern {family} {quoted(g.pattern)}"
        )


def config_edit(args: argparse.Namespace) -> int:
    """`config DIR --set FILE.KEY VALUE` and `--unset FILE.KEY`: the planner of `hds.config`,
    the same as the Config window. All or nothing: a refused edit writes no file."""
    from hds import config

    if args.apply_profile or args.reviewed or args.family_patterns:
        raise UsageError(
            "--set and --unset do not go with --apply-profile, --reviewed or --add-family-pattern."
        )
    for target, _value in args.edits:
        try:
            config.split_target(target)
        except config.ConfigError as exc:
            raise UsageError(str(exc)) from None
    directory = Path(args.dir)
    plan = config.plan_edits(directory, args.edits)
    written = config.init_config(directory)
    for edit in plan.edits:
        _out(edit.text())
    written += plan.write()
    for p in dict.fromkeys(written):
        _out(f"wrote {p}")
    for note in plan.notes():
        _out(note)
    return OK


def cmd_import_parts(args: argparse.Namespace) -> int:
    from hds.drc.parts import import_parts

    src = _input(args.file)
    directory = Path(args.config)
    if not directory.is_dir():
        raise FileNotFoundError(f"There is no config folder {directory}.")
    result = import_parts(src, directory)
    counts = ", ".join(
        f"{len(names)} {word}"
        for word, names in (
            ("added", result.added),
            ("updated", result.updated),
            ("unchanged", result.unchanged),
        )
    )
    _out(f"parts: {counts}{result.rows_left_out}; wrote {result.path}")  # HF6-20
    taken = ", ".join(f"{heading} -> {key}" for heading, key in result.columns)
    _out(f"columns read: {taken}")
    _out(f"columns left out: {', '.join(result.left_out) if result.left_out else 'none'}")
    if result.recorded:
        source = result.source
        _out(f"recorded {source.get('file')} (sha256 {source.get('sha256')}) in _imports")
    if result.placeholder:  # R104 TPL-12: never a silent placeholder
        _out(
            "note: parts.json is still a placeholder: the rules and the plan do not use it until "
            f"a person sets placeholder false (config {directory} --set parts.placeholder false)"
        )
    for p in result.problems:
        _err(p)
    return OK if result.ok else FAIL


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


def cmd_diff(args: argparse.Namespace) -> int:
    from hds.diff import diff_views, load_file, load_revision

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
class _Edit(argparse.Action):
    """`--set FILE.KEY VALUE` and `--unset FILE.KEY` into one list, in the order given."""

    def __call__(
        self,
        parser: argparse.ArgumentParser,
        namespace: argparse.Namespace,
        values: str | Sequence[Any] | None,
        option_string: str | None = None,
    ) -> None:
        edits = list(getattr(namespace, self.dest) or [])
        if option_string == "--set" and isinstance(values, (list, tuple)):
            edits.append((str(values[0]), str(values[1])))
        else:
            edits.append((str(values), None))
        setattr(namespace, self.dest, edits)


def _harness_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("file", help="the WireViz .yml file")
    p.add_argument("--meta", help="the sidecar (default: <file>.meta.yaml next to it)")
    p.add_argument(
        "--config",
        help="the config folder (default: config/ next to the harness when it exists; "
        "--config none: no config folder)",
    )


def add_harness_parsers(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """The commands on one harness file: render, drc, plan, export, config and import-parts."""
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
        help="with --project: the folder of the exported outputs (default: DIR)",
    )
    p.add_argument(
        "--export", metavar="FILE", help="with --project: write the table to .ods, .csv or .tsv"
    )
    p.set_defaults(fn=cmd_drc)

    p = sub.add_parser("plan", help="write the harness plan (.ods) and verify it")
    _harness_args(p)
    p.add_argument("-o", "--output", help="the .ods file (default: <file>.ods)")
    p.add_argument(
        "--force",
        action="store_true",
        help="replace a plan that holds written test results (a dated copy of it is kept)",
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

    p = sub.add_parser("config", help="make a config folder (files to fill in)")
    p.add_argument("dir", help="the config folder")
    p.add_argument("--apply-profile", metavar="NAME", help="write the files of a profile")
    p.add_argument(
        "--reviewed", action="store_true", help="mark filled-in profile files as reviewed"
    )
    p.add_argument(
        "--add-family-pattern",
        dest="family_patterns",
        nargs=2,
        action="append",
        default=[],
        metavar=("FAMILY", "PATTERN"),
        help="add an MPN pattern to a family of parts.json, for example --add-family-pattern "
        "'Micro-D (MIL-DTL-83513)' 'MDM-*' (repeatable; the family must exist)",
    )
    p.add_argument(
        "--set",
        dest="edits",
        nargs=2,
        action=_Edit,
        default=[],
        metavar=("FILE.KEY", "VALUE"),
        help="set one key, for example --set derating.contact_current_factor 0.5 (repeatable)",
    )
    p.add_argument(
        "--unset",
        dest="edits",
        action=_Edit,
        default=[],
        metavar="FILE.KEY",
        help="remove one key (repeatable)",
    )
    p.set_defaults(fn=cmd_config)

    p = sub.add_parser("import-parts", help="merge a parts list into config/parts.json")
    p.add_argument("file", help="CSV, TSV, JSON, XLSX or ODS parts list")
    p.add_argument("--config", required=True, help="the config folder")
    p.set_defaults(fn=cmd_import_parts)


def add_compare_parsers(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """The commands that compare a harness: schema, diff and verify."""
    p = sub.add_parser("schema", help="write JSON Schemas of the sidecar and the config files")
    p.add_argument(
        "--out", default="schemas", help="the folder for the schemas (default: %(default)s)"
    )
    p.set_defaults(fn=cmd_schema)

    p = sub.add_parser("diff", help="list what changed between two harnesses and sidecars")
    p.add_argument("old", help="the old .yml file, or REV:PATH (a file of a Git revision)")
    p.add_argument("new", nargs="?", help="the new .yml file, or REV:PATH")
    p.add_argument("--rev", metavar="REV", help="compare the file with its version in Git REV")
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
