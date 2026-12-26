# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The commands that rename a name that several harnesses share, with the list of places first:
`rename-signal OLD NEW --project DIR` (roadmap R179) renames a signal in every harness of the
folder (each pin label and wire label that is `OLD` as a whole, case and all;
`hds.signal_rename`), and `rename-connector HARNESS OLD NEW` (roadmap R43) renames a connector
and each `mates_connector` of the other sidecars that names it (`hds.project_rename`)."""

from __future__ import annotations

import argparse
from pathlib import Path

from hds.cli.base import FAIL, OK, UsageError, _err, _out


def cmd_rename_signal(args: argparse.Namespace) -> int:
    """`rename-signal OLD NEW --project DIR [--dry-run]`: the places per harness, the harnesses
    where NEW is already a signal (they become one signal, CHKG-01), the case twins (not
    changed) and what else names the signal (config files, library entries, sidecar functions,
    templates: change it there too); then (without `--dry-run`) every harness that changes is
    written as one step, each with its `.bak`. Code 1 when nothing can be written (OLD is in no
    harness, NEW is taken in a harness that holds OLD, WireViz refuses the name, a file cannot
    be written: then no file changes) or a harness cannot be read (the others are renamed)."""
    from hds.files import PairError, files_message
    from hds.signal_rename import RenameError, plan_rename, write_rename

    folder = Path(args.project)
    if not folder.is_dir():
        raise UsageError(f"There is no project folder {folder}.")
    try:
        plan = plan_rename(folder, args.old, args.new)
    except RenameError as exc:
        raise UsageError(str(exc)) from exc
    for path, why in plan.problems:
        _err(f"{path.name}: cannot be read, so it is not renamed: {why}")
    why = plan.blocked()
    verb = "would change" if args.dry_run or why else "changes"
    for change in plan.changes:
        note = "" if change.writable else " (the file cannot be written)"
        if change.writable and not change.in_place:
            note = " (written again in the HDS layout: the words cannot be changed in place)"
        _out(f"{change.harness}: {verb}{note}:")
        for place in change.places:
            _out(f"  {place.change(plan.new)}")
    if plan.joined:
        _out("already a signal of other harnesses (they become one signal with these places):")
        for place in plan.joined:
            _out(f"  {place.full()}")
    if plan.twins_beside():
        _out(
            "other case beside the old name, not changed (it stays a signal of its own; to "
            "join them, change that label in the Inspector):"
        )
        for place in plan.twins_beside():
            _out(f"  {place.full()}")
    if plan.twins_apart():
        _out(
            "other case in other harnesses, not changed (rename each one by itself if it is "
            "the same signal):"
        )
        for place in plan.twins_apart():
            _out(f"  {place.full()}")
    if plan.also:
        _out("named elsewhere, not changed:")
        for line in plan.also:
            _out(f"  {line}")
    _out(plan.summary())
    if why:
        _err(f"nothing renamed: {why}.")
        return FAIL
    if args.dry_run:
        _out("--dry-run: nothing written")
        return FAIL if plan.problems else OK
    try:
        written = write_rename(plan)
    except RenameError as exc:
        _err(str(exc))
        return FAIL
    except PairError as exc:
        _err(files_message(exc))
        return FAIL
    for path in written:
        _out(f"wrote {path.name} (the old file kept as .bak)")
    return FAIL if plan.problems else OK


def add_rename_signal_parser(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """The command `rename-signal`."""
    p = sub.add_parser(
        "rename-signal",
        help="rename a signal (each pin label and wire label that is OLD) in every harness of "
        "a folder; the list comes first",
    )
    p.add_argument("old", metavar="OLD", help="the signal name now (whole name, case matters)")
    p.add_argument("new", metavar="NEW", help="its new name")
    p.add_argument("--project", metavar="DIR", required=True, help="the folder of the harnesses")
    p.add_argument(
        "--dry-run", action="store_true", help="list the places per harness; write nothing"
    )
    p.set_defaults(fn=cmd_rename_signal)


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
