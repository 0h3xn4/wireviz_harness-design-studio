# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The command `blocks` (the block diagram of a project folder): its parser, `check`, `list`,
`verify` and `diff`; `export` is in `blocks_drawing`, `rename`, `import-list` and
`new-harness` are in `blocks_edits`, `propose` is in `blocks_propose` (R222), and what they share
is in `blocks_base` (roadmap R183)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

from hds.cli.base import FAIL, OK, PROG, USAGE, UsageError, _count_of, _err, _out
from hds.cli.blocks_base import FOLDER_HELP, _blocks_folder, _diagram
from hds.cli.blocks_drawing import _blocks_export, add_export_action
from hds.cli.blocks_edits import (
    _blocks_import_list,
    _blocks_new_harness,
    _blocks_rename,
    add_edit_actions,
)
from hds.cli.blocks_propose import _blocks_propose, add_propose_action

if TYPE_CHECKING:
    from hds.blocks import DeviceNames


# ---- the block diagram of a project -----------------------------------------------------------
def _number_fields(diagram: Any) -> Any:
    """The names of the own fields of the kind number of a block type or an interface type of
    the types of `diagram` (`hds.yaml_words.blocks_words` does not judge them)."""
    types = diagram.types

    def numbers(kind: str, key: str) -> set[str]:
        defs = types.block_fields(key) if kind == "block" else types.interface_fields(key)
        return {f.name for f in defs if f.number}

    return numbers


def _library_devices(folder: Path, config_arg: str | None) -> tuple[DeviceNames | None, str]:
    """The device names of the connector library of the project, and why they are missing
    (None: the library links are not checked)."""
    from hds.blocks import DeviceNames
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
    lib = load_library(lib_dir)
    # a device file that is there but cannot be read is named as such (UPG-12)
    unreadable = {path.stem: why for path, why in lib.problems}
    return DeviceNames((d.name for d in devices(lib)), unreadable), ""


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
    """`blocks check|list|export|verify|diff|rename|import-list|new-harness|propose [DIR]`: the
    block diagram `system.blocks.yaml` of a project. Nothing is written into a harness `.yml`;
    only a rename changes the `mates_device` values of the sidecars that name the block, and
    new-harness and propose --create write new harness files (never over a file)."""
    from hds.blocks import FILE_NAME, Problem
    from hds.yaml_words import RULE_ID, blocks_words

    if args.action == "diff":  # a missing folder is a read error (2), not a change (1)
        return _blocks_diff(Path(args.folder), args)
    folder = _blocks_folder(args)
    diagram = _diagram(folder, getattr(args, "config", None))
    handler = {
        "verify": _blocks_verify,
        "rename": _blocks_rename,
        "import-list": _blocks_import_list,
        "new-harness": _blocks_new_harness,
        "propose": _blocks_propose,
        "list": _blocks_list,
    }.get(args.action)
    if handler is not None:
        return handler(folder, diagram, args)
    library: DeviceNames | None = None
    why = "no block names a library device"
    if diagram.library_links():
        library, why = _library_devices(folder, getattr(args, "config", None))
    requirements: tuple[str, ...] | None = None
    why_reqs = "no block or interface names a requirement ID"
    if diagram.items_with_reqs():
        requirements, why_reqs = _known_requirements(folder, getattr(args, "config", None))
    problems = diagram.check(library, requirements)
    errors = [p for p in problems if p.severity == "error"]
    if args.action == "check":  # and the words that YAML reads as something else (R167)
        text = (folder / FILE_NAME).read_text(encoding="utf-8")
        words = blocks_words(text, numbers=_number_fields(diagram))
        problems += [Problem("warning", RULE_ID, FILE_NAME, w.text) for w in words]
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
    return _blocks_export(folder, diagram, args, errors)  # export


def _blocks_list(folder: Path, diagram: Any, args: argparse.Namespace) -> int:
    """`blocks list`: the list as text or JSON, or written with `--export` (a `.ods` with the
    sheets Boundary NAME, R170); `--boundary NAME` lists one boundary."""
    from hds.block_boundary import folder_sheets
    from hds.block_outputs import list_json, list_text, write_list

    if args.export and args.json:
        raise UsageError(
            "--json writes to the standard output; the suffix of --export "
            "chooses the format of the file."
        )
    if args.boundary is not None:
        return _blocks_boundary(folder, diagram, args)
    if args.export:
        more: list[Any] = []  # a .ods adds the sheets Boundary NAME, with Built by (R170)
        why = ""
        if Path(args.export).suffix.lower() == ".ods":
            more, why = folder_sheets(folder, diagram)
        if why and more:
            _out(f"notice: Built by of the sheets Boundary may say not known: {why}.")
        _out(f"wrote {write_list(diagram, args.export, more)}")
    else:
        sys.stdout.write(list_json(diagram) if args.json else list_text(diagram))
    return OK


def _blocks_boundary(folder: Path, diagram: Any, args: argparse.Namespace) -> int:
    """`blocks list --boundary NAME` (roadmap R170): the links across the boundary of the
    subsystem NAME, with who builds them; a name that is no subsystem gives code 2."""
    from hds.block_boundary import boundary, folder_verification

    verification, why, unread = folder_verification(folder, diagram)
    try:
        found = boundary(diagram, args.boundary, verification, why, unread)
    except ValueError as exc:
        raise UsageError(f"--boundary {exc}") from exc
    if args.export:
        _out(f"wrote {found.write(args.export)}")
        _out(found.summary())
    else:
        sys.stdout.write(found.json() if args.json else found.text())
    return OK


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


def _blocks_verify(folder: Path, diagram: Any, args: argparse.Namespace) -> int:
    """`blocks verify [DIR]`: the harnesses of the folder against the planned block diagram.
    Exit code 1 when the diagram has an error (`blocks check`), a harness cannot be read, or a
    harness that implements an interface explicitly has a problem with it (an error finding);
    the other findings are warnings and an open interface is work to do, not a fault. A folder
    with no harness yet (the planning phase) gives each interface as open, with code 0."""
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
    # a project in its planning phase has a diagram and no harness yet: every link is open,
    # which is work to do and not a fault (E2E-S-11: exit 1, "give the folder of the harnesses")
    planning = not any(p.is_file() for p in folder.glob("*.yml"))
    views = [] if planning else load_views(folder)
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


def add_blocks_parser(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """The command `blocks` and its actions."""
    p = sub.add_parser(
        "blocks",
        help="check, list, draw and compare the block diagram of a project (system.blocks.yaml)",
    )
    acts = p.add_subparsers(dest="action", metavar="action", required=True)
    q = acts.add_parser("check", help="check the block diagram; exit with code 1 on an error")
    q.add_argument("folder", nargs="?", default=".", metavar="DIR", help=FOLDER_HELP)
    q.add_argument(
        "--config",
        metavar="DIR",
        help="the config folder whose library.json gives the library and whose requirements.csv "
        "lists the known requirement IDs (default: DIR/config)",
    )
    q.add_argument("--json", action="store_true", help="the result as JSON")
    q = acts.add_parser("list", help="list the blocks and the interfaces")
    q.add_argument("folder", nargs="?", default=".", metavar="DIR", help=FOLDER_HELP)
    q.add_argument(
        "--export", metavar="FILE", help="write the list to a .txt, .csv, .ods or .json file"
    )
    q.add_argument("--json", action="store_true", help="the list as JSON on the standard output")
    q.add_argument(
        "--boundary",
        metavar="NAME",
        help="list only the links across the boundary of the subsystem NAME (one block inside it, "
        "at any depth, one outside), with their lines, requirements and harnesses: the ICD",
    )
    add_export_action(acts)
    q = acts.add_parser(
        "verify",
        help="compare the harnesses of the folder with the planned interfaces of the diagram",
    )
    q.add_argument("folder", nargs="?", default=".", metavar="DIR", help=FOLDER_HELP)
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
    q.add_argument("folder", nargs="?", default=".", metavar="DIR", help=FOLDER_HELP)
    q.add_argument(
        "--since",
        required=True,
        metavar="REV",
        help="the Git revision (a tag, a branch or a commit) to compare with",
    )
    q.add_argument("--export", metavar="FILE", help="also write the changes to a .ods or .txt file")
    add_edit_actions(acts)
    add_propose_action(acts)
    p.set_defaults(fn=cmd_blocks)
