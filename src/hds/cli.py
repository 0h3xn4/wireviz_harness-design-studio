# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The command line `harness-design-studio` (short alias: `hds`).

    harness-design-studio render <file.yml> [-o DIR] [--format svg,png,html,tsv]
    harness-design-studio drc <file.yml> [--meta PATH] [--config DIR] [--json]
                              [--connector-hash ID | --release [--since REV]]
    harness-design-studio drc --project DIR [--config DIR] [--outputs DIR] [--release]
                              [--json | --export FILE]
    harness-design-studio plan <file.yml> [--meta PATH] [--config DIR] [-o out.ods]
    harness-design-studio export <file.yml> [--meta PATH] [--config DIR] [-o DIR] [--check]
                                 [--strict] [--release] [--force]
    harness-design-studio config <dir> [--apply-profile NAME [--reviewed]]
    harness-design-studio config <dir> [--set FILE.KEY VALUE]... [--unset FILE.KEY]...
    harness-design-studio import-parts <file> --config <dir>
    harness-design-studio wires <file.yml> (--import FILE [--config DIR] | --export FILE)
    harness-design-studio wires --project DIR [--export FILE] [--format tsv|json]
    harness-design-studio wires --project DIR --since REV [--export FILE.ods|FILE.txt]
    harness-design-studio wires --project DIR --trace FILE [--config DIR]
    harness-design-studio wires --project DIR --mate DEVICE [--export FILE]
    harness-design-studio schema [--out DIR]
    harness-design-studio diff OLD NEW | --rev REV <file.yml> [--format text|json]
    harness-design-studio verify <file.yml> --against ICD [--meta PATH] [--config DIR]
                                 [--format text|json]
    harness-design-studio library list (--dir DIR | --config DIR) [SEARCH] [--search TEXT]
    harness-design-studio library add ENTRY <file.yml> (--dir DIR | --config DIR)
    harness-design-studio library update <file.yml> CONNECTOR (--dir DIR | --config DIR)
                                         [--force]
    harness-design-studio library update --project DIR ENTRY (--dir DIR | --config DIR)
                                         [--dry-run] [--force]
    harness-design-studio library used [ENTRY] [--project DIR] (--dir DIR | --config DIR)
                                       [--json]
    harness-design-studio library save <file.yml> ITEM (--dir DIR | --config DIR)
                                       [--name NAME] [--replace]
    harness-design-studio library devices (--dir DIR | --config DIR)
    harness-design-studio library add-device <file.yml> DEVICE (--dir DIR | --config DIR)
                                       [--connector ID]... [--all]
    harness-design-studio library import-device TABLE.csv|TABLE.ods --name NAME
                                       (--dir DIR | --config DIR) [--replace]
    harness-design-studio library import-kicad NETLIST.net --name NAME [--connector REF]...
                                       [--all] [--list] [--replace] [--dir DIR] [--config DIR]
    harness-design-studio library import-templates FILE|FOLDER (--dir DIR | --config DIR)
                                       [--replace] [--by-position]
    harness-design-studio import-tool HARNESS.yaml [--templates FILE|FOLDER]... -o OUT.yml
                                       [--without-templates] [--by-position] [--length-unit m|mm]
                                       [--dry-run] [--replace-sidecar]
    harness-design-studio import-tool HARNESS.yaml... | FOLDER -o OUT_FOLDER [options as above]
    harness-design-studio blocks check [DIR] [--config DIR] [--json]
    harness-design-studio blocks list [DIR] [--export FILE] [--json]
    harness-design-studio blocks export [DIR] [--svg] [--png] [--pdf] [--paper A3|A4] [-o OUT]
                                       [--subsystem NAME] [--mark-changes REV]
    harness-design-studio blocks verify [DIR] [--model MODEL] [--json] [--tie [--dry-run]]
    harness-design-studio blocks diff [DIR] --since REV [--export FILE.ods|FILE.txt]
    harness-design-studio gui [file]

Every diagram, BOM and HTML page comes from `wireviz.parse()`; the rules (`hds.drc`) and the
harness plan (`hds.ods`) read the harness through `hds.adapter`. The block diagram of a project
(`blocks`, `system.blocks.yaml`) is the one model that is not a harness (`hds.blocks`); it never
writes into a harness.

Exit codes: 0 done, 1 findings or an error, 2 wrong use of the command. `diff` gives 0 for
equal harnesses, 1 for different ones and 2 for wrong use or a file that it cannot read; `verify`
gives 0 when the harness matches the ICD, 1 for differences and 2 in the same cases. `wires
--project` gives 1 when a box pin is reached by two harness connectors (with `--mate`: a box pin
of that device); with `--since` it gives
0 when no interface or box pin changed, 1 for changes and 2 as `diff`. `drc --project` gives 1
when a harness has an open error (with `--release`: a release blocker) or cannot be read.
`blocks check` and `blocks verify` give 1 when the block diagram has an error; `blocks verify`
also when a harness of the folder cannot be read or a harness that implements an interface
(`harness.implements`) has a problem with it (an open interface is work to do, not a fault).
`blocks diff --since` gives 0 when no subsystem, block or interface changed, 1 for changes and 2
as `diff`."""

from __future__ import annotations

import argparse
import importlib
import json
import sys
from collections import Counter
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

import hds
from hds.export import DEFAULT_FORMATS, RENDER_FORMATS, render_files, use_local_dot, wireviz_problem
from hds.gui import QT_MISSING

if TYPE_CHECKING:
    from hds.adapter import HarnessView
    from hds.library import Library, LibraryItem

OK, FAIL, USAGE = 0, 1, 2
# `import-tool`: the files are written, but lengths without a unit are not (WireViz would read
# them in metres; HF2-18, HF3-05): a script that checks only the exit code sees it.
BARE_LENGTHS = 3
NOT_ALL_READ = 3  # blocks import-list: a row or a cell of the list was not read

PROG = "harness-design-studio"  # `hds` is a short alias of the same command

__all__ = ["DEFAULT_FORMATS", "RENDER_FORMATS", "build_parser", "main", "render_files"]


class UsageError(Exception):
    """The command was used the wrong way (exit code 2)."""


def _out(text: str) -> None:
    print(text)


def _err(text: str) -> None:
    print(text, file=sys.stderr)


def _version() -> str:
    from wireviz import __version__ as wv

    return f"{PROG} {hds.__version__} (WireViz {wv})"


# ---- helpers ------------------------------------------------------------------------------------
def _input(path: str) -> Path:
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"There is no file {p}.")
    return p


def _config_dir(path: str | None) -> Path | None:
    if path is None:
        return None
    p = Path(path)
    if not p.is_dir():
        raise FileNotFoundError(f"There is no config folder {p}.")
    return p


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


def _view(args: argparse.Namespace) -> HarnessView:
    from hds.adapter import load_harness

    meta = args.meta
    if meta is not None and not Path(meta).is_file():
        raise FileNotFoundError(f"There is no meta file {meta}.")
    return load_harness(_input(args.file), meta, _config_dir(args.config))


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
    view = _view(args)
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

    view = _view(args)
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
    they are now and with the outputs. Writes nothing and does not run WireViz."""
    from hds.adapter import config_for
    from hds.meta import load_meta, meta_path_for
    from hds.provenance import check_outputs, input_files, provenance_path

    yml = _input(args.file)
    if args.meta is not None and not Path(args.meta).is_file():
        raise FileNotFoundError(f"There is no meta file {args.meta}.")
    meta = Path(args.meta) if args.meta is not None else meta_path_for(yml)
    sidecar = load_meta(meta)
    config = config_for(_config_dir(args.config), sidecar)  # the files of its kind
    out_dir = Path(args.output) if args.output else yml.parent
    prov = provenance_path(out_dir, yml.stem)
    if not prov.is_file():
        _out(f"{prov}: there is no provenance file. Export first.")
        return FAIL
    result = check_outputs(prov, input_files(yml, meta, config, meta=sidecar))
    for line in result.lines():
        _out(line)
    return OK if result.ok else FAIL


def cmd_export(args: argparse.Namespace) -> int:
    from hds.export import export_harness

    if args.check:
        if args.strict or args.force or args.release:
            raise UsageError("--check does not go with --strict, --release or --force.")
        return export_check(args)
    view = _view(args)
    yml = Path(args.file)
    out_dir = Path(args.output) if args.output else yml.parent
    result = export_harness(yml, out_dir, view=view, force=args.force)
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
    for p in result.outputs:
        _out(f"wrote {p}")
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
    if args.reviewed and not args.apply_profile:
        raise UsageError("--reviewed goes with --apply-profile.")
    if args.apply_profile and args.apply_profile not in config.PROFILES:
        known = ", ".join(config.PROFILES)
        raise UsageError(f"Unknown profile '{args.apply_profile}'; known: {known}.")
    directory = Path(args.dir)
    written = list(config.init_config(directory))
    if args.apply_profile:
        written += config.write_profile(directory, args.apply_profile, args.reviewed)
        if not args.reviewed:
            for setting, value in config.profile_kept(directory, args.apply_profile):
                _out(
                    f"kept {setting.file}.{setting.key} = {value!r} "
                    f"(the profile has {setting.value!r}, {setting.source})"
                )
    for p in dict.fromkeys(written):
        _out(f"wrote {p}")
    if not written:
        _out(f"{directory}: nothing to write")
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


def config_edit(args: argparse.Namespace) -> int:
    """`config DIR --set FILE.KEY VALUE` and `--unset FILE.KEY`: the planner of `hds.config`,
    the same as the Config window. All or nothing: a refused edit writes no file."""
    from hds import config

    if args.apply_profile or args.reviewed:
        raise UsageError("--set and --unset do not go with --apply-profile or --reviewed.")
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
    _out(f"parts: {counts}; wrote {result.path}")
    if result.recorded:
        source = result.source
        _out(f"recorded {source.get('file')} (sha256 {source.get('sha256')}) in _imports")
    for p in result.problems:
        _err(p)
    return OK if result.ok else FAIL


def cmd_project_wires(args: argparse.Namespace) -> int:
    """`wires --project DIR`: the connection list of the harnesses of a folder (the box pins
    that they reach), as TSV on the standard output or written with `--export`; `--format json`
    gives the interfaces between the devices (`hds.interfaces`) as JSON instead. An `.ods`
    export holds the sheets *Connections*, *Interfaces* and *Devices*. Code 1 when a box pin is
    reached by two harness connectors. Writes nothing next to the harnesses."""
    from hds.connection_list import load_views
    from hds.interfaces import read_interfaces, write_project
    from hds.mate_sheet import chain_summary, mate_summary, unknown_mates

    if args.file is not None:
        raise UsageError("Give a harness file or --project DIR, not both.")
    if args.trace is not None:
        return project_trace(args)
    if args.import_ is not None or args.config is not None:
        raise UsageError("--project lists the connections; it goes with --export only.")
    if args.since is not None:
        if args.mate is not None:
            raise UsageError("--since lists the changes; it does not go with --mate.")
        return project_changes(args)
    if args.mate is not None:
        return project_mate(args)
    if args.export and args.format is not None:
        want = ".json" if args.format == "json" else ".tsv"
        if Path(args.export).suffix.lower() != want:
            raise UsageError(
                f"--format {args.format} goes with an --export file {want}, or with no --export "
                "(the suffix of the file chooses its format)."
            )
    result = read_interfaces(args.project)
    if args.export:
        written = _bench_write(args, lambda force: write_project(result, args.export, force))
        if written is None:
            return FAIL
        _out(f"wrote {written}")
        _out(result.summary())
        if Path(args.export).suffix.lower() == ".ods":
            _out(mate_summary(result.mate))
            _out(chain_summary(result.chain))
            for line in unknown_mates(args.project, load_views(args.project)):
                _err(line)  # a mistyped mates_device is on no Mate sheet (HF4-20)
    else:
        sys.stdout.write(result.json() if args.format == "json" else result.connections.tsv())
        _err(result.summary())
    for claim in result.connections.claims:
        _err(f"claimed: {claim.text()}")
    return OK if result.ok else FAIL


def _bench_write(args: argparse.Namespace, write: Callable[[bool], Path]) -> Path | None:
    """Write a file with bench sheets (*Mate*, *Chain test*). A file that holds filled-in bench
    rows is replaced only with `--force`, and its old content is kept as
    `<stem>.results-<date>` (HF4-01). None when it was refused (the reason is printed)."""
    from hds.mate_sheet import BenchRecordsError, bench_records
    from hds.ods import copy_name

    out = Path(args.export)
    kept = copy_name(out) if bench_records(out) != 0 else None  # the name the writer keeps
    try:
        written = write(bool(args.force))
    except BenchRecordsError as exc:
        _err(f"{PROG} wires: {exc}")
        _err(
            f"{PROG} wires: give --force to replace it; the old file with its bench rows is "
            f"then kept as {exc.copy.name}."
        )
        return None
    if kept is not None and kept.is_file():
        _out(f"kept a copy of the old file as {kept}")
    return written


def project_mate(args: argparse.Namespace) -> int:
    """`wires --project DIR --mate DEVICE`: the safe-to-mate sheet of one unit
    (`hds.mate_sheet`, roadmap R52): each pin of each box connector of DEVICE that a harness
    reaches, with `Expected` left `to fill in`. TSV on the standard output, or written with
    `--export` (`.ods` with the one sheet *Mate*, `.tsv` or `.csv`). Code 1 when a box pin of
    DEVICE is reached by two harness connectors, 2 for a device that no box connector names."""
    from hds.connection_list import ProjectNets, connection_list, load_views
    from hds.mate_sheet import (
        mate_devices,
        mate_rows,
        mate_summary,
        mate_text,
        unknown_mates,
        write_mate,
    )

    if args.format is not None:
        raise UsageError("--mate writes TSV, or a .tsv, .csv or .ods file with --export.")
    suffix = Path(args.export).suffix.lower() if args.export else ""
    if args.export and suffix not in (".ods", ".tsv", ".csv"):
        raise UsageError(f"{Path(args.export).name}: --mate writes an .ods, .tsv or .csv file.")
    views = load_views(args.project)
    project = ProjectNets(views)
    result = connection_list(args.project, views, project)
    devices = mate_devices(result)
    if args.mate not in devices:
        known = ", ".join(devices) if devices else "none (no sidecar gives mates_device)"
        raise UsageError(
            f"No box connector of the folder mates the device {args.mate!r} (the names are "
            f"exact). The devices: {known}."
        )
    rows = mate_rows(result, project, args.mate)
    unknown = unknown_mates(args.project, views)
    if args.export:
        title = f"Mate {args.mate}: {result.folder.resolve().name}"
        out = _bench_write(args, lambda force: write_mate(rows, title, args.export, force))
        if out is None:
            return FAIL
        _out(f"wrote {out}")
        _out(mate_summary(rows))
    else:
        sys.stdout.write(mate_text(rows))
        _err(mate_summary(rows))
    for line in unknown:  # a mistyped mates_device is on no Mate sheet (HF4-20)
        _err(line)
    claims = [k for k in result.claims if k.device == args.mate]
    for claim in claims:
        _err(f"claimed: {claim.text()}")
    return FAIL if claims else OK


def project_trace(args: argparse.Namespace) -> int:
    """`wires --project DIR --trace FILE`: the requirement trace matrix of the harnesses of a
    folder (`hds.trace`), written to FILE (`.ods`, `.tsv` or `.csv`), with the known requirement
    IDs of `config/requirements.csv` (of `--config DIR`, default `config/` in the folder). Code 0
    when it is written; the summary says how many known requirements are not traced."""
    from hds.trace import SUFFIXES, read_trace, write_trace

    for value, name in ((args.import_, "--import"), (args.export, "--export"),
                        (args.since, "--since"), (args.format, "--format"),
                        (args.mate, "--mate")):  # fmt: skip
        if value is not None:
            raise UsageError(f"--trace writes the trace matrix; it does not go with {name}.")
    if Path(args.trace).suffix.lower() not in SUFFIXES:
        raise UsageError(f"{Path(args.trace).name}: --trace writes an .ods, .tsv or .csv file.")
    result = read_trace(args.project, _config_dir(args.config) if args.config else None)
    _out(f"wrote {write_trace(result, args.trace)}")
    _out(result.summary())
    return OK


def project_changes(args: argparse.Namespace) -> int:
    """`wires --project DIR --since REV`: the interfaces and the box pins of the folder that
    were added, removed or changed since the Git revision REV (`hds.interface_changes`), as text
    or written with `--export` (`.ods` or `.txt`). Code 0 when nothing changed, 1 for changes, 2
    for wrong use or a folder or revision that it cannot read (as `diff`)."""
    from hds.interface_changes import SUFFIXES, read_changes, write_changes

    if args.format is not None:
        raise UsageError(
            "--since writes text, or an .ods or .txt file with --export; not --format."
        )
    if args.export and Path(args.export).suffix.lower() not in SUFFIXES:
        raise UsageError(f"{Path(args.export).name}: --since writes an .ods or .txt file.")
    try:
        result = read_changes(args.project, args.since)
    except (OSError, ValueError) as exc:  # 1 means "changed", so a read error is 2
        _err(f"{PROG} wires: {exc}")
        return USAGE
    if args.export:
        _out(f"wrote {write_changes(result, args.export)}")
    sys.stdout.write(result.text())
    return FAIL if result.changed else OK


def cmd_wires(args: argparse.Namespace) -> int:
    from hds.config import load_config, signal_map
    from hds.wires_io import apply_rows, export_wires, read_wires, rename_signals
    from hds.yaml_writer import HarnessDoc

    if args.project is not None:
        return cmd_project_wires(args)
    if args.file is None:
        raise UsageError("Give the harness file, or --project DIR for the connection list.")
    if args.format is not None:
        raise UsageError("--format goes with --project only.")
    if args.since is not None:
        raise UsageError("--since goes with --project only (the interface changes of a folder).")
    if args.trace is not None:
        raise UsageError("--trace goes with --project only (the trace matrix of a folder).")
    if args.mate is not None:
        raise UsageError("--mate goes with --project only (the safe-to-mate sheet of a unit).")
    if not (args.import_ or args.export):
        raise UsageError("Give --import FILE or --export FILE.")
    yml = _input(args.file)
    if args.export and args.config:
        raise UsageError("--config goes with --import (the signal map renames imported signals).")
    doc = HarnessDoc.load(yml)
    if args.export:
        out = export_wires(doc, args.export)
        _out(f"wrote {out} ({len(doc.wires())} wires)")
        return OK
    names = signal_map(load_config(_config_dir(args.config), doc.meta.harness.kind))
    rows, renames = rename_signals(read_wires(_input(args.import_)), names)
    for line in renames:
        _out(f"renamed: {line}")
    result = apply_rows(doc, rows)
    if not result.ok:
        for p in result.problems:
            _err(p)
        _err(f"{yml.name} is not changed: fix the rows above and import again.")
        return FAIL
    _out(f"{result.added} wires added, {result.updated} changed")
    if not (result.added or result.updated):
        _out(f"{yml.name} is not changed: it already holds these values.")
        return OK
    for written in doc.save(yml):
        if written is not None:
            _out(f"wrote {written}")
    return OK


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
        view = _view(args)
        result = verify(view, args.against, library_kicad(_config_dir(args.config)))
    except (OSError, ValueError) as exc:  # 1 means "different", so a read error is 2
        _err(f"{PROG} verify: {exc}")
        return USAGE
    _out(result.to_json() if args.format == "json" else result.to_text())
    return OK if result.ok else FAIL


def _library_dir(args: argparse.Namespace) -> Path:
    """The library folder: `--dir`, or the `folder` of `library.json` in the `--config` folder."""
    from hds.config import LIBRARY_FILE, library_folder

    if args.dir is not None:
        return Path(args.dir)
    folder = library_folder(_config_dir(args.config))
    if folder is None:
        raise UsageError(
            f"{LIBRARY_FILE} in {args.config} gives no library folder; give --dir DIR, or set "
            f"folder in {LIBRARY_FILE}."
        )
    return folder


def _count_of(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


def library_line(item: LibraryItem) -> str:
    """One line of `library list`: the kind (connector, cable or device), the name and what the
    entry is (type, count of pins or wires, part numbers)."""
    from hds.library import CableEntry, LibraryEntry

    e = item.item
    numbers: list[str] = []
    if isinstance(e, LibraryEntry):
        what = ", ".join(x for x in (e.type, e.subtype) if x) or "no type"
        data = ", pin data" if e.pin_meta else ""
        parts = [what, _count_of(len(e.pins), "pin") + data]
        numbers = e.part_numbers()
    elif isinstance(e, CableEntry):
        parts = [e.type or "no type", _count_of(e.wirecount, "wire")]
        if e.gauge:
            parts.append(f"gauge {e.gauge}")
        numbers = e.part_numbers()
    else:  # a device
        parts = [_count_of(len(e.connectors), "connector")]
    if numbers:
        parts.append("part " + ", ".join(numbers))
    return f"{item.kind:<9} {item.name}: {'; '.join(parts)}"


def cmd_library(args: argparse.Namespace) -> int:
    from hds.library import (
        CableEntry,
        add_cable,
        add_entry,
        load_library,
        record_saved_entry,
        save_cable,
        save_entry,
        search_library,
    )
    from hds.yaml_writer import HarnessDoc

    if args.action == "import-kicad":
        return library_kicad(args)
    folder = _library_dir(args)
    if args.action == "import-templates":
        return library_templates(args, folder)
    if args.action in ("devices", "add-device", "import-device"):
        return library_devices(args, folder)
    if args.action == "save":
        yml = _input(args.file)
        doc = HarnessDoc.load(yml)
        save = save_cable if args.item in doc.cables else save_entry
        written = save(doc, args.item, folder, args.name, replace_entry=args.replace)
        for p in written:
            if p is not None:
                _out(f"wrote {p}")
        # Saved under the entry the connector names: the harness records its new hash (HF3-02)
        if save is save_entry and record_saved_entry(doc, args.item, written[0]):
            for p in doc.save(yml):
                if p is not None:
                    _out(f"wrote {p}")
        return OK
    lib = load_library(folder)
    if args.action in ("update", "used"):
        return library_update(args, lib)
    if args.action == "add":
        yml = _input(args.file)
        doc = HarnessDoc.load(yml)
        entry = lib.find_any(args.entry)
        if isinstance(entry, CableEntry):
            cid = add_cable(doc, entry)
            _out(f"added the cable {cid} from the library entry {entry.name}")
        else:
            cid = add_entry(doc, entry)
            _out(f"added {cid} from the library entry {entry.name}")
        for p in [*doc.save(yml), *doc.copied]:
            if p is not None:
                _out(f"wrote {p}")
        return OK
    if args.search and args.search_text:
        raise UsageError("give the search text once: SEARCH or --search TEXT.")
    text = args.search or args.search_text or ""
    exclude: tuple[str, ...] = ()
    if args.config is not None:
        from hds.config import library_exclude

        exclude = library_exclude(_config_dir(args.config))
    found = search_library(lib, text, exclude)
    for item in found:
        _out(library_line(item))
    if not lib.entries and not lib.cables:
        _out(f"{folder}: the library has no entries")
    elif not found:
        _out(f"{folder}: no entry matches {text}")
    for path, why in lib.problems:
        _err(f"{path.name}: cannot be read: {why}")
    return FAIL if lib.problems else OK


def library_update(args: argparse.Namespace, lib: Library) -> int:
    """`library used` and `library update --project` (R68), see there. `library update`: each
    connector given (or, with `--all`, each connector whose sidecar
    names a library entry) takes the version of the library entry that its sidecar `library`
    names (rule library-drift); says what differed and writes the files once. A connector that
    was changed in the harness since the add needs `--force` (`ChangedHere`: exit 1, the list
    of what it would overwrite, nothing written). All or nothing: when one connector cannot be
    updated, no file is written (HF3-25)."""
    from hds.library import LibraryError, update_entry
    from hds.yaml_writer import HarnessDoc

    if args.action == "used":
        return library_used(args, lib)
    if args.project is not None:
        return library_update_project(args, lib)
    yml = _input(args.file)
    doc = HarnessDoc.load(yml)
    if args.all and args.connector:
        raise UsageError("give the connectors or --all, not both.")
    if args.all:
        cids = [c for c in doc.connectors if doc.meta.connector(c).library]
        if not cids:
            raise LibraryError(f"No connector of {yml.name} names a library entry.")
    elif args.connector:
        cids = list(dict.fromkeys(args.connector))
    else:
        raise UsageError("give a connector (or several), or --all.")
    taken_all: list[tuple[str, str, list[str]]] = []
    for cid in cids:
        if cid not in doc.connectors:
            raise LibraryError(f"{yml.name} has no connector {cid}.")
        name = doc.meta.connector(cid).library
        if not name:
            raise LibraryError(
                f"{cid} names no library entry (sidecar connectors.{cid}.library); add the "
                "connector from the library, or write the entry name into the sidecar."
            )
        taken_all.append((cid, name, update_entry(doc, cid, lib.find(name), force=args.force)))
    for cid, name, taken in taken_all:
        if not taken:
            _out(f"{cid} matches the library entry {name}; nothing to update")
            continue
        _out(f"updated {cid} from the library entry {name}:")
        for line in taken:
            _out(f"  {line}")
    if not any(taken for _, _, taken in taken_all):
        return OK
    for p in [*doc.save(yml), *doc.copied]:
        if p is not None:
            _out(f"wrote {p}")
    return OK


def library_used(args: argparse.Namespace, lib: Library) -> int:
    """`library used`: each connector of the harnesses of the project folder whose sidecar
    `library` names the entry (each entry without ENTRY), with its drift state (R68)."""
    import json

    from hds.library import LibraryError
    from hds.library_users import library_users

    folder = Path(args.project)
    if not folder.is_dir():
        raise LibraryError(f"There is no project folder {folder}.")
    users = library_users(folder, lib, args.entry)
    for path, why in users.problems:
        _err(f"{path.name}: cannot be read: {why}")
    if args.json:
        _out(json.dumps(users.to_dict(), indent=2))
        return FAIL if users.problems else OK
    entries = [args.entry] if args.entry else users.entries()
    shown = folder.resolve().name or str(folder)  # `.` names the folder (HF4-26)
    if not entries:
        _out(f"{shown}: no harness names a library entry")
    for name in entries:
        _out(f"{name}: {users.summary(name)} of {shown}")
        for u in users.of(name):
            _out(f"  {u.harness} {u.connector}: {u.state}")
            for line in u.found:  # what differs, as library update --dry-run says it
                _out(f"    {line}")
    return FAIL if users.problems else OK


def library_update_project(args: argparse.Namespace, lib: Library) -> int:
    """`library update --project DIR ENTRY`: the library version of the entry in each harness
    of the project folder that uses it (R68). A harness with a connector changed here keeps it
    unless `--force` is given; `--dry-run` writes nothing. Each harness is written once, with
    its `.bak`. Code 1 when a harness was left as it was or cannot be read."""
    from hds.library import LibraryError
    from hds.library_users import plan_update, write_update

    if args.connector or args.all:
        raise UsageError("with --project, give the entry only (no connectors, no --all).")
    folder = Path(args.project)
    if not folder.is_dir():
        raise LibraryError(f"There is no project folder {folder}.")
    entry = args.file
    plan = plan_update(folder, lib, entry)
    for path, why in plan.problems:
        _err(f"{path.name}: cannot be read: {why}")
    for harness in plan.same:
        _out(f"{harness}: matches the library entry {entry}; nothing to update")
    if not plan.updates:
        if not plan.same:
            _out(f"{folder}: no harness uses the library entry {entry}")
        return FAIL if plan.problems else OK
    if args.dry_run:
        for item in plan.updates:
            keep = item.ticked or args.force
            verb = "would update" if keep else f"would keep ({item.why}; give --force)"
            _out(f"{item.harness}: {verb} {', '.join(item.connectors)}:")
            for line in item.lines():
                _out(f"  {line}")
        return FAIL if plan.problems else OK
    result = write_update(plan, force=args.force)
    for harness, lines, written in result.updated:
        _out(f"{harness}: updated from the library entry {entry}:")
        for line in lines:
            _out(f"  {line}")
        for p in written:
            _out(f"wrote {p}")
    for harness, why in result.left:
        _out(f"{harness}: left as it was: {why}")
    if result.left:
        n = len(result.left)
        _out(
            f"{n} harness{'' if n == 1 else 'es'} left as {'it was' if n == 1 else 'they were'}; "
            "--force updates a harness changed here"
        )
    return FAIL if result.left or plan.problems else OK


def library_devices(args: argparse.Namespace, folder: Path) -> int:
    """`library devices`, `library add-device` and `library import-device`."""
    from hds.config import library_exclude
    from hds.library import add_device, devices, find_device, import_device, load_library
    from hds.yaml_writer import HarnessDoc

    if args.action == "import-device":
        written = import_device(_input(args.table), folder, args.name, replace_device=args.replace)
        for p in written:
            if p is not None:
                _out(f"wrote {p}")
        return OK
    exclude = library_exclude(_config_dir(args.config)) if args.config is not None else ()
    lib = load_library(folder)
    if args.action == "add-device":
        if args.all and args.connector:
            raise UsageError("give --connector or --all, not both.")
        yml = _input(args.file)
        doc = HarnessDoc.load(yml)
        device = find_device(lib, args.device, exclude)
        chosen = device.connectors if args.all else (args.connector or None)
        names = add_device(doc, device, chosen)
        _out(f"added {', '.join(names)} from the device {device.name}")
        left = [c for c in device.connectors if c in device.excluded and chosen is None]
        if left:
            _out(f"left out (exclude of library.json): {', '.join(left)}")
        for p in [*doc.save(yml), *doc.copied]:
            if p is not None:
                _out(f"wrote {p}")
        return OK
    found = devices(lib, exclude)
    for d in found:
        count = f"{len(d.connectors)} connector" + ("" if len(d.connectors) == 1 else "s")
        _out(f"{d.name}: {count}" if d.connectors else f"{d.name}: no connector yet")
        for e in d.entries:
            what = ", ".join(x for x in (e.type, e.subtype) if x) or "no type"
            pins = f"{len(e.pins)} pin" + ("" if len(e.pins) == 1 else "s")
            interface = e.connector_meta.interface
            parts = [what, pins, *([f"interface {interface}"] if interface else [])]
            flag = " (excluded)" if e.connector in d.excluded else ""
            _out(f"  {e.connector}: {'; '.join(parts)}{flag}")
    if not found:
        _out(f"{folder}: the library has no devices")
    for path, why in lib.problems:
        _err(f"{path.name}: cannot be read: {why}")
    return FAIL if lib.problems else OK


def library_kicad(args: argparse.Namespace) -> int:
    """`library import-kicad`: list the connector parts of a KiCad netlist (`--list`), or write
    the chosen ones (`--connector`, `--all`, default: the parts that start ticked) as a device."""
    from hds.config import library_exclude, library_kicad
    from hds.library import (
        import_kicad,
        kicad_default_selection,
        kicad_unticked_reason,
        read_kicad_netlist,
    )

    if args.all and args.connector:
        raise UsageError("give --connector or --all, not both.")
    config = _config_dir(args.config)
    settings = library_kicad(config)
    exclude = library_exclude(config)
    netlist = _input(args.netlist)
    if args.list:
        board = read_kicad_netlist(netlist, settings)
        title = board.title or "no title"
        _out(f"{netlist.name}: {title}; {_count_of(len(board.connectors), 'connector part')}")
        for c in board.connectors:
            why = kicad_unticked_reason(c, settings, exclude)
            ticked = "yes" if why is None else f"no ({why})"
            _out(
                f"  {c.ref}: ticked {ticked}; value {c.value or '-'}; "
                f"footprint {c.footprint or '-'}; {_count_of(len(c.pins), 'pin')}"
            )
        return OK
    if not args.name:
        raise UsageError("give the device name: --name NAME.")
    if args.dir is None and args.config is None:
        raise UsageError("give the library folder: --dir DIR, or --config DIR with library.json.")
    folder = _library_dir(args)
    refs: list[str] | None = args.connector or None
    board = read_kicad_netlist(netlist, settings)
    if args.all:
        refs = [c.ref for c in board.connectors]
    written = import_kicad(
        netlist,
        folder,
        args.name,
        refs=refs,
        settings=settings,
        exclude=exclude,
        replace_device=args.replace,
    )
    chosen = refs if refs is not None else kicad_default_selection(board, settings, exclude)
    order = [c.ref for c in board.connectors if c.ref in chosen]
    _out(f"imported {', '.join(order)} from {netlist.name} as the device {args.name}")
    left = [c.ref for c in board.connectors if c.ref not in chosen]
    if left:
        _out(f"left out: {', '.join(left)}")
    for p in written:
        if p is not None:
            _out(f"wrote {p}")
    return OK


def library_templates(args: argparse.Namespace, folder: Path) -> int:
    """`library import-templates`: the part templates of the tool into the library."""
    from hds.tool_import import import_tool_templates

    source = Path(args.templates)
    if not source.exists():
        raise FileNotFoundError(f"There is no templates file or folder {source}.")
    notes: list[str] = []
    written = import_tool_templates(
        source, folder, replace=args.replace, notes=notes, by_position=args.by_position
    )
    for note in notes:
        _out(f"note: {note}")
    for p in written:
        _out(f"wrote {p}")
    return OK


def cmd_import_tool(args: argparse.Namespace) -> int:
    """`import-tool`: a harness file of the tool as pure WireViz with its sidecar; several files
    or a folder into the folder `-o`, with a summary (`_import_tool_files`)."""
    from hds.meta import meta_path_for
    from hds.tool_import import find_templates, import_tool_harness, reimport, templates_needed

    if len(args.file) > 1 or Path(args.file[0]).is_dir() or Path(args.output).is_dir():
        return _import_tool_files(args)
    src = _input(args.file[0])
    out = Path(args.output)
    if out.suffix.lower() not in (".yml", ".yaml") or out.name.lower().endswith(".meta.yaml"):
        raise UsageError("give the output file as OUT.yml.")
    inputs = {src.resolve(), *(Path(t).resolve() for t in args.templates)}
    if out.resolve() in inputs or meta_path_for(out).resolve() in inputs:
        raise UsageError("the output file must not be an input file; give another -o.")
    templates: list[str | Path] = list(args.templates)
    if not templates and not args.without_templates:
        needed = templates_needed(src)
        templates = list(find_templates(src, needed)) if needed else []
        for t in templates:
            _out(f"templates file found: {t}")
    left: list[tuple[str, str]] = []  # lengths without a unit, not written
    doc, notes = import_tool_harness(
        src,
        templates,
        by_position=args.by_position,
        without_templates=args.without_templates,
        length_unit=args.length_unit,
        bare=left,
    )
    for note in notes:
        _out(f"note: {note}")
    plan = None if args.replace_sidecar else reimport(doc, out)
    for line in plan.lines() if plan else ():
        _out(line)
    if args.dry_run:
        _out(f"dry run: {out} is not written")
    else:
        out.parent.mkdir(parents=True, exist_ok=True)
        for p in doc.save(out):
            if p is not None:
                _out(f"wrote {p}")
        for p in doc.copied:
            _out(f"wrote {p}")
    if left and args.length_unit is None:
        _out(
            f"{len(left)} length(s) without a unit not written (WireViz would read them in "
            "metres; the notes above name the values); Check reports them (length-missing) "
            "until the length is typed with its unit. Or import again with --length-unit m or "
            "--length-unit mm to write them with the unit."
        )
        return BARE_LENGTHS
    return OK


def _import_tool_files(args: argparse.Namespace) -> int:
    """`import-tool FILE... -o FOLDER`: each harness file of the files and folders into
    `FOLDER/<name>.yml`, the notes of each file under its name, then a summary table (file,
    notes, lengths without a unit, problem). Code 1 when a file was not imported; the others are
    written all the same. Else `BARE_LENGTHS` when a file has lengths without a unit and no
    `--length-unit` was given (HF2-18)."""
    from hds.tool_import import harness_files, import_tool_files

    out = Path(args.output)
    if out.suffix.lower() in (".yml", ".yaml") or out.is_file():
        raise UsageError("with several files or a folder, give -o as the output folder.")
    files = harness_files(args.file)
    if not files:
        raise FileNotFoundError(
            f"There is no harness file of the tool in {', '.join(args.file)} (.yaml or .yml)."
        )
    left: list[tuple[str, str, str]] = []  # (file, cable, length) without a unit
    results = import_tool_files(
        files,
        out,
        args.templates,
        by_position=args.by_position,
        without_templates=args.without_templates,
        length_unit=args.length_unit,
        bare=left,
        write=not args.dry_run,
        replace_sidecar=args.replace_sidecar,
    )
    per_file = Counter(f for f, _c, _v in left) if args.length_unit is None else Counter()
    for r in results:
        _out(r.source.name)
        for t in r.templates:
            _out(f"  templates file found: {t}")
        for note in r.notes:
            _out(f"  note: {note}")
        for line in r.changes.lines() if r.changes else ():
            _out(f"  {line}")
        for p in r.written:
            _out(f"  wrote {p}")
        if r.problem:
            _out(f"  problem: {r.problem}")
    done = sum(r.ok for r in results)
    verb = "can be imported (dry run: nothing is written)" if args.dry_run else "imported"
    _out(f"summary: {done} of {len(results)} files {verb} into {out}")
    width = max(len("FILE"), *(len(r.source.name) for r in results))
    _out(f"{'FILE'.ljust(width)}  NOTES  BARE LENGTHS  PROBLEM")
    for r in results:
        notes = str(len(r.notes)) if r.ok else "-"
        lengths = str(per_file[r.source.name]) if r.ok else "-"
        problem = " ".join(r.problem.split()) or "-"
        _out(f"{r.source.name.ljust(width)}  {notes.ljust(5)}  {lengths.ljust(12)}  {problem}")
    bare = [r.source.name for r in results if r.ok and per_file[r.source.name]]
    if bare:
        _out(
            f"Lengths without a unit in {len(bare)} of the files, not written (WireViz would "
            "read them in metres; the notes above name the values); Check reports them "
            "(length-missing) until the length is typed with its unit. Or import again with "
            "--length-unit m or --length-unit mm to write them with the unit."
        )
    if done != len(results):
        return FAIL
    return BARE_LENGTHS if bare else OK


# ---- the block diagram of a project -----------------------------------------------------------
def _blocks_folder(args: argparse.Namespace) -> Path:
    if getattr(args, "items", None) is not None:  # new-harness: IF ... [DIR]
        args.ids, args.folder = _ids_and_folder(args.items)
    folder = Path(args.folder)
    if not folder.is_dir():
        raise FileNotFoundError(f"There is no folder {folder}.")
    return folder


def _diagram(folder: Path, config_arg: str | None = None) -> Any:
    """The block diagram of the folder, with the types of its config folder (`--config`, else
    `DIR/config`; `config/types.json`)."""
    from hds.blocks import FILE_NAME, blocks_path, load_blocks, project_types

    path = blocks_path(folder)
    if not path.is_file():
        raise FileNotFoundError(
            f"There is no block diagram {FILE_NAME} in {folder}; a project has one, next to its "
            "harnesses (docs/BLOCKS_FORMAT.md)."
        )
    config_dir = Path(config_arg) if config_arg is not None else folder / "config"
    return load_blocks(path, project_types(config_dir if config_dir.is_dir() else None))


def _library_devices(folder: Path, config_arg: str | None) -> tuple[list[str] | None, str]:
    """The device names of the connector library of the project, and why they are missing
    (None: the library links are not checked)."""
    from hds.config import LIBRARY_FILE, library_folder
    from hds.library import devices, load_library

    config_dir = Path(config_arg) if config_arg is not None else folder / "config"
    if config_arg is not None and not config_dir.is_dir():
        raise FileNotFoundError(f"There is no config folder {config_dir}.")
    if not config_dir.is_dir():
        return None, f"there is no config folder {config_dir}"
    lib_dir = library_folder(config_dir)
    if lib_dir is None:
        return None, f"{config_dir / LIBRARY_FILE} gives no library folder"
    if not lib_dir.is_dir():
        return None, f"there is no library folder {lib_dir}"
    return [d.name for d in devices(load_library(lib_dir))], ""


def _known_requirements(folder: Path, config_arg: str | None) -> tuple[tuple[str, ...] | None, str]:
    """The known requirement IDs of the project (`config/requirements.csv`), and why they are
    missing (None: the requirement IDs of the block diagram are not checked)."""
    from hds.reqs import LABEL, RequirementsError, load_requirements

    config_dir = Path(config_arg) if config_arg is not None else folder / "config"
    if config_arg is not None and not config_dir.is_dir():
        raise FileNotFoundError(f"There is no config folder {config_dir}.")
    try:
        known = load_requirements(config_dir if config_dir.is_dir() else None)
    except RequirementsError as exc:
        return None, str(exc).rstrip(".")
    if known is None:
        return None, f"there is no {LABEL}"
    return known.ids, ""


def cmd_blocks(args: argparse.Namespace) -> int:
    """`blocks check|list|export|verify|diff|rename|import-list|new-harness [DIR]`: the block
    diagram `system.blocks.yaml` of a project. Nothing is written into a harness `.yml`; only a
    rename changes the `mates_device` values of the sidecars that name the block, and
    new-harness writes new harness files (never over a file)."""
    from hds.block_outputs import (
        list_json,
        list_text,
        write_list,
    )
    from hds.blocks import FILE_NAME

    if args.action == "diff":  # a missing folder is a read error (2), not a change (1)
        return _blocks_diff(Path(args.folder), args)
    folder = _blocks_folder(args)
    diagram = _diagram(folder, getattr(args, "config", None))
    handler = {
        "verify": _blocks_verify,
        "rename": _blocks_rename,
        "import-list": _blocks_import_list,
        "new-harness": _blocks_new_harness,
    }.get(args.action)
    if handler is not None:
        return handler(folder, diagram, args)
    if args.action == "list":
        if args.export:
            if args.json:
                raise UsageError(
                    "--json writes to the standard output; the suffix of --export "
                    "chooses the format of the file."
                )
            _out(f"wrote {write_list(diagram, args.export)}")
        else:
            sys.stdout.write(list_json(diagram) if args.json else list_text(diagram))
        return OK
    library: list[str] | None = None
    why = "no block names a library device"
    if diagram.library_links():
        library, why = _library_devices(folder, getattr(args, "config", None))
    requirements: tuple[str, ...] | None = None
    why_reqs = "no block or interface names a requirement ID"
    if diagram.items_with_reqs():
        requirements, why_reqs = _known_requirements(folder, getattr(args, "config", None))
    problems = diagram.check(library, requirements)
    errors = [p for p in problems if p.severity == "error"]
    if args.action == "check":
        warnings = len(problems) - len(errors)
        library_state = "checked" if library is not None else f"not checked ({why})"
        reqs_state = "checked" if requirements is not None else f"not checked ({why_reqs})"
        if args.json:
            data = {
                "file": FILE_NAME,
                "errors": len(errors),
                "warnings": warnings,
                "library": library_state,
                "requirements": reqs_state,
                "problems": [p.to_dict() for p in problems],
            }
            _out(json.dumps(data, indent=2, ensure_ascii=False))
        else:
            for p in problems:
                _out(p.text())
            _out(
                f"{FILE_NAME}: {_count_of(len(diagram.blocks), 'block')}, "
                f"{_count_of(len(diagram.subsystems), 'subsystem')}, "
                f"{_count_of(len(diagram.interfaces), 'interface')}; "
                f"{_count_of(len(errors), 'error')}, {_count_of(warnings, 'warning')}; "
                f"library links {library_state}"
                + (f"; requirement IDs {reqs_state}" if diagram.items_with_reqs() else "")
            )
        return FAIL if errors else OK
    # export
    if args.paper is not None and not args.pdf:
        raise UsageError("--paper is the sheet of the PDF: give it with --pdf.")
    if errors:
        for p in errors:
            _err(p.text())
        _err(f"{FILE_NAME} is not drawn: fix the errors above (blocks check).")
        return FAIL
    return _blocks_drawings(folder, diagram, args)


def _change_marks(folder: Path, rev: str) -> Any:
    """`blocks export --mark-changes REV`: the marks of the changes of the block diagram since
    the Git revision REV (roadmap R73). Raises OSError or ValueError when Git or the revision
    cannot give them (then nothing is written)."""
    from hds.block_changes import change_marks, read_changes

    marks = change_marks(read_changes(folder, rev))
    _out(
        f"marking the changes since {rev}: {_count_of(len(marks.keys), 'item')} added or "
        f"changed, {len(marks.removed)} removed" + (", the title changed" if marks.title else "")
    )
    return marks


def _blocks_drawings(folder: Path, diagram: Any, args: argparse.Namespace) -> int:
    """`blocks export`: write the drawings that the options choose (SVG and PNG by default),
    of the whole diagram or of `--subsystem`, into `-o` or the project folder; with
    `--mark-changes REV` the changes since that Git revision are marked (off by default)."""
    from hds.block_outputs import subsystem_stem, write_drawing
    from hds.blocks import FILE_NAME

    stem = FILE_NAME.removesuffix(".yaml")
    if args.subsystem is not None:
        if diagram.subsystem(args.subsystem) is None:
            known = ", ".join(s.name for s in diagram.subsystems) or "none"
            raise UsageError(
                f"--subsystem {args.subsystem}: {FILE_NAME} has no subsystem of that name "
                f"(its subsystems: {known})."
            )
        stem = subsystem_stem(args.subsystem)
    marks = None
    if args.mark_changes is not None:
        try:
            marks = _change_marks(folder, args.mark_changes)
        except (OSError, ValueError) as exc:
            _err(f"{PROG} blocks export --mark-changes: {exc}")
            _err("Nothing was written: export without --mark-changes for a picture with no marks.")
            return FAIL
    out = Path(args.output) if args.output else folder
    out.mkdir(parents=True, exist_ok=True)
    chosen = ((".svg", args.svg), (".png", args.png), (".pdf", args.pdf))
    suffixes = [s for s, on in chosen if on] or [".svg", ".png"]
    for suffix in suffixes:
        path = out / (stem + suffix)
        if suffix == ".pdf":
            _blocks_pdf(folder, diagram, path, args, marks)
            continue
        _out(f"wrote {write_drawing(diagram, path, subsystem=args.subsystem, marks=marks)}")
    _shared_notices(diagram, args.subsystem)
    return OK


def _shared_notices(diagram: Any, subsystem: str | None) -> None:
    """`blocks export` of the whole diagram: a notice for each pair of lines that share a track
    (a safety net for lines through bend points: the router keeps its lines apart, HF3-09)."""
    if subsystem:
        return
    from hds.block_outputs import shared_tracks

    for a, b, at in shared_tracks(diagram):
        _out(
            f"notice: {a} and {b} share a line at {at}: they read as one link. Move a block or "
            "a bend point."
        )


def _blocks_pdf(
    folder: Path, diagram: Any, path: Path, args: argparse.Namespace, marks: Any = None
) -> None:
    """`blocks export --pdf`: one landscape page (A3 unless --paper A4) with the title line of
    the folder (project, file, Git revision, date); says how high its smallest text prints."""
    from hds.block_outputs import DEFAULT_PAPER, page_heading, write_pdf

    paper = args.paper or DEFAULT_PAPER
    heading = page_heading(folder, args.subsystem)
    page = write_pdf(
        diagram, path, subsystem=args.subsystem, paper=paper, heading=heading, marks=marks
    )
    _out(f"wrote {page.path} ({paper} landscape, smallest text {page.text_mm:.1f} mm)")


def _blocks_diff(folder: Path, args: argparse.Namespace) -> int:
    """`blocks diff [DIR] --since REV`: the subsystems, blocks and interfaces of the block
    diagram that were added, removed or changed since the Git revision REV
    (`hds.block_changes`), as text or written with `--export` (`.ods` or `.txt`). Code 0 when
    nothing changed, 1 for changes, 2 for wrong use or a diagram or revision that it cannot read
    (as `diff`)."""
    from hds.block_changes import SUFFIXES, read_changes, write_changes

    if args.export and Path(args.export).suffix.lower() not in SUFFIXES:
        raise UsageError(f"{Path(args.export).name}: diff writes an .ods or .txt file.")
    try:
        result = read_changes(folder, args.since)
    except (OSError, ValueError) as exc:  # 1 means "changed", so a read error is 2
        _err(f"{PROG} blocks: {exc}")
        return USAGE
    if args.export:
        _out(f"wrote {write_changes(result, args.export)}")
    sys.stdout.write(result.text())
    return FAIL if result.changed else OK


def _blocks_rename(folder: Path, diagram: Any, args: argparse.Namespace) -> int:
    """`blocks rename OLD NEW`: a block or a subsystem of system.blocks.yaml gets a new name,
    and each `mates_device: OLD` of the sidecars of the folder with it (not with --only-here).
    The list comes first; --dry-run writes nothing (roadmap R43)."""
    from hds import project_rename
    from hds.blocks import FILE_NAME, blocks_path, dump_blocks
    from hds.files import atomic_write

    old, new = args.old, args.new.strip()
    after = diagram.rename(old, new)
    if after == diagram:
        _out("nothing to change")
        return OK
    what = "subsystem" if diagram.subsystem(old) is not None else "block"
    _out(f"{FILE_NAME}: {what} {old} -> {new}")
    plan = project_rename.Plan() if args.only_here else project_rename.plan_device(folder, old, new)
    for line in plan.lines:
        _out(line)
    if args.only_here:
        _out("--only-here: the sidecars are left as they are")
    if args.dry_run:
        _out("dry run: nothing written")
        return OK
    atomic_write(blocks_path(folder), dump_blocks(after))
    project_rename.apply(plan)
    return OK


def _blocks_import_list(folder: Path, diagram: Any, args: argparse.Namespace) -> int:
    """`blocks import-list FILE [DIR]`: read back a list in the layout of Export list (`.ods` or
    `.csv`) into system.blocks.yaml (roadmap R62). The list of the changes comes first;
    --dry-run writes nothing; the old file stays in system.blocks.yaml.bak. Blocks and
    interfaces that the file does not list stay, unless --remove. Code 0, or 3 when a row or a
    cell of the file was not read (the list says which)."""
    from hds.block_import import ListImportError, import_list
    from hds.block_verify import built_by
    from hds.blocks import blocks_path, save_blocks
    from hds.connection_list import ProjectError, load_views

    source = Path(args.file)
    if not source.is_file():
        raise FileNotFoundError(f"There is no list {source}.")

    def harnesses(d: Any, ids: Sequence[str]) -> dict[str, tuple[str, ...]]:
        try:  # the harnesses of a moved or removed link are named (HF4-17)
            return built_by(d, load_views(folder), ids)
        except (ProjectError, OSError, ValueError):
            return {}

    try:
        result = import_list(diagram, source, folder, remove=args.remove, built_by=harnesses)
    except ListImportError as exc:
        raise UsageError(str(exc)) from exc
    sys.stdout.write(result.text())
    if args.dry_run:
        _out("dry run: nothing written")
    elif result.changed:
        path = blocks_path(folder)
        bak = path.with_name(path.name + ".bak")
        replaced = bak.is_file()  # one .bak level: say that the one before is gone (HF4-22)
        save_blocks(path, result.after)
        more = "; the .bak of the change before was replaced" if replaced else ""
        _out(f"wrote {path} (the old file is in {bak.name}{more})")
    return NOT_ALL_READ if result.notes else OK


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


def _ids_and_folder(items: list[str]) -> tuple[list[str], str]:
    """`blocks new-harness [IF ...] [DIR]`: the last word is the project folder when it is a
    folder, else the folder is this one."""
    if items and Path(items[-1]).is_dir():
        return items[:-1], items[-1]
    return list(items), "."


def _blocks_new_harness(folder: Path, diagram: Any, args: argparse.Namespace) -> int:
    """`blocks new-harness IF ... | --not-built [--model MODEL] [DIR] [--dry-run]`: a new
    harness for each interface, made as New harness… makes one (the end connectors of the
    library devices, harness.kind and harness.implements, no wire), each in its own file with
    the next free name; a link already built for the kind is left out (roadmap R70)."""
    from hds.block_harness import (
        NewHarnessError,
        batch_rows,
        kinds_of_harnesses,
        make_harnesses,
        project_library,
        taken_names,
    )
    from hds.block_verify import verify
    from hds.blocks import FILE_NAME
    from hds.connection_list import load_views

    if bool(args.ids) == bool(args.not_built):
        raise UsageError("give the interface ids (IF-1 IF-2 ...) or --not-built, not both.")
    errors = [p for p in diagram.check() if p.severity == "error"]
    if errors:
        for p in errors:
            _err(p.text())
        _err(f"{FILE_NAME} has errors: fix them first (blocks check).")
        return FAIL
    known = diagram.types.offered_kinds()
    if args.model is not None and args.model not in known:
        raise UsageError(f"--model: give one of {', '.join(known)}.")
    views = load_views(folder) if any(folder.glob("*.yml")) else []
    try:
        rows = batch_rows(
            diagram,
            verify(diagram, views),
            kinds_of_harnesses(views),
            taken_names(folder),
            args.ids or None,
            args.model,
            known,
        )
        config = Path(args.config) if args.config is not None else None
        made = make_harnesses(
            diagram, folder, rows, project_library(folder, config), dry_run=args.dry_run
        )
    except NewHarnessError as exc:
        raise UsageError(str(exc)) from exc
    for r in rows:
        if not r.tick:
            _out(f"{r.label}: left out, {r.note}")
    verb = "would write" if args.dry_run else "wrote"
    for m in made:
        _out(f"{verb} {m.path} ({m.interface}, kind {m.kind or 'not set'})")
    if not made:
        _out("nothing to make: every link is built" if rows else "no link to make")
    elif args.dry_run:
        _out("dry run: nothing written")
    return OK


def _blocks_verify(folder: Path, diagram: Any, args: argparse.Namespace) -> int:
    """`blocks verify [DIR]`: the harnesses of the folder against the planned block diagram.
    Exit code 1 when the diagram has an error (`blocks check`), a harness cannot be read, or a
    harness that implements an interface explicitly has a problem with it (an error finding);
    the other findings are warnings and an open interface is work to do, not a fault."""
    from hds.block_verify import verify
    from hds.blocks import FILE_NAME
    from hds.connection_list import load_views

    errors = [p for p in diagram.check() if p.severity == "error"]
    if errors:
        for p in errors:
            _err(p.text())
        _err(f"{FILE_NAME} is not verified: fix the errors above (blocks check).")
        return FAIL
    model = getattr(args, "model", None)
    known = diagram.types.offered_models(m for b in diagram.blocks for m in b.models)
    if model is not None and model not in known:
        raise UsageError(f"--model: give one of {', '.join(known)}.")
    if args.dry_run and not args.tie:
        raise UsageError("--dry-run goes with --tie.")
    if args.tie and args.json:
        raise UsageError("--tie lists what it writes as text: give it without --json.")
    views = load_views(folder)
    result = verify(diagram, views)
    sys.stdout.write(result.json(args.model) if args.json else result.text(args.model))
    if args.tie:
        _blocks_tie(folder, diagram, views, result, args.dry_run)
    return FAIL if result.errors else OK


def _blocks_tie(folder: Path, diagram: Any, views: Any, result: Any, dry_run: bool) -> None:
    """`blocks verify --tie`: write `harness.implements` into the sidecars of the harnesses that
    the diagram ties by interface name only (roadmap R54); the list comes first, --dry-run
    writes nothing. A harness that cannot be tied without doubt is listed and left."""
    from hds import project_rename
    from hds.block_tie import offer_ties

    offer = offer_ties(folder, diagram, views, result)
    if not offer.ties and not offer.left:
        _out("tie by id: every harness is tied by id already, or by nothing")
        return
    _out("tie by id:")
    for line in offer.lines:
        _out(f"  {line}")
    if dry_run:
        _out("dry run: nothing written")
        return
    written = project_rename.apply(offer.plan)
    if written:
        n = len(written)
        _out(f"tied {n} harness{'' if n == 1 else 'es'} by id (each sidecar has a .bak copy)")


def _types_folders(args: argparse.Namespace) -> tuple[Path, Path]:
    folder = Path(args.folder)
    if not folder.is_dir():
        raise FileNotFoundError(f"There is no folder {folder}.")
    config_dir = Path(args.config) if args.config is not None else folder / "config"
    return folder, config_dir


def _types_list(config_dir: Path, as_json: bool) -> int:
    from hds.block_icons import SHIPPED_PICTURES, PictureError, load_picture
    from hds.vocabulary import FieldDef, load_types, own_entries

    t = load_types(config_dir if config_dir.is_dir() else None)

    def picture(icon: str) -> str:
        if not icon:
            return ""
        try:
            load_picture(icon, config_dir)
        except PictureError as exc:
            return f"; picture {icon} (cannot be used: {exc})"
        return f"; picture {icon}"

    if as_json:
        data = {
            "block_types": [
                {"key": b.key, "name": b.name, "models": b.models, "icon": b.icon,
                 "fields": [f.to_dict() for f in b.fields],
                 "shipped": b.shipped, "hidden": b.hidden}
                for b in t.block_types
            ],
            "models": [
                {"key": m.key, "name": m.name, "shipped": m.shipped, "hidden": m.hidden}
                for m in t.models
            ],
            "interface_types": [
                {"key": i.key, "name": i.name, "fields": [f.to_dict() for f in i.fields],
                 "lines": list(i.lines), "shipped": i.shipped, "hidden": i.hidden}
                for i in t.interface_types
            ],
            "harness_kinds": [
                {"key": k.key, "name": k.name, "shipped": k.shipped, "hidden": k.hidden}
                for k in t.harness_kinds
            ],
            "terminations": [
                {"key": x.key, "name": x.name, "crimped": x.crimped, "shipped": x.shipped,
                 "hidden": x.hidden}
                for x in t.terminations
            ],
            "own": own_entries(t),
            "pictures": list(SHIPPED_PICTURES),
        }  # fmt: skip
        _out(json.dumps(data, indent=2, ensure_ascii=False))
        return OK

    def mark(shipped: bool, hidden: bool) -> str:
        return " (shipped)" * shipped + " (hidden)" * hidden

    def fields(defs: tuple[FieldDef, ...]) -> str:
        """`; fields Part number, Power [W] (number, sum)`."""
        if not defs:
            return ""
        texts = [
            f.label + (f" ({'number, sum' if f.sum else 'number'})" if f.number else "")
            for f in defs
        ]
        return f"; fields {', '.join(texts)}"

    lines = [f"Types of {config_dir} (shipped, then config/types.json):", "Block types:"]
    lines += [
        f"  {b.key}: {b.name}; {'has models' if b.models else 'serves every model'}"
        f"{picture(b.icon)}{fields(b.fields)}{mark(b.shipped, b.hidden)}"
        for b in t.block_types
    ]
    lines.append("Models:")
    lines += [f"  {m.key}: {m.name}{mark(m.shipped, m.hidden)}" for m in t.models]
    lines.append("Interface types:")
    lines += [
        f"  {i.key}: {i.name}{fields(i.fields)}"
        f"{'; lines ' + ', '.join(i.lines) if i.lines else ''}{mark(i.shipped, i.hidden)}"
        for i in t.interface_types
    ]
    lines.append("Harness kinds:")
    lines += [f"  {k.key}: {k.name}{mark(k.shipped, k.hidden)}" for k in t.harness_kinds]
    lines.append("Pin terminations:")
    lines += [
        f"  {x.key}: {x.name}; {'crimped' if x.crimped else 'not crimped'}"
        f"{mark(x.shipped, x.hidden)}"
        for x in t.terminations
    ]
    lines.append(
        "Pictures of the tool (icon of a block type; or an SVG file in config/icons/): "
        + ", ".join(SHIPPED_PICTURES)
    )
    _out("\n".join(lines))
    return OK


def _types_icon(value: str, pictures: dict[str, bytes]) -> str:
    """The `icon` of `--icon` / `types picture`: a path of an SVG file is copied into
    config/icons/ (added to `pictures`) and named by its file name; anything else is the name
    as given (checked by the types)."""
    from hds.block_icons import check_icon

    path = Path(value)
    if ("/" in value or "\\" in value) and path.suffix.lower() == ".svg":
        if not path.is_file():
            raise FileNotFoundError(f"There is no file {path}.")
        pictures[path.name] = path.read_bytes()
        return path.name
    bad = check_icon(value)
    if bad is not None:
        raise UsageError(f"{value}: {bad}")
    return value


def _types_field(config_dir: Path, args: argparse.Namespace) -> Any:
    """The plan of `types field`: add the field to the type, or change its unit, kind and sum."""
    from hds import types_edit
    from hds.vocabulary import FieldDef, item, load_types

    types = load_types(config_dir if config_dir.is_dir() else None)
    x = item(types, args.section, args.key)
    if x is None:
        raise UsageError(
            f"{args.key}: no {args.section} entry of that name (types list shows them)."
        )
    old = next((f for f in getattr(x, "fields", ()) if f.name == args.name), None)
    number = args.number or args.sum or (old is not None and old.number and not args.text)
    new = FieldDef(
        args.name,
        args.unit if args.unit is not None else (old.unit if old else ""),
        number,
        args.sum or (old is not None and old.sum and number and not args.no_sum),
    )
    try:
        return types_edit.plan_field_change(
            _types_folders(args)[0], config_dir, args.section, args.key, new, args.all_types
        )
    except types_edit.TypesEditError as exc:
        raise UsageError(str(exc)) from None


def _types_lines(config_dir: Path, args: argparse.Namespace) -> Any:
    """The plan of `types lines`: the lines that a link of the interface type must carry (R71)."""
    from hds import types_edit
    from hds.vocabulary import (
        InterfaceType,
        TypesError,
        item,
        lines_from_text,
        load_types,
        with_lines,
    )

    types = load_types(config_dir if config_dir.is_dir() else None)
    if not isinstance(item(types, "interface_types", args.key), InterfaceType):
        raise UsageError(f"{args.key}: no interface type of that name (types list shows them).")
    try:
        changed = with_lines(types, args.key, lines_from_text(args.lines))
    except TypesError as exc:
        raise UsageError(str(exc)) from None
    return types_edit.plan_change(config_dir, changed)


def cmd_types(args: argparse.Namespace) -> int:
    """`types list|add|rename|remove|picture|lines|field|field-rename|field-remove`: the block
    types, models, interface types, harness kinds and pin terminations of a project
    (`config/types.json`), the lines that a link of an interface type must carry (R71) and the
    own fields of the block and interface types (R48). A rename
    or a removal goes through the block diagram, the sidecars and the kind folders of the
    project folder."""
    from dataclasses import replace

    from hds import types_edit
    from hds.vocabulary import (
        BlockType,
        InterfaceType,
        Named,
        Termination,
        fallback_block,
        fallback_interface,
        item,
        load_types,
        put,
    )

    folder, config_dir = _types_folders(args)
    if args.action == "list":
        return _types_list(config_dir, args.json)
    pictures: dict[str, bytes] = {}
    if args.action == "picture":
        types = load_types(config_dir if config_dir.is_dir() else None)
        old = item(types, "block_types", args.key)
        if not isinstance(old, BlockType):
            raise UsageError(f"{args.key}: no block type of that name (types list shows them).")
        icon = "" if args.icon == "none" else _types_icon(args.icon, pictures)
        plan = types_edit.plan_change(
            config_dir, put(types, "block_types", replace(old, icon=icon)), pictures
        )
    elif args.action == "add":
        types = load_types(config_dir if config_dir.is_dir() else None)
        if item(types, args.section, args.key) is not None:
            raise UsageError(f"{args.key}: {args.section} already has it; use rename or edit.")
        if args.models and args.section != "block_types":
            raise UsageError("--models: only for a block type (block_types).")
        if args.not_crimped and args.section != "terminations":
            raise UsageError("--not-crimped: only for a pin termination (terminations).")
        if args.icon and args.section != "block_types":
            raise UsageError("--icon: only for a block type (block_types).")
        new: BlockType | InterfaceType | Named | Termination
        if args.section == "block_types":
            new = replace(fallback_block(args.key, known=True), models=bool(args.models))
        elif args.section == "interface_types":
            new = fallback_interface(args.key, known=True)
        elif args.section == "terminations":
            new = Termination(args.key, args.key, crimped=not args.not_crimped)
        else:
            new = Named(args.key, args.key)
        if args.name:
            new = replace(new, name=args.name)
            if isinstance(new, BlockType):
                new = replace(new, new_name=args.name[:1].upper() + args.name[1:])
        if args.icon and isinstance(new, BlockType):
            new = replace(new, icon=_types_icon(args.icon, pictures))
        plan = types_edit.plan_change(config_dir, put(types, args.section, new), pictures)
    elif args.action == "lines":
        plan = _types_lines(config_dir, args)
    elif args.action == "field":
        plan = _types_field(config_dir, args)
    elif args.action == "field-rename":
        plan = types_edit.plan_field_rename(
            folder, config_dir, args.section, args.key, args.old, args.new, args.all_types
        )
    elif args.action == "field-remove":
        plan = types_edit.plan_field_remove(
            folder, config_dir, args.section, args.key, args.name, args.drop_values
        )
    elif args.action == "rename":
        plan = types_edit.plan_rename(folder, config_dir, args.section, args.old, args.new)
    else:
        plan = types_edit.plan_remove(folder, config_dir, args.section, args.key, args.replace_with)
    for line in types_edit.lines_of(plan):
        _out(line)
    if args.dry_run:
        _out("dry run: nothing written")
        return OK
    types_edit.apply(plan)
    return OK


def cmd_standard(args: argparse.Namespace) -> int:
    """`standard list|save|apply`: the team standards (a config folder saved under a name) in the
    standards folder (`--standards`, `HDS_STANDARDS`, else the user's settings folder)."""
    from hds import standards as st

    top = Path(args.standards) if args.standards else st.default_folder()
    if args.action == "list":
        found = st.standards(top)
        if args.json:
            data = {
                "folder": str(top),
                "standards": [
                    {"name": s.name, "version": s.version, "description": s.description,
                     "saved_on": s.saved_on, "saved_with": s.saved_with}
                    for s in found
                ],
            }  # fmt: skip
            _out(json.dumps(data, indent=2, ensure_ascii=False))
            return OK
        lines = [f"Team standards in {top}:"]
        lines += [
            f"  {s.name}"
            + (f" (version {s.version})" if s.version else "")
            + (f", saved {s.saved_on}" if s.saved_on else "")
            + (f": {s.description}" if s.description else "")
            for s in found
        ] or ["  none yet; save one with: harness-design-studio standard save NAME"]
        _out("\n".join(lines))
        return OK
    config_dir = Path(args.config) if args.config else Path("config")
    if args.action == "save":
        plan = st.save_plan(
            config_dir,
            top,
            args.name,
            version=args.version or "",
            description=args.description or "",
            replace=args.replace,
        )
    else:
        plan = st.apply_plan(top, args.name, config_dir, replace=args.replace)
    for line in st.lines_of(plan):
        _out(line)
    if args.dry_run:
        _out("dry run: nothing written")
        return OK
    if not plan.empty:
        st.apply(plan, check=config_dir if args.action == "apply" else None)
    return OK


def cmd_gui(args: argparse.Namespace) -> int:
    argv: list[str] = []
    if args.file:
        argv.append(str(_input(args.file)))
    try:
        app = importlib.import_module("hds.gui.app")
    except ImportError as exc:
        _err(QT_MISSING.format(exc=exc))
        return USAGE
    gui_main = getattr(app, "main", None)
    if not callable(gui_main):
        _err("The Workbench cannot start: hds.gui.app has no main().")
        return USAGE
    return int(gui_main(argv) or 0)  # empty workspace unless a file is given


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
    p.add_argument("--config", help="the config folder (default: none)")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog=PROG, description="Harness Design Studio on the WireViz core (works offline)."
    )
    ap.add_argument("--version", action="version", version=_version())
    sub = ap.add_subparsers(dest="command", metavar="command")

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
        help="the config folder (default: none; with --project: config/ in DIR when it exists)",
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
    _harness_args(p)
    p.add_argument("-o", "--output", help="output folder (default: next to the file)")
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
    p.set_defaults(fn=cmd_export)

    p = sub.add_parser("config", help="make a config folder (files to fill in)")
    p.add_argument("dir", help="the config folder")
    p.add_argument("--apply-profile", metavar="NAME", help="write the files of a profile")
    p.add_argument(
        "--reviewed", action="store_true", help="mark filled-in profile files as reviewed"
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
    p.add_argument("file", help="CSV, TSV, JSON or XLSX parts list")
    p.add_argument("--config", required=True, help="the config folder")
    p.set_defaults(fn=cmd_import_parts)

    p = sub.add_parser(
        "wires",
        help="import or export the wire list of a harness; list the box pins of a folder",
    )
    p.add_argument("file", nargs="?", help="the WireViz .yml file")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--import", dest="import_", metavar="FILE", help=".csv, .tsv, .xlsx or .ods")
    g.add_argument(
        "--export", metavar="FILE", help=".csv or .tsv (with --project also .ods or .json)"
    )
    p.add_argument(
        "--project",
        metavar="DIR",
        help="list the box pins that the harnesses of this folder reach (connection list)",
    )
    p.add_argument(
        "--format",
        choices=("tsv", "json"),
        help="with --project: the connection list as TSV (default) or the interfaces between "
        "the devices as JSON",
    )
    p.add_argument(
        "--since",
        metavar="REV",
        help="with --project: list the interfaces and box pins that changed since this Git "
        "revision (a tag, branch or commit)",
    )
    p.add_argument(
        "--trace",
        metavar="FILE",
        help="with --project: write the requirement trace matrix (sidecar reqs) to .ods, .tsv "
        "or .csv",
    )
    p.add_argument(
        "--mate",
        metavar="DEVICE",
        help="with --project: the safe-to-mate sheet of one device (its box pins with Expected "
        "left to fill in) as TSV, or written with --export to .ods, .tsv or .csv",
    )
    p.add_argument(
        "--force",
        action="store_true",
        help="with --project --export: replace a file whose Mate or Chain test sheet holds "
        "filled-in rows (a dated copy of it is kept)",
    )
    p.add_argument(
        "--config",
        help="the config folder: its naming.json renames imported signals; with --trace its "
        "requirements.csv lists the known requirement IDs (default: config/ in DIR)",
    )
    p.set_defaults(fn=cmd_wires)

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

    p = sub.add_parser(
        "library", help="list, add and save connectors and devices of a connector library"
    )
    acts = p.add_subparsers(dest="action", metavar="action", required=True)

    def lib_args(q: argparse.ArgumentParser) -> None:
        g = q.add_mutually_exclusive_group(required=True)
        g.add_argument("--dir", metavar="DIR", help="the library folder")
        g.add_argument(
            "--config", metavar="DIR", help="the config folder; its library.json names the folder"
        )

    q = acts.add_parser("list", help="list the connectors, cables and devices of the library")
    q.add_argument("search", nargs="?", help="list only the entries that match these words")
    q.add_argument(
        "--search",
        dest="search_text",
        metavar="TEXT",
        help="the same as SEARCH: a name or a part number (pn, mpn, part_id)",
    )
    lib_args(q)
    q = acts.add_parser(
        "add", help="add a library connector or cable to a harness (next free name)"
    )
    q.add_argument("entry", help="the entry name (NAME, or NAME:ITEM)")
    q.add_argument("file", help="the WireViz .yml file to change")
    lib_args(q)
    q = acts.add_parser(
        "update",
        help="take the library version of a connector added from the library (library-drift)",
    )
    q.add_argument(
        "file",
        help="the WireViz .yml file to change; with --project, the library entry to update",
    )
    q.add_argument(
        "connector",
        nargs="*",
        help="the connectors; the sidecar library of each names its entry",
    )
    lib_args(q)
    q.add_argument(
        "--project",
        metavar="DIR",
        help="update the entry FILE in each harness of the project folder DIR that uses it",
    )
    q.add_argument(
        "--dry-run",
        action="store_true",
        help="with --project: say what the update would change and write nothing",
    )
    q.add_argument(
        "--all",
        action="store_true",
        help="update each connector whose sidecar names a library entry",
    )
    q.add_argument(
        "--force",
        action="store_true",
        help="take the library version also when the connector was changed in the harness "
        "since the add (sidecar library_hash); without it the update lists what it would "
        "overwrite and changes nothing",
    )
    q = acts.add_parser(
        "used", help="list the harnesses of a project that use a library entry, with their state"
    )
    q.add_argument("entry", nargs="?", help="the entry name (default: each entry used)")
    q.add_argument(
        "--project", metavar="DIR", default=".", help="the project folder (default: this folder)"
    )
    lib_args(q)
    q.add_argument("--json", action="store_true", help="print JSON")
    q = acts.add_parser("save", help="save a connector or cable of a harness to the library")
    q.add_argument("file", help="the WireViz .yml file")
    q.add_argument("item", help="the connector or cable to save")
    lib_args(q)
    q.add_argument("--name", help="the entry name (default: the connector name)")
    q.add_argument("--replace", action="store_true", help="replace an entry of that name")
    q = acts.add_parser("devices", help="list the devices of the library and their connectors")
    lib_args(q)
    q = acts.add_parser(
        "add-device", help="add the connectors of a device to a harness (DEVICE_CONNECTOR)"
    )
    q.add_argument("file", help="the WireViz .yml file to change")
    q.add_argument("device", help="the device name (the name of its entry file)")
    lib_args(q)
    q.add_argument(
        "--connector",
        action="append",
        metavar="ID",
        help="add this connector of the device, also an excluded one (repeatable)",
    )
    q.add_argument("--all", action="store_true", help="add every connector, also the excluded ones")
    q = acts.add_parser(
        "import-device", help="write a device from a table (CSV or .ods) to the library"
    )
    q.add_argument("table", help="the device table (.csv in UTF-8, or .ods: its first sheet)")
    q.add_argument("--name", required=True, help="the device name (the entry file name)")
    lib_args(q)
    q.add_argument("--replace", action="store_true", help="replace a device of that name")
    q = acts.add_parser(
        "import-kicad", help="write the connectors of a KiCad netlist to the library as a device"
    )
    q.add_argument("netlist", help="the KiCad netlist (.net, S-expression, KiCad 5 to 9)")
    q.add_argument("--name", help="the device name (the entry file name)")
    q.add_argument(
        "--connector",
        action="append",
        metavar="REF",
        help="import this connector part (repeatable); default: the parts that start ticked",
    )
    q.add_argument("--all", action="store_true", help="import every connector part")
    q.add_argument("--list", action="store_true", help="list the connector parts and write nothing")
    q.add_argument("--replace", action="store_true", help="replace a device of that name")
    q.add_argument("--dir", "--library", dest="dir", metavar="DIR", help="the library folder")
    q.add_argument(
        "--config",
        metavar="DIR",
        help="the config folder: its library.json gives the folder, exclude and kicad",
    )
    q = acts.add_parser(
        "import-templates",
        help="write the part templates of the tool format (connectors, cables) to the library",
    )
    q.add_argument(
        "templates", metavar="FILE", help="a templates file of the tool, or its templates folder"
    )
    lib_args(q)
    q.add_argument("--replace", action="store_true", help="replace entries of the same name")
    q.add_argument(
        "--by-position",
        action="store_true",
        help="read a pinlevel or pinfunction list with another number of values than pins in "
        "the order of the pins (without it, such a list is not written)",
    )
    p.set_defaults(fn=cmd_library)

    p = sub.add_parser(
        "import-tool",
        help="import harness files of the tool format (pinlevel, pinfunction), one or many",
    )
    p.add_argument(
        "file",
        nargs="+",
        help="the harness file of the tool (.yaml); several files or a folder import into the "
        "folder -o, with a summary",
    )
    p.add_argument(
        "--templates",
        action="append",
        default=[],
        metavar="FILE",
        help="a templates file or folder of the tool, for <<: *name (repeatable; without it, "
        "the templates files next to the harness are used when they hold all its templates)",
    )
    p.add_argument(
        "--without-templates",
        action="store_true",
        help="import a part whose template is not found with only the pins and wires that the "
        "harness uses (a note on the drawing says so)",
    )
    p.add_argument(
        "-o",
        "--output",
        required=True,
        help="the WireViz .yml file to write; with several files or a folder, the folder",
    )
    p.add_argument(
        "--by-position",
        action="store_true",
        help="read a pinlevel or pinfunction list with another number of values than pins in "
        "the order of the pins (without it, such a list is not written)",
    )
    p.add_argument(
        "--length-unit",
        choices=("m", "mm"),
        help="the unit of the cable lengths without a unit, written into the .yml (without it, "
        "they are not written, Check reports them and the exit code is 3)",
    )
    p.add_argument(
        "--dry-run",
        action="store_true",
        help="print the notes and, over a harness that is there, the change list; write nothing",
    )
    p.add_argument(
        "--replace-sidecar",
        action="store_true",
        help="over a harness that is there, write a new sidecar (without it, the sidecar data "
        "made in HDS, such as implements, mates, reqs and check records, is kept)",
    )
    p.set_defaults(fn=cmd_import_tool)

    p = sub.add_parser(
        "blocks",
        help="check, list, draw and compare the block diagram of a project (system.blocks.yaml)",
    )
    acts = p.add_subparsers(dest="action", metavar="action", required=True)
    folder_help = "the project folder that holds system.blocks.yaml (default: this folder)"
    q = acts.add_parser("check", help="check the block diagram; exit with code 1 on an error")
    q.add_argument("folder", nargs="?", default=".", metavar="DIR", help=folder_help)
    q.add_argument(
        "--config",
        metavar="DIR",
        help="the config folder whose library.json gives the library and whose requirements.csv "
        "lists the known requirement IDs (default: DIR/config)",
    )
    q.add_argument("--json", action="store_true", help="the result as JSON")
    q = acts.add_parser("list", help="list the blocks and the interfaces")
    q.add_argument("folder", nargs="?", default=".", metavar="DIR", help=folder_help)
    q.add_argument(
        "--export", metavar="FILE", help="write the list to a .txt, .csv, .ods or .json file"
    )
    q.add_argument("--json", action="store_true", help="the list as JSON on the standard output")
    q = acts.add_parser("export", help="draw the block diagram as SVG and PNG (or PDF)")
    q.add_argument("folder", nargs="?", default=".", metavar="DIR", help=folder_help)
    q.add_argument("--svg", action="store_true", help="write system.blocks.svg")
    q.add_argument("--png", action="store_true", help="write system.blocks.png")
    q.add_argument(
        "--pdf",
        action="store_true",
        help="write system.blocks.pdf: one landscape page for a review, with a title line "
        "(project, file, Git revision, date)",
    )
    q.add_argument(
        "--paper",
        choices=("A3", "A4"),
        help="the sheet of the PDF (default: A3)",
    )
    q.add_argument("-o", "--output", metavar="OUT", help="the output folder (default: DIR)")
    q.add_argument(
        "--subsystem",
        metavar="NAME",
        help="draw only this subsystem, with the blocks outside it that it has interfaces with "
        "(system.blocks.NAME.svg and .png, or .pdf)",
    )
    q.add_argument(
        "--mark-changes",
        metavar="REV",
        help="for a review: outline the subsystems, blocks and links added or changed since the "
        "Git revision REV (a tag such as v2, a branch or a commit) and name what was removed in "
        "a legend line (as blocks diff --since; off by default)",
    )
    q = acts.add_parser(
        "verify",
        help="compare the harnesses of the folder with the planned interfaces of the diagram",
    )
    q.add_argument("folder", nargs="?", default=".", metavar="DIR", help=folder_help)
    q.add_argument(
        "--model",
        metavar="MODEL",
        help="show the state for this model only (default: every model): FM, EM, QM, Flatsat or "
        "a model of config/types.json",
    )
    q.add_argument("--json", action="store_true", help="the result as JSON")
    q.add_argument(
        "--tie",
        action="store_true",
        help="write harness.implements into the sidecar of each harness that is tied to its "
        "interfaces by name only, so the tie no longer depends on names (the list comes first)",
    )
    q.add_argument("--dry-run", action="store_true", help="with --tie: show what would change only")
    q = acts.add_parser(
        "diff",
        help="list the subsystems, blocks and interfaces that changed since a Git revision; "
        "exit with code 1 on a change",
    )
    q.add_argument("folder", nargs="?", default=".", metavar="DIR", help=folder_help)
    q.add_argument(
        "--since",
        required=True,
        metavar="REV",
        help="the Git revision (a tag, a branch or a commit) to compare with",
    )
    q.add_argument("--export", metavar="FILE", help="also write the changes to a .ods or .txt file")
    q = acts.add_parser(
        "rename",
        help="rename a block or a subsystem, and each mates_device that names it in the sidecars "
        "of the folder (the list comes first)",
    )
    q.add_argument("old", metavar="OLD", help="the name of the block or subsystem now")
    q.add_argument("new", metavar="NEW", help="its new name")
    q.add_argument("folder", nargs="?", default=".", metavar="DIR", help=folder_help)
    q.add_argument("--config", metavar="DIR", help="the config folder (default: DIR/config)")
    q.add_argument(
        "--only-here",
        action="store_true",
        help="rename in system.blocks.yaml only; the sidecars keep the old name",
    )
    q.add_argument("--dry-run", action="store_true", help="show what would change only")
    q = acts.add_parser(
        "import-list",
        help="read back a block list changed in a spreadsheet (.ods or .csv in the layout of "
        "blocks list --export); the list of the changes comes first",
    )
    q.add_argument("file", metavar="FILE", help="the .ods or .csv list")
    q.add_argument("folder", nargs="?", default=".", metavar="DIR", help=folder_help)
    q.add_argument("--config", metavar="DIR", help="the config folder (default: DIR/config)")
    q.add_argument(
        "--remove",
        action="store_true",
        help="remove the blocks and interfaces that the file does not list (without it, they stay)",
    )
    q.add_argument("--dry-run", action="store_true", help="show what would change only")
    q = acts.add_parser(
        "new-harness",
        help="make a new harness for each interface (its end connectors from the library, "
        "harness.kind and harness.implements, no wire), each in a new file",
        usage=f"{PROG} blocks new-harness [IF ...] [DIR] [--not-built] [--model MODEL] "
        "[--config DIR] [--dry-run]",
    )
    q.add_argument(
        "items",
        nargs="*",
        metavar="IF",
        help="the interface ids (IF-1 IF-2 ...), then optionally DIR, the project folder "
        "(default: this folder)",
    )
    q.add_argument(
        "--not-built",
        action="store_true",
        help="every interface that no harness of the kind builds yet (with --model: every "
        "interface that the model needs)",
    )
    q.add_argument(
        "--model",
        metavar="MODEL",
        help="the kind of the new harnesses (default: the model the link needs that is not "
        "built yet): FM, EM, QM, Flatsat or a model or harness kind of config/types.json",
    )
    q.add_argument("--config", metavar="DIR", help="the config folder (default: DIR/config)")
    q.add_argument("--dry-run", action="store_true", help="show what would be written only")
    p.set_defaults(fn=cmd_blocks)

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

    p = sub.add_parser(
        "types",
        help="list, add, rename or remove the block types, models, interface types, harness "
        "kinds and pin terminations of a project (config/types.json); a rename goes through "
        "every file that uses it",
    )
    acts = p.add_subparsers(dest="action", metavar="action", required=True)
    sections = ("block_types", "models", "interface_types", "harness_kinds", "terminations")

    def common(q: argparse.ArgumentParser) -> None:
        q.add_argument(
            "folder",
            nargs="?",
            default=".",
            metavar="DIR",
            help="the project folder (the harnesses and system.blocks.yaml; default: this folder)",
        )
        q.add_argument("--config", metavar="DIR", help="the config folder (default: DIR/config)")

    def writing(q: argparse.ArgumentParser) -> None:
        common(q)
        q.add_argument("--dry-run", action="store_true", help="show what would change only")

    q = acts.add_parser("list", help="the shipped types and those of config/types.json")
    common(q)
    q.add_argument("--json", action="store_true", help="the list as JSON")
    q = acts.add_parser(
        "add", help="add a new block type, model, interface type, kind or pin termination"
    )
    q.add_argument("section", choices=sections)
    q.add_argument("key", help="the name the files write (type: lab, models: [PFM])")
    q.add_argument("--name", help="the text a person reads (default: the key)")
    q.add_argument(
        "--models",
        action="store_true",
        help="a block type whose blocks have models (one harness per common model)",
    )
    q.add_argument(
        "--not-crimped",
        action="store_true",
        help="a pin termination that needs no crimp tool (as solder)",
    )
    q.add_argument(
        "--icon",
        metavar="PICTURE",
        help="the picture of a block type: a picture of the tool (types list shows them), the "
        "file name of an SVG picture in config/icons/, or the path of an SVG file to copy there",
    )
    writing(q)
    q = acts.add_parser(
        "picture",
        help="give a block type a picture (or none): a picture of the tool, an SVG picture in "
        "config/icons/, or the path of an SVG file to copy there",
    )
    q.add_argument("key", help="the block type (its name in the files)")
    q.add_argument("icon", metavar="PICTURE", help="the picture, or none to take it away")
    writing(q)
    q = acts.add_parser(
        "rename",
        help="rename a name everywhere: config/types.json, system.blocks.yaml, the sidecars "
        "(harness.kind, pin termination) and config/kinds/<KIND>/; onto an existing name, the "
        "two become one",
    )
    q.add_argument("section", choices=sections)
    q.add_argument("old")
    q.add_argument("new")
    writing(q)
    q = acts.add_parser(
        "remove",
        help="remove a name (a shipped one is hidden); a name in use needs --replace-with",
    )
    q.add_argument("section", choices=sections)
    q.add_argument("key")
    q.add_argument("--replace-with", metavar="NAME", help="the name that takes its place")
    writing(q)
    q = acts.add_parser(
        "lines",
        help="set the lines that every link of an interface type must carry (blocks verify "
        "warns link-line-missing when its harness has no wire for one); '' for none",
    )
    q.add_argument("key", help="the interface type (its name in the files)")
    q.add_argument(
        "lines", help="the line names with commas between them, such as 'TX+, TX-, RX+, RX-, GND'"
    )
    writing(q)
    typed = ("block_types", "interface_types")
    q = acts.add_parser(
        "field",
        help="add an own field to a block type or an interface type (the values go under "
        "fields: in system.blocks.yaml), or change its unit, kind or sum",
    )
    q.add_argument("section", choices=typed)
    q.add_argument("key", help="the type (its name in the files)")
    q.add_argument("name", help="the name of the field, such as 'Part number' or Power")
    q.add_argument("--unit", help="the unit of the value, such as W or kg ('' for none)")
    kind = q.add_mutually_exclusive_group()
    kind.add_argument("--number", action="store_true", help="the field holds a number")
    kind.add_argument("--text", action="store_true", help="the field holds a text (the default)")
    total = q.add_mutually_exclusive_group()
    total.add_argument(
        "--sum",
        action="store_true",
        help="a number field added up in the outputs: per subsystem (block type) or over the "
        "links of each block (interface type)",
    )
    total.add_argument("--no-sum", action="store_true", help="no longer add the field up")
    q.add_argument(
        "--all-types",
        action="store_true",
        help="change the field of this name of every other type of the section too",
    )
    writing(q)
    q = acts.add_parser(
        "field-rename",
        help="rename an own field of a type; the values in system.blocks.yaml follow",
    )
    q.add_argument("section", choices=typed)
    q.add_argument("key", help="the type (its name in the files)")
    q.add_argument("old")
    q.add_argument("new")
    q.add_argument(
        "--all-types",
        action="store_true",
        help="rename the field of this name of every other type of the section too",
    )
    writing(q)
    q = acts.add_parser(
        "field-remove",
        help="remove an own field of a type; a field that holds values needs --drop-values",
    )
    q.add_argument("section", choices=typed)
    q.add_argument("key", help="the type (its name in the files)")
    q.add_argument("name")
    q.add_argument(
        "--drop-values",
        action="store_true",
        help="take the values of the field out of system.blocks.yaml too",
    )
    writing(q)
    p.set_defaults(fn=cmd_types)

    p = sub.add_parser(
        "standard",
        help="save the config folder of a project as a team standard, list the standards, or "
        "apply one to a config folder (a new project starts from it)",
    )
    acts = p.add_subparsers(dest="action", metavar="action", required=True)

    def where(q: argparse.ArgumentParser) -> None:
        q.add_argument(
            "--standards",
            metavar="DIR",
            help="the standards folder (default: HDS_STANDARDS, else the user's settings folder)",
        )

    q = acts.add_parser("list", help="the standards of the standards folder")
    where(q)
    q.add_argument("--json", action="store_true", help="the list as JSON")
    q = acts.add_parser("save", help="save a config folder as the standard NAME")
    q.add_argument("name", metavar="NAME")
    q.add_argument("--config", metavar="DIR", help="the config folder (default: ./config)")
    q.add_argument("--version", help="a version text of the standard, such as 2 or 2026-12")
    q.add_argument("--description", metavar="TEXT", help="what the standard is for")
    q.add_argument("--replace", action="store_true", help="replace a standard of that name")
    q.add_argument("--dry-run", action="store_true", help="show what would be written only")
    where(q)
    q = acts.add_parser(
        "apply",
        help="copy the standard NAME into a config folder: new files are added, a file that "
        "differs stays unless --replace",
    )
    q.add_argument("name", metavar="NAME")
    q.add_argument("--config", metavar="DIR", help="the config folder (default: ./config)")
    q.add_argument(
        "--replace", action="store_true", help="also replace the files that differ (with .bak)"
    )
    q.add_argument("--dry-run", action="store_true", help="show what would change only")
    where(q)
    p.set_defaults(fn=cmd_standard)

    p = sub.add_parser("gui", help="open the Workbench (empty unless a file is given)")
    p.add_argument("file", nargs="?", help="a WireViz .yml file to open")
    p.set_defaults(fn=cmd_gui)
    return ap


def _import_hint(exc: BaseException) -> str:
    """The command that imports a harness of the tool format (`ToolFormatError`), or the
    option that gives the templates file the import did not find (`MissingTemplatesError`)."""
    from hds.adapter import ToolFormatError
    from hds.tool_import import MissingTemplatesError

    if isinstance(exc, MissingTemplatesError):
        return (
            " Use --templates FILE (or the templates folder), or --without-templates to import "
            "these parts with only the pins and wires that the harness uses."
        )
    if not isinstance(exc, ToolFormatError):
        return ""
    templates = " --templates TEMPLATES.yaml" if exc.aliases else ""
    out = exc.path.with_suffix(".yml")
    if out.name == exc.path.name:
        out = exc.path.with_name(f"{exc.path.stem}-imported.yml")
    return f"\nTo import it: {PROG} import-tool {exc.path}{templates} -o {out}"


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    try:
        args, extra = parser.parse_known_args(list(argv) if argv is not None else None)
        if extra:
            if getattr(args, "items", None) is None or any(w.startswith("-") for w in extra):
                parser.error(f"unrecognized arguments: {' '.join(extra)}")
            args.items += extra  # blocks new-harness IF ... --dry-run DIR (HF4-26)
    except SystemExit as exc:  # argparse: --help / --version (0) or wrong use (2)
        return exc.code if isinstance(exc.code, int) else USAGE
    fn = getattr(args, "fn", None)
    if fn is None:
        parser.print_help(sys.stderr)
        return USAGE
    use_local_dot()  # WireViz starts this `dot`, never one of the current folder (AUD-43)
    problem = wireviz_problem()  # the PyPI wireviz in the same environment (AUD-68)
    if problem is not None:
        _err(f"{PROG}: warning: {problem}")
    try:
        return int(fn(args))
    except UsageError as exc:
        _err(f"{PROG} {args.command}: {exc}")
        return USAGE
    except ImportError as exc:
        _err(f"{PROG} {args.command}: this command is not available ({exc}).")
        return FAIL
    except (OSError, ValueError) as exc:  # HarnessError, DocError, MetaError, ConfigError, ...
        _err(f"{PROG} {args.command}: {exc}{_import_hint(exc)}")
        return FAIL
    except Exception as exc:  # a YAML syntax error that no loader caught: a message, no traceback
        if type(exc).__module__.split(".")[0] != "yaml":
            raise
        _err(f"{PROG} {args.command}: not valid YAML: {str(exc).splitlines()[0]}")
        return FAIL


if __name__ == "__main__":
    sys.exit(main())
