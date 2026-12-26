# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The actions of the command `blocks` that change the project (roadmap R183, from
`blocks_commands`): `rename` (with the sidecars that name the block), `import-list` (a list of
Export list read back) and `new-harness` (new harness files, never over a file)."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from hds.cli.base import FAIL, NOT_ALL_READ, OK, PROG, UsageError, _err, _out
from hds.cli.blocks_base import FOLDER_HELP, _lock_note, _write_all


def _blocks_rename(folder: Path, diagram: Any, args: argparse.Namespace) -> int:
    """`blocks rename OLD NEW`: a block or a subsystem of system.blocks.yaml gets a new name,
    and each `mates_device: OLD` of the sidecars of the folder with it (not with --only-here).
    The list comes first; --dry-run writes nothing (roadmap R43)."""
    from hds import project_rename
    from hds.blocks import FILE_NAME, blocks_path, blocks_text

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
    path = blocks_path(folder)
    # the diagram and the sidecars as one step: all of them or, after a failure, none (CHK-B02)
    code = _write_all({path: blocks_text(after, path), **plan.writes})
    if code == OK:
        _lock_note(folder)
    return code


def _blocks_import_list(folder: Path, diagram: Any, args: argparse.Namespace) -> int:
    """`blocks import-list FILE [DIR]`: read back a list in the layout of Export list (`.ods` or
    `.csv`) into system.blocks.yaml (roadmap R62). The list of the changes comes first;
    --dry-run writes nothing; the old file stays in system.blocks.yaml.bak. Blocks and
    interfaces that the file does not list stay, unless --remove. A rename of a block that
    harness sidecars name is offered, and made with --carry-renames, which changes those
    sidecars too (HF6-11). Code 0, or 3 when a row or a cell of the file was not read or a
    rename was held back (the list says which)."""
    from hds.block_import import BAK_BACK, ListImportError, import_list
    from hds.block_verify import built_by
    from hds.blocks import blocks_path, blocks_text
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
        result = import_list(
            diagram,
            source,
            folder,
            remove=args.remove,
            built_by=harnesses,
            carry=args.carry_renames,
        )
    except ListImportError as exc:
        raise UsageError(str(exc)) from exc
    sys.stdout.write(result.text(BAK_BACK))  # no Undo on the command line (HF7-27)
    if args.dry_run:
        _out("dry run: nothing written")
    elif result.changed:
        from hds.files import PairError, files_message, write_files

        path = blocks_path(folder)
        bak = path.with_name(path.name + ".bak")
        replaced = bak.is_file()  # one .bak level: say that the one before is gone (HF4-22)
        # the diagram and the sidecars of a carried rename (HF6-11) as one step (CHK-B02)
        writes = {path: blocks_text(result.after, path)}
        if result.files is not None:
            writes.update(result.files.writes)
        try:
            written = write_files(writes)
        except PairError as exc:
            _err(f"{PROG} blocks: {files_message(exc)}")
            return FAIL
        more = "; the .bak of the change before was replaced" if replaced else ""
        _out(f"wrote {path} (the old file is in {bak.name}{more})")
        for other in written:
            if other != path:
                _out(f"wrote {other}")
        _lock_note(folder)
    return NOT_ALL_READ if result.notes or result.held else OK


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

    if args.ids and args.not_built:
        raise UsageError("give the interface ids (IF-1 IF-2 ...) or --not-built, not both.")
    if not args.ids and not args.not_built:  # DOCS-46: the other mistake, its own words
        raise UsageError("give the interface ids (IF-1 IF-2 ...) or --not-built (one of them).")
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
    else:
        _lock_note(folder, harnesses=True)
    return OK


def add_edit_actions(acts: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """The actions `blocks rename`, `blocks import-list` and `blocks new-harness`."""
    q = acts.add_parser(
        "rename",
        help="rename a block or a subsystem, and each mates_device that names it in the sidecars "
        "of the folder (the list comes first)",
    )
    q.add_argument("old", metavar="OLD", help="the name of the block or subsystem now")
    q.add_argument("new", metavar="NEW", help="its new name")
    q.add_argument("folder", nargs="?", default=".", metavar="DIR", help=FOLDER_HELP)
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
    q.add_argument("folder", nargs="?", default=".", metavar="DIR", help=FOLDER_HELP)
    q.add_argument("--config", metavar="DIR", help="the config folder (default: DIR/config)")
    q.add_argument(
        "--remove",
        action="store_true",
        help="remove the blocks and interfaces that the file does not list (without it, they stay)",
    )
    q.add_argument(
        "--carry-renames",
        action="store_true",
        help="rename a block that harness sidecars name (mates_device) and change those "
        "sidecars too, as blocks rename does (without it, the rename is only offered)",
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
