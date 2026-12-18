# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The command `import-tool`: harness files of the tool format as WireViz harnesses."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from hds.cli.base import BARE_LENGTHS, FAIL, OK, UsageError, _input, _out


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


def add_import_tool_parser(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """The command `import-tool`."""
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
